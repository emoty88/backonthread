"""SessionStart adapter for local Codex and Claude Code. Reads no transcript."""
import json
import sqlite3
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collab.context import boot, format_context
from collab.identity import chat_id
from collab.live import live_store


def handle(platform, event, store, scope=None):
    if event.get('hook_event_name') != 'SessionStart' or event.get('source') not in (
            'startup', 'resume', 'clear', 'compact', 'fork'):
        return None
    if not Path(event['cwd']).is_absolute():
        return None
    identity = chat_id(platform, event['session_id'])
    if getattr(store, 'version', 1) == 2:
        from collab.v1.positions import boot as recover
        with store.transaction() as tx:
            context = recover(tx.con, identity, event['cwd'], scope)
        if context:
            return {'hookSpecificOutput': {'hookEventName': 'SessionStart',
                                           'additionalContext': context}}
        return None
    data = boot(store, event['cwd'], identity, scope=scope)
    if data:
        return {'hookSpecificOutput': {'hookEventName': 'SessionStart',
                                       'additionalContext': format_context(data)}}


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
                                       session=chat_id(sys.argv[1], event['session_id']),
                                       event='session', cwd=event['cwd']), timeout=0.15)
                except (OSError, ValueError):
                    pass  # Optional telemetry must never invalidate successful recovery.
    except (KeyError, ValueError, OSError, TypeError, AttributeError, IndexError, sqlite3.Error):
        # Startup may continue. Project instructions use the CLI fallback.
        print('Collaboration startup unavailable. Run the boot fallback.', file=sys.stderr)
