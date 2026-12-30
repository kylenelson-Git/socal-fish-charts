#!/usr/bin/env python3
"""v0.24.0 accuracy log (spec: "Accuracy log"): the scorer on made-up logs with known answers, the collector on a local copy of
the app with made-up data, and the 📏 How accurate is Saltwater Dashboard? page.   usage: python3 tools/test_accuracy_log.py [ignored base URL]"""
import base64, datetime as dt, functools, http.server, json, math, os, re, socket, sys, tempfile, threading
from pathlib import Path

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent; WEB = ROOT / "web"
sys.path.insert(0, str(HERE)); import accuracy_log as A

fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name} {info}")

def iso(h): return A.iso_h(h)
B = A.hrs("2026-12-20T00:00Z")   # a run hour to build made-up logs around

def rec(h, temp=(), cur=None, wind=None, loo=None, app_built=None):
    r = {"v": 1, "at": iso(h), "app": "0.24.0", "built": {"app": app_built or iso(h)}, "temp": [list(t) for t in temp], "cur": cur, "wind": wind}
    if loo: r["loo"], r["looMax"] = loo
    r["_h"] = A.hrs(r["at"]); return r

# ---------- 1. water temperature: the map vs the buoy 3 to 9 hours later, the reading nearest 6 hours ----------
R = [rec(B, [["A", 60.0, 59.0, iso(B - .2)], ["Z", None, 50.0, iso(B - .2)]]),
     rec(B + 3, [["A", 60.1, 59.0, iso(B + 2)]]),          # +2 h: too soon for the first run's map
     rec(B + 6, [["A", 60.2, 60.5, iso(B + 5)]]),          # +5 h
     rec(B + 9, [["A", 60.3, 61.0, iso(B + 8)]]),          # +8 h
     rec(B + 12, [["A", 60.4, 61.0, iso(B + 8)]])]         # the buoy stopped reporting: the same 8 h reading again
tp = A.temp_pairs(R)
check("temps: each map value is paired with the buoy reading nearest 6 hours later, within 3 to 9 hours", sorted(round(e, 2) for _, e in tp) == [-0.9, -0.5], tp)
check("temps: the pair is timed by the buoy reading", sorted(round(t - B, 2) for t, _ in tp) == [5.0, 8.0], tp)
check("temps: a repeated (stale) reading is one reading, and a map with no value is skipped", len(tp) == 2)
s = A.temp_stats([e for _, e in tp])
check("temps: typical miss is the median miss, with the bias, 9-in-10, and the percentage within 1°F", s == {"n": 2, "miss": 0.7, "bias": -0.7, "p90": 0.9, "in": 100.0}, s)
s = A.temp_stats([1.0, -1.0, 1.01])
check("temps: within 1°F counts exactly 1°F as within", s["in"] == 66.7, s)

# ---------- 2. currents: the forecast hour vs the radar's 3-hour mean centered on it; held = the run's own reading ----------
n0, n1, n2, m0 = 0, 1, 2, 12   # spots: three near (2 km radar), one mid (6 km)
def cur(H, ne2, ne6, obs, fc): return {"sv": 1, "H": H, "t0h": H - 2, "ne": {"2 km": ne2, "6 km": ne6}, "obs": obs, "fc": fc}
def obs_list(d): return [d.get(k) for k in range(len(A.SPOTS[1]))]
rows = [None] * len(A.SPOTS[1])
rows[n0] = [None, None, -5, 9, None, None]      # forecast only for the lead's own hour
rows[n1] = [1, 1, None, None, 6, -9]            # forecast for the hour before and after; radar only after
rows[n2] = [-6, 10, None, None, 4, 4]           # radar both before and after: the hour before wins
rows[m0] = [None, None, 8, -14, None, None]
H1 = int(B)
R = [rec(H1, cur=cur(H1, H1 - 1, H1 - 2, obs_list({n0: [3, -6], n1: [-2, 5], n2: [0, 0], m0: [5, 5]}), {"24": rows})),
     rec(H1 + 26, cur=cur(H1 + 26, H1 + 25, H1 + 25, obs_list({n0: [-4, 7], m0: [6, -10]}), {})),   # 2 km centered on +24 h
     rec(H1 + 27, cur=cur(H1 + 27, H1 + 26, None, obs_list({n1: [-3, 6], n2: [1, -1]}), {})),        # centered on +25 h
     rec(H1 + 25, cur=cur(H1 + 25, H1 + 24, None, obs_list({n2: [-5, 8]}), {}))]                   # centered on +23 h
R.sort(key=lambda r: r["_h"])
cp = sorted(A.cur_pairs(R))
want = sorted([(H1 + 24, "near", 24, -5, 9, -4, 7, 3, -6), (H1 + 25, "near", 24, 6, -9, -3, 6, -2, 5), (H1 + 23, "near", 24, -6, 10, -5, 8, 0, 0),
               (H1 + 24, "mid", 24, 8, -14, 6, -10, 5, 5)])
check("currents: forecast hours meet the radar mean centered on them (own hour first, then before, then after; one per run)", cp == want, cp)
c = A.cur_stats([p for p in cp if p[1] == "near" and p[0] == H1 + 24])
check("currents: right way, held, and misses in cm/s (as the build's 14-day score)", c == {"n": 1, "nh": 1, "m": 1, "dir": 100.0, "hold": 0.0, "rms": 2.2, "holdRms": 14.8}, c)
c = A.cur_stats([p for p in cp if p[1] == "near"])
check("currents: a forecast the wrong way counts against it; water barely moving (under 3 cm/s along the coast) is left out of right-way, "
      "for the forecast and the held reading alike (Dec 15, 2026: both on the same checks)",
      (c["n"], c["dir"], c["nh"], c["hold"], c["m"]) == (2, 50.0, 2, 50.0, 3), c)
check("currents: uphill is 330°T", abs(A.along(-0.5, math.sqrt(3) / 2) - 1) < 1e-9 and abs(A.along(math.sqrt(3) / 2, 0.5)) < 1e-9)
R2 = [dict(r, cur=dict(r["cur"], sv=99)) for r in R]
check("currents: a run saved with an unknown spot list is ignored, not mis-paired", A.cur_pairs(R2) == [])

# ---------- 2b. currents: the coast's own up-bearing at each spot, and a radar window timed by its real span (review, Dec 15, 2026) ----------
vec = lambda b, m: [round(m * math.sin(math.radians(b))), round(m * math.cos(math.radians(b)))]
def cur2(H, ne, nw, obs, fc): return {"sv": 1, "H": H, "t0h": H - 2, "ne": {"2 km": ne, "6 km": ne}, "nw": {"2 km": nw, "6 km": nw}, "obs": obs, "fc": fc}
rows = [None] * len(A.SPOTS[1]); rows[n0] = [None, None, *vec(150, 30), None, None]
def run2(nw, ne_off, legacy=False):
    a = rec(H1, cur=cur2(H1, H1 - 1, 3, obs_list({n0: vec(50, 30)}), {"24": rows}))
    b = rec(H1 + 26, cur=cur2(H1 + 26, H1 + ne_off, nw, obs_list({n0: vec(50, 30)}), {}))
    if legacy:
        for r in (a, b): del r["cur"]["nw"]
    return sorted(A.cur_pairs(sorted([a, b], key=lambda r: r["_h"])))
spot_b = A.spot_bearing(1, n0)
check("currents: a spot's up-coast bearing is the pipeline's local coast bearing, not a fixed 330°", spot_b == 308.0, spot_b)
p3 = run2(3, 25)
check("currents: a 3-hour window ending at ne is centered on ne-1; the pair carries the spot's bearing", len(p3) == 1 and p3[0][0] == H1 + 24 and p3[0][-1] == 308.0, p3)
check("currents: right-way is judged along the local bearing (radar 50° is downhill at a 308° coast, forecast 150° agrees)",
      A.cur_stats(p3)["dir"] == 100.0 and A.cur_stats(p3)["hold"] == 100.0, A.cur_stats(p3))
pl = run2(3, 25, legacy=True)
check("currents: a legacy row (no window length) still loads and scores as before on the fixed 330° (there radar is uphill, forecast down), pair marked legacy",
      len(pl) == 1 and len(pl[0]) == 9 and A.cur_stats(pl)["dir"] == 0.0, pl)
p1 = run2(1, 24)
check("currents: a one-hour window is centered on its own hour", len(p1) == 1 and p1[0][0] == H1 + 24, p1)
check("currents: a two-hour window has no whole hour at its center: not paired", run2(2, 25) == [], run2(2, 25))
check("currents: a one-hour window ending at ne is not mistaken for a 3-hour one (not paired with the hour before it)", run2(1, 25) == [], run2(1, 25))

# ---------- 3. wind and seas: each forecast frame vs the reading nearest it within 90 minutes ----------
ids = ["46025", "46224"]
def wind(fr, fc, obs): return {"ids": ids, "fr": fr, "fc": fc, "obs": obs}
R = [rec(B, wind=wind({"6": B + 6, "12": B + 12, "24": B + 24, "48": B + 48},
                      {"6": [[4.0, 90, None], None], "12": [[9.0, 350, None], None], "24": [[15.0, 300, 4.0], [5.0, 280, 3.0]], "48": [[20.0, 300, 6.0], None]},
                      [[1.0, 0, iso(B - .3), 2.0, iso(B - .3)], [None, None, None, 2.0, iso(B - .3)]])),
     rec(B + 6.2, wind=wind({}, {}, [[3.0, 270, iso(B + 6), None, None], [None, None, None, None, None]])),
     rec(B + 12.6, wind=wind({}, {}, [[6.0, 10, iso(B + 12.5), None, None], [None, None, None, None, None]])),
     rec(B + 24.7, wind=wind({}, {}, [[12.0, 320, iso(B + 24.5), 5.0, iso(B + 24.5)], [None, None, None, 2.5, iso(B + 23)]])),
     rec(B + 50.2, wind=wind({}, {}, [[30.0, 300, iso(B + 50), 9.0, iso(B + 50)], [None, None, None, None, None]]))]
wp, sp = A.wind_pairs(R)
wp = sorted((round(t - B, 2), k, L, round(e, 2), de) for t, k, L, e, de in wp); sp = sorted((round(t - B, 2), L, round(e, 2)) for t, L, e in sp)
check("wind: speed and direction misses; direction wraps through north (350° vs 10° is 20°); light wind's direction isn't scored",
      wp == [(6.0, "buoy", 6, 1.0, None), (12.0, "buoy", 12, 3.0, 20), (24.0, "buoy", 24, 3.0, 20)], wp)
check("wind and seas: a reading more than 90 minutes from the frame isn't used (+48 h had one 2 hours off)", all(p[2] != 48 for p in wp) and all(p[1] != 48 for p in sp))
check("seas: each buoy's waves, including buoys with no wind sensor", sp == [(24.0, 24, -1.0), (24.0, 24, 0.5)], sp)
v = A.wind_stats([(0, "buoy", 24, 3.0, 20), (0, "buoy", 24, -1.0, None), (0, "buoy", 24, 5.0, 40), (0, "buoy", 24, -6.0, 90)])
check("wind: typical miss (median), bias, direction, and the percentages within 5 kn and 45°",
      v == {"n": 4, "miss": 4.0, "bias": 1.0, "nd": 3, "dir": 40, "in": 75.0, "din": 66.7}, v)

# ---------- 4. the email limits (spec): over 7 days, temps > 1°F; day-ahead current > 5 points worse than held; day-ahead wind > 8 kn ----------
def summ(temp=None, cur24=None, wind24=None, runs=10, last_h=0):
    return {"runs": runs, "last": iso(B - last_h), "w": {"7": {"temp": temp, "cur": {"all": {"24": cur24}} if cur24 else {}, "wind": {"buoy": {"24": wind24}} if wind24 else {}}}}
a = A.alerts(summ({"n": 60, "miss": 1.2}, {"n": 150, "nh": 150, "dir": 80.0, "hold": 86.0}, {"n": 40, "miss": 9.0}), B)
check("alerts: all three limits passed -> three plain-words alerts", len(a) == 3 and "Water temperature" in a[0] and "Currents" in a[1] and "Wind" in a[2], a)
check("alerts: at the limits exactly, nothing (temps 1.0°F, current 5 points, wind 8 kn)",
      A.alerts(summ({"n": 60, "miss": 1.0}, {"n": 150, "nh": 150, "dir": 81.0, "hold": 86.0}, {"n": 40, "miss": 8.0}), B) == [])
check("alerts: too few checks to email about (temps under 50, current under 100, wind under 30)",
      A.alerts(summ({"n": 49, "miss": 3.0}, {"n": 99, "nh": 150, "dir": 50.0, "hold": 86.0}, {"n": 29, "miss": 20.0}), B) == [])
check("alerts: a log that stopped saving (over 24 hours) emails; 23 hours doesn't",
      len(A.alerts(summ(last_h=25), B)) == 1 and A.alerts(summ(last_h=23), B) == [])
check("alerts: no runs at all emails", len(A.alerts(summ(runs=0), B)) == 1)
with tempfile.TemporaryDirectory() as d:
    ok = [A.should_email(d, ["x"], "2026-12-20"), A.should_email(d, ["x"], "2026-12-20"), A.should_email(d, [], "2026-12-21"), A.should_email(d, ["y"], "2026-12-21")]
    check("alerts: at most one email a day while something is wrong", ok == [True, False, False, True], ok)

# ---------- 5. the log files: one a month, oldest first, a torn line skipped ----------
with tempfile.TemporaryDirectory() as d:
    r1, r2 = rec(A.hrs("2026-12-31T23:41Z")), rec(A.hrs("2027-01-01T02:41Z"))
    for r in (r2, r1): A.append({k: v for k, v in r.items() if k != "_h"}, d)
    with open(Path(d) / "log" / "2027-01.jsonl", "a") as f: f.write('{"v":1,"at":"2027-01-01T05:4')
    files = sorted(p.name for p in (Path(d) / "log").iterdir())
    got = [r["at"] for r in A.load(d)]
    check("log: a file per month", files == ["2026-12.jsonl", "2027-01.jsonl"], files)
    check("log: read back oldest first, and a run cut off mid-write is skipped", got == ["2026-12-31T23:41Z", "2027-01-01T02:41Z"], got)
    check("log: reading from a time on skips older runs and older month files", [r["at"] for r in A.load(d, since_h=A.hrs("2027-01-01T00:00Z"))] == ["2027-01-01T02:41Z"])

# ---------- 6. the whole summary on ten made-up days: errors known in advance ----------
recs, H0 = [], int(B) - 240
for i in range(81):   # every 3 hours for 10 days
    H = H0 + 3 * i
    o = obs_list({n0: [-5, 9], m0: [-5, 9]})
    recs.append(rec(H, temp=[["A", 60.4, 60.0, iso(H - .5)]], loo=(0.4, 1.0), app_built=iso(H - H % 24),
                    cur=cur(H, H - 1, H - 1, o, {str(L): [[-5, 9] * 3 if k in (n0, m0) else None for k in range(len(A.SPOTS[1]))] for L in A.LEADS_C}),
                    wind=wind({str(L): H + L for L in A.LEADS_W}, {str(L): [[12.0, 300, 4.5], None] for L in A.LEADS_W},
                              [[10.0, 300, iso(H - .2), 4.0, iso(H - .2)], [None, None, None, None, None]])))
S = A.summarize(recs, H0 + 240)
w7, w30 = S["w"]["7"], S["w"]["30"]
check("summary: temps typically 0.40°F off over 7 days", w7["temp"]["miss"] == 0.4 and w7["temp"]["bias"] == 0.4 and w7["temp"]["n"] >= 50, w7["temp"])
check("summary: current right way 100% at every lead, and held too (nothing moved)", all(w7["cur"]["all"][str(L)]["dir"] == 100.0 for L in (3, 24, 48)) and w7["cur"]["all"]["24"]["rms"] == 0.0)
check("summary: wind 2 kn high, seas 0.5 ft high", w7["wind"]["buoy"]["24"]["miss"] == 2.0 and w7["wind"]["buoy"]["24"]["bias"] == 2.0 and w7["seas"]["24"]["miss"] == 0.5, w7["wind"])
check("summary: the app's percentages (temps within 1°F, wind within 5 kn, seas within 1 ft) and the limits behind them",
      w7["temp"]["in"] == 100.0 and w7["wind"]["buoy"]["24"]["in"] == 100.0 and w7["seas"]["24"]["in"] == 100.0 and S["tol"] == {"temp": 1.0, "wind": 5.0, "seas": 1.0, "dir": 45},
      (w7["temp"], S.get("tol")))
check("summary: the 30-day window holds the 7-day one", w30["temp"]["n"] > w7["temp"]["n"] and w30["cur"]["all"]["24"]["m"] > w7["cur"]["all"]["24"]["m"])
check("summary: the hidden-buoy test counted once per build", w7["loo"]["n"] == 8 and w7["loo"]["typ"] == 0.4 and w7["loo"]["worst"] == 1.0, w7["loo"])
check("summary: a daily line per Pacific day", len(S["days"]) >= 9 and all(set(r) >= {"d", "t", "c", "w"} for r in S["days"][1:-1]), S["days"][:2])
check("summary: nothing to email, and the summary is plain JSON", S["alerts"] == [] and json.loads(json.dumps(S))["runs"] == 81)
check("summary: no blend-only charts, no blend scores", "tempBlend" not in w7 and "looBlend" not in w7, list(w7))
# blend-only charts (SFC_BLEND_FALLBACK, review of Dec 13): marked src "blend", scored on their own, kept out of the headline score,
# the hidden-buoy test, the daily trend and the emails. Here every other day's runs are blend charts reading 2.4 °F off.
mix = []
for r in recs:
    if int((r["_h"] - H0) // 24) % 2: r = dict(r, src="blend", temp=[["A", 62.4, 60.0, r["temp"][0][3]]], loo=1.3, looMax=2.0, built={"app": "blend-" + r["built"]["app"]})
    mix.append(r)
Sm = A.summarize(mix, H0 + 240); m7 = Sm["w"]["7"]
check("summary, blend runs: the headline temp score is the normal charts' alone (0.40°F, all within 1°F)", m7["temp"]["miss"] == 0.4 and m7["temp"]["in"] == 100.0 and m7["temp"]["n"] < w7["temp"]["n"], m7["temp"])
check("summary, blend runs: scored on their own (2.40°F, none within 1°F)", m7.get("tempBlend", {}).get("miss") == 2.4 and m7["tempBlend"]["in"] == 0.0 and m7["tempBlend"]["n"] + m7["temp"]["n"] == w7["temp"]["n"], m7.get("tempBlend"))
check("summary, blend runs: the hidden-buoy test too", m7["loo"]["typ"] == 0.4 and m7.get("looBlend", {}).get("typ") == 1.3, (m7["loo"], m7.get("looBlend")))
check("summary, blend runs: the daily trend and the emails see the normal charts only", all(r.get("t") in (None, 0.4) for r in Sm["days"]) and Sm["alerts"] == [], (Sm["days"][:3], Sm["alerts"]))
check("collect: the probe saves src 'blend' from the app's stats", "if (S && S.src === 'blend') rec.src = 'blend';" in A.PROBE)
with tempfile.TemporaryDirectory() as d:
    for r in recs: A.append({k: v for k, v in r.items() if k != "_h"}, d)
    rc = A.main(["x", "score", d, "--now", iso(H0 + 240)])
    out = json.loads((Path(d) / "summary.json").read_text())
    check("score command: writes summary.json and exits 0 when all is well", rc == 0 and out["runs"] == 81 and out["w"]["7"]["temp"]["miss"] == 0.4, rc)
    bad = [dict(r, temp=[["A", 62.0, 60.0, r["temp"][0][3]]]) for r in recs]
    with tempfile.TemporaryDirectory() as d2:
        for r in bad: A.append({k: v for k, v in r.items() if k != "_h"}, d2)
        rcs = [A.main(["x", "score", d2, "--now", iso(H0 + 240)]), A.main(["x", "score", d2, "--now", iso(H0 + 240.5)])]
        check("score command: a slipped measure exits 3 (the workflow emails), once that day", rcs == [3, 0], rcs)

# ---------- 7. the collector, on a local copy of the app with made-up data ----------
def b64i8(vals): return "i8:" + base64.b64encode(bytes((v + 256) % 256 for v in vals)).decode()
def grid_near(g, spots, r=3):
    on = set()
    for z, gk, la, lo in spots:
        i, j = round((lo - g["lon0"]) / g["dlon"]), round((la - g["lat0"]) / g["dlat"])
        for dj in range(-r, r + 1):
            for di in range(-r, r + 1):
                if 0 <= i + di < g["nx"] and 0 <= j + dj < g["ny"]: on.add((j + dj) * g["nx"] + i + di)
    return on

def made_up_site(d, now_h):
    root = Path(d)
    for p in WEB.iterdir():
        if p.name != "data": os.symlink(p, root / p.name)
    (root / "data").mkdir()
    for p in (WEB / "data").iterdir():
        if p.name in ("app.json", "mpa.json", "spots.json", "places.json", "blocks.json", "structure.json", "grounds.json", "rock.json", "usgs.json", "bottom.json"): os.symlink(p, root / "data" / p.name)
    t = lambda h: iso(h)
    st = [{"id": "46225", "name": "Torrey Pines Outer", "lat": 32.933, "lon": -117.391, "waterF": 61.2, "waterT": t(now_h - .5), "waveFt": 3.1, "waveS": 12, "waveT": t(now_h - .5)},
          {"id": "46025", "name": "Santa Monica Basin", "lat": 33.765, "lon": -119.077, "waterF": 60.1, "waterT": t(now_h - .6), "windKn": 9.7, "windDir": 300, "windT": t(now_h - .6)}]
    (root / "data" / "now.json").write_text(json.dumps({"v": 1, "built": t(now_h - .3), "source": "test", "qc": {}, "stations": st}))
    g2 = {"name": "2 km", "lat0": 32.4076, "lon0": -118.69979, "dlat": 0.01798, "dlon": 0.0208218, "nx": 80, "ny": 68}
    g6 = {"name": "6 km", "lat0": 30.30394, "lon0": -120.615395, "dlat": 0.05394, "dlon": 0.0624653, "nx": 78, "ny": 79}
    on2 = grid_near(g2, [s for s in A.SPOTS[1] if s[1] == "2"]); ne = int(now_h) - 2
    def cgrid(g, on, u, v):
        n = g["nx"] * g["ny"]; U = [u if k in on else -128 for k in range(n)]; V = [v if k in on else -128 for k in range(n)]
        return {**g, "nu": b64i8(U), "nv": b64i8(V), "du": b64i8(U), "dv": b64i8(V), "nowEnd": t(ne), "nowHours": 3, "dayStart": t(ne - 24), "dayEnd": t(ne),
                "dayHours": 25, "cellsNow": len(on), "cellsDay": len(on), "qc": {}, "src": "test"}
    (root / "data" / "currents.json").write_text(json.dumps({"v": 1, "built": t(now_h - .3), "uphill": 330, "source": "test",
        "grids": [cgrid(g2, on2, 9, -4), cgrid(g6, set(range(g6["nx"] * g6["ny"])), -11, 6)]}))
    def fgrid(g, on, u, v):
        P = []
        for k in range(g["nx"] * g["ny"]):
            c = [0] * 26
            if k in on: c[0], c[13] = u, v
            else: c[0] = -128
            P += c
        return {**g, "p": base64.b64encode(bytes((x + 256) % 256 for x in P)).decode(), "cells": len(on), "t0h": ne}
    (root / "data" / "curfc.json").write_text(json.dumps({"v": 1, "built": t(now_h - .3), "t0": t(ne), "t0h": ne, "hours": 72, "per": [12.42, 12.0, 12.66, 23.93, 25.82],
        "tauB": 30, "tauF": 6, "uphill": 330.0, "leads": [3, 6, 12, 24, 36, 48, 72], "box": [32.4, 33.62, -118.7, -117.05], "scoreDays": 14,
        "score": {z: {"24": {"dir": 88.0, "hold": 86.0, "rms": 10.0, "holdRms": 12.0, "n": 900, "nh": 900}} for z in ("near", "mid", "outer")},
        "grids": [fgrid(g2, on2, 12, -7), fgrid(g6, set(range(g6["nx"] * g6["ny"])), -20, 15)], "src": "test"}))
    ch = lambda v: chr(35 + v + (1 if 35 + v >= 92 else 0))   # the wind file's one-character steps (app.js WCH)
    n = 45 * 39; T0 = int(now_h) - int(now_h) % 3 - 3; F = list(range(T0, T0 + 63, 3))
    field = lambda v: [ch(v) * n for _ in F]
    (root / "data" / "wind.json").write_text(json.dumps({"built": t(now_h - .3), "src": "test", "lat0": 29.875, "lon0": -120.75, "res": 0.125, "nx": 45, "ny": 39,
        "t": [dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:00:00+00:00") for h in F],
        "s": field(12), "g": field(15), "d": field(75), "w": field(9), "r": field(0), "x": field(0), "p": field(24), "q": field(70)}))
    return root

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
def serve(d):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Quiet, directory=str(d)))
    threading.Thread(target=srv.serve_forever, daemon=True).start(); return srv, f"http://127.0.0.1:{port}/"

app = json.loads((WEB / "data" / "app.json").read_text())
def chart(lat, lon):   # tools/audit_live.py's own sampler of the map: an independent reading
    g = app["grid"]; kind, b64 = (app.get("temp15") or app["temp"]).split(":", 1); raw = base64.b64decode(b64)
    F0, STEP = (50, 0.15) if kind == "t15" else (55, 0.1); T = [None if v == 255 else F0 + STEP * v for v in raw]
    x, y = (lon - g["lon0"]) / g["res"], (lat - g["lat0"]) / g["res"]; i, j = int(x), int(y); fx, fy = x - i, y - j; s = w = 0.0
    for ii, jj, ww in ((i, j, (1 - fx) * (1 - fy)), (i + 1, j, fx * (1 - fy)), (i, j + 1, (1 - fx) * fy), (i + 1, j + 1, fx * fy)):
        v = T[jj * g["nx"] + ii]
        if v is not None and ww > 0: s += v * ww; w += ww
    return s / w if w > 0 else None

now_h = dt.datetime.now(dt.timezone.utc).timestamp() / 3600
with tempfile.TemporaryDirectory() as d:
    site = made_up_site(d, now_h); srv, base = serve(site)
    try:
        r = A.collect(base, wait_s=30)
        c = r.get("cur") or {}; S1 = A.SPOTS[1]
        check("collect: the run's time, the app's version and each file's build time", r["app"] and r["at"].endswith("Z") and r["built"]["cur"] and r["built"]["fc"] and r["built"]["now"], r.get("built"))
        check("collect: the build's hidden-buoy test", r.get("loo") == app["stats"]["loo"], (r.get("loo"), app["stats"].get("loo")))
        tmap = {x[0]: x for x in r["temp"]}
        check("collect: the map at each buoy matches the daily audit's own sampler (within 0.02°F), with the buoy's reading",
              set(tmap) == {"46225", "46025"} and all(abs(tmap[k][1] - chart(la, lo)) < .02 for k, la, lo in (("46225", 32.933, -117.391), ("46025", 33.765, -119.077)))
              and tmap["46225"][2] == 61.2, tmap)
        want_obs = [[9, -4] if s[1] == "2" else [-11, 6] for s in S1]
        check("collect: the radar's reading at every check spot, from that spot's own grid", c.get("obs") == want_obs, c.get("obs"))
        ok = all(row == ([12, -7] if s[1] == "2" else [-20, 15]) * 3 for L in A.LEADS_C for s, row in zip(S1, c["fc"][str(L)]))
        check("collect: the forecast for the three hours around every lead at every spot", set(c.get("fc", {})) == {str(L) for L in A.LEADS_C} and ok)
        check("collect: hours counted from the run (H) and the radar's newest hour per grid", abs(c["H"] - A.hrs(r["at"])) <= .52 and c["ne"] == {"2 km": int(now_h) - 2, "6 km": int(now_h) - 2}, (c.get("H"), c.get("ne")))
        w = r.get("wind") or {}
        check("collect: the wind and seas forecast at each buoy for each lead (12 kn from 300°, seas 4.5 ft), on the frame nearest it",
              w.get("ids") == ["46225", "46025"] and set(w.get("fc", {})) == {str(L) for L in A.LEADS_W}
              and all(row == [12.0, 300, 4.5] for L in A.LEADS_W for row in w["fc"][str(L)])
              and all(abs(w["fr"][str(L)] - (A.hrs(r["at"]) + L)) <= 1.5 for L in A.LEADS_W), w)
        check("collect: each buoy's newest wind and wave readings",
              w.get("obs") == [[None, None, None, 3.1, iso(now_h - .5)], [9.7, 300, iso(now_h - .6), None, None]], w.get("obs"))
        with tempfile.TemporaryDirectory() as out:
            p = A.append(r, out); back = A.load(out)
            check("collect: the run is one line in this month's file", p.name == r["at"][:7] + ".jsonl" and len(back) == 1 and back[0]["at"] == r["at"])
    finally: srv.shutdown()

# ---------- 8. the page: ⚙️ › 📏 How accurate is Saltwater Dashboard?, one percentage per measure (Kyle, Dec 10: "percentages, not charts") ----------
from playwright.sync_api import sync_playwright
import patient   # waits count the page's own time
def acc_json(since_days, built_days=0, thin=False):
    n = lambda k: 5 if thin else k
    return {"v": 1, "built": iso(now_h - 24 * built_days), "runs": 240, "since": iso(now_h - 24 * since_days), "last": iso(now_h - 24 * built_days),
            "show": A.SHOW_N, "tol": A.TOL, "w": {"30": {"temp": {"n": n(4120), "miss": 0.31, "bias": -0.25, "p90": 0.84, "in": 96.6},
            "cur": {"all": {"3": {"n": n(800), "nh": 800, "dir": 95.2, "hold": 90.1, "rms": 9.1, "holdRms": 10.5},
                            "24": {"n": n(800), "nh": 800, "dir": 88.4, "hold": 86.2, "rms": 14.0, "holdRms": 15.3}}},
            "wind": {"buoy": {"24": {"n": n(300), "miss": 3.9, "bias": 2.5, "nd": n(250), "dir": 13.0, "in": 81.0, "din": 93.0}}},
            "seas": {"24": {"n": n(500), "miss": 0.9, "bias": -0.2, "in": 63.2}}}}}
WHY = "No score shown. The map is tuned to the same buoys we’d check it against, so a score would look better than it should."   # (Kyle, Dec 23, 2026: "Keep it hidden and say why")
def tiles(pg): return pg.evaluate("() => [...document.querySelectorAll('#accBody .accr')].map(r => [r.querySelector('.accp').textContent, r.querySelector('.accn').textContent, r.querySelector('.accs').textContent])")
with tempfile.TemporaryDirectory() as d:
    site = made_up_site(d, now_h); srv, base = serve(site)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(); ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, service_workers="block")
            ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); } catch (e) {}")
            pg = ctx.new_page(); body = {"v": json.dumps(acc_json(40))}
            pg.route("**/data/accuracy.json", lambda route: route.fulfill(status=200, content_type="application/json", body=body["v"]) if body["v"] else route.fulfill(status=404, body="no"))
            pg.goto(base + "index.html#map"); pg.wait_for_function("() => window.sfcT && sfcT.FC && sfcT.D")
            pg.click("#btnLayers"); pg.click("#btnSet"); pg.click("#setAcc"); pg.wait_for_function("() => !document.querySelector('#accCard').hidden && !/Loading/.test(document.querySelector('#accBody').textContent)")
            T, txt = tiles(pg), pg.inner_text("#accBody")
            check("page: opens from ⚙️ Settings and closes Settings", pg.is_hidden("#setCard") and pg.is_visible("#accCard"))
            check("page: one percentage each, rounded, except the water temperature (hidden Dec 15, 2026): current 88%, wind 81%, seas 63%",
                  [t[0] for t in T] == ["—", "88%", "81%", "63%"] and "97" not in txt and "96" not in txt and T[0][2] == WHY and ["Water temperature map" in T[0][1], "Current direction" in T[1][1], "Wind" in T[2][1], "Seas" in T[3][1]] == [True] * 4, T)
            check("page: each says what it counts (within 1°F at the buoys, near shore; right a day ahead; within 5 kn; within 1 ft)",
                  "near shore" in T[0][1] and "right a day ahead" in T[1][2] and "within 5 kn a day ahead" in T[2][2] and "within 1 ft a day ahead" in T[3][2], T)
            check("page: beside the current's score, what guessing that nothing changes scored on the same checks", "86% if you guess nothing changes, on the same checks" in T[1][2], T[1])
            check("page: no tables or charts", pg.locator("#accBody table, #accBody canvas, #accBody svg").count() == 0)
            check("page: says what the scores cover", "last 30 days" in txt and "every 3 hours" in txt, txt[-300:])
            pg.screenshot(path="/tmp/acc_page.png", full_page=False)
            pg.click("#accClose"); check("page: closes", pg.is_hidden("#accCard"))
            body["v"] = json.dumps(acc_json(0.2, thin=True)); pg.evaluate("() => sfcT.accOpen()")
            pg.wait_for_function("() => !/Loading/.test(document.querySelector('#accBody').textContent)"); pg.wait_for_timeout(300); T = tiles(pg)
            pg.screenshot(path="/tmp/acc_young.png")
            check("page: young log -> the current's percentage from the build's 14-day re-run, the others say when their first score comes",
                  [t[0] for t in T] == ["—", "88%", "—", "—"] and "re-run" in T[1][2] and "about a day" in T[2][2], T)
            check("page: young log -> nothing changes comes from the same re-run", "86% if you guess nothing changes, on the same checks" in T[1][2], T[1])
            pg.click("#accClose")
            body["v"] = json.dumps(acc_json(40, built_days=3)); pg.evaluate("() => sfcT.accOpen()")
            pg.wait_for_function("() => !/Loading/.test(document.querySelector('#accBody').textContent)"); pg.wait_for_timeout(300)
            pg.evaluate("document.querySelectorAll('#accBody .ic-alert').forEach(i => { if (!i.textContent) i.textContent = '⚠️'; })")   # (Dec 13 evening: the warning sign is the app's icon; read back as the sign)
            check("page: stale log -> warns, still shows its percentages", "⚠️ These scores are from" in pg.inner_text("#accBody") and tiles(pg)[2][0] == "81%" and tiles(pg)[0][0] == "—")
            pg.click("#accClose")
            for nm, cut in (("missing", {"hold": None}), ("from other checks", {"nh": 640})):
                j = acc_json(40); j["w"]["30"]["cur"]["all"]["24"].update(cut); body["v"] = json.dumps(j); pg.evaluate("() => sfcT.accOpen()"); pg.wait_for_timeout(500)
                check(f"page: nothing changes {nm} -> the line is left out, the current's score stays", tiles(pg)[1][0] == "88%" and "nothing changes" not in tiles(pg)[1][2], tiles(pg)[1])
                pg.click("#accClose")
            body["v"] = json.dumps(acc_json(40, built_days=3)); pg.evaluate("() => sfcT.accOpen()"); pg.wait_for_timeout(500); pg.click("#accClose")
            body["v"] = None; pg.evaluate("() => sfcT.accOpen()"); pg.wait_for_timeout(500)
            check("page: once loaded, a later failed fetch keeps showing the last percentages", tiles(pg)[2][0] == "81%" and tiles(pg)[0][0] == "—")
            pg2 = ctx.new_page(); pg2.route("**/data/accuracy.json", lambda route: route.fulfill(status=404, body="no"))
            pg2.goto(base + "index.html#map"); pg2.wait_for_function("() => window.sfcT && sfcT.FC && sfcT.D")
            pg2.evaluate("() => sfcT.accOpen()"); pg2.wait_for_function("() => !/Loading/.test(document.querySelector('#accBody').textContent)")
            T, t2 = tiles(pg2), pg2.inner_text("#accBody")
            check("page: no log file -> says so; the current's built-in percentage still shows", "isn’t available right now" in t2 and T[1][0] == "88%" and T[0][0] == "—", (t2[:200], T))
            ctx.set_offline(True); pg2.evaluate("() => sfcT.accOpen()"); pg2.wait_for_function("() => !/Loading/.test(document.querySelector('#accBody').textContent)")
            check("page: offline with no saved copy -> says so", "You’re offline" in pg2.inner_text("#accBody"), pg2.inner_text("#accBody")[:200])
            ctx.set_offline(False); b.close()
    finally: srv.shutdown()

sw = (WEB / "sw.js").read_text()
check("offline: the service worker keeps a saved copy of data/accuracy.json like the other data files", re.search(r"\|accuracy[|a-z]*\)\\\.json\$/", sw) is not None)

print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED: " + "; ".join(fails)); sys.exit(1)
