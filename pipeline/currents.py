"""Surface currents for the app (web/data/currents.json) from NOAA/Scripps HF radar (IOOS HFRNet, hourly).

  now = average of the newest 3 hours (what the water is doing right now)
  day = average of the last 25 hours (cancels most of the tide: the background drift)

Usage:  python3 currents.py                # download from ERDDAP (GitHub Actions)
        python3 currents.py --local DIR    # use DIR/W6.csv and DIR/W2.csv instead (testing)
If the download fails, the copy already on the live site is reused so the app keeps its last good currents.
"""
import base64, datetime as dt, io, json, os, sys, time, urllib.request, warnings
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

SERVERS = ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"]
GRIDS = [  # name, ERDDAP dataset, hours, lat range, lon range
    ("2 km", "ucsdHfrW2", 25, (32.40, 33.62), (-118.70, -117.05)),
    ("6 km", "ucsdHfrW6", 25, (30.30, 33.62), (-119.60, -115.80)),   # the whole chart, Mexico included
]
UPHILL = 330          # degrees true: "uphill" = up the coast toward Los Angeles; "downhill" = toward Mexico
OUT = "../web/data/currents.json"


def url(server, ds, hours, la, lo):
    r = f"[last-{hours - 1}:1:last][({la[0]}):1:({la[1]})][({lo[0]}):1:({lo[1]})]"
    return f"{server}/griddap/{ds}.csv?water_u{r},water_v{r}"


def download(ds, hours, la, lo):
    last = None
    for server in SERVERS:
        for attempt in range(2):
            try:
                req = urllib.request.Request(url(server, ds, hours, la, lo), headers={"User-Agent": "SoCalFishCharts/0.2 (github.com)"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    return r.read().decode()
            except Exception as e:  # noqa: BLE001 - try the next server
                last = e; time.sleep(5)
    raise RuntimeError(f"{ds}: {last}")


def pack(a):
    """cm/s as signed bytes, -128 = no data, base64 with the same 'i8:' prefix the app already decodes."""
    b = np.where(np.isfinite(a), np.clip(np.round(a * 100), -127, 127), -128).astype(np.int8)
    return "i8:" + base64.b64encode(b.tobytes()).decode()


def grid(name, text):
    d = pd.read_csv(io.StringIO(text), skiprows=[1])
    lats, lons, times = np.sort(d.latitude.unique()), np.sort(d.longitude.unique()), np.sort(d.time.unique())
    dlat, dlon = float(np.diff(lats).mean()), float(np.diff(lons).mean())
    assert np.abs(np.diff(lats) - dlat).max() < dlat * .02 and np.abs(np.diff(lons) - dlon).max() < dlon * .02, "irregular grid"
    ny, nx, nt = len(lats), len(lons), len(times)
    j = np.searchsorted(lats, d.latitude.values); i = np.searchsorted(lons, d.longitude.values); t = np.searchsorted(times, d.time.values)
    U = np.full((nt, ny, nx), np.nan); V = np.full((nt, ny, nx), np.nan)
    U[t, j, i] = d.water_u.values; V[t, j, i] = d.water_v.values
    # quality checks on top of HFRNet's: drop hourly vectors faster than 1.2 m/s (about 2.3 kn; currents here rarely top 1 m/s)
    # and vectors that disagree with their neighbors' median by more than 0.4 m/s (the wild arrows at the edge of coverage)
    good = np.isfinite(U) & np.isfinite(V)
    fast = good & (np.hypot(U, V) > 1.2); U[fast] = np.nan; V[fast] = np.nan
    pad = lambda A: np.pad(A, ((0, 0), (1, 1), (1, 1)), constant_values=np.nan)
    ring = lambda A: np.delete(sliding_window_view(pad(A), (3, 3), axis=(1, 2)).reshape(nt, ny, nx, 9), 4, axis=-1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        RU, RV = ring(U), ring(V); nnb = np.isfinite(RU).sum(-1)
        mu, mv = np.nanmedian(RU, -1), np.nanmedian(RV, -1)
    wild = np.isfinite(U) & (nnb >= 4) & (np.hypot(U - mu, V - mv) > 0.4); U[wild] = np.nan; V[wild] = np.nan
    good = np.isfinite(U) & np.isfinite(V)
    qc = {"fast": int(fast.sum()), "wild": int(wild.sum()), "kept": int(good.sum())}
    has = np.where(good.reshape(nt, -1).sum(1) > 0.25 * good.reshape(nt, -1).sum(1).max())[0]   # hours with real coverage
    if not len(has): raise RuntimeError(f"{name}: no data")
    newest = has[-3:]

    def avg(idx, need):
        n = good[idx].sum(0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)   # cells with no data in these hours
            u = np.nanmean(U[idx], 0); v = np.nanmean(V[idx], 0)
        u[n < need] = np.nan; v[n < need] = np.nan
        return u, v
    nu, nv = avg(newest, 2)
    du, dv = avg(has, max(8, len(has) // 2))
    stamp = lambda k: pd.Timestamp(times[k]).strftime("%Y-%m-%dT%H:%MZ")
    info = {"name": name, "lat0": round(float(lats[0]), 6), "lon0": round(float(lons[0]), 6), "dlat": round(dlat, 7), "dlon": round(dlon, 7),
            "nx": nx, "ny": ny, "nu": pack(nu), "nv": pack(nv), "du": pack(du), "dv": pack(dv),
            "nowEnd": stamp(newest[-1]), "nowHours": int(len(newest)), "dayStart": stamp(has[0]), "dayEnd": stamp(has[-1]), "dayHours": int(len(has)),
            "cellsNow": int(np.isfinite(nu).sum()), "cellsDay": int(np.isfinite(du).sum()), "qc": qc}
    spd = np.hypot(nu, nv) * 1.94384
    print(f"{name}: {nt} h ({info['dayStart']} → {info['dayEnd']}), now = {len(newest)} h to {info['nowEnd']}, "
          f"{info['cellsNow']} cells now / {info['cellsDay']} day; qc {qc}; speed now median {np.nanmedian(spd):.2f} kn, max {np.nanmax(spd):.2f} kn")
    return info


def reuse_live(reason):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: raise SystemExit(f"currents: {reason}; no live copy to reuse")
    owner, name = repo.split("/", 1)
    live = f"https://{owner.lower()}.github.io/{name}/data/currents.json"
    try:
        with urllib.request.urlopen(live, timeout=60) as r: data = r.read()
        json.loads(data); open(OUT, "wb").write(data)
        print(f"currents: {reason}; reused the live copy from {live}")
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"currents: {reason}; live copy unavailable too ({e})")


def main():
    local = sys.argv[sys.argv.index("--local") + 1] if "--local" in sys.argv else None
    grids = []
    try:
        for name, ds, hours, la, lo in GRIDS:
            text = open(os.path.join(local, "W2.csv" if ds.endswith("W2") else "W6.csv")).read() if local else download(ds, hours, la, lo)
            grids.append(grid(name, text))
    except Exception as e:  # noqa: BLE001
        if local: raise
        reuse_live(str(e)); return
    out = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "uphill": UPHILL,
           "source": "NOAA/Scripps HF radar (IOOS HFRNet) via NOAA CoastWatch ERDDAP", "grids": grids}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print(f"currents.json {os.path.getsize(OUT):,} bytes")


if __name__ == "__main__":
    main()
