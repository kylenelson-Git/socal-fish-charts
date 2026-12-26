"""Same-day pass timing. Run with python3 tools/test_day_pass_times.py. Synthetic arrays only."""
import base64
import contextlib
import datetime as dt
import pathlib
import sys
import tempfile
import unittest
import urllib.parse
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "pipeline"))
import day_pass as P

T = dt.datetime(2026, 12, 22, 21, 30, tzinfo=P.UTC)
HOUR = dt.timedelta(hours=1)
EPOCH = dt.datetime(1981, 1, 1, tzinfo=P.UTC)
FILL = -32768
WATER = np.flatnonzero(P.WATER)


def bands(*ends):
    """(end percentage, value) pairs in water-cell order."""
    a = np.full(P.WATER.shape, FILL, dtype="i2")
    start = 0
    for pct, value in ends:
        stop = len(WATER) * pct // 100
        a.flat[WATER[start:stop]] = value
        start = stop
    return a


class Field:
    def __init__(self, data, **attrs):
        self.data, self.attrs = np.asarray(data), attrs

    def __getitem__(self, key):
        return self.data[key]


def product(t, offsets, **attrs):
    return dict(lat=P.LAT, lon=P.LON,
                time=Field([(t - EPOCH).total_seconds()], units="seconds since 1981-01-01"),
                sea_surface_temperature=Field(np.full((1, *P.WATER.shape), 1900, "i2"),
                                              units="kelvin", scale_factor=.01, add_offset=273.15, _FillValue=FILL),
                quality_level=np.full((1, *P.WATER.shape), 5, "i1"),
                sst_dtime=Field(offsets[None], _FillValue=FILL, **{"units": "seconds", **attrs}))


def visible(result):
    raw = np.frombuffer(base64.b64decode(result["t16"][4:]), "u1")
    return raw.reshape(P.WATER.shape)[::-1] != 255


class Times(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder, self.state = tmp.name, {}
        checks = patch.object(P, "against_buoys", return_value={"a": 0, "b": 0, "c": 0})
        self.buoys = checks.start()
        self.addCleanup(checks.stop)

    def add(self, t, data):
        name = t.strftime("%Y%m%d%H%M%S") + "-STAR-L3U_GHRSST-SSTsubskin-VIIRS_N20-ACSPO_V2.80-v02.0-fv01.0"
        entry = dict(name=name, t=t, url="https://example.invalid/" + name, updated="a")
        with patch.object(P, "catalog", return_value=[entry]), \
             patch.object(P.N, "ensure_h5py"), patch.object(P.pace, "get_token"), \
             patch.object(P.pace, "download") as request, \
             patch.dict(sys.modules, h5py=unittest.mock.Mock(File=lambda *_: contextlib.nullcontext(data))):
            P.collect(self.folder, self.state, t + HOUR, {"EARTHDATA_USERNAME": "x", "EARTHDATA_PASSWORD": "x"},
                      object(), 30)
        return urllib.parse.unquote(request.call_args.args[0])

    def choose(self, now=T + HOUR, full=""):
        return P.choose(self.folder, self.state, now, [], full)

    def test_request_includes_offsets_for_same_box(self):
        url = self.add(T, product(T, bands((100, 0))))
        n = P.N
        self.assertIn(f"/sst_dtime[0:1:0][{n.I0}:1:{n.I1}][{n.J0}:1:{n.J1}]", url)

    def test_packed_offsets_relative_to_product_time_and_fill(self):
        data = product(T + dt.timedelta(seconds=60), bands((25, -60), (85, 120)), scale_factor=2, add_offset=60)
        self.add(T, data)
        p = self.choose()
        self.assertEqual((p["t"], p["seen"]), ("2026-12-22T21:36Z", 85))
        np.testing.assert_array_equal(visible(p), bands((85, 0)) == 0)

    def test_cached_cells_age_independently(self):
        self.add(T, product(T, bands((60, -61), (90, 120), (100, 180))))
        self.assertEqual(self.choose()["seen"], 100)
        p = self.choose(T + 24 * HOUR)
        self.assertIsNotNone(p)
        self.assertEqual((p["seen"], p["t"]), (40, "2026-12-22T21:32Z"))
        np.testing.assert_array_equal(visible(p), bands((60, 0), (100, 1)) == 1)
        self.assertIsNone(self.choose(T + 24 * HOUR + dt.timedelta(seconds=121)))

    def test_future_cells_wait(self):
        self.add(T, product(T, bands((15, 0), (95, 60))))
        self.assertIsNone(self.choose(T))
        self.assertEqual(self.choose()["seen"], 95)

    def test_midnight_inside_file_winter_and_summer(self):
        for month, hour in [(12, 8), (7, 7)]:
            with self.subTest(month=month):
                self.state.clear()
                t = T.replace(month=month, hour=hour, minute=0)
                self.add(t, product(t, bands((55, -1), (100, 60))))
                p = self.choose(t + HOUR)
                self.assertEqual((p["day"], p["seen"]), (f"2026-{month:02d}-22", 45))
                np.testing.assert_array_equal(visible(p), bands((55, 0), (100, 1)) == 1)

    def test_two_dates_cannot_combine_for_minimum(self):
        t = T.replace(hour=8, minute=0)
        self.add(t, product(t, bands((15, 0))))
        earlier = t - dt.timedelta(minutes=10)
        self.add(earlier, product(earlier, bands((15, FILL), (30, 0))))
        self.assertIsNone(self.choose(t + HOUR))

    def test_full_day_applies_to_observation_date(self):
        t = T.replace(hour=8, minute=0)
        self.add(t, product(t, bands((90, -10), (100, 0))))
        self.assertIsNone(self.choose(t + HOUR, "2026-12-21"))

    def test_overlap_counts_once_and_keeps_selected_time(self):
        self.add(T, product(T, bands((40, 60), (60, 240))))
        later = T + dt.timedelta(minutes=10)
        self.add(later, product(later, bands((50, FILL), (100, 30))))
        p = self.choose()
        self.assertEqual((p["seen"], p["t"]), (100, "2026-12-22T21:34Z"))

    def test_declared_offsets_must_be_present(self):
        data = product(T, bands((100, 0)))
        data["sea_surface_temperature"].attrs["coordinates"] = "time lat lon sst_dtime"
        del data["sst_dtime"]
        self.add(T, data)
        self.assertIsNone(self.choose())

    def test_invalid_offsets(self):
        for data in [product(T, bands((100, 0)), units="hours"), product(T, np.zeros((3, 2))),
                     product(T, np.full(P.WATER.shape, np.nan))]:
            self.state.clear()
            self.add(T, data)
            self.assertIsNone(self.choose())

    def test_buoy_checks_follow_the_remaining_cells(self):
        self.add(T, product(T, bands((60, -120), (100, 120))))
        self.assertIsNotNone(self.choose())
        self.buoys.return_value = {}
        self.assertIsNone(self.choose(T + 24 * HOUR - dt.timedelta(minutes=1)))


if __name__ == "__main__":
    unittest.main()
