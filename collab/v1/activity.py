"""On-demand stack review. Only explicit navigation and edits update activity."""
from datetime import datetime, timezone
import json
from pathlib import Path

from .positions import public
from .store import now, require

LEVELS = ("recent", "quiet", "idle", "stale", "dormant", "long inactive")
DEFAULTS = dict(zip(LEVELS[1:], (1, 3, 7, 14, 30)))
STATES = ("active", "paused", "blocked", "completed", "abandoned")


def instant(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo:
            return dt.astimezone(timezone.utc)
    except (AttributeError, ValueError, OverflowError):
        pass
    return None


def thresholds(config, key):
    require(isinstance(config, dict) and config.keys() <= {"days", "projects"}, "Invalid review configuration")
    projects = config.get("projects", {})
    require(isinstance(projects, dict), "Expected project overrides")
    limits = DEFAULTS.copy()
    for overrides in (config.get("days", {}), projects.get(key, {})):
        require(isinstance(overrides, dict) and overrides.keys() <= DEFAULTS.keys(),
                "Unknown review threshold")
        limits.update(overrides)
    values = list(limits.values())
    require(all(type(v) is int and v > 0 for v in values) and values == sorted(set(values)),
            "Review thresholds must be strictly increasing positive days")
    return values


def touch(db, bid, event, *, state=None, snooze=None):
    """Use the caller's guarded transaction. Older v2 stores need no read-time migration."""
    require(state is None or state in STATES, "Unknown lifecycle")
    require(snooze in (None, "off") or instant(snooze), "Use an ISO timestamp with timezone or off")
    db.execute("""CREATE TABLE IF NOT EXISTS branch_activity(
        branch TEXT PRIMARY KEY REFERENCES branches(id), touched TEXT NOT NULL,
        event TEXT NOT NULL, lifecycle TEXT, snooze_until TEXT)""")
    db.execute("""INSERT INTO branch_activity VALUES(?,?,?,?,?)
        ON CONFLICT(branch) DO UPDATE SET touched=excluded.touched,event=excluded.event,
        lifecycle=coalesce(excluded.lifecycle,branch_activity.lifecycle),
        snooze_until=coalesce(excluded.snooze_until,branch_activity.snooze_until)""",
        (bid, now(), event, state, snooze))


def suggestion(row):
    state, level = row["lifecycle"], row["activity"]
    if row["snoozed"]:
        return False, "Snoozed until " + row["snooze_until"]
    if state in ("paused", "completed", "abandoned", "archived"):
        return False, "No reminder while " + state + "."
    if state == "blocked":
        return True, "Check the blocker before resuming."
    if row["child"]:
        return False, "Review the open child task first."
    if level == "unknown":
        return True, "Verify the activity timestamp."
    if level in ("recent", "quiet"):
        return False, "No action needed."
    if level == "idle":
        return False, "Check the next step when you return."
    if level == "long inactive" and row["can_archive"]:
        return True, "Review for archiving if the work is finished."
    if level in ("dormant", "long inactive") and row["access"] in ("mine", "other"):
        return True, "Confirm whether the owning chat still needs this stack before release."
    return True, "Review the next step and decide whether to resume or pause."


def review(db, actor, project, *, config=None, as_of=None, visibility=None):
    """Read one tip per stack, plus optional branch-local events. Never read chat transcripts."""
    clock = as_of or datetime.now(timezone.utc)
    if config is None:
        file = Path(db.execute("PRAGMA database_list").fetchone()[2]).parent / "review.json"
        config = json.loads(file.read_text()) if file.is_file() else {}
    extra = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='branch_activity'").fetchone():
        extra = {r["branch"]: r for r in db.execute("SELECT a.* FROM branch_activity a JOIN branches b "
                 "ON a.branch=b.id WHERE (? IS NULL OR b.project=?)",(project, project))}
    rows = {}
    times = {}
    limits = {}
    for b in db.execute("""SELECT b.*, c.created, c.kind, c.p1, c.message, c.branch AS source,
              json_extract(c.snapshot,'$.goal') AS goal, json_extract(c.snapshot,'$.next') AS next,
              json_extract(c.snapshot,'$.blocker') AS blocker,
              EXISTS(SELECT 1 FROM queues WHERE branch=b.id AND state!='done') OR
              EXISTS(SELECT 1 FROM items WHERE worker=b.id AND state='running') AS pending
            FROM branches b JOIN commits c ON c.id=b.tip
            WHERE (? IS NULL OR b.project=?)""", (project, project)):
        key, bid = b["project"], b["id"]
        if key not in limits:
            limits[key] = thresholds(config, key)
        event = dict(extra.get(bid, {}))
        state = event.get("lifecycle") or "active"
        if b["archived"]:
            state = "archived"
        if b["blocker"] and state == "active":
            state = "blocked"
        until = instant(event.get("snooze_until"))
        # A fork can share its ancestor's tip. That timestamp belongs to the ancestor.
        last = instant(b["created"]) if b["source"] == bid else None
        reason = "Checkpoint"
        if b["kind"] == "recovery" and b["source"] == bid:
            # Imported snapshots were timestamped at conversion, not when work happened.
            point = b
            while point and point["kind"] == "recovery":
                point = db.execute("SELECT created,kind,p1 FROM commits WHERE id=?",
                                   (point["p1"],)).fetchone()
            last = instant(point["created"]) if point else None
            reason = "Historical checkpoint"
        touched = instant(event.get("touched"))
        if touched and touched <= clock and (not last or last > clock or touched > last):
            last, reason = touched, event["event"]
        times[bid] = last
        rows[bid] = dict(project=key, branch=b["name"], revision=b["revision"],
            access=public(b, actor)["access"], lifecycle=state, child=False,
            snoozed=bool(until and until > clock), snooze_until=until.isoformat() if until else None,
            goal=b["goal"], next=b["next"], blocker=b["blocker"], checkpoint=b["message"],
            source=reason, parent=b["back"], can_archive=not (b["owner"] or b["back"]
                or b["name"] == "main" or b["pending"]))
    # Only open return paths count. Independent forks never refresh their origin.
    for bid, row in rows.items():
        parent = row["parent"]
        seen = {bid}
        while parent in rows and parent not in seen:
            seen.add(parent)
            ancestor = rows[parent]
            ancestor.update(child=True, can_archive=False)
            if times[bid] and times[bid] <= clock and (not times[parent] or times[parent] > clock or times[bid] > times[parent]):
                times[parent] = times[bid]
                ancestor["source"] = "Child task · " + row["branch"]
            parent = ancestor["parent"]
    for bid, row in rows.items():
        last = times[bid]
        days = (clock-last).days if last and last <= clock else None
        level = LEVELS[sum(days >= d for d in limits[row["project"]])] if days is not None else "unknown"
        row.update(activity=level, days=days, last_activity=last.isoformat() if last else None)
        row["age"] = "Unknown" if days is None else ("< 1 day" if not days else f"{days}d ago")
        row["attention"], row["suggestion"] = suggestion(row)
        del row["parent"], row["can_archive"]
    counts = visibility_counts(r["lifecycle"] for r in rows.values())
    visible = (r for r in rows.values() if matches(r["lifecycle"], visibility))
    ordered = sorted(visible, key=lambda r: (not r["attention"], -(r["days"] or 0),
                                                   r["project"], r["branch"]))
    return dict(project=project, as_of=clock.isoformat(), rows=ordered, counts=counts,
                attention=sum(r["attention"] for r in ordered))


def matches(state, visibility):
    if visibility is None:
        return state != "archived"  # Compatibility for internal activity reports.
    group = "archived" if state == "archived" else (
        "completed" if state in ("completed", "abandoned") else "active")
    return visibility in ("all", group)


def visibility_counts(states):
    values = list(states)
    return {key: sum(matches(state, key) for state in values)
            for key in ("active", "completed", "archived", "all")}
