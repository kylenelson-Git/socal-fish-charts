"""Offline checks of the storm file and warning produced by pipeline/storms.py."""
import datetime as dt
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from http.client import IncompleteRead
from unittest.mock import patch
from urllib.error import HTTPError
import urllib.request


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2027, 8, 15, 12, 0, tzinfo=tz)


PACIFIC = {"id": "ep012027", "name": "Example", "latitudeNumeric": 17.25, "longitudeNumeric": -123.5}
PREVIOUS = {"v": 1, "built": "2027-08-15T00:01Z", "src": "Fixture",
            "storms": [{"id": "cp022027", "name": "Earlier", "lat": 16, "lon": -151, "kt": 60}]}
FEED = "https://www.nhc.noaa.gov/CurrentStorms.json"
COPY = "https://example.github.io/fixture/data/storms.json"
TRACK = "https://example.invalid/synthetic.kml"
WARNING = "::warning::storms: partial"
NOW = "2027-08-15T12:00Z"
OLD = "2027-08-13T12:00Z"
REPORT = "2027-08-15T11:30:00.000Z"


def gate(data, live=False):
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "pipeline"), *sys.path]):
        import check
        with patch.object(check, "NOW", Clock.now(dt.timezone.utc)):
            return check.check_storms(data, live=live)


class StormCheck(unittest.TestCase):
    def test_complete_check_in_same_minute_keeps_seconds(self):
        with patch.object(Clock, "now", return_value=Clock(2027, 8, 15, 12, 0, 55, tzinfo=dt.timezone.utc)):
            data, _, _ = self.run_feed({"activeStorms": []})
        self.assertEqual(data["built"], "2027-08-15T12:00:55Z")

    def run_feed(self, feed, previous=PREVIOUS, *, local=None, deployed=True, blocked=False):
        calls = []

        def reply(request, timeout):
            url = request.full_url
            calls.append(url)
            if url == TRACK:
                return io.BytesIO(b'<kml xmlns="http://www.opengis.net/kml/2.2">'
                                  b'<Placemark><Point><coordinates>-120,21</coordinates></Point></Placemark>'
                                  b'<Placemark><Point><coordinates>-120,99</coordinates></Point></Placemark></kml>')
            payload = {FEED: feed, COPY: previous}[url]
            # Only a confirmed 404 represents a first deployment. A timeout is indeterminate.
            if url == COPY and payload is None:
                raise HTTPError(COPY, 404, "not deployed", {}, None)
            if isinstance(payload, Exception): raise payload
            return io.BytesIO(json.dumps(payload).encode())

        # Block network access before importing the pipeline, including its request wrapper.
        with patch.object(socket, "socket", side_effect=AssertionError("offline")) as sockets, \
             patch.object(socket, "getaddrinfo", side_effect=AssertionError("offline")) as dns, \
             patch.object(urllib.request, "urlopen", side_effect=reply), \
             patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "pipeline"), *sys.path]):
            import polite
            with patch.object(polite, "install"):  # no shared request log
                import storms
            with tempfile.TemporaryDirectory(dir=".") as folder:
                out = Path(folder) / "storms.json"
                if local is not None: out.write_text(json.dumps(local))
                before = out.read_bytes() if out.exists() else None
                log = io.StringIO()
                with patch.object(storms, "OUT", out), patch.object(sys, "argv", ["storms.py"]), \
                     patch.object(storms.os, "environ", {"GITHUB_REPOSITORY": "Example/fixture"} if deployed else {}), \
                     patch.object(storms.time, "sleep"), patch.object(dt, "datetime", Clock), redirect_stdout(log):
                    if blocked:
                        with self.assertRaises(SystemExit) as failed:
                            storms.main()
                        self.assertTrue(failed.exception.code)
                        self.assertEqual(out.read_bytes() if out.exists() else None, before)
                        self.assertIn("::warning::storms:", log.getvalue())
                        self.assertIn("retry", log.getvalue().lower())
                        # A runner continuing after the producer exits must still stop at the gate.
                        import check
                        with patch.object(check, "DATA", folder), patch.object(check, "restore_wind", return_value=None), \
                             patch.object(check, "live_copy", return_value=None), patch.object(check, "NOW", Clock.now(dt.timezone.utc)):
                            with self.assertRaises(SystemExit) as stopped:
                                check.main()
                            self.assertTrue(stopped.exception.code)
                            self.assertEqual(out.read_bytes() if out.exists() else None, before)
                            # A successful next attempt clears the block, even with history still down.
                            feed = {"activeStorms": []}
                            storms.main()
                            check.main()
                            self.assertEqual(json.loads(out.read_text())["storms"], [])
                    else:
                        storms.main()
                data = json.loads(out.read_text()) if out.exists() else None
            sockets.assert_not_called()
            dns.assert_not_called()
        return data, log.getvalue(), calls

    def partial(self, feed, previous=PREVIOUS):
        data, log, calls = self.run_feed(feed, previous)
        self.assertIsNotNone(data, log)
        self.assertIs(data.get("partial"), True, log)
        self.assertEqual(data["checked"], NOW)
        self.assertEqual(data["built"], previous["built"] if isinstance(previous, dict) else None)
        self.assertIn(WARNING, log)
        self.assertEqual(calls, ([FEED, FEED] if isinstance(feed, Exception) else [FEED]) + [COPY])
        self.assertEqual(gate(data), [])
        self.assertEqual(len({s["id"] for s in data["storms"]}), len(data["storms"]))
        return data

    def assert_fallback(self, feed):
        data = self.partial(feed)
        self.assertEqual(data["storms"], [{**PREVIOUS["storms"][0], "asOf": PREVIOUS["built"]}])

    def test_missing_or_invalid_list(self):
        for feed in ({}, {"activeStorms": None}, {"activeStorms": {}}, {"activeStorms": ""}):
            with self.subTest(feed=feed):
                self.assert_fallback(feed)

    def test_mixed_feed_keeps_old_and_adds_new_in_either_order(self):
        for bad in ({"id": "cp022027", "latitudeNumeric": 16},
                    {"id": "ep032027", "longitudeNumeric": -120}, {}, None):
            for items in ([PACIFIC, bad], [bad, PACIFIC]):
                with self.subTest(items=items):
                    data = self.partial({"activeStorms": items}, {**PREVIOUS, "built": OLD})
                    rows = {s["id"]: s for s in data["storms"]}
                    self.assertEqual(set(rows), {"cp022027", "ep012027"})
                    self.assertEqual(rows["cp022027"], {**PREVIOUS["storms"][0], "asOf": OLD})
                    self.assertEqual(rows["ep012027"]["asOf"], NOW)
                    self.assertEqual(rows["ep012027"]["lat"], 17.25)

    def test_unusable_coordinates(self):
        for fields in ({"latitudeNumeric": 91}, {"latitudeNumeric": 70}, {"longitudeNumeric": -181}, {"latitudeNumeric": True},
                       {"longitudeNumeric": "NaN"}, {"latitudeNumeric": None, "latitude": "15W"},
                       {"longitudeNumeric": None, "longitude": "121W broken"}):
            with self.subTest(fields=fields):
                self.assert_fallback({"activeStorms": [{**PACIFIC, **fields}]})

    def test_truncated_basin_is_not_an_empty_check(self):
        self.assert_fallback({"activeStorms": [{"id": "e"}]})

    def test_repeated_partial_moves_one_keeps_every_other_position_and_time(self):
        old = {**PREVIOUS["storms"][0], "updated": "2027-08-13T08:00Z", "asOf": "2027-08-13T09:00Z"}
        prior = {**PREVIOUS, "partial": True, "checked": "2027-08-14T12:00Z", "built": OLD,
                 "storms": [old, {"id":"ep012027", "lat":15, "lon":-122, "asOf": OLD}]}
        moved = {**PACIFIC, "id":" EP012027 ", "lastUpdate":REPORT}
        data = self.partial({"activeStorms":[moved, {"id":"ep012027"}]}, prior)
        rows = {s["id"]: s for s in data["storms"]}
        self.assertEqual(rows["cp022027"], old)
        self.assertEqual((rows["ep012027"]["lat"], rows["ep012027"]["lon"]), (17.25, -123.5))
        self.assertEqual(rows["ep012027"]["updated"], REPORT)
        self.assertEqual(rows["ep012027"]["asOf"], REPORT)
        self.assertEqual(self.partial(OSError("unavailable"), data)["storms"], data["storms"])

    def test_legacy_updated_beats_full_check_and_bad_neighbor_is_isolated(self):
        row = {**PREVIOUS["storms"][0], "updated":"2027-08-12T11:00Z"}
        prior = {**PREVIOUS, "built":OLD, "storms":[{}, row, None]}
        self.assertEqual(self.partial({}, prior)["storms"], [{**row, "asOf":row["updated"]}])

    def test_older_report_and_repeated_undated_position_do_not_reset_age(self):
        known = dict(PREVIOUS["storms"][0], updated=REPORT, asOf=REPORT)
        prior = dict(PREVIOUS, built=OLD, checked="2027-08-15T11:45Z", partial=True, storms=[known])
        for extra in ({"latitudeNumeric":20, "lastUpdate":OLD}, {}):
            row = dict(id=known["id"], latitudeNumeric=16, longitudeNumeric=-151)
            row.update(extra)
            d = self.partial({"activeStorms":[row], "complete":False}, prior)
            self.assertEqual(d["storms"], [known])

    def test_usable_position_survives_bad_track_point(self):
        row = dict(PACIFIC, forecastTrack={"kmzFile": TRACK})
        d, log, calls = self.run_feed({"activeStorms":[row, {}]})
        self.assertEqual(calls, [FEED, TRACK, COPY])
        self.assertIn(WARNING, log)
        self.assertEqual(gate(d), [])
        self.assertEqual(len(d["storms"]), 2)
        new = next(s for s in d["storms"] if s["id"] == PACIFIC["id"])
        self.assertEqual([p["lat"] for p in new["track"]], [21])

    def test_same_id_out_of_order_during_partial(self):
        newer = dict(PACIFIC, lastUpdate=REPORT)
        older = dict(PACIFIC, latitudeNumeric=14, lastUpdate=OLD)
        for entries in ([newer, older], [older, newer]):
            d = self.partial({"activeStorms":entries, "partial":True})
            row = next(s for s in d["storms"] if s["id"] == PACIFIC["id"])
            self.assertEqual((row["lat"], row["asOf"]), (17.25, REPORT))

    def test_no_full_check_yet(self):
        data = self.partial({"activeStorms":[{}, PACIFIC]}, None)
        self.assertIsNone(data["built"])
        self.assertEqual([s["id"] for s in data["storms"]], ["ep012027"])
        self.assertEqual(self.partial({}, data)["storms"], data["storms"])
        self.assertEqual(self.partial({}, None)["storms"], [])
        first, _, calls = self.run_feed({"activeStorms":[{}, PACIFIC]}, deployed=False)
        self.assertEqual(calls, [FEED])
        self.assertEqual(first, data)

    def test_failed_history_cannot_replace_a_with_b_alone(self):
        for previous in (OSError("copy unavailable"), IncompleteRead(b"{"), HTTPError(COPY, 503, "down", {}, None),
                         {"v":1}, {"v":1, "built":OLD, "storms":[{}]}):
            with self.subTest(previous=previous):
                self.run_feed({"activeStorms":[PACIFIC, {}]}, previous, blocked=True)
        self.run_feed({}, OSError("unavailable"), local={"v":1, "storms":[]}, blocked=True)

    def test_local_history_survives_failed_lookup_and_next_reload(self):
        a = dict(PREVIOUS["storms"][0], updated=OLD, asOf=OLD)
        local = dict(PREVIOUS, built=OLD, checked="2027-08-14T10:00Z", partial=True, storms=[a])
        for previous in (OSError("copy unavailable"), IncompleteRead(b"{"), None):
            with self.subTest(previous=previous):
                data, log, _ = self.run_feed({"activeStorms":[{}, PACIFIC]}, previous, local=local)
                self.assertEqual(data["built"], OLD)
                self.assertIn(a, data["storms"])
                self.assertEqual({s["id"] for s in data["storms"]}, {a["id"], PACIFIC["id"]})
                self.assertEqual(gate(data), [])
                self.assertEqual(self.partial({}, data)["storms"], data["storms"])

    def test_complete_nonempty_requires_history_when_deployment_is_indeterminate(self):
        self.run_feed({"activeStorms":[dict(PACIFIC, lastUpdate=OLD)]}, OSError("down"), blocked=True)
        first, _, _ = self.run_feed({"activeStorms":[PACIFIC]}, None)
        self.assertEqual([s["id"] for s in first["storms"]], [PACIFIC["id"]])
        self.assertFalse(first.get("partial"))

    def test_complete_list_keeps_newer_position_but_retires_missing_ids(self):
        a = dict(PREVIOUS["storms"][0], updated=REPORT, track=[{"lat":17,"lon":-150}])
        absent = dict(a, id="ep032027")
        earlier = dict(PACIFIC, id=" CP022027 ", lastUpdate="2027-08-15T12:15:00+01:00")
        for partial in (False, True):
            with self.subTest(partial=partial):
                prior = dict(PREVIOUS, built="2027-08-15T11:40Z", storms=[a, absent])
                if partial:
                    prior.update(partial=True, checked="2027-08-15T11:50Z", built=OLD,
                                 storms=[dict(a, asOf=REPORT), dict(absent, asOf=OLD)])
                data, log, _ = self.run_feed({"activeStorms":[earlier, PACIFIC]}, prior)
                rows = {x["id"]: x for x in data["storms"]}
                self.assertEqual(set(rows), {"cp022027", "ep012027"})
                self.assertEqual(rows["cp022027"], dict(a, asOf=REPORT))
                self.assertFalse(data.get("partial"))
                self.assertEqual(data["built"], NOW)
                self.assertEqual(gate(data), [])
                newer = dict(earlier, lastUpdate="2027-08-15T11:55Z")
                moved, _, _ = self.run_feed({"activeStorms":[newer]}, data)
                self.assertEqual([s["lat"] for s in moved["storms"]], [17.25])

    def test_complete_checks_local_asof_when_remote_is_unavailable(self):
        a = dict(PREVIOUS["storms"][0], asOf=REPORT)
        prior = dict(PREVIOUS, built=None, checked=NOW, partial=True, storms=[a])
        earlier = dict(PACIFIC, id=a["id"], lastUpdate=OLD)
        data, _, _ = self.run_feed({"activeStorms":[earlier]}, OSError("down"), local=prior)
        self.assertEqual(data["storms"], [a])
        empty, _, calls = self.run_feed({"activeStorms":[]}, OSError("down"), local=prior)
        self.assertEqual(empty["storms"], [])
        self.assertEqual(calls, [FEED])

    def test_gate_uses_attempt_age_only_for_partial(self):
        data = {**PREVIOUS, "built":OLD, "checked":NOW, "partial":True,
                "storms":[{**PREVIOUS["storms"][0], "asOf":OLD}]}
        self.assertEqual(gate(data), [])
        self.assertEqual(gate({**data, "built":None}), [])
        self.assertTrue(gate({**data, "partial":False}))
        for live in (True, False):
            for checked in (None, "unknown", "2027-08-15T08:59Z", "2027-08-16T12:00Z"):
                with self.subTest(checked=checked, live=live):
                    self.assertTrue(gate({**data, "built":NOW, "checked":checked}, live))
                    self.assertTrue(gate({**data, "checked":checked}, live))
        for bad in ({"built":"bad"}, {"storms":PREVIOUS["storms"]},
                    {"storms":[{**data["storms"][0], "lon":181}]}):
            self.assertTrue(gate({**data, **bad}))

    def test_complete_list_removes_absent_storm(self):
        data, log, calls = self.run_feed({"activeStorms":[PACIFIC]})
        self.assertEqual(calls, [FEED, COPY])
        self.assertEqual([s["id"] for s in data["storms"]], ["ep012027"])
        self.assertEqual(data["built"], NOW)
        self.assertFalse(data.get("partial"))
        self.assertEqual(gate(data), [])

    def test_empty_and_other_basin_are_successful(self):
        for items in ([], [{"id": "al032027"}]):
            with self.subTest(items=items):
                data, log, calls = self.run_feed({"activeStorms": items})
                self.assertEqual(data["storms"], [])
                self.assertEqual(data["built"], "2027-08-15T12:00Z")
                self.assertFalse(data.get("partial"))
                self.assertNotIn("::warning::", log)
                self.assertEqual(calls, [FEED])

    def test_numeric_and_text_positions(self):
        central = {"id": "cp022027", "latitude": "16.5N", "longitude": "151.5W"}
        for extra in ({}, {"longitudeNumeric": ""}):
            with self.subTest(extra=extra):
                data, log, calls = self.run_feed({"activeStorms": [PACIFIC, {**central, **extra}]})
                self.assertEqual([(s["id"], s["lat"], s["lon"]) for s in data["storms"]],
                                 [("ep012027", 17.25, -123.5), ("cp022027", 16.5, -151.5)])
                self.assertNotIn("::warning::", log)
                self.assertEqual(calls, [FEED, COPY])


if __name__ == "__main__":
    unittest.main(verbosity=2)
