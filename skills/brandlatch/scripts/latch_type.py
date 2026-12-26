"""Preserve the visible type. Measure fonts, reuse strokes or isolate a visual draft."""

from __future__ import annotations

from statistics import median

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

from latch_core import check_glyphs, coverage, integer, load_font, require, sha
from latch_ink import (
    MAX_TYPE_PIXELS,
    Ink,
    blank,
    border,
    count,
    guarded,
    intersect,
    intersects,
    minus,
    spread,
    tones,
    union,
)


def same_pixels(a, b, mask):
    return not any(intersects(c, mask) for c in ImageChops.difference(a, b).split())


def stamp(text, raw, size):
    font = load_font(raw, size)
    left, top, right, bottom = font.getbbox(text, anchor="ls")
    w, h = right - left + 4, bottom - top + 4
    require(
        4 < w <= 16384 and 4 < h <= 4096 and w * h <= MAX_TYPE_PIXELS,
        "OVERFLOW",
        "This text is too large to render at the original size.",
    )
    ink = blank((w, h))
    origin = (2 - left, 2 - top)
    ImageDraw.Draw(ink).text(origin, text, fill=255, anchor="ls", font=font)
    require(ink.getbbox() and border(ink) > 0, "CLIPPING", "The selected font clipped a stroke.")
    return ink, origin


def stencil(size, tile, offset):
    """Paste by integer offset, refusing to lose any ink to implicit clipping."""
    x, y = offset
    a, b, c, d = tile.getbbox()
    require(
        a + x >= 0 and b + y >= 0 and c + x <= size[0] and d + y <= size[1],
        "OVERFLOW",
        "The original size and spacing leave too little room. Shorten the text.",
    )
    mask = blank(size)
    mask.paste(tile, tuple(offset))
    return mask


def measure_fonts(layer, req, faces, protected, plate):
    """Fit the supplied OLD line on the actual background before accepting any font."""
    old, new = req["before"], req["after"]
    require("\n" not in old + new, "LINES", "Match one original line at a time.")
    x, y, r, b = layer.mask.getbbox()
    height = b - y
    base = plate if plate is not None else Image.new("RGB", layer.image.size, layer.paper)
    matches = []
    for face, raw in faces:
        if not all(ord(c) in coverage(raw) for c in old):
            continue
        check_glyphs(raw, old, "original line")
        bounds = load_font(raw, 256).getbbox(old, anchor="ls")
        guess = round(256 * height / max(1, bounds[3] - bounds[1]))
        sizes = (
            [integer(req["size"], 6, 700, "Font size")]
            if "size" in req
            else sorted(range(max(6, guess - 6), min(700, guess + 6) + 1), key=lambda k: abs(k - guess))
        )
        for size in sizes:
            left, top, right, bottom = load_font(raw, size).getbbox(old, anchor="ls")
            if (
                right - left > layer.image.width + size
                or (right - left + 4) * (bottom - top + 4) > MAX_TYPE_PIXELS
            ):
                continue
            tile, origin = stamp(old, raw, size)
            support = tile.point([0] * 98 + [255] * 158).getbbox()
            if not support or (support[2] - support[0], support[3] - support[1]) != (r - x, b - y):
                continue
            offset = x - support[0], y - support[1]
            a1, b1, c1, d1 = tile.getbbox()
            if (
                min(
                    a1 + offset[0],
                    b1 + offset[1],
                    layer.image.width - c1 - offset[0],
                    layer.image.height - d1 - offset[1],
                )
                < 1
            ):
                continue
            alpha = stencil(base.size, tile, offset)
            rendered = base.copy()
            rendered.paste(layer.ink, (0, 0, *base.size), alpha)
            # Reproduce the whole selected line, including antialiasing and counters.
            if rendered.tobytes() == layer.image.tobytes():
                matches.append((face, raw, size, alpha, offset[0] + origin[0], offset[1] + origin[1]))
    if not matches:
        return None
    require(
        len(matches) == 1, "AMBIGUOUS_FONT", "Several faces or sizes fit. Pin the specific font and size."
    )
    face, raw, size, old_ink, start, baseline = matches[0]
    check_glyphs(raw, new, "new line")
    tile, origin = stamp(new, raw, size)
    alignment = req.get("align", "left")
    require(alignment in ("left", "center", "right"), "ALIGN", "Choose left, center or right.")
    old_box = old_ink.getbbox()
    new_box = tile.getbbox()
    dx = start - origin[0]
    if alignment == "right":
        dx = old_box[2] - new_box[2]
    elif alignment == "center":
        dx = (old_box[0] + old_box[2] - new_box[0] - new_box[2]) // 2
    ink = stencil(base.size, tile, (dx, baseline - origin[1]))
    allowed = union(ink, old_ink).point([0] + [255] * 255)
    require(not intersects(allowed, protected), "COLLISION", "A type stroke enters a protected area.")
    target = base.copy()
    target.paste(layer.ink, (0, 0, *target.size), ink)
    return (
        target,
        allowed,
        {
            "method": "matched-font",
            "old_line_rgb_mismatches": 0,
            "face": face,
            "font_sha256": sha(raw),
            "size_px": size,
            "baseline_in_box": baseline,
            "alignment": alignment,
        },
    )


def simple_groups(layer, word):
    """Recognize only unambiguous vertical pairs in one run, e.g. a price or time."""
    order = sorted(layer.parts, key=lambda k: layer.parts[k][0] + layer.parts[k][2])
    message = "Check joined or detached shapes with inspect-type and supply their groups."
    require(all(layer.parts[j][4] > 2 for j in order), "GROUPS", message)
    mapped = []
    while order:
        require(len(mapped) < len(word), "GROUPS", message)
        ch = word[len(mapped)]
        ids = [order.pop(0)]
        if order:
            x, y, r, b, _ = layer.parts[ids[0]]
            u, v, s, t, _ = layer.parts[order[0]]
            overlap = min(r, s) - max(x, u)
            if (t <= y or b <= v) and overlap >= 0.4 * min(r - x, s - u):
                require(ch in "ij!?:;", "GROUPS", message)
                ids.append(order.pop(0))
        mapped.append([ch, ids])
    require(len(mapped) == len(word), "GROUPS", message)
    return mapped


def groups(layer, req):
    """Single baseline of isolated glyphs, or explicitly identified clusters and ligatures."""
    old = req["before"]
    data = req.get("groups")
    if "groups" not in req:
        data = simple_groups(layer, old)
    require(
        isinstance(data, list) and 1 <= len(data) <= 48,
        "GROUPS",
        "Choose one short word with at most 48 groups.",
    )
    entries, used = [], set()
    for entry in data:
        require(
            isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str) and entry[0],
            "GROUPS",
            "A group needs its original text and component numbers.",
        )
        token, ids = entry
        ink = layer.pick(ids)
        require(used.isdisjoint(ids), "GROUPS", "A stroke was assigned to two groups.")
        used.update(ids)
        left, t, r, b = ink.getbbox()
        require(border(ink) > 0, "CLIPPING", "An original letter touches the edge of the selection.")
        require(
            not entries or (left + r) > sum(entries[-1][2][::2]),
            "GROUPS",
            "Order the shapes left to right.",
        )
        entries.append((token, ids, (left, t, r, b)))
    require(
        "".join(item[0] for item in entries) == old,
        "GROUPS",
        "Group labels must reconstruct the exact original word.",
    )
    return entries


def arrange(entries, word):
    """Tokenize against the source, honoring joined tokens. Reuse placement for equal-length edits."""
    choices = {}
    for i, (token, _, _) in enumerate(entries):
        choices.setdefault(token, i)
    pieces = []
    while word:
        token = max((t for t in choices if word.startswith(t)), key=len, default=None)
        require(
            token,
            "MISSING_LETTERS",
            "The original lacks a required letter or joined shape. Use a matching font or a reviewed lettering proposal.",
        )
        position = len(pieces)
        pieces.append(
            position if position < len(entries) and entries[position][0] == token else choices[token]
        )
        word = word[len(token) :]
    boxes = [g[2] for g in entries]
    anchors = [
        (x, b) for (s, _, (x, t, r, b)) in entries if s.isalnum() and not any(c in "gjpqy" for c in s)
    ]
    slopes = [(b2 - b1) / (x2 - x1) for x1, b1 in anchors for x2, b2 in anchors if x2 > x1 + 3]
    slope = median(slopes) if slopes else 0
    require(abs(slope) <= 0.42, "BASELINE", "This word needs a manually aligned lettering proposal.")
    # Curved bottoms often overshoot a flat baseline by a few pixels. Do
    # not carry that optical overshoot into a duplicate of a straight digit.
    if abs(slope) <= 0.045:
        slope = 0
    gaps = [boxes[i][0] - boxes[i - 1][2] for i in range(1, len(boxes))]
    gap = max(2, round(median(gaps))) if gaps else 2
    cursor = boxes[0][0]
    delta = 0
    plan = []
    same_prefix = True
    for pos, index in enumerate(pieces):
        x, t, r, b = boxes[index]
        same_prefix = same_prefix and index == pos
        if len(pieces) == len(entries):
            left, _, right, bottom = boxes[pos]
            shift = delta
            if pos == len(pieces) - 1 and entries[index][0] in (".", ",", "!", "?") and shift > 0:
                # Keep some breathing room between terminal punctuation and neighboring artwork.
                shift = round(shift * 0.68)
            dx = left + shift - x
            dy = round(slope * dx)
            if index != pos and entries[index][0].islower() and entries[pos][0].islower():
                if not any(ch in "gjpqy" for ch in entries[index][0] + entries[pos][0]):
                    dy = bottom - b + round(slope * shift)
            delta += r - x - (right - left)
        else:
            dx = 0 if same_prefix else cursor - x
            dy = round(slope * dx)
            cursor = r + dx + gap
        plan.append((index, dx, dy))
    return plan


def reuse(layer, req, protected, plate, edge):
    old, new = req["before"], req["after"]
    require(
        max(len(old), len(new)) <= 48 and not any(c.isspace() for c in old + new),
        "GROUPS",
        "Reuse one left-to-right word at a time. Match a font for spacing across words.",
    )
    require(
        (len(old) + len(new)) * layer.image.width * layer.image.height <= 48_000_000,
        "SIZE",
        "Tighten the selection or use a shorter word.",
    )
    entries = groups(layer, req)
    plan = arrange(entries, new)
    stable = {idx for idx, dx, dy in plan if dx == dy == 0}
    removed = [i for j, (_, ids, _) in enumerate(entries) if j not in stable for i in ids]
    erase = layer.pick(removed) if removed else blank(layer.image.size)
    fixed = union(union(minus(layer.mask, erase), layer.other), protected)
    allowed = guarded(erase, fixed, edge) if removed else blank(fixed.size)
    target = layer.underlay(allowed, plate) if removed else layer.image.copy()
    occupied = blank(fixed.size)
    moves = []
    for index, dx, dy in plan:
        ids = entries[index][1]
        moves.append({"components": ids, "offset": [dx, dy]})
        if dx == dy == 0:
            continue
        shape = layer.pick(ids)
        source_area = guarded(shape, union(minus(layer.mask, shape), layer.other), edge)
        core = stencil(fixed.size, shape, (dx, dy))
        require(
            not intersects(spread(core), union(fixed, occupied)),
            "COLLISION",
            "The moved lettering would touch another stroke or protected object.",
        )
        area = guarded(core, union(fixed, occupied), edge)
        translated = blank(fixed.size)
        translated.paste(source_area, (dx, dy))
        area = intersect(area, translated)
        sample = Image.new("RGB", fixed.size)
        sample.paste(layer.image, (dx, dy))
        target.paste(sample, (0, 0), area)
        allowed = union(allowed, area)
        occupied = union(occupied, core)
    verified = 0
    for move in moves:
        shape = layer.pick(move["components"])
        shifted = stencil(fixed.size, shape, move["offset"])
        expected = Image.new("RGB", fixed.size)
        expected.paste(layer.image, tuple(move["offset"]))
        require(
            same_pixels(target, expected, shifted),
            "LETTER_CHANGED",
            "Original letter pixels could not be preserved.",
        )
        verified += count(shape)
    expected = union(minus(layer.mask, erase), occupied)
    actual = tones(target, layer.ink, layer.paper)[0]
    require(
        expected.tobytes() == actual.tobytes(),
        "GHOST",
        "Unexpected strokes remain. Check letter groups and background.",
    )
    return (
        target,
        allowed,
        {"method": "original-shapes", "layout": moves, "reused_ink_pixels": verified, "rescaled": False},
    )


def weight(mask):
    """Stroke width proxy. Only a warning gate, not a claim of font identity."""
    outline = minus(mask, mask.filter(ImageFilter.MinFilter(3)))
    return count(mask) / max(1, count(outline))


def proposal(layer, req, protected, plate, edge, edit):
    """Use the proposed letters as art. Never paste the proposed scene."""
    incoming = Ink(edit, layer.ink, layer.paper)
    first, second = req["before"], req["after"]
    require(
        first.count("\n") == second.count("\n"),
        "LINES",
        "Keep the original line count for matched lettering.",
    )
    require(
        all(a != b for a, b in zip(first.splitlines(), second.splitlines())),
        "SCOPE",
        "Leave unchanged lines outside the proposal area. Select only the lines being rewritten.",
    )
    old, new = layer.mask, incoming.mask
    require(
        old.tobytes() != new.tobytes(),
        "NO_CHANGE",
        "No new lettering was found. Ignore changes to the surrounding scene.",
    )
    x, t, r, b = old.getbbox()
    new_left, y, q, d = new.getbbox()
    height = (d - y) / (b - t)
    ratio = weight(new) / weight(old)
    require(
        0.81 <= height <= 1.20
        and 0.68 <= ratio <= 1.46
        and abs(y - t) <= max(5, 0.14 * (b - t))
        and abs(new_left - x) <= max(10, 0.20 * (r - x)),
        "STYLE",
        "Scale, stroke weight or placement drifted. Request a closer lettering sample.",
    )
    require(border(old) > 0 and border(new) > 0, "CLIPPING", "The region cuts off the proposed lettering.")
    # Keep the same isolated initial when the text agrees and the shapes overlap.
    # Never preserve a word solely because it looks similar to another word.
    saved = []
    retained = blank(old.size)

    def initial(view, top, bottom):
        stop = top + (bottom - top) / (first.count("\n") + 1)
        candidates = [j for j, (_, v, _, z, _) in view.parts.items() if (v + z) / 2 < stop]
        return min(candidates, key=lambda j: view.parts[j][0]) if candidates else None

    a, c = initial(layer, t, b), initial(incoming, y, d)
    if a and c and first[0] == second[0] and first[0].isalpha() and len(first) > 1 and len(second) > 1:
        left, right = layer.pick([a]), incoming.pick([c])
        overlap = count(intersect(left, right)) / count(union(left, right))
        if overlap >= 0.80 and layer.parts[a][2] - layer.parts[a][0] < (r - x) * 0.52:
            kept = minus(new, right)
            if kept.getbbox() and not intersects(spread(left), kept):
                saved = [a]
                retained = left
                old, new = minus(old, left), kept
    require(
        old.getbbox() and new.getbbox(), "NO_INK", "Select the complete word or a separate graphic mask."
    )
    locked = union(protected, union(retained, layer.other))
    require(not intersects(new, spread(locked)), "COLLISION", "The new strokes run into a locked object.")
    erased = guarded(old, locked, edge)
    drawn = guarded(new, locked, edge)
    # Suppress unrelated pixels, including the replacement for the retained initial.
    safe_source = guarded(new, union(minus(incoming.mask, new), incoming.other), edge)
    drawn = intersect(drawn, safe_source)
    target = layer.underlay(erased, plate)
    # Match median stroke color while preserving the proposal's internal texture.
    # Only actual ink is corrected. Never tint the retained initial or the scene.
    wanted = ImageStat.Stat(layer.image, old).median
    found = ImageStat.Stat(edit, new).median
    shifts = [a - b for a, b in zip(wanted, found)]
    require(
        max(map(abs, shifts)) <= 22, "STYLE", "The proposed ink differs too far from the original palette."
    )
    corrected = edit.copy()
    tuned = Image.merge(
        "RGB",
        tuple(
            channel.point([min(255, max(0, k + shift)) for k in range(256)])
            for channel, shift in zip(edit.split(), shifts)
        ),
    )
    core = intersect(new, incoming.alpha.point([0] * 210 + [255] * 46))
    corrected.paste(tuned, (0, 0), core)
    target.paste(corrected, (0, 0), drawn)
    expected = union(retained, new)
    require(
        tones(target, layer.ink, layer.paper)[0].tobytes() == expected.tobytes(),
        "GHOST",
        "Unexpected ink in the new region. Inspect both images and the background.",
    )
    require(
        same_pixels(target, layer.image, retained) and same_pixels(target, corrected, new),
        "LETTER_CHANGED",
        "The isolated shapes differ from the selected lettering.",
    )
    return (
        target,
        union(erased, drawn),
        {
            "method": "visual-proposal",
            "preserved_components": saved,
            "reused_ink_pixels": count(retained),
            "proposal_ink_pixels": count(new),
            "height_ratio": round(height, 3),
            "weight_ratio": round(ratio, 3),
            "color_adjustment_rgb": shifts,
            "spelling": "visual-review-required",
        },
    )
