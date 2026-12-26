"""Build a reproducible, standalone Agent Skill ZIP from a reviewed inventory."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "brandlatch"

EXPECTED = """
LICENSE
NOTICE.md
README.md
SKILL.md
agents/openai.yaml
assets/area-picker.html
assets/layouts/editorial.json
assets/product-sample/blueberry.jpg
assets/product-sample/caramel.jpg
assets/product-sample/cookies.jpg
assets/product-sample/lemon.jpg
assets/product-sample/pistachio.jpg
assets/product-sample/products.json
assets/product-sample/raspberry.jpg
assets/product-sample/retail-style.json
assets/product-sample/retail-products.json
assets/product-sample/style.json
assets/product-sample/wordmark.png
assets/showroom/bakery.jpg
assets/showroom/citrus.jpg
assets/showroom/collection.jpg
assets/showroom/index.html
assets/showroom/series.jpg
assets/showroom/retail.png
tests/fixtures/examples/brief.json
tests/fixtures/examples/carousel.csv
tests/fixtures/examples/flat-edit.json
tests/fixtures/examples/full-bleed.json
tests/fixtures/examples/headline.json
tests/fixtures/examples/pines.png
tests/fixtures/examples/poster.json
tests/fixtures/examples/trail.json
tests/fixtures/examples/vale.png
assets/fonts/DMSerifDisplay-OFL.txt
assets/fonts/DMSerifDisplay-Regular.ttf
assets/fonts/Lato-Bold.ttf
assets/fonts/Lato-OFL.txt
tests/fixtures/tidefold/arrow.png
tests/fixtures/tidefold/brand.json
tests/fixtures/tidefold/coast.png
tests/fixtures/tidefold/emblem.png
references/brand-guide.md
references/campaigns.md
references/gpt-image.md
references/limits.md
references/revisions.md
references/setup.md
requirements.txt
scripts/brandlatch.py
scripts/latch_bleed.py
scripts/latch_core.py
scripts/latch_campaign.py
scripts/latch_products.py
scripts/latch_gallery.py
scripts/latch_ink.py
scripts/latch_master.py
scripts/latch_poster.py
scripts/latch_review.py
scripts/latch_revision.py
scripts/latch_run.py
scripts/latch_starter.py
scripts/latch_type.py
tests/test_brandlatch.py
tests/test_campaign.py
tests/test_bleed.py
tests/test_posters.py
tests/test_revisions.py
""".split()

FONT_HASHES = {
    "DMSerifDisplay-Regular.ttf": "8cc3643535edf039aa5d95440a8542735e9197e4f4b8d9303e980fefbf5ab616",
    "Lato-Bold.ttf": "8a0aace75d33794eece4b28187bfc1df0bbd2888b5d8a56e01788c8d65d16be1",
    "DMSerifDisplay-OFL.txt": "a3e5cdd67d4571dd0a24fcc968de0efde7ae97ef752daf0906e4767619dd7231",
    "Lato-OFL.txt": "74ba064d03f1f1c4a952da936c3eb71866c34404916734de3cae73b34357e59e",
}

SENSITIVE = re.compile(
    r"(?:/Users/[^/\s]+/|/home/[^/\s]+/|[A-Z]:\\Users\\|/private/var/|"
    r"BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{24,}|sk-[A-Za-z0-9_-]{24,}|"
    r"AKIA[A-Z0-9]{16}|[A-Za-z0-9.+_%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
)


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(data):
    return sha256(data).hexdigest()


def sources():
    paths = [p for p in SKILL.rglob("*") if p.name != ".DS_Store" and "__pycache__" not in p.parts]
    check(not any(p.is_symlink() for p in paths), "A link was found in the skill.")
    files = {p.relative_to(SKILL).as_posix(): p for p in paths if p.is_file()}
    check(
        len(EXPECTED) == len(set(EXPECTED)) and set(files) == set(EXPECTED), "Review the skill inventory."
    )
    result = {}
    for path in sorted(EXPECTED):
        item = files[path]
        data = item.read_bytes()
        check(0 < len(data) < 4_000_000, f"Review the size of {path}")
        if item.name in FONT_HASHES:
            check(digest(data) == FONT_HASHES[item.name], "Review font binary or license provenance.")
        elif item.suffix == ".jpg":
            with Image.open(BytesIO(data)) as img:
                img.load()
                check(
                    img.format == "JPEG"
                    and img.mode == "RGB"
                    and not img.getexif()
                    and all(
                        k == "APP0" and v.startswith(b"JFIF\0") and len(v) == 14 for k, v in img.applist
                    )
                    and set(img.info) <= {"jfif", "jfif_unit", "jfif_version", "jfif_density"},
                    f"Review metadata in {path}",
                )
        elif item.suffix == ".png":
            with Image.open(BytesIO(data)) as img:
                img.verify()
            with Image.open(BytesIO(data)) as img:
                img.load()
                check(
                    img.format == "PNG" and not img.info and not img.getexif(), f"Check metadata in {path}"
                )
        else:
            text = data.decode("utf-8")
            check(not SENSITIVE.search(text), f"Review possible private content in {path}")
            check("TODO" not in text and "FIXME" not in text, f"Unfinished entry in {path}")
        result["brandlatch/" + path] = data
    check((ROOT / "LICENSE").read_bytes() == result["brandlatch/LICENSE"], "License mismatch.")
    return result


def bundle(files):
    memory = BytesIO()
    with ZipFile(memory, "w") as archive:
        for name, data in sorted(files.items()):
            entry = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    payload = memory.getvalue()
    with ZipFile(BytesIO(payload)) as archive:
        check(
            archive.testzip() is None and archive.namelist() == sorted(files), "Archive integrity failed."
        )
        for name, raw in files.items():
            check(raw == archive.read(name), f"Archive mismatch in {name}")
    return payload


def smoke(payload):
    with tempfile.TemporaryDirectory(prefix="BrandLatch installation test ") as folder:
        temp = Path(folder)
        with ZipFile(BytesIO(payload)) as archive:
            archive.extractall(temp)
        cli = temp / "brandlatch/scripts/brandlatch.py"
        cmd = [sys.executable, "-B", str(cli), "fixture-check", "--out", str(temp / "sample run")]
        p = subprocess.run(cmd, cwd=temp, capture_output=True, timeout=180)
        check(p.returncode == 0, "Extracted demo could not complete.")
        report = json.loads(p.stdout)
        check(
            report["ok"]
            and report["outside"] == 0
            and report["verified"] == {"headline": 4, "carousel": 3, "next-post": 4},
            "Check extracted demo results.",
        )

        def invoke(*parts):
            p = subprocess.run(
                [sys.executable, "-B", str(cli), *map(str, parts)],
                cwd=temp,
                capture_output=True,
                timeout=180,
            )
            check(p.returncode == 0, "Extracted poster workflow could not complete.")
            output = json.loads(p.stdout)
            check(output.get("ok"), "Extracted poster workflow returned an error.")
            return output

        data = temp / "brandlatch/assets/product-sample"
        chooser = invoke("demo", "--out", temp / "choose")
        check(chooser["custom"] and (temp / "choose/index.html").is_file(), "Missing visual choices.")
        proposal = ["--style", data / "style.json", "--products", data / "products.json"]
        preview = invoke("style-preview", *proposal, "--out", temp / "preview")
        lock = invoke(
            "style-lock",
            *proposal,
            "--approve",
            temp / "preview",
            "--expect",
            preview["preview"],
            "--out",
            temp / "approved",
        )
        batch = [
            "--products",
            data / "products.json",
            "--lock",
            temp / "approved",
            "--expect",
            lock["style"],
        ]
        preflight = invoke("campaign-check", *batch)
        batch.extend(["--plan", preflight["plan"]])
        saved = invoke("campaign", *batch, "--out", temp / "series")
        replay = invoke(
            "verify-campaign", *batch, "--receipt", saved["receipt"], "--result", temp / "series"
        )
        check(
            replay["count"] == 6
            and len(set(replay["masters"])) == 6
            and not any(
                replay[key] for key in ("over_product", "outside", "resized", "cropped", "repeated_photos")
            ),
            "The extracted product series failed verification.",
        )
        request = temp / "correction.json"
        request.write_text(
            json.dumps(
                {
                    "id": "caramel",
                    "field": "flavor",
                    "before": "Salted Caramel",
                    "after": "Sea Salt Caramel",
                }
            ),
            encoding="utf-8",
        )
        edit = [
            *batch,
            "--from",
            temp / "series",
            "--expect-from",
            saved["receipt"],
            "--only",
            "flavor",
            "--position",
            1,
            "--request",
            request,
        ]
        change = invoke("correct-product", *edit, "--out", temp / "revision")
        proof = invoke(
            "verify-correction", *edit, "--result", temp / "revision", "--receipt", change["receipt"]
        )
        check(
            proof["outside"] == 0 and proof["treatment"]["method"] == "approved-type",
            "Recheck campaign correction.",
        )
        assets = temp / "brandlatch/tests/fixtures/examples"
        bounds = invoke("art-plan", "--style", "gallery", "--source", assets / "pines.png")
        check(len(bounds["frames"]) == 4 and bounds["common_visible_percent"], "Inspect the sample crops.")
        poster = temp / "poster check"
        opts = ["--brief", assets / "poster.json", "--origin", "supplied"]
        output = invoke("poster", *opts, "--out", poster)
        checked = invoke("verify-poster", *opts, "--result", poster, "--expect", output["receipt"])
        check(
            checked["status"] == "draft" and len(checked["images"]) == 4, "Check extracted poster replay."
        )
        full = temp / "full image test"
        request = ["--brief", assets / "full-bleed.json", "--origin", "supplied"]
        result = invoke("poster", *request, "--out", full)
        proof = invoke("verify-poster", *request, "--result", full, "--expect", result["receipt"])
        check(proof["composition"]["portrait"]["protected_regions"] == 1, "Check the protected scene.")
        before = temp / "sample run" / "lock" / "baseline" / "portrait.png"
        pinned = temp / "frozen master"
        master = invoke("freeze", "--source", before, "--origin", "supplied", "--out", pinned)
        anchor = ["--master", pinned, "--expect", master["master"]]
        invoke("check-master", *anchor, "--source", before)
        job = [*anchor, "--request", assets / "flat-edit.json", "--only", "headline"]
        revised = temp / "flat update"
        revision = invoke("revise", *job, "--out", revised)
        verified = invoke("verify-revision", *job, "--result", revised, "--receipt", revision["receipt"])
        reference = temp / "sample run" / "headline" / "images" / "01-post--portrait.png"
        check(
            verified["outside"] == 0
            and verified["treatment"]["method"] == "matched-font"
            and reference.read_bytes() == (revised / verified["image"]).read_bytes(),
            "The extracted flat edit differs from the layered reference.",
        )


def companion(source):
    """Keep MCP entry points outside the installed skill. Bundle their exact local renderer."""
    local = ROOT / "mcp"
    expected = {"README.md", "server.py", "client-test.mjs", "test_protocol.py"}
    check(local.is_dir() and not local.is_symlink(), "Verify the MCP package directory.")
    check(
        {f.name for f in local.iterdir() if f.name not in (".DS_Store", "__pycache__")} == expected,
        "Review the MCP inventory.",
    )
    files = {"skills/" + k: v for k, v in source.items()}
    for name in ["LICENSE", "SECURITY.md", *("mcp/" + item for item in sorted(expected))]:
        f = ROOT / name
        check(f.is_file() and not f.is_symlink() and 0 < f.stat().st_size < 200000, "Inspect " + name)
        data = f.read_bytes()
        check(not SENSITIVE.search(data.decode("utf-8")), "Review possible private data in " + name)
        files[name] = data
    files["README.md"] = (
        b"# BrandLatch local MCP server\n\n"
        b"Start with [local setup and limitations](mcp/README.md). Keep this folder intact. "
        b"The included skill provides the renderer. A second skill installation is unnecessary. "
        b"This is a local stdio server for a prepared project. It does not install a connector or publish an app.\n"
    )
    return {"brandlatch-local-mcp/" + k: v for k, v in files.items()}


def smoke_companion(payload):
    with tempfile.TemporaryDirectory(prefix="Local MCP archive ") as folder:
        temp = Path(folder)
        with ZipFile(BytesIO(payload)) as archive:
            archive.extractall(temp)
        base = temp / "brandlatch-local-mcp"
        p = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "mcp", "-v"],
            cwd=base,
            capture_output=True,
            timeout=180,
        )
        check(
            p.returncode == 0 and re.search(rb"Ran [1-9][0-9]* tests?", p.stderr),
            "Extracted local MCP tests failed.",
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    dest = args.out.resolve()
    check(
        not dest.is_relative_to(SKILL)
        and dest.parent.is_dir()
        and not dest.exists()
        and not args.out.is_symlink(),
        "Choose a fresh release folder outside the skill.",
    )
    source = sources()
    version = re.search(
        r'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+)"$',
        source["brandlatch/scripts/latch_core.py"].decode(),
        flags=re.MULTILINE,
    ).group(1)
    check(f'version: "{version}"' in source["brandlatch/SKILL.md"].decode(), "Version mismatch.")
    payload = bundle(source)
    check(payload == bundle(source), "Two builds differ in this environment.")
    addon = companion(source)
    local_payload = bundle(addon)
    check(local_payload == bundle(addon), "MCP builds differ in this environment.")
    local_zip = "brandlatch-local-mcp-" + version + ".zip"
    if args.smoke_test:
        smoke(payload)
        smoke_companion(local_payload)
    filename = "brandlatch-" + version + ".zip"
    inventory = {k: digest(v) for k, v in source.items()}
    dest.mkdir(mode=0o700)
    for name, data in [
        (filename, payload),
        (local_zip, local_payload),
        ("SHA256SUMS", f"{digest(payload)}  {filename}\n{digest(local_payload)}  {local_zip}\n".encode()),
        (
            "mcp-files.json",
            (json.dumps({k: digest(v) for k, v in addon.items()}, indent=2) + "\n").encode(),
        ),
        ("files.json", (json.dumps(inventory, indent=2) + "\n").encode()),
    ]:
        with (dest / name).open("xb") as f:
            f.write(data)
    check((dest / filename).read_bytes() == payload, "Release copy mismatch.")
    check((dest / local_zip).read_bytes() == local_payload, "Local MCP copy mismatch.")
    print(
        json.dumps(
            {
                "version": version,
                "archive": filename,
                "sha256": digest(payload),
                "files": len(inventory),
                "bytes": len(payload),
                "companion": local_zip,
                "companion_sha256": digest(local_payload),
                "companion_files": len(addon),
                "extracted_campaign": args.smoke_test,
                "extracted_mcp": args.smoke_test,
                "extracted_demo": args.smoke_test,
                "extracted_poster": args.smoke_test,
                "extracted_full_bleed": args.smoke_test,
                "extracted_flat_revision": args.smoke_test,
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
