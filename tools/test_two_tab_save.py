"""Run with python3 tools/test_two_tab_save.py [--chromium /path/to/chromium] [--picture ask.png].

Two Chromium pages use one real IndexedDB. All assets are local, all data invented.
The Home Screen case sets standalone mode in one page to model shared storage.
"""
import argparse
import asyncio
import base64
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://127.0.0.1:8796/"
FIXED = datetime(2026, 12, 26, 22, 51, tzinfo=timezone.utc)
DAY, NOW = FIXED.date().isoformat(), FIXED.isoformat()
DATA = {
    "spots": {"ports": [{"n": "Fixture Harbor", "lat": 33.22, "lon": -117.78, "z": ["PZZ740"]},
                        {"n": "Other Harbor", "lat": 33.12, "lon": -117.58, "z": ["PZZ740"]}], "spots": []},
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


async def open_page(context, errors, standalone=False, missing_map=False, days=True):
    page = await context.new_page()
    if not days:   # the Log book from before Patterns: a no-bite report's form still has the list of fish
        async def off(route):
            body, n = re.subn(r"(pages:\s*\{[^}]*?logDays:\s*)(?:true|!0)", r"\1false", (WEB / "app.js").read_text(), count=1)
            assert n == 1, "logDays isn't in app.js"
            await route.fulfill(body=body, content_type="text/javascript")
        await page.route(re.compile(r"/app\.js(\?|$)"), off)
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

    # The same from a no-bite day's own list of fish (Patterns switched off), one copy still holding the old report.
    c = await open_page(context, errors, days=False)
    d = await open_page(context, errors, days=False)
    await pair(c, d, dict(report, after="Dorado"))
    await c.locator('#lfSpecies [data-s="Dorado"]').first.click()
    assert await save(c) and "replace" in await c.inner_text("#lfAskT")
    await settle(c)
    assert not await save(c, "#lfAskOld")
    row = await d.evaluate(LOG)
    assert row["species"] == "Dorado" and row["count"] > 0 and row["kept"] and not row.get("obs") and "after" not in row, row
    await d.fill("#lfNotes", "Late edit")
    assert not await save(d)
    assert await d.evaluate(LOG) == dict(row, notes="Late edit")
    await c.close()
    await d.close()
    print("PASS the same with a stale no-bite day, Patterns off")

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


PHOTO = """add => new Promise((resolve, reject) => {
    const o = indexedDB.open('sfc');
    o.onerror = () => reject(o.error);
    o.onsuccess = () => {
        const db = o.result, tx = db.transaction('photos', add ? 'readwrite' : 'readonly'), s = tx.objectStore('photos');
        const op = add ? s.put(new Blob([add]), add) : s.getAllKeys();
        tx.oncomplete = () => { db.close(); resolve(op.result); };
        tx.onabort = () => reject(tx.error);
    };
})"""
ALL = LOG.replace("log.get('a1')", "log.getAll()")
ANSWERED = "() => document.querySelector('#logForm').hidden || !document.querySelector('#lfAsk').hidden"


NO_FIX = """() => { const waiting = []; window.gpsNow = (latitude, longitude) => { for (const f of waiting.splice(0)) f({ coords: { latitude, longitude, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() }); };
            const g = { getCurrentPosition: ok => waiting.push(ok), watchPosition: () => 1, clearWatch: () => {} }; Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g }); }"""   # GPS that answers when gpsNow() is called


async def undo(page):
    await page.wait_for_function("() => [...document.querySelectorAll('#toast button')].some(b => /undo/i.test(b.innerText))")
    await page.evaluate("[...document.querySelectorAll('#toast button')].find(b => /undo/i.test(b.innerText)).click()")
    await page.wait_for_timeout(700)


async def taking_away(context, bad):
    """Undo and Delete look at what is stored: a change made in another window is never lost without a word."""
    errors = []
    a = await open_page(context, errors)
    b = await open_page(context, errors)

    async def rows():
        return await b.evaluate(ALL)

    async def clear():
        await b.evaluate("""() => new Promise(resolve => { const o = indexedDB.open('sfc'); o.onsuccess = () => {
            const tx = o.result.transaction(['log', 'photos'], 'readwrite'); tx.objectStore('log').clear(); tx.objectStore('photos').clear();
            tx.oncomplete = () => { o.result.close(); resolve(); }; }; })""")

    def check(name, ok, info=None):
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {info!r}"[:600]))
        if not ok:
            bad.append(name)

    async def no_bite():
        await clear()
        await a.evaluate("async () => { await sfcT.catchPlace.reload(); document.querySelector('#hlogNoBite').click(); }")
        await settle(a)
        await a.evaluate("document.querySelector('#lfAfter [data-a=\"Halibut\"]').click()")
        await a.click("#lfSave")
        await a.wait_for_selector("#logForm", state="hidden", timeout=20000)
        return (await rows())[0]

    await a.evaluate("document.querySelector('#tiles [data-go=log]').click()")
    await a.wait_for_selector("#hlog")
    row = await no_bite()
    await undo(a)
    check("Undo takes back a no-bite day nobody changed", await rows() == [], await rows())
    row = await no_bite()
    await b.evaluate(LOG, dict(row, cond=dict(row["cond"], tide={"rising": True})))
    await undo(a)
    check("Undo isn't stopped by readings the app added", await rows() == [], await rows())
    row = await no_bite()
    newer = dict(row, after="Yellowtail", notes="Late edit")
    await b.evaluate(LOG, newer)
    await undo(a)
    said = await a.inner_text("#toast")
    check("Undo leaves a no-bite day another window changed", await rows() == [newer], await rows())
    check("Undo says why it is still there", "Another window changed" in said and "still in your log" in said, said)

    # a fish saved with one tap has its own card and Undo
    await clear()
    await a.evaluate("async () => { await sfcT.catchPlace.reload(); sfcT.fastTap(33.2, -117.9); }")
    await settle(a)
    await a.locator('#lfSpecies [data-s="Yellowtail"]').first.click()
    await a.wait_for_selector("#svUndo:visible")
    await a.wait_for_timeout(1500)
    row = (await rows())[0]
    newer = dict(row, notes="Late edit")
    await b.evaluate(LOG, newer)
    await a.click("#svUndo")
    await a.wait_for_timeout(700)
    got = await rows()
    check("The card's Undo leaves a catch another window changed", [x["notes"] for x in got] == ["Late edit"], got)
    said = await a.inner_text("#toast")
    check("The card's Undo says why", "Another window changed" in said, said)

    # Delete from a form that still shows the old version
    report = dict(CATCH, obs=True, species="Conditions only", count=0, kept=None, after="Dorado")
    armed = "() => { const d = document.querySelector('#lfDelete'); d.click(); d.click(); }"

    async def delete(first):
        await clear()
        await b.evaluate(LOG, first)
        await edit(b)
        await settle(b)

    await delete(report)
    await b.evaluate(armed)
    await b.wait_for_function(ANSWERED)
    check("Delete with nothing changed doesn't ask", await rows() == [] and not await b.is_visible("#lfAsk"), await rows())
    await delete(report)
    await a.evaluate(LOG, dict(report, cond={"moon": {"lit": 4}}))
    await b.evaluate(armed)
    await b.wait_for_function(ANSWERED)
    check("Delete isn't stopped by readings the app added", await rows() == [], await rows())
    await delete(report)
    newer = dict(report, notes="Late edit", photo="p1")
    await a.evaluate(PHOTO, "p1")
    await a.evaluate(LOG, newer)
    await b.evaluate(armed)
    await b.wait_for_function(ANSWERED)
    said = await b.inner_text("#lfAsk")
    check("Delete asks when another window changed it", await b.is_visible("#lfAsk") and "Another window changed this report. Delete it?" in said, said)
    check("Until answered the report and its photo stay", await rows() == [newer] and await b.evaluate(PHOTO) == ["p1"], await rows())
    if await b.is_visible("#lfAsk"):
        await visible_question(b)
        await settle(b)
        await b.click("#lfAskNew")
        await b.wait_for_selector("#logForm", state="hidden")
        check("Keep leaves it", await rows() == [newer] and await b.evaluate(PHOTO) == ["p1"], await rows())
        await edit(b)
        await settle(b)
        newer = dict(newer, notes="Later still")
        await a.evaluate(LOG, newer)
        await b.evaluate(armed)
        await b.wait_for_selector("#lfAsk:visible")
        newest = dict(newer, notes="Newest")
        await a.evaluate(LOG, newest)
        await settle(b)
        await b.click("#lfAskOld")
        await b.wait_for_timeout(500)
        check("Changed again while asking: it asks again", await b.is_visible("#lfAsk") and await rows() == [newest], await rows())
        await settle(b)
        await b.click("#lfAskOld")
        await b.wait_for_selector("#logForm", state="hidden")
        check("Delete it deletes it, with its photo", await rows() == [] and await b.evaluate(PHOTO) == [], await rows())

    # A place somebody picked is a change, also when they picked it with GPS; a place the app found for its own one-tap catch isn't.
    nowhere = dict(CATCH, src="none")
    await delete(nowhere)
    placed = dict(nowhere, lat=33.2, lon=-117.9, src="gps")
    await a.evaluate(LOG, placed)
    await b.evaluate(armed)
    await b.wait_for_function(ANSWERED)
    check("Delete asks when somebody picked GPS in another window", await b.is_visible("#lfAsk") and await rows() == [placed], await rows())
    if await b.is_visible("#lfAsk"):
        await settle(b)
        await b.click("#lfAskNew")
    for picked in (False, True):
        await clear()
        await a.close()
        a = await open_page(context, errors)   # (one that knows no position yet)
        await a.evaluate(NO_FIX)
        await a.evaluate("async () => { await sfcT.catchPlace.reload(); document.querySelector('#btnCatch').click(); }")
        await settle(a)
        await a.locator('#lfSpecies [data-s="Yellowtail"]').first.click()
        await a.wait_for_selector("#svUndo:visible")
        assert (await rows())[0]["lat"] is None
        await a.evaluate("gpsNow(33.2, -117.9)")
        for _ in range(40):
            row = (await rows())[0]
            if row["lat"] is not None and not row["cond"].get("pend"):
                break
            await a.wait_for_timeout(250)
        assert row["lat"] == 33.2, row
        if picked:   # the same catch, its place then set by hand with GPS in the other window
            row = dict(row, lat=33.25, lon=-117.95, cond={"live": True})
            await b.evaluate(LOG, row)
        await a.wait_for_timeout(700)
        await a.click("#svUndo")
        await a.wait_for_timeout(700)
        got = await rows()
        if picked:
            check("Undo leaves a catch whose place was picked in another window", got == [row], got)
        else:
            check("Undo takes back a catch whose place the app found", got == [], got)
    # the app finds a one-tap catch's place, then somebody moves it a step in the form: that is a change too
    for moved in (False, True):
        await clear()
        found = dict(CATCH, lat=33.2, lon=-117.9, src="gps", cond={"live": True, "sst": {"f": 64.1}, "found": True})
        await delete(dict(CATCH, src="none"))
        await a.evaluate(LOG, found)
        if moved:
            await edit(a)
            await settle(a)
            await a.click("#lfMove")
            await a.click("#lfWays [data-way=type]")
            await a.fill("#lfLL", "33.200009, -117.900000")
            await a.click("#lfLLUse")
            assert not await save(a)
        row = (await rows())[0]
        await b.evaluate(armed)
        await b.wait_for_function(ANSWERED)
        asks = await b.is_visible("#lfAsk")
        if moved:
            check("Delete asks when a found place was moved a step by hand", row["lat"] == 33.200009 and asks and await rows() == [row], [asks, row])
            check("The readings it had stay", row["cond"].get("sst") == {"f": 64.1}, row["cond"])
            if asks:
                await settle(b)
                await b.click("#lfAskNew")
        else:
            check("Delete isn't stopped by a place the app found", not asks and await rows() == [], [asks, await rows()])
    # the very point the app found, then set by hand: only where it came from differs, and that is a change too
    for how in ("Undo", "Delete"):
        await clear()
        await a.close()
        a = await open_page(context, errors)
        await a.evaluate(NO_FIX)
        await a.evaluate("async () => { await sfcT.catchPlace.reload(); document.querySelector('#btnCatch').click(); }")
        await settle(a)
        await a.locator('#lfSpecies [data-s="Yellowtail"]').first.click()
        await a.wait_for_selector("#svUndo:visible")
        first = (await rows())[0]
        assert first["lat"] is None
        await b.evaluate(LOG, dict(first, lat=33.2, lon=-117.9, src="gps", cond={"live": True, "sst": {"f": 64.1}, "found": True}))
        await b.evaluate("async id => { await sfcT.catchPlace.reload(); sfcT.v036.edit(id); }", first["id"])
        await b.wait_for_selector("#logForm")
        await settle(b)
        await b.click("#lfMove")
        await b.click("#lfWays [data-way=type]")
        await b.fill("#lfLL", "33.200000, -117.900000")
        await b.click("#lfLLUse")
        assert not await save(b)
        row = (await rows())[0]
        assert (row["lat"], row["lon"], row["src"]) == (33.2, -117.9, "typed"), row
        if how == "Undo":
            await a.click("#svUndo")
        else:   # a form opened on it before it had a place
            await clear()
            await b.evaluate(LOG, first)
            await a.evaluate("async id => { await sfcT.catchPlace.reload(); sfcT.v036.edit(id); }", first["id"])
            await a.wait_for_selector("#logForm")
            await settle(a)
            await b.evaluate(LOG, row)
            await a.evaluate(armed)
        await a.wait_for_timeout(900)
        got = await rows()
        check(f"{how} leaves a catch whose found place was set by hand to the same point", got == [row], got)
    if errors:
        bad.append(errors)
    await a.close()
    await b.close()


async def choosing(context, bad):
    """What somebody taps is what the next opening shows, also when that window already showed it and another window had changed it."""
    errors = []
    a = await open_page(context, errors)
    b = await open_page(context, errors)
    state = "() => JSON.parse(localStorage.getItem('sfc.state'))"

    async def tap(page, selector):
        await page.evaluate("s => document.querySelector(s).click()", selector)

    async def typed(page, selector, value):
        await page.evaluate("([s, v]) => { const e = document.querySelector(s); e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); }", [selector, value])

    async def check(name, **want):
        now = await b.evaluate(state)
        got = {k: now.get(k) for k in want}
        print(("PASS " if got == want else "FAIL ") + name + ("" if got == want else f": {got} not {want}"))
        if got != want:
            bad.append(name)

    async def both(selector):   # both windows show it
        await tap(a, selector)
        await tap(b, selector)

    await both("#screenMode [data-screen=day]")
    await tap(a, "#screenMode [data-screen=night]")
    await tap(b, "#screenMode [data-screen=day]")
    await check("Day tapped again is Day", screen="day")
    await a.evaluate("() => { const e = document.querySelector('#lRed'); e.checked = true; e.dispatchEvent(new Event('change', { bubbles: true })); }")
    await tap(b, "#screenMode [data-screen=day]")
    await check("and leaves the other window's Red at night", screen="day", nightRed=True)

    calico = "#presets [data-preset=calico]"
    await both(calico)
    await tap(a, "#presets [data-preset=yellowtail]")
    await check("The other fish's depths are saved together", preset="yellowtail", dBand=True, dMin=150, dMax=300)
    await tap(b, calico)
    await check("A fish tapped again has all its own depths", preset="calico", dBand=True, dMin=20, dMax=80, contrast=1.9)
    await tap(a, "#presets [data-preset=yellowtail]")
    await typed(b, "#dMax", "60")
    await check("A depth typed keeps the other end this window shows", preset=None, dBand=True, dMin=20, dMax=60)
    await tap(a, "#presets [data-preset=yellowtail]")
    await typed(b, "#lIso", "on")
    await check("Another setting leaves the fish and its depths", preset="yellowtail", dMin=150, dMax=300)

    # Give the browser a chance to deliver each change before a person in the other window acts.
    # The separate test below forces a write in the middle of the edit itself.
    await both("#planTrip [data-trip=full]")
    full = (await b.evaluate(state))["planRange"]
    await a.wait_for_function("() => JSON.parse(localStorage.getItem('sfc.state')).planTrip === 'full'")
    await tap(a, "#planTrip [data-trip=half]")
    await b.wait_for_function("() => JSON.parse(localStorage.getItem('sfc.state')).planTrip === 'half'")
    half = (await a.evaluate(state))["planRange"]
    assert half != full
    await tap(b, "#planTrip [data-trip=full]")
    await check("Full day tapped again is Full day, with its distance", planTrip="full", planRange=full)
    await typed(a, "#setKn", "26")
    await b.wait_for_function("() => sfcT.S.speed === 26")
    await tap(b, "#planTrip [data-trip=half]")
    await check("A trip picked leaves the other window's boat speed", planTrip="half", speed=26)

    await both("#planTrip [data-trip=full]")
    await a.wait_for_function("() => JSON.parse(localStorage.getItem('sfc.state')).planTrip === 'full'")
    await tap(a, "#planTrip [data-trip=half]")
    await b.wait_for_function("() => JSON.parse(localStorage.getItem('sfc.state')).planTrip === 'half'")
    await typed(b, "#setKn", "40")
    near = await b.evaluate("() => [...document.querySelector('#planRange').options].map(o => +o.value).reduce((x, y) => Math.abs(y - 20) < Math.abs(x - 20) ? y : x)")
    await check("Another boat speed keeps the trip picked last, with its distance", planTrip="half", speed=40, planRange=near)
    shown = await b.evaluate("() => [document.querySelector('#planTrip .on')?.dataset.trip, +document.querySelector('#planRange').value]")
    if shown != ["half", near]:
        bad.append(["the plan shows another trip than it saved", shown])

    # A second window finishes its trip choice after the first read of this speed change.
    # Inject exactly that ordering without relying on the interval between clicks.
    for field, trip, miles, expected in [("#setKn", "half", 10, near), ("#rbSpeed", None, 15, 15)]:
        await typed(b, "#setKn", "20")
        await tap(b, "#planTrip [data-trip=full]")
        got = await b.evaluate("""([field, trip, miles]) => {
            const read = Storage.prototype.getItem;
            let injected = false;
            try {
                Storage.prototype.getItem = function (name) {
                    const value = read.call(this, name);
                    if (this === localStorage && name === 'sfc.state' && !injected) {
                        injected = true;
                        this.setItem(name, JSON.stringify({...JSON.parse(value), planTrip: trip, planRange: miles}));
                    }
                    return value;
                };
                const input = document.querySelector(field);
                input.value = '40';
                input.dispatchEvent(new Event('change', {bubbles: true}));
            } finally { Storage.prototype.getItem = read; }
            const s = JSON.parse(localStorage.getItem('sfc.state'));
            return [injected, s.speed, s.planTrip, s.planRange, +document.querySelector('#planRange').value];
        }""", [field, trip, miles])
        if got != [True, 40, trip, expected, expected]:
            bad.append(["Speed kept a stale trip instead of the final saved choice", field, got])
        else:
            print("PASS Speed follows the latest trip or manual distance", field)

    for name, sel, key, first, other in (("bottom style", "#botStyle [data-tone=%s]", "tone", "sharp", "bands"), ("contour spacing", "#dCont [data-c='%s']", "dCont", "auto", "10"),
                                         ("current", "#curMode [data-cur='%s']", "cur", "off", "now"), ("water layer", "#overlays [data-ov=%s]", "ov", "temp", "none")):
        await both(sel % first)
        await tap(a, sel % other)
        moved = (await a.evaluate(state))[key]
        assert moved == other, (name, moved)
        await tap(b, sel % first)
        await check(f"The {name} tapped again holds", **{key: first})
    if errors:
        bad.append(errors)
    await a.close()
    await b.close()


async def hiding(context, bad):
    """Hide my stuff in one window hides it in the others too, and a window that was open can't switch it off by saving its own settings."""
    errors = []
    a = await open_page(context, errors)
    b = await open_page(context, errors)

    def check(name, ok, info=None):
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {info!r}"[:600]))
        if not ok:
            bad.append(name)

    words = "s => { const e = document.querySelector(s); return e ? e.innerText.replace(/\\s+/g, ' ') : ''; }"
    stored = "() => JSON.parse(localStorage.getItem('sfc.state')).hide"
    await a.evaluate(LOG, CATCH)
    for page in (a, b):
        await page.evaluate("async () => { await sfcT.catchPlace.reload(); document.querySelector('#tiles [data-go=log]').click(); }")
        await page.wait_for_selector("#hlog")
        await page.evaluate("document.querySelector('.hlogtabs [data-lt=patterns]').click()")
        await page.wait_for_timeout(400)
    check("Patterns names the fish while it shows", "Yellowtail" in await b.evaluate(words, "#hlogPat"))
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    said = await b.evaluate(words, "#hlogPat")
    check("Hiding in one window hides Patterns in the other", "Nothing was deleted" in said and "ellowtail" not in said, said)
    await b.evaluate("() => { const e = document.querySelector('#lBuoys'); e.checked = !e.checked; e.dispatchEvent(new Event('change', { bubbles: true })); }")
    await b.wait_for_timeout(300)
    check("The other window's own settings don't switch it off", await b.evaluate(stored) is True)
    state = "() => JSON.parse(localStorage.getItem('sfc.state'))"
    flip = "id => { const e = document.querySelector(id); e.checked = !e.checked; e.dispatchEvent(new Event('change', { bubbles: true })); return e.checked; }"
    if "Nothing was deleted" in said:
        await b.evaluate("document.querySelector('#hlogPat [data-act=show]').click()")
        await a.wait_for_timeout(900)
        said = await a.evaluate(words, "#hlogPat")
        check("Showing again reaches the first window", "Yellowtail" in said and await a.evaluate(stored) is False, said)

    # settings changed in one window aren't put back by one that still has the old ones, also not when it follows Hide my stuff
    was = await a.evaluate(state)
    iso = await a.evaluate(flip, "#lIso")
    fm = await a.evaluate(flip, "#lFm")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    now = await b.evaluate(state)
    check("Following it leaves the first window's settings", (now["iso"], now["fm"], now["hide"]) == (iso, fm, True), {k: now.get(k) for k in ("iso", "fm", "hide")})
    spots = await b.evaluate(flip, "#lSpots")
    now = await b.evaluate(state)
    check("A window writes only what was changed in it", (now["iso"], now["fm"], now["spots"], now["hide"]) == (iso, fm, spots, True), {k: now.get(k) for k in ("iso", "fm", "spots", "hide")})
    check("Nothing else was lost from the settings", set(was) <= set(now), set(was) - set(now))
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)

    # a phone that was full: a setting changed meanwhile is written with the next one that fits
    await b.evaluate("() => { const set = Storage.prototype.setItem; window.room = () => { Storage.prototype.setItem = set; }; Storage.prototype.setItem = function(k, v) { if (k === 'sfc.state') throw new DOMException('Full', 'QuotaExceededError'); return set.call(this, k, v); }; }")
    spots = await b.evaluate(flip, "#lSpots")   # (one this window set last)
    full = await b.evaluate(state)
    await b.evaluate("room()")
    fm = await b.evaluate(flip, "#lFm")
    now = await b.evaluate(state)
    check("A setting changed while the phone was full is saved later", full["spots"] is not spots and (now["spots"], now["fm"]) == (spots, fm), [spots, fm, full["spots"], now["spots"], now["fm"]])

    # a form that was open: what it lists from the log and the spots goes, what was typed stays
    log = [dict(CATCH, id="a3", t="2026-12-20T11:45:00.000Z", species="Sar"), dict(CATCH, id="a1", species="Cabezon"), dict(CATCH, id="a2", obs=True, species="Conditions only", count=0, kept=None, after="Opaleye")]
    for row in log:
        await a.evaluate(LOG, row)
    await b.evaluate("async () => { await sfcT.catchPlace.reload(); }")
    await b.evaluate("localStorage.setItem('sfc.logSpecies', JSON.stringify(['Sar']))")
    await b.evaluate("sfcT.fastTap(33.2001, -117.9001)")
    await settle(b)
    await b.click("#lfMore")
    await settle(b)
    await b.fill("#lfNotes", "Typed here")
    await b.evaluate("document.querySelector('#lfWays').hidden ? document.querySelector('#lfMove').click() : 0")
    await b.evaluate("document.querySelector('#lfWays [data-way=spots]').click()")
    seen = "() => [document.querySelector('#lfSpecies [data-g=recent]'), document.querySelector('#lfMineL'), document.querySelector('#lfPos')].map(e => e && e.checkVisibility() ? e.innerText : '').join(' ')"
    said = await b.evaluate(seen)
    check("The open form lists them while they show", "Cabezon" in said and said.count("Made-up Reef") == 2, said)
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    said = await b.evaluate(seen)
    check("Hidden: the open form lists no fish and no spots", "Cabezon" not in said and "Made-up Reef" not in said, said)
    check("What was typed is still there", await b.is_visible("#logForm") and await b.input_value("#lfNotes") == "Typed here")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    said = await b.evaluate(seen)
    check("Shown again: the open form lists the fish again", "Cabezon" in said, said)
    check("and keeps what was typed", await b.input_value("#lfNotes") == "Typed here")
    await b.click("#lfSpecies [data-other]")
    await b.fill("#lfOther", "Sar")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    await b.fill("#lfOther", "Sargo")
    names = await b.evaluate("() => [...document.querySelectorAll('#lfSpecies button[data-s]')].map(e => e.dataset.s)")
    check("Hidden: no button for an old fish while one is typed", "Sar" not in names and "Cabezon" not in names and await b.input_value("#lfOther") == "Sargo", names[-4:])
    await b.click("#lfClose")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    await b.evaluate("document.querySelector('#hlogNoBite').click()")
    await settle(b)
    await b.evaluate("document.querySelector('#lfAfter [data-other]').click()")
    await b.fill("#lfAfterOther", "Sar")   # (an old fish has this name too)
    chips = "() => [...document.querySelectorAll('#lfAfter button')].map(b => b.innerText.trim())"
    said = await b.evaluate(chips)
    check("The no-bite form lists them while they show", "Cabezon" in said and "Opaleye" in said, said)
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    await b.fill("#lfAfterOther", "Sargo")
    said = await b.evaluate(chips)
    check("Hidden: the open no-bite form lists none of them", "Cabezon" not in said and "Opaleye" not in said and len(said) >= 5, said)
    check("Nor the start of what was typed", "Sar" not in said, said)
    check("The fish typed there is still there", await b.is_visible("#lfAfterOther") and await b.input_value("#lfAfterOther") == "Sargo")
    await b.click("#lfClose")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)

    # the question before another fish replaces a saved one
    await edit(b)
    await settle(b)
    await b.locator('#lfSpecies [data-s="Dorado"]').first.click()
    assert await save(b) and "cabezon" in (await b.inner_text("#lfAskT")).lower(), await b.inner_text("#lfAskT")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    said = await b.inner_text("#lfAsk") + await b.inner_text("#lfOldT")
    check("Hidden: that question names no saved fish", "cabezon" not in said.lower() and "replace your saved catch with dorado" in said, said)
    await settle(b)
    await b.click("#lfClose")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)

    # a question that was already up when the other window hid everything
    await pair(a, b)
    await a.evaluate(LOG, dict(CATCH, species="Coho salmon", kept="released", count=2))
    await b.evaluate("document.querySelector('#lfKept [data-k=both]').click()")
    assert await save(b) and "coho" in (await b.inner_text("#lfAskT")).lower(), await b.inner_text("#lfAskT")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)
    said = await b.inner_text("#lfAsk")
    check("A question already up stops naming the other window's fish", "coho" not in said.lower() and "as kept?" in said, said)
    said = await b.inner_text("#lfNoKeep")
    check("nor does the line under it, which still says it can't be kept", "coho" not in said.lower() and "can’t be kept" in said, said)
    await settle(b)
    await b.click("#lfClose")
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(900)

    # a fresh form offers the last fish and its bait; hidden, neither shows, and a fish saved with one tap doesn't take the bait along
    last = "localStorage.setItem('sfc.logLast', JSON.stringify({ species: '%s', kept: 'kept', bait: 'Mackerel', method: 'Drift', unit: 'lb' }))"
    fish = "() => [[...document.querySelectorAll('#lfSpecies button[data-s]')].map(e => e.dataset.s).includes('Sargo'), document.querySelector('#lfBait').value, document.querySelector('#lfMethod').value]"
    await b.evaluate(last % "Sargo")
    await b.evaluate("sfcT.fastTap(33.2001, -117.9001)")
    await settle(b)
    said = await b.evaluate(fish)
    check("A fresh form offers the last fish and bait while they show", said == [True, "Mackerel", "Drift"], said)
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await b.wait_for_timeout(1500)
    said = await b.evaluate(fish)
    check("Hidden: the fresh form that was open offers neither", said == [False, "", ""], said)
    await b.click("#lfClose")
    await b.evaluate("localStorage.setItem('sfc.logBaits', JSON.stringify(['Made-up bait'])); localStorage.setItem('sfc.logMethods', JSON.stringify(['Made-up method']))")
    for hidden in (True, False):
        await b.evaluate(last % "Halibut")
        await b.evaluate("sfcT.fastTap(33.2001, -117.9001)")
        await settle(b)
        said = await b.evaluate("() => [...document.querySelectorAll('#lfBaitList option, #methodList option')].map(e => e.value).filter(v => v.startsWith('Made-up'))")
        check("Hidden: typing a bait suggests none typed before" if hidden else "Shown again, the baits typed before are suggested", said == ([] if hidden else ["Made-up bait", "Made-up method"]), said)
        await b.locator('#lfSpecies [data-s="Halibut"]').first.click()
        await b.wait_for_selector("#svUndo:visible")
        row = [x for x in await b.evaluate(ALL) if x["species"] == "Halibut"][0]
        want = ("Halibut", "", "") if hidden else ("Halibut", "Mackerel", "Drift")
        check("One tap while hidden saves no bait from an earlier catch" if hidden else "Shown again, one tap brings the bait along", (row["species"], row["bait"], row["method"]) == want, row)
        await b.wait_for_timeout(700)
        await b.click("#svUndo")
        await b.wait_for_timeout(700)
        await a.evaluate("document.querySelector('#hideBtn').click()")
        await b.wait_for_timeout(900)
    if errors:
        bad.append(errors)
    await a.evaluate("document.querySelector('#hideBtn').click()")
    await a.close()
    await b.close()


async def speed_drafts(context, bad):
    """A number still being typed belongs to this window until committed."""
    errors = []
    a = await open_page(context, errors)
    b = await open_page(context, errors)

    async def other(kn):
        await a.evaluate("""kn => {
            const input = document.querySelector('#setKn');
            input.value = kn;
            input.dispatchEvent(new Event('change', {bubbles: true}));
        }""", kn)
        await b.wait_for_function("kn => sfcT.S.speed === kn", arg=kn)
        await b.wait_for_timeout(200)

    async def expect(selector, value, reason):
        got = await b.input_value(selector)
        print("PASS" if got == value else "FAIL", reason, got)
        if got != value: bad.append((reason, got, value))

    async def committed(kn):
        await a.wait_for_function("kn => sfcT.S.speed === kn", arg=kn)
        got = await b.evaluate("() => [sfcT.S.speed, JSON.parse(localStorage.getItem('sfc.state')).speed]")
        if got != [kn, kn]: bad.append(("Saved speed disagrees with displayed speed", got, kn))

    await b.evaluate("document.querySelector('#btnSet').click()")
    await b.wait_for_selector("#setKn:visible")
    await other(23)
    await expect("#setKn", "23", "An open Settings field follows the saved speed")
    await b.fill("#setKn", "28")
    await other(24)
    await expect("#setKn", "28", "A Settings draft survives another window's save")
    await b.locator("#setKn").blur()
    await committed(28)
    await expect("#planSpeed", "28", "Committed Settings speed reaches Plan")
    await b.close()

    b = await open_page(context, errors)
    await b.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
    await b.wait_for_selector("#hpage [data-pt=trip]")
    await b.click("#hpage [data-pt=trip]")
    await b.evaluate("document.querySelector('#planBoat').open = true")
    await b.fill("#planSpeed", "31")
    await other(25)
    await expect("#planSpeed", "31", "Plan keeps a draft as the other window saves")
    await b.locator("#planSpeed").blur()
    await committed(31)
    await expect("#planSpeed", "31", "Committing the draft sets the speed")
    await b.fill("#planSpeed", "80")
    await other(26)
    await b.locator("#planSpeed").blur()
    await expect("#planSpeed", "26", "Invalid Plan edit falls back to the latest save")
    await other(27)
    await expect("#planSpeed", "27", "A finished edit follows the next change")
    await b.close()

    b = await open_page(context, errors)
    await b.click("#mapTile")
    await b.wait_for_selector("#home", state="hidden")
    await b.evaluate("document.querySelector('#btnRuler').click()")
    await b.wait_for_selector("#rbSpeed:visible")
    await other(29)
    await expect("#rbSpeed", "29", "An open route follows the saved speed")
    await b.click("#rbSpeed")
    await b.fill("#rbSpeed", "32")
    assert await b.input_value("#rbSpeed") == "32"
    await other(30)
    await expect("#rbSpeed", "32", "A route draft survives another window's save")
    await b.locator("#rbSpeed").blur()
    await committed(32)
    await expect("#planSpeed", "32", "Committed route speed reaches Plan")
    if errors: bad.append(errors)
    await a.close()
    await b.close()


async def asleep(context, bad):
    """Home port and boat speed when one window slept through the other's change; what another site hears about it, and about a catch taken away."""
    errors = []
    a = await open_page(context, errors)
    b = await open_page(context, errors)
    state = "() => { const s = JSON.parse(localStorage.getItem('sfc.state')); return [s.port, s.speed, !!localStorage.getItem('sfc.portSet'), sfcT.S.port, sfcT.S.speed]; }"
    pick = "async i => { document.querySelector('#portBtn').click(); await new Promise(ok => setTimeout(ok, 300)); document.querySelector(`#portList [data-i='${i}']`).click(); await new Promise(ok => setTimeout(ok, 700)); }"
    speed = "v => { const e = document.querySelector('#setKn'); e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); }"

    def check(name, ok, info=None):
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {info!r}"[:600]))
        if not ok:
            bad.append(name)

    async def heard(page):
        return await page.evaluate("() => window.heard.splice(0)")

    for page in (a, b):
        await page.evaluate("() => { window.heard = []; sfcDoor.on('saved', x => { heard.push([x.kind, x.id, x.act]); }); if (!document.querySelector('#home').checkVisibility()) document.querySelector('.hbar [data-bar=home]')?.click(); }")
    await a.evaluate(pick, 1)
    await a.evaluate(speed, 26)
    await b.wait_for_timeout(700)
    check("Awake, the other window takes in the port and the speed", (await b.evaluate(state)) == [1, 26, True, 1, 26], await b.evaluate(state))
    check("One word each to another site, from the window that was used", [await heard(a), await heard(b)] == [[["setting", "port", "change"], ["setting", "speed", "change"]], []])
    await b.evaluate("window.asleep = true")
    await a.evaluate(pick, 0)
    await a.evaluate(speed, 32)
    await heard(a)
    was = await b.evaluate(state)
    assert was[3:] == [1, 26], was
    await b.evaluate(pick, 1)
    said = await b.evaluate("() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.innerText; }")
    now = await b.evaluate(state)
    check("A port picked again after sleeping holds, without a warning", now[:4] == [1, 32, True, 1] and "couldn" not in said, [now, said])
    check("and another site hears of it", ["setting", "port", "change"] in await heard(b))
    await a.wait_for_timeout(700)
    await b.evaluate("window.asleep = true")
    await a.evaluate(speed, 40)
    await b.evaluate("sfcT.S.speed = 32")
    await b.evaluate(speed, 32)
    now = await b.evaluate(state)
    check("A speed typed again after sleeping holds", now[:2] == [1, 32] and now[4] == 32, now)
    await b.wait_for_timeout(700)
    check("and stays", (await b.evaluate(state))[1] == 32 and (await a.evaluate(state))[1] == 32, await a.evaluate(state))

    # a no-bite day and a catch taken away again: told once each, and not at all when another window's change keeps it
    await b.evaluate("window.asleep = false")
    await a.evaluate("""() => new Promise(resolve => { const o = indexedDB.open('sfc'); o.onsuccess = () => {
        const tx = o.result.transaction('log', 'readwrite'); tx.objectStore('log').clear(); tx.oncomplete = () => { o.result.close(); resolve(); }; }; })""")
    await a.evaluate("async () => { await sfcT.catchPlace.reload(); document.querySelector('#tiles [data-go=log]').click(); }")
    for changed in (False, True):
        await heard(a)
        await a.evaluate("document.querySelector('#hlogNoBite').click()")
        await settle(a)
        await a.evaluate("document.querySelector('#lfAfter [data-a=\"Halibut\"]').click()")
        await a.click("#lfSave")
        await a.wait_for_selector("#logForm", state="hidden", timeout=20000)
        row = (await a.evaluate(ALL))[0]
        if changed:
            await b.evaluate(LOG, dict(row, notes="Late edit"))
        await undo(a)
        told = [x for x in await heard(a) if x[2] != "change"]
        check("Undo kept back tells of no delete" if changed else "A no-bite day and its Undo are told once each",
              told == [["catch", row["id"], "add"]] + ([] if changed else [["catch", row["id"], "delete"]]), told)
    for changed in (True, False):
        await a.evaluate(LOG, CATCH)
        await edit(a)
        await settle(a)
        if changed:
            await b.evaluate(LOG, dict(CATCH, notes="Late edit"))
        await heard(a)
        await a.evaluate("() => { const d = document.querySelector('#lfDelete'); d.click(); d.click(); }")
        await a.wait_for_function(ANSWERED)
        await a.wait_for_timeout(300)
        told = await heard(a)
        check("Delete waiting for an answer tells of nothing" if changed else "Delete is told once", told == ([] if changed else [["catch", "a1", "delete"]]), told)
        if changed:
            await settle(a)
            await a.click("#lfAskNew")
            await a.wait_for_selector("#logForm", state="hidden")
    if errors:
        bad.append(errors)
    await a.close()
    await b.close()


async def main(options):
    async with async_playwright() as p:
        browser = await p.chromium.launch(executable_path=options.chromium, args=["--disable-background-networking"])
        try:
            context = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                                                has_touch=True, service_workers="block", reduced_motion="reduce",
                                                timezone_id="America/Los_Angeles")
            await context.route("**/*", serve)
            await context.add_init_script("addEventListener('storage', e => { if (window.asleep) e.stopImmediatePropagation(); }, true);")
            await context.add_init_script("""for (const [k,v] of Object.entries({
                test: 1, ver: '9.9.9', portSet: 1, tipsSeen: 1, state: {port: 0, screen: 'day'},
                marks: [{id: 'm1', name: 'Made-up Reef', lat: 33.2, lon: -117.9, type: 'reef', t: '2026-09-01T15:00:00Z'}]
            })) localStorage.setItem('sfc.' + k, JSON.stringify(v));""")
            await exercise(context, options.picture)
            bad = []
            await taking_away(context, bad)
            await choosing(context, bad)
            await hiding(context, bad)
            await asleep(context, bad)
            await speed_drafts(context, bad)
            assert not bad, bad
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
