"""Past current maps: time windows and paired radar components, using invented frames."""
import base64
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import check

NOW = 600000  # whole UTC hour


def frame(size, missing=()):
    values = bytearray([15] * size)
    for index in missing:
        values[index] = 128  # signed byte -128 is the no-reading marker
    return "i8:" + base64.b64encode(values).decode("ascii")


def sample(*, name="2 km", nx=10, ny=10, age=3, hours=None):
    if hours is None:
        hours = [NOW - 57, NOW - 54]
    grid = dict(name=name, nx=nx, ny=ny, h=hours,
                u=[frame(nx * ny)] * len(hours), v=[frame(nx * ny)] * len(hours))
    return dict(v=1, newest=NOW - age, grids=[grid])


class PastCurrentChecks(unittest.TestCase):
    def accepts(self, data, live=False):
        with patch("time.time", return_value=NOW * 3600):
            return not check.check_pastcur(data, live=live)

    def test_newest_reading(self):
        for live, limit in [(False, 20), (True, 48)]:
            for age, valid in [(-3, False), (-2, True), (limit, True), (limit + 1, False)]:
                with self.subTest(live=live, age=age):
                    self.assertEqual(self.accepts(sample(age=age), live), valid)

    def test_oldest_map(self):
        for live, span in [(False, 148), (True, 192)]:
            with self.subTest(live=live):
                self.assertTrue(self.accepts(sample(hours=[NOW - span, NOW - 6]), live))
                self.assertFalse(self.accepts(sample(hours=[NOW - span - 1, NOW - 6]), live))

    def test_order_and_last_reading(self):
        self.assertTrue(self.accepts(sample(hours=[NOW - 6, NOW - 3])))
        for hours in [[NOW - 6, NOW - 6], [NOW - 6.5, NOW - 3], [NOW - 6, NOW - 2]]:
            with self.subTest(hours=hours):
                self.assertFalse(self.accepts(sample(hours=hours)))

    def test_grid(self):
        for name in ("2 km", "6 km"):
            self.assertTrue(self.accepts(sample(name=name)))
        self.assertFalse(self.accepts(sample(name="")))
        self.assertFalse(self.accepts(sample(nx=9, ny=11)))

    def test_missing_component(self):
        for component in ("u", "v"):
            with self.subTest(component=component):
                data = sample()
                frames = data["grids"][0][component]
                frames[-1] = frame(99)
                self.assertFalse(self.accepts(data))
                frames.pop()
                self.assertFalse(self.accepts(data))

    def test_short_pair(self):
        data = sample()
        grid = data["grids"][0]
        grid["u"][0] = grid["v"][0] = frame(99)
        self.assertFalse(self.accepts(data))

    def test_four_readings_must_coincide(self):
        data = sample()
        grid = data["grids"][0]
        grid["u"][1] = grid["v"][1] = frame(100, range(96))
        self.assertTrue(self.accepts(data))
        grid["v"][1] = frame(100, range(1, 97))
        self.assertFalse(self.accepts(data))
        grid["u"][1] = grid["v"][1] = frame(100, range(97))
        self.assertFalse(self.accepts(data))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
