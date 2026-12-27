"""Offline checks for joining Sentinel-3 water color across the two sector grids."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import s3join


A, B = "S3A", "S3B"
EARLY = pd.Timestamp("2026-12-03 23:59")
LATE = pd.Timestamp("2026-12-04 00:01")
SAME_DAY = pd.Timestamp("2026-12-04 00:17")


def grid(*rows):
    return pd.DataFrame(rows, columns=["sat", "t", "latitude", "longitude", "c"])


class SectorJoin(unittest.TestCase):
    def assert_grid(self, actual, *expected):
        # Keep duplicate rows visible and compare cloud cells independently of row order.
        def cells(frame):
            for sat, t, lat, lon, c in frame[["sat", "t", "latitude", "longitude", "c"]].itertuples(index=False):
                yield sat, t, lat, lon, None if pd.isna(c) else c

        self.assertCountEqual(cells(actual), cells(grid(*expected)))

    def test_same_pixel_with_roundoff_keeps_di(self):
        point = (A, LATE, 33.0, -120.0, 0.25)
        for lat, lon in [(33.000001, -120.0), (33.0, -120.000001)]:
            with self.subTest(lat=lat, lon=lon):
                ci = grid((A, SAME_DAY, lat, lon, 1.0))
                self.assert_grid(s3join.join_ci(grid(point), ci), point)

    def test_neighbors_remain_distinct_and_take_di_time(self):
        point = (A, LATE, 33.0, -120.0, 0.25)
        ci = grid((A, SAME_DAY, 33.02, -120.0, 0.3), (A, SAME_DAY, 33.0, -120.02, 0.5))
        self.assert_grid(s3join.join_ci(grid(point), ci), point,
                         (A, LATE, 33.02, -120.0, 0.3), (A, LATE, 33.0, -120.02, 0.5))

    def test_other_satellite_and_previous_day_keep_their_own_pass(self):
        point = (A, LATE, 33.0, -120.0, 0.2)
        previous = (A, EARLY, 33.0, -120.0, 0.6)
        second = (B, SAME_DAY, 33.0, -120.0, 1.6)
        self.assert_grid(s3join.join_ci(grid(point), grid(previous, second)), point, previous, second)

    def test_only_the_matching_cloud_is_replaced(self):
        older = (A, EARLY, 33.0, -120.0, np.nan)
        other = (B, LATE, 33.0, -120.0, np.nan)
        clear = (A, LATE, 33.02, -120.0, 0.45)
        di = grid(older, other, clear, (A, LATE, 33.0, -120.0, np.nan))
        ci = grid((A, SAME_DAY, 33.0, -120.0, 0.51), (A, SAME_DAY, 33.02, -120.0, 0.78))
        self.assert_grid(s3join.join_ci(di, ci), older, other, clear, (A, LATE, 33.0, -120.0, 0.51))

    def test_overlapping_clouds_count_once_and_new_cloud_extends_footprint(self):
        cloud = (A, LATE, 33.0, -120.12, np.nan)
        edge = (A, LATE, 33.0, -120.02, np.nan)
        clear = (A, LATE, 33.0, -120.22, 0.6)
        joined = s3join.join_ci(grid(clear, cloud), grid(cloud, edge))
        self.assert_grid(joined, clear, cloud, edge)
        self.assertEqual(s3join.strip_east(joined), -120.02)

    def test_strip_limit_is_exclusive(self):
        boundary = s3join.S3_WEST + 0.1
        for lon, expected in [(boundary, None), (boundary - 0.001, boundary - 0.001)]:
            with self.subTest(lon=lon):
                self.assertEqual(s3join.strip_east(grid((A, LATE, 33.0, lon, 0.2))), expected)

    def write_sector(self, folder, name, lat="33", lon="-120.1", value="0.45"):
        path = Path(folder) / name
        path.write_text("time,latitude,longitude,chlor_a\nUTC,degrees_north,degrees_east,mg m^-3\n"
                        f"2026-12-04T00:17:00Z,{lat},{lon},{value}\n", encoding="utf-8")
        return path

    def test_malformed_numeric_fields_reject_the_sector(self):
        with tempfile.TemporaryDirectory() as folder:
            for field in ("lat", "lon", "value"):
                with self.subTest(field=field):
                    bad = self.write_sector(folder, "bad.csv", **{field: "1.3e-"})
                    self.assertIsNone(s3join.read_ci(bad, A))

    def test_both_files_contribute_in_either_order(self):
        with tempfile.TemporaryDirectory() as folder:
            files = [(self.write_sector(folder, "a.csv"), A), (self.write_sector(folder, "b.csv", value="0.85"), B)]
            point = (A, LATE, 33.0, -120.0, 0.9)
            for order in (files, files[::-1]):
                with self.subTest(first=order[0][1]):
                    self.assert_grid(s3join.merge_ci(grid(point), order), point,
                                     (A, LATE, 33.0, -120.1, 0.45), (B, SAME_DAY, 33.0, -120.1, 0.85))


if __name__ == "__main__":
    unittest.main()
