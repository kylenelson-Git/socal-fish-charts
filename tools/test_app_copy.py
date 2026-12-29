"""iPhone app: when iOS clears the catch log's database and leaves the rest, the log comes back from the copy inside the app, and an emptied log is never written over that copy. A backup or a restore waits for it, and groups, friends and photos come back too (Dec 24, 2026).
The app runs in Chrome with a stand-in for the iPhone side, as in test_native_sim.py; its files are kept in this script. Every catch and position here is invented.
    python3 tools/run_gate.py --only test_app_copy.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_app_copy.py)"""
import asyncio, datetime, json, sys, time
from pathlib import Path
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
WEB, SITE = Path(__file__).resolve().parent.parent / "web", "https://kylenelson-git.github.io/socal-fish-charts/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
COPY, LOST, PH = "DATA:mine/backup.json", "DATA:mine/backup.json.lost", "DATA:mine/photos/"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
JPG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
def entry(i, ago=1, species="Yellowtail", photo=None):
    return {"id": i, "v": 1, "t": (FIX - datetime.timedelta(hours=ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "lat": 33.29, "lon": -118.27, "src": "gps", "species": species, "count": 2, "kept": "kept", "size": {"v": 18, "u": "lb"},
            "bait": "Sardine", "method": "", "notes": f"note {i}", "photo": photo, "cond": {"live": True, "moon": {"name": "Full moon", "lit": 99}, "sun": {"phase": "day", "txt": "midday"}, "tide": {"station": "made up", "ft": 1, "rising": True, "since": "low", "sinceMin": 5, "next": {"type": "high", "t": 0, "ft": 2}, "swing": 3}}}
BACKUP = json.dumps({"app": "socal-fish-charts", "v": 1, "marks": [{"name": "Reef", "lat": 33.3, "lon": -118.3, "type": "pin", "t": "2026-12-01T00:00:00.000Z"}], "routes": [], "tracks": [], "log": [entry(f"c{i}", ago=i, photo="p1" if i == 1 else None) for i in range(1, 6)], "photos": {"p1": JPG}})
STUB = """Object.defineProperty(navigator, 'onLine', { configurable: true, get: () => true });
  window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios', nativePromise: (p, m, o) => window.__native(p, m, o || {}), nativeCallback: () => String(Math.random()) };"""
# (looking never makes a database)
LOOK = """new Promise(r => { const o = indexedDB.open('sfc'); o.onupgradeneeded = () => o.transaction.abort(); o.onerror = () => r([[], []]); o.onsuccess = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) { d.close(); r([[], []]); return; }
  const tx = d.transaction(['log', 'photos']), a = tx.objectStore('log').getAll(), b = tx.objectStore('photos').getAllKeys(); tx.oncomplete = () => { d.close(); r([a.result, b.result]); }; }; })"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        class Phone: pass
        async def phone(fill=True):   # an iPhone with the app; fill: five catches (one with a photo) and a spot, all in the copy too
            f = Phone(); f.files, f.bad, f.stuck, f.slow, f.gate = {}, set(), False, False, asyncio.Event(); f.ctx = await b.new_context(service_workers='block', viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            async def native(plugin, method, o):
                if plugin == 'Geolocation': return {"timestamp": 0, "coords": {"latitude": 33.29, "longitude": -118.27, "accuracy": 8}}
                if plugin != 'Filesystem': return {}
                key = f"{o.get('directory', '')}:{o.get('path', '')}"
                if f.stuck and 'mine' in key + o.get('from', ''): await f.gate.wait(); raise Exception("closed")
                if f.slow and 'mine' in key: await f.gate.wait()
                if (method, key) in f.bad: raise Exception("can't")
                if method == 'writeFile': f.files[key] = o["data"]; return {"uri": "x"}
                if method == 'readFile' and key in f.files: return {"data": f.files[key]}
                if method == 'readdir':
                    pre = key.rstrip('/') + '/'; names = sorted({k[len(pre):].split('/')[0] for k in f.files if k.startswith(pre)})
                    if names: return {"files": [{"name": n, "type": "file"} for n in names]}
                if method == 'deleteFile' and key in f.files: f.files.pop(key); return {}
                if method == 'rename' and f"DATA:{o['from']}" in f.files: f.files[f"DATA:{o['to']}"] = f.files.pop(f"DATA:{o['from']}"); return {}
                raise Exception("File does not exist.")
            async def live(r):
                x = WEB / r.request.url.split(SITE, 1)[1].split('?')[0]
                await (r.fulfill(path=str(x), headers={"Access-Control-Allow-Origin": "*"}) if x.is_file() else r.fulfill(status=404, body='x', headers={"Access-Control-Allow-Origin": "*"}))
            first = {'sfc.test': '1', 'sfc.state': json.dumps({"screen": "day", "port": 0}), 'sfc.ver': '"0.36.46"', 'sfc.portSet': '1', 'sfc.tipsSeen': '1', 'sfc.lastBackup': str(int(FIX.timestamp() * 1000))}
            await f.ctx.expose_function('__native', native); await f.ctx.add_init_script(STUB + f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(first)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            await f.ctx.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); await f.ctx.route(SITE + '**', live); f.errs = []; await start(f)
            if fill:
                await f.pg.evaluate("t => sfcT.imp.restore(t)", BACKUP); await until(lambda: ready(f, 5)); f.was = (await look(f))[0]
            return f
        async def ready(f, n): return len(copied(f)) == n and all(PH + e["photo"] + '.txt' in f.files for e in copied(f) if e["photo"])
        async def start(f):
            f.pg = await f.ctx.new_page(); f.pg.set_default_timeout(8000); f.pg.on('pageerror', lambda e: f.errs.append(str(e)[:300])); await f.pg.clock.set_system_time(FIX)
            await f.pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await f.pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        async def closed(f, js='', wipe=True):   # the app closed; js: something changed on the phone meanwhile; wipe: iOS clears the databases and leaves the small store
            await f.pg.close(); q = await f.ctx.new_page(); await q.goto(BASE + "licenses.html", timeout=60000)
            if wipe: await clear(f, q)
            if js: await q.evaluate(js)
            await q.close()
        async def clear(f, pg): s = await f.ctx.new_cdp_session(pg); await s.send('Storage.clearDataForOrigin', {'origin': BASE.rstrip('/'), 'storageTypes': 'indexeddb'}); await pg.wait_for_timeout(300)
        async def look(f): log, ph = await f.pg.evaluate(LOOK); return sorted(log, key=lambda e: e["id"]), ph
        async def moved(f): return LOST in f.files and COPY in f.files
        async def tidy(f): return LOST not in f.files and await ready(f, 5)
        copied = lambda f, k=COPY: sorted(json.loads(f.files.get(k) or '{}').get("log", []), key=lambda e: e["id"])
        async def until(fn, s=12):
            end = time.monotonic() + s
            while time.monotonic() < end:
                if await fn(): return True
                await asyncio.sleep(.15)
            return False
        async def back(f, n=5): log, ph = await look(f); return len(log) == n and all(e["photo"] in ph for e in log if e["photo"])
        async def says(f): return await f.pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').innerText.replace(/\\s+/g, ' ').trim()")
        async def erase(f, i):
            await f.pg.evaluate("i => sfcT.v036.edit(i)", i); await f.pg.wait_for_timeout(300)
            if await f.pg.evaluate("document.querySelector('#logForm').hidden"): return
            for _ in range(2): await f.pg.evaluate("document.querySelector('#lfDelete').click()"); await f.pg.wait_for_timeout(250)
            await until(lambda: f.pg.evaluate("document.querySelector('#logForm').hidden"))

        # iOS clears the databases while the app is closed. (old: this phone's last copy was made by a version that kept no note of the log's database)
        for how, js in (('', ''), ('_after_an_update', "['logDb', 'logGone'].forEach(k => localStorage.removeItem('sfc.' + k))")):
            f = await phone(); await closed(f, js); await start(f); ok = await until(lambda: back(f)); say = await says(f); log = (await look(f))[0]
            check(f"the_log_comes_back{how}", ok and log == f.was, [len(log), f.was[:1], log[:1]]); check(f"it_says_so{how}", 'Your catch log came back from the copy saved inside the app' in say, say)
            check(f"it_shows_in_the_app{how}", await f.pg.evaluate("sfcT.v036.edit('c3') || !document.querySelector('#logForm').hidden"))
            await f.pg.wait_for_timeout(4000); check(f"the_copy_still_has_it_all{how}", copied(f) == f.was and await ready(f, 5) and sum(k.startswith(PH) for k in f.files) == 1, [len(copied(f)), list(f.files)]); check(f"no_errors{how}", not f.errs, f.errs)
            if not how: await f.pg.close(); await start(f); await f.pg.wait_for_timeout(4000); check("the_next_start_says_nothing", 'came back' not in await says(f) and (await look(f))[0] == f.was, await says(f))
            await f.ctx.close()

        # closed again before the copy could be read: the database is there by then, and empty
        f = await phone(); await closed(f); f.stuck = True; await start(f); await f.pg.wait_for_timeout(1500); empty = not (await look(f))[0]; await f.pg.evaluate("e => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onsuccess = () => { const t = o.result.transaction('log', 'readwrite'); t.objectStore('log').put(e); t.oncomplete = () => { o.result.close(); r(); }; }; })", entry("new", 0, "Dorado"))
        await closed(f, wipe=False); f.stuck = False; f.gate.set(); await start(f); ok = await until(lambda: back(f, 6))
        check("it_comes_back_at_the_next_start_when_the_app_was_closed_too_soon", empty and ok, [empty, [e["id"] for e in (await look(f))[0]], len(copied(f))]); check("a_catch_logged_meanwhile_stays", await until(lambda: ready(f, 6)) and any(e["id"] == "new" for e in copied(f)), len(copied(f))); await f.ctx.close()

        # emptied while the app is open: the log is known, its photo comes from the copy
        f = await phone(); await clear(f, f.pg); await f.pg.evaluate("i => sfcT.v036.edit(i)", "c2"); await f.pg.fill('#lfNotes', 'edited'); await f.pg.evaluate("document.querySelector('#lfSave').click()")
        ok = await until(lambda: back(f)); log, ph = await look(f); check("emptied_while_open_the_log_and_its_photo_are_back", ok and len(ph) == 1 and log[1]["notes"] == 'edited' and [e for e in log if e["id"] != 'c2'] == [e for e in f.was if e["id"] != 'c2'], [len(log), ph])
        check("and_the_copy_is_whole", await until(lambda: ready(f, 5)), [len(copied(f)), list(f.files)]); await f.ctx.close()

        # what was really deleted stays deleted
        f = await phone(); await erase(f, 'c2'); await until(lambda: ready(f, 4)); await closed(f); await start(f); await until(lambda: back(f, 4)); await f.pg.wait_for_timeout(3500); ids = [e["id"] for e in (await look(f))[0]]
        check("one_that_was_deleted_stays_deleted", ids == ['c1', 'c3', 'c4', 'c5'] and [e["id"] for e in copied(f)] == ids, ids)
        for i in ids[1:]: await erase(f, i)
        f.bad.add(('writeFile', COPY)); await erase(f, 'c1'); n = len(copied(f)); f.bad.clear(); await closed(f); await start(f); await f.pg.wait_for_timeout(5000)   # the last one goes, and the app is closed before the copy knows
        check("every_catch_deleted_stays_deleted", n > 0 and not (await look(f))[0] and COPY in f.files and not copied(f) and 'catch log came back' not in await says(f), [n, (await look(f))[0], len(copied(f)), await says(f)])
        await closed(f); await start(f); await f.pg.wait_for_timeout(4000); check("and_the_time_after", not (await look(f))[0] and not copied(f), len(copied(f))); check("deleting_no_errors", not f.errs, f.errs); await f.ctx.close()

        # a first install
        f = await phone(fill=False); await until(lambda: ready(f, 0)); await f.pg.wait_for_timeout(3000); say = await says(f); await f.pg.evaluate("t => sfcT.imp.restore(t)", BACKUP)
        check("a_first_install_is_as_before", 'came back' not in say and await until(lambda: ready(f, 5)) and not f.errs and LOST not in f.files, [say, f.errs, list(f.files)]); await f.ctx.close()

        # a copy that can't be read just now is never written over
        f = await phone(); was = f.files[COPY]; await closed(f); f.bad.add(('readFile', COPY)); await start(f); await f.pg.wait_for_timeout(4500); check("a_copy_that_cant_be_read_isnt_written_over", f.files.get(COPY) == was and any(k.startswith(PH) for k in f.files), [len(copied(f)), list(f.files)])
        await closed(f, "['logBack', 'tracksFill'].forEach(k => localStorage.setItem('sfc.' + k, String(Date.now() - 7e5)))", wipe=False)   # ten minutes on: put aside, and new copies are made
        f.bad.add(('readFile', LOST)); await start(f); aside = await until(lambda: moved(f)); await f.pg.wait_for_timeout(1500); check("after_ten_minutes_its_put_aside", aside and f.files.get(LOST) == was and any(k.startswith(PH) for k in f.files) and not (await look(f))[0], list(f.files))
        f.bad.clear(); await closed(f, wipe=False); await start(f); ok = await until(lambda: back(f)); check("and_still_comes_back_once_it_can_be_read", ok and (await look(f))[0] == f.was and await until(lambda: tidy(f)), [len((await look(f))[0]), list(f.files)]); check("unreadable_no_errors", not f.errs, f.errs); await f.ctx.close()

        # a phone too full to take the log back: the copy keeps it
        f = await phone(); was = copied(f); await closed(f); f.stuck = True; await start(f); await f.pg.evaluate("(() => { const p0 = IDBObjectStore.prototype.put; window.__heal = () => { IDBObjectStore.prototype.put = p0; }; IDBObjectStore.prototype.put = function (...a) { if (this.name === 'log' || this.name === 'photos') throw new DOMException('full', 'QuotaExceededError'); return p0.apply(this, a); }; })()")
        f.stuck = False; f.gate.set(); await f.pg.wait_for_timeout(5000); check("a_full_phone_keeps_the_copy", copied(f) == was and any(k.startswith(PH) for k in f.files), [len(copied(f)), list(f.files)]); await closed(f, wipe=False); await start(f)
        check("and_the_log_comes_back_when_theres_room", await until(lambda: back(f)) and (await look(f))[0] == f.was, len((await look(f))[0])); await f.ctx.close()

        # groups and friends only: they come back too
        async def groups():
            crew = lambda ch, n, **k: {"i": ch * 22, "k": ch * 43, "n": n, "at": 1764550000000, "own": False, "j": ch * 42 + "A", "m": ch * 42 + "E", "mid": ch * 16, **k}; both = [crew("a", "Test boats"), crew("c", "Sam", pr=1, fm="d" * 16, kp=1)]
            f = await phone(fill=False); await f.pg.evaluate("d => sfcT.chat.into(d)", {"groups": both, "me": "Tester"}); held = lambda: [g["k"] for g in json.loads(f.files.get(COPY) or '{}').get("groups", [])]; inapp = lambda: f.pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]').map(g => g.k)")
            async def copied2(): return len(held()) == 2
            await until(copied2); keys = held(); await closed(f, "(() => { const t = localStorage.getItem('sfc.test'); localStorage.clear(); localStorage.setItem('sfc.test', t); localStorage.setItem('sfc.ver', '\"9\"'); })()"); await start(f)
            async def got2(): return len(await inapp()) == 2
            async def told(): return 'came back' in await says(f)
            ok = await until(got2, 6); await until(told, 4); say = await says(f); await f.pg.wait_for_timeout(3500); check("groups_and_friends_alone_come_back", len(keys) == 2 and ok and await inapp() == keys and held() == keys, [keys, await inapp(), held()]); check("and_it_says_what_came_back", say == 'Your groups and friends came back from the copy saved inside the app.' and not f.errs, [say, f.errs]); await f.ctx.close()

        # a backup or a restore in the first seconds waits for the log
        OLD = json.dumps({**json.loads(BACKUP), "log": [{**entry("c1", 1), "notes": "old words"}], "photos": {}, "marks": [{"name": "Old reef", "lat": 33.4, "lon": -118.4, "type": "pin", "t": "2026-11-01T00:00:00.000Z"}]})
        spots = lambda f: f.pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').map(m => m.name)")
        backups = lambda f: [json.loads(v) for k, v in f.files.items() if 'saltwater-dashboard-backup' in k]
        async def early(kind):
            f = await phone(); await closed(f); f.gate = asyncio.Event(); f.slow = True; await start(f); await f.pg.evaluate("localStorage.removeItem('sfc.lastBackup')")
            if kind == 'backup': await f.pg.evaluate("document.querySelector('#setBackup').click()")
            else: await f.pg.evaluate("t => { sfcT.imp.restore(t); }", OLD)
            await f.pg.wait_for_timeout(1500); f.slow = False; f.gate.set(); done = lambda: more(f, kind); await until(done, 9); await f.pg.wait_for_timeout(700); say = await says(f); log, ph = await look(f)
            if kind == 'backup':
                bk = backups(f); check("a_backup_in_the_first_seconds_has_the_whole_log", len(bk) == 1 and sorted(bk[0]["log"], key=lambda e: e["id"]) == f.was and len(bk[0]["photos"]) == 1 and 'Backup saved (1 mark, 0 routes, 0 tracks, 5 catches). Keep it somewhere private' in say, [[len(x["log"]) for x in bk], say])
            else:
                check("a_restore_in_the_first_seconds_waits_for_the_newer_log", log == f.was and 'Old reef' in await spots(f), [[(e["id"], e["notes"], e["photo"]) for e in log], await spots(f), say])
            check(f"{kind}_early_no_errors", not f.errs, f.errs); await f.ctx.close()
        async def more(f, kind): return bool(backups(f)) if kind == 'backup' else 'Old reef' in await spots(f)
        async def unreadable():
            f = await phone(); was = f.files[COPY]; await closed(f); f.bad.add(('readFile', COPY)); await start(f); await f.pg.evaluate("localStorage.removeItem('sfc.lastBackup')"); await f.pg.evaluate("document.querySelector('#setBackup').click()"); await until(lambda: more(f, 'backup')); await f.pg.wait_for_timeout(400); say = await says(f); bk = backups(f)
            check("a_backup_without_the_log_says_so", len(bk) == 1 and len(bk[0]["marks"]) == 1 and 'Your catch log isn’t all back yet from the copy saved inside the app' in say and 'Keep your older backups' in say and not await f.pg.evaluate("localStorage.getItem('sfc.lastBackup')"), [len(bk), say])
            await f.pg.evaluate("t => { sfcT.imp.restore(t); }", OLD); await f.pg.wait_for_timeout(1200); say = await says(f); check("a_restore_before_the_log_is_back_says_so", 'Nothing was restored' in say and 'isn’t all back yet' in say and not (await look(f))[0] and 'Old reef' not in await spots(f) and f.files[COPY] == was, [say, len((await look(f))[0])])
            await closed(f, "['logBack', 'tracksFill'].forEach(k => localStorage.setItem('sfc.' + k, String(Date.now() - 7e5)))", wipe=False); f.bad.add(('readFile', LOST)); await start(f); await until(lambda: moved(f)); await f.pg.wait_for_timeout(500); await f.pg.evaluate("t => { sfcT.imp.restore(t); }", OLD); await until(lambda: more(f, 'restore')); await f.pg.wait_for_timeout(500); say = await says(f)
            check("once_its_put_aside_a_restore_works_and_says_so", 'Restored 1 mark' in say and '1 catch ' in say and 'couldn’t be read' in say and len((await look(f))[0]) == 1, [say, len((await look(f))[0])]); check("unreadable_log_no_errors", not f.errs, f.errs); await f.ctx.close()

        # everything cleared, and one photo's file can't be read just then: it's tried again
        async def photo_later():
            f = await phone(); pic = next(k for k in f.files if k.startswith(PH)); data = f.files[pic]; f.bad.add(('readFile', pic)); await closed(f, "(() => { const t = localStorage.getItem('sfc.test'); localStorage.clear(); localStorage.setItem('sfc.test', t); localStorage.setItem('sfc.ver', '\"9\"'); })()"); await start(f)
            async def five(): return len((await look(f))[0]) == 5
            await until(five); await f.pg.wait_for_timeout(3500); log, ph = await look(f); check("a_photo_that_cant_be_read_isnt_dropped", len(log) == 5 and f.files.get(pic) == data and 'Reef' in await spots(f), [len(log), ph, list(f.files)])
            await closed(f, wipe=False); f.bad.clear(); await start(f); ok = await until(lambda: back(f), 8); log, ph = await look(f); check("and_comes_back_once_it_can", ok and len(ph) == 1 and log == f.was and await until(lambda: ready(f, 5)) and await spots(f) == ['Reef'], [[e["photo"] for e in log], ph, await spots(f)]); check("photo_no_errors", not f.errs, f.errs); await f.ctx.close()
        # Native recovery after the web store was cleared. Catch writes work,
        # but one photo write fails while its original is still in the app.
        async def photo_quota(existing, link_full=False, delete=False, reject_delete=False):
            f = await phone(False)
            a, z = entry("ca", photo="p1"), entry("cz", photo="p2")
            if existing:
                seed = {"app": "socal-fish-charts", "v": 1, "log": [a, dict(z, photo=None)], "photos": {"p1": JPG}}
                await f.pg.evaluate("t => sfcT.imp.restore(t)", json.dumps(seed))
                assert await until(lambda: ready(f, 2))
            await closed(f, "localStorage.clear()", wipe=not existing)
            f.files[COPY] = json.dumps({"app": "socal-fish-charts", "v": 1, "log": [a, z]})
            second = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="
            f.files[PH+"p1.txt"], f.files[PH+"p2.txt"] = JPG, second
            await f.ctx.add_init_script("window.rejectLink = " + json.dumps(link_full) + ";" + """if (!localStorage.getItem('syntheticQuotaCleared')) {
              const put = IDBObjectStore.prototype.put;
              window.blockedPhotos = 0;
              IDBObjectStore.prototype.put = function (value, key) {
                if (window.rejectLink && this.name === 'log' && value.id === 'cz' && value.photo === 'p2') {
                  window.blockedLinks = (window.blockedLinks || 0) + 1;
                  this.transaction.abort(); return;
                }
                if (this.name === 'photos' && key === 'p2') {
                  window.blockedPhotos++;
                  throw new DOMException('synthetic full store', 'QuotaExceededError');
                }
                return put.apply(this, arguments);
              };
            }""")
            await start(f)
            async def two(): return len((await look(f))[0]) == 2
            await until(two, 6)
            await f.pg.wait_for_timeout(2600)
            log, photos = await look(f)
            msg = await says(f)
            check("one_photo_rejected", await f.pg.evaluate("blockedPhotos > 0") and photos == ["p1"], photos)
            if link_full:
                check("association_repair_blocked", await f.pg.evaluate("window.blockedLinks > 0"))
            check("both_catches_and_photo_links_survive", [(c["id"], c["photo"]) for c in log] ==
                  [("ca","p1"), ("cz",None if link_full else "p2")], log)
            check("first_original_preserved", f.files.get(PH+"p1.txt") == JPG)
            check("original_survives_cleanup", f.files.get(PH+"p2.txt") == second and len(copied(f)) == 2 and copied(f)[-1]["photo"] == "p2", list(f.files))
            check("no_false_success_on_photo_failure", "photo" in msg.lower() and "came back" not in msg, msg)
            if reject_delete:
                await f.pg.evaluate("""() => {
                  const del = IDBObjectStore.prototype.delete;
                  IDBObjectStore.prototype.delete = function (key) {
                    if (this.name === 'log' && key === 'cz') {
                      window.rejectedDelete = true;
                      throw new DOMException('synthetic delete failure', 'QuotaExceededError');
                    }
                    return del.apply(this, arguments);
                  };
                }""")
                await erase(f, "cz")
                check("failed_delete_keeps_catch", await f.pg.evaluate("window.rejectedDelete === true") and await two())
                check("failed_delete_leaves_no_deletion_marker",
                      not await f.pg.evaluate("JSON.parse(localStorage.getItem('sfc.logGone') || '[]').includes('cz')"))
            if delete:
                await erase(f, "cz")
                check("deleted_during_recovery", [c["id"] for c in (await look(f))[0]] == ["ca"]
                      and await f.pg.evaluate("JSON.parse(localStorage.getItem('sfc.logGone') || '[]').includes('cz')"))
            await closed(f, "localStorage.setItem('syntheticQuotaCleared','1')", wipe=False)
            await start(f)
            if delete:
                async def settled(): return await ready(f, 1) and copied(f)[0]["id"] == "ca"
                saved = await until(settled, 6)
                log, ids = await look(f)
                check("deleted_catch_stays_deleted_after_link_failure", saved and [c["id"] for c in log] == ["ca"]
                      and ids == ["p1"] and f.files.get(PH+"p1.txt") == JPG, [[c["id"] for c in log], ids])
                manual = {"app": "socal-fish-charts", "v": 1, "log": [z], "photos": {"p2": second}}
                await f.pg.evaluate("t => sfcT.imp.restore(t)", json.dumps(manual))
                log, ids = await look(f)
                check("explicit_restore_can_return_deleted_catch",
                      [(c["id"], c["photo"]) for c in log] == [("ca", "p1"), ("cz", "p2")]
                      and sorted(ids) == ["p1", "p2"])
                check("no_errors_on_delete_and_reopen", not f.errs, f.errs)
                await f.ctx.close()
                return
            async def complete():
                log, ids = await look(f)
                return len(log) == 2 and sorted(ids) == ["p1", "p2"] and [c["photo"] for c in log] == ["p1","p2"]
            check("next_launch_recovers_both", await until(complete, 5), await look(f))
            restored = await f.pg.evaluate("""ids => Promise.all(ids.map(id => new Promise(resolve => {
              const req = indexedDB.open('sfc');
              req.onsuccess = () => {
                const db = req.result, r = db.transaction('photos').objectStore('photos').get(id);
                r.onsuccess = async () => {
                  db.close();
                  resolve(r.result ? btoa(String.fromCharCode(...new Uint8Array(await r.result.arrayBuffer()))) : null);
                };
              };
            })))""", ["p1", "p2"])
            check("recovered_photo_bytes", restored == [JPG.split(",")[1], second.split(",")[1]])
            check("recovery_has_no_page_errors", not f.errs, f.errs)
            await f.ctx.close()

        await photo_quota(False)
        await photo_quota(True)
        await photo_quota(True, link_full=True)
        await photo_quota(True, link_full=True, delete=True)
        await photo_quota(True, link_full=True, reject_delete=True)
        await asyncio.gather(groups(), early('backup'), early('restore')); await asyncio.gather(unreadable(), photo_later()); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (': ' + ', '.join(fails) if fails else '')); sys.exit(1 if fails else 0)
asyncio.run(main())
