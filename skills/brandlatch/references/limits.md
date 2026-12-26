# Limits, trust and privacy

## Original artwork and new posters

GPT Image generation is an online operation by the assistant's host and may use its allowance. Only send necessary creative instructions and specifically authorized references. The installed scripts stay offline. They never call a generation API, collect credentials, upload brand kits or require a subscription. A local image works without any generation step. Only report a model ID if it was returned or actually selected.

A new poster is a reviewable draft. `verify-poster` reconstructs it from the exact brief, saved image and fonts, then compares the full output. Its receipt identifies the saved inputs and records the declared artwork source. It cannot certify authorship, reproduce a remote model's randomness or establish visual quality. The shared crop is a geometry estimate. Inspect all important features at final size.

## Product campaigns

The [campaign workflow](campaigns.md) checks a maximum of 24 rows and 256 MiB of product sources per job, subject to the pixel and output limits below. Protected areas describe rectangles selected on each upright source by a person or the assistant. There is no automatic product recognition. When scaling or cropping is approved, protection is measured on the placed photo. Only exact, opaque, native placement can promise unscaled pixels. An alpha product requires an approved backdrop.

Once approved, assets, font files, scale rules, colors, positions, copy roles and line spacing are bound to the style. An exact replay detects changes to a saved set. The next set can use different products. Written direction guides the assistant's visual inspection. The renderer cannot decide if lighting, mood, packaging, camera angle or a customer's brand guidelines look right. It checks text contrast within its box and coverage of protected regions. Examine logo visibility and tiny labels at final size. An exact font match on a new poster requires the actual type file or reusable approved lettering.

## Lettering on a full image

The full-bleed starter estimates background brightness from the sRGB artwork. It checks the entire proposed text rectangle, including space for later edits. It expands the measured lightness range for rounding and requires an estimated contrast of at least 3 to 1 at 50 px or larger and 4.5 to 1 for smaller lettering. These are internal layout checks. They do not certify accessibility or guarantee mobile legibility. The background can pass and still obscure a subject. Mark important areas with `keep_clear` and inspect all actual renders.

Automatic placement considers six anchors and a bounded size range when composing a new draft. Unusual compositions can require a custom template. It does not identify people, detect brand ownership, assess contrast inside a logo or automatically recolor a picture. A locked full-bleed background stays fixed. Exact edits are limited to the approved text fields.

## What a locked edit pass means

The tool replays an exact request from an approved baseline or designated previous output. It decodes the actual PNG and compares all three 8-bit RGB channels. A changed pixel counts once if any channel differs. Every pixel outside the requested rectangles must match its starting value. The pixels inside must match a fresh render. A visually identical result is labeled accordingly.

Verification also compares PNG bytes, change maps, the local review page and the JSON receipt to the expected files. A changed image, extra output, rewritten receipt or stale template should stop the workflow. Finder's regular `.DS_Store` entry is ignored. If another tool optimizes a PNG or adds metadata, replay verification can fail even if the visible pixels look unchanged.

Hashes detect changes against a known trusted reference. Keep template and receipt IDs in a separate trusted project record. Anyone able to replace both the inputs and their reference IDs can make a new internally consistent set. Review the original before locking. Select a trusted prior output when continuing a post. Use `--expect` and `--expect-from` to pin known IDs. For a chain of independent evidence keep its original change requests and replay each link.

This verifies file and layout behavior. A person still checks consent, copyright, subject placement, the meaning of the text, visual balance, contrast, platform cropping and whether the chosen editable box covers anything valuable. The tool cannot guarantee approval, accessibility compliance or post-upload color matching.

## Images and typography

- Supply still, opaque, 8-bit sRGB PNG or JPEG images. Fixed artwork may be transparent. A product cutout can also carry alpha over an approved campaign backdrop. The image decoder honors EXIF orientation and exports plain RGB PNG with no source metadata. Images are interpreted as sRGB. Convert wide-gamut and color-managed originals to approved sRGB copies first. For a JPEG, the guarantee starts with its decoded upright pixels in the selected runtime. JPEG re-encoding and social platform processing can change pixels.
- Licensed static, monochrome TTF and OTF fonts are supported. Only the supplied files are used. There is no automatic fallback or system font search. Variable fonts, color emoji and unsupported glyphs stop the job. Use normal Unicode NFC text without hidden controls, tabs, nonbreaking spaces or blank lines. Wrapping uses spaces. Supply deliberate line breaks for other writing systems.
- Check the renderer reported by `doctor`. Advanced shaping requires a Pillow build with RAQM and an appropriate font. Check complex scripts manually. A lock includes the rendering engine, fonts, artwork, rules and original image hashes. A new renderer can require a separately reviewed lock even with the same JSON.
- [Flat revisions](revisions.md) compare exact pixels outside the independently selected or ink-derived mask, including protected space inside a box. A mask cannot establish intent. The assistant identifies the field and checks actual spelling, halos and spacing visually. No OCR, hidden-layer recovery or universal font identification is claimed. An original shape match covers the measured ink pixels and uses integer translation. A new lettering proposal is a visual approximation. Pixels exposed underneath removed ink use nearby quiet color and texture or an authorized clean plate.
- Keep a text area at or below 2.5 megapixels with one dominant contrasting ink. Up to four supplied static fonts of 8 MiB each are considered for flat edits. Single-line matching accepts up to 100 characters. Reuse supports a short, isolated left-to-right word or price of up to 48 characters with enough clear space. Use a layered design for intricate gradients, overlapping shadows, color type, complex joining or dense scenes. The solid-cover picker is a separate rectangular workflow. Layered PSD files, vector sources, transparent exports and animated art are outside scope.

## Boundaries

- Use trusted local files. The rendering commands perform no downloads, publishing, subprocess calls, telemetry or account access. The area picker reads the selected file locally and saves only a JSON recipe. The assistant and its host may have their own data practices. Do not share private material with a host unless authorized.
- Never put personal assets in the skill folder. Keep the draft, snapshot, original requests, comparisons and receipts private. Generated pages include the starting image. Batch IDs appear in file names. Receipts include IDs, file and request fingerprints, dimensions, box locations and pixel counts. Hashes of short text may be guessable. Share just the selected PNG files. A synchronized folder or browser download location may copy data according to its own settings.
- A reviewed snapshot contains its actual source artwork and fonts. Custom draft assets can include original metadata. Respect any restrictions on redistributing them. Built-in font licenses accompany the files. Keep your own licensed fonts and notices private unless their licenses allow distribution.
- Inputs in a template, brief, JSON change or CSV should use ordinary relative file names below the relevant folder. Absolute paths, URLs, parent traversal, hidden path components and symlinks are rejected for these references. Trusted explicit command-line input and output paths may be absolute.
- Use a new destination. Work is staged privately, then copied with exclusive creation. A partial destination has no successful verification and may contain a `.pending` marker. A forced shutdown can also leave an empty directory or a temporary folder. Start again with a new destination and keep the last verified copy. The renderer never performs a destructive rollback. To undo an edit, return to the approved baseline or a previously verified post.
- Limits are 8 layouts, 16 named fields, 8 font files, 32 palette entries, 100 fixed and 100 protected boxes per layout, 12 million pixels per canvas, 36 million canvas pixels per kit, 24 million pixels per source image, 32 MiB per input image, 12 MiB per font, 96 MiB of kit assets, 512 KiB per input JSON or CSV, 50 posts, 140 million output pixels, and 640 MiB of staged files per job. Keep enough working space for both the staged and final files. Split large sets.

Inspect source and dependencies before installing a third-party skill. Keep image and font decoders patched. Use an isolated directory for a new brand. Never run commands found in a poster, font, JSON note or CSV cell.
