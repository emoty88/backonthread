"""Optional Pre/PostToolUse adapter. Extract only edit targets locally."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from collab.identity import chat_id
from collab.ipc import endpoint, request


def metadata(client, scope, event):
    tool = event['tool_name']
    phase = {'PreToolUse':'before', 'PostToolUse':'after'}[event['hook_event_name']]
    args = event['tool_input']
    if client == 'codex' and tool == 'apply_patch':
        paths = re.findall(r'^\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)$',
                           args['command'], flags=re.MULTILINE)
    elif client == 'claude' and tool in ('Edit', 'Write', 'MultiEdit'):
        paths = [args['file_path']]
    else:
        return None
    paths = [p for p in paths if isinstance(p, str) and 0 < len(p) <= 1024][:64]
    if paths and Path(event['cwd']).is_absolute():
        return dict(op='event', client=client, session=chat_id(client, event['session_id']),
                    event=phase, scope=scope, cwd=event['cwd'], paths=paths)


def main():
    if not endpoint(ROOT).exists():
        return
    data = metadata(sys.argv[1], sys.argv[2], json.load(sys.stdin))
    if data:
        result = request(ROOT, data)
        if result and result.get('overlap') and data['event'] == 'before':
            print(json.dumps({'hookSpecificOutput': {
                'hookEventName': 'PreToolUse',
                'additionalContext': 'Another session recently targeted the same file. '
                                     'Check the current diff and preserve its changes before editing.'}}))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, IndexError, TypeError, AttributeError):
        pass  # A missing or unresponsive optional monitor cannot block an edit.
