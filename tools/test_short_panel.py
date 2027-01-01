"""Short spot panel (spec: "Less covering the map", step 1; Kyle picked improved C on Dec 22, 2026).
A tapped spot opens a short panel: its name or position with the depth and the distance from the boat (fresh GPS) or the port, any note that
matters (closed area, Mexican waters, a storm, old data, a danger), then water, wind and seas, then Go to, Mark it and More. The name, More
or a swipe up shows everything. The map moves so the spot isn't under a panel; the button strip steps aside, on small phones the map views too.
    python3 tools/run_gate.py --only test_short_panel.py"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('SHORT_SHOTS', '/tmp/short-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
H = datetime.timedelta(hours=1)
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
OPEN, MEX, SHUT = (32.95, -117.75), (32.30, -117.45), (33.535, -117.79)   # open water, Mexican waters, Laguna Beach's no-take reserve
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
STATE = """(() => { const r = document.querySelector('#readout'), vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', q = s => [...document.querySelectorAll(s)].filter(vis), box = e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const txt = s => q(s).map(e => e.innerText.replace(/\\s+/g, ' ').trim()).join(' | ');
  const p = sfcT.short && sfcT.short.at(), W = innerWidth, Hh = innerHeight; let map = 0, all = 0;
  for (let y = 4; y < Hh; y += 8) for (let x = 4; x < W; x += 8) { all++; const e = document.elementFromPoint(x, y); if (e && e.closest('#map') && !e.closest('.leaflet-control, #hud')) map++; }
  const over = p && document.elementFromPoint(p.x, p.y), btn = q('#readout button, #readout a').map(e => ({ t: (e.innerText || e.getAttribute('aria-label') || '').trim(), id: e.id, b: box(e) }));
  return { open: !r.hidden, short: r.classList.contains('brief'), text: r.innerText.replace(/\\s+/g, ' ').trim(), head: txt('#rdName'), sub: txt('#rdSub'), nums: txt('#rdNums'), when: txt('#rdWhen'), notes: txt('#readout .mxrow, #readout .mparow'),
    panel: box(r), scrolls: r.scrollHeight > r.clientHeight + 1, wide: r.scrollWidth > r.clientWidth + 1 || document.documentElement.scrollWidth > W, btn, spot: p && [Math.round(p.x), Math.round(p.y)], inSight: !!over && !!over.closest('#map') && !over.closest('.leaflet-control, #hud'),
    top: q('#top').map(box)[0], modes: q('#modes').map(box)[0], tools: q('#tools button').length, legend: q('#legend').map(box)[0], share: Math.round(100 * map / all), cut: q('#rdNums *, #rdSub, #rdWhen, #readout .row button').filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.id || e.className || e.innerText), view: [W, Hh],
    expanded: [...document.querySelectorAll('#rdName, #rdMore')].map(e => e.getAttribute('aria-expanded')) }; })()"""
def hit(a, b): return a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .9) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#rdName, #rdSub, #rdNums span, #rdNums b, #rdNums small, #rdWhen, #readout .mxrow, #readout .mparow, #readout .row button')].filter(e => e.offsetParent !== null).map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.innerText.slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5); })()"""

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, change=None, alerts=(), fix=FIX, init="", slide=False):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion='no-preference' if slide else 'reduce', timezone_id='America/Los_Angeles')   # with the clock stopped a sliding map never arrives
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', "
                                      + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");" + init)
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await (pg.clock.install(time=fix) if slide else pg.clock.set_fixed_time(fix))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def app(route):
                resp = await route.fetch(); body = json.loads(await resp.text())
                if change: change(body)
                await route.fulfill(status=200, content_type='application/json', body=json.dumps(body))
            await pg.route("**/data/app.json", app)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"features": list(alerts)})))
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_function("() => (sfcT.wind ? !!sfcT.wind() : true)", timeout=20000); await pg.wait_for_timeout(900)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
            await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(300)
            return ctx, pg, errs
        async def look(pg, at, zoom=10, off=(0, 0)):
            """Put the map so the place is `off` points from the middle, tap it there, and read the screen."""
            await pg.evaluate("document.querySelector('#readout').hidden || document.querySelector('#readout .x').click()")
            await pg.evaluate("([a, o, z, x, y]) => { const m = sfcT.map; m.setView([a, o], z, { animate: false }); m.panBy([-x, -y], { animate: false }); m.fire('click', { latlng: L.latLng(a, o) }); }", [at[0], at[1], zoom, off[0], off[1]])
            await pg.wait_for_timeout(700); return await pg.evaluate(STATE)
        async def more(pg): await pg.tap("#rdMore"); await pg.wait_for_timeout(600); return await pg.evaluate(STATE)

        async def sizes(k):
            vp = SIZES[k]; ctx, pg, errs = await page(vp); w, h = vp; small = w < 360 or h <= 600
            s = await look(pg, OPEN, off=(0, h // 2 - 90)); await pg.screenshot(path=f"{OUT}/{k}-open.png")
            check(f"{k}_opens_short", s["open"] and s["short"] and s["expanded"] == ["false", "false"], s)
            check(f"{k}_head_position_depth_and_distance", "32°" in s["head"] and "ft" in s["sub"] and "nm from port" in s["sub"], [s["head"], s["sub"]])
            check(f"{k}_water_with_its_date_wind_and_seas_with_seconds", "Water est., Dec 9" in s["nums"] and "°F" in s["nums"] and "Wind" in s["nums"] and " kn" in s["nums"] and "Seas" in s["nums"] and " ft at " in s["nums"] and " s" in s["nums"], s["nums"])
            check(f"{k}_says_the_age_and_that_its_a_forecast", "2 days old" in s["when"] and "forecast" in s["when"].lower() and "Fri" in s["when"], s["when"])
            roomy = k in ("375", "390", "430")   # 3-D joins the four where there's room for it (spec: Better maps than the rivals, part 5), and waits under More where there isn't
            check(f"{k}_only_the_four_buttons_and_3d_with_room", [x["id"] for x in s["btn"] if x["id"] not in ("rdName", "")] == ["goIt", "markIt", *(["b3dReadout"] if roomy else []), "driftIt", "rdMore"], s["btn"])
            check(f"{k}_touch_areas_44", all(x["b"][3] - x["b"][1] >= 44 and x["b"][2] - x["b"][0] >= 44 for x in s["btn"]), s["btn"])
            check(f"{k}_nothing_cut_or_scrolling", not s["cut"] and not s["wide"] and not s["scrolls"], {x: s[x] for x in ("cut", "wide", "scrolls", "panel")})
            check(f"{k}_top_label_stays_and_nothing_overlaps", s["top"] and not any(hit(s["panel"], s[x]) for x in ("top", "modes", "legend")), {x: s[x] for x in ("panel", "top", "modes", "legend")})
            check(f"{k}_button_strip_steps_aside", s["tools"] == 0 and (not s["modes"] if small else bool(s["modes"])), [s["tools"], s["modes"]])
            for n, off in {"low": (0, h // 2 - 90), "left_top": (-w // 2 + 40, -h // 2 + 100), "middle": (0, 0), "right": (w // 2 - 30, 40)}.items():
                q = await look(pg, OPEN, off=off); check(f"{k}_spot_in_sight_tapped_{n}", q["inSight"] and not hit(q["panel"], [q["spot"][0] - 9, q["spot"][1] - 9, q["spot"][0] + 9, q["spot"][1] + 9]), [q["spot"], q["panel"], q["top"], q["legend"]])
                if n == "middle": print(f"INFO {k} map share, short panel: {q['share']}%", flush=True); check(f"{k}_map_share", q["share"] >= {"320": 55, "375": 50, "390": 60, "430": 60}.get(k, 30), q["share"])
            f = await more(pg); await pg.screenshot(path=f"{OUT}/{k}-more.png")
            check(f"{k}_more_shows_everything", not f["short"] and f["expanded"] == ["true", "true"] and all(x in f["text"] for x in ("Depth", "Water", "Current", "Wind", "From", "Block", "Save as")) and {"goIt", "markIt", "copyIt", "routeIt", "logIt", "obsIt", "b3dReadout", "rdMore"} <= {x["id"] for x in f["btn"]}, f["text"])
            check(f"{k}_more_keeps_the_spot_in_sight", f["inSight"] and not hit(f["panel"], f["top"]) and not hit(f["panel"], f["modes"]), {x: f[x] for x in ("spot", "panel", "top", "modes", "legend")})
            await pg.tap("#readout .x"); await pg.wait_for_timeout(300); s = await pg.evaluate(STATE)
            check(f"{k}_closing_brings_the_buttons_back", not s["open"] and s["tools"] > 0 and bool(s["modes"]), [s["tools"], s["modes"]])
            check(f"{k}_no_page_errors", not errs, errs); await ctx.close()

        async def ways():   # every way to open the rest, the notes, and the numbers behind them
            ctx, pg, errs = await page()
            await look(pg, OPEN); await pg.tap("#rdName"); await pg.wait_for_timeout(300); s = await pg.evaluate(STATE); check("name_opens_everything", not s["short"], s["expanded"])
            await pg.tap("#rdName"); await pg.wait_for_timeout(300); s = await pg.evaluate(STATE); check("name_again_makes_it_short", s["short"] and s["expanded"] == ["false", "false"], s["expanded"])
            swipe = """([y0, y1]) => { const r = document.querySelector('#readout'), b = r.getBoundingClientRect(), t = y => new Touch({ identifier: 1, target: r, clientX: 180, clientY: b.top + y }), go = (n, y, on) => r.dispatchEvent(new TouchEvent(n, { bubbles: true, cancelable: true, touches: on ? [t(y)] : [], changedTouches: [t(y)] }));
              go('touchstart', y0, 1); go('touchmove', (y0 + y1) / 2, 1); go('touchmove', y1, 1); go('touchend', y1, 0); }"""
            await pg.evaluate(swipe, [90, 20]); await pg.wait_for_timeout(300); s = await pg.evaluate(STATE); check("swipe_up_opens_everything", not s["short"], s["expanded"])
            await look(pg, OPEN); await pg.evaluate(swipe, [20, 60]); s = await pg.evaluate(STATE); check("swipe_down_doesnt", s["short"])
            await pg.evaluate(swipe, [40, 34]); s = await pg.evaluate(STATE); check("a_shaky_tap_doesnt", s["short"])
            s = await look(pg, MEX); check("mexico_note_without_a_tap", s["short"] and "Mexican waters" in s["notes"] and "each person needs a Mexican fishing permit (CONAPESCA)" in s["notes"] and "boat and entry paperwork" in s["notes"], s["notes"]); await pg.screenshot(path=f"{OUT}/mexico.png")
            s = await look(pg, SHUT, 12); check("closed_area_note_without_a_tap", s["short"] and "Laguna Beach" in s["notes"] and "aren’t the legal lines" in s["notes"], s["notes"]); await pg.screenshot(path=f"{OUT}/closed.png")
            # a named spot leads with its name; a danger in its note is never folded away
            async def spot(id):
                await pg.evaluate("document.querySelector('#readout').hidden || document.querySelector('#readout .x').click()")
                await pg.evaluate("n => { const s = sfcT.short.spots().find(x => x.n.startsWith(n)); sfcT.short.open(s); }", id); await pg.wait_for_timeout(900); return await pg.evaluate(STATE)
            s = await spot("The 209"); check("named_spot_leads_with_its_name", s["head"] == "The 209" and "32°" not in s["head"] and "nm from port" in s["sub"] and s["inSight"], [s["head"], s["sub"]]); await pg.screenshot(path=f"{OUT}/the-209.png")
            f = await more(pg); check("named_spot_position_under_more", "33° 05" in f["text"], f["text"][:200])
            s = await spot("Cortes Bank"); check("rock_near_the_surface_shows", "within a few feet of the surface" in s["notes"], s["notes"])
            s = await spot("Eagle Reef"); check("keep_the_boat_clear_shows", "keep the boat clear" in s["notes"], s["notes"])
            # the same place drawn again doesn't shift the map
            s = await look(pg, OPEN); a = await pg.evaluate("sfcT.map.getCenter()"); await pg.evaluate("sfcT.short.again()"); await pg.wait_for_timeout(500)
            check("redrawing_an_open_panel_doesnt_move_the_map", await pg.evaluate("sfcT.map.getCenter()") == a)
            # the distance is from the boat while GPS is fresh, and says so; back to the port when it isn't
            await pg.evaluate("sfcT.short.fix(32.90, -117.75, 0)"); s = await look(pg, OPEN); check("distance_from_the_boat", "3.0 nm from the boat" in s["sub"], s["sub"])
            await pg.evaluate("sfcT.short.fix(32.92, -117.75, 0)"); await pg.evaluate("sfcT.short.dist()"); check("distance_follows_the_boat", "1.8 nm from the boat" in (await pg.evaluate(STATE))["sub"], (await pg.evaluate(STATE))["sub"])
            await pg.evaluate("sfcT.short.fix(32.92, -117.75, 5 * 60000)"); await pg.evaluate("sfcT.short.dist()"); check("old_gps_goes_back_to_the_port", "nm from port" in (await pg.evaluate(STATE))["sub"], (await pg.evaluate(STATE))["sub"])
            s = await look(pg, (33.2, -117.2)); check("on_land_says_so", "land" in (s["sub"] + s["nums"]), [s["sub"], s["nums"]])
            await pg.evaluate("sfcT.short.fresh()"); check("on_land_stays_said", "Nearest water" in (await pg.evaluate(STATE))["nums"], (await pg.evaluate(STATE))["nums"])
            # a bigger text size: the words may wrap, nothing is cut or covered
            await pg.evaluate("document.documentElement.style.webkitTextSizeAdjust = '135%'"); s = await look(pg, OPEN); await pg.screenshot(path=f"{OUT}/larger-text.png")
            check("larger_text_fits", not s["cut"] and not s["wide"] and s["inSight"] and not hit(s["panel"], s["top"]) and not hit(s["panel"], s["modes"]), {x: s[x] for x in ("cut", "wide", "panel", "spot", "nums")})
            check("ways_no_page_errors", not errs, errs); await ctx.close()

        async def old():
            def late(d): d["stats"]["fromSharp"] = "2026-12-05"
            gale = {"properties": {"id": "urn:test:gale", "event": "Gale Warning", "headline": "test", "description": "* WHAT...West winds 35 to 40 kt.", "geocode": {"UGC": ["PZZ740", "PZZ745"]}, "onset": (FIX - H).isoformat(), "ends": (FIX + 9 * H).isoformat()}}
            for k in ("320", "390"):
                ctx, pg, errs = await page(SIZES[k], change=late, alerts=[gale]); s = await look(pg, OPEN); await pg.screenshot(path=f"{OUT}/{k}-old-and-gale.png")
                check(f"{k}_old_water_note_without_a_tap", "Dec 5, 6 days old" in s["notes"] and "Water est., Dec 5" in s["nums"], [s["notes"], s["nums"]])
                check(f"{k}_gale_in_view_above_the_panel", await pg.evaluate("/gale/i.test(document.querySelector('#top').innerText)"), await pg.evaluate("document.querySelector('#top').innerText"))
                s = await look(pg, SHUT, 12); await pg.screenshot(path=f"{OUT}/{k}-closed-and-old.png"); check(f"{k}_two_notes_fit", s["inSight"] and "Laguna" in s["notes"] and "6 days old" in s["notes"] and not hit(s["panel"], s["top"]) and all(x["b"][3] <= s["view"][1] for x in s["btn"]), {x: s[x] for x in ("panel", "spot", "top", "btn")})
                await ctx.close()
            ctx, pg, errs = await page(fix=FIX + 9 * 24 * H); s = await look(pg, OPEN)   # nine days with no signal: the forecast ran out
            check("ended_forecast_note_without_a_tap", "forecast" in s["notes"] and "ended" in s["notes"] and "Dec 1" in s["notes"] and "days ago" in s["notes"], [s["notes"], s["nums"]]); await pg.screenshot(path=f"{OUT}/ended-forecast.png")
            f = await more(pg); check("ended_forecast_note_stays_under_more", "ended" in f["notes"] and "(now)" not in f["text"], [f["notes"], f["text"][:900]]); await pg.tap("#rdMore")
            await pg.evaluate("document.querySelector('#readout .x').click(); document.querySelector('#modes [data-mode=wind]').click()"); await look(pg, OPEN); await pg.evaluate("sfcT.short.scrub(3); sfcT.short.fresh()"); s = await pg.evaluate(STATE); check("ended_forecast_note_stays_with_an_hour_picked", "ended" in s["notes"], s["notes"]); await ctx.close()

        async def found():   # what the first review found
            ctx, pg, errs = await page()
            # NOAA's depth for the last tap answers late: it never lands on this one
            await pg.evaluate("window.__late = []; sfcT.depthLoader.get = () => new Promise(ok => __late.push(ok)); sfcT.depthLoader.sample = g => g; sfcT.short.tap(32.95, -117.75); sfcT.short.tap(32.30, -117.45)"); before = (await pg.evaluate(STATE))["sub"]
            await pg.evaluate("__late[0](-7)"); await pg.wait_for_timeout(150); s = await pg.evaluate(STATE); check("late_depth_never_lands_on_the_next_tap", s["sub"] == before and "Nearest" not in s["nums"], [before, s["sub"], s["nums"]])
            await pg.evaluate("__late[1](812)"); await pg.wait_for_timeout(150); s = await pg.evaluate(STATE); check("its_own_depth_does", "Depth 812 ft" in s["sub"], s["sub"])
            await pg.evaluate("sfcT.depthLoader.get = () => Promise.reject(new Error('offline')); 0"); s = await look(pg, (33.2, -117.2)); check("a_rough_chart_only_says_maybe_land_and_keeps_the_seas", "Maybe land" in s["sub"] and "Nearest water" in s["nums"] and " ft at " in s["nums"], [s["sub"], s["nums"]])
            await pg.evaluate("sfcT.depthLoader.get = () => Promise.resolve(-12); 0"); s = await look(pg, (33.2, -117.2)); check("surveyed_land_has_no_seas", "On land" in s["sub"] and " ft at " not in s["nums"], [s["sub"], s["nums"]]); await pg.evaluate("sfcT.depthLoader.get = () => Promise.reject(new Error('offline')); 0")
            # what someone wrote on a mark or a shared spot stays in view, safely; a hazard says Hazard
            async def tap(spot, buoy=None): await pg.evaluate("document.querySelector('#readout .x').click()"); await pg.evaluate("([s, b]) => sfcT.short.tap(32.95, -117.75, s, b)", [spot, buoy]); await pg.wait_for_timeout(500); return await pg.evaluate(STATE)
            s = await tap({"n": "Mark 3", "s": "Mark 3", "mine": True, "hazard": True, "note": "rock awash at low tide"}); check("a_hazard_mark_says_so", "Hazard: rock awash at low tide" in s["notes"], s["notes"])
            s = await tap({"n": "Mark 4", "s": "Mark 4", "mine": True, "hazard": True, "note": ""}); check("a_hazard_mark_with_no_note_too", "Hazard" in s["notes"], s["notes"]); f = await more(pg); check("hazard_stays_under_more", "Hazard" in f["notes"], f["notes"])
            s = await tap(await pg.evaluate("sfcT.short.mark({ name: 'Rock', type: 'hazard', note: 'awash', bot: ['rock'] })")); check("a_real_mark_carries_it", "Hazard: Bottom: Rock (your note) · awash" in s["notes"], s["notes"])
            s = await tap({"n": "<img src=x onerror=window.__bad=1>", "s": "x", "note": "a group \u00b7 <b id=bad>two boats</b>"}); check("a_shared_note_shows_as_plain_words", "<b id=bad>two boats</b>" in s["text"] and "<img" in s["head"] and not await pg.evaluate("window.__bad || document.querySelector('#bad')"), s["text"])
            s = await spotn(pg, "San Diego Bay"); check("posted_refuge_areas_show", "Mind the posted" in s["notes"], s["notes"])
            s = await spotn(pg, "Farnsworth"); check("danger_leads_the_notes", s["notes"].startswith("NOAA’s depth grid"), s["notes"])
            # a buoy: the chart's number says it's the chart's, the buoy's says when
            bu = (await pg.evaluate("sfcT.short.buoys()"))[0]; s = await tap(None, bu); check("buoy_tap_tells_the_two_apart", "Chart est., Dec 9" in s["nums"] and "Buoy read" in s["when"] and "Fri, Dec 11" in s["when"] and "10:50 AM" in s["when"] and bu["id"] in s["head"], [s["head"], s["nums"], s["when"]])
            await pg.evaluate("document.querySelector('#rdMore').click(); sfcT.short.again()"); s = await pg.evaluate(STATE); check("redrawing_keeps_everything_open", not s["short"] and s["expanded"] == ["true", "true"], s["expanded"])
            # reading or having moved the map: nothing jumps
            await pg.evaluate("document.querySelector('#readout').scrollTop = 120; sfcT.map.fire('dragstart'); sfcT.map.panBy([0, -300], { animate: false }); 0"); a = await pg.evaluate("sfcT.map.getCenter()"); await pg.evaluate("sfcT.short.again()"); await pg.wait_for_timeout(300)
            check("a_redraw_keeps_the_place_and_the_map", await pg.evaluate("document.querySelector('#readout').scrollTop") == 120 and await pg.evaluate("sfcT.map.getCenter()") == a, await pg.evaluate("document.querySelector('#readout').scrollTop"))
            await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(200); check("less_doesnt_pull_a_moved_map_back", await pg.evaluate("sfcT.map.getCenter()") == a)
            # an hour picked in Wind stays in Wind, and its strip opens at that hour
            await pg.evaluate("document.querySelector('#readout .x').click(); document.querySelector('#modes [data-mode=wind]').click()"); await pg.wait_for_timeout(400); await pg.evaluate("sfcT.short.scrub(16)"); await tap(None); await pg.tap("#rdMore"); await pg.wait_for_timeout(300)
            r = await pg.evaluate("(() => { const s = document.querySelector('#rdWx .wxstrip'), e = s && s.querySelector('.sel'); if (!e) return null; const a = s.getBoundingClientRect(), b = e.getBoundingClientRect(); return [a.left, b.left, b.right, a.right]; })()"); check("wind_strip_opens_at_the_picked_hour", r and r[0] <= r[1] and r[2] <= r[3], r)
            await pg.evaluate("document.querySelector('#readout .x').click(); document.querySelector('#modes [data-mode=gray]').click()"); s = await tap(None); check("the_picked_hour_stays_in_wind", "Fri 11 AM" in s["when"], s["when"])
            await pg.evaluate("sfcT.short.scrub(16); document.querySelector('#lBreaks, #lBuoys').click()"); check("whatever_changes_the_view", "Fri 11 AM" in (await pg.evaluate(STATE))["when"], (await pg.evaluate(STATE))["when"])
            # a turned phone looks again, but a map they've moved stays
            await pg.set_viewport_size({"width": 844, "height": 390}); await pg.wait_for_timeout(900); s = await pg.evaluate(STATE); check("turned_on_its_side_still_in_sight", s["inSight"] and not hit(s["panel"], [s["spot"][0] - 9, s["spot"][1] - 9, s["spot"][0] + 9, s["spot"][1] + 9]), [s["spot"], s["panel"]])
            await pg.set_viewport_size({"width": 932, "height": 430}); await pg.wait_for_timeout(900); s = await look(pg, SHUT, 12); await pg.screenshot(path=f"{OUT}/large-side.png"); check("large_phone_on_its_side_reaches_every_button", s["inSight"] and all(x["b"][3] <= 430 and x["b"][1] >= 60 for x in s["btn"]), [s["panel"], s["btn"]])
            f = await more(pg); check("large_phone_on_its_side_more", f["inSight"] and not hit(f["panel"], f["modes"]) and not hit(f["panel"], f["top"]), {x: f[x] for x in ("panel", "modes", "top", "spot")})
            await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(600); await look(pg, OPEN); await pg.evaluate("sfcT.map.fire('dragstart'); sfcT.map.panBy([0, -400], { animate: false }); 0"); a = await pg.evaluate("sfcT.map.getCenter()"); await pg.set_viewport_size({"width": 390, "height": 840}); await pg.wait_for_timeout(500)
            check("a_map_they_moved_stays", abs((await pg.evaluate("sfcT.map.getCenter()"))["lat"] - a["lat"]) < .02)
            check("found_no_page_errors", not errs, errs); await ctx.close()
            # Baja's map arrives after the tap, days old: its number never comes without its age
            ctx, pg, errs = await page(fix=FIX + 4 * 24 * H); 
            async def slow(r): await asyncio.sleep(2); await r.continue_()
            await pg.route("**/data/baja.json*", slow); s = await look(pg, (28.6, -115.6), 8); check("baja_no_number_before_its_map", "°F" not in s["nums"] and "from" not in s["notes"].split("Water")[-1], [s["nums"], s["notes"]]); await pg.wait_for_timeout(3500); s = await pg.evaluate(STATE)
            check("late_baja_temperature_brings_its_old_note", "°F" in s["nums"] and "Water temperature is from" in s["notes"] and "days old" in s["notes"], [s["nums"], s["notes"]]); await ctx.close()

        async def looks(k):
            ctx, pg, errs = await page(state=LOOKS[k]); s = await look(pg, SHUT, 12); await pg.screenshot(path=f"{OUT}/look-{k}.png"); low = await pg.evaluate(CONTRAST)
            check(f"look_{k}_words_readable", s["short"] and not low, low); await ctx.close()

        async def wide():
            ctx = await b.new_context(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce', timezone_id='America/Los_Angeles'); await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1')")
            pg = await ctx.new_page(); await pg.clock.set_fixed_time(FIX); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) and 'sw.js' not in r.request.url else r.abort())
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200); await pg.evaluate("document.querySelector('#mapTile') && document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
            s = await look(pg, OPEN, off=(-60, 330)); await pg.screenshot(path=f"{OUT}/wide.png"); check("wide_screen_keeps_its_buttons_and_the_spot", s["short"] and s["tools"] > 0 and s["inSight"], {x: s[x] for x in ("spot", "panel", "tools")}); await ctx.close()

        async def spotn(pg, n):
            await pg.evaluate("document.querySelector('#readout').hidden || document.querySelector('#readout .x').click()")
            await pg.evaluate("n => sfcT.short.open(sfcT.short.spots().find(x => x.n.startsWith(n)))", n); await pg.wait_for_timeout(700); return await pg.evaluate(STATE)
        async def slide():   # with the clock running the map slides there, and a second tap on the way still ends in sight
            ctx, pg, errs = await page(slide=True); s = await look(pg, OPEN, off=(0, 330)); check("map_slides_to_the_spot", s["inSight"], [s["spot"], s["panel"]])
            await look(pg, OPEN, zoom=9, off=(0, 0)); await more(pg); await pg.wait_for_timeout(900); s = await pg.evaluate(STATE); check("map_slides_clear_of_everything_too", s["inSight"], [s["spot"], s["panel"]])
            await look(pg, OPEN, off=(0, 0)); await pg.evaluate("const c = sfcT.map.getCenter(); sfcT.map.setView([c.lat - .35, c.lng], 10); sfcT.num.tap(c.lat - .62, c.lng)"); await pg.wait_for_timeout(1500); s = await pg.evaluate(STATE)
            check("spot_opened_while_the_map_moves", s["inSight"], [s["spot"], s["panel"]])
            # the map doesn't follow the boat while a spot is open, and does again once it's closed
            await look(pg, OPEN, off=(0, 330)); a = await pg.evaluate("sfcT.map.getCenter()"); await pg.evaluate("sfcT.short.boat(33.6, -118.3); 0"); await pg.wait_for_timeout(900); check("following_the_boat_waits", await pg.evaluate("sfcT.map.getCenter()") == a)
            await pg.evaluate("document.querySelector('#readout .x').click(); sfcT.short.boat(33.6, -118.3); 0"); await pg.wait_for_timeout(900); check("and_starts_again_when_its_closed", await pg.evaluate("sfcT.map.getCenter()") != a)
            await ctx.close()

        jobs = {"slide": slide, **{f"size_{k}": (lambda k=k: sizes(k)) for k in SIZES}, "ways": ways, "found": found, "old": old, **{f"look_{k}": (lambda k=k: looks(k)) for k in LOOKS}, "wide": wide}
        gate = asyncio.Semaphore(2)
        async def run(n, f):
            async with gate:
                try: await f()
                except Exception as e: check(f"{n}_ran", False, str(e)[:600])
        await asyncio.gather(*[run(n, f) for n, f in jobs.items() if not only or any(n.startswith(o) for o in only.split(','))])
        await b.close()
    print(json.dumps({"passed": passes, "failed": fails})); sys.exit(1 if fails else 0)
asyncio.run(main())
