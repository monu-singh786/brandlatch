# BrandLatch

One approved look for product posters and social media carousels. Give your assistant five or six product photos, a reference or a few words about your style. See a real first poster. Approve the rules once, then change just the product and the fields you chose.

[Choose a direction](assets/showroom/index.html) · [Six-product walkthrough](references/campaigns.md) · [Correct a poster](references/revisions.md) · [Privacy and limits](references/limits.md)

![Fictional product collection with the same wordmark and type across all six photos](assets/showroom/series.jpg)

## First conversation

> Use $brandlatch for an Instagram carousel. Keep my six product photos in order, follow my sample, and keep my logo and packaging intact. Show the first poster before making the other five. Only the product and its name can change.

> Use $brandlatch to propose a new croissant campaign. Generate original visuals with GPT Image. Show me a draft with warm lighting and expressive type. Wait for approval before locking it.

> Use $brandlatch to change only the first product name from “Salted Caramel” to “Sea Salt Caramel”. Show the comparison and verify the change.

Choose your own direction, start with a reference or ask for the fictional soda, bakery, collection and price-card examples. First-use preferences are optional. No installer changes global settings. The assistant translates the brief into rules for this project and checks the actual artwork. A saved style needs the user's approval. A saved original is a safety copy.

## Install and test

Use the entire `brandlatch` folder in your client's skills location. Check for an existing installation first. In Codex, a personal [Agent Skills directory](https://developers.openai.com/codex/skills/) can be `~/.agents/skills/brandlatch`. Keep one active copy. Open a new chat and request `$brandlatch`. The host must support local scripts. An existing client-managed installation may use another path.

Use Python 3.11 or newer with Pillow and fontTools. From this folder in a macOS or Linux shell, choose an unused working directory outside the skill. Installing the two dependencies requires access to a package registry.

```sh
SKILL="$PWD"
APP="$SKILL/scripts/brandlatch.py"
mkdir ../brandlatch-trial && cd ../brandlatch-trial
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r "$SKILL/requirements.txt"
python -B "$APP" doctor
python -B "$APP" demo --out Choose
```

Open `Choose/index.html` locally. Try the [complete product workflow](references/campaigns.md) or run `python -B -m unittest discover -s "$SKILL/tests" -v` in the prepared environment. Keep projects outside the installed folder. See [setup and troubleshooting](references/setup.md) and [custom layout rules](references/brand-guide.md).

## What stays fixed

- Actual logo file, approved fonts, type size and baselines, colors, field positions, fixed words, frame and backdrop. Product files and permitted values can change.
- [GPT Image](references/gpt-image.md) supplies new creative visuals through the host. The scripts place original assets and exact editable type locally. The optional local MCP server is a separate distribution. Neither the CLI nor that server calls an image API.
- For a correction to a prepared campaign, BrandLatch rebuilds the selected card with the approved type and original photo. For a flattened poster, exact type depends on the available font and letters. An approximate proposal needs review.

If the new copy is too long, review shorter wording or a revised style. If a label would be covered, choose another placement or photo. If the host cannot generate art, supply the missing original or pause. Never send a private reference online without permission. Keep proofs and brand files private. Review every image before sharing.

[MIT license](LICENSE) · [Artwork and font notices](NOTICE.md) · Skill version 1.4.0
