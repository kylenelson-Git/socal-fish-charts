"""Two open copies of the app keep each other's saved things (requirement D1: "A spot, route, friend or group saved in one open copy of the app is never
removed by a save in another. Each copy shows the other's changes when it is next on screen. A deleted item stays deleted. If both edit the same item,
the last save wins."). A copy that's "asleep" here hears nothing from the other one, as a phone's sleeping tab does. Every name, key and position is made up.
    python3 tools/run_gate.py --only test_two_tabs.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_two_tabs.py)"""
import asyncio, base64, json, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
fails, passes, errs = [], 0, []
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:600] if info is not None else ''}", flush=True)
def mark(n, lat, **k): return {"name": n, "lat": lat, "lon": -118.27, "type": "pin", "t": "2026-12-01T00:00:00.000Z", **k}
A, B, C = mark("Alpha", 33.21), mark("Bravo", 33.22), mark("Coral", 33.23)
R1 = {"id": "r1", "name": "Run out", "pts": [[33.7, -118.2], [33.5, -118.3]], "t": "2026-12-01T00:00:00.000Z"}
R2 = {"id": "r2", "name": "Run back", "pts": [[33.5, -118.3], [33.7, -118.2]], "t": "2026-12-02T00:00:00.000Z"}
def crew(ch, n, **k): return {"i": ch * 22, "k": ch * 43, "n": n, "at": 1764550000000, "own": False, "j": ch * 42 + "A", "m": ch * 42 + "E", "mid": ch * 16, **k}
G1, G2, F1 = crew("a", "Test boats"), crew("b", "Pier crew"), crew("c", "Sam", pr=1, fm="d" * 16, kp=1)
def link(g): return "#crew=" + base64.urlsafe_b64encode(json.dumps({"v": 2, "i": g["i"], "k": g["k"], "j": g["j"], "n": g["n"]}).encode()).decode().rstrip("=")
INIT = """(() => { for (const [t, e] of [[window, 'storage'], [window, 'pageshow'], [document, 'visibilitychange']]) t.addEventListener(e, x => { if (window.__asleep) x.stopImmediatePropagation(); }, true);
  const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (window.__full && this === localStorage && k === window.__full) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); };
  if (localStorage.getItem('seeded')) return; localStorage.setItem('seeded', '1');
  for (const [k, v] of Object.entries(SEED)) localStorage.setItem('sfc.' + k, JSON.stringify(v)); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.lastBackup', String(Date.now())); })();"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def phone(**seed):   # one phone, two copies of the app open on it
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            await ctx.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            s = {"test": 1, "ver": "9.9.9", "tipsSeen": 1, "portSet": 1, "crewMe": "Tester", "state": {"port": 0, "screen": "day", "spots": False}, **seed}
            await ctx.add_init_script(INIT.replace("SEED", json.dumps(s))); return ctx, await copy(ctx), await copy(ctx)
        async def copy(ctx, at="#map"):
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
            await pg.goto(BASE + "index.html" + at, wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500); return pg
        async def sleep(pg): await pg.evaluate("window.__asleep = true")
        async def wake(pg): await pg.evaluate("window.__asleep = false; document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(150)
        async def saved(pg, k="marks"): return await pg.evaluate("k => JSON.parse(localStorage.getItem('sfc.' + k) || '[]')", k)
        async def shows(pg, l="mark"): return await pg.evaluate("l => [...document.querySelectorAll(`#${l}List li`)].filter(x => x.querySelector('button')).map(x => { const i = x.querySelector('input'); return i ? i.value : (x.querySelector('.t') || x.querySelector('b')).childNodes[0].textContent.trim(); })", l)
        async def row(pg, name, btn, l="mark"):   # a button in the list, on the row with that name
            await pg.evaluate("([l, n, b]) => [...document.querySelectorAll(`#${l}List li`)].find(x => x.textContent.includes(n))?.querySelector(`[data-${b}]`)?.click()", [l, name, btn]); await pg.wait_for_timeout(150)
        async def undo(pg): await pg.evaluate("document.querySelector('#toast .undo')?.click()"); await pg.wait_for_timeout(200)
        async def save_edit(pg, name=None, icon=None):
            await pg.evaluate("([n, i]) => { const li = document.querySelector('#markList li input')?.closest('li'); if (!li) return; if (n) li.querySelector('input').value = n; if (i) li.querySelector('select').value = i; li.querySelector('[data-ok]').click(); }", [name, icon]); await pg.wait_for_timeout(150)
        async def edit(pg, name, to=None, icon=None): await row(pg, name, "ed"); await save_edit(pg, to, icon)
        async def new(pg, lat):   # a new spot, the way the map does it
            await pg.evaluate("a => sfcT.short.open({ lat: a, lon: -118.31 })", lat); await pg.wait_for_timeout(250); await pg.evaluate("document.querySelector('#readout .types button[data-type=fish]').click()"); await pg.wait_for_timeout(150)
        async def paste(pg, text):
            await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.fill("#asText", text); await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#asAdd').click()"); await pg.wait_for_timeout(300)
        async def put(pg, k, v): await pg.evaluate("([k, v]) => localStorage.setItem('sfc.' + k, JSON.stringify(v))", [k, v]); await pg.wait_for_timeout(150)
        async def toast(pg): return await pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent")
        async def route(pg, name):
            await pg.evaluate("n => { document.querySelector('#btnRuler').click(); for (const a of [33.4, 33.45]) sfcT.map.fire('click', { latlng: L.latLng(a, -118.33), originalEvent: {} }); document.querySelector('#rbSave').click(); document.querySelector('#rbName').value = n; document.querySelector('#rbSave').click(); }", name); await pg.wait_for_timeout(200)
        N = lambda l: [x["name"] for x in l]

        async def spots():
            # --- spots
            ctx, one, two = await phone(marks=[A, B]); await sleep(one)
            await paste(two, "Delta 33.3001, -118.4001\nEcho 33.3101, -118.4101"); await new(one, 33.35); m = N(await saved(one))
            check("a_spot_saved_in_one_copy_outlives_a_save_in_the_other", m[:4] == ["Alpha", "Bravo", "Delta", "Echo"] and len(m) == 5, m)
            check("the_saving_copy_shows_them_too", (await shows(one))[:4] == m[:4] and len(await shows(one)) == 5, await shows(one))
            check("the_other_copy_shows_the_new_spot_at_once", len(await shows(two)) == 5, await shows(two))
            await new(two, 33.36); await wake(one); check("shown_when_back_on_screen", len(await shows(one)) == 6, await shows(one))
            await sleep(one); await row(two, "Alpha", "del"); await new(one, 33.37); m = N(await saved(one)); check("a_deleted_spot_stays_deleted", "Alpha" not in m and len(m) == 6, m)
            await undo(two); await wake(one); m = N(await saved(two)); check("undo_puts_it_back_where_it_was_in_both", m[0] == "Alpha" and (await shows(one))[0] == "Alpha" and len(m) == 7, m)
            await sleep(one); await edit(two, "Bravo", icon="hazard"); await edit(one, "Bravo", "Bravo reef"); x = [z for z in await saved(one) if z["lat"] == B["lat"]]
            check("name_in_one_icon_in_the_other_both_stay", len(x) == 1 and (x[0]["name"], x[0]["type"]) == ("Bravo reef", "hazard"), x)
            await wake(one); await sleep(one); await edit(two, "Bravo reef", "Two"); await edit(one, "Bravo reef", "One"); x = [z["name"] for z in await saved(one) if z["lat"] == B["lat"]]; check("both_rename_it_the_last_save_wins", x == ["One"], x)
            await wake(one); await sleep(one); await row(two, "One", "del"); await edit(one, "One", "One again"); m = N(await saved(one)); check("deleted_in_one_then_edited_in_the_other_it_stays", "One again" in m, m)
            await two.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await two.wait_for_timeout(700); await row(two, "One again", "ed"); await two.evaluate("(() => { const i = document.querySelector('#markList li input'); if (i) { i.focus(); i.value = 'Half typed na'; } })()"); await new(one, 33.38)
            s = await shows(two); foc = await two.evaluate("document.activeElement.value"); check("a_name_being_typed_isnt_lost", "Half typed na" in s and foc == "Half typed na" and len(s) == len(await saved(two)), (s, foc))
            await row(one, "Alpha", "del"); await save_edit(two, "Whole name"); m = N(await saved(two)); check("then_saved_on_its_own_spot", "Whole name" in m and "Alpha" not in m and "Delta" in m, m)
            await sleep(two); await row(one, "Delta", "del"); await one.wait_for_timeout(50); n = len(await saved(one)); await row(two, "Echo", "del"); m = N(await saved(two)); check("each_deletes_another_one", "Delta" not in m and "Echo" not in m and len(m) == n - 1, m)
            await ctx.close()

        async def storage():
            # --- the list changing under a finger, storage cleared, damaged or full
            ctx, one, two = await phone(marks=[A, B, C]); await sleep(two); await row(one, "Alpha", "del"); await row(two, "Bravo", "ed"); await two.evaluate("window.__asleep = false; window.dispatchEvent(new StorageEvent('storage', { key: 'sfc.marks' }))"); await save_edit(two, "Bravo 2")
            m = await saved(two); check("a_row_acts_on_its_own_spot", [(x["name"], x["lat"]) for x in m] == [("Bravo 2", 33.22), ("Coral", 33.23)], m)
            await two.evaluate("document.querySelector(\"#markList [data-ed]\")?.click()"); await row(one, "Bravo 2", "del"); await save_edit(two, "Not this one"); m = N(await saved(two)); t = await toast(two); check("saving_the_name_of_one_deleted_elsewhere_changes_nothing_else", m == ["Coral"] and "deleted" in t, (m, t))
            await one.evaluate("localStorage.removeItem('sfc.marks')"); await wake(two); check("cleared_storage_is_no_delete", await shows(two) == ["Coral"], await shows(two)); await new(two, 33.39); m = N(await saved(two)); check("cleared_storage_is_written_again", m[0] == "Coral" and len(m) == 2, m)
            await one.evaluate("localStorage.setItem('sfc.marks', '[{\"name\":')"); await wake(two); await new(two, 33.4); m = N(await saved(two)); check("damaged_storage_is_written_again", m[0] == "Coral" and len(m) == 3, m)
            await wake(one); await sleep(two); await one.evaluate("window.__full = 'sfc.marks'"); await new(one, 33.41); await one.wait_for_timeout(100); t = await toast(one); a = len(await saved(one)); await paste(two, "Foxtrot 33.3301, -118.4301"); await one.evaluate("window.__full = ''"); await new(one, 33.42); m = N(await saved(one))
            check("a_save_that_failed_goes_with_the_next_one", "Not saved" in t and a == 3 and len(m) == 6 and "Foxtrot" in m, (t[:60], a, m)); await ctx.close()

        async def twins():
            # --- two spots with the same place and time (an old backup without times), and spots with no time at all
            X, Y = mark("Twin", 33.25, t=""), mark("Other twin", 33.25, t=""); Z = {k: v for k, v in mark("No time", 33.26).items() if k != "t"}
            ctx, one, two = await phone(marks=[X, Y, Z]); await sleep(one); await row(two, "Twin", "del"); await edit(two, "No time", icon="fish"); await new(one, 33.35); m = await saved(one)
            check("two_at_one_place_and_time_are_told_apart", N(m)[:2] == ["Other twin", "No time"] and m[1]["type"] == "fish" and len(m) == 3, m); await ctx.close()

        async def routes_and_groups():
            # --- routes
            ctx, one, two = await phone(routes=[R1]); await sleep(one); await route(two, "By two"); await route(one, "By one"); r = N(await saved(one, "routes")); check("routes_from_both", r == ["Run out", "By two", "By one"] and await shows(one, "route") == r and await shows(two, "route") == r, r)
            await row(two, "Run out", "rdel", "route"); await route(one, "Third"); r = N(await saved(one, "routes")); check("a_deleted_route_stays_deleted", r == ["By two", "By one", "Third"], r)
            await undo(two); r = N(await saved(one, "routes")); check("undo_puts_the_route_back_where_it_was", r == ["Run out", "By two", "By one", "Third"], r)

            # --- groups and friends: losing one loses its key
            await put(two, "crews", [G1]); await one.reload(wait_until="domcontentloaded"); await two.reload(wait_until="domcontentloaded")
            for pg in (one, two): await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
            I = lambda l: [x["n"] for x in l]
            async def rename(pg, n): await pg.evaluate("n => { const e = document.querySelector('#setMe'); e.value = n; e.dispatchEvent(new Event('change', { bubbles: true })); }", n); await pg.wait_for_timeout(300)
            async def leave(pg, g): await pg.evaluate("i => document.querySelector(`#crewList [data-crew='${i}']`)?.click()", g["i"]); await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#cwLeave')?.click()"); await pg.evaluate("document.querySelector('#cwLeave')?.click()"); await pg.wait_for_timeout(300)
            await sleep(one); await two.evaluate("h => { location.hash = h; }", link(G2)); await two.wait_for_selector("#cwJoin"); await two.wait_for_timeout(700); await two.click("#cwJoin"); await two.wait_for_timeout(500)
            g = await saved(two, "crews"); check("a_group_is_joined_in_the_second_copy", I(g) == ["Test boats", "Pier crew"], I(g)); await rename(one, "Tester two"); g = await saved(one, "crews")
            check("a_group_joined_in_one_copy_outlives_a_save_in_the_other", I(g) == ["Test boats", "Pier crew"] and g[-1]["k"] == G2["k"] and bool(g[-1].get("m")), g)
            await one.wait_for_timeout(200); s = await shows(one, "crew"); check("and_shows_there", any("Pier crew" in x for x in s), s)
            await put(two, "crews", [*(await saved(two, "crews")), F1]); await rename(one, "Tester three"); g = await saved(one, "crews"); check("a_friend_added_in_one_copy_too", I(g) == ["Test boats", "Pier crew", "Sam"] and g[-1]["k"] == F1["k"] and g[-1]["fm"] == F1["fm"], g)
            await wake(one); await wake(two); await sleep(two); await leave(one, G1); g = await saved(one, "crews"); await rename(two, "Tester four"); g2 = await saved(two, "crews"); check("a_group_left_in_one_copy_stays_left", "Test boats" not in I(g) and I(g2) == I(g) and len(g) == 2, (I(g), I(g2)))
            s = await shows(two, "crew"); check("and_is_gone_from_the_other_list", not any("Test boats" in x for x in s) and len(s) == 1, s)
            await two.evaluate("i => document.querySelector(`#crewList [data-crew='${i}']`)?.click()", G2["i"]); await two.wait_for_timeout(200); await leave(one, G2); await wake(two); up = await two.evaluate("!document.querySelector('#crewCard').hidden"); check("a_card_open_on_a_group_left_elsewhere_closes", not up and "Pier crew" not in I(await saved(two, "crews")), up)
            await one.evaluate("localStorage.removeItem('sfc.crews')"); await wake(two); await rename(two, "Tester five"); g = await saved(two, "crews"); check("cleared_storage_never_loses_a_key", I(g) == ["Sam"] and g[0]["k"] == F1["k"], g); await ctx.close()

        for f in (spots, storage, twins, routes_and_groups):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran_to_the_end", False, str(e)[:300])
        check("no_page_errors", not errs, errs[:3]); await b.close()
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)
asyncio.run(main())
