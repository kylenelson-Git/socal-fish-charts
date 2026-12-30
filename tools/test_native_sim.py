"""iPhone app test without an iPhone: runs the real page in Chrome with a stand-in for Capacitor's native bridge (window.Capacitor),
so native.js and the app's iPhone paths run as they do in the app. The stand-in keeps "files inside the app" in this script.

Checks: data comes from the live site (not the copy that shipped with the app), map tiles load through fetch and are kept,
Save offline works without a service worker, a restore gets a saved copy in the app's files (marks, log, photo), exports and
shares go to the share sheet with website links, the privacy link opens in the in-app browser, the app opens with no signal
from what it kept, and after iOS "clears website storage" the spots and log come back from the app's files by themselves.

    python3 -m http.server 8796 -d web &   then   python3 tools/test_native_sim.py http://127.0.0.1:8796/
"""
import asyncio, base64, io, json, re, sys, tempfile
from pathlib import Path
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
from PIL import Image

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
WEB = Path(__file__).resolve().parent.parent / "web"
SITE = "https://kylenelson-git.github.io/socal-fish-charts/"
NOAA_TILES = Path(__file__).resolve().parent / "fixtures" / "noaa-tiles"
SHOTS = Path("/tmp/native_sim"); SHOTS.mkdir(exist_ok=True)
EXTERNAL = ("kylenelson-git.github.io", "noaa.gov", "weather.gov", "web3forms.com")

def tiny_jpeg():
    b = io.BytesIO(); Image.new("RGB", (64, 48), (30, 120, 200)).save(b, "JPEG"); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

BACKUP = {"app": "socal-fish-charts", "v": 1, "exported": "2026-12-01T18:00:00Z",
          "marks": [{"name": "Secret kelp edge", "lat": 32.81234, "lon": -117.29876, "type": "pin"}, {"name": "Rock pile", "lat": 32.74321, "lon": -117.30987, "type": "pin"}],
          "routes": [], "tracks": [],
          "log": [{"id": "c1", "v": 1, "t": "2026-11-30T15:20:00Z", "lat": 32.80111, "lon": -117.30222, "species": "Calico bass", "count": 2, "kept": "released", "photo": "p1", "cond": {}}],
          "photos": {"p1": tiny_jpeg()}}

async def run():
    out, fails, calls, files, shares, opened, reqs, errs = {}, [], [], {}, [], [], [], []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)

    async def native(plugin, method, opts):   # the stand-in for the iPhone side of Capacitor
        calls.append(f"{plugin}.{method}")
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
        if plugin == "Share" and method == "share": shares.append(opts); return {}
        if plugin == "Browser" and method == "open": opened.append(opts["url"]); return {}
        if plugin == "StatusBar": return {}
        if plugin == "Geolocation":
            if method == "getCurrentPosition": return {"timestamp": 0, "coords": {"latitude": 32.6712, "longitude": -117.2455, "accuracy": 8}}
            if method in ("watchPosition", "clearWatch"): return {}
        raise Exception(f"{plugin}.{method} is not implemented")

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                  timezone_id="America/Los_Angeles")
        await ctx.expose_function("__native", native)
        await ctx.add_init_script("""window.__cbs = {};
          window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios',
            nativePromise: (p, m, o) => { if (p === 'Geolocation' && m === 'clearWatch') delete window.__cbs[o.id]; return window.__native(p, m, o || {}); },
            nativeCallback: (p, m, o, cb) => { const id = String(Math.floor(Math.random() * 1e8)); window.__cbs[id] = cb; window.__native(p, m, o || {});
              if (p === 'Geolocation' && m === 'watchPosition') { const tick = () => { if (!window.__cbs[id]) return;
                cb({ timestamp: Date.now(), coords: { latitude: 32.6712, longitude: -117.2455, accuracy: 8, altitude: null, altitudeAccuracy: null, heading: null, speed: 1.5 } }); setTimeout(tick, 1000); }; setTimeout(tick, 300); }
              return id; } };""")

        async def live(route):   # the live site, answered from this checkout's web/ folder
            rel = route.request.url.split(SITE, 1)[1].split("?")[0]
            f = WEB / rel
            if f.is_file(): await route.fulfill(path=str(f), headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-cache"})
            else: await route.fulfill(status=404, body="not found", headers={"Access-Control-Allow-Origin": "*"})
        await ctx.route(SITE + "**", live)
        tile_cache = {}
        async def tiles(route):   # NOAA renders each tile on request (slow): one real tile of each kind stands in for the rest
            u = route.request.url; kind = "dem" if "format=tiff" in u else "relief" if "ngdc" in u else "chart"
            if kind not in tile_cache:
                # Dec 11, 2026: a saved real tile of each kind (tools/fixtures/noaa-tiles), so the test gate needs no NOAA;
                # with none saved, the first real one is fetched (network needed) and saved for next time
                saved, meta = NOAA_TILES / f"{kind}.bin", NOAA_TILES / f"{kind}.json"
                if saved.is_file():
                    tile_cache[kind] = (saved.read_bytes(), json.loads(meta.read_text())["content-type"])
                else:
                    try: r = await route.fetch()
                    except Exception: await route.abort(); return   # no network (the test gate) and none saved: NOAA is "down"
                    if r.status != 200: await route.fulfill(response=r); return
                    tile_cache[kind] = (await r.body(), r.headers.get("content-type", "image/png"))
                    NOAA_TILES.mkdir(parents=True, exist_ok=True); saved.write_bytes(tile_cache[kind][0])
                    meta.write_text(json.dumps({"content-type": tile_cache[kind][1], "url": u}, indent=1))
            body, ct = tile_cache[kind]
            await route.fulfill(status=200, body=body, headers={"Content-Type": ct, "Access-Control-Allow-Origin": "*"})
        await ctx.route(lambda u: ("gis.charttools.noaa.gov" in u or "gis.ngdc.noaa.gov" in u) and "/identify" not in u, tiles)

        pg = await ctx.new_page(); patient.limit(pg, 25000)
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.type + ": " + m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        pg.on("request", lambda r: reqs.append(r.url))

        async def ready():
            await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)
        async def blob_tiles():
            return await pg.evaluate("[...document.querySelectorAll('img.leaflet-tile')].filter(i => i.src.startsWith('blob:') && i.complete && i.naturalWidth > 0).length")
        async def toast_until(text, ms=20000):
            for _ in range(ms // 250):
                t = await pg.text_content("#toast") or ""
                if text in t: return t
                await pg.wait_for_timeout(250)
            return await pg.text_content("#toast")

        # 1. opens as the iPhone app, data from the live site, tiles through fetch and kept
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await ready()
        await pg.wait_for_timeout(4000)
        check("native_mode", await pg.evaluate("window.SFCN.on === true && document.documentElement.classList.contains('native')"))
        check("data_from_live_site", any(u.startswith(SITE + "data/app.json") for u in reqs) and not any(u.startswith(BASE + "data/app.json") for u in reqs),
              [u for u in reqs if "app.json" in u])
        await pg.evaluate("fetch('data/past/2026/2026-10-15.json.gz').catch(() => 0)"); check("past_days_from_live_site", [u for u in reqs if "data/past" in u] == [SITE + "data/past/2026/2026-10-15.json.gz"], [u for u in reqs if "data/past" in u])   # the Log book's fill-in: the app ships none of them
        n_blob = await blob_tiles()
        for _ in range(32):   # a slow test machine can take longer than the 4 seconds above to draw its first tiles (this failed once on GitHub, Dec 9)
            if n_blob >= 4: break
            await pg.wait_for_timeout(500); n_blob = await blob_tiles()
        out["blob_tiles"] = n_blob
        check("tiles_via_fetch", n_blob >= 4, n_blob)
        kept = await pg.evaluate("SFCN.tileCount()"); out["tiles_kept"] = kept
        check("tiles_kept", kept >= 4, kept)
        check("status_bar_light", "StatusBar.setStyle" in calls)
        check("backup_note_for_app", "copy of your spots and log in its own files" in (await pg.text_content("#backupNote") or ""))
        relief_reqs = [u for u in reqs if "DEM_global_mosaic_hillshade" in u]
        check("relief_as_jpeg", relief_reqs and all("format=jpg" in u for u in relief_reqs), relief_reqs[:1])
        # location goes through the native plugin (no web view prompt), and the blue dot shows up
        await pg.click("#btnLocate"); await pg.wait_for_timeout(2500)
        check("location_via_native_plugin", "Geolocation.watchPosition" in calls and await pg.locator(".boat").count() == 1, calls[-5:])
        await pg.click("#btnLocate"); await pg.wait_for_timeout(500)
        check("location_stops", "Geolocation.clearWatch" in calls and await pg.locator(".boat").count() == 0)
        await pg.screenshot(path=str(SHOTS / "1_open.png"))

        # 2. Save offline without a service worker
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(600)   # (Mine's "Save this map area" went in v0.15.3: Ready for the boat it is)
        await pg.evaluate("document.querySelector('#planRange').value = '5'; document.querySelector('#planRange').dispatchEvent(new Event('change'))"); await pg.wait_for_timeout(300)
        before = await pg.evaluate("SFCN.tileCount()")
        await pg.evaluate("document.querySelector('#boatGo').click()"); await pg.wait_for_timeout(500)
        if "Tap again" in (await pg.evaluate("document.querySelector('#toast').textContent") or ""): await pg.evaluate("document.querySelector('#boatGo').click()")
        t = await toast_until("Offline: 10 nm around", 240000)   # (0.37.4: the card and its notice say Offline)
        await pg.wait_for_timeout(1500); after = await pg.evaluate("SFCN.tileCount()")
        out["save_offline_toast"] = t; out["tiles_after_save"] = after
        check("save_offline", bool(re.fullmatch(r"Offline: 10 nm around [^.]+ saved\..*", t or "")) and after >= before, f"{t} {before}->{after}")
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(600)
        pinned = await pg.evaluate("""() => new Promise(r => { const q = indexedDB.open('sfc-native'); q.onsuccess = () => { const g = q.result.transaction('tiles').objectStore('tiles').getAll(); g.onsuccess = () => r(g.result.filter(x => x.p).length); }; q.onerror = () => r(-1); })""")
        out["pinned_tiles"] = pinned
        check("saved_tiles_pinned", pinned > 50, pinned)

        # 3. restore a backup: marks + a catch with a photo, then the app writes its saved copy
        bk = Path(tempfile.mkdtemp()) / "backup.json"; bk.write_text(json.dumps(BACKUP))
        await pg.evaluate("document.querySelector('#btnSet').click()"); await pg.wait_for_timeout(300)
        async with pg.expect_file_chooser(timeout=25000) as fc:
            await pg.click("#setRestore")
        await (await fc.value).set_files(str(bk))
        t = await toast_until("Restored"); out["restore_toast"] = t
        check("a_restore_leaves_you_in_settings", await pg.evaluate("!!document.querySelector('#hset:not([hidden])')"))
        await pg.wait_for_timeout(5000)
        copy = json.loads(files.get("DATA:mine/backup.json", "{}") or "{}")
        photo_id = (copy.get("log") or [{}])[0].get("photo")
        check("saved_copy_written", len(copy.get("marks", [])) == 2 and len(copy.get("log", [])) == 1, {k: len(v) for k, v in copy.items() if isinstance(v, list)})
        check("saved_copy_photo", bool(photo_id) and files.get(f"DATA:mine/photos/{photo_id}.txt", "").startswith("data:image/"), photo_id)
        check("saved_copy_marker", bool(await pg.evaluate("localStorage.getItem('sfc.mirrorT')")))

        # 4. export and shares use the share sheet, links point at the website
        if await pg.evaluate("document.querySelector('#setCard').hidden"): await pg.evaluate("document.querySelector('#btnSet').click()"); await pg.wait_for_timeout(300)   # (0.36.53: a restore leaves you in Settings)
        await pg.click("#setBackup"); await pg.wait_for_timeout(2500)
        check("a_backup_leaves_you_in_settings", await pg.evaluate("!!document.querySelector('#hset:not([hidden])')"))
        last = shares[-1] if shares else {}
        check("export_to_share_sheet", bool(last.get("files")) and last["files"][0].startswith("file:///mock/CACHE:share/saltwater-dashboard-backup-"), last)
        if await pg.evaluate("!!document.querySelector('#hset:not([hidden])')"): await pg.click("#setClose"); await pg.wait_for_timeout(500)   # (and so does a backup)
        await pg.click("#mineShare"); await pg.wait_for_timeout(300); await pg.click("#mineShare"); await pg.wait_for_timeout(1500)
        last = shares[-1] if shares else {}
        check("share_link_is_website", str(last.get("url", "")).startswith(SITE + "#spots="), str(last.get("url", ""))[:80])
        url0 = pg.url
        await pg.evaluate("document.querySelector('a[href=\"privacy.html\"]').click()"); await pg.wait_for_timeout(800)
        check("privacy_in_app_browser", opened[-1:] == [SITE + "privacy.html"] and pg.url == url0, (opened[-1:], pg.url))

        # 5. no signal: the app opens from what it kept
        async def no_signal(route): await route.abort("internetdisconnected")
        for h in EXTERNAL: await ctx.route(f"**://*{h}/**", no_signal)
        await ctx.unroute(SITE + "**", live)
        reqs.clear(); await pg.reload(wait_until="domcontentloaded"); await ready(); await pg.wait_for_timeout(4000)
        stamp = await pg.text_content("#stamp"); out["offline_stamp"] = stamp
        shipped = await pg.evaluate("fetch('data/status.json').then(r => [r.ok, r.headers.get('X-SFC-Saved')])")   # never asked for before, so only the copy that shipped with the app is there
        check("a_file_that_shipped_with_the_app_is_marked_as_saved", shipped == [True, ""], shipped)
        check("offline_data_from_saved_copy", "Couldn" not in (stamp or "") and not any(u.startswith(BASE + "data/app.json") for u in reqs), stamp)
        n_blob = await blob_tiles(); out["offline_blob_tiles"] = n_blob
        check("offline_tiles_from_saved_copy", n_blob >= 4, n_blob)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(500)
        await pg.click("#p-today [data-refresh]"); t = await toast_until("reach the server", 25000); out["refresh_no_signal"] = t
        check("refresh_says_no_connection", "reach the server" in (t or ""), t)
        await pg.screenshot(path=str(SHOTS / "2_no_signal.png"))

        # 6. iOS clears the app's website storage: spots and log come back from the app's files on the next start
        for h in EXTERNAL: await ctx.unroute(f"**://*{h}/**")
        await ctx.route(SITE + "**", live)
        await pg.goto(BASE + "icons/icon-192.png")
        await pg.evaluate("""() => { localStorage.clear(); return Promise.all(['sfc', 'sfc-native'].map(n => new Promise(r => { const q = indexedDB.deleteDatabase(n); q.onsuccess = q.onerror = q.onblocked = () => r(); }))); }""")
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await ready()
        t = await toast_until("came back", 20000); out["comeback_toast"] = t
        await pg.wait_for_timeout(1500)
        marks = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').map(m => m.name)")
        log = await pg.evaluate("""() => new Promise(r => { const q = indexedDB.open('sfc', 1); q.onsuccess = () => { const g = q.result.transaction('log').objectStore('log').getAll(); g.onsuccess = () => r(g.result.map(e => [e.species, !!e.photo])); }; q.onerror = () => r(null); })""")
        out["restored_marks"], out["restored_log"] = marks, log
        check("comes_back_after_wipe", "came back" in (t or "") and sorted(marks) == ["Rock pile", "Secret kelp edge"] and log == [["Calico bass", True]], (t, marks, log))
        await pg.screenshot(path=str(SHOTS / "3_came_back.png"))
        await b.close()
    # an outside service having a bad moment (NOAA's tide API answering without CORS headers, a failed load) isn't the app's error
    real_errs = [e for e in errs if "ERR_INTERNET_DISCONNECTED" not in e and not ("Access to fetch at 'https://" in e and "127.0.0.1" not in e.split("from origin")[0]) and "Failed to load resource" not in e]
    check("no_page_errors", not real_errs, real_errs[:5])
    print(json.dumps(out, indent=1, default=str))
    print("native calls:", sorted(set(calls)))
    print("FAILED:" if fails else "ALL PASS", fails)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
