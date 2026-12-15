"""Water color: an afternoon satellite whose measured match looks wrong falls back to its usual match (DEFAULT_FIT) instead of
being dropped (plans/chl-aqua-fallback.md, Dec 15, 2026: Aqua MODIS's measured slope 0.29 was under the 0.3 floor, so its clear
Dec 12-13 looks never reached the map while Sentinel-3 saw only cloud).
- big_cfg.choose_match: a fine measured match is unchanged; too few shared spots still give the usual match; a measured match
  that is unusual() falls back to the usual one (measured False); dropped when the usual one is unusual too, or when after it
  the satellite still reads more than 1.5 times off Sentinel-3 on the spots both saw (a 4x bias)
- big_chl.py on made-up files (no network): such an Aqua is matched with its usual line and goes through its own hidden-look
  test (listed in rep["viirs"]["solo"]); a day built mostly from a satellite on its usual match is marked for the app
  (chl.est, "Aqua"), and its note says "estimated calibration"
- the app: that day's label reads "Dec 6 (Aqua, estimated calibration)" in the Temps bar's water-color line and the spot readout

    python3 tools/test_chl_fallback.py [http://127.0.0.1:8796/]   (the app part needs the site served there; the gate does it)
"""
import ast, datetime as dt, json, math, os, pickle, shutil, subprocess, sys, tempfile, pathlib
import numpy as np
ROOT = pathlib.Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
import big_cfg
BASE = sys.argv[1] if len(sys.argv) > 1 else None
fails = []
def check(name, ok, got=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:600]}"))
    if not ok: fails.append(name)

# ---------- 1. the match choice, on made-up pairs ----------
choose = getattr(big_cfg, "choose_match", None)
check("big_cfg has choose_match", callable(choose))
rng = np.random.default_rng(11)
def linefit(s_, pairs):   # big_chl.py's fit() for a satellite matched with a line
    x = np.concatenate([p_[0] for p_ in pairs]); y = np.concatenate([p_[1] for p_ in pairs]); b, a = np.polyfit(x, y, 1)
    return float(a), float(b), float(np.median(np.abs(y - (a + b * x))))
AQ_DEF = (-0.486, 0.600)
def pairs_from(xt, noise, shift=0.0, days=4):
    """(Aqua, Sentinel-3) log10 pairs: Sentinel-3 = AQ_DEF line of the true Aqua; the Aqua given carries noise and a shift"""
    out = {}
    for k, part in enumerate(np.array_split(xt, days)):
        y = AQ_DEF[0] + AQ_DEF[1] * part
        out[f"2026-12-{10 + k:02d}"] = (part + shift + rng.normal(0, noise, part.shape), y)
    return out
xt = rng.uniform(-1.0, 0.6, 4000)
if callable(choose):
    # unchanged: a fine measured match
    P = pairs_from(xt, 0.03)
    m, why = choose("AQ", P, linefit, AQ_DEF)
    a, b, sp = linefit("AQ", list(P.values()))
    check("fine measured match: unchanged", m is not None and m["measured"] is True and m["off"] == a and m["slope"] == b and m["spread"] == sp
          and m["n"] == 4000 and m["days"] == 4 and not why, (m, why))
    # unchanged: too few shared spots, the usual match
    Pf = pairs_from(xt[:200], 0.03, days=2)
    m, why = choose("AQ", Pf, linefit, AQ_DEF)
    check("too few spots: the usual match, as before", m is not None and m["measured"] is False and (m["off"], m["slope"]) == AQ_DEF and m["spread"] is None
          and m["n"] == 200, (m, why))
    # the fix: measured slope under 0.3 (noise flattens the line), the usual match stands in
    Pn = pairs_from(xt, 0.9)
    a_, b_, _ = linefit("AQ", list(Pn.values()))
    check("made-up noisy Aqua measures a slope under 0.3", b_ < 0.3 and big_cfg.unusual(a_, b_), (a_, b_))
    m, why = choose("AQ", Pn, linefit, AQ_DEF)
    check("measured slope under 0.3: kept on the usual match, measured False", m is not None and m["measured"] is False and (m["off"], m["slope"]) == AQ_DEF
          and m["n"] == 4000 and abs(m["fallback"]["slope"] - b_) < 1e-9, (m, why))
    check("its line says the usual match is used instead", why and "usual match is used instead" in why and "left out" not in why, why)
    # dropped: the usual match is unusual too
    m, why = choose("XX", Pn, linefit, (0.0, 0.2))
    check("usual match unusual too: dropped", m is None and "left out" in (why or ""), (m, why))
    # dropped: 4x biased after the usual match (Aqua reads 4x higher than the line expects: 10^(0.6 * shift) = 4 after it)
    Pb = pairs_from(xt, 0.9, shift=math.log10(4) / AQ_DEF[1])
    m, why = choose("AQ", Pb, linefit, AQ_DEF)
    check("4x biased after the usual match: dropped", m is None and "left out" in (why or "") and "times" in (why or ""), (m, why))
    # kept: 1.3x after the usual match is inside the guard
    Pk = pairs_from(xt, 0.9, shift=math.log10(1.3) / AQ_DEF[1])
    m, why = choose("AQ", Pk, linefit, AQ_DEF)
    check("1.3x after the usual match: kept", m is not None and m["measured"] is False and 1.2 < m["bias"] < 1.4, (m, why))
    check("the default fit itself passes unusual()", not big_cfg.unusual(*AQ_DEF))

# ---------- 2. big_chl.py on made-up files ----------
from big_cfg import LAT0, RES, NX, NY, INNER
sea = np.load(PIPE / "b_sea.npy"); ds = np.load(PIPE / "b_ds.npy")
DAYS = [dt.date(2026, 12, 1) + dt.timedelta(days=k) for k in range(6)]
LA, LO = np.meshgrid(LAT0 + np.arange(NY) * RES, big_cfg.LON0 + np.arange(NX) * RES, indexing="ij")
def truth(k):
    return -1.0 + 0.8 * np.exp(-ds / 8.0) + 0.12 * np.sin(LO * 9 + 0.6 * k) * np.cos(LA * 7) + 0.03 * k
WEST = LO < -118.4; MID = LO < -117.6; NONE = np.zeros_like(WEST); ALL = np.ones_like(WEST)
def rows(k, clear, spacing, fn=lambda T: T, box=None):
    T = fn(truth(k)); step = int(round(spacing / RES)); out_ = []
    for i in range(0, NY, step):
        for j in range(0, NX, step):
            if not sea[i, j] or not clear[i, j]: continue
            la, lo = LAT0 + i * RES, big_cfg.LON0 + j * RES
            if box and not (box[1] <= la <= box[3] and box[0] <= lo <= box[2]): continue
            out_.append((la, lo, 10 ** T[i, j]))
    return out_
def write(path, passes, var="chlor_a", lon360=False):
    with open(path, "w") as f:
        f.write(f"time,altitude,latitude,longitude,{var}\nUTC,m,degrees_north,degrees_east,mg m^-3\n")
        for t, rr in passes:
            for la, lo, c in rr: f.write(f"{t},0.0,{la:.5f},{lo + (360 if lon360 else 0):.5f},{c:.5f}\n")
            if not rr: f.write(f"{t},0.0,{LAT0:.5f},{big_cfg.LON0 + (360 if lon360 else 0):.5f},NaN\n")
def build(work, olci_clear, aq, viirs_days=5):
    """aq: k -> (clear mask, log10 truth -> Aqua's log10 reading); VIIRS (exact, 1.25x) for the first viirs_days days"""
    for f in ("big_chl.py", "big_cfg.py", "b_sea.npy", "b_ds.npy"): shutil.copy(PIPE / f, work / f)
    np.save(work / "b_bestF.npy", np.where(sea, 62.0 + 0.5 * np.sin(LO * 3), np.nan)); (work / "in").mkdir()
    write(work / "in/m_S3A.csv", [(f"{d}T18:00:00Z", rows(k, olci_clear[k], 0.02)) for k, d in enumerate(DAYS)])
    write(work / "in/olci_S3A.csv", [(f"{d}T18:00:00Z", rows(k, olci_clear[k], 0.01, box=INNER)) for k, d in enumerate(DAYS)])
    write(work / "in/m_S3B.csv", [(f"{DAYS[0]}T17:20:00Z", [])]); write(work / "in/olci_S3B.csv", [(f"{DAYS[0]}T17:20:00Z", [])])
    for s, off in ((("N20", math.log10(1.25)), ("N21", math.log10(1.25))) if viirs_days else ()):
        write(work / f"in/v_{s}.csv", [(f"{d}T19:30:00Z", rows(k, ALL, 0.0225, lambda T, o=off: T + o)) for k, d in enumerate(DAYS[:viirs_days])])
    write(work / "in/v_AQ.csv", [(f"{d}T12:00:00Z", rows(k, aq[k][0], 0.02, aq[k][1])) for k, d in enumerate(DAYS)], "chlorophyll", True)
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "big_chl.py"], cwd=work, capture_output=True, text=True, timeout=900, env=env)
    if p.returncode: return None, p.stderr[-1500:], {}
    V = [l for l in p.stdout.splitlines() if l.startswith("VIIRS:")]
    return pickle.load(open(work / "b_chl.pkl", "rb")), p.stdout, (ast.literal_eval(V[0][len("VIIRS: "):]) if V else {})
inv = lambda T: (T - AQ_DEF[0]) / AQ_DEF[1]   # Aqua's reading where the usual line gives Sentinel-3's T
# 2a. Aqua that measures a slope under 0.3 against Sentinel-3 (patchy errors, smooth enough to pass the speckle check, flatten
#     its line) but sits on the usual line on the spots both saw: matched with the usual line, and tested on its own
from scipy.ndimage import gaussian_filter
noise = gaussian_filter(np.random.default_rng(5).normal(0, 1, (NY, NX)), 12); noise *= 0.9 / noise[sea].std()
noise -= np.median(noise[sea & WEST])
OLCI_A = [WEST, WEST, WEST, NONE, MID, WEST]
w1 = pathlib.Path(tempfile.mkdtemp()); R1, log1, info1 = build(w1, OLCI_A, {k: (ALL, lambda T: inv(T) + noise) for k in range(6)})
check("big_chl runs with an Aqua whose measured match is unusual", R1 is not None, log1)
if R1:
    ma = info1.get("match", {}).get("AQ")
    check("Aqua kept in the match on its usual line (measured False)", ma is not None and ma.get("measured") is False
          and (round(ma["off"], 3), round(ma["slope"], 3)) == AQ_DEF and ma.get("fallback", {}).get("slope", 9) < 0.3, (ma, [l for l in log1.splitlines() if "Aqua" in l]))
    check("Aqua goes through its own hidden-look test", "AQ" in info1.get("solo", {}) and info1["solo"]["AQ"].get("days", 0) >= 3, info1.get("solo"))
    check("the stats text says why the usual match was used", "usual match" in R1["cstats"]["result"], R1["cstats"]["result"][-600:])
# 2b. Aqua 4x off after its usual line: left out before any test
w2 = pathlib.Path(tempfile.mkdtemp()); R2, log2, info2 = build(w2, OLCI_A, {k: (ALL, lambda T: inv(T) + noise + math.log10(4) / AQ_DEF[1]) for k in range(6)})
check("big_chl runs with a 4x-biased Aqua", R2 is not None, log2)
if R2:
    check("4x-biased Aqua left out, VIIRS kept", "AQ" not in info2.get("match", {}) and "AQ" not in info2.get("solo", {}) and info2.get("used") is True
          and any("Aqua MODIS" in l and "left out" in l for l in log2.splitlines()), (info2.get("match", {}).keys(), [l for l in log2.splitlines() if "Aqua" in l]))
# 2c. the label: Aqua on its usual line (too few shared spots: it sees only where Sentinel-3 is cloudy), exact, and no VIIRS:
#     days 0-4 are mostly Sentinel-3 (Aqua fills the strip east of 117.6 W), day 5 is Aqua only
OLCI_C = [MID, MID, MID, MID, MID, NONE]
w3 = pathlib.Path(tempfile.mkdtemp()); R3, log3, info3 = build(w3, OLCI_C, {k: (~OLCI_C[k], inv) for k in range(6)}, viirs_days=0)
check("big_chl runs with Aqua on its usual match", R3 is not None, log3)
if R3:
    days = R3["cdays"][:-1]; est = R3.get("cest")
    check("Aqua on its usual match used", "AQ" in info3.get("kept", []) and info3.get("match", {}).get("AQ", {}).get("measured") is False, info3)
    check("cest: one entry per day", isinstance(est, list) and len(est) == len(days), (est, days))
    if isinstance(est, list) and len(est) == len(days):
        k5 = days.index(str(DAYS[5])) if str(DAYS[5]) in days else -1
        k0 = days.index(str(DAYS[0])) if str(DAYS[0]) in days else -1
        check("the Aqua-only day is marked Aqua", k5 >= 0 and est[k5] == "Aqua", (days, est))
        check("a day mostly Sentinel-3 is not marked", k0 >= 0 and est[k0] is None, (days, est))
        check("its note says estimated calibration", k5 >= 0 and "estimated calibration" in R3["cnotes"][k5] and "estimated calibration" not in R3["cnotes"][k0], R3["cnotes"])
    # make_app_data passes it through as chl.est (only when a day is marked)
    src = (PIPE / "make_app_data.py").read_text(encoding="utf-8")
    check("make_app_data passes cest as chl.est", '"est"' in src and "cest" in src)
# measured path unchanged end to end: VIIRS exact at 1.25x is matched with its measured shift
if R2:
    m20 = info2.get("match", {}).get("N20", {})
    check("VIIRS measured match unchanged", m20.get("measured") is True and abs(m20.get("off", 9) + math.log10(1.25)) < 0.02, m20)
for w in (w1, w2, w3): shutil.rmtree(w, ignore_errors=True)

# ---------- 3. the app's words ----------
if BASE:
    import asyncio
    from playwright.async_api import async_playwright
    sys.path.insert(0, str(ROOT / "tools")); from fresh import fresh_data
    async def look(est):
        async with async_playwright() as p:
            b = await p.chromium.launch()
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles")
            await fresh_data(ctx)
            async def app_json(route):
                r = await route.fetch(); d = await r.json()
                d["chl"]["days"] = ["Dec 1", "Dec 2", "Dec 6"]; d["chl"]["pm"] = True; d["chl"]["pmBy"] = "Aqua"
                if est is not None: d["chl"]["est"] = est
                else: d["chl"].pop("est", None)
                await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})
            await ctx.route("**/data/app.json*", app_json)
            st = {"mode": "temps", "ov": "chl", "cross": False, "cur": "off", "legMini": True, "port": 0}
            await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(st))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
            pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_timeout(3500)
            note = await pg.evaluate("() => (document.querySelector('#tbNote') || {}).textContent || ''")
            await b.close(); return note, errs
    async def run():
        return await look([None, None, "Aqua"]), await look(None)
    (n1, e1), (n0, e0) = asyncio.run(run())
    check("Temps bar: the estimated day is labeled", "Dec 1–Dec 6 (Aqua, estimated calibration)." in n1 and not e1, (n1, e1))
    check("Temps bar: unchanged without chl.est", "Dec 1–Dec 6." in n0 and "estimated" not in n0 and not e0, (n0, e0))

print(f"{'FAILED: ' + str(fails) if fails else 'all passed'}")
sys.exit(1 if fails else 0)
