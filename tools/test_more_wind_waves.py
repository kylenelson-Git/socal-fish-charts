"""Exercise period and direction grids using only invented rows, clocks and files."""
import datetime as dt
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import wind  # noqa: E402

ORIGIN = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)


def stamp(hours, seconds=0):
    return (ORIGIN + dt.timedelta(hours=hours, seconds=seconds)).isoformat()


def sample(width, offset=0):
    # Gaps are wider than twice the matching tolerance so a missing match
    # cannot accidentally pick an adjacent frame.
    return {"t": [stamp(12 * i + offset) for i in range(8)],
            "p": [c * width for c in "ABCDEFGH"],
            "q": [c * width for c in "abcdefgh"]}


def main():
    grid = sample(3)
    pair = grid["p"], grid["q"]
    assert wind.map_waves(grid, grid["t"], 3) == pair
    assert wind.map_waves(grid, grid["t"][:-1], 3) is None
    for key in ("p", "q"):
        short = grid[key][:-1] + [grid[key][-1][:-1]]
        assert wind.map_waves({**grid, key: short}, grid["t"], 3) is None
    print("PASS eight aligned rows and both final widths")

    for sign in (-1, 1):
        times = grid["t"] + [stamp(sign * 3), stamp(sign * 3, sign)]
        p, q = wind.map_waves(grid, times, 3)
        assert p[-2:] == ["AAA", "!!!"] and q[-2:] == ["aaa", "!!!"]
        p, q = wind.map_waves(grid, times, 3, tol_h=1)
        assert p[-2:] == q[-2:] == ["!!!", "!!!"]
    print("PASS both time boundaries and an explicit smaller tolerance")

    far = sample(2, offset=6)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "copy.json"
        with patch.object(wind, "WAVES_LAST", str(path)), patch.object(wind, "live_copy", return_value=None):
            path.write_text(json.dumps({**grid, "wbuilt": stamp(-12, 1), "far": far}))
            kept = wind.kept_waves(grid["t"], 3, ORIGIN, far["t"], 2)
            assert kept and kept["wbuilt"] == stamp(-12, 1)
            assert (kept["p"], kept["q"]) == pair
            assert kept["far"] == (far["p"], far["q"])
            assert wind.kept_waves(grid["t"], 3, ORIGIN)["far"] is None
            path.write_text(json.dumps({**grid, "wbuilt": stamp(-12, -1), "far": far}))
            assert wind.kept_waves(grid["t"], 3, ORIGIN, far["t"], 2) is None
    print("PASS separate offshore clock and width, and the twelve-hour age boundary")


if __name__ == "__main__":
    main()
