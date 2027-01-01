"""v0.9.3: a boat you can see, and harbors that look like harbors
- your position is one marker for the locate button, track recording and Go to: a red arrow with a white rim (44 px; a dot when
  stopped only outside Go To and Track). Recording a track shows it without tapping the locate button, it turns the way the boat moves, the map keeps it on
  screen, and it goes away only when nothing is using it
- Bottom view, zoomed in to 13 or closer: aerial photos on land only (the water keeps the bottom map); nothing is asked for at 12;
  a Layers switch turns it off
- harbors: no rough-texture shading inside them (it used to outline every seawall in orange)
- The Ace is gone from the public spots

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v093.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0, "places": False}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
BOAT = """() => { const e = document.querySelector('.boat'); if (!e) return null; const r = e.getBoundingClientRect(), m = document.querySelector('#map').getBoundingClientRect(), s = e.querySelector('svg');
  const vis = k => getComputedStyle(e.querySelector(k)).display !== 'none';
  return { n: document.querySelectorAll('.boat').length, w: r.width, h: r.height, cx: (r.left + r.width / 2 - m.left) / m.width, cy: (r.top + r.height / 2 - m.top) / m.height,
    moving: e.classList.contains('moving'), arrow: vis('.arrow'), dot: vis('.dot'), cog: e.dataset.cog, rot: s.style.transform, fill: getComputedStyle(e.querySelector(vis('.arrow') ? '.arrow' : '.dot')).fill, pulse: !!e.querySelector('.pulse') }; }"""
START = (33.4400, -117.7200)   # off Dana Point
async def run():
    spots = json.load(open(ROOT / "web/data/spots.json"))["spots"]
    check("ace_removed", not any("ace" in (s["id"] + s["n"]).lower().split() or s["id"] == "ace" or "The Ace" in s["n"] for s in spots), [s["n"] for s in spots if "Ace" in s["n"]])
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                                  geolocation={"latitude": START[0], "longitude": START[1], "accuracy": 8}, permissions=["geolocation"])
        # Changing browser geolocation can emit a GPS error before every fix.
        # This run is continuous. test_boat_arrow covers loss and replay.
        await ctx.add_init_script("""(() => {
          let seq = 0, last;
          const watches = new Map();
          Object.defineProperty(navigator, 'geolocation', {value:{
            watchPosition(ok) { watches.set(++seq, ok); return seq; },
            clearWatch(id) { watches.delete(id); },
            getCurrentPosition(ok, bad) { queueMicrotask(() => last ? ok(last) : bad?.({code:2})); }
          }});
          window.fixCount = () => watches.size;
          window.moveBoat = ([latitude,longitude]) => {
            last = {timestamp:Date.now(),coords:{latitude,longitude,accuracy:6,speed:null,heading:null}};
            for (const ok of [...watches.values()]) ok(last);
          };
        })()""")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs, sat = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", lambda r: sat.append(r.url) if "basemap.nationalmap.gov" in r.url else None)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
        # ----- the boat -----
        await pg.evaluate(VIEW % (33.30, -117.90, 11)); await pg.wait_for_timeout(800)   # looking somewhere else
        check("no_boat_before", await pg.evaluate(BOAT) is None)
        await pg.click("#btnLayers"); await pg.click("#btnTrack")
        await pg.wait_for_function("() => (fixCount() === 1)")
        await pg.evaluate("moveBoat", list(START)); await pg.wait_for_timeout(2500)
        bt = await pg.evaluate(BOAT)
        check("recording_shows_the_boat", bt is not None and bt["n"] == 1, bt)
        check("big_enough_to_see", bt and bt["w"] >= 40 and bt["h"] >= 40 and bt["pulse"] and bt["fill"] == "rgb(232, 17, 45)", bt)
        check("an_arrow_when_stopped", bt and bt["arrow"] and not bt["dot"] and not bt["moving"] and bt["cog"] == "", bt)
        check("map_brings_it_on_screen", bt and .1 < bt["cx"] < .9 and .1 < bt["cy"] < .9, bt)
        # run northwest at about 20 knots
        la, lo = START
        for k in range(1, 5):
            la += 0.00018 * 1.6; lo -= 0.00022 * 1.6; await pg.evaluate("moveBoat", [la, lo]); await pg.wait_for_timeout(1700)
        bt = await pg.evaluate(BOAT)
        check("an_arrow_when_moving", bt and bt["moving"] and bt["arrow"] and not bt["dot"], bt)
        check("points_the_way_its_going", bt and bt["cog"] and 300 <= int(bt["cog"]) <= 330 and "rotate(" in bt["rot"], bt)
        line = await pg.evaluate("document.querySelectorAll('.leaflet-trk-pane path').length")
        check("track_line_under_it", line >= 2, line)
        # a long run: the map follows
        la += 0.03; lo -= 0.04; await pg.evaluate("moveBoat", [la, lo]); await pg.wait_for_timeout(2200)
        bt = await pg.evaluate(BOAT)
        check("map_follows_the_boat", bt and .1 < bt["cx"] < .9 and .1 < bt["cy"] < .9, bt)
        # locate too, then stop the track: the boat stays for the locate button; off: gone
        await pg.click("#btnLocate"); await pg.wait_for_function("() => (fixCount() === 2)")
        await pg.evaluate("moveBoat", [la, lo]); await pg.wait_for_timeout(1500)
        check("one_boat_for_both", (await pg.evaluate(BOAT))["n"] == 1)
        await pg.click("#recPill"); await pg.click("#recPill.confirm")
        await pg.wait_for_function("() => (fixCount() === 1)"); await pg.wait_for_timeout(600)
        check("stays_while_locate_is_on", await pg.evaluate(BOAT) is not None and not await pg.evaluate("document.querySelector('#btnTrack').classList.contains('rec')"))
        await pg.click("#btnLocate"); await pg.wait_for_timeout(500)
        check("gone_when_nothing_uses_it", await pg.evaluate(BOAT) is None)
        # ----- harbors -----
        await pg.evaluate("document.querySelector('#readout').hidden || document.querySelector('#readout .pos .x').click()")
        sat.clear(); await pg.evaluate(VIEW % (33.606, -117.905, 12)); await pg.wait_for_timeout(5000)
        check("no_photos_asked_for_at_zoom_12", len(sat) == 0, sat[:2])
        await pg.evaluate(VIEW % (33.606, -117.905, 14)); await pg.wait_for_timeout(9000)
        # Newport Harbor at 14: a land point (Balboa Peninsula houses) shows a photo, a water point (the main channel) doesn't
        ALPHA = """([px, py]) => { for (const c of document.querySelectorAll('.leaflet-sat-pane canvas')) { const r = c.getBoundingClientRect();
            if (px >= r.left && px < r.right && py >= r.top && py < r.bottom && c.width) { const x = Math.floor((px - r.left) / r.width * c.width), y = Math.floor((py - r.top) / r.height * c.height);
              return c.getContext('2d').getImageData(x, y, 1, 1).data[3]; } } return -1; }"""
        async def alpha(la_, lo_):
            # the map is centered on (33.606, -117.905) at zoom 14: work out the screen point
            import math
            n = 256 * 2 ** 14; f = lambda la, lo: ((lo + 180) / 360 * n, (1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n)
            cx, cy = f(33.606, -117.905); x, y = f(la_, lo_); bb = await (await pg.query_selector("#map")).bounding_box()
            return await pg.evaluate(ALPHA, [bb["x"] + bb["width"] / 2 + (x - cx), bb["y"] + bb["height"] / 2 + (y - cy)])
        land = await alpha(33.6020, -117.9020); water = await alpha(33.6085, -117.9070); sea = await alpha(33.5960, -117.9100)
        check("photo_on_land", land >= 200, land)
        check("no_photo_on_harbor_water_or_sea", water in (0, -1) and sea in (0, -1), (water, sea))
        check("photos_asked_for_at_zoom_14", len(sat) >= 2, len(sat))
        # no orange texture rims in the harbor
        ORANGE = """() => { let n = 0; for (const c of document.querySelectorAll('.leaflet-depth-pane canvas')) { if (!c.width) continue; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
            for (let i = 0; i < d.length; i += 16) if (d[i + 3] > 70 && d[i] > 215 && d[i + 1] > 70 && d[i + 1] < 150 && d[i + 2] < 60) n++; } return n; }"""
        hb = await pg.evaluate("fetch('data/rock.json').then(r => r.json()).then(r => r.harbors.length)")
        orange = await pg.evaluate(ORANGE)
        check("harbor_boxes_in_the_data", hb >= 10, hb)
        check("no_orange_rims_in_newport_harbor", orange < 60, orange)
        # the Layers switch
        await pg.evaluate("document.querySelector('#lLand').click()"); await pg.wait_for_timeout(700)
        off = await pg.evaluate("document.querySelectorAll('.leaflet-sat-pane canvas').length")
        check("layers_switch_turns_photos_off", off == 0, off)
        await pg.evaluate("document.querySelector('#lLand').click()"); await pg.wait_for_timeout(500)
        # other views don't get them
        await pg.evaluate("document.querySelector('#modes [data-mode=chart]').click()"); await pg.wait_for_timeout(700)
        check("bottom_view_only", await pg.evaluate("document.querySelectorAll('.leaflet-sat-pane canvas').length") == 0)
        check("no_page_errors", not errs, errs)
        await b.close()
asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False))
print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
sys.exit(1 if fails else 0)
