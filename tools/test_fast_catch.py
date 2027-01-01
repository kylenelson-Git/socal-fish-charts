"""Tap a fish and it's saved (requirement: the spec's "Six interface improvements", part 3; approved by Kyle from the pictures, Dec 23, 2026, 7:00 PM).
Every catch, spot and position here is invented.
    python3 tools/run_gate.py --only test_fast_catch.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_fast_catch.py)"""
import asyncio, datetime, json, re, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: 12:15 PM Pacific
SEA, SEA2 = (33.29, -118.27), (33.31, -118.29)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
def iso(hours_ago=0): return (FIX - datetime.timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
def about(t, hours_ago=0):   # within half a minute of that moment (the test's clock runs on)
    return abs((datetime.datetime.fromisoformat(t.replace("Z", "+00:00")) - (FIX - datetime.timedelta(hours=hours_ago))).total_seconds()) < 30
def cut(e):   # a catch as it stands when the app is killed between the tap and the readings
    return {**e, "cond": {"live": True, "pend": True}}
def entry(i, species="Yellowtail", ago=30, **k):
    return {**{"id": i, "v": 1, "t": iso(ago), "lat": SEA[0], "lon": SEA[1], "src": "gps", "species": species, "count": 2, "kept": "kept", "size": None, "bait": "Sardine", "method": "", "notes": "old notes", "photo": None,
            "cond": {"live": True, "sst": {"f": 50.5, "day": "2026-12-09"}, "sun": {"phase": "night", "txt": "seeded"}, "moon": {"name": "Full moon", "lit": 99}}}, **k}
# GPS that answers when the test says so: __geo.go(lat, lon) or __geo.no()
GEO = """(() => { const w = []; window.__geo = { n: 0, wait: () => w.length, go: (a, b, acc = 10, ago = 0) => { for (const [ok] of w.splice(0)) ok({ coords: { latitude: a, longitude: b, accuracy: acc, speed: null, heading: null }, timestamp: Date.now() - ago * 1000 }); },
  no: () => { for (const [, no] of w.splice(0)) no && no({ code: 2, message: 'no fix' }); } };
  const g = { getCurrentPosition: (ok, no) => { __geo.n++; w.push([ok, no]); }, watchPosition: () => 1, clearWatch: () => {} };
  Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g });
  const put = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) { if ((window.__full || (window.__fullFill && !(a[0].cond || {}).pend)) && this.name === 'log') throw new DOMException('full', 'QuotaExceededError'); return put.apply(this, a); }; })();"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => { o.result.close(); r(q.result); }; q.onerror = () => r([]); }; })"
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
QUIET = 800   # taps in the first moment after a form or a card appears do nothing, on purpose


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(log=None, vp=(390, 844), look='day', last=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            state = json.dumps({"screen": "night" if look == "nv" else look, "nightRed": look == "nv", "port": 0}); more = f"localStorage.setItem('sfc.logLast', JSON.stringify({json.dumps(last)}));" if last else ''
            await ctx.add_init_script(GEO + f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({state}));"
                f" localStorage.setItem('sfc.ver', '\"0.36.46\"'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(FIX.timestamp() * 1000)}'); {more} }} }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(5000); pg.errs = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            if log: await pg.goto(BASE + "licenses.html", timeout=60000); await pg.evaluate(PUT, log)
            await opened(pg); return ctx, pg
        async def again(pg):   # the app killed and opened again
            await pg.evaluate("window.__same = 1"); await pg.reload(wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700); assert not await pg.evaluate("window.__same")
        async def opened(pg):
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        see = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return !!e && e.checkVisibility(); }", sel)
        async def until(pg, js, ms=9000):
            for _ in range(ms // 100):
                if await pg.evaluate(js): return True
                await pg.wait_for_timeout(100)
            return False
        async def logs(pg): return {e["id"]: e for e in await pg.evaluate(LOGS)}
        async def calm(pg): await pg.evaluate("() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)))"); await pg.wait_for_timeout(QUIET)   # a form or a card takes no tap until 0.6 s after it is on the screen (hush in app.js), and a busy machine draws it late
        async def new(pg, wait=QUIET): await pg.evaluate("document.querySelector('#btnCatch').click()"); await (calm(pg) if wait == QUIET else pg.wait_for_timeout(wait))
        fish = lambda s: f'#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="{s}"]'
        async def done(pg): return await until(pg, "document.querySelector('#logForm').hidden && !!document.querySelector('#savedCard') && !document.querySelector('#savedCard').hidden", 4000)
        async def filled(pg): return await until(pg, "!!document.querySelector('#savedCard') && !document.querySelector('#savedCard').hidden && document.querySelector('#savedCard').dataset.done === '1'", 9000)
        async def tapped(pg, s="Yellowtail"): await pg.tap(fish(s)); return await done(pg)
        near = lambda e, at, d=2e-5: bool(e) and e["lat"] is not None and abs(e["lat"] - at[0]) < d and abs(e["lon"] - at[1]) < d

        async def s_form():   # what the form shows
            for vp in ((390, 844), (375, 667), (320, 568), (844, 390)):
                ctx, pg = await page(vp=vp); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200)
                if vp[0] == 390:
                    check("1_the_form_says_what_a_tap_does", 'Tap the fish. That saves it.' in await T(pg, '#logForm') and await T(pg, '#lfTitle') == 'Log a catch', await T(pg, '#logForm'))
                    hid = [s for s in ('#lfSave', '#lfStep', '#lfKept', '#lfSize', '#lfBait', '#lfMethod', '#lfTime', '#lfPhoto', '#lfNotes', '#lfCond', '#lfSeenCur', '#lfQuick') if await see(pg, s)]
                    check("1_nothing_else_shows_until_add_details", not hid and await T(pg, '#lfMore') == 'Add details first', hid)
                    check("1_no_fish_is_picked_ahead", await pg.evaluate("document.querySelectorAll('#lfSpecies .on').length") == 0)
                    check("1_the_place_shows_and_can_be_changed", "33° 17.400′ N" in await T(pg, '#lfPos') and await see(pg, '#lfMove'))
                g = await pg.evaluate("""[...document.querySelectorAll('#lfSpecies .lfgrp button')].map(b => { const r = b.getBoundingClientRect(); return { s: b.dataset.s, x: Math.round(r.left), w: r.width, h: r.height, over: b.scrollWidth > b.clientWidth + 1 || [...b.childNodes].filter(n => n.nodeType === 3).some(n => [...n.data.matchAll(/\\S+/g)].some(m => { const q = document.createRange(); q.setStart(n, m.index); q.setEnd(n, m.index + m[0].length); return q.getClientRects().length > 1; })), px: parseFloat(getComputedStyle(b).fontSize) }; })""")
                cols = len({x["x"] for x in g})
                check(f"1_big_buttons_two_across_at_{vp[0]}", len(g) > 20 and cols == 2 and all(x["h"] >= 60 and x["w"] >= 125 and not x["over"] and x["px"] >= (15 if vp[0] < 360 else 16) for x in g), [cols, [x for x in g if x["h"] < 60 or x["w"] < 125 or x["over"] or x["px"] < 15][:4]])
                foot = await pg.evaluate("(() => { const r = document.querySelector('#lfMore').getBoundingClientRect(); return [r.top, r.bottom, innerHeight, document.documentElement.scrollWidth, innerWidth]; })()")
                check(f"1_add_details_stays_in_reach_at_{vp[0]}", foot[1] <= foot[2] and foot[1] - foot[0] >= 44 and foot[3] <= foot[4], foot)
                if vp[0] == 390: await pg.tap('#lfClose'); check("1_closing_saves_nothing", await logs(pg) == {})
                await ctx.close()

        async def s_tap():   # one tap, saved at once; the place and the water come after
            ctx, pg = await page(log=[entry("old")]); before = await logs(pg)
            await new(pg); ok = await tapped(pg); l = await logs(pg); e = next((x for i, x in l.items() if i != "old"), None)
            check("2_saved_before_gps_answers", ok and len(l) == 2 and bool(e) and e["species"] == "Yellowtail" and e["count"] == 1 and e["kept"] == "kept" and e["lat"] is None and about(e["t"]), [ok, e])
            t = await T(pg, '#savedCard'); check("2_the_card_says_so", 'Yellowtail saved' in t and '12:15 PM' in t and 'Finding your position' in t and 'kept' in t, t)
            check("2_one_gps_request", await pg.evaluate("__geo.n") == 1, await pg.evaluate("__geo.n"))
            await pg.evaluate("__geo.go(33.29, -118.27)"); ok = await filled(pg); e2 = (await logs(pg)).get(e["id"]) if e else None
            check("2_then_its_place_and_water", ok and near(e2, SEA) and e2["src"] == "gps" and e2["t"] == e["t"] and all(k in e2["cond"] for k in ("port", "sst", "sun", "moon")) and "pend" not in e2["cond"], e2)
            t = await T(pg, '#savedCard'); check("2_the_card_shows_the_water", re.search(r'\d\d(\.\d)?°F', t) and 'Finding' not in t, t)
            check("2_the_old_catch_is_untouched", (await logs(pg))["old"] == before["old"])
            check("2_the_map_shows_both", await pg.evaluate("document.querySelectorAll('#map .ck').length") == 2)
            btn = await pg.evaluate("[...document.querySelectorAll('#savedCard button')].map(b => [b.innerText.trim() || b.getAttribute('aria-label'), Math.round(b.getBoundingClientRect().height)])")
            check("2_the_cards_buttons", [x[0] for x in btn if x[0] not in ('×', 'Close')] == ['Undo', 'One more', 'Details'] and all(x[1] >= 44 for x in btn), btn)
            check("2_no_words_about_going", not re.search(r'\b(go|no-go|safe)\b', t, re.I), t)
            shown = await pg.evaluate("performance.now()"); await pg.wait_for_timeout(16000); still = await see(pg, '#savedCard'); gone = await until(pg, "document.querySelector('#savedCard').hidden", 9000)
            check("2_the_card_stays_about_20_seconds", still and gone); check("2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_undo():
            ctx, pg = await page(log=[entry("old")]); before = await logs(pg)
            await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svUndo'); await pg.wait_for_timeout(400)
            check("3_undo_removes_only_that_fish", await logs(pg) == before and not await see(pg, '#savedCard'), list(await logs(pg)))
            check("3_and_says_so", 'Removed' in await T(pg, '#toast'), await T(pg, '#toast'))
            await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(1500); check("3_a_late_position_doesnt_bring_it_back", await logs(pg) == before)
            await new(pg); await tapped(pg, "Halibut"); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); await calm(pg); await pg.tap('#svUndo'); await pg.wait_for_timeout(400)
            check("3_undo_after_its_readings_too", await logs(pg) == before); check("3_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_habit():   # Undo is never where Log a catch or Save spot was: a second tap from habit took the fish away (second bug hunt, Dec 25)
            mid = "s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }"
            under = """r => [.05, .25, .5, .75, .95].flatMap(x => [.1, .5, .9].map(y => document.elementFromPoint(r[0] + (r[2] - r[0]) * x, r[1] + (r[3] - r[1]) * y))).filter(e => e && e.closest('#svUndo')).length"""
            for vp in ((320, 568), (360, 640), (375, 667), (390, 844), (412, 915), (430, 932), (844, 390), (768, 1024)):
                ctx, pg = await page(vp=vp); log, spot = await pg.evaluate(mid, '#btnCatch'), await pg.evaluate(mid, '#btnSpot'); await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); await calm(pg)
                hit = [await pg.evaluate(under, r) for r in (log, spot)]; await pg.touchscreen.tap((log[0] + log[2]) / 2, (log[1] + log[3]) / 2); await pg.wait_for_timeout(700)
                check(f"3_a_tap_where_log_a_catch_was_removes_nothing_{vp[0]}x{vp[1]}", hit == [0, 0] and len(await logs(pg)) == 1, [hit, len(await logs(pg)), await T(pg, '#toast')]); await ctx.close()

        async def s_back():   # a fish taken away by mistake comes back whole
            ctx, pg = await page(log=[entry("old")], last={"species": "Yellowtail", "kept": "kept", "bait": "Sardine", "method": "Fly-line", "unit": "lb"}); await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg)
            strip = lambda l: sorted(json.dumps({k: v for k, v in e.items() if k != 'id'}, sort_keys=True) for e in l.values()); was = strip(await logs(pg))
            await calm(pg); await pg.tap('#svUndo'); await until(pg, "document.querySelector('#toast .undo')", 3000); gone = len(await logs(pg)); ok = await see(pg, '#toast .undo')
            if ok: await pg.tap('#toast .undo'); await pg.wait_for_timeout(800)
            check("3_the_removed_note_puts_it_back", ok and gone == 1 and strip(await logs(pg)) == was and 'is back' in await T(pg, '#toast'), [ok, gone, await logs(pg), await T(pg, '#toast')])
            await pg.wait_for_timeout(1500); check("3_once_and_on_the_map", len(await logs(pg)) == 2 and await pg.evaluate("document.querySelectorAll('#map .ck').length") == 2); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svUndo'); ok = await until(pg, "document.querySelector('#toast .undo')", 3000)   # before GPS answered: it's still looked for
            if ok: await pg.tap('#toast .undo'); await pg.wait_for_timeout(500); await pg.evaluate("__geo.go(33.29, -118.27)");
            for _ in range(90):
                l = list((await logs(pg)).values())
                if l and "pend" not in l[0]["cond"]: break
                await pg.wait_for_timeout(100)
            check("3_back_before_its_readings_it_still_gets_them", ok and len(l) == 1 and near(l[0], SEA) and "sst" in l[0]["cond"] and "pend" not in l[0]["cond"], l); check("3_back_no_errors", not pg.errs, pg.errs); await ctx.close()
            # a tide still on its way when it's taken away and put back: it gets it all the same
            ctx, pg = await page(last={"species": "Halibut", "kept": "released", "bait": "Sardine", "method": "Drift", "unit": "lb"}); gate = asyncio.Event(); t0 = FIX.replace(hour=0, minute=0) - datetime.timedelta(days=1)
            async def tide(r): await gate.wait(); await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"}, json={"predictions": [{"t": (t0 + datetime.timedelta(hours=6 * i)).strftime("%Y-%m-%d %H:%M"), "v": "5.0" if i % 2 else "1.0", "type": "H" if i % 2 else "L"} for i in range(17)]})
            await pg.route(lambda u: 'product=predictions' in u, tide); await pg.evaluate("for (const k of Object.keys(localStorage)) if (k.startsWith('sfc.tg.')) localStorage.removeItem(k)")
            LAST = "localStorage.getItem('sfc.logLast')"; await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); await calm(pg); l0, mine = list((await logs(pg)).values()), await pg.evaluate(LAST); await pg.tap('#svUndo'); await until(pg, "document.querySelector('#toast .undo')", 3000)
            # no room just then: it says so, and can be tried again
            await pg.evaluate("window.__full = true"); await pg.tap('#toast .undo'); await until(pg, "/Couldn/.test(document.querySelector('#toast').textContent)", 3000); t, again = await T(pg, '#toast'), await see(pg, '#toast .undo'); await pg.evaluate("window.__full = false")
            if again: await pg.tap('#toast .undo'); await pg.wait_for_timeout(600)
            back, last = list((await logs(pg)).values()), await pg.evaluate(LAST); gate.set()
            for _ in range(120):
                l = list((await logs(pg)).values())
                if l and "tide" in l[0]["cond"]: break
                await pg.wait_for_timeout(100)
            check("3_no_room_to_put_it_back_can_be_tried_again", again and 'put it back' in t and len(back) == 1, [again, t, len(back)]); check("3_back_its_the_last_fish_again", last == mine and 'Yellowtail' in last, [last, mine])
            check("3_back_a_late_tide_still_arrives", "tide" not in l0[0]["cond"] and len(l) == 1 and "tide" in l[0]["cond"] and "sst" in l[0]["cond"] and "pend" not in l[0]["cond"], [sorted(l0[0]["cond"]), [sorted(x["cond"]) for x in l]]); check("3_back_late_no_errors", not [x for x in pg.errs if 'uota' not in x], pg.errs); await ctx.close()

        async def s_more():
            ctx, pg = await page(); await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg)
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=4)); await calm(pg); await pg.tap('#svMore'); await pg.wait_for_timeout(400); l = list((await logs(pg)).values())
            check("4_one_more_is_a_catch_of_its_own", len(l) == 2 and [about(t, h) for t, h in zip(sorted(x["t"] for x in l), (0, -4 / 60))] == [True, True] and all(x["species"] == "Yellowtail" and x["count"] == 1 for x in l), l)
            await pg.evaluate("__geo.go(33.31, -118.29)"); await filled(pg); l = sorted((await logs(pg)).values(), key=lambda x: x["t"]); check("4_with_its_own_place", len(l) == 2 and near(l[0], SEA) and near(l[1], SEA2), [(x["lat"], x["lon"]) for x in l])
            await calm(pg); await pg.tap('#svUndo'); await pg.wait_for_timeout(400); l = list((await logs(pg)).values()); check("4_undo_takes_back_the_last_one_only", len(l) == 1 and near(l[0], SEA), l)
            await ctx.close()

        async def s_double():   # the second half of a double tap does nothing
            ctx, pg = await page()
            async def twice(sel, gap=90):
                r = await pg.evaluate("s => { const e = document.querySelector(s); if (!e.closest('#lfSpecies')) e.scrollIntoView({ block: 'nearest' }); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }", sel)
                await pg.touchscreen.tap(*r); await pg.wait_for_timeout(gap); await pg.touchscreen.tap(*r); await pg.wait_for_timeout(1000)
            await new(pg); await twice(fish("Yellowtail")); check("5_a_double_tap_on_a_fish_saves_one", len(await logs(pg)) == 1 and await see(pg, '#savedCard'), len(await logs(pg)))
            check("5_and_opens_nothing_on_the_map_under_it", not await see(pg, '#readout'))
            await twice('#svMore'); check("5_a_double_tap_on_one_more_adds_one", len(await logs(pg)) == 2, len(await logs(pg)))
            await pg.tap('#svClose'); await pg.wait_for_timeout(300); check("5_close_keeps_the_catch", not await see(pg, '#savedCard') and len(await logs(pg)) == 2)
            await twice('#btnCatch'); check("5_a_double_tap_on_the_catch_button_saves_nothing", len(await logs(pg)) == 2 and await see(pg, '#logForm'), len(await logs(pg)))
            await twice('#lfMore'); check("5_a_double_tap_on_add_details_saves_nothing", len(await logs(pg)) == 2 and await see(pg, '#lfSave') and await see(pg, '#lfStep'), len(await logs(pg)))
            check("5_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_gps():   # no GPS, late GPS, an old position, rough GPS
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(200); check("6_no_gps_still_shows_the_fish", await see(pg, fish("Yellowtail")) and 'No position yet' in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await tapped(pg); await pg.evaluate("__geo.no()"); await filled(pg); e = list((await logs(pg)).values()); t = await T(pg, '#savedCard')
            check("6_no_gps_saves_without_a_place", len(e) == 1 and e[0]["lat"] is None and e[0]["src"] == 'none' and "sst" not in e[0]["cond"] and 'No position yet' in t and '°F' not in t, [e, t])
            await calm(pg); await pg.tap('#svUndo'); await pg.wait_for_timeout(300)
            await new(pg); await tapped(pg); await pg.clock.set_system_time(FIX + datetime.timedelta(seconds=75)); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); e = list((await logs(pg)).values())
            check("6_gps_a_minute_late_is_not_this_fish", len(e) == 1 and e[0]["lat"] is None and 'No position yet' in await T(pg, '#savedCard'), e)
            await calm(pg); await pg.tap('#svUndo'); await pg.wait_for_timeout(300)
            await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200); n = await pg.evaluate("__geo.n"); await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=9)); await tapped(pg)
            check("6_a_position_from_minutes_ago_is_asked_again", await pg.evaluate("__geo.n") == n + 1); await pg.evaluate("__geo.go(33.31, -118.29)"); await filled(pg); e = list((await logs(pg)).values()); check("6_and_the_new_one_is_used", len(e) == 1 and near(e[0], SEA2), e)
            await calm(pg); await pg.tap('#svUndo'); await pg.wait_for_timeout(300)
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=20)); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27, 400)"); await tapped(pg); await filled(pg); check("6_a_rough_position_says_so", 'within about' in await T(pg, '#savedCard'), await T(pg, '#savedCard'))
            check("6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_details():
            ctx, pg = await page(); await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svDetails'); await calm(pg)
            check("7_details_opens_that_catch", await T(pg, '#lfTitle') == 'Edit catch' and await see(pg, '#lfStep') and not await see(pg, '#savedCard') and 'Finding your position' in await T(pg, '#lfPos'), [await T(pg, '#lfTitle'), await T(pg, '#lfPos')])
            check("7_without_asking_gps_twice", await pg.evaluate("__geo.n") == 1); await pg.tap('#lfStep [data-d="1"]'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(1500)
            check("7_the_position_shows_there", "33° 17.400′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden"); await pg.wait_for_timeout(800); e = list((await logs(pg)).values())
            check("7_saved_with_the_change_and_the_place", len(e) == 1 and e[0]["count"] == 2 and near(e[0], SEA) and "sst" in e[0]["cond"] and "pend" not in e[0]["cond"], e)
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=5)); await new(pg); await tapped(pg, "Halibut"); await calm(pg); await pg.tap('#svDetails'); await calm(pg); await pg.tap('#lfClose'); await pg.evaluate("__geo.go(33.31, -118.29)"); await pg.wait_for_timeout(1500)
            h = next((x for x in (await logs(pg)).values() if x["species"] == "Halibut"), None); check("7_closing_details_still_gets_the_place", near(h, SEA2) and "sst" in h["cond"], h)
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=9)); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg, "Bonito"); await filled(pg); await calm(pg); await pg.tap('#svDetails'); await calm(pg); await pg.fill('#lfNotes', 'on the drift'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden"); l = (await logs(pg)).values()
            h = next((x for x in l if x["species"] == "Bonito"), None); check("7_a_note_added_later_keeps_the_rest", len(l) == 3 and h["notes"] == 'on the drift' and near(h, SEA) and "sst" in h["cond"] and about(h["t"], -9 / 60), h); check("7_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_keep():   # fish that can't be kept; bait only with the same fish
            ctx, pg = await page(last={"species": "Calico bass", "kept": "released", "bait": "Plastic", "method": "Drift", "unit": "lb"})
            await new(pg); await tapped(pg, "Black sea bass"); t = await T(pg, '#savedCard'); e = list((await logs(pg)).values())
            check("8_a_fish_that_cant_be_kept_is_released", len(e) == 1 and e[0]["kept"] == "released" and 'released' in t and 'sea bass isn’t allowed in California' in t, [e, t]); check("8_no_bait_from_another_fish", e[0]["bait"] == '' and e[0]["method"] == '' and 'Plastic' not in t, e)
            await calm(pg); await pg.tap('#svClose'); await new(pg); await tapped(pg, "Calico bass"); e = next(x for x in (await logs(pg)).values() if x["species"] == "Calico bass"); t = await T(pg, '#savedCard')
            check("8_the_last_bait_comes_back_with_its_own_fish", e["bait"] == 'Plastic' and e["method"] == 'Drift' and 'Plastic' in t and e["kept"] == 'kept', [e, t])
            await calm(pg); await pg.tap('#svClose'); await new(pg); q = await T(pg, '#lfQuick'); await pg.evaluate("__geo.no()"); await pg.tap('#lfQuick'); await done(pg); l = [x for x in (await logs(pg)).values() if x["species"] == "Calico bass"]
            check("8_the_one_tap_button_uses_the_same_card", q.startswith('Log 1 calico bass, kept') and len(l) == 2 and 'Calico bass saved' in await T(pg, '#savedCard'), [q, len(l)]); check("8_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_fail():   # storage full, and the app closed right after the tap
            ctx, pg = await page(); await new(pg); await pg.evaluate("window.__full = true"); await pg.tap(fish("Yellowtail")); await pg.wait_for_timeout(500)
            check("9_a_save_that_fails_says_so_and_stays", await see(pg, '#logForm') and not await see(pg, '#savedCard') and 'Save failed.' in await T(pg, '#toast') and await logs(pg) == {}, [await T(pg, '#toast'), await logs(pg)])
            await pg.evaluate("window.__full = false"); await tapped(pg); check("9_and_the_next_tap_saves", len(await logs(pg)) == 1, await logs(pg))
            await again(pg); l = list((await logs(pg)).values()); check("9_closed_right_after_the_tap_it_is_still_there", len(l) == 1 and l[0]["species"] == "Yellowtail" and l[0]["lat"] is None, l); check("9_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200); await tapped(pg); await filled(pg); await pg.evaluate(PUT, [cut(next(iter((await logs(pg)).values())))]); await again(pg)
            l = []
            for _ in range(200):
                l = list((await logs(pg)).values())
                if "pend" not in l[0]["cond"]: break
                await pg.wait_for_timeout(100)
            check("9_killed_before_its_readings_they_are_read_at_the_next_start", len(l) == 1 and near(l[0], SEA) and "sst" in l[0]["cond"] and "pend" not in l[0]["cond"], l); await ctx.close()
            seeded = {"live": True, "pend": True, "sst": {"f": 61.5, "src": "mur", "day": "2026-12-05"}, "wind": {"kn": 9, "dir": 270, "at": "Nowhere buoy", "nm": 4}}
            ctx, pg = await page(log=[entry("six", ago=144, cond=seeded), entry("nopos", ago=1, lat=None, lon=None, src="none", cond={"live": True, "pend": True})]); await pg.wait_for_timeout(6000); l = await logs(pg)
            check("9_an_old_one_keeps_what_was_filled_in", l["six"]["cond"].get("sst") == seeded["sst"] and l["six"]["cond"].get("wind") == seeded["wind"] and "pend" not in l["six"]["cond"], l["six"]); check("9_one_without_a_place_is_a_plain_no_position", "pend" not in l["nopos"]["cond"] and l["nopos"]["lat"] is None, l["nopos"])
            await pg.evaluate("sfcT.v036.edit('six')"); await pg.wait_for_timeout(900); await pg.fill('#lfNotes', 'a note'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden"); e = (await logs(pg))["six"]; check("9_and_a_note_loses_nothing", e["notes"] == 'a note' and e["cond"].get("sst") == seeded["sst"] and e["cond"].get("wind") == seeded["wind"], e); await ctx.close()

        async def s_review():   # what a fresh reviewer broke (Dec 23)
            SLOW = """(() => { const f = window.fetch; window.fetch = (u, ...a) => /tides?and|noaa|identify|blocks\\.json/.test(String(u && u.url || u)) ? new Promise(r => setTimeout(r, window.__slow || 0)).then(() => f(u, ...a)) : f(u, ...a); })()"""
            ctx, pg = await page(); await pg.evaluate(SLOW); await pg.evaluate("window.__slow = 4000"); await new(pg); await tapped(pg); await calm(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(300); e = list((await logs(pg)).values())
            check("13_the_place_is_kept_as_soon_as_gps_answers", len(e) == 1 and near(e[0], SEA) and e[0]["src"] == 'gps' and e[0]["cond"].get("pend") is True, e); await pg.tap('#svDetails'); await calm(pg)
            check("13_details_while_the_water_is_read_has_the_place", "33° 17.400′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await pg.tap('#lfStep [data-d="1"]'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 20000); await pg.wait_for_timeout(1500); e = list((await logs(pg)).values())
            check("13_and_saving_keeps_place_and_water", len(e) == 1 and near(e[0], SEA) and e[0]["count"] == 2 and "sst" in e[0]["cond"] and "pend" not in e[0]["cond"], e); await ctx.close()
            for vp in ((390, 844), (320, 568)):
                ctx, pg = await page(vp=vp, log=[entry("old")]); await new(pg); top = "document.querySelector('#lfSpecies .lfgrp:not([data-g=recent]) button').getBoundingClientRect().top"; y = await pg.evaluate(top); await pg.evaluate("__geo.no()"); await pg.wait_for_timeout(100); y2 = await pg.evaluate(top)
                c = await pg.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }", fish("Yellowtail")); await pg.touchscreen.tap(*c) if y2 != y else None; await pg.wait_for_timeout(300)
                check(f"13_the_fish_dont_move_when_gps_gives_up_{vp[0]}", y2 == y or len(await logs(pg)) == 1, [y, y2]); await calm(pg)
                check(f"13_and_the_place_can_still_be_set_{vp[0]}", await see(pg, '#lfMove') and 'No position yet' in await T(pg, '#lfPos')); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await pg.evaluate("window.__fullFill = true"); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); t = await T(pg, '#savedCard'); e = list((await logs(pg)).values())
            check("13_a_failed_fill_is_said", len(e) == 1 and '°F' not in t and 'Tap Details to check location and water readings' in t, [t, e]); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27, 10, 600)"); await filled(pg); e = list((await logs(pg)).values()); check("13_a_position_measured_ten_minutes_ago_isnt_used", len(e) == 1 and e[0]["lat"] is None, e); await ctx.close()
            ctx, pg = await page(last={"species": "Yellowtail", "kept": "kept", "bait": "Sardine", "method": "Fly-line", "unit": "lb"}); await new(pg); await tapped(pg, "Halibut"); await calm(pg); await pg.tap('#svClose'); await new(pg); await pg.tap('#lfMore'); await calm(pg)
            check("13_the_full_form_brings_no_bait_from_another_fish", await pg.evaluate("[document.querySelector('#lfBait').value, document.querySelector('#lfMethod').value]") == ['', '']); await ctx.close()
            ctx, pg = await page(log=[entry("old", "Black sea bass")], last={"species": "Black sea bass", "kept": "kept", "bait": "", "method": "", "unit": "lb"}); await new(pg); await pg.tap('#lfQuick'); await done(pg); e = next((x for i, x in (await logs(pg)).items() if i != "old"), None)
            check("13_the_one_tap_button_never_keeps_a_protected_fish", bool(e) and e["kept"] == 'released', e)
            await pg.evaluate("location.hash = '#home'"); await pg.wait_for_timeout(1200)
            await still_boxes(pg, "#svUndo")
            r = await pg.evaluate("(() => { const b = document.querySelector('#svUndo'); if (!b.checkVisibility()) return 'gone'; const r = b.getBoundingClientRect(), h = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2); return [document.body.dataset.sec, b.contains(h), !!b.closest('[inert]')]; })()")
            check("13_undo_stays_in_reach_over_home", r == ['home', True, False] or r == ['map', True, False], r); await ctx.close()
            ctx, pg = await page(); await pg.evaluate("sfcT.fastTap(33.4, -118.6)"); await calm(pg); check("13_a_tapped_place_opens_the_fast_form", await see(pg, '#lfMore') and "33° 24.000′ N" in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await tapped(pg); await filled(pg); e = list((await logs(pg)).values()); check("13_and_that_place_is_saved", len(e) == 1 and near(e[0], (33.4, -118.6)) and e[0]["src"] == 'tap', e)
            await calm(pg); two = await pg.evaluate("(async () => { const b = document.querySelector('#svMore'); b.click(); for (let i = 0; i < 40; i++) { await new Promise(r => setTimeout(r, 1)); b.click(); } })()"); await pg.wait_for_timeout(600); check("13_one_more_tapped_again_and_again_adds_one", len(await logs(pg)) == 2, len(await logs(pg))); check("13_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_review2():   # what the second fresh reviewer broke (Dec 24)
            later = lambda pg, mins: pg.clock.set_system_time(FIX + datetime.timedelta(minutes=mins))
            only = lambda l, *not_: [x for i, x in l.items() if i not in not_]
            # 1. the same catch opened for editing from the Log book while GPS is still looking
            ctx, pg = await page(); await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svClose'); i = next(iter(await logs(pg))); await pg.evaluate("i => sfcT.v036.edit(i)", i); await calm(pg)
            check("14_edit_from_the_log_book_waits_for_the_same_gps", 'Finding' in await T(pg, '#lfPos'), await T(pg, '#lfPos')); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(600); await pg.fill('#lfNotes', 'a note'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 20000); e = only(await logs(pg))
            check("14_and_never_wipes_its_place", len(e) == 1 and near(e[0], SEA) and e[0]["src"] == 'gps' and e[0]["notes"] == 'a note' and "sst" in e[0]["cond"], e); await ctx.close()
            # 2, 3. a place is never carried to another time
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200); await later(pg, 15); await pg.tap('#lfMore'); await calm(pg); check("14_details_15_minutes_later_looks_again", 'Finding' in await T(pg, '#lfPos') and "33° 17" not in await T(pg, '#lfPos'), await T(pg, '#lfPos'))
            await pg.evaluate("__geo.go(33.31, -118.29)"); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 20000); e = only(await logs(pg)); check("14_and_saves_where_the_boat_is_then", len(e) == 1 and near(e[0], SEA2) and about(e[0]["t"], -.25), e); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svDetails'); await calm(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(300); await later(pg, 15); await pg.tap(fish("Halibut")); await pg.tap('#lfSave'); await calm(pg); await pg.tap('#lfAskNew'); await calm(pg)
            await pg.evaluate("__geo.go(33.31, -118.29)"); await pg.wait_for_timeout(300); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 20000); e = [x for x in only(await logs(pg)) if x["species"] == 'Halibut']; check("14_a_new_fish_from_an_old_form_isnt_put_at_the_old_place", len(e) == 1 and near(e[0], SEA2), e); await ctx.close()
            # 4. GPS that failed or was slow is asked again
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.no()"); await later(pg, 3); n = await pg.evaluate("__geo.n"); await tapped(pg); check("14_a_tap_after_gps_gave_up_asks_again", await pg.evaluate("__geo.n") == n + 1 and 'Finding' in await T(pg, '#savedCard'), await T(pg, '#savedCard'))
            await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); e = only(await logs(pg)); check("14_and_gets_the_place", len(e) == 1 and near(e[0], SEA), e); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); ok = await until(pg, "document.querySelector('#savedCard').innerText.includes('No position yet')", 16000); t = await T(pg, '#savedCard'); n = await pg.evaluate("__geo.n")
            check("14_slow_gps_gets_a_second_try", ok and n == 2 and 'Tap Details' in t, [ok, n, t]); await pg.wait_for_timeout(2000); await pg.evaluate("__geo.go(33.29, -118.27)"); ok = await filled(pg); e = only(await logs(pg)); t = await T(pg, '#savedCard')
            check("14_and_its_late_answer_is_used", ok and len(e) == 1 and near(e[0], SEA) and "sst" in e[0]["cond"] and 'No position' not in t and '°F' in t, [t, e]); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await until(pg, "document.querySelector('#savedCard').innerText.includes('No position yet')", 16000); gone = await until(pg, "document.querySelector('#savedCard').hidden", 24000); check("14_the_card_still_goes_away_while_it_tries", gone); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(2500); e = only(await logs(pg)); check("14_and_the_place_still_lands", len(e) == 1 and near(e[0], SEA) and "pend" not in e[0]["cond"], e); await ctx.close()
            # 5. the anchor alarm is never under the card or the form
            ctx, pg = await page(vp=(844, 390)); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await filled(pg); r = await pg.evaluate("(() => { const a = document.querySelector('#anAlarm'); a.hidden = false; const b = [...a.querySelectorAll('button')].find(x => x.checkVisibility()), r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })()"); check("14_the_anchor_alarms_button_is_over_the_card", r is True, r)
            await pg.evaluate("document.querySelector('#anAlarm').hidden = true"); await calm(pg); await new(pg); r = await pg.evaluate("(() => { const a = document.querySelector('#anAlarm'); a.hidden = false; const b = [...a.querySelectorAll('button')].find(x => x.checkVisibility()), r = b.getBoundingClientRect(); return b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); })()"); check("14_and_over_the_form", r is True, r); await ctx.close()
            # 6. a note saved while GPS looks is saved when it gives up
            ctx, pg = await page(); await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svDetails'); await calm(pg); await pg.fill('#lfNotes', '23 lb'); await pg.tap('#lfSave'); await pg.wait_for_timeout(200); await pg.evaluate("__geo.no()"); ok = await until(pg, "document.querySelector('#logForm').hidden", 15000); e = only(await logs(pg)); check("14_a_note_is_saved_when_gps_gives_up", ok and len(e) == 1 and e[0]["notes"] == '23 lb' and e[0]["lat"] is None, [ok, e]); await ctx.close()
            # 7. a second tab, and the app closed and opened again at once
            ctx, pg = await page(); await new(pg); await tapped(pg); p2 = await ctx.new_page(); await p2.clock.set_system_time(FIX); await p2.route("**/sw.js", lambda r: r.abort()); await p2.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); await opened(p2); await p2.wait_for_timeout(1500); await pg.bring_to_front(); await pg.evaluate("__geo.go(33.29, -118.27)"); ok = await filled(pg); e = only(await logs(pg)); check("14_a_second_tab_doesnt_end_the_wait", ok and len(e) == 1 and near(e[0], SEA), e); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await again(pg); await until(pg, "__geo.wait() > 0", 5000); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(2500); e = only(await logs(pg)); check("14_opened_again_at_once_it_still_finds_the_place", len(e) == 1 and near(e[0], SEA) and "pend" not in e[0]["cond"], e); await ctx.close()
            ctx, pg = await page(); await new(pg); await tapped(pg); await later(pg, 5); await again(pg); await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=5)); await pg.wait_for_timeout(1500); e = only(await logs(pg)); check("14_five_minutes_later_it_doesnt_ask", await pg.evaluate("__geo.n") == 0 and len(e) == 1 and e[0]["lat"] is None, [await pg.evaluate("__geo.n"), e]); await ctx.close()
            # 8, 11, 13. One more says so; a rough position keeps its warning; Undo takes back the fish the one-tap button offers
            ctx, pg = await page(log=[entry("old")], last={"species": "Yellowtail", "kept": "kept", "bait": "Sardine", "method": "", "unit": "lb"}); await new(pg); was = await T(pg, '#lfQuick'); await pg.evaluate("__geo.go(33.29, -118.27, 3000)"); await tapped(pg, "Halibut"); await filled(pg); await calm(pg); one = await T(pg, '#svT'); await pg.tap('#svMore'); await calm(pg); await pg.evaluate("__geo.go(33.29, -118.27, 3000)"); await filled(pg); two = await T(pg, '#svT'); check("14_one_more_is_seen_to_work", one == 'Halibut saved' and two == 'Halibut saved, 2 now', [one, two])
            t = await T(pg, '#svNote'); check("14_the_second_fish_says_the_position_is_rough_too", 'within about 1.6 nm' in t, t); await pg.tap('#svClose'); await calm(pg); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27, 3000)"); await pg.wait_for_timeout(300); t = await T(pg, '#lfPos'); check("14_and_so_does_the_next_form", 'within about 1.6 nm' in t, t); await pg.tap('#lfClose'); await ctx.close()
            ctx, pg = await page(log=[entry("old")], last={"species": "Yellowtail", "kept": "kept", "bait": "Sardine", "method": "", "unit": "lb"}); await new(pg); was = await T(pg, '#lfQuick'); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg, "Halibut"); await filled(pg); await calm(pg); await pg.tap('#svUndo'); await calm(pg); await new(pg); t = await T(pg, '#lfQuick'); check("14_a_fish_taken_back_isnt_offered_next", 'yellowtail' in t.lower() and t == was, [was, t]); await ctx.close()
            # 9. a phone whose storage hangs
            HANG = "(() => { const g = IDBObjectStore.prototype.getAll; IDBObjectStore.prototype.getAll = function (...a) { if (window.__hang && this.name === 'log') { const st = this, spin = () => { if (window.__hang) { const q = st.count(); q.onsuccess = spin; } }; spin(); return st.get('nothing'); } return g.apply(this, a); }; })()"
            ctx, pg = await page(); await pg.evaluate(HANG.replace("return st.get('nothing')", "return {}")); await new(pg); await pg.evaluate("window.__hang = true"); await pg.tap(fish("Yellowtail")); ok = await done(pg); check("14_the_card_shows_as_soon_as_its_stored", ok); await pg.wait_for_timeout(1000); await pg.tap('#svClose'); await pg.wait_for_timeout(200); check("14_and_can_be_closed", not await see(pg, '#savedCard')); await pg.evaluate("window.__hang = false"); await ctx.close()
            ctx, pg = await page(); await new(pg); await pg.evaluate("(() => { const p = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) { const st = this, r = p.apply(st, a); if (st.name === 'log') { const spin = () => { const q = st.count(); q.onsuccess = spin; }; spin(); } return r; }; })()"); await pg.tap(fish("Yellowtail")); ok = await until(pg, "!document.querySelector('#toast').hidden && /still saving/i.test(document.querySelector('#toast').textContent)", 9000); check("14_a_save_that_hangs_is_said", ok and not await see(pg, '#savedCard'), await T(pg, '#toast')); await ctx.close()
            # 10. the second half of a double tap on the card's own buttons
            for sel in ('#svUndo', '#svClose'):
                ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await filled(pg); await calm(pg); c = await pg.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }", sel); n = await pg.evaluate("__geo.n"); await pg.touchscreen.tap(*c); await pg.wait_for_timeout(200); await pg.touchscreen.tap(*c); await pg.wait_for_timeout(500)
                check(f"14_a_double_tap_on_{sel[3:].lower()}_touches_nothing_under_it", not await see(pg, '#readout') and not await see(pg, '#logForm') and await pg.evaluate("__geo.n") == n and not await see(pg, '#savedCard')); await ctx.close()
            # 12. the phone's clock set back
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await filled(pg); await calm(pg); await later(pg, -30); n = await pg.evaluate("__geo.n"); await pg.tap('#svMore'); await pg.wait_for_timeout(300); check("14_a_clock_set_back_doesnt_make_an_old_position_new", await pg.evaluate("__geo.n") == n + 1, await pg.evaluate("__geo.n")); await ctx.close()
            # 14, 15. the keyboard and a screen reader
            ctx, pg = await page(); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await tapped(pg); await filled(pg); await calm(pg); await pg.keyboard.press('Tab'); f = await pg.evaluate("document.activeElement.id"); await pg.wait_for_timeout(23000); check("14_the_card_waits_for_a_keyboard_thats_on_it", f.startswith('sv') and await see(pg, '#savedCard') and await pg.evaluate("document.activeElement.id") == f, f)
            check("14_its_note_is_read_out", await pg.evaluate("!!document.querySelector('#svNote').closest('[role=status], [aria-live]')")); check("14_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_review3():   # what the review of the joined copy broke (Dec 25)
            ctx, pg = await page(); await new(pg); await tapped(pg); await calm(pg); await pg.tap('#svDetails'); await calm(pg); await pg.evaluate("document.querySelector('#lfMove').click()"); await pg.wait_for_timeout(100); await pg.evaluate("document.querySelector('#lfWays button[data-way=type]').click()")
            await pg.fill('#lfLL', '33 10.500, 118 20.000'); await pg.evaluate("document.querySelector('#lfLLUse').click()"); await pg.wait_for_timeout(200); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 20000); i, was = next(iter((await logs(pg)).items()))
            await pg.evaluate("i => sfcT.v036.edit(i)", i); await calm(pg); t = await T(pg, '#lfPos'); waits = await pg.evaluate("__geo.wait()"); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(500); await pg.fill('#lfNotes', 'a note'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden", 20000); e = (await logs(pg))[i]
            check("15_a_place_set_by_hand_was_saved_while_gps_looked", waits > 0 and near(was, (33.175, -118.33333), 1e-3), [waits, was]); check("15_opened_again_it_isnt_looking_for_another", 'Finding' not in t, t); check("15_and_gps_never_replaces_it", near(e, (was["lat"], was["lon"])) and e["src"] == was["src"] and e["notes"] == 'a note', e); check("15_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_spot_after():   # an upright iPad: a fish, then the pin while the fish's card is still up (the iPad check, Dec 25)
            ctx, pg = await page(vp=(820, 1180)); await new(pg); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); await calm(pg); up = await see(pg, '#savedCard'); await pg.tap('#btnSpot'); await pg.wait_for_timeout(300)
            if not await see(pg, '#spotForm'): await pg.evaluate("__geo.go(33.29, -118.27)"); await until(pg, "!document.querySelector('#spotForm').hidden")
            top = await pg.evaluate("(() => { const b = document.querySelector('#sfSave').getBoundingClientRect(), e = document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2); return e && e.id; })()")
            check("16_save_a_spot_puts_the_last_fishs_card_away", up and not await see(pg, '#savedCard') and top == 'sfSave', [up, top]); check("16_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_place():   # a place chosen by hand, a spot tapped on the map
            ctx, pg = await page(); await new(pg); await pg.tap('#lfMove') if await see(pg, '#lfMove') else None; await pg.tap('#lfWays [data-way=type]'); await pg.fill('#lfLL', '33 10.500, 118 20.000'); await pg.tap(fish("Yellowtail")); await pg.wait_for_timeout(400)
            check("10_coordinates_typed_but_not_used_stop_the_save", await logs(pg) == {} and 'aren’t used yet' in await T(pg, '#toast'), await T(pg, '#toast')); await pg.evaluate("document.querySelector('#lfLLUse').click()"); await pg.wait_for_timeout(200); await tapped(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await filled(pg); l = list((await logs(pg)).values())
            check("10_a_typed_place_is_used_and_gps_never_replaces_it", len(l) == 1 and near(l[0], (33.175, -118.3333333), 1e-4) and l[0]["src"] == 'typed', l)
            await calm(pg); n = await pg.evaluate("__geo.n"); await pg.tap('#svMore'); await pg.wait_for_timeout(300); await filled(pg); l = list((await logs(pg)).values()); check("10_one_more_reuses_a_place_chosen_by_hand", len(l) == 2 and l[0]["lat"] == l[1]["lat"] and await pg.evaluate("__geo.n") == n, l)
            check("10_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_ways():   # Other, No fish, Add details and Edit
            ctx, pg = await page(log=[entry("old")]); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(200)
            await pg.evaluate("document.querySelector('#lfSpecies [data-other]').click()"); await calm(pg); check("11_other_opens_the_details", await see(pg, '#lfOther') and await see(pg, '#lfSave') and await see(pg, '#lfStep')); await pg.fill('#lfOther', 'opaleye'); await pg.tap('#lfSave'); await until(pg, "document.querySelector('#logForm').hidden")
            e = next((x for i, x in (await logs(pg)).items() if i != "old"), None); check("11_and_saves_the_typed_fish", bool(e) and e["species"] == 'Opaleye' and near(e, SEA), e)
            await new(pg); await pg.evaluate("document.querySelector('#lfSpecies [data-obs]').click()"); await pg.wait_for_timeout(300); check("11_no_fish_opens_the_details", await T(pg, '#lfTitle') == 'Log conditions' and await see(pg, '#lfSave') and await see(pg, '#lfSeenCur') and not await see(pg, '#lfStep')); await pg.evaluate("document.querySelector('#lfClose').click()"); await pg.wait_for_timeout(700)
            if await see(pg, '#logForm'): await pg.tap('#lfClose')
            await new(pg); await pg.tap('#lfMore'); await pg.wait_for_timeout(1500); check("11_add_details_first_is_the_full_form", all([await see(pg, s) for s in ('#lfSave', '#lfStep', '#lfKept', '#lfBait', '#lfTime', '#lfNotes', '#lfCond')]) and not await see(pg, '#lfMore') and 'Tap the fish. That saves it.' not in await T(pg, '#logForm'))
            await pg.tap(fish("Halibut")); await pg.wait_for_timeout(200); check("11_there_a_fish_is_only_picked", await see(pg, '#logForm') and len(await logs(pg)) == 2); await pg.tap('#lfClose')
            await pg.evaluate("sfcT.v036.edit('old')"); await pg.wait_for_timeout(300); check("11_editing_is_as_before", await see(pg, '#lfSave') and await see(pg, '#lfStep') and not await see(pg, '#lfMore') and await pg.evaluate("[...document.querySelectorAll('#lfSpecies .on')].some(b => b.dataset.s === 'Yellowtail')"))
            await pg.tap('#lfNew'); await calm(pg); check("11_log_a_new_catch_from_there_is_the_fast_form", await see(pg, '#lfMore') and not await see(pg, '#lfSave')); check("11_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_looks():   # the card on every look and small screens: on the screen, nothing cut
            for look in ('day', 'night', 'sun', 'nv'):
                for vp in ((390, 844), (320, 568), (568, 320)):
                    ctx, pg = await page(vp=vp, look=look, last={"species": "Black sea bass", "kept": "released", "bait": "Live squid on a long dropper", "method": "Drift", "unit": "lb"}); await new(pg); await pg.evaluate("__geo.go(33.29, -118.27, 400)"); await tapped(pg, "Black sea bass"); await filled(pg)
                    r = await pg.evaluate("""(() => { const c = document.querySelector('#savedCard'), r = c.getBoundingClientRect(), bs = [...c.querySelectorAll('button')].map(b => { const q = b.getBoundingClientRect(); return { t: b.innerText.trim(), h: q.height, inn: q.top >= r.top - 1 && q.bottom <= r.bottom + 1 && q.right <= r.right + 1, over: b.scrollWidth > b.clientWidth + 1, bg: getComputedStyle(b).backgroundColor }; });
                      return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, W: innerWidth, H: innerHeight, scroll: c.scrollHeight > c.clientHeight + 1, bs, px: Math.min(...[...c.querySelectorAll('p')].filter(p => p.checkVisibility()).map(p => parseFloat(getComputedStyle(p).fontSize))) }; })()""")
                    check(f"12_the_card_fits_{look}_{vp[0]}", r["top"] >= 0 and r["bottom"] <= r["H"] and r["left"] >= 0 and r["right"] <= r["W"] and (not r["scroll"] or vp[1] <= 320) and all(x["h"] >= 44 and not x["over"] for x in r["bs"]) and r["px"] >= 15, r)
                    main = {x["t"]: x["bg"] for x in r["bs"]}
                    if vp[0] == 390 and look != 'nv': check(f"12_one_more_stands_out_{look}", main.get('One more') != main.get('Details'), main)
                    await ctx.close()

        for f in (s_form, s_tap, s_undo, s_habit, s_back, s_more, s_double, s_gps, s_details, s_keep, s_fail, s_place, s_ways, s_review, s_review2, s_review3, s_spot_after, s_looks):
            if ONLY and f.__name__ not in ONLY: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:400])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
