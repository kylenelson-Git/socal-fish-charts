"""Route here follows the home harbor selected while the same point stays open."""
import os
from datetime import datetime, timezone

from playwright.sync_api import expect, sync_playwright


WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
ORIGIN = "https://two-harbors.test/"
NOW = datetime(2027, 5, 2, 18, tzinfo=timezone.utc)
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js drift.js depthwork.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
DATA = {
    "data/spots.json": {"spots": [], "ports": [
        {"n": "Pebble Pier", "lat": 32.90, "lon": -118, "out": 0},
        {"n": "Kite Cove", "lat": 33.20, "lon": -118, "out": 0},
    ]},
    "data/app.json": {
        "built": NOW.isoformat(), "days": ["May 2"], "sdays": [],
        "grid": {"lat0": 32, "lon0": -119, "res": 1, "nx": 3, "ny": 3},
        "temp": "t8:" + "Pz8/" * 3, "depth": "q8:" + "Pz8/" * 3,
        "land": [], "rings": [], "brk": [], "contFm": [], "range": [60, 64],
        "buoys": [], "stats": {}, "headline": {"h1": "Test", "lede": "", "buoyEnd": "May 2"},
    },
    "data/mpa.json": {"areas": []},
}


def serve(route):
    url = route.request.url
    if url.startswith(ORIGIN) and route.request.method == "GET":
        path = url[len(ORIGIN):].split("?")[0]
        if path in DATA:
            return route.fulfill(json=DATA[path])
        if path in SHELL:
            return route.fulfill(path=os.path.join(WEB, path),
                                 content_type="text/javascript" if path.endswith(".js") else None)
    route.abort()


def check(page):
    page.set_default_timeout(6000)
    page.clock.set_fixed_time(NOW)
    page.add_init_script("""
        localStorage.setItem('sfc.portSet', '1');
        localStorage.setItem('sfc.tipsSeen', '1');
        localStorage.setItem('sfc.ver', '"9.9.9"');
        localStorage.setItem('sfc.state', JSON.stringify({port: 0, mode: 'temps', speed: 20}));
        sessionStorage.setItem('sfc.view', '[33,-118,10]');
    """)
    page.goto(ORIGIN + "index.html#map", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1'] #map")
    # The map center is 0.1 degree north of Pebble Pier and 0.2 south of Kite Cove.
    page.touchscreen.tap(195, 422)
    page.locator("#rdMore").tap()
    point = page.locator("#rdName").inner_text()
    origin = page.locator("#rdFrom")
    expect(origin).to_be_visible()
    expect(origin).to_have_text("6.0 nm at 000°T from Pebble Pier")

    page.locator("#brandHome").tap()
    page.locator("#portBtn").tap()
    page.locator("#portList").get_by_role("button", name="Kite Cove", exact=True).tap()
    page.locator("#mapTile").tap()
    expect(origin).to_be_visible()
    expect(origin).to_have_text("12.0 nm at 180°T from Kite Cove")
    expect(page.locator("#rdName")).to_have_text(point, use_inner_text=True)
    page.locator("#routeIt").tap()

    leg, total = page.locator("#map .leg"), page.locator("#rbTotal")
    expect(leg).to_be_visible()
    expect(total).to_be_visible()
    print("Route from Kite Cove:", leg.inner_text(), total.inner_text())
    expect(leg).to_have_text("12.0 nm · 180°T")
    expect(total).to_have_text("12.0 nm · 36 min · 1 leg")


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update", "--disable-quic",
            "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
        ])
        try:
            context = browser.new_context(
                viewport={"width": 390, "height": 844}, device_scale_factor=2,
                is_mobile=True, has_touch=True, reduced_motion="reduce",
                offline=True, service_workers="block", timezone_id="America/Los_Angeles",
            )
            context.route("**/*", serve)
            context.route_web_socket("**/*", lambda ws: ws.close())
            errors = []
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            check(page)
            if errors:
                raise AssertionError(errors)
        finally:
            browser.close()
    print("PASS Route here uses the new harbor for the open point")


if __name__ == "__main__":
    main()
