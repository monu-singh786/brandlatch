"""Apply a reviewed product design to ordered photographs without drawing new artwork.

Product coordinates are measured on upright source pixels. Only typography, layout
and composition belong here. Every photographic and graphic layer comes from a file.
"""

from __future__ import annotations
import math

from PIL import Image, ImageChops, ImageDraw

from latch_bleed import clarity, luminance, relative
from latch_core import (
    ASSETS,
    MAX_JSON,
    MAX_KIT,
    MAX_JOB,
    box,
    canonical,
    coverage,
    dimensions,
    engine,
    fit_text,
    folder,
    image_data,
    integer,
    keys,
    load_font,
    local,
    name_ok,
    names,
    overlap,
    parse_json,
    pixel_id,
    pretty,
    read,
    require,
    sha,
    text_ok,
)
from latch_master import digest
from latch_run import Sink, complete


BUNDLED = {"bundled-display": "DMSerifDisplay-Regular.ttf", "bundled-bold": "Lato-Bold.ttf"}
ORIGINS = ("supplied", "gpt-image")
MAX_SERIES = 24


def origin(value):
    require(value in ORIGINS, "ORIGIN", "Use an original supplied file or saved GPT Image artwork.")
    return value


def file_asset(path, filename, is_font=False):
    target = local(path, filename)
    require(
        target.suffix.lower() in ((".ttf", ".otf") if is_font else (".png", ".jpg", ".jpeg")),
        "ASSET",
        "Choose a local PNG, JPEG or authorized static font.",
    )
    return read(
        target,
        12 * 1024 * 1024 if is_font else 32 * 1024 * 1024,
        "style font" if is_font else "style artwork",
    )


def checked_fit(data):
    require(
        data in ("exact", "cover", "contain"), "FIT", "Choose exact, cover or contain for product photos."
    )
    return data


class Style:
    """One version of a brand. A lock records every file, rule and placement used."""

    def __init__(self, filename, archived=False):
        root = folder(filename.parent, "style folder")
        self.spec = s = keys(
            parse_json(read(filename, MAX_JSON, "style")),
            ("schema", "brand", "direction", "size", "fit", "type"),
            ("art", "backdrop", "frame", "contrast_tenths"),
            "style",
        )
        require(s["schema"] == "brandlatch-style-1", "SCHEMA", "Use brandlatch-style-1.")
        for field, limit in [("brand", 80), ("direction", 1200)]:
            text_ok(s[field], limit, field)
        require("\n" not in s["brand"], "SCHEMA", "Use a single brand name.")
        self.size = dimensions(s["size"])
        self.fit = checked_fit(s["fit"])
        self.frame = box(s.get("frame", [0, 0, *self.size]), self.size, "product frame")
        self.threshold = integer(s.get("contrast_tenths", 30), 20, 210, "Minimum contrast") / 10
        self.saved = {}
        self.byte_size = 0
        self.area = 0
        self.fonts = {}
        self.art = []
        self.fields = []
        self.variables = set()
        self.backdrop = None
        self.fonts_used = set()
        zones = []

        def asset(name, key, font=False):
            if archived:
                raw = read(
                    local(root, "layers/" + key),
                    12 * 1024 * 1024 if font else 32 * 1024 * 1024,
                    "locked style asset",
                )
            elif font and name in BUNDLED:
                raw = read(ASSETS / "fonts" / BUNDLED[name])
            else:
                raw = file_asset(root, name, font)
            self.byte_size += len(raw)
            require(self.byte_size <= MAX_KIT, "TOO_LARGE", "Keep style files under 96 MiB.")
            self.saved[key] = raw
            return raw

        def image(layer, key):
            origin(layer["origin"])
            raw = asset(layer["file"], key)
            result = image_data(raw, "fixed artwork", alpha=key != "backdrop")
            self.area += result.width * result.height
            require(self.area <= 36000000, "SIZE", "Reduce the combined size of fixed artwork.")
            return result

        def include(rect):
            require(
                not any(overlap(rect, other) for other in zones),
                "COLLISION",
                "Your type and art slots must be separate.",
            )
            zones.append(rect)

        if "backdrop" in s:
            backdrop = keys(s["backdrop"], ("file", "origin"), where="backdrop")
            self.backdrop = image(backdrop, "backdrop")
            require(
                self.backdrop.size == self.size,
                "SIZE",
                "Use a supplied or GPT background at the approved canvas size.",
            )
        else:
            require(
                self.frame == (0, 0, *self.size),
                "BACKDROP",
                "A smaller frame requires an approved backdrop.",
            )
        art = s.get("art", [])
        require(isinstance(art, list) and len(art) <= 6, "SCHEMA", "Use up to six fixed artwork layers.")
        for i, layer in enumerate(art):
            keys(layer, ("file", "origin", "box"), ("align",), "fixed artwork")
            rect = box(layer["box"], self.size, "fixed artwork")
            include(rect)
            a, b, c, d = rect
            bitmap = image(layer, "graphic-" + str(i)).convert("RGBA")
            require(
                bitmap.getchannel("A").getbbox(), "EMPTY_LAYER", "The fixed logo or artwork is invisible."
            )
            align = layer.get("align", "center")
            require(align in ("left", "center", "right"), "ALIGN", "Choose a graphic alignment.")
            bitmap.thumbnail((c - a, d - b), Image.Resampling.LANCZOS)
            x = a + {"left": 0, "center": (c - a - bitmap.width) // 2, "right": c - a - bitmap.width}[align]
            y = b + (d - b - bitmap.height) // 2
            self.art.append(((x, y), bitmap))
        for field, spec in sorted(names(s["type"], 12, "type", minimum=0).items()):
            keys(
                spec,
                ("box", "font", "size", "baseline", "color", "align"),
                ("text", "lines", "line_height", "max_chars"),
                "type field",
            )
            rect = box(spec["box"], self.size, field)
            include(rect)
            integer(spec["size"], 6, 700, "Font size")
            integer(spec["baseline"], 1, spec["box"][3], "First baseline")
            n = integer(spec.get("lines", 1), 1, 6, "Line count")
            if n > 1 or "line_height" in spec:
                integer(spec.get("line_height"), 1, 1600, "Line height")
            limit = integer(spec.get("max_chars", 160), 1, 500, "Character limit")
            luminance(spec["color"])
            require(spec["align"] in ("left", "right", "center"), "ALIGN", "Choose left, right or center.")
            if "text" in spec:
                text_ok(spec["text"], limit, field)
            else:
                self.variables.add(field)
            name = spec["font"]
            require(isinstance(name, str), "FONT", "Supply an approved font name.")
            if name not in self.fonts:
                require(len(self.fonts) < 8, "FONT", "Use at most eight fonts.")
                data = asset(name, "face-" + str(len(self.fonts)), True)
                coverage(data)
                load_font(data, spec["size"])
                self.fonts[name] = data
            if name in BUNDLED:
                self.fonts_used.add(name)
            self.fields.append((field, rect, spec))
        require(
            self.fields or self.art or self.backdrop is not None,
            "NO_STYLE",
            "Choose copy, artwork or a backdrop to approve.",
        )
        for face in sorted(self.fonts_used):
            ofl = "DMSerifDisplay-OFL.txt" if face == "bundled-display" else "Lato-OFL.txt"
            self.saved[ofl] = read(ASSETS / "fonts" / ofl)
        self.fingerprints = {key: sha(data) for key, data in self.saved.items()}
        self.identity = sha(canonical({"design": s, "assets": self.fingerprints, "renderer": engine()}))

    def emit(self, sink, preview):
        for path, data in sorted(self.saved.items()):
            sink.emit("layers/" + path, data, "STYLE_CHANGED")
        sink.emit("style.json", pretty(self.spec), "STYLE_CHANGED")
        record = {
            "schema": "brandlatch-approved-1",
            "preview": preview,
            "design": self.identity,
            "files": self.fingerprints,
            "renderer": engine(),
        }
        token = sha(canonical(record))
        sink.emit("approval.json", pretty({**record, "style": token}), "STYLE_CHANGED")
        sink.finish()
        return token


def approved(folder_path, expected):
    require(digest(expected), "STYLE_ID", "Use the saved approval ID.")
    root = complete(folder_path, "approved style")
    rec = parse_json(read(local(root, "approval.json"), MAX_JSON, "approval"))
    require(
        isinstance(rec, dict) and rec.get("style") == expected and digest(rec.get("preview")),
        "STYLE_ID",
        "Wrong approval ID.",
    )
    style = Style(local(root, "style.json"), True)
    require(
        style.emit(Sink(root, compare=True), rec["preview"]) == expected,
        "STYLE_CHANGED",
        "Restore the approved style files.",
    )
    return style


def products(path, style):
    source = keys(
        parse_json(read(path, MAX_JSON, "products list")), ("schema", "products"), where="products"
    )
    rows = source["products"]
    require(
        source["schema"] == "brandlatch-products-1"
        and isinstance(rows, list)
        and 1 <= len(rows) <= MAX_SERIES,
        "PRODUCTS",
        "Use one to 24 ordered products in brandlatch-products-1.",
    )
    require(
        len(rows) * math.prod(style.size) <= MAX_JOB,
        "TOO_LARGE",
        "Split the campaign into smaller batches.",
    )
    seen = set()
    for row in rows:
        keys(row, ("id", "photo", "origin", "protect", "values"), ("focus",), "product")
        require(
            name_ok(row["id"]) and row["id"] not in seen, "PRODUCT_ID", "Use unique lowercase product IDs."
        )
        seen.add(row["id"])
        origin(row["origin"])
        values = row["values"]
        require(
            isinstance(values, dict) and set(values) == style.variables,
            "SCOPE",
            "Supply exactly the approved variable text fields per product.",
        )
        require(
            isinstance(row["protect"], list) and 1 <= len(row["protect"]) <= 24,
            "PROTECT",
            "Mark one or more areas that must keep the product visible.",
        )
        if "focus" in row:
            focus = row["focus"]
            require(
                style.fit == "cover" and isinstance(focus, list) and len(focus) == 2,
                "FOCUS",
                "Use focus only for an approved crop.",
            )
            for pos in focus:
                integer(pos, 0, 100, "Focus percentage")
    return rows


def product_input(root, row):
    raw = file_asset(root, row["photo"])
    return raw, sha(raw)


def place_photo(style, row, raw):
    """Map a protected upright source rectangle through a measurable crop or fit."""
    source = image_data(raw, "product", alpha=style.backdrop is not None)
    x, y, right, bottom = style.frame
    w, h = right - x, bottom - y
    iw, ih = source.size
    require(iw >= 1 and ih >= 1, "IMAGE", "An empty product cannot be placed.")
    if source.mode == "RGBA":
        require(source.getchannel("A").getbbox(), "EMPTY_LAYER", "The product is transparent.")
    left = top = 0
    r, b = iw, ih
    if style.fit == "cover":
        require(
            iw >= w and ih >= h,
            "RESOLUTION",
            "This source is smaller than the approved frame. Use a larger original.",
        )
        fx, fy = row.get("focus", [50, 50])
        if iw * h > ih * w:
            cw = round(ih * w / h)
            left = round((iw - cw) * fx / 100)
            r = left + cw
        elif iw * h < ih * w:
            ch = round(iw * h / w)
            top = round((ih - ch) * fy / 100)
            b = top + ch
        require(r > left and b > top, "SIZE", "Invalid crop.")
        tile = source.crop((left, top, r, b))
        if tile.size != (w, h):
            tile = tile.resize((w, h), Image.Resampling.LANCZOS)
    elif style.fit == "contain":
        tile = source.copy()
        tile.thumbnail((w, h), Image.Resampling.LANCZOS)
        x += (w - tile.width) // 2
        y += (h - tile.height) // 2
    else:
        require(
            source.size == (w, h),
            "SIZE",
            "Exact placement needs the approved pixel dimensions. No resize was applied.",
        )
        tile = source
    if style.backdrop is None:
        require(
            tile.size == style.size and (x, y) == (0, 0),
            "BACKDROP",
            "Leave no empty edges. Supply an approved backdrop for a smaller photograph.",
        )
        base = tile.convert("RGB")
    else:
        base = style.backdrop.copy()
        base.paste(tile, (x, y), tile.getchannel("A") if tile.mode == "RGBA" else None)
    zones = []
    for area in row["protect"]:
        a, c, d, e = box(area, source.size, "protected product")
        require(
            a >= left and c >= top and d <= r and e <= b,
            "CROP",
            "An approved product or label would be cropped. Reframe or choose contain.",
        )
        if source.mode == "RGBA":
            require(
                source.getchannel("A").crop((a, c, d, e)).getbbox(),
                "PROTECT",
                "The chosen product region is entirely transparent.",
            )
        zone = (
            x + math.floor((a - left) * tile.width / (r - left)),
            y + math.floor((c - top) * tile.height / (b - top)),
            x + math.ceil((d - left) * tile.width / (r - left)),
            y + math.ceil((e - top) * tile.height / (b - top)),
        )
        zones.append(zone)
    geometry = {
        "source_size": list(source.size),
        "visible_source_ltrb": [left, top, r, b],
        "placement_xywh": [x, y, *tile.size],
        "protected_ltrb": [list(q) for q in zones],
        "resized": tile.size != (r - left, b - top),
        "cropped": (left, top, r, b) != (0, 0, iw, ih),
        "alpha_composited": tile.mode == "RGBA",
    }
    return base, zones, geometry


def compose(style, row, raw, selected=None):
    """Render a fixed type system. Every allowed pixel comes from known layer coverage."""
    base, protected, geometry = place_photo(style, row, raw)
    result = base.copy()
    light = relative(base)
    allowed = Image.new("L", base.size)
    typography = {}
    static = Image.new("L", base.size)

    def stamp(mask, xy, artwork, is_fixed):
        here = Image.new("L", base.size)
        here.paste(mask, xy)
        require(
            not any(here.crop(zone).getbbox() for zone in protected),
            "COLLISION",
            "The design touches a protected product. Adjust its placement or choose a different photo.",
        )
        require(not ImageChops.darker(allowed, here).getbbox(), "COLLISION", "Two layers overlap.")
        x, y = xy
        region = (x, y, x + mask.width, y + mask.height)
        result.paste(artwork, region, mask)
        if not isinstance(artwork, str):
            require(
                ImageChops.difference(base.crop(region), result.crop(region)).getbbox(),
                "EMPTY_LAYER",
                "The selected graphic disappears on this photo. Review the logo and its background.",
            )
        allowed.paste(mask, xy)
        if is_fixed:
            static.paste(mask, xy)

    for position, art in style.art:
        stamp(art.getchannel("A"), position, art.convert("RGB"), True)
    for key, rect, rule in style.fields:
        fixed = "text" in rule
        value = rule["text"] if fixed else row["values"][key]
        text_ok(value, rule.get("max_chars", 160), key)
        a, b, w, h = rule["box"]
        data = style.fonts[rule["font"]]
        font, lines = fit_text(data, value, rule, (w, h), key)
        opacity = Image.new("L", (w, h))
        pen = ImageDraw.Draw(opacity)
        for spot, line in lines:
            pen.text(spot, line, font=font, fill=255, anchor="ls")
        require(opacity.getbbox(), "EMPTY_LAYER", "A type field has no visible ink.")
        ratio, _ = clarity(light, luminance(rule["color"]), rule["box"])
        require(
            ratio >= style.threshold,
            "CONTRAST",
            f"{key} lacks contrast on this photograph. Review a different placement, color or photo for the series.",
        )
        stamp(opacity, (a, b), rule["color"], fixed)
        if selected is not None and selected[0] == key:
            selected[1].paste(opacity, (a, b))
        typography[key] = {
            "size": rule["size"],
            "baselines": [b + spot[1] for spot, _ in lines],
            "face": sha(data),
            "ink": rule["color"],
            "shape": pixel_id(opacity),
            "fixed": fixed,
            "minimum_contrast": round(ratio, 2),
        }
    diff = ImageChops.difference(base, result)
    r, g, b = diff.split()
    changed = ImageChops.lighter(ImageChops.lighter(r, g), b)
    changed_count = math.prod(base.size) - changed.histogram()[0]
    outside = ImageChops.subtract(changed, allowed.point([0] + [255] * 255))
    require(not outside.getbbox(), "OUTSIDE", "The export changed outside type and fixed artwork.")
    for zone in protected:
        require(
            not diff.crop(zone).getbbox(), "PROTECTED", "The placed product changed under the lettering."
        )
    info = {
        **geometry,
        "origin": row["origin"],
        "id": row["id"],
        "photo_digest": sha(raw),
        "placed_photo_rgb": pixel_id(base),
        "fixed_layer_coverage": pixel_id(static),
        "fields": typography,
        "changed": changed_count,
        "outside": 0,
        "over_product": 0,
    }
    return result, info
