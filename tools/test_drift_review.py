"""Offline browser regressions for the drift planner.

Run with python tools/test_drift_review.py, or supply --root PATH to replay
the same file against another checkout. The gate can supply its loopback URL.
"""
import argparse
import asyncio
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address
import json
import math
from pathlib import Path
import re
import ssl
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright


FIXTURE = "tools/fixtures/data-2026-12-11"
DAY = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
UNCONFIRMED_DAY = datetime(2027, 7, 10, 20, 15, tzinfo=timezone.utc)
OPEN_WATER = (33.37, -118.22)
DANA_HARBOR = (33.4600, -117.7000)
UNCERTAIN_WATER = (32.42, -117.29)
OWN_WATER = (33.6914, -118.2738)
RESERVE = "Test Marine Reserve"

GPS = """(() => {
    let id = 0, last = null;
    const watchers = new Map();
    Object.defineProperty(Navigator.prototype, 'geolocation', {get: () => ({
        watchPosition(ok, error) { watchers.set(++id, {ok, error}); return id; },
        clearWatch(id) { watchers.delete(id); },
        getCurrentPosition(ok, error) { last ? ok(last) : error({code: 2}); }
    })});
    window.fixBoat = ([latitude, longitude, speed, heading]) => {
        last = {coords: {latitude, longitude, speed, heading, accuracy: 6},
                timestamp: Date.now()};
        for (const {ok} of watchers.values()) ok(last);
    };
    window.giveBoat = p => { for (const {ok} of watchers.values()) ok(p); };
    window.gpsWatches = () => watchers.size;
})();"""

UPDATE = """(() => {
    const worker = new EventTarget();
    worker.controller = {};
    const listen = worker.addEventListener.bind(worker);
    worker.addEventListener = (type, ...rest) => {
        if (type === 'controllerchange') window.updateRegistered = true;
        listen(type, ...rest);
    };
    worker.register = async () => {
        return {update: async () => {}};
    };
    Object.defineProperty(Navigator.prototype, 'serviceWorker', {get: () => worker});
    window.replaceController = () => {
        worker.controller = {};
        worker.dispatchEvent(new Event('controllerchange'));
    };
})();"""

STATE = """() => {
    const drift = sfcT.drift.D, watch = drift?.watch;
    const text = id => document.querySelector(id)?.textContent.trim() || '';
    return { mode: drift?.mode, at: drift?.at, fixes: watch?.now.length,
             watches: gpsWatches(), title: text('#dpT'), warn: text('#dpW'),
             notes: text('#dpO'), numbers: text('#dpN'), stop: text('#dpR'),
             passes: watch?.passes.map(p => p.length),
             tags: [...document.querySelectorAll('.dtag')].map(e => e.textContent),
             zoom: sfcT.map.getZoom(), center: sfcT.map.getCenter() };
}"""


class FixtureError(Exception):
    """The browser did not reach the state the scenario requires."""


class BehaviorFailure(Exception):
    """The browser reached the test state and exhibited the wrong behavior."""


def require(condition, detail):
    if not condition:
        raise FixtureError(detail)


def check(condition, detail):
    if not condition:
        raise BehaviorFailure(detail)


def loopback_tls():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "127.0.0.1")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime(2026, 1, 1, tzinfo=timezone.utc))
        .not_valid_after(datetime(2036, 1, 1, tzinfo=timezone.utc))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(IPv4Address("127.0.0.1"))]),
                       critical=False)
        .sign(key, hashes.SHA256())
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with TemporaryDirectory(prefix="drift-loopback-") as directory:
        pem = Path(directory) / "loopback.pem"
        pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ))
        tls.load_cert_chain(pem)
    return tls


@contextmanager
def serve(root, secure=False):
    web = root / "web"
    fixture = root / FIXTURE
    require((web / "drift.js").is_file() and (fixture / "app.json").is_file(),
            f"Missing app or pinned gate fixture in {root}")

    class Handler(SimpleHTTPRequestHandler):
        def translate_path(self, path):
            local = Path(super().translate_path(path))
            relative = local.relative_to(web)
            if relative.parts[:1] == ("data",):
                return str(fixture.joinpath(*relative.parts[1:]))
            return str(local)

        def log_message(self, *_args):
            pass

    class Server(ThreadingHTTPServer):
        request_queue_size = 128

    with Server(("127.0.0.1", 0), lambda *a: Handler(*a, directory=str(web))) as server:
        if secure:
            server.socket = loopback_tls().wrap_socket(server.socket, server_side=True)
        scheme = "https" if secure else "http"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"{scheme}://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def loopback_url(url):
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname != "127.0.0.1" or parts.path not in ("", "/"):
        raise ValueError("Expected a gate URL of the form http://127.0.0.1:PORT/")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("Expected a plain loopback origin")
    return url.rstrip("/") + "/"


def advance_position(point, knots, heading, seconds):
    lat, lon = point
    distance = knots * 0.514444 * seconds
    angle = math.radians(heading)
    return (
        lat + distance * math.cos(angle) / 111195,
        lon + distance * math.sin(angle) / (111195 * math.cos(math.radians(lat))),
    )


def noaa_zoom(url):
    """Recover the requested zoom from the Web Mercator tile and its one-pixel padding."""
    west, _, east, _ = map(float, parse_qs(urlsplit(url).query)["bbox"][0].split(","))
    return round(math.log2(2 * math.pi * 6378137 * 258 / (256 * (east - west))))


class DriftPage:
    def __init__(self, page, base):
        self.page = page
        self.base = base
        self.depth_requests = []
        self.own_requests = []
        self.documents = []
        self.errors = []
        self.block_own = False
        self.reserve = False

    async def route(self, route):
        url = route.request.url
        parts = urlsplit(url)
        if parts.hostname == "gis.ngdc.noaa.gov" and "/DEM_global_mosaic/ImageServer/" in parts.path:
            self.depth_requests.append(url)
        if not url.startswith(self.base):
            await route.abort()
            return
        if route.request.resource_type == "document":
            self.documents.append(url)
        if parts.path.startswith("/tiles/usgs/"):
            self.own_requests.append(parts.path)
            if self.block_own:
                await route.fulfill(status=404)
                return
        if parts.path == "/data/mpa.json" and self.reserve:
            # A broad synthetic reserve containing the entire start segment.
            area = {"name": RESERVE, "noTake": True, "rule": "No fishing of any kind",
                    "rings": [[[33.34, -118.25], [33.34, -118.19],
                               [33.40, -118.19], [33.40, -118.25],
                               [33.34, -118.25]]]}
            await route.fulfill(json={"areas": [area]})
        else:
            await route.continue_()

    async def open(self, *, width=390, date=DAY, reserve=False, secure=False, chart_only=False):
        self.reserve = reserve
        p = self.page
        await p.set_viewport_size({"width": width, "height": 568 if width == 320 else 844})
        await p.route("**/*", self.route)
        p.on("pageerror", lambda error: self.errors.append(str(error)))
        await p.clock.install(time=date - timedelta(minutes=2))   # (it runs until the next line, which can't go back)
        await p.clock.pause_at(date)
        state = {"port": 2, "mode": "temps", "screen": "day", "speed": 20, "navDash": True}
        if chart_only:
            state.update(under="chart", dCont="off")
        values = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"',
                  "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(date.timestamp() * 1000)),
                  "sfc.state": json.dumps(state)}
        await p.add_init_script(
            GPS + (UPDATE if secure else "") + f"""
            if (!localStorage.getItem('sfc.test'))
                for (const [key, value] of Object.entries({json.dumps(values)}))
                    localStorage.setItem(key, value);
            """
        )
        await p.goto(self.base + "index.html#map", wait_until="domcontentloaded", timeout=60000)   # opening alone gets a minute: a crowded machine took over 7 seconds (2 of 45 tries under load, Dec 29, 2026)
        await p.locator("body[data-ready='1']").wait_for(state="attached", timeout=60000)   # part of the opening: over 7 seconds once on GitHub, Dec 30, 2026
        require(await p.evaluate("!!window.sfcT?.drift?.api()"), "Drift module did not load")
        await p.evaluate("""sfcT.drift.set({
            cur: {u: .25, v: 0, from: 'synthetic current'}, wind: {kt: 0, dir: 270}
        })""")
        await self.tick()
        await p.evaluate("document.querySelector('#toast').hidden = true")

    async def state(self):
        return await self.page.evaluate(STATE)

    async def tick(self, seconds=3.1):
        await self.page.clock.fast_forward(round(seconds * 1000))

    async def words(self, selector):
        loc = self.page.locator(selector)
        return (await loc.inner_text()).strip() if await loc.is_visible() else ""

    async def press(self, selector):
        # Use the same DOM click path as the gate harness with the clock paused. Found and pressed in one step inside the page: a locator
        # finds the nodes in one step and hands them over in the next, and on a crowded machine the card was drawn again in between, so the
        # button it handed over was no longer on the page (Dec 29, 2026, run 52678942173; 4 of 70 tries here under load).
        clicked = await self.page.evaluate("""selector => {
            const el = [...document.querySelectorAll(selector)].find(e => e.checkVisibility() && !e.disabled);
            if (!el) return false;
            el.click();
            return true;
        }""", selector)
        require(clicked, f"Cannot click {selector}: {await self.state()}")

    async def tap(self, point, zoom=None):
        await self.page.evaluate("""([lat, lon, zoom]) => {
            const map = sfcT.map, ll = L.latLng(lat, lon);
            if (zoom !== null) map.setView(ll, zoom, {animate: false});
            map.fire('click', {latlng: ll});
        }""", [*point, zoom])

    async def plan(self, point=OPEN_WATER):
        await self.tap(point, 15)
        await self.press("#driftIt")
        require((await self.state())["mode"] == "plan", "Drift plan did not open")
        await self.tick()

    async def start(self, point=OPEN_WATER):
        await self.plan(point)
        await self.press("[data-dp=go-live]")
        state = await self.state()
        require(state["mode"] == "live" and state["watches"] == 1, state)

    async def fix(self, point, knots, heading):
        await self.page.evaluate("fixBoat", [*point, knots * .514444, heading])

    async def track(self, point, knots=.6, heading=90, seconds=240, step=10):
        for _ in range(seconds // step):
            await self.tick(step)
            point = advance_position(point, knots, heading, step)
            await self.fix(point, knots, heading)
        await self.tick()
        return point

    async def mature(self, point=OPEN_WATER, knots=.6, heading=90):
        await self.fix(point, knots, heading)
        point = await self.track(point, knots=knots, heading=heading)
        state = await self.state()
        require(state["title"].startswith("Drifting") and state["fixes"] >= 20, state)
        return point

    async def rockfish(self):
        require(await self.page.evaluate("""() => {
            const fish = document.querySelector('#planFish');
            fish.value = 'Rockfish';
            return fish.value === 'Rockfish';
        }"""), "Rockfish is missing from the species picker")

    async def wait_for(self, selector, text):
        await self.page.wait_for_function(
            """([selector, text]) => document.querySelector(selector)?.textContent.includes(text)""",
            arg=[selector, text], polling=50,
        )


async def boat_depth_requests(app):
    # The chart has no relief-depth requests of its own, so this measures the drift.
    await app.open(chart_only=True)
    await app.start()
    # Fail the app-owned response too, so a close NOAA fallback would be visible.
    app.block_own = True
    await app.page.evaluate("() => { sfcT.map.setView([33.6914, -118.2738], 15, {animate: false}); }")
    await app.page.wait_for_function("""() => {
        const pt = sfcT.map.project([33.6914, -118.2738], 15).divideBy(256).floor();
        return !!SFCDepth.usgsOf(15, pt.x, pt.y);
    }""", polling=50)
    app.depth_requests.clear()
    app.own_requests.clear()
    await app.fix(OWN_WATER, .6, 90)
    await app.tick()
    # Both sources are intercepted. Allow file-not-found promises and the depth fallback to settle.
    for _ in range(5):
        await app.tick(4)
    zooms = [noaa_zoom(url) for url in app.depth_requests]
    require(zooms and app.own_requests, "Did not exercise an own tile and its NOAA fallback")
    check(set(zooms) <= {9}, f"NOAA request zooms {sorted(set(zooms))}, own tiles {app.own_requests}")


async def no_mid_drift_reload(app):
    await app.open(secure=True)
    require(await app.page.evaluate("window.updateRegistered === true"), "No update listener")
    # Positive control: an update on an idle map reloads this same document.
    async with app.page.expect_navigation(wait_until="domcontentloaded"):
        await app.page.evaluate("replaceController()")
    await app.page.locator("body[data-ready='1']").wait_for(state="attached")
    await app.page.evaluate("sfcT.drift.set({cur: {u: .25, v: 0, from: 'test'}, wind: {kt: 0, dir: 270}})")
    await app.start()
    await app.mature()
    before = len(app.documents)
    # A reload cancels the live GPS watch and changes the document request count.
    await app.page.evaluate("replaceController()")
    await app.page.wait_for_function("""() => document.querySelector('#toast')?.textContent.includes('App updated')
        || window.gpsWatches?.() === 0""", polling=50)
    check(len(app.documents) == before, f"Update reloaded the live page ({before} -> {len(app.documents)} requests)")
    state = await app.state()
    check(state["watches"] == 1 and state["mode"] == "live", state)


async def second_plan_undo(app):
    await app.open()
    await app.start()
    await app.mature()
    before = await app.state()
    await app.plan((33.367, -118.211))
    state = await app.state()
    require(state["mode"] == "plan" and state["watches"] == 0 and state["at"] != before["at"],
            state)
    check(await app.words("#toast .undo") == "Undo",
          f"Second plan stopped the GPS watch; toast was {await app.words('#toast')!r}")
    await app.press("#toast .undo")
    state = await app.state()
    check(state["mode"] == "live" and state["watches"] == 1 and
          state["at"] == before["at"] and state["fixes"] == before["fixes"], state)


async def undo_outlives_an_update(app):
    """A new version arriving while a replaced drift can be brought back leaves its Undo alone."""
    await app.open(secure=True)
    require(await app.page.evaluate("window.updateRegistered === true"), "No update listener")
    await app.start()
    await app.mature()
    before = await app.state()
    await app.plan((33.367, -118.211))
    require(await app.words("#toast .undo") == "Undo", await app.words("#toast"))
    documents = len(app.documents)
    await app.page.evaluate("replaceController()")
    await app.tick(2)
    check(await app.words("#toast .undo") == "Undo", f"The toast was {await app.words('#toast')!r}")
    await app.press("#toast .undo")
    state = await app.state()
    check(state["mode"] == "live" and state["fixes"] == before["fixes"], state)
    # The running drift isn't reloaded either (0.37.4: the update waits for Undo, then for the drift, without a notice).
    await app.tick(2)
    await app.tick(8)
    state = await app.state()
    check(state["mode"] == "live" and state["watches"] == 1 and len(app.documents) == documents,
          f"Reloaded in the middle of a drift ({documents} -> {len(app.documents)} requests): {state}")
    # Once the drift is over and nothing can be undone, the new version loads.
    await app.press("[data-dp=end]")
    if await app.words("#toast .undo") == "Undo":
        await app.tick(1)
        check(len(app.documents) == documents, "Reloaded while the ended drift could be brought back")
    for _ in range(40):
        if len(app.documents) > documents:
            break
        await app.tick(1)
        await app.page.wait_for_timeout(50)
    check(len(app.documents) == documents + 1, f"The update never loaded ({documents} -> {len(app.documents)} requests)")


async def lost_gps(app, point, knots, prior_warning):
    await app.open()
    await app.start()
    await app.mature(point, knots=knots)
    before = await app.state()
    require(prior_warning in before["warn"], before)
    await app.tick(66)
    state = await app.state()
    check("no GPS for over a minute" in state["warn"], state)


async def lost_gps_barely_moving(app):
    await lost_gps(app, OPEN_WATER, .05, "barely moving")


async def lost_gps_dana_harbor(app):
    await lost_gps(app, DANA_HARBOR, .6, "inside Dana Point Harbor")


async def user_zoom_during_measured_drift(app):
    await app.open()
    await app.start()
    point = await app.mature()
    await app.page.locator("#map").focus()
    await app.page.keyboard.press("Equal")
    await app.tick(.9)
    require((await app.state())["zoom"] == 17, "Map keyboard shortcut did not set zoom 17")
    await app.track(point, seconds=60)
    state = await app.state()
    require("Your real drift" in state["numbers"], state)
    check(state["zoom"] == 17, state)


async def user_pin(app):
    # On an iPad-width map Save spot is reachable with the drift card still open.
    await app.open(width=1024)
    await app.start()
    await app.press("#btnSpot")  # No fix yet, so Save spot asks for a pin.
    await app.page.locator("#placeCard").wait_for(state="visible")
    await app.tap((33.371, -118.219))
    pin = await app.words("#plAt")
    before = await app.state()
    require(pin and await app.page.locator(".placepin").is_visible(), pin)
    await app.mature()
    after = await app.state()
    check(await app.words("#plAt") == pin and await app.page.locator(".placepin").is_visible()
          and after["zoom"] == before["zoom"] and after["center"] == before["center"],
          f"Pin {pin!r} -> {await app.words('#plAt')!r}; map {before['zoom'], before['center']}"
          f" -> {after['zoom'], after['center']}")


async def narrow_depth_wording(app):
    await app.open(width=320)
    await app.plan(UNCERTAIN_WATER)
    await app.tick(12)
    raw = await app.page.locator("#dpS").text_content()
    require("depth sources disagree" in raw, f"Depth uncertainty fixture: {raw!r}")
    check("depth sources disagree" in await app.words("#dpS"), "Depth caveat is hidden at 320px")


async def check_season_words(app):
    state = await app.state()
    check("Rockfish: 2027 rules unconfirmed." in state["notes"], state)
    summary = "#dpF summary"
    check(await app.words(summary) == "Rockfish: season rules", f"Missing visible {summary}")
    await app.press(summary)
    detail = await app.words("#dpF details[open]")
    check("depth limits for the second half of the year aren’t settled" in detail, detail)


async def narrow_season_wording(app):
    await app.open(width=320, date=UNCONFIRMED_DAY)
    await app.rockfish()
    await app.plan(UNCERTAIN_WATER)
    require("Likely drift" in (await app.state())["numbers"], await app.state())
    await check_season_words(app)


async def live_depth_wording(app):
    await app.open(width=320)
    await app.start(UNCERTAIN_WATER)
    await app.mature(UNCERTAIN_WATER)
    await app.tick(12)
    state = await app.state()
    require("Uncertain" in state["numbers"], state)
    check("depth sources disagree" in await app.words("#dpO"), state)


async def live_season_wording(app):
    await app.open(width=320, date=UNCONFIRMED_DAY)
    await app.rockfish()
    await app.start()
    await app.mature()
    await check_season_words(app)


async def one_pass_across_gap(app):
    await app.open()
    await app.start()
    point = await app.mature()
    await app.tick(75)
    require("no GPS" in (await app.state())["warn"], await app.state())
    # Restore the moving boat where the original drift would have taken it.
    point = advance_position(point, .6, 90, 78.1)
    point = await app.mature(point)
    state = await app.state()
    check("pass 2" not in state["title"], state)
    await app.track(point, knots=7, heading=270, seconds=60)
    state = await app.state()
    check(state["title"] == "Next pass" and len(state["passes"]) == 1
          and "Start pass 2" in state["tags"], state)


async def slow_gps_detects_engine(app):
    await app.open()
    await app.start()
    point = await app.mature()
    await app.track(point, knots=7, heading=270, seconds=100, step=20)
    state = await app.state()
    check(state["title"] == "Next pass" and len(state["passes"]) == 1
          and "Start pass 2" in state["tags"], state)


async def red_closed_button(app):
    await app.open(reserve=True)
    await app.start()
    await app.mature()
    await app.wait_for("#dpR", RESERVE)
    require("inside " + RESERVE in (await app.state())["stop"], await app.state())
    await app.press("[data-dp=x]")
    button = app.page.locator("#driftBack")
    label = await app.words("#driftBack")
    color = await button.evaluate("el => getComputedStyle(el).backgroundColor")
    rgb = list(map(int, re.findall(r"\d+", color)))
    check(label == "Closed" and len(rgb) == 3 and rgb[0] > 2 * max(rgb[1:]),
          f"Folded warning button reads {label!r} with background {color}")


CASES = (
    boat_depth_requests, no_mid_drift_reload, second_plan_undo, undo_outlives_an_update,
    lost_gps_barely_moving, lost_gps_dana_harbor, user_zoom_during_measured_drift, user_pin,
    narrow_depth_wording, narrow_season_wording, live_depth_wording, live_season_wording,
    one_pass_across_gap, slow_gps_detects_engine, red_closed_button,
)

SECURE = (no_mid_drift_reload, undo_outlives_an_update)   # the update listener only runs over https


async def run(base, secure_base, selected):
    results = {"PASS": 0, "FAIL": 0, "FIXTURE ERROR": 0}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(args=[
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        ])
        for case in selected:
            secure = case in SECURE
            context = await browser.new_context(
                is_mobile=True, has_touch=True, device_scale_factor=1, reduced_motion="reduce",
                timezone_id="America/Los_Angeles", service_workers="block",
                ignore_https_errors=secure,  # the ephemeral loopback certificate
            )
            await context.route("**/*", lambda route: route.abort())
            page = await context.new_page()
            page.set_default_timeout(7000)
            app = DriftPage(page, secure_base if secure else base)
            kind, detail = "PASS", ""
            try:
                await case(app)
            except BehaviorFailure as error:
                kind, detail = "FAIL", str(error)
            except Exception as error:
                kind, detail = "FIXTURE ERROR", f"{type(error).__name__}: {error}"
            finally:
                if app.errors:
                    kind = "FIXTURE ERROR"
                    detail += f"; uncaught browser errors: {app.errors}"
                await page.unroute_all(behavior="ignoreErrors")
                await context.unroute_all(behavior="ignoreErrors")   # a request still in flight must not end the run
                await context.close()
            results[kind] += 1
            print(f"{kind} {case.__name__}" + (f" | {detail}" if detail else ""), flush=True)
        await browser.close()
    print("{PASS} passed, {FAIL} behavior failures, {FIXTURE ERROR} fixture errors".format(**results))
    return int(bool(results["FAIL"] or results["FIXTURE ERROR"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", type=loopback_url)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--case", action="append", choices=[case.__name__ for case in CASES])
    args = parser.parse_args()
    selected = [case for case in CASES if not args.case or case.__name__ in args.case]
    root = args.root.resolve()
    with ExitStack() as servers:
        base = args.url or servers.enter_context(serve(root))
        secure_base = (servers.enter_context(serve(root, secure=True))
                       if any(case in SECURE for case in selected) else None)
        return asyncio.run(run(base, secure_base, selected))


if __name__ == "__main__":
    raise SystemExit(main())
