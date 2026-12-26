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

## A first run with fictional artwork

```sh
python "$APP" demo --out Tidefold
```

Open `Tidefold/headline/index.html` to compare four formats. `Tidefold/carousel/index.html` shows a three-slide set. `Tidefold/next-post/index.html` shows a caption revision that preserves the new headline. The demo runs a real review, snapshot, render and replay entirely on sample data.

## Try a complete new poster locally

To test the [automatic master and type match](revisions.md) on a flattened version of the sample above, run these commands from the directory containing `Tidefold`. Set `RECEIPT` to the first command's full `receipt` value before verifying.

```sh
python "$APP" revise --source Tidefold/lock/baseline/portrait.png --origin supplied --only headline --request "$SKILL/assets/examples/flat-edit.json" --out FlatUpdate
python "$APP" verify-revision --source Tidefold/lock/baseline/portrait.png --origin supplied --only headline --request "$SKILL/assets/examples/flat-edit.json" --result FlatUpdate --receipt "$RECEIPT"
```

Open `FlatUpdate/index.html`. Compare its output with the editable example. The protected version uses only the flattened input and the words, with no font name or size in the request.

### New artwork

The bundled woodland illustration lets you try the whole assembly step without a generation service. The output folder must be new.

```sh
python "$APP" art-plan --style gallery --source "$SKILL/assets/examples/pines.png"
python "$APP" poster --brief "$SKILL/assets/examples/poster.json" --origin supplied --out Poster
python "$APP" verify-poster --brief "$SKILL/assets/examples/poster.json" --origin supplied --result Poster
```

Open `Poster/index.html` and inspect all four finished PNGs. The template remains a draft. For original generated artwork use [the GPT Image workflow](gpt-image.md). Generation uses the assistant's online tool. The scripts and offline sample need no key or remote service. Check `--version` for the skill release. The renderer version from `doctor` stays the same while existing lock behavior is compatible.

## Try type directly on the artwork

```sh
python "$APP" art-plan --style full-bleed --source "$SKILL/assets/examples/pines.png"
python "$APP" poster --brief "$SKILL/assets/examples/full-bleed.json" --origin supplied --out Woodland
python "$APP" verify-poster --brief "$SKILL/assets/examples/full-bleed.json" --origin supplied --result Woodland
```

Open `Woodland/index.html` and check the protected illustration, final type size and contrast estimate. Change wording in a fresh draft until it works at phone size. See [continuous artwork](brand-guide.md#continuous-artwork) for the available rules. For earlier 1.1.0 and 1.2.0 posters, supply the original saved receipt ID using `--expect`. Replaying an older poster never adds a new master to it.

## First brand review

See [the brand guide](brand-guide.md) before preparing a real brief. This example makes only the headline and note editable. Every output folder must be new.

```sh
python "$APP" init --brand-kit "$SKILL/assets/examples/brief.json" --out Vale
python "$APP" preview --kit Vale --out Review
```

Open `Review/index.html`. Compare the original and outlined boxes for each size. After approval, run the next two commands and keep the template ID from the lock result in your project notes.

```sh
python "$APP" lock --kit Vale --approve Review --out Approved
python "$APP" check --lock Approved
```

## Make and verify a post

This fictional example uses a short literal on the command line. Put real copy in a local JSON object such as `{"headline":"Into the mist."}` and use `--changes changes.json` to avoid shell history and quoting errors. Images in JSON and CSV resolve beside the request file. For `--set`, image paths resolve from the working folder.

```sh
python "$APP" render --lock Approved --layout portrait --only headline --set 'headline=Into the mist.' --out Post
python "$APP" verify --lock Approved --layout portrait --only headline --set 'headline=Into the mist.' --result Post
```

`Post/images/` contains the finished PNG. `Post/index.html` shows the starting image, result and pixel map. `Post/receipt.json` holds the counts, approved file identities and a receipt ID. The independent replay reads the real PNG and recomputes what the user asked for. It also compares the report, maps and receipt. Use the same inputs and settings in both commands.

## Continue from a previous version

```sh
python "$APP" render --lock Approved --from Post --only note --set 'note=Bring a friend' --out Revision
python "$APP" verify --lock Approved --from Post --only note --set 'note=Bring a friend' --result Revision
```

Supply `--expect` with the previously recorded full template ID, and `--expect-from` with the trusted receipt ID of the selected starting post when available. These are 64-character strings. Add both to render and verify. Do not copy the ID from an untrusted replacement to resolve an ID mismatch.

## Carousel or batch

Each CSV row starts from the chosen original or prior post. Blank cells keep the starting value. The literal `0` is text. A row cannot be entirely blank after its ID. IDs start with a lowercase letter and can contain lowercase letters, digits, hyphens and underscores, up to 40 characters. Quote cells that contain commas or line breaks. Duplicate headers, duplicate IDs, unknown columns and partial records stop the batch.

```csv
id,headline,note
cover,Into the mist.,Meet at dawn
route,By the river.,Follow the water
finish,Walk together.,Bring a friend
```

Save as `slides.csv` beside the working files.

```sh
python "$APP" render --lock Approved --layout portrait --only headline --only note --batch slides.csv --out Slides
python "$APP" verify --lock Approved --layout portrait --only headline --only note --batch slides.csv --result Slides
```

`--only` is the exact union of requested fields, including all nonblank CSV fields. Repeat it for each authorized field. Repeat `--layout` for each desired format. Omit layout only when every available starting format is wanted. For a later edit to the second slide use `--from Slides --from-id route`. A single-card revision keeps its original order and ID, such as `02-route--portrait.png`, in a new result folder. A new batch takes its own order from its CSV.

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
