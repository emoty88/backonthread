"""Workspace hook formats for Antigravity and the GitHub Copilot runtime."""
import shlex

FILES = {'antigravity': '.agents/hooks.json', 'copilot': '.github/hooks/collab.json'}


def script_path(root, script):
    return shlex.quote(str(root/'hooks'/f'{script}.py'))


def rules(client, key, root):
    """Build the exact entries managed by Collab, leaving unrelated rules alone."""
    def handler(script, phase=''):
        path = script_path(root, script)
        command = f'python3 -I {path} {client} {shlex.quote(key)}'
        timeout = 3 if script == 'start' else 2
        if client == 'copilot':
            # Repository hooks may also be discovered in a cloud checkout.
            command = f'if [ -f {path} ]; then {command}{phase} || true; fi'
            return dict(type='command', bash=command, timeoutSec=timeout)
        return dict(type='command', command=command, timeout=timeout)

    if client == 'copilot':
        return {'version': 1, 'hooks': {'sessionStart': [handler('start')]}}
    if client == 'antigravity':
        return {'collab': {'SessionStart': [handler('start')]}}
    raise ValueError('Unknown client')
