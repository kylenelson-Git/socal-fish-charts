"""A backup made while a track is being recorded holds the points so far, and the recording goes on untouched. Restoring that file never makes a
second track, never touches the recording under way, and never replaces a longer track with a shorter one. Invented positions.
    python3 tools/run_gate.py --only test_backup_recording.py"""
import asyncio, json, sys, tempfile
from pathlib import Path
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
GPS = """(() => { let on = null, id = 0; const g = { watchPosition: ok => { on = ok; return ++id; }, clearWatch: () => {}, getCurrentPosition: () => {} };
  Object.defineProperty(navigator, 'geolocation', { value: g, configurable: true }); try { delete Navigator.prototype.canShare; } catch (e) {}
  window.fix = (lat, lon) => on({ timestamp: Date.now(), coords: { latitude: lat, longitude: lon, accuracy: 6, speed: null, heading: null } });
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
    tmp = Path(tempfile.mkdtemp())
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        errs = []
        async def phone():
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, accept_downloads=True)
            await ctx.add_init_script(GPS); pg = await ctx.new_page(); pg.set_default_timeout(30000); pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
            return pg
        async def fixes(pg, first, n):
            for i in range(first, first + n): await pg.evaluate(f"fix({32.6 + i * .001:.4f}, -117.5)")
        async def backup(pg, name):
            async with pg.expect_download() as dl: await pg.evaluate("document.querySelector('#setBackup').click()")
            f = tmp / name; await (await dl.value).save_as(str(f)); return f, json.loads(f.read_text())
        async def restore(pg, f):
            await pg.evaluate("document.querySelector('#toast').textContent = ''")
            async with pg.expect_file_chooser() as fc: await pg.evaluate("document.querySelector('#setRestore').click()")
            await (await fc.value).set_files(str(f)); await until(pg, "/restored|already/i.test(document.querySelector('#toast').textContent)")
            return await pg.text_content("#toast")

        A = await phone()
        await A.evaluate("document.querySelector('#btnTrack').click()"); await fixes(A, 0, 1)
        _, one = await backup(A, "one.json"); check("one position is no track yet", one["tracks"] == [], one["tracks"])
        await fixes(A, 1, 4); start = await A.evaluate("Object.keys(localStorage).find(k => k.startsWith('sfc.tail.')).split('.')[2]")
        part_file, part = await backup(A, "part.json"); got = part["tracks"]
        check("the points so far are in the backup", len(got) == 1 and len(got[0]["pts"]) == 5 and str(got[0]["start"]) == start and got[0]["name"].startswith("Track ") and .2 < got[0]["dist"] < .3, got)
        check("its words count it", "1 track," in (await A.text_content("#toast") or ""), await A.text_content("#toast"))
        now = await A.evaluate(STORED); check("the recording isn't saved or ended by it", now["shown"] == [] and now["tail"] == 5 and await A.is_visible("#recPill"), now)

        gapped = json.loads(json.dumps(part)); gapped["tracks"][0].update(id="gap1", start=1764950000000); gapped["tracks"][0]["pts"][3] = [*gapped["tracks"][0]["pts"][3][:4], "gap"]
        gap_file = tmp / "gap.json"; gap_file.write_text(json.dumps(gapped)); G = await phone(); await restore(G, gap_file)
        check("a gap in a track is still a gap after a restore", await G.evaluate("sfcT.tracksNow[0].pts.map(p => p[4] || '').join()") == ",,,gap,", await G.evaluate("sfcT.tracksNow[0].pts"))

        await fixes(A, 5, 2); await restore(A, part_file); now = await A.evaluate(STORED)
        check("restored during the recording: no second track, no point lost", now["shown"] == [] and now["tracks"] == [] and now["tail"] == 7, now)
        await fixes(A, 7, 1); await A.evaluate("document.querySelector('#btnTrack').click()"); await until(A, "sfcT.tracksNow.length === 1"); await until(A, "/Saved Track/.test(document.querySelector('#toast').textContent)")
        now = await A.evaluate(STORED); check("stopped: one track with every point", [t[2] for t in now["tracks"]] == [8] and [t[2] for t in now["shown"]] == [8], now)
        await restore(A, part_file); now = await A.evaluate(STORED); check("restored after it: the longer track stays", [t[2] for t in now["tracks"]] == [8] and [t[2] for t in now["shown"]] == [8], now)
        full_file, full = await backup(A, "full.json"); check("the next backup has the whole track once", [len(t["pts"]) for t in full["tracks"]] == [8], full["tracks"])

        B = await phone(); await restore(B, part_file); now = await B.evaluate(STORED); check("another phone gets the first part", [t[2] for t in now["tracks"]] == [5], now)
        await restore(B, full_file); await B.wait_for_timeout(300); now = await B.evaluate(STORED); check("and the whole track from the later backup, once", [t[2] for t in now["tracks"]] == [8] and [t[2] for t in now["shown"]] == [8], now)
        await restore(B, part_file); await B.wait_for_timeout(300); now = await B.evaluate(STORED); check("and keeps it when the first is opened again", [t[2] for t in now["tracks"]] == [8], now)
        await B.reload(wait_until="domcontentloaded"); await B.wait_for_selector("body[data-ready='1']", timeout=45000); await until(B, "sfcT.tracksNow.length > 0")
        now = await B.evaluate(STORED); check("also after the app opens again", [t[2] for t in now["shown"]] == [8], now)
        check("no page errors", not errs, errs[:3]); await b.close()
    print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0

if __name__ == "__main__": sys.exit(asyncio.run(main()))
