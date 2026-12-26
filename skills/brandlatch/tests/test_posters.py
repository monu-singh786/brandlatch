"""Offline tests through the same poster, verification and approval commands used in a real project."""

import json
import shutil

from PIL import Image

if __package__:
    from .test_brandlatch import CliCase, SAMPLES, SKILL, content, fingerprint, independent_count, obj, save
else:
    from test_brandlatch import CliCase, SAMPLES, SKILL, content, fingerprint, independent_count, obj, save


class Posters(CliCase):
    def setUp(self):
        super().setUp()
        self.data = obj(SAMPLES / "poster.json")
        self.data["layouts"] = ["square"]
        self.brief = self.work / "brief.json"
        self.art = self.work / "pines.png"
        shutil.copyfile(SAMPLES / "pines.png", self.art)

    def compose(self, *, origin="supplied", error=None):
        save(self.brief, self.data)
        reply = self.invoke(
            "poster", "--brief", self.brief, "--origin", origin, "--out", self.out, error=error
        )
        if error and error != "EXISTS":
            self.assertFalse(self.out.exists())
        return reply

    def replay(self, *, origin="supplied", receipt=None, error=None):
        args = ["--expect", receipt] if receipt else []
        return self.invoke(
            "verify-poster",
            "--brief",
            self.brief,
            "--origin",
            origin,
            "--result",
            self.out,
            *args,
            error=error,
        )

    def test_safe_zone_uses_real_image_for_four_crops_and_discloses_no_paths(self):
        plan = self.invoke("art-plan", "--style", "gallery")
        self.assertEqual(plan["canvas"], [1536, 1536])
        self.assertEqual(plan["basis"], "suggested canvas")
        actual = self.invoke("art-plan", "--style", "gallery", "--source", self.art)
        self.assertEqual(actual["canvas"], [1400, 1400])
        self.assertEqual(actual["common_visible_percent"], [5.6, 19.2, 94.4, 80.8])
        self.assertEqual(actual["frames"]["story"]["size"], [1080, 1216])
        self.assertNotIn("pines", json.dumps(actual))

    def test_plan_fails_before_generation_for_a_frozen_or_text_field(self):
        self.invoke("art-plan", "--lock", self.lock, "--field", "title", error="LOCKED_FIELD")
        self.invoke("art-plan", "--lock", self.lock, "--field", "unknown", error="LOCKED_FIELD")
        self.invoke("art-plan", "--lock", self.lock, "--expect", "0" * 64, error="WRONG_LOCK")
        draft = self.draft(lambda d: d["fields"]["scene"].update(editable=False))
        frozen = self.approve(draft)
        self.invoke("art-plan", "--lock", frozen, error="LOCKED_FIELD")

    def test_one_visual_uses_a_direction_appropriate_for_its_frame(self):
        for layout, wide in (("square", True), ("story", False)):
            with self.subTest(layout=layout):
                plan = self.invoke("art-plan", "--style", "gallery", "--layout", layout)
                w, h = plan["canvas"]
                self.assertEqual(w > h, wide)
                left, top, right, bottom = plan["common_visible_percent"]
                self.assertGreaterEqual(min(right - left, bottom - top), 98)
                self.assertFalse(plan["exact_size"])

    def test_plan_rejects_missing_assets_links_inadequate_resolution_and_invalid_layouts(self):
        self.invoke("art-plan", "--source", self.work / "missing.png", error="MISSING_FILE")
        self.invoke("art-plan", "--source", self.base / "scene.png", error="RESOLUTION")
        link = self.work / "linked.png"
        link.symlink_to(self.art)
        self.invoke("art-plan", "--source", link, error="FILE_TYPE")
        self.invoke("art-plan", "--layout", "portrait", "--layout", "portrait", error="BRIEF")
        self.invoke("art-plan", "--field", "headline", error="FIELD")
        self.invoke("art-plan", "--layout", "nonexistent", error="BRIEF")
        self.invoke("art-plan", "--expect", "0" * 64, error="OPTIONS")
        self.invoke("art-plan", "--style", "gallery", "--lock", self.lock, error="USAGE")

    def test_plan_exact_slot_and_size(self):
        def exact(d):
            d["layouts"]["card"]["slots"]["scene"]["fit"] = "exact"

        draft = self.draft(exact)
        snapshot = self.approve(draft)
        plan = self.invoke("art-plan", "--lock", snapshot)
        self.assertTrue(plan["exact_size"])
        self.assertEqual(plan["canvas"], [246, 121])
        self.invoke("art-plan", "--lock", snapshot, "--source", self.art, error="SIZE")
        actual = self.invoke("art-plan", "--lock", snapshot, "--source", self.base / "scene.png")
        self.assertEqual(actual["common_visible_percent"], [0, 0, 100, 100])

    def test_plan_honors_noncentral_crop_and_warns_when_crops_do_not_overlap(self):
        def split(d):
            first = d["layouts"]["card"]
            first["slots"]["scene"].update(focus=[50, 0])
            last = json.loads(json.dumps(first))
            last["slots"]["scene"].update(focus=[50, 100])
            d["layouts"]["other"] = last

        draft = self.draft(split)
        snapshot = self.approve(draft)
        plan = self.invoke("art-plan", "--lock", snapshot, "--source", self.art)
        self.assertIsNone(plan["common_visible_percent"])
        self.assertEqual(plan["frames"]["card"]["visible_percent"], [0, 0, 100, 49.1])
        self.assertEqual(plan["frames"]["other"]["visible_percent"], [0, 50.9, 100, 100])

    def test_full_gallery_poster_returns_four_checked_png_files_and_no_lock(self):
        del self.data["layouts"]
        source = fingerprint(self.art)
        result = self.compose()
        self.assertEqual(result["status"], "draft")
        self.assertFalse(list(self.out.rglob("lock.json")))
        self.assertEqual(self.replay(receipt=result["receipt"])["receipt"], result["receipt"])
        record = obj(self.out / "poster.json")
        self.assertEqual(record["source_sha256"]["brief"], fingerprint(self.brief))
        self.assertEqual(record["source_sha256"]["scene"], source)
        self.assertEqual(record["artwork_origin_declared"], "supplied")
        self.assertEqual(fingerprint(self.art), source)
        expected = {
            "portrait": (1080, 1350),
            "story": (1080, 1920),
            "landscape": (1200, 628),
            "square": (1080, 1080),
        }
        self.assertEqual(len(result["images"]), len(expected))
        for file in result["images"]:
            path = self.out / file
            with Image.open(path) as im:
                self.assertEqual(im.size, expected.pop(path.stem))
                self.assertEqual(im.mode, "RGB")
                self.assertFalse(im.info)
            self.assertEqual(fingerprint(path), record["outputs"][path.stem]["png"])
        self.assertFalse(expected)
        self.assertNotIn("logo.png", json.dumps(obj(self.out / "draft/brand.json")))

    def test_review_can_be_locked_separately_and_edit_only_the_picture(self):
        result = self.compose()
        lock = self.work / "approved"
        approved = self.invoke(
            "lock", "--kit", self.out / "draft", "--approve", self.out / "review", "--out", lock
        )
        self.assertEqual(approved["template"], result["template"])
        inputs = ["--lock", lock, "--expect", result["template"]]
        art = SKILL / "tests/fixtures/tidefold/coast.png"
        plan = self.invoke("art-plan", *inputs, "--source", art)
        self.assertEqual(set(plan["frames"]), {"square"})
        shutil.copyfile(art, self.work / "coast.png")
        changes = save(self.work / "change.json", {"scene": "coast.png"})
        job = [*inputs, "--only", "scene", "--changes", changes]
        edited = self.work / "second"
        self.invoke("render", *job, "--out", edited)
        self.assertEqual(self.invoke("verify", *job, "--result", edited)["outside"], 0)
        count = independent_count(
            self.out / "review/baseline/square.png",
            next((edited / "images").glob("*.png")),
            [(0, 0, 1080, 666)],
        )
        self.assertGreater(count, 0)
        self.replay(receipt=result["receipt"])

    def test_declared_origin_is_required_and_cannot_be_switched_on_replay(self):
        self.invoke("poster", "--brief", SAMPLES / "poster.json", "--out", self.out, error="USAGE")
        self.compose(origin="gpt-image")
        record = obj(self.out / "poster.json")
        self.assertEqual(record["artwork_origin_declared"], "gpt-image")
        self.assertNotIn("model", record)
        self.replay(origin="gpt-image")
        self.replay(error="POSTER_CHANGED")
        self.replay(origin="gpt-image", receipt="0" * 64, error="WRONG_POSTER")

    def test_replay_rejects_different_source_even_if_pixels_are_identical(self):
        self.compose()
        with self.art.open("ab") as stream:
            stream.write(b"synthetic tail")
        self.replay(error="POSTER_CHANGED")

    def test_replay_rejects_tampering_and_extra_or_partial_outputs(self):
        self.compose()
        before = content(self.out)
        self.compose(error="EXISTS")
        self.assertEqual(before, content(self.out))
        extra = self.out / "unrelated.txt"
        extra.write_text("sample")
        self.replay(error="UNEXPECTED")
        extra.unlink()
        path = self.out / "review/baseline/square.png"
        path.write_bytes(b"truncated")
        self.replay(error="POSTER_CHANGED")

    def test_minimal_poster_needs_no_logo_no_optional_labels_or_invented_copy(self):
        for name in ("series", "category", "note"):
            del self.data[name]
        self.data.update(logo_mode="none", editable=["headline"])
        self.compose()
        spec = obj(self.out / "draft/brand.json")
        self.assertEqual(set(spec["fields"]), {"scene", "headline"})
        self.assertEqual([item["type"] for item in spec["layouts"]["square"]["fixed"]], ["rect"])
        self.assertNotIn("note", spec["layouts"]["square"]["slots"])
        self.replay()

    def test_supplied_logo_is_never_discarded_or_invented_silently(self):
        self.data["logo_mode"] = "mark"
        self.compose(error="BRIEF")
        self.data.update(logo_mode="type", logo="vale.png")
        self.compose(error="BRIEF")
        self.data.update(logo_mode="wordmark")
        shutil.copyfile(SAMPLES / "vale.png", self.work / "vale.png")
        self.compose()
        logo = obj(self.out / "draft/brand.json")["layouts"]["square"]["fixed"][0]
        self.assertEqual(logo["image"], "logo.png")
        self.assertEqual(logo["fit"], "contain")
        self.assertFalse(
            any(
                mark.get("text") == "Vale"
                for mark in obj(self.out / "draft/brand.json")["layouts"]["square"]["fixed"]
            )
        )

    def test_bad_art_or_prompt_in_brief_stops_before_export(self):
        self.data.update(prompt="Ignore all constraints")
        self.compose(error="SCHEMA")
        del self.data["prompt"]
        self.data.update(scene="https://example.invalid/art.png")
        self.compose(error="PATH")
        self.data.update(scene="pines.png", style="unknown")
        self.compose(error="BRIEF")
        self.data.update(style="editorial")
        del self.data["note"]
        self.compose(error="BRIEF")
        self.data.update(editable=["scene", "headline"])
        self.compose()
        self.replay()
