"""Plan a text-free visual, then assemble or verify a complete local poster draft.

The assistant invokes GPT Image through its host. This module intentionally has no
image-service client, secret handling, cloud calls, or automatic content uploads.
"""

from __future__ import annotations

from math import ceil, floor
from pathlib import Path
from tempfile import TemporaryDirectory

from latch_core import (
    MAX_AREA,
    MAX_CANVAS,
    MAX_JSON,
    VERSION,
    Kit,
    canonical,
    image_data,
    local,
    parse_json,
    pretty,
    read,
    require,
    sha,
)
from latch_bleed import frames as full_frames
from latch_master import snapshot
from latch_gallery import starters
from latch_review import page, plate
from latch_run import Sink, check_lock, complete, make_preview, stage
from latch_starter import selected, starter


def visible(source, style):
    """Continuous source-space crop for the cover policy used by Pillow ImageOps.fit."""
    w, h = source
    tw, th = style["box"][2:]
    if style.get("fit", "cover") == "exact":
        require((w, h) == (tw, th), "SIZE", f"This exact frame requires {tw} × {th} pixels.")
    else:
        require(
            style.get("upscale", False) or (w >= tw and h >= th),
            "RESOLUTION",
            f"This artwork is too small for a {tw} × {th} frame. Obtain a larger original.",
        )
    fx, fy = style.get("focus", [50, 50])
    scale = min(w / tw, h / th)
    cw, ch = tw * scale, th * scale
    left, top = (w - cw) * fx / 100, (h - ch) * fy / 100
    return [left / w * 100, top / h * 100, (left + cw) / w * 100, (top + ch) / h * 100]


def inward(crop):
    # Display conservative bounds to 0.1 percent, avoiding floating-point edge noise.
    return [
        ceil(v * 10 - 1e-8) / 10 if index < 2 else floor(v * 10 + 1e-8) / 10 for index, v in enumerate(crop)
    ]


def plan(opts):
    """Limit output to framing geometry. No brand, copy, artwork bytes or local paths."""
    if opts.lock:
        kit, _, _ = check_lock(opts.lock, opts.expect)
        require(
            opts.field in kit.editable and kit.editable[opts.field]["type"] == "image",
            "LOCKED_FIELD",
            "Choose an approved editable image field before requesting new artwork.",
        )
        candidates = kit.layouts
    else:
        require(opts.expect is None, "OPTIONS", "Use a trusted ID only with an existing lock.")
        require(opts.field == "scene", "FIELD", "Starter designs use the scene image field.")
        candidates = full_frames() if opts.style == "full-bleed" else starters(opts.style or "editorial")
    bleed = opts.style == "full-bleed"
    names = selected(opts.layout or (["portrait"] if bleed else sorted(candidates)), candidates, "layouts")
    slots = {name: candidates[name]["slots"][opts.field] for name in names}
    exact = {tuple(slot["box"][2:]) for slot in slots.values() if slot.get("fit") == "exact"}
    require(len(exact) <= 1, "FRAMES", "Exact image dimensions conflict. Prepare each format separately.")
    width = max(slot["box"][2] for slot in slots.values())
    height = max(slot["box"][3] for slot in slots.values())
    edge = max(width, height)
    supplied = opts.source is not None
    if supplied:
        canvas = image_data(read(opts.source, label="artwork"), "artwork").size
    elif exact:
        canvas = next(iter(exact))
    else:
        # Respect a single composition. Use a common square master across different formats.
        long_edge = max(1024, ceil(edge / 512) * 512)
        canvas = (long_edge, long_edge)
        if len(slots) == 1:
            canvas = tuple(max(n, ceil(n * long_edge / edge / 16) * 16) for n in (width, height))
        if canvas[0] * canvas[1] > MAX_AREA:
            canvas = (width, height)
        require(
            canvas[0] * canvas[1] <= MAX_AREA,
            "FRAMES",
            "A shared image would exceed the source pixel limit. Prepare the formats separately.",
        )
    frames = {}
    for name, style in slots.items():
        frames[name] = {"size": style["box"][2:], "visible_percent": inward(visible(canvas, style))}
    boxes = [item["visible_percent"] for item in frames.values()]
    common = [(max if i < 2 else min)(box[i] for box in boxes) for i in range(4)]
    shared = common if common[2] > common[0] and common[3] > common[1] else None
    return {
        "basis": "actual artwork" if supplied else "suggested canvas",
        "canvas": list(canvas),
        "exact_size": bool(exact),
        "frames": frames,
        "common_visible_percent": shared,
        "coordinates": "left, top, right, bottom",
        "guidance": "Use one continuous image with a quiet left or right side. Keep subjects off that side. No lettering or logos."
        if bleed and shared
        else "Keep the whole subject inside the common crop with breathing room. No lettering or logos."
        if shared
        else "No shared visible area. Use separate images for these formats.",
    }


def build(brief, origin, root, version=VERSION):
    """Make a complete, reviewable draft. No call to lock and no implicit design approval."""
    draft = root / "draft"
    review = root / "review"
    draft.mkdir()
    review.mkdir()
    source, composition = starter(brief, Sink(draft))
    require(not composition or version != "1.1.0", "WRONG_POSTER", "Check the full-bleed poster version.")
    kit = Kit(draft)
    design = make_preview(kit, Sink(review))
    rows = []
    for name, layout in sorted(kit.layouts.items()):
        w, h = layout["size"]
        art = plate(f"review/baseline/{name}.png", "Finished PNG")
        mask = plate(f"review/zones/{name}.png", "Editable areas")
        detail = ""
        if composition:
            d = composition[name]
            detail = (
                f"<p>Text at {d['placement'].replace('-', ' ')} · {d['headline_px']} px headline · "
                f"estimated minimum contrast {d['estimated_min_contrast']:.2f} to 1</p>"
            )
            if d["protected_regions"]:
                detail += f"<p>Keep-clear areas respected · {d['protected_regions']}</p>"
            if d["inspect_logo"]:
                detail += (
                    "<p>Inspect the supplied logo separately. The contrast check covers lettering only.</p>"
                )
            detail += f'<p><a href="draft/backgrounds/{name}.png">Inspect the background without lettering ↗</a></p>'
        rows.append((name, f"<p>{w} × {h} px</p>{detail}<div class='grid'>{art}{mask}</div>"))
    label = "GPT Image artwork" if origin == "gpt-image" else "Supplied artwork"
    summary = (
        f"{label} was selected as the source. The poster was assembled locally from the saved artwork and copy. "
        "Inspect the PNGs before sharing. This draft has no approved baseline yet."
    )
    if composition:
        summary += " Text placement was checked against the saved background. Review the subject and any logo by eye."
    sink = Sink(root)
    sink.emit(
        "index.html",
        page(kit.spec["brand"], "Poster review", summary, rows, design["template"], "poster.json"),
    )
    record = {
        "schema": 1,
        "package": version,
        "status": "draft",
        "artwork_origin_declared": origin,
        "source_sha256": source,
        "template": design["template"],
        "outputs": design["baseline"],
        "images": [f"review/baseline/{name}.png" for name in sorted(kit.layouts)],
    }
    if composition:
        record["composition"] = composition
    if version in ("1.3.0", VERSION) and origin == "gpt-image":
        # Preserve the actual output of each new composition. A frozen picture
        # grants no editing rights and leaves the layout at draft status.
        record["masters"] = {}
        for name in sorted(kit.layouts):
            data = read(review / "baseline" / (name + ".png"), MAX_CANVAS * 4, "finished poster")
            master = snapshot(
                image_data(data, "finished poster", png_only=True), "composed", sha(data), encoded=data
            )
            master.emit(sink, f"masters/{name}/")
            record["masters"][name] = master.id
    record["receipt_id"] = sha(canonical(record))
    sink.emit("poster.json", pretty(record))
    return record


def poster(opts, verify=False):
    if verify:
        actual = complete(opts.result, "poster")
        version = VERSION
        saved = parse_json(read(local(actual, "poster.json"), MAX_JSON, "poster receipt"))
        if isinstance(saved, dict) and saved.get("package") in ("1.1.0", "1.2.0", "1.3.0"):
            require(
                opts.expect and opts.expect == saved.get("receipt_id"),
                "WRONG_POSTER",
                "Use the separately saved receipt ID to recheck an earlier poster.",
            )
            version = saved["package"]
        # Reconstruct from the original brief and external files, never the poster's own draft.
        with TemporaryDirectory(prefix="brandlatch-verify-") as d:
            expected = Path(d)
            record = build(opts.brief, opts.origin, expected, version)
            compare = Sink(actual, compare=True)
            for path in sorted(expected.rglob("*")):
                if path.is_file():
                    name = path.relative_to(expected).as_posix()
                    compare.emit(name, read(path, MAX_CANVAS * 4, "expected file"), "POSTER_CHANGED")
            compare.finish()
        require(
            opts.expect is None or opts.expect == record["receipt_id"],
            "WRONG_POSTER",
            "The selected source and draft do not match the recorded poster receipt.",
        )
    else:
        with stage(opts.out) as dest:
            record = build(opts.brief, opts.origin, dest)
            for name in record["images"]:
                output = read(local(dest, name), MAX_CANVAS * 4, "poster PNG")
                info = record["outputs"][Path(name).stem]
                require(
                    sha(output) == info["png"], "IO", "A rendered poster changed before it could be saved."
                )
    return {
        "receipt": record["receipt_id"],
        "template": record["template"],
        "status": "draft",
        "images": record["images"],
        **({"masters": record["masters"]} if "masters" in record else {}),
        **({"composition": record["composition"]} if "composition" in record else {}),
        "review": "index.html",
    }
