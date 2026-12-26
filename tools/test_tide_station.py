"""Check harbor tide stations with an invented chart and tide predictions.

Run with python3 tools/test_tide_station.py [web directory].
Requires Playwright and Chromium. All browser requests are fulfilled locally or aborted.
"""

import asyncio
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright

WEB = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://app.test"
NOW = datetime(2026, 6, 12, 19, tzinfo=timezone.utc)
DAY = "2026-06-12"
CACHE_DAY = "20260611"
CHART = {
    "built": NOW.isoformat(),
    "grid": {"lat0": 30, "lon0": -121, "res": 5, "nx": 2, "ny": 2},
    "temp": "t8:ZmZmZg==",
    "depth": "q8:CAgICA==",
    "days": ["Jun 12"],
    "sdays": [],
    "land": [],
    "rings": [],
    "range": [60, 75],
    "contFm": [],
    "buoys": [],
    "stats": {},
    "headline": {"h1": "Test chart", "lede": "", "buoyEnd": "Fri Jun 12, noon PST"},
}
DISTANCE = re.compile(r"(\d+(?:\.\d+)?) nm")
OLD_TIDE = [{"t": f"{DAY} 13:13", "v": 3.2, "h": True}]
KINDS = (
    ("Ventura", "Port Hueneme", "9411065", 6.64),
    ("Long Beach", "Los Angeles Outer Harbor", "9410660", 5.21),
    ("Oceanside Harbor", "San Clemente", "TWC0419", 16.53),
    ("Dana Point Harbor", "San Clemente", "TWC0419", None),
    ("Channel Islands Harbor", "Port Hueneme", "9411065", None),
    ("Threshold Harbor", "San Clemente", "TWC0419", None),
    ("Beyond Threshold Harbor", "San Clemente", "TWC0419", 5.01),
)


def predictions(station):
    noon_high = ("14:24", "6.4") if station == "9410738" else ("13:13", "3.2")
    return {"predictions": [
        {"t": f"{DAY} {time}", "type": kind, "v": height}
        for time, kind, height in [
            ("08:00", "L", "0.6"),
            (noon_high[0], "H", noon_high[1]),
            ("20:10", "L", "0.3"),
        ]
    ]}


async def main():
    ports = json.loads((WEB / "data/spots.json").read_text())["ports"]
    redondo = next(i for i, port in enumerate(ports) if port["n"] == "Redondo Beach")
    for name, distance in (("Threshold Harbor", 5), ("Beyond Threshold Harbor", 5.01)):
        ports.append({
            "n": name,
            "lat": 33.4167 + math.degrees(distance * 1852 / 6371000),
            "lon": -117.6167,
            "tide": ["TWC0419", "San Clemente"],
        })

    failures = []
    passed = 0

    def check(name, condition, actual=""):
        nonlocal passed
        if condition:
            passed += 1
            print(f"PASS {name}")
        else:
            failures.append(name)
            print(f"FAIL {name} ({actual})")

    async with async_playwright() as playwright:
        launch = {}
        if os.getenv("CHROMIUM_PATH"):
            launch["executable_path"] = os.environ["CHROMIUM_PATH"]
        browser = await playwright.chromium.launch(**launch)
        context = await browser.new_context(
            viewport={"width": 320, "height": 700},
            is_mobile=True,
            has_touch=True,
            service_workers="block",
        )
        requests = []
        has_signal = False

        async def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname == "api.tidesandcurrents.noaa.gov":
                query = parse_qs(url.query)
                if query.get("time_zone") == ["lst_ldt"]:
                    station = query["station"][0]
                    requests.append(station)
                    if has_signal:
                        await route.fulfill(
                            json=predictions(station), headers={"Access-Control-Allow-Origin": "*"}
                        )
                        return
            if url.hostname == "app.test":
                if url.path == "/data/app.json":
                    await route.fulfill(json=CHART)
                    return
                if url.path == "/data/spots.json":
                    await route.fulfill(json={"spots": [], "ports": ports})
                    return
                asset = (WEB / url.path.lstrip("/")).resolve()
                if asset.is_relative_to(WEB) and asset.is_file():
                    await route.fulfill(path=asset)
                    return
            await route.abort()

        await context.route("**/*", serve)
        state = {
            "test": 1,
            "ver": "0.37.0",
            "state": {"port": redondo},
            "homePortName": "Redondo Beach",
            "portSet": 1,
            f"tide.9410660.{CACHE_DAY}": OLD_TIDE,
            f"tg.9410660.{CACHE_DAY}": [[int(NOW.timestamp() * 1000) + 3_780_000, 3.2, 1]],
        }
        for key, value in state.items():
            await context.add_init_script(
                f"localStorage.setItem({json.dumps('sfc.' + key)}, {json.dumps(json.dumps(value))});"
            )
        await context.add_init_script(
            "Object.defineProperty(navigator, 'onLine', {configurable: true, get: () => false})"
        )
        page = await context.new_page()
        page.set_default_timeout(10000)
        await page.clock.set_fixed_time(NOW)
        await page.goto(f"{ORIGIN}/index.html", wait_until="domcontentloaded")
        await page.wait_for_selector("body[data-ready='1']", timeout=10000)
        await page.locator('#tiles [data-go="plan"]').click()
        await page.locator('#hch-tides').click()
        note = page.locator("#tideNote")
        tide_list = page.locator("#tideList")

        async def wait_for_tides():
            await page.wait_for_function(
                "() => !/Loading NOAA/.test(document.querySelector('#tideNote').textContent)"
            )
            return await note.inner_text(), await tide_list.inner_text()

        text, times = await wait_for_tides()
        check(
            "offline Redondo leaves Los Angeles predictions off the screen",
            "aren’t saved on this phone" in text and not times
            and await page.locator("#tideChart svg").count() == 0,
            (text, times),
        )
        check("Redondo requests King Harbor", requests == ["9410738"], requests)

        async def select_port(name):
            await page.locator("#port2").select_option(label=name)
            return await wait_for_tides()

        text, times = await select_port("San Pedro")
        check(
            "Los Angeles cache is still valid for San Pedro",
            "Saved · NOAA tide predictions for Los Angeles Outer Harbor (station 9410660)" in text
            and "3.2 ft · 1:13 PM" in times and not DISTANCE.search(text),
            (text, times),
        )

        has_signal = True
        await page.evaluate(
            "Object.defineProperty(navigator, 'onLine', {configurable: true, get: () => true})"
        )
        text, times = await select_port("Redondo Beach")
        check(
            "fresh predictions and the King Harbor label agree",
            "King Harbor (station 9410738)" in text and not DISTANCE.search(text)
            and "6.4 ft · 2:24 PM" in times and "1:13 PM" not in times
            and requests[-1:] == ["9410738"],
            (text, times, requests),
        )

        has_signal = False
        await select_port("San Pedro")
        text, times = await select_port("Redondo Beach")
        check(
            "Redondo can return to its own saved predictions",
            "Saved · NOAA tide predictions for King Harbor" in text and "6.4 ft · 2:24 PM" in times,
            (text, times),
        )
        has_signal = True

        # Pin the exact cutoff for this fixture instead of relying on floating-point coordinates
        # to round to exactly five nautical miles in the chart library.
        await page.evaluate("""lat => {
            const map = sfcT.map, distance = map.distance.bind(map);
            map.distance = (a, b) => [L.latLng(a), L.latLng(b)].some(p => p.lat === lat)
                ? 5 * 1852 : distance(a, b);
        }""", ports[-2]["lat"])

        for name, station_name, station_id, distance in KINDS:
            text, times = await select_port(name)
            found = DISTANCE.search(text)
            correct_distance = (
                found is None if distance is None
                else found is not None and abs(float(found.group(1)) - distance) < 0.02
            )
            check(
                f"{name} shows its mapped station and the applicable distance",
                station_name in text and f"station {station_id}" in text and correct_distance
                and "3.2 ft · 1:13 PM" in times,
                (text, times),
            )

        for name in ("Oceanside Harbor", "Long Beach"):
            await select_port(name)
            layout = await note.evaluate("""async note => {
                await document.fonts.ready;
                note.scrollIntoView({block: 'center', behavior: 'instant'});
                const box = note.closest('.tidebox');
                const bounds = box.getBoundingClientRect(), limit = document.documentElement.clientWidth;
                const range = document.createRange();
                range.selectNodeContents(note);
                const rects = [...range.getClientRects()];
                const fits = r => r.left >= Math.max(0, bounds.left) && r.right <= Math.min(limit, bounds.right);
                const elements = [...box.querySelectorAll('#tideChart svg, #tideList li, #sunFacts dd')];
                return {width: limit, lines: rects.length, textFits: rects.every(r =>
                    fits(r) && r.top >= 0 && r.bottom <= innerHeight),
                    noteFits: note.scrollWidth <= note.clientWidth && note.scrollHeight <= note.clientHeight,
                    boxFits: box.scrollWidth <= box.clientWidth,
                    chart: !!box.querySelector('#tideChart svg'),
                    entries: box.querySelectorAll('#tideList li').length,
                    elementsFit: elements.every(el => fits(el.getBoundingClientRect()))};
            }""")
            check(
                f"{name} distance, chart and tide times fit at 320 pixels",
                layout["width"] == 320 and layout["lines"] > 1 and layout["textFits"]
                and layout["noteFits"] and layout["boxFits"] and layout["chart"]
                and layout["entries"] > 0 and layout["elementsFit"],
                layout,
            )
        await browser.close()

    print(f"{passed} passed, {len(failures)} failed")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
