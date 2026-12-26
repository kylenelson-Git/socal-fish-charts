"""Offline checks for the chart and its companion maps. Run with python3 tools/test_maps_stay.py."""
import base64
import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import check


def pack(tag, cells):
    return tag + ":" + base64.b64encode(bytes(cells)).decode()


class ChartPair(unittest.TestCase):
    def setUp(self):
        days = [f"2027-01-0{k}" for k in range(1, 7)]
        self.chart = dict(built="2027-01-07T11:00Z", sdays=days, days=days, temp=pack("t8", [100]*4),
                          grid=dict(nx=2, ny=2, lat0=0, lon0=0, res=1), range=[60, 70], land=[], headline={},
                          buoys=[dict(id=i, lat=i//2, lon=i%2, f=65, used=True) for i in range(3)], stats=dict(loo=.5))
        self.hist = dict(v=1, built=self.chart["built"],
                         days=[dict(day=d, t=self.chart["temp"], t16=pack("t16", [125]*4), brk=[]) for d in days])

    def gate(self, local, history=None, failed=False, dry=False):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), contextlib.redirect_stdout(io.StringIO()):
            if failed:
                Path("build_failed").touch()
            Path("app.json").write_text(json.dumps(local))
            path = Path("history.json")
            if history is not None:
                path.write_bytes(history)
            live = {"app.json": json.dumps(self.chart).encode(), "history.json": json.dumps(self.hist).encode()}
            with patch.multiple(check, DATA=".", NOW=dt.datetime(2027, 1, 7, 12, tzinfo=dt.timezone.utc)), \
                 patch.object(check, "live_copy", side_effect=live.get) as fetch, \
                 patch.object(sys, "argv", ["check.py"] + (["--dry"] if dry else [])):
                check.main()
            return (path.read_bytes() if path.exists() else None), [c.args[0] for c in fetch.call_args_list]

    def test_carried_chart_has_all_six_days(self):
        data, calls = self.gate(self.chart, failed=True)
        self.assertEqual(data, json.dumps(self.hist).encode())
        self.assertEqual(calls.count("history.json"), 1)

    def test_gate_switches_both_files_together(self):
        data, _ = self.gate({}, history=b'{"days":[]}')
        self.assertEqual(data, json.dumps(self.hist).encode())

    def test_history_has_to_fit_the_chart(self):
        for change in ("build", "day", "size", "scale"):
            with self.subTest(change=change):
                day = self.hist["days"][0].copy()
                bad = dict(self.hist, days=[day, *self.hist["days"][1:]])
                if change == "build": bad["built"] = "2027-01-06T12:00Z"
                if change == "day": day["day"] = "2026-12-31"
                if change == "size": day["t"] = pack("t8", [100])
                if change == "scale": day["t16"] = day["t"]
                with patch.object(self, "hist", bad):
                    self.assertIsNone(self.gate({}, history=b"partial")[0])

    def test_new_chart_and_dry_run_leave_files_alone(self):
        for opts in ({}, {"dry": True, "failed": True}):
            local = json.dumps(self.hist, indent=1).encode()
            data, calls = self.gate(self.chart, history=local, **opts)
            self.assertEqual(data, local)
            self.assertNotIn("history.json", calls)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
