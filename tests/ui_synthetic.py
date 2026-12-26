"""Optional local-only browser regression test; always uses the synthetic fixture."""
import os
import sys
import tempfile
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
from playwright.sync_api import expect, sync_playwright


def main():
    errors = []
    external = []
    console_errors = []
    with tempfile.TemporaryDirectory() as temp, patch.object(app, 'ARTIFACT', Path(temp) / 'missing.json'):
        with ThreadingHTTPServer(('127.0.0.1', 0), app.Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with sync_playwright() as manager:
                    options = {'headless': True}
                    if os.environ.get('SCOUT_BROWSER'):
                        options['executable_path'] = os.environ['SCOUT_BROWSER']
                    browser = manager.chromium.launch(**options)
                    page = browser.new_page(viewport={'width': 1440, 'height': 900})
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.on('console', lambda message: console_errors.append(message.text)
                            if message.type == 'error' else None)
                    def guard(route):
                        if route.request.url.startswith(base + '/'):
                            route.continue_()
                        else:
                            external.append('blocked')
                            route.abort()
                    page.route('**/*', guard)
                    page.goto(base + '/')
                    expect(page.locator('#panel-scout')).to_be_visible()
                    expect(page.locator('#mode-pill')).to_contain_text('Synthetic')
                    assert page.locator('#panel-scout .zone-cell').count() == 9
                    page.locator('#tab-drill').click()
                    assert page.locator('#panel-drill .compare-box--actual').count() == 0
                    assert page.locator('#panel-drill .evidence-val').count() == 0
                    page.locator('#panel-drill .zone-cell').first.click()
                    page.get_by_role('button', name='Lock choice').click()
                    expect(page.locator('#panel-drill .compare-box--actual')).to_be_visible()
                    expect(page.locator('#panel-drill .evidence-val').first).to_be_visible()
                    page.locator('#tab-results').click()
                    expect(page.locator('#tab-results-count')).to_have_text('1')
                    expect(page.locator('#panel-results .summary-stat-sub')).to_contain_text('baseline')
                    expect(page.locator('#panel-results .summary-note')).to_contain_text('Completed 1 of')
                    page.set_viewport_size({'width': 390, 'height': 844})
                    page.locator('#tab-scout').click()
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2')
                    browser.close()
                    assert not errors and not console_errors and not external, 'Unexpected browser diagnostics'
                    print('Synthetic browser flow PASS: sealed answers, results, mobile layout; no external requests.')
            finally:
                server.shutdown()
                thread.join()


if __name__ == '__main__':
    main()
