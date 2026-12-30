"""Local, invented-data tests for the opt-in temperature history writer."""
import base64
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import temp_loop


GRID = {"lat0": 0, "lon0": 0, "res": 0.1, "nx": 2, "ny": 2}
GRID_BAJA = {**GRID, "lat0": -1}
BUILD = "2026-12-21T00:00Z"
TODAY = date(2026, 12, 21)
NOTE = "Satellite where the water was clear that day, the daily blend under clouds"
BREAKS = [[[0, 0], [0.1, 0.1]]]


def packed(tag="t8", cells=b"\x21\x22\xff\x23"):
    return tag + ":" + base64.b64encode(cells).decode()


def frame(day_of_month, **changes):
    return {"day": f"2026-12-{day_of_month:02}", "t": packed(), "clear": 71, "brk": BREAKS, **changes}


class TemperatureLoopTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.data, self.carry = root / "data", root / "carry"
        self.data.mkdir()
        self.out = self.data / "temp-loop"

    def save(self, name, value):
        (self.data / name).write_text(json.dumps(value))

    def main_maps(self, days, built=BUILD, history_built=None):
        self.save("app.json", {"v": 1, "grid": GRID, "built": built})
        self.save("history.json", {"v": 1, "built": history_built or built, "note": NOTE, "days": days})

    def baja_map(self, day):
        self.save("baja.json", {"v": 1, "built": BUILD, "t": {
            **GRID_BAJA, "day": f"2026-12-{day:02}", "temp": packed("t15"),
            "brk": [], "src": "Invented satellite blend", "range": [65, 78],
        }})

    def run_writer(self, today=TODAY, regions=("main", "baja")):
        temp_loop.write(self.data, self.carry, today, regions=regions)

    def index(self, region="main"):
        return json.loads((self.out / region / "index.json").read_bytes())

    def day_file(self, row, region="main", root=None):
        return (root or self.out) / region / row["file"]

    def dates(self, region="main"):
        return [row["day"] for row in self.index(region)["days"]]

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_publication_modes_even_for_reused_files(self):
        self.main_maps([frame(20)])
        self.baja_map(20)
        old = os.umask(0o077)
        try:
            for attempt in range(2):
                self.run_writer()
                for top in (self.carry, self.out):
                    for path in [top, *top.rglob("*")]:
                        self.assertEqual(path.stat().st_mode & 0o777,
                                         0o755 if path.is_dir() else 0o644, str(path))
                        if attempt == 0:
                            path.chmod(0o700 if path.is_dir() else 0o600)
        finally:
            os.umask(old)

    def test_seen_mask_survives_archive_beside_legacy_dates(self):
        self.main_maps([frame(18), frame(19, seen="0A=="), frame(20, seen="AA==")])
        self.run_writer()
        self.main_maps([])
        self.run_writer()
        old, observed, empty = [json.loads(self.day_file(row).read_bytes()) for row in self.index()["days"]]
        self.assertNotIn("seen", old)
        self.assertEqual(observed["seen"], "0A==")  # cells 0,1,3, most significant bit first
        self.assertEqual(empty["seen"], "AA==")

    def test_unusable_evidence_cannot_claim_a_missing_temperature(self):
        for bad in ("IA==", "AQ==", "====", "AAAA", "", None, 1):
            self.main_maps([frame(20, seen=bad)])
            self.run_writer()
            row, = self.index()["days"]
            self.assertNotIn("seen", json.loads(self.day_file(row).read_bytes()))

    def test_southern_color_days(self):
        import baja_color
        from unittest.mock import patch
        self.main_maps([frame(20)])
        self.color()
        cells = bytes([60, 255, 120]) * (237 * 241 // 3)
        color = dict(baja_color.GRID, day="2026-12-19", chl=packed("c8", cells))
        self.save("baja-color.json", color)
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        self.assertFalse((self.out/"color-baja").exists())
        with patch.object(temp_loop, "BAJA_COLOR_DAYS", True, create=True):
            temp_loop.write(self.data, self.carry, TODAY, color=True)
            self.assertTrue((self.out/"color-baja"/"index.json").exists())
            self.assertEqual(self.dates("color-baja"), ["2026-12-19"])
            self.assertEqual(self.dates("color"), ["2026-12-21"])
            row = self.index("color-baja")["days"][0]
            frame1 = json.loads(self.day_file(row, "color-baja").read_bytes())
            self.assertEqual(frame1["chl"], color["chl"])
            self.assertEqual(frame1["credit"], baja_color.CREDIT)
            self.assertTrue(frame1["estimate"])
            self.assertNotIn("age", frame1)
            self.save("baja-color.json", dict(color, day="2026-12-20"))
            temp_loop.write(self.data, self.carry, TODAY, previous=[self.out/"carry.zip"], color=True)
            for bad in [dict(credit=""), dict(lat0=0), dict(chl=packed("c8")), dict(region="main")]:
                self.save("baja-color.json", dict(color, day="2026-12-21", **bad))
                temp_loop.write(self.data, self.carry, TODAY, color=True)
                self.assertEqual(self.dates("color-baja"), ["2026-12-19","2026-12-20"])
                self.assertEqual(self.dates("color"), ["2026-12-21"])

    def color(self, built="2026-12-21T20:00Z", **changes):
        chl = {"now":packed("c8", b"\x42\x51\xff\x37"),"age":packed("i8", b"\x00\x01\xff\x00"),
               "days":["Dec 20","Dec 21"],"range":[-1.0,.4],"pm":True,"pmBy":"PACE",
               "est":[None,"PACE"],"s3":False,"cbrk":BREAKS,
               "pass":{"t":"2026-12-21T19:55Z","pct":40}}
        chl.update(changes)
        self.save("app.json",dict(v=1,grid=GRID,built=built,chl=chl))
        return chl

    def test_color_off_then_records_one_published_composite(self):
        chl = self.color()
        self.run_writer()
        self.assertFalse((self.out/"color").exists())
        temp_loop.write(self.data,self.carry,TODAY,color=True)
        self.assertEqual(self.dates("color"),["2026-12-21"])
        row = self.index("color")["days"][0]
        obj = json.loads(self.day_file(row,"color").read_bytes())
        self.assertEqual(obj["chl"],chl)
        self.assertEqual(obj["grid"],GRID)
        self.assertEqual(obj["region"],"color")
        if os.name == "posix":
            self.assertEqual(self.day_file(row,"color").stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.index("main")["days"],[])

    def test_restored_color_pass_cannot_follow_source_build(self):
        self.color()
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        index = self.index("color")
        index["days"][0]["sourceBuilt"] = "2026-12-21T19:54:00+00:00"
        (self.carry / "color/index.json").write_text(json.dumps(index))
        (self.data / "app.json").unlink()
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        self.assertEqual(self.dates("color"), [])
        self.assertEqual(self.index("color")["missing"], ["2026-12-21"])
        self.color()
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        self.assertEqual(self.dates("color"), ["2026-12-21"])

    def test_duplicate_repair_cannot_undo_a_color_correction(self):
        self.color()
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        old = self.index("color")["days"][0]
        raw = self.day_file(old, "color").read_bytes()
        self.color(built="2026-12-21T21:00Z", now=packed("c8", bytes([10, 20, 255, 30])))
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        index = self.index("color")
        newest = index["days"][0]
        index["repair"] = [old]
        (self.carry / "color/index.json").write_text(json.dumps(index))
        self.day_file(old, "color", self.carry).write_bytes(raw)
        (self.data / "app.json").unlink()
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        self.assertEqual(self.index("color")["days"], [newest])
        # If only the older file exists, never silently downgrade.
        index["days"], index["repair"] = [old], [newest]
        (self.carry / "color/index.json").write_text(json.dumps(index))
        self.day_file(old, "color", self.carry).write_bytes(raw)
        self.day_file(newest, "color", self.carry).unlink()
        temp_loop.write(self.data, self.carry, TODAY, color=True)
        self.assertEqual(self.dates("color"), [])
        self.assertEqual(self.index("color")["repair"], [newest])

    def test_approved_enabled_command_publishes_color_without_an_extra_flag(self):
        now = datetime.now(timezone.utc)
        today = temp_loop.pacific_day(now)
        labels = [f"{d:%b} {d.day}" for d in (today - timedelta(days=1), today)]
        self.color(built=now.isoformat(), days=labels, **{"pass": None})
        subprocess.run([sys.executable, temp_loop.__file__, "--data", str(self.data),
                        "--carry", str(self.carry), "--enable"], check=True)
        self.assertEqual(self.dates("color"), [str(today)])
        with ZipFile(self.out / "carry.zip") as archive:
            self.assertEqual(json.loads(archive.read("color/index.json")), self.index("color"))

    def test_color_flag_alone_never_enables_build(self):
        self.color()
        subprocess.run([sys.executable,temp_loop.__file__,"--data",str(self.data),
                        "--carry",str(self.carry),"--color"],check=True)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.carry.exists())

    def test_color_grid_and_source_day_fail_closed(self):
        for changes in [dict(now=packed('t8')),dict(age=packed('i8',b'\x00\x02\xff\x00')),
                        dict(age=packed('i8',b'\xff'*4)),dict(age='i8:bad'),
                        dict(days=['Dec 20','Dec 22']),dict(days=['Dec 21','Dec 20']),
                        dict(days=['Dec 20','Feb 30']),dict(est=['foo']),
                        dict(cbrk=[['bad']]),dict(now='c8:AA=='),dict(range=[1,-1]),
                        {'pass':dict(t="2026-12-22T02:00Z",pct=10)}]:
            with self.subTest(changes=changes):
                self.color(**changes)
                temp_loop.write(self.data,self.carry,TODAY,color=True)
                self.assertFalse(self.dates('color'))

    def test_color_retention_year_boundary_two_copies_and_repair(self):
        end = date(2027,1,4)
        for n in range(23,-1,-1):
            d = end-timedelta(days=n)
            labels=[f"{k:%b} {k.day}" for k in (d-timedelta(days=1),d)]
            self.color(built=str(d)+"T20:00Z",days=labels,**{'pass':dict(t=str(d)+"T19:00Z",pct=50)})
            temp_loop.write(self.data,self.carry,d,color=True)
        self.assertEqual(self.dates("color"),[str(end-timedelta(days=n)) for n in range(19,-1,-1)])
        first, second = self.data.parent/"a.zip", self.data.parent/"b.zip"
        shutil.copy(self.out/"carry.zip",first)
        self.color(built=str(end)+"T21:00Z",days=labels,now=packed('c8',b'\x01\x02\xff\x03'),
                   **{'pass':dict(t=str(end)+"T19:00Z",pct=50)})
        temp_loop.write(self.data,self.carry,end,color=True)
        shutil.copy(self.out/"carry.zip",second)
        newest=self.index("color")["days"][-1]
        (self.data/"app.json").unlink()
        for i,archives in enumerate(([second,first],[first,second],[self.data/"missing",second])):
            temp_loop.write(self.data,self.data.parent/str(i),end,previous=archives,color=True)
            self.assertEqual(self.index('color')['days'][-1],newest)
            self.assertEqual(len(self.dates("color")),20)
        damaged=self.data.parent/"bad.zip"
        with ZipFile(second) as src, ZipFile(damaged,"w") as dest:
            for name in src.namelist():
                dest.writestr(name,b'bad' if name.endswith(newest['file']) else src.read(name))
        temp_loop.write(self.data,self.data.parent/"broken",end,previous=[first,damaged],color=True)
        self.assertEqual(self.index('color')['repair'],[newest])
        self.assertEqual(len(self.dates("color")),19)
        temp_loop.write(self.data,self.data.parent/"fixed",end,previous=[damaged,second],color=True)
        self.assertEqual(self.index('color')['days'][-1],newest)

    def test_disabled_cli_never_creates_files(self):
        self.main_maps([frame(20)])
        subprocess.run([sys.executable, temp_loop.__file__, "--data", str(self.data),
                        "--carry", str(self.carry)], check=True)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.carry.exists())

    def test_enabled_cli_with_only_cache_and_clean_data_directory(self):
        today = temp_loop.pacific_day(datetime.now(timezone.utc))
        self.main_maps([frame(20, day=(today - timedelta(days=1)).isoformat())])
        self.run_writer(today)
        fresh = self.data.parent / "fresh"
        subprocess.run([sys.executable, temp_loop.__file__, "--data", str(fresh),
                        "--carry", str(self.carry), "--enable"], check=True)
        new = fresh / "temp-loop" / "main"
        original = self.out / "main"
        self.assertEqual({p.name: p.read_bytes() for p in original.iterdir()},
                         {p.name: p.read_bytes() for p in new.iterdir()})

    def test_zero_one_seven_and_twenty_days_with_retention(self):
        self.run_writer(regions=("main",))
        self.assertEqual(self.dates(), [])
        for lo, hi, count in [(1, 2, 1), (2, 8, 7), (8, 21, 20), (21, 22, 20)]:
            self.main_maps([frame(i) for i in range(lo, hi)])
            self.run_writer(regions=("main",))
            self.assertEqual(len(self.dates()), count)
        self.assertEqual(self.dates()[0], "2026-12-02")
        self.assertEqual(self.dates()[-1], "2026-12-21")
        self.assertEqual(len(list((self.carry / "main").glob("2026-*.json"))), 20)
        self.assertEqual(len(list((self.out / "main").glob("2026-*.json"))), 20)
        self.run_writer(date(2027, 1, 11), regions=("main",))
        self.assertEqual(self.dates(), [])

    def test_region_grid_and_own_daily_metadata(self):
        self.main_maps([frame(18, t16=packed("t16")), frame(20, clear=None)])
        self.baja_map(19)
        inputs = {p.name: p.read_bytes() for p in self.data.glob("*.json")}
        self.run_writer()
        self.assertEqual(self.index()["missing"], ["2026-12-19"])
        main = self.index()["days"][0]
        raw = self.day_file(main).read_bytes()
        self.assertEqual(main["bytes"], len(raw))
        payload = json.loads(raw)
        self.assertEqual(payload["grid"], GRID)
        self.assertEqual(payload["temp"], packed("t16"))
        self.assertEqual((payload["clear"], payload["brk"], payload["note"]), (71, BREAKS, NOTE))
        self.assertIsNone(json.loads(self.day_file(self.index()["days"][1]).read_bytes())["clear"])
        baja = self.index("baja")["days"][0]
        payload = json.loads(self.day_file(baja, "baja").read_bytes())
        self.assertEqual(payload["grid"], GRID_BAJA)
        self.assertEqual(payload["day"], "2026-12-19")
        self.assertEqual(payload["temp"], packed("t15"))
        self.assertEqual(payload["range"], [65, 78])
        self.assertEqual(payload["source"], "Invented satellite blend")
        self.assertIsNone(payload["clear"])
        self.assertEqual(inputs, {p.name: p.read_bytes() for p in self.data.glob("*.json")})

    def test_corrupt_day_and_bad_source_do_not_stop_other_dates(self):
        self.main_maps([frame(17), frame(18), frame(19)])
        self.baja_map(20)
        self.run_writer()
        broken = self.index()["days"][1]
        self.day_file(broken, root=self.carry).write_bytes(b"damaged")
        self.main_maps([frame(20)], history_built="2026-12-20T00:00Z")
        self.run_writer()
        self.assertEqual(self.dates(), ["2026-12-17", "2026-12-19"])
        self.assertEqual(self.index()["missing"], ["2026-12-18"])
        self.assertEqual(self.dates("baja"), ["2026-12-20"])
        self.assertFalse(self.day_file(broken).exists())

    def test_new_valid_same_day_gets_new_file_older_and_bad_inputs_keep_it(self):
        self.main_maps([frame(19), frame(20)])
        self.run_writer()
        first, old = self.index()["days"]
        self.main_maps([frame(19), frame(20, clear=80)], built="2026-12-21T01:00Z")
        self.run_writer()
        still_first, revised = self.index()["days"]
        self.assertEqual(first["file"], still_first["file"])
        self.assertNotEqual(old["file"], revised["file"])
        self.assertFalse(self.day_file(old).exists())
        self.main_maps([frame(20, clear=99)], built=BUILD)
        self.run_writer()
        self.main_maps([frame(20, t="t16:???")], built="2026-12-21T02:00Z")
        self.run_writer()
        self.assertEqual(self.index()["days"][1], revised)

    def damaged_archive(self, name):
        broken = self.data.parent / "damaged.zip"
        with ZipFile(self.out / "carry.zip") as src, ZipFile(broken, "w") as dst:
            for path in src.namelist():
                dst.writestr(path, b"broken" if path == name else src.read(path))
        return broken

    def test_equal_source_repairs_only_the_indexed_file(self):
        self.main_maps([frame(19, clear=90)])
        self.run_writer()
        row = self.index()["days"][0]
        broken = self.damaged_archive("main/" + row["file"])
        temp_loop.write(self.data, self.carry, TODAY, previous=broken)
        self.assertEqual(self.index()["days"], [row])
        for stamp in (BUILD, "2026-12-20T14:00Z"):
            self.main_maps([frame(19, clear=10)], built=stamp)
            temp_loop.write(self.data, self.carry, TODAY, previous=broken)
            self.assertEqual(self.dates(), [])
            self.assertEqual(self.index()["missing"], [frame(19)["day"]])
            broken = self.out / "carry.zip"
        self.main_maps([frame(19, clear=90)])
        temp_loop.write(self.data, self.carry, TODAY, previous=broken)
        self.assertEqual(self.index()["days"], [row])

    def test_reseed_only_region_with_corrupted_index(self):
        self.main_maps([frame(18)])
        self.baja_map(19)
        self.run_writer()
        damaged = self.damaged_archive("main/index.json")
        self.main_maps([frame(20)])
        self.baja_map(20)
        self.assertEqual(temp_loop.write(self.data, self.carry, TODAY, previous=damaged), [])
        self.assertEqual(self.dates(), [frame(20)["day"]])
        self.assertEqual(self.dates("baja"), [frame(i)["day"] for i in (19,20)])

    def test_quick_build_uses_published_correction_with_old_or_empty_cache(self):
        self.main_maps([frame(17), frame(19, clear=60)])
        self.run_writer()
        stale = self.data.parent / "stale"
        shutil.copytree(self.carry, stale)
        self.main_maps([frame(19, clear=95)], built="2026-12-21T01:00Z")
        self.run_writer()
        published = self.out / "carry.zip"
        expected = self.index()
        self.main_maps([frame(19, clear=60)], built=BUILD)
        for i, carry in enumerate((stale, self.data.parent / "empty")):
            quick = self.data.parent / f"quick-{i}"
            quick.mkdir()
            for name in ("app.json", "history.json"):
                shutil.copy(self.data / name, quick / name)
            self.assertEqual(temp_loop.write(quick, carry, TODAY, previous=published), [])
            directory = quick / "temp-loop" / "main"
            actual = json.loads((directory / "index.json").read_bytes())
            self.assertEqual(actual, expected)
            for row in actual["days"]:
                self.assertEqual((directory / row["file"]).stat().st_size, row["bytes"])
            day = json.loads((directory / actual["days"][-1]["file"]).read_bytes())
            self.assertEqual(day["clear"], 95)

    def test_failed_download_seeds_next_publish_from_matched_maps_only(self):
        self.main_maps([frame(15), frame(18, clear=44)])
        self.run_writer()
        previous = self.out / "carry.zip"
        self.assertTrue(previous.exists())
        for stage, day, expected in [("outage", 19, [19]), ("restored", 20, [19, 20])]:
            self.data = Path(self.temp.name) / stage
            self.data.mkdir()
            self.main_maps([frame(day)])
            if stage == "outage":
                previous = Path(self.temp.name) / "no-download.zip"
            self.assertEqual(temp_loop.write(self.data, self.carry, TODAY, previous=previous), [])
            self.out = self.data / "temp-loop"
            self.assertEqual(self.dates(), [frame(i)["day"] for i in expected])
            previous = self.out / "carry.zip"
            self.assertTrue(previous.exists())
            for row in self.index()["days"]:
                self.assertTrue(self.day_file(row).exists())

    def test_site_down_once_and_five_consecutive_fresh_builds(self):
        cache, site = self.data.parent / "cache.zip", self.data.parent / "missing.zip"
        self.main_maps([frame(i) for i in range(2, 16)])
        self.baja_map(14)
        self.run_writer()
        for i in range(16, 21):
            shutil.copy(self.out / "carry.zip", cache)
            shutil.rmtree(self.out)
            self.main_maps([frame(i)])
            self.baja_map(i)
            self.assertEqual(temp_loop.write(self.data, self.carry / str(i), TODAY, previous=[site, cache]), [])
            self.assertEqual(self.dates(), [frame(n)["day"] for n in range(2, i+1)])
            self.assertIn(frame(14)["day"], self.dates("baja"))

    def test_local_retry_keeps_newer_verified_dates_across_download_failure(self):
        cache = self.data.parent / "backup.zip"
        self.main_maps([frame(i) for i in range(15,18)])
        self.run_writer()
        shutil.copy(self.out / "carry.zip", cache)
        self.main_maps([frame(18), frame(19)])
        self.run_writer()
        self.main_maps([frame(20)])
        temp_loop.write(self.data, self.carry, TODAY, previous=[self.data / "missing.zip", cache])
        wanted = [frame(i)['day'] for i in range(15,21)]
        self.assertEqual(self.dates(), wanted)
        with ZipFile(self.out / "carry.zip") as archive:
            self.assertEqual([r['day'] for r in json.loads(archive.read('main/index.json'))['days']], wanted)

    def test_two_day_old_cache_supplies_missing_day_but_not_older_correction(self):
        cache, site = self.data.parent / "cache.zip", self.data.parent / "site.zip"
        self.main_maps([frame(9), frame(15, clear=50)], built="2026-12-19T00:00Z")
        self.run_writer()
        shutil.copy(self.out / "carry.zip", cache)
        self.main_maps([frame(15, clear=92), frame(19)])
        temp_loop.write(self.data, self.data.parent / "fresh", TODAY)
        shutil.copy(self.out / "carry.zip", site)
        self.main_maps([])
        for sources in ([site, cache], [cache, site]):
            temp_loop.write(self.data, self.carry, TODAY, previous=sources)
            self.assertEqual(self.dates(), [frame(i)["day"] for i in (9, 15, 19)])
            self.assertEqual(json.loads(self.day_file(self.index()["days"][1]).read_bytes())["clear"], 92)

    def test_broken_newer_day_never_replaced_by_older_cache(self):
        cache = self.data.parent / "cache.zip"
        self.main_maps([frame(19, clear=50)], built="2026-12-19T00:00Z")
        self.run_writer()
        shutil.copy(self.out / "carry.zip", cache)
        self.main_maps([frame(19, clear=91)])
        self.run_writer()
        bad = self.damaged_archive("main/" + self.index()["days"][0]["file"])
        self.main_maps([])
        for sources in ([bad, cache], [cache, bad]):
            shutil.rmtree(self.carry)   # no intact matching correction is available locally
            temp_loop.write(self.data, self.carry, TODAY, previous=sources)
            self.assertEqual(self.dates(), [])
            self.assertEqual(self.index()['missing'], [frame(19)['day']])

    def test_both_copies_unreadable_warn_and_seed_current_maps(self):
        from contextlib import redirect_stderr
        from io import StringIO
        self.main_maps([frame(16)])
        self.run_writer()
        self.main_maps([frame(20)])
        shutil.rmtree(self.carry)   # an empty runner with neither previous archive
        bad = self.data.parent / "bad.zip"
        bad.write_bytes(b"not a zip")
        warnings = StringIO()
        with redirect_stderr(warnings):
            temp_loop.write(self.data, self.carry, TODAY, previous=[bad, bad])
        self.assertEqual(self.dates(), [frame(20)["day"]])
        self.assertIn("seeding", warnings.getvalue())

    def test_pass_corrections_survive_damage_and_an_omitted_feed(self):
        def sample(hour, seen):
            return dict(sat='NOAA-20', seen=seen, day=str(TODAY), t=f'{TODAY}T{hour}:00Z',
                        grid=GRID, t16=packed('t16'), credit='Invented')
        self.main_maps([frame(20)])
        old, broken, good = [self.data.parent / (n+'.zip') for n in ('old','broken','good')]
        for hour, dest in [(20,old),(21,good)]:
            self.save('daypass.json', dict(v=1,built=f'{TODAY}T{hour}:00Z',
                                            passes=[sample(18,hour),sample(19,50)]))
            temp_loop.write(self.data,self.carry,TODAY,passes=True)
            shutil.copy(self.out/'carry.zip', dest)
        rows = self.index()['passes']
        with ZipFile(good) as source, ZipFile(broken,'w') as target:
            for name in source.namelist():
                target.writestr(name,b'bad' if name.endswith(rows[1]['file']) else source.read(name))
        for n, copies in enumerate(([old,broken],[broken,old])):
            carry = self.data.parent/str(n)
            temp_loop.write(self.data,carry,TODAY,previous=copies,passes=self.data/'absent')
            self.assertEqual(self.index()['passes'], rows[:1])
            self.assertEqual(self.index()['passRepair'], rows[1:])
            temp_loop.write(self.data,carry,TODAY,previous=[old,self.out/'carry.zip'])
            self.assertEqual(self.index()['passes'], rows[:1])
            temp_loop.write(self.data,carry,TODAY,previous=[good])
            temp_loop.write(self.data,carry,TODAY)
            self.assertEqual(self.index()['passes'], rows)
            with ZipFile(self.out/'carry.zip') as archive:
                for row in rows:
                    self.assertEqual(archive.read('main/'+row['file']), self.day_file(row).read_bytes())

    def test_baja_pass_files(self):
        self.main_maps([frame(20)])
        self.baja_map(20)
        t = '2026-12-21T01:00Z'  # Dec 20 in California
        one = dict(t=t, day='2026-12-20', sat='NOAA-20', credit='Example', seen=63,
                   grid=dict(lat0=21.89, lon0=-118.81, nx=497, ny=504, res=.02),
                   t16=packed('t16', bytes([95]) * (497*504)), buoys=dict(n=3, mid=-2))
        feed = dict(v=1, region='baja', built='2026-12-21T02:00Z', **{'pass':one})
        self.save('daypass-baja.json', feed)
        self.save('daypass.json', dict(feed, region='main', **{'pass':dict(one, grid=GRID, t16=packed('t16'))}))
        with patch.object(temp_loop, 'KEEP_BAJA_PASSES', False):
            temp_loop.write(self.data, self.carry, TODAY, passes=True)
            self.assertNotIn('passes', self.index('baja'))
        temp_loop.write(self.data, self.carry, TODAY)
        self.assertFalse(self.index('baja').get('passes'))
        # With Baja retention enabled, --passes must include the crossing in both outputs.
        self.enterContext(patch.object(temp_loop, "KEEP_BAJA_PASSES", True))
        temp_loop.write(self.data, self.carry, TODAY, passes=True)
        rows = self.index('baja').get('passes', [])
        self.assertEqual([row['t'] for row in rows], [t])
        with ZipFile(self.out / 'carry.zip') as bundle:
            self.assertEqual(json.loads(bundle.read('baja/index.json'))['passes'], rows)
            self.assertEqual(json.loads(bundle.read('baja/' + rows[0]['file']))['pass'], one)
        temp_loop.write(self.data, self.carry, TODAY, passes=self.data / 'daypass.json')
        saved = self.index('baja')
        self.assertEqual(saved.get('passDays'), [one['day']])
        self.assertEqual([r['t'] for r in saved['passes']], [t])
        row = saved['passes'][0]
        self.assertNotEqual(row['file'], self.index()['passes'][0]['file'])
        obj = json.loads(self.day_file(row, 'baja').read_bytes())
        self.assertEqual(obj, {'v':1, 'region':'baja', 'pass':one})
        self.save('daypass-baja.json', dict(feed, **{'pass':None}))
        temp_loop.write(self.data, self.carry, TODAY, previous=[self.out/'carry.zip'], passes=True)
        self.assertEqual(self.index('baja')['passes'], [row])
        # A rollback hides passes in all public output but retains the local archive.
        with patch.object(temp_loop, 'KEEP_BAJA_PASSES', False):
            for _ in range(2):
                temp_loop.write(self.data, self.carry, TODAY, previous=[self.out/'carry.zip'], passes=True)
                self.assertFalse({'passes','passDays','passRepair'} & self.index('baja').keys())
                self.assertFalse(self.day_file(row, 'baja').exists())
                with ZipFile(self.out/'carry.zip') as archive:
                    self.assertNotIn('baja/'+row['file'], archive.namelist())
                self.assertTrue(self.day_file(row, 'baja', self.carry).exists())
        temp_loop.write(self.data, self.carry, TODAY, previous=[self.out/'carry.zip'], passes=True)
        self.assertEqual(self.index('baja')['passes'], [row])
        self.assertEqual(json.loads(self.day_file(row, 'baja').read_bytes()), obj)
        self.day_file(row, 'baja', self.carry).write_bytes(b'bad')
        temp_loop.write(self.data, self.carry, TODAY, passes=True)
        self.assertEqual(self.index('baja')['passRepair'], [row])
        self.assertEqual(self.index('baja')['passes'], [])
        for change in [dict(grid=GRID, t16=packed('t16')), dict(buoys=None), dict(buoys=dict(n=2,mid=0)),
                       dict(buoys=dict(n=4,mid=2.01)), dict(day=str(TODAY)), dict(t16=packed("t16"))]:
            self.save('daypass-baja.json', dict(feed, **{'pass':dict(one, **change)}))
            temp_loop.write(self.data, self.carry, TODAY, passes=True)
            self.assertFalse(self.index('baja')['passes'])
        self.save('daypass-baja.json', dict(feed, region='main'))
        temp_loop.write(self.data, self.carry, TODAY, passes=True)
        self.assertFalse(self.index('baja')['passes'])
        self.save('daypass-baja.json', feed)
        temp_loop.write(self.data, self.carry, TODAY, passes=True)
        self.assertEqual(self.index('baja')['passes'], [row])
        temp_loop.write(self.data, self.carry, TODAY+timedelta(days=20), passes=True)
        self.assertFalse(self.index('baja')['passes'])

    def test_pass_retention_reuses_writers_and_does_not_invent_pass_days(self):
        def sample(hour, seen):
            return dict(sat='NOAA-20', seen=seen, day='2026-12-21', t=f'2026-12-21T{hour}:00Z',
                        grid=GRID, t16=packed('t16'), credit='Invented', buoys=dict(n=3, mid=0))
        self.main_maps([frame(18),frame(20)])
        self.save('daypass.json', dict(v=1, built=BUILD, **{'pass':sample(17,60)}))
        self.run_writer()
        self.assertNotIn("passes", self.index())
        self.save('daypass.json', dict(v=1, built="2026-12-21T22:00Z", passes=[
            sample(18,20),sample(19,19),sample(20,52),sample(21,63)], **{'pass':sample(21,63)}))
        temp_loop.write(self.data,self.carry,TODAY,passes=True)
        rows=self.index()['passes']
        self.assertEqual([r['seen'] for r in rows],[63,52,20])
        self.assertEqual(self.index()['passDays'],[str(TODAY)])
        for row in rows:
            self.assertEqual(json.loads(self.day_file(row).read_bytes())['pass']['t'],row['t'])
        self.save('daypass.json', dict(v=1, built="2026-12-22T20:00Z", passes=[], **{'pass':None}))
        temp_loop.write(self.data,self.carry,TODAY+timedelta(days=1),passes=True,previous=[self.out/'carry.zip'])
        self.assertEqual(self.index()['passes'],rows)
        self.assertEqual(self.index()['passDays'],['2026-12-21','2026-12-22'])
        temp_loop.write(self.data,self.carry,TODAY+timedelta(days=21),passes=True)
        self.assertFalse(self.index()['passes'])

    def test_pacific_midnight_and_future_readings(self):
        self.assertEqual(temp_loop.pacific_day(datetime.fromisoformat("2026-12-21T07:59:59+00:00")),
                         date(2026, 12, 20))
        self.assertEqual(temp_loop.pacific_day(datetime.fromisoformat("2026-12-21T08:00:00+00:00")),
                         TODAY)
        self.main_maps([frame(20), frame(21), frame(22)])
        self.run_writer(date(2026, 12, 20))
        self.assertEqual(self.dates(), ["2026-12-20"])
        self.run_writer()
        self.assertEqual(self.dates(), ["2026-12-20", "2026-12-21"])

    def test_bad_shape_no_water_invalid_clear_and_breaks_are_missing(self):
        self.main_maps([frame(13), frame(14, t=packed(cells=b"\x01")),
                        frame(15, t=packed(cells=b"\xff"*4)), frame(16, clear=101),
                        frame(17, brk=[[[0, 0], ["wrong", 1]]]), frame(18)])
        self.run_writer()
        self.assertEqual(self.dates(), ["2026-12-13", "2026-12-18"])
        self.assertEqual(self.index()["missing"], [f"2026-12-{i}" for i in range(14, 18)])

    def test_baja_output_failure_leaves_main_available(self):
        self.main_maps([frame(20)])
        self.baja_map(19)
        (self.carry / "baja").mkdir(parents=True)
        (self.carry / "baja" / "index.json").mkdir()
        self.assertEqual(temp_loop.write(self.data, self.carry, TODAY), ["baja"])
        self.assertEqual(self.dates(), ["2026-12-20"])


if __name__ == "__main__":
    unittest.main()
