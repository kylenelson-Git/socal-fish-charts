"""Sentinel-3 sector CI joined to DI (plans/chl-s3-ci.md). Offline: made-up CoastWatch-format CSVs.
    python3 tools/test_s3_ci.py"""
import datetime as dt, io, os, sys
import numpy as np, pandas as pd
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:400]}"))
    if not ok: fails.append(name)
import fetch
try: import s3join
except ImportError: s3join = None
check("pipeline/s3join.py exists", s3join is not None)

# ---- fetch: the CI feeds ----
names = [g[0] for g in fetch.GRID]
for sat in ("S3A", "S3B"):
    g = next((g for g in fetch.GRID if g[0] == f"m_{sat}_CI"), None)
    check(f"GRID asks sector CI for {sat}", g is not None and g[1] == f"noaacw{sat}OLCIchlaSectorCIDaily" and g[2] == ["cw"], g)
    if g:
        lo = g[7]
        check(f"{sat} CI starts at the chart's west edge and ends east of the DI edge", lo[0] < fetch.S3_WEST < lo[2] <= -119.96375 and lo[0] < -120.5, lo)
        import re as _re, urllib.parse as _up
        ends = [float(x) for u in fetch.grid_urls(*g[1:]) for x in _re.findall(r"\(([-\d.]+)\)\]$", _up.unquote(u))]
        check(f"{sat} CI URL never asks east of CI's max (-119.96375)", ends and max(ends) <= -119.96375, ends)
        check(f"{sat} CI is optional: no MIN_TIMES gap, EXPECT set", fetch.MIN_TIMES.get(g[0]) == 1 and fetch.EXPECT.get(g[0]) == fetch.EXPECT["m_S3A"])
check("CI is not part of the CHL_OK set", "m_S3A_CI" not in open(os.path.join(ROOT, "pipeline/fetch.py")).read().split("chl = all(")[1].split("\n")[0])

import polite
check("CI is held like DI (same dataset cadence)", all(polite.HOLD_REFRESH_MIN[f"m_{s}_CI"][1:] == polite.HOLD_REFRESH_MIN[f"m_{s}"][1:] for s in ("S3A", "S3B")))

# ---- the join ----
join = getattr(s3join, "join_ci", None)
LAT = np.round(33.0 + 0.02 * np.arange(10), 5); LON = np.round(-120.5 + 0.02 * np.arange(30), 5)   # west edge -120.5, DI edge -120.03625 at col ~23
CSV_HDR = "time,altitude,latitude,longitude,chlor_a\nUTC,m,degrees_north,degrees_east,mg m^-3\n"
def csv(t, fn, lons):
    s = CSV_HDR + "".join(f"{t},0.0,{la},{lo},{fn(la, lo)}\n" for la in LAT for lo in lons)
    d = pd.read_csv(io.StringIO(s), skiprows=[1]).rename(columns={"chlor_a": "c"}); d["sat"] = "S3A"
    d["t"] = pd.to_datetime(d.time).dt.tz_localize(None); return d
W = LON[LON <= -120.036]; E = LON[LON > -120.036]; OVER = LON[(LON > -120.2) & (LON <= -119.9)]
def smooth(la, lo): return round(0.4 + 0.05 * (lo + 120.5) * 10 + 0.01 * (la - 33), 4)
def val(d, lat, lon):
    r = d[(d.latitude == lat) & (d.longitude == lon)]; return None if r.empty or not np.isfinite(r.c.iloc[0]) else float(r.c.iloc[0])
if join:
    di = csv("2026-12-04T18:00:00Z", smooth, E)
    # CI only (no DI that day) is its own pass, keeps its date
    ci = csv("2026-12-04T18:00:00Z", smooth, W)
    out = join(di.iloc[0:0], ci); check("CI only: its points and its own time", len(out) == len(ci) and set(out.t) == set(ci.t), len(out))
    # missing CI tile: DI untouched
    out = join(di, di.iloc[0:0]); check("missing CI: DI unchanged", out.sort_values(["latitude", "longitude"]).reset_index(drop=True)[["latitude", "longitude", "c"]].equals(di.sort_values(["latitude", "longitude"]).reset_index(drop=True)[["latitude", "longitude", "c"]]))
    check("missing CI and DI: empty, no error", len(join(di.iloc[0:0], di.iloc[0:0])) == 0)
    # same day: one field, DI's time, east and west both present
    out = join(di, ci)
    check("same day: one field with DI's time", out.t.nunique() == 1 and len(out) == len(di) + len(ci), (out.t.nunique(), len(out)))
    # different CI timestamp, same date: joined under DI's time, DI never overwritten
    ci2 = csv("2026-12-04T17:40:00Z", smooth, W); out = join(di, ci2)
    check("other time same day: joined under DI's time", out.t.nunique() == 1 and out.t.iloc[0] == di.t.iloc[0] and len(out) == len(di) + len(ci2))
    # different date: CI keeps its own pass beside DI
    ci3 = csv("2026-12-03T18:00:00Z", smooth, W); out = join(di, ci3)
    check("other date: its own pass, DI untouched", set(out.t) == {di.t.iloc[0], ci3.t.iloc[0]} and (out[out.t == di.t.iloc[0]].shape[0] == len(di)))
    # overlap dedupe: DI wins on a conflict, CI fills where DI has no value
    dio = csv("2026-12-04T18:00:00Z", lambda la, lo: 1.0, OVER); cio = csv("2026-12-04T18:00:00Z", lambda la, lo: 2.0, OVER)
    cio.loc[(cio.latitude == LAT[0]) & (cio.longitude == OVER[0]), "c"] = 2.0
    dio.loc[(dio.latitude == LAT[0]) & (dio.longitude == OVER[0]), "c"] = np.nan
    out = join(dio, cio)
    check("overlap: no duplicate cell", not out.duplicated(["latitude", "longitude"]).any(), out.duplicated(["latitude", "longitude"]).sum())
    check("overlap: DI wins where both have a value", val(out, LAT[1], OVER[1]) == 1.0 and val(out, LAT[5], OVER[3]) == 1.0)
    check("overlap: CI fills where DI is empty", val(out, LAT[0], OVER[0]) == 2.0)
    # cloud at the join: a hole straddling the edge makes no new hole
    cl = lambda d: d[~((d.latitude.between(LAT[3], LAT[6])) & (d.longitude.between(-120.12, -119.95)))]
    di_c, ci_c = cl(csv("2026-12-04T18:00:00Z", smooth, np.concatenate([OVER, E]))), cl(csv("2026-12-04T18:00:00Z", smooth, np.concatenate([W, OVER])))
    out = join(di_c, ci_c); want = set(zip(di_c.latitude, di_c.longitude)) | set(zip(ci_c.latitude, ci_c.longitude))
    check("cloud at the join: valid cells are exactly the union, no new gap", set(zip(out.latitude, out.longitude)) == want, len(want) - len(out))
    # a real break across the join survives unsmoothed
    brk = lambda la, lo: 0.3 if lo <= -120.036 else 1.5
    out = join(csv("2026-12-04T18:00:00Z", brk, np.concatenate([OVER, E])), csv("2026-12-04T18:00:00Z", brk, np.concatenate([W, OVER])))
    a, b = val(out, LAT[4], W[-1]), val(out, LAT[4], E[0])
    check("a real break across the join survives with its full size", a == 0.3 and b == 1.5, (a, b))
    check("values are never altered", out.groupby(out.c.round(4)).size().index.isin([0.3, 1.5]).all())
    # strip-only pass: nothing east of its data counts as cloud
    lim = getattr(s3join, "strip_east", None)
    check("a CI-only pass is limited to its own east edge", callable(lim) and lim(ci) == ci.longitude.max() and lim(join(di, ci)) is None, (lim and (lim(ci), lim(join(di, ci)))))

# ---- heads.py: VIIRS age apart from HTTP success ----
import heads
heads.NOW = dt.datetime(2026, 12, 15, 18, 0, tzinfo=dt.timezone.utc)
ago = lambda h: (heads.NOW - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
fe = getattr(heads, "feed_entry", None)
check("heads has feed_entry", callable(fe))
if fe:
    e = fe("v_N20", {"v_N20": {"good": "2026-12-15T17:50Z"}}, {"v_N20": {"ok": True, "last": ago(24 * 13)}})
    check("VIIRS 200 with 13-day-old data counts as stale", e.get("stale") is True and e.get("last"), e)
    e = fe("v_N20", {}, {"v_N20": {"ok": True, "last": ago(60)}}); check("VIIRS 200 with current data is not stale", not e.get("stale"), e)
    e = fe("v_AQ", {}, {"v_AQ": {"ok": True, "stale": True, "from": "2026-12-13T00:00Z", "last": ago(60)}}); check("a last-good copy is still stale", e.get("stale") is True, e)
    e = fe("m_l3s", {}, {"m_l3s": {"ok": True, "last": ago(100)}}); check("non-VIIRS feeds are unchanged by the age rule", not e.get("stale"), e)
print(f"{len(fails)} failed" if fails else "all passed"); sys.exit(1 if fails else 0)
