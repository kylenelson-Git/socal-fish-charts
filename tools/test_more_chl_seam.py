"""Small, hand-computed water-color joins. All values are invented log readings."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from big_cfg import join_s3_edge


def section(samples):
    """The first two columns are west of the sector."""
    sensor = np.pad(np.array(samples, dtype=float), ((0, 0), (2, 0)),
                    constant_values=np.nan)
    return sensor, np.zeros_like(sensor)


def test_no_transition():
    sensor, fill = section([[3, 6, 9]])
    np.testing.assert_equal(join_s3_edge(sensor, fill, 0, need=1), [[0, 0, 3, 6, 9]])
    # Even a single observation west of the edge disqualifies the whole row.
    sensor[0, 0] = 7
    np.testing.assert_equal(join_s3_edge(sensor, fill, 2, need=1), [[7, 0, 3, 6, 9]])


def test_east_band_and_minimum():
    sensor, fill = section([[2, 4, 8, 16]])
    # Exactly three matches, with the fourth outside the band. The median
    # correction is 4, of which the first column west gets half.
    merged = join_s3_edge(sensor, fill, 2, band=3, taper=2, need=3)
    np.testing.assert_allclose(merged[0, :2], [0, 2])
    fill[0, 2] = np.nan
    sparse = join_s3_edge(sensor, fill, 2, band=3, taper=2, need=3)
    np.testing.assert_allclose(sparse[0, :3], [0, 0, 2])


def test_vertical_window():
    sensor, fill = section([[8], [1], [3], [5], [9]])
    joined = join_s3_edge(sensor, fill, 2, rows=1, need=3, taper=2)
    # The first and last rows see only two samples. The middle row needs
    # both endpoints. The median for its window [1, 3, 5] is 3.
    np.testing.assert_allclose(joined[:, 1], [0, 1.5, 1.5, 2.5, 0])
    sensor[1, 1] = 8
    joined = join_s3_edge(sensor, fill, 2, rows=1, need=3, taper=2)
    np.testing.assert_allclose(joined[:, 1], [0, 8, 0, 2.5, 0])


def test_blend_and_clouds():
    sensor, fill = section([[3, 6, 9, 12, np.nan]])
    fill[0, -1] = 1
    # No local calibration. The three weight steps are 1/3, 2/3 and 1.
    joined = join_s3_edge(sensor, fill, 2, feather=2)
    np.testing.assert_allclose(joined, [[0, 0, 1, 4, 9, 12, 1]])
    fill[0, 2] = np.nan
    sensor[0, 3] = np.nan
    fill[0, 3] = np.nan
    joined = join_s3_edge(sensor, fill, 2, feather=2)
    np.testing.assert_allclose(joined, [[0, 0, 3, np.nan, 9, 12, 1]])


def test_default_horizons():
    # The first row reaches the two matches in row 25, exactly 30 in all.
    sensor, _ = section([[2]] * 26)
    sensor = np.column_stack([sensor, np.full(26, np.nan)])
    sensor[:3, 3] = sensor[-1, 3] = 2
    fill = np.zeros_like(sensor)
    joined = join_s3_edge(sensor, fill, 2)
    np.testing.assert_allclose(joined[0, :2], [1.9, 1.95])


if __name__ == "__main__":
    for case in (test_no_transition, test_east_band_and_minimum,
                 test_vertical_window, test_blend_and_clouds, test_default_horizons):
        case()
        print("PASS", case.__name__)
