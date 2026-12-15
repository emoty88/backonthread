import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

CLI = os.getenv("TEST_BACKONTHREAD") or sys.executable
COMMAND = [CLI] if CLI != sys.executable else [CLI, str(Path(__file__).resolve().parents[1] / "plugins/backonthread/skills/backonthread/scripts/backonthread.py")]


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "sample project"
        self.root.mkdir()
        self.state = self.root / ".backonthread/state.json"
        self.cli("init", "Prepare release", "Decision made", "Decide whether to release")

    def cli(self, *args, session="A", stack="main", fail=False):
        run = subprocess.run([*COMMAND, "--root", self.root, "--session", session,
                              "--stack", stack, *args], capture_output=True,
                             cwd=self.root.parent, text=True)
        if fail:
            self.assertNotEqual(run.returncode, 0)
            self.assertNotIn("Traceback", run.stderr)
            return
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout if args[0] == "view" else json.loads(run.stdout)

    def test_restart(self):
        self.cli("checkpoint", "Release draft ready", "Decide whether to release", "-r", "1")
        self.cli("call", "Investigate failing test", "Identify mismatch", "Read failure", "-r", "2")
        self.cli("checkpoint", "Expected 4", "Compare actual value", "-r", "3")
        other = self.cli("new", "Docs", "Reviewed", "Read", stack="docs", session="C")
        before = self.state.read_bytes()
        child = self.cli("resume", session="B")
        self.assertEqual(child["access"], "other")
        self.assertEqual(child["path"][1]["next"], "Compare actual value")
        self.assertEqual(child["checkpoint"]["note"], "Expected 4")
        self.cli("return", "early", "-r", "4", session="B", fail=True)
        self.cli("handoff", "--confirm", "-r", "3", session="B", fail=True)
        self.assertEqual(self.state.read_bytes(), before)
        self.cli("handoff", "--confirm", "-r", "4", session="B")
        self.assertEqual(self.cli("resume", session="B")["checkpoint"]["note"], "Expected 4")
        self.cli("return", "old owner", "-r", "5", fail=True)
        self.cli("return", "Expected 4, got 5", "-r", "5", session="B")
        after = self.cli("resume", session="B")
        self.assertEqual(after["access"], "mine")
        self.assertEqual(len(after["path"]), 1)
        self.assertEqual(after["path"][0]["next"], "Decide whether to release")
        self.assertEqual(after["checkpoint"]["note"], "Expected 4, got 5")
        self.assertEqual(after["checkpoint"]["completed"]["goal"], "Investigate failing test")
        self.assertEqual(self.cli("list", session="C")["docs"], other)

    def test_components(self):
        file = self.root / "guide.md"
        file.write_text("review")
        self.cli("artifact", "guide.md", "-r", "1")
        self.cli("verify", "guide.md")
        self.cli("register", "guide", "guide.md", "1", "Check release", "Read", "-r", "2")
        self.assertIn("guide", self.cli("find", "release"))
        self.cli("new", "Publish", "Done", "Review", stack="publish", session="B")
        result = self.cli("use", "guide", "-r", "1", stack="publish", session="B")
        self.assertEqual(result["used"], [{"id": "guide", "version": "1"}])
        file.write_text("changed")
        self.cli("verify", "guide.md", fail=True)
        self.cli("use", "guide", "-r", "3", fail=True)

    def test_guards(self):
        before = self.state.read_bytes()
        self.cli("init", "a", "b", "c", fail=True)
        self.cli("new", "a", "b", "c", stack="second", fail=True)
        self.cli("return", "oops", "-r", "1", fail=True)
        self.cli("checkpoint", "stale", "next", "-r", "0", fail=True)
        (self.root / "link").symlink_to(self.state)
        for name in ("../outside", "link", ".backonthread/state.json", "/etc/hosts"):
            self.cli("artifact", name, "-r", "1", fail=True)
        self.assertEqual(self.state.read_bytes(), before)
        self.cli("release", "-r", "1")
        self.cli("claim", "-r", "2", session="B")
        self.state.write_text("{}")
        self.cli("resume", fail=True)
        self.assertEqual(self.state.read_text(), "{}")

    def test_status_replaces_dashboard(self):
        self.cli("checkpoint", "<script>alert(1)</script>", "review", "-r", "1")
        before = self.state.read_bytes()
        self.cli("dashboard", fail=True)
        page = self.cli("view", "HISTORY", "--format", "html")
        self.assertNotIn("<script>alert", page)
        self.assertIn("review", page)
        self.assertEqual(before, self.state.read_bytes())

    def test_competing_writers(self):
        writers = [subprocess.Popen([*COMMAND, "--root", self.root, "--session", "A",
                                     "checkpoint", value, "next", "-r", "1"],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                   for value in ("one", "two")]
        errors = [process.communicate()[1] for process in writers]
        self.assertEqual(sorted(p.returncode for p in writers), [0, 2])
        self.assertIn(b"Stale revision", b"".join(errors))
        self.assertEqual(self.cli("resume")["revision"], 2)

    def test_agent_environment(self):
        env = os.environ.copy()
        for key in ("BACKONTHREAD_SESSION", "CODEX_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "CLAUDE_SESSION_ID"):
            env.pop(key, None)
        for key, value, access in (("CODEX_THREAD_ID", "A", "mine"),
                                   ("CLAUDE_SESSION_ID", "B", "other"),
                                   ("CLAUDE_CODE_SESSION_ID", "A", "mine"),
                                   ("BACKONTHREAD_SESSION", "A", "mine")):
            out = subprocess.check_output([*COMMAND, "--root", self.root, "resume"],
                                          env={**env, key: value})
            self.assertEqual(json.loads(out)["access"], access)

    def test_corrupt_history_fails_closed(self):
        self.cli("call", "Inspect", "Done", "Look", "-r", "1")
        self.cli("return", "Found", "-r", "2")
        good = json.loads(self.state.read_text())
        for index, field, value in [(0, "action", "release"), (1, "path", []),
                                    (2, "completed", {}), (2, "note", None)]:
            data = json.loads(json.dumps(good))
            data["stacks"]["main"]["history"][index][field] = value
            self.state.write_text(json.dumps(data))
            before = self.state.read_bytes()
            self.cli("checkpoint", "attempt", "next", "-r", "3", fail=True)
            self.assertEqual(before, self.state.read_bytes())
        self.state.write_text('{"schema":1,' + json.dumps(good)[1:])
        self.cli("resume", fail=True)

    def test_nested_metadata(self):
        for parts in ("module/.git/config", "sub/.backonthread/state.json"):
            file = self.root / parts
            file.parent.mkdir(parents=True)
            file.write_text("synthetic")
            self.cli("artifact", parts, "-r", "1", fail=True)

    def test_agent_setup(self):
        for client, key in [("codex", "CODEX_THREAD_ID"), ("claude", "CLAUDE_SESSION_ID"),
                            ("copilot", "BACKONTHREAD_SESSION"), ("antigravity", "BACKONTHREAD_SESSION")]:
            text = subprocess.check_output([*COMMAND, "instructions", client],
                                           cwd=self.root.parent, text=True)
            self.assertIn(key, text)
            self.assertIn("handoff", text)
            self.assertIn("STACK ALL", text)
        self.assertFalse((self.root.parent / ".backonthread").exists())

    def test_move_and_recover(self):
        (self.root / "guide.md").write_text("Synthetic")
        self.cli("artifact", "guide.md", "-r", "1")
        self.cli("call", "Review", "Approved", "Read", "-r", "2")
        self.root = self.root.rename(self.root.with_name("relocated"))
        self.assertEqual(self.cli("resume")["path"][-1]["goal"], "Review")
        self.cli("verify", "guide.md")
        self.cli("return", "Done", "-r", "3")

    def test_closed_stack_and_recovery(self):
        self.cli("checkpoint", "Kept route", "Inspect bridge", "-r", "1")
        self.cli("call", "Bridge", "Open", "Walk", "-r", "2")
        result = self.cli("done", "Open per notice", "-r", "3")
        self.assertEqual(result["checkpoint"]["note"], "Kept route")
        child = result["completed"]
        self.cli("archive", "-r", "4", stack=child)
        self.cli("done", "Verified", "-r", "5")
        self.assertEqual(self.cli("boot")["stacks"], [])
        before = self.state.read_bytes()
        self.cli("claim", "-r", "6", fail=True)
        self.cli("reopen", "-r", "5", fail=True)
        for name in ("STACK", "STACK ALL", "TREE", "REVIEW"):
            data = json.loads(self.cli("view", name, "--format", "json"))["data"]
            self.assertEqual(data["counts"], dict(active=0, completed=1, archived=1, all=2))
            self.assertFalse(data["stacks"])
        self.assertEqual(before, self.state.read_bytes())
        self.cli("reopen", "-r", "6", session="B")
        reopened = self.cli("reopen", "-r", "7", stack=child, session="B")
        self.assertEqual(reopened["path"][0]["next"], "Inspect bridge")
        self.assertEqual(reopened["checkpoint"]["note"], "Open per notice")
