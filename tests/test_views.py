import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from examples.views import MODES, run, seed
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/backonthread/skills/backonthread/scripts"))
from backonthread import FIELDS, READS, guide, MODES as IMPLEMENTED


class Views(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        seed(self.root)
        self.before = self.files()

    def files(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def test_all_formats(self):
        self.assertEqual(set(MODES), set(IMPLEMENTED))
        for name in MODES:
            for fmt in ("inline", "markdown", "html", "json", "auto"):
                out = run(self.root, "view", name, "--format", fmt)
                self.assertIn(name, out)
                self.assertNotIn("@@", out)
                self.assertNotIn(str(self.root), out)
                self.assertNotIn("Synthetic file contents", out)
                self.assertNotIn(json.loads(self.before[self.root / ".backonthread/state.json"])
                                 ["stacks"]["main"]["owner"], out)
                self.assertEqual("<article" in out, fmt in ("html", "inline"))
                self.assertEqual("<!doctype" in out, fmt == "html")
        self.assertEqual(self.files(), self.before)

    def test_selection_and_freshness(self):
        def md(mode, **kw):
            return run(self.root, "view", mode, "--format", "markdown", **kw)
        self.assertIn("Research", md("STATUS", session="peer"))
        self.assertNotIn("Research", md("STATUS", stack="main", session="peer"))
        self.assertIn("No selection", md("STATUS", session="stranger"))
        self.assertIn("Parent return point", md("HISTORY"))
        self.assertIn("Missing", md("ARTIFACTS"))
        (self.root / "guide.md").write_text("modified")
        self.assertIn("Changed", md("ARTIFACTS"))
        run(self.root, "checkpoint", "</script><script>alert(1)</script>", "Resume here", "-r", "7")
        for mode in ("STACK", "HISTORY", "STATUS"):
            self.assertNotIn("<script>alert", run(self.root, "view", mode))
            self.assertIn("Resume here", md(mode))

    def test_missing(self):
        empty = self.root / "empty"
        empty.mkdir()
        for name in MODES:
            self.assertIn(name, run(empty, "view", name))
        self.assertEqual(list(empty.iterdir()), [])

    def test_scoped_projects(self):
        (self.root / "alias").symlink_to(self.root / "manual", target_is_directory=True)
        (self.root / "backonthread-projects.json").write_text(
            json.dumps(["alias", "../manual", str(self.root / "manual")]))
        self.assertNotIn("Write manual", run(self.root, "view", "TREE"))
        self.assertIn("Selected stack", run(self.root, "view", "STATUS", stack="absent"))
        self.assertIn("Write manual", run(self.root / "manual", "view", "STATUS", stack="main"))
        self.assertIn("No stack checklist", run(self.root, "view", "STATUS", stack="lab"))

    def test_guide(self):
        for row in sum(guide(FIELDS, READS)[1:], []):
            self.assertEqual(row[-1] == "Read-only", row[0].lower() in READS)

    def test_browser(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Optional Playwright unavailable")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.set_default_timeout(2500)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda r: errors.append(r.url))
            for name in MODES:
                with self.subTest(name=name):
                    page.set_content(run(self.root, "view", name))
                    self.assertFalse(errors)
                    colors = set()
                    for width, theme in [(360, "dark"), (980, "light")]:
                        page.set_viewport_size({"width": width, "height": 800})
                        page.emulate_media(color_scheme=theme)
                        self.assertTrue(page.locator("article").is_visible())
                        self.assertTrue(page.evaluate("document.body.scrollWidth <= innerWidth"))
                        colors.add(page.locator("article").evaluate(
                            "el => getComputedStyle(el).backgroundColor"))
                    self.assertEqual(len(colors), 2)
                    if name == "STACK":
                        page.select_option("select", "lab")
                        self.assertIn("Research", page.inner_text("main"))
                        page.press("summary", "Enter")
                        self.assertTrue(page.is_visible("ol"))
                        page.click("footer button")
                        self.assertIn("Compare results", page.inner_text("main"))
                    elif name == "STACK ALL":
                        page.click('[data-k="lab"]')
                        self.assertIn("Research", page.inner_text("main"))
                        page.click("#expand")
                        self.assertFalse(page.is_visible('[data-k="lab"]'))
                    elif name == "TREE":
                        page.click('[data-p="manual"]')
                        self.assertIn("Write manual", page.inner_text("aside"))
                    elif name == "ROADMAP":
                        self.assertIn("Test", page.inner_text("main"))
                        page.click("text=Whole project")
                        self.assertIn("Ship", page.inner_text("main"))
                    elif name == "HISTORY":
                        page.click("#sort")
                        self.assertIn("Revision: 1", page.locator("summary").first.inner_text())
                        page.locator("summary").nth(2).click()
                        self.assertIn("Parent return point", page.inner_text("main"))
                    elif name == "ARTIFACTS":
                        page.click("text=Missing ·")
                        self.assertEqual(page.locator("details").count(), 1)
                        page.click("summary")
                        self.assertTrue(page.is_visible("aside"))
                        page.select_option("select", "manual")
                        self.assertEqual(page.locator("details").count(), 0)
                        self.assertEqual(page.locator("a,iframe,object").count(), 0)
                    elif name == "COMPONENTS":
                        page.click("text=Template ·")
                        self.assertEqual(page.locator("details").count(), 1)
                        page.click("summary")
                        self.assertIn("Read first", page.inner_text("main"))
                    elif name == "STATUS":
                        page.press("summary", "Space")
                        self.assertIn("Draft ready", page.inner_text("article"))
                    elif name == "HELP":
                        page.fill("input", "handoff")
                        page.click("summary")
                        self.assertIn("Changes state", page.inner_text("main"))
                    self.assertFalse(errors)
                    page.set_content(run(self.root, "view", name, "--format", "inline"))
                    self.assertTrue(page.locator("article").is_visible())
                    self.assertFalse(errors)
            self.assertEqual(self.files(), self.before)
            run(self.root, "done", "Verified", "-r", "7")
            run(self.root, "release", "-r", "1", session="peer", stack="lab")
            run(self.root, "archive", "-r", "2", session="peer", stack="lab")
            for mode in ("STACK", "STACK ALL", "TREE", "REVIEW"):
                page.set_content(run(self.root, "view", mode))
                for group in ("Completed", "Archived", "All", "Active"):
                    button = page.locator(f'.lifecycle button[value="{group}"]')
                    button.click()
                    self.assertEqual(button.get_attribute("aria-pressed"), "true")
                    if group in ("Completed", "Archived"):
                        self.assertIn("· 1", button.inner_text())
                        selector = {"STACK":"#stack-inspect", "STACK ALL":".meta",
                                    "TREE":".stacks", "REVIEW":".items"}[mode]
                        self.assertIn(group.lower(), page.locator(selector).text_content())
                self.assertFalse(errors)
            browser.close()
