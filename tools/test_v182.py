"""v0.18.2: harbors up the coast and Ensenada in the Today tab
- the harbor picker lists all 13 north to south (Santa Barbara first, Ensenada last); a harbor saved before keeps its meaning
- Santa Barbara: its own tide station (9411340), its own NWS zones (East Santa Barbara Channel, PZZ650; Point Sal to Santa Cruz
  Island, PZZ673), the NWS point forecast 3 nm out to sea from it (south, not the old fixed southwest), its live wind stations;
  no bait box (no barge that posts within 40 nm) and no upwelling outlook (that's San Clemente Basin's wind and the coast south
  of Point Dume)
- Long Beach: the Dana Point barge is within 40 nm, so the bait box shows
- Ensenada: Ensenada's tide station (TWC0403), no NWS point or zone forecast asked for, the forecast strip from the wind map (the
  National Hurricane Center's offshore grids), the Mexican-waters line, no NWS zone chips, no SoCal buoys or stations
- Point Loma, an old harbor, still asks for its own zones (PZZ740, PZZ745) and station (TWC0405)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v182.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": True}
SEED = (f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); "
        "localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }")
NOW = dt.datetime.now(dt.timezone.utc)
asked = {"points": [], "zones": [], "tides": [], "stations": []}

async def nws(route):
    u = route.request.url
    if "/alerts/" in u: return await route.fulfill(status=200, body='{"features": []}', headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"})
    m = re.search(r"/points/([-\d.]+),([-\d.]+)", u)
    if m:
        asked["points"].append((float(m.group(1)), float(m.group(2))))
        return await route.fulfill(status=200, body=json.dumps({"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/TST/1,1"}}), headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"})
    if "/gridpoints/" in u:
        t0 = NOW.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=NOW.hour % 3)
        ser = lambda v: {"values": [{"validTime": (t0 + dt.timedelta(hours=3 * k)).isoformat() + "/PT3H", "value": v} for k in range(24)]}
        p = {"updateTime": NOW.isoformat(), "windSpeed": ser(20), "windGust": ser(30), "windDirection": ser(300), "waveHeight": ser(1.2), "wavePeriod": ser(9)}
        return await route.fulfill(status=200, body=json.dumps({"properties": p}), headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"})
    m = re.search(r"/zones/coastal/(PZZ\d+)/forecast", u)
    if m:
        asked["zones"].append(m.group(1))
        body = {"properties": {"updated": NOW.isoformat(), "periods": [{"name": "Tonight", "detailedForecast": f"Test forecast for {m.group(1)}. Seas 4 ft."}]}}
        return await route.fulfill(status=200, body=json.dumps(body), headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"})
    m = re.search(r"/stations/(\w+)/observations/latest", u)
    if m:
        asked["stations"].append(m.group(1))
        p = {"timestamp": NOW.isoformat(), "windSpeed": {"value": 18.52}, "windDirection": {"value": 270}, "windGust": {"value": None}, "visibility": {"value": 16000}, "textDescription": "Clear"}
        return await route.fulfill(status=200, body=json.dumps({"properties": p}), headers={"content-type": "application/geo+json", "access-control-allow-origin": "*"})
    await route.fulfill(status=404, body="{}", headers={"access-control-allow-origin": "*"})

async def coops(route):
    u = route.request.url; st = (re.search(r"station=(\w+)", u) or [None, None])[1]
    if "product=predictions" in u:
        asked["tides"].append(st); day0 = NOW - dt.timedelta(days=1); pr = []
        for k in range(16):   # a high and a low every ~6 h 12 m, Pacific clock
            t = (day0 - dt.timedelta(hours=8)) + dt.timedelta(minutes=372 * k)
            pr.append({"t": t.strftime("%Y-%m-%d %H:%M"), "v": "4.5" if k % 2 else "0.8", "type": "H" if k % 2 else "L"})
        return await route.fulfill(status=200, body=json.dumps({"predictions": pr}), headers={"content-type": "application/json", "access-control-allow-origin": "*"})
    if "product=wind" in u:
        asked["stations"].append(st)
        body = {"data": [{"t": NOW.strftime("%Y-%m-%d %H:%M"), "s": "9.0", "d": "270", "g": "12.0", "f": "0,0"}]}
        return await route.fulfill(status=200, body=json.dumps(body), headers={"content-type": "application/json", "access-control-allow-origin": "*"})
    await route.fulfill(status=200, body="{}", headers={"content-type": "application/json", "access-control-allow-origin": "*"})

async def wind_json(route):   # the committed wind file, its frames moved to start this 3-hour period (so the strip has a forecast to show)
    r = await route.fetch(); d = await r.json()
    t0 = NOW.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=NOW.hour % 3)
    def shift(ts):
        a = dt.datetime.fromisoformat(ts[0]); return [(dt.datetime.fromisoformat(x) - a + t0).isoformat() for x in ts]
    d["t"] = shift(d["t"])
    if d.get("far"): d["far"]["t"] = shift(d["far"]["t"])
    d["built"] = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
    await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx); await ctx.add_init_script(SEED)
        await ctx.route("https://api.weather.gov/**", nws); await ctx.route("https://api.tidesandcurrents.noaa.gov/**", coops); await ctx.route("**/data/wind.json*", wind_json)
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(2500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)

        opts = await pg.evaluate("[...document.querySelectorAll('#port2 option')].map(o => [o.value, o.textContent])")
        names = [o[1] for o in opts]
        check("picker_north_to_south", len(opts) == 13 and names[0] == "Santa Barbara" and names[-1] == "Ensenada"
              and names.index("Ventura") < names.index("Marina del Rey") < names.index("Long Beach") < names.index("Dana Point Harbor") < names.index("Point Loma"), names)
        check("old_values_kept", dict((n, v) for v, n in opts).get("Dana Point Harbor") == "0" and dict((n, v) for v, n in opts).get("Point Loma") == "3"
              and await pg.evaluate("document.querySelector('#port2').value") == "0", opts)

        async def pick(name):
            for k in asked: asked[k].clear()
            await pg.select_option("#port2", label=name); await pg.wait_for_timeout(2500)
        box = lambda sel: pg.evaluate(f"(() => {{ const e = document.querySelector('{sel}'); return e ? {{ hidden: e.hidden || !e.offsetParent, text: e.textContent }} : null; }})()")

        # Santa Barbara
        await pick("Santa Barbara")
        check("sb_tide_station", "9411340" in asked["tides"], asked["tides"])
        check("sb_zones", set(asked["zones"]) >= {"PZZ650", "PZZ673"} and not set(asked["zones"]) & {"PZZ740", "PZZ745"}, asked["zones"])
        pt = asked["points"][-1] if asked["points"] else None
        check("sb_forecast_point_out_to_sea", pt is not None and abs(pt[0] - (34.404 - 3 / 60)) < 0.002 and abs(pt[1] + 119.688) < 0.002, asked["points"])
        fc = await box("#fcNote"); mf = await box("#mfText")
        check("sb_forecast_and_zone_text", fc and "NWS forecast for 3 nm off Santa Barbara" in fc["text"] and mf and "Test forecast for PZZ650" in mf["text"], (fc, mf))
        bait, up = await box("#baitBox"), await box("#upBox")
        check("sb_no_bait_no_upwelling", bait and bait["hidden"] and up and up["hidden"], (bait, up))
        await pg.evaluate("window.dispatchEvent(new Event('focus'))"); await pg.wait_for_timeout(500)
        live = await box("#liveWind")
        check("sb_live_wind_up_the_coast", live and ("Santa Barbara" in live["text"] or "Oxnard" in live["text"]) and "Point Loma" not in live["text"] and "La Jolla" not in live["text"], live and live["text"][:300])
        await pg.evaluate("document.querySelector('#nowBox').scrollIntoView({block: 'start'})"); await pg.wait_for_timeout(400)
        await pg.screenshot(path="/tmp/v182_santa_barbara.png", full_page=False)
        nf = await box("#nowFacts")
        check("sb_offshore_wind_is_the_channel_buoy", nf and "East Santa Barbara" in nf["text"] and "Santa Monica Basin" not in nf["text"], nf and nf["text"][:300])
        tn = await box("#tideNote")
        check("sb_tide_note_names_station", tn and "Santa Barbara (station 9411340)" in tn["text"], tn)

        # Long Beach: Dana Point's barge is in range
        await pick("Long Beach")
        bait = await box("#baitBox")
        check("long_beach_bait_box", bait and not bait["hidden"] and "Dana Point" in bait["text"], bait and bait["text"][:200])
        mf = await box("#mfText")   # (Dana Point's zones too, so they may come from the 30-minute saved copy)
        check("long_beach_zones_and_tide", mf and "Test forecast for PZZ655" in mf["text"] and "9410660" in asked["tides"], (mf and mf["text"][:120], asked["tides"]))

        # Ensenada
        await pick("Ensenada")
        check("ensenada_tide_station", "TWC0403" in asked["tides"], asked["tides"])
        check("ensenada_no_nws_point_or_zone", not asked["points"] and not asked["zones"], (asked["points"], asked["zones"]))
        fc = await box("#fcNote"); strip = await pg.evaluate("document.querySelectorAll('#fcStrip .fc:not(.keycol)').length")
        check("ensenada_strip_from_wind_map", fc and "National Hurricane Center" in fc["text"] and "3 nm off Ensenada" in fc["text"] and strip >= 8, (fc, strip))
        mf, chips = await box("#mfText"), await box("#mfZone")
        check("ensenada_no_zone_forecast", mf and "no zone forecast for Mexican waters" in mf["text"] and chips and chips["hidden"], (mf, chips))
        al = await box("#alertBox")
        check("ensenada_mexico_line", al and not al["hidden"] and "Each person needs a Mexican fishing permit. Check Mexico’s boat and entry paperwork before you cross." in al["text"], al)
        bait, up, now = await box("#baitBox"), await box("#upBox"), await box("#nowBox")
        check("ensenada_nothing_from_socal", bait["hidden"] and up["hidden"] and now["hidden"], (bait, up, now))
        cur = await box("#curNow")
        check("ensenada_current_says_what_it_is", cur and (("Navy" in cur["text"] and "No radar reaches" in cur["text"]) or re.search(r"last (hour|[23] hours)", cur["text"]) or "No radar reading" in cur["text"]), cur)
        plan_f = await pg.evaluate("(() => { const k = Object.keys(localStorage).find(k => k.startsWith('sfc.fc.31.')); return k ? JSON.parse(localStorage.getItem(k)).src : null; })()")
        check("ensenada_plan_has_the_forecast", plan_f == "grid", plan_f)

        await pg.evaluate("document.querySelector('#alertBox').scrollIntoView({block: 'start'})"); await pg.wait_for_timeout(400)
        await pg.screenshot(path="/tmp/v182_ensenada.png", full_page=False)
        await pg.evaluate("document.querySelector('#fcBox').scrollIntoView({block: 'start'})"); await pg.wait_for_timeout(400)
        await pg.screenshot(path="/tmp/v182_ensenada_fc.png", full_page=False)
        # an old harbor is unchanged
        await pick("Point Loma")
        check("point_loma_unchanged", set(asked["zones"]) >= {"PZZ740", "PZZ745"} and "TWC0405" in asked["tides"], (asked["zones"], asked["tides"]))
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails or "none")
    sys.exit(1 if fails else 0)
asyncio.run(run())
