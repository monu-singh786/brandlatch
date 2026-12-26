# BrandLatch · Social Media Templates That Stay on Brand

**Change the post. Keep the brand.** An open-source Agent Skill for repeatable Instagram carousels, stories, Facebook graphics and LinkedIn posts. Go from a short idea to GPT Image artwork, lettering and finished posters, or replace approved text or pictures and verify the result against the exact starting design.

![The Tidefold sample changes one headline and keeps the logo, illustration and caption](docs/brandlatch-proof.png)

## Why use it?

A creator who updates a weekly poster can reuse the same approved file and ask for one specific change. A team can deliver only a corrected slide 02 without relying on someone remembering which settings were used last time. A review page shows the original, result and a map of changed pixels. The replay check independently renders the request again and rejects an unexpected pixel even inside a selected box.

| Common need | What BrandLatch provides |
| --- | --- |
| Design a new poster | Plan the subject crop across formats, generate the visual with the assistant, add exact copy locally and replay the result from saved artwork |
| Place type on a full image | Test six positions, keep text away from reserved subject areas and lock the reviewed layout before future revisions |
| Set up once | Logo or wordmark, fonts, palette, fixed artwork, protected regions and editable fields in a reviewed local snapshot |
| Keep the first GPT poster | Automatically save a protected original, check its ID and start the next edit from the chosen version |
| Match type on a flat PNG or JPEG | Reproduce the old line with a matching font, reuse original letter pixels or isolate a visually matched proposal |
| Change a single detail | Test changes against an ink mask, precise polygon or black and white selection, including protected space inside the box |
| Revise a series | Ordered UTF-8 CSV, optional layout selection, explicit starting version and stable slide number for a correction |
| Stop silent drift | Missing glyphs, unavailable typefaces, text overflow, edits outside the agreed scope and changed assets stop the job |
| Share safely | Separate final PNGs, change maps, local comparison pages and replay receipts |

## Try the sample

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r skills/brandlatch/requirements.txt
python skills/brandlatch/scripts/brandlatch.py doctor
python skills/brandlatch/scripts/brandlatch.py demo --out scratch-demo
```

Open `scratch-demo/headline/index.html` to see the four formats. The fictional example also creates a carousel and a revision. Use a fresh output folder for every run. Run time needs only Python 3.11+, Pillow and fontTools. Local rendering from supplied images needs no server, account or API key. [Original artwork generation](skills/brandlatch/references/gpt-image.md) uses the host’s online GPT Image tool and may use its allowance. Keep private brand assets local unless specifically authorized.

## Install as an Agent Skill

Copy the whole [brandlatch folder](skills/brandlatch) to a new directory called `brandlatch` in your client's skills location. See [installation and example prompts](skills/brandlatch/README.md), the [Agent Skills format](https://agentskills.io/specification) and [Codex skill locations](https://developers.openai.com/codex/skills/). Keep your own projects outside the installed folder.

> Use $brandlatch to design a full-bleed poster for a new drink. Generate a dramatic citrus photograph with GPT Image. Keep the whole glass visible and place my exact headline where it reads clearly.

> Use $brandlatch to make a complete poster for a woodland walk. Generate a pine forest illustration with GPT Image. Use the exact title “Into the hills.” and show me portrait and square versions.

> Use $brandlatch to update only the headline on my approved Instagram post. Preserve the logo, type, photograph and footer. Show the comparison and verify the actual PNG.

## Bring a real brand

Read [the one-time brief and layout guide](skills/brandlatch/references/brand-guide.md). Define custom pixel dimensions and fixed artwork. For a completed poster, [protect the original and change one detail](skills/brandlatch/references/revisions.md). For a whole replaceable rectangle use the [offline area picker](skills/brandlatch/assets/area-picker.html). The assistant selects the field and checks the actual design. Exact letter reuse depends on the available shapes and fonts. New GPT lettering needs visual review. Hidden layers cannot be recovered from a flat image.

## Verify locally

```sh
python -B -m unittest discover -s skills/brandlatch/tests -v
python -B tools/test_picker.py
python -B tools/package.py --out dist --smoke-test
```

The optional browser test uses a disposable local Chrome or Chromium profile and a fictional poster. The package test extracts its allowlisted ZIP and runs the CLI outside the repository. The CI configuration targets Linux and macOS.

The pixel guarantee applies to the decoded local PNG and approved input in a matching renderer. Review subject placement, spelling, contrast and rights. The tool does not publish posts, make network calls while rendering or determine platform compliance. [Details and privacy](skills/brandlatch/references/limits.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md)

MIT for the project. Built-in fonts use SIL OFL 1.1. See [license](LICENSE) and [attribution](skills/brandlatch/NOTICE.md).
