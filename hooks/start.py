"""Read-only startup recovery. Never follow a transcript path or use a prompt."""
import json
import sqlite3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collab.context import boot, format_context
from collab.identity import chat_id, session_key
from collab.live import live_store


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
        context = (f'For this chat only, prefix every Collab command with COLLAB_SESSION={key} '
                   'and use ~/.local/bin/collab. Follow the installed collab-nav skill '
                   'for navigation. Never save or share the prefix.\n' + context)
        if platform == 'antigravity':
            return {'injectSteps': [{'systemMessage': {'systemMessage': context}}]}
        return {'additionalContext': context}
    return {'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': context}}


def handle(platform, event, store, scope=None):
    session = startup_session(platform, event)
    if not session or not Path(event['cwd']).is_absolute():
        return None
    identity = chat_id(platform, session)
    if getattr(store, 'version', 1) == 2:
        from collab.v1.positions import boot as recover
        with store.transaction() as tx:
            context = recover(tx.con, identity, event['cwd'], scope)
    else:
        data = boot(store, event['cwd'], identity, scope=scope)
        context = format_context(data) if data else None
    if context:
        return output(platform, session, context)


if __name__ == '__main__':
    try:
        # The original system hook has no argument. Nested hooks carry their root key.
        scope = sys.argv[2] if len(sys.argv) > 2 else 'COLLAB'
        event = json.load(sys.stdin)
        result = handle(sys.argv[1], event, live_store(ROOT), scope)
        if result:
            print(json.dumps(result, ensure_ascii=False))
            if (ROOT / '.collab/monitor.sock').exists():
                from collab.ipc import request
                try:
                    request(ROOT, dict(op='event', client=sys.argv[1], scope=scope,
                                       session=chat_id(sys.argv[1], startup_session(sys.argv[1], event)),
                                       event='session', cwd=event['cwd']), timeout=0.15)
                except (OSError, ValueError):
                    pass  # Optional telemetry must never invalidate successful recovery.
    except (KeyError, ValueError, OSError, TypeError, AttributeError, IndexError, sqlite3.Error):
        print('Collaboration startup unavailable. Run the boot fallback.', file=sys.stderr)
