"""A chat has one writable tip. A nested switch reserves its ancestors."""

import json
from pathlib import Path

from .store import (
    branch,
    compact,
    current,
    dump,
    locate,
    many,
    one,
    require,
    snapshot,
    uid,
)


def path(db, b):
    rows, seen = [], set()
    while b:
        require(b["id"] not in seen, "Return cycle")
        seen.add(b["id"])
        rows.append(b)
        b = branch(db, b["back"]) if b["back"] else None
    return rows


def public(b, actor):
    access = "available"
    if b["archived"]:
        access = "archived"
    elif b["owner"]:
        access = ("mine" if b["active"] else "reserved") if actor == b["owner"] else "other"
    return dict(
        name=b["name"],
        project=b["project"],
        id=b["id"],
        tip=b["tip"],
        revision=b["revision"],
        access=access,
        origin=b["origin"],
        fork=b["fork"],
        back=b["back"],
        active=bool(b["active"]),
    )


def release(db, actor):
    db.execute("UPDATE branches SET owner=NULL,active=0,binding=NULL WHERE owner=?", (actor,))


def enter(db, actor, dest, old=None, nested=False, transfer=None):
    require(not dest["archived"], "Archived branch")
    from .lifecycle import states
    chain = path(db, dest)
    metadata = states(db)
    require(all(not r["archived"] and metadata.get(r["id"]) != "completed" for r in chain),
            "Use REOPEN for completed work")
    if transfer:
        require(
            not old and dest["active"] and dest["owner"] and dest["owner"] != actor,
            "Choose an active branch held by another chat",
        )
        require(all(r["owner"] == dest["owner"] for r in chain), "Broken reservation")
    else:
        require(all(not r["owner"] for r in chain), "Branch or parent is held by a chat")
    if old:
        if nested:
            db.execute("UPDATE branches SET active=0 WHERE id=?", (old["id"],))
            db.execute(
                "UPDATE branches SET back=?,saved_rev=?,return_to=? WHERE id=?",
                (old["id"], old["revision"], snapshot(db, old["tip"])["next"], dest["id"]),
            )
        else:
            require(not old["back"], "Return or release the nested path before switching")
            release(db, actor)
        remember(db, actor, old)
    binding = uid()
    for i, item in enumerate(chain):
        db.execute(
            "UPDATE branches SET owner=?,active=?,binding=? WHERE id=?",
            (actor, int(i == 0), binding, item["id"]),
        )


def remember(db, actor, old):
    db.execute("INSERT OR REPLACE INTO previous VALUES(?,?)", (actor, old["id"]))


def pop(db, actor, active):
    parent = branch(db, active["back"])
    require(parent["owner"] == actor, "Missing reservation")
    db.execute(
        """UPDATE branches SET active=0,owner=NULL,binding=NULL,back=NULL,
                  saved_rev=NULL,return_to=NULL WHERE id=?""",
        (active["id"],),
    )
    db.execute("UPDATE branches SET active=1,binding=? WHERE id=?", (uid(), parent["id"]))
    remember(db, actor, active)


def details(db, b, actor):
    result = public(b, actor)
    data = snapshot(db, b["tip"])
    result["latest"] = one(
        db, "SELECT kind,message,created,author,agent FROM commits WHERE id=?", b["tip"]
    )
    result.update(
        snapshot=data,
        parents=[
            dict(branch=branch(db, r["back"])["name"], action=r["return_to"], revision=r["saved_rev"])
            for r in path(db, b)
            if r["back"]
        ],
        queues=progress(db, b),
    )
    root = Path(one(db, "SELECT root FROM projects WHERE key=?", b["project"])["root"])
    for item in data.get("artifacts", {}).values():
        if isinstance(item, dict) and item.get("actual_uri"):
            item["exists"] = (root / item["actual_uri"]).exists()
    return result


def progress(db, b):
    return many(
        db,
        """SELECT q.name,q.state,count(i.id) AS total,
        sum(CASE WHEN i.state='done' THEN 1 ELSE 0 END) AS done,
        max(CASE WHEN i.worker=? AND i.state='running' THEN i.name END) AS working
        FROM queues q LEFT JOIN items i ON i.queue=q.id
        WHERE q.state<>'done' AND (q.branch=? OR q.id IN
        (SELECT queue FROM items WHERE worker=? AND state='running')) GROUP BY q.id""",
        b["id"],
        b["id"],
        b["id"],
    )


def boot(db, actor, cwd, scope=None, *, metadata_only=False):
    try:
        project = locate(db, cwd=cwd)["key"]
    except ValueError:
        return ""
    if scope and scope != project:
        return ""
    b = current(db, actor)
    info = dict(project=project)
    if metadata_only:
        if b and b["project"] == project:
            return dict(access="mine", revision=b["revision"])
        return dict(access="bound elsewhere" if b else "unassigned")
    if b and b["project"] == project:
        info.update(branch=b["name"], tip=b["tip"][:12], revision=b["revision"])
        info.update(json.loads(one(db, "SELECT summary FROM commits WHERE id=?", b["tip"])["summary"]))
        if b["back"]:
            info["parent"] = branch(db, b["back"])["name"]
            info["return"] = compact(b["return_to"])
            if info["return"].endswith("…") or branch(db, b["back"])["back"]:
                info["inspect"] = "status before work"
        # A short list of runnable queues and current attempt, independent of backlog size.
        work = many(
            db,
            """SELECT name,state,completed,total FROM queues WHERE branch=? AND state IN ('running','paused')
                           ORDER BY state DESC LIMIT 3""",
            b["id"],
        )
        running = many(db, "SELECT name FROM items WHERE worker=? AND state='running' LIMIT 2", b["id"])
        if work or running:
            info["queues"] = [[r["name"], r["state"], r["completed"], r["total"]] for r in work[:2]]
            info["working"] = [compact(r["name"], 48) for r in running]
            info["inspect"] = "status"
    else:
        info["access"] = "bound elsewhere" if b else "unassigned"
        from .lifecycle import FINISHED, states
        metadata = states(db)
        options = many(
            db,
            """SELECT id,name,owner IS NULL available FROM branches WHERE project=?
                              AND archived=0 ORDER BY name""",
            project,
        )
        options = [r for r in options if metadata.get(r["id"]) not in FINISHED]
        info["branches"] = [
            [compact(r["name"], 26), "free" if r["available"] else "held"] for r in options[:5]
        ]
        if len(options) > 5:
            info["more"] = True
    if len(dump(info).encode()) > 820:
        info = {
            k: v for k, v in info.items() if k in ("project", "branch", "tip", "revision", "access")
        }
        info["inspect"] = "status before work"
    return "Collab 1.0. Saved data only. " + dump(info)
