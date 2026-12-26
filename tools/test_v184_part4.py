"""Four fixes from the Dec 8 review (v0.18.4), each one failing before its fix:
1. a "not allowed" answer from the group server no longer wipes the group from the phone at once (kept 3 days, cleared by a good answer)
2. a spot, route or track deleted with one tap can be taken back
3. decimal commas ("32,45 -117,20") read as decimals, not as degrees and minutes 18 nm away
4. a restore saves spots before catches, survives a catch photo that won't store, and says what failed
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_part4.py http://127.0.0.1:8796/"""
import asyncio, json, sys, datetime
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f'{name}: {got}')
UTC = datetime.timezone.utc; T0 = datetime.datetime(2026, 12, 12, 20, 0, tzinfo=UTC)
CREW = [{"i": "A" * 22, "k": "B" * 43, "j": "C" * 43, "n": "Buddies", "at": 1765000000000, "own": False, "m": "D" * 43, "mid": "m1"}]
MARKS = [{"name": "Kelp corner", "lat": 32.81234, "lon": -117.29876, "type": "pin"}, {"name": "Deep rock", "lat": 32.70111, "lon": -117.35222, "type": "pin"}, {"name": "Third", "lat": 32.6, "lon": -117.4, "type": "pin"}]
ROUTES = [{"id": "r1", "name": "Run to the 9", "pts": [[32.71, -117.23], [32.65, -117.44]], "t": "2026-12-01"}]
TRACKS = "new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onerror = () => r([]); q.onsuccess = () => { const g = q.result.transaction('tracks').objectStore('tracks').getAll(); g.onsuccess = () => { q.result.close(); r(g.result); }; }; })"   # tracks live in the larger database since Dec 23, 2026
BACKUP = {"app": "socal-fish-charts", "v": 1, "marks": MARKS[:2], "routes": ROUTES, "tracks": [], "photos": {"p1": "data:image/jpeg;base64,@@not-a-photo@@"},
          "log": [{"id": "c1", "v": 1, "t": "2026-11-30T15:20:00Z", "lat": 32.8, "lon": -117.3, "species": "Calico bass", "count": 3, "kept": "released", "photo": "p1", "cond": {}},
                  {"id": "c2", "v": 1, "t": "2026-12-02T16:00:00Z", "lat": 32.7, "lon": -117.35, "species": "Yellowtail", "count": 1, "kept": "kept", "photo": None, "cond": {}}]}
LOG = "async () => await new Promise(r => { const q = indexedDB.open('sfc', 1); q.onsuccess = () => { try { const g = q.result.transaction('log').objectStore('log').getAll(); g.onsuccess = () => r(g.result.map(e => [e.id, !!e.photo]).sort()); } catch (e) { r([]); } }; q.onerror = () => r([]); })"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(store, answer=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.clock.set_fixed_time(T0)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if answer is not None:
                H = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*'}
                async def crew(r):
                    if r.request.method == 'OPTIONS': return await r.fulfill(status=204, headers=H)
                    st = answer['status']; await r.fulfill(status=st, headers=H, content_type='application/json', body=json.dumps({'error': 'not allowed'} if st == 401 else {'posts': [], 'rev': 1, 'members': []}))
                await pg.route("https://scb-api.socalbight.workers.dev/**", crew)   # the app's own group server address (the page may contact no other), answered here
            init = "localStorage.setItem('sfc.test', '1');" + ''.join(f"if (!localStorage.getItem('sfc.{k}')) localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in store.items())
            await pg.add_init_script(init)
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
            return pg, errs
        toast = "(() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.textContent; })()"
        saved = lambda k: f"JSON.parse(localStorage.getItem('sfc.{k}') || '[]')"

        # 1. the group server says "not allowed"
        ans = {'status': 401}; pg, errs = await page({'crews': CREW}, ans)
        await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(500)
        ls = await pg.evaluate("sfcT.crew.list()"); disk = await pg.evaluate(saved('crews'))
        check('group kept after one "not allowed"', len(ls) == 1 and ls[0]['gone'] and len(disk) == 1 and disk[0].get('k') == 'B' * 43 and disk[0].get('gone'), (ls, [list(x) for x in disk]))
        await pg.evaluate("document.querySelector('.tabs [data-tab=groups]').click()"); await pg.wait_for_timeout(400); row = await pg.evaluate("document.querySelector('#crewList').innerText")
        check('the list says so', 'Kept until' in row, row[:160])
        await pg.clock.set_fixed_time(T0 + datetime.timedelta(days=2)); await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(400)
        check('still kept on day 2', len(await pg.evaluate("sfcT.crew.list()")) == 1)
        ans['status'] = 200; await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(500); ls = await pg.evaluate("sfcT.crew.list()")
        check('a good answer clears the mark', len(ls) == 1 and not ls[0]['gone'] and not (await pg.evaluate(saved('crews')))[0].get('gone'), ls)
        ans['status'] = 401; await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(400)
        await pg.clock.set_fixed_time(T0 + datetime.timedelta(days=5, hours=1)); await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(500)
        check('dropped after 3 days of "not allowed"', len(await pg.evaluate("sfcT.crew.list()")) == 0 and len(await pg.evaluate(saved('crews'))) == 0, await pg.evaluate("sfcT.crew.list()"))
        check('no page errors (groups)', not errs, errs[:2])

        # 2. undo a one-tap delete
        pg, errs = await page({'marks': MARKS, 'routes': ROUTES})
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(500)
        await pg.click("[data-del='1']"); await pg.wait_for_timeout(300)
        check('spot deleted', [m['name'] for m in await pg.evaluate(saved('marks'))] == ['Kelp corner', 'Third'])
        check('the note offers Undo', await pg.evaluate("!!document.querySelector('#toast .undo') && !document.querySelector('#toast').hidden"), await pg.evaluate(toast))
        undo = lambda: pg.evaluate("(() => { const u = document.querySelector('#toast .undo'); if (u) u.click(); return !!u; })()")
        await undo(); await pg.wait_for_timeout(300); back = await pg.evaluate(saved('marks'))
        check('Undo puts the spot back where it was, whole', back == MARKS, [m['name'] for m in back])
        btn = await pg.query_selector("[data-rdel='0']")
        if btn:
            await btn.scroll_into_view_if_needed(); await btn.click(); await pg.wait_for_timeout(300)
            check('route deleted', await pg.evaluate(saved('routes')) == []); await undo(); await pg.wait_for_timeout(300)
            check('Undo puts the route back', await pg.evaluate(saved('routes')) == ROUTES, await pg.evaluate(saved('routes')))
        else: check('route delete button found', False)
        check('no page errors (undo)', not errs, errs[:2])

        # 3. decimal commas
        for line, lat, lon in (("32,45 -117,20", 32.45, -117.2), ("Kelp 32,7157 -117,1611", 32.7157, -117.1611), ("32 45,5 117 20,1", 32.758333, -117.335), ("32 45 117 20", 32.75, -117.333333),
                               ("32.7157, -117.1611", 32.7157, -117.1611), ("Spot 1,32 45 117 20", 32.75, -117.333333), ("32°45.5'N 117°20.1'W", 32.758333, -117.335)):
            r = await pg.evaluate("l => sfcT.imp.parseLine(l)", line); check(f'pasted line "{line}"', r and abs(r['lat'] - lat) < 2e-6 and abs(r['lon'] - lon) < 2e-6, r)
        r = await pg.evaluate("t => sfcT.imp.parseTable(t)", "name;lat;lon\nA;32,45;-117,20\nB;32.5;-117.25"); check('spreadsheet with decimal commas', r and [(x['lat'], x['lon']) for x in r] == [(32.45, -117.2), (32.5, -117.25)], r)
        # seconds or minutes in columns of their own, whatever stands between (found by GPT, Dec 26: they were dropped, and the spot was saved half a mile off without a word)
        for name, head, row in (('seconds', 'name,lat,NS,secondsN,lon,EW,secondsW', 'A,34°12′,N,18,120°40′,W,36'), ('minutes', 'name,lat,NS,min,lon,EW,min', 'A,34,N,12.3,120,W,40.6')):
            mk = await pg.evaluate("t => sfcT.imp.parseTable(t) || sfcT.parseSpots(t).spots", f'{head}\n{row}')   # (what isn't a table is read as a pasted list is)
            check(f'spreadsheet with {name} in columns of their own', len(mk) == 1 and abs(mk[0]['lat'] - 34.205) < 2e-6 and abs(mk[0]['lon'] + 120.676667) < 2e-6, mk)
        r = await pg.evaluate("t => sfcT.imp.parseTable(t) || sfcT.parseSpots(t).spots", 'name,lon,EW,seconds,lat,NS,seconds\nA,120°40′,W,36,34°12′,N,18'); check('longitude first: read right or not at all', all(abs(x['lat'] - 34.205) < 2e-6 for x in r), r)
        for head, row in (('name,lat,lon,minutes', 'A,33.2,-117.6,45'), ('name,lat,lon,min depth,max depth', 'A,33 12,117 36,45,60'), ('minutes,lat,lon,name', '45,33.2,-117.6,A')):
            r = await pg.evaluate("t => sfcT.imp.parseTable(t)", f'{head}\n{row}'); check(f'and minutes of something else stay out of it: {head}', r and len(r) == 1 and abs(r[0]['lat'] - 33.2) < 1e-6 and abs(r[0]['lon'] + 117.6) < 1e-6 and r[0]['name'] == 'A', r)
        n0 = len(await pg.evaluate(saved('marks')))
        await pg.evaluate("t => sfcT.imp.gpx(t)", '<?xml version="1.0"?><gpx version="1.1"><wpt lat="32,7157" lon="-117,1611"><name>Comma</name></wpt></gpx>'); await pg.wait_for_timeout(600)
        mk = [m for m in await pg.evaluate(saved('marks')) if m.get('name') == 'Comma']
        check('GPX with decimal commas', len(mk) == 1 and abs(mk[0]['lat'] - 32.7157) < 1e-6 and abs(mk[0]['lon'] + 117.1611) < 1e-6, (mk, n0, await pg.evaluate(toast)))

        # a GPX file the way chart apps such as C-MAP write them: the GPX 1.1 namespace, symbols, notes, extensions, a route and a track
        cmap = ('<?xml version="1.0" encoding="UTF-8" standalone="no"?><gpx xmlns="http://www.topografix.com/GPX/1/1" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="1.1" creator="C-MAP">'
                '<metadata><time>2026-12-09T20:00:00Z</time></metadata>'
                '<wpt lat="32.851230" lon="-117.290450"><time>2025-07-04T13:05:00Z</time><name>LJ kelp north</name><desc>bass on the edge</desc><sym>Fish</sym><extensions><color>red</color></extensions></wpt>'
                '<wpt lat="32.668800" lon="-117.262100"><name>PL wreck</name><sym>Wreck</sym></wpt><wpt lat="32.6001" lon="-117.3502"><name>9 mile high spot</name></wpt>'
                '<rte><name>Run home</name><rtept lat="32.60" lon="-117.35"/><rtept lat="32.70" lon="-117.25"/></rte>'
                '<trk><name>Drift 1</name><trkseg><trkpt lat="32.60" lon="-117.35"><time>2025-07-04T13:00:00Z</time></trkpt><trkpt lat="32.61" lon="-117.36"><time>2025-07-04T13:10:00Z</time></trkpt></trkseg></trk></gpx>')
        r0, t0 = len(await pg.evaluate(saved('routes'))), len(await pg.evaluate(TRACKS))
        await pg.evaluate("t => sfcT.imp.gpx(t)", cmap); await pg.wait_for_timeout(700); mk = {m['name']: m for m in await pg.evaluate(saved('marks'))}
        a = mk.get('LJ kelp north') or {}; check('chart-app GPX: three waypoints with name, place, note, date and kind', all(n in mk for n in ('LJ kelp north', 'PL wreck', '9 mile high spot')) and abs(a.get('lat', 0) - 32.85123) < 1e-6
              and abs(a.get('lon', 0) + 117.29045) < 1e-6 and a.get('note') == 'bass on the edge' and a.get('type') == 'fish' and str(a.get('t', '')).startswith('2025-07-04') and mk['PL wreck'].get('type') == 'wreck', a)
        check('chart-app GPX: its route and track come too', len(await pg.evaluate(saved('routes'))) == r0 + 1 and len(await pg.evaluate(TRACKS)) == t0 + 1, (len(await pg.evaluate(saved('routes'))), len(await pg.evaluate(TRACKS))))
        await pg.evaluate("t => sfcT.imp.gpx(t)", cmap); await pg.wait_for_timeout(500)
        check('chart-app GPX: importing the same file twice adds no second copy of a spot, route or track', len([m for m in await pg.evaluate(saved('marks')) if m['name'] == 'LJ kelp north']) == 1
              and len(await pg.evaluate(saved('routes'))) == r0 + 1 and len(await pg.evaluate(TRACKS)) == t0 + 1, (len(await pg.evaluate(saved('routes'))), len(await pg.evaluate(TRACKS))))

        # 5. links to CDFW wherever the app says to check CDFW: a tap inside a reserve, a species button's tip, the Plan's rule line
        await pg.evaluate("sfcT.num.tap(34.00547, -119.39481)"); await pg.wait_for_timeout(500)   # inside Anacapa Island SMR
        hrefs = await pg.evaluate("[...document.querySelectorAll('#readout .mparow a')].map(a => a.href)"); check('reserve note links to CDFW\'s map', hrefs == ['https://wildlife.ca.gov/OceanSportfishMap'], hrefs)
        check('reserve note gives the boundaries\' date', 'as of Jan 1, 2019' in await pg.evaluate("(document.querySelector('#readout .mparow') || {}).innerText || ''"))
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(300)
        if await pg.query_selector("[data-preset='rockfish']"):
            await pg.evaluate("document.querySelector(\"[data-preset='rockfish']\").click()"); await pg.wait_for_timeout(500)
            hrefs = await pg.evaluate("[...document.querySelectorAll('#tip a')].map(a => a.href)"); check('rockfish tip links to the groundfish page', hrefs == ['https://wildlife.ca.gov/Fishing/Ocean/Regulations/Groundfish-Summary'], hrefs)
        else: check('rockfish button found', False)
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300); await plan_form(pg); await pg.select_option("#planFish", "Sheephead"); await pg.select_option("#planRange", "15"); await pg.click("#planGo")
        await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(500)
        hrefs = await pg.evaluate("[...document.querySelectorAll('#planOut a')].map(a => a.href).filter(h => h.includes('wildlife.ca.gov'))"); check('the Plan\'s rule line links to CDFW', hrefs == ['https://wildlife.ca.gov/Fishing/Ocean/Regulations/Fishing-Map/Southern'], hrefs)

        # 4. a restore with a catch photo that won't store
        pg, errs = await page({})
        await pg.evaluate("t => sfcT.imp.restore(t).catch(e => { window.restoreErr = String(e); })", json.dumps(BACKUP)); await pg.wait_for_timeout(1200)
        check('restore did not stop with an error', not await pg.evaluate("window.restoreErr || ''"), await pg.evaluate("window.restoreErr || ''"))
        check('spots and routes were saved', len(await pg.evaluate(saved('marks'))) == 2 and len(await pg.evaluate(saved('routes'))) == 1, await pg.evaluate(saved('marks')))
        check('both catches came back, the bad photo left off', await pg.evaluate(LOG) == [['c1', False], ['c2', False]], await pg.evaluate(LOG))
        t = await pg.evaluate(toast); check('the note says what failed', '1 photo' in t and 'restore the same file again' in t, t[:260])
        good = dict(BACKUP, photos={"p1": "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"})
        await pg.evaluate("t => sfcT.imp.restore(t)", json.dumps(good)); await pg.wait_for_timeout(1200)
        check('running it again fills in the photo, with no duplicates', await pg.evaluate(LOG) == [['c1', True], ['c2', False]] and len(await pg.evaluate(saved('marks'))) == 2, await pg.evaluate(LOG))
        check('no page errors (restore)', not errs, errs[:2])
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
