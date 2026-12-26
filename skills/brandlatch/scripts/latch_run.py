"""BrandLatch transactions, template review, export and independent verification."""

from __future__ import annotations

import csv
import io
import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from latch_core import (
    ASSETS,
    MAX_BATCH,
    MAX_CANVAS,
    MAX_FILE,
    MAX_JOB,
    MAX_JSON,
    RENDERER_VERSION,
    Fault,
    Kit,
    canonical,
    dimensions,
    folder,
    image_data,
    keys,
    local,
    name_ok,
    parse_json,
    pixel_id,
    png,
    pretty,
    read,
    require,
    sha,
)
from latch_review import difference, export_page, markup, preview_page
from latch_starter import starter

MAX_OUTPUT = MAX_CANVAS * 4
MAX_EXPORT = 640 * 1024 * 1024
MAX_RECORD = 4 * 1024 * 1024


def safe_target(path, avoid=()):
    path = Path(path).absolute()
    parent = folder(path.parent, "output parent")
    target = parent / path.name
    require(
        not target.exists() and not target.is_symlink(),
        "EXISTS",
        "Choose a new output folder. Existing work will stay untouched.",
    )
    for root in avoid:
        require(
            not target.is_relative_to(Path(root).resolve()),
            "OUTPUT",
            "Write to a new folder outside the input, review and skill folders.",
        )
    return target


@contextmanager
def stage(path, avoid=()):
    """Only publish a complete staged tree. An incomplete folder can never be a verified result."""
    dest = safe_target(path, (*avoid, ASSETS.parent))
    with tempfile.TemporaryDirectory(prefix=".brandlatch-", dir=dest.parent) as temp:
        tree = Path(temp)
        yield tree
        try:
            dest.mkdir(mode=0o700, exist_ok=False)
        except FileExistsError as exc:
            raise Fault("EXISTS", "The output folder appeared during rendering. Use a fresh name.") from exc
        pending = dest / ".pending"
        with pending.open("xb") as f:
            f.write(b"Interrupted or incomplete. Do not use this folder.\n")
        for src in sorted(tree.rglob("*")):
            node = dest / src.relative_to(tree)
            if src.is_dir():
                node.mkdir(mode=0o700)
            else:
                # Exclusive creation protects pre-existing names, including on filesystems without hard links.
                with src.open("rb") as source, node.open("xb") as output:
                    shutil.copyfileobj(source, output)
        pending.unlink()  # Only our own marker in the fresh destination.


def complete(path, label):
    result = folder(path, label)
    require(
        not (result / ".pending").exists() and not (result / ".pending").is_symlink(),
        "INCOMPLETE",
        f"The {label} was interrupted. Start with a fresh destination.",
    )
    return result


class Sink:
    """Use one encoder for writing and read-only replay. Never accept checksums supplied by the result alone."""

    def __init__(self, root, compare=False):
        self.root = Path(root)
        self.compare = compare
        self.names = set()
        self.hashes = {}
        self.bytes = 0

    def emit(self, name, data, code="ALTERED"):
        require(name not in self.names, "COLLISION", "Two outputs have the same name.")
        self.names.add(name)
        self.bytes += len(data)
        require(
            self.bytes <= MAX_EXPORT, "TOO_LARGE", "This job exceeds the output limit. Split the batch."
        )
        target = local(self.root, name)
        if self.compare:
            require(
                read(target, max(MAX_OUTPUT, len(data)), name) == data,
                code,
                f"{name} differs from the expected copy. Check the inputs and use a fresh export.",
            )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
        self.hashes[name] = sha(data)
        return self.hashes[name]

    def finish(self):
        if not self.compare:
            return
        expected_dirs = {d.as_posix() for name in self.names for d in Path(name).parents}
        for here, dirs, files in os.walk(self.root, followlinks=False, onerror=self._walk_error):
            base = Path(here)
            for part in dirs + files:
                candidate = base / part
                rel = candidate.relative_to(self.root).as_posix()
                require(not candidate.is_symlink(), "UNEXPECTED", "Unexpected link in the result.")
                if part == ".DS_Store" and candidate.is_file():
                    continue
                if part in dirs:
                    require(rel in expected_dirs, "UNEXPECTED", "Unexpected folder in the result.")
                else:
                    require(rel in self.names, "UNEXPECTED", "Unexpected file in the result.")

    @staticmethod
    def _walk_error(exc):
        raise Fault("FOLDER", "Cannot inspect all output files.") from exc


def init_kit(out, opts):
    flat = opts.flat
    with stage(out) as dest:
        sink = Sink(dest)
        if not flat:
            require(
                not any(
                    getattr(opts, key) is not None
                    for key in (
                        "box",
                        "fill",
                        "ink",
                        "size",
                        "baseline",
                        "font",
                        "align",
                        "brand",
                        "field",
                        "area",
                    )
                ),
                "OPTIONS",
                "Use --flat with the poster and its replacement settings.",
            )
        if opts.brand_kit:
            starter(opts.brand_kit, sink)
        elif not flat:
            for name in ("brand.json", "coast.png", "emblem.png", "arrow.png"):
                sink.emit(name, read(ASSETS.parent / "tests/fixtures/tidefold" / name))
            for name in (
                "Lato-Bold.ttf",
                "DMSerifDisplay-Regular.ttf",
                "Lato-OFL.txt",
                "DMSerifDisplay-OFL.txt",
            ):
                sink.emit("fonts/" + name, read(ASSETS / "fonts" / name))
        else:
            raw = read(flat, label="original poster")
            im = image_data(raw, "original poster")
            dimensions(list(im.size))
            if opts.area:
                settings = ("box", "fill", "ink", "size", "baseline", "align")
                require(
                    all(getattr(opts, key) is None for key in settings),
                    "OPTIONS",
                    "Choose either an area file or manual settings.",
                )
                area = keys(
                    parse_json(read(opts.area, MAX_JSON, "area file")),
                    ("schema", "source_sha256", "canvas", *settings),
                    where="area file",
                )
                require(
                    area["schema"] == "brandlatch-area-1"
                    and area["source_sha256"] == sha(raw)
                    and dimensions(area["canvas"]) == im.size,
                    "WRONG_SOURCE",
                    "The area belongs to a different poster or orientation. Select it again.",
                )
                for key in settings:
                    setattr(opts, key, area[key])
            require(
                all(getattr(opts, key) is not None for key in ("box", "fill", "ink", "size", "baseline")),
                "OPTIONS",
                "A flat poster needs --box, --fill, --ink, --size and --baseline.",
            )
            sink.emit("original.png", png(im))
            if opts.font:
                ext = Path(opts.font).suffix.lower()
                require(ext in (".ttf", ".otf"), "FONT", "Choose a TTF or OTF file.")
                face = "fonts/selected" + ext
                sink.emit(face, read(opts.font, label="selected font"))
            else:
                face = "fonts/DMSerifDisplay-Regular.ttf"
                sink.emit(face, read(ASSETS / face))
                sink.emit("fonts/DMSerifDisplay-OFL.txt", read(ASSETS / "fonts/DMSerifDisplay-OFL.txt"))
            field = opts.field or "headline"
            spec = {
                "schema": 1,
                "brand": opts.brand or "Imported poster",
                "palette": {"cover": opts.fill, "ink": opts.ink},
                "fonts": {"display": face},
                "fields": {field: {"type": "text", "default": None}},
                "layouts": {
                    "original": {
                        "size": list(im.size),
                        "background": {"image": "original.png"},
                        "slots": {
                            field: {
                                "box": opts.box,
                                "fill": "cover",
                                "color": "ink",
                                "font": "display",
                                "size": opts.size,
                                "baseline": opts.baseline,
                                "align": opts.align or "left",
                            }
                        },
                    }
                },
            }
            sink.emit("brand.json", pretty(spec))
        kit = Kit(dest)
    return {"brand": kit.spec["brand"], "editable": sorted(kit.editable), "layouts": sorted(kit.layouts)}


def make_preview(kit, sink):
    original = {}
    for name in sorted(kit.layouts):
        base = kit.render(name)
        original[name] = {
            "rgb": pixel_id(base),
            "png": sink.emit(f"baseline/{name}.png", png(base), "PREVIEW_CHANGED"),
        }
        sink.emit(f"zones/{name}.png", png(markup(base, kit.regions[name])), "PREVIEW_CHANGED")
    body = {"schema": 1, "material": kit.material, "baseline": original}
    body["template"] = sha(canonical(body))
    sink.emit("preview.json", pretty(body), "PREVIEW_CHANGED")
    sink.emit("index.html", preview_page(kit, body["template"]), "PREVIEW_CHANGED")
    sink.finish()
    return body


def preview(draft, out):
    kit = Kit(complete(draft, "draft"))
    with stage(out, [draft]) as dest:
        report = make_preview(kit, Sink(dest))
    return {"template": report["template"], "layouts": sorted(kit.layouts), "review": "index.html"}


def bundled_notices(kit):
    """Carry along the original notices for any bundled font used in a lock."""
    for face, notice in (
        ("DMSerifDisplay-Regular.ttf", "DMSerifDisplay-OFL.txt"),
        ("Lato-Bold.ttf", "Lato-OFL.txt"),
    ):
        if read(ASSETS / "fonts" / face) in kit.files.values():
            yield "licenses/" + notice, read(ASSETS / "fonts" / notice)


def lock(draft, reviewed, out):
    kit = Kit(complete(draft, "draft"))
    review = complete(reviewed, "review")
    report = make_preview(kit, Sink(review, compare=True))
    with stage(out, [draft, reviewed]) as dest:
        sink = Sink(dest)
        sink.emit("kit/brand.json", pretty(kit.spec))
        for name, raw in kit.files.items():
            sink.emit("kit/" + name, raw)
        for name, raw in bundled_notices(kit):
            sink.emit(name, raw)
        for name, expected in report["baseline"].items():
            file = f"baseline/{name}.png"
            raw = read(local(review, file), MAX_OUTPUT, "reviewed baseline")
            require(
                sha(raw) == expected["png"],
                "PREVIEW_CHANGED",
                "The reviewed preview changed during locking.",
            )
            sink.emit(file, raw)
        sink.emit("lock.json", pretty(report))
        check_lock(dest, report["template"])
    return {
        "template": report["template"],
        "editable": sorted(kit.editable),
        "layouts": sorted(kit.layouts),
    }


def check_lock(path, expect=None):
    root = complete(path, "lock")
    kit = Kit(local(root, "kit"))
    sink = Sink(root, compare=True)
    sink.emit("kit/brand.json", pretty(kit.spec), "LOCK_CHANGED")
    for name, raw in kit.files.items():
        sink.emit("kit/" + name, raw, "LOCK_CHANGED")
    for name, raw in bundled_notices(kit):
        sink.emit(name, raw, "LOCK_CHANGED")
    stored = parse_json(read(root / "lock.json", MAX_RECORD, "lock.json"))
    require(
        isinstance(stored, dict) and stored.get("material") == kit.material,
        "LOCK_CHANGED",
        "The template, assets or renderer changed. Restore the approved lock and environment.",
    )
    bases = {}
    original = {}
    for name in sorted(kit.layouts):
        im = kit.render(name)
        original[name] = {
            "rgb": pixel_id(im),
            "png": sink.emit(f"baseline/{name}.png", png(im), "LOCK_CHANGED"),
        }
        bases[name] = im
    body = {"schema": 1, "material": kit.material, "baseline": original}
    digest = sha(canonical(body))
    body["template"] = digest
    sink.emit("lock.json", pretty(body), "LOCK_CHANGED")
    sink.finish()
    require(
        expect is None or digest == expect, "WRONG_LOCK", "This template ID differs from the approved one."
    )
    return kit, bases, digest


def assignments(items):
    changes = {}
    for item in items:
        name, sep, value = item.partition("=")
        require(sep and name_ok(name), "FIELD", "Use --set name=value.")
        require(name not in changes, "DUPLICATE_KEY", "A field was supplied more than once.")
        changes[name] = value
    return changes


def csv_rows(raw, kit):
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader)
        require(
            header and header[0] == "id" and len(header) >= 2 and len(header) == len(set(header)),
            "CSV",
            "Begin the CSV with id followed by distinct editable field names.",
        )
        require(
            set(header[1:]) <= set(kit.editable),
            "LOCKED_FIELD",
            "A CSV column is outside the allowed fields.",
        )
        rows = []
        for line, cells in enumerate(reader, 2):
            require(len(cells) == len(header), "CSV", f"Check the column count at CSV record {line}.")
            changes = {key: value for key, value in zip(header[1:], cells[1:]) if value != ""}
            rows.append((cells[0], changes))
            require(len(rows) <= MAX_BATCH, "BATCH", f"Use at most {MAX_BATCH} rows per batch.")
        return rows
    except (UnicodeError, StopIteration, csv.Error) as exc:
        raise Fault("CSV", "Use a valid UTF-8 CSV with a header and complete records.") from exc


def requests(opts, kit):
    if opts.changes or opts.batch:
        path = Path(opts.changes or opts.batch)
        root = folder(path.parent, "request folder")
        raw = read(path, MAX_JSON, "change request")
        rows = csv_rows(raw, kit) if opts.batch else [("post", parse_json(raw))]
    else:
        root = Path.cwd()
        rows = [("post", assignments(opts.assign))]
    require(1 <= len(rows) <= MAX_BATCH, "BATCH", "Provide one or more posts.")
    seen = set()
    for row, props in rows:
        require(
            name_ok(row) and row not in seen,
            "ROW_ID",
            "Give each row a distinct lowercase id beginning with a letter.",
        )
        seen.add(row)
        require(isinstance(props, dict) and props, "EMPTY", f"Select at least one field for {row}.")
        require(
            set(props) <= set(kit.editable),
            "LOCKED_FIELD",
            "Only these fields are editable — " + ", ".join(sorted(kit.editable)) + ".",
        )
    if opts.only:
        scope = set(opts.only)
        requested = set().union(*(set(changes) for _, changes in rows))
        require(
            requested == scope and len(scope) == len(opts.only),
            "SCOPE",
            "The request does not match the exact fields selected with --only.",
        )
    return root, rows


def resolve_changes(root, changes, kit):
    data, signature = {}, {}
    byte_count = 0
    for field, value in changes.items():
        rule = kit.fields[field]
        if rule["type"] == "text":
            kit.check_text(field, value)
            data[field] = value
            signature[field] = {"text": value}
        else:
            path = local(root, value)
            require(
                path.suffix.lower() in (".jpg", ".jpeg", ".png"),
                "IMAGE",
                f"Choose a PNG or JPEG for {field}.",
            )
            raw = read(path, MAX_FILE, field)
            byte_count += len(raw)
            require(byte_count <= 96 * 1024 * 1024, "TOO_LARGE", "Use fewer or smaller images in this row.")
            data[field] = raw
            signature[field] = {"image": sha(raw)}
    return data, sha(canonical(signature))


def previous(path, row, kit, bases, template, expected):
    """Check a user-designated starting image. This is an anchor, not a signature of its origin."""
    root = complete(path, "previous export")
    receipt = parse_json(read(local(root, "receipt.json"), MAX_RECORD, "previous receipt"))
    keys(
        receipt,
        ("template", "version", "parent", "images", "receipt_id", "files"),
        where="previous receipt",
    )
    rid = receipt.pop("receipt_id")
    require(
        sha(canonical(receipt)) == rid
        and receipt["template"] == template
        and receipt["version"] == RENDERER_VERSION,
        "PARENT",
        "The previous receipt changed or belongs to another template.",
    )
    require(
        expected is None or rid == expected,
        "PARENT",
        "The starting post differs from the selected receipt ID.",
    )
    require(
        isinstance(receipt["images"], list) and 1 <= len(receipt["images"]) <= MAX_BATCH * 8,
        "PARENT",
        "Invalid previous export.",
    )
    ids = []
    files = {"index.html"}
    for item in receipt["images"]:
        require(isinstance(item, dict) and name_ok(item.get("id")), "PARENT", "Invalid previous row ID.")
        layout, order = item.get("layout"), item.get("order")
        require(
            name_ok(layout) and layout in kit.layouts and type(order) is int and 1 <= order <= MAX_BATCH,
            "PARENT",
            "Invalid previous layout or order.",
        )
        stem = f"{order:02d}-{item['id']}--{layout}.png"
        files.update((f"before/{layout}.png", f"images/{stem}", f"maps/{stem}"))
        if item["id"] not in ids:
            ids.append(item["id"])
    require(
        isinstance(receipt["files"], dict) and files == set(receipt["files"]),
        "PARENT",
        "The prior export inventory does not match its slides.",
    )
    audit = Sink(root, compare=True)
    audit.emit("receipt.json", pretty({**receipt, "receipt_id": rid}), "PARENT")
    # Check the whole prior set even when only one row was selected.
    for name in sorted(files):
        data = read(local(root, name), MAX_OUTPUT, "previous output")
        audit.bytes += len(data)
        require(
            audit.bytes <= MAX_EXPORT and sha(data) == receipt["files"][name],
            "PARENT",
            "A previous output no longer matches its record.",
        )
        audit.names.add(name)
    audit.finish()
    if row is None:
        require(len(ids) == 1, "PARENT", "Use --from-id to choose the exact starting slide in a batch.")
        row = ids[0]
    prior, position = {}, None
    for item in receipt["images"]:
        require(isinstance(item, dict), "PARENT", "Invalid prior image entry.")
        if item.get("id") != row:
            continue
        name = item.get("layout")
        require(
            name_ok(name) and name in kit.layouts and name not in prior, "PARENT", "Invalid prior layout."
        )
        order = item.get("order")
        require(
            type(order) is int and 1 <= order <= MAX_BATCH and position in (None, order),
            "PARENT",
            "Inconsistent previous slide order.",
        )
        position = order
        output = item.get("output")
        require(
            output == f"images/{position:02d}-{row}--{name}.png", "PARENT", "Invalid previous image name."
        )
        data = read(local(root, output), MAX_OUTPUT, "previous PNG")
        require(sha(data) == item.get("png"), "PARENT", "Previous image does not match its receipt.")
        im = image_data(data, "previous PNG", exact=bases[name].size, png_only=True)
        require(pixel_id(im) == item.get("rgb"), "PARENT", "The previous pixels differ from their record.")
        difference(bases[name], im, kit.regions[name])
        prior[name] = im
    require(prior, "PARENT", "Select an existing prior row with --from-id.")
    return prior, {"receipt_id": rid, "row": row, "order": position}


def export(locked, destination, opts, verify=False):
    kit, bases, template = check_lock(locked, opts.expect)
    root, rows = requests(opts, kit)
    if opts.previous:
        prior, parent = previous(opts.previous, opts.from_id, kit, bases, template, opts.expect_from)
    else:
        require(
            opts.from_id is None and opts.expect_from is None,
            "PARENT",
            "Select a starting post with --from.",
        )
        prior, parent = bases, None
    layouts = opts.layout or sorted(prior)
    require(
        len(layouts) == len(set(layouts)) and set(layouts) <= set(prior),
        "LAYOUT",
        "Choose distinct available layouts — " + ", ".join(sorted(prior)) + ".",
    )
    pixels = sum(prior[n].width * prior[n].height for n in layouts) * len(rows)
    require(
        pixels <= MAX_JOB, "TOO_LARGE", "Split the request into smaller batches or select fewer layouts."
    )
    # A one-card revision should be a drop-in replacement for that exact slide.
    if parent and not opts.batch:
        rows = [(parent["order"], parent["row"], rows[0][1])]
    else:
        rows = [(n, row, changes) for n, (row, changes) in enumerate(rows, 1)]
    avoid = [locked] + ([opts.previous] if opts.previous else [])
    if verify:
        sink = Sink(complete(destination, "result"), compare=True)
        report = replay(sink, kit, template, prior, parent, layouts, root, rows)
    else:
        with stage(destination, avoid) as dest:
            report = replay(Sink(dest), kit, template, prior, parent, layouts, root, rows)
    return {
        "template": template,
        "receipt": report["receipt_id"],
        "images": len(report["images"]),
        "changed_pixels": sum(im["pixels"] for im in report["images"]),
        "outside": sum(im["outside"] for im in report["images"]),
        "unchanged_images": sum(im["pixels"] == 0 for im in report["images"]),
        "review": "index.html",
    }


def replay(sink, kit, template, prior, parent, layouts, root, rows):
    record = {"template": template, "version": RENDERER_VERSION, "parent": parent, "images": []}
    for name in layouts:
        sink.emit(f"before/{name}.png", png(prior[name]), "BEFORE_CHANGED")
    for n, row, props in rows:
        try:
            changes, signature = resolve_changes(root, props, kit)
            for name in layouts:
                before = prior[name]
                target = kit.render(name, changes, before)
                allowed = {field: kit.regions[name][field] for field in props}
                stem = f"{n:02d}-{row}--{name}.png"
                output, map_path = f"images/{stem}", f"maps/{stem}"
                encoded = png(target)
                if sink.compare:
                    data = read(local(sink.root, output), MAX_OUTPUT, "export PNG")
                else:
                    data = encoded
                # Reopen the actual PNG. Inspect pixels first to distinguish scope errors from wrong copy.
                actual = image_data(data, "export PNG", exact=before.size, png_only=True)
                stats, mask = difference(before, actual, allowed)
                require(
                    actual.tobytes() == target.tobytes(),
                    "INSIDE_CHANGE",
                    "The content inside the allowed area differs from the exact requested edit.",
                )
                digest = sink.emit(output, encoded, "PNG_CHANGED")
                if not sink.compare:
                    require(
                        read(local(sink.root, output), MAX_OUTPUT, "written PNG") == encoded,
                        "IO",
                        "The written PNG could not be verified.",
                    )
                proof = sink.emit(map_path, png(markup(actual, allowed, mask)), "MAP_CHANGED")
                record["images"].append(
                    {
                        "id": row,
                        "order": n,
                        "layout": name,
                        "size": list(actual.size),
                        "request": signature,
                        "output": output,
                        "before": f"before/{name}.png",
                        "map": map_path,
                        "png": digest,
                        "map_sha256": proof,
                        "rgb": pixel_id(actual),
                        "before_rgb": pixel_id(before),
                        **stats,
                    }
                )
        except Fault as exc:
            raise Fault(exc.code, f"{row} — {exc}") from exc
    sink.emit("index.html", export_page(kit, record), "REPORT_CHANGED")
    record["files"] = dict(sink.hashes)
    record["receipt_id"] = sha(canonical(record))
    sink.emit("receipt.json", pretty(record), "RECEIPT_CHANGED")
    sink.finish()
    return record
