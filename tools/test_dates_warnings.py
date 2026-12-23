"""Tester fixes 1, dates and warnings (spec: "Tester fixes 1"; Kyle's pick for Home, Dec 22, 2026: one banner per area).
Dates: every screen gives the temperatures the same day and the same age, counted from the newest satellite look and never from the
download. An old look on the newest chart says NOAA's feed is behind; "Update with a signal" shows only when the phone's copy is older
than the published one or the phone can't tell. Water color leads with its dates. A tapped spot says its wind and seas are a forecast, and for when.
Warnings: Home has one banner for offshore waters and one for inshore, the strongest warning in effect first, then what follows and when it ends.
    python3 tools/run_gate.py --only test_dates_warnings.py"""
import asyncio, datetime, json, os, re, sys, time
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('DATES_SHOTS', '/tmp/dates-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Friday Dec 11, 12:15 PM in San Diego: where the gate starts the clock
H = datetime.timedelta(hours=1)
def pt(day, hour, minute=0): return datetime.datetime(2026, 12, day, hour, minute, tzinfo=datetime.timezone.utc) + 8 * H   # a December time in San Diego
def zulu(t): return t.strftime('%Y-%m-%dT%H:%MZ')
IN, OFF = "PZZ740", "PZZ745"   # San Diego's inshore and offshore waters
def alert(event, start, end, *zones, n=1, what="West winds 25 to 35 kt."):
    p = {"id": f"urn:test:{event}:{n}", "event": event, "headline": "test", "description": f"* WHAT...{what}", "geocode": {"UGC": list(zones)}}
    if start: p["onset"] = start.isoformat()
    if end: p["ends"] = end.isoformat()
    return {"properties": p}
def chart(look, built=0, asof=None, heads=()):   # a change to data/app.json: its newest satellite look, and how many hours ago it was built
    def f(d):
        d["stats"]["fromSharp"] = look; d["built"] = zulu(FIX - built * H); d["asof"] = zulu(FIX - (built if asof is None else asof) * H); d["heads"] = list(heads)
    return f
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_dates_warnings.log'), 'w')   # every line, also where the gate's short summary doesn't reach (beside the screenshots)
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}")
BANNERS = """(() => { const c = document.querySelector('#warnChip'); if (c.hidden) return null;
  return { rows: [...c.querySelectorAll('.ht > span')].map(s => ({ warn: s.classList.contains('warning'), title: (s.querySelector('b') || {}).textContent || '', detail: (s.querySelector('small') || {}).textContent || '' })),
    all: c.innerText.replace(/\\s+/g, ' ').trim(), say: c.getAttribute('aria-label'), wide: document.documentElement.scrollWidth <= innerWidth, cut: [...c.querySelectorAll('b, small')].some(e => e.scrollWidth > e.clientWidth + 1) }; })()"""
# every piece of the banners' text against the color behind it
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  return [...document.querySelectorAll('#warnChip .ht > span')].flatMap(s => { const cs = getComputedStyle(s), bg = rgb(cs.backgroundColor); return [...s.querySelectorAll('b, small')].map(e => { const ink = rgb(getComputedStyle(e).color), a = lum(ink), b = lum(bg);
    return { t: e.textContent.slice(0, 30), ink, bg, ratio: +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2) }; }); }); })()"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(change=None, alerts=(), saved=False, vp=(390, 844), state=None, path="index.html", init="", reply=None):
            """One phone. `box` can be changed later: what the site serves for the chart, and the Weather Service for warnings."""
            box = {"change": change, "saved": saved, "alerts": alerts, "reply": reply or {}}
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', "
                                      + json.dumps(json.dumps({"port": 2, **(state or {})})) + ");" + init)
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def app(route):
                resp = await route.fetch(); body = json.loads(await resp.text())
                if box["change"]: box["change"](body)
                await route.fulfill(status=200, content_type='application/json', headers={'X-SFC-Saved': '1'} if box["saved"] else {}, body=json.dumps(body))   # the header the offline copy carries (sw.js)
            await pg.route("**/data/app.json", app)
            async def nws(route):
                if box["alerts"] is None: await route.abort(); return
                await route.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({**box["reply"], "features": list(box["alerts"])}))
            await pg.route("https://api.weather.gov/alerts/active*", nws)
            await pg.goto(BASE + path); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
            return ctx, pg, errs, box
        async def refresh(pg): await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(1800)   # the refresh button: the chart, the warnings and the rest, asked for again
        async def everywhere(pg, plan=True):
            """What each screen says about the temperatures."""
            r = await pg.evaluate("""(() => { const t = s => { const e = document.querySelector(s); return e && !e.hidden ? e.textContent.replace(/\\s+/g, ' ').trim() : ''; };
              return { home: t('#ageChip'), homeOld: document.querySelector('#ageChip').classList.contains('old'), stamp: t('#stamp'), spots: t('#spotsNote'), heads: t('#headsBox') }; })()""")
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400)
            await pg.evaluate("document.querySelector('#modes [data-mode=temps]').click(); (document.querySelector('#readout:not([hidden]) .x') || { click() {} }).click()"); await pg.wait_for_timeout(500)
            r["map"] = await pg.evaluate("document.querySelector('#tbNote').textContent"); r["mapWarn"] = await pg.evaluate("document.querySelector('#tbNote').classList.contains('warn')")
            await pg.evaluate("sfcT.num.tap(32.95, -117.75)"); await pg.wait_for_timeout(300)
            r["tap"] = await pg.evaluate("document.querySelector('#rdWater').innerText.replace(/\\s+/g, ' ')")
            await pg.evaluate("document.querySelector('#brandHome').click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await pg.wait_for_timeout(700)
            r["planCard"] = await pg.evaluate("(document.querySelector('[data-card=chart]') || { textContent: '' }).textContent.replace(/\\s+/g, ' ').trim()")
            if plan:
                n0 = await pg.evaluate("sfcT.plan.stamp()")
                await pg.evaluate("document.querySelector('#hpage [data-pt=trip]').click()"); await pg.wait_for_timeout(400)
                await pg.evaluate("document.querySelector('#planGo').click()")
                try: await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n0, timeout=45000)
                except Exception: pass
                await pg.wait_for_timeout(300)
                r["trip"] = await pg.evaluate("document.querySelector('#planOut').textContent.replace(/\\s+/g, ' ')")
            return r
        WHERE = ("home", "stamp", "spots", "map", "tap", "planCard", "trip")
        def missing(r, *words): return {k: (r[k][:160], re.findall(r'[^.]*emperatures?[^.]*\.', r[k])[:4]) for k in WHERE if any(w.lower() not in r[k].lower() for w in words)}
        def said(r, pattern): return {k: v[max(0, m.start() - 150):m.end() + 80] for k, v in r.items() if isinstance(v, str) and (m := re.search(pattern, v, re.I))}
        DOWNLOAD_AGE = r"(chart|temperatures?)[^.]{0,60}\d+ (h|hours?) old|chart is \d|chart \d+ (h|days?) old"   # (the currents and buoys keep their own ages)

        # ---- dates 1: the newest chart, downloaded just now, on a look three days old
        ctx, pg, errs, _ = await page(chart("2026-12-08"))
        r = await everywhere(pg)
        check("three_day_old_look_every_screen_says_the_same_day_and_age", not missing(r, "Dec 8", "3 days old") and "Dec 8" in r["heads"] and "3 days old" in r["heads"], missing(r, "Dec 8", "3 days old") or r["heads"])
        check("no_screen_counts_from_the_download", not said(r, DOWNLOAD_AGE), said(r, DOWNLOAD_AGE))
        check("it_says_noaas_feed_is_behind", all(re.search(r"NOAA’s satellite feed is behind", r[k]) for k in ("heads", "map", "trip")), {k: r[k][:300] for k in ("heads", "map", "trip")})
        check("and_never_asks_for_an_update_that_cant_help", not said(r, r"with a signal|has updated|update the app"), said(r, r"with a signal|has updated|update the app"))
        check("the_old_look_is_marked_on_home_and_the_map", r["homeOld"] and r["mapWarn"] and r["stamp"].startswith("Temps Dec 8"), r)
        facts = await pg.evaluate("document.querySelector('#facts').textContent")
        check("the_accuracy_line_is_gone_from_plan_and_the_score_is_still_kept", "root-mean-square" not in facts and "Accuracy" not in facts and await pg.evaluate("Number.isFinite(sfcT.D.stats.loo)"), facts[:400])
        check("no_page_errors_old_look", not errs, errs); await ctx.close()

        # ---- dates 2: the same old look on the phone's saved copy: the phone can't tell, so an update may help
        ctx, pg, errs, box = await page(chart("2026-12-08", built=50), saved=True)
        r = await everywhere(pg)
        check("a_saved_copy_says_update_with_a_signal", all("Update with a signal" in r[k] for k in ("heads", "map", "trip")), {k: r[k][:300] for k in ("heads", "map", "trip")})
        check("a_saved_copy_never_blames_noaa", not said(r, "feed is behind"), said(r, "feed is behind"))
        check("a_saved_copy_has_one_day_and_age_too", not missing(r, "Dec 8", "3 days old") and not said(r, DOWNLOAD_AGE), missing(r, "Dec 8", "3 days old") or said(r, DOWNLOAD_AGE))
        # and the published one is newer: once it arrives, the new day everywhere and no more talk of updating
        box.update(change=chart("2026-12-10"), saved=False)
        await refresh(pg); await pg.evaluate("document.querySelector('#brandHome').click()"); await pg.wait_for_timeout(500)
        r = await everywhere(pg)
        OLDER = r"(from|temps|°F) Dec 8|with a signal|feed is behind"   # (the plan's fish counts have a Dec 8 of their own)
        check("the_newer_chart_replaces_it_everywhere", not missing(r, "Dec 10") and not said(r, OLDER), missing(r, "Dec 10") or said(r, OLDER))
        check("yesterdays_look_is_not_marked_old", not r["homeOld"] and not r["mapWarn"] and not r["heads"], r)
        check("no_page_errors_saved_copy", not errs, errs); await ctx.close()

        # ---- dates 3: yesterday's look built from a copy downloaded 30 hours ago: the download's age is nobody's business
        ctx, pg, errs, _ = await page(chart("2026-12-10", asof=30))
        r = await everywhere(pg)
        check("an_old_download_of_a_fresh_look_is_not_old", not missing(r, "Dec 10") and not r["homeOld"] and not r["mapWarn"] and not r["heads"] and not said(r, DOWNLOAD_AGE + "|with a signal|behind"), r)
        await ctx.close()
        # a chart our build couldn't make: its own line says so, and NOAA isn't blamed
        ctx, pg, errs, _ = await page(chart("2026-12-08", built=60, heads=["Today’s chart couldn’t be built, so this is the last good one."]))
        r = await everywhere(pg, plan=False)
        check("a_chart_that_couldnt_be_built_doesnt_blame_noaa", "couldn’t be built" in r["heads"] and "3 days old" in r["heads"] and not said(r, "feed is behind|with a signal"), r)
        await ctx.close()

        # NOAA is blamed only when the app can know: not when our own builds stopped, a download failed, or the newer chart arrived cut off (fresh review)
        for name, change, says in (("our_builds_stopped", chart("2026-12-08", built=60), "A newer chart hasn’t been made since Wed, Dec 9"),
                                   ("the_download_failed", chart("2026-12-08", heads=["The sharp satellite temperature map (NOAA ACSPO) didn’t download this time. The chart is using the last good copy, from Fri Dec 4, 6 PM."]), "The last satellite download from NOAA failed, so the app can’t tell if there’s a newer look")):
            ctx, pg, errs, _ = await page(change)
            r = await everywhere(pg)
            check(f"{name}: said_and_noaas_feed_isnt_blamed", all(says in r[k] for k in ("heads", "map", "trip")) and not said(r, "feed is behind|with a signal"), {k: r[k][:300] for k in ("heads", "map")}); await ctx.close()
        ctx, pg, errs, box = await page(chart("2026-12-08", built=50), saved=True)
        await pg.route("**/data/app.json", lambda r: r.fulfill(status=200, content_type='application/json', body='{"built": "2026-12-11T'))
        await refresh(pg); h = await pg.evaluate("document.querySelector('#headsBox').textContent")
        check("a_cut_off_chart_doesnt_count_as_checked", "Update with a signal" in h and "behind" not in h, h); await ctx.close()
        # left open past midnight, then out of signal: every screen moves on together, with no new data
        ctx, pg, errs, _ = await page(chart("2026-12-09"), path="index.html#map", state={"mode": "temps", "ov": "temp"})
        TELL = "(['#stamp', '#tbNote', '#spotsNote', '#headsBox']).map(s => document.querySelector(s).textContent.replace(/\\s+/g, ' '))"
        TICK = "document.dispatchEvent(new Event('visibilitychange'))"
        await pg.clock.set_fixed_time(pt(12, 0, 20)); await pg.evaluate(TICK); await pg.wait_for_timeout(600)
        t = await pg.evaluate(TELL); check("past_midnight_every_screen_is_a_day_older", all("3 days old" in x for x in t), t)
        await ctx.set_offline(True); await pg.wait_for_timeout(500)
        t = await pg.evaluate(TELL); check("out_of_signal_it_says_so_without_a_refresh", all("Your phone is offline" in t[i] and "behind" not in t[i] for i in (1, 3)), t); await ctx.close()

        # ---- water color: its dates first and whole, with the same mark when they're old
        def color(days):
            def f(d): chart("2026-12-10")(d); d["chl"]["days"] = days
            return f
        NOTE = """(() => { const n = document.querySelector('#tbNote'), t = n.textContent, r = document.createRange(), w = document.createTreeWalker(n, NodeFilter.SHOW_TEXT), end = t.indexOf('Dec 9') + 5, b = n.getBoundingClientRect(); let at = 0, right = 0;
          for (let x; (x = w.nextNode()); at += x.length) { const e = Math.min(end - at, x.length); if (e > 0) { r.setStart(x, 0); r.setEnd(x, e); right = Math.max(right, r.getBoundingClientRect().right); } }
          return { t: t.trim(), warn: n.classList.contains('warn'), right, box: b.right, h: b.height, end }; })()"""
        for days, tag, old in ((["Nov 30", "Dec 9"], "two_days", False), (["Nov 28", "Dec 7", "Dec 8"], "three_days", True)):
            ctx, pg, errs, _ = await page(color(days), vp=(320, 640), path="index.html#map")
            await pg.evaluate("document.querySelector('#modes [data-mode=temps]').click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('#ovPick [data-ov=chl]').click()"); await pg.wait_for_timeout(500)
            n = await pg.evaluate(NOTE.replace("Dec 9", days[-1]))
            check(f"water_color_{tag}: the_dates_come_first_and_fit_a_320_px_phone", re.match(rf"^\W*{days[0]}–{days[-1]}", n["t"]) and 0 < n["right"] <= n["box"] and n["h"] < 34, n)
            check(f"water_color_{tag}: marked_old_like_the_temperatures", n["warn"] == old and (("3 days old" in n["t"]) == old), n)
            await pg.screenshot(path=f"{OUT}/color-{tag}-320.png"); await ctx.close()

        # ---- a tapped spot, before More: forecast and its hour for wind and seas; the day for the temperature
        ctx, pg, errs, _ = await page(chart("2026-12-10"), path="index.html#map")
        for mode in ("temps", "wind"):
            await pg.evaluate("m => document.querySelector(`#modes [data-mode=${m}]`).click()", mode); await pg.wait_for_timeout(500)
            await pg.evaluate("sfcT.num.tap(32.95, -117.75)"); await pg.wait_for_timeout(400)
            t = await pg.evaluate("({ brief: document.querySelector('#readout').classList.contains('brief'), wx: document.querySelector('#rdWxNow').innerText.replace(/\\s+/g, ' '), water: document.querySelector('#rdWater').innerText })")
            check(f"tap_in_{mode}: wind_and_seas_say_forecast_and_the_hour_before_more", t["brief"] and re.search(r"Forecast[^.]{0,12}(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w* \d+ (AM|PM)", t["wx"]) and "kn" in t["wx"], t)
            check(f"tap_in_{mode}: the_water_temperature_has_its_day", "Dec 10" in t["water"], t)
            await pg.screenshot(path=f"{OUT}/tap-{mode}-390.png")
        await ctx.close()

        # ---- warnings on Home: { name: (warnings, [(area, warning color, words in order, or the whole "title | detail")]) }
        SMW = "Offshore: Special Marine Warning (may apply, exact area not checked)"
        GALE, SCA, STORM, SEAS = "Gale Warning", "Small Craft Advisory", "Storm Warning", "Hazardous Seas Warning"
        def maybe(a): a["properties"]["certainty"] = "Possible"; return a
        CASES = {
            "gale_then_advisory": ([alert(GALE, pt(11, 9), pt(12, 18), OFF), alert(SCA, pt(12, 18), pt(13, 3), OFF), alert(SCA, pt(11, 9), pt(13, 3), IN, n=2)],
                [("Offshore", True, ["Gale Warning", "Until Sat 6:00 PM", "then Small Craft Advisory until Sun 3:00 AM"]), ("Inshore", False, ["Small Craft Advisory", "Until Sun 3:00 AM"])]),
            "two_with_a_gap": ([alert(SCA, pt(11, 9), pt(11, 18), OFF), alert(GALE, pt(12, 4), pt(12, 20), OFF)],
                [("Offshore", True, ["Small Craft Advisory, Gale Warning later", "Until Fri 6:00 PM", "then Gale Warning from Sat 4:00 AM until Sat 8:00 PM"])]),
            "gale_starting_tomorrow": ([alert(GALE, pt(12, 4), pt(13, 2), OFF)], [("Offshore", True, ["Gale Warning", "From Sat 4:00 AM until Sun 2:00 AM"])]),
            "stronger_one_starts_first": ([alert(SCA, pt(11, 9), pt(13, 3), OFF), alert(GALE, pt(11, 18), pt(12, 12), OFF)],
                [("Offshore", True, ["Small Craft Advisory, Gale Warning later", "Until Fri 6:00 PM", "then Gale Warning until Sat 12:00 PM", "then Small Craft Advisory until Sun 3:00 AM"])]),
            "two_kinds_at_once": ([alert(SCA, pt(11, 9), pt(12, 3), IN), alert("Dense Fog Advisory", pt(11, 9), pt(11, 15), IN)],
                [("Inshore", False, ["Small Craft Advisory", "Until Sat 3:00 AM", "Dense Fog Advisory until Fri 3:00 PM"])]),
            "three_in_a_row": ([alert(GALE, pt(11, 9), pt(11, 18), OFF), alert(SCA, pt(11, 18), pt(12, 6), OFF), alert("Hazardous Seas Warning", pt(13, 6), pt(13, 18), OFF)],
                [("Offshore", True, ["Gale Warning", "Until Fri 6:00 PM", "then Small Craft Advisory until Sat 6:00 AM", "then Hazardous Seas Warning from Sun 6:00 AM until Sun 6:00 PM"])]),
            "no_end_time": ([alert(GALE, pt(11, 9), None, OFF)], [("Offshore", True, ["Gale Warning", "End time unknown"])]),
            "no_start_time": ([alert(GALE, None, pt(12, 18), OFF)], [("Offshore", True, ["Gale Warning", "Start time unknown", "Sat 6:00 PM"])]),
            "no_area": ([alert(GALE, pt(11, 9), pt(12, 18))], [("Area unknown", True, ["Gale Warning", "Until Sat 6:00 PM"]), ("Some warnings couldn’t be read", False, ["There may be more"])]),
            # (from the fresh review, Dec 22)
            "storm_outranks_hazardous_seas": ([alert(STORM, pt(11, 9), pt(11, 18), OFF), alert(SEAS, pt(11, 9), pt(12, 18), OFF)], [("Offshore", True, "Offshore: Storm Warning | Until Fri 6:00 PM. Also Hazardous Seas Warning until Sat 6:00 PM")]),
            "storm_after_gale_is_in_the_headline": ([alert(GALE, pt(11, 9), pt(11, 18), OFF), alert(STORM, pt(11, 18), pt(12, 6), OFF)], [("Offshore", True, ["Gale Warning, Storm Warning later", "Until Fri 6:00 PM", "then Storm Warning until Sat 6:00 AM"])]),
            "two_gales_that_overlap_read_as_one": ([alert(GALE, pt(11, 9), pt(11, 18), OFF), alert(GALE, pt(11, 17), pt(12, 6), OFF, n=2), alert(SCA, pt(11, 9), pt(13, 3), OFF)], [("Offshore", True, ["Gale Warning", "Until Sat 6:00 AM", "then Small Craft Advisory until Sun 3:00 AM"])]),
            "a_gale_that_comes_back": ([alert(GALE, pt(11, 9), pt(11, 18), OFF), alert(GALE, pt(11, 21), pt(12, 6), OFF, n=2), alert(SCA, pt(11, 9), pt(13, 3), OFF)],
                [("Offshore", True, ["Gale Warning", "Until Fri 6:00 PM", "then Small Craft Advisory until Fri 9:00 PM", "then Gale Warning until Sat 6:00 AM", "then Small Craft Advisory until Sun 3:00 AM"])]),
            "only_the_doubtful_one_says_may_apply": ([maybe(alert(GALE, pt(11, 9), pt(11, 18), OFF)), alert(GALE, pt(11, 18), pt(12, 6), OFF, n=2)], [("Offshore", True, "Offshore: Gale Warning (may apply) | Until Fri 6:00 PM. Also Gale Warning from Fri 6:00 PM until Sat 6:00 AM")]),
            "a_watch_keeps_its_own_times": ([alert(SCA, pt(11, 9), pt(13, 3), OFF), alert("Gale Watch", pt(12, 12), pt(13, 0), OFF)], [("Offshore", False, ["Small Craft Advisory", "Until Sun 3:00 AM", "Also Gale Watch from Sat 12:00 PM until Sun 12:00 AM"])]),
            "no_end_then_a_stronger_one": ([alert(GALE, pt(11, 9), None, OFF), alert(STORM, pt(12, 4), pt(12, 12), OFF)], [("Offshore", True, "Offshore: Gale Warning (may apply), Storm Warning later | End time unknown. Also Storm Warning from Sat 4:00 AM until Sat 12:00 PM")]),
            # (from the second review, Dec 22: a warning that's certain keeps its own times beside one that isn't, and nothing in effect reads as starting later)
            "a_doubtful_gale_doesnt_end_the_sure_advisory": ([alert(SCA, pt(11, 9), pt(12, 10), OFF), maybe(alert(GALE, pt(11, 18), pt(12, 12), OFF))],
                [("Offshore", True, "Offshore: Small Craft Advisory, Gale Warning (may apply) later | Until Sat 10:00 AM. Also Gale Warning (may apply) from Fri 6:00 PM until Sat 12:00 PM")]),
            "a_squall_warning_beside_an_advisory": ([alert("Special Marine Warning", pt(11, 12), pt(11, 13), OFF), alert(SCA, pt(11, 9), pt(13, 3), OFF)],
                [("Offshore", True, SMW + " | Until Fri 1:00 PM. Also Small Craft Advisory until Sun 3:00 AM")]),
            "a_watch_doesnt_end_the_fog": ([alert("Dense Fog Advisory", pt(11, 9), pt(11, 15), OFF), alert("Gale Watch", pt(11, 14), pt(13, 0), OFF)],
                [("Offshore", False, "Offshore: Dense Fog Advisory | Until Fri 3:00 PM. Also Gale Watch from Fri 2:00 PM until Sun 12:00 AM")]),
            "no_end_then_an_advisory_after_it": ([alert(SCA, pt(11, 9), pt(11, 18), OFF), alert(GALE, pt(11, 18), None, OFF), alert(SCA, pt(12, 9), pt(13, 3), OFF, n=2)],
                [("Offshore", True, "Offshore: Small Craft Advisory, Gale Warning (may apply) later | Until Fri 6:00 PM. Also Gale Warning (may apply) from Fri 6:00 PM, end time unknown. Also Small Craft Advisory from Sat 9:00 AM until Sun 3:00 AM")]),
            "a_start_nobody_knows_stays_said": ([alert(GALE, pt(11, 9), pt(11, 18), OFF), alert(SCA, None, pt(13, 3), OFF)],
                [("Offshore", True, "Offshore: Gale Warning | Until Fri 6:00 PM. Also Small Craft Advisory (may apply), start time unknown, until Sun 3:00 AM")]),
            "in_its_last_minute_its_still_there": ([alert(GALE, pt(11, 9), FIX + datetime.timedelta(seconds=45), OFF)], [("Offshore", True, "Offshore: Gale Warning | Until Fri 12:15 PM")]),
            "a_tsunami_advisory_leads": ([alert("Tsunami Advisory", pt(11, 9), pt(11, 21), OFF), alert(SCA, pt(12, 4), pt(12, 12), OFF)], [("Offshore", False, "Offshore: Tsunami Advisory | Until Fri 9:00 PM, then Small Craft Advisory from Sat 4:00 AM until Sat 12:00 PM")]),
            "a_storm_surge_doesnt_hide_the_gale_thats_on": ([alert("Storm Surge Warning", pt(11, 9), pt(11, 15), OFF), alert(GALE, pt(11, 9), pt(11, 21), OFF)], [("Offshore", True, "Offshore: Storm Surge Warning | Until Fri 3:00 PM. Also Gale Warning until Fri 9:00 PM")]),
            "one_with_no_length_hides_nothing": ([alert(GALE, pt(11, 13), pt(11, 13) + datetime.timedelta(seconds=45), OFF), alert("Dense Fog Advisory", pt(11, 9), pt(11, 17), OFF)], [("Offshore", True, ["Gale Warning", "Dense Fog Advisory until Fri 5:00 PM"])]),
            "seas_after_the_wind_is_in_order": ([alert(GALE, pt(11, 9), pt(11, 18), OFF), alert(SEAS, pt(11, 18), pt(12, 6), OFF)], [("Offshore", True, "Offshore: Gale Warning | Until Fri 6:00 PM, then Hazardous Seas Warning until Sat 6:00 AM")]),
            "one_warning_both_areas": ([alert(GALE, pt(11, 9), pt(12, 18), IN, OFF)], [("Offshore", True, ["Gale Warning", "Until Sat 6:00 PM"]), ("Inshore", True, ["Gale Warning", "Until Sat 6:00 PM"])]),
        }
        for name, (alerts, want) in CASES.items():
            ctx, pg, errs, box = await page(chart("2026-12-10"), alerts=alerts, vp=(320, 640))
            g = await pg.evaluate(BANNERS)
            rows = (g or {}).get("rows") or []
            def fits(row, w):
                area, warn, words = w
                if isinstance(words, str): return f"{row['title']} | {row['detail']}" == words and row["warn"] == warn
                text = f"{row['title']} {row['detail']}"; at = -1
                for x in words:
                    at = text.find(x, at + 1)
                    if at < 0: return False
                return row["title"].find(area) >= 0 and row["warn"] == warn
            check(f"{name}: one_banner_per_area_in_the_right_words", len(rows) == len(want) and all(fits(*x) for x in zip(rows, want)), g)
            check(f"{name}: no_more_count_nothing_cut_and_read_aloud", g and not re.search(r"\+\s?\d", g["all"]) and g["wide"] and not g["cut"] and all(r["title"] in g["say"] for r in rows), g)
            await pg.screenshot(path=f"{OUT}/home-{name}-320.png")
            if name == "gale_then_advisory":   # the next check fails: the same banners, called last known, and nothing called clear
                box["alerts"] = None
                await refresh(pg)
                g = await pg.evaluate(BANNERS)
                check("a_failed_check_keeps_the_banners_and_says_last_known", g and len(g["rows"]) == 2 and all("Last known" in f"{r['title']} {r['detail']}" for r in g["rows"]), g)
            await ctx.close()
        # a warning that may not reach this harbor says so; no warnings, no banner; warnings never read say that
        limited = alert(GALE, pt(11, 9), pt(12, 18), OFF); limited["properties"]["certainty"] = "Possible"
        ctx, pg, errs, _ = await page(chart("2026-12-10"), alerts=[limited])
        g = await pg.evaluate(BANNERS); check("a_possible_match_says_may_apply", g and "May apply" in g["all"] and "Until Sat 6:00 PM" in g["all"], g); await ctx.close()
        ctx, pg, errs, _ = await page(chart("2026-12-10")); g = await pg.evaluate(BANNERS); check("no_warnings_no_banner", g is None, g); await ctx.close()
        ctx, pg, errs, _ = await page(chart("2026-12-10"), alerts=None); g = await pg.evaluate(BANNERS); check("a_first_check_that_fails_says_so", g and "Couldn’t check warnings" in g["all"], g); await ctx.close()
        # the map's header names the day too, when a warning starts on another day
        ctx, pg, errs, _ = await page(chart("2026-12-10"), alerts=[alert(GALE, pt(12, 0), pt(13, 2), OFF)])
        s = await pg.evaluate("document.querySelector('#stamp').textContent"); check("the_maps_header_gives_the_day_with_the_start_time", "from Sat 12:00 AM" in s, s); await ctx.close()
        ctx, pg, errs, _ = await page(chart("2026-12-10"), alerts=[alert(GALE, pt(11, 9), pt(11, 22), OFF), alert(STORM, pt(11, 22), pt(12, 6), OFF)])
        s = await pg.evaluate("document.querySelector('#stamp').textContent"); check("the_maps_header_has_the_gale_in_effect_before_the_storm_to_come", "Gale warning offshore" in s and "from" not in s, s); await ctx.close()

        # ---- the whole list or only part of it (Dec 23, seen live: both active warnings were updates of earlier ones, and Home said "Couldn't check warnings")
        # The Weather Service's active list is the full list, whatever kind of message each warning is; only a reply that says there is more is a part
        WHOLE = {"type": "FeatureCollection", "title": "Current watches, warnings, and advisories", "updated": FIX.isoformat()}
        SENDER = "w-nws.webmaster@noaa.gov"
        def sent(a, hours, kind="Alert", of=None):   # a warning as the service sends it; `of`: the earlier message it updates or cancels
            q = a["properties"]; q.update(sender=SENDER, sent=(FIX - hours * H).isoformat(), messageType=kind, status="Actual", references=[])
            if kind != "Alert":
                o = of["properties"] if of else {"id": "urn:test:earlier:" + q["id"], "sent": (FIX - (hours + 8) * H).isoformat()}
                q["references"] = [{"identifier": o["id"], "sender": SENDER, "sent": o["sent"]}]
            return a
        CHECKED = """(() => { const a = JSON.parse(localStorage.getItem('sfc.alerts') || '{}'), b = document.querySelector('#alertBox');
          return { at: a.at, partial: a.partial, damaged: a.damaged, names: (a.list || []).map(x => x.event + (x.cached ? ' (saved)' : '')), plan: b.hidden ? '' : b.textContent.replace(/\\s+/g, ' ').trim() }; })()"""
        async def told(pg): return {"home": await pg.evaluate(BANNERS), **(await pg.evaluate(CHECKED))}
        def home(g): return g["home"]["all"] if g["home"] else ""
        UNREAD = r"couldn’t|not checked|Incomplete|No answer|Last known"
        def full(g): return g["at"] and not g["partial"] and not g["damaged"] and not re.search(UNREAD, home(g) + g["plan"], re.I)
        near = lambda: sent(alert(SCA, pt(11, 9), pt(13, 3), IN), 4, "Update"); far = lambda n, z: sent(alert(SCA, pt(11, 2), pt(11, 18), z, n=n), 5, "Update")
        gale = lambda: sent(alert(GALE, pt(11, 9), pt(12, 18), OFF, n=5), 6)
        for name, alerts, says in (("all_updates_in_other_waters", [far(1, "PZZ655"), far(2, "PZZ650")], None), ("all_updates_here", [near(), far(2, "PZZ650")], "Small Craft Advisory"),
                                   ("updates_and_a_new_warning", [near(), gale()], "Gale Warning"), ("an_empty_list", [], None)):
            ctx, pg, errs, _ = await page(chart("2026-12-10"), alerts=alerts, reply=WHOLE); g = await told(pg)
            check(f"{name}: a_full_list_counts_as_checked", full(g) and (says in home(g) if says else not g["home"]) and not errs, g); await ctx.close()
        for name, more in (("another_page_follows", {**WHOLE, "pagination": {"next": "https://api.weather.gov/alerts/active?cursor=x"}}), ("marked_partial", {**WHOLE, "partial": True}),
                           ("marked_incomplete", {**WHOLE, "complete": False}), ("updates_with_no_sign_of_a_full_list", {})):
            for what, alerts in (("updates", [far(1, "PZZ655")]), *(() if not more else (("a_new_warning", [gale()]), ("nothing", [])))):
                ctx, pg, errs, _ = await page(chart("2026-12-10"), alerts=alerts, reply=more); g = await told(pg)
                check(f"{name}, {what}: a_part_of_the_list_still_says_not_checked", not g["at"] and g["partial"] and re.search("couldn’t", home(g), re.I) and "couldn’t be checked" in g["plan"], g)
                check(f"{name}, {what}: and_never_says_the_service_didnt_answer", "Incomplete" in g["plan"] and "No answer" not in g["plan"], g["plan"]); await ctx.close()
        # after a good check: a cancellation takes the warning off, an update replaces it, a part of the list leaves it standing, and a full list without it ends it
        for name, then, more, left, ok in (
                ("a_cancelled_warning", lambda o: [sent(alert(GALE, pt(11, 9), pt(12, 18), OFF, n=6), 0.1, "Cancel", o)], WHOLE, [], True),
                ("an_updated_warning", lambda o: [sent(alert(STORM, pt(11, 9), pt(12, 20), OFF, n=6), 0.1, "Update", o)], WHOLE, [STORM], True),
                ("a_full_list_of_updates_without_it", lambda o: [near()], WHOLE, [SCA], True),
                ("a_part_of_the_list_without_it", lambda o: [near()], {**WHOLE, "partial": True}, [SCA, GALE + " (saved)"], False),
                ("an_older_copy_of_the_list_without_it", lambda o: [near()], {**WHOLE, "updated": (FIX - 7 * H).isoformat()}, [SCA, GALE + " (saved)"], False)):
            old = gale(); ctx, pg, errs, box = await page(chart("2026-12-10"), alerts=[old], reply=WHOLE); first = await told(pg)
            box.update(alerts=then(old), reply=more); await refresh(pg); g = await told(pg)
            check(f"{name}: is_told_right_after_a_good_check", full(first) and GALE in home(first) and g["names"] == left and bool(full(g)) == ok and (GALE in home(g)) == (not ok) and ("Last known" in home(g)) == (not ok) and not errs, [first, g])
            if ok:   # asked again with the same reply: still checked
                await refresh(pg); g = await told(pg); check(f"{name}: and_the_next_check_agrees", full(g) and g["names"] == left, g)
            await ctx.close()

        # ---- the four looks, at both widths: readable, and one warning looks like several
        for look, st in LOOKS.items():
            for w in (320, 390):
                ctx, pg, errs, box = await page(chart("2026-12-08"), alerts=CASES["gale_then_advisory"][0], state=st, vp=(w, 844))
                c = await pg.evaluate(CONTRAST); g = await pg.evaluate(BANNERS)
                check(f"{look}_{w}: every_word_on_the_banners_is_at_least_4_5_to_1", len(c) == 4 and all(x["ratio"] >= 4.5 for x in c), c)
                check(f"{look}_{w}: nothing_cut_or_off_the_side", g["wide"] and not g["cut"], g)
                if look == "nv": check(f"{look}_{w}: red_on_black", all(sum(x["bg"][:3]) <= 60 and x["ink"][0] >= 180 and x["ink"][2] <= 20 for x in c), c)
                await pg.screenshot(path=f"{OUT}/home-{look}-{w}.png")
                box["alerts"] = [CASES["gale_then_advisory"][0][0]]
                await refresh(pg)
                one = await pg.evaluate(CONTRAST)
                check(f"{look}_{w}: a_single_warning_has_the_same_look", len(one) == 2 and one[0]["bg"] == c[0]["bg"] and one[0]["ink"] == c[0]["ink"], [c[0], one])
                check(f"{look}_{w}: no_page_errors", not errs, errs); await ctx.close()

        # ---- the map's top corner on a phone with the crosshair and the currents on (an iPhone screenshot, Dec 22): the folded "Now" button
        # covered the crosshair's numbers; and an old look's words fit the header
        for vp in ((320, 640), (390, 720), (390, 844)):
            ctx, pg, errs, _ = await page(chart("2026-12-08"), vp=vp, path="index.html#map", state={"mode": "temps", "ov": "temp", "cross": True, "cur": "now", "toolsOpen": True})
            await pg.wait_for_timeout(600)
            o = await pg.evaluate("""(() => { const r = s => document.querySelector(s).getBoundingClientRect(), a = r('#curPick'), b = r('#hud'), t = document.querySelector('#stamp');
              return { shown: a.width > 0 && b.width > 0, over: a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom, pick: [a.left, a.top, a.right, a.bottom], hud: [b.left, b.top, b.right, b.bottom], stamp: t.textContent, cut: t.scrollHeight > t.clientHeight + 1 }; })()""")
            check(f"map_{vp[0]}x{vp[1]}: the_now_button_never_covers_the_crosshairs_numbers", o["shown"] and not o["over"], o)
            check(f"map_{vp[0]}x{vp[1]}: the_headers_words_arent_cut", not o["cut"], o)
            await pg.add_style_tag(content="body, button { font-family: 'DejaVu Sans' !important }"); await pg.wait_for_timeout(300)   # (each machine has its own system font: this is a wide one)
            o = await pg.evaluate("(() => { const t = document.querySelector('#stamp'); return { cut: t.scrollHeight > t.clientHeight + 1, sizes: [t.scrollHeight, t.clientHeight, t.clientWidth] }; })()")
            check(f"map_{vp[0]}x{vp[1]}: nor_in_a_wide_system_font", not o["cut"], o)
            await pg.screenshot(path=f"{OUT}/map-{vp[0]}x{vp[1]}.png"); await ctx.close()

        # a fresh look's words fit too: the smallest phones leave out the buoys' time (each buoy's own card has it)
        for vp in ((320, 640), (360, 740), (390, 844)):
            for face in ("", "DejaVu Sans"):
                ctx, pg, errs, _ = await page(chart("2026-12-10"), vp=vp, path="index.html#map", state={"mode": "temps", "ov": "temp"})
                if face: await pg.add_style_tag(content=f"body, button {{ font-family: '{face}' !important }}"); await pg.wait_for_timeout(300)
                o = await pg.evaluate("(() => { const t = document.querySelector('#stamp'); return { says: t.innerText.replace(/\\s+/g, ' ').trim(), cut: t.scrollHeight > t.clientHeight + 1 }; })()")
                check(f"map_{vp[0]}{'_wide_font' if face else ''}: a_fresh_looks_words_arent_cut", not o["cut"] and o["says"].startswith("Temps Dec 10") and ("buoys" in o["says"]) == (vp[0] >= 360) and not o["says"].endswith("·"), o); await ctx.close()

        # ---- Settings and the map key
        ctx, pg, errs, _ = await page(chart("2026-12-10"), path="index.html#map")
        html = await pg.evaluate("document.body.textContent")
        check("settings_says_auto_is_day_then_night", "Auto is Day by day and Night after dark." in html and "follows the phone" not in html, re.findall(r"Auto[^.]{0,60}\.", html)[:4])
        await pg.evaluate("sfcT.map.setView([32.85, -117.3], 12, { animate: false }) && 0"); await pg.wait_for_timeout(1200)
        k = await pg.evaluate("document.querySelector('#legend').textContent")
        check("the_map_key_names_red_and_purple_areas", "red: no fishing" in k and "purple: limited fishing" in k, k)
        await ctx.close(); await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
