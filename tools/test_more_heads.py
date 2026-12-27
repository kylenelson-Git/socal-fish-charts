"""Feed notices at time boundaries, using invented reports and no downloads."""
import datetime as dt
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import heads

NOW = dt.datetime(2026, 12, 9, 20, tzinfo=dt.timezone.utc)


def ago(hours=0, minutes=0):
    return (NOW - dt.timedelta(hours=hours, minutes=minutes)).strftime("%Y-%m-%dT%H:%MZ")


def current():
    return {key: {"ok": True, "last": ago()} for key in ("m_l3s", "m_mur", "m_buoy", *heads.CHL)}


@patch.object(heads, "NOW", NOW)
def test_observation_age():
    for feeds, limit in [(("m_l3s",), 84), (("m_mur",), 84), (("m_buoy",), 6),
                         (heads.CHL, 120)]:
        report = current()
        for key in feeds:
            report[key]["last"] = ago(limit, 1)
        lines, _ = heads.lines(report, {}, False)
        assert len(lines) == 1 and "nothing new since" in lines[0], lines
        # One current sensor in a composite suffices, including the exact limit.
        report[feeds[-1]]["last"] = ago(limit)
        assert heads.lines(report, {}, False) == ([], None)


@patch.object(heads, "NOW", NOW)
def test_listing_age():
    report = current()
    status = {heads.CHL[0]: {"unknownSince": ago(35, 59)},
              heads.CHL[1]: {"unknownSince": ago(2)}}
    lines, _ = heads.lines(report, status, False)
    assert len(lines) == 1 and "right now" in lines[0], lines
    status[heads.CHL[0]]["unknownSince"] = ago(36)
    lines, _ = heads.lines(report, status, False)
    assert len(lines) == 1 and "36 hours" in lines[0] and "retired" in lines[0], lines


@patch.object(heads, "NOW", NOW)
def test_copy_pairing():
    report = current()
    report["m_l3s"].update({"stale": True, "from": ago(8)})
    report["m_mur"].update({"stale": True, "from": ago(12)})
    report[heads.CHL[0]].update({"stale": True, "last": ago(27), "from": ago(20)})
    report[heads.CHL[1]].update({"stale": True, "last": ago(24), "from": ago(15)})
    lines, oldest = heads.lines(report, {}, False)
    # Color has its own notice but does not date the temperature chart.
    assert oldest == NOW - dt.timedelta(hours=12)
    assert len(lines) == 3 and "Tue Dec 8, 4 PM download" in lines[-1], lines
    assert "newest observation Tue Dec 8, 9 AM" in lines[-1], lines


@patch.object(heads, "NOW", NOW)
def test_local_time_and_units():
    report = current()
    report["m_buoy"]["last"] = ago(48)
    lines, _ = heads.lines(report, {}, False)
    assert len(lines) == 1 and "Mon Dec 7, 12 PM (2 days)" in lines[0], lines
    report["m_buoy"]["last"] = ago(36)
    lines, _ = heads.lines(report, {}, False)
    assert "Tue Dec 8, 12 AM (36 hours)" in lines[0], lines


@patch.object(heads, "NOW", NOW)
def test_alternate_and_missing():
    report = current()
    report["m_mur"]["via"] = "alternative"
    assert heads.lines(report, {"m_mur": {"unknownSince": ago(40)}}, False) == ([], None)
    report["m_buoy"] = {"ok": False}
    assert heads.lines(report, {}, False) == ([], None)
    lines, _ = heads.lines(report, {}, True)
    assert len(lines) == 2 and "couldn’t be built" in lines[0], lines
    assert "buoy readings" in lines[1] and "no recent copy" in lines[1], lines


if __name__ == "__main__":
    for case in (test_observation_age, test_listing_age, test_copy_pairing,
                 test_local_time_and_units, test_alternate_and_missing):
        case()
        print("PASS", case.__name__)
