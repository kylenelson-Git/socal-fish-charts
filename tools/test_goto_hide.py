"""Hide Go To and keep the course (spec: "Hide Go To and keep the course"; Kyle, Dec 23, 2026).
One tap on Full map takes the whole Go To panel away. The course line, the target and the boat stay, the map works as it does without Go To, and one
small button brings the panel back. That button also says when the GPS stops and when the boat arrives.
    python3 tools/run_gate.py --only test_goto_hide.py"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('GOTO_SHOTS', '/tmp/goto-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "360": (360, 740), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
A, T = (33.4445, -117.6990), {"lat": 33.4115, "lon": -117.692, "name": "Reef 1"}   # off Dana Point, about 2 nm apart
GALE = {"properties": {"id": "urn:test:gale", "event": "Gale Warning", "headline": "test", "description": "* WHAT...West winds 35 to 40 kt.", "geocode": {"UGC": ["PZZ740", "PZZ745"]},
        "onset": (FIX - datetime.timedelta(hours=1)).isoformat(), "ends": (FIX + datetime.timedelta(hours=15.75)).isoformat()}}
# a GPS the test drives: __fix(lat, lon, m/s, course) is a position, __gpsErr(1) is "blocked", __gpsErr(3) is "no position in time"
# Track and Go To each have their own watch. Starting one must not silently replace the other.
GPS = """(() => { const w = new Map(); let n = 0, last = null; const g = {
  watchPosition(a, b) { const k = ++n; w.set(k, [a, b]); if (last) setTimeout(() => w.has(k) && a(last), 0); return k; },
  clearWatch(k) { w.delete(k); window.__cleared = (window.__cleared || 0) + 1; },
  getCurrentPosition(a, b) { last ? a(last) : b({ code: 2 }); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 5, heading = 170, accuracy = 6, old = 0) => { last = { coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() - old }; for (const [a] of [...w.values()]) a(last); return w.size > 0; }; window.__forget = () => { last = null; };
  window.__gpsErr = code => { for (const [, b] of [...w.values()]) if (b) b({ code }); return w.size > 0; }; window.__watching = () => w.size > 0;
  window.__buzz = 0; Object.defineProperty(Navigator.prototype, 'vibrate', { value: () => { window.__buzz++; return true; } }); })();"""
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', $ = s => document.querySelector(s), box = s => { const e = $(s); if (!vis(e)) return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const txt = s => vis($(s)) ? $(s).innerText.replace(/\\s+/g, ' ').trim() : '', back = $('#navBack'), css = back && vis(back) ? getComputedStyle(back) : null;
  const reach = s => { const e = $(s); if (!vis(e)) return 0; const b = e.getBoundingClientRect(); let n = 0; for (let i = 0; i < 100; i++) { const h = document.elementFromPoint(b.left + b.width * (i % 10 + .5) / 10, b.top + b.height * (Math.floor(i / 10) + .5) / 10); if (h && e.contains(h)) n++; } return n; };
  const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, ratio = (a, b) => { a = lum(rgb(a)); b = lum(rgb(b)); return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2); };
  const layers = []; sfcT.map.eachLayer(l => layers.push(l)); const line = layers.find(l => l.options && l.options.dashArray === '9 7' && l.getLatLngs), ring = layers.find(l => l.options && l.options.radius === 12 && l.options.color === '#ff00c8'), boat = $('.boat');
  const cut = [...document.querySelectorAll('#navBack, #navBack *, #navFull, #navFull *, #navName')].filter(vis).filter(e => e.id !== 'navName' && (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline')).map(e => (e.id || e.tagName) + ':' + e.innerText);
  return { W: innerWidth, H: innerHeight, cut, over: document.documentElement.scrollWidth > innerWidth, nav: box('#navbar'), full: box('#navFull'), fullText: txt('#navFull'), fullReach: reach('#navFull'), back: box('#navBack'), backText: txt('#navBack'), backReach: reach('#navBack'), backName: back ? back.getAttribute('aria-label') : null,
    alarm: back ? back.classList.contains('bad') : null, ink: css ? ratio(css.color, css.backgroundColor) : null, bg: css ? css.backgroundColor : null, tabInk: vis($('#navFull span')) ? ratio(getComputedStyle($('#navFull span')).color, getComputedStyle($('#navFull span')).backgroundColor) : null,
    dash: vis($('#navDash')), nums: vis($('#navNums')), dashBtn: txt('#navDashBtn'), name: txt('#navName'), cls: document.body.className,
    home: box('#brandHome'), stamp: box('#stamp'), views: box('#views'), tools: [...document.querySelectorAll('#tools button')].filter(vis).map(e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; }),
    water: box('#waterBtns'), low: box('#low'), wx: box('#wxBar'), opt: box('#optPanel'), read: box('#readout'), route: box('#routebar'), rec: box('#recPill'), zoom: box('.leaflet-control-zoom'), shelf: box('#wbShelf'), hud: box('#hud'), tip: box('#tipStrip'), anchor: box('#anchorBar'), sub: txt('#navSub'), msg: txt('#navDash .nd-msg'), said: ($('#navSaid') || {}).textContent, zoomAt: sfcT.map.getZoom(), center: [sfcT.map.getCenter().lat, sfcT.map.getCenter().lng], toast: box('#toast'), toastText: txt('#toast'),
    line: line ? line.getLatLngs().map(p => [+p.lat.toFixed(4), +p.lng.toFixed(4)]) : null, ring: ring ? [ring.getLatLng().lat, ring.getLatLng().lng] : null, boat: !!boat, saved: JSON.parse(localStorage.getItem('sfc.navTo') || 'null'), focus: document.activeElement ? document.activeElement.id : '' }; })()"""
# every word on the panel against what's really behind it, as Night vision's red filter shows both
PANEL = """(() => { const rgb = s => { const c = s.match(/[\\d.]+/g).map(Number); return c.length < 4 ? [...c, 1] : c; }, lum = c => { const [r, g, b] = c.map(v => { v = Math.min(255, v) / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bar = document.querySelector('#navbar'), red = getComputedStyle(bar).filter.includes('sdnv'), seen = ([r, g, b]) => red ? [r + .7152 * g + .0722 * b, .12 * r + .0858 * g + .0087 * b, 0] : [r, g, b];
  const over = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3])), back = e => { const c = rgb(getComputedStyle(e).backgroundColor); return c[3] >= 1 || e === bar ? c.slice(0, 3) : over(c, back(e.parentElement)); };
  return [...bar.querySelectorAll('*')].filter(e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const u = back(e), a = lum(seen(over(rgb(getComputedStyle(e).color), u))), b = lum(seen(u)); return [e.textContent.trim().slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }); })()"""
WRAPS = """[...document.querySelectorAll('#navNums .nb')].map(e => { const b = e.querySelector('b'), r = document.createRange(); r.selectNodeContents(b); const w = r.getBoundingClientRect(), box = e.getBoundingClientRect(); return { t: b.textContent, lines: Math.round(b.getBoundingClientRect().height / parseFloat(getComputedStyle(b).lineHeight)), left: w.left, right: w.right, out: w.right > innerWidth - 4 || w.left < 4, small: parseFloat(getComputedStyle(b).fontSize) }; })"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def tall(b, n=44): return bool(b) and b[3] - b[1] >= n and b[2] - b[0] >= n
def clash(s, me):   # what the tab or the button touches, or that it leaves the screen
    others = {k: s[k] for k in ("home", "stamp", "views", "water", "low", "wx", "opt", "read", "route", "rec", "zoom", "shelf", "hud", "tip", "anchor") if s[k]}; others.update({f"tool{i}": b for i, b in enumerate(s["tools"])}); b = s[me]
    return [k for k, o in others.items() if hit(b, o)] + (["off the screen"] if b[0] < 0 or b[2] > s["W"] or b[1] < 0 or b[3] > s["H"] else []) + s["cut"] + (["page scrolls sideways"] if s["over"] else [])

async def until(pg, js, timeout=9000):   # the app's own security policy refuses Playwright's text-built waits, so ask again and again instead
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def ready(pg):
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "sfcT.layers.ready()", timeout=20000); await pg.wait_for_timeout(500)
        async def page(vp=(390, 844), state=None, alerts=(), go=True, nav=None, storms=None):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(GPS + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); "
                + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'speed': 20, 'navDash': False, **(state or {})}))}); " + (f"localStorage.setItem('sfc.navTo', {json.dumps(json.dumps(nav))}); " if nav else "") + "}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if storms: await pg.route("**/data/storms.json*", lambda r: r.fulfill(json=storms))
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"features": list(alerts)})))
            await pg.goto(BASE); await ready(pg)
            if go: await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
            return ctx, pg, errs
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=350): await patient.click(pg, sel, 5000); return await st(pg, ms)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def fix(pg, lat, lon, speed=5, heading=170, ms=250): await pg.evaluate("a => window.__fix(...a)", [lat, lon, speed, heading]); return await st(pg, ms)
        async def travel(pg, lat, lon, speed=5, heading=170, ms=250):
            # Move the fixture clock, not the GPS acceptance limit. Allow at least
            # the travel time at 20 m/s between distinct layout samples.
            previous = getattr(pg, "boat_at", A)
            if previous != (lat, lon):
                meters = await pg.evaluate("a => sfcT.map.distance(a[0], a[1])", [previous, [lat, lon]])
                await pg.clock.fast_forward(int(meters / 20 * 1000) + 1)
            pg.boat_at = (lat, lon)
            return await fix(pg, lat, lon, speed, heading, ms)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        async def quiet(pg): await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def tap(pg, lat, lon, ms=700): await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", [lat, lon]); return await st(pg, ms)
        async def steer(pg, lat=T["lat"], lon=T["lon"]):   # the way a person starts it: tap the map, then Go to
            await pg.evaluate("a => window.__fix(...a)", [*A, 5, 170]); await tap(pg, lat, lon); await pg.click('#goIt'); await pg.wait_for_timeout(300); await quiet(pg); return await fix(pg, *A)

        async def basics():
            ctx, pg, errs = await page(); s0 = await st(pg); s = await steer(pg); await shot(pg, "390-showing")
            check("the_panel_starts_showing", s["nav"] and not s["back"] and s["nums"], [s["nav"], s["back"]]); check("full_map_tab_on_the_panel", "Full map" in s["fullText"] and tall(s["full"]) and s["fullReach"] >= 90 and s["full"][3] > s["nav"][3], [s["fullText"], s["full"], s["fullReach"], s["nav"]])
            h = await press(pg, "#navFull", 500); await shot(pg, "390-hidden")
            check("one_tap_hides_it_all", not h["nav"] and not h["full"] and not h["dash"] and not h["nums"], [h["nav"], h["full"]]); check("the_course_stays", h["line"] and len(h["line"]) == 2 and h["line"][1] == [T["lat"], T["lon"]] and h["ring"] and h["boat"], [h["line"], h["ring"], h["boat"]])
            check("the_map_is_as_without_go_to", all(h[k] == s0[k] for k in ("views", "water", "tools", "low", "home", "stamp")) and "navigating" not in h["cls"] and "navdash" not in h["cls"], {k: [s0[k], h[k]] for k in ("views", "water", "tools", "low")} | {"cls": h["cls"]})
            check("one_button_to_bring_it_back", tall(h["back"]) and h["backReach"] >= 95 and h["back"][2] - h["back"][0] <= 64 and h["back"][3] - h["back"][1] <= 60 and h["back"][0] > h["W"] / 2 and h["back"][1] < 130, [h["back"], h["backReach"]]); check("it_says_the_distance", h["backText"] == "2.0 nm" and not h["alarm"], h["backText"])
            check("it_says_so_aloud", all(w in h["backName"] for w in ("Go To", "Reef", "2.0 nautical miles")) or all(w in h["backName"] for w in ("Go To", "33°", "2.0 nautical miles")), h["backName"])
            m = await travel(pg, 33.4300, -117.6960); check("course_and_distance_keep_moving", m["line"][0] == [33.43, -117.696] and m["backText"] == "1.1 nm" and not m["nav"], [m["line"], m["backText"]])
            r = await press(pg, "#navBack"); check("a_tap_brings_the_panel_back", r["nav"] and not r["back"] and r["nums"] and r["full"] and "navigating" in r["cls"] and not r["views"], [r["nav"], r["back"], r["cls"]]); check("with_todays_numbers", "1.1" in await pg.inner_text("#navNums"), await pg.inner_text("#navNums"))
            await press(pg, "#navEnd", 600); e = await press(pg, "#navAskDo"); check("end_clears_it_all", not e["nav"] and not e["back"] and not e["line"] and not e["ring"] and e["saved"] is None and not await pg.evaluate("window.__watching()"), [e["nav"], e["back"], e["line"], e["saved"]]); await close(ctx, "basics", errs)

        async def dash():   # the big form hides the same way, and comes back big
            ctx, pg, errs = await page(state={"navDash": True}); s = await steer(pg); await shot(pg, "390-dash"); check("big_dash_has_the_tab", s["dash"] and tall(s["full"]) and s["fullReach"] >= 90 and s["dashBtn"] == "Less ▴", [s["dash"], s["full"], s["dashBtn"]])
            h = await press(pg, "#navFull"); check("big_dash_hides_whole", not h["nav"] and not h["dash"] and h["back"] and h["water"] and len(h["tools"]) >= 4 and "navdash" not in h["cls"], [h["nav"], h["water"], h["tools"], h["cls"]])
            h = await travel(pg, 33.44, -117.698); await pg.evaluate("sfcT.layers.apply()"); h = await st(pg); check("a_new_position_doesnt_bring_it_back", not h["nav"] and not h["dash"] and h["back"] and h["water"] and "navdash" not in h["cls"], [h["nav"], h["water"], h["cls"]])
            r = await press(pg, "#navBack"); check("it_comes_back_big", r["nav"] and r["dash"] and not r["nums"] and not r["water"], [r["nav"], r["dash"], r["water"]]); r = await press(pg, "#navDashBtn"); check("less_folds_to_the_small_bar", r["nav"] and not r["dash"] and r["nums"] and r["dashBtn"] == "Dash ▾" and r["full"], [r["dash"], r["dashBtn"]])
            # the map drawn again while the big panel is up mustn't leave the Temps and Currents buttons put away after it
            await press(pg, "#navDashBtn"); await pg.evaluate("sfcT.layers.apply()"); a = await st(pg); r = await press(pg, "#navDashBtn"); check("less_brings_the_temps_and_currents_buttons_back", a["dash"] and not a["water"] and not r["dash"] and r["water"], [a["water"], r["water"]])
            await press(pg, "#navDashBtn"); await pg.evaluate("sfcT.layers.apply()"); r = await press(pg, "#navFull"); check("so_does_the_full_map", r["back"] and r["water"], r["water"]); await press(pg, "#navBack"); await press(pg, "#navDashBtn")
            h = await press(pg, "#navFull"); await pg.evaluate("(() => { const c = document.querySelector('#setDash'); c.checked = true; c.dispatchEvent(new Event('change')); })()"); h = await st(pg); check("the_setting_doesnt_bring_it_back", not h["nav"] and h["back"] and "navdash" not in h["cls"], [h["nav"], h["cls"]])
            await pg.evaluate("(() => { const c = document.querySelector('#setKn'); c.value = 15; c.dispatchEvent(new Event('change')); })()"); h = await st(pg); check("nor_does_a_new_cruising_speed", not h["nav"] and h["back"], h["nav"]); await close(ctx, "dash", errs)

        async def works():   # the map does everything it does without Go To
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull")
            s = await tap(pg, 33.38, -117.72); await shot(pg, "390-hidden-spot"); check("a_spot_opens", s["read"] and s["back"] and not clash(s, "back"), [s["read"], s["back"] and clash(s, "back")]); await pg.evaluate("document.querySelector('#readout .rd-x, #readout .x, #readout [aria-label=Close]').click()"); await st(pg)
            for m in ("wind", "chart", "sat", "gray"):
                await pg.evaluate("m => { document.querySelector(`#modes [data-mode=${m}]`).click(); if (m === 'wind') document.querySelector('#btnFc').click(); }", m); s = await st(pg, 600); check(f"{m}_view_works", s["back"] and not clash(s, "back") and (m != "wind" or s["wx"]), [s["wx"], s["back"] and clash(s, "back")])
            s = await press(pg, "#btnLayers", 500); check("layers_open", s["opt"] and not s["nav"], s["opt"]); await tap(pg, 33.38, -117.72)
            await pg.evaluate("document.querySelector('#btnTrack').click()"); await quiet(pg); s = await st(pg, 900); check("recording_works", s["rec"] and not clash(s, "back"), [s["rec"], clash(s, "back")]); await close(ctx, "works", errs)

        async def aging(k, big):   # Kyle's screenshot, Dec 23, 11:39 AM: a warning grew to "Last known" while Go To ran, and the taller label covered the tops of Dash and End
            async def clear(name, s, last=True):   # the label and Home never touch the panel or its buttons, and each button can be tapped all over
                r = await pg.evaluate("""() => ['#navEnd', '#navDashBtn', '#navFull'].map(q => { const e = document.querySelector(q), b = e.getBoundingClientRect(); let n = 0; for (let i = 0; i < 100; i++) { const h = document.elementFromPoint(b.left + b.width * (i % 10 + .5) / 10, b.top + b.height * (Math.floor(i / 10) + .5) / 10); if (h && e.contains(h)) n++; } return { q, n, b: [b.left, b.top, b.right, b.bottom] }; })""")
                say = await pg.inner_text("#stamp"); whole = await pg.evaluate("[...document.querySelectorAll('#stamp .sl > *')].every(e => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 2)")
                bad = [f"{m} on {n}" for m in ("stamp", "home") for n, b in [("panel", s["nav"])] + [(x["q"], x["b"]) for x in r] if hit(s[m], b)]
                check(f"{name}_the_label_covers_nothing_of_the_panel", s["nav"] and not bad and all(x["n"] >= 88 for x in r) and whole and s["stamp"][2] <= s["W"], [bad, r, s["stamp"], s["nav"], say])
                if last: check(f"{name}_it_says_last_known", "last known" in say.lower(), say)
            near = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'storms_test.json'))); near["built"] = (FIX - datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%MZ"); near["storms"][0]["track"].append({"lat": 29.0, "lon": -116.0, "t": "2026-12-14 12:00 PM Mon", "kt": 45, "cls": "Tropical Storm"})
            for what, storms in (("Small Craft Advisory", None), ("Hurricane Force Wind Warning", None), ("Hurricane Force Wind Warning", near)):
                n = f"{k}_{'big' if big else 'small'}_{what.split()[0].lower()}{'_storm' if storms else ''}"; warn = {"properties": {**GALE["properties"], "id": "urn:test:" + what, "event": what}}
                ctx, pg, errs = await page(SIZES[k], state={"navDash": big}, alerts=[warn], storms=storms)
                await pg.evaluate("t => { document.documentElement.style.setProperty('--safe-t', t + 'px'); dispatchEvent(new Event('resize')); }", 0 if k.startswith("side") else 47)   # an iPhone's clock and camera
                s = await steer(pg); await clear(n + "_checked", s, last=False)
                await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.abort()); await pg.clock.fast_forward(40 * 60000); await st(pg, 900); await quiet(pg); s = await fix(pg, *A, ms=600); await shot(pg, "aging-" + n); await clear(n + "_unchecked", s)
                await press(pg, "#navFull"); s = await press(pg, "#navBack", 500); await clear(n + "_brought_back", s)
                # and the warning getting old while the panel is away
                await pg.unroute("https://api.weather.gov/alerts/active*"); await close(ctx, n, errs)
                ctx, pg, errs = await page(SIZES[k], state={"navDash": big}, alerts=[warn], storms=storms); await steer(pg); await press(pg, "#navFull"); await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.abort()); await pg.clock.fast_forward(40 * 60000); await st(pg, 900); await quiet(pg); await fix(pg, *A)
                s = await press(pg, "#navBack", 500); await clear(n + "_aged_while_hidden", s); await close(ctx, n + "_hidden", errs)

        async def gps():   # an old boat position never passes for a new one
            ctx, pg, errs = await page(); await steer(pg); h = await press(pg, "#navFull"); check("good_gps_no_alarm", not h["alarm"] and h["backText"] == "2.0 nm", h["backText"])
            await pg.clock.fast_forward(50000); h = await st(pg); check("50_seconds_is_still_good", not h["alarm"], h["backText"]); await pg.clock.fast_forward(25000); h = await st(pg); check("over_a_minute_says_its_age", h["alarm"] and h["backText"] == "GPS 1 min old" and "1 minute" in h["backName"], [h["alarm"], h["backText"], h["backName"]])
            await pg.clock.fast_forward(11 * 60000); h = await st(pg); await shot(pg, "390-old-gps"); check("the_age_grows_and_fits", h["alarm"] and h["backText"] == "GPS 12 min old" and not clash(h, "back"), [h["backText"], clash(h, "back")]); await pg.clock.fast_forward(100 * 60000); h = await st(pg); check("past_an_hour", h["backText"] == "GPS 1+ hr old" and not clash(h, "back"), h["backText"])
            h = await fix(pg, 33.43, -117.696); check("a_new_position_clears_it", not h["alarm"] and h["backText"] == "1.1 nm", h["backText"])
            await pg.evaluate("window.__gpsErr(3)"); h = await st(pg); await shot(pg, "390-no-gps"); check("no_position_says_no_gps", h["alarm"] and h["backText"] == "No GPS" and not clash(h, "back") and not h["nav"], [h["alarm"], h["backText"]]); await pg.clock.fast_forward(15000); h = await st(pg); check("and_keeps_saying_so", h["alarm"] and h["backText"] == "No GPS", h["backText"])
            h = await fix(pg, 33.43, -117.696); check("cleared_again", not h["alarm"], h["backText"]); await pg.evaluate("window.__gpsErr(1)"); h = await st(pg); check("blocked_location_says_so", h["alarm"] and h["backText"] == "Loc. off" and "ocation is off" in h["backName"], [h["backText"], h["backName"]])
            r = await press(pg, "#navBack"); check("and_the_panel_has_the_help", r["nav"] and "Location is off" in await pg.inner_text("#navSub"), await pg.inner_text("#navSub")); await close(ctx, "gps", errs)

        async def trust():   # what the first fresh review found: a doubtful position never looks like a good one, in the button or in the panel
            for big in (False, True):
                k = "big" if big else "small"; line = "msg" if big else "sub"; ctx, pg, errs = await page(state={"navDash": big}); await steer(pg); await press(pg, "#navFull"); await pg.clock.fast_forward(12 * 60000); await st(pg); r = await press(pg, "#navBack"); await shot(pg, f"390-old-gps-{k}")
                check(f"{k}_panel_says_the_position_is_old", "GPS position is 12 minutes old" in r[line], r[line]); await pg.clock.fast_forward(60000); r = await st(pg); check(f"{k}_panel_counts_on", "13 minutes old" in r[line], r[line]); r = await fix(pg, 33.43, -117.696); check(f"{k}_panel_clears_with_a_new_one", "old" not in r[line], r[line])
                await pg.evaluate("window.__fix(33.43, -117.696, 5, 170, 4000)"); r = await st(pg); check(f"{k}_panel_says_the_gps_is_rough", "rough" in r[line] and "4000 m" in r[line], r[line]); h = await press(pg, "#navFull"); check(f"{k}_button_says_the_gps_is_rough", h["alarm"] and h["backText"] == "Rough GPS" and "4000 meters" in h["backName"] and not clash(h, "back"), [h["backText"], h["backName"]]); await close(ctx, f"trust_{k}", errs)
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull"); await pg.evaluate("window.__fix(33.43, -117.696, 5, 170, 6, 20 * 60000)"); h = await st(pg); check("a_late_delivered_position_shows_its_own_age", h["alarm"] and h["backText"] == "GPS 20 min old", h["backText"]); await fix(pg, *A)
            await pg.evaluate("window.__gpsErr(3); window.__forget()"); await tap(pg, 33.38, -117.72); await pg.click("#goIt"); await st(pg); h = await press(pg, "#navFull"); check("a_new_go_to_doesnt_clear_no_gps", h["alarm"] and h["backText"] == "No GPS", h["backText"]); h = await fix(pg, *A); check("a_new_position_does", not h["alarm"], h["backText"])
            await pg.evaluate("window.__gpsErr(1); window.__forget()"); h = await st(pg); n = await pg.evaluate("window.__cleared || 0"); await tap(pg, 33.40, -117.73); await pg.click("#goIt"); await st(pg); h = await press(pg, "#navFull"); check("a_new_go_to_after_blocked_asks_again", h["alarm"] and h["backText"] == "No GPS" and await pg.evaluate("window.__cleared || 0") > n and await pg.evaluate("window.__watching()"), [h["backText"], await pg.evaluate("window.__cleared || 0")]); h = await fix(pg, *A); check("and_hears_the_answer", not h["alarm"] and h["backText"].endswith("nm"), h["backText"])
            await close(ctx, "trust", errs)

        async def quietly():   # said aloud once when the GPS fails and once when it's back; one timer; the wake-up look; the map left alone; a covered card closed
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull"); await pg.evaluate("window.__said = []; new MutationObserver(() => window.__said.push(document.querySelector('#navSaid').textContent)).observe(document.querySelector('#navSaid') || document.body, { childList: true, characterData: true, subtree: true })")
            await pg.evaluate("window.__gpsErr(3)"); await st(pg); await pg.clock.run_for(20000); await travel(pg, 33.43, -117.696); await travel(pg, 33.42, -117.694); said = await pg.evaluate("window.__said"); check("said_once_each_way", len(said) == 2 and "No GPS" in said[0] and "GPS is back" in said[1], said)
            for _ in range(5): await pg.evaluate("document.querySelector('#navBack').click(); document.querySelector('#navFull').click()")
            await pg.evaluate("window.__n = 0; new MutationObserver(r => window.__n += r.filter(x => x.type === 'attributes').length).observe(document.querySelector('#navBack'), { attributes: true, attributeFilter: ['aria-label'] })"); await pg.clock.run_for(15000); n = await pg.evaluate("window.__n"); check("one_timer_after_many_taps", 2 <= n <= 4, n)
            await pg.evaluate("(() => { const o = Date.now; const t = o() + 9 * 60000; Date.now = () => t; Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' }); document.dispatchEvent(new Event('visibilitychange')); })()"); said = await pg.evaluate("document.querySelector('#navBack b').textContent"); check("waking_the_phone_shows_the_age_at_once", said == "GPS 9 min old", said); await close(ctx, "quietly", errs)
            ctx, pg, errs = await page(nav={**T, "hid": True}, go=False); await pg.wait_for_timeout(1300); await pg.evaluate("sfcT.map.fire('dragstart'); void sfcT.map.setView([32.9, -118.3], 11, { animate: false })"); s = await fix(pg, *A); check("the_first_position_leaves_a_moved_map_alone", s["zoomAt"] == 11 and abs(s["center"][0] - 32.9) < .02 and s["line"], [s["zoomAt"], s["center"]]); await close(ctx, "moved_map", errs)
            ctx, pg, errs = await page(SIZES["320"], state={"navDash": True}); await steer(pg); await press(pg, "#navFull"); s = await tap(pg, 33.38, -117.72); r = await press(pg, "#navBack"); check("a_card_the_panel_would_cover_closes", s["read"] and r["nav"] and not r["read"], [s["read"], r["nav"], r["read"]]); await close(ctx, "covered", errs)
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull"); s = await tap(pg, 33.38, -117.72); r = await press(pg, "#navBack"); check("a_card_beside_the_panel_stays", s["read"] and r["nav"] and r["read"], [r["nav"], r["read"]]); await pg.evaluate("sfcHomeOff()"); await press(pg, "#navFull"); s = await st(pg); check("with_home_off_it_still_fits", s["back"] and not clash(s, "back"), [s["back"], s["back"] and clash(s, "back")]); await pg.evaluate("document.querySelector('#navBack').click()"); s = await st(pg); check("with_home_off_it_comes_back", s["nav"] and s["fullReach"] >= 90, [s["nav"], s["fullReach"]]); await close(ctx, "beside", errs)

        async def pages():
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull")
            for sec in ("plan", "log", "groups", "settings"):
                await pg.evaluate("s => { location.hash = s; }", sec); await st(pg, 700); on = await pg.evaluate("(() => { const e = document.querySelector('#navBack'), b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && e.contains(h) || !e.inert && !e.closest('[inert]'); })()"); check(f"out_of_reach_on_{sec}", not on, on)
            await pg.evaluate("location.hash = 'map'"); s = await st(pg, 700); check("and_back_on_the_map", s["back"] and s["backReach"] >= 95, [s["back"], s["backReach"]]); await close(ctx, "pages", errs)

        async def framing(k):   # tapping Go to shows the boat and the spot, both in the open part of the map: not under the panel, its tab, the buttons or the row at the bottom, and not off the screen
            OPEN = """(() => { const m = sfcT.map.getContainer().getBoundingClientRect(), on = ll => { const p = sfcT.map.latLngToContainerPoint(ll); return [m.left + p.x, m.top + p.y]; }, ends = Object.values(sfcT.map._layers).find(l => l.options && l.options.color === '#ff00c8' && l.getLatLngs).getLatLngs().map(on);
              const over = ['#navbar', '#navFull', '#navBack', '#stamp', '#brandHome', '#low', '#wxBar', '#recPill', ...document.querySelectorAll('#tools button, #lowLeft .wb')].map(e => typeof e === 'string' ? document.querySelector(e) : e).filter(e => e && e.getClientRects().length).map(e => [e.id, e.getBoundingClientRect()]).filter(b => b[1].width && b[1].height);
              return { zoom: sfcT.map.getZoom(), ends: ends.map(p => p.map(Math.round)), size: [innerWidth, innerHeight], under: ends.map(p => p[0] < 4 || p[1] < 4 || p[0] > innerWidth - 4 || p[1] > innerHeight - 4 ? ['off the screen'] : over.filter(([, b]) => p[0] > b.left - 4 && p[0] < b.right + 4 && p[1] > b.top - 4 && p[1] < b.bottom + 4).map(x => x[0])) }; })()"""
            for dash in (False, True):
                for name, to in (("near", (T["lat"], T["lon"])), ("south", (32.70, -117.75)), ("west", (33.40, -118.60)), ("far", (32.45, -119.6))):
                    ctx, pg, errs = await page(SIZES[k], state={"navDash": dash}); await steer(pg, *to); await pg.wait_for_timeout(500); o = await pg.evaluate(OPEN); n = f"{k}_{'big' if dash else 'small'}_{name}"; await shot(pg, f"frame-{n}")
                    roomy = name == "near" or name != "far" and (k in ("390", "wide") or k in ("320", "375", "side") and not dash)   # (elsewhere no gap may hold both: the big panel on a small or sideways phone, or a spot 110 nm off, where the map stops at its own north edge)
                    check(f"{n}_boat_and_spot_{'in_the_open' if roomy else 'on_the_screen'}", (not any(o["under"]) if roomy else "off the screen" not in o["under"][0] + o["under"][1]) and (name != "near" or o["zoom"] >= 9), o); await close(ctx, f"frame_{n}", errs)

        async def arrive():
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull"); h = await travel(pg, 33.4116, -117.6921); await shot(pg, "390-arrived"); check("arrival_shows_while_hidden", "You’re at" in h["toastText"] and h["backText"] == "Here" and await pg.evaluate("window.__buzz") == 1 and not h["nav"], [h["toastText"], h["backText"], await pg.evaluate("window.__buzz")]); check("the_note_leaves_the_button", not hit(h["toast"], h["back"]), [h["toast"], h["back"]]); await close(ctx, "arrive", errs)

        async def lasts():   # for this trip: closing the app keeps it hidden, and a new Go to shows the panel
            ctx, pg, errs = await page(); await steer(pg); await press(pg, "#navFull"); await pg.reload(); await ready(pg); await pg.wait_for_timeout(1500); s = await st(pg); check("before_a_position_it_says_so", not s["nav"] and s["back"] and s["alarm"] and s["backText"] == "No GPS", [s["nav"], s["back"], s["backText"]]); s = await travel(pg, 33.43, -117.696); check("still_hidden_after_reopening", not s["nav"] and s["back"] and s["line"] and s["backText"] == "1.1 nm" and s["views"], [s["nav"], s["back"], s["line"]])
            await quiet(pg); await tap(pg, 33.38, -117.72); await pg.click('#goIt'); s = await st(pg, 700); check("a_new_go_to_shows_the_panel", s["nav"] and not s["back"] and not s["saved"].get("hid"), [s["nav"], s["saved"]]); await press(pg, "#navFull"); await press(pg, "#navBack"); await press(pg, "#navEnd"); s = await tap(pg, 33.40, -117.71); await pg.click('#goIt'); s = await st(pg, 700); check("after_end_it_starts_showing", s["nav"] and not s["back"], s["nav"]); await close(ctx, "lasts", errs)
            ctx, pg, errs = await page(nav=T, go=False); await pg.wait_for_timeout(1200); s = await fix(pg, *A); check("a_trip_saved_by_an_older_version_shows", s["nav"] and not s["back"] and s["name"] == "Reef 1", [s["nav"], s["name"]]); await press(pg, "#navFull"); s = await press(pg, "#brandHome", 700); seen = await pg.evaluate("(() => { const e = document.querySelector('#navBack'), b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && e.contains(h); })()"); check("home_covers_the_button", not seen, seen)
            await pg.evaluate("location.hash = 'settings'"); await st(pg, 700); inert = await pg.evaluate("document.querySelector('#navBack').inert || !!document.querySelector('#navBack').closest('[inert]') || document.querySelector('#navBack').getAttribute('aria-hidden') === 'true'"); check("a_page_puts_it_out_of_reach", inert, inert); await close(ctx, "saved_trip", errs)

        async def numbers(k):   # each number in the small bar stays on one line, clear of the next, however far the spot is and however slow the boat
            ctx, pg, errs = await page(SIZES[k]); await steer(pg)
            for name, at, sp in (("minutes", A, 4.4), ("hours", (33.0, -118.6), 4.4), ("ten_hours", (32.6, -119.6), 5), ("days", (32.6, -119.6), 1.2), ("stopped", A, 0)):
                await pg.evaluate("window.__gpsErr(3)"); [await travel(pg, *at, sp, ms=60) for _ in range(12)]; w = await pg.evaluate(WRAPS); await shot(pg, f"{k}-numbers-{name}")
                check(f"{k}_{name}_on_one_line", all(x["lines"] == 1 and not x["out"] and x["small"] >= 24 for x in w) and all(a["right"] + 4 <= b["left"] for a, b in zip(w, w[1:])), w)
            await close(ctx, f"numbers_{k}", errs)

        async def keys():
            ctx, pg, errs = await page((1280, 800)); await steer(pg); await pg.focus("#navFull"); await pg.keyboard.press("Enter"); s = await st(pg); check("the_keyboard_moves_to_the_button", not s["nav"] and s["focus"] == "navBack", [s["nav"], s["focus"]]); await pg.keyboard.press("Enter"); s = await st(pg); check("and_back_to_the_tab", s["nav"] and s["focus"] == "navFull", [s["nav"], s["focus"]]); await close(ctx, "keys", errs)

        async def sizes(k):   # nothing overlaps, also with a warning in the label, a recording, the tools and a spot
            ctx, pg, errs = await page(SIZES[k], alerts=[GALE]); s = await steer(pg); await shot(pg, f"{k}-showing"); check(f"{k}_tab_fits", tall(s["full"]) and s["fullReach"] >= 90 and not clash(s, "full"), [s["full"], s["fullReach"], clash(s, "full")])
            await pg.evaluate("document.querySelector('#btnTrack').click()"); await quiet(pg); s = await st(pg, 900); await shot(pg, f"{k}-showing-recording"); check(f"{k}_tab_fits_with_a_recording", s["rec"] and s["fullReach"] >= 90 and not hit(s["full"], s["rec"]) and not hit(s["full"], s["stamp"]), [s["full"], s["rec"], s["fullReach"]])
            await press(pg, "#navDashBtn"); s = await st(pg); await shot(pg, f"{k}-dash"); check(f"{k}_tab_fits_the_big_dash", s["dash"] and s["fullReach"] >= 90 and s["full"][3] <= s["H"] and not hit(s["full"], s["rec"]), [s["full"], s["fullReach"], s["H"], s["rec"]])
            h = await press(pg, "#navFull", 600); await shot(pg, f"{k}-hidden"); check(f"{k}_button_fits", tall(h["back"]) and h["backReach"] >= 95 and not clash(h, "back"), [h["back"], h["backReach"], clash(h, "back")])
            await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); h = await st(pg, 600); check(f"{k}_button_fits_in_wind", not clash(h, "back"), clash(h, "back")); await pg.evaluate("document.querySelector('#modes [data-mode=gray]').click()")
            await pg.evaluate("document.querySelector('#btnRuler').click()"); await quiet(pg); h = await st(pg, 600); await shot(pg, f"{k}-hidden-route"); check(f"{k}_button_fits_with_a_route", h["route"] and not clash(h, "back"), clash(h, "back")); await pg.evaluate("document.querySelector('#rbClose').click()"); await st(pg)
            await press(pg, "#btnLayers", 500); h = await st(pg); await shot(pg, f"{k}-hidden-layers"); check(f"{k}_layers_and_button_apart", h["opt"] and h["back"] and h["backReach"] >= 95 and not clash(h, "back"), [h["opt"], h["back"], h["back"] and clash(h, "back")]); await tap(pg, 33.38, -117.72, 300)
            h = await tap(pg, 33.38, -117.72); await shot(pg, f"{k}-hidden-spot"); check(f"{k}_spot_and_button_apart", h["read"] and h["back"] and not clash(h, "back"), [h["read"], h["back"] and clash(h, "back")])
            check(f"{k}_recording_is_whole_beside_it", h["rec"] and await pg.evaluate("(() => { const b = document.querySelector('#recPill b').getBoundingClientRect(), p = document.querySelector('#recPill'), r = document.createRange(); r.setStart(p, 0); r.setEndBefore(p.querySelector('b')); return r.getBoundingClientRect().right <= b.left + 1; })()"), [h["rec"]])
            await pg.evaluate("sfcT.say('A note about the map that takes up two lines on a small phone, as some do.', 4000)"); h = await st(pg, 250); check(f"{k}_a_note_leaves_the_button", not hit(h["toast"], h["back"]), [h["toast"], h["back"]]);
            await travel(pg, 33.9, -119.9); h = await st(pg); check(f"{k}_a_long_way_fits", h["backText"].endswith("nm") and not clash(h, "back"), [h["backText"], clash(h, "back")]); await close(ctx, f"size_{k}", errs)

        TILES = """(() => { const box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); }, vis = e => e.getClientRects().length > 0, bar = document.querySelector('#navbar'), dash = document.querySelector('#navDash');
          const inside = (e, p) => { const a = e.getBoundingClientRect(), b = p.getBoundingClientRect(); return a.left >= b.left && a.right <= b.right && a.top >= b.top && a.bottom <= b.bottom; };
          const words = [...bar.querySelectorAll('*')].filter(e => vis(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())), size = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
          return { nav: box(bar), dashBox: box(dash), msg: vis(dash.querySelector('.nd-msg')) ? dash.querySelector('.nd-msg').textContent : '', more: getComputedStyle(bar, '::after').content.includes('▾'), name: Math.round(document.querySelector('#navName').getBoundingClientRect().width), scrolls: dash.scrollHeight > dash.clientHeight + 1, tiles: [...dash.querySelectorAll('.nd')].map(box), steer: box(dash.querySelector('.nd-steer')), arrow: vis(dash.querySelector('.nd-arrow')) ? box(dash.querySelector('.nd-arrow')) : null, big: Math.min(...[...dash.querySelectorAll('.nd b')].map(e => parseFloat(getComputedStyle(e).fontSize))),
            btns: [...bar.querySelectorAll('button')].filter(vis).map(box), out: words.filter(e => { const r = size(e); return r.bottom > innerHeight || r.right > innerWidth || r.left < 0; }).map(e => e.textContent), cut: words.filter(e => e.id !== 'navName' && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent),
            loose: [...dash.querySelectorAll('.nd-steer button, .nd-steer path')].filter(e => vis(e) && !inside(e, e.closest('.nd-steer'))).length, over: words.filter(e => { const p = e.closest('.nd, .nd-steer'); if (!p) return false; const a = size(e), b = p.getBoundingClientRect(); return a.top < b.top - 1 || a.bottom > b.bottom + 1 || a.left < b.left - 1 || a.right > b.right + 1; }).map(e => e.textContent) }; })()"""
        async def fits(n, name, pg, h, says=""):
            await pg.wait_for_timeout(400); await quiet(pg); await shot(pg, f"{n}-sideways-{name}"); t = await pg.evaluate(TILES); T9 = t["tiles"]
            check(f"{n}_{name}_all_on_the_screen", t["nav"][3] <= h and not t["scrolls"] and not t["out"] and all(b[3] <= h for b in T9 + t["btns"]), [t["nav"], t["out"], t["scrolls"]]); check(f"{n}_{name}_nothing_cut", not t["cut"] and not t["over"] and not t["loose"], [t["cut"], t["over"], t["loose"]])
            check(f"{n}_{name}_three_rows_in_the_usual_order", len({b[1] for b in T9}) == 3 and all(T9[i][1] == T9[i - i % 3][1] and (i % 3 == 0 or T9[i][0] >= T9[i - 1][2]) for i in range(9)) and not any(hit(a, b) for i, a in enumerate(T9) for b in T9[i + 1:] + [t["steer"]]) and (t["steer"][1] == T9[0][1] or bool(says)), [T9, t["steer"]])
            check(f"{n}_{name}_numbers_stay_big", t["big"] >= 22, t["big"])
            if says: check(f"{n}_{name}_warns", says in t["msg"], t["msg"])
        CUTOUT = "n => { const s = document.documentElement.style; s.setProperty('--safe-l', n + 'px'); s.setProperty('--safe-r', n + 'px'); s.setProperty('--safe-b', '9px'); dispatchEvent(new Event('resize')); }"
        async def cutout():   # an iPhone's camera cut-out takes room at both sides
            for w, h, n in ((932, 430, 59), (956, 440, 62), (926, 428, 47), (844, 390, 47), (852, 393, 59)):
                ctx, pg, errs = await page((w, h), state={"navDash": True}, alerts=[GALE]); await pg.evaluate(CUTOUT, n); await steer(pg); k = f"{w}x{h}_cutout"; await fits(k, "steady", pg, h - 9); [await travel(pg, 33.4445 + i * .002, -117.72, 9, 355, 60) for i in range(12)]; await fits(k, "going_away", pg, h - 9)
                t = await pg.evaluate(TILES); check(f"{k}_clear_of_the_cutout", all(b[0] >= n and b[2] <= w - n for b in t["tiles"] + t["btns"] + [t["steer"]]), t["tiles"]); check(f"{k}_the_name_shows", t["name"] >= 60, t["name"]); await pg.evaluate("window.__fix(33.43, -117.696, 5, 170, 4000)"); await fits(k, "rough_gps", pg, h - 9, "rough")
                await press(pg, "#navDashBtn"); await shot(pg, f"{k}-small"); s = await pg.evaluate(WRAPS); a = await st(pg); check(f"{k}_small_bar_fits", a["nums"] and all(x["lines"] == 1 and not x["out"] for x in s) and a["full"] and a["full"][2] <= w - n and (await pg.evaluate(TILES))["name"] >= 60, [s, a["full"]]); await close(ctx, k, errs)
        async def low():   # a low window that isn't sideways keeps the usual layout, and what doesn't fit sideways scrolls and says so
            for w, h in ((360, 400), (412, 440), (320, 460)):
                ctx, pg, errs = await page((w, h), state={"navDash": True}); await steer(pg); [await travel(pg, 33.4445 + i * .002, -117.72, 9, 355, 60) for i in range(12)]; await shot(pg, f"{w}x{h}-low"); t = await pg.evaluate(TILES); check(f"{w}x{h}_low_window_as_before", t["steer"][3] <= t["tiles"][0][1] and t["tiles"][0][2] - t["tiles"][0][0] >= (w - 24 - 12) // 3 - 1 and not [c for c in t["cut"] if any(x.isdigit() for x in c)], [t["steer"], t["tiles"], t["cut"]]); await close(ctx, f"{w}x{h}_low", errs)
            for name, w, h, big in (("larger_text", 568, 320, 1), ("short", 568, 232, 0)):
                ctx, pg, errs = await page((w, h), state={"navDash": True}, alerts=[GALE]); await steer(pg)
                if big: await pg.evaluate("document.documentElement.style.webkitTextSizeAdjust = '150%'")
                s = await st(pg, 500); await shot(pg, f"{name}-scroll"); t = await pg.evaluate(TILES)
                if big: check(f"{name}_all_nine_tiles_on_the_screen_and_nothing_cut", not t["scrolls"] and not t["more"] and not t["out"] and not t["cut"] and not t["over"] and not t["loose"] and t["nav"][3] <= h and all(b[1] >= 0 and b[3] <= h for b in t["tiles"] + t["btns"]) and t["big"] >= 22, [t[k] for k in ("scrolls", "more", "out", "cut", "over", "loose", "nav", "big")])   # (since Dec 24 it closes up instead of scrolling)
                else: check(f"{name}_scrolls_and_says_so", t["scrolls"] and t["more"] and t["nav"][3] <= h and all(b[1] >= 0 and b[3] <= h for b in t["btns"]), [t["scrolls"], t["more"], t["nav"], t["btns"]])
                await pg.evaluate("document.querySelector('#navDash').scrollTop = 9999"); await st(pg, 300); t = await pg.evaluate(TILES); await shot(pg, f"{name}-scrolled"); check(f"{name}_the_last_tile_can_be_reached", t["tiles"][8][3] <= min(h, t["dashBox"][3]) + 1 and not t["more"], [t["tiles"][8], t["dashBox"], t["more"]]); await close(ctx, name, errs)
        async def sideways(w, h):   # a phone held sideways shows the whole big panel, whatever it has to say
            n = f"{w}x{h}"; near = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'storms_test.json'))); near["built"] = (FIX - datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%MZ"); near["storms"][0]["track"].append({"lat": 29.0, "lon": -116.0, "t": "2026-12-14 12:00 PM Mon", "kt": 45, "cls": "Tropical Storm"})
            ctx, pg, errs = await page((w, h), state={"navDash": True}, alerts=[GALE]); await steer(pg); await fits(n, "steady", pg, h)
            [await travel(pg, 33.4445 + i * .002, -117.72, 9, 355, 60) for i in range(12)]; check(f"{n}_going_away_says_so", "going away" in await pg.evaluate("document.querySelector('#navDash').innerText"), await pg.evaluate("document.querySelector('#navDash').innerText")); await fits(n, "going_away", pg, h); await travel(pg, 33.4445, -117.72, 9, 100); await fits(n, "right", pg, h); await travel(pg, 34.9, -121.5, 1.2, 100); await fits(n, "far_and_slow", pg, h)
            await pg.evaluate("window.__fix(33.43, -117.696, 5, 170, 4000)"); await fits(n, "rough_gps", pg, h, "rough"); await fix(pg, 33.43, -117.696); await pg.clock.fast_forward(12 * 60000); await fits(n, "old_gps", pg, h, "old"); await pg.evaluate("window.__gpsErr(3)"); await fits(n, "no_gps", pg, h, "GPS"); await pg.evaluate("window.__gpsErr(1)"); await fits(n, "location_off", pg, h); await close(ctx, f"{n}_sideways", errs)
            ctx, pg, errs = await page((w, h), state={"navDash": True}, alerts=[GALE], storms=near); await steer(pg); s = await pg.evaluate("document.querySelectorAll('#stamp .sl > *').length"); check(f"{n}_label_has_three_lines", s == 3, s); await fits(n, "storm", pg, h); await travel(pg, 33.4445, -117.72, 9, 300); await pg.clock.fast_forward(12 * 60000); await fits(n, "storm_and_old_gps", pg, h, "old"); await close(ctx, f"{n}_storm", errs)

        async def look(k):
            ctx, pg, errs = await page(state=LOOKS[k]); s = await steer(pg); await shot(pg, f"look-{k}-showing"); check(f"{k}_tab_reads", (s["tabInk"] or 0) >= 4.5, s["tabInk"])
            for form in ("small", "big"):
                if form == "big": await press(pg, "#navDashBtn"); await shot(pg, f"look-{k}-dash")
                w = await pg.evaluate(PANEL); low = [x for x in w if x[1] < 4.5]; check(f"{k}_{form}_panel_words_4_5_to_1", len(w) >= (9 if form == "small" else 20) and not low, low or len(w))
            await press(pg, "#navDashBtn"); h = await press(pg, "#navFull"); await shot(pg, f"look-{k}-hidden"); check(f"{k}_button_reads", (h["ink"] or 0) >= 4.5, h["ink"]); a = h["bg"]; await pg.evaluate("window.__gpsErr(3)"); h = await st(pg); await shot(pg, f"look-{k}-no-gps"); check(f"{k}_alarm_reads_and_differs", (h["ink"] or 0) >= 4.5 and h["bg"] != a, [h["ink"], h["bg"]])
            red = await pg.evaluate("getComputedStyle(document.querySelector('#navBack')).filter"); check(f"{k}_button_red_only_in_night_vision", ("sdnv" in red) == (k == "nv"), red); await close(ctx, f"look_{k}", errs)

        jobs = [("basics", basics), ("dash", dash), ("works", works), ("gps", gps), ("trust", trust), ("quietly", quietly), ("pages", pages), ("arrive", arrive), ("lasts", lasts), ("keys", keys), ("cutout", cutout), ("low", low)] + [(f"size_{k}", lambda k=k: sizes(k)) for k in SIZES] + [(f"look_{k}", lambda k=k: look(k)) for k in LOOKS] + [(f"framing_{k}", lambda k=k: framing(k)) for k in ("320", "375", "390", "side", "side_small", "wide")] + [(f"numbers_{k}", lambda k=k: numbers(k)) for k in ("320", "360", "375", "390")] + [(f"sideways_{w}", lambda w=w, h=h: sideways(w, h)) for w, h in ((568, 320), (667, 375), (844, 390), (932, 430))] + [(f"aging_{k}_{'big' if g else 'small'}", lambda k=k, g=g: aging(k, g)) for k in ("320", "390", "side", "side_small") for g in (False, True)]
        sem = asyncio.Semaphore(3)
        async def run(name, f):
            if only and name not in only.split(','): return
            async with sem:
                try: await f()
                except Exception as e: check(f"{name}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print('\n'.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
