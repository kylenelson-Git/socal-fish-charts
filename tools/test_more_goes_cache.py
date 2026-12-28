"""Offline checks for the hourly satellite cache. Each case has its own invented files."""
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import goes

NOW = dt.datetime(2027, 1, 2, 6, 17, tzinfo=dt.timezone.utc)
LAST, FIRST, TODAY = "2026-12-31", "2027-01-01", "2027-01-02"


class Cache(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.status = self.root / "goes_status.json"
        self.calls = []

    def local(self, url, path, timeout):
        self.calls.append((url, Path(path).name, timeout))
        Path(path).write_bytes(b"invented")
        return True, 19

    def get(self, *days, getter=None, **opts):
        times = "".join(day + "T04:00:00Z,0\n" for day in days)
        (self.root / "m_l3s.csv").write_text("time,value\nUTC,units\n" + times)
        with patch.dict(os.environ, {"SFC_GOES": "1"}), contextlib.redirect_stdout(io.StringIO()):
            return goes.fetch_days(now=NOW, folder=str(self.root), getter=getter or self.local, **opts)

    def test_new_year_and_distinct_days(self):
        cutoff = NOW.replace(minute=0)
        self.assertTrue(goes.final(FIRST, cutoff))
        self.assertFalse(goes.final(FIRST, cutoff - dt.timedelta(microseconds=1)))
        result = self.get(TODAY, FIRST, TODAY, LAST)
        self.assertEqual(result["days"], [LAST, FIRST, TODAY])
        self.assertEqual(result["got"], [[day, 19] for day in [LAST, FIRST, TODAY]])
        for (url, name, timeout), day in zip(self.calls, [LAST, FIRST, TODAY]):
            self.assertIn(day + "T00:00:00Z", url)
            self.assertIn(day + "T23:00:00Z", url)
            self.assertEqual(name, "goes_" + day + ".nc")
            self.assertEqual(timeout, 60)
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(json.loads(self.status.read_text()), {
            day: {"final": day != TODAY, "hours": 19, "got": "2027-01-02T06:17Z"}
            for day in [LAST, FIRST, TODAY]
        })

    def test_per_file_and_total_time(self):
        # Four seconds pass, then another second. Exactly 15 seconds still allows one file.
        with patch.object(goes, "time") as clock:
            clock.time.side_effect = [100, 100, 104, 105]
            result = self.get(LAST, FIRST, TODAY, budget=19)
        self.assertEqual([c[2] for c in self.calls], [19, 15])
        self.assertEqual(result["failed"], [[TODAY, "skipped: time budget used up"]])

    def test_final_needs_a_file_and_partial_is_tried_again(self):
        older = "2026-12-29"
        self.status.write_text(json.dumps({
            LAST: {"final": True, "hours": 20},
            FIRST: {"final": False, "hours": 18},
            older: {"final": True, "hours": 24},
        }))
        for day in (FIRST, older):
            (self.root / f"goes_{day}.nc").write_bytes(b"saved")
        result = self.get(LAST, FIRST, older)
        self.assertEqual(result["kept"], [older])
        self.assertEqual(result["got"], [[LAST, 19], [FIRST, 19]])
        self.assertEqual((self.root / f"goes_{older}.nc").read_bytes(), b"saved")

    def test_failed_replacement_preserves_the_last_readable_copy(self):
        def interrupted(url, path, timeout):
            Path(path + ".part").write_bytes(b"unfinished")
            raise OSError("interrupted")

        self.get(TODAY)
        saved = json.loads(self.status.read_text())
        result = self.get(TODAY, getter=interrupted)
        self.assertEqual(result["failed"], [[TODAY, "error: interrupted"]])
        self.assertTrue((self.root / f"goes_{TODAY}.nc").exists())
        self.assertEqual((self.root / f"goes_{TODAY}.nc").read_bytes(), b"invented")
        self.assertFalse((self.root / f"goes_{TODAY}.nc.part").exists())
        self.assertEqual(json.loads(self.status.read_text()), saved)

    def test_unavailable_source_still_cleans_up_expired_files(self):
        keep, old = "2026-12-25", "2026-12-24"
        self.status.write_text(json.dumps({d: {"final": True} for d in (keep, old)}))
        for name in [f"goes_{keep}.nc", f"goes_{old}.nc", f"goes_{TODAY}.nc.part", "other.nc.part"]:
            (self.root / name).touch()
        result = self.get(TODAY, dead={"coastwatch.pfeg.noaa.gov"})
        self.assertEqual(self.calls, [])
        self.assertEqual([r[0] for r in result["failed"]], [TODAY])
        self.assertEqual(set(json.loads(self.status.read_text())), {keep})
        self.assertEqual({p.name for p in self.root.iterdir()}, {
            "goes_status.json", "m_l3s.csv", "other.nc.part", f"goes_{keep}.nc"
        })


if __name__ == "__main__":
    unittest.main()
