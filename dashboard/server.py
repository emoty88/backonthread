"""Read-only local viewer. Run with python3 server.py."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PORT = 8765
sys.path.insert(0, str(ROOT))
from collab.live import live_store
from collab.storage import root_for

def one(rows, **fields):
    item, = [r for r in rows if all(r[k] == v for k,v in fields.items())]
    return item

def snapshot(root, database=None):
    store = live_store(root, database)
    with store.transaction() as tx:
        return cards(tx)


def cards(tx):
    registry = tx.registry()
    cache = {}
    result = []
    for key, location in registry.items():
        try:
            base = root_for(tx.root, location)
            if base not in cache:
                cache[base] = tx.load(base)
            db = cache[base]
            s = one(db['stacks'], key=key)
            p = one(db['projects'], id=s['project_id'])
            if Path(p['root_uri']).expanduser().resolve() != base:
                raise ValueError('Root mismatch')
            frames = [f for f in db['frames'] if f['stack_id']==s['id']]
            head = one(frames,id=s['head_frame_id'])
            history = [c for c in db['checkpoints'] if c['stack_id']==s['id']]
            latest = one(history,revision=s['revision'],frame_id=head['id'])
            ids = {f['id'] for f in frames}
            if len(ids)!=len(frames):
                raise ValueError('Duplicate frames')
            for f in frames:
                seen = set()
                node = f
                while node['parent_frame_id'] is not None:
                    if node['id'] in seen:
                        raise ValueError('Cycle')
                    seen.add(node['id'])
                    node = one(frames,id=node['parent_frame_id'])
            status = s['status'] if p['status']=='active' else p['status']
            result.append(dict(key=key,status=status,head=head['id'],frames=frames,
                history=history,last=latest['created_at'],
                files=[a for a in db['artifacts'] if a['frame_id'] in ids]))
        except (ValueError,KeyError,TypeError,OSError,AttributeError,RuntimeError):
            result.append(dict(key=key,status='unavailable'))
    return result

class Handler(BaseHTTPRequestHandler):
    database = None

    def do_GET(self):
        if self.headers.get('Host') != f'127.0.0.1:{PORT}':
            return self.send_error(403)
        assets = {'/':('index.html','text/html'),'/style.css':('style.css','text/css'),'/app.js':('app.js','text/javascript')}
        if self.path == '/graph' or self.path.startswith('/older?'):
            from dashboard.v1 import graph_handler
            database = self.database or ROOT / '.collab/collaboration.db'
            return graph_handler(database).do_GET(self)
        if self.path == '/monitor':
            try:
                info = None
                if self.database is None:
                    from collab.ipc import request
                    info = request(ROOT, {'op':'dashboard'}, timeout=1)
                body = json.dumps(info or {'running':False}, allow_nan=False).encode()
                mime = 'application/json'
            except (OSError, ValueError):
                return self.send_error(503)
        elif self.path == '/data':
            try:
                body = json.dumps(snapshot(ROOT, self.database),allow_nan=False).encode()
                mime = 'application/json'
            except (OSError,ValueError,AttributeError,TypeError,sqlite3.Error):
                return self.send_error(503)
        elif self.path in assets:
            name,mime = assets[self.path]
            body = (HERE/name).read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--open', action='store_true')
    parser.add_argument('--database', type=Path, help='Read a separate SQLite snapshot')
    args = parser.parse_args()
    Handler.database = args.database
    if args.database:
        print(f'Reading SQLite snapshot: {args.database}', flush=True)
    server = ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    print(f'Open http://127.0.0.1:{PORT}/',flush=True)
    if args.open:
        import webbrowser
        webbrowser.open(f'http://127.0.0.1:{PORT}/')
    server.serve_forever()
