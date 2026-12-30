"""Go To privacy regression. Run python -B tools/undo_caption.py with Playwright Chromium."""
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://synthetic.test"
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js
vendor/leaflet.css app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
A = dict(id="mprobe01", name="Buoy A", type="pin", lat=33.01, lon=-118.02, t="2026-12-01T18:00:00Z")
B = dict(id="mprobe02", name="Cove Z7", type="reef", lat=33.03, lon=-118.04, t="2026-12-02T18:00:00Z")


def isolate(ctx, hidden):
    now = datetime.now(timezone.utc)
    day = now.date().isoformat()
    data = {
        "data/spots.json": dict(ports=[dict(n="Test Pier", lat=33.2, lon=-117.8, out=0, z=[])], spots=[]),
        "data/app.json": dict(built=now.isoformat(), days=[day], sdays=[],
            grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3), range=[60, 68],
            temp="t8:" + "Wlpa" * 3, depth="q8:" + "GBgY" * 3, land=[], rings=[], brk=[],
            contFm=[], buoys=[], stats=dict(fromSharp=day), headline=dict(h1="Test", lede="", buoyEnd="Test")),
        "data/pipes.json": dict(pipes=[]), "data/mpa.json": dict(areas=[]),
        "data/storms.json": dict(v=1, built=now.isoformat(), storms=[]),
    }

    def serve(route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(ORIGIN + "/"):
            return route.abort()
        path = urlsplit(req.url).path[1:]
        if path in data:
            return route.fulfill(json=data[path])
        if path in SHELL:
            return route.fulfill(path=WEB / path, content_type="text/javascript" if path.endswith(".js") else None)
        route.fulfill(status=404, body="")

    ctx.route("**/*", serve)
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9", marks=[A, B],
                state=dict(port=0, screen="day", marks=True, hide=hidden))
    ctx.add_init_script("""(() => {
        if (window !== top || location.origin !== %s || localStorage.length) return;
        for (const [k,v] of Object.entries(%s)) localStorage.setItem('sfc.'+k, JSON.stringify(v));
    })()""" % (json.dumps(ORIGIN), json.dumps(seed)))


# Observe the original card even while Home makes it inert. Advance the browser clock only.
WATCH = """() => {
    const el = id => document.getElementById(id), card = el('navAsk'), name = el('navName');
    const log = window.undoLog = {};
    function sample() {
        const now = performance.now(), undo = !card.hidden && card.classList.contains('undo');
        if (undo) log.start ??= now;
        else if (log.start != null) log.end ??= now;
        if (el('hideBtn').textContent.trim() !== 'Show my stuff') return;
        log.hide ??= now;
        const title = el('navAskQ').textContent.trim();
        if (undo && !['Destination changed','Changed to Your spot'].includes(title)) log.badTitle = title;
        if (name.checkVisibility() && name.textContent.trim() !== 'Your spot') log.badName = name.textContent;
    }
    const observer = new MutationObserver(sample);
    for (const node of [card, name, el('hideBtn')])
        observer.observe(node, {attributes:true, childList:true, subtree:true, characterData:true});
    el('navAskDo').addEventListener('click', e => {
        if (e.isTrusted && card.classList.contains('undo')) log.tap = performance.now();
    }, true);
    sample();
}"""


class UndoCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(args=["--disable-background-networking", "--no-proxy-server",
                                              "--host-resolver-rules=MAP * ~NOTFOUND"])
        cls.addClassCleanup(cls.browser.close)

    def mine(self):
        if self.q("#home").is_hidden():
            self.q("#brandHome").tap()
        for selector in ("#tiles [data-go=log]", "#hlogTabs [data-lt=spots]", "#hlogSpots [data-sa=more]"):
            self.q(selector).tap()

    def change(self, hidden=False):
        # Wide layout leaves Undo exposed beside the open marks sheet.
        size = dict(width=390, height=844) if hidden else dict(width=1280, height=900)
        ctx = self.browser.new_context(viewport=size, has_touch=True,
            offline=True, service_workers="block", accept_downloads=False, timezone_id="America/Los_Angeles",
            permissions=["geolocation"], geolocation=dict(latitude=33, longitude=-118, accuracy=5))
        self.addCleanup(ctx.close)
        isolate(ctx, hidden)
        self.p = p = ctx.new_page()
        self.q = p.locator
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        self.addCleanup(self.assertEqual, errors, [])
        p.set_default_timeout(4000)
        now = datetime.now(timezone.utc).replace(microsecond=0)
        p.clock.install(time=now - timedelta(minutes=1))
        p.clock.pause_at(now)
        p.goto(ORIGIN + "/index.html" + ("#map" if hidden else ""), wait_until="domcontentloaded", timeout=12000)
        p.clock.run_for(1000)
        self.q("body[data-ready='1']").wait_for(state="attached", timeout=10000)
        expect(self.q("#hideBtn")).to_have_text("Show my stuff" if hidden else "Hide my stuff")
        p.evaluate(WATCH)
        self.action = self.q("#navAskDo")
        self.chart_points = hidden
        for mark in (A, B):
            if hidden:
                # Open a public chart point coincident with each private mark. Go is a real tap.
                p.evaluate("({id,lat,lon}) => { sfcT.short.open({n:'Chart '+id, s:id, lat, lon}); }", mark)
                self.q("#goIt").tap()
            else:
                self.mine()
                self.q("#markList li").filter(has_text=mark["name"]).locator("button[data-go]").tap()
            self.course(mark, hidden)
        self.caption(hidden)

    def course(self, mark, hidden=True):
        expect(self.q("#navName")).to_be_visible()
        expect(self.q("#navName")).to_have_text("Your spot" if hidden else mark["name"])
        course = self.p.evaluate("() => JSON.parse(localStorage.getItem('sfc.navTo'))")
        self.assertEqual((course["lat"], course["lon"]), (mark["lat"], mark["lon"]))
        self.assertEqual(course["name"], mark["id"] if self.chart_points else mark["name"])

    def hide(self):
        self.mine()
        self.q("#hideBtn").filter(has_text="Hide my stuff").tap()
        expect(self.q("#hideBtn")).to_have_text("Show my stuff")
        self.caption()
        self.q("#sheetClose").tap()
        self.q('body[data-sec="map"] #sheet[data-state="closed"]').wait_for(state="attached")
        self.caption()
        self.course(B)

    def caption(self, hidden=True):
        title = self.q("#navAsk.undo #navAskQ")
        expect(title).to_be_visible()
        expect(self.action).to_be_visible()
        expect(self.action).to_have_text("Undo")
        expected = "Changed to Your spot" if self.chart_points else "Destination changed"
        expect(title).to_have_text(expected if hidden else "Changed to " + B["name"])

    def evidence(self):
        log = self.p.evaluate("() => window.undoLog")
        expect(self.q("#hideBtn")).to_have_text("Show my stuff")
        self.assertIn("hide", log)
        self.assertNotIn("badTitle", log)
        self.assertNotIn("badName", log)
        self.assertCountEqual(self.p.evaluate("() => JSON.parse(localStorage.getItem('sfc.marks'))"), [A, B])
        return log

    def undo(self):
        self.action.tap()
        expect(self.q("#navAsk")).to_be_hidden()
        self.course(A)
        log = self.evidence()
        self.assertTrue(1000 <= log["tap"] - log["start"] < 10000, log)
        return log

    def test_hide_preserves_undo(self):
        self.change()
        self.p.clock.run_for(1100)
        self.hide()
        log = self.undo()
        self.assertTrue(0 <= log["tap"] - log["hide"] < 1000, log)  # Hide must not rearm Undo

    def test_guard_and_natural_expiry(self):
        self.change()
        self.p.clock.run_for(600)
        self.action.tap()
        self.course(B, False)
        expect(self.q("#navAsk.undo")).to_be_visible()
        self.p.clock.run_for(1500)  # make a restarted timer distinguishable
        self.hide()
        self.p.clock.run_for(7899)
        expect(self.q("#navAsk.undo")).to_be_visible()
        self.p.clock.run_for(1)
        expect(self.q("#navAsk")).to_be_hidden()
        self.course(B)
        log = self.evidence()
        self.assertTrue(500 <= log["tap"] - log["start"] < 1000, log)
        self.assertEqual(log["end"] - log["start"], 10000, log)
        self.assertEqual(log["end"] - log["hide"], 7900, log)

    def test_hidden_first_and_end(self):
        self.change(hidden=True)
        self.p.clock.run_for(1100)
        self.undo()
        self.q("#navEnd").tap()
        self.p.clock.run_for(550)
        expect(self.q("#navAskQ")).to_be_visible()
        expect(self.q("#navAskQ")).to_have_text("End navigation?")
        expect(self.action).to_have_text("Yes, end")
        expect(self.q("#navAskNo")).to_have_text("Keep going")
        self.q("#navAskNo").tap()
        expect(self.q("#navAsk")).to_be_hidden()
        self.course(A)
        self.q("#navEnd").tap()
        self.p.clock.run_for(550)
        self.action.tap()
        expect(self.q("#navbar")).to_be_hidden()
        self.assertIsNone(self.p.evaluate("() => JSON.parse(localStorage.getItem('sfc.navTo'))"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
