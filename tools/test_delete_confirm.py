"""Offline synthetic phone checks. Run with python -B tools/test_delete_confirm.py."""

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "https://synthetic.test/"
NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
SHELL = frozenset("""
    index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
    vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js vendor/leaflet.css
    app.css home.css logpage.css friends.css fish.css woodcut.css
    fonts/barlow-latin-500-normal.woff2 fonts/barlow-latin-600-normal.woff2
    fonts/oswald-latin-600-normal.woff2 fonts/oswald-latin-700-normal.woff2
""".split())
DATA = {
    "data/spots.json": dict(ports=[dict(n="Test pier", lat=33.2, lon=-117.8, out=0, z=[])], spots=[]),
    "data/app.json": dict(
        built=NOW.isoformat(), days=["2026-12-28"], sdays=[],
        grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
        temp="t8:" + "Wlpa" * 3, depth="q8:" + "GBgY" * 3,
        land=[], rings=[], brk=[], contFm=[], range=[60, 68], buoys=[],
        stats=dict(fromSharp="2026-12-28"),
        headline=dict(h1="Test", lede="", buoyEnd="Dec 28")),
    "data/pipes.json": dict(pipes=[]),
    "data/mpa.json": dict(areas=[dict(name="Distant test reserve", type="Reserve", noTake=True, rule="No fishing", rings=[[[34, -118], [34, -118.1], [34.1, -118.1], [34.1, -118]]])]),
    "data/storms.json": dict(v=1, built=NOW.isoformat(), storms=[]),
}


def serve(route):
    url = urlsplit(route.request.url)
    if (url.scheme, url.netloc, route.request.method) != ("https", "synthetic.test", "GET"):
        return route.abort()
    key = url.path[1:] or "index.html"
    if key in DATA:
        return route.fulfill(json=DATA[key])
    if key not in SHELL:
        return route.abort()
    if key == "app.js":
        source = (WEB / key).read_text(encoding="utf-8")
        # Leave today's flagless build intact. Only flip an existing CFG property.
        before, start, rest = source.partition("const CFG = {")
        cfg, end, after = rest.partition("\n};")
        if start and end:
            cfg = re.sub(r"(?m)^(  safeDeletes\s*:\s*)false\b", r"\g<1>true", cfg, count=1)
            source = before + start + cfg + end + after
        return route.fulfill(body=source, content_type="text/javascript")
    return route.fulfill(path=WEB / key, content_type="text/javascript" if key.endswith(".js") else None)


LISTS = {
    "spot": ("#markList", "[data-del]", "Test ledge"),
    "route": ("#routeList", "[data-rdel]", "Test run"),
    "track": ("#trackList", "[data-tdel]", "Test drift"),
}


def fixtures():
    seed = dict(portSet=1, tipsSeen=1, ver="9.9.9", state=dict(port=0, screen="day"),
                marks=[], routes=[], tracks=[])
    for i, suffix in enumerate("AB"):
        lat = 33.01 + i / 100
        line = [[lat, -118], [lat, -118.01]]
        seed["marks"].append(dict(id=f"mtest000{i}", name=f"Test ledge {suffix}",
                                  lat=lat, lon=-118, type="reef", t=f"2026-12-27T12:0{i}:00Z"))
        seed["routes"].append(dict(id=f"rtest000{i}", name=f"Test run {suffix}", pts=line))
        seed["tracks"].append(dict(id=f"ttest000{i}", name=f"Test drift {suffix}",
                                   start=1798372800000 + i * 3600000, dist=0.5, dur=300,
                                   pts=[[*line[0], 0], [*line[1], 300]]))
    return seed


def open_list(page):
    page.set_default_timeout(5000)
    page.clock.install(time=NOW)
    page.add_init_script("""
        if (location.origin === 'https://synthetic.test') {
            for (const [k,v] of Object.entries(%s))
                localStorage.setItem('sfc.' + k, JSON.stringify(v));
        }
    """ % json.dumps(fixtures()))
    page.goto(BASE + "index.html#log", wait_until="domcontentloaded")
    page.locator("body[data-ready='1'] [data-lt='spots']").tap()
    page.locator("#hlogSpots [data-sa='more']").tap()
    page.locator("#p-marks").wait_for(state="visible")
    page.evaluate("document.fonts.ready")


def on_screen(page, element, label):
    expect(element, label).to_be_visible(timeout=1000)
    box = element.bounding_box()
    size = page.viewport_size
    if not box or any(box[a] < -0.5 or box[a] + box[d] > size[d] + 0.5
                      for a, d in (("x", "width"), ("y", "height"))):
        raise AssertionError(f"{label} outside {size}: {box}")
    return box


def exercise(page, kind, action):
    open_list(page)
    listing, remove, stem = LISTS[kind]
    name = stem + " B"
    rows = page.locator(listing + " li")
    target = rows.filter(has_text=name)
    neighbor = rows.filter(has_text=stem + " A")
    question = page.get_by_text(f"Delete {name}?", exact=True)
    # The row crosses also have aria-label Delete. Only tap the written answer.
    delete = page.locator("button:visible").filter(has_text=re.compile(r"^\s*Delete\s*$"))
    keep = page.get_by_role("button", name="Keep it", exact=True)
    undo = page.locator("#toast").get_by_role("button", name="Undo", exact=True)

    def pending(stage):
        expect(target, f"{stage}: {name} must still be saved").to_have_count(1, timeout=500)
        expect(neighbor).to_have_count(1)
        expect(undo).to_be_hidden()
        on_screen(page, question, f"{stage}: Delete {name}?")
        on_screen(page, keep, "Keep it")
        return on_screen(page, delete, "Delete")

    expect(target).to_have_count(1)
    expect(neighbor).to_have_count(1)
    button = target.locator(remove)
    button.scroll_into_view_if_needed()
    # Freeze before the initiating tap. Browser actionability waits must not age the prompt.
    page.clock.pause_at(NOW + timedelta(minutes=1))
    button.tap()
    pending("first tap")
    if action == "timeout":
        page.clock.fast_forward(9999)
        pending("9999 ms")
        page.clock.run_for(1)
    elif action == "cancel":
        page.clock.run_for(600)
        keep.tap()
    else:
        page.clock.run_for(499)
        box = pending("before early tap")
        # A normal locator tap would wait for a disabled button to become enabled.
        page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        pending("after tap at 499 ms")
        page.clock.run_for(1)
        delete.tap()
        expect(target, "Delete at 500 ms removes B").to_have_count(0)
        expect(neighbor).to_have_count(1)
        expect(question).to_be_hidden()
        expect(page.locator("#toast")).to_contain_text(name)
        on_screen(page, undo, "Undo")
        undo.tap()

    expect(question).to_be_hidden()
    expect(keep).to_be_hidden()
    expect(delete).to_have_count(0)
    expect(undo).to_be_hidden()
    expect(target).to_have_count(1)
    expect(neighbor).to_have_count(1)
    expect(target.locator(remove)).to_be_visible()


def main():
    failures = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--disable-background-networking','--disable-component-update','--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND'])
        for kind in LISTS:
            for action, width in (("cancel", 390), ("timeout", 390), ("guard, confirm and Undo", 320)):
                case = f"{kind} / {action} / {width}px"
                print("RUN", case, flush=True)
                context = browser.new_context(viewport=dict(width=width, height=720),
                                              has_touch=True, is_mobile=True, offline=True, reduced_motion="reduce", service_workers="block",
                                              timezone_id="America/Los_Angeles")
                errors = []
                try:
                    context.route("**/*", serve)
                    context.route_web_socket("**/*", lambda socket: socket.close())
                    page = context.new_page()
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    exercise(page, kind, action)
                    if errors:
                        raise AssertionError("page errors")
                except Exception as exc:
                    failures += 1
                    print("FAIL", case, str(exc)[:700], errors[:2], flush=True)
                else:
                    print("PASS", case, flush=True)
                finally:
                    context.close()
        browser.close()
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
