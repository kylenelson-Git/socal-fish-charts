"""Catch choices and quick-save actions in an offline Chromium accessibility tree."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://catch.test"
CHART = dict(built="2027-05-01T18:00:00Z", days=["May 1"], sdays=[],
             grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
             temp="t8:" + "Pz8/" * 3, depth="q8:" + "Pz8/" * 3,
             land=[], rings=[], brk=[], contFm=[], range=[60, 64], buoys=[], stats={},
             headline=dict(h1="Example", lede="", buoyEnd="May 1"))


def serve(route):
    u = urlsplit(route.request.url)
    if f"{u.scheme}://{u.netloc}" != ORIGIN:
        return route.abort()
    if u.path == "/data/app.json":
        return route.fulfill(json=CHART)
    if u.path == "/data/spots.json":
        return route.fulfill(json={"ports": [dict(n="Example", lat=33, lon=-118, out=0)], "spots": []})
    path = Path(os.path.abspath(WEB / u.path.lstrip("/")))   # (not resolve(): the gate's app files are links to the checkout)
    if path.is_relative_to(WEB) and path.suffix in (".html", ".js", ".css", ".woff2", ".webp") and path.is_file():
        return route.fulfill(path=path, content_type="text/javascript" if path.suffix == ".js" else None)
    return route.abort()


def run(page):
    def click(selector):
        page.locator(selector).first.evaluate("b => b.click()")

    def ready():
        # The app deliberately ignores taps for 600 ms after changing forms.
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 800)))")

    def selected(selector):
        b = page.locator(selector).first
        return b.get_attribute("aria-pressed") == "true" and b.evaluate("b => b.classList.contains('on')")

    def matches():
        return page.locator("#logForm :is(#lfSpecies, #lfKept, #lfUnit, #lfSeenCur, #lfSeenStr, #lfSeenColor) button").evaluate_all(
            """buttons => buttons.length > 10 && buttons.every(b =>
                b.getAttribute('aria-pressed') === String(b.classList.contains('on')))""")

    page.goto(ORIGIN + "/index.html", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1']", state="attached")
    click("#btnCatch")
    page.wait_for_selector("#logForm.fast #lfMore", state="visible")
    ready()
    species = page.locator("#lfSpecies")
    yellow = '#lfSpecies button[data-s="Yellowtail"]'
    for name in ("Save one Yellowtail, kept", "Save one Black sea bass, released"):
        yield name, species.get_by_role("button", name=name, exact=True).count() == 1
    yield "quick save is an action", page.locator(yellow).first.get_attribute("aria-pressed") is None
    yield "no repeated image names", species.locator("img").evaluate_all(
        "imgs => imgs.length > 0 && imgs.every(i => i.getAttribute('alt') === '')")
    click("#lfMore")
    page.wait_for_selector("#logForm:not(.fast)", state="visible")
    ready()
    yield "initial choices", matches()
    click(yellow)
    yield "details show one species name and no quick action", selected(yellow) and (
        species.get_by_role("button", name="Yellowtail", exact=True, pressed=True).count() == 1)
    for sel in ("#lfKept [data-k=released]", "#lfUnit [data-u=in]", "#lfSeenCur button",
                "#lfSeenStr button", "#lfSeenColor button", "#lfSpecies [data-obs]"):
        click(sel)
        yield sel, selected(sel) and matches()
    click("#lfSeenColor button")
    yield "clear observation", not selected("#lfSeenColor button") and matches()
    click("#lfSpecies [data-other]")
    yield "other replaces conditions", selected("#lfSpecies [data-other]") and matches()
    click(yellow)
    yield "species replaces other", selected(yellow) and matches()
    click("#lfSpecies [data-obs]")
    click("#lfSpecies .lfgh")
    yield "heading tap leaves conditions selected", selected("#lfSpecies [data-obs]") and matches()
    click("#lfSave")
    page.wait_for_selector("#logForm", state="hidden")
    rows = page.evaluate("""() => new Promise((resolve, reject) => {
        const db = indexedDB.open('sfc');
        db.onsuccess = () => {
            const q = db.result.transaction('log').objectStore('log').getAll();
            q.onsuccess = () => { db.result.close(); resolve(q.result); };
            q.onerror = () => reject(q.error);
        };
        db.onerror = () => reject(db.error);
    })""")
    yield "heading tap cannot turn conditions into a catch", len(rows) == 1 and rows[0].get("obs") is True


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(offline=True, service_workers="block", viewport={"width": 390, "height": 844},
                                      device_scale_factor=2, is_mobile=True, has_touch=True)
        context.route("**/*", serve)
        context.add_init_script("for(const k of ['test','portSet','tipsSeen'])localStorage.setItem('sfc.'+k,'1')")
        page = context.new_page()
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        results = list(run(page)) + [("no page errors " + str(errors), not errors)]
        browser.close()
    for name, ok in results:
        print("PASS" if ok else "FAIL", name)
    passed = sum(ok for _, ok in results)
    print(f"{passed} passed, {len(results)-passed} failed")
    raise SystemExit(int(passed != len(results)))
