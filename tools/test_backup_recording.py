"""A backup made while a track is being recorded holds the points so far, and the recording goes on untouched. Restoring that file never makes a
second track, never touches the recording under way, and never replaces a longer track with a shorter one. Invented positions.
    python3 tools/run_gate.py --only test_backup_recording.py"""
import asyncio, json, sys
from urllib.parse import urlsplit
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
u = urlsplit(BASE)
if (u.scheme not in ("http", "https") or u.hostname not in ("127.0.0.1", "localhost", "::1")
        or u.username is not None or u.query or u.fragment):
    raise ValueError("Use a local loopback origin with synthetic chart data")
BASE = BASE.rstrip("/") + "/"
GPS = """(() => { let on = null, id = 0; const g = { watchPosition: ok => { on = ok; return ++id; }, clearWatch: () => {}, getCurrentPosition: () => {} };
  Object.defineProperty(navigator, 'geolocation', { value: g, configurable: true }); try { delete Navigator.prototype.canShare; } catch (e) {}
  // Each fix has a different measurement time, even if callbacks share a millisecond.
  let stamp = Date.now() - 100;
  window.fix = (lat, lon) => on({ timestamp: ++stamp, coords: { latitude: lat, longitude: lon, accuracy: 6, speed: null, heading: null } });
  localStorage.setItem('sfc.test', '1'); })()"""
STORED = """async () => { const db = await new Promise((r, j) => { const q = indexedDB.open('sfc-tracks'); q.onsuccess = () => r(q.result); q.onerror = j; });
  const all = n => new Promise(r => { const g = db.transaction(n).objectStore(n).getAll(); g.onsuccess = () => r(g.result); }), tracks = await all('tracks'); db.close();
  const tail = Object.keys(localStorage).filter(k => k.startsWith('sfc.tail.')).reduce((n, k) => n + JSON.parse(localStorage[k]).pts.length, 0);
  return { tracks: tracks.map(t => [t.id, t.name, t.pts.length]), tail, shown: sfcT.tracksNow.map(t => [t.id, t.name, t.pts.length]) }; }"""


async def until(pg, js):   # (asked from here: the page's own security policy refuses a waiting function)
    for _ in range(200):
        if await pg.evaluate(js): return
        await pg.wait_for_timeout(100)
    raise AssertionError("still not so after 20 s: " + js)

async def main():
    fails = []
    def check(name, ok, got=""):
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {got}"))
        if not ok: fails.append(name)

    async with async_playwright() as p:
        b = await p.chromium.launch()
        errs = []
        async def phone():
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, accept_downloads=False)
            await ctx.route("**/*", lambda route: route.continue_() if route.request.url.startswith(BASE) else route.abort())
            await ctx.route_web_socket("**/*", lambda ws: ws.close())
            await ctx.add_init_script(GPS); pg = await ctx.new_page(); pg.set_default_timeout(30000); pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
            await until(pg, "sfcT.trk.ready()")
            return pg
        async def fixes(pg, first, n):
            for i in range(first, first + n): await pg.evaluate(f"fix({32.6 + i * .001:.4f}, -117.5)")
        async def snapshot(pg):
            # Capture the synthetic file in memory. No downloads or existing files.
            last = await pg.evaluate("localStorage.getItem('sfc.lastBackup')")
            text = await pg.evaluate('''async () => {
                const make = URL.createObjectURL, click = HTMLAnchorElement.prototype.click;
                try {
                    const file = new Promise((resolve, reject) => {
                        const created = new Map();
                        URL.createObjectURL = function(blob) {
                            const url = make.call(URL, blob);
                            if (blob.type === 'application/json') created.set(url, blob);
                            return url;
                        };
                        HTMLAnchorElement.prototype.click = function() {
                            if (this.download && created.has(this.href)) resolve(created.get(this.href));
                            else if (!this.download) click.call(this);
                        };
                        setTimeout(() => reject(new Error('No synthetic JSON file')), 15000);
                    });
                    document.querySelector('#setBackup').click();
                    return await (await file).text();
                } finally {
                    URL.createObjectURL = make;
                    HTMLAnchorElement.prototype.click = click;
                }
            }''')
            data = json.loads(text)
            # The browser has offered the file. Only the separate receipt can
            # acknowledge it and display the count checked by the caller.
            await pg.locator('#bkConfirm').wait_for()
            assert await pg.evaluate("localStorage.getItem('sfc.lastBackup')") == last
            await pg.locator('#bkConfirm').click()
            return text, data
        async def restore(pg, f):
            await pg.evaluate("document.querySelector('#toast').textContent = ''")
            async with pg.expect_file_chooser() as fc: await pg.evaluate("document.querySelector('#setRestore').click()")
            await (await fc.value).set_files({'name':'invented.json','mimeType':'application/json','buffer':f.encode()}); await until(pg, "/restored|already/i.test(document.querySelector('#toast').textContent)")
            return await pg.text_content("#toast")

        A = await phone()
        await A.evaluate("document.querySelector('#btnTrack').click()"); await fixes(A, 0, 1)
        _, one = await snapshot(A); check("one position is no track yet", one["tracks"] == [], one["tracks"])
        await fixes(A, 1, 4); start = await A.evaluate("Object.keys(localStorage).find(k => k.startsWith('sfc.tail.')).split('.')[2]")
        part_file, part = await snapshot(A); got = part["tracks"]
        check("the points so far are in the backup", len(got) == 1 and len(got[0]["pts"]) == 5 and str(got[0]["start"]) == start and got[0]["name"].startswith("Track ") and .2 < got[0]["dist"] < .3, got)
        check("its words count it", "1 track," in (await A.text_content("#toast") or ""), await A.text_content("#toast"))
        now = await A.evaluate(STORED); check("the recording isn't saved or ended by it", now["shown"] == [] and now["tail"] == 5 and await A.is_visible("#recPill"), now)

        gapped = json.loads(json.dumps(part)); gapped["tracks"][0].update(id="gap1", start=1764950000000); gapped["tracks"][0]["pts"][3] = [*gapped["tracks"][0]["pts"][3][:4], "gap"]
        gap_file = json.dumps(gapped); G = await phone(); await restore(G, gap_file)
        check("a gap in a track is still a gap after a restore", await G.evaluate("sfcT.tracksNow[0].pts.map(p => p[4] || '').join()") == ",,,gap,", await G.evaluate("sfcT.tracksNow[0].pts"))

        await fixes(A, 5, 2); await restore(A, part_file); now = await A.evaluate(STORED)
        check("restored during the recording: no second track, no point lost", now["shown"] == [] and now["tracks"] == [] and now["tail"] == 7, now)
        await fixes(A, 7, 1); await A.evaluate("document.querySelector('#btnTrack').click()"); await until(A, "sfcT.tracksNow.length === 1"); await until(A, "/Saved Track/.test(document.querySelector('#toast').textContent)")
        now = await A.evaluate(STORED); check("stopped: one track with every point", [t[2] for t in now["tracks"]] == [8] and [t[2] for t in now["shown"]] == [8], now)
        await restore(A, part_file); now = await A.evaluate(STORED); check("restored after it: the longer track stays", [t[2] for t in now["tracks"]] == [8] and [t[2] for t in now["shown"]] == [8], now)
        full_file, full = await snapshot(A); check("the next backup has the whole track once", [len(t["pts"]) for t in full["tracks"]] == [8], full["tracks"])

        B = await phone(); await restore(B, part_file); now = await B.evaluate(STORED); check("another phone gets the first part", [t[2] for t in now["tracks"]] == [5], now)
        await restore(B, full_file); await B.wait_for_timeout(300); now = await B.evaluate(STORED); check("and the whole track from the later backup, once", [t[2] for t in now["tracks"]] == [8] and [t[2] for t in now["shown"]] == [8], now)
        await restore(B, part_file); await B.wait_for_timeout(300); now = await B.evaluate(STORED); check("and keeps it when the first is opened again", [t[2] for t in now["tracks"]] == [8], now)
        await B.reload(wait_until="domcontentloaded"); await B.wait_for_selector("body[data-ready='1']", timeout=45000); await until(B, "sfcT.tracksNow.length > 0")
        now = await B.evaluate(STORED); check("also after the app opens again", [t[2] for t in now["shown"]] == [8], now)
        # Simulate another tab committing a divergent continuation after the
        # local prefix check and immediately before this tab writes its copy.
        C = await phone()
        await restore(C, part_file)
        result = await C.evaluate("""async file => {
            const db = sfcT.trk.db, put = db.put;
            const peer = JSON.parse(file).tracks[0];
            peer.pts = peer.pts.slice(0, 7);
            peer.pts[5][4] = 'gap';
            peer.name = 'Other window';
            let entered = false;
            db.put = async (...args) => {
                if (!entered) { entered = true; await put([peer]); }
                return put(...args);
            };
            try { await sfcT.imp.restore(file); } finally { db.put = put; }
            return [entered, peer, (await db.all()).tracks, sfcT.tracksNow];
        }""", full_file)
        entered, peer, stored, shown = result
        check("another window's conflicting extension stays on disk and on screen",
              entered and stored == shown == [peer], result)
        A = await phone()
        await A.evaluate("document.querySelector('#btnTrack').click()")
        await fixes(A, 0, 5)
        tail = """() => Object.fromEntries(Object.keys(localStorage).filter(k => k.startsWith('sfc.tail.'))
                       .map(k => [k, JSON.parse(localStorage[k])]))"""
        liveA = await A.evaluate(tail)
        before = await A.evaluate(STORED)
        _, snapshotA = await snapshot(A)
        alien = snapshotA["tracks"][0]
        alien['id'] = 'differentId'
        sameStart = await A.evaluate('file => sfcT.imp.restore(file)',json.dumps(snapshotA))
        after = await A.evaluate(STORED)
        check('preserve in-progress points with matching start',liveA == await A.evaluate(tail) and before['tail']==after['tail']==5 and not after['shown'] and sameStart['added']['track']==0,[before,after])
        for mode in ['db','fallback']:
            C = await phone()
            result = await C.evaluate("""async mode => {
                const db=sfcT.trk.db, put=db.put, file={app:'socal-fish-charts',v:1,tracks:[]}, start=Date.now()-100000;
                const fresh={id:start.toString(36),start,pts:Array.from({length:8},(_,i)=>[33+i*.001,-118,i*5,5]),dist:.42,dur:35,name:'Later'};
                file.tracks=[fresh];
                const peer=JSON.parse(JSON.stringify(fresh));
                peer.pts.pop();peer.pts[5][4]='gap';peer.name='Peer';
                let ran=false;
                db.put=async (...args)=>{
                    if (ran) throw Error('Synthetic storage failure');
                    ran=true;
                    if (mode==='db') await put([peer]); else localStorage.setItem('sfc.tracks',JSON.stringify([peer]));
                    throw Error('Synthetic storage failure');
                };
                let sum; try { sum = await sfcT.imp.restore(JSON.stringify(file)); } finally { db.put=put; }
                const disk = (await db.all()).tracks;
                const local = JSON.parse(localStorage.getItem('sfc.tracks') || '[]');
                const rejected = ran && sum.added.track === 0 && sum.failed.track === 1 &&
                    !sfcT.tracksNow.some(t => t.name === 'Later');
                return [rejected, peer, disk, local, document.querySelector('#toast').textContent];
            }""",mode)
            rejected, peer, disk, local, note = result
            if rejected:
                await C.reload(wait_until='domcontentloaded')
                await C.wait_for_selector("body[data-ready='1']",timeout=30000)
                await until(C,"sfcT.trk.ready()")
                shown = await C.evaluate("async () => [sfcT.tracksNow, (await sfcT.trk.db.all()).tracks]")
                check('preserve '+mode+' peer after reopen', disk + local == [peer] and
                      shown == [[peer], [peer]] and 'Not saved' in note, [result, shown])
            else: check('must reject failed write '+mode, False, result)
        A = await phone()
        B = await A.context.new_page()
        B.on('pageerror', lambda e: errs.append(str(e)))
        await B.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
        await B.wait_for_selector("body[data-ready='1']", timeout=45000)
        await until(B,"sfcT.trk.ready()")
        await A.evaluate("document.querySelector('#btnTrack').click()")
        await fixes(A,0,5)
        earlier, part = await snapshot(A)
        await fixes(A,5,2)
        before = await A.evaluate(STORED)
        liveA = await A.evaluate(tail)
        summary = await B.evaluate('file => sfcT.imp.restore(file)',earlier)
        after = await A.evaluate(STORED)
        liveB = await B.evaluate(tail)
        await A.close()
        await B.reload(wait_until='domcontentloaded')
        await B.wait_for_selector("body[data-ready='1']", timeout=45000)
        await until(B,"sfcT.trk.ready()")
        shown = await B.evaluate(STORED)
        points = next(iter(liveA.values()))['pts']
        recovered = await B.evaluate("async () => [sfcT.tracksNow, (await sfcT.trk.db.all()).tracks]")
        check('restore in another tab protects two newer live points',
              before == after and before['tail'] == 7 and liveA == liveB and summary['added']['track'] == 0 and
              len(recovered[0]) == 1 and recovered[0] == recovered[1] and recovered[0][0]['pts'] == points and
              recovered[0][0]['start'] == part['tracks'][0]['start'], [before,after,shown,summary,recovered])
        C = await phone()
        result = await C.evaluate("""async file => {
            const db = sfcT.trk.db, track = JSON.parse(file).tracks[0];
            const live = {start: track.start, from: 0, pts: track.pts.slice(0, 4), dist: .18};
            await db.piece(live);
            const sum = await sfcT.imp.restore(file);
            const state = await db.all();
            return [sum.added.track, state.tracks, JSON.stringify(state.live) === JSON.stringify([live])];
        }""", full_file)
        check('keep a live piece saved only in the database', result == [0, [], True], result)
        check("no page errors", not errs, errs[:3]); await b.close()
    print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0

if __name__ == "__main__": sys.exit(asyncio.run(main()))
