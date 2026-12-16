"""v0.8.9: NOAA-20/21 VIIRS afternoon looks fill the water-color map's cloud gaps (v0.18.1: and NASA's Aqua MODIS, matched
with a line, each afternoon satellite tested on its own)
- big_chl.py on made-up satellite files (no network): VIIRS is shifted to Sentinel-3's level, a day with no clear morning
  look becomes a day of its own, VIIRS only fills where Sentinel-3 saw cloud, and the hidden-look test drops VIIRS when its
  readings are bad
- fetch.py asks for both VIIRS feeds over the chart box; heads.py lists them in status.json but never as a heads-up
- the app: the Temps bar's water-color note names the afternoon satellites only when the map has them

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v089.py http://127.0.0.1:8796/
"""
import ast, asyncio, datetime as dt, json, math, os, pickle, shutil, subprocess, sys, tempfile, pathlib
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)

# ---------- the pipeline, on made-up files ----------
sys.path.insert(0, str(PIPE))
from big_cfg import LON0, LAT0, LON1, LAT1, RES, NX, NY, INNER, cell
sea = np.load(PIPE / "b_sea.npy"); ds = np.load(PIPE / "b_ds.npy")
DAYS = [dt.date(2026, 12, 1) + dt.timedelta(days=k) for k in range(6)]
LA, LO = np.meshgrid(LAT0 + np.arange(NY) * RES, LON0 + np.arange(NX) * RES, indexing="ij")
def truth(k):   # log10 chlorophyll: green near shore, blue offshore, a pattern that drifts, real change day to day
    return -1.0 + 0.8 * np.exp(-ds / 8.0) + 0.12 * np.sin(LO * 9 + 0.6 * k) * np.cos(LA * 7) + 0.03 * k
# cloud: OLCI (mid-morning) sees the west only on days 0-2, nothing on day 3, the west and middle on day 4, a little on day 5;
# VIIRS (afternoon) sees everything on days 0-4 and hasn't posted day 5 yet (it runs about 2 days behind)
WEST = LO < -118.4; MID = LO < -117.6; BAND = MID & ~WEST; SOUTH_STRIP = (LA < 31.2)
OLCI_CLEAR = [WEST, WEST, WEST, np.zeros_like(WEST), MID, SOUTH_STRIP]
def rows(k, clear, spacing, off, noise, rng, box=None, extra=None):
    T = truth(k) + off + (rng.normal(0, noise, LA.shape) if noise else 0) + (extra if extra is not None else 0)
    step = int(round(spacing / RES)); I = np.arange(0, NY, step); J = np.arange(0, NX, step); out_ = []
    for i in I:
        for j in J:
            if not sea[i, j] or not clear[i, j]: continue
            la, lo = LAT0 + i * RES, LON0 + j * RES
            if box and not (box[1] <= la <= box[3] and box[0] <= lo <= box[2]): continue
            out_.append((la, lo, 10 ** T[i, j]))
    return out_
def write(path, passes):
    with open(path, "w") as f:
        f.write("time,altitude,latitude,longitude,chlor_a\nUTC,m,degrees_north,degrees_east,mg m^-3\n")
        for t, rr in passes:
            for la, lo, c in rr: f.write(f"{t},0.0,{la:.5f},{lo:.5f},{c:.4f}\n")
            if not rr: f.write(f"{t},0.0,{LAT0:.5f},{LON0:.5f},NaN\n")   # a pass that saw only cloud still has rows
def write_aq(path, passes):   # Aqua MODIS from erdMWchla1day: "chlorophyll", 0-360 longitudes, one map a day at noon UTC
    with open(path, "w") as f:
        f.write("time,altitude,latitude,longitude,chlorophyll\nUTC,m,degrees_north,degrees_east,mg m-3\n")
        for t, rr in passes:
            for la, lo, c in rr: f.write(f"{t},0.0,{la:.4f},{lo + 360:.4f},{c:.5f}\n")
AQ_A, AQ_B = -0.3, 0.7   # Sentinel-3 = AQ_A + AQ_B * Aqua (log10): Aqua reads relatively higher the greener the water
def build(work, viirs_noise, aq_noise=None):
    rng = np.random.default_rng(7)
    for f in ("big_chl.py", "big_cfg.py", "s3join.py", "b_sea.npy", "b_ds.npy"): shutil.copy(PIPE / f, work / f)
    np.save(work / "b_bestF.npy", np.where(sea, 62.0 + 0.5 * np.sin(LO * 3), np.nan))
    (work / "in").mkdir()
    olci = [(f"{d}T18:00:00Z", rows(k, OLCI_CLEAR[k], 0.02, 0.0, 0.0, rng)) for k, d in enumerate(DAYS)]
    inner = [(f"{d}T18:00:00Z", rows(k, OLCI_CLEAR[k], 0.01, 0.0, 0.0, rng, INNER)) for k, d in enumerate(DAYS)]
    write(work / "in/m_S3A.csv", olci); write(work / "in/olci_S3A.csv", inner)
    write(work / "in/m_S3B.csv", [(f"{DAYS[0]}T17:20:00Z", [])]); write(work / "in/olci_S3B.csv", [(f"{DAYS[0]}T17:20:00Z", [])])
    allc = np.ones_like(WEST)
    for s, off in (("N20", math.log10(1.25)), ("N21", math.log10(1.5))):   # VIIRS reads 1.25 and 1.5 times Sentinel-3
        # on day 4 the afternoon reads 0.3 higher in the band Sentinel-3 also saw: Sentinel-3 must win there
        write(work / f"in/v_{s}.csv", [(f"{d}T19:30:00Z", rows(k, allc, 0.0225, off, viirs_noise, rng, extra=np.where(BAND, 0.3, 0.0) if k == 4 else None))
                                       for k, d in enumerate(DAYS[:5])])
    if aq_noise is not None:   # Aqua sees everything every day, day 5 included (VIIRS hasn't posted it)
        write_aq(work / "in/v_AQ.csv", [(f"{d}T12:00:00Z", [(la, lo, 10 ** ((math.log10(c) - AQ_A) / AQ_B + (rng.normal(0, aq_noise) if aq_noise else 0)))
                                                            for la, lo, c in rows(k, allc, 0.02, 0.0, 0.0, rng)]) for k, d in enumerate(DAYS)])
    p = subprocess.run([sys.executable, "big_chl.py"], cwd=work, capture_output=True, text=True, timeout=900)
    if p.returncode: return None, p.stderr[-1500:]
    return pickle.load(open(work / "b_chl.pkl", "rb")), p.stdout

good_dir = pathlib.Path(tempfile.mkdtemp()); R, log = build(good_dir, 0.0)
check("pipeline_runs_with_viirs", R is not None, log)
if R:
    V = [l for l in log.splitlines() if l.startswith("VIIRS:")]
    info = ast.literal_eval(V[0][len("VIIRS: "):]) if V else {}
    m = info.get("match", {})
    check("level_matched_to_sentinel3", abs(m.get("N20", {}).get("off", 9) + math.log10(1.25)) < 0.02 and abs(m.get("N21", {}).get("off", 9) + math.log10(1.5)) < 0.02, m)
    check("viirs_used_and_in_the_map", info.get("used") is True and R["cpm"] is True, (info.get("used"), R.get("cpm")))
    days = R["cdays"][:-1]
    check("cloudy_morning_day_is_kept", str(DAYS[3]) in days, days)
    n3 = R["cnotes"][days.index(str(DAYS[3]))] if str(DAYS[3]) in days else ""
    check("its_note_says_afternoon_only", "NOAA-20 and NOAA-21 early afternoon only" in n3 and "Sentinel" not in n3, n3)
    n4 = R["cnotes"][days.index(str(DAYS[4]))] if str(DAYS[4]) in days else ""
    check("mixed_day_note", n4.startswith("Sentinel-3A pass, mid-morning, with NOAA-20 and NOAA-21 early afternoon filling in"), n4)
    # VIIRS only where Sentinel-3 was cloudy: on day 4, the band both saw (where the afternoon reads 0.3 high) must be
    # Sentinel-3's value, and the east (VIIRS only) must sit at Sentinel-3's level, not VIIRS's own
    k4 = days.index(str(DAYS[4])); M4 = R["ccube"][k4]; T4 = truth(4)
    band_sea = sea & BAND & (ds > 3) & ~np.isnan(M4); east_sea = sea & ~MID & (ds > 3) & ~np.isnan(M4)
    e_b = float(np.median(np.abs(M4 - T4)[band_sea])); e_e = float(np.median(np.abs(M4 - T4)[east_sea])); bias_e = float(np.median((M4 - T4)[east_sea]))
    check("sentinel3_wins_where_it_saw", e_b < 0.05, e_b)
    check("viirs_fills_at_sentinel3_level", e_e < 0.04 and abs(bias_e) < 0.02, (e_e, bias_e))
    # the composite: the east's newest look is day 4 (VIIRS), not the older Sentinel-3 west-only days
    age = R["cage"]; ea = age[sea & ~MID & ~SOUTH_STRIP & (ds > 3)]
    check("composite_east_is_fresh", np.mean(ea == k4) > 0.9, np.unique(ea, return_counts=True))
    check("stats_text", "VIIRS" in R["cstats"]["what"] and "Hidden-look test" in R["cstats"]["result"] and "NOAA-20 read 1.25 times" in R["cstats"]["result"], R["cstats"])

bad_dir = pathlib.Path(tempfile.mkdtemp()); RB, logb = build(bad_dir, 0.35)   # VIIRS readings scrambled
check("pipeline_runs_with_bad_viirs", RB is not None, logb)
if RB:
    V = [l for l in logb.splitlines() if l.startswith("VIIRS:")]; info = ast.literal_eval(V[0][len("VIIRS: "):]) if V else {}
    t = info.get("test", {})
    check("hidden_look_test_drops_bad_viirs", info.get("used") is False and RB["cpm"] is False and t.get("m1", 0) > t.get("m0", 9) * 1.05, t)
    check("no_afternoon_words_when_dropped", not any("NOAA" in n for n in RB["cnotes"]) and "left out this run" in RB["cstats"]["result"], (RB["cnotes"], RB["cstats"]["result"][-300:]))
    check("cloudy_morning_day_gone_without_viirs", str(DAYS[3]) not in RB["cdays"], RB["cdays"])
# v0.18.1: Aqua MODIS, a third afternoon satellite. Good Aqua: matched with a line, used, and the newest look everywhere it
# saw; bad Aqua (scrambled): its own test (or the match) leaves it out while VIIRS stays
aq_dir = pathlib.Path(tempfile.mkdtemp()); RA, loga = build(aq_dir, 0.0, 0.0)
check("pipeline_runs_with_aqua", RA is not None, loga)
if RA:
    V = [l for l in loga.splitlines() if l.startswith("VIIRS:")]; info = ast.literal_eval(V[0][len("VIIRS: "):]) if V else {}
    ma = info.get("match", {}).get("AQ", {})
    check("aqua_matched_with_a_line", abs(ma.get("slope", 9) - AQ_B) < 0.05 and abs(ma.get("off", 9) - AQ_A) < 0.05 and ma.get("measured") is True, ma)
    check("aqua_used_and_named", "AQ" in info.get("kept", []) and RA["cpmBy"] == "NOAA-20/21 + Aqua" and "Aqua MODIS" in RA["cstats"]["stamp"]
          and "Aqua MODIS" in RA["cstats"]["what"] and "matched with a line" in RA["cstats"]["result"], (info.get("kept"), RA.get("cpmBy"), RA["cstats"]["stamp"]))
    days = RA["cdays"][:-1]; k5 = days.index(str(DAYS[5])) if str(DAYS[5]) in days else -1
    n5 = RA["cnotes"][k5] if k5 >= 0 else ""
    check("aqua_note_on_its_day", "Aqua MODIS afternoon filling in" in n5, n5)
    age = RA["cage"]; ok_ = sea & ~SOUTH_STRIP & (ds > 3)
    check("aqua_day_is_newest", k5 >= 0 and np.mean(age[ok_] == k5) > 0.9, k5)
    if k5 >= 0:
        M5 = RA["ccube"][k5]; m5 = ok_ & ~np.isnan(M5)
        check("aqua_fills_at_sentinel3_level", m5.sum() > 1000 and float(np.median(np.abs(M5 - truth(5))[m5])) < 0.04, float(np.median(np.abs(M5 - truth(5))[m5])) if m5.sum() else None)
aqb_dir = pathlib.Path(tempfile.mkdtemp()); RQ, logq = build(aqb_dir, 0.0, 0.35)
check("pipeline_runs_with_bad_aqua", RQ is not None, logq)
if RQ:
    V = [l for l in logq.splitlines() if l.startswith("VIIRS:")]; info = ast.literal_eval(V[0][len("VIIRS: "):]) if V else {}
    check("bad_aqua_left_out_viirs_kept", info.get("used") is True and "AQ" not in info.get("kept", ["AQ"]) and RQ["cpmBy"] == "NOAA-20/21"
          and not any("Aqua" in n for n in RQ["cnotes"]), (info.get("kept"), RQ.get("cpmBy"), info.get("solo", {}).get("AQ")))
shutil.rmtree(good_dir, ignore_errors=True); shutil.rmtree(bad_dir, ignore_errors=True); shutil.rmtree(aq_dir, ignore_errors=True); shutil.rmtree(aqb_dir, ignore_errors=True)

# ---------- fetch.py and heads.py ----------
cwd = os.getcwd(); os.chdir(tempfile.mkdtemp())
import importlib; fetch = importlib.import_module("fetch"); heads = importlib.import_module("heads")
G = {g[0]: g for g in fetch.GRID}
u20 = next(fetch.grid_urls(*G["v_N20"][1:])) if "v_N20" in G else ""
check("fetch_asks_for_both_viirs", "v_N20" in G and "v_N21" in G and "noaacwN20VIIRSchlaSectorUSDaily.csv?chlor_a" in u20 and "%2834.50625%29:3:%2830.29625%29" in u20
      and "%28-120.60625%29:3:%28-115.79625%29" in u20 and fetch.EXPECT["v_N21"] == fetch.EXPECT["m_S3A"] and fetch.MIN_TIMES["v_N20"] == 1, u20)
# v0.18: Sentinel-3's West Coast sector stops at 120.036 W, west of which NOAA refuses the whole request; start on the same
# 0.02-degree lattice just inside it (the inner box and VIIRS keep their own boxes)
s3 = [next(fetch.grid_urls(*G[k][1:])) for k in ("m_S3A", "m_S3B")]
ua = next(fetch.grid_urls(*G["v_AQ"][1:])) if "v_AQ" in G else ""
check("fetch_asks_for_aqua", "erdMWchla1day.csv?chlorophyll%5Blast-15:1:last%5D%5B%280.0%29%5D%5B%2830.3%29:2:%2834.5%29%5D%5B%28239.4%29:2:%28244.2%29%5D" in ua
      and G["v_AQ"][2] == ["pfeg", "upwell"] and fetch.EXPECT["v_AQ"][-1] == "chlorophyll" and fetch.MIN_TIMES["v_AQ"] == 1, ua)
check("sentinel3_request_inside_its_sector", all("%5B%28-120.01875%29:8:%28-115.79875%29%5D" in u for u in s3)
      and fetch.east_of(-117.29875, 0.02, fetch.S3_WEST) == -117.29875 and fetch.east_of(-120.59875, 0.02, -120.03625) == -120.01875, s3)
rep = {"run_utc": fetch.iso(), **{k: {"ok": True} for k in ("m_l3s", "m_mur", "m_buoy", "m_S3A", "m_S3B", "olci_S3A", "olci_S3B")}, "v_N20": {"ok": False}, "v_N21": {"ok": False}}
h, _ = heads.lines(rep, {"v_N20": {"unknownSince": fetch.iso(fetch.NOW - dt.timedelta(hours=50))}}, False)
check("viirs_down_is_not_a_heads_up", h == [], h)
check("status_lists_viirs", "v_N20" in heads.VIIRS and "v_N21" in heads.VIIRS and "v_AQ" in heads.VIIRS)
os.chdir(cwd)

# ---------- the app ----------
from playwright.async_api import async_playwright
async def note(pm, by=None):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        async def app_json(route):
            r = await route.fetch(); d = await r.json()
            if d.get("chl"): d["chl"]["pm"] = pm; d["chl"]["pmBy"] = by
            d["built"] = d["asof"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"); d["heads"] = []
            await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})
        await ctx.route("**/data/app.json*", app_json)
        st = {"mode": "temps", "ov": "chl", "cross": False, "cur": "off", "legMini": True, "port": 0}
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(st))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map"); await pg.wait_for_timeout(3500)
        r = await pg.evaluate("""() => ({ note: document.querySelector('#tbNote').textContent, ver: document.querySelector('#ver').textContent,
          credit: [...document.querySelectorAll('p.fine')].map(p => p.textContent).join(' '), h: document.querySelector('#tbNote').getBoundingClientRect().height })""")
        await b.close(); r["errs"] = errs; return r
async def run():
    a = await note(True); b = await note(False); c = await note(True, "NOAA-20/21 + Aqua")
    check("note_names_afternoon_satellites", "Sentinel-3 (morning) + NOAA-20/21 (afternoon) satellites" in a["note"] and "newest clear look" in a["note"], a["note"])
    check("note_plain_without_them", b["note"].startswith("Copernicus Sentinel-3 satellites") and "NOAA" not in b["note"], b["note"])
    check("note_fits_three_lines", a["h"] <= 3 * 19 + 2, a["h"])
    check("note_names_aqua_when_in", "Sentinel-3 (morning) + NOAA-20/21 + Aqua (afternoon) satellites" in c["note"] and c["h"] <= 3 * 19 + 2, (c["note"], c["h"]))
    check("credits_and_version", "NOAA-20/21 VIIRS" in a["credit"] and "Aqua MODIS" in a["credit"] and tuple(int(x) for x in a["ver"].split(".")) >= (0, 18, 1), (a["ver"], a["credit"][-200:]))
    check("no_page_errors", not a["errs"] and not b["errs"] and not c["errs"], a["errs"] + b["errs"] + c["errs"])
asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False))
print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
sys.exit(1 if fails else 0)
