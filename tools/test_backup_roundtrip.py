"""Moving to another phone or computer: back up on one "device" (a browser profile), restore on a fresh one, and check that every
mark, route, track and catch (with its photo and conditions) came across, and that restoring twice doesn't duplicate anything.

    python3 -m http.server 8796 -d web &   then   python3 tools/test_backup_roundtrip.py http://127.0.0.1:8796/
"""
import asyncio, base64, io, json, sys, tempfile
from pathlib import Path
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
from PIL import Image

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"

def jpeg(color):
    b = io.BytesIO(); Image.new("RGB", (80, 60), color).save(b, "JPEG"); return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()

SEED = {"app": "socal-fish-charts", "v": 1, "exported": "2026-12-05T20:00:00Z",
        "marks": [{"name": "Kelp corner", "lat": 32.81234, "lon": -117.29876, "type": "pin"}, {"name": "Deep rock", "lat": 32.70111, "lon": -117.35222, "type": "pin"}],
        "routes": [{"id": "r1", "name": "Run to the 9", "pts": [[32.71, -117.23], [32.65, -117.44]], "t": "2026-12-01"}],
        "tracks": [{"id": "k1", "name": "Saturday drift", "start": 1764950000000, "pts": [[32.66, -117.42, 0, 1.2], [32.661, -117.421, 60, 1.1]], "dist": 0.1, "dur": 60}],
        "log": [{"id": "c1", "v": 1, "t": "2026-11-30T15:20:00Z", "lat": 32.80111, "lon": -117.30222, "species": "Calico bass", "count": 3, "kept": "released",
                 "size": {"v": 4.5, "u": "lb"}, "bait": "Swimbait", "notes": "on the edge", "photo": "p1", "cond": {"moon": {"name": "Full", "lit": 99}, "sstF": 71.8}},
                {"id": "c2", "v": 1, "t": "2026-12-02T16:00:00Z", "lat": 32.70111, "lon": -117.35222, "species": "Conditions only", "count": 0, "kept": None, "obs": True,
                 "seen": {"cur": "downhill", "str": "strong"}, "photo": None, "cond": {}}],
        "photos": {"p1": jpeg((200, 60, 40))}}

READ = """async () => {
  const log = await new Promise(r => { const q = indexedDB.open('sfc', 1); q.onsuccess = () => { const g = q.result.transaction('log').objectStore('log').getAll(); g.onsuccess = () => r(g.result); }; q.onerror = () => r([]); });
  const photos = await new Promise(r => { const q = indexedDB.open('sfc', 1); q.onsuccess = () => { const g = q.result.transaction('photos').objectStore('photos').getAll(); g.onsuccess = () => r(g.result.map(b => b.size)); }; q.onerror = () => r([]); });
  const get = k => JSON.parse(localStorage.getItem('sfc.' + k) || '[]');
  const tracks = await new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onerror = () => r([]); q.onsuccess = () => { const g = q.result.transaction('tracks').objectStore('tracks').getAll(); g.onsuccess = () => { q.result.close(); r(g.result); }; }; });   // tracks live in the larger database since Dec 23, 2026
  return { marks: get('marks').map(m => [m.name, m.lat, m.lon]), routes: get('routes').map(x => [x.name, x.pts.length]), tracks: tracks.map(x => [x.name, x.pts.length]),
           log: log.map(e => [e.species, e.count, e.kept, !!e.photo, e.obs || false, e.seen ? e.seen.cur : null, e.cond && e.cond.sstF || null]).sort(), photos };
}"""

# v0.18.4: every field, not only names and counts (the Dec 8 review: "the round trip compares names and counts")
READ_FULL = """async () => {
  const log = await new Promise(r => { const q = indexedDB.open('sfc', 1); q.onsuccess = () => { const g = q.result.transaction('log').objectStore('log').getAll(); g.onsuccess = () => r(g.result); }; q.onerror = () => r([]); });
  const get = k => JSON.parse(localStorage.getItem('sfc.' + k) || '[]'), by = k => (a, b) => String(a[k]).localeCompare(String(b[k]));
  const tracks = await new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onerror = () => r([]); q.onsuccess = () => { const g = q.result.transaction('tracks').objectStore('tracks').getAll(); g.onsuccess = () => { q.result.close(); r(g.result); }; }; });   // tracks live in the larger database since Dec 23, 2026
  return { marks: get('marks').sort(by('name')), routes: get('routes').sort(by('name')), tracks: tracks.sort(by('name')), log: log.sort(by('id')) };
}"""
def lost(seed, got, path=""):
    """Every key and value in the seeded item must still be there after a restore (the app may add fields, never drop or change them)."""
    out = []
    if isinstance(seed, dict):
        if not isinstance(got, dict): return [f"{path}: {got!r}"]
        for k, v in seed.items(): out += lost(v, got.get(k, "<missing>"), f"{path}.{k}")
    elif isinstance(seed, list):
        if not isinstance(got, list) or len(got) != len(seed): return [f"{path}: length {len(got) if isinstance(got, list) else got!r} vs {len(seed)}"]
        for i, v in enumerate(seed): out += lost(v, got[i], f"{path}[{i}]")
    elif isinstance(seed, float): out += [] if isinstance(got, (int, float)) and abs(got - seed) < 1e-9 else [f"{path}: {got!r} vs {seed!r}"]
    elif path.endswith(".photo"): out += [] if bool(seed) == bool(got) else [f"{path}: {got!r} vs {seed!r}"]   # a restored photo gets a new id
    elif path.endswith(".t") and isinstance(seed, str) and "T" in seed: out += [] if str(got).replace(".000Z", "Z") == seed else [f"{path}: {got!r} vs {seed!r}"]   # same instant
    elif seed != got: out.append(f"{path}: {got!r} vs {seed!r}")
    return out

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    tmp = Path(tempfile.mkdtemp()); seed = tmp / "seed.json"; seed.write_text(json.dumps(SEED))
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def device():
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, accept_downloads=True)
            pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text and "blocked by CORS policy" not in m.text else None)   # (an outside service answering badly is not this app's error: NOAA's tide service did on Dec 9)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
            await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(500)
            return ctx, pg, errs
        async def restore(pg, path):
            if await pg.evaluate("document.querySelector('#setCard').hidden"): await pg.evaluate("document.querySelector('#btnSet').click()"); await pg.wait_for_timeout(300)   # (0.36.53: a restore leaves you in Settings)
            async with pg.expect_file_chooser() as fc: await pg.click("#setRestore")
            await (await fc.value).set_files(str(path))
            for _ in range(80):
                t = await pg.text_content("#toast") or ""
                if "Restored" in t: return t
                await pg.wait_for_timeout(250)
            return await pg.text_content("#toast")

        # phone A has the data
        ctxA, A, errA = await device()
        out["A_restore"] = await restore(A, seed); await A.wait_for_timeout(1000)
        a = await A.evaluate(READ); out["A"] = a
        if await A.evaluate("document.querySelector('#setCard').hidden"): await A.evaluate("document.querySelector('#btnSet').click()"); await A.wait_for_timeout(300)   # (0.36.53: a restore leaves you in Settings)
        async with A.expect_download() as dl: await A.click("#setBackup")
        f = tmp / "backup.json"; await (await dl.value).save_as(str(f))
        bk = json.loads(f.read_text()); out["backup_file"] = {k: len(v) if isinstance(v, (list, dict)) else v for k, v in bk.items()}
        check("backup_has_everything", len(bk["marks"]) == 2 and len(bk["routes"]) == 1 and len(bk["tracks"]) == 1 and len(bk["log"]) == 2 and len(bk["photos"]) == 1, out["backup_file"])

        # phone or computer B starts empty and restores the file
        ctxB, B, errB = await device()
        empty = await B.evaluate(READ)
        check("B_starts_empty", not empty["marks"] and not empty["log"], empty)
        out["B_restore"] = await restore(B, f); await B.wait_for_timeout(1000)
        bb = await B.evaluate(READ); out["B"] = bb
        check("same_marks", bb["marks"] == a["marks"], (a["marks"], bb["marks"]))
        check("same_routes_tracks", bb["routes"] == a["routes"] and bb["tracks"] == a["tracks"], (bb["routes"], bb["tracks"]))
        check("same_catches_and_conditions", bb["log"] == a["log"], (a["log"], bb["log"]))
        check("photo_came_across", len(bb["photos"]) == 1 and bb["photos"][0] > 500, bb["photos"])
        fa, fb = await A.evaluate(READ_FULL), await B.evaluate(READ_FULL)
        for f_ in (fa, fb):
            for e in f_["log"]: e["photo"] = bool(e.get("photo"))   # each restore gives a photo a new id
        check("every_field_same_on_both_phones", json.dumps(fa, sort_keys=True) == json.dumps(fb, sort_keys=True), [k for k in fa if json.dumps(fa[k], sort_keys=True) != json.dumps(fb[k], sort_keys=True)])
        key = lambda k: (lambda x: str(x.get("id" if k == "log" else "name")))
        dropped = [d for k in ("marks", "routes", "tracks", "log") for d in lost(sorted(SEED[k], key=key(k)), sorted(fb[k], key=key(k)), k)]
        check("no_seeded_field_lost_or_changed", not dropped, dropped[:6])
        out["B_restore_again"] = await restore(B, f); await B.wait_for_timeout(1000)
        b2 = await B.evaluate(READ)
        check("restore_twice_no_duplicates", len(b2["marks"]) == 2 and len(b2["log"]) == 2 and len(b2["photos"]) == 1, b2)
        check("no_page_errors", not errA and not errB, (errA + errB)[:3])
        await b.close()
    print(json.dumps(out, indent=1, default=str))
    print("FAILED:" if fails else "ALL PASS", fails)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
