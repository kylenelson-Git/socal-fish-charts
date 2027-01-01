"""A first visit with a stalled script. Run python -B tools/test_first_visit_retry.py."""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import Error, async_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://first-visit.test"
NOW = datetime(2027, 5, 1, 18, tzinfo=timezone.utc)
WAIT = "Still loading. The signal is weak."
OFFER = "Part of the app didn’t load. Check your signal and tap to try again."
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
CHART = {
    "built": NOW.isoformat(), "days": ["May 1"], "sdays": [],
    "grid": {"lat0": 32, "lon0": -119, "res": 1, "nx": 3, "ny": 3},
    "temp": "t8:" + "Pz8/" * 3, "depth": "q8:" + "Pz8/" * 3,
    "land": [], "rings": [], "brk": [], "contFm": [], "range": [60, 64],
    "buoys": [], "stats": {},
    "headline": {"h1": "Example chart", "lede": "", "buoyEnd": "May 1"},
}


async def shell(route, name):
    await route.fulfill(path=WEB / name, content_type="text/javascript" if name.endswith(".js") else None)


async def banner(page, text, tap=False):
    state = await page.evaluate("""() => {
        const b = document.querySelector('#partLost');
        if (!b) return null;
        const r = b.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2;
        return [b.innerText, b.dataset.tap === '1', r.height >= 44 && r.top >= 0 &&
                r.bottom <= innerHeight && document.elementFromPoint(x, y) === b, x, y];
    }""")
    assert state and state[:3] == [text, tap, True], state
    return state[3:]


async def visit(context, target, mode):
    documents, requests, held, errors = [], [], [], []
    retried = asyncio.Event()
    restored = False

    async def serve(route):
        req = route.request
        u = urlsplit(req.url)
        if f"{u.scheme}://{u.netloc}" != ORIGIN or req.method != "GET":
            return await route.abort()
        name = u.path.lstrip("/")
        if name == "index.html":
            documents.append(req.url)
        if name == target:
            requests.append(req.resource_type)
            if req.resource_type == "fetch":
                retried.set()
            if not restored:
                if mode == "drop" and len(requests) == 1:
                    return await route.abort("connectionfailed")
                if mode == "once" and len(requests) > 1:
                    return await shell(route, name)
                if mode != "drop" and (req.resource_type == "script" or mode != "loop"):
                    held.append(route)
                    return
        if name == "data/app.json":
            return await route.fulfill(json=CHART)
        if name == "data/spots.json":
            return await route.fulfill(json={"ports": [{"n": "Example", "lat": 33, "lon": -118, "out": 0}], "spots": []})
        if name in SHELL:
            return await shell(route, name)
        return await route.abort()

    await context.route("**/*", serve)
    await context.route_web_socket("**/*", lambda ws: ws.close())
    # Chromium stays offline. Simulate just the browser's signal and controller indicators.
    await context.add_init_script("""(() => {
        if (location.origin !== 'https://first-visit.test') return;
        const mode = '%s';
        Object.defineProperty(navigator, 'onLine', {value: mode !== 'offline'});
        if (mode === 'controlled') {
            const w = new EventTarget();
            w.controller = {};
            Object.defineProperty(navigator, 'serviceWorker', {value: w});
        }
        localStorage.setItem('sfc.portSet', '1');
        localStorage.setItem('sfc.tipsSeen', '1');
    })()""" % mode)
    page = await context.new_page()
    page.set_default_timeout(4000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    await page.clock.install(time=NOW - timedelta(minutes=1))
    await page.clock.pause_at(NOW)

    async def ready(count):
        await page.wait_for_selector("body[data-ready='1'] #home:not([hidden]) #tiles .htile")
        assert await page.evaluate("""() => !!document.querySelector('#ver').textContent &&
            !document.querySelector('#partLost') && !sessionStorage.getItem('sfc.again')""")
        assert len(documents) == count, documents

    try:
        await page.goto(ORIGIN + "/index.html", wait_until="commit")
        if mode == "drop":
            await ready(2)
            assert requests.count("fetch") == 1, requests
            return
        await page.wait_for_selector(f'script[src="{target}"]', state="attached")
        await page.clock.run_for(21000)
        await banner(page, WAIT)
        assert len(documents) == 1 and requests == ["script"], requests
        if mode == "delayed":
            await shell(held.pop(0), target)
            await ready(1)
            await page.clock.run_for(42000)
            assert requests == ["script"] and len(documents) == 1, requests
            return
        if mode in ("once", "loop"):
            async with page.expect_event("framenavigated", predicate=lambda f: f == page.main_frame):
                await page.clock.run_for(10000)
            if mode == "once":
                await ready(2)
                assert requests == ["script", "fetch", "script"], requests
                return
            await page.wait_for_selector(f'script[src="{target}"]', state="attached")
            await page.clock.run_for(63000)
            await banner(page, OFFER, True)
            assert len(documents) == 2 and requests == ["script", "fetch", "script"], requests
            return
        await page.clock.run_for(10000)
        if mode == "late_failure":
            await asyncio.wait_for(retried.wait(), 2)
            assert requests == ["script", "fetch"], requests
            await held.pop(0).abort("connectionfailed")
            await page.wait_for_load_state("domcontentloaded")
            # The first offered tap must work, even if the original failed during the retry.
            if not await page.locator("#partLost").get_attribute("data-tap"):
                await banner(page, WAIT)
                await page.clock.run_for(29000)
            point = await banner(page, OFFER, True)
            elapsed = await page.evaluate("Date.now()") - int(NOW.timestamp() * 1000)
            print(f"  first offer at {elapsed} ms after original failed at 31000 ms", flush=True)
            assert elapsed <= 60000 and len(documents) == 1 and requests == ["script", "fetch"]
            restored = True
            async with page.expect_request(lambda r: r.resource_type == "fetch" and
                                           r.url == ORIGIN + "/" + target):
                await page.touchscreen.tap(*point)
            await ready(2)
            assert requests == ["script", "fetch", "fetch", "script"], requests
            return
        if mode == "original":
            await asyncio.wait_for(retried.wait(), 2)
            assert requests == ["script", "fetch"], requests
            await shell(held.pop(0), target)
            await ready(1)
            await shell(held.pop(0), target)
            await page.clock.run_for(40000)
            await ready(1)
            return
        if mode == "stalled":
            # The page clock can abort the 30 s retry before Playwright's
            # route handler sees the request. Observe it at 31 s, then let
            # the same deadline expire with the response still held.
            await asyncio.wait_for(retried.wait(), 2)
            assert requests == ["script", "fetch"], ("expected one automatic retry", requests)
        await page.clock.run_for(31000)
        point = await banner(page, OFFER, True)
        assert len(documents) == 1, documents
        if mode in ("offline", "controlled"):
            assert requests == ["script"], requests
            return
        assert requests == ["script", "fetch"], ("expected one automatic retry", requests)
        await page.clock.run_for(30000)
        assert requests == ["script", "fetch"] and len(documents) == 1, requests
        restored = True
        await page.touchscreen.tap(*point)
        await ready(2)
        assert requests == ["script", "fetch", "fetch", "script"], requests
    finally:
        for route in held:
            try:
                await route.abort()
            except Error:
                pass  # navigation already cancelled it
        print(f"  {mode} {target}: {requests}, documents={len(documents)}", flush=True)
        assert not errors, errors


async def main():
    cases = [(name, "stalled") for name in ("app.js", "vendor/leaflet.js", "home.js")]
    cases += [("app.js", mode) for mode in ("delayed", "original", "late_failure", "once", "loop", "offline", "controlled", "drop")]
    failed = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update", "--disable-quic",
            "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
        ])
        try:
            for name, mode in cases:
                context = await browser.new_context(
                    viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                    offline=True, service_workers="block", timezone_id="America/Los_Angeles",
                )
                try:
                    await asyncio.wait_for(visit(context, name, mode), 18)
                    print("PASS", mode, name, flush=True)
                except Exception as exc:
                    failed += 1
                    print("FAIL", mode, name, repr(exc), flush=True)
                finally:
                    await asyncio.wait_for(context.close(), 5)
        finally:
            await asyncio.wait_for(browser.close(), 5)
    print(f"{len(cases) - failed} passed, {failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(asyncio.wait_for(main(), 150)))
