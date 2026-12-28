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
from unittest.mock import patch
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
WARNING = "::warning::storms: NHC feed unavailable"


class StormCheck(unittest.TestCase):
    def run_feed(self, feed, previous=PREVIOUS):
        calls = []

        def reply(request, timeout):
            url = request.full_url
            calls.append(url)
            payload = {FEED: feed, COPY: previous}[url]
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
                log = io.StringIO()
                with patch.object(storms, "OUT", out), patch.object(sys, "argv", ["storms.py"]), \
                     patch.object(storms.os, "environ", {"GITHUB_REPOSITORY": "Example/fixture"}), \
                     patch.object(dt, "datetime", Clock), redirect_stdout(log):
                    storms.main()
                data = json.loads(out.read_text()) if out.exists() else None
            sockets.assert_not_called()
            dns.assert_not_called()
        return data, log.getvalue(), calls

    def assert_fallback(self, feed):
        data, log, calls = self.run_feed(feed)
        self.assertEqual(data, PREVIOUS, log)
        self.assertIn(WARNING, log)
        self.assertIn("kept the live site's copy", log)
        self.assertEqual(calls, [FEED, COPY])

    def test_missing_or_invalid_list(self):
        for feed in ({}, {"activeStorms": None}, {"activeStorms": {}}, {"activeStorms": ""}):
            with self.subTest(feed=feed):
                self.assert_fallback(feed)

    def test_incomplete_storm_does_not_publish_a_partial_list(self):
        for bad in ({"id": "cp022027", "latitudeNumeric": 16},
                    {"id": "ep032027", "longitudeNumeric": -120}, {}):
            with self.subTest(bad=bad):
                self.assert_fallback({"activeStorms": [PACIFIC, bad]})

    def test_unusable_coordinates(self):
        for fields in ({"latitudeNumeric": 91}, {"longitudeNumeric": -181}, {"latitudeNumeric": True},
                       {"longitudeNumeric": "NaN"}, {"latitudeNumeric": None, "latitude": "15W"},
                       {"longitudeNumeric": None, "longitude": "121W broken"}):
            with self.subTest(fields=fields):
                self.assert_fallback({"activeStorms": [{**PACIFIC, **fields}]})

    def test_truncated_basin_is_not_an_empty_check(self):
        self.assert_fallback({"activeStorms": [{"id": "e"}]})

    def test_expired_copy_is_not_republished(self):
        data, log, calls = self.run_feed({}, {**PREVIOUS, "built": "2027-08-15T00:00Z"})
        self.assertIsNone(data)
        self.assertIn(WARNING, log)
        self.assertNotIn("kept the live site's copy", log)
        self.assertEqual(calls, [FEED, COPY])

    def test_empty_and_other_basin_are_successful(self):
        for items in ([], [{"id": "al032027"}]):
            with self.subTest(items=items):
                data, log, calls = self.run_feed({"activeStorms": items})
                self.assertEqual(data["storms"], [])
                self.assertEqual(data["built"], "2027-08-15T12:00Z")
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
                self.assertEqual(calls, [FEED])


if __name__ == "__main__":
    unittest.main(verbosity=2)
