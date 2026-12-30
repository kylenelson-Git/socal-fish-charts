"""Synthetic offline map saves, saved-spot coverage and privacy. Run directly with Python + Playwright."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://offline.test/"
NOW = datetime(2027, 5, 2, 18, tzinfo=timezone.utc)
PORT = dict(n="Example Bay", lat=32.68, lon=-117.24, out=0, z=[])
CHART = dict(built=NOW.isoformat(), days=["May 2"], sdays=[],
             grid=dict(lat0=31, lon0=-120, res=2, nx=3, ny=3),
             temp="t8:" + "Pz8/" * 3, depth="q8:" + "Pz8/" * 3, land=[], rings=[], brk=[],
             contFm=[], range=[60, 64], buoys=[], stats={}, headline=dict(h1="Test", lede="", buoyEnd="May 2"))
DATA = {"data/app.json": CHART, "data/spots.json": dict(ports=[PORT], spots=[]),
        "data/mpa.json": dict(areas=[]), "data/pipes.json": dict(pipes=[])}
ONE = "1 of your saved spots is outside this area."
TWO = "2 of your saved spots are outside this area."
TITLE = "10 nm around Example Bay saved"


def mark(i, lon, lat=32.68):
    return dict(name=f"Invented {i}", lat=lat, lon=lon, id=f"m12345678{i}", type="pin", t=NOW.isoformat())


FAR = mark(1, -118.012)  # 39 nm, inside CFG.home
NEAR = mark(2, -117.25)
EDGE = mark(3, -117.40, 32.82)  # inside the saved rectangle, more than 10 nm diagonally


def serve(route):
    url = route.request.url
    if not url.startswith(ORIGIN):
        return route.abort()
    name = urlsplit(url).path.lstrip("/")
    if name in DATA:
        return route.fulfill(json=DATA[name])
    path = Path(os.path.normpath(WEB / name))   # not resolve(): the gate's copy of web/ is made of links
    if (path.is_relative_to(WEB) and path.is_file() and name != "sw.js" and
            path.suffix in (".html", ".js", ".css", ".woff2", ".webp", ".png")):
        return route.fulfill(path=path, content_type="text/javascript" if path.suffix == ".js" else None)
    return route.abort()


# The browser stays offline. Only the app sees a connected phone with a worker.
# Use the real Cache API to distinguish tiles received from tiles retained.
INIT = """seed => {
  for (const [k,v] of Object.entries(seed)) localStorage.setItem('sfc.'+k, JSON.stringify(v));
  const sw = new EventTarget(), reg = {update:async()=>{},active:{},installing:null,waiting:null};
  sw.controller={}; sw.ready=Promise.resolve(reg); sw.register=sw.getRegistration=async()=>reg;
  Object.defineProperty(navigator,'serviceWorker',{value:sw});
  Object.defineProperty(navigator,'onLine',{value:true});
  const raw = window.fetch.bind(window), open = caches.open.bind(caches);
  const has = caches.has.bind(caches);
  caches.has = key => window.limit === 'unknown' && key === 'sfc-keep' ? Promise.reject(new Error('cannot verify')) : has(key);
  window.pins = 0;
  caches.open = async key => {
    const c = await open(key);
    if (key === 'sfc-keep' && window.limit === 'full') {
      const put = c.put.bind(c);
      c.put = async (u,r) => { if ((await c.keys()).length >= 12) throw new DOMException('Full','QuotaExceededError'); return put(u,r); };
    }
    return c;
  };
  window.fetch = async (u,o) => {
    if (!o?.sfcPin) return raw(u,o);
    pins++;
    if ((window.limit === 'signal' && pins > 12) || (window.limit === 'single' && pins === 1))
      return new Response(null,{status:503});
    const r=new Response(new Uint8Array([1]));
    await (await open('sfc-tiles2')).put(u,r.clone());
    return r;
  };
}"""


def exercise(browser):
    errors = []
    ctx = browser.new_context(offline=True, service_workers="block", viewport=dict(width=390, height=844),
                              is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles")
    ctx.route("**/*", serve)
    ctx.route_web_socket("**/*", lambda w: w.close())
    seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9", marks=[FAR, NEAR, EDGE],
                state=dict(port=0, planRange=10, screen="day", speed=20, hide=False))
    ctx.add_init_script(f"({INIT})(localStorage.getItem('sfc.test') ? {{}} : {json.dumps(seed)});")
    p = ctx.new_page()
    p.set_default_timeout(7000)
    p.clock.set_fixed_time(NOW)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(ORIGIN + "index.html#plan", wait_until="domcontentloaded")
    p.wait_for_selector("body[data-ready='1'] #hch-offline")
    p.locator("#hch-offline").tap()
    p.wait_for_selector("#boatGo")
    p.wait_for_timeout(350)

    def text(selector):
        return " ".join(p.locator(selector).inner_text().split())

    def save(limit=""):
        p.evaluate("""async mode => { window.limit=mode; pins=0; localStorage.removeItem('sfc.boat');
            await caches.delete('sfc-keep'); await caches.delete('sfc-tiles2'); }""", limit)
        p.locator("#boatGo").tap()
        if p.locator("#boatGo").get_attribute("data-armed") == "1":
            p.locator("#boatGo").tap()
        p.wait_for_selector("#boatGo:enabled", timeout=25000)
        p.wait_for_timeout(240)
        rec, kept, count = p.evaluate("""async()=>[JSON.parse(localStorage.getItem('sfc.boat')),
            (await (await caches.open('sfc-keep')).keys()).length, pins]""")
        expected = 12 if limit in ("full", "signal") else count - int(limit == "single")
        if not count or kept != expected or (limit != "unknown" and count != rec["n"]):
            raise RuntimeError(f"fixture did not deliver requested tiles: {limit} {kept}/{count} {rec}")
        print(f"{limit or 'complete'} {kept}/{count}", text("#toast"), flush=True)
        return text("#toast"), text("#hch-offline"), text("#boatBox")

    def click(sel):
        p.locator(sel).evaluate("b=>b.click()")
        p.wait_for_timeout(220)

    def add(m):
        p.evaluate("m=>sfcT.as.mark(m)", m)
        p.wait_for_timeout(220)

    def whole(n, stopped=False):
        p.evaluate("""([n,stopped])=>{
          localStorage.setItem('sfc.wholeMap',JSON.stringify({at:Date.now(),n,of:100,mb:9,stopped,dedicated:true}));
          sfcT.tides.boat();
        }""", [n, stopped])
        p.wait_for_timeout(200)

    whole(100)
    click("#hideBtn")
    click("#hideBtn")
    yield "whole map alone does not say map not saved", "Whole map saved" in text("#hch-offline")
    p.evaluate("localStorage.removeItem('sfc.wholeMap')")
    msg, head, body = save()
    yield "save result uses actual area and one outside", msg == f"Offline: {TITLE}. {ONE}"
    yield "saved range and size in heading", TITLE in head and "MB" in head
    yield "count on card, rectangle corner inside", ONE in body and "Invented" not in body
    yield "whole map offered for covered spot", p.locator("#wholeGo").is_visible() and "includes this spot" in body
    yield "one Offline label and current range setting", "Offline" not in body and "Ready for the boat" not in body and "Trip plan › Run up to" in body
    click("#hch-offline")
    yield "outside count survives folding", ONE in text("#hch-offline")
    click("#hch-offline")
    p.reload(wait_until="domcontentloaded")
    p.wait_for_selector("body[data-ready='1'] #hch-offline")
    if not p.locator("#boatGo").is_visible():
        click("#hch-offline")
    p.wait_for_timeout(300)
    yield "saved footprint remains after reopening", TITLE in text("#hch-offline") and ONE in text("#boatBox")
    add(mark(4, -117.8))
    yield "added spot updates count without saving", TWO in text("#boatBox")
    p.select_option("#planRange", "40", force=True)
    p.wait_for_timeout(240)
    yield "new range does not enlarge stored area", TITLE in text("#hch-offline") and TWO in text("#boatBox")
    msg, head, body = save()
    yield "40 nm save brings all spots inside", "40 nm around Example Bay saved" in head and "outside" not in (body + msg + head)
    p.select_option("#planRange", "10", force=True)
    msg, head, body = save()
    yield "smaller save restores two outside", TWO in msg and TWO in body
    p.evaluate("localStorage.setItem('sfc.wholeMap',JSON.stringify({at:Date.now(),n:3,of:3,mb:9,stopped:false}));sfcT.tides.boat()")
    yield "older combined count stays unverified", ("verify" in text("#boatBox") and
        p.locator("#wholeGo").is_visible() and "Whole map saved" not in text("#boatBox"))
    whole(99)
    yield "even one missing tile keeps the count and retry", ("99 of 100" in text("#boatBox") and
        p.locator("#wholeGo").is_visible())
    yield "almost complete whole map is not complete", TWO in text("#boatBox")
    whole(100)
    yield "whole map suppresses coverage prompt", ("outside" not in text("[data-card=offline]") and
                                                   "includes this spot" not in text("#boatBox") and
                                                   not p.locator("#wholeGo").is_visible())
    p.evaluate("localStorage.setItem('sfc.wholeMap', JSON.stringify({unverified:true})); sfcT.tides.boat()")
    yield "unknown whole map does not suppress count", TWO in text("#boatBox") and "verify" in text("#boatBox")
    whole(50, True)
    yield "stopped download does not suppress count", TWO in text("#boatBox")
    add(mark(5, -122))
    yield "partial retry even beyond whole map", (p.locator("#wholeGo").is_visible() and
        "50 of 100" in text("#boatBox") and "doesn’t cover all" in text("#boatBox") and
        not p.locator("#wholeOffer").is_visible())
    p.evaluate("localStorage.removeItem('sfc.wholeMap'); sfcT.tides.boat()")
    yield "beyond whole map, no false offer", "3 of your saved spots" in text("#boatBox") and not p.locator("#wholeGo").is_visible()
    click("#hideBtn")
    yield "hide clears count, close-ups and spot hints", "spot" not in text("[data-card=offline]").lower()
    p.select_option("#planRange", "10", force=True)
    p.evaluate("localStorage.removeItem('sfc.wholeMap')")
    msg, head, body = save()
    yield "hidden save matches an empty spot list", "spot" not in (msg+head+body).lower() and p.evaluate("JSON.parse(localStorage.getItem('sfc.boat')).near===0")
    click("#hideBtn")
    yield "unhide recomputes current coverage", "3 of your saved spots" in text("#boatBox")
    for mode, words in (("signal","better signal"), ("full","This phone is full: only 12 of")):
        msg, head, body = save(mode)
        yield mode+" keeps failure wording", words in msg and "Map partly saved" in head and "only 12 of" in body and "ready" not in msg.lower()
    msg, head, body = save("single")
    yield "one missing tile stays explicit", ("missing" in msg and "missing" in body and
                                               "Map partly saved" in head and "ready" not in msg.lower())
    msg, head, body = save("unknown")
    yield "unverifiable storage never promises coverage", "verify" in msg and "verify" in head and TITLE not in head and "ready" not in msg.lower()
    yield "no page errors", not errors
    if errors:
        print(errors)
    ctx.close()


def whole_overlap(browser):
    """One harbor tile cannot complete an independent three-tile whole map."""
    import re

    # Substitute only the list of jobs in the response to this disposable page.
    script, count = re.subn(r'\bfunction\s+wholeJobs\s*\(\s*\)\s*\{',
                            r'\g<0> return window.testTiles.map(u => [u, "relief"]); ',
                            (WEB / "app.js").read_text(encoding="utf-8"))
    if count != 1:
        raise RuntimeError("Expected one wholeJobs declaration in the test shell")

    def respond(route):
        if urlsplit(route.request.url)._replace(query="", fragment="").geturl() == ORIGIN + "app.js":
            return route.fulfill(body=script, content_type="text/javascript")
        return serve(route)

    ctx = browser.new_context(offline=True, service_workers="block", viewport=dict(width=390, height=844),
                              is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles")
    try:
        ctx.route("**/*", respond)
        ctx.route_web_socket("**/*", lambda w: w.close())
        seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9", marks=[mark(5, -122)],
                    wholeMap=dict(at=int(NOW.timestamp()*1000), n=3, of=3, mb=1, stopped=False),
                    state=dict(port=0, planRange=10, screen="day", speed=20),
                    boat=dict(at=int(NOW.timestamp()*1000), port=PORT["n"], nm=10, n=1, failed=0, mb=1))
        ctx.add_init_script(f"({INIT})({json.dumps(seed)});")
        tiles = [ORIGIN + f"tile-{n}" for n in range(3)]
        mock = """urls => {
          window.testTiles = urls;
          Object.defineProperty(navigator, 'storage', {value: {
            estimate: async () => ({usage: 0, quota: 100000000}), persist: async () => false
          }});
          const tile = () => new Response(new Uint8Array([1]));
          const stores = new Map([['sfc-keep', new Map([[urls[2], tile()]])],
            ['sfc-tiles2', new Map()],
            ['sfc-keep-all', new Map(urls.slice(0,2).map(u => [u, tile()]))]]);
          const open = caches.open.bind(caches), has = caches.has.bind(caches);
          const seen = [], refused = [];
          caches.has = async k => stores.has(k) || has(k);
          caches.open = async k => {
            const m = stores.get(k);
            if (!m) return open(k);
            return {
              keys: async () => [...m.keys()].map(url => new Request(url)),
              match: async u => m.get(u)?.clone(), delete: async u => m.delete(u),
              put: async (u,r) => {
                if (k === 'sfc-keep-all' && u === urls[2] && !refused.length) {
                  refused.push(u); throw new DOMException('Full', 'QuotaExceededError');
                }
                m.set(u, r.clone());
              }
            };
          };
          const original = window.fetch;
          window.fetch = async (u,o) => {
            if (!o?.sfcPin) return original(u,o);
            seen.push(u); return tile();
          };
          window.inspectTiles = () => ({
            whole: [...stores.get('sfc-keep-all').keys()].sort(),
            harbor: [...stores.get('sfc-keep').keys()], seen, refused,
            receipt: JSON.parse(localStorage.getItem('sfc.wholeMap'))
          });
        }"""


        ctx.add_init_script(f"({mock})({json.dumps(tiles)});")
        p = ctx.new_page()
        p.set_default_timeout(9000)
        p.clock.set_fixed_time(NOW)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto(ORIGIN + "index.html#plan", wait_until="domcontentloaded")
        p.locator("body[data-ready='1'] #hch-offline").tap()
        go = p.locator("#wholeGo")

        p.wait_for_function("() => document.querySelector('#boatBox').innerText.includes('2 of 3')")
        body = p.locator("#boatBox").inner_text()
        state = p.evaluate('inspectTiles()')
        yield "upgrade recounts prior 3/3 without writing or fetching", (state["whole"] == tiles[:2] and
            state["harbor"] == tiles[2:] and not state["seen"] and state["receipt"] == seed["wholeMap"])
        yield "upgrade offers a retry without promising all spots", (go.is_visible() and go.is_enabled() and
            "doesn’t cover all" in body and "Whole map saved" not in body + p.locator("#hch-offline").inner_text()
            and not p.locator("#wholeOffer").is_visible())
        def save_whole(attempt):
            go.tap()
            p.wait_for_function("() => document.querySelector('#wholeGo').dataset.armed === '1'")
            go.tap()
            p.wait_for_function("""n => inspectTiles().seen.length >= n && document.querySelector(
                '#wholeGo').textContent.trim() === 'Save the whole map' && !!inspectTiles().receipt""", arg=3*attempt)
            state = p.evaluate("inspectTiles()")
            if (state["seen"] != tiles * attempt or state["refused"] != tiles[2:] or
                    state["harbor"] != tiles[2:] or state["whole"] != tiles[:attempt+1]):
                raise RuntimeError(f"Unexpected synthetic tile delivery or retention: {state}")
            if attempt == 2:
                p.wait_for_function("() => document.querySelector('#hch-offline').innerText.includes('Whole map saved')")
            msg = p.locator("#toast")
            head = " ".join(p.locator("#hch-offline").inner_text().split())
            body = " ".join(p.locator("#boatBox").inner_text().split())
            toast = msg.inner_text() if msg.is_visible() else ""
            print("Whole map", state["receipt"], toast, head, body, flush=True)
            return state["receipt"], toast, head, body

        rec, toast, head, body = save_whole(1)
        yield "harbor-only tile excluded from whole count", (rec.get("n"), rec.get("of"), rec.get("stopped")) == (2, 3, True)
        yield "partial whole save names the shortfall", "2 of 3 map tiles are saved" in toast and "tap again to finish" in toast
        yield "partial label keeps harbor and outside notice", ("2 of 3" in body and
            "Whole map saved" not in head + body and TITLE in head and ONE in body)
        retry = go.is_visible() and go.is_enabled() and go.inner_text().strip() == "Save the whole map"
        yield "whole map retry visible and enabled", retry
        if retry:
            rec, toast, head, body = save_whole(2)
            yield "retry saves all three independently", (rec.get("n"), rec.get("of"), rec.get("stopped")) == (3, 3, False)
            yield "complete label only after retry", ("The whole map is saved" in toast and "Whole map saved" in head
                and "Whole map saved" in body and ONE not in body and not go.is_visible())
        yield "no overlap page errors", not errors
    finally:
        ctx.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"])
        results = []
        try:
            for run in (exercise, whole_overlap):
                for label, ok in run(browser):
                    print("PASS" if ok else "FAIL", label, flush=True)
                    results.append(ok)
        finally:
            browser.close()
        print(f"{sum(results)} passed, {results.count(False)} failed")
        raise SystemExit(int(not all(results)))
