"""NASA's own copy of the gap-free blend when NOAA's West Coast servers fail (pipeline/mur_nasa.py; the spec's "NASA's own copy of the
gap-free temperature blend (MUR): the requirement", Dec 24, 2026). No network: made-up files as NASA describes them (packed kelvin, south
row first, land empty) and a fake NASA. The steps shared with the sharp map have their own cases in test_l3s_nasa.py. What this can't
prove is that NASA's real files look like this: `mur_nasa.py --probe` does that on GitHub before the switch goes on.
    python3 tools/test_mur_nasa.py"""
import contextlib, csv, datetime as dt, io, json, os, pathlib, re, shutil, sys, tempfile, time, urllib.error, urllib.parse
import h5py, numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT / "pipeline"))
work = pathlib.Path(tempfile.mkdtemp()); os.environ.update(SFC_REQ_LOG=str(work / "req.log"), SFC_DEAD_FILE=str(work / "dead"), SFC_GOES="0", SFC_N21_AWS="0", SFC_BLEND_FALLBACK="0"); os.chdir(work)
import fetch, heads, l3s_nasa, mur_nasa as M, pace, polite
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:500]}")); fails.extend([] if ok else [name])
NOW = fetch.NOW.replace(hour=20) if fetch.NOW.hour >= 20 else fetch.NOW; D0 = NOW.date(); heads.NOW = fetch.NOW
day = lambda n: f"{(D0 - dt.timedelta(days=n)).isoformat()}T09:00:00Z"
USER, PW = "kuser", "s3cret-pw"
LAND = np.zeros((M.NY, M.NX), bool); LAND[-60:, -90:] = True   # the northeast corner

def temps(d): return 14.0 + int(d[8:10]) / 10 + np.linspace(2, 0, M.NY)[:, None] + np.linspace(0, 1, M.NX)[None, :]   # C, south row first
def nc(path, d, unit="kelvin", flip=False, shift=0, wrong_day=False, hot=False, empty=False, floats=False, whole=False):
    with h5py.File(path, "w") as f:
        la = -89.99 + .01 * np.arange(M.I0, M.I1 + 1, 1 if whole else 2); lo = -179.99 + .01 * np.arange(M.J0, M.J1 + 1, 2) + shift
        f["lat"] = (la[::-1] if flip else la).astype("f4"); f["lon"] = lo.astype("f4")
        t = dt.datetime.fromisoformat(d.replace("Z", "+00:00")) - dt.timedelta(days=wrong_day)
        f["time"] = np.array([(t - dt.datetime(1981, 1, 1, tzinfo=dt.timezone.utc)).total_seconds()], "i4"); f["time"].attrs["units"] = "seconds since 1981-01-01 00:00:00 UTC"
        c = temps(d) + (40 if hot else 0); raw = np.rint((c + 273.15 - 298.15) / .001).astype("i2"); raw[LAND | empty] = -32768
        s = f.create_dataset("analysed_sst", data=raw[None].astype("f4") if floats else raw[None], compression="gzip")
        s.attrs.update(units=unit, scale_factor=np.array([.001]), add_offset=np.array([298.15]), _FillValue=np.array([-32768], "i2"))

class Nasa:
    """NASA's catalog, login and OPeNDAP: `days` listed (days ago), `kw(day)` how a day's file is wrong, `bad` an HTTP error per host."""
    def __init__(s, days=range(1, 8), kw=lambda d: {}, bad=None): s.days, s.kw, s.bad, s.log = days, kw, bad or {}, []
    def __call__(s, req, timeout):
        u = req.full_url; h = urllib.parse.urlsplit(u).hostname; s.log.append((h, u, dict(req.header_items())))
        if h in s.bad: raise urllib.error.HTTPError(u, s.bad[h], f"no {PW}", {}, None)
        if h == "cmr.earthdata.nasa.gov":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query); assert q["short_name"] == ["MUR-JPL-L4-GLOB-v4.1"], q
            names = [f"{day(n)[:10].replace('-', '')}090000-JPL-L4_GHRSST-SSTfnd-MUR-GLOB-v02.0-fv04.1" for n in s.days]
            return io.BytesIO(json.dumps({"items": [{"umm": {"GranuleUR": g, "ProviderDates": [{"Type": "Update", "Date": "2026-12-24T08:52:13Z"}],
                "RelatedUrls": [{"URL": "https://archive.podaac.earthdata.nasa.gov/x/" + g + ".nc"}, {"URL": "https://opendap.earthdata.nasa.gov/collections/C1/granules/" + g}]}} for g in names]}).encode())
        if h == "urs.earthdata.nasa.gov": return io.BytesIO(b'{"access_token":"tok123"}')
        d = re.search(r"/(\d{4})(\d\d)(\d\d)090000", u); d = f"{d[1]}-{d[2]}-{d[3]}T09:00:00Z"; nc("x.nc4", d, **s.kw(d)); return io.BytesIO(open("x.nc4", "rb").read())
    hosts = lambda s: [h.split(".")[0] for h, *_ in s.log]

os.makedirs("src")
def noaa_csv(path, newest):   # what NOAA's ERDDAP gives, written here from the temperatures and not by the code under test
    with open(path, "w") as f:
        f.write("time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n")
        for k in range(newest + 5, newest - 1, -1):
            c = temps(day(k))
            for i in range(M.NY):
                f.writelines(f"{day(k)},{30.3 + .02 * i:.2f},{-120.6 + .02 * j:.2f},{'NaN' if LAND[i, j] else format(c[i, j], '.3f')}\n" for j in range(M.NX))
[noaa_csv(f"src/noaa{k}.csv", k) for k in (1, 2, 3)]
def small(name, path):
    h = fetch.EXPECT[name]; rows = []
    for k in range(120):
        t = (NOW - dt.timedelta(hours=k)).strftime("%Y-%m-%dT%H:00:00Z"); rows.append(",".join({"time": t, "station": "46025", "station_name": "B", "WTMP": "16.0"}.get(c, "1") for c in h))
    open(path, "w").write(",".join(h) + "\n" + "," * (len(h) - 1) + "\n" + "\n".join(rows) + "\n")
[small(k, f"src/{k}.csv") for k in fetch.EXPECT if k != "m_mur"]

def run(nasa, switch="1", noaa=None, copy=None, age_h=5, login=True, keep=False, sharp="0", sharp_ok=True, st=None):
    """fetch.main() with NOAA's blend failing (noaa=None) or giving a map whose newest day is `noaa` days ago; `copy` the copy in hand."""
    if not keep:
        shutil.rmtree("in", ignore_errors=True); os.mkdir("in"); s = {}
        if copy: shutil.copy(f"src/noaa{copy}.csv", "in/m_mur.csv"); s["m_mur"] = {"good": fetch.iso(fetch.NOW - dt.timedelta(hours=age_h)), "box": [fetch.LON0, fetch.LAT0, fetch.LON1, fetch.LAT1], **(st or {})}
        json.dump(s, open("in/status.json", "w"))
    def get(name, urls, report, **kw):
        if (name == "m_mur" and noaa is None) or (name == "m_l3s" and not sharp_ok): report[name] = {"ok": False, "errors": [{"url": "u", "curl": "curl: (22) error: 403", "unknown": False}], "unknown": False}; return False
        shutil.copy(f"src/noaa{noaa}.csv" if name == "m_mur" else f"src/{name}.csv", f"in/{name}.csv"); ok, info = fetch.check(name, f"in/{name}.csv"); report[name] = {"ok": ok, "url": "NOAA", **info}; return ok
    fetch.get = get; pace.default_http = lambda: nasa; open(polite.LOG, "w").close(); fetch.T_START = time.monotonic()
    os.environ.update(SFC_MUR_NASA=switch, SFC_L3S_NASA=sharp, EARTHDATA_USERNAME=USER, EARTHDATA_PASSWORD=PW)
    if not login: [os.environ.pop(k) for k in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD")]
    sys.argv = ["fetch.py"]; out = io.StringIO(); code = None
    try:
        with contextlib.redirect_stdout(out): fetch.main()
    except SystemExit as e: code = e.code
    rep, stat = json.load(open("fetch_report.json")), json.load(open("in/status.json"))
    return code, rep, stat.get("m_mur", {}), out.getvalue()
def same(a, b):
    """The two CSVs say the same thing: header, days, places and temperatures (to a thousandth), in the same order."""
    a, b = (list(csv.reader(open(p))) for p in (a, b))
    return a[:2] == b[:2] and len(a) == len(b) and all(x[:3] == y[:3] and (x[3] == y[3] or abs(float(x[3]) - float(y[3])) < .0011) for x, y in zip(a[2:], b[2:]))
head = lambda rep, st: heads.lines(rep, {"m_mur": st}, False)[0]

n = Nasa(); code, rep, st, out = run(n, noaa=1)
check("1 NOAA answers: NASA is never asked", code == 0 and not n.log and rep["m_mur"]["url"] == "NOAA" and "via" not in rep["m_mur"], (code, n.hosts()))
n = Nasa(); code, rep, st, out = run(n, copy=3); r = rep["m_mur"]
check("2a NOAA fails, NASA has newer days: NASA's six newest days", code == 0 and r.get("via") == "NASA" and r["times"] == 6 and r["last"] == day(1) and not r.get("stale"), (code, r, out[-600:]))
check("2b the file says what NOAA's server would have said, land included", same("in/m_mur.csv", "src/noaa1.csv"))
check("2c one catalog request, one login, six days", n.hosts() == ["cmr", "urs"] + ["opendap"] * 6, n.hosts())
check("2d every request says who we are; the token goes to NASA's data only", all("support@saltwaterdashboard.com" in str(h) for *_, h in n.log) and "tok123" not in str(n.log[0]), n.log[0])
ce = urllib.parse.unquote(n.log[2][1]); check("2e only our box is asked for, every second cell, from 30.30 N 120.60 W", "/analysed_sst[0:1:0][12029:2:12449][5939:2:6419]" in ce and "quality" not in ce, ce)
check("2f nothing to explain on the map: it is the same map", head(rep, st) == [], head(rep, st))
check("2g how long NOAA has been failing is kept", st.get("fails") == 1 and st.get("via") == "NASA", st)
n = Nasa(); code, rep, st, out = run(n, keep=True)
check("3a next build, nothing new: one catalog request, the same map", n.hosts() == ["cmr"] and code == 0 and rep["m_mur"].get("via") == "NASA" and rep["m_mur"]["last"] == day(1), (n.hosts(), rep["m_mur"]))
code, rep, st, out = run(Nasa(bad={"cmr.earthdata.nasa.gov": 503}), keep=True); r = rep["m_mur"]
check("3b NASA down too: the last copy stands and is called a last good copy", code == 0 and r.get("stale") and "last good copy" in head(rep, st)[0] and "mur_nasa_error" in rep, (r, head(rep, st)))
code, rep, st, out = run(Nasa(), noaa=2, keep=True); check("4a NOAA back but a day behind: the chart doesn't step back", rep["m_mur"].get("via") == "NASA" and rep["m_mur"]["last"] == day(1), rep["m_mur"])
code, rep, st, out = run(Nasa(), noaa=1, keep=True); check("4b NOAA back and as new: NOAA's file", "via" not in rep["m_mur"] and "via" not in st and st["fails"] == 0, (rep["m_mur"], st))
n = Nasa(days=range(3, 10)); code, rep, st, out = run(n, copy=3); check("5a our copy is as new as NASA's: kept, no login", n.hosts() == ["cmr"] and rep["m_mur"].get("stale") and "via" not in rep["m_mur"], n.hosts())
n = Nasa(); code, rep, st, out = run(n, copy=3, age_h=73); check("5b our copy is past 72 hours: NASA's keeps the chart going", code == 0 and rep["m_mur"].get("via") == "NASA", (code, rep["m_mur"]))
code, rep, st, out = run(Nasa(), copy=3, age_h=73, switch="0"); check("5c the same with the switch off: no blend, the build stops, as before", code != 0 and not rep["m_mur"]["ok"] and "NASA" not in out, (code, rep["m_mur"]))
code, rep, st, out = run(Nasa(days=range(5, 12)), copy=3, age_h=73); check("5d NASA's newest day is over 84 hours old: not used", code != 0 and "hours old too" in out, out[-300:])
code, rep, st, out = run(Nasa(), copy=3, st={"unknownSince": "2026-12-01T00:00Z", "fails": 9}); check("5e NOAA's listing gone for weeks, NASA's copy in use: no line about retiring", head(rep, {**st, "unknownSince": "2026-12-01T00:00Z"}) == [], head(rep, st))
def refused(name, nasa, want, **kw):
    code, rep, st, out = run(nasa, copy=3, **kw); r = rep["m_mur"]
    check(f"6 {name}: refused, our copy stands", code == 0 and r.get("stale") and "via" not in r and r["last"] == day(3) and want in out and PW not in out + json.dumps(rep) + json.dumps(st) and "tok123" not in out, (r, out[-500:]))
refused("no login set", Nasa(), "no Earthdata login", login=False)
refused("login refused", Nasa(bad={"urs.earthdata.nasa.gov": 401}), "login refused")
refused("Celsius labeled", Nasa(kw=lambda d: {"unit": "celsius"}), "packed kelvin")
refused("already unpacked", Nasa(kw=lambda d: {"floats": True}), "packed kelvin")
refused("grid upside down", Nasa(kw=lambda d: {"flip": True}), "grid")
refused("a grid one cell east", Nasa(kw=lambda d: {"shift": .01}), "grid")
refused("every cell, not every second", Nasa(kw=lambda d: {"whole": True}), "wrong size")
refused("another day's file", Nasa(kw=lambda d: {"wrong_day": True}), "another day")
refused("impossible temperatures", Nasa(kw=lambda d: {"hot": True}), "out of range")
refused("an empty map", Nasa(kw=lambda d: {"empty": True}), "cells have a temperature")
# both of NOAA's servers out: each map from its own NASA copy, and one failing doesn't stop the other
class Both(Nasa):
    def __call__(s, req, timeout):
        if "L3S_LEO" in req.full_url: s.log.append(("sharp", req.full_url, {})); raise urllib.error.HTTPError(req.full_url, 500, "x", {}, None)
        return Nasa.__call__(s, req, timeout)
n = Both(); code, rep, st, out = run(n, copy=3, sharp="1", sharp_ok=False); check("7 the sharp map's NASA copy fails: the blend's still arrives, first", n.hosts()[0] == "cmr" and n.hosts()[-1] == "sharp" and rep["m_mur"].get("via") == "NASA" and "l3s_nasa_error" in rep and "mur_nasa_error" not in rep, (n.hosts(), rep.get("mur_nasa_error")))
n = Nasa(); code, rep, st, out = run(n, copy=3, switch="0"); check("8a switch off: NASA is never asked, the copy stands as now", not n.log and rep["m_mur"].get("stale") and "NASA" not in out and "via" not in json.dumps(rep) + json.dumps(st), out[-300:])
check("8b fetch.py's children never see the login", "EARTHDATA_PASSWORD" not in os.environ)
Y = (ROOT / ".github/workflows/daily.yml").read_text(); on = "(vars.SFC_L3S_NASA == '1' || vars.SFC_MUR_NASA == '1')"
check("8c daily.yml: off unless the variable is 1, and either switch hands fetch.py the login", "SFC_MUR_NASA: ${{ vars.SFC_MUR_NASA || '0' }}" in Y and all(f"{k}: ${{{{ {on} && secrets.{k} || '' }}}}" in Y for k in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD")), "")
pace.default_http = lambda: Nasa(); os.environ.update(EARTHDATA_USERNAME=USER, EARTHDATA_PASSWORD=PW)
t = open("src/noaa1.csv").read(); open("warm.csv", "w").write(re.sub(r",(\d\d\.\d{3})\n", lambda m: f",{float(m[1]) + .05:.3f}\n", t)); open("coast.csv", "w").write(re.sub(r",\d\d\.\d{3}\n", ",NaN\n", t, count=1))
with contextlib.redirect_stdout(io.StringIO()): p = [M.probe("p", f) for f in ("src/noaa1.csv", "warm.csv", "coast.csv", "none.csv")]
check("9a the GitHub check passes on matching maps", p[0]["pass"] and len(p[0]["days"]) == 6, p[0]); check("9b and fails when NOAA's reads 0.05 C warmer, or its coast differs, or it's missing", not any(x["pass"] for x in p[1:]), p[1:])
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}"); sys.exit(1 if fails else 0)
