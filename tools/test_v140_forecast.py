"""v0.14: the current forecast
The pipeline (pipeline/forecast_currents.py) sends the pieces of the forecast for every radar cell; the phone adds them up.
- the phone's arithmetic matches the same sum done here in Python, at a near-shore cell and at an outer-waters cell that also
  answers to the wind forecast, several hours apart
- tap the water where the radar reaches: under the current, a strip of the next three days (time, arrow, up or down, knots),
  a line saying when it turns or how long it holds, and how often the forecast was right over the last two weeks
- Today's current box has the same strip for the harbor
- with the arrows on, a row of times sits beside the current button: +12 h draws the forecast (hollow arrows), the key says
  what time it's for, a depth can't be on at the same time, and Now goes back to the radar's reading
- a plan for tomorrow says its currents are the forecast for that morning
- with no forecast file the app is as it was; a forecast that's days old isn't used

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v140_forecast.py http://127.0.0.1:8796/
    (run pipeline/forecast_currents.py first, or point it at the live site, so data/curfc.json exists and is fresh)
"""
import asyncio, base64, json, math, sys, pathlib, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "now", "legMini": False, "port": 0, "places": False, "spots": False, "counts": False, "bait": False, "curDepth": 0}
SEED = f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }}"

FCJ = json.loads(urllib.request.urlopen(BASE + "data/curfc.json", timeout=60).read())
def py_forecast(g, k, th):   # the same sum the phone does, from the file
    P = list(base64.b64decode(g["p"])); P = [x - 256 if x > 127 else x for x in P[k * 26:k * 26 + 26]]
    if P[0] == -128: return None
    L = th - g["t0h"]; eb, ef = math.exp(-L / FCJ["tauB"]), math.exp(-L / FCJ["tauF"]); uv = []
    for o in (0, 13):
        x = P[o] + P[o + 1] * eb + P[o + 2] * ef
        for i, per in enumerate(FCJ["per"]): w = 2 * math.pi / per; x += .5 * (P[o + 3 + 2 * i] * math.cos(w * th) + P[o + 4 + 2 * i] * math.sin(w * th))
        uv.append(x)
    if "wind" in g:
        grp = list(base64.b64decode(g["wind"]["grp"]))[k]
        if grp > 0:
            G = list(base64.b64decode(g["wind"]["g"])); G = [x - 256 if x > 127 else x for x in G[k * 8:k * 8 + 8]]; W = g["wind"]["w"][grp - 1]
            a = min(len(W) - 1, math.floor(L)); b = min(len(W) - 1, a + 1); f = L - math.floor(L)
            for j in range(4): r = W[a][j] * (1 - f) + W[b][j] * f; uv[0] += G[j] * g["wind"]["gq"] * r; uv[1] += G[4 + j] * g["wind"]["gq"] * r
    return uv[0] / 100, uv[1] / 100
def a_cell(g, want_wind=False):   # a cell with a forecast (and a wind answer, if asked), away from the grid's edge
    P = base64.b64decode(g["p"]); grp = base64.b64decode(g["wind"]["grp"]) if "wind" in g else None
    for j in range(2, g["ny"] - 2):
        for i in range(2, g["nx"] - 2):
            k = j * g["nx"] + i
            if P[k * 26] != 128 and (not want_wind or (grp and grp[k] > 0)) and all(P[(k + d) * 26] != 128 for d in (1, -1, g["nx"], -g["nx"])): return k, g["lat0"] + j * g["dlat"], g["lon0"] + i * g["dlon"]
    return None

async def page(b, block=False, old=False):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    await fresh_data(ctx); await ctx.add_init_script(SEED)
    if block: await ctx.route("**/data/curfc.json*", lambda r: r.fulfill(status=404, body="not found"))
    if old:
        async def aged(route):
            d = json.loads(json.dumps(FCJ)); d["t0h"] -= 120
            for g in d["grids"]: g["t0h"] -= 120
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(d))
        await ctx.route("**/data/curfc.json*", aged)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)
    return ctx, pg, errs
async def tap(pg, lat, lon, z=12):
    await pg.evaluate("document.querySelector('#sheet').dataset.state !== 'closed' && document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(200)
    await pg.evaluate(f"sfcT.map.setView([{lat}, {lon}], {z}); sfcT.map.fire('click', {{ latlng: L.latLng({lat}, {lon}) }}); 0"); await pg.wait_for_timeout(1800)

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx, pg, errs = await page(b)
        g2 = next(g for g in FCJ["grids"] if g["name"] == "2 km"); g6 = next(g for g in FCJ["grids"] if g["name"] == "6 km")
        check("file_is_sane", FCJ["v"] == 1 and FCJ["hours"] == 72 and g2["cells"] > 200 and g6["cells"] > 200 and all(str(L) in FCJ["score"]["near"] for L in (6, 12, 24, 48)) and 60 <= FCJ["score"]["near"]["12"]["dir"] <= 100, {k: FCJ["score"].get(k, {}).get("12") for k in ("near", "mid", "outer")})
        # the phone's sum against the same sum here
        now_h = await pg.evaluate("Date.now() / 36e5"); worst = 0; n = 0
        for g, wind in ((g2, False), (g6, "wind" in g6)):
            cell = a_cell(g, wind)
            if not cell: continue
            k, lat, lon = cell
            for ahead in (1, 7, 13, 26, 47):
                th = now_h + ahead
                if th - g["t0h"] > FCJ["hours"]: continue
                want = py_forecast(g, k, th); got = await pg.evaluate(f"(() => {{ const f = sfcT.fcAt({lat}, {lon}, {th} * 36e5); return f && [f.u, f.v, f.g, f.zone]; }})()")
                if got is None or want is None or got[2] != g["name"]: continue   # a nearer grid answered: fine, not this check
                worst = max(worst, abs(got[0] - want[0]), abs(got[1] - want[1])); n += 1
        check("phone_matches_the_sum", n >= 6 and worst < 0.006, (n, worst))
        check("wind_part_present_or_explained", ("wind" in g6) or "outer" in FCJ["score"], list(g6.keys()))
        # the readout
        k, lat, lon = a_cell(g2); await tap(pg, lat, lon)
        rd = await pg.evaluate("(() => { const b = document.querySelector('#rdCur .fcbox'); return b ? { cells: [...b.querySelectorAll('.fcc')].map(c => c.textContent.replace(/\\s+/g, ' ').trim()), kn: [...b.querySelectorAll('.fcc em')].every(e => /^\\d\\.\\d kn$/.test(e.textContent)), note: b.querySelector('.fcturn').textContent + ' ' + b.querySelector('.fine').textContent, w: b.getBoundingClientRect().width, over: [...b.querySelectorAll('.fcc')].some(c => c.scrollWidth > c.clientWidth + 1) } : null; })()")
        check("readout_strip", rd and len(rd["cells"]) >= 5 and rd["kn"] and not rd["over"], rd)
        check("readout_says_when_and_how_sure", rd and ("Turns " in rd["note"] or "No turn " in rd["note"] or "Little current" in rd["note"]) and "times in 10" in rd["note"] and "% of the time" in rd["note"] and "last 14 days" in rd["note"], rd and rd["note"])
        await pg.screenshot(path="/tmp/v140_fc_readout.png")
        # Today
        await pg.evaluate("document.querySelector('#readout').hidden || document.querySelector('#readout .x, #rdClose') && document.querySelector('#readout .x, #rdClose').click()")
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(1200)
        td = await pg.evaluate("(() => { const b = document.querySelector('#curNow .fcbox'); return b ? b.querySelectorAll('.fcc').length : (document.querySelector('#curNow') || {}).textContent; })()")
        check("today_strip", isinstance(td, int) and td >= 5, td)
        # the arrows, some hours ahead
        await pg.evaluate("document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate(f"sfcT.map.setView([{lat}, {lon}], 11); 0"); await pg.wait_for_timeout(1500)
        pk = await pg.evaluate("({ shown: !document.querySelector('#curPick').hidden && !document.querySelector('#cpAhead').hidden, chips: [...document.querySelectorAll('#cpAhead button')].map(x => x.textContent + (x.classList.contains('on') ? '*' : '')) })")
        check("time_chips_beside_the_button", pk == {"shown": True, "chips": ["Now*", "+6 h", "+12 h", "+24 h", "+48 h"]}, pk)
        await pg.click("#cpMini"); await pg.click("#cpAhead [data-ahead='12']"); await pg.wait_for_timeout(1800)
        f12 = await pg.evaluate("({ on: document.querySelector('#cpAhead button.on').dataset.ahead, key: (document.querySelector('#legend .lg.cur') || {}).textContent || '', toast: document.querySelector('#toast').textContent, drawn: [...document.querySelectorAll('.leaflet-cur-pane canvas')].some(c => { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4) if (d[i]) return true; return false; }) })")
        check("forecast_arrows", f12["on"] == "12" and "forecast" in f12["key"] and "not measured" in f12["key"] and "% of the time" in f12["toast"] and f12["drawn"], f12)
        await pg.screenshot(path="/tmp/v140_fc_arrows.png")
        deep = await pg.evaluate("!document.querySelector('#cpDepth').hidden && !!document.querySelector('#cpDepth [data-depth=\"50\"]')")
        if deep:
            await pg.click("#cpMini"); await pg.click("#cpDepth [data-depth='50']"); await pg.wait_for_timeout(1000)
            st = await pg.evaluate("({ ahead: document.querySelector('#cpAhead button.on').dataset.ahead, depth: sfcT.S.curDepth, key: document.querySelector('#legend .lg.cur').textContent })")
            check("depth_and_forecast_dont_mix", st["ahead"] == "0" and st["depth"] == 50 and "forecast" not in st["key"], st)
            await pg.click("#cpMini"); await pg.click("#cpAhead [data-ahead='24']"); await pg.wait_for_timeout(1000)
            check("forecast_is_the_surface", await pg.evaluate("sfcT.S.curDepth") == 0 and "forecast" in await pg.evaluate("document.querySelector('#legend .lg.cur').textContent"), "")
        await pg.click("#cpMini"); await pg.click("#cpAhead [data-ahead='0']"); await pg.wait_for_timeout(800)
        check("now_goes_back_to_the_radar", "forecast" not in await pg.evaluate("document.querySelector('#legend .lg.cur').textContent") and await pg.evaluate("document.querySelector('#cpAhead button.on').dataset.ahead") == "0", "")
        # a plan for tomorrow uses it
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(600)
        await pg.evaluate("(() => { const b = [...document.querySelectorAll('#planDays button')][1]; if (b) b.click(); })()"); await pg.wait_for_timeout(600)
        await pg.evaluate("document.querySelector('#planGo').click()")
        try:
            await pg.wait_for_selector("#planOut .plantitle", timeout=40000); await pg.wait_for_timeout(600)
            plan = await pg.evaluate("document.querySelector('#planOut').textContent")
            check("plan_uses_the_forecast", "Currents are the app’s forecast for that morning" in plan and "Water temperatures are today’s readings" in plan, plan[-420:])
        except Exception as e:
            check("plan_uses_the_forecast", False, str(e)[:200])
        check("no_errors", not errs, errs[:3]); await ctx.close()
        # no forecast file: the app is as it was
        ctx, pg, errs = await page(b, block=True); await tap(pg, lat, lon)
        nf = await pg.evaluate("({ cur: !!document.querySelector('#rdCur'), strip: !!document.querySelector('.fcbox'), fc: sfcT.FC === null })")
        await pg.evaluate("document.querySelector('#readout').hidden = true"); await pg.wait_for_timeout(300); await pg.evaluate("window.dispatchEvent(new Event('resize'))"); await pg.wait_for_timeout(300)
        nf["chips"] = await pg.evaluate("document.querySelector('#curPick').hidden || document.querySelector('#cpAhead').hidden")
        check("without_the_file_nothing_breaks", nf == {"cur": True, "strip": False, "fc": True, "chips": True} and not errs, (nf, errs[:2])); await ctx.close()
        # a forecast from five days ago isn't used
        ctx, pg, errs = await page(b, old=True); await tap(pg, lat, lon)
        check("an_old_forecast_isnt_used", await pg.evaluate("!document.querySelector('.fcbox') && sfcT.fcAt(%s, %s, Date.now() + 6 * 36e5) === null" % (lat, lon)) and not errs, errs[:2]); await ctx.close()
        await b.close()

asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
