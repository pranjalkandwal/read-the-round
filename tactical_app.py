"""Local-only Sprint 2 attack lab; Sprint 1 remains on port 8000."""
import argparse
import json
from http.server import ThreadingHTTPServer
from pathlib import Path

from app import Handler
from scout.tactical import demo, validate

ROOT = Path(__file__).resolve().parent
ARTIFACT = ROOT / "artifacts" / "tactical.json"
ASSETS = {
    "/": ("tactical.html", "text/html; charset=utf-8"),
    "/tactical.css": ("tactical.css", "text/css; charset=utf-8"),
    "/tactical.js": ("tactical.js", "application/javascript; charset=utf-8"),
}

def local_data():
    try:
        if ARTIFACT.is_symlink() or ARTIFACT.stat().st_size > 262144:
            raise ValueError("Invalid local artifact")
        with ARTIFACT.open(encoding="utf-8") as stream:
            data = json.load(stream)
        validate(data, "licensed-local")
        return data
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        data = demo()
        validate(data, "synthetic")
        return data

def route(path):
    if path == "/api/tactical":
        body = json.dumps(local_data(), ensure_ascii=False, allow_nan=False).encode("utf-8")
        return 200, "application/json; charset=utf-8", body
    if path in ASSETS:
        name, mime = ASSETS[path]
        web = ROOT / "web"
        asset = web / name
        if not web.is_symlink() and not asset.is_symlink() and asset.is_file():
            return 200, mime, asset.read_bytes()
    return 404, "text/plain; charset=utf-8", b"Not found\n"

class TacticalHandler(Handler):
    def do_GET(self):
        try:
            status, mime, body = route(self.path.partition("?")[0])
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            status, mime, body = 503, "text/plain; charset=utf-8", b"Local resource unavailable\n"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), TacticalHandler) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
