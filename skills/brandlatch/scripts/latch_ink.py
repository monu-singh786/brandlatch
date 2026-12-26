"""Bounded two-color lettering analysis. No OCR, network or global changes."""

from __future__ import annotations

from collections import Counter
import re

from PIL import Image, ImageChops, ImageColor, ImageFilter, ImageStat

from latch_core import box, require

MAX_TYPE_PIXELS = 2_500_000
MAX_PARTS = 240
union = ImageChops.lighter
intersect = ImageChops.darker
minus = ImageChops.subtract


def count(mask):
    return mask.histogram()[255]


def blank(size):
    return Image.new("L", size, 0)


def intersects(a, b):
    return intersect(a, b).getbbox() is not None


def spread(mask, n=1):
    for _ in range(n):
        mask = mask.filter(ImageFilter.MaxFilter(3))
    return mask


def border(mask):
    left, top, right, bottom = mask.getbbox()
    return min(left, top, mask.width - right, mask.height - bottom)


def guarded(core, fixed, edge):
    """Expand only the requested strokes, giving all ties to frozen artwork."""
    require(core.getbbox(), "NO_INK", "No editable strokes were found in this selection.")
    require(not intersects(core, fixed), "COLLISION", "The requested strokes touch protected artwork.")
    require(border(core) > 0, "CLIPPING", "The selection clips a stroke. Check its boundary.")
    out = core
    for _ in range(edge):
        fixed = spread(fixed)
        out = union(out, minus(spread(out), fixed))
    return out


def color(value):
    require(
        isinstance(value, str) and re.fullmatch("#[0-9a-fA-F]{6}", value),
        "COLOR",
        "Use a six-digit RGB color, including the leading #.",
    )
    return ImageColor.getrgb(value)


def hexcolor(rgb):
    return "#" + bytes(rgb).hex().upper()


def distance(im, rgb):
    r, g, b = ImageChops.difference(im, Image.new("RGB", im.size, rgb)).split()
    return union(r, union(g, b))


def binary(channel, threshold):
    return channel.point([0] * threshold + [255] * (256 - threshold))


def palette(im, ink=None, paper=None):
    """Estimate a quiet background and one contrasting ink, with manual overrides."""
    small = im.copy()
    small.thumbnail((384, 384), Image.Resampling.NEAREST, reducing_gap=None)
    pixels = list(small.get_flattened_data() if hasattr(small, "get_flattened_data") else small.getdata())

    def peak(seq):
        bins = Counter(tuple(n // 16 for n in rgb) for rgb in seq)
        require(
            bins, "NO_INK", "No contrasting lettering detected. Check the region or specify both colors."
        )
        group = bins.most_common(1)[0][0]
        sample = [p for p in seq if tuple(n // 16 for n in p) == group]
        return Counter(sample).most_common(1)[0][0]

    if paper is None:
        rim = [
            p
            for i, p in enumerate(pixels)
            if i % small.width in (0, small.width - 1) or i // small.width in (0, small.height - 1)
        ]
        paper = peak(rim)
    if ink is None:
        ink = peak([p for p in pixels if max(abs(a - b) for a, b in zip(p, paper)) >= 80])
    require(
        max(abs(a - b) for a, b in zip(ink, paper)) >= 80,
        "CONTRAST",
        "The ink and background are too close for reliable isolation. Supply an explicit mask.",
    )
    return ink, paper


def tones(im, ink, paper):
    """Approximate coverage on the RGB segment from paper to ink.

    A second hue, even at the same brightness, is a barrier rather than text.
    """
    axis = [i - p for i, p in zip(ink, paper)]
    scale = 255 / sum(x * x for x in axis)
    weights = [d * scale for d in axis]
    offset = -sum(a * b for a, b in zip(weights, paper))
    alpha = im.convert("L", (*weights, offset))
    ramp = Image.new("RGB", im.size, paper)
    ramp.paste(ink, (0, 0, *im.size), alpha)
    r, g, b = ImageChops.difference(im, ramp).split()
    # High-contrast generated strokes can ring slightly past the paper color.
    # Scale the tolerance with contrast, keeping other hues out of the mask.
    tolerance = max(24, min(56, max(map(abs, axis)) // 4))
    other = binary(union(r, union(g, b)), tolerance)
    return minus(binary(alpha, 98), other), other, alpha


def components(mask):
    """Label 8-connected horizontal runs, retaining a deterministic scan order."""
    w, h = mask.size
    data = mask.tobytes()
    links, runs = [], []

    def root(i):
        while links[i] != i:
            links[i] = links[links[i]]
            i = links[i]
        return i

    prior = []
    for y in range(h):
        line = data[y * w : (y + 1) * w]
        current = []
        first = 0
        for part in re.finditer(b"\xff+", line):
            a, b = part.span()
            i = len(links)
            require(i < 70000, "BUSY", "Too many separate strokes. Select a smaller text region.")
            links.append(i)
            while first < len(prior) and prior[first][1] < a:
                first += 1
            j = first
            while j < len(prior) and prior[j][0] <= b:
                u, v = root(i), root(prior[j][2])
                links[max(u, v)] = min(u, v)
                j += 1
            runs.append((y * w + a, y * w + b))
            current.append((a, b, i))
        prior = current
    ids = {}
    labels = bytearray(len(data))
    bounds = {}
    for i, (start, end) in enumerate(runs):
        number = ids.setdefault(root(i), len(ids) + 1)
        require(number <= MAX_PARTS, "BUSY", "Too many ink components. Check the colors and selection.")
        labels[start:end] = bytes([number]) * (end - start)
        y, x = divmod(start, w)
        right = x + end - start
        detail = bounds.setdefault(number, [w, h, 0, 0, 0])
        detail[0] = min(detail[0], x)
        detail[1] = min(detail[1], y)
        detail[2] = max(detail[2], right)
        detail[3] = y + 1
        detail[4] += end - start
    require(bounds, "NO_INK", "No visible strokes with this ink. Check the selected area and color.")
    return Image.frombytes("L", mask.size, bytes(labels)), bounds


class Ink:
    def __init__(self, image, ink=None, paper=None):
        require(
            image.width * image.height <= MAX_TYPE_PIXELS,
            "SIZE",
            "Select up to 2.5 megapixels of lettering.",
        )
        self.image = image
        self.ink, self.paper = palette(image, ink, paper)
        self.mask, self.other, self.alpha = tones(image, self.ink, self.paper)
        self.labels, self.parts = components(self.mask)
        require(count(self.mask) >= 8, "NO_INK", "Too few ink pixels for a reliable match.")

    def pick(self, ids):
        require(
            isinstance(ids, list)
            and 1 <= len(ids) <= len(self.parts)
            and all(type(i) is int and i in self.parts for i in ids)
            and len(ids) == len(set(ids)),
            "PARTS",
            "Select distinct components from inspect-type.",
        )
        selected = set(ids)
        return self.labels.point([255 if i in selected else 0 for i in range(256)])

    def report(self, left, top):
        parts = [
            {"id": j, "box": [x + left, y + top, r - x, b - y], "pixels": n}
            for j, (x, y, r, b, n) in self.parts.items()
        ]
        return {"ink": hexcolor(self.ink), "paper": hexcolor(self.paper), "components": parts}

    def underlay(self, region, plate):
        """Restore just the vacated strokes. Refuse to guess hidden pictures."""
        out = self.image.copy()
        if plate is None:
            clean = minus(minus(Image.new("L", out.size, 255), spread(self.mask, 3)), self.other)
            quiet = minus(clean, binary(distance(out, self.paper), 22))
            require(
                count(clean) >= max(12, out.width * out.height // 12)
                and count(quiet) * 100 >= 95 * count(clean),
                "BACKGROUND",
                "The background varies. Use a registered clean plate or a precise artwork mask.",
            )
            # Match the actual background around the ink rather than the most
            # frequent border pixel. Borrow only low-contrast texture, never
            # another stroke, accent or object. Do not wrap at the crop edges.
            donors = minus(quiet, spread(union(self.mask, self.other), 6))
            sample = donors if count(donors) else quiet
            shade = tuple(ImageStat.Stat(out, sample).median)
            out.paste(shade, (0, 0, *out.size), region)
            if count(donors):
                donors = minus(donors, binary(distance(self.image, shade), 7))
                pending = region.copy()
                for step in (11, 23, 41, 67):
                    if pending.getbbox() is None:
                        break
                    for offset in ((step, 0), (-step, 0), (0, step), (0, -step)):
                        available = blank(out.size)
                        available.paste(donors, offset)
                        take = intersect(pending, available)
                        if take.getbbox():
                            shifted = Image.new("RGB", out.size)
                            shifted.paste(self.image, offset)
                            out.paste(shifted, (0, 0), take)
                            pending = minus(pending, take)
        else:
            out.paste(plate, (0, 0), region)
        return out


def inspect(image, rect, ink, paper):
    bounds = box(rect, image.size, "text area")
    layer = Ink(
        image.crop(bounds),
        color(ink) if ink is not None else None,
        color(paper) if paper is not None else None,
    )
    return layer.report(*bounds[:2])
