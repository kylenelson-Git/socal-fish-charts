"""Regression for an hourly radar update crossing the 12-hour limit during the build."""
import base64
import contextlib
import copy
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

FIXTURE = ROOT / "tools" / "fixtures" / "data-2026-12-11"
NOW = dt.datetime(2026, 12, 19, 4, 1, 57, tzinfo=dt.timezone.utc)


def grid(book, name):
    return next(g for g in book["grids"] if g["name"] == name)


def at(book, name, age):
    g = grid(book, name)
    for field, offset in (("nowStart", g["nowHours"] - 1), ("nowEnd", 0), ("dayStart", 24), ("dayEnd", 0)):
        g[field] = (NOW - dt.timedelta(hours=age + offset)).strftime("%Y-%m-%dT%H:00Z")
    return g


def forecast(hour):
    # Synthetic grid with the timing and geometry fields the app's decodeFc reads.
    nx, ny = 20, 15
    cells = nx * ny
    grid = dict(name="2 km", t0h=hour, nx=nx, ny=ny, cells=cells,
                lat0=33.0, lon0=-118.0, dlat=0.02, dlon=0.02,
                p=base64.b64encode(bytes(26 * cells)).decode(),
                ago=base64.b64encode(bytes(cells)).decode())
    return json.dumps(dict(v=1, hours=72, t0h=hour, tauB=96, tauF=6,
                           per=[12.4206012, 12.0, 12.65834751, 23.93447213, 25.81933871],
                           grids=[grid], score=dict(near={str(h): {"dir": 80} for h in (6, 12, 24)}))).encode()


class RadarGate(unittest.TestCase):
    def setUp(self):
        self.current = json.loads((FIXTURE / "currents.json").read_bytes())
        for g in self.current["grids"]:
            at(self.current, g["name"], 2)
        at(self.current, "6 km", 12)
        self.old = copy.deepcopy(self.current)
        at(self.old, "2 km", 5)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "currents.json"
        self.curfc = self.path.with_name("curfc.json")
        self.curfc.write_bytes(forecast(int(check.time.time() // 3600)))

    def publish(self, old=True, dry=False, now=NOW):
        self.path.write_text(json.dumps(self.current))
        payload = json.dumps(self.old).encode() if old else None
        with patch.object(check, "NOW", now), patch.object(check, "DATA", self.temp.name), \
             patch.object(check, "live_copy", return_value=payload) as fetch, \
             patch.object(check, "restore_wind", return_value=None), \
             patch.object(sys, "argv", ["check.py"] + (["--dry"] if dry else [])), \
             contextlib.redirect_stdout(io.StringIO()):
            check.main()
            if dry: fetch.assert_not_called()
        return json.loads(self.path.read_bytes()) if self.path.exists() else None

    def missing_run(self, payload, *, dry=False, now=NOW):
        log = io.StringIO()
        with patch.object(check, "NOW", now), patch.object(check, "DATA", self.temp.name), \
             patch.object(check, "live_copy", return_value=payload) as fetch, \
             patch.object(check, "restore_wind", return_value=None), \
             patch.object(sys, "argv", ["check.py"] + (["--dry"] if dry else [])), \
             contextlib.redirect_stdout(log):
            check.main()
        return fetch, log.getvalue()

    def test_missing_uses_only_live_grids_with_original_times(self):
        # One radar already absent from the published copy. Never fill it from older history.
        self.old["grids"].remove(grid(self.old, "6 km"))
        near = grid(self.old, "2 km")
        near.update(reused=True, keptNewer=True, freshEnd=grid(self.current, "6 km")["nowEnd"])
        fetch, log = self.missing_run(json.dumps(self.old).encode())
        self.assertTrue(self.path.exists(), "missing currents.json was not restored")
        fetch.assert_called_once_with("currents.json")
        pub = json.loads(self.path.read_bytes())
        expected = copy.deepcopy(self.old)
        for g in expected["grids"]:
            g["reused"] = True
            g.pop("keptNewer", None)
            g.pop("freshEnd", None)
        self.assertEqual(pub, expected)
        with patch.object(check, "NOW", NOW):
            self.assertFalse(check.check_currents(pub))
        self.assertIn("currents.json: not built this run", log)
        self.assertIn("kept the last good copy", log)

    def test_missing_respects_live_limit(self):
        for g in self.old["grids"]:
            at(self.old, g["name"], 48)
        limit = NOW.replace(minute=0, second=0)
        payload = json.dumps(self.old).encode()
        self.missing_run(payload, now=limit)
        self.assertTrue(self.path.exists(), "48 hours should pass")
        self.path.unlink()
        _, log = self.missing_run(payload, now=limit + dt.timedelta(seconds=1))
        self.assertFalse(self.path.exists())
        self.assertIn("left out", log)

    def test_missing_unusable_live_file_warns_and_stays_missing(self):
        at(self.old, "2 km", 49)
        for payload in (None, b"{", b"null", b'{"grids":[]}', json.dumps(self.old).encode()):
            with self.subTest(payload=payload and payload[:10]):
                fetch, log = self.missing_run(payload)
                self.assertFalse(self.path.exists())
                fetch.assert_called_once_with("currents.json")
                self.assertRegex(log, r"(?i)warning.*currents\.json: not built this run.*left out")

    def test_missing_dry_and_normal_build_need_no_rescue(self):
        payload = json.dumps(self.old).encode()
        fetch, _ = self.missing_run(payload, dry=True)
        fetch.assert_not_called()
        self.assertFalse(self.path.exists())
        at(self.current, "6 km", 3)
        fresh = json.dumps(self.current).encode()
        self.path.write_bytes(fresh)
        fetch, _ = self.missing_run(payload)
        fetch.assert_not_called()
        self.assertEqual(self.path.read_bytes(), fresh)

    def forecast_only(self):
        # Simulate forecast_currents hitting the time limit after the radar finished.
        at(self.current, "6 km", 3)
        self.path.write_bytes(json.dumps(self.current).encode())
        self.curfc.unlink()

    def test_missing_forecast_preserves_bytes_at_40_hours(self):
        self.forecast_only()
        payload = forecast(490000)
        with patch.object(check.time, "time", return_value=490040 * 3600):
            fetch, log = self.missing_run(payload)
        fetch.assert_called_once_with("curfc.json")
        self.assertEqual(self.curfc.read_bytes(), payload)
        self.assertIn("curfc.json: not built this run; kept the last good copy", log)

    def test_missing_forecast_rejects_over_age_future_bad_or_absent(self):
        self.forecast_only()
        for payload in (forecast(490000), forecast(490043), b'{"t0h":490040}', b"{", None):
            with self.subTest(payload=payload and payload[:60]), patch.object(check.time, "time", return_value=490040 * 3600 + 1):
                fetch, log = self.missing_run(payload)
                fetch.assert_called_once_with("curfc.json")
                self.assertFalse(self.curfc.exists())
                self.assertRegex(log, r"(?i)warning.*curfc\.json: not built this run.*left out")

    def test_missing_forecast_dry_and_good_build_skip_rescue(self):
        self.forecast_only()
        payload = forecast(490040)
        with patch.object(check.time, "time", return_value=490040 * 3600):
            fetch, _ = self.missing_run(payload, dry=True)
            fetch.assert_not_called()
            self.assertFalse(self.curfc.exists())
            self.curfc.write_bytes(payload)
            fetch, _ = self.missing_run(None)
            fetch.assert_not_called()
            self.assertEqual(self.curfc.read_bytes(), payload)

    def test_bad_build_keeps_existing_48_hour_forecast_limit(self):
        self.forecast_only()
        self.curfc.write_bytes(b"{")
        payload = forecast(490000)
        with patch.object(check.time, "time", return_value=490048 * 3600):
            fetch, _ = self.missing_run(payload)
        fetch.assert_called_once_with("curfc.json")
        self.assertEqual(self.curfc.read_bytes(), payload)

    def test_late_offshore_keeps_nearshore_and_models(self):
        grid(self.old, "model")["src"] = "old"
        pub = self.publish()
        self.assertEqual(grid(pub, "2 km"), grid(self.current, "2 km"))
        self.assertEqual(grid(pub, "2 km")["nowEnd"], "2026-12-19T02:00Z")
        self.assertEqual(grid(pub, "6 km"), dict(grid(self.old, "6 km"), reused=True))
        self.assertEqual(grid(pub, "model"), grid(self.current, "model"))
        self.current = pub
        self.assertEqual(self.publish(), pub)

    def test_exact_limit_and_dry_run(self):
        self.assertEqual(self.publish(now=NOW.replace(minute=0, second=0)), self.current)
        self.assertEqual(self.publish(dry=True), self.current)

    def test_kept_newer_and_plain_reuse_limits(self):
        exact = NOW.replace(minute=0, second=0)
        grid(self.current, "6 km").update(keptNewer=True, reused=True, freshEnd="2026-12-18T15:00Z")
        self.assertEqual(self.publish(now=exact), self.current)
        self.assertEqual(grid(self.publish(), "6 km"), dict(grid(self.old, "6 km"), reused=True))
        self.current = copy.deepcopy(self.old)
        at(self.current, "6 km", 48)["reused"] = True
        self.assertEqual(self.publish(now=exact), self.current)
        self.assertNotIn("6 km", [g["name"] for g in self.publish(old=False)["grids"]])

    def test_legacy_archive_without_now_start(self):
        self.current = json.loads((FIXTURE / "currents.json").read_bytes())
        self.assertEqual(self.publish(now=dt.datetime.fromisoformat(self.current["built"].replace("Z", "+00:00"))), self.current)

    def test_reverse_direction(self):
        at(self.current, "6 km", 2)
        at(self.current, "2 km", 15)
        at(self.old, "2 km", 16)
        pub = self.publish()
        self.assertEqual(grid(pub, "6 km"), grid(self.current, "6 km"))
        self.assertEqual(grid(pub, "2 km"), dict(grid(self.old, "2 km"), reused=True))

    def test_no_safe_previous_grid(self):
        for cause in ("absent", "expired", "withdrawn", "bad", "duplicate"):
            with self.subTest(cause=cause):
                self.old = copy.deepcopy(self.current)
                if cause == "expired": at(self.old, "6 km", 48)
                if cause == "withdrawn": at(self.old, "6 km", 11)
                if cause == "bad": grid(self.old, "6 km")["nu"] = "i8:"
                if cause == "duplicate": self.old["grids"].append(grid(self.old, "6 km"))
                pub = self.publish(old=cause != "absent")
                self.assertEqual(pub["grids"], [g for g in self.current["grids"] if g["name"] != "6 km"])

    def test_previous_freshness_proof_does_not_transfer(self):
        grid(self.old, "6 km").update(keptNewer=True, freshEnd="older", reused=True)
        self.assertEqual(grid(self.publish(), "6 km"), dict(grid(self.current, "6 km"), reused=True))

    def test_combined_cell_floor(self):
        for book, name, count in ((self.current, "2 km", 49), (self.old, "6 km", 1)):
            g = grid(book, name)
            g["cellsNow"] = count
            masked = bytes(count) + bytes([128]) * (g["nx"] * g["ny"] - count)
            g["nu"] = g["nv"] = "i8:" + base64.b64encode(masked).decode()
        pub = self.publish()
        self.assertEqual(grid(pub, "2 km"), grid(self.current, "2 km"))
        self.assertTrue(grid(pub, "6 km")["reused"])
        self.assertIsNone(self.publish(old=False))

    def test_unsafe_companion(self):
        for mode in ("count", "mask", "future", "axes", "window", "duplicate"):
            with self.subTest(mode=mode):
                self.current = copy.deepcopy(self.old)
                near = grid(self.current, "2 km")
                if mode == "count": near["cellsNow"] += 1
                if mode == "mask":
                    packed = bytearray(base64.b64decode(near["nv"][3:]))
                    packed[0] = 128 if packed[0] != 128 else 0
                    near["nv"] = "i8:" + base64.b64encode(packed).decode()
                if mode == "future": at(self.current, "2 km", -1)
                if mode == "axes": near["lat0"] += 1
                if mode == "window": near["nowHours"] = 2
                if mode == "duplicate":
                    self.current["grids"].remove(grid(self.current, "6 km"))
                    self.current["grids"].append(near)
                self.assertIsNone(self.publish(old=False))

    def test_malformed_or_both_delayed(self):
        for mode in ("corrupt", "both"):
            with self.subTest(mode=mode):
                bad = grid(self.current, "6 km")
                if mode == "corrupt": bad["nu"] = "i8:"
                else:
                    bad["nu"] = grid(self.old, "6 km")["nu"]
                    at(self.current, "2 km", 13)
                pub = self.publish()
                self.assertTrue(grid(pub, "6 km")["reused"])
                if mode == "both":
                    self.assertNotIn("2 km", [g["name"] for g in pub["grids"]])
                else:
                    self.assertTrue(grid(pub, "2 km")["reused"])

    def test_unsafe_remainder_still_uses_whole_file_gate(self):
        grid(self.current, "2 km")["nu"] = "i8:"
        pub = self.publish()
        for name in ("2 km", "6 km"):
            self.assertEqual(grid(pub, name), dict(grid(self.old, name), reused=True))
        self.assertIsNone(self.publish(old=False))

    def test_low_coverage_never_revives_a_rejected_hour(self):
        near = grid(self.current, "2 km")
        near["cellsNow"] = 49
        masked = bytes(49) + bytes([128]) * (near["nx"] * near["ny"] - 49)
        near["nu"] = near["nv"] = "i8:" + base64.b64encode(masked).decode()
        at(self.old, "6 km", 11)  # newer than the producer's hour, possibly withdrawn
        pub = self.publish()
        self.assertEqual([g["name"] for g in pub["grids"] if not g.get("model")], ["2 km"])
        self.assertTrue(grid(pub, "2 km")["reused"])
        self.old["grids"].remove(grid(self.old, "2 km"))
        self.assertIsNone(self.publish())

    def test_whole_file_reuse_marks_models_and_survives_recheck(self):
        grid(self.current, "2 km")["nu"] = "i8:"
        for g in self.old["grids"]:
            at(self.old, g["name"], 20)
        pub = self.publish()
        self.assertTrue(all(g["reused"] for g in pub["grids"]))
        self.current = pub
        self.assertEqual(self.publish(old=False), pub)

    def test_bad_model_or_hold_flags(self):
        for label, fields in (("2 km", {"model": 0}), ("model", {"model": "yes"}),
                              ("model", {"reused": "false"}), ("2 km", {"reused": 1}),
                              ("2 km", {"held": "no"}), ("2 km", {"keptNewer": True}),
                              ("2 km", {"freshEnd": NOW.isoformat()})):
            with self.subTest(label=label, fields=fields):
                self.current = copy.deepcopy(self.old)
                grid(self.current, label).update(fields)
                self.assertIsNone(self.publish(old=False))
        self.current = copy.deepcopy(self.old)
        grid(self.old, "6 km")["reused"] = "false"
        self.assertNotIn("6 km", [g["name"] for g in self.publish()["grids"]])

    def test_bad_daily_radar(self):
        for mode in ("future", "insufficient", "speed"):
            with self.subTest(mode=mode):
                self.current = copy.deepcopy(self.old)
                g = grid(self.current, "2 km")
                if mode == "future": g["dayEnd"] = "2030-01-01T00:00Z"
                if mode == "insufficient": g["dayHours"] = 11
                if mode == "speed":
                    for key in ("du", "dv"):
                        packed = bytearray(base64.b64decode(g[key][3:]))
                        packed[next(i for i, v in enumerate(packed) if v != 128)] = 127
                        g[key] = "i8:" + base64.b64encode(packed).decode()
                self.assertIsNone(self.publish(old=False))

    def test_next_build_after_expired_grid_disappears(self):
        import currents
        # The previous build omitted a grid. A failed download on this build
        # should not discard the other feed, even when the first one failed.
        base = copy.deepcopy(self.current)
        for missing, healthy in (("6 km", "2 km"), ("2 km", "6 km")):
            with self.subTest(missing=missing):
                self.current = copy.deepcopy(base)
                at(self.current, missing, 49)
                at(self.current, healthy, 3)
                self.old = copy.deepcopy(self.current)
                previous = self.publish()
                self.assertEqual([g["name"] for g in previous["grids"] if not g.get("model")], [healthy])
                self.path.unlink()
                fresh = at(self.current, healthy, 2)
                fresh["src"] = "dods.ndbc.noaa.gov"
                results = [RuntimeError("offline") if name == missing else (None, fresh["src"])
                           for name, *_ in currents.GRIDS]
                with patch.object(currents, "download", side_effect=results) as download, \
                     patch.object(currents, "grid", return_value=fresh), \
                     patch.object(currents, "live_copy", return_value=previous) as fetch, \
                     patch.object(currents, "OUT", str(self.path)), contextlib.redirect_stdout(io.StringIO()) as log:
                    currents.main()
                fetch.assert_called_once()
                self.assertEqual(download.call_count, 2)
                self.assertIn(f"no live {missing} grid", log.getvalue())
                self.current = json.loads(self.path.read_bytes())
                self.assertEqual(self.current["grids"], [fresh])
                self.assertEqual(self.publish(old=False), self.current)

    def test_no_downloads_and_no_live_grids(self):
        import currents
        with patch.object(currents, "download", side_effect=RuntimeError("offline")), \
             patch.object(currents, "live_copy", return_value={}) as fetch, \
             patch.object(currents, "OUT", str(self.path)), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                currents.main()
        fetch.assert_called_once()
        self.assertFalse(self.path.exists())

    def test_radar_cutoff_for_surface_and_depth(self):
        import model_currents as mc
        import model_depth as md
        now = NOW.replace(minute=0, second=0)
        g = at(self.current, "6 km", 6)
        end = now - 6 * mc.H
        self.assertEqual(mc.radar_hour([g], now), (g, end, end))
        self.assertEqual(md.depth_hour([g], now), end)
        self.assertEqual(mc.radar_hour([g], now + dt.timedelta(seconds=1)), (None, None, now))
        self.assertEqual(md.depth_hour([g], now + dt.timedelta(seconds=1)), now)
        self.assertEqual(mc.radar_hour([dict(g, reused=True)], now), (None, None, now))
        kept = dict(g, reused=True, keptNewer=True, freshEnd="2026-12-18T21:00Z")
        self.assertEqual(mc.radar_hour([kept], now), (kept, end, end))
        self.assertEqual(mc.radar_hour([kept], NOW), (None, None, now))
        for bad in (None, "bad", "2026-12-19T05:00Z", "2026-12-19T01:00", "2026-12-19T1:00Z",
                    "2026-12-19T01:30Z", "2026-12-19T01:00-08:00"):
            with self.subTest(bad=bad):
                self.assertEqual(mc.radar_hour([dict(g, nowEnd=bad)], now), (None, None, now))

    def test_model_scores_only_recent_grids_without_changing_radar(self):
        import model_currents as mc

        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return NOW

        # A stale 6 km comparison used to let the daily mean replace the
        # current model. Only a recent 6 km comparison can do that now.
        field = mc.np.full((mc.NY, mc.NX), .12)
        day = -field
        run = ("20261219", NOW.replace(hour=3, minute=0, second=0))
        for near, outer, allowed in ((2, 13, ["2 km"]), (7, 2, ["6 km"]), (8, 9, [])):
            with self.subTest(near=near, outer=outer):
                radar = [at(self.current, "2 km", near), at(self.current, "6 km", outer)]
                self.path.write_text(json.dumps({"grids": radar}))
                def score(grids, u, v, which, **kwargs):
                    self.assertEqual([g["name"] for g in grids], allowed)
                    return (1.0 if u is day else 0.0), 50
                with patch.object(mc.dt, "datetime", Clock), patch.object(mc, "OUT", str(self.path)), \
                     patch.object(mc, "latest_run", return_value=run), patch.object(mc, "get", return_value=""), \
                     patch.object(mc, "blocks", return_value=dict.fromkeys(("lat_rho", "lon_rho", "mask_rho", "angle"))), \
                     patch.object(mc, "mean_uv", return_value=()) as means, \
                     patch.object(mc, "regrid", side_effect=[(field, field), (day, day)]), \
                     patch.object(mc, "score", side_effect=score), contextlib.redirect_stdout(io.StringIO()):
                    mc.main()
                self.assertEqual(means.call_count, 2)
                pub = json.loads(self.path.read_bytes())
                self.assertEqual(pub["grids"][:-1], radar)
                model = grid(pub, "model")
                use_day = "6 km" in allowed
                self.assertEqual(model.get("nowFrom"), "day" if use_day else None)
                self.assertEqual(model["nu"], mc.pack(day if use_day else field))
                self.assertEqual(model["qc"]["agreeNow"], 1.0 if use_day else None)
                self.assertEqual(model["qc"]["nDay"], 50 if allowed else 0)


if __name__ == "__main__":
    unittest.main()
