# BrandLatch · Social media templates that stay on brand

**Change the post. Keep the brand.**

Turn one idea into a finished poster with GPT Image artwork or your own photo, precise lettering and a consistent brand layout. The same Agent Skill can keep a series consistent. Review a brand once, choose exactly which fields can change and export lossless PNGs with a before-and-after comparison. Each export includes a change map and a record you can replay.

## Try it with an assistant

> Use $brandlatch to change just the price on the first GPT poster. Keep the same digits and logo style. Verify that nothing else changed and show the original beside the result.

> Use $brandlatch to make a complete Instagram poster for a fictional coastal print series. Generate a lighthouse at sunset with the latest GPT Image available. Write a short title, choose the colors, add the name Westhaven and export portrait and Story versions.

> Use $brandlatch to create a full-bleed drink poster. Use GPT Image for a sparkling citrus soda against plum. Keep the glass clear and add editable, high-contrast words on the quiet side.

> Use $brandlatch to show me the fictional Tidefold example. Change only the headline to “Follow the tide.” and show the portrait before and after. Tell me if any pixels moved outside the headline.

> Use $brandlatch to prepare a reusable template from my logo, licensed fonts, brand colors and photo. Only the headline and photo should change. Show me the four formats before locking them.

> Use $brandlatch to update only slide 2 of my approved carousel. Keep its previous headline and picture, replace the note with “Meet by the gate” and verify it.

## Install

Unzip the package and keep the entire `brandlatch` directory together. In Codex, put the folder in the project's `.agents/skills/` or the user's `~/.agents/skills/`. Check for an existing copy first. Follow [Codex's local skill guidance](https://developers.openai.com/codex/skills/) if your client uses another supported location. Reopen the client if the new skill is missing. Invoke it with `$brandlatch`.

Use Python 3.11+ with the two packages in [requirements.txt](requirements.txt). See [setup and exact commands](references/setup.md) for environment preparation, first use and troubleshooting.

## Five-minute test

From a separate working folder, set the absolute path to this skill and run the following with a prepared interpreter.

```sh
SKILL="/path/to/brandlatch"
python "$SKILL/scripts/brandlatch.py" doctor
python "$SKILL/scripts/brandlatch.py" demo --out BrandLatchTrial
python -B -m unittest discover -s "$SKILL/tests" -v
```

Open `BrandLatchTrial/headline/index.html`. Compare the pictures. The demo also creates a three-card carousel and a follow-up edit that keeps the first change. The scripts work without a remote service, API account or publishing connection.

## Your starting point

| I have | Use |
| --- | --- |
| A poster idea without a photo | [Generate the visual, add exact text and verify the poster](references/gpt-image.md) or try the [offline example](references/setup.md#try-a-complete-new-poster-locally) |
| Text directly on a photograph or illustration | [Full-bleed layout](references/brand-guide.md#continuous-artwork), protected subject areas and a [runnable brief](assets/examples/full-bleed.json) |
| Logo, colors, copy and artwork | [One-time brief](references/brand-guide.md#route-a--a-small-brief-for-a-new-social-series) and the [fictional Vale example](assets/examples/brief.json) |
| A finished GPT poster, JPG or PNG | [Freeze the original, match the type and verify an isolated change](references/revisions.md) or [try the flat sample](references/setup.md#try-a-complete-new-poster-locally) |
| A reusable solid cover for one whole rectangle | [Offline area picker](assets/area-picker.html) and [poster instructions](references/brand-guide.md#route-b--existing-png-or-jpeg) |
| A precise design system | [Layout rules](references/brand-guide.md#route-c--exact-layout-rules) and [full template](assets/tidefold/brand.json) |
| An approved lock and new copy | [Single posts, batches and revisions](references/setup.md) |

Original generation uses your assistant's online image tool and its usage limits. Model selection depends on your host. The local scripts never send files or call a paid API. The new poster workflow verifies a draft by replaying it from the saved artwork. Approving a layout is a separate choice.

BrandLatch preserves the first GPT poster and each verified flat revision as separate local masters. It tests the original words against fonts, can reuse original shapes, and isolates new lettering when a visual match is appropriate. It cannot identify every font, recover hidden pixels or read words automatically. Inspect the actual edit and mask. Share chosen PNGs alone. Keep originals, licensed assets, comparisons and receipts private.

[Limits, privacy and trust](references/limits.md) · [Code license](LICENSE) · [Font attribution](NOTICE.md)
