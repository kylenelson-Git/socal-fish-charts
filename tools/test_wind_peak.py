"""Check Today's sustained-wind summary and bars with Chromium offline.

Run python -B tools/test_wind_peak.py with Playwright and Chromium installed.
An optional --screenshot PATH saves the open wind card at phone size.
"""

import os
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WEB = (Path(__file__).resolve().parents[1] / "web").resolve()
ORIGIN = "https://forecast.test"
MIDNIGHT = datetime(2027, 5, 1, tzinfo=timezone(timedelta(hours=-7)))
ISSUED = MIDNIGHT - timedelta(minutes=72)
START = MIDNIGHT + timedelta(minutes=12)
MS = timedelta(milliseconds=1)
PORT = {"n": "Example Harbor", "lat": 33, "lon": -118, "out": 0}
CHART = {
    "built": ISSUED.isoformat(), "days": ["Apr 30"], "sdays": [],
    "grid": {"lat0": 32, "lon0": -119, "res": 1, "nx": 3, "ny": 3},
    "temp": "t8:" + "Pz8/" * 3, "depth": "q8:" + "Pz8/" * 3,
    "land": [], "rings": [], "brk": [], "contFm": [], "range": [60, 64],
    "buoys": [], "stats": {},
    "headline": {"h1": "Example chart", "lede": "", "buoyEnd": "Apr 30"},
}


def minute(n):
    return MIDNIGHT + timedelta(minutes=n)


def ms(t):
    return round(t.timestamp() * 1000)


def forecast(*intervals):
    fields = {"wind": 1.852, "gust": 1.852, "dir": 1, "wave": 1 / 3.28084, "per": 1}
    data = {"at": ms(START), "updated": ISSUED.isoformat(), **{field: [] for field in fields}}
    for start, end, *readings in intervals:
        for (field, factor), value in zip(fields.items(), readings):
            data[field].append([ms(start), ms(end) - ms(start), None if value is None else value * factor])
    return data


def serve(route):
    url = urlsplit(route.request.url)
    if f"{url.scheme}://{url.netloc}" != ORIGIN:
        return route.abort()
    if url.path == "/data/app.json":
        return route.fulfill(json=CHART)
    if url.path == "/data/spots.json":
        return route.fulfill(json={"ports": [PORT], "spots": []})
    name = url.path.lstrip("/")
    file = Path(os.path.abspath(WEB / name))   # (not resolve(): the gate's app files are links to the checkout)
    if (file.is_relative_to(WEB) and name != "sw.js"
        and not name.startswith(("data/", "tiles/"))
        and file.suffix in {".html", ".js", ".css", ".woff", ".woff2", ".svg", ".png", ".ico"}
        and file.is_file()):
        return route.fulfill(path=file, content_type="text/javascript" if file.suffix == ".js" else None)
    return route.abort()


def open_today(context, data, at, running=False):
    context.route("**/*", serve)
    context.route_web_socket("**/*", lambda socket: socket.close())
    storage = {
        "sfc.fc.33.05,-118": json.dumps(data),
        "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.test": "1",
        "sfc.state": json.dumps({"port": 0, "screen": "day"}),
    }
    context.add_init_script(f"""if (location.origin === {json.dumps(ORIGIN)}) {{
        for (const [k,v] of Object.entries({json.dumps(storage)})) localStorage.setItem(k,v);
    }}""")
    page = context.new_page()
    page.set_default_timeout(6000)
    if running:
        page.clock.install(time=at - timedelta(minutes=1))
        page.clock.pause_at(at)
        # Count pending one-shots at forecast boundaries, including any left after navigation.
        page.add_init_script("""{
            const schedule = window.setTimeout, cancel = window.clearTimeout;
            const pending = new Map();
            window.setTimeout = (fn, delay, ...args) => {
                const id = schedule(() => {
                    pending.delete(id);
                    fn(...args);
                }, delay);
                pending.set(id, Date.now() + delay);
                return id;
            };
            window.clearTimeout = id => { pending.delete(id); cancel(id); };
            window.dueAt = t => [...pending.values()].filter(time => time === t).length;
        }""")
    else:
        page.clock.set_fixed_time(at)
    page.goto(ORIGIN + "/index.html#plan", wait_until="domcontentloaded")
    if running:
        page.clock.run_for(200)
    page.locator("body[data-ready='1']").wait_for(state="attached")
    page.locator('[data-card="wind"] .hcbars').wait_for()
    return page


def summary(page):
    return page.locator("#hch-wind").evaluate("""card => [
        card.querySelector('.hcnote')?.textContent ?? '',
        [...card.querySelectorAll('.hcbars i')].map(bar => [bar.className, bar.style.height]),
        [...card.querySelectorAll('.hcaxis span')].map(label => label.textContent),
    ]""")


def redraw(page, at):
    page.clock.set_fixed_time(at)
    page.evaluate("sfcT.pages.draw()")
    return summary(page)


def advance(page, at):
    page.clock.run_for(ms(at) - page.evaluate("Date.now()"))
    return summary(page)


def visible(page, show):
    page.evaluate("""show => {
        Object.defineProperties(document, {
            hidden: {configurable: true, value: !show},
            visibilityState: {configurable: true, value: show ? 'visible' : 'hidden'},
        });
        document.dispatchEvent(new Event('visibilitychange'));
    }""", show)


def main(screenshot):
    results = []

    def check(name, actual, expected):
        ok = actual == expected
        results.append(ok)
        print(f"PASS {name}" if ok else f"FAIL {name}: {actual!r} != {expected!r}", flush=True)

    def peak(name, display, speed, when):
        check(name, display[0], f"Strongest: {speed} kn, {when}.")

    with sync_playwright() as playwright, playwright.chromium.launch(args=[
        "--disable-background-networking", "--disable-component-update",
        "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND",
    ]) as browser:
        def phone():
            return browser.new_context(
                offline=True, service_workers="block", is_mobile=True, has_touch=True,
                viewport={"width": 390, "height": 844}, device_scale_factor=2,
                timezone_id="America/New_York", reduced_motion="reduce",
            )

        # At 1:20 PM the regular three-hour grid begins at 2 PM. Midnight is inside bar four.
        at = minute(800)
        start = minute(840)
        data = forecast((at, start, 8, 26, 180, 3, 9),
                        (start, minute(1020), 14.4, 23, 180, 4, 9),
                        (minute(1020), minute(1200), 14.5, 23, 180, 6, 9),
                        (minute(1380), minute(1560), 15, 23, 180, None, 9),
                        (minute(1920), minute(2160), 18, 23, 180, 5, 9))
        data.update(at=ms(at), updated=at.isoformat())
        with phone() as context:
            page = open_today(context, data, at)
            page.set_viewport_size({"width": 320, "height": 750})
            card = page.locator("#hch-wind")
            check("wind label and threshold", card.locator(".hclegend > *").all_text_contents(),
                  ["Wind, knots", "15 kn or more"])
            check("maxima, empty block and rounded orange threshold", card.locator(".hcbars i").evaluate_all(
                "bars => bars.map(b => [b.textContent, b.className])"),
                [["14", ""], ["15", "hi"], ["—", ""], ["15", "hi"], ["—", ""], ["—", ""],
                 ["18", "hi"], ["18", "hi"]] + [["—", ""]] * 8)
            check("highest sea for each six hours", card.locator(".hcseas span").all_text_contents(),
                  ["6", "—", "—", "5", "—", "—", "—", "—"])
            check("three Pacific days", card.locator(".hcdays span").all_text_contents(), ["SAT", "SUN", "MON"])
            check("midnight inside a bar", card.locator(".hcdays span").evaluate_all(
                "days => days.map(d => Math.round(parseFloat(d.style.left) * 48 / 100))"), [0, 10, 34])
            check("only the morning hours supplied", card.locator(".hcmorning").all_text_contents(), ["SUN, 8 AM TO NOON"])
            check("lead names wind, direction and seas", "Wind up to 18 kn from the S, seas 5 ft" in card.inner_text(), True)
            check("chart is visual, note remains readable",
                  card.locator(".hcgraph[aria-hidden=true]").count() == 1 and
                  "Strongest: 18 kn" in card.aria_snapshot() and "Wind up to 18 kn" in card.aria_snapshot(), True)
            check("no sideways scroll at 320", card.evaluate("""c => c.scrollWidth <= c.clientWidth &&
                  document.documentElement.scrollWidth <= innerWidth"""), True)

            # Keep the missing hour visible in the heading instead of stretching a partial morning.
            cut = forecast((minute(1800), minute(1920), 11, 15, 270, None, None),
                           (minute(1980), minute(2100), 12, 18, 180, None, None))
            cut.update(at=ms(at), updated=at.isoformat())
            page.evaluate("""f => { localStorage.setItem('sfc.' + sfcT.home.fcKey(), JSON.stringify(f));
                sfcT.pages.draw(); }""", cut)
            check("morning with a gap", card.locator(".hcmorning").all_text_contents(),
                  ["SUN, 6 AM TO 8 AM, 9 AM TO 11 AM"])
            check("no height invented", card.locator(".hcline").all_text_contents(), ["Wind up to 12 kn from the S"])

        handoff = forecast(
            (minute(-30), minute(0), 42, 55, 315, 9, 7),
            (minute(0), minute(40), 28, 36, 315, 7, 8),
            (minute(40), minute(180), 9, 44, 315, 2, 14),
            (minute(180), minute(240), None, 48, None, 2, 14),
        )
        with phone() as context:
            errors = []
            context.on("page", lambda page: page.on("pageerror", lambda error: errors.append(str(error))))
            page = open_today(context, handoff, START)
            display = summary(page)
            peak("active overnight sustained wind", display, 28, "now")
            check("active sustained peak fills the first of sixteen bars",
                  display[1], [["hi", "100%"]] + [["", "2%"]] * 15)
            check("axis keeps the scheduled times and starts at Now",
                  display[2], ["Now", "Noon", "6 PM", "12 AM", "6 AM", "Noon", "6 PM"])
            check("phone is offline and has no service worker", page.evaluate("""async () => [
                innerWidth, innerHeight, devicePixelRatio, navigator.onLine,
                !!navigator.serviceWorker.controller, (await navigator.serviceWorker.getRegistrations()).length
            ]"""), [390, 844, 2, False, False, 0])

            if screenshot:
                page.locator('[data-card="wind"] .hcbtn').click()
                page.wait_for_function(
                    "() => document.querySelector('#fcBox').checkVisibility() && "
                    "/^Now \\(forecast\\).*28 kn/m.test(document.querySelector('#fcNote').innerText)"
                )
                page.locator("#toast").wait_for(state="hidden", timeout=15000)
                page.locator('[data-card="wind"]').evaluate("card => card.scrollIntoView({block: 'center'})")
                page.evaluate("document.fonts.ready")
                png = page.screenshot(path=screenshot)
                check("screenshot device pixels",
                      tuple(int.from_bytes(png[i:i + 4], "big") for i in (16, 20)), (780, 1688))

            requests = []
            page.on("request", lambda request: requests.append(request.url))
            peak("overnight interval starts at midnight", redraw(page, MIDNIGHT), 28, "now")
            peak("same-hour redraw before expiry", redraw(page, minute(40) - MS), 28, "now")
            display = redraw(page, minute(40))
            peak("exact handoff excludes the ended wind and ignores larger gusts", display, 9, "now")
            check("same-hour handoff clears the orange bar", display[1],
                  [["", "45%"]] + [["", "2%"]] * 15)
            peak("same-hour redraw after expiry", redraw(page, minute(40) + MS), 9, "now")
            check("redrawing across the handoff makes no requests", requests, [])
            check("overnight case has no page errors", errors, [])

        brief = forecast(
            (minute(0), minute(6), 54, 65, 315, 5, 7),
            (minute(12), minute(18), None, 65, None, None, None),
            (minute(20), minute(28), 26, 40, 315, 4, 8),
            (minute(29), minute(29), 56, None, None, None, None),
            (minute(235), minute(240), 8, 50, 315, 2, 14),
            (minute(240), minute(250), 14, 16, 315, 2, 14),
            (minute(2935), minute(2940), 13, None, None, None, None),
            (minute(2940), minute(2950), 50, None, None, None, None),
        )
        with phone() as context:
            page = open_today(context, brief, START)
            display = summary(page)
            peak("short future interval in a sustained-wind gap", display, 26, "Sat 12:20 AM")
            check("short and scheduled intervals are assigned to their own bars",
                  display[1], [["hi", "100%"], ["", "54%"]] + [["", "2%"]] * 13 + [["", "50%"]])
            peak("short interval becomes current at its start", redraw(page, minute(20)), 26, "now")
            display = redraw(page, minute(28))
            peak("short interval ends at its exact boundary", display, 14, "Sat 4:00 AM")
            check("a point at the scheduled boundary belongs to the next bar",
                  display[1], [["", "40%"], ["", "70%"]] + [["", "2%"]] * 13 + [["", "65%"]])

        calm = forecast(
            (minute(0), minute(30), None, 42, None, 4, 8),
            (minute(30), minute(40), 0, 42, None, 4, 8),
            (minute(40), minute(90), None, 42, None, 4, 8),
        )
        with phone() as context:
            page = open_today(context, calm, START)
            peak("explicit calm differs from missing sustained wind", summary(page), 0, "Sat 12:30 AM")
            display = redraw(page, minute(40))
            check("only missing or ended sustained wind leaves no peak", display[0], "")
            check("empty bars stay in place", display[1], [["", "2%"]] * 16)
            check("seas still show when wind is missing", page.locator("#hch-wind .hcseas span").all_text_contents(),
                  ["4"] + ["—"] * 7)
            page.evaluate("""f => { localStorage.setItem('sfc.' + sfcT.home.fcKey(), JSON.stringify(f));
                sfcT.pages.draw(); }""", {**calm, "wave": []})
            check("no seas row without heights", page.locator("#hch-wind .hcseas").count(), 0)

        def check_pair(label, speed):
            pair = page.evaluate("""() => [
                document.querySelector('#hch-wind .hcnote').innerText.split(',')[0],
                document.querySelector('#fcNote').innerText.split('\\n')[0]
            ]""")
            check(label, [pair[0], pair[1].startswith("Now (forecast)") and
                          f" {speed} kn" in pair[1]], [f"Strongest: {speed} kn", True])
            if not results[-1]:
                print("visible labels", pair, flush=True)

        boundary = minute(35)
        opened = boundary - timedelta(seconds=13)
        switch = forecast(
            (minute(34), boundary, 35, 42, 315, 5, 7),
            (boundary, minute(37), 11, 24, 315, 3, 11),
        )
        with phone() as context:
            page = open_today(context, switch, opened, running=True)
            page.locator("#hch-wind").click()
            page.clock.run_for(1000)
            check("wind detail is open", page.locator("#fcBox").is_visible(), True)
            requests = []
            page.on("request", lambda request: requests.append(request.url))
            peak("open card before handoff", advance(page, boundary - MS), 35, "now")
            check_pair("same wind before handoff", 35)
            advance(page, boundary)
            check_pair("same wind at handoff", 11)
            display = advance(page, boundary + timedelta(seconds=3))
            check_pair("same wind after handoff", 11)
            check("Wind stays expanded", page.locator("#hch-wind").get_attribute("aria-expanded"), "true")
            peak("open card updates without interaction", display, 11, "now")
            check("handoff updates the first bar", display[1][0], ["", "55%"])
            check("handoff makes no requests", requests, [])

        end = boundary + timedelta(milliseconds=8500)
        later = forecast(
            (minute(34), boundary, 8, 31, 315, 3, 11),
            (boundary, end, 27, 35, 315, 5, 7),
            (end, minute(37), 9, 23, 315, 2, 12),
        )
        with phone() as context:
            page = open_today(context, later, opened, running=True)
            page.locator("#hch-wind").click()
            peak("future peak before its start", advance(page, boundary - MS), 27, "Sat 12:35 AM")
            peak("future peak is current at its start", advance(page, boundary), 27, "now")
            peak("brief peak stays current until its end", advance(page, end - MS), 27, "now")
            display = advance(page, end)
            peak("open card drops the peak at expiry", display, 9, "now")
            check("expired peak clears the first bar highlight", display[1][0], ["", "45%"])

        with phone() as context:
            distant = forecast((minute(300), minute(360), 40, 45, 315, 5, 7))
            distant["wind"] += switch["wind"]
            page = open_today(context, distant, opened, running=True)
            display = advance(page, boundary)
            peak("a later maximum keeps its time across a handoff", display, 40, "Sat 5:00 AM")
            check("folded first bar still updates under a later maximum", display[1][:2],
                  [["", "28%"], ["hi", "100%"]])

        with phone() as context:
            page = open_today(context, later, opened, running=True)
            page.clock.run_for(1000)
            check("one pending start while folded", page.evaluate("dueAt", ms(boundary)), 1)
            visible(page, False)
            check("hiding cancels the start", page.evaluate("dueAt", ms(boundary)), 0)
            advance(page, boundary + MS)
            visible(page, True)
            peak("resume catches a missed start immediately", summary(page), 27, "now")
            check("resume schedules one expiry", page.evaluate("dueAt", ms(end)), 1)
            page.locator('[data-pt="spots"]').click()
            check("leaving Today cancels the expiry", page.evaluate("dueAt", ms(end)), 0)
            page.locator('#hpage [data-pt="today"]').click()
            check("return to Today schedules one expiry", page.evaluate("dueAt", ms(end)), 1)
            page.evaluate("sfcT.pages.uninstall()")
            check("disposal cancels the expiry", page.evaluate("dueAt", ms(end)), 0)

        # Neither the wind speed nor the reported interval changes at these freshness limits.
        for which, hours, grace in (("receipt", 12, 0), ("issue", 18, 1)):
            cutoff = boundary - timedelta(hours=hours)
            steady = forecast((minute(30), minute(90), 11, 24, 315, 3, 11))
            steady["updated"] = cutoff.isoformat()
            if which == "receipt":
                steady["at"] = ms(cutoff)
            with phone() as context:
                page = open_today(context, steady, opened, running=True)
                page.locator("#hch-wind").click()
                for offset, expected in ((-1, True), (0, bool(grace)), (1, False)):
                    note = advance(page, boundary + offset * MS)[0]
                    detail = page.locator("#fcNote").inner_text()
                    check(f"{which} limit {offset} ms",
                          ["11 kn, now" in note, "Now (forecast)" in detail], [expected] * 2)

        with phone() as context:
            hour = minute(120)
            last = hour + timedelta(hours=48)
            horizon = forecast((hour - timedelta(minutes=1), last, 11, 24, 315, 3, 11),
                               (last, last + timedelta(hours=1), 27, 35, 315, 4, 8))
            page = open_today(context, horizon, hour - timedelta(seconds=13), running=True)
            page.locator("#hch-wind").click()
            peak("exact hour retains the scheduled endpoint", advance(page, hour), 11, "now")
            peak("new bar enters just past the hour", advance(page, hour + MS), 27, "Mon 2:00 AM")
            check("detail advances with the hourly horizon",
                  "Now (forecast)" in page.locator("#fcNote").inner_text(), True)

        for hour, zone in ((8, "PDT"), (9, "PST")):
            at = datetime(2028, 11, 5, 8, 5, tzinfo=timezone.utc)
            start = at.replace(hour=hour, minute=25)
            data = forecast((start, start + timedelta(minutes=2), 32, 41, 315, 4, 8))
            data.update(at=ms(at), updated=at.isoformat())
            with phone() as context:
                page = open_today(context, data, at)
                check(f"Sunday midnight after the repeated hour {zone}", page.locator("#hch-wind .hcdays span").evaluate_all(
                    "days => days.map(d => [d.textContent, Math.round(parseFloat(d.style.left) * 48 / 100)])"),
                      [["SUN", 0], ["MON", 23]])
                peak(f"repeated Pacific hour at {hour:02}:25 UTC", summary(page), 32, f"Sun 1:25 AM {zone}")
                page.locator("#hch-wind").click()
                check(f"detail agrees on {zone}", f"1:25 AM {zone}" in page.locator("#fcNote").inner_text(), True)

    print(f"{sum(results)} passed, {len(results) - sum(results)} failed", flush=True)
    return 0 if all(results) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path)
    raise SystemExit(main(parser.parse_args().screenshot))
