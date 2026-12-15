#!/usr/bin/env python3
"""The accuracy log (v0.24.0): what SCB showed, saved every 3 hours, and scored once the buoys and radar catch up.

  python3 tools/accuracy_log.py collect BASE OUT   open the app at BASE in a phone-size browser and read what it shows with the
                                                   app's own code (window.sfcT, the test hooks); add one line to OUT/log/YYYY-MM.jsonl
  python3 tools/accuracy_log.py score OUT [--now ISO]
                                                   pair each saved prediction with the measurement that came due and write
                                                   OUT/summary.json (published as the app's data/accuracy.json). Exits 3 when a
                                                   7-day measure slipped past its limit, at most once a day (OUT/state.json):
                                                   the workflow turns that into a failed run, which GitHub emails.

One saved run (a JSON line, "v": 1):
  at, app, built   the run's time (UTC, to the minute), the app's version, and each data file's build time
  loo, looMax      the build's own hidden-buoy test: each buoy left out of the map and guessed from the rest (°F)
  src              "blend" when the chart was built without NOAA's sharp map (SFC_BLEND_FALLBACK: app.json stats.src); absent
                   otherwise. Blend runs are scored on their own ("tempBlend", "looBlend") and kept out of the headline "temp" and
                   "loo", the daily trend and the emails (review, Dec 13, 2026: they were mixed in unmarked)
  temp             [buoy, the map's °F at the buoy, the buoy's newest °F, its time]
  cur              sv: the check-spot list (SPOTS); H: the run's hour (hours since 1970); ne: each radar grid's newest hour;
                   nw: hours in each grid's window (1 to 3, ending at ne; absent on older rows, which assume 3 and score on the fixed 330°T);
                   obs: the radar's newest 3-hour current at each spot, cm/s east and north (null where the app showed none);
                   fc: per lead L, the app's forecast for the hours H+L-1, H+L, H+L+1 at each spot (cm/s; null where none)
  wind             ids: the buoys (stations with a numeric id that measure wind or waves); fr: the forecast frame nearest each
                   lead (hours since 1970); fc: per lead, [kn, from °T, seas ft] at each buoy (null where the forecast has none);
                   obs: [kn, from °T, time, seas ft, time] at each buoy, its newest readings

How it scores (the currents the same way as the build's 14-day score, pipeline/forecast_currents.py score()):
  water temp  the map at a buoy vs that buoy's reading 3 to 9 hours later (the one nearest 6 hours)
  currents    the forecast for an hour vs the radar's 3-hour mean centered on that hour. "Right way" = uphill vs downhill
              (330°T) where both run 3 cm/s or more along the coast. The baseline holds the run's own radar reading still.
              Dec 15, 2026: the forecast and the baseline are scored on the same checks, where the radar, the forecast AND the
              held reading all run 3 cm/s or more (before, each had its own set, so the comparison wasn't fair)
  wind, seas  each forecast frame vs the station's reading nearest it, within 90 minutes; wind direction only where the
              measured wind was 5 kn or more
"Typical miss" is the median of the misses, as in tools/audit_live.py. "in" is the percentage of checks within TOL: what the app shows.
"""
import bisect, datetime as dt, json, math, os, statistics as st, sys, tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

LA = ZoneInfo("America/Los_Angeles")
UPHILL = 330.0                        # °T, up the coast toward LA (pipeline/forecast_currents.py UPHILL)
LEADS_C = [3, 6, 12, 24, 36, 48, 60]  # hours ahead of the run, as the app's current slider and forecast strip count them
LEADS_W = [3, 6, 12, 24, 36, 48]
WINDOWS = (7, 30, 90)                 # days
TEMP_FROM, TEMP_TO, TEMP_AIM = 3, 9, 6   # hours after the run: the buoy reading the map is checked against
WIND_TOL = 1.5                        # hours between a forecast frame and the reading it's checked against
ALONG_MIN = 3                         # cm/s along the coast before uphill vs downhill counts (as the build's score)
WIND_DIR_MIN = 5                      # kn: lighter wind's direction isn't scored
LIMITS = {"temp": 1.0, "cur": 5.0, "wind": 8.0}   # the email limits (spec): °F typical miss; points worse than held; kn
MIN_N = {"temp": 50, "cur": 100, "wind": 30}      # fewer 7-day checks than this is too thin to email about
SHOW_N = {"temp": 20, "cur": 30, "wind": 10, "seas": 10}   # ... or for the app to show (it says "not enough checks yet")
STALE_H = 24                          # no saved run in this long: the logger itself is broken (that emails too)
# Where the water temperature is checked (Dec 15, 2026): at the buoys and shore stations, piers and harbors included, so the
# score is a near-shore score; the offshore banks have no buoy to check against. accuracy.json carries it as "tempWhere".
TEMP_WHERE = "near shore: the map at the buoys and shore stations; the offshore banks aren't checked"
TOL = {"temp": 1.0, "wind": 5.0, "seas": 1.0, "dir": 45}   # the app's percentages: within 1°F, 5 kn, 1 ft, 45° (Kyle, Dec 10:
                                                           # "percentages, not charts"); the current's is right-way, as scored

# The current forecast's fixed check spots, picked Dec 10, 2026 from the live radar: cells inside steady coverage (the cell and
# its 8 neighbours had both the newest and the 25-hour reading), spread out within each zone, and read by the app itself as
# that grid's radar and forecast. [zone n/m/o = near (the 2 km radar) / mid / outer, grid "2"/"6" km, lat, lon].
# Never edit a list in place: add a new version, because each saved run names the list it used (cur.sv).
SPOTS = {1: [
    ["n", "2", 33.2526, -117.8461], ["n", "2", 33.5942, -118.679], ["n", "2", 32.6233, -117.3673], ["n", "2", 33.0548, -117.3881],
    ["n", "2", 33.5942, -118.1585], ["n", "2", 33.0009, -117.7212], ["n", "2", 33.2886, -117.5338], ["n", "2", 33.4683, -118.4291],
    ["n", "2", 33.3605, -118.679], ["n", "2", 33.3784, -118.0752], ["n", "2", 32.8391, -117.4714], ["n", "2", 33.4324, -117.7212],
    ["m", "6", 32.7852, -118.2418], ["m", "6", 32.5694, -117.2425], ["m", "6", 33.4864, -117.8671], ["m", "6", 33.3246, -118.5542],
    ["m", "6", 32.6773, -117.7421], ["m", "6", 32.947, -118.6791], ["m", "6", 33.1088, -117.8671], ["m", "6", 32.5694, -118.5542],
    ["o", "6", 33.7561, -119.5535], ["o", "6", 34.4034, -120.5529], ["o", "6", 33.0549, -118.7415], ["o", "6", 33.9179, -118.5542],
    ["o", "6", 33.5943, -120.4905], ["o", "6", 33.1628, -119.8659], ["o", "6", 34.2955, -119.8659], ["o", "6", 33.5403, -118.9914],
    ["o", "6", 34.1876, -119.3662], ["o", "6", 33.1628, -119.2412]]}
SV = max(SPOTS)
ZONE = {"n": "near", "m": "mid", "o": "outer"}
GRID = {"2": "2 km", "6": "6 km"}

# Runs inside the app's page. Uses only the test hooks (window.sfcT), so it reads exactly what the app's own code shows.
# Older app versions lack the C/D/NOW getters: then it fetches those files itself.
PROBE = r"""async ({ spots, sv, cleads, wleads }) => {
  const T = window.sfcT; if (!T) return { err: 'The app has no test hooks (localStorage sfc.test).' };
  const now = Date.now(), H = Math.round(now / 36e5);
  const get = async u => { try { const r = await fetch(u, { cache: 'no-cache' }); return r.ok ? await r.json() : null; } catch (e) { return null; } };
  const D = 'D' in T ? T.D : await get('data/app.json'), C = 'C' in T ? T.C : await get('data/currents.json'), NOW = 'NOW' in T ? T.NOW : await get('data/now.json');
  const FC = T.FC, W = T.W, num = (x, k) => x == null || !Number.isFinite(+x) ? null : Math.round(x * k) / k, cm = x => Math.round(x * 100) || 0;
  const ver = T.ver || (((document.querySelector('#setVer') || {}).textContent || '').match(/\d+\.\d+\.\d+/) || [null])[0];
  const rec = { v: 1, at: new Date(now).toISOString().slice(0, 16) + 'Z', app: ver,
    built: { app: (D && D.built) || null, now: (NOW && NOW.built) || null, cur: (C && C.built) || null, fc: (FC && FC.built) || null, wind: (W && W.built) || null } };
  const S = D && D.stats; if (S && S.loo != null) Object.assign(rec, { loo: S.loo, looMax: S.looMax ?? null, nbuoy: S.nbuoy ?? null });
  if (S && S.src === 'blend') rec.src = 'blend';
  const stations = NOW && Array.isArray(NOW.stations) ? NOW.stations : [];
  rec.temp = [];
  for (const s of stations) {
    if (s.waterF == null || !s.waterT) continue;
    const p = T.temp(s.lat, s.lon); if (p == null || !Number.isFinite(p)) continue;
    rec.temp.push([s.id, num(p, 100), s.waterF, s.waterT]);
  }
  rec.cur = null;
  if (C && Array.isArray(C.grids)) {
    const ne = {}, nw = {}; for (const g of C.grids) if (!g.model && g.nowEnd) { ne[g.name] = Math.round(Date.parse(g.nowEnd) / 36e5); nw[g.name] = g.nowHours ?? 3; }
    const obs = [], fc = {}; if (FC) for (const L of cleads) fc[L] = [];
    for (const [, gk, la, lo] of spots) {
      const g = gk + ' km', o = T.curAt(la, lo, 'now');
      obs.push(o && !o.model && !o.near && o.g === g ? [cm(o.u), cm(o.v)] : null);
      if (FC) for (const L of cleads) {
        const row = [];
        for (const d of [-1, 0, 1]) { const f = T.fcAt(la, lo, (H + L + d) * 36e5); row.push(...(f && f.g === g && f.zone !== 'baja' ? [cm(f.u), cm(f.v)] : [null, null])); }
        fc[L].push(row);
      }
    }
    rec.cur = { sv, H, t0h: FC ? FC.t0h : null, ne, nw, obs, fc };
  }
  rec.wind = null;
  const buoys = stations.filter(s => /^\d/.test(String(s.id)) && (s.windKn != null || s.waveFt != null));
  if (W && Array.isArray(W.T) && W.T.length && buoys.length) {
    const fr = {}, fc = {};
    for (const L of wleads) {
      const t = now + L * 36e5; let f = -1, best = Infinity;
      W.T.forEach((x, i) => { const d = Math.abs(x - t); if (d < best) { best = d; f = i; } });
      if (f < 0 || best > 1.5 * 36e5) continue;
      fr[L] = num(W.T[f] / 36e5, 100);
      fc[L] = buoys.map(s => { const p = T.wxPoint(s.lat, s.lon, f); return p ? [num(p.kt, 10), p.dir == null ? null : Math.round(p.dir), num(p.seas, 10)] : null; });
    }
    rec.wind = { ids: buoys.map(s => String(s.id)), fr, fc, obs: buoys.map(s => [s.windKn ?? null, s.windDir ?? null, s.windT || null, s.waveFt ?? null, s.waveT || null]) };
  }
  return rec;
}"""
READY = """() => { const T = window.sfcT; return !!(T && T.temp(32.9, -117.5) != null && T.FC && T.W && ('C' in T ? T.C : T.curAt(33.3, -117.9)) && ('NOW' in T ? T.NOW : 1)); }"""


def hrs(iso):   # "2026-12-11T02:20Z" (any ISO time) -> hours since 1970, or None
    if not iso: return None
    try: return dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp() / 3600
    except ValueError: return None


def iso_h(h): return dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def la_day(h): return dt.datetime.fromtimestamp(h * 3600, LA).strftime("%Y-%m-%d")


def collect(base, wait_s=60):
    """One run: the app at base, read with its own code. Whatever hasn't loaded after wait_s is saved as missing."""
    from playwright.sync_api import sync_playwright, TimeoutError as PwTimeout
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                service_workers="block", timezone_id="America/Los_Angeles")
            ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); } catch (e) {}")
            pg = ctx.new_page()
            pg.goto(base, wait_until="domcontentloaded", timeout=wait_s * 1000)
            try: pg.wait_for_function(READY, timeout=wait_s * 1000)
            except PwTimeout: print("::warning::Not everything loaded in time: saving what the app had", flush=True)
            pg.wait_for_timeout(1500)
            rec = pg.evaluate(PROBE, {"spots": SPOTS[SV], "sv": SV, "cleads": LEADS_C, "wleads": LEADS_W})
        finally: b.close()
    if not isinstance(rec, dict) or rec.get("err"): raise SystemExit(f"collect: {rec.get('err') if isinstance(rec, dict) else rec}")
    return rec


def append(rec, out):
    p = Path(out) / "log" / f"{rec['at'][:7]}.jsonl"; p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f: f.write(json.dumps(rec, separators=(",", ":")) + "\n")
    return p


def load(out, since_h=None):
    """Saved runs, oldest first. A torn line (a run cut off mid-write) is skipped."""
    recs, first = [], (dt.datetime.fromtimestamp(since_h * 3600, dt.timezone.utc).strftime("%Y-%m") if since_h else "")
    for p in sorted((Path(out) / "log").glob("*.jsonl")):
        if p.stem < first: continue
        for line in open(p):
            try: r = json.loads(line)
            except ValueError: continue
            R = hrs(r.get("at")) if isinstance(r, dict) and r.get("v") == 1 else None
            if R is None or (since_h is not None and R < since_h): continue
            r["_h"] = R; recs.append(r)
    recs.sort(key=lambda r: r["_h"]); return recs


class Series:   # one station's readings by time, for "the reading nearest t"
    def __init__(self, d): self.items = sorted(d.items()); self.t = [h for h, _ in self.items]
    def between(self, a, b): return self.items[bisect.bisect_left(self.t, a):bisect.bisect_right(self.t, b)]
    def nearest(self, t, tol):
        i, best = bisect.bisect_left(self.t, t), None
        for j in (i - 1, i):
            if 0 <= j < len(self.t) and abs(self.t[j] - t) <= tol and (best is None or abs(self.t[j] - t) < abs(best[0] - t)): best = self.items[j]
        return best


def is_blend(r): return r.get("src") == "blend"


def temp_pairs(recs, src=None):
    """(the buoy reading's time, map minus buoy °F) for each saved map value whose buoy reported 3 to 9 hours later.
    src "sharp": only runs of a normal chart; "blend": only runs of a blend-only chart; None: all. (The buoy readings come from every run.)"""
    seen = {}
    for r in recs:
        for row in r.get("temp") or []:
            if len(row) < 4 or row[2] is None: continue
            h = hrs(row[3])
            if h is not None: seen.setdefault(row[0], {})[round(h, 4)] = row[2]
    obs, out = {k: Series(v) for k, v in seen.items()}, []
    for r in recs:
        if src is not None and is_blend(r) != (src == "blend"): continue
        R = r["_h"]
        for row in r.get("temp") or []:
            if len(row) < 2 or row[1] is None or row[0] not in obs: continue
            c = obs[row[0]].between(R + TEMP_FROM, R + TEMP_TO)
            if c: h, v = min(c, key=lambda x: (abs(x[0] - (R + TEMP_AIM)), x[0])); out.append((h, row[1] - v))
    return out


def along(u, v, b=None): r = math.radians(UPHILL if b is None else b); return u * math.sin(r) + v * math.cos(r)


_COAST = None
def spot_bearing(sv, k):
    """The up-coast bearing (°T) at check spot k of list sv: the pipeline's own coast grid (pipeline/coastdir.py), the same one the
    app and the build's scores use. None where there is none (west of Point Conception)."""
    global _COAST
    if _COAST is None:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline")); import coastdir; _COAST = coastdir
    S = SPOTS[sv][k]; return _COAST.bearing(S[2], S[3])


def cur_pairs(recs):
    """(hour, zone, lead, forecast u, v, radar u, v, held u, v) in cm/s: each saved forecast hour that a later run's radar
    3-hour mean is centered on. Per run, spot and lead at most one: the lead's own hour first, then the hour before, then after."""
    obs = {}
    for r in recs:
        c = r.get("cur") or {}; S = SPOTS.get(c.get("sv")); ne = c.get("ne") or {}
        if not S: continue
        for k, o in enumerate(c.get("obs") or []):
            e = ne.get(GRID[S[k][1]])
            if o is None or k >= len(S) or e is None: continue
            if "nw" in c:   # newer rows say how many hours the window really holds (1 to 3, ending at ne): centered on ne-(n-1)/2
                n = (c["nw"] or {}).get(GRID[S[k][1]])
                if not isinstance(n, int) or n < 1 or n % 2 == 0: continue   # unknown, or no whole hour at its center
                obs[(c["sv"], k, e - (n - 1) // 2)] = o
            else: obs[(c["sv"], k, e - 1)] = o   # older rows: always taken as hours ne-2..ne, centered on ne-1
    out = []
    for r in recs:
        c = r.get("cur") or {}; S = SPOTS.get(c.get("sv")); held = c.get("obs") or []; H = c.get("H")
        if not S or H is None: continue
        for Ls, rows in (c.get("fc") or {}).items():
            L = int(Ls)
            for k, row in enumerate(rows or []):
                if k >= len(S) or k >= len(held) or held[k] is None or not row or len(row) < 6: continue
                for d in (0, -1, 1):
                    pu, pv = row[2 * (d + 1)], row[2 * (d + 1) + 1]; o = obs.get((c["sv"], k, H + L + d))
                    if pu is None or pv is None or o is None: continue
                    t = (H + L + d, ZONE[S[k][0]], L, pu, pv, o[0], o[1], held[k][0], held[k][1])
                    out.append(t + (spot_bearing(c["sv"], k),) if "nw" in c else t); break   # a tenth value only on newer rows: the spot's coast bearing
    return out


def pct(a, b): return round(100 * a / b, 1) if b else None


def cur_stats(P):
    if not P: return None
    both = agree = hagree = 0; se = hse = 0.0
    for p in P:
        _, _, _, pu, pv, ou, ov, hu, hv = p[:9]
        b = p[9] if len(p) > 9 else None   # older rows: the fixed 330°T; newer: the spot's coast bearing (None = no uphill there)
        oa, fa, ha = along(ou, ov, b), along(pu, pv, b), along(hu, hv, b)
        if (len(p) < 10 or b is not None) and abs(oa) >= ALONG_MIN and abs(fa) >= ALONG_MIN and abs(ha) >= ALONG_MIN:   # the same checks for both (Dec 15, 2026)
            both += 1; agree += (oa > 0) == (fa > 0); hagree += (oa > 0) == (ha > 0)
        se += (pu - ou) ** 2 + (pv - ov) ** 2; hse += (hu - ou) ** 2 + (hv - ov) ** 2
    hb = both
    return {"n": both, "nh": hb, "m": len(P), "dir": pct(agree, both), "hold": pct(hagree, hb),
            "rms": round((se / len(P)) ** .5, 1), "holdRms": round((hse / len(P)) ** .5, 1)}


def wind_pairs(recs):
    """Wind: (frame hour, buoy/shore, lead, forecast minus measured kn, direction miss ° or None); seas: (frame hour, lead, ft)."""
    W, S = {}, {}
    for r in recs:
        w = r.get("wind") or {}
        for sid, row in zip(w.get("ids") or [], w.get("obs") or []):
            kn, di, wt, ft, stt = (list(row or []) + [None] * 5)[:5]
            h = hrs(wt)
            if kn is not None and h is not None: W.setdefault(sid, {})[round(h, 4)] = (kn, di)
            h = hrs(stt)
            if ft is not None and h is not None: S.setdefault(sid, {})[round(h, 4)] = ft
    W, S = {k: Series(v) for k, v in W.items()}, {k: Series(v) for k, v in S.items()}
    wp, sp = [], []
    for r in recs:
        w = r.get("wind") or {}; fr = w.get("fr") or {}; ids = w.get("ids") or []
        for Ls, rows in (w.get("fc") or {}).items():
            F, L = fr.get(Ls), int(Ls)
            if F is None: continue
            for sid, row in zip(ids, rows or []):
                if not row: continue
                kt, di, seas = (list(row) + [None] * 3)[:3]
                o = W[sid].nearest(F, WIND_TOL) if sid in W else None
                if o is not None and kt is not None:
                    kn, odi = o[1]; de = None
                    if kn >= WIND_DIR_MIN and di is not None and odi is not None: de = abs((di - odi + 180) % 360 - 180)
                    wp.append((F, "buoy" if str(sid)[:1].isdigit() else "shore", L, kt - kn, de))
                o = S[sid].nearest(F, WIND_TOL) if sid in S else None
                if o is not None and seas is not None: sp.append((F, L, seas - o[1]))
    return wp, sp


def med(a): return round(st.median(a), 2) if a else None


def p90(a):
    if not a: return None
    s = sorted(a); return round(s[min(len(s) - 1, math.ceil(.9 * len(s)) - 1)], 2)


def within(E, tol): return pct(sum(abs(e) <= tol + 1e-9 for e in E), len(E))


def temp_stats(E):
    if not E: return None
    A = [abs(e) for e in E]; return {"n": len(E), "miss": med(A), "bias": med(E), "p90": p90(A), "in": within(E, TOL["temp"])}


def wind_stats(P):
    if not P: return None
    E = [p[3] for p in P]; D = [p[4] for p in P if p[4] is not None]
    return {"n": len(E), "miss": med([abs(e) for e in E]), "bias": med(E), "nd": len(D), "dir": med(D), "in": within(E, TOL["wind"]), "din": within(D, TOL["dir"])}


def summarize(recs, now_h):
    tp, tb, cp = temp_pairs(recs, "sharp"), temp_pairs(recs, "blend"), cur_pairs(recs); wp, sp = wind_pairs(recs)
    CG, WG, SG = {}, {}, {}
    for p in cp: CG.setdefault((p[1], p[2]), []).append(p)
    for p in wp: WG.setdefault((p[1], p[2]), []).append(p)
    for p in sp: SG.setdefault(p[1], []).append(p)
    out = {"v": 1, "built": iso_h(now_h), "runs": len(recs), "since": recs[0]["at"] if recs else None, "last": recs[-1]["at"] if recs else None,
           "leads": {"cur": LEADS_C, "wind": LEADS_W}, "show": SHOW_N, "tol": TOL, "limits": LIMITS, "tempWhere": TEMP_WHERE, "w": {}}
    for days in WINDOWS:
        lo = now_h - 24 * days
        def inw(t): return lo < t <= now_h + 1e-9
        win = {"temp": temp_stats([e for t, e in tp if inw(t)])}
        b = temp_stats([e for t, e in tb if inw(t)])
        if b: win["tempBlend"] = b   # only when there were blend-only charts: kept out of "temp" (what the app's score shows)
        for key, blend in (("loo", False), ("looBlend", True)):
            builds = {}
            for r in recs:
                if inw(r["_h"]) and r.get("loo") is not None and is_blend(r) == blend: builds[(r.get("built") or {}).get("app") or r["at"]] = (r["loo"], r.get("looMax"))
            w_ = {"n": len(builds), "typ": round(st.mean(v[0] for v in builds.values()), 2),
                  "worst": max((v[1] for v in builds.values() if v[1] is not None), default=None)} if builds else None
            if w_ or not blend: win[key] = w_
        cur = {}
        for zone in ("all", "near", "mid", "outer"):
            z = {}
            for L in LEADS_C:
                P = [p for zn in (("near", "mid", "outer") if zone == "all" else (zone,)) for p in CG.get((zn, L), []) if inw(p[0])]
                s = cur_stats(P)
                if s: z[str(L)] = s
            if z: cur[zone] = z
        win["cur"] = cur
        wind = {}
        for kind in ("buoy", "shore"):
            z = {str(L): wind_stats([p for p in WG.get((kind, L), []) if inw(p[0])]) for L in LEADS_W}
            z = {k: v for k, v in z.items() if v}
            if z: wind[kind] = z
        win["wind"] = wind
        seas = {}
        for L in LEADS_W:
            E = [p[2] for p in SG.get(L, []) if inw(p[0])]
            if E: seas[str(L)] = {"n": len(E), "miss": med([abs(e) for e in E]), "bias": med(E), "in": within(E, TOL["seas"])}
        win["seas"] = seas
        out["w"][str(days)] = win
    out["days"] = daily(tp, cp, wp, sp, now_h)
    out["alerts"] = alerts(out, now_h)
    return out


def daily(tp, cp, wp, sp, now_h, days=90):
    """Per Pacific day (of the measurement): the temp miss, the day-ahead current (vs held), wind and seas, for a trend line."""
    lo, D = now_h - 24 * days, {}
    for t, e in tp:
        if lo < t <= now_h: D.setdefault(la_day(t), {}).setdefault("t", []).append(abs(e))
    for p in cp:
        if lo < p[0] <= now_h and p[2] == 24: D.setdefault(la_day(p[0]), {}).setdefault("c", []).append(p)
    for p in wp:
        if lo < p[0] <= now_h and p[1] == "buoy" and p[2] == 24: D.setdefault(la_day(p[0]), {}).setdefault("w", []).append(abs(p[3]))
    for t, L, e in sp:
        if lo < t <= now_h and L == 24: D.setdefault(la_day(t), {}).setdefault("s", []).append(abs(e))
    out = []
    for d in sorted(D):
        x, row = D[d], {"d": d}
        if "t" in x: row.update(t=med(x["t"]), tn=len(x["t"]))
        if "c" in x: s = cur_stats(x["c"]); row.update(c=s["dir"], h=s["hold"], cn=s["n"])
        if "w" in x: row.update(w=med(x["w"]), wn=len(x["w"]))
        if "s" in x: row.update(s=med(x["s"]), sn=len(x["s"]))
        out.append(row)
    return out


def alerts(s, now_h):
    """Plain-words reasons to email Kyle, from the last 7 days (the spec's limits), plus a logger that stopped saving."""
    if not s["runs"]: return ["The accuracy log has no saved runs: the collector isn't working (see the workflow log)."]
    a, last = [], hrs(s["last"])
    if last is not None and now_h - last > STALE_H: a.append(f"The accuracy log hasn't saved a run since {s['last']}: the collector isn't working.")
    w = s["w"]["7"]; t = w.get("temp")
    if t and t["n"] >= MIN_N["temp"] and t["miss"] > LIMITS["temp"]:
        a.append(f"Water temperature: the map missed the buoys by {t['miss']:.2f}°F typically over 7 days (limit {LIMITS['temp']:.1f}°F; {t['n']} checks).")
    c = (w.get("cur") or {}).get("all", {}).get("24")
    if c and c["n"] >= MIN_N["cur"] and c["nh"] >= MIN_N["cur"] and c["dir"] is not None and c["hold"] is not None and c["dir"] < c["hold"] - LIMITS["cur"]:
        a.append(f"Currents: the day-ahead forecast had uphill vs downhill right {c['dir']:.1f}% of the time over 7 days, vs {c['hold']:.1f}% for "
                 f"holding today's current (limit: no more than {LIMITS['cur']:.0f} points worse; {c['n']} checks).")
    v = (w.get("wind") or {}).get("buoy", {}).get("24")
    if v and v["n"] >= MIN_N["wind"] and v["miss"] > LIMITS["wind"]:
        a.append(f"Wind: the day-ahead forecast missed the offshore buoys by {v['miss']:.1f} kn typically over 7 days (limit {LIMITS['wind']:.0f} kn; {v['n']} checks).")
    return a


def should_email(out, why, today):
    """True once per Pacific day while something is wrong (the state rides along in the log branch)."""
    if not why: return False
    p = Path(out) / "state.json"
    try: s = json.loads(p.read_text())
    except (OSError, ValueError): s = {}
    if s.get("emailed") == today: return False
    s.update(emailed=today, why=why); p.write_text(json.dumps(s, indent=1) + "\n"); return True


def write_json(p, d):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, suffix=".tmp")
    with os.fdopen(fd, "w") as f: json.dump(d, f, separators=(",", ":"))
    os.replace(tmp, p)


def report(s):
    w = s["w"]["30"]; t = w.get("temp"); lines = [f"Accuracy log: {s['runs']} runs ({s['since']} to {s['last']})"]
    if t: lines.append(f"  water temp (30 d): {t['in']}% within {TOL['temp']} F; typical miss {t['miss']:.2f} F, bias {t['bias']:+.2f}, 9 in 10 within {t['p90']:.2f} ({t['n']} checks)")
    for L, c in (w.get("cur") or {}).get("all", {}).items():
        lines.append(f"  currents +{L} h (30 d): right way {c['dir']}% vs held {c['hold']}%, rms {c['rms']} vs {c['holdRms']} cm/s ({c['n']} checks)")
    for L, v in (w.get("wind") or {}).get("buoy", {}).items():
        lines.append(f"  wind +{L} h at buoys (30 d): {v['in']}% within {TOL['wind']} kn; typical miss {v['miss']} kn, bias {v['bias']:+}, direction {v['dir']}° ({v['n']} checks)")
    for L, v in (w.get("seas") or {}).items(): lines.append(f"  seas +{L} h (30 d): {v['in']}% within {TOL['seas']} ft; typical miss {v['miss']} ft ({v['n']} checks)")
    return "\n".join(lines)


def main(argv):
    if len(argv) >= 4 and argv[1] == "collect":
        rec = collect(argv[2]); p = append(rec, argv[3])
        c = rec.get("cur") or {}
        print(f"saved {rec['at']} (app {rec.get('app')}) to {p}: {len(rec.get('temp') or [])} buoy temps, "
              f"{sum(o is not None for o in c.get('obs') or [])}/{len(SPOTS[SV])} radar spots, current forecast {'yes' if c.get('fc') else 'no'}, "
              f"wind leads {sorted(map(int, ((rec.get('wind') or {}).get('fc') or {}).keys()))}")
        return 0
    if len(argv) >= 3 and argv[1] == "score":
        out = argv[2]; now_h = hrs(argv[argv.index("--now") + 1]) if "--now" in argv else dt.datetime.now(dt.timezone.utc).timestamp() / 3600
        recs = load(out, since_h=now_h - 24 * (max(WINDOWS) + 2))
        s = summarize(recs, now_h); write_json(Path(out) / "summary.json", s); print(report(s))
        for a in s["alerts"]: print("ALERT: " + a)
        if should_email(out, s["alerts"], la_day(now_h)): return 3
        return 0
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
