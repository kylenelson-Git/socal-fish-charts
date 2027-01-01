"""Check Go To labels and touch targets on a phone in both orientations.

Run with python tools/test_more_goto_buttons.py [local web root URL].
All positions are synthetic. Each orientation starts with an empty browser context.
"""
import asyncio
import datetime
import sys
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


GPS = """
(() => {
  const watches = new Map();
  let id = 0;
  const gps = {
    watchPosition(ok, error) {
      watches.set(++id, {ok, error});
      return id;
    },
    clearWatch(key) { watches.delete(key); },
    getCurrentPosition(ok, error) { error?.({code: 2}); }
  };
  Object.defineProperty(Navigator.prototype, 'geolocation', {get: () => gps});
  window.sendPosition = accuracy => {
    const coords = {latitude: 33.4445, longitude: -117.699, speed: 5, heading: 170, accuracy};
    for (const {ok, error} of [...watches.values()]) {
      if (accuracy === null) error?.({code: 1});
      else ok({coords, timestamp: Date.now()});
    }
  };
  localStorage.setItem('sfc.test', '1');
  localStorage.setItem('sfc.portSet', '1');
  localStorage.setItem('sfc.tipsSeen', '1');
  localStorage.setItem('sfc.ver', '"9.9.9"');
  localStorage.setItem('sfc.state', JSON.stringify({port: 2, navDash: true, mode: 'temps'}));
})();
"""

# Measure before tapping. A DOM click would also work on an obscured control.
MEASURE = r"""selector => {
  const e = document.querySelector(selector);
  if (!e || !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) return null;
  const {left, top, right, bottom, width, height} = e.getBoundingClientRect();
  const hit = document.elementFromPoint(left + width / 2, top + height / 2);
  return {
    left, right, top, bottom, width, height,
    inside: left >= 0 && top >= 0 && right <= innerWidth && bottom <= innerHeight,
    reachable: !e.matches(':disabled') && !e.closest('[inert]') && e.contains(hit),
    text: e.innerText.replace(/\s+/g, ' ').trim(),
    transparent: /^rgba\(.*, 0\)$/.test(getComputedStyle(e).webkitTextFillColor)
  };
}"""


def check(condition, message):
    if not condition:
        raise AssertionError(message)


async def visible(page, selector, label=None, *, button=False):
    box = await page.evaluate(MEASURE, selector)
    check(box and box["width"] > 0 and box["height"] > 0 and box["inside"],
          f"{selector} must be fully visible, got {box}")
    if label is not None:
        check(box["text"] == label, f"{selector} expected {label!r}, got {box['text']!r}")
    if box["text"]:
        check(not box["transparent"], f"{selector} transparent text {box['text']!r}")
    if button:
        check(box["reachable"], f"{selector} must receive a tap at its center, got {box}")
    return box


def left_of(first, second, description):
    check(first["right"] <= second["left"] and
          max(first["top"], second["top"]) < min(first["bottom"], second["bottom"]),
          f"{description} must be side by side in that order, got {first} and {second}")


async def dashboard(page):
    catch = await visible(page, "#ndCatch", "Log catch", button=True)
    spot = await visible(page, "#ndSpot", "Save spot", button=True)
    left_of(catch, spot, "Log catch and Save spot")
    for action, text in (("#ndCatch", "Log catch"), ("#ndSpot", "Save spot")):
        await visible(page, action + " span", text)
        icon = await visible(page, action + " .ic")
        check(icon["height"] >= 28, f"{text} icon is too short, got {icon}")

    headings = ["COURSE", "TO SPOT", "SPEED", "DISTANCE", "TIME TO GO",
                "ARRIVE", "CLOSING", "OFF LINE", "CHART DEPTH"]
    for i, heading in enumerate(headings, 1):
        await visible(page, f"#navDash .nd:nth-child({i}) small", heading)


async def controls(page):
    await visible(page, "#navDashBtn", "Less ▴", button=True)
    await page.tap("#navDashBtn")
    await visible(page, "#navDashBtn", "Dash ▾", button=True)
    await page.tap("#navDashBtn")
    await visible(page, "#navFull", "▴ Full map", button=True)
    await page.tap("#navFull")
    await visible(page, "#navBack", button=True)
    await page.tap("#navBack")

    await visible(page, "#navEnd", "End", button=True)
    await page.tap("#navEnd")
    await visible(page, "#navAskQ", "End navigation?")
    end = await visible(page, "#navAskDo", "Yes, end", button=True)
    keep = await visible(page, "#navAskNo", "Keep going", button=True)
    left_of(end, keep, "Yes, end and Keep going")
    await page.clock.fast_forward(600)  # End ignores a second tap for half a second.
    await page.tap("#navAskNo")
    check(await page.is_hidden("#navAsk"), "Keep going should dismiss the question")
    await dashboard(page)


async def exercise(ctx, base):
    await ctx.add_init_script(GPS)
    page = await ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    await page.clock.install(time=datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc))
    await page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
    await page.goto(base + "index.html#map", wait_until="domcontentloaded")
    await page.wait_for_selector("body[data-ready='1']")
    await page.wait_for_function("() => (sfcT.layers.ready())")
    await page.evaluate("document.fonts.ready")
    await page.evaluate("void sfcT.map.fire('click', {latlng: L.latLng(33.4115, -117.692)})")
    await page.tap("#goIt")
    await page.evaluate("sendPosition(6)")
    await page.wait_for_selector("#navDash")
    await dashboard(page)
    await controls(page)

    await page.evaluate("sendPosition(4000)")
    warning = await visible(page, "#navDash .nd-msg")
    check("rough" in warning["text"].lower(), f"Missing rough GPS warning, got {warning}")
    await page.evaluate("sendPosition(null)")
    await visible(page, "#navDash .nd-big", "Location is off")
    await visible(page, "#navDash .lochelp", "Show me how", button=True)
    check(not errors, f"Page errors {errors}")


async def main(base):
    url = urlsplit(base)
    if url.scheme not in ("http", "https") or url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Use a local web root")
    viewports = [(390, 844), (844, 390)]
    failures = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for width, height in viewports:
            ctx = await browser.new_context(
                viewport={"width": width, "height": height}, device_scale_factor=2,
                is_mobile=True, has_touch=True, reduced_motion="reduce",
                timezone_id="America/Los_Angeles", service_workers="block",
            )
            try:
                # Consume frames locally without opening a server connection.
                await ctx.route_web_socket("**/*", lambda ws: ws.on_message(lambda message: None))
                await exercise(ctx, base.rstrip("/") + "/")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL {width}x{height} {exc}")
            else:
                print(f"PASS {width}x{height}")
            finally:
                await ctx.close()
        await browser.close()
    print(f"{len(viewports) - failures} passed, {failures} failed")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/")))
