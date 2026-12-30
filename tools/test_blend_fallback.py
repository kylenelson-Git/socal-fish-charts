"""A chart without NOAA's sharp map (SFC_BLEND_FALLBACK, Dec 13, 2026; the requirement: plans/status/outage-fallback-requirement.md).
No network: fetch.py's downloads are faked, and the map builds run the real pipeline scripts on made-up inputs (a blend, a sharp
map with a front the blend smooths over, and 12 buoys that read the sharp water), in a throwaway folder.

  1  fetch.py decides, per build, from what downloaded and the existing last-good-copy rule (72 h for the sharp map):
       a young copy (10 h): used, as today, no fallback; past 72 h with the blend and buoys good: exit 0 and "blend_only" with
       the switch on, exit 2 ("CORE INPUTS MISSING") with it off; the blend missing too, or the buoys: exit 2 with the switch on.
  2  The builds (fetch.py --local, big_model, big_export, b_text, make_app_data, check.py, heads.py, as daily.yml runs them):
       a  the sharp map there, switch off: the chart as main makes it;
       b  the sharp map missing past its limit, switch on: the build succeeds, says what it was built from (stats.src "blend",
          the blend's day), claims no sharp day, draws no breaks, no history days, its accuracy is its own hidden-buoy test,
          the publish checks pass it, and the heads-up line is first and says so;
       c  the sharp map back, same folder, switch on: the same chart as (a) (only the build time differs), no leftover flag;
       d  the sharp map missing, switch off: fetch.py stops the build as main does.
  3  check.py: an honest blend chart passes; a stale blend (8 days), one with no day at all, one that claims a sharp day or
     breaks, one over the 1.5 °F accuracy limit (summer blends come close: the limit is not loosened, the chart is refused and
     the site keeps its last one), and a normal chart with an old sharp day each fail.
  4  Switch off = the scripts without this change: the reference copies in tools/fixtures/blend-ref (the seven scripts as they
     were before the fallback, MANIFEST.json says from which commit; vendored so this runs in CI's one-commit checkout too) on
     input (a) make the same app.json, history.json and heads as this branch with the switch off, and stop the same way on (d).
     Two intentional differences: history masks land on both scales and counts clear water over water only (tools/test_maps_stay.py),
     and no breaks where the sharp map saw nothing (4c, tools/test_break_clouds.py).
  5  The switch and its notes (review, Dec 13): daily.yml reads it from the repository variable SFC_BLEND_FALLBACK, off when
     not set; fetch.py's log lines: a ::warning:: on every blend build, a ::notice:: and a run-summary line when the fallback
     starts and when it ends, a ::warning:: when the switch is off and a blend chart could have been built, and when the
     variable holds something other than 0 or 1.

    python3 tools/test_blend_fallback.py            (about 3 minutes; the gate: python3 tools/run_gate.py --only test_blend_fallback.py)
"""
import base64, contextlib, datetime as dt, importlib, io, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent; PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
from big_cfg import LON0, LAT0, LON1, LAT1   # noqa: E402
REF = ROOT / "tools" / "fixtures" / "blend-ref"   # the seven scripts before this change (section 4)
SCRIPTS = ("fetch.py", "big_model.py", "big_export.py", "b_text.py", "make_app_data.py", "check.py", "heads.py")
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

NOW = dt.datetime.now(dt.timezone.utc)
DAYS = [(NOW - dt.timedelta(days=n)).strftime("%Y-%m-%d") for n in range(6, 0, -1)]   # the six newest days, yesterday last
work = Path(tempfile.mkdtemp(prefix="scb-blend-"))

# ---------------- made-up inputs ----------------
def water(lat, lon, k, sharp):
    """deg C: warmer south and east, and a north-south front near 118.6 W that moves east a little each day. The blend sees it a
    little softer, but still steep enough that big_export.py draws breaks on it when nothing stops it (2b's control)."""
    w = 0.03 if sharp else 0.04
    return 14.0 + 0.9 * (LAT1 - lat) + 0.3 * (lon - LON0) + 1.4 / (1 + np.exp(-(lon - (-118.6 + 0.03 * k)) / w))
def grid_csv(path, head, units, step, lat0, lat1, lon0, lon1, hh, sharp, box=None):
    la = np.round(np.arange(lat1, lat0 - 1e-9, -step), 4); lo = np.round(np.arange(lon0, lon1 + 1e-9, step), 4)
    LA, LO = np.meshgrid(la, lo, indexing="ij"); out = [",".join(head), ",".join(units)]
    for k, d in enumerate(DAYS):
        v = water(LA, LO, k, sharp)
        if box: v = np.where((LA >= box[0]) & (LA <= box[1]) & (LO >= box[2]) & (LO <= box[3]), v, np.nan)
        cols = [np.char.mod("%.3f", v.ravel())]
        rows = np.char.add(np.char.add(f"{d}T{hh}Z,", np.char.mod("%.2f", LA.ravel())), np.char.add(",", np.char.mod("%.2f", LO.ravel())))
        rows = np.char.add(np.char.add(rows, ","), np.char.replace(cols[0], "nan", "NaN"))
        if sharp: rows = np.char.add(rows, ",5")
        out += rows.tolist()
    open(path, "w").write("\n".join(out) + "\n")
BUOYS = [("46025", 33.749, -119.053), ("46047", 32.433, -119.533), ("46053", 34.248, -119.841), ("46054", 34.274, -120.459),
         ("46069", 33.67, -120.2), ("46258", 32.75, -117.5), ("46266", 32.957, -117.279), ("46268", 34.022, -118.578),
         ("46086", 32.499, -118.052), ("46219", 33.221, -119.882), ("46221", 33.855, -118.633), ("46232", 32.517, -117.425)]
def buoy_csv(path):
    out = ["station,longitude,latitude,time,WTMP,station_name", ",degrees_east,degrees_north,UTC,degree_C,"]
    t = NOW.replace(minute=0, second=0, microsecond=0) - dt.timedelta(days=8)
    while t < NOW - dt.timedelta(minutes=30):
        k = min(5, max(0, 5 - (NOW.date() - t.date()).days + 1))
        for s, la, lo in BUOYS:
            f = float(water(la, lo, k, True)) + 0.15 * np.sin(2 * np.pi * t.hour / 24) + 0.05 * ((int(s) % 7) - 3) / 3
            out.append(f"{s},{lo},{la},{t.strftime('%Y-%m-%dT%H:%M:%SZ')},{f:.2f},Buoy {s}")
        t += dt.timedelta(hours=1)
    open(path, "w").write("\n".join(out) + "\n")
SRC = work / "src"; SRC.mkdir()
grid_csv(SRC / "m_mur.csv", ["time", "latitude", "longitude", "analysed_sst"], ["UTC", "degrees_north", "degrees_east", "degree_C"],
         0.02, LAT0, LAT1, LON0, LON1, "09:00:00", False)
grid_csv(SRC / "m_l3s.csv", ["time", "latitude", "longitude", "sea_surface_temperature", "quality_level"], ["UTC", "degrees_north", "degrees_east", "degree_C", ""],
         0.02, LAT0 - 0.01, LAT1 + 0.01, LON0 - 0.01, LON1 + 0.01, "12:00:00", True, box=(32.3, 34.3, -120.0, -117.2))
buoy_csv(SRC / "m_buoy.csv")
NOSHARP = work / "src-nosharp"; NOSHARP.mkdir()
for f in ("m_mur.csv", "m_buoy.csv"): shutil.copy(SRC / f, NOSHARP / f)

# ---------------- 1. fetch.py's decision, downloads faked ----------------
os.chdir(work); (work / "f" / "in").mkdir(parents=True); os.chdir(work / "f")
fetch = importlib.import_module("fetch")
ago = lambda h: (fetch.NOW - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%MZ")
BOX = [LON0, LAT0, LON1, LAT1]
def fetch_run(switch, fail, l3s_copy_h=None, mur_copy=True):
    """fetch.main() with the network faked: the feeds in `fail` don't download; the rest copy the made-up files. The sharp map's
    last good copy (from the cache, as daily.yml restores it) is l3s_copy_h hours old, or there is none."""
    shutil.rmtree("in"); os.mkdir("in"); st = {}
    if l3s_copy_h is not None: shutil.copy(SRC / "m_l3s.csv", "in/m_l3s.csv"); st["m_l3s"] = {"good": ago(l3s_copy_h), "box": BOX}
    if mur_copy and "m_mur" in fail: shutil.copy(SRC / "m_mur.csv", "in/m_mur.csv"); st["m_mur"] = {"good": ago(100), "box": BOX}   # too old to use
    json.dump(st, open("in/status.json", "w"))
    def fake_get(name, urls, report, **kw):   # (**kw: polite-noaa adds known_gone=)
        if name in fail or name not in ("m_l3s", "m_mur", "m_buoy"):
            report[name] = {"ok": False, "errors": [{"url": "u", "curl": "curl: (22) The requested URL returned error: 404", "unknown": False}], "unknown": False}; return False
        shutil.copy(SRC / f"{name}.csv", f"in/{name}.csv"); ok, info = fetch.check(name, f"in/{name}.csv"); report[name] = {"ok": ok, "url": "fake", **info}; return ok
    fetch.get = fake_get
    env = {"SFC_BLEND_FALLBACK": switch, "SFC_GOES": "0"}; old = {k: os.environ.get(k) for k in env}; os.environ.update(env)
    sys.argv = ["fetch.py"]; code = None; said = io.StringIO()   # fetch.py's own lines ("FAIL m_buoy ...") kept out of this test's output
    try:
        with contextlib.redirect_stdout(said): fetch.main()
    except SystemExit as e: code = e.code
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    return code, json.load(open("fetch_report.json")), os.path.exists("in/m_l3s.csv")
import ndbc   # noqa: E402  (the buoys' second route: faked to fail too, so a missing buoy feed stays missing)
ndbc.table = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no network in this test"))
code, rep, l3s = fetch_run("1", {"m_l3s"}, l3s_copy_h=10)
check("1a_sharp_map_missing_a_few_hours_uses_its_copy_as_today", code == 0 and rep["core_ok"] and rep["m_l3s"].get("stale") and not rep.get("blend_only") and l3s, (code, rep.get("m_l3s")))
code, rep, l3s = fetch_run("1", {"m_l3s"}, l3s_copy_h=73)
check("1b_past_72h_blend_and_buoys_good_switch_on_builds_blend_only", code == 0 and rep.get("blend_only") is True and rep["core_ok"] is False and not l3s, (code, rep.get("blend_only")))
code, rep, l3s = fetch_run("0", {"m_l3s"}, l3s_copy_h=73)
check("1c_same_with_switch_off_stops_as_main", code == 2 and "blend_only" not in rep and rep["core_ok"] is False, (code, rep.get("blend_only")))
code, rep, l3s = fetch_run("1", {"m_l3s"}, l3s_copy_h=71.9)
check("1d_just_under_72h_the_copy_still_stands_in", code == 0 and rep["core_ok"] and not rep.get("blend_only"), (code, rep.get("blend_only")))
code, rep, _ = fetch_run("1", {"m_l3s", "m_mur"}, l3s_copy_h=80)
check("1e_both_maps_missing_switch_on_stops_as_today", code == 2 and not rep.get("blend_only"), (code, rep.get("blend_only")))
code, rep, _ = fetch_run("1", {"m_l3s", "m_buoy"}, l3s_copy_h=80)
check("1f_sharp_and_buoys_missing_switch_on_stops_as_today", code == 2 and not rep.get("blend_only"), (code, rep.get("blend_only")))
code, rep, l3s = fetch_run("1", set())
check("1g_everything_downloads_no_flag", code == 0 and rep["core_ok"] and "blend_only" not in rep and l3s, (code, rep.get("blend_only")))
os.chdir(work)

# ---------------- 2. the builds ----------------
LAYERS = ("b_sea.npy", "b_ds.npy", "b_dmain.npy", "b_U.npy", "b_depth.npy", "b_base.json")
def folder(name):
    d = work / name; (d / "pipeline" / "site").mkdir(parents=True); (d / "web" / "data").mkdir(parents=True)
    for f in LAYERS: os.symlink(PIPE / f, d / "pipeline" / f)
    return d
def build(d, src, switch, code_dir=PIPE):
    """daily.yml's 'Build the water data' chain, then the publish checks and the heads-up step, with fetch.py --local."""
    env = dict(os.environ, SFC_BLEND_FALLBACK=switch, SFC_GOES="1", MPLBACKEND="Agg", OMP_NUM_THREADS="1", GITHUB_REPOSITORY="", GITHUB_ACTIONS="")
    pd_ = d / "pipeline"; log = []
    def run(*a):
        r = subprocess.run([sys.executable, str(code_dir / a[0]), *a[1:]], cwd=pd_, env=env, capture_output=True, text=True, timeout=900)
        log.append((a[0], r.returncode, (r.stdout + r.stderr)[-1500:])); return r.returncode
    status = 0
    for step in (("fetch.py", "--local", str(src)), ("big_model.py",), ("big_export.py",), ("b_text.py",), ("make_app_data.py",)):
        status = run(*step)
        if status: break
    if status:
        (pd_ / "build_failed").write_text("1")
        return {"status": status, "log": log}
    gate = run("check.py"); heads = run("heads.py")
    app = json.load(open(d / "web" / "data" / "app.json")); hist = json.load(open(d / "web" / "data" / "history.json"))
    return {"status": 0, "gate": gate, "heads_rc": heads, "app": app, "hist": hist, "log": log, "report": json.load(open(pd_ / "fetch_report.json"))}
def same(a, b):   # two charts alike but for when they were built
    strip = lambda x: {k: v for k, v in x.items() if k not in ("built", "asof")}
    return strip(a) == strip(b)
def same_history(before, after, grid):
    # The old export filled land with blend temperatures. Correct only the reference, using the fixed coastline and
    # the reference's sharp and blend maps for the clear percentage (pipeline/make_app_data.py, tools/test_maps_stay.py).
    sea = np.load(PIPE / "b_sea.npy")
    if sea.dtype != bool or sea.shape != (grid["ny"], grid["nx"]) or not sea.any() or sea.all(): return False
    with open(work / "m" / "pipeline" / "site" / "data.json") as f:
        ref = {r["k"]: r["v"] for r in json.load(f)}
    if sea.shape != (ref["ny"], ref["nx"]): return False
    sea = sea.ravel()
    def cells(s, tag):
        if not s.startswith(tag + ":"): raise ValueError(f"expected a {tag} map")
        a = np.frombuffer(base64.b64decode(s.split(":", 1)[1], validate=True), "u1")
        if a.size != sea.size: raise ValueError(f"wrong {tag} map size")
        return a
    if not np.array_equal(cells(ref["sea"], "u8"), sea): return False
    if [d[:10] for d in ref["sdays"]] != DAYS or [d["day"] for d in before["days"]] != DAYS: return False
    if len(after["days"]) != len(DAYS): return False
    blend_days = [d[:10] for d in ref["days"]]
    expected = []
    for i, (old, new) in enumerate(zip(before["days"], after["days"])):
        water = sea & (cells(ref["cube"][blend_days.index(old["day"])], "t8") != 255)
        clear = round(100 * int((water & (cells(ref["scube"][i], "t8") != 255)).sum()) / max(1, int(water.sum())))
        t = cells(old["t"], "t8").copy()
        t[~sea] = 255
        # t16 wasn't in the reference. Both scales must leave precisely the same pixels blank.
        if not np.array_equal(cells(new["t16"], "t16") == 255, t == 255): return False
        # No GOES gap fill in this fixture. Only the unfilled sharp pixels over water qualify.
        observed = sea & (cells(ref["scube"][i], "t8") != 255)
        mask = base64.b64encode(np.packbits(observed)).decode()
        expected.append(dict(old, seen=mask, t="t8:" + base64.b64encode(t).decode(), clear=clear, t16=new["t16"]))
    return dict(before, built=after["built"], days=expected) == after


A = build(folder("a"), SRC, "0")
check("2a_sharp_map_there_switch_off_builds", A["status"] == 0 and A["gate"] == 0 and A["app"]["sdays"] == DAYS and A["app"]["stats"].get("fromSharp") and A["app"]["brk"]
      and "src" not in A["app"]["stats"] and not any("sharp" in x or "blend" in x for x in A["app"]["heads"]), {k: A.get(k) for k in ("status", "gate")} | {"log": A["log"][-2:]})

dB = folder("b"); B = build(dB, NOSHARP, "1")
ok = B["status"] == 0
check("2b_no_sharp_map_switch_on_the_build_succeeds", ok, B.get("log"))
if ok:
    app, st = B["app"], B["app"]["stats"]
    check("2b_says_what_it_was_built_from", st.get("src") == "blend" and st.get("blendDay") == DAYS[-1] and st.get("w") == 0.0, st)
    check("2b_claims_no_sharp_day", app["sdays"] == [] and st.get("fromSharp") is None and B["hist"]["days"] == [], (app["sdays"], st.get("fromSharp")))
    check("2b_draws_no_breaks", app["brk"] == [], len(app["brk"]))
    # the control that gives 2b teeth: the blend chart is steep enough for breaks (0.22 °F a nm), so none drawn means none were allowed
    steep = np.load(dB / "pipeline" / "b_gB.npy"); steep = int(((steep >= 0.22) & (np.load(PIPE / "b_ds.npy") > 0.6)).sum())
    check("2b_control_the_blend_is_steep_enough_to_draw_breaks_on", steep > 500, steep)
    check("2b_headline_says_blend", "NASA’s blend" in app["headline"]["h1"] and app["headline"]["lede"].startswith("NOAA’s sharp satellite map didn’t download")
          and "break that repeats" not in app["headline"]["lede"], app["headline"])
    check("2b_accuracy_is_its_own_hidden_buoy_test", 0 < st["loo"] <= 1.5 and st["nbuoy"] >= 3, st)
    check("2b_publish_checks_pass_it", B["gate"] == 0 and any("app.json: passed" in x[2] for x in B["log"] if x[0] == "check.py"), [x for x in B["log"] if x[0] == "check.py"])
    h = app.get("heads") or []
    check("2b_heads_up_first_line_says_so", h and h[0].startswith("No sharp satellite map") and "over 72 hours old" in h[0] and "blend tuned to the buoys" in h[0]
          and "breaks aren’t drawn" in h[0], h)
    check("2b_heads_up_words_state_conditions_only", not any(w in " ".join(h).lower() for w in ("no-go", " go ", "safe", " ai ", "a.i.")), h)
    check("2b_chart_time_is_now_not_an_old_copy", app.get("asof") and abs((dt.datetime.strptime(app["asof"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
          - dt.datetime.now(dt.timezone.utc)).total_seconds()) < 3600, app.get("asof"))
    check("2b_fetch_report_marks_it", B["report"].get("blend_only") is True, B["report"].get("blend_only"))

C = build(dB, SRC, "1")
check("2c_sharp_map_back_same_folder_switch_on_same_chart_as_switch_off_no_leftover", C["status"] == 0 and C["gate"] == 0 and same(C["app"], A["app"]) and C["hist"] == {**A["hist"], "built": C["hist"]["built"]}
      and "blend_only" not in C["report"] and C["app"]["heads"] == A["app"]["heads"], C.get("log", [])[-1:] if C["status"] else
      {k: (C["app"].get(k), A["app"].get(k)) for k in set(C["app"]) | set(A["app"]) if k not in ("built", "asof") and C["app"].get(k) != A["app"].get(k)})
dD = folder("d"); D_ = build(dD, NOSHARP, "0")
check("2d_no_sharp_map_switch_off_stops_at_fetch_as_main", D_["status"] == 2 and len(D_["log"]) == 1 and "CORE INPUTS MISSING" in D_["log"][0][2], D_["log"])

# ---------------- 3. the publish checks ----------------
check_mod = importlib.import_module("check")
if B["status"] == 0:
    good = B["app"]; ca = check_mod.check_app
    check("3a_honest_blend_chart_passes", ca(good) == [], ca(good))
    stale = json.loads(json.dumps(good)); stale["stats"]["blendDay"] = (NOW - dt.timedelta(days=8)).strftime("%Y-%m-%d")
    check("3b_stale_blend_fails_fresh_and_live", any("newest blend day" in x for x in ca(stale)) and any("newest blend day" in x for x in ca(stale, live=False)), ca(stale))
    old11 = json.loads(json.dumps(good)); old11["stats"]["blendDay"] = (NOW - dt.timedelta(days=11)).strftime("%Y-%m-%d"); old11["built"] = (NOW - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%MZ")
    # (Dec 28, 2026, plans/old-chart.md: the live site's own chart has no age limit any more; refusing it stopped the buoys, wind and everything else)
    check("3c_blend_11_days_old_fails_as_a_new_chart_but_the_live_one_goes_out_again", ca(old11) == [f"newest blend day is {old11['stats']['blendDay']}"] and ca(old11, live=True) == [], (ca(old11), ca(old11, live=True)))
    noday = json.loads(json.dumps(good)); noday["stats"].pop("blendDay")
    check("3d_no_satellite_day_at_all_fails", "no satellite day" in ca(noday), ca(noday))
    nosrc = json.loads(json.dumps(good)); nosrc["stats"].pop("src")
    check("3e_empty_sharp_days_without_the_blend_mark_fails", "no satellite day" in ca(nosrc), ca(nosrc))
    claim = json.loads(json.dumps(good)); claim["stats"]["fromSharp"] = DAYS[-1]
    check("3f_blend_chart_claiming_a_sharp_day_fails", any("claims a sharp day" in x for x in ca(claim)), ca(claim))
    claim = json.loads(json.dumps(good)); claim["brk"] = A["app"]["brk"][:2]
    check("3g_blend_chart_with_breaks_fails", any("claims a sharp day or breaks" in x for x in ca(claim)), ca(claim))
    over = json.loads(json.dumps(good)); over["stats"]["loo"] = 1.52
    check("3j_blend_chart_over_the_1_5F_limit_is_refused_like_any_chart", any("accuracy check failed" in x for x in ca(over)) and any("accuracy check failed" in x for x in ca(over, live=True)), ca(over))
    norm = json.loads(json.dumps(A["app"])); norm["sdays"] = [(NOW - dt.timedelta(days=8)).strftime("%Y-%m-%d")]
    check("3h_normal_chart_with_old_sharp_day_still_fails", any("newest satellite day" in x for x in ca(norm)), ca(norm))
    check("3i_normal_chart_passes", ca(A["app"]) == [], ca(A["app"]))

# ---------------- 4. switch off = the scripts before this change (vendored, so it runs in CI) ----------------
import hashlib   # noqa: E402
man = json.load(open(REF / "MANIFEST.json"))
check("4z_reference_copies_are_whole_and_listed", sorted(man["files"]) == sorted(SCRIPTS)
      and all(hashlib.sha256((REF / f).read_bytes()).hexdigest() == h for f, h in man["files"].items()), man.get("files"))
gitdir = os.path.realpath(PIPE)
if subprocess.run(["git", "-C", gitdir, "cat-file", "-e", f"{man['from']}^{{commit}}"], capture_output=True).returncode == 0:   # (not in CI's one-commit checkout)
    check("4y_reference_copies_are_that_commits_scripts", all(subprocess.run(["git", "-C", gitdir, "show", f"{man['from']}:pipeline/{f}"], capture_output=True).stdout == (REF / f).read_bytes() for f in SCRIPTS))
mp = work / "ref-pipeline"; mp.mkdir()
for f in os.listdir(PIPE):   # the reference versions of the scripts this change touches; everything else as here
    if f.endswith(".py"): shutil.copy(PIPE / f, mp / f)
for f in SCRIPTS: shutil.copy(REF / f, mp / f)
M = build(folder("m"), SRC, "0", code_dir=mp)
no_brk = lambda a: {k: v for k, v in a.items() if k != "brk"}   # the breaks under cloud came out on purpose Dec 26, 2026 (tools/test_break_clouds.py): compared on their own in 4c
history_ok = M["status"] == 0 and same_history(M["hist"], A["hist"], M["app"]["grid"])
check("4a_switch_off_makes_the_reference_chart", history_ok and same(no_brk(M["app"]), no_brk(A["app"])),
      {"history matches": history_ok, "chart differences": [k for k in set(M["app"]) | set(A["app"]) if k not in ("brk", "built", "asof") and M["app"].get(k) != A["app"].get(k)]} if M["status"] == 0 else M["log"][-1:])
# 4c: in water well inside the sharp map's box the breaks are the reference's, both ways; outside the box the reference drew some and this draws none
def on_lines(brk):   # points every 0.002 degrees along the lines
    return np.array([(y0 + t * (y1 - y0), x0 + t * (x1 - x0)) for l in brk for (x0, y0), (x1, y1) in zip(l[:-1], l[1:])
                     for t in np.linspace(0, 1, max(2, int(max(abs(x1 - x0), abs(y1 - y0)) / 0.002)))]).reshape(-1, 2)
if M["status"] == 0:
    from scipy.spatial import cKDTree
    pr, pa = on_lines(M["app"]["brk"]), on_lines(A["app"]["brk"])
    room = lambda p, by: (p[:, 0] > 32.3 + by) & (p[:, 0] < 34.3 - by) & (p[:, 1] > -120.0 + by) & (p[:, 1] < -117.2 - by)   # by: degrees inside the box
    apart = lambda p, q: float(cKDTree(q).query(p)[0].max()) if len(p) and len(q) else None
    a_in, r_in = apart(pa[room(pa, 0.05)], pr), apart(pr[room(pr, 0.05)], pa)
    check("4c_the_breaks_in_water_the_sharp_map_saw_are_the_references_and_there_are_none_elsewhere", a_in is not None and r_in is not None and max(a_in, r_in) < 0.005
          and room(pa, -0.02).all() and (~room(pr, -0.02)).sum() > 100, {"apart": (a_in, r_in), "outside, this and the reference": (int((~room(pa, -0.02)).sum()), int((~room(pr, -0.02)).sum()))})
Mn = build(folder("mn"), NOSHARP, "0", code_dir=mp)
core_line = lambda out: [x for x in out.splitlines() if x.startswith("CORE INPUTS MISSING")]   # (this branch adds a ::warning:: line after it: 5f)
check("4b_no_sharp_map_the_reference_stops_at_fetch_too", Mn["status"] == 2 and core_line(Mn["log"][0][2]) and core_line(Mn["log"][0][2]) == core_line(D_["log"][0][2]), (Mn["log"], D_["log"]))

# ---------------- 5. the switch and its notes ----------------
yml = (ROOT / ".github" / "workflows" / "daily.yml").read_text()
check("5a_daily_yml_reads_the_switch_from_the_repository_variable_off_when_not_set", "SFC_BLEND_FALLBACK: ${{ vars.SFC_BLEND_FALLBACK || '0' }}" in yml
      and 'SFC_BLEND_FALLBACK: "1"' not in yml)
nd = work / "notes"; (nd / "in").mkdir(parents=True); os.chdir(nd)
summ = nd / "summary.md"; keep_env = {k: os.environ.get(k) for k in ("SFC_BLEND_FALLBACK", "GITHUB_STEP_SUMMARY")}
def notes(switch, blend_only, could, t):
    os.environ["SFC_BLEND_FALLBACK"] = switch; os.environ["GITHUB_STEP_SUMMARY"] = str(summ)
    return fetch.blend_notes(blend_only, could, "2026-12-12T06:16Z", now=t)
try:
    t0 = dt.datetime(2026, 12, 16, 7, 0, tzinfo=dt.timezone.utc)
    n1 = notes("1", True, True, t0); n2 = notes("1", True, True, t0 + dt.timedelta(hours=1)); n3 = notes("1", False, False, t0 + dt.timedelta(hours=2))
    n4 = notes("0", False, True, t0); n5 = notes("yes", False, True, t0); n6 = notes("0", False, False, t0)
finally:
    os.chdir(work)
    for k, v in keep_env.items():
        if v is None: os.environ.pop(k, None)
        else: os.environ[k] = v
sm = summ.read_text() if summ.exists() else ""
check("5b_first_blend_build_a_notice_and_a_warning", any(x.startswith("::notice title=Blend fallback started::") for x in n1) and any(x.startswith("::warning::No sharp map since 2026-12-16T07:00Z") for x in n1), n1)
check("5c_next_blend_build_the_warning_again_not_the_notice", not any("::notice" in x for x in n2) and any(x.startswith("::warning::No sharp map since 2026-12-16T07:00Z") for x in n2), n2)
check("5d_sharp_map_back_a_notice_that_it_ended", any(x.startswith("::notice title=Blend fallback ended::") for x in n3) and not (nd / "in" / "blend_since.txt").exists(), n3)
check("5e_run_summary_page_says_when_it_started_and_ended", "Blend fallback started" in sm and "Blend fallback ended" in sm, sm)
check("5f_switch_off_and_a_blend_chart_could_have_been_built_a_warning_naming_the_variable", any("::warning::" in x and "SFC_BLEND_FALLBACK is 0" in x and "set it to 1" in x for x in n4), n4)
check("5g_an_unknown_value_is_called_out_and_means_off", any("SFC_BLEND_FALLBACK='yes' was ignored" in x for x in n5), n5)
check("5h_a_normal_build_says_nothing", n6 == [], n6)

shutil.rmtree(work, ignore_errors=True)
print(f"\n{passes} passed, {len(fails)} failed")
if fails: print("FAILED:", fails)
sys.exit(1 if fails else 0)
