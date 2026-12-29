"""NASA's copy of NOAA's sharp map when NOAA's server fails (pipeline/l3s_nasa.py; the spec's "NASA's copy of the sharp map: the
requirement", Dec 22, 2026). No network: made-up files as NASA's catalog describes them (packed kelvin, 90 N going south) and a fake NASA.
What this can't prove is that NASA's real files look like this: `l3s_nasa.py --probe` does that on GitHub before the switch goes on.
    python3 tools/test_l3s_nasa.py"""
import contextlib, datetime as dt, io, json, os, pathlib, re, shutil, sys, tempfile, urllib.error, urllib.parse
import h5py, numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"; sys.path.insert(0, str(PIPE))
work = pathlib.Path(tempfile.mkdtemp()); os.environ.update(SFC_REQ_LOG=str(work / "req.log"), SFC_DEAD_FILE=str(work / "dead"), SFC_GOES="0"); os.chdir(work)
import fetch, heads, l3s_nasa as N, ndbc, pace, polite
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:500]}"));  fails.extend([] if ok else [name])
NOW = fetch.NOW.replace(hour=20) if fetch.NOW.hour >= 20 else fetch.NOW; D0 = NOW.date()
day = lambda n: f"{(D0 - dt.timedelta(days=n)).isoformat()}T12:00:00Z"
NY, NX = N.I1 - N.I0 + 1, N.J1 - N.J0 + 1
USER, PW = "kuser", "s3cret-pw"

def temps(d): return 15.0 + int(d[8:10]) / 10 + np.linspace(0, 2, NX)[None, :] + np.linspace(1, 0, NY)[:, None]   # C, north row first
def nc(path, d, unit="kelvin", flip=False, wrong_day=False, hot=False, warm=0, size=0, swap=False):
    with h5py.File(path, "w") as f:
        la = 89.99 - .02 * np.arange(N.I0, N.I1 + 1); lo = -179.99 + .02 * np.arange(N.J0, N.J1 + 1)
        f["lat"] = (-la if flip else la).astype("f4"); f["lon"] = lo.astype("f4")
        t = dt.datetime.fromisoformat(d.replace("Z", "+00:00")) - dt.timedelta(days=1 if wrong_day else 0)
        f["time"] = np.array([(t - dt.datetime(1981, 1, 1, tzinfo=dt.timezone.utc)).total_seconds()], "i4"); f["time"].attrs["units"] = "seconds since 1981-01-01 00:00:00"
        c = temps(d) + (40 if hot else 0) + warm; raw = np.rint(c / .01).astype("i2"); raw[0, 0] = -32768
        q = np.full((NY, NX), 5, "i1"); q[:, :10] = 2; q[0, 0] = -128; raw, q = (raw.T, q.T) if swap else (raw, q)
        s = f.create_dataset("sea_surface_temperature", data=raw[None], compression="gzip")
        s.attrs.update(units=unit, scale_factor=np.array([.01], "f4"), add_offset=np.array([273.15], "f4"), _FillValue=np.array([-32768], "i2"))
        f.create_dataset("quality_level", data=q[None])

class Nasa:
    """NASA's catalog, login and OPeNDAP: `days` listed (days ago), `kw(day)` how a day's file is wrong, `bad` an HTTP error per host."""
    def __init__(s, days=range(1, 8), kw=lambda d: {}, bad=None, upd="a"): s.days, s.kw, s.bad, s.upd, s.log = days, kw, bad or {}, upd, []
    def __call__(s, req, timeout):
        u = req.full_url; h = urllib.parse.urlsplit(u).hostname; s.log.append((h, u, dict(req.header_items())))
        if h in s.bad:
            if s.bad[h] == "slow": raise TimeoutError("The read operation timed out")
            raise urllib.error.HTTPError(u, s.bad[h], f"no {PW}", {}, None)
        if h == "cmr.earthdata.nasa.gov":
            items = []
            for n in s.days:
                name = f"{day(n)[:10].replace('-', '')}120000-STAR-L3S_GHRSST-SSTsubskin-LEO_Daily-ACSPO_V2.81-v02.0-fv01.0"
                items.append({"umm": {"GranuleUR": name, "ProviderDates": [{"Type": "Update", "Date": day(n) + (s.upd(n) if callable(s.upd) else s.upd)}],
                                      "RelatedUrls": [{"Type": "no address"}, "?", {"URL": None}, {"URL": "https://archive.podaac.earthdata.nasa.gov/x/" + name + ".nc"}, {"URL": "https://opendap.earthdata.nasa.gov/collections/C1/granules/" + name}]}})
            return io.BytesIO(json.dumps({"items": items}).encode())
        if h == "urs.earthdata.nasa.gov": return io.BytesIO(b'{"access_token":"tok123"}')
        d = re.search(r"/(\d{4})(\d\d)(\d\d)120000", u); d = f"{d[1]}-{d[2]}-{d[3]}T12:00:00Z"; nc("x.nc4", d, **s.kw(d)); return io.BytesIO(open("x.nc4", "rb").read())
    hosts = lambda s: [h.split(".")[0] for h, *_ in s.log]

def noaa_csv(path, newest, n=6):   # what NOAA's ERDDAP gives, for the same water
    nc("y.nc4", day(newest)); L = [N.HEADER]
    for k in range(newest + n - 1, newest - 1, -1): nc("y.nc4", day(k)); L.append("".join(N.read_day("y.nc4", day(k))))
    open(path, "w").write("".join(L))
os.makedirs("src"); [noaa_csv(f"src/noaa{k}.csv", k) for k in (1, 2, 3, 5)]
STAMP = fetch.EXPECT
def small(name, path):
    h = STAMP[name]; rows = []
    for k in range(120):
        t = (NOW - dt.timedelta(hours=k)).strftime("%Y-%m-%dT%H:00:00Z"); rows.append(",".join({"time": t, "station": "46025", "station_name": "B", "WTMP": "16.0"}.get(c, "1") for c in h))
    open(path, "w").write(",".join(h) + "\n" + "," * (len(h) - 1) + "\n" + "\n".join(rows) + "\n")
[small(k, f"src/{k}.csv") for k in STAMP if k != "m_l3s"]

def run(nasa, switch="1", noaa=None, copy=None, age_h=5, st=None, login=True, blend="0", keep=False):
    """fetch.main() with NOAA's sharp map failing (noaa=None) or giving a copy whose newest day is `noaa` days ago; `copy` the copy in hand."""
    if not keep:
        shutil.rmtree("in", ignore_errors=True); os.mkdir("in"); s = {}
        if copy: shutil.copy(f"src/noaa{copy}.csv", "in/m_l3s.csv"); s["m_l3s"] = {"good": fetch.iso(fetch.NOW - dt.timedelta(hours=age_h)), "box": [fetch.LON0, fetch.LAT0, fetch.LON1, fetch.LAT1], **(st or {})}
        json.dump(s, open("in/status.json", "w"))
    def get(name, urls, report, **kw):
        src = f"src/noaa{noaa}.csv" if name == "m_l3s" else f"src/{name}.csv"
        if name == "m_l3s" and noaa is None: report[name] = {"ok": False, "errors": [{"url": "u", "curl": "curl: (22) error: 404", "unknown": True}], "unknown": True}; return False
        shutil.copy(src, f"in/{name}.csv"); ok, info = fetch.check(name, f"in/{name}.csv"); report[name] = {"ok": ok, "url": "NOAA", **info}; return ok
    fetch.get = get; pace.default_http = lambda: nasa; open(polite.LOG, "w").close(); fetch.T_START = __import__("time").monotonic()
    os.environ.update(SFC_L3S_NASA=switch, SFC_BLEND_FALLBACK=blend, **({"EARTHDATA_USERNAME": USER, "EARTHDATA_PASSWORD": PW} if login else {}))
    if not login: [os.environ.pop(k, None) for k in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD")]
    sys.argv = ["fetch.py"]; out = io.StringIO(); code = None
    try:
        with contextlib.redirect_stdout(out): fetch.main()
    except SystemExit as e: code = e.code
    rep, stat = json.load(open("fetch_report.json")), json.load(open("in/status.json"))
    return code, rep, stat.get("m_l3s", {}), out.getvalue()
def head(rep, stat): return heads.lines(rep, {"m_l3s": stat}, False)[0]
heads.NOW = fetch.NOW

n = Nasa(); code, rep, st, out = run(n, noaa=1)
check("1 NOAA answers: NASA is never asked, NOAA's map is used", code == 0 and not n.log and rep["m_l3s"]["url"] == "NOAA" and "via" not in rep["m_l3s"], (code, n.hosts()))
n = Nasa(); code, rep, st, out = run(n, copy=3); r = rep["m_l3s"]
check("2a NOAA fails, NASA has newer days: NASA's six newest days are the map", code == 0 and r.get("via") == "NASA" and r["times"] == 6 and r["last"] == day(1) and not r.get("stale"), (code, r, out[-600:]))
same = open("in/m_l3s.csv").read() == open("src/noaa1.csv").read(); check("2b the file is the one NOAA's server would have given (Celsius, quality, places)", same)
row = open("in/m_l3s.csv").read().splitlines()[2 + 5 * NX + 20].split(","); check("2c kelvin became Celsius", abs(float(row[3]) - temps(day(6))[5, 20]) < .006 and row[4] == "5", row)
check("2d one catalog request, one login, six days", n.hosts() == ["cmr", "urs"] + ["opendap"] * 6, n.hosts())
check("2e every request says who we are; the token goes to NASA only", all("support@saltwaterdashboard.com" in str(h) for *_, h in n.log) and "tok123" not in str(n.log[0]), n.log[0])
ce = urllib.parse.unquote(n.log[2][1]); check("2f only our box is asked for", f"[{N.I0}:1:{N.I1}][{N.J0}:1:{N.J1}]" in ce and NY * NX < 60000, ce)
hd = head(rep, st); check("2g the Heads up line names NASA's copy and its newest day", len(hd) == 1 and "NASA" in hd[0] and "newest" in hd[0] and "retired" not in hd[0] and "last good copy" not in hd[0], hd)
check("2h how long NOAA has been out is still remembered", st.get("unknownSince") and st.get("fails") == 1, st)
e = heads.feed_entry("m_l3s", {"m_l3s": st}, rep); check("2i status.json says so too", e.get("via") == "NASA" and not e.get("stale"), e)
n = Nasa(); code, rep, st, out = run(n, keep=True)
check("3a next build, nothing new: one catalog request, nothing downloaded, same map", n.hosts() == ["cmr"] and code == 0 and rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"]["last"] == day(1) and st["fails"] == 2, (n.hosts(), rep["m_l3s"]))
n = Nasa(upd="b"); code, rep, st, out = run(n, keep=True); check("3b days posted again, none newer: they wait for the next newer day, no download", n.hosts() == ["cmr"] and not rep["m_l3s"].get("stale"), n.hosts())
n = Nasa(bad={"cmr.earthdata.nasa.gov": 503}); code, rep, st, out = run(n, keep=True); r = rep["m_l3s"]
check("3c NASA down too: NASA's last copy stands, as a last good copy, still credited", code == 0 and r.get("stale") and r.get("via") == "NASA" and "last good copy" in head(rep, st)[0], (r, head(rep, st)))
code, rep, st, out = run(Nasa(), noaa=2, keep=True); r = rep["m_l3s"]
check("4a NOAA back but a day behind: the map doesn't step back", code == 0 and r.get("via") == "NASA" and r["last"] == day(1), r)
code, rep, st, out = run(Nasa(), noaa=1, keep=True); r = rep["m_l3s"]
check("4b NOAA back and as new: NOAA's map, no credit to NASA, no heads-up", "via" not in r and "via" not in st and not st.get("unknownSince") and head(rep, st) == [], (r, st))
n = Nasa(days=range(3, 10)); code, rep, st, out = run(n, copy=3); check("5a our copy is as new as NASA's: kept, no login", n.hosts() == ["cmr"] and rep["m_l3s"].get("stale") and "via" not in rep["m_l3s"], n.hosts())
n = Nasa(days=range(3, 10)); code, rep, st, out = run(n, copy=3, age_h=73); check("5b the same, but our copy is past 72 hours: NASA's is used", code == 0 and rep["m_l3s"].get("via") == "NASA" and not rep["m_l3s"].get("stale"), (code, rep["m_l3s"]))
def refused(name, nasa, want, **kw):
    code, rep, st, out = run(nasa, copy=3, **kw); r = rep["m_l3s"]
    check(f"6 {name}: refused, our copy stands", code == 0 and r.get("stale") and "via" not in r and r["last"] == day(3) and want in out and PW not in out + json.dumps(rep) + json.dumps(st) and "tok123" not in out, (r, out[-500:]))
refused("no login set", Nasa(), "no Earthdata login", login=False)
refused("login refused", Nasa(bad={"urs.earthdata.nasa.gov": 401}), "login refused")
n = Nasa(bad={"opendap.earthdata.nasa.gov": 403}); refused("data refused", n, "login refused"); check("6 a refusal isn't repeated for every day", n.hosts().count("opendap") == 1, n.hosts())
n = Nasa(bad={"opendap.earthdata.nasa.gov": "slow"}); refused("a stalled server", n, "timed out"); check("6 a stall isn't repeated for every day", n.hosts().count("opendap") == 1, n.hosts())
refused("Celsius labeled", Nasa(kw=lambda d: {"unit": "celsius"}), "packed kelvin")
refused("grid upside down", Nasa(kw=lambda d: {"flip": True}), "grid")
refused("rows and columns swapped", Nasa(kw=lambda d: {"swap": True}), "wrong size")
refused("another day's file", Nasa(kw=lambda d: {"wrong_day": True}), "another day")
refused("impossible temperatures", Nasa(kw=lambda d: {"hot": True}), "out of range")
refused("only two days listed", Nasa(days=(1, 2)), "only 2 days")
n = Nasa(kw=lambda d: {"hot": True} if d == day(4) else {}); code, rep, st, out = run(n, copy=3); check("6 one bad day is left out", rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"]["times"] == 5, rep["m_l3s"])
code, rep, st, out = run(Nasa(bad={"cmr.earthdata.nasa.gov": 500}), copy=3, age_h=73, blend="1"); check("7 NASA fails and our copy is too old: the labeled backup chart, as now", code == 0 and rep.get("blend_only") is True, (code, rep.get("blend_only")))
# the fresh review's cases (Dec 22, 2026)
bad4 = lambda d: {"hot": True} if d == day(4) else {}
run(Nasa(kw=bad4), copy=3); n = Nasa(kw=bad4); code, rep, st, out = run(n, keep=True); check("11a a day refused for its content isn't asked for again until posted again", n.hosts() == ["cmr"] and rep["m_l3s"]["times"] == 5, n.hosts())
n = Nasa(kw=lambda d: {"hot": True} if d == day(1) else {}); code, rep, st, out = run(n, copy=2); check("11b NASA's newer day is refused: our full NOAA copy stays, not a shorter NASA one", rep["m_l3s"].get("stale") and "via" not in rep["m_l3s"] and rep["m_l3s"]["times"] == 6, rep["m_l3s"])
n = Nasa(days=range(5, 12)); code, rep, st, out = run(n, copy=3, age_h=73, blend="1"); check("11c NASA's newest day is old too: the labeled backup chart, not an old map called current", code == 0 and rep.get("blend_only") is True and "hours old too" in out, (code, rep.get("m_l3s"), out[-300:]))
run(Nasa(), copy=3, st={"unknownSince": "2026-12-01T00:00Z", "fails": 9}); code, rep, st, out = run(Nasa(), noaa=2, keep=True)
check("11d NOAA answered, a day behind: it's no longer recorded as gone, and the copy can't be held", st["unknownSince"] is None and "error" not in st and st["fails"] > 0 and st.get("via") == "NASA", st)
class Drip(io.BytesIO):
    def read(s, n=-1): time.sleep(30); return b""
class Slow(Nasa):
    def __call__(s, req, timeout): return Drip() if "opendap" in req.full_url else Nasa.__call__(s, req, timeout)
import time; t0 = time.monotonic(); keep_min, N.MIN_S = N.MIN_S, 1
try: N.stand_in("t.csv", None, False, {}, now=fetch.NOW, env={"EARTHDATA_USERNAME": USER, "EARTHDATA_PASSWORD": PW}, http=Slow(), budget=6); e = None
except N.NasaError as x: e = str(x)
took = time.monotonic() - t0; N.MIN_S = keep_min; check("11e a server that trickles is cut off at the time limit", e and took < 9, (e, took))
check("11f nothing half-downloaded is left behind", not os.path.exists("in/.m_l3s.nasa.part"))
# the second review's cases
run(Nasa(days=range(2, 9)), copy=3); n = Nasa(); code, rep, st, out = run(n, noaa=3, keep=True); check("12a NOAA back but stalled: NASA's copy is kept up to date, not stuck", rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"]["last"] == day(1), rep["m_l3s"])
now0 = fetch.NOW; fetch.NOW = now0 + dt.timedelta(days=4); st5 = json.load(open("in/status.json")); st5["m_l3s"].update(good=fetch.iso(), via_good=fetch.iso()); json.dump(st5, open("in/status.json", "w"))
code, rep, st, out = run(Nasa(bad={"cmr.earthdata.nasa.gov": 500}), keep=True, blend="1"); check("12b NASA's copy past 84 hours is dropped, however lately it was checked: the backup chart", rep.get("blend_only") is True, rep.get("m_l3s")); fetch.NOW = now0
class Html(Nasa):
    def __call__(s, req, timeout):
        r = Nasa.__call__(s, req, timeout); return io.BytesIO(b"<html>busy</html>") if day(1)[:10].replace("-", "") in req.full_url and "opendap" in req.full_url else r
run(Html(), copy=3); n = Nasa(); code, rep, st, out = run(n, keep=True); check("12c a damaged download is asked for again", rep["m_l3s"]["last"] == day(1) and not st.get("nasa_refused"), (rep["m_l3s"], st))
bad1 = lambda d: {"hot": True} if d == day(1) else {}
run(Nasa(kw=bad1), copy=2); n = Nasa(kw=bad1); code, rep, st, out = run(n, keep=True); check("12d a refused newest day beside our NOAA copy: no login next build", n.hosts() == ["cmr"] and rep["m_l3s"].get("stale"), n.hosts())
run(Nasa(), copy=3); run(Nasa(kw=bad1, upd="b"), keep=True); n = Nasa(kw=bad1, upd="b"); code, rep, st, out = run(n, keep=True); check("12e a day posted again, badly: not downloaded, the good one stays", rep["m_l3s"]["last"] == day(1) and n.hosts() == ["cmr"], (n.hosts(), rep["m_l3s"]))
bad12 = lambda d: {"hot": True} if d in (day(1), day(2)) else {}
code, rep, st, out = run(Nasa(kw=bad12), copy=3, age_h=73); check("12f two bad newest days: the good days before them are used", rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"]["last"] == day(3), rep["m_l3s"])
class Leaky(Nasa):
    def __call__(s, req, timeout):
        if "opendap" in req.full_url: raise OSError("bad line https://x.cloudfront.net/f?Signature=SIGSECRET")
        return Nasa.__call__(s, req, timeout)
code, rep, st, out = run(Leaky(), copy=3); check("12g a link in an odd error isn't printed or kept", "SIGSECRET" not in out + json.dumps(rep) + json.dumps(st), out[-300:])
# the third review's cases
run(Nasa(days=range(2, 9)), copy=3); fetch.NOW = now0 + dt.timedelta(days=3); s13 = json.load(open("in/status.json")); s13["m_l3s"].update(good=fetch.iso(), via_good=fetch.iso()); json.dump(s13, open("in/status.json", "w"))
code, rep, st, out = run(Nasa(days=range(2, 9)), noaa=3, keep=True); check("13a NOAA back but older, NASA's copy past 84 h: NOAA's own map, with its own age", rep["m_l3s"]["last"] == day(3) and not rep["m_l3s"].get("via") and "via" not in st, rep["m_l3s"])
fetch.NOW += dt.timedelta(hours=3); code, rep, st, out = run(Nasa(days=range(2, 9)), keep=True); check("13a2 ... and NOAA failing next: its last good copy, not a missing map", rep["m_l3s"].get("stale") and rep["m_l3s"]["last"] == day(3), rep["m_l3s"]); fetch.NOW = now0
class Lose(Nasa):   # one day answers HTTP 500
    lost = 4
    def __call__(s, req, timeout):
        r = Nasa.__call__(s, req, timeout)
        if "opendap" in req.full_url and day(s.lost)[:10].replace("-", "") in req.full_url: raise urllib.error.HTTPError(req.full_url, 500, "x", {}, None)
        return r
newest_b = lambda n: "b" if n == 1 else "a"
cell = lambda k: next(l for l in open("in/m_l3s.csv") if l.startswith(day(k)) and "NaN" not in l and l.strip().endswith(",5")).split(",")[3]
run(Nasa(days=range(2, 9)), copy=3); c0 = cell(2); n = Nasa(kw=lambda d: {"warm": 1} if d == day(2) else {}, upd="b"); run(n, keep=True); check("13b with the next newer day, a corrected day before it comes too", abs(float(cell(2)) - float(c0) - 1) < .011 and n.hosts().count("opendap") == 6, (c0, cell(2)))
run(Nasa(days=range(2, 9)), copy=3); L4 = Lose(); code, rep, st, out = run(L4, keep=True); n = Nasa(); code2, rep2, st2, out2 = run(n, keep=True); check("13f the newer day arrives, an older one doesn't: the newer map, not stale, no download every build", rep["m_l3s"]["last"] == day(1) and rep["m_l3s"]["times"] == 5 and not rep2["m_l3s"].get("stale") and n.hosts() == ["cmr"], (rep["m_l3s"], n.hosts()))
L1 = Lose(); L1.lost = 1; run(Nasa(days=range(2, 9)), copy=3); code, rep, st, out = run(L1, keep=True); check("13c the only new day keeps failing: just that day is asked for, NASA's copy stays and the failure is on record", L1.hosts().count("opendap") == 1 and rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"].get("stale") and "none of the new days" in json.dumps(rep), (L1.hosts(), rep["m_l3s"]))
# the fifth review's cases
n = Nasa(); code, rep, st, out = run(n, noaa=5); check("14a NOAA answers but stalled past 84 h: NASA's newer map", rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"]["last"] == day(1), rep["m_l3s"])
n = Nasa(); code, rep, st, out = run(n, noaa=5, keep=True); check("14b ... and it stays, for one catalog request", n.hosts() == ["cmr"] and rep["m_l3s"]["last"] == day(1) and not rep["m_l3s"].get("stale"), rep["m_l3s"])
run(Nasa(kw=lambda d: {"hot": True} if d in (day(1), day(2), day(3), day(4)) else {}), noaa=5); n = Nasa(kw=lambda d: {"hot": True} if d in (day(1), day(2), day(3), day(4)) else {}); run(n, noaa=5, keep=True); check("14h NOAA stalled and NASA's new days refused: not fetched again next build", n.hosts() == ["cmr"], n.hosts())
for nm, z in (("lists nothing newer", Nasa(days=range(5, 12))), ("is down", Nasa(bad={"cmr.earthdata.nasa.gov": 500})), ("refuses the login", Nasa(bad={"urs.earthdata.nasa.gov": 401}))):
    code, rep, st, out = run(z, noaa=5); check(f"14c NOAA stalled and NASA {nm}: NOAA's map, as before", code == 0 and rep["m_l3s"]["url"] == "NOAA" and rep["m_l3s"]["last"] == day(5) and "via" not in st, (rep["m_l3s"], st))
for nm, z in (("an older day posted again, badly", Nasa(kw=bad4, upd=lambda n: "b" if n == 4 else "a")), ("the newest day posted again, badly", Nasa(kw=bad1, upd=newest_b))):
    run(Nasa(), copy=3); code, rep, st, out = run(z, keep=True); check(f"14d {nm}: not a failed download, the map isn't called stale", not rep["m_l3s"].get("stale") and "l3s_nasa_error" not in rep and rep["m_l3s"]["times"] == 6, (rep["m_l3s"], rep.get("l3s_nasa_error")))
run(Nasa(days=range(2, 9)), copy=3); code, rep, st, out = run(Nasa(bad={"urs.earthdata.nasa.gov": 401}), noaa=3, keep=True); check("14e NOAA behind and the login refused: on record", rep["m_l3s"]["last"] == day(2) and "login refused" in rep.get("l3s_nasa_error", ""), rep)
run(Nasa(), copy=3); code, rep, st, out = run(Nasa(days=(1, 2, 3), upd=newest_b), keep=True); check("14f a short catalog answer doesn't shorten the map", rep["m_l3s"]["times"] == 6, rep["m_l3s"])
run(Nasa(), copy=3); fetch.NOW = now0 + dt.timedelta(days=2); s15 = json.load(open("in/status.json")); s15["m_l3s"].update(good=fetch.iso(), via_good=fetch.iso()); json.dump(s15, open("in/status.json", "w")); z = lambda: Nasa(days=range(1, 7), kw=bad1, upd=newest_b)
run(z(), keep=True); code, rep, st, out = run(z(), keep=True); check("15a the newest day, two days on, posted again badly: still not called stale", not rep["m_l3s"].get("stale") and rep["m_l3s"]["last"] == day(1), (rep["m_l3s"], rep.get("l3s_nasa_error"))); fetch.NOW = now0
run(Nasa(), copy=3); s14 = json.load(open("in/status.json")); s14["m_l3s"]["good"] = fetch.iso(now0 - dt.timedelta(hours=1)); json.dump(s14, open("in/status.json", "w")); shutil.copy("src/noaa1.csv", "in/m_l3s.csv")
code, rep, st, out = run(Nasa(), switch="0", keep=True); check("14g after a rollback to older code, NOAA's map isn't credited to NASA", rep["m_l3s"].get("stale") and "via" not in rep["m_l3s"], rep["m_l3s"])
for nm, z in (("an empty catalog", Nasa(days=())), ("a catalog of one day", Nasa(days=(2,)))):
    run(Nasa(days=range(2, 9)), copy=3); code, rep, st, out = run(z, keep=True); check(f"16a {nm}: on record and stale, not 'nothing newer'", rep["m_l3s"].get("stale") and rep["m_l3s"]["last"] == day(2) and "NASA lists only" in rep.get("l3s_nasa_error", ""), rep)
run(Nasa(days=range(2, 9)), copy=3); n1 = Nasa(kw=bad1); code, rep, st, out = run(n1, keep=True); n = Nasa(kw=bad1); run(n, keep=True)
check("16b NASA's copy in hand, the new day refused for its content: opened once, not stale, not asked for again", n1.hosts().count("opendap") == 1 and not rep["m_l3s"].get("stale") and "l3s_nasa_error" not in rep and rep["m_l3s"]["last"] == day(2) and n.hosts() == ["cmr"], (n1.hosts(), n.hosts(), rep))
class Html2(Nasa):
    def __call__(s, req, timeout):
        r = Nasa.__call__(s, req, timeout); return io.BytesIO(b"<html>") if any(day(k)[:10].replace("-", "") in req.full_url for k in (1, 2)) and "opendap" in req.full_url else r
code, rep, st, out = run(Html2(), copy=3, age_h=73); check("13d two damaged newest days, our copy too old: the good days before them are used", rep["m_l3s"].get("via") == "NASA" and rep["m_l3s"]["last"] == day(3), rep["m_l3s"])
n = Nasa(); code, rep, st, out = run(n, copy=3, switch="0"); check("8a switch off: NASA is never asked, the copy stands as now", not n.log and rep["m_l3s"].get("stale") and "NASA" not in out and "via" not in json.dumps(rep) + json.dumps(st), out[-300:])
check("8b fetch.py's children never see the login", "EARTHDATA_PASSWORD" not in os.environ)
n = Nasa(); fetch.T_START -= 0; lim = fetch.nasa_budget(elapsed=880); check("9 no time left in the build: NASA isn't started", lim < N.MIN_S and fetch.nasa_budget(elapsed=100) == N.BUDGET_S, lim)
pace.default_http = lambda: Nasa(); os.environ.update(EARTHDATA_USERNAME=USER, EARTHDATA_PASSWORD=PW)
with contextlib.redirect_stdout(io.StringIO()): s = N.probe("p", "src/noaa1.csv"); t = open("src/noaa1.csv").read(); open("off.csv", "w").write(re.sub(r"(\d\d)\.(\d\d),5\n", lambda m: f"{float(m[1] + '.' + m[2]) + .2:.2f},5\n", t)); s2 = N.compare("p/m_l3s_nasa.csv", "off.csv"); s3 = N.compare("p/m_l3s_nasa.csv", "src/noaa3.csv")
check("10a the GitHub check passes on matching maps", s["pass"] and len(s["days"]) == 6, s); check("10b and fails when NOAA's reads 0.2 C warmer", not s2["pass"], s2); check("10c compares only shared days", len(s3["days"]) == 4, s3)
nd = re.sub(r"(" + day(2) + r",[^\n]*),5\n", r"\1,2\n", open("src/noaa1.csv").read()); open("cloud.csv", "w").write(nd); s4 = N.compare("p/m_l3s_nasa.csv", "cloud.csv"); check("10d a day one map calls clear and the other doesn't fails it", not s4["pass"], s4["days"])
os.makedirs("own", exist_ok=True); shutil.copy("src/noaa1.csv", "own/m_l3s.csv"); json.dump({"m_l3s": {"via": "NASA"}}, open("own/status.json", "w"))
with contextlib.redirect_stdout(io.StringIO()): s5 = N.probe("p", "own/m_l3s.csv")
check("10e NASA's copy isn't compared with itself", not s5["pass"] and "note" in s5, s5)
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"); sys.exit(1 if fails else 0)
