"""Create a synthetic workspace and render fresh private snapshots."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

MODES = ("REVIEW", "STACK", "STACK ALL", "TREE", "ROADMAP", "HISTORY", "ARTIFACTS",
         "COMPONENTS", "STATUS", "HELP")
CLI = ([os.environ["TEST_BACKONTHREAD"]] if os.getenv("TEST_BACKONTHREAD") else
       [sys.executable, str(Path(__file__).resolve().parents[1] / "plugins/backonthread/skills/backonthread/scripts/backonthread.py")])


def run(root, *args, session="demo", stack=None):
    options = ["--stack", stack] if stack else []
    return subprocess.check_output([*CLI, "--root", root, "--session", session,
                                    *options, *args], text=True)


def seed(root):
    child = root / "manual"
    child.mkdir()
    (root / "backonthread-projects.json").write_text('["manual", "absent"]')
    (root / "ROADMAP.md").write_text("- [x] Build\n- [-] Ship — Review blockers\n- [ ] Archive")
    (root / "stacks").mkdir()
    (root / "stacks/queue.md").write_text("# main · Release\n- [x] Draft\n- [ ] Test — Check results")
    run(root, "init", "Release", "Approved", "Decide")
    run(root, "call", "Test", "Understood", "Read", "-r", "1")
    run(root, "return", "Tests passed", "-r", "2")
    run(root, "call", "Review", "Signed", "Read guide", "-r", "3")
    run(root, "checkpoint", "Draft ready", "Compare results", "-r", "4")
    run(root, "new", "Research", "Measured", "Plan", session="peer", stack="lab")
    run(child, "init", "Write manual", "Reviewed", "Draft", session="editor")
    for folder, rev, kind in ((root, "5", "template"), (child, "1", "guide")):
        (folder / "guide.md").write_text("Synthetic file contents")
        run(folder, "register", "review", "guide.md", "1", "Review guide", "Read first",
            "--type", kind, "-r", rev, session="demo" if folder == root else "editor")
    (root / "old.md").write_text("Temporary")
    run(root, "artifact", "old.md", "-r", "6")
    (root / "old.md").unlink()


if __name__ == "__main__":
    root = Path(tempfile.mkdtemp())
    seed(root)
    for name in MODES:
        (root / (name.lower().replace(" ", "-") + ".snapshot.html")).write_text(
            run(root, "view", name))
    print(root)
