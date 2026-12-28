"""Offline checks for the chart and its companion maps. Run with python3 tools/test_maps_stay.py."""
import base64
import contextlib
import datetime as dt
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import check


def pack(tag, cells):
    return tag + ":" + base64.b64encode(bytes(cells)).decode()


class ShoreCells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # West column water, east column land. Only the first day has a blend.
        t = pack("t8", [100, 255, 100, 255])
        chart = dict(bbox=[0, 0, 1, 1], res=1, nx=2, ny=2, sea=pack("u8", [1, 0, 1, 0]),
                     fused=t, depth=pack("i16", [0]*8), range=[60, 70], land=[], rings=[], contFm=[],
                     brk=[], brkSharp=[[], []], buoys=[], stats=dict.fromkeys(
                         ["buoyEnd", "fromSharp", "w", "loo", "looMax", "nbuoy"]),
                     days=["2027-01-01"], sdays=["2027-01-01", "2027-01-02"])
        for tag, water, land, suffix in (("t8", 100, 180, ""), ("t16", 125, 175, "16")):
            chart["cube" + suffix] = [pack(tag, [90, land, water, land])]
            chart["scube" + suffix] = [pack(tag, [water, 255, 255, 255]), pack(tag, [water, land, water, land])]
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "pipeline"
            (run / "site").mkdir(parents=True)
            (run / "site/data.json").write_text(json.dumps([dict(k=k, v=v) for k, v in chart.items()]))
            (run / "b_headline.json").write_text(json.dumps(dict(h1="", lede="", buoyEnd="")))
            subprocess.run([sys.executable, ROOT / "pipeline/make_app_data.py"], cwd=run, check=True,
                           stdout=subprocess.DEVNULL)
            cls.days = json.loads((Path(tmp) / "web/data/history.json").read_text())["days"]

    def test_shore_sample(self):
        grid = dict(nx=2, ny=2, res=1, lon0=0, lat0=0)
        for day in self.days:
            for key, tag, low, step in (("t", "t8:", 55, .1), ("t16", "t16:", 45, .16)):
                with self.subTest(day=day["day"], scale=tag):
                    cells = check.raw(day[key], tag)
                    self.assertAlmostEqual(check.grid_f(cells, grid, .5, .4, low, step), 65)
                    self.assertEqual(cells[1::2], bytes([255, 255]))
                    self.assertIsNone(check.grid_f(cells, grid, .5, .9, low, step))

    def test_cloud_percentage_over_water(self):
        self.assertEqual([d["clear"] for d in self.days], [50, None])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
