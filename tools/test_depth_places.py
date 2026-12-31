"""Depths you can trust: the numbers behind the fix (spec: "Depths you can trust, and closed areas"). No browser, no network.
- web/depth.js carries the same boxes as pipeline/depth_places.json, which holds the evidence
- the list rule: at least a fifth of a place's independent readings are wrong
- the builder of the app's own close-up tiles brings NOAA's side to low water exactly as the app does, and nowhere else
- the shipped close-up tiles: the squares that touch the high-water area are marked rebuilt, and The 43, west of it and Farnsworth match the sonar
    python3 tools/run_gate.py --only test_depth_places.py"""
import json, math, os, re, sys, zlib
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "pipeline"))
fails = []
def check(name, ok, info=""):
    print(f"{'PASS' if ok else 'FAIL'} {name}{'' if ok else ': ' + str(info)[:500]}", flush=True)
    if not ok: fails.append(name)
P = json.load(open(os.path.join(ROOT, "pipeline", "depth_places.json"))); T = P["tide"]; JS = open(os.path.join(ROOT, "web", "depth.js")).read()

# ---------- one list ----------
def js_list(name):
    m = re.search(rf"\b{name}\s*=\s*(\[\[.*?\]\])", JS, re.S); return json.loads(m.group(1)) if m else None
check("app_high_water_boxes_match", js_list("HIGH_IN") == T["in"], js_list("HIGH_IN"))
check("app_not_boxes_match", js_list("HIGH_NOT") == T["notIn"], js_list("HIGH_NOT"))
m = re.search(r"\bHIGH_Q\s*=\s*(\d+)", JS); check("app_shift_matches", bool(m) and int(m.group(1)) == T["quarterMeters"], m and m.group(1))
places = P["uncertain"]["places"]; check("app_uncertain_places_match", js_list("UNSURE") == [p["box"] for p in places], js_list("UNSURE"))
wrong = P["noaaWrong"]["places"]; check("app_places_where_noaas_mosaic_is_wrong_match", js_list("NOAA_WRONG") == [p["box"] for p in wrong], js_list("NOAA_WRONG"))
check("app_noaa_instead_places_match", js_list("NOAA_ONLY") == [p["box"] for p in P["noaaInstead"]["places"]], js_list("NOAA_ONLY")); read = [p for p in places if not p.get("left") and "shapes" not in p]; left = [p for p in places if p.get("left")]
more, wrong = [p for p in wrong if p.get("more")], [p for p in wrong if not p.get("more")]
check("fifteen_places", len(read) + len(wrong) == 15, [len(read), len(wrong)]); check("what_the_sonar_leaves_open", len(left) == 40 and len(more) == 20, [len(left), len(more)])
banks = json.load(open(os.path.join(ROOT, "web", "data", "usgs.json")))["sonar"]["banks"]; at_bank = lambda p: any(b[1] - .001 <= p["box"][0] and p["box"][2] <= b[3] + .001 and b[2] - .001 <= p["box"][1] and p["box"][3] <= b[4] + .001 for b in banks); check("those_found_later_lie_on_the_sonars_banks", all(at_bank(p) for p in more + left), [p for p in more + left if not at_bank(p)])
size = lambda ps: sum((p["box"][2] - p["box"][0]) * (p["box"][3] - p["box"][1]) for p in ps); check("the_sonar_settles_most_of_it", size(left) < .5 * size(wrong), [size(left), size(wrong)])
for p in left: check(f"left_open_says_why {p['name']} {p['box']}", len(p["why"]) > 10 and "readings" not in p, p)
for p in read + wrong: check(f"list_rule {p['name']}", p["wrong"] >= p["readings"] / 5 and p["readings"] >= 9 and p["why"], p)
for p in places + wrong + more + P["noaaInstead"]["places"]: s, w, n, e = p["box"]; check(f"box_is_a_box {p['name']}", 30 < s < n < 35 and -121 < w < e < -116, p["box"])

# Mexican water off the Coronados down to Punta Banda (Dec 29, 2026): NOAA's survey shows false pits, spikes and a false hole there, and a card gave them as real depths
MEX = [p for p in places if "shapes" in p]; inside = lambda la, lo: any(p["box"][0] <= la <= p["box"][2] and p["box"][1] <= lo <= p["box"][3] for p in places)
FALSE = [[32.462, -117.297], [32.3626, -117.2835], [32.342, -117.2205], [32.405, -117.258], [32.3214, -117.2348], [32.304, -117.2458], [32.2958, -117.221], [32.3016, -117.1675], [32.2831, -117.1991], [32.2459, -117.0123], [32.2212, -116.9958], [32.1843, -117.0329], [32.4489, -117.2073], [32.3633, -117.1885],
         [32.2895, -117.105], [32.2291, -117.1318], [32.171, -117.1208], [32.1692, -117.0411], [32.1175, -117.1043], [32.1075, -117.0915], [32.1146, -117.0686], [32.064, -117.0542], [32.025, -116.9622], [31.9743, -116.923], [31.8513, -116.8578], [31.8029, -116.8756], [31.6487, -116.8393], [31.5785, -116.8036]]
missed = [q for q in FALSE if not inside(*q)]; check("the_false_pits_and_spikes_in_mexican_water_are_uncertain", not missed, missed)
SOUND = [[32.30, -117.33], [32.26, -117.30], [32.345, -117.176], [32.20, -117.20], [32.47, -117.25], [31.70, -117.20], [31.60, -117.35], [32.52, -117.30], [30.50, -116.30]]   # sonar or the chart backs the depth there, or nothing looks false
hid = [q for q in SOUND if inside(*q)]; check("good_water_beside_them_keeps_its_depths", not hid, hid)
for p in MEX: check(f"mexican_place_has_its_evidence {p['name']}", p["why"] and (p["shapes"] >= 1 and p["worstFt"] >= 40 or p.get("wrong", 0) >= p.get("readings", 1e9) / 5), p)
check("mexican_places_are_all_south_of_the_border", len(MEX) >= 20 and all(p["box"][2] < 32.5 for p in MEX), len(MEX)); check("mexican_places_stay_small", size(MEX) < .08, size(MEX))   # square degrees: about 250 square nautical miles

# ---------- the builder ----------
import usgs_depth as U
IN = {"Ventura flats": (34.20, -119.40), "Santa Barbara": (34.38, -119.70), "Santa Rosa Island": (33.90, -120.05), "Santa Monica Bay": (33.90, -118.60), "north of Santa Barbara Island": (33.60, -119.03), "just north of 33.85": (33.851, -118.60), "just west of 118.90": (33.50, -118.901),
      "just north of 33.77": (33.771, -119.80), "just east of 119.14": (33.50, -119.139)}
OUT = {"La Jolla": (32.87, -117.30), "Catalina": (33.40, -118.40), "Dana Point": (33.44, -117.75), "San Nicolas": (33.23, -119.40), "Cortes Bank": (32.45, -119.10), "Long Beach": (33.70, -118.15), "just south of 33.85": (33.849, -118.60), "just east of 118.90": (33.50, -118.899),
       "just south of 33.77": (33.769, -119.80), "just west of 119.14": (33.50, -119.141), "just north of 34.62": (34.621, -120.30), "just south of 33.20": (33.199, -119.00)}
fix = getattr(U, "low_water", None); check("builder_has_the_correction", callable(fix))
if callable(fix):
    for n, (la, lo) in IN.items(): g = fix(np.array([[-20.0]]), np.array([[la]]), np.array([[lo]])); check(f"shallower {n}", abs(float(g[0, 0]) + 18.5) < 1e-6, g)
    for n, (la, lo) in OUT.items(): g = fix(np.array([[-20.0]]), np.array([[la]]), np.array([[lo]])); check(f"unchanged {n}", float(g[0, 0]) == -20.0, g)
    la, lo = IN["Ventura flats"]; e = np.array([[-20.0, -2.0, -1.6, -1.5, -.6, -.01, 0.0, .3, 9.0, np.nan]]); g = fix(e.copy(), np.full(e.shape, la), np.full(e.shape, lo))[0]
    check("wet_stays_wet_and_land_stays_put", np.allclose(g[:9], [-18.5, -.5, -.25, -.25, -.25, -.25, 0, .3, 9]) and np.isnan(g[9]), g)
wet = getattr(U, "wet", None); check("builder_keeps_water_water", callable(wet))
if callable(wet): g = wet(np.array([0, 3, -1, -40, 2, -32768, 8]), np.array([-4., -1, -7, -46, 0, np.nan, 5])); check("where_the_blend_crosses_zero_too", list(g) == [-1, -1, -1, -40, 2, -32768, 8], g)   # quarter-meters: USGS's dry sand mixed with NOAA's corrected shallows
import tempfile
with tempfile.TemporaryDirectory() as d:   # a work folder that holds an earlier build's records
    was, U.WORK = U.WORK, d; open(os.path.join(d, "done.1.jsonl"), "w").write('{"x": 1, "y": 1, "kids": 15, "z14": true}\n{"x": 2, "y": 2, "kids": 15, "z14": true, "rev": 1}\n')
    try: got = sorted(U.load_done(1))
    except TypeError as e: got = e
    check("an_earlier_builds_records_do_not_count", got == [(2, 2)], got)
    keep, U.INDEX = U.INDEX, os.path.join(d, "ix.json"); json.dump({"tiles": [[1, 1, 15, 1, 1], [2, 2, 15, 1], [3, 3, 15, 1]]}, open(U.INDEX, "w"))
    rows = U.write_index({(x, x): {"x": x, "y": x, "kids": 15, "z14": True, **({"rev": 2} if x == 2 else {})} for x in (1, 2, 3)})["tiles"]; check("a_square_keeps_its_new_address", rows == [[1, 1, 15, 1, 1], [2, 2, 15, 1, 2], [3, 3, 15, 1]], rows); U.INDEX = keep; U.WORK = was
own = getattr(U, "noaa_only", None); check("builder_knows_where_to_use_noaa", callable(own))
if callable(own):
    for p in P["noaaInstead"]["places"]:
        s, w, n, e = p["box"]; k = own(np.array([[(s + n) / 2, s + 1e-5, s - .004]]), np.array([[(w + e) / 2] * 3]))
        check(f"only_noaa_inside {p['name']}", k[0, 0] == 0 and k[0, 1] == 0 and k[0, 2] == 1, k)
        g = own(np.array([[s - d / 111e3 for d in (0, 30, 64, 100, 140)]]), np.array([[(w + e) / 2] * 5]))[0]; check(f"no_step_at_its_edge {p['name']}", g[0] < .02 and g[4] == 1 and np.all(np.diff(g) >= 0) and .3 < g[2] < .7, g)

# A hole in NOAA's grid inside a place where the USGS model is wrong stays a hole: that model never fills it, and NOAA is never credited with its number (GPT's review of Dec 25, 2026)
def square(name, usgs, hole):   # one made-up square around the place: NOAA 100 m deep with a hole in its middle, the USGS model 50 m; the depths written at its middle and at its corner, m
    s, w, n, e = next(p["box"] for p in P["noaaInstead"]["places"] if p["name"] == name); la, lo = (s + n) / 2, (w + e) / 2; x = int((lo + 180) / 360 * 2 ** 14); y = int((1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * 2 ** 14)
    X, Y = ((lo + 180) / 360 * 2 ** 14 - x) * 256, ((1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * 2 ** 14 - y) * 256; N = np.full((U.CAN // 2,) * 2, -100., np.float32); c, r = int(X * 2) + U.MARG // 2, int(Y * 2) + U.MARG // 2
    if hole: N[max(0, r - 6):r + 7, max(0, c - 6):c + 7] = np.nan
    was = U.noaa_square, U.usgs_canvas, U.OUT; U.noaa_square = lambda *a: N.copy(); U.usgs_canvas = lambda MX, MY: np.full(MX.shape, float(usgs), np.float32)
    with tempfile.TemporaryDirectory() as d:
        U.OUT = d
        try:
            U.build(x, y, {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}); b = open(os.path.join(d, "14", str(x), f"{y}.bin"), "rb").read()
        finally: U.noaa_square, U.usgs_canvas, U.OUT = was
    g = np.frombuffer(zlib.decompress(b[4:]), "<i2").reshape(258, 258).astype(np.int64).copy(); g[:, 0] = np.cumsum(g[:, 0]); g = (np.cumsum(g, 1) + 32768) % 65536 - 32768; at = lambda i, j: None if g[i, j] == -32768 else g[i, j] / 4
    return at(int(Y) + 1, int(X) + 1)
for p in P["noaaInstead"]["places"]:
    r = [square(p["name"], -50, h) for h in (False, True)]; check(f"a_hole_there_is_never_filled_from_the_wrong_model {p['name']}", r[0] == -100 and r[1] is None, r)

# ---------- the shipped tiles ----------
def tile(z, x, y):
    b = open(os.path.join(ROOT, "web", "tiles", "usgs", str(z), str(x), f"{y}.bin"), "rb").read(); assert b[:4] == b"SFD1"
    d = np.frombuffer(zlib.decompress(b[4:]), "<i2").reshape(258, 258).astype(np.int64); d = d.copy(); d[:, 0] = np.cumsum(d[:, 0]); return (np.cumsum(d, 1) + 32768) % 65536 - 32768
def feet(la, lo, z):
    n = 2 ** z; X = (lo + 180) / 360 * n; Y = (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n; g = tile(z, int(X), int(Y))
    gx, gy = (X % 1) * 256 + .5, (Y % 1) * 256 + .5; i, j = int(gx), int(gy); fx, fy = gx - i, gy - j
    return -((g[j, i] * (1 - fx) + g[j, i + 1] * fx) * (1 - fy) + (g[j + 1, i] * (1 - fx) + g[j + 1, i + 1] * fx) * fy) / 4 * 3.28084
for la, lo in ((33.9572, -119.9786),): check(f"shallow_water_is_not_land {la}", all(.5 < feet(la, lo, z) < 5 for z in (14, 15)), [feet(la, lo, z) for z in (14, 15)])
for p in P["noaaInstead"]["places"]:
    for la, lo, sonar in p["sonar"]:
        for z in (14, 15): f = feet(la, lo, z); check(f"matches_sonar {p['name']} {la} z{z}", abs(f - sonar) <= 50, f"app {f:.0f} ft, sonar {sonar}")
ix = json.load(open(os.path.join(ROOT, "web", "data", "usgs.json"))); sonar = {tuple(c) for c in ix["sonar"]["tiles"]["14"]}   # the squares ship sonar went into (test_ship_sonar.py)
def touches(x, y):   # any sample of the square in the high-water area (the corners and a grid between them)
    s, w, n, e = U.tile_ll(14, x, y); la, lo = np.meshgrid(np.linspace(s, n, 65), np.linspace(w, e, 65), indexing="ij"); near = any(b[0] < n and b[2] > s and b[1] < e and b[3] > w for b in [p["box"] for p in P["noaaInstead"]["places"]])
    return bool(U.high_water(la, lo).any()) or near
if callable(getattr(U, "high_water", None)):
    want = {(r[0], r[1]) for r in ix["tiles"] if touches(r[0], r[1])}; got = {(r[0], r[1]) for r in ix["tiles"] if len(r) > 4 and r[4]}
    check("every_square_there_is_marked_rebuilt", len(want) > 500 and want <= got, f"{len(want)} wanted, {len(got)} marked, missing {sorted(want - got)[:5]}")
    check("only_squares_there_are_marked", got and all(U.near_fix(x, y) or (x, y) in sonar for x, y in got), sorted(got - want)[:5])
rev = {(r[0], r[1]): r[4] if len(r) > 4 else 0 for r in ix["tiles"]}; late = {c for c in rev for p in P["noaaInstead"]["places"] if p["name"] == "West of the 43" for s, w, n, e in [U.tile_ll(14, *c)] if s < p["box"][2] + .0015 and n > p["box"][0] - .0015 and w < p["box"][3] + .0015 and e > p["box"][1] - .0015}
check("west_of_the_43_has_a_new_address", late and all(rev[c] >= 2 for c in late) and all(v < 2 for c, v in rev.items() if c not in late and c not in sonar), {str(c): rev[c] for c in late})   # built again Dec 28, 2026, after the rest
check("squares_with_ship_sonar_have_a_newer_one", len(sonar & set(rev)) >= 14 and all(rev[c] == 3 for c in sonar if c in rev), {str(c): rev[c] for c in sonar if c in rev and rev[c] != 3})
check("same_squares_as_before", len(ix["tiles"]) == 2016 and ix["stats"]["z15"] == 8064, ix["stats"])
print("FAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
