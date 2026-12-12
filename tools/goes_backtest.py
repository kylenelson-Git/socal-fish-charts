#!/usr/bin/env python3
"""Back-test: would GOES-West make the water temperature map more accurate in summer's cloud gaps?
Spec: "Trial: GOES-West temperature in summer cloud gaps" (Dec 11, 2026).

It re-runs the app's own map builder (pipeline/big_model.py) on past days with the inputs it would have had, and scores every
version with the builder's own hidden-buoy test: each buoy is left out in turn and predicted from the map and the other buoys.
  base    the map without GOES-West (SFC_GOES=0)
  live    the map as the daily build makes it: each day's raw GOES-West file, filled by big_model.py (goes_fill.py)
The Dec 11, 2026 run, before the fill shipped, scored two versions built here instead: "night" (night looks, one offset a day,
the old switched-off code) and "allday" (allday_looks below, the composite precomputed, then big_model.py's day offset and
fill). allday passed and shipped as "live"; the results are in the spec. Nothing here changes the app. Inputs come from NOAA's
ERDDAP servers and stay in DATA (not in the repo).

  python3 tools/goes_backtest.py fetch  2026-05-15 2026-09-30 DATA
  python3 tools/goes_backtest.py run    2026-05-15 2026-09-30 DATA OUT [base,live]
  python3 tools/goes_backtest.py report OUT
"""
import concurrent.futures as cf, datetime as dt, json, os, shutil, subprocess, sys, time, urllib.parse as up
from zoneinfo import ZoneInfo
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); PIPE = os.path.join(os.path.dirname(HERE), "pipeline")
PF, CW, UP = "https://coastwatch.pfeg.noaa.gov/erddap", "https://coastwatch.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"
LAT0, LAT1, LON0, LON1 = 30.30, 34.50, -120.60, -115.80        # pipeline/big_cfg.py
PT = ZoneInfo("America/Los_Angeles")
WINDOW = 6                                                      # sharp days per map build (pipeline/fetch.py: 6 days back)
MIN_SHARED = 200                                                # pixels both must see to set an offset, as in big_model.py
VARIANTS = ("base", "live")
FILL = np.float32(-327.68)
BASE_LAYERS = ("b_sea.npy", "b_ds.npy", "b_dmain.npy", "b_U.npy")


def drange(a, b):
    d0, d1 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    return [(d0 + dt.timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]


def windows(days, n=WINDOW):
    return [days[i:i + n] for i in range(0, len(days), n)]


def shift(d, n):
    return (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()


# ---------------- downloads ----------------
def enc(s):
    return s.replace("[", "%5B").replace("]", "%5D")


def goes_url(d):
    t = f"[({d}T00:00:00Z):1:({d}T23:00:00Z)][({LAT1}):1:({LAT0})][({LON0}):1:({LON1})]"
    return f"{PF}/griddap/goes_west.nc?" + enc(f"sea_surface_temperature{t},quality_level{t}")


def l3s_url(srv, a, b):   # the same grid as the daily build's m_l3s request
    t = f"[({a}T12:00:00Z):1:({b}T12:00:00Z)][({LAT1 + 0.01:.2f}):1:({LAT0 - 0.01:.2f})][({LON0 - 0.01:.2f}):1:({LON1 + 0.01:.2f})]"
    return f"{srv}/griddap/noaacwLEOACSPOSSTL3SnrtCDaily.nc?" + enc(f"sea_surface_temperature{t},quality_level{t}")


def mur_url(srv, a, b):   # the same grid as the daily build's m_mur request (every other 0.01-degree point)
    t = f"[({a}T09:00:00Z):1:({b}T09:00:00Z)][({LAT0}):2:({LAT1})][({LON0}):2:({LON1})]"
    return f"{srv}/griddap/jplMURSST41.nc?" + enc(f"analysed_sst{t}")


def buoy_url(srv, a, b):
    q = (f"station,longitude,latitude,time,WTMP,station_name&time>={a}T00:00:00Z&time<={b}T23:59:59Z"
         f"&longitude>={LON0}&longitude<={LON1}&latitude>={LAT0}&latitude<={LAT1}")
    return f"{srv}/tabledap/cwwcNDBCMet.csv?" + up.quote(q, safe="&=,:.-")


def get(url, path, tries=3, timeout=900):
    tmp = path + ".part"
    for k in range(tries):
        r = subprocess.run(["curl", "-s", "-g", "-m", str(timeout), "-o", tmp, "-w", "%{http_code}", url], capture_output=True, text=True)
        if r.stdout.strip() == "200" and os.path.exists(tmp) and os.path.getsize(tmp) > 1000:
            os.replace(tmp, path); return True
        time.sleep(5 * (k + 1))
    if os.path.exists(tmp): os.remove(tmp)
    return False


def fetch(a, b, data):
    days = drange(a, b)
    for sub in ("goes", "l3s", "mur"): os.makedirs(os.path.join(data, sub), exist_ok=True)
    jobs = []
    for d in days:
        p = os.path.join(data, "goes", d + ".nc")
        if not os.path.exists(p): jobs.append(([goes_url(d)], p))
    for ch in windows(days, 10):
        p = os.path.join(data, "l3s", f"{ch[0]}_{ch[-1]}.nc")
        if not os.path.exists(p): jobs.append(([l3s_url(s, ch[0], ch[-1]) for s in (CW, PF)], p))
        p = os.path.join(data, "mur", f"{ch[0]}_{ch[-1]}.nc")
        if not os.path.exists(p): jobs.append(([mur_url(s, ch[0], ch[-1]) for s in (PF, UP)], p))
    p = os.path.join(data, "buoy.csv")
    if not os.path.exists(p): jobs.append(([buoy_url(s, shift(a, -3), shift(b, 2)) for s in (PF, UP)], p))

    def one(job):
        urls, p = job
        return p, any(get(u, p) for u in urls)
    bad = 0
    with cf.ThreadPoolExecutor(3) as ex:
        for p, ok in ex.map(one, jobs):
            bad += not ok; print(("ok   " if ok else "FAIL ") + os.path.relpath(p, data), flush=True)
    print(f"fetch done: {len(jobs) - bad} downloaded, {bad} failed", flush=True)
    return bad == 0


# ---------------- reading and writing the builder's inputs ----------------
def read_nc(path):
    from scipy.io import netcdf_file
    f = netcdf_file(path, "r", mmap=False)
    out = {k: v.data.copy() for k, v in f.variables.items()}
    out["_units"] = {k: getattr(v, "units", b"").decode() if isinstance(getattr(v, "units", b""), bytes) else str(getattr(v, "units", ""))
                     for k, v in f.variables.items()}
    out["_fill"] = {k: float(getattr(v, "_FillValue")) for k, v in f.variables.items() if hasattr(v, "_FillValue")}
    f.close(); return out


def utc_day(ts):
    return dt.datetime.fromtimestamp(float(ts), dt.timezone.utc).date().isoformat()


def load_daily(data, sub, var):
    """{day: {"lat", "lon", "v", "q"}} from the chunk files; values in deg C, NaN where missing. ERDDAP's .nc files carry the
    fill value (MUR's land is -7.768 there) where its CSVs, which the daily build reads, say NaN."""
    out = {}
    for fn in sorted(os.listdir(os.path.join(data, sub))):
        if not fn.endswith(".nc"): continue
        v = read_nc(os.path.join(data, sub, fn))
        assert v["_units"].get(var, "degree_C") in ("degree_C", "degrees_C", "celsius"), v["_units"]
        fv = v["_fill"].get(var)
        for i, t in enumerate(v["time"]):
            x = v[var][i].astype(float); x[(x < -50) | (x > 60)] = np.nan
            if fv is not None: x[np.isclose(x, fv, rtol=0, atol=1e-6)] = np.nan
            out[utc_day(t)] = {"lat": v["latitude"].astype(float), "lon": v["longitude"].astype(float), "v": x,
                               "q": v["quality_level"][i].astype(int) if "quality_level" in v else None}
    return out


def _grid_frame(d, stamp, e, col, with_q):
    import pandas as pd
    LA, LO = np.meshgrid(e["lat"], e["lon"], indexing="ij")
    cols = {"time": f"{d}T{stamp}Z", "latitude": LA.ravel().round(4), "longitude": LO.ravel().round(4), col: e["v"].ravel().round(3)}
    if with_q: cols["quality_level"] = np.where(e["q"] < 0, 0, e["q"]).ravel()
    return pd.DataFrame(cols)


def write_l3s(path, days, L):
    import pandas as pd
    df = pd.concat([_grid_frame(d, "12:00:00", L[d], "sea_surface_temperature", True) for d in days])
    with open(path, "w") as f:
        f.write("time,latitude,longitude,sea_surface_temperature,quality_level\nUTC,degrees_north,degrees_east,degree_C,\n")
        df.to_csv(f, header=False, index=False, na_rep="NaN")


def write_mur(path, days, M):
    import pandas as pd
    df = pd.concat([_grid_frame(d, "09:00:00", M[d], "analysed_sst", False) for d in days])
    with open(path, "w") as f:
        f.write("time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n")
        df.to_csv(f, header=False, index=False, na_rep="NaN")


def write_buoys(path, lines, a, b):
    """Rows from ERDDAP's buoy CSV with a <= time <= b (ISO text compares in time order); header and units rows kept."""
    keep = lines[:2] + [ln for ln in lines[2:] if a <= ln.split(",", 4)[3] <= b]
    with open(path, "w") as f: f.write("\n".join(keep) + "\n")
    return len(keep) - 2


def read_goes(path, d):
    v = read_nc(path); keep = np.array([utc_day(t) == d for t in v["time"]])
    return {"time": v["time"][keep], "lat": v["latitude"].astype(float), "lon": v["longitude"].astype(float),
            "sst": v["sea_surface_temperature"][keep].astype(float), "ql": v["quality_level"][keep].astype(int)}


def write_goes(path, lat, lon, sst, ql):
    from scipy.io import netcdf_file
    f = netcdf_file(path, "w")
    f.createDimension("time", sst.shape[0]); f.createDimension("latitude", len(lat)); f.createDimension("longitude", len(lon))
    f.createVariable("latitude", "f4", ("latitude",))[:] = lat
    f.createVariable("longitude", "f4", ("longitude",))[:] = lon
    f.createVariable("sea_surface_temperature", "f4", ("time", "latitude", "longitude"))[:] = np.where(np.isfinite(sst), sst, FILL)
    f.createVariable("quality_level", "b", ("time", "latitude", "longitude"))[:] = ql.astype(np.int8)
    f.close()


def local_hours(times):
    return np.array([dt.datetime.fromtimestamp(float(t), dt.timezone.utc).astimezone(PT).hour for t in times], dtype=int)


def align(e, glat, glon):
    """A day's polar map (best quality only) on the GOES grid."""
    v = np.where((e["q"] == 5) & np.isfinite(e["v"]), e["v"], np.nan)
    ii = np.rint((glat - e["lat"][0]) / (e["lat"][1] - e["lat"][0])).astype(int)
    jj = np.rint((glon - e["lon"][0]) / (e["lon"][1] - e["lon"][0])).astype(int)
    oi = (ii >= 0) & (ii < len(e["lat"])); oj = (jj >= 0) & (jj < len(e["lon"]))
    out = np.full((len(glat), len(glon)), np.nan); out[np.ix_(oi, oj)] = v[np.ix_(ii[oi], jj[oj])]
    return out


def allday_looks(g, polar):
    """Every hour's best-quality looks, each shifted by that hour's median gap to the polar map, averaged per pixel (2+ looks).
    Returns (composite 2-D, {utc hour stamp: offset}). The math the Dec 11 back-test scored; pipeline/goes_fill.py does the
    same in the daily build (tools/test_goes_fill.py checks they agree)."""
    tot = np.zeros(g["sst"].shape[1:]); n = np.zeros(g["sst"].shape[1:], int); offs = {}
    for h in range(g["sst"].shape[0]):
        s = g["sst"][h]; good = (g["ql"][h] == 5) & np.isfinite(s) & (s > -50)
        shared = good & np.isfinite(polar)
        if shared.sum() < MIN_SHARED: continue
        off = float(np.median(polar[shared] - s[shared])); offs[str(int(g["time"][h]))] = round(off, 3)
        tot[good] += s[good] + off; n[good] += 1
    return np.where(n >= 2, tot / np.maximum(n, 1), np.nan), offs


# ---------------- running the builder ----------------
RUNNER = r'''
import json, math, os, runpy, sys
import numpy as np, pandas as pd
PIPE = sys.argv[1]; sys.path.insert(0, PIPE)
g = runpy.run_path(os.path.join(PIPE, "big_model.py"))
L, cube, sdays, S, BL, NB = g["L"], g["cube"], g["sdays"], g["S"], g["BL"], g["NB"]
corr, full, wmean, bil, mk_of = g["corr"], g["full"], g["wmean"], g["bil"], g["mk_of"]
la0, lo0, R, ny, nx, KY, KX, ub, dkb = g["la0"], g["lo0"], g["R"], g["ny"], g["nx"], g["KY"], g["KX"], g["ub"], g["dkb"]
rows = []
for W in (1.0, 0.75, 0.5):                      # the builder's own hidden-buoy test, one row per prediction
    for k, sd in enumerate(sdays):
        mk = mk_of(sd)
        if mk is None: continue
        day = pd.Timestamp(sd[:10]); yb = np.array([wmean(s, day, day + pd.Timedelta(days=1)) for s in S]); ok = ~np.isnan(yb)
        bgs, npx = full(L[k], cube[mk]); bgx = W * bgs + (1 - W) * cube[mk]
        bgb = np.array([bil(bgx, *BL[i]) for i in range(NB)]); r = yb - bgb
        for i in np.nonzero(ok)[0]:
            idx = [j for j in np.nonzero(ok)[0] if j != i]
            e = bgb[i] + corr(r, idx, BL[[i], 0], BL[[i], 1], ub[[i]], dkb[[i]])[0] - yb[i]
            fy, fx = (BL[i, 0] - la0) / R, (BL[i, 1] - lo0) / R; best = None       # a satellite look within 3 km of the buoy?
            for a in range(max(0, int(fy) - 2), min(ny, int(fy) + 3)):
                for b in range(max(0, int(fx) - 2), min(nx, int(fx) + 3)):
                    if np.isnan(L[k, a, b]): continue
                    dd = math.hypot((la0 + a * R - BL[i, 0]) * KY, (lo0 + b * R - BL[i, 1]) * KX)
                    if best is None or dd < best: best = dd
            rows.append([sd[:10], S[i], W, round(float(e), 4), round(float(yb[i]), 3), bool(best is not None and best <= 3.0)])
rep = g["rep"]
json.dump({"rows": rows, "wtest": rep["wtest"], "W": rep["W"], "sharp_px": rep["sharp_px"], "goes": rep.get("goes", {}),
           "sea_px": int(g["Lsea"].sum())}, open("score.json", "w"), default=str)
'''


def run(a, b, data, out, variants=VARIANTS, workers=2):
    days = drange(a, b)
    L = load_daily(data, "l3s", "sea_surface_temperature"); M = load_daily(data, "mur", "analysed_sst")
    blines = open(os.path.join(data, "buoy.csv")).read().splitlines()
    runner = os.path.join(out, "runner.py"); os.makedirs(out, exist_ok=True); open(runner, "w").write(RUNNER)
    jobs = []
    for w in windows(days):
        w = [d for d in w if d in L and d in M]
        for v in variants:
            res = os.path.join(out, "res", v, w[0] + ".json") if w else None
            if w and not os.path.exists(res): jobs.append((w, v, res))
    print(f"{len(jobs)} builder runs to do", flush=True)

    def one(job):
        w, v, res = job
        rd = os.path.join(out, "work", f"{v}_{w[0]}"); ind = os.path.join(rd, "in")
        shutil.rmtree(rd, ignore_errors=True); os.makedirs(ind)
        for fn in BASE_LAYERS: os.symlink(os.path.join(PIPE, fn), os.path.join(rd, fn))   # inputs only; outputs land in rd
        write_l3s(os.path.join(ind, "m_l3s.csv"), w, L); write_mur(os.path.join(ind, "m_mur.csv"), w, M)
        nb = write_buoys(os.path.join(ind, "m_buoy.csv"), blines, f"{shift(w[0], -2)}T00:00:00Z", f"{shift(w[-1], 1)}T14:00:00Z")
        offs = {}
        if v == "live":   # the raw day files, as goes.py leaves them for the daily build
            for d in w:
                gp = os.path.join(data, "goes", d + ".nc")
                if os.path.exists(gp): os.symlink(os.path.abspath(gp), os.path.join(ind, f"goes_{d}.nc"))
        env = dict(os.environ, SFC_GOES="0" if v == "base" else "1", SFC_GOES_DIR="in", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        t0 = time.time()
        r = subprocess.run([sys.executable, runner, PIPE], cwd=rd, env=env, capture_output=True, text=True, timeout=5400)
        if r.returncode:
            open(os.path.join(out, f"FAIL_{v}_{w[0]}.log"), "w").write(r.stdout[-5000:] + "\n" + r.stderr[-5000:])
            return f"FAIL {v} {w[0]} (see FAIL_{v}_{w[0]}.log)"
        det = json.load(open(os.path.join(rd, "score.json")))
        det.update({"variant": v, "days": w, "buoy_rows": nb, "secs": round(time.time() - t0), "offsets": offs})
        os.makedirs(os.path.dirname(res), exist_ok=True); json.dump(det, open(res, "w"))
        shutil.rmtree(rd, ignore_errors=True)
        return f"ok   {v:6s} {w[0]}  {det['secs']} s, {len(det['rows'])} rows"
    with cf.ThreadPoolExecutor(workers) as ex:
        for msg in ex.map(one, jobs): print(msg, flush=True)


# ---------------- the scorecard ----------------
def pick_w(rms):
    """The weight the builder would pick: lowest hidden-buoy RMS (to 0.01), 0.75 winning ties (big_model.py)."""
    return min(rms, key=lambda w: rms[w] + (0.005 if w != 0.75 else 0))


def stats(e):
    e = np.asarray(e, float); a = np.abs(e)
    if not len(e): return {"n": 0}
    return {"n": int(len(e)), "within1": round(100 * float((a <= 1.0).mean()), 1), "typical": round(float(np.median(a)), 2),
            "rms": round(float(np.sqrt((e ** 2).mean())), 2), "bias": round(float(e.mean()), 2)}


def boot_diff(days, base_ok, var_ok, n=2000, seed=1):
    """95% range for the change in the within-1F rate, resampling whole days (a day's buoys share its clouds)."""
    rng = np.random.default_rng(seed); ud = np.unique(days); idx = {d: np.nonzero(days == d)[0] for d in ud}; out = []
    for _ in range(n):
        pick = np.concatenate([idx[d] for d in rng.choice(ud, len(ud))])
        out.append(100 * (var_ok[pick].mean() - base_ok[pick].mean()))
    return [round(float(np.percentile(out, 2.5)), 1), round(float(np.percentile(out, 97.5)), 1)]


def load_results(out):
    import pandas as pd
    recs, px, offs, sea = [], [], [], {}
    names = sorted(os.listdir(os.path.join(out, "res")), key=lambda v: (v != "base", v))   # base first; old runs: night, allday
    for v in names:
        dd = os.path.join(out, "res", v)
        for fn in sorted(os.listdir(dd)):
            r = json.load(open(os.path.join(dd, fn)))
            df = pd.DataFrame(r["rows"], columns=["day", "buoy", "W", "e", "y", "look"])
            rms = {W: round(float(np.sqrt((g.e ** 2).mean())), 2) for W, g in df.groupby("W")}
            for W, x in rms.items():   # the re-scoring must match the builder's own numbers
                assert abs(x - r["wtest"][str(W)]["loo"]) < 0.011, (v, fn, W, x, r["wtest"][str(W)])
            wb = pick_w(rms); assert wb == r["W"], (v, fn, wb, r["W"])
            recs.append(df[df.W == wb].assign(variant=v, window=fn[:10]))
            px += [(v, d, n) for d, n in r["sharp_px"].items()]; sea[v] = r["sea_px"]
            offs += [(d, int(t), x) for d, o in r.get("offsets", {}).items() for t, x in o.items()]
    return pd.concat(recs), px, offs, sea


def report(out):
    import pandas as pd
    df, px, offs, sea = load_results(out)
    if "base" not in set(df.variant): sys.exit(f"report: {out} has no base run to compare with (run it with base,live)")
    wide = df.pivot_table(index=["day", "buoy"], columns="variant", values=["e", "look"], aggfunc="first").dropna()
    have = ["base"] + sorted(v for v in set(df.variant) if v != "base")
    gap = ~wide[("look", "base")].astype(bool)
    days = np.array([d for d, _ in wide.index]); month = np.array([d[:7] for d in days])
    res = {"period": [min(days), max(days)], "predictions": int(len(wide)), "gap_predictions": int(gap.sum()), "variants": {}}
    for v in have:
        e = wide[("e", v)].values; r = {"all": stats(e), "gap": stats(e[gap.values]), "seen": stats(e[~gap.values]), "months": {}}
        for m in sorted(set(month)):
            sel = month == m; r["months"][m] = {"all": stats(e[sel]), "gap": stats(e[sel & gap.values])}
        if v != "base":
            b = wide[("e", "base")].values; ok_b = np.abs(b) <= 1.0; ok_v = np.abs(e) <= 1.0; g_ = gap.values
            r["gap_change_within1"] = round(100 * float(ok_v[g_].mean() - ok_b[g_].mean()), 1)
            r["gap_change_range95"] = boot_diff(days[g_], ok_b[g_], ok_v[g_])
            r["all_change_within1"] = round(100 * float(ok_v.mean() - ok_b.mean()), 1)
            r["all_change_range95"] = boot_diff(days, ok_b, ok_v)
            r["filled_at_buoy"] = int((g_ & wide[("look", v)].astype(bool).values).sum())
        res["variants"][v] = r
    pxd = pd.DataFrame(px, columns=["variant", "day", "n"]).drop_duplicates(["variant", "day"])
    res["water_seen"] = {v: {"mean_px": round(float(g.n.mean())), "share": round(100 * float(g.n.mean()) / sea[v], 1)} for v, g in pxd.groupby("variant")}
    pxm = pxd.assign(month=pxd.day.str[:7]).pivot_table(index="month", columns="variant", values="n", aggfunc="mean")
    res["water_seen_by_month"] = {m: {v: round(100 * float(pxm.loc[m, v]) / sea[v], 1) for v in pxm.columns} for m in pxm.index}
    if offs:
        od = pd.DataFrame(offs, columns=["day", "t", "off"])
        od["hour"] = local_hours(od.t.values)
        res["allday_offset_by_local_hour"] = {int(h): {"median_F": round(float(g.off.median()) * 1.8, 2), "n": int(len(g))} for h, g in od.groupby("hour")}
    json.dump(res, open(os.path.join(out, "report.json"), "w"), indent=1)
    return res


def print_report(res):
    print(f"Hidden-buoy test, {res['period'][0]} to {res['period'][1]}: {res['predictions']} predictions, {res['gap_predictions']} in gaps "
          "(no polar-satellite look within 3 km of the hidden buoy)")
    print(f"{'':8s} {'all: within 1F':>15s} {'typical':>8s} {'bias':>6s}   {'gaps: within 1F':>16s} {'typical':>8s} {'bias':>6s}   water seen")
    for v, r in res["variants"].items():
        a, g = r["all"], r["gap"]
        print(f"{v:8s} {a['within1']:14.1f}% {a['typical']:7.2f}F {a['bias']:+5.2f}F   {g['within1']:15.1f}% {g['typical']:7.2f}F {g['bias']:+5.2f}F   "
              f"{res['water_seen'][v]['share']:.1f}%")
    for v, r in res["variants"].items():
        if v == "base": continue
        print(f"{v}: gaps {r['gap_change_within1']:+.1f} pts (95% {r['gap_change_range95']}), all {r['all_change_within1']:+.1f} pts "
              f"(95% {r['all_change_range95']}); filled at {r['filled_at_buoy']} hidden buoys")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "fetch": sys.exit(0 if fetch(*sys.argv[2:5]) else 1)
    elif cmd == "run": run(*sys.argv[2:6], **({"variants": sys.argv[6].split(",")} if len(sys.argv) > 6 else {}))
    elif cmd == "report": print_report(report(sys.argv[2]))
    else: print(__doc__); sys.exit(2)
