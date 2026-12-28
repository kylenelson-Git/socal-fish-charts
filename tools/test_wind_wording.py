"""Offline Trip Plan wind wording regression (run directly with Python and Playwright)."""

import argparse
import base64
import json
import math
import struct
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


APP = Path(__file__).resolve().parents[1]
ORIGIN = "https://trip-plan.test"
DAY = "2026-06-17"
HARBOR = {"n": "Toy Harbor", "lat": 35.0, "lon": -123.0, "tide": None, "z": []}
FIRST = "Toy First Spot"
NEAR = "Toy Alternative A"
OTHER = "Toy Alternative B"
BAY = "Toy Bay Spot"
FISH = "Whitefish"
WIND_LABEL = "If the wind comes up early:"
NO_WIND = "No wind alternative selected for this plan."
BAY_FIRST = "your first spot is already inside the bay, the most sheltered water in range."
BAY_SHELTER = "It’s inside the bay, out of the swell."
VIEWPORT = {"width": 390, "height": 844}
SCALE = 2

SHELL_ASSETS = frozenset({
    "index.html", "manifest.webmanifest",
    "app.css", "fish.css", "friends.css", "home.css", "logpage.css", "woodcut.css",
    "app.js", "boot.js", "depth.js", "fish.js", "friends.js", "home.js",
    "logpage.js", "native.js", "pages.js", "relief.js",
    "vendor/leaflet.css", "vendor/leaflet.js",
    "fonts/barlow-latin-500-normal.woff2", "fonts/barlow-latin-600-normal.woff2",
    "fonts/oswald-latin-600-normal.woff2", "fonts/oswald-latin-700-normal.woff2",
    "icons/tab-32.png", "icons/icon-192.png", "icons/apple-touch-icon.png",
    "icons/ui/alerts-96.webp", "icons/ui/bait-96.webp", "icons/ui/boat-96.webp",
    "icons/ui/camera-96.webp", "icons/ui/catch-96.webp", "icons/ui/chart-96.webp",
    "icons/ui/fishing-96.webp", "icons/ui/groups-96.webp", "icons/ui/hotbite-96.webp",
    "icons/ui/more-96.webp", "icons/ui/settings-96.webp", "icons/ui/sun-96.webp",
    "icons/ui/temps-96.webp", "icons/ui/tide-96.webp", "icons/ui/tripplan-96.webp",
    "icons/ui/water-96.webp", "icons/ui/wind-96.webp",
})

# Candidate A and B harbor distances, any bay ground, and expected wind selection/copy.
CASES = {
    "under-cutoff": (5.03, 5.50, None, None, NO_WIND),
    "over-cutoff": (5.01, 5.50, None, NEAR, "It’s 1 nm closer in."),
    "open-water-selected": (4.44, 5.50, None, NEAR, "It’s 2 nm closer in."),
    "open-water-farther": (6.60, 7.00, None, None, NO_WIND),
    "bay-alternative": (4.44, 5.50, "Halibut", BAY, BAY_SHELTER),
    "bay-first": (None, None, FISH, None, BAY_FIRST),
}


def point(nm, bearing):
    lat, lon, heading = map(math.radians, (HARBOR["lat"], HARBOR["lon"], bearing))
    distance = nm * 1852 / 6371000  # Leaflet's spherical Earth radius in meters.
    dest_lat = math.asin(math.sin(lat) * math.cos(distance)
                         + math.cos(lat) * math.sin(distance) * math.cos(heading))
    dest_lon = lon + math.atan2(math.sin(heading) * math.sin(distance) * math.cos(lat),
                                math.cos(distance) - math.sin(lat) * math.sin(dest_lat))
    return {"lat": math.degrees(dest_lat), "lon": math.degrees(dest_lon)}


def fixture(a_nm, b_nm, bay_fish):
    known = []
    if a_nm is not None:
        for name, nm, bearing in ((FIRST, 6.02, 270), (NEAR, a_nm, 230), (OTHER, b_nm, 310)):
            known.append({"n": name, **point(nm, bearing), "r": 0.5, "conf": "confirmed",
                          "for": {HARBOR["n"]: [FISH]}})
    grounds = []
    if bay_fish:
        grounds.append({"n": BAY, **point(7, 210), "k": "bay", "note": "reef",
                        "fish": [bay_fish]})

    # A flat 9×9 grid with constant 61°F water and 30 m depth.
    temp = base64.b64encode(bytes([60]) * 81).decode("ascii")
    depth = base64.b64encode(struct.pack("<h", 30) * 81).decode("ascii")
    return {
        "data/spots.json": {"ports": [HARBOR], "spots": []},
        "data/grounds.json": {"known": known, "grounds": grounds},
        "data/app.json": {
            "built": f"{DAY}T12:00Z",
            "grid": {"lat0": 34.6, "lon0": -123.4, "res": 0.1, "nx": 9, "ny": 9},
            "temp": f"t8:{temp}", "depth": f"i16:{depth}", "rings": [],
            "land": [[-122.995, 34.6], [-122.6, 34.6], [-122.6, 35.4], [-122.995, 35.4]],
            "range": [60, 62], "brk": [], "iso": [], "contFm": [], "buoys": [],
            "days": [DAY], "sdays": [],
            "headline": {"h1": "Toy chart", "lede": "", "buoyEnd": "No buoy readings"},
            "stats": {"src": "blend", "blendDay": DAY},
        },
    }


def capture(page, anchor, path):
    anchor.evaluate("(el) => el.scrollIntoView({block: 'start', behavior: 'instant'})")
    page.evaluate("document.fonts.ready.then(() => true)")
    png = page.screenshot(path=str(path), animations="disabled", scale="device")
    assert struct.unpack(">II", png[16:24]) == (780, 1688)


def isolate_web_sockets(context, traffic):
    def discard_message(_message):
        traffic["webSocketMessagesDropped"] += 1

    def intercept_socket(socket):
        # Let Playwright finish opening the local mock without connecting to a server.
        traffic["webSocketsIntercepted"] += 1
        socket.on_message(discard_message)

    context.route_web_socket("**/*", intercept_socket)


def run_case(browser, key, spec, proof_dir):
    a_nm, b_nm, bay_fish, wind_name, expected_copy = spec
    data = fixture(a_nm, b_nm, bay_fish)
    traffic = Counter()

    def deliver(route):
        request = route.request
        url = urlsplit(request.url)
        if f"{url.scheme}://{url.netloc}" == ORIGIN and request.method == "GET":
            path = "index.html" if url.path == "/" else url.path.removeprefix("/")
            if path in data:
                traffic["fixture"] += 1
                return route.fulfill(json=data[path])
            if path in SHELL_ASSETS:
                traffic["shell"] += 1
                return route.fulfill(path=str(APP / "web" / path))
        traffic["aborted"] += 1
        return route.abort()

    context = browser.new_context(offline=True, service_workers="block", viewport=VIEWPORT,
                                  device_scale_factor=SCALE, has_touch=True, is_mobile=True,
                                  accept_downloads=False, timezone_id="America/Los_Angeles")
    try:
        context.route("**/*", deliver)
        isolate_web_sockets(context, traffic)
        context.add_init_script("localStorage.setItem('sfc.test', '1')")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(10000)
        page.clock.set_fixed_time(f"{DAY}T15:00:00Z")
        response = page.goto(ORIGIN + "/", wait_until="domcontentloaded")
        assert response.status == 200
        page.locator('body[data-ready="1"]').wait_for()
        assert page.evaluate("!navigator.onLine && devicePixelRatio === 2")
        page.locator("#portList").get_by_role("button", name=HARBOR["n"], exact=True).click()
        page.locator('#tiles [data-go="plan"]').click()
        page.get_by_role("button", name="Trip plan", exact=True).click()
        page.locator("#planDays").get_by_role("button", name="Today", exact=True).click()
        page.locator("#planFish").select_option(FISH)
        page.locator("#planGo").click()

        plan = page.locator("#planOut")
        where = plan.locator(".planplace")
        where.first.wait_for()
        change = plan.locator('details[data-row="change"]')
        change.locator("summary").press("Enter")
        wind = change.locator(".planbk > li").filter(has_text=WIND_LABEL)
        wind.wait_for()
        wind_text = " ".join(wind.inner_text().split())
        result = page.evaluate("""() => {
            const plan = sfcT.plan.last();
            const [first, candidate] = plan.spots;
            return {
                harbor: plan.departure,
                fish: plan.pick,
                spots: plan.spots.map(({n, nm, inBay}) => ({name: n, nm, inBay})),
                fromFirstNm: candidate ? sfcT.map.distance(
                    [first.lat, first.lon], [candidate.lat, candidate.lon]) / 1852 : null,
                backups: Object.fromEntries(plan.backups.map(({k, n}) => [k, n])),
            };
        }""")
        assert not errors, errors
        assert result["harbor"] == HARBOR["n"] and result["fish"] == FISH, result
        assert result["backups"]["wind"] == wind_name, result
        wind_buttons = wind.get_by_role("button").all_text_contents()
        assert wind_buttons == ([wind_name] if wind_name else []), wind_text

        where_text = where.all_inner_texts()
        if a_nm is None:
            assert [spot["name"] for spot in result["spots"]] == [BAY], result
            assert result["spots"][0]["inBay"], result
        else:
            assert [spot["name"] for spot in result["spots"]] == [FIRST, NEAR, OTHER], result
            assert not any(spot["inBay"] for spot in result["spots"]), result
            for spot, label, nm in zip(result["spots"], where_text, (6.02, a_nm, b_nm)):
                assert math.isclose(spot["nm"], nm, abs_tol=1e-8), result
                assert f'{spot["name"]} {nm:.1f} nm' in " ".join(label.split()), label
            result["closerNm"] = result["spots"][0]["nm"] - result["spots"][1]["nm"]
            assert result["fromFirstNm"] >= 1.5, result
            if key == "under-cutoff":
                assert math.isclose(result["closerNm"], 0.99, abs_tol=1e-8), result
                assert result["backups"]["bite"] == NEAR and result["backups"]["water"] == OTHER
                assert change.locator('[data-plan-bk="bite"]').inner_text() == NEAR
                assert change.locator('[data-plan-bk="water"]').inner_text() == OTHER
            if key == "over-cutoff":
                assert math.isclose(result["closerNm"], 1.01, abs_tol=1e-8), result

        if proof_dir:
            if key in ("under-cutoff", "over-cutoff"):
                capture(page, plan.get_by_role("heading", name="Where", exact=True),
                        proof_dir / f"{key}-where.png")
            capture(page, change, proof_dir / f"{key}-wind.png")
        result.update(where=where_text, wind=wind_text, expectedWindCopy=expected_copy,
                      traffic=dict(traffic))
        return result
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser-executable", type=Path, help="Local Chromium-family executable")
    parser.add_argument("--proof-dir", type=Path, help="Optional output directory outside the checkout")
    args = parser.parse_known_args()[0]   # (the gate passes its server's address, not used here)
    proof_dir = args.proof_dir.resolve() if args.proof_dir else None
    if proof_dir:
        if proof_dir.is_relative_to(APP):
            parser.error("--proof-dir must be outside the checkout")
        proof_dir.mkdir(parents=True, exist_ok=True)

    results = {}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=args.browser_executable, headless=True,
            args=["--disable-background-networking", "--disable-component-update",
                  "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND",
                  "--proxy-server=http://127.0.0.1:9", "--proxy-bypass-list=<-loopback>",
                  "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"],
        )
        try:
            for key, spec in CASES.items():
                result = run_case(browser, key, spec, proof_dir)
                expected = result["expectedWindCopy"]
                wind = result["wind"]
                passed = wind == f"{WIND_LABEL} {expected}" if spec[3] is None else wind.endswith(expected)
                result["passed"] = passed
                results[key] = result
                print(f"{'PASS' if passed else 'FAIL'} {key}: {wind}", flush=True)
                if not passed:
                    print(f"  Expected: {expected}", flush=True)
        finally:
            browser.close()

    if proof_dir:
        proof = {"viewport": VIEWPORT, "deviceScaleFactor": SCALE, "cases": results}
        (proof_dir / "results.json").write_text(
            json.dumps(proof, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    passed = sum(result["passed"] for result in results.values())
    print(f"{passed}/{len(CASES)} browser cases passed.")
    return int(passed != len(CASES))


if __name__ == "__main__":
    raise SystemExit(main())
