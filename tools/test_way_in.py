"""The one way in for spots, routes, tracks, catches, photos and the two boat settings that come from the person's other devices (Dec 23, 2026: connection points, criterion 26)
All names and positions here are made up.
- each entry gets the same checks as a restored backup; a bad one is refused with a reason and the others still go in
- adds, changes and removes are one step: all saved or none; a full phone says so and loses nothing
- the screen shows them, in every open tab, and nothing is told back as if the person had saved it
- an entry being edited waits, and the paid parts hear when the form closes; one changed here meanwhile is left alone and named
- two spots at one position settle in one step; a name being typed in another row isn't lost
- a backup file brought in quietly gives its counts, twice adds nothing, and can leave fishing groups out
- Remove from this phone empties it, in every open tab, and is never told as deletes

    python3 -m http.server 8796 -d web &   then   python3 tools/test_way_in.py http://127.0.0.1:8796/
"""
import asyncio, base64, io, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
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
def catch(cid, photo=None, **k): return {"id": cid, "v": 1, "t": "2026-11-30T15:20:00.000Z", "lat": 32.80111, "lon": -117.30222, "src": "gps", "species": "Calico bass", "count": 1, "kept": "released", "size": None, "bait": "", "method": "", "notes": "", "photo": photo, "cond": {}, **k}
def backup(**k): return json.dumps({"app": "socal-fish-charts", "v": 1, "exported": "2026-12-05T20:00:00Z", "marks": [], "routes": [], "tracks": [], "log": [], "photos": {}, **k})
errs = []
# the tab hears nothing from other tabs: how a phone's sleeping tab behaves
DEAF = "window.addEventListener('storage', e => e.stopImmediatePropagation(), true); document.addEventListener('visibilitychange', e => e.stopImmediatePropagation(), true);"
FULL = "(() => { const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (window.__full && this === localStorage && (window.__full === true || window.__full === k)) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); }; })();"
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
async def row(pg, name, b, k="mark"):   # a button in the list, on the row with that name
    await pg.evaluate("([k, n, b]) => { const li = [...document.querySelectorAll(`#${k}List li`)].find(x => x.textContent.includes(n)); li.querySelector(`button[data-${b}]`).click(); }", [k, name, b]); await pg.wait_for_timeout(120)
async def undo(pg): await pg.evaluate("document.querySelector('#toast .undo').click()"); await pg.wait_for_timeout(250)
async def drop(pg, name, lat):   # a new spot, the way the map does it
    await pg.evaluate("a => { sfcT.short.open({ lat: a, lon: -117.31 }); }", lat); await pg.wait_for_timeout(250)
    await pg.evaluate("document.querySelector('#readout .types button[data-type=fish]').click()"); await pg.wait_for_timeout(120)
    await pg.evaluate("document.querySelector('#markList li:last-child [data-ed]').click()")
    await pg.evaluate("n => { const li = document.querySelector('#markList li input').closest('li'); li.querySelector('input').value = n; li.querySelector('[data-ok]').click(); }", name); await pg.wait_for_timeout(120)
async def edit(pg, name, to=None, icon=None):
    await row(pg, name, "ed"); await finish(pg, to, icon)
async def finish(pg, to=None, icon=None):
    await pg.evaluate("([t, i]) => { const li = document.querySelector('#markList li input').closest('li'); if (t) li.querySelector('input').value = t; if (i) li.querySelector('select').value = i; li.querySelector('[data-ok]').click(); }", [to, icon]); await pg.wait_for_timeout(150)

DOOR = "([k, a, o]) => sfcDoor.put(k, a, o || {})"
async def put(pg, k, a, **o): return await pg.evaluate(DOOR, [k, a, o])
async def lst(pg, k): return await pg.evaluate("k => sfcDoor.list(k)", k)
async def got(pg, k, i): return await pg.evaluate("([k, i]) => sfcDoor.get(k, i)", [k, i])

FILL = "() => { let s = 'x'.repeat(1 << 20), cur = ''; while (s.length) { try { localStorage.setItem('sfc.zfill', cur + s); cur += s; } catch (e) { s = s.slice(0, s.length >> 1); } } }"   # not one more letter fits
clean = lambda r: (sorted(r["done"]), [x["id"] for x in r["refused"]], r["waiting"], r["changed"], r["full"])

async def reading(b):
    ctx = await phone(b, [A, B], [R], [K]); pg = await tab(ctx); await pg.evaluate("e => sfcT.DB.put(e)", catch("c1", "pone1")); check("lists", [await lst(pg, k) for k in ("mark", "route", "track")] == [[A, B], [R], [K]] and [x["id"] for x in await lst(pg, "catch")] == ["c1"], await lst(pg, "mark"))
    check("one", await got(pg, "mark", B["id"]) == B and await got(pg, "catch", "c1") == catch("c1", "pone1") and await got(pg, "mark", "mnothere0") is None and await got(pg, "catch", "nope") is None)
    await pg.evaluate("async () => { const l = await sfcDoor.list('mark'); l[0].name = 'Changed outside'; l.length = 0; const m = await sfcDoor.get('track', 'k1'); m.pts.length = 0; }"); check("they_are_copies", await lst(pg, "mark") == [A, B] and await got(pg, "track", "k1") == K)
    await pg.evaluate("localStorage.setItem('sfc.portSet', '1')"); s = await lst(pg, "setting"); check("the_two_boat_settings", [x["id"] for x in s] == ["port", "speed"] and isinstance(s[0]["v"], str) and s[1]["v"] == 20, s)
    r = await pg.evaluate("""async () => { const c = document.createElement('canvas'); c.width = c.height = 9; const p = await new Promise(r => c.toBlob(r, 'image/jpeg')); const ok = await sfcDoor.putPhoto('pone1', p), bad = await sfcDoor.putPhoto('../x', p), no = await sfcDoor.putPhoto('ptwo2', 'text'), b = await sfcDoor.photo('pone1');
      return [ok, bad, no, b instanceof Blob && b.size === p.size, await sfcDoor.photo('pnone'), await sfcDoor.count(), await sfcDoor.list('photo')]; }""")
    check("photos_and_counts", r == [True, False, False, True, None, {"mark": 2, "route": 1, "track": 1, "catch": 1, "photo": 1}, [{"id": "pone1"}]], r); check("reading_and_photos_tell_nothing", await told(pg) == [], ""); await ctx.close()

async def lists_in(b):
    ctx = await phone(b, [A, B], [R], [K]); pg, two = await tab(ctx), await tab(ctx); await told(pg); A2 = dict(A, name="Alpha 2", bot=["mussels"], note="deep side")
    r = await put(pg, "mark", [A2, C], remove=[B["id"]]); await two.wait_for_timeout(300); check("added_changed_and_removed", clean(r) == (sorted([A["id"], B["id"], C["id"]]), [], [], [], False) and await saved(pg) == [A2, C], (r, await saved(pg)))
    check("both_tabs_show_it", await shows(pg) == ["Alpha 2", "Coral"] == await shows(two), (await shows(pg), await shows(two)))
    r = [await put(pg, "route", [R2], remove=["r1"]), await put(pg, "track", [dict(K, name="Drift 2")])]; check("routes_and_tracks", await saved(pg, "routes") == [R2] and await saved(pg, "tracks") == [dict(K, name="Drift 2")] and await shows(pg, "route") == ["Run back"], (r, await saved(pg, "routes")))
    check("nothing_is_told_back", await told(pg) == [] and await told(two) == []); await edit(pg, "Coral", "Coral 2"); check("a_later_edit_is_told", await told(pg) == [["mark", C["id"], "change", "person"]])
    odd = [dict(A, id="<b>"), dict(A, id="mbadlat01", lat=99), dict(A, id="mbadlat02", lat="32"), None, 7, dict(C, id="mlongname", name="<i>" + "n" * 300, lat=32.7, extra="x" * 5000, type="nope", note="z" * 900), {"id": "mnoname01", "lat": 32.71, "lon": -117.3}]
    r = await put(pg, "mark", odd, remove=["mnothere0"]); m = {x["id"]: x for x in await saved(pg)}
    check("bad_ones_are_refused_with_a_reason", len(r["refused"]) == 5 and all(isinstance(x["why"], str) and x["why"] for x in r["refused"]) and sorted(r["done"]) == ["mlongname", "mnoname01", "mnothere0"], r)
    check("the_others_are_cleaned_like_a_backup", len(m["mlongname"]["name"]) == 80 and m["mlongname"]["type"] == "pin" and len(m["mlongname"]["note"]) == 300 and "extra" not in m["mlongname"] and m["mnoname01"]["name"] and not await pg.query_selector("#markList i:not(.ic)"), m.get("mnoname01"))
    r = [await put(pg, "route", [dict(R, id=""), dict(R, id="rshort", pts=[[1, 2]])]), await put(pg, "track", [dict(K, id="kbad", pts="x")]), await put(pg, "boat", [{"id": "x"}])]; check("so_are_routes_and_tracks", [len(x["refused"]) for x in r] == [2, 1, 1] and [x["done"] for x in r] == [[], [], []], r)
    # two devices saved the same position: the other id takes over in one step, and nothing shows twice
    D = dict(A2, id="m0000000d", name="Alpha 2, both notes"); r = await put(pg, "mark", [D], remove=[A["id"]]); m = [x for x in await saved(pg) if x["lat"] == A["lat"]]; check("two_at_one_position_settle_in_one_step", m == [D] and r["refused"] == [], (r, m)); await ctx.close()

async def meanwhile(b):
    ctx = await phone(b, [A, B, C]); pg = await tab(ctx); await told(pg); await pg.evaluate("window.__idle = []; sfcDoor.on('idle', x => __idle.push([x.kind, x.id])); 0")
    flip = {k: A[k] for k in reversed(list(A))}
    r = await put(pg, "mark", [dict(A, name="From afar"), dict(B, name="Too late"), dict(C, name="Coral afar"), mark("Delta", 32.64)], was={A["id"]: flip, B["id"]: dict(B, name="Older"), "m0000000d": None})
    check("changed_here_meanwhile_is_left_alone", clean(r) == (sorted([A["id"], C["id"], "m0000000d"]), [], [], [B["id"]], False) and names(await saved(pg)) == ["From afar", "Bravo", "Coral afar", "Delta"], (r, names(await saved(pg))))
    r = await put(pg, "mark", [mark("Delta", 32.99)], was={"m0000000d": None, B["id"]: C}, remove=[B["id"]]); check("also_when_it_wasnt_here_before_and_for_removes", r["done"] == [] and sorted(r["changed"]) == sorted(["m0000000d", B["id"]]) and len(await saved(pg)) == 4, r)
    await row(pg, "Bravo", "ed"); await pg.evaluate("document.querySelector('#markList li input').value = 'Half typed'")
    r = await put(pg, "mark", [dict(B, name="Not yet"), dict(A, name="Beside it")], remove=[]); r2 = await put(pg, "mark", [], remove=[B["id"]])
    check("the_one_being_edited_waits", r["waiting"] == [B["id"]] == r2["waiting"] and r["done"] == [A["id"]], (r, r2)); check("the_others_go_in_and_typing_goes_on", await pg.evaluate("document.querySelector('#markList li input').value") == "Half typed" and "Beside it" in names(await saved(pg)), names(await saved(pg)))
    await finish(pg); check("its_saved_and_the_paid_parts_hear_it_closed", await told(pg) == [["mark", B["id"], "change", "person"]] and await pg.evaluate("__idle") == [["mark", B["id"]]] and "Half typed" in names(await saved(pg)), (await pg.evaluate("__idle"), names(await saved(pg))))
    r = await put(pg, "mark", [dict(B, name="Now")]); check("and_then_it_goes_in", r["done"] == [B["id"]], r); await ctx.close()

async def tracks_in(b):   # tracks are in a database of their own, each saved alone
    ctx = await phone(b, [], [], [K]); one = await tab(ctx); two = await tab(ctx); await told(one); K2 = dict(K, id="k2", name="Run", start=K["start"] + 9e6); K2["start"] = int(K2["start"]); byid = lambda l: sorted(l, key=lambda x: x["id"])
    r = await put(one, "track", [K2]); await two.wait_for_timeout(500); check("a_track_goes_in_and_every_tab_shows_it", r["done"] == ["k2"] and byid(await saved(two, "tracks")) == [K, K2] and len(await shows(two, "track")) == 2, (r, await shows(two, "track")))
    r = await put(one, "track", [dict(K, pts=K["pts"][:2])] if len(K["pts"]) > 2 else [], remove=["k2"], was={"k2": K2}); await two.wait_for_timeout(500); check("and_out_again", "k2" in r["done"] and await saved(one, "tracks") == [K] and len(await shows(two, "track")) == 1, (r, await shows(two, "track")))
    long = dict(K, pts=K["pts"] + [[32.67, -117.43, 120, 1.0]], dur=120); await put(one, "track", [long]); r = await put(one, "track", [K]); check("a_longer_one_is_never_cut_short", r["done"] == [] and r["changed"] == ["k1"] and await saved(one, "tracks") == [long], r)
    r = await put(one, "track", [dict(long, name="Other")], was={"k1": K}); check("a_changed_track_is_left", r["changed"] == ["k1"] and (await got(one, "track", "k1"))["name"] == "Drift", r); check("tracks_put_in_tell_nothing", await told(one) == [])
    await one.evaluate("window.__put = sfcT.trk.db.put; sfcT.trk.db.put = l => l.some(t => t.id === 'k3') ? Promise.reject(new DOMException('full', 'QuotaExceededError')) : __put(l); window.__full = 'sfc.tracks'"); K3 = dict(K2, id="k3", start=K2["start"] + 1000)
    r = await put(one, "track", [K2, K3]); check("a_full_phone_saves_what_fits_and_says_so", r["done"] == ["k2"] and r["full"] is True and byid(await saved(one, "tracks")) == [long, K2] and len(await lst(one, "track")) == 2, r)
    ok = await one.evaluate("sfcDoor.clear()"); await two.wait_for_timeout(600); check("clear_takes_the_tracks_too", ok is True and await saved(one, "tracks") == [] and "No tracks yet" in "".join(await shows(two, "track")) and await lst(two, "track") == [], await shows(two, "track")); await ctx.close()
async def full_to_the_last(b):   # no room even for the note a delete leaves: the shorter list makes it
    ctx = await phone(b, [A, B, C]); pg = await tab(ctx); await pg.evaluate(FILL); r = await put(pg, "mark", [], remove=[B["id"]]); check("a_delete_on_a_full_phone_is_done", r["done"] == [B["id"]] and names(await saved(pg)) == ["Alpha", "Coral"], r)
    check("and_seen", await shows(pg) == ["Alpha", "Coral"] == names(await lst(pg, "mark")), await shows(pg)); await pg.evaluate("localStorage.removeItem('sfc.zfill')"); await edit(pg, "Alpha", "Alpha 2"); check("it_doesnt_come_back", names(await saved(pg)) == ["Alpha 2", "Coral"], names(await saved(pg))); await ctx.close()
async def full_phone(b):
    ctx = await phone(b, [A, B]); pg = await tab(ctx); await told(pg); await pg.evaluate("window.__full = true"); r = await put(pg, "mark", [C], remove=[A["id"]])
    check("a_full_phone_changes_nothing", clean(r) == ([], [], [], [], True) and await saved(pg) == [A, B] and await shows(pg) == ["Alpha", "Bravo"] and names(await lst(pg, "mark")) == ["Alpha", "Bravo"], (r, await shows(pg)))
    await edit(pg, "Bravo", "Bravo 2"); await pg.evaluate("window.__full = false"); r = await put(pg, "mark", [C]); check("an_edit_that_couldnt_be_saved_isnt_lost", r["done"] == [C["id"]] and await shows(pg) == ["Alpha", "Bravo 2", "Coral"] and await told(pg) == [], (r, await shows(pg)))
    await edit(pg, "Alpha", "Alpha 2"); t = await told(pg); check("and_is_told_when_it_is", sorted(t) == [["mark", A["id"], "change", "person"], ["mark", B["id"], "change", "person"]] and names(await saved(pg)) == ["Alpha 2", "Bravo 2", "Coral"], (t, names(await saved(pg))))
    await pg.evaluate("window.__p = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (v, k) { if (v && v.id === 'c2') throw new DOMException('full', 'QuotaExceededError'); return k === undefined ? __p.call(this, v) : __p.call(this, v, k); }; 0")
    r = await put(pg, "catch", [catch("c1"), catch("c2")]); check("the_log_book_too_all_or_none", r["full"] is True and r["done"] == [] and await lst(pg, "catch") == [], (r, await lst(pg, "catch"))); await ctx.close()

async def catches_in(b):
    ctx = await phone(b); pg = await tab(ctx); await told(pg); await pg.evaluate("window.__idle = []; sfcDoor.on('idle', x => __idle.push([x.kind, x.id])); 0")
    nopos = catch("c2", lat=None, lon=None, species="Halibut"); r = await put(pg, "catch", [catch("c1", "pone1", notes="x" * 3000), nopos, catch("c3", lat=200), catch("c4", t="never"), catch("c5", "../../x", size={"v": 4, "u": "lb"}, cond={"sst": {"f": 64.1}})]); l = {x["id"]: x for x in await lst(pg, "catch")}
    check("catches_go_in", sorted(r["done"]) == ["c1", "c2", "c5"] and sorted(x["id"] for x in r["refused"]) == ["c3", "c4"], r); check("cleaned_like_a_backup", l["c1"]["photo"] == "pone1" and len(l["c1"]["notes"]) == 2000 and l["c2"]["lat"] is None and l["c5"]["photo"] is None and l["c5"]["cond"] == {"sst": {"f": 64.1}} and l["c5"]["size"] == {"v": 4, "u": "lb"}, l)
    check("the_log_shows_them", "Halibut" in (await pg.evaluate("document.querySelector('#logList').textContent")), await pg.evaluate("document.querySelector('#logList').textContent.slice(0, 200)")); check("told_nothing", await told(pg) == [])
    r = await put(pg, "catch", [dict(l["c1"], species="Yellowtail")], remove=["c5"], was={"c1": l["c1"], "c5": dict(l["c5"], count=9)}); check("a_changed_one_is_left", r["done"] == ["c1"] and r["changed"] == ["c5"] and (await got(pg, "catch", "c1"))["species"] == "Yellowtail", r)
    await put(pg, "catch", [catch("c6", ["pabc"])]); check("a_photo_is_a_name_or_none", (await got(pg, "catch", "c6"))["photo"] is None); await put(pg, "catch", [], remove=["c6"])
    await pg.evaluate("sfcT.v036.edit('c1')"); await pg.wait_for_timeout(300); r = await put(pg, "catch", [dict(l["c1"], species="Halibut")], remove=["c5"]); check("one_open_in_the_form_waits", r["waiting"] == ["c1"] and r["done"] == ["c5"], r)
    await pg.evaluate("document.querySelector('#lfClose').click()"); check("closing_the_form_is_heard", await pg.evaluate("__idle") == [["catch", "c1"]], await pg.evaluate("__idle"))
    await pg.evaluate("sfcT.v036.edit('c1')"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#lfSave').click()"); await pg.wait_for_timeout(900); check("saving_it_too", (await pg.evaluate("__idle"))[1:] == [["catch", "c1"]], await pg.evaluate("__idle"))
    await pg.evaluate("sfcT.v036.edit('c1')"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#lfDelete').click()"); await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click(); await pg.wait_for_timeout(500); check("and_deleting_it", (await pg.evaluate("__idle"))[2:] == [["catch", "c1"]], await pg.evaluate("__idle"))
    rec = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.recent.catches.c1'))")
    check("missing_photo_is_not_promised", rec and rec.get("missingPhoto") == "pone1" and
          rec["item"]["photo"] is None and rec["photo"] is None and not await got(pg, "catch", "c1"))
    await undo(pg)
    restored = await got(pg, "catch", "c1")
    check("undo_without_a_dangling_photo", restored and restored["photo"] is None and restored["species"] == "Yellowtail")
    await put(pg, "catch", [catch("later", "plate1")])
    await pg.evaluate("sfcT.v036.edit('later')")
    await pg.wait_for_timeout(300)
    await pg.evaluate("document.querySelector('#lfDelete').click()")
    ask = pg.locator("#deleteAsk[open]")
    await ask.wait_for()
    await pg.evaluate("""async () => {
      const c = document.createElement('canvas');
      const blob = await new Promise(done => c.toBlob(done,'image/jpeg'));
      await sfcDoor.putPhoto('plate1',blob);
    }""")
    await ask.get_by_role("button", name="Delete", exact=True).click()
    await pg.wait_for_timeout(500)
    check("photo_arriving_during_confirmation_keeps_both", bool(await got(pg, "catch", "later")) and
          await pg.evaluate("sfcDoor.photo('plate1').then(b=>b.size>0)") and
          await pg.evaluate("!localStorage.getItem('sfc.recent.catches.later')"))
    r = await pg.evaluate("async () => { const c = document.createElement('canvas'); c.width = c.height = 9; const p = await new Promise(r => c.toBlob(r, 'image/jpeg')); await sfcDoor.putPhoto('pnine9', p); const r = await sfcDoor.put('photo', [], { remove: ['pnine9'] }); return [r.done, await sfcDoor.photo('pnine9')]; }"); check("a_photo_can_be_removed", r == [["pnine9"], None], r); await ctx.close()

async def slowly(b):   # the tracks' database takes its time to empty, and another tab looks at it before it's done
    ctx = await phone(b, [A], [], [K]); one = await tab(ctx); two = await tab(ctx); await one.evaluate("window.__wipe = sfcT.trk.db.wipe; sfcT.trk.db.wipe = async (...a) => { await new Promise(r => setTimeout(r, 900)); return __wipe.apply(sfcT.trk.db, a); }; 0")
    ok = await one.evaluate("sfcDoor.clear()"); await two.wait_for_timeout(700); check("tracks_removed_slowly_are_gone_in_the_other_tab_too", ok is True and await lst(two, "track") == [] == await saved(two, "tracks") and await lst(two, "mark") == [], (await lst(two, "track"), await saved(two, "tracks"))); await ctx.close()
async def cut_short(b):   # a catch the app was closed on before its readings came carries a mark for this phone only: it never leaves it, and what comes in doesn't end the reading
    P = {"live": True, "pend": True}; now = "new Date().toISOString()"; ctx = await phone(b); pg = await tab(ctx); await told(pg)
    raw = lambda: pg.evaluate("sfcT.DB.all().then(l => Object.fromEntries(l.map(e => [e.id, e.cond])))")
    c1, c2, c3 = (catch(i, cond=P) for i in ("c1", "c2", "c3")); await pg.evaluate("l => Promise.all(l.map(e => sfcT.DB.put(e)))", [c1, c2, c3]); out1 = dict(c1, cond={"live": True})
    check("the_mark_never_leaves_the_phone", await got(pg, "catch", "c1") == out1 and all("pend" not in x["cond"] for x in await lst(pg, "catch")), await got(pg, "catch", "c1"))
    r = await put(pg, "catch", [dict(out1, notes="typed elsewhere"), dict(c2, lat=33.1, lon=-117.5, cond={"live": True}), dict(catch("c4"), cond=P)], was={"c1": out1, "c2": dict(c2, cond={"live": True})}, remove=["c3"]); c = await raw()
    check("a_note_from_elsewhere_goes_in_and_its_still_read", "c1" in r["done"] and c["c1"] == P and (await got(pg, "catch", "c1"))["notes"] == "typed elsewhere", (r, c))
    check("one_moved_elsewhere_isnt_read_at_the_old_place", "c2" in r["done"] and c["c2"] == {"live": True}, (r, c)); check("nor_one_logged_elsewhere", c["c4"] == {"live": True}, c); check("and_one_removed_is_gone", "c3" in r["done"] and "c3" not in c, (r, c))
    # two tabs, Home's one-tap catch: added by the person, filled in by the app, taken back by the person
    await told(pg); await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#lfSpecies .lfgrp:not([data-g=recent]) button[data-s=Yellowtail]').click()")
    t = []
    for _ in range(80):
        t += await told(pg)
        if len(t) > 1: break
        await pg.wait_for_timeout(150)
    i = t[0][1] if t else ""; check("one_tap_is_told_once_and_its_readings_as_the_apps", t == [["catch", i, "add", "person"], ["catch", i, "change", "app"]], t); await pg.wait_for_timeout(900)
    await pg.evaluate("document.querySelector('#svUndo').click()"); await pg.wait_for_timeout(500); t = await told(pg); check("its_undo_is_a_delete", t == [["catch", i, "delete", "person"]], t); await ctx.close()

async def place_later(b):   # GPS answers after the catch was saved: its place is the person's own, the readings are the app's
    ctx = await phone(b); await ctx.add_init_script("(() => { const w = []; window.__gps = (a, b) => { for (const ok of w.splice(0)) ok({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() }); }; Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => ({ getCurrentPosition: ok => { w.push(ok); }, watchPosition: () => 1, clearWatch: () => {} }) }); })();")
    pg = await tab(ctx); await told(pg); await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#lfSpecies .lfgrp:not([data-g=recent]) button[data-s=Yellowtail]').click()"); await pg.wait_for_timeout(700)
    t = await told(pg); await pg.evaluate("__gps(33.29, -118.27)")
    for _ in range(80):
        t += await told(pg)
        if len(t) > 2: break
        await pg.wait_for_timeout(150)
    e = (await lst(pg, "catch"))[0]; check("a_place_that_comes_later_is_the_persons_and_the_readings_the_apps", [x[2:] for x in t] == [["add", "person"], ["change", "person"], ["change", "app"]] and e["lat"] == 33.29 and e["src"] == "gps", (t, e)); await ctx.close()

async def no_time(b):   # spots with no saved time at one position, from two phones: the id alone can't tell them apart
    old = [{k: v for k, v in dict(x, t="").items() if k != "id"} for x in (dict(A, name="Reef"), dict(A, name="Kelp"))]
    ctx = await phone(b, [old[0]]); pg = await tab(ctx); ids = [x["id"] for x in await saved(pg)]; other = dict(old[1], id=ids[0])
    await pg.evaluate("t => sfcT.imp.restore(t)", backup(marks=[other])); await pg.wait_for_timeout(300); m = await saved(pg); check("another_name_at_that_place_comes_in", names(m) == ["Reef", "Kelp"] and len({x["id"] for x in m}) == 2 and m[0]["id"] == ids[0], m)
    await pg.evaluate("t => sfcT.imp.restore(t)", backup(marks=[other])); await pg.wait_for_timeout(300); check("but_only_once", names(await saved(pg)) == ["Reef", "Kelp"], names(await saved(pg)))
    r = await put(pg, "catch", [catch("c9", cond={"sst": {"src": "l4"}, "cur": {"word": "Slow"}, "waves": {"at": "x"}, "moon": {"name": "Full moon", "lit": 99}})]); c = (await got(pg, "catch", "c9"))["cond"]
    await pg.evaluate("document.querySelector('.tabs [data-tab=log]').click()"); await pg.wait_for_timeout(600); check("a_reading_without_its_number_is_left_out", r["done"] == ["c9"] and c == {"moon": {"name": "Full moon", "lit": 99}} and "Calico bass" in await pg.evaluate("document.querySelector('#logList').innerText"), c); await ctx.close()

async def harbors_later(b):   # the harbor list comes after the paid parts are ready: nobody hears of a port that nobody picked, or that isn't known yet
    ctx = await phone(b); gate = asyncio.Event()
    async def hold(route): await gate.wait(); await route.fallback()
    await ctx.route("**/data/spots.json*", hold); pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e))); await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_function("() => (window.sfcDoor && sfcDoor.v)"); await pg.wait_for_timeout(500)
    await pg.evaluate("window.__idle = []; sfcDoor.on('idle', x => __idle.push([x.kind, x.id])); 0"); r = await put(pg, "setting", [{"id": "port", "v": "Ventura Harbor"}, {"id": "speed", "v": 23}]); l = await lst(pg, "setting"); check("before_the_harbors_a_port_waits", r["waiting"] == ["port"] and r["done"] == ["speed"] and r["refused"] == [] and l == [{"id": "speed", "v": 23}], (r, l))
    gate.set(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(400); check("and_the_paid_parts_hear_when_to_ask_again", ["setting", "port"] in await pg.evaluate("__idle"), await pg.evaluate("__idle"))
    check("a_port_nobody_picked_isnt_listed", await lst(pg, "setting") == [{"id": "speed", "v": 23}], await lst(pg, "setting")); n = await pg.evaluate("document.querySelector('#port').options[3].textContent"); r = await put(pg, "setting", [{"id": "port", "v": n}, {"id": "speed", "v": 24.26}])
    check("one_put_in_is", sorted(r["done"]) == ["port", "speed"] and await lst(pg, "setting") == [{"id": "port", "v": n}, {"id": "speed", "v": 24.3}] and await pg.evaluate("localStorage.getItem('sfc.portSet')") == "1", (r, await lst(pg, "setting"))); await ctx.close()

async def two_open(b):   # port and speed changed in one tab stay changed when another one saves a switch
    ctx = await phone(b); await ctx.add_init_script("localStorage.setItem('sfc.portSet', '1')"); one = await tab(ctx); two = await tab(ctx, deaf=True); three = await tab(ctx); n = await one.evaluate("document.querySelector('#port').options[3].textContent"); [await told(x) for x in (one, two, three)]
    r = await put(one, "setting", [{"id": "port", "v": n}, {"id": "speed", "v": 31}]); await three.wait_for_timeout(500); check("another_tab_takes_them_in", [x["v"] for x in await lst(three, "setting")] == [n, 31] and await three.evaluate("document.querySelector('#port').selectedOptions[0].textContent") == n, (r, await lst(three, "setting")))
    await two.evaluate("document.querySelector('#lFm').click()"); await two.wait_for_timeout(400); s = await two.evaluate("JSON.parse(localStorage.getItem('sfc.state'))"); check("one_that_heard_nothing_doesnt_undo_them", s["speed"] == 31 and [x["v"] for x in await lst(two, "setting")] == [n, 31] and [x["v"] for x in await lst(one, "setting")] == [n, 31], (s["speed"], await lst(two, "setting")))
    check("and_nobody_tells_it_as_new", [await told(x) for x in (one, two, three)] == [[], [], []])
    K2, K3 = dict(K, id="k2", start=K["start"] + 9e6), dict(K, id="k3", start=K["start"] + 18e6); await put(one, "track", [K, K2, K3]); t = await one.evaluate("Promise.all([sfcDoor.put('track', [], { remove: ['k1', 'k2'] }), sfcDoor.put('track', [], { remove: ['k2'] })]).then(() => sfcT.tracksNow.map(t => t.id))"); check("two_removes_at_once_take_only_their_own", t == ["k3"], t); await ctx.close()

async def odd_boat(b):   # a port number from a longer harbor list is put right and stays right; a new speed in one tab leaves the other one's trip plan and port alone
    ctx = await phone(b, port=40); await ctx.add_init_script("localStorage.setItem('sfc.portSet', '1')"); pg = await tab(ctx); await pg.evaluate("document.querySelector('#lFm').click()"); await pg.wait_for_timeout(300); r = await pg.evaluate("[document.querySelector('#port').value, JSON.parse(localStorage.getItem('sfc.state')).port]"); check("a_port_that_isnt_there_is_put_right", r == ["0", 0], r); await ctx.close()
    ctx = await phone(b); await ctx.add_init_script("localStorage.setItem('sfc.portSet', '1')"); one, two = await tab(ctx), await tab(ctx); n = []; two.on("request", lambda r: n.append(r.url) if "tidesandcurrents" in r.url or "weather.gov" in r.url else None); await two.evaluate("window.__sel = document.querySelector('#planPort').value; const o = document.querySelector('#toast'); o.textContent = ''; 0")
    await put(one, "setting", [{"id": "speed", "v": 27}]); await two.wait_for_timeout(700); check("a_new_speed_asks_for_no_new_tides", [x["v"] for x in await lst(two, "setting")][-1] == 27 and n == [], n); await ctx.close()

async def boat_in(b):
    ctx = await phone(b); pg = await tab(ctx); await told(pg); ports = await pg.evaluate("[...document.querySelector('#port').options].map(o => [o.value, o.textContent])"); i, n = ports[3]
    r = await put(pg, "setting", [{"id": "port", "v": n}, {"id": "speed", "v": 27.5}, {"id": "screen", "v": "night"}]); await pg.wait_for_timeout(300)
    check("home_port_and_speed_go_in", sorted(r["done"]) == ["port", "speed"] and [x["id"] for x in r["refused"]] == ["screen"] and await pg.evaluate("[document.querySelector('#port').value, JSON.parse(localStorage.getItem('sfc.state')).speed]") == [i, 27.5] and [x["v"] for x in await lst(pg, "setting")] == [n, 27.5], (r, await lst(pg, "setting")))
    check("and_are_not_told_back", await told(pg) == []); r = await put(pg, "setting", [{"id": "port", "v": "Atlantis"}, {"id": "speed", "v": 900}]); check("nonsense_is_refused", r["done"] == [] and len(r["refused"]) == 2 and (await lst(pg, "setting"))[0]["v"] == n, r)
    r = await put(pg, "setting", [{"id": "speed", "v": 12}], was={"speed": {"id": "speed", "v": 20}}); check("changed_here_meanwhile", r["changed"] == ["speed"] and r["done"] == [], r); await ctx.close()

G = {"i": "A" * 22, "k": "B" * 43, "n": "Dock talk", "at": 1764950000000, "own": True}
async def bring_in(b):
    ctx = await phone(b, [A]); pg = await tab(ctx); await told(pg); f = backup(marks=[A, B, {"lat": "bad"}], routes=[R], tracks=[K], log=[catch("c1", "pone1"), catch("c2", "pgone1")], photos={"pone1": jpeg((9, 90, 9))}, groups=[G], me="Someone")
    go = "async ([t, o]) => { document.querySelector('#toast').textContent = ''; try { return await sfcDoor.restore(new File([t], 'b.json'), o); } catch (e) { return 'refused: ' + e.message; } }"
    r = await pg.evaluate(go, [f, {"groups": False}]); check("a_backup_brought_in_gives_its_counts", r == {"added": {"mark": 1, "route": 1, "track": 1, "catch": 2, "photo": 1}, "same": {"mark": 1, "route": 0, "track": 0, "catch": 0, "photo": 0}, "failed": {"mark": 1, "route": 0, "track": 0, "catch": 0, "photo": 1}, "groups": 1, "full": False}, r)
    check("quietly_and_without_its_groups", not (await pg.text_content("#toast") or "").strip() and "Dock talk" not in (await pg.evaluate("localStorage.getItem('sfc.crews') || ''")), (await pg.text_content("#toast"), await pg.evaluate("localStorage.getItem('sfc.crews')")))
    t = await told(pg); check("and_told_as_restored", len(t) == 6 and all(x[2:] == ["restore", "person"] for x in t), t); r = await pg.evaluate(go, [f, {"groups": False}]); check("twice_adds_nothing", r["added"] == dict.fromkeys(r["added"], 0) and r["same"] == {"mark": 2, "route": 1, "track": 1, "catch": 2, "photo": 1}, r)
    r = [await pg.evaluate(go, [x, {}]) for x in ("not json", '{"app": "other"}')]; check("another_file_is_refused_in_words", all(x.startswith("refused: That isn") for x in r), r)
    await pg.evaluate("window.__full = 'sfc.marks'"); r = await pg.evaluate(go, [backup(marks=[C]), {}]); check("a_full_phone_is_named", r["full"] is True and r["failed"]["mark"] == 1 and r["added"]["mark"] == 0, r)
    check("what_wasnt_saved_isnt_shown", C["name"] not in await shows(pg) and not [x for x in await lst(pg, "mark") if x["id"] == C["id"]], await shows(pg)); await pg.evaluate("document.querySelector('#toast').textContent = ''"); await pg.evaluate("t => sfcT.imp.restore(t)", backup(marks=[C])); await pg.wait_for_timeout(300); t = await pg.evaluate("document.querySelector('#toast').textContent"); check("restore_a_backup_says_so_too", "storage" in t and "1 mark" in t and "Restored" not in t and C["name"] not in await shows(pg), t)
    await pg.evaluate("window.__full = false"); r = await pg.evaluate(go, [backup(marks=[C]), {}]); check("the_same_file_works_once_there_is_room", r["added"]["mark"] == 1 and r["same"]["mark"] == 0 and C["name"] in await shows(pg) and C["id"] in [x["id"] for x in await saved(pg)], r)
    r = await pg.evaluate(go, [f, {}]); check("groups_come_when_asked", r["groups"] == 1 and "Dock talk" in (await pg.evaluate("localStorage.getItem('sfc.crews') || ''")), r); await ctx.close()

async def emptied(b):
    ctx = await phone(b, [A, B], [R], [K]); pg, two = await tab(ctx), await tab(ctx); await pg.evaluate("t => sfcT.imp.restore(t)", backup(log=[catch("c1", "pone1")], photos={"pone1": jpeg((9, 9, 9))})); await told(pg); await told(two)
    ok = await pg.evaluate("sfcDoor.clear()"); await two.wait_for_timeout(300); n = await pg.evaluate("sfcDoor.count()"); check("it_empties_the_phone", ok is True and n == dict.fromkeys(("mark", "route", "track", "catch", "photo"), 0) and await saved(pg) == [], (ok, n)); check("and_every_tab", "No spots yet" in await two.inner_text("#markList") and "No spots yet" in await pg.inner_text("#markList"), await two.inner_text("#markList"))
    check("and_is_never_a_delete", await told(pg) == [] and await told(two) == []); await drop(two, "After", 32.7); t = await told(two); check("nothing_comes_back_with_the_next_save", names(await saved(two)) == ["After"] and {x[1] for x in t} == {(await saved(two))[0]["id"]}, (names(await saved(two)), t)); await ctx.close()

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); parts = (reading, lists_in, meanwhile, tracks_in, full_phone, full_to_the_last, catches_in, boat_in, bring_in, emptied, slowly, cut_short, place_later, no_time, harbors_later, two_open, odd_boat)
        res = []
        for i in range(0, len(parts), 3): res += await asyncio.gather(*(f(b) for f in parts[i:i + 3]), return_exceptions=True)
        for f, r in zip(parts, res): check(f"{f.__name__}_ran", r is None, repr(r))
        check("no_errors", not errs, errs[:3]); await b.close()
asyncio.run(run())
print(json.dumps(dict(sorted(out.items(), key=lambda x: x[1] != "PASS")), indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
