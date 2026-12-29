"""Run with python tools/test_point_bearing.py and Playwright Chromium installed."""

import base64
import mimetypes
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://127.0.0.1:8796"
DAY = "2026-06-15"
NOW = datetime(2026, 6, 15, 19, tzinfo=timezone.utc)
SOUTH = "Juniper Harbor"
NORTH = "Birch & Cedar Harbor"
PORTS = [
    {"n": SOUTH, "lat": 33.4, "lon": -118.4, "tide": None, "z": []},
    {"n": NORTH, "lat": 33.7, "lon": -118.4, "tide": None, "z": []},
]
SPOT = {"n": "Sample Bank", "lat": 33.5, "lon": -118.4, "note": "Sample bottom note."}
FROM = '#readout dt:text-is("From")'
READOUT = """() => {
    const from = [...document.querySelectorAll('#readout dt')]
        .find(el => el.textContent === 'From' && !el.hidden);
    return {
        row: from ? [from.textContent, from.nextElementSibling.textContent] : null,
        brief: document.querySelector('#rdFar').textContent,
        expanded: document.querySelector('#rdMore').getAttribute('aria-expanded'),
        retained: window.pointPanel.every(el => el.isConnected)
    };
}"""


def grid(value):
    return "t8:" + base64.b64encode(bytes([value]) * 49).decode("ascii")


DATA = {
    "/data/app.json": {
        "built": NOW.isoformat(), "days": [DAY], "sdays": [DAY],
        "headline": {"h1": "Sample chart", "lede": "", "buoyEnd": "Jun 15"},
        "stats": {"fromSharp": DAY}, "grid": {"lat0": 32, "lon0": -120, "res": .5, "nx": 7, "ny": 7},
        "range": [66, 68], "temp": grid(120),
        "depth": "u8:" + base64.b64encode(bytes([100]) * 49).decode("ascii"),
        "contFm": [], "breaks": [], "rings": [], "land": [], "buoys": [],
    },
    "/data/spots.json": {"ports": PORTS, "spots": [SPOT]},
}


def serve(route):
    url = urlsplit(route.request.url)
    if f"{url.scheme}://{url.netloc}" != ORIGIN or route.request.method != "GET":
        return route.abort()
    if url.path in DATA:
        return route.fulfill(json=DATA[url.path])
    path = Path(os.path.abspath(WEB / (url.path.lstrip("/") or "index.html")))   # (not resolve(): the gate's app files are links to the checkout)
    if not path.is_relative_to(WEB) or path.suffix not in {
        ".html", ".js", ".css", ".png", ".svg", ".woff2", ".webmanifest",
    } or not path.is_file():
        return route.fulfill(status=404, body="")
    return route.fulfill(
        path=path, content_type=mimetypes.guess_type(path)[0] or "application/octet-stream"
    )


def switch_harbor(page, name):
    page.locator("#brandHome").click()
    page.locator("#portBtn").click()
    page.locator("#portList").get_by_role("button", name=name, exact=True).click()


def return_to_map(page):
    page.locator('#tiles [data-go="plan"]').click()
    page.locator('body[data-sec="plan"] [data-bar="map"]').click()
    page.locator('body[data-sec="map"] #rdMore').wait_for()


def open_point(page, spot):
    if spot:
        page.evaluate("spot => sfcT.short.tap(spot.lat, spot.lon, spot)", spot)
    else:
        page.evaluate("sfcT.map.fire('click', {latlng: L.latLng(33.53, -118.4)})")
    page.locator("#rdMore").click()
    page.evaluate("""window.pointPanel = ['#rdName', '#rdMore', '#rdCur', '#markIt']
                     .map(selector => document.querySelector(selector))""")


def exercise(browser, spot, check, shot):
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2,
        is_mobile=True, has_touch=True, reduced_motion="reduce",
        timezone_id="America/Los_Angeles", offline=True, service_workers="block",
    )
    try:
        context.route("**/*", serve)
        context.route_web_socket("**/*", lambda socket: socket.close())
        context.add_init_script("""if (location.origin === 'http://127.0.0.1:8796') {
          localStorage.setItem('sfc.test', '1');
          localStorage.setItem('sfc.portSet', '1');
          localStorage.setItem('sfc.tipsSeen', '1');
          localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));
          localStorage.setItem('sfc.state', JSON.stringify({port: 0, mode: 'temps'}));
          sessionStorage.setItem('sfc.view', JSON.stringify([33.52, -118.4, 10]));
        }""")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        console_errors = []
        page.on("console", lambda message: console_errors.append(message.text)
                if message.type == "error" and not message.text.startswith("Failed to load resource") else None)
        page.set_default_timeout(5000)
        page.clock.install(time=NOW)
        start = time.monotonic()
        page.goto(ORIGIN + "/", wait_until="domcontentloaded")
        try:
            page.locator('body[data-ready="1"]').wait_for(state="attached")
        except TimeoutError as error:
            raise AssertionError(f"Synthetic chart did not load: {errors} {console_errors}") from error
        page.locator("#mapTile").click()
        open_point(page, spot)

        kind = "named point" if spot else "plain water"
        south, north = ("6.0", "12.0") if spot else ("7.8", "10.2")
        title = page.locator("#rdName b").text_content()
        check(f"{kind}: title", title, SPOT["n"] if spot else "33° 31.800′ N · 118° 24.000′ W")

        def readout(stage, name, distance, bearing, source="port", brief_distance=None):
            state = page.evaluate(READOUT)
            label = f"{kind}: {stage}"
            check(f"{label}, From row", state["row"],
                  ["From", f"{distance} nm at {bearing}°T from {name}"] if name else None)
            check(f"{label}, brief distance", state["brief"],
                  f"{brief_distance or distance} nm from {source}" if source else "")
            check(f"{label}, More and other readout nodes", [state["expanded"], state["retained"]],
                  ["true", True])
            return state

        readout("initial harbor", SOUTH, south, "000")
        for stage, port, distance, bearing in (
            ("switch", 1, north, "180"),
            ("switch back", 0, south, "000"),
            ("same harbor", 0, south, "000"),
        ):
            name = PORTS[port]["n"]
            switch_harbor(page, name)
            check(f"{kind}: {stage}, selected on Home", page.evaluate("sfcT.S.port"), port)
            readout(f"{stage} on Home", name, distance, bearing)
            return_to_map(page)
            state = readout(f"{stage} on Map", name, distance, bearing)
            if shot and spot and stage == "switch" and state["row"] == [
                "From", f"{distance} nm at {bearing}°T from {name}",
            ]:
                page.locator(FROM).scroll_into_view_if_needed()
                page.screenshot(path=shot, scale="device", animations="disabled")

        check(f"{kind}: switches precede the periodic refresh", time.monotonic() - start < 15, True)
        switch_harbor(page, NORTH)
        return_to_map(page)
        page.clock.fast_forward(16000)
        readout("after periodic refresh", NORTH, north, "180")
        page.locator("#readout .x").click()
        open_point(page, spot)
        readout("reopened point", NORTH, north, "180")

        if not spot:
            # Start a readout without a selected harbor, then choose one through Home.
            page.locator("#readout .x").click()
            page.evaluate("sfcT.S.port = -1")
            open_point(page, spot)
            readout("absent harbor", None, None, None, source=None)
            switch_harbor(page, NORTH)
            return_to_map(page)
            readout("first harbor on retained point", NORTH, north, "180")

            page.evaluate("sfcT.short.fix(33.58, -118.4, 0); sfcT.short.dist()")
            readout("fresh boat position", NORTH, north, "180", source="the boat", brief_distance="3.0")
            page.evaluate("sfcT.short.fix(33.58, -118.4, 120001); sfcT.short.dist()")
            readout("expired boat position", NORTH, north, "180")

        check(f"{kind}: uncaught page errors", errors, [])
    finally:
        context.close()


def main():
    passed = 0
    failed = 0

    def check(label, actual, expected):
        nonlocal passed, failed
        if actual == expected:
            passed += 1
            print(f"PASS {label}")
        else:
            failed += 1
            print(f"FAIL {label}: expected {expected!r}, got {actual!r}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--disable-background-networking"])
        for spot in (SPOT, None):
            exercise(browser, spot, check, os.environ.get("POINT_BEARING_SHOT"))
        browser.close()
    print(f"{passed} passed, {failed} failed")
    return int(failed != 0)


if __name__ == "__main__":
    raise SystemExit(main())
