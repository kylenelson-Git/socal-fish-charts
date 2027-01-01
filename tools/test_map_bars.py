"""The map's bars (spec: "The map's bars: the requirement"; Kyle, Dec 25, 2026: the views' bar "longer and thinner", the prediction bar "only ... if the user is
wanting to look at predictions", "a better layout to find the bottom filters"; Kyle picked "A: one small Forecast button").
The views stand in one long thin row. The forecast's hours and the day pickers are folded behind one Forecast button, which carries the time whenever the map
shows any time but now. Bottom, tapped again, opens one tray with its five styles and eight switches.
    python3 tools/run_gate.py --only test_map_bars.py   (one part: python3 tools/test_map_bars.py URL s_tray)"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('BAR_SHOTS', '/tmp/bar-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "pad": (744, 1133), "pad_side": (1024, 768), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
A, T = (33.4445, -117.6990), (33.4115, -117.692)   # off Dana Point, about 2 nm apart
GPS = """(() => { let ok = null, last = null; const g = { watchPosition(a) { ok = a; if (last) setTimeout(() => ok && ok(last), 0); return 7; }, clearWatch() { ok = null; }, getCurrentPosition(a) { if (last) setTimeout(() => a(last), 0); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 5, heading = 170) => { last = { coords: { latitude: lat, longitude: lon, accuracy: 6, speed, heading }, timestamp: Date.now() }; if (ok) ok(last); }; })();"""
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', B = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v * 10) / 10); }, box = s => { const e = $(s); return vis(e) ? B(e) : null; };
  const txt = s => { const e = $(s); return vis(e) ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }, wide = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width; };
  const top = (x, y, e) => { const h = document.elementFromPoint(x, y); return !!h && (h === e || e.contains(h)); }, S = sfcT.layers.S;
  const btn = e => { const b = e.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2; let up = 0, down = 0; while (up < 40 && top(x, y - up - 1, e)) up++; while (down < 40 && top(x, y + down + 1, e)) down++;
    const ink = [...e.children].filter(c => vis(c)).map(c => c.getBoundingClientRect()), l = Math.min(...ink.map(r => r.left), b.left), r = Math.max(...ink.map(q => q.right), b.right);
    return { t: e.innerText.replace(/\\s+/g, ' ').trim() || e.getAttribute('aria-label'), id: e.id || e.dataset.mode || e.dataset.tone || e.dataset.opt, on: e.classList.contains('on') || e.getAttribute('aria-pressed') === 'true', b: B(e), tall: up + down + 1, ok: top(x, y, e), cut: wide(e) > b.width + 1 || r - l > b.width + 1 }; };
  const list = s => [...document.querySelectorAll(s)].filter(vis).map(btn), m = [...document.querySelectorAll('#modes button')].find(e => e.classList.contains('on'));
  return { W: innerWidth, H: innerHeight, cls: document.body.className, over: document.documentElement.scrollWidth > innerWidth, mode: S.mode, under: S.under, tone: S.tone, views: box('#views'), tabs: list('#modes button'), arrow: m ? getComputedStyle(m, '::after').content : '', open: m ? m.getAttribute('aria-expanded') : null, key: txt('#legend'), keyBox: box('#legend'), stamp: box('#stamp'), home: box('#brandHome'),
    row: list('#waterBtns button'), fc: txt('#btnFc'), fcOpen: $('#btnFc') && $('#btnFc').getAttribute('aria-expanded'), fcAway: !!$('#btnFc') && $('#btnFc').classList.contains('away'), now: box('#fcNow'), days: list('#fcRow button'), dayRow: box('#fcRow'), temps: box('#tempsDay'), cur: box('#curDay'), shelf: box('#wbShelf'), dif: txt('#difDays'), difBox: box('#difDays'), scale: box('#scaleNm'),
    wx: box('#wxBar'), wxText: txt('#wxLabel'), wxNow: box('#wxNow'), wxLbl: $('#wxLabel').textContent, playing: /Pause/.test($('#wxPlay').getAttribute('aria-label')), low: box('#low'), tools: list('#tools button'), opt: box('#optPanel'), read: box('#readout'), nav: box('#navbar'), dash: box('#navDash'), anchor: box('#anchorBar'),
    tray: $('#views').contains($('#botBar')) ? box('#botBar') : null, inLayers: $('#optPanel').contains($('#botBar')) ? box('#botBar') : null, picks: list('#botBar button'), focus: document.activeElement ? document.activeElement.id || document.activeElement.dataset.mode || '' : '', cur0: S.cur, bands: S.dBand, high: S.high }; })()"""
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .9) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#waterBtns *, #fcRow *, #botBar *, #modes *, #views h6')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.innerText.slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5); })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
# how many of Bottom's pictures stand on each line: Relief, 3-D, Blue, Depths, Sharp, Gray
TILES = "(() => { const n = {}; for (const b of document.querySelectorAll('#botStyle button')) { const y = Math.round(b.getBoundingClientRect().top); n[y] = (n[y] || 0) + 1; } return Object.keys(n).sort((a, b) => a - b).map(y => n[y]); })()"
def clash(s, keys=("views", "stamp", "home", "scale", "difBox", "shelf", "dayRow", "low", "tray")):
    parts = {k: s[k] for k in keys if s[k]}; parts.update({"row:" + b["id"]: b["b"] for b in s["row"]}); parts.update({"tool:" + b["id"]: b["b"] for b in s["tools"]}); n = list(parts)
    if s["tray"]: parts.pop("views", None); n = [k for k in n if k != "views"]
    return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b])] + [k for k, b in parts.items() if b[0] < 0 or b[2] > s["W"] or b[1] < 0 or b[3] > s["H"]]
STYLES = ["relief", "color", "bands", "sharp", "gray"]
SWITCHES = ["lBtype", "lFit", "dShallow", "dBand", "lHigh", "lSteep", "dHard", "lStruct"]

async def until(pg, js, timeout=20000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return True
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), init="", at=0, files=None, **state):   # at: hours after FIX; files: {name: function(json) -> json, or None for a missing file}
            touch = vp[0] != 1280
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(GPS + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); "
                + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'under': 'gray', 'speed': 20, 'screen': 'day', **state}))}); }}" + init)
            pg = await ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX + datetime.timedelta(hours=at))
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for name, f in (files or {}).items():
                def giver(f):
                    async def give(r):
                        if f is None: return await r.fulfill(status=404, body='')
                        a = await r.fetch(); await r.fulfill(status=200, content_type='application/json', body=json.dumps(f(await a.json())))
                    return give
                await pg.route(f"**/data/{name}.json*", giver(f))
            await start(pg); return ctx, pg
        async def start(pg):
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "sfcT.wind ? !!sfcT.wind() : true"); await until(pg, "sfcT.layers.ready()"); await pg.wait_for_timeout(400)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def st(pg, ms=300): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=350): await patient.click(pg, sel, 5000); return await st(pg, ms)
        async def hour(pg, i): await pg.evaluate("i => { const e = document.querySelector('#wxSlider'); e.value = i; e.dispatchEvent(new Event('input', { bubbles: true })); }", i); return await st(pg)
        async def shot(pg, name): await pg.evaluate("document.querySelector('#toast').hidden = true"); await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, pg, name): check(f"{name}_no_page_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_views():   # 1. longer and thinner
            async def views(pg):
                await pg.wait_for_timeout(300)
                await still_boxes(pg, "#views", "#modes", "#legend")
                return await pg.evaluate(STATE)

            for k in ("320", "375", "390", "430", "pad", "pad_side", "wide"):
                ctx, pg = await page(SIZES[k]); s = await views(pg); v = s["views"]; w = v[2] - v[0]; await shot(pg, f"{k}-views")
                check(f"1_{k}_edge_to_edge_or_560", abs(w - min(560, s["W"] - 16)) <= 1 and (v[0] == 8 or s["W"] >= 900), v); check(f"1_{k}_thin", v[3] - v[1] <= 55, v[3] - v[1])
                check(f"1_{k}_every_view_takes_a_44_point_tap", len(s["tabs"]) == 4 and all(t["ok"] and t["tall"] >= 44 for t in s["tabs"]), [(t["id"], t["tall"]) for t in s["tabs"]]); check(f"1_{k}_no_word_cut", not any(t["cut"] for t in s["tabs"]) and not s["over"], [t["id"] for t in s["tabs"] if t["cut"]])
                check(f"1_{k}_the_view_thats_on_has_an_arrow", "▾" in s["arrow"], s["arrow"]); check(f"1_{k}_nothing_overlaps", not clash(s), clash(s))
                tap = await pg.evaluate("(() => { const b = document.querySelector('.keystrip').getBoundingClientRect(), e = document.elementFromPoint(b.left + 30, b.bottom - 2); return !!e && !!e.closest('#legend'); })()"); check(f"1_{k}_the_key_still_opens", tap); await close(ctx, pg, f"1_{k}")
            for look, seed in LOOKS.items():
                for k in ("320", "390"):
                    ctx, pg = await page(SIZES[k], **seed); s = await views(pg); check(f"1_{look}_{k}_thin_and_whole", s["views"][3] - s["views"][1] <= 55 and not any(t["cut"] for t in s["tabs"]), [s["views"], [t["id"] for t in s["tabs"] if t["cut"]]]); low = await pg.evaluate(CONTRAST); check(f"1_{look}_{k}_readable", not low, low); await shot(pg, f"{k}-{look}-views"); await ctx.close()
            ctx, pg = await page(SIZES["320"]); await pg.add_style_tag(content="#modes, #modes *, #waterBtns, #waterBtns * { font-family: 'DejaVu Sans' !important; }"); s = await views(pg); check("1_wider_letters_still_fit", not any(t["cut"] for t in s["tabs"] + s["row"]) and not clash(s), [[t["id"] for t in s["tabs"] + s["row"] if t["cut"]], clash(s)]); await ctx.close()
            for k in ("side", "side_small"):
                ctx, pg = await page(SIZES[k], mode="gray"); s = await views(pg); check(f"1_{k}_held_sideways_as_before", s["views"][2] - s["views"][0] < 400 and all(t["tall"] >= 44 for t in s["tabs"]) and not clash(s), [s["views"], clash(s)])
                s = await press(pg, "#modes [data-mode=gray]"); check(f"1_{k}_bottom_again_opens_layers", s["opt"] and s["inLayers"] and not s["tray"], [s["opt"], s["tray"]]); await close(ctx, pg, f"1_{k}")

        async def s_fold():   # 2. folded until it's asked for
            for k in ("320", "375", "390", "pad", "side", "side_small", "wide"):
                ctx, pg = await page(SIZES[k], cur="now"); s = await st(pg); await shot(pg, f"{k}-folded")
                check(f"2_{k}_folded_at_the_start", s["fc"] == "Now ▴ Forecast" and s["fcOpen"] == "false" and not s["temps"] and not s["cur"] and not s["wx"] and not s["now"], [s["fc"], s["temps"], s["cur"], s["wx"]])
                check(f"2_{k}_the_buttons_fit", [x["id"] for x in s["row"]] == ["btnTemps", "btnCur", "btnFc"] and all(x["ok"] and x["tall"] >= 44 and not x["cut"] for x in s["row"]) and not clash(s), [s["row"], clash(s)])
                o = await press(pg, "#btnFc"); await shot(pg, f"{k}-open"); check(f"2_{k}_a_tap_opens_the_days", o["fc"] == "Close ▾ Forecast" and o["fcOpen"] == "true" and o["temps"] and o["cur"] and not o["wx"] and not clash(o), [o["fc"], o["temps"], o["cur"], clash(o)]); check(f"2_{k}_the_days_take_a_tap", all(x["ok"] and x["tall"] >= 44 and not x["cut"] for x in o["days"]), o["days"])
                check(f"2_{k}_and_nothing_moves_under_the_finger", [x["b"][:2] for x in o["row"]] == [x["b"][:2] for x in s["row"]], [[x["b"] for x in o["row"]], [x["b"] for x in s["row"]]])
                d = await press(pg, "#curDay", 1500); await shot(pg, f"{k}-shelf"); check(f"2_{k}_the_shelf_of_days_fits", d["shelf"] and not clash(d), clash(d))
                s = await press(pg, "#btnFc"); check(f"2_{k}_and_folds_again", s["fc"] == "Now ▴ Forecast" and not s["temps"] and not s["cur"] and not s["shelf"], [s["fc"], s["temps"], s["shelf"]]); await close(ctx, pg, f"2_{k}")

        async def s_wind():   # 2. the wind's hours
            for k in ("320", "390", "side"):
                ctx, pg = await page(SIZES[k], cur="now"); s = await press(pg, "#modes [data-mode=wind]", 900); check(f"3_{k}_wind_opens_folded_at_now", s["mode"] == "wind" and not s["wx"] and s["fc"] == "Now ▴ Forecast", [s["wx"], s["fc"]])
                o = await press(pg, "#btnFc", 600); check(f"3_{k}_a_tap_shows_the_hours", o["wx"] and "now" in o["wxText"] and not clash(o), [o["wx"], o["wxText"], clash(o)]); await shot(pg, f"{k}-wind-open")
                h = await hour(pg, 8); n = h["wxText"].split(" · ")[0]; s = await press(pg, "#btnFc", 600); await shot(pg, f"{k}-wind-away"); check(f"3_{k}_folded_at_another_hour_the_button_says_it", not s["wx"] and s["fc"] == (f"{n} ▴" if k == "320" else f"{n} ▴ Forecast") and s["fcAway"] and s["now"] and not clash(s) and not any(x["cut"] for x in s["row"]), [n, s["fc"], s["now"], clash(s)])
                check(f"3_{k}_now_takes_a_44_point_tap", next((x["tall"] >= 44 and x["ok"] and x["b"][2] - x["b"][0] >= 40 for x in s["row"] if x["id"] == "fcNow"), False), s["row"])
                s = await press(pg, "#fcNow", 500); check(f"3_{k}_one_tap_back_to_now", s["fc"] == "Now ▴ Forecast" and not s["now"] and not s["fcAway"], s["fc"]); s = await press(pg, "#btnFc", 500); check(f"3_{k}_and_the_hours_agree", "now" in s["wxText"] and not s["wxNow"], s["wxText"]); await close(ctx, pg, f"3_{k}")
            ctx, pg = await page(); await press(pg, "#modes [data-mode=wind]", 900); await press(pg, "#btnFc", 500); s = await press(pg, "#wxPlay", 1900); s = await press(pg, "#btnFc", 300); t = s["fc"]; s = await st(pg, 2400); check("3_folding_stops_a_playing_forecast", s["fc"] == t and s["fcAway"], [t, s["fc"]]); s = await press(pg, "#btnFc", 400); check("3_opened_again_it_stands_still_at_that_hour", not s["playing"] and s["wxText"].split(" · ")[0] in t, [s["wxText"], t])
            await start(pg); s = await st(pg); check("3_folded_at_every_start", not s["wx"] and s["fcOpen"] == "false" and not s["fcAway"], [s["wx"], s["fc"]]); await close(ctx, pg, "3_play")

        async def s_other_times():   # 2. a day back, an hour ahead, two layers on two days
            ctx, pg = await page(cur="now"); await press(pg, "#btnFc"); await press(pg, "#curDay", 1500); s = await press(pg, "#wbShelf .fu button", 800); s = await press(pg, "#btnFc", 500); await shot(pg, "390-cur-ahead"); check("4_currents_ahead_are_named", s["fcAway"] and s["fc"].endswith("Forecast") and "Sat" in s["fc"] and s["now"], s["fc"]); check("4_two_days_are_flagged_folded_too", "Different days" in s["dif"] and not clash(s), [s["dif"], clash(s)])
            s = await press(pg, "#fcNow", 900); check("4_now_brings_both_back", not s["fcAway"] and s["fc"].startswith("Now") and not s["now"], [s["fc"], s["dif"]])
            await press(pg, "#btnFc"); await press(pg, "#tempsDay", 1500); s = await press(pg, "#wbShelf .dayRow button:has-text('Mon')", 1500); s = await press(pg, "#btnFc", 500); check("4_a_day_back_says_so", s["fcAway"] and s["fc"] == "Mon 1 PM ▴ Earlier", s["fc"]); s = await press(pg, "#btnCur", 500); check("4_and_for_the_temperatures_alone_its_date", s["fcAway"] and s["fc"] == "Dec 7 ▴ Earlier", s["fc"]); s = await press(pg, "#fcNow", 1500); check("4_and_one_tap_brings_today", s["fc"].startswith("Now ▴ Forecast"), s["fc"]); await close(ctx, pg, "4")
            ctx, pg = await page(mode="gray", temps=False); s = await press(pg, "#btnFc", 400); await shot(pg, "390-nothing-on"); check("4_nothing_on_offers_what_has_a_forecast", [x["t"] for x in s["days"]] == ["Wind and seas", "Currents"] and not clash(s), [s["days"], clash(s)])
            c = await press(pg, "#fcCur", 900); check("4_currents_from_there", c["cur0"] != "off" and c["cur"] and c["fcOpen"] == "true", [c["cur0"], c["cur"]]); await press(pg, "#btnCur", 500); w = await press(pg, "#fcWind", 1200); check("4_wind_from_there", w["mode"] == "wind" and w["wx"] and w["fcOpen"] == "true", [w["mode"], w["wx"]]); await close(ctx, pg, "4_none")

        async def s_still_named():   # 2. the hour is never unnamed: with Layers open, under Go To's big panel
            ctx, pg = await page(); await press(pg, "#modes [data-mode=wind]", 900); await press(pg, "#btnFc"); await hour(pg, 8); await press(pg, "#btnFc"); s = await press(pg, "#btnLayers", 500); check("5_layers_keeps_the_hour_named", s["opt"] and s["wx"] and "now" not in s["wxText"], [s["wx"], s["wxText"]]); s = await press(pg, "#optClose", 400); check("5_and_closed_it_folds_back", not s["wx"] and s["fcAway"], [s["wx"], s["fc"]])
            await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); s = await st(pg, 600)
            named = lambda s: bool(s["wx"] and s["wxNow"]) or s["fcAway"] and any(x["id"] == "btnFc" for x in s["row"]); check("5_go_to_keeps_it_named", s["nav"] and named(s), [s["fc"], s["wx"], s["row"]])
            s = await press(pg, "#navDashBtn", 600); check("5_and_so_does_its_other_panel", named(s), [s["dash"], s["wx"], s["row"]]); await shot(pg, "390-goto-away"); await close(ctx, pg, "5")

        async def s_tray():   # 3. Bottom's choices
            for k in ("320", "375", "390", "430", "pad", "pad_side", "wide"):
                ctx, pg = await page(SIZES[k]); s = await press(pg, "#modes [data-mode=gray]", 400); await shot(pg, f"{k}-tray"); ids = [x["id"] for x in s["picks"]]
                check(f"6_{k}_bottom_again_opens_the_tray_over_temps", s["tray"] and s["mode"] == "temps" and not s["opt"] and s["open"] == "true", [s["tray"], s["mode"], s["opt"], s["open"]])
                want = [i for i in STYLES + SWITCHES if i not in ("lFit", "obFit") or s["tone"] == "relief"]; got = [i for i in STYLES + SWITCHES if any(i == x["id"] or i == {"obFit": "lFit", "obShallow": "dShallow", "obBand": "dBand"}.get(x["id"]) for x in s["picks"])]
                check(f"6_{k}_every_choice_in_view", got == want and all(x["ok"] and x["tall"] >= 44 and not x["cut"] and x["b"][0] >= 0 and x["b"][2] <= s["W"] and x["b"][3] <= s["H"] for x in s["picks"]), [ids, [x for x in s["picks"] if not x["ok"] or x["tall"] < 44 or x["cut"]]]); check(f"6_{k}_under_the_bar_and_clear", s["tray"] and s["tray"][1] >= s["keyBox"][3] - 2 and not clash({**s, "tools": []}), [s["tray"], s["keyBox"], clash({**s, "tools": []})]); rows = await pg.evaluate(TILES); check(f"6_{k}_the_pictures_stand_in_even_rows", rows == ([3, 3] if k == "320" else [6]), rows); await close(ctx, pg, f"6_{k}")
            for look, seed in LOOKS.items():
                ctx, pg = await page(**seed); await press(pg, "#modes [data-mode=gray]", 400); await shot(pg, f"390-{look}-tray"); low = await pg.evaluate(CONTRAST); check(f"6_{look}_readable", not low, low); await ctx.close()
            ctx, pg = await page(); await press(pg, "#modes [data-mode=gray]"); s = await press(pg, "#botStyle [data-tone=sharp]", 600); check("7_two_taps_to_a_style_and_temps_steps_aside", s["mode"] == "gray" and s["tone"] == "sharp" and s["tray"], [s["mode"], s["tone"], s["tray"]])
            s = await press(pg, "#botOpts [data-opt=lHigh]", 400); check("7_a_switch_works_there", s["high"] is True and s["tray"], s["high"]); await pg.keyboard.press("Escape"); s = await st(pg); check("7_escape_closes_it_and_gives_the_keyboard_back", not s["tray"] and s["focus"] == "gray", [s["tray"], s["focus"]])
            s = await press(pg, "#btnTemps", 500); check("7_temps_comes_back_with_its_button", s["mode"] == "temps", s["mode"]); await press(pg, "#modes [data-mode=gray]"); s = await press(pg, "#botOpts [data-opt=dBand]", 500); check("7_a_switch_over_temps_steps_it_aside_too", s["mode"] == "gray" and s["bands"] is True, [s["mode"], s["bands"]])
            await pg.touchscreen.tap(200, 600); s = await st(pg, 700); check("7_a_touch_on_the_map_only_closes_it", not s["tray"] and not s["read"], [s["tray"], s["read"]]); await press(pg, "#modes [data-mode=gray]"); s = await press(pg, "#modes [data-mode=gray]"); check("7_a_third_tap_closes_it", not s["tray"] and s["mode"] == "gray", s["tray"])
            await press(pg, "#modes [data-mode=gray]"); s = await press(pg, "#btnLayers", 500); check("7_layers_has_them_too_one_at_a_time", s["opt"] and s["inLayers"] and not s["tray"], [s["opt"], s["inLayers"], s["tray"]]); await press(pg, "#optClose"); await press(pg, "#modes [data-mode=gray]"); s = await press(pg, "#modes [data-mode=chart]", 700); check("7_another_view_closes_it", not s["tray"] and s["under"] == "chart", [s["tray"], s["under"]])
            s = await press(pg, "#modes [data-mode=chart]", 400); check("7_the_other_views_choices_are_in_layers", s["opt"] and not s["tray"], s["opt"]); await press(pg, "#optClose"); await close(ctx, pg, "7")
            ctx, pg = await page(mode="gray", temps=False); await pg.evaluate("document.querySelector('#legend').click()"); await pg.wait_for_timeout(200); s = await press(pg, "#modes [data-mode=gray]"); check("7_the_open_key_gives_it_room", s["tray"] and s["tray"][3] < s["H"] - 80 and s["keyBox"][3] - s["keyBox"][1] < 40, [s["tray"], s["keyBox"]]); await pg.set_viewport_size({"width": 844, "height": 390}); s = await st(pg, 500); check("7_turned_sideways_it_goes", not s["tray"], s["tray"]); await close(ctx, pg, "7_key")
            ctx, pg = await page(); await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700); s = await press(pg, "#modes [data-mode=gray]"); check("7_it_closes_an_open_spot", s["tray"] and not s["read"], [s["tray"], s["read"]]); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(500); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); s = await st(pg, 700); check("7_and_a_spot_closes_it", s["read"] and not s["tray"], [s["read"], s["tray"]])
            await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); await press(pg, "#btnLayers", 500); s = await press(pg, "#btnTemps", 500) if False else await st(pg); check("7_in_go_to_the_views_are_in_layers_as_before", s["nav"] and s["opt"] and not s["tray"] and len(s["tabs"]) == 4 and all(t["tall"] >= 44 for t in s["tabs"]), [s["opt"], [(t["id"], t["tall"]) for t in s["tabs"]]]); await close(ctx, pg, "7_goto")

        async def s_review():   # what the fresh review found (Dec 25)
            src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web', 'app.js')).read(); names = re.findall(r"^(?:async )?function (\w+)\(", src, re.M); twice = sorted({n for n in names if names.count(n) > 1}); check("8_no_two_functions_share_a_name", not twice, twice)   # (the later one silently replaces the earlier: this took every current forecast away)
            tap = lambda pg: pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", (32.80, -117.45)); read = "document.querySelector('#readout').textContent"
            ctx, pg = await page(cur="now"); await tap(pg); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(500); t = await pg.evaluate(read)
            if await pg.evaluate("sfcT.hourBars.on()"):
                check("8_a_spot_has_its_current_forecast", "Forecast from the coastal radar, made from readings to" in t and "Today" in t, t[:900])
            else:
                check("8_a_spot_has_its_current_forecast", "First forecast" in t or "Next" in t and "uphill" in t, t[:900])
            await pg.evaluate("document.querySelector('#readout .x').click()")
            await press(pg, "#btnFc"); await press(pg, "#curDay", 1500); await press(pg, "#wbShelf .fu button", 800); await press(pg, "#btnFc"); r = await pg.evaluate("sfcT.layers.reading(32.80, -117.45)"); check("8_a_forecast_current_reads_at_a_point", bool(r and r.get("cur") and r["cur"].get("kind") == "fc"), r); await tap(pg); await pg.wait_for_timeout(900); t = await pg.evaluate(read); check("8_and_in_its_card", "No forecast here at this hour" not in t and "kn" in t, t[:500]); await close(ctx, pg, "8_cur")
            # what isn't now is never called now
            ctx, pg = await page(mode="wind", at=24 * 7); s = await st(pg, 600); await shot(pg, "390-old-wind"); check("8_an_old_wind_forecast_says_so", s["fc"] == "Wed 11 AM ▴ Old forecast" and s["fcAway"] and not s["now"] and not clash(s) and not any(x["cut"] for x in s["row"]), [s["fc"], s["now"], clash(s), s["row"]]); s = await press(pg, "#btnLayers", 500); check("8_with_layers_open_too", s["wx"] and "old forecast" in s["wxText"], [s["wx"], s["wxText"]]); await close(ctx, pg, "8_old")
            def late(d):
                for g in d["grids"]:
                    if "nowEnd" in g: g["nowEnd"] = g["dayEnd"] = "2026-12-12T05:00Z"
                return d
            for n, kw, want in (("average", dict(cur="day"), "24 h avg ▴ Currents"), ("yesterdays_radar", dict(cur="now", files={"currents": late}, at=12.4), "Latest Dec 11 ▴ Currents"), ("no_radar", dict(cur="now", files={"currents": late}, at=18), "No radar ▴ Currents")):
                for k in ("320", "390"):
                    ctx, pg = await page(SIZES[k], **kw); s = await st(pg); await shot(pg, f"{k}-{n}"); check(f"8_{k}_{n}_is_not_called_now", s["fc"] == want and not s["now"] and not clash(s) and not any(x["cut"] for x in s["row"]), [s["fc"], s["now"], clash(s), s["row"]]); await ctx.close()
            # the smallest phones, also with wider letters: Now never under a round button
            WIDE = "addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = '* { font-family: \"DejaVu Sans\", Verdana, sans-serif !important; }'; document.adoptedStyleSheets ? (() => { const c = new CSSStyleSheet(); c.replaceSync(s.textContent); document.adoptedStyleSheets = [c]; })() : document.head.append(s); });"
            for vp in ((320, 568), (360, 640), (375, 667)):
                for wide in (False, True):
                    ctx, pg = await page(vp, init=WIDE if wide else "", mode="wind"); s = await hour(pg, 24); n = f"8_{vp[0]}{'_wide' if wide else ''}"; await shot(pg, n); check(f"{n}_the_hour_and_now_fit", s["fcAway"] and s["now"] and all(x["ok"] and not x["cut"] for x in s["row"]) and not clash(s), [s["fc"], s["row"], clash(s)]); await ctx.close()
            # two layers at two times
            ctx, pg = await page(cur="now", temps=False, wxCur=True, wxTemps=False, mode="wind"); s = await hour(pg, 24); check("8_wind_ahead_over_todays_currents_is_flagged", "Different days" in s["dif"] and not clash(s), [s["fc"], s["dif"], clash(s)]); s = await hour(pg, 0); s = await press(pg, "#fcNow", 500) if s["now"] else s; check("8_and_not_when_both_are_now", not s["dif"], s["dif"])
            await press(pg, "#btnFc"); await press(pg, "#curDay", 1500); await press(pg, "#wbShelf .fu button", 800); s = await press(pg, "#btnFc", 500); await pg.evaluate("a => window.__fix(...a)", A); await tap(pg); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); s = await st(pg, 600); s = s if "navdash" in s["cls"] else await press(pg, "#navDashBtn", 600); await shot(pg, "390-goto-two-times"); check("8_go_tos_big_panel_names_currents_ahead", s["wx"] and "currents Sat" in s["wxText"], [s["wx"], s["wxText"]]); await close(ctx, pg, "8_two")
            # held sideways with Go To's small panel: the hours take the day buttons' place
            ctx, pg = await page(SIZES["side"], cur="now", navDash=False); await pg.evaluate("a => window.__fix(...a)", A); await tap(pg); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); await st(pg, 600); await press(pg, "#btnFc"); s = await press(pg, "#curDay", 1500); await shot(pg, "side-goto-shelf"); check("8_sideways_the_shelf_clears_go_to", s["nav"] and s["shelf"] and not s["dash"] and s["shelf"][1] >= s["nav"][3] and (not s["difBox"] or s["difBox"][1] >= s["nav"][3]), [s["nav"], s["shelf"], s["difBox"]]); await close(ctx, pg, "8_side")
            # a switch that is on, hidden by the temperatures: a tap shows it, never turns it off
            ctx, pg = await page(bands=False); await press(pg, "#modes [data-mode=gray]"); on = [x["id"] for x in (await st(pg))["picks"] if x["on"] and x["id"] in SWITCHES]; check("8_some_switch_is_on_over_temps", bool(on), on); s = await press(pg, f"#botOpts [data-opt={on[0]}]", 500); up = await pg.evaluate("[sfcT.layers.on(), document.querySelector('#btnTemps').getAttribute('aria-pressed'), document.querySelector('#modes .on').dataset.mode]"); check("8_a_tap_shows_what_was_hidden", s["mode"] == "gray" and any(x["id"] == on[0] and x["on"] for x in s["picks"]) and "water" not in up[0] and up[1:] == ["false", "gray"], [on, s["mode"], up, [x["id"] for x in s["picks"] if x["on"]]]); s = await press(pg, f"#botOpts [data-opt={on[0]}]", 500); check("8_and_the_next_turns_it_off", not any(x["id"] == on[0] and x["on"] for x in s["picks"])); await close(ctx, pg, "8_tray")
            # keyboard, and a missing file
            ctx, pg = await page(mode="gray", temps=False); await press(pg, "#btnFc", 400); await pg.focus("#fcCur"); await pg.keyboard.press("Enter"); s = await st(pg, 700); check("8_the_keyboard_goes_on_to_the_day", s["focus"] == "curDay", s["focus"]); await press(pg, "#btnCur", 400); await pg.focus("#fcWind"); await pg.keyboard.press("Enter"); s = await st(pg, 900); check("8_and_to_the_winds_hours", s["focus"] in ("wxPlay", "wxSlider"), s["focus"]); await pg.keyboard.press("Escape"); s = await st(pg); check("8_escape_folds_the_forecast", s["fcOpen"] == "false" and s["focus"] == "btnFc", [s["fcOpen"], s["focus"]]); await close(ctx, pg, "8_keys")
            ctx, pg = await page(mode="gray", temps=False, files={"wind": None}); await press(pg, "#modes [data-mode=wind]", 900); s = await press(pg, "#btnFc", 500); t = await pg.evaluate("document.querySelector('#fcRow').innerText"); await shot(pg, "390-no-wind-file"); check("8_a_missing_wind_forecast_says_so", s["dayRow"] and "wind forecast" in t.lower() and not clash(s), [s["dayRow"], t]); await close(ctx, pg, "8_missing")
            # letters 30% larger on the smallest phone: no word leaves its button in the tray
            ctx, pg = await page((320, 568)); await press(pg, "#modes [data-mode=gray]", 400); await pg.evaluate("for (const [e, s] of [...document.querySelectorAll('#botBar button, #botBar h6, #botBar .optrow')].map(e => [e, parseFloat(getComputedStyle(e).fontSize)])) e.style.fontSize = s * 1.3 + 'px'"); s = await st(pg); await shot(pg, "320-tray-large"); rows = await pg.evaluate(TILES); check("8_larger_letters_keep_the_pictures_in_even_rows", rows == [3, 3], rows); check("8_larger_letters_stay_in_their_buttons", s["picks"] and not any(x["cut"] for x in s["picks"]), [(x["t"], x["b"]) for x in s["picks"] if x["cut"]]); await ctx.close()

        async def s_second():   # what the second look found (Dec 25)
            # just after midnight, with nothing picked, no layer is called another day's: the newest radar and the wind's nearest hour can both be yesterday's
            def late(d):
                for g in d["grids"]:
                    if "nowEnd" in g: g["nowEnd"] = g["dayEnd"] = "2026-12-12T06:00Z"
                return d
            view = dict(cur="now", temps=False, wxCur=True, wxTemps=False, mode="wind")
            for n, at, kw in (("a_current_by_depth", 12.1, dict(curDepth=50)), ("radar_from_ten", 12.5, dict(files={"currents": late}))):
                ctx, pg = await page(at=at, **{**view, **kw}); s = await st(pg, 600); check(f"9_after_midnight_{n}_is_no_other_day", not s["dif"] and not s["now"], [s["fc"], s["dif"]]); s = await hour(pg, 24); check(f"9_{n}_a_picked_day_still_is", "Different days" in s["dif"], [s["fc"], s["dif"]]); await close(ctx, pg, f"9_{n}")
            # the words for a missing wind forecast stay in their box beside both day buttons
            for vp in ((320, 568), (375, 667), (390, 844), (568, 320), (844, 390)):
                ctx, pg = await page(vp, files={"wind": None}, mode="wind", wxTemps=True, wxCur=True, cur="now"); s = await press(pg, "#btnFc", 500); await shot(pg, f"{vp[0]}-no-wind-both-days")
                q = await pg.evaluate("(() => { const e = document.querySelector('#fcNone'), r = document.createRange(); r.selectNodeContents(e); const w = r.getBoundingClientRect(), b = e.getBoundingClientRect(); return [[w.left, w.top, w.right, w.bottom], [b.left, b.top, b.right, b.bottom]]; })()")
                check(f"9_{vp[0]}_the_words_stay_in_their_box", len(s["days"]) == 2 and q[0][0] >= q[1][0] and q[0][1] >= q[1][1] and q[0][2] <= q[1][2] and q[0][3] <= q[1][3] and not clash(s) and not any(hit(q[1], x["b"]) for x in s["days"] + s["row"] + s["tools"]), [q, clash(s), [x["b"] for x in s["days"]]]); await ctx.close()
            ctx, pg = await page((320, 568)); s = await press(pg, "#modes [data-mode=gray]", 400); y = await pg.evaluate(TILES); check("9_320_the_six_pictures_stand_three_and_three", y == [3, 3], y); await ctx.close()
            # held sideways under Go To's small panel, in the wind's view too
            for vp in ((844, 390), (667, 375), (568, 320)):
                ctx, pg = await page(vp, navDash=False, **view); await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); await st(pg, 600)
                await press(pg, "#btnFc"); await press(pg, "#curDay", 1500); s = await press(pg, "#wbShelf .fu button", 900); await shot(pg, f"{vp[0]}-goto-shelf-wind"); check(f"9_{vp[0]}_the_shelf_clears_go_to_in_wind", s["nav"] and s["shelf"] and s["shelf"][1] >= s["nav"][3] - 1 and (vp[1] < 360 or not s["difBox"] or s["difBox"][1] >= s["nav"][3] - 1) and not clash(s), [s["nav"], s["shelf"], s["difBox"], clash(s)])
                h = await pg.evaluate("(() => { const e = document.querySelector('#wbShelf .hr'); if (!e) return null; const b = e.getBoundingClientRect(), t = e.querySelector('span'); return { b: [b.left, b.top, b.right, b.bottom], cut: t.scrollWidth > t.clientWidth + 1, tap: [...e.querySelectorAll('button')].map(x => { const r = x.getBoundingClientRect(), a = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return a === x && r.width >= 44 && r.height >= 44; }) }; })()"); check(f"9_{vp[0]}_the_hours_are_clear_to_tap", h and all(h["tap"]) and not h["cut"] and not any(hit(h["b"], x["b"]) for x in s["row"] + s["tools"]), [h, [(x["id"], x["b"]) for x in s["row"] + s["tools"]]])
                await pg.evaluate("document.querySelector('#curDay').click()"); s = await st(pg, 600); check(f"9_{vp[0]}_and_the_hours_come_back", not s["shelf"] and s["wx"], [s["shelf"], s["wx"]]); await close(ctx, pg, f"9_{vp[0]}")
            # the smallest phone, Go To put away, recording for hours, a route up: the way back stands beside the recording, never on the round buttons
            ctx, pg = await page((320, 568), navDash=False); await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#navFull').click()"); await pg.wait_for_timeout(600); await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.evaluate("document.querySelector('#toast').hidden = true")
            await pg.evaluate("(() => { const p = document.querySelector('#recPill'), t = [...p.childNodes].find(n => n.nodeType === 3 && n.data.trim()) || [...p.querySelectorAll('*')].flatMap(e => [...e.childNodes]).find(n => n.nodeType === 3 && / nm/.test(n.data)); t.data = '● 11:05:33 · 123.45 nm · 19.7 kn'; dispatchEvent(new Event('resize')); })()")
            s = await st(pg, 60); await shot(pg, "320-back-recording-route"); q = await pg.evaluate("(() => { const B = s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }, p = document.querySelector('#recPill'); return { back: B('#navBack'), rec: B('#recPill'), cut: p.scrollWidth > p.clientWidth + 1 || p.scrollHeight > p.clientHeight + 1, said: p.innerText }; })()"); check("9_320_the_way_back_stands_beside_a_long_recording", q["back"][3] > q["back"][1] and not hit(q["back"], q["rec"]) and not any(hit(q["back"], x["b"]) for x in s["tools"]) and not q["cut"] and q["rec"][3] - q["rec"][1] <= 50, [q, [(x["id"], x["b"]) for x in s["tools"]]]); await ctx.close()
            # a screen reader hears whether the time is behind or ahead
            for pick, word in ((".days:not(.fu) button", "earlier"), (".fu button", "forecast")):
                ctx, pg = await page((375, 667), cur="now"); await press(pg, "#btnFc"); await press(pg, "#curDay", 1500); await pg.evaluate("s => document.querySelector('#wbShelf ' + s).click()", pick); await pg.wait_for_timeout(1500); s = await press(pg, "#btnFc"); t = await pg.evaluate("document.querySelector('#btnFc').getAttribute('aria-label')"); check(f"9_the_button_says_{word}_aloud", s["fcAway"] and f", {word}." in t, t); await ctx.close()

        async def s_third():   # found by two testers, Dec 25: water color of days ago under "Now", and the days under Go To's panel on the smallest phone held sideways
            said = "document.querySelector('#btnFc').getAttribute('aria-label')"
            for vp in ((320, 568), (390, 844), (844, 390)):
                ctx, pg = await page(vp, ov="chl"); s = await st(pg, 900); t = await pg.evaluate(said); await shot(pg, f"{vp[0]}-color-day"); check(f"10_{vp[0]}_older_water_color_is_not_called_now", s["fc"] == "Color Dec 7 ▴ Latest" and not s["now"] and not s["fcAway"] and "water color of Dec 7" in t and "now" not in t, [s["fc"], t])
                check(f"10_{vp[0]}_and_the_row_still_fits", all(x["ok"] and not x["cut"] for x in s["row"]) and not clash(s), [s["row"], clash(s)]); await ctx.close()
            ctx, pg = await page(); t = await pg.evaluate(said); check("10_temperatures_of_an_older_day_are_said_with_their_day", "temperatures of Dec 9" in t and "shows now" not in t, t); await ctx.close()
            ctx, pg = await page(mode="gray", temps=False); t = await pg.evaluate(said); check("10_nothing_on_is_still_now", "shows now." in t, t); await ctx.close()
            for look in ("sun", "day"):   # Layers' first rows had the shadow and edge of a bar on the map around them in Bright sun
                ctx, pg = await page(**LOOKS[look]); await press(pg, "#btnLayers", 600); await shot(pg, f"{look}-layers"); q = await pg.evaluate("(() => { const e = document.querySelector('#optPanel #dayBar'), c = e && getComputedStyle(e); return e && e.getClientRects().length ? [c.boxShadow, c.borderTopWidth] : null; })()"); check(f"10_{look}_layers_first_rows_have_no_box", q == ["none", "0px"], q); await ctx.close()
                for n, vp in (("tray", (390, 844)), ("layers_on_its_side", (844, 390))):   # Bottom's rows, in the tray and in Layers
                    ctx, pg = await page(vp, **LOOKS[look], **({} if n == "tray" else dict(mode="gray", temps=False))); await press(pg, "#modes [data-mode=gray]" if n == "tray" else "#btnLayers", 600); await shot(pg, f"{look}-{n}"); q = await pg.evaluate("(() => { const e = document.querySelector('#botBar'); return [e.getClientRects().length, getComputedStyle(e).boxShadow]; })()"); check(f"10_{look}_{n}_no_box_around_bottoms_rows", q == [1, "none"], q); await ctx.close()
            for vp in ((568, 320), (640, 360), (667, 375), (736, 414), (844, 390)):
                for n, kw in (("temps_and_currents", dict(cur="now")), ("wind_with_both", dict(cur="now", mode="wind", wxTemps=True, wxCur=True)), ("wind_with_no_forecast", dict(cur="now", mode="wind", wxTemps=True, wxCur=True, files={"wind": None}))):
                    ctx, pg = await page(vp, navDash=False, **kw); await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("a => { document.querySelector('#toast').hidden = true; window.__fix(...a); }", A); await st(pg, 600)
                    s = await press(pg, "#btnFc", 700); await shot(pg, f"{vp[0]}-goto-days-{n}"); under = [x["t"] for x in s["days"] if hit(x["b"], s["nav"])]
                    check(f"10_{vp[0]}_{n}_the_days_are_clear_under_go_to", len(s["days"]) == 2 and not under and all(x["ok"] for x in s["days"]) and not any(hit(x["b"], y["b"]) for x in s["days"] for y in s["tools"] + s["row"]) and not clash(s), [under, s["nav"], [(x["t"], x["b"], x["ok"]) for x in s["days"]], [(x["id"], x["b"]) for x in s["tools"] + s["row"]], clash(s)])
                    s = await press(pg, "#btnFc", 500); check(f"10_{vp[0]}_{n}_and_the_round_buttons_come_back", len(s["tools"]) > 0, [x["id"] for x in s["tools"]]); await ctx.close()

        def goto_kit():
            TAG = "(() => { const e = document.querySelector('#mapAt'), v = e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'; if (!v) return null; const b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return { t: e.innerText.replace(/\\s+/g, ' ').trim(), b: [b.left, b.top, b.right, b.bottom], ok: !!h && e.contains(h), cut: e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1, said: e.getAttribute('aria-label') }; })()"
            async def tag(pg, ms=300): await pg.wait_for_timeout(ms); return await pg.evaluate(TAG)
            async def others(pg): return await pg.evaluate("['#navbar', '#ndAct', '#routebar', '#low', '#tools', '#views', '#stamp', '#anchorBar'].flatMap(s => { const e = document.querySelector(s); return s === '#tools' ? [...document.querySelectorAll('#tools button')] : e ? [e] : []; }).filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden').map(e => { const b = e.getBoundingClientRect(); return [e.id, [b.left, b.top, b.right, b.bottom]]; })")
            def clear(t, o, vp, tall=44): return bool(t) and t["ok"] and not t["cut"] and t["b"][3] - t["b"][1] >= tall and t["b"][0] >= 0 and t["b"][2] <= vp[0] and not [i for i, x in o if hit(t["b"], x)]
            async def day(pg, sel): await press(pg, "#btnFc"); await press(pg, "#curDay", 1500); await pg.evaluate("s => document.querySelector('#wbShelf ' + s).click()", sel); await pg.wait_for_timeout(1200); await press(pg, "#btnFc")
            async def go(pg): await pg.evaluate("a => window.__fix(...a)", A); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", T); await pg.wait_for_timeout(700); await pg.click('#goIt'); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#toast').hidden = true")
            return tag, others, clear, day, go

        async def s_goto_route():   # found by GPT, Dec 26: Go To's big panel and Route put the Forecast button away, and the map went on showing another hour or day without a word
            tag, others, clear, day, go = goto_kit()
            for n in ("320", "390", "side_small", "side", "pad", "pad_side", "wide"):
                vp = SIZES[n]
                ctx, pg = await page(vp, mode="gray", cur="now"); await go(pg); check(f"11_{n}_go_to_with_the_newest_currents_has_no_label", await tag(pg) is None and "navdash" in (await st(pg))["cls"], await tag(pg)); await ctx.close()
                ctx, pg = await page(vp, mode="gray", cur="now"); await day(pg, "[data-day='2026-12-10']"); await go(pg); t, o = await tag(pg), await others(pg); await shot(pg, f"{n}-goto-past-currents")
                check(f"11_{n}_go_to_names_the_past_currents", bool(t) and t["t"].startswith("Currents Thu ") and t["t"].endswith("Show now"), t); check(f"11_{n}_and_nothing_covers_it", clear(t, o, vp, 32 if vp[1] < 360 else 44), [t, o])   # (36 points of map are left under the panel on the smallest phone held sideways)
                if n == "side_small":
                    # A wide warning beside Track used to push the last row and both actions out of view.
                    await pg.add_style_tag(content="* { font-family: 'DejaVu Sans', sans-serif !important; }")
                    await pg.evaluate("document.querySelector('#btnTrack').click()")
                    await pg.wait_for_selector("body.tracking #recPill")
                    t, o = await tag(pg), await others(pg)
                    fit = await pg.evaluate("""() => {
                        const box = s => document.querySelector(s).getBoundingClientRect(), dash = document.querySelector('#navDash');
                        const tiles = [...dash.querySelectorAll('.nd')], buttons = [...document.querySelectorAll('#ndAct button')];
                        return box('#stamp').right <= box('#recPill').left && box('#straight').height > 0 &&
                          tiles.length === 9 && dash.scrollHeight <= dash.clientHeight + 1 &&
                          tiles.every(e => e.offsetHeight && e.getBoundingClientRect().bottom <= box('#straight').top + 1) &&
                          buttons.length === 2 && buttons.every(e => e.offsetHeight >= 44);
                    }""")
                    check("11_side_small_recording_keeps_tiles_actions_caution_and_show_now", fit and clear(t, o, vp, 32), [t, o])
                if t: await pg.click("#mapAt"); await pg.wait_for_timeout(900)
                check(f"11_{n}_a_tap_shows_now", bool(t) and await tag(pg) is None and "Thu" not in (await st(pg))["fc"], await tag(pg)); await close(ctx, pg, f"11_{n}_goto")
                ctx, pg = await page(vp, mode="wind", cur="off", temps=False); await hour(pg, 8); await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(500); t, o = await tag(pg), await others(pg); await shot(pg, f"{n}-route-later-wind")
                check(f"11_{n}_route_names_the_winds_hour", "routing" in (await st(pg))["cls"] and bool(t) and bool(re.match(r"Wind \w{3} \d+ [AP]M Show now$", t["t"])), t); check(f"11_{n}_and_nothing_covers_that", clear(t, o, vp), [t, o])
                if t: await pg.click("#mapAt"); await pg.wait_for_timeout(600)
                check(f"11_{n}_and_a_tap_shows_now_there_too", bool(t) and await tag(pg) is None and "now" in (await st(pg))["wxLbl"], [await tag(pg), (await st(pg))["wxLbl"]]); await close(ctx, pg, f"11_{n}_route")
            # On the shortest phone, combine the time button with Track and a saved Gale at 200%.
            vp = SIZES["side_small"]
            at = int(FIX.timestamp() * 1000)
            gale = dict(event="Gale Warning", zones=["PZZ740"], rank=3, area="Demo waters",
                        onset=at-60000, ends=at+3600000, sent=at-120000)
            seed = json.dumps(dict(schema=2, at=at-5000, list=[gale]))
            # Test the actual glyphs. A button can be visible while its words are off screen.
            clipped = """selectors => selectors.filter(selector => {
                const e = document.querySelector(selector);
                if (!e?.offsetHeight || !e.innerText.trim()) return true;
                const nodes = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), r = document.createRange();
                while (nodes.nextNode()) {
                    const n = nodes.currentNode;
                    for (let i = 0; i < n.length; i++) {
                        if (!n.data[i].trim()) continue;
                        r.setStart(n, i); r.setEnd(n, i + 1);
                        const b = r.getBoundingClientRect();
                        if (!b.width || !e.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2))) return true;
                    }
                }
                return false;
            })"""
            controls = ["#stamp", "#recPill", "#straight", ".nd-big", "#ndCatch", "#ndSpot", "#navEnd", "#navDashBtn"]
            for layers in ("currents", "both"):
                both = layers == "both"
                ctx, pg = await page(vp, mode="wind" if both else "gray", cur="now", wxCur=both, wxTemps=both, init=f"localStorage.setItem('sfc.alerts',{json.dumps(seed)});")
                if both:
                    await day(pg, ".fu button")
                    await press(pg, "#btnFc")
                    await press(pg, "#tempsDay", 900)
                    await pg.evaluate("""document.querySelector('#wbShelf [data-day]:not([data-day=""])').click()""")
                    await pg.wait_for_timeout(1500)
                    await press(pg, "#btnFc")
                else:
                    await day(pg, "[data-day='2026-12-10']")
                if both:
                    check("11_old_temperature_selected", await pg.evaluate("sfcT.chart().day !== null"))
                await go(pg)
                if both:
                    check("11_go_to_restores_latest_temperature", await pg.evaluate("sfcT.chart().day === null"))
                await pg.evaluate("document.querySelector('#btnTrack').click()")
                await pg.wait_for_selector("body.tracking #recPill")
                await ctx.set_offline(True)
                await pg.evaluate("document.documentElement.style.webkitTextSizeAdjust='200%'")
                await pg.wait_for_selector("#navbar.largeCopy")
                await pg.wait_for_selector("#toast", state="hidden")
                for font in ("default", "wide"):
                    if font == "wide":
                        wide_style = await pg.add_style_tag(content="* { font-family: 'DejaVu Sans', sans-serif !important; }")
                    t, o = await tag(pg), await others(pg)
                    bad = await pg.evaluate(clipped, controls + ["#mapAt"])
                    track, nav = await pg.locator("#recPill").bounding_box(), await pg.locator("#navbar").bounding_box()
                    check(f"11_gale_track_200_{layers}_{font}", track["y"] + track["height"] <= nav["y"] and not bad and "Gale" in await pg.inner_text("#stamp") and
                          clear(t, o, vp) and ("Currents " if both else "Currents Thu") in t["t"] and
                          "Temps " not in t["t"] and "Show now" in t["t"], [bad, t, o])
                if both:
                    # Returning to portrait used to reopen a tall Wind slider over
                    # the panel. Go To restores the latest whole temperature map.
                    # Keep the selected current through rotation and stopping Track.
                    for width, height in [(844, 390), (667, 375), (480, 320), (375, 667), (320, 568), vp]:
                        await pg.set_viewport_size(dict(width=width, height=height))
                        shown, other = await tag(pg, 900), await others(pg)
                        bad = await pg.evaluate(clipped, controls + ["#mapAt"])
                        check(f"11_gale_rotate_{width}", not bad and clear(shown, other, (width, height)) and
                              shown["said"] == t["said"], [bad, shown, other])
                        if width in (320, 375):
                            await pg.tap("#navEnd", timeout=4500)
                            await pg.wait_for_selector("#navAskDo")
                            during = await tag(pg, 650)
                            selectors = ["#stamp", "#straight", ".nd-big", "#recPill", "#mapAt",
                                         "#navAskDo", "#navAskNo", "#navAskQ"]
                            bad = await pg.evaluate(clipped, selectors)
                            question = await pg.locator("#navAsk").bounding_box()
                            check(f"11_gale_dates_end_{width}", not bad and during and during["ok"] and
                                  during["said"] == t["said"] and question and during["b"][3] <= question["y"] and
                                  question["y"] + question["height"] <= height, [bad, question, during])
                            await pg.tap("#navAskNo", timeout=3500)
                            kept = await tag(pg, 650)
                            bad = await pg.evaluate(clipped, controls + ["#mapAt"])
                            check(f"11_gale_dates_kept_{width}", not bad and kept and kept["ok"] and
                                  kept["said"] == t["said"] and not await pg.is_visible("#navAsk"), [bad, kept])
                    await pg.tap("#recPill", timeout=5000)
                    await pg.wait_for_selector("#recPill.confirm")
                    await pg.wait_for_timeout(300)
                    await still_boxes(pg, "#recPill", "#mapAt", "#navbar")
                    bad = await pg.evaluate(clipped, controls + ["#mapAt"])
                    check("11_gale_stop_confirmation", not bad, bad)
                    await pg.tap("#recPill", timeout=2500)
                    await pg.wait_for_selector("body:not(.tracking)")
                    await pg.wait_for_selector("#toast", state="hidden", timeout=12000)
                    controls = [s for s in controls if s != "#recPill"]
                    shown, other = await tag(pg), await others(pg)
                    bad = await pg.evaluate(clipped, controls + ["#mapAt"])
                    check("11_gale_stopped", not bad and clear(shown, other, vp) and shown["said"] == t["said"],
                          [bad, shown, other])
                else:
                    # An incoming storm makes the header taller while End is asking.
                    # The map date must still be readable before answering.
                    from test_storm_banner import storm
                    await wide_style.evaluate("style=>style.remove()")
                    await pg.tap("#navEnd", timeout=4500)
                    await pg.wait_for_selector("#navAskDo")
                    bulletin = storm()
                    bulletin["built"] = FIX.strftime("%Y-%m-%dT%H:%MZ")
                    await pg.route("**/data/storms.json*", lambda r: r.fulfill(json=bulletin))
                    await pg.evaluate("sfcT.loadStorms()")
                    # End ignores taps for the first 500 ms, even if its box is already still.
                    await pg.wait_for_timeout(650)
                    await until(pg, "document.querySelector('#stamp').textContent.includes('Testy')", timeout=5000)
                    await still_boxes(pg, "#stamp", "#navbar", "#mapAt", "#navAsk")
                    header = await pg.inner_text("#stamp")
                    bad = await pg.evaluate(clipped, ["#stamp", "#straight", ".nd-big", "#mapAt",
                                                     "#navAskDo", "#navAskNo", "#navAskQ"])
                    check("11_storm_during_end", not bad and "Testy" in header and "Gale" in header and
                          "Show now" in await pg.inner_text("#mapAt"), [header, bad])
                    await pg.tap("#navAskNo", timeout=3000)
                    await pg.wait_for_timeout(650)
                    await pg.wait_for_selector("#navAsk", state="hidden", timeout=5000)
                    await still_boxes(pg, "#stamp", "#navbar", "#mapAt")
                    bad = await pg.evaluate(clipped, controls + ["#mapAt"])
                    check("11_storm_kept_going", not bad, bad)
                await pg.tap("#mapAt", timeout=5000)
                await pg.wait_for_timeout(700)
                await pg.wait_for_selector("#mapAt", state="hidden", timeout=5000)
                await still_boxes(pg, "#stamp", "#navbar")
                bad = await pg.evaluate(clipped, controls)
                check(f"11_gale_track_200_{layers}_back_to_now", not bad and await tag(pg) is None and
                      "Thu" not in (await st(pg))["fc"] and "Gale" in await pg.inner_text("#stamp"), bad)
                await close(ctx, pg, f"11_gale_track_200_{layers}")

            # two layers at two times: both are named, and a forecast that has run out offers no way back to now
            ctx, pg = await page((320, 568), mode="wind", cur="now", wxCur=True); await day(pg, ".fu button"); await hour(pg, 8); await pg.evaluate("document.querySelector('#btnRuler').click()"); t = await tag(pg, 600); o = await others(pg); await shot(pg, "320-route-two-times"); check("11_two_layers_are_both_named", bool(t) and t["t"].startswith("Wind ") and "Currents " in t["t"] and clear(t, o, (320, 568)), [t, o]); await close(ctx, pg, "11_two")
            ctx, pg = await page(mode="wind", cur="off", temps=False, at=24 * 9); await pg.evaluate("document.querySelector('#btnRuler').click()"); t = await tag(pg, 600); await shot(pg, "390-route-old-wind"); check("11_a_forecast_that_ran_out_is_called_old", bool(t) and "Old wind forecast" in t["t"] and "Show now" not in t["t"], t); await close(ctx, pg, "11_old")
            # away from Go To and Route the Forecast button says it, and only that
            ctx, pg = await page(mode="gray", cur="now"); await day(pg, "[data-day='2026-12-10']"); s = await st(pg); check("11_on_the_plain_map_the_forecast_button_says_it", await tag(pg) is None and "Thu" in s["fc"], [await tag(pg), s["fc"]]); await pg.evaluate("document.querySelector('#btnRuler').click()"); a = await tag(pg, 500); await pg.evaluate("document.querySelector('#rbClose').click()"); check("11_and_again_after_route", bool(a) and await tag(pg, 500) is None and "Thu" in (await st(pg))["fc"], a); await close(ctx, pg, "11_plain")
            # a route opened under Go To's big panel: named where there is room, back to now where there is none
            for n in ("320", "375", "390", "side_small", "side_mid", "side", "pad_side"):
                vp = {**SIZES, "side_mid": (667, 375)}[n]; ctx, pg = await page(vp, mode="gray", cur="now"); await day(pg, "[data-day='2026-12-10']"); await go(pg); await pg.evaluate("document.querySelector('#btnRuler').click()"); t = await tag(pg, 900); o = await others(pg); s = await st(pg); await shot(pg, f"{n}-goto-and-route")
                if n in ("320", "side_small", "side_mid"): check(f"11_{n}_with_both_up_the_map_goes_back_to_now", "navdash" in s["cls"] and "routing" in s["cls"] and t is None and await pg.evaluate("document.querySelector('#mapAt').hidden"), [t, s["cls"]])
                else: check(f"11_{n}_with_both_up_it_is_still_named", "navdash" in s["cls"] and "routing" in s["cls"] and bool(t) and t["t"].startswith("Currents Thu") and clear(t, o, vp), [t, o])
                await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(33.40, -117.72) })", T); await pg.evaluate("document.querySelector('#rbClose').click()"); await pg.wait_for_timeout(400); await pg.evaluate("() => void sfcT.map.fire('click', { latlng: L.latLng(33.40, -117.72) })"); await pg.wait_for_timeout(700); check(f"11_{n}_and_never_behind_a_tapped_places_card", await pg.evaluate("!document.querySelector('#readout').hidden && !document.querySelector('#mapAt').getClientRects().length")); await close(ctx, pg, f"11_{n}_both")
            for look in LOOKS:
                ctx, pg = await page(mode="gray", **{**LOOKS[look], "cur": "now"}); await day(pg, "[data-day='2026-12-10']"); await go(pg); await tag(pg); await shot(pg, f"{look}-goto-past-currents")
                q = await pg.evaluate("(() => { const f = s => s.match(/[\\d.]+/g).slice(0, 3).map(Number), l = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, e = document.querySelector('#mapAt'); if (!e) return 0; const c = getComputedStyle(e), a = l(f(c.color)), b = l(f(c.backgroundColor)); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); })()"); check(f"11_{look}_its_words_stand_out", q >= 4.5, q); await ctx.close()

        async def s_every_layer():   # found by GPT's review, Dec 26: beside the wind's hours, or with the 24-hour average on, a layer that isn't at now still went without its time
            tag, others, clear, day, go = goto_kit()
            route = lambda pg: pg.evaluate("document.querySelector('#btnRuler').click()")
            def radar(d):   # its last hour is 9 PM on Dec 11
                for g in d["grids"]:
                    if "nowEnd" in g: g["nowEnd"] = g["dayEnd"] = "2026-12-12T05:00Z"
                return d
            ctx, pg = await page(mode="wind", wxCur=True, cur="now", at=1); await day(pg, ".hr button:last-of-type"); await go(pg); s = await st(pg); await shot(pg, "390-goto-wind-now-currents-later"); check("12_currents_an_hour_ahead_are_named_beside_the_wind_now", s["wx"] and "now" in s["wxText"] and "currents Fri 2 PM" in s["wxText"] and s["wxNow"], [s["wxText"], s["wxNow"]])
            if s["wxNow"]: s = await press(pg, "#wxNow", 900)
            check("12_and_back_to_now_brings_them_back_too", "Fri 2 PM" not in (s["wxText"] or s["fc"]) or "now" not in s["wxText"], s["wxText"]); await close(ctx, pg, "12_beside")
            for sel, word in (("[data-day='2026-12-12']", "Sat"), ("[data-day='2026-12-10']", "Thu")):
                ctx, pg = await page((568, 320), mode="wind", wxCur=True, cur="now"); await day(pg, sel); await go(pg); t, o = await tag(pg), await others(pg); await shot(pg, f"side_small-goto-wind-currents-{word}"); check(f"12_the_smallest_phone_sideways_names_{word}", bool(t) and t["t"].startswith(f"Currents {word}") and clear(t, o, (568, 320), 32), [t, o]); await close(ctx, pg, f"12_low_{word}")
            for n in ("320", "390", "side"):
                for how in ("goto", "route", "both"):
                    ctx, pg = await page(SIZES[n], mode="gray", cur="day")
                    if how != "route": await go(pg)
                    if how != "goto": await route(pg)
                    t, o = await tag(pg, 900), await others(pg); await shot(pg, f"{n}-{how}-average"); cur = await pg.evaluate("sfcT.layers.S.cur")
                    if (n, how) == ("320", "both"): check("12_no_room_for_the_average_takes_it_off", t is None and cur == "now", [t, cur])
                    else: check(f"12_{n}_{how}_names_the_average", bool(t) and t["t"] == "Currents 24 h average" and clear(t, o, SIZES[n]), [t, o])
                    await close(ctx, pg, f"12_{n}_{how}")
            ctx, pg = await page((320, 568), mode="wind", cur="off", temps=False, at=24 * 9); await go(pg); s = await st(pg); check("12_go_to_calls_the_old_wind_old", "old forecast" in s["wxText"], s["wxText"]); await route(pg); t = await tag(pg, 900); await shot(pg, "320-both-old-wind"); check("12_no_room_for_an_old_wind_takes_it_off", t is None and (await st(pg))["mode"] != "wind", [t, (await st(pg))["mode"]]); await close(ctx, pg, "12_old")
            # Go To steers on the newest whole map, so a past day of Temps leaves with its start; the wind and the currents keep their names. Beside Route alone all three stay named
            for how, words, gone in (('goto', ("Wind ", "Currents "), "Temps "), ('route', ("Wind ", "Currents ", "Temps "), None)):
                ctx, pg = await page((844, 390), mode="wind", wxCur=True, wxTemps=True, cur="now"); await day(pg, ".fu button"); await press(pg, "#btnFc"); await press(pg, "#tempsDay", 900); await pg.evaluate("document.querySelector('#wbShelf [data-day]:not([data-day=\"\"])').click()"); await pg.wait_for_timeout(1500); await press(pg, "#btnFc"); await hour(pg, 24); 
                if how == 'goto': await go(pg)
                await route(pg); t, o = await tag(pg, 900), await others(pg); await shot(pg, f"side-{how}-three-layers"); check(f"12_layers_fit_beside_the_route_{how}", bool(t) and all(w in t["t"] for w in words) and not (gone and gone in t["t"]) and clear(t, o, (844, 390)), [t, o]); await close(ctx, pg, f"12_three_{how}")
            ctx, pg = await page(mode="gray", cur="now", at=12.4, files={"currents": radar}); await go(pg); t = await tag(pg); s = await st(pg); check("12_yesterdays_radar_is_named_when_it_is_the_latest", "Latest" not in s["fc"] and bool(t) and "Currents Dec 11, the latest" in t["t"], [t, await pg.evaluate("document.querySelector('#btnFc').textContent")]); await close(ctx, pg, "12_late")
            ctx, pg = await page(mode="wind", cur="off", temps=False, at=14); await go(pg); t = await tag(pg); s = await st(pg); check("12_an_older_wind_forecast_says_from_when", "from Fri" in ((t or {}).get("t", "") + s["wxText"]), [t, s["wxText"], await pg.evaluate("document.querySelector('#btnFc').textContent")]); await close(ctx, pg, "12_from")
            # no room for these either (GPT's recheck, Dec 26): they come off the map, and it says so
            TOAST = "document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent"
            for name, kw, off in (("radar", dict(mode="gray", cur="now", at=12.4, files={"currents": radar}), "currents"), ("radar_on_wind", dict(mode="wind", wxCur=True, cur="now", at=12.4, files={"currents": radar}), "currents"), ("wind", dict(mode="wind", cur="off", temps=False, at=14), "wind"), ("average_of_old_radar", dict(mode="gray", cur="day", at=12.4, files={"currents": radar}), "currents")):
                ctx, pg = await page((320, 568), **kw); await go(pg); await route(pg); t = await tag(pg, 900); say = await pg.evaluate(TOAST); await shot(pg, f"320-both-{name}")
                q = await pg.evaluate("({ mode: sfcT.layers.S.mode, cur: sfcT.layers.S.cur, wx: sfcT.layers.S.wxCur })")
                check(f"12_no_room_takes_{name}_off", t is None and "off the map" in say and off in say and (q["mode"] != "wind" if off == "wind" else not q["wx"] if q["mode"] == "wind" else q["cur"] == "off"), [t, say, q]); await close(ctx, pg, f"12_off_{name}")
            ctx, pg = await page((320, 568), mode="wind", wxCur=True, cur="now"); await day(pg, ".fu button"); await go(pg); await route(pg); t = await tag(pg, 900); say = await pg.evaluate(TOAST); check("12_a_picked_time_goes_back_to_now_and_says_so", t is None and "back to now" in say, [t, say]); await close(ctx, pg, "12_back")

        only = sys.argv[2:]
        for f in (s_views, s_fold, s_wind, s_other_times, s_still_named, s_tray, s_review, s_second, s_third, s_goto_route, s_every_layer):
            if only and f.__name__ not in only: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
