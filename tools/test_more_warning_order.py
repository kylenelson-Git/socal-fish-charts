"""Check the warnings shown at Home, in Notices, and in a trip and its shared text.

    python3 tools/test_more_warning_order.py
"""
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright

from test_trip_restrictions import check, errors
from test_warning_order import IN, OFF, NOW, alert, no_plan, plan

WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "https://warnings.test/"
ASSETS = {BASE + f.relative_to(WEB).as_posix(): f
          for folder in (WEB, WEB / "vendor", WEB / "fonts")
          for f in folder.iterdir() if f.suffix in {".html", ".js", ".css", ".woff2"} and f.name != "sw.js"}

# A flat two-by-two chart, a fictional harbor and one fishing spot.
DATA = {
    "app": dict(built=NOW.isoformat(), grid=dict(lat0=31, lon0=-119, res=3, nx=2, ny=2),
                temp="t8:ZGRkZA==", depth="q8:WlpaWg==", range=[60, 70], days=[NOW.date().isoformat()],
                headline=dict(h1="Test", lede="Test", buoyEnd="Apr 15"), stats=dict(src="blend"),
                sdays=[], buoys=[], iso=[], brk=[], contFm=[], land=[], rings=[], heads=[]),
    "spots": dict(ports=[dict(id="port", n="Test Harbor", lat=32.69, lon=-117.25, z=[IN, OFF], tide=None)],
                  spots=[dict(id="bank", n="Test Bank", s="Bank", lat=32.72, lon=-117.55, txt="Bank")]),
    "zones": dict(zones={IN: dict(rings=[[[32, -118], [32, -117], [33, -117], [33, -118]]])}),
    "mpa": dict(areas=[]),
}


async def open_home(ctx, rows, now=NOW, running=False):
    async def local(route):
        url = route.request.url.split("?")[0]
        if url == "https://api.weather.gov/alerts/active":
            return await route.fulfill(json={"type": "FeatureCollection", "updated": now.isoformat(), "features": rows}, headers={"Access-Control-Allow-Origin": "*"})
        if url in ASSETS:
            return await route.fulfill(path=ASSETS[url])
        for key, value in DATA.items():
            if url == BASE + f"data/{key}.json":
                return await route.fulfill(json=value)
        await route.abort()

    await ctx.route("**/*", local)
    await ctx.route_web_socket("**/*", lambda ws: ws.close())
    page = await ctx.new_page()
    page.set_default_timeout(12000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    if running:
        await page.clock.install(time=now)
    else:
        await page.clock.set_fixed_time(now)
    await page.add_init_script("""
        localStorage.setItem('sfc.test', '1');
        localStorage.setItem('sfc.portSet', '1');
        localStorage.setItem('sfc.state', JSON.stringify({port: 0}));
        localStorage.setItem('sfc.ver', '"0.28.0"');
        navigator.share = async d => { window.__shared = d.text; };
    """)
    await page.goto(BASE + "index.html", wait_until="domcontentloaded")
    await page.wait_for_selector("body[data-ready='1']")
    await page.wait_for_selector("#warnChip .ht > span")
    return page


async def inshore_wind(page):
    cell = page.locator("#line .hwarnc")
    wind = await cell.locator(".hval").inner_text()
    event = await cell.locator(".hsub").first.inner_text()
    check("Home pairs the inshore gale with its wind", (wind, event) == ("W 35–45 KN", "Gale warning"), (wind, event))


async def possible_storm(page):
    await inshore_wind(page)
    await page.locator("#warnChip").dispatch_event("click")
    # One tap from Home now opens the Notices card.
    labels = ["Gale Warning", "May apply · Storm Warning"]
    await page.locator("#alertBox").wait_for()
    notices = [s.strip() for s in await page.locator("#alertBox .al.warn strong:visible").all_inner_texts()]
    check("Notices lists the match before the possible warning", notices == labels, notices)

    await page.locator("#hpage [data-pt=trip]").dispatch_event("click")
    await page.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    trip = await plan(page)
    lead = await page.locator("#planOut .planlead b:visible").all_inner_texts()
    detail = await page.locator("#planOut .planmore").inner_text()
    check("The leading warning gives the gale's wind",
          lead == ["Gale Warning"] and "West winds 35 to 45 kt" in detail, (lead, detail))
    lines = trip["share"].splitlines()
    check("The share includes the gale's wind with the gale",
          any(line.startswith("Gale Warning") and "West winds 35 to 45 kt" in line for line in lines), lines[:4])

    await no_plan(page)
    form = await page.locator("#planOut .al.warn strong:visible").all_inner_texts()
    check("The form keeps the storm qualified after clearing the plan", form == labels, form)


async def offshore_storm(page):
    title = await page.locator("#warnChip b").first.inner_text()
    check("The offshore storm leads Home", title == "Storm Warning now, until Thu 4 PM", title)
    await inshore_wind(page)


async def later_storm(page):
    # The gale is in effect at 10 am. The storm takes over from 1 to 4 pm, then the gale resumes.
    titles = await page.locator("#warnChip b").all_inner_texts()
    check("The stronger inshore warnings come first",
          titles == ["Storm Warning, Thu 1 PM to Thu 4 PM", "Hazardous Seas Warning now, until Thu 8 PM"], titles)
    detail = await page.locator("#warnChip small").first.inner_text()
    check("Home also names the gale already in effect",
          detail == "Gale Warning now", detail)

    await page.locator("#warnChip").dispatch_event("click")
    card = page.locator("#hch-warn")
    await card.wait_for()
    title = await card.locator(".hclab").inner_text()
    summary = await card.locator(".hcsum").inner_text()
    check("Notices leads with the current gale and names the storm next",
          title.lower() == "gale warning" and "Storm Warning" in summary, (title, summary))
    check("Notices counts only the unnamed warning", "+1 more" in summary, summary)


async def main():
    gale = alert("Gale Warning", -2, 8, IN)
    cases = [
        # Both warnings extend through the next morning's trip.
        (possible_storm, [alert("Gale Warning", -2, 40, IN), alert("Storm Warning", -1, 30, IN, sure="Possible")]),
        (offshore_storm, [gale, alert("Storm Warning", -1, 6, OFF)]),
        (later_storm, [gale, alert("Hazardous Seas Warning", -3, 10, OFF), alert("Storm Warning", 3, 6, IN)]),
    ]
    async with async_playwright() as pw:
        async with await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"]) as browser:
            for scenario, rows in cases:
                for feed in (rows, rows[::-1]):
                    print(scenario.__name__, [row["properties"]["event"] for row in feed])
                    # Online, as a phone is that gets an answer (one that says it's offline can't have checked: 0.36.97).
                    # Nothing real is asked: every request is answered or refused by open_home.
                    async with await browser.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                                         viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True) as ctx:
                        page = await open_home(ctx, feed)
                        await scenario(page)
    if errors:
        raise SystemExit("FAILED: " + "; ".join(errors))
    print("All warning display checks passed")


if __name__ == "__main__":
    asyncio.run(main())
