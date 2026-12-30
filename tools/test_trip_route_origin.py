"""Run with python tools/test_trip_route_origin.py (local Playwright Chromium).

All chart data are generated here. The browser runs offline without a server.
Pass a directory as the sole argument to capture the alternate-origin screens.
"""

import base64
from collections import Counter
from datetime import datetime, timedelta
import mimetypes
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


from display_assets import local_asset

WEB = Path(__file__).resolve().parents[1] / "web"
HOST = "trip-route.test"
PORTS = [(35.20, -121.68), (35.29, -121.68)]
NAMES = ["Copper Gull Harbor", "Juniper Bay Harbor"]
STOPS = {
    "Kite Sand Flat": (35.28, -121.68),
    "Paper Sand Flat": (35.25, -121.68),
    "Lantern Sand Flat": (35.30, -121.68),
}


def grid(code, value):
    return code + ":" + base64.b64encode(bytes([value]) * 441).decode()


DATA = {
    "/data/app.json": {
        "built": "2026-12-12T17:00Z", "grid": {
            "lat0": 35.1, "lon0": -121.9, "nx": 21, "ny": 21, "res": .025,
        },
        "range": [60, 65], "temp": grid("t8", 85), "depth": grid("q8", 22),
        "contFm": [], "iso": [], "brk": [], "buoys": [], "rings": [],
        "headline": {"h1": "Synthetic chart", "lede": "", "buoyEnd": "No synthetic buoy readings"},
        "stats": {}, "sdays": [], "days": ["2026-12-12"],
        "land": [[-121.62, 35.1], [-121.50, 35.1], [-121.50, 35.5], [-121.62, 35.5]],
    },
    "/data/spots.json": {
        "ports": [
            dict(n=name, lat=lat, lon=lon, out=270, z=[], tide=None)
            for name, (lat, lon) in zip(NAMES, PORTS)
        ],
        "spots": [
            dict(id=f"sample-{i}", n=name, s=name, lat=lat, lon=lon, dep="80 ft", note="Sand")
            for i, (name, (lat, lon)) in enumerate(STOPS.items())
        ],
    },
    "/data/mpa.json": {"areas": [
        {"name": "Lantern Reserve", "noTake": True, "rule": "No fishing",
         "rings": [[[35.298, -121.682], [35.298, -121.678],
                    [35.302, -121.678], [35.302, -121.682]]]},
    ]},
    "/data/zones.json": {"zones": {}},
    "/data/grounds.json": {"grounds": [], "known": []},
}


def isolate(context, traffic):
    def respond(route):
        url = urlsplit(route.request.url)
        path = url.path.lstrip("/") or "index.html"
        asset = Path(os.path.abspath(WEB / path))
        if (url.scheme, url.netloc) != ("http", HOST) or route.request.method != "GET":
            traffic["http_aborted"] += 1
            route.abort("blockedbyclient")
        elif url.path in DATA:
            traffic["fixture"] += 1
            route.fulfill(json=DATA[url.path])
        elif (local_asset(WEB, path) and path.split("/")[0] in
              {asset.name, "vendor", "icons", "fonts"} and path != "sw.js"
              and asset.suffix in {".js", ".html", ".css", ".woff2", ".png", ".webp", ".webmanifest"}):
            traffic["asset"] += 1
            mime = "text/javascript" if asset.suffix == ".js" else mimetypes.guess_type(asset)[0]
            route.fulfill(body=asset.read_bytes(), content_type=mime,
                          headers={"Permissions-Policy": "geolocation=()"})
        else:
            traffic["synthetic_404"] += 1
            route.fulfill(status=404)

    def close_socket(socket):
        traffic["websocket_closed"] += 1
        socket.close()

    context.route("**/*", respond)
    context.route_web_socket("**/*", close_socket)


def run(context, home, departure, check, errors, proof):
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.set_fixed_time(datetime.fromisoformat("2026-12-12T10:00:00-08:00"))
    page.add_init_script("""localStorage.setItem('sfc.test', '1');
        localStorage.setItem('sfc.state', JSON.stringify({speed: 8}));""")
    page.goto(f"http://{HOST}/", wait_until="domcontentloaded")
    p = page.locator
    alternate = home != departure
    expected_port = NAMES[departure]
    check("browser is offline", page.evaluate("navigator.onLine"), False)
    expect(p("body")).to_have_attribute("data-ready", "1")
    p("#portList button").get_by_text(NAMES[home], exact=True).click()
    expect(p("#portBtn .hpn")).to_have_text(NAMES[home])

    def open_plan():
        if p("#home").is_hidden():
            p("#brandHome").click()
        p('#tiles [data-go="plan"]').click()
        if p("#planBox").is_hidden():
            p('[data-pt="trip"]').click()
        expect(p("#planBox")).to_be_visible()

    def capture(name):
        if proof and alternate:
            page.wait_for_function("() => !sfcT.map._animatingZoom && !sfcT.map._panAnim?._inProgress")
            page.screenshot(path=proof / f"{name}.png", animations="disabled", scale="device")

    def brief(name, origin=departure, words=None):
        distance = abs(STOPS[name][0] - PORTS[origin][0]) * 60
        return f"{distance:.1f} nm from {words or (expected_port if alternate else 'port')}"

    def readout(name, action):
        expect(p("#rdName")).to_contain_text(name)
        check(f"{action} brief", p("#rdFar").inner_text(), brief(name))

    def details(name, action):
        p("#rdMore").click()
        row = p("#readout dt").get_by_text("From", exact=True).locator("xpath=following-sibling::dd[1]")
        bearing = "000" if STOPS[name][0] > PORTS[departure][0] else "180"
        check(f"{action} detail", row.inner_text(),
              f"{brief(name).split(' from ')[0]} at {bearing}°T from {expected_port}")

    def points():
        return page.evaluate("""() => Object.values(sfcT.map._layers)
            .filter(layer => layer.getElement?.()?.querySelector('.rpt'))
            .map(layer => { const {lat, lng} = layer.getLatLng(); return [lat, lng]; })""")

    def edited_route(action):
        page.mouse.click(280, 505)
        edited = points()
        check(f"{action} draws a replacement leg", len(edited), 2)
        check(f"{action} moves start off harbor", edited[0] != want[0], True)
        total = p("#rbTotal").inner_text()
        check(f"{action} total ends at leg count", total.split(" · ")[2:], ["1 leg"])
        if proof:
            expect(p("#toast")).to_be_hidden()
        capture(f"{action}-draft")
        p("#rbHarbor").click()
        check(f"{action} restores harbor before edited leg", points(), want[:1] + edited)
        check(f"{action} restores departure label", expected_port in p("#rbTotal").inner_text(), True)

    open_plan()
    if alternate:
        p("#planPort").select_option(label=expected_port)
    p("#planFish").select_option("Halibut")
    p('#planTrip [data-trip="full"]').click()
    p("#planGo").click()
    expect(p("#planForm")).to_be_hidden(timeout=18000)
    expect(p(".planfrom")).to_contain_text("from " + expected_port)
    # The planner ignores pointer clicks for 500 ms after folding the form.
    page.wait_for_timeout(550)
    stop = "Kite Sand Flat"
    plan_stop = p("[data-plan-spot]").get_by_text(stop, exact=True)
    planned_run = plan_stop.locator("..").locator(".fine").inner_text().removesuffix(" run")
    plan_stop.click()
    readout(stop, "stop")
    capture("stop-brief")
    if alternate:
        page.evaluate("sfcT.short.fix(35.42, -121.68, 0); sfcT.short.dist()")
        check("distance refresh with a fresh boat fix", p("#rdFar").inner_text(), brief(stop))
        page.evaluate("sfcT.short.again()")
        readout(stop, "redrawn stop")
        # a newer chart draws the open card again: it keeps the trip's harbor (it fell back to the home port)
        chart = DATA["/data/app.json"]
        chart["built"] = (datetime.fromisoformat(chart["built"].replace("Z", "+00:00")) + timedelta(minutes=1)).isoformat()
        page.context.set_offline(False)   # (every request is still answered by isolate)
        page.evaluate("document.querySelector('[data-refresh]').click()")
        page.wait_for_function("built => sfcT.D.built === built", arg=chart["built"], timeout=9000)
        page.context.set_offline(True)
        page.evaluate("sfcT.short.dist()")
        readout(stop, "stop on a newer chart")
    details(stop, "stop")
    capture("stop-detail")
    p("#routeIt").click()
    expect(p("#routebar")).to_be_visible()
    want = [list(PORTS[departure]), list(STOPS[stop])]
    check("draft points", points(), want)
    check("draft total matches plan run", " · ".join(p("#rbTotal").inner_text().split(" · ")[:3]),
          planned_run + " · 1 leg")
    check("draft names alternate origin", expected_port in p("#rbTotal").inner_text(), alternate)
    capture("stop-draft")
    p("#rbHarbor").click()
    check("From harbor is idempotent", points(), want)
    check("From harbor names origin", p("#toast").inner_text(), f"Route starts at {expected_port}")
    p("#rbClose").click()

    if alternate:
        p("#toast .undo").click()
        p("#rbHarbor").click()
        check("reopened draft retains origin", points(), want)
        p("#rbUndo").click()
        p("#rbUndo").click()
        check("empty draft hides departure", expected_port in p("#rbTotal").inner_text(), False)
        p("#rbHarbor").click()
        check("emptied draft still uses its trip harbor", points(), want[:1])

        # Zoom out to bring the synthetic harbor inside the chart's pan limits.
        page.evaluate("""port => {
            sfcT.map.setZoom(8, {animate: false});
            sfcT.map.panTo(port, {animate: false});
        }""", want[0])
        p("#rbUndo").click()
        page.mouse.click(95, 315)
        edited_route("removed")
        p("#rbUndo").click()
        p("#rbUndo").click()
        # Grab the edge of the 30px handle clear of the nearby chart pins.
        p("#map .rpt").locator("..").drag_to(
            p("#map"), source_position={"x": 27, "y": 15}, target_position={"x": 110, "y": 365})
        check("drag immediately hides departure", expected_port in p("#rbTotal").inner_text(), False)
        edited_route("dragged")
        p("#rbClose").click()
        page.evaluate("point => sfcT.short.tap(...point)", list(STOPS[stop]))
        check("unrelated readout uses fresh boat", p("#rdFar").inner_text(), "8.4 nm from the boat")
        page.evaluate("sfcT.short.fix(35.42, -121.68, 120001); sfcT.short.dist()")
        check("unrelated readout resets to home", p("#rdFar").inner_text(),
              brief(stop, home, "port"))
        p("#rdMore").click()
        p("#routeIt").click()
        check("next generic draft starts at home", points(), [list(PORTS[home]), list(STOPS[stop])])
        p("#rbHarbor").click()
        check("generic From harbor uses home", p("#toast").inner_text(),
              f"Route starts at {NAMES[home]}")
        p("#rbClose").click()

        for section, attr, label in [("change", "bk", "backup"), ("skipped", "skip", "skipped")]:
            open_plan()
            p(f'details[data-row="{section}"] > summary').click()
            button = p(f"[data-plan-{attr}]").first
            name = button.inner_text()
            button.click()
            readout(name, label)
            details(name, label)
            if label == "skipped":
                check("closed spot has no Route here or Go to", p("#routeIt, #goIt").count(), 0)
            p("#readout .x").click()
            if label == "skipped":
                check("closed chart pin cannot add a route point",
                      page.evaluate("sfcT.plan.routeTap('sample-2')"), 0)

    check("saved home port", page.evaluate("JSON.parse(localStorage.getItem('sfc.state')).port"), home)
    check("saved routes", page.evaluate("JSON.parse(localStorage.getItem('sfc.routes') || '[]').length"), 0)
    check("uncaught page errors", errors, [])


def main():
    proof = Path(sys.argv[1]) if len(sys.argv) > 1 and "://" not in sys.argv[1] else None   # (the gate passes its server's address, not used here)
    if proof:
        proof.mkdir(parents=True, exist_ok=True)
    outcomes, traffic = Counter(), Counter()

    def check(label, got, want):
        ok = got == want
        outcomes["pass" if ok else "fail"] += 1
        print(f"{'PASS' if ok else 'FAIL'} {label}: {got!r}" + ("" if ok else f" expected {want!r}"))

    with sync_playwright() as p:
        browser = p.chromium.launch(args=[
            "--disable-background-networking", "--disable-quic",
            "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:9",
            "--proxy-bypass-list=<-loopback>", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        ])
        print("Chromium", browser.version)
        for home, departure in [(0, 1), (1, 1), (0, 0)]:
            print(f"\n{NAMES[home]} / {NAMES[departure]}")
            context = browser.new_context(
                offline=True, service_workers="block", accept_downloads=False,
                viewport={"width": 390, "height": 844}, device_scale_factor=2,
                is_mobile=True, has_touch=True, locale="en-US", timezone_id="America/Los_Angeles",
                reduced_motion="reduce",
            )
            isolate(context, traffic)
            errors = []
            try:
                run(context, home, departure, check, errors, proof)
            except Exception as error:
                check("completed browser flow", str(error), "")
                check("uncaught page errors", errors, [])
            finally:
                context.close()
        browser.close()
    print(f"\n{outcomes['pass']} passed, {outcomes['fail']} failed; "
          + ", ".join(f"{key}={traffic[key]}" for key in
                      ("fixture", "asset", "synthetic_404", "http_aborted", "websocket_closed")))
    return bool(outcomes["fail"])


if __name__ == "__main__":
    sys.exit(main())
