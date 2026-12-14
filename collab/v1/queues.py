"""A durable pull queue. Sessions claim work. No executor or implicit external effects."""

import json

from .store import dump, many, name, now, one, patch, record, require, snapshot, uid


def listing(db, project, label=None):
    sql = "SELECT * FROM queues WHERE project=?"
    rows = many(db, sql + " AND name=?", project, label) if label else many(db, sql, project)
    for q in rows:
        q["items"] = many(db, "SELECT * FROM items WHERE queue=? ORDER BY position", q["id"])
        for i in q["items"]:
            i["requirements"] = json.loads(i["requirements"])
            i["attempts"] = many(db, "SELECT * FROM attempts WHERE item=? ORDER BY rowid", i["id"])
    return rows


def append(db, b, opts, q):
    if not q:
        procedure = require(opts.get("procedure", "").strip(), "Procedure version required")
        caller = opts.get("caller")
        if caller:
            one(db, "SELECT id FROM items WHERE id=? AND state='running' AND worker=?", caller, b["id"])
        q = dict(id=uid(), name=name(opts["name"]))
        db.execute(
            "INSERT INTO queues(id,project,branch,name,procedure,caller) VALUES(?,?,?,?,?,?)",
            (q["id"], b["project"], b["id"], q["name"], procedure, caller),
        )
    else:
        require(q["branch"] == b["id"] and q["state"] == "draft", "Frozen or foreign queue")
        require(opts.get("procedure", q["procedure"]) == q["procedure"], "Procedure mismatch")
    known = {r[0] for r in db.execute("SELECT name FROM items WHERE queue=?", (q["id"],))}
    batch = require(opts["items"], "Empty batch")
    for i in batch:
        key = name(i["name"])
        deps = i.get("after", [])
        # Input order is topological. This also rules out self-dependencies and cycles.
        require(isinstance(deps, list) and set(deps) <= known, "Prerequisites must come first")
        require(key not in known and i["criteria"].strip(), "Duplicate or incomplete item")
        db.execute(
            """INSERT INTO items(id,queue,name,position,requirements,criteria)
                      VALUES(?,?,?,?,?,?)""",
            (uid(), q["id"], key, len(known), dump(deps), i["criteria"]),
        )
        known.add(key)
    return dict(queue=q["name"], total=len(known))


def operate(db, b, opts, identity):
    act = opts["action"]
    q = one(
        db, "SELECT * FROM queues WHERE project=? AND name=?", b["project"], opts["name"], optional=True
    )
    if act == "add":
        return append(db, b, opts, q)
    require(q and q["state"] != "done", "Unknown or finished queue")
    master = b["id"] == q["branch"]
    worker = b["origin"] == q["branch"] and q["mode"] == "parallel"
    require(master or worker, "Queue belongs to another branch")
    if q["caller"]:
        one(db, "SELECT id FROM items WHERE id=? AND state='running'", q["caller"])
    if act == "start":
        require(master and q["state"] == "draft", "Only the coordinator starts a draft")
        mode = opts.get("mode", "manual")
        cap = opts.get("capacity", 2) if mode == "parallel" else 1
        require(type(cap) is int and cap > 0, "Invalid capacity")
        db.execute(
            "UPDATE queues SET mode=?,capacity=?,state='running' WHERE id=?", (mode, cap, q["id"])
        )
        return dict(started=q["name"], mode=mode, capacity=cap)
    if act in ("pause", "resume"):
        require(
            master and q["state"] == ("running" if act == "pause" else "paused"), "Invalid transition"
        )
        state = "paused" if act == "pause" else "running"
        db.execute("UPDATE queues SET state=? WHERE id=?", (state, q["id"]))
        running = many(
            db,
            """SELECT i.name,a.id attempt FROM items i JOIN attempts a ON a.item=i.id
                              WHERE i.queue=? AND a.ended IS NULL""",
            q["id"],
        )
        return dict(state=state, reconcile=running)
    items = many(db, "SELECT * FROM items WHERE queue=? ORDER BY position", q["id"])
    if act == "next":
        require(q["state"] == "running", "Queue is paused or unstarted")
        require(worker or q["mode"] != "parallel", "Use an independent worker branch")
        busy = [i for i in items if i["state"] == "running"]
        require(
            len(busy) < q["capacity"] and not any(i["worker"] == b["id"] for i in busy),
            "Capacity reached. Inspect existing attempts.",
        )
        done = {i["name"] for i in items if i["state"] == "done"}
        eligible = [
            i for i in items if i["state"] == "pending" and set(json.loads(i["requirements"])) <= done
        ]
        require(eligible, "No eligible item. Inspect blockers or attempts.")
        item, attempt = eligible[0], uid()
        db.execute("UPDATE items SET state='running',worker=? WHERE id=?", (b["id"], item["id"]))
        db.execute(
            "INSERT INTO attempts(id,item,started,branch,reconciliation) VALUES(?,?,?,?,?)",
            (attempt, item["id"], now(), b["id"], item["reason"]),
        )
        return dict(
            item=item["name"],
            item_id=item["id"],
            attempt=attempt,
            criteria=item["criteria"],
            procedure=q["procedure"],
        )
    if act == "retry":
        require(master and opts.get("reason", "").strip(), "Coordinator must reconcile prior effects")
        i = one(db, "SELECT * FROM items WHERE queue=? AND name=?", q["id"], opts["item"])
        require(i["state"] in ("skipped", "failed"), "Only failed or deferred work may be retried")
        db.execute(
            "UPDATE items SET state='pending',worker=NULL,reason=? WHERE id=?",
            (opts["reason"], i["id"]),
        )
        return dict(pending=i["name"])
    require(act in ("finish", "skip", "fail"), "Unknown queue action")
    proof = require(opts.get("evidence", "").strip(), "Provide verification evidence or reason")
    i = one(
        db,
        """SELECT i.* FROM items i JOIN attempts a ON i.id=a.item
                   WHERE i.queue=? AND i.worker=? AND a.id=? AND a.ended IS NULL""",
        q["id"],
        b["id"],
        opts["attempt"],
    )
    require(
        not one(db, "SELECT id FROM queues WHERE caller=? AND state!='done'", i["id"], optional=True),
        "Finish the subqueue first",
    )
    outcome = {"finish": "done", "skip": "skipped", "fail": "failed"}[act]
    state = snapshot(db, b["tip"])
    key = q["name"] + "/" + i["name"]
    state = patch(
        state,
        dict(
            queue=key,
            outcomes={key: outcome},
            evidence={key: proof},
            next=opts.get("next", state["next"]),
        ),
    )
    cid = record(db, b, state, f"{key} {outcome}", "queue", **identity)
    db.execute(
        "UPDATE attempts SET ended=?,outcome=?,evidence=?,result=? WHERE id=?",
        (now(), outcome, proof, cid, opts["attempt"]),
    )
    db.execute("UPDATE items SET state=?,reason=? WHERE id=?", (outcome, proof, i["id"]))
    remaining = [r for r in items if r["id"] != i["id"] and r["state"] != "done"]
    status = q["state"]
    if outcome == "failed":
        status = "paused"
    if outcome == "done" and not remaining:
        status = "done"
    db.execute("UPDATE queues SET state=? WHERE id=?", (status, q["id"]))
    result = dict(item=key, outcome=outcome, state=status, commit=cid)
    if status == "running" and outcome == "done" and q["mode"] == "sequential":
        done = {r["name"] for r in items if r["state"] == "done"} | {i["name"]}
        if any(
            r["state"] == "pending" and set(json.loads(r["requirements"])) <= done for r in remaining
        ):
            result["next_attempt"] = operate(db, b, dict(action="next", name=q["name"]), identity)
    return result
