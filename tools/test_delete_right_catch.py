"""Offline Chromium regression for the catch form's Delete, which asks first.

    python -B tools/test_delete_right_catch.py
"""
import os
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WEB = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "web"))
ORIGIN = "https://walk.test"
BUILT = "2026-05-03T16:00:00Z"
DATA = {
    "/data/app.json": dict(built=BUILT, days=["May 3"], sdays=[],
                           grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
                           temp="t8:" + "Pz8/" * 3, depth="q8:" + "Pz8/" * 3,
                           land=[], rings=[], brk=[], contFm=[], range=[60, 64], buoys=[], stats={},
                           headline=dict(h1="Example chart", lede="", buoyEnd="May 3")),
    "/data/spots.json": dict(ports=[dict(n="Example Harbor", lat=33, lon=-118, out=0, tide=None, z=[])],
                             spots=[]),
    "/data/mpa.json": dict(areas=[]),
    "/data/storms.json": dict(v=1, built=BUILT, storms=[]),
}


def serve(route):
    u = urlsplit(route.request.url)
    if u.scheme != "https" or u.netloc != "walk.test" or route.request.method != "GET":
        return route.abort()
    if u.path in DATA:
        return route.fulfill(json=DATA[u.path])
    path = os.path.abspath(os.path.join(WEB, u.path.lstrip("/")))
    ext = os.path.splitext(path)[1]
    if (path.startswith(WEB + os.sep) and ext in (".html", ".js", ".css", ".woff2", ".png", ".webp", ".svg")
            and os.path.isfile(path)):
        return route.fulfill(path=path, content_type="text/javascript" if ext == ".js" else None)
    return route.fulfill(status=404, body="")


SEED = """async () => {
    const log = [], photos = {};
    for (const [i,k] of ['A','B'].entries()) {
        const c = document.createElement('canvas');
        c.width = c.height = 12;
        const g = c.getContext('2d');
        g.fillStyle = i ? 'blue' : 'orange';
        g.fillRect(0,0,12,12);
        photos['p'+k] = c.toDataURL();
        log.push({id:'c'+k, v:1, t:'2026-05-0'+(i+1)+'T14:00:00.000Z', lat:33.12+i/10, lon:-118.3,
            src:'tap', species:i?'Calico bass':'Yellowtail', count:1, kept:'released', size:null,
            bait:'', method:'', notes:'Example '+k, photo:'p'+k, cond:{live:false}});
    }
    await sfcT.imp.restore(JSON.stringify({app:'socal-fish-charts',v:1,log,photos}));
    window.deleteTaps = [];
    document.querySelector('#lfDelete').addEventListener('click', e => {
        deleteTaps.push({ms:performance.now(), notes:document.querySelector('#lfNotes').value,
                         label:e.currentTarget.textContent, trusted:e.isTrusted});
    },true);
}"""


def snapshot(page):
    return page.evaluate("""async () => {
        const db = sfcT.DB, photos = {};
        for (const id of await db.photoIds()) {
            const bytes = await (await db.photo(id)).arrayBuffer();
            photos[id] = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)));
        }
        return {rows: (await db.all()).map(e => [e.id,e.notes,e.photo]), photos};
    }""")


def exercise(page):
    page.evaluate(SEED)
    before = snapshot(page)
    assert before["rows"] == [["cA", "Example A", "pA"], ["cB", "Example B", "pB"]], before
    assert set(before["photos"]) == {"pA", "pB"} and before["photos"]["pA"] != before["photos"]["pB"]
    only_a = dict(rows=before["rows"][:1], photos={"pA": before["photos"]["pA"]})
    form, delete = page.locator("#logForm"), page.locator("#lfDelete")

    def tap_delete(key):
        page.evaluate("id => sfcT.v036.edit(id)", "c" + key)
        assert page.locator("#lfNotes").input_value() == "Example " + key
        delete.tap()
        event = page.evaluate("deleteTaps.at(-1)")
        print("Delete tap", event, flush=True)
        assert event["trusted"] and event["notes"] == "Example " + key
        return event["ms"]

    ask = page.locator("#deleteAsk[open]")
    def button(name): return ask.get_by_role("button", name=name, exact=True)

    def asked(label, expected):
        ask.wait_for(state="visible")
        page.wait_for_timeout(300)  # allow any mistaken asynchronous deletion to finish
        actual = snapshot(page)
        print(label, actual["rows"], sorted(actual["photos"]), "closed", form.is_hidden(), flush=True)
        assert actual == expected, (label, "the question changed catches or photos", actual)
        assert form.is_visible(), label

    def ask_and_keep(expected):
        tap_delete("A")
        asked("A asked", expected)
        button("Keep it").tap()
        ask.wait_for(state="detached")
        assert snapshot(page) == expected, "Keep it must keep everything"
        page.locator("#lfClose").tap()
        assert form.is_hidden()

    # A question answered with Keep it on A must not count for B.
    ask_and_keep(before)
    tap_delete("B")
    asked("B asked", before)
    button("Delete").tap()
    form.wait_for(state="hidden")
    page.wait_for_timeout(300)
    assert snapshot(page) == only_a, "Delete must remove only B and its photo"
    print("PASS B went only after its own Delete and A is intact")

    # Opening A again asks again, and Keep it still keeps the catch and its photo.
    ask_and_keep(only_a)
    ask_and_keep(only_a)
    print("PASS A was asked about each time, and it and its photo survived")


def main():
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            ctx = browser.new_context(offline=True, service_workers="block", has_touch=True, is_mobile=True,
                                      viewport={"width": 390, "height": 844}, reduced_motion="reduce",
                                      timezone_id="America/Los_Angeles")
            ctx.route("**/*", serve)
            ctx.add_init_script("""if(location.origin==='https://walk.test'){
                for(const k of ['test','tipsSeen','portSet'])localStorage.setItem('sfc.'+k,'1');
                localStorage.setItem('sfc.state','{"port":0}');
            }""")
            page = ctx.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.set_default_timeout(10000)
            page.goto(ORIGIN + "/index.html", wait_until="domcontentloaded")
            page.wait_for_selector("body[data-ready='1']", state="attached")
            exercise(page)
            assert not errors, errors
        finally:
            browser.close()


if __name__ == "__main__":
    main()
