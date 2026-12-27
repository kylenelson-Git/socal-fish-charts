"""Exercise watch.assess on station and satellite timestamps, entirely offline."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import watch


NOW = datetime(2026, 12, 30, 1, 15, tzinfo=timezone.utc)
CHECKED = NOW - timedelta(hours=3)
SECTORS = ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B")


def assess(*, stations=None, checked=CHECKED, feeds=None, chart=NOW):
    # Only the inputs for the sources under test. The other feeds can be absent.
    stamp = NOW.isoformat()
    return watch.assess(NOW, {
        "stamps": {"v": 1, "built": stamp, "lanes": {"full": stamp},
                   "feeds": {"buoys": stamp, "chart": chart.isoformat()}},
        "now": {"stations": stations},
        "status": {"checked": checked.isoformat(), "feeds": feeds or {}},
    })


def station(t=NOW):
    return dict.fromkeys(("waveT", "windT", "waterT"), t.isoformat())


def sectors(copy_age, observation_age):
    # One sector has the oldest download but the newest observation.
    feeds = {name: {"good": CHECKED.isoformat(),
                    "last": (CHECKED - timedelta(days=6)).isoformat()} for name in SECTORS}
    feeds["olci_S3B"] = {"good": (CHECKED - copy_age).isoformat(),
                         "last": (CHECKED - observation_age).isoformat()}
    return feeds


class DataAge(unittest.TestCase):
    def assert_working(self, key, result):
        bad, ok, how = result
        self.assertIn(key, ok)
        self.assertNotIn(key, bad)
        self.assertNotIn(key, how)

    def test_fifth_wave_at_each_time_limit(self):
        for minutes, counts in ((90, True), (91, False), (-360, True), (-361, False)):
            with self.subTest(minutes=minutes):
                rows = [station() for _ in range(5)]
                rows[-1]["waveT"] = (NOW + timedelta(minutes=minutes)).isoformat()
                result = assess(stations=rows)
                if counts:
                    self.assert_working("buoys", result)
                else:
                    bad, ok, how = result
                    self.assertIn("buoys", bad)
                    self.assertIsNone(bad["buoys"])
                    self.assertNotIn("buoys", ok)
                    self.assertEqual(how.get("buoys"), ("few", "4 with waves, 5 with wind, 5 with water temperature"))

    def test_each_kind_has_its_own_count(self):
        rows = [station() for _ in range(6)]
        del rows[0]["waveT"], rows[1]["waveT"], rows[2]["windT"]
        bad, ok, how = assess(stations=rows)
        self.assertIn("buoys", bad)
        self.assertIsNone(bad["buoys"])
        self.assertNotIn("buoys", ok)
        self.assertEqual(how.get("buoys"), ("few", "4 with waves, 5 with wind, 6 with water temperature"))

    def test_old_station_does_not_hide_five_fresh_ones(self):
        rows = [station(NOW - timedelta(days=1))] + [station() for _ in range(5)]
        self.assert_working("buoys", assess(stations=rows))

    def test_list_limits_with_recent_full_build(self):
        for minutes in (-540, 90):
            self.assert_working("list", assess(checked=NOW + timedelta(minutes=minutes)))
        for minutes in (-541, 91):
            checked = NOW + timedelta(minutes=minutes)
            bad, ok, _ = assess(checked=checked)
            self.assertNotIn("list", ok)
            self.assertEqual(bad.get("list"), checked if minutes < 0 else None)

    def test_both_satellite_limits_include_equality_at_check_time(self):
        feeds = sectors(timedelta(hours=24), timedelta(hours=120))
        self.assert_working("color", assess(feeds=feeds))

    def test_one_late_download_is_not_a_stalled_observation(self):
        age = timedelta(hours=24, minutes=1)
        bad, ok, how = assess(feeds=sectors(age, timedelta(days=2)))
        self.assertEqual(bad.get("color"), CHECKED - age)
        self.assertNotIn("color", ok)
        self.assertNotIn("color", how)

    def test_newest_observation_dates_the_stall(self):
        age = timedelta(hours=120, minutes=1)
        bad, ok, how = assess(feeds=sectors(timedelta(hours=1), age))
        self.assertEqual(bad.get("color"), CHECKED - age)
        self.assertNotIn("color", ok)
        self.assertEqual(how.get("color"), ("stalled", ""))

    def test_one_failed_sector_without_a_copy(self):
        feeds = sectors(timedelta(hours=1), timedelta(days=1))
        feeds["m_S3B"] = {"fails": 1}
        bad, ok, how = assess(feeds=feeds)
        self.assertIn("color", bad)
        self.assertIsNone(bad["color"])
        self.assertNotIn("color", ok)
        self.assertNotIn("color", how)

    def test_only_past_seven_days_does_the_sharp_map_explain_a_late_chart(self):
        chart = NOW - timedelta(hours=12)
        for minutes in (0, 1):
            with self.subTest(minutes=minutes):
                last = CHECKED - timedelta(days=7, minutes=minutes)
                feeds = {"m_l3s": {"good": CHECKED.isoformat(), "last": last.isoformat()}}
                bad, ok, how = assess(feeds=feeds, chart=chart)
                self.assertEqual(bad.get("sharp"), last)
                self.assertEqual(how.get("sharp"), ("stalled", ""))
                self.assertNotIn("chart", ok)
                if minutes == 0:
                    self.assertEqual(bad.get("chart"), chart)
                else:
                    self.assertNotIn("chart", bad)


if __name__ == "__main__":
    unittest.main()
