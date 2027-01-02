"""Check top rows in the app's installed iPhone layout, using invented data.

Chromium's safe-area override exercises CSS geometry. It cannot show iOS's
status-bar blur. Check the 16–20 px allowance above a positive native inset
and no extra space in a tab or at a zero top inset. Run with Python and Playwright. Pass --smoke to check one phone first.
"""
import argparse
import asyncio
import base64
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


FIXED = datetime(2026, 12, 26, 22, 51, tzinfo=timezone.utc)
DAY = FIXED.date().isoformat()
NOW = FIXED.isoformat()
BOAT = (33.22513, -117.78529)
DESTINATION = (33.21954, -117.81932)
# The app filters advisories to its supported zone codes. The warning data is invented.
INSHORE, OFFSHORE = "PZZ740", "PZZ745"
LOOKS = ("day", "sun", "night", "nv")
PHONES = ((320, 568), (375, 667), (390, 844))
INSETS = (0, 47, 59, 62)
MIN_CLEARANCE, MAX_CLEARANCE = 16, 20
SHOT_ROWS = {"home", "map warning", "Go To", "Trip Plan", "Log book", "Settings", "Groups", "catch form", "feedback form"}
DATA = {
    "spots": {"ports": [{"n": "Fixture Harbor", "lat": BOAT[0], "lon": BOAT[1], "z": [INSHORE, OFFSHORE]}], "spots": []},
    "app": {
        "v": 1, "built": NOW, "asof": NOW,
        "grid": {"lat0": 30, "lon0": -120, "res": 1, "nx": 7, "ny": 6},
        "temp": "t8:" + base64.b64encode(bytes([120]) * 42).decode(),
        "depth": "q8:" + base64.b64encode(bytes([50]) * 42).decode(),
        "range": [60, 72], "days": [DAY], "sdays": [DAY],
        "brk": [], "iso": [], "contFm": [], "land": [], "rings": [], "buoys": [], "heads": [],
        "stats": {"fromSharp": DAY, "buoyEnd": NOW, "w": 0, "loo": 0, "looMax": 0, "nbuoy": 0},
        "headline": {"h1": "Fixture chart", "lede": "Invented layout data", "buoyEnd": NOW},
    },
    "now": {"stations": [], "built": NOW, "asof": NOW},
    "storms": {"storms": [], "built": NOW, "asof": NOW},
}
ADVISORY = {
    "type": "FeatureCollection",
    "features": [{
        "type": "Feature", "id": "urn:fixture:warning", "geometry": None,
        "properties": {
            "id": "urn:fixture:warning", "event": "Small Craft Advisory",
            "sent": NOW, "effective": NOW, "onset": NOW,
            "ends": "2026-12-27T04:00:00Z", "expires": "2026-12-27T04:00:00Z",
            "description": "Invented warning. West wind 20 to 25 kt.",
            "headline": "Fixture advisory", "status": "Actual", "messageType": "Alert",
            "severity": "Minor", "certainty": "Likely", "urgency": "Expected",
            "geocode": {"UGC": [OFFSHORE]},
        },
    }],
}
# The same invented fix serves a one-shot request and a running Go To watch.
GPS = """point => {
    const fix = () => ({
        coords: {latitude: point[0], longitude: point[1], speed: 5, heading: 250, accuracy: 6},
        timestamp: Date.now()
    });
    const deliver = callback => setTimeout(() => callback(fix()), 0);
    Object.defineProperty(navigator, 'geolocation', {
        get: () => ({getCurrentPosition: deliver, watchPosition: deliver, clearWatch() {}})
    });
}"""
READ = """async selectors => {
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    const node = document.createElement('i');
    node.style.cssText = 'position:fixed;visibility:hidden;padding:' +
        'env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)';
    document.body.append(node);
    const inset = ['Top', 'Right', 'Bottom', 'Left'].map(side => parseFloat(getComputedStyle(node)['padding' + side]));
    node.style.top = 'var(--safe-content-top)';
    const contentTop = parseFloat(getComputedStyle(node).top);
    node.remove();
    const rect = r => ['left', 'top', 'right', 'bottom'].map(side => Math.round(r[side] * 100) / 100);
    const items = selectors.map(selector => {
        const el = document.querySelector(selector);
        if (!el || !el.checkVisibility()) return {selector, missing: true};
        const r = el.getBoundingClientRect();
        const center = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
        const hit = !el.matches('button, a') || el.contains(center);
        const range = document.createRange();
        range.selectNodeContents(el);
        const text = el.matches('#stamp .sl b, #stamp .sl small') ? [...range.getClientRects()].map(rect) : [];
        return {selector, box: rect(r), hit, text};
    });
    const map = document.getElementById('map').getBoundingClientRect();
    return {
        inset, contentTop, size: [innerWidth, innerHeight], scroll: [scrollX, scrollY], items,
        look: document.documentElement.dataset.sd,
        map: [map.top, map.bottom], clockStrip: parseFloat(getComputedStyle(document.querySelector('#top'), '::before').height),
        statusStyle: document.querySelector('meta[name="apple-mobile-web-app-status-bar-style"]').content
    };
}"""
ROWS = {
    "home": ("#home .hhead", "#styleBtn", "#portBtn"),
    "port picker": ("#ports .hphead", "#portsClose"),
    "screen style": ("#styleMenuTitle", "#styleMenu [data-sd-pick=auto]"),
    "map warning": ("#brandHome", "#stamp", "#stamp .sl b", "#stamp .sl small"),
    "Go To": ("#brandHome", "#stamp", "#navName", "#navEnd"),
    "Trip Plan": ("#hpage .hpghead", "#hpgSet"),
    "Log book": ("#hlog .hloghead",),
    "Settings": ("#hset .hsethead", "#setClose"),
    "Groups": ("#hgrp .hgrphead", "#crewNew"),
    "catch form": ("#logForm .lf-head", "#lfClose"),
    "feedback form": ("#fbForm .lf-head", "#fbClose"),
    "save spot form": ("#spotForm .lf-head", "#sfClose"),
}


class QuietServer(SimpleHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass


class Results:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name, reasons):
        if reasons:
            self.failed += 1
            print(f"FAIL {name}: {'; '.join(reasons)}", flush=True)
        else:
            self.passed += 1
            print(f"PASS {name}", flush=True)


async def open_phone(browser, origin, look, size, standalone):
    w, h = size
    context = await browser.new_context(
        viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=True,
        has_touch=True, reduced_motion="reduce", service_workers="block",
        timezone_id="America/Los_Angeles",
        user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 26_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148",
    )
    state = {"port": 0, "screen": "night" if look == "nv" else look, "nightRed": look == "nv", "navDash": True}
    saved = {
        # Measure the header action in the state that uses it. Empty Groups has its own in-card action.
        "crews": json.dumps([{"i": "A" * 22, "k": "B" * 43, "j": "C" * 22, "n": "Test boat",
                              "at": int(FIXED.timestamp() * 1000), "own": True}]),
        "test": "1", "portSet": "1", "ver": '"9.9.9"', "tipsSeen": "1",
        "lastBackup": str(int(FIXED.timestamp() * 1000)), "state": json.dumps(state),
        "sd": json.dumps({"s": [look], "t": []}), "crewApi": json.dumps(origin.rstrip("/") + "/fixture-groups"),
    }
    await context.add_init_script(f"""
        Object.defineProperty(navigator, 'standalone', {{get: () => {json.dumps(standalone)}}});
        for (const [key, value] of Object.entries({json.dumps(saved)})) localStorage.setItem('sfc.' + key, value);
        ({GPS})({json.dumps(BOAT)});
    """)

    async def serve(route):
        url = urlsplit(route.request.url)
        if url.path == "/alerts/active":
            await route.fulfill(json=ADVISORY, headers={"Access-Control-Allow-Origin": "*"})
        elif route.request.url.startswith(origin) and route.request.method == "GET":
            if url.path.startswith("/data/"):
                data = DATA.get(Path(url.path).stem)
                if data is None:
                    await route.fulfill(status=404)
                else:
                    await route.fulfill(json=data)
            elif url.path.startswith("/fixture-groups/") or url.path == "/sw.js":
                await route.fulfill(status=404)
            else:
                await route.continue_()
        else:
            await route.abort()

    await context.route("**/*", serve)
    page = await context.new_page()
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    cdp = await context.new_cdp_session(page)
    await page.clock.set_fixed_time(FIXED)
    await page.goto(origin + "index.html", wait_until="domcontentloaded")
    await page.locator("body[data-ready='1']").wait_for(state="attached", timeout=30000)
    await page.wait_for_function("() => document.querySelector('#portBtn .hpn').textContent === 'Fixture Harbor'")
    await page.locator("#home").wait_for(state="visible")
    await page.evaluate("document.fonts.ready")
    return context, page, cdp, errors


async def click(page, selector):
    await page.locator(selector).wait_for(state="visible")
    await page.locator(selector).evaluate("(element) => element.click()")


async def tour(page, measure):
    async def screen(name):
        await page.evaluate("name => sfcT.home.go(name)", name)

    await measure("home")
    await click(page, "#styleBtn")
    await measure("screen style")
    await click(page, "#styleBtn")
    await click(page, "#portBtn")
    await measure("port picker")
    await click(page, "#portsClose")

    await screen("plan")
    await click(page, "#hpage [data-pt=trip]")
    await page.locator("#hpage [data-pt=trip][aria-pressed=true]").wait_for(state="visible")
    await measure("Trip Plan")
    await screen("log")
    await page.evaluate("window.sfcHome('tab', 'log')")
    await measure("Log book")
    await screen("groups")
    await measure("Groups")
    await screen("settings")
    await measure("Settings")
    await click(page, "#hset [data-fb]")
    await measure("feedback form")
    await click(page, "#fbClose")

    await screen("map")
    await page.wait_for_function("() => document.querySelector('#stamp .sl b')?.textContent.startsWith('Small craft advisory offshore')")
    await measure("map warning")
    await click(page, "#btnCatch")
    await measure("catch form")
    # The catch form deliberately ignores taps just after opening. Its hit target was measured above.
    await page.locator("#lfClose").evaluate("button => button.onclick()")
    await click(page, "#btnSpot")
    await measure("save spot form")
    await click(page, "#sfClose")

    await page.evaluate("point => sfcT.map.fire('click', {latlng: L.latLng(...point)})", DESTINATION)
    await click(page, "#goIt")
    await measure("Go To")


async def check_phone(browser, origin, results, size, look, sideways, standalone, values, shots):
    dimensions = size[::-1] if sideways else size
    w, h = dimensions
    context, page, cdp, errors = await open_phone(browser, origin, look, dimensions, standalone)

    async def change_insets(value):
        top, side = (0, value) if sideways else (value, 0)
        await cdp.send("Emulation.setSafeAreaInsetsOverride",
                       {"insets": {"top": top, "right": side, "bottom": 21 if sideways else 34, "left": side}})
        await page.evaluate("dispatchEvent(new Event('resize'))")
        return top, side

    async def measure(name):
        selectors = ROWS[name]
        await page.locator(selectors[0]).wait_for(state="visible")
        base = None
        for value in values:
            top, side = await change_insets(value)
            row = await page.evaluate(READ, selectors)
            label = f"{look}/{w}x{h}/{'icon' if standalone else 'tab'}/{value}/{name}"
            extra = row["contentTop"] - top
            low, high = (MIN_CLEARANCE, MAX_CLEARANCE) if standalone and top else (0, 0)
            minimum = row["contentTop"]
            problems = []
            if not low <= extra <= high:
                problems.append(f"content added {extra}px beyond native inset, expected {low} to {high}px")
            if row["inset"] != [top, side, 21 if sideways else 34, side] or row["size"] != [w, h]:
                problems.append("viewport or reported inset differs from fixture")
            if row["look"] != look or row["scroll"] != [0, 0] or row["statusStyle"] != "black-translucent":
                problems.append("incorrect look, document scroll or status-bar style")
            for item in row["items"]:
                selector = item["selector"]
                if item.get("missing"):
                    problems.append(f"{selector} missing")
                    continue
                for left, start, right, end in [item["box"]] + item["text"]:
                    if left < side - 1 or start < minimum - 1 or right > w - side + 1 or end > h + 1:
                        problems.append(f"{selector} outside usable area at {left},{start},{right},{end}; minimum y {minimum}")
                if not item["hit"]:
                    problems.append(f"{selector} covered")
            anchor = row["items"][0].get("box")
            if value == 0:
                base = anchor
                if name in ("map warning", "Go To") and anchor and anchor[1] != (2 if sideways else 8):
                    problems.append("map top row moved at zero inset")
                if name in ("home", "Trip Plan", "Log book", "Settings", "Groups") and anchor and anchor[1] != 12:
                    problems.append("page top row moved at zero inset")
            elif anchor and base and name != "save spot form":
                shift = anchor[1] - base[1]
                if not sideways and not standalone and abs(shift - top) > 1:
                    problems.append(f"browser top row shifted {shift}px for {top}px inset")
            if name == "map warning":
                if row["clockStrip"] != top or row["map"] != [top, h]:
                    problems.append("map or status-bar strip stopped following the native inset")
            results.check(label, problems)
            capture = name == "map warning" or (look == "day" and name in SHOT_ROWS)
            if shots and capture and size == (390, 844) and standalone and not sideways and value == 59:
                path = shots / f"{look}-{name.replace(' ', '-').lower()}.png"
                await page.screenshot(path=path)
        await change_insets(0)

    try:
        await tour(page, measure)
        results.check(f"{look}/{w}x{h}/{'icon' if standalone else 'tab'}/page errors", errors)
    finally:
        await context.close()


async def check_spot_list(browser, origin, results, look):
    """Check both layouts of the import form, including a short viewport after resize."""
    context, page, cdp, errors = await open_phone(browser, origin, look, (320, 568), True)
    try:
        await page.locator("#mineAdd").evaluate("button => button.onclick()")
        for state in ("blank", "filled"):
            if state == "filled":
                rows = [f"Fixture {i} {33 + i * .015:.4f} -117.8193" for i in range(5)]
                await page.locator("#asText").fill("\n".join(rows), force=True)
                await page.locator("#addSpots.has").wait_for()
            for height in (568, 509, 400):
                await page.set_viewport_size({"width": 320, "height": height})
                for top in INSETS:
                    bottom = 34 if top else 0
                    await cdp.send("Emulation.setSafeAreaInsetsOverride",
                                   {"insets": {"top": top, "right": 0, "bottom": bottom, "left": 0}})
                    await page.evaluate("dispatchEvent(new Event('resize'))")
                    card = page.locator("#addSpots")
                    await card.evaluate("el => el.scrollTop = 0")
                    row = await page.evaluate(READ, ["#addSpots .lf-head", "#asClose"])
                    issues = []
                    if row["inset"] != [top, 0, bottom, 0] or row["size"] != [320, height]:
                        issues.append("incorrect test size or inset")
                    for item in row["items"]:
                        if item.get("missing") or not item["hit"] or item["box"][1] < row["contentTop"] - 1:
                            issues.append(f"{item['selector']} outside usable area or covered")
                    await card.evaluate("el => el.scrollTop = el.scrollHeight")
                    button = (await page.evaluate(READ, ["#asAdd"]))["items"][0]
                    if button.get("missing") or not button["hit"] or button["box"][3] > height - bottom + 1:
                        issues.append("Add button unreachable after scrolling")
                    results.check(f"{look}/320x{height}/icon/{top}/Add spots {state}", issues)
        results.check(f"{look}/Add spots/page errors", errors)
    finally:
        await context.close()


async def main(args, origin):
    results = Results()
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=args.chromium)
        try:
            if not args.smoke:
                for look in LOOKS:
                    await check_spot_list(browser, origin, results, look)
            if args.smoke:
                await check_phone(browser, origin, results, PHONES[-1], "day", False, True, (0, 59), args.shots)
            else:
                for look in LOOKS:
                    for size in PHONES:
                        for sideways in (False, True):
                            await check_phone(browser, origin, results, size, look, sideways, True, INSETS, args.shots)
                await check_phone(browser, origin, results, PHONES[-1], "day", False, False, INSETS, None)
        finally:
            await browser.close()
    print(f"{results.passed} passed, {results.failed} failed")
    return bool(results.failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=Path(__file__).resolve().parents[1] / "web")
    parser.add_argument("--chromium", help="Path to Chromium when the Playwright browser is unavailable")
    parser.add_argument("--shots", type=Path, help="Directory for 390-point, 2x portrait screenshots")
    parser.add_argument("--smoke", action="store_true")
    options = parser.parse_args()
    if options.shots:
        options.shots.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietServer, directory=options.web))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        raise SystemExit(asyncio.run(main(options, f"http://127.0.0.1:{server.server_port}/")))
    finally:
        server.shutdown()
