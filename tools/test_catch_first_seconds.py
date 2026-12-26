"""A fish tapped in the first seconds on a weak signal gets its readings, and a catch or a spot gets the boat's own newest place (second bug hunt, Dec 25, 2026: CT1, CT2, CT3, CT5, CT6)
Every catch, spot and position here is invented.
    python3 tools/run_gate.py --only test_catch_first_seconds.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_catch_first_seconds.py)"""
import asyncio, datetime, json, re, sys
from playwright.async_api import async_playwright
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: 12:15 PM Pacific
SEA, SEA2 = (33.29, -118.27), (33.31, -118.29)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
# GPS that answers when the test says so. go: every request waiting; boat: the ones that follow the boat; ago: measured that many seconds ago; at: with this very stamp
GEO = """(() => { const w = [], on = new Map(); let n = 0; const at = (a, b, ago = 0, stamp = 0) => ({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null, altitude: null }, timestamp: stamp || Date.now() - ago * 1000 });
  window.__geo = { n: 0, wait: () => w.length, on: () => on.size, go: (...a) => { for (const [ok] of w.splice(0)) ok(at(...a)); }, boat: (...a) => { for (const [ok] of on.values()) ok(at(...a)); }, no: () => { for (const [, no] of w.splice(0)) no && no({ code: 2, message: 'no fix' }); } };
  const g = { getCurrentPosition: (ok, no) => { __geo.n++; w.push([ok, no]); }, watchPosition: (ok, no) => { on.set(++n, [ok, no]); return n; }, clearWatch: i => on.delete(i) };
  Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g }); })();"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => { o.result.close(); r(q.result); }; q.onerror = () => r([]); }; })"
CARD = "!!document.querySelector('#savedCard') && !document.querySelector('#savedCard').hidden"
WATER = ('port', 'sst', 'cur', 'wind')
fish = lambda s: f'#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="{s}"]'
near = lambda e, at, d=2e-5: bool(e) and e["lat"] is not None and abs(e["lat"] - at[0]) < d and abs(e["lon"] - at[1]) < d


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(gate=None, ready=True):   # gate: { 'open': Event } holds everything under data/ until it's set; its 'bad' True: those requests fail instead
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', locale='en-US')
            await ctx.add_init_script(GEO + """try { if (!localStorage.getItem('sfc.test')) { for (const [k, v] of Object.entries({ test: '1', state: '{"screen":"day","port":0}', ver: '"0.36.46"', portSet: '1', tipsSeen: '1', lastBackup: '%d' })) localStorage.setItem('sfc.' + k, v); } } catch (e) {}""" % int(FIX.timestamp() * 1000))
            pg = await ctx.new_page(); pg.set_default_timeout(15000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            await pg.clock.set_system_time(FIX)
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); await pg.route("**/sw.js", lambda r: r.abort())
            if gate is not None:
                async def held(r):
                    try:
                        if gate.get('only') and not any(x in r.request.url for x in gate['only']): await r.continue_(); return
                        if gate.get('bad'): await r.abort(); return
                        await gate['open'].wait(); await r.continue_()
                    except Exception: pass   # (the page was closed meanwhile)
                await pg.route(lambda u: u.startswith(BASE) and '/data/' in u, held)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000)
            if ready: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            else: await until(pg, "document.querySelector('#btnCatch').checkVisibility() && !!document.querySelector('#btnCatch').onclick", 60000)
            await calm(pg); return ctx, pg
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def until(pg, js, ms=15000):
            for _ in range(ms // 100):
                if await pg.evaluate(js): return True
                await pg.wait_for_timeout(100)
            return False
        async def logs(pg): return sorted(await pg.evaluate(LOGS), key=lambda e: e["t"])
        async def last(pg, ok, ms=40000):   # the newest catch, once it is as wanted (or as it is when the time's up)
            for _ in range(ms // 200):
                l = await logs(pg)
                if l and ok(l[-1]): break
                await pg.wait_for_timeout(200)
            return l[-1] if l else None
        calm = lambda pg: pg.evaluate("() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 800)))")   # a form or a card takes no tap until 0.6 s after it is on the screen
        clock = lambda pg, s: pg.clock.set_system_time(FIX + datetime.timedelta(seconds=s))
        async def new(pg, sel='#btnCatch'): await pg.evaluate("s => document.querySelector(s).click()", sel); await until(pg, "!document.querySelector('#logForm').hidden"); await calm(pg)
        async def tapped(pg, s="Yellowtail"): await pg.tap(fish(s)); ok = await until(pg, CARD); await calm(pg); return ok
        async def filled(pg, ms=30000): return await until(pg, CARD + " && document.querySelector('#savedCard').dataset.done === '1'", ms)
        ask = lambda pg, n: until(pg, f"__geo.n >= {n} && __geo.wait() > 0")
        full = lambda e: "pend" not in e["cond"] and all(k in e["cond"] for k in WATER)

        async def note(pg, ll): await pg.evaluate("document.querySelector('#lfMove').click()"); await pg.evaluate("document.querySelector('#lfWays [data-way=type]').click()"); await pg.fill('#lfLL', ll); await pg.evaluate("document.querySelector('#lfLLUse').click()")

        async def s_weak():   # CT1: the app's data still on its way when the fish is tapped
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False)
            await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); ok = await tapped(pg); await pg.wait_for_timeout(1500); e = (await logs(pg))[0]
            check("1_saved_at_once_with_its_place", ok and near(e, SEA) and e["t"].startswith("2026-12-11T20:15"), e); check("1_the_card_waits_for_the_water", await T(pg, '#svLine') != '' and 'reading the water' in await T(pg, '#svLine') and e["cond"].get("pend") is True, [await T(pg, '#svLine'), e["cond"]])
            gate['open'].set(); e = await last(pg, lambda e: "pend" not in e["cond"]); check("1_and_gets_its_readings_when_the_data_is_here", full(e) and near(e, SEA), e); ok = await filled(pg); check("1_the_card_shows_them", ok and re.search(r'\d\d(\.\d)?°F', await T(pg, '#svLine')), await T(pg, '#svLine'))
            check("1_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_weak_details():   # and a note added meanwhile doesn't cost them
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False)
            await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await until(pg, "!/Finding/.test(document.querySelector('#svLine').textContent)"); await pg.tap('#svDetails'); await until(pg, "!document.querySelector('#logForm').hidden"); await calm(pg)
            await pg.fill('#lfNotes', 'on the drift'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden"); gate['open'].set(); e = await last(pg, lambda e: full(e), 25000)
            check("2_a_note_saved_meanwhile_keeps_the_readings_coming", full(e) and e["notes"] == 'on the drift' and near(e, SEA), e); check("2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_form():   # the whole form, saved before the data is in
            save = lambda pg: pg.evaluate("document.querySelector('#lfSave').click()"); shut = lambda pg: until(pg, "document.querySelector('#logForm').hidden")
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.tap('#lfMore'); await calm(pg); await pg.evaluate("s => document.querySelector(s).click()", fish("Yellowtail")); await save(pg); await shut(pg)
            gate['open'].set(); e = await last(pg, full, 25000); check("8_a_catch_from_the_whole_form_gets_its_readings_too", full(e) and near(e, SEA), e); check("8_no_errors", not pg.errs, pg.errs); await ctx.close()
            # tapped, then its place set by hand while GPS and the data are still on their way: the place by hand stays, with its own water
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False); await new(pg); await tapped(pg); await pg.evaluate("document.querySelector('#svDetails').click()"); await until(pg, "!document.querySelector('#logForm').hidden"); await calm(pg); await note(pg, '33.50, -118.20'); await save(pg); await shut(pg)
            await pg.evaluate("__geo.wait() && __geo.go(33.29, -118.27)"); await pg.wait_for_timeout(500); gate['open'].set(); e = await last(pg, full, 25000)
            check("8_a_place_set_by_hand_meanwhile_stays", near(e, (33.5, -118.2)) and e["src"] == 'typed', e); check("8_and_has_that_places_readings", full(e) and e["cond"]["port"]["nm"] < 28, e["cond"]); await ctx.close()
            # GPS answered first, then the place was corrected
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await pg.evaluate("document.querySelector('#svDetails').click()"); await until(pg, "!document.querySelector('#logForm').hidden"); await calm(pg); await note(pg, '33.50, -118.20'); await save(pg); await shut(pg)
            gate['open'].set(); e = await last(pg, full, 25000); check("8_a_place_corrected_meanwhile_too", full(e) and near(e, (33.5, -118.2)) and e["cond"]["port"]["nm"] < 28, e); await ctx.close()
            # saved with no position on purpose: none is put in
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False); await new(pg); await pg.evaluate("__geo.no()"); await pg.tap('#lfMore'); await calm(pg); await pg.evaluate("s => document.querySelector(s).click()", fish("Yellowtail")); await save(pg); await shut(pg); n = await pg.evaluate("__geo.n")
            gate['open'].set(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500); e = (await logs(pg))[0]; check("8_saved_without_a_place_none_is_put_in", e["lat"] is None and "pend" not in e["cond"] and await pg.evaluate("__geo.n") == n, e); await ctx.close()

        async def s_open():   # the whole form open while the data comes, and an older catch edited meanwhile
            for name, only in (('nothing_in_yet', None), ('the_chart_in', ('currents', 'now.json'))):
                gate = {'open': asyncio.Event(), **({'only': only} if only else {})}; ctx, pg = await page(gate, ready=False); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.tap('#lfMore'); await pg.wait_for_timeout(7000); gate['open'].set()
                await until(pg, "/kn|mph/i.test(document.querySelector('#lfCond').innerText)", 12000); await pg.evaluate("s => document.querySelector(s).click()", fish("Yellowtail")); await pg.evaluate("document.querySelector('#lfSave').click()"); await until(pg, "document.querySelector('#logForm').hidden"); e = await last(pg, full, 15000)
                check(f"11_a_form_open_since_before_the_data_has_it_when_saved_{name}", full(e) and near(e, SEA), e); await ctx.close()
            OLD = {"id": "old1", "v": 1, "t": "2026-12-11T19:15:00.000Z", "lat": 33.29, "lon": -118.27, "src": "gps", "species": "Halibut", "count": 1, "kept": "kept", "size": None, "bait": "", "method": "", "notes": "", "photo": None, "cond": {"live": True, "sst": {"f": 55.5, "day": "2026-12-11"}, "wind": {"kn": 33, "dir": 270, "gust": None, "at": "Test", "nm": 3}, "cur": {"kn": 1.99, "dir": 90, "word": "Uphill", "comp": "E", "at": "2026-12-11T18:00Z"}, "moon": {"name": "New moon", "lit": 3}}}
            PUT = "e => new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const t = o.result.transaction('log', 'readwrite'); t.objectStore('log').put(e); t.oncomplete = () => { o.result.close(); r(); }; }; })"
            # an hour-old catch moved a little, or a lot, before the data is in: the readings it was saved with stay its own, or are set aside
            for name, ll, tide in (('a_little', '33.2915, -118.27', True), ('3_miles', '33.34, -118.27', False)):
                gate = {'open': asyncio.Event(), **({'only': ('currents', 'now.json')} if tide else {})}; ctx, pg = await page(gate, ready=False)
                if tide:
                    async def slow(route): await asyncio.sleep(8); await route.fulfill(json={"predictions": [{"t": f"2026-12-{d} {h}", "v": v, "type": k} for d in (10, 11, 12, 13) for h, v, k in (("01:00", "0.5", "L"), ("07:12", "5.1", "H"), ("13:24", "0.4", "L"), ("19:36", "4.9", "H"))]}, headers={"Access-Control-Allow-Origin": "*"})
                    await pg.route("**/api.tidesandcurrents.noaa.gov/**", slow); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
                else: await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await pg.evaluate("document.querySelector('#svClose').click()")   # (the app has made its log by then)
                await pg.evaluate(PUT, OLD); await pg.evaluate("void sfcT.catchPlace.reload()"); await pg.wait_for_timeout(600); await pg.evaluate("void sfcT.v036.edit('old1')"); await calm(pg); await note(pg, ll); await pg.wait_for_timeout(800); await pg.evaluate("document.querySelector('#lfSave').click()"); await until(pg, "document.querySelector('#logForm').hidden")
                gate['open'].set(); mine = lambda l: next(x for x in l if x["id"] == "old1")
                for _ in range(150):
                    if "pend" not in mine(await logs(pg))["cond"]: break
                    await pg.wait_for_timeout(200)
                await pg.wait_for_timeout(11000 if tide else 1500); c = mine(await logs(pg))["cond"]; was = c.get("was") or {}
                if tide: check("11_moved_a_little_its_own_readings_stay", c.get("sst", {}).get("f") == 55.5 and c.get("wind", {}).get("kn") == 33, c)
                else: check("11_moved_3_miles_the_first_readings_are_set_aside", was.get("sst", {}).get("f") == 55.5 and was.get("wind", {}).get("kn") == 33 and c.get("sst", {}).get("f") != 55.5 and "wind" in c, c)
                check(f"11_no_errors_{name}", not pg.errs, pg.errs); await ctx.close()

        async def s_words():   # the Log book on a catch whose readings are still coming
            gate = {'open': asyncio.Event()}; ctx, pg = await page(gate, ready=False); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#svClose').click()"); await pg.evaluate("sfcT.home.go('log')"); await pg.wait_for_timeout(900)
            await pg.evaluate("document.querySelector('.hlrow').click()"); await pg.wait_for_timeout(700); t = await T(pg, '#hlogDetail'); check("12_the_log_book_says_its_readings_are_coming", 'Its readings are still coming' in t and 'No conditions were saved' not in t and 'Not saved' not in t, t[:600]); await ctx.close()

        async def s_slow():   # the chart is here, the buoys and currents take 22 seconds more
            gate = {'open': asyncio.Event(), 'only': ('currents', 'now.json')}; ctx, pg = await page(gate, ready=False); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(22000)
            e = (await logs(pg))[0]; check("9_it_goes_on_waiting", e["cond"].get("pend") is True, e); gate['open'].set(); e = await last(pg, full, 25000); check("9_buoys_and_currents_22_seconds_late_are_in", full(e), e); await ctx.close()

        async def s_fail():   # the data didn't come at all: the readings wait for the next try, they're not given up for good
            gate = {'open': asyncio.Event(), 'bad': True}; ctx, pg = await page(gate, ready=False)
            await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); ok = await filled(pg); e = (await logs(pg))[0]; check("3_without_any_data_the_card_ends_and_the_catch_waits", ok and near(e, SEA) and e["cond"].get("pend") is True, [ok, e])
            gate['bad'] = False; gate['open'].set(); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); e = await last(pg, lambda e: full(e), 25000); check("3_and_gets_them_at_the_next_start", full(e), e); await ctx.close()

        async def s_run():   # CT6: Go To on at 20 knots, the form open for 50 seconds before the fish is tapped
            ctx, pg = await page(); await pg.touchscreen.tap(155, 422); await until(pg, "!!document.querySelector('#goIt') && document.querySelector('#goIt').checkVisibility()"); await calm(pg); await pg.tap('#goIt'); await until(pg, "__geo.on() > 0"); await pg.evaluate("__geo.boat(33.5, -118.2)"); await until(pg, "document.querySelector('#ndCatch').checkVisibility()"); await calm(pg)
            await new(pg, '#ndCatch'); await clock(pg, 50); await pg.evaluate("__geo.boat(33.4954, -118.2)"); await pg.wait_for_timeout(200); await tapped(pg); e = await last(pg, lambda e: "pend" not in e["cond"])
            check("4_the_fish_is_where_the_boat_was_at_the_tap", near(e, (33.4954, -118.2)) and e["t"].startswith("2026-12-11T20:15:5"), e)
            await pg.tap('#svClose'); await clock(pg, 300); await pg.evaluate("__geo.boat(33.48, -118.2)"); await new(pg, '#ndCatch'); await clock(pg, 340); await pg.evaluate("__geo.boat(33.476, -118.2)"); await pg.tap('#lfMore'); await calm(pg); check("4_add_details_too", "33° 28.560′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await pg.evaluate("document.querySelector('#lfClose').click()")
            await clock(pg, 600); await pg.evaluate("__geo.boat(33.44, -118.2)"); await new(pg, '#ndCatch'); await pg.evaluate("document.querySelector('#lfMove').click()"); await pg.evaluate("document.querySelector('#lfWays [data-way=type]').click()"); await pg.fill('#lfLL', '33.29, -118.27'); await pg.evaluate("document.querySelector('#lfLLUse').click()"); await clock(pg, 610); await pg.evaluate("__geo.boat(33.438, -118.2)"); await tapped(pg, "Halibut"); e = await last(pg, lambda e: e["species"] == "Halibut" and "pend" not in e["cond"])
            check("4_a_place_set_by_hand_stays", near(e, SEA) and e["src"] == 'typed', e); check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_clock():   # CT5: the phone's clock is 2 minutes fast, and the satellites stamp each position with their own time
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27, 120)"); await until(pg, "/33° 17/.test(document.querySelector('#lfPos').textContent)"); n = await pg.evaluate("__geo.n"); await clock(pg, 6); await tapped(pg)
            for i in range(3):   # (each request is answered at once with a position measured just now)
                if not await ask(pg, n + 1 + i) or (await logs(pg))[0]["lat"] is not None: break
                await clock(pg, 7 + 4 * i); await pg.evaluate("__geo.go(33.29, -118.27, 120)"); await pg.wait_for_timeout(500)
                if (await logs(pg))[0]["lat"] is not None: break
            e = await last(pg, lambda e: "pend" not in e["cond"]); check("5_a_fast_clock_doesnt_cost_the_place", near(e, SEA) and e["src"] == 'gps' and "sst" in e["cond"], e)
            await pg.tap('#svClose'); await clock(pg, 60); await new(pg); await pg.evaluate("__geo.go(33.31, -118.29, 120)"); await until(pg, "/33° 18/.test(document.querySelector('#lfPos').textContent)"); await tapped(pg, "Bonito"); e = await last(pg, lambda e: e["species"] == "Bonito" and "pend" not in e["cond"]); check("5_and_the_next_fish_has_it_at_once", near(e, SEA2), e)
            await pg.tap('#svClose'); await clock(pg, 900); await new(pg); await tapped(pg, "Halibut"); await pg.evaluate("__geo.go(33.29, -118.27, 720)"); await until(pg, "__geo.wait() > 0", 8000); await clock(pg, 905); await pg.evaluate("__geo.go(33.29, -118.27, 725)"); await pg.wait_for_timeout(1000); e = await last(pg, lambda e: e["species"] == "Halibut"); check("5_and_an_old_position_is_still_refused", e["lat"] is None, e)
            check("5_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27, 120)"); ok = await until(pg, "__geo.wait() > 0", 12000); await pg.evaluate("__geo.go(33.29, -118.27, 120)"); e = await last(pg, lambda e: "pend" not in e["cond"]); check("5_tapped_before_the_first_answer_too", ok and near(e, SEA), [ok, e]); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); stamp = await pg.evaluate("Date.now() - 120000")   # the same old position handed over again and again
            for i in range(4):
                if not await until(pg, "__geo.wait() > 0", 8000): break
                await pg.evaluate("t => __geo.go(33.29, -118.27, 0, t)", stamp); await pg.wait_for_timeout(300)
            e = await last(pg, lambda e: "pend" not in e["cond"], 9000); check("5_the_same_old_position_again_and_again_isnt_used", near(e, SEA) is False and e["lat"] is None, e); await ctx.close()
            ctx, pg = await page(); await new(pg); t = await pg.evaluate("Date.now() - 600000"); await tapped(pg)   # positions kept back while the phone slept, handed over all at once
            for i in range(4):
                if not await until(pg, "__geo.wait() > 0", 8000): break
                await pg.evaluate("t => __geo.go(33.29, -118.27, 0, t)", t + 60000 * i); await pg.wait_for_timeout(300)
            e = await last(pg, lambda e: "pend" not in e["cond"], 9000); check("5_nor_old_ones_that_catch_up", e["lat"] is None, e); await ctx.close()

        async def s_more():   # CT2: One more after a place set by hand
            ctx, pg = await page(); await pg.evaluate("sfcT.fastTap(33.4, -118.6)"); await calm(pg); await tapped(pg); await filled(pg); n = await pg.evaluate("__geo.n")
            await clock(pg, 240); await pg.tap('#svMore'); await until(pg, "/2 now/.test(document.querySelector('#svT').textContent)"); await filled(pg); e = (await logs(pg))[-1]; check("6_within_minutes_the_place_by_hand_stays", near(e, (33.4, -118.6)) and e["src"] == 'tap' and await pg.evaluate("__geo.n") == n, e)
            await calm(pg); await clock(pg, 480); await pg.tap('#svMore'); ok = await until(pg, f"__geo.n > {n}", 4000); await pg.evaluate("__geo.go(33.29, -118.27)"); e = await last(pg, lambda e: "pend" not in e["cond"] and e["t"] > "2026-12-11T20:22"); check("6_later_it_asks_gps_even_after_another_one", ok and near(e, SEA) and e["src"] == 'gps', [ok, e]); l = await logs(pg); check("6_three_catches", len(l) == 3, l); await ctx.close()
            ctx, pg = await page(); await pg.evaluate("sfcT.fastTap(33.4, -118.6)"); await calm(pg); await tapped(pg); await filled(pg); await clock(pg, 3600); await calm(pg); await pg.tap('#svMore'); ok = await until(pg, "__geo.wait() > 0", 4000); await pg.evaluate("__geo.no()"); await filled(pg); e = (await logs(pg))[-1]; check("6_an_hour_later_without_gps_no_place_is_made_up", ok and e["lat"] is None and 'No position yet' in await T(pg, '#savedCard'), [ok, e, await T(pg, '#savedCard')]); check("6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_spot():   # CT3: Save spot and a position measured a while ago
            async def spot(answers):   # answers: seconds ago, one for each time the phone is asked
                ctx, pg = await page(); await pg.tap('#btnSpot'); n = 0
                for i, ago in enumerate(answers):
                    if not await until(pg, "__geo.wait() > 0", 8000): break
                    n += 1; await pg.evaluate("a => a == null ? __geo.no() : __geo.go(33.29, -118.27, a)", ago); await pg.wait_for_timeout(200)
                await until(pg, "document.querySelector('#sfPos').checkVisibility()", 14000); t = await T(pg, '#sfPos'); await ctx.close(); return t, n
            t, n = await spot([600, 606, 606]); check("7_an_old_position_is_asked_again_and_says_its_age", n == 2 and 'your GPS position' not in t and '10 minutes ago' in t and "33° 17.400′ N" in t, [t, n])
            t, n = await spot([600, 0]); check("7_a_new_one_is_your_gps_position", n == 2 and t.endswith('your GPS position'), [t, n]); t, n = await spot([600, None]); check("7_no_second_answer_says_the_age", '10 minutes ago' in t and 'your GPS position' not in t, [t, n])
            ctx, pg = await page(); await pg.evaluate("sfcT.short.fix(33.40, -118.40, 50000)"); await pg.tap('#btnSpot')   # known 50 seconds ago, and the phone hands over one from 10 minutes ago
            for i in range(2):
                if await until(pg, "__geo.wait() > 0", 8000): await pg.evaluate("t => __geo.go(33.30, -118.20, 0, t)", int(FIX.timestamp() * 1000) - 600000); await pg.wait_for_timeout(200)
            await until(pg, "document.querySelector('#sfPos').checkVisibility()", 14000); t = await T(pg, '#sfPos'); check("7_the_newest_known_place_is_taken", "33° 24.000′ N" in t and 'seconds ago' in t, t); await ctx.close()
            t, n = await spot([3]); check("7_a_fresh_one_is_as_before", n == 1 and t.endswith('your GPS position'), [t, n]); t, n = await spot([120, 120]); check("7_a_fast_clock_is_no_age", n == 2 and t.endswith('your GPS position'), [t, n])

        for f in (s_weak, s_weak_details, s_form, s_open, s_words, s_slow, s_fail, s_run, s_clock, s_more, s_spot):
            if ONLY and f.__name__ not in ONLY: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:400])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
