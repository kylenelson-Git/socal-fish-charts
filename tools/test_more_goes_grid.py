"""Offline checks for the measured satellite temperatures used to fill cloud gaps."""
import datetime as dt
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import goes_fill as gf


class TemperatureGrid(unittest.TestCase):
    def test_utc_year_boundary(self):
        start = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc).timestamp()
        seconds = start + np.array([-0.5, 0, 86399.5, 86400])
        mask = gf.day_hours(seconds, "2027-01-01")
        np.testing.assert_array_equal(mask, [False, True, True, False])

    def test_south_and_west_neighbors_do_not_wrap(self):
        # Centers just short of the nominal spacing still map to their nearest cell.
        lat = [32.0399, 32.0199, 32.0, 31.98]
        lon = [-118.02, -118.0, -117.9801]
        c = np.arange(12.0).reshape(1, 4, 3)
        grid = gf.looks_on_grid(c, np.full_like(c, 5), lat, lon, 32, -118,
                                0.02, 3, 3, lambda t: 32 + 1.8 * t)
        np.testing.assert_allclose(grid, [[[44.6, 46.4, np.nan],
                                           [39.2, 41.0, np.nan],
                                           [33.8, 35.6, np.nan]]])

    def test_quality_codes_and_missing_values(self):
        c = np.array([[[20., 21., 22., -50., -327.68, np.inf, -np.inf, np.nan, 0.]]])
        flags = np.array([[[5, 4, 6, 5, 5, 5, 5, 5, 5]]])

        def fahrenheit(values):
            self.assertTrue(np.isfinite(values).all(), "Nonfinite input to conversion")
            self.assertTrue((values > -50).all(), "Fill value reached conversion")
            return 32 + 1.8 * values

        grid = gf.looks_on_grid(c, flags, [32], -118 + np.arange(9) * 0.02,
                                32, -118, 0.02, 1, 9, fahrenheit)
        np.testing.assert_array_equal(grid, [[[68.] + [np.nan] * 7 + [32.]]])

    def test_exactly_200_shared_pixels_and_an_outlier(self):
        polar = np.full((10, 20), 68.0)
        looks = np.full((2, 10, 20), 66.0)
        looks[0, 0, 0] = 73
        looks[1] = 70
        result, offsets = gf.hourly_composite(looks, polar)
        self.assertEqual(offsets, [2, -2])
        expected = polar.copy()
        expected[0, 0] = 71.5
        np.testing.assert_array_equal(result, expected)

    def test_199_shared_pixels_and_one_invalid_pixel(self):
        for bad in ("hour", "polar"):
            with self.subTest(bad=bad):
                polar = np.full((10, 20), 68.0)
                looks = np.full((2, 10, 20), 66.0)
                if bad == "hour":
                    looks[0, 0, 0] = np.inf
                    expected = [None, 2]
                else:
                    polar[0, 0] = np.inf
                    expected = [None, None]
                result, offsets = gf.hourly_composite(looks, polar)
                self.assertEqual(offsets, expected)
                self.assertTrue(np.isnan(result).all())

    def test_each_cloud_gap_uses_its_own_count_of_matched_hours(self):
        polar = np.full((10, 21), 68.0)
        polar[:, -1] = np.nan
        looks = np.stack([np.full_like(polar, t) for t in (66, 70, 68)])
        looks[:, :, -1] = np.nan
        looks[0, :3, -1] = [70, 70, 70]
        looks[1, :2, -1] = [76, 76]
        looks[2, 0, -1] = 70
        result, offsets = gf.hourly_composite(looks, polar)
        self.assertEqual(offsets, [2, -2, 0])
        np.testing.assert_array_equal(result[:, -1], [72., 73.] + [np.nan] * 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
