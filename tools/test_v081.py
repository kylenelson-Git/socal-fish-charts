"""v0.8.1: Send to plotter
- Mine has a full-width "Send to plotter" button; tapping it opens a box that says what goes in the file and offers
  GPX (chartplotters) and KML (Google Earth)
- the GPX holds every spot, route and track in the order the format wants (waypoints, routes, tracks) and reads back as XML;
  the KML has a point per spot and a line per route and track, longitude first
- with nothing saved, the box says so and both buttons are off

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v081.py http://127.0.0.1:8796/
"""
import asyncio, json, sys
import xml.etree.ElementTree as ET
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
MARKS = [{"id": "a1", "name": "Kelp & edge <N>", "lat": 32.71234, "lon": -117.27891, "type": "kelp", "t": "2026-12-01T15:00:00.000Z"},
         {"id": "a2", "name": "Rock pile", "lat": 32.8, "lon": -117.3, "type": "reef", "t": "2026-12-02T15:00:00.000Z"}]
ROUTES = [{"id": "r1", "name": "Out to the 9", "pts": [[32.72, -117.24], [32.6, -117.3], [32.43, -117.25]], "t": "2026-12-02T10:00:00.000Z"}]
TRACKS = [{"id": "t1", "name": "Sunday drift", "start": 1796560000000, "pts": [[32.7, -117.3, 0], [32.701, -117.301, 60], [32.702, -117.302, 120]], "dist": 0.15, "dur": 120}]

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def page(seed):
            ctx = await b.new_context(service_workers="block", viewport={"width": 1280, "height": 860}, accept_downloads=True, timezone_id="America/Los_Angeles")
            await ctx.add_init_script("localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now()));" + (f"localStorage.setItem('sfc.marks', {json.dumps(json.dumps(MARKS))}); localStorage.setItem('sfc.routes', {json.dumps(json.dumps(ROUTES))}); localStorage.setItem('sfc.tracks', {json.dumps(json.dumps(TRACKS))});" if seed else ""))
            pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
            pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1200)
            await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(500)
            return pg, errs
        pg, errs = await page(True)
        btn = await pg.evaluate("(() => { const b = document.querySelector('#gpxBtn'), p = document.querySelector('#p-marks'); return { text: b.textContent.trim(), wide: b.offsetWidth >= p.clientWidth * .8, box: document.querySelector('#plotBox').hidden }; })()")
        check("send_to_plotter_button", "Send my spots to" in btn["text"] and btn["wide"] and btn["box"], btn)   # (called "Send to plotter" until v0.15)
        await pg.click("#gpxBtn"); await pg.wait_for_timeout(300)
        what = await pg.inner_text("#plotWhat")
        check("says_what_goes", what == "One file with 2 spots, 1 route and 1 track.", what)
        async with pg.expect_download() as dl: await pg.click("#plotGpx")
        d = await dl.value; gpx = open(await d.path(), encoding="utf-8").read()
        ns = {"g": "http://www.topografix.com/GPX/1/1"}; root = ET.fromstring(gpx)
        order = [c.tag.split("}")[1] for c in root]
        check("gpx_name_and_order", d.suggested_filename == "my-fishing-spots.gpx" and order == ["wpt", "wpt", "rte", "trk"], (d.suggested_filename, order))
        w = root.findall("g:wpt", ns)
        check("gpx_spots", w[0].get("lat") == "32.71234" and w[0].get("lon") == "-117.27891" and w[0].find("g:name", ns).text == "Kelp & edge <N>" and w[0].find("g:sym", ns).text == "Kelp", ET.tostring(w[0])[:200])
        check("gpx_route_and_track", len(root.findall("g:rte/g:rtept", ns)) == 3 and len(root.findall("g:trk/g:trkseg/g:trkpt", ns)) == 3 and root.find("g:trk/g:trkseg/g:trkpt/g:time", ns).text.endswith("Z"))
        async with pg.expect_download() as dl: await pg.click("#plotKml")
        d = await dl.value; kml = open(await d.path(), encoding="utf-8").read(); k = {"k": "http://www.opengis.net/kml/2.2"}; kroot = ET.fromstring(kml)
        pts = kroot.findall(".//k:Placemark/k:Point/k:coordinates", k); lines = kroot.findall(".//k:Placemark/k:LineString/k:coordinates", k)
        check("kml_points_and_lines", d.suggested_filename == "my-fishing-spots.kml" and len(pts) == 2 and pts[0].text == "-117.27891,32.71234,0" and len(lines) == 2 and lines[0].text.startswith("-117.24,32.72,0 "), (len(pts), len(lines)))
        check("no_errors", not errs, errs[:3]); await pg.context.close()

        pg, errs = await page(False)
        await pg.click("#gpxBtn"); await pg.wait_for_timeout(300)
        empty = await pg.evaluate("({ what: document.querySelector('#plotWhat').textContent, off: document.querySelector('#plotGpx').disabled && document.querySelector('#plotKml').disabled })")
        check("nothing_saved_yet", "Nothing to send yet" in empty["what"] and empty["off"], empty)
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
