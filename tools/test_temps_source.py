"""Exercise the temperature day picker offline with python -B tools/test_temps_source.py."""

import base64
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta
import hashlib
import json
import mimetypes
import re
import os
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://chart.test.invalid"
HARBOR = "Paper Sextant Basin"
CLOCK = datetime.fromisoformat("2026-12-27T13:23:00-08:00")
CHART_DAY = "2026-12-24"
SATELLITE_DAY = "2026-12-26"
GRID = {"lat0": 31.75, "lon0": -122.85, "res": 0.1, "nx": 52, "ny": 29}
SHELL = set("""
    index.html manifest.webmanifest app.css app.js boot.js depth.js depthwork.js drift.js
    fish.css fish.js friends.css friends.js home.css home.js logpage.css logpage.js
    native.js pages.js relief.js woodcut.css vendor/leaflet.js vendor/leaflet.css
    icons/bottom-styles.webp icons/tab-32.png icons/icon-192.png icons/apple-touch-icon.png
""".split())
for directory, pattern in (("fonts", "*.woff2"), ("icons/ui", "*.webp")):
    SHELL.update(path.relative_to(WEB).as_posix() for path in (WEB / directory).glob(pattern))


def packed(encoding, value):
    samples = bytes([value]) * (GRID["nx"] * GRID["ny"])
    return f"{encoding}:{base64.b64encode(samples).decode('ascii')}"


def fixture(blend=True, history=True):
    stats = {"src": "blend", "blendDay": CHART_DAY} if blend else {"fromSharp": CHART_DAY}
    return {
        "data/app.json": {
            "built": "2026-12-27T12:00:00-08:00",
            "grid": GRID, "range": [55, 78],
            "temp": packed("t8", 140),  # 69.0°F
            "depth": packed("q8", 60),
            "chl": {
                "now": packed("c8", 120), "age": packed("i8", 1),
                "range": [-1, 1], "days": ["Dec 26"],
            },
            "contFm": [], "iso": [], "brk": [], "rings": [], "sdays": [], "buoys": [],
            "land": [[32.12, -118.15], [34.12, -118.15], [34.12, -117.89], [32.12, -117.89]],
            "headline": {"h1": "Synthetic chart", "lede": "Offline fixture", "buoyEnd": ""},
            "stats": stats, "days": [CHART_DAY],
        },
        "data/spots.json": {
            "ports": [{"n": HARBOR, "lat": 33.25, "lon": -120.25, "out": 270, "z": []}],
            "spots": [],
        },
        "data/mpa.json": {"areas": []},
        "data/pipes.json": {"pipes": []},
        "data/history.json": {
            "days": [
                {"day": day, "t": packed("t8", value), "clear": 72}
                for day, value in (("2026-12-22", 20), ("2026-12-23", 30), (SATELLITE_DAY, 60))
            ] if history else [],  # Dec 26 is 61.0°F
        },
    }


class TemperatureDayPicker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(args=[
            "--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server",
            "--disable-background-networking",
        ])
        cls.addClassCleanup(cls.browser.close)
        cls.requests = Counter()
        print(f"Chromium {cls.browser.version}", flush=True)

    @classmethod
    def tearDownClass(cls):
        print(f"Intercepted requests: {dict(sorted(cls.requests.items()))}", flush=True)

    @contextmanager
    def chart(self, size=(390, 844), wind=False, legacy=False, **fixture_options):
        screen = dict(zip(("width", "height"), size))
        context = self.browser.new_context(
            viewport=screen, screen=screen, device_scale_factor=2, is_mobile=True,
            has_touch=True, timezone_id="America/Los_Angeles", color_scheme="light",
            offline=True, service_workers="block",
        )
        responses = fixture(**fixture_options)
        # Keep the original picker checks for the switches-off fallback. The
        # shipping picker uses dated frames, verified byte-for-byte offline.
        frames = {}
        if not legacy:
            rows = []
            for sample in responses["data/history.json"]["days"]:
                day = sample["day"]
                raw = json.dumps(dict(v=1, region="main", day=day, grid=GRID, temp=sample["t"],
                                      clear=sample["clear"], brk=[]))
                digest = hashlib.sha256(raw.encode()).hexdigest()[:16]
                name = f"{day}.{digest}.json"
                frames["data/temp-loop/main/" + name] = raw
                rows.append(dict(day=day, file=name, bytes=len(raw.encode())))
            responses["data/temp-loop/main/index.json"] = dict(v=1, region="main", days=rows, missing=[])
        if wind:
            from test_forecast_days import fixtures
            wind_data = fixtures()["/data/wind.json"]
            wind_data["t"] = [(CLOCK + timedelta(hours=3 * i)).isoformat() for i in range(-1, 33)]
            wind_data["built"] = CLOCK.isoformat()
            responses["data/wind.json"] = wind_data

        def intercept(route):
            url = urlsplit(route.request.url)
            name = url.path.lstrip("/") or "index.html"
            if f"{url.scheme}://{url.netloc}" != ORIGIN:
                self.requests["external blocked"] += 1
            elif route.request.method == "GET" and name in responses:
                self.requests["fixture fulfilled"] += 1
                route.fulfill(json=responses[name])
                return
            elif route.request.method == "GET" and name in SHELL:
                self.requests["shell fulfilled"] += 1
                content_type = "text/javascript" if name.endswith(".js") else mimetypes.guess_type(name)[0]
                body = (WEB / name).read_bytes()
                if name == "app.js" and legacy:
                    for key in (b"twentyDays", b"colorDays"):
                        body, count = re.subn(key + rb":\s*(?:true|!0)", key + b":false", body, count=1)
                        self.assertEqual(count, 1, key)
                route.fulfill(body=body, content_type=content_type)
                return
            else:
                self.requests["unlisted blocked"] += 1
            route.abort("blockedbyclient")

        def close_socket(socket):
            self.requests["WebSocket blocked"] += 1
            socket.close()

        context.route("**/*", intercept)
        context.route_web_socket("**/*", close_socket)
        context.add_init_script("""
            localStorage.setItem("sfc.test", "1");
            navigator.geolocation.watchPosition = () => 1;
            navigator.geolocation.clearWatch = () => {};
            navigator.geolocation.getCurrentPosition = () => {};
        """)
        errors = []
        self.addCleanup(self.assertEqual, errors, [])
        try:
            page = context.new_page()
            page.set_default_timeout(5000)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.clock.install(time=CLOCK)
            page.goto(ORIGIN, wait_until="domcontentloaded")
            page.locator('body[data-ready="1"]').wait_for(timeout=10000)
            page.locator("#portList").get_by_role("button", name=HARBOR, exact=True).tap()
            expect(page.locator("#ports")).to_be_hidden()
            expect(page.locator("#portBtn")).to_have_text(HARBOR)
            # Let Home's deferred redraw and tap-target settling finish before opening Chart.
            page.clock.run_for(750)
            page.locator("#mapTile").tap()
            expect(page.locator("#brandHome")).to_be_visible()
            if page.locator("#btnTemps").get_attribute("aria-pressed") != "true":
                page.locator("#btnTemps").tap()
            self.assertFalse(page.evaluate("navigator.onLine"))
            if frames:
                page.evaluate("""async frames => {
                    const cache = await caches.open("fixture");
                    for (const [url, raw] of Object.entries(frames)) await cache.put(url, new Response(raw));
                }""", frames)
            yield page
        finally:
            context.close()

    def open_picker(self, page):
        day = page.locator("#tempsDay")
        if not day.is_visible():
            page.locator("#btnFc").tap()
        day.tap()
        shelf = page.locator("#wbShelf")
        expect(shelf).to_be_visible()
        return shelf

    def assert_buttons(self, shelf, labels, selected):
        buttons = shelf.get_by_role("button")
        expect(buttons).to_have_text(labels, use_inner_text=True)
        expect(shelf.locator('button[aria-pressed="true"]')).to_have_text(selected, use_inner_text=True)
        latest = shelf.locator('button[data-day=""]')
        expect(latest.locator("small")).to_have_text(labels[-1].split(" ", 1)[1])
        return latest

    def assert_picker_fits(self, shelf):
        self.assertTrue(shelf.evaluate("""shelf => {
            const panel = shelf.getBoundingClientRect();
            const fits = (inner, outer) => inner.left >= outer.left - 1 && inner.top >= outer.top - 1
                && inner.right <= outer.right + 1 && inner.bottom <= outer.bottom + 1;
            const viewport = {left: 0, top: 0, right: innerWidth, bottom: innerHeight};
            return fits(panel, viewport) && [...shelf.querySelectorAll('h6, button')].every(el => {
                const box = el.getBoundingClientRect();
                const text = document.createRange();
                text.selectNodeContents(el);
                const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
                return fits(box, panel) && fits(text.getBoundingClientRect(), box) && el.contains(hit);
            });
        }"""), "Picker heading and date buttons fit and are unobstructed")

    def assert_temperature(self, page, day, fahrenheit):
        # The readout can pan the map to keep its pin visible. Tap the same
        # geographic point on both charts, even if it moved on screen.
        # That move takes 0.3 s: a place read while it runs is off by the time of the tap.
        page.wait_for_function("() => !sfcT.map._panAnim?._inProgress && !sfcT.map._animatingZoom")
        x, y = page.evaluate("""() => {
            const map = sfcT.map, box = map.getContainer().getBoundingClientRect();
            window.probePoint ??= map.containerPointToLatLng([innerWidth / 2 - box.x, innerHeight / 2 - box.y]);
            const p = map.latLngToContainerPoint(window.probePoint);
            return [p.x + box.x, p.y + box.y];
        }""")
        page.touchscreen.tap(x, y)
        water = page.locator("#rdNums .nm > span").first
        expect(water).to_contain_text(day)
        reading = water.locator("b")
        expect(reading).to_be_in_viewport()
        # 152D shows a whole degree without a trailing decimal on the chart.
        expect(reading).to_have_text(f"{fahrenheit:g}°F")
        point = page.locator("#rdName .lg").text_content()
        page.locator("#readout .x").tap()
        return point

    def check_blend_source_switch(self, size, screenshot=None):
        with self.chart(size, legacy=True) as page:
            layers = page.locator("#btnLayers")
            best = page.locator('#srcPick [data-src="best"]')
            satellite = page.locator('#srcPick [data-src="sat"]')
            layers.tap()
            expect(best).to_have_class("on")
            satellite.tap()
            expect(satellite).to_have_class("on")
            expect(page.locator("#tbNote")).to_contain_text("Dec 26 (newest)")
            page.locator("#optClose").tap()
            satellite_point = self.assert_temperature(page, "Dec 26", 61)

            shelf = self.open_picker(page)
            latest = self.assert_buttons(
                shelf, ["Tue Dec 22", "Wed Dec 23", "Sat Dec 26", "Latest Dec 24"], "Sat Dec 26",
            )
            self.assert_picker_fits(shelf)
            heading = shelf.locator("h6").inner_text()
            proof = page.screenshot(scale="device") if screenshot else None

            latest.tap()
            expect(shelf).to_be_hidden()
            expect(page.locator("#tempsDay")).to_have_attribute(
                "aria-label", "Water temperature: Latest, Dec 24. Pick another day.",
            )
            self.assertEqual(self.assert_temperature(page, "Dec 24", 69), satellite_point)
            layers.tap()
            expect(best).to_have_class("on")
            expect(satellite).to_have_class("")
            expect(page.locator("#tbNote")).to_contain_text("gap-free blend")
            page.locator("#optClose").tap()
            self.assertEqual(heading, "From satellites · Latest = chart blend")
            if screenshot:
                Path(screenshot).write_bytes(proof)

    def test_saved_days_and_latest_map_offline(self):
        for size in ((390, 844), (320, 568), (568, 320)):
            with self.subTest(size=size), self.chart(size) as page:
                shelf = self.open_picker(page)
                dates = shelf.locator(".dayRow")
                expect(dates.get_by_role("button")).to_have_text(
                    ["Tue Dec 22", "Wed Dec 23", "Sat Dec 26", "Today Dec 27"], use_inner_text=True)
                expect(shelf).to_contain_text("Today · latest map from Dec 24")
                dates.locator('[data-day="2026-12-26"]').tap()
                expect(dates.locator(".on")).to_have_attribute("data-day", SATELLITE_DAY)
                expect(shelf).to_contain_text("72% clear")
                page.locator("#tempsDay").tap()
                point = self.assert_temperature(page, "Dec 26", 61)
                self.open_picker(page).locator("button.backToday[data-day]").tap()
                expect(page.locator("#tempsDay")).to_have_attribute(
                    "aria-label", "Water temperature: Best guess, Dec 24. Pick another day.")
                page.locator("#tempsDay").tap()
                self.assertEqual(self.assert_temperature(page, "Dec 24", 69), point)

    def test_current_picker_during_compact_navigation(self):
        with self.chart((568, 320)) as page:
            page.touchscreen.tap(284, 160)
            page.locator("#goIt").tap()
            page.locator("#navDashBtn").tap()
            expect(page.locator("#navDash")).to_be_hidden()
            shelf = self.open_picker(page)
            shelf.locator('.dayRow [data-day="2026-12-26"]').tap()
            expect(shelf.get_by_role("status")).to_have_text("Open Full map for earlier days.")
            expect(shelf.locator(".dayRow .on")).to_have_attribute("data-day", "")
            expect(page.locator("#tempsDay")).to_contain_text("Dec 24")
            for selector in ("#navFull", "#navDashBtn", "#navEnd"):
                page.locator(selector).tap(trial=True)

    def test_current_color_heading(self):
        with self.chart() as page:
            page.locator("#btnLayers").tap()
            page.locator('#ovPick [data-ov="chl"]').tap()
            page.locator("#optClose").tap()
            shelf = self.open_picker(page)
            expect(shelf.locator(".colorActions b")).to_have_text("Water color")
            expect(shelf.locator("[data-color-back]")).to_have_text("Latest")
            expect(page.locator("#tempsDay")).to_have_accessible_name("Water color: Latest, Dec 26. Pick another day.")

    def test_forecast_returns_with_open_picker(self):
        with self.chart(wind=True) as page:
            page.locator('#modes [data-mode="wind"]').tap()
            temps = page.locator("#btnTemps")
            if temps.get_attribute("aria-pressed") != "true":
                temps.tap()
            page.touchscreen.tap(195, 380)
            page.locator("#goIt").tap()
            page.locator("#navDashBtn").tap()
            expect(page.locator("#navDash")).to_be_hidden()
            self.open_picker(page)
            bar = page.locator("#wxBar")
            expect(bar).to_be_visible()
            slider = page.locator("#wxSlider")
            selected = slider.input_value()
            for width, height in [(568, 320), (844, 390)]:
                page.set_viewport_size({"width": width, "height": height})
                expect(bar).to_be_hidden()
            page.set_viewport_size({"width": 390, "height": 844})
            expect(bar).to_be_visible()
            expect(slider).to_have_value(selected)
            expect(page.locator("#wxDays")).to_be_visible()

    def test_blend_switches_sources_in_portrait(self):
        self.check_blend_source_switch((390, 844), os.environ.get("TEMPS_SOURCE_SCREENSHOT"))

    def test_blend_switches_sources_at_320_pixels(self):
        self.check_blend_source_switch((320, 568))

    def test_blend_switches_sources_in_landscape(self):
        self.check_blend_source_switch((844, 390))

    def test_blend_during_compact_navigation(self):
        with self.chart((568, 320), legacy=True) as page:
            page.locator("#btnLayers").tap()
            page.locator('#srcPick [data-src="sat"]').tap()
            expect(page.locator("#dayLabel")).to_contain_text("Dec 26")
            page.locator("#optClose").tap()
            page.touchscreen.tap(284, 160)
            expect(page.locator("#rdNums .nm b").first).to_have_text("61°F")
            page.locator("#goIt").tap()
            dash = page.locator("#navDashBtn")
            expect(dash).to_have_attribute("aria-expanded", "true")
            dash.tap()
            expect(page.locator("#navDash")).to_be_hidden()
            nav = page.locator("body.navigating #navbar")
            expect(nav).to_be_visible()

            shelf = self.open_picker(page)
            latest = self.assert_buttons(
                shelf, ["Tue Dec 22", "Wed Dec 23", "Sat Dec 26", "Latest Dec 24"], "Sat Dec 26",
            )
            expect(page.locator("#toast")).to_be_hidden(timeout=8000)
            cue = "From satellites · Latest = chart blend"
            with self.subTest("visible heading"):
                self.assertIn(cue, " ".join(shelf.inner_text().split()))
            with self.subTest("accessible heading"):
                self.assertIn(cue, shelf.aria_snapshot())
            with self.subTest("picker and navigation fit"):
                self.assert_picker_fits(shelf)
                bar = nav.bounding_box()
                self.assertGreaterEqual(shelf.bounding_box()["y"], bar["y"] + bar["height"])
                for button in shelf.get_by_role("button").all():
                    box = button.bounding_box()
                    self.assertGreaterEqual(min(box["width"], box["height"]), 44)
                    button.tap(trial=True)
                for selector in ("#navFull", "#navDashBtn", "#navEnd"):
                    page.locator(selector).tap(trial=True)

            screenshot = os.environ.get("TEMPS_COMPACT_SCREENSHOT")
            if screenshot:
                page.screenshot(path=screenshot, scale="device")
            latest.tap()
            expect(shelf).to_be_hidden()
            expect(page.locator("#tempsDay")).to_have_attribute(
                "aria-label", "Water temperature: Latest, Dec 24. Pick another day.",
            )
            expect(nav).to_be_visible()
            expect(dash).to_have_attribute("aria-expanded", "false")

    def test_blend_with_no_satellite_days(self):
        with self.chart(history=False, legacy=True) as page:
            shelf = self.open_picker(page)
            expect(shelf.get_by_role("status")).to_have_text("The days before aren’t available right now.")
            self.assert_buttons(shelf, ["Latest Dec 24"], "Latest Dec 24")
            self.assertEqual(shelf.locator("h6").inner_text(), "Latest = chart blend")

    def test_non_blend_keeps_satellite_heading(self):
        with self.chart(blend=False, legacy=True) as page:
            shelf = self.open_picker(page)
            self.assert_buttons(shelf, ["Tue Dec 22", "Wed Dec 23", "Latest Dec 24"], "Latest Dec 24")
            expect(shelf.locator("h6")).to_have_text("From satellites")

    def test_water_color_keeps_its_heading_on_a_blend_chart(self):
        with self.chart(legacy=True) as page:
            page.locator("#btnLayers").tap()
            page.locator('#ovPick [data-ov="chl"]').tap()
            page.locator("#optClose").tap()
            shelf = self.open_picker(page)
            self.assert_buttons(shelf, ["Latest Dec 26"], "Latest Dec 26")
            expect(shelf.locator("h6")).to_have_text("Water color")


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=2)   # (the gate passes its server's address, not used here)
