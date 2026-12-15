"""Distribution checks without network access or a Node requirement."""
import json
import re
import struct
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/backonthread"
SKILL = PLUGIN / "skills/backonthread"


class Flagship(unittest.TestCase):
    def test_privacy_and_support(self):
        interface = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())["interface"]
        for field, name in (("privacyPolicyURL", "PRIVACY.md"), ("supportURL", "SUPPORT.md")):
            self.assertEqual(interface[field], "https://github.com/emoty88/backonthread/blob/main/" + name)
            self.assertEqual((ROOT / name).read_bytes(), (SKILL / "references" / name).read_bytes())
            for page in (ROOT / "README.md", PLUGIN / "README.md", SKILL / "SKILL.md"):
                self.assertIn(name, page.read_text())
        for page in ("SECURITY.md", ".github/ISSUE_TEMPLATE/bug_report.md"):
            self.assertNotIn("security/advisories/new", (ROOT / page).read_text())

    def test_desktop_manifest(self):
        manifest = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())
        self.assertIs(manifest["requires_local_executor"], True)
        self.assertEqual(manifest["skills"], "./skills/")
        for field in ("logoDark", "composerIconDark"):
            self.assertEqual(manifest["interface"][field], "./assets/icon-dark.png")

    def test_theme_logos(self):
        for filename in ("icon.png", "icon-dark.png"):
            data = (PLUGIN / "assets" / filename).read_bytes()
            self.assertEqual(struct.unpack_from(">II", data, 16), (1024, 1024))
            self.assertEqual(data[25], 6)  # Truecolor with alpha
            self.assertLess(len(data), 2_000_000)
            for root in (ROOT, PLUGIN):
                ref = (PLUGIN / "assets" / filename).relative_to(root).as_posix()
                self.assertIn(f'"{ref}"', (root / "README.md").read_text())

    def test_directory_icon(self):
        icon = PLUGIN / "assets/icon.png"
        data = icon.read_bytes()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"))
        width, height = struct.unpack_from(">II", data, 16)
        self.assertEqual(width, height)
        self.assertTrue(512 <= width <= 2048)
        self.assertLess(len(data), 2_000_000)
        interface = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())["interface"]
        for field in ("composerIcon", "logo"):
            self.assertEqual(PLUGIN / interface[field], icon)

    def test_directory_readme(self):
        readme = (PLUGIN / "README.md").read_text()
        prose = re.sub(r"```.*?```", "", readme, flags=re.S)
        self.assertGreaterEqual(len(prose.split()), 40)

    def test_single_visible_skill(self):
        visible = []
        internal = []
        for path in ROOT.rglob("SKILL.md"):
            if path.relative_to(ROOT).parts[0] not in ("skills", "plugins"):
                continue
            front = path.read_text().split("---", 2)[1]
            group = internal if 'metadata:\n  internal: "true"' in front else visible
            group.append(path.parent)
        self.assertEqual(visible, [SKILL])
        self.assertIn(ROOT / "skills/collab-nav", internal)
        self.assertEqual(len(internal), 19)

    def test_bundled_install_guide(self):
        self.assertIn("references/install.md", (SKILL / "SKILL.md").read_text())
        guide = (SKILL / "references/install.md").read_text()
        install = (ROOT / "INSTALL.md").read_text()
        for client in ("codex", "claude"):
            manifest = json.loads((PLUGIN / f".{client}-plugin/plugin.json").read_text())
            pin = "v" + manifest["version"]
            self.assertIn("--branch " + pin, guide)
            self.assertIn("--branch " + pin, install)
            commands = [line for line in install.splitlines()
                        if line.startswith((client + " plugin ", "verify_backonthread && " + client + " plugin "))]
            self.assertTrue(any('marketplace add "$BACKONTHREAD_DIR" &&' in line or
                                'marketplace add "$BACKONTHREAD_DIR" --scope user &&' in line
                                for line in commands))
            for command in commands:
                self.assertIn(command, guide)
