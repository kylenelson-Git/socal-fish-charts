"""Offline chart ordering and Pacific calendar checks. Run with Python and Playwright."""

import asyncio
import base64
import datetime as dt
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from test_reading_ages import WEB, open_card, show_map, show_today


ORIGIN = "http://127.0.0.1:8765"
NOW = "2026-07-17T19:15Z"
PORT = {"n": "Test Harbor", "lat": 33, "lon": -118}
TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css"}


def chart(built, day, color, value=71):
    def field(kind, byte):
        return kind + ":" + base64.b64encode(bytes([byte]) * 16).decode()

    return dict(
        built=built, grid=dict(nx=4, ny=4, lat0=32, lon0=-119, res=1),
        range=[60, 75], temp=field("t8", (value - 55) * 10), depth=field("q8", 50),
        chl=dict(days=[color], range=[-2, 1], now=field("c8", 90), age=field("i8", 0)),
        days=[day], sdays=[day], stats=dict(fromSharp=day),
        headline=dict(h1="Test chart", lede="", buoyEnd=color),
        buoys=[dict(id="A", name="Test buoy", lat=33, lon=-118, used=True,
                    t=built, f=value, f24=68)], contFm=[], brk=[], land=[], rings=[],
    )


OLD = chart("2026-07-14T19:15Z", "2026-07-14", "Jul 14", 65)
NEW = chart("2026-07-17T18:45Z", "2026-07-17", "Jul 17")
EARLIER = chart("2026-07-13T19:15Z", "2026-07-13", "Jul 13", 64)
SAVED = (OLD, True)
LIVE = (NEW, False)


async def deliver(route, data, saved):
    await route.fulfill(json=data, headers={"X-SFC-Saved": "1"} if saved else {})


async def ordering(page, requests, initial, refresh, first, expected, unchecked, updated):
    startup = await asyncio.wait_for(requests.get(), 5)
    if first == "serial":
        await deliver(startup, *initial)
        await page.wait_for_selector('body[data-ready="1"]')
    await show_today(page)
    button = page.locator("[data-refresh]:visible")
    await button.click()
    retry = await asyncio.wait_for(requests.get(), 5)
    if first == "startup":
        await deliver(startup, *initial)
        await page.wait_for_selector('body[data-ready="1"]')
    await deliver(retry, *refresh)
    await page.locator("[data-refresh].spin").wait_for(state="detached")
    if first == "refresh":
        async with page.expect_event("requestfinished", lambda r: r == startup.request):
            await deliver(startup, *initial)
    message = await page.locator("#toast").inner_text()
    await open_card(page, "chart")
    table = page.locator("#buoyTable")
    await table.scroll_into_view_if_needed()
    built, value, look = await page.evaluate(
        "() => [sfcT.D.built, sfcT.temp(33, -118), sfcT.plan.look()]")
    assert (built, value) == (expected["built"], expected["buoys"][0]["f"]), (built, value, message)
    assert look["unchecked"] == unchecked, look
    assert ("Updated" in message) == updated, message
    if not refresh[1]:
        assert "Couldn’t reach" not in message, message
    if updated:
        assert "New temps" in message and "Couldn’t check warnings" in message, message
    if unchecked:
        assert look["late"] and "couldn’t check" in look["why"], look
    if expected is OLD:
        assert look["days"] == 3 and look["late"], look
        await expect(table).to_contain_text("72 h old")
    if expected is NEW:
        assert look["days"] == 0 and not look["late"], look
        await expect(table).to_contain_text("71.0°")
        await expect(table).to_contain_text("30 min old")


async def calendar(page, requests, data, year, days, after_midnight=None):
    await deliver(await asyncio.wait_for(requests.get(), 5), data, True)
    await page.wait_for_selector('body[data-ready="1"]')
    await show_map(page)
    if await page.locator("#btnTemps").get_attribute("aria-pressed") != "true":
        await page.locator("#btnTemps").click()
    if not await page.locator("#optPanel").is_visible():
        await page.locator("#btnLayers").click()
    await page.locator('#ovPick [data-ov="chl"]').click()
    await page.locator("#optClose").click()
    key = page.locator("#legend.mini .keystrip")
    await expect(key).to_be_visible()
    age = "today" if not days else f"{days} day{'s' if days != 1 else ''} old"
    text = await key.inner_text()
    assert age in text.splitlines(), (age, text)
    await expect(page.locator("#cyear")).to_have_text(str(year))
    assert await page.evaluate("sfcT.plan.look().days") == days
    if after_midnight:
        await page.clock.set_fixed_time(dt.datetime.fromisoformat(after_midnight))
        await page.evaluate("sfcT.layers.tick()")
        await expect(key).to_contain_text("1 day old")
        assert await page.evaluate("sfcT.plan.look().days") == 1


CASES = [
    # Ordering inputs: startup and refresh (chart, saved), first to finish, winner, unchecked, updated.
    ("advance", NOW, ordering, SAVED, LIVE, "serial", NEW, False, True),
    ("saved-later", NOW, ordering, LIVE, SAVED, "serial", NEW, False, False),
    ("startup-first", NOW, ordering, SAVED, LIVE, "startup", NEW, False, True),
    ("refresh-first", NOW, ordering, SAVED, LIVE, "refresh", NEW, False, True),
    ("older-live", NOW, ordering, LIVE, (OLD, False), "serial", NEW, False, False),
    ("older-unchecked", NOW, ordering, SAVED, (EARLIER, False), "serial", OLD, True, False),
    ("newer-saved", NOW, ordering, (EARLIER, False), SAVED, "serial", OLD, True, False),
    ("same-live", NOW, ordering, SAVED, (OLD, False), "startup", OLD, False, False),
    ("late-startup", NOW, ordering, LIVE, SAVED, "refresh", NEW, False, False),
    ("anniversary", NOW, calendar, chart("2025-07-17T19:00Z", "2025-07-17", "Jul 17"), 2025, 365),
    ("saved-december", "2027-01-01T09:00Z", calendar,
     chart("2026-01-01T08:10Z", "2025-12-31", "Dec 31"), 2025, 366),
    ("new-year", "2026-01-01T09:00Z", calendar,
     chart("2026-01-01T08:10Z", "2025-12-31", "Dec 31"), 2025, 1),
    ("pacific", "2026-01-01T07:55Z", calendar,
     chart("2026-01-01T07:00Z", "2025-12-31", "Dec 31"), 2025, 0, "2026-01-01T08:01+00:00"),
]


async def run(browser, now, test, *args):
    requests = asyncio.Queue()
    errors = []

    async def intercept(route):
        url = route.request.url
        if not url.startswith(ORIGIN + "/"):
            return await route.abort()
        path = urlsplit(url).path
        if path == "/data/app.json":
            return requests.put_nowait(route)
        if path == "/data/spots.json":
            return await route.fulfill(json={"ports": [PORT], "spots": []})
        file = WEB / path[1:]
        if file.suffix in TYPES and file.is_file():
            return await route.fulfill(path=file, content_type=TYPES[file.suffix])
        await route.abort()

    ctx = await browser.new_context(viewport={"width": 390, "height": 844},
                                    device_scale_factor=2, is_mobile=True, has_touch=True,
                                    timezone_id="Asia/Tokyo", service_workers="block")
    try:
        await ctx.route("**/*", intercept)
        await ctx.route_web_socket("**/*", lambda socket: socket.close())
        await ctx.add_init_script("""
            localStorage.setItem('sfc.state', JSON.stringify({port: 0, screen: 'day'}));
            for (const k of ['portSet', 'tipsSeen', 'test']) localStorage.setItem('sfc.' + k, '1');
            localStorage.setItem('sfc.lastBackup', String(Date.now()));
        """)
        page = await ctx.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.clock.set_fixed_time(dt.datetime.fromisoformat(now.replace("Z", "+00:00")))
        await page.goto(ORIGIN + "/index.html", wait_until="domcontentloaded")
        await test(page, requests, *args)
        assert not errors, errors
    finally:
        await ctx.close()


async def main():
    failed = 0
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            args=["--disable-background-networking", "--disable-component-update",
                  "--host-resolver-rules=MAP * ~NOTFOUND"],
            proxy={"server": "http://127.0.0.1:1"})
        for name, *case in CASES:
            try:
                await run(browser, *case)
            except Exception as error:
                failed += 1
                print(f"FAIL {name}: {error}", flush=True)
            else:
                print(f"PASS {name}", flush=True)
        await browser.close()
    print(f"{len(CASES) - failed}/{len(CASES)} scenarios passed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
