"""Exercise lifecycle changes against temporary databases only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from collab.v1.api import run
from collab.v1.rehearsal import audit, export
from collab.v1.store import transaction


class Lifecycle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "test.db"
        self.call("init", root=tmp.name, data=dict(goal="test", done="verified", next="resume"))
        self.call("switch", ref="main")

    def call(self, op, actor="a", **opts):
        return run(self.db, actor, op, "TEST", **opts)

    def edit(self, op, actor="a", **opts):
        return self.call(op, actor, expected=self.call("status", actor)["guard"], **opts)

    def reopen(self, ref, actor="a"):
        guard = self.call("inspect", actor, ref=ref)["guard"]
        return self.call("reopen", actor, ref=ref, expected=guard,
                         parent_expected=self.call("status", actor).get("guard"))

    def test_filters_keep_legacy_labels(self):
        for state in ("paused", "blocked", "abandoned", "completed"):
            self.edit("branch", name=state)
            self.call("switch", "b", ref=state)
            self.edit("commit", "b", lifecycle=state, message=state)
            self.edit("release", "b")
        for group, expected in (("active", {"active","paused","blocked"}),
                                ("completed", {"abandoned","completed"})):
            rows = self.call("review", visibility=group)["rows"]
            self.assertEqual({r["lifecycle"] for r in rows}, expected)
        self.assertEqual(self.call("review")["counts"]["all"], 5)

    def test_main_and_receipts(self):
        before = self.call("status")
        opts = dict(expected=before["guard"], operation="end", message="verified",
                    data=dict(decisions={"d":"keep"}, evidence={"e":"test"}, blocker="later",
                              artifacts={"a":{"actual_uri":"report"}}))
        result = self.call("done", **opts)
        self.assertEqual(result, self.call("done", **opts))
        self.assertEqual(self.call("status")["access"], "unassigned")
        self.assertFalse(self.call("review")["rows"])
        self.assertNotIn("main", self.call("boot", cwd=str(self.db.parent)))
        with self.assertRaisesRegex(ValueError, "REOPEN"):
            self.call("switch", ref="main")
        restored = self.reopen("main")
        self.assertEqual(restored["recovery"]["id"], before["id"])
        self.assertEqual(restored["history"][0]["id"], result["commit"])
        self.assertEqual(self.call("show", ref="main")["snapshot"], dict(before["snapshot"], result="verified", **opts["data"]))
        with self.assertRaises(ValueError):
            self.call("done", expected=before["guard"], message="stale")

    def test_nested_return_then_advanced_parent(self):
        self.edit("switch", create="child")
        parent = self.call("status")
        self.edit("switch", create="leaf")
        leaf = self.call("status")
        self.edit("done", message="finished")
        self.assertEqual(self.call("status")["tip"], parent["tip"])
        self.assertIsNone(self.call("inspect", ref="leaf")["back"])
        with self.assertRaises(ValueError):
            self.reopen("leaf", "b")
        self.edit("commit", message="advanced", data={"next":"new point"})
        restored = self.reopen("leaf")
        self.assertEqual(restored["completion"]["return_to"], "resume")
        self.assertEqual(restored["recovery"]["parents"][0]["action"], "new point")
        self.assertEqual(restored["recovery"]["id"], leaf["id"])
        self.edit("done", message="again")
        self.edit("done", message="child complete")
        self.edit("release")
        with self.assertRaisesRegex(ValueError, "parent first"):
            self.reopen("leaf")
        self.reopen("child", "b")
        self.edit("release", "b")
        self.assertEqual(len(self.reopen("leaf")["recovery"]["parents"]), 2)
        with transaction(self.db) as db:
            audit(db)
            self.assertEqual(len(export(db,"TEST")["lifecycle_events"]), 6)

    def test_rollback_and_unresolved_child(self):
        self.edit("switch", create="child")
        before = self.call("status")
        with patch("collab.v1.lifecycle.pop", side_effect=ValueError("fault")):
            with self.assertRaisesRegex(ValueError, "fault"):
                self.edit("done", message="rollback")
        self.assertEqual(before, self.call("status"))
        self.assertFalse(self.call("inspect", ref="child")["events"])
        self.edit("release")
        self.call("switch", ref="main")
        with self.assertRaisesRegex(ValueError, "Unresolved child"):
            self.edit("done", message="reject")

    def test_parent_guard_and_archived_child(self):
        self.edit("switch", create="nested")
        returned = self.edit("done", message="verified")
        self.edit("archive", ref="nested")
        target = self.call("inspect", ref="nested")
        args = dict(ref="nested", expected=target["guard"], parent_expected=returned["guard"])
        self.edit("commit", message="updated")
        with self.assertRaisesRegex(ValueError, "Stale parent"):
            self.call("reopen", **args)
        self.edit("release")
        with self.assertRaisesRegex(ValueError, "ownership changed"):
            self.call("reopen", **args)
        self.assertEqual(self.call("inspect", ref="nested"), target)
        self.assertEqual(self.reopen("nested")["recovery"]["parents"][0]["branch"], "main")

    def test_queue_and_parallel_worker(self):
        self.edit("branch", name="worker")
        self.edit("queue", action="add", name="q", procedure="v1", items=[dict(name="item",criteria="ok")])
        self.edit("queue", action="start", name="q", mode="parallel")
        self.call("switch", "b", ref="worker")
        self.edit("queue", "b", action="next", name="q")
        for actor in ("a","b"):
            with self.assertRaises(ValueError):
                self.edit("done", actor, message="reject")

    def test_legacy_archive_and_competing_claims(self):
        self.edit("branch", name="old")
        self.edit("archive", ref="old")
        self.assertEqual(self.call("review")["counts"],dict(active=1,completed=0,archived=1,all=2))
        with self.assertRaisesRegex(ValueError, "unrelated"):
            self.reopen("old")
        guard = self.call("inspect", ref="old")["guard"]
        def attempt(actor):
            try:
                return self.call("reopen", actor, ref="old", expected=guard)["current"]
            except ValueError:
                return "conflict"
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(attempt, ("b","c")), ["old","conflict"])
        self.assertEqual(self.call("status")["name"],"main")
        self.edit("commit", lifecycle="completed", message="legacy")
        self.edit("release")
        self.assertEqual(self.reopen("main")["current"],"main")
