"""Where a catch was (requirement: the spec's "Change where a catch was"; Kyle, Dec 22, 2026: "Need to be able to change the location of where
I caught a fish when I log a catch. Either use location, input cordinates, use existing spots, or drag and drop a pin on the map").
Numbers in the check names are the requirement's. Every catch, spot and position here is invented.
    python3 tools/run_gate.py --only test_catch_place.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_catch_place.py)"""
import asyncio, datetime, json, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
MARKS = [{"name": "Kelp corner", "lat": 33.31, "lon": -118.33, "type": "kelp"}, {"name": "Rockpile south", "lat": 33.268, "lon": -118.289, "type": "pin"},
         {"name": "Halibut drift", "lat": 33.585, "lon": -117.93, "type": "pin"}]
SEA = (33.29, -118.27)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
def iso(hours_ago=0): return (FIX - datetime.timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
def entry(i, lat, lon, ago=1, cond=None, **k):
    return {"id": i, "v": 1, "t": iso(ago), "lat": lat, "lon": lon, "src": "gps", "species": "Yellowtail", "count": 2, "kept": "kept", "size": None, "bait": "Sardine",
            "method": "", "notes": "", "photo": None, "cond": cond if cond is not None else {"live": True, "sst": {"f": 50.5, "day": "2026-12-09"}, "wind": {"kn": 33, "dir": 20, "gust": None, "at": "Angels Gate", "nm": 20},
            "waves": {"ft": 9.9, "s": 9, "dir": 270, "at": "Nowhere buoy", "nm": 5}, "sun": {"phase": "night", "txt": "seeded"}, "moon": {"name": "Full moon", "lit": 99}}, **k}
# GPS that answers when the test says so: __geo.go(lat, lon) or __geo.no()
GEO = """(() => { const w = []; window.__geo = { n: 0, go: (a, b, acc = 10) => { for (const [ok] of w.splice(0)) ok({ coords: { latitude: a, longitude: b, accuracy: acc, speed: null, heading: null }, timestamp: Date.now() }); },
  no: () => { for (const [, no] of w.splice(0)) no && no({ code: 2, message: 'no fix' }); } };
  const on = []; __geo.boat = (a, b) => { for (const f of on) f({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() }); };
  const g = { getCurrentPosition: (ok, no) => { __geo.n++; w.push([ok, no]); }, watchPosition: ok => on.push(ok), clearWatch: () => {} };
  Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g }); })();"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => r(q.result); q.onerror = () => r([]); }; })"
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(log=None, marks=MARKS, vp=(390, 844), look='day', extra=''):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            state = json.dumps({"screen": look, "port": 0})
            await ctx.add_init_script(GEO + f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({state})); localStorage.setItem('sfc.marks', JSON.stringify({json.dumps(marks)}));"
                f" localStorage.setItem('sfc.ver', '\"0.36.46\"'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(FIX.timestamp() * 1000)}'); {extra} }} }} catch (e) {{}}")
            pg = await ctx.new_page(); patient.limit(pg, 4000); pg.errs = []; pg.sent = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            pg.on('request', lambda r: pg.sent.append(r.url + ' ' + (r.post_data or '')) if not r.url.startswith(BASE) else None)
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            if log:
                await pg.goto(BASE + "licenses.html", timeout=60000); await pg.evaluate(PUT, log)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)   # (a busy machine opens a page slowly; taps keep the short limit)
            await pg.wait_for_timeout(700)
            return ctx, pg
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def tap(pg, sel): await pg.evaluate("s => document.querySelector(s).click()", sel)
        async def until(pg, js, ms=9000):
            for _ in range(ms // 150):
                if await pg.evaluate(js): return True
                await pg.wait_for_timeout(150)
            return False
        async def ways(pg):
            if await pg.evaluate("document.querySelector('#lfWays').hidden"): await pg.click('#lfMove')
        async def spot(pg, name):
            await ways(pg); await pg.click('#lfWays [data-way=spots]'); await pg.click(f'#lfMineL button:has-text("{name}")')
        async def typed(pg, text, use=True):
            await ways(pg)
            if await pg.evaluate("document.querySelector('#lfType').hidden"): await pg.click('#lfWays [data-way=type]')
            await pg.fill('#lfLL', text)
            if use: await pg.click('#lfLLUse')
        async def save(pg):
            await pg.click('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 12000); return {e["id"]: e for e in await pg.evaluate(LOGS)}
        async def edit(pg, i):
            await pg.evaluate("i => sfcT.v036.edit(i)", i); await pg.wait_for_selector('#logForm:not([hidden])')
        async def whole(pg):   # (since Dec 23 a new catch opens on the fish, where a tap saves; these checks are about the whole form, behind Add details first: tools/test_fast_catch.py has the fast one)
            await pg.wait_for_selector('#lfMore:visible'); await pg.wait_for_timeout(1500); await tap(pg, '#lfMore'); await pg.wait_for_selector('#lfSave:visible', timeout=8000); await pg.wait_for_timeout(1000)   # (a tap too soon after a form opens is ignored on purpose)
        async def newcatch(pg, fast=False):
            await tap(pg, '#btnCatch'); await pg.wait_for_timeout(250)
            if not fast: await whole(pg)
        near = lambda e, la, lo, d=2e-5: bool(e) and e["lat"] is not None and abs(e["lat"] - la) < d and abs(e["lon"] - lo) < d

        async def s_open():   # 1, 2, 3, 6
            ctx, pg = await page()
            await newcatch(pg)
            check("2_the_form_opens_before_gps_answers", await pg.evaluate("!document.querySelector('#logForm').hidden") and 'Finding your position' in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200)
            check("1_gps_fills_in_the_place", "33° 17.400′ N" in await T(pg, '#lfPos') and 'your GPS position' in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            check("10_no_message_covers_the_title", await pg.evaluate("(() => { const t = document.querySelector('#toast'), h = document.querySelector('#lfTitle').getBoundingClientRect(); if (!t || t.hidden || getComputedStyle(t).display === 'none') return true; const r = t.getBoundingClientRect(); return r.top > h.bottom || r.bottom < h.top; })()"))
            await pg.click('#lfMove'); four = await pg.evaluate("[...document.querySelectorAll('#lfWays button')].map(b => [b.innerText.trim(), Math.round(b.getBoundingClientRect().height)])")
            check("1_four_ways", [x[0] for x in four] == ["My location", "My spots", "Coordinates", "Pin on map"] and all(x[1] >= 44 for x in four), four)
            await pg.click('#lfWays [data-way=gps]'); await typed(pg, '33 10.500, 118 20.000'); await pg.evaluate("__geo.go(32.9, -117.9)"); await pg.wait_for_timeout(300)
            check("2_a_late_gps_answer_never_replaces_a_typed_place", "33° 10.500′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await ways(pg); await pg.click('#lfWays [data-way=gps]'); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(200)
            check("2_failed_gps_leaves_the_place_alone", "33° 10.500′ N" in await T(pg, '#lfPos') and 'hasn’t changed' in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await pg.click('#lfWays [data-way=gps]'); await pg.evaluate("__geo.go(33.60, -117.70)"); await pg.wait_for_timeout(200)
            check("6_gps_on_land_gets_a_note", 'on land' in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await ctx.close()

        async def s_wait():   # 2: Save while GPS is still looking
            ctx, pg = await page()
            await newcatch(pg); await pg.click('#lfSave'); await pg.wait_for_timeout(300)
            early = await pg.evaluate(LOGS); await pg.evaluate("__geo.go(33.29, -118.27)")
            await until(pg, "document.querySelector('#logForm').hidden", 12000); got = await pg.evaluate(LOGS)
            check("2_save_waits_for_gps_and_uses_it", not early and len(got) == 1 and near(got[0], *SEA) and "port" in got[0]["cond"], [early, got])
            await newcatch(pg)   # (the fix is under 30 seconds old: used at once)
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=5)); await tap(pg, '#lfClose'); await newcatch(pg); await pg.click('#lfSave'); await tap(pg, '#lfClose'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(700)
            check("2_closing_the_form_while_it_waits_saves_nothing", len(await pg.evaluate(LOGS)) == 1)
            check("2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_nogps():   # 3, 4
            ctx, pg = await page(log=[entry("old", *SEA, ago=30)])
            await newcatch(pg); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(200)
            t = await T(pg, '#lfPos'); check("3_no_gps_says_no_position_yet", 'No position yet' in t and 'GPS isn’t available' in t and 'Its water and wind may fill in once it has one.' in t, t)
            check("3_the_ways_are_open", await pg.evaluate("!document.querySelector('#lfWays').hidden"))
            await pg.click('#lfSpecies [data-s="Halibut"]'); got = await save(pg); e = next((x for x in got.values() if x["id"] != "old"), None)
            check("3_saves_without_a_position", bool(e) and e["lat"] is None and e["lon"] is None and e["species"] == "Halibut", e)
            check("3_water_wind_and_tide_stay_blank", bool(e) and not any(k in e["cond"] for k in ("sst", "cur", "wind", "waves", "buoy", "tide", "depthFt", "spot", "port", "block")), e)
            async def indicators():
                return await pg.evaluate("""() => ['.ck', '.catchBadge', '.catchBadge .ic-catch'].map(s => document.querySelectorAll('#map ' + s).length)""")
            before = await indicators()
            check("4_not_drawn_on_the_map", before == [1, 0, 0], before)
            await tap(pg, '#hbar [data-bar=log]'); await pg.wait_for_timeout(600); page_txt = await T(pg, '#hlog')
            check("3_the_log_book_says_no_position", re.search('no position', page_txt, re.I) and '2 catches' in page_txt, page_txt[:300])
            await pg.fill('#hlogQ', 'no position'); await pg.wait_for_timeout(400); check("3_search_finds_it", (await T(pg, '#hlogCount')).startswith('1 catch'), await T(pg, '#hlogCount')); await pg.fill('#hlogQ', ''); await pg.wait_for_timeout(300)
            await pg.click(f'.hlrow[data-id="{e["id"]}"]'); await pg.wait_for_timeout(400); d = await T(pg, '#hlogDetail')
            acts = await pg.evaluate("[...document.querySelectorAll('#hlogDetail .hlogacts button')].map(b => b.textContent.trim())")
            check("3_its_page_offers_set_the_place_only", acts == ["Set the place"] and 'No position' in d and not re.search(r'NaN|null|undefined', d), [acts, d])
            for tab in ('patterns', 'spots'): await tap(pg, '#hlogDetail [data-act=back]') if tab == 'patterns' else None; await pg.wait_for_timeout(300); await tap(pg, f'#hlogTabs [data-lt={tab}]'); await pg.wait_for_timeout(500)
            check("4_patterns_and_my_spots_open", not pg.errs, pg.errs)
            await tap(pg, '#hlogTabs [data-lt=catches]'); await edit(pg, e["id"]); await spot(pg, 'Rockpile south'); got = await save(pg); x = got[e["id"]]
            check("3_placed_later_within_6_hours_gets_its_water", near(x, 33.268, -118.289) and "sst" in x["cond"] and x["cond"]["port"], x)
            # The placed Halibut shares a pin. The old Yellowtail still has its own marker.
            async def on_map():
                await pg.locator('#hbar [data-bar=map]').tap()
                await pg.wait_for_function("() => (document.body.dataset.sec === 'map')")
                await pg.evaluate("() => { sfcT.map.setView([33.279, -118.2795], 13, {animate:false}); }")
                await pg.wait_for_function("() => (!sfcT.map._animatingZoom && !sfcT.map._panAnim?._inProgress)")
            async def target(ll, selector):
                return await pg.evaluate("""([ll, sel]) => {
                  const m = sfcT.map, p = m.latLngToContainerPoint(ll), b = m.getContainer().getBoundingClientRect();
                  const x = Math.round(p.x + b.left), y = Math.round(p.y + b.top);
                  const hit = document.elementFromPoint(x, y), el = document.querySelector('#map ' + sel);
                  const r = el && el.checkVisibility() && el.getBoundingClientRect();
                  return [x, y, !!hit?.closest('#map ' + sel), !!r && r.width > 0 && r.height > 0 &&
                    Math.hypot(x - r.left - r.width/2, y - r.top - r.height/2) < 24];
                }""", [ll, selector])
            async def detail(name, title, gps):
                await pg.wait_for_selector('#hlogDetail .hldtitle:visible')
                actual = await pg.locator('#hlogDetail .hldtitle').text_content()
                place = await T(pg, '#hlogDetail .hldmore')
                check(name, actual == title and gps in place, [actual, place])
            await on_map()
            after = await indicators()
            rock = (33.268, -118.289)
            px, py, _, badge = await target(rock, '.catchBadge .ic-catch')
            pin = await pg.evaluate("xy => !!document.elementFromPoint(...xy)?.closest('#map .mk.pin')", [px, py])
            check("4_drawn_once_placed", after == [1, 1, 1] and badge and pin, [after, badge, pin])
            check("4_both_records_keep_their_place", len(got) == 2 and x['species'] == 'Halibut' and
                  (x['lat'], x['lon']) == rock and got['old']['species'] == 'Yellowtail' and
                  got['old']['count'] == 2 and (got['old']['lat'], got['old']['lon']) == SEA, got)
            await pg.touchscreen.tap(px, py)
            await pg.wait_for_selector('#readout #rdHere:visible')
            check("4_placed_opens_spot_first", 'Rockpile south' in await T(pg, '#rdName') and
                  await T(pg, '#rdHere') == '1 catch here' and not await pg.is_visible('#hlogDetail'))
            await pg.locator('#rdHere').tap()
            await detail("4_placed_opens_its_fish", "Halibut", "33° 16.080′ N · 118° 17.340′ W")
            await on_map()
            px, py, direct, visible = await target(SEA, '.ck')
            check("4_standalone_at_its_own_place", direct and visible, [px, py, direct, visible])
            await pg.touchscreen.tap(px, py)
            await detail("4_standalone_opens_directly", "Yellowtail ×2", "33° 17.400′ N · 118° 16.200′ W")
            check("3_4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_type():   # 5, 6
            ctx, pg = await page(); await newcatch(pg); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(200)
            async def read(t): await typed(pg, t, False); return [await T(pg, '#lfLLRead'), await pg.evaluate("[document.querySelector('#lfLLUse').disabled, document.querySelector('#lfLLUse').textContent]")]
            want = "33° 22.100′ N · 118° 31.200′ W"
            for t in ("33 22.1 118 31.2", "33° 22.100′ N · 118° 31.200′ W", "N33 22.100 W118 31.200", "33.368333, -118.52", "33 22 06 N, 118 31 12 W"):
                r = await read(t); check(f"5_reads {t}", want in r[0] and r[1] == [False, 'Use this place'] and ' nm at ' in r[0], r)
            r = await read("33.1250, 118.4000"); check("5_plain_decimals_are_read_as_typed", "33° 07.500′ N · 118° 24.000′ W" in r[0], r)
            for t in ("", "hello", "33 75.1 118 31.2", "33.2 S 118.2 W", "33.2 N 118.2 E", "S 33 22.1 W 118 31.2", "41.2 124.1", "33, -118"):
                r = await read(t); check(f"5_refuses {t!r}", r[1][0] is True, r)
            r = await read("33.3910 118.4300"); check("6_on_land_is_a_question", 'on land' in r[0] and 'Use it anyway?' in r[0] and r[1] == [False, 'Use it anyway'], r)
            r = await read("28.5 115.5"); check("6_far_away_is_a_question", re.search(r'That’s \d+ nm from', r[0]) and r[1][1] == 'Use it anyway', r)
            r = await read("21.2 113.0"); check("6_outside_the_app_is_a_question", 'outside the water' in r[0] and r[1][1] == 'Use it anyway', r)
            for t in ("33.459 117.695", "32.68 117.15", "32.775 117.23", "33.608 117.91"):
                r = await read(t); check(f"6_harbor_water_is_not_land {t}", 'on land' not in r[0], r)
            await typed(pg, "33 22.1 118 31.2"); got = await save(pg); e = next(iter(got.values()), None)
            check("5_the_typed_place_is_saved_with_its_own_conditions", near(e, 33.368333, -118.52) and e["src"] == "typed" and abs(e["cond"]["port"]["nm"] - 42) < 1.5, e)
            bad = [u for u in pg.sent if re.search(r'33\.36|118\.52|33%C2%B0', u)]; check("privacy_the_typed_place_goes_nowhere", not bad, bad)
            check("5_6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_pin():   # 7
            ctx, pg = await page(log=[entry("a", *SEA)])
            await edit(pg, "a"); v0 = await pg.evaluate("JSON.stringify([document.querySelector('.leaflet-map-pane').style.transform, document.querySelector('#map').className])")
            await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(500)
            vis = await pg.evaluate("['#logForm', '#top', '#hbar', '#map', '#placeCard'].map(s => { const e = document.querySelector(s); return e ? getComputedStyle(e).visibility : ''; })")
            check("7_only_the_map_and_its_card_show", vis[0] == vis[1] == 'hidden' and vis[3] == vis[4] == 'visible', vis)
            hit = "(() => { const r = document.querySelector('.placepin').getBoundingClientRect(), c = document.querySelector('#placeCard').getBoundingClientRect(); return [r.left + 22, r.top + 28, r.width, r.height, c.top, innerHeight - c.bottom]; })()"
            h = await pg.evaluate(hit); check("7_the_pin_starts_in_sight_and_is_big_enough", h[2] >= 44 and h[3] >= 44 and 60 < h[1] < h[4] - 40 and h[5] >= 0, h)
            t0 = await T(pg, '#plAt')
            await pg.mouse.move(h[0], h[1]); await pg.mouse.down(); await pg.mouse.move(h[0] + 40, h[1] + 30, steps=5); await pg.mouse.move(h[0] + 70, h[1] + 50, steps=5); await pg.mouse.up(); await pg.wait_for_timeout(400)
            t1 = await T(pg, '#plAt'); check("7_dragging_moves_the_place", "33° 17.400′ N" in t0 and t1 and t1 != t0, [t0, t1])
            await pg.click('#plCancel'); await pg.wait_for_timeout(300)
            v1 = await pg.evaluate("JSON.stringify([document.querySelector('.leaflet-map-pane').style.transform, document.querySelector('#map').className])")
            check("7_cancel_changes_nothing", "33° 17.400′ N" in await T(pg, '#lfPos') and await pg.evaluate("!document.querySelector('.placepin') && document.querySelector('#placeCard').hidden && getComputedStyle(document.querySelector('#logForm')).visibility === 'visible'"), await T(pg, '#lfPos'))
            await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(500)
            m = await pg.evaluate("(() => { const e = [...document.querySelectorAll('#map .leaflet-marks-pane .leaflet-marker-icon, #map .leaflet-marker-icon')].find(x => /Rockpile/.test(x.innerText + (x.title || ''))) || null; const l = [...document.querySelectorAll('#map .leaflet-tooltip')].find(x => /Rockpile/.test(x.innerText)); const r = (e || l) && (e || l).getBoundingClientRect(); return r ? [r.left, r.top + r.height / 2, !!e] : null; })()")
            check("7_my_spots_show_while_placing", bool(m), m)
            await pg.mouse.click(m[0] - 12 if not m[2] else m[0] + 14, m[1]); await pg.wait_for_timeout(400)
            t2 = await T(pg, '#plAt'); check("7_a_tap_beside_my_spot_snaps_to_it", 'Rockpile south, from My spots' in t2 and "33° 16.080′ N · 118° 17.340′ W" in t2, t2)
            check("7_the_tap_opens_nothing_else", await pg.evaluate("document.querySelector('#readout').hidden && document.querySelectorAll('.leaflet-popup').length === 0"))
            await pg.click('#plUse'); got = await save(pg); check("7_the_pinned_place_is_saved", near(got["a"], 33.268, -118.289) and got["a"]["count"] == 2 and got["a"]["bait"] == "Sardine", got["a"])
            await edit(pg, "a"); await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(400); await pg.evaluate("history.back()"); await pg.wait_for_timeout(600)
            check("7_back_never_strands_the_pin", await pg.evaluate("!document.body.classList.contains('placing') && !document.querySelector('.placepin')"))
            check("7_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_cond():   # 8, 9
            ctx, pg = await page(log=[entry("live", *SEA, ago=2), entry("nudge", *SEA, ago=2), entry("late", *SEA, ago=20), entry("time", *SEA, ago=2), entry("same", *SEA, ago=20), entry("nopos", None, None, ago=20, cond={"live": True})])
            async def go(i, *a): await edit(pg, i); await a[0](*a[1:]); return (await save(pg))[i]["cond"]
            c = await go("live", spot, pg, 'Kelp corner')
            check("8_moved_within_6_hours_reads_the_water_again", c.get("sst", {}).get("f") not in (None, 50.5) and c["sun"]["txt"] != "seeded" and c["port"]["nm"] > 30, c)
            check("8_a_buoy_reading_from_another_place_never_stays", c.get("waves", {}).get("at") != "Nowhere buoy", c)
            check("8_the_same_station_keeps_its_reading_from_then", c.get("wind", {}).get("at") != "Angels Gate" or c["wind"]["kn"] == 33, c)
            c = await go("nudge", typed, pg, '33.2915 -118.2710')
            check("9_a_small_move_keeps_its_readings", c.get("sst", {}).get("f") == 50.5 and c["wind"]["kn"] == 33 and "was" not in c and c["sun"]["txt"] != "seeded", c)
            c = await go("late", spot, pg, 'Kelp corner'); w = c.get("was") or {}
            check("8_moved_later_has_no_water_or_wind_of_its_own", not any(k in c for k in ("sst", "wind", "waves", "cur", "buoy", "chl")), c)
            check("9_the_first_readings_are_set_aside_with_their_distance", w.get("sst", {}).get("f") == 50.5 and w["wind"]["kn"] == 33 and 2.5 < w["nm"] < 4, c)
            await tap(pg, '#hbar [data-bar=log]'); await pg.wait_for_timeout(500); await pg.click('.hlrow[data-id="late"]'); await pg.wait_for_timeout(400); d = await T(pg, '#hlogDetail')
            check("9_its_page_says_so", re.search(r'Water Not saved', d) and re.search(r'First readings.*50\.5°F.*Read 3\.\d nm from here.*Not counted', d), d)
            await tap(pg, '#hlogDetail [data-act=back]'); await pg.wait_for_timeout(300); trip = await pg.evaluate("[...document.querySelectorAll('.hltcond')].map(x => x.textContent)")
            await pg.evaluate("window.__csv = []; const u0 = URL.createObjectURL; URL.createObjectURL = b => { if (b instanceof Blob) b.text().then(t => __csv.push(t)); return u0(b); }; 0")
            await tap(pg, '#hlogBackup'); await pg.wait_for_timeout(400); await tap(pg, '#hlogIO [data-io=csv]'); await pg.wait_for_timeout(200); await tap(pg, '#hlogIO [data-io=csv]'); await pg.wait_for_timeout(500)
            csv = next((t for t in await pg.evaluate("__csv") if t.startswith('date,')), ''); row = next((l for l in csv.split('\n') if '33.31,-118.33' in l and '50.5' in l), None)
            check("9_the_spreadsheet_never_gives_the_old_water_to_the_new_place", csv and row is None and csv.count('50.5') == 3, [row, csv.count('50.5')])
            check("4_no_position_is_blank_in_the_spreadsheet", ',Sardine,,,,,' in csv and 'null' not in csv, csv[-500:])
            c = await go("late", typed, pg, '33.29 -118.27')
            check("9_moved_back_its_readings_come_back", c.get("sst", {}).get("f") == 50.5 and "was" not in c and c["live"] is True, c)
            async def when(v): await pg.fill('#lfTime', v); await pg.dispatch_event('#lfTime', 'change')
            c = await go("time", when, '2026-12-09T07:30')
            check("8_a_new_day_sets_the_readings_aside_too", "sst" not in c and (c.get("was") or {}).get("sst", {}).get("f") == 50.5 and c["was"]["nm"] == 0 and c["sun"]["txt"] != "seeded", c)
            async def nothing(): await pg.fill('#lfNotes', 'only a note')
            before = entry("same", *SEA, ago=20)["cond"]; c = await go("same", nothing); t = next(e for e in await pg.evaluate(LOGS) if e["id"] == "same")
            check("9_an_edit_that_moves_nothing_changes_no_readings", {k: v for k, v in c.items() if k not in ("filled", "tide")} == before and t["notes"] == 'only a note' and t["t"] == iso(20) and t["src"] == "gps", c)
            c = await go("nopos", spot, pg, 'Kelp corner'); check("8_placed_after_6_hours_gets_light_but_no_water", "sst" not in c and "sun" in c and c["live"] is False and "was" not in c, c)
            await edit(pg, "live"); await spot(pg, 'Halibut drift'); await spot(pg, 'Kelp corner'); await spot(pg, 'Rockpile south'); x = (await save(pg))["live"]
            check("8_quick_changes_save_the_last_place_with_its_own_conditions", near(x, 33.268, -118.289) and abs(x["cond"]["port"]["nm"] - 32) < .6, x)
            check("8_9_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_backup():   # 4: backup and restore, and the plan with a catch that has no position
            log = [entry("np", None, None, ago=3, cond={"live": True, "moon": {"name": "New moon", "lit": 2}}), entry("ok", *SEA, ago=20)]
            ctx, pg = await page()
            body = json.dumps({"app": "socal-fish-charts", "v": 1, "marks": [], "routes": [], "tracks": [], "log": log + [entry("half", 33.0, None, ago=9)], "photos": {}})
            await pg.evaluate("t => sfcT.imp.restore(t)", body); await pg.wait_for_timeout(1500); got = {e["id"]: e for e in await pg.evaluate(LOGS)}
            check("4_a_catch_without_a_position_comes_back_from_a_backup", "np" in got and got["np"]["lat"] is None and near(got.get("ok"), *SEA) and "half" not in got, got)
            await tap(pg, '#hbar [data-bar=plan]'); await pg.wait_for_timeout(900); check("4_plan_opens_with_it", not pg.errs, pg.errs)
            await ctx.close()

        async def s_spot():   # Save this spot without GPS (Tester fixes 2): placed first, never the middle of the map by itself
            ctx, pg = await page(); n = len(MARKS)
            await tap(pg, '#btnSpot'); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(400)
            check("spot_without_gps_asks_for_the_place_first", 'No GPS' in await T(pg, '#placeBar') and await pg.evaluate("document.querySelector('#spotForm').hidden"), await T(pg, '#placeBar'))
            await pg.click('#plCancel'); await pg.wait_for_timeout(200); check("spot_cancel_saves_nothing", await pg.evaluate("document.querySelector('#spotForm').hidden && JSON.parse(localStorage.getItem('sfc.marks')).length") == n)
            await tap(pg, '#btnSpot'); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(300); await pg.mouse.click(200, 300); await pg.wait_for_timeout(300); at = await T(pg, '#plAt')
            await pg.click('#plUse'); await pg.wait_for_timeout(200); f = await T(pg, '#sfPos'); await pg.click('#sfSave'); m = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))")
            check("spot_is_saved_where_the_pin_was", at[:33] and at[:33] in f and 'the pin you placed' in f and len(m) == n + 1, [at, f, m[-1]])
            await tap(pg, '#btnSpot'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(300); check("spot_with_gps_works_as_before", 'your GPS position' in await T(pg, '#sfPos') and not pg.errs, pg.errs)
            await ctx.close()

        async def s_fit():   # 10 and the looks
            for vp, look in (((320, 568), 'nv'), ((390, 844), 'night'), ((390, 844), 'sun')):
                ctx, pg = await page(vp=vp, look='night' if look == 'nv' else look, extra=" const s = JSON.parse(localStorage.getItem('sfc.state')); s.nightRed = true; localStorage.setItem('sfc.state', JSON.stringify(s));" if look == 'nv' else '')
                await newcatch(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200); await ways(pg); await pg.click('#lfWays [data-way=spots]')
                r = await pg.evaluate("(() => { const b = document.querySelector('#logForm .lf-body'), w = b.getBoundingClientRect(), over = [...b.querySelectorAll('*')].filter(e => e.offsetParent && e.getBoundingClientRect().right > w.right + .5).map(e => e.id || e.className), t = getComputedStyle(document.querySelector('#lfTime')); return [b.scrollWidth <= b.clientWidth, over.slice(0, 5), t.appearance || t.webkitAppearance, t.minWidth, t.boxSizing]; })()")
                check(f"10_the_form_fits {vp[0]} {look}", r[0] and not r[1], r)
                check(f"10_the_when_box_drops_the_phones_own_style {vp[0]} {look}", r[2] == 'none' and r[3] == '0px' and r[4] == 'border-box', r)
                await pg.evaluate("document.querySelector('#lfPhoto').style.letterSpacing = '5px'"); w = await pg.evaluate("(() => { const b = document.querySelector('#logForm .lf-body'), p = document.querySelector('#lfPhoto').getBoundingClientRect(); return [b.scrollWidth, b.clientWidth, p.right, b.getBoundingClientRect().right, p.height]; })()")
                check(f"10_the_photo_picker_fits_with_wide_letters {vp[0]} {look}", w[0] <= w[1] and w[2] <= w[3] and w[4] > 20, w)   # a phone's own letters can be much wider than ours
                k = await pg.evaluate("""(() => { const d = document.querySelector('#lfDelete'); d.hidden = false; d.textContent = 'Tap again to delete';
                  const rgb = s => (s.match(/[\\d.]+/g) || []).map(Number), lum = c => c.slice(0, 3).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0);
                  const s = getComputedStyle(d), t = getComputedStyle(document.querySelector('#lfSave')), panel = rgb(getComputedStyle(document.querySelector('#logForm')).backgroundColor), x = [lum(rgb(s.color)), lum(panel)].sort((a, b) => b - a), foot = document.querySelector('.lf-foot'), r = [d, document.querySelector('#lfSave')].map(e => e.getBoundingClientRect());
                  const out = { see: rgb(s.backgroundColor)[3] === 0, edge: parseFloat(s.borderTopWidth) >= 1 && s.borderTopColor === s.color, save: t.backgroundColor, contrast: (x[0] + .05) / (x[1] + .05), fits: r.every(q => q.left >= 0 && q.right <= innerWidth && q.height >= 44) && foot.scrollWidth <= foot.clientWidth && r[0].right <= r[1].left };
                  d.hidden = true; d.textContent = 'Delete'; return out; })()""")
                check(f"delete_is_an_outline_and_save_is_filled {vp[0]} {look}", k["see"] and k["edge"] and not (k["save"].startswith("rgba(") and k["save"].endswith(", 0)")) and k["contrast"] >= 4.5 and k["fits"], k)   # Kyle, Dec 23, from the before and after picture
                await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(300); c = await pg.evaluate("(() => { const r = document.querySelector('#placeCard').getBoundingClientRect(); return [r.left >= 0, r.right <= innerWidth, r.bottom <= innerHeight, [...document.querySelectorAll('#placeCard button')].every(b => b.getBoundingClientRect().height >= 44)]; })()")
                check(f"7_the_pin_card_fits {vp[0]} {look}", all(c), c); await ctx.close()

        # ---- the fresh review of Dec 23 (numbers: its findings) ----
        drag = "(() => { const r = document.querySelector('.placepin').getBoundingClientRect(); return [r.left + 22, r.top + 28, r.top + 14]; })()"
        async def pull(pg, dx=60, dy=40):
            h = await pg.evaluate(drag); await pg.mouse.move(h[0], h[1]); await pg.mouse.down(); await pg.mouse.move(h[0] + dx / 2, h[1] + dy / 2, steps=4); await pg.mouse.move(h[0] + dx, h[1] + dy, steps=4); await pg.mouse.up(); await pg.wait_for_timeout(300)

        async def s_pages():   # 1: the form opened from the Log book page, where the map underneath is out of reach
            ctx, pg = await page(log=[entry("a", *SEA)])
            under = "(() => { const m = document.querySelector('#map'); return [m.inert, m.getAttribute('aria-hidden')]; })()"
            await tap(pg, '#hbar [data-bar=log]'); await pg.wait_for_timeout(500); u0 = await pg.evaluate(under)
            await pg.click('.hlrow[data-id="a"]'); await pg.wait_for_timeout(400); await pg.click('#hlogDetail [data-act=edit]'); await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(400)
            t0 = await T(pg, '#plAt'); await pull(pg); t1 = await T(pg, '#plAt'); check("r1_the_pin_moves_when_opened_from_the_log_book", t0 and t1 and t0 != t1, [t0, t1])
            h = await pg.evaluate(drag); await pg.touchscreen.tap(h[0] - 90, h[1] - 60); await pg.wait_for_timeout(400); t2 = await T(pg, '#plAt'); check("r1_a_tap_moves_it_too", t2 != t1, [t1, t2])
            await pg.click('#plUse'); await pg.wait_for_timeout(200); check("r1_the_form_shows_the_new_place", t2[:33] in await T(pg, '#lfPos'), [t2, await T(pg, '#lfPos')])
            check("r1_the_map_is_out_of_reach_again", u0[0] is True and await pg.evaluate(under) == u0, [u0, await pg.evaluate(under)])
            check("r14_the_keyboard_stays_on_the_place", await pg.evaluate("document.activeElement.id") == 'lfMove', await pg.evaluate("document.activeElement.id"))
            await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(300); check("r14_and_goes_to_the_pins_card", await pg.evaluate("document.activeElement.id") == 'plUse')
            await pg.click('#plCancel'); await save(pg); await tap(pg, '#hbar [data-bar=map]'); await pg.wait_for_timeout(500); check("r1_the_map_works_afterwards", await pg.evaluate(under) == [False, None], await pg.evaluate(under))
            await tap(pg, '#hbar [data-bar=log]'); await pg.wait_for_timeout(400); await pg.click('#hlogNew'); await whole(pg); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(200); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(400)
            t0 = await T(pg, '#plAt'); await pull(pg); check("r1_the_log_books_own_log_a_catch_too", t0 != await T(pg, '#plAt'), t0)
            check("r1_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_far():   # 2, 5, 9, 16: what an edit may and may not do to the readings, with no signal
            tide = {"station": "Avalon", "id": "9410079", "ft": 3.1, "rising": True, "since": "low", "sinceMin": 90, "next": {"type": "high", "t": 0, "ft": 5}, "swing": 4.2}
            full = {**entry("x", *SEA)["cond"], "depthFt": 420, "tide": tide}
            ctx, pg = await page(log=[entry("time", *SEA, ago=300, cond=full), entry("day", *SEA, ago=300, cond=full), entry("near", *SEA, ago=300, cond=full), entry("walk", *SEA, ago=20, cond=full), entry("null", *SEA, ago=20), entry("clock", *SEA, ago=20, cond=full)])
            async def go(i, f, *a): await edit(pg, i); await f(*a); return (await save(pg))[i]["cond"]
            async def when(v): await pg.fill('#lfTime', v); await pg.dispatch_event('#lfTime', 'change')
            def la(h, m=0): return (FIX - datetime.timedelta(hours=h + 8) + datetime.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M")
            c = await go("time", when, la(300, 10)); check("r2_ten_minutes_later_keeps_the_depth_and_the_water", c.get("depthFt") == 420 and c["sst"]["f"] == 50.5, c)
            c = await go("day", when, la(340)); check("r2_another_day_at_the_same_place_keeps_the_depth", c.get("depthFt") == 420 and "sst" not in c and "tide" not in c, c)
            c = await go("near", typed, pg, '33.2915 -118.2710'); check("r2_a_nudge_keeps_the_depth_and_tide", c.get("depthFt") == 420 and (c.get("tide") or {}).get("station") == "Avalon", c)
            for k in range(1, 6): c = await go("walk", typed, pg, f'{33.29 + .0038 * k:.4f} -118.27')
            check("r5_small_steps_never_carry_the_water_a_mile", "sst" not in c and (c.get("was") or {}).get("sst", {}).get("f") == 50.5 and 1 < c["was"]["nm"] < 1.3, c)
            for k in range(1, 5): c = await go("clock", when, la(20, -55 * k))
            check("r5_nor_through_the_day", "sst" not in c and (c.get("was") or {}).get("t") == iso(20), c)
            await pg.evaluate("i => new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const s = o.result.transaction('log', 'readwrite').objectStore('log'), q = s.get(i); q.onsuccess = () => { q.result.cond = null; s.put(q.result).onsuccess = () => r(1); }; }; })", "null")
            await pg.evaluate("sfcT.catchPlace.reload()"); await pg.wait_for_timeout(300); c = await go("null", pg.fill, '#lfNotes', 'a note'); check("r9_a_catch_with_no_conditions_gets_them_on_an_edit", bool(c) and "sun" in c, c)
            check("r2_5_9_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_races():   # 3, 4
            ctx, pg = await page(log=[entry("a", *SEA)])
            await edit(pg, "a"); await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(400); t0 = await T(pg, '#plAt'); h = await pg.evaluate(drag)
            await pg.touchscreen.tap(h[0], h[2]); await pg.wait_for_timeout(300); await pg.touchscreen.tap(h[0], h[2]); await pg.wait_for_timeout(400); check("r3_touching_the_pin_without_dragging_moves_nothing", await T(pg, '#plAt') == t0, [t0, await T(pg, '#plAt')])
            await pg.click('#plCancel'); await tap(pg, '#lfClose')
            await newcatch(pg); await pg.click('#lfSave'); await pg.wait_for_timeout(200); await pg.click('#lfMove'); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(300); await pull(pg); at = await T(pg, '#plAt'); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(900)
            check("r4_choosing_another_way_stops_the_waiting_save", len(await pg.evaluate(LOGS)) == 1 and await pg.evaluate("document.body.classList.contains('placing')"), await pg.evaluate(LOGS))
            await pg.click('#plUse'); await pg.wait_for_timeout(200); check("r4_the_pin_is_kept_and_save_works_again", at[:33] in await T(pg, '#lfPos') and await T(pg, '#lfSave') == 'Save catch' and await pg.evaluate("!document.querySelector('#lfSave').disabled"), [at, await T(pg, '#lfPos'), await T(pg, '#lfSave')])
            got = await save(pg); check("r4_it_saves_the_pin", len(got) == 2 and all(e["lat"] is not None for e in got.values()), got)
            check("r3_4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_look():   # 7
            ctx, pg = await page(log=[entry("a", *SEA)])
            await newcatch(pg); await pg.click('#lfMove'); await pg.click('#lfWays [data-way=spots]'); await pg.click('#lfWays [data-way=spots]'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200)
            check("r7_only_looking_at_my_spots_keeps_the_gps_answer", "33° 17.400′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await tap(pg, '#lfClose')
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=5)); await newcatch(pg); await pg.click('#lfMove'); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(300); p0 = await T(pg, '#plAt'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200)
            check("r7_a_fix_never_moves_the_pin", await T(pg, '#plAt') == p0, p0); await pg.click('#plCancel'); await pg.wait_for_timeout(200); check("r7_cancel_goes_back_to_the_gps_answer", "33° 17.400′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await tap(pg, '#lfClose')
            check("r7_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_unused():   # 8, 10, 18: typed and not used yet
            ctx, pg = await page(log=[entry("a", *SEA)])
            await edit(pg, "a"); await typed(pg, '33 10.5 118 20.0', False); await pg.click('#lfSave'); await pg.wait_for_timeout(500)
            check("r8_save_never_drops_typed_coordinates", await pg.evaluate("!document.querySelector('#logForm').hidden") and 'Use this place' in await T(pg, '#toast') and near({e["id"]: e for e in await pg.evaluate(LOGS)}["a"], *SEA), await T(pg, '#toast'))
            await pg.press('#lfLL', 'Enter'); await pg.wait_for_timeout(200); check("r8_enter_uses_them", "33° 10.500′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await typed(pg, '28.5 115.5', False); await pg.press('#lfLL', 'Enter'); await pg.wait_for_timeout(200); check("r8_enter_never_answers_the_question", "33° 10.500′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await tap(pg, '#lfClose')
            await edit(pg, "a"); await ways(pg); await pg.click('#lfWays [data-way=gps]'); await pg.click('#lfSave'); await pg.wait_for_timeout(200); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(700)
            check("r10_my_location_failing_never_saves_the_old_place_quietly", await pg.evaluate("!document.querySelector('#logForm').hidden && !document.querySelector('#lfSave').disabled") and 'hasn’t changed' in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await tap(pg, '#lfClose')
            for t in ("33.3683 South 118.52 West", "118 31.2 East 33 22.1", "-33.3683 -118.52"):
                await edit(pg, "a"); await typed(pg, t, False); check(f"r18_refuses {t}", await pg.evaluate("document.querySelector('#lfLLUse').disabled"), await T(pg, '#lfLLRead')); await tap(pg, '#lfClose')
            check("r8_10_18_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_boat():   # 6: the map following the boat
            ctx, pg = await page(log=[entry("a", *SEA)])
            await tap(pg, '#btnLocate'); await pg.evaluate("__geo.boat(33.29, -118.27)"); await pg.wait_for_timeout(300); await edit(pg, "a"); await spot(pg, 'Halibut drift'); await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(400)
            h0 = await pg.evaluate(drag); await pg.evaluate("__geo.boat(33.30, -118.28)"); await pg.wait_for_timeout(700); h1 = await pg.evaluate(drag); check("r6_the_map_never_follows_the_boat_away_from_the_pin", abs(h0[0] - h1[0]) + abs(h0[1] - h1[1]) < 3, [h0, h1])
            await pg.click('#plCancel'); await tap(pg, '#lfClose'); check("r6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_fill():   # 11: the tide, moon and light fill-in never writes an old place back over an edit
            log = [entry(f"o{k:03}", *SEA, ago=300 + k, cond={"live": False}) for k in range(300)]; ctx, pg = await page(log=log)
            mv = dict(log[299], lat=33.31, lon=-118.33); await pg.evaluate("sfcT.catchPlace.fill(); 0"); await pg.wait_for_timeout(40); await pg.evaluate(PUT, [mv])
            for _ in range(100):   # (until it has filled them all: how long depends on the machine)
                await pg.wait_for_timeout(250)
                if sum("sun" in x["cond"] for x in await pg.evaluate(LOGS)) >= 299: break
            await pg.wait_for_timeout(500)
            e = next(x for x in await pg.evaluate(LOGS) if x["id"] == "o299"); check("r11_the_fill_in_never_undoes_a_move", near(e, 33.31, -118.33), e); check("r11_and_still_fills_in", sum("sun" in x["cond"] for x in await pg.evaluate(LOGS)) >= 299); await ctx.close()

        async def s_back():   # Back while a catch is being edited: the form and what's typed in it are never left behind Home
            ctx, pg = await page(log=[entry("a", *SEA)])
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600)
            await tap(pg, '#home [data-go=log], #home [data-sec=log], #hbar [data-bar=log]'); await pg.wait_for_timeout(500); await pg.click('.hlrow[data-id="a"]'); await pg.wait_for_timeout(400); await pg.click('#hlogDetail [data-act=edit]'); await pg.fill('#lfNotes', 'half typed')
            for _ in range(3):
                if await pg.evaluate("document.body.dataset.sec") == 'home': break
                await pg.evaluate("history.back()"); await pg.wait_for_timeout(500)
            r = await pg.evaluate("(() => { const f = document.querySelector('#logForm'), b = document.querySelector('#lfSave').getBoundingClientRect(), e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return [document.body.dataset.sec, f.hidden, f.inert, f.getAttribute('aria-hidden'), !!e && e.id]; })()")
            check("back_never_leaves_the_form_behind_home", r == ['home', False, False, None, 'lfSave'], r)
            await ways(pg); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(400); t0 = await T(pg, '#plAt'); await pull(pg); check("back_the_pin_works_over_home", await T(pg, '#plAt') not in ('', t0), t0); await pg.click('#plCancel')
            got = await save(pg); check("back_the_edit_saves", got["a"]["notes"] == 'half typed' and await pg.evaluate("document.querySelector('#logForm').hidden && document.querySelector('#map').inert === (document.body.dataset.sec !== 'map')"), got); check("back_no_errors", not pg.errs, pg.errs); await ctx.close()

        # ---- the second review of Dec 23 ----
        async def s_wait2():   # 1, 2, 6, 7, 8
            ctx, pg = await page(log=[entry("a", *SEA)])
            await newcatch(pg); await pg.click('#lfMove'); await pg.click('#lfWays [data-way=type]'); await pg.click('#lfSave'); await pg.wait_for_timeout(200); await pg.fill('#lfLL', '33 10.5 118 20.0'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(900)
            check("s1_typing_while_save_waits_stops_the_save", len(await pg.evaluate(LOGS)) == 1 and await T(pg, '#lfSave') == 'Save catch' and await pg.input_value('#lfLL') == '33 10.5 118 20.0', await T(pg, '#lfSave'))
            await pg.click('#lfLLUse'); check("s1_and_the_typed_place_is_used", "33° 10.500′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await tap(pg, '#lfClose')
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=5)); await newcatch(pg); await pg.click('#lfMove'); await pg.click('#lfWays [data-way=spots]'); await pg.click('#lfSave'); await pg.wait_for_timeout(200); await pg.click('#lfMineL button:has-text("Rockpile south")'); await pg.wait_for_timeout(400)
            check("s2_choosing_a_spot_stops_the_waiting_save", await T(pg, '#lfSave') == 'Save catch' and await pg.evaluate("!document.querySelector('#lfSave').disabled"), await T(pg, '#lfSave'))
            await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(900); check("s2_and_nothing_is_saved_by_itself", len(await pg.evaluate(LOGS)) == 1 and await pg.evaluate("!document.querySelector('#logForm').hidden")); await tap(pg, '#lfClose')
            await edit(pg, "a"); await typed(pg, '33 10.5 118 20.0', False); await pg.click('#lfWays [data-way=map]'); await pg.wait_for_timeout(300); await pg.click('#plCancel'); await pg.click('#lfSave'); await pg.wait_for_timeout(500)
            check("s6_typed_coordinates_are_still_there_after_the_pin", await pg.evaluate("!document.querySelector('#logForm').hidden && !document.querySelector('#lfType').hidden") and await pg.input_value('#lfLL') == '33 10.5 118 20.0' and 'Use this place' in await T(pg, '#toast'), await T(pg, '#toast'))
            await spot(pg, 'Rockpile south'); got = await save(pg); check("s6_choosing_a_spot_settles_it", near(got["a"], 33.268, -118.289), got["a"])
            await newcatch(pg); await pg.click('#lfSave'); await pg.wait_for_timeout(200); await pg.fill('#lfTime', ''); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(600)
            check("s7_clearing_the_time_while_it_waits_asks_for_the_time", 'Enter the date and time' in await T(pg, '#toast') and await pg.evaluate("!document.querySelector('#lfSave').disabled"), await T(pg, '#toast')); await tap(pg, '#lfClose')
            await newcatch(pg, True); await pg.wait_for_timeout(800); k = len(await pg.evaluate(LOGS)); await pg.evaluate("(() => { const p0 = IDBObjectStore.prototype.put, q = document.querySelector('#lfQuick'); window.__puts = []; IDBObjectStore.prototype.put = function (...a) { if (a[0] && a[0].species) __puts.push(a[0].id); return p0.apply(this, a); }; q.click(); q.click(); })()"); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(900)
            check("s8_a_double_tap_logs_one_fish", len(set(await pg.evaluate("__puts"))) == 1 and len(await pg.evaluate(LOGS)) == k + 1, [k, await pg.evaluate("__puts")])
            check("s1_8_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_keep():   # 3, 4, 5: the readings a catch came with are never lost
            ctx, pg = await page(log=[entry("typo", *SEA, ago=300), entry("back", *SEA, ago=2), entry("later", *SEA, ago=2), entry("err", *SEA, ago=2), entry("creep", *SEA, ago=300, cond={"live": False, "depthFt": 420}), entry("mixed", *SEA, ago=1, cond={"live": True, "depthFt": 420})])
            async def go(i, f, *a): await edit(pg, i); await f(*a); return (await save(pg))[i]["cond"]
            async def when(v): await pg.fill('#lfTime', v); await pg.dispatch_event('#lfTime', 'change')
            la = lambda h: (FIX - datetime.timedelta(hours=h + 8)).strftime("%Y-%m-%dT%H:%M")
            c = await go("typo", when, la(1)); check("s3_a_catch_set_to_today_reads_todays_water", c.get("sst", {}).get("f") not in (None, 50.5), c)
            await tap(pg, '#hbar [data-bar=log]'); await pg.wait_for_timeout(500); await pg.click('.hlrow[data-id="typo"]'); await pg.wait_for_timeout(400); d = await T(pg, '#hlogDetail'); check("s3_its_page_shows_only_its_own_water", '50.5' not in d and 'First readings' not in d, d)
            await tap(pg, '#hbar [data-bar=map]'); await pg.wait_for_timeout(300); c = await go("typo", when, la(300)); check("s3_set_back_its_own_readings_return", c.get("sst", {}).get("f") == 50.5 and c["wind"]["kn"] == 33 and "was" not in c, c)
            await go("back", spot, pg, 'Kelp corner'); await pg.clock.set_system_time(FIX + datetime.timedelta(hours=5)); c = await go("back", typed, pg, '33.29 -118.27'); check("s3_moved_back_hours_later_its_own_readings_return", c.get("sst", {}).get("f") == 50.5 and "was" not in c, c)
            await pg.clock.set_system_time(FIX); c = await go("later", spot, pg, 'Kelp corner'); f = c["sst"]["f"]; await pg.clock.set_system_time(FIX + datetime.timedelta(hours=20)); c = await go("later", typed, pg, '33.3110 -118.3310')
            check("s3_a_nudge_the_next_day_keeps_the_new_places_own_water", c.get("sst", {}).get("f") == f and (c.get("was") or {}).get("sst", {}).get("f") == 50.5, c)
            await pg.clock.set_system_time(FIX); await pg.evaluate("(() => { const s0 = Array.prototype.sort; window.__fix = () => { Array.prototype.sort = s0; }; Array.prototype.sort = function (f) { if (this[0] && this[0].s && 'd' in this[0]) throw new Error('made up'); return s0.call(this, f); }; })()")
            c = await go("err", spot, pg, 'Kelp corner'); await pg.evaluate("__fix()"); check("s4_an_error_while_reading_sets_the_old_readings_aside", "sst" not in c and (c.get("was") or {}).get("sst", {}).get("f") == 50.5 and "moon" in c, c)
            for k in range(1, 6): c = await go("creep", typed, pg, f'{33.29 + .0038 * k:.4f} -118.27')
            check("s5_small_steps_never_carry_the_depth_a_mile", "depthFt" not in c, c)
            c = await go("mixed", typed, pg, '33.2933 -118.27'); check("t1_a_nudge_reads_the_water_and_keeps_the_depth", c.get("sst") and c.get("depthFt") == 420, c)
            await pg.clock.set_system_time(FIX + datetime.timedelta(hours=20)); c = await go("mixed", typed, pg, '33.2867 -118.27')
            check("t1_the_kept_depth_never_makes_that_water_count_farther_off", "sst" not in c and near({"lat": c["was"]["lat"], "lon": c["was"]["lon"]}, 33.2933, -118.27), c)
            check("s3_5_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def run(f):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran_to_its_end", False, str(e)[:400])
        await asyncio.gather(*(run(f) for f in (s_open, s_wait, s_nogps, s_type)))
        await asyncio.gather(*(run(f) for f in (s_pin, s_cond, s_backup, s_spot, s_fit)))
        await asyncio.gather(*(run(f) for f in (s_pages, s_far, s_races, s_look, s_unused, s_boat, s_fill)))
        await asyncio.gather(*(run(f) for f in (s_wait2, s_keep, s_back)))
        await b.close()
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)

asyncio.run(main())
