"""Black-box checks of the real multi-product workflow. All brands are fictional."""

from __future__ import annotations

import shutil
from PIL import Image, ImageChops

if __package__:
    from .test_brandlatch import CliCase, SKILL, obj, save, content
else:
    from test_brandlatch import CliCase, SKILL, obj, save, content

FIX = SKILL / "assets/product-sample"
INVALID = "0" * 64


class Campaign(CliCase):
    def setUp(self):
        super().setUp()
        self.src = self.work / "products"
        shutil.copytree(FIX, self.src)
        self.style = self.src / "style.json"
        self.items = self.src / "products.json"
        self.draft_root = self.work / "sample"
        self.snapshot = self.work / "style"
        self.first = ("--style", self.style, "--products", self.items)
        self.batch = ("--lock", self.snapshot, "--products", self.items)

    def draft_preview(self, *args, error=None):
        return self.invoke("style-preview", *self.first, "--out", self.draft_root, *args, error=error)

    def freeze(self, review, error=None):
        return self.invoke(
            "style-lock",
            *self.first,
            "--approve",
            self.draft_root,
            "--expect",
            review,
            "--out",
            self.snapshot,
            error=error,
        )

    def prepare(self):
        preview = self.draft_preview()
        self.token = self.freeze(preview["preview"])["style"]
        self.args = [*self.batch, "--expect", self.token]
        return preview

    def check(self, error=None):
        return self.invoke("campaign-check", *self.args, error=error)

    def build(self, pin, error=None):
        return self.invoke("campaign", *self.args, "--out", self.out, "--plan", pin, error=error)

    def replay_result(self, pin, receipt, error=None):
        return self.invoke(
            "verify-campaign",
            *self.args,
            "--result",
            self.out,
            "--plan",
            pin,
            "--receipt",
            receipt,
            error=error,
        )

    def adjust(self, idx=0, **changes):
        data = obj(self.items)
        data["products"][idx].update(changes)
        save(self.items, data)

    def change_style(self, **changes):
        save(self.style, {**obj(self.style), **changes})

    def single(self):
        data = obj(self.items)
        save(self.items, {**data, "products": data["products"][:1]})

    def test_six_unmodified_products_one_locked_style_and_all_masters(self):
        original = content(self.src)
        preview = self.prepare()
        self.assertEqual(preview["status"], "draft")
        self.assertEqual(
            self.invoke("style-check", "--lock", self.snapshot, "--expect", self.token)["fields"],
            ["flavor"],
        )
        self.assertEqual(len(list(self.draft_root.rglob("*.png"))), 1)
        plan = self.check()
        self.assertEqual(
            (plan["count"], plan["resized"], plan["cropped"], plan["repeated_photos"]), (6, 0, 0, 0)
        )
        result = self.build(plan["plan"])
        checked = self.replay_result(plan["plan"], result["receipt"])
        self.assertEqual(checked["masters"], result["masters"])
        self.assertEqual(checked["over_product"], 0)
        self.assertEqual(len(set(checked["masters"])), 6)
        cards = obj(self.out / "campaign.json")["products"]
        self.assertEqual({c["fields"]["flavor"]["size"] for c in cards}, {46})
        self.assertEqual(len({c["fields"]["label"]["shape"] for c in cards}), 1)
        self.assertEqual(len({c["fixed_layer_coverage"] for c in cards}), 1)
        for i, (card, row) in enumerate(zip(cards, obj(self.items)["products"], strict=True), 1):
            image = self.out / card["file"]
            self.assertEqual(image.name, f"{i:02}-{row['id']}.png")
            master = self.out / "masters" / image.stem
            self.assertEqual((master / "original.png").read_bytes(), image.read_bytes())
            self.invoke("check-master", "--master", master, "--expect", card["master"], "--source", image)
            with Image.open(self.src / row["photo"]) as original_photo, Image.open(image) as final:
                self.assertFalse(final.info)
                change = ImageChops.difference(original_photo.convert("RGB"), final)
                self.assertIsNone(change.crop((0, 164, 561, 570)).getbbox())
                self.assertIsNotNone(change.getbbox())
            if i == 1:
                self.assertEqual((self.draft_root / preview["image"]).read_bytes(), image.read_bytes())
        self.assertEqual(content(self.src), original)

    def test_new_brief_with_client_names_custom_font_and_alternate_placement(self):
        self.single()
        style = obj(self.style)
        shutil.copyfile(SKILL / "assets/fonts/Lato-Bold.ttf", self.src / "Approved.ttf")
        style["art"] = []
        style["brand"] = "Fictional Bakery"
        style["type"]["flavor"].update(font="Approved.ttf", align="left", color="#FFF0A2", size=32)
        style["type"]["label"].update(text="Take one home.", align="right", size=17)
        save(self.style, style)
        self.adjust(origin="supplied")
        self.prepare()
        plan = self.check()
        result = self.build(plan["plan"])
        self.assertEqual(result["count"], 1)
        self.assertEqual(obj(self.out / "campaign.json")["products"][0]["fields"]["flavor"]["size"], 32)

    def test_approval_binds_chosen_art_review_and_type(self):
        p = self.draft_preview()
        self.freeze(INVALID, "PREVIEW_ID")
        self.change_style(direction="Another direction")
        self.freeze(p["preview"], "PREVIEW_CHANGED")
        self.assertFalse(self.snapshot.exists())

    def test_wrong_photo_after_draft_is_blocked(self):
        p = self.draft_preview()
        self.adjust(photo="lemon.jpg")
        self.freeze(p["preview"], "MASTER_CHANGED")
        self.assertFalse(self.snapshot.exists())

    def test_modified_logo_and_saved_metadata_are_not_trusted(self):
        self.single()
        self.prepare()
        path = self.snapshot / "layers/graphic-0"
        shutil.copyfile(self.src / "lemon.jpg", path)
        self.check("STYLE_CHANGED")

    def test_user_cannot_update_fixed_copy_through_product_list(self):
        self.prepare()
        self.adjust(values={"flavor": "Lemon", "label": "New logo"})
        self.check("SCOPE")
        self.adjust(values={})
        self.check("SCOPE")
        self.adjust(values={"flavor": "Lemon"}, art=[])
        self.check("SCHEMA")

    def test_invalid_asset_or_origin_fails_closed(self):
        for filename in [
            "../hidden.png",
            "/tmp/x.png",
            "https://example.invalid/private.png",
            ".hidden.png",
        ]:
            with self.subTest(filename=filename):
                self.adjust(photo=filename)
                self.draft_preview(error="PATH")
        self.adjust(photo="caramel.jpg", origin="script")
        self.draft_preview(error="ORIGIN")
        self.adjust(origin="supplied")
        self.change_style(art=[dict(file="wordmark.png", origin="script", box=[72, 22, 417, 139])])
        self.draft_preview(error="ORIGIN")

    def test_linked_source_never_followed(self):
        path = self.src / "another.jpg"
        try:
            path.symlink_to(self.src / "caramel.jpg")
        except (OSError, NotImplementedError):
            self.skipTest("File links unavailable.")
        self.adjust(photo="another.jpg")
        self.draft_preview(error="PATH")

    def test_longest_last_product_stops_set_instead_of_shrinking(self):
        self.prepare()
        self.adjust(5, values={"flavor": "W" * 24})
        self.assertIn("06", self.check("OVERFLOW")["message"])
        self.build(INVALID, "OVERFLOW")
        self.assertFalse(self.out.exists())

    def test_no_text_over_label_or_crop_of_products(self):
        self.adjust(protect=[[0, 0, 490, 252]])
        self.draft_preview(error="COLLISION")
        self.adjust(protect=[[0, 600, 561, 34]])
        self.draft_preview(error="COLLISION")
        self.adjust(protect=[])
        self.draft_preview(error="PROTECT")
        self.adjust(protect=[[0, 0, 561, 701]])
        self.change_style(fit="cover", size=[500, 701])
        self.draft_preview(error="BOX")
        self.change_style(fit="cover", size=[545, 701])
        self.draft_preview(error="CROP")

    def test_crop_and_protected_coordinates_reported(self):
        self.single()
        self.adjust(protect=[[38, 166, 450, 384]], focus=[50, 50])
        self.change_style(fit="cover", size=[545, 701])
        sample = self.draft_preview()
        self.assertTrue(sample["master"])
        data = obj(self.draft_root / "preview.json")["report"]
        self.assertTrue(data["cropped"])
        self.assertEqual(data["protected_ltrb"], [[30, 166, 480, 550]])

    def test_approved_backdrop_with_transparent_product_and_no_upscale(self):
        self.single()
        self.adjust(photo="wordmark.png", origin="supplied", protect=[[10, 20, 2150, 680]])
        self.change_style(
            fit="contain",
            frame=[76, 210, 410, 260],
            backdrop={"file": "caramel.jpg", "origin": "gpt-image"},
            art=[],
        )
        self.draft_preview()
        row = obj(self.draft_root / "preview.json")["report"]
        self.assertTrue(row["alpha_composited"] and row["resized"])
        self.assertFalse(row["cropped"])
        self.assertEqual(row["placement_xywh"][:1], [76])

    def test_contrast_and_missing_backdrop_never_get_silent_repair(self):
        style = obj(self.style)
        style["type"]["flavor"]["color"] = "#001DB5"
        save(self.style, style)
        self.draft_preview(error="CONTRAST")
        self.change_style(frame=[0, 100, 510, 520])
        self.draft_preview(error="BACKDROP")

    def test_exact_means_no_automatic_rescaling(self):
        self.change_style(size=[562, 701])
        self.draft_preview(error="SIZE")
        self.change_style(fit="cover")
        self.draft_preview(error="RESOLUTION")

    def test_second_batch_reuses_approved_style_with_new_order(self):
        self.prepare()
        rows = obj(self.items)
        rows["products"] = list(reversed(rows["products"][1:]))
        save(self.items, rows)
        pin = self.check()
        self.assertEqual(pin["count"], 5)
        self.build(pin["plan"])
        cards = obj(self.out / "campaign.json")["products"]
        self.assertEqual([c["id"] for c in cards], [r["id"] for r in rows["products"]])

    def test_substituted_file_or_reordered_plan_cannot_publish(self):
        self.prepare()
        pin = self.check()["plan"]
        data = obj(self.items)
        data["products"].reverse()
        save(self.items, data)
        self.build(pin, "PLAN_CHANGED")
        self.assertFalse(self.out.exists())
        pin = self.check()["plan"]
        shutil.copyfile(self.src / "lemon.jpg", self.src / "caramel.jpg")
        self.build(pin, "PLAN_CHANGED")
        self.assertFalse(self.out.exists())
        self.assertEqual(self.check()["repeated_photos"], 1)

    def test_prevent_overwrite_and_detect_changed_exports(self):
        self.single()
        self.prepare()
        pin = self.check()["plan"]
        result = self.build(pin)
        original = content(self.out)
        self.build(pin, "EXISTS")
        self.assertEqual(content(self.out), original)
        self.replay_result(pin, INVALID, "RECEIPT")
        image = self.out / "posters/01-caramel.png"
        image.write_bytes((self.src / "caramel.jpg").read_bytes())
        self.replay_result(pin, result["receipt"], "POSTER_CHANGED")

    def test_ids_unknown_fields_and_duplicates_refuse(self):
        self.adjust(1, id="caramel")
        self.draft_preview(error="PRODUCT_ID")
        self.adjust(1, id="../x")
        self.draft_preview(error="PRODUCT_ID")
        self.adjust(1, id="x", unknown="bad")
        self.draft_preview(error="SCHEMA")

    def test_demo_only_shows_commercial_choices_and_custom_option(self):
        output = self.invoke("demo", "--out", self.out)
        self.assertEqual(output["directions"], 4)
        self.assertTrue(output["custom"])
        self.assertEqual(
            set(content(self.out)),
            {"citrus.jpg", "bakery.jpg", "collection.jpg", "series.jpg", "retail.png", "index.html"},
        )
        self.invoke("demo", "--out", self.out, error="EXISTS")
        self.invoke("init", "--out", self.work / "surprise", error="BRIEF")

    def correction_source(self):
        self.prepare()
        plan = self.check()["plan"]
        batch = self.build(plan)
        self.rename = self.work / "rename.json"
        self.corrected = self.work / "correction"
        self.request = {
            "id": "caramel",
            "field": "flavor",
            "before": "Salted Caramel",
            "after": "Sea Salt Caramel",
        }
        save(self.rename, self.request)
        return [
            *self.args,
            "--plan",
            plan,
            "--from",
            self.out,
            "--expect-from",
            batch["receipt"],
            "--request",
            self.rename,
        ]

    def test_single_rename_matches_full_campaign_including_font_bearings(self):
        args = [*self.correction_source(), "--position", 1, "--only", "flavor"]
        original = content(self.out)
        result = self.invoke("correct-product", *args, "--out", self.corrected)
        self.assertEqual(result["outside"], 0)
        self.assertEqual(result["treatment"]["method"], "approved-type")
        self.assertEqual(result["treatment"]["size_px"], 46)
        self.assertEqual(result["treatment"]["baselines"], [624])
        verify = [*args, "--result", self.corrected, "--receipt"]
        self.assertEqual(
            self.invoke("verify-correction", *verify, result["receipt"])["after"], result["after"]
        )
        self.invoke("verify-correction", *verify, INVALID, error="WRONG_REVISION")
        self.assertEqual(content(self.out), original)
        old = self.out / "posters/01-caramel.png"
        new = self.corrected / result["image"]
        self.assertEqual((self.corrected / "before/original.png").read_bytes(), old.read_bytes())
        with Image.open(old) as before, Image.open(new) as after:
            changed = ImageChops.difference(before, after)
            self.assertTrue(changed.getbbox())
            self.assertIsNone(changed.crop((0, 0, 561, 577)).getbbox())
            self.assertIsNone(changed.crop((0, 639, 561, 701)).getbbox())
        self.adjust(values={"flavor": self.request["after"]})
        fresh = self.work / "replay"
        self.invoke("campaign", *self.args, "--out", fresh, "--plan", self.check()["plan"])
        self.assertEqual(new.read_bytes(), (fresh / "posters/01-caramel.png").read_bytes())
        for item in sorted((fresh / "posters").glob("*.png"))[1:]:
            self.assertEqual(item.read_bytes(), (self.out / "posters" / item.name).read_bytes())

    def test_correction_cannot_retarget_modify_locked_label_or_replace_a_set(self):
        self.single()
        args = self.correction_source()
        cases = [
            (2, "flavor", {}, "POSITION"),
            (1, "flavor", {"before": "Salted"}, "WRONG_PRODUCT"),
            (1, "flavor", {"id": "lemon"}, "WRONG_PRODUCT"),
            (1, "flavor", {"after": "Salted Caramel"}, "NO_CHANGE"),
            (1, "label", {"field": "label"}, "SCOPE"),
            (1, "label", {}, "SCOPE"),
            (1, "flavor", {"after": "W" * 24}, "OVERFLOW"),
            (1, "flavor", {"extra": True}, "SCHEMA"),
        ]
        for position, key, changes, err in cases:
            with self.subTest(code=err, changes=changes):
                save(self.rename, {**self.request, **changes})
                self.invoke(
                    "correct-product",
                    *args,
                    "--position",
                    position,
                    "--only",
                    key,
                    "--out",
                    self.corrected,
                    error=err,
                )
                self.assertFalse(self.corrected.exists())

    def test_correction_will_notice_a_modified_neighbor_and_tampered_mask(self):
        args = [*self.correction_source(), "--position", 1, "--only", "flavor"]
        result = self.invoke("correct-product", *args, "--out", self.corrected)
        (self.corrected / "allowed.png").write_bytes(b"corrupted")
        self.invoke(
            "verify-correction",
            *args,
            "--result",
            self.corrected,
            "--receipt",
            result["receipt"],
            error="MASK_CHANGED",
        )
        (self.out / "posters/04-lemon.png").write_bytes(b"corrupted")
        self.invoke("correct-product", *args, "--out", self.work / "another", error="POSTER_CHANGED")

    def test_invisible_but_opaque_graphic_blocks_the_draft(self):
        # An accidental crop from the same photograph would disappear on placement.
        with Image.open(self.src / "caramel.jpg") as src:
            src.crop((10, 10, 250, 90)).save(self.src / "graphic.png")
        self.change_style(art=[{"file": "graphic.png", "origin": "supplied", "box": [10, 10, 240, 80]}])
        self.draft_preview(error="EMPTY_LAYER")
        self.assertFalse(self.draft_root.exists())

    def test_five_retail_cards_two_variables_and_only_a_price_correction(self):
        self.first = (
            "--style",
            self.src / "retail-style.json",
            "--products",
            self.src / "retail-products.json",
        )
        self.batch = ("--lock", self.snapshot, "--products", self.src / "retail-products.json")
        preview = self.prepare()
        self.assertEqual(self.check()["fields"], ["name", "price"])
        plan = self.check()["plan"]
        result = self.build(plan)
        self.assertEqual(result["count"], 5)
        self.replay_result(plan, result["receipt"])
        with Image.open(self.out / "contact.png") as contact:
            self.assertEqual(contact.size, (2160, 540))
        self.assertEqual(
            (self.draft_root / preview["image"]).read_bytes(),
            (self.out / "posters/01-lemon.png").read_bytes(),
        )
        before = content(self.out)
        req = self.work / "price.json"
        save(req, {"id": "raspberry", "field": "price", "before": "$8", "after": "$7"})
        args = [
            *self.args,
            "--plan",
            plan,
            "--from",
            self.out,
            "--expect-from",
            result["receipt"],
            "--request",
            req,
            "--position",
            2,
            "--only",
            "price",
        ]
        edited = self.work / "new price"
        changed = self.invoke("correct-product", *args, "--out", edited)
        self.assertEqual(changed["outside"], 0)
        self.assertEqual(changed["treatment"]["alignment"], "right")
        self.invoke("verify-correction", *args, "--result", edited, "--receipt", changed["receipt"])
        self.assertEqual(before, content(self.out))
        with (
            Image.open(self.out / "posters/02-raspberry.png") as first,
            Image.open(edited / changed["image"]) as second,
        ):
            delta = ImageChops.difference(first, second)
            self.assertIsNotNone(delta.getbbox())
            self.assertIsNone(delta.crop((0, 0, 415, 701)).getbbox())
            self.assertIsNone(delta.crop((0, 0, 561, 589)).getbbox())
