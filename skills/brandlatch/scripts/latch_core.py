"""BrandLatch rules, local input validation and pixel rendering. No I/O on import."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import unicodedata
import warnings
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps, features, __version__ as pillow
from fontTools.ttLib import TTFont

VERSION = "1.4.0"
# New design workflows do not change the original rasterizer or receipt format.
# Change this separately if previously approved pixels or replay semantics change.
RENDERER_VERSION = "1.0.0"
MAX_FILE = 32 * 1024 * 1024
MAX_JSON = 512 * 1024
MAX_AREA = 24_000_000
MAX_CANVAS = 12_000_000
MAX_KIT = 96 * 1024 * 1024
MAX_BATCH = 50
MAX_JOB = 140_000_000
NAME = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")
RESERVED = {"con", "nul", "prn", "aux"} | {s + str(i) for s in ("com", "lpt") for i in range(1, 10)}
ASSETS = Path(__file__).resolve().parent.parent / "assets"


class Fault(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(ok, code, message):
    if not ok:
        raise Fault(code, message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")


def pretty(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode(
        "utf-8"
    )


def unique(pairs):
    output = {}
    for key, value in pairs:
        require(key not in output, "DUPLICATE_KEY", "A JSON key is repeated. Keep each key once.")
        output[key] = value
    return output


def parse_json(data):
    def reject(token):
        raise Fault("JSON", "Use ordinary JSON numbers.")

    try:
        doc = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=reject)
        canonical(doc)  # Reject invalid UTF-16 escapes and out-of-range floats.
        return doc
    except (ValueError, UnicodeError, OverflowError, RecursionError) as exc:
        raise Fault("JSON", "Use valid UTF-8 JSON without comments or trailing commas.") from exc


def read(path, limit=MAX_FILE, label="input"):
    """Read a regular file once. Do not open devices, pipes or symlinks."""
    path = Path(path)
    try:
        mode = path.lstat().st_mode
        require(stat.S_ISREG(mode), "FILE_TYPE", f"{label} must be an ordinary file, without a link.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        flags |= getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as handle:
            info = os.fstat(handle.fileno())
            require(stat.S_ISREG(info.st_mode), "FILE_TYPE", f"Invalid {label}.")
            require(info.st_size <= limit, "TOO_LARGE", f"{label} exceeds its size limit.")
            data = handle.read(limit + 1)
    except (OSError, ValueError) as exc:
        raise Fault(
            "MISSING_FILE", f"Cannot read {label}. Check the selected file and its permissions."
        ) from exc
    require(0 < len(data) <= limit, "FILE_SIZE", f"{label} is empty or too large.")
    return data


def folder(path, label="folder"):
    path = Path(path)
    require(path.is_dir() and not path.is_symlink(), "FOLDER", f"Choose a local {label} without a link.")
    return path.resolve()


def local(root, name):
    """Resolve a portable, user-selected relative asset name beneath a trusted directory."""
    require(
        isinstance(name, str) and 0 < len(name) <= 250 and len(name.split("/")) <= 6,
        "PATH",
        "Use a short relative file name inside the input folder.",
    )
    path = Path(root)
    for part in name.split("/"):
        require(
            part
            and not part.startswith(".")
            and part == part.strip()
            and not part.endswith(".")
            and part.split(".")[0].lower() not in RESERVED
            and all(unicodedata.category(c)[0] != "C" and c not in '\\:*?"<>|' for c in part),
            "PATH",
            "Use a regular relative asset name. Paths cannot escape the input folder.",
        )
        path = path / part
        require(not path.is_symlink(), "PATH", "A linked file or folder is outside the allowed inputs.")
    return path


def keys(obj, required, optional=(), where="object"):
    require(isinstance(obj, dict), "SCHEMA", f"{where} must be an object.")
    missing = set(required) - set(obj)
    extra = set(obj) - set(required) - set(optional)
    require(not missing, "SCHEMA", f"Missing {', '.join(sorted(missing))} in {where}.")
    require(not extra, "SCHEMA", f"Unexpected property in {where}. Check the template reference.")
    return obj


def integer(x, lo, hi, label):
    require(type(x) is int and lo <= x <= hi, "RANGE", f"{label} must be an integer from {lo} to {hi}.")
    return x


def name_ok(s):
    return isinstance(s, str) and bool(NAME.fullmatch(s)) and s not in RESERVED


def names(obj, count, label, minimum=1):
    require(
        isinstance(obj, dict) and minimum <= len(obj) <= count and all(name_ok(s) for s in obj),
        "SCHEMA",
        f"{label} needs {minimum} to {count} lowercase names starting with a letter.",
    )
    return obj


def dimensions(s):
    require(isinstance(s, list) and len(s) == 2, "SIZE", "Use [width, height] in pixels.")
    w, h = [integer(x, 32, 8192, "Canvas edge") for x in s]
    require(w * h <= MAX_CANVAS, "SIZE", "The canvas exceeds 12 megapixels.")
    return w, h


def box(value, size, label):
    require(isinstance(value, list) and len(value) == 4, "BOX", f"{label} needs [x, y, width, height].")
    x, y, w, h = [integer(n, 0, 8192, label) for n in value]
    require(
        w > 0 and h > 0 and x + w <= size[0] and y + h <= size[1],
        "BOX",
        f"{label} extends beyond the canvas or has no area.",
    )
    return x, y, x + w, y + h


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def text_ok(s, limit, label):
    require(
        isinstance(s, str) and s.strip() and len(s) <= limit,
        "TEXT",
        f"{label} must be nonempty text of at most {limit} characters.",
    )
    require(
        all(line and line.strip() == line for line in s.split("\n")),
        "TEXT",
        f"Remove blank lines or leading and trailing spaces from {label}.",
    )
    require(
        all(
            c == "\n"
            or (
                unicodedata.category(c)[0] != "C"
                and (not c.isspace() or c == " ")
                and not 0xFE00 <= ord(c) <= 0xFE0F
                and not 0xE0100 <= ord(c) <= 0xE01EF
            )
            for c in s
        ),
        "TEXT",
        f"{label} contains a control, nonstandard space or hidden character.",
    )
    require(unicodedata.normalize("NFC", s) == s, "TEXT", f"Use precomposed Unicode (NFC) in {label}.")
    return s


def png(image):
    f = io.BytesIO()
    # Fresh pixels discard EXIF, comments, location, file names and other source metadata.
    clean = Image.frombytes(image.mode, image.size, image.tobytes())
    clean.save(f, format="PNG", compress_level=6, optimize=False)
    return f.getvalue()


def pixel_id(image):
    return sha(canonical([image.mode, *image.size]) + image.tobytes())


def image_data(raw, label="image", alpha=False, exact=None, png_only=False):
    """Load an upright, single-frame, 8-bit RGB image at a bounded resolution."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            formats = ("PNG",) if png_only else ("PNG", "JPEG")
            with Image.open(io.BytesIO(raw), formats=formats) as src:
                require(
                    src.width * src.height <= MAX_AREA and max(src.size) <= 16384,
                    "SIZE",
                    f"{label} exceeds 24 megapixels or a 16384 px edge.",
                )
                require(
                    not getattr(src, "is_animated", False) and getattr(src, "n_frames", 1) == 1,
                    "IMAGE",
                    f"Use a single still frame for {label}.",
                )
                require(
                    src.mode in ("RGB", "RGBA", "P", "L", "LA")
                    and not (src.format == "PNG" and raw[24] > 8),
                    "IMAGE",
                    f"Supply an 8-bit sRGB PNG or JPEG for {label}.",
                )
                upright = ImageOps.exif_transpose(src)
                if exact is not None:
                    require(
                        upright.size == tuple(exact),
                        "SIZE",
                        f"{label} must be exactly {exact[0]} × {exact[1]} after orientation.",
                    )
                if "A" in upright.getbands() or "transparency" in upright.info:
                    rgba = upright.convert("RGBA")
                    if alpha:
                        return rgba
                    require(
                        rgba.getchannel("A").getextrema()[0] == 255,
                        "ALPHA",
                        f"Flatten {label} on its chosen background first. Only fixed artwork can use transparency.",
                    )
                return upright.convert("RGB")
    except Fault:
        raise
    except Exception as exc:
        raise Fault("IMAGE", f"Cannot decode {label}. Use a valid still PNG or JPEG.") from exc


def engine():
    layout = features.check("raqm")
    return {
        "version": RENDERER_VERSION,
        "pillow": pillow,
        "freetype": features.version_module("freetype2"),
        "layout": "raqm" if layout else "basic",
        **({k: features.version(k) for k in ("raqm", "harfbuzz", "fribidi")} if layout else {}),
    }


@lru_cache(maxsize=12)
def coverage(data):
    try:
        with TTFont(io.BytesIO(data), lazy=True) as font:
            require(
                "fvar" not in font
                and "COLR" not in font
                and "CBDT" not in font
                and "sbix" not in font
                and "SVG " not in font,
                "FONT",
                "Choose a static, single-color TTF or OTF font.",
            )
            cmap = font.getBestCmap()
            require(cmap, "FONT", "The selected font has no Unicode character map.")
            return frozenset(cp for cp, glyph in cmap.items() if glyph != ".notdef")
    except Fault:
        raise
    except Exception as exc:
        raise Fault("FONT", "Supply a valid static Unicode TTF or OTF font.") from exc


@lru_cache(maxsize=48)
def load_font(raw, size):
    layout = ImageFont.Layout.RAQM if features.check("raqm") else ImageFont.Layout.BASIC
    try:
        return ImageFont.truetype(io.BytesIO(raw), size=size, layout_engine=layout)
    except Exception as exc:
        raise Fault(
            "FONT", "Cannot render the selected font. Check that it is a static TTF or OTF."
        ) from exc


def check_glyphs(raw, content, label):
    missing = {ord(c) for c in content if c != "\n"} - coverage(raw)
    if missing:
        first = min(missing)
        raise Fault(
            "GLYPH", f"{label} needs an unsupported character U+{first:04X}. Choose supported text."
        )
    if not features.check("raqm"):
        require(
            all(
                ord(c) < 0x300
                or 0x370 <= ord(c) < 0x530
                or 0x1E00 <= ord(c) < 0x1F00
                or 0x2000 <= ord(c) <= 0x22FF
                for c in content
            ),
            "SHAPING",
            f"{label} needs a Pillow installation with advanced text shaping.",
        )


def fit_text(raw, content, style, size, label):
    """Use fixed baselines. Measure actual ink bounds, never clip or silently shrink."""
    check_glyphs(raw, content, label)
    w, h = size
    font = load_font(raw, style["size"])
    lines = []

    def fits(line):
        left, _, right, _ = font.getbbox(line, anchor="ls")
        return right - left <= w

    for paragraph in content.split("\n"):
        if style.get("wrap", False):
            require("  " not in paragraph, "TEXT", f"Use single word spacing for wrapped text in {label}.")
            line = ""
            for word in paragraph.split(" "):
                attempt = f"{line} {word}" if line else word
                if line and not fits(attempt):
                    lines.append(line)
                    line = word
                else:
                    line = attempt
            lines.append(line)
        else:
            lines.append(paragraph)
    limit = style.get("lines", 1)
    require(
        len(lines) <= limit,
        "OVERFLOW",
        f"{label} needs {len(lines)} lines. Shorten the copy to fit {limit} at the locked font size.",
    )
    result = []
    last = 0
    for n, line in enumerate(lines):
        left, top, right, bottom = font.getbbox(line, anchor="ls")
        width = right - left
        baseline = style["baseline"] + n * style.get("line_height", 0)
        require(
            0 < width <= w,
            "OVERFLOW",
            f"{label} line {n + 1} needs {width} px. Only {w} px are available. Shorten the copy.",
        )
        require(
            top + baseline >= last and bottom + baseline <= h,
            "OVERFLOW",
            f"{label} line {n + 1} does not fit the fixed baselines. Use different copy or review a new template.",
        )
        last = bottom + baseline
        x = {"left": 0, "center": (w - width) // 2, "right": w - width}[style.get("align", "left")]
        result.append(((x - left, baseline), line))
    return font, result


def image_fit(im, size, opts, label):
    x, y = tuple(n / 100 for n in opts.get("focus", [50, 50]))
    fit = opts.get("fit", "cover")
    if fit == "exact":
        require(im.size == size, "SIZE", f"{label} needs exactly {size[0]} × {size[1]} px.")
        return im, (0, 0)
    if fit == "cover":
        require(
            opts.get("upscale", False) or (im.width >= size[0] and im.height >= size[1]),
            "RESOLUTION",
            f"{label} needs at least {size[0]} × {size[1]} px. Choose a larger picture.",
        )
        return ImageOps.fit(im, size, method=Image.Resampling.LANCZOS, centering=(x, y)), (0, 0)
    contained = ImageOps.contain(im, size, method=Image.Resampling.LANCZOS)
    return contained, (round((size[0] - contained.width) * x), round((size[1] - contained.height) * y))


class Kit:
    """Load only the named local assets and validate every layout before exporting."""

    def __init__(self, path):
        self.root = folder(path, "brand folder")
        self.spec = parse_json(read(local(self.root, "brand.json"), MAX_JSON, "brand.json"))
        spec = keys(
            self.spec, ("schema", "brand", "palette", "fonts", "fields", "layouts"), where="brand.json"
        )
        require(type(spec["schema"]) is int and spec["schema"] == 1, "SCHEMA", "Use BrandLatch schema 1.")
        text_ok(spec["brand"], 80, "brand")
        require("\n" not in spec["brand"], "SCHEMA", "Use a single line for the brand name.")
        self.palette = names(spec["palette"], 32, "palette")
        self.files = {}
        self._asset_keys = set()
        for value in self.palette.values():
            require(
                isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
                "COLOR",
                "Use six-digit hex colors such as #164D40.",
            )
        self.fonts = names(spec["fonts"], 8, "fonts", minimum=0)
        for key, value in self.fonts.items():
            raw = self.asset(value, f"{key} font", font=True)
            coverage(raw)
            load_font(raw, 14)
        self.fields = names(spec["fields"], 16, "fields")
        require("id" not in self.fields, "SCHEMA", "The id field is reserved for batch rows.")
        for field, rule in self.fields.items():
            keys(rule, ("type", "default"), ("max_chars", "case", "choices", "editable"), field)
            require(type(rule.get("editable", True)) is bool, "SCHEMA", "editable must be true or false.")
            if rule["type"] == "text":
                integer(rule.get("max_chars", 500), 1, 500, field)
                require(
                    rule.get("case", "any") in ("any", "upper", "lower"), "SCHEMA", "Unknown case rule."
                )
                if "choices" in rule:
                    opts = rule["choices"]
                    require(
                        isinstance(opts, list)
                        and 1 <= len(opts) <= 50
                        and all(isinstance(s, str) for s in opts)
                        and len(set(opts)) == len(opts),
                        "SCHEMA",
                        f"Use up to 50 distinct choices for {field}.",
                    )
                    for choice in opts:
                        self.check_text(field, choice)
                if rule["default"] is not None:
                    self.check_text(field, rule["default"])
            elif rule["type"] == "image":
                keys(rule, ("type", "default"), ("editable",), field)
                if rule["default"] is not None:
                    self.asset(rule["default"], field)
            else:
                raise Fault("SCHEMA", f"{field} needs type text or image.")
        self.editable = {k: v for k, v in self.fields.items() if v.get("editable", True)}
        require(self.editable, "SCHEMA", "Allow at least one field to be edited.")
        self.layouts = names(spec["layouts"], 8, "layouts")
        self.regions = {}
        area = 0
        for name, layout in self.layouts.items():
            keys(layout, ("size", "background", "slots"), ("fixed", "protect"), name)
            size = dimensions(layout["size"])
            area += size[0] * size[1]
            require(area <= 36_000_000, "SIZE", "Use at most 36 megapixels across layouts.")
            bg = layout["background"]
            if isinstance(bg, dict):
                keys(bg, ("image",), where="background")
                self.asset(bg["image"], f"{name} background")
            else:
                self.color(bg)
            protected = layout.get("protect", [])
            fixed = layout.get("fixed", [])
            require(
                isinstance(protected, list)
                and len(protected) <= 100
                and isinstance(fixed, list)
                and len(fixed) <= 100,
                "SCHEMA",
                "Use up to 100 protected boxes and 100 fixed elements.",
            )
            occupied = [(box(rect, size, "protected area"), "protected artwork") for rect in protected]
            for index, item in enumerate(fixed):
                label = f"{name} fixed element {index + 1}"
                require(isinstance(item, dict), "SCHEMA", f"Check {label}.")
                kind = item.get("type")
                if kind == "rect":
                    keys(item, ("type", "box", "fill"), where=label)
                    self.color(item["fill"])
                elif kind == "text":
                    self.style(item, label, fixed=True)
                    text_ok(item["text"], 500, label)
                elif kind == "image":
                    self.image_style(item, label, fixed=True)
                    self.asset(item["image"], label)
                else:
                    raise Fault("SCHEMA", f"Use rect, text or image in {label}.")
                occupied.append((box(item["box"], size, label), label))
            slots = keys(layout["slots"], self.fields, where=f"{name} slots")
            self.regions[name] = {}
            for field, slot in slots.items():
                label = f"{name}/{field}"
                rule = self.fields[field]
                if rule["type"] == "text":
                    self.style(slot, label)
                    if rule["default"] is None:
                        require(
                            "fill" in slot,
                            "FILL",
                            f"{label} needs an approved cover color for the old lettering.",
                        )
                else:
                    self.image_style(slot, label)
                if rule["default"] is None:
                    require(
                        isinstance(bg, dict),
                        "SCHEMA",
                        f"{label} can retain pixels only on a supplied background.",
                    )
                region = box(slot["box"], size, label)
                if rule["type"] == "text":
                    last = slot["baseline"] + (slot.get("lines", 1) - 1) * slot.get("line_height", 0)
                    require(
                        0 < slot["baseline"] and last <= slot["box"][3],
                        "BASELINE",
                        f"{label} has a baseline outside its editable area.",
                    )
                for prev, desc in occupied:
                    require(
                        not overlap(prev, region),
                        "OVERLAP",
                        f"{label} overlaps {desc}. Separate these boxes.",
                    )
                if field in self.editable:
                    self.regions[name][field] = region
                occupied.append((region, label))
        self.material = {
            "template": sha(canonical(spec)),
            "files": {k: sha(v) for k, v in self.files.items()},
            "renderer": engine(),
        }

    def asset(self, name, label, font=False):
        path = local(self.root, name)
        suffixes = (".otf", ".ttf") if font else (".png", ".jpg", ".jpeg")
        require(path.suffix.lower() in suffixes, "ASSET", f"Check the file type for {label}.")
        if name not in self.files:
            key = unicodedata.normalize("NFC", name).casefold()
            require(
                key not in self._asset_keys, "ASSET", "Asset names conflict on a case-insensitive disk."
            )
            data = read(path, 12 * 1024 * 1024 if font else MAX_FILE, label)
            require(
                sum(map(len, self.files.values())) + len(data) <= MAX_KIT,
                "TOO_LARGE",
                "The referenced assets exceed 96 MiB.",
            )
            self._asset_keys.add(key)
            self.files[name] = data
        return self.files[name]

    def color(self, key):
        require(
            isinstance(key, str) and key in self.palette, "COLOR", "Use a named color from the palette."
        )
        return ImageColor.getrgb(self.palette[key])

    def check_text(self, field, value):
        rule = self.fields[field]
        text_ok(value, rule.get("max_chars", 500), field)
        case = rule.get("case", "any")
        require(
            case == "any"
            or (case == "upper" and value.upper() == value)
            or (case == "lower" and value.lower() == value),
            "CASE",
            f"{field} must use {case}case. Supply the exact approved spelling.",
        )
        require(
            "choices" not in rule or value in rule["choices"],
            "CHOICE",
            f"{field} is outside its approved list.",
        )

    def style(self, item, label, fixed=False):
        keys(
            item,
            ("box", "font", "size", "baseline", "color") + (("type", "text") if fixed else ()),
            ("fill", "align", "lines", "line_height", "wrap"),
            label,
        )
        require(
            isinstance(item["font"], str) and item["font"] in self.fonts,
            "FONT",
            f"Check the font in {label}.",
        )
        integer(item["size"], 6, 700, "Font size")
        integer(item["baseline"], 0, 8192, "Baseline")
        lines = integer(item.get("lines", 1), 1, 16, "Line count")
        if lines > 1 or "line_height" in item:
            integer(item.get("line_height"), 1, 8192, "Line height")
        require(
            item.get("align", "left") in ("left", "right", "center")
            and type(item.get("wrap", False)) is bool,
            "SCHEMA",
            f"Check alignment and wrapping for {label}.",
        )
        self.color(item["color"])
        if "fill" in item:
            require(
                self.color(item["fill"]) != self.color(item["color"]),
                "COLOR",
                f"Text and fill match in {label}.",
            )

    @staticmethod
    def image_style(item, label, fixed=False):
        keys(item, ("box",) + (("type", "image") if fixed else ()), ("fit", "focus", "upscale"), label)
        fit = item.get("fit", "cover")
        require(
            fit in (("exact", "cover", "contain") if fixed else ("exact", "cover")),
            "SCHEMA",
            f"Choose an allowed image fit for {label}.",
        )
        if "focus" in item:
            focus = item["focus"]
            require(
                isinstance(focus, list) and len(focus) == 2 and fit != "exact",
                "SCHEMA",
                "Check image focus.",
            )
            for value in focus:
                integer(value, 0, 100, "Image focus")
        if "upscale" in item:
            require(
                type(item["upscale"]) is bool and fit == "cover", "SCHEMA", "Use upscale only with cover."
            )

    def paint(self, canvas, region, kind, style, value, label, fixed=False):
        x, y, right, bottom = region
        size = (right - x, bottom - y)
        layer = canvas.crop(region)
        if "fill" in style:
            layer.paste(self.color(style["fill"]), (0, 0, *size))
        if kind == "text":
            raw = self.files[self.fonts[style["font"]]]
            font, lines = fit_text(raw, value, style, size, label)
            ink = Image.new("L", size, 0)
            draw = ImageDraw.Draw(ink)
            for pos, line in lines:
                draw.text(pos, line, anchor="ls", font=font, fill=255)
            old = layer.tobytes()
            layer.paste(self.color(style["color"]), (0, 0, *size), ink)
            require(
                layer.tobytes() != old,
                "INVISIBLE",
                f"{label} would be invisible. Check the approved contrast.",
            )
        elif kind == "image":
            image = image_data(value, label, alpha=fixed)
            tile, pos = image_fit(image, size, style, label)
            layer.paste(tile, pos, tile if tile.mode == "RGBA" else None)
        require(layer.size == size, "BOX", "Unexpected layer dimensions.")
        canvas.paste(layer, region)

    def background(self, name):
        layout = self.layouts[name]
        size = tuple(layout["size"])
        bg = layout["background"]
        if isinstance(bg, dict):
            base = image_data(self.files[bg["image"]], f"{name} background", exact=size)
        else:
            base = Image.new("RGB", size, self.color(bg))
        for index, item in enumerate(layout.get("fixed", [])):
            label = f"{name} fixed element {index + 1}"
            content = self.files[item["image"]] if item["type"] == "image" else item.get("text")
            self.paint(base, box(item["box"], size, label), item["type"], item, content, label, fixed=True)
        return base

    def render(self, name, changes=None, prior=None):
        """Always repaint a requested slot from its clean underlay, never on top of old text."""
        underlay = self.background(name)
        result = prior.copy() if prior is not None else underlay.copy()
        if changes is not None:
            require(
                set(changes) <= self.editable.keys(), "LOCKED_FIELD", "Attempted to edit a locked field."
            )
        if changes is None:
            changes = {
                key: self.files[rule["default"]] if rule["type"] == "image" else rule["default"]
                for key, rule in self.fields.items()
                if rule["default"] is not None
            }
        for field, value in changes.items():
            rule = self.fields[field]
            slot = self.layouts[name]["slots"][field]
            region = box(slot["box"], underlay.size, f"{name}/{field}")
            result.paste(underlay.crop(region), region)
            self.paint(result, region, rule["type"], slot, value, f"{name}/{field}")
        return result
