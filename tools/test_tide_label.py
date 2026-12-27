"""Offline Chromium regression for Today's tide chart.

Run with Python and an installed Playwright Chromium browser:
    python tools/test_tide_label.py [--screenshot PATH]
"""

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://tide.test"
TODAY = "2027-01-15"
CASES = {
    "midnight": (
        ("00:21", 7.4, True, "7.4′ 12:21AM"),
        ("05:47", -1.2, False, "-1.2′ 5:47AM"),
        ("12:00", 6.2, True, "6.2′ 12PM"),
        ("18:11", 0.3, False, "0.3′ 6:11PM"),
        ("23:47", 8.3, True, "8.3′ 11:47PM"),
    ),
    "mixed": (
        ("00:07", -0.8, False, "-0.8′ 12:07AM"),
        ("04:20", 4.5, True, "4.5′ 4:20AM"),
        ("08:05", 2.9, False, "2.9′ 8:05AM"),
        ("12:30", 5.1, True, "5.1′ 12:30PM"),
        ("21:57", -1.1, False, "-1.1′ 9:57PM"),
    ),
}
PHONES = ((390, 844, 100), (390, 844, 155), (375, 667, 155), (320, 568, 200))
PAINT = "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"

MEASURE = """() => {
  const svg = document.querySelector('#tideChart svg');
  const rect = e => {
    const {x, y, width, height} = e.getBBox();
    return [x, y, x + width, y + height];
  };
  const labels = [...svg.querySelectorAll('.tc-lbl')];
  const bounds = svg.getBoundingClientRect();
  return {
    viewBox: svg.getAttribute('viewBox'),
    size: [innerWidth, innerHeight, devicePixelRatio,
           getComputedStyle(document.documentElement).webkitTextSizeAdjust],
    chart: [bounds.left, bounds.right, bounds.width, bounds.height],
    overflow: getComputedStyle(svg).overflow,
    labels: labels.map(e => ({text: e.textContent, box: rect(e)})),
    circles: [...svg.querySelectorAll('circle')].map(rect),
    ticks: [...svg.querySelectorAll('.tc-txt')].map(rect),
    geometry: [...svg.children].filter(e => !e.matches('.tc-lbl')).map(e => e.outerHTML),
    details: ['tideList', 'sunFacts', 'tideNote'].map(id => document.getElementById(id).innerHTML)
  };
}"""


def renderer():
    # Run the production renderer and its helpers without booting live data loaders.
    app = (WEB / "app.js").read_text(encoding="utf-8")
    time_helpers = app.split("// ---------- Pacific time helpers ----------", 1)[1]
    time_helpers = time_helpers[:time_helpers.index("\n", time_helpers.index("const WEEKDAY"))]
    tides = app.split("// ---------- today: tides, sun and moon ----------", 1)[1]
    tides = tides[:tides.index("\nsetInterval(")]
    helpers = "\n".join(line for line in app.splitlines()
                        if line.startswith(("const $ = ", "const esc = ")))
    return f"""
        {helpers}
        {time_helpers}
        const S = {{port: 0}};
        const SP = {{ports: [{{n: 'Sample Harbor', lat: 33.0, lon: -118.0,
                             tide: ['0000000', 'Sample Harbor']}}]}};
        {tides}
        window.showTides = events => {{ tideData = events; renderTides(); }};
    """


def fixture(events):
    edges = [
        {"t": "2027-01-14 18:15", "v": 3.0, "h": not events[0][2]},
        {"t": "2027-01-16 06:00", "v": 3.0, "h": not events[-1][2]},
    ]
    return [edges[0], *({"t": f"{TODAY} {time}", "v": value, "h": high}
                        for time, value, high, _ in events), edges[1]]


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def minute_of_day(time):
    hour, minute = map(int, time.split(":"))
    return hour * 60 + minute


def run(screenshot):
    section = (WEB / "index.html").read_text(encoding="utf-8")
    start = section.index('<section class="tidebox">')
    section = section[start:section.index("</section>", start) + len("</section>")]
    html = f"""<!doctype html><html lang="en" class="day"><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Tides and sun</title><link rel="stylesheet" href="/app.css">
      <body><main class="panel" id="p-today">{section}</main>
      <script src="/tides.js"></script></body></html>"""
    assets = {
        f"{ORIGIN}/": ("text/html", html),
        f"{ORIGIN}/app.css": ("text/css", (WEB / "app.css").read_text(encoding="utf-8")),
        f"{ORIGIN}/tides.js": ("text/javascript", renderer()),
    }
    outcomes, signatures = [], {}

    def route_request(route):
        asset = assets.get(route.request.url)
        if asset:
            route.fulfill(content_type=asset[0], body=asset[1])
        else:
            route.abort()

    def check(name, condition, detail=""):
        outcomes.append(condition)
        print(f"PASS {name}" if condition else f"FAIL {name} {detail}", flush=True)

    def wait_for_chart_resize(page, width):
        # Two animation frames can finish before the browser delivers a size change.
        page.wait_for_function("""width => {
          const size = window.observedChartSize;
          const bounds = document.querySelector('#tideChart svg').getBoundingClientRect();
          return size && size.viewport === width && innerWidth === width
            && bounds.width > 0 && bounds.height > 0 && Math.abs(size.width - bounds.width) < 0.5;
        }""", arg=width, timeout=3000)
        # Stale coordinates can still fit after a resize. Check for a fresh layout separately.
        updated_at = page.evaluate("window.labelLayoutWidth")
        check(f"labels laid out at {width}px viewport", updated_at == width, updated_at)

    def inspect(page, name, size, case):
        width, height, scale = size
        events = CASES[case]
        data = page.evaluate(MEASURE)
        labels = data["labels"]
        boxes = [label["box"] for label in labels]
        left, right, chart_width, chart_height = data["chart"]
        check(f"{name} phone and chart viewport",
              data["size"] == [width, height, 2, f"{scale}%"]
              and data["viewBox"] == "0 0 340 104" and data["overflow"] == "hidden"
              and 0 <= left < right <= width and abs(chart_height - chart_width * 104 / 340) < .1,
              (data["size"], data["chart"]))
        check(f"{name} label wording and marker times",
              [label["text"] for label in labels] == [event[3] for event in events]
              and len(data["circles"]) == len(events)
              and all(abs((dot[0] + dot[2]) / 2 - minute_of_day(event[0]) * 340 / 1440) < .06
                      for dot, event in zip(data["circles"], events)), labels)
        for index, edge in ((0, "first"), (-1, "last")):
            x0, y0, x1, y1 = boxes[index]
            check(f"{name} {edge} label fully inside SVG",
                  0 <= x0 < x1 <= 340 and 0 <= y0 < y1 <= 104, boxes[index])
        check(f"{name} interior labels fit and stay centered",
              all(0 <= x0 < x1 <= 340 and 0 <= y0 < y1 <= 104
                  and abs((x0 + x1) / 2 - (dot[0] + dot[2]) / 2) < 1.25
                  for (x0, y0, x1, y1), dot in zip(boxes[1:-1], data["circles"][1:-1])), boxes)
        check(f"{name} labels clear one another, ticks and markers",
              not any(overlaps(a, b) for a, b in combinations(boxes, 2))
              and not any(overlaps(label, other) for label in boxes
                          for other in data["ticks"] + data["circles"]), boxes)
        signature = hashlib.sha256(json.dumps([data["geometry"], data["details"]])
                                   .encode("utf-8")).hexdigest()
        check(f"{name} curve, markers and tide details agree across layouts",
              signature == signatures.setdefault(case, signature), signature)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--disable-background-networking"])
        for size in PHONES:
            width, height, scale = size
            name = f"{width}x{height} {scale}%"
            context = browser.new_context(viewport={"width": width, "height": height},
                                          device_scale_factor=2, is_mobile=True, has_touch=True,
                                          offline=True, service_workers="block")
            context.route("**/*", route_request)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.clock.set_fixed_time("2027-01-15T17:00:00Z")
            page.goto(f"{ORIGIN}/")
            page.evaluate("(scale) => document.documentElement.style.webkitTextSizeAdjust = scale",
                          f"{scale}%")
            for case, events in CASES.items():
                page.evaluate("(events) => window.showTides(events)", fixture(events))
                page.evaluate(PAINT)
                inspect(page, f"{name} {case}", size, case)
                if screenshot and size == PHONES[0] and case == "midnight":
                    page.screenshot(path=screenshot, scale="device")
            if size == PHONES[0]:
                page.evaluate("""events => {
                  document.querySelector('#p-today').hidden = true;
                  window.showTides(events);
                  window.hiddenChart = document.querySelector('#tideChart svg');
                  // Observe the chart after the renderer, independently of label placement.
                  new ResizeObserver(([entry]) => {
                    window.observedChartSize = {viewport: innerWidth, width: entry.contentRect.width};
                  }).observe(document.querySelector('#tideChart'));
                  new MutationObserver(records => {
                    if (records.some(record => record.target.matches('.tc-lbl'))) {
                      window.labelLayoutWidth = innerWidth;
                    }
                  }).observe(hiddenChart, {subtree: true, attributeFilter: ['x', 'y']});
                }""", fixture(CASES["midnight"]))
                width, height, scale = PHONES[-1]
                page.set_viewport_size({"width": width, "height": height})
                page.evaluate("""scale => {
                  document.documentElement.style.webkitTextSizeAdjust = scale;
                  document.querySelector('#p-today').hidden = false;
                }""", f"{scale}%")
                wait_for_chart_resize(page, width)
                check("reveal and resize keep the original SVG",
                      page.evaluate("hiddenChart === document.querySelector('#tideChart svg')"))
                inspect(page, "revealed and resized 320x568 200% midnight", PHONES[-1], "midnight")
                width, height, scale = PHONES[1]
                page.set_viewport_size({"width": width, "height": height})
                page.evaluate("(scale) => document.documentElement.style.webkitTextSizeAdjust = scale",
                              f"{scale}%")
                wait_for_chart_resize(page, width)
                check("resize while visible keeps the original SVG",
                      page.evaluate("hiddenChart === document.querySelector('#tideChart svg')"))
                inspect(page, "resized while visible 390x844 155% midnight", PHONES[1], "midnight")
            check(f"{name} offline, no service workers or page errors",
                  page.evaluate("navigator.onLine") is False and not context.service_workers
                  and not errors, errors)
            context.close()
        browser.close()

    print(f"Unchanged chart content SHA-256 by fixture: {signatures}")
    print(f"{sum(outcomes)} passed, {len(outcomes) - sum(outcomes)} failed")
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path, help="save the 390x844 phone at device scale")
    raise SystemExit(run(parser.parse_args().screenshot))
