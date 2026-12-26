# Setup and everyday commands

Use Python 3.11 or later with Pillow and fontTools. The scripts run offline once these are present. The optional area picker runs locally in a modern desktop browser.

The examples use a shell on macOS or Linux. Start in a new working folder outside the skill. Replace the example path with the folder containing `SKILL.md`. Use a known project interpreter if available. A lock records its renderer, so keep using the same environment for that design.

```sh
SKILL="/path/to/brandlatch"
APP="$SKILL/scripts/brandlatch.py"
python "$APP" doctor
```

If either package is missing, create a new environment in your working folder. This optional installation downloads the two packages from your package registry. Do it only when authorized. It leaves system Python alone.

```sh
python3 -m venv .brandlatch-venv
. .brandlatch-venv/bin/activate
python -m pip install -r "$SKILL/requirements.txt"
python "$APP" doctor
```

On Windows, use the environment's `Scripts\python.exe` and quote every path. All actions below use the same Python entry point. The scripts never install dependencies themselves.

## First use

```sh
python "$APP" demo --out Choose
```

Open `Choose/index.html`. Choose a visual reference or describe your own direction. Copy or save the resulting plain-language brief. No information is sent. You can also ask the assistant directly. For original art see [GPT Image](gpt-image.md). The client never has to write code.

For the complete six-product run, start with [one draft](campaigns.md#try-the-fictional-collection). The sample contains six distinct studio images, a fixed wordmark and two type styles. After inspecting the first product and saving a separate approval, check and render the full set. Try [one correction](campaigns.md#one-corrected-headline-name-or-price). A flattened poster without an approved campaign uses [protected revisions](revisions.md).

## Other editable templates

Use the [brand guide](brand-guide.md) to prepare a brief with your photograph, permitted fields and exact copy. This example assumes a portrait template with editable headline and note. Start from your own approved assets. Use an unused folder for each output.

```sh
python "$APP" init --brand-kit brief.json --out Draft
python "$APP" preview --kit Draft --out Review
```

Inspect every size in `Review/index.html`. After approval, save a snapshot. Assign `TEMPLATE` to the returned template ID before checking.

```sh
python "$APP" lock --kit Draft --approve Review --out Approved
python "$APP" check --lock Approved --expect "$TEMPLATE"
```

For full posters with a separate artwork source, use the [poster route](gpt-image.md). Supply the trusted receipt with `verify-poster --expect` when replaying an older 1.1–1.3 poster. Do not rewrite a previous lock or add a missing master to an old result.

## Make and verify a post

This fictional example uses a short literal on the command line. Put real copy in a local JSON object such as `{"headline":"Lemon Cream"}` and use `--changes changes.json` to avoid shell history and quoting errors. Images in JSON and CSV resolve beside the request file. For `--set`, image paths resolve from the working folder.

```sh
python "$APP" render --lock Approved --expect "$TEMPLATE" --layout portrait --only headline --set 'headline=Lemon Cream' --out Post
python "$APP" verify --lock Approved --expect "$TEMPLATE" --layout portrait --only headline --set 'headline=Lemon Cream' --result Post
```

`Post/images/` contains the finished PNG. `Post/index.html` shows the starting image, result and pixel map. `Post/receipt.json` holds the counts, approved file identities and a receipt ID. The independent replay reads the real PNG and recomputes what the user asked for. It also compares the report, maps and receipt. Use the same inputs and settings in both commands.

## Continue from a previous version

Set `POST_ID` to the trusted `receipt` from the previous result.

```sh
python "$APP" render --lock Approved --expect "$TEMPLATE" --from Post --expect-from "$POST_ID" --only note --set 'note=Just out of the oven' --out Revision
python "$APP" verify --lock Approved --expect "$TEMPLATE" --from Post --expect-from "$POST_ID" --only note --set 'note=Just out of the oven' --result Revision
```

Supply `--expect` with the previously recorded full template ID, and `--expect-from` with the trusted receipt ID of the selected starting post when available. These are 64-character strings. Add both to render and verify. Do not copy the ID from an untrusted replacement to resolve an ID mismatch.

## Carousel or batch

Each CSV row starts from the chosen original or prior post. Blank cells keep the starting value. The literal `0` is text. A row cannot be entirely blank after its ID. IDs start with a lowercase letter and can contain lowercase letters, digits, hyphens and underscores, up to 40 characters. Quote cells that contain commas or line breaks. Duplicate headers, duplicate IDs, unknown columns and partial records stop the batch.

```csv
id,headline,note
cover,Lemon Cream,Freshly baked
vanilla,Vanilla Bean,Soft and golden
chocolate,Dark Chocolate,Just out of the oven
```

Save as `slides.csv` beside the working files.

```sh
python "$APP" render --lock Approved --expect "$TEMPLATE" --layout portrait --only headline --only note --batch slides.csv --out Slides
python "$APP" verify --lock Approved --expect "$TEMPLATE" --layout portrait --only headline --only note --batch slides.csv --result Slides
```

`--only` is the exact union of requested fields, including all nonblank CSV fields. Repeat it for each authorized field. Repeat `--layout` for each desired format. Omit layout only when every available starting format is wanted. For a later edit to the second slide use `--from Slides --from-id vanilla`. A single-card revision keeps its original order and ID, such as `02-vanilla--portrait.png`, in a new result folder. A new batch takes its own order from its CSV.

## When a job stops

| Message | Action |
| --- | --- |
| RUNTIME or PYTHON | Choose the prepared interpreter and run doctor again. |
| OVERFLOW, TEXT or GLYPH | Shorten or correct the supplied copy. Review a new template for a different font or size. |
| LOCKED_FIELD, SCOPE or OVERLAP | Recheck the user's requested area and allowed fields. Keep the lock unchanged. |
| LOCK_CHANGED, PREVIEW_CHANGED or WRONG_LOCK | Restore the exact approved assets and renderer, or explicitly review a separate version. |
| WRONG_SOURCE | Use the same original poster or save new area settings. |
| RESOLUTION or ALPHA | Choose a large enough opaque image. Do not silently crop out a subject or flatten on an arbitrary background. |
| EXISTS, INCOMPLETE or IO | Keep existing files, check space and permissions and choose an unused output folder. A folder containing `.pending` is incomplete. |
| OUTSIDE_CHANGE, INSIDE_CHANGE or an altered record | Withhold the result. Replay with the selected trusted lock, previous post and original inputs. Preserve failing evidence privately. |

A command returns JSON and exit status zero on success. Expected failures return a short error and status 2. Use `python "$APP" <command> --help` for flags.
