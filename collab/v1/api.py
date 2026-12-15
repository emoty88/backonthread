"""One transaction per request. All inspection is read-only, including merge previews."""

import json
from pathlib import Path

from . import queues, lifecycle
from .activity import review, touch
from .history import apply_proposal, changes, history, resolve, show
from .positions import boot, details, enter, pop, public, release
from .store import (
    ROOT,
    branch,
    create_branch,
    current,
    digest,
    dump,
    fresh,
    locate,
    many,
    name,
    one,
    patch,
    record,
    require,
    safe_path,
    snapshot,
    transaction,
    uid,
)

PROPOSALS = {"merge", "cherry-pick", "revert", "restore"}
MUTATIONS = {"done", "reopen", "init", "new", "switch", "commit", "tag", "handoff", "release", "archive"}


def guard(b):
    return digest([b[k] for k in ("id", "tip", "revision", "binding", "active", "archived")])


def run(path, actor, op, project=None, **opts):
    path = safe_path(path, existing=True)
    if op == "init" and not path.exists():
        with fresh(path) as tmp:
            return run(tmp, actor, op, project, **opts)
    write = (
        op in MUTATIONS
        or (op in PROPOSALS and opts.get("apply"))
        or (op == "branch" and opts.get("name"))
        or (op == "queue" and opts.get("action"))
    )
    with transaction(path, bool(write)) as db:
        if not write:
            return dispatch(db, actor, op, project, opts)
        require(actor, "A stable session identity is required")
        operation = opts.get("operation") or uid()
        fingerprint = digest([op, project, opts, str(Path.cwd()) if not project else None])
        previous = one(db, "SELECT * FROM receipts WHERE operation=?", operation, optional=True)
        if previous:
            require(
                previous["actor"] == actor and previous["fingerprint"] == fingerprint,
                "Operation ID reused for a different request",
            )
            return json.loads(previous["result"])
        result = dispatch(db, actor, op, project, opts)
        result["operation_id"] = operation
        b = current(db, actor)
        if b:
            if op in ("switch", "handoff"):
                touch(db, b["id"], "Handoff" if op == "handoff" else "Entered task")
            elif op == "queue":
                touch(db, b["id"], "Queue · " + opts["action"])
            elif op == "commit" and ("lifecycle" in opts or "snooze_until" in opts):
                touch(db, b["id"], "Checkpoint", state=opts.get("lifecycle"),
                      snooze=opts.get("snooze_until"))
            result.update(current=b["name"], guard=guard(b), tip=b["tip"], revision=b["revision"])
        db.execute(
            "INSERT INTO receipts VALUES(?,?,?,?)", (operation, actor, fingerprint, dump(result))
        )
        return result


def independent_root(db, key, label, initial, identity):
    data = patch({}, initial)
    require(not one(db, "SELECT 1 FROM branches WHERE project=? AND name=?",
                    key, label, optional=True), "Branch name already in use")
    dest = create_branch(db, key, label)
    record(db, dest, data, data["goal"], "init", root=True, **identity)
    return dest


def dispatch(db, actor, op, project, opts):
    b = current(db, actor)
    identity = dict(author=opts.get("author", "user"), agent=opts.get("agent", "collab"))
    if op == "init":
        root = Path(opts["root"]).resolve(strict=True)
        require(root.is_dir(), "Project root must be a directory")
        label = name(project)
        match = one(db, "SELECT * FROM projects WHERE root=?", str(root), optional=True)
        if match:
            require(match["key"] == label, "Root already registered")
            return dict(existing=label)
        data = patch({}, opts["data"])
        parent = opts.get("parent")
        if parent:
            one(db, "SELECT key FROM projects WHERE key=?", parent)
        db.execute(
            "INSERT INTO projects VALUES(?,?,?,?,?)",
            (label, str(root), opts.get("title", root.name), parent, data["goal"]),
        )
        main = create_branch(db, label, "main")
        record(db, main, data, data["goal"], "init", root=True, **identity)
        return dict(created=label, main=main["tip"])
    if op == "boot":
        return boot(db, actor, opts["cwd"], project)
    if op == "projects":
        rows = many(db, "SELECT * FROM projects ORDER BY key")
        if opts.get("tree"):
            groups = {row["key"]: dict(row, children=[]) for row in rows}
            for row in groups.values():
                if row["parent"] in groups:
                    groups[row["parent"]]["children"].append(row)
            return [row for row in groups.values() if row["parent"] not in groups]
        return rows
    if op == "receipt":
        return json.loads(
            one(db, "SELECT result FROM receipts WHERE actor=? AND operation=?", actor, opts["ref"])[
                "result"
            ]
        )
    if op == "components":
        registry = ROOT / ".collab/components.json"
        return json.loads(registry.read_text()) if registry.is_file() else []
    if op in ("graph", "branch") and opts.get("all") and not opts.get("name"):
        if op == "graph":
            from .views import graph

            return [
                graph(db, r[0], actor, opts)
                for r in db.execute("SELECT key FROM projects ORDER BY key")
            ]
        metadata = lifecycle.states(db)
        return [dict(public(r, actor), lifecycle=lifecycle.lifecycle(r, metadata))
                for r in db.execute("SELECT * FROM branches ORDER BY project,name")]
    if op == "review":
        scope = None if opts.get("all") else locate(db, project, opts.get("cwd"))["key"]
        return review(db, actor, scope, visibility=opts.get("visibility", "active"))
    here = locate(db, project, opts.get("cwd"))
    key = here["key"]
    ref = opts.get("ref")
    scoped = b if b and b["project"] == key else None
    if op == "legacy":
        return [json.loads(r[0]) for r in db.execute("SELECT data FROM legacy WHERE project=?", (key,))]
    if op == "roadmap":
        path = Path(here["root"]) / "ROADMAP.md"
        return dict(
            project=here,
            milestones=path.read_text() if path.is_file() else "",
            queues=queues.listing(db, key),
        )
    if op == "graph":
        from .views import graph

        return graph(db, key, actor, opts)
    if op == "queue" and not opts.get("action"):
        return queues.listing(db, key, opts.get("name"))
    if op == "branch" and not opts.get("name"):
        metadata = lifecycle.states(db)
        return [
            dict(public(r, actor), lifecycle=lifecycle.lifecycle(r, metadata))
            for r in db.execute("SELECT * FROM branches WHERE project=? ORDER BY name", (key,))
        ]
    if op == "show" or (op == "status" and ref):
        cid = resolve(db, key, ref) if ref else require(scoped, "Choose a branch")["tip"]
        return show(db, cid)
    if op == "status":
        if not scoped:
            return dict(
                project=key,
                access="unassigned" if not b else "bound elsewhere",
                branches=[r for r in dispatch(db, actor, "branch", key, {})
                          if r["lifecycle"] not in (*lifecycle.FINISHED, "archived")],
            )
        return dict(details(db, b, actor), guard=guard(b), lifecycle=lifecycle.lifecycle(b, lifecycle.states(db)))
    if op == "log":
        head = {"tip": resolve(db, key, ref)} if ref else require(scoped, "Choose a branch")
        return history(db, head, opts.get("limit", 50), opts.get("before"))
    if op == "artifacts":
        rows = many(db, "SELECT * FROM branches WHERE project=?", key)
        return {r["name"]: details(db, r, actor)["snapshot"].get("artifacts", {}) for r in rows}
    if op == "diff":
        left = resolve(db, key, ref)
        right = (
            resolve(db, key, opts["to"])
            if opts.get("to")
            else require(scoped, "Choose a target")["tip"]
        )
        return changes(snapshot(db, left), snapshot(db, right))
    if op in ("switch", "handoff") and not opts.get("create") and ref != "-":
        dest = one(db, "SELECT * FROM branches WHERE project=? AND name=?", key, ref)
        if op == "handoff":
            require(
                opts.get("expected") == guard(dest),
                "Verify current holder and revision before transfer",
            )
        elif b:
            require(b["project"] == key, "Release your other project first")
            require(opts.get("expected") == guard(b), "Stale session. Read status.")
        elif opts.get("expected"):
            raise ValueError("Ownership changed. Read status before switching.")
        enter(db, actor, dest, b, transfer=op == "handoff")
        return dict(entered=dest["name"])
    if op in ("inspect", "reopen"):
        dest = one(db, "SELECT * FROM branches WHERE project=? AND name=?", key, ref)
        if op == "reopen":
            return lifecycle.reopen(db, actor, dest, b, opts, guard)
        return dict(public(dest, actor), guard=guard(dest), events=lifecycle.events(db, dest["id"]),
                    lifecycle=lifecycle.lifecycle(dest, lifecycle.states(db)))
    if op == "new":
        require(not b, "This chat already owns a stack. Release it explicitly before NEW.")
        require(not opts.get("expected"), "Ownership changed. Read status before NEW.")
        label = opts["name"]
        initial = opts.get("data", dict(goal=label, done="To be defined",
                                        next="Define the outcome and completion criteria"))
        dest = independent_root(db, key, label, initial, identity)
        enter(db, actor, dest)
        return dict(created=label, entered=label)
    require(scoped, "Switch to a branch in this project first")
    if op in PROPOSALS and not opts.get("apply"):
        return apply_proposal(db, b, op, opts, identity)
    require(opts.get("expected") == guard(b), "Stale or missing session guard. Read status.")
    if op == "done":
        return lifecycle.complete(db, actor, b, opts, identity)
    if op == "release":
        release(db, actor)
        return dict(released=b["name"])
    if op == "switch" and ref == "-":
        if b["back"]:
            pop(db, actor, b)
        else:
            dest = branch(db, one(db, "SELECT branch FROM previous WHERE actor=?", actor)["branch"])
            require(dest["project"] == key, "Previous branch is in another project")
            enter(db, actor, dest, b)
        return dict(left=b["name"])
    if op in ("branch", "switch"):
        label = opts["name"] if op == "branch" else opts["create"]
        if opts.get("orphan"):
            require(op == "branch" and not opts.get("start"), "Orphan needs an independent root")
            dest = independent_root(db, key, label, opts["data"], identity)
        else:
            start = opts.get("start")
            cid = resolve(db, key, start) if start else b["tip"]
            origin = b["id"]
            if start:
                named = one(
                    db, "SELECT id FROM branches WHERE project=? AND name=?", key, start, optional=True
                )
                origin = named["id"] if named else show(db, cid)["branch"]
            dest = create_branch(db, key, label, origin, cid)
            if op == "branch":
                touch(db, dest["id"], "Created branch")
        if op == "switch":
            enter(db, actor, dest, b, nested=True)
        return dict(created=label, fork=dest["fork"])
    if op == "commit":
        if opts.get("lifecycle") == "completed":
            lifecycle.check_pending(db, b)
        data = patch(snapshot(db, b["tip"]), opts.get("data", {}))
        return dict(commit=record(db, b, data, opts["message"], "commit", **identity))
    if op == "tag":
        label = name(opts["name"])
        require(
            not one(db, "SELECT 1 FROM branches WHERE project=? AND name=?", key, label, optional=True),
            "Branch name in use",
        )
        cid = resolve(db, key, ref) if ref else b["tip"]
        db.execute("INSERT INTO tags VALUES(?,?,?)", (key, label, cid))
        return dict(tag=label, target=cid)
    if op == "archive":
        dest = one(db, "SELECT * FROM branches WHERE project=? AND name=?", key, ref)
        require(not dest["owner"] and ref != "main" and not dest["back"], "Cannot archive this branch")
        lifecycle.check_pending(db, dest)
        lifecycle.save_event(db, dest, "archive")
        db.execute("UPDATE branches SET archived=1 WHERE id=?", (dest["id"],))
        return dict(archived=ref)
    if op in PROPOSALS:
        result = apply_proposal(db, b, op, opts, identity)
        if opts.get("back"):
            pop(db, actor, b)
        return result
    if op == "queue":
        return queues.operate(db, b, opts, identity)
    raise ValueError("Unknown operation")
