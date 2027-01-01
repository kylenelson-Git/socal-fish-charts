"""One satellite crossing as a choice in the temperature day list (spec: "Same-day temperature passes", approved by Kyle Dec 22, 2026).
data/daypass.json (pipeline/day_pass.py, tested in test_day_pass.py) becomes "1:40 PM" beside Best guess, under its day in the row of days (0.37.3): striped where the satellite saw cloud, never
filled in, no break lines, its own time wherever a temperature is read. Latest stays the map that opens first. The number in a name is the requirement's.
    python3 tools/run_gate.py --only test_day_pass_app.py"""
import asyncio, base64, datetime, json, os, sys
import numpy as np
from playwright.async_api import async_playwright

from map_waits import until_async
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('PASS_SHOTS', '/tmp/pass-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 23, 15, tzinfo=UTC)   # Fri Dec 11, 3:15 PM Pacific; the pinned chart's newest satellite day is Dec 9
M = datetime.timedelta(minutes=1); H = 60 * M
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
CLEAR, CLOUD, LAND = (33.0, -117.9), (32.6, -117.9), (33.2, -116.9)   # open water the made-up pass saw, open water under its cloud, and dry land
GRID = {"lat0": 30.29, "lon0": -120.61, "res": .02, "nx": 242, "ny": 212}
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SEA = np.load(os.path.join(ROOT, 'pipeline', 'b_sea.npy')).astype(bool)   # the chart's water (0.01 degree, from 30.3 N 120.6 W): a real pass is blank on land
water = lambda la, lo: bool(SEA[min(max(round((la - 30.3) / .01), 0), SEA.shape[0] - 1), min(max(round((lo + 120.6) / .01), 0), SEA.shape[1] - 1)])
def made(t="2026-12-11T21:40Z", add=0., cloud=lambda la, lo: la < 32.85, **over):   # south row first, as pipeline/day_pass.py writes it
    b = bytearray()
    for j in range(GRID["ny"]):
        for i in range(GRID["nx"]):
            la, lo = GRID["lat0"] + j * GRID["res"], GRID["lon0"] + i * GRID["res"]
            b.append(255 if cloud(la, lo) or not water(la, lo) else round((58 + (la - 32) * 3 + add - 45) / .16))
    return {"v": 1, "built": "2026-12-11T23:05Z", "pass": {"sat": "NOAA-20", "t": t, "day": t[:10], "seen": 47, "buoys": {"n": 9, "mid": .1}, "credit": "NOAA/STAR, NASA PO.DAAC", "grid": dict(GRID), "t16": "t16:" + base64.b64encode(bytes(b)).decode(), **over}}
gale = lambda: [{"id": "g", "properties": {"id": "g", "event": "Gale Warning", "severity": "Severe", "certainty": "Likely", "urgency": "Expected", "messageType": "Alert", "status": "Actual", "headline": "Gale Warning until Sat 4 AM", "description": "Winds 34 kt", "sent": (FIX - H).isoformat(), "effective": (FIX - H).isoformat(), "onset": (FIX - H).isoformat(), "expires": (FIX + 12 * H).isoformat(), "ends": (FIX + 15 * H).isoformat(), "geocode": {"UGC": ["PZZ740", "PZZ750", "PZZ745", "PZZ775"]}, "affectedZones": []}}]
BOAT, TO = (33.4445, -117.6990), (33.4115, -117.692)   # off Dana Point, about 2 nm apart
GPS = """(() => { let ok = null, last = null; const g = { watchPosition(a) { ok = a; if (last) setTimeout(() => ok && ok(last), 0); return 7; }, clearWatch() { ok = null; }, getCurrentPosition(a) { if (last) setTimeout(() => a(last), 0); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 5, heading = 170) => { last = { coords: { latitude: lat, longitude: lon, accuracy: 6, speed, heading }, timestamp: Date.now() }; if (ok) ok(last); }; })();"""
NONE = {"v": 1, "built": "2026-12-11T23:05Z", "pass": None}
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', q = s => [...document.querySelectorAll(s)].filter(vis), box = e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const txt = s => q(s).map(e => e.innerText.replace(/\\s+/g, ' ').trim()).join(' | '), one = s => q(s).map(box)[0], wordsWide = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width; };
  const cut = q('#waterBtns *, #wbShelf *, #legend .lt, #legend .lg, #credits *, #optPanel button, #hud *, #rdNums *, .dnote').filter(e => wordsWide(e) > e.getBoundingClientRect().width + 1 && getComputedStyle(e).display !== 'inline' && !e.closest('.scrolls, .dayRow, .dayChoices')).map(e => (e.id || e.className) + ':' + e.innerText);
  return { W: innerWidth, H: innerHeight, day: txt('#tempsDay'), dayBox: one('#tempsDay'), cur: txt('#curDay'), days: q('#wbShelf :is(.days, .dayRow) button, #wbShelf .dayChoices [data-pass]').map(e => ({ t: e.innerText.replace(/\\s+/g, ' ').trim(), k: e.dataset.pass ? 'pass' : e.dataset.day, on: e.classList.contains('on'), b: box(e) })), shelf: one('#wbShelf'), shelfText: txt('#wbShelf'), dif: txt('#difDays'), difBox: one('#difDays'),
    key: txt('#legend'), notes: txt('.dnote'), stamp: txt('#stamp'), stampBox: one('#stamp'), stampFits: (e => e.scrollHeight <= e.clientHeight + 1 && e.scrollWidth <= e.clientWidth + 1)(document.querySelector('#stamp')), tags: q('.buoytag').length, hud: txt('#hud'), hudBox: one('#hud'), note: (document.querySelector('#tbNote') || {}).textContent, slider: vis(document.querySelector('#tbDays')), src: q('#srcPick button').filter(e => e.classList.contains('on')).length,
    read: txt('#rdNums'), readAll: vis(document.querySelector('#readout')) ? document.querySelector('#readout').textContent.replace(/\\s+/g, ' ') : '', toast: txt('#toast'), credits: sfcT.layers.credits().join(' | '), breaks: sfcT.layers.breaks(), over: document.documentElement.scrollWidth > innerWidth, cut,
    boxes: Object.fromEntries(['#wbT', '#wbC', '#wbShelf', '#difDays', '#credits', '#scaleNm', '#hud', '#top', '#modes', '#legend', '#optPanel'].map(s => [s, one(s)]).filter(x => x[1])), tools: q('#tools button').map(e => [e.id, box(e)]) }; })()"""
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def clashes(s):
    parts = {**s["boxes"], **dict(s["tools"])}; n = list(parts)
    return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b])] + [k for k, b in parts.items() if b[0] < 0 or b[2] > s["W"] or b[1] < 0 or b[3] > s["H"]]
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .9) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#waterBtns *, #wbShelf *, #legend *, #hud *, #stamp, #rdNums *')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.closest(':disabled') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.innerText.slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5); })()"""
# the water layer's own colors in a 40-pixel square around a place: how many different ones, and how many pixels are gray (red, green and blue alike), colored or empty
WATER = """([la, lo]) => { const m = sfcT.map, p = m.latLngToContainerPoint([la, lo]), r = m.getContainer().getBoundingClientRect(), seen = new Set(); let gray = 0, color = 0, none = 0;
  for (const c of m.getPane('water').querySelectorAll('canvas')) { const b = c.getBoundingClientRect(), k = c.width / b.width, x0 = p.x + r.left - 20 - b.left, y0 = p.y + r.top - 20 - b.top, w = Math.min(b.width, x0 + 40) - Math.max(0, x0), h = Math.min(b.height, y0 + 40) - Math.max(0, y0); if (w < 1 || h < 1) continue;
    const d = c.getContext('2d').getImageData(Math.round(Math.max(0, x0) * k), Math.round(Math.max(0, y0) * k), Math.floor(w * k), Math.floor(h * k)).data; for (let i = 0; i < d.length; i += 4) { if (d[i + 3] < 200) { none++; continue; } seen.add(d[i] << 16 | d[i + 1] << 8 | d[i + 2]); if (Math.max(d[i], d[i + 1], d[i + 2]) - Math.min(d[i], d[i + 1], d[i + 2]) < 24) gray++; else color++; } }
  return { gray, color, none, n: seen.size }; }"""

async def until(pg, js, timeout=9000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, day=None, fix=FIX, app=None, alerts=(), sw=False, gps=False):
            """day: what data/daypass.json holds (None: no such file); app: function(app.json) -> app.json"""
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");")
            if gps: await ctx.add_init_script(GPS)
            pg = await ctx.new_page(); errs = []; pg.file = day; pg.app = app; pg.asked = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); pg.on("request", lambda r: pg.asked.append(r.url)); await pg.clock.install(time=fix)

            if not sw: await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def serve(route):
                if pg.file is None: await route.fulfill(status=404, body='')
                elif pg.file == 'down': await route.abort()
                else: await route.fulfill(status=200, content_type='application/json', body=pg.file if isinstance(pg.file, str) else json.dumps(pg.file))
            await ctx.route("**/data/daypass.json", serve); await pg.route("**/data/daypass.json", serve)
            async def chart(route):
                j = json.loads(await (await route.fetch()).text()); await route.fulfill(status=200, content_type='application/json', body=json.dumps(pg.app(j) if pg.app else j))
            await pg.route("**/data/app.json", chart)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"features": list(alerts)})))
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await until(pg, "sfcT.wind ? !!sfcT.wind() : true", 20000); await until(pg, "sfcT.layers ? sfcT.layers.ready() : true", 20000); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.evaluate("void sfcT.map.setView([32.8, -117.9], 9, { animate: false })"); await pg.wait_for_timeout(600); return ctx, pg, errs
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def forecast(pg):
            if await pg.get_attribute("#btnFc", "aria-expanded") == "false": await pg.click("#btnFc")
        async def press(pg, sel, ms=350): await forecast(pg); await pg.click(sel); return await st(pg, ms)
        async def shelf(pg, which='temps'):
            await forecast(pg)
            if not await pg.evaluate("s => { const e = document.querySelector('#wbShelf'); return !e.hidden && e.dataset.of === s; }", which): await pg.click('#tempsDay' if which == 'temps' else '#curDay')
            await until(pg, "!document.querySelector('#wbShelf').hidden && !/Loading/.test(document.querySelector('#wbShelf').innerText)"); return await st(pg, 100)
        async def day(pg, which, name, *, wait_main=False):   # 'Latest' selects Best guess. A pass stands beside Best guess, under its own day or, when that day has no map of its own, under Today
            await shelf(pg, which); one = f"#wbShelf .dayChoices [data-pass]:has-text('{name}')"
            latest_button = "#wbShelf :is(.dayRow, .passHeading) [data-day='']"
            if which == 'cur': await pg.click(f"#wbShelf .days button:has-text('{name}')")
            elif not name.endswith(('AM', 'PM')): await pg.click(latest_button if name == 'Latest' else f"#wbShelf .dayRow button:has-text('{name}')")
            else:
                if not await pg.locator(one).count(): await pg.click(latest_button); await pg.wait_for_timeout(300)
                if wait_main:
                    # The Baja response stays held until the main pass is on the map.
                    # Give the click and the reading the original five seconds together.
                    async def select_main():
                        await pg.click(one, no_wait_after=True)
                        await until_async(pg, """([lat, lon]) => {
                            const t = sfcT.layers.reading(lat, lon).t;
                            return sfcT.chart().day === -1 && t != null && t < 65;
                        }""", arg=CLEAR, timeout=5000)
                    await asyncio.wait_for(select_main(), 5)
                else:
                    await pg.click(one, timeout=5000)
            return await st(pg, 700)
        async def onpass(pg): return await day(pg, 'temps', '1:40 PM')
        async def refresh(pg, ms=1200): await pg.evaluate("sfcT.layers.refresh()"); return await st(pg, ms)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        KEPT = ["Fri Dec 4", "Sat Dec 5", "Sun Dec 6", "Mon Dec 7", "Tue Dec 8", "Wed Dec 9"]; read = "([a, o]) => sfcT.layers.reading(a, o)"; has = lambda s: any("1:40 PM" in x["t"] for x in s["days"])

        async def choice():
            ctx, pg, errs = await page(day=made()); await forecast(pg); s = await st(pg); live = await pg.evaluate(read, CLEAR); b0 = s["breaks"]; t0 = s["tags"]
            check("0_latest_still_opens_first", s["day"].startswith("Best guess Dec 9") and "1:40" not in s["stamp"] + s["key"], [s["day"], s["stamp"], s["key"]])
            check("0_latest_keeps_its_own_words_and_credit", "PO.DAAC" not in s["credits"] and "Cloud" not in s["key"], [s["credits"], s["key"]])
            s = await shelf(pg); check("1_one_more_choice_named_by_its_time", [x["t"] for x in s["days"]] == KEPT + ["Latest Dec 9", "1:40 PM 47% seen"] and [x["t"] for x in s["days"] if x["on"]] == ["Latest Dec 9"], s["days"])
            s = await onpass(pg); r = await pg.evaluate(read, CLEAR); want = 58 + (CLEAR[0] - 32) * 3
            check("1_the_map_shows_the_pass", abs(r["t"] - want) < .15 and r["t"] != live["t"] and r["day"] == "2026-12-11", [r, want])
            check("2_the_day_button_and_the_label_say_when", "Today" in s["day"] and "1:40 PM" in s["day"] and "Temps today 1:40 PM" in s["stamp"], [s["day"], s["stamp"]])
            check("2_the_key_says_when", "Today 1:40 PM" in s["key"], s["key"]); said = await pg.get_attribute("#legend", "aria-label"); check("2_the_folded_key_is_read_out_whole", all(x in said for x in ("Water temp, Today 1:40 PM", "°F", "Striped gray is cloud, not seen")), said)
            check("3_the_key_says_cloud_even_folded", "Cloud" in s["key"] and await pg.evaluate("document.querySelector('#legend').classList.contains('mini')"), s["key"])
            await pg.wait_for_timeout(700); w, c, l = [await pg.evaluate(WATER, x) for x in (CLEAR, CLOUD, LAND)]
            check("3_clear_water_is_colored", w["color"] > 500 and w["gray"] == 0, w); check("3_cloud_is_striped_gray_and_never_filled", c["gray"] > 500 and c["color"] == 0 and c["n"] == 2, c); check("3_no_stripes_on_land", l["gray"] == 0, l)
            check("5_no_break_lines_on_a_pass", s["breaks"].startswith("0") and not b0.startswith("0"), [b0, s["breaks"]])
            check("todays_buoy_tags_stay_as_pictured", s["tags"] == t0 and t0 > 0, [t0, s["tags"]])
            check("the_credits_name_the_source", "NOAA/STAR, NASA PO.DAAC" in s["credits"], s["credits"])
            s = await shelf(pg); check("1_the_choice_is_marked", [x["t"] for x in s["days"] if x["on"]] == ["Today Dec 11", "1:40 PM 47% seen"] and len(s["days"]) == 8, s["days"])
            await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); await pg.click("#btnLayers"); s = await st(pg, 400)
            check("5_the_explanation_says_it_all", all(x in s["note"] for x in ("NOAA-20", "Dec 11 · today · 1:40 PM · Day", "47%", "Striped gray is cloud", "Break lines are off", "Surface, afternoon", "warmer")) and not s["slider"] and s["src"] == 0, [s["note"], s["slider"], s["src"]])
            await pg.evaluate("document.querySelector('#optClose').click()"); await shelf(pg); await pg.click("#wbShelf .dayChoices button:has-text('Best guess')"); s = await st(pg, 700); r = await pg.evaluate(read, CLEAR); check("best_guess_goes_back", s["day"].startswith("Best guess Dec 9") and r["t"] == live["t"] and s["breaks"] == b0 and "PO.DAAC" not in s["credits"], [s["day"], r, live, s["breaks"], s["credits"]])
            await onpass(pg); await press(pg, "#btnTemps"); s = await press(pg, "#btnTemps", 600); check("off_and_on_starts_at_latest", s["day"].startswith("Best guess Dec 9"), s["day"])
            await onpass(pg); s = await day(pg, 'temps', 'Mon'); r = await pg.evaluate(read, CLOUD); w = await pg.evaluate(WATER, CLOUD); check("a_past_day_after_a_pass_is_whole", s["day"].startswith("Best guess Dec 7") and r["t"] is not None and w["gray"] == 0 and "Cloud" not in s["key"], [s["day"], r, w, s["key"]])
            # Monday now has a cached sampler (d.f). Only the separate pass has a crossing time.
            monday = r
            check("history_first_label", monday["day"] == "2026-12-07" and "Satellite map, Mon Dec 7" in s["stamp"],
                  [s["day"], s["stamp"], monday])
            p = await onpass(pg); crossing = await pg.evaluate(read, CLOUD)
            check("pass_between_history_visits", crossing["day"] == "2026-12-11" and crossing["t"] is None
                  and "Today 1:40 PM" in p["day"] and "Temps today 1:40 PM" in p["stamp"],
                  [p["day"], p["stamp"], crossing])
            back = await day(pg, 'temps', 'Mon'); again = await pg.evaluate(read, CLOUD)
            check("cached_history_keeps_its_own_label", again["day"] == "2026-12-07" and again["t"] is not None
                  and again["t"] == monday["t"] and back["day"].startswith("Best guess Dec 7")
                  and "Satellite map, Mon Dec 7" in back["stamp"] and "1:40" not in back["day"] + back["stamp"] + back["key"],
                  [back["day"], back["stamp"], back["key"], monday, again])
            await onpass(pg); s = await day(pg, 'temps', 'Wed'); check("the_newest_whole_day_is_one_tap_away", s["day"].startswith("Best guess Dec 9") and "Satellite map, Wed Dec 9" in s["stamp"] and "Cloud" not in s["key"], [s["day"], s["stamp"], s["key"]])
            await close(ctx, "choice", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); await pg.evaluate("sfcT.layers.S.ov = 'chl'; sfcT.layers.apply()"); s = await st(pg, 700); check("water_color_leaves_the_pass", "1:40" not in s["day"] + s["stamp"], [s["day"], s["stamp"]]); await close(ctx, "color", errs)
            ctx, pg, errs = await page(day=made(cloud=lambda la, lo: False)); s = await onpass(pg); check("3_a_pass_that_saw_it_all_has_no_stripes", (await pg.evaluate(WATER, CLOUD))["gray"] == 0, None); await close(ctx, "clear", errs)

        async def scale():
            ctx, pg, errs = await page(day=made(add=6)); await onpass(pg); ends = "(() => [...document.querySelectorAll('#legend .ends span')].map(e => +e.textContent))()"
            a = await pg.evaluate(ends); await pg.evaluate("void sfcT.map.setView([33.9, -119.6], 9, { animate: false })"); await pg.wait_for_timeout(900); c = await pg.evaluate(ends)
            check("4_the_scale_fits_what_is_on_screen", a != c and c[1] > a[1] and 66 < c[1] < 73, [a, c])
            await pg.evaluate("void sfcT.map.setView([31.4, -118.6], 10, { animate: false })"); await pg.wait_for_timeout(900); c = await pg.evaluate(ends); check("4_all_cloud_on_screen_keeps_a_scale", len(c) == 2 and c[0] < c[1], c); await close(ctx, "scale", errs)

        async def readings():
            ctx, pg, errs = await page(day=made(), state={"cross": True}); await onpass(pg); want = "61°F"  # The synthetic crossing at 33° is exactly 61. Whole degrees have no decimal.
            await pg.evaluate("x => void sfcT.map.setView(x, 10, { animate: false })", CLEAR); s = await st(pg, 700); check("6_the_crosshair_reads_the_pass_and_its_time", want in s["hud"] and "Today 1:40 PM" in s["hud"], [s["hud"], want])
            await pg.evaluate("x => void sfcT.map.setView(x, 10, { animate: false })", CLOUD); s = await st(pg, 700); check("6_the_crosshair_says_cloud", "Cloud, not seen" in s["hud"] and "Today 1:40 PM" in s["hud"] and "°F" not in s["hud"], s["hud"])
            await pg.evaluate("x => void sfcT.map.setView(x, 10, { animate: false })", LAND); s = await st(pg, 900); check("6_land_is_not_cloud", "Cloud" not in s["hud"], s["hud"])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", CLEAR); s = await st(pg, 700)
            check("6_a_tapped_spot_reads_the_pass_and_its_time", want in s["read"] and "Today 1:40 PM" in s["read"] and "est." not in s["read"], [s["read"], want])
            check("7_an_afternoon_pass_says_so", "Surface, afternoon" in s["read"] and "warmer than a boat’s gauge" in s["readAll"] and "satellite where clear" not in s["readAll"], [s["read"], s["readAll"][:700]])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", CLOUD); s = await st(pg, 700)
            check("6_a_tapped_spot_says_cloud", "Cloud, not seen" in s["read"] and "Today 1:40 PM" in s["read"] and s["readAll"].count("Cloud, not seen") >= 2 and "Surface, afternoon" not in s["read"], [s["read"], s["readAll"][:600]])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", LAND); s = await st(pg, 900); check("6_a_tap_on_land_is_not_cloud", "Cloud" not in s["readAll"], [s["read"], s["readAll"][:600]])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", (29.9, -117.4)); s = await st(pg, 700); check("6_south_of_the_chart_is_not_cloud", "Cloud" not in s["read"], s["read"])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", CLOUD); await pg.click("#readout .x"); await day(pg, 'temps', 'Latest'); await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", CLOUD); s = await st(pg, 600); check("6_latest_reads_as_before", "Cloud" not in s["readAll"] and "est." in s["read"], s["read"])
            await close(ctx, "readings", errs)
            ctx, pg, errs = await page(day=made("2026-12-11T10:20Z")); s = await day(pg, 'temps', '2:20 AM'); await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", CLEAR); s = await st(pg, 600)
            check("7_a_night_pass_does_not_say_afternoon", "Today 2:20 AM" in s["read"] and "afternoon" not in s["readAll"] and "afternoon" not in s["note"], [s["read"], s["note"]]); await close(ctx, "night_pass", errs)

        async def midnightpass():
            # Dec 11, 1:40 PM Pacific. Keep the picker and crosshair still across both boundaries.
            taken = datetime.datetime(2026, 12, 11, 21, 40, tzinfo=UTC)
            midnight = datetime.datetime(2026, 12, 12, 8, tzinfo=UTC)
            expires = taken + 24 * H
            step = datetime.timedelta(milliseconds=1)
            ctx, pg, errs = await page(day=made(taken.strftime("%Y-%m-%dT%H:%MZ")), state={"cross": True})
            try:
                await pg.evaluate("x => void sfcT.map.setView(x, 10, { animate: false })", CLOUD)
                await forecast(pg)
                await until(pg, "(t => t.includes('°F') && t.includes('32°36.000'))(document.querySelector('#hud').innerText)")   # (at that place, not the one before it)
                latest = await pg.evaluate(read, CLOUD)
                degree = await pg.locator("#hud .d > span").filter(has_text="°F").inner_text(timeout=3000)
                check("midnightpass_latest_control", latest["day"] == "2026-12-09" and latest["t"] is not None
                      and degree.endswith("°F"), [latest, degree])
                await onpass(pg)
                await shelf(pg)

                async def at(when):
                    await pg.clock.set_fixed_time(when)
                    clock = await pg.evaluate("() => { sfcT.layers.tick(); return Date.now(); }")
                    if clock != round(when.timestamp() * 1000):
                        raise RuntimeError(f"Clock mismatch at {when}: {clock}")
                    s = await st(pg)
                    return s, await pg.evaluate(read, CLOUD), [x["t"] for x in s["days"] if x["on"]]

                for name, when, word in (("before_midnight", midnight - step, "Today"),
                                         ("at_midnight", midnight, "Fri"),
                                         ("just_under_24h", expires - step, "Fri")):
                    s, r, selected = await at(when)
                    tag = word + " 1:40 PM"
                    # The selected pass keeps its date even after Today moves on.
                    chosen = (["Today Dec 11", "1:40 PM 47% seen"] if word == "Today"
                              else ["Dec 11", "Fri 1:40 PM 47% seen"])
                    labels = [s[k] for k in ("day", "stamp", "key", "hud", "shelfText")]
                    check("midnightpass_" + name, r["day"] == "2026-12-11" and r["t"] is None
                          and selected == chosen and s["day"].startswith(tag) and tag in s["key"]
                          and "Temps " + tag.replace("Today", "today") in s["stamp"]
                          and "Cloud, not seen " + tag in s["hud"] and "°F" not in s["hud"]
                          and (word == "Today" or "today 1:40" not in " ".join(labels).lower()),
                          [labels, selected, r])

                s, r, selected = await at(expires)
                labels = [s[k] for k in ("day", "stamp", "key", "hud", "shelfText")]
                stale = " ".join(labels).lower()
                check("midnightpass_exact_24h_latest", selected == ["Latest Dec 9"] and s["day"].startswith("Best guess Dec 9")
                      and all(x["k"] != "pass" for x in s["days"]) and "Temps Dec 9" in s["stamp"]
                      and r["day"] == latest["day"] and r["t"] == latest["t"] and degree in s["hud"]
                      and "Water temp" in s["key"] and "24 hours" in s["toast"]
                      and "1:40" not in s["day"] + s["hud"] + s["key"] + s["shelfText"]
                      and not any(w in stale for w in ("today 1:40", "fri 1:40", "cloud", "stripes")),
                      [labels, selected, r, s["toast"], latest, degree])
            finally:
                await close(ctx, "midnightpass", errs)

        async def leaves():
            ctx, pg, errs = await page(day=made(), fix=FIX.replace(day=12, hour=19), app=lambda j: {**j, "built": "2026-12-12T18:35Z"}); s = await shelf(pg)
            check("2_yesterdays_pass_is_named_by_its_day", [x["t"] for x in s["days"]][-1] == "Fri 1:40 PM 47% seen", s["days"]); s = await onpass(pg)
            check("2_and_so_is_the_label", "Temps Fri 1:40 PM" in s["stamp"] and "Fri" in s["day"] and s["tags"] == 0, [s["stamp"], s["day"], s["tags"]])
            await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 21, 39, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg); check("8_still_there_just_under_a_day", "1:40 PM" in s["day"], s["day"])
            await shelf(pg); await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 21, 41, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg, 500)
            check("8_gone_at_24_hours_and_latest_is_back", s["day"].startswith("Best guess Dec 9") and not has(s) and len(s["days"]) >= 3 and "1:40" not in s["stamp"] and "24 hours" in s["toast"], [s["day"], s["days"], s["stamp"], s["toast"]]); await close(ctx, "old", errs)
            full = lambda j: {**j, "built": "2026-12-11T23:30Z", "sdays": j["sdays"][1:] + ["2026-12-11"]}
            ctx, pg, errs = await page(day=made(), app=full); s = await shelf(pg); check("8_gone_when_that_days_full_map_is_here", not has(s), s["days"]); await close(ctx, "full", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); pg.app = full
            # The notice may finish while refresh is still waiting for other files.
            notices = await pg.evaluate("""async () => {
                const el = document.querySelector('#toast'), seen = [];
                const watch = new MutationObserver(() => {
                    if (el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden') seen.push(el.innerText);
                });
                watch.observe(el, {childList: true, subtree: true, characterData: true, attributes: true});
                try { await sfcT.layers.refresh(); } finally { watch.disconnect(); }
                return seen;
            }""")
            s = await st(pg, 1200); s2 = await shelf(pg)
            check("8_gone_when_the_full_map_arrives_while_open", s["day"].startswith("Best guess Dec 9") and not has(s2) and any("newest look" in text for text in notices), [s["day"], s2["days"], notices]); await close(ctx, "arrives", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); pg.app = lambda j: {**j, "built": "2026-12-11T23:30Z"}; s = await refresh(pg); r = await pg.evaluate(read, CLEAR); check("2_a_new_build_with_the_same_days_keeps_the_pass_on", "1:40 PM" in s["day"] and "1:40 PM" in s["stamp"] and abs(r["t"] - 61) < .15 and s["breaks"].startswith("0"), [s["day"], s["stamp"], r, s["breaks"]])
            s = await day(pg, 'temps', 'Latest'); r = await pg.evaluate(read, CLEAR); check("and_latest_is_the_new_builds_own", s["day"].startswith("Best guess Dec 9") and abs(r["t"] - 61) > 1 and not s["breaks"].startswith("0"), [s["day"], r]); await close(ctx, "rebuilt", errs)
            ctx, pg, errs = await page(day=made(cloud=lambda la, lo: la < 33.4)); await onpass(pg); a = (await pg.evaluate(read, CLEAR))["t"]; pg.file = made(); s = await refresh(pg); r = await pg.evaluate(read, CLEAR); w = await pg.evaluate(WATER, CLEAR); check("the_same_pass_sent_again_with_more_water_is_drawn", a is None and r["t"] is not None and w["gray"] == 0, [a, r, w]); await close(ctx, "resent", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); pg.app = full; await pg.evaluate("document.querySelector('[data-refresh]').click()"); await until(pg, "/update/.test(document.querySelector('#toast').innerText)", 20000); s = await st(pg); check("8_a_refresh_by_hand_still_says_why_the_pass_went", "newest look" in s["toast"] and "update" in s["toast"], s["toast"]); await close(ctx, "byhand", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); pg.file = NONE; await pg.route("**/data/app.json", lambda r: r.abort()); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await until(pg, "/reach the server/.test(document.querySelector('#toast').innerText)", 20000); s = await st(pg); check("8_and_when_the_chart_could_not_be_reached", "no longer offered" in s["toast"], s["toast"]); await close(ctx, "half", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); pg.file = NONE; s = await refresh(pg); s2 = await shelf(pg); check("8_gone_when_the_build_takes_it_out", s["day"].startswith("Best guess Dec 9") and not has(s2) and s["toast"], [s["day"], s2["days"], s["toast"]]); await close(ctx, "taken", errs)
            ctx, pg, errs = await page(day=NONE); s = await shelf(pg); check("no_pass_yet", not has(s)); pg.file = made(); await refresh(pg); s = await st(pg); check("1_a_new_pass_joins_an_open_list", has(s) and s["day"].startswith("Best guess Dec 9"), [s["days"], s["day"]]); await close(ctx, "joins", errs)
            ctx, pg, errs = await page(day=made("2026-12-11T20:00Z")); await day(pg, 'temps', '12:00 PM'); pg.file = made(add=3); s = await refresh(pg); r = await pg.evaluate(read, CLEAR)
            check("1_a_newer_pass_replaces_the_one_on_the_map_with_its_own_time", "1:40 PM" in s["day"] and "1:40 PM" in s["stamp"] and "1:40 PM" in s["key"] and abs(r["t"] - 64) < .15, [s["day"], s["stamp"], s["key"], r]); await close(ctx, "newer", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 8, 1, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg, 500)
            check("2_after_midnight_today_becomes_its_day", "Fri" in s["day"] and "Fri 1:40 PM" in s["stamp"] and "Fri 1:40 PM" in s["key"] and s["tags"] == 0, [s["day"], s["stamp"], s["key"], s["tags"]]); await close(ctx, "midnight", errs)

        async def offline():
            ctx, pg, errs = await page(day=made()); await onpass(pg); pg.file = 'down'; s = await refresh(pg); check("9_offline_keeps_the_last_pass_and_its_time", "1:40 PM" in s["day"] and "1:40 PM" in s["stamp"], [s["day"], s["stamp"]]); await close(ctx, "down", errs)
            # closed, no signal, opened again: the app's own offline copy (web/sw.js) still has the pass and its time
            ctx, pg, errs = await page(day=made(), sw=True); await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready).then(() => 0)"); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            on = await pg.evaluate("!!navigator.serviceWorker.controller"); pg.file = 'down'; await ctx.unroute_all(); await ctx.route("**/*", lambda r: r.abort("internetdisconnected")); await pg.unroute_all(); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400); s = await onpass(pg); check("9_reopened_with_no_signal_the_saved_pass_is_there_with_its_time", on and "1:40 PM" in s["day"] and "1:40 PM" in s["stamp"], [on, s["day"], s["stamp"]]); await close(ctx, "reopen", errs)

        async def bad():
            g = made(); short = made(); short["pass"]["t16"] = short["pass"]["t16"][:-8]; far = made(); far["pass"]["grid"]["lat0"] = 20.29; coarse = made(); coarse["pass"]["grid"]["res"] = 0
            cases = {"no_file": None, "none": NONE, "not_json": "<html>", "short": short, "elsewhere": far, "no_step": coarse, "other_version": {**g, "v": 2}, "no_time": made("yesterday"), "tomorrow": made("2026-12-12T21:40Z"), "too_old": made("2026-12-10T21:40Z"), "another_satellite": made(sat="Metop-B"), "numbers_not_text": made(t16=[1, 2]), "not_base64": made(t16="t16:%%%"), "other_code": made(t16=g["pass"]["t16"].replace("t16:", "u8:")), "list": [], "null": "null"}
            for name, f in cases.items():
                ctx, pg, errs = await page(day=f); s = await shelf(pg); check(f"8_{name}_leaves_the_choice_out", [x["t"] for x in s["days"]] == KEPT + ["Latest Dec 9"] and s["day"].startswith("Best guess Dec 9"), s["days"]); await close(ctx, f"bad_{name}", errs)

        async def together():
            ctx, pg, errs = await page(day=made(), state={"cur": "now"}); s = await onpass(pg); check("todays_pass_goes_with_the_currents_now", s["cur"].startswith("Now") and not s["dif"], [s["cur"], s["dif"]])
            s = await day(pg, 'cur', 'Now'); check("now_keeps_todays_pass", "1:40 PM" in s["day"], s["day"])
            s = await day(pg, 'cur', 'Thu'); check("a_current_day_temperature_lacks_leaves_the_pass_and_says_different", "1:40 PM" in s["day"] and "Different days" in s["dif"], [s["day"], s["cur"], s["dif"]])
            s = await day(pg, 'cur', 'Wed'); check("a_current_day_with_its_own_map_takes_its_place", s["day"].startswith("Best guess Dec 9") and not s["dif"], [s["day"], s["cur"]]); await close(ctx, "together", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); s = await press(pg, "#btnCur", 1200); check("turning_currents_on_keeps_the_pass", "1:40 PM" in s["day"] and s["cur"].startswith("Now"), [s["day"], s["cur"]]); await close(ctx, "join", errs)
            ctx, pg, errs = await page(day=made("2026-12-10T23:40Z"), state={"cur": "now"}); s = await day(pg, 'temps', '3:40 PM'); check("yesterdays_pass_moves_the_currents_to_its_hour", s["cur"].startswith("Thu 4 PM") and not s["dif"], [s["cur"], s["dif"]])
            s = await day(pg, 'cur', 'Thu'); check("the_same_day_keeps_the_pass", "3:40 PM" in s["day"], s["day"]); c = s["cur"]
            pg.app = lambda j: {**j, "built": "2026-12-11T23:30Z"}; s = await refresh(pg, 1800); check("a_new_build_keeps_yesterdays_pass_and_its_currents_together", "3:40 PM" in s["day"] and s["cur"] == c and not s["dif"], [s["day"], s["cur"], c, s["dif"]]); await close(ctx, "yesterday", errs)
            ctx, pg, errs = await page(day=made(), alerts=gale()); await until(pg, "/Gale/.test(document.querySelector('#stamp').textContent)"); s = await onpass(pg); said = await pg.get_attribute("#stamp", "aria-label"); check("a_warning_still_leads_and_the_time_stays_on_the_map", s["stamp"].startswith("Gale") and "Temps today 1:40 PM" in s["stamp"] and "one satellite pass, today 1:40 PM" in said and "1:40 PM" in s["day"] and "1:40 PM" in s["key"], [s["stamp"], said, s["day"], s["key"]]); await close(ctx, "gale", errs)
            ctx, pg, errs = await page(day=made(), app=lambda j: {**j, "stats": {**j["stats"], "fromSharp": "2026-12-07"}, "sdays": j["sdays"][:-2]}); s = await onpass(pg); check("an_old_full_map_does_not_hide_the_pass_explanation", "NOAA-20" in s["note"] and "1:40 PM" in s["stamp"], [s["note"], s["stamp"]]); await close(ctx, "late", errs)
            ctx, pg, errs = await page(day=made()); await onpass(pg); live = await pg.evaluate("([a, o]) => sfcT.layers.today(a, o)", CLEAR); log = await pg.evaluate("([a, o]) => sfcT.lr.capture({ lat: a, lng: o }, Date.now())", CLEAR); shown = (await pg.evaluate(read, CLEAR))["t"]
            check("a_catch_logged_on_a_pass_saves_todays_map_and_its_day", log and abs(log["sst"]["f"] - live) < .06 and abs(log["sst"]["f"] - shown) > 1 and log["sst"]["day"] == "2026-12-09", [log and log.get("sst"), live, shown]); await close(ctx, "log", errs)

        async def latetime():
            # At FIX (Fri 15:15 PST), Thu 23:40 PST is eligible. Its UTC date is already Friday.
            payload = made("2026-12-11T07:40Z", day="2026-12-10")
            # Wed 22, Thu 01/04/07/10/13/16/19/22, Fri 01 PST. Only Thursday is eligible.
            first = datetime.datetime(2026, 12, 10, 6, tzinfo=UTC)
            hours = [int((first + i * 3 * H).timestamp() // 3600) for i in range(10)]
            expected = int(datetime.datetime(2026, 12, 11, 6, tzinfo=UTC).timestamp() * 1000)
            def field(value):
                return "i8:" + base64.b64encode(bytes([value]) * 9).decode()
            radar = {"v": 1, "step": 3, "grids": [{
                "name": "2 km", "lat0": CLEAR[0] - .02, "lon0": CLEAR[1] - .02,
                "dlat": .02, "dlon": .02, "nx": 3, "ny": 3, "h": hours,
                "u": [field(10 + i) for i in range(len(hours))], "v": [field(2)] * len(hours),
            }]}
            ctx, pg, errs = await page(day=payload, state={"cur": "now", "curDepth": 0})
            try:
                await pg.route("**/data/pastcur.json", lambda route: route.fulfill(json=radar))
                start = await shelf(pg)
                check("latetime_currents_visible_before_pick", start["cur"].startswith("Now") and
                      any(d["k"] == "pass" and "11:40 PM" in d["t"] for d in start["days"]), start)
                async with pg.expect_response("**/data/pastcur.json") as reply:
                    await day(pg, "temps", "11:40 PM")
                check("latetime_synthetic_hours_delivered", await (await reply.value).json() == radar)
                # Wait for either hour, including a wrong first-hour selection, before comparing.
                await until(pg, f"sfcT.layers.reading({CLEAR[0]}, {CLEAR[1]}).cur?.kind === 'past'")
                s = await st(pg)
                r = await pg.evaluate(read, CLEAR)
                check("latetime_previous_pacific_day", r["day"] == "2026-12-10" and r["t"] is not None
                      and "Thu" in s["day"] and "11:40 PM" in s["day"], [s["day"], r])
                check("latetime_nearest_hour_not_first", s["cur"].startswith("Thu 10 PM") and not s["dif"]
                      and r["cur"] and r["cur"]["kind"] == "past" and r["cur"]["t"] == expected,
                      [s["cur"], s["dif"], r, expected])
                opened = await shelf(pg, "cur")
                selected = [d["k"] for d in opened["days"] if d["on"]]
                check("latetime_last_measured_hour_selected", selected == ["2026-12-10"]
                      and "10 PM" in opened["shelfText"] and await pg.is_enabled('#wbShelf [data-hr="-1"]')
                      and await pg.is_disabled('#wbShelf [data-hr="1"]'), [selected, opened["shelfText"]])
            finally:
                await close(ctx, "latetime", errs)


        async def sizes(k):
            vp = SIZES[k]; ctx, pg, errs = await page(vp, day=made("2026-12-11T20:40Z"), state={"cur": "now", "cross": True}); s = await shelf(pg); await pg.screenshot(path=f"{OUT}/{k}-shelf.png")
            check(f"9_{k}_the_list_fits", len(s["days"]) == 8 and all(x["b"][2] - x["b"][0] >= 48 and x["b"][3] - x["b"][1] >= 48 for x in s["days"]) and not clashes(s) and not s["cut"], [s["days"], clashes(s), s["cut"]])
            s = await day(pg, 'temps', '12:40 PM'); await pg.screenshot(path=f"{OUT}/{k}-pass.png"); check(f"9_{k}_the_map_fits", "12:40 PM" in s["day"] and "12:40 PM" in s["stamp"] and ("buoys" in s["stamp"] or vp[0] < 500) and "Cloud" in s["key"] and s["stampFits"] and not clashes(s) and not s["cut"] and not s["over"], [s["day"], s["key"], s["stampFits"], s["stamp"], clashes(s), s["cut"]])
            # folded, the Forecast button carries the pass's time, and Now beside it (the way back to the full-day map) is never under the buttons on the right
            await pg.evaluate("document.querySelector('#btnFc').click()"); await pg.wait_for_timeout(400); await pg.screenshot(path=f"{OUT}/{k}-folded.png")
            f = await pg.evaluate("""() => { const seen = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', b = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, fc = document.querySelector('#btnFc'), now = document.querySelector('#fcNow');
              return { says: fc.innerText.replace(/\\s+/g, ' ').trim(), whole: fc.scrollWidth <= fc.clientWidth, seen: seen(fc) && seen(now), row: [['btnTemps', b(document.querySelector('#btnTemps'))], ['btnFc', b(fc)], ['fcNow', b(now)]], tools: [...document.querySelectorAll('#tools button')].filter(seen).map(e => [e.id, b(e)]) }; }""")
            over = [(a, c) for i, (a, x) in enumerate(f["row"]) for c, y in f["row"][i + 1:] + f["tools"] if x[0] < y[2] and y[0] < x[2] and x[1] < y[3] and y[1] < x[3]]
            check(f"9_{k}_folded_the_time_and_now_fit", f["seen"] and f["whole"] and "Today" in f["says"] and "12:40 PM" in f["says"] and not over and all(b[0] >= 0 and b[2] <= vp[0] for _, b in f["row"]), [f, over]); await forecast(pg)
            await pg.evaluate("x => void sfcT.map.setView(x, 10, { animate: false })", CLOUD); s = await st(pg, 600); check(f"9_{k}_the_crosshair_fits", "Cloud, not seen" in s["hud"] and not clashes(s) and not s["cut"], [s["hud"], clashes(s), s["cut"]])
            await pg.click("#btnLayers"); s = await st(pg, 400); await pg.screenshot(path=f"{OUT}/{k}-options.png"); check(f"9_{k}_the_panel_fits", not clashes(s) and not s["cut"], [clashes(s), s["cut"]]); await pg.evaluate("document.querySelector('#optClose').click()")
            for n, at in (("clear", CLEAR), ("cloud", CLOUD)):
                await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", at); s = await st(pg, 700); await pg.screenshot(path=f"{OUT}/{k}-{n}.png"); check(f"9_{k}_a_tapped_{n}_spot_fits", s["read"] and not s["cut"] and not s["over"], [s["read"], s["cut"]])
            await close(ctx, k, errs)

        async def looks(k):
            ctx, pg, errs = await page(day=made(), state={**LOOKS[k], "cross": True}); await onpass(pg); await shelf(pg); await pg.screenshot(path=f"{OUT}/look-{k}.png"); low = await pg.evaluate(CONTRAST); check(f"{k}_words_readable", not low, low)
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", CLOUD); await pg.wait_for_timeout(500); low = await pg.evaluate(CONTRAST); check(f"{k}_spot_words_readable", not low, low); await close(ctx, f"look_{k}", errs)

        async def goto(k, warned=()):   # Go To's panel always steers on the newest whole map (0.37.3); a pass is there in its Full map, where the key names the stripes
            ctx, pg, errs = await page(SIZES[k], day=made("2026-12-11T20:40Z", cloud=lambda la, lo: la < 33.43), alerts=warned, state={"navDash": False}, gps=True); n = f"goto_{k}{'_gale' if warned else ''}"
            if warned: await until(pg, "/Gale/.test(document.querySelector('#stamp').textContent)")
            await day(pg, 'temps', '12:40 PM'); s = await st(pg); check(f"{n}_stripes_are_named_in_the_key_before_it", "Cloud, not seen" in s["key"] and "tripes" not in s["stamp"], [s["key"], s["stamp"]])
            await pg.evaluate("document.querySelector('#wbShelf').hidden || document.querySelector('#tempsDay').click()"); await pg.evaluate("a => window.__fix(...a)", BOAT); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", TO); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", BOAT); s = await st(pg, 500); await pg.screenshot(path=f"{OUT}/{n}.png")
            check(f"3_{n}_the_newest_whole_map_is_back_and_the_label_says_its_day", not s["key"] and "tripes" not in s["stamp"] and "12:40" not in s["stamp"] and "Temps Dec 9" in s["stamp"] and s["stampFits"] and s["stampBox"][2] <= s["W"] and s["stamp"].startswith("Gale") == bool(warned), [s["key"], s["stamp"], s["stampFits"], s["stampBox"]])
            lines = await pg.evaluate("[...document.querySelectorAll('#stamp .sl > *')].map(e => [e.innerText, e.classList.contains('wrap')])"); check(f"{n}_and_each_line_fits_whole", not any(w for _, w in lines), lines)
            await pg.click('#navDashBtn'); await pg.wait_for_timeout(400); more = await pg.evaluate("document.querySelector('#navDash .nd-more').textContent"); check(f"6_{n}_the_dash_reads_that_map", "Water " in more and "°F" in more and "Latest map" not in more, more); await pg.click('#navDashBtn')
            await pg.click('#navFull'); await pg.wait_for_timeout(500); await day(pg, 'temps', '12:40 PM'); s = await st(pg); check(f"{n}_full_map_has_the_pass_and_the_key_again", "Cloud, not seen" in s["key"] and "12:40 PM" in s["stamp"] and "tripes" not in s["stamp"], [s["key"], s["stamp"]])
            await pg.click('#navBack'); s = await st(pg, 600); check(f"{n}_and_the_panel_brings_the_whole_map_back", "12:40" not in s["stamp"] and "Temps Dec 9" in s["stamp"], s["stamp"]); await close(ctx, n, errs)

        async def goto_old():   # yesterday's pass always keeps its day, however little room the label has
            ctx, pg, errs = await page(SIZES["320"], day=made("2026-12-11T20:40Z", cloud=lambda la, lo: la < 33.43), fix=FIX.replace(day=12, hour=19), app=lambda j: {**j, "built": "2026-12-12T18:35Z"}, state={"navDash": False}, gps=True)
            await day(pg, 'temps', '12:40 PM'); await pg.evaluate("document.querySelector('#wbShelf').hidden || document.querySelector('#tempsDay').click()"); await pg.evaluate("a => window.__fix(...a)", BOAT); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", TO); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(600); await pg.click('#navFull'); await pg.wait_for_timeout(500); s = await day(pg, 'temps', '12:40 PM')
            check("2_goto_yesterdays_pass_says_its_day", "Fri 12:40 PM" in s["stamp"], s["stamp"]); await pg.evaluate("document.querySelector('#stamp').style.maxWidth = '150px'"); s = await st(pg, 500); check("2_goto_and_still_with_no_room", "Fri 12:40 PM" in s["stamp"] and s["stampFits"], [s["stamp"], s["stampFits"]]); await close(ctx, "goto_old", errs)

        async def keys():
            ctx, pg, errs = await page((1280, 800), day=made()); await forecast(pg); await pg.focus("#tempsDay"); await pg.keyboard.press("Enter"); await shelf(pg); await pg.focus("#wbShelf [data-pass]"); await pg.keyboard.press("Enter"); s = await st(pg, 700)
            check("keyboard_picks_the_pass", "1:40 PM" in s["day"], s["day"]); lab = await pg.get_attribute("#tempsDay", "aria-label"); check("the_button_is_named_for_a_screen_reader", "Today" in lab and "1:40 PM" in lab, lab); lab = await pg.get_attribute("#stamp", "aria-label"); check("so_is_the_label", "1:40 PM" in lab, lab); await close(ctx, "keys", errs)

        async def passstall():
            # Hold just the optional crossing. Refresh must finish without losing the selected pass.
            ctx, pg, errs = await page(day=made())
            await onpass(pg)
            await pg.evaluate('''() => {
              const real = window.fetch;
              window.fetch = (url, opts) => {
                if (!String(url).endsWith('data/daypass.json')) return real(url, opts);
                window.fetch = real;
                window.passPending = true;
                return new Promise((_, reject) => opts?.signal?.addEventListener('abort', () => {
                  window.passAborted = true;
                  reject(new DOMException('Stopped', 'AbortError'));
                }));
              };
              window.sfcT.layers.refresh().then(() => { window.refreshDone = true; });
            }''')
            for _ in range(80):
                if await pg.evaluate('!!window.passPending'): break
                await pg.wait_for_timeout(100)
            else: raise AssertionError('pass not requested')
            await pg.clock.fast_forward(16000)
            await pg.wait_for_timeout(1200)
            done = await pg.evaluate('[!!window.passAborted, !!window.refreshDone]')
            check("pass_timeout_releases_refresh", done == [True, True], done)
            s = await st(pg)
            check("pass_timeout_keeps_selection", "1:40 PM" in s["stamp"], s["stamp"])
            if done[1]:
                pg.file = {"pass": None}
                s = await refresh(pg)
                check("pass_timeout_next_refresh_can_remove_it", "1:40 PM" not in s["stamp"] and not has(s), s["stamp"])
            await close(ctx, "pass_timeout", errs)

        async def passrefresh():
            # A second copy of exactly the same pass must still paint cloud on new tiles.
            same = made()
            ctx, pg, errs = await page(day=same)
            await onpass(pg)
            await pg.wait_for_timeout(700)
            before = await pg.evaluate(WATER, CLOUD)
            check("3_cloud_before_identical_refresh", before["gray"] > 500 and before["color"] == 0 and before["n"] == 2, before)
            async with pg.expect_response("**/data/daypass.json", timeout=20000) as reply:
                await refresh(pg)
            response = await reply.value
            check("identical_pass_was_served_again", response.status == 200 and await response.json() == same, response.status)
            # Start away from CLOUD at a new zoom so an old canvas cannot satisfy the check.
            await pg.evaluate("void sfcT.map.setView([33.9, -119.6], 10, {animate:false})")
            await pg.wait_for_timeout(600)
            await pg.evaluate("x => void sfcT.map.panTo(x, {animate:false})", CLOUD)
            s = await st(pg, 900)
            c = await pg.evaluate(WATER, CLOUD)
            r = await pg.evaluate(read, CLOUD)
            check("3_identical_refresh_keeps_cloud_stripes_after_pan",
                  "1:40 PM" in s["stamp"] and "Cloud" in s["key"] and r["day"] == "2026-12-11" and r["t"] is None
                  and c["gray"] > 500 and c["color"] == 0 and c["n"] == 2, [s["stamp"], s["key"], r, c])
            await close(ctx, "same_pan", errs)

            # Keep the list open throughout. Reopening it would rebuild the buttons.
            ctx, pg, errs = await page(day=made("2026-12-11T20:00Z"))
            await day(pg, "temps", "12:00 PM")
            old = await shelf(pg)
            check("open_shelf_starts_with_noon_selected",
                  old["shelf"] and [x["t"] for x in old["days"] if x["on"]] == ["Today Dec 11", "12:00 PM 47% seen"], old["days"])
            pg.file = made(add=3)
            s = await refresh(pg, 0)
            r = await pg.evaluate(read, CLEAR)
            check("1_replacement_reaches_map_with_shelf_open",
                  "1:40 PM" in s["day"] and "1:40 PM" in s["stamp"] and r["t"] is not None and abs(r["t"] - 64) < .15,
                  [s["day"], s["stamp"], r])
            check("1_open_shelf_tracks_the_replacement_without_reopening",
                  s["shelf"] and [x["t"] for x in s["days"] if x["on"]] == ["Today Dec 11", "1:40 PM 47% seen"]
                  and "12:00 PM" not in s["shelfText"], [s["day"], s["shelfText"], s["days"]])
            await close(ctx, "replaced_open", errs)

        async def passedge():
            # One missing sample near CLEAR. At 13/32 of a cell east the old .35 rule
            # returned the eastern neighbor's entire reading inside the missing cell.
            row, col, step = 135, 135, GRID["res"]
            lat, lon = GRID["lat0"] + row * step, GRID["lon0"] + col * step
            edge, east = (lat, lon + .40625 * step), (lat, lon + step)
            packet = made(cloud=lambda a, o: a == lat and o == lon)
            raw = base64.b64decode(packet["pass"]["t16"].split(":")[1])
            i = row * GRID["nx"] + col
            if not water(lat, lon) or raw[i:i + 2] != bytes([255, 100]):   # 32.99 N, missing then 61.0 F
                check("3_pass_edge_fixture", False, [edge, east, list(raw[i:i + 2])])
                return
            ctx, pg, errs = await page(day=packet)
            try:
                latest = await pg.evaluate(read, edge)
                if latest["t"] is None:
                    check("3_pass_edge_needs_full_day_water", False, [edge, latest])
                    return
                s = await onpass(pg)
                hole = await pg.evaluate(read, edge)
                neighbor = await pg.evaluate(read, east)
                check("3_pass_missing_cell_stays_blank_off_center",
                      "1:40 PM" in s["day"] and hole["day"] == "2026-12-11" and hole["t"] is None, [s["day"], edge, hole])
                check("3_pass_adjacent_cell_still_reads_61",
                      neighbor["day"] == "2026-12-11" and neighbor["t"] == 61, [east, neighbor])
                await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", edge)
                s = await st(pg, 700)
                check("6_pass_off_center_tap_says_cloud",
                      "Cloud, not seen" in s["read"] and "Today 1:40 PM" in s["read"] and "°F" not in s["read"], s["read"])
            finally:
                await close(ctx, "pass_edge", errs)

        async def passbreak():
            # Saved break pick only. Latest is the positive control on both sides of the pass.
            ctx, pg, errs = await page(day=made(), state={"mq": {"b": True}})
            try:
                card = pg.locator("#mqCard")
                status = card.locator("i[role=status]")
                ordinary = "sfcT.maps.settled() && sfcT.maps.breaks().length && sfcT.maps.count().n"
                await forecast(pg)
                await until(pg, ordinary, 20000)
                start = await st(pg)
                before = await pg.evaluate("sfcT.maps.count()")
                check("passbreak_latest_has_pick", start["day"].startswith("Best guess Dec 9") and
                      await card.is_visible() and "of a break" in await card.inner_text() and
                      before["yes"] < before["n"], [start["day"], before])

                await onpass(pg)
                await until(pg, "sfcT.maps.settled()", 20000)
                s = await st(pg, 400)  # allow the card's deferred count to settle
                words = " ".join((await card.inner_text()).split())
                check("passbreak_unavailable_not_no_matches", "1:40 PM" in s["stamp"] and
                      s["breaks"].startswith("0") and await status.is_visible() and
                      "Near a break is unavailable on a single pass" in words and
                      "nothing matches" not in words.lower() and "no water here matches" not in words.lower(),
                      [s["stamp"], s["breaks"], words])
                clear, cloud = [await pg.evaluate(read, x) for x in (CLEAR, CLOUD)]
                w, c = [await pg.evaluate(WATER, x) for x in (CLEAR, CLOUD)]
                check("passbreak_clear_is_colored", w["color"] > 500 and w["gray"] == 0, w)
                check("passbreak_distinct_cloud", clear["day"] == cloud["day"] == "2026-12-11" and
                      clear["t"] is not None and cloud["t"] is None and c["gray"] > 500 and
                      c["color"] == 0 and c["n"] == 2, [clear, cloud, c])
                # Inspect the mask too. Stripes alone can hide a wrongly matched cloud.
                sample = await pg.evaluate("""([a,o]) => {
                    const q = sfcT.maps.matched(12).filter(p => Math.abs(p.a-a)<.04 && Math.abs(p.o-o)<.04);
                    return {n:q.length, seen:q.filter(p => p.t != null).length, yes:q.filter(p => p.m).length};
                }""", CLOUD)
                check("passbreak_cloud_never_matches", sample["n"] > 0 and not sample["seen"] and not sample["yes"], sample)

                await day(pg, "temps", "Latest")
                await until(pg, ordinary, 20000)
                end = await st(pg, 400)
                after = await pg.evaluate("sfcT.maps.count()")
                words = " ".join((await card.inner_text()).split())
                check("passbreak_latest_filter_resumes", end["day"] == start["day"] and
                      end["breaks"] == start["breaks"] and "of a break" in words and "unavailable" not in words and
                      after["yes"] < after["n"] and (not before["yes"] or after["yes"] > 0),
                      [end["day"], end["breaks"], words, before, after])
                await card.locator(".mqe").click(position={"x": 35, "y": 36}, timeout=5000)  # below the folded legend tap area
                near = pg.locator("#mqNear")
                check("passbreak_pick_still_pressed", await near.is_visible() and await near.get_attribute("aria-pressed") == "true")
            finally:
                await close(ctx, "passbreak", errs)


        async def bajarefresh():
            # The chart and pass requests finish independently, without a region change.
            for first in ("pass", "chart"):
                ctx, pg, errs = await page(day=made())
                sample = made()
                sample["region"] = "baja"
                sample["pass"].update(grid=dict(lat0=21.89, lon0=-118.81, res=.02, nx=497, ny=504),
                                      t16="t16:" + base64.b64encode(bytes([150]) * (497 * 504)).decode())
                try:
                    # The open day row should follow Latest when the full map replaces the live pass.
                    date = "2026-12-08"
                    async def archive(route):
                        row = dict(day=date, file=date + ".0123456789abcdef.json", bytes=77)
                        await route.fulfill(json=dict(v=1, region="baja", days=[row], missing=[]))
                    await pg.route("**/data/temp-loop/baja/index.json*", archive)
                    await pg.route("**/data/daypass-baja.json", lambda r: r.fulfill(json=sample))
                    await pg.evaluate("sfcT.layers.enableBajaPass()")
                    await pg.evaluate("void sfcT.map.setView([26,-115],8,{animate:false})")
                    await until(pg, "sfcT.BT?.day === '2026-12-10'", 20000)
                    await onpass(pg)
                    async def state():
                        return await pg.evaluate("[sfcT.BT.day, sfcT.chart().day, sfcT.layers.reading(26,-115).t]")
                    selected = ["2026-12-10", -1, 69]
                    check(f"baja_{first}_selected", await state() == selected, await state())
                    await pg.unroute("**/data/daypass-baja.json")
                    async def crossing(route):
                        if first == "chart": await until(pg, f"sfcT.BT?.day === '{day}'")
                        await route.fulfill(json=sample)
                        received.set()
                    async def full(route):
                        data = await (await route.fetch()).json()
                        data["built"] = built
                        t = data["t"]
                        t["day"] = day
                        t["temp"] = "t16:" + base64.b64encode(bytes([202]) * (t["nx"] * t["ny"])).decode()
                        if first == "pass":
                            await asyncio.wait_for(received.wait(), 10)
                            await asyncio.sleep(2)
                        await route.fulfill(json=data)
                    await pg.route("**/data/daypass-baja.json", crossing)
                    await pg.route("**/data/baja.json*", full)
                    for day, built in [("2026-12-10", "2026-12-11T23:06Z"), ("2026-12-11", "2026-12-11T23:07Z")]:
                        if day == "2026-12-11": date = "2026-12-09"
                        received = asyncio.Event()
                        await pg.evaluate("sfcT.layers.refresh()")
                        actual = await state()
                        expected = selected if day == "2026-12-10" else [day, None, 77.32]
                        check(f"baja_{first}_first_{day}", received.is_set() and actual == expected, actual)
                        button = pg.locator(f"#wbShelf .dayRow [data-day='{date}']")
                        await button.wait_for(state="visible", timeout=5000)
                        hist = await pg.evaluate("sfcT.chart().hist")
                        check(f"baja_{first}_open_days_{day}", hist == [date], hist)
                finally:
                    await close(ctx, f"baja_{first}_first", errs)

        async def south():
            ctx,pg,errs=await page(day=made())
            calls=[]
            try:
                await pg.evaluate("sfcT.layers.enableBajaPass()")
                y,x=np.indices((504,497))
                a=(145+np.rint(12*np.sin(x/25)+9*np.cos(y/19))).astype('u1')
                a[(y>300)|((x+2*y)%132<22)]=255
                a[199:213,185:198]=150
                obj=made()
                obj['region']='baja'
                obj['pass'].update(grid=dict(lat0=21.89,lon0=-118.81,res=.02,nx=497,ny=504),
                                   t16='t16:'+base64.b64encode(a.tobytes()).decode())
                async def answer(route):
                    calls.append(route.request.url)
                    await route.fulfill(json=obj)
                await pg.route('**/data/daypass-baja.json', answer)
                check('Baja not fetched on main',not any('daypass-baja' in str(url) for url in pg.asked))
                await pg.evaluate("document.querySelector('#brandHome').click()")
                await pg.evaluate("void sfcT.map.setView([26,-115],8,{animate:false})")
                await until(pg,"!!sfcT.BT",20000)
                await pg.wait_for_timeout(400)
                check("Baja stays unloaded behind Home",not calls,calls)
                await pg.evaluate("document.querySelector('#mapTile').click()")
                await pg.evaluate("void sfcT.map.setView([26,-115],8,{animate:false})")
                await pg.wait_for_timeout(450)
                check('Baja opens one pass file',len(calls)==1,calls)
                if not calls: return
                await shelf(pg)
                buttons = pg.locator("#wbShelf .dayChoices [data-pass]")
                check("Baja live pass offered without its archive",
                      await buttons.count() == 1 and "1:40 PM" in await buttons.first.inner_text(),
                      await pg.locator("#wbShelf").inner_text())
                await onpass(pg)
                south=await pg.evaluate(read,[26,-115])
                check("Baja temperature from its own pass",south["t"]==69,south)
                check("Baja cloud not filled",await pg.evaluate("sfcT.temp(29,-115)") is None)
                if os.getenv('PASS_SHOTS'):
                    await shelf(pg)
                    await pg.screenshot(path=os.path.join(OUT,'baja.png'))
                await pg.evaluate("void sfcT.map.setView([32.8,-117.9],9,{animate:false})")
                await pg.wait_for_timeout(650)
                check("Baja selection cleared on return","1:40" not in (await st(pg))["day"])
                check("main pass restored",has(await shelf(pg)))
                await pg.unroute('**/data/daypass-baja.json')
                pending=asyncio.Event()
                release=asyncio.Event()
                async def delayed(route):
                    pending.set()
                    await release.wait()
                    await route.fulfill(json=obj)
                await pg.route('**/data/daypass-baja.json', delayed)
                await pg.evaluate("void sfcT.map.setView([26,-115],8,{animate:false})")
                await asyncio.wait_for(pending.wait(),8)
                await pg.evaluate("void sfcT.map.setView([32.8,-117.9],9,{animate:false})")
                await day(pg, 'temps', '1:40 PM', wait_main=True)
                release.set()
                await pg.wait_for_timeout(450)
                main=await pg.evaluate(read,CLEAR)
                check("late Baja reply cannot replace main pass",main['t'] is not None and main['t']<65,main)
            finally:
                await close(ctx,"baja",errs)

        jobs = {"choice": choice, "scale": scale, "readings": readings, "leaves": leaves, "offline": offline, "bad": bad, "together": together, **{f"goto_{k}": (lambda k=k: goto(k)) for k in ("320", "390", "side_small")}, "goto_old": goto_old, "goto_gale": lambda: goto("320", gale()), **{f"size_{k}": (lambda k=k: sizes(k)) for k in SIZES}, **{f"look_{k}": (lambda k=k: looks(k)) for k in LOOKS}, "keys": keys}
        jobs["bajarefresh"] = bajarefresh
        jobs["south"] = south
        jobs["passrefresh"] = passrefresh
        jobs["passstall"] = passstall
        jobs["passbreak"] = passbreak
        gate = asyncio.Semaphore(3)
        async def run(n, f):
            async with gate:
                try: await f()
                except Exception as e: check(f"{n}_ran", False, str(e)[:500])
        jobs["passedge"] = passedge
        jobs["midnightpass"] = midnightpass
        jobs["latetime"] = latetime
        await asyncio.gather(*[run(n, f) for n, f in jobs.items() if not only or any(n == o or n.startswith(o) for o in only.split(','))])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); print("ALL PASS" if not fails else "FAILED"); sys.exit(bool(fails))
asyncio.run(main())
