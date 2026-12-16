"""Sentinel-3 sector CI joined to DI (plans/chl-s3-ci.md). Offline: made-up CoastWatch-format CSVs.
    python3 tools/test_s3_ci.py"""
import datetime as dt, io, os, sys
import numpy as np, pandas as pd
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
fails = []
# the pipeline's own status lines ("FAIL m_S3A_CI: ..." for a feed this test breaks on purpose) are indented, so the gate
# reads only this test's verdicts; check() and the summary write to the real stdout
_OUT = sys.stdout
class _Indent(io.TextIOBase):
    def __init__(self): self.bol = True
    def write(self, s):
        for ch in s.splitlines(True):
            _OUT.write(("    " if self.bol else "") + ch); self.bol = ch.endswith("\n")
        return len(s)
    def flush(self): _OUT.flush()
sys.stdout = _Indent()
def check(name, ok, got=""):
    _OUT.write(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:400]}") + "\n")
    if not ok: fails.append(name)
# isolated from the build: the deploy gate runs after a real fetch, whose list of hosts that failed this run
# (SFC_DEAD_FILE, default /tmp/sfc-dead-hosts.txt) would make every download here "skipped"
import tempfile as _tf
_dead = _tf.NamedTemporaryFile("w", suffix="-dead-hosts.txt", delete=False); _dead.close()
os.environ["SFC_DEAD_FILE"] = _dead.name
import fetch
check("isolated: no host counts as failed earlier this run", fetch.dead_hosts() == set(), fetch.dead_hosts())
try: import s3join
except ImportError: s3join = None
check("pipeline/s3join.py exists", s3join is not None)

# ---- fetch: the CI feeds ----
names = [g[0] for g in fetch.GRID]
for sat in ("S3A", "S3B"):
    g = next((g for g in fetch.GRID if g[0] == f"m_{sat}_CI"), None)
    check(f"GRID asks sector CI for {sat}", g is not None and g[1] == f"noaacw{sat}OLCIchlaSectorCIDaily" and g[2] == ["cw"], g)
    if g:
        lo = g[7]
        check(f"{sat} CI starts at the chart's west edge and ends east of the DI edge", lo[0] < fetch.S3_WEST < lo[2] <= -119.96375 and lo[0] < -120.5, lo)
        import re as _re, urllib.parse as _up
        ends = [float(x) for u in fetch.grid_urls(*g[1:]) for x in _re.findall(r"\(([-\d.]+)\)\]$", _up.unquote(u))]
        check(f"{sat} CI URL never asks east of CI's max (-119.96375)", ends and max(ends) <= -119.96375, ends)
        check(f"{sat} CI is optional: no MIN_TIMES gap, EXPECT set", fetch.MIN_TIMES.get(g[0]) == 1 and fetch.EXPECT.get(g[0]) == fetch.EXPECT["m_S3A"])
check("CI is not part of the CHL_OK set", "m_S3A_CI" not in open(os.path.join(ROOT, "pipeline/fetch.py")).read().split("chl = all(")[1].split("\n")[0])

import polite
check("CI is held like DI (same dataset cadence)", all(polite.HOLD_REFRESH_MIN[f"m_{s}_CI"][1:] == polite.HOLD_REFRESH_MIN[f"m_{s}"][1:] for s in ("S3A", "S3B")))

# ---- the join ----
join = getattr(s3join, "join_ci", None)
LAT = np.round(33.0 + 0.02 * np.arange(10), 5); LON = np.round(-120.5 + 0.02 * np.arange(30), 5)   # west edge -120.5, DI edge -120.03625 at col ~23
CSV_HDR = "time,altitude,latitude,longitude,chlor_a\nUTC,m,degrees_north,degrees_east,mg m^-3\n"
def csv(t, fn, lons):
    s = CSV_HDR + "".join(f"{t},0.0,{la},{lo},{fn(la, lo)}\n" for la in LAT for lo in lons)
    d = pd.read_csv(io.StringIO(s), skiprows=[1]).rename(columns={"chlor_a": "c"}); d["sat"] = "S3A"
    d["t"] = pd.to_datetime(d.time).dt.tz_localize(None); return d
W = LON[LON <= -120.036]; E = LON[LON > -120.036]; OVER = LON[(LON > -120.2) & (LON <= -119.9)]
def smooth(la, lo): return round(0.4 + 0.05 * (lo + 120.5) * 10 + 0.01 * (la - 33), 4)
def val(d, lat, lon):
    r = d[(d.latitude == lat) & (d.longitude == lon)]; return None if r.empty or not np.isfinite(r.c.iloc[0]) else float(r.c.iloc[0])
if join:
    di = csv("2026-12-04T18:00:00Z", smooth, E)
    # CI only (no DI that day) is its own pass, keeps its date
    ci = csv("2026-12-04T18:00:00Z", smooth, W)
    out = join(di.iloc[0:0], ci); check("CI only: its points and its own time", len(out) == len(ci) and set(out.t) == set(ci.t), len(out))
    # missing CI tile: DI untouched
    out = join(di, di.iloc[0:0]); check("missing CI: DI unchanged", out.sort_values(["latitude", "longitude"]).reset_index(drop=True)[["latitude", "longitude", "c"]].equals(di.sort_values(["latitude", "longitude"]).reset_index(drop=True)[["latitude", "longitude", "c"]]))
    check("missing CI and DI: empty, no error", len(join(di.iloc[0:0], di.iloc[0:0])) == 0)
    # same day: one field, DI's time, east and west both present
    out = join(di, ci)
    check("same day: one field with DI's time", out.t.nunique() == 1 and len(out) == len(di) + len(ci), (out.t.nunique(), len(out)))
    # different CI timestamp, same date: joined under DI's time, DI never overwritten
    ci2 = csv("2026-12-04T17:40:00Z", smooth, W); out = join(di, ci2)
    check("other time same day: joined under DI's time", out.t.nunique() == 1 and out.t.iloc[0] == di.t.iloc[0] and len(out) == len(di) + len(ci2))
    # different date: CI keeps its own pass beside DI
    ci3 = csv("2026-12-03T18:00:00Z", smooth, W); out = join(di, ci3)
    check("other date: its own pass, DI untouched", set(out.t) == {di.t.iloc[0], ci3.t.iloc[0]} and (out[out.t == di.t.iloc[0]].shape[0] == len(di)))
    # overlap dedupe: DI wins on a conflict, CI fills where DI has no value
    dio = csv("2026-12-04T18:00:00Z", lambda la, lo: 1.0, OVER); cio = csv("2026-12-04T18:00:00Z", lambda la, lo: 2.0, OVER)
    cio.loc[(cio.latitude == LAT[0]) & (cio.longitude == OVER[0]), "c"] = 2.0
    dio.loc[(dio.latitude == LAT[0]) & (dio.longitude == OVER[0]), "c"] = np.nan
    out = join(dio, cio)
    check("overlap: no duplicate cell", not out.duplicated(["latitude", "longitude"]).any(), out.duplicated(["latitude", "longitude"]).sum())
    check("overlap: DI wins where both have a value", val(out, LAT[1], OVER[1]) == 1.0 and val(out, LAT[5], OVER[3]) == 1.0)
    check("overlap: CI fills where DI is empty", val(out, LAT[0], OVER[0]) == 2.0)
    # cloud at the join: a hole straddling the edge makes no new hole
    cl = lambda d: d[~((d.latitude.between(LAT[3], LAT[6])) & (d.longitude.between(-120.12, -119.95)))]
    di_c, ci_c = cl(csv("2026-12-04T18:00:00Z", smooth, np.concatenate([OVER, E]))), cl(csv("2026-12-04T18:00:00Z", smooth, np.concatenate([W, OVER])))
    out = join(di_c, ci_c); want = set(zip(di_c.latitude, di_c.longitude)) | set(zip(ci_c.latitude, ci_c.longitude))
    check("cloud at the join: valid cells are exactly the union, no new gap", set(zip(out.latitude, out.longitude)) == want, len(want) - len(out))
    # a real break across the join survives unsmoothed
    brk = lambda la, lo: 0.3 if lo <= -120.036 else 1.5
    out = join(csv("2026-12-04T18:00:00Z", brk, np.concatenate([OVER, E])), csv("2026-12-04T18:00:00Z", brk, np.concatenate([W, OVER])))
    a, b = val(out, LAT[4], W[-1]), val(out, LAT[4], E[0])
    check("a real break across the join survives with its full size", a == 0.3 and b == 1.5, (a, b))
    check("values are never altered", out.groupby(out.c.round(4)).size().index.isin([0.3, 1.5]).all())
    # strip-only pass: nothing east of its data counts as cloud
    lim = getattr(s3join, "strip_east", None)
    check("a CI-only pass is limited to its own east edge", callable(lim) and lim(ci) == ci.longitude.max() and lim(join(di, ci)) is None, (lim and (lim(ci), lim(join(di, ci)))))

# ---- review, Dec 15: a malformed CI file is rejected alone; the footprint, not the last valid pixel, is CI's edge ----
import tempfile, ast
TMPD = tempfile.mkdtemp()
def wfile(name, rows):
    p = os.path.join(TMPD, name)
    with open(p, "w", newline="") as f: f.write(CSV_HDR + "".join(r + "\n" for r in rows))
    return p
GOOD = ["2026-12-04T18:00:00Z,0.0,33.0,-120.5,0.31", "2026-12-04T18:00:00Z,0.0,33.02,-120.5,NaN", "2026-12-04T18:00:00Z,0.0,33.04,-120.5,"]
BAD = GOOD + ["2026-12-04T18:00:00Z,0.0,33.06,-120.5,0.2e-"]
check("fetch.check keeps a CI file with valid NaN and empty values", fetch.check("m_S3A_CI", wfile("g.csv", GOOD))[0] is True)
check("fetch.check rejects a CI file with an unparsable number", fetch.check("m_S3A_CI", wfile("b.csv", BAD))[0] is False)
check("fetch.check rejects an unparsable latitude too", fetch.check("m_S3B_CI", wfile("b2.csv", GOOD + ["2026-12-04T18:00:00Z,0.0,33x,-120.5,0.3"]))[0] is False)
rd = getattr(s3join, "read_ci", None); mg = getattr(s3join, "merge_ci", None)
check("s3join.read_ci and merge_ci exist", callable(rd) and callable(mg))
if callable(rd) and callable(mg):
    g = rd(wfile("g2.csv", GOOD), "S3A")
    check("cached CI with valid NaN is read, NaN kept", g is not None and len(g) == 3 and g.c.isna().sum() == 2 and (g.sat == "S3A").all(), g)
    check("cached malformed CI is rejected (None), no exception", rd(wfile("b3.csv", BAD), "S3A") is None)
    check("a missing CI file is None", rd(os.path.join(TMPD, "nope.csv"), "S3A") is None)
    di = csv("2026-12-04T18:00:00Z", smooth, E)
    bad_a = wfile("m_S3A_CI.csv", BAD)
    good_b = wfile("m_S3B_CI.csv", [f"2026-12-04T18:00:00Z,0.0,{la},{lo},0.5" for la in LAT[:2] for lo in W[:3]])
    out = mg(di.copy(), [(bad_a, "S3A"), (good_b, "S3B")])
    check("bad S3A CI dropped alone: DI intact and the good S3B CI joined", len(out) == len(di) + 6 and (out.sat == "S3B").sum() == 6, (len(out), len(di)))
    out = mg(di.copy(), [(bad_a, "S3A"), (os.path.join(TMPD, "nope.csv"), "S3B")])
    check("both CI unusable: DI returned unchanged", len(out) == len(di) and out.c.equals(di.c))
    ci_only = wfile("ci_only.csv", [f"2026-12-01T18:00:00Z,0.0,{la},{lo},0.4" for la in LAT[:2] for lo in W[:3]])
    out = mg(di.copy(), [(ci_only, "S3A")])
    check("a CI-only date is kept as its own pass", len(out) == len(di) + 6 and out.t.nunique() == 2, out.t.nunique())

# the real clean step (big_chl.py's own to_grid and clean, read from its source) with CI's footprint
import big_cfg
sea = np.load(os.path.join(ROOT, "pipeline", "b_sea.npy")); dsd = np.load(os.path.join(ROOT, "pipeline", "b_ds.npy"))
from scipy.ndimage import binary_dilation, label
src = open(os.path.join(ROOT, "pipeline", "big_chl.py"), encoding="utf-8").read()
ns = dict(np=np, binary_dilation=binary_dilation, label=label, sea=sea, ds=dsd, cell=big_cfg.cell, LAT0=big_cfg.LAT0, LON0=big_cfg.LON0,
          RES=big_cfg.RES, NY=big_cfg.NY, NX=big_cfg.NX)
tree = ast.parse(src)
for fn in ("to_grid", "clean"):
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn)
    exec(compile(ast.Module([node], []), "big_chl.py", "exec"), ns)
to_grid, clean = ns["to_grid"], ns["clean"]
FOOT = np.round(-120.59875 + 0.02 * np.arange(32), 5)   # CI's lattice up to its footprint edge, -119.97875
LATS = np.round(big_cfg.LAT0 + 0.005 + 0.02 * np.arange(int(big_cfg.NY * big_cfg.RES / 0.02)), 5)
def footprint_frame(cloud_east_of):
    rows = []
    for la in LATS:
        i = int(round((la - big_cfg.LAT0) / big_cfg.RES))
        for lo in FOOT:
            j = int(round((lo - big_cfg.LON0) / big_cfg.RES))
            ok = 0 <= i < big_cfg.NY and 0 <= j < big_cfg.NX and sea[min(i, big_cfg.NY - 1), min(j, big_cfg.NX - 1)] and lo <= cloud_east_of
            rows.append((la, lo, 0.4 if ok else np.nan))
    d = pd.DataFrame(rows, columns=["latitude", "longitude", "c"]); d["sat"] = "S3A"; d["t"] = pd.Timestamp("2026-12-04 18:00"); return d
se = getattr(s3join, "strip_east", None)
if callable(se):
    # cloud ending inside CI: nothing valid east of -120.2 (a cloud), but the footprint still reaches -119.97875
    d = footprint_frame(-120.2)
    check("strip_east is CI's footprint edge even when the last valid pixel is far west of it", se(d) == FOOT[-1], (se(d), FOOT[-1]))
    A = to_grid(d, 0.0101); B, _ = clean(A.copy(), se(d))
    jv = int(round((-120.2 - big_cfg.LON0) / big_cfg.RES)); sel = sea & (dsd > 1.0)
    near = np.zeros_like(sel); near[:, jv - 3:jv + 1] = True
    kept = int((~np.isnan(B) & ~np.isnan(A) & near & sel).sum()); would = int((~np.isnan(clean(A.copy(), None)[0]) & ~np.isnan(A) & near & sel).sum())
    check("a cloud ending inside CI: its cloud-adjacent cells are removed exactly as the normal filter does", kept == would and
          int((~np.isnan(A[:, jv - 1]) & sel[:, jv - 1]).sum()) > 0 and not (~np.isnan(B[:, jv]) & sel[:, jv]).any(), (kept, would))
    # true CI-only coverage, clear sky to its edge: nothing is stripped at the footprint edge
    d = footprint_frame(0.0); A = to_grid(d, 0.0101); B, _ = clean(A.copy(), se(d))
    je = int(round((FOOT[-1] - big_cfg.LON0) / big_cfg.RES)); edge = sea & (dsd > 1.0); edge[:, je + 2:] = False; edge[:, :je - 6] = False
    lost = int((~np.isnan(A) & np.isnan(B) & edge).sum()); lost_old = int((~np.isnan(A) & np.isnan(clean(A.copy(), None)[0]) & edge).sum())
    check("true CI-only coverage: no fake edge at the footprint (cells kept), where the plain filter would strip it", lost == 0 and lost_old > 0, (lost, lost_old))

# ---- review, Dec 15: a CI file that can't even be read (bad bytes, an oversized field) is a failed check on every path ----
import subprocess as _sp
def raw(name, body):
    p = os.path.join(TMPD, name)
    with open(p, "wb") as f: f.write(body)
    return p
HDR = (CSV_HDR).encode()
BADBYTES = HDR + b"2026-12-04T18:00:00Z,0.0,33.0,-120.5,0.2\xff\n"
HUGE = HDR + b"2026-12-04T18:00:00Z,0.0,33.0,-120.5," + b"1" * 131073 + b"\n"
GOODB = HDR + b"2026-12-04T18:00:00Z,0.0,33.0,-120.5,0.31\n"
for nm in ("m_S3A_CI", "m_S3B_CI"):
    for label_, body in (("a stray 0xff byte", BADBYTES), ("a 131073-byte field", HUGE)):
        try: r = fetch.check(nm, raw("x.csv", body))
        except Exception as e: r = (type(e).__name__,)
        check(f"fetch.check({nm}): {label_} is a failed check, no exception", r[0] is False, r)
    check(f"fetch.check({nm}): a good file still passes", fetch.check(nm, raw("g.csv", GOODB))[0] is True)
BOX = [fetch.LON0, fetch.LAT0, fetch.LON1, fetch.LAT1]
def sandbox():
    w = tempfile.mkdtemp(); os.makedirs(os.path.join(w, "in")); return w
def in_dir(w, fn):
    here = os.getcwd(); os.chdir(w)
    try: return fn()
    except Exception as e: return ("raised", type(e).__name__, str(e)[:80])
    finally: os.chdir(here)
for label_, body in (("0xff byte", BADBYTES), ("oversized field", HUGE)):
    # the download answers 200 with the bad file
    w = sandbox(); real_run = fetch.subprocess.run
    def fake(args, **kw):
        open(args[args.index("-o") + 1], "wb").write(body); return _sp.CompletedProcess(args, 0, "", "")
    fetch.subprocess.run = fake
    try:
        rep = {}; r = in_dir(w, lambda: fetch.get("m_S3A_CI", ["https://coastwatch.noaa.gov/erddap/griddap/x.csv?a"], rep))
    finally: fetch.subprocess.run = real_run
    check(f"HTTP 200, {label_}: the CI download fails its check, nothing raised", r is False and rep["m_S3A_CI"]["ok"] is False, (r, rep))
    # settle: the last good copy (fallback cache) is the bad file: not used, nothing raised; a good copy is used
    for nm, lastbody, want in (("m_S3A_CI", body, False), ("m_S3B_CI", GOODB, True)):
        w = sandbox(); open(os.path.join(w, "in", f"{nm}.last"), "wb").write(lastbody)
        st = {nm: {"good": fetch.iso(), "box": BOX}}; rep = {nm: {"ok": False}}
        r = in_dir(w, lambda: fetch.settle(nm, rep, st))
        check(f"fallback cache, {label_} ({nm} last copy {'good' if want else 'bad'}): {'used' if want else 'refused'}, nothing raised", r is want, r)
    # hold: the held copy is bad: not held (downloaded as usual)
    w = sandbox(); open(os.path.join(w, "in", "m_S3A_CI.last"), "wb").write(body)
    st = {"m_S3A_CI": {"good": fetch.iso(), "box": BOX}}; os.environ["SFC_POLITE_HOLDS"] = "1"
    try: r = in_dir(w, lambda: fetch.hold("m_S3A_CI", {"noaacwS3AOLCIchlaSectorCIDaily": 0}, st, {}))
    finally: os.environ.pop("SFC_POLITE_HOLDS", None)
    check(f"held cache, {label_}: not held, nothing raised", r is False, r)
# the sibling feed and DI are untouched by a bad CI file in the same build
w = sandbox(); real_run = fetch.subprocess.run
def fake2(args, **kw):
    open(args[args.index("-o") + 1], "wb").write(GOODB if "S3B" in args[-1] else BADBYTES); return _sp.CompletedProcess(args, 0, "", "")
fetch.subprocess.run = fake2
try:
    rep = {}
    a = in_dir(w, lambda: fetch.get("m_S3A_CI", ["https://coastwatch.noaa.gov/erddap/griddap/noaacwS3AOLCIchlaSectorCIDaily.csv?a"], rep))
    b = in_dir(w, lambda: fetch.get("m_S3B_CI", ["https://coastwatch.noaa.gov/erddap/griddap/noaacwS3BOLCIchlaSectorCIDaily.csv?a"], rep))
finally: fetch.subprocess.run = real_run
check("a bad S3A CI file fails alone: the S3B CI download is kept", a is False and b is True, (a, b, rep))

# ---- heads.py: VIIRS age apart from HTTP success ----
import heads
heads.NOW = dt.datetime(2026, 12, 15, 18, 0, tzinfo=dt.timezone.utc)
ago = lambda h: (heads.NOW - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
fe = getattr(heads, "feed_entry", None)
check("heads has feed_entry", callable(fe))
if fe:
    e = fe("v_N20", {"v_N20": {"good": "2026-12-15T17:50Z"}}, {"v_N20": {"ok": True, "last": ago(24 * 13)}})
    check("VIIRS 200 with 13-day-old data counts as stale", e.get("stale") is True and e.get("last"), e)
    e = fe("v_N20", {}, {"v_N20": {"ok": True, "last": ago(60)}}); check("VIIRS 200 with current data is not stale", not e.get("stale"), e)
    e = fe("v_AQ", {}, {"v_AQ": {"ok": True, "stale": True, "from": "2026-12-13T00:00Z", "last": ago(60)}}); check("a last-good copy is still stale", e.get("stale") is True, e)
    e = fe("m_l3s", {}, {"m_l3s": {"ok": True, "last": ago(100)}}); check("non-VIIRS feeds are unchanged by the age rule", not e.get("stale"), e)
print(f"{len(fails)} failed" if fails else "all passed", file=_OUT); sys.exit(1 if fails else 0)
