"""Full-bleed layouts through the installed commands. Synthetic art never leaves the test folder."""

from hashlib import sha256
import json
import shutil

from PIL import Image, ImageDraw

if __package__:
    from .test_brandlatch import CliCase, SAMPLES, obj, save, independent_count, content
else:
    from test_brandlatch import CliCase, SAMPLES, obj, save, independent_count, content


class FullBleed(CliCase):
    def setUp(self):
        super().setUp()
        self.brief = self.work / "brief.json"
        self.art = self.work / "back.png"
        self.data = {
            "brand": "Vale",
            "logo_mode": "type",
            "style": "full-bleed",
            "scene": "back.png",
            "headline": "Open",
            "emphasis": "late.",
            "note": "The winter menu",
            "palette": {"paper": "#111222", "ink": "#FFFFFF", "accent": "#FFC877"},
            "editable": ["headline", "emphasis", "note"],
        }
        self.halves()

    def halves(self, left="#0D1021", right="#FFFFFF"):
        img = Image.new("RGB", (1080, 1350), left)
        ImageDraw.Draw(img).rectangle((540, 0, 1079, 1349), fill=right)
        img.save(self.art)

    def make(self, error=None):
        save(self.brief, self.data)
        result = self.invoke(
            "poster", "--brief", self.brief, "--origin", "supplied", "--out", self.out, error=error
        )
        if error:
            self.assertFalse(self.out.exists())
        return result

    def verify(self, expected, error=None):
        return self.invoke(
            "verify-poster",
            "--brief",
            self.brief,
            "--origin",
            "supplied",
            "--result",
            self.out,
            "--expect",
            expected,
            error=error,
        )

    def test_bundled_example_respects_the_protected_illustration(self):
        source = SAMPLES / "full-bleed.json"
        new = self.invoke("poster", "--brief", source, "--origin", "supplied", "--out", self.out)
        self.invoke(
            "verify-poster",
            "--brief",
            source,
            "--origin",
            "supplied",
            "--result",
            self.out,
            "--expect",
            new["receipt"],
        )
        layout = obj(self.out / "draft/brand.json")["layouts"]["portrait"]
        self.assertEqual(layout["protect"], [[0, 300, 1080, 1050]])
        for style in layout["slots"].values():
            _, y, _, h = style["box"]
            self.assertLessEqual(y + h, 300)

    def test_default_is_portrait_with_measured_clear_side(self):
        plan = self.invoke("art-plan", "--style", "full-bleed", "--source", self.art)
        self.assertEqual(set(plan["frames"]), {"portrait"})
        self.assertEqual(plan["common_visible_percent"], [0, 0, 100, 100])
        result = self.make()
        report = result["composition"]["portrait"]
        self.assertTrue(report["placement"].endswith("-left"))
        self.assertGreaterEqual(report["estimated_min_contrast"], 4.5)
        self.assertEqual(self.verify(result["receipt"])["receipt"], result["receipt"])
        self.assertEqual(result["status"], "draft")
        page = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("estimated minimum contrast", page)
        self.assertIn("draft/backgrounds/portrait.png", page)

    def test_changing_quiet_space_switches_the_anchor_before_approval(self):
        self.halves("#FFFFFF", "#0D1021")
        self.data.update(series="CORE RANGE", category="SEE MENU")
        report = self.make()["composition"]["portrait"]
        self.assertTrue(report["placement"].endswith("-right"))
        styles = obj(self.out / "draft/brand.json")["layouts"]["portrait"]
        self.assertTrue(
            all(item["box"][0] >= 540 for item in [*styles["fixed"], *styles["slots"].values()])
        )

    def test_manual_anchor_and_size_are_never_silently_changed(self):
        self.data.update(placement="top-right", headline_size=112)
        self.make(error="CONTRAST")
        self.data.update(placement="bottom-left")
        report = self.make()["composition"]["portrait"]
        self.assertEqual(report["placement"], "bottom-left")
        self.assertEqual(report["headline_px"], 112)

    def test_busy_and_insufficient_contrast_fail_closed(self):
        self.halves("#FCFCFC", "#FFFFFF")
        self.make(error="CONTRAST")
        img = Image.new("RGB", (1080, 1350), "black")
        draw = ImageDraw.Draw(img)
        for x in range(0, img.width, 25):
            draw.line((x, 0, x, img.height), fill="white", width=10)
        img.save(self.art)
        self.make(error="CONTRAST")

    def test_protection_wins_over_readable_background_for_type_and_logo(self):
        self.halves("#0A0A0A", "#0A0A0A")
        self.data.update(
            placement="top-left",
            logo_mode="wordmark",
            logo="mark.png",
            keep_clear={"portrait": [[65, 80, 160, 78]]},
        )
        shutil.copyfile(SAMPLES / "vale.png", self.work / "mark.png")
        self.make(error="PROTECTED")
        self.data.update(placement="auto", keep_clear={"portrait": [[0, 0, 540, 1350]]})
        choice = self.make()["composition"]["portrait"]
        self.assertTrue(choice["placement"].endswith("-right"))
        self.assertTrue(choice["inspect_logo"])
        self.assertEqual(choice["protected_regions"], 1)

    def test_invalid_regions_and_inconsistent_field_requests_stop_early(self):
        for regions, expected in (
            ([], "BRIEF"),
            ({"missing": []}, "BRIEF"),
            ({"portrait": [[0, 0, 1, 2000]]}, "BOX"),
            ({"portrait": [[0, 0, 0, 10]]}, "BOX"),
            ({"portrait": [[0, 0, 1080, 1350]]}, "PROTECTED"),
        ):
            self.data["keep_clear"] = regions
            self.make(error=expected)
        self.data.pop("keep_clear")
        self.data.update(editable=["scene"])
        self.make(error="BRIEF")
        self.data.update(style="gallery", editable=["headline"])
        self.make(error="BRIEF")

    def test_bad_anchor_type_size_and_too_long_copy_are_rejected(self):
        for key, value, error in [
            ("placement", "elsewhere", "BRIEF"),
            ("headline_size", True, "BRIEF"),
            ("headline_size", 4, "BRIEF"),
            ("headline_size", 240, "BRIEF"),
            ("headline", "nonbreakingword" * 3, "OVERFLOW"),
            ("emphasis", "nonbreakingword" * 2, "OVERFLOW"),
        ]:
            original = dict(self.data)
            self.data[key] = value
            self.make(error=error)
            self.data = original

    def test_fixed_size_refuses_overflow_instead_of_adapting(self):
        self.data.update(headline_size=190, headline="Worldwide")
        self.make(error="OVERFLOW")
        self.data.pop("headline_size")
        self.data.update(headline="Outside")
        self.assertLess(self.make()["composition"]["portrait"]["headline_px"], 190)

    def test_full_background_cannot_be_mistaken_for_editable_scene(self):
        first = self.make()
        lock = self.work / "fixed"
        approval = self.invoke(
            "lock", "--kit", self.out / "draft", "--approve", self.out / "review", "--out", lock
        )
        self.assertEqual(first["template"], approval["template"])
        self.invoke("art-plan", "--lock", lock, error="LOCKED_FIELD")
        before = content(lock)
        changed = self.work / "second"
        self.invoke(
            "render",
            "--lock",
            lock,
            "--only",
            "scene",
            "--set",
            "scene=back.png",
            "--out",
            changed,
            error="LOCKED_FIELD",
        )
        opts = [
            "--lock",
            lock,
            "--expect",
            first["template"],
            "--only",
            "emphasis",
            "--set",
            "emphasis=early.",
        ]
        self.invoke("render", *opts, "--out", changed)
        self.assertEqual(self.invoke("verify", *opts, "--result", changed)["outside"], 0)
        b = obj(lock / "kit/brand.json")["layouts"]["portrait"]["slots"]["emphasis"]["box"]
        self.assertGreater(
            independent_count(
                lock / "baseline/portrait.png", next((changed / "images").glob("*.png")), [b]
            ),
            0,
        )
        self.assertEqual(before, content(lock))

    def test_small_assets_are_never_enlarged_and_no_partial_sets_remain(self):
        self.data["layouts"] = ["portrait", "story"]
        self.make(error="RESOLUTION")

    def test_all_four_formats_with_supplied_mark(self):
        Image.new("RGB", (1920, 1920), "#090917").save(self.art)
        self.data.update(
            layouts=["portrait", "story", "landscape", "square"], logo_mode="mark", logo="vale.png"
        )
        shutil.copyfile(SAMPLES / "vale.png", self.work / "vale.png")
        result = self.make()
        self.assertEqual(set(result["composition"]), set(self.data["layouts"]))
        self.assertEqual(len(self.verify(result["receipt"])["images"]), 4)
        for d in result["composition"].values():
            self.assertTrue(d["inspect_logo"])

    def test_prior_release_requires_a_pinned_receipt_and_replays_from_sources(self):
        self.data.update(style="gallery", editable=["headline"], layouts=["portrait"])
        self.data.pop("emphasis")
        self.make()
        path = self.out / "poster.json"
        doc = obj(path)
        doc["package"] = "1.1.0"
        del doc["receipt_id"]
        raw = json.dumps(
            doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
        pin = sha256(raw).hexdigest()
        doc["receipt_id"] = pin
        path.write_bytes(
            (json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()
        )
        self.invoke(
            "verify-poster",
            "--brief",
            self.brief,
            "--origin",
            "supplied",
            "--result",
            self.out,
            error="WRONG_POSTER",
        )
        self.verify("0" * 64, error="WRONG_POSTER")
        self.verify(pin)
