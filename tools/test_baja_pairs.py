"""Offline, synthetic Baja current vectors. Run with python -B tools/test_baja_pairs.py."""
import base64
import datetime as dt
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import check

# The current calculations need neither plotting nor the request logger.
with patch("polite.install"), patch.dict(sys.modules, {"matplotlib": Mock(), "matplotlib.pyplot": Mock()}):
    import baja

NOW = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
H0 = int(NOW.timestamp() // 3600)


def pack(a):
    return "i8:" + base64.b64encode(np.asarray(a, dtype=np.int8).tobytes()).decode()


def model():
    hours = H0 + np.arange(-12, 85, 3)
    shape = (len(hours), 4, 4)
    return hours, np.arange(4.), np.arange(4.), np.full(shape, 12.), np.full(shape, -8.)


def build(data):
    with patch.object(baja, "hycom", return_value=data), patch.object(baja, "score_vs_radar", return_value=None):
        c = baja.currents_part(NOW)
    return tuple(np.frombuffer(base64.b64decode(c[k][3:]), np.int8).reshape(c["n"], c["ny"], c["nx"]) for k in "uv")


class BajaPairs(unittest.TestCase):
    def test_source_rejects_broadcastable_component_shapes(self):
        # A single row or time slice must not supply the partner for the whole grid.
        for key, shape in (("water_u", (2, 1, 3)), ("water_v", (1, 2, 3))):
            with self.subTest(component=key, shape=shape):
                d = {"time": (np.array([0, 3]), {"units": "hours since 2026-01-01 00:00"}),
                     "lat": (np.arange(2.), {}), "lon": (np.arange(3.), {}),
                     "water_u": (np.full((2, 2, 3), .12), {}), "water_v": (np.full((2, 2, 3), -.08), {})}
                d[key] = np.full(shape, .1), {}
                with patch.object(baja, "get", return_value=b""), patch.object(baja, "nc", return_value=d):
                    with self.assertRaises((ValueError, RuntimeError)):
                        baja.hycom(1, 0, 0, 2, NOW, NOW + dt.timedelta(hours=3))

    def test_source_fill_range_and_zero(self):
        for depth in (True, False):
            with self.subTest(depth=depth):
                shape = (1, 1, 2, 3) if depth else (1, 2, 3)
                d = {"time": (np.array([0]), {"units": "hours since 2026-01-01 00:00"}),
                     "lat": (np.arange(2.), {}), "lon": (np.arange(3.), {})}
                for key, values in (("water_u", [-2, .2, 6, 0, .1, 0]), ("water_v", [.2, -2, .1, .1, 0, 0])):
                    d[key] = np.array(values).reshape(shape), {"_FillValue": -2.}
                with patch.object(baja, "get", return_value=b""), patch.object(baja, "nc", return_value=d):
                    *_, u, v = baja.hycom(1, 0, 0, 2, NOW, NOW)
                np.testing.assert_equal([u, v], np.array([[[[np.nan]*3, [0, 10, 0]]],
                                                          [[[np.nan]*3, [10, 0, 0]]]]))

    def test_row_pairs_cannot_join_complementary_gaps(self):
        data = model()
        u, v = data[-2:]
        u[:, 0, 0], v[:, 1, 0] = np.nan, np.nan
        u[:, 0, 1], v[:, 0, 1] = 100, np.nan
        u[:, 0, 2], v[:, 0, 2] = np.nan, 100
        u[:, :2, 3], v[:, :2, 3] = 0, 0
        a, b = build(data)
        self.assertEqual(a.shape, (13, 2, 4))
        np.testing.assert_equal(a[:, 0], np.tile([-128, 12, 12, 0], (13, 1)))
        np.testing.assert_equal(b[:, 0], np.tile([-128, -8, -8, 0], (13, 1)))

    def test_time_window_needs_60_percent_joint_weight(self):
        hours, _, _, u, v = model()
        # Each half has weight 6/8 but the common weight is only 4/8.
        u[1:3, 0, 0], v[3:5, 0, 0] = np.nan, np.nan
        # A single incomplete vector must contribute to neither mean.
        u[2, 0, 1], v[2, 0, 1] = 96, np.nan
        u[4, 0, 2], v[4, 0, 2] = np.nan, 96
        # The two end frames still count half each.
        u[:9, 0, 3], v[:9, 0, 3] = 0, 0
        u[[0, 8], 0, 3] = 80
        a, b = baja.drift(hours, u, v, H0)
        np.testing.assert_equal([a[0], b[0]], [[np.nan, 12, 12, 10], [np.nan, -8, -8, 0]])

    def test_storage_masks_either_missing_half_in_final_frame(self):
        frame = np.array([[0., 1., -1., 0.], [0., 1., -1., 0.]])
        u, v = frame.copy(), frame.copy()
        u[0, 0], v[0, 1] = np.nan, np.nan
        with patch.object(baja, "drift", side_effect=[(frame, frame)] * 12 + [(u, v)]):
            a, b = build(model())
        for component in (a, b):
            np.testing.assert_equal(component[0], frame)
            np.testing.assert_equal(component[-1, 0], [-128, -128, -1, 0])

    def test_radar_comparison_uses_paired_model_samples(self):
        data = model()
        u, v = data[-2:]
        u[4, 0, 0], v[4, 0, 0] = np.nan, 100
        radar = {"grids": [{"name": "6 km", "dayStart": "2025-12-31T12:00Z", "dayEnd": "2026-01-01T12:00Z",
                            "nx": 1, "ny": 1, "lat0": 0, "lon0": 0, "dlat": 1, "dlon": 1,
                            "du": pack([0]), "dv": pack([-10])}]}
        with patch.object(baja, "hycom", return_value=data), patch.object(baja.coastdir, "bearing", return_value=0), \
                patch.object(baja, "open", return_value=io.StringIO(json.dumps(radar))):
            score = baja.score_vs_radar(NOW)
        self.assertEqual((score["n"], score["agree"]), (1, 1.0))

    def test_gate_accepts_paired_holes_and_real_zero(self):
        u = np.zeros((13, 8), dtype=np.int8)
        u[:, 0] = -128
        v = u.copy()
        v[:, 1] = -8
        c = dict(nx=4, ny=2, n=13, h0=H0, u=pack(u), v=pack(v))
        with patch.object(check, "NOW", NOW):
            self.assertEqual(check.check_baja(dict(v=1, box=[], c=c)), [])

    def test_gate_checks_every_frame_including_fallback(self):
        for live in (False, True):
            for frame, gap in ((0, "u"), (6, "v"), (12, "u"), (12, "blank"), (6, "strong")):
                with self.subTest(live=live, frame=frame, gap=gap):
                    u = np.zeros((13, 8), dtype=np.int8)
                    v = u.copy()
                    if gap == "blank":
                        u[frame] = v[frame] = -128
                    elif gap == "strong":
                        u[frame] = 120
                    else:
                        (u if gap == "u" else v)[frame, -1] = -128
                    c = dict(nx=4, ny=2, n=13, h0=H0, u=pack(u), v=pack(v))
                    with patch.object(check, "NOW", NOW):
                        self.assertTrue(check.check_baja(dict(v=1, box=[], c=c), live=live))

    def test_reuse_and_fallback_only_keep_complete_vectors(self):
        for age in (1, 12):
            for complete in (True, False):
                with self.subTest(age=age, complete=complete):
                    self.check_copy(age, complete)

    def test_bad_new_last_frame_keeps_temps_and_only_eligible_currents(self):
        for age in (12, None, 31):
            with self.subTest(copy_hours=age):
                self.check_rebuild(age, blank_last=True)

    def test_failed_build_uses_normal_gate_current_age_limit(self):
        for age in (30, 31):
            with self.subTest(copy_hours=age):
                self.check_rebuild(age, outage=True)

    def test_valid_build_replaces_older_currents(self):
        self.check_rebuild(12)
        self.check_rebuild(33)

    def check_rebuild(self, age, blank_last=False, outage=False):
        # Both halves are synthetic. The temperatures alone must pass the real gate.
        temp = dict(nx=100, ny=100, day="2025-12-31", land=[[[i, 0], [i, 1], [i + .5, 0]] for i in range(20)],
                    temp="t15:" + base64.b64encode(bytes([80, 120]) * 5000).decode())
        old = None if age is None else dict(nx=4, ny=2, n=13, h0=H0 - age, step=6,
                                            u=pack([7] * 104), v=pack([-3] * 104))
        if old: old["qcDays"] = [{"to": "2025-12-30", "agree": .75, "n": 40}]
        data = model()
        if blank_last:
            # The last window retains 4.5/8 joint weight, the preceding one 6.5/8.
            data[-1][data[0] > H0 + 72] = np.nan
        out = io.StringIO()
        with patch.object(check, "NOW", NOW), patch.object(baja, "clock", return_value=NOW), \
                patch.object(baja, "live", return_value={"c": old} if old else None), \
                patch.object(baja, "temps_part", return_value=temp), \
                patch.object(baja, "hycom", return_value=data, side_effect=RuntimeError("gap") if outage else None) as read, \
                patch.object(baja, "score_vs_radar", return_value=None), \
                patch.object(baja, "timed", side_effect=lambda fn, secs: fn()), \
                patch.object(baja, "open", return_value=out), patch.object(baja, "os") as os_mock:
            os_mock.environ = {}
            os_mock.path.getsize.return_value = 0
            self.assertEqual(check.check_baja(dict(v=1, box=[], t=temp)), [])
            if old:
                self.assertEqual(check.baja_frame_errors(old), [])
                self.assertEqual(check.check_baja(dict(v=1, box=[], c=old), live=True), [])
                self.assertEqual(bool(check.check_baja(dict(v=1, box=[], c=old))), age > 30)
            baja.main()
            read.assert_called_once()
            result = json.loads(out.getvalue())
            self.assertEqual(result["t"], temp)
            self.assertEqual(check.check_baja(result), [], "the build must pass the normal publish gate")
            current = result.get("c")
            if not (blank_last or outage):
                self.assertEqual((current["h0"], current["n"]), (H0, 13))
                self.assertEqual(current["qcDays"], old["qcDays"])
            elif age is not None and age <= 30:
                self.assertEqual(current, old)
            else:
                self.assertNotIn("c", result.keys(), "ineligible currents must not cost the temperature map")

    def test_damaged_copy_does_not_drop_temperatures(self):
        for bad in (["damaged"], {"h0": None}, {"h0": "unknown"}):
            with self.subTest(bad=bad):
                self.check_copy(1, False, bad)

    def check_copy(self, age, complete, damaged=None):
        u = np.zeros((5, 8), dtype=np.int8)
        v = u.copy()
        v[-1, -1] = -128
        if complete: u[-1, -1] = -128
        c = dict(nx=4, ny=2, n=5, h0=H0 - age, u=pack(u), v=pack(v))
        if damaged is not None: c = damaged
        out = io.StringIO()
        with patch.object(baja, "live", return_value={"c": c}), \
                patch.object(baja, "temps_part", return_value={"synthetic": True}), \
                patch.object(baja, "currents_part", side_effect=RuntimeError("synthetic gap")) as rebuild, \
                patch.object(baja, "timed", side_effect=lambda fn, secs: fn()), \
                patch.object(baja, "open", return_value=out), patch.object(baja, "os") as os_mock, \
                patch.object(baja, "dt", wraps=dt) as clock:
            clock.datetime.now.return_value = NOW
            os_mock.environ = {}
            os_mock.path.getsize.return_value = 0
            baja.main()
        result = json.loads(out.getvalue())
        self.assertEqual(result["t"], {"synthetic": True})
        if complete:
            self.assertEqual(result["c"], c)
        else:
            self.assertNotIn("c", result)
        self.assertEqual(rebuild.call_count, 0 if complete and age < 6 else 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
