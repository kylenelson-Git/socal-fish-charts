"""Hourly radar record to readings map, using synthetic replies only."""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import check, currents, forecast_currents as fc, past_currents as past

NOW = 490004
END = NOW - 3
NAME, DS, LA, LO = fc.GRIDS[0]
NX, NY, Y, X, DY, DX = check.RADAR_CROPS[NAME]
LAT, LON = Y + DY * np.arange(NY), X + DX * np.arange(NX)


def stamp(hour):
    return dt.datetime.fromtimestamp(hour * fc.H, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


class Radar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.path = root / "currents.json"
        self.cache = root / f"hfr_{DS}.npz"
        self.enterContext(patch.dict(os.environ, SFC_NDBC_ONLY="1"))
        self.enterContext(patch.multiple(fc, IN=tmp.name, OUT=str(root / "curfc.json"), SERVERS=[], SKIP=[]))
        self.enterContext(patch.multiple(past, IN=tmp.name, OUT=str(root / "pastcur.json")))
        self.enterContext(patch.object(currents, "OUT", str(self.path)))
        self.enterContext(patch.object(check, "NOW", dt.datetime.fromtimestamp(NOW * fc.H + 52, dt.timezone.utc)))
        self.enterContext(patch.object(fc.time, "time", return_value=NOW * fc.H + 45))
        self.seconds = np.arange(END - 24, END + 1) * fc.H
        self.u = np.full((25, NY, NX), -300, "i4")
        self.v = np.zeros_like(self.u)
        old = dict(self.direct(), reused=True, nowStart=stamp(NOW - 10), nowEnd=stamp(NOW - 8),
                   dayStart=stamp(NOW - 32), dayEnd=stamp(NOW - 8))
        self.original = json.dumps(dict(v=1, built=stamp(NOW), grids=[old])).encode()
        self.path.write_bytes(self.original)
        self.assertEqual(check.check_currents(json.loads(self.original)), [])
        self.seed(END - 24)

    def seed(self, end):
        u = np.full((25, NX * NY), 36, "i1")
        np.savez_compressed(self.cache, h0=end - 24, lat=LAT, lon=LON, u=u, v=u * 0)

    def direct(self):
        data = {"u.u": self.u.ravel(), "v.v": self.v.ravel(), "u.time": self.seconds, "u.lat": LAT, "u.lon": LON}
        with patch.object(currents, "fetch", return_value=""), patch.object(currents, "dap", return_value=data):
            rows = currents.ndbc_get("test", 25, LA, LO, (LAT, LON, self.seconds, .001, -32768))
        return dict(currents.grid(NAME, rows), src="dods.ndbc.noaa.gov")

    def save(self, *, warm=False, omit=None):
        take = self.seconds != omit
        if warm: take[:-6] = False
        axes = dict(lat=LAT, lon=LON, time=self.seconds[take])
        reply = dict(axes, u=self.u[take].ravel(), v=self.v[take].ravel())
        with patch.object(fc, "ndbc_axes", return_value=(LAT, LON, axes["time"] // fc.H, .001, -32768, axes["time"])), \
             patch.object(fc, "get", return_value=b""), patch.object(fc, "dods", return_value=reply):
            return fc.record(DS, LA, LO, NOW)

    def read(self):
        past.freshen(NOW)
        data = json.loads(self.path.read_bytes())
        self.assertEqual(check.check_currents(data), [])
        return data["grids"][0]

    def unchanged(self):
        self.read()
        self.assertTrue(self.path.read_bytes() == self.original, "expected original map bytes")

    def test_time_axis(self):
        self.seconds[-1] += 1800
        self.u[-1] = 640
        _, _, _, u, _ = self.save()
        self.assertAlmostEqual(u[-1, 0], 64, places=4)
        self.unchanged()

    def test_speed(self):
        self.u[-1] = 1204
        _, _, _, u, _ = self.save()
        self.assertAlmostEqual(u[-1, 0], 120.4, places=4)
        with np.load(self.cache) as z:
            self.assertEqual(z["u"][-1, 0], 120)
        expected = self.direct()
        got = self.read()
        self.assertEqual(got["qc"], expected["qc"])
        self.assertEqual(got, expected)

    def test_neighbors(self):
        self.v[-1, 4, 5] = 404
        self.save()
        expected = self.direct()
        got = self.read()
        self.assertEqual(got["qc"], expected["qc"])
        self.assertEqual(got, expected)

    def test_same_minute(self):
        self.save()
        self.assertEqual(self.read(), self.direct())

    def test_attempt(self):
        with patch.dict(os.environ, GITHUB_RUN_ID="7", GITHUB_RUN_ATTEMPT="1"):
            self.save()
            os.environ["GITHUB_RUN_ATTEMPT"] = "2"
            self.unchanged()

    def test_record_formats(self):
        self.save()
        with np.load(self.cache) as z:
            saved = dict(z)
        for key in ("map_run", "map_hours", "map_uv", "at", "got"):
            with self.subTest(missing=key):
                np.savez_compressed(self.cache, **{k: v for k, v in saved.items() if k != key})
                self.unchanged()
        legacy = {k: v for k, v in saved.items() if not k.startswith("map_")}
        np.savez_compressed(self.cache, **legacy)
        self.unchanged()
        self.assertEqual(past.record(DS)[3][-1, 0, 0], -30)

    def test_day(self):
        self.u[4] = 1204
        self.save()
        self.save(warm=True)
        self.assertEqual(self.read(), self.direct())

    def test_next_map(self):
        self.save()
        self.path.write_bytes(self.original)
        os.utime(self.path, (NOW * fc.H + 48,) * 2)
        before = self.cache.read_bytes()
        with patch.object(fc, "get", side_effect=TimeoutError), patch.object(np, "savez_compressed", side_effect=OSError):
            with self.assertRaises(OSError):
                fc.record(DS, LA, LO, NOW)
        self.assertTrue(self.cache.read_bytes() == before)
        self.unchanged()

    def test_first_hour(self):
        self.seed(END)
        self.save(warm=True, omit=(END - 2) * fc.H)
        with np.load(self.cache) as z:
            self.assertEqual(z["u"][-3:, 0].tolist(), [36, -30, -30])
            self.assertEqual(z["got"][-3:].tolist(), [END - 3, END - 1, END])
        self.unchanged()


if __name__ == "__main__":
    unittest.main()
