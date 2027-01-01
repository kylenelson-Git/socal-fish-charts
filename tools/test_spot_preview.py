"""Run with Python and an installed Playwright Chromium: python tools/test_spot_preview.py.

Set SPOT_PREVIEW_PROOF to an output directory to capture screenshots.
"""

import base64
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


from display_assets import local_asset

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://spot-preview.test"
PROOF = os.environ.get("SPOT_PREVIEW_PROOF")
MARK = {
    "name": "Paper Lantern", "lat": 33.30256, "lon": -119.42157,
    "type": "pin", "t": "2026-12-17T18:00:00Z",
}
OTHER = dict(MARK, name="WideWaterWeatherWaypoint", lat=33.42, lon=-119.55,
             t="2026-12-18T15:00:00Z")
CHART = {
    "built": "2026-12-18T18:00:00Z",
    "grid": {"lat0": 30, "lon0": -121, "res": 1, "nx": 8, "ny": 6},
    "temp": "t8:" + base64.b64encode(bytes([90] * 48)).decode("ascii"),
    "depth": "q8:" + base64.b64encode(bytes([45] * 48)).decode("ascii"),
    "range": [60, 66], "contFm": [], "iso": [], "buoys": [], "days": ["2026-12-18"],
    "sdays": [], "headline": {"h1": "Synthetic chart", "lede": "", "buoyEnd": "Synthetic"},
    "stats": {}, "land": [], "rings": [],
}
DATA = {
    "/data/app.json": CHART,
    "/data/spots.json": {
        "spots": [],
        "ports": [{"n": "Test Harbor", "lat": 33.25, "lon": -119.50, "out": 270, "z": []}],
    },
    "/data/pipes.json": {"pipes": []},
    "/data/structure.json": {"items": []},
    # A loaded reserve map, its one reserve far from both spots. Without it, the
    # app rightly opens the spot's card to say it isn't checked (test_more_goto_end.py).
    "/data/mpa.json": {"areas": [{
        "name": "Invented Outer Reserve", "type": "Reserve", "noTake": True, "rule": "No fishing.",
        "rings": [[[31.49, -118.76], [31.49, -118.74], [31.51, -118.74], [31.49, -118.76]]],
    }]},
}
STATIC = set("""
    index.html manifest.webmanifest boot.js app.js home.js logpage.js pages.js friends.js
    fish.js native.js depth.js depthwork.js drift.js relief.js vendor/leaflet.js vendor/leaflet.css
    app.css home.css logpage.css friends.css fish.css woodcut.css
    icons/tab-32.png icons/icon-192.png icons/apple-touch-icon.png icons/bottom-styles.webp
""".split())
ART = re.compile(
    r"fonts/(?:oswald-latin-(?:600|700)|barlow-latin-(?:500|600))-normal\.woff2"
    r"|icons/ui/[a-z]+-(?:48|96|400)\.webp"
)
MIME = {
    ".html": "text/html", ".webmanifest": "application/manifest+json",
    ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2",
    ".webp": "image/webp", ".png": "image/png",
}


def serve(route):
    request = route.request
    url = urlsplit(request.url)
    if request.method == "GET" and (url.scheme, url.netloc) == ("https", "spot-preview.test"):
        if url.path in DATA:
            route.fulfill(json=DATA[url.path], headers={"X-SFC-Saved": "1"})
            return
        name = url.path[1:]
        if name in STATIC or ART.fullmatch(name):
            asset = (WEB / name).resolve()
            if local_asset(WEB, name):
                route.fulfill(path=asset, content_type=MIME[asset.suffix])
                return
    route.abort("internetdisconnected")


class SpotPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(args=[
            "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking",
            "--disable-quic",
        ])
        cls.addClassCleanup(cls.browser.close)

    def open_spots(self, width=390, height=844):
        context = self.browser.new_context(
            viewport={"width": width, "height": height}, device_scale_factor=2,
            is_mobile=True, has_touch=True, offline=True, service_workers="block",
            timezone_id="America/Los_Angeles", reduced_motion="reduce",
        )
        self.addCleanup(context.close)
        context.route("**/*", serve)
        context.route_web_socket("**/*", lambda socket: socket.close())
        context.add_init_script(f"""
            if (location.origin === {json.dumps(ORIGIN)}) {{
                localStorage.setItem('sfc.marks', {json.dumps(json.dumps([MARK, OTHER]))});
                localStorage.setItem('sfc.test', '1');
                localStorage.setItem('sfc.ver', '"9.9.9"');
                localStorage.setItem('sfc.tipsSeen', '1');
                localStorage.setItem('sfc.portSet', '1');
                sessionStorage.setItem('sfc.view', '[32.765,-118.215,9]');
                window.positionCalls = {{ get: 0, watch: 0 }};
                Object.defineProperty(navigator, 'geolocation', {{ value: {{
                    getCurrentPosition() {{ positionCalls.get++; }},
                    watchPosition() {{ return ++positionCalls.watch; }},
                    clearWatch() {{}},
                }} }});
            }}
        """)
        page = context.new_page()
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.clock.set_fixed_time(datetime.fromisoformat(CHART["built"]))
        page.goto(f"{ORIGIN}/index.html", wait_until="domcontentloaded")
        page.locator("body[data-ready='1']").wait_for(state="attached")
        page.wait_for_function("() => (window.sfcHomeUp && document.body.dataset.ready === '1')")
        page.wait_for_function("() => (window.sfcT && sfcT.labels.areas().length === 1)")
        self.assertTrue(page.evaluate("""async () => !navigator.onLine &&
            (await navigator.serviceWorker.getRegistrations()).length === 0"""))
        page.evaluate("document.fonts.ready")
        # Allow the initial Home redraw and its 300 ms tap retargeting window to finish.
        page.wait_for_timeout(450)
        page.locator("#tiles [data-go=log]").tap()
        page.get_by_role("button", name="My spots", exact=True).tap()
        expect(page.locator("#hlogSpots")).to_be_visible()
        page.evaluate("document.fonts.ready")
        return page

    def screenshot(self, page, name):
        if PROOF:
            expect(page.locator("#toast")).to_be_hidden(timeout=9500)
            page.screenshot(path=Path(PROOF) / name, animations="disabled", scale="device")

    def test_map_label_and_accessible_name(self):
        page = self.open_spots()
        for mark in (MARK, OTHER):
            name = f'Show {mark["name"]} on the map'
            button = page.locator("#hlogSpots .hlspot").get_by_role("button", name=name, exact=True)
            expect(button).to_be_visible()
            expect(button).to_have_attribute("aria-label", name)
            self.assertEqual(button.text_content(), "Map")
            self.assertEqual(button.inner_text(), "MAP")
        self.screenshot(page, "map-button.png")

    def test_my_spots_centers_the_selected_pin_without_guidance(self):
        page = self.open_spots()
        rows = page.locator("#hlogSpots .hlspot")
        expect(rows.locator(".hlt b")).to_have_text([OTHER["name"], MARK["name"]])
        marks_before = page.evaluate("localStorage.getItem('sfc.marks')")
        expect(page.locator("#navbar")).to_be_hidden()
        self.assertIsNone(page.evaluate("localStorage.getItem('sfc.navTo')"))
        self.assertEqual(page.evaluate("positionCalls"), {"get": 0, "watch": 0})
        rows.nth(1).get_by_role("button", name=f'Show {MARK["name"]} on the map', exact=True).tap()

        page.wait_for_function("""({lat, lon}) => {
            const map = sfcT.map;
            const center = map.getCenter();
            return document.body.dataset.sec === 'map' && map.getZoom() >= 13 &&
                Math.abs(center.lat - lat) < 0.00001 && Math.abs(center.lng - lon) < 0.00001;
        }""", arg=MARK)
        expect(page.locator("#map")).to_be_visible()
        expect(page.locator("#map .leaflet-marks-pane .mk.pin").first).to_be_in_viewport()
        expect(page.get_by_role("tooltip", name=MARK["name"], exact=True)).to_be_in_viewport()
        expect(page.locator("#hlog, #readout, #navbar").filter(visible=True)).to_have_count(0)
        expect(page.locator("#sheet")).to_have_attribute("data-state", "closed")
        self.screenshot(page, "map-preview.png")
        self.assertEqual(page.evaluate("positionCalls"), {"get": 0, "watch": 0})
        self.assertIsNone(page.evaluate("localStorage.getItem('sfc.navTo')"))
        self.assertEqual(page.evaluate("localStorage.getItem('sfc.marks')"), marks_before)

    def test_chart_mine_go_starts_guidance(self):
        page = self.open_spots()
        page.get_by_role("button", name="Routes, tracks and more", exact=True).tap()
        expect(page.locator('#sheet [data-tab="marks"]')).to_have_text("Mine")
        row = page.locator("#markList li").filter(has_text=MARK["name"])
        row.get_by_role("button", name="Go", exact=True).tap()
        expect(page.locator("#navbar")).to_be_visible()
        expect(page.locator("#navName")).to_have_text(MARK["name"])
        expect(page.locator("#navSub")).to_have_text("Waiting for GPS…")
        self.assertEqual(page.evaluate("positionCalls"), {"get": 0, "watch": 1})
        target = page.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
        for key in ("name", "lat", "lon"):
            self.assertEqual(target[key], MARK[key])

    def test_rows_fit_at_320_pixels(self):
        page = self.open_spots(320, 568)
        rows = page.locator("#hlogSpots .hlspot")
        expect(rows).to_have_count(2)
        for scale in (100, 150):
            with self.subTest(text_scale=scale):
                if scale == 150:
                    rows.evaluate_all("""rows => rows.forEach(row => {
                        for (const el of row.querySelectorAll('.hlt b, .hlt small, button')) {
                            el.style.fontSize = `${parseFloat(getComputedStyle(el).fontSize) * 1.5}px`;
                        }
                    })""")
                fits = rows.evaluate_all("""rows => rows.map(row => {
                    const button = row.querySelector('button');
                    const bounds = button.getBoundingClientRect();
                    const rowBounds = row.getBoundingClientRect();
                    const copy = row.querySelector('.hlt').getBoundingClientRect();
                    const range = document.createRange();
                    range.selectNodeContents(button);
                    const text = [...range.getClientRects()];
                    return bounds.height >= 48 && bounds.width >= 48 && text.length === 1 &&
                        rowBounds.left >= 0 && rowBounds.right <= innerWidth + 0.5 &&
                        copy.right <= bounds.left && bounds.right <= rowBounds.right + 0.5 &&
                        bounds.top >= rowBounds.top && bounds.bottom <= rowBounds.bottom &&
                        text.every(r => r.left >= bounds.left && r.right <= bounds.right &&
                            r.top >= bounds.top && r.bottom <= bounds.bottom);
                })""")
                self.assertEqual(fits, [True, True])
                self.screenshot(page, f"map-button-320-{scale}.png")


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=2)   # (the gate passes its server's address, not used here)
