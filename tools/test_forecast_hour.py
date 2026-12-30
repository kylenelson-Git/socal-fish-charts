"""The current forecast stands on its own start hour (Dec 26, 2026). The build reads the radar twice, minutes apart: once for the readings, once for the
forecast. When the radar posts an hour in between, or one of the two reads fails, the two files name different hours, and the app threw the good forecast
away ("radar time mismatch", "radar unavailable"): about one half hour in seven, the whole forecast gone from the map, the tapped place and the plan.
Here: a forecast is used whenever its own start hour is good, whatever the reading beside it says; every hour shown is the forecast's own; and one that is
too old, from the future, held over, damaged or not on its own grid is still refused.
    python3 tools/run_gate.py --only test_forecast_hour.py"""
import asyncio, base64, datetime, json, sys
from playwright.async_api import async_playwright
from plan_steps import plan_form, plan_ready
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific; the sample radar and forecast are both from 9 AM (17Z)
T0 = 499169   # that 9 AM, in hours since 1970, as the sample forecast has it
NEAR, OUT = (32.938, -117.628), (33.2, -118.9)   # close in, where the 2 km radar reaches; and far out, where only the 6 km one does
AHEAD = (T0 + 29) * 3600000   # Sat Dec 12, 2 PM
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
iso = lambda h: datetime.datetime.fromtimestamp(h * 3600, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
def fc(by=0, only=None, **put):   # the forecast, started `by` hours later than the sample's; put = fields set on its grids
    def f(d):
        for g in d["grids"]:
            if only and g["name"] != only: continue
            g["t0h"] += by; g.update(put)
        d["t0h"] += by if not only or by < 0 else 0; d["t0"] = iso(d["t0h"]); return d   # (the file's own is the older of its radars')
    return f
def radar(by=0, only=None, **put):   # the readings, their hours moved by `by`
    def f(d):
        for g in d["grids"]:
            if g["name"] not in ("2 km", "6 km") or (only and g["name"] != only): continue
            for k in ("nowStart", "nowEnd", "dayStart", "dayEnd"):
                if g.get(k): g[k] = iso(int(datetime.datetime.strptime(g[k], "%Y-%m-%dT%H:%MZ").replace(tzinfo=datetime.timezone.utc).timestamp()) // 3600 + by)
            g.update(put)
        return d
    return f
LOOK = """([near, out, t]) => { const at = p => { const f = sfcT.fcAt(p[0], p[1], t); return f && !f.baja ? { g: f.g, origin: f.origin / 36e5, lead: f.lead, u: f.u, v: f.v } : null; };
  return { near: at(near), out: at(out) }; }"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(files=None, fix=FIX):
            """files: {name: function(json) -> json, or None for a file that isn't there}"""
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", "cur": "now"})) + ");")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=fix)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for name, f in (files or {}).items():
                async def serve(route, _req=None, f=f):
                    if f is None: await route.fulfill(status=404, body=''); return
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(f(json.loads(await (await route.fetch()).text()))))
                await pg.route(f"**/data/{name}.json*", serve)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body='{"features": []}'))
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_function("() => sfcT.layers.ready() && sfcT.FC !== undefined", timeout=20000); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400); return ctx, pg, errs
        look = lambda pg, t=AHEAD: pg.evaluate(LOOK, [NEAR, OUT, t])
        async def tap(pg, at):   # the panel's words about the current
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", list(at)); await pg.wait_for_timeout(500)
            t = await pg.evaluate("(document.querySelector('#rdCur') || {}).textContent || ''"); await pg.evaluate("document.querySelector('#readout .x').click()"); await pg.wait_for_timeout(200); return " ".join(t.split())
        async def tomorrow(pg):   # the map set to tomorrow, 2 PM, from its own list of days; what the key says, and how many arrows
            if await pg.evaluate("(() => { const b = document.querySelector('#btnFc'); return !!b && b.getAttribute('aria-expanded') !== 'true'; })()"): await pg.click('#btnFc'); await pg.wait_for_timeout(400)   # (from 0.36.81 on, the days are behind Forecast)
            await pg.click('#curDay'); await pg.wait_for_function("() => !/Loading/.test(document.querySelector('#wbShelf').innerText)", timeout=9000)
            b = pg.locator("#wbShelf [data-day='2026-12-12']"); n = await b.count()
            if n: await b.click(); await pg.wait_for_timeout(500)
            return {"offered": n, "note": " ".join((await pg.evaluate("[...document.querySelectorAll('.dnote')].map(e => e.textContent).join(' ')")).split()), "key": " ".join((await pg.evaluate("document.querySelector('#legend').textContent")).split())}
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); [await x.unroute_all(behavior="ignoreErrors") for x in ctx.pages]; await ctx.close()

        # ---- a good forecast beside a reading of another hour, or beside none: used, by its own hour
        good = {"same_hour": ({}, 0),
                "forecast_an_hour_older": ({"currents": radar(1)}, 0),      # the radar's new hour came after the forecast was... or its second read failed
                "forecast_an_hour_newer": ({"curfc": fc(1)}, 1),            # the radar's new hour came between the two reads
                "forecast_two_hours_older": ({"curfc": fc(-2)}, -2),        # 7 AM: 5 h 15 min old
                "reading_kept_from_before": ({"currents": radar(0, reused=True)}, 0),
                "reading_over_6_hours_old": ({"currents": radar(-5)}, 0),
                "no_radar_in_the_readings": ({"currents": lambda d: {**d, "grids": [g for g in d["grids"] if g.get("model")]}}, 0),
                "one_radar_gone_from_the_readings": ({"currents": lambda d: {**d, "grids": [g for g in d["grids"] if g["name"] != "6 km"]}}, 0)}
        for name, (files, by) in good.items():
            ctx, pg, errs = await page(files); s = await look(pg)
            check(f"{name}_the_forecast_is_used", bool(s["near"] and s["out"]) and s["near"]["g"] == "2 km" and s["out"]["g"] == "6 km", s)
            check(f"{name}_from_its_own_hour", all(s[k] and s[k]["origin"] == T0 + by and abs(s[k]["lead"] - (29 - by)) < 1e-9 for k in ("near", "out")), s)
            if await pg.evaluate("sfcT.hourBars.on()"):
                said = f"made from readings to Fri {9 + by} AM."; t = await tap(pg, NEAR)
                check(f"{name}_the_tapped_place_says_that_hour", "First forecast" not in t and said in t, [said, t[:500]])
            else:
                said = f"origin Dec 11, {9 + by} AM PST".replace(" AM", ":00 AM"); t = await tap(pg, NEAR)
                check(f"{name}_the_tapped_place_says_that_hour", "First forecast" in t and said in t, [said, t[:500]])
            m = await tomorrow(pg)
            check(f"{name}_the_map_offers_tomorrow", m["offered"] == 1 and "Current forecast, Sat 2 PM" in m["note"], m)
            check(f"{name}_nothing_said_to_be_missing", "mismatch" not in m["key"] and "unavailable" not in m["key"] and "forecast for Sat 2 PM" in m["key"], m)
            t = await tap(pg, OUT); check(f"{name}_a_tap_on_that_map_too", "Map forecast" in t and said in t and "No 6 km forecast" not in t and "No forecast here" not in t, [said, t[:500]])
            await close(ctx, name, errs)

        # the two radars each by their own hour, neither lent the other's
        ctx, pg, errs = await page({"curfc": fc(-1, only="6 km")}); s = await look(pg)
        check("each_radars_forecast_keeps_its_own_hour", s["near"] and s["out"] and [s["near"]["origin"], s["out"]["origin"]] == [T0, T0 - 1], s); await close(ctx, "own_hours", errs)

        # the arrows are the same forecast as a tapped place: each radar's from its own start hour; and a radar whose forecast runs out of time leaves the map
        ARROWS = """t => { const m = sfcT.fcGrids(t); return Object.entries(m).map(([name, g]) => { let n = 0, off = 0, top = 0;
          for (let k = 0; k < g.nx * g.ny; k++) { if (g.NU[k] === -128) continue; const a = g.lat0 + Math.floor(k / g.nx) * g.dlat, o = g.lon0 + (k % g.nx) * g.dlon, f = sfcT.fcAt(a, o, t); if (!f || f.g !== name) continue;
            n++; top = Math.max(top, Math.hypot(g.NU[k], g.NV[k])); off = Math.max(off, Math.abs(f.u * 100 - g.NU[k]), Math.abs(f.v * 100 - g.NV[k])); } return { name, n, off, top }; }); }"""
        ctx, pg, errs = await page({"curfc": fc(-2, only="6 km")}); a = await pg.evaluate(ARROWS, AHEAD)
        check("arrows_are_each_radars_own_forecast", [g["name"] for g in a] == ["2 km", "6 km"] and all(g["n"] > 300 and g["top"] > 20 and g["off"] <= .51 for g in a), a)
        await pg.clock.fast_forward(50 * 60000); a = await pg.evaluate(ARROWS, AHEAD); s = await look(pg)   # 1:05 PM: the 6 km one, from 7 AM, is over 6 hours old
        check("arrows_drop_a_forecast_that_grew_old_while_open", [g["name"] for g in a] == ["2 km"] and s["near"] and s["out"] is None, [a, s]); await close(ctx, "arrows", errs)

        # tomorrow's trip plan takes its current from the forecast, and names the forecast's hour, not the reading's
        for name, files, said in (("the_same_hour", {}, "Dec 11, 9:00 AM PST"), ("another_hour", {"currents": radar(1)}, "Dec 11, 9:00 AM PST"), ("an_old_reading", {"currents": radar(-5)}, "Dec 11, 9:00 AM PST"), ("an_old_forecast", {"curfc": fc(-3)}, None)):
            ctx, pg, errs = await page(files); now = await pg.evaluate("Date.now()"); ser = lambda v: [[now - now % 86400000 + h * 3600000, 3600000, v] for h in range(80)]
            await pg.evaluate("document.querySelector('.tabs [data-tab=trip]').click()"); await pg.wait_for_timeout(300); await pg.evaluate("sfcT.plan.fix({ t: 66, chl: .5, wx: {} })")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", ["sfc." + await pg.evaluate("sfcT.plan.fcKey()"), json.dumps({"at": now - 3600000, "updated": "2026-12-11T18:00:00+00:00", **{k: ser(v) for k, v in {"wind": 10, "gust": 14, "dir": 270, "wave": .6, "per": 12, "swell": .5, "swellDir": 280}.items()}})])
            await pg.evaluate("document.querySelector(\"#planDays [data-day='2026-12-12']\").click()"); n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.click("#planGo"); await plan_ready(pg, n0)
            shown = " ".join((await pg.evaluate("document.querySelector('#planOut').textContent")).split()); note = shown[shown.find("First spot ·"):][:240] if "First spot ·" in shown else ""
            check(f"plan_beside_{name}", ("forecast" in note and f"origin {said}" in note if said else "No current used here" in note and "origin" not in note), note or shown[:800]); await close(ctx, f"plan_{name}", errs)

        # a score earned beside a reading of one hour is never pinned to a forecast from another
        row = lambda o: {"method": "direct", "grid": "2 km", "variant": "plain", "lead": 29, "observingEnd": o * 3600000, "dir": 91, "n": 500}
        def scored(by):
            def f(d): d = fc(by)(d); d["score"]["near"]["29"] = {**row(T0 + by), "lead": 29 - by}; d["score"]["near"][str(29 - by)] = d["score"]["near"]["29"]; return d
            return f
        for by, want in ((0, True), (1, False)):
            ctx, pg, errs = await page({"curfc": scored(by)}); await tomorrow(pg); t = await tap(pg, NEAR)
            check(f"score_{'with_the_same_hours_reading' if want else 'not_with_another_hours_reading'}", ("91% direction agreement" in t) is want and "Map forecast" in t, t[:500]); await close(ctx, f"score_{by}", errs)

        # ---- a forecast that isn't good on its own is still refused, however good the reading is
        def cut(d):
            for g in d["grids"]: g["p"] = base64.b64encode(base64.b64decode(g["p"])[:-26]).decode()
            return d
        def twice(d): d["grids"] = d["grids"] + [dict(g) for g in d["grids"]]; return d
        bad = {"over_6_hours_old": fc(-3), "far_too_old": fc(-40), "from_the_future": fc(4), "no_start_hour": fc(0, t0h=None), "half_an_hour": fc(0, t0h=T0 + .5), "start_hour_as_words": fc(0, t0h=str(T0)),
               "held": fc(0, held=True), "reused": fc(0, reused=True), "a_status_it_cant_read": fc(0, reused="no"), "whole_file_held": lambda d: {**d, "held": True},
               "another_size_than_its_grid": fc(0, nx=81), "cut_short": cut, "cells_miscounted": fc(0, cells=7), "no_place_on_the_map": fc(0, lat0=None), "a_radar_it_doesnt_know": fc(0, name="9 km"), "the_same_radar_twice": twice}
        for name, f in bad.items():
            ctx, pg, errs = await page({"curfc": f}); s = await look(pg)
            check(f"refused_{name}", s == {"near": None, "out": None}, s)
            t = await tap(pg, NEAR); check(f"refused_{name}_and_the_reading_stays", "Observed current" in t and "First forecast" not in t, t[:400]); await close(ctx, f"refused_{name}", errs)
        ctx, pg, errs = await page({"curfc": fc(-3, only="6 km")}); s = await look(pg)
        check("one_radars_old_forecast_doesnt_take_the_other_down", s["near"] and s["out"] is None, s); await close(ctx, "one_old", errs)

        # the 6 hours are the forecast's own, to the minute, while the app stays open and whatever newer reading is beside it
        ctx, pg, errs = await page({"currents": radar(3)}, fix=FIX.replace(hour=22, minute=57)); s = await look(pg)
        check("just_under_6_hours_is_used", bool(s["near"] and s["out"]), s)
        await pg.clock.fast_forward(4 * 60000); s = await look(pg)
        check("just_over_6_hours_is_not", s == {"near": None, "out": None}, s); await close(ctx, "six_hours", errs)
        ctx, pg, errs = await page(); t = [T0 + 72, T0 + 73]; s = [await look(pg, h * 3600000) for h in t]
        check("its_reach_ends_where_it_did", s[0]["near"] and s[1] == {"near": None, "out": None}, s); await close(ctx, "reach", errs)
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
