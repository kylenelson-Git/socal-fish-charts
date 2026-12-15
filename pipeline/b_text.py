"""Headline, lede, data-check table and method text for the chart, built only from this run's numbers.
Reads site/data.json, b_model.json, b_bestF.npy, b_cntS.npy, base layers, in/m_buoy.csv and (if present) b_chl.pkl.
Writes b_headline.json (h1, buoyEnd, lede, checks, method) and text_facts.json (the numbers behind the text)."""
import json, math, os, pickle, datetime as dt
import numpy as np, pandas as pd
from big_cfg import *

D = {r["k"]: r["v"] for r in json.loads(open("site/data.json").read())}
rep = json.load(open("b_model.json")); st = D["stats"]
CH = pickle.load(open("b_chl.pkl", "rb")) if os.path.exists("b_chl.pkl") else None
# which gap-free blend this run actually used (fetch.py falls back from NASA's MUR to NOAA's Geo-Polar, then Europe's OSTIA)
try: _blend = json.load(open("fetch_report.json")).get("m_mur", {}).get("url", "")
except (OSError, ValueError): _blend = ""
BLEND, BLEND_SHORT, BLEND_KM = (("NOAA Geo-Polar Blended, 5 km grid, gap-free (backup: NASA’s MUR didn’t download)", "NOAA’s Geo-Polar blend, the backup when MUR is down", "5 km")
                                if "BLENDED" in _blend else
                                ("Met Office OSTIA via E.U. Copernicus Marine, 5 km grid, gap-free (backup: NOAA’s servers were down)", "the Met Office’s OSTIA from Copernicus, the backup when NOAA is down", "5 km")
                                if "Copernicus" in _blend else
                                ("NASA JPL MUR, 1 km grid, gap-free, 1 AM PST each day", "NASA JPL MUR, like Terrafin’s backup chart", "1 km"))
best = np.load("b_bestF.npy"); sea = np.load("b_sea.npy"); dmain = np.load("b_dmain.npy"); ds = np.load("b_ds.npy")
cntS = np.load("b_cntS.npy")
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
lab = lambda s: f"{MON[int(s[5:7]) - 1]} {int(s[8:10])}"
rng = lambda a, b: lab(a) + "–" + (str(int(b[8:10])) if a[5:7] == b[5:7] else lab(b))
dm_ = lambda d, m: d + m / 60
PST = dt.timezone(dt.timedelta(hours=-8))
def pst(iso):                      # "2026-12-04T22:00Z" -> "Fri Dec 4, 2 PM PST"
    t = dt.datetime.strptime(iso[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc).astimezone(PST)
    h = t.hour % 12 or 12; ap = "AM" if t.hour < 12 else "PM"
    return f"{DOW[t.weekday()]} {MON[t.month - 1]} {t.day}, {h}{'' if t.minute == 0 else f':{t.minute:02d}'} {ap} PST", t
def at(la, lo):
    y = (la - LAT0) / RES; x = (lo - LON0) / RES; i, j = int(y), int(x); fy, fx = y - i, x - j
    v = np.array([best[i, j], best[i, j + 1], best[i + 1, j], best[i + 1, j + 1]]); w = np.array([(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy])
    m = ~np.isnan(v) & sea[[i, i, i + 1, i + 1], [j, j + 1, j, j + 1]]
    return float((v[m] * w[m]).sum() / w[m].sum()) if m.any() else float("nan")
def nm_between(a, b): return math.hypot((a[0] - b[0]) * KY, (a[1] - b[1]) * KX) / 1.852
def compass(a, b):
    deg = (math.degrees(math.atan2((b[1] - a[1]) * KX, (b[0] - a[0]) * KY)) + 360) % 360
    return ["north", "NNE", "NE", "ENE", "east", "ESE", "SE", "SSE", "south", "SSW", "SW", "WSW", "west", "WNW", "NW", "NNW"][int((deg + 11.25) // 22.5) % 16]
def dmstr(la, lo): return f"{int(la)}°{(la - int(la)) * 60:04.1f}′N {int(-lo)}°{(-lo - int(-lo)) * 60:04.1f}′W"
f1 = lambda v: f"{v:.1f}"

# ---------- named spots ----------
SP = {"Box Canyon": (33.2795, -117.5747), "the 182": (dm_(32, 41.25), -dm_(117, 42.30)), "the 43": (dm_(32, 39.30), -dm_(117, 58.30)),
      "9 Mile N": (dm_(32, 39.00), -dm_(117, 26.70)), "9 Mile S": (dm_(32, 32.50), -dm_(117, 20.80)), "Avalon Bank": (dm_(33, 24.50), -dm_(118, 13.30)),
      "the 152": (dm_(33, 15.70), -dm_(118, 11.06)), "14 Mile Bank": (dm_(33, 23.92), -dm_(118, 0.20)), "the 209": (dm_(33, 5.62), -dm_(117, 52.28)),
      "the 181": (dm_(32, 54.40), -dm_(117, 53.00)), "the 289": (dm_(32, 56.25), -dm_(118, 5.75)), "the 267": (dm_(33, 17.50), -dm_(117, 49.00))}
SV = {k: at(*v) for k, v in SP.items()}
inner = np.array([v for v in SV.values() if not np.isnan(v)]); X = float(np.median(inner)); lo_i, hi_i = float(inner.min()), float(inner.max())
TANNER = (dm_(32, 42.35), -dm_(119, 8.01)); CORTES = (dm_(32, 28.68), -dm_(119, 12.90))
near_tc = sea & ((np.hypot((LAT - TANNER[0]) * KY, (LON - TANNER[1]) * KX) < 8 * 1.852) | (np.hypot((LAT - CORTES[0]) * KY, (LON - CORTES[1]) * KX) < 8 * 1.852))
tc = best[near_tc]; tc_lo, tc_hi, tc_mean = float(np.percentile(tc, 5)), float(np.percentile(tc, 95)), float(tc.mean())
INSIDE = float(best[sea & (dmain < 2.78)].mean())
buoyEnd, tEnd = pst(rep["best"]["buoyEnd"])
short_end = buoyEnd.replace(" PST", "")

# ---------- buoy trends and history checks ----------
bu = pd.read_csv("in/m_buoy.csv", skiprows=[1], low_memory=False)
bu["t"] = pd.to_datetime(bu.time).dt.tz_localize(None); bu["f"] = F(pd.to_numeric(bu.WTMP, errors="coerce")); bu["station"] = bu.station.astype(str)
used = rep["buoys"]; tlast = bu.t.max()
NAME = {"46285": "Dana Point", "46277": "Green Beach", "46275": "Camp Pendleton", "46224": "Oceanside Offshore", "46274": "Leucadia", "46266": "Del Mar",
        "46225": "Torrey Pines Outer", "46254": "Scripps", "46253": "San Pedro South", "46222": "San Pedro", "46256": "Long Beach Channel",
        "46086": "San Clemente Basin", "46047": "Tanner Bank", "46232": "Point Loma South", "46258": "Mission Bay West", "LJPC1": "La Jolla pier",
        "SDBC1": "San Diego Bay", "LJAC1": "La Jolla tide gauge"}
nm_of = lambda s: NAME.get(s) or str(bu[bu.station == s].station_name.iloc[0]).split(",")[0].title()
def wmean(g, a, b):
    m = (g.t >= a) & (g.t < b); return float(g.f[m].mean()) if m.any() else np.nan
trend = {}
for s in used:
    g = bu[(bu.station == s) & bu.f.notna()]
    now_ = wmean(g, tlast - pd.Timedelta(hours=24), tlast + pd.Timedelta(minutes=1)); then = wmean(g, tlast - pd.Timedelta(hours=96), tlast - pd.Timedelta(hours=72))
    if not np.isnan(now_) and not np.isnan(then): trend[s] = now_ - then
def phrase(ds_):
    if not ds_: return None
    lo, hi = min(ds_), max(ds_)
    if lo >= -0.3 and hi <= 0.3: return "held steady (within 0.3°F)"
    if hi <= 0.3: return "cooled " + (f"{-hi:.1f}–{-lo:.1f}°F" if -hi >= 0.15 else f"up to {-lo:.1f}°F")
    if lo >= -0.3: return "warmed " + (f"{lo:.1f}–{hi:.1f}°F" if lo >= 0.15 else f"up to {hi:.1f}°F")
    return f"moved between {lo:+.1f} and {hi:+.1f}°F"
beach = [v for s, v in trend.items() if used[s]["dmain_km"] < 5]; off = [v for s, v in trend.items() if used[s]["dmain_km"] >= 5]
hist_gap, hist_flat, hist_jump, hist_spike = [], [], [], 0
for s in used:
    g = bu[(bu.station == s) & bu.f.notna()].sort_values("t")
    if len(g) < 5: continue
    gaps = g.t.diff().dt.total_seconds().div(3600)
    if gaps.max() > 3: hist_gap.append((nm_of(s), float(gaps.max())))
    x = g.f.values; t = g.t.values
    hist_spike += sum(1 for i in range(1, len(x) - 1) if abs(x[i] - x[i - 1]) > 0.9 and abs(x[i] - x[i + 1]) > 0.9 and (x[i] - x[i - 1]) * (x[i] - x[i + 1]) > 0)
    run0 = 0; best_run = (0, None, None)
    for i in range(1, len(x)):
        if x[i] != x[run0]:
            run0 = i
        else:
            h = (t[i] - t[run0]) / np.timedelta64(1, "h")
            if h > best_run[0]: best_run = (h, t[run0], t[i])
    if best_run[0] >= 24: hist_flat.append((nm_of(s), best_run[0]))
    hs = pd.Series(x, index=pd.to_datetime(t)).resample("1h").mean().dropna()
    if len(hs) > 4:
        dif = (hs - hs.shift(3)).abs()
        if dif.max() >= 2.0: hist_jump.append((nm_of(s), float(dif.max()), dif.idxmax()))
first_t = pd.Timestamp(bu.t.min()); last_t = pd.Timestamp(tlast)
hist = []
hist.append("No gap over 3 hours" if not hist_gap else "Gaps: " + ", ".join(f"{n} {h:.0f} h" for n, h in hist_gap))
hist.append(f"{hist_spike} one-reading spikes dropped" if hist_spike else "No spikes")
if hist_flat: hist.append("Held one reading for a day or more (plausible at their 0.1°C resolution, so kept): " + ", ".join(f"{n} {h:.0f} h" for n, h in hist_flat))
if hist_jump: hist.append("Moved 2°F+ within 3 hours: " + ", ".join(f"{n} {d:.1f}°F around {pst(i.strftime('%Y-%m-%dT%H:%M'))[0].replace(' PST', '')}" for n, d, i in hist_jump))
left = []
for s, g in bu.groupby("station"):
    if s in used: continue
    gg = g[g.f.notna()]
    if not s.isdigit(): why = "shore station, not open water" if len(gg) else "no water temperature this week"
    elif not len(gg): why = "no water temperature this week"
    elif pd.Timestamp(gg.t.max()) < last_t - pd.Timedelta(hours=24): why = f"no water temperature since {pst(pd.Timestamp(gg.t.max()).strftime('%Y-%m-%dT%H:%M'))[0]}"
    else: why = "on the chart’s edge or over land on this grid"
    left.append(f"{nm_of(s)} ({s}): {why}")

# ---------- breaks ----------
repS = st["repS"]; rpt = (cntS >= repS) & sea & (ds > 0.6); nrpt = int(rpt.sum())
west = float((rpt & (LON < -118.9)).sum() / max(1, nrpt)); coast = float((rpt & (dmain < 18.5)).sum() / max(1, nrpt))
E = D.get("edge")
anchors = {"San Clemente Island": (32.90, -118.50), "Catalina": (33.39, -118.43), "Dana Point Harbor": (33.4578, -117.6925), "Point Loma": (32.672, -117.241),
           "Santa Barbara Island": (33.476, -119.035), "Tanner Bank": TANNER, "Oceanside Harbor": (33.206, -117.4045)}
edge_txt = ""
if E:
    a = min(anchors, key=lambda k: nm_between(anchors[k], (E["lat"], E["lon"]))); dist = nm_between(anchors[a], (E["lat"], E["lon"]))
    edge_txt = (f"The break that repeats most sits near {dmstr(E['lat'], E['lon'])}, about {dist:.0f} nm {compass(anchors[a], (E['lat'], E['lon']))} of {a}, "
                f"on {E['days']} of the last {E['of']} sharp maps.")

# ---------- text ----------
w = rep["W"]; wt = rep["wtest"][str(w)]; mur = rep["mur"]; sh = rep["sharp"]; px = rep["sharp_px"]; full_px = max(px.values(), default=0) or 1
days = D["days"]; sdays = D["sdays"]; nb = st["nbuoy"]
BLEND_ONLY = bool(rep["best"].get("blendOnly"))   # no sharp map this build (SFC_BLEND_FALLBACK)
MIX = {0.0: f"the {BLEND_KM} satellite blend alone (no sharp map this build)", 1.0: "NOAA’s sharp 2 km map alone", 0.75: f"NOAA’s sharp 2 km map (3 parts) mixed with the {BLEND_KM} satellite blend (1 part)",
       0.5: f"NOAA’s sharp 2 km map and the {BLEND_KM} satellite blend, half and half", 0.25: f"the {BLEND_KM} satellite blend (3 parts) mixed with NOAA’s sharp 2 km map (1 part)"}[w]
cooler_west = tc_mean < X - 1.5
h1 = f"Coronados to Catalina: about {X:.0f}°F on the inner banks" + (f", {tc_lo:.0f}–{tc_hi:.0f}°F out at Tanner and Cortes" if cooler_west else "")
if BLEND_ONLY: h1 += " (NASA’s blend: no sharp map today)"   # the review: a blend chart's headline says so too (old cached apps show it as well)
span = lambda a, b: f1(min(a, b)) if f1(a) == f1(b) else f"{f1(min(a, b))}–{f1(max(a, b))}"   # "71.9", not "71.9–71.9"
spot_bits = [f"Box Canyon reads {f1(SV['Box Canyon'])}°F", f"the 182 {f1(SV['the 182'])}°F", f"the 43 {f1(SV['the 43'])}°F",
             f"9 Mile Bank {span(SV['9 Mile N'], SV['9 Mile S'])}°F", f"Avalon Bank {f1(SV['Avalon Bank'])}°F"]
lede = (("NOAA’s sharp satellite map didn’t download, so this chart is NASA’s smoother gap-free blend, with no temperature breaks. " if BLEND_ONLY else "")
        + f"Tuned to {nb} buoys through {short_end}: from the Coronados to Catalina the water is about <strong>{X:.0f}°F</strong> "
        f"({span(lo_i, hi_i)}°F across the inner banks). " + ", ".join(spot_bits[:-1]) + " and " + spot_bits[-1]
        + f"; inside 1.5 nm of the mainland beach it averages {f1(INSIDE)}°F. ")
tparts = [p for p in ((f"the offshore buoys {phrase(off)}" if off else None), (f"the beach buoys {phrase(beach)}" if beach else None)) if p]
if tparts: lede += "Over the past 3 days " + " and ".join(tparts) + ". "
if cooler_west: lede += f"The coolest water is out west: <strong>{tc_lo:.0f}–{tc_hi:.0f}°F around Tanner and Cortes Banks</strong>. "
if edge_txt and not BLEND_ONLY: lede += edge_txt + " "   # (it counts sharp maps: none in a blend build)
if CH: lede += CH["clede"]
cloudiest = sorted(px, key=lambda d: px[d])[:2]
dropped = sum(rep["speckle"].values()); cold = sum(rep["cloud_edge"].values()) + sum(rep["cold_vs_blend"].values())
hard = max(rep["looBy"], key=rep["looBy"].get) if rep["looBy"] else None
# The misses below are root-mean-square (big_model.py), which counts big misses extra: not the median the accuracy log calls a
# "typical miss" (tools/accuracy_log.py), so they're named for what they are (Dec 15 review).
best_row = (f"{wt['loo']:.2f}°F root-mean-square miss across all buoys (an average that counts big misses extra), {wt['looMax']:.1f}°F worst."
            + (f" Hardest to predict: {nm_of(hard)} ({rep['looBy'][hard]:.2f}°F root-mean-square)." if hard else "")
            + f" A day-old map misses the next day’s buoys by {wt['nextDay']:.1f}°F")
if rep["best"].get("blendDay") and rep["best"]["fromSharp"] and rep["best"]["blendDay"] != rep["best"]["fromSharp"]:
    best_row += f". The blend for {lab(rep['best']['fromSharp'])} wasn’t posted yet, so the {lab(rep['best']['blendDay'])} blend fills the gaps"
checks = [
  ["Best guess now", buoyEnd.split(",")[0], f"{MIX}, tuned to the past 24 hours of {nb} buoys",
   f"Hide each buoy and predict it from the others, on all {len(days) if BLEND_ONLY else len(sdays)} days ({wt['n']} checks); mix chosen by this test", best_row],
  ["Sharp satellite", "—", "NOAA ACSPO daily map, 2 km", "—", "Not in this build: it didn’t download and the last good copy is over 72 hours old, so the chart is the blend tuned to the buoys"]
  if BLEND_ONLY else
  ["Sharp satellite", rng(sdays[0], sdays[-1]), "NOAA ACSPO daily map, 2 km, several satellites, day and night passes",
   "NOAA quality flag; each pixel vs its neighbors; cold outliers at cloud edges; buoys’ daily averages",
   f"Kept only NOAA’s top quality flag. Dropped {dropped} speckles and {cold} pixels that read 1.5°F+ under the blend at cloud edges (or 2.5°F+ anywhere). "
   f"Compared with the clearest day, cloud hid " + " and ".join(f"{100 - round(100 * px[d] / full_px)}% of {lab(d)}" for d in cloudiest)
   + f". vs buoys: {sh['rms']:.2f}°F root-mean-square miss, {abs(sh['mean']):.1f}°F {'cool' if sh['mean'] < 0 else 'warm'} on average, {sh['max']:.1f}°F worst"],
  ["Satellite blend", rng(days[0], days[-1]), BLEND, f"{mur['n']} checks: buoys × {len(days)} days",
   f"{mur['rms']:.2f}°F root-mean-square miss, {abs(mur['mean']):.1f}°F {'cool' if mur['mean'] < 0 else 'warm'} on average, {mur['max']:.1f}°F worst"],
  (["Chlorophyll", CH["cstats"]["range"], CH["cstats"]["what"], CH["cstats"]["check"], CH["cstats"]["result"]] if CH else
   ["Chlorophyll", "—", "Copernicus Sentinel-3A and 3B OLCI chlorophyll", "—", "Not updated this run: NOAA’s chlorophyll files didn’t download, so the layer is off"]),
  ["Buoy history", f"{lab(first_t.strftime('%Y-%m-%d'))}–{lab(last_t.strftime('%Y-%m-%d'))}", f"NOAA NDBC and Scripps CDIP, {nb} buoys on this chart",
   "Gaps, spikes, stuck readings, sudden jumps", ". ".join(hist)],
  ["Left out", "—", "Stations that report water temperature here", "Recent readings; open water or not", ". ".join(left) if left else "None this run"],
  ["Swings near the beach", "Past 24 hours", "Range of 2-hour averages at each buoy", f"All {nb} buoys",
   ", ".join(f"{nm_of(s)} {v:.1f}°F" for s, v in sorted(rep["swing"].items(), key=lambda kv: -kv[1])[:4]) + ". So the chart uses 24-hour averages"],
  ["Temperature breaks", "—", "Fastest change, 0.22°F+ per nm, lightly smoothed", "—", "Not drawn this build: the blend alone misses most of the breaks the sharp map shows"]
  if BLEND_ONLY else
  ["Temperature breaks", rng(sdays[0], sdays[-1]), "Fastest change, 0.22°F+ per nm, lightly smoothed", f"Which ones repeat on {repS}+ sharp maps",
   (f"{round(100 * west)}% of the repeat-break area lies west of 118°54′W and {round(100 * coast)}% within 10 nm of the mainland" if nrpt else "No break repeated across the sharp maps")],
  ["Depth lines", "—", "NOAA ETOPO 2022 (15 arc-second, about 450 m) plus detailed NOAA samples at Box Canyon, 14 Mile Bank, the 277 and the Coronados", "Grid depth at the named fathom spots",
   "Fine on slopes and banks, but too coarse for narrow peaks: at the 182 the grid reads 539 m where the peak is 333 m. The spot list shows each spot’s named depth"],
  ["Coastline", "—", "NOAA ETOPO 2022 zero-depth line, USGS shoreline from Laguna to Del Mar, Coronado Islands from detailed NOAA samples", "Island areas vs published figures",
   "Catalina, San Clemente and San Nicolas drawn 8–15% too big; Santa Barbara Island about twice its size; good enough to steer by eye, not to navigate"]]
mixw = {0.0: "the blend alone", 1.0: "using the sharp map alone", 0.75: "mixing them 3 to 1", 0.5: "mixing the two half and half", 0.25: "mixing them 1 to 3"}[w]
method = (f"<p><strong>This chart</strong> is the gap-free blend ({BLEND_SHORT}) tuned to the buoys: NOAA’s sharp 2 km map didn’t download and its "
          f"last good copy is over 72 hours old. Over {rng(days[0], days[-1])} the blend alone missed the buoys’ daily averages by {mur['rms']:.2f}°F root-mean-square (an average that counts big misses extra); "
          f"tuned to the buoys, {wt['loo']:.2f}°F at buoys it never saw. No temperature breaks are drawn until the sharp map is back.</p>") if BLEND_ONLY else (f"<p><strong>This chart</strong> scores every satellite against buoys before trusting it. Over {rng(days[0], days[-1])} the gap-free blend ({BLEND_SHORT}) "
          f"missed the buoys’ daily averages by {mur['rms']:.2f}°F root-mean-square (an average that counts big misses extra) and kept its breaks soft. NOAA’s sharp 2 km daily map missed by {sh['rms']:.2f}°F, worst at cloud edges, "
          f"but it shows where the warm and cold water sit. The hidden-buoy test favored {mixw}, then tuning to the buoys: {wt['loo']:.2f}°F root-mean-square miss at buoys it never saw. "
          "A nearshore buoy’s reading pulls the water near it, fading over about 6 nm alongshore and 1.5 nm offshore; an offshore buoy’s fades over about 16 nm in any direction. "
          "The chart rebuilds itself every day from NOAA’s newest files.</p>")
h = {"h1": h1, "buoyEnd": buoyEnd, "lede": lede.strip(), "checks": checks, "method": method}
json.dump(h, open("b_headline.json", "w"), indent=1)
facts = {"inner_median": round(X, 2), "inner_range": [round(lo_i, 2), round(hi_i, 2)], "spots": {k: round(v, 2) for k, v in SV.items()},
         "tanner_cortes": [round(tc_lo, 2), round(tc_hi, 2), round(tc_mean, 2)], "inside_1p5nm": round(INSIDE, 2), "trend_3day": {nm_of(s): round(v, 2) for s, v in trend.items()},
         "edge": E, "repeat_cells": nrpt, "west_frac": round(west, 2), "coast_frac": round(coast, 2), "history": hist, "left_out": left, "chl": bool(CH)}
json.dump(facts, open("text_facts.json", "w"), indent=1)
print("H1:", h1); print("LEDE:", h["lede"]); print("CHECKS:"); [print("  -", r[0], "|", r[1], "|", r[4]) for r in checks]
