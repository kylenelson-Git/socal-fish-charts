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
    if path == "app.js":
        code = (web / path).read_text(encoding="utf-8")
        # Test the real defaults in both builds. Only the switch-off case is simulated.
        for flag in ("safeDeletes", "defaultSpots"):
            pattern = r"(\b" + flag + r"\s*:\s*)(?:true|!0)\b"
            assert len(re.findall(pattern, code)) == 1, flag
            if not enabled:
                code = re.sub(pattern, r"\g<1>false", code)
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


def load_spots_app(page):
    # Opening the full app can outlast the 4.5 s tap budget on a slow phone.
    # Wait for the chart and saved marks before the first tap in each profile.
    page.clock.set_fixed_time(NOW)
    page.goto(ORIGIN + "/index.html", wait_until="domcontentloaded", timeout=60000)
    page.locator("body[data-ready='1']").wait_for(state="attached", timeout=60000)


def opening(ctx, errors, first=REEF):
    page = ctx.new_page()
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    load_spots_app(page)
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


def profile(browser, web, enabled, *, downloads=False):
    seed = [{"name": key, "value": json.dumps(value)} for key, value in SEED.items()]
    ctx = browser.new_context(
        offline=True, service_workers="block", accept_downloads=downloads,
        storage_state={"cookies": [], "origins": [{"origin": ORIGIN, "localStorage": seed}]},
        is_mobile=True, has_touch=True, viewport={"width": 390, "height": 844},
        device_scale_factor=2, timezone_id="America/Los_Angeles", locale="en-US",
    )
    ctx.set_default_timeout(4500)
    ctx.route("**/*", lambda route: intercept(web, route, enabled))
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    return ctx


def run(browser, web, check, enabled=True):
    ctx = profile(browser, web, enabled)
    errors = []
    try:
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
    # A built-in spot needs a usable reserve map for Go to.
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
        expect(item.locator(".v:visible")).to_have_text("61.5\u00b0")
        expect(item).to_contain_text(re.compile(r"Current [^\n]*1\.0 kn"), use_inner_text=True)
    note = row(panel, IN_AREA).locator(".spnote:visible")
    expect(note.filter(has_text="Inside Invented Reserve: No fishing")).to_be_visible()


def hide_from_log(page):
    page.locator("#hbar [data-bar=log]").tap()
    page.locator("#hlogTabs [data-lt=spots]").tap()
    log = page.locator("#hlogSpots")
    expect(log).to_contain_text(PIN, use_inner_text=True)
    # Watch the first frame, before Playwright waits for a stable tap target.
    log.evaluate("""el => {
        window.hideOpening = new Promise(resolve => el.addEventListener('click', () => {
            requestAnimationFrame(() => {
                const sheet = document.querySelector('#sheet'), hide = document.querySelector('#hideBtn');
                const r = hide.getBoundingClientRect();
                const hit = document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
                resolve({top:r.top, onTarget:hide.contains(hit),
                    moving:sheet.getAnimations().some(a => a.transitionProperty === 'transform')});
            });
        }, {once:true, capture:true}));
    }""")
    log.locator("[data-sa=more]").tap()
    opening = page.evaluate("window.hideOpening")
    assert opening["onTarget"] and not opening["moving"], opening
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
    # A single tap rebuilds all 1,000 rows. Wait for it to finish, never tap twice.
    choice(panel, "My spots", 1000).tap(timeout=30000)
    expect(panel.locator(ROWS)).to_have_count(1000)
    query(page, panel, "0999", "Test shoal 0999")


def button(page, name):
    return page.get_by_role('button', name=name, exact=True)


def edit(page, panel, name):
    panel.locator('button[data-spot]').filter(has_text=name).first.tap()
    card = page.locator('#readout')
    if not button(card, 'Edit').is_visible():
        card.locator('#rdMore').tap()
    button(card, 'Edit').tap()
    field = page.get_by_role('textbox', name='Name', exact=True)
    expect(field).to_have_value(name)
    return field


def deletion(ctx, page, panel, errors):
    field = edit(page, panel, REEF)
    field.fill(ALIAS)
    page.get_by_role('textbox', name='Your note', exact=True).fill('Invented echo')
    button(page, 'Save changes').tap()
    expect(field).not_to_be_visible()
    page.close()
    page, panel = opening(ctx, errors, ALIAS)
    edit(page, panel, ALIAS)
    button(page, 'Delete').tap()
    prompt = page.get_by_role('dialog', name='Delete ' + ALIAS + '?', exact=True)
    expect(button(prompt, 'Delete')).to_be_disabled()
    button(prompt, 'Delete').tap()
    expect(prompt).not_to_be_visible()
    page, panel = reopen(ctx, page, errors)
    expect(panel.locator('[data-spot=cafe01]')).to_have_count(0)
    button(panel, 'Bring back').first.tap()
    expect(panel.locator('[data-spot=cafe01] .spn')).to_have_text(ALIAS)
    edit(page, panel, ALIAS)
    expect(page.get_by_role('textbox', name='Your note', exact=True)).to_have_value('Invented echo')


def owned(ctx, page, panel, errors):
    field = edit(page, panel, OWN)
    field.fill('New pin')
    button(page, 'Save changes').tap()
    expect(field).not_to_be_visible()
    saved = page.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))")
    assert len(saved) == 1 and saved[0]['id'] == SEED['sfc.marks'][0]['id'] and (saved[0]['name'] == 'New pin'), saved
    assert saved[0]['note'] == 'Invented'


def conflict(ctx, page, panel, errors):
    peer, peer_panel = opening(ctx, errors)
    field = edit(peer, peer_panel, REEF)
    field.fill('No resurrection')
    page.bring_to_front()
    edit(page, panel, REEF)
    button(page, 'Delete').tap()
    button(page.get_by_role('dialog', name='Delete ' + REEF + '?'), 'Delete').tap()
    expect(page.get_by_role('dialog', name='Delete ' + REEF + '?')).not_to_be_visible()
    peer.bring_to_front()
    if field.is_visible():
        button(peer, 'Save changes').tap()
    expect(peer.locator('#placeEditor [role=alert]')).to_contain_text('reopen')
    expect(peer_panel.locator('[data-spot=cafe01]')).to_have_count(0)
    assert 'No resurrection' not in peer.evaluate("localStorage.getItem('sfc.spotChanges')||''")


def invalid(ctx, page, panel, errors):
    field = edit(page, panel, REEF)
    field.fill('Do not store')
    page.get_by_label('Latitude', exact=True).fill('33abc')
    button(page, 'Save changes').tap()
    expect(field).to_be_visible()
    expect(page.get_by_role('dialog')).to_contain_text(re.compile('position|latitude', re.I))
    assert 'Do not store' not in page.evaluate("localStorage.getItem('sfc.spotChanges')||''")


def reopen(ctx, page, errors):
    page.close()
    page = ctx.new_page()
    page.on('pageerror', lambda ex: errors.append(str(ex)))
    load_spots_app(page)
    return (page, enter(page))


def remove(page, panel, name):
    edit(page, panel, name)
    button(page, 'Delete').tap()
    prompt = page.get_by_role('dialog', name='Delete ' + name + '?', exact=True)
    button(prompt, 'Delete').tap()
    expect(prompt).not_to_be_visible()


def restore_all(ctx, page, panel, errors):
    for name in [BANK, REEF]:
        remove(page, panel, name)
        page, panel = reopen(ctx, page, errors)
        expect(panel.locator(ROWS).filter(has_text=name)).to_have_count(0)
    names(panel, OWN)
    expect(button(panel, 'Bring back')).to_have_count(2)
    button(panel, 'Bring both back').tap()
    names(panel, *ALL)
    page, panel = reopen(ctx, page, errors)
    names(panel, *ALL)


def personal(ctx, page, panel, errors):
    remove(page, panel, OWN)
    page, panel = reopen(ctx, page, errors)
    names(panel, REEF, BANK)
    choice(panel, 'My spots', 0).tap()
    button(panel, 'Recently deleted').tap()
    box = page.locator('#hlogRecent')
    expect(box).to_be_visible()
    expect(box).to_contain_text(OWN)
    button(box, 'Bring back').tap()
    page.wait_for_function("() => JSON.parse(localStorage.getItem('sfc.marks')||'[]').some(x=>x.id==='mpinon01')")
    expect(box.locator('[data-bring]')).to_have_count(0)
    page, panel = reopen(ctx, page, errors)
    names(panel, *ALL)
    assert page.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))") == SEED['sfc.marks']


def round_trip(ctx, page, panel, errors):
    field = edit(page, panel, REEF)
    field.fill(ALIAS)
    button(page, 'Save changes').tap()
    expect(field).not_to_be_visible()
    page, panel = reopen(ctx, page, errors)
    remove(page, panel, BANK)
    raw = page.evaluate('sfcT.links.backup()')
    obj = json.loads(raw)
    assert obj.get('spotChanges') and len(obj['spotChanges']) == 2, 'missing edits in export'
    page.evaluate("localStorage.removeItem('sfc.spotChanges')")
    page, panel = reopen(ctx, page, errors)
    names(panel, *ALL)
    page.evaluate('text => sfcT.imp.restore(text)', raw)
    names(panel, ALIAS, OWN)
    page, panel = reopen(ctx, page, errors)
    names(panel, ALIAS, OWN)
    x = next((z for z in obj['spotChanges'] if z['id'] == 'cafe01'))
    x['name'] = 'Older edit'
    obj['spotChanges'].append(dict(x, id='other'))
    page.evaluate('text => sfcT.imp.restore(text)', json.dumps(obj))
    names(panel, ALIAS, OWN)
    assert sorted((x['id'] for x in page.evaluate("JSON.parse(localStorage.getItem('sfc.spotChanges'))"))) == ['amber02', 'cafe01']
    del obj['spotChanges']
    page.evaluate('text => sfcT.imp.restore(text)', json.dumps(obj))
    names(panel, ALIAS, OWN)


def bad_file(ctx, page, panel, errors):
    obj = json.loads(page.evaluate('sfcT.links.backup()'))
    row = dict(id='cafe01', original=REEF, base=[33.15, -118.35], name='Bad', at=[33.16, -118.35])
    obj['spotChanges'] = [dict(row, at=[65, 51]), dict(row, id='amber02', base=[33.16, -118.35], at=[33.17, -118.35]), dict(row, id='unknown')]
    page.evaluate('text => sfcT.imp.restore(text)', json.dumps(obj))
    names(panel, *ALL)
    assert not page.evaluate("JSON.parse(localStorage.getItem('sfc.spotChanges')||'[]')")
    obj['spotChanges'] = [row]
    page.evaluate('text => sfcT.imp.restore(text)', json.dumps(obj))
    names(panel, 'Bad', BANK, OWN)


def map_draft(ctx, page, panel, errors):
    edit(page, panel, REEF)
    button(page, 'Move it on the map').tap()
    cross = page.locator('#placeCross')
    expect(cross).to_be_visible()
    page.mouse.move(184, 347)
    page.mouse.down()
    page.mouse.move(160, 320, steps=8)
    page.mouse.up()
    page.wait_for_timeout(500)
    button(page, 'Use center').tap()
    expect(cross).to_have_count(0)
    latitude = page.get_by_role('textbox', name='Latitude', exact=True)
    assert abs(float(latitude.input_value()) - 33.15) > 1e-05, latitude.input_value()
    assert not page.evaluate("localStorage.getItem('sfc.spotChanges')")
    button(page, 'Cancel').tap()
    assert not page.evaluate("localStorage.getItem('sfc.spotChanges')")


def ambiguous_edits(ctx, page, panel, errors):
    row = dict(id="cafe01", original=REEF, base=[33.15, -118.35], note="Keep my note")
    for rows in ([row, dict(row, deleted=True)], [dict(row, future=1)]):
        field = edit(page, panel, BANK)
        field.fill("Do not replace the list")
        raw = json.dumps(rows, indent=2)
        page.evaluate("s => localStorage.setItem('sfc.spotChanges', s)", raw)
        button(page, "Save changes").tap()
        expect(page.get_by_role("alert").filter(has_text="Some of your spot edits couldn’t be read, so nothing was changed. Please tell us in Settings, Send feedback.")).to_be_visible()
        expect(field).to_be_visible()
        assert page.evaluate("localStorage.getItem('sfc.spotChanges')") == raw
        page, panel = reopen(ctx, page, errors)


def ambiguous_conversion(ctx, page, panel, errors):
    retired = dict(id="former03", original="Former bank", base=[33.12, -118.31], note="Keep me")
    row = dict(id="cafe01", original=REEF, base=[33.15, -118.35], note="Keep my note")
    for rows in ([row, dict(row, deleted=True)], [dict(row, future=1)]):
        raw = json.dumps([retired, *rows], indent=2)
        page.evaluate("s => localStorage.setItem('sfc.spotChanges', s)", raw)
        before = page.evaluate("localStorage.getItem('sfc.marks')")
        page, panel = reopen(ctx, page, errors)
        expect(page.locator("#toast .toastError")).to_contain_text("Some of your spot edits couldn’t be read, so nothing was changed. Please tell us in Settings, Send feedback.")
        assert page.evaluate("localStorage.getItem('sfc.spotChanges')") == raw
        assert page.evaluate("localStorage.getItem('sfc.marks')") == before


def storage(ctx, page, panel, errors):
    edit(page, panel, BANK)
    page.evaluate("() => {const saved=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(k==='sfc.spotChanges')throw new DOMException('Full','QuotaExceededError'); return saved.call(this,k,v)}}")
    button(page, 'Delete').tap()
    prompt = page.get_by_role('dialog', name='Delete ' + BANK + '?', exact=True)
    button(prompt, 'Delete').tap()
    expect(prompt).not_to_be_visible()
    expect(page.get_by_role('alert').filter(has_text='storage')).to_be_visible()
    page, panel = reopen(ctx, page, errors)
    names(panel, *ALL)


def near_label(ctx, page, panel, errors):
    name = edit(page, panel, REEF)
    name.fill(ALIAS)
    page.get_by_role('textbox', name='Latitude', exact=True).fill('33.16')
    page.get_by_role('textbox', name='Your note', exact=True).fill('Private note sample')
    button(page, 'Save changes').tap()
    expect(name).not_to_be_visible()
    report = page.evaluate('sfcT.num.cond(33.15,-118.35)')
    assert report['spot'] == {'n': REEF, 'nm': 0}
    assert ALIAS not in json.dumps(report, ensure_ascii=False)
    assert 'Private note sample' not in json.dumps(report)
    page.close()
    page, panel = opening(ctx, errors, ALIAS)
    for term in ['cafe', 'opal']:
        query(page, panel, term, ALIAS)


def warning(ctx, page, panel, errors):
    edit(page, panel, REEF)
    button(page, 'Delete').tap()
    prompt = page.get_by_role('dialog', name='Delete ' + REEF + '?', exact=True)
    expect(prompt).to_contain_text('Keep the boat clear')
    expect(prompt).to_contain_text('goes with it')
    button(prompt, 'Keep it').tap()
    expect(prompt).not_to_be_visible()
    expect(page.get_by_role('textbox', name='Name', exact=True)).to_be_visible()
    page, panel = reopen(ctx, page, errors)
    names(panel, *ALL)


def change_default(page, panel, label, latitude=None):
    field = edit(page, panel, REEF)
    field.fill(label)
    if latitude is not None:
        page.get_by_role("textbox", name="Latitude", exact=True).fill(latitude)
    button(page, "Save changes").tap()
    expect(field).not_to_be_visible()


def retired_recovery(ctx, page, panel, errors):
    # The catalog changed while a personalized default was in Deleted spots.
    catalog = DATA["data/spots.json"]
    _, bank = catalog["spots"]
    name = edit(page, panel, REEF)
    name.fill(ALIAS)
    page.get_by_role("textbox", name="Latitude", exact=True).fill("33.16")
    page.get_by_role("textbox", name="Your note").fill("Invented note")
    button(page, "Save changes").tap()
    expect(name).not_to_be_visible()
    page, panel = reopen(ctx, page, errors)
    remove(page, panel, ALIAS)
    with patch.dict(catalog, {"spots": [bank]}):
        page, panel = reopen(ctx, page, errors)
        names(panel, BANK, OWN)
        gone = panel.locator("#spotListEnd")
        expect(gone).to_contain_text(ALIAS)
        button(gone, "Bring back").tap()
        names(panel, BANK, OWN, ALIAS)
        expect(gone).not_to_contain_text(ALIAS)
        page, panel = reopen(ctx, page, errors)
        names(panel, BANK, OWN, ALIAS)
        saved = page.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))")
        pins = [m for m in saved if m.get("fromDefault") == "cafe01"]
        assert len(pins) == 1
        pin = pins[0]
        assert (pin["name"], pin["lat"], pin["lon"], pin["note"]) == (ALIAS, 33.16, -118.35, "Invented note")


def catalog_cycle(ctx, page, panel, errors):
    # A catalog ID can return. An earlier conversion must not consume a new edit.
    catalog = DATA["data/spots.json"]
    _, bank = catalog["spots"]
    for label in ("First private name", "Second private name"):
        change_default(page, panel, label)
        with patch.dict(catalog, {"spots": [bank]}):
            page, panel = reopen(ctx, page, errors)
            expect(panel.locator(ROWS).filter(has_text=label)).to_be_visible()
        page, panel = reopen(ctx, page, errors)
    names(panel, *ALL, "First private name", "Second private name")
    pins = page.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))")
    assert len({pin["id"] for pin in pins}) == 3


def interrupted_conversion(ctx, page, panel, errors):
    catalog = DATA["data/spots.json"]
    _, bank = catalog["spots"]
    change_default(page, panel, ALIAS)
    ctx.add_init_script("""(() => {
      const set = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key, value) {
        if (key === 'sfc.spotChanges' && localStorage.getItem('test.pause')) {
          throw new DOMException('Full', 'QuotaExceededError');
        }
        return set.call(this, key, value);
      };
    })()""")
    page.evaluate("localStorage.setItem('test.pause', '1')")
    with patch.dict(catalog, {"spots": [bank]}):
        page, panel = reopen(ctx, page, errors)
        names(panel, ALIAS, OWN, BANK)
        assert page.evaluate("JSON.parse(localStorage.getItem('sfc.spotChanges')).length") == 1
        before = page.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))")
        page.evaluate("localStorage.removeItem('test.pause')")
        page, panel = reopen(ctx, page, errors)
        names(panel, ALIAS, OWN, BANK)
        page.wait_for_function("() => !JSON.parse(localStorage.getItem('sfc.spotChanges') || '[]').length")
        assert page.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))") == before


def catalog_move(ctx, page, panel, errors):
    # The angler moved less than 2 nm. A later catalog correction moves the reference farther away.
    change_default(page, panel, ALIAS, "33.16")
    catalog = DATA["data/spots.json"]
    first, bank = catalog["spots"]
    with patch.dict(catalog, {"spots": [dict(first, lat=33.21), bank]}):
        page, panel = reopen(ctx, page, errors)
        panel.locator("[data-spot=cafe01]").tap()
        card = page.locator("#readout")
        button(card, "Keep mine").tap()
        expect(button(card, "Keep mine")).not_to_be_visible()
        page, panel = reopen(ctx, page, errors)
        name = edit(page, panel, ALIAS)
        latitude = page.get_by_role("textbox", name="Latitude", exact=True)
        expect(latitude).to_have_value("33.16")
        name.fill("My updated name")
        button(page, "Save changes").tap()
        expect(name).not_to_be_visible()
        page, panel = reopen(ctx, page, errors)
        names(panel, "My updated name", OWN, BANK)
        panel.locator("[data-spot=cafe01]").tap()
        expect(page.locator("#readout")).not_to_contain_text("We corrected this spot")
        button(page.locator("#readout"), "Edit").tap()
        latitude = page.get_by_role("textbox", name="Latitude", exact=True)
        latitude.fill("33.14")
        button(page, "Save changes").tap()
        expect(button(page, "Save as my spot")).to_be_visible()


def accepted_position(ctx, page, panel, errors):
    # Restore into an empty test store after a correction, then correct the catalog again.
    catalog = DATA["data/spots.json"]
    first, bank = catalog["spots"]
    change_default(page, panel, ALIAS, "33.16")
    with patch.dict(catalog, {"spots": [dict(first, lat=33.21), bank]}):
        page, panel = reopen(ctx, page, errors)
        panel.locator("[data-spot=cafe01]").tap()
        card = page.locator("#readout")
        button(card, "Keep mine").tap()
        expect(button(card, "Keep mine")).not_to_be_visible()
        contents = page.evaluate("sfcT.links.backup()")
        page.evaluate("localStorage.removeItem('sfc.spotChanges')")
        page, panel = reopen(ctx, page, errors)
        names(panel, *ALL)
        page.evaluate("text => sfcT.imp.restore(text)", contents)
        names(panel, ALIAS, OWN, BANK)
        card = page.locator("#readout")
        panel.locator("[data-spot=cafe01]").tap()
        expect(card).to_contain_text("Edited by you")
        expect(button(card, "Keep mine")).to_have_count(0)
    with patch.dict(catalog, {"spots": [dict(first, lat=33.22), bank]}):
        page, panel = reopen(ctx, page, errors)
        panel.locator("[data-spot=cafe01]").tap()
        card = page.locator("#readout")
        button(card, "Use ours").tap()
        expect(button(card, "Use ours")).not_to_be_visible()
        page, panel = reopen(ctx, page, errors)
        edit(page, panel, ALIAS)
        expect(page.get_by_role("textbox", name="Latitude", exact=True)).to_have_value("33.22")


def mexico_note(ctx, page, panel, errors):
    item = row(panel, PIN)
    expect(item).to_contain_text("Mexican waters: fishing permit", use_inner_text=True)
    can_go(item)
    item.locator("[data-spot]").tap()
    card = page.locator("#readout")
    expect(card.locator("#rdName")).to_contain_text(PIN)
    expect(card).to_contain_text("Mexican waters", use_inner_text=True)
    expect(card).to_contain_text("Mexican fishing permit", use_inner_text=True)
    expect(card.locator("#goIt")).to_be_visible()


def saved_navigation(ctx, page, panel, errors, missing, source):
    name = PIN if missing else IN_AREA
    target = MARKS[0 if missing else 2]
    notice = "reserve map hasn’t loaded" if missing else "Invented Reserve"
    if source == "button":
        item = row(panel, name)
        expect(panel if missing else item).to_contain_text(notice, use_inner_text=True)
        can_go(item)
        go_control(item).tap()
        page.wait_for_function("() => !!localStorage.getItem('sfc.navTo')")
        course = page.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
        assert course["name"] == name and (course["lat"], course["lon"]) == (target["lat"], target["lon"])
        return
    if source == "pin":
        page.evaluate("""point => {
            window.sfcHome('show', 'map');
            sfcT.map.setView(point, 13, {animate:false});
        }""", [target["lat"], target["lon"]])
        # Tap the actual pin at the map center, not a point on the underlying chart.
        page.wait_for_function("""() => [...document.querySelectorAll('.leaflet-marker-icon .mk.pin')].some(e => {
            const r = e.getBoundingClientRect();
            return Math.abs(r.left + r.width/2 - innerWidth/2) < 12 && Math.abs(r.top + r.height/2 - innerHeight/2) < 12;
        })""")
        page.touchscreen.tap(195, 422)
    else:
        row(panel, name).locator("[data-spot]").tap()
    card = page.locator("#readout")
    expect(card.locator("#rdName")).to_contain_text(name)
    expect(card).to_contain_text(notice, use_inner_text=True)
    expect(card.locator("#goIt")).to_be_visible()
    if not card.locator("#routeIt").is_visible():
        card.locator("#rdMore").tap()
    card.locator("#routeIt").tap()
    expect(page.locator("#routebar")).to_be_visible()


def blocked_navigation(ctx, page, panel, errors):
    # Neither list row offers a shortcut. Only the saved mark keeps navigation in its panel.
    for label in (HAZ, REEF):
        item = row(panel, label)
        no_go(item)
        item.locator("[data-spot]").tap()
        card = page.locator("#readout")
        expect(card.locator("#rdName")).to_contain_text(label)
        if label == HAZ:
            expect(card).to_contain_text("Hazard", use_inner_text=True)
            can_go(card)
            route = card.locator("#routeIt")
            if not route.is_visible():
                card.locator("#rdMore").tap()
            expect(route).to_be_visible()
            expect(route).to_be_enabled()
            page, panel = reopen(ctx, page, errors)
        else:
            expect(card.locator("#goIt, #routeIt"), "closed or unchecked built-in spot").to_have_count(0)


def run_saved_navigation(browser, web):
    for missing in (False, True):
        data = {"data/mpa.json": {"areas": []}} if missing else {}
        with patch.dict(DATA, data), patch.dict(SEED, {"sfc.marks": MARKS, "sfc.test": 1}):
            catalog = DATA["data/spots.json"]
            reef, bank = catalog["spots"]
            with patch.dict(catalog, {"spots": [dict(reef, lat=33.76, lon=-118.85), bank]}):
                run(browser, web, blocked_navigation)
                print("PASS blocked navigation", "missing" if missing else "reserve", flush=True)
            for source in ("button", "list", "pin"):
                def check(ctx, page, panel, errors):
                    saved_navigation(ctx, page, panel, errors, missing, source)
                run(browser, web, check)
                print("PASS saved navigation", "missing" if missing else "reserve", source, flush=True)


def safari_copy(browser, web):
    """Transfer invented marks through the two Settings controls in isolated profiles."""
    errors = []
    hint = "Saved some in Safari?"

    def start(ctx):
        page = ctx.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        load_spots_app(page)
        return page

    def mine(page):
        page.locator("#tiles [data-go=log]").tap()
        page.locator("#hlogTabs [data-lt=spots]").tap()
        return page.locator("#hlogSpots")

    with patch.dict(SEED, {"sfc.marks": []}), profile(browser, web, True) as dest:
        tab = start(dest)
        expect(mine(tab)).to_contain_text("No spots saved yet")
        expect(tab.locator("#hlogSpots")).not_to_contain_text(hint)
        tab.close()
        dest.add_init_script("Object.defineProperty(navigator, 'standalone', {value:true})")
        home = start(dest)
        panel = mine(home)
        expect(panel.locator("h2")).to_have_text("No spots saved here yet")
        expect(panel).to_contain_text(hint)
        expect(panel).to_contain_text("1. In Safari, open Settings, Back up everything.")
        expect(panel).to_contain_text("2. Here, open Settings, Restore a backup, and choose that file.")
        for action in ("save", "add", "more", "recent"):
            expect(panel.locator(f"[data-sa={action}]")).to_be_visible()

        wanted = MARKS[:2]
        with patch.dict(SEED, {"sfc.marks": wanted}), profile(browser, web, True, downloads=True) as source:
            safari = start(source)
            safari.locator("#tiles [data-go=settings]").tap()
            with safari.expect_download() as download:
                safari.locator("#setBackup").tap()
            data = download.value.path().read_bytes()
            assert json.loads(data)["marks"] == wanted
            assert safari.evaluate("JSON.parse(localStorage['sfc.marks'])") == wanted

        assert home.evaluate("JSON.parse(localStorage['sfc.marks'])") == []
        home.locator("#hbar [data-bar=home]").tap()
        home.locator("#tiles [data-go=settings]").tap()
        for count in (2, 0):
            with home.expect_file_chooser() as picked:
                home.locator("#setRestore").tap()
            picked.value.set_files({"name": "example.json", "mimeType": "application/json", "buffer": data})
            expect(home.locator("#toast")).to_contain_text(f"Restored {count} marks")
            assert home.evaluate("JSON.parse(localStorage['sfc.marks'])") == wanted
        home.locator("#setClose").tap()
        panel = mine(home)
        for mark in wanted:
            expect(panel).to_contain_text(mark["name"])
        expect(panel).not_to_contain_text(hint)
        assert not errors, errors


def main():
    web = Path(__file__).resolve().parents[1] / "web"
    with sync_playwright() as pw, patch.dict(DATA, {"data/currents.json": CURRENTS}):
        browser = pw.chromium.launch(headless=True)
        try:
            safari_copy(browser, web)
            print("PASS Home Screen empty state and two-profile spot transfer", flush=True)
            with patch.dict(DATA["data/spots.json"], {"boundary": [[32.5, -117], [32.5, -119]]}), \
                    patch.dict(SEED, {"sfc.marks": [dict(MARKS[0], lat=32.36)]}):
                run(browser, web, mexico_note)
                print("PASS saved spot permit on list and map", flush=True)
            run_saved_navigation(browser, web)
            run(browser, web, original, enabled=False)
            print("PASS disabled", flush=True)
            for check, marks in ((live, [MARKS[0]]), (filters, [MARKS[0]]),
                                 (readings, MARKS), (hidden, MARKS), (empty, []),
                                 (volume, thousand())):
                with patch.dict(SEED, {"sfc.marks": marks}):
                    run(browser, web, check)
                print("PASS", check.__name__, flush=True)
            with patch.dict(SEED, {"sfc.test": 1}):
                for check in (personal, deletion, restore_all, conflict, owned, invalid,
                              storage, ambiguous_edits, ambiguous_conversion, map_draft, near_label, round_trip, bad_file,
                              retired_recovery, catalog_cycle, catalog_move, interrupted_conversion, accepted_position):
                    run(browser, web, check)
                    print("PASS", check.__name__, flush=True)
                with patch.dict(DATA["data/spots.json"]["spots"][0], {"note": "Keep the boat clear of the test post."}):
                    run(browser, web, warning)
                    print("PASS warning", flush=True)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
