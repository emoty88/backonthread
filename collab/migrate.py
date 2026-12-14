"""Create a private, verified SQLite rehearsal without replacing live files."""
from pathlib import Path
import os
import sqlite3
import tempfile

from .navigation import checked_stack, view
from .sqlite_store import SQLiteStore, TABLES
from .storage import JsonStore, root_for

SCHEMA = Path(__file__).resolve().parents[1] / 'migrations/001_initial.sql'


def snapshot(source, all_roots):
    registry = {k: str(root_for(source.root, v)) for k, v in source.registry().items()}
    owners = source.owners()
    if owners.keys() - registry.keys():
        raise ValueError('Owner missing from registry')
    if not all_roots:
        registry = {k: v for k, v in registry.items() if v == str(source.root)}
        owners = {k: v for k, v in owners.items() if k in registry}
    if not registry:
        raise ValueError('No registered stacks in scope')
    states = {}
    for path in dict.fromkeys(registry.values()):
        base = Path(path)
        db = source.load(base)
        keys = {k for k, v in registry.items() if v == path}
        if {s['key'] for s in db['stacks']} != keys:
            raise ValueError('Registry and project stacks disagree')
        for key in keys:
            view(*checked_stack(db, base, key), True)
        states[base] = db
    return registry, owners, states


def compare(store, registry, owners, states):
    with store.transaction() as sql:
        if list(sql.registry().items()) != list(registry.items()) or sql.owners() != owners:
            raise ValueError('Registry or ownership mismatch')
        if sql.con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or list(
                sql.con.execute('PRAGMA foreign_key_check')):
            raise ValueError('SQLite integrity check failed')
        for base, expected in states.items():
            if sql.load(base) != expected:
                raise ValueError(f'Round trip mismatch for {base}')
    return {table: sum(len(db[table]) for db in states.values()) for table in TABLES}


def migrate(root, destination, all_roots=False, verify=False):
    dest = Path(destination).absolute()
    # Exclude writes by the live navigator during the entire snapshot/verification.
    with JsonStore(root).transaction(write=True) as source:
        registry, owners, states = snapshot(source, all_roots)
        if verify:
            return compare(SQLiteStore(root, dest), registry, owners, states)
        if dest.exists():
            raise FileExistsError(f'Refusing to replace {dest}')
        with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
            temp = Path(folder) / 'pilot.db'
            temp.touch(mode=0o600)
            con = sqlite3.connect(temp)
            try:
                con.executescript(SCHEMA.read_text())
            finally:
                con.close()
            store = SQLiteStore(root, temp)
            with store.transaction(write=True) as sql:
                for base, state in states.items():
                    sql.save_state(base, state, registry)
                for key, owner in owners.items():
                    sql.set_owner(key, owner)
            counts = compare(store, registry, owners, states)
            os.link(temp, dest)  # Publish only after verification, never overwrite.
            return counts


def copy_verified(root, source, destination):
    """Backup or restore to a new path using SQLite's consistent backup API."""
    dest = Path(destination).absolute()
    if dest.exists():
        raise FileExistsError(f'Refusing to replace {dest}')
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        temp = Path(folder) / 'copy.db'
        temp.touch(mode=0o600)
        with SQLiteStore(root, source).transaction() as sql:
            registry, owners, states = snapshot(sql, True)
            con = sqlite3.connect(temp)
            try:
                sql.con.backup(con)
            finally:
                con.close()
        counts = compare(SQLiteStore(root, temp), registry, owners, states)
        os.link(temp, dest)
        return counts


def audit(store):
    """Check the current database without relying on archived JSON."""
    with store.transaction() as tx:
        registry, owners, states = snapshot(tx, True)
        if tx.con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or list(
                tx.con.execute('PRAGMA foreign_key_check')):
            raise ValueError('SQLite integrity check failed')
        counts = {table: sum(len(db[table]) for db in states.values()) for table in TABLES}
        if any(tx.con.execute(f'SELECT count(*) FROM {t}').fetchone()[0] != counts[t] for t in TABLES):
            raise ValueError('Unregistered records found')
        return dict(counts, owners=len(owners))
