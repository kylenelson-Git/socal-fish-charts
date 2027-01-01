"""Two open copies of the app keep each other's saved things (requirement D1: "A spot, route, friend or group saved in one open copy of the app is never
removed by a save in another. Each copy shows the other's changes when it is next on screen. A deleted item stays deleted. If both edit the same item,
the last save wins."). A copy that's "asleep" here hears nothing from the other one, as a phone's sleeping tab does. Every name, key and position is made up.
    python3 tools/run_gate.py --only test_two_tabs.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_two_tabs.py)"""
import asyncio, base64, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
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
def cyrb(t):   # the hash in the other version's giveIds (cyrb53), written again here
    M = 0xffffffff; mul = lambda a, b: (a * b) & M; a, b = 0xdeadbeef, 0x41c6ce57
    for c in t: a = mul(a ^ ord(c), 2654435761); b = mul(b ^ ord(c), 1597334677)
    a = mul(a ^ (a >> 16), 2246822507) ^ mul(b ^ (b >> 13), 3266489909); b = mul(b ^ (b >> 16), 2246822507) ^ mul(a ^ (a >> 13), 3266489909); n = 4294967296 * (2097151 & b) + a; o = ""
    while n: n, r = divmod(n, 36); o = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + o
    return o.rjust(11, "0")
ID_A, ID_C = ("m" + cyrb(f"{x['lat']},{x['lon']}|{x['t']}") for x in (A, C))
def crew(ch, n, **k): return {"i": ch * 22, "k": ch * 43, "n": n, "at": 1764550000000, "own": False, "j": ch * 42 + "A", "m": ch * 42 + "E", "mid": ch * 16, **k}
G1, G2, F1 = crew("a", "Test boats"), crew("b", "Pier crew"), crew("c", "Sam", pr=1, fm="d" * 16, kp=1)
def link(g): return "#crew=" + base64.urlsafe_b64encode(json.dumps({"v": 2, "i": g["i"], "k": g["k"], "j": g["j"], "n": g["n"]}).encode()).decode().rstrip("=")
INIT = """(() => { for (const [t, e] of [[window, 'storage'], [window, 'pageshow'], [document, 'visibilitychange']]) t.addEventListener(e, x => { if (window.__asleep) x.stopImmediatePropagation(); }, true);
  const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (window.__full && this === localStorage && (k === window.__full || (window.__full.endsWith('*') && k.startsWith(window.__full.slice(0, -1))))) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); };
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
            await pg.evaluate("([l, n, b]) => [...document.querySelectorAll(`#${l}List li`)].find(x => x.textContent.includes(n))?.querySelector(`[data-${b}]`)?.click()", [l, name, btn])
            if btn in ("del", "rdel"):
                await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click(timeout=8000)
            await pg.wait_for_timeout(150)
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

        async def old_lists():
            # --- a second tab that writes the list as it knew it (storage reaches it late, or it runs an older version of the app, which saves its whole list and leaves
            #     no note of a delete). It's imitated by a page of this site without the app in it. Only a note (sfc.gone.<list>.<id>) proves a delete
            ctx, one, two = await phone(marks=[A, B], routes=[R1, R2]); old = await ctx.new_page(); await old.goto(BASE + "privacy.html"); LA, LR = await saved(old), await saved(old, "routes")
            async def gone(pg): return sorted(await pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.'))"))
            await new(one, 33.35); await put(old, "marks", [*LA, C]); await old.wait_for_timeout(300); m = N(await saved(old)); s = [await shows(x) for x in (one, two)]
            check("a_spot_missing_from_an_old_list_is_written_back", len(m) == 4 and "Coral" in m, m); check("and_every_copy_shows_all", all(sorted(x) == sorted(m) for x in s), s)
            await row(one, "Alpha", "del"); g = await gone(one); t = await one.evaluate("k => localStorage.getItem(k)", g[0]) if g else ""; now = await one.evaluate("Date.now()")
            check("delete_leaves_its_own_note", g == ["sfc.gone.marks." + ID_A] and t.isdigit() and 0 <= now - int(t) < 60000, (g, t))
            await put(old, "marks", [*LA, C]); await old.wait_for_timeout(300); m = N(await saved(old)); check("an_old_list_brings_no_deleted_spot_back_and_loses_none", len(m) == 3 and "Alpha" not in m and "Coral" in m, m)
            s = [await shows(x) for x in (one, two)]; check("nor_on_screen", all(len(x) == 3 and "Alpha" not in x for x in s), s); m = await saved(one); check("the_ids_in_the_list_are_the_ones_notes_use", len(m) == 3 and all(x["id"] == "m" + cyrb(f"{x['lat']},{x['lon']}|{x['t']}") for x in m), m)
            await sleep(one); await sleep(two); await put(old, "marks", [x for x in LA if x["name"] != "Alpha"]); three = await copy(ctx); await three.wait_for_timeout(300); s = await shows(three); m = N(await saved(three)); check("a_copy_opened_on_a_short_list_shows_what_is_there", s == ["Bravo"] and m == ["Bravo"], (s, m))
            await wake(one); await wake(two); await one.wait_for_timeout(300); m = N(await saved(one)); check("the_copies_that_slept_put_the_rest_back", len(m) == 3 and "Alpha" not in m and "Coral" in m, m)
            await row(one, "Run out", "rdel", "route"); g = await gone(one); await put(old, "routes", LR); await old.wait_for_timeout(300); r = N(await saved(old, "routes")); check("routes_too", r == ["Run back"] and "sfc.gone.routes.r1" in g, (r, g))
            await undo(one); g = await gone(one); await put(old, "routes", LR); await old.wait_for_timeout(300); r = N(await saved(old, "routes")); check("undo_takes_the_note_away", r == ["Run out", "Run back"] and "sfc.gone.routes.r1" not in g, (r, g))
            async with two.expect_download() as dl: await two.evaluate("document.querySelector('#setBackup').click()"); await two.wait_for_timeout(800); await two.evaluate("document.querySelector('#bkDown').click()")
            t = open(await (await dl.value).path()).read(); check("a_backup_has_no_notes_and_no_ids", "gone" not in t and ID_A not in t and "Alpha" not in t and "Coral" in t, t[:300])
            # a backup restored in one copy while the others are open: its spots are back everywhere
            bk = {"app": "socal-fish-charts", "v": 1, "exported": "2026-12-02T00:00:00.000Z", "marks": [A, B], "routes": [], "tracks": [], "log": []}
            await two.evaluate("t => sfcT.imp.restore(t)", json.dumps(bk)); await two.wait_for_timeout(300)
            m = N(await saved(two)); s = [await shows(x) for x in (one, two, three)]; g = await gone(two); check("a_restored_spot_stays_in_every_copy", "Alpha" in m and all("Alpha" in x for x in s) and not g, (m, s, g))
            await row(two, "Alpha", "del"); await paste(two, "Alpha 33.21, -118.27"); await one.wait_for_timeout(300); m = N(await saved(one)); check("the_same_place_added_again_stays", m.count("Alpha") == 1 and "Alpha" in await shows(one), m)
            await one.evaluate("y => { localStorage.setItem('sfc.gone.marks.mold', String(Date.now() - y * 366)); localStorage.setItem('sfc.gone.marks.mnew', String(Date.now() - y * 300)); localStorage.setItem('sfc.gone.marks.mbad', 'x'); }", 864e5)
            four = await copy(ctx); g = await gone(four); check("notes_go_after_a_year", "sfc.gone.marks.mnew" in g and "sfc.gone.marks.mold" not in g and "sfc.gone.marks.mbad" not in g, g)
            # a later version's "delete everything" (it says so in sfc.emptied) isn't undone by a copy that's still open
            await sleep(two); await old.evaluate("localStorage.setItem('sfc.emptied', JSON.stringify('1.x')); localStorage.setItem('sfc.marks', '[]')"); await wake(two); await two.wait_for_timeout(200); m = await saved(two); check("deleting_everything_isnt_undone", m == [] and await shows(two) == [], m)
            await ctx.close()

        async def full_phone():
            ctx, one, two = await phone(marks=[A, B, C]); await one.evaluate("(() => { let n = 4e6, t = ''; while (n >= 1) { try { localStorage.setItem('filler', t + 'x'.repeat(n)); t += 'x'.repeat(n); } catch (e) { n = Math.floor(n / 2); } } })()"); await one.wait_for_timeout(300)
            no = await one.evaluate("(() => { try { localStorage.setItem('q', 'y'); return false; } catch (e) { return true; } })()"); await row(one, "Alpha", "del"); t = await toast(one); await one.wait_for_timeout(600); m = N(await saved(one)); s = [await shows(x) for x in (one, two)]
            check("on_a_full_phone_delete_still_works_in_every_copy", no and m == ["Bravo", "Coral"] and s == [m, m] and "Deleted Alpha" in t, (no, m, s, t)); await one.evaluate("localStorage.removeItem('filler')"); await two.close()
            await one.evaluate("window.__full = 'sfc.gone.*'"); await row(one, "Bravo", "del"); t = await toast(one); await one.reload(wait_until="domcontentloaded"); await one.wait_for_selector("body[data-ready='1']", timeout=60000); await one.wait_for_timeout(400)
            m = N(await saved(one)); check("nor_does_it_need_the_note", m == ["Coral"] and "Deleted Bravo" in t, (m, t))
            two = await copy(ctx)
            await one.evaluate("window.__full = 'sfc.marks'"); await row(one, "Coral", "del"); await one.wait_for_timeout(100); t = await toast(one); g = await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.'))"); m = N(await saved(one))
            check("a_delete_that_didnt_save_leaves_no_note", "Coral" in m and not [x for x in g if x.endswith(ID_C)] and "Not saved" in t, (m, g, t[:50]))
            await one.evaluate("window.__full = ''")
            await new(one, 33.44)
            await one.wait_for_timeout(600)
            kept = await saved(one)
            both = [await shows(x) for x in (one, two)]
            check("new_spot_does_not_retry_a_failed_delete", len(kept) == 2 and dict(C, id=ID_C) in kept
                  and any(r["lat"] == 33.44 for r in kept) and both == [N(kept)] * 2, (kept, both))
            await one.close()
            await two.close()
            one, two = await copy(ctx), await copy(ctx)
            both = [await shows(x) for x in (one, two)]
            check("failed_delete_keeps_the_spot_after_restart", await saved(one) == kept
                  and dict(C, id=ID_C) in kept and both == [N(kept)] * 2, both)
            await row(one, "Coral", "del")
            await one.wait_for_timeout(600)
            want = [r for r in kept if r["id"] != ID_C]
            both = [await shows(x) for x in (one, two)]
            check("a_second_delete_works_in_every_copy", len(want) == 1 and await saved(one) == want
                  and both == [N(want)] * 2, both)
            await one.close()
            await two.close()
            one, two = await copy(ctx), await copy(ctx)
            check("the_retry_stays_deleted_after_restart", await saved(one) == want
                  and await shows(one) == await shows(two) == N(want))
            await ctx.close()

        async def twin_notes():
            # --- two at one place and time have ids that go by their order: deleting one never takes the other, and an old list with both is no reason to lose one
            X, Y = mark("Twin", 33.25, t=""), mark("Other twin", 33.25, t=""); ctx, one, two = await phone(marks=[X, Y]); old = await ctx.new_page(); await old.goto(BASE + "privacy.html")
            await row(one, "Twin", "del"); await one.wait_for_timeout(200); s = [N(await saved(one)), await shows(one), await shows(two)]; check("one_of_two_alike_is_deleted_everywhere", all(x == ["Other twin"] for x in s), s)
            await put(old, "marks", [X, Y]); await old.wait_for_timeout(300); s = [N(await saved(one)), await shows(one), await shows(two)]; check("an_old_list_with_both_doesnt_bring_it_back", all(x == ["Other twin"] for x in s), s)
            await one.reload(wait_until="domcontentloaded"); await one.wait_for_selector("body[data-ready='1']", timeout=60000); await one.wait_for_timeout(400); check("the_other_one_is_there_after_a_restart", await shows(one) == ["Other twin"], await shows(one))
            await sleep(one); await sleep(two); await put(old, "marks", [X, Y]); three = await copy(ctx); s = await shows(three); check("a_copy_that_cant_tell_which_keeps_both", s == ["Twin", "Other twin"], s); await ctx.close()

        async def same_ids():
            # --- the id in a note is the one stored in the list: worked out here by hand, and both kinds of list are understood
            X, Y = mark("Twin", 33.25, t=""), mark("Other twin", 33.25, t=""); NR = {"name": "No id", "pts": [[33.7, -118.2], [33.6, -118.3]], "t": "2026-12-03T00:00:00.000Z"}
            ctx, one, two = await phone(marks=[X, Y, A], routes=[NR, R1]); base = "m" + cyrb("33.25,-118.27|"); rid = "r" + cyrb(json.dumps([NR["pts"], NR["t"]], separators=(",", ":")))
            await row(one, "Twin", "del"); await row(one, "No id", "rdel", "route"); g = sorted(await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.'))")); check("ids_are_the_other_versions", g == ["sfc.gone.marks." + base, "sfc.gone.routes." + rid], (g, base, rid))
            ids = [{**X, "id": base}, {**Y, "id": base + "x2"}, {**A, "id": ID_A}]; await two.close(); await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.')).forEach(k => localStorage.removeItem(k))"); await put(one, "marks", ids)
            await one.reload(wait_until="domcontentloaded"); await one.wait_for_selector("body[data-ready='1']", timeout=60000); await one.wait_for_timeout(400); two = await copy(ctx)
            await two.evaluate("i => { localStorage.setItem('sfc.gone.marks.' + i, String(Date.now())); localStorage.setItem('sfc.marks', JSON.stringify(JSON.parse(localStorage.getItem('sfc.marks')).filter(x => x.id !== i))); }", base); await one.wait_for_timeout(300)
            s = await shows(one); check("a_stored_id_names_which_one_was_deleted", s == ["Other twin", "Alpha"], s); await row(one, "Other twin", "del"); g = await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.')).sort()"); check("and_is_used_in_the_note", g == ["sfc.gone.marks." + base, "sfc.gone.marks." + base + "x2"], g); await ctx.close()

            async def gone(pg): return sorted(await pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.'))"))
            # --- the app opens on a list with a deleted spot in it (a version that knows no notes restored it from a backup): it stays, and its note goes
            ctx, one, two = await phone(marks=[X, A]); await row(one, "Alpha", "del"); await one.wait_for_timeout(200); had = await gone(one); await two.close(); await put(one, "marks", [A])
            await one.reload(wait_until="domcontentloaded"); await one.wait_for_selector("body[data-ready='1']", timeout=60000); await one.wait_for_timeout(400); s, g = await shows(one), await gone(one)
            check("a_restored_spot_is_never_taken_away_at_the_start", "sfc.gone.marks." + ID_A in had and "Alpha" in s and "sfc.gone.marks." + ID_A not in g, (had, s, g)); await ctx.close()

        async def three_tabs():
            # --- three copies saving about every 400 ms, 12 spots each: every one is still there, in storage and on every screen
            ctx, one, two = await phone(marks=[A]); three = await copy(ctx); pgs = (one, two, three)
            await asyncio.gather(*[pg.evaluate("n => new Promise(r => { let i = 0; const go = () => { sfcT.as.mark({ name: `T${n}.${i}`, lat: +(33 + n / 10 + i / 1000).toFixed(6), lon: -118.5, type: 'pin', t: new Date().toISOString() }); if (++i < 12) setTimeout(go, 400 + 10 * n); else r(); }; go(); })", n) for n, pg in enumerate(pgs)])
            await one.wait_for_timeout(1500); want = sorted(["Alpha"] + [f"T{n}.{i}" for n in range(3) for i in range(12)]); m = sorted(N(await saved(one))); s = [sorted(await shows(pg)) for pg in pgs]
            check("three_copies_saving_at_once_lose_nothing", m == want, [x for x in want if x not in m]); check("and_each_shows_them_all", all(x == want for x in s), [len(x) for x in s]); await ctx.close()

        async def group_notes():
            I = lambda l: [x["n"] for x in l]; ctx, one, two = await phone(crews=[G1, G2, F1]); old = await ctx.new_page(); await old.goto(BASE + "privacy.html")
            async def leave(pg, g): await pg.evaluate("i => document.querySelector(`#crewList [data-crew='${i}']`)?.click()", g["i"]); await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#cwLeave')?.click()"); await pg.evaluate("document.querySelector('#cwLeave')?.click()"); await pg.wait_for_timeout(300)
            await put(old, "crews", [G1]); await old.wait_for_timeout(300); g = await saved(old, "crews"); check("a_group_and_a_friend_missing_from_an_old_list_are_written_back_with_their_keys", sorted(x["k"] for x in g) == sorted(x["k"] for x in (G1, G2, F1)), g)
            await leave(one, G1); g = await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.'))"); check("leaving_leaves_a_note", g == ["sfc.gone.crews." + G1["i"]], g)
            await put(old, "crews", [G1, G2, F1]); await old.wait_for_timeout(300); g = I(await saved(old, "crews")); s = [await shows(x, "crew") for x in (one, two)]; check("an_old_list_doesnt_bring_a_left_group_back", "Test boats" not in g and len(g) == 2 and not any("Test boats" in z for x in s for z in x), (g, s))
            await sleep(one); await sleep(two); await put(old, "crews", [G1, G2, F1]); three = await copy(ctx); await three.wait_for_timeout(300); g = I(await saved(three, "crews")); check("nor_in_a_copy_opened_later", "Test boats" not in g and len(g) == 2, g)
            await three.close(); await wake(one); await wake(two); await put(old, "crews", [{**G1, "at": await old.evaluate("Date.now() + 5"), "m": "n" * 42 + "E"}, G2, F1]); await old.wait_for_timeout(300); g = await saved(old, "crews"); s = await shows(one, "crew"); check("one_joined_again_after_leaving_stays", "Test boats" in I(g) and any("Test boats" in x for x in s), (I(g), s))
            await leave(one, G1); await one.evaluate("h => { location.hash = h; }", link(G1)); await one.wait_for_selector("#cwJoin"); await one.wait_for_timeout(700); await one.click("#cwJoin"); await one.wait_for_timeout(500); g = I(await saved(two, "crews")); n = await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone.'))"); s = await shows(two, "crew")
            check("joining_again_takes_the_note_away", "Test boats" in g and not n and any("Test boats" in x for x in s), (g, n, s)); await ctx.close()

        for f in (spots, storage, twins, old_lists, full_phone, twin_notes, same_ids, three_tabs, routes_and_groups, group_notes):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran_to_the_end", False, str(e)[:300])
        check("no_page_errors", not errs, errs[:3]); await b.close()
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)
asyncio.run(main())
