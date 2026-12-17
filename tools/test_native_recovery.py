"""iPhone app, after iOS clears the app's web storage: what the copy saved inside the app brings back, and what it must not.
Same stand-in for Capacitor's native bridge as tools/test_native_sim.py (the "files inside the app" live in this script).
Everything is done through the app's own buttons; nothing is reached inside the page.

1. Everything is lost (spots, catch log, photos and the spot guard), the network is slow (today's data takes 6 seconds), and
   the fisherman saves a new spot before the data has loaded, so before the saved copy is looked at. The new spot stays, and
   the old spots, the catch and its photo all come back in the same launch, then the saved copy holds all of it. (GPS r10.)
2. Every spot is deleted and the app is closed before the saved copy is rewritten (it still lists them). iOS then clears
   localStorage and the catch log but leaves the spot guard, and the app is opened 68 seconds later. The deleted spots stay
   deleted, the catch log and photo still come back, the saved copy is rewritten without the spots, a second restart changes
   nothing, and restoring a backup file by hand still brings its spots in.
   The 68 seconds are made by moving both time stamps the app compares (the guard's receipt and the saved copy's "exported")
   68 seconds into the past, which is the same as the phone's clock moving forward, without the wait.
3. Everything is lost and the network is slow, as in 1, but the spot saved before the data loaded is deleted again before it
   loads, so the list is empty once more. That is not "every spot deleted": the old spots were never in this list. iOS clears
   the web storage again (the spot guard stays) and the app is opened 68 seconds later: the old spots, the catch and its
   photo all come back, and the saved copy still holds them. (GPS r11; before it the old spots were dropped for good.)
4. Nothing is lost and the network is slow. Both spots are deleted before the data has loaded and the app is closed at once
   (the saved copy still lists them). iOS clears the web storage (the spot guard stays), opened 68 seconds later: the spots
   stay deleted, as in 2, however early in the launch they were deleted. The catch and its photo come back.
   3 and 4 together: only a list begun after a loss may be topped up from the saved copy; a deletion of spots that were
   really there holds.
5. The loss as in 2 (the spot guard stays, 68 seconds on), three times over on one phone, once adding with Save a spot and
   once with Add spots (typed or pasted). After the first loss a spot is added before today's data has loaded: it stays, the
   old spots, the catch and its photo come back in the same launch, and nothing is said about another window. After the
   second a spot is added and deleted again before the data has loaded and the app is closed at once; iOS clears the web
   storage a third time: every spot the saved copy holds comes back, as in 3. (GPS r12; before it a spot guard left from
   before the loss blocked the first, and the second dropped every spot for good.)
6. After a loss (the spot guard stays), a backup file is restored by hand before today's data has loaded, every spot is then
   deleted and the app closed at once. Opened 68 seconds later, with the web storage as it was left (the empty list is still
   there) or cleared once more (no list at all):
   the file held every spot of the saved copy (in another order, with other details): the spots stay deleted, both ways;
   the file held one of the two: deleting that one is not deleting the other, so the saved copy's spots come back, both ways.
   (GPS r12; before it the whole file's deleted spots came back when the empty list was still there, and deleting the one
   spot of the smaller file dropped the other for good when it wasn't.)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_native_recovery.py http://127.0.0.1:8796/
"""
import asyncio, base64, datetime as dt, io, json, sys, tempfile
from pathlib import Path
from playwright.async_api import async_playwright
from PIL import Image

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
WEB = Path(__file__).resolve().parent.parent / "web"
SITE = "https://kylenelson-git.github.io/socal-fish-charts/"
COPY = "DATA:mine/backup.json"
OLD_SPOTS = ["Rock pile", "Secret kelp edge"]
ALL = {"marks": OLD_SPOTS, "log": ["Calico bass"], "photos_kept": True}
NO_SPOTS = {"marks": [], "log": ["Calico bass"], "photos_kept": True}
CHROME = "/usr/bin/google-chrome"   # the gate's browser; where it isn't installed (a Windows or Mac desk), Playwright's own Chromium

def tiny_jpeg():
    b = io.BytesIO(); Image.new("RGB", (64, 48), (30, 120, 200)).save(b, "JPEG"); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

BACKUP = {"app": "socal-fish-charts", "v": 1, "exported": "2026-12-01T18:00:00Z",
          "marks": [{"name": "Secret kelp edge", "lat": 32.81234, "lon": -117.29876, "type": "pin"}, {"name": "Rock pile", "lat": 32.74321, "lon": -117.30987, "type": "pin"}],
          "routes": [], "tracks": [],
          "log": [{"id": "c1", "v": 1, "t": "2026-11-30T15:20:00Z", "lat": 32.80111, "lon": -117.30222, "species": "Calico bass", "count": 2, "kept": "released", "photo": "p1", "cond": {}}],
          "photos": {"p1": tiny_jpeg()}}
# the fisherman's own backup file with the same two spots: the other way round, one saved by GPS with a note (so no two lists of them read the same)
FULL = dict(BACKUP, marks=[{"type": "pin", "note": "low tide only", "lon": -117.30987, "lat": 32.74321, "src": "gps", "name": "Rock pile"}, {"type": "pin", "lon": -117.29876, "lat": 32.81234, "name": "Secret kelp edge"}])
PART = dict(BACKUP, marks=[{"name": "Rock pile", "lat": 32.74321, "lon": -117.30987, "type": "pin"}])   # an older backup file: one of the two spots

def wipe(names):   # iOS clearing the app's website storage: localStorage and the named databases
    return "() => { localStorage.clear(); return Promise.all(%s.map(n => new Promise(r => { const q = indexedDB.deleteDatabase(n); q.onsuccess = q.onerror = q.onblocked = () => r(); }))); }" % json.dumps(names)
LOG = """() => new Promise(r => { const q = indexedDB.open('sfc'); q.onerror = () => r(null);
  q.onsuccess = () => { const db = q.result; if (!db.objectStoreNames.contains('log')) { db.close(); r([]); return; }
    const tx = db.transaction(['log', 'photos']), g = tx.objectStore('log').getAll();
    g.onsuccess = () => { const out = []; let left = g.result.length; if (!left) { db.close(); r(out); return; }
      g.result.forEach(e => { const done = has => { out.push([e.species, has]); if (!--left) { db.close(); r(out); } };
        if (!e.photo) { done(false); return; } const p = tx.objectStore('photos').get(e.photo); p.onsuccess = () => done(!!p.result); p.onerror = () => done(false); }); }; }; })"""
GUARD = """ms => new Promise(r => { const q = indexedDB.open('sfc-spot-guard'); q.onerror = () => r(null);
  q.onsuccess = () => { const db = q.result; if (!db.objectStoreNames.contains('guard')) { db.close(); r(null); return; }
    const tx = db.transaction('guard', 'readwrite'), g = tx.objectStore('guard'), rd = g.get('last'); let had = null;
    rd.onsuccess = () => { had = rd.result ? rd.result.time : null; if (rd.result && ms) g.put({ ...rd.result, time: rd.result.time - ms }, 'last'); };
    tx.oncomplete = () => { db.close(); r(had); }; }; })"""   # the guard's receipt: its time, moved ms into the past when ms is given
MARKS = "JSON.parse(localStorage.getItem('sfc.marks') || '[]').map(m => m.name)"

async def run():
    out, fails, errs = {}, [], []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)

    async def app(browser):   # one phone: its own web storage, its own files inside the app
        files, slow = {}, {"s": 0}
        async def native(plugin, method, opts):   # the stand-in for the iPhone side of Capacitor
            if plugin == "Filesystem":
                key = f"{opts.get('directory', '')}:{opts.get('path', '')}"
                if method == "writeFile": files[key] = opts["data"]; return {"uri": "file:///mock/" + key}
                if method == "readFile":
                    if key in files: return {"data": files[key]}
                    raise Exception("File does not exist.")
                if method == "readdir":
                    pre = key.rstrip("/") + "/"; names = sorted({k[len(pre):].split("/")[0] for k in files if k.startswith(pre)})
                    if not names: raise Exception("Folder does not exist.")
                    return {"files": [{"name": n, "type": "file"} for n in names]}
                if method == "deleteFile":
                    if key not in files: raise Exception("File does not exist.")
                    files.pop(key); return {}
                if method == "rename":
                    src, dst = f"{opts['directory']}:{opts['from']}", f"{opts['toDirectory']}:{opts['to']}"
                    if src not in files: raise Exception("File does not exist.")
                    files[dst] = files.pop(src); return {}
            if plugin in ("StatusBar", "Share", "Browser"): return {}
            if plugin == "Geolocation":
                if method == "getCurrentPosition": return {"timestamp": 0, "coords": {"latitude": 32.6712, "longitude": -117.2455, "accuracy": 8}}
                if method in ("watchPosition", "clearWatch"): return {}
            raise Exception(f"{plugin}.{method} is not implemented")
        ctx = await browser.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                        timezone_id="America/Los_Angeles")
        await ctx.expose_function("__native", native)
        await ctx.add_init_script("""window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios',
            nativePromise: (p, m, o) => window.__native(p, m, o || {}),
            nativeCallback: (p, m, o, cb) => { const id = String(Math.floor(Math.random() * 1e8)); window.__native(p, m, o || {}); return id; } };
          // every message the app shows, in order (a later one replaces an earlier one on screen)
          new MutationObserver(() => { const t = document.querySelector('#toast'), all = window.__toasts = window.__toasts || [];
            if (t && !t.hidden && t.textContent && all[all.length - 1] !== t.textContent) all.push(t.textContent); }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });""")
        async def other(route):   # nothing leaves this computer: map tiles and outside services are "down"
            if route.request.url.startswith(BASE): await route.continue_()
            else: await route.abort()
        async def live(route):   # the live site, answered from this checkout's web/ folder; today's data can be made slow
            rel = route.request.url.split(SITE, 1)[1].split("?")[0]; f = WEB / rel
            if rel == "data/app.json" and slow["s"]: await asyncio.sleep(slow["s"])
            try:
                if f.is_file(): await route.fulfill(path=str(f), headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})
                else: await route.fulfill(status=404, body="not found", headers={"Access-Control-Allow-Origin": "*"})
            except Exception: pass   # the page moved on while the slow answer waited
        await ctx.route("**/*", other)
        await ctx.route(SITE + "**", live)
        pg = await ctx.new_page(); pg.set_default_timeout(25000)
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.type + ": " + m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)

        class A: pass
        a = A(); a.pg, a.files, a.slow, a.ctx = pg, files, slow, ctx
        def copy():   # the saved copy inside the app, as the names in it
            d = json.loads(files.get(COPY) or "{}"); ids = [e.get("photo") for e in d.get("log", []) if e.get("photo")]
            return {"marks": sorted(m["name"] for m in d.get("marks", [])), "log": [e.get("species") for e in d.get("log", [])],
                    "photos_kept": bool(ids) and all(str(files.get(f"DATA:mine/photos/{i}.txt", "")).startswith("data:image/") for i in ids)}
        async def until(fn, ms=20000):
            for _ in range(ms // 250):
                v = fn(); v = await v if asyncio.iscoroutine(v) else v
                if v: return v
                await pg.wait_for_timeout(250)
            return False
        async def open_(wait=True):
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded")
            if wait: await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        async def close():   # the app is closed (the page goes away at once, as when iOS ends the app)
            await pg.goto(BASE + "icons/icon-192.png")
        async def restore_by_hand(data=BACKUP):   # Settings > Restore, with the backup file
            bk = Path(tempfile.mkdtemp()) / "backup.json"; bk.write_text(json.dumps(data))
            await pg.click("#btnSet"); await pg.wait_for_timeout(300)
            async with pg.expect_file_chooser() as fc:
                await pg.click("#setRestore")
            await (await fc.value).set_files(str(bk))
            return await until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.startsWith('Restored'))"))
        async def seed():   # a phone with two spots, a catch and its photo, all in the saved copy
            await open_(); await pg.wait_for_timeout(2500)
            await restore_by_hand()
            return await until(lambda: copy() == {"marks": OLD_SPOTS, "log": ["Calico bass"], "photos_kept": True})
        async def open_slow(s=6):   # opened on a slow network: the app's code has run, today's data hasn't arrived
            slow["s"] = s; await open_(wait=False)
            await pg.wait_for_function("() => window.SFCN && window.SFCN.on && document.querySelector('#sfType button')", timeout=20000)
        async def delete_all(n):   # the X beside each spot, one at a time
            for left in range(n - 1, -1, -1):
                await pg.evaluate("document.querySelector('#markList [data-del=\"0\"]').click()")
                await pg.wait_for_function(f"() => document.querySelectorAll('#markList [data-del]').length === {left} && localStorage.getItem('sfc.marks') !== null && JSON.parse(localStorage.getItem('sfc.marks')).length === {left}", timeout=8000)
        async def save_spot(name):   # Save a spot, at the phone's GPS position
            await pg.evaluate("document.querySelector('#btnSpot').click()")
            await pg.wait_for_function("() => !document.querySelector('#spotForm').hidden && document.querySelector('#sfGPS').textContent === 'Use GPS'", timeout=12000)   # the GPS answer is in
            await pg.fill("#sfName", name)
            await pg.evaluate("document.querySelector('#sfSave').click()")
        async def paste_spot(name):   # My spots > Add spots, typed or pasted
            await pg.evaluate("document.querySelector('#mineAdd').click()")
            await pg.wait_for_function("() => !document.querySelector('#addSpots').hidden", timeout=8000)
            await pg.fill("#asText", f"{name} 32 40.270 N 117 14.730 W")
            await pg.evaluate("document.querySelector('#asAdd').click()")
        async def lose_again(cleared=True):   # closed; iOS clears localStorage and the catch log, the spot guard stays; 68 seconds pass (see 2 above). cleared=False: only closed, and the 68 seconds
            await close()
            if cleared: await pg.evaluate(wipe(["sfc", "sfc-native"]))
            receipt = await pg.evaluate(GUARD, 68000)
            d = json.loads(files[COPY]); t = dt.datetime.fromisoformat(d["exported"].replace("Z", "+00:00")) - dt.timedelta(seconds=68)
            d["exported"] = t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"; files[COPY] = json.dumps(d)
            slow["s"] = 0
            return receipt
        a.copy, a.until, a.open, a.close, a.restore_by_hand, a.seed = copy, until, open_, close, restore_by_hand, seed
        a.open_slow, a.delete_all, a.lose_again, a.save_spot, a.paste_spot = open_slow, delete_all, lose_again, save_spot, paste_spot
        a.marks = lambda: pg.evaluate(MARKS)
        a.log = lambda: pg.evaluate(LOG)
        a.toasts = lambda: pg.evaluate("window.__toasts || []")
        return a

    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"], **({"executable_path": CHROME} if Path(CHROME).is_file() else {}))

        # 1. everything lost, slow network, a spot saved before today's data (and so the saved copy) is looked at
        a = await app(b); pg = a.pg
        check("quick_setup_saved_copy", await a.seed(), a.copy())
        await a.close()
        await pg.evaluate(wipe(["sfc", "sfc-native", "sfc-spot-guard"]))
        a.slow["s"] = 6
        await a.open(wait=False)
        await pg.wait_for_function("() => window.SFCN && window.SFCN.on && document.querySelector('#sfType button')", timeout=20000)   # the app's code has run; its data hasn't arrived
        await pg.evaluate("document.querySelector('#btnSpot').click()")
        await pg.wait_for_function("() => !document.querySelector('#spotForm').hidden && document.querySelector('#sfGPS').textContent === 'Use GPS'", timeout=12000)   # the GPS answer is in
        await pg.fill("#sfName", "Quick drop")
        await pg.evaluate("document.querySelector('#sfSave').click()")
        saved = await a.until(lambda: pg.evaluate(f"{MARKS}.includes('Quick drop')"), 5000)
        early = await pg.evaluate("document.body.dataset.ready !== '1'")
        at_save = await a.marks()
        check("quick_saved_before_data_loaded", saved and early and at_save == ["Quick drop"], (saved, early, at_save))
        await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        back = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('came back'))"))
        await pg.wait_for_timeout(1000)
        marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
        out["quick_marks"], out["quick_log"], out["quick_toasts"] = marks, log, toasts
        check("quick_new_spot_kept", "Quick drop" in marks, marks)
        check("quick_old_spots_back", back and sorted(marks) == sorted(OLD_SPOTS + ["Quick drop"]), (back, marks, toasts))
        check("quick_catch_and_photo_back", log == [["Calico bass", True]], log)
        check("quick_no_blocked_message", not any("another window" in t or "Couldn" in t for t in toasts), toasts)
        shown = await pg.evaluate("[...document.querySelectorAll('#markList li .t')].map(e => e.firstChild.textContent)")
        check("quick_list_shows_all", sorted(shown) == sorted(OLD_SPOTS + ["Quick drop"]), shown)
        want = {"marks": sorted(OLD_SPOTS + ["Quick drop"]), "log": ["Calico bass"], "photos_kept": True}
        check("quick_saved_copy_has_all", await a.until(lambda: a.copy() == want, 12000), a.copy())
        check("quick_saved_copy_marker", bool(await pg.evaluate("localStorage.getItem('sfc.mirrorT')")))
        await a.ctx.close()

        # 2. every spot deleted, closed before the saved copy is rewritten, web storage cleared (guard kept), opened 68 s later
        a = await app(b); pg = a.pg
        check("delete_setup_saved_copy", await a.seed(), a.copy())
        for left in (1, 0):   # the X beside each spot, one at a time
            await pg.evaluate("document.querySelector('#markList [data-del=\"0\"]').click()")
            await pg.wait_for_function(f"() => document.querySelectorAll('#markList [data-del]').length === {left} && localStorage.getItem('sfc.marks') !== null && JSON.parse(localStorage.getItem('sfc.marks')).length === {left}", timeout=8000)
        await a.close()
        check("delete_closed_before_copy_rewritten", a.copy()["marks"] == OLD_SPOTS, a.copy())
        await pg.evaluate(wipe(["sfc", "sfc-native"]))
        receipt = await pg.evaluate(GUARD, 68000)   # 68 seconds pass: the receipt and the copy's date both move back
        d = json.loads(a.files[COPY]); t = dt.datetime.fromisoformat(d["exported"].replace("Z", "+00:00")) - dt.timedelta(seconds=68)
        d["exported"] = t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"; a.files[COPY] = json.dumps(d)
        check("delete_guard_kept", bool(receipt), receipt)
        await a.open()
        skipped = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('Skipped spots deleted'))"))
        await pg.wait_for_timeout(1000)
        marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
        out["delete_marks"], out["delete_log"], out["delete_toasts"] = marks, log, toasts
        check("deleted_spots_stay_deleted", marks == [] and await pg.locator("#markList [data-del]").count() == 0, marks)
        check("delete_says_skipped", bool(skipped) and not any("came back" in t for t in toasts), toasts)
        check("delete_catch_and_photo_back", log == [["Calico bass", True]], log)
        check("delete_saved_copy_rewritten", await a.until(lambda: a.copy() == {"marks": [], "log": ["Calico bass"], "photos_kept": True}, 12000), a.copy())
        await a.close(); await a.open(); await pg.wait_for_timeout(3000)   # one more restart: nothing comes back, nothing is said
        marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
        check("delete_still_deleted_next_start", marks == [] and log == [["Calico bass", True]] and not any("came back" in t or "Skipped" in t for t in toasts), (marks, log, toasts))
        await a.restore_by_hand(); await pg.wait_for_timeout(500)   # the fisherman's own backup file is still taken whole
        marks = await a.marks(); out["delete_then_restore_by_hand"] = marks
        check("restore_by_hand_still_works", sorted(marks) == OLD_SPOTS, marks)
        check("restore_by_hand_reaches_saved_copy", await a.until(lambda: a.copy()["marks"] == OLD_SPOTS, 12000), a.copy())
        await a.ctx.close()

        # 3. everything lost, slow network, a spot saved and deleted again before today's data (and so the saved copy) is looked at
        a = await app(b); pg = a.pg
        check("temp_setup_saved_copy", await a.seed(), a.copy())
        await a.close()
        await pg.evaluate(wipe(["sfc", "sfc-native", "sfc-spot-guard"]))
        await a.open_slow()
        await pg.evaluate("document.querySelector('#btnSpot').click()")
        await pg.wait_for_function("() => !document.querySelector('#spotForm').hidden && document.querySelector('#sfGPS').textContent === 'Use GPS'", timeout=12000)
        await pg.fill("#sfName", "Just testing")
        await pg.evaluate("document.querySelector('#sfSave').click()")
        saved = await a.until(lambda: pg.evaluate(f"{MARKS}.includes('Just testing')"), 5000)
        at_save = await a.marks()
        await a.delete_all(1)
        early = await pg.evaluate("document.body.dataset.ready !== '1'")
        check("temp_saved_and_deleted_before_data_loaded", saved and early and at_save == ["Just testing"] and await a.marks() == [], (saved, early, at_save))
        await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(4000)   # the saved copy has been looked at; whatever this launch does with it, it isn't lost
        out["temp_same_launch"] = {"marks": await a.marks(), "log": await a.log(), "toasts": await a.toasts()}   # for the record, not checked
        check("temp_saved_copy_kept", a.copy() == ALL, a.copy())
        check("temp_guard_kept", bool(await a.lose_again()))
        await a.open()
        back = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('came back'))"))
        await pg.wait_for_timeout(1000)
        marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
        out["temp_marks"], out["temp_log"], out["temp_toasts"] = marks, log, toasts
        check("temp_old_spots_back", bool(back) and sorted(marks) == OLD_SPOTS, (back, marks, toasts))
        check("temp_not_taken_for_a_deletion", not any("Skipped" in t for t in toasts), toasts)
        check("temp_catch_and_photo_back", log == [["Calico bass", True]], log)
        shown = await pg.evaluate("[...document.querySelectorAll('#markList li .t')].map(e => e.firstChild.textContent)")
        check("temp_list_shows_old_spots", sorted(shown) == OLD_SPOTS, shown)
        await pg.wait_for_timeout(3500)   # past the saved copy's rewrite
        check("temp_saved_copy_has_all", a.copy() == ALL and bool(await pg.evaluate("localStorage.getItem('sfc.mirrorT')")), a.copy())
        await a.ctx.close()

        # 4. nothing lost, slow network, every spot deleted before today's data is in, closed at once, web storage cleared (guard kept), opened 68 s later
        a = await app(b); pg = a.pg
        check("early_setup_saved_copy", await a.seed(), a.copy())
        await a.close()
        await a.open_slow()
        for _ in range(2):   # the list isn't drawn until today's data is in; Hide my stuff, then Show my stuff, draws it
            await pg.evaluate("document.querySelector('#hideBtn').click()")
        await pg.wait_for_function("() => document.querySelectorAll('#markList [data-del]').length === 2", timeout=8000)
        await a.delete_all(2)
        early, left = await pg.evaluate("document.body.dataset.ready !== '1'"), await a.marks()
        receipt = await a.lose_again()
        check("early_deleted_before_data_loaded", early and left == [], (early, left))
        check("early_closed_before_copy_rewritten", a.copy() == ALL, a.copy())
        check("early_guard_kept", bool(receipt), receipt)
        await a.open()
        skipped = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('Skipped spots deleted'))"))
        await pg.wait_for_timeout(1000)
        marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
        out["early_marks"], out["early_log"], out["early_toasts"] = marks, log, toasts
        check("early_deleted_spots_stay_deleted", marks == [] and await pg.locator("#markList [data-del]").count() == 0, marks)
        check("early_says_skipped", bool(skipped) and not any("came back" in t for t in toasts), toasts)
        check("early_catch_and_photo_back", log == [["Calico bass", True]], log)
        check("early_saved_copy_rewritten", await a.until(lambda: a.copy() == {"marks": [], "log": ["Calico bass"], "photos_kept": True}, 12000), a.copy())
        await a.close(); await a.open(); await pg.wait_for_timeout(3000)   # one more restart: nothing comes back
        marks, log = await a.marks(), await a.log()
        check("early_still_deleted_next_start", marks == [] and log == [["Calico bass", True]], (marks, log))
        await a.ctx.close()

        # 5. the loss iOS really makes (the spot guard stays, 68 s on) three times over; a spot added before today's data is in, by each of the two buttons
        for how in ("save", "paste"):
            a = await app(b); pg = a.pg; k = f"again_{how}_"; add = a.save_spot if how == "save" else a.paste_spot
            check(k + "setup_saved_copy", await a.seed(), a.copy())
            check(k + "guard_kept", bool(await a.lose_again()))
            await a.open_slow()
            await add("Quick drop")
            saved = await a.until(lambda: pg.evaluate(f"{MARKS}.includes('Quick drop')"), 5000)
            early, at_save = await pg.evaluate("document.body.dataset.ready !== '1'"), await a.marks()
            check(k + "added_before_data_loaded", saved and early and at_save == ["Quick drop"], (saved, early, at_save))
            await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
            back = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('came back'))"), 8000)
            await pg.wait_for_timeout(1000)
            marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
            out[k + "marks"], out[k + "toasts"] = marks, toasts
            check(k + "old_spots_back_same_launch", bool(back) and sorted(marks) == sorted(OLD_SPOTS + ["Quick drop"]), (back, marks, toasts))
            check(k + "catch_and_photo_back", log == [["Calico bass", True]], log)
            check(k + "no_blocked_message", not any("another window" in t or "Couldn" in t for t in toasts), toasts)
            await a.until(lambda: a.copy()["marks"] == sorted(OLD_SPOTS + ["Quick drop"]), 8000)   # the saved copy as this launch leaves it: with the new spot from GPS r12 on
            held = a.copy()
            check(k + "saved_copy_has_all", held == {"marks": sorted(OLD_SPOTS + ["Quick drop"]), "log": ["Calico bass"], "photos_kept": True}, held)
            lost2 = await a.lose_again()
            await a.open_slow()
            await add("Just testing")
            saved = await a.until(lambda: pg.evaluate(f"{MARKS}.includes('Just testing')"), 5000)
            at_save = await a.marks()
            if saved: await a.delete_all(1)
            early, left = await pg.evaluate("document.body.dataset.ready !== '1'"), await a.marks()
            lost3 = await a.lose_again()
            check(k + "added_and_deleted_before_data_loaded", saved and early and at_save == ["Just testing"] and left == [] and bool(lost2) and bool(lost3), (saved, early, at_save, left, lost2, lost3))
            check(k + "closed_before_copy_rewritten", a.copy() == held, a.copy())
            await a.open()
            back = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('came back'))"), 8000)
            await pg.wait_for_timeout(1000)
            marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
            out[k + "marks_after"], out[k + "toasts_after"] = marks, toasts
            check(k + "spots_back_after_next_loss", bool(back) and set(OLD_SPOTS) <= set(marks) and sorted(marks) == held["marks"], (back, marks, toasts))
            check(k + "not_taken_for_a_deletion", not any("Skipped" in t for t in toasts), toasts)
            check(k + "catch_and_photo_back_after_next_loss", log == [["Calico bass", True]], log)
            await pg.wait_for_timeout(3500)   # past the saved copy's rewrite
            check(k + "saved_copy_still_has_all", set(OLD_SPOTS) <= set(a.copy()["marks"]) and a.copy() == held and bool(await pg.evaluate("localStorage.getItem('sfc.mirrorT')")), a.copy())
            await a.ctx.close()

        # 6. after a loss (guard kept) a backup file is restored by hand before today's data is in, every spot deleted, closed at once; opened 68 s later
        for file, data, names in (("whole", FULL, OLD_SPOTS), ("part", PART, ["Rock pile"])):
            for left_as in ("list_kept", "list_gone"):   # the web storage as it was left (an empty list of spots), or cleared once more (no list)
                a = await app(b); pg = a.pg; k = f"hand_{file}_{left_as}_"
                check(k + "setup_saved_copy", await a.seed(), a.copy())
                lost = await a.lose_again()
                await a.open_slow(20)
                done = await a.restore_by_hand(data)
                at_restore = await a.marks()
                if sorted(at_restore) == names: await a.delete_all(len(names))
                early, left = await pg.evaluate("document.body.dataset.ready !== '1'"), await a.marks()
                receipt = await a.lose_again(cleared=left_as == "list_gone")
                kept = await pg.evaluate("localStorage.getItem('sfc.marks')")
                check(k + "restored_and_deleted_before_data_loaded", bool(done) and early and sorted(at_restore) == names and left == [] and bool(lost) and bool(receipt), (done, early, at_restore, left, lost, receipt))
                check(k + "storage_as_meant", kept == ("[]" if left_as == "list_kept" else None) and await pg.evaluate("localStorage.getItem('sfc.mirrorT')") is None, kept)
                check(k + "closed_before_copy_rewritten", a.copy() == ALL, a.copy())
                await a.open()
                said = await a.until(lambda: pg.evaluate("(window.__toasts || []).some(t => t.includes('Skipped spots deleted') || t.includes('came back'))"), 8000)
                await pg.wait_for_timeout(1000)
                marks, log, toasts = await a.marks(), await a.log(), await a.toasts()
                out[k + "marks"], out[k + "toasts"] = marks, toasts
                check(k + "catch_and_photo_there", log == [["Calico bass", True]], log)
                if file == "whole":   # every spot of the saved copy was in the list when it was emptied: a deletion
                    check(k + "deleted_spots_stay_deleted", bool(said) and marks == [] and await pg.locator("#markList [data-del]").count() == 0, (marks, toasts))
                    check(k + "says_skipped", any("Skipped spots deleted" in t for t in toasts) and not any("came back" in t for t in toasts), toasts)
                    check(k + "saved_copy_rewritten", await a.until(lambda: a.copy() == NO_SPOTS, 12000), a.copy())
                    await a.close(); await a.open(); await pg.wait_for_timeout(3000)   # one more restart: nothing comes back
                    marks, log = await a.marks(), await a.log()
                    check(k + "still_deleted_next_start", marks == [] and log == [["Calico bass", True]], (marks, log))
                else:   # Secret kelp edge was never in the list that was emptied: not a deletion of it
                    check(k + "saved_copy_spots_back", bool(said) and sorted(marks) == OLD_SPOTS, (marks, toasts))
                    check(k + "not_taken_for_a_deletion", any("came back" in t for t in toasts) and not any("Skipped" in t for t in toasts), toasts)
                    await pg.wait_for_timeout(3500)   # past the saved copy's rewrite
                    check(k + "saved_copy_has_all", a.copy() == ALL and bool(await pg.evaluate("localStorage.getItem('sfc.mirrorT')")), a.copy())
                await a.ctx.close()
        await b.close()

    real_errs = [e for e in errs if "ERR_INTERNET_DISCONNECTED" not in e and "ERR_FAILED" not in e and not ("Access to fetch at 'https://" in e and "127.0.0.1" not in e.split("from origin")[0]) and "Failed to load resource" not in e]
    check("no_page_errors", not real_errs, real_errs[:5])
    print(json.dumps(out, indent=1, default=str))
    print("FAILED:" if fails else "ALL PASS", fails)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
