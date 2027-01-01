"""A catch is saved whatever the signal or the phone's database does (requirements D3, D5), and a date still to come is asked about (C9; Dec 23, 2026).
Every catch and position here is invented.
    python3 tools/run_gate.py --only test_catch_saved.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_catch_saved.py)"""
import asyncio, base64, datetime, json, sys, time
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
SEA = (33.29, -118.27)
PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
def entry(i, species="Yellowtail", lat=SEA[0], lon=SEA[1], ago=1, **k):
    return {"id": i, "v": 1, "t": (FIX - datetime.timedelta(hours=ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "lat": lat, "lon": lon, "src": "gps", "species": species, "count": 2, "kept": "kept",
            "size": {"v": 18, "u": "lb"}, "bait": "Sardine", "method": "", "notes": "first", "photo": None, "cond": {"live": True, "sst": {"f": 50.5, "day": "2026-12-09"}, "moon": {"name": "Full moon", "lit": 99}, "sun": {"phase": "day", "txt": "midday"}, "tide": {"station": "made up", "ft": 1, "rising": True, "since": "low", "sinceMin": 5, "next": {"type": "high", "t": 0, "ft": 2}, "swing": 3}}, **k}
GEO = """(() => { const w = []; const at = (a, b) => ({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() });
  window.__geo = { go: (a, b) => { for (const f of w.splice(0)) f(at(a, b)); } }; const g = { getCurrentPosition: ok => w.push(ok), watchPosition: () => 1, clearWatch: () => {} }; Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g });
  Object.defineProperty(navigator, 'onLine', { configurable: true, get: () => true }); })();"""
# (looking never makes a database: an emptied one stays the app's to start again)
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onupgradeneeded = () => o.transaction.abort(); o.onsuccess = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) { d.close(); r([]); return; } const q = d.transaction('log').objectStore('log').getAll(); q.onsuccess = () => { d.close(); r(q.result); }; q.onerror = () => { d.close(); r([]); }; }; o.onerror = () => r([]); })"
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
def tides():   # a made-up table: a high and a low every 6 hours over the four days asked for
    t0 = FIX.replace(hour=0, minute=0) - datetime.timedelta(days=1); return {"predictions": [{"t": (t0 + datetime.timedelta(hours=6 * i)).strftime("%Y-%m-%d %H:%M"), "v": "5.0" if i % 2 else "1.0", "type": "H" if i % 2 else "L"} for i in range(17)]}


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(log=None, hold=False, ls=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            first = {'sfc.test': '1', 'sfc.state': json.dumps({"screen": "day", "port": 0}), 'sfc.ver': '"0.36.46"', 'sfc.portSet': '1', 'sfc.tipsSeen': '1', 'sfc.lastBackup': str(int(FIX.timestamp() * 1000)), **(ls or {})}
            await ctx.add_init_script(GEO + f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(first)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(5000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300])); await pg.clock.set_system_time(FIX)
            pg.gate = asyncio.Event(); pg.asked = 0
            if not hold: pg.gate.set()
            async def tide(r):
                pg.asked += 1
                try: await asyncio.wait_for(pg.gate.wait(), 60); await r.fulfill(status=200, json=tides(), headers={"Access-Control-Allow-Origin": "*"})
                except Exception: pass
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); await pg.route("**/sw.js", lambda r: r.abort()); await pg.route(lambda u: 'product=predictions' in u, tide)
            if log: await pg.goto(BASE + "licenses.html", timeout=60000); await pg.evaluate(PUT, log)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
            return ctx, pg
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def delete_catch(pg):
            await tap(pg, '#lfDelete')
            ask = pg.locator('#deleteAsk[open]')
            await ask.get_by_role('button', name='Delete', exact=True).click()
        async def tap(pg, sel): await pg.evaluate("s => document.querySelector(s).click()", sel)
        async def logs(pg): return {e["id"]: e for e in await pg.evaluate(LOGS)}
        async def until(pg, f, ms=9000):
            end = time.monotonic() + ms / 1000
            while time.monotonic() < end:
                if await f(): return True
                await pg.wait_for_timeout(100)
            return False
        shut = lambda pg: until(pg, lambda: pg.evaluate("document.querySelector('#logForm').hidden"))
        async def new(pg, a=SEA, fish='Dorado', notes=''):
            await tap(pg, '#btnCatch'); await pg.wait_for_selector('#lfMore:visible'); await pg.wait_for_timeout(1200); await tap(pg, '#lfMore'); await pg.wait_for_selector('#lfSave:visible'); await pg.wait_for_timeout(1200)   # (0.36.78: the whole form is behind Add details first)
            await pg.evaluate("a => __geo.go(...a)", list(a)); await pg.wait_for_timeout(150); await pg.evaluate("s => document.querySelector(`#lfSpecies [data-s='${s}']`).click()", fish)
            if notes: await pg.fill('#lfNotes', notes)
        async def save(pg):   # taps Save; seconds until the catch is in the phone's database, or None
            n, t0 = len(await logs(pg)), time.monotonic(); await tap(pg, '#lfSave')
            ok = await until(pg, lambda: more(pg, n)); return time.monotonic() - t0 if ok else None
        async def more(pg, n): return len(await logs(pg)) > n
        async def edit(pg, i): await pg.evaluate("i => sfcT.v036.edit(i)", i); await pg.wait_for_selector('#logForm:not([hidden])')
        async def release(pg): pg.gate.set(); await pg.wait_for_timeout(1500)
        tide_of = lambda e: ((e or {}).get("cond") or {}).get("tide")

        # ---------- two catches in one millisecond (the phone's clock was set back) ----------
        ctx, pg = await page(); await pg.clock.set_fixed_time(FIX)
        for note in ('first', 'second'):
            await new(pg, notes=note)
            await pg.set_input_files('#lfPhoto', files=[{"name": "a.png", "mimeType": "image/png", "buffer": base64.b64decode(PNG)}]); await pg.wait_for_timeout(400); await tap(pg, '#lfSave'); await shut(pg); await pg.wait_for_timeout(300)
        got = list((await logs(pg)).values())
        check("same_moment_both_catches_are_kept", sorted(e["notes"] for e in got) == ['first', 'second'], [(e["id"], e["notes"]) for e in got]); check("same_moment_each_has_its_own_photo", len({e["photo"] for e in got if e["photo"]}) == 2, [e["photo"] for e in got]); check("same_moment_no_errors", not pg.errs, pg.errs); await ctx.close()

        # ---------- D3 ----------
        for how in ('cut', 'emptied'):
            ctx, pg = await page(log=[entry("one"), entry("two", "Halibut", 33.4, -118.4, ago=5)])
            async def drop():
                if how == 'cut': await pg.evaluate("sfcT.v036.cutLog && sfcT.v036.cutLog()")
                else: s = await ctx.new_cdp_session(pg); await s.send('Storage.clearDataForOrigin', {'origin': BASE.rstrip('/'), 'storageTypes': 'indexeddb'})
                await pg.wait_for_timeout(400)
            await drop(); await new(pg, notes='my best'); t = await save(pg); await shut(pg); got = await logs(pg)
            check(f"D3_{how}_a_catch_is_saved_after_the_database_was_dropped", t is not None and any(e["notes"] == 'my best' for e in got.values()), [await T(pg, '#toast'), list(got)])
            check(f"D3_{how}_the_catches_before_it_are_still_there", {"one", "two"} <= set(got) and got.get("one") == entry("one"), list(got)); check(f"D3_{how}_it_says_logged", 'Logged Dorado' in await T(pg, '#toast'), await T(pg, '#toast'))
            await pg.evaluate("document.querySelector('#lfClose').click()"); await drop(); await edit(pg, "one")
            await delete_catch(pg); await shut(pg)
            await pg.wait_for_selector('#toast:not([hidden]) .undo')
            got = await logs(pg); check(f"D3_{how}_and_one_can_be_deleted", "one" not in got and "two" in got and await T(pg, '#toast') == 'Deleted Yellowtail Undo' and await pg.locator('#toast .undo').count() == 1, [list(got), await T(pg, '#toast')])
            check(f"D3_{how}_no_errors", not pg.errs, pg.errs); await ctx.close()
        # emptied while open, then a backup restored: the log is still known, but its photos went with the database
        PIC = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        PICS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onupgradeneeded = () => o.transaction.abort(); o.onerror = () => r([]); o.onsuccess = () => { const q = o.result.transaction('photos').objectStore('photos').getAllKeys(); q.onsuccess = () => { o.result.close(); r(q.result); }; }; })"
        bk = json.dumps({"app": "socal-fish-charts", "v": 1, "marks": [], "routes": [], "tracks": [], "log": [entry("pic", photo="p1"), entry("other", ago=4, photo="p2"), entry("none", ago=6)], "photos": {"p1": PIC, "p2": PIC}})
        ctx, pg = await page(); back = lambda: pg.evaluate("t => sfcT.imp.restore(t)", bk); await back(); await pg.wait_for_timeout(300); was, had = await logs(pg), await pg.evaluate(PICS); await back(); await pg.wait_for_timeout(300)
        check("D3_restoring_twice_adds_no_photo_twice", len(had) == 2 and await pg.evaluate(PICS) == had and await logs(pg) == was, [had, await pg.evaluate(PICS)])
        s = await ctx.new_cdp_session(pg); await s.send('Storage.clearDataForOrigin', {'origin': BASE.rstrip('/'), 'storageTypes': 'indexeddb'}); await pg.wait_for_timeout(400); await new(pg); await save(pg); await shut(pg); mid, lost = await logs(pg), await pg.evaluate(PICS)
        await edit(pg, "pic"); await pg.fill('#lfNotes', 'edited since'); await tap(pg, '#lfSave'); await shut(pg); await back(); await pg.wait_for_timeout(400); got, pics = await logs(pg), await pg.evaluate(PICS)
        check("D3_a_restore_brings_back_photos_that_went_with_the_database", len(mid) == 4 and not lost and len(pics) == 2 and all(got[i]["photo"] in pics for i in ("pic", "other")), [len(mid), lost, pics, {k: e["photo"] for k, e in got.items()}])
        check("D3_and_changes_nothing_else", len(got) == 4 and got["pic"]["notes"] == 'edited since' and got["none"] == was["none"] and {**got["other"], "photo": 0} == {**was["other"], "photo": 0} and not pg.errs, [list(got), pg.errs]); await ctx.close()
        ctx, pg = await page(log=[entry("one")])
        await edit(pg, "one"); await pg.evaluate("(() => { const d0 = IDBObjectStore.prototype.delete; window.__heal = () => { IDBObjectStore.prototype.delete = d0; }; IDBObjectStore.prototype.delete = function () { throw new Error('no'); }; })()")
        await pg.evaluate("document.querySelector('#toast').textContent = ''"); await delete_catch(pg); await pg.wait_for_timeout(900)
        check("D3_a_delete_that_fails_says_so", 'Couldn’t delete that catch' in await T(pg, '#toast') and "one" in await logs(pg) and await pg.evaluate("!document.querySelector('#logForm').hidden"), await T(pg, '#toast'))
        check("D3_a_failed_delete_is_no_error", not pg.errs, pg.errs)
        await pg.evaluate("__heal()"); await pg.wait_for_timeout(3000); await delete_catch(pg); await shut(pg); check("D3_and_it_can_be_tried_again", not await logs(pg), await T(pg, '#toast')); await ctx.close()

        # ---------- D5 ----------
        ctx, pg = await page(hold=True); await new(pg, notes='slow'); await pg.wait_for_timeout(300); asked = pg.asked; t = await save(pg); await shut(pg); e = next(iter((await logs(pg)).values()), {}); say = await T(pg, '#toast')
        check("D5_saved_within_about_2_seconds", asked > 0 and t is not None and t < 2.6, [asked, t]); check("D5_with_what_the_phone_already_has", 'moon' in (e.get("cond") or {}) and 'sst' in (e.get("cond") or {}) and not tide_of(e), e.get("cond"))
        check("D5_it_says_logged_and_what_is_still_coming", 'Logged Dorado' in say and 'still reading the conditions' in say and 'Undo' in say, say)
        await release(pg); z = (await logs(pg)).get(e.get("id")) or {}; check("D5_the_tide_is_added_when_it_arrives", bool(tide_of(z)), z.get("cond"))
        check("D5_only_the_conditions_changed", {k: v for k, v in z.items() if k != 'cond'} == {k: v for k, v in e.items() if k != 'cond'} and {k: v for k, v in (z.get("cond") or {}).items() if k in (e.get("cond") or {}) } == e.get("cond"), [e, z])
        check("D5_no_errors", not pg.errs, pg.errs); await ctx.close()

        ctx, pg = await page(hold=True); await new(pg); t = await save(pg); await shut(pg); await pg.wait_for_timeout(7000); await release(pg); e = next(iter((await logs(pg)).values()), {})
        check("D5_a_reading_slower_than_the_form_waits_for_isnt_lost", bool(tide_of(e)), e.get("cond")); await ctx.close()
        ctx, pg = await page(hold=True); await new(pg); await pg.wait_for_timeout(5600); t = await save(pg); await shut(pg); await release(pg); e = next(iter((await logs(pg)).values()), {})
        check("D5_nor_one_the_form_had_given_up_on", t is not None and t < 2.6 and bool(tide_of(e)), [t, e.get("cond")]); await ctx.close()
        ctx, pg = await page(hold=True); await new(pg); await pg.wait_for_timeout(5600); await release(pg); await save(pg); await shut(pg); e = next(iter((await logs(pg)).values()), {})
        check("D5_nor_one_that_came_after_it_gave_up_but_before_save", bool(tide_of(e)) and 'sst' in (e.get("cond") or {}), e.get("cond")); await ctx.close()

        ctx, pg = await page(hold=True); await new(pg); await save(pg); await shut(pg); await tap(pg, '#toast .undo'); await pg.wait_for_timeout(800)
        gone0 = not await logs(pg); await release(pg); check("D5_undo_takes_it_away_and_the_late_readings_dont_bring_it_back", gone0 and not await logs(pg), await logs(pg)); await ctx.close()
        # the same for a fish saved by its tap (0.36.78), also when it's edited before its readings are in
        async def tapped(pg):
            await tap(pg, '#btnCatch'); await pg.wait_for_selector('#lfMore:visible'); await pg.wait_for_timeout(1200); await pg.evaluate("a => __geo.go(...a)", list(SEA)); await pg.wait_for_timeout(200)
            await tap(pg, "#lfSpecies [data-s='Dorado']"); await until(pg, lambda: more(pg, 0)); return next(iter((await logs(pg)).values()), {})
        ctx, pg = await page(hold=True); await tapped(pg); await pg.wait_for_timeout(7000); mid = next(iter((await logs(pg)).values()), {}); await release(pg); e = next(iter((await logs(pg)).values()), {})
        check("D5_a_tapped_fish_isnt_left_waiting", 'sst' in (mid.get("cond") or {}) and not (mid.get("cond") or {}).get("pend") and not tide_of(mid), mid.get("cond"))
        check("D5_and_its_late_tide_is_added_too", bool(tide_of(e)) and {k: v for k, v in e.items() if k != 'cond'} == {k: v for k, v in mid.items() if k != 'cond'}, e); await ctx.close()
        # its last reading lands just as the others are being written, on a phone slow to read its log back
        ctx, pg = await page(hold=True); await pg.expose_function('__rel', pg.gate.set); await pg.evaluate("""() => { const g = IDBObjectStore.prototype.getAll, p = IDBObjectStore.prototype.put; IDBObjectStore.prototype.getAll = function (...a) { const st = this, r = g.apply(st, a); if (st.name === 'log') { const end = performance.now() + 600, spin = () => { if (performance.now() < end) st.count().onsuccess = spin; }; spin(); } return r; }; IDBObjectStore.prototype.put = function (...a) { if (this.name === 'log' && !a[0].cond.pend) window.__rel(); return p.apply(this, a); }; }""")
        await tapped(pg); await pg.wait_for_timeout(11000); e = next(iter((await logs(pg)).values()), {}); check("D5_a_reading_that_lands_during_the_write_isnt_lost", bool(tide_of(e)) and 'sst' in (e.get("cond") or {}), e.get("cond")); await ctx.close()
        # closed right after the tap; a day later past records had filled its water and wind when it's finished, and then a late tide comes
        old = {"id": "c1", "v": 1, "t": "2026-12-10T12:15:00.000Z", "lat": 33.29, "lon": -118.27, "src": "gps", "species": "Yellowtail", "count": 1, "kept": "kept", "size": None, "bait": "", "method": "", "notes": "", "photo": None, "cond": {"live": True, "pend": True, "sst": {"f": 66, "day": "2026-12-08", "src": "mur"}, "wind": {"kn": 7, "dir": 270, "gust": None, "at": "x", "nm": 5}, "filled": {"sst": {"day": "2026-12-08"}, "wind": {"t": "2026-12-08T12:00Z"}}}}
        ctx, pg = await page(log=[old], hold=True)
        for _ in range(30):
            await pg.wait_for_timeout(1000); mid = (await logs(pg))["c1"]
            if "pend" not in mid["cond"]: break
        await release(pg); await pg.wait_for_timeout(800); c = (await logs(pg))["c1"]["cond"]; check("D5_a_late_tide_keeps_what_past_records_filled", "pend" not in mid["cond"] and bool(tide_of({"cond": c})) and (c.get("sst") or {}).get("f") == 66 and (c.get("wind") or {}).get("kn") == 7, [mid["cond"], c]); await ctx.close()
        ctx, pg = await page(hold=True); e0 = await tapped(pg); await pg.wait_for_timeout(1000); await tap(pg, '#svDetails'); await pg.wait_for_selector('#lfSave:visible'); await pg.wait_for_timeout(800); await pg.fill('#lfNotes', 'edited early'); await tap(pg, '#lfSave'); await shut(pg)
        await release(pg); await pg.wait_for_timeout(500); e = (await logs(pg)).get(e0.get("id")) or {}; c = e.get("cond") or {}
        check("D5_edited_before_its_readings_came_it_gets_them_and_keeps_the_edit", e.get("notes") == 'edited early' and bool(tide_of(e)) and 'sst' in c and not c.get("pend") and e.get("lat") == e0.get("lat"), e); check("D5_a_tap_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def meanwhile(change):   # a catch saved on a weak signal, edited before its readings arrive
            ctx, pg = await page(hold=True); await new(pg); await save(pg); await shut(pg); i, was = next(iter((await logs(pg)).items())); await edit(pg, i); await change(pg); await tap(pg, '#lfSave'); await shut(pg); mid = (await logs(pg)).get(i); return ctx, pg, i, was, mid
        ctx, pg, i, was, mid = await meanwhile(lambda pg: pg.fill('#lfNotes', 'edited since')); await release(pg); e = (await logs(pg)).get(i) or {}
        check("D5_an_edit_meanwhile_is_kept_and_the_readings_are_added", e.get("notes") == 'edited since' and bool(tide_of(e)) and e.get("t") == was["t"], e); await ctx.close()
        async def later(pg): await pg.evaluate("(() => { const t = document.querySelector('#lfTime'); t.value = '2026-12-09T08:00'; t.dispatchEvent(new Event('change', { bubbles: true })); })()")
        ctx, pg, i, was, mid = await meanwhile(later); await release(pg); e = (await logs(pg)).get(i) or {}; tide = tide_of(e) or {}
        check("D5_after_a_new_time_the_old_times_readings_arent_added", e.get("t") == '2026-12-09T16:00:00.000Z' and tide.get("sinceMin") != 15 and 'sst' not in e["cond"] and (e["cond"].get("was") or {}).get("t") == was["t"], e); await ctx.close()
        ctx, pg = await page(hold=True); await new(pg); await save(pg); await shut(pg); i = next(iter(await logs(pg))); await edit(pg, i); await pg.fill('#lfNotes', 'typed before'); pg.gate.set(); await pg.wait_for_timeout(1500); one = bool(tide_of((await logs(pg)).get(i))); await tap(pg, '#lfSave'); await shut(pg); await pg.wait_for_timeout(600); e = (await logs(pg)).get(i) or {}
        check("D5_an_edit_opened_before_they_arrived_doesnt_undo_them", one and e.get("notes") == 'typed before' and bool(tide_of(e)), [one, e]); await ctx.close()
        ctx, pg = await page(hold=True); await new(pg); await save(pg); await shut(pg); i, was = next(iter((await logs(pg)).items())); moved = {**was, "lat": 33.5, "lon": -118.5}; await pg.evaluate(PUT, [moved]); await release(pg)
        check("D5_moved_in_another_open_copy_nothing_is_written", (await logs(pg)).get(i) == moved, (await logs(pg)).get(i)); await ctx.close()

        ctx, pg = await page(log=[entry("old", ago=30)], hold=True); before = (await logs(pg))["old"]; await edit(pg, "old"); await tap(pg, '#lfMove'); await tap(pg, '#lfWays [data-way=type]'); await pg.fill('#lfLL', '33.60, -118.60'); await tap(pg, '#lfLLUse'); await pg.wait_for_timeout(200)
        t0 = time.monotonic(); await tap(pg, '#lfSave'); await shut(pg); t = time.monotonic() - t0; mid = (await logs(pg))["old"]; await release(pg); e = (await logs(pg))["old"]
        check("D5_a_catch_moved_on_a_weak_signal_saves_quickly", t < 3 and mid["lat"] == 33.6 and not tide_of(mid) and 'sst' not in mid["cond"], [t, mid]); check("D5_its_first_readings_are_set_aside_and_the_new_places_tide_is_added", bool(tide_of(e)) and tide_of(e) != tide_of(before) and (e["cond"].get("was") or {}).get("sst") == before["cond"]["sst"] and 'sst' not in e["cond"], e); await ctx.close()

        ctx, pg = await page(hold=True); await new(pg); await pg.set_input_files('#lfPhoto', files=[{"name": "a.png", "mimeType": "image/png", "buffer": await pg.screenshot()}]); t = await save(pg); await shut(pg); await release(pg); e = next(iter((await logs(pg)).values()), {})
        check("D5_its_photo_is_kept", bool(e.get("photo")) and bool(tide_of(e)), e); await ctx.close()
        ctx, pg = await page(); await new(pg); await pg.wait_for_timeout(900); t = await save(pg); await shut(pg); e = next(iter((await logs(pg)).values()), {}); say = await T(pg, '#toast')
        check("D5_with_signal_all_is_there_at_once_and_the_message_is_as_before", bool(tide_of(e)) and 'tide' in say and 'still reading' not in say, [say, e.get("cond")]); await ctx.close()

        # ---------- C9 ----------
        ctx, pg = await page(log=[entry("old")]); await pg.clock.set_system_time(datetime.datetime(2027, 1, 4, 20, 15, tzinfo=datetime.timezone.utc))
        async def when(v): await pg.evaluate("v => { const t = document.querySelector('#lfTime'); t.value = v; t.dispatchEvent(new Event('change', { bubbles: true })); }", v); await pg.wait_for_timeout(300)
        await new(pg); await when('2027-12-30T06:15'); await tap(pg, '#lfSave'); await pg.wait_for_timeout(900); ask = await T(pg, '#lfAsk')
        check("C9_a_date_still_to_come_asks_first", len(await logs(pg)) == 1 and 'hasn’t come yet' in ask and '2027' in ask and 'Dec 30' in ask and 'Change the date' in ask and 'Save it anyway' in ask and 'old one' not in ask, ask)
        await tap(pg, '#lfAskNew'); await pg.wait_for_timeout(800); check("C9_change_the_date_goes_back_to_the_date", await pg.evaluate("document.activeElement.id") == 'lfTime' and await T(pg, '#lfAsk') == '' and bool(await T(pg, '#lfSave')) and await T(pg, '#lfTitle') == 'Log a catch' and len(await logs(pg)) == 1, await T(pg, '#lfAsk'))
        await when('2026-12-30T06:15'); t = await save(pg); await shut(pg); check("C9_the_right_year_saves_without_a_question", t is not None and any(e["t"] == '2026-12-30T14:15:00.000Z' for e in (await logs(pg)).values()), await logs(pg))
        await new(pg); await when('2027-12-30T06:15'); await tap(pg, '#lfSave'); await pg.wait_for_timeout(900); n = len(await logs(pg)); await tap(pg, '#lfAskOld') if await T(pg, '#lfAsk') else None; await shut(pg); got = await logs(pg); i = next((k for k, e in got.items() if e["t"].startswith('2027-12-30')), None)
        check("C9_save_it_anyway_saves", n == 2 and len(got) == 3 and i, list(got.values()))
        if i:
            await edit(pg, i); await pg.fill('#lfNotes', 'kept'); await tap(pg, '#lfSave'); await shut(pg); check("C9_an_edit_that_leaves_the_date_isnt_asked_again", (await logs(pg))[i]["notes"] == 'kept', await T(pg, '#lfAsk'))
        await tap(pg, '#lfClose'); await new(pg); await when('2027-01-04T12:55'); t = await save(pg); check("C9_less_than_an_hour_ahead_isnt_asked", t is not None, await T(pg, '#lfAsk')); await shut(pg)
        await tap(pg, '#lfClose'); await edit(pg, "old"); await pg.evaluate("document.querySelector(\"#lfSpecies [data-s='Dorado']\").click()"); await tap(pg, '#lfSave'); await pg.wait_for_timeout(900); ask = await T(pg, '#lfAsk'); check("C9_the_other_question_still_reads_as_it_did", 'This would replace' in ask and 'Change the old one' in ask and 'Log it as a new catch' in ask, ask)
        await when('2027-12-30T06:15'); await tap(pg, '#lfSave'); await pg.wait_for_timeout(900); a1 = await T(pg, '#lfAsk'); await tap(pg, '#lfAskOld'); await pg.wait_for_timeout(900); a2 = await T(pg, '#lfAsk'); check("C9_both_questions_one_after_the_other", 'This would replace' in a1 and 'hasn’t come yet' in a2 and (await logs(pg))["old"]["species"] == 'Yellowtail', [a1, a2])
        check("C9_no_errors", not pg.errs, pg.errs); await ctx.close(); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (': ' + ', '.join(fails) if fails else '')); sys.exit(1 if fails else 0)
asyncio.run(main())
