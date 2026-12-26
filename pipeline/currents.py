"""Surface currents for the app (web/data/currents.json) from NOAA/Scripps HF radar (IOOS HFRNet, hourly).

  now = average of the newest 3 hours in a row (fewer when an hour is missing: nowStart, nowEnd and nowHours say which)
  day = average of the last 25 hours (cancels most of the tide: the background drift); a cell needs 2/3 of them, spanning 18 hours or more

Usage:  python3 currents.py                # download (GitHub Actions)
        python3 currents.py --local DIR    # use DIR/W6.csv and DIR/W2.csv instead (testing)
        SFC_SKIP=coastwatch.pfeg.noaa.gov,upwell.pfeg.noaa.gov python3 currents.py   # pretend those are down (testing)

Dec 24, 2026: with SFC_NDBC_ONLY=1 (daily.yml's default) NDBC's THREDDS server is the only source (polite.py says why).
Sources without it, freshest first: the same HFRNet grids are served by NOAA CoastWatch's ERDDAP (two servers) and by NOAA NDBC's
THREDDS server. CoastWatch sometimes blocks GitHub's machines (HTTP 403) or stalls, and its 2 km grid can lag hours behind
NDBC's copy, so each run asks every source for its newest hour and downloads from the freshest one that answers. A source
that refuses or times out once is skipped for the rest of the run instead of being retried. If a grid can't be had from
any source, that grid alone is kept from the copy on the live site (marked "reused"), so the app keeps its last good currents.
If a grid is missing from both places, the other grid can still go through the normal publish checks on its own.
A grid downloaded fine but older than the live one (a source behind the one used last run) isn't published either: the live
grid stays, with its own times, marked "reused", "keptNewer" and "freshEnd" (keep_newer; plans/radar-hour-regress.md).
"""
import base64, datetime as dt, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, warnings
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
import lanes   # live_base(): where the last published copy is read
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

T_START, NET_END_S = time.monotonic(), 340   # daily.yml: timeout 420 python3 currents.py. The buoy center alone is waited on until NET_END_S, leaving 60 s for the live copy
SERVERS = [] if polite.ndbc_only() else ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"]
RETRY_S, RETRY_BEFORE_S = 10, 200   # the only source gets one more try, unless the script (420 s, daily.yml) is this far along
NDBC = "https://dods.ndbc.noaa.gov/thredds/dodsC"
GRIDS = [  # name, ERDDAP dataset, NDBC dataset, hours, lat range, lon range
    ("2 km", "ucsdHfrW2", "hfradar_uswc_2km", 25, (32.40, 33.62), (-118.70, -117.05)),   # (north of it, v0.18's wider chart has the 6 km grid)
    ("6 km", "ucsdHfrW6", "hfradar_uswc_6km", 25, (30.30, 34.50), (-120.60, -115.80)),   # the whole chart, Mexico included
]
# v0.36: "uphill" (up the coast toward Point Conception) and "downhill" follow the mainland coast directly inshore of each cell: coastdir.py
import coastdir  # noqa: E402
OUT = "../web/data/currents.json"
UA = {"User-Agent": polite.UA}   # Dec 15, 2026: our user agent with support@saltwaterdashboard.com, whatever the host (polite.py)
LABEL = {"coastwatch.pfeg.noaa.gov": "NOAA CoastWatch ERDDAP", "upwell.pfeg.noaa.gov": "NOAA CoastWatch ERDDAP", "dods.ndbc.noaa.gov": "NOAA NDBC THREDDS"}
DEAD_FILE = os.environ.get("SFC_DEAD_FILE", "/tmp/sfc-dead-hosts.txt")   # shared with now.py, which runs next
dead = {h for h in os.environ.get("SFC_SKIP", "").split(",") if h}   # hosts that failed this run: never retried, never waited on
try: dead |= set(open(DEAD_FILE).read().split())   # including ones fetch.py found dead in the step before
except OSError: pass


def fetch(u, timeout):
    if not SERVERS:
        left = NET_END_S - (time.monotonic() - T_START)
        if left < 1: raise RuntimeError("no time left this run")
        timeout = min(timeout, left)
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r:
        return r.read().decode()


def tried(host, fn):
    """fn() against one host. Any failure (403, 5xx, timeout) marks the host dead for the rest of the run."""
    if host in dead: raise RuntimeError(f"{host}: skipped")
    try: return fn()
    except Exception as e:  # noqa: BLE001
        dead.add(host)
        with open(DEAD_FILE, "a") as f: f.write(host + "\n")
        raise RuntimeError(f"{host}: {e}") from None


def again(fn):
    """fn(), and once more after RETRY_S when the buoy center is the only source and there is time: one dropped answer isn't an outage."""
    try: return fn()
    except Exception as e:  # noqa: BLE001
        if SERVERS or time.monotonic() - T_START > RETRY_BEFORE_S or (isinstance(e, urllib.error.HTTPError) and e.code == 404): raise
        print(f"  dods.ndbc.noaa.gov: {e}; one more try"); time.sleep(RETRY_S); return fn()


def url(server, ds, hours, la, lo):
    r = f"[last-{hours - 1}:1:last][({la[0]}):1:({la[1]})][({lo[0]}):1:({lo[1]})]"
    return f"{server}/griddap/{ds}.csv?water_u{r},water_v{r}"


def erddap_newest(server, ds):
    return pd.Timestamp(fetch(f"{server}/griddap/{ds}.csv?time%5B(last)%5D", 25).strip().splitlines()[-1])


def erddap_get(server, ds, hours, la, lo):
    return pd.read_csv(io.StringIO(fetch(url(server, ds, hours, la, lo), 90)), skiprows=[1])


def dap(text):
    """OPeNDAP .ascii reply -> {name: 1-D array}; grids come back flattened in row order, e.g. 'u.u', 'u.time', 'u.lat'."""
    body = re.split(r"\n-{20,}\n", text, maxsplit=1)[1]
    out, cur = {}, None
    for line in body.splitlines():
        line = line.strip()
        if not line: cur = None; continue
        if re.fullmatch(r"[A-Za-z_][\w.]*(\[\d+\])+", line): cur = out.setdefault(line.split("[")[0], []); continue
        if cur is None: continue
        if line.startswith("["): line = line.split(",", 1)[1]
        cur.extend(float(x) for x in line.split(","))
    return {k: np.array(v) for k, v in out.items()}


def ndbc_axes(nds):
    """lat, lon and time (seconds since 1970) of NDBC's HFRNet aggregation, plus u/v packing from its attributes."""
    a = dap(fetch(f"{NDBC}/{nds}.ascii?lat,lon,time", 60))
    das = fetch(f"{NDBC}/{nds}.das", 60)
    blk = re.search(r"\n\s*u \{(.*?)\n\s*\}", das, re.S).group(1)
    scale = float(re.search(r"scale_factor ([-\d.eE]+);", blk).group(1))
    fill = float(re.search(r"_FillValue (-?\d+);", blk).group(1))
    return a["lat"], a["lon"], a["time"], scale, fill


def ndbc_get(nds, hours, la, lo, axes):
    lat, lon, tm, scale, fill = axes
    near = lambda a, v: int(np.abs(a - v).argmin())   # nearest grid line, the way ERDDAP picks its range
    j0, j1 = sorted((near(lat, la[0]), near(lat, la[1]))); i0, i1 = sorted((near(lon, lo[0]), near(lon, lo[1])))
    t1 = len(tm) - 1; t0 = max(0, t1 - hours + 1)
    sel = f"[{t0}:1:{t1}][{j0}:1:{j1}][{i0}:1:{i1}]"
    a = dap(fetch(f"{NDBC}/{nds}.ascii?" + urllib.parse.quote(f"u{sel},v{sel}", safe=",:"), 120))
    nt, ny, nx = t1 - t0 + 1, j1 - j0 + 1, i1 - i0 + 1
    U, V = (np.where(a[k] == fill, np.nan, a[k] * scale).reshape(nt, ny, nx) for k in ("u.u", "v.v"))
    times = np.asarray(pd.to_datetime(a["u.time"], unit="s", utc=True).strftime("%Y-%m-%dT%H:%M:%SZ"))
    T, J, I = (x.ravel() for x in np.meshgrid(np.arange(nt), np.arange(ny), np.arange(nx), indexing="ij"))
    return pd.DataFrame({"time": times[T], "latitude": a["u.lat"][J], "longitude": a["u.lon"][I], "water_u": U.ravel(), "water_v": V.ravel()})


def download(ds, nds, hours, la, lo):
    """Rows (time, latitude, longitude, water_u, water_v in m/s) from the freshest source that answers, and its host."""
    cands, errs = [], []
    for server in SERVERS:   # ask each source for its newest hour (a few hundred bytes)
        host = server.split("/")[2]
        try: cands.append((tried(host, lambda s=server: erddap_newest(s, ds)), host, lambda s=server: erddap_get(s, ds, hours, la, lo)))
        except RuntimeError as e: errs.append(str(e))
    try:
        axes = tried("dods.ndbc.noaa.gov", lambda: again(lambda: ndbc_axes(nds)))
        cands.append((pd.Timestamp(axes[2][-1], unit="s", tz="UTC"), "dods.ndbc.noaa.gov", lambda: again(lambda: ndbc_get(nds, hours, la, lo, axes))))
    except RuntimeError as e: errs.append(str(e))
    for newest, host, load in sorted(cands, key=lambda c: c[0], reverse=True):   # ties keep CoastWatch first
        try:
            d = tried(host, load)
            print(f"{ds}: {host} (newest hour {newest:%Y-%m-%d %H:%MZ}; others: "
                  + (", ".join(f"{h} {t:%H:%MZ}" for t, h, _ in cands if h != host) or "none") + ")")
            return d, host
        except RuntimeError as e: errs.append(str(e))
    raise RuntimeError(f"{ds}: " + "; ".join(errs))


def pack(a):
    """cm/s as signed bytes, -128 = no data, base64 with the same 'i8:' prefix the app already decodes."""
    b = np.where(np.isfinite(a), np.clip(np.round(a * 100), -127, 127), -128).astype(np.int8)
    return "i8:" + base64.b64encode(b.tobytes()).decode()


DAY_MIN_HOURS, DAY_MIN_SPAN, DAY_MIN_CELLS = 12, 18.0, 4   # a day's drift: covered hours, hours first to last, cells


def clean(U, V):
    """The quality checks on hourly maps U[t, y, x], V (m/s, NaN where missing): cleaned copies, which cells are good, and the two kinds dropped."""
    U, V = U.copy(), V.copy(); nt, ny, nx = U.shape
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
    return U, V, good, fast, wild


def grid(name, d):
    lats, lons, times = np.sort(d.latitude.unique()), np.sort(d.longitude.unique()), np.sort(d.time.unique())
    dlat, dlon = float(np.diff(lats).mean()), float(np.diff(lons).mean())
    assert np.abs(np.diff(lats) - dlat).max() < dlat * .02 and np.abs(np.diff(lons) - dlon).max() < dlon * .02, "irregular grid"
    ny, nx, nt = len(lats), len(lons), len(times)
    j = np.searchsorted(lats, d.latitude.values); i = np.searchsorted(lons, d.longitude.values); t = np.searchsorted(times, d.time.values)
    U = np.full((nt, ny, nx), np.nan); V = np.full((nt, ny, nx), np.nan)
    U[t, j, i] = d.water_u.values; V[t, j, i] = d.water_v.values
    U, V, good, fast, wild = clean(U, V)
    qc = {"fast": int(fast.sum()), "wild": int(wild.sum()), "kept": int(good.sum())}
    has = np.where(good.reshape(nt, -1).sum(1) > 0.25 * good.reshape(nt, -1).sum(1).max())[0]   # hours with real coverage
    if not len(has): raise RuntimeError(f"{name}: no data")
    # "now": the newest contiguous run of covered hours, up to 3, by the clock (Dec 15 review: has[-3:] could reach across a gap and was
    # still stamped 3 hours). nowStart/nowEnd/nowHours say which hours were really used.
    th = pd.to_datetime(pd.Series(times[has]), utc=True).reset_index(drop=True); k = len(has) - 1
    while k > 0 and len(has) - k < 3 and th[k] - th[k - 1] == pd.Timedelta(hours=1): k -= 1
    newest = has[k:]

    def avg(idx, need):
        n = good[idx].sum(0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)   # cells with no data in these hours
            u = np.nanmean(U[idx], 0); v = np.nanmean(V[idx], 0)
        u[n < need] = np.nan; v[n < need] = np.nan
        return u, v
    nu, nv = avg(newest, min(2, len(newest)))
    # "day" (the drift under the tide): each cell needs 2/3 of the covered hours AND its own covered hours spanning at least 18 hours,
    # first to last (about 1.5 tides of 12.4 h; less when the whole window is shorter). The old minimum (8 hours, or half) let a cell seen
    # only through one half of the day, and so mostly one stage of the tide, pass that tide off as drift. (Review follow-up: an earlier
    # "some hours in every quarter" rule blanked a whole grid's drift when a radar outage covered one quarter; a 6-hour gap mid-window
    # still leaves both tides seen, so it counts.)
    du, dv = avg(has, -(-2 * len(has) // 3))
    hrs = ((th - th.iloc[0]) / pd.Timedelta(hours=1)).to_numpy(float); gh = good[has]; nh = len(has)
    first = hrs[np.argmax(gh, 0)]; last = hrs[nh - 1 - np.argmax(gh[::-1], 0)]
    wide = gh.any(0) & (last - first >= min(18.0, 0.75 * hrs[-1]))
    du[~wide] = np.nan; dv[~wide] = np.nan
    # An absolute minimum too (review, Dec 15, 2026): the rules above are shares of what's there, so a single covered hour passed them all.
    # A day's drift needs at least DAY_MIN_HOURS covered hours spanning at least DAY_MIN_SPAN hours, and at least DAY_MIN_CELLS cells that
    # passed; short of that every cell is published missing (-128, as any cell without data), never a tide phase passed off as the drift.
    if nh < DAY_MIN_HOURS or hrs[-1] < DAY_MIN_SPAN or int(np.isfinite(du).sum()) < DAY_MIN_CELLS:
        du[:] = np.nan; dv[:] = np.nan
    stamp = lambda k: pd.Timestamp(times[k]).strftime("%Y-%m-%dT%H:%MZ")
    info = {"name": name, "lat0": round(float(lats[0]), 6), "lon0": round(float(lons[0]), 6), "dlat": round(dlat, 7), "dlon": round(dlon, 7),
            "nx": nx, "ny": ny, "nu": pack(nu), "nv": pack(nv), "du": pack(du), "dv": pack(dv),
            "nowStart": stamp(newest[0]), "nowEnd": stamp(newest[-1]), "nowHours": int(len(newest)), "dayStart": stamp(has[0]), "dayEnd": stamp(has[-1]), "dayHours": int(len(has)),
            "cellsNow": int(np.isfinite(nu).sum()), "cellsDay": int(np.isfinite(du).sum()), "qc": qc}
    spd = np.hypot(nu, nv) * 1.94384
    print(f"{name}: {nt} h ({info['dayStart']} → {info['dayEnd']}), now = {len(newest)} h to {info['nowEnd']}, "
          f"{info['cellsNow']} cells now / {info['cellsDay']} day; qc {qc}; speed now median {np.nanmedian(spd):.2f} kn, max {np.nanmax(spd):.2f} kn")
    return info


def live_copy():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return {}
    try:
        with urllib.request.urlopen(lanes.live_base() + "data/currents.json", timeout=60) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001
        return {}


KEEP_MAX_AGE_H = 12   # a newer live grid older than this has expired (check.py's limit for a fresh grid)


def keep_newer(g, d, old, now):
    """Dec 16, 2026 (plans/radar-hour-regress.md): True when the live grid `old` should stay published instead of the fresh grid g
    built from rows d, because g is older. Not when the hours are equal (a coverage repair comes through), when the source's rows
    hold old's newest hour itself without real coverage (re-sent empty: QC has withdrawn it, and the fresh grid stands; that hour
    merely absent, or a later hour blank, is a lag, not a withdrawal), or when old has expired (over 12 hours old, or dated ahead)."""
    if not old or old.get("model") or not old.get("nowEnd"): return False
    try: lend = pd.Timestamp(old["nowEnd"]); fend = pd.Timestamp(g["nowEnd"])
    except Exception: return False  # noqa: BLE001
    if lend <= fend: return False
    if (pd.to_datetime(pd.Series(d.time), utc=True) == lend).any(): return False   # the live hour is in the rows, yet g ends before it: withdrawn
    return pd.Timedelta(0) <= now - lend <= pd.Timedelta(hours=KEEP_MAX_AGE_H)


def main():
    local = sys.argv[sys.argv.index("--local") + 1] if "--local" in sys.argv else None
    grids, used, live = [], set(), None
    now = pd.Timestamp.now(tz="UTC")
    for name, ds, nds, hours, la, lo in GRIDS:
        try:
            if local: d, host = pd.read_csv(os.path.join(local, "W2.csv" if ds.endswith("W2") else "W6.csv"), skiprows=[1]), "local"
            else: d, host = download(ds, nds, hours, la, lo)
            g = grid(name, d); g["src"] = host
            if not local:   # never an older hour than the valid one already live, grid by grid
                live = live if live is not None else live_copy()
                old = next((x for x in live.get("grids", []) if x.get("name") == name), None)
                if keep_newer(g, d, old, now):
                    old = {**old, "reused": True, "keptNewer": True, "freshEnd": g["nowEnd"]}; grids.append(old)
                    print(f"currents: {name} from {host} ends {g['nowEnd']}, older than the live grid's {old['nowEnd']}: kept the live grid")
                    continue
            grids.append(g); used.add(host)
        except Exception as e:  # noqa: BLE001 - keep just this grid from the live site
            if local: raise
            live = live if live is not None else live_copy()
            old = next((g for g in live.get("grids", []) if g.get("name") == name), None)
            if not old:   # the last build may have dropped an expired grid
                print(f"::warning::currents: {e}; no live {name} grid to keep either. Omitting {name} this run")
                continue
            old = {k: v for k, v in old.items() if k not in ("keptNewer", "freshEnd")}   # (a plain reuse, even of a grid kept newer last run)
            old["reused"] = True; grids.append(old)
            print(f"currents: {e}; kept the live {name} grid (newest hour {old.get('nowEnd')})")
    if not grids: raise SystemExit("currents: neither radar grid available from the sources or the live site")
    src = " and ".join(sorted({LABEL.get(h, h) for h in used})) or "the last good copy"
    out = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "uphill": 330, "coast": coastdir.published(),   # ("uphill": the old single bearing, kept one release for apps cached before v0.36)
           "source": f"NOAA/Scripps HF radar (IOOS HFRNet) via {src}", "grids": grids}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(out, open(OUT, "w"), separators=(",", ":"))
    print(f"currents.json {os.path.getsize(OUT):,} bytes")


if __name__ == "__main__":
    main()
