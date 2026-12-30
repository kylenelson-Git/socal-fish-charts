"""Run with python tools/test_forecast_days.py and local Playwright Chromium."""

import base64
from contextlib import contextmanager
from datetime import datetime, timedelta
from mimetypes import guess_type
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://forecast.test.invalid"
ASSETS = set("""
index.html app.css app.js boot.js depth.js depthwork.js drift.js fish.css fish.js
friends.css friends.js home.css home.js logpage.css logpage.js native.js
pages.js relief.js woodcut.css vendor/leaflet.js vendor/leaflet.css
fonts/oswald-latin-600-normal.woff2 fonts/oswald-latin-700-normal.woff2
fonts/barlow-latin-500-normal.woff2 fonts/barlow-latin-600-normal.woff2
""".split())
LANDSCAPE = {"width": 844, "height": 390}
PORTRAIT = {"width": 390, "height": 844}
SHORT = {"width": 740, "height": 350}
BASE = datetime.fromisoformat("2026-01-04T13:00:00-08:00")
PORT = "Test Harbor"


def fixtures():
    grid = {"lat0": 32.5, "lon0": -121.0, "res": 0.25, "nx": 9, "ny": 9}
    cells = grid["nx"] * grid["ny"]
    built = (BASE - timedelta(hours=2)).isoformat()
    times = [(BASE + timedelta(hours=3 * i)).isoformat() for i in range(-1, 33)]

    def packed(value):
        return base64.b64encode(bytes([value]) * cells).decode()

    return {
        "/data/app.json": {
            "built": built, "grid": grid, "range": [50, 75],
            "temp": "t8:" + packed(90), "depth": "q8:" + packed(62),
            "contFm": [], "iso": [], "brk": [], "land": [], "buoys": [],
            "rings": [], "sdays": [], "days": [BASE.date().isoformat()],
            "headline": {"h1": "Test chart", "lede": "", "buoyEnd": ""},
            "stats": {"src": "blend", "blendDay": BASE.date().isoformat()},
        },
        "/data/spots.json": {
            "ports": [{"n": PORT, "lat": 33.25, "lon": -120.25, "out": 270, "z": []}],
            "spots": [],
        },
        "/data/wind.json": {
            "built": built, **grid, "t": times,
            **{k: [symbol * cells] * len(times) for k, symbol in zip("sgwd", "-3'#")},
        },
    }


@contextmanager
def forecast_page(browser, viewport):
    context = browser.new_context(
        offline=True, service_workers="block", is_mobile=True, has_touch=True,
        viewport=viewport, device_scale_factor=2, timezone_id="America/Los_Angeles",
        permissions=["geolocation"], geolocation={"latitude": 33.25, "longitude": -120.25},
    )
    responses = fixtures()

    def http(route):
        request = route.request
        url = urlsplit(request.url)
        if request.method == "GET" and f"{url.scheme}://{url.netloc}" == ORIGIN:
            if url.path in responses:
                route.fulfill(json=responses[url.path])
                return
            asset = "index.html" if url.path == "/" else url.path[1:]
            if asset in ASSETS:
                content_type = "text/javascript" if asset.endswith(".js") else guess_type(asset)[0]
                route.fulfill(path=WEB / asset, content_type=content_type)
                return
        route.abort("blockedbyclient")

    try:
        context.route("**/*", http)
        context.route_web_socket("**/*", lambda socket: socket.on_message(lambda _: None))
        page = context.new_page()
        page.set_default_timeout(5000)
        page.clock.set_fixed_time(BASE + timedelta(minutes=15))
        page.goto(ORIGIN + "/", wait_until="domcontentloaded")
        page.locator('body[data-ready="1"]').wait_for(timeout=10000)
        harbor = page.locator("#portList").get_by_role("button", name=PORT, exact=True)
        if not harbor.is_visible():
            page.locator("#portBtn").tap()
        harbor.tap()
        page.locator("#mapTile").tap()
        page.locator('#modes [data-mode="wind"]').tap()
        expect(page.locator("#wxBar")).to_be_hidden()
        page.locator("#btnFc").tap()
        expect(page.locator("#wxSlider")).to_have_attribute("max", "33")
        yield page
    finally:
        context.close()


def expect_hour(page, frame, label):
    expect(page.locator("#btnFc")).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#wxSlider")).to_be_visible()
    expect(page.locator("#wxSlider")).to_have_value(str(frame))
    expect(page.locator("#wxLabel")).to_have_text(label)
    expect(page.locator("#wxPlay")).to_be_visible()
    expect(page.locator("#wxPlay")).to_have_attribute("aria-label", "Play the forecast")
    expect(page.locator("#wxNow")).to_be_visible(visible=frame != 1)


def expect_days(page):
    expect(page.locator("#wxDays")).to_be_visible()
    expect(page.locator("#wxDays span")).to_have_text(["Sun", "Mon", "Tue", "Wed", "Thu"])
    page.wait_for_function("""() => {
        const days = document.querySelector('#wxDays');
        return [0, 5, 13, 21, 29].every((frame, i) =>
            Math.abs(days.children[i].offsetLeft - days.clientWidth * frame / 33) <= 1);
    }""")


class ForecastDaysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(args=[
            "--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server",
            "--disable-background-networking",
        ])
        cls.addClassCleanup(cls.browser.close)

    def check_rotation(self, selected):
        with forecast_page(self.browser, LANDSCAPE) as page:
            frame, label = (6, "Mon 4 AM · in 15 h") if selected else (1, "Sun 1 PM · now")
            if selected:
                for _ in range(5):
                    page.locator("#wxSlider").press("ArrowRight")
            for _ in range(2):
                expect(page.locator("#wxDays")).to_be_hidden()
                expect_hour(page, frame, label)
                page.set_viewport_size(PORTRAIT)
                expect_hour(page, frame, label)
                expect_days(page)
                page.set_viewport_size(LANDSCAPE)
            expect(page.locator("#wxDays")).to_be_hidden()
            expect_hour(page, frame, label)

    def test_rotation_at_now(self):
        self.check_rotation(selected=False)

    def test_rotation_at_selected_hour(self):
        self.check_rotation(selected=True)

    def test_portrait_width_and_folded_controls(self):
        with forecast_page(self.browser, PORTRAIT) as page:
            expect_days(page)
            page.locator("#wxSlider").press("ArrowRight")
            label = page.locator("#wxLabel").inner_text()
            page.locator("#btnFc").tap()
            for viewport in (SHORT, PORTRAIT):
                page.set_viewport_size(viewport)
                expect(page.locator("#wxBar")).to_be_hidden()
                expect(page.locator("#btnFc")).to_have_attribute("aria-expanded", "false")
                expect(page.locator("#fcNow")).to_be_visible()
            page.locator("#btnFc").tap()
            expect_hour(page, 2, label)
            page.locator("#wxNow").tap()
            expect_hour(page, 1, "Sun 1 PM · now")
            page.set_viewport_size(SHORT)
            expect(page.locator("#wxDays")).to_be_hidden()
            expect_hour(page, 1, "Sun 1 PM · now")
            page.set_viewport_size({"width": 470, "height": 844})
            expect_days(page)
            page.set_viewport_size(PORTRAIT)
            expect_days(page)

    def test_go_to_dash_short_landscape_stops_playback(self):
        with forecast_page(self.browser, PORTRAIT) as page:
            page.touchscreen.tap(195, 380)
            page.locator("#goIt").tap()
            expect(page.locator("#navDash")).to_be_visible()
            page.locator("#wxPlay").tap()
            expect(page.locator("#wxPlay")).to_have_attribute("aria-label", "Pause")
            page.set_viewport_size(SHORT)
            expect(page.locator("#wxBar")).to_be_hidden()
            expect(page.locator("#wxSlider")).to_have_value("1")
            page.set_viewport_size(PORTRAIT)
            expect(page.locator("#navDash")).to_be_visible()
            expect_hour(page, 1, "Sun 1 PM · now")
            expect_days(page)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=2)   # (the gate passes its server's address, not used here)
