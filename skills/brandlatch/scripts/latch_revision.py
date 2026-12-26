"""A scoped change to an opaque poster. Rebuild from the saved inputs on verification."""

from __future__ import annotations

from PIL import Image, ImageDraw

from latch_core import (
    ASSETS,
    MAX_FILE,
    MAX_JSON,
    Fault,
    box,
    canonical,
    engine,
    folder,
    image_data,
    integer,
    keys,
    load_font,
    local,
    name_ok,
    parse_json,
    png,
    pretty,
    read,
    require,
    sha,
    text_ok,
)
from latch_ink import Ink, blank, color, count, hexcolor, inspect, intersects, minus
from latch_master import from_file, open_master, snapshot
from latch_review import difference, markup, page, plate
from latch_run import MAX_OUTPUT, Sink, complete, stage
from latch_type import measure_fonts, proposal, reuse


class Inputs:
    def __init__(self, path, size):
        self.root = folder(path.parent, "request folder")
        self.size = size
        self.files = {}
        self.req = parse_json(read(path, MAX_JSON, "revision request"))
        self.total = 0

    def asset(self, key, name, limit=MAX_FILE):
        data = read(local(self.root, name), limit, "local revision asset")
        self.total += len(data)
        require(self.total <= 96 * 1024 * 1024, "TOO_LARGE", "Reduce the size of the revision assets.")
        self.files[key] = sha(data)
        return data

    def image(self, key):
        data = self.asset(key, self.req[key])
        return image_data(data, key, exact=self.size, png_only=(key == "mask"))

    def faces(self):
        if "fonts" in self.req:
            names = self.req["fonts"]
            require(
                isinstance(names, list) and 1 <= len(names) <= 4,
                "FONT",
                "Choose one to four static font files.",
            )
            faces = []
            for i, name in enumerate(names, 1):
                label = f"supplied-{i}"
                require(
                    isinstance(name, str) and name.lower().endswith((".ttf", ".otf")),
                    "FONT",
                    "Use a static TTF or OTF file.",
                )
                faces.append((label, self.asset(label, name, 8 * 1024 * 1024)))
            require(
                len({sha(data) for _, data in faces}) == len(faces), "FONT", "Supply each font only once."
            )
            return faces
        return [
            (name, read(ASSETS / "fonts" / name))
            for name in ("DMSerifDisplay-Regular.ttf", "Lato-Bold.ttf")
        ]


def guards(req, size):
    boxes = req.get("protect", [])
    require(isinstance(boxes, list) and len(boxes) <= 100, "BOX", "Choose up to 100 protected areas.")
    shield = blank(size)
    for rect in boxes:
        shield.paste(255, box(rect, size, "protected area"))
    return shield


def check_request(req, only):
    common = ("field", "box")
    require(
        isinstance(req, dict) and name_ok(req.get("field")) and only == [req["field"]],
        "SCOPE",
        "The revision must agree with exactly one --only field.",
    )
    method = req.get("method", "auto")
    if method == "patch":
        keys(req, (*common, "method", "proposal"), ("protect", "mask", "outline"), "artwork change")
        require(
            ("mask" in req) != ("outline" in req), "MASK", "Choose one mask PNG or one polygon outline."
        )
        return method
    require(
        method in ("auto", "font", "reuse", "proposal"),
        "METHOD",
        "Choose auto, font, reuse, proposal or patch.",
    )
    required = (*common, "before", "after")
    optional = ("method", "protect", "ink", "paper", "plate")
    if method == "proposal":
        required += ("proposal",)
    if method in ("font", "auto"):
        optional += ("fonts", "size", "align")
    if method in ("auto", "reuse"):
        optional += ("groups",)
    if method != "font":
        optional += ("edge",)
    keys(req, required, optional, "lettering request")
    for k in ("before", "after"):
        text_ok(req[k], 100, k)
    require(req["before"] != req["after"], "NO_CHANGE", "The requested words already match the original.")
    if "size" in req:
        integer(req["size"], 6, 700, "Font size")
    if "align" in req:
        require(req["align"] in ("left", "center", "right"), "ALIGN", "Use left, center or right.")
    if method == "auto":
        require(
            not ("groups" in req and any(k in req for k in ("fonts", "size", "align"))),
            "OPTIONS",
            "Choose either original groups or a font match.",
        )
    return method


def selected_mask(inputs):
    if "mask" in inputs.req:
        bands = inputs.image("mask").split()
        require(
            bands[0].tobytes() == bands[1].tobytes() == bands[2].tobytes()
            and sum(bands[0].histogram()[1:255]) == 0,
            "MASK",
            "Use an opaque black and white PNG. White alone authorizes changes.",
        )
        return bands[0]
    points = inputs.req["outline"]
    require(isinstance(points, list) and 3 <= len(points) <= 128, "MASK", "Provide 3 to 128 vertices.")
    vertices = []
    for point in points:
        require(isinstance(point, list) and len(point) == 2, "MASK", "Each vertex needs an x and a y.")
        vertices.append(tuple(integer(k, 0, n - 1, "Vertex") for k, n in zip(point, inputs.size)))
    signed = sum(a * d - b * c for (a, b), (c, d) in zip(vertices, vertices[1:] + vertices[:1]))
    require(
        signed and len(set(vertices)) == len(vertices),
        "MASK",
        "Choose distinct vertices enclosing a visible area.",
    )
    mask = blank(inputs.size)
    ImageDraw.Draw(mask).polygon(vertices, fill=255)
    return mask


def patch(inputs, rect, shield):
    full = selected_mask(inputs)
    area = full.crop(rect)
    n = count(area)
    require(
        0 < n == count(full) < full.width * full.height,
        "MASK",
        "Keep a nonempty mask inside the requested region. Never select the whole canvas.",
    )
    require(not intersects(area, shield), "COLLISION", "The supplied mask touches protected pixels.")
    return inputs.image("proposal").crop(rect), area, {"method": "artwork-mask"}


def prepare(master, inputs, only):
    req = inputs.req
    method = check_request(req, only)
    source = master.image
    rect = box(req["box"], source.size, "revision box")
    shield = guards(req, source.size).crop(rect)
    if method == "patch":
        tile, permission, info = patch(inputs, rect, shield)
    else:
        layer = Ink(
            source.crop(rect),
            color(req["ink"]) if "ink" in req else None,
            color(req["paper"]) if "paper" in req else None,
        )
        base = inputs.image("plate").crop(rect) if "plate" in req else None
        edge = integer(req.get("edge", 3), 1, 8, "Edge width")
        result = None
        if method in ("auto", "font") and "groups" not in req:
            result = measure_fonts(layer, req, inputs.faces(), shield, base)
            if result is None and (method == "font" or any(k in req for k in ("size", "fonts", "align"))):
                raise Fault(
                    "FONT_MATCH",
                    "No font and size reproduced the original line exactly. Supply its original font or reuse its lettering.",
                )
        if method == "proposal":
            result = proposal(layer, req, shield, base, edge, inputs.image("proposal").crop(rect))
        if result is None:
            result = reuse(layer, req, shield, base, edge)
        tile, permission, info = result
        info.update(ink=hexcolor(layer.ink), paper=hexcolor(layer.paper))
    require(not intersects(permission, shield), "COLLISION", "The edit touches a protected area.")
    allowed = blank(source.size)
    allowed.paste(permission, rect)
    target = source.copy()
    target.paste(tile, rect, permission)
    return target, allowed, info, rect


def comparison(before, after):
    """Show the actual exports at phone scale. The proof uses full resolution."""
    a, b = before.copy(), after.copy()
    for panel in (a, b):
        panel.thumbnail((390, 760), Image.Resampling.LANCZOS)
    gap = 16
    column = max(120, a.width)
    sheet = Image.new("RGB", (2 * column + 3 * gap, a.height + 62), "#F6F4EE")
    draw = ImageDraw.Draw(sheet)
    font = load_font(read(ASSETS / "fonts/Lato-Bold.ttf"), 19)
    for i, (name, panel) in enumerate((("Before", a), ("After", b))):
        x = gap + i * (gap + column)
        draw.text((x, 30), name, anchor="ls", font=font, fill="#173735")
        sheet.paste(panel, (x + (column - a.width) // 2, 46))
    return sheet


def report_page(record):
    info = record["treatment"]
    descriptions = {
        "approved-type": "The approved typeface, size, alignment, baseline and color were reused. The original set stays untouched.",
        "matched-font": "The selected font, size and baseline reproduced the original line pixel for pixel.",
        "original-shapes": "The changed word reuses the original letter shapes at their original size. Check grouping and spacing.",
        "visual-proposal": "Newly drawn letters require a visual check of the spelling, type style and spacing. Font identity is unknown.",
        "artwork-mask": "Only the white pixels in the supplied selection could change. Check the subject and its edges.",
    }
    intro = (
        descriptions[info["method"]]
        + " The comparison measures RGB pixels. Inspect the actual artwork before sharing."
    )
    stats = (
        f"<p><strong>{record['changed_pixels']:,}</strong> changed pixels · "
        '<strong>0</strong> outside the allowed mask · <a href="comparison.png">Phone-size comparison ↗</a></p>'
    )
    pair = (
        '<div class="grid">'
        + plate("before/original.png", "Before")
        + plate("after/original.png", "After")
        + "</div>"
    )
    maps = (
        '<div class="grid">'
        + plate("allowed.png", "Allowed in white")
        + plate("changes.png", "Changed in red")
        + "</div>"
    )
    return page(
        record["field"],
        "One protected edit",
        intro,
        [("Compare", stats + pair), ("Check the boundary", maps)],
        record["master"],
        "revision.json",
        id_label="Master",
    )


def replay(sink, master, inputs, only, pin=None, *, composition=None):
    # Derive the mask afresh from trusted inputs, never from a result's own difference map.
    target, allowed, info, rect = prepare(master, inputs, only) if composition is None else composition
    master.emit(sink, "before/")
    after = png(target)
    if sink.compare:
        saved = read(local(sink.root, "after/original.png"), MAX_OUTPUT, "revised poster")
    else:
        saved = after
    actual = image_data(saved, "revised poster", exact=master.image.size, png_only=True)
    stats, mask = difference(master.image, actual, {only[0]: rect})
    require(
        not minus(mask, allowed).getbbox(),
        "OUTSIDE_MASK",
        "Pixels changed inside the box but outside the authorized strokes.",
    )
    require(
        target.tobytes() == actual.tobytes(),
        "INSIDE_CHANGE",
        "The revised pixels differ from the requested edit.",
    )
    require(
        stats["pixels"] > 0, "NO_CHANGE", "No visible change. Check the starting poster and selected field."
    )
    child = snapshot(target, "revision", sha(after), parent=master.id, encoded=after)
    child.emit(sink, "after/")
    sink.emit("comparison.png", png(comparison(master.image, actual)), "PREVIEW_CHANGED")
    sink.emit("allowed.png", png(allowed), "MASK_CHANGED")
    sink.emit("changes.png", png(markup(actual, {only[0]: rect}, mask)), "MAP_CHANGED")
    record = {
        "schema": "brandlatch-revision-1",
        "master": master.id,
        "after": child.id,
        "field": only[0],
        "box": inputs.req["box"],
        "request_sha256": sha(canonical(inputs.req)),
        "assets": inputs.files,
        "engine": engine(),
        "treatment": info,
        "changed_pixels": stats["pixels"],
        "outside": 0,
        "allowed_pixels": count(allowed),
        "status": "visual-review-required",
    }
    sink.emit("index.html", report_page(record), "REPORT_CHANGED")
    record["files"] = dict(sink.hashes)
    record["receipt"] = sha(canonical(record))
    if sink.compare:
        require(
            pin == record["receipt"], "WRONG_REVISION", "The saved revision ID does not match these inputs."
        )
    sink.emit("revision.json", pretty(record), "RECEIPT_CHANGED")
    sink.finish()
    return {
        k: record[k]
        for k in (
            "receipt",
            "master",
            "after",
            "field",
            "changed_pixels",
            "allowed_pixels",
            "outside",
            "treatment",
            "status",
        )
    }


def revision(opts):
    if opts.command == "inspect-type":
        master = open_master(opts.master, opts.expect)
        return {"master": master.id, **inspect(master.image, opts.box, opts.ink, opts.paper)}
    if opts.master:
        require(opts.origin is None, "OPTIONS", "Only a new source needs --origin.")
        master = open_master(opts.master, opts.expect)
    else:
        master = from_file(opts.source, opts.origin)
        require(
            opts.expect is None or opts.expect == master.id,
            "WRONG_MASTER",
            "The starting poster differs from the expected one.",
        )
    inputs = Inputs(opts.request, master.image.size)
    if opts.command == "verify-revision":
        result = complete(opts.result, "revision")
        summary = replay(Sink(result, compare=True), master, inputs, opts.only, opts.receipt)
    else:
        with stage(opts.out, [opts.master] if opts.master else []) as dest:
            summary = replay(Sink(dest), master, inputs, opts.only)
            open_master(dest / "before", master.id)
            open_master(dest / "after", summary["after"])
    return {
        **summary,
        "image": "after/original.png",
        "review": "index.html",
        "comparison": "comparison.png",
    }
