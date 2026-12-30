#!/usr/bin/env python3
"""GOES-West's hourly looks from NOAA's archive on Amazon (pipeline/goes_aws.py, goes.py's switch SFC_GOES_AWS; Dec 28, 2026; the spec's
"GOES-West from NOAA's files on Amazon: the requirement"). No network: a local server stands in for the archive, with small made-up files.
- off: goes.py asks what it always asked. On: never the West Coast server, whatever Amazon does
- every cell gets the temperature of the pixel over it; the file reads like the old source's in goes_fill.py
- a picture without a cloud mask, another satellite, other units, a cut or crashing file cost that hour alone
- an hour in hand isn't read again; a day closes when it should; the first build compares with the old source
usage: python3 tools/test_goes_aws.py"""
import atexit, contextlib, datetime as dt, http.server, io, json, os, pathlib, re, shutil, subprocess, sys, tempfile, threading, time, urllib.parse
import numpy as np, h5py
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "pipeline"))
TMP = pathlib.Path(tempfile.mkdtemp(prefix="scb-goes-")); atexit.register(shutil.rmtree, TMP, True); os.environ.update(SFC_REQ_LOG=str(TMP / "req.log"), SFC_DEAD_FILE=str(TMP / "dead.txt"))
for k in ("SFC_GOES", "SFC_GOES_AWS"): os.environ.pop(k, None)
import goes as G, goes_aws as A, goes_fill as GF
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:500]}"), flush=True)
    if not ok: fails.append(name)

# ---------- made-up files: a real GOES-West scan, cut to the pixels around our chart ----------
RAD, REQ, RPOL, HGT, LON = 5.6e-05, 6378137.0, 6356752.31414, 35786023.0, -137.0
Y0, X0, NY, NX = 0.0970, 0.0383, 260, 330   # the first pixel's angles; a third more pixels than the chart needs
def where():
    """Latitude and longitude of every pixel: the guide's other formula (angles to degrees), so goes_aws.py's own isn't checked with itself."""
    y, x = np.meshgrid(Y0 - RAD * np.arange(NY), X0 + RAD * np.arange(NX), indexing="ij"); H = HGT + REQ
    a = np.sin(x) ** 2 + np.cos(x) ** 2 * (np.cos(y) ** 2 + (REQ / RPOL) ** 2 * np.sin(y) ** 2); b = -2 * H * np.cos(x) * np.cos(y); c = H * H - REQ * REQ
    r = (-b - np.sqrt(b * b - 4 * a * c)) / (2 * a); sx, sy, sz = r * np.cos(x) * np.cos(y), -r * np.sin(x), r * np.cos(x) * np.sin(y)
    return np.degrees(np.arctan((REQ / RPOL) ** 2 * sz / np.sqrt((H - sx) ** 2 + sy ** 2))), LON - np.degrees(np.arctan(sy / (H - sx)))
PLA, PLO = where()
check("the made-up scan covers the chart", PLA.min() < 30.2 and PLA.max() > 34.6 and PLO.min() < -120.8 and PLO.max() > -115.6, (PLA.min(), PLA.max(), PLO.min(), PLO.max()))
truth = lambda la, lo: 18 + 1.5 * (la - 32) - 0.8 * (lo + 118)   # degrees C
cloud = lambda la, lo: np.sin(9 * la) + np.sin(7 * lo) > 0.4      # about a third of the box
def made(warm=0.0, clouds=True, mask=True, platform="G18", units="K", sweep="x", temps=None, extra=0.0, holes=False, empty=0.0, lake=0.0, at=None, flip=None, dims=True):
    t = truth(PLA, PLO) + warm if temps is None else np.full(PLA.shape, float(temps)); c = cloud(PLA, PLO) if clouds is True else (PLO < clouds) if clouds else np.zeros(PLA.shape, bool)
    t = np.where(c, 2.0, t) + extra; t = np.where((PLA > 32.9) & (PLO > -116.4), t + lake, t); q = np.where(c & mask | holes & cloud(PLA, PLO), 3, 0); b = io.BytesIO()
    raw = np.rint((t + 273.15 - 180) / 0.00244163); raw[:, :int(NX * empty)] = 65535
    with h5py.File(b, "w") as h:
        h.attrs["platform_ID"] = platform; h.attrs["time_coverage_start"] = at or STAMP
        s = h.create_dataset("SST", data=raw.astype("u2"), chunks=(130, 110), compression="gzip"); s.attrs.update(units=units, scale_factor=np.array([0.00244163], "f4"), add_offset=np.array([180.0], "f4"), _FillValue=np.array([65535], "u2"))
        d = h.create_dataset("DQF", data=q.astype("u1"), chunks=(130, 110), compression="gzip"); d.attrs["flag_meanings"] = "good_quality_qf degraded_quality_qf severely_degraded_quality_qf invalid_due_to_unprocessed_qf"
        for n, first, step, size in (("y", Y0, -RAD, NY), ("x", X0, RAD, NX)): v = h.create_dataset(n, data=np.arange(size, dtype="i2")[::-1 if flip == n else 1]); v.make_scale(n); [x.dims["yx".index(n)].attach_scale(v) for x in (s, d) if dims == True]; v.attrs.update(scale_factor=np.array([step], "f8"), add_offset=np.array([first], "f8"))
        p = h.create_dataset("goes_imager_projection", data=0); p.attrs.update(grid_mapping_name="geostationary", sweep_angle_axis=sweep, semi_major_axis=REQ, semi_minor_axis=RPOL, perspective_point_height=HGT, longitude_of_projection_origin=LON)
        if dims == "swapped": [x.dims[k].attach_scale(h[n]) for x in (s, d) for k, n in enumerate("xy")]
    return b.getvalue()
STAMP = "0000-00-00T00:00:00.0Z"   # every made-up file's own time, as long as a real one: fill() writes the hour over it
def stamped(body, day, h):
    assert body.count(STAMP.encode()) <= 1; return body.replace(STAMP.encode(), f"{day}T{h:02d}:00:21.3Z".encode())

class Store(dict):   # a picture put under an hour's name says that hour itself, unless the test gave it another
    def __setitem__(s, k, body): m = A.NAME.search(k); super().__setitem__(k, stamped(body, (dt.date(int(m[1]), 1, 1) + dt.timedelta(days=int(m[2]) - 1)).isoformat(), int(m[3])))
    def update(s, o): [s.__setitem__(k, v) for k, v in o.items()]
STORE, HITS, MODE = Store(), [], {"list": 200, "drop": set(), "sleep": 0, "short": set(), "slow": set()}
class Archive(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def send(self, code, body):
        self.send_response(code); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); k = urllib.parse.unquote(u.path.lstrip("/")); HITS.append((k, self.headers.get("User-Agent", "")))
        with contextlib.suppress(BrokenPipeError, ConnectionError, KeyError):
            if not k:
                if MODE["list"] != 200: return self.send(MODE["list"], b"no")
                q = dict(urllib.parse.parse_qsl(u.query)); return self.send(200, ("<ListBucketResult>" + "".join(f"<Contents><Key>{x}</Key><Size>{len(STORE[x])}</Size></Contents>" for x in sorted(STORE) if x.startswith(q["prefix"])) + "</ListBucketResult>").encode())
            time.sleep(8 if k in MODE["slow"] else MODE["sleep"]); r = re.match(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
            if k in MODE["drop"]: MODE["drop"].discard(k); self.close_connection = True; return   # the connection just ends, once
            if any(k == x for x in MODE["short"]): return self.send(503, b"busy")
            self.send(206, STORE[k][int(r[1]):int(r[2]) + 1])
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Archive); threading.Thread(target=srv.serve_forever, daemon=True).start(); A.HOST = f"http://127.0.0.1:{srv.server_port}/"
def key(day, h, posted=0, late=0):
    d = dt.date.fromisoformat(day); j = f"{d.year}{d.timetuple().tm_yday:03d}"
    return f"ABI-L2-SSTF/{j[:4]}/{j[4:]}/{h:02d}/OR_ABI-L2-SSTF-M6_G18_s{j}{h:02d}00{late:02d}5_e{j}{h:02d}59510_c{j}{h:02d}5958{posted}.nc"
NOW = dt.datetime(2026, 12, 26, 12, tzinfo=dt.timezone.utc); D = "2026-12-25"; GOOD = made(); files = lambda: {k for k, _ in HITS if k}
def fill(day, hours=range(24), body=None):
    for h in hours: STORE[key(day, h)] = body or GOOD
def run(path, have=None, now=NOW, day=D, budget=60):
    HITS.clear()
    try: return A.day(day, str(path), now, budget, have=have)
    except Exception as e: return f"{type(e).__name__}: {e}"

# ---------- 1. a good day ----------
fill(D); STORE[key(D, 5, posted=3)] = made(warm=0.5); STORE[key("2026-12-24", 23)] = GOOD
a = TMP / "a.nc"; r = run(a); hs = A.load(str(a)) if a.exists() else {}
check("1a a whole day is read and closed", isinstance(r, dict) and r["hours"] == 24 and r["final"] and not r["bad"] and r["src"] == "Amazon", r)
la, lo = np.meshgrid(A.LATS, A.LONS, indexing="ij"); c, g = hs[0]
check("1b each cell gets the temperature over it, to the nearest pixel", np.nanmax(np.abs(c - truth(la, lo))[g]) < 0.035 and g.sum() > 10000, np.nanmax(np.abs(c - truth(la, lo))[g]))
check("1c only looks NOAA marks good count", 0.4 < g.mean() < 0.9 and (g == ~cloud(la, lo)).mean() > 0.97, g.mean())
check("1d a newer posting of the same hour is the one read", abs(float(np.nanmedian((hs[5][0] - hs[0][0])[g])) - 0.5) < 0.02 and key(D, 5) not in files())
check("1e one listing, no other day's file, our name on each request", sum(1 for k, _ in HITS if not k) == 1 and all("/359/" in k for k in files()) and all("support@saltwaterdashboard.com" in ua for _, ua in HITS), sorted(files())[:3])
from scipy.io import netcdf_file
f = netcdf_file(str(a), "r", mmap=False); v = {k: np.array(x.data) for k, x in f.variables.items()}; f.close()
mine = GF.day_hours(v["time"].astype(float), D); L = GF.looks_on_grid(v["sea_surface_temperature"].astype(float), v["quality_level"], v["latitude"].astype(float), v["longitude"].astype(float), 30.29, -120.61, 0.02, 212, 242, lambda x: x * 9 / 5 + 32)
check("1f goes_fill.py reads it as the old file: 24 hours, on the sharp map's own cells", G.valid(str(a)) == (True, 24) and mine.all() and v["time"][0] == dt.datetime(2026, 12, 25, tzinfo=dt.timezone.utc).timestamp() and v["time"][5] - v["time"][0] == 5 * 3600 and abs(L[0][::-1][g] - (truth(la, lo)[g] * 1.8 + 32)).max() < 0.12 and np.isfinite(L[0]).sum() == g.sum(), G.valid(str(a)))
r2 = run(a, have=r); check("1g nothing in hand is read again", isinstance(r2, dict) and not files() and r2["hours"] == 24, files())
a.write_bytes(b"broken"); r2 = run(a, have=r); check("1h a damaged copy: all of it again", isinstance(r2, dict) and r2["hours"] == 24 and len(files()) == 24, r2)

# ---------- 2. an hour that is wrong costs that hour ----------
WRONG = {"no cloud mask": (made(mask=False), "masked"), "another satellite": (made(platform="G19"), "GOES-18"), "other units": (made(units="degC"), "units"),
         "another projection": (made(sweep="y"), "projection"), "impossible warmth": (made(extra=30), "range"), "impossible cold": (made(clouds=False, extra=-14.5, holes=True), "range"), "mostly empty": (made(empty=0.7), "of the ocean"),
         "another day's picture": (made(at="2026-12-02T18:00:21.3Z"), "2026-12-02"), "another hour's": (made(at=f"{D}T17:00:21.3Z"), "T17"), "no time of its own": (made(at="?"), "its own time"),
         "south at the top": (made(flip="y"), "order"), "east at the left": (made(flip="x"), "order"), "columns before rows": (made(dims="swapped"), "order"), "not a satellite file": (b"<html>busy</html>" * 900, "")}
for n, (what, (body, say)) in enumerate(WRONG.items()):
    STORE.clear(); fill(D); STORE[key(D, 18)] = body; p = TMP / f"b{n}.nc"; r = run(p)
    check(f"2 {what}: that hour is left out, the day still closes", isinstance(r, dict) and r["hours"] == 23 and len(r["bad"]) == 1 and r["bad"][0].startswith("18:00") and say in r["bad"][0] and 18 not in A.load(str(p)) and r["final"], r)
    HITS.clear(); r2 = run(p, have=r); check(f"2 {what}: not asked for again", isinstance(r2, dict) and not files(), files())
STORE[key(D, 18, posted=5)] = GOOD; r2 = run(p, have=r); check("2g NOAA posts it again: that one is read", isinstance(r2, dict) and r2["hours"] == 24 and files() == {key(D, 18, posted=5)}, (r2, files()))
STORE.clear(); fill(D, body=made(clouds=-116.2)); STORE[key(D, 10)] = made(clouds=-120.0); r = run(TMP / "j.nc")
check("2h an hour that calls far more good than both its neighbors is left out", isinstance(r, dict) and r["hours"] == 23 and list(r["refused"]) == ["10"], r)
STORE.clear(); fill(D, body=made(clouds=-116.2)); fill(D, range(10, 24), made(clouds=-120.0)); r = run(TMP / "k.nc")
check("2i a sky that clears and stays clear is kept", isinstance(r, dict) and r["hours"] == 24, r)

STORE.clear(); fill(D, body=made(clouds=-116.2)); fill(D, (0, 12, 23), made(clouds=-120.0)); fill(D, (22,), b"x" * 5000); r = run(TMP / "l.nc")
check("2j so is one at either end of the day, or beside a missing hour", isinstance(r, dict) and sorted(r["refused"]) == ["0", "12", "22", "23"] and r["hours"] == 20, r)
STORE.clear(); fill(D, body=made(clouds=-116.2)); fill(D, (23,), made(clouds=-120.0)); r = run(TMP / "m.nc"); check("2k the last hour too", isinstance(r, dict) and list(r["refused"]) == ["23"], r)
STORE.clear(); fill(D, body=made(clouds=-117.0, lake=25)); r = run(TMP / "n.nc"); check("2l a hot Salton Sea under coastal cloud refuses nothing", isinstance(r, dict) and r["hours"] == 24 and not r["refused"], r)
STORE.clear(); fill(D, body=made(mask=False)); z = TMP / "o.nc"; r = run(z); check("2m a day with every picture refused: no file, closed", isinstance(r, dict) and r["hours"] == 0 and r["final"] and not z.exists(), r)
r = run(z, have=r); check("2n and none is read again", isinstance(r, dict) and not files(), files())

# ---------- 3. the connection ----------
STORE.clear(); fill(D); MODE["drop"] = {key(D, 7)}; r = run(TMP / "c.nc")
check("3a a dropped connection gets a second try", isinstance(r, dict) and r["hours"] == 24, r)
MODE["short"] = {key(D, 8)}; c = TMP / "d.nc"; r = run(c)
check("3b an hour that won't come: the rest stay, the day stays open", isinstance(r, dict) and r["hours"] == 23 and not r["final"] and not r["refused"], r)
MODE["short"] = set(); r = run(c, have=r); check("3c and only it is read next time", isinstance(r, dict) and r["hours"] == 24 and files() == {key(D, 8)} and r["final"], (r, files()))
MODE["short"] = {key(D, 8)}; end = dt.datetime(2026, 12, 26, tzinfo=dt.timezone.utc); shut = lambda h: run(TMP / f"e{h}.nc", now=end + dt.timedelta(hours=h))["final"]
check("3d an hour lost to the connection keeps the day open (5c and 5d: how long)", (shut(31), shut(71)) == (False, False)); MODE["short"] = set()
check("3d2 a whole day closes 6 hours after its end, not sooner", (shut(5), shut(7)) == (False, True)); STORE.pop(key(D, 8))
check("3d3 an hour NOAA never posted: 30 hours", (shut(29), shut(31)) == (False, True))
STORE.clear(); fill("2026-12-26", range(11)); r = run(TMP / "f.nc", day="2026-12-26"); check("3e today: the hours there are, and it stays open", isinstance(r, dict) and r["hours"] == 11 and not r["final"], r)
STORE.clear(); fill(D); MODE["sleep"] = 1.0; t = time.monotonic(); r = run(TMP / "g.nc", budget=5); t = time.monotonic() - t; MODE["sleep"] = 0
check("3f a slow archive ends at the budget", t < 9 and (isinstance(r, str) or not r["final"]), (t, r))
MODE["list"] = 503; r = run(TMP / "h.nc")
check("3g no listing: an error, no file", isinstance(r, str) and not (TMP / "h.nc").exists(), r); MODE["list"] = 200
real = A.read_file; bomb = made(temps=21.0, clouds=-120.0); STORE[key(D, 4)] = bomb
def crash(f, *a):
    c, g = real(f, *a)
    if abs(np.nanmedian(c) - 21.0) < 0.01: os._exit(9)
    return c, g
A.read_file = crash; r = run(TMP / "i.nc"); A.read_file = real
check("3h a file that crashes the reader costs itself alone", isinstance(r, dict) and r["hours"] == 23 and list(r["refused"]) == ["4"], r)

MODE["sleep"] = 1.0; t = run(TMP / "g3.nc", budget=5, now=end + dt.timedelta(hours=40)); MODE["sleep"] = 0
check("3i a day cut short by the clock stays open past 30 hours", isinstance(t, str) or not t["final"], t)
STORE.clear(); fill(D); keep_s, A.FILE_S = A.FILE_S, 1; MODE["slow"] = {key(D, 3)}; t0 = time.monotonic(); r = run(TMP / "q.nc"); t0 = time.monotonic() - t0; A.FILE_S = keep_s; MODE["slow"] = set()
check("3j one stuck file stops at its own limit and the rest come", isinstance(r, dict) and r["hours"] == 23 and "03:00 too slow" in r["bad"] and not r["refused"] and t0 < 15, (t0, r))

# ---------- 4. goes.py ----------
def folder(days, old=(), warm=0.0, share=1.0):
    d = pathlib.Path(tempfile.mkdtemp(dir=TMP)); (d / "m_l3s.csv").write_text("time,x\nUTC,\n" + "".join(f"{x}T12:00:00Z,1\n" for x in days)); st = {}
    for x in old:
        ok = ~cloud(la, lo); rough = warm * np.sin(40 * la) * np.sign(np.sin(31 * lo)); A.save(str(d / f"goes_{x}.nc"), x, {h: ((truth(la, lo) + 0.3 + rough).astype("f4"), ok if share == 1.0 else ~ok if share == 0 else ok & False) for h in range(24)}); st[x] = {"final": True, "hours": 24}
    (d / "goes_status.json").write_text(json.dumps(st)); return d
pfeg = []
def getter(u, path, timeout): pfeg.append(u); return False, "HTTP 403"
def build(d, now=NOW, dead=(), budget=150):
    HITS.clear(); pfeg.clear(); o = io.StringIO()
    with contextlib.redirect_stdout(o): rep = G.fetch_days(now=now, folder=str(d), getter=getter, dead=set(dead), budget=budget)
    return rep, o.getvalue(), json.loads((d / "goes_status.json").read_text())
STORE.clear(); [fill(x) for x in ("2026-12-23", "2026-12-24", D, "2026-12-26")]; days = ["2026-12-24", D]
for v in (None, "0", ""):
    if v is not None: os.environ["SFC_GOES_AWS"] = v
    rep, out, st = build(folder(days)); check(f"4a off ({v!r}): the old requests, none to Amazon", len(pfeg) == 2 and not HITS and "proof" not in rep, (pfeg, len(HITS)))
os.environ["SFC_GOES_AWS"] = "1"
d = folder(days, old=days[:1]); rep, out, st = build(d, dead={G.HOST})
check("4b on: compared with the old source, then used, even when that server is down", not pfeg and st[D].get("src") == "Amazon" and st[D]["final"] and json.loads((d / "goes_aws.json").read_text()).get("same") is True and "::warning" not in out, (rep, out))
check("4c the old source's closed day is kept as it is", rep["kept"] == days[:1] and "src" not in st[days[0]], rep)
rep, out, st = build(d); check("4d the next build asks nothing", not HITS and not pfeg and sorted(rep["kept"]) == days, rep)
for what, kw in (("colder and warmer by turns", {"warm": 2.0}), ("sees other water", {"share": 0}), ("all cloud in the old one", {"share": None})):
    d = folder(["2026-12-23"] + days, old=["2026-12-23", "2026-12-24"], **kw); rep, out, st = build(d); p = json.loads((d / "goes_aws.json").read_text())
    want = None if kw.get("share", 1) is None else False
    if want is False:
        check(f"4e {what}: not used, a warning, nobody else asked", p.get("same") is False and D not in st and not pfeg and "::warning" in out and not (d / f"goes_{D}.nc").exists(), (p, out))
        rep, out, st = build(d); check(f"4f {what}: the comparison isn't made again", not HITS and not pfeg and D not in st, HITS[:2])
    else: check(f"4g {what}, nothing in common: can't say, so not used, a warning, and the old source is asked for one more day to compare", p.get("same") is None and D not in {x for x in st if st[x].get("src") == "Amazon"} and "::warning" in out and len(pfeg) == 1 and D in pfeg[0], (p, pfeg, out))
MODE["list"] = 503; d = folder(days, old=days[:1]); rep, out, st = build(d); check("4h Amazon down on the first build: nothing used, nothing decided, nobody else asked", not pfeg and D not in st and "same" not in json.loads((d / "goes_aws.json").read_text()) and len(rep["failed"]) == 1, (rep, out)); MODE["list"] = 200
rep, out, st = build(d); check("4i and the next build compares and uses it", st.get(D, {}).get("src") == "Amazon", (rep, out))
d = folder(days); rep, out, st = build(d); check("4j no old day to compare with: not used, and the old source is asked for one day, the newest closed one", not st and not HITS and len(pfeg) == 1 and D in pfeg[0] and "no old day" in out and "::warning" in out, (pfeg, out))
def gives(u, path, timeout): pfeg.append(u); x = re.search(r"2026-\d\d-\d\d", u)[0]; A.save(path, x, {h: ((truth(la, lo) + 0.3).astype("f4"), ~cloud(la, lo)) for h in range(24)}); return True, 24
refuses, getter = getter, gives; rep, out, st = build(d); getter = refuses; check("4j2 it comes, and is in the map as the old source's", len(pfeg) == 1 and st[D]["final"] and "src" not in st[D] and not HITS, (pfeg, st))
rep, out, st = build(d); check("4j3 the next build compares with it, uses Amazon for the rest, and the old source hears nothing more", not pfeg and st["2026-12-24"].get("src") == "Amazon" and "src" not in st[D], (pfeg, st, out))
d = folder(days); (d / "goes_status.json").write_text("{}"); rep, out, st = build(d, dead={G.HOST}); check("4j4 not when that server failed earlier in the build", not pfeg and not HITS, pfeg)
d = folder(days); rep, out, st = build(d, budget=5); check("4k no time left: skipped, nobody asked", not HITS and not pfeg and len(rep["failed"]) == 2, rep)
d = folder(days, old=days[:1], warm=0.9); rep, out, st = build(d); p = json.loads((d / "goes_aws.json").read_text())["days"].get(days[0], {}); check("4n half a degree C apart in the middle is too much", 0.4 < p.get("middle_C", 0) < 0.7 and p["same"] is False and D not in st and "goes_%s.nc" % D not in os.listdir(d), p)
d = folder(["2026-12-23"] + days, old=["2026-12-23", "2026-12-24"]); far = folder(days, old=["2026-12-24"], warm=2.0); (d / "goes_2026-12-24.nc").write_bytes((far / "goes_2026-12-24.nc").read_bytes()); rep, out, st = build(d)
check("4o one odd day doesn't rule Amazon out when the next agrees", json.loads((d / "goes_aws.json").read_text())["same"] is True and st.get(D, {}).get("src") == "Amazon", out)
gone = {k: STORE.pop(k) for k in list(STORE) if "/358/" in k}; d = folder(["2026-12-23"] + days, old=["2026-12-23", "2026-12-24"]); rep, out, st = build(d); STORE.update(gone)
check("4p a day Amazon doesn't have: the other old day decides", st.get(D, {}).get("src") == "Amazon", out)
d = folder(days, old=days); st0 = json.loads((d / "goes_status.json").read_text()); st0[D]["final"] = False; (d / "goes_status.json").write_text(json.dumps(st0)); MODE["short"] = {key(D, h) for h in range(3, 24)}
rep, out, st = build(d); MODE["short"] = set(); check("4q a bad connection never swaps the old source's open day for one with fewer hours", G.valid(str(d / f"goes_{D}.nc")) == (True, 24) and not st[D]["final"] and "src" not in st[D], (rep, st))
rep, out, st = build(d); x = A.load(str(d / f"goes_{D}.nc"))[0][0]; check("4r then Amazon's replaces it whole, never a mix", st[D].get("src") == "Amazon" and st[D]["final"] and max(abs(float(np.nanmedian((c - truth(la, lo))[~cloud(la, lo)]))) for c, _ in A.load(str(d / f"goes_{D}.nc")).values()) < 0.05, st)
STORE.update({key(D, h): made(mask=False) for h in range(24)}); d = folder(days, old=days[:1]); build(d); rep, out, st = build(d); fill(D); check("4s a closed day without a usable picture isn't asked for again", not HITS and st[D]["hours"] == 0, (HITS[:2], st))
d = folder(days, old=days[:1]); (d / "goes_2026-12-24.nc").write_bytes(b"broken"); HITS.clear(); ok, why = A.prove_days(str(d), ["2026-12-24"], NOW, 60); check("4s2 a broken old copy is seen before anything is fetched for it", not ok and not HITS, (ok, why, len(HITS)))
d = folder(days, old=days[:1]); (d / "goes_aws.json").write_text('{"v": %d,' % A.PROOF + ' "days": {"2026-12-24": null}}'); rep, out, st = build(d); check("4t a damaged comparison file: compared again", st.get(D, {}).get("src") == "Amazon", out)
d = folder(days, old=days[:1]); real = A.day; A.day = lambda *a, **k: 1 / 0; rep, out, st = build(d); (d / "goes_aws.json").write_text('{"v": %d,' % A.PROOF + ' "days": {}, "same": true}'); rep, out, st = build(d); A.day = real
check("4u any fault in it costs the day, never the build", [x[0] for x in rep["failed"]] == [D] and "zero" in rep["failed"][0][1], rep)
caps = []; A.day = lambda d_, p_, n_, b_, **k: caps.append(b_) or {"src": "Amazon", "hours": 0, "refused": {}, "bad": [], "final": False}; build(d); A.day = real; check("4v a day gets at most FILE_S", caps and max(caps) <= G.FILE_S, caps)
hold = sys.modules["goes_aws"]; sys.modules["goes_aws"] = None; os.environ["SFC_GOES_AWS"] = "0"; rep, out, st = build(folder(days)); n0 = len(pfeg); os.environ["SFC_GOES_AWS"] = "1"; rep, out, st = build(folder(days)); sys.modules["goes_aws"] = hold
check("4w goes_aws.py itself broken: off, the old source as ever; on, a warning and nobody asked", n0 == 2 and not pfeg and "::warning" in out, (n0, pfeg, out))
def part(n, **k):   # the old source's copy of D, still open, with n hours
    d = folder(["2026-12-23"] + days, old=["2026-12-23"] + days, **k); hs = A.load(str(d / f"goes_{D}.nc")); A.save(str(d / f"goes_{D}.nc"), D, {h: hs[h] for h in range(n)})
    st = json.loads((d / "goes_status.json").read_text()); st[D] = {"final": False, "hours": n}; (d / "goes_status.json").write_text(json.dumps(st)); (d / "goes_aws.json").write_text('{"v": %d,' % A.PROOF + ' "days": {}, "same": true}'); return d
off = {h: STORE.pop(key(D, h)) for h in range(24)}; d = part(20); rep, out, st = build(d, now=NOW + dt.timedelta(hours=24)); check("5a an empty listing deletes and closes nothing", G.valid(str(d / f"goes_{D}.nc")) == (True, 20) and not st[D]["final"], (rep, st))
STORE.update({key(D, h): GOOD for h in range(3)}); d = part(20); rep, out, st = build(d, now=NOW + dt.timedelta(hours=24)); check("5b nor does a listing with fewer hours than the old copy", G.valid(str(d / f"goes_{D}.nc")) == (True, 20) and "src" not in st[D] and st[D]["final"], (rep, st))
fill(D); far = NOW + dt.timedelta(hours=100); MODE["short"] = {key(D, 8)}; q = TMP / "u.nc"; r = run(q, now=far); check("5c a day long over isn't closed on its first bad try", not r["final"] and r["hours"] == 23, r)
r2 = run(q, have=r, now=far); check("5d but on its second", r2["final"], r2); q.write_bytes(b"broken"); r = run(q, have=r); check("5e a damaged copy and a lost hour: the hours that came are kept", isinstance(r, dict) and r["hours"] == 23 and G.valid(str(q)) == (True, 23), r); MODE["short"] = set()
real = A.np.savez
def full(*a, **k): raise OSError(28, "No space left on device")
A.np.savez = full; r = run(TMP / "w.nc"); A.np.savez = real; check("5e2 a full disk refuses no hour", isinstance(r, str) or not r["refused"], r)
old = {"final": False, "hours": 24}; q = TMP / "x.nc"; q.write_bytes((part(24) / f"goes_{D}.nc").read_bytes()); MODE["short"] = {key(D, 8)}; STORE[key(D, 9)] = made(mask=False); seq = []
for h in (14, 42, 80): old = run(q, have=old, now=end + dt.timedelta(hours=h)); seq.append((old["final"], old["hours"], key(D, 9) in files()))
MODE["short"] = set(); fill(D); check("5e3 the old source's copy kept over a failing hour closes too, and remembers what was refused", seq == [(False, 24, True), (False, 24, False), (True, 24, False)] and "src" not in old, seq)
STORE.clear(); fill(D, range(22), made(clouds=-116.2)); fill(D, (22,), made(clouds=-120.0)); q = TMP / "y.nc"; r = run(q, now=end - dt.timedelta(minutes=30)); n0 = r["hours"]; r = run(q, have=r, now=end + dt.timedelta(hours=31))
check("5e4 an hour refused once the day is over leaves the file too", n0 == 23 and r["hours"] == 22 and sorted(A.load(str(q))) == list(range(22)), (n0, r)); STORE.clear(); fill(D)
few = {h: (truth(la, lo).astype("f4"), A.SEA & (np.cumsum(A.SEA).reshape(A.SEA.shape) <= 150)) for h in range(24)}; A.save(str(TMP / "few.nc"), D, few); p = A.prove(str(TMP / "few.nc"), str(TMP / "few.nc")); check("5f too few looks an hour to match: can't say", p["same"] is None, p)
lake = {h: (truth(la, lo).astype("f4"), ~A.SEA) for h in range(24)}; A.save(str(TMP / "lake.nc"), D, lake); p = A.prove(str(TMP / "lake.nc"), str(TMP / "lake.nc")); check("5g lakes and land don't count in the comparison", p["same"] is None and not p["both"], p)
T = "2026-12-26"; fill(T, range(10), made(clouds=-116.2)); fill(T, range(10, 12), made(clouds=-120.0)); q = TMP / "v.nc"; r = None
for n in (10, 11, 12):
    more = {k: STORE.pop(k) for k in [key(T, h) for h in range(n, 24)] if k in STORE}; r = run(q, have=r, day=T); STORE.update(more)
check("5h a sky that clears today keeps its newest hour until there's a later one to judge it by", r["hours"] == 12 and not r["refused"], r)
q = TMP / "v2.nc"; more = {k: STORE.pop(k) for k in (key(T, 11), key(T, 12), key(T, 13)) if k in STORE}; fill(T, (13,), made(clouds=-120.0)); r = run(q, day=T); check("5h2 nor is a clearing judged while the hours after it aren't in", r["hours"] == 12 and not r["refused"], r); STORE.update(more)
gone = {k: STORE.pop(k) for k in list(STORE) if "/357/" in k or "/358/" in k}; fill("2026-12-22"); d = folder(["2026-12-22", "2026-12-23"] + days, old=["2026-12-22", "2026-12-23", "2026-12-24"]); rep, out, st = build(d); STORE.update(gone); check("5h3 two old days Amazon doesn't have: a third decides", st.get(D, {}).get("src") == "Amazon", out)
d = folder(days, old=days[:1]); st0 = json.loads((d / "goes_status.json").read_text()); st0[days[0]]["src"] = "Amazon"; (d / "goes_status.json").write_text(json.dumps(st0)); rep, out, st = build(d); check("5i Amazon's own day is never the one compared with", "no old day" in out, out)
seen = []; real = A.day; A.day = lambda d_, *a, **k: seen.append(d_) or real(d_, *a, **k); d = folder(["2026-12-23"] + days); (d / "goes_aws.json").write_text('{"v": %d,' % A.PROOF + ' "days": {}, "same": true}'); build(d); check("5j newest day first", seen == sorted(seen, reverse=True) and len(seen) == 3, seen)
caps = []; A.day = lambda d_, p_, n_, b_, **k: caps.append(b_) or 1 / 0; build(folder(days, old=days[:1])); A.day = real; check("5k the comparison gets at most PROVE_S", caps and caps[0] <= A.PROVE_S, caps)
aside = lambda d, x=D: d / f"goes_{x}.amazon.nc"
STORE.clear(); [fill(x) for x in ("2026-12-23", "2026-12-24", D, "2026-12-26")]
MODE["short"] = {key("2026-12-24", h) for h in range(1, 24)}; d = folder(days, old=days[:1]); rep, out, st = build(d); MODE["short"] = set(); p = json.loads((d / "goes_aws.json").read_text())
check("6a one hour of the old day came: nothing is decided, nothing used", "same" not in p and not p["days"] and D not in st and not pfeg and "::warning" in out, (p, out))
rep, out, st = build(d); check("6a2 and the next build decides", st.get(D, {}).get("src") == "Amazon", out)
for h in range(1, 24): fill("2026-12-24", (h,), made(mask=False))
d = folder(days, old=days[:1]); rep, out, st = build(d); p = json.loads((d / "goes_aws.json").read_text()); check("6b one usable hour of 24: its share is counted over the whole day, so it doesn't pass", p["days"]["2026-12-24"]["same"] is False and p["days"]["2026-12-24"]["seen"] < 0.06 and D not in st, (p, out)); fill("2026-12-24")
def used():
    d = folder(days, old=days[:1]); build(d); assert json.loads((d / "goes_status.json").read_text())[D]["src"] == "Amazon"; return d
d = used(); os.environ["SFC_GOES_AWS"] = "0"; rep, out, st = build(d); os.environ["SFC_GOES_AWS"] = "1"
check("6c switched off: Amazon's looks leave the map at once, the old source is asked for that day alone and keeps its own", not (d / f"goes_{D}.nc").exists() and D not in st and len(pfeg) == 1 and D in pfeg[0] and rep["kept"] == days[:1] and not HITS, (st, pfeg))
d = used(); (d / "goes_aws.json").write_text('{"v": %d,' % A.PROOF + ' "days": {"2026-12-24": {"same": false}}, "same": false}'); rep, out, st = build(d)
check("6d the comparison says no: the same, and nobody is asked", not (d / f"goes_{D}.nc").exists() and D not in st and not pfeg and not HITS and (d / "goes_2026-12-24.nc").exists(), st)
d = used(); (d / "goes_aws.json").write_text('{"v": %d,' % A.PROOF + ' "days": {}}'); MODE["list"] = 503; rep, out, st = build(d); MODE["list"] = 200; check("6e the answer is lost and can't be had again yet: Amazon's looks leave the map until it is", not (d / f"goes_{D}.nc").exists() and D not in st and not pfeg, (st, out))
rep, out, st = build(d); check("6e2 and come back with it", st.get(D, {}).get("src") == "Amazon", out)
x = "2026-12-24"; MODE["short"] = {key(x, h) for h in range(3, 24)}; d = folder(days, old=days[:1], warm=2.0); [build(d) for _ in range(3)]; MODE["short"] = set(); (d / f"goes_{x}.nc").unlink(); st0 = json.loads((d / "goes_status.json").read_text()); st0.pop(x); (d / "goes_status.json").write_text(json.dumps(st0))
rep, out, st = build(d); check("6e3 the only old day aged out without a comparison: still not used", not any(v.get("src") == "Amazon" for v in st.values()) and len(pfeg) == 1, (st, pfeg, out))
d = part(24); MODE["short"] = {key(D, 8)}; build(d, now=end + dt.timedelta(hours=8)); n1 = len(files()); rep, out, st = build(d, now=end + dt.timedelta(hours=11)); n2 = files()
check("6f one hour won't come and the old source's copy stays: the 23 that came aren't read again", n1 == 24 and n2 == {key(D, 8)} and "src" not in st[D] and G.valid(str(d / f"goes_{D}.nc")) == (True, 24) and G.valid(str(aside(d))) == (True, 23), (n1, n2, st[D]))
MODE["short"] = set(); rep, out, st = build(d, now=end + dt.timedelta(hours=14)); check("6g when it comes, Amazon's day is whole and its helper file goes", files() == {key(D, 8)} and st[D]["src"] == "Amazon" and G.valid(str(d / f"goes_{D}.nc")) == (True, 24) and not aside(d).exists(), (files(), st))
d = part(24); MODE["short"] = {key(D, 8)}; build(d, now=end + dt.timedelta(hours=8)); MODE["short"] = set(); st0 = json.loads((d / "goes_status.json").read_text()); st0[D]["final"] = True; (d / "goes_status.json").write_text(json.dumps(st0)); os.environ["SFC_GOES_AWS"] = "0"; rep, out, st = build(d, now=end + dt.timedelta(hours=8)); os.environ["SFC_GOES_AWS"] = "1"
check("6h switched off: the helper goes, and a day Amazon's rules closed is asked for by the old source's own", not aside(d).exists() and (d / f"goes_{D}.nc").exists() and len(pfeg) == 1 and D in pfeg[0], (pfeg, st))
aside(d, "2026-12-01").write_bytes(b"x"); aside(d).write_bytes(b"broken"); G.prune(NOW, str(d)); check("6i an old helper file is cleared away", not aside(d, "2026-12-01").exists() and aside(d).exists())
MODE["short"] = {key("2026-12-24", 8)}; d = folder(days, old=days[:1]); rep, out, st = build(d); check("6j one hour of the old day never comes: the other 23 agree over most of its water, so it's decided", st.get(D, {}).get("src") == "Amazon", out)
d = folder(days, old=days[:1], warm=2.0); rep, out, st = build(d); p = json.loads((d / "goes_aws.json").read_text()); check("6k ... and when they disagree that day counts as a no, not as one that never came", p["days"]["2026-12-24"]["same"] is False and D not in st, (p, out)); MODE["short"] = set()
three = ["2026-12-22", "2026-12-23", "2026-12-24"]; fill(three[0]); d = folder(three + [D], old=three); far = folder(three, old=three[1:], warm=2.0); [(d / f"goes_{x}.nc").write_bytes((far / f"goes_{x}.nc").read_bytes()) for x in three[1:]]
rep, out, st = build(d); check("6l two days that disagree and a third not looked at: no answer yet", "same" not in json.loads((d / "goes_aws.json").read_text()) and D not in st and "::warning" in out, out)
rep, out, st = build(d); check("6l2 the third agrees in the next build: used", st.get(D, {}).get("src") == "Amazon", out)
MODE["short"] = {key(x, h) for x in three[1:] for h in range(3, 24)}; d = folder(three + [D], old=three); rep, out, st = build(d); MODE["short"] = set(); check("6l3 two days that mostly didn't come don't keep a whole third from deciding", st.get(D, {}).get("src") == "Amazon", out)
d = used(); (d / "goes_status.json").write_text("{broken"); os.environ["SFC_GOES_AWS"] = "0"; rep, out, st = build(d); os.environ["SFC_GOES_AWS"] = "1"
check("6m switched off with its list of days unreadable: Amazon's file is known by itself, the old source's stays", not (d / f"goes_{D}.nc").exists() and (d / "goes_2026-12-24.nc").exists() and len(pfeg) == 2, (os.listdir(d), pfeg))
d = folder(days, old=days[:1], warm=2.0); rep, out, st = build(d); check("6n one day that disagrees, alone: not used, but no final no", "same" not in json.loads((d / "goes_aws.json").read_text()) and D not in st and "::warning" in out and len(pfeg) == 1, (pfeg, out))
getter = gives; build(d); getter = refuses; rep, out, st = build(d); p = json.loads((d / "goes_aws.json").read_text()); check("6n2 the next old day agrees: that decides", p.get("same") is True, p)
d = used(); (d / "goes_status.json").write_text(json.dumps({x: {"final": True, "hours": 24} for x in days})); (d / "goes_aws.json").unlink(); (d / f"goes_{days[0]}.nc").unlink(); rep, out, st = build(d); check("6o Amazon's own file is never compared with itself, whatever the list of days calls it", "same" not in (json.loads((d / "goes_aws.json").read_text()) if (d / "goes_aws.json").exists() else {}) and not (d / f"goes_{D}.nc").exists(), (st, out))
d = folder(["2026-12-23"] + days, old=["2026-12-24"], warm=2.0); build(d); far = folder(days, old=["2026-12-23"], warm=2.0); (d / "goes_2026-12-23.nc").write_bytes((far / "goes_2026-12-23.nc").read_bytes()); st0 = json.loads((d / "goes_status.json").read_text()); st0["2026-12-23"] = {"final": True, "hours": 24}; (d / "goes_status.json").write_text(json.dumps(st0)); build(d); p = json.loads((d / "goes_aws.json").read_text()); rep, out, st = build(d)
check("6n3 a second day that disagrees makes it a final no, and nobody is asked again", p.get("same") is False and not pfeg and not HITS and D not in st, (p, pfeg))
d = used(); (d / "goes_status.json").write_text(json.dumps({days[0]: {"final": True, "hours": 24}, D: {"final": False, "hours": 24, "tried": True}})); (d / "goes_aws.json").unlink(); (d / f"goes_{days[0]}.nc").write_bytes(b"broken"); rep, out, st = build(d); check("6o2 nor does its file of a day still open stay without a comparison", not (d / f"goes_{D}.nc").exists() and "NOT used" in out, (st, out))
for odd in (None, "x", [1]):
    d = folder(days); (d / "goes_status.json").write_text(json.dumps({D: odd})); os.environ["SFC_GOES_AWS"] = "0"
    try: rep, out, st = build(d); ok = len(pfeg) == 2
    except Exception as e: ok = False  # noqa: BLE001
    os.environ["SFC_GOES_AWS"] = "1"; check(f"6p2 a day whose record is {odd!r} is asked for again", ok)
def redate(p, day, hours):   # some hours of a kept file are really another day's
    f = netcdf_file(str(p), "a", mmap=False); t = f.variables["time"]; v = np.array(t.data); v[hours] -= 23 * 86400; t[:] = v; f.close()
STORE.clear(); [fill(x) for x in ("2026-12-23", "2026-12-24", D, "2026-12-26")]; q = TMP / "z.nc"; MODE["short"] = {key(D, 8)}; r = run(q); redate(q, D, [2, 3]); MODE["short"] = set(); r = run(q, have=r)
check("6r hours of another date in a kept file aren't taken for this day's: read again", files() == {key(D, h) for h in (2, 3, 8)} and r["hours"] == 24, (files(), r))
d = folder(days, old=days[:1]); redate(d / f"goes_{days[0]}.nc", days[0], list(range(24))); rep, out, st = build(d); check("6r2 nor are they compared", D not in st and not json.loads((d / "goes_aws.json").read_text())["days"].get(days[0], {}).get("same"), (st, out))
d = used(); (d / "goes_status.json").write_text("[]"); os.environ["SFC_GOES_AWS"] = "0"; rep, out, st = build(d); os.environ["SFC_GOES_AWS"] = "1"; check("6p a list of days that isn't one: started again", not (d / f"goes_{D}.nc").exists() and len(pfeg) == 2, pfeg)
for old_say in (True, False):   # what the first version of the comparison saved, by looser rules
    d = folder(days, old=days[:1], warm=2.0 if old_say else 0.0); (d / "goes_aws.json").write_text(json.dumps({"v": 1, "days": {"2026-12-24": {"same": old_say}}, "same": old_say})); rep, out, st = build(d)
    check(f"6q an earlier version's saved {'yes' if old_say else 'no'} isn't believed: compared again", (st.get(D, {}).get("src") == "Amazon") == (not old_say) and json.loads((d / "goes_aws.json").read_text())["days"]["2026-12-24"].get("both"), (st, out))
os.environ["SFC_GOES"] = "0"; rep, out, st = build(folder(days)); check("4l SFC_GOES=0 still turns it all off", not HITS and not pfeg and "skipped" in rep, rep); del os.environ["SFC_GOES"], os.environ["SFC_GOES_AWS"]
# a time limit that rings while the pool starts a reader leaves one the pool never hears of, and the build waits for it for good
early = f"""import signal, sys, datetime as dt, numpy as np, multiprocessing.context as C; sys.path.insert(0, {str(ROOT / "pipeline")!r})
start_ = C.ForkProcess.start
def start(self):
    start_(self)
    if signal.getitimer(signal.ITIMER_REAL)[0]: signal.raise_signal(signal.SIGALRM)   # a time limit is set: let it ring here
C.ForkProcess.start = start
import goes_aws as A
A.listing = lambda *a: {{h: (A.PRODUCT + f"/2026/359/{{h:02d}}/OR_ABI-L2-SSTF-M6_G18_s2026359{{h:02d}}00205_e20263592359510_c20263592359580.nc", 9) for h in range(24)}}
A.read_file = lambda f, at=None: (np.full((len(A.LATS), len(A.LONS)), 15.0, "f4"), np.ones((len(A.LATS), len(A.LONS)), bool))
print(A.day("2026-12-25", "early.nc", dt.datetime(2026, 12, 27, tzinfo=dt.timezone.utc), 60)["hours"])
"""
try: r = subprocess.run([sys.executable, "-c", early], cwd=TMP, capture_output=True, text=True, timeout=25); say = (r.returncode, r.stdout.strip(), r.stderr[-300:])
except subprocess.TimeoutExpired: say = "still there after 25 s"
check("7 no time limit rings while the readers are being started: all read, and the build exits", say[:2] == (0, "24"), say)
s = (ROOT / "pipeline" / "goes_aws.py").read_text(); check("4m no West Coast server in it", "pfeg" not in s and "upwell" not in s)
print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' failed: ' + '; '.join(fails)}"); sys.exit(1 if fails else 0)
