"""A phone set to another time zone must show exactly what a Pacific-time phone shows (v0.18.4). The fishing is in Pacific
time, so every clock time, day name, season date and tide on the Today, Spots, Log, Marks and Layers tabs and in the Plan
should read the same wherever the phone thinks it is. This loads the app with the same instant on the clock in three zones
and compares all the text. (The catch form's time box is the one exception: it is the phone's own clock, by design.)
    python3 -m http.server 8796 -d web &   then   python3 tools/test_timezone.py http://127.0.0.1:8796/"""
import asyncio, json, sys, datetime, difflib
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
def iso(dt): return dt.strftime('%Y-%m-%d %H:%M')
D0 = datetime.datetime(2026, 12, 10)
TIDES = {"predictions": [{"t": iso(D0 + datetime.timedelta(hours=6.2 * k - 30)), "v": f"{(5.0 if k % 2 else 0.5):.3f}", "type": 'H' if k % 2 else 'L'} for k in range(14)]}
async def grab(b, tz, fixed):
    ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id=tz, locale='en-US'); pg = await ctx.new_page()
    await pg.clock.set_fixed_time(fixed)
    await pg.route("**/sw.js", lambda r: r.abort())
    await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(TIDES)))
    await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
    await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)
    out = {}
    for tab in ('today', 'spots', 'log', 'marks', 'layers'):
        await pg.evaluate(f"document.querySelector('.tabs [data-tab={tab}]').click()"); await pg.wait_for_timeout(700)
        # without the pop-up message, which comes and goes on its own timer
        # the map's labels are compared as a sorted list: which was written first depends on what loaded last, not on the time zone
        out[tab] = await pg.evaluate("(() => { const t = document.querySelector('#toast'), m = document.querySelector('.leaflet-map-pane'), d = t && t.style.display, w = m.innerText.split('\\n').map(x => x.trim()).filter(Boolean).sort().join('\\n'); if (t) t.style.display = 'none'; m.style.display = 'none'; const x = document.body.innerText; if (t) t.style.display = d; m.style.display = ''; return x + '\\n' + w; })()")
        if tab == 'today' and '°' not in out[tab]: raise SystemExit('FAIL no temperature labels to compare')
    await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
    await plan_form(pg); await pg.select_option("#planPort", value=await pg.evaluate("String(sfcT.layers.S.port)")); await pg.select_option("#planFish", "best"); await pg.select_option("#planRange", "25"); await pg.click("#planGo")
    await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(800)
    out['plan'] = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
    out['lobster'] = await pg.evaluate("sfcT.num.lobsterRule()")
    await ctx.close(); return out
async def labels(b, late):
    """The map's temperature and fish count labels, in reading order. The counts arrive last here, or the reserve map does."""
    pg = await b.new_page(viewport={'width': 390, 'height': 844})
    async def slow(r):
        await asyncio.sleep(2)
        await r.continue_()
    await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route(f'**/data/{late}*', slow)
    await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(4000)
    out = await pg.evaluate("[...document.querySelectorAll('.leaflet-tags-pane .leaflet-marker-icon')].map(x => x.innerText).filter(x => x.trim())")   # the bait icons have no words, and load in their own time
    await pg.close(); return out
async def main():
    fails = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # late evening Pacific (already tomorrow in New York and Tokyo), and midday Pacific
        for fixed in (datetime.datetime(2026, 12, 10, 6, 30, tzinfo=datetime.timezone.utc), datetime.datetime(2026, 12, 10, 20, 0, tzinfo=datetime.timezone.utc)):
            a = await grab(b, 'America/Los_Angeles', fixed)
            if len(a['today']) < 300 or len(a['plan']) < 200: fails.append(f'too little text to compare at {fixed.isoformat()}')
            for tz in ('America/New_York', 'Asia/Tokyo'):
                c = await grab(b, tz, fixed)
                for k in a:
                    d = [l for l in difflib.unified_diff(a[k].split('\n'), c[k].split('\n'), lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---')]
                    if d: fails.append(f'{tz} at {fixed.isoformat()} [{k}]: ' + ' / '.join(x[:120] for x in d[:4]))
        # The labels must read in one order whatever loads last, or the comparison above fails on a busy machine (Dec 22)
        counts, reserves = await asyncio.gather(*(labels(b, f) for f in ('landings.json', 'mpa.json')))
        if not any('°' in x for x in counts) or not any('°' not in x for x in counts) or counts != reserves: fails.append(f'map labels change order with what loads last: {counts[:3]} / {reserves[:3]}')
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
