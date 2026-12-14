"""Private, read-only work graph. Bind only to IPv4 loopback."""

import argparse
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collab.identity import chat_id
from collab.v1.api import run
from collab.v1.store import dump, transaction
from collab.v1.views import render


def server(path, port=0):
    with transaction(path):
        pass
    return ThreadingHTTPServer(("127.0.0.1", port), graph_handler(path, chat_id()))


def graph_handler(path, actor=None):

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in (
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            ):
                return self.send_error(403)
            url = urlsplit(self.path)
            try:
                if url.path in ("/", "/graph"):
                    body = render(run(path, actor, "graph", all=True), server=True)
                    mime = "text/html"
                elif url.path == "/older":
                    query = parse_qs(url.query)
                    body = dump(
                        run(path, actor, "graph", query["project"][0], before=int(query["before"][0]))
                    )
                    mime = "application/json"
                else:
                    return self.send_error(404)
            except (KeyError, ValueError, sqlite3.Error, OSError):
                return self.send_error(400)
            raw = body.encode()
            self.send_response(200)
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    return Handler


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--database", required=True)
    p.add_argument("--port", type=int, default=0)
    args = p.parse_args()
    with server(args.database, args.port) as httpd:
        print(f"http://127.0.0.1:{httpd.server_port}/", flush=True)
        httpd.serve_forever()
