"""Private databases, typed snapshots and append-only history."""

import json
import os
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / ".collab/collaboration.db"
SCHEMA = ROOT / "migrations/002_work_history.sql"
MAPS = {"decisions", "steps", "evidence", "constraints", "artifacts", "outcomes"}
LOCAL = {"goal", "done", "next", "step", "blocker", "result", "queue", "return_to"}
FIELDS = LOCAL | MAPS


def uid():
    return uuid4().hex


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(dump(value).encode()).hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)
    return value


def name(value):
    return require(re.fullmatch(r"[\w][\w./-]{0,95}", value), "Invalid name").group()


def one(db, sql, *args, optional=False):
    row = db.execute(sql, args).fetchone()
    if row is None and not optional:
        raise ValueError("No matching record")
    return dict(row) if row else None


def many(db, sql, *args):
    return [dict(row) for row in db.execute(sql, args)]


def safe_path(path, *, existing=False):
    p = Path(path).expanduser().resolve()
    require(
        (existing and p == LIVE.resolve() and p.is_file())
        or (p != LIVE.resolve() and not (p.exists() and LIVE.exists() and p.samefile(LIVE))),
        "Live registry cannot be created or converted here",
    )
    return p


@contextmanager
def transaction(path, write=False):
    uri = safe_path(path, existing=True).as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=3, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA recursive_triggers=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        require(
            db.execute("PRAGMA application_id").fetchone()[0] == 1129071153
            and db.execute("PRAGMA user_version").fetchone()[0] == 2,
            "Expected a Collab 1.0 database",
        )
        with db:
            yield db


@contextmanager
def fresh(path, schema=True):
    """Publish only a completed, private database. Never replace an existing path."""
    dest = safe_path(path)
    require(not dest.exists(), "Destination exists")
    with TemporaryDirectory(dir=dest.parent) as folder:
        tmp = Path(folder) / "new.db"
        tmp.touch(mode=0o600)
        if schema:
            with closing(sqlite3.connect(tmp)) as db:
                db.executescript(SCHEMA.read_text())
        yield tmp
        os.link(tmp, dest)


def locate(db, key=None, cwd=None):
    if key:
        return one(db, "SELECT * FROM projects WHERE key=?", key)
    here = Path(cwd or os.getcwd()).resolve()
    for path in (here, *here.parents):
        match = one(db, "SELECT * FROM projects WHERE root=?", str(path), optional=True)
        if match:
            return match
    raise ValueError("Outside registered projects. Specify a project.")


def branch(db, bid):
    return one(db, "SELECT * FROM branches WHERE id=?", bid)


def current(db, actor):
    return one(db, "SELECT * FROM branches WHERE owner=? AND active=1", actor, optional=True)


def snapshot(db, cid):
    return json.loads(one(db, "SELECT snapshot FROM commits WHERE id=?", cid)["snapshot"])


def patch(base, changes):
    require(isinstance(changes, dict) and set(changes) <= FIELDS, "Unknown snapshot field")
    result = dict(base)
    for k, v in changes.items():
        if k in MAPS:
            require(isinstance(v, dict), f"{k} expects an object keyed by stable IDs")
            items = dict(base.get(k, {}))
            for key, value in v.items():
                require(isinstance(key, str) and key.strip(), "Empty ID")
                if value is None:
                    items.pop(key, None)
                else:
                    if k == "artifacts":
                        require(
                            isinstance(value, dict)
                            and all(
                                isinstance(value.get(field) or "", str)
                                for field in ("actual_uri", "target_uri")
                            ),
                            "Invalid artifact",
                        )
                    items[key] = value
            result[k] = items
        elif v is None:
            result.pop(k, None)
        else:
            require(isinstance(v, str), f"{k} expects text")
            result[k] = v
    for k in ("goal", "done", "next"):
        require(result.get(k, "").strip(), f"Missing {k}")
    return result


def compact(text, length=96):
    text = " ".join(text.split())
    return text if len(text) <= length else text[: length - 1] + "…"


def summary(data, message):
    fields = {
        k: compact(data[k], size)
        for k, size in [("goal", 110), ("next", 150), ("blocker", 100), ("step", 50)]
        if data.get(k)
    }
    fields["result"] = compact(message, 120)
    if any(v.endswith("…") for v in fields.values()) or data.get("blocker"):
        fields["inspect"] = "show"
    return dump(fields)


def create_branch(db, project, label, origin=None, tip=None, bid=None):
    name(label)
    require(
        not one(db, "SELECT 1 FROM tags WHERE project=? AND name=?", project, label, optional=True),
        "Tag name in use",
    )
    bid = bid or uid()
    db.execute(
        "INSERT INTO branches(id,project,name,tip,revision,origin,fork) VALUES(?,?,?,?,1,?,?)",
        (bid, project, label, tip or uid(), origin, tip if origin else None),
    )
    return branch(db, bid)


def record(
    db,
    b,
    data,
    message,
    kind,
    *,
    second=None,
    source=None,
    root=False,
    author="user",
    agent="collab",
    created=None,
):
    require(message.strip(), "Message required")
    data = patch({}, data)
    cid = b["tip"] if root else uid()
    db.execute(
        """INSERT INTO commits(id,project,branch,p1,p2,source,kind,message,author,agent,
                  created,snapshot,summary) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            cid,
            b["project"],
            b["id"],
            None if root else b["tip"],
            second,
            source,
            kind,
            message,
            author,
            agent,
            created or now(),
            dump(data),
            summary(data, message),
        ),
    )
    if not root:
        changed = db.execute(
            """UPDATE branches SET tip=?,revision=revision+1
                                WHERE id=? AND tip=? AND revision=? AND binding IS ?""",
            (cid, b["id"], b["tip"], b["revision"], b["binding"]),
        )
        require(changed.rowcount == 1, "Stale branch")
    return cid


def ancestors(db, cid):
    rows = db.execute(
        """WITH RECURSIVE a(id) AS (
        SELECT ? UNION SELECT c.p1 FROM commits c JOIN a ON a.id=c.id WHERE c.p1 IS NOT NULL
        UNION SELECT c.p2 FROM commits c JOIN a ON a.id=c.id WHERE c.p2 IS NOT NULL)
        SELECT id FROM a""",
        (cid,),
    )
    return {r[0] for r in rows}


def merge_base(db, target, source, explicit=None):
    common = ancestors(db, target) & ancestors(db, source)
    require(common, "Unrelated histories")
    if explicit:
        require(explicit in common, "Invalid base")
        return explicit
    # Every ancestor of a common commit is common. Remove their parents in one pass.
    candidates = common.copy()
    for row in db.execute(
        "SELECT id,p1,p2 FROM commits WHERE project=(SELECT project FROM commits WHERE id=?)", (target,)
    ):
        if row[0] in common:
            candidates.difference_update(row[1:])
    require(len(candidates) == 1, "Multiple merge bases. Specify a reviewed base.")
    return candidates.pop()
