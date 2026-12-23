"""v0.16: Baja to Cabo, and hurricanes
- the map pans and zooms out (zoom 6) down past Cabo; the Baja file loads only once the map goes south of Ensenada (or to the
  Sea of Cortez, which it covers up to San Felipe)
- water temperature: NASA's MUR map colors Baja's water and stops at its coastline; across the strip where the chart's own map
  and Baja's both reach (30.30-30.45 N) the temperature runs on with no step; the color scale fits Baja when it's on screen and
  is unchanged at home; the readout names the source (MUR, no buoys to check it)
- the current: the Navy model's drift in the readout, said to be a rough guide with its score off San Diego; its 3-day strip;
  hollow arrows over Baja's water
- wind and seas: the Baja grid in the tap readout (the National Hurricane Center's forecast) and colors on the wind map
- a spot pasted with Cabo's coordinates is read; Chart view in Mexico says once that NOAA's charts stop at the border
- hurricanes (tools/fixtures/storms_test.json, a made-up storm off Cabo, served as if just built): label, track and cone on the
  map; the header names it when it's near the screen; Today has NHC's link; a tap inside the cone says so; a file over 12
  hours old shows nothing

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v160.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, gzip, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = pathlib.Path(__file__).resolve().parent / "fixtures"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False, "stretch": True}
SEED = f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }}"
VIEW = "([a, b, z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: a, lon: b, z}}))"
NOWH = int(dt.datetime.now(dt.timezone.utc).timestamp() // 3600)
BAJA = json.loads(gzip.open(FIX / "baja_test.json.gz").read()); BAJA["c"]["h0"] = NOWH - NOWH % 3   # the model's first frame: this hour, as a fresh build has it
STORMS = json.load(open(FIX / "storms_test.json"))
# colored pixels on a pane's canvases inside the screen box [x0, y0, x1, y1] (CSS px)
PIX = """([pane, x0, y0, x1, y1]) => { let n = 0; for (const c of document.querySelectorAll(`.leaflet-${pane}-pane canvas`)) { if (!c.width) continue; const r = c.getBoundingClientRect(); if (r.right < x0 || r.left > x1 || r.bottom < y0 || r.top > y1) continue;
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, sx = c.width / r.width;
  for (let y = 0; y < c.height; y += 4) for (let x = 0; x < c.width; x += 4) { const X = r.left + x / sx, Y = r.top + y / sx; if (X < x0 || X > x1 || Y < y0 || Y > y1) continue; if (d[(y * c.width + x) * 4 + 3] > 40) n++; } } return n; }"""
# alpha of the water layer at a place (-1: no tile there)
ALPHA = """([lat, lon]) => { const p = sfcT.map.latLngToContainerPoint([lat, lon]), m = sfcT.map.getContainer().getBoundingClientRect(), X = m.left + p.x, Y = m.top + p.y;
  for (const c of document.querySelectorAll('.leaflet-water-pane canvas')) { const r = c.getBoundingClientRect(); if (X < r.left || X >= r.right || Y < r.top || Y >= r.bottom || !c.width) continue;
    const sx = c.width / r.width, d = c.getContext('2d').getImageData(Math.floor((X - r.left) * sx), Math.floor((Y - r.top) * sx), 1, 1).data; return d[3]; } return -1; }"""

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx); await ctx.add_init_script(SEED)
        storm_built = {"t": dt.datetime.now(dt.timezone.utc)}
        async def storms(route):
            d = {**STORMS, "built": storm_built["t"].strftime("%Y-%m-%dT%H:%MZ")}
            await route.fulfill(status=200, body=json.dumps(d), headers={"content-type": "application/json"})
        await ctx.route("**/data/storms.json*", storms)
        asked = []
        async def baja(route):
            asked.append(1); await route.fulfill(status=200, body=json.dumps(BAJA), headers={"content-type": "application/json"})
        await ctx.route("**/data/baja.json*", baja)
        await ctx.route("https://api.weather.gov/alerts/**", lambda r: r.fulfill(status=200, body='{"features": []}', headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"}))   # no NWS warning in the way
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(2500)

        # home first: the color scale there, and no Baja file asked for yet
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(600)
        await pg.evaluate(VIEW, [32.85, -117.45, 9]); await pg.wait_for_timeout(1500)
        home_range = await pg.evaluate("sfcT.range")
        check("baja_waits_until_needed", not asked and await pg.evaluate("sfcT.BT === null"), asked)
        check("zoom_out_to_6", await pg.evaluate("sfcT.map.getMinZoom()") == 6)

        # south: Cabo
        await pg.evaluate(VIEW, [23.05, -109.95, 8]); await pg.wait_for_timeout(3500)
        c = await pg.evaluate("(() => { const c = sfcT.map.getCenter(); return [c.lat, c.lng]; })()")
        check("map_reaches_cabo", abs(c[0] - 23.05) < .3 and abs(c[1] + 109.95) < .3, c)
        check("baja_loaded", len(asked) == 1 and await pg.evaluate("!!sfcT.BT && !!sfcT.BC"), asked)
        t = await pg.evaluate("[sfcT.temp(22.75, -110.1), sfcT.temp(23.6, -111.6), sfcT.temp(24.2, -110.3), sfcT.temp(31.0, -114.6)]")   # off Cabo, off Mag Bay's south end, the Bay of La Paz, off San Felipe
        check("baja_temps", all(v is not None and 55 < v < 90 for v in t), t)
        check("chart_keeps_its_own_water", await pg.evaluate("Math.abs(sfcT.temp(31.5, -117.0) - sfcT.temp(31.5, -117.0)) < 1e-9 && !sfcT.bajaTempHere(31.5, -117.0) && sfcT.bajaTempHere(31.0, -114.6)"))
        px = await pg.evaluate(PIX, ["water", 0, 120, 390, 700])
        check("water_colored_in_baja", px > 3000, px)
        a_land, a_sea = await pg.evaluate(ALPHA, [23.75, -110.05]), await pg.evaluate(ALPHA, [22.55, -110.3])   # inland from Todos Santos / out past the Cape
        check("coastline_cuts_land", a_land == 0 and a_sea > 100, (a_land, a_sea))
        rng = await pg.evaluate("sfcT.range"); bt = await pg.evaluate("sfcT.BT.range")
        check("color_scale_fits_baja", rng[0] >= bt[0] - 1.5 and rng[1] <= bt[1] + 1.5 and rng != home_range, (rng, bt, home_range))
        lines = await pg.evaluate("(() => { let n = 0; sfcT.map.eachLayer(l => { if (l instanceof L.Polyline && !(l instanceof L.Polygon) && l.getLatLngs().length && l.getLatLngs()[0].lat < 30) n++; }); return n; })()")
        check("baja_breaks_and_degree_lines", lines > 20, lines)

        # the seam: no step where the chart's own map hands over to Baja's
        seam = await pg.evaluate("[...Array(19)].map((_, i) => sfcT.temp(30.27 + i * .01, -116.7))")
        steps = [abs(b - a) for a, b in zip(seam, seam[1:]) if a is not None and b is not None]
        check("no_seam_at_30_3", len(steps) >= 15 and max(steps) < .6, [round(v, 2) if v else v for v in seam])

        # the readout
        await pg.evaluate("(() => { const m = sfcT.map, p = m.latLngToContainerPoint([22.75, -110.1]); m.fire('click', { latlng: L.latLng(22.75, -110.1), containerPoint: p, layerPoint: m.containerPointToLayerPoint(p) }); })()")
        await pg.wait_for_timeout(800)
        ro = await pg.evaluate("document.querySelector('#readout').textContent")   # (the fine print is folded under More)
        check("readout_names_mur", "NASA’s satellite blend (MUR)" in ro and "no buoy this far south" in ro, ro[:400])
        check("readout_navy_current", "Navy" in ro and ("rough guide" in ro or "coin toss" in ro) and "% of the time" in ro and "≈" in ro, ro[:900])
        check("readout_current_strip", await pg.evaluate("!!document.querySelector('#rdCur .fcbox') && /Navy model’s drift ahead/.test(document.querySelector('#rdCur .fcbox').innerText) && document.querySelectorAll('#rdCur .fcc').length >= 4"))
        check("readout_mexican_waters", "Mexican waters" in ro)
        check("readout_wind_from_nhc", "National Hurricane Center" in ro and " kn" in ro, ro[:900])
        await pg.click("#readout .x")

        # hollow current arrows over Baja
        await pg.evaluate("(() => { sfcT.S.cur = 'now'; document.querySelector('#curMode [data-cur=now]') ? document.querySelector('#curMode [data-cur=now]').click() : 0; })()")
        await pg.wait_for_timeout(1800)
        cpx = await pg.evaluate(PIX, ["cur", 0, 120, 390, 700])
        check("current_arrows_in_baja", cpx > 150, cpx)

        # wind and seas in Baja
        w = await pg.evaluate("sfcT.wxPoint(23.2, -110.6)")
        check("wind_grid_in_baja", w and w.get("far") is True and w["kt"] >= 0 and w.get("seas") is not None, w)
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(2500)
        wpx = await pg.evaluate(PIX, ["wind", 0, 120, 390, 700])
        check("wind_map_colors_baja", wpx > 3000, wpx)

        # a spot with Cabo's coordinates is read
        sp = await pg.evaluate("sfcT.parseSpots('Gordo Banks 23 01.200 N 109 28.500 W').spots.map(x => [x.name, x.lat, x.lon])")
        check("cabo_spot_reads", len(sp) == 1 and abs(sp[0][1] - 23.02) < 1e-4 and abs(sp[0][2] + 109.475) < 1e-4, sp)

        # hurricanes
        st = await pg.evaluate("sfcT.STORMS.map(x => [x.name, x.kt, (x.track || []).length, (x.cone || []).length])")
        check("storm_loaded", st == [["Testy", 95, 5, 11]], st)
        tag = await pg.evaluate("[...document.querySelectorAll('.stormtag')].map(e => e.textContent)")
        check("storm_on_map", any("Hurricane Testy" in x and "95 kt" in x for x in tag), tag)
        paths = await pg.evaluate("document.querySelectorAll('.leaflet-lines-pane path').length")
        check("storm_track_and_cone", paths >= 3, paths)
        await pg.evaluate(VIEW, [22.6, -109.6, 7]); await pg.wait_for_timeout(1200)
        stamp = await pg.evaluate("[document.querySelector('#stamp').textContent, document.querySelector('#stamp').className]")
        check("storm_in_header", "🌀 Hurricane Testy" in stamp[0] and "warn" in stamp[1], stamp)
        ab = await pg.evaluate("[document.querySelector('#alertBox').hidden, document.querySelector('#alertBox').innerHTML]")
        check("storm_in_today", not ab[0] and "Hurricane Testy" in ab[1] and 'href="https://www.nhc.noaa.gov/text/MIATCPEP4.shtml"' in ab[1], ab[1][:400])
        await pg.evaluate("(() => { const m = sfcT.map, p = m.latLngToContainerPoint([22.4, -110.4]); m.fire('click', { latlng: L.latLng(22.4, -110.4), containerPoint: p, layerPoint: m.containerPointToLayerPoint(p) }); })()")
        await pg.wait_for_timeout(700)
        ro = await pg.evaluate("document.querySelector('#readout').innerText")
        check("tap_inside_cone", "forecast cone" in ro and "Hurricane Testy" in ro, ro[:300])
        await pg.click("#readout .x")
        await pg.evaluate(VIEW, [32.85, -117.45, 9]); await pg.wait_for_timeout(1200)
        stamp_home = await pg.evaluate("document.querySelector('#stamp').textContent")
        check("storm_not_in_header_far_away", "🌀" not in stamp_home, stamp_home)
        storm_built["t"] = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=20)
        await pg.evaluate("sfcT.loadStorms()"); await pg.wait_for_timeout(600)
        gone = await pg.evaluate("[sfcT.STORMS.length, document.querySelectorAll('.stormtag').length]")
        check("old_storm_file_shows_nothing", gone == [0, 0], gone)

        # home is as it was
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1500)
        check("home_color_scale_unchanged", await pg.evaluate("sfcT.range") == home_range, (await pg.evaluate("sfcT.range"), home_range))
        check("home_temp_still_the_chart", await pg.evaluate("!sfcT.bajaTempHere(32.85, -117.45) && sfcT.temp(32.85, -117.45) > 50"))

        # Chart view in Mexico: said once
        await pg.click("#modes [data-mode=chart]"); await pg.wait_for_timeout(400)
        await pg.evaluate(VIEW, [24.6, -112.2, 8]); await pg.wait_for_timeout(900)
        t1 = await pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent")
        check("chart_note_in_mexico", "NOAA’s charts stop at the border" in t1, t1)
        await pg.evaluate(VIEW, [32.8, -117.4, 9]); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#toast').hidden = true")
        await pg.evaluate(VIEW, [24.0, -111.0, 8]); await pg.wait_for_timeout(900)
        t2 = await pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent")
        check("chart_note_only_once", "NOAA’s charts" not in t2, t2)

        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails or "none")
    sys.exit(1 if fails else 0)

asyncio.run(run())
