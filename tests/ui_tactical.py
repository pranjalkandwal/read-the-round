"""Coach-first local/browser regression; synthetic by default, licensed-local opt-in."""
import argparse, os, sys, threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import tactical_app

CHOICES=("A","B","C","N")
SCOPES=("all","even","behind","ahead")
def view(page,name):
    page.locator("#tab-"+name).click()
    for panel in ("brief","cases","review"):
        assert page.locator("#"+panel).is_visible()==(name==panel)
        assert page.locator("#tab-"+panel).get_attribute("aria-selected")==str(panel==name).lower()
    layout(page)
def layout(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+2"),"horizontal page overflow"
def verify(browser,url,mode,width,empty=False,screens=False,endpoint='/api/tactical',zero_reference=False):
    page=browser.new_page(viewport={"width":width,"height":900},reduced_motion="reduce")
    errors,foreign=[],[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
    data=page.request.get(url+endpoint).json()
    assert data["mode"]==mode
    if empty:
        assert mode=="synthetic"
        data["drills"]=[d for d in data["drills"] if d["context"]["economy"]!="even"]
    if zero_reference:
        assert mode=="synthetic"
        for dist in [data["scout"]["overall"], *data["scout"]["byEconomy"]]:
            dist.update(sample=0,counts={key:0 for key in CHOICES})
        data["provenance"]["trainingRounds"]=0
    def reference_for(drill):
        bucket=next(item for item in data["scout"]["byEconomy"] if item["bucket"]==drill["context"]["economy"])
        same=bucket["sample"]>=8
        return (bucket if same else data["scout"]["overall"]),same
    def guard(route):
        if not route.request.url.startswith(url+"/"):
            foreign.append(route.request.url);route.abort()
        elif (empty or zero_reference) and route.request.url==url+endpoint:
            route.fulfill(json=data)
        else:
            route.continue_()
    page.route("**/*",guard)
    for path in ("/artifacts/tactical.json","/tactical_app.py","/api/tactical.json","/tests/ui_tactical.py"):
        assert page.request.get(url+path).status==404
    if endpoint != "/api/tactical":
        assert page.request.get(url+"/api/tactical").status==404
    page.goto(url + "/")
    expect(page.locator("#brief-insight")).to_be_visible()
    expect(page.locator("#mode-badge")).to_contain_text("Synthetic" if mode=="synthetic" else "Licensed")
    if width == 390:
        chart=page.locator(".brief-grid > .panel").first.bounding_box()
        action=page.locator("#start-cases").bounding_box()
        reference=page.locator(".brief-grid > .reference").bounding_box()
        assert chart["y"] + chart["height"] <= action["y"] < reference["y"]
    else:
        assert page.locator("#start-cases").bounding_box()["y"] < page.locator(".brief-grid").bounding_box()["y"]
    if screens and mode=="synthetic" and not empty:
        (ROOT/"artifacts").mkdir(exist_ok=True)
    if screens and mode=="synthetic" and width==390 and not empty:
        page.screenshot(path=str(ROOT/"artifacts"/"final-synthetic-mobile.png"),full_page=True)
    page.locator("#tab-brief").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#tab-cases")).to_be_focused()
    expect(page.locator("#cases")).to_be_visible()
    page.keyboard.press("End")
    expect(page.locator("#review")).to_be_visible()
    page.keyboard.press("Home")
    expect(page.locator("#brief")).to_be_visible()
    for scope in SCOPES:
        view(page,"brief")
        page.locator(f'button[data-econ="{scope}"]').click()
        assert page.locator(f'button[data-econ="{scope}"]').get_attribute("aria-pressed")=="true"
        expected=data["scout"]["overall"] if scope=="all" else next(item for item in data["scout"]["byEconomy"] if item["bucket"]==scope)
        for outcome in CHOICES:
            row=page.locator(f'#brief-counts [data-outcome="{outcome}"]')
            assert row.count()==1, (scope,outcome)
            assert int(row.get_attribute("data-count"))==expected["counts"][outcome]
        assert page.locator("#brief").inner_text()
        rows=[d for d in data["drills"] if scope=="all" or d["context"]["economy"]==scope]
        if screens and scope=="all":
            page.screenshot(path=str(ROOT/"artifacts"/"final-synthetic-brief.png"))
        view(page,"review")
        found=page.locator("#review-table [data-case-id]").evaluate_all("(els)=>els.map(e=>e.dataset.caseId)")
        assert found==[d["id"] for d in rows],(scope,len(found),len(rows))
        if rows:
            earlier_ref=[]
            for d in rows:
                ref,_=reference_for(d)
                if ref["sample"]:
                    counts=ref["counts"]
                    tied=[k for k,v in counts.items() if v==max(counts.values())]
                    earlier_ref.append(d["reveal"]["outcome"] in tied)
            if earlier_ref:
                assert f"Reference matched {sum(earlier_ref)} of {len(earlier_ref)}" in page.locator("#review-summary").inner_text()
            else:
                assert "No earlier reference is available" in page.locator("#review-summary").inner_text()
            tbody=page.locator("#review-table [data-case-id]")
            for i,d in enumerate(rows):
                assert d["context"]["opponent"] in tbody.nth(i).inner_text()
        if screens and scope=="all":
            page.screenshot(path=str(ROOT/"artifacts"/"final-synthetic-review.png"))
        view(page,"brief")
        if not rows:
            assert page.locator("#start-cases").is_disabled()
            view(page,"cases")
            assert "no" in page.locator("#case-body").inner_text().lower()
            continue
        page.locator("#start-cases").click()
        expect(page.locator("#cases")).to_be_visible()
        for i,d in enumerate(rows):
            ctx=d["context"]
            assert ctx["opponent"] in page.locator("#case-context").inner_text()
            assert str(ctx["round"]) in page.locator("#case-body").inner_text()
            assert page.locator("#case-opening").is_visible()
            for j,key in enumerate(("A","B","C","Other")):
                count=ctx["opening"][key]
                cell=page.locator("#case-opening .opening-cell").nth(j)
                assert cell.locator(".player-dot").count()==count
                assert str(count) in cell.locator(".opening-count").inner_text()
            ref,same=reference_for(d)
            if ref["sample"]:
                counts=ref["counts"]
                assert page.locator("#case-reference .site-dot").count()==sum(v==max(counts.values()) for v in counts.values())
            else:
                assert page.locator("#case-reference .site-dot").count()==0
                assert "No earlier reference available" in page.locator("#case-reference").inner_text()
            lineups=page.locator(".teams details").first
            assert lineups.is_visible()
            assert all(agent in lineups.inner_text() for agent in ctx["agents"]+ctx["enemyAgents"])
            gear=page.locator(".teams details").nth(1)
            assert gear.get_attribute("open") is None
            gear.locator("summary").click()
            for side in ("own","enemy"):
                if ctx.get("equipment",{}).get(side):
                    assert ctx["equipment"][side]["profile"] in gear.inner_text()
            gear.locator("summary").click()
            assert page.locator("#case-reference").is_visible()
            basis="Same loadout group" if same else "All loadouts"
            assert basis in page.locator("#case-reference").inner_text()
            assert f'{ref["sample"]} earlier attack' in page.locator("#case-reference").inner_text()
            assert page.locator("#case-result").is_visible()
            outcome=d["reveal"]["outcome"]
            result=page.locator("#case-result").inner_text()
            assert (outcome in result if outcome!="N" else "plant" in result.lower())
            assert d["reveal"]["explanation"] in page.locator("#case-result").text_content()
            page.locator("#case-result details summary").click()
            assert d["reveal"]["explanation"] in page.locator("#case-result").inner_text()
            page.locator("#case-result details summary").click()
            if i==0:
                page.locator("#toggle-outcome").click()
                assert not page.locator("#case-result").is_visible()
                page.locator("#toggle-outcome").click()
                assert page.locator("#case-result").is_visible()
                if screens and scope=="all":
                    page.screenshot(path=str(ROOT/"artifacts"/"final-synthetic-case.png"))
            assert not page.locator('input[type="radio"], #lock-btn, #confidence-select').count()
            if i+1<len(rows):
                page.locator("#next-case").click()
            else:
                assert page.locator("#next-case").is_disabled()
            layout(page)
        view(page,"review")
        page.locator("#review-table [data-case-id]").first.locator(".link-btn").click()
        assert page.locator("#cases").is_visible()
        assert rows[0]["context"]["opponent"] in page.locator("#case-context").inner_text()
    # Changing the lens in Review itself must immediately rescope, not keep global rows.
    view(page,"review")
    for scope in ("even","all"):
        page.locator(f'button[data-econ="{scope}"]').click()
        expected=[d["id"] for d in data["drills"] if scope=="all" or d["context"]["economy"]==scope]
        found=page.locator("#review-table [data-case-id]").evaluate_all("(els)=>els.map(e=>e.dataset.caseId)")
        assert found==expected
    view(page,"cases")
    page.locator('button[data-econ="even"]').click()
    if any(d["context"]["economy"]=="even" for d in data["drills"]):
        assert "Even" in page.locator("#loadout-group").inner_text()
    else:
        assert "No matching cases" in page.locator("#case-body").inner_text()
        assert page.locator("#loadout-group").count()==0
    layout(page)
    assert not errors,errors
    assert not foreign,foreign
    page.close()
    print(mode,"empty Even cohort" if empty else "zero reference" if zero_reference else "",width,"all scope and evidence checks PASS")
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--licensed-local",action="store_true",help="Test an authorized local artifact as well.")
    ap.add_argument("--screens",action="store_true",help="Save fictional screenshots only.")
    args=ap.parse_args()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get("SCOUT_BROWSER"),headless=True)
        try:
            for mode in (("synthetic","licensed-local") if args.licensed_local else ("synthetic",)):
                artifact=tactical_app.ARTIFACT if mode=="licensed-local" else ROOT/"artifacts"/"nonexistent-coach-test.json"
                with patch.object(tactical_app,"ROOT",ROOT),patch.object(tactical_app,"ARTIFACT",artifact):
                    with ThreadingHTTPServer(("127.0.0.1",0),tactical_app.TacticalHandler) as server:
                        th=threading.Thread(target=server.serve_forever,daemon=True);th.start()
                        try:
                            url=f"http://127.0.0.1:{server.server_port}"
                            for width in (390,1280):
                                verify(browser,url,mode,width,screens=args.screens and mode=="synthetic")
                            if mode=="synthetic":
                                verify(browser,url,mode,390,empty=True)
                                verify(browser,url,mode,390,zero_reference=True)
                        finally:
                            server.shutdown();th.join()
        finally:
            browser.close()
if __name__=="__main__":
    main()
