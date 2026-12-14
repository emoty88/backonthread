"""One-time local upgrade. Only promote a fresh conversion of the locked source."""

import sqlite3
from contextlib import closing
from pathlib import Path

from ..migrate import audit as old_audit, copy_verified
from ..sqlite_store import SQLiteStore, TABLES
from .positions import boot
from .rehearsal import audit, backup, rehearse
from .store import SCHEMA, require, transaction


def rows(db, table):
    require(table.isidentifier(), "Unexpected table name")
    return list(db.execute(f'SELECT * FROM "{table}" ORDER BY rowid'))


def tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def install(db, original, candidate, report):
    """The caller holds an exclusive SQLite transaction through final readback."""
    legacy = set(TABLES) | {"ownership"}
    extras = tables(original) - legacy
    require(extras <= {"monitor_events"}, "Unexpected source tables")
    require(db.execute("PRAGMA user_version").fetchone()[0] == 1, "Expected legacy schema")
    schema = "SELECT type,name,sql FROM sqlite_master ORDER BY type,name"
    require(list(db.execute(schema)) == list(original.execute(schema)), "Source schema changed")
    for table in legacy | extras:
        require(rows(db, table) == rows(original, table), f"Source changed in {table}")

    for table in ("ownership", "artifacts", "checkpoints", "frames", "stacks", "projects"):
        db.execute(f"DROP TABLE {table}")
    # executescript implicitly commits. Keep DDL, data, metadata and checks atomic.
    statement = ""
    for line in SCHEMA.read_text().splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    require(not statement.strip() and db.in_transaction, "Incomplete schema")
    require(tables(db) == tables(candidate) | extras, "Unexpected target schema")
    for table in sorted(tables(candidate)):
        data = rows(candidate, table)
        if data:
            params = ",".join("?" for _ in data[0])
            db.executemany(f'INSERT INTO "{table}" VALUES ({params})', data)
    for table in tables(db):
        source = original if table in extras else candidate
        require(rows(db, table) == rows(source, table), f"Content mismatch in {table}")
    require(audit(db) == report["output"], "Converted registry audit failed")
    for key, root in db.execute("SELECT key,root FROM projects"):
        require(boot(db, None, root, key), f"Startup failed for {key}")
    for actor, key, root in db.execute(
        "SELECT b.owner,p.key,p.root FROM branches b JOIN projects p ON b.project=p.key WHERE b.active"
    ):
        require('"tip":' in boot(db, actor, root, key), f"Owner recovery failed for {key}")


def upgrade(root, directory, expected_keys):
    root = Path(root).resolve()
    live = root / ".collab/collaboration.db"
    require(live.is_file() and not live.is_symlink() and live.stat().st_nlink == 1, "Unsafe source")
    directory = Path(directory)
    directory.mkdir(mode=0o700)
    original = directory / "before.db"
    converted = directory / "converted.db"
    copy_verified(root, live, original)
    prior = old_audit(SQLiteStore(root, original))
    copy_verified(root, original, directory / "rollback-test.db")
    require(
        old_audit(SQLiteStore(root, directory / "rollback-test.db")) == prior, "Rollback failed"
    )
    report = rehearse(original, converted)
    backup(converted, directory / "restore-test.db")
    with SQLiteStore(root, original).transaction() as old, transaction(converted) as new:
        require(
            dict(new.execute("SELECT key,root FROM projects")) == expected_keys, "Review mapping"
        )
        with closing(
            sqlite3.connect(live.as_uri() + "?mode=rw", uri=True, isolation_level=None, timeout=5)
        ) as db:
            db.row_factory = sqlite3.Row
            # Foreign keys are cyclic during bulk import. audit checks them before commit.
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("PRAGMA synchronous=FULL")
            require(
                db.execute("PRAGMA journal_mode").fetchone()[0] == "delete", "Unexpected journal"
            )
            with db:
                db.execute("BEGIN EXCLUSIVE")
                install(db, old.con, new, report)
    with transaction(live) as db:
        require(audit(db) == report["output"], "Readback mismatch")
        if "monitor_events" in tables(db):
            report["monitor_events"] = len(rows(db, "monitor_events"))
    return report
