"""Ship sonar at seven offshore banks: the raw soundings of research ships, cleaned, brought to low water and joined with NOAA's
depth mosaic, as the app's own depth tiles for zoom 9 to 14 (the app enlarges zoom 14 for closer views). Spec: "Better maps than
the rivals", part 6. Built once and committed; no schedule, and phones never ask for the raw files.

Source: NOAA NCEI Multibeam Bathymetry Database (doi:10.7289/V56T0JNC), read from NOAA's public copy on Amazon
(noaa-dcdb-bathymetry-pds). Free to use, to be cited, raw, not for navigation (NCEI's own words, read Dec 27, 2026). What comes
out is changed by us and is never called NOAA's own depths. The tides are NOAA's measured water levels (CO-OPS).

How a bank is made
 1. read     each file: soundings the ship's software flagged and beams more than 2.5 times as far out as they are deep are left out;
             what strays from the file's own 40 m surface goes; the middle depth of each square (a zoom-14 pixel, about 8 m) is kept.
 2. low water: the tide measured that hour (La Jolla or Los Angeles) comes off.
 3. join     each file is shifted by its middle difference from the other surveys. One that needs more than 2% of the depth, or
             scatters more than that, is left out. Files from before 2000 are left out.
 4. trust    where the sonar and NOAA's mosaic differ by both 60 ft and 20%, the sonar is used only if two surveys agree within 5%,
             or two passes (over ten minutes apart) of one survey that other surveys have proven on this bank (at least 200 squares of
             40 m shared, 19 of 20 within 5%), or one pass of such a survey no more than 200 m from squares like that on either side.
             Anything else there is "Depth uncertain".
 5. edges    beside the sonar, NOAA's depths are lifted or lowered to meet it, fading out over 150 m or more, so no ledge is drawn that
             isn't there.

Run:  python3 pipeline/ship_sonar.py read [bank ...]     fetches what isn't here yet (about 2.5 GB for all seven) and reads it
      python3 pipeline/ship_sonar.py build [bank ...]    makes the banks, a few seconds each
      python3 pipeline/ship_sonar.py check bank          builds the bank without each of its five biggest surveys and compares
      python3 pipeline/ship_sonar.py places [bank ...]   prints what is left uncertain, for pipeline/depth_places.json
      python3 pipeline/ship_sonar.py tiles               writes web/tiles/usgs and marks web/data/usgs.json
"""
import concurrent.futures as cf, datetime as dt, json, math, multiprocessing as mp, os, struct, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, warnings, zlib
import numpy as np
from scipy.ndimage import binary_closing, binary_dilation, binary_fill_holes, binary_opening, distance_transform_edt as edt, gaussian_filter, label, map_coordinates, median_filter, uniform_filter
import usgs_depth as U
import polite; polite.install()   # our name and contact on every request to NOAA, and each is counted (README, "NOAA requests: the contract")
from polite import UA     # NOAA's bucket on Amazon gets our name too

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
WORK = os.environ.get("SFC_SONAR_WORK", "/tmp/ship_sonar")
LIST = "https://gis.ngdc.noaa.gov/arcgis/rest/services/multibeam_files/MapServer/0/query"
FILES = "https://noaa-dcdb-bathymetry-pds.s3.amazonaws.com/"
TIDES = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
SONARS = ("122", "124", "302", "304", "710", "712", "120")   # Kongsberg's, on ships since 2000
FROM_YEAR = 2000
PLACES = json.load(open(os.path.join(HERE, "depth_places.json")))
WAS = "456c21d5"                      # the last commit whose close-ups hold no ship sonar: the tiles are always joined to those
REV = 3                               # the fifth number of a square whose close-up had an address before
Z = 14; NP = 256 * 2 ** Z; Q = 5      # squares of one zoom-14 pixel; blocks of 5 of them, about 40 m
OPEN = {"182": [[32.7101, -117.7250, 32.7122, -117.7238]], "Osborn": [[33.4200, -119.1715, 33.4215, -119.1697], [33.4198, -119.1465, 33.4210, -119.1450]]}   # left open by hand: sonar that was thinned out, or lies past the frame, says otherwise
WRONG_M, WRONG_SHARE, AGREE = 18.288, .2, .05; SQUARE, STEEP = 8.05, 1.73   # meters on a side at 33 N


def around(lat, lon, m=2900): dy, dx = m / 110900, m / (111320 * math.cos(math.radians(lat))); return (lat - dy, lon - dx, lat + dy, lon + dx)


# Not the 9 Mile: read and tried on Dec 28, 2026. NOAA's survey is good there (two cruises beat it by 5% on 0.06 square km in all), and the edges of single passes drew a 30 ft ridge that isn't there.
BANKS = {   # name: (south, west, north, east), the tide station
    "209": (around(33.09529, -117.87244), "9410230"), "181": (around(32.90343, -117.88443), "9410230"), "182": (around(32.69005, -117.70775), "9410230"),
    "14 Mile": (around(33.40089, -118.00555), "9410660"), "43": (around(32.6546, -117.97207), "9410230"),
    "60 Mile": ((32.000, -118.302, 32.108, -118.200), "9410230"), "Osborn": ((33.317, -119.206, 33.418, -118.956), "9410660")}


def px(lon): return (np.asarray(lon) + 180) / 360 * NP
def py(lat): return (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * NP
def grid(box):   # the bank's frame: first column and row (zoom-14 pixels), width, height
    s, w, n, e = box; x0, y0 = int(px(w)), int(py(n)); return x0, y0, int(math.ceil(px(e))) - x0, int(math.ceil(py(s))) - y0
def lonlat(x0, y0, W, H): return np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * (np.arange(H) + y0 + .5) / NP)))), (np.arange(W) + x0 + .5) / NP * 360 - 180
def work(*p): f = os.path.join(WORK, *p); os.makedirs(os.path.dirname(f), exist_ok=True); return f


# ---------- small tools ----------
def middles(k, z, n):
    """The middle value of z for each key k, on n keys (NaN where there is none), and how many there were."""
    o = np.lexsort((z, k)); k, z = k[o], z[o]; u, s, c = np.unique(k, return_index=True, return_counts=True)
    g = np.full(n, np.nan); g[u] = (z[s + (c - 1) // 2] + z[s + c // 2]) / 2; cn = np.zeros(n, np.int32); cn[u] = c; return g, cn
def soft(a, s):   # a blur that leaves missing squares out
    m = np.isfinite(a).astype(float); g = gaussian_filter(np.where(m > 0, a, 0), s); v = gaussian_filter(m, s); return np.where(v > .05, g / np.maximum(v, 1e-9), np.nan)
def disk(r): return np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r + .3
def big(m, n, st=None): l, _ = label(m, st); c = np.bincount(l.ravel()); c[0] = 0; return c[l] >= n   # only patches of n squares or more
def ease(t): t = np.clip(t, 0, 1); return t * t * (3 - 2 * t)
def wrong(noaa, sonar):
    with np.errstate(invalid="ignore"): return (np.abs(noaa - sonar) > WRONG_M) & (np.abs(noaa - sonar) > WRONG_SHARE * sonar)
def spread(a, d):
    """The values of a carried into its gaps: at each square a blur about as wide as the way to the nearest value (d)."""
    m = np.isfinite(a).astype(float); v = np.where(m > 0, a, 0); t = np.clip(np.log2(np.maximum(d, .7) / .7), 0, 8.999); k = t.astype(int); t -= k; out = np.zeros(a.shape)
    for i in range(10):
        share = np.where(k == i, 1 - t, 0) + np.where(k == i - 1, t, 0)
        if share.any(): g = gaussian_filter(m, .7 * 2 ** i, truncate=6); out += share * gaussian_filter(v, .7 * 2 ** i, truncate=6) / np.maximum(g, 1e-300)
    return out
def bridge(a, d, levels=(4, 1), rounds=250):
    """a with its gaps filled like a skin stretched between their edges: straight across a narrow one, no step in the middle where two sides disagree."""
    out = spread(a, d)
    for q in levels:
        H, W = a.shape; h, w = H // q * q, W // q * q; know = np.isfinite(a[:h, :w]).reshape(h // q, q, w // q, q).any((1, 3)); v = out[:h, :w].reshape(h // q, q, w // q, q).mean((1, 3))
        if q > 1: n = np.isfinite(a[:h, :w]).reshape(h // q, q, w // q, q).sum((1, 3)); v = np.where(know, np.nan_to_num(a[:h, :w]).reshape(h // q, q, w // q, q).sum((1, 3)) / np.maximum(n, 1), v)
        first = v.copy()
        for _ in range(rounds): p = np.pad(v, 1, mode="edge"); v = np.where(know, v, (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4)
        out[:h, :w] = np.where(np.isfinite(a[:h, :w]), a[:h, :w], v if q == 1 else out[:h, :w] + zoomed(v - first, q))
    return out
def zoomed(a, q): return map_coordinates(a, np.meshgrid((np.arange(a.shape[0] * q) + .5) / q - .5, (np.arange(a.shape[1] * q) + .5) / q - .5, indexing="ij"), order=1, mode="nearest")
def closed(m, r): return binary_closing(np.pad(m, r + 1), disk(r))[r + 1:-r - 1, r + 1:-r - 1]


# ---------- 1. read ----------
def get(url, params=None, tries=4):
    if params: url += "?" + urllib.parse.urlencode(params)
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404): return None
        except OSError: pass
        time.sleep(3 * (k + 1))
    raise RuntimeError("no answer: " + url[:120])


def key(path): d, f = path.replace("ocean/ships/", "mb/ships/").rsplit("/", 1); return f"{d}/generated/{f.removesuffix('.gz')}.fbt"


def listing(bank):
    f = work("list", bank + ".json")
    if os.path.exists(f): return json.load(open(f))
    s, w, n, e = BANKS[bank][0]; rows = []
    while True:
        r = json.loads(get(LIST, {"f": "json", "geometry": f"{w},{s},{e},{n}", "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outFields": "SURVEY_NAME,INSTRUMENT,DATA_FILE,DATA_TYPE",
                                  "returnGeometry": "false", "resultOffset": len(rows)}))
        rows += [x["attributes"] for x in r["features"]]; time.sleep(1)
        if not r.get("exceededTransferLimit") or not r["features"]: break
    rows = [r for r in rows if any(i in r["INSTRUMENT"] for i in SONARS)]; done = {r["SURVEY_NAME"] for r in rows if "PROC" in r["DATA_TYPE"]}
    rows = [{"survey": r["SURVEY_NAME"], "sonar": r["INSTRUMENT"].split()[-1], "key": key(r["DATA_FILE"])} for r in rows if "PROC" in r["DATA_TYPE"] or r["SURVEY_NAME"] not in done]   # the survey team's own cleaned files first
    rows = list({r["key"]: r for r in rows}.values()); json.dump(rows, open(f, "w"), indent=0); return rows


HEAD = struct.Struct(">5d7f4h2f")
def soundings(b, box, margin=.02):
    """MB-System "fbt" (version 5) records inside a box: latitude, longitude, depth (m), how far out the beam was (times its depth), time."""
    s, w, n, e = box; size, i, out = len(b), 0, []
    while i < size - 90:
        tag = b[i:i + 2]
        if tag in (b"cc", b"##"): i += 130; continue
        if tag not in (b"V5", b"V4"):
            j = b.find(b"V5", i + 1, i + 4000); i = j if j > 0 else i + 4000; continue
        tm, lon, lat, draft, _, head, _, _, _, _, _, _, nb, na, ns, _, ds, xs = HEAD.unpack_from(b, i + 2)
        if not (0 <= nb < 2000 and 0 <= na < 9000 and 0 <= ns < 30000 and 0 < ds < 100 and abs(lat) < 90): i += 2; continue
        o = i + 90; i = o + 7 * nb + 2 * na + 6 * ns
        if not nb or i > size or not (s - margin < lat < n + margin and w - margin < lon < e + margin): continue
        flag = np.frombuffer(b, np.uint8, nb, o); dep = np.frombuffer(b, ">i2", nb, o + nb) * ds; ac = np.frombuffer(b, ">i2", nb, o + 3 * nb) * xs; al = np.frombuffer(b, ">i2", nb, o + 5 * nb) * xs
        h = math.radians(head); la = lat + (al * math.cos(h) - ac * math.sin(h)) / 110900; lo = lon + (ac * math.cos(h) + al * math.sin(h)) / (111320 * math.cos(math.radians(lat))); out_ = np.abs(ac) / np.maximum(dep, 1)
        q = (flag == 0) & (dep > 20) & (out_ < 2.5) & (la > s) & (la < n) & (lo > w) & (lo < e)
        if q.any(): out.append(np.column_stack([la[q], lo[q], dep[q] + draft, out_[q], np.full(q.sum(), tm)]))
    return np.concatenate(out) if out else np.zeros((0, 5))


def one_file(P, box):
    """One file's soundings -> its middle depth, count, beam and time in each square, and the 40 m blocks it saw in each ten minutes."""
    if len(P) <= 200: return None
    x0, y0, W, H = grid(box); x, y, z = px(P[:, 1]) - x0, py(P[:, 0]) - y0, P[:, 2]; W2, H2 = W // Q + 1, H // Q + 1; bk = (y / Q).astype(np.int64) * W2 + (x / Q).astype(int); ok = np.ones(len(z), bool)
    for it in range(3):
        g = soft(middles(bk[ok], z[ok], W2 * H2)[0].reshape(H2, W2), .7); r = np.abs(z - map_coordinates(np.where(np.isfinite(g), g, np.nanmedian(g)), [y / Q - .5, x / Q - .5], order=1, mode="nearest"))
        rough = np.nan_to_num(soft(middles(bk, r, W2 * H2)[0].reshape(H2, W2), .7)).ravel()[bk]   # rocks and ledges scatter honestly: more room there
        ok = r < np.maximum(np.maximum(4, .04 * z) * (2 if it == 0 else 1), 4 * np.minimum(rough, .08 * z))
    if ok.sum() < 200: return None
    x, y, z, a, t, bk = x[ok], y[ok], z[ok], P[ok, 3], P[ok, 4], bk[ok]; k = y.astype(int) * W + x.astype(int); g, c = middles(k, z, W * H); u = np.where(c)[0]
    p = (t // 600).astype(np.int64) * (W2 * H2) + bk; o = np.lexsort((z, p)); pk, s, pc = np.unique(p[o], return_index=True, return_counts=True); pz = z[o][s + pc // 2]
    return {"u": u, "z": g[u], "c": c[u], "a": np.bincount(k, a, W * H)[u] / c[u], "t": np.bincount(k, t - t[0], W * H)[u] / c[u] + t[0], "pk": pk[pc > 3], "pz": pz[pc > 3]}


def read_one(job):
    bank, r = job; f = work("read", bank, f"{zlib.crc32(r['key'].encode()):08x}.npz"); raw = work("raw", r["key"].replace("/", "_"))
    if os.path.exists(f) or not os.path.exists(raw): return
    got = one_file(soundings(open(raw, "rb").read(), BANKS[bank][0]), BANKS[bank][0]) or {}; np.savez(f + ".tmp.npz", survey=r["survey"], sonar=r["sonar"], **got); os.replace(f + ".tmp.npz", f)


def read(bank):
    rows = listing(bank); left = [r for r in rows if not os.path.exists(work("raw", r["key"].replace("/", "_")))]
    def fetch(r):
        b = get(FILES + r["key"]); f = work("raw", r["key"].replace("/", "_"))
        if b is None: return 1
        open(f + ".tmp", "wb").write(b); os.replace(f + ".tmp", f); return 0
    with cf.ThreadPoolExecutor(4) as p: missing = sum(p.map(fetch, left))
    with mp.Pool(min(4, os.cpu_count() or 1), maxtasksperchild=6) as p: list(p.imap_unordered(read_one, [(bank, r) for r in rows]))
    print(f"{bank}: {len(rows)} files, {len(left)} fetched, {missing} not there", flush=True)


# ---------- 2. low water ----------
def tide(station, t):
    """The water level (m above mean lower low water) NOAA measured at each time; NaN on a day it has none."""
    t = np.asarray(t, float); out = np.full(len(t), np.nan)
    for d in np.unique(t // 86400):
        day = dt.datetime.fromtimestamp(d * 86400, dt.timezone.utc); f = work("tide", f"{station}-{day:%Y%m%d}.json")
        if not os.path.exists(f):
            r = json.loads(get(TIDES, {"product": "hourly_height", "station": station, "begin_date": f"{day:%Y%m%d}", "end_date": f"{day + dt.timedelta(1):%Y%m%d}", "datum": "MLLW", "units": "metric",
                                       "time_zone": "gmt", "format": "json", "application": "SaltwaterDashboard"}) or b"{}")
            json.dump([[dt.datetime.strptime(v["t"], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc).timestamp(), float(v["v"])] for v in r.get("data", []) if v["v"]], open(f, "w")); time.sleep(.3)
        v = json.load(open(f)); m = t // 86400 == d
        if len(v) >= 20: out[m] = np.interp(t[m], *np.array(v).T)
    return out


def load(bank):
    out = []; d = os.path.join(WORK, "read", bank)
    for f in sorted(os.listdir(d)):
        q = np.load(os.path.join(d, f))
        if "u" not in q or len(q["u"]) < 150: continue
        h = tide(BANKS[bank][1], q["t"]); year = dt.datetime.fromtimestamp(float(q["t"][0]), dt.timezone.utc).year
        if year < FROM_YEAR or not np.isfinite(h).all(): continue
        out.append({"survey": str(q["survey"]), "sonar": str(q["sonar"]), "year": year, "u": q["u"], "z": (q["z"] - h).astype(np.float32), "c": q["c"], "a": q["a"].astype(np.float32),
                    "pk": q["pk"], "pz": (q["pz"] - h.mean()).astype(np.float32)})
    return out


# ---------- 3. join ----------
def blocks(u, z, W, H):   # 40 m middles
    W2, H2 = W // Q + 1, H // Q + 1; g, c = middles((u // W // Q) * W2 + (u % W) // Q, z, W2 * H2); g[c < 4] = np.nan; return g.reshape(H2, W2)


def one_cruise(F, W, H):
    """NOAA lists some lines under two cruise names. The same ship over the same 40 m in the same ten minutes is one survey: it can't back itself. A file that is there twice counts once."""
    seen, out, name = set(), [], {}
    def root(n):
        while name.get(n, n) != n: n = name[n]
        return n
    for f in F:
        k = (len(f["u"]), zlib.crc32(np.asarray(f["u"]).tobytes()), zlib.crc32(np.round(np.asarray(f["z"]), 1).astype(np.float32).tobytes()))
        same = [g for g in out if len(f["pk"]) and len(g["pk"]) and root(g["survey"]) != root(f["survey"]) and len(np.intersect1d(f["pk"], g["pk"])) > .2 * min(len(f["pk"]), len(g["pk"]))]
        for g in same: name[root(f["survey"])] = root(g["survey"])
        if k not in seen: seen.add(k); out.append(f)
    return [dict(f, survey=root(f["survey"])) for f in out]


def join(F, W, H, say=None):
    """The files of a bank -> depth (NaN where there is none), soundings used, each survey's 40 m blocks, passes that agree, proof, what was left out."""
    F = [dict(f, off=0.) for f in one_cruise(F, W, H)]; G = [blocks(f["u"], f["z"], W, H) for f in F]; out = []
    def by_survey(): d = {}; [d.setdefault(f["survey"], []).append(g) for f, g in zip(F, G)]; return {s: np.nanmedian(v, 0) for s, v in d.items()}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        for _ in range(4):   # each file against the middle of the surveys, so one ship's many lines don't outvote the rest
            T = np.array(list(by_survey().values())); R = np.nanmedian(T, 0); n = np.isfinite(T).sum(0); keep = []
            for f, g in zip(F, G):
                m = np.isfinite(g) & (n > 1); r = (g - R)[m]
                if len(r) < 8: keep.append((f, g)); continue
                o = float(np.median(r)); spread = float(np.median(np.abs(r - o))); lim = .02 * float(np.median(R[m])) + .5
                if abs(f["off"] + o) > lim or spread > lim: out.append((f["survey"], f["sonar"], f["year"], round(f["off"] + o, 1), round(spread, 1), len(f["u"]))); continue
                f["off"] += o; f["z"] = f["z"] - np.float32(o); keep.append((f, g - o))
            F, G = [a for a, _ in keep], [b for _, b in keep]
        k, z, c, a = (np.concatenate([f[q] for f in F]) for q in ("u", "z", "c", "a")); k = k.astype(np.int64)
        sharp = np.concatenate([np.full(len(f["u"]), {"1": 1., "0": .7}.get(f["sonar"][-2], .3) if f["sonar"][-3:] in ("710", "712", "302", "304") else .3) for f in F])   # shallow-water sonars see smaller spots
        s = soft(middles(k, z, W * H)[0].reshape(H, W), 1.2).ravel()[k]; r = np.abs(z - s); W3, H3 = W // 3 + 1, H // 3 + 1; b3 = (k // W // 3) * W3 + (k % W) // 3
        rough = soft(middles(b3, r, W3 * H3)[0].reshape(H3, W3), .8).ravel()[b3]
        ok = (r < np.maximum(np.maximum(2.5, .02 * s), 4 * np.minimum(rough, .05 * s))) & ((a < 1.6) | (rough < np.maximum(.4, .008 * s)))   # the far beams only where they run smooth
        w = sharp * np.minimum(c, 12) / (.3 + a * a) * np.where(a > 1.6, .1, 1) * ok; sw = np.bincount(k, w, W * H); D = np.where(sw > 0, np.bincount(k, w * z, W * H) / np.maximum(sw, 1e-9), np.nan); N = np.bincount(k, c * ok, W * H); D[N < 3] = np.nan
        S = by_survey(); names = list(S); T = np.array(list(S.values()), np.float32); proof = {}
        for i, name in enumerate(names):
            o = np.nanmedian(np.delete(T, i, 0), 0) if len(names) > 1 else np.full(T.shape[1:], np.nan); m = np.isfinite(T[i]) & np.isfinite(o); proof[name] = (int(m.sum()), float((np.abs(T[i] - o) < AGREE * o)[m].mean()) if m.any() else 0.)
    good = {n for n, (m, share) in proof.items() if m >= 200 and share >= .95}; have = np.where(np.isfinite(D))[0]; D2 = blocks(have, D[have], W, H); nb = D2.size; kb, kt = [np.zeros(0, int)], [np.zeros(0, int)]
    for f in F:
        if f["survey"] in good: j = f["pk"] % nb; m = np.abs(f["pz"] - f["off"] - D2.ravel()[j]) < AGREE * D2.ravel()[j]; kb.append(j[m]); kt.append(f["pk"][m] // nb)
    kb, kt = np.concatenate(kb), np.concatenate(kt); o = np.lexsort((kt, kb)); kb, kt = kb[o], kt[o]; new = np.r_[True, (np.diff(kb) != 0) | (np.diff(kt) > 1)][:len(kb)]   # neighbors in time are one pass
    if say: [say("  left out", *x) for x in out]
    return {"D": D.reshape(H, W), "N": N.reshape(H, W), "T": T, "surveys": names, "years": sorted({f["year"] for f in F}), "passes": np.bincount(kb, new, nb).astype(int).reshape(D2.shape), "proof": proof, "out": out, "files": F}


# ---------- 4 and 5. trust and edges ----------
def lonely(d, one):
    """The patches of blocks that rest on one pass and differ from the mosaic (one), and that break from the sonar around them too: by more than 8%, along most of their rim."""
    rest = np.where(one, np.nan, d); far = edt(~np.isfinite(rest)); near = one & (far < 4); out = np.zeros_like(one)
    if not near.any() or not np.isfinite(rest).any(): return out
    off = np.abs(d - spread(rest, far)) > .08 * d; l, n = label(one, np.ones((3, 3))); all_, bad = (np.bincount(l[m], minlength=n + 1) for m in (near, near & off)); share = bad / np.maximum(all_, 1)
    return (one & (share > .5)[l]) | (near & off)


def finish(D, T, passes, B, lat, lon, listed=()):
    """D: the sonar, B: NOAA's mosaic (both meters down, one square a zoom-14 pixel) -> the depths to show, how much they count (0: NOAA's alone),
    where the sonar itself is shown, and where the depth is uncertain. listed: the places already marked "Depth uncertain"."""
    raw = D; H, W = D.shape; pad = lambda a: np.pad(a, 1, constant_values=np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        jump = soft(np.abs(D - np.nanmedian([np.roll(pad(D), (i, j), (0, 1))[1:-1, 1:-1] for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)), 1.5); D = np.where(jump > np.maximum(2.5, .012 * D), np.nan, D)   # neighbors that jump up and down are noise; a cliff climbs one way
        have = np.isfinite(D); deep = soft(D, 6); sea = np.full((H, W), np.nan)
        for a, b, s in ((0, 250, .6), (250, 600, 1.), (600, 1e9, 1.7)): m = (deep >= a) & (deep < b); sea[m] = soft(D, s)[m]   # the spot one beam sees grows with depth
        m = closed(have, 2 if np.nanmedian(D) < 600 else 3); sea = np.where(m & ~np.isfinite(sea), soft(D, 2.5), sea); m &= np.isfinite(sea) & (uniform_filter(have.astype(float), 9) >= .35)
        cliff = np.hypot(*np.gradient(np.where(m, sea, np.nan))) > STEEP * SQUARE; m &= ~binary_dilation(cliff & np.isfinite(sea))   # steeper than 60 degrees: a bad edge or beam, not a bottom
        m = big(binary_opening(m, disk(5)), 4000); sea[~m] = np.nan   # thin strips and islands under a quarter of a square km go
        H2, W2 = T.shape[1:]; mid = lambda a: np.nanmedian(np.pad(a, ((0, H2 * Q - H), (0, W2 * Q - W)), constant_values=np.nan).reshape(H2, Q, W2, Q).transpose(0, 2, 1, 3).reshape(H2, W2, -1), 2)
        d2, b2 = mid(sea), mid(B); off = big(wrong(b2, d2), 4, np.ones((3, 3))); two = (np.abs(T - d2) < AGREE * d2).sum(0) > 1; back = two | (passes > 1); back |= closed(back, 5) & (passes > 0)
        alone = lonely(d2, ~two & (passes < 2) & (np.abs(d2 - b2) > WRONG_M) & (np.abs(d2 - b2) > .1 * d2))
        back &= ~binary_dilation(alone)   # one pass that breaks from the sonar around it and from the mosaic: often a bad outer beam
        off |= binary_dilation(alone) & np.isfinite(d2); lone = np.kron(off & ~back, np.ones((Q, Q), bool))[:H, :W]; use = m & ~lone
        if not use.any(): return B.copy(), np.zeros((H, W)), use, np.zeros((H, W), bool), {"off": int(off.sum()), "backed": 0, "one survey": 0}
        diff = np.where(use, sea - B, np.nan); d = edt(~use); calm = np.where(use, soft(diff, 1.5), np.nan); at = bridge(calm, d)   # one noisy edge square doesn't set the depths beside it, and has less say itself
        t = np.clip((edt(use) - 1) / 3, 0, 1); diff = np.where(use, calm * (1 - t) + diff * t, np.nan)
    L = np.clip(gaussian_filter(np.abs(at), 8) / (.13 * 8), 19, 110)   # 150 to 880 m: the ramp adds about 20 in 100 at its steepest
    rim = np.minimum(np.minimum(np.arange(H), np.arange(H)[::-1])[:, None], np.minimum(np.arange(W), np.arange(W)[::-1])[None])
    X = B + np.where(use, np.nan_to_num(diff), at * (1 - ease(d / L))) * ease(rim / 19); w = np.where(use, 1, 1 - ease((d / L - .8) / .2)) * ease(rim / 19)
    v = w * X + (1 - w) * B
    with warnings.catch_warnings():   # soundings that were left out, far from the depth shown there: one of the two is wrong, unless another survey has the depth shown
        warnings.simplefilter("ignore", RuntimeWarning); near_, vb = soft(raw, 2), mid(v); same = (np.abs(T - vb) < AGREE * vb).any(0); far = lambda a, b: wrong(a, b) | wrong(b, a); grow = lambda m: np.kron(m, np.ones((Q, Q), bool))[:H, :W]
        at_odds = ~use & (big(np.isfinite(raw) & far(v, near_) & ~grow(same), 12) | grow(big(far(vb, np.nanmedian(T, 0)) & ~same, 2, np.ones((3, 3)))))
    moved = ~use & wrong(B, X)   # beside the sonar, lifted or lowered so far that it is neither the mosaic's depth nor the sonar's
    near = (d < 25) & (np.abs(at) > WRONG_M) & (np.abs(at) > WRONG_SHARE * np.maximum(B + at, 1)); inside = np.zeros((H, W), bool)
    for s, ww, n, e in listed: inside |= ((lat >= s) & (lat <= n))[:, None] & ((lon >= ww) & (lon <= e))[None]
    edge = use & (w < 1) & wrong(w * X + (1 - w) * B, sea)   # at the frame's own rim, where NOAA's wrong depths come back in
    doubt = big(closed(~use & (near | lone | inside | moved) | edge, 4) & (~use | edge), 120) | binary_dilation(closed(at_odds, 6), iterations=2) & ~use
    return X, w, use, doubt, {"off": int(off.sum()), "backed": int((off & back).sum()), "one survey": int((off & back & ~two).sum())}


MARGIN = 110   # squares (22 blocks) around a bank's frame, where its sonar fades into the mosaic: as wide as the widest ramp, so none of the sonar itself is bent
def margin(D, T, passes): m, k = MARGIN, MARGIN // Q; W2 = lambda a, v: np.pad(a, [(0, 0)] * (a.ndim - 2) + [(k, k)] * 2, constant_values=v); H, W = D.shape; D = np.pad(D, m, constant_values=np.nan); return D, fit(W2(T, np.nan), D.shape), fit(W2(passes, 0), D.shape)
def fit(a, shape): h, w = -(-shape[0] // Q), -(-shape[1] // Q); return a[..., :h, :w]   # (the blocks that cover a frame)
def wide(bank): x0, y0, W, H = grid(BANKS[bank][0]); return x0 - MARGIN, y0 - MARGIN, W + 2 * MARGIN, H + 2 * MARGIN
def wide_box(bank): x0, y0, W, H = wide(bank); la, lo = lonlat(x0, y0, W, H); return [round(float(v), 4) for v in (la[-1], lo[0], la[0], lo[-1])]


def noaa(bank):   # NOAA's mosaic in the bank's frame and its margin, meters down from low water, as the app has it
    x0, y0, W, H = wide(bank); f = work("noaa", f"{bank}-{x0}-{y0}-{W}-{H}.npy"); p = U.WORLD / NP; left, top = -U.WORLD / 2 + x0 * p, U.WORLD / 2 - y0 * p
    if not os.path.exists(f): np.save(f, U.noaa_grid((left, top - H * p, left + W * p, top), W, H))
    la, lo = lonlat(x0, y0, W, H); return -U.low_water(np.load(f), la[:, None] * np.ones(W), lo[None] * np.ones((H, 1)))


def listed_boxes(): return [p["box"] for p in PLACES["noaaWrong"]["places"]] if "noaaWrong" in PLACES else [p["box"] for p in PLACES["uncertain"]["places"]]


def build(bank):
    x0, y0, W, H = grid(BANKS[bank][0]); J = join(load(bank), W, H, say=print); D, T, passes = margin(J["D"], J["T"], J["passes"]); x0, y0, W, H = wide(bank); B = noaa(bank); la, lo = lonlat(x0, y0, W, H); X, w, use, doubt, n = finish(D, T, passes, B, la, lo, listed_boxes())
    for s, ww, no, e in OPEN.get(bank, ()): doubt |= ((la >= s) & (la <= no))[:, None] & ((lo >= ww) & (lo <= e))[None]
    share = (X - B)[use] / B[use]
    rec = {"files": len(J["files"]), "surveys": len(J["surveys"]), "years": [min(J["years"]), max(J["years"])], "sonar": round(float(use.mean()), 3), "uncertain": round(float(doubt.mean()), 4), "againstNOAA": round(float(np.median(share)), 4),
           "shallowestFt": round(float(X[use].min()) * 3.28084), "noaaShallowestFt": round(float(B.min()) * 3.28084), "blocks": n, "names": sorted(J["surveys"])}
    np.savez_compressed(work("bank", bank + ".npz"), X=X.astype(np.float32), w=w.astype(np.float32), use=use, doubt=doubt, B=B.astype(np.float32), D=D.astype(np.float32), x0=x0, y0=y0, rec=json.dumps(rec)); print(bank, {k: v for k, v in rec.items() if k != "names"}, flush=True); return rec


def boxes(m, cost=4000):
    """Rectangles (first row, first column, end row, end column) that hold every marked square, as few as can be without hiding much that is good (cost: the squares one more box is worth)."""
    def tight(m, o): r, c = np.where(m.any(1))[0], np.where(m.any(0))[0]; return (o[0] + r[0], o[1] + c[0], o[0] + r[-1] + 1, o[1] + c[-1] + 1)
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    def cut(m, o):
        if not m.any(): return 0, []
        b = tight(m, o); m = m[b[0] - o[0]:b[2] - o[0], b[1] - o[1]:b[3] - o[1]]; o = b[:2]; whole = (area(b) - m.sum() + cost, [b]); ways = []
        if m.sum() > .93 * area(b) or area(b) < cost: return whole
        for ax in (0, 1):
            for k in range(6, m.shape[ax] - 5, 6): p, q = (m[:k], m[k:]) if ax == 0 else (m[:, :k], m[:, k:]); ways.append((sum(area(tight(t, (0, 0))) for t in (p, q) if t.any()), ax, k))
        if not ways: return whole
        _, ax, k = min(ways); p, q = (m[:k], m[k:]) if ax == 0 else (m[:, :k], m[:, k:]); p, q = cut(p, o), cut(q, (o[0] + k, o[1]) if ax == 0 else (o[0], o[1] + k))
        return (p[0] + q[0], p[1] + q[1]) if p[0] + q[0] < whole[0] else whole
    l, n = label(m); out = [b for i in range(1, n + 1) for b in cut(l == i, (0, 0))[1]]; join2 = lambda a, b: (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
    while len(out) > 1:   # two that lie close become one
        v, i, j = min((area(join2(a, b)) - area(a) - area(b), i, j) for i, a in enumerate(out) for j, b in enumerate(out) if i < j)
        if v > cost: break
        out[i] = join2(out[i], out.pop(j))
    return out


def corners(z, b):   # a box of squares -> south, west, north, east, four decimals, rounded outward
    la = lambda y: float(np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * (y + int(z["y0"])) / NP))))); lo = lambda x: (x + int(z["x0"])) / NP * 360 - 180; down, up = lambda v: math.floor(v * 1e4) / 1e4, lambda v: math.ceil(v * 1e4) / 1e4
    return [down(la(b[2])), down(lo(b[1])), up(la(b[0])), up(lo(b[3]))]


def outside(m, z, listed):   # the marked squares that lie in none of the listed places
    m = m.copy(); la, lo = lonlat(int(z["x0"]), int(z["y0"]), *m.shape[::-1])
    for s, w, n, e in listed: m[np.ix_((la >= s) & (la <= n), (lo >= w) & (lo <= e))] = False
    return m


def shown(z): return z["w"].astype(float) * z["X"] + (1 - z["w"].astype(float)) * z["B"]   # the depths on the map


def places(banks):   # for pipeline/depth_places.json: what is left uncertain on each bank, and ("noaaWrong") where only our sonar has it right
    old = [p["box"] for p in PLACES["noaaWrong"]["places"] if not p.get("more")]
    for bank in banks:
        z = np.load(work("bank", bank + ".npz"))
        for what, m in (("uncertain", z["doubt"]), ("noaaWrong", outside(mistaken(z), z, old))):
            for b in sorted(boxes(m)) if m.any() else (): print(json.dumps({"list": what, "name": bank, "box": corners(z, b)}))


def mistaken(z): return big(wrong(z["B"].astype(float), shown(z)) & (z["w"] > 0), 12)   # (a dozen squares: about 800 square meters)


def coverage(z):
    """What the depths rest on, in squares of 16 zoom-14 pixels (one zoom-10 pixel, about 130 m): "s" the sonar itself, "b" between the sonar and NOAA's mosaic, "n" the mosaic alone.
    -> [first column, first row, columns, rows, the letters row by row, each with its run's length in front (base 36)]"""
    x0, y0 = int(z["x0"]), int(z["y0"]); H, W = z["use"].shape; c0, r0 = x0 >> 4, y0 >> 4; cols, rows = (x0 + W - 1 >> 4) - c0 + 1, (y0 + H - 1 >> 4) - r0 + 1; cell = ((np.arange(H) + y0 >> 4) - r0)[:, None] * cols + ((np.arange(W) + x0 >> 4) - c0)
    share = lambda m: np.bincount(cell.ravel(), m.ravel().astype(float), rows * cols) / 256; near = soft(z["D"].astype(float), 2) if "D" in z else shown(z); real, moved = share(z["use"] & (z["w"] >= 1) & (np.abs(shown(z) - near) < .05 * near)), share(np.abs(shown(z) - z["B"]) > .15)
    a = np.where(real > .9, "s", np.where((real > 0) | (moved > .1), "b", "n")); cut = np.flatnonzero(np.r_[True, a[1:] != a[:-1], True]); return [c0, r0, cols, rows, "".join(np.base_repr(int(q - p), 36).lower() + "." + a[p] for p, q in zip(cut[:-1], cut[1:]))]


def check(bank, most=5):
    """The bank built without a survey, against that survey (only its tide taken off): the share within 3% or 10 ft, for the most crowded surveys."""
    x0, y0, W, H = grid(BANKS[bank][0]); F = load(bank); J = join(F, W, H); size = {}
    for f in J["files"]: size[f["survey"]] = size.get(f["survey"], 0) + len(f["u"])
    kept = {(f["survey"], len(f["u"]), int(f["u"][0])) for f in J["files"]}; out = {}
    for s in sorted(size, key=size.get, reverse=True)[:most if len(size) > 1 else 0]:
        d = join([f for f in F if f["survey"] != s], W, H)["D"].ravel(); r = []
        for f in F:
            if f["survey"] == s and (s, len(f["u"]), int(f["u"][0])) in kept: m = f["a"] < 1.2; q = d[f["u"][m]]; ok = np.isfinite(q); r.append(np.stack([(f["z"][m] - q)[ok], q[ok]]))
        r = np.concatenate(r, 1)
        if r.shape[1] >= 500: out[s] = [int(r.shape[1]), round(float(np.median(r[0] / r[1])), 4), round(float(((np.abs(r[0]) < .03 * r[1]) | (np.abs(r[0]) < 3.05)).mean()), 3)]
    print(bank, out, flush=True); return out


# ---------- the tiles ----------
def decode(b):
    d = np.frombuffer(zlib.decompress(b[4:]), "<i2").reshape(258, 258).astype(np.int64).copy(); d[:, 0] = np.cumsum(d[:, 0]); return ((np.cumsum(d, 1) + 32768) % 65536 - 32768)
def encode(q):   # quarter-meters up from the sea, 258 x 258 -> the app's own format (usgs_depth.py)
    q = q.astype(np.int64); d = np.empty_like(q); d[:, 1:] = q[:, 1:] - q[:, :-1]; d[1:, 0] = q[1:, 0] - q[:-1, 0]; d[0, 0] = q[0, 0]; return b"SFD1" + zlib.compress(((d + 32768) % 65536 - 32768).astype("<i2").tobytes(), 9)
def before(z, x, y): r = subprocess.run(["git", "-C", ROOT, "show", f"{WAS}:web/tiles/usgs/{z}/{x}/{y}.bin"], capture_output=True); return decode(r.stdout) / 4 if r.returncode == 0 else None   # the close-up from before there was sonar


def pieces(P, z):
    """How much the sonar changes each pixel of zoom z (14 or less), summed over the squares in it, by absolute pixel: {(row, column): sum}, as arrays."""
    k = 14 - z; d = (P["w"] * (P["X"] - P["B"])); yy, xx = np.nonzero(P["w"] > 0); r, c = (yy + int(P["y0"])) >> k, (xx + int(P["x0"])) >> k; o = np.stack([r, c]); (r0, c0), (r1, c1) = o.min(1), o.max(1)
    g = np.zeros((r1 - r0 + 1, c1 - c0 + 1)); np.add.at(g, (r - r0, c - c0), d[yy, xx]); return r0, c0, g / 4 ** k


def lay(tile, r0, c0, g, x, y, how):   # one bank's grid onto a tile's 258 x 258 (one sample more on each side)
    ty, tx = y * 256 - 1, x * 256 - 1; a, b, c, d = max(ty, r0), min(ty + 258, r0 + g.shape[0]), max(tx, c0), min(tx + 258, c0 + g.shape[1])
    if a < b and c < d: s = (slice(a - ty, b - ty), slice(c - tx, d - tx)); tile[s] = how(tile[s], g[a - r0:b - r0, c - c0:d - c0])


def twice(a):   # each square into four, bilinear, as the app enlarges a tile
    H, W = a.shape; return map_coordinates(a, np.meshgrid((np.arange(2 * H) + .5) / 2 - .5, (np.arange(2 * W) + .5) / 2 - .5, indexing="ij"), order=1, mode="nearest")


def tiles():
    P = {b: dict(np.load(work("bank", b + ".npz"))) for b in BANKS}; ix = json.load(open(U.INDEX)); sq = {tuple(r[:2]): r for r in ix["tiles"]}; made = {}; n = size = 0
    for b, q in P.items():   # every uncertain square lies in a listed place, and so does every one where NOAA's mosaic is wrong
        left = outside(q["doubt"], q, [p["box"] for p in PLACES["uncertain"]["places"]]); assert not left.any(), f"{b}: {left.sum()} uncertain squares are in no listed place"
        left = outside(mistaken(q), q, [p["box"] for k in ("uncertain", "noaaWrong") for p in PLACES[k]["places"]]); assert not left.any(), f"{b}: NOAA's mosaic is wrong at {left.sum()} squares in no listed place"
    def write(z, x, y, elev):
        nonlocal n, size
        assert np.isfinite(elev).all(), (z, x, y); b = encode(np.round(np.minimum(elev, 2) * 4)); f = os.path.join(U.OUT, str(z), str(x), f"{y}.bin"); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "wb").write(b); n += 1; size += len(b)
    for z in range(9, 15):
        parts = [pieces(p, z) for p in P.values()]; want = sorted({(x, y) for r0, c0, g in parts for y in range((r0 - 1) // 256, (r0 + g.shape[0]) // 256 + 1) for x in range((c0 - 1) // 256, (c0 + g.shape[1]) // 256 + 1)
                                                              if any(np.abs(t).max() > .1 for t in [np.zeros((258, 258))] if lay(t, r0, c0, g, x, y, lambda a, b: b) is None)})
        made[str(z)] = [list(c) for c in want]
        for x, y in want:
            base = before(z, x, y) if z == 14 and (x, y) in sq else None; w = U.WORLD / 2 ** z; p = w / 256; f = work("noaa", f"t-{z}-{x}-{y}.npy")
            if base is None:
                if not os.path.exists(f): left, top = -U.WORLD / 2 + x * w - p, U.WORLD / 2 - y * w + p; np.save(f, U.noaa_grid((left, top - 258 * p, left + 258 * p, top), 258, 258)); time.sleep(1)
                m = 256 * 2 ** z; la = np.degrees(np.arctan(np.sinh(math.pi * (1 - 2 * (np.arange(258) + y * 256 - .5) / m)))); lo = (np.arange(258) + x * 256 - .5) / m * 360 - 180
                base = U.low_water(np.load(f), la[:, None] * np.ones(258), lo[None] * np.ones((258, 1)))
            e = base.copy()
            if z == 14:
                for q in P.values(): lay(e, int(q["y0"]), int(q["x0"]), np.stack([q["X"], q["w"]], 2), x, y, lambda a, b: a * (1 - b[..., 1]) - b[..., 0] * b[..., 1])
            else:
                for r0, c0, g in parts: lay(e, r0, c0, g, x, y, lambda a, b: a - b)
            write(z, x, y, e)
            if z == 14 and (x, y) in sq:   # the four closer squares hold the USGS 1 m model: the sonar goes over it
                for i in range(4):
                    if not sq[(x, y)][2] >> i & 1: continue
                    x5, y5 = 2 * x + (i & 1), 2 * y + (i >> 1); e = before(15, x5, y5)
                    for q in P.values(): lay(e, 2 * int(q["y0"]), 2 * int(q["x0"]), q["two"] if "two" in q else q.setdefault("two", np.stack([twice(q["X"]), twice(q["w"])], 2)), x5, y5, lambda a, b: a * (1 - b[..., 1]) - b[..., 0] * b[..., 1])
                    write(15, x5, y5, e)
                sq[(x, y)][4:] = [REV]
    ix["sonar"] = {"src": "Research-ship sonar from NOAA NCEI's Multibeam Bathymetry Database (doi:10.7289/V56T0JNC), cleaned and joined with NOAA's depth mosaic by Saltwater Dashboard. Not NOAA's own product.",
                   "banks": [[b, *wide_box(b), *json.loads(str(P[b]["rec"]))["years"]] for b in BANKS], "v": REV, "where": [coverage(P[b]) for b in BANKS], "tiles": made}
    json.dump(ix, open(U.INDEX + ".tmp", "w"), separators=(",", ":")); os.replace(U.INDEX + ".tmp", U.INDEX); print(f"{n} tiles, {size / 1e6:.1f} MB", {k: len(v) for k, v in made.items()}, flush=True)


if __name__ == "__main__":
    what, names = (sys.argv + [""])[1], sys.argv[2:] or list(BANKS)
    if what == "tiles": tiles()
    elif what == "places": places(names)
    elif what in ("read", "build", "check"): [{"read": read, "build": build, "check": check}[what](b) for b in names]
    else: sys.exit(__doc__)
