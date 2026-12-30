"""Exercise the saved forecast in Today's Wind and seas card with Chromium offline.

Run python -B tools/test_forecast_interval.py [--screenshot] with Playwright and
Chromium already installed.
"""

import argparse
import json
import mimetypes
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


APP = Path(__file__).resolve().parents[1]
ORIGIN = "https://forecast.test"
PACIFIC = timezone(timedelta(hours=-7))
OPEN = datetime(2027, 4, 30, 22, 48, tzinfo=PACIFIC)
PEAK = datetime(2027, 5, 1, tzinfo=PACIFIC)
HOUR = timedelta(hours=1)
MS = timedelta(milliseconds=1)
PORT = {"n": "Example Harbor", "lat": 33, "lon": -118, "out": 0}
CACHE_KEY = "sfc.fc.33.05,-118"
FIELDS = ("wind", "gust", "dir", "wave", "per")
FACTORS = (1.852, 1.852, 1, 1 / 3.28084, 1)
CHART = {
    "built": OPEN.isoformat(), "days": ["Apr 30"], "sdays": [],
    "grid": {"lat0": 32, "lon0": -119, "res": 1, "nx": 3, "ny": 3},
    "temp": "t8:" + "Pz8/" * 3, "depth": "q8:" + "Pz8/" * 3,
    "land": [], "rings": [], "brk": [], "contFm": [], "range": [60, 64],
    "buoys": [], "stats": {},
    "headline": {"h1": "Example chart", "lede": "", "buoyEnd": "Apr 30"},
}
COLUMNS = """() => [...document.querySelectorAll('#fcStrip .fc:not(.keycol)')]
    .map(col => ['fd', 'ft', 'fw', 'fg', 'fv', 'fp'].map(k =>
        col.querySelector('.' + k).textContent.trim()))"""


def ms(t):
    return round(t.timestamp() * 1000)


def forecast(*intervals, saved=OPEN, issued=OPEN, grid=False):
    data = {"at": ms(saved), "updated": issued.isoformat(), **{key: [] for key in FIELDS}}
    if grid:
        data.update(src="grid", made=ms(issued))
    for start, end, values in intervals:
        for key, factor, value in zip(FIELDS, FACTORS, values):
            data[key].append([ms(start), ms(end) - ms(start), None if value is None else value * factor])
    return data


def serve(route, grid):
    url = urlsplit(route.request.url)
    if f"{url.scheme}://{url.netloc}" == ORIGIN:
        if url.path == "/data/app.json":
            return route.fulfill(json=CHART)
        if url.path == "/data/spots.json":
            return route.fulfill(json={"ports": [{**PORT, "mx": grid}], "spots": []})
        if re.fullmatch(r"/(?:[\w-]+/)*[\w.-]+\.(?:html|js|css|woff2?|svg|png|ico)", url.path):
            file = APP / "web" / url.path[1:]
            if url.path != "/sw.js" and not url.path.startswith(("/data/", "/tiles/")) and file.is_file():
                return route.fulfill(path=file, content_type=mimetypes.guess_type(file)[0])
    return route.abort()


def open_card(browser, at, data):
    context = browser.new_context(
        offline=True, service_workers="block", is_mobile=True, has_touch=True,
        viewport={"width": 390, "height": 844}, device_scale_factor=2,
        timezone_id="America/New_York", reduced_motion="reduce",
    )
    context.route("**/*", lambda route: serve(route, data.get("src") == "grid"))
    storage = {
        CACHE_KEY: json.dumps(data),
        "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.test": "1",
        "sfc.state": json.dumps({"port": 0, "screen": "day"}),
    }
    context.add_init_script(f"for (const [k,v] of Object.entries({json.dumps(storage)})) localStorage.setItem(k,v);")
    page = context.new_page()
    page.set_default_timeout(6000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.set_fixed_time(at)
    page.goto(ORIGIN + "/index.html#plan", wait_until="domcontentloaded")
    page.locator("body[data-ready='1']").wait_for(state="attached")
    page.locator('[data-card="wind"] .hcbtn').click()
    page.wait_for_function(
        "() => document.querySelector('#fcBox').checkVisibility() && "
        "/forecast for 3 nm off/i.test(document.querySelector('#fcNote').textContent)"
    )
    return context, page, errors


def main(screenshot):
    results = []

    def check(name, ok, actual=None):
        results.append(bool(ok))
        print(f"PASS {name}" if ok else f"FAIL {name}: {actual!r}", flush=True)

    low = (8, 12, 290, 2.1, 14)
    peak = (19, 27, 290, 6.5, 6)
    tail = (16, 23, 290, 4.2, 9)
    empty = (None,) * 5
    past = (OPEN, PEAK, low)
    burst = (PEAK, PEAK + 2 * HOUR, peak)
    later = (PEAK + 2 * HOUR, PEAK + 3 * HOUR, low)
    last = (PEAK + 3 * HOUR, PEAK + 6 * HOUR, tail)
    full = forecast(past, burst, later, last)
    ended = "forecast saved on this phone has ended"
    now_line = re.compile(r"^Now\s*\(forecast\).*", re.MULTILINE | re.IGNORECASE)
    zero_wind = re.compile(r"\b0 kn\b")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--disable-background-networking"])

        def read(at, data, verify, proof=False):
            context, page, errors = open_card(browser, at, data)
            try:
                note = page.locator("#fcNote").inner_text()
                cols = page.evaluate(COLUMNS)
                verify(cols, note)
                check(f"{at.isoformat()} opens without page errors", not errors, errors)
                if proof:
                    isolated = page.evaluate("""async () => [
                        innerWidth, innerHeight, devicePixelRatio, navigator.onLine,
                        !!navigator.serviceWorker.controller, (await navigator.serviceWorker.getRegistrations()).length
                    ]""")
                    check("offline phone viewport and service worker isolation", isolated == [390, 844, 2, False, False, 0], isolated)
                    if screenshot and all(results):
                        page.locator("#toast").wait_for(state="hidden", timeout=15000)
                        page.locator('[data-card="wind"]').evaluate("card => card.scrollIntoView({block: 'start'})")
                        page.evaluate("document.fonts.ready")
                        png = page.screenshot(path=APP.parent / "proof" / "forecast-interval.png")
                        size = tuple(int.from_bytes(png[i:i + 4], "big") for i in (16, 20))
                        check("phone screenshot is 780 by 1688 pixels", size == (780, 1688), size)
            finally:
                context.close()

        def has_now(note, value):
            line = now_line.search(note)
            return line is not None and value in line[0]

        def peak_case(cols, note):
            check("midnight peak leaves scheduled columns in order and unchanged", cols == [
                ["Fri", "11p", "8", "g12", "2′", "14s"],
                ["Sat", "2a", "8", "g12", "2′", "14s"],
                ["", "5a", "16", "g23", "4′", "9s"],
            ], cols)
            check("active values are shown between scheduled samples", has_now(note, "8 kn"), note)
            check("midnight interval shows Pacific range and its own readings", re.search(
                r"Sat.*12:00 AM.*2:00 AM.*19 kn.*27 kn.*7 ft.*6 s", note
            ), note)
            check("nearby intervals do not change saved Weather Service credit", "NWS forecast for 3 nm off Example Harbor" in note, note)

        read(OPEN, full, peak_case, proof=True)
        read(PEAK, full, lambda _, note: check("peak starts at midnight", has_now(note, "19 kn"), note))
        read(PEAK + 2 * HOUR - MS, full, lambda _, note: check("peak still active one millisecond before 2 AM", has_now(note, "19 kn"), note))

        def sample_case(cols, note):
            check("exact 2 AM sample uses the next interval once", cols[0][:3] == ["Sat", "2a", "8"] and not now_line.search(note) and "19 kn" not in note, (cols, note))

        read(PEAK + 2 * HOUR, full, sample_case)
        read(OPEN, forecast(past, last), lambda cols, note: check(
            "first Saturday column keeps its day across a gap", [col[:2] for col in cols] == [["Fri", "11p"], ["Sat", "5a"]], cols
        ))
        read(PEAK + HOUR, forecast(past, last), lambda cols, note: check(
            "gap has no current reading and keeps later scheduled values",
            cols[0][:3] == ["Sat", "5a", "16"] and not now_line.search(note) and ended not in note, (cols, note)
        ))

        tail_only = forecast(last, (PEAK + 6 * HOUR, PEAK + 10 * HOUR, empty))
        read(PEAK + 5 * HOUR, tail_only, lambda cols, note: check(
            "exact 5 AM scheduled sample shows the tail", cols[0][:3] == ["Sat", "5a", "16"] and not now_line.search(note), (cols, note)
        ))
        for at in (PEAK + 5 * HOUR + MS, PEAK + 5 * HOUR + timedelta(minutes=45), PEAK + 6 * HOUR - MS):
            read(at, tail_only, lambda cols, note: check(
                f"{at.time()} tail is active even with an empty scheduled strip",
                not cols and has_now(note, "16 kn") and ended not in note, (cols, note)
            ))
        for at in (PEAK + 6 * HOUR, PEAK + 6 * HOUR + MS):
            read(at, tail_only, lambda cols, note: check(
                f"{at.time()} tail has ended and nulls do not extend it",
                not cols and ended in note and not now_line.search(note), (cols, note)
            ))

        start = PEAK + 6 * HOUR + timedelta(minutes=15)
        end = start + timedelta(minutes=55)
        seas_only = forecast((start, end, (None, None, None, 5.1, 8)))
        read(PEAK + 5.5 * HOUR, seas_only, lambda cols, note: check(
            "future-only interval with no column is shown without current wind or false expiry",
            not cols and not now_line.search(note) and ended not in note and "No saved forecast for now" in note
            and re.search(r"Sat.*6:15 AM.*7:10 AM.*5 ft.*8 s", note) and not zero_wind.search(note), (cols, note)
        ))
        read(start, seas_only, lambda _, note: check(
            "seas-only interval is active at its start, with no invented wind",
            has_now(note, "5 ft") and has_now(note, "8 s") and not has_now(note, "kn"), note
        ))

        wind_only = forecast((start, end, (0, None, None, None, None)))
        read(start, wind_only, lambda _, note: check(
            "explicit zero wind is shown without invented seas or gusts",
            has_now(note, "0 kn") and not has_now(note, "ft") and not has_now(note, "gust"), note
        ))
        staggered = forecast((OPEN, PEAK + 5.5 * HOUR, low))
        staggered["gust"] = [[ms(PEAK), 2 * 3600000, 32 * 1.852]]
        staggered["per"] = [[ms(PEAK + HOUR), 3600000, 6]]
        read(OPEN, staggered, lambda cols, note: check(
            "independent gust and period changes use their own boundaries",
            [col[3] for col in cols] == [""] * 3
            and re.search(r"Sat.*12:00 AM.*1:00 AM.*32 kn.*2 ft(?!.*6 s)", note)
            and re.search(r"Sat.*1:00 AM.*2:00 AM.*32 kn.*2 ft.*6 s", note), (cols, note)
        ))
        read(start, forecast((start, end, empty)), lambda cols, note: check(
            "null-only forecast contains no current or future readings",
            not cols and not now_line.search(note) and not zero_wind.search(note) and ended not in note, (cols, note)
        ))

        handoff = forecast(last, (PEAK + 6 * HOUR, PEAK + 8 * HOUR, peak), (PEAK + 8 * HOUR, PEAK + 11 * HOUR, low))
        context, page, errors = open_card(browser, PEAK + 5.75 * HOUR, handoff)
        try:
            page.evaluate("sfcT.layers.tick()")
            check("open card shows tail before 6 AM", has_now(page.locator("#fcNote").inner_text(), "16 kn"))
            page.clock.set_fixed_time(PEAK + 6 * HOUR)
            page.evaluate("sfcT.layers.tick()")
            note = page.locator("#fcNote").inner_text()
            cols = page.evaluate(COLUMNS)
            check("open card switches at 6 AM while the scheduled strip begins at 8 AM",
                  has_now(note, "19 kn") and cols[0][:3] == ["Sat", "8a", "8"], (cols, note))
            check("no page errors during the handoff", not errors, errors)
        finally:
            context.close()

        winter = timezone(timedelta(hours=-8))
        fri = datetime(2026, 12, 11, 13, tzinfo=winter) + MS
        sun = datetime(2026, 12, 13, 9, 10, tzinfo=winter)
        for at, first, speed in ((fri, ["Fri", "4p", "6"], 6), (sun, ["Sun", "10a", "28"], 28)):
            steady = forecast((at - HOUR, at + 50 * HOUR, (speed, None, None, None, None)), saved=at, issued=at)
            read(at, steady, lambda cols, note: check(
                "continuous winter forecast keeps the regular three-hour columns",
                len(cols) == 16 and cols[0][:3] == first and cols[1][0] == ""
                and all(col[2] == str(speed) for col in cols), cols
            ))

        # The existing strip can show saved values while the existing freshness
        # rules prevent presenting that forecast as current.
        for saved, issued in ((OPEN - 12 * HOUR, OPEN - 13 * HOUR), (OPEN, OPEN - 19 * HOUR), (OPEN, OPEN + 2 * HOUR)):
            old = forecast(past, burst, later, last, saved=saved, issued=issued)

            def age_case(cols, note):
                check("aged or unknown forecast keeps timed columns without a Now label",
                      cols[0][:3] == ["Fri", "11p", "8"] and not now_line.search(note)
                      and "This forecast is" in note and ended not in note, (cols, note))

            read(OPEN, old, age_case)

        grid = forecast(past, burst, later, last, grid=True)
        read(OPEN, grid, lambda cols, note: check(
            "saved wind-map detail retains its sources and scheduled values",
            cols[0][:3] == ["Fri", "11p", "8"] and "National Hurricane Center" in note
            and "WaveWatch III" in note, (cols, note)
        ))
        minute = timedelta(minutes=1)
        ten = PEAK + 10 * HOUR
        opened = ten + 4 * minute
        brief = forecast(
            (ten, ten + 10 * minute, (9, None, 270, 2, 9)),
            (ten + 10 * minute, ten + 20 * minute, (31, 41, None, 7, 5)),
            (ten + 40 * minute, ten + 50 * HOUR, (15, None, None, 4, None)),
            saved=opened, issued=opened,
        )

        def advance(page, at, wake=False):
            page.clock.set_fixed_time(at)
            if wake:
                page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            else:
                page.evaluate("sfcT.layers.tick()")
            return page.locator("#fcNote").inner_text()

        for wake in (False, True):
            context, page, errors = open_card(browser, opened, brief)
            try:
                note = advance(page, opened)
                check("initial interval ends at 10:10", has_now(note, "9 kn") and has_now(note, "10:10 AM"), note)
                requests = []
                page.on("request", lambda req: requests.append(urlsplit(req.url).path))
                strip = page.locator("#fcStrip")
                strip.evaluate("el => el.scrollLeft = 130")
                before = page.evaluate(COLUMNS)
                note = advance(page, ten + 12 * minute, wake)
                event = "visibility return" if wake else "clock tick"
                check(f"10:12 {event} shows only the new interval as current",
                      has_now(note, "31 kn") and has_now(note, "10:20 AM") and "9 kn" not in note, note)
                if not wake:
                    note = advance(page, ten + 21 * minute)
                    check("10:21 gap clears current conditions without ending the forecast",
                          not now_line.search(note) and "No saved forecast for now" in note and ended not in note, note)
                    note = advance(page, ten + 40 * minute)
                    check("the first instant after a gap shows the next interval", has_now(note, "15 kn"), note)
                    page.evaluate("new Promise(done => setTimeout(done, 500))")   # Home draws the card once more a moment after a tick; on a slow machine that came after the marks below
                    page.evaluate("""() => {
                        window.forecastNote = document.querySelector('#fcNote').firstChild;
                        window.forecastColumn = document.querySelector('#fcStrip .fc:not(.keycol)');
                    }""")
                    advance(page, ten + 41 * minute)
                    check("a tick inside the same interval keeps the existing display", page.evaluate("""() =>
                        window.forecastNote.isConnected && window.forecastColumn.isConnected"""))
                check(f"{event} keeps the scheduled samples and horizontal position",
                      before == page.evaluate(COLUMNS) and strip.evaluate("el => el.scrollLeft") == 130)
                check(f"{event} needs no forecast requests",
                      not any(path.startswith(("/points/", "/gridpoints/", "/zones/coastal/")) for path in requests), requests)
                check(f"no page errors on {event}", not errors, errors)
            finally:
                context.close()

        cutoff = ten + 7 * minute
        for hours, saved, issued in (
            (18, opened, cutoff - 18 * HOUR),
            (12, cutoff - 12 * HOUR, cutoff - 12 * HOUR),
        ):
            aged = forecast((ten, ten + 6 * HOUR, low), saved=saved, issued=issued)
            context, page, errors = open_card(browser, opened, aged)
            try:
                before = advance(page, cutoff - MS)
                exact = advance(page, cutoff)
                after = advance(page, cutoff + MS)
                check(f"current forecast respects the exact {hours}-hour boundary",
                      has_now(before, "8 kn") and has_now(exact, "8 kn") == (hours == 18), (before, exact))
                check(f"past {hours} hours only timed columns remain with age disclosed",
                      not now_line.search(after) and f"{hours} hours old" in after
                      and page.evaluate(COLUMNS)[0][:3] == ["Sat", "11a", "8"], after)
                check(f"no errors at {hours} hours", not errors, errors)
            finally:
                context.close()

        gust = (None, 38, None, None, None)
        gust_tail = forecast((ten - HOUR, ten, low), (ten, ten + 15 * minute, gust), saved=ten, issued=ten)
        read(opened, gust_tail, lambda cols, note: check(
            "a current gust outlasts the wind and seas without borrowing their values",
            not cols and has_now(note, "gusts 38 kn") and not has_now(note, "ft")
            and not has_now(note, "from") and now_line.search(note)[0].count("kn") == 1 and ended not in note, note
        ))
        read(opened, forecast((ten + 15 * minute, ten + 25 * minute, gust), saved=ten, issued=ten),
             lambda cols, note: check("future gust between samples is timed without wind or waves",
                                     not cols and not now_line.search(note) and ended not in note
                                     and re.search(r"10:15 AM.*10:25 AM.*gusts 38 kn", note), note))
        read(opened, forecast((ten, ten + HOUR, (12, None, None, None, 8)), saved=ten, issued=ten),
             lambda _, note: check("period without wave height is labeled",
                                   has_now(note, "12 kn") and has_now(note, "period 8 s") and not has_now(note, "ft"), note))

        slot = ten + HOUR
        gust_slot = forecast((slot, slot + 15 * minute, gust), saved=opened, issued=opened)
        context, page, errors = open_card(browser, slot, gust_slot)
        try:
            exact = advance(page, slot)
            cols = page.evaluate(COLUMNS)
            check("exact scheduled gust has no invented wind, waves or duplicate Now",
                  cols == [["Sat", "11a", "–", "g38", "–", ""]] and not now_line.search(exact), (cols, exact))
            note = advance(page, slot + MS)
            check("just past the sample the gust moves to Now",
                  not page.evaluate(COLUMNS) and has_now(note, "gusts 38 kn") and ended not in note, note)
            note = advance(page, slot + 15 * minute)
            check("gust ends exactly at its own boundary", ended in note and not now_line.search(note), note)
            check("no errors as the gust ends", not errors, errors)
        finally:
            context.close()
        browser.close()

    passed = sum(results)
    print(f"{passed} passed, {len(results) - passed} failed")
    return int(passed != len(results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", action="store_true", help="save the phone view in the sibling proof directory")
    raise SystemExit(main(parser.parse_args().screenshot))
