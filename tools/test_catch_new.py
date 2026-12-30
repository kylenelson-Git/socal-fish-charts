"""A new fish never replaces a saved catch (requirement: the spec's "A new fish never replaces a saved catch"; Kyle, Dec 23, 2026: "Seems like it takes u back
to edit your original catch log when u want to log a new catch/fish"). Every catch and position here is invented.
    python3 tools/run_gate.py --only test_catch_new.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_catch_new.py)"""
import asyncio, datetime, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
SEA = (33.29, -118.27)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
def entry(i, species="Yellowtail", lat=SEA[0], lon=SEA[1], ago=1, **k):
    return {"id": i, "v": 1, "t": (FIX - datetime.timedelta(hours=ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "lat": lat, "lon": lon, "src": "gps", "species": species, "count": 2, "kept": "kept",
            "size": {"v": 18, "u": "lb"}, "bait": "Sardine", "method": "", "notes": "first of the day", "photo": None, "cond": {"live": True, "sst": {"f": 50.5, "day": "2026-12-09"}, "moon": {"name": "Full moon", "lit": 99}}, **k}
# GPS that answers when the test says so: __geo.go(lat, lon) for one position, __geo.boat(lat, lon) for the boat on the map
GEO = """(() => { const w = [], on = []; const at = (a, b) => ({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() });
  window.__geo = { go: (a, b) => { for (const f of w.splice(0)) f(at(a, b)); }, boat: (a, b) => { for (const f of on) f(at(a, b)); } };
  const g = { getCurrentPosition: ok => w.push(ok), watchPosition: ok => on.push(ok), clearWatch: () => {} }; Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g }); })();"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => r(q.result); q.onerror = () => r([]); }; })"
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
CENTER = "s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(log=None, vp=(390, 844), look='day', clock=True):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            state = json.dumps({"screen": look, "port": 0})
            await ctx.add_init_script(GEO + f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({state})); localStorage.setItem('sfc.ver', '\"0.36.46\"');"
                f" localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(FIX.timestamp() * 1000)}'); }} }} catch (e) {{}}")
            pg = await ctx.new_page(); patient.limit(pg, 4000); pg.errs = []
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            if clock: await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            if log:
                await pg.goto(BASE + "licenses.html", timeout=60000); await pg.evaluate(PUT, log)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(700)
            return ctx, pg
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def tap(pg, sel): await pg.evaluate("s => document.querySelector(s).click()", sel)
        async def logs(pg): return {e["id"]: e for e in await pg.evaluate(LOGS)}
        async def gone(pg):
            await pg.wait_for_selector('#logForm', state='hidden', timeout=12000); await pg.wait_for_timeout(300)
        async def boat(pg, la=SEA[0], lo=SEA[1]):   # the boat on the map, followed
            await pg.tap('#btnLocate'); await pg.wait_for_timeout(200); await pg.evaluate("a => { __geo.go(...a); __geo.boat(...a); }", [la, lo]); await pg.wait_for_selector('#map .boat', timeout=20000); await pg.wait_for_timeout(1200); at = None
            for _ in range(20):   # (the map has stopped moving under it)
                was, at = at, await pg.evaluate(CENTER, '#map .boat')
                if at == was: break
                await pg.wait_for_timeout(200)
        async def two(pg, x, y, gap):   # two taps `gap` ms apart by the finger, not by the page: one that stands still mustn't make the second tap late
            one = asyncio.ensure_future(pg.touchscreen.tap(x, y)); await asyncio.sleep(gap / 1000); await pg.touchscreen.tap(x, y); await one
        async def edit(pg, i):
            await pg.evaluate("i => sfcT.v036.edit(i)", i); await pg.wait_for_selector('#logForm:not([hidden])')
        async def fish(pg, s): await pg.evaluate("s => document.querySelector(`#lfSpecies [data-s='${s}']`).click()", s)
        async def whole(pg):   # (since Dec 23 a new catch opens on the fish, where a tap saves; these checks are about the whole form, behind Add details first: tools/test_fast_catch.py has the fast one)
            if await pg.evaluate("document.querySelector('#logForm').classList.contains('fast')"): await pg.wait_for_timeout(1200); await tap(pg, '#lfMore'); await pg.wait_for_timeout(1200)
        async def new(pg, a=SEA, fast=False):
            await pg.tap('#btnCatch'); await pg.wait_for_timeout(200); await pg.evaluate("a => __geo.go(...a)", list(a)); await pg.wait_for_timeout(250)
            if not fast: await whole(pg)

        async def s_boat():   # 1: the boat sits on a catch
            ctx, pg = await page(log=[entry("old")]); before = await logs(pg); await boat(pg)
            c = await pg.evaluate(CENTER, '#map .boat'); await pg.touchscreen.tap(*c); await pg.wait_for_timeout(900)
            check("1_a_tap_on_the_boat_opens_the_spot_not_the_old_catch", await pg.evaluate("document.body.dataset.sec") == 'map' and await pg.evaluate("!document.querySelector('#readout').hidden"), await pg.evaluate("document.body.dataset.sec"))
            # since 0.36.67 that tap copies the boat's position, and What's here on its card opens the spot
            check("1_it_shows_the_boats_position", await pg.evaluate("!!document.querySelector('#readout.me #meHere')") and '33° 17.400′ N' in await T(pg, '#readout'), await T(pg, '#readout'))
            await pg.tap('#meHere'); await pg.wait_for_timeout(700)
            check("1_whats_here_opens_the_spot_not_the_old_catch", await pg.evaluate("document.body.dataset.sec") == 'map' and await pg.evaluate("!!document.querySelector('#readout:not([hidden]) #logIt')"), [await pg.evaluate("document.body.dataset.sec"), await T(pg, '#readout')])
            await pg.evaluate("document.querySelector('#readout').hidden = true"); await pg.touchscreen.tap(c[0] + 17, c[1]); await pg.wait_for_timeout(900)   # the edge of the boat, past its drawing
            check("1_nor_does_the_edge_of_the_boat_open_the_old_catch", await pg.evaluate("document.body.dataset.sec") == 'map' and await pg.evaluate("!document.querySelector('#readout').hidden"), await pg.evaluate("document.body.dataset.sec"))
            if await pg.evaluate("!!document.querySelector('#readout.me #meHere')"): await pg.tap('#meHere'); await pg.wait_for_timeout(700)
            if await pg.evaluate("!!document.querySelector('#readout:not([hidden]) #logIt')"):
                await pg.evaluate("document.querySelector('#logIt').click()"); await pg.wait_for_timeout(300)
                check("1_log_catch_there_is_a_new_catch", await T(pg, '#lfTitle') == 'Log a catch' and '33° 17.400′ N' in await T(pg, '#lfPos'), [await T(pg, '#lfTitle'), await T(pg, '#lfPos')])
                await whole(pg); await fish(pg, 'Dorado'); await pg.tap('#lfSave'); await gone(pg); got = await logs(pg)
                check("1_both_catches_are_there_and_the_first_is_untouched", len(got) == 2 and got["old"] == before["old"] and any(e["species"] == 'Dorado' for e in got.values()), got)
            check("1_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_beside():   # 1: a catch beside the boat, or with no boat on the map, still opens
            ctx, pg = await page(log=[entry("old")])
            await pg.evaluate("void sfcT.mapNow.setView([33.29, -118.27], 13, { animate: false })"); await pg.wait_for_timeout(400)
            await pg.touchscreen.tap(*await pg.evaluate(CENTER, '#map .ck')); await pg.wait_for_timeout(900)
            check("1_a_catch_with_no_boat_on_it_opens", 'YELLOWTAIL' in (await T(pg, '#hlogDetail')).upper(), await T(pg, '#hlogDetail')); await ctx.close()
            ctx, pg = await page(log=[entry("old")]); await boat(pg)
            await pg.evaluate("__geo.boat(33.29, -118.262)"); await pg.wait_for_timeout(500); await pg.evaluate("void sfcT.mapNow.setView([33.29, -118.27], 14, { animate: false })"); await pg.wait_for_timeout(400)
            a, z = await pg.evaluate(CENTER, '#map .ck'), await pg.evaluate(CENTER, '#map .boat'); await pg.touchscreen.tap(*a); await pg.wait_for_timeout(900)
            check("1_a_catch_beside_the_boat_opens", abs(a[0] - z[0]) > 30 and 'YELLOWTAIL' in (await T(pg, '#hlogDetail')).upper(), [a, z]); await ctx.close()

        async def s_close():   # 2: close in time, in place, both, and far apart
            ctx, pg = await page(); plan = [('Bluefin tuna', SEA, 0), ('Bluefin tuna', SEA, 0), ('Yellowtail', SEA, 0), ('Yellowtail', (33.2904, -118.2703), 1), ('Halibut', (33.4, -118.4), 1), ('Halibut', SEA, 45)]; seen = {}
            for k, (s, at, m) in enumerate(plan):
                # 10 seconds between catches: with the clock set back to the same moment each time, two were now and then saved in the same thousandth of
                # a second and got the same id, so one took the other's place (GitHub, Dec 24)
                await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=m, seconds=10 * k)); quick = k == 1; await new(pg, at, quick)
                if await T(pg, '#lfTitle') != 'Log a catch': check(f"2_catch_{k + 1}_starts_new", False, await T(pg, '#lfTitle'))
                if not quick: await fish(pg, s)
                await pg.wait_for_timeout(700); await pg.tap('#lfQuick' if quick else '#lfSave'); await gone(pg); got = await logs(pg)
                if quick: await pg.wait_for_timeout(700); await pg.tap('#svClose')   # (its card is over the map's buttons until it's closed)
                if len(got) != k + 1 or any(got.get(i) != e for i, e in seen.items()): check(f"2_catch_{k + 1}_changes_no_other", False, got)
                seen = got
            check("2_six_catches_close_together_are_six_catches", len(seen) == 6 and sorted(e["species"] for e in seen.values()) == sorted(s for s, _, _ in plan), seen)
            check("2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_edit():   # 3, 4: the form says what it changes; a different fish asks
            ctx, pg = await page(log=[entry("old"), entry("other", "Halibut", 33.4, -118.4, ago=5)]); before = await logs(pg)
            await edit(pg, "old"); t = await T(pg, '#lfOld')
            check("3_the_form_names_the_saved_catch", await T(pg, '#lfTitle') == 'Edit catch' and 'yellowtail' in t and '11:15 AM' in t, t)
            check("3_its_button_says_it_changes_that_catch", await T(pg, '#lfSave') == 'Save changes', await T(pg, '#lfSave'))
            h = await pg.evaluate("document.querySelector('#lfNew').getBoundingClientRect().height"); check("3_the_way_to_a_new_catch_is_big_enough_to_tap", h >= 44, h)
            await fish(pg, 'White seabass'); await pg.tap('#lfSave'); await pg.wait_for_timeout(900); ask = await T(pg, '#lfAsk')
            check("4_a_different_fish_asks_before_it_replaces", await logs(pg) == before and 'yellowtail' in ask and 'white seabass' in ask and not await pg.evaluate("document.querySelector('#logForm').hidden"), [ask, await logs(pg)])
            check("4_save_is_not_beside_the_question", await T(pg, '#lfSave') == '' and await T(pg, '#lfDelete') == '')
            await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=9)); await pg.wait_for_timeout(700); await pg.tap('#lfAskNew'); await pg.wait_for_timeout(200); await pg.evaluate("__geo.go(33.3, -118.28)"); await pg.wait_for_timeout(300)
            check("4_the_new_one_opens_as_a_new_catch_with_that_fish", await T(pg, '#lfTitle') == 'Log a catch' and await T(pg, '#lfAsk') == '' and await T(pg, '#lfOld') == '' and await pg.evaluate("document.querySelector('#lfSpecies .on').dataset.s") == 'White seabass', await T(pg, '#lfTitle'))
            await pg.wait_for_timeout(400); await pg.tap('#lfSave'); await gone(pg); got = await logs(pg); n = next((e for i, e in got.items() if i not in before), {})
            check("4_logged_now_and_here_with_the_old_one_untouched", len(got) == 3 and all(got[i] == before[i] for i in before) and n.get("species") == 'White seabass' and n.get("t", '')[11:16] == '20:24' and n.get("lat") == 33.3 and n.get("notes") == '' and n.get("size") is None, got)
            check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_fix():   # 4, 5: a real correction still goes through, and an ordinary edit isn't asked about
            ctx, pg = await page(log=[entry("old")]); before = (await logs(pg))["old"]
            await edit(pg, "old"); await pg.fill('#lfNotes', 'on the slide'); await pg.tap('#lfSave'); await gone(pg); got = await logs(pg)
            check("5_an_ordinary_edit_saves_at_once", len(got) == 1 and got["old"]["notes"] == 'on the slide' and got["old"]["species"] == 'Yellowtail', got)
            t = await T(pg, '#toast'); check("5_it_says_changed_not_logged", 'Changed' in t and 'Logged' not in t, t)
            await edit(pg, "old"); await fish(pg, 'White seabass'); await pg.tap('#lfSave'); await pg.wait_for_timeout(750)   # (a tap right after the question opens is the end of a double tap)
            await fish(pg, 'Bonito'); check("4_another_change_takes_the_question_away", await T(pg, '#lfAsk') == '' and await T(pg, '#lfSave') == 'Save changes', await T(pg, '#lfAsk'))
            await pg.tap('#lfSave'); await pg.wait_for_timeout(300); check("4_and_it_asks_again", 'bonito' in await T(pg, '#lfAsk'), await T(pg, '#lfAsk'))
            await pg.wait_for_timeout(700); await pg.tap('#lfAskOld'); await gone(pg); got = await logs(pg)
            check("4_changing_the_old_one_keeps_its_time_and_place", len(got) == 1 and got["old"]["species"] == 'Bonito' and got["old"]["t"] == before["t"] and got["old"]["lat"] == before["lat"] and got["old"]["cond"] == before["cond"], got)
            await edit(pg, "old"); await pg.evaluate("document.querySelector('#lfSpecies [data-obs]').click()"); await pg.tap('#lfSave'); await pg.wait_for_timeout(300)
            check("4_fish_to_no_fish_asks_too", bool(await T(pg, '#lfAsk')) and (await logs(pg))["old"]["species"] == 'Bonito', await T(pg, '#lfAsk'))
            check("4_5_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_carry():   # 6: what was already typed for the new fish comes along; what belongs to the old one doesn't
            ctx, pg = await page(log=[entry("old")]); before = (await logs(pg))["old"]
            await edit(pg, "old"); await pg.fill('#lfSize', '31'); await pg.fill('#lfNotes', 'second one, bigger'); await pg.tap('#lfStep [data-d="-1"]'); await pg.tap('#lfNew'); await pg.wait_for_timeout(200); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(300)
            check("6_what_was_typed_comes_along", await pg.input_value('#lfSize') == '31' and await pg.input_value('#lfNotes') == 'second one, bigger' and await T(pg, '#lfCount') == '1' and await T(pg, '#lfTitle') == 'Log a catch', await pg.input_value('#lfNotes'))
            check("6_no_one_tap_button_that_would_drop_it", await T(pg, '#lfQuick') == '', await T(pg, '#lfQuick'))
            await pg.wait_for_timeout(400); await pg.tap('#lfSave'); await gone(pg); got = await logs(pg); n = next((e for i, e in got.items() if i != "old"), {})
            check("6_saved_as_a_second_catch", len(got) == 2 and got["old"] == before and (n.get("size") or {}).get("v") == 31 and n.get("species") == 'Yellowtail' and n.get("photo") is None, got)
            check("6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_double():   # 4: a double tap on Save is no answer; on either phone size
            async def one(vp, gap):
                ctx, pg = await page(log=[entry("old")], vp=vp); before = await logs(pg); await edit(pg, "old"); await fish(pg, 'White seabass'); await pg.wait_for_timeout(200)
                c = await pg.evaluate(CENTER, '#lfSave'); await two(pg, *c, gap); await pg.wait_for_timeout(1200)
                check(f"4_a_double_tap_{gap}_{vp[0]}_replaces_nothing", await logs(pg) == before and bool(await T(pg, '#lfAsk')), [await logs(pg), await T(pg, '#lfAsk')]); await ctx.close()
            for vp, gap in (((390, 844), 60), ((390, 844), 250), ((320, 568), 120)): await one(vp, gap)

        async def s_late():   # 4: the fish changed while Save waits for GPS, and an answer that was about another fish
            ctx, pg = await page(log=[entry("old")]); before = await logs(pg); await edit(pg, "old"); await pg.tap('#lfMove'); await pg.tap('#lfWays [data-way=gps]'); await pg.tap('#lfSave'); await pg.wait_for_timeout(200)
            await fish(pg, 'White seabass'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(1500)
            check("4_a_fish_changed_while_save_waits_asks", await logs(pg) == before and 'white seabass' in await T(pg, '#lfAsk'), [await logs(pg), await T(pg, '#lfAsk')])
            if await pg.evaluate("document.querySelector('#lfWays').hidden"): await tap(pg, '#lfMove')
            await tap(pg, '#lfWays [data-way=gps]'); await pg.tap('#lfSave'); await pg.wait_for_timeout(750); await pg.tap('#lfAskOld'); await pg.wait_for_timeout(750)
            await tap(pg, '#lfSpecies [data-obs]'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(1500)
            check("4_yes_to_one_fish_is_not_yes_to_another", await logs(pg) == before and 'conditions report' in (await T(pg, '#lfAsk')).split(' with ')[-1], [await logs(pg), await T(pg, '#lfAsk')])
            check("4_late_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_typing():   # 4: an iPhone keeps the text box in use while Save is tapped (a scripted click does the same)
            ctx, pg = await page(log=[entry("old")]); await edit(pg, "old"); await tap(pg, '#lfSpecies [data-other]'); await pg.tap('#lfOther'); await pg.keyboard.type('Opaleye')
            await tap(pg, '#lfSave'); await pg.wait_for_timeout(300); check("4_the_question_stays_when_a_box_was_in_use", 'opaleye' in await T(pg, '#lfAsk'), await T(pg, '#lfAsk')); await ctx.close()

        async def s_from():   # 6: what a new catch started from the Edit form takes, and what it doesn't
            now = {"cond": {}, "size": None, "notes": '', "bait": ''}; bare = entry("bare", ago=4); del bare["species"], bare["size"]
            ctx, pg = await page(log=[entry("obs", "Conditions only", obs=True, count=0, kept=None, **now), entry("bsb", "Black sea bass", kept="released", ago=2, **now), entry("rel", "Yellowtail", kept="released", ago=3, **now), bare])
            before = await logs(pg)
            async def started(i, *acts, ask=False):
                await edit(pg, i)
                for a in acts: await a()
                if ask: await pg.tap('#lfSave'); await pg.wait_for_timeout(750); await pg.tap('#lfAskNew')
                else: await pg.tap('#lfNew')
                await pg.wait_for_timeout(500); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(300)
                return await pg.evaluate("(() => { const on = s => (document.querySelector(s + ' .on') || { dataset: {} }).dataset; return { fast: document.querySelector('#logForm').classList.contains('fast') && !document.querySelector('#lfSpecies .obs.on'), title: document.querySelector('#lfTitle').textContent, fish: on('#lfSpecies').s || '', kept: on('#lfKept').k, n: document.querySelector('#lfCount').textContent, unit: on('#lfUnit').u, at: document.activeElement.id }; })()")
            r = await started("obs"); check("6_a_new_catch_from_a_conditions_report_is_a_catch", r["title"] == 'Log a catch' and r["fast"] and r["n"] == '1', r); check("6_the_keyboard_isnt_lost", r["at"] == 'lfTitle', r)
            r = await started("bsb", lambda: pg.fill('#lfNotes', 'another')); check("6_a_protected_fish_starts_released", r["fish"] == 'Black sea bass' and r["kept"] == 'released', r)
            r = await started("rel", lambda: fish(pg, 'Halibut'), ask=True); check("6_the_old_ones_released_doesnt_come_along", r["fish"] == 'Halibut' and r["kept"] == 'kept', r)
            counts = []
            async def up():
                counts.append(await T(pg, '#lfCount'))
                await tap(pg, '#lfStep [data-d="1"]')
            r = await started("obs", lambda: fish(pg, 'Yellowtail'), up, up, up, ask=True)
            check("6_a_count_that_was_set_comes_along", r["fish"] == 'Yellowtail' and counts == ['1', '2', '3'] and r["n"] == '4', [counts, r])
            r = await started("rel", lambda: tap(pg, '#lfUnit [data-u=in]')); check("6_the_unit_that_was_set_comes_along", r["unit"] == 'in', r)
            await started("rel", lambda: tap(pg, '#lfSpecies [data-other]')); await pg.tap('#lfSave'); await pg.wait_for_timeout(400); check("6_other_left_empty_is_never_saved_as_some_fish", await logs(pg) == before, await logs(pg))
            await edit(pg, "bare"); check("6_a_catch_with_no_fish_name_still_opens", await T(pg, '#lfTitle') == 'Edit catch' and 'your fish from' in await T(pg, '#lfOld'), await T(pg, '#lfOld'))
            check("6_nothing_saved_changed", await logs(pg) == before); check("6_from_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_photo():   # 6: a photo still being made smaller comes along too, and never lands on the old catch
            ctx, pg = await page(log=[entry("old")]); before = (await logs(pg))["old"]
            await pg.evaluate("(() => { const b0 = HTMLCanvasElement.prototype.toBlob; HTMLCanvasElement.prototype.toBlob = function (f, ...a) { b0.call(this, b => setTimeout(() => f(b), 900), ...a); }; })()")
            await edit(pg, "old"); await pg.set_input_files('#lfPhoto', files=[{"name": "a.png", "mimeType": "image/png", "buffer": await pg.screenshot()}]); await pg.wait_for_timeout(150); await tap(pg, '#lfNew'); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(2000)
            check("6_the_photo_comes_along", await pg.evaluate("!document.querySelector('#lfThumb').hidden") and 'read that photo' not in await T(pg, '#toast') and 'Catch not saved.' not in await T(pg, '#toast'), await T(pg, '#toast'))
            await pg.tap('#lfSave'); await gone(pg); got = await logs(pg); n = next((e for i, e in got.items() if i != "old"), {}); check("6_it_is_saved_with_the_new_catch_only", bool(n.get("photo")) and got["old"] == before, got); await ctx.close()

        async def pick(pg, bad=False): await pg.set_input_files('#lfPhoto', files=[{"name": "a.png", "mimeType": "image/png", "buffer": b"not a picture" if bad else await pg.screenshot()}])
        SLOW = "(() => { const b0 = HTMLCanvasElement.prototype.toBlob; HTMLCanvasElement.prototype.toBlob = function (f, ...a) { b0.call(this, b => setTimeout(() => f(b), 900), ...a); }; })()"

        async def s_photo2():   # a photo is never dropped without a word: Save waits for it, and an old one goes only once the new one is saved
            ctx, pg = await page(log=[entry("old")]); await pg.evaluate(SLOW)
            await edit(pg, "old"); await pick(pg); await tap(pg, '#lfSave'); await gone(pg); one = (await logs(pg))["old"]
            check("8_an_edit_saved_at_once_keeps_its_photo", bool(one["photo"]), one)
            await new(pg); await pick(pg); await tap(pg, '#lfSave'); await gone(pg); got = await logs(pg); check("8_so_does_a_new_catch", all(e["photo"] for e in got.values()) and len(got) == 2, got)
            await edit(pg, "old"); await pg.evaluate("(() => { const p0 = IDBObjectStore.prototype.put; window.__heal = () => { IDBObjectStore.prototype.put = p0; }; IDBObjectStore.prototype.put = function (...a) { if (this.name === 'log') throw new Error('full'); return p0.apply(this, a); }; })()")
            await pick(pg); await tap(pg, '#lfSave'); await pg.wait_for_timeout(1800); await pg.evaluate("__heal()")
            kept = await pg.evaluate("id => new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('photos').objectStore('photos').get(id); q.onsuccess = () => r(!!q.result); }; })", one["photo"] or 'none')
            check("8_a_save_that_fails_keeps_the_old_photo", kept and (await logs(pg))["old"] == one, [kept, (await logs(pg))["old"]]); await tap(pg, '#lfClose')
            await new(pg)   # (the photo's error is held back, so Save is always waiting for it, on a slow computer too)
            await pg.evaluate("(() => { const d = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'onerror'); Object.defineProperty(HTMLImageElement.prototype, 'onerror', { configurable: true, get() { return d.get.call(this); }, set(f) { d.set.call(this, e => setTimeout(() => f.call(this, e), 2000)); } }); })()")
            await pick(pg, bad=True); await tap(pg, '#lfSave'); waiting = await pg.evaluate("document.querySelector('#lfSave').disabled")
            said = False
            for _ in range(100):   # (asked again and again: the app's own rules stop wait_for_function)
                said = 'Catch not saved. Choose another photo and tap Save again.' in await T(pg, '#toast')
                if said: break
                await pg.wait_for_timeout(100)
            await pg.wait_for_timeout(700)
            check("8_an_unreadable_photo_stops_the_save_and_says_so", waiting and said and len(await logs(pg)) == 2 and await pg.evaluate("!document.querySelector('#lfSave').disabled"), [waiting, said, len(await logs(pg)), await T(pg, '#toast')]); await ctx.close()

        async def s_taps():   # a double tap on the way to a new catch, or on the answer, does nothing more
            ctx, pg = await page(log=[entry("old", kept="released"), entry("typed", "Opaleye", ago=60)]); before = await logs(pg); await pg.evaluate("localStorage.setItem('sfc.logLast', JSON.stringify({ species: 'Calico bass', kept: 'kept' }))")
            async def twice(sel, at=.5, gap=90):
                r = await pg.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }", sel); c = (r[0] + r[2] * at, r[1] + r[3] / 2)
                await two(pg, *c, gap); await pg.wait_for_timeout(300); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(900)
            await edit(pg, "old"); await twice('#lfNew'); check("9_a_double_tap_on_log_a_new_catch_logs_nothing", await logs(pg) == before and await T(pg, '#lfTitle') == 'Log a catch', len(await logs(pg)))
            await tap(pg, '#lfClose'); await edit(pg, "old"); await fish(pg, 'Dorado'); await pg.tap('#lfSave'); await pg.wait_for_timeout(750); await twice('#lfAskNew', .8)
            check("9_nor_does_one_on_log_it_as_a_new_catch", await logs(pg) == before and await T(pg, '#lfTitle') == 'Log a catch', len(await logs(pg))); await tap(pg, '#lfClose')
            await edit(pg, "old"); await fish(pg, 'Dorado'); await pg.tap('#lfMove'); await tap(pg, '#lfWays [data-way=gps]'); await pg.tap('#lfSave'); await pg.wait_for_timeout(750); y = (await pg.evaluate(CENTER, '#lfAskOld'))[1]
            await pg.evaluate("y => { const b = document.querySelector('#logForm .lf-body'), r = document.querySelector('#lfKept [data-k=both]').getBoundingClientRect(); b.scrollTop += r.top + r.height / 2 - y; }", y); x = (await pg.evaluate(CENTER, '#lfKept [data-k=both]'))[0]
            await two(pg, x, y, 90); await pg.wait_for_timeout(200); await pg.evaluate("__geo.go(33.29, -118.27)"); await gone(pg); e = (await logs(pg))["old"]
            check("9_nor_does_one_on_change_the_old_one", e["species"] == 'Dorado' and e["kept"] == 'released', e)
            for k in range(6): await new(pg); await fish(pg, ['Halibut', 'Bonito', 'Barracuda', 'Lingcod', 'Squid', 'Wahoo'][k]); await pg.tap('#lfSave'); await gone(pg)   # (Opaleye is no longer one of the recent fish)
            await edit(pg, "typed"); await pg.fill('#lfNotes', 'one more'); await pg.tap('#lfNew'); await pg.wait_for_timeout(200)
            check("6_a_typed_fish_shows_on_the_new_form", await pg.evaluate("[...document.querySelectorAll('#lfSpecies .on')].some(b => b.dataset.s === 'Opaleye') || (!document.querySelector('#lfOther').hidden && document.querySelector('#lfOther').value === 'Opaleye')")); check("9_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_slow():   # the same double taps on a phone that freezes for a moment after the first one: the second waits, then lands on the new form
            async def one(sel, name, at, busy, then, late=False):
                ctx, pg = await page(log=[entry("old", kept="released")], clock=not then)   # (a set clock also hides when the finger touched: the form has to manage without it if the freeze comes first)
                before = await logs(pg); await pg.evaluate("localStorage.setItem('sfc.logLast', JSON.stringify({ species: 'Calico bass', kept: 'kept' }))"); await edit(pg, "old")
                if sel == '#lfAskNew': await fish(pg, 'Dorado'); await pg.tap('#lfSave'); await pg.wait_for_timeout(900)
                if late: await pg.evaluate("(() => { const d = Object.getOwnPropertyDescriptor(Event.prototype, 'timeStamp'); Object.defineProperty(Event.prototype, 'timeStamp', { configurable: true, get() { return this.type === 'click' ? performance.now() : d.get.call(this); } }); })()")   # as an iPhone may do it: the click carries the time the page got to it
                await pg.evaluate("""([busy, then]) => { window.__taps = []; const freeze = () => { const t = performance.now(); while (performance.now() - t < busy); };
                  document.addEventListener('click', e => { if (__taps.push(e.target.id) === 1) { if (then) requestAnimationFrame(() => setTimeout(freeze, 30)); else setTimeout(freeze, 0); } }, true); }""", [busy, then])
                c = await pg.evaluate("([s, at]) => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.x + r.width * at, y: r.y + r.height / 2 }; }", [sel, at]); cdp = await ctx.new_cdp_session(pg)
                def send(kind, pts): return asyncio.ensure_future(cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': pts}))   # (the browser notes the time of the touch itself: the gate's set clock would give a wrong one)
                jobs = [send('touchStart', [c]), send('touchEnd', [])]; await asyncio.sleep(.09); jobs += [send('touchStart', [c]), send('touchEnd', [])]   # (not waiting for the page, as a finger doesn't)
                await asyncio.gather(*jobs); await pg.wait_for_timeout(300); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(900); got = await logs(pg)
                check(f"10_a_frozen_moment_{'after' if then else 'before'}_the_form_shows_{name}{'_late_clicks' if late else ''}_logs_nothing", got == before and await T(pg, '#lfTitle') == 'Log a catch' and len(await pg.evaluate("__taps")) == 2, [len(got), await pg.evaluate("__taps")])
                await pg.wait_for_timeout(700); await whole(pg); await pg.tap('#lfSave'); await gone(pg); check(f"10_and_save_still_works_{name}_{then}_{late}", len(await logs(pg)) == 2 and not pg.errs, pg.errs); await ctx.close()
            for sel, name, at in (('#lfNew', 'log_a_new_catch', .5), ('#lfAskNew', 'log_it_as_a_new_catch', .8)):
                for then, late in ((False, False), (True, False), (True, True)): await run(lambda: one(sel, name, at, 900, then, late), f"s_slow_{name}_{then}_{late}")   # (each one on its own: a fault in one doesn't hide the others)

        async def s_fit():   # 7: the smallest phone, every look: the question and its buttons are in sight, nothing sideways
            async def one(look):
                ctx, pg = await page(log=[entry("old", "Vermilion rockfish")], vp=(320, 568), look=look); await edit(pg, "old"); await fish(pg, 'White seabass'); await pg.tap('#lfSave'); await pg.wait_for_timeout(300)
                r = await pg.evaluate("[...document.querySelectorAll('#lfAsk, #lfAskNew, #lfAskOld')].map(e => { const r = e.getBoundingClientRect(); return [r.left, r.right, r.top, r.bottom, e.scrollWidth - e.clientWidth]; })")
                check(f"7_{look}_fits_the_smallest_phone", len(r) == 3 and all(x[0] >= 0 and x[1] <= 320 and x[2] >= 0 and x[3] <= 568 and x[4] <= 1 for x in r) and all(x[3] - x[2] >= 44 for x in r[1:]), r); await ctx.close()
            for look in ('day', 'sun', 'night'): await one(look)

        async def run(f, name=None):
            try: await f()
            except Exception as e: check(f"{name or f.__name__}_ran_to_its_end", False, str(e)[:400])
        await asyncio.gather(*(run(f) for f in (s_boat, s_beside, s_close)))
        await asyncio.gather(*(run(f) for f in (s_edit, s_fix, s_carry, s_fit)))
        await asyncio.gather(*(run(f) for f in (s_double, s_late, s_typing)))
        await asyncio.gather(*(run(f) for f in (s_from, s_photo, s_photo2, s_taps)))
        async def s_notime():   # a phone that gives no time for a tap: the form still answers
            ctx, pg = await page(log=[entry("old")]); await pg.evaluate("Object.defineProperty(Event.prototype, 'timeStamp', { configurable: true, get: () => 0 })"); await pg.wait_for_timeout(5000)
            await edit(pg, "old"); await pg.tap('#lfNew'); await pg.wait_for_timeout(200); await pg.evaluate("__geo.go(33.29, -118.27)"); await pg.wait_for_timeout(1200); await pg.tap('#lfSpecies .lfgrp:not([data-g=recent]) [data-s=Dorado]'); await gone(pg)   # (a real tap on the fast form, which saves it)
            check("10_a_tap_with_no_time_still_works", len(await logs(pg)) == 2 and not pg.errs, pg.errs); await ctx.close()

        async def s_nodraw():   # the screen never says it has drawn: the form answers again after 2 seconds
            ctx, pg = await page(log=[entry("old")]); await edit(pg, "old"); await pg.evaluate("window.requestAnimationFrame = () => 0"); await pg.tap('#lfNew'); await pg.wait_for_timeout(200); await pg.evaluate("__geo.go(33.29, -118.27)")
            await pg.wait_for_timeout(3000); await pg.evaluate("document.querySelector('#lfClose').click()"); await pg.wait_for_timeout(300); check("10_no_drawing_no_dead_form", await pg.evaluate("document.querySelector('#logForm').hidden"), None); await ctx.close()

        await asyncio.gather(run(s_slow), run(s_notime), run(s_nodraw))
        await b.close()
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)

asyncio.run(main())
