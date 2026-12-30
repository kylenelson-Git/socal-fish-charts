"""NASA PACE water color, the afternoon fill (pipeline/pace.py; spec: "NASA PACE water color: the data contract"). Offline.
- the reader on a tiny made-up granule in NASA's Level-2 layout (tools/fixtures/pace/, made by --make-fixture): NASA's
  flags drop land, cloud, glint and failed pixels, a lattice cell touching cloud or glint is dropped, values outside
  0.01-100 mg/m3 are dropped, and a granule with a missing variable, a time in the future, an odd median, or that is not
  a netCDF-4 file at all is refused
- the login: a token is asked for with the login, the token goes to NASA hosts only, and the password, the user name and
  the token never reach the log or the files
- a refused login, a timeout and a corrupt file each print one line and keep the last good copy; with no last good copy,
  one line and no PACE file; granules older than 16 days are dropped
- big_chl.py on made-up satellite files: PACE fills where Sentinel-3 saw cloud, at Sentinel-3's level; Sentinel-3 wins
  where it saw; an older PACE look never covers a newer clear one; the stamp names PACE when it is in the map
- the switch: off (the default), a PACE file in place changes nothing, byte for byte
- the probe's picture: the live app's water color decoded as the app decodes it, a PACE pass on the app's grid, the fill
  rule (FILL_RULE) applied to the two, the lattice saved as JSON, and a failed NOAA comparison recorded, not fatal

    python3 tools/test_pace.py              (the gate runs it the same way)
    python3 tools/test_pace.py --make-fixture   (rewrites the fixture granule)
"""
import contextlib, datetime as dt, io, json, math, os, pathlib, pickle, shutil, socket, subprocess, sys, tempfile, urllib.error, urllib.request
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"
FIX = ROOT / "tools" / "fixtures" / "pace" / "PACE_OCI.20261210T212100.L2.OC_BGC.V3_2.NRT.nc"
sys.path.insert(0, str(PIPE))
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)

# ---------- a made-up granule, in the layout of NASA's PACE OCI Level-2 files ----------
FLAG_NAMES = ["ATMFAIL", "LAND", "PRODWARN", "HIGLINT", "HILT", "HISATZEN", "COASTZ", "SPARE", "STRAYLIGHT", "CLDICE",
              "COCCOLITH", "TURBIDW", "HISOLZEN", "SPARE", "LOWLW", "CHLFAIL", "NAVWARN", "ABSAER", "SPARE", "MAXAERITER",
              "MODGLINT", "CHLWARN", "ATMWARN", "SPARE", "SEAICE", "NAVFAIL", "FILTER", "SPARE", "BOWTIEDEL", "HIPOL",
              "PRODFAIL", "SPARE"]
BIT = {n: 1 << k for k, n in enumerate(FLAG_NAMES) if n != "SPARE"}
def make_granule(path, start="2026-12-10T21:21:00.000Z", lat0=32.80, lon0=-118.40, ny=24, nx=30, chl=None, flags=None,
                 drop=(), fill_at=(), extra_attrs=None):
    """A small swath: latitude/longitude 2-D, chlor_a (float32, _FillValue -32767) and l2_flags (int32, with flag_masks and
    flag_meanings), in the groups NASA uses (geophysical_data, navigation_data)."""
    import h5py
    I, J = np.mgrid[0:ny, 0:nx]
    lat = (lat0 + I * 0.01 + J * 0.001).astype("float32"); lon = (lon0 + J * 0.011 - I * 0.0005).astype("float32")
    if chl is None: chl = 0.08 * 10 ** (J / nx)            # 0.08 offshore (west) to 0.8 near the east edge
    chl = np.asarray(chl, "float32").copy()
    for (i, j) in fill_at: chl[i, j] = -32767.0
    if flags is None: flags = np.zeros((ny, nx), "int32")
    with h5py.File(path, "w") as f:
        f.attrs["title"] = np.bytes_("OCI Level-2 Data BGC"); f.attrs["product_name"] = np.bytes_(os.path.basename(path))
        f.attrs["processing_level"] = np.bytes_("L2"); f.attrs["time_coverage_start"] = np.bytes_(start)
        f.attrs["time_coverage_end"] = np.bytes_(start[:14] + "26" + start[16:])
        for k, v in (extra_attrs or {}).items(): f.attrs[k] = v
        g = f.create_group("geophysical_data"); n = f.create_group("navigation_data")
        if "chlor_a" not in drop:
            d = g.create_dataset("chlor_a", data=chl, compression="gzip"); d.attrs["_FillValue"] = np.float32(-32767.0)
            d.attrs["units"] = np.bytes_("mg m^-3"); d.attrs["valid_min"] = np.float32(0.001); d.attrs["valid_max"] = np.float32(100.0)
        if "l2_flags" not in drop:
            d = g.create_dataset("l2_flags", data=np.asarray(flags, "int32"), compression="gzip")
            d.attrs["flag_masks"] = np.array([1 << k for k in range(32)], dtype="int64").astype("int32")
            d.attrs["flag_meanings"] = np.bytes_(" ".join(FLAG_NAMES))
        if "latitude" not in drop: n.create_dataset("latitude", data=lat)
        if "longitude" not in drop: n.create_dataset("longitude", data=lon)
    return lat, lon, chl

def fixture_flags(ny=24, nx=30):
    fl = np.zeros((ny, nx), "int32")
    fl[2:6, 3:8] |= BIT["CLDICE"]          # a cloud
    fl[15:18, 20:24] |= BIT["HIGLINT"]     # sun glint
    fl[20, 2] |= BIT["LAND"]               # a land pixel
    fl[10, 15] |= BIT["CHLFAIL"]           # the chlorophyll recipe failed
    fl[12, 12] |= BIT["TURBIDW"]           # a flag that is NOT a reason to drop (turbid water is still water)
    return fl
def fixture_chl(ny=24, nx=30):
    J = np.mgrid[0:ny, 0:nx][1]; c = 0.08 * 10 ** (J / nx)
    c[8, 25] = 500.0                       # outside NASA's 0.001-100 range: dropped
    c[9, 26] = 0.002                       # inside NASA's range, below ours (0.01): dropped
    return c
if sys.argv[1:2] == ["--make-fixture"]:
    FIX.parent.mkdir(parents=True, exist_ok=True)
    make_granule(FIX, chl=fixture_chl(), flags=fixture_flags(), fill_at=[(0, 0), (1, 1)])
    print("wrote", FIX, FIX.stat().st_size, "bytes"); sys.exit(0)

import pace
from big_cfg import LON0, LAT0, LON1, LAT1, RES, NX, NY, INNER
NOW = dt.datetime(2026, 12, 11, 2, 0, tzinfo=dt.timezone.utc)

# ---------- 1. the reader and the checks ----------
check("fixture_exists_and_is_small", FIX.exists() and FIX.stat().st_size < 60_000, FIX)
check("fixture_is_hdf5", open(FIX, "rb").read(8) == b"\x89HDF\r\n\x1a\n")
g = pace.read_granule(str(FIX))
check("reader_time", g["time"] == dt.datetime(2026, 12, 10, 21, 21, tzinfo=dt.timezone.utc), g["time"])
check("reader_shapes", g["chl"].shape == g["lat"].shape == g["lon"].shape == g["flags"].shape == (24, 30), g["chl"].shape)
check("reader_fill_is_nan", np.isnan(g["chl"][0, 0]) and np.isnan(g["chl"][1, 1]))
rows, info = pace.grid_granule(str(FIX), now=NOW)
lat = np.array([r[0] for r in rows]); lon = np.array([r[1] for r in rows]); c = np.array([r[2] for r in rows])
check("grid_has_rows", len(rows) > 40, info)
k_la = (lat - LAT0) / pace.STEP; k_lo = (lon - LON0) / pace.STEP
check("grid_on_the_0p0225_lattice", np.allclose(k_la, np.round(k_la), atol=1e-6) and np.allclose(k_lo, np.round(k_lo), atol=1e-6))
check("grid_in_range", c.min() >= 0.01 and c.max() <= 100 and np.all((lat >= LAT0) & (lat <= LAT1) & (lon >= LON0) & (lon <= LON1)), (c.min(), c.max()))
# every pixel in the swath that sits in a kept cell must be clear of cloud and glint, and of the other drop flags
fl = fixture_flags(); bad = (fl & pace.DROP_MASK(BIT)) != 0
gl = g["lat"]; go = g["lon"]
ci = np.rint((gl - LAT0) / pace.STEP).astype(int); cj = np.rint((go - LON0) / pace.STEP).astype(int)
kept = {(int(round((a - LAT0) / pace.STEP)), int(round((b - LON0) / pace.STEP))) for a, b in zip(lat, lon)}
cloudy_cells = {(int(ci[i, j]), int(cj[i, j])) for i, j in zip(*np.nonzero((fl & (BIT["CLDICE"] | BIT["HIGLINT"])) != 0))}
check("cloud_and_glint_cells_dropped", not (kept & cloudy_cells), sorted(kept & cloudy_cells)[:5])
# the out-of-range pixels: no kept cell averages in a value of 500 (it would read far above its neighbours)
check("out_of_range_values_dropped", c.max() < 1.0, c.max())
check("turbid_water_is_kept", any((int(ci[12, 12]), int(cj[12, 12])) == k for k in kept))
check("grid_info", info["pixels"] == 24 * 30 and 0 < info["clear_share"] < 1 and 0.05 < info["median"] < 1, info)

def refused(path, now=NOW):
    try: pace.grid_granule(str(path), now=now); return None
    except pace.PaceError as e: return str(e)
tmp = pathlib.Path(tempfile.mkdtemp())
make_granule(tmp / "noflags.nc", drop=("l2_flags",))
check("refuse_missing_flags", "l2_flags" in (refused(tmp / "noflags.nc") or ""), refused(tmp / "noflags.nc"))
make_granule(tmp / "nolat.nc", drop=("latitude",))
check("refuse_missing_latitude", "latitude" in (refused(tmp / "nolat.nc") or ""), refused(tmp / "nolat.nc"))
make_granule(tmp / "future.nc", start="2026-12-11T05:00:00.000Z")
check("refuse_time_in_the_future", "future" in (refused(tmp / "future.nc") or ""), refused(tmp / "future.nc"))
make_granule(tmp / "old.nc", start="2026-11-20T21:00:00.000Z")
check("refuse_older_than_16_days", "old" in (refused(tmp / "old.nc") or ""), refused(tmp / "old.nc"))
make_granule(tmp / "green.nc", chl=np.full((24, 30), 45.0))
check("refuse_odd_median", "median" in (refused(tmp / "green.nc") or ""), refused(tmp / "green.nc"))
(tmp / "junk.nc").write_bytes(b"\x89HDF\r\n\x1a\n" + os.urandom(3000))
check("refuse_corrupt_file", refused(tmp / "junk.nc") is not None)
(tmp / "page.nc").write_bytes(b"<!DOCTYPE html><html><title>Earthdata Login</title></html>")
check("refuse_login_page", "login page" in (refused(tmp / "page.nc") or ""), refused(tmp / "page.nc"))
make_granule(tmp / "cloudy.nc", flags=np.full((24, 30), BIT["CLDICE"], "int32"))
r_, i_ = pace.grid_granule(str(tmp / "cloudy.nc"), now=NOW)
check("all_cloud_is_no_rows_not_an_error", r_ == [] and i_["clear_share"] == 0, i_)

# ---------- 2. the login, the downloads and the fallbacks (no network: a fake NASA) ----------
USER, PW, TOKEN = "scb-app-user", "pw-Sekr3t!-xyz", "tok-EYJ-very-secret-123"
GRAN = "PACE_OCI.20261210T212100.L2.OC_BGC.V3_2.NRT.nc"
def cmr_body(names):
    return json.dumps({"feed": {"entry": [{"title": n, "producer_granule_id": n, "time_start": f"{n[9:13]}-{n[13:15]}-{n[15:17]}T{n[18:20]}:{n[20:22]}:{n[22:24]}.000Z",
                                           "day_night_flag": "DAY", "granule_size": "0.05",
                                           "links": [{"rel": "http://esipfed.org/ns/fedsearch/1.1/data#", "href": f"https://obdaac-tea.earthdatacloud.nasa.gov/ob-cumulus-prod-public/{n}"},
                                                     {"rel": "http://esipfed.org/ns/fedsearch/1.1/s3#", "href": f"s3://ob-cumulus-prod-public/{n}"}]} for n in names]}}).encode()
class FakeNASA:
    """mode: ok | login (401) | timeout | corrupt | html"""
    def __init__(self, mode="ok", names=(GRAN,)): self.mode, self.names, self.calls = mode, list(names), []
    def __call__(self, req, timeout):
        url = req.full_url; hdr = dict(req.header_items()); self.calls.append((url, hdr))
        if "urs.earthdata.nasa.gov/api/users/find_or_create_token" in url:
            if self.mode == "login":
                raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, io.BytesIO(b'{"error":"invalid_credentials"}'))
            return io.BytesIO(json.dumps({"access_token": TOKEN, "token_type": "Bearer", "expiration_date": "2/9/2027"}).encode())
        if url.startswith("https://cmr.earthdata.nasa.gov/"):
            return io.BytesIO(cmr_body(self.names))
        if self.mode == "timeout": raise socket.timeout("timed out")
        if self.mode == "corrupt": return io.BytesIO(b"\x89HDF\r\n\x1a\n" + b"\0" * 5000)
        if self.mode == "html": return io.BytesIO(b"<html>Earthdata Login</html>")
        return io.BytesIO(FIX.read_bytes())
def run(folder, mode, env_on=True, names=(GRAN,), creds=True):
    fake = FakeNASA(mode, names); buf = io.StringIO()
    env = {"SFC_PACE": "1" if env_on else "0"}
    if creds: env.update(EARTHDATA_USERNAME=USER, EARTHDATA_PASSWORD=PW)
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = pace.run(str(folder), now=NOW, env=env, http=fake)
    return rc, buf.getvalue(), fake
def leaked(text): return any(s in text for s in (PW, TOKEN, USER))
def files_text(folder):
    t = ""
    for p in pathlib.Path(folder).rglob("*"):
        if p.is_file(): t += p.read_bytes().decode("latin-1")
    return t

work = pathlib.Path(tempfile.mkdtemp()); F = work / "in" / "pace"
rc, log, fake = run(F, "ok")
lines = [l for l in log.splitlines() if l.strip()]
check("ok_run_one_line", rc == 0 and len(lines) == 1 and lines[0].startswith("OK   pace: 1 new"), log)
check("ok_run_writes_v_PC", (F / "v_PC.csv").exists() and (F / "v_PC.csv").read_text().startswith("time,latitude,longitude,chlor_a\nUTC,degrees_north,degrees_east,mg m^-3\n"))
n_ok = len((F / "v_PC.csv").read_text().splitlines()) - 2
check("ok_run_rows", n_ok == len(rows), (n_ok, len(rows)))
tok_call = [h for u, h in fake.calls if "find_or_create_token" in u]
check("token_asked_with_basic_login", tok_call and tok_call[0].get("Authorization", "").startswith("Basic "), tok_call)
dl = [h for u, h in fake.calls if "obdaac-tea" in u]
check("download_uses_the_token", dl and dl[0].get("Authorization") == f"Bearer {TOKEN}", [list(h) for h in dl])
cmr = [h for u, h in fake.calls if "cmr.earthdata.nasa.gov" in u]
check("catalog_gets_no_login", cmr and "Authorization" not in cmr[0], cmr)
cmr_url = [u for u, h in fake.calls if "cmr.earthdata.nasa.gov" in u][0]
check("catalog_asks_for_the_chart_box_and_daytime", f"bounding_box={LON0},{LAT0},{LON1},{LAT1}" in cmr_url.replace("%2C", ",") and "day_night_flag=day" in cmr_url and "PACE_OCI_L2_BGC_NRT" in cmr_url, cmr_url)
check("no_secret_in_log_or_files", not leaked(log) and not leaked(files_text(work)))
rc, log2, fake2 = run(F, "ok")
check("seen_granule_not_downloaded_again", not [u for u, h in fake2.calls if "obdaac-tea" in u] and log2.startswith("OK   pace: 0 new"), log2)
good_csv = (F / "v_PC.csv").read_text()

for mode, word in (("login", "login"), ("timeout", "timed out"), ("corrupt", "corrupt"), ("html", "login page")):
    names = (GRAN,) if mode == "login" else ("PACE_OCI.20261211T001500.L2.OC_BGC.V3_2.NRT.nc",)
    rc, lg, fk = run(F, mode, names=names)
    ll = [l for l in lg.splitlines() if l.strip()]
    check(f"{mode}_one_keep_line", rc == 0 and len(ll) == 1 and ll[0].startswith("KEEP pace: download failed (") and word in ll[0] and "using the last good copy from" in ll[0], lg)
    check(f"{mode}_last_good_copy_kept", (F / "v_PC.csv").read_text() == good_csv)
    check(f"{mode}_no_secret", not leaked(lg) and not leaked(files_text(work)))
    if mode == "login": check("login_failure_downloads_nothing", not [u for u, h in fk.calls if "obdaac" in u], fk.calls)

fresh = pathlib.Path(tempfile.mkdtemp()) / "in" / "pace"
rc, lg, _ = run(fresh, "timeout")
ll = [l for l in lg.splitlines() if l.strip()]
check("no_last_good_one_fail_line", rc == 0 and len(ll) == 1 and ll[0].startswith("FAIL pace: ") and "no last good copy" in ll[0] and not (fresh / "v_PC.csv").exists(), lg)
nocred = pathlib.Path(tempfile.mkdtemp()) / "in" / "pace"
rc, lg, fk = run(nocred, "ok", creds=False)
check("no_login_set_one_line_no_requests", rc == 0 and len(lg.strip().splitlines()) == 1 and "no Earthdata login" in lg and not fk.calls, lg)
off = pathlib.Path(tempfile.mkdtemp()) / "in" / "pace"
rc, lg, fk = run(off, "ok", env_on=False)
check("switch_off_does_nothing", rc == 0 and not fk.calls and not off.exists() and lg.strip() == "pace: off (SFC_PACE is not 1)", lg)

# a granule older than 16 days leaves the joined file
old = F / "g" / "PACE_OCI.20261120T210000.L2.OC_BGC.V3_2.NRT.csv"
old.write_text("time,latitude,longitude,chlor_a\nUTC,degrees_north,degrees_east,mg m^-3\n2026-11-20T21:00:00Z,32.8,-118.4,0.2\n")
rc, lg, _ = run(F, "ok")
check("old_granule_dropped", not old.exists() and "2026-11-20" not in (F / "v_PC.csv").read_text(), lg)

# the token header goes to NASA hosts only: a redirect to the file store (another host) drops it
h = pace.KeepAuthOnNASA()
req = urllib.request.Request("https://obdaac-tea.earthdatacloud.nasa.gov/x.nc", headers={"Authorization": "Bearer abc"})
r1 = h.redirect_request(req, None, 302, "Found", {}, "https://ob-cumulus-prod-public.s3.us-west-2.amazonaws.com/x.nc?X-Amz-Signature=1")
r2 = h.redirect_request(req, None, 302, "Found", {}, "https://oceandata.sci.gsfc.nasa.gov/getfile/x.nc")
check("auth_dropped_off_nasa", r1 is not None and "Authorization" not in dict(r1.header_items()), dict(r1.header_items()) if r1 else None)
check("auth_kept_on_nasa", r2 is not None and dict(r2.header_items()).get("Authorization") == "Bearer abc", dict(r2.header_items()) if r2 else None)
check("scrub", pace.scrub(f"error for {USER}:{PW} {TOKEN}", [USER, PW, TOKEN]) == "error for ***:*** ***")

# ---------- 3. big_chl.py: the merge rule and the switch ----------
sea = np.load(PIPE / "b_sea.npy"); ds = np.load(PIPE / "b_ds.npy")
DAYS = [dt.date(2026, 12, 6) + dt.timedelta(days=k) for k in range(5)]
LA, LO = np.meshgrid(LAT0 + np.arange(NY) * RES, LON0 + np.arange(NX) * RES, indexing="ij")
def truth(k): return -1.0 + 0.8 * np.exp(-ds / 8.0) + 0.12 * np.sin(LO * 9 + 0.6 * k) * np.cos(LA * 7) + 0.03 * k
WEST = LO < -118.4; MID = LO < -117.6; BAND = MID & ~WEST; ALL = np.ones_like(WEST)
# Sentinel-3: west only on days 0-2, west+middle on day 3, everything on day 4 (the newest, clear everywhere)
S3_CLEAR = [WEST, WEST, WEST, MID, ALL]
def rows_(k, clear, spacing, off, box=None, extra=None):
    T = truth(k) + off + (extra if extra is not None else 0); step = int(round(spacing / RES)); o = []
    for i in range(0, NY, step):
        for j in range(0, NX, step):
            if not sea[i, j] or not clear[i, j]: continue
            la, lo = LAT0 + i * RES, LON0 + j * RES
            if box and not (box[1] <= la <= box[3] and box[0] <= lo <= box[2]): continue
            o.append((la, lo, 10 ** T[i, j]))
    return o
def write(path, passes, alt=True):
    with open(path, "w") as f:
        f.write("time,altitude,latitude,longitude,chlor_a\nUTC,m,degrees_north,degrees_east,mg m^-3\n" if alt else "time,latitude,longitude,chlor_a\nUTC,degrees_north,degrees_east,mg m^-3\n")
        for t, rr in passes:
            for la, lo, cc in rr: f.write(f"{t},0.0,{la:.5f},{lo:.5f},{cc:.4f}\n" if alt else f"{t},{la:.5f},{lo:.5f},{cc:.4f}\n")
            if not rr: f.write(f"{t},0.0,{LAT0:.5f},{LON0:.5f},NaN\n" if alt else f"{t},{LAT0:.5f},{LON0:.5f},NaN\n")
PACE_OFF = math.log10(1.2)   # PACE reads 1.2 times Sentinel-3
def build(pace_file, switch, passes=None, n20=None):   # passes: PACE's own list of (time, rows) instead of the usual four days; n20: NOAA-20's
    w = pathlib.Path(tempfile.mkdtemp())
    for f in ("big_chl.py", "big_cfg.py", "s3join.py", "b_sea.npy", "b_ds.npy"): shutil.copy(PIPE / f, w / f)
    np.save(w / "b_bestF.npy", np.where(sea, 62.0 + 0.5 * np.sin(LO * 3), np.nan)); (w / "in").mkdir()
    write(w / "in/m_S3A.csv", [(f"{d}T18:00:00Z", rows_(k, S3_CLEAR[k], 0.02, 0.0)) for k, d in enumerate(DAYS)])
    write(w / "in/olci_S3A.csv", [(f"{d}T18:00:00Z", rows_(k, S3_CLEAR[k], 0.01, 0.0, INNER)) for k, d in enumerate(DAYS)])
    write(w / "in/m_S3B.csv", [(f"{DAYS[0]}T17:20:00Z", [])]); write(w / "in/olci_S3B.csv", [(f"{DAYS[0]}T17:20:00Z", [])])
    if pace_file:   # PACE sees everything on days 0-3, at 1.2 times Sentinel-3; on day 3 it reads 0.3 higher in the band Sentinel-3 also saw
        (w / "in/pace").mkdir()
        # and a pass 9 days older than the newest Sentinel-3 pass (Dec 1): too old to be used (pace.FILL_MAX_D, 7 days)
        write(w / "in/pace/v_PC.csv", passes or [("2026-12-01T21:20:00Z", rows_(0, ALL, 0.0225, PACE_OFF))]
                                      + [(f"{d}T21:20:00Z", rows_(k, ALL, 0.0225, PACE_OFF, extra=np.where(BAND, 0.3, 0.0) if k == 3 else None))
                                         for k, d in enumerate(DAYS[:4])], alt=False)
    if n20: write(w / "in/v_N20.csv", n20)
    env = {k: v for k, v in os.environ.items() if k != "SFC_PACE"}
    if switch is not None: env["SFC_PACE"] = switch
    p = subprocess.run([sys.executable, "big_chl.py"], cwd=w, capture_output=True, text=True, timeout=280, env=env)
    if p.returncode: return None, p.stderr[-1500:], w
    return pickle.load(open(w / "b_chl.pkl", "rb")), p.stdout, w

R0, log0, w0 = build(False, None)                       # today: no PACE file, no switch
R1, log1, w1 = build(True, None)                        # a PACE file in place, switch not set (the default)
check("pipeline_runs", R0 is not None and R1 is not None, (log0[-500:], log1[-500:]))
if R0 is not None and R1 is not None:
    same = all((w0 / f).read_bytes() == (w1 / f).read_bytes() for f in ("b_chl.pkl", "b_chl_comp.npy")) and log0 == log1
    check("switch_off_output_byte_identical", same, [l for l in log1.splitlines() if l.startswith("VIIRS")][:1])
R2, log2_, w2 = build(True, "1")                        # switch on
check("pipeline_runs_with_pace", R2 is not None, log2_[-800:])
if R2 is not None and R0 is not None:
    days = R2["cdays"][:-1]; sd = [str(d) for d in DAYS]
    check("pace_in_the_map_and_stamp", R2["cpm"] is True and "PACE OCI" in R2["cstats"]["stamp"] and "PACE" in (R2["cpmBy"] or ""), (R2["cpm"], R2["cstats"]["stamp"], R2["cpmBy"]))
    check("stamp_states_conditions_only", not any(w in (R2["cstats"]["stamp"] + " ".join(R2["cnotes"])).lower() for w in ("good", "safe", "best", "great")), R2["cstats"]["stamp"])
    k3 = days.index(sd[3]); M3 = R2["ccube"][k3]; T3 = truth(3)
    east = sea & ~MID & (ds > 3) & ~np.isnan(M3); band = sea & BAND & (ds > 3) & ~np.isnan(M3)
    e_e = float(np.median(np.abs(M3 - T3)[east])); b_e = float(np.median((M3 - T3)[east])); e_b = float(np.median(np.abs(M3 - T3)[band]))
    check("pace_fills_a_gap_at_sentinel3_level", east.sum() > 1000 and e_e < 0.04 and abs(b_e) < 0.02, (int(east.sum()), e_e, b_e))
    check("sentinel3_wins_where_it_saw", e_b < 0.05, e_b)
    # the newest day (day 4) is Sentinel-3 clear everywhere and PACE has no day 4: every cell it saw shows day 4, never an older PACE look
    k4 = days.index(sd[4]); age = R2["cage"]; s4 = sea & (ds > 3) & ~np.isnan(R2["ccube"][k4])
    check("older_pace_never_covers_newer_clear_look", s4.sum() > 1000 and np.all(age[s4] == k4), np.unique(age[s4], return_counts=True))
    # without PACE, the east on days 0-2 had no look; with PACE it does
    k0 = days.index(sd[0]) if sd[0] in days else None
    check("pace_adds_cover", k0 is not None and R2["ccube"][k0][sea & ~MID & (ds > 3)].size > 0 and np.mean(~np.isnan(R2["ccube"][k0][sea & ~MID & (ds > 3)])) > 0.9, k0)
    check("pace_older_than_7_days_not_used", "2026-12-01" not in R2["cdays"] and "'utc': '2026-12-01" not in log2_, [l for l in log2_.splitlines() if "2026-12-01" in l][:2])
    check("pace_matched_in_the_text", "PACE OCI" in R2["cstats"]["result"] and "PACE" in R2["cstats"]["what"], R2["cstats"]["result"][-400:])

# The pass time for the app's label, and the level PACE gets before it has shared a clear day with Sentinel-3 (Kyle, Dec 29, 2026: "Yes, turn it on when it's ready").
# Dec 11 is the day after Sentinel-3's newest look: only PACE has seen it, at noon Pacific.
D5 = "2026-12-11T20:00:00Z"; PACE_USUAL = -0.10   # the usual match: the median of nine clear days, Dec 18 to 28, 2026 (README, "NASA PACE water color")
check("no_pass_time_without_pace", R0 is not None and "cpass" not in R0, R0 and R0.get("cpass"))
check("no_pass_time_when_sentinel3_is_newer", R2 is not None and not R2.get("cpass"), R2 and R2.get("cpass"))
R3, log3, w3 = build(True, "1", [(D5, rows_(5, ALL, 0.0225, PACE_OFF))])
check("pipeline_runs_with_one_new_pass", R3 is not None, log3[-800:])
if R3 is not None:
    off = sea & (ds > 3) & (R3["cage"] == R3["cdays"].index("2026-12-11")); d_ = float(np.median((R3["ccube"][-1] - truth(5))[off]))
    check("a_lone_pass_gets_the_usual_level", off.sum() > 1000 and abs(d_ - (PACE_OFF + PACE_USUAL)) < 0.02, (int(off.sum()), d_, PACE_OFF + PACE_USUAL))
    cp = R3.get("cpass") or {}; has = sea & (R3["cage"] >= 0); share = round(100 * float((R3["cage"][has] == R3["cdays"].index("2026-12-11")).mean()))
    check("the_new_pass_gives_its_time_and_share", cp.get("t") == "2026-12-11T20:00Z" and cp.get("pct") == share and share > 90, (cp, share))
R4, log4, w4 = build(True, "1", [(f"{DAYS[k]}T21:20:00Z", rows_(k, ALL, 0.0225, PACE_OFF)) for k in range(4)] + [("2026-12-11T19:55:00Z", rows_(5, WEST, 0.0225, PACE_OFF)), (D5, rows_(5, WEST & (LA < 32.5), 0.0225, PACE_OFF))])
check("pipeline_runs_with_a_partial_pass", R4 is not None, log4[-800:])
if R4 is not None:
    k5 = R4["cdays"].index("2026-12-11"); off = sea & (ds > 3) & (R4["cage"] == k5); d_ = float(np.median((R4["ccube"][-1] - truth(5))[off])); has = sea & (R4["cage"] >= 0); share = round(100 * float((R4["cage"][has] == k5).mean())); cp = R4.get("cpass") or {}
    check("days_shared_before_set_the_level", off.sum() > 500 and abs(d_) < 0.02, (int(off.sum()), d_))
    check("a_partial_pass_says_its_share", cp.get("t") == "2026-12-11T19:55Z" and cp.get("pct") == share and 5 < share < 90, (cp, share))   # two files of one crossing: the one that saw the most water names the time

# When the pass time stays away: another satellite saw the same water that day, PACE is less than half of the day, or two crossings 100 minutes apart share it
DAY = lambda t, w: (f"2026-12-11T{t}:00Z", rows_(5, w, 0.0225, PACE_OFF)); SHARED = [(f"{DAYS[k]}T21:20:00Z", rows_(k, ALL, 0.0225, PACE_OFF)) for k in range(4)]
for name, ps, n20 in (("another satellite saw the same water", [DAY("20:00", WEST)], [("2026-12-11T21:10:00Z", rows_(5, WEST, 0.0225, 0.0))]),
                      ("PACE alone is under half of the day", [DAY("20:00", ALL)], [("2026-12-11T21:10:00Z", rows_(5, LO < -117.9, 0.0225, 0.0))]),
                      ("two crossings share the day", [DAY("19:00", WEST), DAY("20:40", ~WEST)], None)):
    r, log, w = build(True, "1", SHARED + ps, n20); on = r is not None and "2026-12-11" in r["cdays"] and int((sea & (r["cage"] == r["cdays"].index("2026-12-11"))).sum()) > 500
    check(f"no pass time: {name}", on and not r.get("cpass"), (log[-300:] if r is None else r.get("cpass"), on))
r, log, w = build(True, "1", SHARED + [DAY("19:00", WEST & (LA > 33.5)), DAY("20:40", ALL)]); check("a small earlier crossing doesn't take the time away", r is not None and (r.get("cpass") or {}).get("t") == "2026-12-11T20:40Z", r and r.get("cpass"))
src = (PIPE / "make_app_data.py").read_text(encoding="utf-8"); check("make_app_data hands the pass on as chl.pass, only when there is one", '**({"pass": D["cpass"]} if D.get("cpass") else {})' in src)

# ---------- 4. the probe's picture: the live app's water color, today's PACE pass, and the two together ----------
def C8(A):   # the app's own packing (pipeline/big_export.py): log10 chlorophyll in steps of 1/60 from -2, 255 = no data
    import base64
    A = np.asarray(A, float).ravel(); v = np.clip(np.rint((A + 2) * 60), 0, 254); v[np.isnan(A)] = 255
    return "c8:" + base64.b64encode(v.astype("u1").tobytes()).decode()
def I8(A):
    import base64
    return "i8:" + base64.b64encode(np.clip(np.asarray(A).ravel(), -128, 127).astype("i1").tobytes()).decode()
# a live map: the west clear on Dec 10 (age 1), the middle clear on Dec 12 (age 2, the newest), the east cloudy (no data)
LV = np.where(sea, -0.8, np.nan); AGE = np.full((NY, NX), -1)
AGE[sea & WEST] = 1; AGE[sea & BAND] = 2; LV[sea & ~MID] = np.nan
app = {"built": "2026-12-13T00:46Z", "grid": {"lat0": LAT0, "lon0": LON0, "res": RES, "nx": NX, "ny": NY},
       "chl": {"now": C8(LV), "age": I8(AGE), "days": ["Dec 9", "Dec 10", "Dec 12"], "range": [-1.05, 0.05], "pm": False, "pmBy": None}}
A = pace.decode_app_chl(app)
check("decode_like_the_app", A["L"].shape == (NY, NX) and np.nanmax(np.abs(A["L"] - LV)) <= 1 / 120 + 0.001 and np.array_equal(np.isnan(A["L"]), np.isnan(LV))
      and A["days"][2] == dt.date(2026, 12, 12) and A["range"] == [-1.05, 0.05], (A["days"], np.nanmax(np.abs(A["L"] - LV))))
check("decode_age", int(A["age"][sea & WEST].max()) == 1 and int(A["age"][sea & BAND].min()) == 2)
# today's PACE pass (Dec 12 12:52 PM): everything clear, reading -0.7 (log10), i.e. 0.1 higher than the live map
prow = [(round(LAT0 + i * pace.STEP, 5), round(LON0 + j * pace.STEP, 5), 10 ** -0.7) for i in range(pace.NI + 1) for j in range(pace.NJ + 1)]
P = pace.points_to_grid(prow)
check("pace_on_the_app_grid", P.shape == (NY, NX) and np.nanmean(~np.isnan(P[sea])) > 0.99 and abs(np.nanmedian(P) + 0.7) < 1e-6, np.nanmean(~np.isnan(P[sea])))
t_pass = dt.datetime(2026, 12, 12, 20, 52, tzinfo=dt.timezone.utc)
M, src, info = pace.fill_preview(A, P, t_pass, sea)
check("fill_where_the_app_had_no_look", np.all(src[sea & ~MID & ~np.isnan(P)] == 1) and abs(np.nanmedian(M[sea & ~MID]) - (-0.7 + info["shift"])) < 1e-6, info)
check("same_day_app_look_wins", np.all(src[sea & BAND] == 0) and np.allclose(M[sea & BAND], A["L"][sea & BAND]), info)
check("newer_pass_replaces_an_older_look", np.all(src[sea & WEST] == 1), info)
check("shift_measured_on_same_day_spots", abs(info["shift"] - (-0.1)) < 0.02 and info["shift_cells"] >= 300, info)
check("preview_counts", info["filled_pct"] > 0 and info["newer_pct"] > 0 and info["kept_pct"] > 0, info)
old_pass = t_pass - dt.timedelta(days=pace.FILL_MAX_D + 1)
M2, src2, info2 = pace.fill_preview(A, P, old_pass, sea)
check("old_pass_not_used_in_preview", not np.any(src2 == 1) and info2["used"] is False, info2)
check("fill_rule_sentence", "newest clear look" in pace.FILL_RULE and f"{pace.FILL_MAX_D} days" in pace.FILL_RULE
      and not any(w in pace.FILL_RULE.lower() for w in ("safe", "go ", "no-go", "good", "best")), pace.FILL_RULE)
# the lattice JSON saved by the probe, readable without NASA
J = pace.lattice_json(prow, "PACE_OCI.20261212T205225.L2.OC_BGC.V3_2.NRT.nc", t_pass)
back = pace.lattice_from_json(json.loads(json.dumps(J)))
check("lattice_json_round_trip", len(back) == len(prow) and abs(np.median([r[2] for r in back]) - 10 ** -0.7) < 0.005 and len(json.dumps(J)) < 120_000, len(json.dumps(J)))
# the picture, offline
png = tmp / "three.png"
pace.picture3(A, P, M, src, info, t_pass, 0.35, str(png), sea, built=dt.datetime(2026, 12, 13, 0, 46, tzinfo=dt.timezone.utc))
check("three_panel_picture", png.exists() and png.stat().st_size > 20_000, png.stat().st_size if png.exists() else None)
# a NOAA comparison that fails is recorded, never fatal
cmp_ = pace.compare_safe(str(F), str(tmp), fetcher=lambda nm: None)
check("noaa_failure_recorded", cmp_ == {"NOAA": "NOAA did not answer"}, cmp_)

print(json.dumps(out, indent=1))
print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.exit(1 if fails else 0)
