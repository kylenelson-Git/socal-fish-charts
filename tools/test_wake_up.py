"""After sleep, or with the app left open: nothing old reads as now (requirement: the spec's "Tester faults found Dec 23, 2026", W1, W4, W5, W6).
W1 wind, seas and the marine text load again on return, once an hour at most; W4 the Wind view's colors and label are one hour; W5 a saved tide table
serves every day it covers; W6 a reading over 12 hours old isn't shown as now. Made-up forecasts and tides; the local fixture, no outside network.
    python3 tools/run_gate.py --only test_wake_up.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_wake_up.py)"""
import asyncio, datetime as dt, json, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC, PT = dt.timezone.utc, dt.timezone(dt.timedelta(hours=-8))
FIX = dt.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment: Fri Dec 11, 12:15 PM
LA = lambda d, h, m=0: dt.datetime(2026, 12, d, h, m, tzinfo=PT)
H = lambda h: dt.timedelta(hours=h)
SHOTS = os.environ.get("TEST_SHOTS", "")   # a folder: pictures for a person to look at
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
iso = lambda t: t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")


class Net:
    """a made-up Weather Service and tide service; .up False: no signal at all (the app's own data files don't come either)"""
    def __init__(s): s.now, s.up, s.nws, s.tides, s.kn, s.wind, s.calls, s.hold = FIX, True, True, True, lambda t: 6, None, [], None
    def n(s, part): return sum(part in u for u in s.calls)
    async def h(s, r):
        u = r.request.url
        try:
            if u.startswith(BASE):
                if u.endswith("sw.js") or (not s.up and "/data/" in u): return await r.abort()
                if s.wind and "data/wind.json" in u: return await r.fulfill(json=s.wind)
                return await r.continue_()
            J = lambda j: r.fulfill(json=j, headers={"Access-Control-Allow-Origin": "*"})
            nws, tide = "api.weather.gov" in u, "product=predictions" in u
            if nws or tide: s.calls.append(u)
            if s.hold and s.hold[0] in u: await s.hold[1].wait()   # an answer still on its way
            if not s.up or (nws and not s.nws) or (tide and not s.tides) or not (nws or tide): return await r.abort()
            if "/alerts/active" in u: return await J({"type": "FeatureCollection", "updated": iso(s.now), "features": []})
            if "/points/" in u: return await J({"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/SGX/1,1"}})
            if "/gridpoints/" in u:
                t0 = s.now.replace(minute=0, second=0, microsecond=0) - H(6); ser = lambda f: {"values": [{"validTime": iso(t0 + H(i)) + "/PT1H", "value": f(t0 + H(i))} for i in range(168)]}
                return await J({"properties": {"updateTime": iso(s.now - H(1)), "windSpeed": ser(lambda t: s.kn(t) * 1.852), "windGust": ser(lambda t: s.kn(t) * 2), "windDirection": ser(lambda t: 290), "waveHeight": ser(lambda t: .9), "wavePeriod": ser(lambda t: 8)}})
            if "/zones/coastal/" in u: return await J({"properties": {"updated": iso(s.now - H(1)), "periods": [{"name": "Tonight", "detailedForecast": f"W wind {s.kn(s.now)} kt."}] * 4}})
            if tide:
                gmt = "time_zone=gmt" in u; b = dt.datetime.strptime(re.search(r"begin_date=(\d{8})", u).group(1), "%Y%m%d").replace(tzinfo=UTC if gmt else PT); L = []
                for i in range(-200, 200):   # one regular tide, the same in both clocks: every 6 h 12 min from Dec 11, 1:00 AM, high 5 ft, low 1 ft
                    t = LA(11, 1) + i * dt.timedelta(minutes=372)
                    if b <= t < b + H(96): L.append({"t": t.astimezone(UTC if gmt else PT).strftime("%Y-%m-%d %H:%M"), "v": "1.000" if i % 2 else "5.000", "type": "L" if i % 2 else "H"})
                return await J({"predictions": L})
            await r.abort()
        except Exception: pass   # (the page has gone)


BOAT = "[...document.querySelectorAll('#boatList li')].map(e => e.textContent.trim()).find(t => /^Tides/.test(t))"
CELL = "k => { const c = [...document.querySelectorAll('#line > *')].find(e => new RegExp('^\\\\s*' + k, 'i').test(e.innerText)); return c ? c.innerText.replace(/\\s+/g, ' ').trim() : document.querySelector('#line').innerText; }"
STRIP = "[...document.querySelectorAll('#fcStrip .fc:not(.keycol)')].map(e => [e.querySelector('.fd').textContent.trim(), e.querySelector('.ft').textContent, e.querySelector('.fw').textContent.trim()])"
TIDES = "[...document.querySelectorAll('#tideList li')].map(e => e.innerText.replace(/\\s+/g, ' ').trim())"


async def main(more=False):   # more: the two parts test_wake_month.py runs
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def phone(net, port=0, more={}):
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block")
            ls = {"sfc.test": "1", "sfc.ver": '"0.36.71"', "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps({"port": port, "screen": "day"}), **more}
            await ctx.add_init_script("Object.defineProperty(navigator, 'onLine', { get: () => true, configurable: true })"); await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(ls)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            await ctx.route("**/*", net.h); return ctx
        async def opened(ctx, net, when):
            net.now = when; pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300]))
            await pg.clock.set_system_time(when); await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000)
            if net.up: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(1300); return pg
        async def wake(pg, net, when, ms=1500):   # the phone was asleep, and the app is back on screen
            net.now = when; await pg.clock.set_system_time(when); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(ms)
        async def later(pg, net, when, ms=700):   # left open on screen: the clock moves and the app's own half-minute check runs
            net.now = when; await pg.clock.set_system_time(when); await pg.evaluate("sfcT.layers.tick()"); await pg.wait_for_timeout(ms)
        go = lambda pg, s: pg.evaluate("s => sfcT.home.go(s)", s)
        card = lambda pg, k: pg.evaluate("k => document.querySelector(`[data-card=\"${k}\"] .hcsum`).innerText.replace(/\\s+/g, ' ').trim()", k)
        shot = lambda pg, n: pg.screenshot(path=SHOTS + n) if SHOTS else asyncio.sleep(0)

        async def s_wind():
            net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 13)); await go(pg, "plan"); await pg.wait_for_timeout(900)
            first = await pg.evaluate(STRIP); check("1_the_strips_first_column_names_its_day", first and first[0] == ["Fri", "4p", "6"] and first[1][0] == "", first[:2])
            grid, zones = net.n("/gridpoints/"), net.n("/zones/coastal/"); net.kn = lambda t: 28
            await wake(pg, net, LA(11, 13, 25)); check("1_back_within_the_hour_asks_nothing", net.n("/gridpoints/") == grid and net.n("/zones/coastal/") == zones, net.calls)
            await wake(pg, net, LA(13, 9, 10)); now = await pg.evaluate(STRIP); mf = await pg.evaluate("document.querySelector('#mfText').textContent")
            check("1_two_days_later_the_strip_is_the_new_forecast_from_now", now and now[0] == ["Sun", "10a", "28"] and all(c[2] == "28" for c in now), now[:3]); check("1_and_the_marine_text", "28 kt" in mf, mf[:200])
            nz = net.n("/zones/coastal/") - zones; check("1_with_one_request_for_the_wind_and_one_for_each_zone", net.n("/gridpoints/") - grid == 1 and nz == zones and net.n("/points/") == 1, [net.n("/gridpoints/") - grid, nz, zones])
            await shot(pg, "readings-w1-plan.png"); grid, zones = net.n("/gridpoints/"), net.n("/zones/coastal/")
            await wake(pg, net, LA(13, 9, 40)); check("1_half_an_hour_later_they_are_reused", net.n("/gridpoints/") == grid and net.n("/zones/coastal/") == zones, None)
            await wake(pg, net, LA(13, 10, 15)); check("1_over_an_hour_later_asked_again_once", net.n("/gridpoints/") == grid + 1 and net.n("/zones/coastal/") > zones, net.n("/gridpoints/") - grid)
            net.up = False; await wake(pg, net, LA(13, 23, 30)); now = await pg.evaluate(STRIP); note = await pg.evaluate("document.querySelector('#fcNote').innerText")
            check("1_with_no_signal_hours_gone_by_are_off_the_strip", now and now[0][:2] == ["Mon", "1a"] and "saved copy" in note, [now[:2], note[:160]])
            check("1_the_card_offers_a_new_one", "Tap to load a new one" in await card(pg, "wind"), await card(pg, "wind")); net.up = True; net.kn = lambda t: 17; grid = net.n("/gridpoints/")
            await pg.evaluate("document.querySelector('[data-card=wind] .hcbtn').click()"); await pg.wait_for_timeout(1500); now = await pg.evaluate(STRIP); say = await card(pg, "wind")
            check("1_and_the_tap_loads_it", net.n("/gridpoints/") == grid + 1 and now[0][2] == "17" and "17 kn" in say and "Tap to load" not in say, [net.n("/gridpoints/") - grid, now[:1], say])
            for _ in range(4): await pg.evaluate("document.querySelector('[data-card=wind] .hcbtn').click()"); await pg.wait_for_timeout(150)
            check("1_more_taps_ask_for_nothing_more", net.n("/gridpoints/") == grid + 1, net.n("/gridpoints/") - grid)
            await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(2000); check("1_refresh_asks_once", net.n("/gridpoints/") == grid + 2, net.n("/gridpoints/") - grid)
            check("1_no_errors", not pg.errs, pg.errs); await ctx.close()
            net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 20)); net.kn = lambda t: 28; await wake(pg, net, LA(12, 9)); cell = await pg.evaluate(CELL, "Wind")
            check("1_home_left_open_overnight_shows_the_new_wind", "28 KN" in cell and "Forecast" in cell, cell); await ctx.close()

        async def s_view():   # 5 kn until midnight, 30 kn from there on, left open with no signal
            net = Net(); here = os.path.dirname(os.path.abspath(__file__)); net.wind = json.load(open(os.path.join(here, "fixtures", "data-2026-12-11", "wind.json"))); w = net.wind; T = [dt.datetime.fromisoformat(t.replace("Z", "+00:00")) for t in w["t"]]
            enc = lambda v: chr(35 + v) if 35 + v < 92 else chr(36 + v)
            for k, lo, hi in (("s", 5, 30), ("g", 7, 38), ("w", 4, 20)): w[k] = ["".join(enc(hi if t >= LA(12, 1) else lo) if ord(c) < 127 else c for c in f) for f, t in zip(w[k], T)]
            w.pop("far", None); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 13)); await go(pg, "map"); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); await pg.wait_for_timeout(1500)
            PX = """() => { const o = { calm: 0, gale: 0 }; for (const t of document.querySelectorAll('.leaflet-wind-pane canvas')) { if (!t.width) continue; const d = t.getContext('2d').getImageData(0, 0, t.width, t.height).data;
              for (let i = 0; i < d.length; i += 4 * 97) if (d[i + 3] > 120 && d[i + 3] < 220) { if (d[i + 1] > d[i] && d[i + 1] > d[i + 2]) o.calm++; else if (d[i] > d[i + 1] + 40) o.gale++; } } return o; }"""
            look = lambda: pg.evaluate("document.querySelector('#wxLabel').innerText"); a, px = await look(), await pg.evaluate(PX); check("4_at_first_calm_and_now", "Fri" in a and "now" in a and px["calm"] > 50 and px["gale"] == 0, [a, px])
            all_new = lambda px: px["gale"] > 50 and px["calm"] == 0
            net.up = False; await later(pg, net, LA(12, 5, 30)); a, px = await look(), await pg.evaluate(PX); check("4_left_open_the_colors_and_the_label_move_on_together", a == "Sat 5 AM · forecast from Fri" and all_new(px), [a, px])
            await shot(pg, "readings-w4-wind.png"); await ctx.close()
            net.up = True; ctx = await phone(net); pg = await opened(ctx, net, LA(11, 13)); await go(pg, "map"); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); await pg.wait_for_timeout(1500)
            net.up = False; await pg.clock.set_system_time(LA(12, 5, 30)); await pg.touchscreen.tap(120, 430); await pg.wait_for_timeout(700)   # tapped before the half-minute check
            ro = await pg.evaluate("document.querySelector('#rdWxNow') ? document.querySelector('#rdWxNow').innerText : document.querySelector('#readout').innerText"); px = await pg.evaluate(PX); said = "Sat" in ro
            check("4_a_tap_says_the_hour_the_colors_are", (said and all_new(px)) or ("Fri" in ro and px["gale"] == 0), [ro[:160], px])
            await pg.evaluate("document.querySelector('#readout [aria-label*=Close], #readout .close').click()"); await pg.wait_for_timeout(400); a, px = await look(), await pg.evaluate(PX); check("4_after_the_tap_the_label_and_the_colors_agree", "Sat 5 AM" in a and all_new(px), [a, px])
            await pg.mouse.move(200, 400); await pg.mouse.down(); await pg.mouse.move(200, 150, steps=6); await pg.mouse.up(); await pg.wait_for_timeout(1300); a, px = await look(), await pg.evaluate(PX); check("4_dragged_the_new_squares_match_the_old", "Sat 5 AM" in a and all_new(px), [a, px])
            await pg.evaluate("(() => { const s = document.querySelector('#wxSlider'); s.value = 12; s.dispatchEvent(new Event('input', { bubbles: true })); })()"); a = await look(); await later(pg, net, LA(12, 9)); z = await look()
            check("4_a_picked_hour_stays_picked", a.split(" · ")[0] == z.split(" · ")[0] and "now" not in z, [a, z]); check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_tides():
            net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 20)); HAR = "time_zone=lst_ldt"; await go(pg, "plan"); await pg.wait_for_timeout(500)
            check("5_saved_the_night_before", "today and the next 2 days" in await pg.evaluate(BOAT) and net.n(HAR) == 1, [await pg.evaluate(BOAT), net.n(HAR)])
            net.up = False; await later(pg, net, LA(12, 0, 20)); t = await pg.evaluate(TIDES); boat = await pg.evaluate(BOAT); check("5_past_midnight_with_no_signal_the_app_left_open_keeps_its_tides", len(t) > 3 and "today" in t[0], t); check("5_and_the_offline_card_says_the_days_it_has", boat.endswith("today and tomorrow"), boat)
            net.up = True; await wake(pg, net, LA(12, 0, 45)); boat = await pg.evaluate(BOAT); check("5_with_a_signal_the_next_table_comes", net.n(HAR) == 3 and "today and the next 2 days" in boat, [net.n(HAR), boat])
            await wake(pg, net, LA(12, 3)); await wake(pg, net, LA(12, 6)); check("5_one_table_a_day", net.n(HAR) == 3, net.n(HAR)); check("5_no_errors", not pg.errs, pg.errs); await pg.close(); await ctx.close()
            net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 20)); await pg.close(); await ctx.unroute("**/*")
            async def files_only(r):   # the app's own files come from the phone; no outside signal
                u = r.request.url; await (r.continue_() if u.startswith(BASE) and not u.endswith("sw.js") else r.abort())
            await ctx.route("**/*", files_only)
            for day, words in ((12, "today and tomorrow"), (13, "today")):
                pg = await opened(ctx, net, LA(day, 5)); cell = await pg.evaluate(CELL, "(Next )?tide"); await go(pg, "plan"); await pg.wait_for_timeout(500); t = await pg.evaluate(TIDES); boat = await pg.evaluate(BOAT); note = await pg.evaluate("document.querySelector('#tideNote').innerText")
                check(f"5_opened_on_dec_{day}_with_no_signal_home_has_the_next_tide", re.search(r"HIGH|LOW", cell) and "No data" not in cell, cell); check(f"5_and_plan_on_dec_{day}", len(t) > 1 and "Saved" in note and boat.endswith(", " + words), [t, note, boat])
                if day == 12: await shot(pg, "readings-w5-plan.png")
                await pg.close()
            pg = await opened(ctx, net, LA(14, 5)); await go(pg, "plan"); await pg.wait_for_timeout(500); note = await pg.evaluate("document.querySelector('#tideNote').innerText"); boat = await pg.evaluate(BOAT)
            check("5_a_day_no_table_covers_says_so", await pg.evaluate(TIDES) == [] and re.search("connection|Couldn", note) and "not saved" in boat, [note, boat]); st = await pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.tide.'))[0].split('.')[2]")
            rows = [[int((LA(11, 1) + i * dt.timedelta(minutes=372)).timestamp() * 1000), 1 if i % 2 else 5, 0 if i % 2 else 1] for i in range(-40, 80)]; b0 = dt.datetime(2026, 12, 13, tzinfo=UTC); rows = [q for q in rows if b0.timestamp() * 1000 <= q[0] < (b0 + H(96)).timestamp() * 1000]
            await pg.evaluate("([k, v]) => localStorage.setItem(k, JSON.stringify(v))", [f"sfc.tg.{st}.20261213", rows]); await pg.close(); pg = await opened(ctx, net, LA(14, 5)); await go(pg, "plan"); await pg.wait_for_timeout(500); t = await pg.evaluate(TIDES); boat = await pg.evaluate(BOAT)
            want = [LA(11, 1) + i * dt.timedelta(minutes=372) for i in range(80)]; nxt = next(x for x in want if x >= LA(14, 3)); check("5_a_table_the_plan_saved_serves_too_at_pacific_times", len(t) == 6 and nxt.strftime("%-I:%M %p") in t[0] and boat.endswith(", today and tomorrow"), [t, boat, nxt]); check("5_no_errors_offline", not pg.errs, pg.errs); await ctx.close()

        async def s_buoys():   # the pinned readings are from Fri 10:50 AM
            net = Net(); net.nws = False; ctx = await phone(net, 3); pg = await opened(ctx, net, FIX); await go(pg, "map"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); await pg.wait_for_timeout(1300)
            TAGS = "document.querySelectorAll('.wxicon .wxm').length"; n = await pg.evaluate(TAGS); check("6_todays_readings_are_on_the_wind_view", n > 2, n)
            net.up = False; await later(pg, net, FIX + H(9.5)); check("6_still_there_11_hours_later", await pg.evaluate(TAGS) == n, await pg.evaluate(TAGS))
            await go(pg, "plan"); await pg.wait_for_timeout(400); facts = await pg.evaluate("document.querySelector('#nowFacts').innerText"); check("6_and_on_plan_with_their_age", "Waves" in facts and "h old" in facts, facts)
            await later(pg, net, FIX + H(17)); facts = await pg.evaluate("document.querySelector('#nowFacts').innerText"); qc = await pg.evaluate("document.querySelector('#qcNote').innerText"); check("6_18_hours_old_isnt_plans_conditions_now", facts.strip() == "" and "over 12 hours old" in qc, [facts, qc[:120]])
            await go(pg, "map"); await pg.wait_for_timeout(500); check("6_or_the_wind_views", await pg.evaluate(TAGS) == 0, await pg.evaluate(TAGS)); check("6_where_the_forecast_still_shows", "forecast from Fri" in await pg.evaluate("document.querySelector('#wxLabel').innerText") and await pg.evaluate("document.querySelectorAll('.leaflet-wind-pane canvas').length") > 0)
            await shot(pg, "readings-w6-wind.png"); await go(pg, "home"); await pg.wait_for_timeout(400); w = await pg.evaluate(CELL, "Waves"); check("6_or_homes", "Over 12 h old" in w, w); check("6_no_errors", not pg.errs, pg.errs); await ctx.close()
            net = Net(); net.nws = False; ctx = await phone(net, 3); pg = await opened(ctx, net, FIX); await go(pg, "plan"); await pg.wait_for_timeout(400); net.up = False; await wake(pg, net, FIX + H(24)); facts = await pg.evaluate("document.querySelector('#nowFacts').innerText")
            check("6_woken_a_day_later_with_no_signal", facts.strip() == "", facts); await ctx.close()

        async def s_month():   # exactly a month asleep: the same day of the month isn't the same day (review of Dec 24, finding 9)
            jan = lambda d, h: dt.datetime(2027, 1, d, h, 15, tzinfo=PT)
            for how, back in (("woken", wake), ("left_open", later)):
                net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 12, 15)); a = await pg.evaluate(CELL, "(Next )?tide"); await back(pg, net, jan(11, 12), 2500); cell = await pg.evaluate(CELL, "Tide"); await go(pg, "plan"); await pg.wait_for_timeout(500); t = await pg.evaluate(TIDES)
                check(f"9_{how}_exactly_a_month_later_the_tides_are_there", "No data" not in a and re.search("HIGH|LOW", cell) and "No data" not in cell and len(t) > 3 and "today" in t[0], [a, cell, t]); n = net.n("time_zone=lst_ldt")
                await back(pg, net, jan(11, 14), 1200); check(f"9_{how}_with_one_table_for_the_day", net.n("time_zone=lst_ldt") == n == 2, [n, net.n("time_zone=lst_ldt")]); check(f"9_{how}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_catch():   # a reading over 12 hours old isn't saved as a catch's conditions: the same is saved as with no reading at all (review of Dec 24, finding 4)
            async def saved(hours, readings=True):
                net = Net(); net.nws = False; ctx = await phone(net); await ctx.grant_permissions(["geolocation"]); await ctx.set_geolocation({"latitude": 33.749, "longitude": -119.053, "accuracy": 8})   # at the Santa Monica Basin buoy, read at 10:50 AM
                await ctx.add_init_script("{ const g = Geolocation.prototype; for (const k of ['getCurrentPosition', 'watchPosition']) { const was = g[k]; g[k] = function (ok, ...r) { return was.call(this, p => ok({ coords: p.coords, timestamp: Date.now() }), ...r); }; } }")   # measured now by the page's own clock, which this test moves on (a quick catch takes no position measured hours before it)
                if not readings: await ctx.route("**/data/now.json", lambda r: r.abort())
                pg = await opened(ctx, net, FIX); await go(pg, "map"); await pg.wait_for_timeout(400); net.up = False
                if hours: await wake(pg, net, FIX + H(hours))
                await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(1500); await pg.evaluate("document.querySelector(\"#lfSpecies [data-s='Dorado']\").click()"); await pg.evaluate("document.querySelector('#lfSave').click()")
                for _ in range(40):
                    await pg.wait_for_timeout(300); c = await pg.evaluate("sfcT.catches.length ? sfcT.catches[0] : null")
                    if c and c.get("cond") and "sun" in c["cond"] and "depthFt" in c["cond"]: break
                await pg.wait_for_timeout(600); c = await pg.evaluate("sfcT.catches[0]"); errs = pg.errs; await ctx.close(); check(f"4_no_errors_{hours}_{readings}", not errs, errs); return c["cond"] if c else {}
            READ = ("waves", "wind", "buoy"); c = await saved(0); check("4_a_fresh_reading_is_saved", all(c.get(k) for k in READ) and c["waves"]["ft"] == 4.9, c)
            c = await saved(10); check("4_and_one_11_hours_old", all(c.get(k) for k in READ), c)
            c, none = await saved(36), await saved(36, False); check("4_a_day_and_a_half_old_it_isnt", not any(k in c for k in READ), c); check("4_and_what_is_saved_is_the_same_as_with_no_reading", c == none and c.get("live") is True and "sun" in c, [c, none])

        async def s_mexico():   # Ensenada: its strip comes from the wind map, so the Wind card asks for that again, and nothing of the Weather Service's forecasts
            net = Net(); net.files = []; ports = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "data-2026-12-11", "spots.json")))["ports"]; ctx = await phone(net, next(i for i, q in enumerate(ports) if q.get("mx"))); pg = await opened(ctx, net, FIX)
            pg.on("request", lambda r: net.files.append(r.url)); await go(pg, "plan"); await pg.wait_for_timeout(500); await wake(pg, net, FIX + H(20)); say = await card(pg, "wind"); now = await pg.evaluate(STRIP); net.files.clear()
            await pg.evaluate("document.querySelector('[data-card=wind] .hcbtn').click()"); await pg.wait_for_timeout(900)
            check("1_in_ensenada_the_tap_asks_for_the_wind_map_again", "The newest forecast is 21 hours old." in say and sum("data/wind.json" in u for u in net.files) == 1 and net.n("/gridpoints/") + net.n("/zones/") == 0, [say, net.files]); check("1_and_its_strip_starts_from_now", now and now[0][:2] == ["Sat", "10a"], now[:2])
            check("5_ensenadas_tides_are_there", len(await pg.evaluate(TIDES)) > 3, await pg.evaluate(BOAT)); check("1_no_errors_in_ensenada", not pg.errs, pg.errs); await ctx.close()

        async def s_refresh():   # found by GPT, Dec 26: Refresh tapped, the phone asleep before the last answer, awake two days later: "Forecasts checked just now" about the older ones
            TOAST = "document.querySelector('#toast').innerText.replace(/\\s+/g, ' ')"
            async def told(pg):
                for _ in range(40):
                    t = await pg.evaluate(TOAST)
                    if "update" in t or "Couldn" in t: return t
                    await pg.wait_for_timeout(250)
                return t
            for name, held, asked in (("the_forecast", "/alerts/active", ("/gridpoints/",)), ("the_warnings", "/gridpoints/", ("/alerts/active",))):
                net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 13)); net.hold = (held, asyncio.Event()); net.calls.clear()
                await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(1500); check(f"7_{name}_came_and_the_rest_is_on_its_way", all(net.n(a) for a in asked) and "Refreshing" in await pg.evaluate(TOAST), [net.calls, await pg.evaluate(TOAST)])
                net.now = LA(13, 9); await pg.clock.set_system_time(net.now); net.calls.clear(); ev, net.hold = net.hold[1], None; ev.set(); t = await told(pg)
                check(f"7_{name}_is_asked_for_again_after_a_long_sleep", all(net.n(a) == 1 for a in asked) and "arnings, forecasts and wind checked just now" in t, [net.calls, t]); check(f"7_{name}_no_errors", not pg.errs, pg.errs); await ctx.close()
            # the same with the signal gone by then: nothing is called checked just now
            net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 13)); net.hold = ("/alerts/active", asyncio.Event()); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(1500)
            net.now = LA(13, 9); await pg.clock.set_system_time(net.now); net.up = False; net.hold[1].set(); t = await told(pg); check("7_with_no_signal_by_then_nothing_is_called_checked", "checked just now" not in t and "Couldn’t" in t, t); await ctx.close()
            # a harbor in Mexico: its forecast is the wind map's, so it was checked only if that came
            ports = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "data-2026-12-11", "spots.json")))["ports"]
            for up in (True, False):
                net = Net(); ctx = await phone(net, next(i for i, q in enumerate(ports) if q.get("mx"))); pg = await opened(ctx, net, LA(11, 13)); net.now = LA(11, 13, 12); await pg.clock.set_system_time(net.now)
                if not up: await pg.route("**/data/wind.json*", lambda r: r.abort())
                await pg.evaluate("document.querySelector('[data-refresh]').click()"); t = await told(pg); check(f"7_mexico_{'with' if up else 'without'}_the_wind_map", ("forecasts and wind checked just now" in t) if up else ("check forecasts and wind just now" in t and not re.search("[Ff]orecasts[^.]*checked", t)), t); await ctx.close()
            # and a new wind map that doesn't reach the harbor is no check of its forecast (a full map first, then only its northern part)
            net = Net(); ctx = await phone(net, next(i for i, q in enumerate(ports) if q.get("mx"))); pg = await opened(ctx, net, LA(11, 13)); net.now = LA(11, 13, 12); await pg.clock.set_system_time(net.now)
            async def north(r):
                d = await (await r.fetch()).json(); d["lat0"] += 6; d["built"] = "2026-12-11T21:10:00+00:00"; d.pop("far", None); await r.fulfill(json=d)
            await pg.route("**/data/wind.json*", north); await pg.evaluate("document.querySelector('[data-refresh]').click()"); t = await told(pg)
            check("7_mexico_with_a_wind_map_that_doesnt_reach_it", "wind checked just now" in t and "check forecasts just now" in t and not re.search("orecasts[^.]*checked", t), t); await ctx.close()
            # a refresh that is only slow asks once
            net = Net(); ctx = await phone(net); pg = await opened(ctx, net, LA(11, 13)); net.hold = ("/alerts/active", asyncio.Event()); net.calls.clear(); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(1500)
            net.now = LA(11, 13, 1); await pg.clock.set_system_time(net.now); net.hold[1].set(); t = await told(pg); check("7_a_slow_refresh_asks_once", net.n("/gridpoints/") == 1 and net.n("/alerts/active") == 1 and "arnings, forecasts and wind checked just now" in t, [net.calls, t]); await ctx.close()

        ran = set(sys.argv[2:])
        for f in ((s_month, s_catch) if more else (s_wind, s_view, s_tides, s_buoys, s_mexico, s_refresh)):
            if ran and f.__name__ not in ran: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)


if __name__ == "__main__": asyncio.run(main())
