"""Offline checks for the chart and its companion maps. Run with python3 tools/test_maps_stay.py."""
import ast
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


class SatelliteEvidence(unittest.TestCase):
    def test_a_nearby_fill_cannot_leak_into_a_comparison(self):
        import numpy as np
        # Execute only the production regridder from the model script, without running a build.
        src = ROOT / "pipeline/big_model.py"
        fn = next(f for f in ast.parse(src.read_text()).body if isinstance(f, ast.FunctionDef) and f.name == "sharp01")
        x = np.array([[0., .25, .75, 1., 0., 1.]])
        y = np.array([[0., 0., 0., 0., 1., 1.]])
        scope = dict(np=np, base64=base64, LAT=x, FY=y, FX=x, ny=2, nx=2, seen_days=[],
                     sea=np.array([[True, True, True, True, False, True]]))
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(src), "exec"), scope)
        direct = np.array([[True, False], [True, True]])
        values = scope["sharp01"](np.array([[60., 64.], [61., 62.]]), direct)
        self.assertEqual(values[0, :4].tolist(), [60., 61., 63., 64.])  # ordinary chart unchanged
        self.assertEqual(base64.b64decode(scope["seen_days"][0]), bytes([0b10000100]))


class ShoreCells(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # West column water, east column land. Only the first day has a blend.
        t = pack("t8", [100, 255, 100, 255])
        chart = dict(seen=["8A==", "IA=="], bbox=[0, 0, 1, 1], res=1, nx=2, ny=2, sea=pack("u8", [1, 0, 1, 0]),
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

    def test_malformed_optional_masks_preserve_both_temperature_scales(self):
        src = ROOT / "pipeline/make_app_data.py"
        functions = [f for f in ast.parse(src.read_text()).body
                     if isinstance(f, ast.FunctionDef) and f.name in ("fill", "history_days")]
        import numpy as np
        scope = dict(np=np, base64=base64)
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(src), "exec"), scope)
        day = "2026-11-01"
        data = dict(sea=pack("u8", [1, 1]), sdays=[day], days=[day], brkSharp=[[]])
        for tag, suffix in (("t8", ""), ("t16", "16")):
            data["scube" + suffix] = [pack(tag, [60, 255])]
            data["cube" + suffix] = [pack(tag, [64, 64])]
        ordinary = scope["history_days"](data)
        for bad in (None, [None], ["A"], ["gA==!"], ["gQ=="], ["AAAA"], ["⚓"], [], {"0": "gA=="}, "g"):
            with self.subTest(value=bad):
                self.assertEqual(scope["history_days"](dict(data, seen=bad)), ordinary)

    def test_evidence_excludes_land_filled_water_and_unverified_sharp_cells(self):
        self.assertEqual([day["seen"] for day in self.days], ["gA==", "IA=="])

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
