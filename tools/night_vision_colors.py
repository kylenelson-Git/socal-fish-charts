"""Measure rendered Night vision colors in offline Chromium.

Run python -B tools/night_vision_colors.py from a source or compressed app.
All positions, chart tiles, readings and log selections are invented. No network or saved screenshots.
"""
import json
import math
import re
import struct
import sys
import time
import traceback
import zlib
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://synthetic.test/"
NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
DAY = NOW.date().isoformat()
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
DATA = {
    "data/spots.json": dict(ports=[dict(n="Test Pier", lat=33.2, lon=-117.8, out=0, z=[])], spots=[]),
    "data/app.json": dict(built=NOW.isoformat(), days=[DAY], sdays=[],
                          grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
                          temp="t8:" + "Wlpa" * 3, depth="q8:" + "GBgY" * 3,
                          land=[], rings=[], brk=[], contFm=[], range=[60, 68], buoys=[],
                          stats=dict(fromSharp=DAY),
                          headline=dict(h1="Test", lede="", buoyEnd="Dec 28")),
    "data/pipes.json": dict(pipes=[]),
    "data/mpa.json": dict(areas=[dict(name="Distant test reserve", type="Reserve", noTake=True, rule="No fishing", rings=[[[34, -118], [34, -118.1], [34.1, -118.1], [34.1, -118]]])]),
    "data/storms.json": dict(v=1, built=NOW.isoformat(), storms=[]),
}
MINIMUM = 4.5  # Normal-size text, including the original 13 px bold warning.
COHO = '#lfSpecies [data-g="pelagic"] button[data-s="Coho salmon"]'
MESSAGE = "Coho (silver) salmon can’t be kept anywhere in California: release them."
ART = re.compile(r"(?:(?:icons/ui|fish)/[a-z0-9-]+-(?:48|96|360)\.webp|fonts/[a-z0-9-]+\.woff2)")


def serve_shell(route):
    req = route.request
    url = urlsplit(req.url)
    if (req.method, url.scheme, url.netloc) != ("GET", "https", "synthetic.test"):
        return route.abort()
    key = url.path[1:]
    if key in DATA:
        return route.fulfill(json=DATA[key])
    # Use the shell as staged, including its CSP, SVG filter, styles and JS.
    if key in SHELL or ART.fullmatch(key):
        path = WEB / key
        if path.is_file():
            return route.fulfill(path=path, content_type="text/javascript" if key.endswith(".js") else None)
    return route.fulfill(status=404, body="")


def guard(page):
    # The form ignores taps for 600 ms after painting a new set of controls.
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))")
    page.wait_for_timeout(700)


def coho_warning(page):
    page.goto(ORIGIN + "index.html", wait_until="domcontentloaded", timeout=12000)
    page.wait_for_selector('body[data-ready="1"]', state="attached", timeout=12000)
    expect(page.locator('html.night.red[data-sd="nv"]')).to_have_count(1)
    log = page.locator('#tiles [data-go="log"]')
    expect(log).to_be_visible()
    page.wait_for_timeout(400)
    log.tap()
    expect(page.locator("#hlogEmpty")).to_be_visible()
    # The normal #hlogNew lives in #hlogMain, hidden for an empty log.
    page.locator('#hlogEmpty button[data-act="new"]').tap()
    expect(page.locator("#lfPos strong")).to_have_text("No position yet")
    guard(page)
    page.locator("#lfMore").tap()  # Fast species taps save immediately.
    expect(page.locator("#lfSave")).to_be_visible()
    expect(page.locator("#lfCount")).to_have_text("1")
    guard(page)
    page.locator(COHO).tap()
    expect(page.locator(COHO + ".on")).to_be_visible()
    selected = page.locator("#lfKept button.on")
    expect(selected).to_have_attribute("data-k", "released")
    expect(page.locator("#lfNoKeep:not(.warn)")).to_be_visible()
    page.locator('#lfKept button[data-k="kept"]').tap()
    expect(selected).to_have_attribute("data-k", "kept")
    note = page.locator("#logForm #lfNoKeep.warn")
    expect(note).to_have_text(MESSAGE)
    expect(note.locator(".ic-alert")).to_be_visible()
    expect(page.locator("#savedCard")).to_be_hidden()
    page.wait_for_function("document.fonts.status === 'loaded'")
    note.scroll_into_view_if_needed()
    expect(note).to_be_in_viewport(ratio=0.99)
    expect(page.locator('html.night.red[data-sd="nv"]')).to_have_count(1)
    return note


# Only use layout to locate the text. The actual RGB samples come from the
# composited page, including the ancestor's SVG filter. Ignore the icon,
# rounded corners and border. Take the background from the left padding.
REGIONS = """el => {
    const b = el.getBoundingClientRect(), s = getComputedStyle(el);
    const edge = b.left + parseFloat(s.borderLeftWidth);
    const pad = parseFloat(s.paddingLeft), lines = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode()); ) {
        if (!node.data.trim() || node.parentElement.closest('[aria-hidden="true"]')) continue;
        const r = document.createRange();
        r.selectNodeContents(node);
        for (const q of r.getClientRects()) {
            if (q.width < 2 || q.height < 2) continue;
            const hit = document.elementFromPoint(q.left + q.width/2, q.top + q.height/2);
            if (!el.contains(hit)) throw Error('Warning text is obscured');
            lines.push([q.left, q.top, q.right, q.bottom]);
        }
    }
    return {lines, padding:[edge + pad*.25, b.top + b.height*.25,
                            edge + pad*.75, b.top + b.height*.75],
            width:innerWidth, height:innerHeight, scale:devicePixelRatio, font:s.fontSize};
}"""


def check_red(rgb):
    r, g, b = rgb
    assert r > g * 2 and r > b * 2, f"Expected red Night vision text, got {rgb}"


def luminance(rgb):
    def linear(channel):
        v = channel / 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, rgb)
    return 0.2126*r + 0.7152*g + 0.0722*b


def coho_contrast(page, note):
    bounds = note.evaluate(REGIONS)
    assert bounds["lines"], "Missing warning text rectangles"
    assert (bounds["width"], bounds["height"], bounds["scale"]) == (390, 844, 2), bounds
    png = page.screenshot(type="png", scale="device", timeout=5000)
    assert note.evaluate(REGIONS) == bounds, "Warning moved during capture"
    with Image.open(BytesIO(png)) as shot:
        image = shot.convert("RGB")
    assert image.size == (780, 1688), image.size

    def sample(rect):
        x0, y0, x1, y1 = [v * bounds["scale"] for v in rect]
        box = (math.ceil(x0), math.ceil(y0), math.floor(x1), math.floor(y1))
        assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height, box
        crop = image.crop(box)
        return Counter({rgb: n for n, rgb in crop.getcolors(crop.width * crop.height)})

    padding = sample(bounds["padding"])
    bg, n = padding.most_common(1)[0]
    assert n >= 0.9 * sum(padding.values()), "Warning padding is not a flat background"
    pixels = Counter()
    for rect in bounds["lines"]:
        pixels.update(sample(rect))
    assert pixels[bg] > 0.2 * sum(pixels.values()), "Padding differs from text background"
    light = luminance(bg)

    def contrast(rgb):
        other = luminance(rgb)
        return (max(light, other) + 0.05) / (min(light, other) + 0.05)

    # Solid glyph interiors recur across many letters. Exclude isolated
    # extrema and avoid averaging antialiased edges into the foreground.
    # Identical ink and background must still fail at 1:1.
    ink = max((rgb for rgb, count in pixels.items() if count >= 20), key=contrast)
    check_red(ink)
    ratio = contrast(ink)
    print(f"Coho Kept / Night vision / {bounds['font']} / {image.size} "
          f"ink={ink} ({pixels[ink]} pixels) background={bg} contrast={ratio:.4f}:1 "
          f"minimum={MINIMUM}:1", flush=True)
    return ratio



BASE_REGIONS = REGIONS

def check_coho():
    seed = dict(portSet=1, tipsSeen=1, ver="9.9.9",
                state=dict(port=0, mode="temps", ov="temp", screen="night", nightRed=True))
    storage = {"cookies": [], "origins": [{"origin": ORIGIN.rstrip("/"),
        "localStorage": [{"name": "sfc." + k, "value": json.dumps(v)} for k, v in seed.items()]}]}
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update",
            "--disable-quic", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            ctx = browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                storage_state=storage, is_mobile=True, has_touch=True, device_scale_factor=2,
                viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles",
                reduced_motion="reduce")
            try:
                ctx.set_default_timeout(6000)
                ctx.clock.install(time=NOW)
                ctx.route("**/*", serve_shell)
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                ctx.add_init_script("""if (location.origin === 'https://synthetic.test') {
                    Object.defineProperty(navigator, 'geolocation', {value:{
                        getCurrentPosition(ok, fail) { queueMicrotask(() => fail({code:2})); },
                        watchPosition() { throw Error('Unexpected GPS watch'); },
                        clearWatch() {}
                    }});
                }""")
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                ratio = coho_contrast(page, coho_warning(page))
                assert not errors, errors
                assert ratio >= MINIMUM, f"Coho Kept warning contrast {ratio:.4f}:1 below {MINIMUM}:1"
                print("PASS Night vision Coho Kept warning", flush=True)
            finally:
                ctx.close()
        finally:
            browser.close()


def check_drift():
    AREA = dict(name="Test Cove", type="Reserve", noTake=True, rule="No fishing",
                rings=[[[33.02, -118.01], [33.02, -117.99], [33.04, -117.99],
                        [33.04, -118.01], [33.02, -118.01]]])


    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if (req.method, url.scheme, url.netloc) != ("GET", "https", "synthetic.test"):
            return route.abort()
        if url.path == "/data/mpa.json":
            return route.fulfill(json={"areas": [AREA]})
        return serve_shell(route)


    INIT = """if (location.origin === 'https://synthetic.test') {
        sessionStorage.setItem('sfc.view', '[33,-118,11]');
        for (const [k,v] of Object.entries({portSet:1, tipsSeen:1, ver:'9.9.9',
                state:{port:0,mode:'temps',ov:'temp',mpa:true,screen:'night',nightRed:true}}))
            localStorage.setItem('sfc.'+k, JSON.stringify(v));
        let ok = null, requests = 0, stamp = 0;
        Object.defineProperty(navigator, 'geolocation', {value:{
            watchPosition(callback) { ok = callback; return ++requests; },
            clearWatch() { ok = null; },
            getCurrentPosition(_, fail) { queueMicrotask(() => fail?.({code:2})); }
        }});
        window.drift219 = {
            status: () => [requests, !!ok, stamp],
            fix: () => {
                if (requests !== 1 || !ok || stamp) throw Error('Expected a single Drift watch');
                stamp = Date.now();
                ok({timestamp:stamp,coords:{latitude:33.03, longitude:-118, accuracy:4,
                    speed:0.8, heading:73, altitude:null, altitudeAccuracy:null}});
                return stamp;
            }
        };
    }"""


    # #driftBack has zero horizontal padding. Locate the individual lines in its
    # bold text node. Use the middle of each line box to avoid adjacent glyphs
    # at the compact 12 px line height. Never include the boat icon or border.
    REGIONS = """button => {
        const b = button.getBoundingClientRect(), label = button.querySelector('b');
        const node = label.firstChild, css = getComputedStyle(label);
        if (!node || node.nodeType !== Node.TEXT_NODE) throw Error('Missing Drift text');
        const height = parseFloat(css.lineHeight), lines = [];
        let start = 0;
        for (const word of node.data.split('\\n')) {
            const r = document.createRange();
            r.setStart(node, start); r.setEnd(node, start + word.length);
            start += word.length + 1;
            const boxes = r.getClientRects();
            if (boxes.length !== 1) throw Error('Unexpected wrapping: ' + word);
            const q = boxes[0], x = q.left + q.width/2, y = q.top + q.height/2;
            if (!button.contains(document.elementFromPoint(x,y))) throw Error('Covered: ' + word);
            const half = Math.min(height, q.height)/2 - 1;
            lines.push([word, [Math.max(b.left + 5, q.left), y-half,
                               Math.min(b.right - 5, q.right), y+half]]);
        }
        return {lines, inner:[b.left+7,b.top+7,b.right-7,b.bottom-7],
            font:css.fontSize, scale:devicePixelRatio, width:innerWidth, height:innerHeight};
    }"""


    def sample(page, expected, cue):
        expect(page.locator('html.night.red[data-sd="nv"]')).to_have_count(1)
        expect(page.locator("#readout")).to_be_hidden()
        button = page.locator("#driftBack.shut")
        expect(button).to_be_visible()
        expect(button).to_have_attribute("aria-label", "Show the drift card. " + cue)
        expect(button).to_be_in_viewport(ratio=0.99)
        expect(button.locator("b")).to_have_text(" ".join(expected))
        page.wait_for_function("document.fonts.status === 'loaded'")
        bounds = button.evaluate(REGIONS)
        assert [s for s, _ in bounds["lines"]] == expected, bounds
        assert (bounds["width"], bounds["height"], bounds["scale"]) == (390, 844, 2), bounds
        png = page.screenshot(type="png", scale="device", timeout=5000)
        assert button.evaluate(REGIONS) == bounds, "Collapsed Drift changed during capture"
        with Image.open(BytesIO(png)) as shot:
            image = shot.convert("RGB")
        assert image.size == (780, 1688), image.size

        def pixels(rect):
            l, t, r, b = [v * bounds["scale"] for v in rect]
            box = (math.ceil(l), math.ceil(t), math.floor(r), math.floor(b))
            assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height, box
            crop = image.crop(box)
            return Counter({rgb: n for n, rgb in crop.getcolors(crop.width * crop.height)})

        # The fill is the most frequent pixel inside the rounded edge. Verify it
        # occurs in every text strip, then find recurring solid ink per line.
        inside = pixels(bounds["inner"])
        bg, count = inside.most_common(1)[0]
        assert count > 0.35 * sum(inside.values()), "No dominant button fill"
        light = luminance(bg)

        def ratio(rgb):
            other = luminance(rgb)
            return (max(light, other) + 0.05) / (min(light, other) + 0.05)

        results = []
        for word, rect in bounds["lines"]:
            colors = pixels(rect)
            assert colors[bg] > 0.2 * sum(colors.values()), (word, "Unexpected text background")
            ink = max((rgb for rgb, n in colors.items() if n >= 20), key=ratio)
            check_red(ink)
            value = ratio(ink)
            print(f"  {word!r} {bounds['font']} ink={ink} ({colors[ink]} pixels) "
                  f"background={bg} contrast={value:.4f}:1 minimum={MINIMUM}:1", flush=True)
            results.append((word, value))
        return results


    def exercise(page):
        page.goto(ORIGIN + "index.html#map", wait_until="domcontentloaded", timeout=12000)
        page.wait_for_selector('body[data-ready="1"][data-sec="map"]', state="attached", timeout=12000)
        expect(page.locator("#sheet")).to_have_attribute("data-state", "closed")
        page.locator("#map").tap()
        page.locator("#driftIt").tap()
        assert page.evaluate("drift219.status()") == [0, False, 0]
        page.locator('#readout.dp [data-dp="go-live"]').tap()
        expect(page.locator("#dpW")).to_contain_text("Waiting for GPS")
        stamp = page.evaluate("drift219.fix()")
        expect(page.locator("#dpW")).to_contain_text("Watching the boat")
        expect(page.locator("#dpR")).to_contain_text("The boat is inside " + AREA["name"])
        page.locator('#readout.dp [data-dp="x"]').tap()
        print("CASE closed water / current fix", flush=True)
        fresh = sample(page, ["Closed"], "The boat is in closed water")
        assert page.evaluate("Date.now()") - stamp < 60000

        # The watch stays active with no more callbacks. Drift's own refresh
        # sees a fix over 60 seconds old. Collect both states before failing.
        page.clock.fast_forward(70000)
        print("CASE closed water / lost GPS", flush=True)
        stale = sample(page, ["Last fix", "Closed", "No GPS"], "No GPS. Last position in closed water")
        assert page.evaluate("drift219.status()") == [1, True, stamp]
        assert page.evaluate("Date.now()") - stamp > 60000
        return [(state, word, value) for state, readings in (("fresh", fresh), ("lost", stale))
                for word, value in readings if value < MINIMUM]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000, args=["--disable-background-networking",
            "--disable-component-update", "--disable-quic", "--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            ctx = browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                is_mobile=True, has_touch=True, viewport={"width": 390, "height": 844},
                device_scale_factor=2, timezone_id="America/Los_Angeles", reduced_motion="reduce")
            try:
                ctx.set_default_timeout(6500)
                ctx.clock.install(time=NOW)
                ctx.route("**/*", serve)
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                ctx.add_init_script(INIT)
                page = ctx.new_page()
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                failed = exercise(page)
                assert not errors, errors
                assert not failed, ("Night vision Drift contrast below minimum", failed)
                print("PASS Night vision collapsed Drift", flush=True)
            finally:
                ctx.close()
        finally:
            browser.close()


def check_plan():
    MESSAGE = "Marine warnings couldn’t be checked"
    NIGHT = 'html.night.red[data-sd="nv"]'


    def serve(route):
        req = route.request
        url = urlsplit(req.url)
        if (req.method, url.scheme, url.netloc, url.path) == (
                "GET", "https", "synthetic.test", "/data/spots.json"):
            # An invented US harbor with a warning zone, no earlier warning cache.
            port = dict(n="Test Pier", lat=33.2, lon=-117.8, out=0, z=["PZZ655"])
            return route.fulfill(json=dict(ports=[port], spots=[]))
        # Includes the chart and storm fixture. The warning service is blocked.
        return serve_shell(route)


    def warning(page):
        page.goto(ORIGIN + "index.html", wait_until="domcontentloaded", timeout=12000)
        page.wait_for_selector('body[data-ready="1"]', state="attached", timeout=12000)
        expect(page.locator(NIGHT)).to_have_count(1)
        tile = page.locator('#tiles [data-go="plan"]')
        expect(tile).to_be_visible()
        page.wait_for_timeout(400)  # Home ignores taps while tiles move.
        tile.tap()
        today = page.locator('#hpage [data-pt="today"]')
        expect(today).to_be_visible()
        if not page.locator("#p-today").is_visible():
            today.tap()
        button = page.locator("#hpage #p-today #hch-warn")
        expect(button).to_be_visible()
        if button.get_attribute("aria-expanded") != "true":
            button.tap()
        expect(button).to_have_attribute("aria-expanded", "true")
        heading = page.locator("#hcb-warn #alertBox .al.adv > strong").filter(
            has_text=re.compile(r"^\s*" + re.escape(MESSAGE) + r"\s*$"))
        expect(heading).to_have_count(1)
        expect(heading).to_be_visible()
        expect(heading).to_have_text(MESSAGE)
        expect(heading.locator("..")).to_contain_text("No answer from the National Weather Service.")
        page.wait_for_function("document.fonts.status === 'loaded'")
        heading.evaluate("el => el.scrollIntoView({block:'center', behavior:'instant'})")
        page.wait_for_timeout(200)
        expect(heading).to_be_in_viewport(ratio=0.99)
        expect(page.locator(NIGHT)).to_have_count(1)
        return heading


    # The strong element is inline. Get the ink rectangles from its text only,
    # but sample the parent card's left padding beside the same lines. The alert
    # icon, explanation, forecast link, and folded summary cannot supply the ink.
    REGIONS = """el => {
        const text = (%s)(el);
        const card = el.parentElement, b = card.getBoundingClientRect();
        const style = getComputedStyle(card);
        const edge = b.left + parseFloat(style.borderLeftWidth);
        const pad = parseFloat(style.paddingLeft);
        text.padding = text.lines.map(([,top,,bottom]) => [
            edge + pad*.3, top + (bottom-top)*.25,
            edge + pad*.7, top + (bottom-top)*.75
        ]);
        return text;
    }""" % BASE_REGIONS


    def measure(page, heading):
        bounds = heading.evaluate(REGIONS)
        assert bounds["lines"], "Missing marine warning text"
        assert (bounds["width"], bounds["height"], bounds["scale"]) == (390, 844, 2), bounds
        png = page.screenshot(type="png", scale="device", timeout=5000)
        assert heading.evaluate(REGIONS) == bounds, "Warning moved during capture"
        with Image.open(BytesIO(png)) as shot:
            image = shot.convert("RGB")
        assert image.size == (780, 1688), image.size

        def sample(rectangles):
            pixels = Counter()
            for rect in rectangles:
                x0, y0, x1, y1 = (v * bounds["scale"] for v in rect)
                box = math.ceil(x0), math.ceil(y0), math.floor(x1), math.floor(y1)
                assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height, box
                crop = image.crop(box)
                pixels.update({rgb: n for n, rgb in crop.getcolors(crop.width * crop.height)})
            return pixels

        padding = sample(bounds["padding"])
        bg, count = padding.most_common(1)[0]
        assert count >= .9 * sum(padding.values()), "Uneven background beside warning"
        pixels = sample(bounds["lines"])
        assert pixels[bg] > .2 * sum(pixels.values()), "Padding differs from heading background"
        light = luminance(bg)

        def contrast(rgb):
            other = luminance(rgb)
            return (max(light, other) + .05) / (min(light, other) + .05)

        # Match the Coho probe's recurring solid glyph threshold after filtering.
        ink = max((rgb for rgb, n in pixels.items() if n >= 20), key=contrast)
        check_red(ink)
        ratio = contrast(ink)
        print(f"Plan / Today / Warnings / Night vision / {bounds['font']} / {image.size} "
              f"ink={ink} ({pixels[ink]} pixels) background={bg} contrast={ratio:.4f}:1 "
              f"minimum={MINIMUM}:1", flush=True)
        return ratio

    seed = dict(portSet=1, tipsSeen=1, ver="9.9.9",
                state=dict(port=0, mode="temps", ov="temp", screen="night", nightRed=True))
    storage = {"cookies": [], "origins": [{"origin": ORIGIN.rstrip("/"),
        "localStorage": [{"name": "sfc." + k, "value": json.dumps(v)} for k, v in seed.items()]}]}
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update",
            "--disable-quic", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            ctx = browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                storage_state=storage, is_mobile=True, has_touch=True, device_scale_factor=2,
                viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles",
                reduced_motion="reduce")
            try:
                ctx.set_default_timeout(6000)
                ctx.clock.install(time=NOW)
                ctx.route("**/*", serve)
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                page = ctx.new_page()
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                ratio = measure(page, warning(page))
                assert not errors, errors
                assert ratio >= MINIMUM, f"Plan marine warning contrast {ratio:.4f}:1 below {MINIMUM}:1"
                print("PASS Night vision Plan marine warning", flush=True)
            finally:
                ctx.close()
        finally:
            browser.close()


def check_chart():
    # The saved synthetic viewport straddles a 512 px tile boundary at z11.
    # One column is a distinctive flat color. The adjacent column fails offline.
    CENTER_LON = -118.125
    TILE_RGB = (40, 164, 224)
    CHART = ("https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/"
             "NOAAChartDisplay/MapServer/exts/MaritimeChartService/MapServer/export")
    CHART_TAB = '#modes button[data-mode="chart"]'
    PANE = '#map .leaflet-chart-pane img.leaflet-tile'


    def install(ctx, events):
        buf = BytesIO()
        Image.new("RGB", (32, 32), TILE_RGB).save(buf, format="PNG")
        tile = buf.getvalue()

        def serve(route):
            req = route.request
            if req.method == "GET" and req.resource_type == "image" and req.url.startswith(CHART + "?"):
                query = parse_qs(urlsplit(req.url).query)
                west, _, east, _ = map(float, query["bbox"][0].split(","))
                if (west + east) / 2 < math.radians(CENTER_LON) * 6378137:
                    events["loaded"] += 1
                    return route.fulfill(body=tile, content_type="image/png",
                                         headers={"Access-Control-Allow-Origin": ORIGIN.rstrip("/")})
                events["missing"] += 1
                return route.abort("internetdisconnected")
            # Only fixture JSON and allowlisted shell files. All other origins abort.
            return serve_shell(route)

        ctx.set_default_timeout(8000)
        ctx.clock.install(time=NOW)
        ctx.route("**/*", serve)
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        ctx.add_init_script("""if (location.origin === 'https://synthetic.test') {
            sessionStorage.setItem('sfc.view', '[33,-118.125,11]');
            Object.defineProperty(navigator, 'geolocation', {value:{
                getCurrentPosition(ok, fail) { queueMicrotask(() => fail?.({code:2})); },
                watchPosition() { throw Error('Unexpected GPS watch'); }, clearWatch() {}
            }});
        }""")


    def screenshot(page):
        page.evaluate("() => document.fonts.ready.then(() => true)")
        with Image.open(BytesIO(page.screenshot(type="png", scale="device", timeout=6000))) as shot:
            image = shot.convert("RGB")
        assert image.size == (780, 1688), image.size
        return image


    def sample(image, rect):
        x, y, w, h = rect
        box = (math.ceil(2*x), math.ceil(2*y), math.floor(2*(x+w)), math.floor(2*(y+h)))
        assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height, box
        crop = image.crop(box)
        return Counter({rgb: n for n, rgb in crop.getcolors(crop.width*crop.height)})


    def label_contrast(page, image, selector):
        label = page.locator(selector)
        expect(label).to_be_visible()
        # Exclude neighboring icons and the selector arrow. Descendants of the
        # Home link ignore pointer events, so hit-test the actual tap target.
        rect = label.evaluate("""el => {
            const target = el.closest('a, button'), range = document.createRange();
            range.selectNodeContents(el);
            const b = range.getBoundingClientRect();
            if (!target.contains(document.elementFromPoint(b.x+b.width/2, b.y+b.height/2)))
                throw Error('Covered label ' + el.innerText);
            return [b.x, b.y, b.width, b.height];
        }""")
        pixels = sample(image, rect)
        bg, count = pixels.most_common(1)[0]
        assert count > sum(pixels.values()) * .25, (selector, "no flat background", bg)
        base = luminance(bg)

        def ratio(rgb):
            ink = luminance(rgb)
            return (max(base, ink) + .05) / (min(base, ink) + .05)

        fg = max((rgb for rgb, n in pixels.items() if n >= 12), key=ratio)
        check_red(fg)
        print(selector, repr(label.inner_text()), "ink", fg, "background", bg,
              f"contrast {ratio(fg):.3f}:1", flush=True)
        return ratio(fg)


    # Require both actual Leaflet tile elements under the sampled regions.
    # A missing tile alone, two failed tiles, and a hidden map cannot pass.
    REGIONS = """sel => {
        const imgs = [...document.querySelectorAll(sel)];
        const boxes = [];
        for (const x of [120,270]) {
            const found = imgs.filter(img => {
                const b = img.getBoundingClientRect();
                return img.complete && b.left < x-18 && b.right > x+18 &&
                       b.top < 420 && b.bottom > 420 && b.width >= 500;
            });
            if (found.length !== 1) return null;
            const img = found[0], b = img.getBoundingClientRect();
            const y = Math.max(b.top+22, Math.min(420, b.bottom-22));
            if (img.naturalWidth !== (x===120 ? 32 : 0)) return null;
            boxes.push([x-16,y-16,32,32]);
        }
        return boxes;
    }"""


    def capture(ctx, style, problems):
        events = Counter()
        install(ctx, events)
        page = ctx.new_page()
        page.on("pageerror", lambda e: problems.append(f"{style} page error {e}"))
        page.goto(ORIGIN + "index.html", wait_until="domcontentloaded", timeout=15000)
        page.wait_for_selector('body[data-ready="1"]', state="attached", timeout=15000)
        assert page.evaluate("navigator.onLine === false")
        root = page.locator("html")
        expect(root).to_have_attribute("data-sd", style)
        link = page.locator('#home #mapTile[href="#map"]')
        expect(link).to_be_visible()
        expect(link.locator("#ageChip .ht")).to_be_visible()
        expect(link.locator("#picMiss")).to_be_hidden()
        link.scroll_into_view_if_needed()
        guard(page)
        if style == "nv":
            expect(page.locator("html.night.red")).to_have_count(1)
            home = screenshot(page)
            for sel in ("#mapTile .htrow .htname", "#mapTile .htrow .htsub", "#mapTile #ageChip .ht"):
                if label_contrast(page, home, sel) < MINIMUM:
                    problems.append(f"{sel} below {MINIMUM}:1")
        link.tap()
        expect(page.locator("body")).to_have_attribute("data-sec", "map")
        expect(page.locator('#modes [data-mode="gray"]')).to_have_attribute("aria-selected", "true")
        chart = page.locator(CHART_TAB)
        chart.tap()
        expect(chart).to_have_attribute("aria-selected", "true")
        expect(root).to_have_attribute("data-sd", style)
        page.wait_for_function(REGIONS, arg=PANE)
        # Let Leaflet finish fading in the successful tile and the CSS dimmer settle.
        guard(page)
        boxes = page.evaluate(REGIONS, PANE)
        assert boxes and events["loaded"] and events["missing"], (style, events, boxes)
        image = screenshot(page)
        assert page.evaluate(REGIONS, PANE) == boxes, "Chart moved during capture"
        colors = []
        for box in boxes:
            pixels = sample(image, box)
            rgb, count = pixels.most_common(1)[0]
            assert count >= .90 * sum(pixels.values()), (style, box, pixels.most_common(3))
            colors.append(rgb)
        print(style, dict(events), "tile and gap RGB", colors, "gap luminance",
              round(luminance(colors[1]), 4), flush=True)
        if style == "nv":
            if label_contrast(page, image, CHART_TAB + " > span") < MINIMUM:
                problems.append("Selected Chart label below 4.5:1")
        return colors

    samples, problems = {}, []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000, args=["--disable-background-networking",
            "--disable-component-update", "--disable-quic", "--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            for style in ("day", "nv"):
                prefs = dict(portSet=1, tipsSeen=1, ver="9.9.9", state=dict(
                    port=0, mode="gray", tone="relief", chartOpR=0, temps=False,
                    screen="night" if style == "nv" else "day", nightRed=style == "nv"))
                origin = dict(origin=ORIGIN.rstrip("/"), localStorage=[
                    dict(name="sfc."+k, value=json.dumps(v)) for k, v in prefs.items()])
                ctx = browser.new_context(storage_state=dict(cookies=[], origins=[origin]),
                    offline=True, service_workers="block", accept_downloads=False, has_touch=True,
                    is_mobile=True, device_scale_factor=2, viewport=dict(width=390, height=844),
                    timezone_id="America/Los_Angeles", reduced_motion="reduce")
                try:
                    samples[style] = capture(ctx, style, problems)
                finally:
                    ctx.close()
        finally:
            browser.close()
    day_tile, day_gap = samples["day"]
    nv_tile, nv_gap = samples["nv"]
    assert day_tile == TILE_RGB and day_gap != day_tile and nv_gap != nv_tile, samples
    # app.css gives the manual Night vision map a 45% black dimmer. Preserve
    # real chart colors. An unloaded square may be darker than the dimmed base.
    if any(abs(n - .55*d) > 3 for n, d in zip(nv_tile, day_tile)):
        problems.append("Loaded chart color or dimming changed")
    if any(n > .55*d + 3 for n, d in zip(nv_gap, day_gap)):
        problems.append("Missing tile brighter than the dimmed Day background")
    if nv_gap != (0, 0, 0):
        problems.append(('Expected Night vision page black behind missing tiles', nv_gap))
    assert not problems, problems
    print("PASS Night vision Map tile and offline chart gap", flush=True)


def check_bottom():
    MODULES = {"bottomscreen.js", "bottomscreen.css", "bottom3d.js", "bottomlayer.js"}
    DAY = "2026-12-21"
    BANK = "Trial Bank"
    NIGHT = 'html.night.red[data-sd="nv"]'
    # SFD1 differences, first column relative to the preceding row. Flat 100 m
    # water makes the public name independent of contour and peak placement.
    TILE = b"SFD1" + zlib.compress(struct.pack("<h", -400) + bytes(258 * 258 * 2 - 2))


    def fixtures():
        data = dict(DATA)
        chart = data["data/app.json"]
        data["data/app.json"] = dict(chart, days=[DAY], stats=dict(chart["stats"], fromSharp=DAY))
        data["data/spots.json"] = dict(data["data/spots.json"], spots=[
            dict(id="trial219", n=BANK, lat=33.0, lon=-117.996, note="")])
        tiles = {}
        for z in range(8, 15):
            n = 2 ** z
            x = math.floor((180 - 118) / 360 * n)
            y = math.floor((1 - math.asinh(math.tan(math.radians(33))) / math.pi) * n / 2)
            tiles[str(z)] = [[i, j] for i in range(x-5, x+6) for j in range(y-5, y+6)]
        data["data/usgs.json"] = dict(tiles=[], sonar=dict(tiles=tiles))
        return data


    held = []
    released = False
    def serve(data, seen):
        def route_request(route):
            req = route.request
            u = urlsplit(req.url)
            if (req.method, u.scheme, u.netloc) != ("GET", "https", "synthetic.test"):
                return route.abort()
            key = u.path[1:]
            if key in data:
                seen.add(key)
                return route.fulfill(json=data[key])
            if re.fullmatch(r"tiles/usgs/\d+/\d+/\d+\.bin", key):
                seen.add(key)
                if not released:
                    held.append(route)
                    return
                return route.fulfill(body=TILE, content_type="application/octet-stream")
            if key in MODULES or key in SHELL:
                path = WEB / key
                if path.is_file():
                    seen.add(key)
                    mime = {".js": "text/javascript", ".css": "text/css"}.get(path.suffix)
                    return route.fulfill(path=path, content_type=mime)
            return route.fulfill(status=404, body="")
        return route_request


    def open_screen(page, seen):
        page.goto(ORIGIN + "index.html#map", wait_until="domcontentloaded", timeout=12000)
        page.wait_for_selector('body[data-ready="1"][data-sec="map"]', state="attached", timeout=12000)
        expect(page.locator(NIGHT)).to_have_count(1)
        bottom = page.locator('#modes [data-mode="gray"]')
        expect(bottom).to_be_visible()
        # The active Bottom tab opens its tray on the next tap.
        if not bottom.locator("xpath=self::*[contains(concat(' ',normalize-space(@class),' '),' on ')]").count():
            bottom.tap()
        bottom.tap()
        page.locator("#views #botStyle #b3dMenu").tap()
        loading = page.locator('#b3dStatus')
        expect(loading).to_be_visible()
        expect(loading).to_contain_text('Loading the bottom')
        deadline = time.monotonic() + 6
        while not held and time.monotonic() < deadline:
            page.wait_for_timeout(25)
        assert held, 'Expected a delayed synthetic tile'
        image, regions = capture(page,{'loading':loading})
        nonlocal released
        released = True
        for route in held:route.fulfill(body=TILE,content_type="application/octet-stream")
        check(image,regions)
        expect(page.locator("#b3dScreen #b3dCanvas")).to_be_visible(timeout=15000)
        scale = page.locator("#b3dFacts #b3dScale")
        expect(scale).to_contain_text("Heights stretched 4 times", timeout=10000)
        assert MODULES <= seen and "data/usgs.json" in seen, sorted(seen)
        assert any(k.startswith("tiles/usgs/") for k in seen), "No generated depth tile requested"
        temp = page.locator("#b3dTemp")
        expect(temp).to_be_enabled()
        temp.tap()
        expect(temp).to_have_attribute("aria-pressed", "true")
        warning = page.locator("#b3dWarning")
        expect(warning).to_contain_text("Temps Dec 21")
        expect(warning).to_contain_text("7 days old")
        bank = page.locator("#b3dLabels .b3dLabel").filter(has_text=BANK)
        expect(bank).to_have_text(BANK)
        regions = {"title control": page.locator("#b3dTitle"), "bank": bank,
                   "scale": scale, "old chart warning": warning}
        for item in regions.values():
            expect(item).to_be_visible()
            expect(item).to_be_in_viewport(ratio=0.99)
        page.wait_for_function("document.fonts.status === 'loaded'")
        expect(page.locator(NIGHT)).to_have_count(1)
        return regions


    # Labels deliberately pass pointer events through to the canvas. Locate glyph
    # runs by Range, excluding the plates' light borders and the underlying map.
    BOUNDS = """el => {
        const r = document.createRange();
        r.selectNodeContents(el);
        return {text:el.innerText, lines:Array.from(r.getClientRects())
            .filter(b => b.width > 1 && b.height > 1)
            .map(b => [b.left, b.top, b.right, b.bottom])};
    }"""


    def capture(page, regions):
        def bounds():
            return {name: item.evaluate(BOUNDS) for name, item in regions.items()}

        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))")
        before = bounds()
        png = page.screenshot(type="png", scale="device", timeout=6000)
        assert before == bounds(), "3-D overlays moved during capture"
        with Image.open(BytesIO(png)) as shot:
            assert shot.size == (780, 1688), shot.size
            return shot.convert("RGB"), before


    def check(image, regions):
        failures = []
        for name, region in regions.items():
            pixels = Counter()
            for left, top, right, bottom in region["lines"]:
                box = (math.ceil(2*left), math.ceil(2*top), math.floor(2*right), math.floor(2*bottom))
                assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height, (name, box)
                crop = image.crop(box)
                pixels.update({rgb: n for n, rgb in crop.getcolors(crop.width * crop.height)})
            assert pixels, f"No visible text rectangles for {name}"
            bg, count = pixels.most_common(1)[0]
            assert count >= 0.20 * sum(pixels.values()), f"No stable plate background for {name}"
            base = luminance(bg)

            def contrast(rgb):
                lum = luminance(rgb)
                return (max(base, lum) + .05) / (min(base, lum) + .05)

            # Count recurring solid interiors, not isolated bright edge pixels.
            ink = max((rgb for rgb, n in pixels.items() if n >= 20), key=contrast)
            check_red(ink)
            ratio = contrast(ink)
            print(f"{name} {region['text']!r} ink={ink} ({pixels[ink]} px) "
                  f"background={bg} contrast={ratio:.4f}:1", flush=True)
            if ratio < MINIMUM:
                failures.append(f"{name} contrast {ratio:.4f}:1 below {MINIMUM}:1")
            r, g, b = ink
            if r <= 2 * max(g, b):
                failures.append(f"{name} ink {ink} is not Night vision red")
        assert not failures, " | ".join(failures)

    assert all((WEB / f).is_file() for f in MODULES), "Missing staged 3-D files"
    seed = dict(portSet=1, tipsSeen=1, ver="9.9.9",
                state=dict(port=0, mode="temps", under="gray", ov="temp", screen="night", nightRed=True))
    storage = {"cookies": [], "origins": [{"origin": ORIGIN.rstrip("/"),
        "localStorage": [{"name": "sfc." + k, "value": json.dumps(v)} for k, v in seed.items()]}]}
    errors, seen = [], set()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update",
            "--disable-quic", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            ctx = browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                storage_state=storage, is_mobile=True, has_touch=True, device_scale_factor=2,
                viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles",
                reduced_motion="reduce")
            try:
                ctx.set_default_timeout(6000)
                ctx.clock.install(time=NOW)
                ctx.route("**/*", serve(fixtures(), seen))
                ctx.route_web_socket("**/*", lambda ws: ws.close())
                ctx.add_init_script("""if (location.origin === 'https://synthetic.test') {
                    sessionStorage.setItem('sfc.view', '[33,-118,11]');
                }""")
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                try:
                    regions = open_screen(page, seen)
                    image, bounds = capture(page, regions)
                    assert not errors, errors
                except Exception:
                    print("SETUP/CAPTURE failed", "missing modules", sorted(MODULES - seen),
                          "depth tiles", sum(k.startswith("tiles/usgs/") for k in seen),
                          "page errors", errors, flush=True)
                    if not page.is_closed():
                        print(page.locator("#b3dStatus, #b3dMenuStatus, #b3dTempReason, #b3dWarning").all_text_contents(),
                              flush=True)
                    raise
                check(image, bounds)
                print("PASS Night vision 3-D overlays", flush=True)
            finally:
                ctx.close()
        finally:
            browser.close()


if __name__ == "__main__":
    if not __debug__ or ORIGIN != "https://synthetic.test/":
        raise SystemExit("Run with assertions enabled and the synthetic origin.")
    failed = []
    for check in (check_coho, check_drift, check_plan, check_bottom, check_chart):
        try:
            check()
        except Exception:
            traceback.print_exc()
            failed.append(check.__name__)
    assert not failed, failed
    print("PASS all five Night vision checks")
