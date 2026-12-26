"""Black-box tests. All files are fictional. Run from any directory with Python's unittest."""

from __future__ import annotations

import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

SKILL = Path(__file__).resolve().parents[1]
APP = SKILL / "scripts" / "brandlatch.py"
SAMPLES = SKILL / "tests/fixtures/examples"
FACE = SKILL / "assets" / "fonts" / "DMSerifDisplay-Regular.ttf"


def obj(p):
    return json.loads(p.read_text(encoding="utf-8"))


def save(p, value):
    p.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return p


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def content(path):
    return {f.relative_to(path).as_posix(): fingerprint(f) for f in path.rglob("*") if f.is_file()}


def independent_count(before, after, boxes):
    """Independent packed RGB comparison, without the renderer's mask or receipt logic."""
    with Image.open(before) as original, Image.open(after) as result:
        a, b = original.convert("RGB"), result.convert("RGB")
        assert a.size == b.size
        for x, y, w, h in boxes:
            b.paste(a.crop((x, y, x + w, y + h)), (x, y))
        assert b.tobytes() == a.tobytes(), "Pixels outside the requested boxes changed"
        count = 0
        for x, y, w, h in boxes:
            rect = x, y, x + w, y + h
            left = a.crop(rect).tobytes()
            right = result.convert("RGB").crop(rect).tobytes()
            count += sum(left[i : i + 3] != right[i : i + 3] for i in range(0, len(left), 3))
        return count


def tiny(root):
    root.mkdir()
    shutil.copyfile(FACE, root / "display.ttf")
    Image.new("RGB", (28, 28), "#211655").save(root / "symbol.png")
    Image.new("RGB", (246, 121), "#D3784F").save(root / "scene.png")
    save(
        root / "brand.json",
        {
            "schema": 1,
            "brand": "Orchard",
            "palette": {"paper": "#FCFAED", "ink": "#302444"},
            "fonts": {"title": "display.ttf"},
            "fields": {
                "title": {"type": "text", "default": "Morning", "max_chars": 60},
                "amount": {"type": "text", "default": "15", "max_chars": 5},
                "scene": {"type": "image", "default": "scene.png"},
            },
            "layouts": {
                "card": {
                    "size": [310, 290],
                    "background": "paper",
                    "protect": [[261, 12, 30, 30]],
                    "fixed": [
                        {"type": "image", "box": [14, 12, 28, 28], "image": "symbol.png", "fit": "exact"},
                        {"type": "rect", "box": [12, 52, 284, 1], "fill": "ink"},
                    ],
                    "slots": {
                        "title": {
                            "box": [12, 60, 279, 52],
                            "size": 42,
                            "baseline": 36,
                            "font": "title",
                            "color": "ink",
                        },
                        "amount": {
                            "box": [12, 118, 168, 34],
                            "size": 26,
                            "baseline": 23,
                            "font": "title",
                            "color": "ink",
                        },
                        "scene": {"box": [12, 162, 246, 121], "fit": "cover"},
                    },
                }
            },
        },
    )


class CliCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="BrandLatch CLI tests ")
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = Path(cls.scratch.name)
        cls.base = cls.root / "source kit"
        cls.review = cls.root / "review"
        cls.lock = cls.root / "approved"
        # The CLI must never need network or child processes, even on failure.
        (cls.root / "sitecustomize.py").write_text(
            "import sys\n"
            "def guard(event,args):\n"
            " if event.startswith(('socket.', 'subprocess.', 'os.system', 'os.spawn', 'os.exec')):\n"
            "  raise PermissionError('external side effects disabled in tests')\n"
            "sys.addaudithook(guard)\n",
            encoding="utf-8",
        )
        cls.env = {**os.environ, "PYTHONPATH": str(cls.root), "PYTHONDONTWRITEBYTECODE": "1"}
        tiny(cls.base)
        cls.invoke("preview", "--kit", cls.base, "--out", cls.review)
        cls.template = cls.invoke("lock", "--kit", cls.base, "--approve", cls.review, "--out", cls.lock)[
            "template"
        ]
        cls.original = content(cls.lock)

    @classmethod
    def invoke(cls, *args, error=None, cwd=None):
        p = subprocess.run(
            [sys.executable, "-B", str(APP), *map(str, args)],
            env=cls.env,
            cwd=cwd or cls.root,
            capture_output=True,
            timeout=100,
        )
        data = p.stderr if p.returncode else p.stdout
        if p.returncode not in (0, 2) or b"Traceback" in data or str(cls.root).encode() in data:
            raise AssertionError(f"Unsafe or unexpected command response: {data[:300]!r}")
        result = json.loads(data)
        if (
            bool(result["ok"]) != (error is None)
            or result.get("code") != error
            or p.returncode != (2 if error else 0)
        ):
            raise AssertionError(f"Expected {error or 'success'}, got {result}")
        return result

    def setUp(self):
        self.work = Path(tempfile.mkdtemp(dir=self.root))
        self.out = self.work / "new post"
        self.opts = [
            "--lock",
            self.lock,
            "--expect",
            self.template,
            "--only",
            "title",
            "--set",
            "title=Evening",
        ]

    def tearDown(self):
        self.assertEqual(self.original, content(self.lock), "Approved originals were edited")

    def render(self, *args, error=None):
        result = self.invoke("render", "--lock", self.lock, *args, "--out", self.out, error=error)
        if error:
            self.assertFalse(self.out.exists())
        return result

    def draft(self, edit):
        draft = self.work / "draft"
        shutil.copytree(self.base, draft)
        data = obj(draft / "brand.json")
        edit(data)
        save(draft / "brand.json", data)
        return draft

    def approve(self, draft):
        review, snapshot = self.work / "review", self.work / "snapshot"
        self.invoke("preview", "--kit", draft, "--out", review)
        self.invoke("lock", "--kit", draft, "--approve", review, "--out", snapshot)
        return snapshot


class Workflow(CliCase):
    def image(self):
        return self.out / "images" / "01-post--card.png"

    def verify(self, error=None):
        return self.invoke("verify", *self.opts, "--result", self.out, error=error)

    def test_doctor_and_real_demo(self):
        self.assertEqual(self.invoke("doctor")["layouts"], ["landscape", "portrait", "square", "story"])
        report = self.invoke("fixture-check", "--out", self.out)
        self.assertEqual(report["verified"], {"headline": 4, "carousel": 3, "next-post": 4})
        self.assertEqual(report["outside"], 0)
        spec = obj(self.out / "draft" / "brand.json")
        for entry in obj(self.out / "headline" / "receipt.json")["images"]:
            name = entry["layout"]
            box = spec["layouts"][name]["slots"]["headline"]["box"]
            count = independent_count(
                self.out / "lock" / "baseline" / (name + ".png"),
                self.out / "headline" / entry["output"],
                [box],
            )
            self.assertEqual(count, entry["pixels"])
            self.assertGreater(count, 1000)
        self.assertFalse(any(f.name == "brand.json" for f in (self.out / "headline").rglob("*")))

    def test_one_brief_freezes_picture_and_keeps_user_logo(self):
        kit = self.work / "custom"
        self.invoke("init", "--brand-kit", SAMPLES / "brief.json", "--out", kit)
        spec = obj(kit / "brand.json")
        self.assertNotIn("Tidefold", str(spec))
        self.assertNotIn("arrow.png", str(spec))
        with Image.open(kit / "logo.png") as actual, Image.open(SAMPLES / "vale.png") as source:
            self.assertEqual(source.tobytes(), actual.tobytes())
        snapshot = self.approve(kit)
        self.assertEqual(set(self.invoke("check", "--lock", snapshot)["editable"]), {"headline", "note"})
        self.invoke(
            "render",
            "--lock",
            snapshot,
            "--set",
            "scene=pines.png",
            "--out",
            self.out,
            error="LOCKED_FIELD",
        )
        self.assertFalse(self.out.exists())
        self.invoke("render", "--lock", snapshot, "--set", "headline=Valley days.", "--out", self.out)
        self.assertEqual(len(list((self.out / "images").glob("*.png"))), 4)

    def test_headline_only_and_replay_no_writes(self):
        self.invoke("render", *self.opts, "--out", self.out)
        before = content(self.out)
        report = self.verify()
        self.assertEqual(report["outside"], 0)
        self.assertEqual(before, content(self.out))
        count = independent_count(self.lock / "baseline/card.png", self.image(), [[12, 60, 279, 52]])
        self.assertGreater(count, 0)
        self.assertEqual(count, report["changed_pixels"])
        self.assertFalse(b"Evening" in (self.out / "receipt.json").read_bytes())

    def test_repeat_is_identical_and_conflict_is_safe(self):
        other = self.work / "same again"
        self.invoke("render", *self.opts, "--out", self.out)
        self.invoke("render", *self.opts, "--out", other)
        self.assertEqual(content(other), content(self.out))
        self.invoke("render", *self.opts, "--out", self.out, error="EXISTS")
        self.assertEqual(content(other), content(self.out))

    def test_concurrent_same_output(self):
        command = [sys.executable, "-B", str(APP), "render", *map(str, self.opts), "--out", str(self.out)]
        children = [
            subprocess.Popen(
                command, cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
            for _ in range(2)
        ]
        results = [x.communicate(timeout=40) for x in children]
        self.assertEqual(sorted(x.returncode for x in children), [0, 2])
        self.assertIn(b"EXISTS", b"".join(stderr for _, stderr in results))
        self.verify()

    def test_wrong_starting_id(self):
        self.render("--set", "title=Night", "--expect", "0" * 64, error="WRONG_LOCK")

    def test_no_visual_change_is_labeled(self):
        report = self.render("--set", "title=Morning")
        self.assertEqual(report["changed_pixels"], 0)
        self.assertEqual(report["unchanged_images"], 1)
        self.assertIn("No visible change", (self.out / "index.html").read_text(encoding="utf-8"))

    def test_repeated_edits_inherit_only_from_selected_version(self):
        first = self.work / "first"
        self.invoke("render", *self.opts, "--out", first)
        self.render("--from", first, "--only", "amount", "--set", "amount=0")
        count = independent_count(first / "images/01-post--card.png", self.image(), [[12, 118, 168, 34]])
        self.assertGreater(count, 0)
        self.invoke(
            "verify", "--lock", self.lock, "--from", first, "--set", "amount=0", "--result", self.out
        )
        self.invoke(
            "verify", "--lock", self.lock, "--set", "amount=0", "--result", self.out, error="BEFORE_CHANGED"
        )
        self.invoke(
            "render",
            "--lock",
            self.lock,
            "--set",
            "title=Evening",
            "--set",
            "amount=0",
            "--out",
            self.work / "direct",
        )
        self.assertEqual(
            fingerprint(self.image()), fingerprint(self.work / "direct/images/01-post--card.png")
        )

    def test_previous_tamper_stops(self):
        first = self.work / "first"
        self.invoke("render", *self.opts, "--out", first)
        (first / "images/01-post--card.png").write_bytes(b"changed")
        self.render("--from", first, "--set", "amount=0", error="PARENT")

    def test_wrong_prior_receipt_id_stops(self):
        first = self.work / "first"
        meta = self.invoke("render", *self.opts, "--out", first)
        self.render("--from", first, "--expect-from", "0" * 64, "--set", "amount=2", error="PARENT")
        self.render("--from", first, "--expect-from", meta["receipt"], "--set", "amount=2")

    def test_conflicting_arguments_do_not_select_the_last_value(self):
        self.render("--from-id", "second", "--from-id=first", "--set", "title=Hi", error="DUPLICATE_OPTION")
        self.render(
            "--expect", "0" * 64, "--expect", self.template, "--set", "title=Hi", error="DUPLICATE_OPTION"
        )

    def test_prior_batch_rechecks_unselected_files_and_report(self):
        batch = self.work / "batch.csv"
        batch.write_text("id,title\nfirst,Dawn\nsecond,Dusk\n", encoding="utf-8")
        first = self.work / "first"
        self.invoke("render", "--lock", self.lock, "--batch", batch, "--out", first)
        args = ["--from", first, "--from-id", "second", "--set", "amount=3"]
        for name in (
            "images/01-first--card.png",
            "index.html",
            "before/card.png",
            "maps/02-second--card.png",
        ):
            original = (first / name).read_bytes()
            (first / name).write_bytes(b"changed")
            self.render(*args, error="PARENT")
            (first / name).write_bytes(original)
        (first / "stray.jpg").write_bytes(b"extra")
        self.render(*args, error="UNEXPECTED")

    def test_header_order_blanks_zeros_and_batch_selection(self):
        batch = self.work / "posts.csv"
        with batch.open("w", encoding="utf-8-sig", newline="") as stream:
            rows = csv.writer(stream)
            rows.writerows([["id", "title", "amount"], ["z-last", "Dawn, dusk", ""], ["a-first", "", "0"]])
        self.render("--batch", batch, "--only", "title", "--only", "amount")
        entries = obj(self.out / "receipt.json")["images"]
        self.assertEqual([i["id"] for i in entries], ["z-last", "a-first"])
        self.assertEqual(list(entries[0]["fields"]), ["title"])
        self.assertEqual(list(entries[1]["fields"]), ["amount"])
        self.invoke("verify", "--batch", batch, "--lock", self.lock, "--result", self.out)
        child = self.work / "child"
        self.invoke(
            "render",
            "--lock",
            self.lock,
            "--set",
            "title=Dusk",
            "--from",
            self.out,
            "--from-id",
            "a-first",
            "--out",
            child,
        )
        self.assertGreater(
            independent_count(
                self.out / entries[1]["output"], child / "images/02-a-first--card.png", [[12, 60, 279, 52]]
            ),
            0,
        )
        self.assertIn("02 · a-first", (child / "index.html").read_text(encoding="utf-8"))
        self.invoke(
            "render",
            "--lock",
            self.lock,
            "--from",
            self.out,
            "--set",
            "title=Hi",
            "--out",
            self.work / "no-selector",
            error="PARENT",
        )
        self.invoke(
            "render",
            "--lock",
            self.lock,
            "--set",
            "title=Sunrise",
            "--from",
            child,
            "--out",
            self.work / "third",
        )
        self.assertTrue((self.work / "third/images/02-a-first--card.png").is_file())

    def test_batch_late_overflow_makes_no_partial_result(self):
        batch = self.work / "posts.csv"
        batch.write_text("id,title\none,Works\ntwo,WWWWWWWWWWWWWWWWWWW\n", encoding="utf-8")
        message = self.render("--batch", batch, error="OVERFLOW")["message"]
        self.assertIn("two", message)
        self.assertEqual(list(self.work.iterdir()), [batch])

    def test_csv_refusals(self):
        batch = self.work / "posts.csv"
        for data, error in [
            ("id,title,title\none,hi,hi", "CSV"),
            ("id,title\none", "CSV"),
            ("id,title\none,\n", "EMPTY"),
            ("id,title\none,Hi\none,Hi", "ROW_ID"),
            ("id,title\n../escape,Hi", "ROW_ID"),
            ("id,title\nCON,Hi", "ROW_ID"),
            ('id,title\none,"oops', "CSV"),
            ("id,symbol\none,abc", "LOCKED_FIELD"),
            ("id,title\n", "BATCH"),
            ("id,title\n" + "".join(f"k{i},Hi\n" for i in range(51)), "BATCH"),
        ]:
            with self.subTest(error=error):
                batch.write_text(data, encoding="utf-8")
                self.render("--batch", batch, error=error)

    def test_overflow_stops_without_typography_changes(self):
        self.render("--set", "title=WWWWWWWWWWWWWW", error="OVERFLOW")
        self.render("--set", "title=one\ntwo", error="OVERFLOW")
        self.render("--set", "amount=123456", error="TEXT")

    def test_unsupported_glyph_or_invisible_control(self):
        self.render("--set", "title=Moon🌜", error="GLYPH")
        for value in ["", " ", " Test", "Test ", "a\u202eb", "a\tb", "e\u0301"]:
            with self.subTest(value=repr(value)):
                self.render("--set", "title=" + value, error="TEXT")

    def test_locked_logo_and_out_of_scope_change(self):
        for key in ["logo", "font", "background", "color", "layout", "title.size", "symbol"]:
            self.render("--set", key + "=foreign", error="FIELD" if "." in key else "LOCKED_FIELD")
        self.render("--only", "title", "--set", "title=New", "--set", "amount=99", error="SCOPE")
        self.render("--set", "title=One", "--set", "title=Two", error="DUPLICATE_KEY")
        self.render("--set", "title=One", "--layout", "ghost", error="LAYOUT")

    def test_malformed_request_or_extra_data(self):
        req = self.work / "ask.json"
        for raw, code in [
            ('{"title":"A","title":"B"}', "DUPLICATE_KEY"),
            ('{"title":0}', "TEXT"),
            ('{"amount":0}', "SCOPE"),
            ('{"title":NaN}', "JSON"),
            ('{"title":false}', "TEXT"),
            ("[]", "EMPTY"),
            ("{", "JSON"),
            ('{"mystery":3}', "LOCKED_FIELD"),
            ('{"title":"Hi","amount":"2"}', "SCOPE"),
        ]:
            req.write_text(raw, encoding="utf-8")
            self.render("--changes", req, "--only", "title", error=code)

    def test_changed_or_missing_assets(self):
        other = self.work / "other"
        shutil.copytree(self.lock, other)
        (other / "kit/display.ttf").unlink()
        self.invoke("check", "--lock", other, error="MISSING_FILE")
        shutil.copyfile(FACE, other / "kit/display.ttf")
        Image.new("RGB", (28, 28), "red").save(other / "kit/symbol.png")
        self.invoke("check", "--lock", other, error="LOCK_CHANGED")
        self.invoke("render", "--lock", other, "--set", "title=Hi", "--out", self.out, error="LOCK_CHANGED")
        self.assertFalse(self.out.exists())

    def test_altered_lock_manifest_and_recipe(self):
        other = self.work / "other"
        shutil.copytree(self.lock, other)
        doc = obj(other / "lock.json")
        doc["template"] = "0" * 64
        save(other / "lock.json", doc)
        self.invoke("check", "--lock", other, error="LOCK_CHANGED")
        doc = obj(other / "kit/brand.json")
        doc["palette"]["ink"] = "#993300"
        save(other / "kit/brand.json", doc)
        self.invoke("check", "--lock", other, error="LOCK_CHANGED")

    def test_reject_unreviewed_draft_and_review_substitution(self):
        draft = self.draft(lambda s: s["fields"]["title"].update(default="New"))
        self.invoke(
            "lock", "--kit", draft, "--approve", self.review, "--out", self.out, error="PREVIEW_CHANGED"
        )
        shutil.copytree(self.review, self.work / "fake")
        (self.work / "fake/index.html").write_text("content replaced", encoding="utf-8")
        self.invoke(
            "lock",
            "--kit",
            self.base,
            "--approve",
            self.work / "fake",
            "--out",
            self.out,
            error="PREVIEW_CHANGED",
        )
        self.assertFalse(self.out.exists())

    def test_text_rules(self):
        draft = self.draft(
            lambda s: s["fields"]["title"].update(default="OPEN", choices=["OPEN", "CLOSED"], case="upper")
        )
        snapshot = self.approve(draft)
        for value, code in [("opEn", "CASE"), ("TBD", "CHOICE"), ("CLOSED", None)]:
            self.invoke(
                "render", "--lock", snapshot, "--set", "title=" + value, "--out", self.out, error=code
            )

    def test_flat_poster_import_and_metadata_removal(self):
        font = ImageFont.truetype(str(FACE), 42)
        for kind in ("png", "jpg"):
            with self.subTest(kind=kind):
                base = self.work / kind
                base.mkdir()
                original = base / ("flattened." + kind)
                art = Image.new("RGB", (310, 290), "#FCFAED")
                painter = ImageDraw.Draw(art)
                painter.text((12, 96), "Morning", font=font, fill="#302444", anchor="ls")
                painter.rectangle((0, 135, 309, 250), fill="navy")
                if kind == "png":
                    note = PngImagePlugin.PngInfo()
                    note.add_text("Comment", "fictional metadata")
                    art.save(original, pnginfo=note)
                else:
                    exif = Image.Exif()
                    exif[270] = "fictional metadata"
                    art.save(original, quality=94, exif=exif)
                digest = fingerprint(original)
                area = save(
                    base / "area.json",
                    {
                        "source_sha256": digest,
                        "schema": "brandlatch-area-1",
                        "canvas": [310, 290],
                        "box": [12, 60, 279, 52],
                        "size": 42,
                        "baseline": 36,
                        "align": "left",
                        "fill": "#FCFAED",
                        "ink": "#302444",
                    },
                )
                self.invoke("init", "--flat", original, "--area", area, "--out", base / "kit")
                self.invoke("preview", "--kit", base / "kit", "--out", base / "preview")
                self.invoke(
                    "lock", "--kit", base / "kit", "--approve", base / "preview", "--out", base / "seal"
                )
                self.invoke(
                    "render", "--lock", base / "seal", "--set", "headline=Evening", "--out", base / "export"
                )
                final = base / "export/images/01-post--original.png"
                self.assertGreater(independent_count(original, final, [[12, 60, 279, 52]]), 0)
                self.assertEqual(independent_count(original, base / "seal/baseline/original.png", []), 0)
                self.assertEqual(digest, fingerprint(original))
                self.assertNotIn(b"fictional metadata", final.read_bytes())
                self.assertNotIn(b"fictional metadata", (base / "kit/original.png").read_bytes())
                with Image.open(final) as check:
                    self.assertEqual(check.info, {})
                wrong = obj(area)
                wrong["source_sha256"] = "0" * 64
                save(area, wrong)
                self.invoke(
                    "init", "--flat", original, "--area", area, "--out", base / "bad", error="WRONG_SOURCE"
                )

    def test_import_orientation_and_manual_settings(self):
        file = self.work / "rotated.jpg"
        im = Image.new("RGB", (280, 400), "wheat")
        ImageDraw.Draw(im).rectangle((30, 10, 120, 80), fill="blue")
        exif = Image.Exif()
        exif[274] = 6
        im.save(file, exif=exif)
        args = [
            "--flat",
            file,
            "--box",
            10,
            20,
            150,
            45,
            "--size",
            26,
            "--baseline",
            28,
            "--fill",
            "#FFFFDD",
            "--ink",
            "#211426",
            "--align",
            "center",
            "--font",
            FACE,
        ]
        self.invoke("init", *args, "--out", self.out)
        with Image.open(self.out / "original.png") as upright:
            self.assertEqual(upright.size, (400, 280))
            self.assertGreater(upright.getpixel((360, 60))[2], 200)
        self.invoke("init", "--flat", file, "--out", self.work / "incomplete", error="OPTIONS")
        self.invoke("init", *args, "--area", file, "--out", self.work / "conflict", error="OPTIONS")

    def test_type_and_layout_preflight(self):
        draft = shutil.copytree(self.base, self.work / "test")
        for key, value, error in [
            ("box", [0, 0, 60, 40], "OVERLAP"),
            ("box", [264, 8, 20, 40], "OVERLAP"),
            ("box", [2, 50, 30, 80], "OVERLAP"),
            ("box", [4, 111, 20, 50], "OVERLAP"),
            ("box", [21, 75, 400, 40], "BOX"),
            ("box", [12, 60, 0, 52], "BOX"),
            ("box", [-2, 8, 20, 50], "RANGE"),
            ("size", True, "RANGE"),
            ("baseline", 80, "BASELINE"),
            ("font", "missing", "FONT"),
            ("color", "hot", "COLOR"),
            ("fontSize", 15, "SCHEMA"),
            ("color", "paper", "INVISIBLE"),
            ("wrap", "yes", "SCHEMA"),
        ]:
            doc = obj(self.base / "brand.json")
            doc["layouts"]["card"]["slots"]["title"][key] = value
            save(draft / "brand.json", doc)
            with self.subTest(case=(key, value)):
                self.invoke("preview", "--kit", draft, "--out", self.out, error=error)
                self.assertFalse(self.out.exists())

    def test_allowed_image_crop_preserves_other_fields(self):
        im = Image.new("RGB", (900, 160), "navy")
        ImageDraw.Draw(im).rectangle((260, 0, 639, 160), fill="gold")
        im.save(self.work / "new art.png")
        request = save(self.work / "changes.json", {"scene": "new art.png"})
        self.render("--changes", request, "--only", "scene")
        self.assertGreater(
            independent_count(self.lock / "baseline/card.png", self.image(), [[12, 162, 246, 121]]), 0
        )
        with Image.open(self.image()) as result:
            self.assertEqual(result.getpixel((13, 163)), (255, 215, 0))
        Image.new("RGB", (900, 160), "white").save(self.work / "new art.png")
        self.invoke(
            "verify", "--lock", self.lock, "--changes", request, "--result", self.out, error="INSIDE_CHANGE"
        )

    def test_photo_quality_and_unsupported_types(self):
        filename = self.work / "swap.png"
        request = save(self.work / "changes.json", {"scene": filename.name})
        Image.new("RGB", (90, 60), "red").save(filename)
        self.render("--changes", request, error="RESOLUTION")
        Image.new("RGBA", (310, 220), (1, 2, 3, 10)).save(filename)
        self.render("--changes", request, error="ALPHA")
        filename.write_bytes(b"malformed image")
        self.render("--changes", request, error="IMAGE")
        first = Image.new("RGB", (310, 220), "red")
        first.save(
            filename, save_all=True, append_images=[Image.new("RGB", (310, 220), "blue")], duration=100
        )
        self.render("--changes", request, error="IMAGE")
        save(request, {"scene": "untrusted.svg"})
        self.render("--changes", request, error="IMAGE")

    def test_single_pixel_just_outside_the_box(self):
        self.invoke("render", *self.opts, "--out", self.out)
        with Image.open(self.image()) as f:
            change = f.copy()
        # The first excluded column, with only one channel changed by a single bit.
        r, g, b = change.getpixel((291, 76))
        change.putpixel((291, 76), (r, g, b ^ 1))
        change.save(self.image())
        message = self.verify("OUTSIDE_CHANGE")["message"]
        self.assertIn("1 pixel changed", message)

    def test_single_pixel_inside_plus_rewritten_checksum(self):
        self.invoke("render", *self.opts, "--out", self.out)
        with Image.open(self.image()) as f:
            change = f.copy()
        change.putpixel((12, 60), (129, 0, 121))
        change.save(self.image())
        receipt = self.out / "receipt.json"
        data = obj(receipt)
        data["images"][0]["png"] = fingerprint(self.image())
        save(receipt, data)
        self.verify("INSIDE_CHANGE")

    def test_receipt_map_and_page_rechecked(self):
        self.invoke("render", *self.opts, "--out", self.out)
        for name, code in [
            ("receipt.json", "RECEIPT_CHANGED"),
            ("index.html", "REPORT_CHANGED"),
            ("maps/01-post--card.png", "MAP_CHANGED"),
            ("before/card.png", "BEFORE_CHANGED"),
        ]:
            path = self.out / name
            backup = path.read_bytes()
            path.write_bytes(backup + b"tampered")
            self.verify(code)
            path.write_bytes(backup)
        (self.out / "images/extra.png").write_bytes(b"extra")
        self.verify("UNEXPECTED")

    def test_hidden_metadata_changes_are_rejected(self):
        self.invoke("render", *self.opts, "--out", self.out)
        self.image().write_bytes(self.image().read_bytes() + b"hidden bytes")
        self.verify("PNG_CHANGED")

    def test_mixed_sources_or_untrusted_payloads(self):
        for key in (
            "../photo.png",
            "/bad.png",
            "https://example.invalid/p.png",
            ".file.png",
            "images/../../a.png",
            "a%/../photo.png",
            "../file.png",
            "c:\\data.png",
            "file:pic.png",
        ):
            with self.subTest(key=key):
                self.render("--set", "scene=" + key, error="PATH")
        oversized = self.work / "big.json"
        oversized.write_bytes(b" " * (512 * 1024 + 1))
        self.render("--changes", oversized, error="TOO_LARGE")

    @unittest.skipUnless(hasattr(os, "symlink"), "requires symlinks")
    def test_symlink_boundaries(self):
        request = self.work / "change.json"
        try:
            (self.work / "asset.png").symlink_to(self.base / "scene.png")
            (self.work / "assets").symlink_to(self.base, target_is_directory=True)
            (self.work / "link out").symlink_to(self.work / "missing", target_is_directory=True)
        except OSError:
            self.skipTest("System cannot create symlinks")
        for name in ["asset.png", "assets/scene.png"]:
            self.render("--changes", save(request, {"scene": name}), error="PATH")
        self.invoke("render", *self.opts, "--out", self.work / "link out", error="EXISTS")
        self.assertFalse((self.work / "missing").exists())

    def test_interruption_and_nested_output(self):
        self.invoke("render", *self.opts, "--out", self.out)
        (self.out / ".pending").touch()
        self.verify("INCOMPLETE")
        self.invoke(
            "render", *self.opts, "--from", self.out, "--out", self.work / "new", error="INCOMPLETE"
        )
        self.invoke("render", *self.opts, "--out", self.lock / "nested", error="OUTPUT")

    def test_markup_in_copy_is_inert(self):
        draft = self.draft(lambda spec: spec.update(brand="Sample </title><script>alert(1)</script>"))
        self.invoke("preview", "--kit", draft, "--out", self.out)
        page = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("https://", page)
        self.assertNotIn("http://", page)
        self.assertNotIn(str(self.root), page)

    def test_invalid_brief_and_unknown_properties(self):
        brief = obj(SAMPLES / "brief.json")
        brief["unapproved"] = "extra"
        req = save(self.work / "brief.json", brief)
        self.invoke("init", "--brand-kit", req, "--out", self.out, error="SCHEMA")
        self.assertFalse(self.out.exists())
        brief.pop("unapproved")
        brief["editable"] = ["logo"]
        self.invoke("init", "--brand-kit", save(req, brief), "--out", self.out, error="BRIEF")
        self.assertFalse(self.out.exists())

    def test_replacing_font_or_renderer_requires_new_review(self):
        spec = self.draft(lambda doc: doc["fonts"].update(title="display.ttf"))
        (spec / "display.ttf").write_bytes(b"broken font")
        self.invoke("preview", "--kit", spec, "--out", self.out, error="FONT")
        snapshot = self.work / "tampered"
        shutil.copytree(self.lock, snapshot)
        details = obj(snapshot / "lock.json")
        details["material"]["renderer"]["layout"] = "unknown"
        save(snapshot / "lock.json", details)
        self.invoke("check", "--lock", snapshot, error="LOCK_CHANGED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
