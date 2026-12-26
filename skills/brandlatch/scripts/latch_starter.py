"""Construct an editable draft from a local brief and designated assets."""

from pathlib import Path

from latch_core import (
    ASSETS,
    MAX_JSON,
    folder,
    image_data,
    keys,
    local,
    parse_json,
    png,
    pretty,
    read,
    require,
    sha,
    text_ok,
)
from latch_bleed import compose, frames
from latch_gallery import identity, starters


def selected(value, options, label):
    require(
        isinstance(value, list)
        and value
        and all(isinstance(v, str) and v in options for v in value)
        and len(value) == len(set(value)),
        "BRIEF",
        f"Choose distinct {label} from {', '.join(options)}.",
    )
    return value


def starter(path, sink):
    base = folder(Path(path).parent, "brand brief folder")
    original = read(path, MAX_JSON, "brand brief")
    brief = parse_json(original)
    keys(
        brief,
        ("brand", "scene", "headline", "palette", "editable"),
        (
            "fonts",
            "logo",
            "logo_mode",
            "layouts",
            "style",
            "series",
            "category",
            "note",
            "placement",
            "emphasis",
            "headline_size",
            "keep_clear",
        ),
        "brand brief",
    )
    for key in ("brand", "headline", "note", "series", "category", "emphasis"):
        if key in brief:
            text_ok(brief[key], 100, key)
    mode = brief.get("logo_mode", "mark")
    require(mode in ("mark", "wordmark", "type", "none"), "BRIEF", "Choose mark, wordmark, type or none.")
    needs_logo = mode in ("mark", "wordmark")
    require(
        ("logo" in brief) == needs_logo,
        "BRIEF",
        "Supply a logo for mark or wordmark. Omit it for type or none.",
    )
    palette = keys(brief["palette"], ("ink", "paper", "accent"), where="palette")
    spec = parse_json(read(ASSETS / "layouts" / "editorial.json", MAX_JSON))
    style = brief.get("style", "editorial")
    full = style == "full-bleed"
    require(
        full or not any(k in brief for k in ("placement", "emphasis", "headline_size", "keep_clear")),
        "BRIEF",
        "Placement, emphasis, headline size and keep-clear areas belong to a full-bleed brief.",
    )
    spec["layouts"] = frames() if full else starters(style)
    spec["brand"] = brief["brand"]
    spec["palette"] = {key: palette[key] for key in ("ink", "paper", "accent")}
    layouts = selected(
        brief.get("layouts", ["portrait"] if full else list(spec["layouts"])), spec["layouts"], "formats"
    )
    if full:
        del spec["fields"]["scene"]
        if "emphasis" in brief:
            spec["fields"]["emphasis"] = {"type": "text", "max_chars": 32}
    if "note" not in brief:
        del spec["fields"]["note"]
    editable = selected(brief["editable"], spec["fields"], "editable fields")
    spec["layouts"] = {name: spec["layouts"][name] for name in layouts}
    # Only copy designated artwork. Normalizing it removes source metadata in the new kit.
    origin = {"brief": sha(original)}
    for key in ("logo", "scene") if needs_logo else ("scene",):
        source = local(base, brief[key])
        require(source.suffix.lower() in (".png", ".jpg", ".jpeg"), "IMAGE", "Use a PNG or JPEG.")
        source_raw = read(source, label=key)
        origin[key] = sha(source_raw)
        im = image_data(source_raw, key, alpha=(key == "logo"))
        if key == "logo" and im.mode == "RGBA":
            require(im.getchannel("A").getbbox() is not None, "IMAGE", "The logo is fully transparent.")
        if key == "scene" and full:
            artwork = im
        else:
            sink.emit(key + ".png", png(im))
    for key, value in spec["fields"].items():
        value["default"] = "scene.png" if key == "scene" else brief[key]
        value["editable"] = key in editable

    if "fonts" in brief:
        fonts = keys(brief["fonts"], ("display", "sans"), where="fonts")
        for key, filename in fonts.items():
            path = local(base, filename)
            require(path.suffix.lower() in (".ttf", ".otf"), "FONT", "Choose static TTF or OTF fonts.")
            dest = "fonts/" + key + path.suffix.lower()
            sink.emit(dest, read(path, 12 * 1024 * 1024, key + " font"))
            spec["fonts"][key] = dest
    else:
        for file in [*spec["fonts"].values(), "fonts/DMSerifDisplay-OFL.txt", "fonts/Lato-OFL.txt"]:
            sink.emit(file, read(ASSETS / file))
    if full:
        fonts = {
            key: read(local(sink.root, filename), 12 * 1024 * 1024, "font")
            for key, filename in spec["fonts"].items()
        }
        details = compose(brief, spec, fonts, artwork, sink)
        sink.emit("brand.json", pretty(spec))
        return origin, details
    for name, layout in spec["layouts"].items():
        items = layout["fixed"]
        signature = identity(brief, name, items)
        if style == "gallery":
            series, rule, category = items[2:]
        elif name == "landscape":
            rule, series, _ = items[2:]
            category = dict(
                type="text",
                text=brief.get("category", ""),
                font="sans",
                size=21,
                color="accent",
                box=[46, 511, 485, 69],
                baseline=45,
            )
        else:
            series, rule, _, category = items[2:]
            category["color"] = "accent"
            category["box"][2] = 952
            layout["slots"]["note"]["box"][2] = 952
        category["text"] = brief.get("category", "")
        series["text"] = brief.get("series", "")
        series["color"] = "accent"
        if "category" not in brief and style == "gallery" and name != "landscape":
            layout["slots"]["note"]["box"][2] = 960
        if "note" not in brief:
            del layout["slots"]["note"]
        layout["fixed"] = (
            signature
            + ([series] if "series" in brief else [])
            + [rule]
            + ([category] if "category" in brief else [])
        )
    sink.emit("brand.json", pretty(spec))
    return origin, None
