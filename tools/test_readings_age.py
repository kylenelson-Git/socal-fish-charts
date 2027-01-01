"""An old reading never reads as now (requirement: release 0.36.82, readings 3, 4, 7 and 8d, 8e; Dec 25, 2026).
3. under a warning Home's Wind keeps an old station reading's age, in the second line and in what a screen reader hears; waves and water say theirs aloud too. It fits at 320 px
4. the ocean model's current is no reading 12 hours after its own last hour: not on Home, a tap, the map or under a depth, and a catch isn't saved with it
7. an hour picked in the Wind view stays that hour when a newer wind map comes in, or goes to the nearest one there is, by name
8. marine text over 12 hours old starts with when it was written; a station reading from the future isn't used; wind without a direction reads without "from"
The stations, the Weather Service and the newer wind maps are made up; the phone is test_forecast_age.py's.
    python3 tools/run_gate.py --only test_readings_age.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_readings_age.py [address] [part ...])"""
import asyncio, datetime, json, os, re, sys, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
import test_forecast_age as F, test_plan_old_forecast as T
from test_plan_old_forecast import BASE, FIX, H, check, iso
SHOTS = os.environ.get("TEST_SHOTS", "")   # a folder: pictures for a person to look at
WIND = json.load(urllib.request.urlopen(BASE + "data/wind.json"))
z = lambda t: t.strftime('%Y-%m-%dT%H:%MZ')
MODEL = datetime.datetime(2026, 12, 11, 17, tzinfo=T.UTC)   # the pinned ocean model's last hour at the surface; at 50, 100 and 200 ft it is two hours before
BANKS = (33.0, -119.6)   # open water past the radar, where only the model says anything


def station(at, wind=None, waves=None, water=None, id='46999', name='Test buoy', lat=33.42, lon=-117.75, dir=180, gust=None):   # wind, waves, water: how many hours before `at` each was read
    s = {'id': id, 'name': name, 'lat': lat, 'lon': lon}
    if wind is not None: s.update(windKn=6, windDir=dir, gustKn=gust, windT=z(at - wind * H))
    if waves is not None: s.update(waveFt=3.2, waveS=12, waveDir=270, waveT=z(at - waves * H))
    if water is not None: s.update(waterF=61.4, waterT=z(at - water * H))
    return s


class Phone(F.Phone):
    """stations: data/now.json's, or None for the pinned ones. map_: data/wind.json as it is served, or None. look: day, night or sun."""
    def __init__(s, stations=None, now=FIX, **k): super().__init__(now, **{'age': 1, **k}); s.stations, s.map_, s.live, s.marine = stations, None, None, (1, 'Tonight')
    async def nws(s, r):
        u = r.request.url
        if s.signal and '/zones/coastal/' in u: s.asked.append(u); return await r.fulfill(json={'properties': {'updated': iso(s.now - s.marine[0] * H) if s.marine[0] is not None else None, 'periods': [{'name': n, 'detailedForecast': 'W wind 5 kt. Seas 2 ft.'} for n in (s.marine[1], 'Saturday', 'Saturday Night', 'Sunday')]}}, headers={'Access-Control-Allow-Origin': '*'})
        if s.signal and s.live and '/observations/latest' in u: return await r.fulfill(json={'properties': {'timestamp': iso(s.live), 'windSpeed': {'value': 18.52, 'qualityControl': 'V'}, 'windDirection': {'value': 270}, 'windGust': {'value': None}, 'visibility': {'value': 16000}, 'textDescription': 'Clear'}}, headers={'Access-Control-Allow-Origin': '*'})
        await super().nws(r)
    async def windmap(s, r):
        if s.map_ and s.signal: return await r.fulfill(json=s.map_)
        await super().windmap(r)
    async def open(s, b, port=0, vp=(390, 844), scale=1):
        async def file(r): await (r.fulfill(json={'built': z(s.now), 'stations': s.stations, 'qc': {}}) if s.signal and s.stations is not None else r.continue_() if s.signal else r.abort())
        async def gone(r): await (r.continue_() if s.signal else r.abort())
        class B:
            async def new_context(_, **k):
                c = await b.new_context(**{**k, 'device_scale_factor': scale}); await c.route('**/data/**', gone); await c.route('**/data/now.json*', file); return c
        await super().open(B(), vp)
        if port: await s.port(port)
        return s
    async def words(s): return await s.pg.evaluate("document.querySelector('#line').getAttribute('aria-label')")
    async def tick(s, t): s.now = t; await s.pg.clock.set_system_time(t); await s.pg.evaluate("sfcT.layers.tick()"); await s.pg.wait_for_timeout(700)
# what on Home's line runs into something: a word past its own cell's end and into the next, off the tile, or cut
FIT = """() => { const tile = document.querySelector('#mapTile').getBoundingClientRect(), out = [], cells = [...document.querySelectorAll('#line .hcell')], box = e => { const r = document.createRange(); r.selectNodeContents(e); return [...r.getClientRects()].filter(x => x.width > 0); };
  const T = cells.map(c => [...c.querySelectorAll('.hlab, .hval, .hsub')].flatMap(e => box(e).map(b => [e.textContent, b])));
  T.forEach((l, i) => l.forEach(([w, b]) => { if (b.left < tile.left || b.right > tile.right || b.bottom > tile.bottom + .5) out.push(w + ' leaves the tile'); for (const [w2, b2] of T[i + 1] || []) if (b.right > b2.left - 1 && b.top < b2.bottom && b2.top < b.bottom) out.push(w + ' runs into ' + w2);
    for (const [w2, b2] of l) if (w2 !== w && b.left < b2.right && b2.left < b.right && b.top + 2 < b2.bottom && b2.top + 2 < b.bottom) out.push(w + ' lies on ' + w2); }));
  const line = document.querySelector('#line'); for (let e = line; e && e.id !== 'home'; e = e.parentElement) { const c = getComputedStyle(e), r = e.getBoundingClientRect(); if (c.overflowY !== 'visible' || c.overflowX !== 'visible') for (const l of T) for (const [w, b] of l) if (b.bottom > r.bottom + .5 || b.right > r.right + .5) out.push(w + ' is cut'); }
  return [...new Set(out)]; }"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        shot = lambda f, n: f.pg.screenshot(path=f"{SHOTS}/{n}.png") if SHOTS else asyncio.sleep(0)

        async def s_station():   # 3
            f = Phone([station(FIX, 8, 8, 8)]); f.gale = True; await f.open(b); await f.until("!!document.querySelector('#line .hsub2')"); w = await f.pg.evaluate(F.CELL, 'Wind'); said = (await f.words()).lower()
            check("3_under_a_gale_the_old_reading_keeps_its_age", w['sub'] == ['Gale warning', 'Station S 6 KN, 8 h old'], w)
            check("3_its_age_is_spoken", 'gale warning' in said and 'light s wind 6 knots, 8 hours old' in said, said); check("3_and_the_waves_and_the_waters", 'waves 3.2 feet at 12 seconds, 8 hours old' in said and 'water 61.4 degrees, 8 hours old' in said, said)
            await f.go('plan'); s = (await f.pg.evaluate("document.querySelector('[data-card=now] .hcbtn').getAttribute('aria-label')")).lower(); check("3_plans_now_card_says_the_same", s.count('8 hours old') == 3, s); await f.ctx.close()
            f = Phone([station(FIX, 1, 1, 1)]); f.gale = True; await f.open(b); await f.until("!!document.querySelector('#line .hsub2')"); w = await f.pg.evaluate(F.CELL, 'Wind'); said = await f.words()
            check("3_a_reading_of_an_hour_ago_has_no_age", w['sub'] == ['Gale warning', 'Station S 6 KN'] and ' old' not in said, [w, said]); await f.ctx.close()
            f = await Phone([station(FIX, 5, 5, 5)]).open(b); w = await f.pg.evaluate(F.CELL, 'Wind'); said = await f.words(); check("3_with_no_warning_it_is_spoken_too", w == {'val': 'S 6 KN', 'sub': ['5 h old'], 'old': True} and said.count('5 hours old') == 3, [w, said]); await f.ctx.close()

        async def s_fit():   # 3: 320 px up, in every case with a long line
            for name, k, gale in (('station', {'stations': [station(FIX, 11, 11, 11)]}, True), ('forecast', {'stations': [], 'age': 13}, False), ('forecast_gale', {'stations': [], 'age': 17}, True)):
                f = Phone(**k); f.gale = gale; await f.open(b, vp=(320, 568)); await f.until("!!document.querySelector('#line .hsub2')" if gale else "document.querySelector('#line').innerText.includes('h old')")
                for vp in ((320, 568), (360, 640), (390, 844), (430, 932)):
                    for look in ('day', 'sun'):
                        await f.pg.set_viewport_size({'width': vp[0], 'height': vp[1]}); await f.pg.evaluate("v => { sfcT.S.screen = v; sfcT.screenApply(); sfcHome('draw'); }", look); await f.pg.wait_for_timeout(250); bad = await f.pg.evaluate(FIT)
                        check(f"3_{name}_fits_{vp[0]}_{look}", not bad, bad); await shot(f, f"3-readings-{name}-{vp[0]}-{look}")
                await f.ctx.close()

        async def s_model():   # 4
            CUR = "([a, o]) => { const c = sfcT.curAt(a, o), d = sfcT.curAt(a, o, 'day'); return [c && c.model ? 'model' : c ? 'radar' : null, d && d.model ? 'model' : d ? 'radar' : null]; }"
            f = await Phone().open(b); await f.pg.wait_for_function("() => (!!sfcT.C)", timeout=20000); await f.go('map'); pg = f.pg
            await pg.evaluate("([a, o]) => { sfcT.S.cur = 'now'; sfcT.S.curDepth = 50; sfcT.map.setView([a, o], 9, { animate: false }); sfcT.layers.apply(); sfcHome('draw'); sfcT.layers.tick(); }", BANKS); await pg.wait_for_timeout(700)
            btn = "[document.querySelector('#curDay').innerText.replace(/\\s+/g, ' ').trim(), document.querySelector('#curDay').getAttribute('aria-label')]"; DRAWN = "[...sfcT.map.getPane('cur').querySelectorAll('canvas')].some(c => c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(x => x))"
            tap = lambda: pg.evaluate("async ([a, o]) => { sfcT.short.tap(a, o); await new Promise(r => setTimeout(r, 300)); const t = [document.querySelector('#rdCur').innerText, (document.querySelector('#rdCurDeep') || {}).innerText || '']; document.querySelector('#readout .x').click(); return t; }", list(BANKS))
            a, l, d, t = await pg.evaluate(CUR, list(BANKS)), await pg.evaluate(btn), await f.until(DRAWN), await tap(); check("4_fresh_the_model_is_there", a == ['model', 'model'] and l[1].startswith("Currents: Now, 50 ft") and d and 'Model estimate' in t[0] and '50 ft' in t[1], [a, l, d, t]); await shot(f, '3-readings-50ft-fresh')
            await f.tick(MODEL + 11.5 * H); a = await pg.evaluate(CUR, list(BANKS)); check("4_under_12_hours_the_surface_is_still_there", a == ['model', 'model'], a)
            await f.tick(MODEL + 9.5 * H); l = await pg.evaluate(btn); check("4_at_a_depth_11_and_a_half_hours_old_it_still_shows", '50 ft' in l[0] and 'Too old' not in l[0] and await pg.evaluate(DRAWN), l)
            await f.tick(MODEL + 10.5 * H); l, d, t = await pg.evaluate(btn), await pg.evaluate(DRAWN), await tap(); key = await f.text('#legend')
            check("4_at_a_depth_past_12_hours_the_button_doesnt_say_now", 'Now' not in l[0] and 'now' not in l[1] and '50 ft' in l[0] and 'Too old' in l[0], l); check("4_no_old_arrows_at_a_depth", not d, d); check("4_no_old_depth_in_a_tap", '50 ft' not in t[1], t); check("4_the_key_doesnt_say_now_either", 'ft now' not in key, key); await shot(f, '3-readings-50ft-old')
            await f.tap('#curDay'); await pg.wait_for_timeout(400); s = await f.text('#wbShelf'); check("4_nor_the_row_of_days", 'Now' not in s and '50 ft' in s, s); await f.tap('#curDay')
            await pg.evaluate("() => { sfcT.S.curDepth = 0; sfcT.layers.apply(); }"); await f.tick(MODEL + 11.9 * H); d = await f.until(DRAWN); c = await pg.evaluate("sfcT.num.cond(%f, %f).then(c => c.cur || null)" % BANKS); check("4_a_catch_at_the_banks_has_the_models_current", d and c and c.get('model'), [d, c])
            await f.tick(MODEL + 12.2 * H); a, d, t = await pg.evaluate(CUR, list(BANKS)), await pg.evaluate(DRAWN), await tap(); check("4_past_12_hours_it_is_no_reading", a == [None, None] and 'Model estimate' not in t[0], [a, t]); check("4_and_its_arrows_go_on_an_open_screen", not d, d)
            c = await pg.evaluate("sfcT.num.cond(%f, %f).then(c => c.cur || null)" % BANKS); check("4_a_catch_isnt_saved_with_it", c is None, c); check("4_no_errors", not f.errs, f.errs); await f.ctx.close()
            f = await Phone().open(b, port=4); f.signal = False; await f.tick(FIX + 30 * H); await f.go('plan'); await f.pg.wait_for_timeout(500); t = await f.text('[data-card="cur"]'); check("4_plans_current_card_has_no_model_number_after_30_hours", 'Model' not in t and not re.search(r"uphill|downhill", t, re.I), t); await f.ctx.close()

        def newer(drop, hours, built):   # a newer wind map: its first `drop` hours are gone and every hour is `hours` later
            w = json.loads(json.dumps(WIND)); w['built'] = iso(built)
            for g in (w, w['far']):
                g['t'] = [iso(datetime.datetime.fromisoformat(t) + hours * H) for t in g['t'][drop:]]
                for k in 'sgdwrxpq':
                    if k in g: g[k] = g[k][drop:]
            return w
        async def s_hour():   # 7: hours are San Diego's; the pinned map's are 11 AM, 2 PM, 5 PM ...
            f = Phone(); f.map_ = newer(0, 0, FIX - .6 * H); await f.open(b); await f.go('map'); pg = f.pg; await pg.evaluate("document.querySelector('[data-mode=wind]').click()")
            await f.until("!document.querySelector('#wxBar').hidden"); lab = lambda: pg.evaluate("document.querySelector('#wxLabel').textContent"); pick = lambda i: pg.evaluate("i => { const e = document.querySelector('#wxSlider'); e.value = i; e.dispatchEvent(new Event('input', { bubbles: true })); }", i)
            async def comes(w, h): f.map_ = w; n = await pg.evaluate("sfcT.W.built"); await f.wake(FIX + h * H, 300); await f.until(f"sfcT.W.built !== {json.dumps(n)}"); await pg.wait_for_timeout(300); return await lab()
            await pick(6); l = await lab(); check("7_an_hour_is_picked", l.startswith('Sat 5 AM'), l)
            l = await comes(newer(2, 0, FIX + 1 * H), 1.1); i = await pg.evaluate("document.querySelector('#wxSlider').value"); check("7_the_same_hour_after_a_newer_map", l.startswith('Sat 5 AM') and i == '4', [l, i])
            l = await comes(newer(2, 1, FIX + 2 * H), 2.2); check("7_its_hours_differ_the_nearest_one_by_name", l.startswith('Sat 6 AM'), l)
            l = await comes(newer(6, 0, FIX + 3 * H), 3.3); check("7_back_to_the_hours_as_they_were_the_nearest", l.startswith('Sat 5 AM'), l)
            l = await comes(newer(9, 0, FIX + 4 * H), 4.4); check("7_the_hour_is_gone_the_nearest_one_by_name", re.match(r"Sat 2 PM", l), l); await f.ctx.close()
            f = Phone(); f.map_ = newer(0, 0, FIX - .6 * H); await f.open(b); await f.go('map'); pg = f.pg; await pg.evaluate("document.querySelector('[data-mode=wind]').click()"); await f.until("!document.querySelector('#wxBar').hidden")
            f2 = Phone(); f2.map_ = newer(0, 0, FIX - 30 * H); await f2.open(b, vp=(320, 568)); await f2.go('map'); await f2.pg.evaluate("document.querySelector('[data-mode=wind]').click()"); await f2.until("document.querySelector('#btnFc').getClientRects().length > 0 && document.querySelector('#wxLabel').textContent")   # built 30 hours ago: its hours are only a forecast from yesterday
            o = await f2.pg.evaluate("(() => { const b = document.querySelector('#btnFc'); return [b.innerText.replace(/\\s+/g, ' '), b.getAttribute('aria-label'), [...b.children].every(e => e.scrollWidth <= b.clientWidth)]; })()"); check("7_an_old_wind_map_says_its_day_on_the_folded_button", 'From Thu' in o[0] and 'Now' not in o[0] and 'wind forecast from Thu' in o[1] and o[2], o); await shot(f2, '7-readings-old-map-320')
            await f2.pg.evaluate("document.querySelector('#btnFc').click()"); await f2.until("!document.querySelector('#wxBar').hidden")
            o = await f2.pg.evaluate("(() => { const e = document.querySelector('#wxLabel'), r = document.createRange(), p = e.closest('.wxmid').getBoundingClientRect(); r.selectNodeContents(e); const q = r.getBoundingClientRect(); return [e.innerText, q.left >= p.left - 1 && q.right <= p.right + 1 && q.bottom <= document.querySelector('#wxBar').getBoundingClientRect().bottom, [q.left, q.right, p.left, p.right]]; })()"); check("7_and_beside_its_hours", 'forecast from Thu' in o[0] and 'now' not in o[0] and o[1], o); await shot(f2, '7-readings-old-map-open-320')
            row = "(() => { sfcT.short.tap(33.2, -117.75); const m = document.querySelector('#readout'); m.querySelectorAll('details').forEach(d => d.open = true); const t = [...m.querySelectorAll('.fine')].map(e => e.textContent.trim()).filter(t => /^NWS (offshore )?forecast/.test(t)); document.querySelector('#readout .x').click(); return t; })()"
            t = await f2.pg.evaluate(row); check("7_and_in_the_panels_wind_row", len(t) == 1 and 'made Thu' in t[0] and '(now)' not in t[0], t); f3 = await Phone().open(b); await f3.go('map'); await f3.pg.evaluate("document.querySelector('[data-mode=wind]').click()"); await f3.until("document.querySelector('#wxLabel').textContent"); t = await f3.pg.evaluate(row); check("7_a_fresh_one_is_now", len(t) == 1 and '(now)' in t[0] and 'made' not in t[0], t); await f3.ctx.close(); await f2.ctx.close()
            l = await comes(newer(0, 1, FIX + 1 * H), 1.1); check("7_with_none_picked_it_stays_at_now", 'now' in l, l); check("7_no_errors", not f.errs, f.errs); await f.ctx.close()

        async def s_marine():   # 8d
            f = Phone(); f.marine = (1, 'Today'); await f.open(b); await f.go('plan'); await f.tap('[data-card="wind"] .hcbtn'); await f.until("/W wind 5 kt/.test(document.querySelector('#mfText').innerText)"); t = await f.text('#mfText'); check("8_marine_fresh_says_nothing_first", t.startswith('Today:'), t[:200]); f.signal = False
            await f.tick(FIX + 10 * H); t = await f.text('#mfText'); check("8_marine_11_hours_old_neither", t.startswith('Today:'), t[:200])
            await f.tick(FIX + 12 * H); t = await f.text('#mfText'); check("8_marine_old_starts_with_its_day_on_an_open_screen", t.startswith('Written Fri, Dec 11, so its “Today” is that day. Today: W wind 5 kt'), t[:200]); await shot(f, '3-readings-marine-old'); await f.ctx.close()
            f = Phone(); f.marine = (14, 'Tonight'); await f.open(b); await f.go('plan'); await f.tap('[data-card="wind"] .hcbtn'); await f.until("/W wind 5 kt/.test(document.querySelector('#mfText').innerText)"); t = await f.text('#mfText'); check("8_marine_written_last_night", t.startswith('Written Thu, Dec 10, so its “Tonight” is that night. Tonight:'), t[:200]); await f.ctx.close()
            f = Phone(); f.marine = (14, 'Friday'); await f.open(b); await f.go('plan'); await f.tap('[data-card="wind"] .hcbtn'); await f.until("/W wind 5 kt/.test(document.querySelector('#mfText').innerText)"); t = await f.text('#mfText'); check("8_marine_with_a_named_day_only_its_time", t.startswith('Written Thu, Dec 10. Friday:'), t[:200]); await f.ctx.close()

        async def s_future():   # 8e
            far = dict(id='46998', name='Farther buoy', lat=33.30, lon=-117.80); facts = lambda f: f.pg.evaluate("document.querySelector('#nowFacts').textContent")
            f = await Phone([station(FIX, -5, -5, -5), station(FIX, 1, 1, 1, **far)]).open(b)
            # The station card can paint before Home has replaced its spoken loading text.
            await f.until("document.querySelector('#nowFacts').textContent && !/loading/i.test(document.querySelector('#line').getAttribute('aria-label') || 'loading')")
            t, said = await facts(f), await f.words(); check("8_a_reading_from_the_future_isnt_used_the_next_one_is", 'Test buoy' not in t and t.count('Farther buoy') == 3 and '61.4' in said, [t, said])
            c = await f.pg.evaluate("sfcT.num.cond(33.42, -117.75)"); check("8_nor_saved_with_a_catch", all((c.get(k) or {}).get('at') == 'Farther buoy' for k in ('wind', 'waves', 'buoy')), c); await f.ctx.close()
            f = await Phone([station(FIX, -5, -5, -5)]).open(b)
            # With no usable station, wait for the wind and wave forecasts before checking both values.
            await f.until(f"['Wind','Waves'].every(k => ({F.CELL})(k)?.sub.includes('Forecast'))")
            t = await facts(f); w = [await f.pg.evaluate(F.CELL, k) for k in ('Wind', 'Waves')]; q = await f.pg.evaluate("document.querySelector('#qcNote').textContent"); check("8_only_a_reading_from_the_future_is_none", 'Test buoy' not in t and w[0]['sub'] == ['Forecast'] and w[1]['val'] == '2 FT' and w[1]['sub'] == ['Forecast'] and 'over 12 hours old' not in q, [t, w, q]); await f.ctx.close()
            f = await Phone([station(FIX, -.1, -.1, -.1)]).open(b); t = await facts(f); check("8_six_minutes_ahead_is_a_clock_a_little_off", t.count('Test buoy') == 3, t); await f.ctx.close()
            f = await Phone([station(FIX, 1, 1, 1, dir=None), station(FIX, 1, id='46997', name='Outer buoy', lat=33.2, lon=-117.9, dir=None, gust=23)]).open(b); t = await facts(f); w = await f.pg.evaluate(F.CELL, 'Wind'); check("8_wind_without_a_direction", 'Offshore wind6 kn, gusts 23' in t and 'from ,' not in t and 'from undefined' not in t and w['val'] == '6 KN', [t, w]); await f.ctx.close()
            for name, live, shown in (('2_hours_ahead', FIX + 2 * H, False), ('an_hour_ago', FIX - 1 * H, True)):
                f = Phone([]); f.live = live; await f.open(b, port=2); await f.go('plan'); await f.pg.wait_for_timeout(300); await f.pg.evaluate("sfcHome('show', 'plan')"); ok = await f.until("/Live wind/.test(document.querySelector('#liveWind').textContent)", 4000); check(f"8_a_live_station_{name}", ok == shown, await f.pg.evaluate("document.querySelector('#liveWind').textContent.slice(0, 300)")); await f.ctx.close()

        async def s_zones():   # past the coastal forecast zones there are no warnings to check, and the map's panel says so
            f = await Phone().open(b); await f.go('map'); say = lambda a, o: f.pg.evaluate("async ([a, o]) => { sfcT.num.tap(a, o); await new Promise(r => setTimeout(r, 700)); const z = document.querySelector('#rdZone'), t = z && z.checkVisibility() ? z.innerText.replace(/\\s+/g, ' ').trim() : ''; return t; }", [a, o])
            for name, at, on in (('tanner', (32.697, -119.130), True), ('butterfly', (32.3567, -118.2583), True), ('south_of_san_clemente_island', (32.5037, -118.6811), True), ('cortes', (32.4804, -119.2154), True), ('sixtymile', (32.077, -118.2555), True), ('beside_catalina', (33.358, -118.332), False), ('beside_san_clemente', (32.83, -118.36), False), ('beside_san_nicolas', (33.215, -119.50), False), ('beside_santa_cruz', (33.96, -119.75), False), ('beside_santa_rosa', (33.99, -120.05), False), ('beside_san_miguel', (34.02, -120.33), False), ('dana_point', (33.42, -117.75), False), ('catalina', (33.29, -118.27), False), ('mexico', (32.30, -117.55), False), ('san_diego_bay', (32.62, -117.12), False), ('on_san_clemente_island', (32.90, -118.48), False)):
                t = await say(*at); check(f"9_{name}", ('Warnings not checked here: this is past the coastal forecast zones' in t and 'offshore forecast' in t) if on else t == '', t)
                if name == 'tanner': await shot(f, '9-readings-tanner')
            check("9_no_errors", not f.errs, f.errs); await f.ctx.close()

        async def s_years():   # the Copernicus credit has the year of the data, not the phone's
            f = await Phone(now=datetime.datetime(2027, 1, 3, 20, 15, tzinfo=T.UTC)).open(b); y = "['#cyear', '#cyear2'].map(s => document.querySelector(s).textContent)"; a = await f.pg.evaluate(y); check("10_decembers_pictures_are_2026s", a == ['2026', '2026'], a); await f.ctx.close()

            # The water and kelp images can straddle New Year independently.
            for name, days, start, end, want in (
                ('water', ['Dec 30', 'Dec 31', 'Jan 1'], '2026-12-06', '2026-12-31', ['2026–2027', '2026']),
                ('kelp', ['Jan 1', 'Jan 2'], '2026-12-06', '2027-01-01', ['2027', '2026–2027']),
                ('both', ['Dec 28', 'Jan 2'], '2026-12-22', '2027-01-02', ['2026–2027', '2026–2027']),
            ):
                f = await Phone(now=datetime.datetime(2027, 1, 3, 20, 15, tzinfo=T.UTC)).open(b)
                # Loading kelp refreshes both credits from the chart on the phone.
                await f.pg.evaluate("days => { sfcT.D.built = '2027-01-03T18:00Z'; sfcT.D.chl.days = days; }", days)
                await f.pg.route("**/data/kelp.json*", lambda r: r.fulfill(json={'from': start, 'to': end, 'tiles': []}))
                await f.pg.evaluate("sfcT.layers.S.mode = 'gray'; sfcT.mapNow.setZoom(14, {animate:false}); sfcT.layers.apply()")
                await f.until(f"JSON.stringify({y}) === JSON.stringify({json.dumps(want)})")
                a = await f.pg.evaluate(y)
                check(f"10_sentinel_year_boundary_{name}", a == want and not f.errs, [a, f.errs])
                await f.ctx.close()

        only = sys.argv[2:]
        for name, job in (('station', s_station), ('fit', s_fit), ('model', s_model), ('hour', s_hour), ('marine', s_marine), ('future', s_future), ('zones', s_zones), ('years', s_years)):
            if only and name not in only: continue
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        await b.close()
    print(f"{T.passes} passed, {len(T.fails)} failed" + (f": {T.fails}" if T.fails else "")); sys.exit(1 if T.fails else 0)
if __name__ == '__main__': asyncio.run(main())
