"""Run with python3 tools/test_two_tab_save.py [--chromium /path/to/chromium] [--picture ask.png].

Two Chromium pages use one real IndexedDB. All assets are local, all data invented.
The Home Screen case sets standalone mode in one page to model shared storage.
"""
import argparse
import asyncio
import base64
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://127.0.0.1:8796/"
FIXED = datetime(2026, 12, 26, 22, 51, tzinfo=timezone.utc)
DAY, NOW = FIXED.date().isoformat(), FIXED.isoformat()
DATA = {
    "spots": {"ports": [{"n": "Fixture Harbor", "lat": 33.22, "lon": -117.78, "z": ["PZZ740"]}], "spots": []},
    "app": {
        "v": 1, "built": NOW, "asof": NOW,
        "grid": {"lat0": 30, "lon0": -120, "res": 1, "nx": 7, "ny": 6},
        "temp": "t8:" + base64.b64encode(bytes([120]) * 42).decode(),
        "depth": "q8:" + base64.b64encode(bytes([50]) * 42).decode(),
        "range": [60, 72], "days": [DAY], "sdays": [DAY],
        "brk": [], "iso": [], "contFm": [], "land": [], "rings": [], "buoys": [], "heads": [],
        "stats": {"fromSharp": DAY, "buoyEnd": NOW, "w": 0, "loo": 0, "looMax": 0, "nbuoy": 0},
        "headline": {"h1": "Fixture chart", "lede": "Invented data", "buoyEnd": NOW},
    },
    "mpa": {"areas": []},
    "now": {"stations": [], "built": NOW, "asof": NOW},
    "storms": {"storms": [], "built": NOW, "asof": NOW},
}
CATCH = dict(id="a1", v=1, t="2026-12-22T11:45:00.000Z", lat=None, lon=None, src="none",
             species="Yellowtail", count=2, kept="kept", size=None, bait="Sardine", method="",
             notes="first", photo=None, cond={})
LOG = """row => new Promise((resolve, reject) => {
    const o = indexedDB.open('sfc');
    o.onerror = () => reject(o.error);
    o.onsuccess = () => {
        const db = o.result, tx = db.transaction('log', row ? 'readwrite' : 'readonly');
        const log = tx.objectStore('log'), op = row ? log.put(row) : log.get('a1');
        tx.oncomplete = () => { db.close(); resolve(op.result); };
        tx.onabort = () => reject(tx.error);
    };
})"""


async def serve(route):
    url = route.request.url
    if not url.startswith(ORIGIN) or route.request.method != "GET":
        return await route.abort()
    path = urlsplit(url).path.lstrip("/")
    if path.startswith("data/"):
        data = DATA.get(Path(path).stem)
        return await route.fulfill(json=data) if data else await route.fulfill(status=404)
    # The gate links top-level web assets to the source or minified build.
    asset = WEB / path
    if ".." not in Path(path).parts and asset.is_file():
        return await route.fulfill(path=asset)
    await route.fulfill(status=404)


async def open_page(context, errors, standalone=False, missing_map=False):
    page = await context.new_page()
    if missing_map:
        await page.route("**/data/mpa.json*", lambda route: route.fulfill(status=404))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    await page.add_init_script("Object.defineProperty(navigator, 'standalone', {value: %s});" %
                               ("true" if standalone else "false"))
    await page.clock.set_fixed_time(FIXED)
    await page.goto(ORIGIN + "index.html", wait_until="domcontentloaded")
    await page.wait_for_function("() => !!window.sfcT?.catchPlace && document.body.dataset.ready === '1'")
    assert await page.evaluate("navigator.standalone") == standalone
    return page


async def edit(page):
    await page.evaluate("async () => { await sfcT.catchPlace.reload(); sfcT.v036.edit('a1'); }")
    await page.wait_for_selector("#logForm")


async def pair(a, b, row=CATCH):
    await a.evaluate(LOG, row)
    for page in (a, b):
        await edit(page)
        assert await page.input_value("#lfNotes") == row["notes"]


async def save(page, button="#lfSave"):
    await page.click(button)
    await page.wait_for_function("() => document.querySelector('#logForm').hidden || !document.querySelector('#lfAsk').hidden")
    return await page.is_visible("#lfAsk")


async def settle(page):
    # Allow the form's double-tap guard to expire after the buttons appear.
    await page.evaluate("new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve, 750)))")


async def visible_question(page):
    for selector in ("#lfAskT", "#lfAskNew", "#lfAskOld"):
        box = await page.locator(selector).bounding_box()
        assert box and 0 <= box["x"] <= 390 - box["width"] and 0 <= box["y"] <= 844 - box["height"], box
        assert await page.locator(selector).evaluate("""el => {
            const r = el.getBoundingClientRect();
            const toast = document.querySelector('#toast').getBoundingClientRect();
            // Toasts allow taps through them, so also check the text isn't visibly covered.
            const clear = toast.bottom <= r.top || toast.top >= r.bottom || toast.right <= r.left || toast.left >= r.right;
            return clear && el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2));
        }"""), f"Covered control: {selector}"


async def exercise(context, picture):
    errors = []
    a = await open_page(context, errors)
    b = await open_page(context, errors, missing_map=True)
    await pair(a, b)
    await a.fill("#lfNotes", "At sunrise")
    await b.fill("#lfNotes", "After lunch")
    assert not await save(a)
    before = await a.evaluate(LOG)
    assert before["notes"] == "At sunrise"
    # Trigger a fresh warning immediately before Save. Check it while visible,
    # before the other measurements and the wait for the double-tap guard.
    async with b.expect_response("**/data/mpa.json*") as retry:
        await b.dispatch_event("#lMpa", "change")
    assert (await retry.value).status == 404
    await b.wait_for_function("() => !document.querySelector('#toast').hidden && document.querySelector('#toast').innerText.includes('MPAs')")
    asked = await save(b)
    stored = await a.evaluate(LOG)
    assert asked and stored == before, f"Second save asked={asked}, stored notes={stored['notes']!r}"
    assert await b.is_visible("#toast") and "MPAs" in await b.inner_text("#toast")
    await visible_question(b)
    if picture:
        path = Path(picture)
        await b.screenshot(path=path.with_stem(path.stem + "-notice"))
    assert await b.input_value("#lfNotes") == "After lunch"
    question = await b.inner_text("#lfAskT")
    assert "?" in question and len(question.split()) < 15, question
    assert len((await b.inner_text("#lfAsk")).split()) < 15
    await settle(b)
    await b.click("#lfClose")
    await b.wait_for_selector("#logForm", state="hidden")
    assert await b.evaluate(LOG) == before
    print("PASS map notice leaves the question and answers visible")

    await pair(a, b)
    await b.fill("#lfNotes", "At sunrise")
    await a.fill("#lfNotes", "After lunch")
    assert not await save(b) and await save(a)
    await settle(a)
    await a.locator("#lfNotes").evaluate("el => el.scrollIntoView({block: 'center'})")
    await a.evaluate("document.fonts.ready")
    await visible_question(a)
    if picture:
        await a.screenshot(path=picture)
    await a.click("#lfClose")
    await a.wait_for_selector("#logForm", state="hidden")
    assert await a.evaluate(LOG) == before
    print("PASS conflicting notes, 390px question and closing unanswered")

    await pair(a, b)
    await a.fill("#lfBait", "Squid")
    await b.fill("#lfNotes", "After lunch")
    await a.click("#lfSeenCur [data-v=uphill]")
    await b.click("#lfSeenColor [data-v=blue]")
    assert not await save(a) and not await save(b)
    row = await a.evaluate(LOG)
    assert (row["bait"], row["notes"], row["seen"]) == ("Squid", "After lunch", {"cur": "uphill", "color": "blue"}), row
    print("PASS separate changes including separate observations")

    for species_first in (True, False):
        await pair(a, b)
        await a.locator('#lfSpecies [data-s="Dorado"]').first.click()
        for _ in range(2):
            await b.click('#lfStep [data-d="1"]')
        if not species_first:
            assert not await save(b)
        assert await save(a) and "replace" in await a.inner_text("#lfAskT")
        await settle(a)
        assert not await save(a, "#lfAskOld")
        if species_first:
            assert not await save(b), "Changing the count should leave the new species alone"
        row = await a.evaluate(LOG)
        assert (row["species"], row["count"]) == ("Dorado", 4), row
    print("PASS a species correction and a count change combine in either order")

    await pair(a, b)
    await a.click("#lfSeenCur [data-v=uphill]")
    await b.click("#lfSeenCur [data-v=downhill]")
    assert not await save(a) and await save(b)
    await settle(b)
    assert not await save(b, "#lfAskNew")
    assert (await a.evaluate(LOG))["seen"] == {"cur": "uphill"}
    print("PASS keeping the saved observation")

    await pair(a, b)
    await a.fill("#lfNotes", "Same")
    await b.fill("#lfNotes", "Same")
    assert not await save(a) and not await save(b)
    assert (await a.evaluate(LOG))["notes"] == "Same"
    print("PASS identical edits do not ask")

    # Queue a competing transaction after any preliminary reads but just before
    # the edit's readwrite transaction. Only a check inside it sees this change.
    await edit(b)
    await b.fill("#lfNotes", "Draft")
    await b.evaluate("""() => {
        const transaction = IDBDatabase.prototype.transaction;
        IDBDatabase.prototype.transaction = function(name, mode, ...rest) {
            if (name === 'log' && mode === 'readwrite') {
                IDBDatabase.prototype.transaction = transaction;
                const log = this.transaction(name, mode).objectStore(name), q = log.get('a1');
                q.onsuccess = () => log.put({...q.result, notes: 'Just saved'});
            }
            return transaction.call(this, name, mode, ...rest);
        };
    }""")
    assert await save(b) and (await a.evaluate(LOG))["notes"] == "Just saved"
    await settle(b)
    await b.click("#lfClose")
    print("PASS another write just before the save transaction")

    # A plain report opened in both; then another copy gives it what they were after (a no-bite day's own form has no list of fish).
    report = dict(CATCH, obs=True, species="Conditions only", count=0, kept=None)
    await pair(a, b, report)
    await b.evaluate(LOG, dict(report, after="Dorado"))
    await a.locator('#lfSpecies [data-s="Dorado"]').first.click()
    assert await save(a) and "replace" in await a.inner_text("#lfAskT")
    await settle(a)
    await a.click("#lfAskOld")
    await a.wait_for_function("() => document.querySelector('#lfAskT').innerText.includes('Another window')")
    assert (await b.evaluate(LOG))["after"] == "Dorado"
    await settle(a)
    assert not await save(a, "#lfAskOld")
    row = await b.evaluate(LOG)
    assert row["species"] == "Dorado" and row["count"] > 0 and row["kept"] and not row.get("obs") and "after" not in row, row
    await b.fill("#lfNotes", "Late edit")
    assert not await save(b)
    assert await b.evaluate(LOG) == dict(row, notes="Late edit")
    print("PASS changing a report into a catch and editing from the stale report")

    await a.close()
    a = await open_page(context, errors, standalone=True)
    await pair(a, b)
    await a.fill("#lfNotes", "One")
    await b.fill("#lfNotes", "Two")
    assert not await save(a) and await save(b)
    await edit(a)
    await a.fill("#lfNotes", "Three")
    await a.fill("#lfMethod", "Drift")
    assert not await save(a)
    await settle(b)
    assert await save(b, "#lfAskOld")
    assert (await a.evaluate(LOG))["notes"] == "Three"
    await settle(b)
    assert not await save(b, "#lfAskOld")
    row = await a.evaluate(LOG)
    assert (row["notes"], row["method"]) == ("Two", "Drift")
    print("PASS shared Home Screen mode and tab, another edit while answering")

    await pair(a, b)
    await a.fill("#lfNotes", "One")
    await b.fill("#lfNotes", "Two")
    assert not await save(a) and await save(b)
    before = await a.evaluate(LOG)
    # Inject the quota error on both connection attempts, without filling the disk.
    await b.evaluate("""() => {
        const transaction = IDBDatabase.prototype.transaction;
        window.retry = () => { IDBDatabase.prototype.transaction = transaction; };
        IDBDatabase.prototype.transaction = function(name, mode, ...rest) {
            if (name === 'log' && mode === 'readwrite') throw new DOMException('Full', 'QuotaExceededError');
            return transaction.call(this, name, mode, ...rest);
        };
    }""")
    await settle(b)
    await b.click("#lfAskOld")
    await b.wait_for_function("() => document.querySelector('#toast').innerText.includes('Couldn’t save')")
    assert await a.evaluate(LOG) == before and await b.input_value("#lfNotes") == "Two"
    await b.evaluate("retry()")
    await edit(a)
    await a.fill("#lfNotes", "Three")
    assert not await save(a)
    await settle(b)
    assert await save(b) and (await a.evaluate(LOG))["notes"] == "Three"
    assert not errors, errors
    print("PASS quota failure preserves the draft and retry checks again")


async def main(options):
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=options.chromium, args=["--disable-background-networking"])
        try:
            context = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                                has_touch=True, service_workers="block", reduced_motion="reduce",
                                                timezone_id="America/Los_Angeles")
            await context.route("**/*", serve)
            await context.add_init_script("""for (const [k,v] of Object.entries({
                test: 1, ver: '9.9.9', portSet: 1, tipsSeen: 1, state: {port: 0, screen: 'day'}
            })) localStorage.setItem('sfc.' + k, JSON.stringify(v));""")
            await exercise(context, options.picture)
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin", nargs="?", default=ORIGIN, help="loopback origin used by the test gate")
    parser.add_argument("--chromium")
    parser.add_argument("--picture")
    args = parser.parse_args()
    if urlsplit(args.origin).hostname != "127.0.0.1":
        parser.error("Use a loopback origin")
    ORIGIN = args.origin.rstrip("/") + "/"
    asyncio.run(main(args))
