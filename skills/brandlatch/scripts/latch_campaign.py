"""Review one style, require a pinned approval, then export or replay a batch."""

from __future__ import annotations

from html import escape
from pathlib import Path

from PIL import Image

from latch_core import (
    ASSETS,
    Fault,
    canonical,
    engine,
    folder,
    image_data,
    pixel_id,
    png,
    pretty,
    require,
    sha,
)
from latch_master import digest, snapshot
from latch_products import Style, approved, compose, product_input, products
from latch_review import page, plate
from latch_run import MAX_OUTPUT, Sink, complete, stage


def commands(sub):
    preview = sub.add_parser(
        "style-preview", help="Show one real product in a proposed style. No approval."
    )
    lock = sub.add_parser("style-lock", help="Save only the reviewed design and its fixed artwork.")
    inspect = sub.add_parser(
        "style-check", help="Recheck a saved design without looking at any new products."
    )
    plan = sub.add_parser(
        "campaign-check", help="Preflight a list of photos and text without making files."
    )
    make = sub.add_parser("campaign", help="Create a numbered set in the approved style.")
    check = sub.add_parser(
        "verify-campaign", help="Reproduce each poster from the approved style and original photos."
    )
    edit = sub.add_parser("correct-product", help="Change one variable text field on one approved product.")
    prove = sub.add_parser(
        "verify-correction", help="Replay a one-product correction from its original set."
    )
    for cmd in [edit, prove]:
        cmd.add_argument("--from", type=Path, dest="previous", required=True, help="Verified starting set.")
        cmd.add_argument("--expect-from", required=True, help="Starting campaign receipt.")
        cmd.add_argument("--position", type=int, required=True, help="One-based card number.")
        cmd.add_argument("--only", required=True, action="append", help="One variable copy field.")
        cmd.add_argument(
            "--request", type=Path, required=True, help="File with id, field, before and after."
        )
    prove.add_argument("--result", type=Path, required=True)
    prove.add_argument("--receipt", required=True, help="Saved correction receipt.")
    for cmd in [preview, lock, plan, make, check, edit, prove]:
        cmd.add_argument(
            "--products", required=True, type=Path, help="Ordered product file with local sources."
        )
    for cmd in [preview, lock]:
        cmd.add_argument(
            "--style", required=True, type=Path, help="Proposed design with fonts and fixed layers."
        )
    for cmd in [preview, lock, make, edit]:
        cmd.add_argument("--out", required=True, type=Path, help="Unused destination.")
    for cmd in [inspect, plan, make, check, edit, prove]:
        cmd.add_argument("--lock", required=True, type=Path, help="Approved style folder.")
        cmd.add_argument("--expect", required=True, help="Saved style ID, kept apart from the lock.")
    for cmd in [make, check, edit, prove]:
        cmd.add_argument("--plan", required=True, help="Exact input ID from campaign-check.")
    lock.add_argument("--approve", type=Path, required=True, help="Preview approved by the user.")
    lock.add_argument("--expect", required=True, help="Saved review ID from style-preview.")
    check.add_argument("--receipt", required=True, help="Trusted campaign receipt.")
    check.add_argument("--result", required=True, type=Path, help="Export to check.")


def pair_proof(result):
    raw = png(result)
    require(len(raw) <= MAX_OUTPUT, "SIZE", "A poster is too large.")
    reloaded = image_data(raw, exact=result.size, png_only=True)
    require(
        result.tobytes() == reloaded.tobytes(),
        "PNG",
        "The encoded product poster differs from its preview.",
    )
    return snapshot(reloaded, "composed", sha(raw), encoded=raw)


def sample(style, path, sink):
    row = products(path, style)[0]
    raw, _ = product_input(folder(path.parent), row)
    image, info = compose(style, row, raw)
    master = pair_proof(image)
    master.emit(sink, "sample/")
    fields = ", ".join(sorted(style.variables)) or "none"
    description = f"Review this photo, the typography and the fixed artwork. Variable copy fields: {fields}. Each future photo will be checked against this layout."
    sections = [
        ("First product", plate("sample/original.png", "Open the poster")),
        (
            "Creative direction",
            f"<p>{escape(style.spec['direction'])}</p><p>Check the actual photograph, brand marks and spelling. Save this style only after review.</p>",
        ),
    ]
    sink.emit(
        "index.html",
        page(
            style.spec["brand"],
            "Style preview",
            description,
            sections,
            style.identity,
            "preview.json",
            id_label="Design",
        ),
        "PREVIEW_CHANGED",
    )
    record = {
        "schema": "brandlatch-preview-1",
        "status": "draft",
        "design": style.identity,
        "first": sha(canonical(row)),
        "master": master.id,
        "report": info,
        "files": dict(sink.hashes),
    }
    review = sha(canonical(record))
    sink.emit("preview.json", pretty({**record, "preview": review}), "PREVIEW_CHANGED")
    sink.finish()
    return {
        "status": "draft",
        "preview": review,
        "master": master.id,
        "image": "sample/original.png",
        "review": "index.html",
    }


def first_use(opts):
    style = Style(opts.style)
    if opts.command == "style-preview":
        with stage(opts.out) as tmp:
            initial = sample(style, opts.products, Sink(tmp))
            require(
                sample(style, opts.products, Sink(tmp, compare=True)) == initial,
                "PREVIEW_CHANGED",
                "Recheck your first product.",
            )
        return initial
    preview = complete(opts.approve, "style preview")
    require(digest(opts.expect), "PREVIEW_ID", "Use the preview ID saved at review.")
    original = sample(style, opts.products, Sink(preview, compare=True))
    require(
        opts.expect == original["preview"], "PREVIEW_ID", "The approved preview does not match this design."
    )
    with stage(opts.out, [preview]) as tmp:
        token = style.emit(Sink(tmp), opts.expect)
        approved(tmp, token)
    return {
        "status": "approved",
        "style": token,
        "fields": sorted(style.variables),
        "size": list(style.size),
    }


def output_grid(cards):
    columns = {4: 2, 5: 5}.get(len(cards), min(3, len(cards)))
    w, h = cards[0].size
    require(
        w * h * columns * ((len(cards) + columns - 1) // columns) <= 12000000,
        "SIZE",
        "Split the contact sheet.",
    )
    sheet = Image.new("RGB", (columns * w, ((len(cards) + columns - 1) // columns) * h), "#F4F2EB")
    for index, card in enumerate(cards):
        row, column = divmod(index, columns)
        used = min(columns, len(cards) - row * columns)
        sheet.paste(card, (column * w + (columns - used) * w // 2, row * h))
    return sheet


def make_batch(style, token, path, sink=None, plan=None, receipt=None, *, capture=None):
    root = folder(path.parent, "product inputs")
    items = products(path, style)
    photos = []
    summary = []
    input_ids = []
    fixed_hash = None
    seen = set()
    duplicates = 0
    total = 0
    for index, item in enumerate(items, 1):
        try:
            raw, fingerprint = product_input(root, item)
            total += len(raw)
            require(
                total <= 256 * 1024 * 1024, "TOO_LARGE", "Split the product sources into smaller batches."
            )
            img, info = compose(style, item, raw)
            static = info["fixed_layer_coverage"]
            require(fixed_hash is None or static == fixed_hash, "DRIFT", "The fixed artwork or type moved.")
            fixed_hash = static
            input_ids.append([sha(canonical(item)), fingerprint, pixel_id(img)])
            duplicates += int(fingerprint in seen)
            seen.add(fingerprint)
            if sink:
                master = pair_proof(img)
                label = f"{index:02}-{item['id']}"
                name = f"posters/{label}.png"
                sink.emit(name, master.data, "POSTER_CHANGED")
                master.emit(sink, "masters/" + label + "/")
                info.update(master=master.id, file=name)
                if capture is not None and capture["position"] == index:
                    capture.update(row=item, raw=raw, master=master)
                thumb = img.copy()
                thumb.thumbnail((432, 540), Image.Resampling.LANCZOS)
                photos.append(thumb)
            summary.append(info)
        except Fault as err:
            raise Fault(err.code, f"Product {index:02}. {err}") from err
    pin = sha(canonical({"style": token, "items": input_ids}))
    common = {
        "count": len(summary),
        "plan": pin,
        "repeated_photos": duplicates,
        "resized": sum(q["resized"] for q in summary),
        "cropped": sum(q["cropped"] for q in summary),
    }
    if sink is None:
        return {**common, "status": "preflight", "fields": sorted(style.variables)}
    require(
        digest(plan) and plan == pin,
        "PLAN_CHANGED",
        "The list, photos or approved design changed. Run a fresh check before export.",
    )
    sink.emit("contact.png", png(output_grid(photos)), "PREVIEW_CHANGED")
    sections = [("The set", plate("contact.png", "View the full set"))]
    for k, info in enumerate(summary, 1):
        placed = "Cropped" if info["cropped"] else "Entire photo"
        scale = "resized" if info["resized"] else "native resolution"
        note = f"<p>{placed}, {scale}. Zero overlay changes in protected areas.</p>"
        sections.append((f"{k:02} · {info['id']}", note + plate(info["file"], "Open the PNG")))
    intro = "All posters use the same approved assets and type rules. Inspect cropping, labels, spelling and overall consistency before delivery. Only the individual PNGs are intended to be shared."
    sink.emit(
        "index.html",
        page(
            style.spec["brand"], "Product series", intro, sections, token, "campaign.json", id_label="Style"
        ),
        "REPORT_CHANGED",
    )
    record = {
        "schema": "brandlatch-campaign-1",
        "plan": pin,
        "style": token,
        "products": summary,
        "renderer": engine(),
        "files": dict(sink.hashes),
        "outside": 0,
        "over_product": 0,
    }
    proof = sha(canonical(record))
    if sink.compare:
        require(digest(receipt) and receipt == proof, "RECEIPT", "Select the saved campaign receipt.")
    sink.emit("campaign.json", pretty({**record, "receipt": proof}), "RECEIPT")
    sink.finish()
    return {
        **common,
        "status": "visual-review-required",
        "receipt": proof,
        "masters": [s["master"] for s in summary],
        "review": "index.html",
        "outside": 0,
        "over_product": 0,
    }


def correction(style, opts):
    """Verify the entire starting set, then re-typeset exactly one value on its original plate."""
    from types import SimpleNamespace
    from PIL import ImageChops
    from latch_core import MAX_JSON, box, integer, keys, parse_json, read
    from latch_products import MAX_SERIES
    from latch_revision import replay

    n = integer(opts.position, 1, MAX_SERIES, "Position")
    request = keys(
        parse_json(read(opts.request, MAX_JSON, "copy correction")),
        ("id", "field", "before", "after"),
        where="copy correction",
    )
    field = request["field"]
    require(
        isinstance(field, str) and opts.only == [field] and field in style.variables,
        "SCOPE",
        "Choose exactly one approved variable on the specified product.",
    )
    previous = complete(opts.previous, "product set")
    capture = {"position": n}
    make_batch(
        style,
        opts.expect,
        opts.products,
        Sink(previous, compare=True),
        opts.plan,
        opts.expect_from,
        capture=capture,
    )
    require("row" in capture, "POSITION", "Select a card present in the verified set.")
    old, raw, master = capture["row"], capture["raw"], capture["master"]
    require(
        request["id"] == old["id"] and request["before"] == old["values"][field],
        "WRONG_PRODUCT",
        "Check the product, position and exact previous words.",
    )
    require(request["before"] != request["after"], "NO_CHANGE", "The two values are the same.")
    new = {**old, "values": {**old["values"], field: request["after"]}}
    first_mask, second_mask = Image.new("L", style.size), Image.new("L", style.size)
    first, _ = compose(style, old, raw, (field, first_mask))
    require(
        first.tobytes() == master.image.tobytes(),
        "MASTER_CHANGED",
        "The original card could not be recreated.",
    )
    target, meta = compose(style, new, raw, (field, second_mask))
    allowed = ImageChops.lighter(first_mask, second_mask).point([0] + [255] * 255)
    spec = style.spec["type"][field]
    rect = box(spec["box"], style.size, field)
    info = {
        "method": "approved-type",
        "size_px": spec["size"],
        "alignment": spec["align"],
        "font_sha256": meta["fields"][field]["face"],
        "baselines": meta["fields"][field]["baselines"],
        "old_line_rgb_mismatches": 0,
        "position": n,
    }
    inputs = SimpleNamespace(
        req={**request, "box": spec["box"], "position": n},
        files={"style": opts.expect, "campaign": opts.expect_from, "plan": opts.plan},
    )

    def apply(sink, pin=None):
        return replay(sink, master, inputs, [field], pin, composition=(target, allowed, info, rect))

    if opts.command == "verify-correction":
        summary = apply(Sink(complete(opts.result, "correction"), compare=True), opts.receipt)
    else:
        with stage(opts.out, [previous, opts.lock]) as tmp:
            summary = apply(Sink(tmp))
            apply(Sink(tmp, compare=True), summary["receipt"])
    return {
        **summary,
        "image": "after/original.png",
        "review": "index.html",
        "comparison": "comparison.png",
    }


def campaign(opts):
    if opts.command in ("style-preview", "style-lock"):
        return first_use(opts)
    style = approved(opts.lock, opts.expect)
    if opts.command == "style-check":
        return {
            "status": "approved",
            "style": opts.expect,
            "size": list(style.size),
            "fit": style.fit,
            "fields": sorted(style.variables),
        }
    args = (style, opts.expect, opts.products)
    if opts.command == "campaign-check":
        return make_batch(*args)
    require(digest(opts.plan), "PLAN", "Use the saved campaign-check ID.")
    if opts.command in ("correct-product", "verify-correction"):
        return correction(style, opts)
    if opts.command == "verify-campaign":
        output = complete(opts.result, "product output")
        return make_batch(*args, Sink(output, compare=True), opts.plan, opts.receipt)
    require(opts.command == "campaign", "COMMAND", "Choose the product campaign command.")
    with stage(opts.out, [opts.lock]) as tmp:
        status = make_batch(*args, Sink(tmp), opts.plan)
        verified = make_batch(*args, Sink(tmp, compare=True), opts.plan, status["receipt"])
        require(verified == status, "REPLAY", "Product verification failed.")
    return status


def demo(out):
    """Copy offline creative references. Never generate an illustration as a fallback."""
    from latch_core import read

    samples = ASSETS / "showroom"
    inventory = ["index.html", "citrus.jpg", "bakery.jpg", "collection.jpg", "series.jpg", "retail.png"]
    with stage(out) as tmp:
        result = Sink(tmp)
        for file in inventory:
            raw = read(samples / file)
            if file.endswith((".jpg", ".png")):
                image_data(raw)
            result.emit(file, raw)
        for file in inventory:
            require(sha(read(tmp / file)) == result.hashes[file], "SAMPLE", "Demo integrity check failed.")
    return {"status": "choose-a-direction", "review": "index.html", "directions": 4, "custom": True}
