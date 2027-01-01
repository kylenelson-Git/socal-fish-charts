"""Bottom in 3-D on a clean local app with invented data.

Pass the local gate URL, or use --web-dir to serve a scratch copy.
"""
import argparse
import asyncio
import base64
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from statistics import median
import re
from threading import Thread
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect
import patient  # Count waits in the browser's own time.


# The gate pins the clock with libfaketime, and Chromium hangs under it once a page slows the processor down. These pages use made-up depths and set their own day.
REAL_CLOCK = {k: v for k, v in os.environ.items() if k not in ("LD_PRELOAD", "FAKETIME")}
WATER = (32.67, -118.61)
LAND = (32.67, -117.45)
DAY = datetime(2026, 12, 25, 20, tzinfo=timezone.utc)
ASSETS = {"bottom3d.js", "bottomscreen.js", "bottomscreen.css", "bottomlayer.js"}
FLAG = re.compile(r"(\bbottom3d\s*:\s*)(true|false|!0|!1)(?=\s*[,}])")
STATE = {"mode": "gray", "cur": "off", "cross": False, "port": 0}


def trial_reserve(letter, no_take, lat, lng):
    return {"name": f"Test reserve {letter}", "rule": f"Test rule {letter}", "noTake": no_take,
            "rings": [[[lat, lng], [lat + .07, lng], [lat + .07, lng + .08],
                       [lat, lng + .08], [lat, lng]]]}


# Both views load the same invented areas. Keep the normal warnings and the
# drawing's label collision checks in effect throughout the measured turn.
TRIAL_AREAS = [trial_reserve("A", True, 32.69, -118.64),
               trial_reserve("B", False, 32.58, -118.55)]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def chart_fixture():
    size = 161
    return {
        "v": 1,
        "built": DAY.isoformat(),
        "asof": DAY.isoformat(),
        "grid": {"lat0": 31.9, "lon0": -119.6, "res": .015, "nx": size, "ny": size},
        "temp": "t8:" + base64.b64encode(bytes([100]) * size * size).decode(),
        "depth": "q8:" + base64.b64encode(bytes([80]) * size * size).decode(),
        "range": [58, 72],
        "days": ["2026-12-25"], "sdays": [], "brk": [], "iso": [], "contFm": [],
        "land": [[-117.5, 31.9], [-117.1, 31.9], [-117.1, 34.3], [-117.5, 34.3]],
        "rings": [], "buoys": [], "heads": [],
        "stats": {"src": "blend", "blendDay": "2026-12-25"},
        "headline": {"h1": "Invented chart", "lede": "", "buoyEnd": "Fri Dec 25, noon PST"},
    }


@asynccontextmanager
async def app(browser, base, *, enabled=False, viewport=(390, 844)):
    context = await browser.new_context(
        service_workers="block", viewport=dict(zip(("width", "height"), viewport)),
        device_scale_factor=2, is_mobile=True, has_touch=True,
        timezone_id="America/Los_Angeles", reduced_motion="reduce",
    )
    try:
        saved = json.dumps(json.dumps(STATE))
        await context.add_init_script(f"""
            localStorage.setItem('sfc.test', '1');
            localStorage.setItem('sfc.portSet', '1');
            localStorage.setItem('sfc.ver', '"9.9.9"');
            if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', {saved});
        """)
        page = await context.new_page()
        requests = []
        errors = []
        page.on("console", lambda message: errors.append(message.text)
                if message.type == "error" and not message.text.startswith("Failed to load") else None)
        page.on("request", lambda request: requests.append(urlsplit(request.url).path))
        await page.clock.set_fixed_time(DAY)
        origin = urlsplit(base).netloc

        async def local(route):
            url = urlsplit(route.request.url)
            if url.netloc != origin or url.scheme != "http" or url.path.endswith("/sw.js"):
                await route.abort()
            elif url.path.endswith("/app.js") and enabled is not None:
                response = await route.fetch(max_redirects=0)
                script, matches = FLAG.subn(r"\g<1>true" if enabled else r"\g<1>false", await response.text(), count=1)
                assert matches == 1, "the shipped app must declare bottom3d"
                await route.fulfill(response=response, body=script)
            elif url.path.endswith("/data/app.json"):
                await route.fulfill(json=chart_fixture())
            elif url.path.endswith("/data/spots.json"):
                await route.fulfill(json={
                    "spots": [],
                    "ports": [{"n": "Test Harbor", "lat": LAND[0], "lon": LAND[1]}],
                    "boundary": [[32.25, -119.5], [32.25, -117.2]],
                })
            elif url.path.endswith("/data/mpa.json"):
                await route.fulfill(json={"areas": TRIAL_AREAS})
            elif "/data/" in url.path:
                await route.fulfill(status=404, body="")
            else:
                await route.continue_()

        await page.route("**/*", local)
        await page.goto(base + "index.html#map", wait_until="domcontentloaded")
        try:
            await expect(page.locator("body")).to_have_attribute("data-ready", "1", timeout=60000)
        except AssertionError as error:
            raise AssertionError(f"the local fixture map did not become ready: {errors}") from error
        yield page, requests
    finally:
        await context.close()


async def tap_place(page, position=WATER):
    await page.evaluate("""([lat, lng]) => {
        sfcT.map.setView([lat, lng], 10, {animate: false});
        sfcT.short.tap(lat, lng);
    }""", position)
    await expect(page.locator("#markIt")).to_be_visible(timeout=4000)


def asset_names(requests):
    return [path.rsplit("/", 1)[-1] for path in requests if path.rsplit("/", 1)[-1] in ASSETS]


async def shipped_on(browser, base):
    """As it ships: both ways in are there, and its files aren't asked for until someone opens it."""
    async with app(browser, base, enabled=None) as (page, requests):
        await tap_place(page)
        await expect(page.locator("#b3dReadout")).to_be_visible()
        await page.get_by_role("tab", name=re.compile(r"^Bottom:")).click()
        await expect(page.locator("#b3dMenu")).to_be_visible()
        assert not asset_names(requests), asset_names(requests)
        await page.locator("#b3dMenu").click()
        await expect(page.locator("#b3dScreen")).to_be_visible()
        assert set(asset_names(requests)) == ASSETS, asset_names(requests)


async def switched_off(browser, base):
    async with app(browser, base) as (page, requests):
        await tap_place(page)
        await expect(page.locator("#b3dReadout")).to_be_hidden()
        await page.get_by_role("tab", name=re.compile(r"^Bottom:")).click()
        await expect(page.locator("#botBar")).to_be_visible()
        await expect(page.locator("#b3dMenu")).to_be_hidden()
        await expect(page.locator("#b3dScreen")).to_be_hidden()
        assert not asset_names(requests), asset_names(requests)


async def readout_entry(browser, base):
    async with app(browser, base, enabled=True) as (page, requests):
        await tap_place(page)
        button = page.locator("#readout .row #b3dReadout")
        await expect(button).to_have_text("3-D", timeout=3000)
        assert (await button.bounding_box())["height"] >= 44
        assert await button.evaluate("""entry =>
            !!(entry.compareDocumentPosition(document.querySelector('#markIt')) &
                Node.DOCUMENT_POSITION_PRECEDING)"""), "3-D should follow Mark it"
        assert not asset_names(requests), asset_names(requests)
        await tap_place(page, LAND)
        await expect(page.locator("#b3dReadout")).to_be_hidden()


async def menu_entry(browser, base):
    async with app(browser, base, enabled=True) as (page, requests):
        await page.get_by_role("tab", name=re.compile(r"^Bottom:")).click()
        await expect(page.locator("#botBar")).to_be_visible()
        button = page.locator("#botBar #b3dMenu")
        await expect(button).to_be_visible(timeout=3000)
        await expect(button).to_have_text("3-D")
        await expect(button).to_have_accessible_name("See the bottom in 3-D")
        assert (await button.bounding_box())["height"] >= 44
        # Kyle, Dec 28: "Can we add the 3-d mode to the bar here? Like to the right of relief?"
        tiles = await page.locator("#botStyle button").evaluate_all("""all => all.map(b => {
            const r = b.getBoundingClientRect();
            return {name: b.textContent, top: Math.round(r.top), left: r.left, width: r.width, height: r.height};
        })""")
        assert [t["name"] for t in tiles][:3] == ["Relief", "3-D", "Blue"], tiles
        assert len({t["top"] for t in tiles}) == 1, ("all six in one row at this width", tiles)
        assert min(min(t["width"], t["height"]) for t in tiles) >= 44, tiles
        # It opens a view, it isn't one of the map's styles: never "on", and the style stays as it was.
        assert await button.get_attribute("aria-pressed") is None
        assert await page.locator("#botBar").get_by_text("See the bottom in 3-D").count() == 0, "the big button gave way to the tile"
        assert not asset_names(requests), asset_names(requests)


async def first_asset_failure(browser, base):
    async with app(browser, base, enabled=True) as (page, requests):
        await tap_place(page)
        await expect(page.locator("#b3dReadout")).to_be_visible(timeout=3000)
        assert not asset_names(requests), asset_names(requests)
        attempts = []

        async def stylesheet(route):
            attempts.append(route.request.url)
            if len(attempts) == 1:
                await route.abort()
            else:
                await route.continue_()

        await page.route("**/bottomscreen.css*", stylesheet)
        await page.locator("#b3dReadout").click()
        await expect(page.locator("#b3dReadoutStatus")).to_have_text("Couldn't open the 3-D view.")
        await expect(page.locator("#readout")).to_be_visible()
        await expect(page.locator("#b3dScreen")).to_be_hidden()
        await page.locator("#b3dReadoutRetry").click()
        await expect(page.locator("#b3dScreen")).to_be_visible()
        await page.locator("#b3dBack").click()
        loaded = asset_names(requests)
        assert loaded.count("bottomscreen.css") == 2, loaded
        for name in ("bottomscreen.js", "bottom3d.js"):
            assert loaded.count(name) == 1, loaded
        await page.locator("#b3dReadout").click()
        await expect(page.locator("#b3dScreen")).to_be_visible()
        assert asset_names(requests) == loaded


SCREEN_FIXTURE = """
() => {
    const calls = {gathers: [], views: [], timeline: [], reusedCanvases: 0,
        skins: 0, credits: 0, frees: 0, picks: 0};
    const seenCanvases = new WeakSet();
    const wideAssets = {};
    // The app's own depths: what the screen hands on must reach them and bring back their answer.
    const depthTile = new Int16Array(4), asked = [];
    const depths = async (...tile) => { asked.push(tile.join()); return depthTile; };
    let release;
    const pending = new Promise(resolve => { release = resolve; });
    const widthNm = ({w, mx}) => Math.round((w - 1) * mx / 1852);
    const terrain = {
        can: () => true,
        gather: async query => {
            const read = {nm: query.nm, usesDepth: false};
            calls.gathers.push(read);
            const tile = [10, 174, calls.gathers.length];
            read.usesDepth = await query.get(...tile) === depthTile && asked.at(-1) === tile.join();
            await pending;
            const meters = query.nm * 1852;
            const lonRadius = query.nm / 120 / Math.cos(query.lat * Math.PI / 180);
            const latRadius = query.nm / 120;
            return {d: Float32Array.of(100, 300, 900, 300, 300, 900, 300, 900, 100),
                w: 3, h: 3, lat0: query.lat - latRadius, lat1: query.lat + latRadius,
                lon0: query.lon - lonRadius, lon1: query.lon + lonRadius,
                mx: meters / 2, my: meters / 2, missing: calls.reserve ? 0 : 1};
        },
        skin: () => new ImageData(3, 3),
        view(canvas, options) {
            const state = {turn: 30, tilt: 34, zoom: 1, x: 1, y: 1};
            const width = widthNm(options);
            const draw = canvas.getContext("2d");
            draw.fillStyle = "#26789c";
            draw.fillRect(0, 0, canvas.width, canvas.height);
            if (seenCanvases.has(canvas)) calls.reusedCanvases++;
            seenCanvases.add(canvas);
            calls.timeline.push(["view", width]);
            const view = {
                look(next) {
                    if (next) {
                        Object.assign(state, next);
                        options.onmove();
                    }
                    return {...state};
                },
                at: () => ({x: canvas.clientWidth / 2, y: canvas.clientHeight / 2}),
                pick: (px, py) => {
                    if (py !== canvas.clientHeight / 2 || px === canvas.clientWidth / 2)
                        return {x: state.x, y: state.y};
                    // Outermost visible points on a flat test profile. Keep a
                    // half-pixel inset on both edges of the half-open viewport.
                    const dx = (px / canvas.clientWidth - .5) * 2 / state.zoom;
                    return {x: 1 + dx, y: 1};
                },
                size: () => options.onmove(),
                skin: () => { calls.skins++; },
                free() { calls.frees++; calls.timeline.push(["free", width]); },
            };
            calls.views.push({canvas: new WeakRef(canvas), view: new WeakRef(view),
                stretch: options.stretch, state, width, depths: Array.from(options.d)});
            if (width === 4 && !wideAssets.view) {
                wideAssets.view = new WeakRef(view);
                wideAssets.canvas = new WeakRef(canvas);
            }
            return view;
        },
    };
    window.SFCBottom3D = terrain;
    window.SFCBottomLayer = {create: ({data}) => ({
        names: calls.names = data.names.map(p => p.name),
        prepare(grid) {
            const prepared = {doubt: [], allUncertain: false};
            if (widthNm(grid) === 4 && !wideAssets.prepared)
                wideAssets.prepared = new WeakRef(prepared);
            return prepared;
        },
        paint(grid, prepared, mode) {
            const image = new ImageData(3, 3);
            if (widthNm(grid) === 4 && !wideAssets.image) wideAssets.image = new WeakRef(image);
            return {image, key: mode === 'temp'
                ? {title: 'Water temp, Dec 25', low: '58', high: '72 °F', ramp: 'blue'}
                : {title: 'Depth', low: '100', high: '900 ft', ramp: 'blue'}};
        },
        mount({grid}) {
            const width = widthNm(grid);
            calls.timeline.push(["mount", width]);
            const mounted = {
                render: () => ({uncertainVisible: false, areasVisible: !!calls.reserve}),
                pick: () => { calls.picks++; return calls.hit || {title: "Test reserve", text: "Test rule"}; },
                free() { calls.timeline.push(["unmount", width]); },
            };
            if (width === 4 && !wideAssets.layer) wideAssets.layer = new WeakRef(mounted);
            return mounted;
        },
        setAreas() {}, free() {},
    })};
    window.testBottom = {
        calls, release,
        look: next => calls.views.at(-1).view.deref().look(next),
        retainedWideAssets: () => Object.keys(wideAssets)
            .filter(name => wideAssets[name].deref()),
        open(name = "Trial Bank", credit = "Test thermal sensors", mapNames = null, at = {lat: 32.67, lng: -118.61}) {
            const api = window.SFCBottomScreen;
            if (typeof api?.open !== 'function') return false;
            const returnFocus = document.querySelector("#markIt");
            returnFocus.focus();
            api.open({
                latlng: at, name, returnFocus,
                host: {
                    openCredits: () => {
                        calls.credits++;
                        if (calls.reserve) document.querySelector("#credits").click();
                    },
                    showGoTo() {},
                    formatPosition: () => "32° 40.200′ N · 118° 36.600′ W",
                    positionStatus: () => ({short: "GPS 12 min old", aloud: "The last GPS position is 12 minutes old"}),
                },
                data: {
                    getDepth: depths, doubt: [],
                    depth: mapNames ? {lut: [0, 100, 200], ticks: [0, 100, 900], stops: [[100, 0, 100, 200]]}
                        : {range: [100, 900], ramp: "blue", color: () => [20, 125, 150]},
                    temp: {lut: [0, 100, 200], range: [58, 72], ramp: "blue", day: "Dec 25", credit,
                        color: () => [245, 90, 30], sample: () => 65},
                    names: mapNames || [], border: [], inMexico: () => false, mexicoNote: "",
                    areas: [], mpaAt: () => null, depthText: () => "Depth 300 ft",
                    loadAreas: async () => [],
                },
            });
            return true;
        },
    };
}
"""


@asynccontextmanager
async def test_screen(browser, base, *, viewport=(390, 844)):
    async with app(browser, base, viewport=viewport) as (page, _):
        await tap_place(page)
        await page.add_style_tag(url=base + "bottomscreen.css")
        await page.evaluate(SCREEN_FIXTURE)
        await page.add_script_tag(url=base + "bottomscreen.js")
        assert await page.evaluate("testBottom.open()"), "the screen has no callable open interface"
        await expect(page.get_by_role("dialog", name="Bottom in 3-D")).to_be_visible(timeout=3000)
        yield page


async def dialog_and_history(browser, base):
    for viewport, close in [((390, 844), "arrow"), ((375, 812), "back"),
                            ((320, 568), "escape"), ((844, 390), "arrow")]:
        async with test_screen(browser, base, viewport=viewport) as page:
            await expect(page.locator("#b3dTitle")).to_have_text("Bottom in 3-D")
            await expect(page.locator("#b3dPlace")).to_have_text("Trial Bank")
            assert await page.evaluate("""() => {
                const dialog = document.querySelector('#b3dScreen');
                return dialog.contains(document.activeElement) &&
                    !!document.querySelector('#map').closest('[inert]');
            }"""), "focus should move into the dialog and the map should be inert"
            for selector in ("#b3dTitle", "#b3dBack", "#b3dDepth", "#b3dTemp", "#b3dNorth", "#b3dCredits"):
                box = await page.locator(selector).bounding_box()
                assert box and 0 <= box["x"] < box["x"] + box["width"] <= viewport[0] + 1, selector
                assert 0 <= box["y"] < box["y"] + box["height"] <= viewport[1] + 1, selector
            before = await page.evaluate("() => [sfcT.map.getCenter(), sfcT.map.getZoom(), history.length]")
            if close == "arrow":
                await page.locator("#b3dBack").click()
            elif close == "back":
                await page.go_back()
            else:
                await page.keyboard.press("Escape")
            await expect(page.locator("#b3dScreen")).to_be_hidden()
            await expect(page.locator("#markIt")).to_be_focused()
            after = await page.evaluate("() => [sfcT.map.getCenter(), sfcT.map.getZoom(), history.length]")
            assert before == after, (before, after)
            assert not await page.evaluate("!!document.querySelector('#map').closest('[inert]')")


async def width_and_loading(browser, base):
    async with test_screen(browser, base) as page:
        await expect(page.locator("#b3dStatus")).to_have_text("Loading the bottom…")
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        await expect(page.locator("#b3dScale")).to_contain_text("3 nm")
        setup = await page.evaluate("""() => {
            const {gathers, views} = testBottom.calls;
            return [gathers, views.map(view => [view.stretch, view.state])];
        }""")
        assert setup == [[{"nm": 4, "usesDepth": True}],
                         [[4, {"turn": 30, "tilt": 42, "zoom": 1.35, "x": 1, "y": 1}]]]   # the bank itself, not 40 nm of it, setup

        await page.evaluate("testBottom.look({zoom: 1})")
        await expect(page.locator("#b3dScale")).to_contain_text("4 nm")
        await page.evaluate("testBottom.look({zoom: 1.6})")
        await expect(page.locator("#b3dScale")).to_contain_text("2.5 nm")
        assert await page.evaluate("testBottom.calls.gathers.length") == 1

async def partial_depth(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        await expect(page.locator("#b3dStatus")).to_have_text("Some depths are missing.")


async def credits(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dScale")).to_have_text("Heights stretched 4 times · about 3 nm across")
        await expect(page.locator("#b3dSource")).to_have_text("NOAA depths · not for navigation")
        await expect(page.locator("#b3dCredits")).to_have_text("All credits")
        await page.locator("#b3dCredits").click()
        assert await page.evaluate("testBottom.calls.credits") == 1
        await page.locator("#b3dTemp").click()
        await expect(page.locator("#b3dTempCredit")).to_contain_text("Test thermal sensors")
        await expect(page.locator("#b3dTemp")).to_have_attribute("aria-pressed", "true")
        assert await page.evaluate("testBottom.calls.skins") == 1

        await page.locator("#b3dBack").click()
        await expect(page.locator("#b3dScreen")).to_be_hidden()
        full = "Trial satellite, NOAA CoastWatch, NASA JPL (MUR), NDBC/CDIP"
        await page.evaluate("c => { testBottom.calls.reserve = true; testBottom.open('', c); }", full)
        await expect(page.locator("#b3dAreaHint")).to_be_visible()
        await page.locator("#b3dTemp").click()
        failures = []
        for width, height in [(390, 844), (375, 812), (320, 568), (844, 390), (667, 375), (568, 320)]:
            await page.set_viewport_size({"width": width, "height": height})
            for nav in [False, True]:
                await page.evaluate("on => { document.querySelector('#navbar').hidden = !on; }", nav)
                await expect(page.locator("#b3dGoTo")).to_be_visible(visible=nav)
                layout = await page.evaluate("""() => {
                    const measure = id => {
                        const el = document.getElementById(id), rect = el.getBoundingClientRect();
                        const style = getComputedStyle(el);
                        const lines = Math.round((el.clientHeight - parseFloat(style.paddingTop) -
                            parseFloat(style.paddingBottom)) / parseFloat(style.lineHeight));
                        return {lines, top: rect.top, bottom: rect.bottom, text: el.innerText,
                            fits: rect.left >= 0 && rect.right <= innerWidth + 1 && el.scrollWidth <= el.clientWidth + 1};
                    };
                    return ['b3dPlace', 'b3dAreaHint', 'b3dScale', 'b3dTempCredit', 'b3dGoTo'].map(measure);
                }""")
                place, hint, scale, source, goto = layout
                if place["text"] != "32° 40.200′ N · 118° 36.600′ W" or place["lines"] != 1 or not place["fits"]:
                    failures.append((width, nav, "position", place))
                if nav and not goto["fits"]:
                    failures.append((width, nav, "Go To", goto))
                if nav:
                    continue
                if width >= 390 and (hint["lines"] != 1 or not hint["fits"]):
                    failures.append((width, "area hint", hint))
                if source["text"] != "NOAA, NASA and buoys" or source["lines"] != 1 or not source["fits"]:
                    failures.append((width, "temperature source", source))
                if width > height and (scale["lines"] != 1 or not scale["fits"] or
                                       min(hint["bottom"], scale["bottom"]) <= max(hint["top"], scale["top"])):
                    failures.append((width, "sideways notes", hint, scale))

        await page.set_viewport_size({"width": 390, "height": 844})
        await page.locator("#b3dCredits").click()
        await expect(page.locator("#b3dCreditsClose")).to_be_visible()
        if full not in await page.locator("#credCard").inner_text():
            failures.append("full water temperature credit missing")
        await page.locator("#b3dCreditsClose").click()
        await expect(page.locator("#credCard")).to_be_hidden()
        for hit in [
            dict(title="Paper reserve", text="Test reserve rule", depth="Depth 300 ft", protectedArea=True),
            dict(title="Invented Mexico note", text="", depth="Depth uncertain"),
        ]:
            await page.evaluate("hit => { testBottom.calls.hit = hit; }", hit)
            await page.touchscreen.tap(195, 330)
            line = await page.locator("#b3dPick").inner_text()
            if not line.startswith(hit["depth"]) or hit["title"] not in line or hit["text"] not in line:
                failures.append(("depth before note", line))
            caution = "These boundaries are CDFW’s as of Jan 1, 2019 and aren’t the legal lines: check CDFW’s map."
            if (caution in " ".join(line.split())) != bool(hit.get("protectedArea")):
                failures.append(("boundary caution", line))
            if hit.get("protectedArea") and not await page.locator(
                    '#b3dPick a[href="https://wildlife.ca.gov/OceanSportfishMap"]').is_visible():
                failures.append("missing CDFW map link")
        assert not failures, failures


async def north_reduced_motion(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        north = page.locator("#b3dNorth")
        box = await north.bounding_box()
        assert box and min(box["width"], box["height"]) >= 44, box
        await north.click()
        assert await page.evaluate("""() => {
            const turn = testBottom.calls.views.at(-1).state.turn;
            return ((turn % 360) + 360) % 360 === 0;
        }"""), "with reduced motion the camera should already face north"


async def app_transition(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        await page.evaluate("window.SFCBottomScreen.close('app')")
        await expect(page.locator("#b3dScreen")).to_be_hidden()
        assert not await page.evaluate("!!document.querySelector('#map').closest('[inert]')")


async def contrast(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        for selector in ("#b3dTitle", "#b3dScale", "#b3dSource"):
            ratio = await page.locator(selector).evaluate("""element => {
                const color = value => value.match(/[\\d.]+/g).map(Number);
                const luminance = ([r, g, b]) => [.2126, .7152, .0722].reduce((sum, weight, i) => {
                    const v = [r, g, b][i] / 255;
                    return sum + weight * (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
                }, 0);
                const foreground = luminance(color(getComputedStyle(element).color));
                const layers = [];
                for (let e = element; e; e = e.parentElement)
                    layers.push(color(getComputedStyle(e).backgroundColor));
                const [r, g, b] = layers.reverse().reduce((behind, [r, g, b, alpha = 1]) =>
                    behind.map((old, i) => old * (1 - alpha) + [r, g, b][i] * alpha), [38, 120, 156]);
                const background = luminance([r, g, b]);
                return (Math.max(foreground, background) + .05) /
                    (Math.min(foreground, background) + .05);
            }""")
            assert ratio >= 4.5, (selector, ratio)


async def resources(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        for visit in range(20):
            if visit:
                await page.evaluate("testBottom.open()")
            await expect(page.locator("#b3dCanvas")).to_be_visible()
            await page.locator("#b3dBack").click()
            await expect(page.locator("#b3dCanvas")).to_have_count(0)
            assert await page.evaluate("testBottom.calls.frees") == visit + 1
        assert await page.evaluate("""() => {
            const {reusedCanvases, views} = testBottom.calls;
            return !reusedCanvases && views.length === 20 &&
                views.every(({canvas}) => !canvas.deref()?.isConnected);
        }"""), "each visit must create and remove its own canvas"


async def svg_overlay(page):
    await expect(page.locator("#b3dScreen svg#b3dOverlay")).to_have_count(1)
    extra = await page.locator("#b3dScreen").evaluate("""screen => {
        const terrain = screen.querySelector('#b3dCanvas');
        const size = terrain.getBoundingClientRect();
        return [...screen.querySelectorAll('canvas')].filter(canvas => {
            if (canvas === terrain) return false;
            const rect = canvas.getBoundingClientRect();
            return (rect.width >= size.width - 1 && rect.height >= size.height - 1) ||
                (canvas.width >= size.width - 1 && canvas.height >= size.height - 1);
        }).map(canvas => ({id: canvas.id, width: canvas.width, height: canvas.height}));
    }""")
    assert not extra, f"second terrain-sized canvas: {extra}"


async def swap_resources(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        await expect(page.locator("#b3dScale")).to_contain_text("3 nm")
        await svg_overlay(page)
        await page.evaluate("testBottom.look({turn: 72, tilt: 46, x: 0.75, y: 1.25})"); await page.evaluate("testBottom.look({zoom: .75})")
        # The same scale can appear before and after the automatic grid swap.
        for _ in range(100):
            if await page.evaluate("testBottom.calls.views.length === 2"):
                break
            await asyncio.sleep(.05)
        assert await page.evaluate("testBottom.calls.views.length") == 2
        await expect(page.locator("#b3dScale")).to_contain_text("5.3 nm")
        await svg_overlay(page)
        timeline = await page.evaluate("testBottom.calls.timeline")
        assert timeline.count(["free", 4]) == timeline.count(["unmount", 4]) == 1, timeline
        wider = timeline.index(["view", 10])
        assert timeline.index(["free", 4]) < wider, timeline
        assert timeline.index(["unmount", 4]) < wider, timeline
        fine = await page.evaluate("testBottom.look()")
        assert (fine["turn"], fine["tilt"]) == (72, 46), fine

        # A detached canvas can still own a drawing. Allow the next view to
        # finish painting, then check reachability without holding the first one's assets.
        await page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        cdp = await page.context.new_cdp_session(page)
        try:
            await cdp.send("HeapProfiler.collectGarbage")
        finally:
            await cdp.detach()
        retained = await page.evaluate("testBottom.retainedWideAssets()")
        assert not retained, f"the first view's drawing assets kept while the next is drawn: {retained}"

        await page.evaluate("testBottom.look({zoom: .75})")
        for _ in range(100):
            if await page.evaluate("testBottom.calls.views.length === 3"): break
            await asyncio.sleep(.05)
        await expect(page.locator("#b3dScale")).to_contain_text("13 nm")
        await svg_overlay(page)
        await page.evaluate("testBottom.look({zoom: 4})")
        for _ in range(100):
            if await page.evaluate("testBottom.calls.views.length === 4"): break
            await asyncio.sleep(.05)
        await page.evaluate("testBottom.look({zoom: .75})")   # the 40 nm square is still held
        for _ in range(100):
            if await page.evaluate("testBottom.calls.views.length === 5"): break
            await asyncio.sleep(.05)
        result = await page.evaluate("""() => {
            const {gathers, views, reusedCanvases, timeline} = testBottom.calls;
            return {requests: gathers.map(({nm}) => nm), widths: views.map(({width}) => width),
                sameDepths: JSON.stringify(views[2].depths) === JSON.stringify(views.at(-1).depths),
                reusedCanvases, timeline};
        }""")
        assert result["requests"] == [4, 10, 40, 10], result
        assert result["widths"] == [4, 10, 40, 10, 40] and result["sameDepths"], result
        assert not result["reusedCanvases"], result
        timeline = result["timeline"]
        wide_again = len(timeline) - 1 - timeline[::-1].index(["view", 40])
        assert timeline.index(["free", 10]) < wide_again, result
        assert timeline.index(["unmount", 10]) < wide_again, result


LAYER_FIXTURE = """
() => {
    const lat0 = 68, lat1 = 70, lon0 = -121, lon1 = -119, w = 9, h = 9;
    const d = new Float32Array(w * h).fill(300);
    d[4 * w + 4] = NaN;
    const grid = {d, w, h, lat0, lat1, lon0, lon1, mx: 10000, my: 10000, missing: 1};
    const mercator = lat => Math.asinh(Math.tan(lat * Math.PI / 180));
    const north = mercator(lat1), south = mercator(lat0);
    const toSample = (_, {lat, lng}) => ({
        x: (lng - lon0) * (w - 1) / (lon1 - lon0),
        y: (north - mercator(lat)) * (h - 1) / (north - south),
    });
    const toLatLng = (_, x, y) => ({
        lat: Math.atan(Math.sinh(north - (north - south) * y / (h - 1))) * 180 / Math.PI,
        lng: lon0 + (lon1 - lon0) * x / (w - 1),
    });
    const paintSamples = [];
    const terrain = {skin(options) {
        paintSamples.push([options.color(1, 1, 300), options.color(2, 1, 300)]);
        return new ImageData(w, h);
    }};
    const first = toLatLng(grid, 1, 1);
    const names = [
        {name: "Paper Bank", latlng: first},
        {name: "Paper Point", latlng: toLatLng(grid, 3, 2)},
        {name: "Hidden Canyon", latlng: toLatLng(grid, 5, 3)},
        {name: "Outside Town", latlng: toLatLng(grid, 6, 3)},
        {name: "South Town", note: "Invented Mexico note", latlng: toLatLng(grid, 2, 6)},
    ];
    const area = {name: "Paper reserve", rule: "Test reserve rule", noTake: true,
        rings: [[[69, -121], [69.6, -121], [69.6, -120], [69, -120]]]};
    const data = {
        doubt: [[68.3, -120.8, 68.9, -120.1]], names, border: [],
        depth: {color: () => [10, 80, 150], range: [120, 900], ramp: "blue"},
        temp: {color: v => [v, 110, 205], range: [58, 72], ramp: "red",
            day: "Dec 25", credit: "Test thermal sensors",
            sample: ({lng}) => lng < -120.6 ? 61 : null},
        areas: [area],
        mpaAt: ({lat, lng}) => lat > 69 && lng < -120.5 ? area : null,
        inMexico: ({lat}) => lat < 69,
        mexicoNote: "Invented Mexico note",
        depthText: (feet, uncertain) => uncertain ? "Depth uncertain" : "Depth " + feet + " ft",
    };
    window.layerFixture = {
        grid, data, paintSamples,
        create() {
            return window.SFCBottomLayer.create({
                terrain, data, signal: new AbortController().signal, toSample, toLatLng,
            });
        },
    };
}
"""


@asynccontextmanager
async def test_layer(browser, base):
    context = await browser.new_context(service_workers="block", viewport={"width": 390, "height": 844})
    try:
        page = await context.new_page()
        origin = urlsplit(base).netloc
        shell = base + "_bottom_layer_test"

        async def local(route):
            url = urlsplit(route.request.url)
            if route.request.url == shell:
                await route.fulfill(content_type="text/html", body="<html><body></body></html>")
            elif url.scheme == "http" and url.netloc == origin:
                await route.continue_()
            else:
                await route.abort()

        await page.route("**/*", local)
        await page.goto(shell, timeout=60000)
        await page.evaluate(LAYER_FIXTURE)
        loaded = await page.evaluate("""url => new Promise(resolve => {
            const script = document.createElement('script');
            script.src = url;
            script.onload = () => resolve(typeof window.SFCBottomLayer?.create === 'function');
            script.onerror = () => resolve(false);
            document.head.appendChild(script);
        })""", base + "bottomlayer.js")
        assert loaded, "the local bottom layer has no callable create interface"
        yield page
    finally:
        await context.close()


async def doubt_mask(browser, base):
    async with test_layer(browser, base) as page:
        result = await page.evaluate("""() => {
            const fixture = layerFixture;
            const layer = fixture.create();
            const partial = layer.prepare(fixture.grid);
            fixture.data.doubt = [[67.9, -121.1, 70.1, -118.9]];
            const all = fixture.create().prepare(fixture.grid);
            return {doubt: partial.doubt, partial: partial.allUncertain, all: all.allUncertain};
        }""")
        assert not result["partial"] and result["all"], result
        assert len(result["doubt"]) == 1, result
        x0, y0, x1, y1 = result["doubt"][0]
        assert abs(x0 - .8) < .01 and abs(x1 - 3.6) < .01, result
        # Derived independently from the inverse Gudermannian at the fixture latitudes.
        assert abs(y0 - 4.4907) < .03 and abs(y1 - 6.8466) < .03, result


async def layer_colors(browser, base):
    async with test_layer(browser, base) as page:
        result = await page.evaluate("""() => {
            const {paintSamples, grid, create} = layerFixture;
            const layer = create();
            const prepared = layer.prepare(grid);
            const depth = layer.paint(grid, prepared, 'depth').key;
            const temp = layer.paint(grid, prepared, 'temp').key;
            return {paintSamples, depth, temp};
        }""")
        assert result["paintSamples"] == [[[10, 80, 150], [10, 80, 150]],
                                           [[61, 110, 205], [150, 150, 150]]], result
        assert "900" in result["depth"]["high"] and "ft" in str(result["depth"]), result
        assert "Dec 25" in result["temp"]["title"], result
        assert "58" in result["temp"]["low"] and "72" in result["temp"]["high"], result


LAYER_VIEW = """
() => {
    const {grid, create} = layerFixture;
    const layer = create();
    const prepared = layer.prepare(grid);
    const stage = document.createElement('div');
    const canvas = document.createElement('canvas');
    const overlay = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const labels = document.createElement('div');
    stage.style.cssText = 'position:fixed;inset:0;z-index:9999;background:#12202a';
    overlay.setAttribute('width', '390');
    overlay.setAttribute('height', '844');
    labels.style.cssText = 'position:absolute;inset:0';
    overlay.style.cssText = 'position:absolute;inset:0;pointer-events:none';
    stage.append(canvas, overlay, labels);
    document.body.append(stage);
    let offset = 0, point;
    const pose = {turn: 30, tilt: 34, zoom: 1, x: (grid.w - 1) / 2, y: (grid.h - 1) / 2};
    const view = {
        look: () => ({...pose}),
        at: (x, y) => ({x: 36 + x * 42 + offset, y: 160 + y * 72,
            hidden: x > 4.5 && x < 5.5, out: x > 5.5}),
        pick: () => point,
    };
    const mounted = layer.mount({canvas, view, grid, prepared, overlay, labels});
    const draw = () => mounted.render({width: 390, height: 844, avoid: []});
    draw();
    window.layerView = {
        names() {
            return [...labels.querySelectorAll('.b3dLabel')].map(name => ({
                text: name.textContent, transform: name.style.transform,
            }));
        },
        turn() { offset = 20; pose.turn = 60; draw(); },
        pick(x, y) { point = {x, y}; return mounted.pick(70, 250); },
    };
}
"""


async def projected_names(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("SFCBottomScreen.close('app')")
        names = await page.evaluate("""() => {
            testBottom.open('Trial Bank', undefined, {spots: [
                {n: 'Paper Bank', lat: 32.7, lon: -118.6},
                {n: 'Kite Ledge', lat: 32.68, lon: -118.6},
                {n: 'Private Bank', lat: 32.7, lon: -118.6, private: true}
            ]});
            return testBottom.calls.names;
        }""")
        assert names == ['Paper Bank', 'Kite Ledge'], names
    async with test_layer(browser, base) as page:
        await page.evaluate(LAYER_VIEW)
        result = await page.evaluate("""() => {
            const before = layerView.names();
            layerView.turn();
            return {before, after: layerView.names()};
        }""")
        before = result["before"]
        assert 2 <= len(before) <= 8, result
        names = {a["text"]: a["transform"] for a in before}
        assert "Paper Bank" in names and "Paper Point" in names, names
        assert not any("Hidden" in name or "Outside" in name for name in names), names
        assert all("Invented Mexico note" in name for name in names if "South Town" in name), names
        after = {a["text"]: a["transform"] for a in result["after"]}
        assert names["Paper Point"] and names["Paper Point"] != after["Paper Point"], result


async def area_pick(browser, base):
    async with test_layer(browser, base) as page:
        await page.evaluate(LAYER_VIEW)
        results = await page.evaluate("""() =>
            [layerView.pick(1, 1), layerView.pick(2, 7), layerView.pick(3, 1)]
        """)
        protected, mexico, depth = results
        assert protected["title"] == "Paper reserve" and protected["text"] == "Test reserve rule", results
        assert "Invented Mexico note" in (mexico["title"] + " " + mexico["text"]), results
        assert "Depth 300 ft" in (depth["title"] + " " + depth["text"]), results
        assert protected.get("depth") == "Depth 300 ft" and protected.get("protectedArea"), results
        assert mexico.get("depth") == "Depth 300 ft" and not mexico.get("protectedArea"), results
        doubtful = await page.evaluate("layerView.pick(2, 6)")
        assert doubtful["depth"] == "Depth uncertain" and "Invented Mexico note" in doubtful["title"], doubtful



async def overlapping_area_pick(browser, base):
    for first_no_take in (False, True):
        async with test_layer(browser, base) as page:
            notices = await page.evaluate("""firstNoTake => {
                const {grid, data} = layerFixture;
                const rectangle = (south, west, north, east) => [
                    [south, west], [north, west], [north, east], [south, east], [south, west],
                ];
                const noEntry = {
                    name: "Paper Inlet",
                    rule: "No entry permitted inside the marked boundary.",
                    noTake: false,
                    rings: [rectangle(69.35, -120.8, 69.7, -120.28)],
                };
                const noTake = {
                    name: "Paper Shoal",
                    rule: "Taking marine life is prohibited inside the reserve.",
                    noTake: true,
                    rings: [rectangle(69.45, -120.7, 69.8, -120.35)],
                };
                data.areas = firstNoTake ? [noTake, noEntry] : [noEntry, noTake];
                // The map's singular helper still returns its preferred match.
                data.mpaAt = ({lat, lng}) => data.areas.find(({rings: [ring]}) =>
                    ring[0][0] <= lat && lat <= ring[1][0] &&
                    ring[0][1] <= lng && lng <= ring[2][1]
                ) ?? null;
                data.inMexico = () => false;
                data.depthText = feet => Number.isFinite(feet)
                    ? "Test map depth: " + feet + " ft."
                    : "Test map has no depth reading.";
                grid.d[4 * grid.w + 3] = 100;
                grid.d[4 * grid.w + 5] = 900;
                return data.areas.map(({name, rule}) => [name, rule]);
            }""", first_no_take)
            await page.evaluate(LAYER_VIEW)
            result = await page.evaluate("""() => ({
                overlap: layerView.pick(2, 2),
                west: layerView.pick(3, 4),
                gap: layerView.pick(4, 4),
                east: layerView.pick(5, 4),
                gapIsMissing: Number.isNaN(layerFixture.grid.d[4 * layerFixture.grid.w + 4]),
            })""")
            assert result["overlap"], result
            overlap_text = " ".join(result["overlap"][part] for part in ("title", "text"))
            for name, rule in notices:
                assert overlap_text.count(name) == 1, (name, result)
                assert overlap_text.count(rule) == 1, (rule, result)
            for side, feet in (("west", 100), ("east", 900)):
                pick = result[side]
                assert pick and f"Test map depth: {feet} ft." in (pick["title"] + " " + pick["text"]), result
            assert result["gapIsMissing"], result
            gap = result["gap"]
            assert gap is None or "Test map has no depth reading." in (gap["title"] + " " + gap["text"]), result
            assert gap is None or "Test map depth:" not in (gap["title"] + " " + gap["text"]), result


DRAWING_FIXTURE = """
() => {
    const viewSize = 193;
    const spacing = 74080 / (viewSize - 1);
    const d = new Float32Array(viewSize * viewSize);
    for (let row = 0; row < viewSize; row++)
        for (let col = 0; col < viewSize; col++)
            d[row * viewSize + col] = 300 + row * 3 + 30 * Math.sin(col / 12);
    const grid = {d, w: viewSize, h: viewSize, lat0: 32.34, lat1: 33.0,
        lon0: -119.0, lon1: -118.22, mx: spacing, my: spacing, missing: 0};
    const areas = __TRIAL_AREAS__;
    const data = {
        getDepth() {}, doubt: [],
        depth: {color: feet => [25, 100 + Math.round(feet / 30), 160],
            range: [300, 900], ramp: "linear-gradient(to right, #32add0, #2366ae)"},
        temp: null,
        names: [[32.81, -118.77], [32.80, -118.53], [32.73, -118.49], [32.70, -118.72],
            [32.63, -118.47], [32.64, -118.80], [32.57, -118.56], [32.54, -118.68],
            [32.69, -118.66], [32.65, -118.56], [32.64, -118.64], [32.70, -118.58],
            [32.61, -118.59], [32.73, -118.63], [32.67, -118.61]]
            .map(([lat, lng], index) => ({latlng: {lat, lng}, name: "Test " + (index + 1),
                note: lat < 32.58 ? "Test boundary note" : undefined})),
        areas,
        border: [[32.58, -118.95], [32.58, -118.26]],
        inMexico: point => point.lat < 32.58, mexicoNote: "Test boundary note",
        mpaAt: ({lat, lng}) => areas.find(({rings: [[lo, , hi]]}) =>
            lo[0] <= lat && lat <= hi[0] && lo[1] <= lng && lng <= hi[1]) ?? null,
        depthText: () => "Depth 300 ft", loadAreas: async () => areas,
    };
    window.bottomDrawingFixture = {grid, data};
}
""".replace("__TRIAL_AREAS__", json.dumps(TRIAL_AREAS))


TIMING_FIXTURE = """
async () => {
    const actual = window.SFCBottom3D;
    const screen = window.SFCBottomScreen;
    if (typeof screen?.open !== 'function' || typeof window.SFCBottomLayer?.create !== 'function')
        return {unmeasured: 'The complete screen and layer are needed for timing.'};

    const {grid, data} = window.bottomDrawingFixture;
    const frame = window.requestAnimationFrame.bind(window);
    const originalFrame = window.requestAnimationFrame;
    let depthReady, firstFrame, settleFirst, finishTurn, view, lookTime = 0;
    let draws = 0, turning = false, stayedVisible = true;
    const costs = [];
    const first = new Promise(resolve => { settleFirst = resolve; });
    const turns = new Promise(resolve => { finishTurn = resolve; });
    function advance() {
        const start = performance.now();
        view.look({turn: 30 + (costs.length + 1) * .75});
        lookTime = performance.now() - start;
    }
    function contentReady() {
        const hint = document.querySelector('#b3dAreaHint');
        const terrain = document.querySelector('#b3dCanvas');
        const names = [...document.querySelectorAll('#b3dLabels .b3dLabel')]
            .filter(label => !label.hidden && label.getClientRects().length);
        return hint && !hint.hidden && hint.getClientRects().length &&
            terrain?.getClientRects().length && names.length >= 2;
    }
    window.requestAnimationFrame = callback => frame(timestamp => {
        const before = draws;
        const started = performance.now();
        callback(timestamp);
        const cost = performance.now() - started;
        if (draws === before) return;
        if (turning) {
            if (!contentReady()) stayedVisible = false;
            costs.push(cost + lookTime);
            if (costs.length === 36) {
                turning = false;
                finishTurn();
            } else {
                advance();
            }
        } else if (firstFrame === undefined && contentReady()) {
            // The next frame boundary follows the first complete paint opportunity.
            firstFrame = null;
            frame(() => {
                firstFrame = performance.now() - depthReady;
                settleFirst();
            });
        }
    });
    window.SFCBottom3D = {
        ...actual,
        gather: async () => {
            depthReady = performance.now();
            return grid;
        },
        view(canvas, options) {
            view = actual.view(canvas, {...options, onmove: () => {
                options.onmove();
                draws++;
            }});
            return view;
        },
    };
    const timeLimit = new Promise(resolve => setTimeout(() => resolve(false), 12000));
    try {
        screen.open({
            latlng: {lat: 32.67, lng: -118.61}, name: "Trial Bank",
            returnFocus: document.querySelector('#markIt'),
            host: {openCredits() {}, showGoTo() {}, formatPosition: () => "Trial Bank"},
            data,
        });
        if (!await Promise.race([first.then(() => true), timeLimit]))
            return {unmeasured: 'No complete terrain, name and area frame was observed.'};
        turning = true;
        advance();
        if (!await Promise.race([turns.then(() => true), timeLimit]))
            return {unmeasured: 'Fewer than 36 turning frames were observed.'};
        const overlayStillInView = contentReady();
        if (!stayedVisible || !overlayStillInView)
            return {unmeasured: 'The name or area overlay moved out of view during the turn.'};
        return {first: firstFrame, costs};
    } finally {
        screen.close('app');
        window.requestAnimationFrame = originalFrame;
        window.SFCBottom3D = actual;
    }
}
"""


async def render_budget(browser, base):
    trials = []
    for trial in range(1, 4):
        async with app(browser, base) as (page, _):
            await tap_place(page)
            await page.add_style_tag(url=base + "bottomscreen.css")
            for name in ("bottom3d.js", "bottomscreen.js"):
                await page.add_script_tag(url=base + name)
            assert await page.evaluate("typeof window.SFCBottomScreen?.open === 'function'"), (
                "first picture and turn budget unmeasured: screen open is unavailable"
            )
            await page.add_script_tag(url=base + "bottomlayer.js")
            await page.evaluate(DRAWING_FIXTURE)
            cdp = await page.context.new_cdp_session(page)
            try:
                await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
                result = await page.evaluate(TIMING_FIXTURE)
            finally:
                await cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
            assert "unmeasured" not in result, result
            assert len(result["costs"]) == 36, result
            first, turning = result["first"], median(result["costs"])
            trials.append((first, turning))
            print(f"3-D 4× trial {trial}: first picture {first:.1f} ms, "
                  f"middle of 36 turns {turning:.2f} ms ({browser.version})", flush=True)
    assert min(first for first, _ in trials) < 1500, trials
    assert min(turning for _, turning in trials) < 12, trials


async def memory_snapshot(cdp, browser_cdp, stage):
    await cdp.send("HeapProfiler.collectGarbage")
    result = await cdp.send("Runtime.getHeapUsage")
    usage = [f"page JS heap {result['usedSize'] / 2**20:.2f} MiB"]
    if "backingStorageSize" in result:
        usage.append(f"page backing storage {result['backingStorageSize'] / 2**20:.2f} MiB")
    processes = (await browser_cdp.send("SystemInfo.getProcessInfo"))["processInfo"]
    for kind in ("renderer", "GPU"):
        pss = []
        for process in processes:
            if process["type"].lower() != kind.lower():
                continue
            try:
                totals = Path(f"/proc/{process['id']}/smaps_rollup").read_text()
                proportional = re.search(r"^Pss:\s+(\d+) kB$", totals, re.M)
                if proportional is None:
                    raise ValueError("Pss absent")
                pss.append(int(proportional[1]))
            except (OSError, ValueError):
                pss = []
                break
        usage.append(f"{kind} process PSS {sum(pss) / 1024:.2f} MiB" if pss else f"{kind} process PSS unavailable")
    print(f"3-D memory, {stage}: {', '.join(usage)}", flush=True)


async def drawing_memory(browser, base):
    print("3-D memory: local Chromium with invented depths after forced GC. "
          "Process PSS includes browser overhead and excludes dedicated GPU memory. "
          "These readings do not measure native iPhone Safari memory.", flush=True)
    async with app(browser, base) as (page, _):
        await tap_place(page)
        cdp = await page.context.new_cdp_session(page)
        browser_cdp = await browser.new_browser_cdp_session()
        try:
            await memory_snapshot(cdp, browser_cdp, "map alone")
            await page.add_style_tag(url=base + "bottomscreen.css")
            for name in ("bottom3d.js", "bottomscreen.js", "bottomlayer.js"):
                await page.add_script_tag(url=base + name)
            await page.evaluate(DRAWING_FIXTURE)
            await page.evaluate("""() => {
                const {grid, data} = window.bottomDrawingFixture;
                delete window.bottomDrawingFixture;
                const terrain = window.SFCBottom3D;
                const originalGather = terrain.gather;
                terrain.gather = async () => {
                    terrain.gather = originalGather;
                    return grid;
                };
                window.SFCBottomScreen.open({
                    latlng: {lat: 32.67, lng: -118.61}, name: "Trial Bank",
                    returnFocus: document.querySelector('#markIt'),
                    host: {openCredits() {}, showGoTo() {}, formatPosition: () => "Trial Bank"},
                    data,
                });
            }""")
            await expect(page.locator("#b3dCanvas")).to_be_visible()
            await expect(page.locator("#b3dLabels .b3dLabel").first).to_be_visible()
            await expect(page.locator("#b3dAreaHint")).to_be_visible()
            await svg_overlay(page)
            await page.locator("#b3dCanvas").evaluate("""canvas => {
                const gl = canvas.getContext('webgl');
                if (!gl || gl.isContextLost()) throw new Error('No live terrain WebGL context');
                canvas.addEventListener('webglcontextlost', () => {
                    window.testBottomContextLost = true;
                }, {once: true});
            }""")
            await memory_snapshot(cdp, browser_cdp, "3-D open")
            await page.locator("#b3dBack").click()
            await expect(page.locator("#b3dCanvas")).to_have_count(0)
            await page.wait_for_function("() => (window.testBottomContextLost === true)")
            await memory_snapshot(cdp, browser_cdp, "after closing")
        finally:
            await browser_cdp.detach()
            await cdp.detach()


TESTS = {
    "01-shipped-on": shipped_on,
    "01-switched-off": switched_off,
    "01-readout-entry": readout_entry,
    "01-menu-entry": menu_entry,
    "02-lazy-assets-and-retry": first_asset_failure,
    "03-dialog-and-history": dialog_and_history,
    "04-camera-and-wide-grid": width_and_loading,
    "05-partial-depth": partial_depth,
    "06-mercator-doubt-mask": doubt_mask,
    "07-map-color-sampling": layer_colors,
    "08-projected-public-names": projected_names,
    "09-area-mexico-depth-tap": area_pick,
    "09-overlapping-area-notices": overlapping_area_pick,
}


async def run(base, selected, tests):
    failed = 0
    async with async_playwright() as playwright:
        executable = os.environ.get("CHROMIUM_EXECUTABLE")
        browser = await playwright.chromium.launch(
            executable_path=executable, env=REAL_CLOCK,
            args=["--enable-unsafe-swiftshader", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
        )
        try:
            for name, test in tests.items():
                if selected and name not in selected:
                    continue
                try:
                    await test(browser, base)
                except Exception as error:
                    failed += 1
                    print(f"FAIL {name}: {error}", flush=True)
                else:
                    print(f"PASS {name}", flush=True)
        finally:
            await browser.close()
    print(f"{len(selected or tests) - failed} passed, {failed} failed", flush=True)
    return bool(failed)


def main(tests=TESTS):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8796/")
    parser.add_argument("--web-dir", type=Path)
    parser.add_argument("--only", action="append", choices=tests)
    args = parser.parse_args()
    if args.web_dir:
        handler = partial(QuietHandler, directory=str(args.web_dir))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                return asyncio.run(run(f"http://127.0.0.1:{server.server_port}/", args.only, tests))
            finally:
                server.shutdown()
                worker.join()
    base = urlsplit(args.base)
    if base.scheme != "http" or base.hostname != "127.0.0.1":
        parser.error("use a local http://127.0.0.1 address")
    return asyncio.run(run(args.base.rstrip("/") + "/", args.only, tests))


if __name__ == "__main__":
    raise SystemExit(main())
