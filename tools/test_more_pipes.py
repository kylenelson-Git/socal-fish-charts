"""Offline checks for charted pipes using invented paths, depths and outfall records."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import static_layers as layers


def feature(path, **attrs):
    # Input vertices are longitude first, unlike the rows on the map.
    return {"attributes": attrs, "geometry": {"paths": [path]}}


class ChartPipes(unittest.TestCase):
    def test_categories_and_products(self):
        for attrs, kind in [
            ({"CATPIP": "2"}, "sewer"),
            ({"CATPIP": "4"}, "sewer"),
            ({"CATPIP": "6, 2"}, "sewer"),
            ({"CATPIP": "3"}, "intake"),
            ({"PRODCT": "2"}, "oil"),
            ({}, "pipe"),
        ]:
            with self.subTest(attributes=attrs):
                self.assertEqual(layers.pipe_kind(attrs), kind)

    def test_note_is_tidied_before_the_length_limit(self):
        note = "A " * 78 + "tail"
        line = feature([[-118, 33], [-118, 33.01]], INFORM="  A  \n" * 78 + "tail and more")
        row, = layers.pipes_build([line], lambda lat, lon: 0)["pipes"]
        self.assertEqual(row[3], note)

    def test_distance_and_depth_in_both_directions(self):
        # About one statute mile north. Only the north end is in 30 m of water.
        path = [[-118, 33], [-118, 33.0145]]
        for vertices in [path, path[::-1]]:
            with self.subTest(start=vertices[0]):
                row, = layers.pipes_build([feature(vertices)], lambda lat, lon: 30 if lat > 33.01 else 1)["pipes"]
                self.assertEqual(row[1:3], [1.0, 100])
        row, = layers.pipes_build([feature(path)], lambda lat, lon: 1)["pipes"]
        self.assertIsNone(row[2])

    def test_nearby_parallel_lines_remain_separate(self):
        # Ends are about 40 m apart. Neither covers or joins the other.
        pair = [feature([[-118, lat], [-117.99, lat]]) for lat in (33, 33.00036)]
        rows = layers.pipes_build(pair, lambda lat, lon: 0)["pipes"]
        self.assertEqual([row[1] for row in rows], [0.58, 0.58])

    def test_different_types_do_not_share_length_or_depth(self):
        run = feature([[-118, 33], [-117.98, 33]], CATPIP="4")
        # A short intake follows part of the run and ends on its west end.
        branch = feature([[-117.99, 33], [-118, 33]], CATPIP="3")
        rows = layers.pipes_build([run, branch], lambda lat, lon: 30 if lon > -117.985 else 0)["pipes"]
        self.assertCountEqual([row[:3] for row in rows], [["sewer", 1.16, 100], ["intake", 0.58, None]])


def sample(count=100):
    return {"pipes": [["pipe", 0.58, None, "", [[33 + i / 1000, -118], [33 + i / 1000, -117.99]]]
                      for i in range(count)]}


class PipeFile(unittest.TestCase):
    def test_count_includes_both_limits(self):
        for count in (99, 100, 200, 201):
            with self.subTest(count=count):
                self.assertEqual(bool(layers.pipes_check(sample(count))), count in (99, 201))

    def test_length_must_be_positive_and_under_100_miles(self):
        data = sample()
        for miles in (0, -0.1, 100):
            with self.subTest(miles=miles):
                data["pipes"][0][1] = miles
                self.assertTrue(layers.pipes_check(data))

    def test_outfall_fields_and_extra_column(self):
        meta = {"n": "Sample", "o": "Test district", "p": "EX-1", "h": "Survey"}
        data = sample()
        row = data["pipes"][0]
        row.append(meta)
        self.assertEqual(layers.pipes_check(data), [])
        for key in meta:
            with self.subTest(missing=key):
                row[5] = {k: v for k, v in meta.items() if k != key}
                self.assertTrue(layers.pipes_check(data))
        row[5:] = [meta, "extra"]
        self.assertTrue(layers.pipes_check(data))

    def test_unmatched_outfall_problem_reaches_file_check(self):
        data = sample()
        data["missing"] = ["outfall example has no chart piece"]
        self.assertEqual(layers.pipes_check(data), data["missing"])


if __name__ == "__main__":
    unittest.main()
