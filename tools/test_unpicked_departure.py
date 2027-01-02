"""Trip Plan and simulated shares need a chosen departure and known coverage for a clean check."""
import asyncio
import re
from playwright.async_api import async_playwright
import test_plan_short as PS
import test_trip_restrictions as T
from test_weather_asks import until


async def visit(browser, choice):
    pick = choice == 'home'
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                    has_touch=True, service_workers="block", timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: T.check("page error", False, repr(e)))
    await pg.clock.set_fixed_time(T.APR)
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(T.BASE) else r.abort())
    await pg.route("https://api.tidesandcurrents.noaa.gov/**", PS.tides)
    await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(
        json={"type": "FeatureCollection", "updated": T.APR.isoformat(), "features": []},
        headers={"Access-Control-Allow-Origin": "*"}))
    await pg.add_init_script("""
        localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.tipsSeen','1');
        window.sharedTestText = '';
        navigator.share = async d => { window.sharedTestText = d.text; };
        const original = window.fetch.bind(window);
        const loading = new Promise(resolve => window.finishLoading = resolve);
        window.fetch = async (input, opts) => {
          const path = new URL(input.url || input, location.href).pathname;
          if (path.endsWith('/data/app.json') || path.endsWith('/data/spots.json')) await loading;
          return original(input, opts);
        };
    """)
    tag = choice
    try:
        await pg.goto(T.BASE + "index.html", wait_until="domcontentloaded")
        await until(pg, "window.sfcHomeUp && window.sfcT?.home")
        if pick:
            await pg.evaluate("finishLoading()")
            await pg.locator('#portList button[data-i="0"]').click(timeout=12000)
            await until(pg, "document.body.dataset.ready === '1' && sfcT.home.portSet()")
            await pg.wait_for_timeout(450)
        await pg.locator("#tiles [data-go=plan]").click(timeout=5000)
        await until(pg, "sfcT.home.cur === 'plan'")
        if not pick:
            await pg.evaluate("finishLoading()")
        await until(pg, """document.body.dataset.ready === '1' &&
                       JSON.parse(localStorage.getItem('sfc.alerts'))?.at === Date.now()""")
        await pg.locator('#hpage [data-pt=trip]').click(timeout=5000)
        await pg.evaluate("v => sfcT.plan.fix(v)", PS.CALM)
        if choice == 'trip':
            # Choose another departure and then the default, without choosing a Home harbor.
            await pg.select_option("#planPort", label="Mission Bay")
            await pg.select_option("#planPort", label="Dana Point Harbor")
        stamp = await pg.evaluate("sfcT.plan.stamp()")
        await pg.evaluate(T.choose("Yellowtail", "50"))
        if choice == 'unpicked':
            await until(pg, "document.activeElement === document.querySelector('#planPort')")
            T.check(tag + " blocks planning without a chosen departure",
                    await pg.evaluate("""n => !sfcT.home.portSet() && sfcT.plan.stamp() === n &&
                      !sfcT.plan.last() && !document.querySelector('#planPort').value &&
                      document.querySelector('#planOut').innerText.includes('Choose your departure harbor.') &&
                      !document.querySelector('#planShare') && !window.sharedTestText.length""", stamp))
            return
        await until(pg, f"sfcT.plan.stamp() > {stamp} && sfcT.plan.last()?.spots.length")
        await pg.locator("#planOut .planverdict").first.wait_for(state="visible", timeout=8000)
        plan = await pg.evaluate("sfcT.plan.last()")
        T.check(tag + " starts at Dana Point and has the expected choice state",
                plan["departure"] == "Dana Point Harbor" and not plan["advs"]
                and await pg.evaluate("sfcT.home.portSet()") == pick, plan["departure"])
        seen = await pg.evaluate(PS.SEEN)
        await pg.evaluate("document.querySelector('#planShare').click()")
        await until(pg, "window.sharedTestText.length > 0")
        for label, words in (("Plan", seen), ("simulated share", await pg.evaluate("window.sharedTestText"))):
            lines = re.findall(r"(?:No marine warnings found[^.]*|Marine warnings checked [^.]*) PT[.]", words, re.I)
            expected = "No marine warnings found for the harbor’s or stops’ forecast zones, checked "
            T.check(tag + " " + label + " reports a fresh check without assuming a choice",
                    len(lines) == 1 and lines[0].startswith(expected), lines)
    finally:
        await ctx.close()


async def missing_zones(browser, saved, active, unrelated=False):
    """A current bulletin feed can arrive even when the zone map never does."""
    tag = f"missing zones, saved={saved}, Gale={active}, unrelated map={unrelated}"
    alerts = T.gale(T.APR, ["PZZ740", "PZZ745"], 0, 60) if active else {"features": []}
    alerts.update(type="FeatureCollection", updated=T.APR.isoformat())
    marks = [dict(id="m", name="Secret", type="pin", lat=33.36, lon=-117.62)] if saved else []
    # The 267 is within range. The 43 is just outside, leaving only the invented pin in saved cases.
    pg = await T.open_app(browser, T.APR, alerts=alerts, marks=marks, only=["f43" if saved else "r267"])
    try:
        # The chart can suggest extra temperature-break stops independently of the named spots.
        async def no_break_stops(route):
            data = await (await route.fetch()).json()
            data["brk"] = []
            await route.fulfill(json=data)
        await pg.route("**/data/app.json*", no_break_stops)
        if unrelated:
            # A real polygon in the fixture, but nowhere near the public stop.
            async def other_area(route):
                data = await (await route.fetch()).json()
                data["zones"] = {"PZZ650": data["zones"]["PZZ650"]}
                await route.fulfill(json=data)
            await pg.route("**/data/zones.json*", other_area)
        else:
            await pg.route("**/data/zones.json*", lambda route: route.abort())
        await pg.route("https://api.tidesandcurrents.noaa.gov/**", PS.tides)
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
        await T.to_plan(pg)
        await pg.evaluate("f => sfcT.plan.fix(f)", PS.CALM)
        await pg.select_option("#planPort", label="Dana Point Harbor")
        await until(pg, """(() => {
            const a = JSON.parse(localStorage.getItem('sfc.alerts'));
            return a && a.at === Date.now() && a.seen === a.at && !a.partial && !a.damaged && navigator.onLine;
        })()""")
        result = await PS.plan(pg, tag, T.choose("Yellowtail", "50"))
        stops = result["P"]["spots"]
        T.check(tag + " exercises the intended plan",
                len(stops) == 1 and stops[0]["mine"] == saved
                and await pg.evaluate("s => sfcT.plan.zoneAt(s.lat, s.lon)", stops[0])
                == (None if unrelated else "not loaded"), stops)
        T.check(tag + " keeps saved stops private",
                not re.search(r"Secret|33[.]36|117[.]62", result["share"])
                and ("saved spots" in result["share"].lower()) == saved)
        for where, text in (("Plan", result["seen"]), ("Share", result["share"])):
            T.check(tag + " " + where + " gives no positive claim",
                    not re.search(r"checked forecast zones|marine warnings checked|no marine warnings found"
                                  r"|last complete warning check|zone check only", text, re.I))
            T.check(tag + " " + where + " directs the reader to NWS",
                    "Marine warnings not checked. Check NWS before leaving." in text)
            if unrelated:
                T.check(tag + " " + where + " still dates the feed",
                        re.search(r"Warning feed as of [^.]+ PT\.", text) and "Zone coverage is incomplete" in text)
            T.check(tag + " " + where + " preserves the warning", ("gale warning" in text.lower()) == active)
    finally:
        await pg.context.close()


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for choice in ("unpicked", "home", "trip"):
            try:
                await visit(browser, choice)
            except Exception as error:
                T.check(f"visit {choice} completed", False, repr(error))
        for saved in (False, True):
            for active in (False, True):
                try:
                    await missing_zones(browser, saved, active)
                except Exception as error:
                    T.check(f"missing zones saved={saved} Gale={active} completed", False, repr(error))
        await missing_zones(browser, False, False, unrelated=True)
        await browser.close()
    if T.errors:
        raise SystemExit("FAILED: " + ", ".join(T.errors))
    print("ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
