"""When the temperatures are marked old (Kyle's rule, Dec 23, 2026; it replaces the Dec 12 one, where a feed's trouble marked Home too): by age only, from
before yesterday or when the app can't tell if there is a newer map, on Home, the map's line and Plan's temperature card alike.
    python3 tools/run_gate.py --only test_old_mark.py"""
import asyncio, datetime, json, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc); H = datetime.timedelta(hours=1)   # Friday Dec 11, 12:15 PM in San Diego
def zulu(t): return t.strftime('%Y-%m-%dT%H:%MZ')
def chart(look, built=0, heads=(), nasa=False, blend=False):   # data/app.json with this newest satellite look, built so many hours ago
    def f(d):
        d["stats"]["fromSharp"] = look; d["built"] = d["asof"] = zulu(FIX - built * H); d["heads"] = list(heads)
        if blend: d["sdays"] = []; d["brk"] = []; d["stats"].update(fromSharp=None, src="blend", blendDay=look, w=0.0)   # a build without the sharp map
        if nasa: d["sharpVia"] = "NOAA/STAR ACSPO via NASA PO.DAAC"
    return f
NASA = "NOAA’s server isn’t delivering its newest sharp temperature map, so this chart uses NASA’s copy of the same map (newest day Thu Dec 10)."
MISSED = "The gap-free temperature blend (NASA MUR) didn’t download this time. The chart is using the last good copy."
COLOR = "NOAA’s servers aren’t listing the water color map (Sentinel-3) right now."
FAILED = "Today’s chart couldn’t be built, so this is the last good one."
BLEND = "No sharp satellite map since Wed Dec 9, 8:00 AM: this chart is NASA’s smoother gap-free blend tuned to the buoys."
CASES = (   # name, chart, the phone's saved copy?, old?, how the map's line starts
    ("yesterday_from_nasas_copy", chart("2026-12-10", heads=[NASA, MISSED], nasa=True), False, False, "Temps from NASA’s copy, Dec 10, 1 day old: satellites tuned to"),
    ("yesterday_with_a_feed_down", chart("2026-12-10", heads=[MISSED]), False, False, "Temperatures from Dec 10, 1 day old: satellites tuned to"),
    ("yesterday_from_the_gap_free_blend", chart("2026-12-10", heads=[BLEND], blend=True), False, False, "NASA’s gap-free blend (Dec 10, 1 day old), no sharp map or breaks"),
    ("two_days_with_nothing_wrong", chart("2026-12-09"), False, True, "Temps Dec 9, 2 days old: satellites tuned to"),
    ("two_days_from_nasas_copy", chart("2026-12-09", heads=[NASA, COLOR], nasa=True), False, True, "Temps Dec 9, 2 days old, from NASA’s copy. NOAA’s server isn’t delivering"),
    ("two_days_with_only_the_water_color_down", chart("2026-12-09", heads=[COLOR]), False, True, "Temps Dec 9, 2 days old: satellites tuned to"),
    ("two_days_with_only_the_gap_free_blend_down", chart("2026-12-09", heads=[MISSED]), False, True, "Temps Dec 9, 2 days old: satellites tuned to"),
    ("three_days_and_the_chart_couldnt_be_built", chart("2026-12-08", built=60, heads=[FAILED]), False, True, "Temps Dec 8, 3 days old. Today’s chart couldn’t be built"),
    ("two_weeks_and_the_chart_couldnt_be_built", chart("2026-11-27", built=12 * 24, heads=[FAILED]), False, True, "Temps Nov 27, 14 days old. Today’s chart couldn’t be built"),   # it goes out again however old (plans/old-chart.md), and says so
    ("yesterday_but_the_phone_cant_tell", chart("2026-12-10", built=30), True, True, "Temps Dec 10, 1 day old. This phone couldn’t check"))
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900]}", flush=True)
TOP = "(e => ({ t: e.textContent.replace(/\\s+/g, ' ').trim(), yellow: e.classList.contains('adv'), said: e.getAttribute('aria-label') }))(document.querySelector('#stamp'))"
LINE = "(() => { const n = document.querySelector('#tbNote'); return { t: n.textContent.trim(), warn: n.classList.contains('warn') }; })()"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        newer = {}   # a page's newer Baja map: its day and build
        async def page(change, saved=False, path="index.html", state=None, baja=None):
            ctx = await b.new_context(viewport={'width': 320, 'height': 640}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(json={"type": "FeatureCollection", "updated": FIX.isoformat(), "features": []}, headers={"Access-Control-Allow-Origin": "*"}))   # no warnings: the label at the top is about the temperatures alone
            async def app(route):
                body = json.loads(await (await route.fetch()).text()); change(body)
                await route.fulfill(status=200, content_type='application/json', headers={'X-SFC-Saved': '1'} if saved else {}, body=json.dumps(body))   # the header the offline copy carries (sw.js)
            await pg.route("**/data/app.json", app)
            async def south(route):   # Baja's own map, from this day
                body = json.loads(await (await route.fetch()).text()); body["t"]["day"], body["built"] = newer.get(pg) or (baja, body["built"]); await route.fulfill(json=body)
            if baja: await pg.route("**/data/baja.json*", south)
            await pg.goto(BASE + path); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
            return ctx, pg, errs
        for name, change, saved, old, starts in CASES:
            ctx, pg, errs = await page(change, saved)
            r = await pg.evaluate("(() => { const c = document.querySelector('#ageChip'); return { home: c.textContent.trim(), old: c.classList.contains('old'), heads: document.querySelector('#headsBox').textContent }; })()")
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(300); await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(500)
            line = await pg.evaluate(LINE); top = await pg.evaluate("(e => ({ t: e.textContent.trim(), yellow: e.classList.contains('adv'), sign: !!e.querySelector('.ic') }))(document.querySelector('#stamp'))")
            await pg.evaluate("document.querySelector('#brandHome').click()"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await pg.wait_for_timeout(600)
            plan = await pg.evaluate("document.querySelector('[data-card=chart] .hcsub').classList.contains('old')"); app = {"stats": {}}; change(app)
            check(f"{name}: home_the_map_and_plan_say_{'old' if old else 'not_old'}", r["old"] == line["warn"] == plan == old and not errs, [r, line, plan])
            check(f"{name}: the_maps_line_has_the_day_and_whose_map_it_is", re.sub(r"^\W+", "", line["t"]).startswith(starts), line["t"][:200])
            check(f"{name}: the_label_at_the_top_has_the_day_and_is_yellow_from_three_days_or_when_it_cant_tell", ("days old" in top["t"]) == (old and "1 day" not in starts) and re.search(r"(Nov|Dec) \d+", starts)[0] in top["t"] and top["yellow"] == bool(re.search(r"\b(3|14) days", starts) or saved) and top["sign"] == bool(app["heads"] or top["yellow"]), top)
            told = sum(h in line["t"] for h in app["heads"]); left = len(app["heads"]) - told   # what the line doesn't say itself, it counts
            check(f"{name}: the_line_counts_only_what_it_leaves_out", re.findall(r"\((\d+) more in Plan\)", line["t"]) == ([str(left)] if told and left else []), line["t"])
            check(f"{name}: plan_lists_every_feeds_trouble", all(h in r["heads"] for h in app["heads"]), r["heads"]); await ctx.close()

        # a picked satellite day and Baja's own map keep their own day and words, however old the chart is
        ctx, pg, errs = await page(chart("2026-12-08"), path="index.html#map", state={"mode": "temps", "ov": "temp"})
        a = await pg.evaluate(LINE); await pg.evaluate("sfcT.map.setView([28.4, -115.6], 8, { animate: false }) && 0")
        for _ in range(40):   # its file comes the first time the map goes there
            if (await pg.evaluate(LINE))["t"].startswith("Baja"): break
            await pg.wait_for_timeout(200)
        baja = await pg.evaluate(LINE)
        await pg.evaluate("sfcT.map.setView([32.85, -117.4], 9, { animate: false }) && 0"); await pg.wait_for_timeout(700)
        await pg.evaluate("document.querySelector('#srcPick [data-src=sat]').click()"); await pg.wait_for_timeout(1200); sat = await pg.evaluate(LINE)
        await pg.evaluate("document.querySelector('#srcPick [data-src=best]').click()"); await pg.wait_for_timeout(400); back = await pg.evaluate(LINE)
        check("an_old_map_says_so_and_again_after_looking_elsewhere", a["warn"] and a == back and "Temps Dec 8, 3 days old. NOAA’s satellite feed is behind" in a["t"] and not errs, [a, back, errs])
        check("bajas_map_keeps_its_own_line", baja["t"].startswith("Baja: ") and not baja["warn"], baja)
        check("a_picked_satellite_day_keeps_its_own_line", sat["t"].startswith("NOAA and NASA satellites on") and not sat["warn"], sat)
        await ctx.close()

        # Baja's map is old by its own day, whatever the chart's (a build keeps one up to 3 days, a phone longer), and when the phone can't tell
        for name, change, saved, day, age, marked in (("a_day_behind", chart("2026-12-08"), False, "2026-12-10", "Dec 10, a day behind,", False), ("three_days_under_a_new_chart", chart("2026-12-10"), False, "2026-12-08", "Dec 8, 3 days old,", True),
                ("four_days_on_a_saved_copy", chart("2026-12-07", built=90), True, "2026-12-07", "Dec 7, 4 days old,", True), ("a_day_behind_but_the_phone_cant_tell", chart("2026-12-10", built=30), True, "2026-12-10", "Dec 10, a day behind,", True)):
            ctx, pg, errs = await page(change, saved, path="index.html#map", state={"mode": "temps", "ov": "temp"}, baja=day)
            await pg.evaluate("sfcT.map.setView([28.4, -115.6], 8, { animate: false }) && 0")
            for _ in range(40):
                if "Baja: " in (await pg.evaluate(LINE))["t"]: break
                await pg.wait_for_timeout(200)
            south_line = await pg.evaluate(LINE)
            check(f"bajas_map_{name}", age in south_line["t"] and south_line["warn"] == marked and ("couldn’t check for a newer chart" in south_line["t"]) == saved and not errs, south_line)
            # the label at the top names the map on screen: Baja's own day there, the chart's again back north (Dec 26, 2026)
            south_top = await pg.evaluate(TOP); late = "3 days" in age or saved; short = age.split(",")[0]; old_ = re.search(r"\d+ days old", age)
            check(f"the_label_at_the_top_names_bajas_day_{name}", south_top["t"].startswith(f"Baja temps {short}{' · ' + old_[0] if old_ else ' · 1 day old' if saved else ''}") and south_top["yellow"] == late and short in south_top["said"], south_top)
            if name == "a_day_behind":
                # Wind hides the water layer but the stamp still reports a
                # temperature day. That day must follow the area in view.
                await pg.locator('#modes [data-mode=wind]').click()
                await pg.wait_for_function("() => document.querySelector('#modes [data-mode=wind]').classList.contains('on')")
                wind_top = await pg.evaluate(TOP)
                check("wind_keeps_bajas_day", wind_top["t"].startswith("Baja temps Dec 10"), wind_top)
            if name == "three_days_under_a_new_chart":   # a newer map arrives while Baja is on screen (a slow refresh): the label changes with it, no move needed
                newer[pg] = ("2026-12-10", "2026-12-11T20:14Z"); await pg.evaluate("sfcT.loadBaja(true).then(() => 0)"); await pg.wait_for_timeout(500); new_top, new_line = await pg.evaluate(TOP), await pg.evaluate(LINE)
                check("a_newer_baja_map_changes_the_label_at_once", "Dec 10" in new_line["t"] and new_top["t"].startswith("Baja temps Dec 10") and not new_top["yellow"], [new_top, new_line])
            app = {"stats": {}}; change(app); north = "Temps Dec " + str(int(app["stats"]["fromSharp"][-2:]))
            await pg.evaluate("sfcT.map.setView([32.85, -117.4], 9, { animate: false }) && 0"); await pg.wait_for_timeout(500); north_top = await pg.evaluate(TOP)
            check(f"and_the_charts_again_back_north_{name}", north_top["t"].startswith(north), north_top)
            if saved:   # the newest day this phone has may not be the newest there is
                await pg.evaluate("sfcT.map.setView([32.85, -117.4], 9, { animate: false }) && 0"); await pg.evaluate("document.querySelector('#srcPick [data-src=sat]').click()"); await pg.wait_for_timeout(1200); sat = await pg.evaluate(LINE)
                check(f"a_picked_day_{name}_is_only_the_newest_on_this_phone", "(newest on this phone)" in sat["t"] and not sat["warn"], sat)
            await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
