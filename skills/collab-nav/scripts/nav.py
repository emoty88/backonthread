"""Compatibility entry point for existing CLI requests and collab-view."""
import json
import sqlite3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from collab.identity import chat_id
from collab.navigation import checked_stack, run as dispatch, view
from collab.live import live_store


def read_stack(base, key):
    with live_store(ROOT).transaction() as tx:
        return checked_stack(tx.load(base), base, key)


def run(args):
    return dispatch(live_store(ROOT), args)


if __name__ == '__main__':
    try:
        print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=False))
    except (KeyError, ValueError, TypeError, AttributeError, OSError, sqlite3.Error) as error:
        sys.exit(str(error))
