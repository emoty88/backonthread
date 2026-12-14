"""Use the original hash namespaces so existing bindings remain valid."""
import hashlib
import os


def fingerprint(namespace, value):
    return hashlib.sha256(f'{namespace}:{value}'.encode()).hexdigest()


def chat_id(platform=None, session=None):
    if platform is not None:
        namespace = {'codex': 'CODEX_THREAD_ID', 'claude': 'CLAUDE_SESSION_ID'}[platform]
        if not isinstance(session, str) or not session.strip():
            raise ValueError('Missing hook session identity')
        return fingerprint(namespace, session.strip())
    # Claude's documented variable supersedes the old manually supplied alias.
    for name in ('CLAUDE_CODE_SESSION_ID', 'CODEX_THREAD_ID', 'CLAUDE_SESSION_ID', 'COLLAB_CHAT_ID'):
        value = os.getenv(name, '').strip()
        if value:
            return fingerprint('CLAUDE_SESSION_ID' if name == 'CLAUDE_CODE_SESSION_ID' else name, value)
    return None
