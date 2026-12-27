"""Exercise measured radar recovery with invented hourly grids and no downloads."""
import base64
import datetime as dt
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import check

NOW = dt.datetime(2026, 12, 19, 12, tzinfo=dt.timezone.utc)
CROPS = {"2 km": (80, 68, 32.4076, -118.69979, .01798, .0208218),
         "6 km": (78, 79, 30.30394, -120.615395, .05394, .0624653)}


def stamp(age):
    return (NOW - dt.timedelta(hours=age)).strftime("%Y-%m-%dT%H:00Z")


def component(grid, count, value=0):
    cells = bytes([value & 255]) * count + bytes([128]) * (grid["nx"] * grid["ny"] - count)
    return "i8:" + base64.b64encode(cells).decode("ascii")


def radar(name, age, count=1100):
    nx, ny, lat, lon, dy, dx = CROPS[name]
    g = dict(name=name, nx=nx, ny=ny, lat0=lat, lon0=lon, dlat=dy, dlon=dx,
             nowStart=stamp(age + 2), nowEnd=stamp(age), nowHours=3, cellsNow=count,
             dayStart=stamp(age + 24), dayEnd=stamp(age), dayHours=25, cellsDay=1100)
    g["nu"] = g["nv"] = component(g, count)
    g["du"] = g["dv"] = component(g, g["cellsDay"])
    return g


class MeasuredRadar(unittest.TestCase):
    def setUp(self):
        clock = patch.object(check, "NOW", NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.near = radar("2 km", 2)
        self.current = {"grids": [self.near, radar("6 km", 14)]}
        self.old = radar("6 km", 16)

    def recover(self, old):
        # The last publication may itself have carried just one working feed.
        return check.recover_radar(self.current, {"grids": [old]})

    def test_one_previous_feed_supplies_the_missing_hour(self):
        old = dict(self.old, reused=True, keptNewer=True, freshEnd=stamp(17))
        self.assertEqual(self.recover(old), {"grids": [self.near, dict(self.old, reused=True)]})

    def test_signed_speed_at_the_limit(self):
        self.old["nu"] = component(self.old, self.old["cellsNow"], -127)
        self.assertEqual(self.recover(self.old), {"grids": [self.near, dict(self.old, reused=True)]})

    def test_crop_and_packing_of_the_previous_feed(self):
        for why, changed in (
            ("spacing drifts across the crop", {"dlon": self.old["dlon"] + .00001}),
            ("below the surface", {"depthFt": 1}),
            ("damaged vector", {"nv": self.old["nv"] + "!"}),
            ("four hours", {"nowHours": 4, "nowStart": stamp(19)}),
        ):
            with self.subTest(why=why):
                self.assertEqual(self.recover(dict(self.old, **changed)), {"grids": [self.near]})

    def test_daily_average_needs_enough_time_and_coverage(self):
        three = component(self.old, 3)
        for why, changed in (
            ("more rows than hours", {"dayStart": stamp(16 + 23)}),
            ("seventeen hours of span", {"dayStart": stamp(16 + 17), "dayHours": 18}),
            ("only three cells", {"cellsDay": 3, "du": three, "dv": three}),
        ):
            with self.subTest(why=why):
                self.assertEqual(self.recover(dict(self.old, **changed)), {"grids": [self.near]})

    def test_kept_hour_must_be_newer_than_fresh_reading(self):
        self.near.update(reused=True, keptNewer=True, freshEnd=self.near["nowEnd"])
        self.assertIsNone(self.recover(self.old))

    def test_only_a_valid_fresh_grid_can_withdraw_an_hour(self):
        # The other feed is unusable, so publication needs the whole-file fallback.
        previous = {"grids": [radar("2 km", 2), radar("6 km", 3)]}
        broken = dict(self.near, cellsNow=0)
        for status, changed in (("reused", {"reused": True}), ("damaged", {"cellsNow": 0}), ("fresh", {})):
            with self.subTest(status=status):
                current = {"grids": [broken, dict(radar("6 km", 8), **changed)]}
                result = check.reuse_currents(current, previous)
                keep = previous["grids"][:1] if status == "fresh" else previous["grids"]
                self.assertEqual(result, {"grids": [dict(g, reused=True) for g in keep]})


if __name__ == "__main__":
    unittest.main(argv=[arg for arg in sys.argv if not arg.startswith(("http://", "https://"))])
