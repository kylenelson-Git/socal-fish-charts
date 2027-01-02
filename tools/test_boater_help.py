"""New boater help. Exercise the real settings and trip panels with invented offline inputs."""
from datetime import datetime, timezone
import json

from playwright.sync_api import sync_playwright
import test_offline_spot_coverage as fixture


def exercise(browser, width):
    ctx = browser.new_context(offline=True, service_workers="block", reduced_motion="reduce",
                              viewport=dict(width=width, height=700), timezone_id="Asia/Tokyo")
    fixture.DATA["data/spots.json"] = dict(ports=[fixture.PORT, dict(fixture.PORT, n="South", lat=31.9)], spots=[])
    ctx.route("**/*", fixture.serve)
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    seed = dict(test=1, portSet=1, ver="9.9.9", tipsSeen=1, state=dict(port=0, screen="day"))
    ctx.add_init_script(f"({fixture.INIT})(localStorage.getItem('sfc.test') ? {{}} : {json.dumps(seed)})")
    p = ctx.new_page()
    p.set_default_timeout(4500)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.clock.set_fixed_time(datetime(2027, 1, 14, 22, tzinfo=timezone.utc))

    def go(section):
        p.evaluate("s => sfcT.home.go(s)", section)
        p.wait_for_selector(f'body[data-sec="{section}"]')

    def trip():
        go("plan")
        p.locator('#hpage [data-pt=trip]').click()
        p.wait_for_selector("#planFish")

    def fit():
        assert p.evaluate("""() => [...document.querySelectorAll('.boatTip, .boatTip *, #fishCheck, #fishCheck *')]
          .filter(e => e.checkVisibility() && e.clientWidth)
          .every(e => e.scrollWidth <= e.clientWidth+2 && e.getBoundingClientRect().right <= innerWidth+1)""")

    p.goto(fixture.ORIGIN + "index.html#settings", wait_until="domcontentloaded")
    p.wait_for_selector('body[data-ready="1"]')
    go("settings")
    switch = p.locator("#newBoater")
    assert switch.count() == 1 and not switch.is_checked(), "help must start off in Settings"
    trip()
    rules = p.locator("#fishCheck")
    assert not p.locator(".boatTip:visible").count()
    assert not rules.is_visible(), "Help off must preserve the original plan"
    p.locator("#anchorPlan > summary").click()
    assert "Planning only" in p.inner_text("#anchorPlan") and not p.locator("#anchorTip").is_visible()
    go("settings")
    switch.check()
    p.reload(wait_until="domcontentloaded")
    p.wait_for_selector('body[data-ready="1"]')
    go("settings")
    assert switch.is_checked()
    trip()
    if width == 320:
        p.add_style_tag(content=".boatTip, .boatTip *, #fishCheck, #fishCheck * {font-size:32px!important}")
    assert rules.is_visible() and rules.inner_text().strip() == "What’s closed in January?"
    assert not p.locator(".boatTip[open]").count()
    rules.locator("summary").click()
    assert "January 2027" in rules.inner_text() and "closed" in rules.inner_text()
    assert "Nov 2, 2026" in rules.inner_text() and "internet" in rules.inner_text().lower()
    assert "bait" in rules.inner_text() and "depth" in rules.inner_text()
    assert rules.locator('a[href*="wildlife.ca.gov"]').count() >= 2
    assert "Rockfish and lingcod are closed to boats" in rules.inner_text()
    fit()
    rules.locator("button").click()
    question = p.locator("#fishTip > summary")
    assert question.is_visible() and not p.locator(".boatTip[open]").count()
    question.click()
    answer = p.inner_text("#fishTip").lower()
    assert answer.index("boat") < answer.index("shore")
    assert "kelp bass" in answer and "surfperch" in answer and "sand" in answer
    assert "check before fishing" in answer and "nov 2, 2026" in answer
    assert "rockfish and lingcod" not in p.inner_text("#fishGuide").lower()
    fit()
    p.locator("#fishTip button").click()
    assert question.evaluate("e=>document.activeElement===e && !e.parentElement.open")
    p.locator("#anchorPlan > summary").click()
    p.locator("#anchorTip > summary").click()
    assert "stern" in p.inner_text("#anchorTip") and "bow cleat" in p.inner_text("#anchorTip")
    assert "Planning only" in p.inner_text("#anchorPlan")
    fit()
    p.locator("#anchorPlan > summary").click()
    p.wait_for_function("() => !document.querySelector('#anchorTip').open")
    question.click()
    go("home")
    trip()
    assert not p.locator(".boatTip[open]").count()
    p.select_option("#planPort", "1")
    assert not question.is_visible() and not rules.is_visible()
    p.select_option("#planPort", "0")
    rules.locator("summary").click()
    p.eval_on_selector("#planDate", "e=>{e.value='2027-04-02';e.dispatchEvent(new Event('change',{bubbles:true}))}")
    assert rules.inner_text().strip() == "What’s closed in April?"
    rules.locator("summary").click()
    assert "April 2027" in rules.inner_text() and "Rockfish and lingcod are closed" not in rules.inner_text()
    go("settings")
    switch.uncheck()
    trip()
    assert not p.locator(".boatTip:visible").count() and not rules.is_visible()
    assert not errors, errors[:2]
    ctx.close()
    print(width, "offline settings, dates, area, links, focus, layout and hazards passed")


with sync_playwright() as pw:
    chromium = pw.chromium.launch()
    for size in (320, 390):
        exercise(chromium, size)
    chromium.close()
