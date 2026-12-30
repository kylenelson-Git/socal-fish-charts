"""Latest buoy and shore-station readings for the app (web/data/now.json): waves, wind and water temperature.
Runs every 2 hours in GitHub Actions with currents.py. Values are the newest reading in the last 6 hours, per station.

With SFC_NDBC_ONLY=1 (daily.yml's default, Dec 24, 2026) they come straight from NDBC (ndbc.py) and ERDDAP is never asked.

Usage:  python3 now.py                 # download
        python3 now.py --local FILE    # use a saved CSV of the same query (testing)
If the download fails, the copy already on the live site is reused.
"""
import datetime as dt, io, json, math, os, sys, time, urllib.request
T_START = time.monotonic()
# daily.yml: timeout 420 python3 now.py. The NDBC fallback (E) ends NDBC_MARGIN_S before it: the work after it (reading the
# table, the quality checks, writing now.json) took 0.2 s for the real fallback's 1,092 readings (measured Dec 13, 2026).
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
LIMIT_S, NDBC_MARGIN_S = 420, 70 if polite.ndbc_only() else 2   # (NDBC alone: room to read the live copy too, 60 s at most)
import pandas as pd

SERVERS = ["https://coastwatch.pfeg.noaa.gov/erddap", "https://upwell.pfeg.noaa.gov/erddap"]
QUERY = ("/tabledap/cwwcNDBCMet.csv?station,station_name,longitude,latitude,time,WD,WSPD,GST,WVHT,DPD,MWD,ATMP,WTMP"
         "&time%3E=now-6hours&longitude%3E=-120.7&longitude%3C=-115.7&latitude%3E=30.2&latitude%3C=34.6")   # encoded: ERDDAP now rejects a bare > or <
OUT = "../web/data/now.json"
SKIP = {"SDBC1", "OHBC1", "TIXC1"}   # tide gauges and a harbor channel station (no open-water readings)
# Quality checks on top of NOAA's own: values a sensor can't really read here are dropped, as are spikes,
# stuck sensors and water temperatures far off every neighbor's. Each check is counted in now.json's "qc".
LIMITS = {"WVHT": (0.05, 12.0), "DPD": (2, 28), "MWD": (0, 360), "WSPD": (0, 40), "GST": (0, 50), "WD": (0, 360), "WTMP": (7, 32), "ATMP": (-5, 45)}
QC = {"range": 0, "spike": 0, "stuck": 0, "neighbor": 0, "gust": 0}
NOTES = []


def clean(g, sid, name):
    """Return the station's readings (newest last) with bad values set to NaN."""
    g = g.copy()
    for c, (lo, hi) in LIMITS.items():
        bad = g[c].notna() & ((g[c] < lo) | (g[c] > hi))
        if bad.any(): QC["range"] += int(bad.sum()); g.loc[bad, c] = float("nan")
    # spikes: the newest reading vs the median of the rest of the 6 hours (falls back to the reading before)
    # Waves (v0.18.4): too high is a spike only when it also jumps from the reading just before it (within 90 minutes). A sea that
    # builds over hours is real, and publishing it too low is the dangerous mistake (a rise to 4.2 m used to go out as 2.8 m).
    for c, test in (("WTMP", lambda x, m, p, gap: abs(x - m) > 2.0), ("WVHT", lambda x, m, p, gap: (x > 2 * m + 1.0 and gap <= 1.5 and x > 1.6 * p + 0.5) or x < m / 3 - 0.3)):
        while g[c].notna().sum() >= 4:
            v = g[c].dropna(); x, m, p = float(v.iloc[-1]), float(v.iloc[:-1].median()), float(v.iloc[-2])
            gap = abs((pd.Timestamp(g.loc[v.index[-1], "time"]) - pd.Timestamp(g.loc[v.index[-2], "time"])).total_seconds()) / 3600
            if not test(x, m, p, gap): break
            QC["spike"] += 1; g.loc[v.index[-1], c] = float("nan"); NOTES.append(f"{name}: dropped a {c} spike")
    # stuck sensors: the same wind speed and direction (or wave height to the centimeter) six readings running over 3+ hours
    for cols in (("WSPD", "WD"), ("WVHT",)):
        v = g.dropna(subset=list(cols))
        if len(v) >= 6:
            tail = v.tail(6); same = all(tail[c].nunique() == 1 for c in cols)
            span = (pd.Timestamp(tail.time.iloc[-1]) - pd.Timestamp(tail.time.iloc[0])).total_seconds() / 3600
            fine = cols[0] == "WSPD" or any(round(float(x) * 100) % 10 for x in tail[cols[0]])   # waves sent in 0.1 m steps hold steady for hours
            if same and fine and span >= 3 and float(tail[cols[0]].iloc[-1]) > 0:
                QC["stuck"] += 1; NOTES.append(f"{name}: {'wind' if cols[0] == 'WSPD' else 'wave'} sensor stuck"); g[list(cols)] = float("nan")
                if cols[0] == "WSPD": g["GST"] = float("nan")
    return g


DEAD_FILE = os.environ.get("SFC_DEAD_FILE", "/tmp/sfc-dead-hosts.txt")   # hosts that already failed this run (currents.py writes it too)


class NotAsked(RuntimeError): pass


def download():
    """One try per server, 40-second limit, no retries: a blocked or stalled CoastWatch (it happens) costs seconds, not minutes,
    and the NDBC fallback below takes over."""
    if polite.ndbc_only(): raise NotAsked("ERDDAP isn't asked")
    try: dead = set(open(DEAD_FILE).read().split())
    except OSError: dead = set()
    last = None
    for server in SERVERS:
        host = server.split("/")[2]
        if host in dead: last = RuntimeError(f"{host} failed earlier this run"); continue
        try:
            req = urllib.request.Request(server + QUERY, headers={"User-Agent": polite.UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode()
        except Exception as e:  # noqa: BLE001
            last = e
            with open(DEAD_FILE, "a") as f: f.write(host + "\n")
    raise RuntimeError(last)


def num(v, f=None, nd=1):
    if v is None or (isinstance(v, float) and math.isnan(v)): return None
    return round(f(v) if f else float(v), nd)


def main():
    local = sys.argv[sys.argv.index("--local") + 1] if "--local" in sys.argv else None; via = " via NOAA CoastWatch ERDDAP"
    try:
        text = open(local).read() if local else download()
    except Exception as e:  # noqa: BLE001
        if local: raise
        err = e
        try:   # ERDDAP refused the runner: read the same stations straight from NDBC
            import ndbc
            text = ndbc.table(["station", "station_name", "longitude", "latitude", "time", "WD", "WSPD", "GST", "WVHT", "DPD", "MWD", "ATMP", "WTMP"],
                              -120.7, -115.7, 30.2, 34.6, 0.25, limit=max(0.0, LIMIT_S - NDBC_MARGIN_S - (time.monotonic() - T_START)))
            if text.count("\n") < 12: raise RuntimeError("too few NDBC readings")
            via = ""; print("now: NDBC direct" if isinstance(err, NotAsked) else f"now: ERDDAP failed ({err}); using NDBC direct")
        except Exception as e3:  # noqa: BLE001
            text = None; print(f"now: NDBC direct failed{'' if isinstance(err, NotAsked) else ' too'} ({e3})"); err = e3 if isinstance(err, NotAsked) else err
    if text is not None and not local:   # the last 6 hours of every buoy, kept for day_pass.py's check of a satellite pass (no download of its own)
        try: os.makedirs("in", exist_ok=True); open("in/now_buoy.csv", "w").write(text)
        except OSError as e: print(f"now: couldn't keep the readings for day_pass.py ({e.strerror})")
    if text is None:
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        if "/" not in repo: raise SystemExit(f"now: {err}")
        owner, name = repo.split("/", 1)
        try:
            with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{name}/data/now.json", timeout=60) as r: data = r.read()
            json.loads(data); open(OUT, "wb").write(data); print(f"now: {err}; reused the live copy"); return
        except Exception as e2:  # noqa: BLE001
            raise SystemExit(f"now: {err}; live copy unavailable too ({e2})")
    d = pd.read_csv(io.StringIO(text), skiprows=[1]).sort_values("time")
    out = []
    for sid, g in d.groupby("station"):
        if sid in SKIP: continue
        parts0 = [x.strip() for x in str(g.station_name.iloc[-1]).split(" - ")]
        g = clean(g, str(sid), parts0[1] if parts0[0].isdigit() and len(parts0) > 1 else parts0[0])
        # Direction, gust and period describe a particular measurement. A blank or
        # rejected field stays unknown, even if another timestamp has a value.
        def reading(field):
            index = g[field].last_valid_index()
            return {} if index is None else g.loc[index].dropna()

        wind, wave = reading("WSPD"), reading("WVHT")
        last = lambda c: g[c].dropna().iloc[-1] if g[c].notna().any() else None
        when = lambda c: g.loc[g[c].notna(), "time"].iloc[-1][:16] + "Z" if g[c].notna().any() else None
        parts = [x.strip() for x in str(g.station_name.iloc[-1]).split(" - ")]
        nm = parts[1] if parts[0].isdigit() and len(parts) > 1 else parts[0]      # "9410230 - La Jolla, CA" vs "TANNER BANK - 121 NM West…"
        nm = nm.split(",")[0].split("(")[0].strip()
        row = {"id": str(sid), "name": nm.title() if nm.isupper() else nm,
               "lat": round(float(g.latitude.iloc[-1]), 4), "lon": round(float(g.longitude.iloc[-1]), 4),
               "waveFt": num(wave.get("WVHT"), lambda m: m * 3.28084), "waveS": num(wave.get("DPD"), nd=0), "waveDir": num(wave.get("MWD"), nd=0), "waveT": when("WVHT"),
               "windKn": num(wind.get("WSPD"), lambda m: m * 1.94384), "gustKn": num(wind.get("GST"), lambda m: m * 1.94384), "windDir": num(wind.get("WD"), nd=0), "windT": when("WSPD"),
               "waterF": num(last("WTMP"), lambda c: c * 9 / 5 + 32), "waterT": when("WTMP"), "airF": num(last("ATMP"), lambda c: c * 9 / 5 + 32)}
        if row["gustKn"] is not None and row["windKn"] is not None and row["gustKn"] < row["windKn"]: row["gustKn"] = None; QC["gust"] += 1
        if any(row[k] is not None for k in ("waveFt", "windKn", "waterF")): out.append(row)
    for r in out:   # water temperature 7°F+ off the median of every station within 30 nm (needs 2+ neighbors)
        if r["waterF"] is None: continue
        nb = [o["waterF"] for o in out if o is not r and o["waterF"] is not None and math.hypot((o["lat"] - r["lat"]) * 60, (o["lon"] - r["lon"]) * 60 * math.cos(math.radians(r["lat"]))) <= 30]
        if len(nb) >= 2 and abs(r["waterF"] - sorted(nb)[len(nb) // 2]) > 7:
            QC["neighbor"] += 1; NOTES.append(f"{r['name']}: water {r['waterF']}°F vs {sorted(nb)[len(nb) // 2]}°F nearby, dropped"); r["waterF"] = r["waterT"] = None
    out = [r for r in out if any(r[k] is not None for k in ("waveFt", "windKn", "waterF"))]
    res = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "source": f"NOAA NDBC, Scripps CDIP and NOS stations{via}", "qc": {**QC, "notes": NOTES[:6]}, "stations": out}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), separators=(",", ":"))
    print(f"now.json: {len(out)} stations, {sum(r['waveFt'] is not None for r in out)} with waves, {sum(r['windKn'] is not None for r in out)} with wind, "
          f"{sum(r['waterF'] is not None for r in out)} with water temp; {os.path.getsize(OUT):,} bytes; qc {QC} {NOTES[:6]}")


if __name__ == "__main__":
    main()
