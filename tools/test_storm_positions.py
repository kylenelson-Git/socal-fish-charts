"""Incomplete storm checks in Chromium. Uses only invented positions and times."""
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://storm.test"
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
    path = (WEB / u.path.lstrip("/")).resolve()
    if path.is_relative_to(WEB) and path.suffix in (".html", ".js", ".css", ".woff2", ".webp", ".png") and path.is_file():
        return route.fulfill(path=path, content_type="text/javascript" if path.suffix == ".js" else None)
    return route.abort()


def run(page):
    feed = dict(v=1, built="2027-05-01T14:00Z", storms=[])
    page.route("**/data/storms.json*", lambda r: r.fulfill(json=feed))
    page.clock.set_fixed_time(datetime(2027, 5, 2, 8, tzinfo=timezone.utc))
    page.goto(ORIGIN + "/index.html#plan", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1']", state="attached")

    def load(**changes):
        feed.update(changes)
        page.evaluate("sfcT.loadStorms()")
        return page.evaluate("""() => ({names: sfcT.STORMS.map(x=>x.name), near: sfcT.stormHits().length,
            note: document.querySelector('#alertBox').textContent, tags: document.querySelectorAll('.stormtag').length})""")

    a = dict(name="Coral", id="ep012027", lat=33, lon=-118, kt=70, asOf=feed["built"])
    b = dict(name="Dune", id="ep022027", lat=33, lon=-117.9, asOf="2027-05-02T07:30Z",
             track=[dict(lat=33, lon=-118.2, kt=71, t="Example forecast")])
    r = load(partial=True, checked=b["asOf"], storms=[a, b])
    yield "keep a known position past 12 hours and add a new storm", sorted(r["names"]) == ["Coral", "Dune"]
    yield "both nearby storms on the map and in warnings", r["near"] == 2 and r["tags"] == 2
    yield "incomplete with last full check", "Storm check incomplete" in r["note"] and "last full check" in r["note"]
    yield "old position visibly identified", "Last known" in r["note"]
    yield "partial track point cannot claim current winds", page.evaluate("""() => {
        let labels = [];
        sfcT.map.eachLayer(l => { const t=l.getTooltip?.()?.getContent(); if (String(t).includes('Example forecast')) labels.push(t); });
        return labels.length > 0 && labels.every(t => t.includes('Last known') && !t.includes('71 kt'));
    }""")
    tags = page.locator(".stormtag").all_text_contents()
    yield "map labels warn of incomplete data and omit stale speeds", len(tags) == 2 and all(
        "Last known" in label and "70 kt" not in label for label in tags)
    page.locator("[data-card=warn] .hcbtn").click()
    yield "disclosure visible when card opens", page.locator("#alertBox").is_visible()
    if len(sys.argv) == 3 and sys.argv[1] == "--screenshot":
        page.locator("#alertBox").evaluate("b => b.scrollIntoView({block:'start'})")
        page.wait_for_timeout(3000)
        page.screenshot(path=sys.argv[2])
    r = load(checked="2027-05-02T07:40Z", storms=[{**b, "lat": 33.4}])
    yield "partial answer cannot erase one already on screen", len(r["names"]) == 2
    yield "new position applied", page.evaluate("sfcT.STORMS.some(s=>s.name==='Dune' && s.lat===33.4)")
    r = load(partial=False, built="2027-05-02T06:00Z", storms=[])
    yield "late older response ignored", len(r["names"]) == 2
    r = load(built="2027-05-02T07:55Z")
    yield "new complete empty list clears both", not r["names"] and not r["tags"] and "Storm check incomplete" not in r["note"]
    r = load(partial=True, checked="2027-05-02T07:57Z", storms=[b])
    yield "incomplete after good empty", r["names"] == ["Dune"]
    r = load(partial=False, built="2027-05-02T07:59Z", storms=[a])
    yield "complete answer replaces partial", r["names"] == ["Coral"] and "Storm check incomplete" not in r["note"]
    yield "no claim of geometry when neither is present", "track and cone" not in r["note"]
    old = dict(name="Coral", id=a["id"], lat=32, lon=-117, updated="2027-05-02T02:00Z")
    load(built="2027-05-02T08:00Z", storms=[old])
    moved = {**old, "lat": 32.5, "updated": "2027-05-02T05:00Z", "asOf": "2027-05-02T05:00Z"}
    load(partial=True, checked="2027-05-02T08:01Z", storms=[moved])
    yield "position report outranks earlier report even if published later", page.evaluate("sfcT.STORMS[0].lat === 32.5")
    load(partial=False, built="2027-05-02T08:02Z", storms=[old])
    yield "new check with an older position cannot roll it back", page.evaluate("sfcT.STORMS[0].lat === 32.5")
    page.evaluate("sfcT.short.tap(33,-118)")
    ring = [[32, -119], [34, -119], [34, -117], [32, -117]]
    load(built="2027-05-02T08:03Z", storms=[{**b, "cone": ring}])
    yield "new cone on already-open point", page.locator("#readout .mxrow.storm").count() == 1
    load(built="2027-05-02T08:04Z", storms=[])
    yield "withdrawn cone leaves open point", not page.locator("#readout .mxrow.storm").count()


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
