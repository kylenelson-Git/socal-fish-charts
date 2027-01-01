"""What was saved is told once and truly, and two open tabs don't undo each other (Dec 23, 2026: connection points, criteria 11, 23 to 25)
All names and positions here are made up.
Told: every way to add, change, delete, undo, import and restore a spot, route, track, catch or photo, and a new home port or cruising speed, gives
one notice each, after the save worked: what kind, which one, and added, changed, deleted or restored. A failed save gives none until it is
really saved. What the app fills in by itself says so. A listener that breaks never stops a save.
Deletes: only a tap on Delete, or Undo right after logging, is told as a delete. Storage the phone cleared, or an old tab, never is.
Two tabs: each keeps the other's new spots, names and deletes, also when it hasn't heard of them yet; a tap acts on the row that was tapped.

    python3 -m http.server 8796 -d web &   then   python3 tools/test_saved_things.py http://127.0.0.1:8796/
"""
import asyncio, base64, io, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright, expect
from PIL import Image
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:700]}"
    if not ok: fails.append(name)
def jpeg(color):
    b = io.BytesIO(); Image.new("RGB", (80, 60), color).save(b, "JPEG"); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
def mark(n, lat): return {"id": f"m0000000{n[0].lower()}", "name": n, "lat": lat, "lon": -117.35, "type": "pin", "t": "2026-12-01T00:00:00.000Z"}
A, B, C = mark("Alpha", 32.61), mark("Bravo", 32.62), mark("Coral", 32.63)
R = {"id": "r1", "name": "Run out", "pts": [[32.71, -117.23], [32.65, -117.44]], "t": "2026-12-01T00:00:00.000Z"}
R2 = dict(R, id="r2", name="Run back", pts=[[32.65, -117.44], [32.7, -117.22]])
K = {"id": "k1", "name": "Drift", "start": 1764950000000, "pts": [[32.66, -117.42, 0, 1.2], [32.661, -117.421, 60, 1.1]], "dist": 0.1, "dur": 60}
async def full_from_before(b):   # a phone full to the last letter, with spots from before they had ids: Delete is how room is made, so it must work
    old = [{k: v for k, v in {**A, "name": f"M{i}", "lat": round(32 + i / 1000, 3)}.items() if k != "id"} for i in range(60)]
    ctx = await phone(b, old); await ctx.add_init_script(f"if (!localStorage.getItem('filled')) {{ localStorage.setItem('filled', '1'); ({FILL})(); }}"); pg = await tab(ctx); check("the_ids_didnt_fit", not any("id" in x for x in await saved(pg)))
    await row(pg, "M5", "del"); s = await saved(pg); check("delete_works_on_a_full_phone", len(s) == 59 and "M5" not in names(s), len(s)); p2 = await tab(ctx); r = await shows(p2); check("and_it_stays_deleted", len(r) == 59 and "M5" not in r and await saved(pg) == s, len(r))
    await row(pg, "M7", "del")
    # M5 also had an Undo. Press only M7's and wait for both lists to settle.
    await expect(pg.locator("#toast:not([hidden])")).to_contain_text("Deleted M7", timeout=3000)
    await undo(pg)
    for _ in range(30):
        here, there = await shows(pg), await shows(p2)
        if sorted(here) == sorted(there) == sorted(r): break
        await pg.wait_for_timeout(100)
    check("undo_still_works", sorted(here) == sorted(there) == sorted(r) and sorted(names(await saved(pg))) == sorted(r),
          [len(here), len(there), await pg.locator("#toast").text_content()])
    await ctx.close()

def catch(cid, photo=None, **k): return {"id": cid, "v": 1, "t": "2026-11-30T15:20:00.000Z", "lat": 32.80111, "lon": -117.30222, "src": "gps", "species": "Calico bass", "count": 1, "kept": "released", "size": None, "bait": "", "method": "", "notes": "", "photo": photo, "cond": {}, **k}
def backup(**k): return json.dumps({"app": "socal-fish-charts", "v": 1, "exported": "2026-12-05T20:00:00Z", "marks": [], "routes": [], "tracks": [], "log": [], "photos": {}, **k})
errs = []
# the tab hears nothing from other tabs: how a phone's sleeping tab behaves
DEAF = "window.addEventListener('storage', e => e.stopImmediatePropagation(), true); document.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);"
FULL = "(() => { const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (window.__full && this === localStorage && (window.__full === true || window.__full === k)) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); }; })();"
FILL = "() => { let s = 'x'.repeat(1 << 20), cur = ''; while (s.length) { try { localStorage.setItem('sfc.zfill', cur + s); cur += s; } catch (e) { s = s.slice(0, s.length >> 1); } } }"   # not one more letter fits
async def ready(pg):
    await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600)
    await pg.evaluate("window.__told = []; if (window.sfcDoor) sfcDoor.on('saved', x => __told.push(x)); document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
async def phone(b, marks=(), routes=(), tracks=(), **state):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    seed = {"sfc.state": json.dumps({**STATE, **state}), "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.test": "1", "sfc.marks": json.dumps(list(marks)), "sfc.routes": json.dumps(list(routes)), "sfc.tracks": json.dumps(list(tracks))}
    await ctx.add_init_script(f"if (!localStorage.getItem('seeded')) {{ localStorage.setItem('seeded', '1'); for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}" + FULL)
    await fresh_data(ctx); return ctx
async def tab(ctx, deaf=False):
    pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e)))
    if deaf: await pg.add_init_script(DEAF)
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await ready(pg); return pg
async def told(pg):   # what was told since the last look: [kind, id, act, by]
    t = await pg.evaluate("__told.splice(0)"); return [[x.get("kind"), x.get("id"), x.get("act"), x.get("by")] for x in t]
async def saved(pg, k="marks"):   # what the phone holds, not what's on screen
    if k == "tracks": return await pg.evaluate("sfcT.trk.db.all().then(x => x.tracks)")
    return await pg.evaluate("k => JSON.parse(localStorage.getItem('sfc.' + k) || '[]')", k)
async def shows(pg, k="mark"): return await pg.evaluate("k => [...document.querySelectorAll(`#${k}List li .t`)].map(x => x.childNodes[0].textContent)", k)
names = lambda l: [x["name"] for x in l]
async def confirm_delete(pg):
    await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click(timeout=8000)
    await pg.wait_for_timeout(150)
async def row(pg, name, b, k="mark"):   # a button in the list, on the row with that name
    await pg.evaluate("([k, n, b]) => { const li = [...document.querySelectorAll(`#${k}List li`)].find(x => x.textContent.includes(n)); li.querySelector(`button[data-${b}]`).click(); }", [k, name, b])
    if b in ("del", "rdel", "tdel"): await confirm_delete(pg)
    else: await pg.wait_for_timeout(120)
async def undo(pg): await pg.evaluate("document.querySelector('#toast .undo').click()"); await pg.wait_for_timeout(250)
async def log_it(pg):   # a new catch where the map was tapped, in the whole form (a tap on a fish would save it: test_fast_catch.py, and test_way_in.py for what that tells)
    await pg.evaluate("document.querySelector('#logIt').click()"); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#lfMore').click()"); await pg.wait_for_timeout(900)
    await pg.evaluate("document.querySelector('#lfSpecies .lfgrp:not([data-g=recent]) button[data-s=Yellowtail]').click()"); await pg.wait_for_timeout(100)
async def drop(pg, name, lat):   # a new spot, the way the map does it
    await pg.evaluate("a => { sfcT.short.open({ lat: a, lon: -117.31 }); }", lat); await pg.wait_for_timeout(250)
    await pg.evaluate("document.querySelector('#readout .types button[data-type=fish]').click()"); await pg.wait_for_timeout(120)
    await pg.evaluate("document.querySelector('#markList li:last-child [data-ed]').click()")
    await pg.evaluate("n => { const li = document.querySelector('#markList li input').closest('li'); li.querySelector('input').value = n; li.querySelector('[data-ok]').click(); }", name); await pg.wait_for_timeout(120)
async def edit(pg, name, to=None, icon=None):
    await row(pg, name, "ed"); await finish(pg, to, icon)
async def finish(pg, to=None, icon=None):
    await pg.evaluate("([t, i]) => { const li = document.querySelector('#markList li input').closest('li'); if (t) li.querySelector('input').value = t; if (i) li.querySelector('select').value = i; li.querySelector('[data-ok]').click(); }", [to, icon]); await pg.wait_for_timeout(150)

async def spots(b):
    ctx = await phone(b, [A, B]); pg = await tab(ctx); check("nothing_is_told_on_opening", await told(pg) == [] and await pg.evaluate("!!window.sfcDoor"), await told(pg))
    await pg.evaluate("sfcT.short.open({ lat: 32.65, lon: -117.31 })"); await pg.wait_for_timeout(250); await pg.evaluate("document.querySelector('#readout .types button[data-type=fish]').click()"); await pg.wait_for_timeout(150)
    t, m = await told(pg), await saved(pg); check("a_new_spot", t == [["mark", m[-1]["id"], "add", "person"]], t)
    await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.fill("#asText", "One 32.7001, -117.4001\nTwo 32.7101, -117.4101"); await pg.wait_for_timeout(150); await pg.evaluate("document.querySelector('#asAdd').click()"); await pg.wait_for_timeout(250)
    t, m = await told(pg), await saved(pg); check("two_pasted", t == [["mark", x["id"], "add", "person"] for x in m[-2:]], t)
    await edit(pg, "Bravo", "Bravo 2"); t = await told(pg); check("a_new_name", t == [["mark", B["id"], "change", "person"]], t)
    await edit(pg, "Bravo 2"); t = await told(pg); check("saved_with_nothing_changed_tells_nothing", t == [], t)
    await row(pg, "Alpha", "del"); t = await told(pg); check("a_delete", t == [["mark", A["id"], "delete", "person"]], t)
    await undo(pg); t, m = await told(pg), await saved(pg); check("undo_is_told_as_restored", t == [["mark", A["id"], "restore", "person"]] and m[0] == A, (t, m[:1]))
    await row(pg, "Alpha", "del"); await told(pg); await pg.evaluate("t => sfcT.imp.restore(t)", backup(marks=[A, B, C])); await pg.wait_for_timeout(250)
    t = await told(pg); check("a_backup_is_told_as_restored", t == [["mark", A["id"], "restore", "person"], ["mark", C["id"], "restore", "person"]], t)
    await pg.evaluate("sfcDoor.on('saved', () => { throw new Error('a broken listener'); }); window.__off = sfcDoor.on('saved', () => { window.__n = (window.__n || 0) + 1; }); 0")
    await edit(pg, "Coral", "Coral 2"); m = await saved(pg); check("a_broken_listener_stops_nothing", "Coral 2" in names(m) and len(await told(pg)) == 1 and await pg.evaluate("window.__n") == 1, names(m))
    await pg.evaluate("__off()"); await edit(pg, "Coral 2", "Coral 3"); check("a_listener_can_stop_listening", await pg.evaluate("window.__n") == 1 and len(await told(pg)) == 1); await ctx.close()

async def lines(b):
    ctx = await phone(b, [], [R], [K]); pg = await tab(ctx); await told(pg)
    await row(pg, "Run out", "rdel", "route"); a = await told(pg); await undo(pg); z = await told(pg); check("a_route_deleted_and_back", a == [["route", "r1", "delete", "person"]] and z == [["route", "r1", "restore", "person"]] and await saved(pg, "routes") == [R], (a, z))
    await row(pg, "Drift", "tdel", "track"); a = await told(pg); await undo(pg); z = await told(pg); check("a_track_deleted_and_back", a == [["track", "k1", "delete", "person"]] and z == [["track", "k1", "restore", "person"]] and await saved(pg, "tracks") == [K], (a, z))
    await pg.evaluate("""() => { document.querySelector('#btnRuler').click(); for (const a of [32.69, 32.7, 32.71]) sfcT.map.fire('click', { latlng: L.latLng(a, -117.33), originalEvent: {} }); document.querySelector('#rbSave').click(); document.querySelector('#rbSave').click(); }"""); await pg.wait_for_timeout(200)
    r, t = await saved(pg, "routes"), await told(pg); check("a_new_route", len(r) == 2 and t == [["route", r[-1]["id"], "add", "person"]], (t, len(r)))
    pts = "".join(f'<{{0}}pt lat="32.7{i}" lon="-117.4{i}"></{{0}}pt>' for i in range(3))
    await pg.evaluate("t => sfcT.imp.gpx(t)", '<gpx version="1.1" creator="x"><wpt lat="32.72" lon="-117.42"><name>W</name></wpt><rte><name>Imported</name>' + pts.replace("{0}", "rte") + "</rte><trk><name>Imported t</name><trkseg>" + pts.replace("{0}", "trk") + "</trkseg></trk></gpx>"); await pg.wait_for_timeout(300)
    t = await told(pg); check("a_gpx_file", [x[0] for x in t] == ["mark", "route", "track"] and all(x[1] and x[2:] == ["add", "person"] for x in t), t); await ctx.close()

async def full_track_tabs(b):
    ctx = await phone(b, [], [], [K])
    one = await tab(ctx)
    check("drift_saved_to_database", await saved(one, "tracks") == [K])
    # Simulate a database-only track. Deleting it will free no small-store space.
    await one.evaluate("localStorage.setItem('sfc.tracks','[]')")
    other = await tab(ctx)
    actions = "#trackList [data-tgo], #trackList [data-tgpx]"
    check("drift_visible_in_peer", await other.evaluate("sfcDoor.list('track')") == [K]
          and await other.locator(actions).count() == 2)
    # When the small store can't be checked the other window must keep its copy.
    await other.evaluate("""() => {
      const read = Storage.prototype.getItem;
      Storage.prototype.getItem = function(key) {
        if (key === 'sfc.tracks') throw new DOMException('Unavailable','SecurityError');
        return read.call(this,key);
      };
      window.readAgain = () => { Storage.prototype.getItem = read; };
    }""")
    await one.evaluate(FILL)
    await row(one, "Drift", "tdel", "track")
    # The first Undo can mean "cancel the pending read". Wait for the
    # completed delete before inspecting its message or either store.
    for _ in range(30):
        notice = await one.locator("#toast").text_content()
        if "Deleted Drift" in notice: break
        await one.wait_for_timeout(100)
    remaining = await saved(one, "tracks")
    recovery, marker = await one.evaluate("""() => [
      localStorage.getItem('sfc.recent.tracks.k1') !== null,
      localStorage.getItem('sfc.gone.tracks.k1') !== null
    ]""")
    check("full_database_delete_commits", remaining == [], remaining)
    check("full_database_delete_explains_short_undo", "Deleted Drift" in notice and "Undo now only" in notice, notice)
    check("full_database_delete_needs_no_small_store_marker", not recovery and not marker,
          {"recovery": recovery, "marker": marker})
    check("a_failed_read_preserves_the_last_copy", await other.evaluate("sfcDoor.list('track')") == [K])
    await other.evaluate("window.readAgain(); document.dispatchEvent(new Event('visibilitychange'))")
    await other.wait_for_timeout(500)
    before = await other.locator(actions).count()
    tracks = await other.evaluate("sfcDoor.list('track')")
    check("full_delete_removes_peer_track_and_actions", before == 0 and tracks == []
          and await other.locator(actions).count() == 0, [before, tracks])
    await undo(one)
    await other.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await other.wait_for_timeout(500)
    check("full_delete_undo_brings_back_one_track_in_both_tabs",
          await saved(one, "tracks") == [K] and await other.evaluate("sfcDoor.list('track')") == [K]
          and await other.locator(actions).count() == 2)
    await ctx.close()

async def full_route_tabs(b):
    ctx = await phone(b, [], [R, R2])
    one, peer = await tab(ctx), await tab(ctx)
    await one.evaluate(FILL)
    await row(one, "Run out", "rdel", "route")
    await expect(peer.locator("#routeList [data-rdel]")).to_have_count(1, timeout=4000)
    after = [await saved(one, "routes"), await shows(one, "route"), await shows(peer, "route")]
    check("full_route_delete_keeps_other_route_in_both_tabs", after == [[R2], ["Run back"], ["Run back"]],
          [after, await one.locator("#toast").text_content()])
    await undo(one)
    await expect(peer.locator("#routeList [data-rdel]")).to_have_count(2, timeout=4000)
    check("full_route_undo_restores_exactly_one", await saved(one, "routes") == [R, R2]
          and await shows(one, "route") == await shows(peer, "route") == ["Run out", "Run back"])
    await ctx.close()

async def catches(b):
    ctx = await phone(b); pg = await tab(ctx); await told(pg)
    await pg.evaluate("t => sfcT.imp.restore(t)", backup(log=[catch("c1", "pone1"), catch("c2")], photos={"pone1": jpeg((200, 40, 40))})); await pg.wait_for_timeout(300)
    t = await told(pg); check("a_restored_log", sorted(t) == [["catch", "c1", "restore", "person"], ["catch", "c2", "restore", "person"], ["photo", "pone1", "restore", "person"]], t)
    check("a_photo_is_told_before_its_catch", [x[1] for x in t].index("pone1") < [x[1] for x in t].index("c1"), t)
    async def done(old=None):
        for _ in range(60):
            if await pg.evaluate("document.querySelector('#logForm').hidden"): break
            await pg.wait_for_timeout(200)
        await pg.wait_for_timeout(200)
    await pg.evaluate("sfcT.v036.edit('c2')"); await pg.wait_for_timeout(300); await pg.fill("#lfNotes", "by the kelp"); await pg.evaluate("document.querySelector('#lfSave').click()"); await done()
    t = await told(pg); check("a_changed_catch", t == [["catch", "c2", "change", "person"]], t)
    await pg.evaluate("sfcT.v036.edit('c1')"); await pg.wait_for_timeout(300)
    await pg.set_input_files("#lfPhoto", {"name": "p.jpg", "mimeType": "image/jpeg", "buffer": base64.b64decode(jpeg((10, 200, 10)).split(",")[1])}); await pg.wait_for_timeout(800); await pg.evaluate("document.querySelector('#lfSave').click()"); await done()
    e = [x for x in await pg.evaluate("sfcT.DB.all()") if x["id"] == "c1"][0]; t = await told(pg); check("a_new_photo_on_an_old_catch", t == [["photo", e["photo"], "add", "person"], ["catch", "c1", "change", "person"], ["photo", "pone1", "delete", "person"]] and e["photo"] != "pone1", (t, e["photo"]))
    await pg.evaluate("sfcT.v036.edit('c1')"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#lfDelete').click()"); await confirm_delete(pg); await done()
    t = await told(pg); check("a_deleted_catch", t == [["catch", "c1", "delete", "person"], ["photo", e["photo"], "delete", "person"]], t)
    await pg.evaluate("sfcT.short.open({ lat: 32.65, lon: -117.31 })"); await pg.wait_for_timeout(250); await log_it(pg)
    # A delayed conditions read is a separate save. Let the form finish
    # reading first, and never press the earlier deleted catch's Undo.
    await expect(pg.locator("#lfCond")).not_to_contain_text("reading the conditions", timeout=10000)
    await pg.evaluate("document.querySelector('#lfSave').click()")
    await done()
    await expect(pg.locator("#toast:not([hidden])")).to_contain_text("Logged Yellowtail", timeout=5000)
    t = await told(pg)
    new = t[0][1] if t else None
    check("a_new_catch", t == [["catch", new, "add", "person"]] and bool(new), t)
    await undo(pg)
    await expect(pg.locator("#toast:not([hidden])")).to_contain_text("Removed that yellowtail", timeout=5000)
    t = await told(pg)
    check("undo_right_after_logging_is_a_delete", t == [["catch", new, "delete", "person"]]
          and all(e["id"] != new for e in await pg.evaluate("sfcT.DB.all()")), t)
    await pg.evaluate("sfcT.DB.put = sfcT.DB.mend = () => Promise.reject(new Error('full')); 0"); await pg.evaluate("sfcT.v036.edit('c2')"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#lfSave').click()"); await pg.wait_for_timeout(600)
    check("a_catch_that_didnt_save_tells_nothing", await told(pg) == [] and not await pg.evaluate("document.querySelector('#logForm').hidden"))
    await ctx.close()
    # what the app works out by itself: an older catch with no moon or light saved
    ctx = await phone(b); pg = await tab(ctx); await pg.evaluate("e => sfcT.DB.put(e)", catch("c9")); await told(pg)
    await pg.evaluate("sfcT.catchPlace.fill()"); await pg.wait_for_timeout(300); t = await told(pg); check("filled_in_by_the_app_says_so", len(t) >= 1 and all(x == ["catch", "c9", "change", "app"] for x in t), t); await ctx.close()

async def boat(b):
    ctx = await phone(b); pg = await tab(ctx); await told(pg)
    await pg.evaluate("const s = document.querySelector('#port'); s.value = '2'; s.dispatchEvent(new Event('change'))"); await pg.wait_for_timeout(200); a = await told(pg)
    await pg.evaluate("const s = document.querySelector('#setKn'); s.value = '24'; s.dispatchEvent(new Event('change'))"); await pg.wait_for_timeout(200); z = await told(pg)
    check("a_new_home_port_and_speed", a == [["setting", "port", "change", "person"]] and z == [["setting", "speed", "change", "person"]], (a, z))
    await pg.evaluate("document.querySelector('#lFm').click()"); await pg.wait_for_timeout(200); check("other_settings_are_not_told", await told(pg) == []); await ctx.close()

async def full(b):
    ctx = await phone(b, [A, B])
    pg, peer = await tab(ctx), await tab(ctx)
    await told(pg)
    await pg.evaluate("window.__full = true")
    await row(pg, "Alpha", "del")
    warning = await pg.locator("#toast").text_content()
    await edit(pg, "Bravo", "Bravo 2")
    check("a_save_that_failed_tells_nothing", "Nothing was deleted" in warning and
          await told(pg) == [] and await saved(pg) == [A, B], warning)
    await pg.evaluate("window.__full = false")
    await edit(pg, "Bravo 2", icon="reef")
    await pg.wait_for_timeout(500)
    t, m = await told(pg), await saved(pg)
    changed = dict(B, name="Bravo 2", type="reef")
    both = [await shows(q) for q in (pg, peer)]
    check("unrelated_edit_only_reports_the_saved_edit", t == [["mark", B["id"], "change", "person"]]
          and m == [A, changed] and both == [names(m)] * 2, (t, m, both))
    await pg.close()
    await peer.close()
    pg, peer = await tab(ctx), await tab(ctx)
    both = [await shows(q) for q in (pg, peer)]
    check("failed_delete_survives_reopen_in_both_lists", await saved(pg) == [A, changed]
          and both == [["Alpha", "Bravo 2"]] * 2, both)
    await told(pg)
    await row(pg, "Alpha", "del")
    await pg.wait_for_timeout(500)
    t, m = await told(pg), await saved(pg)
    both = [await shows(q) for q in (pg, peer)]
    check("only_a_new_delete_is_reported_once", t == [["mark", A["id"], "delete", "person"]]
          and m == [changed] and both == [["Bravo 2"]] * 2, (t, m, both))
    await pg.reload(wait_until="domcontentloaded")
    await ready(pg)
    check("explicit_retry_stays_deleted_after_reopen", await saved(pg) == [changed]
          and await shows(pg) == await shows(peer) == ["Bravo 2"])
    await peer.close()
    await pg.evaluate("window.__notes = []; new MutationObserver(() => __notes.push(document.querySelector('#toast').textContent)).observe(document.querySelector('#toast'), { childList: true }); window.__full = 'sfc.marks'; 0")
    await pg.evaluate("t => sfcT.imp.restore(t)", backup(marks=[C], routes=[R], groups=[{"i": "A" * 22, "k": "B" * 43, "n": "Test boat", "at": 1764950000000, "own": True}])); await pg.wait_for_timeout(400); t, n = await told(pg), await pg.evaluate("__notes")
    check("a_restore_that_lost_its_spots_says_only_so", t == [["route", "r1", "restore", "person"]] and any("1 mark couldn’t be brought back" in x and "storage" in x for x in n) and not any("Restored" in x for x in n), (t, n)); await ctx.close()

async def cleared(b):   # the phone threw the app's storage away while it was open
    ctx = await phone(b, [A, B], [R]); pg = await tab(ctx); await told(pg); await pg.evaluate("localStorage.removeItem('sfc.marks'); localStorage.removeItem('sfc.routes')")
    await edit(pg, "Bravo", "Bravo 2"); t, m = await told(pg), await saved(pg); check("cleared_storage_is_never_a_delete", t == [["mark", B["id"], "change", "person"]] and names(m) == ["Alpha", "Bravo 2"], (t, m))
    two = await tab(ctx, deaf=True); await told(two); await pg.evaluate("localStorage.setItem('sfc.marks', '{broken')"); await edit(two, "Alpha", "Alpha 2"); t, m = await told(two), await saved(two)
    check("nor_is_a_damaged_list", t == [["mark", A["id"], "change", "person"]] and names(m) == ["Alpha 2", "Bravo 2"], (t, m)); await ctx.close()

async def two_tabs(b):
    ctx = await phone(b, [A, B, C], [R, R2], [K]); one, two = await tab(ctx), await tab(ctx); await told(one); await told(two)
    await row(one, "Alpha", "del"); await two.wait_for_timeout(300); check("the_other_tab_shows_a_delete", await shows(two) == ["Bravo", "Coral"], await shows(two))
    await edit(two, "Bravo", "Bravo 2"); await one.wait_for_timeout(300); check("and_a_new_name", await shows(one) == ["Bravo 2", "Coral"], await shows(one))
    a, z = await told(one), await told(two); check("only_the_tab_that_saved_tells", a == [["mark", A["id"], "delete", "person"]] and z == [["mark", B["id"], "change", "person"]], (a, z))
    await undo(one); await two.wait_for_timeout(300); check("undo_after_the_other_tab_saved_keeps_both", names(await saved(one)) == ["Alpha", "Bravo 2", "Coral"] == await shows(two), (names(await saved(one)), await shows(two)))
    await row(one, "Run out", "rdel", "route"); await two.wait_for_timeout(300); check("routes_too", await shows(two, "route") == ["Run back"], await shows(two, "route"))
    # a name being typed isn't lost when the other tab saves, and a spot deleted there meanwhile says so
    await row(one, "Bravo 2", "ed"); await one.evaluate("document.querySelector('#markList li input').value = 'Half typed'"); await drop(two, "New one", 32.655); await one.wait_for_timeout(300)
    check("typing_goes_on_while_the_other_tab_saves", await one.evaluate("(document.querySelector('#markList li input') || {}).value") == "Half typed"); await finish(one)
    check("and_is_saved_beside_it", sorted(names(await saved(one))) == ["Alpha", "Coral", "Half typed", "New one"] == sorted(await shows(one)), (names(await saved(one)), await shows(one)))
    await row(one, "Coral", "ed"); await row(two, "Coral", "del"); await one.wait_for_timeout(300); await finish(one, "Coral 9"); check("a_spot_deleted_there_stays_deleted_and_says_so", "Coral 9" not in names(await saved(one)) and len(await saved(one)) == 3 and "deleted" in (await one.text_content("#toast") or ""), (names(await saved(one)), await one.text_content("#toast")))
    await ctx.close()

async def asleep(b):   # neither tab has heard what the other did
    ctx = await phone(b, [A, B, C], [R, R2], [K]); one, two = await tab(ctx, True), await tab(ctx, True); await told(one); await told(two)
    await drop(one, "From one", 32.651); await drop(two, "From two", 32.652); m = await saved(two); check("both_new_spots_are_kept", sorted(names(m)) == ["Alpha", "Bravo", "Coral", "From one", "From two"], names(m))
    t = await told(two); check("and_only_its_own_is_told", len({x[1] for x in t}) == 1 and t[0][2] == "add", t); await told(one)
    await row(one, "Alpha", "del"); await edit(two, "Bravo", icon="reef"); m = await saved(two); check("a_deleted_spot_stays_deleted", "Alpha" not in names(m) and [x["type"] for x in m if x["name"] == "Bravo"] == ["reef"], m)
    await edit(one, "Bravo", "Bravo 2"); m = [x for x in await saved(one) if x["id"] == B["id"]]; check("a_name_here_and_an_icon_there_are_both_kept", len(m) == 1 and m[0]["name"] == "Bravo 2" and m[0]["type"] == "reef", m)
    await row(one, "Coral", "del"); await edit(two, "Coral", "Coral 2"); t, m = await told(two), await saved(two); check("a_spot_changed_after_a_delete_elsewhere_comes_back", "Coral 2" in names(m) and t[-1] == ["mark", C["id"], "restore", "person"], (t, names(m)))
    await row(one, "Run out", "rdel", "route"); await row(two, "Drift", "tdel", "track"); await undo(two); await row(two, "Run back", "rdel", "route"); check("routes_and_tracks_too", await saved(two, "routes") == [] and await saved(two, "tracks") == [K], (await saved(two, "routes"), len(await saved(two, "tracks"))))
    await ctx.close()

STALE = "([k, v]) => localStorage.setItem('sfc.' + k, JSON.stringify(v))"
async def old_lists(b):   # a tab that writes a list from before: an older version of the app, or one that hadn't heard yet
    ctx = await phone(b, [A, B, C]); one, two = await tab(ctx), await tab(ctx); old = await ctx.new_page(); await old.goto(BASE + "privacy.html"); await told(one); await told(two)
    await drop(two, "Fresh", 32.651); await told(two); await old.evaluate(STALE, ["marks", [A, B, C]]); await one.wait_for_timeout(500)
    check("an_old_list_deletes_nothing", names(await saved(one)) == ["Alpha", "Bravo", "Coral", "Fresh"] == await shows(one) == await shows(two), (names(await saved(one)), await shows(one), await shows(two)))
    check("and_nothing_is_told_again", await told(one) == [] and await told(two) == [])
    await row(one, "Alpha", "del"); m = await saved(one); await old.evaluate(STALE, ["marks", [A, *m]]); await one.wait_for_timeout(500)
    check("and_brings_no_deleted_one_back", "Alpha" not in names(await saved(one)) and "Alpha" not in await shows(one) + await shows(two), (names(await saved(one)), await shows(one), await shows(two)))
    await undo(one); m = await saved(one); await old.evaluate(STALE, ["marks", [x for x in m if x["name"] != "Alpha"]]); await one.wait_for_timeout(500); check("undo_is_for_good_too", "Alpha" in names(await saved(one)) and "Alpha" in await shows(two), names(await saved(one)))
    await row(two, "Bravo", "del"); await pg_restore(one, [B]); await one.wait_for_timeout(400); await old.evaluate(STALE, ["marks", []]); await one.wait_for_timeout(500); check("so_is_a_backup", {"Alpha", "Bravo", "Coral", "Fresh"} == set(names(await saved(one))), names(await saved(one)))
    await row(two, "Coral", "del"); await one.evaluate("sfcDoor.clear()"); await two.wait_for_timeout(500); k = await one.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.gone'))")
    check("remove_from_this_phone_leaves_nothing_in_any_tab", await saved(one) == [] and await shows(one) == await shows(two) == ["No spots yet. Tap "] and k == [], (await saved(one), await shows(two), k))
    await drop(two, "After", 32.66); check("and_a_new_spot_is_the_only_one", names(await saved(one)) == ["After"], names(await saved(one))); await ctx.close()
async def pg_restore(pg, marks): await pg.evaluate("t => sfcT.imp.restore(t)", backup(marks=marks))

async def at_once(b):   # three tabs saving at the same moments: every new spot is kept, every deleted one stays away
    ctx = await phone(b, [A, B]); tabs = [await tab(ctx) for _ in range(3)]
    async def go(pg, n):
        dead = []
        for i in range(24):
            await pg.evaluate("""name => sfcT.as.mark({ name, lat: 32 + Math.random(), lon: -117 - Math.random(),
                type: 'pin', t: new Date().toISOString() })""", f"{n}{i}_")
            if i % 4 == 3:
                name = f"{n}{i - 1}_"
                await row(pg, name, "del")
                dead.append(name)
            await pg.evaluate("new Promise(r => setTimeout(r, Math.random() * 40))")
        return dead
    dead = {x for l in await asyncio.gather(*(go(q, n) for q, n in zip(tabs, "xyz"))) for x in l}
    await tabs[0].wait_for_timeout(1500)
    want = {"Alpha", "Bravo"} | {f"{n}{i}_" for n in "xyz" for i in range(24)} - dead; got = names(await saved(tabs[0])); check("three_tabs_at_once_lose_nothing", set(got) == want and len(got) == len(want) and len(dead) > 9, {"lost": sorted(want - set(got)), "back": sorted(set(got) - want), "twice": len(got) - len(set(got)), "deleted": len(dead)})
    s = [set(names(await q.evaluate("sfcDoor.list('mark')"))) for q in tabs]; check("and_all_show_the_same", s[0] == s[1] == s[2] == want, [len(x) for x in s]); await ctx.close()

async def twice(b):   # never two of the same
    ctx = await phone(b, [A, B]); pg = await tab(ctx); await row(pg, "Alpha", "del"); await pg.evaluate("e => sfcDoor.put('mark', [e])", A); await undo(pg); check("undo_after_it_came_back_adds_no_second_one", sorted(names(await saved(pg))) == ["Alpha", "Bravo"], names(await saved(pg))); await ctx.close()
    ctx = await phone(b); await ctx.grant_permissions(["geolocation"]); one = await tab(ctx)
    async def sail(k, n):
        for i in range(n): await ctx.set_geolocation({"latitude": 32.5 + k + i * .001, "longitude": -117.4, "accuracy": 5}); await one.wait_for_timeout(250)
    await sail(0, 1); await one.evaluate("document.querySelector('#btnTrack').click()"); await sail(0, 8); two = await tab(ctx); await sail(.01, 8)
    for _ in range(2): await one.evaluate("document.querySelector('#recPill').click()"); await one.wait_for_timeout(250)
    await one.wait_for_timeout(400); k = await saved(one, "tracks"); check("a_track_is_saved_once_and_whole", len(k) == 1 and len(k[0]["pts"]) >= 14, [(x["id"], len(x["pts"])) for x in k]); await ctx.close()

async def rows(b):   # the lists on screen are old: a tap still acts on the row that was tapped
    ctx = await phone(b, [A, B, C], [R, R2], [K]); pg = await tab(ctx)
    await pg.evaluate("sfcT.map.setView([32.6, -117.35], 11, { animate: false }); 0"); await pg.evaluate("sfcT.short.open({ lat: 32.65, lon: -117.31 })"); await pg.wait_for_timeout(250); await log_it(pg)
    await pg.evaluate("document.querySelector('#lfMove').hidden || document.querySelector('#lfMove').click()"); await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#lfWays button[data-way=spots]').click()"); await pg.wait_for_timeout(200)
    # Keep the original buttons, even across redraws while the other rows are deleted.
    await pg.evaluate("""() => {
      window.oldRows = ['#markList', '#routeList'].map(sel => [...document.querySelectorAll(sel+' li')]);
      window.oldMine = [...document.querySelectorAll('#lfMineL button')].find(x => x.textContent.includes('Coral'));
    }""")
    for index in (0, 1):
        for kind in (0, 1):
            await pg.evaluate("""([i,k]) => {
              const li = oldRows[k][i];
              if (!li.isConnected) document.querySelector(k ? '#routeList' : '#markList').append(li);
              li.querySelector(k ? '[data-rdel]' : '[data-del]').click();
            }""", [index, kind])
            await confirm_delete(pg)
    await pg.evaluate("oldMine.click()")
    await pg.wait_for_timeout(250)
    got = await pg.evaluate("""['marks','routes'].map(k => JSON.parse(localStorage.getItem('sfc.'+k)).map(x => x.name))""")
    check("a_tap_hits_the_row_that_was_tapped", got == [["Coral"], []], got); check("and_the_right_spot_for_a_catch", "Coral" in await pg.evaluate("document.querySelector('#logForm').innerText"), await pg.evaluate("document.querySelector('#logForm').innerText.slice(0, 300)")); await ctx.close()

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); parts = (spots, lines, full_track_tabs, full_route_tabs, catches, boat, full, full_from_before, cleared, two_tabs, asleep, old_lists, at_once, twice, rows)
        res = []
        for i in range(0, len(parts), 3): res += await asyncio.gather(*(f(b) for f in parts[i:i + 3]), return_exceptions=True)
        for f, r in zip(parts, res): check(f"{f.__name__}_ran", r is None, repr(r))
        check("no_errors", not errs, errs[:3]); await b.close()
asyncio.run(run())
print(json.dumps(dict(sorted(out.items(), key=lambda x: x[1] != "PASS")), indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
