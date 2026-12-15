"""Lifecycle transitions run inside the API's guarded write transaction."""
from .activity import touch
from .positions import details, enter, path, pop, release
from .history import history
from .store import branch, many, now, patch, record, require, snapshot

FINISHED = ("completed", "abandoned")


def states(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='branch_activity'").fetchone():
        return {}
    return dict(db.execute("SELECT branch,lifecycle FROM branch_activity WHERE lifecycle IS NOT NULL"))


def lifecycle(b, metadata):
    return "archived" if b["archived"] else metadata.get(b["id"], "active")


def events(db, bid):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='lifecycle_events'").fetchone():
        return []
    return many(db, """SELECT e.*,p.name AS parent_name FROM lifecycle_events e
        LEFT JOIN branches p ON p.id=e.parent WHERE e.branch=? ORDER BY e.seq DESC""", bid)


def save_event(db, b, action):
    db.execute("""CREATE TABLE IF NOT EXISTS lifecycle_events(
        seq INTEGER PRIMARY KEY, branch TEXT NOT NULL REFERENCES branches(id),
        tip TEXT NOT NULL REFERENCES commits(id), action TEXT NOT NULL,
        created TEXT NOT NULL, parent TEXT REFERENCES branches(id),
        saved_rev INTEGER, return_to TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS lifecycle_by_branch ON lifecycle_events(branch,seq)")
    db.execute("""INSERT INTO lifecycle_events(branch,tip,action,created,parent,saved_rev,return_to)
        VALUES(?,?,?,?,?,?,?)""", (b["id"], b["tip"], action, now(), b["back"],
                                   b["saved_rev"], b["return_to"]))


def check_pending(db, b):
    for sql, reason in [
        ("SELECT name FROM branches WHERE back=?", "Unresolved child"),
        ("SELECT name FROM queues WHERE branch=? AND state!='done'", "Unfinished queue"),
        ("SELECT name FROM items WHERE worker=? AND state='running'", "Running assignment"),
    ]:
        pending = db.execute(sql, (b["id"],)).fetchone()
        if pending:
            raise ValueError(f"{reason}: {pending[0]}")


def complete(db, actor, b, opts, identity):
    check_pending(db, b)
    require(all(p["owner"] == actor and not p["active"] and not p["archived"]
                for p in path(db, b)[1:]), "Broken parent reservation")
    message = opts["message"]
    data = patch(snapshot(db, b["tip"]), opts.get("data", {}))
    data["result"] = opts.get("data", {}).get("result") or message
    for field in ("decisions", "evidence"):
        data.setdefault(field, {})
    cid = record(db, b, data, message, "done", **identity)
    save_event(db, branch(db, b["id"]), "done")
    touch(db, b["id"], "Completed", state="completed")
    if b["back"]:
        pop(db, actor, b)
        touch(db, b["back"], "Returned from completed child")
    else:
        release(db, actor)
    return dict(completed=b["name"], commit=cid, released=b["name"], return_to=b["return_to"])


def reopen(db, actor, dest, current, opts, guard):
    metadata = states(db)
    require(opts.get("expected") == guard(dest), "Stale target. Inspect before reopening.")
    require(not dest["owner"], "Target held. Resolve ownership first.")
    require(dest["archived"] or lifecycle(dest, metadata) == "completed", "Expected completed or archived work")
    saved = next((e for e in events(db, dest["id"]) if e["action"] == "done"
                  and e["tip"] == dest["tip"]), None)
    parent_id = dest["back"] or (saved and saved["parent"])
    if not current:
        require(not opts.get("parent_expected"), "Parent ownership changed. Read status.")
    if current:
        require(current["id"] == parent_id, "Release unrelated work explicitly first")
        require(opts.get("parent_expected") == guard(current), "Stale parent. Read status.")
    parent = None
    if parent_id:
        parent = branch(db, parent_id)
        chain = path(db, parent)
        for p in chain:
            require(p["id"] != dest["id"] and lifecycle(p, metadata) not in (*FINISHED, "archived"),
                    "Reopen the parent first")
            require(p["owner"] == (actor if current else None), "Parent held by another chat")
        if not current:
            enter(db, actor, parent)
        # Capture today's continuation. The completion event retains the old one.
        db.execute("UPDATE branches SET back=NULL,saved_rev=NULL,return_to=NULL WHERE id=?", (dest["id"],))
    db.execute("UPDATE branches SET archived=0 WHERE id=?", (dest["id"],))
    touch(db, dest["id"], "Reopened", state="active", snooze="off")
    enter(db, actor, branch(db, dest["id"]), parent, nested=bool(parent_id))
    restored = branch(db, dest["id"])
    save_event(db, restored, "reopen")
    return dict(reopened=dest["name"], recovery=details(db, restored, actor),
                history=history(db, restored), completion=saved)
