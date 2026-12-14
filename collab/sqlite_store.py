"""Central SQLite store. A navigation request uses exactly one transaction."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

TABLES = ('projects', 'stacks', 'frames', 'checkpoints', 'artifacts')


class SQLiteStore:
    def __init__(self, root, path):
        self.root = Path(root).resolve()
        self.path = Path(path).resolve()

    @contextmanager
    def transaction(self, write=False):
        # Never silently create an empty database or select a different backend.
        uri = self.path.as_uri() + ('?mode=rw' if write else '?mode=ro')
        con = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=2)
        try:
            con.row_factory = sqlite3.Row
            con.execute('PRAGMA foreign_keys=ON')
            con.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            if con.execute('PRAGMA user_version').fetchone()[0] != 1:
                raise ValueError('Unsupported collaboration schema')
            yield Transaction(self.root, con)
            con.commit()
        finally:
            con.close()  # Roll back any uncommitted transaction.


class Transaction:
    def __init__(self, root, con):
        self.root = root
        self.con = con

    def registry(self):
        return dict(self.con.execute('SELECT key,root FROM stacks ORDER BY ordinal'))

    def owners(self):
        return {k: dict(chat=c, binding=b) for k,c,b in self.con.execute(
            'SELECT key,chat,binding FROM ownership')}

    def set_owner(self, key, owner):
        if owner is None:
            self.con.execute('DELETE FROM ownership WHERE key=?', (key,))
        else:
            self.con.execute('''INSERT INTO ownership VALUES(?,?,?)
                ON CONFLICT(key) DO UPDATE SET chat=excluded.chat,binding=excluded.binding''',
                (key, owner['chat'], owner['binding']))

    def load(self, base):
        state = {}
        for table in TABLES:
            rows = self.con.execute(f'SELECT * FROM {table} WHERE root=? ORDER BY id', (str(base),))
            state[table] = [{k: row[k] for k in row.keys() if k not in ('root','ordinal')
                             and (table != 'projects' or row[k] is not None)} for row in rows]
        return state

    def save_state(self, base, db, registry=None):
        # Navigation only appends and updates. Do not rebuild history on every checkpoint.
        if set(db) != set(TABLES):
            raise ValueError('Unexpected project collections')
        existing = self.load(base)
        order = {key: n for n, key in enumerate(registry or self.registry())}
        for table in TABLES:
            old = {row['id']: row for row in existing[table]}
            # Only schema-provided names are interpolated into SQL.
            fields = [r['name'] for r in self.con.execute(f'PRAGMA table_info({table})')]
            columns = ','.join(fields)
            params = ','.join('?' for _ in fields)
            updates = ','.join(f'{k}=excluded.{k}' for k in fields if k not in ('root','id'))
            for row in db[table]:
                if old.get(row['id']) == row:
                    continue
                if set(row) - set(fields) or {'root','ordinal'} & row.keys():
                    raise ValueError(f'Unexpected {table} fields')
                values = dict(row, root=str(base))
                if table == 'stacks':
                    values['ordinal'] = order[row['key']]
                self.con.execute(f'INSERT INTO {table} ({columns}) VALUES ({params}) '
                                 f'ON CONFLICT(root,id) DO UPDATE SET {updates}',
                                 tuple(values.get(k) for k in fields))
