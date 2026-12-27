"""Offline checks for the two measured radar maps using invented hourly vectors."""
import base64
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import currents


def radar(hours, present=lambda h, cell: True):
    start = pd.Timestamp("2027-01-01T00:00Z")
    rows = []
    for h in hours:
        stamp = (start + pd.Timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for cell in range(16):
            j, i = divmod(cell, 4)
            # Different signs and slopes reveal swapped axes, components and averaging windows.
            u, v = (h + cell + 0.75) / 100, -(h + 2 * cell + 0.75) / 100
            if not present(h, cell):
                u = v = np.nan
            rows.append((stamp, 32 + j * 0.05, -119 + i * 0.05, u, v))
    frame = pd.DataFrame(rows[::-1], columns=["time", "latitude", "longitude", "water_u", "water_v"])
    with redirect_stdout(io.StringIO()):
        return currents.grid("synthetic", frame)


def values(grid, key):
    kind, encoded = grid[key].split(":", 1)
    if kind != "i8":
        raise AssertionError(kind)
    return np.frombuffer(base64.b64decode(encoded, validate=True), dtype=np.int8)


class MeasuredGrid(unittest.TestCase):
    def test_direction_rounding_and_cell_order(self):
        g = radar(range(25))
        cells = np.arange(16)
        self.assertEqual((g["nowStart"], g["nowEnd"], g["nowHours"]),
                         ("2027-01-01T22:00Z", "2027-01-02T00:00Z", 3))
        np.testing.assert_array_equal(values(g, "nu"), 24 + cells)
        np.testing.assert_array_equal(values(g, "nv"), -(24 + 2 * cells))
        np.testing.assert_array_equal(values(g, "du"), 13 + cells)
        np.testing.assert_array_equal(values(g, "dv"), -(13 + 2 * cells))

    def test_an_absent_hour_stops_the_now_window(self):
        g = radar([20, 21, 23, 24])
        self.assertEqual((g["nowStart"], g["nowHours"]), ("2027-01-01T23:00Z", 2))
        self.assertEqual(g["cellsDay"], 0)
        for key in ("du", "dv"):
            np.testing.assert_array_equal(values(g, key), np.full(16, -128))

    def test_now_needs_two_of_three_readings_in_each_cell(self):
        g = radar([22, 23, 24], lambda h, c: h == 24 or c >= 2 or (c == 1 and h == 23))
        self.assertEqual(g["cellsNow"], 15)
        self.assertEqual(values(g, "nu")[:2].tolist(), [-128, 25])
        self.assertEqual(values(g, "nv")[:2].tolist(), [-128, -26])

    def test_quarter_coverage_does_not_advance_the_timestamp(self):
        for cells, end in [(4, "2027-01-01T23:00Z"), (5, "2027-01-02T00:00Z")]:
            with self.subTest(cells=cells):
                g = radar([23, 24], lambda h, c: h == 23 or c < cells)
                self.assertEqual(g["nowEnd"], end)

    def test_minimum_drift_map(self):
        g = radar([*range(11), 18], lambda h, c: c < 4)
        self.assertEqual((g["cellsDay"], g["dayHours"]), (4, 12))
        for key in ("du", "dv"):
            np.testing.assert_array_equal(values(g, key) != -128, np.arange(16) < 4)

    def test_two_thirds_of_25_rounds_up(self):
        # Both cells span a whole day, but only the second has 17 readings.
        g = radar(range(25), lambda h, c: c >= 2 or h < 15 + c or h == 24)
        for key in ("du", "dv"):
            np.testing.assert_array_equal(values(g, key) != -128, np.arange(16) > 0)

    def test_speed_limit_uses_both_components(self):
        u, v = np.zeros((2, 3, 3)), np.zeros((2, 3, 3))
        u[0] = 1.2
        u[1], v[1] = 0.86, -0.86
        _, _, good, fast, _ = currents.clean(u, v)
        self.assertTrue(good[0].all())
        self.assertTrue(fast[1].all())
        self.assertFalse(good[1].any())

    def test_deviation_at_four_neighbors(self):
        u = np.full((3, 3, 3), np.nan)
        u[:, 0, 1] = u[:, 1, 0] = u[:, 1, 2] = 0
        u[:2, 2, 1] = 0
        u[:, 1, 1] = [0.40, 0.41, 0.41]
        _, _, good, _, wild = currents.clean(u, np.where(np.isfinite(u), 0.0, np.nan))
        self.assertEqual(wild[:, 1, 1].tolist(), [False, True, False])
        self.assertEqual(good[:, 1, 1].tolist(), [True, False, True])


if __name__ == "__main__":
    unittest.main(verbosity=2)
