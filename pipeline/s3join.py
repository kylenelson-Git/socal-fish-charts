"""Sentinel-3 chlorophyll from two CoastWatch sectors, joined into one field per satellite and day (Dec 15, 2026,
plans/chl-s3-ci.md). Sector DI reaches west to 120.036 W; the adjacent sector CI covers the chart's western strip.
join_ci(di, ci): frames with columns sat, t, latitude, longitude, c (as big_chl.load makes them).
- DI wins where both have a value; CI fills a cell DI has no value for (cloud or outside its sector)
- each sector keeps its own date: a CI day with no DI that day stays its own pass, at its own time; on a day both have, the
  field takes DI's time
- values are never changed or blended, so a real break across the join stays and no fake edge is added
strip_east(g): the east edge of a pass that holds CI's strip alone (nothing east of it is cloud), else None."""
import numpy as np, pandas as pd
S3_WEST = -120.03625   # fetch.py's, big_cfg's

def _keys(d): return list(zip(d.latitude.round(5), d.longitude.round(5)))

def join_ci(di, ci):
    if ci is None or not len(ci): return di
    if not len(di): return ci
    di = di.copy(); parts = []
    di_day = di.t.dt.date
    for (sat, day), g in ci.groupby(["sat", ci.t.dt.date]):
        m = (di.sat == sat) & (di_day == day)
        if not m.any(): parts.append(g); continue
        dd = di[m]; t0 = dd.t.min()
        have = set(k for k, v in zip(_keys(dd), dd.c) if np.isfinite(v)); seen = set(_keys(dd))
        ks = _keys(g); fin = np.isfinite(g.c.values)
        take = np.array([(k not in have) if f else (k not in seen) for k, f in zip(ks, fin)], bool)
        add = g[take].copy(); add["t"] = t0
        filled = set(k for k, f in zip(_keys(add), np.isfinite(add.c.values)) if f)   # DI's empty rows there give way
        if filled:
            drop = m & pd.Series([k in filled for k in _keys(di)], index=di.index) & ~np.isfinite(di.c)
            di = di[~drop]; di_day = di.t.dt.date
        parts.append(add)
    return pd.concat([di] + parts, ignore_index=True)

def strip_east(g, west=S3_WEST, margin=0.1):
    v = g[np.isfinite(g.c)]
    if not len(v): return None
    top = float(v.longitude.max())
    return top if top < west + margin else None
