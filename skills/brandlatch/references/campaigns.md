# One look, multiple products

Use this route for product carousels, recurring drops and price or flavor cards. The assistant prepares the local files. The user supplies products, copy and preferences in their own words.

## First use

1. Offer the [visual choices](../assets/showroom/index.html) when useful. A reference, a written direction or a client's own layout takes priority. Ask for the campaign channel, what stays fixed, what changes and a clear photo-to-name mapping when missing. A customer can skip the form. Their choice is a draft brief.
2. Inspect every original. Preserve a read-only source copy, note each product's order and mark the packaging, labels and silhouette that must stay clear. For separate generated artwork, use [GPT Image](gpt-image.md). Keep fixed lettering and logos as one approved layer each. Generate independent art once and reuse it. Never ask a model to regenerate a real product six times.
3. Show the first actual product in the proposed design. Review the typeface, hierarchy, exact spelling, scale, fixed lines, framing, label clearance and treatment of any new art. If needed, offer another proposal in a new folder. Do not batch or save an approved style until the user approves the displayed version. A user may request a draft only.
4. Record the approved ID, written preferences, reference permissions and allowed changes separately. Keep the exact preview and source assets. Reuse them for later sets. A change to typography, logo, spacing or another fixed rule requires a new version and review. A new photo or permitted variable value only needs a fresh preflight.
5. The design enforces measurable rules. Check light, perspective, visual weight and brand fit on every actual image. If a file does not fit, preserve the approved design, name the affected product and offer a different crop for approval or a replacement photo. Do not silently scale down the title or modify packaging.

## Try the fictional collection

Use [setup](setup.md) first. Work in a new private folder outside the program. Paths below use the installed sample. For your own project set `DATA` to the folder containing its files. The demo selector copies existing references without making new artwork.

```sh
python "$APP" demo --out Choose
DATA="$SKILL/assets/product-sample"
python "$APP" style-preview --style "$DATA/style.json" --products "$DATA/products.json" --out Preview
```

Inspect `Preview/index.html` and `Preview/sample/original.png`. Keep the exact 64-character `preview` ID. After the user approves that preview, assign `PREVIEW_ID` to the saved value. For this fictional test, approve only the example in its own folder.

```sh
python "$APP" style-lock --style "$DATA/style.json" --products "$DATA/products.json" --approve Preview --expect "$PREVIEW_ID" --out approved
```

Save the returned `style` value as `STYLE_ID`. Keep that ID outside the approval folder. Check the new set before rendering. Check the repeated-photo count and all proposed scaling and crops. Confirm the intended order and revisions.

```sh
python "$APP" style-check --lock approved --expect "$STYLE_ID"
python "$APP" campaign-check --lock approved --expect "$STYLE_ID" --products "$DATA/products.json"
```

Assign `PLAN_ID` to the returned `plan`. The plan binds the selected style, order, exact photo files, coordinates, values and rendered pixels. A changed input needs a new plan.

```sh
python "$APP" campaign --lock approved --expect "$STYLE_ID" --products "$DATA/products.json" --plan "$PLAN_ID" --out Series
```

Keep `receipt` as `SERIES_ID` and save the list of `masters`. Replay from the exact inputs and IDs.

```sh
python "$APP" verify-campaign --lock approved --expect "$STYLE_ID" --products "$DATA/products.json" --plan "$PLAN_ID" --result Series --receipt "$SERIES_ID"
```

Inspect `Series/index.html`, `contact.png` and the numbered PNGs in `Series/posters`. Compare to upright originals at full size and in a phone preview. Use only the approved final images for delivery. A pass still requires visual review. Keep the original product list for this set intact. Use a separate list for future sets.

### Try a second style with the same products

In a fresh work folder, repeat the preview and approval steps using [retail-style.json](../assets/product-sample/retail-style.json) and [retail-products.json](../assets/product-sample/retail-products.json) in place of the first two JSON files. Use the retail list for all subsequent steps. This five-item example uses a small left-aligned logo, a fixed series label, bold names and right-aligned prices. Inspect the same product in both designs. Reuse neither approval for the other. For a correction in this set, try position 2 with `--only price` and `{"id":"raspberry","field":"price","before":"$8","after":"$7"}`.

## One corrected headline, name or price

For the sample, save the following fictional request as `rename.json` in the work folder. Use the exact original words. The field must be variable. Select the starting set by receipt, card number and product ID.

```json
{"id":"caramel","field":"flavor","before":"Salted Caramel","after":"Sea Salt Caramel"}
```

```sh
python "$APP" correct-product --lock approved --expect "$STYLE_ID" --products "$DATA/products.json" --plan "$PLAN_ID" --from Series --expect-from "$SERIES_ID" --position 1 --only flavor --request rename.json --out Correction
```

Save the new `receipt` as `EDIT_ID` and replay.

```sh
python "$APP" verify-correction --lock approved --expect "$STYLE_ID" --products "$DATA/products.json" --plan "$PLAN_ID" --from Series --expect-from "$SERIES_ID" --position 1 --only flavor --request rename.json --result Correction --receipt "$EDIT_ID"
```

The command verifies the entire starting series. The selected poster is composed again from its original photo using the approved typography. Only the original and replacement letter strokes may change. Review `Correction/index.html` and `Correction/after/original.png`. Other products and the previous set stay intact. For several edits or the next campaign, prepare a new list with exactly the authorized changes, keep the original list, preflight it and compare the new set with its predecessor.

## Assistant file reference

Use UTF-8. All file references are relative to the relevant JSON file. Keep one dedicated project per brand. Numeric boxes are whole `[x, y, width, height]` pixels measured from the top left. Choose a reviewed sRGB copy if the source uses a different color space. Keep the raw original. Metadata and origin labels cannot prove provenance.

- The [style file](../assets/product-sample/style.json) uses `brandlatch-style-1` with `brand`, written `direction`, canvas `size`, `fit` and `type`. A variable field omits `text`. A fixed field includes its exact `text`. Give each field a separate `box`, static `font`, `size` in pixels, first `baseline` relative to the box top, hex `color` and `align` of left, center or right. Allow explicit line breaks with `lines` and `line_height`. Set `max_chars` if needed. Fit is measured with actual glyphs. Use `bundled-display` for DM Serif Display or `bundled-bold` for Lato Bold, or a licensed static TTF or OTF path. Up to 12 type fields and eight fonts.
- Use `art` for up to six fixed graphics, each with `file`, `origin`, `box` and optional `align`. A logo fits within its box without enlargement. Use a supplied transparent PNG when appropriate. Place art and type in separate boxes. An optional opaque `backdrop` has a file, origin and exactly the canvas dimensions. Specify `frame` to place products in a smaller part of this background. The optional `contrast_tenths` sets a 20 to 210 threshold. The default 30 means 3 to 1. Check small copy and logos visually.
- The [product list](../assets/product-sample/products.json) uses `brandlatch-products-1`. Supply 1 to 24 ordered rows, each with a unique lowercase `id`, local `photo`, declared `origin` of `supplied` or `gpt-image`, one or more `protect` boxes in **upright source pixels** and exactly the variable `values`. Use `{}` when only the photo changes. An ID may appear in filenames. Avoid sensitive identifiers.
- Choose `exact` for native placement in the frame. For assorted sizes, use `contain` over an approved background to fit the entire photo without enlargement. Transparent product cutouts need a backdrop. Use `cover` only for an approved crop. It can downsample, never upscale. Each cover row can set `focus` as two percentages, default `[50,50]`. The job stops if a protected area is cropped or touched by overlay ink. After approved resampling the comparison applies to the placed photo.
- If any input, plan or ID changed, preserve the current folders. Recover the trusted inputs or review a separate draft. A direction or origin is a declaration. The software does not recognize products, tiny labels or whether a visual matches a mood.

## Optional local MCP tools

Use only if the user already connected the project. A local client points to one prepared folder with `style.json` and `products.json`. With explicit output access use `preview_product_style` and inspect `preview-<run>/index.html`. After user approval, the local CLI creates `approved` using that actual preview and its saved ID. Use `check_product_series` to get the plan, `render_product_series` to create `series-<run>` and `verify_product_series` to replay it. Use the local CLI for single-card corrections. The server has no style approval, image generation or publishing tool. New creative work still uses the host's GPT Image tool or approved originals.
