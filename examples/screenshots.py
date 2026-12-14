"""Regenerate documentation screenshots with optional Playwright and synthetic state."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from views import run, seed


def capture():
    destination = Path(__file__).resolve().parents[1] / "docs"
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp)
        seed(root)
        (root / "backonthread-projects.json").write_text('["manual"]')
        run(root, "checkpoint", "All release tests passed. The manual still needs a link check.",
            "Verify the installation links in the quickstart", "-r", "7")
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width": 850, "height": 720}, device_scale_factor=2)
        for mode, theme in (("STACK ALL", "light"), ("ROADMAP", "dark")):
            page.emulate_media(color_scheme=theme)
            page.set_content(run(root, "view", mode))
            if mode == "ROADMAP":
                page.click("text=Whole project")
            page.locator("article").screenshot(path=destination / (mode.split()[0].lower()+".png"))
        browser.close()


if __name__ == "__main__":
    capture()
