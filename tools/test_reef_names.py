"""Offline structure checks. Run python -B tools/test_reef_names.py."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("layers", ROOT / "pipeline/static_layers.py")
m = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, polite=types.SimpleNamespace(UA="fixture", install=lambda: None)):
    spec.loader.exec_module(m)


class ReefTests(unittest.TestCase):
    def test_match_requires_chart(self):
        with self.assertRaisesRegex(ValueError, "Test Reef"):
            m.named_marks([["reef", 33.001, -118, "", None, "fish haven"]],
                          dict(reefs=[dict(name="Test Reef", point=[33, -118])], wrecks=[], piles=[]))

    def test_inventory(self):
        data = json.loads((ROOT / "pipeline/reef_names.json").read_text(encoding="utf8"))
        self.assertEqual((len(data["reefs"]), len(data["wrecks"]), len(data["piles"])), (16, 6, 38))
        rows = [[r.get("kind", "reef"), *r["point"], "", None, ""] for r in
                data["reefs"] + data["wrecks"] if r.get("source") != "usgs"]
        rows.append(["reef", 32.76812, -117.27364, "", 30, "fish haven"])
        rows.append(["obstruction", *data["piles"][0]["point"], "", 70, "obstruction"])
        m.named_marks(rows, data)
        for item in data["reefs"] + data["wrecks"]:
            found = [r for r in rows if r[3] == item["name"] and not r[6].get("secondary") and r[5] != "reef pile" and r[0] != "obstruction"]
            self.assertEqual(len(found), 1, item)
            self.assertEqual(found[0][1:3], item["point"])
        self.assertEqual(rows[21][3], "Mission Bay Park Reef")
        self.assertTrue(rows[21][6]["secondary"])
        self.assertEqual(rows[22][3:5], ["Santa Monica Bay Reef", 70])
        self.assertEqual(sum(r[5] == "reef pile" for r in rows), 37)
        self.assertTrue(all(len(r) in (6, 7) for r in rows))

    def test_harbor_wins_without_losing_depth_or_danger(self):
        rows = []
        m.add_mark(rows, ["wreck", 33, -118, "", None, "wreck"], True)
        m.add_mark(rows, ["wreck!", 33.0002, -118, "Ship", 58, "dangerous wreck"], False)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][:6], ["wreck!", 33, -118, "Ship", 58, "dangerous wreck"])
        self.assertFalse(rows[0][6].get("harbor"))

    def test_reject_short_list_before_replacement(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "structure.json"
            old = dict(items=[["wreck"]] * 10)
            p.write_text(json.dumps(old))
            with self.assertRaises(ValueError):
                m.write_structure(str(p), dict(items=[["wreck!"]] * 8))
            self.assertEqual(json.loads(p.read_text()), old)
            m.write_structure(str(p), dict(items=[["wreck!"]] * 9))
            self.assertEqual(len(json.loads(p.read_text())["items"]), 9)

    def test_layers_follow_name(self):
        with patch.object(m, "get", return_value=dict(layers=[dict(name="Harbor.Wreck_point", id=999)])):
            self.assertEqual(m.harbor_layer("enc_harbour", "Harbor.Wreck_point"), "enc_harbour/MapServer/999")


if __name__ == "__main__":
    unittest.main()
