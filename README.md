# BrandLatch

**Product poster and social media carousel design with GPT Image, supplied photos and reusable brand rules.** Choose your own visual direction, review one real product and reuse the same logo, typography and placement across the set.

[Download the skill](https://github.com/monu-singh786/brandlatch/releases/download/v1.4.0/brandlatch-1.4.0.zip) · [Download the MCP bundle](https://github.com/monu-singh786/brandlatch/releases/download/v1.4.0/brandlatch-local-mcp-1.4.0.zip) · [Installation and checksums](https://github.com/monu-singh786/brandlatch/releases/tag/v1.4.0) · [Report a problem](https://github.com/monu-singh786/brandlatch/issues)

![Six distinct ice cream sandwich posters with consistent typography and positioning](docs/brandlatch-proof.png)

*Fictional campaign. GPT Image created the six product visuals and wordmark. BrandLatch applied one approved type layout and verified the six exports locally.*

## Install in Codex

If you have no existing BrandLatch installation, ask Codex to run its built-in skill installer.

> Use $skill-installer to install https://github.com/monu-singh786/brandlatch/tree/v1.4.0/skills/brandlatch. Check for an existing copy first. Set up Python 3.11 or newer and the two pinned dependencies in a fresh virtual environment outside the skill. Run the BrandLatch doctor and show me the fictional product examples.

Start a fresh chat after installation and use `$brandlatch`. For a manual setup, follow the [skill guide](skills/brandlatch/README.md). The [desktop MCP bundle](mcp/README.md) already includes the skill. Choose one download.

## Start with your products

> Use $brandlatch to make a carousel from my six photos. Follow my reference, keep each product and its label intact, and show one poster first. Keep the logo and type fixed. Only the photo and product name may change.

Prefer a different direction? Describe the look or open the [visual selector](skills/brandlatch/assets/showroom/index.html) locally. It offers a cinematic drink, a sunny bakery, a coordinated collection, retail price cards and a custom option. The examples are starting points. A brand's own artwork and rules take priority.

| Need | Workflow |
| --- | --- |
| New campaign or recurring launch | [Preview one product, approve once and run the set](skills/brandlatch/references/campaigns.md) |
| Existing client photos | Place the supplied originals, protect product regions and review any crop or resize |
| A new scene, element or integrated poster | [Use the host's GPT Image tool](skills/brandlatch/references/gpt-image.md) and save the result |
| Correct a prepared card | [Replay the locked font and photo, changing only the requested words](skills/brandlatch/references/campaigns.md#one-corrected-headline-name-or-price) |
| Change one detail on a finished JPG or PNG | [Preserve the original, check lettering and compare the exact changed area](skills/brandlatch/references/revisions.md) |
| Own layout and brand kit | [Define or import an editable design](skills/brandlatch/references/brand-guide.md) |

## Two local entry points

- **[Agent Skill](skills/brandlatch/README.md)** for the conversation, creative direction, image generation through a capable host, layout, verification and corrections. Install only the `skills/brandlatch` folder. The optional server is unnecessary for the skill.
- **[Local MCP server](mcp/README.md)** for a trusted desktop client to preview, check, render and verify a prepared product project. It starts read-only. Local output tools require an explicit launch flag. The assistant handles creative work and user approval separately.

Run the sample in a fresh checkout using Python 3.11 or newer. Only the dependency installation needs a package registry. The included assets let you test the process without an account, API key or generation request.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r skills/brandlatch/requirements.txt
SKILL="$PWD/skills/brandlatch"
APP="$SKILL/scripts/brandlatch.py"
python -B "$APP" doctor
python -B "$APP" demo --out scratch-demo
```

Open `scratch-demo/index.html` in a browser. Follow the [six-product walkthrough](skills/brandlatch/references/campaigns.md) in a fresh work directory. The renderer writes numbered PNGs, individual masters, a contact sheet, local review pages and replay receipts. It stops on overflow, an unsafe crop, missing glyphs, changed inputs or edits outside the permitted area.

## Verify a change

```sh
python -B -m unittest discover -s skills/brandlatch/tests -v
python -B -m unittest discover -s mcp -v
python -B tools/test_picker.py
python -B tools/package.py --out dist --smoke-test
```

The optional picker test needs desktop Chrome or Chromium. Packaging tests extract the archives outside the source and exercise their actual entry points. The workflow under `.github/workflows` targets Linux and macOS.

The checks cover local decoded pixels, reviewed regions, file identities and declared rules. A person still verifies the visual style, labels, font rights, claims and real-world fit. A flat image cannot guarantee reconstruction of arbitrary lettering or hidden layers. New art through GPT Image is online and may use the host's allowance. The renderer and local server have no upload or posting function.

[Scope and privacy](skills/brandlatch/references/limits.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE) · [Artwork and font notices](skills/brandlatch/NOTICE.md)

BrandLatch is maintained by **Kusala AI Studio**. [Support](https://github.com/monu-singh786/brandlatch/issues) · [Privacy policy](PRIVACY.md) · [Terms of use](TERMS.md)
