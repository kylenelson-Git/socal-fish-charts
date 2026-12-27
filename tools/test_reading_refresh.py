"""Offline chart ordering and Pacific calendar checks. Run with Python and Playwright."""

import asyncio
import base64
import datetime as dt
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect

from test_reading_ages import REMAP, WEB, alert_snapshot, open_card, show_map, show_today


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


async def harbor_pair(page, requests, manual_first, fail_early, ports):
    await show_today(page)
    await page.locator("[data-refresh]:visible").click()
    charts = [await asyncio.wait_for(requests.get(), 5) for _ in range(2)]
    harbors = [await asyncio.wait_for(ports.get(), 5) for _ in range(2)]
    if manual_first:
        charts.reverse()
        harbors.reverse()
    if fail_early:
        await harbors[1].abort()
        await deliver(charts[1], *LIVE)
    await harbors[0].fulfill(json={"ports": [PORT], "spots": []})
    await deliver(charts[0], *SAVED)
    await page.wait_for_selector('body[data-ready="1"]')
    await expect(page.locator("#stamp")).to_contain_text("Gale warning", ignore_case=True)
    if not fail_early:
        assert await page.evaluate("sfcT.temp(33, -118)") == 65
        await deliver(charts[1], *LIVE)
        await harbors[1].abort()
    await page.locator("[data-refresh].spin").wait_for(state="detached")
    await open_card(page, "chart")
    await page.locator("#buoyTable").scroll_into_view_if_needed()
    await expect(page.locator("#stamp")).to_contain_text("Gale warning", ignore_case=True)
    await expect(page.locator("#buoyTable")).to_contain_text("71.0°", timeout=1500)
    assert await page.evaluate("sfcT.temp(33, -118)") == 71
    assert await page.evaluate("sfcT.plan.look().day") == "2026-07-17"


async def shared_harbor(page, requests, manual_live, order, ports):
    await show_today(page)
    await page.locator("[data-refresh]:visible").click()
    charts = [await asyncio.wait_for(requests.get(), 5) for _ in range(2)]
    harbors = [await asyncio.wait_for(ports.get(), 5) for _ in range(2)]
    if manual_live:
        charts.reverse()
        harbors.reverse()
    port_data = {"ports": [PORT], "spots": []}
    if order == "pending":
        # The earlier chart must become usable before its own harbor settles.
        async with page.expect_event("requestfinished", lambda r: r == charts[0].request):
            await deliver(charts[0], *LIVE)
        await page.evaluate("new Promise(requestAnimationFrame)")
        await harbors[1].fulfill(json=port_data)
        await deliver(charts[1], *SAVED)
    else:
        if order == "port-first":
            await harbors[1].fulfill(json=port_data)
        if order != "failure-last":
            async with page.expect_console_message(lambda m: "Chart HTTP 503" in m.text):
                await charts[1].fulfill(status=503)
        await deliver(charts[0], *LIVE)
        await harbors[0].abort()
        if order != "port-first":
            await harbors[1].fulfill(json=port_data)
        if order == "failure-last":
            await page.wait_for_selector('body[data-ready="1"]', timeout=2000)
            await charts[1].fulfill(status=503)
    try:
        await expect(page.locator("#buoyTable")).to_contain_text("71.0°", timeout=1500)
        await page.locator("[data-refresh].spin").wait_for(state="detached", timeout=2000)
    finally:
        if order == "pending":
            await harbors[0].fulfill(json={"ports": [dict(PORT, n="Other", z=[])], "spots": []})
    await expect(page.locator("#stamp")).to_contain_text("Gale warning", ignore_case=True)
    await expect(page.locator("#port option:checked")).to_have_text(PORT["n"])
    assert await page.evaluate("sfcT.temp(33,-118) === 71 && sfcT.D.built") == NEW["built"]
    assert not await page.evaluate("sfcT.plan.look().unchecked")
    await open_card(page, "chart")
    await page.locator("#buoyTable").scroll_into_view_if_needed()


async def harbor_retry(page, requests, ports):
    await deliver(await asyncio.wait_for(requests.get(), 5), *SAVED)
    await (await asyncio.wait_for(ports.get(), 5)).abort()
    await expect(page.locator("#toast")).to_contain_text("Couldn’t load")
    assert await page.evaluate("sfcT.D === null")
    await page.locator("[data-refresh]").evaluate("b => b.click()")
    await deliver(await asyncio.wait_for(requests.get(), 5), *LIVE)
    await (await asyncio.wait_for(ports.get(), 5)).fulfill(json={"ports": [PORT], "spots": []})
    await page.wait_for_selector('body[data-ready="1"]')
    await expect(page.locator("#stamp")).to_contain_text("Gale warning", ignore_case=True)
    assert await page.evaluate("sfcT.temp(33,-118)") == 71


async def late_retry(page, requests, ports):
    # A chart is already waiting when the second load joins.
    first = await asyncio.wait_for(requests.get(), 5)
    outstanding = await asyncio.wait_for(ports.get(), 5)
    await deliver(first, *LIVE)
    await show_today(page)
    await page.locator("[data-refresh]:visible").click()
    second = await asyncio.wait_for(requests.get(), 5)
    await (await asyncio.wait_for(ports.get(), 5)).fulfill(json={"ports": [PORT], "spots": []})
    await deliver(second, *SAVED)
    try:
        await expect(page.locator("#buoyTable")).to_contain_text("71.0°", timeout=1500)
    finally:
        await outstanding.abort()
    await expect(page.locator("#stamp")).to_contain_text("Gale warning", ignore_case=True)


async def history_check(page, requests, explicit_iso, changed):
    data = dict(OLD, iso=[]) if explicit_iso else OLD
    history = {"days": [{"day": "2026-07-13", "t": EARLIER["temp"]}]}
    await page.route(ORIGIN + "/data/history.json", lambda route: route.fulfill(json=history))
    await deliver(await asyncio.wait_for(requests.get(), 5), data, True)
    await page.wait_for_selector('body[data-ready="1"]')
    await show_map(page)
    readings = []
    for index, expected in [(0, 64), (None, 65)]:
        if index is None:
            await page.clock.set_fixed_time(dt.datetime.fromisoformat("2026-07-17T22:16+00:00"))
        await page.evaluate("i => sfcT.layers.day(i)", index)
        assert await page.evaluate("sfcT.temp(33,-118)") == expected
        assert await page.evaluate("sfcT.plan.look().unchecked")
        await page.locator("[data-refresh]").evaluate("b => b.click()")
        reply = dict(data, temp=NEW["temp"]) if changed else data
        await deliver(await asyncio.wait_for(requests.get(), 5), reply, False)
        await page.locator("[data-refresh].spin").wait_for(state="detached")
        assert await page.evaluate("sfcT.temp(33,-118)") == expected
        message = await page.locator("#toast").inner_text()
        readings.append((await page.evaluate("sfcT.plan.look().unchecked"), "differ" in message))
    assert readings == [(changed, changed)] * 2, readings


async def manual_error(page, requests, before_startup):
    startup = await asyncio.wait_for(requests.get(), 5)
    await show_today(page)
    await page.locator("[data-refresh]:visible").click()
    manual = await asyncio.wait_for(requests.get(), 5)
    ready = page.locator('body[data-ready="1"]')
    if not before_startup:
        await deliver(startup, EARLIER, False)
        await expect(ready).to_be_attached()
    await manual.fulfill(status=503)
    await page.locator("[data-refresh].spin").wait_for(state="detached")
    notice = page.locator("#toast")
    first = await notice.inner_text()
    if before_startup:
        assert await page.evaluate("sfcT.D === null")
        await deliver(startup, EARLIER, False)
        await expect(ready).to_be_attached()
    value, look = await page.evaluate("() => [sfcT.temp(33,-118), sfcT.plan.look()]")
    assert value == 64 and look["days"] == 4 and not look["unchecked"], look
    await expect(notice).to_be_visible()
    assert first == await notice.inner_text() == "Couldn’t complete this refresh. Try again in a minute.", first


async def delayed_notice(page, requests):
    startup = await asyncio.wait_for(requests.get(), 5)
    held = asyncio.Queue()
    await page.route("**/observations/latest", lambda route: held.put_nowait(route), times=1)
    await page.locator("[data-refresh]").evaluate("b => b.click()")
    retry = await asyncio.wait_for(requests.get(), 5)
    wind = await asyncio.wait_for(held.get(), 5)
    await deliver(retry, OLD, False)
    await page.wait_for_selector('body[data-ready="1"]')
    assert await page.evaluate("sfcT.temp(33, -118)") == 65
    await deliver(startup, NEW, True)
    await expect(page.locator("#buoyTable")).to_contain_text("71.0°")
    assert await page.evaluate("sfcT.temp(33, -118)") == 71
    assert await page.evaluate("sfcT.plan.look().unchecked")
    await wind.abort()
    await page.locator("[data-refresh].spin").wait_for(state="detached")
    message = await page.locator("#toast").inner_text()
    assert "Updated" not in message and "New temps" not in message and "saved" in message, message


async def observation(page, requests, same_build):
    await deliver(await asyncio.wait_for(requests.get(), 5), *SAVED)
    await page.wait_for_selector('body[data-ready="1"]')
    await show_today(page)
    await page.locator("[data-refresh]:visible").click()
    data = dict(OLD, temp=NEW["temp"]) if same_build else dict(EARLIER, built=NEW["built"])
    await deliver(await asyncio.wait_for(requests.get(), 5), data, False)
    await page.locator("[data-refresh].spin").wait_for(state="detached")
    message = await page.locator("#toast").inner_text()
    value, look = await page.evaluate("() => [sfcT.temp(33,-118), sfcT.plan.look()]")
    if same_build:
        assert value == 71 or look["unchecked"], (value, look)
    else:
        assert value == 64 and look["days"] == 4 and look["late"], look
        assert "New temps" not in message and "Updated" not in message, message
        assert "Jul 13" in message and "4 days old" in message, message


async def equal_heads(page, requests, manual_first):
    startup = await asyncio.wait_for(requests.get(), 5)
    await show_today(page)
    await page.locator("[data-refresh]:visible").click()
    manual = await asyncio.wait_for(requests.get(), 5)
    first, second = (manual, startup) if manual_first else (startup, manual)
    await deliver(first, *SAVED)
    await page.wait_for_selector('body[data-ready="1"]')
    heads = page.locator("#headsBox")
    await expect(heads).to_contain_text("couldn’t check for a newer chart")
    await deliver(second, OLD, False)
    await expect(heads).not_to_contain_text("couldn’t check for a newer chart", timeout=1000)
    assert not await page.evaluate("sfcT.plan.look().unchecked")
    text = await heads.text_content()
    assert "couldn’t check" not in text and "3 days old" in text, text


async def check_window(page, requests):
    await deliver(await asyncio.wait_for(requests.get(), 5), *SAVED)
    await page.wait_for_selector('body[data-ready="1"]')
    await show_today(page)
    for minutes, response, unchecked in [
        (0, (OLD, False), False), (120, SAVED, False), (179, (EARLIER, False), False),
        (180, SAVED, True), (181, (OLD, False), False),
    ]:
        now = dt.datetime.fromisoformat(NOW.replace("Z", "+00:00"))
        await page.clock.set_fixed_time(now + dt.timedelta(minutes=minutes))
        await page.locator("[data-refresh]:visible").click()
        await deliver(await asyncio.wait_for(requests.get(), 5), *response)
        await page.locator("[data-refresh].spin").wait_for(state="detached")
        assert await page.evaluate("sfcT.plan.look().unchecked") == unchecked, minutes


async def color_detail(page, requests, year, day, label, age, previous=False):
    data = chart(f"{year}-{day}T19:00Z", f"{year}-{day}", label)
    if previous:
        data["chl"]["days"].insert(0, "Dec 31")
    await calendar(page, requests, data, year, age)
    latest = page.locator("#btnFc")
    visible = await latest.inner_text()
    spoken = await latest.get_attribute("aria-label")
    picker = await page.locator("#tempsDay").text_content()
    await page.evaluate("sfcT.num.tap(33, -118)")
    await page.locator("#rdMore").click()
    detail = await page.locator("#rdColor").inner_text()
    assert f"{age + int(previous)} days old" in detail, (detail, visible, spoken, picker)
    assert ("Dec 31" if previous else label) in detail, detail
    for text in (visible, spoken, picker):
        assert f"{age} days old" in text, text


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
    ("startup-port", NOW, harbor_pair, False, False),
    ("manual-port", NOW, harbor_pair, True, False),
    ("startup-port-early", NOW, harbor_pair, False, True),
    ("manual-port-early", NOW, harbor_pair, True, True),
    ("manual-error-before-startup", NOW, manual_error, True),
    ("manual-error-after-startup", NOW, manual_error, False),
    ("delayed-notice", "2026-07-20T19:15Z", delayed_notice),
    ("earlier-observation", NOW, observation, False),
    ("equal-time-grid", NOW, observation, True),
    ("check-window", NOW, check_window),
    ("startup-heads", NOW, equal_heads, False),
    ("manual-heads", NOW, equal_heads, True),
    ("color-detail", NOW, color_detail, 2025, "07-17", "Jul 17", 365),
    ("color-detail-january", "2027-01-01T09:00Z", color_detail, 2026, "01-01", "Jan 1", 365, True),
    ("color-detail-leap", "2025-03-01T08:10Z", color_detail, 2024, "02-29", "Feb 29", 366),
    ("pending-startup", NOW, shared_harbor, False, "pending"),
    ("pending-manual", NOW, shared_harbor, True, "pending"),
    ("split-startup", NOW, shared_harbor, False, "port-first"),
    ("split-manual", NOW, shared_harbor, True, "port-first"),
    ("late-port-startup", NOW, shared_harbor, False, "late-port"),
    ("late-port-manual", NOW, shared_harbor, True, "late-port"),
    ("split-control-startup", NOW, shared_harbor, False, "failure-last"),
    ("split-control-manual", NOW, shared_harbor, True, "failure-last"),
    ("port-retry", NOW, harbor_retry),
    ("late-retry", NOW, late_retry),
    ("history-no-iso", NOW, history_check, False, False),
    ("history-empty-iso", NOW, history_check, True, False),
    ("history-changed", NOW, history_check, False, True),
]


async def run(browser, now, test, *args):
    requests = asyncio.Queue()
    errors = []
    ports = asyncio.Queue() if test in (harbor_pair, shared_harbor, harbor_retry, late_retry) else None

    async def intercept(route):
        url = route.request.url
        if not url.startswith(ORIGIN + "/"):
            return await route.abort()
        path = urlsplit(url).path
        if path == "/data/app.json":
            return requests.put_nowait(route)
        if ports is not None:
            if path == "/fixture/api.weather.gov/alerts/active":
                return await route.fulfill(json=alert_snapshot(dt.datetime.fromisoformat(
                    now.replace("Z", "+00:00")), True))
            if path == "/data/spots.json":
                return ports.put_nowait(route)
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
        if ports is not None:
            await ctx.add_init_script(f"({REMAP})('{ORIGIN}')")
            args = (*args, ports)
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
