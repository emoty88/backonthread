"""Exercise the public transaction entry point using only disposable roots."""

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from collab.v1.api import run
from collab.v1.store import transaction

F = json.loads(Path(__file__).with_name("scenarios.json").read_text())


class Work(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "candidate.db"
        self.call("init", root=str(self.root), data=F["sign_in"])
        self.a = self.call("switch", ref="main")["tip"]

    def call(self, op, actor="a", **opts):
        return run(self.db, actor, op, "TEST", **opts)

    def edit(self, op, actor="a", **opts):
        opts.setdefault("expected", self.call("status", actor)["guard"])
        return self.call(op, actor, **opts)

    def accept(self, op="merge", actor="a", **opts):
        preview = self.call(op, actor, **opts)
        return self.edit(op, actor, apply=preview["review"], **opts)

    def split(self):
        self.edit("branch", name="sessions")
        self.assertEqual(self.a, self.call("switch", "b", ref="sessions")["tip"])
        b = self.edit("commit", message="dashboard", data=F["dashboard"])["tip"]
        c = self.edit("commit", "b", message="sessions", data=F["sessions"])["tip"]
        return b, c

    def test_new_independent_root(self):
        self.edit("switch", create="nested")
        before = self.call("status")
        opts = dict(name="design", data=F["sign_in"], operation="new-design")
        result = self.call("new", "b", **opts)
        self.assertEqual(result, self.call("new", "b", **opts))
        self.assertEqual(result["current"], "design")
        state = self.call("status", "b")
        self.assertEqual(state["access"], "mine")
        self.assertEqual(state["snapshot"], F["sign_in"])
        self.assertEqual(state["parents"], [])
        self.assertIsNone(state["origin"])
        self.assertIsNone(self.call("show", ref="design")["p1"])
        self.assertEqual(before, self.call("status"))
        self.edit("switch", ref="-")
        self.assertEqual(self.call("status")["tip"], self.a)

    def test_new_rejects_conflicts_without_changes(self):
        self.edit("switch", create="nested")
        before = self.call("status")
        unassigned = self.call("status", "b")
        for actor, label, extra in [
            ("b", "nested", {}), ("b", "main", {}), ("a", "different", {}),
            ("b", "stale", {"expected": before["guard"]}),
            ("b", "invalid", {"data": {}}),
        ]:
            with self.subTest(label=label), self.assertRaises(ValueError):
                self.call("new", actor, name=label, **extra)
            self.assertEqual(before, self.call("status"))
            self.assertEqual(unassigned, self.call("status", "b"))

    def test_new_concurrent_claim(self):
        def attempt(actor):
            try:
                self.call("new", actor, name="design")
                return True
            except ValueError as error:
                self.assertIn("already in use", str(error))
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(attempt, ("b", "c"))), 1)
        self.assertCountEqual([self.call("status", who)["access"] for who in ("b", "c")],
                              ["mine", "unassigned"])

    def test_repeated_merge(self):
        b, c = self.split()
        m = self.accept(ref="sessions")["tip"]
        d = self.edit("commit", message="reports", data=F["reporting"])["tip"]
        e = self.edit("commit", "b", message="revised", data=F["revision"])["tip"]
        self.assertEqual(self.call("merge", ref="sessions")["base"], c)
        n = self.accept(ref="sessions")["tip"]
        ids = dict(A=self.a, B=b, C=c, M=m, D=d, E=e, N=n)
        for key, parents in F["expected"].items():
            row = self.call("show", ref=ids[key])
            self.assertEqual([row["p1"], row["p2"]], [ids[p] for p in parents])
        self.assertEqual(self.accept(ref="sessions")["tip"], n)
        state = self.call("status")["snapshot"]
        self.assertEqual(state["next"], F["reporting"]["next"])
        self.assertEqual(state["decisions"]["expiry"], "20 minutes")
        self.assertEqual(self.call("show", ref=self.a)["snapshot"], F["sign_in"])
        self.assertEqual(len(self.call("log")), 7)
        self.assertEqual(self.call("status", "b")["tip"], e)

    def test_conflict_stale_preview_and_partial(self):
        b, c = self.split()
        pick = self.accept("cherry-pick", ref=c, fields=["steps.signin"])
        self.assertNotIn("p2", pick["changes"])
        self.assertFalse(self.call("merge", ref="sessions")["already_included"])
        self.edit("commit", message="change", data={"decisions": {"expiry": "5"}})
        preview = self.call("merge", ref="sessions")
        self.assertEqual(preview["pending"], ["decisions.expiry"])
        with self.assertRaises(ValueError):
            self.edit("merge", ref="sessions", apply=preview["review"])
        opts = dict(ref="sessions", resolve={"decisions.expiry": "10"})
        stale = self.call("merge", **opts)
        self.edit("commit", "b", message="other")
        with self.assertRaises(ValueError):
            self.edit("merge", apply=stale["review"], **opts)
        self.accept(**opts)
        self.assertEqual(self.call("status")["snapshot"]["decisions"]["expiry"], "10")

    def test_detours_handoff_promotion(self):
        self.edit("switch", create="child")
        self.edit("switch", create="grandchild")
        old = self.call("status")["guard"]
        self.assertEqual(len(self.call("status")["parents"]), 2)
        with self.assertRaises(ValueError):
            self.call("switch", "x", ref="main")
        guard = self.call("inspect", "z", ref="grandchild")["guard"]
        self.call("handoff", "z", ref="grandchild", expected=guard)
        with self.assertRaises(ValueError):
            self.call("commit", expected=old, message="stale")
        self.edit("commit", "z", message="found", data=F["sessions"])
        self.assertEqual(self.accept(actor="z", back=True)["current"], "child")
        self.assertEqual(self.edit("switch", "z", ref="-")["current"], "main")
        self.call("switch", "x", ref="child")
        self.assertEqual(self.call("status", "x")["snapshot"]["decisions"]["expiry"], "30 minutes")
        self.accept(actor="z", ref="child")
        self.assertEqual(self.call("status", "z")["name"], "main")

    def test_release_recover_parent_moved(self):
        self.edit("switch", create="child")
        self.edit("release")
        self.call("switch", "b", ref="main")
        self.edit("commit", "b", message="moved", data=F["dashboard"])
        self.edit("release", "b")
        self.call("switch", ref="child")
        self.assertTrue(self.call("merge", back=True)["warnings"])
        self.assertEqual(self.accept(back=True)["current"], "main")

    def test_receipts_immutability_recovery(self):
        opts = dict(
            expected=self.call("status")["guard"], message="first", data=F["sessions"], operation="same"
        )
        saved = self.call("commit", **opts)
        self.assertEqual(self.call("commit", **opts), saved)
        with self.assertRaises(ValueError):
            self.call("commit", **dict(opts, operation="new"))
        with self.assertRaises(sqlite3.IntegrityError), transaction(self.db, True) as db:
            db.execute("UPDATE commits SET message='corrupt'")
        self.edit("tag", name="milestone")
        self.accept("revert", ref="milestone")
        self.assertEqual(self.call("status")["snapshot"]["decisions"]["expiry"], "open")
        self.accept("restore", ref="milestone")
        self.assertEqual(self.call("status")["snapshot"]["decisions"]["expiry"], "30 minutes")
        self.assertEqual(len(self.call("log")), 4)
        legacy = self.root / "legacy.db"
        legacy.touch()
        with self.assertRaises(ValueError):
            run(legacy, "a", "status", "TEST")

    def test_nested_roots_and_isolation(self):
        sub = self.root / "nested"
        sub.mkdir()
        run(self.db, "a", "init", "CHILD", root=str(sub), data=F["sign_in"], parent="TEST")
        self.assertEqual(self.call("boot", cwd=str(sub)), "")
        self.assertIn("CHILD", run(self.db, "b", "boot", cwd=str(sub)))
        self.assertEqual(self.call("projects", tree=True)[0]["children"][0]["key"], "CHILD")
        self.edit("branch", name="independent", orphan=True, data=F["sessions"] | F["sign_in"])
        with self.assertRaises(ValueError):
            self.call("merge", ref="independent")

    def q(self, action, actor="a", label="batch", **kw):
        return self.edit("queue", actor, action=action, name=label, **kw)

    def batch(self, items, mode="manual", **kw):
        self.q(
            "add",
            items=[dict(name=k, criteria="verified", after=d) for k, d in items],
            procedure="register-v1",
            **kw,
        )
        self.q("start", mode=mode, label=kw.get("label", "batch"))

    def test_migration_recovery(self):
        source = {
            "key": "PORTAL",
            "children": [
                {"key": area, "children": [{"key": f"{area}-{part}"} for part in ("API", "UI")]}
                for area in ("LOGIN", "REPORTS", "SETTINGS")
            ],
        }
        pending = [(source, [])]
        items = []
        while pending:
            node, parents = pending.pop(0)
            if "key" in node:
                items.append((node["key"], parents))
                parents = [node["key"]]
            pending.extend((child, parents) for child in node.get("children", []))
        self.assertEqual(len(items), 10)
        self.batch(items, "sequential")
        task = self.q("next")
        for i in range(3):
            task = self.q("finish", attempt=task["attempt"], evidence="registration verified")[
                "next_attempt"
            ]
        self.q("pause")
        self.edit("release")
        self.call("switch", ref="main")
        self.assertEqual(self.q("resume")["reconcile"][0]["attempt"], task["attempt"])
        with self.assertRaises(ValueError):
            self.q("next")
        task = self.q("finish", attempt=task["attempt"], evidence="existing registration checked")[
            "next_attempt"
        ]
        self.q("skip", attempt=task["attempt"], evidence="waiting")
        self.q("retry", item=task["item"], reason="prior effects checked")
        task = self.q("next")
        while task:
            result = self.q("finish", attempt=task["attempt"], evidence="verified")
            task = result.get("next_attempt")
        queue = self.call("queue")[0]
        self.assertEqual(queue["state"], "done")
        for item in queue["items"]:
            self.assertEqual(sum(a["outcome"] == "done" for a in item["attempts"]), 1)

    def test_manual_and_subqueue(self):
        self.batch([(n.replace(" ", "-"), []) for n in F["views"]])
        task = self.q("next")
        self.batch([("verify", [])], label="review", caller=task["item_id"])
        with self.assertRaises(ValueError):
            self.q("finish", attempt=task["attempt"], evidence="not ready")
        child = self.q("next", label="review")
        self.q("finish", label="review", attempt=child["attempt"], evidence="approved")
        for i in range(9):
            if i:
                task = self.q("next")
            result = self.q("finish", attempt=task["attempt"], evidence="approved")
            self.assertNotIn("next_attempt", result)
        self.assertEqual(result["state"], "done")

    def test_parallel_one_winner(self):
        self.batch([("one", []), ("two", ["one"])], "parallel")
        for worker in ("w1", "w2"):
            self.edit("branch", name=worker)
            self.call("switch", worker, ref=worker)

        def claim(actor):
            try:
                return self.q("next", actor), actor
            except ValueError:
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = [r for r in pool.map(claim, ["w1", "w2"]) if r]
        self.assertEqual(len(winners), 1)
        task, actor = winners[0]
        self.q("fail", actor, attempt=task["attempt"], evidence="stop")
        self.assertEqual(self.call("queue")[0]["state"], "paused")
        self.q("retry", item="one", reason="verified")
        self.q("resume")
        self.assertEqual(self.q("next", actor)["item"], "one")

    def test_two_writers_and_bad_paths(self):
        guard = self.call("status")["guard"]

        def write(n):
            try:
                return self.call("commit", expected=guard, message=str(n))
            except ValueError:
                return None

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(bool(v) for v in pool.map(write, [1, 2])), 1)
        self.assertEqual(len(self.call("log")), 2)
        self.edit("branch", name="other")
        self.call("switch", "b", ref="other")
        with self.assertRaises(ValueError):
            self.edit("switch", ref="other")
        self.assertEqual(self.call("status")["name"], "main")
        self.assertEqual(self.call("status", "b")["name"], "other")

    def test_invalid_edges_and_duplicate_names(self):
        self.edit("branch", name="one")
        with self.assertRaises(ValueError):
            self.edit("tag", name="one")
        with self.assertRaises(sqlite3.IntegrityError), transaction(self.db, True) as db:
            db.execute("UPDATE branches SET tip='missing' WHERE name='main'")
        with self.assertRaises(sqlite3.IntegrityError), transaction(self.db, True) as db:
            db.execute("UPDATE commits SET p1=id")
        self.assertEqual(self.call("status")["tip"], self.a)
        with self.assertRaises(ValueError):
            self.q("add", procedure="v1", items=[dict(name="cycle", after=["cycle"], criteria="done")])
        self.assertEqual(self.call("queue"), [])

    def test_frozen_batch_reconciliation_and_running_detour(self):
        self.batch([("first", []), ("second", ["first"])])
        with self.assertRaises(ValueError):
            self.q("add", items=[dict(name="extra", criteria="done")])
        task = self.q("next")
        self.edit("switch", create="investigate")
        self.edit("commit", message="checked")
        self.accept(back=True)
        self.assertEqual(self.call("status")["queues"][0]["working"], "first")
        self.q("skip", attempt=task["attempt"], evidence="defer")
        with self.assertRaises(ValueError):
            self.q("next")
        self.q("retry", item="first", reason="existing registration valid")
        retry = self.q("next")
        self.q("finish", attempt=retry["attempt"], evidence="existing registration verified")
        self.assertEqual(
            self.call("queue")[0]["items"][0]["attempts"][1]["reconciliation"],
            "existing registration valid",
        )
        self.assertEqual(self.call("queue")[0]["completed"], 1)
        with self.assertRaises(ValueError):
            self.q("finish", attempt=retry["attempt"], evidence="duplicate")

    def test_startup_large_snapshot_and_deep_return(self):
        self.edit(
            "commit",
            message="x" * 5000,
            data={
                "next": "y" * 1000,
                "blocker": "z" * 500,
                "evidence": {"large": "PRIVATE-" * 1000},
                "artifacts": {"report": {"actual_uri": "missing.md"}},
            },
        )
        for i in range(6):
            self.edit("switch", create="nested-" + str(i))
        startup = self.call("boot", cwd=str(self.root))
        self.assertIn("inspect", startup)
        self.assertNotIn("PRIVATE", startup)
        self.assertLess(len(startup.encode()), 900)
        state = self.call("status")
        self.assertEqual(len(state["parents"]), 6)
        self.assertFalse(state["snapshot"]["artifacts"]["report"]["exists"])

    def test_capacity_and_separate_queue_workers(self):
        self.batch([("one", []), ("two", []), ("three", [])], "parallel")
        for worker in ("worker1", "worker2", "worker3"):
            self.edit("branch", name=worker)
            self.call("switch", worker, ref=worker)
        first = self.q("next", "worker1")
        second = self.q("next", "worker2")
        self.assertNotEqual(first["item"], second["item"])
        with self.assertRaises(ValueError):
            self.q("next", "worker3")
        self.q("finish", "worker1", attempt=first["attempt"], evidence="verified")
        self.assertEqual(self.q("next", "worker3")["item"], "three")
