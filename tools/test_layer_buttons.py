"""Second map release (spec: "Less covering the map" and "Temps and Currents buttons", approved by Kyle Dec 22, 2026).
Two buttons at the lower left turn water temperature and currents on or off over any view and pick the day; four buttons at the lower right; one
short options panel; one line of credits, a thin nautical-mile line and the crosshair's reading along the bottom edge.
    python3 tools/run_gate.py --only test_layer_buttons.py"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('LAYER_SHOTS', '/tmp/layer-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
H = datetime.timedelta(hours=1)
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
# The requirement's shares of map in sight: 80% on a normal phone and 70% on the smallest with one view open, 60% and 35% with the Layers panel open. A 375 by 667 phone is between the two.
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
AT = (32.95, -117.75)   # open water with a radar reading
COOLER = (32.75, -117.95)   # open water whose temperature changed between Dec 7 and Dec 9
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', q = s => [...document.querySelectorAll(s)].filter(vis), box = e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const txt = s => q(s).map(e => e.innerText.replace(/\\s+/g, ' ').trim()).join(' | '), W = innerWidth, Hh = innerHeight, one = s => q(s).map(box)[0]; wordsWide = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width; }; let map = 0, all = 0;
  const list = s => q(s).map(e => ({ t: (e.innerText || '').replace(/\\s+/g, ' ').trim() || e.getAttribute('aria-label') || '', id: e.id, on: e.classList.contains('on') || e.getAttribute('aria-pressed') === 'true', off: e.disabled, b: box(e) }));
  for (let y = 4; y < Hh; y += 8) for (let x = 4; x < W; x += 8) { all++; const e = document.elementFromPoint(x, y), k = e && e.closest('#legend'); if (e && (e.closest('#map') && !e.closest('.leaflet-control, #hud') || e.id === 'tools' || k && y > k.getBoundingClientRect().bottom + 2)) map++; }   // (map in sight: the gaps between the round buttons and the key's invisible tap area show it)
  const cut = q('#waterBtns *, #fcRow *, #wbShelf *, #difDays, #credits *, #scaleNm, #optPanel button, #hud *, .dnote').filter(e => wordsWide(e) > e.getBoundingClientRect().width + 1 && getComputedStyle(e).display !== 'inline' && !e.closest('.scrolls, .dayRow, .dayChoices')).map(e => (e.id || e.className) + ':' + e.innerText);
  return { W, H: Hh, share: Math.round(100 * map / all), mode: sfcT.layers.S.mode, tabs: list('#modes button'), fcs: one('#fcRow'), fcBtn: one('#btnFc'), temps: one('#wbT'), curs: one('#wbC'), tBtn: list('#btnTemps')[0], cBtn: list('#btnCur')[0], tDay: list('#tempsDay')[0], cDay: list('#curDay')[0],
    shelf: one('#wbShelf'), shelfText: txt('#wbShelf'), days: list('#wbShelf :is(.days, .dayRow) button'), hour: txt('#wbShelf .hr span'), hours: list('#wbShelf .hr button'), dif: txt('#difDays'), difBox: one('#difDays'), notes: txt('.dnote'), key: txt('#legend'), stamp: txt('#stamp'),
    tools: list('#tools button'), opt: one('#optPanel'), optText: txt('#optPanel'), optBtn: list('#optPanel button'), credits: txt('#credits'), credBox: one('#credits'), credCard: txt('#credCard'), scale: txt('#scaleNm'), scaleBox: one('#scaleNm'), hud: txt('#hud'), hudBox: one('#hud'), wx: one('#wxBar'), top: one('#stamp'), home: one('#brandHome'), modes: one('#modes'), legend: one('#legend'), sheet: document.querySelector('#sheet').dataset.state,
    read: one('#readout'), tags: q('.buoytag').length, over: document.documentElement.scrollWidth > W, cut, old: q('.leaflet-control-scale, .leaflet-control-attribution, #btnMore, #curPick, #tools .opt:not(#btnLive), #top #btnSet, #top .beta').length }; })()"""
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def clashes(s):
    parts = {k: s[k] for k in ("temps", "curs", "fcs", "fcBtn", "shelf", "difBox", "opt", "credBox", "scaleBox", "hudBox", "wx", "top", "home", "modes", "legend") if s[k]}
    parts.update({t["id"]: t["b"] for t in s["tools"]}); n = list(parts)
    return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b])] + [k for k, b in parts.items() if b[0] < 0 or b[2] > s["W"] or b[1] < 0 or b[3] > s["H"]]
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .9) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#waterBtns *, #fcRow *, #wbShelf *, #difDays *, #credits *, #credCard *, #hud *, .dnote, #optPanel button, #optPanel p, #wxLabel')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.closest(':disabled') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.innerText.slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5); })()"""

async def until(pg, js, timeout=9000):   # the app's own security policy refuses Playwright's text-built waits, so ask again and again instead
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, files=None, fix=FIX, init="", alerts=(), raw=False):
            """files: {name: function(json) -> json, or None for a missing file}"""
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            seed = "" if raw else "if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");"
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); " + seed + init)
            pg = await ctx.new_page(); errs = []; pg.asked = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); pg.on("request", lambda r: pg.asked.append(r.url)); await pg.clock.install(time=fix)   # it runs on, so the tiles fade in
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for name, f in (files or {}).items():
                async def serve(route, _req=None, f=f):
                    if f is None: await route.fulfill(status=404, body=''); return
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(f(json.loads(await (await route.fetch()).text()))))
                await pg.route(f"**/data/{name}.json", serve)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"type": "FeatureCollection", "updated": fix.isoformat(), "features": list(alerts)})))
            await start(pg); return ctx, pg, errs
        async def start(pg):
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await until(pg, "sfcT.wind ? !!sfcT.wind() : true", timeout=20000); await until(pg, "sfcT.layers ? sfcT.layers.ready() : true", timeout=20000); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def unfold(pg):   # the days and the wind's hours are folded behind the Forecast button (Kyle, Dec 25; test_map_bars.py)
            if await pg.evaluate("document.querySelector('#btnFc').getAttribute('aria-expanded') !== 'true'"): await pg.click('#btnFc'); await pg.wait_for_timeout(150)
        async def press(pg, sel, ms=350):
            if sel in ('#tempsDay', '#curDay'): await unfold(pg)
            await pg.click(sel); return await st(pg, ms)
        async def day(pg, which, name):   # open a shelf and pick a day. The row of temperature days stays open after a pick; its last choice is the latest map
            if not await pg.evaluate("s => { const e = document.querySelector('#wbShelf'); return !e.hidden && e.dataset.of === s; }", which): await press(pg, '#tempsDay' if which == 'temps' else '#curDay', 0)
            await until(pg, "!document.querySelector('#wbShelf').hidden && !/Loading/.test(document.querySelector('#wbShelf').innerText)", timeout=9000)
            await pg.click(f"#wbShelf :is(.days, .dayRow) button:has-text('{name}')"); return await st(pg, 500)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        read = "([a, o]) => sfcT.layers.reading(a, o)"

        async def sizes(k):
            vp = SIZES[k]; ctx, pg, errs = await page(vp); small, side = vp[0] < 360, vp[1] < 500; wide = vp[0] > 1000
            s = await st(pg); await pg.screenshot(path=f"{OUT}/{k}-start.png")
            check(f"{k}_two_buttons_48_tall_lower_left", s["temps"] and s["curs"] and all(abs(x[3] - x[1] - 48) <= 1 and x[3] > s["H"] - 40 for x in (s["temps"], s["curs"])) and s["temps"][0] < (s["W"] / 3 + 1), [s["temps"], s["curs"]])
            check(f"{k}_say_on_and_off", s["tBtn"]["t"] == "Temps" and s["cBtn"]["t"] == "Currents" and s["tBtn"]["on"] and not s["cBtn"]["on"] and not s["tDay"] and not s["cDay"], [s["tBtn"], s["cBtn"], s["tDay"], s["cDay"]])
            check(f"{k}_four_buttons_lower_right_48_with_gaps", [t["id"] for t in s["tools"]] == ["btnLayers", "btnLocate", "btnSpot", "btnCatch"] and all(t["b"][3] - t["b"][1] >= 48 and t["b"][2] - t["b"][0] >= 48 and t["b"][2] > s["W"] - 14 for t in s["tools"]) and all(y["b"][1] - x["b"][3] >= 8 for x, y in zip(s["tools"], s["tools"][1:])), s["tools"])
            check(f"{k}_four_views_and_none_of_the_old_controls", [t["t"] for t in s["tabs"]] == ["Chart", "Bottom", "Satellite", "Wind"] and s["old"] == 0, [s["tabs"], s["old"]])
            check(f"{k}_credits_one_line_with_not_for_navigation", "NOAA" in s["credits"] and "NASA" in s["credits"] and "not for navigation" in s["credits"] and s["credBox"][3] - s["credBox"][1] <= 20 and s["credBox"][3] == s["H"], [s["credits"], s["credBox"]])
            check(f"{k}_scale_in_nautical_miles", s["scale"].endswith(" nm") and s["scaleBox"][3] - s["scaleBox"][1] <= 18, [s["scale"], s["scaleBox"]])
            check(f"{k}_start_nothing_overlaps_or_is_cut", not clashes(s) and not s["cut"] and not s["over"], [clashes(s), s["cut"]])
            if not side: check(f"{k}_share_of_map", s["share"] >= (70 if small else 80 if vp[1] > 700 else 75), s["share"])
            await unfold(pg); s = await st(pg); check(f"{k}_unfolded_the_days_name_themselves", s["tDay"]["t"].startswith("Best guess Dec 9") and not s["cDay"], [s["tDay"], s["cDay"]]); s = await press(pg, "#btnCur", 900); await pg.screenshot(path=f"{OUT}/{k}-both.png")
            check(f"{k}_both_on_fits_and_says_different_days", s["cBtn"]["on"] and s["cDay"]["t"].startswith("Now Dec 11") and "Different days" in s["dif"] and not clashes(s) and not s["cut"], [s["cBtn"], s["cDay"], s["dif"], clashes(s), s["cut"]])
            check(f"{k}_every_half_48", all(x["b"][2] - x["b"][0] >= 48 and x["b"][3] - x["b"][1] >= 48 for x in (s["tBtn"], s["tDay"], s["cBtn"], s["cDay"])), [s["tBtn"], s["tDay"], s["cBtn"], s["cDay"]])
            s = await day(pg, 'cur', 'Sun'); await pg.screenshot(path=f"{OUT}/{k}-shelf.png")
            check(f"{k}_shelf_fits_with_its_hour", s["shelf"] and s["hour"] == "2 PM" and not clashes(s) and not s["cut"] and all(x["b"][3] - x["b"][1] >= 48 and x["b"][2] - x["b"][0] >= 48 for x in s["days"] + s["hours"]), [s["shelfText"], clashes(s), s["cut"], s["days"]])
            check(f"{k}_strip_under_the_key", s["notes"] == "Current forecast, Sun 2 PM", s["notes"])
            await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); s = await st(pg)
            check(f"{k}_map_tap_closes_the_shelf_only", not s["shelf"] and not s["read"] and s["notes"] == "Current forecast, Sun 2 PM", [s["shelf"], s["read"], s["notes"]])
            s = await press(pg, "#btnLayers", 500); await pg.screenshot(path=f"{OUT}/{k}-options.png")
            check(f"{k}_options_panel_fits", s["opt"] and not clashes(s) and not s["cut"] and all(x["b"][3] - x["b"][1] >= 44 and x["b"][2] - x["b"][0] >= 44 for x in s["optBtn"]), [s["opt"], clashes(s), s["cut"], [x for x in s["optBtn"] if x["b"][3] - x["b"][1] < 44 or x["b"][2] - x["b"][0] < 44]])
            if not side:   # (with the forecast strip under the key; test_top_label.py measures it plain, at 60%)
                least = 35 if small else 76 if wide else 58 if vp[1] > 700 else 46; row = await pg.evaluate("!!document.querySelector('#mqOpen')") and 100 * 52 / vp[1] * (.4 if wide else 1)   # "Water that matches" has one row of its own there (spec: Better maps than the rivals), and may cost no more than that
                sea = await pg.evaluate("""() => {
                  const el = document.querySelector('#seaOpt:not([hidden])');
                  if (!el) return null;
                  const panel = document.querySelector('#optPanel'), box = panel.getBoundingClientRect();
                  const fits = e => {
                    const r = e.getBoundingClientRect(), text = document.createRange();
                    text.selectNodeContents(e);
                    const t = text.getBoundingClientRect();
                    return e.innerText.trim() && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility === 'visible' &&
                      r.left >= box.left && r.right <= box.right && r.top >= box.top && r.bottom <= box.bottom &&
                      t.left >= r.left - 1 && t.right <= r.right + 1 && t.top >= r.top - 1 && t.bottom <= r.bottom + 1;
                  };
                  return {height: panel.offsetHeight, button: fits(el.querySelector('button')), note: fits(el.querySelector('div'))};
                }""")
                if sea:
                    # Minimum map percentages with Sea height, with and without Water that matches.
                    # The panel may grow by 58 px. STATE samples every 8 px, then rounds to a percent.
                    floors = {320: (14, 23), 375: (28, 36), 390: (44, 50), 430: (45, 51), 1280: (73, 76)}
                    both = s["share"]
                    await pg.evaluate("document.querySelector('#mqOpen')?.style.setProperty('display', 'none')")
                    alone = (await st(pg))["share"]
                    await pg.evaluate("document.querySelector('#mqOpen')?.style.removeProperty('display')")
                    cost = sea["height"] - await pg.evaluate("""() => {
                      document.querySelector('#seaOpt').style.setProperty('display', 'none', 'important');
                      return document.querySelector('#optPanel').offsetHeight;
                    }""")
                    check(f"{k}_sea_height_fits", sea["button"] and sea["note"] and 0 < cost <= 58, [sea, cost])
                    s = await st(pg)
                check(f"{k}_options_leave_the_map_with_the_match_row", s["share"] >= least - row - .5, [s["share"], least, row]); await pg.evaluate("document.querySelector('#mqOpen')?.style.setProperty('display', 'none')")
                plain = await st(pg); await pg.evaluate("document.querySelector('#mqOpen')?.style.removeProperty('display')"); check(f"{k}_options_leave_the_map", plain["share"] >= least, plain["share"])
                if sea:
                    await pg.evaluate("document.querySelector('#seaOpt').style.removeProperty('display')")
                    match_min, alone_min = floors[vp[0]]
                    loss = (100 * (cost + 8) + vp[1] - 1) // vp[1]  # one sampling step, rounded up
                    check(f"{k}_share_with_sea_height_and_match", both >= max(match_min, s["share"] - loss), [both, s["share"], loss])
                    check(f"{k}_share_with_sea_height", alone >= max(alone_min, plain["share"] - loss), [alone, plain["share"], loss])
            await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); s = await st(pg)
            check(f"{k}_touching_the_map_closes_it", not s["opt"] and not s["read"] and s["temps"], [s["opt"], s["read"]])
            await pg.evaluate("sfcT.layers.S.cross = true; sfcT.layers.apply()"); s = await st(pg, 600); await pg.screenshot(path=f"{OUT}/{k}-cross.png")
            check(f"{k}_crosshair_strip_at_the_bottom", s["hudBox"] and s["hudBox"][3] >= s["H"] - 24 and s["hudBox"][3] - s["hudBox"][1] <= 66 and "nm from port" in s["hud"] and "°F" in s["hud"] and "Sun 2 PM" in s["hud"] and not clashes(s) and not s["cut"], [s["hud"], s["hudBox"], clashes(s), s["cut"]])
            await pg.evaluate("(() => { const e = [...document.querySelectorAll('#hud .d > span')].pop(), i = e.querySelector('i'); e.textContent = 'slight downhill 0.3 kn to SSW Sun 11 PM'; if (i) e.prepend(i); })()"); s = await st(pg, 250); check(f"{k}_the_longest_crosshair_reading_fits", "SSW" in s["hud"] and not s["cut"] and not clashes(s) and s["hudBox"][3] - s["hudBox"][1] <= 84, [s["cut"], s["hudBox"], clashes(s), s["hud"], s["temps"], s["fcBtn"]])
            await pg.click("#modes [data-mode=wind]"); await unfold(pg); s = await st(pg, 900); await pg.screenshot(path=f"{OUT}/{k}-wind.png")
            check(f"{k}_wind_fits", s["wx"] and not clashes(s) and not s["cut"] and s["temps"], [s["wx"], clashes(s), s["cut"]])
            await close(ctx, k, errs)

        async def temps():
            ctx, pg, errs = await page(raw=True); s = await st(pg)
            check("first_visit_opens_with_temperature_over_bottom", s["tBtn"]["on"] and [t["t"] for t in s["tabs"] if t["on"]] == ["Bottom"] and "Water temp" in s["key"], [s["tBtn"], s["tabs"], s["key"]])
            await press(pg, "#btnTemps"); s = await st(pg)
            check("off_gives_the_key_back_to_the_view", not s["tBtn"]["on"] and not s["tDay"] and "Depth" in s["key"] and "°F" not in s["key"], [s["tBtn"], s["key"]])
            await start(pg); s = await st(pg); check("remembers_off", not s["tBtn"]["on"], s["tBtn"]); await ctx.close()
            ctx, pg, errs = await page(state={"mode": "gray"}); s = await st(pg); check("someone_who_left_it_off_keeps_it_off", not s["tBtn"]["on"], s["tBtn"]); await ctx.close()
            ctx, pg, errs = await page(); live = await pg.evaluate(read, COOLER); s0 = await st(pg); breaks0 = await pg.evaluate("sfcT.layers.breaks()")
            s = await press(pg, "#tempsDay", 900)
            check("temperature_shelf_every_saved_day_and_latest_no_predictions", [x["t"] for x in s["days"]] == ["Fri Dec 4", "Sat Dec 5", "Sun Dec 6", "Mon Dec 7", "Tue Dec 8", "Wed Dec 9", "Latest Dec 9"] and "Latest map from Dec 9" in s["shelfText"] and "redict" not in s["shelfText"], [s["days"], s["shelfText"]])
            check("latest_is_marked", [x["t"] for x in s["days"] if x["on"]] == ["Latest Dec 9"], s["days"])
            s = await day(pg, 'temps', 'Mon'); past = await pg.evaluate(read, COOLER)
            check("a_past_day_keeps_the_row_open_and_names_itself", s["shelf"] and [x["t"] for x in s["days"] if x["on"]] == ["Mon Dec 7"] and "Monday, December 7" in s["shelfText"] and s["tDay"]["t"].startswith("Best guess Dec 7") and "Dec 7" in s["stamp"], [s["shelf"], s["tDay"], s["stamp"]])
            check("a_past_day_draws_its_own_water", past["day"] == "2026-12-07" and past["t"] != live["t"], [past, live])
            check("a_past_day_hides_live_buoy_tags_and_the_label_says_its_source", s0["tags"] > 0 and s["tags"] == 0 and "Mon Dec 7" in s["stamp"] and "atellite" in s["stamp"], [s0["tags"], s["tags"], s["stamp"]])
            check("a_past_day_has_its_own_breaks", breaks0 and await pg.evaluate("sfcT.layers.breaks()") != breaks0)
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", COOLER); s = await st(pg, 600); txt = await pg.inner_text('#readout')
            # The stored sample keeps its precision. Only the chart rounds to half degrees.
            shown = int(past['t'] * 2 + .5) / 2
            check("a_tapped_spot_reads_that_day", "Dec 7" in txt and f"{shown:g}°F" in txt.splitlines(), txt[:300])
            check("both_buttons_step_aside_and_layers_stay", not s["temps"] and not s["curs"] and s["mode"] == "temps" and s["credBox"] and not hit(s["read"], s["credBox"]), [s["temps"], s["read"], s["credBox"]])
            await pg.click("#readout .x"); s = await day(pg, 'temps', 'Latest'); back = await pg.evaluate(read, COOLER)
            check("latest_brings_todays_map_and_tags_back", back["t"] == live["t"] and s["tags"] == s0["tags"] and "2 days old" in s["stamp"], [back, live, s["tags"], s["stamp"]])
            await day(pg, 'temps', 'Tue'); await press(pg, "#btnTemps"); s = await press(pg, "#btnTemps", 600); check("off_and_on_starts_at_latest", s["tDay"]["t"].startswith("Best guess Dec 9"), s["tDay"])
            for v, name in (("chart", "Chart"), ("sat", "Satellite"), ("gray", "Bottom")):
                s = await press(pg, f"#modes [data-mode={v}]", 500); lay = await pg.evaluate("sfcT.layers.on()")
                check(f"temperature_stays_over_{v}", s["tBtn"]["on"] and [t["t"] for t in s["tabs"] if t["on"]] == [name] and "water" in lay and ({"chart": "chart", "sat": "sat", "gray": "relief"}[v] in lay) and (v == "chart") == ("relief" not in lay), [s["tabs"], lay])
            await close(ctx, "temps", errs)
            ctx, pg, errs = await page(files={"temp-loop/main/index": None}); s = await press(pg, "#tempsDay", 900)
            check("no_history_leaves_only_latest_and_says_so", [x["t"] for x in s["days"]] == ["Latest Dec 9"] and "available" in s["shelfText"], s["shelfText"]); await close(ctx, "no_history", errs)
            gale = [{"id": "g", "properties": {"id": "g", "event": "Gale Warning", "severity": "Severe", "certainty": "Likely", "urgency": "Expected", "messageType": "Alert", "status": "Actual", "headline": "Gale Warning until Sat 4 AM", "description": "Winds 34 kt", "sent": (FIX - H).isoformat(), "effective": (FIX - H).isoformat(), "onset": (FIX - H).isoformat(), "expires": (FIX + 12 * H).isoformat(), "ends": (FIX + 15 * H).isoformat(), "geocode": {"UGC": ["PZZ740", "PZZ750", "PZZ745", "PZZ775"]}, "affectedZones": []}}]
            ctx, pg, errs = await page(alerts=gale); await until(pg, "/Gale/.test(document.querySelector('#stamp').textContent)", timeout=9000); s = await day(pg, 'temps', 'Mon')
            check("a_warning_stays_in_the_label_on_a_past_day", "Gale" in s["stamp"], s["stamp"]); await close(ctx, "gale", errs)

        async def navy():
            ctx, pg, errs = await page(state={"cur": "now"})
            await pg.evaluate("void sfcT.map.setView([32.95,-117.75],10,{animate:false})")
            await press(pg, "#curDay", 900)
            head = pg.locator('#wbShelf h6').first
            check("now_starts_with_the_radar_days", (await head.inner_text()).strip() == "Measured by radar", await head.inner_text())
            await pg.evaluate("void sfcT.map.setView([26.5,-115.5],8,{animate:false})")
            await until(pg, "sfcT.layers.reading(26.5,-115.5).cur != null")
            label = await head.inner_text()
            check("now_at_the_baja_arrows_names_the_navy", "Navy model" in label, label)
            for w, h in [(390,844), (320,568), (568,320)]:
                await pg.set_viewport_size(dict(width=w, height=h))
                await pg.wait_for_timeout(350)
                placed = await pg.evaluate("""() => {
                  const box = document.querySelector('#wbShelf');
                  const label = [...box.querySelectorAll('h6 span')].find(e => e.textContent === 'Navy model');
                  const now = box.querySelector('button[data-day=""]');
                  if (!label || !now) return false;
                  const a = label.getBoundingClientRect(), b = now.getBoundingClientRect();
                  return a.bottom <= b.top + 1 && (a.left+a.right)/2 > b.left &&
                    (a.left+a.right)/2 < b.right && box.scrollWidth <= box.clientWidth + 1;
                }""")
                check(f"navy_over_now_at_{w}", placed, label)
            await pg.evaluate("void sfcT.map.setView([32.95,-117.75],10,{animate:false})")
            await pg.wait_for_timeout(550)
            check("radar_heading_returns_with_radar", (await head.inner_text()).strip() == "Measured by radar" and not errs, [await head.inner_text(), errs])
            await ctx.close()

        async def currents():
            ctx, pg, errs = await page(); await pg.evaluate("void sfcT.map.setView([32.95, -117.75], 10, { animate: false })"); s = await press(pg, "#btnCur", 700)
            check("the_past_file_is_not_fetched_until_asked_for", not any("pastcur" in u for u in pg.asked), [u for u in pg.asked if "pastcur" in u])
            now = await pg.evaluate(read, AT); px0 = await pg.evaluate("sfcT.layers.ink()"); s = await press(pg, "#curDay", 1500)
            check("current_shelf_two_past_days_now_and_three_ahead", [x["t"] for x in s["days"]] == ["Wed Dec 9", "Thu Dec 10", "Now Dec 11", "Sat Dec 12", "Sun Dec 13", "Mon Dec 14"] and "Measured by radar" in s["shelfText"] and "Forecast" in s["shelfText"] and s["hour"] == "Now", [s["days"], s["shelfText"]])
            s = await day(pg, 'cur', 'Thu'); past = await pg.evaluate(read, AT)
            check("a_past_day_shows_an_hour_and_its_strip", s["hour"] in ("1 PM", "4 PM") and s["notes"] == f"Measured current, Thu {s['hour']}" and s["cDay"]["t"].startswith(f"Thu {s['hour']}"), [s["hour"], s["notes"], s["cDay"]])
            check("a_past_day_draws_the_radars_own_arrows_solid", past["cur"]["kind"] == "past" and past["cur"]["solid"] and await pg.evaluate("sfcT.layers.ink()") != px0, past)
            want = await pg.evaluate("""async ([la, lo, t]) => { const f = await fetch('data/pastcur.json').then(r => r.json()), un = s => Int8Array.from(atob(s.slice(3)), c => c.charCodeAt(0)); for (const g of [...f.grids].sort((a, b) => parseInt(a.name) - parseInt(b.name))) { const k = g.h.indexOf(t / 36e5); if (k < 0) continue; const x = Math.round((lo - g.lon0) / g.dlon), y = Math.round((la - g.lat0) / g.dlat), i = y * g.nx + x, u = un(g.u[k])[i], v = un(g.v[k])[i]; if (u !== -128) return Math.hypot(u, v) / 100 * 1.94384; } return null; }""", [*AT, past["cur"]["t"]])
            check("a_past_reading_matches_the_file", want is not None and abs(past["cur"]["kn"] - want) < .12, [past, want])
            h0 = s["hour"]; s = await press(pg, "#wbShelf .hr button:first-child"); check("earlier_steps_three_hours_and_stays_open", s["shelf"] and s["hour"] != h0 and s["notes"].endswith(s["hour"]), [h0, s["hour"], s["notes"]])
            for _ in range(9):
                if await pg.evaluate("document.querySelector('#wbShelf .hr button:first-child').disabled"): break
                await pg.click("#wbShelf .hr button:first-child"); await pg.wait_for_timeout(60)
            s = await st(pg); check("earlier_stops_at_the_days_first_hour", s["hours"][0]["off"] and s["hour"] in ("1 AM", "12 AM", "2 AM") and s["notes"].startswith("Measured current, Thu"), [s["hour"], s["hours"], s["notes"]])
            check("an_hour_without_a_reading_here_is_not_filled_in", (await pg.evaluate(read, AT))["cur"] is None, await pg.evaluate(read, AT))   # 1 AM Dec 10 has none at this place
            for _ in range(7):
                if (await pg.evaluate(read, AT))["cur"]: break
                await pg.click("#wbShelf .hr button:last-child"); await pg.wait_for_timeout(60)
            await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", AT); await pg.wait_for_timeout(500); txt = await pg.evaluate("document.querySelector('#rdCur').textContent")
            check("a_tapped_spot_reads_the_past_hour", "Measured" in txt and "Dec 10" in txt and f"{(await pg.evaluate(read, AT))['cur']['kn']:.1f} kn" in txt or "under 0.1 kn" in txt, txt)
            await pg.click("#readout .x"); s = await day(pg, 'cur', 'Mon'); last = await pg.evaluate("sfcT.layers.lastHour()")
            for _ in range(9):
                if await pg.evaluate("document.querySelector('#wbShelf .hr button:last-child').disabled"): break
                await pg.click("#wbShelf .hr button:last-child"); await pg.wait_for_timeout(60)
            s = await st(pg); r = await pg.evaluate(read, AT)
            check("later_never_passes_the_forecasts_last_hour", s["hours"][1]["off"] and r["cur"]["t"] <= last and last - r["cur"]["t"] < 3 * 36e5 and r["cur"]["kind"] == "fc" and not r["cur"]["solid"], [s["hour"], r, last])
            s = await day(pg, 'cur', 'Now'); r = await pg.evaluate(read, AT); check("now_closes_and_clears_the_strip", not s["shelf"] and s["notes"] == "" and r["cur"] == now["cur"], [s["notes"], r, now])
            await close(ctx, "currents", errs)
            # the picked hour comes and goes while the app is open
            ctx, pg, errs = await page(state={"cur": "now"}); await day(pg, 'cur', 'Sat'); await pg.clock.set_fixed_time(FIX + 27 * H); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg)
            check("a_forecast_hour_that_has_come_goes_back_to_now", s["cDay"]["t"].startswith("Now") and s["notes"] == "", [s["cDay"], s["notes"]]); await close(ctx, "come", errs)
            def short(f):
                for g in f["grids"]: g["u"] = g["u"][:-1]
                return f
            def wild(f):
                for g in f["grids"]: g["h"][3] = g["h"][2]
                return f
            for name, f in (("missing", None), ("short", short), ("wrong_hours", wild), ("not_ours", lambda f: {"v": 2})):
                ctx, pg, errs = await page(state={"cur": "now"}, files={"pastcur": f}); s = await press(pg, "#curDay", 1200)
                check(f"past_file_{name}_leaves_the_past_out", [x["t"] for x in s["days"]] == ["Now Dec 11", "Sat Dec 12", "Sun Dec 13", "Mon Dec 14"], [s["days"], s["shelfText"]]); await close(ctx, f"past_{name}", errs)
            ctx, pg, errs = await page(state={"cur": "now"}, files={"curfc": None}); s = await press(pg, "#curDay", 1200)
            check("no_forecast_leaves_the_days_ahead_out", [x["t"] for x in s["days"]] == ["Wed Dec 9", "Thu Dec 10", "Now Dec 11"] and "Forecast" not in s["shelfText"], s["days"]); await close(ctx, "no_fc", errs)

        async def together():
            ctx, pg, errs = await page(state={"cur": "now"}); s = await day(pg, 'temps', 'Mon')
            check("a_past_temperature_day_moves_the_currents", s["cDay"]["t"].startswith("Mon ") and s["notes"].startswith("Measured current, Mon") and not s["dif"], [s["cDay"], s["notes"], s["dif"]])
            s = await press(pg, "#curDay", 700); check("a_day_older_than_the_shelf_takes_the_oldest_place", [x["t"] for x in s["days"]][:3] == ["Mon Dec 7", "Thu Dec 10", "Now Dec 11"] and s["days"][0]["on"], s["days"])
            s = await day(pg, 'cur', 'Now'); check("now_brings_latest_back", s["tDay"]["t"].startswith("Best guess Dec 9") and "Different days" in s["dif"], [s["tDay"], s["dif"]])
            s = await day(pg, 'cur', 'Wed'); check("the_same_day_on_both_is_not_different", s["tDay"]["t"].startswith("Best guess Dec 9") and not s["dif"], [s["tDay"], s["dif"]])
            s = await day(pg, 'cur', 'Thu'); check("a_day_temperature_lacks_leaves_it_and_says_different", s["tDay"]["t"].startswith("Best guess Dec 9") and "Different days" in s["dif"], [s["tDay"], s["dif"]])
            s = await day(pg, 'cur', 'Sun'); check("a_forecast_day_leaves_temperature_at_latest", s["tDay"]["t"].startswith("Best guess Dec 9") and "Different days" in s["dif"], [s["tDay"], s["dif"]])
            s = await press(pg, "#tempsDay", 500); check("one_shelf_at_a_time", "Pick a day" in s["shelfText"] and "radar" not in s["shelfText"], s["shelfText"])
            s = await press(pg, "#btnTemps"); check("one_on_is_never_different", not s["dif"] and not s["shelf"], [s["dif"], s["shelf"]]); await close(ctx, "together", errs)
            ctx, pg, errs = await page(); await day(pg, 'temps', 'Tue'); s = await press(pg, "#btnCur", 1500)
            check("turning_currents_on_joins_the_day_shown", s["cDay"]["t"].startswith("Tue"), s["cDay"]); await close(ctx, "join", errs)

        async def windpaint():
            ctx, pg, errs = await page()
            for overlay in (False, True):
                result = await pg.evaluate("""on => {
                  const m = sfcT.map;
                  sfcT.layers.S.wxTemps = on;
                  let layer, repaint, repeats = 0;
                  const added = e => {
                    if (e.layer.options?.pane !== 'wind') return;
                    layer = e.layer;
                    repaint = layer.repaint;
                    layer.repaint = function() { repeats++; return repaint.call(this); };
                  };
                  m.on('layeradd', added);
                  try { document.querySelector('#modes [data-mode=wind]').click(); }
                  finally { m.off('layeradd', added); if (layer) layer.repaint = repaint; }
                  const tiles = Object.values(layer._tiles).map(t => t.el);
                  const before = tiles.map(t => t.toDataURL());
                  layer.repaint();
                  return [tiles.length, repeats, tiles.every((t, i) => t.toDataURL() === before[i])];
                }""", overlay)
                check(f"wind_painted_once_with_temps_{overlay}", result[0] > 0 and result[1] == 0, result)
                check(f"wind_same_pixels_as_repaint_with_temps_{overlay}", result[0] > 0 and result[2], result)
                await press(pg, "#modes [data-mode=gray]")
            await close(ctx, "windpaint", errs)

        async def wind():
            ctx, pg, errs = await page(state={"cur": "now"}); await pg.click("#modes [data-mode=wind]"); s = await st(pg, 800)
            check("wind_starts_with_both_off", not s["tBtn"]["on"] and not s["cBtn"]["on"] and "Wind" in s["key"], [s["tBtn"], s["cBtn"], s["key"]])
            s = await press(pg, "#btnTemps", 700); lay = await pg.evaluate("sfcT.layers.on()")
            check("temperature_over_wind_keeps_the_arrows_and_owns_the_key", s["mode"] == "wind" and "water" in lay and "wind" in lay and "Water temp" in s["key"], [s["mode"], lay, s["key"]]); await unfold(pg); s = await st(pg); check("and_the_winds_hours_are_a_tap_away", s["wx"] and s["tDay"], [s["wx"], s["tDay"]])
            s = await press(pg, "#modes [data-mode=gray]", 500); check("leaving_wind_brings_each_back", s["tBtn"]["on"] and s["cBtn"]["on"], [s["tBtn"], s["cBtn"]])
            await press(pg, "#btnTemps"); await pg.click("#modes [data-mode=wind]"); s = await st(pg, 500); check("wind_remembers_its_own", s["tBtn"]["on"], s["tBtn"])
            await pg.click("#modes [data-mode=wind]"); s = await st(pg, 500)
            check("tapping_the_view_thats_on_opens_its_switches", s["opt"] and all(w in s["optText"] for w in ("Wind", "Gusts", "Seas", "Rain")), s["optText"])
            await pg.click("#wxView [data-v=seas]"); await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); await press(pg, "#btnTemps"); s = await st(pg); check("seas_can_be_picked", "ave" in s["key"] or "ea" in s["key"], s["key"]); await close(ctx, "wind", errs)

        async def options():
            ctx, pg, errs = await page(); await pg.click("#btnLayers"); s = await st(pg, 400); names = [x["t"] for x in s["optBtn"]]
            check("layers_opens_the_panel", bool(s["opt"]) and all(n in names for n in ("Temperature", "Water color", "Breaks", "Degrees", "Fish counts", "Spots", "Crosshair", "Route", "Track", "Night", "All layers", "Settings")) and "Best guess" not in names, names)   # (Best guess stands in the row of days, 0.37.3)
            check("no_headings_highlight_or_stretch", not any(w in s["optText"] for w in ("Highlight", "Stretch", "SHOW", "Show ")), s["optText"])
            check("the_beta_button_is_in_the_panel", any("eta" in n for n in names), names)
            s = await press(pg, "#optPanel [data-opt=lSpots]"); check("spots_switch_works", await pg.evaluate("sfcT.layers.S.spots") is False and s["opt"], None)
            s = await press(pg, "#optPanel [data-opt=lCounts]"); check("counts_switch_works", await pg.evaluate("sfcT.layers.S.counts") is False and s["opt"], None)
            s = await press(pg, "#btnCross", 600); check("crosshair_opens_its_strip", s["hudBox"] and not s["opt"], [s["hudBox"], s["opt"]])
            check("crosshair_says_port_without_a_position", "nm from port" in s["hud"], s["hud"])
            await pg.evaluate("sfcT.layers.fix(32.7, -117.4)"); s = await st(pg, 500); check("crosshair_says_boat_while_its_position_is_fresh", "nm from the boat" in s["hud"], s["hud"])
            s = await press(pg, "#hudOff"); check("the_strips_own_button_turns_it_off", not s["hudBox"], s["hudBox"])
            await pg.click("#btnLayers"); s = await press(pg, "#btnAll", 700); check("all_layers_opens_the_full_list", s["sheet"] == "half" and await pg.evaluate("!document.querySelector('#p-layers').hidden") and not s["opt"], [s["sheet"], s["opt"]])
            check("highlight_and_stretch_are_in_all_layers", await pg.evaluate("!!document.querySelector('#p-layers #tBand') && !!document.querySelector('#p-layers #stretch')"))
            await pg.evaluate("document.querySelector('#sheetClose').click()"); await pg.click("#btnLayers"); await press(pg, "#btnRuler", 500); s = await st(pg)
            check("route_opens_with_its_close_button_and_nothing_over_it", await pg.evaluate("!document.querySelector('#routebar').hidden") and not s["opt"] and not s["temps"], [s["opt"], s["temps"]]); await pg.click("#rbClose")
            await pg.click("#btnLayers"); was = await pg.evaluate("document.documentElement.dataset.sd"); await press(pg, "#btnNight"); now = await pg.evaluate("document.documentElement.dataset.sd"); await press(pg, "#btnNight"); back = await pg.evaluate("document.documentElement.dataset.sd")
            check("night_goes_on_and_back", was != now and back == was, [was, now, back])
            s = await press(pg, "#btnSet", 700); check("settings_opens", await pg.evaluate("document.body.dataset.sec === 'settings'"), None)
            await close(ctx, "options", errs)
            ctx, pg, errs = await page(state={"mode": "gray"}); s = await press(pg, "#btnLayers"); names = [x["t"] for x in s["optBtn"]]
            check("bottom_has_its_own_switches", all(any(n in x for x in names) for n in ("Relief", "Blue", "Depth colors", "Sharp", "Gray", "Bottom type")) and "Water color" not in names, names)
            await press(pg, "#botStyle [data-tone=sharp]"); check("a_map_style_can_be_picked", await pg.evaluate("sfcT.layers.S.tone") == "sharp"); await close(ctx, "bottom", errs)
            ctx, pg, errs = await page(init="navigator.geolocation.watchPosition = () => 1; navigator.geolocation.clearWatch = () => {};"); await pg.click("#btnLayers"); await pg.click("#btnTrack"); s = await st(pg, 500)
            check("a_recording_stays_in_view_with_its_stop", await pg.evaluate("(e => e.getClientRects().length > 0 && /Tap twice to stop/.test(e.getAttribute('aria-label')))(document.querySelector('#recPill'))") and not s["opt"], None); await close(ctx, "track", errs)

        async def anchor(k):
            # the anchor watch's distance and Stop stay in sight and in reach, whatever is open at the bottom
            ctx, pg, errs = await page(vp=SIZES[k], state={"cur": "now"}); await pg.evaluate("(b => { b.hidden = false; document.body.classList.add('anchored'); document.querySelector('#anStatus').textContent = 'Holding: 112 ft from the anchor, 150 ft circle'; })(document.querySelector('#anchorBar'))"); await pg.wait_for_timeout(300)
            await still_boxes(pg, "#anchorBar", "#anBigger", "#anStop", "#anStatus")
            reach = "(() => ['#anBigger', '#anStop', '#anStatus'].map(q => { const r = document.querySelector(q).getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && !!e.closest('#anchorBar') && r.top >= 0 && r.bottom <= innerHeight; }).every(Boolean))()"
            check(f"anchor_{k}_in_reach", await pg.evaluate(reach)); await pg.screenshot(path=f"{OUT}/anchor-{k}.png")
            s = await st(pg); b = await pg.evaluate("(r => [r.left, r.top, r.right, r.bottom])(document.querySelector('#anchorBar').getBoundingClientRect())"); check(f"anchor_{k}_covers_no_button", not any(hit(b, x) for x in [s["temps"], s["curs"], s["difBox"], *[t["b"] for t in s["tools"]]]), [b, s["temps"], s["difBox"], [t["b"] for t in s["tools"]]])
            await day(pg, 'cur', 'Sun'); check(f"anchor_{k}_in_reach_over_a_shelf", await pg.evaluate(reach))
            await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(300)
            await still_boxes(pg, "#anchorBar", "#anBigger", "#anStop", "#anStatus", "#optPanel")
            check(f"anchor_{k}_in_reach_with_the_panel_open", await pg.evaluate(reach)); await pg.screenshot(path=f"{OUT}/anchor-{k}-panel.png")
            await pg.evaluate("document.querySelector('#optClose').click()"); await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", AT); await pg.wait_for_timeout(500)
            await still_boxes(pg, "#anchorBar", "#anBigger", "#anStop", "#anStatus", "#readout")
            check(f"anchor_{k}_in_reach_with_a_spot_open", await pg.evaluate(reach)); await pg.screenshot(path=f"{OUT}/anchor-{k}-spot.png"); check(f"spot_{k}_position_clear_of_the_depth", await pg.evaluate("document.querySelector('#rdName .sh').getBoundingClientRect().bottom <= document.querySelector('.rdsub').getBoundingClientRect().top + 2")); await close(ctx, f"anchor_{k}", errs)

        async def route(k):
            ctx, pg, errs = await page(vp=SIZES[k]); await pg.click("#btnLayers"); await press(pg, "#btnRuler", 500); s = await st(pg); top = s["top"][3]
            check(f"route_{k}_map_buttons_stay_on_screen", all(t["b"][1] >= top - 1 and t["b"][3] <= s["H"] for t in s["tools"]), [top, s["tools"]])
            await pg.click("#btnLayers"); s = await st(pg, 500); rb = await pg.evaluate("(r => [r.left, r.top, r.right, r.bottom])(document.querySelector('#routebar').getBoundingClientRect())"); await pg.screenshot(path=f"{OUT}/route-{k}.png")
            check(f"route_{k}_layers_still_opens_clear_of_the_route", s["opt"] and not hit(s["opt"], rb) and s["opt"][1] >= top - 1, [s["opt"], rb, top]); await close(ctx, f"route_{k}", errs)

        async def review():
            NOHIST = lambda f: {}
            ctx, pg, errs = await page(files={"now": None}, init="{ let h; Object.defineProperty(window, 'sfcHomeStart', { set(f) { h = f; }, get() { return h && (A => { window.homeA = A; return h(A); }); } }); }"); t0 = await pg.evaluate("([a, o]) => homeA.temp(a, o)", COOLER); await day(pg, 'temps', 'Mon'); check("home_and_the_log_never_take_a_past_day_for_today", await pg.evaluate("([a, o]) => homeA.temp(a, o)", COOLER) == t0 and (await pg.evaluate(read, COOLER))["t"] != round(t0, 2), t0); await close(ctx, "past_home", errs)
            ctx, pg, errs = await page(state={"cur": "day", "wxCur": True}); await unfold(pg); s = await st(pg); a = s["cDay"]["t"]; await pg.click("#modes [data-mode=wind]"); s = await st(pg, 700); check("the_24_hour_average_says_so_in_wind_too", "24 h avg" in a and "24 h avg" in s["cDay"]["t"], [a, s["cDay"]]); await close(ctx, "avg", errs)
            for n, heads in (("some", ["A test warning about the data."]), ("none", [])):
                def f(d, heads=heads): d["heads"] = heads; return d
                ctx, pg, errs = await page(files={"app": f}); r = await pg.evaluate("[!!document.querySelector('#stamp .ic'), document.querySelector('#stamp').getAttribute('aria-label')]"); check(f"a_data_warning_marks_the_label_{n}", r[0] == bool(heads) and ("heads-up" in r[1]) == bool(heads), r)
                if heads: await day(pg, 'temps', 'Mon'); check("and_on_a_past_day", await pg.evaluate("!!document.querySelector('#stamp .ic')"))
                await close(ctx, f"heads_{n}", errs)
            ctx, pg, errs = await page(state={"wxTemps": True}); await pg.evaluate("document.querySelector('#ovSel [data-ov=none], #overlay [data-ov=none], [data-ov=none]').click()"); await pg.click("#modes [data-mode=wind]"); s = await st(pg, 700); lay = await pg.evaluate("sfcT.layers.on()")
            check("wind_keeps_its_colors_when_the_water_was_set_to_none", (s["tBtn"]["on"] and "water" in lay and "Water temp" in s["key"]) or (not s["tBtn"]["on"] and "Wind" in s["key"]), [s["tBtn"], lay, s["key"]])
            s = await press(pg, "#btnTemps", 600); check("and_one_tap_changes_it", (await pg.evaluate("sfcT.layers.on()")).count("water") == (1 if s["tBtn"]["on"] else 0) and s["tBtn"]["on"] != (("water" in lay)), [s["tBtn"], lay]); await close(ctx, "none", errs)
            ctx, pg, errs = await page(state={"mode": "wind"}); await pg.wait_for_timeout(600); t = await pg.evaluate("(t => { sfcT.layers.windAt(t); return t; })(Date.now() + 20 * 36e5)"); s = await st(pg, 600); check("a_plans_wind_morning_opens_on_the_wind_view_too", not s["opt"] and "Sat" in await pg.inner_text("#btnFc"), [s["opt"], await pg.inner_text("#btnFc")]); await close(ctx, "plan_wind", errs)
            # a new build while a past day or its shelf is up
            new = {"on": False}
            def later(d):
                if new["on"]: d["built"] = "2026-12-11T20:10Z"
                return d
            ctx, pg, errs = await page(files={"app": later}); s0 = await st(pg); await day(pg, 'temps', 'Mon'); new["on"] = True; await pg.route("**/data/currents.json", lambda r: r.fulfill(status=503, body=''))
            await pg.evaluate("document.querySelector('[data-refresh]').click()"); await until(pg, "document.querySelector('#tempsDay').innerText.includes('Dec 9')"); s = await st(pg, 2500); check("a_new_build_brings_latest_and_its_tags_back", s["tags"] == s0["tags"] > 0 and s["tDay"]["t"].startswith("Best guess Dec 9"), [s0["tags"], s["tags"], s["tDay"]])
            s = await day(pg, 'temps', 'Mon'); check("and_a_past_day_can_be_picked_right_after", s["tDay"]["t"].startswith("Best guess Dec 7"), s["tDay"]); await close(ctx, "new_build", errs)
            for n, f in (("empty", lambda f: {}), ("bad_day", lambda f: {**f, "days": [{**d, "day": '"><img src=x>'} for d in f["days"]]})):
                ctx, pg, errs = await page(files={"temp-loop/main/index": f}); s = await press(pg, "#tempsDay", 900); check(f"a_{n}_list_of_days_leaves_only_latest", [x["t"] for x in s["days"]] == ["Latest Dec 9"] and "available" in s["shelfText"], [s["days"], s["shelfText"]]); await close(ctx, f"hist_{n}", errs)
            # the rest of today is one step from Now
            ctx, pg, errs = await page(state={"cur": "now"}); s = await press(pg, "#curDay", 1200); check("the_hour_row_starts_at_now", s["hour"] == "Now" and s["hours"][0]["off"] and not s["hours"][1]["off"], [s["hour"], s["hours"]])
            s = await press(pg, "#wbShelf .hr button:last-child"); r = await pg.evaluate(read, AT)
            if await pg.evaluate("sfcT.hourBars.on()"):
                check("later_today_is_the_forecast_and_says_so", s["hour"] == "1 PM" and s["notes"] == "Current forecast, Fri 1 PM" and s["cDay"]["t"].startswith("Fri 1 PM") and r["cur"]["kind"] == "fc", [s["hour"], s["notes"], s["cDay"], r])
            else:
                check("later_today_is_the_forecast_and_says_so", s["hour"] == "2 PM" and s["notes"] == "Current forecast, Fri 2 PM" and s["cDay"]["t"].startswith("Fri 2 PM") and r["cur"]["kind"] == "fc", [s["hour"], s["notes"], s["cDay"], r])
            s = await press(pg, "#wbShelf .hr button:first-child"); check("and_back_to_now", s["hour"] == "Now" and s["notes"] == "" and s["shelf"], [s["hour"], s["notes"]])
            await day(pg, 'cur', 'Thu'); await pg.evaluate("document.querySelector('#curMode [data-cur=now]').click()"); s = await st(pg); check("now_in_all_layers_means_now", s["cDay"]["t"].startswith("Now") and s["notes"] == "", [s["cDay"], s["notes"]])
            await pg.evaluate("document.querySelector('#wbShelf').hidden && document.querySelector('#curDay').click()"); await pg.wait_for_timeout(300); await pg.clock.set_fixed_time(FIX + 13 * H); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg); check("an_open_shelf_turns_with_the_day", "No radar" in s["shelfText"] and "Fri Dec 11" in s["shelfText"], s["shelfText"]); await close(ctx, "today", errs)
            ctx, pg, errs = await page(vp=(1280, 800)); await unfold(pg); await pg.focus("#tempsDay"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(900); check("opening_a_shelf_moves_the_keyboard_into_it", await pg.evaluate("document.querySelector('#wbShelf').contains(document.activeElement)")); await close(ctx, "focus", errs)

        async def review2():
            # after midnight the newest radar is still yesterday's, and says so; with none left it says that
            def late(d):
                for g in d["grids"]:
                    if "nowEnd" in g: g["nowEnd"] = g["dayEnd"] = "2026-12-12T05:00Z"
                return d
            ctx, pg, errs = await page(state={"cur": "now"}, files={"currents": late}, fix=FIX + 12 * H + 25 * H / 60); s = await press(pg, "#curDay", 1200)
            check("after_midnight_the_radars_own_day", s["cDay"]["t"].startswith("Latest Dec 11") and "Latest Dec 11" in s["shelfText"] and "Dec 12" not in s["cDay"]["t"], [s["cDay"], s["shelfText"]]); await close(ctx, "midnight", errs)
            ctx, pg, errs = await page(state={"cur": "now"}, files={"currents": late}, fix=FIX + 18 * H); await unfold(pg); s = await st(pg); check("no_usable_radar_says_so_on_the_button", s["cDay"]["t"].startswith("Now No radar"), s["cDay"]); await close(ctx, "no_radar", errs)
            # a weather warning and a data warning together: both show
            def heads(d): d["heads"] = ["A test warning about the data."]; return d
            gale = [{"type": "Feature", "properties": {"event": "Gale Warning", "headline": "Gale Warning", "severity": "Severe", "onset": "2026-12-11T18:00:00Z", "effective": "2026-12-11T18:00:00Z", "ends": "2026-12-12T18:00:00Z", "expires": "2026-12-12T06:00:00Z", "sent": "2026-12-11T18:00:00Z", "id": "g1", "description": "Winds.", "geocode": {"UGC": ["PZZ750", "PZZ775", "PZZ740", "PZZ745", "PZZ655", "PZZ670", "PZZ673", "PZZ676"]}}}]
            ctx, pg, errs = await page(files={"app": heads}, alerts=gale); await until(pg, "/Gale/.test(document.querySelector('#stamp').textContent)", timeout=9000)
            r = await pg.evaluate("[document.querySelectorAll('#stamp .ic').length, document.querySelector('#stamp').getAttribute('aria-label')]"); check("a_gale_and_a_data_warning_both_mark_the_label", r[0] == 2 and "Gale" in r[1] and "heads-up" in r[1], r); await pg.screenshot(path=f"{OUT}/gale-and-data.png"); await close(ctx, "gale_heads", errs)
            # a spot opened while a route is up: Layers steps aside, and the route bar doesn't cover the spot
            for k, vp in {**{k: SIZES[k] for k in ("320", "390", "side", "side_small", "wide")}, "side_large": (932, 430), "wide_short": (1280, 600)}.items():
                ctx, pg, errs = await page(vp=vp); await pg.click("#btnLayers"); await press(pg, "#btnRuler", 500); await pg.click("#btnLayers"); await pg.wait_for_timeout(300)
                await still_boxes(pg, "#optPanel", "#routebar")
                await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", AT); await pg.wait_for_timeout(600)
                await still_boxes(pg, "#routebar", "#readout", "#top")
                s = await pg.evaluate(STATE); await pg.screenshot(path=f"{OUT}/route-spot-{k}.png")
                rb, ro = await pg.evaluate("['#routebar', '#readout'].map(q => (r => [r.left, r.top, r.right, r.bottom])(document.querySelector(q).getBoundingClientRect()))"); check(f"route_{k}_a_spot_closes_layers", not s["opt"], s["opt"]); check(f"route_{k}_spot_and_route_side_by_side_or_stacked", not hit(rb, ro) and ro[1] >= s["top"][3] - 1 and rb[1] >= 0 and rb[2] <= s["W"] and rb[3] <= s["H"], [rb, ro, s["top"]]); 
                await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(500)
                await still_boxes(pg, "#readout .x", "#top")
                r = await pg.evaluate("(() => { const b = document.querySelector('#readout .x').getBoundingClientRect(), e = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2), t = document.querySelector('#top').getBoundingClientRect().bottom; return [b.top, t, !!e && !!e.closest('#readout .x')]; })()"); check(f"route_{k}_everything_open_the_close_stays_in_reach", r[2] and r[0] >= r[1] - 1, r); await close(ctx, f"route_spot_{k}", errs)
            # the anchor bar while a route and Layers are up, and while going somewhere
            for k in ("390", "side", "side_small"):
                ctx, pg, errs = await page(vp=SIZES[k]); await pg.evaluate("(b => { b.hidden = false; document.body.classList.add('anchored'); document.querySelector('#anStatus').textContent = 'Holding: 112 ft from the anchor, 150 ft circle'; })(document.querySelector('#anchorBar'))")
                await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(400)
                await still_boxes(pg, "#routebar")
                await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(400)
                await still_boxes(pg, "#anchorBar", "#anBigger", "#anStop", "#anStatus", "#optPanel")
                reach = "(() => ['#anBigger', '#anStop', '#anStatus'].map(q => { const r = document.querySelector(q).getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && !!e.closest('#anchorBar') && r.top >= 0 && r.bottom <= innerHeight; }).every(Boolean))()"
                check(f"anchor_{k}_in_reach_with_a_route_and_layers", await pg.evaluate(reach)); await pg.evaluate("document.querySelector('#optClose').click(); document.querySelector('#btnRuler').click(); document.body.classList.add('navdash')"); await pg.wait_for_timeout(400)
                await still_boxes(pg, "#anchorBar", "#low")
                r = await pg.evaluate("[document.querySelector('#anchorBar').getBoundingClientRect().bottom, document.querySelector('#low').getBoundingClientRect().top]"); check(f"anchor_{k}_stays_off_the_credits_on_the_way", r[0] <= r[1], r); await close(ctx, f"anchor2_{k}", errs)
            # a slow file never overrides a newer choice
            ctx, pg, errs = await page(state={"cur": "now"}); gate = asyncio.Event()
            async def slow(route): await gate.wait(); await route.continue_()
            await pg.route("**/data/pastcur.json", slow); await unfold(pg); await pg.click("#tempsDay"); await until(pg, "document.querySelectorAll('#wbShelf .dayRow button').length > 1", timeout=9000); await pg.click("#wbShelf .dayRow button:has-text('Mon')"); await pg.wait_for_timeout(400)
            await pg.evaluate("document.querySelector('#curMode [data-cur=now]').click()"); gate.set(); s = await st(pg, 1200); check("a_slow_file_never_overrides_a_newer_choice", s["cDay"]["t"].startswith("Now"), s["cDay"]); await close(ctx, "slow", errs)
            # an hour tapped while the days load only sharpens the day just picked; the last map picked in the panel wins
            def d10(d): d["stats"]["fromSharp"] = "2026-12-10"; return d
            ctx, pg, errs = await page(state={"cur": "now"}, files={"app": d10}); g2 = asyncio.Event()
            async def slow2(route): await g2.wait(); await route.continue_()
            await pg.route("**/temp-loop/main/index.json", slow2); await day(pg, 'cur', 'Wed'); await pg.click("#wbShelf .hr button:last-child"); r0 = await pg.inner_text("#curDay"); g2.set(); s = await st(pg, 1200); check("an_hour_tapped_while_loading_is_kept", s["cDay"]["t"].startswith("Wed") and r0.split()[1] in s["cDay"]["t"] and s["tDay"]["t"].startswith("Best guess Dec 9") and not s["dif"], [r0, s["cDay"], s["tDay"], s["dif"]]); await close(ctx, "slow2", errs)
            ctx, pg, errs = await page(); g3 = asyncio.Event()
            async def slow3(route): await g3.wait(); await route.continue_()
            await pg.route("**/temp-loop/main/2026-12-07.*", slow3); await day(pg, 'temps', 'Mon'); await pg.click("#wbShelf .dayRow button:has-text('Latest')"); g3.set(); s = await st(pg, 1200); check("latest_tapped_last_wins", "Temps Dec 9" in s["stamp"] and [x["t"] for x in s["days"] if x["on"]] == ["Latest Dec 9"], [s["stamp"], s["days"]]); await close(ctx, "slow3", errs)
            def split(d):
                for g in d["grids"]:
                    if "nowEnd" in g: g["nowEnd"] = g["dayEnd"] = "2026-12-12T03:00Z" if g["name"] == "2 km" else "2026-12-12T08:00Z"
                return d
            ctx, pg, errs = await page(state={"cur": "now"}, files={"currents": split}, fix=FIX + 12 * H + 25 * H / 60); await unfold(pg); s = await st(pg); check("two_radars_two_days_the_older_day_is_named", s["cDay"]["t"].startswith("Latest Dec 11"), s["cDay"]); await close(ctx, "split", errs)
            # a day that can't be read says so and leaves the map as it was; the other days still open
            ctx, pg, errs = await page(); await pg.route("**/temp-loop/main/2026-12-07.*", lambda r: r.fulfill(status=200, content_type='application/json', body='{"v":1,"temp":"t8:AAAA"}')); s = await day(pg, 'temps', 'Mon'); s = await st(pg, 600)
            check("a_damaged_day_says_so_and_the_map_stays", "Dec 7 couldn’t be loaded" in s["shelfText"] and s["tDay"]["t"].startswith("Best guess Dec 9") and "Temps Dec 9" in s["stamp"], [s["shelfText"], s["tDay"], s["stamp"]]); s = await day(pg, 'temps', 'Tue'); check("and_the_day_beside_it_opens", s["tDay"]["t"].startswith("Best guess Dec 8") and "couldn’t" not in s["shelfText"], [s["tDay"], s["shelfText"]]); await close(ctx, "cut", errs)
            # what the shelf calls the arrows when they aren't the latest radar
            for n, sta, want in (("depth", {"cur": "now", "curDepth": 50}, "Now: 50 ft model"), ("average", {"cur": "day"}, "24 h avg")):
                ctx, pg, errs = await page(state=sta); s = await press(pg, "#curDay", 1200); check(f"the_shelf_names_the_{n}", want in s["shelfText"] and s["hour"] != ("Now" if n == "average" else ""), [s["shelfText"], s["hour"]]); await close(ctx, f"names_{n}", errs)
            ctx, pg, errs = await page(); await pg.evaluate("sfcT.layers.day(0)"); await pg.wait_for_timeout(700); s = await press(pg, "#tempsDay", 900); d = [x["t"].split()[-1] for x in s["days"]][:-1]; check("the_days_stand_in_order", len(d) == 6 and d == sorted(d, key=int), s["days"]); await close(ctx, "order", errs)
            ctx, pg, errs = await page(vp=(1280, 800), state={"cur": "now"}); await press(pg, "#curDay", 1200); await pg.focus("#wbShelf .hr button:last-child"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(300); await pg.focus("#wbShelf .hr button:first-child"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(300)
            check("back_at_now_the_keyboard_stays_in_the_row", await pg.evaluate("!!document.activeElement.dataset.hr")); await close(ctx, "focus2", errs)
            ctx, pg, errs = await page(state={"cross": True}); r = await pg.evaluate("(() => { const b = document.querySelector('#hud button'), r = b.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.bottom - 43); return [r.height, e === b || b.contains(e)]; })()"); check("the_crosshairs_close_is_44_tall", r[0] >= 44 or r[1], r); await close(ctx, "hudx", errs)

        async def credits():
            for name, state, words in (("bottom", {"mode": "gray"}, ["NOAA"]), ("temps", {}, ["NOAA", "NASA"]), ("sat", {"mode": "sat"}, ["USGS"]), ("wind", {"mode": "wind"}, ["NOAA", "NWS"]), ("both", {"cur": "now"}, ["NASA", "Scripps"])):
                ctx, pg, errs = await page(state=state); s = await st(pg); check(f"credits_{name}_name_the_sources_in_view", all(w in s["credits"] for w in words + ["not for navigation"]) and not s["cut"], [s["credits"], s["cut"]])
                s = await press(pg, "#crAll"); full = await pg.evaluate("sfcT.layers.credits()")
                check(f"credits_{name}_all_of_them_one_tap_away", len(full) > 0 and all(f in s["credCard"] for f in full), [full, s["credCard"]])
                await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); s = await st(pg); check(f"credits_{name}_close", not s["credCard"] and not s["read"], s["credCard"]); await close(ctx, f"credits_{name}", errs)
            ctx, pg, errs = await page(vp=(320, 568), state={"mode": "sat", "cur": "now"}); await pg.click("#btnTemps"); s = await st(pg, 500)
            check("credits_never_cut_the_warning", "not for navigation" in s["credits"] and not s["cut"], [s["credits"], s["cut"]]); await close(ctx, "credits_small", errs)
            ctx, pg, errs = await page(init="window.SFC_TEST_ESRI = 'k';", state={"mode": "sat"}); await pg.evaluate("sfcT.layers.esri && sfcT.layers.esri()"); s = await st(pg); check("credits_keep_words_a_license_requires", "Powered by Esri" in s["credits"], s["credits"]); await ctx.close()

        async def scale():
            ctx, pg, errs = await page()
            for z in (8, 11, 14):
                await pg.evaluate("z => void sfcT.map.setView([32.95, -117.75], z, { animate: false })", z); s = await st(pg, 300)
                nm = await pg.evaluate("w => { const m = sfcT.map, y = innerHeight / 2, r = m.getContainer().getBoundingClientRect(), a = m.containerPointToLatLng([0, y - r.top]), b = m.containerPointToLatLng([w, y - r.top]); return m.distance(a, b) / 1852; }", s["scaleBox"][2] - s["scaleBox"][0])
                check(f"scale_is_true_at_{z}", abs(nm - float(s["scale"].split()[0])) / nm < .05, [s["scale"], nm])
            await close(ctx, "scale", errs)

        async def looks(k):
            ctx, pg, errs = await page(state={**LOOKS[k], "cur": "now", "cross": True}); low = await pg.evaluate(CONTRAST); check(f"{k}_map_words_readable", not low, low)
            await day(pg, 'cur', 'Sun'); await pg.screenshot(path=f"{OUT}/look-{k}.png"); low = await pg.evaluate(CONTRAST); check(f"{k}_shelf_readable", not low, low)
            await pg.click("#btnLayers"); await pg.wait_for_timeout(400); await pg.screenshot(path=f"{OUT}/look-{k}-options.png"); low = await pg.evaluate(CONTRAST); check(f"{k}_panel_readable", not low, low); await close(ctx, f"look_{k}", errs)

        async def keys():
            ctx, pg, errs = await page(vp=(1280, 800)); await unfold(pg); await pg.focus("#tempsDay"); await pg.keyboard.press("Enter"); s = await st(pg, 800)
            check("keyboard_opens_the_shelf_and_says_so", s["shelf"] and await pg.evaluate("document.querySelector('#tempsDay').getAttribute('aria-expanded')") == "true")
            await pg.keyboard.press("Escape"); s = await st(pg); check("escape_closes_it_and_returns", not s["shelf"] and await pg.evaluate("document.activeElement.id") == "tempsDay", None)
            await pg.focus("#btnLayers"); await pg.keyboard.press("Enter"); s = await st(pg); check("keyboard_opens_the_panel", bool(s["opt"]) and await pg.evaluate("document.querySelector('#optPanel').contains(document.activeElement)"))
            await pg.keyboard.press("Escape"); s = await st(pg); check("escape_closes_the_panel", not s["opt"] and await pg.evaluate("document.activeElement.id") == "btnLayers"); await close(ctx, "keys", errs)

        jobs = {**{f"size_{k}": (lambda k=k: sizes(k)) for k in SIZES}, "temps": temps, "navy": navy, "currents": currents, "together": together, "wind": wind, "windpaint": windpaint, "options": options, "review": review, "review2": review2, **{f"anchor_{k}": (lambda k=k: anchor(k)) for k in ("320", "390", "side", "side_small")}, **{f"route_{k}": (lambda k=k: route(k)) for k in ("320", "390", "side", "side_small")}, "credits": credits, "scale": scale, **{f"look_{k}": (lambda k=k: looks(k)) for k in LOOKS}, "keys": keys}
        gate = asyncio.Semaphore(3)
        async def run(n, f):
            async with gate:
                try: await f()
                except Exception as e: check(f"{n}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs.items() if not only or any(n == o or n.startswith(o) for o in only.split(','))])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); print("ALL PASS" if not fails else "FAILED"); sys.exit(bool(fails))
asyncio.run(main())
