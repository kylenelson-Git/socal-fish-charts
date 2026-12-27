"""Offline depth tile bookkeeping with invented worker records and a temporary index."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import usgs_depth as depth


class DepthIndex(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.index = self.root / "usgs.json"
        paths = patch.multiple(depth, WORK=tmp.name, INDEX=str(self.index))
        paths.start()
        self.addCleanup(paths.stop)

    def test_resume_uses_only_completed_rows_for_the_requested_revision(self):
        older = dict(x=15, y=21, kids=15, z14=True, rev=2)
        new = dict(older, rev=3, kids=5)
        second = dict(x=16, y=22, kids=3, z14=False, rev=3)
        failed = dict(new, x=17, error="missing")
        payload = [json.dumps(older), json.dumps(new), '{"x":', json.dumps(failed), json.dumps(second)]
        (self.root / "done.1.jsonl").write_text("\n".join(payload) + "\n")
        for x, name in enumerate(("other.2.jsonl", "done.3.jsonl.tmp"), 30):
            (self.root / name).write_text(json.dumps(dict(new, x=x)) + "\n")
        self.assertEqual(depth.load_done(2), {(15, 21): older})
        self.assertEqual(depth.load_done(3), {(15, 21): new, (16, 22): second})
        self.assertEqual(depth.load_done(4), {})

    def test_full_scan_keeps_legacy_and_latest_success_in_one_log(self):
        legacy = dict(x=3, y=7, kids=15, z14=True)
        first = dict(x=3, y=8, kids=1, z14=False, rev=5)
        retry = dict(first, kids=7, z14=True)
        rows = [legacy, first, retry, dict(first, error="no data")]
        (self.root / "done.4.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        self.assertEqual(depth.load_done(), {(3, 7): legacy, (3, 8): retry})
        self.assertEqual(depth.load_done(5), {(3, 8): retry})

    def test_partial_tiles_keep_their_own_revision_and_count_only_available_zooms(self):
        self.index.write_text(json.dumps({"tiles": [[3, 8, 1, 0, 2], [8, 3, 15, 1, 7]]}))
        rows = [
            dict(x=8, y=3, kids=15, z14=True, rev=9, water=.75, usgs=.617),
            dict(x=3, y=9, kids=8, z14=True, water=0, usgs=0),
            dict(x=3, y=8, kids=5, z14=False, water=.5, usgs=.413),
            dict(x=3, y=6, kids=0, z14=False, empty=True),
        ]
        result = depth.write_index({(r["x"], r["y"]): r for r in rows})
        self.assertEqual(result["tiles"], [[3, 8, 5, 0, 2], [3, 9, 8, 1], [8, 3, 15, 1, 9]])
        self.assertEqual(result["zooms"], [14, 15])
        self.assertEqual(result["stats"], {"z14": 2, "z15": 7, "usgsShare": .515})
        self.assertEqual(json.loads(self.index.read_text()), result)

    def test_first_index_without_wet_squares(self):
        result = depth.write_index({(4, 11): dict(x=4, y=11, kids=0, z14=False, empty=True)})
        self.assertEqual(result["tiles"], [])
        self.assertEqual(result["stats"], {"z14": 0, "z15": 0, "usgsShare": 0})
        self.assertEqual(json.loads(self.index.read_text()), result)


if __name__ == "__main__":
    unittest.main(argv=[arg for arg in sys.argv if not arg.startswith(("http://", "https://"))])
