"""Isolated command, hook, storage and registry checks."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path

from collab.v1.api import run
from collab.v1.cutover import upgrade
from collab.live import live_store
from collab.navigation import run as navigate
from collab.sqlite_store import SQLiteStore
from collab.v1.rehearsal import backup, export, rehearse
from collab.v1.store import ROOT, transaction
from collab.v1.views import render


def fixture(source, root):
    with closing(sqlite3.connect(source)) as db, db:
        db.executescript((ROOT / "migrations/001_initial.sql").read_text())
        r = str(root)
        db.execute(
            "INSERT INTO projects VALUES(?,1,'one',?,'Demo',NULL,NULL,'Test','OK','active','2025')",
            (r, r),
        )
        db.execute("INSERT INTO stacks VALUES(?,1,1,'DEMO',1,'active',2,2,'2025')", (r,))
        db.execute(
            "INSERT INTO frames VALUES(?,1,1,NULL,'Parent','OK','Check parent','open',NULL,'2025')",
            (r,),
        )
        db.execute(
            "INSERT INTO frames VALUES(?,2,1,1,'Child','OK','Finish child','open',NULL,'2025')",
            (r,),
        )
        db.execute(
            "INSERT INTO checkpoints VALUES(?,1,1,1,1,'start',NULL,'Begin','Start','2025')", (r,)
        )
        db.execute(
            "INSERT INTO checkpoints VALUES(?,2,1,2,2,'call','TEST','Child','Finish child','2025')",
            (r,),
        )
        db.execute("INSERT INTO ownership VALUES('DEMO','private-chat','private-binding')")


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.db = self.root / "v1.db"
        self.data = dict(goal="Check recovery", done="Verified", next="Review")

    def cli(self, *args, platform="codex", session="demo", fail=False):
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in (
                "CODEX_THREAD_ID",
                "CLAUDE_SESSION_ID",
                "CLAUDE_CODE_SESSION_ID",
                "COLLAB_CHAT_ID",
                "COLLAB_SESSION",
            )
        }
        env[{"codex": "CODEX_THREAD_ID", "claude": "CLAUDE_CODE_SESSION_ID"}.get(
            platform, "COLLAB_SESSION")] = session
        result = subprocess.run(
            [
                sys.executable,
                ROOT / "bin/collab",
                "v1",
                "--database",
                self.db,
                "--project",
                "DEMO",
                *args,
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )
        if fail:
            self.assertNotEqual(result.returncode, 0)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def hook(self, platform, source, session):
        event = dict(
            hook_event_name="SessionStart", source=source, cwd=str(self.root), session_id=session
        )
        raw = subprocess.check_output(
            [sys.executable, "-I", ROOT / "hooks/v1_start.py", platform, self.db, "DEMO"],
            input=json.dumps(event),
            text=True,
            cwd=self.root,
        )
        return json.loads(raw)["hookSpecificOutput"]["additionalContext"]

    def test_live_upgrade_and_rollback(self):
        live = self.root / ".collab/collaboration.db"
        live.parent.mkdir()
        fixture(live, self.root)
        with closing(sqlite3.connect(live)) as db, db:
            db.execute("CREATE TABLE monitor_events (id INTEGER PRIMARY KEY,kind TEXT)")
            db.execute("INSERT INTO monitor_events VALUES(1,'edit')")
        mapping = {"DEMO": str(self.root)}
        before = live.read_bytes()
        with (
            patch("collab.v1.cutover.boot", return_value=""),
            self.assertRaisesRegex(ValueError, "Startup failed"),
        ):
            upgrade(self.root, self.root / "failed", mapping)
        self.assertEqual(live.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "Review mapping"):
            upgrade(self.root, self.root / "bad-map", {})
        self.assertEqual(live.read_bytes(), before)
        old = SQLiteStore(self.root, live)
        result = upgrade(self.root, self.root / "saved", mapping)
        self.assertEqual(result["monitor_events"], 1)
        with self.assertRaises(ValueError), old.transaction(True):
            self.fail("Legacy writer accepted")
        store = live_store(self.root)
        with self.assertRaisesRegex(ValueError, "Legacy writes retired"):
            navigate(store, {"op": "RELEASE", "key": "DEMO"})
        with store.transaction() as tx:
            self.assertEqual(len(tx.registry()), 2)
        self.assertEqual(
            len(navigate(store, {"op": "RESUME", "key": "DEMO:MAIN/FRAME-2"})["path"]), 2
        )
        status = run(live, "private-chat", "status", "DEMO")
        self.assertEqual(status["parents"][0]["action"], "Check parent")
        self.assertEqual(status["access"], "mine")
        with self.assertRaises(ValueError):
            upgrade(self.root, self.root / "again", mapping)

    def test_hook_restart_handoff(self):
        self.cli("init", "--data", json.dumps(self.data))
        guard = self.cli("switch", "main")["guard"]
        child = self.cli("switch", "-c", "detail", "--expected", guard)
        for source in ("startup", "resume", "compact", "clear", "fork"):
            text = self.hook("codex", source, "demo")
            self.assertIn('"access": "mine"', text)
            self.assertIn('boot', text)
            self.assertNotIn('detail', text)
            self.assertNotIn('Check recovery', text)
        self.assertNotIn("Check recovery", self.hook("claude", "startup", "demo"))
        self.cli("handoff", "detail", "--expected", child["guard"], platform="claude")
        self.assertIn("mine", self.hook("claude", "resume", "demo"))
        self.assertIn("unassigned", self.hook("codex", "startup", "demo"))
        self.cli("commit", "--expected", child["guard"], "-m", "stale", fail=True)
        self.assertEqual(self.cli("verify")["owners"], 1)

    def test_workspace_clients(self):
        import re
        self.cli("init", "--data", json.dumps(self.data))
        def boot(client):
            event = (dict(hookEventName="SessionStart", conversationId="native-chat-id")
                     if client == "antigravity" else dict(source="resume", sessionId="native-chat-id"))
            raw = subprocess.check_output(
                [sys.executable, "-I", ROOT / "hooks/v1_start.py", client, self.db, "DEMO"],
                input=json.dumps(dict(event, cwd=str(self.root))), text=True, cwd=self.root)
            self.assertNotIn("native-chat-id", raw)
            return re.search(r"COLLAB_SESSION=([a-z]+-[0-9a-f]{32})", raw)[1], raw
        a, _ = boot("antigravity")
        b, _ = boot("copilot")
        self.assertNotEqual(a, b)
        guard = self.cli("switch", "main", platform="antigravity", session=a)["guard"]
        self.assertIn("mine", boot("antigravity")[1])
        self.assertIn("unassigned", boot("copilot")[1])
        self.cli("handoff", "main", "--expected", guard, platform="copilot", session=b)
        self.assertIn("mine", boot("copilot")[1])
        self.cli("commit", "-m", "stale", "--expected", guard,
                 platform="antigravity", session=a, fail=True)

    def test_cli_review_and_receipt(self):
        self.cli("init", "--data", json.dumps(self.data))
        guard = self.cli("switch", "main")["guard"]
        nested = self.cli("switch", "-c", "issue", "--expected", guard)
        entry = self.cli(
            "commit",
            "-m",
            "verified",
            "--expected",
            nested["guard"],
            "--data",
            '{"decisions":{"test":"verified"}}',
            "--operation",
            "save-1",
        )
        self.assertEqual(self.cli("receipt", "save-1"), entry)
        preview = self.cli("merge", "--back")
        accepted = self.cli(
            "merge", "--back", "--apply", preview["review"], "--expected", entry["guard"]
        )
        self.assertEqual(accepted["current"], "main")
        self.assertEqual(self.cli("show")["snapshot"]["decisions"]["test"], "verified")
        self.assertEqual(len(self.cli("branch")), 2)
        self.assertEqual(len(self.cli("graph", "--all")), 1)

    def test_conversion_and_rollback(self):
        old = self.root / "legacy.db"
        fixture(old, self.root)
        original = old.read_bytes()
        report = rehearse(old, self.db)
        self.assertEqual(report["output"]["owners"], 1)
        state = run(self.db, "private-chat", "status", "DEMO")
        self.assertEqual(state["parents"][0]["action"], "Check parent")
        self.assertEqual(state["snapshot"]["next"], "Finish child")
        with transaction(self.db) as db:
            raw = json.dumps(export(db, "DEMO"))
            self.assertNotIn("private-chat", raw)
            self.assertNotIn("private-binding", raw)
        dest = self.root / "copy.db"
        backup(self.db, dest)
        restored = self.root / "restored.db"
        self.assertEqual(backup(dest, restored), report["output"])
        self.assertEqual(run(restored, "private-chat", "status", "DEMO"), state)
        with self.assertRaises(ValueError):
            backup(self.db, dest)
        with self.assertRaises(ValueError):
            rehearse(old, self.db)
        self.assertEqual(old.read_bytes(), original)
        from collab.migrate import audit as check_old
        from collab.sqlite_store import SQLiteStore

        self.assertEqual(check_old(SQLiteStore(self.root, old))["owners"], 1)

    def test_failed_conversion_and_transaction_rollback(self):
        old = self.root / "legacy.db"
        fixture(old, self.root)
        with closing(sqlite3.connect(old)) as db, db:
            db.execute("DELETE FROM checkpoints WHERE revision=1")
        with self.assertRaises(ValueError):
            rehearse(old, self.db)
        self.assertFalse(self.db.exists())
        run(self.db, "X", "init", "DEMO", root=str(self.root), data=self.data)
        with self.assertRaises(RuntimeError), transaction(self.db, True) as db:
            db.execute("UPDATE branches SET revision=500")
            raise RuntimeError("interrupted")
        self.assertEqual(run(self.db, "X", "branch", "DEMO")[0]["revision"], 1)

    def test_graph_safe_and_paged(self):
        run(self.db, "a", "init", "DEMO", root=str(self.root), data=self.data)
        b = run(self.db, "a", "switch", "DEMO", ref="main")
        msg = "</script><script>throw 1</script>"
        b = run(self.db, "a", "commit", "DEMO", message=msg, expected=b["guard"])
        before = self.db.read_bytes()
        graph = run(self.db, "a", "graph", "DEMO", limit=1)
        self.assertNotIn(msg, render(graph))
        earlier = run(self.db, "a", "graph", "DEMO", before=graph["before"])
        self.assertEqual(earlier["commits"][0]["id"], graph["commits"][0]["p1"])
        self.assertEqual(self.db.read_bytes(), before)

    def test_two_client_different_project_no_hidden_claim(self):
        run(self.db, "x", "init", "DEMO", root=str(self.root), data=self.data)
        before = self.db.read_bytes()
        for op in (
            "roadmap",
            "artifacts",
            "components",
            "status",
            "projects",
            "graph",
            "branch",
            "queue",
        ):
            run(self.db, "x", op, "DEMO")
        self.assertEqual(before, self.db.read_bytes())
