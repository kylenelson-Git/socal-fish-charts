"""Offline browser regression. Run with Python and Playwright Chromium installed."""

import argparse
import mimetypes
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from display_assets import local_asset

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://127.0.0.1:17820"
START = datetime.fromisoformat("2026-12-27T04:50:00-08:00")
HARBOR = "Thimblewake"
SHELL_ASSETS = {
    "index.html", "boot.js", "app.js", "app.css", "woodcut.css",
    "depth.js", "relief.js", "native.js", "pages.js",
    "fish.js", "fish.css", "friends.js", "friends.css",
    "home.js", "home.css", "logpage.js", "logpage.css",
    "vendor/leaflet.js", "vendor/leaflet.css",
    "fonts/barlow-latin-500-normal.woff2", "fonts/barlow-latin-600-normal.woff2",
    "fonts/oswald-latin-600-normal.woff2", "fonts/oswald-latin-700-normal.woff2",
    "icons/apple-touch-icon.png",
    *(f"icons/ui/{name}-96.webp" for name in (
        "bait", "bottom", "catch", "chart", "fishing", "groups", "layers", "locate",
        "mark", "satellite", "settings", "spot", "temps", "tripplan", "wind",
    )),
}
FIXTURES = {
    "data/app.json": {
        "built": START.isoformat(),
        "asof": START.isoformat(),
        "grid": {"lat0": 33, "lon0": -119, "res": 0.1, "nx": 2, "ny": 2},
        "temp": "t8:ZGRkZA==",
        "depth": "u8:FBQUFA==",
        "land": [[-118.93, 33], [-118.9, 33], [-118.9, 33.1], [-118.93, 33.1]],
        "rings": [],
        "range": [64, 66],
        "contFm": [],
        "brk": [],
        "buoys": [],
        "headline": {"h1": "Synthetic chart", "lede": "", "buoyEnd": "Dec 27"},
        "stats": {"src": "blend", "blendDay": "Dec 27"},
        "days": ["Dec 27"],
        "sdays": [],
    },
    "data/spots.json": {
        "ports": [{"n": HARBOR, "lat": 33.05, "lon": -118.95, "tide": None, "z": []}],
        "spots": [],
    },
    "data/grounds.json": {
        "known": [{
            "n": "Lantern Sand",
            "lat": 33.05,
            "lon": -118.98,
            "conf": "confirmed",
            "for": {HARBOR: ["Halibut"]},
        }],
    },
    "data/blocks.json": [],
    "data/mpa.json": {"areas": []},
    "data/zones.json": {"zones": []},
}


def respond(route):
    url = urlsplit(route.request.url)
    if f"{url.scheme}://{url.netloc}" != ORIGIN or route.request.method != "GET":
        route.abort("blockedbyclient")
        return
    path = url.path.lstrip("/") or "index.html"
    if path in FIXTURES:
        route.fulfill(json=FIXTURES[path])
        return
    if path in SHELL_ASSETS:
        asset = WEB / path
        if local_asset(WEB, path):
            route.fulfill(path=asset, content_type=mimetypes.guess_type(path)[0])
            return
    route.fulfill(status=404, body="Missing fixture")


def check_trip(context, typed, screenshot):
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.install(time=START - timedelta(seconds=5))
    page.clock.pause_at(START)
    page.goto(ORIGIN, wait_until="domcontentloaded")
    expect(page.locator("body")).to_have_attribute("data-ready", "1")
    assert page.evaluate("navigator.onLine") is False

    page.locator("#portList").get_by_role("button", name=HARBOR).click()
    tile = page.locator('#tiles [data-go="plan"]')
    tile.click()
    page.locator('[data-pt="trip"]').click()
    page.locator("#planFish").select_option("Halibut")
    form = page.locator("#planForm")
    back = page.locator("#backTime")
    if typed:
        page.locator("#planBoat summary").click()
        back.fill("09:00")
        back.press("Tab")
    page.locator("#planDays").get_by_role("button", name="Today", exact=True).click()
    row = page.locator(".tripTimes")
    labels = row.locator("span")
    times = row.locator("b")
    expect(times.first).to_have_text("4:50 AM")
    page.locator("#planGo").click()
    expect(form).to_be_hidden()
    expect(times.first).to_have_text("4:50 AM")
    expect(times.last).to_have_text("9:00 AM" if typed else "5:02 PM")
    expect(labels.nth(1)).to_have_text("First light")
    expect(labels.nth(2)).to_have_text("Sunset")
    expect(labels.last).to_have_text("Return" if typed else "Est. return")
    initial = times.all_text_contents()
    observed = [labels.first.inner_text()]

    page.go_back(wait_until="commit")
    expect(page.locator("#home")).to_be_visible()
    page.clock.fast_forward(15 * 60 * 1000)
    now = datetime.fromtimestamp(page.evaluate("Date.now()") / 1000, timezone.utc)
    assert now == START + timedelta(minutes=15), now
    tile.click()
    expect(row).to_be_visible()
    expect(times).to_have_text(initial)
    observed.append(labels.first.inner_text())
    if screenshot and not typed:
        row.evaluate("(el) => el.scrollIntoView({block: 'center', behavior: 'instant'})")
        expect(row).to_be_in_viewport(ratio=1)
        page.screenshot(path=screenshot, scale="device")

    page.locator("#planChange").click()
    expect(form).to_be_visible()
    expect(back).to_have_value("09:00" if typed else "")
    page.locator("#planGo").click()
    expect(form).to_be_hidden()
    rebuilt = ["5:05 AM", *initial[1:]]
    expect(times).to_have_text(rebuilt)
    observed.append(labels.first.inner_text())

    page.clock.run_for(550)
    page.locator("#planChange").click()
    page.locator('#planDays button[data-day="2026-12-28"]').click()
    expect(labels.first).to_have_text("Calc. start")
    if not page.locator("#planBay").is_visible():
        page.locator("#planBoat summary").click()
    page.locator("#planBay").check()
    expect(labels.first).to_have_text("Check from")
    assert not errors, errors
    assert not context.service_workers

    mode = "Typed return" if typed else "Estimated return"
    print(f"{mode}: built 4:50 AM, held 4:50 AM at 5:05 AM, rebuilt 5:05 AM; "
          f"return {initial[-1]}; later-day labels Calc. start / Check from; "
          f"Today labels {observed}", flush=True)
    return observed


def check_held_wind(context):
    # A three-hour forecast rolls to a new "now" frame at 4:30 AM.
    start = START.replace(hour=4, minute=25)
    first = start.replace(hour=3, minute=0)
    times = [(first + timedelta(hours=i * 3)).isoformat() for i in range(30)]
    wind = {
        "built": first.isoformat(), "t": times,
        "lat0": 32, "lon0": -120, "res": .25, "nx": 9, "ny": 9,
        **{k: [v * 81] * len(times) for k, v in zip("sgwd", "-3'#")},
    }
    context.route(ORIGIN + "/data/wind.json*", lambda route: route.fulfill(json=wind))
    page = context.new_page()
    page.clock.install(time=start - timedelta(seconds=5))
    page.clock.pause_at(start)
    page.goto(ORIGIN, wait_until="domcontentloaded")
    expect(page.locator("body")).to_have_attribute("data-ready", "1")
    page.locator("#portList").get_by_role("button", name=HARBOR).click()
    page.clock.run_for(800)
    tile = page.locator('#tiles [data-go="plan"]')
    tile.click()
    page.locator('[data-pt="trip"]').click()
    page.locator("#planFish").select_option("Halibut")
    page.locator("#planDays").get_by_role("button", name="Today", exact=True).click()
    page.locator("#planGo").click()
    expect(page.locator("#planForm")).to_be_hidden()
    page.clock.run_for(600)
    page.go_back(wait_until="commit")
    expect(page.locator("#home")).to_be_visible()
    page.clock.fast_forward(15 * 60 * 1000)
    tile.click()
    expect(page.locator(".tripTimes b").first).to_have_text("4:25 AM")
    page.clock.run_for(600)
    expect(page.locator("#planWxBtn")).to_contain_text("right now")
    page.locator("#planWxBtn").click()
    page.clock.run_for(1000)
    if page.locator("#wxSlider").is_hidden():
        page.locator("#btnFc").click()
    expect(page.locator("#wxSlider")).to_have_value("1")
    expect(page.locator("#wxLabel")).to_contain_text("6 AM")
    expect(page.locator("#wxNow")).to_be_hidden()
    # Straddle expiry without changing the nearest frame.
    key = page.locator("#legend")
    last = first + timedelta(hours=3 * (len(times) - 1))
    for minutes in (-30, 30):
        page.clock.set_system_time(last + timedelta(minutes=minutes))
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(page.locator("#wxSlider")).to_have_value(str(len(times) - 1))
        expect(key).to_contain_text("NWS forecast")
        if minutes < 0:
            expect(key).to_contain_text("next 5 days")
        else:
            expect(page.locator("#wxLabel")).to_contain_text("old forecast")
            expect(key).not_to_contain_text("next 5 days")


def check_ended_wind(context, mode):
    if mode == "wind":
        context.add_init_script("localStorage.setItem('sfc.test', '1')")   # (the app's test handle)
    # the plan was left open with no signal until the wind forecast saved on the phone had run out: the button says so (it did nothing)
    start = START.replace(hour=4, minute=25)
    first = start.replace(hour=3, minute=0)
    times = [(first + timedelta(hours=i * 3)).isoformat() for i in range(-3, 1)]   # 6 PM to 3 AM
    wind = {
        "built": first.isoformat(), "t": times,
        "lat0": 32, "lon0": -120, "res": .25, "nx": 9, "ny": 9,
        **{k: [v * 81] * len(times) for k, v in zip("sgwd", "-3'#")},
    }
    context.route(ORIGIN + "/data/wind.json*", lambda route: route.fulfill(json=wind))
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.install(time=start - timedelta(seconds=5))
    page.clock.pause_at(start)
    page.goto(ORIGIN, wait_until="domcontentloaded")
    expect(page.locator("body")).to_have_attribute("data-ready", "1")
    page.locator("#portList").get_by_role("button", name=HARBOR).click()
    page.clock.run_for(800)
    if mode == "wind":   # the Wind view already on, its slider left on 9 PM
        page.evaluate("sfcT.layers.windAt(Date.now() - 1.5 * 36e5)")
        page.clock.run_for(800)
    page.locator('#tiles [data-go="plan"]').click()
    page.locator('[data-pt="trip"]').click()
    page.locator("#planFish").select_option("Halibut")
    page.locator("#planDays").get_by_role("button", name="Today", exact=True).click()
    page.locator("#planGo").click()
    expect(page.locator("#planForm")).to_be_hidden()
    page.clock.run_for(600)
    expect(page.locator("#planWxBtn")).to_contain_text("right now")
    page.clock.fast_forward(2 * 3600 * 1000)   # 6:25 AM, over three hours past the last hour
    page.locator("#planWxBtn").click()
    page.clock.run_for(800)
    expect(page.locator("#toast")).to_be_visible()
    expect(page.locator("#toast")).to_contain_text("The wind forecast saved on this phone ended Sun 3 AM")
    # The failed reserve check can arrive after the wind warning.
    expect(page.locator("#toast")).to_contain_text("protected areas (MPAs) haven’t loaded")
    expect(page.locator("#toast")).to_contain_text("ended Sun 3 AM")
    if page.locator("#wxSlider").is_hidden():
        page.locator("#btnFc").click()
    expect(page.locator("#wxSlider")).to_have_value("3")   # its last hour, called old: never the hour left on the slider
    expect(page.locator("#wxLabel")).to_contain_text("old forecast")
    key = page.locator("#legend")
    expect(key).to_contain_text("NWS forecast")
    expect(key).not_to_contain_text("next 5 days")
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_known_args()[0]   # (the gate passes its server's address, not used here)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=[
            "--disable-background-networking", "--disable-quic",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
        ])
        results = []
        for typed in (False, True, None, "map", "wind"):
            with browser.new_context(
                offline=True, service_workers="block",
                timezone_id="America/Los_Angeles", locale="en-US",
                viewport={"width": 390, "height": 844}, device_scale_factor=2,
                is_mobile=True, has_touch=True,
            ) as context:
                context.set_default_timeout(5000)
                context.route("**/*", respond)
                context.route_web_socket("**/*", lambda socket: socket.close())
                if typed is None:
                    check_held_wind(context)
                elif typed in ("map", "wind"):
                    check_ended_wind(context, typed)
                else:
                    results.append(check_trip(context, typed, args.screenshot))
    expected = ["Plan start"] * 3
    assert results == [expected, expected], f"Expected Today labels {expected} in both trips, got {results}"
    print("PASS: Today shows Plan start for built, held and rebuilt trips; a wind forecast that ran out is said.")


if __name__ == "__main__":
    main()
