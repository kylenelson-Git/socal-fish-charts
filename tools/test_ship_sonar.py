"""Ship sonar at seven banks: the builder (pipeline/ship_sonar.py) on made-up sonar whose right answer is known, and the tiles it made (spec: "Better
maps than the rivals", part 6). No browser, no network; the app's side is in test_ship_sonar_app.py.
    python3 tools/run_gate.py --only test_ship_sonar.py"""
import json, math, os, re, struct, sys, tempfile, zlib
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "pipeline"))
fails = []
def check(name, ok, info=""):
    print(f"{'PASS' if ok else 'FAIL'} {name}{'' if ok else ': ' + str(info)[:500]}", flush=True)
    if not ok: fails.append(name)
import ship_sonar as S
TMP = tempfile.TemporaryDirectory(); S.WORK = TMP.name; rng = np.random.default_rng(7)
def no_net(*a, **k): raise AssertionError("the network was asked")
S.urllib.request.urlopen = no_net

# ---------- a made-up bank: a slope from 150 to 190 m with a pinnacle 34 m high ----------
box = S.around(33.0, -118.5, 1500); x0, y0, W, H = S.grid(box); S.BANKS["Test"] = (box, "9410230"); yy, xx = np.mgrid[0:H, 0:W]; PIN = (150, 120); LA, LO = S.lonlat(x0, y0, W, H)
truth = 150 + 40 * xx / W + 6 * np.sin(yy / 40) - 34 * np.exp(-((xx - PIN[1]) ** 2 + (yy - PIN[0]) ** 2) / 2 / 3.5 ** 2); T0 = 1.5e9 - 1.5e9 % 86400 + 7200   # (July 14, 2017)
def pings(cols, t0, off=0, noise=.3, rows=(0, H), n=9, spikes=0):   # a ship going up and down a band of columns: soundings with an error of 0.3 m, ten seconds a row
    a = np.arange(rows[0], rows[1]); r = np.repeat(a, (cols[1] - cols[0]) * n) + rng.random(len(a) * (cols[1] - cols[0]) * n); c = np.tile(np.repeat(np.arange(cols[0], cols[1]), n), len(a)) + rng.random(len(r)); m = (r < H) & (c < W); r, c = r[m], c[m]
    z = truth[r.astype(int), c.astype(int)] + off + rng.normal(0, noise, len(r)); k = rng.random(len(r)) < spikes; z[k] += rng.choice([-90, 60, 900, 4000], k.sum()); z[(np.hypot(r - 60, c - 150) < 2.5) & (spikes > 0)] += 70; mid = (cols[0] + cols[1]) / 2
    return np.column_stack([np.interp(r, np.arange(H) + .5, LA), np.interp(c, np.arange(W) + .5, LO), z, np.abs(c - mid) / (cols[1] - cols[0]) * 2.4, t0 + (r - rows[0]) * 10])

# ---------- reading ----------
def record(t, lat, lon, depth, across, flags):
    n = len(depth); h = b"V5" + struct.pack(">5d", t, lon, lat, 5., 0.) + struct.pack(">7f", 90., 0, 0, 0, 0, 0, 0) + struct.pack(">4h", n, 0, 0, 0) + struct.pack(">2f", .1, .5) + b"\0" * 4; assert len(h) == 90, len(h)
    return h + bytes(flags) + np.array([d / .1 for d in depth], ">i2").tobytes() + np.array([a / .5 for a in across], ">i2").tobytes() + np.zeros(n, ">i2").tobytes() + b"\0" * 0
ok = S.soundings(b"cc" + b"\0" * 128 + record(T0, 33.0, -118.5, [100, 100, 100, 5, 100], [0, 50, -260, 0, 80], [0, 1, 0, 0, 0]) + record(T0, 40., -118.5, [100], [0], [0]), box)
check("reads_a_ping", len(ok) == 2 and np.allclose(ok[:, 2], 105, atol=.1) and abs(ok[0, 0] - 33) < 1e-6, ok); check("flagged_far_and_too_shallow_beams_are_left_out", np.allclose(sorted(ok[:, 3]), [0, .8], atol=.01), ok)
check("a_ship_heading_east_looks_south", len(ok) == 2 and ok[1, 0] < ok[0, 0] and abs((ok[0, 0] - ok[1, 0]) * 110900 - 80) < 1 and abs(ok[1, 1] - ok[0, 1]) < 1e-6, ok)
check("junk_never_hangs_it", len(S.soundings(rng.integers(0, 256, 60000, np.uint8).tobytes() + b"V5" * 300, box)) == 0)

# ---------- cleaning one file ----------
q = S.one_file(pings((60, 200), T0, spikes=.02), box); g = np.full(W * H, np.nan); g[q["u"]] = q["z"]; e = np.abs(g - truth.ravel()); check("spikes_are_gone_and_a_burst_of_them", np.nanmax(e) < 6 and np.nanmedian(e) < .3, [np.nanmax(e), np.nanmedian(e)])
top = np.nanmin(g.reshape(H, W)[PIN[0] - 6:PIN[0] + 7, PIN[1] - 6:PIN[1] + 7]); check("the_pinnacle_stays", abs(top - truth[PIN]) < 2, [top, truth[PIN]]); check("a_file_with_hardly_anything_is_nothing", S.one_file(np.zeros((5, 5)), box) is None)

# ---------- low water ----------
def water(day, level, hours=48): t = T0 // 86400 * 86400 + day * 86400; json.dump([[t + 3600 * h, level(h)] for h in range(hours)], open(S.work("tide", f"9410230-{S.dt.datetime.fromtimestamp(t, S.dt.timezone.utc):%Y%m%d}.json"), "w"))
water(0, lambda h: h / 10); water(1, lambda h: 1.0); water(2, lambda h: 1.0, 7); water(-7000, lambda h: 1.0); d = T0 // 86400 * 86400
check("the_hours_level", np.allclose(S.tide("9410230", [d + 5400, d + 86400 + 60]), [.15, 1.0])); check("no_level_no_number", np.isnan(S.tide("9410230", [d + 2 * 86400 + 60])).all())
def save(n, survey, P, sonar="EM302"): os.makedirs(os.path.join(S.WORK, "read", "Test"), exist_ok=True); np.savez(S.work("read", "Test", n + ".npz"), survey=survey, sonar=sonar, **S.one_file(P, box))
D1 = d + 86400 + 3600   # a day whose water stood 1.0 m over low water all day, so the ships measured 1.0 m too deep
save("a", "AA01", pings((0, 230), D1, 1.0)); save("b", "BB02", pings((0, 230), D1 + 30000, 1.0 + 1.5)); save("c", "CC03", pings((0, 230), D1 + 60000, 1.0 + 9)); save("d", "DD04", pings((0, 200), d + 2 * 86400 + 60, 1.0)); save("e", "EE05", pings((0, 200), d - 7000 * 86400 + 60, 1.0))
save("f", "AA01", pings((230, W), D1 + 40000, 1.0))
F = S.load("Test"); check("no_tide_or_before_2000_is_left_out", sorted({f["survey"] for f in F}) == ["AA01", "BB02", "CC03"], [f["survey"] for f in F]); a = next(f for f in F if f["survey"] == "AA01" and f["u"].min() % W < 100); check("the_tide_comes_off", abs(np.median(a["z"] - truth.ravel()[a["u"]])) < .1, np.median(a["z"] - truth.ravel()[a["u"]]))

# ---------- joining ----------
J = S.join(F, W, H); out = [x[0] for x in J["out"]]; check("a_file_9_m_off_is_left_out", out == ["CC03"], J["out"]); err = J["D"] - truth; check("the_join_is_right_to_1_percent", np.nanpercentile(np.abs(err), 99) < 2.5 and abs(np.nanmedian(err)) < 1.6, [np.nanpercentile(np.abs(err), 99), np.nanmedian(err)])
check("a_survey_is_proven_by_others", J["proof"]["AA01"][0] >= 200 and J["proof"]["AA01"][1] > .95, J["proof"]); check("each_survey_counts_once", J["T"].shape[0] == 2, J["surveys"])

twin = [dict(f, survey="AA02") if f["survey"] == "AA01" else f for f in F if f["survey"] == "AA01"]; K = S.join(F + twin, W, H); check("one_cruise_under_two_names_counts_once", sorted(set(K["surveys"])) == ["AA01", "BB02"] or sorted(set(K["surveys"])) == ["AA02", "BB02"], K["surveys"])

# ---------- trust and edges ----------
def bank(D, T, passes, B, listed=()): return S.finish(D, T, passes, B, LA, LO, listed)
H2, W2 = J["T"].shape[1:]; blk = lambda a: S.blocks(np.arange(W * H), a.ravel(), W, H); sea = truth.copy(); sea[:, 240:] = np.nan; b2 = blk(sea); two, one = np.array([b2, b2]), np.array([b2]); none, again = np.zeros((H2, W2), int), np.full((H2, W2), 2)
right = truth + 1.0; bad = right + 110 * np.exp(-((xx - 110) ** 2 + (yy - 200) ** 2) / 2 / 35 ** 2); hole = np.hypot(xx - 110, yy - 200) < 30
X, w, use, doubt, n = bank(sea, two, none, right); inner = np.zeros((H, W), bool); inner[30:-30, 30:200] = True
check("where_noaa_agrees_the_sonar_is_used", use[inner].mean() > .99 and not doubt.any() and np.abs(X - truth)[inner].max() < 4 and np.median(np.abs(X - truth)[inner]) < .3, [use[inner].mean(), doubt.sum(), np.abs(X - truth)[inner].max()])
check("the_pinnacle_is_on_the_map", abs(X[PIN[0] - 4:PIN[0] + 5, PIN[1] - 4:PIN[1] + 5].min() - truth[PIN]) < 3, X[PIN]); check("noaas_own_beyond_it", np.abs(X - right)[:, 265:].max() < .05 and (w[:, 262:] == 0).all(), np.abs(X - right)[:, 265:].max())
check("nothing_changes_at_the_frames_rim", all(np.abs(q).max() < .05 for q in ((X - right)[0], (X - right)[-1], (X - right)[:, 0])), [np.abs((X - right)[0]).max()])
X, w, use, doubt, n = bank(sea, two, none, bad); check("two_surveys_beat_noaa", use[hole].all() and np.abs(X - truth)[hole].max() < 4 and not doubt[hole].any() and n["backed"] == n["off"] > 0, [use[hole].mean(), n])
X, w, use, doubt, n = bank(sea, one, none, bad); check("one_survey_alone_does_not", not use[hole].any() and doubt[hole].all() and n["backed"] == 0, [use[hole].mean(), doubt[hole].mean(), n]); check("but_counts_where_noaa_agrees", use[30:120, 30:80].all())
X, w, use, doubt, n = bank(sea, one, again, bad); check("two_passes_of_a_proven_one_do", use[hole].all() and not doubt[hole].any() and n["one survey"] == n["off"] > 0, n)
once = again.copy(); once[:, 22:24] = 1; X, w, use, doubt, n = bank(sea, one, once, bad); check("one_pass_between_them_does_too", use[hole].all(), n); once[:, 14:30] = 1; X, w, use, doubt, n = bank(sea, one, once, bad); check("a_wide_strip_of_single_passes_does_not", not use[195:205, 105:115].any() and doubt[195:205, 105:115].all(), n)
step = right.copy(); step[:, 200:] += 60; X, w, use, doubt, n = bank(sea, two, none, step); far = X[:, 245:] - truth[:, 245:]; added = np.diff(X - step, axis=1)[60:-60, 225:]
check("no_ledge_where_the_sonar_ends", np.abs(added).max() < .25 * 8, np.abs(added).max()); check("marked_uncertain_beside_a_big_mismatch", doubt[60:-60, 244:255].mean() > .9, doubt[60:-60, 244:255].mean()); check("the_sonar_itself_is_untouched_there", np.abs(X - truth)[60:-60, 60:225].max() < 4)
s_, w_, n_, e_ = LA[260], LO[260], LA[200], LO[300]; X, w, use, doubt, n = bank(sea, two, none, right, [(s_, w_, n_, e_)]); check("a_listed_place_the_sonar_misses_stays_uncertain", doubt[205:255, 265:295].all() and not doubt[:190].any(), doubt[205:255, 265:295].mean())
isle = np.full((H, W), np.nan); isle[100:130, 100:130] = truth[100:130, 100:130]; X, w, use, doubt, n = bank(isle, two, none, right); check("a_scrap_of_sonar_is_not_used", not use.any() and np.array_equal(X, right))
noisy = sea.copy(); noisy[200:260, 60:130] += rng.choice([-9, 9], (60, 70)); X, w, use, doubt, n = bank(noisy, two, none, right); check("a_patch_that_jumps_up_and_down_is_not_used", not use[212:248, 72:118].any(), use[212:248, 72:118].mean())

split = sea.copy(); split[:, 120:] -= 40; split[:, 118:134] = np.nan; sp = blk(split); X, w, use, doubt, n = bank(split, np.array([sp, sp]), none, right); V = (X - right)[60:-60, 60:190]; check("a_gap_is_bridged_without_a_ledge", np.abs(np.diff(V, axis=1)).max() < 6 and np.abs(np.diff(V, axis=0)).max() < 2 and -30 < V[:, 65].mean() < -8, [np.abs(np.diff(V, axis=1)).max(), V[:, 65].mean()])
edge_ = sea.copy(); edge_[:, 230:240] += 17.0 * np.arange(1, 11); sp = blk(edge_); X, w, use, doubt, n = bank(edge_, np.array([sp, sp]), none, right); check("a_wall_at_the_sonars_edge_is_a_bad_beam", np.abs(np.diff(X - right, axis=1))[60:-60, 200:].max() < 6 and not use[60:-60, 233:].any(), np.abs(np.diff(X - right, axis=1))[60:-60, 200:].max())
b3 = blk(sea); b3[24:30, 24:30] = np.nan; odd = sea.copy(); odd[120:150, 120:150] *= 1.4; X, w, use, doubt, n = bank(odd, np.array([blk(odd), b3]), np.ones((H2, W2), int), right); check("one_pass_that_breaks_from_the_sonar_around_it_is_not_used", not use[126:144, 126:144].any() and use[60:100, 60:100].all(), use[126:144, 126:144].mean())
dome = sea * (1 + .16 * np.clip(2.2 * np.exp(-((xx - 130) ** 2 + (yy - 140) ** 2) / 2 / 9 ** 2), 0, 1)); hill = np.hypot(xx - 130, yy - 140) < 9; b4 = blk(sea); b4[blk(hill.astype(float)) > 0] = np.nan
for n_, k in (("one_pass_a_sixth_off_from_all_around_it_is_not_used", 1), ("two_passes_are", 2)): X, w, use, doubt, n = bank(dome, np.array([blk(dome), b4]), np.full((H2, W2), k), right); check(n_, use[hill].mean() < .01 and doubt[hill].mean() > .99 if k == 1 else use[hill].all(), [use[hill].mean(), doubt[hill].mean()])
lift = np.where(xx < 60, sea, np.nan); far_ = right + 120; X, w, use, doubt, n = bank(lift, two, none, far_); m = ~use & S.wrong(far_, X); check("noaas_depth_moved_far_beside_the_sonar_is_uncertain", m.sum() > 500 and doubt[m].mean() > .97, [m.sum(), doubt[m].mean()])

full = truth + 0.; low = right + 45; sp = blk(full); D_, T_, P_ = S.margin(full, np.array([sp, sp]), none); m_ = S.MARGIN; la_, lo_ = S.lonlat(x0 - m_, y0 - m_, W + 2 * m_, H + 2 * m_); X, w, use, doubt, n = S.finish(D_, T_, P_, np.pad(low, m_, mode="edge"), la_, lo_); q = X[m_:-m_, m_:-m_]
check("sonar_isnt_bent_at_the_banks_outer_edge", np.abs(q - truth)[4:-4, 4:-4].max() < 5 and np.percentile(np.abs(q - truth), 98) < 1.5 and w[m_ + 4:-m_ - 4, m_ + 4:-m_ - 4].min() == 1 and np.abs(X - np.pad(low, m_, mode="edge"))[[0, -1]].max() < .05, [np.abs(q - truth)[4:-4, 4:-4].max(), np.percentile(np.abs(q - truth), 98)])
isle = np.where((xx < 120) | (np.hypot(xx - 220, yy - 200) < 16), truth, np.nan); pit = right + 900 * np.exp(-((xx - 220) ** 2 + (yy - 200) ** 2) / 2 / 6 ** 2); sp = blk(isle); X, w, use, doubt, n = bank(isle, np.array([sp, sp * np.nan]), (sp > 0).astype(int), pit); deep_ = np.hypot(xx - 220, yy - 200) < 10; check("sonar_that_was_left_out_still_marks_a_false_pit", not use[deep_].any() and doubt[deep_].all() and not doubt[60:140, 200:240].any(), [use[deep_].mean(), doubt[deep_].mean()])

# ---------- what a depth rests on ----------
Z = {"X": (truth + 0.), "B": truth + 10., "w": np.where(xx < 128, 1., np.where(xx < 192, .5, 0.)), "use": xx < 128, "x0": 16 * 1000, "y0": 16 * 2000}; c = S.coverage(Z); rows_ = "".join(k * int(n, 36) for n, k in re.findall(r"([0-9a-z]+)\.([sbn])", c[4]))
check("the_grid_says_sonar_between_or_noaa", c[:2] == [1000, 2000] and len(rows_) == c[2] * c[3] and rows_[:16] == "ssssssssbbbbnnnn", [c[:4], rows_[:20]])

# ---------- the boxes ----------
m = np.zeros((400, 400), bool); m[20:300, 20:60] = True; m[260:300, 60:330] = True; m[5:9, 380:384] = True; b = S.boxes(m); c = np.zeros_like(m); [c.__setitem__((slice(r[0], r[2]), slice(r[1], r[3])), True) for r in b]; check("boxes_hold_every_square_and_little_else", (c | ~m).all() and len(b) <= 4 and (c & ~m).sum() < 9000, [b, (c & ~m).sum()])

# ---------- tiles: one bank at every zoom ----------
q = rng.integers(-9000, 200, (258, 258)); check("a_tile_reads_back", np.array_equal(S.decode(S.encode(q)), q)); P = {"X": right - 10., "B": right, "w": np.ones((H, W)), "x0": x0, "y0": y0}
for z in (9, 11, 14): r0, c0, g = S.pieces(P, z); check(f"what_the_sonar_changes_adds_up z{z}", abs(g.sum() * 4 ** (14 - z) + 10 * W * H) < 1e-3 * W * H and g.min() >= -10.001, [g.sum(), g.min()])
t = np.zeros((258, 258)); S.lay(t, 256 * 7 + 200, 256 * 3 - 5, np.ones((400, 20)), 3, 7, lambda a, b: a + b); check("it_lands_in_the_right_pixels", t[201:, :16].all() and t.sum() == 57 * 16, t.sum())

# ---------- the shipped tiles ----------
IX = json.load(open(os.path.join(ROOT, "web", "data", "usgs.json"))); so = IX["sonar"]; tiles = {int(z): {tuple(c) for c in l} for z, l in so["tiles"].items()}; path = lambda z, x, y: os.path.join(ROOT, "web", "tiles", "usgs", str(z), str(x), f"{y}.bin"); memo = {}
def tile(z, x, y): k = (z, x, y); memo[k] = memo[k] if k in memo else S.decode(open(path(*k), "rb").read()); return memo[k]
check("seven_banks_each_with_its_years", sorted(b[0] for b in so["banks"]) == ["14 Mile", "181", "182", "209", "43", "60 Mile", "Osborn"] and all(len(b) == 7 and 2000 <= b[5] <= b[6] <= 2026 for b in so["banks"]) and "NCEI" in so["src"] and "10.7289/V56T0JNC" in so["src"], so["banks"]); check("zooms_9_to_14", sorted(tiles) == list(range(9, 15)))
usgs = {(r[0], r[1]) for r in IX["tiles"]}; there = {z: {(int(x), int(f[:-4])) for x in os.listdir(os.path.join(ROOT, "web", "tiles", "usgs", str(z))) for f in os.listdir(os.path.join(ROOT, "web", "tiles", "usgs", str(z), x))} for z in range(9, 15)}
for z in range(9, 15): check(f"every_listed_tile_is_there_and_no_other z{z}", there[z] == tiles[z] | (usgs if z == 14 else set()), [len(there[z]), len(tiles[z])])
for z in range(10, 15): check(f"wider_ones_hold_the_closer_ones z{z}", {(x // 2, y // 2) for x, y in tiles[z]} <= tiles[z - 1], z)
size = [os.path.getsize(path(z, x, y)) for z in tiles for x, y in tiles[z]]; check("small_enough", max(size) < 90000 and sum(size) < 13e6, [max(size), sum(size)]); bad_ = [(z, c) for z in tiles for c in tiles[z] if (tile(z, *c) == -32768).any()]; check("no_blanks", not bad_, bad_[:4])
edge = [(z, x, y, int(np.abs(tile(z, x, y)[:, 256:258] - tile(z, x + 1, y)[:, 0:2]).max())) for z in tiles for x, y in tiles[z] if (x + 1, y) in tiles[z]]; check("neighbors_meet_exactly", len(edge) > 100 and all(e[3] <= 1 for e in edge), sorted(edge, key=lambda e: -e[3])[:4])
def feet(la, lo, z):
    n = 2 ** z; X = (lo + 180) / 360 * n; Y = (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n; g = tile(z, int(X), int(Y)); gx, gy = (X % 1) * 256 + .5, (Y % 1) * 256 + .5; i, j = int(gx), int(gy); fx, fy = gx - i, gy - j
    return -((g[j, i] * (1 - fx) + g[j, i + 1] * fx) * (1 - fy) + (g[j + 1, i] * (1 - fx) + g[j + 1, i + 1] * fx) * fy) / 4 * 3.28084
C = json.load(open(os.path.join(ROOT, "tools", "fixtures", "chart-soundings-banks.json")))["soundings"]; C = [c for c in C if c[0] != "9 Mile"];   # (NOAA's own survey stays there)
near = lambda la, lo: [feet(la + i * .00025, lo + j * .0003, 14) for i in (-3, -2, -1, 0, 1, 2, 3) for j in (-3, -2, -1, 0, 1, 2, 3)]
miss = [(b, la, lo, ft, round(feet(la, lo, 14)), max(0, min(near(la, lo)) - ft, ft - max(near(la, lo)))) for b, la, lo, ft in C]; good = [m[5] <= .05 * m[3] + 10 for m in miss]; check("nine_of_ten_charted_depths_agree", len(miss) >= 108 and np.mean(good) >= .9, [len(miss), np.mean(good), [m for m, k in zip(miss, good) if not k]])
os_ = [abs(m[4] - m[3]) for m in miss if m[0] == "Osborn"]; check("osborn_to_a_few_feet", len(os_) >= 25 and np.median(os_) <= 10, [len(os_), np.median(os_)])   # NOAA's mosaic: 103 ft
for z in range(9, 14): r = [abs(feet(la, lo, z) - feet(la, lo, 14)) / ft for b, la, lo, ft in C]; check(f"the_same_bottom_from_farther_out z{z}", np.median(r) < {9: .03, 10: .02}.get(z, .01), [np.median(r), max(r)])
f15 = [(la, lo) for b, la, lo, ft in C if os.path.exists(path(15, *(int(v) for v in ((lo + 180) / 360 * 2 ** 15, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * 2 ** 15))))]; r = [abs(feet(la, lo, 15) - feet(la, lo, 14)) for la, lo in f15]; check("and_in_the_close_ups_we_had_there", len(r) >= 3 and max(r) < 8, [len(r), max(r, default=None)])
PL = json.load(open(os.path.join(ROOT, "pipeline", "depth_places.json"))); box_ok = all(p["why"] for p in PL["uncertain"]["places"]); check("open_places_say_why", box_ok)

# ---------- what the list says about them ----------
check("the_9_mile_keeps_noaas_survey", not any(b[1] <= 32.634 <= b[3] and b[2] <= -117.43 <= b[4] for b in so["banks"]) and not os.path.exists(path(14, 2847, 6619)))
def rests(la, lo):   # as the app reads it: sonar, between, or NOAA's
    i = next((i for i, b in enumerate(so["banks"]) if b[1] <= la <= b[3] and b[2] <= lo <= b[4]), None); n = 256 * 1024
    if i is None: return None
    c0, r0, cols, rows, t = so["where"][i]; c, r = int((lo + 180) / 360 * n) - c0, int((1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n) - r0; return "".join(k * int(m, 36) for m, k in re.findall(r"([0-9a-z]+)\.([sbn])", t))[r * cols + c]
check("each_bank_says_where_its_sonar_is", len(so["where"]) == 7 and all(sum(int(m, 36) for m, k in re.findall(r"([0-9a-z]+)\.([sbn])", t)) == cols * rows for _, _, cols, rows, t in so["where"]) and sum(len(w[4]) for w in so["where"]) < 20000, [w[:4] for w in so["where"]])
check("sonar_on_osborns_top_and_none_in_the_60_miles_far_corner", rests(33.35, -119.036) == "s" and rests(32.104, -118.206) == "n", [rests(33.35, -119.036), rests(32.104, -118.206)])
check("every_new_tile_has_a_version_in_its_address", so["v"] >= 3 and all(len(r) > 4 and r[4] == so["v"] for r in IX["tiles"] if (r[0], r[1]) in tiles[14]), so.get("v"))
# building the USGS close-ups again must not lose any of it
import usgs_depth as U
with tempfile.TemporaryDirectory() as t:
    was_ = U.INDEX, U.WORK, U.run, U.fetch_noaa, U.near_fix; U.INDEX, U.WORK = os.path.join(t, "usgs.json"), t; json.dump(IX, open(U.INDEX, "w")); a = next((r for r in IX["tiles"] if (r[0], r[1]) in tiles[14])); b = next((r for r in IX["tiles"] if (r[0], r[1]) not in tiles[14])); built = []
    U.run, U.fetch_noaa, U.near_fix = lambda left, n: built.extend(left), lambda l: None, lambda x, y: True; U.fix(1, 0, {tuple(a[:2]), tuple(b[:2])}); check("a_square_with_sonar_is_never_built_over", built == [tuple(b[:2])], built)
    U.write_index({tuple(r[:2]): {"x": r[0], "y": r[1], "kids": 15, "z14": True, "rev": 9, "usgs": .5, "water": 1} for r in (a, b)}); new = json.load(open(U.INDEX)); check("the_list_keeps_the_sonar", new.get("sonar") == so and a in new["tiles"] and [b[0], b[1], 15, 1, 9] in new["tiles"], [new.get("sonar") is None, a, b]); U.INDEX, U.WORK, U.run, U.fetch_noaa, U.near_fix = was_
print("FAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
