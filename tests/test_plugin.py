"""Exercise the portable plugin outside its source tree."""
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Plugin(unittest.TestCase):
    def test_catalogs(self):
        for client, catalog in (("codex", ".agents/plugins"), ("claude", ".claude-plugin")):
            data = json.loads((ROOT / catalog / "marketplace.json").read_text())
            entry, = data["plugins"]
            source = entry["source"]
            folder = ROOT / (source["path"] if client == "codex" else source)
            manifest = json.loads((folder / f".{client}-plugin/plugin.json").read_text())
            self.assertEqual(f'{manifest["name"]}@{data["name"]}', "backonthread@backonthread-plugins")
            self.assertEqual(entry["name"], manifest["name"])
            self.assertTrue((folder / manifest.get("skills", "skills") / "backonthread/SKILL.md").is_file())

    def test_setup_links(self):
        skill = ROOT / "plugins/backonthread/skills/backonthread"
        for page in [ROOT / "README.md", ROOT / "INSTALL.md", *skill.rglob("*.md")]:
            for url in re.findall(r"\]\(([^)]+)\)", page.read_text()):
                if url.startswith("https://"):
                    continue
                target = (page.parent / url.split("#")[0]).resolve()
                self.assertTrue(target.is_file(), url)
                if skill in page.parents:
                    self.assertIn(skill, target.parents)
        expected = {"scripts/backonthread.py"} | {"scripts/runtime/" + name + ".py"
            for name in ("__init__", "store", "settings", "hooks", "ipc", "activity", "web", "monitor", "service")}
        self.assertEqual(expected, {str(p.relative_to(skill)) for p in skill.rglob("*.py")})

    def test_preserve_legacy_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".tasktrail").mkdir()
            old = root / ".tasktrail/state.json"
            old.write_text("original")
            helper = ROOT / "plugins/backonthread/skills/backonthread/scripts/backonthread.py"
            result = subprocess.run([sys.executable, "-I", str(helper), "--root", tmp,
                "--session", "demo", "init", "Goal", "Done", "Next"], capture_output=True)
            self.assertIn(b"Tasktrail state detected", result.stderr)
            self.assertEqual(old.read_text(), "original")
            self.assertFalse((root / ".backonthread").exists())

    def test_cross_client(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "field guide"
            root.mkdir()
            for client in ("codex", "claude"):
                shutil.copytree(ROOT / "plugins/backonthread", Path(temp) / client)
            def run(client, *args):
                script = Path(temp) / client / "skills/backonthread/scripts/backonthread.py"
                return subprocess.check_output([sys.executable, "-I", str(script),
                    "--root", str(root), "--session", client, "--stack", "main", *args],
                    cwd=temp, text=True)
            for client in ("codex", "claude"):
                help_text = run(client, "view", "HELP", "--format", "markdown")
                self.assertIn("Set up BackOnThread", help_text)
                self.assertNotIn("backonthread view", help_text)
            self.assertEqual([], list(root.iterdir()))
            (root / "AGENTS.md").write_text("Existing rules")
            (root / "ROADMAP.md").write_text("- [-] Draft route\n- [ ] Review\n")
            (root / "stacks").mkdir()
            (root / "stacks/main.md").write_text("# main · Guide\n- [-] Outline walk\n")
            run("codex", "init", "Field guide", "Walk verified", "Outline walk")
            run("codex", "checkpoint", "Route selected", "Walk the route", "-r", "1")
            state = root / ".backonthread/state.json"
            original = state.read_bytes()
            self.assertEqual(json.loads(run("claude", "resume"))["access"], "other")
            self.assertIn("Draft route", run("claude", "view", "ROADMAP"))
            self.assertIn("Walk the route", run("claude", "view", "STATUS", "--format", "markdown"))
            self.assertEqual(state.read_bytes(), original)
            run("claude", "handoff", "--confirm", "-r", "2")
            self.assertEqual(json.loads(run("codex", "resume"))["access"], "other")
            self.assertEqual((root / "AGENTS.md").read_text(), "Existing rules")
