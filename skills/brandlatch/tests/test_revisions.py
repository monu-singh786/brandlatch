"""Black-box checks for flat artwork. All sources and adverse cases are fictional."""

import json
import shutil

from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

if __package__:
    from .test_brandlatch import CliCase, FACE, SAMPLES, content, fingerprint, obj, save
else:
    from test_brandlatch import CliCase, FACE, SAMPLES, content, fingerprint, obj, save

SANS = FACE.with_name("Lato-Bold.ttf")
INK = "#FFEAAD"
PAPER = "#310925"


def card(path, word="Note.", font=FACE, size=58, paper=PAPER, ink=INK, origin=(32, 115), mark="#FD6632"):
    im = Image.new("RGB", (492, 241), paper)
    pen = ImageDraw.Draw(im)
    pen.ellipse((19, 8, 46, 35), fill=mark)
    pen.text((60, 26), "ORCHARD", font=ImageFont.truetype(str(SANS), 18), anchor="ls", fill=ink)
    pen.text(origin, word, font=ImageFont.truetype(str(font), size), anchor="ls", fill=ink)
    pen.text((33, 202), "Open daily", font=ImageFont.truetype(str(SANS), 26), anchor="ls", fill=ink)
    pen.rectangle((380, 40, 467, 194), fill=mark)
    meta = PngImagePlugin.PngInfo()
    meta.add_text("note", "sample-only metadata")
    im.save(path, pnginfo=meta)
    return im


def pixels(path):
    with Image.open(path) as im:
        return im.convert("RGB")


def flip(path, xy):
    im = pixels(path)
    r, g, b = im.getpixel(xy)
    im.putpixel(xy, (r, g ^ 1, b))
    im.save(path)


class Flat(CliCase):
    def setUp(self):
        super().setUp()
        self.src = self.work / "master art.png"
        self.orig = card(self.src)
        self.master = self.work / "protected"
        self.pin = self.invoke(
            "freeze", "--source", self.src, "--origin", "gpt-image", "--out", self.master
        )["master"]
        self.start = ["--master", self.master, "--expect", self.pin]
        self.req = self.work / "edit.json"
        self.spec = {"field": "headline", "box": [19, 47, 341, 93], "before": "Note.", "after": "Next."}

    def edit(self, error=None, start=None, dest=None, field=None):
        save(self.req, self.spec)
        dest = self.out if dest is None else dest
        r = self.invoke(
            "revise",
            *(self.start if start is None else start),
            "--request",
            self.req,
            "--only",
            field or self.spec["field"],
            "--out",
            dest,
            error=error,
        )
        if error:
            self.assertFalse(dest.exists())
        return r

    def verify(self, r, error=None, start=None, dest=None):
        return self.invoke(
            "verify-revision",
            *(self.start if start is None else start),
            "--request",
            self.req,
            "--only",
            self.spec["field"],
            "--result",
            dest or self.out,
            "--receipt",
            r["receipt"],
            error=error,
        )

    def independent(self, r):
        source = pixels(self.out / "before/original.png")
        target = pixels(self.out / r["image"])
        mask = pixels(self.out / "allowed.png")
        self.assertEqual(mask.size, source.size)
        self.assertEqual(target.size, source.size)
        changed = 0
        for a, b, c in zip(
            source.getdata() if not hasattr(source, "get_flattened_data") else source.get_flattened_data(),
            target.getdata() if not hasattr(target, "get_flattened_data") else target.get_flattened_data(),
            mask.getdata() if not hasattr(mask, "get_flattened_data") else mask.get_flattened_data(),
        ):
            self.assertIn(c, ((0, 0, 0), (255, 255, 255)))
            if a != b:
                self.assertEqual(c, (255, 255, 255))
                changed += 1
        self.assertGreater(changed, 0)
        self.assertEqual(changed, r["changed_pixels"])
        self.assertEqual(r["outside"], 0)
        return target

    def test_intake_strips_metadata_keeps_source_and_requires_the_pin(self):
        before = fingerprint(self.src)
        data = self.invoke("check-master", *self.start, "--source", self.src)
        self.assertEqual(data["master"], self.pin)
        self.assertEqual(data["status"], "frozen")
        with Image.open(self.master / data["image"]) as im:
            self.assertFalse(im.info)
            self.assertEqual(im.tobytes(), self.orig.tobytes())
        self.assertEqual(fingerprint(self.src), before)
        self.invoke(
            "freeze", "--source", self.src, "--origin", "supplied", "--out", self.master, error="EXISTS"
        )
        self.invoke("check-master", "--master", self.master, "--expect", "0" * 64, error="WRONG_MASTER")
        self.edit("WRONG_MASTER", start=["--master", self.master])
        flip(self.src, (0, 0))
        self.invoke("check-master", *self.start, "--source", self.src, error="WRONG_SOURCE")
        flip(self.master / "original.png", (0, 0))
        self.edit("MASTER_CHANGED")

    def test_poster_pins_each_generated_layout_without_approving_a_template(self):
        opts = ["--brief", SAMPLES / "full-bleed.json", "--origin", "gpt-image"]
        result = self.invoke("poster", *opts, "--out", self.out)
        self.assertEqual(result["status"], "draft")
        self.assertFalse(list(self.out.rglob("lock.json")))
        for name, pin in result["masters"].items():
            frozen = self.out / "masters" / name
            self.invoke(
                "check-master",
                "--master",
                frozen,
                "--expect",
                pin,
                "--source",
                self.out / "review/baseline" / (name + ".png"),
            )
        self.assertTrue(result["masters"])
        self.invoke("verify-poster", *opts, "--result", self.out, "--expect", result["receipt"])
        flip(frozen / "original.png", (30, 30))
        self.invoke(
            "verify-poster",
            *opts,
            "--result",
            self.out,
            "--expect",
            result["receipt"],
            error="POSTER_CHANGED",
        )

    def test_intake_rejects_unfinished_modified_or_extended_folders(self):
        pending = self.master / ".pending"
        pending.touch()
        self.edit("INCOMPLETE")
        pending.unlink()
        extra = self.master / "extra"
        extra.touch()
        self.edit("UNEXPECTED")
        extra.unlink()
        record = obj(self.master / "master.json")
        record["origin"] = "supplied"
        save(self.master / "master.json", record)
        self.edit("MASTER_CHANGED")

    def test_jpeg_is_checked_after_orientation(self):
        exif = Image.Exif()
        exif[274] = 6
        jpeg = self.work / "turned.jpg"
        self.orig.save(jpeg, exif=exif)
        record = self.invoke("freeze", "--source", jpeg, "--origin", "supplied", "--out", self.out)
        self.assertEqual(record["size"], [241, 492])
        self.invoke("check-master", "--master", self.out, "--expect", record["master"], "--source", jpeg)

    def test_automatic_intake_and_exact_type_then_second_edit(self):
        start = ["--source", self.src, "--origin", "gpt-image"]
        first = self.edit(start=start)
        result = self.verify(first, start=start)
        self.assertEqual(result["master"], self.pin)
        self.assertEqual(result["treatment"]["method"], "matched-font")
        self.assertEqual(result["treatment"]["size_px"], 58)
        self.assertEqual(result["treatment"]["old_line_rgb_mismatches"], 0)
        expected = card(self.work / "expected.png", "Next.")
        self.assertEqual(self.independent(result).tobytes(), expected.tobytes())
        self.assertNotIn("Note.", (self.out / "revision.json").read_text())
        saved = content(self.out)
        self.spec = dict(field="note", box=[20, 162, 315, 58], before="Open daily", after="See you soon")
        parent = ["--master", self.out / "after", "--expect", result["after"]]
        other = self.work / "second"
        next_edit = self.edit(start=parent, dest=other)
        self.verify(next_edit, start=parent, dest=other)
        self.assertEqual(next_edit["treatment"]["size_px"], 26)
        self.assertEqual(next_edit["treatment"]["face"], SANS.name)
        self.assertEqual(obj(other / "after/master.json")["parent"], first["after"])
        self.assertEqual(content(self.out), saved)
        self.assertEqual(
            pixels(other / next_edit["image"]).crop((0, 0, 492, 162)).tobytes(),
            expected.crop((0, 0, 492, 162)).tobytes(),
        )

    def test_explicit_face_missing_ink_and_geometry(self):
        self.spec.update(method="font", fonts=["test.ttf"])
        self.edit("MISSING_FILE")
        shutil.copyfile(SANS, self.work / "test.ttf")
        self.edit("FONT_MATCH")
        shutil.copyfile(FACE, self.work / "test.ttf")
        self.spec["before"] = "Other"
        self.edit("FONT_MATCH")
        self.spec.update(before="Note.", size=55)
        self.edit("FONT_MATCH")
        self.spec.update(size=58, after="Very long replacement at original size")
        self.edit("OVERFLOW")
        self.spec.update(after="Next.", protect=[[80, 47, 240, 90]])
        self.edit("COLLISION")
        self.spec.update(protect=[], after="Next.漢")
        self.edit("GLYPH")
        self.spec.update(after="Next.")
        done = self.edit()
        self.assertEqual(done["treatment"]["font_sha256"], fingerprint(FACE))
        self.assertEqual(self.independent(done).tobytes(), card(self.work / "final.png", "Next.").tobytes())

    def test_bundled_flat_example_reproduces_the_layout_engine(self):
        master = self.work / "from sample"
        self.invoke("fixture-check", "--out", master)
        self.spec = obj(SAMPLES / "flat-edit.json")
        start = ["--source", master / "lock/baseline/portrait.png", "--origin", "supplied"]
        done = self.edit(start=start)
        self.verify(done, start=start)
        self.assertEqual(done["treatment"]["size_px"], 122)
        self.assertEqual(
            fingerprint(self.out / done["image"]),
            fingerprint(master / "headline/images/01-post--portrait.png"),
        )

    def test_exact_meaning_of_only_and_pinned_request(self):
        self.edit("SCOPE", field="logo")
        self.edit("SCOPE", start=[*self.start, "--only", "note"])
        self.edit("OPTIONS", start=[*self.start, "--origin", "supplied"])
        self.edit("OPTIONS", start=["--source", self.src])
        self.edit(
            "WRONG_MASTER", start=["--source", self.src, "--origin", "gpt-image", "--expect", "9" * 64]
        )
        r = self.edit()
        self.verify({**r, "receipt": "f" * 64}, "WRONG_REVISION")
        save(self.req, {**self.spec, "unused": "anything"})
        self.verify(r, "SCHEMA")
        save(self.req, {**self.spec, "protect": [[0, 0, 5, 5]]})
        self.verify(r, "WRONG_REVISION")

    def test_corruption_is_distinguished_by_location_even_inside_box(self):
        result = self.edit()
        preview = self.out / result["comparison"]
        self.assertEqual(pixels(preview).width, 828)
        saved_preview = preview.read_bytes()
        flip(preview, (8, 8))
        self.verify(result, "PREVIEW_CHANGED")
        preview.write_bytes(saved_preview)
        path = self.out / result["image"]
        saved = path.read_bytes()
        flip(path, (1, 1))
        self.verify(result, "OUTSIDE_CHANGE")
        path.write_bytes(saved)
        flip(path, (345, 130))
        self.verify(result, "OUTSIDE_MASK")
        path.write_bytes(saved)
        inside = pixels(self.out / "allowed.png")
        offset = inside.convert("L").tobytes().index(255)
        flip(path, (offset % inside.width, offset // inside.width))
        self.verify(result, "INSIDE_CHANGE")
        path.write_bytes(saved)
        self.verify(result)
        flip(self.out / "allowed.png", (0, 0))
        self.verify(result, "MASK_CHANGED")

    def test_no_unverified_outputs_on_malformed_requests(self):
        base = self.spec.copy()
        for extra, code in [
            ({"box": [0, 0, 1000, 110]}, "BOX"),
            ({"box": [True, 1, 30, 40]}, "RANGE"),
            ({"field": "Bad ID"}, "SCOPE"),
            ({"edge": False}, "RANGE"),
            ({"edge": 12}, "RANGE"),
            ({"ink": "ivory"}, "COLOR"),
            ({"ink": PAPER}, "CONTRAST"),
            ({"after": "Note."}, "NO_CHANGE"),
            ({"after": "A\u200bB"}, "TEXT"),
            ({"fonts": ["../a.ttf"]}, "PATH"),
            ({"method": "guess"}, "METHOD"),
            ({"method": "font", "groups": []}, "SCHEMA"),
            ({"method": "proposal", "proposal": "missing.png"}, "MISSING_FILE"),
            ({"method": "proposal", "proposal": "/absolute.png"}, "PATH"),
        ]:
            self.spec = {**base, **extra}
            self.edit(code)
        self.req.write_text('{"field":"headline","field":"note"}', encoding="utf-8")
        self.invoke(
            "revise",
            *self.start,
            "--request",
            self.req,
            "--only",
            "headline",
            "--out",
            self.out,
            error="DUPLICATE_KEY",
        )
        self.assertFalse(self.out.exists())

    def test_reuse_whole_shapes_at_native_scale_without_a_font_file(self):
        old = card(self.src, "POP", font=SANS, size=54)
        self.spec.update(method="reuse", before="POP", after="POO")
        start = ["--source", self.src, "--origin", "gpt-image"]
        result = self.edit(start=start)
        self.verify(result, start=start)
        info = result["treatment"]
        self.assertFalse(info["rescaled"])
        self.assertEqual(info["method"], "original-shapes")
        self.assertEqual(len(info["layout"]), 3)
        for part in info["layout"]:
            self.assertEqual(len(part["offset"]), 2)
        self.assertEqual(info["layout"][0]["offset"], [0, 0])
        self.assertEqual(info["layout"][1]["components"], info["layout"][2]["components"])
        im = self.independent(result)
        self.assertEqual(im.crop((0, 0, 90, 241)).tobytes(), old.crop((0, 0, 90, 241)).tobytes())

    def test_unknown_letter_and_ambiguous_mapping_are_blocked(self):
        card(self.src, "POP", font=SANS)
        start = ["--source", self.src, "--origin", "supplied"]
        self.spec.update(method="reuse", before="POP", after="POT")
        self.edit("MISSING_LETTERS", start=start)
        self.spec.update(groups=[["P", [1]], ["O", [2]], ["P", [1]]])
        self.edit("GROUPS", start=start)
        self.spec.update(groups=[["P", [400]]])
        self.edit("PARTS", start=start)
        self.spec.update(groups=[["P", [True]]])
        self.edit("PARTS", start=start)
        self.spec.update(groups=[["POP", [1, 2, 3]]], after="O")
        self.edit("MISSING_LETTERS", start=start)

    def test_existing_annotation_survives_a_word_with_an_independent_swash(self):
        old = card(self.src, "POP", font=SANS, size=48)
        pen = ImageDraw.Draw(old)
        pen.rectangle((65, 124, 224, 128), fill=INK)
        old.save(self.src)
        master = self.work / "mapped"
        m = self.invoke("freeze", "--source", self.src, "--origin", "supplied", "--out", master)
        start = ["--master", master, "--expect", m["master"]]
        view = self.invoke("inspect-type", *start, "--box", *self.spec["box"])
        self.assertEqual(view["ink"], INK)
        self.assertEqual(len(view["components"]), 4)
        self.assertNotIn("POP", json.dumps(view))
        self.spec.update(method="reuse", before="POP", after="POO")
        self.edit("GROUPS", start=start)
        members = sorted(
            (part for part in view["components"] if part["box"][1] < 120), key=lambda p: p["box"][0]
        )
        self.spec.update(groups=[[char, [p["id"]]] for char, p in zip("POP", members)])
        done = self.edit(start=start)
        self.verify(done, start=start)
        strip = (30, 122, 250, 134)
        self.assertEqual(self.independent(done).crop(strip).tobytes(), old.crop(strip).tobytes())

    def test_visual_proposal_restores_scene_logo_accent_and_reports_review(self):
        proposal = self.work / "proposal.png"
        changed = card(proposal, word="Next.", paper="#330C27", ink="#FEE8A5", mark="#4766EE")
        self.spec.update(method="proposal", proposal=proposal.name)
        result = self.edit()
        self.assertEqual(result["status"], "visual-review-required")
        info = result["treatment"]
        self.assertEqual(info["method"], "visual-proposal")
        self.assertEqual(info["spelling"], "visual-review-required")
        self.assertGreater(info["reused_ink_pixels"], 0)
        self.assertGreater(info["proposal_ink_pixels"], 0)
        self.assertTrue(any(info["color_adjustment_rgb"]))
        output = self.independent(result)
        for rect in [(0, 0, 492, 42), (375, 48, 485, 183), (0, 150, 492, 241), (285, 63, 350, 120)]:
            self.assertEqual(output.crop(rect).tobytes(), self.orig.crop(rect).tobytes())
            self.assertNotEqual(output.crop(rect).tobytes(), changed.crop(rect).tobytes())
        self.verify(result)
        flip(proposal, (2, 2))
        self.verify(result, "WRONG_REVISION")

    def test_style_and_scope_errors_fail_closed(self):
        proposal = self.work / "drawn.png"
        self.spec.update(method="proposal", proposal=proposal.name)
        card(proposal, word="Next.", size=25)
        self.edit("STYLE")
        card(proposal, word="Next.")
        self.spec.update(protect=[[85, 51, 170, 91]])
        self.edit("COLLISION")
        self.spec.update(protect=[], after="Next.\nLine")
        self.edit("LINES")
        self.spec.update(after="Next.")
        Image.new("RGB", (490, 241), INK).save(proposal)
        self.edit("SIZE")

    def test_nonuniform_page_needs_the_real_clean_layer(self):
        plate = Image.new("RGB", self.orig.size, PAPER)
        draw = ImageDraw.Draw(plate)
        draw.rectangle((20, 60, 330, 91), fill="#551237")
        plate.save(self.work / "plate.png")
        source = plate.copy()
        face = ImageFont.truetype(str(FACE), 58)
        ImageDraw.Draw(source).text((32, 115), "Note.", anchor="ls", font=face, fill=INK)
        source.save(self.src)
        start = ["--source", self.src, "--origin", "supplied"]
        self.spec.update(method="font", paper=PAPER, ink=INK)
        self.edit("FONT_MATCH", start=start)
        self.spec.update(plate="plate.png")
        result = self.edit(start=start)
        ImageDraw.Draw(plate).text((32, 115), "Next.", anchor="ls", font=face, fill=INK)
        self.assertEqual(self.independent(result).tobytes(), plate.tobytes())

    def test_graphic_mask_has_holes_and_cannot_be_derived_from_differences(self):
        mask = Image.new("L", self.orig.size, 0)
        pen = ImageDraw.Draw(mask)
        pen.ellipse((390, 60, 450, 120), fill=255)
        pen.ellipse((406, 76, 434, 104), fill=0)
        mask.save(self.work / "ring.png")
        card(self.work / "scene.png", word="Unrelated", paper="#FFD788", mark="#2A5FB0")
        self.spec = dict(
            method="patch", field="badge", box=[380, 47, 85, 110], mask="ring.png", proposal="scene.png"
        )
        self.edit("SCOPE", field="headline")
        self.spec.update(protect=[[390, 50, 70, 90]])
        self.edit("COLLISION")
        self.spec.update(protect=[[414, 86, 5, 5]])
        r = self.edit()
        self.verify(r)
        self.assertEqual(r["changed_pixels"], mask.histogram()[255])
        edited = self.independent(r)
        self.assertEqual(edited.getpixel((417, 87)), self.orig.getpixel((417, 87)))
        self.assertEqual(edited.getpixel((405, 77)), (42, 95, 176))
        false_copy = self.out / "after/original.png"
        flip(false_copy, (420, 90))
        self.verify(r, "OUTSIDE_MASK")

    def test_ambiguous_masks_and_invisible_edits(self):
        raw = self.work / "area.png"
        self.spec = dict(
            method="patch", field="badge", box=[380, 47, 85, 110], mask=raw.name, proposal=self.src.name
        )
        for value in (0, 255, 128):
            Image.new("L", self.orig.size, value).save(raw)
            self.edit("MASK")
        mask = Image.new("L", self.orig.size, 0)
        mask.putpixel((396, 90), 255)
        mask.save(raw)
        self.edit("NO_CHANGE")
        mask.putpixel((0, 0), 255)
        mask.save(raw)
        self.edit("MASK")
        self.spec.update(box=[0, 0, 492, 241])
        Image.new("L", self.orig.size, 255).save(raw)
        self.edit("MASK")
        Image.new("RGBA", self.orig.size, (255, 255, 255, 0)).save(raw)
        self.edit("ALPHA")

    def test_no_silent_replacement_or_reuse_after_interruption(self):
        done = self.edit()
        saved = content(self.out)
        self.invoke(
            "revise",
            *self.start,
            "--request",
            self.req,
            "--only",
            "headline",
            "--out",
            self.out,
            error="EXISTS",
        )
        self.assertEqual(content(self.out), saved)
        self.invoke(
            "revise",
            *self.start,
            "--request",
            self.req,
            "--only",
            "headline",
            "--out",
            self.master / "edit",
            error="OUTPUT",
        )
        (self.out / ".pending").touch()
        self.verify(done, "INCOMPLETE")
        self.invoke(
            "check-master", "--master", self.out / "after", "--expect", done["after"], error="INCOMPLETE"
        )

    def test_linked_proposal_never_followed(self):
        link = self.work / "shortcut.png"
        try:
            link.symlink_to(self.src)
        except OSError:
            self.skipTest("no link creation support")
        self.spec.update(method="proposal", proposal=link.name)
        self.edit("PATH")

    def test_offline_graphic_polygon_never_lifts_extra_artwork(self):
        card(self.work / "badge.png", word="Ignore", mark="#1176A9", paper="#FFFFFF")
        self.spec = dict(
            method="patch",
            field="badge",
            box=[380, 44, 78, 111],
            outline=[[390, 50], [455, 50], [425, 142]],
            proposal="badge.png",
        )
        self.spec["outline"][1][0] = 460
        self.edit("MASK")
        self.spec["outline"][1][0] = 455
        self.spec.update(mask="unexpected.png")
        self.edit("MASK")
        del self.spec["mask"]
        r = self.edit()
        self.verify(r)
        output = self.independent(r)
        self.assertEqual(output.getpixel((420, 65)), (17, 118, 169))
        self.assertEqual(output.getpixel((395, 130)), self.orig.getpixel((395, 130)))

    def test_unrelated_proposal_cannot_pass_as_new_copy(self):
        card(self.work / "irrelevant.png", mark="#FFFFFF")
        self.spec.update(method="proposal", proposal="irrelevant.png")
        self.edit("NO_CHANGE")
        self.spec.update(before="Note.\nKeep.", after="Next.\nKeep.")
        self.edit("SCOPE")

    def test_punctuation_and_round_digits_stay_aligned(self):
        card(self.src, "$28", font=SANS, size=59)
        start = ["--source", self.src, "--origin", "gpt-image"]
        self.spec.update(method="reuse", before="$28", after="$22")
        result = self.edit(start=start)
        self.verify(result, start=start)
        moves = result["treatment"]["layout"]
        self.assertEqual(moves[0]["offset"], [0, 0])
        self.assertEqual(moves[1]["offset"], [0, 0])
        self.assertEqual(moves[2]["offset"][1], 0)
        self.assertEqual(moves[1]["components"], moves[2]["components"])

    def test_two_dots_in_a_time_are_preserved(self):
        card(self.src, "10:00", font=SANS, size=56)
        self.spec.update(method="reuse", before="10:00", after="11:00")
        start = ["--source", self.src, "--origin", "gpt-image"]
        r = self.edit(start=start)
        self.verify(r, start=start)
        moves = r["treatment"]["layout"]
        self.assertEqual(len(moves), 5)
        self.assertEqual(len(moves[2]["components"]), 2)
        self.assertEqual(moves[0]["offset"], [0, 0])
        self.assertEqual(moves[1]["components"], moves[0]["components"])

    def test_shorter_word_never_reflows_an_unchanged_prefix(self):
        before = card(self.src, "CART", font=SANS, size=55)
        start = ["--source", self.src, "--origin", "supplied"]
        self.spec.update(method="reuse", before="CART", after="CAR")
        r = self.edit(start=start)
        self.verify(r, start=start)
        self.assertTrue(all(x["offset"] == [0, 0] for x in r["treatment"]["layout"]))
        self.assertEqual(
            self.independent(r).crop((0, 0, 125, 241)).tobytes(), before.crop((0, 0, 125, 241)).tobytes()
        )

    def test_right_and_center_use_the_original_ink_anchor(self):
        for anchor in ("right", "center"):
            self.spec.update(method="font", align=anchor, after="No")
            dest = self.work / anchor
            result = self.edit(dest=dest)
            self.verify(result, dest=dest)
            crop = (19, 47, 360, 140)

            def edges(image):
                from PIL import ImageChops

                region = image.crop(crop)
                left, _, right, _ = ImageChops.difference(
                    region, Image.new("RGB", region.size, PAPER)
                ).getbbox()
                return right if anchor == "right" else (left + right) / 2

            self.assertLessEqual(abs(edges(self.orig) - edges(pixels(dest / result["image"]))), 0.5)
