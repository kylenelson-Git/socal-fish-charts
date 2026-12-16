"""NOAA outage handling (v0.8.0), without touching the network:
- fetch.py: "unknown datasetID" and page-not-found answers are told apart from an empty query; a failed feed falls back to its
  own last good copy while that copy is young enough, never to another product; the status remembers the last good
  download and since when NOAA hasn't recognized a dataset, and forgets it when the feed comes back
- the stand-in blends are gone from the daily build (no Geo-Polar entry, no OSTIA call outside the Copernicus test)
- heads.py: plain "Heads up" sentences for a last good copy, an unknown dataset (under and over 36 hours) and a failed
  build; the chart's "as of" time follows the oldest copy it was built from

    python3 tools/test_outage.py
"""
import datetime as dt, importlib, json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {detail}"
    if not ok: fails.append(name)

work = tempfile.mkdtemp(); os.chdir(work); os.makedirs("in")
fetch = importlib.import_module("fetch"); heads = importlib.import_module("heads")
ago = lambda h: (fetch.NOW - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%MZ")
def blend(path, days=4):   # a small file that passes fetch.check for the MUR blend
    rows = ["time,latitude,longitude,analysed_sst", "UTC,degrees_north,degrees_east,degree_C"]
    rows += [f"2026-12-0{d + 1}T09:00:00Z,32.5,-117.5,18.{d}" for d in range(days)]
    open(path, "w").write("\n".join(rows) + "\n")

# what counts as "NOAA doesn't recognize the dataset"
E404 = "curl: (22) The requested URL returned error: 404"
check("unknown_dataset_answer", fetch.unknown_answer(E404, 'Error { code=404; message="Not Found: Currently unknown datasetID=noaacwLEOACSPOSSTL3SnrtCDaily"; }'))
PAGE, U = "<html><body><h1>404</h1></body></html>", "https://coastwatch.noaa.gov/erddap/griddap/someDataset.csv?x"   # coastwatch.noaa.gov gives every 404 the same page
fetch.dataset_known = lambda u: False   # the server's listing doesn't have it
check("page_not_found_answer", fetch.unknown_answer(E404, PAGE, U))
fetch.dataset_known = lambda u: True    # the listing has it: the 404 was about the query (no rows in range)
check("bare_404_with_dataset_listed_is_not_unknown", not fetch.unknown_answer(E404, PAGE, U))
fetch.dataset_known = lambda u: None    # couldn't ask: don't cry wolf
check("bare_404_unsettled_is_not_unknown", not fetch.unknown_answer(E404, PAGE, U))
check("empty_query_is_not_unknown", not fetch.unknown_answer(E404, 'Error { code=404; message="Not Found: Your query produced no matching results. (time>=2026-12-09)"; }'))
check("server_error_is_not_unknown", not fetch.unknown_answer("curl: (22) The requested URL returned error: 503", "Service Unavailable"))
check("dropped_connection_codes", set(fetch.DROPPED) >= {18, 52, 56})

# a good download: remembered, and the old copy is dropped
st = {}; blend("in/m_mur.csv"); blend("in/m_mur.last")
ok = fetch.settle("m_mur", {"m_mur": {"ok": True}}, st)
BOX = [fetch.LON0, fetch.LAT0, fetch.LON1, fetch.LAT1]
check("good_download_recorded", ok and st["m_mur"]["good"] == fetch.iso() and st["m_mur"]["fails"] == 0 and st["m_mur"].get("box") == BOX and not os.path.exists("in/m_mur.last"), st)

# a failed download with a young last good copy: that copy is used, and says so
os.remove("in/m_mur.csv"); blend("in/m_mur.last"); st = {"m_mur": {"good": ago(20), "fails": 0, "box": BOX}}
rep = {"m_mur": {"ok": False, "errors": [{"url": "u", "curl": "curl: (56) Recv failure", "unknown": False}], "unknown": False}}
ok = fetch.settle("m_mur", rep, st)
check("last_good_copy_used", ok and rep["m_mur"].get("stale") and rep["m_mur"]["from"] == ago(20) and os.path.exists("in/m_mur.csv") and not os.path.exists("in/m_mur.last") and st["m_mur"]["good"] == ago(20) and st["m_mur"]["fails"] == 1, (rep, st))

# saved for another chart box (v0.18 widened it): not used, however young
os.replace("in/m_mur.csv", "in/m_mur.keep"); blend("in/m_mur.last"); st = {"m_mur": {"good": ago(5), "fails": 0, "box": [-119.6, 30.3, -115.8, 33.62]}}
rep = {"m_mur": {"ok": False, "errors": [], "unknown": False}}
check("copy_for_another_box_not_used", not fetch.settle("m_mur", rep, st) and not os.path.exists("in/m_mur.csv") and not os.path.exists("in/m_mur.last"), (rep, st))
os.replace("in/m_mur.keep", "in/m_mur.csv")

# too old: not used
os.remove("in/m_mur.csv"); blend("in/m_mur.last"); st = {"m_mur": {"good": ago(100)}}
rep = {"m_mur": {"ok": False, "errors": [], "unknown": False}}
check("old_copy_not_used", not fetch.settle("m_mur", rep, st) and not rep["m_mur"].get("ok") and not os.path.exists("in/m_mur.csv") and not os.path.exists("in/m_mur.last"), rep)
check("buoys_age_limit_is_a_day", fetch.MAX_AGE_H.get("m_buoy") == 24)

# unknown dataset: the first time is remembered through later failures, and forgotten when it comes back
st = {"m_l3s": {"good": ago(30)}}
fetch.settle("m_l3s", {"m_l3s": {"ok": False, "errors": [], "unknown": True}}, st); first = st["m_l3s"]["unknownSince"]
st["m_l3s"]["unknownSince"] = ago(7); fetch.settle("m_l3s", {"m_l3s": {"ok": False, "errors": [], "unknown": True}}, st)
check("unknown_since_carried", first == fetch.iso() and st["m_l3s"]["unknownSince"] == ago(7) and st["m_l3s"]["fails"] == 2, st)
fetch.settle("m_l3s", {"m_l3s": {"ok": True}}, st)
check("unknown_cleared_when_back", st["m_l3s"]["unknownSince"] is None and st["m_l3s"]["fails"] == 0, st)

# no stand-in products in the daily build
src = (ROOT / "pipeline" / "fetch.py").read_text()
main_src = src[src.index("def main():"):]
check("no_stand_in_blend", "noaacwBLENDEDsstDNDaily" not in src and "if force: ostia(report)" in main_src and main_src.count("ostia(") == 2, main_src.count("ostia("))
yml = (ROOT / ".github" / "workflows" / "daily.yml").read_text()
check("workflow_carries_feeds_and_writes_heads", "path: pipeline/in" in yml and "restore-keys: feeds-" in yml and "python3 heads.py $flag" in yml and "--failed" in yml
      and yml.index("python3 check.py") < yml.index("python3 heads.py") and "touch build_failed" in yml and "gate_kept_app" in (ROOT / "pipeline" / "check.py").read_text())   # heads go on after the gate, or the gate's swap would drop them

# the Heads up sentences
ok_rep = {k: {"ok": True} for k in ("m_l3s", "m_mur", "m_buoy") + heads.CHL}
h, oldest = heads.lines(ok_rep, {}, False)
check("all_fresh_says_nothing", h == [] and oldest is None, h)
rep = dict(ok_rep, m_l3s={"ok": True, "stale": True, "from": ago(26)})
h, oldest = heads.lines(rep, {"m_l3s": {"good": ago(26)}}, False)
check("stale_feed_line", len(h) == 1 and "sharp satellite" in h[0] and "last good copy, from" in h[0] and "didn’t download" in h[0] and oldest == heads.when(ago(26)), h)
h, _ = heads.lines(rep, {"m_l3s": {"good": ago(26), "unknownSince": ago(6)}}, False)
check("unknown_under_36h", len(h) == 1 and "aren’t listing" in h[0] and "usually clears up" in h[0] and "last good copy" in h[0] and "retired" not in h[0], h)
h, _ = heads.lines(rep, {"m_l3s": {"good": ago(40), "unknownSince": ago(40)}}, False)
check("unknown_over_36h", len(h) == 1 and "for 40 hours" in h[0] and "retired or renamed" in h[0], h)
rep2 = dict(ok_rep, m_S3A={"ok": True, "stale": True, "from": ago(30)}, olci_S3A={"ok": True, "stale": True, "from": ago(50)})
h, oldest = heads.lines(rep2, {}, False)
check("water_color_one_line_and_no_asof", len(h) == 1 and "water color" in h[0] and oldest is None, (h, oldest))
h, _ = heads.lines({}, {"m_mur": {"unknownSince": ago(3)}}, True)
check("failed_build_line_first", h[0].startswith("Today’s chart couldn’t be built") and any("gap-free" in x for x in h[1:]), h)

# heads.py end to end: writes heads and asof into app.json, and a status file
os.makedirs("../web/data", exist_ok=True) if False else None
site = Path(work) / "web" / "data"; site.mkdir(parents=True); pipe = Path(work) / "pipeline"; (pipe / "in").mkdir(parents=True); os.chdir(pipe)
json.dump({"v": 1, "built": fetch.iso()}, open(site / "app.json", "w"))
json.dump({"built": fetch.NOW.isoformat(), "t": [fetch.NOW.isoformat()]}, open(site / "wind.json", "w"))   # a wind forecast built this run: no wind line
json.dump(dict(rep, run_utc=fetch.iso()), open("fetch_report.json", "w")); json.dump({"m_l3s": {"good": ago(26), "fails": 3}}, open("in/status.json", "w"))
sys.argv = ["heads.py"]; heads.main()
app = json.load(open(site / "app.json")); stat = json.load(open(site / "status.json"))
check("app_gets_heads_and_asof", len(app["heads"]) == 1 and app["asof"] == ago(26) and stat["feeds"]["m_l3s"].get("stale") and stat["built"] is True, app)
sys.argv = ["heads.py", "--failed"]; app["asof"] = "2026-12-01T00:00Z"; json.dump(app, open(site / "app.json", "w")); heads.main()
app = json.load(open(site / "app.json"))
check("failed_keeps_the_old_chart_time", app["asof"] == "2026-12-01T00:00Z" and app["heads"][0].startswith("Today’s chart couldn’t be built"), app)

print(json.dumps(out, indent=1, ensure_ascii=False))
print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
sys.exit(1 if fails else 0)
