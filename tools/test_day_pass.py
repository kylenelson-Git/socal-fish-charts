"""One satellite pass as today's temperature choice (pipeline/day_pass.py -> data/daypass.json, check.py's rules for it; the spec's
"Same-day temperature passes: the requirement", approved by Kyle Dec 22, 2026). No network: made-up files as NASA's catalog describes
them and a fake NASA.   python3 tools/test_day_pass.py"""
import base64, contextlib, datetime as dt, io, json, os, pathlib, re, shutil, sys, tempfile, urllib.error, urllib.parse
from unittest.mock import Mock, patch
import h5py, numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"; sys.path.insert(0, str(PIPE))
work = pathlib.Path(tempfile.mkdtemp()); os.environ.update(SFC_REQ_LOG=str(work / "req.log")); os.makedirs(work / "in"); os.makedirs(work / "data")
import check, day_pass as P, l3s_nasa as N, lanes, pace, polite   # noqa: E402
P.HERE = str(work); P.DATA = str(work / "data"); OUT = work / "data" / "daypass.json"
fails, n_ok = [], 0
def t(name, ok, got=""):
    global n_ok
    if ok: n_ok += 1
    else: fails.append(name); print(f"FAIL {name}: {str(got)[:600]}")
UTC = dt.timezone.utc; NOW = dt.datetime(2026, 12, 23, 0, 10, tzinfo=UTC)   # Tue Dec 22, 4:10 PM Pacific
NY, NX = N.I1 - N.I0 + 1, N.J1 - N.J0 + 1; USER, PW = "kuser", "s3cret-pw"
LA = N.N_ - .02 * np.arange(NY); LO = N.W_ + .02 * np.arange(NX)
SEA = np.load(PIPE / "b_sea.npy").astype(bool)
at = lambda s: dt.datetime.strptime("2026-" + s, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
def west(share):   # clear from the west edge over to the column that makes `share` of the chart's water
    i = np.clip(np.rint((LA - P.LAT0) / P.RES).astype(int), 0, SEA.shape[0] - 1); j = np.clip(np.rint((LO - P.LON0) / P.RES).astype(int), 0, SEA.shape[1] - 1)
    s = SEA[np.ix_(i, j)]; c = np.cumsum(s.sum(0)) / s.sum(); m = np.zeros((NY, NX), bool); m[:, :int(np.searchsorted(c, share)) + 1] = True; return m
def nc(path, when, share=.6, frm=0, f=66.0, unit="kelvin", flip=False, off_h=0, hot=0.0, shape=None, q=5):
    with h5py.File(path, "w") as h:
        h["lat"] = ((-LA) if flip else LA).astype("f4"); h["lon"] = LO.astype("f4")
        h["time"] = np.array([(when + dt.timedelta(hours=off_h) - dt.datetime(1981, 1, 1, tzinfo=UTC)).total_seconds()], "i4"); h["time"].attrs["units"] = "seconds since 1981-01-01 00:00:00"
        c = np.full((NY, NX), (f - 32) / 1.8)
        if hot: c[: int(NY * hot)] = 40
        raw = np.rint(c / .01).astype("i2"); m = west(share) & (~west(frm) if frm else True); raw[~m] = -32768; ql = np.where(m, q, 0).astype("i1")
        if shape: raw, ql = raw[: shape], ql[: shape]
        d = h.create_dataset("sea_surface_temperature", data=raw[None]); d.attrs.update(units=unit, scale_factor=np.array([.01], "f4"), add_offset=np.array([273.15], "f4"), _FillValue=np.array([-32768], "i2"))
        h.create_dataset("quality_level", data=ql[None])
NAME = "{}-STAR-L3U_GHRSST-SSTsubskin-VIIRS_N20-ACSPO_V2.80-v02.0-fv01.0"
class Nasa:
    """passes: {"12-22 21:40": how its file is made}; bad: an HTTP error, "slow" or "junk" per host; upd: a pass's posting stamp"""
    def __init__(s, passes, bad=None, upd=None): s.passes, s.bad, s.upd, s.log = passes, bad or {}, upd or {}, []
    def __call__(s, req, timeout):
        u = req.full_url; h = urllib.parse.urlsplit(u).hostname; s.log.append((h.split(".")[0], u, dict(req.header_items()))); b = s.bad.get(h.split(".")[0])
        if b == "slow": raise TimeoutError("The read operation timed out")
        if b == "junk": return io.BytesIO(b"<html>sorry</html>")
        if b: raise urllib.error.HTTPError(u, b, f"no {PW}", {}, None)
        if h.startswith("cmr"):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query); t0 = q["temporal"][0].split(",")[0]
            names = sorted(((NAME.format(at(k).strftime("%Y%m%d%H%M%S")), k) for k in s.passes if pace.iso(at(k)) >= t0), reverse=True)
            return io.BytesIO(json.dumps({"items": [{"umm": {"GranuleUR": g, "ProviderDates": [{"Type": "Update", "Date": s.upd.get(k, "a")}], "RelatedUrls": [{"URL": "https://archive.podaac.earthdata.nasa.gov/x/" + g + ".nc"},
                {"URL": "https://opendap.earthdata.nasa.gov/collections/C2147488020-POCLOUD/granules/" + g}]}} for g, k in names]}).encode())
        if h.startswith("urs"): return io.BytesIO(b'{"access_token":"tok123"}')
        w = dt.datetime.strptime(re.search(r"/(\d{14})-STAR", u)[1], "%Y%m%d%H%M%S").replace(tzinfo=UTC); kw = s.passes[w.strftime("%m-%d %H:%M")]
        if kw == "junk": return io.BytesIO(b"not a file")
        nc(work / "x.nc4", w, **kw); return io.BytesIO(open(work / "x.nc4", "rb").read())
    hosts = lambda s: [h for h, *_ in s.log]; got = lambda s: s.hosts().count("opendap")
BUOYS = [("46025", 33.755, -119.045), ("46047", 32.388, -119.525), ("46219", 33.219, -119.872), ("46069", 33.677, -120.213), ("46086", 32.499, -118.052),
         ("46222", 33.618, -118.317), ("46232", 32.517, -117.425), ("46254", 32.868, -117.267), ("46258", 32.749, -117.502)]
def buoys(f=66.0, when=("12-22 20:26", "12-22 21:26", "12-22 21:56"), which=BUOYS, name="m_buoy.csv"):
    rows = [f"{s},{lo},{la},{pace.iso(at(w))},{(f - 32) / 1.8:.2f},{s}" for s, la, lo in which for w in when]
    open(work / "in" / name, "w").write("station,longitude,latitude,time,WTMP,station_name\n,degrees_east,degrees_north,UTC,degree_C,\n" + "\n".join(rows) + "\n")
def app(day="2026-12-21"): json.dump({"sdays": ["2026-12-20T12:00:00Z", f"{day}T12:00:00Z"]}, open(work / "data" / "app.json", "w"))
def fresh(): shutil.rmtree(work / "in"); os.makedirs(work / "in"); buoys(); app(); OUT.unlink(missing_ok=True)
def run(nasa, now=NOW, on="1", login=True, keep=False, budget=60, archive=False):
    if not keep: fresh()
    env = {"SFC_DAY_PASS": on, **({"EARTHDATA_USERNAME": USER, "EARTHDATA_PASSWORD": PW} if login else {})}
    if archive: env["SFC_PASS_ROW"] = "1"
    b = io.StringIO()
    with contextlib.redirect_stdout(b): code = P.run(now=now, env=env, http=nasa, budget=budget)
    j = json.load(open(OUT)); run.out = b.getvalue(); run.code = code
    t("the secrets stay out of the log and the files", PW not in run.out and "tok123" not in run.out and all(PW.encode() not in p.read_bytes() and b"tok123" not in p.read_bytes() for p in (work / "in").rglob("*") if p.is_file()), run.out)
    return j["pass"]
def cells(p): return np.frombuffer(base64.b64decode(p["t16"][4:]), "u1").reshape(p["grid"]["ny"], p["grid"]["nx"])

def publish_baja(data):
    # Exercise the publish loop with only invented files, including its fallback.
    live = Mock(return_value=None)

    def live_copy(name):
        # The two absent current grids have their own recovery path. Neither
        # should consume our pass fixture or count as a request for a pass.
        if name in ("currents.json", "curfc.json"):
            return None
        assert name == "daypass-baja.json", name
        return live(name)

    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    with tempfile.TemporaryDirectory() as folder, patch.object(check, "DATA", folder), \
            patch.object(sys, "argv", ["check.py"]), patch.object(check, "restore_wind", return_value=None), \
            patch.object(check, "live_copy", live_copy), patch.object(dt, "datetime", Clock), \
            contextlib.redirect_stdout(io.StringIO()):
        main = pathlib.Path(folder) / "daypass.json"
        main.write_text('{"v":1,"pass":null}')
        path = main.with_name("daypass-baja.json")
        check.main()
        t("Baja missing is optional", not path.exists() and not live.called)
        for title, obj in [("empty", {"v":1,"pass":None}), ("checked", data)]:
            path.write_text(json.dumps(obj))
            check.main()
            t("Baja publish accepts "+title, path.exists() and not live.called)
        p = data["pass"]
        for title, changes in [
                ("wrong region", {"region":"main"}), ("missing region", {"region":None}),
                ("shifted grid", {"pass":dict(p, grid=dict(p["grid"], lat0=21.91))}),
                ("wrong size", {"pass":dict(p, grid=dict(p["grid"], nx=496))}),
                ("wrong day", {"pass":dict(p, day="2026-12-23")}),
                ("24 hours old", {"pass":dict(p, t=P.stamp(NOW-dt.timedelta(days=1)), day="2026-12-21")}),
                ("future", {"pass":dict(p, t=P.stamp(NOW+dt.timedelta(minutes=1)))}),
                ("stray character in readings", {"pass":dict(p, t16=p["t16"][:12]+"!"+p["t16"][12:])}),
                ("short grid", {"pass":dict(p, t16="t16:AA==")}),
                ("two buoys", {"pass":dict(p, buoys=dict(p["buoys"], n=2))}),
                ("too little water", {"pass":dict(p, seen=19)})]:
            path.write_text(json.dumps(dict(data, **changes)))
            check.main()
            t("publish drops only Baja: "+title, not path.exists() and main.read_text()=='{"v":1,"pass":null}')
        live.return_value = json.dumps(data).encode()
        path.write_text("{")
        check.main()
        t("publish restores checked Baja copy", path.read_bytes()==live.return_value)
        live.return_value = json.dumps(dict(data, region="main")).encode()
        path.write_text("{")
        check.main()
        t("publish refuses a mislabeled backup", not path.exists())


# Region 183. The public chart and its pass stay untouched when Baja runs.
def baja_pass():
    fresh()
    area = P.baja_area()
    t("Baja extends to Cabo and the Gulf", area.water.shape == (504,497) and
      abs(area.lat[-1]-21.89)<.001 and abs(area.lon[0]+118.81)<.001 and 0 < area.water.mean() < 1)
    name = NAME.format("20261222214000")
    folder = work / 'in' / 'daypass-baja'
    folder.mkdir()
    field = np.where(area.water, 67., np.nan)
    np.savez_compressed(folder/(name+'.npz'), f=field)
    path = folder / "south.nc4"
    when = at("12-22 21:40")
    with h5py.File(path, "w") as h:
        h["lat"] = 31.95 - .02 * np.arange(504)
        h["lon"] = -118.81 + .02 * np.arange(497)
        h["time"] = [(when - dt.datetime(1981,1,1,tzinfo=UTC)).total_seconds()]
        h["time"].attrs["units"] = "seconds since 1981-01-01 00:00:00"
        d = h.create_dataset("sea_surface_temperature",data=np.full((1,504,497),2000,dtype="i2"))
        d.attrs.update(units="kelvin",scale_factor=.01,add_offset=273.15,_FillValue=-32768)
        q = h.create_dataset("quality_level",data=np.full((1,504,497),5,dtype="i1"))
        q[:,:,:10] = 4
    v = P.read_pass(path,when,area)
    t("Baja grid, quality, land and Kelvin", np.isnan(v[:,:10]).all() and np.isnan(v[~area.water]).all()
      and abs(float(np.nanmean(v))-68)<.001)
    with h5py.File(path,"a") as h:
        h["lat"][0] = np.nan
    try:
        P.read_pass(path,when,area)
    except N.NasaError:
        t("bad Baja coordinates rejected", True)
    else:
        t("bad Baja coordinates rejected", False)
    url=urllib.parse.unquote(P.box_url("https://example.invalid",area))
    t("Baja exact NASA subset", "/lat[2902:1:3405]" in url and "/lon[3059:1:3555]" in url,url)
    state = {name:dict(kept=True,updated='1')}
    rows = [(str(i),26+i/10,-115.,at("12-22 21:40"),67.) for i in range(3)]
    t("Baja needs all three buoys", P.choose(folder,state,NOW,rows[:2],"",area) is None)
    result = P.choose(folder,state,NOW,rows,"",area)
    t("Baja checked pass stays on its grid", result and result['grid']['ny']==504 and
      cells(result).shape==field.shape and np.array_equal(cells(result)==255,~area.water[::-1]))
    t("Baja never beats its full day", P.choose(folder,state,NOW,rows,"2026-12-22",area) is None)
    t("Baja coverage fails below 20 percent", P.share_of(np.where(np.indices(field.shape)[0]<3,field,np.nan),area)<.2)
    OUT.write_text('main stays')
    (folder/'status.json').write_text(json.dumps(state))
    (work/'data'/'baja.json').write_text(json.dumps({'t':{'day':'2026-12-21'}}))
    n = Nasa({})
    P.run(now=NOW,env={},http=n,region="baja")
    dest = work/'data'/'daypass-baja.json'
    t("Baja off and no calls", json.loads(dest.read_bytes())["pass"] is None and not n.log)
    P.run(now=NOW,env={"SFC_BAJA_PASS":"1"},http=n,region="baja")
    data=json.loads(dest.read_bytes())
    t("Baja uses its own file and never writes the main pass", data.get("region")=="baja" and
      data["pass"]==result and OUT.read_text()=='main stays' and not n.log)
    publish_baja(data)
    # The outer timeout can stop the job before collection or during publication.
    # Only a complete null pass for this attempt may stand in for missing output.
    dump = json.dump
    def cut_output(obj, handle, **kw):
        if obj.get("region")=="baja" and obj.get("pass") is not None:
            handle.write('{"v":1,')
            raise KeyboardInterrupt
        return dump(obj,handle,**kw)
    later = NOW + dt.timedelta(minutes=1)
    for label, stop in [("collection",patch.object(P,"collect",side_effect=KeyboardInterrupt)),
                        ("publication",patch.object(json,"dump",new=cut_output))]:
        dest.write_text(json.dumps(data))
        interrupted = False
        with stop:
            try:
                P.run(now=later,env={"SFC_BAJA_PASS":"1"},http=n,region="baja")
            except KeyboardInterrupt:
                interrupted = True
        try:
            after = json.loads(dest.read_bytes())
        except (OSError, ValueError):
            after = None
        t("Baja stopped during "+label+" leaves a fresh complete null pass", interrupted and
          after==dict(v=1,region="baja",built=P.stamp(later),**{"pass":None}) and OUT.read_text()=='main stays')
    with patch.object(P.os, "replace", wraps=os.replace) as replace:
        old_mask = os.umask(0o077)
        try:
            P.run(now=later,env={"SFC_BAJA_PASS":"1"},http=n,region="baja")
        finally:
            os.umask(old_mask)
    moves = [(pathlib.Path(a), pathlib.Path(b)) for (a,b),_ in replace.call_args_list if pathlib.Path(b)==dest]
    t("Baja publishes beside its destination", len(moves)==2 and all(a.parent==b.parent for a,b in moves))
    t("Baja remains readable after replacing the file", dest.stat().st_mode & 0o777 == 0o644)
    t("Baja retry still has the checked pass", json.loads(dest.read_bytes())["pass"]==result)
    # A new posting can replace the file before full_day or status.json
    # completes. The next runner may have only two readings for this grid.
    status = folder/'status.json'
    previous = status.read_bytes()
    np.savez_compressed(folder/(name+'.npz'), f=field+4)
    (work/'data'/'baja.json').write_text(json.dumps({'t':{'day':'invalid'}}))
    P.run(now=NOW,env={"SFC_BAJA_PASS":"1"},http=n,region="baja")
    t("Baja interrupted build leaves previous status", status.read_bytes()==previous and
      json.loads(dest.read_bytes())['pass'] is None)
    (work/'data'/'baja.json').write_text(json.dumps({'t':{'day':'2026-12-21'}}))
    newer = [('new'+s,la,lo,when,71.) for s,la,lo,when,_ in rows]
    original = P.buoy_rows
    try:
        P.buoy_rows = lambda *args: newer[:2]
        P.run(now=NOW,env={"SFC_BAJA_PASS":"1"},http=n,region="baja")
        refreshed = P.load(folder)
        t("Baja revised pass cannot borrow the previous three buoy checks",
          json.loads(dest.read_bytes())['pass'] is None and set(refreshed[name]['off'])=={'new0','new1'})
        verified = P.choose(folder,refreshed,NOW,newer[2:],"",area)
        t("Baja unchanged revision may accumulate new checks", verified and verified['buoys']=={'n':3,'mid':0.0})
        legacy = {name:dict(kept=True,updated='1',off={'x':0,'y':0,'z':0})}
        t("Baja missing revision evidence is not a match", P.choose(folder,legacy,NOW,newer[:2],"",area) is None)
    finally:
        P.buoy_rows = original
    original_main = OUT.read_bytes()
    def cut_main(obj, handle, **kw):
        if "pass" in obj:
            handle.write('{"v":1,')
            raise KeyboardInterrupt
        return dump(obj,handle,**kw)
    with patch.object(json,"dump",new=cut_main):
        try:
            P.run(now=later,env={},http=n)
        except KeyboardInterrupt:
            pass
    t("Main pass interruption leaves previous bytes intact", OUT.read_bytes()==original_main)
    dest.unlink()
    (work/'data'/'baja.json').unlink()
baja_pass()

# switched off: nothing is asked and nothing is kept
n = Nasa({"12-22 21:40": {}}); p = run(n, on="0"); t("off: no request, no pass, no folder", p is None and not n.log and not (work / "in" / "daypass").exists() and run.code == 0, (p, n.hosts()))
n = Nasa({"12-22 21:40": {}}); t("any other word than 1 is off", run(n, on="true") is None and not n.log)

# 1: a good pass
n = Nasa({"12-22 21:40": {"share": .47}, "12-22 20:00": {"share": .3}, "12-22 10:20": {"share": .9}}); p = run(n)
t("the newest pass, with the satellite's own time and Pacific day", p and p["t"] == "2026-12-22T21:40Z" and p["day"] == "2026-12-22" and p["sat"] == "NOAA-20" and 46 <= p["seen"] <= 49, p and {k: v for k, v in p.items() if k != "t16"})
v = cells(p); g = p["grid"]; near = lambda la, lo: v[round((la - g["lat0"]) / g["res"]), round((lo - g["lon0"]) / g["res"])]
t("south row first, on NASA's own grid", g["ny"] == NY and g["nx"] == NX and abs(g["lat0"] - N.S_) < 1e-6 and abs(g["lon0"] - N.W_) < 1e-6 and g["res"] == .02, g)
t("66 degrees reads 66 where it was clear, and blank where it wasn't", abs(45 + .16 * near(32.388, -119.525) - 66) < .1 and near(31.5, -117.3) == 255, (near(32.388, -119.525), near(31.5, -117.3)))
t("land and lakes stay blank", near(33.4, -118.42) == 255 and near(33.35, -115.9) == 255)
t("the buoys it was checked against are in the file", p["buoys"]["n"] >= 3 and abs(p["buoys"]["mid"]) < .1, p["buoys"])
t("one search, one login, one small download a pass, only our box", n.hosts() == ["cmr", "urs"] + ["opendap"] * 3 and f"[{N.I0}:1:{N.I1}][{N.J0}:1:{N.J1}]" in urllib.parse.unquote(n.log[2][1]), n.hosts())
t("every request says who we are, and the token goes only where the data is", all("support@saltwaterdashboard.com" in str(h) for *_, h in n.log) and "tok123" not in str(n.log[:2]))
q = urllib.parse.parse_qs(urllib.parse.urlsplit(n.log[0][1]).query); t("the search asks for our water and one day back", q["collection_concept_id"] == ["C2147488020-POCLOUD"] and q["bounding_box"] == ["-120.6,30.3,-115.8,34.5"] and q["temporal"] == ["2026-12-22T00:10:00Z,"], q)
t("check: it passes the publish gate", check.check_daypass(json.load(open(OUT)), now=NOW) == [], check.check_daypass(json.load(open(OUT)), now=NOW))
good = json.load(open(OUT))
n2 = Nasa(n.passes); p2 = run(n2, keep=True, now=NOW + dt.timedelta(hours=1)); t("next build, nothing new: one search and no login, same pass", n2.hosts() == ["cmr"] and p2["t"] == p["t"] and p2["t16"] == p["t16"], n2.hosts())
n2 = Nasa({**n.passes, "12-22 23:50": {"share": .1}}); p2 = run(n2, keep=True, now=NOW + dt.timedelta(hours=2)); t("a newer pass that saw too little is fetched once and doesn't replace it", n2.got() == 1 and p2["t"] == p["t"])
n3 = Nasa(n2.passes); run(n3, keep=True, now=NOW + dt.timedelta(hours=3)); t("and isn't fetched again", n3.hosts() == ["cmr"], n3.hosts())
n4 = Nasa(n2.passes, upd={"12-22 21:40": "b"}); run(n4, keep=True, now=NOW + dt.timedelta(hours=3)); t("a pass NASA posts again is fetched again", n4.got() == 1, n4.hosts())
n5 = Nasa({}, bad={"cmr": 503}); p5 = run(n5, keep=True, now=NOW + dt.timedelta(hours=4)); t("NASA down: the pass in hand stands", p5 and p5["t"] == p["t"] and "503" in run.out, run.out)
p5 = run(Nasa({}, bad={"cmr": 503}), keep=True, now=at("12-23 21:39")); t("until it is 24 hours old", p5 and p5["t"] == p["t"])
p5 = run(Nasa({}, bad={"cmr": 503}), keep=True, now=at("12-23 21:41")); t("then it goes", p5 is None); run(Nasa({}, bad={"cmr": 503}), keep=True, now=at("12-23 21:56")); t("and so does its copy", not list((work / "in" / "daypass").glob("20261222214000*.npz")) and "20261222214000" not in (work / "in" / "daypass" / "status.json").read_text())

# 8: the day's full map ends it; the evening pass of the day after doesn't care about it
run(Nasa({"12-22 21:40": {}})); app("2026-12-22"); t("the day's full map ends it", run(Nasa({"12-22 21:40": {}}), keep=True) is None)
fresh(); (work / "data" / "app.json").unlink(); t("no chart to compare with: the pass still goes", run(Nasa({"12-22 21:40": {}}), keep=True) is not None)
fresh(); buoys(when=("12-23 10:06",)); app("2026-12-22"); p = run(Nasa({"12-22 21:40": {}, "12-23 10:10": {}}), keep=True, now=at("12-23 13:00")); t("a night pass is the next day's", p and p["day"] == "2026-12-23" and p["t"] == "2026-12-23T10:10Z", p and p["t"])

# NASA cuts its files every 10 minutes, so one crossing can come in two: they are one pass
two = {"12-22 21:30": {"share": .65}, "12-22 21:40": {"frm": .65, "share": 1}}; p = run(Nasa(two))
t("a crossing cut over two files is one pass, with the time of the part that saw more", p and p["seen"] >= 99 and p["t"] == "2026-12-22T21:30Z" and (cells(p) != 255).sum() / P.WATER.sum() > .99, p and (p["t"], p["seen"]))
t("check: it passes the publish gate too", check.check_daypass(json.load(open(OUT)), now=NOW) == [])
fresh(); buoys(which=[("46001", 32.0, -120.3), ("46002", 32.6, -120.3), ("46003", 33.2, -120.3)]); p = run(Nasa({"12-22 21:30": {"share": .15}, "12-22 21:40": {"frm": .85, "share": .95}}), keep=True); t("two small halves together can be enough", p and p["seen"] in (24, 25, 26), (p and p["seen"], run.out))
p = run(Nasa({"12-22 21:30": {"share": .65}})); q2 = Nasa(two); p = run(q2, keep=True); t("the second half joins when it is posted, and the first isn't fetched again", p and p["seen"] >= 99 and q2.got() == 1, (p and p["seen"], q2.hosts()))
p = run(Nasa({"12-22 20:00": {"share": .65}, "12-22 21:40": {"frm": .65, "share": 1}})); t("another crossing never fills a pass in", p and p["t"] == "2026-12-22T21:40Z" and 33 <= p["seen"] <= 37, p and (p["t"], p["seen"]))
for a, b, what, left in ((66, 72, "smaller", (64, 66)), (72, 66, "larger", (34, 36))):
    p = run(Nasa({"12-22 21:30": {"share": .65, "f": a}, "12-22 21:40": {"frm": .65, "share": 1, "f": b}})); t(f"the {what} half 6 degrees off its own buoys is left out, and the good one stands", p and left[0] <= p["seen"] <= left[1] and max(c for c in cells(p).ravel() if c != 255) * .16 + 45 < 67, p and (p["seen"], p["buoys"]))
for bad in ("12-22 21:30", "12-22 21:40"):
    run(Nasa({**two, "12-22 21:30": {"share": .55}, "12-22 21:40": {"frm": .55, "share": 1}})); q3 = {"12-22 21:30": {"share": .55}, "12-22 21:40": {"frm": .55, "share": 1}}; q3[bad]["f"] = 72
    p = run(Nasa(q3, upd={bad: "b"}), keep=True); t(f"a half posted again is checked again ({bad[-5:]})", p and p["seen"] < 60 and max(c for c in cells(p).ravel() if c != 255) * .16 + 45 < 67, p and (p["seen"], p["buoys"]))
p = run(Nasa({"12-22 21:30": {"share": .97}, "12-22 21:40": {"frm": .97, "share": 1}}, )); t("a sliver with no buoy of its own goes with the rest", p and p["seen"] >= 99, p and p["seen"])
run(Nasa(two)); p = run(Nasa({}, bad={"cmr": 503}), keep=True, now=at("12-23 21:35")); t("too old by its own time, it goes whole", p is None, p and (p["t"], p["seen"]))
# one file NASA can't serve, and a damaged second posting
class Part(Nasa):
    def __call__(s, req, timeout):
        if "20261222214000" in req.full_url and "opendap" in req.full_url: s.log.append(("opendap", req.full_url, {})); raise urllib.error.HTTPError(req.full_url, s.code, "", {}, None)
        return Nasa.__call__(s, req, timeout)
for code in (500, 404):
    n = Part({"12-22 21:40": {}, "12-22 20:00": {}}); n.code = code; p = run(n); t(f"HTTP {code} for one file: the pass before it is shown", p and p["t"] == "2026-12-22T20:00Z", (p, run.out))
    n = Nasa(n.passes); p = run(n, keep=True); t("and that file is asked for again next build", p and p["t"] == "2026-12-22T21:40Z" and n.got() == 1, n.hosts())
n = Nasa({f"12-22 {h}": {} for h in ("21:40", "20:00", "10:20", "08:40", "06:50")}, bad={"opendap": 500}); run(n); t("a server that is down isn't asked for every file", n.got() == 2, n.hosts())
run(Nasa({"12-22 21:40": {}})); n = Nasa({"12-22 21:40": "junk"}, upd={"12-22 21:40": "b"}); p = run(n, keep=True); t("a damaged second posting doesn't cost the good copy in hand", p and p["t"] == "2026-12-22T21:40Z" and n.got() == 1, (p, run.out))
n = Nasa({"12-22 21:40": {"share": .8}}, upd={"12-22 21:40": "b"}); p = run(n, keep=True); t("and it is asked for again", p and p["seen"] >= 78 and n.got() == 1, (p and p["seen"], n.hosts()))

run(Nasa({"12-22 21:40": {}})); [x.unlink() for x in (work / "in" / "daypass").glob("*.npz")]; got = 0
for _ in range(6): n = Nasa({"12-22 21:40": "junk"}, upd={"12-22 21:40": "b"}); run(n, keep=True); got += n.got()
t("a damaged posting with no good copy left is asked for three times, no more", got == 3, got)
n = Part({"12-22 21:40": {}, "12-22 20:00": {}}); n.code = 429; run(n); t("asked to slow down: nothing more is asked", n.got() == 1, n.hosts())
class Gone(Nasa):
    def __call__(s, req, timeout):
        if "opendap" in req.full_url and "20261222200000" not in req.full_url: s.log.append(("opendap", req.full_url, {})); raise urllib.error.HTTPError(req.full_url, 404, "", {}, None)
        return Nasa.__call__(s, req, timeout)
g = {"12-22 23:20": {}, "12-22 21:40": {}, "12-22 20:00": {}}; n = Gone(g); p = run(n); t("two files that are listed and missing don't hide the pass before them", p and p["t"] == "2026-12-22T20:00Z", (p, run.out)); fresh(); got = 0
for _ in range(5): n = Gone(g); run(n, keep=True); got += n.got()
t("and each is asked for three times, no more", got == 7, got)

class Cut(Part):   # the connection ends before the file does
    def __call__(s, req, timeout):
        if "20261222214000" in req.full_url and "opendap" in req.full_url:
            import http.client; s.log.append(("opendap", req.full_url, {})); r = io.BytesIO(b""); r.read = lambda n: (_ for _ in ()).throw(http.client.IncompleteRead(b"x", 9)); return r
        return Nasa.__call__(s, req, timeout)
for code in (400, 410, "cut"):
    fresh(); got, ok = 0, True
    for k in range(5): n = (Cut if code == "cut" else Part)({"12-22 21:40": {}, "12-22 20:00": {}}); n.code = code; p = run(n, keep=True); got += n.got(); ok = ok and p and p["t"] == "2026-12-22T20:00Z"
    t(f"a file that answers {code} never hides the pass before it, and is asked for three times", ok and got == 4, (got, run.out))

# what must leave the choice out
def out(name, passes, want="", prep=None, **k):
    fresh()
    if prep: prep()
    n = Nasa(passes) if isinstance(passes, dict) else passes; p = run(n, keep=True, **k); t(f"left out: {name}", p is None and run.code == 0 and want in run.out, (p and p["t"], run.out)); return n
out("no pass at all", {})
out("all cloud", {"12-22 21:40": {"share": 0}})
WESTERN = [("46001", 32.0, -120.3), ("46002", 32.6, -120.3), ("46003", 33.2, -120.3)]; out("under a fifth of the water, with buoys enough", {"12-22 21:40": {"share": .18}}, prep=lambda: buoys(which=WESTERN)); fresh(); buoys(which=WESTERN); t("a little over a fifth is enough", run(Nasa({"12-22 21:40": {"share": .22}}), keep=True) is not None, run.out)
out("only lower-quality readings", {"12-22 21:40": {"q": 4}})
out("2.5 degrees warmer than the buoys", {"12-22 21:40": {"f": 68.5}}, "buoys"); out("2.5 degrees colder", {"12-22 21:40": {"f": 63.5}}, "buoys")
t("1.8 degrees off is let through", run(Nasa({"12-22 21:40": {"f": 67.8}})) is not None)
out("only two buoys to check it with", {"12-22 21:40": {}}, "buoys", prep=lambda: buoys(which=BUOYS[:2]))
out("no buoy read near that time", {"12-22 21:40": {}}, "buoys", prep=lambda: buoys(when=("12-22 19:26",)))
out("no buoy file", {"12-22 21:40": {}}, "buoys", prep=lambda: os.remove(work / "in" / "m_buoy.csv"))
out("Celsius labeled", {"12-22 21:40": {"unit": "celsius"}}, "kelvin"); out("upside down", {"12-22 21:40": {"flip": True}}, "grid"); out("cut short", {"12-22 21:40": {"shape": 100}}, "size")
out("another time's file", {"12-22 21:40": {"off_h": -12}}, "time"); out("a tenth of it 104 degrees", {"12-22 21:40": {"hot": .1}}, "range"); out("30 degrees water", {"12-22 21:40": {"f": 40}}, "range")
n = out("not a data file", {"12-22 21:40": "junk"}, "unreadable")
[run(Nasa(n.passes), keep=True) for _ in range(2)]; n = Nasa(n.passes); run(n, keep=True); t("a file that is damaged three times isn't asked for again", n.hosts() == ["cmr"], n.hosts())
n = out("impossible water", {"12-22 21:40": {"f": 40}}); n = Nasa(n.passes); run(n, keep=True); t("a file refused for what is in it isn't asked for again", n.hosts() == ["cmr"], n.hosts())
out("no login set", {"12-22 21:40": {}}, "no Earthdata login", login=False)
out("login refused", Nasa({"12-22 21:40": {}}, bad={"urs": 401}), "login refused"); n = out("data refused", Nasa({"12-22 21:40": {}, "12-22 20:00": {}}, bad={"opendap": 403}), "login refused"); t("a refusal isn't repeated for every pass", n.got() == 1)
n = out("NASA stalls", Nasa({"12-22 21:40": {}, "12-22 20:00": {}}, bad={"opendap": "slow"}), "timed out"); t("a stall isn't repeated for every pass", n.got() == 1)
out("the catalog answers with a web page", Nasa({}, bad={"cmr": "junk"}), "unreadable"); out("the catalog stalls", Nasa({}, bad={"cmr": "slow"}), "timed out")
out("a pass from the future", {"12-23 03:00": {}})
p = run(Nasa({"12-22 21:40": {"f": 40}, "12-22 20:00": {}})); t("a bad newest pass gives way to the good one before it", p and p["t"] == "2026-12-22T20:00Z", p and p["t"])
buoys(); fresh(); buoys(which=BUOYS[:2]); run(Nasa({"12-22 21:40": {}}), keep=True); buoys(which=BUOYS[2:], name="now_buoy.csv"); n = Nasa({"12-22 21:40": {}}); p = run(n, keep=True)
t("the hourly buoy file counts too, and a pass waiting for buoys isn't downloaded again", p is not None and n.hosts() == ["cmr"], (p, n.hosts()))
os.remove(work / "in" / "m_buoy.csv"); os.remove(work / "in" / "now_buoy.csv"); t("once checked, it stays checked", run(Nasa({"12-22 21:40": {}}), keep=True) is not None)
fresh(); shutil.rmtree(work / "in" / "daypass", ignore_errors=True); run(Nasa({"12-22 21:40": {}}), keep=True); (work / "in" / "daypass" / "status.json").write_text("{broken"); t("a damaged memory starts over", run(Nasa({"12-22 21:40": {}}), keep=True) is not None)
[f.write_bytes(b"x") for f in (work / "in" / "daypass").glob("*.npz")]; p = run(Nasa({}, bad={"cmr": 503}), keep=True); t("a damaged kept pass is left out, and the build goes on", p is None and run.code == 0, run.out)
n = Nasa({"12-22 21:40": {}}); t("and it is fetched again", run(n, keep=True) is not None and n.got() == 1)
class Drip:   # a server that sends a byte a second never trips a socket's own limit
    def __call__(s, req, timeout):
        import time; time.sleep(30)
fresh(); import time as _t; a = _t.monotonic(); p = run(Drip(), keep=True, budget=2); t("a hard end to its time", p is None and _t.monotonic() - a < 12 and "timed out" in run.out, run.out)
n = Nasa({"12-22 21:40": {}, "12-22 20:00": {}})
single = run(n, archive=True)
feed = work / "in" / "daypass" / "row.json"
t("all checked crossings with no extra request or change to daypass.json",
  feed.exists() and [row["t"] for row in json.loads(feed.read_bytes())["passes"]] ==
  ["2026-12-22T21:40Z", "2026-12-22T20:00Z"] and n.got() == 2
  and single["t"] == "2026-12-22T21:40Z" and 'passes' not in json.loads(OUT.read_bytes()))
OUT.write_text("{}"); real = P.choose; P.choose = lambda *a, **k: 1 / 0
with contextlib.redirect_stdout(io.StringIO()): code = P.run(now=NOW, env={"SFC_DAY_PASS": "1"}, http=Nasa({}))
P.choose = real; t("whatever goes wrong here, the build goes on and no pass is published", code == 0 and json.load(open(OUT))["pass"] is None)

# the publish gate
def spoil(f, now=NOW): x = json.loads(json.dumps(good)); f(x["pass"]); return check.check_daypass(x, now=now)
t("check: no pass is fine", check.check_daypass({"v": 1, "built": "2026-12-23T00:10Z", "pass": None}, now=NOW) == [])
t("check: the wrong format fails", check.check_daypass({"v": 2, "pass": None}, now=NOW) and check.check_daypass({"v": 1}, now=NOW))
expires = dt.datetime.strptime(good["pass"]["t"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc) + dt.timedelta(hours=24)
t("check: one second before expiry is usable", not spoil(lambda x: None, now=expires - dt.timedelta(seconds=1)))
t("check: at exactly 24 hours the pass expires", spoil(lambda x: None, now=expires))
t("check: over 24 hours old fails", spoil(lambda x: None, now=at("12-23 21:45"))); t("check: a time ahead fails", spoil(lambda x: x.update(t="2026-12-23T02:00Z", day="2026-12-22")))
t("check: a day that isn't the time's fails", spoil(lambda x: x.update(day="2026-12-21"))); t("check: a cut-off map fails", spoil(lambda x: x.update(t16=x["t16"][:4000])))
t("check: stray character in main pass readings fails", spoil(lambda x: x.update(t16=x["t16"][:12]+"!"+x["t16"][12:])))
t("check: too little water fails", spoil(lambda x: x.update(seen=12))); t("check: a file that says 47 and holds nothing fails", spoil(lambda x: x.update(t16="t16:" + base64.b64encode(b"\xff" * (NY * NX)).decode())))
t("check: a map somewhere else fails", spoil(lambda x: x["grid"].update(lat0=20))); t("check: too few buoys fails", spoil(lambda x: x["buoys"].update(n=2))); t("check: too far off the buoys fails", spoil(lambda x: x["buoys"].update(mid=2.4)))
t("check: impossible temperatures fail", spoil(lambda x: x.update(t16="t16:" + base64.b64encode(np.where(cells(x) == 255, 255, 250).astype("u1").tobytes()).decode())))

# the build
yml = (ROOT / ".github/workflows/daily.yml").read_text(); i = yml.find("python3 day_pass.py")
step = yml[yml.rfind("- name:", 0, i):yml.find("- name:", i)]
t("the build runs it after the buoys and before the publish gate", 0 < yml.find("python3 now.py || echo \"::warning::No buoy") < i < yml.find("run: python3 check.py"))
t("off unless Kyle's switch says 1, and the login is handed over only then", "SFC_DAY_PASS: ${{ vars.SFC_DAY_PASS || '0' }}" in step and step.count("vars.SFC_DAY_PASS == '1' && secrets.EARTHDATA_") == 2 and "timeout " in step and "||" in step[step.find("day_pass.py"):], step)
t("not in the buoys-only lane, which carries the live site's", "env.SFC_LANE != 'quick'" in step and "daypass.json" in lanes.CARRY["quick"] and "daypass.json" not in lanes.CARRY["hourly"])
t("published, not committed", all(f"web/data/{n}" in (ROOT / ".gitignore").read_text().splitlines() for n in ("daypass.json", "daypass-baja.json")))
# the step's own lines, with a python3 that only writes down how it was called and then fails
import subprocess, textwrap
def ran(switch):
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d); fake = d / "python3"; fake.write_text('#!/bin/sh\necho "$* baja=${SFC_BAJA_PASS:-none}" >> "$CALLS"\nexit 1\n'); fake.chmod(0o755)
        lines = textwrap.dedent(step[step.index("run:") + 4:].lstrip("| ").lstrip("\n"))
        got = subprocess.run(["bash", "-e", "-c", lines], cwd=d, env={"PATH": f"{d}:/usr/bin:/bin", "CALLS": str(d / "calls"), "SFC_DAY_PASS": switch}, capture_output=True, text=True)
        return got.returncode, (d / "calls").read_text().splitlines(), got.stdout.count("::warning::")
t("Baja's pass runs second, by the same switch; neither one's failure stops the build", ran("1") == (0, ["day_pass.py baja=none", "day_pass.py --region baja baja=1"], 2), ran("1"))
t("with the switch off Baja's isn't started", ran("0") == (0, ["day_pass.py baja=none"], 1), ran("0"))
t("Baja's comes after baja.py, whose newest day it reads", 0 < yml.find("python3 baja.py") < yml.find("day_pass.py --region baja") < yml.find("run: python3 check.py"))
t("the buoys-only lane carries Baja's too; no other lane does", "daypass-baja.json" in lanes.CARRY["quick"] and "daypass-baja.json" not in lanes.CARRY["hourly"])
src = (PIPE / "now.py").read_text(); t("now.py keeps the buoy readings it already downloads", "now_buoy.csv" in src)
print(f"{n_ok} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)
