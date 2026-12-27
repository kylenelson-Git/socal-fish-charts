"""Phone regressions using the local app shell and invented data only."""
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "http://127.0.0.1:8796"


def local_only(route):
    url = urlsplit(route.request.url)
    if url.netloc != urlsplit(ORIGIN).netloc or url.scheme != "http":
        return route.abort()
    path = WEB / (url.path.lstrip("/") or "index.html")
    if path == WEB / "app.js":
        source = path.read_text(encoding="utf-8")
        marker = "window.sfcT = {"
        assert source.count(marker) == 1
        source = source.replace(marker, marker + """
            tripWindows: Safety.windows, planAdvisories, planTides,
            warnUnchecked,
            loadAlerts() {
                homeWaters = {port:S.port, z:['PZZ655']};
                return loadAlerts();
            },
            windDays(T) {
                W = {T, t:T.map(t => new Date(t).toISOString()), built:new Date(T[0]).toISOString()};
                S.mode = 'wind';
                fcOpen = true;
                wxUI();
            },
        """)
        return route.fulfill(body=source, content_type="application/javascript")
    if path.suffix in (".html", ".js", ".css", ".woff2") and path.is_file():
        return route.fulfill(path=path)
    route.fulfill(status=404, body="")


class Phone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844},
                                       device_scale_factor=2, is_mobile=True,
                                       service_workers="block", timezone_id="America/Los_Angeles")
        self.addCleanup(ctx.close)
        ctx.route("**/*", local_only)
        ctx.add_init_script("localStorage.setItem('sfc.test', '1')")
        self.p = ctx.new_page()
        self.p.set_default_timeout(5000)
        self.p.goto(ORIGIN)
        self.p.wait_for_function("!!window.sfcT")

    def test_conditions_in_log(self):
        p = self.p
        p.evaluate("""async () => {
            await sfcT.DB.put({id:'report', t:new Date().toISOString(), obs:true,
                species:'Conditions only', count:0, notes:'Glassy', lat:null, lon:null});
            await sfcT.loadCatches();
        }""")
        p.locator("#tiles [data-go=log]").click()
        p.locator("#hlog").wait_for()
        self.assertFalse(p.locator("#hlogEmpty").is_visible(), p.inner_text("#hlogEmpty h2"))
        self.assertIn("Conditions only", p.inner_text("#hlogList"))
        self.assertIn("0 fish", p.inner_text("#hlogList"))
        self.assertIn("1 entry", p.inner_text("#hlogCount"))
        p.evaluate("""async () => {
            await sfcT.DB.put({id:'catch', t:new Date().toISOString(),
                species:'Bonito', count:2, lat:null, lon:null});
            await sfcT.loadCatches();
        }""")
        self.assertIn("2 fish", p.inner_text("#hlogList"))
        self.assertIn("2 entries", p.inner_text("#hlogCount"))
        p.fill("#hlogQ", "glassy")
        p.locator("#hlogList [data-id=catch]").wait_for(state="detached")
        p.locator("#hlogList [data-id=report]").click()
        self.assertIn("Glassy", p.inner_text("#hlogDetail"))
        p.locator("#hlogDetail [data-act=back]").click()
        p.locator("#hlogTabs [data-lt=patterns]").click()
        self.assertNotIn("Conditions only", p.inner_text("#hlogPat"))
        self.assertIn("You have 2 bonito, from 1 trip", p.inner_text("#hlogPat"))

    def test_unnamed_report(self):
        self.check_fish_trips(1.028, 1.014, None, [["a"], ["b"], ["c"]])

    def test_named_report(self):
        self.check_fish_trips(1.014, 1.028, "Reef", [["a", "b"], ["c"]])

    def test_spot_label_matching_entry_id(self):
        self.check_fish_trips(1.028, 1.014, "a", [["a"], ["b"], ["c"]])

    def check_fish_trips(self, second, observation, spot, groups):
        p = self.p
        cond = dict(sst={"f": 64}, live=True, tide={"rising": True},
                    moon={"name": "Full", "lit": 100}, sun="day", past={"wind": True, "waves": True, "cur": True})
        fish = [dict(id=k, v=1, t=f"2026-12-{day}T{hour}:00:00.000Z", lat=lat,
                     lon=1.01, count=n, species="Testfish", cond=cond)
                for k, day, hour, lat, n in [("a", 11, 21, 1, 2), ("b", 11, 19, second, 2),
                                             ("c", 10, 21, 1, 1)]]
        report = dict(id="r", v=1, t="2026-12-11T23:00:00.000Z", lat=observation,
                      lon=1.01, count=0, species="Conditions only", obs=True, notes="Glassy",
                      cond=dict(cond, spot={"n": spot}) if spot else cond)

        def add(entries):
            p.evaluate("""async rows => {
                for (const row of rows) await sfcT.DB.put(row);
                await sfcT.loadCatches();
            }""", entries)

        def trips():
            return p.locator("#hlogList .hltrip").evaluate_all("""sections => sections.map(
                s => Array.from(s.querySelectorAll('[data-id]'), b => b.dataset.id))""")

        add(fish)
        p.locator("#tiles [data-go=log]").click()
        p.locator("#hlogList [data-id=a]").wait_for()
        for mixed in (False, True):
            if mixed:
                add([report])
                self.assertIn("4 entries", p.inner_text("#hlogCount"))
                p.fill("#hlogQ", spot or "glassy")
                p.locator("#hlogClear").wait_for()
                with self.subTest(view="search"):
                    self.assertEqual(trips(), [["r"]])
                p.click("#hlogClear")
            else:
                self.assertEqual(p.inner_text("#hlogCount"), f"3 catches on {len(groups)} trips")
            p.click("#hlogFilt")
            p.click("#hlogPanel [data-fk=fish] [data-fv=Testfish]")
            p.click("#hlogFilt")
            with self.subTest(mixed=mixed, view="filter"):
                self.assertEqual(trips(), groups)
                self.assertIn(f"on {len(groups)} trips", p.inner_text("#hlogCount"))
                self.assertEqual(p.locator(".hlthead span").all_inner_texts(),
                                 ["2 fish", "2 fish", "1 fish"] if len(groups) == 3 else ["4 fish", "1 fish"])
            p.click("#hlogClear")
            p.click("#hlogTabs [data-lt=patterns]")
            pattern = p.inner_text("#hlogPat")
            with self.subTest(mixed=mixed, view="patterns"):
                if mixed:
                    self.assertEqual(pattern, original)
                else:
                    original = pattern
                    self.assertIn("5 of your 5 testfish" if len(groups) == 3
                                  else "5 testfish, from 2 trips", pattern)
            p.click("#hlogTabs [data-lt=catches]")
            self.assertEqual(p.evaluate("() => sfcT.DB.all()"), fish + ([report] if mixed else []))

    def test_wind_days_after_wake(self):
        p = self.p
        p.locator("#mapTile").first.click()
        p.evaluate("""() => {
            const start = Date.parse('2026-12-11T08:00Z');
            Date.now = () => start + 3 * 864e5 + 36e5;
            sfcT.windDays(Array.from({length:25}, (_, i) => start + i * 3 * 36e5));
        }""")
        days = p.locator("#wxDays")
        days.wait_for()
        self.assertIn("Fri", days.inner_text())
        p.evaluate("""() => {
            Date.now = () => Date.parse('2027-01-04T14:00Z');
            sfcT.layers.tick();
        }""")
        self.assertIn("old forecast", p.inner_text("#wxLabel").lower())
        self.assertIn("Dec 11", days.inner_text())
        self.assertIn("Dec 12", days.inner_text())

    def test_trip_hours_on_older_phones(self):
        result = self.p.evaluate("""() => {
            const hour = 3600000, sun = {rise:6 * hour, set:17 * hour};
            const departure = 5 * hour, back = 14 * hour, now = hour;
            const legs = [{from:departure, to:back, zone:'PZZ655'}];
            const at = Array.prototype.at, hasOwn = Object.hasOwn;
            try {
                Array.prototype.at = Object.hasOwn = undefined;
                const trip = sfcT.tripWindows(sun, departure, back, now);
                const list = sfcT.planAdvisories(sun, [], false, departure, now, {...trip, legs});
                return [trip.ranges, list.routeMissing];
            } finally {
                Array.prototype.at = at;
                Object.hasOwn = hasOwn;
            }
        }""")
        self.assertEqual(result, [[[4 * 3600000, 17 * 3600000]], False])

    def test_alert_list(self):
        self.check_alert_list(False)

    def test_alert_list_on_older_phones(self):
        self.check_alert_list(True)

    def check_alert_list(self, legacy):
        results = self.p.evaluate("""async legacy => {
            const now = Date.now(), hour = 3600000;
            const iso = h => new Date(now + h * hour).toISOString();
            const properties = {id:'sample', event:'Gale Warning', geocode:{UGC:['PZZ655']},
                status:'Actual', messageType:'Alert', severity:'Severe', certainty:'Likely',
                urgency:'Expected', sent:iso(-1), onset:iso(-1), expires:iso(6), ends:iso(8)};
            const hasOwn = Object.hasOwn, fetch = window.fetch;
            const results = [];
            try {
                if (legacy) Object.hasOwn = undefined;
                for (const features of [[], [{properties}]]) {
                    window.fetch = async () => new Response(JSON.stringify({
                        type:'FeatureCollection', updated:iso(0), features
                    }));
                    await sfcT.loadAlerts();
                    const sun = {rise:now, set:now + 6 * hour};
                    const plan = sfcT.planAdvisories(sun, [], false, now, now);
                    results.push([sfcT.warnUnchecked(), plan.map(a => [a.event, a.zones])]);
                }
                return results;
            } finally {
                Object.hasOwn = hasOwn;
                window.fetch = fetch;
            }
        }""", legacy)
        self.assertEqual(results[0], [False, []])
        self.assertEqual(results[1], [False, [["Gale Warning", ["PZZ655"]]]])

    def test_return_leaves_no_daylight(self):
        result = self.p.evaluate("""() => {
            const hour = 3600000, turns = [[6 * hour, 3, true], [12 * hour, 1, false]];
            const plan = end => sfcT.planTides(turns, 6 * hour, end * hour);
            return [plan(5.5), plan(6), plan(10)];
        }""")
        for trip in result[:2]:
            self.assertEqual(trip["none"], "light", trip)
            self.assertEqual(trip["day"], [])
            self.assertIsNone(trip["best"])
        self.assertEqual(len(result[2]["day"]), 1)
        self.assertEqual(result[2]["best"]["word"], "outgoing")


if __name__ == "__main__":
    unittest.main()
