"""登録・再登録・解除と衝突時の保護。実際のユーザー設定には触れない。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install
from mm_util import sha

OTHER = b'# existing\r\n[mcp_servers.example]\r\ncommand = "example"'


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "ユーザー A"
        self.root, self.claude_file = self.home / "Cuelody", self.home / ".claude.json"
        self.config = self.home / ".codex/config.toml"
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(OTHER)
        self.claude_file.write_text('{"mcpServers": {"example": {"command": "x", "args": []}}}', "utf8")
        self.calls, run = [], subprocess.run

        def fake(command, **options):
            """Stand in for the claude command and keep the real compiler."""
            if command[0] != "claude.exe":
                return run(command, **options)
            self.calls.append(command[1:3])
            data = json.loads(self.claude_file.read_text("utf8"))
            if command[2] == "add":
                self.assertNotIn("cuelody", data["mcpServers"])
                data["mcpServers"]["cuelody"] = dict(type="stdio", command=command[9], args=command[10:], env={})
            else:
                del data["mcpServers"]["cuelody"]
            self.claude_file.write_text(json.dumps(data), "utf8")
        for mock in (patch.multiple(install, ROOT=self.root, HOME=self.home, CODEX=self.home / ".codex",
                                    CLAUDE=self.home / ".claude", CLAUDE_CONFIG=self.claude_file),
                     patch.object(install.subprocess, "run", fake), patch.object(install, "say"),
                     patch.object(install.shutil, "which", side_effect=lambda name: name + ".exe")):
            mock.start()
            self.addCleanup(mock.stop)

    def skills(self, agent):
        base = self.home / {"claude": ".claude/skills", "codex": ".agents/skills"}[agent]
        return [base / name / "SKILL.md" for name in install.SKILLS]

    def servers(self):
        found = {"claude": json.loads(self.claude_file.read_text("utf8"))["mcpServers"],
                 "codex": tomllib.loads(self.config.read_text("utf8"))["mcp_servers"]}
        self.assertTrue(all("example" in v for v in found.values()))
        return {k for k, v in found.items() if "cuelody" in v}

    def test_every_choice_registers_and_restores(self):
        before = self.config.read_bytes(), self.claude_file.read_text("utf8")
        for chosen in ([], ["claude"], ["codex"], ["claude", "codex"], None):
            with self.subTest(agents=chosen):
                expected = {"claude", "codex"} if chosen is None else set(chosen)
                install.setup(chosen)
                self.assertEqual(self.servers(), expected)
                for agent in install.AGENTS:
                    self.assertTrue(all(p.is_file() == (agent in expected) for p in self.skills(agent)))
                self.assertTrue((self.root / "app/cuelody.py").is_file())
                self.assertTrue((self.home / ".local/bin/cuelody.exe").is_file())
                saved, calls = self.config.read_bytes(), len(self.calls)
                install.setup(chosen)
                self.assertEqual((self.config.read_bytes(), len(self.calls)), (saved, calls))
                install.unregister()
                self.assertEqual(self.config.read_bytes(), before[0])
                self.assertEqual(json.loads(self.claude_file.read_text("utf8")), json.loads(before[1]))
                self.assertFalse(any(p.parent.exists() for a in install.AGENTS for p in self.skills(a)))
                self.assertFalse((self.home / ".local/bin/cuelody.exe").exists())
                self.assertTrue((self.root / "settings.json").is_file())

    def test_remove_one_agent_and_keep_the_other(self):
        install.setup()
        install.unregister(["codex"])
        self.assertEqual(self.servers(), {"claude"})
        install.setup(["claude"])
        self.assertEqual(self.servers(), {"claude"})
        self.assertTrue((self.home / ".local/bin/cuelody.exe").is_file())

    def test_update_replaces_only_untouched_files(self):
        install.setup()
        mine, edited = self.skills("claude")
        edited.write_bytes(b"my version")
        source = self.root / "app/skills/cuelody-compose/SKILL.md"
        with patch.object(install, "SRC", self.root / "app"), patch.object(install, "install_app"):
            source.write_bytes(source.read_bytes() + b"\nnew\n")
            install.setup()
        self.assertEqual(sha(mine), sha(source))
        self.assertEqual(edited.read_bytes(), b"my version")
        install.unregister()
        self.assertEqual(edited.read_bytes(), b"my version")
        self.assertFalse(mine.exists())

    @patch.dict("os.environ", CUELODY_LANG="ja")
    def test_foreign_registrations_are_kept(self):
        foreign = self.skills("codex")[0]
        foreign.parent.mkdir(parents=True)
        foreign.write_bytes(b"someone else")
        install.setup(["codex"])
        self.assertEqual(foreign.read_bytes(), b"someone else")
        install.unregister()
        self.assertEqual(foreign.read_bytes(), b"someone else")
        self.config.write_bytes(OTHER + b'\n[mcp_servers.cuelody]\ncommand="mine"\n')
        before = self.config.read_bytes()
        with self.assertRaisesRegex(SystemExit, "別の登録"):
            install.setup(["codex"])
        self.assertEqual(self.config.read_bytes(), before)
        data = {"mcpServers": {"cuelody": {"command": "mine", "args": []}}}
        self.claude_file.write_text(json.dumps(data), "utf8")
        with self.assertRaisesRegex(SystemExit, "別の登録"):
            install.setup(["claude"])
        self.assertEqual(json.loads(self.claude_file.read_text("utf8")), data)
        exe = self.home / ".local/bin/cuelody.exe"
        exe.write_bytes(b"other program")
        with self.assertRaisesRegex(SystemExit, "別のコマンド"):
            install.setup([])
        self.assertEqual(exe.read_bytes(), b"other program")

    def test_edits_next_to_our_block_survive(self):
        install.setup(["codex"])
        self.config.write_bytes(self.config.read_bytes() + b"\n[custom]\nflag=true\n")
        install.unregister()
        self.assertTrue(tomllib.loads(self.config.read_text("utf8"))["custom"]["flag"])
        self.assertEqual(self.servers(), set())

    def test_installed_copy_runs_alone(self):
        install.setup([])
        app = self.root / "app"
        self.assertFalse(list(app.glob("test_*")))
        code = "import sys;sys.path.insert(0,sys.argv[1]);import composition_contract as c;print(c.openapi()['info']['title'])"
        out = subprocess.check_output([sys.executable, "-B", "-I", "-X", "utf8", "-c", code, str(app)], cwd=self.home,
                                      env=dict(os.environ, LOCALAPPDATA=str(self.home)))
        self.assertIn("Cuelody", out.decode("utf8"))


if __name__ == "__main__":
    unittest.main()
