"""Candidate SessionStart adapter. Install separately only at cutover."""

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collab.identity import chat_id
from collab.v1.positions import boot
from collab.v1.store import transaction


def handle(platform, event, database, scope):
    if event.get("hook_event_name") != "SessionStart" or event.get("source") not in (
        "startup",
        "resume",
        "compact",
        "clear",
        "fork",
    ):
        return None
    if not Path(event["cwd"]).is_absolute():
        return None
    with transaction(database) as db:
        text = boot(db, chat_id(platform, event["session_id"]), event["cwd"], scope)
    if text:
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}


if __name__ == "__main__":
    try:
        platform, database, scope = sys.argv[1:]
        result = handle(platform, json.load(sys.stdin), database, scope)
        if result:
            print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, TypeError, KeyError, sqlite3.Error):
        print("Collab candidate context unavailable. Inspect status before work.", file=sys.stderr)
