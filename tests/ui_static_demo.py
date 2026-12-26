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

def verify(browser, url, width):
    p = browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    errors, foreign = [], []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    def guard(route):
        if route.request.url.startswith(url):
            route.continue_()
        else:
            foreign.append(route.request.url)
            route.abort()
    p.route("**/*", guard)
    p.goto(url)
    expect(p.locator("#mode-badge")).to_contain_text("Synthetic")
    data = p.request.get(url + "demo-data.json").json()
    assert data["mode"] == "synthetic" and data["team"] == "Example Team"
    assert p.request.get(url + "artifacts/tactical.json").status == 404
    assert p.request.get(url + "api/tactical").status == 404
    p.locator("#start-drill").click()
    correct = baseline = 0
    for i, d in enumerate(data["drills"]):
        assert p.locator("#verdict-h").count() == 0
        assert p.locator("#prior-display").count() == 0
        outcome = d["reveal"]["outcome"]
        pick = outcome if i % 2 == 0 else next(x for x in "ABCN" if x != outcome)
        p.locator(f'input[value="{pick}"]').locator("xpath=ancestor::label[1]").click()
        p.locator("#lock-btn").click()
        expect(p.locator("#verdict-h")).to_contain_text("Correct" if pick == outcome else "Missed")
        correct += pick == outcome
        baseline += d["prior"]["baseline"] == outcome
        if i + 1 < len(data["drills"]):
            p.locator("#next-btn").click()
    p.locator("#tab-results").click()
    group = p.locator(".kpi-row").first.locator(".kpi-sub")
    assert group.nth(0).inner_text().startswith(f"{correct} / {len(data['drills'])}")
    assert group.nth(1).inner_text().startswith(f"{baseline} / {len(data['drills'])}")
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")
    assert not errors, errors
    assert not foreign, foreign
    p.close()
    print(f"Static synthetic demo in repository subpath at {width}px: PASS")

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
