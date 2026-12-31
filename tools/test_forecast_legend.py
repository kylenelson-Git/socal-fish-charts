"""Run with python tools/test_forecast_legend.py and local Playwright Chromium."""

import base64
from contextlib import contextmanager
from datetime import datetime
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://forecast-legend.test"
PORT = "Example Harbor"
NOW = datetime.fromisoformat("2026-12-27T13:23:00-08:00")
ISSUED = "2026-12-27T05:00:00-08:00"
VIEWPORT = {"width": 390, "height": 844}
ASSETS = set("""
    index.html app.css app.js boot.js depth.js depthwork.js drift.js fish.css fish.js
    friends.css friends.js home.css home.js logpage.css logpage.js native.js pages.js
    relief.js woodcut.css vendor/leaflet.js vendor/leaflet.css manifest.webmanifest
    fonts/oswald-latin-600-normal.woff2 fonts/oswald-latin-700-normal.woff2
    fonts/barlow-latin-500-normal.woff2 fonts/barlow-latin-600-normal.woff2
    icons/bottom-styles.webp icons/tab-32.png icons/icon-192.png
    icons/apple-touch-icon.png icons/ui/rod-400.webp
""".split())
ASSETS.update(
    f"icons/ui/{name}-{size}.webp"
    for name in ("chart bottom satellite temps wind water layers locate more mark catch "
                 "settings groups chat alerts tripplan spot fishing hotbite boat tide "
                 "sun camera bait").split()
    for size in (48, 96)
)


def fixtures(omit, *, split=False):
    grid = {"lat0": 31.25, "lon0": -123.25, "res": 0.125, "nx": 49, "ny": 34}
    cells = grid["nx"] * grid["ny"]

    def packed(value):
        return base64.b64encode(bytes([value]) * cells).decode()

    # The encoded fields give 12 kn wind, 19 kn gusts, 6 ft at 9 s, and 60% rain.
    symbols = "".join(chr(code) for code in range(35, 127) if code != 92)
    forecast = {
        **grid, "built": ISSUED,
        "t": ["2026-12-27T13:00:00-08:00", "2026-12-27T16:00:00-08:00"],
        **{field: [symbols[value] * cells] * 2
           for field, value in {"s": 12, "g": 19, "d": 0, "w": 12, "p": 18, "q": 68, "r": 30}.items()
           if field not in omit},
    }
    if split:
        # Now has overlapping wind and waves only between grid points. At 4 PM the gap is a column wider.
        for frame, east in enumerate((25, 26)):
            for field in "sgdwpq":
                columns = range(east, grid["nx"]) if field in "sgd" else range(23)
                forecast[field][frame] = "".join(
                    value if n % grid["nx"] in columns else "!" for n, value in enumerate(forecast[field][frame])
                )
    return {
        "data/app.json": {
            "built": ISSUED, "grid": grid, "range": [50, 78], "temp": "t8:" + packed(140),
            "depth": "q8:" + packed(60), "contFm": [], "iso": [], "brk": [], "rings": [],
            "sdays": [], "buoys": [], "land": [], "stats": {"src": "blend", "blendDay": "2026-12-27"},
            "days": ["2026-12-27"], "headline": {"h1": "Example chart", "lede": "", "buoyEnd": ""},
        },
        "data/spots.json": {"ports": [{"n": PORT, "lat": 33.25, "lon": -120.25, "out": 270, "z": []}], "spots": []},
        "data/wind.json": forecast,
        "data/mpa.json": {"areas": []},
        **{f"data/{name}.json": {name: []} for name in ("zones", "blocks", "places", "pipes")},
    }


@contextmanager
def chart(browser, omit=(), *, gap="", split=False):
    responses = fixtures(omit, split=split)
    if gap:
        wind = responses["data/wind.json"]
        cells = wind["nx"] * wind["ny"]
        # At Now, only the northern half has wave directions. At 4 PM entire fields drop out.
        half = cells // 2
        wind["q"][0] = "!" * half + wind["q"][0][half:]
        for field in gap:
            wind[field][1] = "!" * cells
        wind["s"][1] = "#" * cells  # calm
        wind["g"][1] = "$" * cells  # 1 kn

    context = browser.new_context(
        offline=True, service_workers="block", is_mobile=True, has_touch=True,
        viewport=VIEWPORT, device_scale_factor=2, timezone_id="America/Los_Angeles",
    )

    def intercept(route):
        url = urlsplit(route.request.url)
        name = "index.html" if url.path == "/" else url.path[1:]
        if f"{url.scheme}://{url.netloc}" == ORIGIN and route.request.method == "GET":
            if name in responses:
                route.fulfill(json=responses[name])
                return
            if name in ASSETS and (WEB / name).is_file():
                content_type = "text/javascript" if name.endswith(".js") else mimetypes.guess_type(name)[0]
                route.fulfill(body=(WEB / name).read_bytes(), content_type=content_type)
                return
        route.abort("blockedbyclient")

    context.route("**/*", intercept)
    context.route_web_socket("**/*", lambda socket: socket.on_message(lambda _: None))
    page = context.new_page()
    page.set_default_timeout(5000)
    page.clock.set_fixed_time(NOW)
    try:
        page.goto(ORIGIN + "/", wait_until="domcontentloaded")
        page.locator('body[data-ready="1"]').wait_for()
        harbor = page.locator("#portList").get_by_role("button", name=PORT, exact=True)
        if not harbor.is_visible():
            page.locator("#portBtn").tap()
        harbor.tap()
        page.locator("#mapTile").tap()
        page.locator('#modes [data-mode="wind"]').tap()
        slider = page.locator("#wxSlider")
        if not slider.is_visible():
            page.locator("#btnFc").tap()
        expect(slider).to_have_attribute("max", "1")
        slider.press("End")
        expect(slider).to_have_value("1")
        page.locator("#btnFc").tap()
        yield page
    finally:
        context.close()


def select_layer(page, label):
    page.locator("#btnLayers").tap()
    page.locator("#wxView").get_by_role("button", name=label, exact=True).tap()
    expect(page.locator("#wxView .on")).to_have_text(label)
    page.locator("#optClose").tap()


def key_text(page, temps):
    expect(page.locator("#btnTemps")).to_have_attribute("aria-pressed", str(temps).lower())
    key = page.locator("#legend")
    if key.get_attribute("aria-expanded") == "false":
        key.tap()
    # With Temps on the first tap opens the color controls.
    full_key = page.locator("#tempColors [data-key]")
    if full_key.is_visible():
        full_key.tap()
    expect(key).to_have_attribute("aria-expanded", "true")
    expect(key.locator(".legtog")).to_be_visible()
    return key.inner_text().lower()


def main():
    outcomes = []
    source = ("nws forecast from", "5:00 am")
    off = {
        "Wind": ("wind, knots", "arrows"),
        "Gusts": ("gusts, knots", "arrows"),
        "Seas": ("seas (wave height), feet", "arrows", "seconds apart"),
        "Rain": ("chance of rain", "%"),
    }
    on = {
        "Wind": (("wind", "arrows"), ("gusts", "waves")),
        "Gusts": (("gusts", "arrows", "wind"), ("waves",)),
        "Seas": (("seas", "feet", "seconds", "arrows", "waves are heading"), ("wind",)),
        "Rain": (("chance of rain", "%"), ("arrows",)),
    }

    def check(label, text, required, forbidden=()):
        missing = [part for part in (*required, *source) if part not in text]
        unexpected = [part for part in forbidden if part in text]
        failure = f"missing {missing}, unexpected {unexpected} in {text!r}" if missing or unexpected else ""
        outcomes.append((label, failure))

    def check_seas(label, page, omit):
        optional = {"q": ("arrows", "waves are heading"), "p": ("seconds",)}
        required = [word for field, words in optional.items() if field not in omit for word in words]
        forbidden = [word for field, words in optional.items() if field in omit for word in words]
        check(label, key_text(page, True), ("water temp", "seas", "feet", *required), ("wind", *forbidden))

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        with chart(browser) as page:
            for layer, (required, forbidden) in on.items():
                select_layer(page, layer)
                check(f"{layer}, Temps off", key_text(page, False), off[layer],
                      ("water temp", "arrows") if layer == "Rain" else ("water temp",))
                page.locator("#btnTemps").tap()
                check(f"{layer}, Temps on", key_text(page, True), ("water temp", *required), forbidden)
                page.locator("#btnTemps").tap()
        for omit in ("q", "p", "pq"):
            with chart(browser, omit) as page:
                select_layer(page, "Seas")
                page.locator("#btnTemps").tap()
                label = ", ".join({"p": "period", "q": "direction"}[field] for field in omit)
                check_seas(f"Seas, Temps on, missing {label}", page, omit)

        for gap in ("p", "q", "pq"):
            with chart(browser, gap=gap) as page:
                page.locator("#btnTemps").tap()
                if gap == "pq":
                    for layer, speed in (("Wind", "wind speed"), ("Gusts", "gust speed")):
                        select_layer(page, layer)
                        check(f"{layer}, speed and calm marks", key_text(page, True),
                              ("white arrows", "downwind", "length", speed, "dots", "calm", "light"))

                select_layer(page, "Seas")
                page.locator("#btnFc").tap()
                slider = page.locator("#wxSlider")
                slider.press("Home")
                expect(slider).to_have_value("0")
                check_seas(f"Seas, partial direction before gap {gap}", page, "")
                slider.press("End")
                expect(slider).to_have_value("1")
                check_seas(f"Seas, frame gap {gap}", page, gap)

        with chart(browser, split=True) as page:
            select_layer(page, "Seas")
            page.locator("#btnTemps").tap()
            check_seas("Seas, separated wind and wave forecasts", page, "pq")
            page.locator("#btnFc").tap()
            page.locator("#wxSlider").press("Home")
            expect(page.locator("#wxSlider")).to_have_value("0")
            check_seas("Seas, wave cues only between grid points", page, "")
        browser.close()

    for label, failure in outcomes:
        print(f"FAIL {label}: {failure}" if failure else f"PASS {label}")
    failed = sum(bool(failure) for _, failure in outcomes)
    print(f"{len(outcomes) - failed} passed, {failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
