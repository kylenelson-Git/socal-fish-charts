"""Check the downloaded JSON directly, before a restore can supply defaults.

    python3 tools/test_more_export.py
"""
import asyncio
import base64
import io
import json

from PIL import Image
from playwright.async_api import async_playwright

from test_more_spot_names import ASSETS, BASE, CHART, PORTS


MARK = dict(name="Shell bank", type="reef", lat=32.81456, lon=-117.52345,
            t="2026-12-01T16:00:00.000Z", note="Anchor on the east side", bot=["rock", "shells"])
ROUTE = dict(id="r1", name="Around the bank", t="2026-12-01T16:10:00.000Z",
             pts=[[32.81, -117.51], [32.82, -117.52], [32.81, -117.53]])
# A stopped boat (0 knots) and a missing speed (null) are different readings.
TRACK = dict(id="k1", name="Morning drift", start=1796141700000, dist=0.043, dur=105,
             pts=[[32.81, -117.51, 0, None], [32.8106, -117.5104, 60, 2.5],
                  [32.8106, -117.5104, 105, 0]])
CATCH = dict(id="c1", v=1, t="2026-12-01T16:16:00.000Z", lat=32.8106, lon=-117.5104,
             src="gps", species="Sand bass", count=2, kept="released", size=dict(v=16.5, u="in"),
             bait="Squid", method="Slow drift", notes="First pass\nSecond pass, deeper",
             photo="p1", cond=dict(moon=dict(name="Last quarter", lit=51)))
OBS = dict(id="c2", v=1, t="2026-12-01T16:20:00.000Z", lat=32.81, lon=-117.51,
           species="Conditions only", obs=True, count=0, kept=None, photo=None,
           seen=dict(cur="cross", str="strong"), cond={})


async def local(route):
    url = route.request.url.split("?")[0]
    if not url.startswith(BASE):
        return await route.abort()
    if url == BASE + "data/app.json":
        return await route.fulfill(json=CHART)
    if url == BASE + "data/spots.json":
        return await route.fulfill(json=PORTS)
    if url in ASSETS:
        return await route.fulfill(path=ASSETS[url])
    await route.fulfill(status=404, body="")


async def export(page, jpeg):
    # Only the fresh offline profile sees these records. Hidden tracks are kept
    # separately from the samples until the download is built.
    initial = dict(marks=[MARK], routes=[ROUTE], tracks=[TRACK], tracksOff=[TRACK["id"]],
                   state=dict(mode="gray", cur="off", port=0), ver="9.9.9", tipsSeen=1, test=1)
    await page.add_init_script("""
        for (const [key, value] of Object.entries(%s))
            localStorage.setItem('sfc.' + key, JSON.stringify(value));
        localStorage.setItem('sfc.bkNudge', String(Date.now()));
    """ % json.dumps(initial))
    await page.goto(BASE + "index.html#map", wait_until="domcontentloaded")
    await page.wait_for_selector("body[data-ready='1']")
    await page.evaluate("""async ([catchRow, observation, jpeg]) => {
        const bytes = Uint8Array.from(atob(jpeg), c => c.charCodeAt(0));
        await sfcT.DB.putPhoto(catchRow.photo, new Blob([bytes], {type: 'image/jpeg'}));
        await sfcT.DB.add([catchRow, observation]);
    }""", [CATCH, OBS, jpeg])
    async with page.expect_download() as pending:
        await page.locator("#setBackup").dispatch_event("click")
    path = await (await pending.value).path()
    return json.loads(path.read_text(encoding="utf-8"))


def check_fields(label, record, expected):
    for key, value in expected.items():
        if key not in record:
            raise AssertionError(f"{label}.{key} missing from export")
        actual = record[key]
        if actual != value or type(actual) is not type(value):
            raise AssertionError(f"{label}.{key} expected {value!r}, got {actual!r}")


def check_download(data, jpeg):
    check_fields("mark", data["marks"][0], MARK)
    check_fields("route", data["routes"][0], ROUTE)
    check_fields("track", data["tracks"][0], dict(TRACK, off=True))
    log = {row["id"]: row for row in data["log"]}
    check_fields("catch", log[CATCH["id"]], CATCH)
    check_fields("observation", log[OBS["id"]], OBS)
    photo = data["photos"].get(log[CATCH["id"]]["photo"])
    if photo != "data:image/jpeg;base64," + jpeg:
        raise AssertionError("Catch photo must contain the original JPEG bytes and media type")


async def main():
    buf = io.BytesIO()
    Image.new("RGB", (48, 32), (20, 110, 90)).save(buf, "JPEG")
    jpeg = base64.b64encode(buf.getvalue()).decode("ascii")
    async with async_playwright() as pw:
        async with await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"]) as browser:
            async with await browser.new_context(offline=True, service_workers="block",
                                                 accept_downloads=True) as ctx:
                await ctx.route("**/*", local)
                await ctx.route_web_socket("**/*", lambda ws: ws.close())
                page = await ctx.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                data = await export(page, jpeg)
                if errors:
                    raise AssertionError(errors)
                check_download(data, jpeg)
    print("PASS exported marks, routes, tracks, log and photo")


if __name__ == "__main__":
    asyncio.run(main())
