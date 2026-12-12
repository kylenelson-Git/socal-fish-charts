"""GOES-West's hourly looks for the temperature map's cloud gaps (big_model.py's GOES-West section, Dec 11, 2026).

Each hour is matched to the day's polar-satellite map before the hours are averaged. This is the math the back-test scored
(tools/goes_backtest.py, allday_looks: in deg C on GOES-West's grid); here it runs in deg F on the polar map's grid, and
tools/test_goes_fill.py checks the two give the same numbers.
"""
import datetime as dt
import numpy as np

MIN_SHARED = 200   # pixels an hour must share with the polar map to get an offset (fewer: the hour isn't used)
MIN_LOOKS = 2      # matched hours a pixel needs before it counts


def day_hours(times, day):
    """Which of GOES-West's hours (seconds since 1970, UTC) fall on the UTC day "YYYY-MM-DD"."""
    return np.array([dt.datetime.fromtimestamp(float(t), dt.timezone.utc).strftime("%Y-%m-%d") == day for t in times], dtype=bool)


def looks_on_grid(sst_c, ql, glat, glon, la0, lo0, R, ny, nx, F):
    """GOES-West's hours (hours x lat x lon, deg C, ACSPO quality flags) as hours x ny x nx in deg F on the polar map's grid
    (south-west corner la0, lo0; step R), NaN wherever there is no best-quality look (quality 5)."""
    out = np.full((sst_c.shape[0], ny, nx), np.nan)
    gi = np.rint((np.asarray(glat, float) - la0) / R).astype(int); gj = np.rint((np.asarray(glon, float) - lo0) / R).astype(int)
    oi = (gi >= 0) & (gi < ny); oj = (gj >= 0) & (gj < nx)
    good = (ql == 5) & np.isfinite(sst_c) & (sst_c > -50)
    v = np.where(good, F(np.where(good, sst_c, 0.0)), np.nan)
    out[:, gi[oi][:, None], gj[oj][None, :]] = v[:, oi, :][:, :, oj]
    return out


def hourly_composite(looks, polar):
    """Each hour shifted by its median gap to the polar map on the pixels both see (MIN_SHARED or more, else the hour is
    dropped), then averaged per pixel where MIN_LOOKS or more hours saw it.
    Returns (composite on polar's grid, [offset or None for each hour]); offsets are polar minus GOES-West."""
    tot = np.zeros(polar.shape); n = np.zeros(polar.shape, int); offs = []
    seen = np.isfinite(polar)
    for h in range(looks.shape[0]):
        g = looks[h]; ok = np.isfinite(g); shared = ok & seen
        if shared.sum() < MIN_SHARED: offs.append(None); continue
        off = float(np.median(polar[shared] - g[shared])); offs.append(off)
        tot[ok] += g[ok] + off; n[ok] += 1
    return np.where(n >= MIN_LOOKS, tot / np.maximum(n, 1), np.nan), offs
