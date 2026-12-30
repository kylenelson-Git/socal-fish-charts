"""Hourly radar record to readings map, using synthetic replies only."""
import base64
import datetime as dt
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import unquote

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


def dap2(*fields):
    header, body = [], bytearray()
    for name, values in fields:
        kind, wire = {"float32": ("Float32", ">f4"), "float64": ("Float64", ">f8"),
                      "int32": ("Int32", ">i4")}[values.dtype.name]
        dims = (name,) if values.ndim == 1 else ("time", "lat", "lon")
        shape = "".join(f"[{dim} = {size}]" for dim, size in zip(dims, values.shape))
        header.append(f"{kind} {name}{shape};")
        body.extend(struct.pack(">II", values.size, values.size))
        body.extend(values.astype(wire).tobytes())
    return ("Dataset {\n" + "\n".join(header) + "\n} fixture;\nData:\n").encode() + body


def currents_cell(packed, y, x):
    return int(np.frombuffer(base64.b64decode(packed.split(":", 1)[1]), "i1").reshape(NY, NX)[y, x])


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

    def seed(self, end, exact=False):
        u = np.full((25, NX * NY), 36, "i1")
        full = dict(map_hours=np.arange(end - 24, end + 1), map_uv=np.stack((u, u * 0), 1) / 100) if exact else {}
        np.savez_compressed(self.cache, h0=end - 24, lat=LAT, lon=LON, u=u, v=u * 0, **full)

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

    def test_binary_time_precision(self):
        end, now = 500007, 500012
        original = json.loads(self.original)
        original["built"] = stamp(now)
        old = original["grids"][0]
        for field, age in (("nowStart", 10), ("nowEnd", 8), ("dayStart", 32), ("dayEnd", 8)):
            old[field] = stamp(now - age)
        original = json.dumps(original).encode()
        tail = np.arange(end - 2, end + 1)
        # At this epoch Float32 rounds these three exact hours up by 48, 32 and 16 seconds.
        for hours in (tail, np.r_[np.arange(end - 31, end - 9), tail]):
            for dtype, offsets in (("float32", [48, 32, 16]), ("float64", [48, 32, 16]),
                                   ("int32", [48, 32, 16]), ("float64", [0, 0, 0]), ("int32", [0, 0, 0])):
                with self.subTest(rows=len(hours), dtype=dtype, offsets=offsets):
                    self.path.write_bytes(original)
                    self.seed(end, exact=True)
                    seconds = hours * fc.H
                    seconds[-3:] += offsets
                    seconds = seconds.astype(dtype)
                    np.testing.assert_array_equal(seconds[-3:].astype("int64") - tail * fc.H, offsets)
                    u = np.broadcast_to(np.array([200, 440, 710], "int32")[:, None, None], (3, NY, NX))
                    v = np.zeros_like(u)
                    axes = (("lat", LAT), ("lon", LON))

                    def get(url, *_):
                        if url.endswith(".das"):
                            return b"\n u {\n Float64 scale_factor 0.001;\n Int32 _FillValue -32768;\n }"
                        if url.endswith("?lat,lon,time"):
                            return dap2(*axes, ("time", seconds))
                        spans = re.findall(r"\[(\d+):1:(\d+)\]", unquote(url))
                        self.assertEqual(spans[:3], [(str(len(hours) - 3), str(len(hours) - 1)),
                                                     ("0", str(NY - 1)), ("0", str(NX - 1))])
                        self.assertEqual(spans[:3], spans[3:])
                        selected = (("time", seconds[-3:]), *axes)
                        return dap2(("u", u), *selected, ("v", v), *selected)

                    with patch.object(check, "NOW", dt.datetime.fromtimestamp(now * fc.H + 52, dt.timezone.utc)), \
                         patch.object(fc.time, "time", return_value=now * fc.H + 45), patch.object(fc, "get", side_effect=get) as mocked:
                        _, _, _, east, north = fc.record(DS, LA, LO, now)
                        self.assertEqual(mocked.call_count, 3)
                        np.testing.assert_allclose(east[-3:, 0], [20, 44, 71])
                        np.testing.assert_array_equal(north[-3:, 0], 0)
                        with np.load(self.cache) as z:
                            np.testing.assert_array_equal(z["u"][-3:, 0], [20, 44, 71])
                            marked = z.get("got", np.array([])).tolist()
                        past.freshen(now)
                        data = json.loads(self.path.read_bytes())
                        self.assertEqual(check.check_currents(data), [])
                        if any(offsets):
                            self.assertEqual((marked, self.path.read_bytes() == original), ([], True))
                        else:
                            self.assertEqual(marked, tail.tolist())
                            grid = data["grids"][0]
                            self.assertEqual((grid["nowStart"], grid["nowEnd"], grid["nowHours"]),
                                             (stamp(end - 2), stamp(end), 3))
                            self.assertEqual(grid["nu"], currents.pack(np.full((NY, NX), .45)))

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

    def test_rounded_hours(self):
        """Older hours known only to the nearest cm/s: 120.4 rounds to 120, under the limit, and gives a cell its 17th hour of 25."""
        self.u[:8, 4, 9] = -32768
        self.u[8, :, 6:] = 1204
        cm = np.where(self.u == -32768, -128, np.rint(self.u / 10)).astype("i1").reshape(25, -1)
        np.savez_compressed(self.cache, h0=END - 24, lat=LAT, lon=LON, u=cm, v=cm * 0)
        self.save(warm=True)
        self.unchanged()
        self.seed(END - 24)
        self.save()   # every hour read in full: the map a download would have made, that cell blank
        self.assertEqual(self.read(), self.direct())
        self.assertEqual(currents_cell(self.read()["du"], 4, 9), -128)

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
    unittest.main(argv=[a for a in sys.argv if not a.startswith(('http://', 'https://'))])   # (the runner passes the page's address)
