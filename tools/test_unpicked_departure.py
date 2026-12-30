"""A default departure alone cannot establish where to report a clean warning check."""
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
            expected = "Marine warnings checked " if choice == "unpicked" else "No marine warnings found for the harbor’s or stops’ forecast zones, checked "
            T.check(tag + " " + label + " reports a fresh check without assuming a choice",
                    len(lines) == 1 and lines[0].startswith(expected), lines)
    finally:
        await ctx.close()


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for choice in ("unpicked", "home", "trip"):
            try:
                await visit(browser, choice)
            except Exception as error:
                T.check(f"visit {choice} completed", False, repr(error))
        await browser.close()
    if T.errors:
        raise SystemExit("FAILED: " + ", ".join(T.errors))
    print("ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
