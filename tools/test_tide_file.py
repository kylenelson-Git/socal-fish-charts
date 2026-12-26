"""The tide file's build half (pipeline/tides.py; the requirement: "The tide file", Dec 25, 2026). No network: NOAA is a stand-in that answers
with its own real tables for December 24 to April 24 (tools/fixtures/noaa-tides/book-2026-12-24.json.gz).
- a station is asked for only when its table reaches less than 113 days ahead: once a week
- one that fails keeps its last good table, and nothing is asked again until the next day; "too many", "not allowed" or three failures in a row stop the asking
- a damaged table never goes out

    python3 tools/test_tide_file.py
"""
import contextlib, datetime as dt, gzip, io, json, os, re, sys, tempfile, urllib.error
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import check as gate, lanes, polite, tides
BOOK = json.load(gzip.open(os.path.join(ROOT, "tools/fixtures/noaa-tides/book-2026-12-24.json.gz")))
fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(detail)[:600]}"))
    if not ok: fails.append(name)
NOW = dt.datetime(2026, 12, 26, 7, 0, tzinfo=dt.timezone.utc); DAY = dt.timedelta(days=1); F = "%Y-%m-%d %H:%M"
class Noaa:
    """The stand-in: real heights, moved on by whole days when a later week is asked for. how: {station: a function of the rows, or an HTTP status}."""
    def __init__(s, how=None): s.how, s.asked = how or {}, []
    def __call__(s, url):
        q = dict(x.split("=", 1) for x in url.split("?")[1].split("&")); s.asked.append(q); st = q["station"]; h = s.how.get(st)
        assert url.startswith("https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?") and (q["product"], q["datum"], q["units"], q["interval"], q["time_zone"]) == ("predictions", "MLLW", "english", "hilo", "gmt"), url
        if isinstance(h, int): raise urllib.error.HTTPError(url, h, "no", {}, None)
        if isinstance(h, Exception): raise h
        if isinstance(h, bytes): return h
        on = dt.datetime.strptime(q["begin_date"], "%Y%m%d") - dt.datetime(2026, 12, 24)
        rows = [{"t": (dt.datetime.strptime(t, F) + on).strftime(F), "v": v, "type": k} for t, v, k in BOOK["gmt"][st]]
        return json.dumps({"predictions": h(rows) if h else rows}).encode()
class Place:
    def __init__(s): s.d = tempfile.mkdtemp(); s.out, s.kept, s.live, s.naps = os.path.join(s.d, "tides.json"), os.path.join(s.d, "in", "tides.json"), None, []
    def run(s, noaa, now, live="as published", keep=True):
        for f in (s.out,) + (() if keep else (s.kept,)):   # every build starts from the repository: no file of the last one but the kept copy
            if os.path.exists(f): os.remove(f)
        with contextlib.redirect_stdout(io.StringIO()) as o: s.code = tides.main(now=now, ask=noaa, live=lambda: s.live if live == "as published" else live, sleep=s.naps.append, out=s.out, kept=s.kept)
        s.said = o.getvalue(); s.raw = open(s.out, "rb").read() if os.path.exists(s.out) else None; s.live = s.raw or s.live
        return json.loads(s.raw) if s.raw else None
rows = lambda d, st: [((dt.datetime(1970, 1, 1) + dt.timedelta(minutes=m)).strftime(F), v, k) for m, v, k in tides.events(d["st"][st])]
want = lambda st: [(t, float(v), k) for t, v, k in BOOK["gmt"][st]]

# ---- the stations, and what one file holds
js = open(os.path.join(ROOT, "web/app.js"), encoding="utf-8").read(); i = js.index("const TIDE_ST ="); ids = re.findall(r"\['(\w+)', ", js[i:js.index("]];", i)])
ports = [p["tide"][0] for p in json.load(open(os.path.join(ROOT, "web/data/spots.json")))["ports"] if p.get("tide")] + re.findall(r"\['(\w+)', '", re.search(r"tides: \{(.*?)\},\n", js, re.S)[1])
check("every_station_the_app_knows", sorted(tides.STATIONS) == sorted(ids) and len(set(ids)) == 25 and set(ports) <= set(ids), set(ids) ^ set(tides.STATIONS))
p, n = Place(), Noaa(); d = p.run(n, NOW)
check("the_first_build_asks_once_for_each", p.code == 0 and sorted(q["station"] for q in n.asked) == sorted(ids) and {q["begin_date"] for q in n.asked} == {"20261224"} and {q["range"] for q in n.asked} == {"2928"}, n.asked[:2])
check("a_pause_between_two", len(p.naps) == 24 and min(p.naps) >= 1, p.naps)
check("exactly_noaas_highs_and_lows", all(rows(d, s) == want(s) for s in ids), [s for s in ids if rows(d, s) != want(s)])
ends = {(x[0], x[1]) for x in d["st"].values()}; t0 = int((dt.datetime(2026, 12, 24) - dt.datetime(1970, 1, 1)).total_seconds() // 60)
check("two_days_back_to_120_ahead", ends == {(t0, t0 + 2928 * 60)}, ends)
check("small", len(p.raw) < 130000 and len(gzip.compress(p.raw)) < 70000, (len(p.raw), len(gzip.compress(p.raw))))
check("says_when_it_was_made", d["v"] == 1 and d["built"] == "2026-12-26T07:00Z", {k: d[k] for k in d if k != "st"})

# ---- once a week
first = p.raw; more = []
for h in range(1, 24 * 6): n = Noaa(); p.run(n, NOW + dt.timedelta(hours=h)); more += n.asked; same = p.raw == first
check("nothing_asked_for_days_and_the_file_goes_out_as_it_was", not more and same, more[:2])
asked = {}
for k in range(6 * 4, 36 * 4): n = Noaa(); p.run(n, NOW + dt.timedelta(hours=6 * k)); asked.update({k // 4: asked.get(k // 4, 0) + len(n.asked)})
got = {a: c for a, c in asked.items() if c}
check("25_a_week", set(got.values()) == {25} and all(6 <= b - a <= 8 for a, b in zip(sorted(got), sorted(got)[1:])) and len(got) in (4, 5), got)
n = Noaa(); p.run(n, NOW + 36 * DAY, live=None); check("our_site_not_answering_uses_the_kept_copy", not n.asked and p.raw, len(n.asked))
n = Noaa(); p.run(n, NOW + 36 * DAY, keep=False); check("no_kept_copy_uses_the_sites", not n.asked and p.raw, len(n.asked))
n = Noaa(); p.run(n, NOW + 36 * DAY, live=b"<html>sign in</html>"); check("a_web_page_in_its_place_is_not_a_copy", not n.asked and p.raw, len(n.asked))

# ---- failures
p = Place(); p.run(Noaa(), NOW); week = NOW + 8 * DAY; bad = {"9410230": lambda r: r[:300], "TWC0403": lambda r: [dict(x, type="H") for x in r]}
n = Noaa(bad); d = p.run(n, week)
check("one_that_comes_damaged_keeps_its_last_good_table", len(n.asked) == 25 and rows(d, "9410230") == want("9410230") and rows(d, "TWC0403") == want("TWC0403") and rows(d, "9410660")[0][0].startswith("2027-01-01"), [len(n.asked)])
n = Noaa(bad); p.run(n, week + dt.timedelta(hours=1)); check("not_asked_again_the_next_hour", not n.asked, len(n.asked))
n = Noaa(); d = p.run(n, week + DAY); check("asked_again_the_next_day_those_two_only", sorted(q["station"] for q in n.asked) == ["9410230", "TWC0403"] and rows(d, "9410230")[0][0].startswith("2027-01-02"), n.asked[:3])
for st in (403, 429):
    p = Place(); p.run(Noaa(), NOW); n = Noaa({ids[4]: st}); d = p.run(n, week)
    check(f"{st}_stops_the_asking", len(n.asked) == 5 and rows(d, ids[10]) == want(ids[10]) and rows(d, ids[0])[0][0].startswith("2027-01-01"), len(n.asked))
    n = Noaa(); p.run(n, week + dt.timedelta(hours=19)); check(f"{st}_nothing_until_the_next_day", not n.asked, len(n.asked))
p = Place(); p.run(Noaa(), NOW); down = {s: OSError("timed out") for s in ids}; n = Noaa(down); d = p.run(n, week)
check("three_failures_in_a_row_stop_the_asking", len(n.asked) == 3 and all(rows(d, s) == want(s) for s in ids) and p.code == 0, len(n.asked))
total = 0
for h in range(1, 72): n = Noaa(down); p.run(n, week + dt.timedelta(hours=h)); total += len(n.asked)
check("a_dead_service_is_asked_three_times_a_day", 6 <= total <= 12, total)
p = Place(); n = Noaa(down); d = p.run(n, NOW); check("the_first_build_with_noaa_down_leaves_the_file_out", d is None and p.code == 0 and len(n.asked) == 3, d)
n = Noaa(); p.run(n, NOW + dt.timedelta(hours=1)); check("and_waits_a_day_too", not n.asked and p.raw is None, len(n.asked))
p = Place(); p.run(Noaa(), NOW); d = p.run(Noaa(down), NOW + 125 * DAY); check("a_table_that_ran_out_goes", d is None, d and list(d["st"]))

# ---- what counts as damaged
ok = lambda r: json.dumps({"predictions": r}).encode(); R = [{"t": t, "v": v, "type": k} for t, v, k in BOOK["gmt"]["TWC0419"]]
cases = {"not_json": b"<html>", "an_error": b'{"error":{"message":"No Predictions data was found."}}', "nothing": ok([]), "two_highs_in_a_row": ok(R[:10] + R[11:]), "cut_short": ok(R[:400]), "starts_late": ok(R[8:]),
         "a_hole": ok(R[:100] + R[108:]), "out_of_order": ok([R[2], R[1], R[0]] + R[3:]), "a_height_of_40_feet": ok([dict(R[0], v="40.1")] + R[1:]), "no_height": ok([dict(R[0], v="")] + R[1:]), "not_a_number": ok([dict(R[0], v="NaN")] + R[1:]), "another_kind": ok([dict(R[0], type="HH")] + R[1:])}
for why, raw in cases.items():
    p = Place(); d = p.run(Noaa({"TWC0419": raw}), NOW); check(f"refused_{why}", d and "TWC0419" not in d["st"] and len(d["st"]) == 24, d and len(d["st"]))

# ---- the last look before it goes out (check.py), the timer's quick runs (lanes.py), and the request count (polite.py)
p = Place(); d = p.run(Noaa(), NOW); late = json.loads(p.raw); cut = json.loads(p.raw); cut["st"]["TWC0419"][3] = cut["st"]["TWC0419"][3][:-3]; gone = json.loads(p.raw); gone["st"] = {}
look = lambda x, now=NOW: gate.check_tides(x, now=now)
check("a_good_one_passes_the_last_look", look(d) == [], look(d)); check("a_damaged_one_doesnt", look(cut) and look(gone) and look({"v": 2}) and look(late, NOW + 130 * DAY), [look(cut), look(gone)])
check("the_publish_checks_read_it", re.search(r'\("tides\.json", check_tides, False\)', open(os.path.join(ROOT, "pipeline/check.py")).read()) is not None)
check("quick_runs_carry_it", "tides.json" in lanes.CARRY["quick"] and "tides.json" not in lanes.CARRY["hourly"], lanes.CARRY)
check("counted_and_signed", polite.BUDGET_BUILD.get("api.tidesandcurrents.noaa.gov") == 28 and "polite.install()" in open(os.path.join(ROOT, "pipeline/tides.py")).read(), polite.BUDGET_BUILD)
check("not_committed", "web/data/tides.json" in open(os.path.join(ROOT, ".gitignore")).read().split())
print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
