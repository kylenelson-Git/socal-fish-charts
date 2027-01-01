"""v0.9.8: USGS tiles on a slow connection, Relief smoothing, USGS bottom samples
- with the USGS tile list held back 4 s (past the 2.5 s wait) and NOAA's tiles slowed, zoom-14 tiles at Point Loma still end up
  from the USGS survey (before, a NOAA tile in flight when the list came stuck), and with the list quick they come from it at once
- bottom.json carries USGS samples (marked "u"), and a tap where one is nearest names it
- Relief draws close in without page errors (the smoothing runs on every tile)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v098.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:400]}"
    if not ok: fails.append(name)
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
ST = {"cur": "off", "places": False, "spots": False, "catches": False, "buoys": False, "bait": False, "mpa": False, "fm": False, "btype": True, "port": 3}

async def run_one(p, index_ms, noaa_ms):
    b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 760}, device_scale_factor=2, is_mobile=True, has_touch=True)
    await fresh_data(ctx)
    async def slow_index(route): await asyncio.sleep(index_ms / 1000); await route.continue_()
    async def slow_noaa(route): await asyncio.sleep(noaa_ms / 1000); await route.continue_()
    await ctx.route("**/data/usgs.json", slow_index); await ctx.route("**/DEM_global_mosaic/ImageServer/exportImage*", slow_noaa)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(ST))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.test', '1'); }}")
    pg = await ctx.new_page(); errs = []; reqs = []
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("request", lambda r: reqs.append(r.url))
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_function("() => (window.sfcT)", timeout=30000)
    await pg.evaluate(VIEW % (32.69, -117.262, 14)); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(14000)
    r = await pg.evaluate("[[2855,6616],[2855,6617],[2854,6616]].map(([x, y]) => SFCDepth.isUsgs(14, x, y))")
    return b, pg, errs, r, sum('tiles/usgs' in u for u in reqs)

async def run():
    async with async_playwright() as p:
        for ims, nms, name in ((4000, 1500, "list_late_noaa_slow"), (0, 0, "list_quick")):
            b, pg, errs, r, n = await run_one(p, ims, nms); out[name] = {"usgs": r, "requests": n}
            check(f"usgs_tiles_{name}", all(r) and n > 0, (r, n))
            if name == "list_quick":
                d = await pg.evaluate("fetch('data/bottom.json').then(r => r.json()).then(d => ({ n: d.pts.length, u: d.pts.filter(p => p[3] === 'u').length, usgs: d.source.usgs || '' }))")
                out["bottom_json"] = d; check("usgs_samples_in_data", d["u"] >= 3000 and "usSEABED" in d["usgs"], d)
                await pg.evaluate("sfcT.map.setView([32.86, -117.27], 14, { animate: false }), 0"); await pg.wait_for_timeout(2500)
                u = await pg.evaluate("(() => { const d = sfcT.BOT; const p = d.pts.find(p => p[3] === 'u' && p[0] > 32.84 && p[0] < 32.88 && p[1] > -117.30 && p[1] < -117.25); return p ? sfcT.bottomAt(p[0] + 0.00005, p[1]) : 'none'; })()")
                out["tap_usgs"] = u; check("tap_names_usgs", "USGS seafloor sample" in u, u)
                # this season's kelp (only when a kelp build is here: it's made weekly on GitHub, not kept in the repository)
                if await pg.evaluate("fetch('data/kelp.json').then(r => r.ok)"):
                    await pg.evaluate("sfcT.map.setView([32.670, -117.261], 16, { animate: false }), 0"); await pg.wait_for_timeout(5000)
                    await pg.click("#legend"); await pg.wait_for_timeout(500)
                    kk = await pg.evaluate("({ key: document.querySelector('#legend').innerText, words: document.querySelectorAll('.bta.kelp').length })")
                    pts = "[...Array(9)].flatMap((_, i) => [...Array(9)].map((_, j) => [32.6655 + i * 0.0012, -117.2625 + j * 0.00045]))"
                    await pg.evaluate(f"{pts}.forEach(([a, b]) => sfcT.bottomAt(a, b))"); await pg.wait_for_timeout(2000)
                    taps = await pg.evaluate(f"{pts}.map(([a, b]) => sfcT.bottomAt(a, b)).filter(t => t.includes('kelp canopy now'))")
                    out["kelp"] = {"key": "kelp now (satellite)" in kk["key"], "words": kk["words"], "taps": len(taps), "eg": taps[:1]}
                    check("kelp_drawn_named_and_tapped", "kelp now (satellite)" in kk["key"] and kk["words"] >= 1 and len(taps) >= 1, out["kelp"])
                else: out["kelp"] = "no kelp build here (skipped)"
            check(f"no_page_errors_{name}", not errs, errs[:3]); await b.close()
    for k, v in out.items(): print(k, v if isinstance(v, str) else json.dumps(v)[:300])
    print("FAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
asyncio.run(run())
