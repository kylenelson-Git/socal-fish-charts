"""Offline invented spots. Run python -B tools/test_spot_lists.py. No app server."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from base64 import b64encode
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ORIGIN = "https://synthetic.test"
NOW = datetime(2027, 5, 2, 18, tzinfo=timezone.utc)
DAY = NOW.date().isoformat()
SHELL = frozenset("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js drift.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
OPTIONAL = {
    "depthwork.js", "fonts/barlow-latin-500-normal.woff2",
    "fonts/barlow-latin-600-normal.woff2", "fonts/oswald-latin-600-normal.woff2",
    "fonts/oswald-latin-700-normal.woff2",
}
REEF, BANK, OWN, ALIAS = "Caf\u00e9 Reef", "Amber Bank", "Pi\u00f1\u00f3n Reef", "\u00d3pal Drift"
ALL = (REEF, BANK, OWN)
DATA = {
    "data/spots.json": {
        "ports": [{"n": "Invented Pier", "lat": 33.20, "lon": -118.35, "out": 0, "z": []}],
        "spots": [
            dict(id="cafe01", n=REEF, s=REEF, lat=33.15, lon=-118.35),
            dict(id="amber02", n=BANK, s=BANK, lat=33.05, lon=-118.35),
        ],
    },
    "data/app.json": {
        "v": 1, "built": NOW.isoformat(), "asof": NOW.isoformat(),
        "days": [DAY], "sdays": [DAY],
        "grid": dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
        "temp": "t8:" + "Pz8/" * 3, "depth": "q8:" + "Pz8/" * 3,
        "range": [60, 64], "stats": {"fromSharp": DAY, "buoyEnd": NOW.isoformat()},
        "headline": {"h1": "Synthetic chart", "lede": "Test", "buoyEnd": DAY},
        "land": [], "rings": [], "brk": [], "iso": [], "contFm": [], "buoys": [], "heads": [],
    },
    "data/mpa.json": {"areas": [
        dict(name="Invented Reserve", rule="No fishing", type="Reserve", noTake=True,
             rings=[[[33.7, -118.9], [33.7, -118.8], [33.8, -118.8],
                     [33.8, -118.9], [33.7, -118.9]]])
    ]},
}
SEED = {
    "sfc.portSet": 1, "sfc.tipsSeen": 1, "sfc.ver": "9.9.9",
    "sfc.state": dict(port=0, mode="temps", speed=20, screen="day"),
    "sfc.marks": [dict(id="mpinon01", name=OWN, type="pin", lat=33.10, lon=-118.35,
                       t=NOW.isoformat(), note="Invented")],
}
PANE = "#hpage #p-spots"
ROWS = "#spotList button[data-spot] .spn:visible"
EMPTY = "No spot has that name."


def intercept(web, route, enabled):
    req = route.request
    url = urlsplit(req.url)
    if req.method != "GET" or (url.scheme, url.netloc) != ("https", "synthetic.test"):
        return route.abort()
    path = url.path[1:]
    if path in DATA:
        return route.fulfill(json=DATA[path])
    if path == "app.js" and enabled:
        code = (web / path).read_text(encoding="utf-8")
        for flag in ("safeDeletes", "defaultSpots"):
            code, n = re.subn(r"(\b"+flag+r"\s*:\s*)false\b", r"\g<1>true", code)
            assert n == 1, flag
        return route.fulfill(body=code, content_type="text/javascript")
    if path in SHELL or (path in OPTIONAL and (web / path).is_file()):
        return route.fulfill(path=web / path,
                             content_type="text/javascript" if path.endswith(".js") else None)
    return route.abort()


def enter(page):
    page.locator("#tiles [data-go=plan]").tap()
    panel = page.locator(PANE)
    expect(page.locator("#hpage")).to_be_visible()
    if not panel.is_visible():
        page.locator("#hpage [data-pt=spots]").tap()
    expect(panel).to_be_visible()
    return panel


def opening(ctx, errors, first=REEF):
    page = ctx.new_page()
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.clock.set_fixed_time(NOW)
    page.goto(ORIGIN + "/index.html", wait_until="domcontentloaded", timeout=9000)
    panel = enter(page)
    # Confirm the joined renderer and synthetic catalog loaded before checking new features.
    for name in (first, BANK):
        expect(panel.locator(ROWS).filter(has_text=name)).to_be_visible()
    return page, panel


def names(panel, *wanted):
    rows = panel.locator(ROWS)
    expect(rows).to_have_count(len(wanted))
    for name in wanted:
        expect(rows.filter(has_text=re.compile("^" + re.escape(name) + "$"))).to_be_visible()
    actual = sorted(s.strip() for s in rows.all_inner_texts())
    if actual != sorted(wanted):
        raise AssertionError(f"visible spots {actual!r}, expected {sorted(wanted)!r}")
    msg = panel.get_by_text(EMPTY, exact=True)
    if wanted:
        expect(msg).not_to_be_visible()
    else:
        expect(msg).to_be_visible()


def search(panel):
    label = re.compile(r"^Find a spot$", re.I)
    box = panel.get_by_role("searchbox", name=label).or_(
        panel.get_by_role("textbox", name=label)
    ).or_(panel.get_by_placeholder(label))
    expect(box, "Search requires a visible Find a spot field").to_be_visible()
    return box


def position(box):
    return box.evaluate("""el => {
        const r = el.getBoundingClientRect();
        return [document.activeElement === el, window.scrollX, window.scrollY,
                document.querySelector('#hpage').scrollTop, Math.round(r.top), Math.round(r.left)];
    }""")


def query(page, panel, text, *wanted):
    box = search(panel)
    box.tap()
    expect(box).to_be_focused()
    start = position(box)

    def stable():
        here = position(box)
        if not here[0] or here != start:
            raise AssertionError(f"search {text!r} lost focus or moved: {start} -> {here}")

    if box.input_value():
        page.keyboard.press("Control+a")
        page.keyboard.press("Backspace")
        expect(box).to_have_value("")
        stable()
    for i, ch in enumerate(text, 1):
        page.keyboard.type(ch)
        expect(box).to_have_value(text[:i])
        stable()
    # Never submit, refocus, or tap away to get a result.
    names(panel, *wanted)
    stable()


def live(ctx, page, panel, errors):
    search(panel)
    query(page, panel, "rEe", REEF, OWN)
    query(page, panel, "cAFe", REEF)
    query(page, panel, "PINon", OWN)
    query(page, panel, "invented")  # In the port and saved note only, never in a spot name.
    query(page, panel, "zzquartz")
    query(page, panel, "", *ALL)


def choice(panel, label, count):
    pat = re.compile(r"^\s*" + re.escape(label) + r"\s*[\[(]?\s*" +
                     str(count) + r"\s*[\])]?\s*$", re.I)
    control = panel.locator('button:visible, [role="tab"]:visible, [role="button"]:visible').filter(
        has_text=pat)
    expect(control, f"25 requires counted control {label} ({count})").to_be_visible()
    return control


def filters(ctx, page, panel, errors):
    all_button = choice(panel, "All", 3)
    app = choice(panel, "App spots", 2)
    mine = choice(panel, "My spots", 1)
    box = search(panel)
    for button in (all_button, app, mine):
        if button.bounding_box()["y"] < box.bounding_box()["y"] + box.bounding_box()["height"] - 1:
            raise AssertionError("counted filters must sit under Find a spot")
    names(panel, *ALL)
    app.tap()
    names(panel, REEF, BANK)
    query(page, panel, "reef", REEF)
    query(page, panel, "", REEF, BANK)
    mine.tap()
    names(panel, OWN)
    query(page, panel, "reef", OWN)
    query(page, panel, "bank")
    query(page, panel, "", OWN)
    all_button.tap()
    query(page, panel, "reef", REEF, OWN)
    query(page, panel, "", *ALL)
    mine.tap()
    names(panel, OWN)
    page.locator("#hbar [data-bar=home]").tap()
    panel = enter(page)
    names(panel, OWN)
    # Close the only tab, keep this disposable origin's local storage, open a new session.
    page.close()
    page, panel = opening(ctx, errors)
    choice(panel, "All", 3)
    names(panel, *ALL)


def run(browser, web, check, enabled=True):
    seed = [{"name": key, "value": json.dumps(value)} for key, value in SEED.items()]
    ctx = browser.new_context(
        offline=True, service_workers="block", accept_downloads=False,
        storage_state={"cookies": [], "origins": [{"origin": ORIGIN, "localStorage": seed}]},
        is_mobile=True, has_touch=True, viewport={"width": 390, "height": 844},
        device_scale_factor=2, timezone_id="America/Los_Angeles", locale="en-US",
    )
    errors = []
    try:
        ctx.set_default_timeout(4500)
        ctx.route("**/*", lambda route: intercept(web, route, enabled))
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        page, panel = opening(ctx, errors)
        check(ctx, page, panel, errors)
    except Exception as exc:
        if errors:
            raise AssertionError(f"{exc} | page errors: " + " | ".join(errors)) from exc
        raise
    finally:
        ctx.close()
    if errors:
        raise AssertionError("page errors: " + " | ".join(errors))


PIN = OWN
HAZ = "Copper Bell"
IN_AREA = "Indigo Fold"
MARKS = [
    dict(SEED["sfc.marks"][0]),
    dict(id="mcopper02", name=HAZ, type="hazard", lat=33.075, lon=-118.35,
         t=NOW.isoformat(), note="Invented obstruction"),
    dict(id="mindigo03", name=IN_AREA, type="pin", lat=33.75, lon=-118.85,
         t=NOW.isoformat(), note="Invented sheltered point"),
]
ORDER = [REEF, PIN, HAZ, BANK, IN_AREA]
GO = re.compile(r"^\s*Go\s*to\b", re.I)
STAMP = NOW.strftime("%Y-%m-%dT%H:00:00Z")


def packed(value):
    return "i8:" + b64encode(bytes([value]) * 9).decode("ascii")


# Match the chart's 3 x 3 grid. 50 cm/s rounds to 1.0 kn in the list.
CURRENTS = dict(built=STAMP, grids=[
    dict(name="2 km", lat0=32, lon0=-119, dlat=1, dlon=1, nx=3, ny=3,
         nowEnd=STAMP, dayEnd=STAMP, nu=packed(50), nv=packed(0),
         du=packed(50), dv=packed(0), cellsNow=9, cellsDay=9)
])


def row(panel, name):
    title = panel.locator(ROWS).filter(has_text=re.compile("^" + re.escape(name) + "$"))
    item = title.locator("xpath=ancestor::li[1]")
    expect(title, f"visible named spot {name}").to_be_visible()
    expect(item).to_have_count(1)
    return item


def go_control(box):
    return box.locator("button[data-nav]:visible, #goIt:visible").or_(
        box.get_by_role("button", name=GO)).or_(box.get_by_role("link", name=GO))


def can_go(box):
    go = go_control(box)
    expect(go).to_be_visible()
    expect(go).to_be_enabled()


def no_go(box):
    expect(go_control(box), "hazard must offer no Go to").to_have_count(0)
    expect(box).not_to_contain_text(re.compile(r"\bGo\s*to\b", re.I), use_inner_text=True)


def open_water(panel):
    # The app suppresses all Go to buttons without a usable reserve map.
    can_go(row(panel, REEF))
    normal = row(panel, PIN)
    can_go(normal)
    return normal


def readings(ctx, page, panel, errors):
    normal = open_water(panel)
    expect(panel.locator(ROWS)).to_have_text(ORDER)
    for name in (PIN, HAZ, IN_AREA):
        expect(row(panel, name)).to_contain_text("Your spot", use_inner_text=True)
    for name in (REEF, BANK):
        expect(row(panel, name)).not_to_contain_text("Your spot", use_inner_text=True)
    for item, distance, minutes in ((row(panel, REEF), "3.0", 9), (normal, "6.0", 18)):
        expect(item).to_contain_text(f"{distance} nm", use_inner_text=True)
        expect(item).to_contain_text(f"{minutes} min", use_inner_text=True)
        expect(item.locator(".v:visible")).to_have_text("61.3\u00b0")
        expect(item).to_contain_text(re.compile(r"Current [^\n]*1\.0 kn"), use_inner_text=True)
    note = row(panel, IN_AREA).locator(".spnote:visible")
    expect(note.filter(has_text="Inside Invented Reserve: No fishing")).to_be_visible()


def hide_from_log(page):
    page.locator("#hbar [data-bar=log]").tap()
    page.locator("#hlogTabs [data-lt=spots]").tap()
    log = page.locator("#hlogSpots")
    expect(log).to_contain_text(PIN, use_inner_text=True)
    log.locator("[data-sa=more]").tap()
    hide = page.locator("#hideBtn")
    expect(hide).to_have_text("Hide my stuff")
    hide.tap()
    expect(hide).to_have_text("Show my stuff")
    page.locator("#sheetClose").tap()
    expect(page.locator("#sheet")).to_have_attribute("data-state", "closed")
    page.locator("#brandHome").tap()
    return enter(page)


def hidden(ctx, page, panel, errors):
    names(panel, *ORDER)
    choice(panel, "All", 5)
    choice(panel, "My spots", 3)
    query(page, panel, "pinon", PIN)
    query(page, panel, "", *ORDER)
    panel = hide_from_log(page)
    names(panel, REEF, BANK)
    choice(panel, "All", 2)
    choice(panel, "App spots", 2)
    leak = re.compile(r"my spots|your spots?|\b3 (?:own|personal|saved) spots|"
                      r"\b(?:3|5) spots\b|" + "|".join(map(re.escape, (PIN, HAZ, IN_AREA))), re.I)
    expect(panel).not_to_contain_text(leak, use_inner_text=True)
    stray = panel.get_by_text(re.compile(r"^\s*[\[(]?[35][\])]?\s*$"))
    expect(stray.and_(panel.locator(":visible"))).to_have_count(0)
    for role in ("button", "tab", "link"):
        expect(panel.get_by_role(role, name=leak)).to_have_count(0)
    for term in ("pinon", "copper", "indigo"):
        query(page, panel, term)
    query(page, panel, "reef", REEF)


def empty(ctx, page, panel, errors):
    names(panel, REEF, BANK)
    choice(panel, "My spots", 0).tap()
    expect(panel.locator(ROWS)).to_have_count(0)
    expect(panel.get_by_text(EMPTY, exact=True)).not_to_be_visible()
    # Require an actual saving action or instructions, not merely a zero count.
    guidance = re.compile(r"\b(?:save (?:a |your (?:first )?|this )?spot|mark it|"
                          r"tap (?:and hold |on )?(?:the |a )?map|drop a pin)\b", re.I)
    expect(panel, "empty My spots needs saving guidance").to_contain_text(
        guidance, use_inner_text=True)
    choice(panel, "All", 2).tap()
    names(panel, REEF, BANK)


def thousand():
    return [dict(id=f"mshoal{i:04d}", name=f"Test shoal {i:04d}", type="pin",
                 lat=33.01 + (i // 40) * .002, lon=-118.49 + (i % 40) * .002,
                 t=NOW.isoformat()) for i in range(1000)]


def original(ctx, page, panel, errors):
    names(panel, REEF, BANK)
    expect(panel.locator("#spotFind")).to_have_count(0)


def volume(ctx, page, panel, errors):
    choice(panel, "My spots", 1000).tap()
    expect(panel.locator(ROWS)).to_have_count(1000)
    query(page, panel, "0999", "Test shoal 0999")


def main():
    web = Path(__file__).resolve().parents[1] / "web"
    with sync_playwright() as pw, patch.dict(DATA, {"data/currents.json": CURRENTS}):
        browser = pw.chromium.launch(headless=True)
        try:
            run(browser, web, original, enabled=False)
            print("PASS disabled", flush=True)
            for check, marks in ((live, [MARKS[0]]), (filters, [MARKS[0]]),
                                 (readings, MARKS), (hidden, MARKS), (empty, []),
                                 (volume, thousand())):
                with patch.dict(SEED, {"sfc.marks": marks}):
                    run(browser, web, check)
                print("PASS", check.__name__, flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
