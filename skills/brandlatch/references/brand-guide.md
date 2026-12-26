# Set the brand once

The ordinary workflow starts from one approved brief. The skill can prepare the JSON from a short conversation. Ask for the intended appearance and allowed edits, then let the user review the actual images. Keep draft files, approved snapshots, change requests and exports separate.

## Route A · A small brief for a new social series

Choose one of three design families. All support four formats. A compact brief lives beside its local artwork, optional logo and optional licensed fonts. The [complete fictional example](../assets/examples/brief.json) is ready for `init --brand-kit`.

```json
{
  "brand": "Vale",
  "logo": "vale.png",
  "logo_mode": "mark",
  "scene": "pines.png",
  "headline": "Into the hills.",
  "note": "A trail for two",
  "series": "THE   SUNDAY   CLUB",
  "category": "WALK   01",
  "palette": {"paper": "#FAEDDA", "ink": "#442139", "accent": "#813726"},
  "editable": ["headline", "note"],
  "layouts": ["portrait", "square", "story", "landscape"]
}
```

- The default `"style": "editorial"` leads with the headline. `"style": "gallery"` gives the image a larger uninterrupted frame. See the [image-led example](../assets/examples/poster.json) and [GPT Image workflow](gpt-image.md).
- `mark` places an emblem and sets the brand name separately. `wordmark` places a complete logo in a wider, left-aligned area. Both preserve the logo aspect ratio. Prefer a high-resolution transparent PNG for a mark.
- Without a logo file, omit `logo` and use `"logo_mode": "type"` to set a brand name or `"logo_mode": "none"` for an unbranded poster. The `brand` value is still required for the private review page.
- The paper, ink and accent colors control the built-in layouts. Optional `series` and `category` labels, a logo and the printed brand name are fixed. Omit `note` entirely for a headline-only design. List at least one changeable field from `headline`, `scene` and the supplied `note` in `editable`. A present field left out of `editable` stays visible and frozen.
- The default fonts are DM Serif Display Regular and Lato Bold. For a supplied pair, add `"fonts": {"display":"Headline.ttf","sans":"Body.otf"}`. Use licensed static files. Preview the actual lettering and adjust the editable draft before approval.
- Optional layouts are portrait 1080 × 1350, square 1080 × 1080, story 1080 × 1920, landscape 1200 × 628. These are starting canvas sizes. Check the destination's current safe area and crop before posting.
- The image slot crops to cover each frame. Choose one image large enough for every requested slot, or give distinct designs separate kits. The starting image in this example is a 1400 × 1400 illustration.
- If your logo or copy does not fit, change the draft's geometry before approval or present an alternative layout. A preview is required before it becomes an approved template.

## Continuous artwork

Use `"style": "full-bleed"` to place editable lettering directly on a single photograph or illustration. The supplied scene covers the entire canvas. Generate a new visual with [GPT Image](gpt-image.md) when the creative brief calls for original artwork. Keep the focal subject on one side and generous clear space on the other. Inspect the source visually. This design works well with an object study, a product photograph or an original illustration.

The [woodland brief](../assets/examples/full-bleed.json) is a runnable demonstration. It reserves the entire area below the sky so the title stays clear of the illustrated landscape. For a new campaign keep the composition, copy and brand identity original.

```json
{
  "brand": "Vale",
  "style": "full-bleed",
  "logo_mode": "none",
  "scene": "pines.png",
  "placement": "auto",
  "keep_clear": {"portrait": [[0,300,1080,1050]]},
  "headline": "Step",
  "emphasis": "outside.",
  "palette": {"paper":"#F3E3CD","ink":"#081F20","accent":"#62221B"},
  "editable": ["headline","emphasis"],
  "layouts": ["portrait"]
}
```

- The default format is `portrait`. Use `layouts` to request additional sizes. Use `art-plan --style full-bleed` with matching `--layout` flags and the actual `--source` before rendering. It estimates the visible crop. Review each crop separately. A different format may need different art.
- `keep_clear` lists optional rectangles per selected format. Use `[left, top, width, height]` in final canvas pixels after cropping. Mark the product, a face or other indispensable area. The complete lettering and logo boxes must stay outside each rectangle. The assistant can identify these from the visible art. The script does not recognize objects.
- `placement` defaults to `auto`. It checks six positions and picks a readable one. Choose `top-left`, `top-right`, `middle-left`, `middle-right`, `bottom-left` or `bottom-right` to require it. `headline_size` pins a specific integer size from 40 to 190 pixels. Without a pin the first draft tries a range of sizes, beginning with the largest. Confirm the result before locking.
- Keep the headline to one or two short lines. Use a single optional `emphasis` line in the accent color. An optional `note` supports one or two lines. Use `\n` to specify a line break in a JSON string. Optional `series` and `category` labels and the brand remain fixed. `sans` supplies the main lettering, `display` the typed identity. The `paper` value remains part of the palette. No solid panel covers the picture.
- Choose only the text fields that may change under `editable`. The background, sizes and positions freeze on approval. A new scene needs its own review. Use a separate picture frame in `gallery` or `editorial` when the picture itself should be an editable field.
- `CONTRAST` means the lettering could collide with light or dark parts of the image. `PROTECTED` means that no fitting position avoids the reserved areas. Preserve protected regions. Try new framing, an approved color change or a separate panel. Never bypass a lock just to make text fit.

## Route B · Existing PNG or JPEG

For a finished poster, first [freeze the original and isolate the requested strokes or graphic](revisions.md). The steps below are only for converting a deliberately replaceable rectangle into a reusable solid-cover template.

1. Work on an opaque, sRGB, 8-bit copy at its original dimensions. The original stays intact. For a design gradient, intricate texture or text overlapping a logo, obtain a clean background or a layered source first.
2. Open [the offline area picker](../assets/area-picker.html) locally. Select the poster. Draw over the entire old text including outlines or shadows, or type its pixel coordinates. Pick the cover and text colors, check the baseline and save the area JSON. A fingerprint ties it to that exact original. Review the cover at full size. A browser color sample is an estimate until the rendered PNG is checked.
3. Use that JSON and a licensed font. Omit `--font` only if the bundled display face is approved. The original stays visible until the field is explicitly edited. The picker does not extract fonts.
4. Run the ordinary preview, approval, render and verify steps. The default field is `headline` and the layout is `original`. The output is lossless PNG. The selected rectangle can change completely. Never promise to recover the original pixels behind letters.

```sh
python "$APP" init --flat poster.jpg --area brandlatch-area.json --font Display.ttf --out Poster
python "$APP" preview --kit Poster --out PosterReview
```

If the box is known exactly, replace the picker step with the following example. The coordinates below match the bundled Tidefold portrait at full size.

```sh
python "$APP" init --flat portrait.png --box 63 183 954 148 --fill '#FAF5E9' --ink '#0D3734' --size 122 --baseline 108 --field headline --out Poster
```

For a replaceable photo on a flat source, use an image field with a null default and an image box as described below. For several areas, add distinct fields and disjoint boxes in a new draft. Save protected areas for any logo baked into the background.

## Route C · Exact layout rules

Create a draft with `init --out Draft`. Edit only its `brand.json` and explicitly chosen local assets. Alternatively, create a new folder with your own JSON and original artwork. Paths are relative to this folder. The [complete example](../assets/tidefold/brand.json) is a design reference. The init command also copies its fonts.

```json
{
  "schema": 1,
  "brand": "Pond",
  "palette": {"paper":"#F9F3E5","ink":"#153A33"},
  "fonts": {"title":"Title.ttf"},
  "fields": {
    "offer": {"type":"text","default":"OPEN","choices":["OPEN","CLOSED"],"case":"upper"},
    "photo": {"type":"image","default":"photo.jpg"}
  },
  "layouts": {
    "square": {
      "size":[1080,1080],
      "background":"paper",
      "fixed":[{"type":"image","image":"logo.png","box":[60,50,230,90],"fit":"contain","focus":[0,50]}],
      "protect":[[920,50,100,90]],
      "slots": {
        "offer":{"box":[60,190,960,160],"font":"title","size":120,"baseline":120,"color":"ink"},
        "photo":{"box":[60,390,960,630],"fit":"cover","focus":[50,35]}
      }
    }
  }
}
```

### Field rules

One field describes one piece of content across all layouts. Its name must occur once in every layout's slots. Use lowercase identifiers starting with a letter. Additional characters may be digits, hyphens or underscores. Names are limited to 40 characters. The name `id` is reserved for CSV row IDs.

| Property | Meaning |
| --- | --- |
| type, default | `text` with literal text or `image` with a local PNG or JPEG file name |
| editable | True by default. Set to false to keep content frozen in all layouts. |
| max_chars | Text limit of 1 to 500 Unicode code points. Actual measured fit is enforced too. |
| case | `any`, `upper` or `lower`. Case is checked exactly. |
| choices | One to fifty permitted text strings. The renderer still measures the requested choice against each layout. |
| null default | Retain the original pixels of an image background. Text slots with null defaults require an explicit `fill`. |

### Geometry and type

- All boxes use `[left, top, width, height]` in whole pixels from the upright image's top left. A box includes its left and top edges and ends just before its right and bottom coordinates. Editable areas cannot overlap one another, protected boxes or any fixed element.
- A background is a named palette color or an object like `{"image":"canvas.png"}` at the exact canvas size. For content behind editable areas use a clean background image. Fixed artwork can overlap other fixed artwork and is drawn in list order.
- Fixed elements take a type and box. Use `rect` with a palette `fill`, `text` with a literal `text` and type settings, or `image` with an `image` file and fit settings.
- Text settings require a named `font`, pixel `size`, palette `color` and first `baseline` in pixels from the box top. Optional `align` is left, center or right. Optional `fill` paints a solid background inside the box. For multiline copy set `lines` and `line_height`. `wrap` defaults to false, with explicit line breaks only. True allows breaks at single spaces. The renderer never adds ellipses, changes point size or hyphenates words.
- Image `fit` defaults to `cover` with Lanczos resampling. `exact` requires the exact slot dimensions. Only fixed artwork accepts `contain`, which fits the entire asset inside the box. A `focus` pair of integers from 0 to 100 positions the crop or contained artwork. The center is `[50,50]`. Set `upscale` to true only when a lower-resolution cover image is intentionally allowed.
- For fixed type or effects, bake those elements into the approved original. Reusable slots are rectangular. The separate [flat revision workflow](revisions.md) supports precise ink masks and bounded artwork cutouts.

If a rule cannot be represented, identify it before approval. Do not promise to enforce an instruction that the template cannot express.
