"""Run with python tools/test_paddy_marks_2.py. All browser input is synthetic.

Pass --shots with a directory outside the checkout for 390 × 844 @2 captures.
"""

import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import math
import mimetypes
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://paddy.test"
HOUR = 3_600_000
NOW = int(datetime(2026, 12, 11, 20, tzinfo=timezone.utc).timestamp() * 1000)
MARK_ID = "synthetic-paddy"
LAT, LON = 34.125, -119.875
GRID = {"lat0": 33, "lon0": -121, "dlat": .5, "dlon": .5, "nx": 6, "ny": 6}
LOOKS = {
    "day": {"screen": "day"},
    "bright-sun": {"screen": "sun"},
    "night": {"screen": "night", "nightRed": False},
    "night-vision": {"screen": "night", "nightRed": True},
}
SHOTS = None


def encode(values):
    return base64.b64encode(bytes(v % 256 for v in values)).decode("ascii")


def fixtures(measured, age):
    hour = NOW // HOUR
    start = hour if measured else hour - max(6, math.ceil(age))
    vectors = [20] + [0] * 12 + [10] + [0] * 12
    return {
        "/data/app.json": {
            "built": datetime.fromtimestamp(NOW / 1000, timezone.utc).isoformat(),
            "grid": {**GRID, "res": .5}, "temp": "t8:" + encode([70] * 36),
            "depth": "g8:" + encode([50] * 36),
            "range": [60, 64], "brk": [], "iso": [], "contFm": [],
            "buoys": [], "land": [], "rings": [],
            "headline": {"h1": "Synthetic conditions", "lede": "", "buoyEnd": "Dec 11, 9 AM PST"},
            "stats": {"fromSharp": "2026-12-11"}, "sdays": ["2026-12-11"], "days": ["2026-12-11"],
        },
        "/data/spots.json": {
            "ports": [{"n": "Synthetic harbor", "lat": LAT, "lon": LON, "out": 240,
                       "z": [], "tide": None}], "spots": [],
        },
        "/data/currents.json": {"grids": []},
        "/data/curfc.json": {
            "v": 1, "per": [12, 12.4, 24, 25, 26], "tauB": 12, "tauF": 6,
            "hours": 72, "t0h": start, "grids": [
                {**GRID, "name": "2 km", "t0h": start, "p": encode(vectors * 36)},
            ],
        },
        **({"/data/pastcur.json": {
            "v": 1, "step": 3, "grids": [{
                **GRID, "name": "2 km", "h": [hour - 3, hour],
                "u": ["i8:" + encode([-15] * 36)] * 2,
                "v": ["i8:" + encode([20] * 36)] * 2,
            }],
        }} if measured else {}),
        "/data/mpa.json": {"areas": []},
    }


def serve(route, data):
    url = urlsplit(route.request.url)
    if f"{url.scheme}://{url.netloc}" == ORIGIN and route.request.method == "GET":
        if url.path in data:
            route.fulfill(json=data[url.path])
            return
        path = ROOT / "web" / url.path.lstrip("/")
        if url.path == "/":
            path /= "index.html"
        if (path.suffix in {".html", ".js", ".css", ".woff2", ".webp", ".png"}
                and "web" in path.parts and ".." not in path.parts
                and path.name != "sw.js" and path.is_file()):
            route.fulfill(path=path, content_type=mimetypes.guess_type(path)[0])
            return
    route.abort()


class PaddyMarksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch(args=["--proxy-server=http://127.0.0.1:9"])
        cls.addClassCleanup(cls.browser.close)

    @contextmanager
    def phone(self, age=3, *, measured=False, width=390, height=844, look="day"):
        context = self.browser.new_context(
            viewport={"width": width, "height": height}, device_scale_factor=2,
            is_mobile=True, has_touch=True, reduced_motion="reduce", service_workers="block",
            timezone_id="America/Los_Angeles",
        )
        data = fixtures(measured, age)
        context.route("**/*", lambda route: serve(route, data))
        context.route_web_socket("**/*", lambda socket: socket.close())
        state = {"port": 0, "mode": "temps", "cur": "now", "legMini": False, **LOOKS[look]}
        mark = {"id": MARK_ID, "t": int(NOW - age * HOUR), "lat": LAT, "lon": LON, "by": "map"}
        storage = {"test": "1", "portSet": "1", "ver": '"9.9.9"', "tipsSeen": "1",
                   "state": json.dumps(state), "paddies": json.dumps([mark])}
        context.add_init_script(f"""for (const [key, value] of Object.entries({json.dumps(storage)}))
            localStorage.setItem('sfc.' + key, value);
            Object.defineProperty(navigator, 'geolocation', {{ value: {{
                watchPosition: () => 1, clearWatch: () => {{}}
            }} }});
        """)
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(6000)
        page.clock.install(time=NOW / 1000)
        try:
            page.goto(ORIGIN + "/")
            page.wait_for_selector("body[data-ready='1']")
            page.wait_for_function("window.sfcT?.FC?.G.length === 1")
            page.evaluate("location.hash = '#map'")
            page.wait_for_selector("body[data-sec='map']")
            if measured:
                page.wait_for_function("(id) => sfcT.pad.where(id).m >= 3", arg=MARK_ID, polling=50)
            page.clock.pause_at((page.evaluate("Date.now()") + 500) / 1000)
            page.clock.set_system_time(NOW / 1000)
            yield page
            self.assertEqual(errors, [])
        finally:
            context.close()

    def where(self, page):
        return page.evaluate("(id) => sfcT.pad.where(id)", MARK_ID)

    def open_card(self, page):
        page.evaluate("(id) => sfcT.pad.open(id)", MARK_ID)

    def test_rollback_replays_drift_to_the_shorter_horizon(self):
        with self.phone(age=12) as page:
            forward = self.where(page)
            self.assertEqual(forward["f"], 12)
            page.clock.set_system_time((NOW - 9 * HOUR - 10 * 60_000) / 1000)
            rewound = self.where(page)
        with self.phone(age=3 - 1 / 6) as page:
            fresh = self.where(page)
        self.assertAlmostEqual(rewound["f"], fresh["f"])
        self.assertAlmostEqual(rewound["lat"], fresh["lat"])
        self.assertAlmostEqual(rewound["lon"], fresh["lon"])
        self.assertAlmostEqual(rewound["r"], fresh["r"])

    def test_stale_open_card_asks_at_the_48_hour_boundary(self):
        for accept in (False, True):
            with self.subTest(accept=accept), self.phone(age=47.99) as page:
                self.open_card(page)
                go = page.locator("#pdGo")
                self.assertTrue(go.is_visible())
                page.clock.set_system_time((NOW + 36_000) / 1000)
                self.assertTrue(go.is_visible())
                prompts = []

                def answer(dialog):
                    prompts.append((dialog.type, dialog.message))
                    (dialog.accept if accept else dialog.dismiss)()

                page.on("dialog", answer)
                go.dispatch_event("click")
                target = page.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
                self.assertEqual(len(prompts), 1)
                self.assertEqual(prompts[0][0], "confirm")
                self.assertRegex(prompts[0][1].lower(), r"48 hours|two days|old")
                if accept:
                    self.assertEqual([target["lat"], target["lon"]], [LAT, LON])
                else:
                    self.assertIsNone(target)

    def test_fresh_mark_goes_to_the_estimated_middle_without_a_prompt(self):
        with self.phone() as page:
            self.open_card(page)
            middle = self.where(page)
            prompts = []
            page.on("dialog", lambda dialog: (prompts.append(dialog.message), dialog.dismiss()))
            page.locator("#pdGo").dispatch_event("click")
            target = page.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
            self.assertEqual(prompts, [])
            self.assertAlmostEqual(target["lat"], middle["lat"], places=6)
            self.assertAlmostEqual(target["lon"], middle["lon"], places=6)

    def test_forecast_radius_at_three_hours_covers_at_least_as_much_as_measured(self):
        with self.phone(measured=True) as page:
            measured = self.where(page)
        with self.phone() as page:
            forecast = self.where(page)
        self.assertEqual(measured["m"], 3)
        self.assertEqual(forecast["f"], 3)
        self.assertGreaterEqual(forecast["r"], measured["r"])

    def test_search_area_throughout_the_displayed_three_hours(self):
        minute = 60_000
        ages = {m * minute for m in range(149, 242)}
        for boundary in (150, 180, 210, 240):
            ages.update((boundary * minute - 1, boundary * minute + 1))

        samples = {}
        for source, field in (("measured", "m"), ("forecast", "f")):
            with self.phone(measured=source == "measured") as page:
                previous = None
                for age in sorted(ages):
                    page.clock.set_system_time((NOW - 3 * HOUR + age) / 1000)
                    self.open_card(page)
                    state = self.where(page)
                    self.assertAlmostEqual(state["age"], age / HOUR, places=9)
                    self.assertAlmostEqual(state[field], age / HOUR, places=9)
                    label = page.locator("#pdNums b").last.inner_text()
                    hours = (age + HOUR // 2) // HOUR
                    self.assertEqual(label, f"{hours} hours")
                    description = page.locator("#pdSay").inner_text()
                    across = re.search(r"([0-9.]+) nm across", description)
                    self.assertIsNotNone(across, description)
                    diameter = float(across.group(1))
                    radius = state["r"]
                    if source == "forecast" and age == 4 * HOUR:
                        self.assertAlmostEqual(radius, 1.23)
                    if previous:
                        last_age, last_radius = previous
                        self.assertGreaterEqual(radius, last_radius)
                        # A millisecond on either side of a boundary must not produce a step.
                        self.assertLessEqual(radius - last_radius, (age - last_age) / HOUR)
                    previous = age, radius
                    if source == "measured":
                        samples[age] = radius, diameter
                    elif 150 * minute <= age <= 210 * minute:
                        with self.subTest(age_ms=age):
                            measured_radius, measured_diameter = samples[age]
                            self.assertGreaterEqual(radius, measured_radius)
                            self.assertGreaterEqual(diameter, measured_diameter)
                    if SHOTS and age in (181 * minute, 200 * minute, 209 * minute):
                        page.screenshot(path=SHOTS / f"area-{age // minute}m-{source}.png")

    def test_card_labels_the_estimated_search_area_without_odds(self):
        with self.phone() as page:
            self.open_card(page)
            text = page.locator(".pdc").inner_text()
            self.assertIn("Estimated search area", text)
            self.assertNotRegex(text.lower(), r"8 times in 10|8 in 10|80\s*%")

    def test_narrow_map_legend_does_not_block_the_marker(self):
        for look in LOOKS:
            with self.subTest(look=look), self.phone(width=320, height=568, look=look) as page:
                point = page.evaluate("""(id) => {
                    const map = sfcT.map, mark = sfcT.pad.where(id);
                    const modes = document.querySelector('#modes').getBoundingClientRect();
                    const at = L.point(modes.left + modes.width / 2, modes.bottom + 30);
                    map.setView(map.unproject(map.project([mark.lat, mark.lon], 11)
                        .add(map.getSize().divideBy(2)).subtract(at), 11), 11, {animate: false});
                    return [at.x, at.y];
                }""", MARK_ID)
                self.assertTrue(page.evaluate(
                    "([x, y]) => !!document.elementFromPoint(x, y)?.closest('.pdm')", point))
                page.touchscreen.tap(*point)
                self.assertTrue(page.locator(".pdc").is_visible())
                page.locator("#pdX").dispatch_event("click")
                page.locator("#btnLayers").dispatch_event("click")
                self.assertTrue(page.locator("#legend").is_visible())

    def test_card_and_marks_fit_both_widths_in_all_looks(self):
        for width, height in ((320, 568), (390, 844)):
            for look in LOOKS:
                with self.subTest(width=width, look=look), self.phone(width=width, height=height, look=look) as page:
                    self.open_card(page)
                    self.assertEqual(page.locator("html").get_attribute("data-sd"), {
                        "day": "day", "bright-sun": "sun", "night": "night", "night-vision": "nv",
                    }[look])
                    self.assertTrue(page.evaluate("""() => {
                        const rect = sel => document.querySelector(sel).getBoundingClientRect();
                        const card = rect('#readout'), dot = rect('.pdm'), legend = rect('#legend');
                        const x = (dot.left + dot.right) / 2, y = (dot.top + dot.bottom) / 2;
                        const hit = b => x > b.left && x < b.right && y > b.top && y < b.bottom;
                        return card.left >= 0 && card.right <= innerWidth && card.bottom <= innerHeight
                            && x > 0 && x < innerWidth && y > 0 && y < innerHeight
                            && !hit(card) && !hit(legend)
                            && document.documentElement.scrollWidth === innerWidth
                            && !!document.elementFromPoint(x, y)?.closest('.pdm');
                    }"""))
                    if width == 390 and SHOTS:
                        page.screenshot(path=SHOTS / f"390x844-2x-{look}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", type=Path)
    args, rest = parser.parse_known_args()
    if args.shots:
        SHOTS = args.shots.resolve()
        if SHOTS.is_relative_to(ROOT):
            parser.error("--shots must be outside the checkout")
        SHOTS.mkdir(parents=True, exist_ok=True)
    unittest.main(argv=[__file__, *rest], verbosity=2)
