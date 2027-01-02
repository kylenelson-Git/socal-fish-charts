"""Three more fixes from the Dec 8 review (v0.18.4), each failing on the code before it:
1. the Plan never offers NOAA's "dangerous wrecks", wrecks that show above water, or wrecks under 30 ft or of unknown depth as places to fish
2. a failed load of the wreck and rock file is reported and tried again, instead of standing as "nothing here" until a reload
3. buoy readings show their day and age, and aren't shown as "now" past 12 hours; a forecast saved over 6 hours ago says so and never reads "Good"
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_part5.py http://127.0.0.1:8796/"""
import asyncio, json, os, re, sys, datetime
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f'{name}: {got}')
UTC = datetime.timezone.utc; T0 = datetime.datetime(2026, 12, 12, 16, 0, tzinfo=UTC)   # 8 AM Pacific
ITEMS = json.load(open(os.path.join(ROOT, 'web', 'data', 'structure.json')))['items']
def now_at(t, lat, lon):   # a buoy file made here (the real one is built on each deploy and isn't in the repo): one buoy off the harbor, every reading stamped t
    stamp = t.strftime('%Y-%m-%dT%H:%MZ')
    return {'v': 1, 'built': stamp, 'source': 'test', 'qc': {'range': 0, 'spike': 0, 'stuck': 0, 'neighbor': 0, 'gust': 0, 'notes': []},
            'stations': [{'id': '46999', 'name': 'Test', 'lat': lat, 'lon': lon, 'waveFt': 3.1, 'waveS': 12.0, 'waveDir': 270.0, 'waveT': stamp, 'windKn': 8.0, 'gustKn': 10.0, 'windDir': 270.0,
                          'windT': stamp, 'waterF': 64.2, 'waterT': stamp, 'airF': 60.0}]}
def forecast(at_ms, hours):   # a calm day in the Weather Service's units (km/h, m), hour by hour
    t0 = int(datetime.datetime(2026, 12, 12, 12, tzinfo=UTC).timestamp() * 1000); ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(hours)]
    return {'at': at_ms, 'updated': '2026-12-12T12:00:00+00:00', 'wind': ser(6 * 1.852), 'gust': ser(8 * 1.852), 'dir': ser(270), 'wave': ser(0.6), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(fixed=T0, routes=(), store=None, before=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.clock.set_fixed_time(fixed)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for pat, fn in routes: await pg.route(pat, fn)
            init = "localStorage.setItem('sfc.test', '1');" + ''.join(f"localStorage.setItem({json.dumps(k)}, {json.dumps(json.dumps(v))});" for k, v in (store or {}).items())
            await pg.add_init_script(init)
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
            return pg, errs
        toast = "(() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.textContent; })()"

        # 1. wrecks in the Plan
        pg, errs = await page(); got = await pg.evaluate("sfcT.plan.charted()")
        at = {(round(r[1], 5), round(r[2], 5)): r for r in ITEMS if r[0] in ('wreck', 'wreck!', 'reef')}
        hit = [(c['n'], at[(round(c['lat'], 5), round(c['lon'], 5))]) for c in got if (round(c['lat'], 5), round(c['lon'], 5)) in at]
        check('charted spots all trace back to the file', len(hit) == len(got) and len(got) > 10, (len(hit), len(got)))
        check('no dangerous wreck is offered', not [h for h in hit if h[1][0] == 'wreck!'], [h[0] for h in hit if h[1][0] == 'wreck!'][:3])
        check('no wreck above water is offered', not [h for h in hit if 'above water' in (h[1][5] or '')], len([h for h in hit if 'above water' in (h[1][5] or '')]))
        shallow = [c for c in got if at[(round(c['lat'], 5), round(c['lon'], 5))][0] == 'wreck' and (not c['dep'] or int(re.match(r'\d+', c['dep']).group(0)) < 30)]
        check('no wreck under 30 ft or of unknown depth', not shallow, shallow[:3])
        check('artificial reefs are still offered', any(h[1][0] == 'reef' for h in hit), len(hit))

        # 2. the wreck and rock file fails once
        n = {'down': True}
        async def flaky(r):
            if n['down']: await r.fulfill(status=500, body='nope')
            else: await r.continue_()
        pg, errs = await page(routes=[("**/data/structure.json*", flaky)])
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(300)
        await pg.evaluate("(() => { const c = document.querySelector('#lStruct'); if (c.checked) c.click(); c.click(); })()"); await pg.wait_for_timeout(700)
        t = await pg.evaluate(toast); check('a failed load is reported', 'didn’t load' in t and await pg.evaluate("sfcT.plan.struct()") is None, (t[:90], await pg.evaluate("sfcT.plan.struct()")))
        n['down'] = False; await pg.evaluate("(() => { const c = document.querySelector('#lStruct'); c.click(); c.click(); })()"); await pg.wait_for_timeout(900)
        check('switching the layer off and on loads it', (await pg.evaluate("sfcT.plan.struct()") or 0) > 1000, await pg.evaluate("sfcT.plan.struct()"))
        check('no page errors (structure)', not errs, errs[:2])

        # 3a. buoy readings: 9:50 PM Pacific on Dec 11, read 1, 4 and 20 hours later
        pg, errs = await page(); hlat, hlon = [float(x) for x in (await pg.evaluate("sfcT.plan.fcKey()"))[3:].split(',')]   # just off the harbor the app opens on
        R = datetime.datetime(2026, 12, 12, 5, 50, tzinfo=UTC); feed = lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(now_at(R, hlat, hlon)))
        facts = "document.querySelector('#nowFacts').innerText"; note = "document.querySelector('#qcNote').innerText"
        pg, errs = await page(fixed=R + datetime.timedelta(hours=1), routes=[("**/data/now.json*", feed)]); f1 = await pg.evaluate(facts)
        check('a 1-hour-old reading shows its time, no warning', '9:50 PM' in f1 and 'old' not in f1, f1[:200])
        pg, errs = await page(fixed=R + datetime.timedelta(hours=4), routes=[("**/data/now.json*", feed)]); f4 = await pg.evaluate(facts)
        check('a 4-hour-old reading from last night names the day, its age, and a warning', 'Fri 9:50 PM (4 h old)' in f4 and 'old reading' in f4, f4[:200])
        pg, errs = await page(fixed=R + datetime.timedelta(hours=20), routes=[("**/data/now.json*", feed)]); f20 = await pg.evaluate(facts); n20 = await pg.evaluate(note)
        check('20-hour-old readings are not shown as the sea right now', '9:50 PM' not in f20 and 'over 12 hours old' in n20, (f20[:120], n20[:160]))
        check('no page errors (buoys)', not errs, errs[:2])

        # 3b. the Plan's weather line from a saved forecast: 1 hour old, then 46 hours old, with no signal to update it
        pg, errs = await page(); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()"); now_ms = int(T0.timestamp() * 1000)
        async def fresh_wind(route):   # fixes-data (Dec 14): the plan now says when the wind map behind the spots' forecasts is over 6 hours old; the pinned
            resp = await route.fetch(); body = json.loads(await resp.text()); body['built'] = (T0 - datetime.timedelta(hours=1)).isoformat()   # map is 20 h old at T0, so it's made fresh here: this check is the harbor forecast's age
            await route.fulfill(response=resp, body=json.dumps(body))
        async def verdict(age_h, hours=54, alerts_ok=True):
            routes = [("**/data/wind.json*", fresh_wind)]
            if alerts_ok:
                async def clear_alerts(route):
                    await route.fulfill(status=200, content_type='application/geo+json',
                                        headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({'type': 'FeatureCollection', 'updated': T0.isoformat(), 'features': []}))
                routes.append(("https://api.weather.gov/alerts/active*", clear_alerts))
            pg, errs = await page(store={key: forecast(now_ms - int(age_h * 3600000), hours)}, routes=routes)
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(400)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
            await plan_form(pg); await pg.select_option("#planPort", value=await pg.evaluate("String(sfcT.layers.S.port)")); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15"); await pg.click("#planGo")
            await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(500)
            return await pg.evaluate("(() => { const v = document.querySelector('.planverdict'); return [v.className, v.textContent]; })()")
        # The plan defaults to tomorrow. The shorter feed ends at 10 AM Pacific, before the return.
        cls, txt = await verdict(1, 30)
        check('fresh but partial wind coverage stays unknown', 'unk' in cls and 'coverage is incomplete' in txt and 'good' not in cls, (cls, txt))
        cls, txt = await verdict(1, alerts_ok=False)
        check('fresh calm forecast with no alert check stays unknown', 'unk' in cls and 'Weather check incomplete' in txt and 'good' not in cls, (cls, txt))
        cls, txt = await verdict(1); check('a complete 1-hour-old calm forecast with verified alerts reads Good', 'good' in cls and 'saved' not in txt, (cls, txt))
        cls, txt = await verdict(46); check('a 46-hour-old one says so and does not read Good', 'saved 46 hours ago' in txt and 'good' not in cls and 'unk' in cls, (cls, txt))
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
