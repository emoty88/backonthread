"""Read-only comparison, reviewed application and ancestry."""

import json
import re

from .store import (
    LOCAL,
    MAPS,
    ancestors,
    branch,
    digest,
    many,
    merge_base,
    one,
    patch,
    record,
    require,
    snapshot,
)


def resolve(db, project, ref):
    ids = [
        r[0]
        for r in db.execute(
            """SELECT tip FROM branches WHERE project=? AND name=?
        UNION ALL SELECT target FROM tags WHERE project=? AND name=?""",
            (project, ref, project, ref),
        )
    ]
    if re.fullmatch("[0-9a-f]{6,32}", ref):
        ids.extend(
            row[0]
            for row in db.execute(
                "SELECT id FROM commits WHERE project=? AND id GLOB ? LIMIT 2", (project, ref + "*")
            )
        )
    require(len(ids) == 1, "Ambiguous or unknown reference")
    return ids[0]


def show(db, cid):
    row = one(db, "SELECT * FROM commits WHERE id=?", cid)
    row["snapshot"] = json.loads(row["snapshot"])
    row.pop("summary")
    row["tags"] = [r[0] for r in db.execute("SELECT name FROM tags WHERE target=?", (cid,))]
    return row


def flat(data):
    fields = {k: v for k, v in data.items() if k in LOCAL}
    for k in MAPS:
        fields.update({k + "." + key: v for key, v in data.get(k, {}).items()})
    return fields


def changes(before, after):
    a, b = flat(before), flat(after)
    return {k: [a.get(k), b.get(k)] for k in sorted(a.keys() | b.keys()) if a.get(k) != b.get(k)}


def unflatten(fields):
    result = {}
    for key, value in fields.items():
        category, dot, rest = key.partition(".")
        if dot:
            result.setdefault(category, {})[rest] = value
        else:
            result[key] = value
    return result


def proposal(db, active, op, opts):
    target = active
    if opts.get("back"):
        require(op == "merge" and active["back"] and not opts.get("ref"), "Expected a nested branch")
        target = branch(db, active["back"])
        require(target["owner"] == active["owner"], "Parent reservation lost")
        source = active["tip"]
    else:
        source = resolve(db, active["project"], opts["ref"])
    old = snapshot(db, target["tip"])
    incoming = show(db, source)
    data = incoming["snapshot"]
    conflicts = {}
    base = None
    included = False
    if op == "restore":
        delta = changes(old, data)
    elif op == "merge":
        included = source in ancestors(db, target["tip"])
        explicit = resolve(db, active["project"], opts["base"]) if opts.get("base") else None
        base = merge_base(db, target["tip"], source, explicit)
        delta = changes(snapshot(db, base), data)
        # Continuation belongs to the destination. Carry the source's result as evidence.
        delta = {k: v for k, v in delta.items() if k.partition(".")[0] in MAPS}
        if not included:
            delta["outcomes." + source] = [None, incoming["message"]]
    else:
        if op == "revert":
            require(source in ancestors(db, target["tip"]), "Revert requires an ancestor")
        base = incoming["p1"]
        prior = snapshot(db, base) if base else {}
        if op == "revert":
            require(base, "Cannot revert a root")
            delta = changes(data, prior)
        else:
            delta = changes(prior, data)
        selected = opts.get("fields") or [k for k in delta if k.partition(".")[0] in MAPS]
        require(selected and set(selected) <= set(delta), "Select changed fields")
        delta = {k: delta[k] for k in selected}
    existing = flat(old)
    values = {}
    for field, (before, after) in delta.items():
        actual = existing.get(field)
        if actual == after:
            continue
        if actual != before:
            conflicts[field] = {"base": before, "target": actual, "source": after}
        values[field] = after
    resolutions = opts.get("resolve", {})
    require(set(resolutions) <= set(conflicts), "Unknown conflict")
    values.update(resolutions)
    updated = patch(old, unflatten(values))
    if opts.get("next"):
        updated = patch(updated, {"next": opts["next"]})
    warnings = []
    if op == "merge":
        if data.get("blocker"):
            warnings.append("Source reports a blocker. Review before accepting.")
        if old.get("constraints") != data.get("constraints"):
            warnings.append("Verify changed constraints and evidence.")
        touched = {key.partition(".")[2] for key in values if key.startswith("decisions.")}
        for decision in sorted(touched):
            if decision in old.get("evidence", {}) and "evidence." + decision not in values:
                warnings.append(f"Recheck evidence for {decision}. The decision changed.")
        for field, value in values.items():
            if (
                field.startswith("artifacts.")
                and isinstance(value, dict)
                and not value.get("version_ref")
            ):
                warnings.append(f"Unversioned artifact {field}. Verify the output.")
        if active["back"] and opts.get("back") and target["revision"] != active["saved_rev"]:
            warnings.append("Parent advanced. Review current continuation.")
    result = dict(
        operation=op,
        target=target["tip"],
        source=source,
        base=base,
        target_branch=target["name"],
        revision=target["revision"],
        already_included=included,
        conflicts=conflicts,
        warnings=warnings,
        pending=sorted(set(conflicts) - set(resolutions)),
        changes=changes(old, updated),
        next=updated["next"],
        source_message=incoming["message"],
        target_next=old["next"],
        reason=opts.get("message", ""),
        back=bool(opts.get("back")),
    )
    result["review"] = digest(result)
    return target, updated, result


def apply_proposal(db, active, op, opts, identity):
    target, data, result = proposal(db, active, op, opts)
    if not opts.get("apply"):
        return result
    require(opts["apply"] == result["review"], "Stale review. Preview again.")
    require(not result["pending"], "Unresolved decisions")
    if not result["already_included"] and (op == "merge" or result["changes"]):
        source = result["source"]
        msg = opts.get("message") or f"{op} {source[:12]}"
        cid = record(
            db,
            target,
            data,
            msg,
            op,
            second=source if op == "merge" else None,
            source=source,
            **identity,
        )
        result["commit"] = cid
    return result


def history(db, b, limit=50, before=None):
    return many(
        db,
        """WITH RECURSIVE a(id) AS (
        SELECT ? UNION SELECT c.p1 FROM commits c JOIN a ON a.id=c.id WHERE c.p1 IS NOT NULL
        UNION SELECT c.p2 FROM commits c JOIN a ON a.id=c.id WHERE c.p2 IS NOT NULL)
        SELECT seq,id,p1,p2,source,kind,message,created,author FROM commits JOIN a USING(id)
        WHERE seq<? ORDER BY seq DESC LIMIT ?""",
        b["tip"],
        before or 2**63 - 1,
        limit,
    )
