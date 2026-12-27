"""Boundary cases for the station reading filter, using invented series only."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import now


def filtered(step=30, **readings):
    n = len(next(iter(readings.values())))
    times = pd.date_range("2026-01-04", periods=n, freq=pd.Timedelta(minutes=step), tz="UTC")
    data = pd.DataFrame(float("nan"), index=range(n), columns=list(now.LIMITS))
    data["time"] = times
    for key, values in readings.items():
        data[key] = values
    return now.clean(data, "synthetic", "Fixture")


def test_wave_range():
    result = filtered(WVHT=[0.04, 0.05, 12.0, 12.1])
    assert result.WVHT.dropna().tolist() == [0.05, 12.0]


def test_temperature_departure():
    for value in [13.0, 17.0, 12.95, 17.05]:
        result = filtered(WTMP=[15.1, 15.0, 14.9, value])
        assert pd.isna(result.WTMP.iloc[-1]) == (value < 13 or value > 17)


def test_jump_edges():
    def last_kept(series, minutes=30):
        return pd.notna(filtered(step=minutes, WVHT=series).WVHT.iloc[-1])

    # A high spike must exceed BOTH bounds, and have a recent predecessor.
    assert last_kept([1, 1, 1, 3])
    assert last_kept([1, 1, 2, 3.7])
    assert not last_kept([1, 1, 2, 3.71])
    assert not last_kept([1, 1, 1, 4], 90)
    assert last_kept([1, 1, 1, 4], 91)
    # The low bound is strict too, with no predecessor time requirement.
    assert last_kept([3, 3, 3, 0.7])
    assert not last_kept([3, 3, 3, 0.69], 120)


def test_history():
    # Three earlier measurements are needed, and their median sets the bound.
    assert pd.notna(filtered(WVHT=[1, 1, 4]).WVHT.iloc[-1])
    assert pd.isna(filtered(WVHT=[2, 1, 1, 3.5]).WVHT.iloc[-1])
    assert pd.notna(filtered(WVHT=[1, 1, 2, 3.5]).WVHT.iloc[-1])
    # One missing reading doesn't reset the gap to the previous good reading.
    assert pd.notna(filtered(step=50, WVHT=[1, 1, 1, float("nan"), 4]).WVHT.iloc[-1])


def test_steady_sensors():
    # Exactly six identical fine readings covering exactly three hours.
    stuck = filtered(step=36, WVHT=[1.11]*6, WSPD=[4.0]*6, WD=[23.0]*6, GST=[7.0]*6)
    assert stuck[["WVHT", "WSPD", "WD", "GST"]].isna().all().all()
    assert filtered(step=35, WVHT=[1.11]*6).WVHT.notna().all()
    assert filtered(step=36, WVHT=[1.1]*6).WVHT.notna().all()
    assert filtered(step=36, WVHT=[1.12]+[1.11]*5).WVHT.notna().all()


if __name__ == "__main__":
    for case in (test_wave_range, test_temperature_departure, test_jump_edges,
                 test_history, test_steady_sensors):
        case()
        print("PASS", case.__name__)
