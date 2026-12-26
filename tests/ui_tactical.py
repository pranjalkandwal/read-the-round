"""Local-only Playwright regression for the tactical playbook.
No downloaded match data is printed or uploaded. Synthetic screenshots only.
"""
import argparse
import os
import sys
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tactical_app

SECTIONS = ("scout", "drill", "results")
CHOICES = "ABCN"

def view(page, name):
    page.locator("#tab-" + name).click()
    for panel in SECTIONS:
        assert page.locator("#" + panel).is_visible() == (panel == name)
        assert page.locator("#tab-" + panel).get_attribute("aria-selected") == str(panel == name).lower()
    layout(page)

def layout(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 2")

def sealed(page, drill, hinted=False):
    assert page.locator("#verdict-h").count() == 0
    assert page.locator("#prior-display").count() == int(hinted)
    assert drill["reveal"]["explanation"] not in page.locator("#drill-body").text_content()
    assert page.locator("#drill-body input[type=radio]").count() == 4
    assert not page.locator(".site-tile.is-actual, .site-tile.is-miss, .site-tags").count()
    layout(page)

def accuracy_block(group, expected_hit, expected_baseline, total):
    blocks = group.locator(".kpi-grid > div")
    assert blocks.count() == 3
    assert blocks.locator(".kpi-label").all_inner_texts() == ["Your accuracy", "Majority baseline", "vs baseline"]
    values = blocks.locator(".kpi-val").all_inner_texts()
    if not total:
        assert values == ["—"] * 3
        assert not blocks.locator(".kpi-sub").count()
        return
    def pct(hits):
        tenths = (2000 * hits + total) // (2 * total)
        return f"{tenths / 10:g}%"
    delta = expected_hit - expected_baseline
    assert values == [pct(expected_hit), pct(expected_baseline), f"{delta:+,}" if delta else "0"]
    assert blocks.nth(0).locator(".kpi-sub").inner_text() == f"{expected_hit} / {total} matched"
    assert blocks.nth(1).locator(".kpi-sub").inner_text() == f"{expected_baseline} / {total} same drills"

def verify(browser, url, mode, viewport, screens=False):
    page = browser.new_page(viewport=viewport, reduced_motion="reduce")
    errors, external = [], []
    page.on("pageerror", lambda _: errors.append("page error"))
    page.on("console", lambda m: errors.append("console error") if m.type == "error" else None)
    def guard(route):
        if route.request.url.startswith(url + "/"):
            route.continue_()
        else:
            external.append("external request")
            route.abort()
    page.route("**/*", guard)
    payload = page.request.get(url + "/api/tactical").json()
    assert payload["mode"] == mode and payload["schemaVersion"] == 2
    for path in ("/artifacts/tactical.json","/tactical_app.py","/api/tactical.json","/tests/ui_tactical.py"):
        assert page.request.get(url + path).status == 404
    page.goto(url)
    page.locator("#scout-summary .scout-zones").wait_for(state="visible")
    expect(page.locator("#mode-badge")).to_contain_text("Synthetic" if mode == "synthetic" else "Licensed")
    view(page,"scout")
    for e in ("behind","even","ahead","all"):
        page.locator(f'button[data-econ="{e}"]').click()
        assert page.locator(f'button[data-econ="{e}"]').get_attribute("aria-pressed")=="true"
        layout(page)
    if screens:
        page.screenshot(path=str(ROOT/"artifacts"/"playbook-synthetic-scout.png"))
    page.locator("#start-drill").click()
    view(page,"drill")
    if screens:
        page.screenshot(path=str(ROOT/"artifacts"/"playbook-synthetic-drill.png"))
    drills=payload["drills"]
    user_hits=base_hits=un_hits=un_base=0
    follow_n=follow_hits=deviation_n=deviation_hits=conf_n=conf_hits=0
    for i,d in enumerate(drills):
        sealed(page,d)
        ctx=d["context"]
        assert ctx["opponent"] in page.locator("#drill-body").inner_text()
        for index, key in enumerate(CHOICES, 1):
            tile = page.locator(".site-tile").nth(index - 1)
            expect(tile.locator("kbd")).to_be_visible()
            assert tile.locator("kbd").inner_text() == f"[{index}]"
            assert tile.locator("input").get_attribute("value") == key
            dots = tile.locator(".site-dots")
            if key == "N":
                assert not dots.count() and not tile.locator(".site-dot").count()
                continue
            count = ctx["opening"][key]
            assert dots.get_attribute("aria-hidden") == "true"
            assert dots.locator(".site-dot").count() == count
            assert f"{count} est." in tile.locator(".site-est").inner_text()
        if i==0:
            equipment = page.locator("details.comp-disclosure")
            assert equipment.get_attribute("open") is None
            expect(equipment.locator("dl")).to_be_hidden()
            lineups = page.locator(".lineups dd")
            assert lineups.count() == 2
            for side, agents in enumerate((ctx["agents"], ctx["enemyAgents"])):
                line = lineups.nth(side)
                expect(line).to_be_visible()
                assert all(agent in line.inner_text() for agent in agents)
                assert any(role + ":" in line.inner_text() for role in ("Controller", "Duelist", "Initiator", "Sentinel", "Unknown"))
            page.locator(".comp-disclosure summary").click()
            if "equipment" in ctx:
                for team in ("own","enemy"):
                    assert ctx["equipment"][team]["profile"] in page.locator(".comp-disclosure").inner_text()
            page.locator("#peek-prior").click()
            sealed(page,d,True)
            view(page,"scout"); view(page,"drill")
            sealed(page,d,True)
        # Alternate correct/missed, with one hint and high-confidence missed rounds.
        outcome=d["reveal"]["outcome"]
        pick=outcome if i%2==0 else next(k for k in CHOICES if k!=outcome)
        conf="confident" if i%2 else "lean"
        page.locator("#confidence-select").select_option(conf)
        radio=page.locator(f'#drill-body input[value="{pick}"]')
        if i==0:
            radios = page.locator("#drill-body input[type=radio]")
            radios.first.check()
            radios.first.focus()
            page.keyboard.press("ArrowRight")
            expect(radios.nth(1)).to_be_checked()
            sealed(page,d,True)
            page.locator(".drill-question").click()
            for index in range(4):
                page.keyboard.press(str(index+1))
                expect(radios.nth(index)).to_be_checked()
            page.keyboard.press(str(CHOICES.index(pick)+1))
            expect(radio).to_be_checked()
            expect(page.locator("#lock-hint")).to_contain_text("Selected:")
            page.keyboard.press("Enter")
        else:
            radio.locator("xpath=ancestor::label[1]").click()
            expect(radio).to_be_checked()
            page.get_by_role("button",name="Lock Prediction").click()
        expect(page.locator("#verdict-h")).to_contain_text("Correct" if pick==outcome else "Missed")
        panel = page.locator(".drill-question + .reveal-panel")
        expect(panel.locator("#verdict-h")).to_be_focused()
        expect(panel.locator("#next-btn.btn-primary")).to_be_visible()
        assert page.locator("#next-btn").count() == page.locator("#prev-btn").count() == 1
        assert page.locator(".reveal-panel ~ .prior-band #prior-display").count() == 1
        assert page.locator(".site-tile.is-actual .tag-match").first.inner_text() == "Actual"
        assert page.locator(".site-tile.is-miss .tag-miss").count() == int(pick != outcome)
        assert page.locator("#prior-display").count()==1
        assert d["reveal"]["explanation"] in page.locator("#drill-body").inner_text()
        assert page.locator("#confidence-select").is_disabled()
        if screens and i==0:
            page.screenshot(path=str(ROOT/"artifacts"/"playbook-synthetic-reveal.png"))
        if outcome!="N":
            assert "after barrier drop" in page.locator(".timing-detail").inner_text()
        user_hits+=pick==outcome
        base_hits+=d["prior"]["baseline"]==outcome
        if i:
            un_hits+=pick==outcome
            un_base+=d["prior"]["baseline"]==outcome
        if d["prior"]["baseline"]==outcome:
            follow_n+=1;follow_hits+=pick==outcome
        else:
            deviation_n+=1;deviation_hits+=pick==outcome
        if conf=="confident":
            conf_n+=1;conf_hits+=pick==outcome
        layout(page)
        if i == 0:
            page.keyboard.press("n")
            expect(page.locator("#verdict-h")).to_be_visible()
            view(page, "results")
            rows = page.locator("#res-kpis .kpi-row")
            accuracy_block(rows.nth(0), user_hits, base_hits, 1)
            accuracy_block(rows.nth(1), 0, 0, 0)
            assert "Unavailable for unassisted drills" in page.locator("#res-kpis").inner_text()
            view(page, "drill")
            page.locator("#verdict-h").focus()
        if i+1<len(drills):
            if i == 0:
                page.keyboard.press("ArrowRight")
                expect(page.locator("#verdict-h")).to_have_count(0)
                page.locator("#prev-btn").click()
                expect(page.locator("#verdict-h")).to_be_visible()
            page.locator("#next-btn").click()
    n=len(drills)
    page.locator(".reveal-panel").get_by_role("button", name="View Results", exact=True).click()
    expect(page.locator("#results")).to_be_visible()
    view(page,"results")
    panel = page.locator("#res-kpis .kpi-group")
    assert panel.count() == 1
    rows = panel.locator(".kpi-row")
    assert rows.count() == 2
    accuracy_block(rows.nth(0),user_hits,base_hits,n)
    accuracy_block(rows.nth(1),un_hits,un_base,n-1)
    assert panel.locator(".kpi-group-head .kpi-group-note").inner_text() == f"{n} of {n} locked · 1 hinted · {n-1} unassisted"
    assert "no in-drill prior peek" in panel.inner_text()
    assert rows.locator("h4").all_inner_texts() == ["Whole session (all locked)", "Unassisted"]
    assert page.locator(".insight-lines dt").all_inner_texts()[:2] == ["Opponent followed baseline", "Opponent broke baseline"]
    assert page.locator("#review-wrap tbody tr").count() == n
    assert page.locator("#review-wrap .table-scroll").evaluate("el => el.scrollWidth <= el.clientWidth + 2")
    for sel,k,h in (("#tendency-follow",follow_n,follow_hits),("#tendency-deviation",deviation_n,deviation_hits)):
        assert page.locator(sel).inner_text() == (f"{h} / {k} correct" if k else "No locked rounds")
    assert f"{conf_hits} / {conf_n} correct" in page.locator("#confidence-review").inner_text()
    assert f"{conf_n-conf_hits} misses" in page.locator("#confidence-review").inner_text()
    if conf_n>conf_hits:
        page.locator(".confidence-misses summary").click()
        assert page.locator(".miss-list li").count()==conf_n-conf_hits
        page.locator(".miss-list button").first.click()
        assert page.locator("#drill").is_visible() and page.locator("#verdict-h").is_visible()
        view(page,"results")
    if screens:
        page.screenshot(path=str(ROOT/"artifacts"/"playbook-synthetic-results.png"))
    page.locator("#reset-btn").click()
    assert f"0 of {n} drills locked" in page.locator("#res-kpis").inner_text()
    view(page,"drill")
    sealed(page,drills[0])
    assert page.locator("#confidence-select").input_value()=="lean"
    assert page.locator("#peek-prior").is_enabled()
    assert not errors and not external
    page.close()
    print(f"{mode}: {n} drills, hints, keyboard, confidence, baseline and tendency review, reset, {viewport['width']}px, no external requests PASS")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--licensed-local", action="store_true")
    ap.add_argument("--preview", action="store_true", help="Use staged frontend under ignored artifacts.")
    args=ap.parse_args()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get("SCOUT_BROWSER"),headless=True)
        try:
            for mode in (["synthetic","licensed-local"] if args.licensed_local else ["synthetic"]):
                artifact=tactical_app.ARTIFACT if mode=="licensed-local" else ROOT/"artifacts"/"nonexistent-test-tactical.json"
                content_root=ROOT/"artifacts"/"s3-preview" if args.preview else ROOT
                with patch.object(tactical_app,"ARTIFACT",artifact), patch.object(tactical_app,"ROOT",content_root):
                    server=ThreadingHTTPServer(("127.0.0.1",0),tactical_app.TacticalHandler)
                    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
                    try:
                        url=f"http://127.0.0.1:{server.server_port}"
                        verify(browser,url,mode,{"width":390,"height":844})
                        verify(browser,url,mode,{"width":1280,"height":900},screens=mode=="synthetic")
                    finally:
                        server.shutdown();server.server_close()
        finally:
            browser.close()

if __name__=="__main__":
    main()
