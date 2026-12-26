# BrandLatch local MCP server

Use a trusted desktop MCP client to run a prepared product series in **one local folder**. Start with the [Agent Skill](../skills/brandlatch/README.md) for creative direction, image generation through the host and preparing the files. This server uses the same renderer. It never calls an image service, uploads a picture or approves a style.

## Start locally

Use Python 3.11+ with the dependencies in `../skills/brandlatch/requirements.txt`. Keep the archive structure. From the directory containing `mcp` and `skills`, use a separate working directory outside that tree. For a first trial copy just the fictional sample. These commands expect a fresh environment with the requirements already installed.

```sh
ROOT="$PWD"
PROJECT="$(mktemp -d)"
PROJECT="$(cd "$PROJECT" && pwd -P)"
cp -R "$ROOT/skills/brandlatch/assets/product-sample/." "$PROJECT/"
python -I -B "$ROOT/mcp/server.py" --project "$PROJECT"
```

The last command waits for a client on standard input. End the manual check with Ctrl-D. For a desktop client, use the absolute path to your environment's Python executable as `command` and provide an argument list of `-I`, `-B`, the absolute path to `mcp/server.py`, `--project` and the real path of the project. Use only a trusted directory without links. Do not select your home, a shared drive or the program directory. The server does not configure your client.

| Tool | Arguments | Effect |
| --- | --- | --- |
| `check_product_series` | `style` | Read the approved style and current product list, report counts and a plan |
| `verify_product_series` | `style`, `plan`, `run`, `receipt` | Compare the existing export with an independent replay |
| `preview_product_style` | `run` | With `--allow-outputs`, create `preview-<run>` for one real product |
| `render_product_series` | `style`, `plan`, `run` | With `--allow-outputs`, create `series-<run>` with the full set |

## A first run

1. Use `--allow-outputs` only if creation of new folders is authorized. A run label starts with a lowercase letter and uses up to 24 lowercase letters, digits and hyphens. Use `preview_product_style` with `{"run":"draft"}` and open `preview-draft/index.html` locally. A fresh sample has no approved style yet.
2. Confirm the actual poster with its owner. Only after approval, assign `PREVIEW_ID` to the trusted preview value. Use the following command with the same environment, from the previous shell or with the same variables. Record its `style` ID outside the reviewed tree.

```sh
python -B "$ROOT/skills/brandlatch/scripts/brandlatch.py" style-lock --style "$PROJECT/style.json" --products "$PROJECT/products.json" --approve "$PROJECT/preview-draft" --expect "$PREVIEW_ID" --out "$PROJECT/approved"
```

3. Run `check_product_series` with the saved style ID. Confirm order, crop and duplicate counts. Render only on request, using the returned plan and a fresh `run` label. Review `series-<run>/index.html` and every PNG.
4. Save the returned receipt and replay via `verify_product_series` with the same IDs. You can restart without `--allow-outputs` to verify. Changes to any file require investigation. [Correct one permitted field](../skills/brandlatch/references/campaigns.md#one-corrected-headline-name-or-price) through the skill.

## Safety and compatibility

The server accepts local stdio MCP using protocol versions `2025-11-25` and `2025-06-18`. Use newline-delimited JSON-RPC, up to 65,536 bytes per message. No HTTP listener, account, OAuth or telemetry. No tool accepts arbitrary paths, images, copy or commands. Responses contain status, counts, IDs and relative review locations. A connected host can see those results. Keep client logs and the project private. Anyone able to write the project or change the trusted IDs can change its inputs. Use a separate trusted process per project. The server does not provide OS sandboxing.

A fresh output cannot overwrite an existing run. On `STYLE_ID` recover the saved approval. On `PLAN_CHANGED` recheck the new inputs. On `EXISTS` reuse the known receipt for verification or choose a new label. If client setup changes are needed, review and approve them separately. Stop the client process to disconnect. No network deployment or plugin submission is included.

## Developer checks

From the root run `python -B -m unittest discover -s mcp -v`. The optional `client-test.mjs` integration uses the official TypeScript SDK as a development-only dependency. Copy that test to a disposable Node workspace with `@modelcontextprotocol/sdk@1.32.2` installed. Run `node client-test.mjs /absolute/path/to/root /absolute/path/to/python`. The test creates a separate fictional directory and exercises three client sessions. Do not provide a real client project. The SDK is unnecessary for normal operation.

[Security](../SECURITY.md) · [MIT license](../LICENSE) · [Font and artwork notices](../skills/brandlatch/NOTICE.md)
