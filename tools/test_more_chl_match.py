"""Boundary and fallback checks for water-color calibration. Synthetic pairs only."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from big_cfg import choose_match, unusual

USUAL = (-0.25, 0.75)


def pairs(total=400):
    # Two unequal days, with Sentinel-3 exactly on the usual line.
    return {day: (np.zeros(n), np.full(n, USUAL[0]))
            for day, n in (("2026-12-01", 100), ("2026-12-02", total - 100))}


def rejected(sensor, samples):
    return -0.4, 0.2, 0.08


class MatchTests(unittest.TestCase):
    def test_limits_are_inclusive(self):
        for off, slope in [(-0.4, 0.3), (0.25, 1.5), (-0.5, 1.0), (0.5, 1.0)]:
            with self.subTest(off=off, slope=slope):
                self.assertFalse(unusual(off, slope))

    def test_slope_and_both_water_colors(self):
        # Separate the slope rule from the log shifts at blue and green.
        for reason, off, slope in [("steep", 0.25, 1.55), ("flat", -0.4, 0.29),
                                   ("blue only", 0.25, 0.5), ("green only", -0.6, 0.75)]:
            with self.subTest(reason=reason):
                self.assertTrue(unusual(off, slope))

    def test_threshold_counts_spots_across_days(self):
        def measured(sensor, samples):
            self.assertEqual(sensor, "AQ")
            self.assertEqual(sorted(len(x) for x, _ in samples), [100, 200])
            return 0.1, 1.1, 0.03

        match, why = choose_match("AQ", pairs(300), measured, USUAL)
        self.assertIsNone(why)
        self.assertEqual(match, dict(n=300, days=2, measured=True,
                                     off=0.1, slope=1.1, spread=0.03))

    def test_too_few_pairs_never_call_fit(self):
        for n, options in [(299, {}), (300, {"n_min": 301})]:
            with self.subTest(n=n):
                match, why = choose_match("AQ", pairs(n), self.no_fit, USUAL, **options)
                self.assertIsNone(why)
                self.assertEqual(match, dict(n=n, days=2, measured=False,
                                             off=-0.25, slope=0.75, spread=None))

    def no_fit(self, *args):
        self.fail("insufficient samples for a measured fit")

    def test_unusable_default_is_refused_on_both_paths(self):
        for n in [299, 400]:
            with self.subTest(n=n):
                match, why = choose_match("AQ", pairs(n), rejected, (USUAL[0], 0.2))
                self.assertIsNone(match)
                self.assertIn("left out", why)

    def test_rejected_fit_kept_separate_from_usual_line(self):
        match, why = choose_match("AQ", pairs(), rejected, USUAL)
        self.assertIn("usual match", why)
        self.assertEqual(match, dict(n=400, days=2, measured=False, spread=None,
                                     off=-0.25, slope=0.75, bias=1.0,
                                     fallback={"off": -0.4, "slope": 0.2}))

    def test_bias_is_checked_in_both_directions(self):
        for ratio, keep in [(0.6, False), (0.68, True), (1.49, True), (1.51, False)]:
            with self.subTest(ratio=ratio):
                data = pairs()
                for _, reference in data.values():
                    reference -= np.log10(ratio)
                match, why = choose_match("AQ", data, rejected, USUAL)
                if keep:
                    self.assertIsNotNone(match, why)
                    self.assertAlmostEqual(match["bias"], ratio)
                    self.assertFalse(match["measured"])
                else:
                    self.assertIsNone(match)
                    self.assertIn("left out", why)

    def test_outliers_on_either_side_do_not_change_median_bias(self):
        for side in [0, 1]:
            with self.subTest(side=side):
                data = pairs()
                data["2026-12-01"][side][:30] += 1.0
                match, _ = choose_match("AQ", data, rejected, USUAL)
                self.assertIsNotNone(match)
                self.assertAlmostEqual(match["bias"], 1.0)


if __name__ == "__main__":
    unittest.main()
