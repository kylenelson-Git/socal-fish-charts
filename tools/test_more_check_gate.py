"""Check chart publication boundaries in memory with invented grids and readings."""
import base64
import datetime as dt
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import check

NOON = dt.datetime(2026, 12, 19, 12, tzinfo=dt.timezone.utc)
GRID = dict(nx=2, ny=2, res=1, lon0=0, lat0=0)


def packed(cells):
    return "t8:" + base64.b64encode(bytes(cells)).decode("ascii")


def chart():
    buoys = [dict(id=str(i), lon=x, lat=y, f=68, f24=65, used=True)
             for i, (x, y) in enumerate([(0, 0), (1, 0), (0, 1)])]
    return dict(grid=GRID.copy(), temp=packed([100] * 4), stats={"loo": 1.5},
                built="2026-12-19T11:50Z", sdays=["2026-12-18"], days=[],
                headline={}, range=[61, 70], land=[], buoys=buoys)


def problems(d, live=True, time=NOON):
    with patch.object(check, "NOW", time):
        return check.check_app(d, live=live)


def test_buoy_selection():
    d = chart()
    assert problems(d) == []
    d["buoys"][-1]["used"] = False
    errors = problems(d)
    assert any("only 2 buoys tuned" in error for error in errors), errors
    assert any("only 2 of the buoys sit" in error for error in errors), errors


def test_independent_accuracy_limits():
    for error in (0, 1.51):
        d = chart()
        d["stats"]["loo"] = error
        assert any("accuracy check failed" in text for text in problems(d))
    for difference in (-1.1, -1, 1, 1.1):
        d = chart()
        for b in d["buoys"]:
            b["f24"] = 65 + difference
        errors = problems(d)
        rejected = any("published map misses" in text for text in errors)
        assert rejected == (abs(difference) > 1), (difference, errors)


def test_weights_and_boundaries():
    cells = [100, 255, 255, 120]
    assert check.grid_f(cells, GRID, 0, 0.65) is None
    assert check.grid_f(cells, GRID, 0, 0.64) == 65
    assert check.grid_f(cells, GRID, 1, 1) == 67
    assert check.grid_f(cells, GRID, 0.5, 0.5) == 66
    assert check.grid_f(cells, GRID, 0, 1.01) is None


def test_grid_coverage():
    d = chart()
    d["temp"] = packed([100, 100, 255, 255])
    assert not any("cover only" in text for text in problems(d))
    d["temp"] = packed([100, 255, 255, 255])
    assert any("cover only" in text for text in problems(d))
    d["grid"]["nx"] = 5
    for count in (2, 3):
        d["temp"] = packed([100] * (10 - count) + [254] * count)
        clipped = any("scale's ends" in text for text in problems(d))
        assert clipped == (count == 3)


def test_chart_age():
    d = chart()
    d["sdays"] = ["2026-12-09"]
    assert problems(d) == []
    assert any("newest satellite day" in s for s in problems(d, live=False))
    later = NOON + dt.timedelta(minutes=1)
    assert any("newest satellite day" in s for s in problems(d, time=later))
    d["sdays"] = []
    d["stats"].update(src="blend", blendDay="2026-12-18")
    assert problems(d) == []
    d["brk"] = [1]
    assert any("without the sharp map" in s for s in problems(d))


if __name__ == "__main__":
    for case in (test_buoy_selection, test_independent_accuracy_limits,
                 test_weights_and_boundaries, test_grid_coverage, test_chart_age):
        case()
        print("PASS", case.__name__)
