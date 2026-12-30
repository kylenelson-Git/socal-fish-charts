"""Tides for old catches, using local web assets and invented tables only.

    python3 tools/test_more_logbook2.py
"""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "https://logbook.test/"
PREDICTIONS = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
NOW = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)

# A two-by-two chart and a harbor with no tide station of its own.
CHART = dict(built="2026-12-11T20:15Z", grid=dict(lat0=31, lon0=-119, res=3, nx=2, ny=2),
             temp="t8:ZGRkZA==", depth="u8:FBQUFA==", range=[60, 70], days=["2026-12-10"],
             headline=dict(h1="Test", lede="Test", buoyEnd="Dec 11"), stats=dict(src="blend"),
             sdays=[], buoys=[], iso=[], brk=[], contFm=[], land=[], rings=[])
HARBORS = dict(ports=[dict(id="test", n="Test Harbor", lat=32.8, lon=-117.2, tide=None)], spots=[])

ASSETS = {BASE + f.relative_to(WEB).as_posix(): f for folder in (WEB, WEB / "vendor", WEB / "fonts")
          for f in folder.iterdir() if f.suffix in {".js", ".css", ".html", ".woff2"} and f.name != "sw.js"}


async def local(route):
    url = route.request.url.split("?")[0]
    if url == BASE + "data/app.json":
        return await route.fulfill(json=CHART)
    if url == BASE + "data/spots.json":
        return await route.fulfill(json=HARBORS)
    if url in ASSETS:
        return await route.fulfill(path=ASSETS[url])
    await route.abort()


def catch(key, time, lat=32.858, lon=-117.262):
    return dict(id=key, v=1, t=f"2026-{time}Z", lat=lat, lon=lon, src="gps", species="Bonito",
                count=1, kept="released", size=None, bait="", method="", notes="", photo=None, cond=None)


async def fill(page):
    await page.evaluate("sfcT.catchPlace.fill()")
    return {e["id"]: e for e in await page.evaluate("sfcT.DB.all()")}


def equal(label, actual, expected):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


async def saved_tables(page):
    await page.evaluate("""() => {
        const at = Date.parse('2026-11-10T00:00:00Z');
        const table = [[at, 0.2, 0], [at + 6*3600000, 4.2, 1], [at + 12*3600000, -0.6, 0]];
        for (const station of ['9410230', 'TWC0403'])
            localStorage.setItem('sfc.tg.' + station + '.20261108', JSON.stringify(table));
    }""")
    # The two offshore catches are about 70 and 79 nautical miles south of Ensenada.
    await page.evaluate("rows => sfcT.DB.add(rows)", [
        catch("rising", "11-10T01:30:40"), catch("approach", "11-10T05:29:59"),
        catch("before", "11-10T05:30:00"), catch("after", "11-10T06:30:00"),
        catch("falling", "11-10T07:30:00"), catch("low", "11-10T11:30:00"),
        catch("near", "11-10T02:00:00", 30.68, -116.63),
        catch("far", "11-10T02:00:00", 30.53, -116.63),
    ])
    rows = await fill(page)

    def tide(key):
        return (rows[key]["cond"] or {}).get("tide") or {}

    # About a quarter of the way through each half-cycle, including a low below zero.
    up, down = tide("rising"), tide("falling")
    equal("minutes since low", up.get("sinceMin"), 91)
    equal("incoming height", up.get("ft"), 0.8)
    equal("outgoing height", down.get("ft"), 3.5)
    equal("outgoing swing", down.get("swing"), 4.8)
    noon = datetime(2026, 11, 10, 12, tzinfo=timezone.utc)
    equal("next low", down.get("next"), dict(type="low", t=int(noon.timestamp() * 1000), ft=-0.6))
    equal("local station", up.get("station"), "La Jolla")
    equal("within 75 nm", tide("near").get("station"), "Ensenada, Todos Santos Bay")
    equal("beyond 75 nm", tide("far"), {})

    await page.click("#tiles [data-go=log]")
    await page.click("#hlogFilt")
    for stage, ids in [("slack-high", ["after", "before"]), ("slack-low", ["low"]),
                       ("incoming", ["approach", "near", "rising"]), ("outgoing", ["falling"])]:
        await page.click(f'#hlogPanel [data-fk=tide] [data-fv="{stage}"]')
        shown = await page.locator("#hlogList .hlrow").evaluate_all("rows => rows.map(r => r.dataset.id)")
        equal(stage, sorted(shown), ids)
        await page.click("#hlogClear")


def november_table(url):
    # The home page can ask for today's tides independently.
    return url.startswith(PREDICTIONS + "?") and "begin_date=202611" in url


async def old_predictions(page):
    requests = []

    async def predict(route):
        query = parse_qs(urlsplit(route.request.url).query)
        requests.append(query)
        if len(requests) == 1:
            # The catch moves to another station while its first table is still on the way.
            await page.evaluate("sfcT.DB.mend('moved', e => ({...e, lat: 33.6, lon: -117.88}))")
        start = datetime.strptime(query["begin_date"][0], "%Y%m%d")
        events = [dict(t=(start + timedelta(hours=6 * i)).strftime("%Y-%m-%d %H:%M"),
                       v="4.5" if i % 2 else "0.5", type="H" if i % 2 else "L") for i in range(16)]
        await route.fulfill(json=dict(predictions=events), headers={"Access-Control-Allow-Origin": "*"})

    await page.route(november_table, predict)
    await page.evaluate("rows => sfcT.DB.add(rows)", [
        catch("moved", "11-03T04:00:00"), catch("first", "11-03T05:00:00"),
        catch("second", "11-10T04:00:00"), catch("third", "11-17T04:00:00"),
        catch("fourth", "11-24T04:00:00"),
    ])
    rows = await fill(page)
    # 04:00 UTC is the previous evening in California. Tables start one day earlier still.
    equal("windows this visit", sorted({q["begin_date"][0] for q in requests}),
          ["20261101", "20261108", "20261115"])
    equal("prediction time zone", {q.get("time_zone", [""])[0] for q in requests}, {"gmt"})
    equal("catch position after edit", rows["moved"]["lat"], 33.6)
    equal("filled catches", sorted(k for k, e in rows.items() if (e["cond"] or {}).get("tide")),
          ["first", "second", "third"])


async def retry_delay(page, status):
    requests = []

    async def busy(route):
        requests.append(route.request.url)
        await route.fulfill(status=status, json={}, headers={"Access-Control-Allow-Origin": "*"})

    await page.route(november_table, busy)
    await page.evaluate("row => sfcT.DB.put(row)", catch("old", "11-03T04:00:00"))
    await fill(page)
    equal("first refusal", len(requests), 1)
    await page.clock.set_fixed_time(NOW + timedelta(days=1, milliseconds=-1))
    await fill(page)
    equal(f"still paused after {status}", len(requests), 1)
    await page.clock.set_fixed_time(NOW + timedelta(days=1))
    await fill(page)
    equal(f"retry after a day ({status})", len(requests), 2)


async def check(browser, scenario, *args):
    async with await browser.new_context(service_workers="block", timezone_id="America/Los_Angeles") as ctx:
        await ctx.route("**/*", local)
        await ctx.route_web_socket("**/*", lambda ws: ws.close())
        page = await ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.clock.set_fixed_time(NOW)
        await page.add_init_script("""
            localStorage.setItem('sfc.test', '1');
            localStorage.setItem('sfc.portSet', '1');
            localStorage.setItem('sfc.state', '{"port":0}');
            localStorage.setItem('sfc.tgDay', '"2026-12-11"');
        """)
        await page.goto(BASE + "index.html", wait_until="domcontentloaded")
        await page.wait_for_selector("body[data-ready='1']")
        await scenario(page, *args)
        equal("page errors", errors, [])
        print("PASS", scenario.__name__, *args)


async def main():
    async with async_playwright() as p:
        async with await p.chromium.launch() as browser:
            await check(browser, saved_tables)
            await check(browser, old_predictions)
            for status in (403, 429):
                await check(browser, retry_delay, status)


if __name__ == "__main__":
    asyncio.run(main())
