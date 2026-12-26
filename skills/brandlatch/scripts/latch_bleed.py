"""Compose readable lettering on a continuous background before approval.

Each selected composition becomes ordinary, disjoint, fixed-size BrandLatch
fields over a frozen image. No scene analysis or automatic reflow at edit time.
"""

from math import floor
import re

from PIL import Image, ImageColor

from latch_core import Fault, box, fit_text, image_fit, overlap, png, require

SIZES = {"portrait": [1080, 1350], "square": [1080, 1080], "story": [1080, 1920], "landscape": [1200, 628]}
PLACEMENTS = tuple(a + "-" + b for a in ("top", "middle", "bottom") for b in ("left", "right"))


def frames():
    """Planning only. All pixels of a full-bleed frame come from the artwork."""
    return {
        name: {"size": size, "slots": {"scene": {"box": [0, 0, *size], "fit": "cover"}}}
        for name, size in SIZES.items()
    }


def linear(value):
    channel = value / 255
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


LINEAR = tuple(round(255 * linear(k)) for k in range(256))
WEIGHTS = (0.2126, 0.7152, 0.0722)


def relative(image):
    # Quantize linear components, then quantize weighted lightness. The contrast
    # estimate below expands each bin by a full level to cover both rounding steps.
    rgb = Image.merge("RGB", tuple(band.point(LINEAR) for band in image.split()))
    return rgb.convert("L", (*WEIGHTS, 0.0))


def luminance(value):
    require(
        isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
        "COLOR",
        "Use six-digit hex colors for lettering.",
    )
    return sum(w * linear(c) for w, c in zip(WEIGHTS, ImageColor.getrgb(value)))


def clarity(back, color, rect):
    """Conservative contrast estimate across the entire permitted box, including empty space."""
    x, y, w, h = rect
    lo, hi = back.crop((x, y, x + w, y + h)).getextrema()
    dark, light = max(0, (lo - 1) / 255), min(1, (hi + 1) / 255)
    if color > light:
        ratio = (color + 0.05) / (light + 0.05)
    elif color < dark:
        ratio = (dark + 0.05) / (color + 0.05)
    else:
        ratio = 1.0
    return ratio, light - dark


def text_item(font_data, value, label, font, px, width, line_limit, color, align):
    """Choose line breaks on the first draft. Revisions inherit these bounds."""
    baseline = round(px * 0.87)
    step = round(px * 1.1)
    height = baseline + round(px * 0.31)
    rule = dict(font=font, size=px, baseline=baseline, color=color, align=align)
    if line_limit > 1:
        rule.update(lines=line_limit, line_height=step, wrap=True)
    _, lines = fit_text(font_data[font], value, rule, (width, height + step * (line_limit - 1)), label)
    if line_limit > 1:
        rule["lines"] = len(lines)
    rule["box"] = [0, 0, width, height + step * (len(lines) - 1)]
    return rule


def arrange(brief, fonts, size, position, px):
    """Prepare candidate text and logo boxes in reading order. Never alter copy."""
    w, h = size
    direction, side = position.split("-")
    wide = w > h
    scale = 0.64 if wide else 1
    margin = round(w * (0.045 if wide else 0.061))
    safe = round(h * (0.145 if h > 1600 else 0.065))
    width = round(w * (0.46 if wide else 0.435))
    edge = margin if side == "left" else w - margin - width
    y = 0
    fixed = []
    slots = {}
    mode = brief.get("logo_mode", "mark")

    def put(item, name=None, offset=0):
        nonlocal y
        box = item["box"]
        box[:2] = [edge + offset, y]
        if name:
            slots[name] = item
        else:
            fixed.append(item)
        y += box[3]

    def label(key, font, point, color="ink", available=width):
        return dict(
            type="text",
            text=brief[key],
            **text_item(fonts, brief[key], key, font, round(point * scale), available, 1, color, side),
        )

    if mode in ("mark", "wordmark"):
        badge = round(68 * scale)
        logo_width = badge if mode == "mark" else min(width, round(320 * scale))
        left = 0 if side == "left" else width - logo_width
        put(
            dict(
                type="image",
                box=[0, 0, logo_width, badge],
                fit="contain",
                image="logo.png",
                focus=[0 if side == "left" else 100, 50],
            ),
            offset=left,
        )
        if mode == "mark":
            gap = round(16 * scale)
            title = label("brand", "display", 42, available=width - badge - gap)
            title["box"][:2] = [
                edge + (badge + gap if side == "left" else 0),
                y - badge + (badge - title["box"][3]) // 2,
            ]
            fixed.append(title)
    elif mode == "type":
        put(label("brand", "display", 47))
    if mode != "none":
        y += round(75 * scale)
    if "series" in brief:
        put(label("series", "sans", 25, "accent"))
        y += round(18 * scale)
    put(text_item(fonts, brief["headline"], "headline", "sans", px, width, 2, "ink", side), "headline")
    if "emphasis" in brief:
        put(
            text_item(fonts, brief["emphasis"], "emphasis", "sans", px, width, 1, "accent", side),
            "emphasis",
        )
    if "note" in brief:
        y += round(30 * scale)
        put(
            text_item(fonts, brief["note"], "note", "sans", round(39 * scale), width, 2, "ink", side),
            "note",
        )
    if "category" in brief:
        y += round(28 * scale)
        put(label("category", "sans", 27, "accent"))
    require(
        y <= h - 2 * safe,
        "OVERFLOW",
        "This block needs more vertical space. Shorten optional copy or use a new layout.",
    )
    shift = {"top": safe, "middle": (h - y) // 2, "bottom": h - safe - y}[direction]
    for item in [*slots.values(), *fixed]:
        item["box"][1] += shift
    return dict(size=list(size), slots=slots, fixed=fixed)


def choose(brief, fonts, backdrop, name):
    regions = brief.get("keep_clear", {}).get(name, [])
    require(
        isinstance(regions, list) and len(regions) <= 100,
        "BOX",
        "Use up to 100 keep-clear rectangles per size.",
    )
    restricted = [box(rect, backdrop.size, "Keep-clear area") for rect in regions]
    position = brief.get("placement", "auto")
    require(
        position == "auto" or position in PLACEMENTS,
        "BRIEF",
        "Choose auto or a top, middle or bottom corner on the left or right.",
    )
    candidates = PLACEMENTS if position == "auto" else (position,)
    ink = {k: luminance(c) for k, c in brief["palette"].items()}
    levels = relative(backdrop)
    scale = 0.64 if name == "landscape" else 1
    sizes = [round(scale * n) for n in (144, 132, 120, 108, 96, 84, 72)]
    if "headline_size" in brief:
        value = brief["headline_size"]
        require(
            type(value) is int and 40 <= value <= 190,
            "BRIEF",
            "Use a headline size between 40 and 190 pixels.",
        )
        sizes = [value]
    fitted = False
    unblocked = False
    for px in sizes:
        accepted = []
        for spot in candidates:
            try:
                layout = arrange(brief, fonts, backdrop.size, spot, px)
            except Fault as err:
                if err.code == "OVERFLOW":
                    continue
                raise
            fitted = True
            if any(
                overlap(box(item["box"], backdrop.size, "Lettering or logo"), area)
                for item in [*layout["slots"].values(), *layout["fixed"]]
                for area in restricted
            ):
                continue
            unblocked = True
            if regions:
                layout["protect"] = regions
            ratios = []
            variation = []
            for item in [*layout["slots"].values(), *layout["fixed"]]:
                if item.get("type") == "image":
                    continue
                ratio, span = clarity(levels, ink[item["color"]], item["box"])
                threshold = 3.0 if item["size"] >= 50 else 4.5
                if ratio < threshold:
                    break
                ratios.append(ratio)
                variation.append(span)
            else:
                grade = min(ratios) - sum(variation) / len(variation)
                accepted.append(
                    (
                        grade,
                        layout,
                        dict(
                            placement=spot,
                            headline_px=px,
                            estimated_min_contrast=floor(min(ratios) * 100) / 100,
                            inspect_logo=brief.get("logo_mode", "mark") in ("mark", "wordmark"),
                            protected_regions=len(regions),
                        ),
                    )
                )
        if accepted:
            _, layout, report = max(accepted, key=lambda item: item[0])
            return layout, report
    require(
        fitted,
        "OVERFLOW",
        f"Shorten the text for {name} or review another layout. The selected type does not fit.",
    )
    require(
        unblocked,
        "PROTECTED",
        f"Keep-clear areas block every usable position on {name}. Review the artwork or use a panel.",
    )
    raise Fault(
        "CONTRAST",
        f"No clear lettering area for {name}. Choose a quieter image, different colors or a separate text panel.",
    )


def compose(brief, spec, fonts, artwork, sink):
    protected = brief.get("keep_clear", {})
    require(
        isinstance(protected, dict) and protected.keys() <= spec["layouts"].keys(),
        "BRIEF",
        "Keep-clear areas must name only the selected layouts.",
    )
    details = {}
    for name in list(spec["layouts"]):
        frame, _ = image_fit(artwork, tuple(SIZES[name]), {"fit": "cover"}, name)
        layout, details[name] = choose(brief, fonts, frame, name)
        file = "backgrounds/" + name + ".png"
        sink.emit(file, png(frame))
        layout["background"] = {"image": file}
        spec["layouts"][name] = layout
    return details
