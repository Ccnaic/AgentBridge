import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentbridge import delegate
from agentbridge.core import parse


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "config file.toml"
        self.config.write_text(Path("examples/demo.toml").read_text(), encoding="utf8")
        env = patch.dict(
            os.environ,
            {"AGENTBRIDGE_CONFIG": str(self.config), "AGENTBRIDGE_LOG_DIR": ""},
        )
        env.start()
        self.addCleanup(env.stop)

    def command(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "agentbridge", *args],
            input="\ufeff中文 & | $()\r\n".encode(),
            check=False,
            capture_output=True,
        )

    def test_stdin(self):
        p = self.command("demo")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["text"], "中文 & | $()")
        self.assertNotIn("log", json.loads(p.stdout))

    def test_bad_model(self):
        self.assertIn("error", delegate("demo", "test", "bad&name"))
        self.assertIn("error", delegate("unknown", "test"))

    def test_timeout(self):
        self.config.write_text(
            '[workers.waiter]\nkind="text"\ncommand=["python","-c","import time;time.sleep(15)"]'
        )
        self.assertEqual(delegate("waiter", "test", timeout=1)["error"], "timeout")

    def test_partial(self):
        self.config.write_text(
            '[workers.oc]\nkind="text"\ncommand=["python","-c","print(123)"]\n[workers.wb]\ncommand=["nonexistent-command-087239"]'
        )
        p = self.command("both", "--log-dir", str(self.root))
        self.assertEqual(p.returncode, 1)
        records = {v["worker"]: v for v in map(json.loads, p.stdout.splitlines())}
        self.assertEqual(records["oc"]["text"], "123")
        self.assertIn("error", records["wb"])
        self.assertEqual(len(list(self.root.glob("*.json"))), 2)

    def test_formats(self):
        meta = {}
        raw = 'notice\r\n{"type":"text","sessionID":"s","part":{"text":"ok"}}\r\n'
        self.assertEqual(parse(raw, "opencode", meta), "ok")
        self.assertEqual(meta["session_id"], "s")
        self.assertEqual(parse('[{"result":"ok"}]', "codebuddy", {}), "ok")
        self.assertEqual(parse('{"text":"ok"}', "json", {}), "ok")
        with self.assertRaises(RuntimeError):
            parse('{"is_error":true}', "codebuddy", {})

    @patch(
        "agentbridge.core.invoke", return_value='{"type":"text","part":{"text":"yes"}}'
    )
    @patch("agentbridge.core.shutil.which", return_value=sys.executable)
    def test_oc(self, which, invoke):
        self.assertEqual(delegate("oc", "private")["text"], "yes")
        args, env, _, _ = invoke.call_args.args
        self.assertNotIn("--archived", args)
        self.assertNotIn("private", str(args))
        self.assertIn("deny", env["OPENCODE_CONFIG_CONTENT"])
