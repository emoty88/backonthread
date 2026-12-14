"""Legacy JSON import and isolated fixtures. Live navigation uses SQLite."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile


def save(db, state):
    with tempfile.NamedTemporaryFile(dir=state.parent, mode='w', delete=False) as tmp:
        try:
            json.dump(db, tmp, indent=2, ensure_ascii=False)
            tmp.write('\n')
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp.name, state)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def root_for(root, location):
    return (root / Path(location).expanduser()).resolve()


class JsonStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.folder = self.root / '.collab'

    @contextmanager
    def transaction(self, write=False):
        if not write:
            yield self
            return
        with (self.folder / 'navigation.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if (self.folder / 'sqlite.active').exists():
                raise ValueError('JSON is archived. Use SQLite navigation.')
            yield self

    def registry(self):
        return json.loads((self.folder / 'projects.json').read_text())

    def owners(self):
        path = self.folder / 'chats.json'
        return json.loads(path.read_text()) if path.exists() else {}

    def load(self, base):
        return json.loads((base / '.collab/state.json').read_text())

    def save_state(self, base, db, registry=None):
        state = base / '.collab/state.json'
        with state.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            original = self.load(base) if registry is not None else None
            save(db, state)
            if registry is not None:
                try:
                    save(registry, self.folder / 'projects.json')
                except OSError:
                    save(original, state)
                    raise

    def set_owner(self, key, owner):
        owners = self.owners()
        if owner is None:
            del owners[key]
        else:
            owners[key] = owner
        save(owners, self.folder / 'chats.json')
