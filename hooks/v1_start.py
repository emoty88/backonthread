"""Read-only session recovery for a standalone work history database."""

import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collab.context import startup_signal
from collab.identity import chat_id, session_key
from collab.v1.positions import boot
from collab.v1.store import transaction


def startup_session(platform, event):
    if platform == 'antigravity':
        if event.get('hookEventName') == 'SessionStart':
            return event['conversationId']
    elif platform == 'copilot':
        # Native sessionStart has no event name. Only register this command there.
        if event.get('source') in ('startup', 'resume', 'new'):
            return event['sessionId']
    elif event.get('hook_event_name') == 'SessionStart' and event.get('source') in (
            'startup', 'resume', 'clear', 'compact', 'fork'):
        # Copilot can also discover .claude/settings.json and send a compatible event.
        if platform == 'claude' and 'timestamp' in event and 'transcript_path' not in event:
            return None
        return event['session_id']


def output(platform, session, context):
    if platform in ('antigravity', 'copilot'):
        key = session_key(platform, session)
        context = (f'Prefix every standalone collab command in this chat with COLLAB_SESSION={key}. '
                   'Never save or share the prefix.\n' + context)
        if platform == 'antigravity':
            return {'injectSteps': [{'systemMessage': {'systemMessage': context}}]}
        return {'additionalContext': context}
    return {'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': context}}


def handle(platform, event, database, scope):
    session = startup_session(platform, event)
    if not session or not Path(event["cwd"]).is_absolute():
        return None
    with transaction(database) as db:
        metadata = boot(db, chat_id(platform, session), event["cwd"], scope, metadata_only=True)
    if metadata:
        return output(platform, session, startup_signal(metadata))


if __name__ == "__main__":
    try:
        platform, database, scope = sys.argv[1:]
        result = handle(platform, json.load(sys.stdin), database, scope)
        if result:
            print(json.dumps(result, ensure_ascii=False))
    except (AttributeError, ValueError, OSError, TypeError, KeyError, sqlite3.Error):
        print("Collab context unavailable. Inspect status before work.", file=sys.stderr)
