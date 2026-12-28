"""GOES-West's hourly sea temperatures for the polar map's days -> in/goes_YYYY-MM-DD.nc (Dec 11, 2026).

big_model.py fills the polar map's cloud gaps with them (its GOES-West section; the back-test is tools/goes_backtest.py).
One file per UTC day in in/m_l3s.csv: every hour of that day over the chart's box, with ACSPO's quality flag, as NOAA's ERDDAP
sends it (about 6 MB). fetch.py calls fetch_days() after its own downloads.
Files ride from run to run in in/ (the cache step in daily.yml). A day is downloaded once it has ended plus FINAL_H hours and
then kept; a day that hasn't is downloaded again next run; files more than KEEP_DAYS days old are deleted.
It never fails the build: a day NOAA won't send is just missing, and the map is built without it. SFC_GOES=0: nothing is
downloaded (big_model.py then skips the fill too).
SFC_GOES_AWS=1 (Dec 28, 2026, off until it is set): the hours come from NOAA's archive on Amazon (goes_aws.py) and SERVER isn't asked.
Usage: python3 goes.py   (the same as fetch.py's call, for a manual run)
"""
import datetime as dt, json, os, re, subprocess, time
from big_cfg import LAT0, LAT1, LON0, LON1

SERVER = "https://coastwatch.pfeg.noaa.gov/erddap"   # the only ERDDAP listing GOES-West's hourly sea temperature (Dec 2026)
HOST = "coastwatch.pfeg.noaa.gov"
KEEP_DAYS = 8       # the polar map looks back 6 days
FINAL_H = 6         # NOAA usually posts each hour within 1 to 4 hours (4 on Dec 11, 2026); 6 hours after a day ends, its file is complete
BUDGET_S = 150      # all of GOES-West's downloads in one run (fetch.py runs under a 900-second limit)
FILE_S = 60         # one day's file (about 6 MB)
import polite
UA = polite.UA   # Dec 13, 2026: our user agent with support@saltwaterdashboard.com (polite.py)


def url(day):
    t = f"[({day}T00:00:00Z):1:({day}T23:00:00Z)][({LAT1}):1:({LAT0})][({LON0}):1:({LON1})]"
    return f"{SERVER}/griddap/goes_west.nc?" + f"sea_surface_temperature{t},quality_level{t}".replace("[", "%5B").replace("]", "%5D")


def sharp_days(path):
    """The UTC days of the polar map (the time column of in/m_l3s.csv), oldest first."""
    days = set()
    with open(path) as f:
        next(f, None); next(f, None)
        for line in f:
            if len(line) >= 10: days.add(line[:10])
    return sorted(days)


def final(day, now):
    return now >= dt.datetime.fromisoformat(day + "T00:00:00+00:00") + dt.timedelta(days=1, hours=FINAL_H)


def valid(path):
    """(True, hours) for a readable GOES-West file; (False, 0) for anything else, an error page included."""
    try:
        from scipy.io import netcdf_file
        f = netcdf_file(path, "r", mmap=False)
        ok = {"time", "latitude", "longitude", "sea_surface_temperature", "quality_level"} <= set(f.variables)
        n = int(f.variables["time"].shape[0]) if ok else 0; f.close()
        return (True, n) if ok and n > 0 else (False, 0)
    except Exception:  # noqa: BLE001
        return False, 0


def download(u, path, timeout, ua=UA):
    tmp = path + ".part"
    p = subprocess.run(["curl", "-A", ua, "-sS", "-L", "--fail", "--connect-timeout", "15", "-m", str(int(timeout)), "-o", tmp, u],
                       capture_output=True, text=True)
    polite.note(HOST, p.returncode == 0, (p.stderr.strip().splitlines() or [""])[-1][-160:])   # counted in the build line
    if p.returncode != 0:
        if os.path.exists(tmp): os.remove(tmp)
        return False, (p.stderr.strip() or f"curl {p.returncode}")[-200:]
    ok, hours = valid(tmp)
    if not ok:
        os.remove(tmp); return False, "not a GOES-West file"
    os.replace(tmp, path); return True, hours


def prune(now, folder, keep=KEEP_DAYS):
    gone = []
    for fn in os.listdir(folder):
        m = re.fullmatch(r"goes_(\d{4}-\d{2}-\d{2})(?:\.amazon)?\.nc(\.part)?", fn)
        if m and (m.group(2) or (now.date() - dt.date.fromisoformat(m.group(1))).days > keep):
            os.remove(os.path.join(folder, fn)); gone.append(m.group(1))
    return gone


def drop_amazon(folder, status, refetch):
    """SFC_GOES_AWS=0, or no comparison that passed: Amazon's looks leave the map at once. refetch: the old source is asked again for the days
    Amazon's rules closed over its copy."""
    for fn in os.listdir(folder):
        if re.fullmatch(r"goes_\d{4}-\d{2}-\d{2}\.amazon\.nc", fn): os.remove(os.path.join(folder, fn))
    for d, v in list(status.items()):
        if v.get("src") == "Amazon":
            if os.path.exists(os.path.join(folder, f"goes_{d}.nc")): os.remove(os.path.join(folder, f"goes_{d}.nc"))
            del status[d]
        elif refetch and v.get("tried"): del status[d]   # (its file stays until the new one is here)
    for fn in os.listdir(folder):   # the list of days can be lost, damaged or wrong: the file says itself whose it is
        if re.fullmatch(r"goes_\d{4}-\d{2}-\d{2}\.nc", fn):
            try:
                import goes_aws
                if goes_aws.is_mine(os.path.join(folder, fn)): os.remove(os.path.join(folder, fn)); status.pop(fn[5:15], None)
            except Exception as e: print(f"     GOES-West: {fn} couldn't be checked ({type(e).__name__})")  # noqa: BLE001


def fetch_days(now=None, folder="in", getter=download, dead=None, budget=BUDGET_S):
    """Download the polar map's days that aren't here yet, or weren't final when last fetched. Returns a short report."""
    if os.environ.get("SFC_GOES", "1") != "1": return {"skipped": "SFC_GOES=0"}
    now = now or dt.datetime.now(dt.timezone.utc)
    l3s = os.path.join(folder, "m_l3s.csv")
    if not os.path.exists(l3s): return {"skipped": "no polar map days (in/m_l3s.csv)"}
    sp = os.path.join(folder, "goes_status.json")
    try: status = json.load(open(sp)); status = {d: v for d, v in status.items() if isinstance(v, dict)} if isinstance(status, dict) else {}
    except (OSError, ValueError): status = {}
    days = sharp_days(l3s); rep = {"days": days, "got": [], "failed": [], "kept": []}
    t0 = time.time()
    aws = os.environ.get("SFC_GOES_AWS", "0").strip() == "1"; hold = None; ok = None; ask_old = None
    if aws:
        try:
            import goes_aws
            old = [d for d in days if status.get(d, {}).get("final") and status[d].get("src") != "Amazon" and os.path.exists(os.path.join(folder, f"goes_{d}.nc"))]
            for d in [d for d in old if goes_aws.is_mine(os.path.join(folder, f"goes_{d}.nc"))]: old.remove(d); status[d]["src"] = "Amazon"   # the file says so itself
            ok, why = goes_aws.prove_days(folder, old, now, budget)
            if ok is None: ask_old = goes_aws.old_wanted(folder, old, [d for d in days if final(d, now) and d not in old])
        except Exception as e: ok, why = None, f"{type(e).__name__}: {e}"[:200]  # noqa: BLE001
        rep["proof"] = why; print(f"GOES-West on Amazon beside the old source: {'used' if ok else 'NOT used'}, {why}")
        if not ok: hold = "Amazon's looks aren't used: see the comparison"; print("::warning::GOES-West's looks on Amazon weren't used, so new days get no cloud gap fill (goes_aws.py)")
    if not ok: drop_amazon(folder, status, refetch=not aws)
    for d in (days[::-1] if aws else days):   # (Amazon: newest first, so a slow day costs the oldest)
        path = os.path.join(folder, f"goes_{d}.nc")
        if status.get(d, {}).get("final") and (os.path.exists(path) or aws and status[d].get("hours") == 0): rep["kept"].append(d); continue
        left = budget - (time.time() - t0)
        if aws and d != ask_old:
            if hold or left < goes_aws.MIN_S: rep["failed"].append([d, hold or "skipped: time budget used up"]); continue
            try: got = goes_aws.day(d, path, now, min(FILE_S, left), have=status.get(d), final_h=FINAL_H)
            except Exception as e: rep["failed"].append([d, f"Amazon: {str(e)[:160] or type(e).__name__}"]); continue  # noqa: BLE001
            status[d] = {**got, "got": now.strftime("%Y-%m-%dT%H:%MZ")}; rep["got"].append([d, got["hours"]])
            if got["bad"]: print(f"GOES-West {d}, hours left out: {got['bad']}")
            continue
        if HOST in (dead or set()): rep["failed"].append([d, "skipped: the server failed earlier this run"]); continue
        if left < 15: rep["failed"].append([d, "skipped: time budget used up"]); continue
        try:
            ok, info = getter(url(d), path, min(FILE_S, left))
        except Exception as e:  # noqa: BLE001
            ok, info = False, f"error: {e}"[-200:]
        if ok:
            status[d] = {"final": final(d, now), "hours": info, "got": now.strftime("%Y-%m-%dT%H:%MZ")}; rep["got"].append([d, info])
        else:
            rep["failed"].append([d, str(info)])
            if os.path.exists(path + ".part"): os.remove(path + ".part")
    prune(now, folder)
    have = {m.group(1) for fn in os.listdir(folder) for m in [re.fullmatch(r"goes_(\d{4}-\d{2}-\d{2})\.nc", fn)] if m}
    status = {d: v for d, v in status.items() if d in have or v.get("src") == "Amazon" and v.get("hours") == 0 and d in days}
    json.dump(status, open(sp, "w"), indent=1)
    print(f"GOES-West: {len(rep['got'])} day(s) downloaded {[x[0] for x in rep['got']]}, {len(rep['kept'])} kept, "
          f"{len(rep['failed'])} failed {rep['failed'][:3]}")
    return rep


if __name__ == "__main__":
    fetch_days()
