#!/usr/bin/env python3
"""Command-line entry point for BrandLatch. Local files in, verified PNGs out."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True

if sys.version_info < (3, 11):
    print('{"ok":false,"code":"PYTHON","message":"Use Python 3.11 or newer."}', file=sys.stderr)
    raise SystemExit(2)

try:
    from latch_core import ASSETS, VERSION, Fault, engine, require
    from latch_master import freeze
    from latch_poster import plan, poster
    from latch_run import check_lock, export, init_kit, lock, preview, stage
except ImportError:
    print(
        '{"ok":false,"code":"RUNTIME","message":"Use Python with Pillow and fonttools. '
        'Check that all bundled scripts are together. See references/setup.md."}',
        file=sys.stderr,
    )
    raise SystemExit(2)


class Parser(argparse.ArgumentParser):
    def parse_args(self, args=None, namespace=None):
        argv = list(sys.argv[1:] if args is None else args)
        seen = set()
        for token in argv:
            flag = token.split("=", 1)[0]
            if flag.startswith("--") and flag not in ("--set", "--layout", "--only"):
                require(flag not in seen, "DUPLICATE_OPTION", "Choose one value for each command option.")
                seen.add(flag)
        return super().parse_args(argv, namespace)

    def error(self, message):
        # Do not echo free-form input or file paths on malformed invocations.
        raise Fault("USAGE", f"Check the command options with {self.prog} --help.")


def input_args(p):
    p.add_argument("--lock", required=True, type=Path, help="Approved snapshot folder.")
    p.add_argument("--expect", help="Require this exact approved template ID.")


def change_args(p):
    input_args(p)
    changes = p.add_mutually_exclusive_group(required=True)
    changes.add_argument(
        "--set",
        action="append",
        dest="assign",
        metavar="FIELD=VALUE",
        help="Repeat for each edit. Image paths are relative to the current folder.",
    )
    changes.add_argument(
        "--changes", type=Path, help="JSON object of fields. Image paths are relative to it."
    )
    changes.add_argument(
        "--batch", type=Path, help="UTF-8 CSV, with id first. Empty cells keep the starting value."
    )
    p.add_argument(
        "--layout", action="append", help="Choose one or more layouts. Default is every starting layout."
    )
    p.add_argument(
        "--only",
        action="append",
        metavar="FIELD",
        help="Require exactly these named fields across the job. Repeat as needed.",
    )
    p.add_argument(
        "--from",
        type=Path,
        dest="previous",
        help="Start from this trusted prior export, keeping other fields.",
    )
    p.add_argument("--from-id", help="Select the starting row of a previous batch.")
    p.add_argument("--expect-from", help="Require a trusted previous receipt ID when using --from.")


def master_commands(sub):
    freeze_cmd = sub.add_parser(
        "freeze", help="Preserve the original flat poster and return its master ID."
    )
    freeze_cmd.add_argument("--source", type=Path, required=True, help="Original opaque PNG or JPEG.")
    freeze_cmd.add_argument("--origin", choices=("gpt-image", "supplied"), required=True)
    freeze_cmd.add_argument("--out", type=Path, required=True, help="New master folder.")
    check = sub.add_parser("check-master", help="Recheck a frozen poster against a trusted ID.")
    check.add_argument("--source", type=Path, help="Optionally compare the original file hash too.")
    inspect = sub.add_parser("inspect-type", help="Measure visible ink components in one text region.")
    for cmd in (check, inspect):
        cmd.add_argument("--master", type=Path, required=True, help="Frozen poster folder.")
        cmd.add_argument("--expect", required=True, help="Trusted master ID.")
    inspect.add_argument("--box", type=int, nargs=4, required=True, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    inspect.add_argument("--ink", help="Six-digit hex lettering color.")
    inspect.add_argument("--paper", help="Six-digit hex background color.")
    edit = sub.add_parser("revise", help="Freeze or verify a poster, then edit one masked field.")
    proof = sub.add_parser("verify-revision", help="Rebuild a masked edit and verify the actual files.")
    for cmd in (edit, proof):
        source = cmd.add_mutually_exclusive_group(required=True)
        source.add_argument("--master", type=Path, help="Existing frozen poster. Requires --expect.")
        source.add_argument("--source", type=Path, help="Intake the original as part of a first edit.")
        cmd.add_argument("--origin", choices=("gpt-image", "supplied"), help="Required with --source only.")
        cmd.add_argument("--expect", help="Trusted ID of the starting master.")
        cmd.add_argument("--request", type=Path, required=True, help="One local revision request JSON.")
        cmd.add_argument("--only", action="append", required=True, help="Exactly one authorized field.")
    edit.add_argument(
        "--out", type=Path, required=True, help="Fresh folder for the result and both masters."
    )
    proof.add_argument("--result", type=Path, required=True)
    proof.add_argument("--receipt", required=True, help="Trusted revision receipt ID.")


def parser():
    p = Parser(prog="brandlatch", description="Change the post. Keep the brand.", allow_abbrev=False)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)
    master_commands(sub)
    from latch_campaign import commands

    commands(sub)
    sub.add_parser(
        "doctor", help="Check dependencies, fonts and a commercial product composition in memory."
    )
    art = sub.add_parser("art-plan", help="Plan or check image framing without sending any data.")
    basis = art.add_mutually_exclusive_group()
    basis.add_argument("--style", choices=("editorial", "gallery", "full-bleed"), help="New layout style.")
    basis.add_argument("--lock", type=Path, help="Existing approved snapshot.")
    art.add_argument("--field", default="scene", help="Editable image field in the lock.")
    art.add_argument("--layout", action="append", help="Select layouts, one flag per format.")
    art.add_argument("--expect", help="Trusted template ID.")
    art.add_argument("--source", type=Path, help="Check an actual image after generation.")
    draft = sub.add_parser("poster", help="Compose complete poster PNGs from a brief and a local visual.")
    proof = sub.add_parser(
        "verify-poster", help="Replay poster creation from the brief and source artwork."
    )
    for step in [draft, proof]:
        step.add_argument(
            "--brief", type=Path, required=True, help="Local JSON brief with a scene filename."
        )
        step.add_argument(
            "--origin", choices=("supplied", "gpt-image"), required=True, help="Declared artwork origin."
        )
    draft.add_argument("--out", type=Path, required=True, help="New poster folder.")
    proof.add_argument("--result", type=Path, required=True, help="Existing poster folder.")
    proof.add_argument("--expect", help="Require this trusted poster receipt ID.")
    demo = sub.add_parser(
        "demo", help="Choose a reference, give your own direction or start from a product."
    )
    fixture = sub.add_parser("fixture-check", help="Developer regression tests for earlier templates.")
    init = sub.add_parser("init", help="Start from a brand brief or an opaque JPEG or PNG.")
    source = init.add_mutually_exclusive_group()
    source.add_argument("--test-fixture", action="store_true", help=argparse.SUPPRESS)
    source.add_argument(
        "--brand-kit", type=Path, help="Build a draft from one JSON brief and local assets."
    )
    source.add_argument("--flat", type=Path, help="Import a flat poster with one replaceable text area.")
    init.add_argument(
        "--area", type=Path, help="Use the area JSON saved by the offline area picker with --flat."
    )
    init.add_argument("--box", type=int, nargs=4, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    init.add_argument("--fill", help="Approved solid cover color, e.g. '#FAF5E9'.")
    init.add_argument("--ink", help="Text color, e.g. '#0D3734'.")
    init.add_argument("--size", type=int, help="Font size in pixels.")
    init.add_argument(
        "--baseline", type=int, help="First baseline measured from the top of the box in pixels."
    )
    init.add_argument(
        "--font", type=Path, help="Static TTF/OTF for the new text. Default DM Serif Display."
    )
    init.add_argument("--align", choices=("left", "center", "right"))
    init.add_argument("--brand", help="A label for the imported template.")
    init.add_argument("--field", help="Editable field name for the import. Default headline.")
    preview_cmd = sub.add_parser("preview", help="Render each draft with a map of changeable areas.")
    lock_cmd = sub.add_parser("lock", help="Snapshot a draft after its preview has been reviewed.")
    for step in [preview_cmd, lock_cmd]:
        step.add_argument("--kit", type=Path, required=True, help="Editable draft with brand.json.")
    lock_cmd.add_argument(
        "--approve",
        type=Path,
        required=True,
        metavar="PREVIEW",
        help="Exact preview folder approved by the user.",
    )
    check = sub.add_parser("check", help="Recheck a snapshot and list available fields.")
    input_args(check)
    render = sub.add_parser("render", help="Write new posts, change maps and a receipt.")
    verify = sub.add_parser(
        "verify", help="Replay the original request and compare a complete result, read-only."
    )
    for step in [render, verify]:
        change_args(step)
    verify.add_argument("--result", type=Path, required=True, help="Existing result folder to verify.")
    for step in [demo, fixture, init, preview_cmd, lock_cmd, render]:
        step.add_argument("--out", type=Path, required=True, help="A new folder under an existing parent.")
    for part in sub.choices.values():
        part.allow_abbrev = False
    return p


def example(out):
    """Exercise the same parser, review, lock and verification code as individual commands."""

    def run(cmd, *args):
        return execute(parser().parse_args([cmd] + [str(a) for a in args]))

    with stage(out) as work:
        draft, review, snapshot = work / "draft", work / "review", work / "lock"
        run("init", "--test-fixture", "--out", draft)
        run("preview", "--kit", draft, "--out", review)
        meta = run("lock", "--kit", draft, "--approve", review, "--out", snapshot)
        totals, ids = {}, {}
        for name, change in [
            (
                "headline",
                [
                    "--only",
                    "headline",
                    "--changes",
                    ASSETS.parent / "tests/fixtures/examples/headline.json",
                ],
            ),
            (
                "carousel",
                [
                    "--batch",
                    ASSETS.parent / "tests/fixtures/examples/carousel.csv",
                    "--layout",
                    "portrait",
                    "--only",
                    "headline",
                    "--only",
                    "scene",
                    "--only",
                    "note",
                ],
            ),
            (
                "next-post",
                [
                    "--from",
                    work / "headline",
                    "--only",
                    "note",
                    "--set",
                    "note=A new route along the cliffs",
                ],
            ),
        ]:
            if name == "next-post":
                change.extend(["--expect-from", ids["headline"]])
            args = ["--lock", snapshot, "--expect", meta["template"], *change]
            written = run("render", *args, "--out", work / name)
            checked = run("verify", *args, "--result", work / name)
            require(written == checked, "VERIFY", "The demo export did not match its replay.")
            totals[name] = checked["images"]
            ids[name] = checked["receipt"]
    return {"template": meta["template"], "verified": totals, "outside": 0, "review": "headline/index.html"}


def execute(opts):
    action = opts.command
    if action in (
        "style-preview",
        "style-lock",
        "style-check",
        "campaign-check",
        "campaign",
        "verify-campaign",
        "correct-product",
        "verify-correction",
    ):
        from latch_campaign import campaign

        return campaign(opts)
    if action == "demo":
        from latch_campaign import demo

        return demo(opts.out)
    if action in ("freeze", "check-master"):
        return freeze(opts)
    if action in ("inspect-type", "revise", "verify-revision"):
        from latch_revision import revision

        return revision(opts)
    if action == "doctor":
        import fontTools
        from latch_products import Style, compose, product_input, products
        from latch_gallery import starters

        sample = ASSETS / "product-sample"
        style = Style(sample / "style.json")
        row = products(sample / "products.json", style)[0]
        raw, _ = product_input(sample, row)
        card, info = compose(style, row, raw)
        require(
            card.size == style.size and info["over_product"] == info["outside"] == 0,
            "RUNTIME",
            "Check the sample product and the prepared interpreter.",
        )
        return {
            "renderer": engine(),
            "fonttools": fontTools.__version__,
            "layouts": sorted(starters("editorial")),
            "network": "unused",
        }
    if action == "art-plan":
        return plan(opts)
    if action in ("poster", "verify-poster"):
        return poster(opts, action == "verify-poster")
    if action == "init":
        require(
            opts.test_fixture or opts.brand_kit or opts.flat,
            "BRIEF",
            "Use demo to choose your own style, then supply a brief or original photo.",
        )
        return init_kit(opts.out, opts)
    if action == "preview":
        return preview(opts.kit, opts.out)
    if action == "lock":
        return lock(opts.kit, opts.approve, opts.out)
    if action == "check":
        kit, _, digest = check_lock(opts.lock, opts.expect)
        return {
            "template": digest,
            "editable": {k: v["type"] for k, v in kit.editable.items()},
            "layouts": {name: item["size"] for name, item in kit.layouts.items()},
        }
    if action == "render":
        return export(opts.lock, opts.out, opts)
    if action == "verify":
        return export(opts.lock, opts.result, opts, verify=True)
    require(action == "fixture-check", "COMMAND", "Choose a recognized command.")
    return example(opts.out)


def main():
    try:
        args = parser().parse_args()
        result = execute(args)
        print(json.dumps({"ok": True, "command": args.command, **result}, ensure_ascii=True))
        return 0
    except Fault as exc:
        error = {"code": exc.code, "message": str(exc)}
    except OSError:
        error = {
            "code": "IO",
            "message": "Check file access, available space and the new destination. "
            "Leave any interrupted folder unused.",
        }
    except KeyboardInterrupt:
        error = {"code": "INTERRUPTED", "message": "Interrupted. Use a fresh output folder."}
    except Exception:
        error = {
            "code": "UNEXPECTED",
            "message": "Stopped safely. Check the template and runtime with doctor.",
        }
    print(json.dumps({"ok": False, **error}, ensure_ascii=True), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
