"""Check the water chart date with invented catches in the local Log book."""
import asyncio
import datetime
import os
import re
import sys
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
# Dec 10, 11:45 PM Pacific. The UTC date and the phone's date are both Dec 11.
def entry(key, day, f, source=None, stamp="2026-12-11T07:45:00Z"):
    water = {"f": f}
    if day is not None:
        water["day"] = day
    if source:
        water["src"] = source
    return dict(id=key, v=1, t=stamp, species="Yellowtail", count=1, kept="released",
                src="gps", lat=32.861, lon=-117.402, cond={"live": True, "sst": water})


SAVED = [entry("old", "2026-12-09", 71), entry("same", "2026-12-10", 68),
         entry("none", None, 73), entry("blend", "2026-12-08", 70.5, "blend"),
         entry("mur", "2026-12-09", 72, "mur"), entry("invalid", "2026-02-30", 67),
         entry("year", "2025-12-10", 69, stamp="2026-12-10T07:45:00Z")]
SAVED.append(dict(entry("unplaced", "2026-12-09", 63), lat=None, lon=None))
DB = """async rows => {
  const db = await new Promise((ok, fail) => {
    const r = indexedDB.open('sfc', 1);
    r.onupgradeneeded = () => {
      for (const name of ['log', 'photos']) r.result.createObjectStore(name, {keyPath: 'id'});
    };
    r.onsuccess = () => ok(r.result); r.onerror = () => fail(r.error);
  });
  const tx = db.transaction('log', rows ? 'readwrite' : 'readonly'), store = tx.objectStore('log');
  if (rows) for (const row of rows) store.put(row);
  const req = store.getAll();
  await new Promise((ok, fail) => { tx.oncomplete = ok; tx.onabort = () => fail(tx.error); });
  db.close(); return req.result.map(e => [e.id, e.cond.sst]);
}"""
# Home's Log tile has kept its place for more than the 0.3 s a late tap is given.
STILL = """() => {
  const tile = document.querySelector('#tiles [data-go=log]');
  if (!tile || !tile.checkVisibility({visibilityProperty: true, opacityProperty: true})) {
    window.tileAt = null;
    return false;
  }
  const top = tile.getBoundingClientRect().top, was = window.tileAt;
  if (!was || was.top !== top) { window.tileAt = {top, t: performance.now()}; return false; }
  return performance.now() - was.t > 700;
}"""
# Check the text itself. The button's invisible touch target extends beyond its box.
FITS = """roots => roots.length === 1 && roots.every(root => {
  const box = root.getBoundingClientRect();
  if (!root.offsetWidth || !root.offsetHeight || getComputedStyle(root).visibility !== 'visible') return false;
  return [root, ...root.querySelectorAll('*')].every(el => {
    if (!el.offsetWidth) return true;
    const b = el.getBoundingClientRect(), range = document.createRange();
    range.selectNodeContents(el);
    return b.right <= innerWidth + 1 && b.left >= -1 && el.scrollWidth <= el.clientWidth + 1 &&
      [...range.getClientRects()].every(r => r.left >= box.left - 1 && r.right <= box.right + 1 &&
        r.top >= box.top - 1 && r.bottom <= box.bottom + 1);
  });
})"""


async def fits(locator):
    # The Log book replaces its rows as readings arrive. Wait for one
    # attached row across a paint, never retry a failed size assertion.
    for _ in range(8):
        await locator.wait_for(state="visible")
        result = await locator.evaluate_all("""async roots => {
            await document.fonts.ready;
            await new Promise(requestAnimationFrame);
            if (!roots.length || roots.some(r => !r.isConnected)) return null;
            return (""" + FITS + """)(roots);
        }""")
        if result is not None:
            return result
    raise AssertionError("Log book kept replacing the row during layout")



async def run():
    origin = urlsplit(BASE)
    assert origin.hostname in ("localhost", "127.0.0.1", "::1")
    failures = []
    count = 0

    def check(name, ok, detail=""):
        nonlocal count
        count += 1
        if not ok:
            failures.append(name)
            print("FAIL", name, str(detail)[:150])

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
        ctx = await browser.new_context(viewport={"width": 320, "height": 640}, is_mobile=True,
                                        has_touch=True, timezone_id="Asia/Tokyo", service_workers="block")
        await ctx.add_init_script("""localStorage.setItem('sfc.test','1');
            localStorage.setItem('sfc.ver','"0.31.1"'); localStorage.setItem('sfc.portSet','1');
            localStorage.setItem('sfc.state','{"port":2}');""")
        pg = await ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await pg.clock.set_system_time(FIX)
        pg.set_default_timeout(60000)
        await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
        await pg.wait_for_selector('body[data-ready="1"]')
        before = await pg.evaluate(DB, SAVED)
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector('body[data-ready="1"]')
        # Chart readiness and the Log book's IndexedDB read finish independently.
        await pg.wait_for_function("n => window.sfcT?.catches.length === n", arg=len(SAVED))
        await pg.wait_for_function(STILL, timeout=20000)
        await pg.locator('#tiles [data-go=log]').click()
        trip = pg.locator('.hltrip').filter(has=pg.locator('[data-id="old"]')).first.locator('.hltcond')
        line = await trip.inner_text()
        check('mixed trip keeps individual chart dates', all(w in line for w in
              ('71.0°F, chart of Dec 9', '70.5°F, chart of Dec 8', 'about 72°F, chart of Dec 9')), line)
        check('trip fits', await fits(trip))
        for key, expected in [('old', '71.0°F, chart of Dec 9'), ('same', '68.0°F'),
                              ('none', '73.0°F'), ('invalid', '67.0°F'),
                              ('year', '69.0°F, chart of Dec 10, 2025'),
                              ('mur', 'About 72°F, chart of Dec 9'),
                              ('blend', '70.5°F, chart of Dec 8 (NASA’s blend: no sharp map that day)')]:
            await pg.click(f'.hlrow[data-id="{key}"]')
            value = pg.locator('#hlogDetail .hlogcond dt:text-is("Water") + dd')
            actual = await value.inner_text()
            check(key + ' water', actual == expected, actual)
            check(key + ' fits', await fits(value))
            await pg.click('#hlogDetail .hlogback')
        await pg.click('.hlrow[data-id="old"]')
        await pg.click('#hlogDetail [data-act=edit]')
        edit = pg.locator('#lfCond dt:text-is("Water") + dd')
        check('editing', await edit.inner_text() == '71.0°F, chart of Dec 9')
        check('edit fits', await fits(edit))
        check('saved water unchanged', await pg.evaluate(DB, None) == before)
        # Use the app's older Log panel as well. It shows a then/now comparison.
        async def old_panel(route):
            response = await route.fetch(timeout=60000)
            source, n = re.subn(r"(pages:\s*\{[^}]*?\blog:\s*)(true|!0)", r"\1false",
                                await response.text(), count=1)
            assert n == 1
            await route.fulfill(response=response, body=source)

        await pg.route("**/app.js", old_panel)
        # Force a document load even if the URL only changed by its hash during editing.
        await pg.goto(BASE + "index.html?panel=old", wait_until="domcontentloaded")
        await pg.wait_for_selector('body[data-ready="1"]')
        # Chart readiness and the Log book's IndexedDB read finish independently.
        await pg.wait_for_function("n => window.sfcT?.catches.length === n", arg=len(SAVED))
        # Late lines on Home move the tiles, and for 0.3 s a tap opens the tile that was there before.
        await pg.wait_for_function(STILL, timeout=20000)
        await pg.locator('#tiles [data-go=log]').click()
        await pg.click('.tabs [data-tab=log]')
        row = pg.locator('#logList [data-open=old]')
        check('list', '71.0°F, chart of Dec 9' in await row.inner_text())
        check('list fits', await fits(row))
        await row.click()
        card = pg.locator('#ld-old .facts dt:text-is("Water") + dd')
        check('open catch', await card.inner_text() == '71.0°F, chart of Dec 9')
        then = pg.locator('#ld-old .tvt tr').filter(has_text='Water').locator('td').nth(1)
        check('then', await then.inner_text() == '71.0°F, chart of Dec 9')
        check('comparison fits', await fits(pg.locator('#ld-old .tvt')))
        await pg.locator('#logList [data-open=unplaced]').click()
        no_place = pg.locator('#ld-unplaced .facts dt:text-is("Water") + dd')
        check('chart date without a position', await no_place.inner_text() == '63.0°F, chart of Dec 9')
        check('no position fits', await fits(no_place))
        check('panel kept saved data', await pg.evaluate(DB, None) == before)
        check('page ran without errors', not errors, errors)
        await browser.close()
    print(f"{count - len(failures)} passed, {len(failures)} failed")
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    asyncio.run(run())
