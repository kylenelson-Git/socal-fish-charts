"""v0.8.3: Ready for the boat
- Today has a "Ready for the boat" card: a checklist (map, water chart, wind and seas, currents, tides, your spots) and a
  Save for offline button
- the button refreshes the data and tide tables, then saves the map around the harbor out to the trip range (zooms 8 up to
  12, all within about 1,200 tiles) for the blue relief, the Bottom style in use, the chart and the depths, plus close-ups
  (zoom 13) around your own spots inside that range
- on the website the saved tiles end up in their own cache (sfc-keep), out of reach of the everyday cache's trimming, and the
  service worker serves them with no signal
- afterwards the checklist is all ticked and the button says Update

Map tiles are answered by this script (a tiny image), so no NOAA tile server is asked for anything.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v083.py http://127.0.0.1:8796/
"""
import asyncio, base64, json, re, sys
from playwright.async_api import async_playwright
import pathlib as _pl, sys as _sys
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent)); from fresh import fresh_data

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
TILE_HOSTS = ("gis.charttools.noaa.gov", "gis.ngdc.noaa.gov", "basemap.nationalmap.gov", "ibasemaps-api.arcgis.com")
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "sharp", "chartOp": .5, "cross": False, "cur": "off", "legMini": True, "port": 0, "planRange": 15}
MARKS = [{"id": "m1", "name": "Close one", "lat": 0, "lon": 0, "type": "fish", "t": "2026-12-01T15:00:00.000Z"},
         {"id": "m2", "name": "Far away", "lat": 34.0, "lon": -120.4, "type": "reef", "t": "2026-12-01T15:00:00.000Z"}]

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="allow")
        seen = []
        async def tile(route):
            u = route.request.url; seen.append(u)
            if "/identify" in u: await route.continue_(); return
            await route.fulfill(status=200, body=PNG, headers={"Content-Type": "image/png", "Access-Control-Allow-Origin": "*"})
        for h in TILE_HOSTS: await ctx.route(f"https://{h}/**", tile)
        await fresh_data(ctx)   # the chart as if just built, so its line can be ticked
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        port = await pg.evaluate("fetch('data/spots.json').then(r => r.json()).then(d => d.ports[0])")
        MARKS[0]["lat"], MARKS[0]["lon"] = round(port["lat"] - .05, 4), round(port["lon"] - .05, 4)   # about 4 nm off the harbor
        await pg.evaluate(f"""async () => {{ localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));
            localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.marks', {json.dumps(json.dumps(MARKS))});
            await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready; }}""")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
        check("service_worker_in_charge", await pg.evaluate("!!navigator.serviceWorker.controller"))
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(1500)
        LIST = "[...document.querySelectorAll('#boatList li')].map(l => l.innerText)"
        before = await pg.evaluate(LIST); btn0 = await pg.text_content("#boatGo")
        check("card_and_checklist", len(before) == 6 and "not saved yet" in before[0] and btn0 == "Save for offline", (before, btn0))

        seen.clear()
        await pg.click("#boatGo")
        for _ in range(300):
            if (await pg.text_content("#boatGo")) == "Update": break
            await pg.wait_for_timeout(200)
        after = await pg.evaluate(LIST); rec = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.boat'))")
        out["after"] = after; out["record"] = rec
        check("saved_and_ticked", (await pg.text_content("#boatGo")) == "Update" and rec and rec["nm"] == 15 and rec["near"] == 1 and rec["failed"] == 0 and all(x.startswith("✅") for x in after[:4]) and f"out to 15 nm" in after[0], (after, rec))
        check("tides_saved", after[4].startswith("✅"), after[4])
        relief = [u for u in seen if "exportImage" in u and "DEM_global_mosaic" in u and "format=tiff" not in u and "format=lerc" not in u]
        sharp = [u for u in relief if "Hillshade%22" in u and "ColorHillshade" not in u]; blue = [u for u in relief if "ColorHillshade%22" in u]
        chart = [u for u in seen if "charttools" in u]; depth = [u for u in seen if "gis.ngdc.noaa.gov" in u and ("format=tiff" in u or "format=lerc" in u)]   # the depth tiles (16-bit LERC since v0.10.0, TIFF before)
        out["counts"] = {"all": len(seen), "blue": len(blue), "sharp": len(sharp), "chart": len(chart), "depth": len(depth)}
        check("every_layer_saved", blue and sharp and chart and depth and len(seen) <= 1700, out["counts"])
        # zoom reach: the bbox widths say which zooms came (a z12 tile is 9,784 m wide; z13 half that)
        widths = sorted({round(float(m.group(3)) - float(m.group(1))) for u in blue for m in [re.search(r"bbox=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+),", u)] if m})
        out["blue_tile_widths_m"] = widths
        check("zooms_8_to_12_and_close_ups", any(abs(w - 156543) < 50 for w in widths) and any(abs(w - 9784) < 5 for w in widths) and any(abs(w - 4892) < 5 for w in widths), widths)
        kept = await pg.evaluate("""async () => { const k = await caches.open('sfc-keep'), t = await caches.open('sfc-tiles2'), kk = await k.keys(), tk = await t.keys();
            const inBoth = kk.filter(r => tk.some(x => x.url === r.url)).length; return { keep: kk.length, tiles: tk.length, inBoth, sample: kk.length ? kk[0].url : null }; }""")
        out["caches"] = {k: v for k, v in kept.items() if k != "sample"}
        check("tiles_moved_to_keep", kept["keep"] >= len(set(u for u in seen if "/identify" not in u)) * .95 and kept["inBoth"] == 0, kept)

        # no signal: the service worker answers the kept tiles
        await ctx.set_offline(True)
        got = await pg.evaluate("async u => { try { const r = await fetch(u, { mode: 'cors' }); return r.status; } catch (e) { return String(e); } }", kept["sample"])
        check("kept_tile_served_offline", got == 200, got)
        await ctx.set_offline(False)

        # a second save of the same area keeps them where they are
        await pg.click("#boatGo")
        for _ in range(300):
            if (await pg.text_content("#boatGo")) == "Update" and not await pg.evaluate("document.querySelector('#boatGo').disabled"): break
            await pg.wait_for_timeout(200)
        kept2 = await pg.evaluate("async () => (await (await caches.open('sfc-keep')).keys()).length")
        check("update_keeps_the_set", abs(kept2 - kept["keep"]) <= 2, (kept["keep"], kept2))
        check("no_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
