"""Station labels for past readings. No day downloads or fixture files."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from past_days import short


class StationLabels(unittest.TestCase):
    def test_number_prefix_and_more_than_one_suffix(self):
        self.assertEqual(short("  804   -   Glass Pier   - 19 NM south"), "Glass Pier")
        self.assertEqual(short("804 - Outer Dock, CA"), "Outer Dock")
        self.assertEqual(short("804"), "804")

    def test_names_are_not_numeric_prefixes(self):
        self.assertEqual(short("Jetty4 - 13 NM west"), "Jetty4")
        self.assertEqual(short("Sea-Bird - North basin"), "Sea-Bird")

    def test_qualifiers_with_and_without_state(self):
        self.assertEqual(short("West Light (118)"), "West Light")
        self.assertEqual(short("West Light, CA"), "West Light")
        self.assertEqual(short("West Light 27NM north"), "West Light")
        self.assertEqual(short("West Light 27 NM west"), "West Light")

    def test_keep_digits_that_belong_to_the_name(self):
        self.assertEqual(short("Test Dock 17"), "Test Dock 17")
        self.assertEqual(short("Pier 2NMX"), "Pier 2NMX")
        self.assertEqual(short("Station3NM"), "Station3NM")

    def test_spacing_and_capitalization(self):
        self.assertEqual(short("  GLASS   BANK\tWEST  (7)"), "Glass Bank West")
        self.assertEqual(short("Jetty  NW   side"), "Jetty NW side")

    def test_label_length(self):
        name = "Long Pier " + "x" * 50
        self.assertEqual(len(name), 60)
        self.assertEqual(short(name), name)
        self.assertEqual(short(name + "y"), name)


if __name__ == "__main__":
    unittest.main()
