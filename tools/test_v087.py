"""v0.8.7: save the whole map offline
- Today › Ready for the boat has "Save the whole map": a first tap says how big it is (MB and tiles), a second starts it
- it asks for every tile of the app's area at zooms 7-10, zoom 11 where there's water, and zoom 12 only over water shallower
  than 1,000 ft (so the deep San Clemente Basin is skipped and Point Loma's kelp beds are in), for relief, chart and depths
- the tiles end up in their own cache (sfc-keep-all) and the service worker serves them with no signal
- it can be stopped (the checklist then says how much is saved) and Remove deletes the saved map

Map tiles are answered by this script (a tiny image), so no NOAA tile server is asked for anything.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v087.py http://127.0.0.1:8796/
"""
import asyncio, base64, json, math, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
HOSTS = ("gis.charttools.noaa.gov", "gis.ngdc.noaa.gov", "basemap.nationalmap.gov", "ibasemaps-api.arcgis.com")
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "chartOp": .5, "cross": False, "cur": "off", "legMini": True, "port": 0}
def xmin12(lat, lon):   # the left edge (EPSG:3857 m) of the zoom-12 tile holding a point, as the relief URL writes it
    x = math.floor((lon + 180) / 360 * 4096); return f"bbox={-20037508.342789244 + x * 40075016.68557849 / 4096:.1f},"
def ymax12(lat):
    y = math.floor((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 4096); return f",{20037508.342789244 - y * 40075016.68557849 / 4096:.1f}&bboxSR"

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="allow")
        await fresh_data(ctx); seen = []
        async def tile(route):
            seen.append(route.request.url)
            await route.fulfill(status=200, body=PNG, headers={"Content-Type": "image/png", "Access-Control-Allow-Origin": "*"})
        for h in HOSTS: await ctx.route(f"https://{h}/**", tile)
        pg = await ctx.new_page(); pg.set_default_timeout(60000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.evaluate(f"""async () => {{ localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));
            localStorage.setItem('sfc.bkNudge', String(Date.now())); await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready; }}""")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        seen.clear()
        await pg.click("#wholeGo"); await pg.wait_for_timeout(500)
        t = await pg.text_content("#toast"); out["first_tap"] = t
        m = re.search(r"about (\d+) MB \(([\d,]+) map tiles\)", t or "")
        check("first_tap_says_size", m and "Tap again" in t and len(seen) == 0, t)
        total = int(m.group(2).replace(",", "")) if m else 0
        await pg.click("#wholeGo")
        started = (await pg.text_content("#wholeGo")).startswith("Stop (")
        for _ in range(1500):
            if (await pg.text_content("#wholeGo")) == "🗺️ Save the whole map": break
            await pg.wait_for_timeout(200)
        rec = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.wholeMap'))"); out["record"] = rec
        check("second_tap_starts", started)
        check("saved_all", rec and rec["n"] == total and not rec["stopped"], rec)
        relief = [u for u in seen if "exportImage" in u and "format=tiff" not in u and "format=lerc" not in u and "DEM_global_mosaic" in u]
        widths = {}
        for u in relief:
            mm = re.search(r"bbox=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+),", u); w = round(float(mm.group(3)) - float(mm.group(1)))
            widths[w] = widths.get(w, 0) + 1
        out["relief_tiles_by_width"] = widths
        z12 = [u for u in relief if abs(float(re.search(r"bbox=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+),", u).group(3)) - float(re.search(r"bbox=(-?[\d.]+),", u).group(1)) - 9783.9) < 1]
        check("z12_only_some", 200 < len(z12) < 3306 and widths.get(313086) == 6 and widths.get(19568, 0) > 500, (len(z12), widths))   # (v0.18: the wider chart takes 6 zoom-7 tiles)
        has = lambda lat, lon: any(xmin12(lat, lon) in u and ymax12(lat) in u for u in z12)
        check("deep_basin_skipped", not has(32.55, -118.05))
        check("point_loma_kelp_in", has(32.68, -117.27))
        chart = [u for u in seen if "charttools" in u]; depth = [u for u in seen if "format=tiff" in u or "format=lerc" in u]   # LERC since v0.10.0
        check("chart_and_depths", len(chart) > 100 and len(depth) > 500, (len(chart), len(depth)))
        kept = await pg.evaluate("async () => (await (await caches.open('sfc-keep-all')).keys()).length")
        check("own_cache", kept >= total * .98, (kept, total))
        await ctx.set_offline(True)
        u0 = z12[0] if z12 else (relief or ['https://gis.ngdc.noaa.gov/x'])[-1]
        got = await pg.evaluate("async u => { try { return (await fetch(u, { mode: 'cors' })).status; } catch (e) { return String(e); } }", u0)
        check("served_offline", got == 200, got)
        await ctx.set_offline(False)
        lst = await pg.evaluate("[...document.querySelectorAll('#boatList li')].map(l => l.innerText)")
        check("checklist_line", any(x.startswith("✅ Whole map saved") for x in lst) and await pg.is_visible("#wholeDel"), lst)
        # Remove
        await pg.click("#wholeDel"); await pg.click("#wholeDel"); await pg.wait_for_timeout(800)
        gone = await pg.evaluate("async () => ({ caches: await caches.keys(), rec: localStorage.getItem('sfc.wholeMap') })")
        check("remove_deletes", "sfc-keep-all" not in gone["caches"] and gone["rec"] is None, gone)
        # Stop part way
        await pg.click("#wholeGo"); await pg.wait_for_timeout(300); await pg.click("#wholeGo")
        for _ in range(200):
            if (await pg.text_content("#wholeGo")).startswith("Stop ("): break
            await pg.wait_for_timeout(50)
        await pg.click("#wholeGo")
        for _ in range(1500):
            if (await pg.text_content("#wholeGo")) == "🗺️ Save the whole map": break
            await pg.wait_for_timeout(200)
        rec2 = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.wholeMap'))"); lst2 = await pg.evaluate("[...document.querySelectorAll('#boatList li')].map(l => l.innerText)")
        check("stop_part_way", rec2 and rec2["stopped"] and rec2["n"] < total and any("% saved" in x for x in lst2), (rec2, lst2))
        check("no_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
