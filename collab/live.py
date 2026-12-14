"""Detect the installed registry without creating a file or migrating on startup."""
import sqlite3
from contextlib import closing
from pathlib import Path
from .sqlite_store import SQLiteStore


def is_v1(path):
    path = Path(path).resolve()
    if not path.is_file():
        return False
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=3)) as db:
        return db.execute('PRAGMA application_id').fetchone()[0] == 1129071153 and (
            db.execute('PRAGMA user_version').fetchone()[0] == 2)


def live_store(root, database=None):
    path = database or Path(root) / '.collab/collaboration.db'
    if is_v1(path):
        from .v1.compat import LiveStore
        return LiveStore(root, path)
    return SQLiteStore(root, path)
