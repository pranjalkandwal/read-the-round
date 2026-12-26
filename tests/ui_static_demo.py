from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import sys
import tempfile
import threading
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.build_demo import build

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

from ui_tactical import verify as verify_coach

def verify(browser, url, width):
    verify_coach(browser, url.rstrip("/"), "synthetic", width, endpoint="/demo-data.json")
    print(f"Static synthetic demo at repository subpath {width}px: PASS")

def main():
    with tempfile.TemporaryDirectory() as directory:
        build(Path(directory) / "read-the-round")
        handler = partial(QuietHandler, directory=directory)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/read-the-round/"
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(executable_path=os.environ.get("SCOUT_BROWSER"), headless=True)
                    try:
                        for width in (390, 1280):
                            verify(browser, url, width)
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                thread.join()
if __name__ == "__main__":
    main()
