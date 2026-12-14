#!/usr/bin/env python3
"""Evidence for the blend fallback (SFC_BLEND_FALLBACK): how much worse is the chart without NOAA's sharp map (ACSPO L3S)?

On past days where the sharp map exists, it runs the daily build's own map builder (pipeline/big_model.py, GOES-West fill on,
as it ships) and scores, with the builder's own hidden-buoy test (each buoy left out and predicted from the map and the
other buoys, against that buoy's daily average), on the same days and buoys:
  sharp   the builder's chosen mix of the sharp map and NASA's MUR blend (W = 1, 0.75 or 0.5, picked per window as it does)
  blend   the blend alone (W = 0): exactly what a build without the sharp map can make
and compares the temperature breaks (pipeline/big_export.py's own code: 0.22 F per nm, lightly smoothed, 2.5 km or longer)
of the best-guess map built each way, on the same blend day and the same 24 hours of buoys.

Inputs are the GOES back-test's downloads (tools/goes_backtest.py fetch), which stay outside the repository:
  python3 tools/blend_fallback_evidence.py run  2026-05-15 2026-09-30 /tmp/bt/data   OUT
  python3 tools/blend_fallback_evidence.py run  2026-11-06 2026-12-05 /tmp/bt/data_w OUT
  python3 tools/blend_fallback_evidence.py report OUT
Nothing here changes the app; no network.

One measure (review, Dec 13, 2026): "typical" is the root mean square of the misses, the number the app shows as "usually within
X°F" and as the Accuracy check's typical miss (big_model.py's loo). The median of the misses is kept as "median", for reference only.
"""
import json, os, shutil, subprocess, sys, time
import concurrent.futures as cf
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); PIPE = os.path.join(os.path.dirname(HERE), "pipeline")
sys.path.insert(0, HERE)
import goes_backtest as gb   # noqa: E402  (its readers and writers of the builder's inputs)

EXPORT_LAYERS = ("b_sea.npy", "b_ds.npy", "b_dmain.npy", "b_U.npy", "b_depth.npy", "b_base.json")

RUNNER = r'''
import json, os, runpy, sys
import numpy as np, pandas as pd
PIPE = sys.argv[1]; sys.path.insert(0, PIPE)
g = runpy.run_path(os.path.join(PIPE, "big_model.py"))
L, cube, sdays, days, S, BL, NB = g["L"], g["cube"], g["sdays"], g["days"], g["S"], g["BL"], g["NB"]
corr, full, wmean, bil, mk_of, U, dmain = g["corr"], g["full"], g["wmean"], g["bil"], g["mk_of"], g["U"], g["dmain"]
ub, dkb, LAT, LON, NY, NX, B24 = g["ub"], g["dkb"], g["LAT"], g["LON"], g["NY"], g["NX"], g["B24"]
rows = []
for W in (1.0, 0.75, 0.5, 0.0):                 # 0.0: the blend alone, as a build without the sharp map makes it
    for k, sd in enumerate(sdays):
        mk = mk_of(sd)
        if mk is None: continue
        day = pd.Timestamp(sd[:10]); yb = np.array([wmean(s, day, day + pd.Timedelta(days=1)) for s in S]); ok = ~np.isnan(yb)
        bgs, npx = full(L[k], cube[mk]); bgx = W * bgs + (1 - W) * cube[mk]
        bgb = np.array([bil(bgx, *BL[i]) for i in range(NB)]); r = yb - bgb
        for i in np.nonzero(ok)[0]:
            idx = [j for j in np.nonzero(ok)[0] if j != i]
            e = bgb[i] + corr(r, idx, BL[[i], 0], BL[[i], 1], ub[[i]], dkb[[i]])[0] - yb[i]
            rows.append([sd[:10], S[i], W, round(float(e), 4)])
rep = g["rep"]
# the best guess without the sharp map, on the same blend day and the same 24 hours of buoys as the sharp one
mkb = days.index(next(t for t in days if t[:10] == rep["best"]["blendDay"]))
bw = cube[mkb]; r = B24 - np.array([bil(bw, *BL[i]) for i in range(NB)])
blendF = bw + corr(r, list(range(NB)), LAT.ravel(), LON.ravel(), U.ravel(), dmain.ravel()).reshape(NY, NX)
np.save("b_bestF_blend.npy", blendF)
json.dump({"rows": rows, "wtest": rep["wtest"], "W": rep["W"], "best": {k: rep["best"][k] for k in ("fromSharp", "blendDay", "buoyEnd")}},
          open("score.json", "w"), default=str)
'''


def brk_of(rd, best_file):
    """big_export.py's own 'brk' for a best-guess map: run the real script on it and read site/data.json."""
    shutil.copy(os.path.join(rd, best_file), os.path.join(rd, "b_bestF.npy"))
    os.makedirs(os.path.join(rd, "site"), exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(PIPE, "big_export.py")], cwd=rd, capture_output=True, text=True, timeout=900,
                       env=dict(os.environ, PYTHONPATH=PIPE, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"))
    if r.returncode: raise RuntimeError(r.stderr[-2000:])
    D = {x["k"]: x["v"] for x in json.loads(open(os.path.join(rd, "site", "data.json")).read())}
    return D["brk"]


def run(a, b, data, out, workers=2):
    days = gb.drange(a, b)
    L = gb.load_daily(data, "l3s", "sea_surface_temperature"); M = gb.load_daily(data, "mur", "analysed_sst")
    blines = open(os.path.join(data, "buoy.csv")).read().splitlines()
    runner = os.path.join(out, "runner.py"); os.makedirs(os.path.join(out, "res"), exist_ok=True); open(runner, "w").write(RUNNER)
    jobs = []
    for w in gb.windows(days):
        w = [d for d in w if d in L and d in M]
        if len(w) >= 3 and not os.path.exists(os.path.join(out, "res", w[0] + ".json")): jobs.append(w)
    print(f"{len(jobs)} windows to build", flush=True)

    def one(w):
        rd = os.path.join(out, "work", w[0]); ind = os.path.join(rd, "in")
        shutil.rmtree(rd, ignore_errors=True); os.makedirs(ind)
        for fn in EXPORT_LAYERS: os.symlink(os.path.join(PIPE, fn), os.path.join(rd, fn))
        gb.write_l3s(os.path.join(ind, "m_l3s.csv"), w, L); gb.write_mur(os.path.join(ind, "m_mur.csv"), w, M)
        gb.write_buoys(os.path.join(ind, "m_buoy.csv"), blines, f"{gb.shift(w[0], -2)}T00:00:00Z", f"{gb.shift(w[-1], 1)}T14:00:00Z")
        for d in w:
            gp = os.path.join(data, "goes", d + ".nc")
            if os.path.exists(gp): os.symlink(os.path.abspath(gp), os.path.join(ind, f"goes_{d}.nc"))
        env = dict(os.environ, SFC_GOES="1", SFC_GOES_DIR="in", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        t0 = time.time()
        r = subprocess.run([sys.executable, runner, PIPE], cwd=rd, env=env, capture_output=True, text=True, timeout=5400)
        if r.returncode:
            open(os.path.join(out, f"FAIL_{w[0]}.log"), "w").write(r.stdout[-5000:] + "\n" + r.stderr[-5000:]); return f"FAIL {w[0]}"
        det = json.load(open(os.path.join(rd, "score.json")))
        shutil.copy(os.path.join(rd, "b_bestF.npy"), os.path.join(rd, "b_bestF_sharp.npy")); det["brk_sharp"] = brk_of(rd, "b_bestF_sharp.npy")
        det["brk_blend"] = brk_of(rd, "b_bestF_blend.npy")
        det.update({"days": w, "secs": round(time.time() - t0)})
        json.dump(det, open(os.path.join(out, "res", w[0] + ".json"), "w")); shutil.rmtree(rd, ignore_errors=True)
        return f"ok   {w[0]}  {det['secs']} s"
    with cf.ThreadPoolExecutor(workers) as ex:
        for msg in ex.map(one, jobs): print(msg, flush=True)


# ---------------- breaks: how far apart ----------------
KX, KY = 111.32 * np.cos(np.radians(33.28)), 110.95   # pipeline/big_cfg.py
NM = 1.852


def dense(lines, step_nm=0.05):
    """Points every step_nm along the lines (km coordinates) and the length each stands for (nm)."""
    pts, wts = [], []
    for ln in lines:
        a = np.array(ln, float)
        for p, q in zip(a[:-1], a[1:]):
            P, Q = np.array([p[0] * KX, p[1] * KY]), np.array([q[0] * KX, q[1] * KY]); seg = np.hypot(*(Q - P)) / NM
            n = max(1, int(np.ceil(seg / step_nm)))
            for t in (np.arange(n) + 0.5) / n: pts.append(P + (Q - P) * t); wts.append(seg / n)
    return np.array(pts).reshape(-1, 2), np.array(wts)


def near_share(A, B, lim_nm):
    """Of the length of lines A: the share within lim_nm of some line in B (None when A is empty)."""
    from scipy.spatial import cKDTree
    pa, wa = dense(A)
    if not len(pa): return None
    pb, _ = dense(B)
    if not len(pb): return 0.0
    d, _ = cKDTree(pb).query(pa); d = d / NM
    return float(wa[d <= lim_nm].sum() / wa.sum())


def length_nm(A):
    return float(dense(A)[1].sum())


def stats(e):
    e = np.asarray(e, float); a = np.abs(e)
    return {"n": int(len(e)), "typical": round(float(np.sqrt((e ** 2).mean())), 2), "median": round(float(np.median(a)), 2),
            "within1": round(100 * float((a <= 1.0).mean()), 1), "worst": round(float(a.max()), 2), "bias": round(float(e.mean()), 2)}


def report(out):
    import pandas as pd
    res, wins = {}, []
    for fn in sorted(os.listdir(os.path.join(out, "res"))):
        r = json.load(open(os.path.join(out, "res", fn)))
        df = pd.DataFrame(r["rows"], columns=["day", "buoy", "W", "e"])
        rms = {W: float(np.sqrt((g.e ** 2).mean())) for W, g in df.groupby("W")}
        for W in (1.0, 0.75, 0.5): assert abs(rms[W] - r["wtest"][str(W)]["loo"]) < 0.011, (fn, W, rms[W], r["wtest"])   # same as the builder's own
        wb = r["W"]
        s, b = df[df.W == wb].sort_values(["day", "buoy"]), df[df.W == 0.0].sort_values(["day", "buoy"])
        assert list(zip(s.day, s.buoy)) == list(zip(b.day, b.buoy))
        A, B = r["brk_sharp"], r["brk_blend"]
        wins.append({"window": f"{r['days'][0]}..{r['days'][-1]}", "W": wb, "loo_sharp": round(rms[wb], 2), "loo_blend": round(rms[0.0], 2),
                     "sharp_brk_nm": round(length_nm(A), 1), "blend_brk_nm": round(length_nm(B), 1),
                     "sharp_found_3nm": near_share(A, B, 3.0), "sharp_found_0p5nm": near_share(A, B, 0.5),
                     "blend_real_3nm": near_share(B, A, 3.0), "blend_real_0p5nm": near_share(B, A, 0.5),
                     "e_sharp": s.e.tolist(), "e_blend": b.e.tolist(), "days": sorted(set(s.day))})
    for season, sel in (("summer (May 15-Sep 30)", lambda w: w["window"] < "2026-10"), ("winter (Nov 6-Dec 5)", lambda w: w["window"] >= "2026-10"),
                        ("all", lambda w: True)):
        ws = [w for w in wins if sel(w)]
        if not ws: continue
        es, eb = np.concatenate([w["e_sharp"] for w in ws]), np.concatenate([w["e_blend"] for w in ws])
        d = np.abs(eb) - np.abs(es)
        f = lambda k: [w[k] for w in ws if w[k] is not None]
        res[season] = {"windows": len(ws), "days": sum(len(w["days"]) for w in ws), "sharp": stats(es), "blend": stats(eb),
                       "typical_worse_F": round(float(np.sqrt((eb ** 2).mean()) - np.sqrt((es ** 2).mean())), 2),   # RMS, as the app
                       "median_worse_F": round(float(np.median(np.abs(eb)) - np.median(np.abs(es))), 2),
                       "share_predictions_blend_worse": round(100 * float((d > 0).mean()), 1),
                       "windows_blend_loo_over_1p5": sum(w["loo_blend"] > 1.5 for w in ws),
                       "window_loo_blend_max": max(w["loo_blend"] for w in ws), "window_loo_sharp_max": max(w["loo_sharp"] for w in ws),
                       "brk": {"sharp_nm_median": float(np.median(f("sharp_brk_nm"))), "blend_nm_median": float(np.median(f("blend_brk_nm"))),
                               "sharp_found_within_3nm_median": round(100 * float(np.median(f("sharp_found_3nm"))), 1),
                               "sharp_found_within_0p5nm_median": round(100 * float(np.median(f("sharp_found_0p5nm"))), 1),
                               "blend_real_within_3nm_median": round(100 * float(np.median(f("blend_real_3nm"))), 1) if f("blend_real_3nm") else None,
                               "blend_real_within_0p5nm_median": round(100 * float(np.median(f("blend_real_0p5nm"))), 1) if f("blend_real_0p5nm") else None,
                               "windows_blend_no_breaks": sum(w["blend_brk_nm"] == 0 for w in ws)}}
    res["windows"] = [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in w.items() if k not in ("e_sharp", "e_blend", "days")} for w in wins]
    json.dump(res, open(os.path.join(out, "report.json"), "w"), indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "windows"}, indent=1))
    for w in res["windows"]: print(w)
    return res


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "run": run(*sys.argv[2:6])
    elif cmd == "report": report(sys.argv[2])
    else: print(__doc__); sys.exit(2)
