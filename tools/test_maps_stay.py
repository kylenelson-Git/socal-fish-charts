"""Offline checks for the chart and its companion maps. Run with python3 tools/test_maps_stay.py."""
import base64
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import check


def pack(tag, cells):
    return tag + ":" + base64.b64encode(bytes(cells)).decode()


class ChartPair(unittest.TestCase):
    def setUp(self):
        days = [f"2027-01-0{k}" for k in range(1, 7)]
        self.chart = dict(built="2027-01-07T11:00Z", sdays=days, days=days, temp=pack("t8", [100]*4),
                          grid=dict(nx=2, ny=2, lat0=0, lon0=0, res=1), range=[60, 70], land=[], headline={},
                          buoys=[dict(id=i, lat=i//2, lon=i%2, f=65, used=True) for i in range(3)], stats=dict(loo=.5))
        self.hist = dict(v=1, built=self.chart["built"],
                         days=[dict(day=d, t=self.chart["temp"], t16=pack("t16", [125]*4), brk=[]) for d in days])

    def gate(self, local, history=None, failed=False, dry=False):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), contextlib.redirect_stdout(io.StringIO()):
            if failed:
                Path("build_failed").touch()
            Path("app.json").write_text(json.dumps(local))
            path = Path("history.json")
            if history is not None:
                path.write_bytes(history)
            live = {"app.json": json.dumps(self.chart).encode(), "history.json": json.dumps(self.hist).encode()}
            if self.hist is None:
                live.pop("history.json")
            with patch.multiple(check, DATA=".", NOW=dt.datetime(2027, 1, 7, 12, tzinfo=dt.timezone.utc)), \
                 patch.object(check, "live_copy", side_effect=live.get) as fetch, \
                 patch.object(sys, "argv", ["check.py"] + (["--dry"] if dry else [])):
                check.main()
            self.assertEqual(json.loads(Path("app.json").read_text()), self.chart)
            return (path.read_bytes() if path.exists() else None), [c.args[0] for c in fetch.call_args_list]

    def test_carried_chart_has_all_six_days(self):
        data, calls = self.gate(self.chart, failed=True)
        self.assertEqual(data, json.dumps(self.hist).encode())
        self.assertEqual(calls.count("history.json"), 1)

    def test_gate_switches_both_files_together(self):
        data, _ = self.gate({}, history=b'{"days":[]}')
        self.assertEqual(data, json.dumps(self.hist).encode())

    def test_history_has_to_fit_the_chart(self):
        for change in ("build", "day", "size", "scale"):
            with self.subTest(change=change):
                day = self.hist["days"][0].copy()
                bad = dict(self.hist, days=[day, *self.hist["days"][1:]])
                if change == "build": bad["built"] = "2027-01-06T12:00Z"
                if change == "day": day["day"] = "2026-12-31"
                if change == "size": day["t"] = pack("t8", [100])
                if change == "scale": day["t16"] = day["t"]
                with patch.object(self, "hist", bad):
                    self.assertIsNone(self.gate({}, history=b"partial")[0])

    def test_local_pair_and_legacy_scale(self):
        for day in self.hist["days"]:
            day.pop("t16")
        legacy = json.dumps(self.hist).encode()
        self.assertEqual(self.gate(self.chart, failed=True)[0], legacy)
        data, calls = self.gate(self.chart, history=legacy, failed=True)
        self.assertEqual(data, legacy)
        self.assertNotIn("history.json", calls)

    def test_missing_companion_keeps_valid_chart(self):
        self.hist = None
        data, calls = self.gate(self.chart, history=b"partial", failed=True)
        self.assertIsNone(data)
        self.assertEqual(calls.count("history.json"), 1)

    def test_new_chart_and_dry_run_leave_files_alone(self):
        for opts in ({}, {"dry": True, "failed": True}):
            local = json.dumps(self.hist, indent=1).encode()
            data, calls = self.gate(self.chart, history=local, **opts)
            self.assertEqual(data, local)
            self.assertNotIn("history.json", calls)


class ShoreCells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # West column water, east column land. Only the first day has a blend.
        t = pack("t8", [100, 255, 100, 255])
        chart = dict(bbox=[0, 0, 1, 1], res=1, nx=2, ny=2, sea=pack("u8", [1, 0, 1, 0]),
                     fused=t, depth=pack("i16", [0]*8), range=[60, 70], land=[], rings=[], contFm=[],
                     brk=[], brkSharp=[[], []], buoys=[], stats=dict.fromkeys(
                         ["buoyEnd", "fromSharp", "w", "loo", "looMax", "nbuoy"]),
                     days=["2027-01-01"], sdays=["2027-01-01", "2027-01-02"])
        for tag, water, land, suffix in (("t8", 100, 180, ""), ("t16", 125, 175, "16")):
            chart["cube" + suffix] = [pack(tag, [90, land, water, land])]
            chart["scube" + suffix] = [pack(tag, [water, 255, 255, 255]), pack(tag, [water, land, water, land])]
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "pipeline"
            (run / "site").mkdir(parents=True)
            (run / "site/data.json").write_text(json.dumps([dict(k=k, v=v) for k, v in chart.items()]))
            (run / "b_headline.json").write_text(json.dumps(dict(h1="", lede="", buoyEnd="")))
            subprocess.run([sys.executable, ROOT / "pipeline/make_app_data.py"], cwd=run, check=True,
                           stdout=subprocess.DEVNULL)
            cls.days = json.loads((Path(tmp) / "web/data/history.json").read_text())["days"]

    def test_shore_sample(self):
        grid = dict(nx=2, ny=2, res=1, lon0=0, lat0=0)
        for day in self.days:
            for key, tag, low, step in (("t", "t8:", 55, .1), ("t16", "t16:", 45, .16)):
                with self.subTest(day=day["day"], scale=tag):
                    cells = check.raw(day[key], tag)
                    self.assertAlmostEqual(check.grid_f(cells, grid, .5, .4, low, step), 65)
                    self.assertEqual(cells[1::2], bytes([255, 255]))
                    self.assertIsNone(check.grid_f(cells, grid, .5, .9, low, step))

    def test_cloud_percentage_over_water(self):
        self.assertEqual([d["clear"] for d in self.days], [50, None])


class ChartLabel(unittest.TestCase):
    def test_label_follows_map(self):
        from playwright.sync_api import sync_playwright, expect

        base = "https://charts.invalid/"
        fixtures = ROOT / "tools/fixtures/data-2026-12-11"
        baja = json.loads((fixtures / "baja.json").read_text())
        baja["t"]["day"] = "2026-12-03"

        def serve(route):
            url = route.request.url
            if not url.startswith(base):
                return route.abort()
            name = url[len(base):].split("?")[0] or "index.html"
            if name == "data/baja.json":
                return route.fulfill(json=baja)
            path = fixtures / name[5:] if name.startswith("data/") else ROOT / "web" / name
            if path.is_file():
                return route.fulfill(path=path)
            return route.fulfill(status=404, body="")

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            page = browser.new_page(viewport={"width": 320, "height": 568}, is_mobile=True, has_touch=True,
                                    timezone_id="America/Los_Angeles", service_workers="block")
            page.context.route("**/*", serve)
            page.clock.install(time=dt.datetime(2026, 12, 11, 20, tzinfo=dt.timezone.utc))
            page.add_init_script("""localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1');
                localStorage.setItem('sfc.ver', '"9.9.9"');
                localStorage.setItem('sfc.state', JSON.stringify({port: 2, mode: 'temps'}));""")
            page.goto(base)
            page.wait_for_selector("body[data-ready='1']", timeout=60000)
            page.evaluate("document.querySelector('#mapTile').click()")
            stamp = page.locator("#stamp")
            expect(stamp).to_contain_text("Temps Dec 9", timeout=20000)
            page.evaluate("void sfcT.map.setView([26, -114], 8, {animate:false})")
            page.evaluate("sfcT.loadBaja().then(() => true)")
            self.assertEqual(page.evaluate("sfcT.BT.day"), "2026-12-03")
            expect(stamp).to_contain_text("Warnings not checked", timeout=20000)
            for text in (stamp.inner_text(), stamp.get_attribute("aria-label")):
                self.assertIn("Baja", text)
                self.assertIn("Dec 3", text)
                self.assertIn("8 days old", text)
                self.assertNotIn("Dec 9", text)
            self.assertTrue(stamp.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight"))
            page.evaluate("document.querySelector('[data-src=sat]').click()")
            expect(stamp).to_contain_text("Satellite map", timeout=20000)
            expect(stamp).to_contain_text("Dec 9")
            page.evaluate("document.querySelector('[data-src=best]').click()")
            expect(stamp).to_contain_text("Baja")
            page.evaluate("void sfcT.map.setView([33, -118], 8, {animate:false})")
            expect(stamp).to_contain_text("Temps Dec 9")
            expect(stamp).not_to_contain_text("Baja")
            page.evaluate("void sfcT.map.setView([26, -114], 8, {animate:false})")
            expect(stamp).to_contain_text("Baja")
            browser.close()


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
