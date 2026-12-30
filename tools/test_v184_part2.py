"""v0.18.4, from the Dec 8 code review of the middle third of app.js:
- an active marine warning shows in the Plan (it never did: the filter parsed numbers as dates)
- when the warnings can't be fetched, Today says so instead of showing nothing
- when the reserve map can't be loaded, the Plan says its spots aren't checked against the reserves
- the catch form's bait suggestions have their own list (they used to overwrite the bait report)
- after Dec 31 the Plan treats boat-based sheephead as closed, like its own rule text says
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_part2.py http://127.0.0.1:8796/"""
import asyncio, json, sys, time, datetime
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
def iso(dt): return time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(dt))
ALERT = {"features": [{"properties": {"event": "Small Craft Advisory", "onset": iso(time.time() - 3600), "ends": iso(time.time() + 3 * 86400), "headline": "test",
    "description": "* WHAT...Northwest winds 20 to 30 kt.\n\n* WHERE...test", "geocode": {"UGC": ["PZZ740", "PZZ745", "PZZ750", "PZZ775", "PZZ650", "PZZ655", "PZZ670", "PZZ673", "PZZ676"]}}}]}
async def main():
    fails = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(alerts=None, no_mpa=False, fixed=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:160]))
            if fixed: await pg.clock.set_fixed_time(fixed)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if alerts: await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            if no_mpa: await pg.route("**/data/mpa.json*", lambda r: r.abort())
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800); return pg, errs
        async def plan(pg, fish):
            await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(300); await pg.select_option("#port2", label="Point Loma"); await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
            await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", "15")
            await pg.click("#planGo"); await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(400)
            return await pg.text_content("#planOut")
        # 1. a warning shows in the Plan
        pg, errs = await page(alerts=ALERT); txt = await plan(pg, "Calico bass")
        if 'Small Craft Advisory' not in txt: fails.append('the Plan shows no marine warning')
        n = await pg.evaluate("document.querySelectorAll('#baitList').length"); dl = await pg.evaluate("(document.getElementById('lfBaitList') || {}).tagName || ''")
        if n != 1 or dl != 'DATALIST': fails.append(f'bait lists: {n} #baitList, lfBaitList is {dl!r}')
        if errs: fails.append(f'errors: {errs[:2]}')
        # 2 and 3. warnings and the reserve map can't be fetched
        pg, errs = await page(no_mpa=True); await pg.wait_for_timeout(1500)
        box = await pg.evaluate("document.querySelector('#alertBox').hidden ? '' : document.querySelector('#alertBox').textContent")
        if 'checked' not in box: fails.append(f'no note that warnings could not be checked: {box[:80]!r}')
        txt = await plan(pg, "Calico bass")
        if 'reserve' not in txt.lower() or 'checked' not in txt: fails.append('the Plan does not say its spots are unchecked against reserves')
        # 5. January: sheephead is closed to boats
        pg, errs = await page(fixed=datetime.datetime(2027, 1, 15, 18, 0, 0)); txt = await plan(pg, "best")
        title = await pg.text_content(".plantitle")
        alts = await pg.evaluate("[...document.querySelectorAll('#planOut p.fine')].map(p => p.textContent).find(s => s.startsWith('Also worth')) || ''")
        print('January:', title[-45:], '|', alts[:70])
        if 'Sheephead' in title or 'Sheephead' in alts: fails.append(f'January best bet: {title[-40:]} / {alts[:60]}')
        await b.close()
    print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
asyncio.run(main())
