"""Every saved spot has a permanent id, and a restored photo keeps its own (Dec 23, 2026: One paid app, criteria 20 to 22)
All names and positions here are made up.
- spots saved before ids existed get one when the app opens; nothing else about them changes, and it's the same after a reload
- the id comes from the position and the saved time, so one old backup opened on two phones gives the same ids
- every way to add a spot gives it an id: saved on the map, pasted, a GPX file, a shared link, a backup
- renaming, and Undo after a delete, keep it; a full phone still shows every spot
- backups carry it; a spot already here, by id or by position, is skipped; a bad or repeated id in a file never loses a spot
- a restored photo keeps its id, unless another catch on this phone has a photo by that name
- an id is in no shared link, no plotter file and no request

    python3 -m http.server 8796 -d web &   then   python3 tools/test_mark_ids.py http://127.0.0.1:8796/
"""
import asyncio, base64, io, json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
from PIL import Image
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
def jpeg(color):
    b = io.BytesIO(); Image.new("RGB", (80, 60), color).save(b, "JPEG"); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
OLD = [{"name": "Gull Rock", "lat": 32.7621, "lon": -117.3743, "type": "reef", "t": "2026-11-02T14:10:00.000Z", "note": "north side", "bot": ["mussels"]},
       {"name": "Same time", "lat": 32.7702, "lon": -117.4418, "type": "pin", "t": "2026-11-02T14:10:00.000Z"},
       {"name": "No time", "lat": 32.81234, "lon": -117.29876, "type": "pin"},
       {"name": "Empty time", "lat": 32.71234, "lon": -117.29876, "type": "pin", "t": ""}]
ID = re.compile(r"^m[0-9a-z]{6,20}$")
errs, sent = [], []
def backup(**k): return json.dumps({"app": "socal-fish-charts", "v": 1, "exported": "2026-12-05T20:00:00Z", "marks": [], "routes": [], "tracks": [], "log": [], "photos": {}, **k})
def catch(cid, photo): return {"id": cid, "v": 1, "t": "2026-11-30T15:20:00.000Z", "lat": 32.80111, "lon": -117.30222, "src": "gps", "species": "Calico bass", "count": 1, "kept": "released", "size": None, "bait": "", "method": "", "notes": "", "photo": photo, "cond": {}}

async def ready(pg): await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
async def page(b, marks=(), before="", hash_="#map"):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    seed = {"sfc.state": json.dumps(STATE), "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.test": "1", "sfc.marks": json.dumps(list(marks))}
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
    if before: await ctx.add_init_script(before)
    await fresh_data(ctx); pg = await ctx.new_page(); pg.set_default_timeout(8000)
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("request", lambda r: sent.append(r.url + " " + (r.post_data or "")))
    await pg.goto(BASE + "index.html" + hash_, wait_until="domcontentloaded", timeout=60000); await ready(pg)
    return ctx, pg
async def saved(pg): return await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")
async def restore(pg, text): await pg.evaluate("t => sfcT.imp.restore(t)", text); await pg.wait_for_timeout(200)
async def log(pg): return sorted(await pg.evaluate("sfcT.DB.all()"), key=lambda e: e["id"])
ids = lambda m: [x.get("id") for x in m]
bare = lambda m: [{k: v for k, v in x.items() if k != "id"} for x in m]
good = lambda m: all(isinstance(i, str) and ID.match(i) for i in ids(m)) and len(set(ids(m))) == len(m)

async def old_spots(b):
    ctx, pg = await page(b, OLD); m = await saved(pg)
    check("old_spots_get_an_id_when_the_app_opens", len(m) == 4 and good(m), m)
    check("nothing_else_about_them_changes", bare(m) == OLD, m)
    await pg.reload(); await ready(pg); check("the_same_after_a_reload", await saved(pg) == m, await saved(pg))
    ctx2, p2 = await page(b, OLD); check("the_same_on_another_phone", ids(await saved(p2)) == ids(m) and good(m), (ids(m), ids(await saved(p2)))); await ctx2.close()
    ctx3, p3 = await page(b); await restore(p3, backup(marks=OLD)); r = await saved(p3); check("the_same_from_an_old_backup", good(r) and ids(r) == ids(m), (ids(m), r)); await ctx3.close()
    # an older copy of the app, open in another tab, saves its list without ids: they come back as they were
    await pg.evaluate("m => localStorage.setItem('sfc.marks', JSON.stringify(m))", OLD); await pg.reload(); await ready(pg); check("an_older_tab_that_drops_them_changes_nothing", await saved(pg) == m, await saved(pg)); await ctx.close()
    twice = [OLD[0], dict(OLD[0], name="Its double")]; ctx, pg = await page(b, twice); m = await saved(pg); check("two_at_the_same_place_and_time_stay_two", good(m) and bare(m) == twice, m); await ctx.close()

async def every_way_in(b):
    ctx, pg = await page(b)
    await pg.evaluate("sfcT.short.open({ lat: 32.65, lon: -117.35 })"); await pg.wait_for_timeout(400); await pg.evaluate("document.querySelector('#readout .types button[data-type=fish]').click()"); await pg.wait_for_timeout(200)
    m = await saved(pg); check("saved_on_the_map", len(m) == 1 and good(m), m)
    await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.fill("#asText", "One 32.7001, -117.4001\nTwo 32.7101, -117.4101"); await pg.wait_for_timeout(150); await pg.tap("#asAdd"); await pg.wait_for_timeout(300)
    m = await saved(pg); check("pasted", len(m) == 3 and good(m), m)
    gpx = lambda t: f'<gpx version="1.1" creator="x"><wpt lat="32.72" lon="-117.42">{t}<name>Wpt</name></wpt></gpx>'
    await pg.evaluate("t => sfcT.imp.gpx(t)", gpx("<time>2025-05-01T10:00:00Z</time>")); await pg.wait_for_timeout(200); m = await saved(pg); check("a_gpx_file", len(m) == 4 and good(m), m)
    was = m
    first = m[0]["name"]; await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
    await pg.evaluate("document.querySelector('#markList li button[data-ed]').click(); document.querySelector('#markList li input').value = 'New name'; document.querySelector('#markList li button[data-ok]').click()"); m = await saved(pg)
    check("a_new_name_keeps_the_id", ids(m) == ids(was) and good(m) and m[0]["name"] == "New name" != first, m)
    await pg.evaluate("document.querySelector('#markList li button[data-del]').click()")
    await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click()
    await pg.wait_for_selector("#toast:not([hidden]) .undo")
    gone = await saved(pg)
    await pg.evaluate("document.querySelector('#toast .undo').click()")
    # Wait for Undo to persist without evaluating a script under the page CSP.
    for _ in range(80):
        m = await saved(pg)
        if len(m) == len(was): break
        await pg.wait_for_timeout(100)
    check("undo_brings_back_the_same_id", len(gone) == 3 and good(m) and ids(m) == ids(was), (gone, m)); await ctx.close()
    link = base64.urlsafe_b64encode(json.dumps({"v": 1, "s": [["Pal", 32.66, -117.36, "fish"], ["Pal 2", 32.67, -117.37, "pin"]]}).encode()).decode().rstrip("=")
    ctx, pg = await page(b, hash_="#spots=" + link)
    await pg.evaluate("document.querySelector('#siAdd').click()"); await pg.wait_for_timeout(300); m = await saved(pg); check("a_shared_link", len(m) == 2 and good(m), m); await ctx.close()

async def backups(b):
    ctx, pg = await page(b, OLD[:2]); m = await saved(pg)
    f = await pg.evaluate("""async () => { let t = null; const mk = URL.createObjectURL; URL.createObjectURL = x => { t = x; return mk(x); }; const s = navigator.canShare; Object.defineProperty(navigator, 'canShare', { value: undefined, configurable: true });
      document.querySelector('#setBackup').click(); for (let i = 0; i < 40 && !t; i++) await new Promise(r => setTimeout(r, 100)); URL.createObjectURL = mk; return t ? t.text() : null; }""")
    d = json.loads(f or "{}"); check("a_backup_carries_the_ids", good(m) and d.get("marks") == m, d.get("marks")); await ctx.close()
    # the file's own id is kept, also when it isn't the one this phone would work out (its time was lost on the way)
    own = [dict(OLD[0], id="mzzzzzz9", t="")]
    ctx, pg = await page(b); await restore(pg, backup(marks=own)); m = await saved(pg); check("the_files_own_id_is_kept", ids(m) == ["mzzzzzz9"], m)
    await restore(pg, backup(marks=own)); check("twice_adds_nothing", await saved(pg) == m, await saved(pg))
    await restore(pg, backup(marks=[dict(OLD[1], id="mzzzzzz9")])); check("one_already_here_by_id_is_skipped", await saved(pg) == m, await saved(pg))
    await restore(pg, backup(marks=[dict(OLD[0], id="maaaaaa1")])); check("one_already_here_by_position_and_name_is_skipped", await saved(pg) == m, await saved(pg)); await restore(pg, backup(marks=[dict(OLD[0], id="maaaaaa1", name="Other")])); check("another_spot_at_the_same_place_comes_in", ids(await saved(pg)) == ["mzzzzzz9", "maaaaaa1"], await saved(pg)); await ctx.close()
    bad = [dict(OLD[0], id="<img src=x onerror=boom()>"), dict(OLD[1], id=7), dict(OLD[2], id="m" + "9" * 300), dict(OLD[3], id="msame001"), {"name": "Fifth", "lat": 32.5, "lon": -117.5, "type": "pin", "t": "", "id": "msame001"}, dict(OLD[0], id="__proto__", lat=32.51)]
    ctx, pg = await page(b); await restore(pg, backup(marks=bad)); m = await saved(pg); check("a_bad_or_repeated_id_loses_no_spot", len(m) == 6 and good(m) and ids(m)[3] == "msame001", m); await ctx.close()

async def photos(b):
    red, blue, green = jpeg((200, 40, 40)), jpeg((40, 40, 200)), jpeg((40, 200, 40))
    pic = "async id => { const x = await sfcT.DB.photo(id); return x ? await new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result); f.readAsDataURL(x); }) : null; }"
    ctx, pg = await page(b); await restore(pg, backup(log=[catch("c1", "pone1"), catch("c2", None)], photos={"pone1": red})); g = await log(pg)
    check("a_restored_photo_keeps_its_id", g[0]["photo"] == "pone1" and g[1]["photo"] is None and await pg.evaluate(pic, "pone1") == red, g)
    # another catch by another name, whose photo has a name already in use here: both pictures stay
    await restore(pg, backup(log=[catch("c3", "pone1")], photos={"pone1": blue})); g = await log(pg); got = [await pg.evaluate(pic, x["photo"]) for x in g if x["photo"]]
    check("a_photo_name_in_use_never_takes_the_place_of_another", g[0]["photo"] == "pone1" and got == [red, blue], (g, [x and x[-20:] for x in got]))
    await restore(pg, backup(log=[catch("c2", "ptwo2")], photos={"ptwo2": green})); g = await log(pg); check("a_missing_photo_filled_in_keeps_its_id", g[1]["photo"] == "ptwo2" and await pg.evaluate(pic, "ptwo2") == green, g)
    await restore(pg, backup(log=[catch("c4", "../../x"), catch("c5", "p" * 300)], photos={"../../x": red, "p" * 300: red})); g = await log(pg); check("an_odd_photo_name_gets_a_plain_one", all(re.match(r"^p[0-9a-z]{6,30}$", x["photo"] or "") for x in g[3:]) and len(g) == 5, g)
    one = backup(log=[catch("c6", "pshare"), catch("c7", "pshare")], photos={"pshare": red}); await restore(pg, one); g = await log(pg); check("two_catches_with_one_photo_each_get_their_own", g[5]["photo"] == "pshare" != g[6]["photo"] and bool(g[6]["photo"]), g[5:]); await ctx.close()

async def private(b):
    ctx, pg = await page(b, OLD, before="window.__out = []; Object.defineProperty(navigator, 'share', { configurable: true, value: async o => { __out.push(JSON.stringify(o) + (o.files ? await o.files[0].text() : '')); } }); Object.defineProperty(navigator, 'canShare', { configurable: true, value: () => true });")
    m = await saved(pg); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
    for q in ("#markList li button[data-share]", "#plotGpx", "#plotKml", "#plotCsv", "#mineShare", "#mineShare"): await pg.evaluate("q => { const b = document.querySelector(q); b.disabled = false; b.click(); }", q); await pg.wait_for_timeout(250)
    o = await pg.evaluate("__out"); links = [base64.urlsafe_b64decode(x + "===").decode() for t in o for x in re.findall(r"#spots=([\w-]+)", t)]
    check("shared_and_sent_files_were_made", len(o) == 5 and len(links) == 2 and all("Gull Rock" in x for x in links), [x[:80] for x in o]); check("no_id_in_them", good(m) and not [i for i in ids(m) if any(i in t for t in o + links)], ids(m))
    check("no_id_in_a_request", good(m) and not [u for u in sent if any(i in u for i in ids(m))], ids(m)); await ctx.close()

async def full(b):   # the phone's storage is full: nothing can be written
    ctx, pg = await page(b, OLD, before="if (sessionStorage.getItem('seeded') === '1') { const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'sfc.marks' && this === localStorage) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); }; }")
    m = await saved(pg); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
    check("a_full_phone_still_shows_every_spot", bare(m) == OLD and await pg.evaluate("document.querySelectorAll('#markList li button[data-go]').length") == 4 and "Not saved" not in (await pg.text_content("#toast") or ""), (m, await pg.text_content("#toast"))); await ctx.close()

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); parts = (old_spots, every_way_in, backups, photos, private, full)
        res = []
        for i in range(0, len(parts), 3): res += await asyncio.gather(*(f(b) for f in parts[i:i + 3]), return_exceptions=True)
        for f, r in zip(parts, res): check(f"{f.__name__}_ran", r is None, repr(r))
        check("no_errors", not errs, errs[:3]); await b.close()
asyncio.run(run())
print(json.dumps(dict(sorted(out.items(), key=lambda x: x[1] != "PASS")), indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
