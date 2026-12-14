"""Generate opt-in configuration for the current project and handle edit metadata."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import sys
import sqlite3

from . import store
from .ipc import endpoint, request


def rules(script, root, client, edits=False):
    cmd = shlex.join([sys.executable, '-I', str(script), '--root', str(root)])
    def rule(matcher, action):
        return [dict(matcher=matcher, hooks=[dict(type='command', command=cmd+' '+action, timeout=3)])]
    hooks = dict(SessionStart=rule('^(startup|resume|fork|clear|compact)$', 'hook '+client))
    if edits:
        match = '^apply_patch$' if client == 'codex' else '^(Edit|Write|MultiEdit)$'
        for name in ('PreToolUse','PostToolUse'):
            hooks[name] = rule(match, 'edit-hook '+client)
    return {'hooks':hooks}


def notify(root, event, client=None):
    if not endpoint(store.HOME).exists():
        return
    try:
        cwd = Path(event['cwd'])
        if not cwd.is_absolute() or not cwd.resolve().is_relative_to(root):
            return
        with store.Registry().transaction() as tx:
            scope = next((k for k,p in tx.registry().items() if p == str(root)),None)
        if not scope:
            return
        phase = {'SessionStart':'session','PreToolUse':'before','PostToolUse':'after'}[event['hook_event_name']]
        if not client:
            return
        paths = []
        if phase != 'session':
            args = event['tool_input']
            if client == 'codex' and event['tool_name'] == 'apply_patch':
                paths = re.findall(r'^\*\*\* (?:Update File|Add File|Delete File|Move to): (.+)$',
                                   args['command'], flags=re.MULTILINE)
            elif client == 'claude' and event['tool_name'] in ('Edit','Write','MultiEdit'):
                paths = [args['file_path']]
            else:
                return
        if not event['session_id'].strip():
            return
        session = hashlib.sha256((client + ':' + event['session_id']).encode()).hexdigest()
        result = request(store.HOME, dict(op='event', client=client, session=session,
            event=phase, scope=scope, cwd=str(cwd), paths=[p for p in paths if len(p)<=1024][:64]))
        if phase == 'before' and result and result.get('overlap'):
            return {'hookSpecificOutput': {'hookEventName':'PreToolUse',
                'additionalContext':'BackOnThread overlap. Another session recently targeted this file. Check the diff before editing.'}}
    except (OSError, TypeError, KeyError, ValueError, AttributeError, sqlite3.Error):
        return
