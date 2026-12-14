"""Transfer one project's records without copying chat bindings."""
import json
from pathlib import Path
import re

from .navigation import checked_stack, view


def register(store, source):
    """Insert a new root and its stacks together. Existing projects are never merged."""
    db = Path(source).read_text()
    state = json.loads(db)
    project, = state['projects']
    root = Path(project['root_uri']).resolve(strict=True)
    keys = [s['key'] for s in state['stacks']]
    if not root.is_dir() or not keys or any(not re.fullmatch('[A-Z][A-Z0-9_-]{0,63}', k) for k in keys):
        raise ValueError('Expected a project directory and uppercase stack keys')
    for key in keys:
        view(*checked_stack(state, root, key), False)
    with store.transaction(write=True) as tx:
        registry = tx.registry()
        if str(root) in registry.values() or set(keys).intersection(registry):
            raise ValueError('Project or stack already registered')
        registry.update(dict.fromkeys(keys, str(root)))
        tx.save_state(root, state, registry)
        if tx.load(root) != state:
            raise ValueError('Project round trip failed')
    return dict(root=str(root), stacks=keys)


def export_project(store, key, destination):
    with store.transaction() as tx:
        root = Path(tx.registry()[key.upper()])
        data = tx.load(root)
    with Path(destination).open('x') as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write('\n')
    return dict(root=str(root), stacks=[s['key'] for s in data['stacks']])
