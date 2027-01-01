"""Map views and their switches while Go To runs (spec: "Change the map while Go To runs"; Kyle, Dec 23, 2026: "need to be able to change between map
overlays and like specific toggles for each").
With the Go To panel showing, Layers opens with the views and their color key on top: pick one and its switches come up under it, with the course line and the
steering numbers still there. The wind's hours show too, and the big dash keeps the Layers button.
    python3 tools/run_gate.py --only test_goto_layers.py"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('GOTO_SHOTS', '/tmp/goto-layer-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800), "320_dv": (320, 568), "390_dv": (390, 844), "side_cut": (844, 390), "side_small_dv": (568, 320)}
A, T = (33.4445, -117.6990), (33.4115, -117.692)   # off Dana Point, about 2 nm apart
GPS = """(() => { let ok = null, last = null; const g = { watchPosition(a) { ok = a; if (last) setTimeout(() => ok && ok(last), 0); return 7; }, clearWatch() { ok = null; }, getCurrentPosition(a) { if (last) setTimeout(() => a(last), 0); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 5, heading = 170) => { last = { coords: { latitude: lat, longitude: lon, accuracy: 6, speed, heading }, timestamp: Date.now() }; if (ok) ok(last); }; })();"""
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', box = s => { const e = $(s); if (!vis(e)) return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); };
  const reach = e => { e.scrollIntoView({ block: 'nearest', inline: 'nearest' }); const b = e.getBoundingClientRect(); return [[.5, .5], [.5, .15], [.5, .85], [.15, .5], [.85, .5]].every(([x, y]) => { const h = document.elementFromPoint(b.left + b.width * x, b.top + b.height * y); return !!h && (h === e || e.contains(h)); }); };
  const layers = []; sfcT.map.eachLayer(l => layers.push(l)); const line = layers.find(l => l.options && l.options.dashArray === '9 7' && l.getLatLngs), on = $('#modes button.on'), v = $('#views'), p = $('#optPanel');
  const s = { W: innerWidth, H: innerHeight, nav: box('#navbar'), opt: box('#optPanel'), views: box('#views'), modes: box('#modes'), key: box('#legend'), keyText: vis($('#legend')) ? $('#legend').innerText.replace(/\\s+/g, ' ').trim() : '', on: on ? on.dataset.mode : null, inPanel: p.contains(v), first: $('#topLeft').firstElementChild === v,
    bot: box('#botBar'), wind: box('#windBar'), day: box('#dayBar'), wx: box('#wxBar'), wxHid: ['#wxPlay', '#wxLabel'].filter(q => vis($(q)) && !reach($(q))), closeAt: vis($('#optClose')) && reach($('#optClose')), anchor: box('#anchorBar'), wxText: $('#wxLabel').textContent, dash: vis($('#navDash')), nums: vis($('#navNums')), dashBtn: $('#navDashBtn').innerText, full: box('#navFull'), act: box('#ndAct'), low: box('#low'), layersBtn: box('#btnLayers'), tools: [...document.querySelectorAll('#tools button')].filter(vis).map(e => e.id), under: [...document.querySelectorAll('#tools button')].filter(vis).filter(e => { const b = e.getBoundingClientRect(); return [[.5, .1], [.5, .9], [.1, .5], [.9, .5]].some(([x, y]) => { const h = document.elementFromPoint(b.left + b.width * x, b.top + b.height * y); return !h || !e.contains(h); }); }).map(e => e.id), toolsBox: (() => { const bs = [...document.querySelectorAll('#tools button')].filter(vis).map(e => e.getBoundingClientRect()); return bs.length ? [Math.min(...bs.map(b => b.left)), Math.min(...bs.map(b => b.top)), Math.max(...bs.map(b => b.right)), Math.max(...bs.map(b => b.bottom))].map(Math.round) : null; })(), water: vis($('#waterBtns')) ? [box('#wbT')[0], box('#wbT')[1], box('#wbC')[2], box('#wbC')[3]] : null, route: box('#routebar'), homeOn: !!document.querySelector('#homePage') && vis(document.querySelector('#homePage')),
    line: line ? line.getLatLngs().map(q => [+q.lat.toFixed(4), +q.lng.toFixed(4)]) : null, over: document.documentElement.scrollWidth > innerWidth, focus: document.activeElement ? document.activeElement.id : '', btype: $('#lBtype').checked, saved: JSON.parse(localStorage.getItem('sfc.state')) };
  s.viewBtns = [...document.querySelectorAll('#modes button')].filter(vis).map(e => { const b = e.getBoundingClientRect(); return [e.dataset.mode, Math.round(b.width), Math.round(b.height), s.inPanel ? reach(e) : null, e.querySelector('span').scrollWidth > e.clientWidth]; });
  s.cant = s.inPanel ? [...p.querySelectorAll('button')].filter(e => vis(e) && !reach(e)).map(e => e.id || e.dataset.opt || e.dataset.mode || e.textContent.trim()) : []; p.scrollTop = 0; for (const e of p.querySelectorAll('.scrolls')) e.scrollLeft = 0; return s; })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)

async def until(pg, js, timeout=20000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), steer=True, **state):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(GPS + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); "
                + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'gray', 'speed': 20, 'navDash': False, 'screen': 'day', **state}))}); }}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "sfcT.layers.ready()"); await pg.wait_for_timeout(400)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
            if steer: await go(pg)
            return ctx, pg, errs
        async def go(pg):   # the way a person starts it: tap the map, then Go to
            await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700)
            await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); await pg.wait_for_timeout(300)
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=350): await patient.click(pg, sel, 5000); return await st(pg, ms)
        async def shot(pg, name): await pg.evaluate("document.querySelector('#toast').hidden = true"); await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        steering = lambda s: bool(s["nav"] and s["line"] and len(s["line"]) == 2 and s["line"][1] == list(T))

        async def views():   # every view, and its own switches, without leaving Go To
            ctx, pg, errs = await page(); s = await st(pg); check("before_layers_the_views_are_away", not s["views"] and s["first"], s["views"]); await shot(pg, "390-goto")
            s = await press(pg, "#btnLayers"); await shot(pg, "390-layers")
            check("layers_brings_the_views", s["inPanel"] and [v[0] for v in s["viewBtns"]] == ["chart", "gray", "sat", "wind"], [s["inPanel"], s["viewBtns"]]); check("views_are_full_size_taps", s["viewBtns"] and all(v[2] >= 44 and v[1] >= 44 and v[3] and not v[4] for v in s["viewBtns"]), s["viewBtns"])
            check("the_key_comes_too", bool(s["key"]) and "ft" in s["keyText"], s["keyText"]); check("go_to_stays_up", steering(s) and s["nums"], [s["nav"], s["line"]])
            for v, bar, word in (("sat", None, ""), ("chart", None, ""), ("wind", "wind", "Wind"), ("gray", "bot", "Depth")):
                s = await press(pg, f"#modes [data-mode={v}]", 700); check(f"{v}_picked_and_layers_stays_open", s["on"] == v and s["opt"] and s["inPanel"], [s["on"], s["opt"]]); check(f"{v}_its_own_switches", bool(s["bot"]) == (bar == "bot") and bool(s["wind"]) == (bar == "wind"), [s["bot"], s["wind"]])
                check(f"{v}_keeps_the_course", steering(s), [s["nav"], s["line"]]); check(f"{v}_key_follows", not word or word in s["keyText"], s["keyText"]); check(f"{v}_every_switch_in_reach", not s["cant"], s["cant"])
            s = await press(pg, "#modes [data-mode=gray]"); check("the_view_that_is_on_tapped_again_changes_nothing", s["opt"] and s["on"] == "gray", [s["opt"], s["on"]])
            was = s["btype"]; s = await press(pg, "#botOpts [data-opt=lBtype]"); check("bottom_type_switches", s["btype"] != was and s["opt"] and steering(s), [was, s["btype"]]); s = await press(pg, "#botOpts [data-opt=lBtype]"); check("bottom_type_switches_back", s["btype"] == was)
            s = await press(pg, "#botStyle [data-tone=sharp]"); check("bottom_style_switches", s["saved"]["tone"] == "sharp" and steering(s), s["saved"].get("tone")); await shot(pg, "390-sharp")
            mini = s["key"]; s = await press(pg, "#legend"); check("the_key_opens_whole_in_the_panel", s["key"] and s["key"][3] - s["key"][1] > mini[3] - mini[1] + 20 and not s["cant"], [mini, s["key"], s["cant"]]); s = await press(pg, "#legend")
            s = await press(pg, "#optClose"); check("closed_the_views_go_back", not s["opt"] and not s["inPanel"] and s["first"] and not s["views"] and s["focus"] == "btnLayers", [s["inPanel"], s["first"], s["views"], s["focus"]])
            await close(ctx, "views", errs)
        async def temps():   # water temperature over a view: its days are in the panel, and picking a view keeps it on
            ctx, pg, errs = await page(mode="temps", ov="temp"); s = await press(pg, "#btnLayers", 700); check("temps_switches_in_the_panel", s["day"] and s["inPanel"] and not s["cant"], [s["day"], s["cant"]]); await shot(pg, "390-temps")
            s = await press(pg, "#modes [data-mode=chart]", 700); check("temps_stay_on_over_a_new_view", s["on"] == "chart" and s["day"] and s["saved"]["temps"], [s["on"], s["day"]]); await close(ctx, "temps", errs)
        async def wind():   # a wind map says which hour it shows
            ctx, pg, errs = await page(); await press(pg, "#btnLayers"); await press(pg, "#modes [data-mode=wind]", 900); await press(pg, "#optClose"); s = await press(pg, "#btnFc"); await shot(pg, "390-wind")   # the hours are folded behind the Forecast button (Kyle, Dec 25; test_map_bars.py)
            check("wind_says_its_hour", s["wx"] and "now" in s["wxText"] and steering(s), [s["wx"], s["wxText"]]); check("wind_hours_clear_of_go_to", s["wx"] and s["wx"][1] > s["nav"][3], [s["wx"], s["nav"]])
            await pg.evaluate("(() => { const e = document.querySelector('#wxSlider'); e.value = 6; e.dispatchEvent(new Event('input', { bubbles: true })); })()"); t = await st(pg); check("wind_hours_move", t["wxText"] != s["wxText"] and "in " in t["wxText"], [s["wxText"], t["wxText"]])
            await press(pg, "#navEnd", 600); s = await press(pg, "#navAskDo"); check("wind_hours_stay_after_end", s["wx"] and s["views"] and s["on"] == "wind"); await close(ctx, "wind", errs)
        async def dash():   # the big dash: Layers is there, makes room for itself, and gives the dash back
            ctx, pg, errs = await page(navDash=True); s = await st(pg); await shot(pg, "390-dash")
            check("big_dash_keeps_one_button", s["dash"] and s["tools"] == ["btnLayers"], [s["dash"], s["tools"]]); lb = s["layersBtn"]; check("big_dash_button_is_clear", lb and lb[2] - lb[0] >= 44 and lb[3] - lb[1] >= 44 and lb[1] > s["nav"][3] and not hit(lb, s["full"]) and lb[3] <= s["low"][1], [lb, s["nav"], s["full"], s["low"]])
            s = await press(pg, "#btnLayers"); await shot(pg, "390-dash-layers"); check("layers_makes_room", s["opt"] and not s["dash"] and s["nums"] and steering(s) and s["inPanel"], [s["dash"], s["nums"], s["opt"]]); check("map_shows_between", s["opt"] and s["opt"][1] - s["nav"][3] >= 200, [s["nav"], s["opt"]])
            await pg.evaluate("a => window.__fix(...a)", (33.44, -117.698)); s = await st(pg); check("a_new_position_keeps_the_room", s["opt"] and not s["dash"] and s["nums"], [s["dash"], s["nums"]])
            s = await press(pg, "#optClose"); check("the_big_dash_comes_back", s["dash"] and not s["nums"] and s["saved"]["navDash"] is True, [s["dash"], s["saved"].get("navDash")])
            await press(pg, "#btnLayers"); s = await press(pg, "#navDashBtn"); check("dash_tapped_brings_it_back_now", s["dash"] and not s["opt"] and s["saved"]["navDash"] is True and "Less" in s["dashBtn"], [s["dash"], s["opt"], s["dashBtn"]])
            s = await press(pg, "#navDashBtn"); check("less_still_means_less", not s["dash"] and s["saved"]["navDash"] is False, s["saved"].get("navDash")); await press(pg, "#btnLayers"); s = await press(pg, "#navDashBtn"); check("dash_from_small_with_layers_open", s["dash"] and not s["opt"] and s["saved"]["navDash"] is True, [s["dash"], s["opt"]]); await close(ctx, "dash", errs)
        async def leaving():   # however Go To or the panel ends, the views are back at the top, where they were
            ctx, pg, errs = await page(steer=False); plain = await st(pg); await go(pg)
            await press(pg, "#btnLayers"); s = await press(pg, "#navFull"); check("full_map_with_layers_open", s["first"] and not s["inPanel"] and s["views"] == plain["views"], [plain["views"], s["views"]]); s = await press(pg, "#navBack")
            check("go_to_back_with_layers_open", s["inPanel"] == bool(s["opt"]) and bool(s["views"]) == bool(s["opt"]), [s["inPanel"], s["opt"], s["views"]])
            if not s["opt"]: await press(pg, "#btnLayers")
            await press(pg, "#navEnd", 600); s = await press(pg, "#navAskDo"); check("end_with_layers_open", s["first"] and not s["nav"] and s["views"] == plain["views"], [plain["views"], s["views"]])
            if s["opt"]: s = await press(pg, "#optClose")
            s = await press(pg, "#btnLayers"); check("without_go_to_layers_is_as_before", s["first"] and not s["inPanel"] and s["views"], [s["inPanel"], s["views"]]); s = await press(pg, "#modes [data-mode=chart]"); check("without_go_to_a_new_view_closes_layers", s["on"] == "chart" and not s["opt"], s["opt"]); s = await press(pg, "#modes [data-mode=chart]"); check("without_go_to_the_view_that_is_on_opens_layers", bool(s["opt"]))
            await press(pg, "#optClose"); await go(pg); await press(pg, "#btnLayers"); await pg.evaluate("sfcT.map.fire('dragstart')"); s = await st(pg); check("moving_the_map_puts_it_away", not s["opt"] and s["first"] and not s["views"], [s["opt"], s["first"]])
            await press(pg, "#btnLayers"); await pg.keyboard.press("Escape"); s = await st(pg); check("escape_puts_it_away", not s["opt"] and s["first"]); await press(pg, "#btnLayers"); await pg.focus("#modes [data-mode=sat]"); await pg.keyboard.press("Enter"); s = await st(pg, 600)
            f = await pg.evaluate("document.activeElement.dataset.mode || ''"); check("keyboard_stays_on_the_view_picked", s["on"] == "sat" and f == "sat" and s["opt"], [s["on"], f]); await pg.click("#btnCross"); s = await st(pg); check("a_map_tool_still_closes_layers", not s["opt"] and s["first"]); await close(ctx, "leaving", errs)
        async def sizes(k):   # the panel never runs under the steering numbers or off the screen, and everything in it can be reached
            vp, wide, cut = SIZES[k], k.endswith("_dv"), k.endswith("_cut"); ctx, pg, errs = await page(vp)
            if wide: await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's machine has wider letters
            if cut: await pg.evaluate("(() => { const s = document.documentElement.style; s.setProperty('--safe-l', '59px'); s.setProperty('--safe-r', '59px'); s.setProperty('--safe-b', '9px'); dispatchEvent(new Event('resize')); })()")   # an iPhone's camera cut-out takes room at both sides
            s = await st(pg); check(f"{k}_map_buttons_clear_of_go_to", "btnLayers" in s["tools"] and not s["under"] and not hit(s["toolsBox"], s["water"]), [s["under"], s["toolsBox"], s["nav"], s["water"]]); s = await press(pg, "#btnLayers"); await shot(pg, f"size-{k}")
            check(f"{k}_clear_of_go_to", s["opt"] and not hit(s["opt"], s["nav"]) and s["opt"][1] >= 0 and s["opt"][3] <= s["H"], [s["opt"], s["nav"]]); check(f"{k}_all_in_reach", s["inPanel"] and not s["cant"] and not s["over"], [s["cant"], s["over"]]); check(f"{k}_views_fit", len(s["viewBtns"]) == 4 and all(v[2] >= 44 and v[1] >= 44 and v[3] and not v[4] for v in s["viewBtns"]) and s["key"], [s["viewBtns"], s["key"]])
            s = await press(pg, "#modes [data-mode=wind]", 900); check(f"{k}_wind_in_reach", s["on"] == "wind" and not s["cant"] and not hit(s["opt"], s["nav"]) and not hit(s["opt"], s["wx"]), [s["cant"], s["opt"], s["nav"], s["wx"]]); check(f"{k}_wind_panel_tall_enough", s["opt"][3] - s["opt"][1] >= 100, s["opt"]); await shot(pg, f"size-{k}-wind"); s = await press(pg, "#optClose"); check(f"{k}_wind_map_buttons_clear", not s["under"] and not hit(s["toolsBox"], s["water"]), [s["under"], s["toolsBox"], s["nav"], s["water"]]); await press(pg, "#navDashBtn"); s = await st(pg); await shot(pg, f"size-{k}-dash")
            # (Log catch and Save spot stand between the panel and the bottom strips since Dec 23, so the room for Layers ends at them)
            lb = s["layersBtn"]; room = (s["act"] if s["act"] and s["act"][1] > s["nav"][3] else s["low"])[1] - s["nav"][3]; check(f"{k}_big_dash_button_clear_or_away", not lb or (not hit(lb, s["nav"]) and not hit(lb, s["full"]) and not hit(lb, s["act"]) and not hit(lb, s["low"])), [lb, s["nav"], s["full"], s["act"], s["low"]]); check(f"{k}_big_dash_button_there_when_it_fits", bool(lb) or room < 110, [lb, room]); check(f"{k}_big_dash_clear_of_the_wind_hours", s["nav"][3] <= s["low"][1] + 1 and not s["wxHid"], [s["nav"], s["low"], s["wxHid"]])
            await press(pg, "#navDashBtn"); await pg.evaluate("(() => { const s = document.querySelector('#stamp'); s.style.minHeight = s.offsetHeight + 17 + 'px'; })()"); await press(pg, "#btnLayers"); s = await press(pg, "#legend"); await shot(pg, f"size-{k}-key")   # a third line in the label and the whole key: the tallest it gets
            check(f"{k}_tallest_close_in_reach", s["closeAt"] and not s["cant"] and not hit(s["opt"], s["nav"]) and not hit(s["opt"], s["full"]) and s["opt"][3] - s["opt"][1] >= 90, [s["closeAt"], s["cant"], s["opt"], s["nav"], s["full"]]); s = await press(pg, "#optClose"); check(f"{k}_close_only_closes", s["nav"] and not s["opt"], [s["nav"], s["opt"]])
            await close(ctx, f"size_{k}", errs)
        async def look(k, state):   # the key's colors are the map's: the same in the panel as at the top
            js = "(() => { let e = document.querySelector('#legend'), f = []; for (; e && e !== document.body; e = e.parentElement) { const x = getComputedStyle(e).filter; if (x && x !== 'none') f.push(e.id); } let m = document.querySelector('#modes'), g = 0; for (; m && m !== document.body; m = m.parentElement) if (getComputedStyle(m).filter.includes('sdnv')) g++; const o = [...document.querySelectorAll('#optPanel > *')].filter(e => e.id !== 'views' && e.getClientRects().length).map(e => (getComputedStyle(e).filter.includes('sdnv') ? 1 : 0) + (getComputedStyle(e.parentElement).filter.includes('sdnv') ? 1 : 0)); return { key: f, modes: g, others: [...new Set(o)] }; })()"
            ctx, pg, errs = await page(steer=False, **state); top = await pg.evaluate(js); await go(pg); await press(pg, "#btnLayers"); s = await pg.evaluate(js); await shot(pg, f"look-{k}"); n = 1 if k == "nv" else 0
            check(f"{k}_key_colors_as_at_the_top", s["key"] == top["key"], [top, s]); check(f"{k}_views_dimmed_once", s["modes"] == top["modes"] == n, [top, s]); check(f"{k}_the_rest_dimmed_once", s["others"] == [n], s); await close(ctx, f"look_{k}", errs)
        async def together():   # with a route open, and with Home opened from Layers
            ctx, pg, errs = await page(); await press(pg, "#btnLayers"); await press(pg, "#btnRuler"); s = await press(pg, "#btnLayers"); await shot(pg, "390-route"); check("layers_with_a_route_open", s["route"] and s["inPanel"] and not hit(s["opt"], s["nav"]) and not hit(s["opt"], s["route"]) and not s["cant"], [s["opt"], s["nav"], s["route"], s["cant"]])
            await press(pg, "#optClose"); await press(pg, "#rbClose"); await press(pg, "#btnLayers"); await press(pg, "#brandHome", 700); await pg.evaluate("document.querySelector('#mapTile').click()"); s = await st(pg, 700); check("home_and_back", s["inPanel"] == bool(s["opt"]) and steering(s), [s["inPanel"], s["opt"], s["first"]]); await close(ctx, "together", errs)
        async def crowded(k):   # with an anchor watch or a route up, the steering numbers and the Layers button stay clear
            ctx, pg, errs = await page(SIZES[k]); await pg.evaluate("(() => { document.querySelector('#anchorBar').hidden = false; document.body.classList.add('anchored'); })()"); await press(pg, "#btnLayers"); s = await st(pg); await shot(pg, f"anchor-{k}")
            check(f"{k}_anchor_watch_clear_of_the_numbers", s["anchor"] and not hit(s["anchor"], s["nav"]) and not hit(s["anchor"], s["opt"]) and s["closeAt"] and not s["cant"] and s["opt"][3] - s["opt"][1] >= 140, [s["anchor"], s["nav"], s["opt"], s["cant"]]); await pg.evaluate("(() => { document.querySelector('#anchorBar').hidden = true; document.body.classList.remove('anchored'); })()")
            await press(pg, "#btnRuler"); s = await st(pg); await shot(pg, f"route-{k}"); check(f"{k}_route_layers_button_in_reach", "btnLayers" in s["tools"] and "btnLayers" not in s["under"], [s["tools"], s["under"], s["toolsBox"], s["route"]])
            s = await press(pg, "#btnLayers"); await shot(pg, f"route-{k}-layers"); check(f"{k}_route_layers_opens", s["opt"] and s["opt"][3] - s["opt"][1] >= 100 and not hit(s["opt"], s["nav"]) and not hit(s["opt"], s["route"]) and s["closeAt"] and not s["cant"], [s["opt"], s["nav"], s["route"], s["cant"]]); s = await press(pg, "#optClose"); check(f"{k}_route_comes_back", bool(s["route"])); await close(ctx, f"crowded_{k}", errs)
        async def spots():   # spots added with Layers left open under another page: their pins land on the open map
            ctx, pg, errs = await page(); await press(pg, "#btnLayers"); await pg.evaluate("document.querySelector('#mineAdd').click()"); s = await st(pg); check("adding_spots_puts_layers_away", not s["opt"] and s["first"], [s["opt"], s["first"]]); await close(ctx, "spots", errs)
        async def playing():   # held sideways Layers takes the wind hours' place, so a forecast that is playing stops
            ctx, pg, errs = await page(SIZES["side"]); await press(pg, "#btnLayers"); await press(pg, "#modes [data-mode=wind]", 900); await press(pg, "#optClose"); await press(pg, "#btnFc"); await press(pg, "#wxPlay", 1500); s = await press(pg, "#btnLayers"); t = await st(pg, 2500); check("playing_stops_under_layers", s["wxText"] == t["wxText"] and "now" not in t["wxText"], [s["wxText"], t["wxText"]]); await close(ctx, "playing", errs)
        async def hours(k):   # a low screen has no room for the wind's hours under the big dash: the map goes back to now, and never shows or plays a later hour that nothing names
            ctx, pg, errs = await page({"low": (844, 340), "side_small": (568, 320), "side": (844, 390), "turned": (390, 844)}[k], navDash=k == "turned"); await press(pg, "#btnLayers"); await press(pg, "#modes [data-mode=wind]", 900); await press(pg, "#optClose")
            if k != "turned": await press(pg, "#btnFc")
            await pg.evaluate("(() => { const e = document.querySelector('#wxSlider'); e.value = 12; e.dispatchEvent(new Event('input', { bubbles: true })); })()"); s = await st(pg); check(f"hours_{k}_a_later_hour_is_named", s["wx"] and "in " in s["wxText"], [s["wx"], s["wxText"]]); await press(pg, "#wxPlay", 300)
            if k == "turned": await pg.set_viewport_size({"width": 844, "height": 340}); s = await st(pg, 700)
            else: s = await press(pg, "#navDashBtn")
            t = await st(pg, 2000); await shot(pg, f"hours-{k}")
            if k == "side": check("hours_side_stay_with_the_dash", s["dash"] and t["wx"] and "in " in t["wxText"], [s["dash"], t["wx"], t["wxText"]])
            else: check(f"hours_{k}_nothing_unnamed_under_the_dash", t["dash"] and not t["wx"] and "now" in t["wxText"], [t["dash"], t["wx"], s["wxText"], t["wxText"]]); t = await press(pg, "#navDashBtn"); t = await press(pg, "#btnFc") if k == "turned" else t; check(f"hours_{k}_come_back_with_less", t["wx"] and "now" in t["wxText"] and not t["dash"], [t["wx"], t["wxText"]])
            await close(ctx, f"hours_{k}", errs)
        async def restart():   # a new Go to with Layers still open: the big dash shows at once
            ctx, pg, errs = await page(SIZES["wide"], steer=False, navDash=True); await press(pg, "#btnLayers"); await pg.evaluate("a => { window.__fix(...a); document.querySelector('#spotList button[data-nav]').click(); }", A); s = await st(pg); check("a_new_go_to_shows_the_big_dash", s["dash"] and not s["opt"], [s["dash"], s["opt"]]); await close(ctx, "restart", errs)
        async def lasts():   # the app closed with a view picked under Go To: it opens the same
            ctx, pg, errs = await page(); await press(pg, "#btnLayers"); await press(pg, "#modes [data-mode=sat]", 600); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1800); s = await st(pg)
            check("reopened_with_the_view_and_go_to", s["on"] == "sat" and s["nav"] and s["first"], [s["on"], s["nav"]]); await close(ctx, "lasts", errs)

        async def tapped(name):   # found by GPT, Dec 26: under a course, a tapped place's Close was behind Go To's panel: held sideways always, upright with the big panel once More was open
            vp = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "pad": (744, 1133), "pad_side": (1024, 768), "wide": (1280, 800), "side_small": (568, 320), "side_mid": (667, 375), "side": (844, 390), "side_large": (932, 430)}[name]
            HITS = "(() => { const see = e => { if (!e || !e.getClientRects().length) return null; const b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && (h === e || e.contains(h) || h.contains(e)); }, r = document.querySelector('#readout'), s = q => see(r.querySelector(q)); return { x: s('.x'), name: s('.rdname'), go: s('#goIt'), whole: (() => { const b = r.querySelector('.x').getBoundingClientRect(), n = r.querySelector('.rdname').getBoundingClientRect(), t = r.getBoundingClientRect().top, v = document.querySelector('#navbar').getBoundingClientRect(); return innerHeight <= 480 || (Math.min(b.top, n.top + 8) >= t - 1 && t >= v.bottom - 1); })(), end: see(document.querySelector('#navEnd')), less: see(document.querySelector('#navDashBtn')), full: see(document.querySelector('#navFull')), turn: see(document.querySelector('.nd-steer')), top: r.getBoundingClientRect().top, open: !r.hidden }; })()"
            for dash in (True, False):
                n = f"tapped_{name}_{'big' if dash else 'small'}"; ctx, pg, errs = await page(vp, navDash=dash); await pg.evaluate("() => void sfcT.map.fire('click', { latlng: L.latLng(33.40, -117.72) })"); await pg.wait_for_timeout(900)
                await still_boxes(pg, "#readout .x", "#readout .rdname", "#goIt", "#navEnd")
                q = await pg.evaluate(HITS); await shot(pg, n); check(f"{n}_the_place_and_its_close_are_in_sight", q["open"] and q["x"] and q["name"] and q["go"] and q["whole"], q); check(f"{n}_and_go_tos_own_buttons", q["end"] and q["less"] and q["full"] is not False, q)
                await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(500)
                await still_boxes(pg, "#readout .x", "#readout .rdname", "#navEnd")
                q = await pg.evaluate(HITS); await shot(pg, n + "-more"); check(f"{n}_with_more_open_too", q["open"] and q["x"] and q["name"] and q["whole"] and q["end"] and q["less"] and q["full"] is not False, q)
                if vp[1] > 480: check(f"{n}_and_the_steering_stays", q["turn"] is not False, q)
                await pg.click("#readout .x"); await pg.wait_for_timeout(400); q = await pg.evaluate(HITS); check(f"{n}_and_close_closes_it", not q["open"] and q["turn"] is not False, q); await close(ctx, n, errs)

        async def under(name):   # found by GPT's review, Dec 26: with a route up as well the card's Close was End's, sideways the boat's own card was behind the panel, and a recording stood on the card's name
            vp = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "pad_side": (1024, 768), "side_small": (568, 320), "side": (844, 390)}[name]
            HITS = "(() => { const see = e => { if (!e || !e.getClientRects().length) return null; const b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && (h === e || e.contains(h) || h.contains(e)); }, r = document.querySelector('#readout'), whole = e => { if (!e || !e.getClientRects().length) return null; const b = e.getBoundingClientRect(); return [[4, 4], [b.width - 4, 4], [4, b.height - 4], [b.width - 4, b.height - 4]].every(([x, y]) => e.contains(document.elementFromPoint(b.left + x, b.top + y))); }; return { x: see(r.querySelector('.x')) && whole(r.querySelector('.x')), name: see(r.querySelector('.rdname, .mest')), end: see(document.querySelector('#navEnd')), open: !r.hidden, ask: !document.querySelector('#navAsk').hidden, bar: document.querySelector('#routebar').getClientRects().length > 0, stop: see(document.querySelector('#recPill')) }; })()"
            for dash in (True, False):
                n = f"under_{name}_{'big' if dash else 'small'}"; ctx, pg, errs = await page(vp, navDash=dash); spot = "document.querySelector('#spotList [data-spot]').click()"; quiet = "document.querySelector('#toast').hidden = true"
                await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(500); await pg.evaluate(spot); await pg.wait_for_timeout(1200)
                await still_boxes(pg, "#readout .x", "#readout .rdname", "#navEnd")
                q = await pg.evaluate(HITS); await shot(pg, n + "-route"); check(f"{n}_with_a_route_up_the_name_and_close_are_in_sight", q["open"] and q["x"] and q["name"] and q["end"], q)
                await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(500)
                await still_boxes(pg, "#readout .x", "#readout .rdname", "#navEnd")
                q = await pg.evaluate(HITS); await shot(pg, n + "-route-more"); check(f"{n}_with_more_open_too", q["x"] and q["name"] and q["end"], q)
                b = await pg.evaluate("(() => { const b = document.querySelector('#readout .x').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()"); await pg.touchscreen.tap(*b) if vp[0] < 1000 else await pg.mouse.click(*b); await pg.wait_for_timeout(500)
                await still_boxes(pg, "#routebar")
                q = await pg.evaluate(HITS); check(f"{n}_and_a_tap_on_close_closes_it", not q["open"] and not q["ask"] and q["bar"], q)
                await pg.evaluate("document.querySelector('#rbClose').click()"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('.leaflet-marker-icon[aria-label^=\"Your boat\"], [aria-label^=\"Your boat. Copy\"]').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))"); await pg.wait_for_timeout(900)
                await still_boxes(pg, "#readout .x", "#readout .rdname, #readout .mest")
                await pg.evaluate(quiet); q = await pg.evaluate(HITS); await shot(pg, n + "-boat"); check(f"{n}_the_boats_own_card_too", q["open"] and q["x"] and q["name"], q)
                await pg.evaluate("document.querySelector('#readout .x').click()"); await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(700); await pg.evaluate(spot); await pg.wait_for_timeout(1000); await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(500)
                await still_boxes(pg, "#readout .x", "#readout .rdname", "#recPill")
                await pg.evaluate(quiet); q = await pg.evaluate(HITS); await shot(pg, n + "-recording-more"); check(f"{n}_and_beside_a_recording", q["x"] and q["name"] and q["stop"], q); await close(ctx, n, errs)

        jobs = [(f"under_{k}", lambda k=k: under(k)) for k in ("320", "375", "390", "430", "pad_side", "side_small", "side")] + [(f"tapped_{k}", lambda k=k: tapped(k)) for k in ("320", "375", "390", "pad", "pad_side", "wide", "side_small", "side_mid", "side", "side_large")] + [("views", views), ("temps", temps), ("wind", wind), ("dash", dash), ("leaving", leaving), ("lasts", lasts), ("together", together), ("spots", spots), ("playing", playing), ("restart", restart)] + [(f"crowded_{k}", lambda k=k: crowded(k)) for k in ("320", "375", "390", "side")] + [(f"hours_{k}", lambda k=k: hours(k)) for k in ("low", "side_small", "side", "turned")] + [(f"size_{k}", lambda k=k: sizes(k)) for k in SIZES] + [(f"look_{k}", lambda k=k, v=v: look(k, v)) for k, v in {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}.items()]
        sem = asyncio.Semaphore(3)
        async def run(name, f):
            if only and name not in only.split(','): return
            async with sem:
                try: await f()
                except Exception as e: check(f"{name}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print('\n'.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
