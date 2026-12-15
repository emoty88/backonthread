"""Command entry points. Default to the central SQLite registry."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from .context import boot, format_context
from .identity import chat_id
from .navigation import run
from .live import is_v1, live_store

ROOT = Path(__file__).resolve().parents[1]
ERRORS = (KeyError, ValueError, TypeError, AttributeError, OSError, sqlite3.Error)


def main():
    action, args = (sys.argv[1] if len(sys.argv)>1 else None), sys.argv[2:]
    try:
        if action == 'view':
            from .presentation import main as present
            return present(ROOT, args)
        if action == 'doctor' or (action == 'install' and
                (args or not (ROOT/'.collab/collaboration.db').exists() or is_v1(ROOT/'.collab/collaboration.db')) and
                not any(a.split('=')[0] in ('--mode','--learn-more','--link') for a in args)):
            from .integration import main as integrate
            return integrate(ROOT, action, args)
    except ERRORS as error:
        sys.exit(str(error))

    if sys.argv[1:2] == ['v1']:
        from .v1.cli import main as candidate
        return candidate(sys.argv[2:])
    if sys.argv[1:2] not in (['service'], ['install'], ['nav']):
        live = ROOT / '.collab/collaboration.db'
        if is_v1(live):
            from .v1.cli import main as work
            return work(sys.argv[1:], default_database=live)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('boot', 'nav', 'verify'):
        cmd = commands.add_parser(action)
        cmd.add_argument('--database', type=Path, help='Use an explicit SQLite file')
    for action in ('backup', 'restore'):
        cmd = commands.add_parser(action, help='Copy a SQLite snapshot to a fresh file')
        cmd.add_argument('--database', type=Path, default=ROOT / '.collab/collaboration.db', help='Source file')
        cmd.add_argument('--to', type=Path, required=True, help='New destination file')
    commands.add_parser('register', help='Register a new project from a reviewed JSON file').add_argument('source', type=Path)
    export = commands.add_parser('export', help='Export all stacks of a project without owners')
    export.add_argument('key')
    export.add_argument('--to', type=Path, required=True)
    from . import service
    service.add_commands(commands)
    args = parser.parse_args()
    try:
        if args.action in ('service', 'install'):
            return service.manage(ROOT, args)
        if args.action == 'register':
            from .projects import register
            result = register(live_store(ROOT), args.source)
        elif args.action == 'export':
            from .projects import export_project
            result = export_project(live_store(ROOT), args.key, args.to)
        elif args.action in ('backup', 'restore'):
            from .migrate import copy_verified
            result = copy_verified(ROOT, args.database, args.to)
        else:
            store = live_store(ROOT)
            if args.database:
                store = live_store(ROOT, args.database)
            if args.action == 'boot':
                print(format_context(boot(store, os.getcwd(), chat_id())))
                return
            if args.action == 'verify':
                from .migrate import audit
                result = audit(store)
            else:
                result = run(store, json.load(sys.stdin))
        print(json.dumps(result, ensure_ascii=False))
    except ERRORS as error:
        sys.exit(str(error))
