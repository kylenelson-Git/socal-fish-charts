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


TESTS = {
    "01-shipped-off": shipped_off,
    "01-readout-entry": readout_entry,
    "01-menu-entry": menu_entry,
}


async def run(base, selected):
    failed = 0
    async with async_playwright() as playwright:
        executable = os.environ.get("CHROMIUM_EXECUTABLE")
        browser = await playwright.chromium.launch(
            executable_path=executable,
            args=["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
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
