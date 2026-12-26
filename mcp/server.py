"""BrandLatch local stdio tools for one selected product project.

Run with python -I -B. These tools do not approve designs, invoke models, open
network connections, accept file paths over MCP, or change existing outputs.
"""

from __future__ import annotations

import argparse
from argparse import Namespace
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
SKILL = Path(__file__).resolve().parents[1] / "skills/brandlatch"
sys.path.insert(0, str(SKILL / "scripts"))
from latch_core import VERSION, Fault, coverage, load_font, local, parse_json  # noqa: E402
from latch_campaign import campaign  # noqa: E402


PROTO = "2025-11-25"
MAX_LINE = 65536
TAG = {
    "type": "string",
    "pattern": "^[a-z][a-z0-9-]{0,23}$",
    "maxLength": 24,
    "description": "Short new local run label. Lowercase letters, digits and dashes.",
}
PIN = {"type": "string", "pattern": "^[0-9a-f]{64}$", "minLength": 64, "maxLength": 64}


def pin(what):
    return {**PIN, "description": what}


STYLE = pin("The 64-character style ID saved during separate local approval.")
PLAN = pin("The exact plan ID returned by check_product_series.")
RECEIPT = pin("The receipt from the successful render for this run.")


def tool(name, title, description, properties, write=False):
    return {
        "name": name,
        "title": title,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": not write,
            "destructiveHint": False,
            "idempotentHint": not write,
            "openWorldHint": False,
        },
    }


ALL = [
    tool(
        "preview_product_style",
        "Preview one product",
        "Create a new local preview of the first product using the selected project’s prepared style and originals. Show it to the user. This does not approve a style.",
        {"run": TAG},
        True,
    ),
    tool(
        "check_product_series",
        "Check a product set",
        "Preflight local photos, protected areas, contrast and typography against an already approved style. Return only the plan ID and counts.",
        {"style": STYLE},
    ),
    tool(
        "render_product_series",
        "Make the product series",
        "After the user requests the set, create new local posters from the checked plan. Never replace files. Inspect every poster before delivery.",
        {"style": STYLE, "plan": PLAN, "run": TAG},
        True,
    ),
    tool(
        "verify_product_series",
        "Verify a saved series",
        "Replay and compare every saved poster, protected original and report from a specified local run. No edits.",
        {"style": STYLE, "plan": PLAN, "run": TAG, "receipt": RECEIPT},
    ),
]

GUIDANCE = {
    "EXISTS": "Use the existing receipt for verification or choose a new run label.",
    "MISSING_FILE": "Check the prepared files and the separate local style approval.",
    "STYLE_ID": "Use the exact separately approved style ID.",
    "STYLE_CHANGED": "Recover the approved style. Do not make a new approval silently.",
    "PLAN_CHANGED": "The photo, order or copy changed. Check the batch again.",
    "COLLISION": "The selected artwork or lettering would cover a protected area.",
    "PROTECT": "Confirm a visible region around each product.",
    "OVERFLOW": "The copy cannot fit at the approved size. Review a shorter version.",
    "CROP": "Reframe the product or review a different fit.",
    "CONTRAST": "Review a different photo or lettering treatment for readability.",
    "RESOLUTION": "Supply a larger original.",
    "SCOPE": "Use only the approved variable text fields.",
}


class Invalid(Exception):
    pass


def check(ok):
    if not ok:
        raise Invalid


def result(data, failed=False):
    return {
        "content": [{"type": "text", "text": json.dumps(data, separators=(",", ":"), ensure_ascii=True)}],
        "structuredContent": data,
        "isError": failed,
    }


def fault(code):
    return result(
        {
            "ok": False,
            "code": code,
            "hint": GUIDANCE.get(code, "Review this project locally. No automatic correction was applied."),
        },
        True,
    )


def run_tool(root, meta, args):
    schema = meta["inputSchema"]["properties"]
    check(isinstance(args, dict) and args.keys() == schema.keys())
    for key, rule in schema.items():
        v = args[key]
        check(isinstance(v, str) and len(v) <= rule["maxLength"] and re.fullmatch(rule["pattern"], v))
    action = {
        "preview_product_style": "style-preview",
        "check_product_series": "campaign-check",
        "render_product_series": "campaign",
        "verify_product_series": "verify-campaign",
    }[meta["name"]]
    try:
        opts = Namespace(command=action, products=local(root, "products.json"))
        if action == "style-preview":
            opts.style = local(root, "style.json")
            opts.out = local(root, "preview-" + args["run"])
        else:
            opts.lock = local(root, "approved")
            opts.expect = args["style"]
            if action in ("campaign", "verify-campaign"):
                opts.plan = args["plan"]
                target = local(root, "series-" + args["run"])
                if action == "campaign":
                    opts.out = target
                else:
                    opts.receipt = args["receipt"]
                    opts.result = target
        r = campaign(opts)
        brief = {
            k: r[k]
            for k in (
                "status",
                "preview",
                "count",
                "plan",
                "receipt",
                "resized",
                "cropped",
                "repeated_photos",
                "over_product",
                "outside",
            )
            if k in r
        }
        if action != "campaign-check":
            output = ("preview-" if action == "style-preview" else "series-") + args["run"]
            brief["local_review"] = output + "/index.html"
        if action == "verify-campaign":
            brief["replay_matches"] = True
        return result({"ok": True, **brief})
    except Fault as exc:
        return fault(exc.code)
    except (OSError, ValueError, TypeError, MemoryError):
        return fault("LOCAL_INPUT")
    finally:
        # Do not keep supplied fonts alive between client calls.
        coverage.cache_clear()
        load_font.cache_clear()


def error(identifier, code, reason):
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": reason}}


def valid_id(value):
    return (type(value) is int and -(2**53) < value < 2**53) or (
        isinstance(value, str) and len(value) <= 128
    )


class Session:
    def __init__(self, root, write):
        self.root = root
        self.tools = {item["name"]: item for item in ALL if write or item["annotations"]["readOnlyHint"]}
        self.phase = "start"

    def receive(self, message):
        basic = (
            isinstance(message, dict)
            and message.get("jsonrpc") == "2.0"
            and isinstance(message.get("method"), str)
            and bool(message["method"])
            and not set(message).difference({"jsonrpc", "method", "params", "id"})
        )
        if not basic or ("id" in message and not valid_id(message["id"])):
            return error(None, -32600, "Invalid request")
        method = message["method"]
        ident = message.get("id")
        notification = "id" not in message
        try:
            params = message.get("params", {})
            check(isinstance(params, dict))
            if "_meta" in params:
                check(isinstance(params["_meta"], dict))
                params = {k: v for k, v in params.items() if k != "_meta"}
            if notification:
                if method == "notifications/initialized" and not params and self.phase == "starting":
                    self.phase = "ready"
                return None
            if method == "ping":
                check(not params)
                data = {}
            elif method == "initialize":
                check(
                    self.phase == "start"
                    and set(params) == {"protocolVersion", "capabilities", "clientInfo"}
                )
                info = params["clientInfo"]
                check(
                    isinstance(params["protocolVersion"], str)
                    and params["protocolVersion"]
                    and isinstance(params["capabilities"], dict)
                    and isinstance(info, dict)
                    and all(isinstance(info.get(k), str) and info[k] for k in ("name", "version"))
                )
                selected = (
                    params["protocolVersion"]
                    if params["protocolVersion"] in (PROTO, "2025-06-18")
                    else PROTO
                )
                data = {
                    "protocolVersion": selected,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "brandlatch", "version": VERSION},
                    "instructions": "One prepared project. Keep user approvals separate. Inspect the local review pages. No image generation or uploads occur on this server.",
                }
                self.phase = "starting"
            elif method not in ("tools/list", "tools/call"):
                return error(ident, -32601, "Method not found")
            elif self.phase != "ready":
                return error(ident, -32600, "Initialize this client before using tools")
            elif method == "tools/list":
                check(not params)
                data = {"tools": list(self.tools.values())}
            else:
                check(set(params) <= {"name", "arguments"} and isinstance(params.get("name"), str))
                entry = self.tools.get(params["name"])
                check(entry is not None)
                data = run_tool(self.root, entry, params.get("arguments", {}))
            return {"jsonrpc": "2.0", "id": ident, "result": data}
        except Invalid:
            return None if notification else error(ident, -32602, "Invalid tool or parameters")
        except Exception:
            return None if notification else error(ident, -32603, "Local operation stopped")


def serve(session, stream, writer):
    while True:
        line = stream.readline(MAX_LINE + 1)
        if not line:
            return
        if len(line) > MAX_LINE:
            while line and not line.endswith(b"\n"):
                line = stream.readline(MAX_LINE + 1)
            reply = error(None, -32600, "Request too large")
        else:
            try:
                reply = session.receive(parse_json(line))
            except (Fault, ValueError, RecursionError):
                reply = error(None, -32700, "Parse error")
        if reply is not None:
            writer.write(
                json.dumps(reply, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"
            )
            writer.flush()


def main():
    p = argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument(
        "--project", type=Path, required=True, help="One dedicated local folder, selected at startup."
    )
    p.add_argument("--allow-outputs", action="store_true", help="Enable new preview and product folders.")
    args = p.parse_args()
    supplied = args.project.absolute()
    root = supplied.resolve()
    if (
        not root.is_dir()
        or supplied != root
        or root == Path.home().resolve()
        or root == root.parent
        or root.is_relative_to(SKILL.parent.parent)
        or not (root / "products.json").is_file()
        or (root / "products.json").is_symlink()
    ):
        p.error("Choose a dedicated project folder with products.json outside the program folder.")
    try:
        serve(Session(root, args.allow_outputs), sys.stdin.buffer, sys.stdout.buffer)
    except (KeyboardInterrupt, BrokenPipeError):
        return


if __name__ == "__main__":
    main()
