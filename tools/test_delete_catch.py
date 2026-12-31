"""Offline synthetic phone checks. Run with python -B tools/test_delete_catch.py."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://synthetic.test/"
NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
DAY = NOW.date().isoformat()
CAUGHT = NOW - timedelta(hours=1, minutes=48)
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
DATA = {
    "data/spots.json": dict(ports=[dict(n="Test Pier", lat=33.2, lon=-117.8, out=0, z=[])], spots=[]),
    "data/app.json": dict(built=NOW.isoformat(), days=[DAY], sdays=[],
                          grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
                          temp="t8:" + "Wlpa" * 3, depth="q8:" + "GBgY" * 3,
                          land=[], rings=[], brk=[], contFm=[], range=[60, 68], buoys=[],
                          stats=dict(fromSharp=DAY),
                          headline=dict(h1="Test", lede="", buoyEnd="Dec 28")),
    "data/pipes.json": dict(pipes=[]),
    "data/mpa.json": dict(areas=[dict(name="Distant test reserve", type="Reserve", noTake=True, rule="No fishing", rings=[[[34, -118], [34, -118.1], [34.1, -118.1], [34.1, -118]]])]),
    "data/storms.json": dict(v=1, built=NOW.isoformat(), storms=[]),
}
# Supply the readings logFill and pastFill look for, as original observations.
# No "filled" markers. Any later enrichment still fails the exact cond check.
CATCH = dict(id="ctest210fish", v=1, t=CAUGHT.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
             species="Calico bass",
             count=1, kept="released", size=None, bait="", method="", notes="Blue test lure",
             lat=33.01, lon=-118.02, src="tap", photo="ptest210fish",
             cond=dict(live=True, depthFt=92, sst=dict(f=64.5, day=DAY),
                       moon=dict(name="Waning gibbous", lit=79),
                       sun=dict(phase="day", txt="1h 17m after sunrise"),
                       tide=dict(station="Test Pier", id="test210", ft=2.5, rising=True,
                                 since="low", sinceMin=180, swing=3.0,
                                 next=dict(type="high", ft=4.0,
                                           t=int((CAUGHT + timedelta(hours=3)).timestamp() * 1000))),
                       cur=dict(kn=0.6, dir=315, word="Uphill", comp="NW",
                                at=CAUGHT.strftime("%Y-%m-%dT%H:00Z")),
                       wind=dict(kn=7, dir=270, gust=10, at="Test Buoy", nm=2),
                       waves=dict(ft=2.0, s=10, dir=275, at="Test Buoy", nm=2)))


def serve(route):
    url = urlsplit(route.request.url)
    if url.scheme != "https" or url.netloc != "synthetic.test" or route.request.method != "GET":
        return route.abort()
    key = url.path[1:]
    if key in DATA:
        return route.fulfill(json=DATA[key])
    if key not in SHELL:
        return route.fulfill(status=404, body="")
    if key == "app.js":
        source = (WEB / key).read_text(encoding="utf-8")
        cfg = re.search(r"^const CFG = \{.*?^\};", source, re.M | re.S)
        if cfg:
            enabled = re.sub(r"^([ \t]*safeDeletes\s*:\s*)false\b", r"\g<1>true",
                             cfg.group(), count=1, flags=re.M)
            source = source[:cfg.start()] + enabled + source[cfg.end():]
        return route.fulfill(content_type="text/javascript", body=source)
    return route.fulfill(path=WEB / key, content_type="text/javascript" if key.endswith(".js") else None)


SEED = """async row => {
  const db = sfcT.DB;
  if ((await db.all()).length || (await db.photoIds()).length)
    throw Error('Expected empty log and photos in a fresh browser context');
  const canvas = document.createElement('canvas');
  canvas.width = 3; canvas.height = 2;
  const pen = canvas.getContext('2d');
  pen.fillStyle = '#21a6bf'; pen.fillRect(0, 0, 3, 2);
  pen.fillStyle = '#ffa030'; pen.fillRect(0, 0, 1, 1);
  const photo = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg'));
  await db.putPhoto(row.photo, photo);
  await db.put(row);
  await sfcT.loadCatches();
  return Array.from(new Uint8Array(await photo.arrayBuffer()));
}"""

# Fail after the actual log mutation succeeds but before transaction completion.
# Keep intercepting retries on new connections. Leave photo writes alone so that
# a premature, separately committed photo removal is observable.
ABORT = """id => {
  window.logAborts = 0;
  for (const method of ['delete', 'put']) {
    const original = IDBObjectStore.prototype[method];
    IDBObjectStore.prototype[method] = function(value, ...args) {
      const request = original.call(this, value, ...args);
      const tx = this.transaction;
      if (tx.db.name === 'sfc' && this.name === 'log' &&
          (method === 'delete' ? value : value?.id) === id) {
        request.addEventListener('success', () => {
          tx.addEventListener('abort', () => ++window.logAborts, {once:true});
          tx.abort();
        }, {once:true});
      }
      return request;
    };
  }
}"""


def open_log(ctx, errors):
    page = ctx.new_page()
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(5000)
    page.goto(ORIGIN + "index.html", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1']")
    page.wait_for_function("() => !!window.sfcT?.DB")
    # Reject a lost clock on any reopen before entering the Log book.
    now_ms = page.evaluate("Date.now()")
    for stamp in (DATA["data/app.json"]["built"], CATCH["t"]):
        start_ms = int(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() * 1000)
        assert 0 <= now_ms - start_ms < 6 * 3_600_000, f"Stale or future fixture: {stamp}"
    page.evaluate("() => sfcT.loadCatches()")
    page.locator("#tiles [data-go=log]").click()
    expect(page.locator('#hlogTabs [data-lt="catches"]')).to_be_visible()
    return page


def intact(page, photo):
    state = page.evaluate("""async id => {
      const db = sfcT.DB, blob = await db.photo(id);
      return {rows:await db.all(), ids:await db.photoIds(), type:blob?.type,
              bytes:blob && Array.from(new Uint8Array(await blob.arrayBuffer()))};
    }""", CATCH["photo"])
    for rows in [state["rows"], page.evaluate("sfcT.catches")]:
        assert len(rows) == 1, f"Expected one catch, got {len(rows)}"
        for key, value in CATCH.items():
            assert key in rows[0] and rows[0][key] == value, f"Changed catch field {key}"
    assert state["ids"] == [CATCH["photo"]], "Expected only the original photo key"
    assert state.get("type") == "image/jpeg" and state.get("bytes") == photo, "Missing or changed JPEG"


def detail(page):
    expect(page.locator("#hlogList .hlrow")).to_have_count(1)
    page.locator(f'#hlogList .hlrow[data-id="{CATCH["id"]}"]').click()
    box = page.locator("#hlogDetail")
    expect(box.locator(".hldtitle")).to_have_text(CATCH["species"])
    image = box.locator(f'.hldhero[data-pid="{CATCH["photo"]}"] img')
    expect(image).to_be_visible()
    assert image.evaluate("async im => {await im.decode(); return [im.naturalWidth, im.naturalHeight]}") == [3, 2]


def delete(page):
    page.locator("#hlogDetail [data-act=edit]").click()
    button = page.locator("#lfDelete")
    button.click()
    # Exercise the old destructive path too, so missing confirmation cannot
    # mask photo loss or prevent the abort probe from reaching IndexedDB.
    if button.is_visible() and button.inner_text() == "Tap again to delete":
        button.click()
        return True
    expect(page.get_by_role("button", name="Keep it", exact=True)).to_be_visible()
    page.wait_for_timeout(550)  # past the specified half-second guard
    page.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click()
    return False


def recently_deleted(page, present):
    page.locator('#hlogTabs [data-lt="spots"]').click()
    expect(page.locator("#hlogSpots")).to_be_visible()
    toggle = page.get_by_role("button", name=re.compile("^Recently deleted", re.I))
    if toggle.is_visible() and toggle.get_attribute("aria-expanded") != "true":
        toggle.click()
    bring = page.get_by_role("button", name="Bring back", exact=True)
    if present:
        expect(page.get_by_text(re.compile("Recently deleted", re.I)).filter(visible=True).first,
               "Deleted catch must survive reopening in Recently deleted").to_be_visible()
        expect(bring).to_have_count(1)
        expect(page.get_by_text(re.compile("Calico bass", re.I)).filter(visible=True).first).to_be_visible()
        bring.click()
        expect(bring).to_have_count(0)
    else:
        expect(bring, "No restorable duplicate should remain").to_have_count(0)


def exercise(ctx, abort, errors):
    page = open_log(ctx, errors)
    photo = page.evaluate(SEED, CATCH)
    intact(page, photo)
    detail(page)
    if abort:
        page.evaluate(ABORT, CATCH["id"])
    legacy = delete(page)
    if abort:
        page.wait_for_function("() => window.logAborts > 0")
        toast = page.locator("#toast")
        expect(toast).to_be_visible()
        expect(toast).to_contain_text(re.compile(
            r"couldn.t delete|can.t delete|not deleted|wasn.t deleted|still in your log|couldn.t save", re.I))
        intact(page, photo)
    else:
        page.wait_for_function("() => sfcT.catches.length === 0")
        expect(page.locator("#hlogList .hlrow:visible")).to_have_count(0)
    page.close()  # drop the page's image URLs, cached rows and fault injection
    page = open_log(ctx, errors)
    if not abort:
        assert page.evaluate("sfcT.catches.length") == 0, "Deleted catch returned on reopen"
        assert not page.evaluate("() => sfcT.DB.all()"), "Catch remains in the active log"
        expect(page.locator("#hlogList .hlrow:visible")).to_have_count(0)
        recently_deleted(page, True)
        page.wait_for_function("() => sfcT.catches.length === 1")
        page.close()
        page = open_log(ctx, errors)
    intact(page, photo)
    detail(page)
    page.locator("#hlogDetail .hlogback").click()
    recently_deleted(page, False)
    assert not legacy, "Catch form still uses Tap again to delete"


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    failed = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking", "--disable-component-update",
                                           "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            for name, abort in [("abort before commit keeps catch and JPEG after reopen", True),
                                ("delete, reopen, bring back once with original ID and JPEG", False)]:
                print("CASE", name, flush=True)
                ctx = browser.new_context(offline=True, service_workers="block", has_touch=True,
                                          is_mobile=True, viewport={"width": 390, "height": 844},
                                          timezone_id="America/Los_Angeles", reduced_motion="reduce")
                errors = []
                try:
                    # One running clock per case, inherited by every page. Date.now()
                    # and timers must advance together during the delete guard.
                    ctx.clock.install(time=NOW)
                    ctx.route("**/*", serve)
                    ctx.route_web_socket("**/*", lambda ws: ws.close())
                    ctx.add_init_script("""if (location.origin === 'https://synthetic.test') {
                      for (const [k,v] of Object.entries({test:1, portSet:1, tipsSeen:1, ver:"9.9.9",
                          state:{port:0,mode:"temps",ov:"temp",catches:true}}))
                        if (localStorage.getItem("sfc."+k) === null)
                          localStorage.setItem("sfc."+k, JSON.stringify(v));
                    }""")
                    exercise(ctx, abort, errors)
                    assert not errors, errors
                    print("PASS", name, flush=True)
                except Exception as exc:
                    failed += 1
                    print("FAIL", name, type(exc).__name__, str(exc)[:600], errors, flush=True)
                finally:
                    ctx.close()
        finally:
            browser.close()
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
