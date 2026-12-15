"""Use the original hash namespaces so existing bindings remain valid."""
import hashlib
import os
import re


def session_key(platform, session):
    """A shell-safe, client-specific handle. Keep native IDs out of model context."""
    if platform not in ('antigravity', 'copilot') or not isinstance(session, str) or not session.strip():
        raise ValueError('Missing hook session identity')
    return platform + '-' + fingerprint(platform, session.strip())[:32]


def session_client():
    key = os.getenv('COLLAB_SESSION')
    if key is None:
        return None
    if not re.fullmatch(r'(antigravity|copilot)-[0-9a-f]{32}', key):
        raise ValueError('Invalid COLLAB_SESSION. Recover the current startup context.')
    return key.split('-')[0]


def fingerprint(namespace, value):
    return hashlib.sha256(f'{namespace}:{value}'.encode()).hexdigest()


def chat_id(platform=None, session=None):
    if platform is not None:
        if platform in ('antigravity', 'copilot'):
            return fingerprint('COLLAB_SESSION', session_key(platform, session))
        namespace = {'codex': 'CODEX_THREAD_ID', 'claude': 'CLAUDE_SESSION_ID'}[platform]
        if not isinstance(session, str) or not session.strip():
            raise ValueError('Missing hook session identity')
        return fingerprint(namespace, session.strip())
    # An explicit per-command handle wins over inherited terminal variables.
    if session_client():
        return fingerprint('COLLAB_SESSION', os.environ['COLLAB_SESSION'])
    # Claude's documented variable supersedes the old manually supplied alias.
    key, _ = native_identity()
    if key:
        namespace = 'CLAUDE_SESSION_ID' if key == 'CLAUDE_CODE_SESSION_ID' else key
        return fingerprint(namespace, os.environ[key].strip())
    return None


def native_identity():
    for key, label in [('CLAUDE_CODE_SESSION_ID', 'claude'), ('CODEX_THREAD_ID', 'codex'),
                       ('CLAUDE_SESSION_ID', 'claude'), ('COLLAB_CHAT_ID', 'local')]:
        if os.getenv(key, '').strip():
            return key, label
    return None, None


def active_client():
    return session_client() or native_identity()[1]
