"""Design A (spec: plans/design-a-dec15.md; Kyle approved Dec 15, from a live review).
  1 the map opens on the home port: the first open after a fresh start centers a few miles outside the home harbor (zoom 10), the harbor
    on screen (Ensenada and Santa Barbara too, 390 and 320 px); the last view is kept within a session (a reload in the same tab); a
    fresh start goes home again; another home port moves the map; a shared spot link still wins
  2 the current card's score is the live one Settings shows ("right 73% of the time a day ahead (live checks since Dec 10)"), the
    backtest only in the small print and named so; under Settings' own count of live checks (accuracy.json show.cur), the backtest,
    labeled, and "live checks so far: n"
  3 Plan's wind (the card and Home's Plan tile) says its morning wind is a forecast; when the nearest wind station's reading (under 3 hours
    old) and the wind map's forecast for that station's spot, at the forecast hour nearest the reading, differ by 5 kn or more (as the
    whole knots shown), the card adds "Running N kn over/under forecast at <station>", with both numbers and the reading's time
  4 waves, nearshore and outside: a buoy is nearshore when its name says so, it's a pier or shore station, or it sits in water under
    200 ft. Home's Waves cell shows both ("3.0 FT / Nearshore / 4.9 ft outside"), one alone named, or none; it fits 320 px. Plan's Now
    details name each buoy; the map's tap readout says "forecast seas"; Log a catch names the buoy and says nearshore or outside
  5 one stamp for the temperature map, from one helper (app.js tempsStamp), the same on Home's map tag, the map's status pill and Plan's
    temperature chart card: "Best guess · buoys 10:56 AM today · satellite Dec 9" on the pinned data; nothing of it cut at 390 or 320
Words rule: conditions only; never "go", "no-go", "safe" or "AI".
The deploy runs this on the minified build (true is !0 there), so nothing here depends on app.js's exact text.
    python3 tools/run_gate.py --only test_design_a.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_design_a.py)"""
import asyncio, base64, datetime, json, math, os, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('DESIGN_A_SHOTS', '/tmp/design-a-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment (12:15 PM in San Diego), where the gate starts the clock
MS = int(FIX.timestamp() * 1000)
NONE = {"features": []}
TIDES = {"predictions": [{"t": "2026-12-11 07:44", "v": "2.1", "type": "L"}, {"t": "2026-12-11 14:05", "v": "3.1", "type": "H"}, {"t": "2026-12-11 20:40", "v": "0.4", "type": "L"},
    {"t": "2026-12-12 03:02", "v": "4.2", "type": "H"}, {"t": "2026-12-12 08:31", "v": "2.0", "type": "L"}, {"t": "2026-12-12 14:50", "v": "3.4", "type": "H"}]}
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PORTS = json.load(open(os.path.join(ROOT, 'tools', 'fixtures', 'data-2026-12-11', 'spots.json'), encoding='utf-8'))['ports']
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_design_a.log'), 'w', encoding='utf-8')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}")
def forecast(at_ms, t0, kn=6, wave=0.6, hours=80):   # a saved Weather Service forecast for just outside the harbor (km/h and m, its units)
    ser = lambda f: [[t0 + h * 3600000, 3600000, f(h)] for h in range(hours)]
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(lambda h: kn * 1.852), 'gust': ser(lambda h: (kn + 2) * 1.852), 'dir': ser(lambda h: 270),
            'wave': ser(lambda h: wave), 'per': ser(lambda h: 12), 'swell': ser(lambda h: 0.5), 'swellDir': ser(lambda h: 280)}
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
BANNED = [r"no[- ]?go\b", r"go for it", r"\bsafe\b", r"\bAI\b", r"undefined", r"NaN", r"\bnull\b", r"\[object"]
def banned(text): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in BANNED if re.search(w, t, re.I if w != r"\bAI\b" else 0)]
ONLY = os.environ.get('DESIGN_A_ONLY', '')   # e.g. "2 3": only those parts (a local run; the gate runs them all)
def want(k): return not ONLY or k in ONLY.split()
def nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians(a[0])))

# the map as it is on screen: its center and zoom, and where a place lands in the part of the map no bar covers
VIEW = """(([la, lo]) => { const m = sfcT.mapNow, c = m.getCenter(), r = m.getContainer().getBoundingClientRect(), p = m.latLngToContainerPoint([la, lo]);
  const top = document.querySelector('#top').getBoundingClientRect().bottom;
  const bars = ['#botBar', '#hbar', '#dayBar', '#wxBar'].map(s => document.querySelector(s)).filter(e => e && !e.hidden && e.offsetParent !== null).map(e => e.getBoundingClientRect().top);
  const bottom = Math.min(innerHeight, ...bars);
  return { lat: c.lat, lon: c.lng, z: m.getZoom(), x: r.left + p.x, y: r.top + p.y, top, bottom, w: innerWidth, sec: document.body.dataset.sec }; })"""
def on_screen(v): return 8 <= v["x"] <= v["w"] - 8 and v["top"] + 8 <= v["y"] <= v["bottom"] - 8

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, ver="0.28.0", path="index.html", vp=(390, 844), extra=None, ctx=None, wait=900, routes=None):
            own = ctx is None
            if own:
                ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
                init = "try { if (!sessionStorage.getItem('t.seeded')) { sessionStorage.setItem('t.seeded', '1'); localStorage.setItem('sfc.test', '1');" + seed(state=state or {"port": 2}) \
                    + (f"localStorage.setItem('sfc.ver', {json.dumps(json.dumps(ver))});" if ver else "") + (extra or "") + " } } catch (e) {}"
                await ctx.add_init_script(init)
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(NONE)))
            await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(TIDES)))
            for glob, fn in (routes or {}).items():   # a data file as served, changed: { "**/data/now.json": fn(body) }
                def edit_with(fn):
                    async def edited(route):
                        resp = await route.fetch(); body = json.loads(await resp.text()); fn(body)
                        await route.fulfill(response=resp, body=json.dumps(body))
                    return edited
                await pg.route(glob, edit_with(fn))
            await pg.goto(BASE + path, wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        async def tap(pg, sel, ms=600): await pg.click(sel); await pg.wait_for_timeout(ms)
        async def open_map(pg):   # from Home (a reload on the map's own address is already there)
            if await pg.evaluate("document.body.dataset.sec") != "map": await tap(pg, '#mapTile', 1200)

        # ======================================================================================================================
        # 1. the map opens on the home port
        if want("1"):
            for idx, vp in ((2, (390, 844)), (0, (390, 844)), (12, (390, 844)), (4, (390, 844)), (12, (320, 568)), (4, (320, 568)), (2, (320, 568))):
                port = PORTS[idx]; tag = f"{port['n'].replace(' ', '_').lower()}_{vp[0]}"
                ctx, pg, errs = await page(state={"port": idx}, vp=vp)
                await open_map(pg)
                v = await pg.evaluate(VIEW, [port["lat"], port["lon"]])
                check(f"1_first_open: the_map_opens_a_few_miles_outside_{tag}_at_zoom_10", v["sec"] == "map" and v["z"] == 10 and nm((v["lat"], v["lon"]), (port["lat"], port["lon"])) <= 6, v)
                check(f"1_first_open: {tag}_itself_is_on_screen_clear_of_the_bars", on_screen(v), v)
                if idx in (2, 12) and vp[0] == 390: await pg.screenshot(path=f"{OUT}/1-map-open-{tag}.png")
                check(f"1_first_open: {tag}_no_page_errors", not errs, errs); await ctx.close()

            # within a session: panned, the map keeps that view through a reload in the same tab; a fresh start goes home again
            ctx, pg, errs = await page(state={"port": 2})
            await open_map(pg)
            await pg.evaluate("void sfcT.mapNow.setView([33.30, -118.30], 11, { animate: false })"); await pg.wait_for_timeout(500)
            await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
            await open_map(pg)
            v = await pg.evaluate(VIEW, [PORTS[2]["lat"], PORTS[2]["lon"]])
            check("1_session: a_reload_in_the_same_session_keeps_the_last_view", abs(v["lat"] - 33.30) < .02 and abs(v["lon"] + 118.30) < .02 and v["z"] == 11, v)
            await ctx.close()
            ctx, pg, errs = await page(state={"port": 2})   # a fresh start: a new session
            await open_map(pg)
            v = await pg.evaluate(VIEW, [PORTS[2]["lat"], PORTS[2]["lon"]])
            check("1_session: a_fresh_start_opens_on_the_home_port_again", v["z"] == 10 and nm((v["lat"], v["lon"]), (PORTS[2]["lat"], PORTS[2]["lon"])) <= 6, v)
            # another home port moves the map to it
            await pg.evaluate("(() => { const s = document.querySelector('#port'); s.value = '12'; s.dispatchEvent(new Event('change')); })()"); await pg.wait_for_timeout(800)
            v = await pg.evaluate(VIEW, [PORTS[12]["lat"], PORTS[12]["lon"]])
            check("1_port: another_home_port_moves_the_map_to_it", v["z"] == 10 and nm((v["lat"], v["lon"]), (PORTS[12]["lat"], PORTS[12]["lon"])) <= 6 and on_screen(v), v)
            check("1_session: no_page_errors", not errs, errs); await ctx.close()

            # a shared spot link still wins over the home port
            link = base64.urlsafe_b64encode(json.dumps({"s": [["Far rock", 33.40, -118.45, "pin", ""]]}).encode()).decode().rstrip("=")
            ctx, pg, errs = await page(state={"port": 2}, path=f"index.html#spots={link}", wait=1800)
            v = await pg.evaluate(VIEW, [33.40, -118.45])
            check("1_link: a_shared_spot_link_still_shows_its_spot_not_the_home_port", v["sec"] == "map" and nm((v["lat"], v["lon"]), (33.40, -118.45)) < 3 and on_screen(v), v)
            check("1_link: no_page_errors", not errs, errs); await ctx.close()

        # ======================================================================================================================
        # 2. the current card: the live score, the same as Settings; the backtest named, in the small print
        if want("2"):
            CUR = "(document.querySelector('#curBox') || {}).textContent || ''"
            def acc_with(n, d):
                def f(body):
                    cur = body["w"]["30"].setdefault("cur", {}).setdefault("all", {})
                    cur["24"] = {"n": n, "nh": n, "m": n * 2, "dir": d, "hold": 60.0, "rms": 8.0, "holdRms": 13.0}
                    body["since"] = "2026-12-10T16:53Z"   # 8:53 AM Dec 10 in San Diego
                return f
            ACCQ = "(async () => { await sfcT.accOpen(); const t = document.querySelector('#accBody').innerText; document.querySelector('#accCard').hidden = true; return t; })()"
            ctx, pg, errs = await page(state={"port": 2}, routes={"**/data/accuracy.json": acc_with(120, 73.2)}, wait=1800)
            t = re.sub(r"\s+", " ", await pg.evaluate(CUR)); a = re.sub(r"\s+", " ", await pg.evaluate(ACCQ))
            live = re.search(r"right 73% of the time a day ahead \(live checks since Dec 10\)", t, re.I)
            check("2_live: the_card_says_the_live_score_and_since_when", live is not None, t[:600])
            check("2_live: settings_shows_the_same_number", re.search(r"73%\s*Current direction", a) is not None, a[:400])
            check("2_live: the_old_nine_in_ten_is_gone_and_the_backtest_is_named_in_the_small_print", "times in 10" not in t and re.search(r"backtest", t, re.I) is not None
                  and (live is None or t.lower().index("backtest") > live.start()), t[:600])
            check("2_live: words", not banned(t), banned(t))
            check("2_live: no_page_errors", not errs, errs); await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, routes={"**/data/accuracy.json": acc_with(12, 81.0)}, wait=1800)
            t = re.sub(r"\s+", " ", await pg.evaluate(CUR))
            check("2_few: under_the_count_the_backtest_shows_labeled_with_the_live_checks_so_far", re.search(r"backtest", t, re.I) is not None and re.search(r"live checks so far: 12\b", t, re.I) is not None
                  and "times in 10" not in t and re.search(r"81%", t) is None, t[:600])
            check("2_few: no_page_errors", not errs, errs); await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1800)   # the pinned log: no day-ahead checks yet
            t = re.sub(r"\s+", " ", await pg.evaluate(CUR))
            check("2_none: the_pinned_log_has_no_day_ahead_checks_so_the_backtest_shows_labeled", re.search(r"backtest", t, re.I) is not None and re.search(r"live checks so far: 0\b", t, re.I) is not None and "times in 10" not in t, t[:600])
            await pg.screenshot(path=f"{OUT}/2-current-card.png")
            check("2_none: no_page_errors", not errs, errs); await ctx.close()

        # ======================================================================================================================
        # 3. Plan's wind: a forecast, and how the measured wind runs against it at the same place and time
        if want("3"):
            WIND = "(document.querySelector('#hpage [data-card=wind] .hcsum') || {}).innerText || ''"
            async def wind_card(pg):
                key = await pg.evaluate("sfcT.home.fcKey()"); now = await pg.evaluate("Date.now()")
                await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", ['sfc.' + key, json.dumps(forecast(now - 3600000, now - now % 86400000 - 8 * 3600000, kn=8))])
                tile = await pg.evaluate("sfcT.home.planLine().join(' | ')")
                await tap(pg, '#hbar [data-bar=plan]', 900)
                return re.sub(r"\s+", " ", await pg.evaluate(WIND)), tile
            def station(kn=None, ago_min=None):   # La Jolla (LJAC1), the nearest wind station to Mission Bay's harbor point: 1 kn at 10:48 AM, 6 kn forecast there
                def f(body):
                    for st in body["stations"]:
                        if st["id"] == "LJAC1":
                            if kn is not None: st["windKn"] = kn
                            if ago_min is not None: st["windT"] = (FIX - datetime.timedelta(minutes=ago_min)).strftime("%Y-%m-%dT%H:%MZ")
                return f
            ctx, pg, errs = await page(state={"port": 2}, wait=1500)
            t, tile = await wind_card(pg)
            check("3_label: the_plan_wind_cards_morning_wind_says_forecast", re.search(r"AM forecast\b", t, re.I) is not None, t)   # (the card shows it in capitals)
            check("3_label: homes_plan_tile_says_forecast_too", re.search(r"AM forecast: ", tile) is not None, tile)
            check("3_under: the_pinned_reading_runs_5_kn_under_the_forecast_at_la_jolla_named_with_both_numbers_and_its_time",
                  re.search(r"Running 5 kn under forecast at La Jolla", t) is not None and re.search(r"\b1 kn measured 10:48 AM", t) is not None and re.search(r"\b6 kn forecast there", t) is not None, t)
            check("3_under: words", not banned(t), banned(t))
            await pg.screenshot(path=f"{OUT}/3-plan-wind.png")
            check("3_under: no_page_errors", not errs, errs); await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1500, routes={"**/data/now.json": station(kn=13.2)})
            t, tile = await wind_card(pg)
            check("3_over: 13_kn_measured_against_6_forecast_runs_7_kn_over", re.search(r"Running 7 kn over forecast at La Jolla", t) is not None and "13 kn measured" in t, t)
            await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1500, routes={"**/data/now.json": station(kn=9.4)})
            t, tile = await wind_card(pg)
            check("3_close: under_5_kn_apart_nothing_is_added", "Running" not in t and "am forecast" in t.lower(), t)
            await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1500, routes={"**/data/now.json": station(kn=14, ago_min=300)})
            t, tile = await wind_card(pg)
            check("3_old: a_reading_over_3_hours_old_is_never_compared", "Running" not in t, t)
            check("3_old: no_page_errors", not errs, errs); await ctx.close()

        # ======================================================================================================================
        # 4. waves: nearshore and outside, both named
        if want("4"):
            # the pinned buoys near Mission Bay's harbor point: La Jolla pier (LJPC1, 3.0 ft, nearshore), Mission Bay West (46258, 4.9 ft, about
            # 550 m deep: outside), Del Mar Nearshore (46266, 3.9 ft, further than La Jolla)
            CELL = """(() => { const c = [...document.querySelectorAll('#line .hcell')].find(x => x.querySelector('.hlab').textContent === 'Waves'); if (!c) return null;
              const box = document.querySelector('#line').getBoundingClientRect();
              const cut = [...c.querySelectorAll('.hval, .hsub')].filter(e => e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().right > box.right + 1 || e.getBoundingClientRect().bottom > box.bottom + 1).map(e => e.textContent);
              return { val: c.querySelector('.hval').textContent, subs: [...c.querySelectorAll('.hsub')].map(e => e.textContent), cut, line: document.querySelector('#line').getAttribute('aria-label') }; })()"""
            def drop(*ids):
                def f(body): body["stations"] = [x for x in body["stations"] if x["id"] not in ids]
                return f
            for vp in ((390, 844), (320, 568)):
                ctx, pg, errs = await page(state={"port": 2}, vp=vp, wait=1500)
                c = await pg.evaluate(CELL)
                check(f"4_home_{vp[0]}: the_waves_cell_shows_nearshore_and_outside_both", c and c["val"] == "3.0 FT" and c["subs"] == ["Nearshore · 2 h old", "4.9 ft outside"], c)   # (La Jolla pier's reading is from 10:20 AM)
                check(f"4_home_{vp[0]}: nothing_in_it_is_cut_off", c and not c["cut"], c)
                check(f"4_home_{vp[0]}: the_sentence_names_both", c and re.search(r"waves 3\.0 feet nearshore.*4\.9 feet outside", c["line"] or "") is not None, c and c["line"])
                await pg.screenshot(path=f"{OUT}/4-home-waves-{vp[0]}.png")
                if vp[0] == 390:
                    await tap(pg, '#hbar [data-bar=plan]', 900)
                    rows = await pg.evaluate("[...document.querySelectorAll('#nowFacts dt')].map(dt => dt.textContent + ': ' + dt.nextElementSibling.textContent)")
                    near = [r for r in rows if r.startswith("Waves nearshore: ")]; out = [r for r in rows if r.startswith("Waves outside: ")]
                    check("4_plan: plans_now_details_name_the_nearshore_and_the_outside_buoy", len(near) == 1 and "3.0 ft" in near[0] and "La Jolla" in near[0]
                          and len(out) == 1 and "4.9 ft" in out[0] and "Mission Bay West buoy" in out[0], rows)
                check(f"4_home_{vp[0]}: no_page_errors", not errs, errs); await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1500, routes={"**/data/now.json": drop("46258")})
            c = await pg.evaluate(CELL)
            check("4_missing: no_outside_buoy_the_nearshore_one_alone_named", c and c["val"] == "3.0 FT" and c["subs"] == ["Nearshore · 2 h old"], c); await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1500, routes={"**/data/now.json": drop("LJPC1", "46266")})
            c = await pg.evaluate(CELL)
            check("4_missing: no_nearshore_buoy_the_outside_one_alone_named", c and c["val"] == "4.9 FT" and c["subs"] == ["Outside"], c); await ctx.close()
            ctx, pg, errs = await page(state={"port": 2}, wait=1500, routes={"**/data/now.json": drop("LJPC1", "46266", "46258")})
            c = await pg.evaluate(CELL)
            check("4_missing: neither_says_none_nearby", c and c["val"] == "—" and c["subs"] == ["None nearby"], c)
            check("4_missing: no_page_errors", not errs, errs); await ctx.close()
            # the map: a tap's forecast seas say they're forecast; Log a catch names its buoy, nearshore or outside
            ctx, pg, errs = await page(state={"port": 2}, wait=1500)
            await open_map(pg)
            await pg.evaluate("sfcT.num.tap(32.70, -117.45)"); await pg.wait_for_timeout(900)
            rd = re.sub(r"\s+", " ", await pg.evaluate("document.querySelector('#readout').textContent"))   # (the wind row sits under More)
            check("4_map: the_tap_readouts_seas_say_forecast", re.search(r"forecast seas \S+ ft", rd) is not None and not re.search(r"(?<!forecast )\bseas \d", rd), rd[:500])
            await pg.evaluate("document.querySelector('#readout').hidden = true")
            await pg.click("#btnCatch"); await pg.wait_for_timeout(4000)
            cond = await pg.evaluate("[...document.querySelectorAll('#lfCond dt')].map(dt => dt.textContent + ': ' + dt.nextElementSibling.textContent)")
            wv = [r for r in cond if r.startswith("Waves: ")]
            check("4_log: log_a_catch_names_the_buoy_and_says_nearshore_or_outside", len(wv) == 1 and re.search(r"\((La Jolla|Del Mar Nearshore), nearshore buoy\)|\(Mission Bay West, outside buoy\)", wv[0]) is not None, cond)
            await pg.screenshot(path=f"{OUT}/4-log-form.png")
            check("4_map: no_page_errors", not errs, errs); await ctx.close()

        # ======================================================================================================================
        # 5. one stamp for the temperature map, everywhere it shows
        if want("5"):
            STAMP = r"^Best guess · buoys \d{1,2}(:\d\d)? [AP]M today · satellite Dec 9$"   # the pinned build: buoys through Fri Dec 11 late morning, sharp satellite Dec 9
            CUTQ = """(sel => { const e = document.querySelector(sel); if (!e || e.hidden) return null; const all = [e, ...e.querySelectorAll('*')];
              return all.filter(x => x.scrollWidth > x.clientWidth + 1 || x.scrollHeight > x.clientHeight + 1).map(x => x.className || x.id); })"""
            for vp in ((390, 844), (320, 568)):
                ctx, pg, errs = await page(state={"port": 2}, vp=vp, wait=1500)
                h = await pg.evaluate("sfcT.D && window.sfcTempsStamp ? sfcTempsStamp() : null")
                chip = await pg.evaluate("(() => { const c = document.querySelector('#ageChip'); return c && !c.hidden ? c.textContent.replace(/\\s+/g, ' ').trim() : null; })()")
                chip_aria = await pg.evaluate("(document.querySelector('#ageChip') || { getAttribute: () => null }).getAttribute('aria-label')")
                check(f"5_{vp[0]}: the_helper_makes_the_one_stamp", h is not None and re.match(STAMP, h.get("text", "")) is not None, h)
                check(f"5_{vp[0]}: homes_map_tag_says_it", h is not None and chip is not None and re.sub(r"\s+", " ", chip).lower() == h["text"].lower(), {"chip": chip, "h": h})
                cut = await pg.evaluate(CUTQ, "#ageChip")
                check(f"5_{vp[0]}: homes_map_tag_is_not_cut", cut == [], cut)
                await pg.screenshot(path=f"{OUT}/5-home-{vp[0]}.png")
                await tap(pg, '#hbar [data-bar=plan]', 900)
                card = re.sub(r"\s+", " ", await pg.evaluate("(document.querySelector('#hpage [data-card=chart] .hcsum') || {}).innerText || ''"))
                check(f"5_{vp[0]}: plans_chart_card_says_it", h is not None and card.lower().startswith(h["text"].lower()), {"card": card, "h": h})
                await tap(pg, '#hbar [data-bar=map]', 1200)
                pill = await pg.evaluate("document.querySelector('#stamp').textContent.trim()")
                check(f"5_{vp[0]}: the_maps_pill_says_it", h is not None and pill == h["text"], {"pill": pill, "h": h})
                pcut = await pg.evaluate(CUTQ, "#stamp")
                check(f"5_{vp[0]}: the_maps_pill_is_not_cut", pcut == [], pcut)
                await pg.screenshot(path=f"{OUT}/5-map-{vp[0]}.png")
                check(f"5_{vp[0]}: words", not banned(card + " " + pill), banned(card + pill))
                check(f"5_{vp[0]}: no_page_errors", not errs, errs); await ctx.close()

        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
