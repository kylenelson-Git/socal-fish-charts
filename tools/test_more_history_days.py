"""Offline history map checks with invented daily grids. Run with Python and NumPy."""
import ast
import base64
from pathlib import Path
import unittest

import numpy as np


def history_functions():
    # The module writes several files on import. Run just the two map functions.
    path = Path(__file__).resolve().parents[1] / "pipeline" / "make_app_data.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name in {"fill", "history_days"}]
    scope = {"np": np, "base64": base64}
    exec(compile(tree, str(path), "exec"), scope)
    return scope["fill"], scope["history_days"]


fill, history_days = history_functions()


def grid(scale, *cells):
    return scale + ":" + base64.b64encode(bytes(cells)).decode()


class HistoryPixels(unittest.TestCase):
    def test_mixed_scales_are_refused(self):
        for left, right in (("t8", "t16"), ("t16", "t8")):
            with self.subTest(sharp=left):
                with self.assertRaises(ValueError):
                    fill(grid(left, 255), grid(right, 10))

    def test_real_endpoints_survive_and_only_gaps_get_filled(self):
        for scale in ("t8", "t16"):
            with self.subTest(scale=scale):
                sharp = grid(scale, 0, 254, 255, 255)
                blend = grid(scale, 33, 44, 55, 255)
                self.assertEqual(fill(sharp, blend), (grid(scale, 0, 254, 55, 255), 67))

    def test_clear_fraction_counts_only_the_blend_footprint(self):
        # Three clear sharp pixels, but only two lie in the three-cell footprint.
        _, clear = fill(grid("t8", 91, 94, 255, 87), grid("t8", 0, 92, 95, 255))
        self.assertEqual(clear, 67)
        _, empty = fill(grid("t8", 255), grid("t8", 255))
        self.assertEqual(empty, 0)


class HistoryDates(unittest.TestCase):
    def setUp(self):
        # Blends arrive in a different order and at different times of day.
        # The middle observation has no blend. Each day has its own front lines.
        self.fronts = [[[33, -118, 33.1, -118]], [], [[33, -119, 33.2, -119]]]
        self.data = {
            "sea": grid("u8", 1, 1, 0),
            "sdays": ["2026-12-10T15:00Z", "2026-12-11T16:00Z", "2026-12-12T16:00Z"],
            "days": ["2026-12-12T23:00Z", "2026-12-10T22:00Z"],
            "brkSharp": self.fronts,
            "scube": [grid("t8", v, 255, 255) for v in (50, 90, 130)],
            "cube": [grid("t8", 125, 98, 255), grid("t8", 52, 66, 255)],
            "scube16": [grid("t16", v, 255, 255) for v in (94, 119, 144)],
            "cube16": [grid("t16", 141, 124, 255), grid("t16", 95, 104, 255)],
        }

    def test_pair_by_date_and_keep_each_days_fronts(self):
        rows = history_days(self.data)
        self.assertEqual([r["day"] for r in rows], ["2026-12-10", "2026-12-11", "2026-12-12"])
        self.assertEqual([r["brk"] for r in rows], self.fronts)
        self.assertEqual([r["clear"] for r in rows], [50, None, 50])

    def test_both_scales_use_the_matching_blend(self):
        rows = history_days(self.data)
        self.assertEqual(len(rows), 3)
        first, middle, last = rows
        self.assertEqual(first["t"], grid("t8", 50, 66, 255))
        self.assertEqual(first["t16"], grid("t16", 94, 104, 255))
        self.assertEqual(last["t"], grid("t8", 130, 98, 255))
        self.assertEqual(last["t16"], grid("t16", 144, 124, 255))
        self.assertEqual(middle["t"], grid("t8", 90, 255, 255))
        self.assertEqual(middle["t16"], grid("t16", 119, 255, 255))
        self.assertIsNone(middle["clear"])

    def test_legacy_input_keeps_only_the_original_scale(self):
        del self.data["scube16"], self.data["cube16"]
        rows = history_days(self.data)
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertNotIn("t16", row)
        self.assertEqual(rows[-1]["t"], grid("t8", 130, 98, 255))


if __name__ == "__main__":
    unittest.main()
