"""No more requests to NOAA's West Coast server (the spec's "Stop asking NOAA's West Coast server: the requirement", Dec 27, 2026): Baja's
temperatures from NASA (pipeline/baja_nasa.py, baja.py), Aqua's water color left out (SFC_AQUA=0), the blend's needless question to NOAA
(SFC_MUR_QUIET=1), and NASA's files read piece by piece instead of through its cutting service (SFC_NASA_WAY=files, pipeline/nasa_files.py).
All four are off unless set. No network: made-up files with NASA's real grid and chunk sizes, and a fake archive that answers byte ranges.
What this can't prove is that NASA's real archive answers like that: `nasa_files.py --probe` does, with the login, before SFC_NASA_WAY changes.
    python3 tools/test_leave_west_coast.py"""
import base64, contextlib, datetime as dt, hashlib, io, json, os, pathlib, re, shutil, subprocess, sys, time, urllib.error, urllib.parse
HERE = pathlib.Path(__file__).resolve().parent
src = (HERE / "test_nasa_first.py").read_text(); F = {"__file__": str(HERE / "test_nasa_first.py"), "__name__": "fakes"}
exec(compile(src[:src.index("\nn = Both(); r = run(n); check(\"1a")], "test_nasa_first.py", "exec"), F)
import h5py, numpy as np
fetch, polite, pace, l3s, M, B, S, run0, Both = (F[k] for k in ("fetch", "polite", "pace", "l3s", "M", "B", "S", "run", "Both"))
fails, check, day = F["fails"], F["check"], F["day"]; USER, PW = B["USER"], B["PW"]
SWITCHES = ("SFC_BAJA_NASA", "SFC_AQUA", "SFC_MUR_QUIET", "SFC_NASA_WAY"); [os.environ.pop(k, None) for k in SWITCHES]
import baja_nasa as BN, nasa_files as NF, baja, polite as _p
@contextlib.contextmanager
def env(**kw):
    os.environ.update(kw)
    try: yield
    finally: [os.environ.pop(k, None) for k in kw]

# ---------- a whole-world file as NASA stores it: the real grid and chunks, filled only where our boxes are ----------
SIGNED = "https://d1abc.cloudfront.net/s3-x/file.nc?A-userid=kuser&Signature=SECRETSIG"
LAND_B = np.zeros((BN.NY, BN.NX), bool); LAND_B[:, -96:] = True   # 71% water, as the real box
NOISE = np.random.default_rng(0).integers(0, 64, (1320, 1300)) / 1000   # (so the blocks compress about as badly as the real ones)
def world(path, d, warm=0.0, cold_baja=False, dry=0):
    """MUR for day d: temperature a function of place only, so any cut can be checked."""
    with h5py.File(path, "w") as f:
        f["lat"] = (-89.99 + .01 * np.arange(17999)).astype("f4"); f["lon"] = (-179.99 + .01 * np.arange(36000)).astype("f4")
        f["time"] = np.array([(dt.datetime.fromisoformat(d.replace("Z", "+00:00")) - dt.datetime(1981, 1, 1, tzinfo=dt.timezone.utc)).total_seconds()], "i4"); f["time"].attrs["units"] = "seconds since 1981-01-01 00:00:00 UTC"
        s = f.create_dataset("analysed_sst", (1, 17999, 36000), "i2", chunks=(1, 1023, 2047), compression="gzip", shuffle=True, fillvalue=-32768)
        s.attrs.update(units="kelvin", scale_factor=np.array([.001]), add_offset=np.array([298.15]), _FillValue=np.array([-32768], "i2"))
        i, j = np.arange(11180, 12500), np.arange(5900, 7200)
        c = 14 + (12500 - i)[:, None] / 120 + (j - 5900)[None, :] / 1300 + int(d[8:10]) / 100 + warm + NOISE
        if cold_baja: c -= 40
        raw = np.rint((c + 273.15 - 298.15) / .001).astype("i2")
        raw[:, (j >= BN.J0 + 3 * (BN.NX - 96 - dry)) ] = -32768   # the mainland, for Baja
        s[0, 11180:12500, 5900:7200] = raw
class R(io.BytesIO):
    def __init__(s, b, status=206, headers=None, url=""): super().__init__(b); s.status, s.headers, s._u = status, headers or {}, url
    def geturl(s): return s._u
WORLDS = {}
class Archive:
    """NASA's catalog, login, cutting service and file archive over the same whole-world files. `listed`: days ago; `updated`: {day: when posted}."""
    def __init__(s, listed=range(1, 8), updated=None, bad=None, mode="", kw=lambda d: {}): s.listed, s.updated, s.bad, s.mode, s.kw, s.log, s.sent, s.n = listed, updated or {}, bad or {}, mode, kw, [], 0, 0
    def file(s, d):
        k = (d, json.dumps(s.kw(d), sort_keys=True))
        if k not in WORLDS: p = os.path.abspath(f"world{len(WORLDS)}.nc"); world(p, d, **s.kw(d)); WORLDS[k] = p
        return WORLDS[k]
    def __call__(s, req, timeout):
        u = req.full_url; h = urllib.parse.urlsplit(u).hostname; hd = {k.lower(): v for k, v in req.header_items()}; s.log.append((h, u, hd))
        if h in s.bad: raise urllib.error.HTTPError(u, s.bad[h], f"no {PW} {SIGNED}", {}, None)
        if h == "cmr.earthdata.nasa.gov":
            names = [(day(n), f"{day(n)[:10].replace('-', '')}090000-JPL-L4_GHRSST-SSTfnd-MUR-GLOB-v02.0-fv04.1") for n in s.listed]
            return R(json.dumps({"items": [{"umm": {"GranuleUR": g, "ProviderDates": [{"Type": "Update", "Date": s.updated.get(d, "2026-12-24T08:52:13Z")}],
                "RelatedUrls": [{"URL": "https://archive.podaac.earthdata.nasa.gov/podaac-ops-cumulus-protected/MUR/" + g + ".nc"}] + ([] if s.mode == "no service" else [{"URL": "https://opendap.earthdata.nasa.gov/collections/C1/granules/" + g}])}} for d, g in names]}).encode(), 200)
        if h == "urs.earthdata.nasa.gov": return R(b'{"access_token":"tok123"}', 200)
        m = re.search(r"/(\d{4})(\d\d)(\d\d)090000", u); d = f"{m[1]}-{m[2]}-{m[3]}T09:00:00Z" if m else s.d; s.d = d; p = s.file(d)
        if h == "opendap.earthdata.nasa.gov":   # its answer: the asked cells, same attributes
            ce = urllib.parse.unquote(u); g = lambda v: [tuple(map(int, x)) for x in re.findall(r"\[(\d+):(\d+):(\d+)\]", re.search(rf"/{v}((?:\[[\d:]+\])+)", ce)[1])]
            with h5py.File(p) as f, h5py.File("cut.nc", "w") as o:
                (a, k, b), (e, _, z) = g("lat")[0], g("lon")[0]
                o["time"], o["lat"], o["lon"] = f["time"][...], f["lat"][a:b + 1:k], f["lon"][e:z + 1:k]; o["time"].attrs["units"] = f["time"].attrs["units"]
                q = o.create_dataset("analysed_sst", data=f["analysed_sst"][:, a:b + 1, e:z + 1][:, ::k, ::k]); [q.attrs.__setitem__(x, y) for x, y in f["analysed_sst"].attrs.items()]
            return R(open("cut.nc", "rb").read(), 200, url=u)
        s.n += 1; raw = open(p, "rb"); size = os.path.getsize(p)
        if s.mode == "whole": return R(b"<html>log in</html>" * 1000, 200, {}, u)
        if s.mode == "expired" and s.n == 3 and "cloudfront" in h: raise urllib.error.HTTPError(u, 403, "Forbidden", {}, None)
        if s.mode == "never again" and "cloudfront" in h: raise urllib.error.HTTPError(u, 403, "Forbidden", {}, None)
        a, b = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", hd["range"]).groups()); b = min(b, size - 1); raw.seek(a); body = raw.read(b - a + 1); s.sent += len(body)
        if s.mode == "short" and s.n > 1: body = body[:-5]
        tag = "v2" if s.mode == "replaced" and s.n > 2 else "v1"
        return R(body, 206, {"Content-Range": f"bytes {a}-{b}/{size}", "ETag": tag}, SIGNED)
    n_ = lambda s, part: sum(part in h for h, *_ in s.log)
pace.default_http = lambda: None
E = {"EARTHDATA_USERNAME": USER, "EARTHDATA_PASSWORD": PW}
ARCH = "https://archive.podaac.earthdata.nasa.gov/x/{}090000-JPL.nc"
def cut(a, dest="c.nc", parts=None, most=20_000_000, secs=60):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try: NF.cut(ARCH.format(day(1)[:10].replace("-", "")), dest, parts or M.parts(), "tok123", a, pace.Clock(secs), most); e = ""
        except Exception as x: e = l3s.why(x, "tok123")  # noqa: BLE001
    return e, out.getvalue()

print("== 1. only the needed pieces of a file")
a = Archive(); e, out = cut(a); WORLD_MB = 17999 * 36000 * 2 / 1e6
lines = M.read_day("c.nc", day(1)) if not e else []
want = lambda i, j: 14 + (12500 - i) / 120 + (j - 5900) / 1300 + int(day(1)[8:10]) / 100 + NOISE[i - 11180, j - 5900]
got = {tuple(x.split(",")[1:3]): x.strip().split(",")[3] for x in lines}
probe = [(M.I0, M.J0), (M.I0 + 200, M.J0 + 300), (M.I1 - (M.I1 - M.I0) % 2, M.J0)]
check("1a the cut has the right water in the right place", not e and all(abs(float(got[(f"{-89.99 + .01 * i:.2f}", f"{-179.99 + .01 * j:.2f}")]) - want(i, j)) < .0011 for i, j in probe), (e, len(lines)))
check("1b every request asks for a piece, and none of the pieces is the whole file", all(re.fullmatch(r"bytes=\d+-\d+", h.get("range", "")) for *_, h in a.log) and len(a.log) <= 25, [h.get("range") for *_, h in a.log])
check("1c our name on every request; the token goes to NASA's hosts only", all("support@saltwaterdashboard.com" in h.get("user-agent", "") for *_, h in a.log) and all(("tok123" in str(h)) == (host.endswith(".nasa.gov")) for host, _, h in a.log), a.log[:2])
check("1d after the first answer the file is read at the address NASA sent us to", a.n_("archive.podaac") == 1 and a.n_("cloudfront") >= 2, [h for h, *_ in a.log])
for mode, words in (("whole", "whole file or a login page"), ("short", "came up short"), ("replaced", "changed while")):
    e, out = cut(Archive(mode=mode)); check(f"1e {mode}: refused, in words fit for the log", words in e and "SECRETSIG" not in e + out and "tok123" not in e + out, e)
b = Archive(mode="expired"); e, _ = cut(b); check("1f the signed address runs out part-way: asked for once more at the archive, and it goes on", not e and b.n_("archive.podaac") == 2, (e, [h for h, *_ in b.log]))
b = Archive(mode="never again"); e, _ = cut(b); check("1g ... but not for ever", "HTTP 403" in e and len(b.log) < 12, (e, len(b.log)))
e, out = cut(Archive(bad={"archive.podaac.earthdata.nasa.gov": 401})); check("1h the login refused", "login refused" in e and "SECRETSIG" not in e + out, e)
e, _ = cut(Archive(), most=300_000); check("1i more than a box should need: stopped", "file over" in e, e)
e, _ = cut(Archive(), secs=4); check("1j no time left: stopped before asking", "timed out" in e, e)

print("== 2. the blend by either way is the same file")
def go(nasa, blend=None, copy=None, keep=False, **kw):
    r = run0(nasa, blend=blend, sharp=1 if "sharp" not in kw else kw.pop("sharp"), copy=copy, keep=keep, l3="0", **kw); return r
F["fetch"].get = None
r1 = go(Archive()); ok1 = open("in/m_mur.csv").read()
a = Archive(mode="no service")
with env(SFC_NASA_WAY="files"): r2 = go(a)
check("2a SFC_NASA_WAY=files: the same map to the last digit, from the archive alone, even if the service is gone from the catalog", r1.b.get("via") == r2.b.get("via") == "NASA" and open("in/m_mur.csv").read() == ok1 and a.n_("opendap") == 0 and a.n_("archive") == 6, (r2.b, r2.out[-500:]))
check("2b nothing secret in the log, the report or the status", not any(x in r2.out + json.dumps(r2.rep) + json.dumps(r2.st) for x in ("SECRETSIG", "tok123", PW)))
a = Archive(); go(a); check("2c not set: the cutting service, as today", a.n_("archive") == 0 and a.n_("opendap") == 6, a.n_("archive"))
with env(SFC_NASA_WAY="fils"): a = Archive(); r = go(a); check("2d a misspelled value: the cutting service, and a warning", a.n_("archive") == 0 and "::warning::SFC_NASA_WAY" in r.out, r.out[:400])
print("== 2e the sharp map's parts are its cutting-service box")
P = dict(l3s.parts()); check("2e", list(P) == ["time", "lat", "lon", "sea_surface_temperature", "quality_level"] and P["quality_level"] == P["sea_surface_temperature"] == (slice(0, 1), (l3s.I0, l3s.I1, 1), (l3s.J0, l3s.J1, 1)), P)

print("== 3. Baja's map: fetch.py's half")
def bj(a, keep=False, on="1", way="service", **kw):
    l3s.listed.clear()   # (each run here stands for a build of its own)
    if not keep: shutil.rmtree("in", ignore_errors=True)
    with env(SFC_BAJA_NASA=on, SFC_NASA_WAY=way): return go(a, keep=keep, **kw)
have = lambda: BN.load("in/baja_mur.npz")
for way in ("service", "files"):
    a = Archive(); r = bj(a, way=way); h = have()
    i, j = BN.I0 + 3 * 100, BN.J0 + 3 * 50
    check(f"3a {way}: the newest day, 336 x 331, right place, right water, land empty", h and h["day"] == day(1)[:10] and h["F"].shape == (336, 331) and abs(h["lat"][0] - 21.9) < 1e-6 and abs(h["lon"][-1] + 108.9) < 1e-6 and abs(h["F"][100, 50] - (want(i, j) * 1.8 + 32)) < .003 and np.isnan(h["F"][:, -96:]).all() and np.isfinite(h["F"][:, :-96]).all(), (h and h["F"].shape, r.out[-600:]))
    check(f"3b {way}: it shares the blend's catalog answer: one request there", a.n_("cmr") == 1, a.n_("cmr"))
a = Archive(); r = bj(a, keep=True); check("3c the next build, nothing new: no login, no download", a.n_("urs") == 0 and a.n_("opendap") == 0 and have()["day"] == day(1)[:10], [h for h, *_ in a.log])
up = {day(1): "2026-12-25T01:00:00Z"}
a = Archive(updated=up); bj(a, keep=True); check("3d NASA posts that day again, corrected: fetched again, Baja's one day only", have()["updated"] == up[day(1)] and a.n_("opendap") == 1, (have()["updated"], a.n_("opendap")))
a = Archive(updated={day(1): "2026-12-20T00:00:00Z"}); bj(a, keep=True); check("3d2 NASA's list names an older posting of that day: the newer one in hand stays", have()["updated"] == up[day(1)] and a.n_("opendap") == 0, (have()["updated"], a.n_("opendap")))
bj(Archive(listed=range(2, 9))); r = bj(Archive(bad={"opendap.earthdata.nasa.gov": 500}), keep=True); check("3e NASA fails: the copy stays, why is on record, the chart is untouched", have()["day"] == day(2)[:10] and "HTTP 500" in r.rep.get("baja_nasa_error", "") and r.code == 0, (r.rep.get("baja_nasa_error"), r.code))
for name, kw, words in (("a cold box", {"cold_baja": True}, "out of range"), ("a quarter of the water gone", {"dry": 60}, "have a temperature")):
    bad = lambda d: kw if d == day(1) else {}
    a = Archive(kw=bad); r = bj(a, mur="0", blend=1); check(f"3f {name}: refused, and not asked for again until it is posted again", have() is None and words in r.rep.get("baja_nasa_error", ""), (r.rep.get("baja_nasa_error"), have() and have()["day"]))
    a = Archive(kw=bad); r = bj(a, keep=True, mur="0", blend=1); check(f"3g ... the next build takes the day before", have() and have()["day"] == day(2)[:10], r.out[-300:])
r = bj(Archive(), on="0"); check("3h switched off: nothing of it happens", have() is None and "baja" not in json.dumps(r.rep), r.rep.keys())
r = bj(Archive(), login=False, blend=1); check("3i no login: said, and the build goes on", have() is None and "login" in r.rep.get("baja_nasa_error", "") and r.code == 0, r.rep.get("baja_nasa_error"))
real = fetch.elapsed_s; fetch.elapsed_s = lambda: 880.0; a = Archive(); r = bj(a, mur="0", blend=1); fetch.elapsed_s = real
check("3j a build that is nearly out of time leaves Baja for the next", have() is None and a.n_("opendap") == 0 and r.code == 0, r.rep.get("baja_nasa_error"))

r = bj(Archive(listed=range(7, 14)), mur="0", blend=1); check("3k NASA's newest day is over 132 hours old: not taken", have() is None and "hours old" in r.rep.get("baja_nasa_error", ""), r.rep.get("baja_nasa_error"))
class Slow(Archive):
    def __call__(s, req, timeout):
        if "opendap" in req.full_url: s.log.append(("opendap", req.full_url, {})); time.sleep(20)
        return super().__call__(req, timeout)
b0, m0 = BN.BUDGET_S, BN.MIN_S; BN.BUDGET_S, BN.MIN_S = 6, 5; t0 = time.monotonic(); r = bj(Slow(), mur="0", blend=1); BN.BUDGET_S, BN.MIN_S = b0, m0
check("3l a NASA that hangs is given up on in time", time.monotonic() - t0 < 14 and "timed out" in r.rep.get("baja_nasa_error", "") and r.code == 0, (time.monotonic() - t0, r.rep.get("baja_nasa_error")))
class Leaky(Archive):
    def __call__(s, req, timeout):
        if "opendap" in req.full_url or "archive." in req.full_url: raise urllib.error.URLError(f"tok123 {PW} {SIGNED}")
        return super().__call__(req, timeout)
for way in ("service", "files"):
    r = bj(Leaky(), way=way, mur="0", blend=1); said = r.out + json.dumps(r.rep) + json.dumps(r.st)
    check(f"3m {way}: an error that carries the login or a signed address is not repeated", r.rep.get("baja_nasa_error") and not any(x in said for x in ("SECRETSIG", "tok123", PW)), r.rep.get("baja_nasa_error"))
cap = NF.MOST_ASKS; NF.MOST_ASKS = 3; l3s.capped.clear(); a = Archive(); r = bj(a, way="files", copy=2, blend=1); NF.MOST_ASKS = cap; l3s.capped.clear()
check("3n files that need too many pieces: one file tried, the rest and Baja left alone", a.n_("archive") + a.n_("cloudfront") <= 3 and "requests for one file" in r.rep.get("mur_nasa_error", "") + r.out and "baja_nasa_error" in r.rep and r.b["ok"] and not r.st["m_mur"].get("nasa_refused"), (a.n_("archive") + a.n_("cloudfront"), r.rep.get("mur_nasa_error"), r.rep.get("baja_nasa_error")))
l3s.capped.clear(); l3s.capped.add(l3s.SHORT_NAME); r = bj(Archive(), way="files"); l3s.capped.clear()
check("3q ... the sharp map's files needing too many: the blend and Baja still come", r.b.get("via") == "NASA" and have() is not None, (r.b, r.rep.get("baja_nasa_error")))
b0 = BN.MIN_S; a = Archive(); fetch.elapsed_s = lambda: 865.0; r = bj(a, mur="0", blend=1); fetch.elapsed_s = real; check("3r 15 seconds left: Baja isn't started", len([h for h, *_ in a.log if "opendap" in h or "cmr" in h]) == 0 and "no time left" in r.rep.get("baja_nasa_error", ""), (a.log[:2], r.rep.get("baja_nasa_error")))
with contextlib.redirect_stdout(io.StringIO()), env(SFC_NASA_WAY="files"):
    try: l3s.get_box(M, {"file": ARCH.format(day(1)[:10].replace("-", "")), "day": day(1)}, "c.nc", "tok123", Archive(mode="short"), pace.Clock(60)); e = None
    except Exception as x: e = x  # noqa: BLE001
check("3o a file that came broken counts as damaged, so it is asked for again next build", isinstance(e, l3s.Damaged), repr(e))

print("== 3p. the sharp map out of a whole file")
def l3s_world(path):
    with h5py.File(path, "w") as f:
        f["lat"] = (89.99 - .02 * np.arange(9000)).astype("f4"); f["lon"] = (-179.99 + .02 * np.arange(18000)).astype("f4")
        f["time"] = np.array([(dt.datetime.fromisoformat(sd.replace("Z", "+00:00")) - dt.datetime(1981, 1, 1, tzinfo=dt.timezone.utc)).total_seconds()], "i4"); f["time"].attrs["units"] = "seconds since 1981-01-01 00:00:00 UTC"
        box = np.s_[0, l3s.I0:l3s.I1 + 1, l3s.J0:l3s.J1 + 1]; ny, nx = l3s.I1 - l3s.I0 + 1, l3s.J1 - l3s.J0 + 1
        s = f.create_dataset("sea_surface_temperature", (1, 9000, 18000), "i2", chunks=(1, 1125, 1125), compression="gzip", fillvalue=-32768); s.attrs.update(units="kelvin", scale_factor=np.array([.01]), add_offset=np.array([273.15]), _FillValue=np.array([-32768], "i2"))
        s[box] = 1500 + np.arange(ny)[:, None] + np.arange(nx)[None, :] % 7
        q_ = f.create_dataset("quality_level", (1, 9000, 18000), "i1", chunks=(1, 1125, 1125), compression="gzip"); q_[box] = 5
sd = S["day"](1); l3s_world("l3s.nc"); a = Archive(); a.d = sd; a.file = lambda d: "l3s.nc"
e, _ = cut(a, "l.nc", l3s.parts()); row = l3s.read_day("l.nc", sd)[0].strip().split(",") if not e else []
check("3p its first cell is the box's northwest corner, with its temperature and quality", row[1:] == [f"{l3s.N_:.2f}", f"{l3s.W_:.2f}", "15.00", "5"], (e, row))

print("== 4. Baja's map: baja.py's half")
NOW = dt.datetime.now(dt.timezone.utc).replace(hour=14, minute=0, second=0, microsecond=0); baja.clock = lambda: NOW; lat, lon = np.round(21.9 + .03 * np.arange(336), 4), np.round(-118.8 + .03 * np.arange(331), 4)
baja.IN = os.path.abspath("in/baja_mur.npz"); baja.OUT = os.path.abspath("baja.json"); baja.APP = "none"; baja.currents_part = lambda *a: {"h0": 1}; baja.os._exit = lambda c: (_ for _ in ()).throw(SystemExit(c))
def nc3(day_, f=70.):   # NOAA's Geo-Polar, as its server sends it
    from scipy.io import netcdf_file
    p = "gp.nc"; o = netcdf_file(p, "w"); la, lo = np.arange(21.875, 32, .05), np.arange(-118.825, -108.8, .05)
    for n, v in (("time", [dt.datetime.fromisoformat(day_ + "T12:00+00:00").timestamp()]), ("latitude", la), ("longitude", lo)): o.createDimension(n, len(v)); x = o.createVariable(n, "f8", (n,)); x[:] = v
    x = o.createVariable("analysed_sst", "f4", ("time", "latitude", "longitude")); x[:] = (f - 32) / 1.8; x.units = "degree_C"; o.close(); return open(p, "rb").read()
def bp(file_day=None, got_h=5, live=None, geo=None, on="1", f=75.):
    """baja.py's main(): the file in hand `file_day` days old, saved got_h hours ago; the live copy (src, days old); Geo-Polar's newest day."""
    shutil.rmtree("in", ignore_errors=True); os.mkdir("in"); d = lambda n: (NOW - dt.timedelta(days=n)).strftime("%Y-%m-%d"); asked = []
    if file_day is not None:
        g = np.full((336, 331), f); g[:, -96:] = np.nan; BN.save(baja.IN, lat, lon, g, d(file_day), "u", (NOW - dt.timedelta(hours=got_h)).strftime("%Y-%m-%dT%H:%MZ"))
    baja.live = lambda: {"t": {"src": live[0], "day": d(live[1]), "mark": "live"}, "c": {"h0": NOW.timestamp() / 3600}} if live else None
    def get(u, *a, **k):
        asked.append(urllib.parse.urlsplit(u).hostname)
        if "Geo" in u or "BLENDED" in u:
            if geo is not None: return nc3(d(geo))
        raise OSError("refused")
    baja.get = get; out = io.StringIO()
    if os.path.exists("baja.json"): os.remove("baja.json")
    with env(SFC_BAJA_NASA=on), contextlib.redirect_stdout(out):
        try: baja.main()
        except SystemExit: pass
    t = (json.load(open("baja.json")) if os.path.exists("baja.json") else {}).get("t") or {}
    return t, asked, out.getvalue()
MUR = "NASA JPL MUR SST"; GP = "NOAA Geo-Polar blended SST"; d = lambda n: (NOW - dt.timedelta(days=n)).strftime("%Y-%m-%d")
t, asked, out = bp(1); v = np.frombuffer(base64.b64decode(t["temp"][4:]), "u1") if t else np.zeros(1)
check("4a the file is the map, and no server is asked", t.get("src") == MUR and t["day"] == d(1) and (t["ny"], t["nx"]) == (336, 331) and asked == [] and abs((v != 255).mean() - .71) < .01, (t.keys(), asked, out[-400:]))
t, asked, _ = bp(1, live=(MUR, 1)); check("4b the live copy is the same day: still made from the file, so it meets today's chart", "mark" not in t and t["day"] == d(1) and asked == [], (t.get("mark"), asked))
t, asked, _ = bp(2, live=(MUR, 1)); check("4c the live copy is newer than the file: it stays", t.get("mark") == "live" and asked == [], (t.get("day"), asked))
t, asked, _ = bp(None, live=(MUR, 1)); check("4d no file yet, a young live copy: it stays, nobody asked", t.get("mark") == "live" and asked == [], asked)
t, asked, _ = bp(2, got_h=50, geo=1); check("4e the copy is over 48 hours past its download: the stand-in, named", t.get("src") == GP and t["day"] == d(1) and asked == ["coastwatch.noaa.gov"], (t.get("src"), asked))
t, asked, _ = bp(2, got_h=50, geo=2); check("4f ... only when that is a newer day", t.get("src") == MUR and t["day"] == d(2), t.get("src"))
t, asked, _ = bp(2, got_h=50); check("4g ... and when it fails too, the copy is kept up to 72 hours", t.get("src") == MUR and t["day"] == d(2), t.get("src"))
t, asked, _ = bp(2, got_h=73); check("4h past 72 hours: no map rather than an old one", not t, t.get("day"))
t, asked, _ = bp(None, live=(GP, 1)); check("4i the stand-in is asked once a day, not every build", t.get("mark") == "live" and asked == [], asked)
t, asked, _ = bp(1, live=(GP, 1)); check("4j NASA's map is back: it replaces the stand-in", t.get("src") == MUR and "mark" not in t, t.get("src"))
t, asked, _ = bp(None, geo=1); check("4k nothing at all in hand: the stand-in, never the West Coast server", t.get("src") == GP and set(asked) == {"coastwatch.noaa.gov"}, asked)
# (The gate pins the clock with libfaketime, under which a thread's join never times out: the wait itself is measured in a process of its own without it.)
waits, real_timed = [], baja.timed
def no_answer(fn, secs):
    waits.append(secs)
    if len(waits) == 2: raise TimeoutError("no answer")   # the first is the whole part, the second Geo-Polar inside it
    return fn()
baja.timed = no_answer; t, asked, _ = bp(2, got_h=60); baja.timed = real_timed
check("4n the stand-in's server hangs: it is given up on after GEO_S, and the copy still shows", t.get("src") == MUR and t["day"] == d(2) and waits[1] == baja.GEO_S <= 75, (t.get("src"), waits))
clean = {k: v for k, v in os.environ.items() if k not in ("LD_PRELOAD", "DYLD_INSERT_LIBRARIES") and not k.startswith("FAKETIME")}; t0 = time.monotonic()
r_ = subprocess.run([sys.executable, "-c", "import sys, time\nsys.path.insert(0, sys.argv[1])\nimport os; os.chdir(sys.argv[1])\nimport baja\nt = time.monotonic()\ntry: baja.timed(lambda: time.sleep(30), 1)\nexcept TimeoutError: print('gave up', time.monotonic() - t < 10, flush=True)\nos._exit(0)", os.path.dirname(os.path.abspath(baja.__file__))], env=clean, capture_output=True, text=True, timeout=60)
check("4n2 and giving up really ends the wait", "gave up True" in r_.stdout, r_.stdout + r_.stderr[-300:])
t, asked, _ = bp(2, got_h=50, live=(GP, 1), geo=1); check("4o an aging copy, yesterday's stand-in on the live site: it stays, not asked every build", t.get("mark") == "live" and asked == [], asked)
t, asked, _ = bp(6, got_h=5, geo=1); check("4p a copy downloaded just now but days old: the stand-in may replace it", t.get("src") == GP and t["day"] == d(1), (t.get("src"), asked))
t, asked, _ = bp(2, got_h=30); check("4q a usual two-day-old copy: nobody asked", t.get("src") == MUR and asked == [], asked)
import check as CK
def at(h, m, **kw):
    """The same with the clock at another hour, and what check.py says to the file (its limit is the last word)."""
    global NOW
    keep, NOW = NOW, NOW.replace(hour=h, minute=m); r = bp(3, **kw); f = json.load(open("baja.json")) if os.path.exists("baja.json") else {}; CK.NOW = NOW; too_old = [x for x in CK.check_baja({**f, "v": 1, "box": [1]}) if "too old" in x] if r[0] else []; NOW = keep
    return (*r, f, too_old)
t, asked, _, f, bad = at(10, 30, geo=1); check("4r NASA a day behind, 73.5 hours after its day began: still fresh, nobody asked", t.get("src") == MUR and asked == [] and not bad, (t.get("src"), asked, bad))
t, asked, _, f, bad = at(11, 15, geo=1); check("4s 45 minutes later the stand-in is asked", t.get("src") == GP and t["day"] == d(1), (t.get("src"), asked))
t, asked, _, f, bad = at(11, 15); check("4t and without it the copy shows, inside check.py's limit", t.get("src") == MUR and not bad, (t.get("src"), bad))
t, asked, _, f, bad = at(11, 45); check("4u within half an hour of check.py's limit: no temperatures, and Baja's currents go out all the same", not t and "c" in f and "pfeg" not in str(asked), (t.get("day"), list(f), asked))
json.dump({"built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "grid": {"lat0": 31.7, "lon0": -118.8, "res": .03, "nx": 331, "ny": 8}, "temp": "t8:" + base64.b64encode(np.full((8, 331), 200, "u1").tobytes()).decode()}, open("chart.json", "w"))
baja.APP = os.path.abspath("chart.json"); F0 = np.full((336, 331), 73.)
with contextlib.redirect_stdout(io.StringIO()): near, tie = baja.tie_to_chart(lat, lon, F0); far, none = baja.tie_to_chart(lat, lon, F0 - 3); odd = F0.copy(); odd[:, 40:44] -= 40; _, some = baja.tie_to_chart(lat, lon, odd)
baja.APP = "none"; check("4v a chart 2 F apart eases Baja's edge; one 5 F apart is a broken chart and moves nothing; a few odd columns don't undo it", tie and abs(tie["off"][100] - 2) < .1 and none is None and (far == F0 - 3).all() and some, (tie and tie["off"][100], none and none["off"][100]))
shutil.rmtree("in"); os.mkdir("in"); open("in/baja_mur.npz", "wb").write(b"junk"); check("4l a damaged file counts as none", BN.load("in/baja_mur.npz") is None)
t, asked, _ = bp(1, on="0"); check("4m switched off: the West Coast server first, as today", asked[:2] == ["coastwatch.pfeg.noaa.gov", "upwell.pfeg.noaa.gov"], asked)

print("== 5. Aqua left out")
def aq(v, blend=1, prior=True):
    asked = []; shutil.rmtree("in", ignore_errors=True); os.mkdir("in")
    r = go(Archive(), blend=blend)
    if prior: shutil.copy("src/v_AQ.csv", "in/v_AQ.csv")
    s = json.load(open("in/status.json")); s["v_AQ"] = {"good": fetch.iso(fetch.NOW), "box": F["BOX"], "fails": 0} if prior else {}; json.dump(s, open("in/status.json", "w"))
    with env(**({"SFC_AQUA": v} if v else {})): return go(Archive(), blend=blend, keep=True)
r = aq("0"); check("5a SFC_AQUA=0: not asked, its old copy gone, nothing on record as failing", "v_AQ" not in r.rep and not os.path.exists("in/v_AQ.csv") and not os.path.exists("in/v_AQ.last") and "v_AQ" not in r.st and r.code == 0, (r.rep.get("v_AQ"), os.listdir("in"), r.st.get("v_AQ")))
import heads; os.makedirs("../web/data", exist_ok=True); json.dump({"heads": []}, open("../web/data/app.json", "w"))
with env(SFC_AQUA="0"), contextlib.redirect_stdout(io.StringIO()): heads.main()
check("5d ... in the file itself", "v_AQ" not in (fd := json.load(open("../web/data/status.json"))["feeds"]) and "v_N20" in fd, fd)
check("5b the health file has no line for it", "v_AQ" not in heads.feeds_now({"SFC_AQUA": "0"}) and "v_AQ" in heads.feeds_now({}))
r = aq(None); check("5c not set: asked, as today", r.rep["v_AQ"]["ok"] and os.path.exists("in/v_AQ.csv"), r.rep.get("v_AQ"))

print("== 6. the blend: NOAA isn't asked when there is nothing to gain")
def run_kept(nasa):
    with env(SFC_MUR_QUIET="1"): return go(nasa, keep=True, blend=None)
def q(on, nasa, **kw):
    with env(SFC_MUR_QUIET=on): return go(nasa, **kw)
r = q("1", Archive(listed=range(3, 10)), copy=1, blend=1); check("6a NOAA's copy in hand, NASA answers with nothing newer: nobody else asked, the copy stands, no line in the app", "m_mur" not in r.asked and r.b["ok"] and not r.b.get("stale") and r.b["last"] == day(1) and r.head == [] and not r.st["m_mur"].get("fails"), (r.asked, r.b, r.head))
r = q("1", Both(blend=range(1, 8), bad={"cmr.earthdata.nasa.gov": 503}), copy=1, blend=1); check("6b NASA is down and the copy is as fresh as usual: the same, and why is on record", "m_mur" not in r.asked and not r.b.get("stale") and r.head == [] and "mur_nasa_error" in r.rep, (r.asked, r.b))
r = q("1", Both(bad={"cmr.earthdata.nasa.gov": 503}), copy=3, blend=1); check("6c the copy is late (over 54 hours): the West Coast server is the last resort, and the log says so", "m_mur" in r.asked and r.b["last"] == day(1) and "last resort" in r.out, (r.asked, r.out[-400:]))
r = q("1", Both(bad={"cmr.earthdata.nasa.gov": 503}), blend=1); check("6d no copy at all: the same", "m_mur" in r.asked and r.b["ok"], r.asked)
r = q("1", Both(bad={"cmr.earthdata.nasa.gov": 503}), copy=1, via="NASA", blend=1); check("6e NASA's own copy in hand stays NASA's", "m_mur" not in r.asked and r.b.get("via") == "NASA" and r.st["m_mur"].get("via") == "NASA", (r.asked, r.b))
four = lambda: Both(blend=range(1, 5)); r = q("1", four(), blend=1); check("6i ... when they arrive and nothing is in hand, it is", "m_mur" in r.asked, r.asked); r = q("1", four(), blend=None); r = run_kept(four()); check("6h NASA has four days only and they are in hand: NOAA isn't asked again every build", "m_mur" not in r.asked and r.b["ok"] and r.b["last"] == day(1), (r.asked, r.b))
n4 = four(); r = q("1", n4, blend=2); check("6j NASA has four days to yesterday, NOAA six to the day before: NOAA's is used", "m_mur" in r.asked and r.b["last"] == day(2) and r.b.get("via") != "NASA", (r.asked, r.b))
n4 = four(); r = run_kept(n4); check("6k the next build, nothing changed: NOAA isn't asked again, NASA only for its list, the same map stands", "m_mur" not in r.asked and r.b["ok"] and bool(r.b.get("stale")) == l3s.too_old(day(2), fetch.NOW, M.LATE_H) and r.b["last"] == day(2) and not n4.n("opendap"), (r.asked, r.b, n4.log))   # (after 15:00 UTC that day is over 54 hours old, and the app says so)
n4 = Both(blend=range(1, 8)); r = run_kept(n4); check("6l NASA has the missing days now: its newer map is taken, NOAA not asked", "m_mur" not in r.asked and r.b.get("via") == "NASA" and r.b["last"] == day(1) and r.b["times"] == 6, (r.asked, r.b))
down = lambda: Both(bad={"cmr.earthdata.nasa.gov": 503}); few_ = lambda: Both(blend=range(3, 7))
def change(**kw): s = json.load(open("in/status.json")); s["m_mur"].update(kw); json.dump(s, open("in/status.json", "w"))
ago = lambda h: fetch.iso(fetch.NOW - dt.timedelta(hours=h))
r = q("1", down(), copy=3, blend=None); was = r.st["m_mur"]; r2 = run_kept(down()); check("6m a late copy, and NOAA was asked last build: not asked again 3 hours later, the copy stands and says it is old", "m_mur" in r.asked and "m_mur" not in r2.asked and r2.b["ok"] and r2.b.get("stale") and r2.b["last"] == day(3) and r2.st["m_mur"]["good"] == was["good"], (r2.asked, r2.b, r2.out[-300:]))
change(asked_noaa={**was.get("asked_noaa", {}), "at": ago(7)}); r = run_kept(down()); check("6n 7 hours later it is", "m_mur" in r.asked, r.asked)
change(good=ago(50)); r = run_kept(down()); check("6o in the copy's last day every build asks", "m_mur" in r.asked and r.b["ok"], (r.asked, r.b))
r = q("1", few_(), blend=None); r2 = run_kept(few_()); check("6p NASA's four days are late and unchanged: NOAA asked once, not every build", "m_mur" in r.asked and "m_mur" not in r2.asked and r2.b["ok"] and r2.b.get("via") == "NASA" and r2.b["last"] == day(3), (r.asked, r2.asked, r2.b))
r = run_kept(Both(blend=range(2, 6), bad={})) if fetch.NOW.hour >= 16 else None; check("6q a newer day that is late too: asked", r is None or "m_mur" in r.asked, r and r.asked)
os.remove("in/m_mur.csv") if os.path.exists("in/m_mur.csv") else None; os.path.exists("in/m_mur.last") and os.remove("in/m_mur.last"); r = run_kept(down()); check("6r no copy at all: always asked", "m_mur" in r.asked, r.asked)
r = q("1", four(), blend=None); change(asked_noaa={**r.st["m_mur"].get("asked_noaa", {}), "at": ago(7)}); r = run_kept(four()); check("6t NASA's four days are new and NOAA refused: asked again 7 hours later, for the fuller map", "m_mur" in r.asked, (r.asked, r.out[-300:]))
L_ = open("src/noaa1.csv").read().splitlines(True); open("src/noaa4.csv", "w").write("".join(L_[:2] + [x for x in L_[2:] if x[:20] >= day(3)])); r = q("1", four(), blend=4); change(asked_noaa={**r.st["m_mur"].get("asked_noaa", {}), "at": ago(7)}); r = run_kept(four()); check("6u NOAA answered with nothing better: not asked again for the same days", "m_mur" not in r.asked and r.b["last"] == day(1), (r.asked, r.b))
F["REFUSAL"][0] = "no time left this build"; r = q("1", down(), copy=3, blend=None); F["REFUSAL"][0] = "curl: (22) error: 403"; check("6v no request went out (no time left): that isn't an answer", "asked_noaa" not in r.st["m_mur"], r.st["m_mur"])
r = q("0", down(), copy=3, blend=None); r = run0(down(), keep=True, blend=None, sharp=1, l3="0"); check("6s switched off: asked every build, as today", "m_mur" in r.asked and "asked_noaa" not in r.st["m_mur"], (r.asked, r.st["m_mur"]))
r = q("0", Archive(listed=range(3, 10)), copy=1, blend=1); check("6f switched off: NOAA is asked, as today", "m_mur" in r.asked, r.asked)
r = q("1", Both(bad={"cmr.earthdata.nasa.gov": 503}), scopy=1, copy=1, blend=1, sharp=1); check("6g the copy's 72 hours count from when it was downloaded, not from this build", r.st["m_mur"]["good"] < fetch.iso(fetch.NOW), r.st["m_mur"])

print("== 7. all of it on: the West Coast server hears nothing")
asked = []; keepget = fetch.get
with env(SFC_BAJA_NASA="1", SFC_AQUA="0", SFC_MUR_QUIET="1"):
    on = [g[0] for g in fetch.GRID if fetch.wanted(g[0]) and set(g[2]) & {"pfeg", "upwell"}]
check("7a only the blend can still reach it, as the last resort", on == ["m_mur"], on)
check("7b with nothing set the four switches are off", not fetch.baja_on({}) and fetch.wanted("v_AQ") and not NF.on() and not fetch.quiet_on())
print("\nALL PASS" if not fails else f"\n{len(fails)} FAILED: {fails}"); sys.exit(bool(fails))
