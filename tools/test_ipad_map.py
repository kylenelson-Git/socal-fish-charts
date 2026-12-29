"""The map on an iPad (spec: "iPad layout: the requirement", parts 1 and 2; Kyle approved the pictures Dec 25, 2026).
From 900 points wide the views' bar, Temps and Currents, Layers, the credits, a tapped spot, a route and Go To stand at the left edge, and move over only while the
side list is open. Go To's numbers are bigger on any screen of an iPad's size, and the way ahead stays in the open water beside the panel.
    python3 tools/run_gate.py --only test_ipad_map.py   (one part: python3 tools/test_ipad_map.py URL s_goto)"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/"); ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get("IPAD_SHOTS", ""); FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
UP = {"mini": (744, 1133), "11": (820, 1180), "13": (1024, 1366)}; SIDE = {k + "_side": (v[1], v[0]) for k, v in UP.items()}; ALL = {**UP, **SIDE}
WIDE = {k: v for k, v in ALL.items() if v[0] >= 900}
SAFARI = {"mini_side_safari": (1133, 640), "11_side_safari": (1180, 716)}   # Safari's own bars take the top of the screen
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
A, T = (33.4445, -117.6990), (33.4115, -117.692)   # off Dana Point, about 2 nm apart
GPS = """(() => { let ok = null, last = null; const g = { watchPosition(a) { ok = a; if (last) setTimeout(() => ok && ok(last), 0); return 7; }, clearWatch() { ok = null; }, getCurrentPosition(a) { if (last) setTimeout(() => a(last), 0); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 5, heading = 170) => { last = { coords: { latitude: lat, longitude: lon, accuracy: 6, speed, heading }, timestamp: Date.now() }; if (ok) ok(last); }; })();"""
SEE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', box = s => { const e = document.querySelector(s); if (!vis(e)) return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); };
  const o = { W: innerWidth, H: innerHeight, over: document.documentElement.scrollWidth > innerWidth }; for (const [k, s] of Object.entries({ home: '#brandHome', stamp: '#stamp', views: '#views', low: '#low', row: '#waterBtns', opt: '#optPanel', cred: '#credCard', read: '#readout', route: '#routebar', nav: '#navbar', dash: '#navDash', full: '#navFull', catch: '#ndCatch', spot: '#ndSpot', back: '#navBack', sheet: '#sheet', shut: '#sheetClose', rec: '#recPill', saved: '#savedCard', anchor: '#anchorBar', wx: '#wxBar', ask: '#navAsk', shelf: '#wbShelf', days: '#fcRow', tray: '#views #botBar', at: '#mapAt', cardrow: '#readout .row', x: '#readout .x', mark: '.leaflet-marks-pane .placepin' })) o[k] = box(s);
  o.tools = [...document.querySelectorAll('#tools button')].filter(vis).map(e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); });
  o.small = [...document.querySelectorAll('button, a, select, input:not([type=checkbox])')].filter(e => vis(e) && !e.closest('.leaflet-container, #home, #hpage, #hset, #hgrp, #hlog, #ports, .fine')).map(e => { const b = e.getBoundingClientRect(); return [e.id || e.innerText.trim().slice(0, 20) || e.className, Math.round(b.width), Math.round(b.height)]; });
  o.font = s => 0; const f = s => { const e = document.querySelector(s); return vis(e) ? parseFloat(getComputedStyle(e).fontSize) : 0; }; o.num = f('.nd b'); o.steer = f('.nd-steer .nd-t'); [o.scroll, o.cardrest] = ['#navDash', '#readout'].map(q => document.querySelector(q)).map(e => vis(e) ? e.scrollHeight - e.clientHeight : 0);
  o.cut = [...document.querySelectorAll('.nd b, .nd i, .nd small')].filter(e => vis(e) && (r => { r.selectNodeContents(e); return r.getBoundingClientRect().width > e.getBoundingClientRect().width + .01; })(document.createRange())).map(e => e.innerText); delete o.font; return o; })()"""
ENDS = "([a, t]) => { const m = sfcT.map, r = m.getContainer().getBoundingClientRect(); return [a, t].map(p => { const q = m.latLngToContainerPoint(p); return [Math.round(q.x + r.left), Math.round(q.y + r.top)]; }); }"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def clash(s, keys=("home", "stamp", "views", "low", "row", "opt", "cred", "read", "route", "nav", "catch", "spot", "back", "sheet", "rec", "anchor", "at")):
    parts = {k: s[k] for k in keys if s[k]}; parts.update({f"tool{i}": b for i, b in enumerate(s["tools"])}); n = list(parts)
    return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b])] + [k for k, b in parts.items() if b[0] < 0 or b[2] > s["W"] or b[1] < 0 or b[3] > s["H"]] + (["scrolls sideways"] if s["over"] else [])
def edge(b): return bool(b) and 0 <= b[0] <= 12

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        async def page(vp, **state):
            ctx = await br.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
            await ctx.add_init_script(GPS + "localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); "
                + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'under': 'gray', 'speed': 20, 'navDash': True, 'screen': 'day', **state}))});")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + "#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            for _ in range(200):
                if await pg.evaluate("sfcT.layers.ready()"): break
                await pg.wait_for_timeout(100)
            await pg.wait_for_timeout(400); return ctx, pg
        async def letters(pg): await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's machine has wider letters
        async def see(pg, name="", wait=350):
            await pg.wait_for_timeout(wait); await pg.evaluate("for (const q of ['#toast', '#tipStrip']) document.querySelector(q).hidden = true"); s = await pg.evaluate(SEE)
            if OUT and name: await pg.screenshot(path=f"{OUT}/{name}.png")
            return s
        async def press(pg, q): await pg.evaluate("q => document.querySelector(q).click()", q); await pg.wait_for_timeout(250)
        async def tap(pg, at, ms=500): await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(at)); await pg.wait_for_timeout(ms)
        async def end(pg): await press(pg, "#navEnd"); await pg.wait_for_timeout(700); await press(pg, "#navAskDo")   # End asks first, and takes no tap for its first half second
        async def list_open(pg): await pg.evaluate("document.querySelector('#btnLayers').click(); document.querySelector('#btnAll').click()"); await pg.wait_for_timeout(450)
        async def top(pg, q): return await pg.evaluate("q => { const e = [...document.querySelectorAll(q)].find(e => e.checkVisibility()), b = e.getBoundingClientRect(); return e.contains(document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2)); }", q)   # nothing lies over it
        async def water(pg, s, vp, a=(33.44, -119.9), t=(32.7, -117.4)):   # the boat or the spot off the screen, or under something that stands on the map
            e = await pg.evaluate(ENDS, [list(a), list(t)]); return [[q, k] for q in e for k in ("nav", "catch", "spot", "stamp", "sheet") if s[k] and hit([q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9], s[k])] + [[q, "off"] for q in e if not (0 < q[0] < vp[0] and 0 < q[1] < vp[1])]
        async def goto(pg, a=A, t=T, speed=5):
            await pg.evaluate("a => __fix(...a)", [*a, speed]); await pg.wait_for_timeout(200); await tap(pg, t); await press(pg, "#goIt"); await pg.evaluate("a => __fix(...a)", [*a, speed]); await pg.wait_for_timeout(500)

        async def s_edge():   # nothing open: everything at the left edge, all of it clear of the rest
            for k, vp in {**WIDE, **{n: v for n, v in SAFARI.items()}}.items():
                ctx, pg = await page(vp); s = await see(pg, f"edge_{k}"); check(f"2_{k}_views_and_temps_at_the_left_edge", edge(s["views"]) and edge(s["row"]), [s["views"], s["row"]]); check(f"2_{k}_nothing_covers_anything", not clash(s), clash(s))
                await press(pg, "#btnLayers"); s = await see(pg, f"layers_{k}"); check(f"2_{k}_layers_at_the_left_edge", edge(s["opt"]) and s["opt"][3] <= s["low"][1] + 1, s["opt"]); check(f"2_{k}_layers_covers_nothing", not clash(s), clash(s)); await press(pg, "#btnLayers")
                await press(pg, "#crAll"); s = await see(pg); check(f"2_{k}_credits_at_the_left_edge", edge(s["cred"]), s["cred"]); await press(pg, "#crAll")
                check(f"2_{k}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_bars():   # the forecast's hours and days, and Bottom's tray: from the left edge, clear of the rest, and moved over with the list open
            for k, vp in {**ALL, **SAFARI}.items():
                w = vp[0] >= 900; ctx, pg = await page(vp, under="relief", mode="gray"); keys = ("home", "stamp", "views", "low", "row", "shelf", "days", "read", "back", "sheet")
                for beside in ((False, True) if w else (False,)):
                    n = f"2_{k}{'_list' if beside else ''}"; x = lambda s: s["sheet"][2] if beside else 0
                    if beside: await list_open(pg)
                    await press(pg, "#btnFc"); s = await see(pg, f"fc_{n}", 700); parts = [s["days"], s["row"]]; check(f"{n}_forecast_at_the_edge", all(parts) and all(x(s) <= b[0] <= x(s) + 24 for b in parts), [parts, s["sheet"]]); check(f"{n}_forecast_covers_nothing", not clash(s, keys), clash(s, keys))
                    await press(pg, "#btnFc"); await press(pg, "#modes button.on"); s = await see(pg, f"tray_{n}", 500); t = s["tray"]
                    if not t: await press(pg, "#modes button.on"); s = await see(pg, f"tray_{n}", 500); t = s["tray"]
                    check(f"{n}_bottom_tray_whole_and_clear", bool(t) and t[0] >= x(s) and t[2] <= vp[0] and t[3] <= s["low"][1] and not hit(t, s["row"]) and not [b for b in s["tools"] if hit(t, b)], [t, s["row"], s["tools"]]); await press(pg, "#modes button.on")
                check(f"2_{k}_bars_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_list():   # the side list open: all of it moves over, and a tap on the list's own button brings it back
            for k, vp in {**WIDE, **SAFARI}.items():
                ctx, pg = await page(vp); await list_open(pg); s = await see(pg, f"list_{k}")
                check(f"2_{k}_the_list_opens_at_the_left", edge(s["sheet"]) and s["sheet"][2] <= 392, s["sheet"]); check(f"2_{k}_the_map_moves_over_for_it", bool(s["views"]) and s["views"][0] >= s["sheet"][2] and s["row"][0] >= s["sheet"][2], [s["sheet"], s["views"], s["row"]]); check(f"2_{k}_list_nothing_covers_anything", not clash(s), clash(s))
                b = s["shut"]; check(f"2_{k}_the_list_has_a_button_to_close_it", bool(b) and b[2] - b[0] >= 44 and b[3] - b[1] >= 44 and b[2] <= s["sheet"][2] + 1, b)
                under = await pg.evaluate("(() => { const b = document.querySelector('#sheetClose').getBoundingClientRect(), hits = [...document.querySelectorAll('#sheet .panel:not([hidden]) :is(button, input, h2, label), #sheet .tabs button')].filter(e => e.checkVisibility()).filter(e => { const r = e.getBoundingClientRect(); return r.width && r.left < b.right && b.left < r.right && r.top < b.bottom - 1 && b.top < r.bottom - 1; }); return b.width ? hits.map(e => e.id || e.innerText.slice(0, 20)) : ['none']; })()"); check(f"2_{k}_and_it_covers_none_of_the_list", not under, under)
                await press(pg, "#sheetClose"); s = await see(pg); check(f"2_{k}_closed_everything_is_back_at_the_edge", not s["sheet"] and edge(s["views"]) and edge(s["row"]), [s["sheet"], s["views"], s["row"]]); await ctx.close()

        async def s_spot():   # a tapped spot, short and whole
            for k, vp in {**ALL, **SAFARI}.items():
                ctx, pg = await page(vp); w = vp[0] >= 900; await tap(pg, T); s = await see(pg, f"spot_{k}")
                check(f"2_{k}_a_spot_stands_at_the_left_edge", bool(s["read"]) and s["read"][0] <= 12 and (s["read"][2] <= 460 if w else s["read"][2] >= vp[0] - 1), s["read"]); check(f"2_{k}_spot_covers_nothing", not clash(s), clash(s))
                await press(pg, "#rdMore"); s = await see(pg, f"more_{k}", 700); check(f"2_{k}_more_stays_on_the_screen", bool(s["read"]) and s["read"][0] <= 12 and not clash(s), [s["read"], clash(s)])
                at = (await pg.evaluate(ENDS, [list(T), list(T)]))[0]; check(f"2_{k}_the_place_itself_stays_in_sight", 0 < at[0] < vp[0] and 0 < at[1] < vp[1] and not hit([at[0] - 8, at[1] - 8, at[0] + 8, at[1] + 8], s["read"]), [at, s["read"]])
                if w: await press(pg, "#readout .x"); await list_open(pg); await tap(pg, T); s = await see(pg); check(f"2_{k}_beside_the_open_list", bool(s["read"]) and s["read"][0] >= s["sheet"][2] and not clash(s), [s["read"], s["sheet"], clash(s)])
                check(f"2_{k}_spot_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_goto():
            for k, vp in {**ALL, **SAFARI}.items():
                for wind in (False, True):
                    n = f"1_{k}{'_wind' if wind else ''}"; ctx, pg = await page(vp, **({"mode": "wind"} if wind else {})); await goto(pg); s = await see(pg, n); w = vp[0] >= 900
                    if w: check(f"{n}_panel_at_the_left_edge", edge(s["nav"]) and s["nav"][2] - s["nav"][0] == 420, s["nav"]); check(f"{n}_its_two_buttons_under_it", bool(s["catch"]) and edge(s["catch"]) and s["spot"][2] <= s["nav"][2] + 1 and s["catch"][1] >= s["nav"][3], [s["catch"], s["spot"], s["nav"]])
                    low = vp[1] <= 720; check(f"{n}_bigger_numbers", s["num"] >= (30 if low else 40) and s["steer"] >= (28 if low else 34), [s["num"], s["steer"]]); check(f"{n}_every_number_whole", not s["cut"], s["cut"]); check(f"{n}_the_whole_panel_shows", bool(s["dash"]) and s["scroll"] <= 1, s["scroll"])
                    check(f"{n}_covers_nothing", not clash(s) and not hit(s["full"], s["catch"]) and not hit(s["full"], s["spot"]), clash(s) or [s["full"], s["spot"]])
                    e = await pg.evaluate(ENDS, [list(A), list(T)]); bad = [q for q in e for b in (s["nav"], s["catch"], s["spot"], s["stamp"], *s["tools"]) if hit([q[0] - 9, q[1] - 9, q[0] + 9, q[1] + 9], b)]
                    check(f"{n}_the_boat_and_the_spot_are_in_open_water", not bad and all(0 < q[0] < vp[0] and 0 < q[1] < vp[1] for q in e), [e, s["nav"]])
                    if w and not wind: check(f"{n}_the_course_is_beside_the_panel", all(q[0] > s["nav"][2] for q in e), [e, s["nav"]])
                    await ctx.close()

        async def s_more():   # Go To's other states: words that are longer, the short panel, the panel hidden, the list open, a recording, a route
            for k in ("11", "11_side", "13", "mini_side"):
                vp = ALL[k]; ctx, pg = await page(vp); await goto(pg, (33.44, -119.9), (32.7, -117.4), 24); s = await see(pg, f"long_{k}"); check(f"1_{k}_a_long_trip_every_number_whole", not s["cut"] and not clash(s), [s["cut"], clash(s)])
                await tap(pg, (33.1, -118.3)); s = await see(pg, f"gospot_{k}", 700); r = s["read"]; check(f"1_{k}_a_place_tapped_on_the_way", bool(r) and not clash(s) and s["cardrest"] <= 1 and bool(s["cardrow"]) and s["cardrow"][3] <= r[3] and s["x"][1] >= r[1], [r, s["cardrow"], s["cardrest"], s["nav"], clash(s)])
                await press(pg, "#rdMore"); s = await see(pg, f"gomore_{k}", 700); r = s["read"]; check(f"1_{k}_all_of_it_too", bool(r) and not clash(s) and r[3] - r[1] >= 300 and s["x"][1] >= r[1], [r, s["nav"], clash(s)]); await press(pg, "#readout .x")
                await letters(pg); s = await see(pg, f"wide_{k}"); check(f"1_{k}_wide_letters_every_number_whole", not s["cut"] and not clash(s), [s["cut"], clash(s)])
                await press(pg, "#navEnd"); s = await see(pg, f"ask_{k}", 700); a = s["ask"]; check(f"1_{k}_end_asks_beside_the_course", bool(a) and (vp[0] < 900 or a[0] == s["nav"][0] and a[2] == s["nav"][2]) and not hit(a, s["nav"]) and a[2] <= vp[0] and a[3] <= vp[1], [a, s["nav"]]); await press(pg, "#navAskNo")
                await press(pg, "#btnTrack"); s = await see(pg, f"rec_{k}"); check(f"1_{k}_a_recording_covers_nothing", bool(s["rec"]) and not clash(s), [s["rec"], clash(s)]); await press(pg, "#navDashBtn"); s = await see(pg, f"short_{k}"); check(f"1_{k}_the_short_panel_covers_nothing", bool(s["nav"]) and not s["dash"] and not clash(s), clash(s))
                await press(pg, "#navFull"); s = await see(pg, f"hid_{k}"); check(f"1_{k}_hidden_covers_nothing", not s["nav"] and bool(s["back"]) and not clash(s), clash(s)); await press(pg, "#navBack")
                if vp[0] >= 900:
                    await press(pg, "#navDashBtn"); await list_open(pg); s = await see(pg, f"golist_{k}"); e = [x for x in await water(pg, s, vp) if k != "mini_side" or x[1] != "nav"]; check(f"1_{k}_the_boat_and_the_spot_beside_the_open_list", not e, e)   # (133 nm in the 260 points a mini has left there: no zoom holds both)
                    await tap(pg, (33.1, -118.3)); c = await see(pg, f"golistspot_{k}", 700); r = c["read"]; check(f"1_{k}_a_place_tapped_beside_the_list", bool(r) and c["cardrest"] <= 1 and c["cardrow"][3] <= r[3] <= vp[1] and c["x"][1] >= r[1] and await top(pg, "#readout .x") and await top(pg, "#readout .row .btn") and await top(pg, "#navEnd") and not clash({**c, "read": None}) and not hit(r, c["sheet"]), [r, c["cardrow"], c["cardrest"], c["nav"], clash(c)]); await press(pg, "#readout .x")
                    s = await see(pg); await press(pg, "#navEnd"); a = (await see(pg, "", 700))["ask"]; check(f"1_{k}_end_asks_beside_the_list", bool(a) and a[0] == s["nav"][0] and a[2] == s["nav"][2], [a, s["nav"]]); await press(pg, "#navAskNo"); check(f"1_{k}_beside_the_open_list", bool(s["nav"]) and s["nav"][0] >= s["sheet"][2] and not clash(s), [s["nav"], s["sheet"], clash(s)])
                check(f"1_{k}_no_errors", not pg.errs, pg.errs); await ctx.close()
                ctx, pg = await page(vp); await press(pg, "#btnRuler"); await tap(pg, A); await tap(pg, T); s = await see(pg, f"route_{k}")
                check(f"2_{k}_a_route_covers_nothing", bool(s["route"]) and (vp[0] < 900 or edge(s["route"])) and not clash(s), [s["route"], clash(s)]); await ctx.close()

        async def s_turn():   # turned over with something open: it stays open, inside the screen
            for what in ("spot", "layers", "goto", "form"):
                vp = UP["11"]; ctx, pg = await page(vp); key = {"spot": "read", "layers": "opt", "goto": "nav", "form": None}[what]
                if what == "spot": await tap(pg, T)
                elif what == "layers": await press(pg, "#btnLayers")
                elif what == "goto": await goto(pg, (33.44, -119.9), (32.7, -117.4), 24)
                else: await pg.evaluate("__fix(33.4445, -117.699)"); await press(pg, "#btnCatch"); await pg.wait_for_timeout(700)
                for w, hh in (SIDE["11_side"], vp):
                    await pg.set_viewport_size({"width": w, "height": hh}); s = await see(pg, f"turn_{what}_{w}", 700)
                    if what == "goto": e = await water(pg, s, (w, hh)); check(f"3_turned_to_{w}_the_boat_and_the_spot_in_open_water", not e, [e, s["nav"]])
                    if key: check(f"3_turned_to_{w}_{what}_stays", bool(s[key]) and not clash(s), [s[key], clash(s)])
                    else: f = await pg.evaluate("(e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; })(document.querySelector('#logForm'))"); check(f"3_turned_to_{w}_{what}_stays", f[2] > f[0] and f[0] >= 0 and f[2] <= w and f[3] <= hh, f)
                await ctx.close()

            ctx, pg = await page(vp); await goto(pg); c0 = await pg.evaluate("(sfcT.map.fire('dragstart'), sfcT.map.panBy([90, 60], { animate: false }), sfcT.map.getCenter())")   # moved by hand: it stays there
            await list_open(pg) if vp[0] >= 900 else await pg.set_viewport_size({"width": 1180, "height": 820}); await pg.wait_for_timeout(700); c = await pg.evaluate("sfcT.map.getCenter()"); check("3_a_map_moved_by_hand_stays_where_it_was", abs(c["lat"] - c0["lat"]) < .002 and abs(c["lng"] - c0["lng"]) < .002, [c0, c]); await ctx.close()

        async def s_stay():   # the map stays where the person put it; and the course comes back into sight after the iPad was turned under an open card or a hidden Go To
            vp = SIDE["11_side"]; at = "(() => { const c = sfcT.map.getCenter(); return [c.lat, c.lng, sfcT.map.getZoom()]; })()"; same = lambda a, b: abs(a[0] - b[0]) < .001 and abs(a[1] - b[1]) < .001 and a[2] == b[2]
            async def shift(pg, js): await pg.evaluate(f"void ({js})"); await pg.wait_for_timeout(500); return await pg.evaluate(at)
            for how, js in (("dragged_then_recording", "sfcT.map.fire('dragstart'), sfcT.map.panBy([90, 60], { animate: false }), document.querySelector('#btnTrack').click()"), ("two_fingers", "sfcT.map.panBy([-120, 80], { animate: false })"), ("a_saved_spot_shown", "sfcT.map.setView([33.6, -117.95], sfcT.map.getZoom(), { animate: false })")):
                ctx, pg = await page(vp); await goto(pg); a = await shift(pg, js); await list_open(pg); await pg.wait_for_timeout(500); b = await pg.evaluate(at); check(f"3_{how}_stays_when_the_list_opens", same(a, b), [a, b])
                await press(pg, "#sheetClose"); await pg.set_viewport_size({"width": 820, "height": 1180}); await pg.wait_for_timeout(700); b = await pg.evaluate(at); check(f"3_{how}_stays_when_turned", same(a, b), [a, b]); await ctx.close()
            for k in ("11", "11_side"):   # well along the way, both still in the open: the list changes nothing
                near = (33.55, -118.35); ctx, pg = await page(ALL[k]); await goto(pg, (32.9, -119.2), near, 12); await pg.evaluate("a => __fix(...a)", [33.40, -118.52, 12]); await pg.wait_for_timeout(600); a = await pg.evaluate(at)
                s = await see(pg); e = await water(pg, s, ALL[k], (33.40, -118.52), near); await list_open(pg); s = await see(pg, f"along_{k}", 700); b = await pg.evaluate(at)
                check(f"3_{k}_along_the_way_the_list_keeps_the_scale", not e and same(a, b), [e, a, b]); await pg.evaluate("document.querySelector('#sheet').dataset.state !== 'closed' && document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(500); c = await pg.evaluate(at); check(f"3_{k}_and_so_does_closing_it", c[2] == b[2], [b, c]); await ctx.close()
            far = ((33.44, -119.9), (32.7, -117.4))
            for a_, b_ in (("11_side", "11"), ("11", "11_side")):
                for what in ("card", "hidden"):
                    ctx, pg = await page(ALL[a_]); await goto(pg, *far, 24)
                    if what == "card": await tap(pg, (33.1, -118.3), 700)
                    else: await press(pg, "#navFull")
                    await pg.set_viewport_size({"width": ALL[b_][0], "height": ALL[b_][1]}); await pg.wait_for_timeout(700); await press(pg, "#readout .x" if what == "card" else "#navBack"); s = await see(pg, f"after_{what}_{b_}", 700); e = await water(pg, s, ALL[b_], *far); check(f"3_turned_to_{b_}_with_{what}_then_the_course_is_in_sight", not e and bool(s["nav"]), [e, s["nav"]]); await ctx.close()

        async def s_at():   # what the map shows named beside Go To and beside a route: at the left edge, and moved over with the list open
            for k in ("11_side", "13"):
                for what in ("goto", "route"):
                    ctx, pg = await page(ALL[k], cur="day")
                    if what == "goto": await goto(pg)
                    else: await press(pg, "#btnRuler"); await tap(pg, A); await tap(pg, T)
                    s = await see(pg, f"at_{what}_{k}"); check(f"2_{k}_{what}_the_name_at_the_left_edge", edge(s["at"]) and not clash(s), [s["at"], clash(s)])
                    await list_open(pg); s = await see(pg, f"atlist_{what}_{k}"); check(f"2_{k}_{what}_the_name_beside_the_list", bool(s["at"]) and s["at"][0] >= s["sheet"][2] and not clash(s), [s["at"], clash(s)]); await ctx.close()

        async def s_narrow():   # the list open where the map beside it is narrow: the views' bar whole, and clear of the way back to a hidden Go To
            for vp in ((900, 700), (951, 820), (981, 820), (1024, 768), (1024, 1366)):
                n = f"2_{vp[0]}x{vp[1]}"; ctx, pg = await page(vp); await list_open(pg); s = await see(pg, f"narrow_{vp[0]}_{vp[1]}"); check(f"{n}_the_views_fit_beside_the_list", bool(s["views"]) and not clash(s), [s["views"], clash(s)])
                cut = await pg.evaluate("[...document.querySelectorAll('#views #modes button')].filter(e => e.checkVisibility() && (e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > document.querySelector('#views').getBoundingClientRect().right + 1)).map(e => e.innerText)"); check(f"{n}_every_view_whole", not cut, cut)
                await goto(pg); await list_open(pg); s = await see(pg, f"narrowgo_{vp[0]}_{vp[1]}"); check(f"{n}_go_to_beside_the_list", bool(s["nav"]) and bool(s["sheet"]) and not clash(s), [s["nav"], clash(s)]); e = await water(pg, s, vp, A, T); check(f"{n}_the_boat_and_the_spot_in_open_water", not e, e)
                await press(pg, "#navFull"); s = await see(pg)
                if not s["sheet"]: await list_open(pg)
                s = await see(pg, f"narrowhid_{vp[0]}_{vp[1]}"); check(f"{n}_the_way_back_clear_of_the_views", bool(s["back"]) and bool(s["sheet"]) and bool(s["views"]) and not clash(s), [s["back"], s["views"], clash(s)]); await ctx.close()

        async def s_saved():   # a fish just saved: its card leaves the round buttons alone
            for k, vp in WIDE.items():
                ctx, pg = await page(vp); await pg.evaluate("__fix(33.4445, -117.699)"); await press(pg, "#btnCatch"); await pg.wait_for_timeout(900)
                for _ in range(3):   # the form takes no tap in its first moments, which last longer on a busy computer
                    if await pg.evaluate("!document.querySelector('#logForm').hidden"): await pg.click('#logForm button:has-text("Yellowtail") >> visible=true'); await patient.until(pg, "!document.querySelector('#savedCard').hidden", 3000)
                s = await see(pg, f"saved_{k}")
                check(f"2_{k}_the_saved_card_leaves_the_buttons_free", bool(s["saved"]) and s["saved"][2] <= vp[0] and not [t for t in s["tools"] if hit(t, s["saved"])] and len(s["tools"]) >= 4, [s["saved"], s["tools"]]); await ctx.close()

        async def s_looks():   # the four screen styles, larger text, the iPad's own clock and home bar
            for look, st in LOOKS.items():
                ctx, pg = await page(SIDE["11_side"], **st); s = await see(pg, f"look_{look}"); check(f"4_{look}_edge", edge(s["views"]) and not clash(s), [s["views"], clash(s)]); await goto(pg); s = await see(pg, f"look_goto_{look}"); check(f"4_{look}_goto", edge(s["nav"]) and not clash(s) and not s["cut"], [s["nav"], clash(s), s["cut"]]); await ctx.close()
            for k in ("11", "11_side", "13_side"):
                ctx, pg = await page(ALL[k]); await pg.evaluate("([t, b]) => { const s = document.documentElement.style; s.setProperty('--safe-t', t + 'px'); s.setProperty('--safe-b', b + 'px'); dispatchEvent(new Event('resize')); }", [24, 20]); s = await see(pg, f"safe_{k}")
                check(f"4_{k}_clear_of_the_clock_and_the_home_bar", s["stamp"][1] >= 24 and not clash(s) and s["row"][3] <= ALL[k][1] - 20, [s["stamp"], s["row"], clash(s)]); await goto(pg); s = await see(pg); check(f"4_{k}_goto_too", s["nav"][1] >= 24 and s["catch"][3] <= ALL[k][1] - 20 and not clash(s), clash(s)); await ctx.close()
                ctx, pg = await page(ALL[k]); await pg.evaluate("document.documentElement.style.cssText += '; -webkit-text-size-adjust: 130%; text-size-adjust: 130%'"); await goto(pg); s = await see(pg, f"big_{k}"); check(f"4_{k}_larger_text", not clash(s) and not s["cut"], [clash(s), s["cut"]]); await ctx.close()

        async def s_phones():   # phones keep their own layout, the largest on its side too (where the two buttons stand in the panel's own foot); beside another app an iPad's window is a phone's
            for vp, left, num in (((390, 844), 0, 28), ((430, 932), 0, 28), ((932, 430), 224, 23), ((956, 440), 224, 23), ((507, 1180), 0, 28), ((678, 1180), 0, 28)):
                ctx, pg = await page(vp); await goto(pg); s = await see(pg, f"phone_{vp[0]}"); check(f"5_{vp[0]}x{vp[1]}_go_to_as_it_was", s["nav"][0] == left and s["num"] == num and not [x for x in clash(s) if vp[1] > 480 or x not in (("nav", "catch"), ("nav", "spot"))], [s["nav"], s["num"], clash(s)])
                if vp[0] >= 900: await end(pg); s = await see(pg); check(f"5_{vp[0]}x{vp[1]}_the_views_as_they_were", bool(s["views"]) and s["views"][0] == 392, s["views"])
                await ctx.close()

        parts = [s_edge, s_bars, s_list, s_spot, s_goto, s_more, s_turn, s_stay, s_at, s_narrow, s_saved, s_looks, s_phones]
        async def one(f):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        if not ONLY: parts = {"2": [s_goto, s_more, s_saved, s_phones], "3": [s_spot, s_turn, s_stay, s_looks]}.get(os.environ.get("IPAD_PART"), [s_edge, s_bars, s_list, s_at, s_narrow])   # three files, each well under the 300 seconds one may take: test_ipad_map2.py and test_ipad_map3.py run the rest
        for f in parts:
            if not ONLY or f.__name__ in ONLY: await one(f)
        await br.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
