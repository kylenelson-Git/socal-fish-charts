"""The map's "Now" current arrows as an estimate for this hour (spec: "Current arrows carried to the present hour", Kyle: "Yes, build it", Dec 26, 2026).
Built switched off (CFG.nowEst in web/app.js). The app's own forecast, asked for the hour it is now instead of a later one; nothing new is downloaded.
Radar near shore reaches every 2 km, offshore every 6 km; each is carried from its own newest hour, at most 18 hours.
    python3 tools/run_gate.py --only test_now_est.py        (ONLY=ages,looks runs those parts)"""
import asyncio, base64, datetime, json, os, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
from plan_steps import plan_form, plan_ready
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('NOW_SHOTS', '/tmp/now-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # Fri Dec 11, 12:15 PM Pacific; the sample radar and forecast are both from 9 AM (17Z)
T0, NOON = 499169, 499172   # that 9 AM and this noon, in hours since 1970
NEAR, FAR = (32.938, -117.628), (33.2, -118.9)   # close in, where the 2 km radar reaches; and far out, where only the 6 km one does
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "low": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
iso = lambda h: datetime.datetime.fromtimestamp(h * 3600, UTC).strftime("%Y-%m-%dT%H:%MZ")
def clock(h, day=False):   # "9 AM", with the weekday when asked or when it isn't today (the sample's Friday)
    t = datetime.datetime.fromtimestamp(h * 3600, UTC) - datetime.timedelta(hours=8); return (t.strftime("%a ") if day or t.day != 11 else "") + f"{t.hour % 12 or 12} {'AM' if t.hour < 12 else 'PM'}"
def fc(by=0, only=None, **put):   # the forecast, started `by` hours later than the sample's; put = fields set on its grids
    def f(d):
        for g in d["grids"]:
            if only and g["name"] != only: continue
            g["t0h"] += by; g.update(put)
        d["t0h"] = min(g["t0h"] for g in d["grids"]) if all(isinstance(g["t0h"], int) for g in d["grids"]) else d["t0h"]; d["t0"] = iso(d["t0h"]); return d
    return f
def radar(by=0, only=None, **put):   # the readings, their hours moved by `by`
    def f(d):
        for g in d["grids"]:
            if g["name"] not in ("2 km", "6 km") or (only and g["name"] != only): continue
            for k in ("nowStart", "nowEnd", "dayStart", "dayEnd"):
                if g.get(k): g[k] = iso(int(datetime.datetime.strptime(g[k], "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC).timestamp()) // 3600 + by)
            g.update(put)
        return d
    return f
def quiet(hours, only=None):   # every place last heard from `hours` before its radar's newest hour
    def f(d):
        for g in d["grids"]:
            if not only or g["name"] == only: g["ago"] = base64.b64encode(bytes([hours]) * (g["nx"] * g["ny"])).decode()
        return d
    return f
KEY = "document.querySelector('#legend').textContent.replace(/\\s+/g, ' ')"
SHELF = """(() => { const s = document.querySelector('#wbShelf'), box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, all = [...s.querySelectorAll('button')].filter(e => e.getBoundingClientRect().width);
  return { rows: [...s.querySelectorAll('h6')].map(h => [h.textContent, [...h.nextElementSibling.querySelectorAll('button')].map(b => [b.firstChild.textContent, b.lastElementChild.textContent, b.getAttribute('aria-pressed') === 'true'])]),
    cut: all.filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.textContent), out: all.filter(e => { const [l, t, r, b] = box(e); return l < 0 || r > innerWidth || t < 0 || b > innerHeight; }).map(e => e.textContent) }; })()"""

async def main():
    only = [x for x in os.environ.get('ONLY', '').split(',') if x]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(files=None, fix=FIX, on=True, vp=(390, 844), state=None, view=((33.0, -118.3), 9), dsf=1):
            """files: {name: function(json) -> json, or None for a file that isn't there}"""
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=dsf, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", "cur": "now", **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.asked = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); pg.on("request", lambda r: pg.asked.append(r.url)); await pg.clock.install(time=fix)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for name, f in (files or {}).items():
                async def serve(route, _req=None, f=f):
                    if f is None: await route.fulfill(status=404, body=''); return
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(f(json.loads(await (await route.fetch()).text()))))
                await pg.route(f"**/data/{name}.json*", serve)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"type": "FeatureCollection", "updated": fix.isoformat(), "features": []})))
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_function("() => sfcT.layers.ready() && sfcT.FC !== undefined", timeout=20000); await pg.wait_for_timeout(500)
            if on is not None: await pg.evaluate("on => sfcT.nowEst.on(on)", on)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("([c, z]) => { sfcT.map.setView(c, z, { animate: false }); }", list(view)); await pg.wait_for_timeout(300); return ctx, pg, errs
        drawn = lambda pg: pg.evaluate("sfcT.nowEst.drawn()")   # every arrow on the map: { lat, lon, u, v (m/s), kind: 'read' measured, 'est' carried to now, 'model', 'fc' a later hour }
        kinds = lambda a: {k: sum(x["kind"] == k for x in a) for k in ("read", "est", "model", "fc")}
        async def tap(pg, at):
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", list(at)); await pg.wait_for_timeout(400)
            t = await pg.evaluate("(document.querySelector('#rdCur') || {}).textContent || ''"); await pg.evaluate("document.querySelector('#readout .x').click()"); await pg.wait_for_timeout(150); return " ".join(t.split())
        async def key(pg): return " ".join((await pg.evaluate(KEY)).split())
        async def shelf(pg):
            if await pg.evaluate("document.querySelector('#btnFc').getAttribute('aria-expanded') !== 'true'"): await pg.click('#btnFc'); await pg.wait_for_timeout(300)
            if await pg.evaluate("document.querySelector('#wbShelf').hidden"): await pg.click('#curDay')
            await pg.wait_for_function("() => !document.querySelector('#wbShelf').hidden && !/Loading/.test(document.querySelector('#wbShelf').textContent)", timeout=9000); return await pg.evaluate(SHELF)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); [await x.unroute_all(behavior="ignoreErrors") for x in ctx.pages]; await ctx.close()
        # how far each carried arrow is from the app's own forecast for that place and hour, worked out by fcAt (cm/s); None where fcAt has nothing direct
        OFF = "([list, t]) => list.map(x => { const f = sfcT.fcAt(x.lat, x.lon, t); return f && !f.near && !f.baja ? Math.max(Math.abs(f.u - x.u), Math.abs(f.v - x.v)) * 100 : null; })"

        async def off():
            ctx, pg, errs = await page(on=None); a = await drawn(pg); k = kinds(a)
            check("it_ships_switched_off", await pg.evaluate("sfcT.nowEst.on()") is False, None)
            check("off_the_arrows_are_the_reading_and_the_model", k["read"] > 60 and k["model"] > 5 and not k["est"] and not k["fc"], k)
            t = await tap(pg, NEAR); check("off_the_tapped_place_is_as_before", "Observed current" in t and "stimated" not in t, t[:300]); check("off_the_key_is_as_before", "Current now:" in await key(pg) and "stimated" not in await key(pg), await key(pg))
            s = await shelf(pg); check("off_the_days_are_as_before", s["rows"][0][0] == "Measured by radar" and s["rows"][0][1][-1][0] == "Now", s["rows"]); await close(ctx, "off", errs)

        async def arrows():
            for z, at in ((8, (33.0, -118.3)), (9, (33.0, -118.3)), (10, (32.9, -117.7)), (11, (33.2, -118.8)), (12, (32.9, -117.5))):
                ctx, pg, errs = await page(view=(at, z)); n = len(pg.asked); a = await drawn(pg); e = [x for x in a if x["kind"] == "est"]; o = await pg.evaluate(OFF, [e, NOON * 3600000])
                check(f"zoom_{z}_arrows_are_carried", len(e) > (20 if z > 10 else 60), kinds(a))
                check(f"zoom_{z}_each_is_the_forecast_for_this_hour", all(v is not None and v <= .72 for v in o), [max([v or 0 for v in o] or [0]), sum(v is None for v in o)])
                r = [x for x in a if x["kind"] == "read"]; none = await pg.evaluate("l => l.map(x => { const e = sfcT.nowEst.at(x.lat, x.lon); return !!(e && e.est && !e.near); })", r)
                check(f"zoom_{z}_a_reading_shows_only_where_nothing_is_carried", not any(none), [len(r), sum(none)])
                check(f"zoom_{z}_nothing_was_downloaded", not [u for u in pg.asked[n:] if "/data/" in u], pg.asked[n:][:4]); await close(ctx, f"zoom_{z}", errs)
            # the model's arrows keep out of water the radar or its carried hour reaches
            ctx, pg, errs = await page(); a = await drawn(pg); await pg.evaluate("sfcT.nowEst.on(false)"); was = await drawn(pg); mod = lambda l: {(round(x["lat"], 3), round(x["lon"], 3)) for x in l if x["kind"] == "model"}
            check("the_model_never_gains_water", mod(a) <= mod(was) and len(mod(a)) > 3, [len(mod(a)), len(mod(was))]); await close(ctx, "model", errs)

        async def ages():
            for h in range(20):   # carried h hours, the reading from the same radar hour
                ctx, pg, errs = await page({"curfc": fc(NOON - h - T0), "currents": radar(NOON - h - T0)}); a = await drawn(pg); k = kinds(a); t = await tap(pg, NEAR); ky = await key(pg); said = clock(NOON - h)
                if h <= 18:
                    f = await pg.evaluate("([a, o]) => { const e = sfcT.nowEst.at(a, o); return e && [e.est, e.lead, e.g]; }", list(NEAR))
                    check(f"age_{h}_is_carried", k["est"] > 60 and f == [True, h, "2 km"], [k, f])
                    check(f"age_{h}_the_key_names_the_radars_hour", f"Current estimated for now from radar at {said}:" in ky and "Dashed: not measured" in ky and "stale" not in ky, ky)
                    way = "Estimated from the coastal radar’s" if h == 0 else f"Carried forward {h} hour{'' if h == 1 else 's'} from the coastal radar at"
                    check(f"age_{h}_the_tapped_place_says_how_far", t.startswith("Now, estimated · ") and f"{way} {said}" in t and "Not measured." in t, t[:330])
                    check(f"age_{h}_then_the_last_reading", f"Last radar average here, the 3 hours to {said}: " in t and (f"{h} hour{'' if h == 1 else 's'} old" if h else "this hour") in t, t[:430])
                else:
                    a = await drawn(pg); await pg.evaluate("sfcT.nowEst.on(false)"); check("past_18_hours_the_map_is_as_today", a == await drawn(pg) and not k["est"] and "stimated" not in ky and "stimated" not in t and "No radar reading here." in t, [k, ky, t[:200]])
                await close(ctx, f"age_{h}", errs)

        async def turn():
            ctx, pg, errs = await page({"curfc": fc(0)}); await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", list(NEAR)); await pg.wait_for_timeout(600); a = await drawn(pg); say = "document.querySelector('#rdCur').textContent.replace(/\\s+/g, ' ')"
            check("before_the_hour_it_says_3", "Carried forward 3 hours" in await pg.evaluate(say), await pg.evaluate(say)); await pg.evaluate("window.__n = 0; const l = sfcT.curL, was = l.redraw; l.redraw = function () { window.__n++; return was.call(this); };")
            await pg.clock.fast_forward(44 * 60000); await pg.wait_for_timeout(300); check("within_the_hour_nothing_moves", await drawn(pg) == a and "Carried forward 3 hours" in await pg.evaluate(say), await pg.evaluate(say)); n = await pg.evaluate("window.__n")
            await pg.clock.fast_forward(2 * 60000); await pg.wait_for_timeout(300); t = await pg.evaluate(say)   # 1:01 PM
            check("the_hour_turns_while_its_open_the_place_moves_on", "Carried forward 4 hours" in t, t[:300]); check("and_the_map_is_drawn_again_by_itself", await pg.evaluate("window.__n") > n, None)
            a2 = await drawn(pg); e = [x for x in a2 if x["kind"] == "est"]; o = await pg.evaluate(OFF, [e, (NOON + 1) * 3600000]); check("the_arrows_are_the_new_hours", a2 != a and len(e) > 60 and all(v is not None and v <= .72 for v in o), max(v or 0 for v in o))
            await close(ctx, "turn", errs)
            ctx, pg, errs = await page({"curfc": fc(NOON - 18 - T0), "currents": radar(NOON - 18 - T0)}); ok = kinds(await drawn(pg))["est"] > 60; await pg.clock.fast_forward(46 * 60000); await pg.wait_for_timeout(300)
            check("it_stops_at_18_hours_while_open", ok and not kinds(await drawn(pg))["est"] and "Current now" in await key(pg), await key(pg)); await close(ctx, "stop", errs)

        async def two():   # two radars at two hours, or one of them only
            ctx, pg, errs = await page({"curfc": fc(-1, only="6 km")}); k = await key(pg); a, o = await tap(pg, NEAR), await tap(pg, FAR)
            check("two_hours_are_both_named", "from radar at 9 AM near shore, 8 AM offshore:" in k, k); check("each_place_says_its_own_radars_hour", "3 hours from the coastal radar at 9 AM" in a and "4 hours from the coastal radar at 8 AM" in o, [a[:200], o[:200]]); await close(ctx, "two", errs)
            ctx, pg, errs = await page({"curfc": fc(-20, only="6 km"), "currents": radar(-8, only="6 km")}); k = await key(pg); o = await tap(pg, FAR); d = kinds(await drawn(pg))
            check("one_radar_alone_is_named_for_its_water", "from radar at 9 AM near shore:" in k and "6 km stale" in k and "2 km" not in k, k); check("the_others_water_is_as_today", "Now, estimated" not in o and d["est"] > 5 and d["model"] > 5, [o[:200], d]); await close(ctx, "one", errs)
            ctx, pg, errs = await page({"curfc": fc(-20, only="6 km")}); k = await key(pg); o = await tap(pg, FAR); d = kinds(await drawn(pg))
            check("a_good_reading_stands_where_nothing_is_carried", o.startswith("Observed current") and d["read"] > 5 and d["est"] > 5, [o[:200], d]); check("and_the_key_says_which_is_which", "Solid: measured at 9 AM" in k and "Dashed: not measured" in k, k); await close(ctx, "solid", errs)
            ctx, pg, errs = await page({"curfc": fc(-14), "currents": radar(-14)}); k = await key(pg)   # 7 PM the evening before
            check("a_radar_hour_of_another_day_names_the_day", "from radar at Thu 7 PM:" in k, k); t = await tap(pg, NEAR); check("in_the_tapped_place_too", "Carried forward 17 hours from the coastal radar at Thu 7 PM" in t and "Last radar average here, the 3 hours to Thu 7 PM" in t, t[:400]); await close(ctx, "day", errs)

        async def silent():   # a place whose own radar went quiet while the rest of the grid reports
            ctx, pg, errs = await page({"curfc": quiet(5)}); t = await tap(pg, NEAR); check("a_quiet_place_is_still_carried_and_says_when_it_was_heard", t.startswith("Now, estimated · ") and "Carried forward 8 hours. The coastal radar last heard this spot at 4 AM. Not measured." in t, t[:400])
            check("the_key_keeps_the_radars_hour", "from radar at 9 AM:" in await key(pg), await key(pg)); await close(ctx, "quiet", errs)
            ctx, pg, errs = await page({"curfc": quiet(1)}); t = await tap(pg, NEAR); check("an_hour_missed_is_not_called_quiet", "Carried forward 3 hours from the coastal radar at 9 AM" in t and "last heard" not in t, t[:300]); await close(ctx, "missed", errs)
            ctx, pg, errs = await page({"curfc": quiet(13)}); a = await drawn(pg); check("over_12_hours_quiet_isnt_carried", not kinds(a)["est"] and "Observed current" in await tap(pg, NEAR), kinds(a)); await close(ctx, "mute", errs)
            ctx, pg, errs = await page({"curfc": lambda d: quiet(12)(fc(-6)(d))}); check("nor_over_18_hours_in_all", not kinds(await drawn(pg))["est"], kinds(await drawn(pg))); await close(ctx, "both", errs)
            bad = lambda d: {**d, "grids": [{**g, "ago": "AAAA"} for g in d["grids"]]}
            ctx, pg, errs = await page({"curfc": bad}); check("hours_it_cant_read_are_never_guessed", not kinds(await drawn(pg))["est"], kinds(await drawn(pg))); await close(ctx, "bad_ago", errs)

        async def seen(pg):   # all it says of the current, with the map where it started (a tap moves it)
            await pg.evaluate("sfcT.map.setView([33, -118.3], 9, { animate: false }); 0"); await pg.wait_for_timeout(300); return [await drawn(pg), await key(pg), await tap(pg, NEAR), (await shelf(pg))["rows"]]
        async def refused():   # nothing good to carry: the map, the key, the place and the days are as they are with the switch off
            cut = lambda d: {**d, "grids": [{**g, "p": base64.b64encode(base64.b64decode(g["p"])[:-26]).decode()} for g in d["grids"]]}
            for name, files, fix in (("no_forecast", {"curfc": None}, FIX), ("damaged", {"curfc": cut}, FIX), ("from_the_future", {"curfc": fc(4)}, FIX), ("held", {"curfc": fc(0, held=True)}, FIX), ("whole_file_held", {"curfc": lambda d: {**d, "held": True}}, FIX), ("no_start_hour", {"curfc": fc(0, t0h=None)}, FIX),
                                     ("the_phones_clock_is_behind_the_radar", {}, FIX - datetime.timedelta(hours=9)), ("the_phones_clock_is_two_days_ahead", {}, FIX + datetime.timedelta(hours=48))):
                ctx, pg, errs = await page(files, fix=fix); got = await seen(pg); await pg.evaluate("sfcT.nowEst.on(false)"); await pg.wait_for_timeout(200); want = await seen(pg)
                check(f"{name}_is_as_today", got == want and "stimated" not in str(got[1:]), [[g == w for g, w in zip(got, want)], got[1:], want[1:]]); await close(ctx, name, errs)
            ctx, pg, errs = await page({"currents": None}); t = await tap(pg, NEAR); check("without_the_readings_file_it_is_still_carried", kinds(await drawn(pg))["est"] > 60 and t.startswith("Now, estimated") and "No radar reading here in the last hours." in t, t[:300]); await close(ctx, "no_readings", errs)

        async def others():   # other times and depths don't change
            same = [("the_24_hour_average", "sfcT.layers.S.cur = 'day'"), ("tomorrow", "sfcT.ahead.cur('2026-12-12', 14)"), ("a_past_day", "sfcT.ahead.cur('2026-12-10', 14)"), ("below_the_surface", "sfcT.layers.S.curDepth = 50")]
            for name, js in same:
                ctx, pg, errs = await page(); await shelf(pg); got = []
                for on in (True, False): await pg.evaluate(f"on => {{ sfcT.nowEst.on(on); {js}; sfcT.layers.apply(); }}", on); await pg.wait_for_timeout(250); got.append([await drawn(pg), await key(pg)])
                check(f"{name}_is_unchanged", got[0] == got[1] and len(got[0][0]) > 20 and not kinds(got[0][0])["est"], [len(got[0][0]), kinds(got[0][0]), got[0][1][:300], got[1][1][:300]]); await close(ctx, name, errs)
            ctx, pg, errs = await page({"curfc": fc(-5), "currents": radar(-5)}); s = await shelf(pg)   # 8 hours old: carried to now, but no later hour is offered
            check("a_later_hour_keeps_its_6_hour_limit", kinds(await drawn(pg))["est"] > 60 and [r[0] for r in s["rows"]] == ["Measured by radar", "Estimated now"] and [x[0] for x in s["rows"][1][1]] == ["Now"], s["rows"]); await close(ctx, "later", errs)

        async def measured():   # the last measured map, one tap away
            ctx, pg, errs = await page(); await pg.evaluate("sfcT.nowEst.on(false)"); want = await drawn(pg); await pg.evaluate("sfcT.nowEst.on(true)"); s = await shelf(pg)
            check("the_days_say_what_is_measured_and_what_is_not", s["rows"][0][0] == "Measured by radar" and s["rows"][0][1][-1] == ["Radar", "9 AM", False] and s["rows"][1][0] == "Estimated now, then forecast" and s["rows"][1][1][0] == ["Now", "Est.", True], s["rows"])
            b_ = pg.locator("#wbShelf [data-day='read']")
            if not await b_.count(): check("the_last_measured_map_is_offered", False, s["rows"]); await ctx.close(); return
            await b_.click(); await pg.wait_for_timeout(400); a = await drawn(pg); k = await key(pg)
            check("a_tap_shows_the_last_measured_map", a == want and kinds(a)["est"] == 0, kinds(a)); check("and_the_key_says_so", "Current measured, 9 AM:" in k and "estimated" not in k, k)
            check("the_button_names_it", "Radar" in await pg.evaluate("document.querySelector('#curDay').textContent") and "9 AM" in await pg.evaluate("document.querySelector('#curDay').textContent"), await pg.evaluate("document.querySelector('#curDay').textContent"))
            t = await tap(pg, NEAR); check("a_tap_there_leads_with_the_reading_then_now", t.startswith("Observed current") and "Now, estimated" in t, t[:400])
            await pg.click("#btnFc"); await pg.wait_for_timeout(200); f = await pg.evaluate("[document.querySelector('#btnFc').textContent, document.querySelector('#fcNow').hidden]"); check("folded_the_forecast_button_names_it_with_now_beside", "Radar 9 AM" in f[0] and f[1] is False, f)
            await pg.click("#fcNow"); await pg.wait_for_timeout(300); check("now_brings_the_estimate_back", kinds(await drawn(pg))["est"] > 60 and "estimated for now" in await key(pg), await key(pg))
            await shelf(pg); await pg.locator("#wbShelf [data-day='read']").click(); await pg.wait_for_timeout(200); await shelf(pg); await pg.locator("#wbShelf [data-day='2026-12-12']").click(); await pg.wait_for_timeout(300); await pg.locator("#wbShelf [data-day='']").click(); await pg.wait_for_timeout(300)
            check("another_day_and_back_is_the_estimate", kinds(await drawn(pg))["est"] > 60, await key(pg)); await close(ctx, "measured", errs)
            ctx, pg, errs = await page({"currents": radar(-6), "curfc": fc(-1)}); s = await shelf(pg); check("a_reading_too_old_to_show_isnt_offered", not [x for r in s["rows"] for x in r[1] if x[0] == "Radar"], s["rows"]); await close(ctx, "old_reading", errs)
            ctx, pg, errs = await page(); await shelf(pg); await pg.locator("#wbShelf [data-day='read']").click(); await pg.clock.fast_forward(3 * 3600000); await pg.wait_for_timeout(300); check("when_the_reading_grows_old_the_map_goes_back_to_now", kinds(await drawn(pg))["est"] > 60 and "estimated for now" in await key(pg), await key(pg)); await close(ctx, "grew_old", errs)

        async def agree():   # the map, the crosshair, Home, the page Today and the plan say the same current for the same place
            ctx, pg, errs = await page(); h = await pg.evaluate("(() => { const q = sfcT.nowEst.harbor(1.5); return [q.lat, q.lng]; })()"); w = await pg.evaluate("([a, o]) => { const e = sfcT.nowEst.at(a, o), d = sfcT.curDesc(e); return [e.est, d.word, d.kn.toFixed(1), d.comp]; }", h)
            t = await tap(pg, h); c = await pg.evaluate("sfcT.home.lineCells().cells.find(c => c.label === 'Current')"); s = await pg.evaluate("sfcT.home.lineCells().sentence"); n = " ".join((await pg.evaluate("document.querySelector('#curNow').textContent")).split())
            check("the_harbors_water_is_carried", w[0] is True, w); check("the_tapped_place_says_it", w[1] in t[:120] and (w[1] == "Slack" or f"{w[2]} kn toward {w[3]}" in t[:140]), [w, t[:200]])
            check("home_says_the_same_estimated", c["value"] == w[1].upper() and c["sub2"] == "Estimated" and (w[1] == "Slack" or c["sub"] == f"Toward {w[3]}") and not c["old"], [w, c]); check("and_aloud", f"current {w[1].lower()}, estimated for now" in s, s)
            check("the_page_today_says_the_same", (w[1] == "Slack" or f"{w[2]} kn toward {w[3]}" in n) and "Estimated for now" in n and "9 AM" in n, [w, n[:300]])
            m = await pg.evaluate("([a, o]) => { sfcT.layers.S.cross = true; sfcT.map.setView([a, o], 11, { animate: false }); }", list(NEAR)); await pg.wait_for_timeout(700); m = await pg.evaluate("(document.querySelector('.hudt') || {}).textContent || ''"); w = await pg.evaluate("([a, o]) => { const c = sfcT.map.getCenter(), d = sfcT.curDesc(sfcT.nowEst.at(c.lat, c.lng)); return [d.word.toLowerCase(), d.kn.toFixed(1)]; }", list(NEAR))
            check("the_crosshair_says_the_same_estimated", f"{w[0]} {w[1]} kn (est.)" in m or (w[0] == "slack" and "slack (est.)" in m), [w, m]); await close(ctx, "agree", errs)
            for name, files, says in (("carried", {}, True), ("carried_past_the_readings_6_hours", {"currents": radar(-6), "curfc": fc(-6)}, True), ("too_old", {"currents": radar(-20), "curfc": fc(-20)}, False)):
                ctx, pg, errs = await page(files); await pg.evaluate("document.querySelector('.tabs [data-tab=trip]').click()"); await pg.wait_for_timeout(300); await pg.evaluate("sfcT.plan.fix({ t: 66, chl: .5, wx: {} })"); await pg.evaluate("document.querySelector(\"#planDays [data-day='2026-12-11']\").click()"); await pg.wait_for_timeout(200); n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.click("#planGo"); await plan_ready(pg, n0)
                out = " ".join((await pg.evaluate("document.querySelector('#planOut').textContent")).split()); note = out[out.find("First spot ·"):][:200] if "First spot ·" in out else ""
                check(f"todays_plan_{name}", ("Estimated for Dec 11, 12:00 PM PST" in note and "stale" not in out) if says else ("No current used here" in note and "Estimated for" not in out), note or out[:600])
                if says:
                    await pg.clock.fast_forward(46 * 60000); await pg.wait_for_timeout(300); out = " ".join((await pg.evaluate("document.querySelector('#planOut').textContent")).split()); check(f"todays_plan_{name}_doesnt_ask_to_be_rebuilt_every_hour", "Current data changed" not in out or name != "carried", out[:300])
                await close(ctx, f"plan_{name}", errs)
            # a catch keeps what was measured, never an estimate
            ctx, pg, errs = await page(); c = await pg.evaluate("([a, o]) => { const e = sfcT.curAt(a, o); return !!e && !e.est; }", list(NEAR)); check("a_catch_still_gets_the_reading", c is True, c); await close(ctx, "catch", errs)

        async def looks():   # three kinds of arrow, told apart without color: a dashed shaft isn't measured, a hollow head is a model
            DRAW = """([kind, kn]) => { const c = document.createElement('canvas'); c.width = 240; c.height = 120; const x = c.getContext('2d'); x.scale(3, 3); x.fillStyle = '#1c3f94'; x.fillRect(0, 0, 80, 40); sfcT.nowEst.arrow(x, 40, 20, kn / 1.94384, 0, kind); const d = x.getImageData(0, 60, 240, 1).data, l = [];
              for (let i = 0; i < 240; i++) l.push(Math.round(.299 * d[i * 4] + .587 * d[i * 4 + 1] + .114 * d[i * 4 + 2])); return l; }"""   # the line along the arrow, lightness only
            ctx, pg, errs = await page()
            for kn in (.15, .35, .65, 1.1):
                line = {k: await pg.evaluate(DRAW, [k, kn]) for k in ("read", "est", "model")}; tip = 40 + min(34, 10 + kn * 26) / 2; tail = 40 - min(34, 10 + kn * 26) / 2; ink = {k: max(v) for k, v in line.items()}
                gaps = {k: sum(1 for i in range(int(tail * 3) + 2, int((tip - 6) * 3)) if v[i] < ink[k] * .62) for k, v in line.items()}; mid = {k: v[int((tip - 4.1) * 3)] for k, v in line.items()}
                check(f"at_{kn}_kn_only_the_measured_shaft_is_solid", gaps["read"] == 0 and gaps["est"] >= 3 and gaps["model"] >= 3, gaps); check(f"at_{kn}_kn_only_the_models_head_is_hollow", mid["read"] > ink["read"] * .8 and mid["est"] > ink["est"] * .8 and mid["model"] < ink["model"] * .62, [mid, ink])
            s = {k: await pg.evaluate(DRAW, [k, .05]) for k in ("read", "est", "model")}; half = {k: [v[int(38.6 * 3)] > 180, v[int(41.4 * 3)] > 180] for k, v in s.items()}
            check("slack_water_has_three_marks_too", half == {"read": [True, True], "est": [True, False], "model": [False, False]}, half); await close(ctx, "looks", errs)
            for size, vp in SIZES.items():
                for look, st in LOOKS.items():
                    if look not in ("day", "sun") and size not in ("320", "390", "side"): continue
                    ctx, pg, errs = await page({"curfc": fc(-1, only="6 km")}, vp=vp, state=st, dsf=2)
                    if await pg.evaluate("document.querySelector('#legend').getAttribute('aria-expanded') === 'false'"):
                        await pg.evaluate("document.querySelector('#legend').click()")
                        await pg.wait_for_timeout(200)
                    await still_boxes(pg, "#legend")
                    k = await pg.evaluate("(() => { const l = document.querySelector('#legend'), r = l.getBoundingClientRect(), bad = [...l.querySelectorAll('.lg')].filter(e => { const q = e.getBoundingClientRect(); return q.right > r.right + .5 || e.scrollWidth > e.clientWidth + 1; }).map(e => e.textContent); return { b: [r.left, r.top, r.right, r.bottom], bad, t: l.textContent }; })()")
                    check(f"{size}_{look}_the_key_fits", not k["bad"] and k["b"][0] >= 0 and k["b"][2] <= vp[0] and "estimated for now" in k["t"], k); await pg.screenshot(path=f"{OUT}/key-{size}-{look}.png")
                    await pg.evaluate("document.querySelector('#legend').click()"); s = await shelf(pg); check(f"{size}_{look}_the_days_fit", not s["cut"] and not s["out"] and ["Now", "Est.", True] in s["rows"][1][1], s); await pg.screenshot(path=f"{OUT}/days-{size}-{look}.png"); tops = await pg.evaluate("[...document.querySelectorAll('#wbShelf .fu button')].map(b => Math.round(b.getBoundingClientRect().top))"); check(f"{size}_{look}_now_and_the_days_ahead_share_a_row", len(tops) == 4 and len(set(tops)) == 1, tops)
                    d = await pg.evaluate("(() => { const e = document.querySelector('#curDay'); return [e.textContent, e.scrollWidth > e.clientWidth + 1]; })()"); check(f"{size}_{look}_the_button_fits", "Now" in d[0] and "Est." in d[0] and not d[1], d); await close(ctx, f"{size}_{look}", errs)

        async def cards():   # the page Today's cards as drawn, not only what they're drawn from: at 3 and at 8 hours, and aloud
            for h in (3, 8):
                ctx, pg, errs = await page({"curfc": fc(NOON - h - T0), "currents": radar(NOON - h - T0)}); w = await pg.evaluate("(() => { const q = sfcT.nowEst.harbor(1.5), d = sfcT.curDesc(sfcT.nowEst.at(q.lat, q.lng)); return [d.word, d.comp]; })()")
                await pg.evaluate("sfcT.home.go('plan')"); await pg.wait_for_timeout(400); await pg.click('.hpgtabs [data-pt="today"]'); await pg.wait_for_timeout(500); await pg.screenshot(path=f"{OUT}/cards-{h}.png")
                now, cur = [" ".join((await pg.evaluate("k => { const e = document.querySelector(`[data-card=\"${k}\"] .hcsum`); return e ? e.textContent.replace(/([a-z])([A-Z])/g, '$1 $2') : ''; }", k)).split()) for k in ("now", "cur")]   # (the first card has no current in it)
                check(f"{h}_hours_on_the_card_says_the_way_and_estimated", f"Toward {w[1]}" in cur and "stimated" in cur and "old" not in cur, [w, now, cur])
                s = await pg.evaluate("sfcT.home.lineCells().sentence"); check(f"{h}_hours_on_the_sentence_ends_once", s.endswith("Not measured.") and ".." not in s, s)
                fit = await pg.evaluate("[...document.querySelectorAll('[data-card=cur] .hcsum *')].every(e => e.scrollWidth <= e.clientWidth + 1)"); check(f"{h}_hours_on_the_card_fits", fit, None); await close(ctx, f"cards_{h}", errs)
            ctx, pg, errs = await page({"currents": None}); check("without_the_readings_file_the_current_box_shows_too", "Estimated for now" in await pg.evaluate("document.querySelector('#curBox').hidden ? '' : document.querySelector('#curNow').textContent"), None); await close(ctx, "box", errs)

        async def newer():   # a forecast left behind by the readings doesn't cover a newer measurement; an hour or two behind is the usual timing
            for lag, says in ((1, True), (2, True), (3, False), (12, False)):
                ctx, pg, errs = await page({"curfc": fc(-lag)}); k = kinds(await drawn(pg)); t = await tap(pg, NEAR); check(f"{lag}_hours_behind_the_reading_it_is_{'carried' if says else 'left out'}", (k["est"] > 60 and t.startswith("Now, est")) if says else (not k["est"] and k["read"] > 60 and t.startswith("Observed") and "estimated for now" not in await key(pg)), [k, t[:200]]); await close(ctx, f"newer_{lag}", errs)

        async def across():   # the other radar's newer reading isn't covered either: the 2 km radar and both forecasts 8 hours behind, the 6 km radar just read
            both = lambda d: radar(-8, only="2 km")(d)
            ctx, pg, errs = await page({"curfc": fc(-8), "currents": both}); a = await drawn(pg); e = [x for x in a if x["kind"] == "est"]
            has = "l => l.map(x => { const c = sfcT.curAt(x.lat, x.lon, 'now', 0); return !!c && c.g === '6 km'; })"; bad = await pg.evaluate(has, e); n6 = sum(await pg.evaluate(has, [x for x in a if x["kind"] == "read"]))
            check("no_estimate_covers_the_other_radars_newer_reading", n6 > 40 and not any(bad), [len(e), sum(bad), n6]); t = await tap(pg, NEAR); check("a_tap_there_gives_the_reading", t.startswith("Observed") and "6 km radar" in t, t[:300]); await close(ctx, "across", errs)

        async def edges():   # close in, the key still says it; a dot is a dot for the tap too
            for z in (14, 16):
                ctx, pg, errs = await page(view=(NEAR, z)); k = await key(pg); check(f"zoom_{z}_the_key_still_says_estimated", "estimated for now" in k, k); await close(ctx, f"close_{z}", errs)
            ctx, pg, errs = await page(view=((33.0, -118.3), 10)); e = [x for x in await drawn(pg) if x["kind"] == "est"]
            d = await pg.evaluate("([l, t]) => l.map(x => { const f = sfcT.fcAt(x.lat, x.lon, t); return [Math.hypot(x.u, x.v) * 1.94384 < .1, Math.hypot(f.u, f.v) * 1.94384 < .1]; })", [e, NOON * 3600000]); check("a_slack_dot_is_slack_when_tapped", any(x[0] for x in d) and all(x[0] == x[1] for x in d), [sum(x[0] for x in d), sum(x[0] != x[1] for x in d)]); await close(ctx, "dots", errs)
            ctx, pg, errs = await page({"curfc": fc(NOON - 17 - T0), "currents": None}); box = "document.querySelector('#curBox').hidden ? '' : document.querySelector('#curNow').textContent"; was = await pg.evaluate(box); await pg.clock.fast_forward(2 * 3600000); await pg.wait_for_timeout(400)
            now = await pg.evaluate(box); check("without_the_readings_file_the_estimate_ends_in_the_current_box_too", "Estimated for now" in was and "stimated" not in now, [was[:200], now[:200]]); await close(ctx, "ends", errs)

        async def words():   # what else is said about it
            part = lambda d: {**d, "grids": [{**g, "ago": base64.b64encode(bytes(5 if (k % g["nx"]) % 2 == 0 and (k // g["nx"]) % 2 == 0 else 0 for k in range(g["nx"] * g["ny"]))).decode()} for g in d["grids"]]}
            ctx, pg, errs = await page({"curfc": part}); t = await tap(pg, NEAR); check("one_quiet_neighbor_doesnt_make_the_place_quiet", "Carried forward 3 hours from the coastal radar at 9 AM" in t and "last heard" not in t, t[:300]); await close(ctx, "neighbor", errs)
            ctx, pg, errs = await page(view=((30.0, -117.0), 9)); k = kinds(await drawn(pg)); check("with_no_carried_arrow_on_the_screen_the_key_doesnt_claim_one", not k["est"] and "estimated for now" not in await key(pg), [k, await key(pg)])
            await pg.evaluate("sfcT.map.setView([33, -118.3], 9, { animate: false }); 0"); await pg.wait_for_timeout(500); check("and_says_so_once_the_map_is_moved_to_some", "estimated for now" in await key(pg), await key(pg)); await close(ctx, "none_here", errs)
            ctx, pg, errs = await page({"curfc": quiet(13)}); s = await shelf(pg); check("nor_when_every_place_is_silent", "estimated for now" not in await key(pg) and "Est." not in str(s["rows"]), [await key(pg), s["rows"]]); await close(ctx, "all_silent", errs)
            ctx, pg, errs = await page(state={"mode": "chart"}); await pg.evaluate("sfcT.layers.S.temps = false; sfcT.layers.S.mpa = false; sfcT.layers.S.legMini = true; sfcT.layers.S.mode = 'chart'; sfcT.layers.S.hard = false; sfcT.layers.apply()"); await pg.wait_for_timeout(300)
            f = await pg.evaluate("[document.querySelector('.keystrip') ? document.querySelector('.keystrip').textContent : '', document.querySelector('#btnFc').getAttribute('aria-label')]"); check("folded_the_key_and_the_button_say_estimated", ("Current, est." in f[0] or not f[0].startswith("Current")) and "the current estimated" in f[1], f); await close(ctx, "folded", errs)
            ctx, pg, errs = await page({"curfc": fc(-6), "currents": radar(-6)}); await pg.evaluate("document.querySelector('.tabs [data-tab=trip]').click()"); await pg.wait_for_timeout(300); await pg.evaluate("sfcT.plan.fix({ t: 66, chl: .5, wx: {} })")
            await pg.evaluate("document.querySelector(\"#planDays [data-day='2026-12-11']\").click()"); await pg.wait_for_timeout(200); n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.click("#planGo"); await plan_ready(pg, n0); out = lambda: pg.evaluate("document.querySelector('#planOut').textContent.replace(/\\s+/g, ' ')"); o = await out()
            lifts = [x for x in o.split("·") if "moving water helps" in x or "counted lightly" in x or "the current is moving" in x]; check("the_plans_reasons_say_estimated", all("estimated" in x for x in lifts), lifts)
            await pg.clock.fast_forward(4 * 3600000); await pg.wait_for_timeout(300); o = await out(); check("a_plan_left_open_for_hours_asks_to_be_rebuilt", "Current data changed or expired" in o, o[:300]); await close(ctx, "plan_open", errs)

        async def slider():   # with the hour slider on as well (CFG.hourBars): Now stands on the hour under way, and the hours after it are the forecast
            for size in ("320", "390", "side", "low"):
                ctx, pg, errs = await page(vp=SIZES[size]); await pg.evaluate("sfcT.hourBars.on(true)"); s = await shelf(pg); nm = "document.querySelector('#wbShelf .hrname').textContent"
                check(f"{size}_the_shelf_fits_with_the_slider", not s["cut"] and not s["out"] and await pg.evaluate("!!document.querySelector('#hrSlide')") and await pg.evaluate(nm) == "Now", s)
                was = await drawn(pg); await pg.click("#wbShelf .hr button[data-hr='1']"); await pg.wait_for_timeout(200); a = await drawn(pg); check(f"{size}_a_step_later_is_the_forecast", kinds(a)["fc"] > 5 and not kinds(a)["est"] and await pg.evaluate(nm) == "1 PM", [kinds(a), await pg.evaluate(nm)])
                await pg.click("#wbShelf .hr button[data-hr='-1']"); await pg.wait_for_timeout(200); check(f"{size}_and_back_is_now", await drawn(pg) == was and await pg.evaluate(nm) == "Now", await pg.evaluate(nm))
                await pg.click("#wbShelf [data-day='read']"); await pg.wait_for_timeout(200); await shelf(pg); check(f"{size}_the_measured_map_is_named_there", await pg.evaluate(nm) == "Radar" and not kinds(await drawn(pg))["est"], await pg.evaluate(nm))
                await pg.click("#wbShelf .hr button[data-hr='1']"); await pg.wait_for_timeout(200); await pg.click("#wbShelf .hr button[data-hr='-1']"); await pg.wait_for_timeout(200); check(f"{size}_from_it_the_slider_goes_on_to_now", kinds(await drawn(pg))["est"] > 5, kinds(await drawn(pg))); await close(ctx, f"{size}_slider", errs)

        jobs = {f.__name__: f for f in (off, arrows, ages, turn, two, silent, refused, others, measured, agree, cards, newer, across, edges, words, slider, looks)}
        for name, f in jobs.items():
            if only and not any(name.startswith(x) for x in only): continue
            try: await f()
            except Exception as e: check(f"{name}_ran", False, str(e)[:500])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
