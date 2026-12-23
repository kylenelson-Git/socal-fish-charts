"""When the temperatures are marked old (Kyle's rule, Dec 23, 2026; it replaces the Dec 12 one, where a feed's trouble marked Home too): by age only, from
before yesterday or when the app can't tell if there is a newer map, on Home, the map's line and Plan's temperature card alike.
    python3 tools/run_gate.py --only test_old_mark.py"""
import asyncio, datetime, json, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc); H = datetime.timedelta(hours=1)   # Friday Dec 11, 12:15 PM in San Diego
def zulu(t): return t.strftime('%Y-%m-%dT%H:%MZ')
def chart(look, built=0, heads=(), nasa=False):   # data/app.json with this newest satellite look, built so many hours ago
    def f(d):
        d["stats"]["fromSharp"] = look; d["built"] = d["asof"] = zulu(FIX - built * H); d["heads"] = list(heads)
        if nasa: d["sharpVia"] = "NOAA/STAR ACSPO via NASA PO.DAAC"
    return f
NASA = "NOAA’s server isn’t delivering its newest sharp temperature map, so this chart uses NASA’s copy of the same map (newest day Thu Dec 10)."
MISSED = "The gap-free temperature blend (NASA MUR) didn’t download this time. The chart is using the last good copy."
COLOR = "NOAA’s servers aren’t listing the water color map (Sentinel-3) right now."
FAILED = "Today’s chart couldn’t be built, so this is the last good one."
CASES = (   # name, chart, the phone's saved copy?, old?, how the map's line starts
    ("yesterday_from_nasas_copy", chart("2026-12-10", heads=[NASA, MISSED], nasa=True), False, False, "Temps from NASA’s copy, Dec 10, 1 day old: satellites tuned to"),
    ("yesterday_with_a_feed_down", chart("2026-12-10", heads=[MISSED]), False, False, "Temperatures from Dec 10, 1 day old: satellites tuned to"),
    ("two_days_with_nothing_wrong", chart("2026-12-09"), False, True, "Temps Dec 9, 2 days old: satellites tuned to"),
    ("two_days_from_nasas_copy", chart("2026-12-09", heads=[NASA, COLOR], nasa=True), False, True, "Temps Dec 9, 2 days old, from NASA’s copy. NOAA’s server isn’t delivering"),
    ("two_days_with_only_the_water_color_down", chart("2026-12-09", heads=[COLOR]), False, True, "Temps Dec 9, 2 days old: satellites tuned to"),
    ("two_days_with_only_the_gap_free_blend_down", chart("2026-12-09", heads=[MISSED]), False, True, "Temps Dec 9, 2 days old: satellites tuned to"),
    ("three_days_and_the_chart_couldnt_be_built", chart("2026-12-08", built=60, heads=[FAILED]), False, True, "Temps Dec 8, 3 days old. Today’s chart couldn’t be built"),
    ("yesterday_but_the_phone_cant_tell", chart("2026-12-10", built=30), True, True, "Temps Dec 10, 1 day old. This phone couldn’t check"))
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900]}", flush=True)
LINE = "(() => { const n = document.querySelector('#tbNote'); return { t: n.textContent.trim(), warn: n.classList.contains('warn') }; })()"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(change, saved=False, path="index.html", state=None):
            ctx = await b.new_context(viewport={'width': 320, 'height': 640}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(json={"features": []}, headers={"Access-Control-Allow-Origin": "*"}))   # no warnings: the label at the top is about the temperatures alone
            async def app(route):
                body = json.loads(await (await route.fetch()).text()); change(body)
                await route.fulfill(status=200, content_type='application/json', headers={'X-SFC-Saved': '1'} if saved else {}, body=json.dumps(body))   # the header the offline copy carries (sw.js)
            await pg.route("**/data/app.json", app)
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
            check(f"{name}: the_label_at_the_top_has_the_day_and_is_yellow_only_when_old", ("days old" in top["t"]) == (old and "1 day" not in starts) and re.search(r"Dec \d+", starts)[0] in top["t"] and (old or not top["yellow"]) and top["sign"] == bool(app["heads"] or top["yellow"]), top)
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
        await ctx.close(); await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
