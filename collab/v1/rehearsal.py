"""Offline conversion and recovery. There is deliberately no promote operation."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from ..migrate import snapshot as read_registry
from ..navigation import view
from ..sqlite_store import SQLiteStore
from .positions import path
from .store import (
    ROOT,
    branch,
    create_branch,
    dump,
    fresh,
    many,
    one,
    patch,
    record,
    require,
    safe_path,
    snapshot,
    transaction,
)


def audit(db):
    require(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "Database integrity failed")
    require(not list(db.execute("PRAGMA foreign_key_check")), "Dangling references")
    require(
        not db.execute("""SELECT 1 FROM commits child JOIN commits parent
        ON parent.id IN (child.p1,child.p2,child.source) WHERE parent.seq>=child.seq LIMIT 1""").fetchone(),
        "Non-causal edge",
    )
    reservations = set()
    held = set()
    for b in many(db, "SELECT * FROM branches"):
        chain = path(db, b)
        if b["owner"]:
            held.add(b["id"])
        if b["active"]:
            require(all(r["owner"] == b["owner"] for r in chain), "Lost owner")
            reservations.update(r["id"] for r in chain)
    require(reservations == held, "Dangling reservation")
    for row in db.execute("SELECT snapshot FROM commits"):
        patch({}, json.loads(row[0]))
    require(
        not db.execute("""SELECT 1 FROM items i LEFT JOIN attempts a ON i.id=a.item
        AND a.ended IS NULL WHERE (i.state='running')<>(a.id IS NOT NULL) OR i.worker<>a.branch
        LIMIT 1""").fetchone(),
        "Invalid running attempt",
    )
    require(
        not db.execute("""SELECT 1 FROM queues q WHERE
        q.total<>(SELECT count(*) FROM items WHERE queue=q.id) OR
        q.completed<>(SELECT count(*) FROM items WHERE queue=q.id AND state='done') OR
        (SELECT count(*) FROM items WHERE queue=q.id AND state='running')>q.capacity
        LIMIT 1""").fetchone(),
        "Invalid queue counts",
    )
    tables = ["projects", "branches", "commits", "tags", "queues", "items", "attempts", "legacy"]
    return dict(
        {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables},
        owners=db.execute("SELECT count(*) FROM branches WHERE active=1").fetchone()[0],
    )


def backup(source, destination):
    with transaction(source) as db, fresh(destination, schema=False) as temp:
        expected = audit(db)
        with closing(sqlite3.connect(temp)) as dest:
            db.backup(dest)
        with transaction(temp) as check:
            require(audit(check) == expected, "Backup mismatch")
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                require(table.isidentifier(), "Invalid table")
                sql = f'SELECT * FROM "{table}" ORDER BY rowid'
                require(
                    list(db.execute(sql)) == list(check.execute(sql)), "Backup content mismatch"
                )
    return expected


def export(db, key):
    one(db, "SELECT key FROM projects WHERE key=?", key)
    tables = ("projects", "branches", "commits", "tags", "legacy", "queues", "items", "attempts")
    data = {}
    for table in tables:
        where = {
            "projects": "key=?",
            "items": "queue IN (SELECT id FROM queues WHERE project=?)",
            "attempts": "branch IN (SELECT id FROM branches WHERE project=?)",
        }.get(table, "project=?")
        data[table] = many(db, f"SELECT * FROM {table} WHERE {where}", key)
    if one(db, "SELECT 1 FROM sqlite_master WHERE type='table' AND name='branch_activity'", optional=True):
        data["branch_activity"] = many(db, """SELECT a.* FROM branch_activity a
            JOIN branches b ON b.id=a.branch WHERE b.project=?""", key)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='lifecycle_events'").fetchone():
        data["lifecycle_events"] = many(db, """SELECT e.* FROM lifecycle_events e
            JOIN branches b ON b.id=e.branch WHERE b.project=? ORDER BY e.seq""", key)
    for b in data["branches"]:
        for k in ("binding", "owner", "active"):
            b.pop(k)
    return data


def import_stack(db, key, state, stack, ownership, primary):
    label = "main" if primary else stack["key"]
    root = create_branch(db, key, label)
    sid = stack["id"]
    frames = {f["id"]: f for f in state["frames"] if f["stack_id"] == sid}
    points = sorted(
        [c for c in state["checkpoints"] if c["stack_id"] == sid], key=lambda c: c["revision"]
    )
    files = [a for a in state["artifacts"] if a["frame_id"] in frames]
    original = dict(
        project=state["projects"][0],
        stack=stack,
        frames=list(frames.values()),
        checkpoints=points,
        artifacts=files,
    )
    db.execute(
        "INSERT INTO legacy VALUES(?,?,?,?)", (key, stack["key"], root["id"], dump(original))
    )
    require(
        json.loads(one(db, "SELECT data FROM legacy WHERE stack=?", stack["key"])["data"])
        == original,
        "Import archive mismatch",
    )
    require(
        [p["revision"] for p in points] == list(range(1, stack["revision"] + 1)), "Revision gap"
    )
    # Historical notes are partial. Do not infer past goals and decisions from today's state.
    for i, c in enumerate(points):
        historical = dict(
            goal="Historical checkpoint · see legacy record",
            done="Historical completion criteria unknown",
            next=c["next_action"] or "Unknown next action",
            step=f"legacy frame {c['frame_id']}",
            result=c["summary"],
        )
        cid = record(
            db,
            root,
            historical,
            c["summary"] or c["event"],
            "legacy-" + c["event"],
            root=i == 0,
            author="unknown",
            agent="legacy",
            created=c["created_at"],
        )
        if c.get("name"):
            tag = stack["key"] + "/" + c["name"]
            db.execute("INSERT INTO tags VALUES(?,?,?)", (key, tag, cid))
        root = branch(db, root["id"])
    # Synthetic recovery snapshots are separate from the historical chain. Only open,
    # explicitly linked frames become detours. The original frame records are retained.
    chain = view(state, stack, False)["path"]
    parent = None
    binding = ownership["binding"] if ownership else None
    for index, frame in enumerate(chain):
        if index:
            root = create_branch(
                db, key, f"{label}/frame-{frame['id']}", parent["id"], parent["tip"]
            )
            db.execute(
                "UPDATE branches SET back=?,saved_rev=?,return_to=? WHERE id=?",
                (parent["id"], parent["revision"], chain[index - 1]["resume_at"], root["id"]),
            )
        data = dict(
            goal=frame["goal"],
            done=frame["done_when"],
            next=frame["resume_at"],
            step=f"legacy frame {frame['id']}",
            artifacts={
                f"legacy-{a['id']}": a for a in files if index == 0 or a["frame_id"] == frame["id"]
            },
        )
        if index == len(chain) - 1:
            data["result"] = points[-1]["summary"]
        record(
            db,
            root,
            data,
            data.get("result") or "Recovered " + frame["goal"],
            "recovery",
            agent="legacy",
            author="unknown",
        )
        if ownership:
            db.execute(
                "UPDATE branches SET owner=?,binding=?,active=? WHERE id=?",
                (ownership["chat"], binding, int(index == len(chain) - 1), root["id"]),
            )
        parent = branch(db, root["id"])
        require(snapshot(db, parent["tip"]) == data, "Snapshot mismatch")
    if stack["status"] != "active":
        require(not ownership, "Inactive stack held")
        db.execute("UPDATE branches SET archived=1 WHERE id=?", (parent["id"],))
    require(
        [r["return_to"] for r in path(db, parent) if r["back"]]
        == [f["resume_at"] for f in reversed(chain[:-1])],
        "Return point mismatch",
    )
    return len(chain)


def rehearse(source, destination):
    """Read an explicit v0 backup. Both source and destination exclude the live path."""
    store = SQLiteStore(ROOT, safe_path(source))
    with store.transaction() as tx:
        registry, owners, states = read_registry(tx, True)
        counts = {
            table: sum(len(s[table]) for s in states.values())
            for table in ("projects", "stacks", "frames", "checkpoints", "artifacts")
        }
        for table, size in counts.items():
            require(
                tx.con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == size,
                "Unmapped legacy record",
            )
    recovered = 0
    with fresh(destination) as temp:
        with transaction(temp, True) as db:
            for base, state in states.items():
                (old,) = state["projects"]
                keys = [label for label, root in registry.items() if Path(root) == base]
                key = keys[0]
                db.execute(
                    "INSERT INTO projects VALUES(?,?,?,?,?)",
                    (key, str(base), old.get("name", base.name), old.get("parent"), old["goal"]),
                )
                for stack in state["stacks"]:
                    recovered += import_stack(
                        db, key, state, stack, owners.get(stack["key"]), stack["key"] == key
                    )
        with transaction(temp) as check:
            report = audit(check)
            require(
                report["legacy"] == counts["stacks"]
                and report["owners"] == len(owners)
                and report["commits"] == counts["checkpoints"] + recovered,
                "Conversion mismatch",
            )
            for label, owner in owners.items():
                active = one(
                    check, "SELECT * FROM branches WHERE active=1 AND owner=?", owner["chat"]
                )
                original = one(check, "SELECT branch FROM legacy WHERE stack=?", label)
                require(
                    path(check, active)[-1]["id"] == original["branch"]
                    and active["binding"] == owner["binding"],
                    "Owner mismatch",
                )
    return dict(input=counts, output=report, recovery_snapshots=recovered)
