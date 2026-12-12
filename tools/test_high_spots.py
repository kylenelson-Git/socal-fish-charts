"""High-spot finder check against the named fathom spots: each "the NNN" is a high spot whose top is about NNN fathoms deep.
For every spot with a known top, center the map on it at zooms 12 and 13 and see whether the finder puts a high spot within
0.5 nm, and how close its top depth is to the spot's. Also screenshots of inshore reef areas and page errors."""
import asyncio, json, math, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8797/"
def nm(a, b, c, d): return math.hypot((a - c) * 60, (b - d) * 60 * math.cos(math.radians(a)))
async def run():
    spots = json.load(open("web/data/spots.json"))["spots"]
    targets = []
    for s in spots:
        m = re.search(r"top ≈?(\d+) fm|≈(\d+) fm top|(\d+) fm top", (s.get("dep") or "")) or re.search(r"≈(\d+) fm", s.get("dep") or "")
        if m: fm = int(next(g for g in m.groups() if g)); targets.append((s["n"], s["lat"], s["lon"], fm * 6))
    out = {"targets": len(targets), "results": []}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.add_init_script("window.__hs = []; window.addEventListener('sfc-highspots', e => window.__hs.push(e.detail));")
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=45000); await pg.wait_for_timeout(3500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.click("#presets [data-preset=rocks]"); await pg.wait_for_timeout(300)
        await pg.click("#sheetClose"); await pg.wait_for_timeout(300)
        for name, la, lo, top in targets:
            row = {"spot": name, "expect_ft": top}
            for z in (12, 13):
                await pg.evaluate("window.__hs = []")
                await pg.evaluate("([lat,lon,z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', {detail:{lat,lon,z}}))", [la, lo, z])
                for _ in range(40):
                    await pg.wait_for_timeout(500)
                    got = await pg.evaluate("window.__hs.length ? window.__hs[window.__hs.length - 1] : null")
                    if got: break
                if not got: row[f"z{z}"] = "no result"; continue
                best = min(got["list"], key=lambda h: nm(la, lo, h["lat"], h["lon"]), default=None)
                row[f"z{z}"] = (None if not best else {"nm": round(nm(la, lo, best["lat"], best["lon"]), 2), "top_ft": round(best["top"]), "rise_ft": round(best["rise"]), "found": len(got["list"]), "zs": got["z"]})
            out["results"].append(row)
        # inshore reef areas: screenshots with the finder and steep edges on
        for tag, la, lo, z in (("ptloma_kelp", 32.695, -117.270, 15), ("lajolla_canyon", 32.865, -117.265, 14), ("dana_pt_headland", 33.455, -117.712, 15), ("the_43", 32.655, -117.97167, 13)):
            await pg.evaluate("window.__hs = []")
            await pg.evaluate("([lat,lon,z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', {detail:{lat,lon,z}}))", [la, lo, z])
            await pg.wait_for_timeout(7000)
            got = await pg.evaluate("window.__hs.length ? window.__hs[window.__hs.length - 1] : null")
            out[tag] = {"found": len(got["list"]) if got else None, "top5": [(round(h["top"]), round(h["rise"])) for h in (got["list"][:5] if got else [])]}
            await pg.screenshot(path=f"/tmp/hs/{tag}.png")
        out["errors"] = errs[:5]
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
asyncio.run(run())
