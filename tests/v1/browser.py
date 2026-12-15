"""Offline browser test with a disposable registry and a synthetic two-merge graph."""

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from collab.v1.api import run
from collab.v1.views import render


def sample(db, root):
    def command(op, actor="a", **opts):
        status = run(db, actor, "status", "PORTAL")
        return run(db, actor, op, "PORTAL", expected=status.get("guard"), **opts)

    data = dict(
        goal="Launch the customer portal", done="Sign-in and reporting verified", next="Build dashboard"
    )
    run(db, "a", "init", "PORTAL", root=str(root), data=data)
    command("switch", ref="main")
    command("branch", name="sessions")
    command("switch", "b", ref="sessions")
    command("commit", message="Build the dashboard", data={"step": "Dashboard"})
    command(
        "commit", "b", message="Verify session expiry", data={"decisions": {"expiry": "30 minutes"}}
    )
    command(
        "merge",
        ref="sessions",
        apply=command("merge", ref="sessions", message="Accept sign-in fix")["review"],
        message="Accept sign-in fix",
    )
    command("commit", message="Add reporting", data={"step": "Reporting", "next": "Test report access"})
    command(
        "commit",
        "b",
        message="Shorten expiry to 20 minutes",
        data={"decisions": {"expiry": "20 minutes"}},
    )
    command(
        "merge",
        ref="sessions",
        apply=command("merge", ref="sessions", message="Adopt shorter sessions")["review"],
        message="Adopt shorter sessions",
    )
    other = root / "other"
    other.mkdir()
    run(db, "a", "init", "Z-QUEUE", root=str(other), data=data)
    head = run(db, "c", "switch", "Z-QUEUE", ref="main")
    for i in range(52):
        head = run(db, "c", "commit", "Z-QUEUE", message=f"Item {i}", expected=head["guard"])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        db = root / "v1.db"
        sample(db, root)
        before = db.read_bytes()
        graph = root / "graph.html"
        graph.write_text(render(run(db, None, "graph", all=True)))
        subprocess.run(["node", Path(__file__).with_name("browser.js"), graph.as_uri()],
                       check=True, timeout=60)
        assert before == db.read_bytes()
