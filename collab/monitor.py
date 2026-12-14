"""Optional local service. No dependency from navigation to this process."""
import fcntl
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import resource
import signal
import socketserver
import sqlite3
import sys
import threading
import time

from .activity import Activity, scan
from .ipc import endpoint
from .live import live_store
from .settings import read

ROOT = Path(__file__).resolve().parents[1]


class Monitor:
    def __init__(self, root, config):
        self.config = config
        self.start = time.monotonic()
        self.stop = threading.Event()
        self.activity = Activity(live_store(root), config)
        self.scan_status = {'state': 'starting' if config['monitoring']['file_changes'] else 'off'}
        self.dashboard = None
        self.last_error = None

    def watch(self):
        previous = {}
        while not self.stop.is_set():
            try:
                with self.activity.store.transaction() as tx:
                    registry = tx.registry()
                roots = {}
                for key, base in registry.items():
                    roots.setdefault(Path(base), key)
                skipped = []
                files = 0
                for base, key in roots.items():
                    found = scan(base, roots, self.stop)
                    if self.stop.is_set():
                        return
                    if found is None:
                        skipped.append(key)
                        previous.pop(base, None)
                        continue
                    files += len(found)
                    old = previous.get(base)
                    if old is not None:
                        changes = [(key,'filesystem','removed',p) for p in old.keys() - found.keys()]
                        changes.extend((key,'filesystem','changed' if p in old else 'created',p)
                                       for p,v in found.items() if old.get(p) != v)
                        if len(changes) > 500:
                            changes = [(key,'filesystem','bulk change',f'{len(changes)} files')]
                        self.activity.log(changes)
                    previous[base] = found
                self.scan_status = dict(state='sampled', skipped=skipped, files=files, at=int(time.time()))
            except (OSError, ValueError, sqlite3.Error):
                self.scan_status = {'state':'scan unavailable'}
            self.stop.wait(self.config['scan_seconds'])

    def dispatch(self, data):
        action = data['op']
        if action == 'stop':
            self.stop.set()
            return {'stopping': True}
        if action == 'event':
            return self.activity.event(data)
        if action not in ('status', 'dashboard'):
            raise ValueError('Unknown request')
        usage = resource.getrusage(resource.RUSAGE_SELF)
        result = dict(running=True, pid=os.getpid(), uptime_s=int(time.monotonic()-self.start),
                      cpu_s=round(usage.ru_utime+usage.ru_stime,3),
                      peak_memory_mib=round(usage.ru_maxrss/(1048576 if sys.platform=='darwin' else 1024),1),
                      scan=self.scan_status, dashboard=self.dashboard, error=self.last_error)
        if action == 'dashboard':
            result['events'] = self.activity.summary()
        return result


class Control(socketserver.StreamRequestHandler):
    timeout = 0.6

    def handle(self):
        try:
            message = json.loads(self.rfile.readline(131072))
            result = self.server.monitor.dispatch(message)
            self.wfile.write(json.dumps(result).encode()+b'\n')
        except (ValueError, AttributeError, TypeError, KeyError, OSError, RuntimeError, sqlite3.Error) as exc:
            self.server.monitor.last_error = type(exc).__name__


class LocalServer(socketserver.UnixStreamServer):
    def handle_error(self, request, client_address):
        self.monitor.last_error = 'request failed'


def serve(root=ROOT, port=8765):
    from dashboard.server import Handler
    os.umask(0o077)
    with (root/'.collab/monitor.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        config = read(root)
        if config['service']['mode'] == 'disabled':
            return
        agent = Monitor(root, config)
        address = endpoint(root)
        if address.is_socket():
            address.unlink()
        with LocalServer(str(address), Control) as control:
            control.monitor = agent
            control.timeout = 0.25
            signal.signal(signal.SIGTERM, lambda *_: agent.stop.set())
            signal.signal(signal.SIGINT, lambda *_: agent.stop.set())
            web = None
            try:
                try:
                    web = ThreadingHTTPServer(('127.0.0.1', port), Handler)
                    agent.dashboard = f'http://127.0.0.1:{web.server_port}/'
                    threading.Thread(target=web.serve_forever, daemon=True).start()
                except OSError:
                    agent.last_error = 'Dashboard port unavailable'
                if config['monitoring']['file_changes']:
                    threading.Thread(target=agent.watch, daemon=True).start()
                next_prune = time.monotonic() + 3600
                while not agent.stop.is_set():
                    control.handle_request()
                    if time.monotonic() >= next_prune:
                        try:
                            agent.activity.prune()
                        except sqlite3.Error:
                            agent.last_error = 'Retention cleanup failed'
                        next_prune = time.monotonic() + 3600
            finally:
                agent.stop.set()
                if web:
                    web.shutdown()
                    web.server_close()
                address.unlink(missing_ok=True)


if __name__ == '__main__':
    serve()
