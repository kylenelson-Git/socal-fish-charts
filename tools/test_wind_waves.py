#!/usr/bin/env python3
"""Wave period and direction keep their last good copy (spec: "Fix: wave period and direction keep their last good copy",
Dec 11). pipeline/wind.py: matching saved values to new forecast times, the 12-hour limit, the newest copy winning, and the
curl backup that never ran (curl read the request's brackets as a pattern).   usage: python3 tools/test_wind_waves.py [ignored]"""
import datetime as dt, json, os, subprocess, sys, tempfile, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline")); import wind as W

fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name} {info}")

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 11, 19, 0, tzinfo=UTC)
iso = lambda t: t.isoformat(timespec="seconds")
def saved(at, start, n=4, frames=30, step=3):   # a saved copy: frames every 3 hours from start, row k filled with ALPHA[k]
    ts = [start + dt.timedelta(hours=step * k) for k in range(frames)]
    return {"wbuilt": iso(at), "t": [iso(t) for t in ts], "p": [W.ALPHA[k % 90] * n for k in range(frames)], "q": [W.ALPHA[(k + 1) % 90] * n for k in range(frames)]}

# ---------- 1. matching saved values to this run's forecast times: the nearest saved time, within 3 hours ----------
old = saved(NOW - dt.timedelta(hours=4), NOW - dt.timedelta(hours=4))          # frames at 15:00, 18:00, 21:00 ...
new = [iso(NOW + dt.timedelta(hours=h)) for h in (0, 3, 6, 9, 12, 15, 18, 21, 24, 96, 200)]   # 19:00, 22:00, ...; 200 h is past the copy
m = W.map_waves(old, new, 4)
check("waves kept: each new time takes the nearest saved time (19:00 <- 18:00, 22:00 <- 21:00)", m and m[0][0] == W.ALPHA[1] * 4 and m[0][1] == W.ALPHA[2] * 4 and m[1][0] == W.ALPHA[2] * 4, m and m[0][:2])
check("waves kept: a time the copy doesn't reach is left blank ('!')", m and m[0][-1] == "!" * 4 and m[1][-1] == "!" * 4, m and m[0][-1])
check("waves kept: one row per new time, so the frames still line up", m and len(m[0]) == len(new) == len(m[1]))
check("waves kept: rows of the wrong width (another grid) are not used", W.map_waves(saved(NOW, NOW, n=5), new, 4) is None)
check("waves kept: a copy that lines up with under 8 times isn't used", W.map_waves(saved(NOW, NOW, frames=6), new, 4) is None)
off = saved(NOW, NOW + dt.timedelta(hours=1, minutes=30))   # every saved time 1.5 h from a new one: still within 3 hours
check("waves kept: up to 3 hours apart still matches", W.map_waves(off, new, 4) is not None)

# ---------- 2. which copy: the newest, under 12 hours old; the kept file and the live site ----------
cwd = os.getcwd(); real_live = W.live_copy
with tempfile.TemporaryDirectory() as d:
    os.chdir(d); os.makedirs("in")
    try:
        W.live_copy = lambda: None
        check("waves kept: no copy at all -> none", W.kept_waves(new, 4, NOW) is None)
        json.dump(saved(NOW - dt.timedelta(hours=5), NOW - dt.timedelta(hours=5)), open(W.WAVES_LAST, "w"))
        k = W.kept_waves(new, 4, NOW)
        check("waves kept: the saved file, 5 hours old, is used", k and k["src"] == "kept copy" and k["wbuilt"] == iso(NOW - dt.timedelta(hours=5)) and len(k["p"]) == len(new), k and k.get("src"))
        json.dump(saved(NOW - dt.timedelta(hours=13), NOW - dt.timedelta(hours=13)), open(W.WAVES_LAST, "w"))
        check("waves kept: 13 hours old is too old", W.kept_waves(new, 4, NOW) is None)
        live = {"built": iso(NOW - dt.timedelta(hours=3)), **{k: v for k, v in saved(NOW - dt.timedelta(hours=3), NOW - dt.timedelta(hours=3)).items() if k != "wbuilt"}}
        W.live_copy = lambda: json.dumps(live).encode()
        k = W.kept_waves(new, 4, NOW)
        check("waves kept: the live site's copy is used when it's the young one (its build time when it has no wave time)", k and k["src"] == "live site" and k["wbuilt"] == live["built"], k and k.get("src"))
        live2 = dict(live, wbuilt=iso(NOW - dt.timedelta(hours=14)))
        W.live_copy = lambda: json.dumps(live2).encode()
        check("waves kept: a live copy that itself carried old waves (its wave time 14 h ago) isn't used", W.kept_waves(new, 4, NOW) is None)
        json.dump(saved(NOW - dt.timedelta(hours=2), NOW - dt.timedelta(hours=2)), open(W.WAVES_LAST, "w"))
        W.live_copy = lambda: json.dumps(live).encode()
        k = W.kept_waves(new, 4, NOW)
        check("waves kept: the newest of the two wins", k and k["src"] == "kept copy" and k["wbuilt"] == iso(NOW - dt.timedelta(hours=2)), k and k.get("src"))
        live3 = dict(live); live3.pop("p")
        W.live_copy = lambda: json.dumps(live3).encode(); os.remove(W.WAVES_LAST)
        check("waves kept: a live copy without waves doesn't count", W.kept_waves(new, 4, NOW) is None)
    finally:
        os.chdir(cwd); W.live_copy = real_live

# ---------- 3. the curl backup: sends the request as written (-g: brackets are not a pattern) ----------
calls, real = [], (urllib.request.urlopen, subprocess.run, W.time.sleep)
def no_net(*a, **k): raise OSError("timed out")
def fake_curl(cmd, **k):
    calls.append(cmd); url = cmd[-1]
    out = b"junk, not NetCDF" if ".nc?" in url else ("time,depth,latitude,longitude,Tper,Tdir\nUTC,m,degrees_north,degrees_east,s,degrees\n"
                                                      "2026-12-11T18:00:00Z,0.0,32.0,241.0,12.5,280.0\n" + "".join(f"2026-12-11T18:00:00Z,0.0,{30.0 + k / 2},240.0,11.0,270.0\n" for k in range(6))).encode()
    return subprocess.CompletedProcess(cmd, 0 if "-g" in cmd else 3, out if "-g" in cmd else b"", b"")
try:
    urllib.request.urlopen, subprocess.run, W.time.sleep = no_net, fake_curl, (lambda s: None)
    g = W.ww3([NOW - dt.timedelta(hours=1), NOW + dt.timedelta(hours=2)])
finally:
    urllib.request.urlopen, subprocess.run, W.time.sleep = real
check("curl backup: every curl call turns brackets-as-pattern off (-g)", calls and all("-g" in c for c in calls), calls[:1])
j, i = round((32.0 - W.WLAT0) / W.WRES), round((241.0 - W.WLON0) / W.WRES)
check("curl backup: when Python's connection fails, curl's answer is read", g and g.get("2026-12-11T18:00:00Z", {}).get((j, i)) == (12.5, 280.0), g and list(g)[:2])

# ---------- 4. fog and thunder (x) reach back to the start of the NWS's own block (Dec 15 review, finding 8) ----------
# NDFD's weather comes in 3-hour blocks for 3 days, then 6-hour blocks; this file's frames past 72 h are 6 hours apart from the run's
# own hour, so a frame can fall 4 or 5 hours into a block. Before, x_at() looked back only 3 hours and read those as no fog.
Hs = 3600; b0 = NOW.timestamp() + 72 * Hs                        # where the 6-hour blocks begin
seq = [(NOW.timestamp() + 3 * Hs * k, 0) for k in range(24)] + [(b0 + 6 * Hs * k, 2 if k == 1 else 0) for k in range(4)]   # areas of fog in one 6 h block
fog = b0 + 6 * Hs
check("fog reach: 1 hour into a 6-hour block", W.x_at(seq, fog + 1 * Hs) == 2, W.x_at(seq, fog + 1 * Hs))
check("fog reach: 4 hours into a 6-hour block (was read as no fog)", W.x_at(seq, fog + 4 * Hs) == 2, W.x_at(seq, fog + 4 * Hs))
check("fog reach: 5 hours into a 6-hour block (was read as no fog)", W.x_at(seq, fog + 5 * Hs) == 2, W.x_at(seq, fog + 5 * Hs))
check("fog reach: the next block takes over at its own start", W.x_at(seq, fog + 6 * Hs) == 0, W.x_at(seq, fog + 6 * Hs))
check("fog reach: past the last 6-hour block's end there's no value", W.x_at(seq, b0 + 6 * Hs * 3 + 7 * Hs) is None, W.x_at(seq, b0 + 6 * Hs * 3 + 7 * Hs))
check("fog reach: in the 3-hour blocks a frame reads its own block", W.x_at(seq, NOW.timestamp() + 3 * Hs * 5 + 2 * Hs) == 0 and W.x_at([(NOW.timestamp(), 2), (NOW.timestamp() + 3 * Hs, 0)], NOW.timestamp() + 2 * Hs) == 2)
check("fog reach: a hole in the record isn't bridged past 6 hours", W.x_at([(NOW.timestamp(), 2), (NOW.timestamp() + 12 * Hs, 0)], NOW.timestamp() + 7 * Hs) is None)

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
