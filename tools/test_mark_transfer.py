"""Offline saved spot transfers between isolated browser contexts."""
import json
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "https://marks.test/"
ASSETS = {BASE + f.relative_to(WEB).as_posix(): f for folder in (WEB, WEB / "vendor")
          for f in folder.iterdir() if f.suffix in (".js", ".css") or f.name == "index.html"}


def serve(route):
    url = route.request.url.split("?")[0]
    if url in ASSETS:
        route.fulfill(path=ASSETS[url])
    elif url == BASE + "data/spots.json":
        route.fulfill(json={"spots": [], "ports": [{"n": "Port", "lat": 33, "lon": -118}]})
    elif url == BASE + "data/app.json":
        route.fulfill(content_type="application/json", body="null")
    else:
        route.abort()


def open_page(browser):
    page = browser.new_page(offline=True, service_workers="block")
    page.route("**/*", serve)
    page.add_init_script("localStorage.setItem('sfc.test', '1')")
    page.goto(BASE + "index.html#map", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1']", timeout=8000)
    return page


PIN = dict(name="Rock", lat=33.1, lon=-118.2, type="pin", t="2026-03-01T00:00:00.000Z", id="mpin0001")
HAZARD = dict(PIN, type="hazard", t="2026-03-02T00:00:00.000Z", id="mhazard1", note="Shallow")


def legacy(mark):
    return {k: v for k, v in mark.items() if k != "id"}


OLD, OLD_HAZARD = legacy(PIN), legacy(HAZARD)


def saved(page):
    return page.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")


class MarkTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = open_page(self.browser)
        self.addCleanup(self.page.close)

    def transfer(self, text, expected):
        total = len(json.loads(text)["marks"])
        before = len(saved(self.page))
        for added in (len(expected) - before, 0):
            counts = self.page.evaluate("t => sfcT.imp.restore(t)", text)
            self.assertEqual(saved(self.page), expected)
            self.assertEqual([counts[k]["mark"] for k in ("added", "same", "failed")],
                             [added, total - added, 0])

    def round_trip(self, first, second):
        src = open_page(self.browser)
        self.addCleanup(src.close)
        for day, kind in enumerate((first, second), 1):
            src.clock.set_fixed_time(f"2026-03-0{day}T00:00:00Z")
            src.evaluate("sfcT.short.open({s: 'Rock', n: 'Rock', lat: 33.1, lon: -118.2})")
            for selector in ("#markIt", f"#sfType [data-t={kind}]", "#sfSave"):
                src.eval_on_selector(selector, "b => b.click()")
        pair = saved(src)
        self.assertEqual([m["type"] for m in pair], [first, second])
        self.assertEqual({(m["name"], m["lat"], m["lon"]) for m in pair}, {("Rock", 33.1, -118.2)})
        for mark in pair:
            self.assertRegex(mark["id"], r"^m[0-9a-z]{6,20}$")
        self.assertNotEqual(pair[0]["id"], pair[1]["id"])
        self.assertEqual([m["t"] for m in pair], [PIN["t"], HAZARD["t"]])
        text = src.evaluate("sfcT.links.backup()")
        self.assertEqual(json.loads(text)["marks"], pair)
        self.transfer(text, pair)

    def test_pin_then_hazard(self):
        self.round_trip("pin", "hazard")

    def test_hazard_then_pin(self):
        self.round_trip("hazard", "pin")

    def check_marks(self, incoming, expected, existing=()):
        for mark in existing:
            self.page.evaluate("m => sfcT.as.mark(m)", mark)
        self.assertEqual(saved(self.page), list(existing))
        if any("id" not in m for m in expected):
            # Legacy ids must match those assigned when saving the same spots locally.
            src = open_page(self.browser)
            self.addCleanup(src.close)
            for mark in expected:
                src.evaluate("m => sfcT.as.mark(m)", mark)
            ids = [m["id"] for m in saved(src)]
            self.assertEqual(len(set(ids)), len(expected))
            for mark_id in ids:
                self.assertRegex(mark_id, r"^m[0-9a-z]{6,20}$")
            expected = [{"id": i, **m} for m, i in zip(expected, ids)]
        self.transfer(json.dumps({"app": "socal-fish-charts", "v": 1, "marks": incoming}), expected)

    def test_existing_spot(self):
        self.check_marks([PIN, HAZARD], [PIN, HAZARD], [PIN])

    def test_same_type(self):
        other = dict(HAZARD, type="pin")
        self.check_marks([PIN, other], [PIN, other])

    def test_exact_duplicates(self):
        self.check_marks([PIN, PIN], [PIN])

    def test_same_id(self):
        self.check_marks([PIN, dict(HAZARD, id=PIN["id"])], [PIN])

    def test_existing_id_after_edit(self):
        self.check_marks([dict(PIN, name="Old", lon=-118.1)], [PIN], [PIN])

    def test_existing_id_without_incoming_time(self):
        self.check_marks([dict(PIN, t="", lon=-118.1)], [PIN], [PIN])

    def test_same_time(self):
        self.check_marks([PIN, dict(HAZARD, t=PIN["t"])], [PIN])

    def test_equivalent_time(self):
        self.check_marks([PIN, dict(HAZARD, t="2026-03-01T00:00:00Z")], [PIN])

    def test_renamed(self):
        renamed = dict(PIN, name="New")
        self.check_marks([OLD], [renamed], [renamed])

    def test_missing_time(self):
        self.check_marks([dict(HAZARD, t="")], [PIN], [PIN])

    def test_existing_without_time(self):
        old = dict(PIN, t="")
        self.check_marks([HAZARD], [old], [old])

    def test_missing_name(self):
        self.check_marks([PIN, dict(HAZARD, name="")], [PIN])

    def test_invalid_id(self):
        self.check_marks([PIN, dict(HAZARD, id="bad")], [PIN, OLD_HAZARD])

    def test_legacy_after_identified(self):
        self.check_marks([HAZARD, OLD], [HAZARD, OLD])

    def test_legacy_first(self):
        self.check_marks([OLD, HAZARD], [OLD, HAZARD])

    def test_legacy_pin_first(self):
        self.check_marks([OLD, OLD_HAZARD], [OLD, OLD_HAZARD])

    def test_legacy_hazard_first(self):
        self.check_marks([OLD_HAZARD, OLD], [OLD_HAZARD, OLD])

    def test_legacy_existing_target(self):
        self.check_marks([OLD_HAZARD, OLD], [PIN, OLD_HAZARD], [PIN])

    def test_mixed_duplicate(self):
        self.check_marks([OLD, OLD_HAZARD, HAZARD], [OLD, OLD_HAZARD])

    def test_legacy_same_time(self):
        self.check_marks([OLD, OLD, dict(OLD_HAZARD, t=OLD["t"])], [OLD])

    def test_legacy_without_time(self):
        self.check_marks([dict(OLD, t=""), OLD_HAZARD], [dict(OLD, t="")])

    def test_legacy_missing_time_after_identified(self):
        self.check_marks([HAZARD, dict(OLD, t="")], [HAZARD])

    def test_different_name(self):
        other = dict(HAZARD, name="Shoal")
        self.check_marks([other], [PIN, other], [PIN])

    def test_invalid_time(self):
        self.check_marks([PIN, dict(HAZARD, t="unknown")], [PIN])

    def test_reused_id_at_another_position(self):
        other = dict(OLD, lat=33.2, t="")
        self.check_marks([PIN, dict(other, id=PIN["id"])], [PIN, other])


if __name__ == "__main__":
    unittest.main(verbosity=2)
