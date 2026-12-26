"""Run python app.py for the loopback-only historical scouting dashboard."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scout.core import validate

ROOT = Path(__file__).resolve().parent
ARTIFACT = ROOT / 'artifacts' / 'scout.json'
DEMO = ROOT / 'fixtures' / 'demo.json'
ASSETS = {
    '/': ('index.html', 'text/html; charset=utf-8'),
    '/styles.css': ('styles.css', 'text/css; charset=utf-8'),
    '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
}


def load_artifact(path, mode):
    if path.is_symlink() or path.stat().st_size > 262144:
        raise ValueError('Invalid artifact file')
    with path.open(encoding='utf-8') as stream:
        return validate(json.load(stream), mode)


def scout_data():
    try:
        return load_artifact(ARTIFACT, 'licensed-local')
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        demo = load_artifact(DEMO, 'synthetic')
        demo['provenance']['notes'].append('Local artifact missing or invalid. Showing synthetic examples only.')
        return demo


def route(path):
    if path == '/api/scout':
        body = json.dumps(scout_data(), allow_nan=False, ensure_ascii=False).encode('utf-8')
        return 200, 'application/json; charset=utf-8', body
    if path in ASSETS:
        filename, mime = ASSETS[path]
        web = ROOT / 'web'
        asset = web / filename
        if not web.is_symlink() and not asset.is_symlink() and asset.is_file():
            return 200, mime, asset.read_bytes()
    return 404, 'text/plain; charset=utf-8', b'Not found\n'


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            status, mime, body = route(self.path.partition('?')[0])
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            status, mime, body = 503, 'text/plain; charset=utf-8', b'Local resource unavailable\n'
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1', 8000), Handler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
