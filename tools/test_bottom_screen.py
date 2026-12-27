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
import re
from threading import Thread
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect
import patient  # Count waits in the browser's own time.


WATER = (32.67, -118.61)
LAND = (32.67, -117.45)
DAY = datetime(2026, 12, 25, 20, tzinfo=timezone.utc)
ASSETS = {"bottom3d.js", "bottomscreen.js", "bottomscreen.css", "bottomlayer.js"}
FLAG_OFF = re.compile(r"(\bbottom3d\s*:\s*)(?:false|!1)(?=\s*[,}])")
STATE = {"mode": "gray", "cur": "off", "cross": False, "port": 0}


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
            elif url.path.endswith("/app.js") and enabled:
                response = await route.fetch(max_redirects=0)
                script, matches = FLAG_OFF.subn(r"\g<1>true", await response.text(), count=1)
                assert matches == 1, "the shipped app must declare bottom3d off"
                await route.fulfill(response=response, body=script)
            elif url.path.endswith("/data/app.json"):
                await route.fulfill(json=chart_fixture())
            elif url.path.endswith("/data/spots.json"):
                await route.fulfill(json={
                    "spots": [],
                    "ports": [{"n": "Test Harbor", "lat": LAND[0], "lon": LAND[1]}],
                    "boundary": [[32.25, -119.5], [32.25, -117.2]],
                })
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


async def shipped_off(browser, base):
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
        await expect(button).to_contain_text("See the bottom in 3-D")
        assert (await button.bounding_box())["height"] >= 44
        assert await button.evaluate("""entry =>
            entry.parentElement.firstElementChild === entry ||
            entry.parentElement.parentElement.firstElementChild === entry.parentElement
        """), "the 3-D row should be the first thing in Bottom's menu"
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
    const calls = {gathers: [], views: [], skins: 0, credits: 0, frees: 0, picks: 0};
    const depths = () => {};
    let release;
    const pending = new Promise(resolve => { release = resolve; });
    const terrain = {
        can: () => true,
        gather: async query => {
            calls.gathers.push({nm: query.nm, usesDepth: query.get === depths});
            await pending;
            const meters = query.nm * 1852;
            return {d: Float32Array.of(100, 300, 900, 300, 300, 900, 300, 900, 100),
                w: 3, h: 3, lat0: 32.4, lat1: 32.9, lon0: -118.9, lon1: -118.3,
                mx: meters, my: meters, missing: 1};
        },
        skin: () => new ImageData(3, 3),
        view(canvas, options) {
            const state = {turn: 30, tilt: 34, zoom: 1, x: 1, y: 1};
            const draw = canvas.getContext("2d");
            draw.fillStyle = "#26789c";
            draw.fillRect(0, 0, canvas.width, canvas.height);
            calls.views.push({canvas, stretch: options.stretch, state});
            return {
                look(next) {
                    if (next) {
                        Object.assign(state, next);
                        options.onmove();
                    }
                    return {...state};
                },
                at: () => ({x: canvas.clientWidth / 2, y: canvas.clientHeight / 2}),
                pick: () => ({x: 1, y: 1}), size: () => options.onmove(),
                skin: () => { calls.skins++; },
                free: () => { calls.frees++; },
            };
        },
    };
    window.SFCBottom3D = terrain;
    window.SFCBottomLayer = {create: () => ({
        prepare: () => ({doubt: [], allUncertain: false}),
        paint: (grid, prepared, mode) => ({
            image: new ImageData(3, 3),
            key: mode === 'temp'
                ? {title: 'Water temp, Dec 25', low: '58', high: '72 °F', ramp: 'blue'}
                : {title: 'Depth', low: '100', high: '900 ft', ramp: 'blue'},
        }),
        mount: () => ({
            render: () => ({uncertainVisible: false, areasVisible: false}),
            pick: () => { calls.picks++; return {title: "Test reserve", text: "Test rule"}; },
            free() {},
        }),
        setAreas() {}, free() {},
    })};
    window.testBottom = {
        calls, release,
        open(name = "Trial Bank") {
            const api = window.SFCBottomScreen;
            if (typeof api?.open !== 'function') return false;
            const returnFocus = document.querySelector("#markIt");
            returnFocus.focus();
            api.open({
                latlng: {lat: 32.67, lng: -118.61}, name, returnFocus,
                host: {
                    openCredits: () => { calls.credits++; },
                    showGoTo() {},
                    formatPosition: () => "32.670 N, 118.610 W",
                },
                data: {
                    getDepth: depths, doubt: [],
                    depth: {range: [100, 900], ramp: "blue", color: () => [20, 125, 150]},
                    temp: {range: [58, 72], ramp: "blue", day: "Dec 25", credit: "Test thermal sensors",
                        color: () => [245, 90, 30], sample: () => 65},
                    names: [], border: [], inMexico: () => false, mexicoNote: "",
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
        await expect(page.locator("#b3dScale")).to_contain_text("40 nm")
        setup = await page.evaluate("""() => {
            const {gathers, views} = testBottom.calls;
            return [gathers, views.map(view => [view.stretch, view.state])];
        }""")
        assert setup == [[{"nm": 40, "usesDepth": True}],
                         [[6, {"turn": 30, "tilt": 34, "zoom": 1, "x": 1, "y": 1}]]], setup


async def partial_depth(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        await expect(page.locator("#b3dStatus")).to_have_text("Some depths are missing.")


async def credits(browser, base):
    async with test_screen(browser, base) as page:
        await page.evaluate("testBottom.release()")
        await expect(page.locator("#b3dScale")).to_have_text("Heights stretched 6 times · about 40 nm across")
        await expect(page.locator("#b3dSource")).to_have_text("NOAA depths · not for navigation")
        await expect(page.locator("#b3dCredits")).to_have_text("All credits")
        await page.locator("#b3dCredits").click()
        assert await page.evaluate("testBottom.calls.credits") == 1
        await page.locator("#b3dTemp").click()
        await expect(page.locator("#b3dTempCredit")).to_contain_text("Test thermal sensors")
        await expect(page.locator("#b3dTemp")).to_have_attribute("aria-pressed", "true")
        assert await page.evaluate("testBottom.calls.skins") == 1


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
            const canvases = testBottom.calls.views.map(view => view.canvas);
            return new Set(canvases).size === 20 && canvases.every(canvas => !canvas.isConnected);
        }"""), "each visit must create and remove its own canvas"


TESTS = {
    "01-shipped-off": shipped_off,
    "01-readout-entry": readout_entry,
    "01-menu-entry": menu_entry,
    "02-lazy-assets-and-retry": first_asset_failure,
    "03-dialog-and-history": dialog_and_history,
    "04-camera-and-wide-grid": width_and_loading,
    "05-partial-depth": partial_depth,
    "10-width-and-credits": credits,
    "11-north-reduced-motion": north_reduced_motion,
    "12-app-transition": app_transition,
    "13-readable-contrast": contrast,
    "14-disposal": resources,
}


async def run(base, selected):
    failed = 0
    async with async_playwright() as playwright:
        executable = os.environ.get("CHROMIUM_EXECUTABLE")
        browser = await playwright.chromium.launch(
            executable_path=executable,
            args=["--enable-unsafe-swiftshader", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
        )
        try:
            for name, test in TESTS.items():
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
    print(f"{len(selected or TESTS) - failed} passed, {failed} failed", flush=True)
    return bool(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8796/")
    parser.add_argument("--web-dir", type=Path)
    parser.add_argument("--only", action="append", choices=TESTS)
    args = parser.parse_args()
    if args.web_dir:
        handler = partial(QuietHandler, directory=str(args.web_dir))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                return asyncio.run(run(f"http://127.0.0.1:{server.server_port}/", args.only))
            finally:
                server.shutdown()
                worker.join()
    base = urlsplit(args.base)
    if base.scheme != "http" or base.hostname != "127.0.0.1":
        parser.error("use a local http://127.0.0.1 address")
    return asyncio.run(run(args.base.rstrip("/") + "/", args.only))


if __name__ == "__main__":
    raise SystemExit(main())
