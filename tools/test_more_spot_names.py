"""Check the Add spots preview and saved pins offline, using invented positions.

    python3 tools/test_more_spot_names.py
"""
import asyncio
import re
from pathlib import Path

from playwright.async_api import async_playwright, expect

WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "https://spots.test/"
ASSETS = {BASE + f.relative_to(WEB).as_posix(): f
          for folder in (WEB, WEB / "vendor", WEB / "fonts")
          for f in folder.iterdir() if f.suffix in {".html", ".js", ".css", ".woff2"}}

# A flat two-by-two chart and a single fictional port.
CHART = dict(built="2026-12-12T18:00Z", grid=dict(lat0=31, lon0=-119, res=3, nx=2, ny=2),
             temp="t8:ZGRkZA==", depth="u8:FBQUFA==", range=[60, 70], days=["2026-12-12"],
             headline=dict(h1="Test", lede="Test", buoyEnd="Dec 12"), stats=dict(src="blend"),
             sdays=[], buoys=[], iso=[], brk=[], contFm=[], land=[], rings=[], heads=[])
PORTS = dict(ports=[dict(id="demo", n="Mock Port", lat=32.79, lon=-117.25, tide=None)], spots=[])


async def local(route):
    url = route.request.url.split("?")[0]
    if url == BASE + "data/app.json":
        return await route.fulfill(json=CHART)
    if url == BASE + "data/spots.json":
        return await route.fulfill(json=PORTS)
    if url in ASSETS:
        return await route.fulfill(path=ASSETS[url])
    await route.abort()


async def add(page, expected):
    await page.locator("#asAdd").click()
    await expect(page.locator("#addSpots")).to_be_hidden()
    marks = await page.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")
    actual = [(m["name"], m["lat"], m["lon"], m["type"]) for m in marks]
    if actual != expected:
        raise AssertionError(f"Expected saved spots {expected!r}, got {actual!r}")


async def preview(page):
    await page.locator("#asText").fill("32.8214 -117.5236\nDrift line 32.8443 -117.5012")
    first, second = page.locator("#asList li").nth(0), page.locator("#asList li").nth(1)
    await expect(first.get_by_role("textbox")).to_have_accessible_name("Name for spot 1")
    editor = second.get_by_role("textbox")
    await expect(editor).to_have_accessible_name("Name for spot 2")

    # A screen reader announces the spot's name before the coordinates on its map button.
    await expect(first.get_by_role("button")).to_have_accessible_name(re.compile(r"^Spot 1, "))
    await editor.fill("SPOT 1")
    await expect(second.get_by_role("button")).to_have_accessible_name(re.compile(r"^SPOT 1, "))
    await expect(first.get_by_role("textbox")).to_have_attribute("placeholder", "Name it (or keep Spot 2)")
    await expect(first.get_by_role("button")).to_have_accessible_name(re.compile(r"^Spot 2, "))
    await add(page, [("Spot 2", 32.8214, -117.5236, "pin"), ("SPOT 1", 32.8443, -117.5012, "pin")])


async def nearby(page):
    # Two distinct pins about 22 m apart. A reading halfway between matches both,
    # so the preview should refer to the first and save only the two original pins.
    await page.locator("#asText").fill(
        "Blue shelf 32.83116 -117.53210\n"
        "Green shelf 32.83116 -117.53234\n"
        "Middle 32.83116 -117.53222"
    )
    rows = page.locator("#asList li")
    await expect(rows).to_have_count(3)
    await expect(rows.nth(2)).to_contain_text("Same place as spot 1")
    await expect(rows.nth(2).get_by_role("textbox")).to_have_count(0)
    await add(page, [("Blue shelf", 32.83116, -117.53210, "pin"),
                     ("Green shelf", 32.83116, -117.53234, "pin")])


async def edits(page):
    text = page.locator("#asText")
    lines = "West shelf 32.8112 -117.5346\n32.8135 -117.5112"
    await text.fill(lines)
    boxes = page.locator("#asList").get_by_role("textbox")
    await expect(boxes.nth(0)).to_have_value("West shelf")
    await boxes.nth(0).clear()
    await boxes.nth(1).fill("007")

    # Adding a line updates the preview. The cleared name must stay cleared.
    await text.fill(lines + "\n32.8254 -117.5101")
    await expect(boxes.nth(0)).to_have_value("")
    await expect(boxes.nth(0)).to_have_attribute("placeholder", "Name it (or keep Spot 1)")
    # All 80 characters, including the double space, belong to the name.
    name = "West ledge  follow the ridge past the second kelp patch to the deep channel edge"
    await boxes.nth(2).fill(name)
    await add(page, [("Spot 1", 32.8112, -117.5346, "pin"),
                     ("007", 32.8135, -117.5112, "pin"),
                     (name, 32.8254, -117.5101, "pin")])


async def check(browser, scenario):
    async with await browser.new_context(offline=True, service_workers="block",
                                         viewport={"width": 390, "height": 844},
                                         is_mobile=True, has_touch=True) as ctx:
        await ctx.route("**/*", local)
        await ctx.route_web_socket("**/*", lambda ws: ws.close())
        page = await ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.add_init_script("""
            localStorage.setItem('sfc.state', JSON.stringify({mode: 'gray', cur: 'off', port: 0}));
            localStorage.setItem('sfc.ver', '"9.9.9"');
            localStorage.setItem('sfc.tipsSeen', '1');
            localStorage.setItem('sfc.bkNudge', String(Date.now()));
        """)
        await page.goto(BASE + "index.html#map", wait_until="domcontentloaded")
        await page.wait_for_selector("body[data-ready='1']")
        await page.locator("#mineAdd").dispatch_event("click")
        await scenario(page)
        if errors:
            raise AssertionError(errors)
        print("PASS", scenario.__name__)


async def main():
    async with async_playwright() as pw:
        async with await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"]) as browser:
            for scenario in (preview, nearby, edits):
                await check(browser, scenario)


if __name__ == "__main__":
    asyncio.run(main())
