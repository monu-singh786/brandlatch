"""Wire-level negative and positive tests, no model or network."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
APP = BASE / "mcp/server.py"
SKILL = BASE / "skills/brandlatch"
INIT = {
    "protocolVersion": "2025-11-25",
    "capabilities": {},
    "clientInfo": {"name": "fixture", "version": "1"},
}
PIN = "1" * 64


def request(i, method, params=None):
    data = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if i is not None:
        data["id"] = i
    return data


def begin():
    return [request(0, "initialize", INIT), request(None, "notifications/initialized")]


def call(i, name, args):
    return request(i, "tools/call", {"name": name, "arguments": args})


def files(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file() and not p.is_symlink()
    }


class Local(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.project = self.root / "project"
        shutil.copytree(SKILL / "assets/product-sample", self.project)
        self.base = files(self.project)

    def exchange(self, messages, write=False):
        command = [sys.executable, "-I", "-B", str(APP), "--project", str(self.project)]
        if write:
            command += ["--allow-outputs"]
        stream = (
            b"\n".join(data if isinstance(data, bytes) else json.dumps(data).encode() for data in messages)
            + b"\n"
        )
        process = subprocess.run(command, input=stream, capture_output=True, cwd=self.root, timeout=100)
        self.assertEqual(process.returncode, 0, process.stderr[:80])
        self.assertEqual(process.stderr, b"")
        for forbidden in [
            str(self.root).encode(),
            b"Salted Caramel",
            b"secret field",
            b"Melt Parade",
            b"wordmark.png",
            b"data:image/",
        ]:
            self.assertNotIn(forbidden, process.stdout)
        return [json.loads(line) for line in process.stdout.splitlines()]

    def cli(self, *args):
        response = subprocess.run(
            [sys.executable, "-B", str(SKILL / "scripts/brandlatch.py"), *args],
            cwd=self.project,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(response.returncode, 0, response.stderr[:140])
        return json.loads(response.stdout)

    def test_discovery_annotations_and_readonly(self):
        results = self.exchange(
            [
                *begin(),
                request("ping", "ping"),
                request(2, "tools/list"),
                call(3, "preview_product_style", {"run": "a"}),
            ]
        )
        self.assertEqual(len(results), 4)
        self.assertEqual(results[0]["result"]["protocolVersion"], INIT["protocolVersion"])
        self.assertEqual(results[1]["result"], {})
        names = {t["name"] for t in results[2]["result"]["tools"] if t["annotations"]["readOnlyHint"]}
        self.assertEqual(names, {"check_product_series", "verify_product_series"})
        self.assertIn("error", results[3])
        self.assertEqual(files(self.project), self.base)
        tools = self.exchange([*begin(), request(1, "tools/list")], True)[1]["result"]["tools"]
        self.assertEqual(len(tools), 4)
        for tool in tools:
            hints = tool["annotations"]
            self.assertEqual(hints["readOnlyHint"], tool["name"] in names)
            self.assertFalse(hints["openWorldHint"] or hints["destructiveHint"])
            self.assertFalse(tool["inputSchema"]["additionalProperties"])

    def test_protocol_limits_and_resynchronization(self):
        answers = self.exchange(
            [
                request(1, "tools/list"),
                request(2, "server/discover"),
                b"{invalid",
                b"[]",
                b'{"id":1,"id":2}',
                b"x" * 100000,
                b'{"jsonrpc":"2.0","method":"ping","id":true}',
                request(3, "initialize", {**INIT, "protocolVersion": "future"}),
                request(4, "tools/list"),
                request(None, "notifications/initialized"),
                request(5, "initialize", INIT),
                request(None, "notifications/cancelled", {"requestId": 234}),
                request(6, "ping"),
            ]
        )
        self.assertEqual(
            [m["error"]["code"] for m in answers[:7]],
            [-32600, -32601, -32700, -32600, -32700, -32600, -32600],
        )
        self.assertEqual(answers[7]["result"]["protocolVersion"], "2025-11-25")
        self.assertIn("error", answers[8])
        self.assertIn("error", answers[9])
        self.assertEqual(answers[-1]["result"], {})
        self.assertEqual(files(self.project), self.base)

    def test_reject_untrusted_arguments_and_unknown_actions(self):
        bad = [
            {"path": "secret field"},
            {"run": "a", "image": "secret field"},
            {"run": "../escape"},
            {"run": "../" + "abc" * 900},
            {"run": "test\n"},
            {"run": True},
            {"run": "x" * 25},
            {"run": "a/b"},
            {"run": "."},
            {"run": "u", "prompt": "secret field"},
            {},
        ]
        messages = [call(i + 5, "preview_product_style", data) for i, data in enumerate(bad)]
        messages.extend(
            [
                call(50, "approve_style", {}),
                call(51, "publish", {}),
                call(52, "render_product_series", {"run": "a", "style": PIN}),
            ]
        )
        answers = self.exchange([*begin(), *messages], True)
        self.assertEqual(len(answers), 1 + len(messages))
        self.assertTrue(all(x["error"]["code"] == -32602 for x in answers[1:]))
        self.assertEqual(files(self.project), self.base)

    def test_prepared_project_cannot_escape_or_overwrite(self):
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (self.project / "preview-link").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Links unavailable")
        replies = self.exchange(
            [
                *begin(),
                call(1, "preview_product_style", {"run": "link"}),
                call(2, "preview_product_style", {"run": "fresh"}),
                call(3, "preview_product_style", {"run": "fresh"}),
            ],
            True,
        )
        self.assertEqual(replies[1]["result"]["structuredContent"]["code"], "PATH")
        self.assertEqual(replies[3]["result"]["structuredContent"]["code"], "EXISTS")
        self.assertFalse(list(outside.iterdir()))
        self.assertFalse((self.project / "approved").exists())

    def test_six_real_files_and_replay_after_restart(self):
        sample = self.exchange([*begin(), call(1, "preview_product_style", {"run": "one"})], True)[1][
            "result"
        ]["structuredContent"]
        self.assertTrue(sample["ok"])
        style = self.cli(
            "style-lock",
            "--style",
            "style.json",
            "--products",
            "products.json",
            "--approve",
            "preview-one",
            "--expect",
            sample["preview"],
            "--out",
            "approved",
        )["style"]
        plan = self.exchange([*begin(), call(1, "check_product_series", {"style": style})])[1]["result"][
            "structuredContent"
        ]
        self.assertEqual(plan["count"], 6)
        args = {"run": "new", "style": style, "plan": plan["plan"]}
        result = self.exchange([*begin(), call(1, "render_product_series", args)], True)[1]["result"][
            "structuredContent"
        ]
        self.assertEqual((result["count"], result["outside"], result["over_product"]), (6, 0, 0))
        self.assertEqual(len(list((self.project / "series-new/posters").glob("*.png"))), 6)
        args.update(receipt=result["receipt"])
        old = files(self.project)
        replay = self.exchange([*begin(), call(1, "verify_product_series", args)])[1]["result"]
        self.assertTrue(replay["structuredContent"]["replay_matches"])
        self.assertEqual(old, files(self.project))
        (self.project / "series-new/index.html").write_text("secret field")
        self.assertTrue(
            self.exchange([*begin(), call(2, "verify_product_series", args)])[1]["result"]["isError"]
        )

    def test_no_leaks_on_bad_project_data_or_client_notes(self):
        items = self.project / "products.json"
        data = json.loads(items.read_text())
        data["products"][0]["values"]["flavor"] = "secret field" * 12
        items.write_text(json.dumps(data))
        output = self.exchange([*begin(), call(1, "preview_product_style", {"run": "one"})], True)
        self.assertTrue(output[1]["result"]["isError"])
        self.assertFalse((self.project / "preview-one").exists())


if __name__ == "__main__":
    unittest.main()
