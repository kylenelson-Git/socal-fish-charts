"""Publish gate: sanity-checks the data files before the app is published.

A file that fails is swapped for the copy already on the live site (if that copy passes), so people keep the last
good data instead of seeing junk. Live readings (currents, buoys) that fail with no good copy are left out, and the
app hides those boxes. Every problem shows as a warning on the GitHub Actions run.

Usage:  python3 check.py            # check ../web/data, restore from the live site if needed
        python3 check.py --dry      # check only
"""
import base64, datetime as dt, json, math, os, re, sys, urllib.request
import time

DATA = "../web/data"
NOW = dt.datetime.now(dt.timezone.utc)


def hours_old(stamp):
    t = dt.datetime.strptime(stamp[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
    return (NOW - t).total_seconds() / 3600


def raw(s, prefix):
    if not isinstance(s, str) or not s.startswith(prefix): raise ValueError(f"not {prefix} data")
    return base64.b64decode(s[len(prefix):])


def grid_f(t, g, lat, lon, f0=55, step=0.1):
    """°F at a point of the published grid, read the way the app reads it: four nearest cells, blanks left out. (t8: 55 + 0.1v; t15: 50 + 0.15v)"""
    x, y = (lon - g["lon0"]) / g["res"], (lat - g["lat0"]) / g["res"]
    if not (0 <= x <= g["nx"] - 1 and 0 <= y <= g["ny"] - 1): return None
    i, j = int(x), int(y); fx, fy = x - i, y - j; i1, j1 = min(i + 1, g["nx"] - 1), min(j + 1, g["ny"] - 1); s = w = 0.0
    for ii, jj, ww in ((i, j, (1 - fx) * (1 - fy)), (i1, j, fx * (1 - fy)), (i, j1, (1 - fx) * fy), (i1, j1, fx * fy)):
        v = t[jj * g["nx"] + ii]
        if v != 255 and ww > 0: s += (f0 + step * v) * ww; w += ww
    return s / w if w > 0.35 else None


def chart_day(d):
    """(built without the sharp map, the newest satellite day the chart was built from): the sharp map's, or, in a build without it
    (SFC_BLEND_FALLBACK), the blend's. A chart with neither has no day, and never passes."""
    blend = d["stats"].get("src") == "blend" and not d["sdays"]
    return blend, d["sdays"][-1] if d["sdays"] else d["stats"].get("blendDay") if blend else None


def check_app(d, live=False):
    bad = [f"missing {k}" for k in ("built", "grid", "temp", "range", "buoys", "stats", "headline", "sdays", "days", "land") if k not in d]
    if bad: return bad
    g = d["grid"]; t = raw(d["temp"], "t8:"); n = g["nx"] * g["ny"]
    if len(t) != n: return [f"temperature grid is {len(t)} cells, expected {n}"]
    have = [v for v in t if v != 255]
    if len(have) < 0.5 * n: bad.append(f"temperatures cover only {len(have) / n:.0%} of the grid")
    elif sum(v in (0, 254) for v in have) > 0.2 * len(have): bad.append("over 20% of temperatures sit at the scale's ends (55°F or 80.4°F)")
    lo, hi = d["range"]
    if not (45 <= lo < hi <= 90): bad.append(f"temperature range {lo}–{hi}°F is impossible here")
    used = sum(1 for b in d["buoys"] if b.get("used"))
    if used < 3: bad.append(f"only {used} buoys tuned the map")
    if not (0 < d["stats"].get("loo", 99) <= 1.5): bad.append(   # v0.18.4: was 3.0, which let a buoy stuck 8 °F high through (typical is about 0.5)
        f"accuracy check failed: {d['stats'].get('loo')}°F typical miss at buoys")
    # v0.18.4: the published grid itself against its buoys. The check above trusts the model's own number; this one reads the file the way
    # the app does, so a grid packed, shifted or flipped wrong on its way into the file is caught before anyone sees it.
    read = (t, 55, 0.1)
    if "temp15" in d:   # the wider scale the app reads when it's there: it must be the same map as "temp" wherever "temp" isn't pinned at its ends
        try: t15 = raw(d["temp15"], "t15:")
        except ValueError: t15 = b""
        if len(t15) != n: bad.append(f"temp15 is {len(t15)} cells, expected {n}")
        else:
            if sum((a == 255) != (b == 255) for a, b in zip(t, t15)): bad.append("temp15 and temp have water in different places")
            off = sum(1 for a, b in zip(t, t15) if a not in (0, 254, 255) and b != 255 and abs((50 + 0.15 * b) - (55 + 0.1 * a)) > 0.15)
            if off: bad.append(f"temp15 and temp disagree at {off} cells")
            read = (t15, 50, 0.15)
    # Against each buoy's 24-hour average (f24), which is what the map is tuned to. A buoy's latest reading can sit 2 to 3 °F off that on a calm
    # sunny afternoon, which is the water, not a fault in the file (Dec 9: San Nicolas Island read 2.8 °F over the map and stopped a deploy).
    b24 = lambda b: b["f24"] if isinstance(b.get("f24"), (int, float)) else b.get("f")
    miss = [(abs(m - b24(b)), b["id"]) for b in d["buoys"] if b.get("used") and isinstance(b24(b), (int, float)) for m in [grid_f(read[0], g, b["lat"], b["lon"], read[1], read[2])] if m is not None]
    if len(miss) < 3: bad.append(f"only {len(miss)} of the buoys sit on the published map")
    elif sum(x for x, _ in miss) / len(miss) > 1.0: bad.append(f"published map misses its buoys by {sum(x for x, _ in miss) / len(miss):.1f}°F on average (limit 1.0); worst is {max(miss)[1]} at {max(miss)[0]:.1f}°F")
    # The newest satellite day, 7 days old at most for a new chart. The live site's own has no age limit (plans/old-chart.md): it is on the site
    # whether or not this run publishes, and refusing it stopped the buoys, wind and everything else too. The app says its age.
    blend, newest = chart_day(d)
    if not isinstance(newest, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", newest): bad.append("no satellite day")
    elif hours_old(newest + "T12:00") > 24 * 7 and not live: bad.append(f"newest {'blend' if blend else 'satellite'} day is {newest}")
    if blend and (d["stats"].get("fromSharp") or d.get("brk")): bad.append("a chart without the sharp map claims a sharp day or breaks")
    if not live and hours_old(d["built"]) > 6: bad.append(f"built {d['built']}, too old for a fresh build")
    return bad


def plain_reuse(grid):
    # keptNewer means the producer verified this hour against fresh rows.
    # A gate fallback has no such evidence.
    return {**{k: v for k, v in grid.items() if k not in ("keptNewer", "freshEnd")}, "reused": True}


def reuse_currents(current, previous):
    """The whole-file safety net must not bring a possibly withdrawn hour back either."""
    latest = {}
    if isinstance(current, dict) and isinstance(current.get("grids"), list):
        for g in current["grids"]:
            try:
                if not g.get("model") and not g.get("reused") and valid_radar(g):
                    latest[g["name"]] = g["nowEnd"]
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                continue  # an unreadable new grid says nothing about the live copy
    grids = [plain_reuse(g) for g in previous["grids"]
             if g["name"] not in latest or g["nowEnd"] <= latest[g["name"]]]
    candidate = dict(previous, grids=grids)
    return None if check_currents(candidate) else candidate


def recover_radar(current, previous):
    """Isolate an age failure on just one radar feed. Preserve the original hours."""
    if not current or current_data_errors(current):
        return None
    grids = current["grids"]
    radar = [g for g in grids if not g.get("model")]
    if len(radar) != 2 or {g["name"] for g in radar} != {"2 km", "6 km"}:
        return None
    late = [g for g in radar if expired(g)]
    if len(late) != 1:
        return None
    stale = late[0]
    # Try the last good grid without reviving a newer hour the producer may have
    # withdrawn. Check the combined cell count, just like an ordinary publication.
    try:
        matches = [g for g in previous["grids"] if g["name"] == stale["name"]]
        if (len(matches) == 1 and matches[0].get("model", False) is False
                and type(matches[0].get("reused", False)) is bool
                and hours_old(matches[0]["nowEnd"]) >= hours_old(stale["nowEnd"])):
            candidate = dict(current, grids=[plain_reuse(matches[0]) if g is stale else g for g in grids])
            if not check_currents(candidate):
                return candidate
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        pass  # no usable previous grid
    candidate = dict(current, grids=[g for g in grids if g is not stale])
    return None if check_currents(candidate) else candidate


def expired(g, live=False):
    # A producer's keptNewer decision uses a 12 h limit (currents.keep_newer).
    # If it crosses that line before publication it may only return as a plain reuse.
    reused = g.get("reused") and not g.get("keptNewer")
    return hours_old(g["nowEnd"]) > (48 if live or reused else 12)


def check_currents(d, live=False):
    bad = current_data_errors(d)
    for g in d.get("grids") or []:
        if expired(g, live): bad.append(f"{g['name']} newest hour is {g['nowEnd']}")
    return bad


# The two public radar crops are fixed. An isolated age failure must never let
# an invalid companion, old fallback or duplicate masquerade as a usable grid.
RADAR_CROPS = {"2 km": (80, 68, 32.40760, -118.69979, .0179786682, .0208206177),
               "6 km": (78, 79, 30.30394, -120.615395, .0539398193, .0624618530)}


def grid_hour(stamp):
    hour = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:00Z").replace(tzinfo=dt.timezone.utc)
    if hour.strftime("%Y-%m-%dT%H:00Z") != stamp:
        raise ValueError("invalid grid timestamp")
    return hour


def valid_radar(g):
    nx, ny, lat, lon, dy, dx = RADAR_CROPS[g["name"]]
    if type(g["nx"]) is not int or type(g["ny"]) is not int or (g["nx"], g["ny"]) != (nx, ny) or g.get("depthFt", 0) != 0:
        return False
    for axis, n, first, step in (("lat", ny, lat, dy), ("lon", nx, lon, dx)):
        if not abs(g[axis + "0"] - first) + (n - 1) * abs(g["d" + axis] - step) < .0005:
            return False
    hours = g["nowHours"]
    if type(hours) is not int or not 1 <= hours <= 3:
        return False
    end = grid_hour(g["nowEnd"])
    if end > NOW:
        return False
    # The oldest v1 archives omitted nowStart. Check it whenever supplied.
    if "nowStart" in g and g["nowStart"] != (end - dt.timedelta(hours=hours - 1)).strftime("%Y-%m-%dT%H:00Z"):
        return False
    if g.get("keptNewer"):
        if not g.get("reused") or grid_hour(g["freshEnd"]) >= end:
            return False
    elif "freshEnd" in g:
        return False
    # Both averages end at the newest covered hour. The daily average may
    # include gaps, but currents.py masks it when there is too little data.
    span = (end - grid_hour(g["dayStart"])).total_seconds() / 3600
    if g["dayEnd"] != g["nowEnd"] or type(g["dayHours"]) is not int or not hours <= g["dayHours"] <= min(25, span + 1):
        return False
    if g["cellsDay"] and (g["dayHours"] < 12 or span < 18 or g["cellsDay"] < 4):
        return False
    for prefix, count in (("n", "cellsNow"), ("d", "cellsDay")):
        pair = [g[prefix + k] for k in ("u", "v")]
        if not all(isinstance(s, str) and s.startswith("i8:") for s in pair):
            return False
        u, v = [base64.b64decode(s[3:], validate=True) for s in pair]
        if len(u) != nx * ny or len(v) != nx * ny or any((a == 128) != (b == 128) for a, b in zip(u, v)):
            return False
        if type(g[count]) is not int or g[count] != len(u) - u.count(128):
            return False
        if any(math.hypot(a, b) > 127 for a, b in zip(memoryview(u).cast("b"), memoryview(v).cast("b")) if a != -128):
            return False
    return True


def current_data_errors(d):
    bad = []
    if not d.get("grids"): return ["no grids"]
    seen = set()
    for g in d["grids"]:
        if any(type(g.get(k, False)) is not bool for k in ("model", "reused", "held", "keptNewer")):
            return ["invalid grid flags"]
        name = g["name"]
        if name in seen:
            return ["duplicate grid"]
        seen.add(name)
        if not g.get("model"):
            if name not in RADAR_CROPS or not valid_radar(g):
                return ["invalid surface radar"]
            continue  # valid_radar already checked the packed vectors
        if name in RADAR_CROPS or g.get("keptNewer") or "freshEnd" in g or grid_hour(g["nowEnd"]) > NOW:
            return ["invalid model grid"]
        n = g["nx"] * g["ny"]
        for k in ("nu", "nv", "du", "dv"):
            if len(raw(g[k], "i8:")) != n: bad.append(f"{g['name']} {k} has the wrong size")
        sp = [math.hypot(u if u < 128 else u - 256, v if v < 128 else v - 256) for u, v in zip(raw(g["nu"], "i8:"), raw(g["nv"], "i8:")) if u != 128 and v != 128]
        if sp and max(sp) > 127: bad.append(f"{g['name']}: impossible speed")
    if sum(g.get("cellsNow", 0) for g in d["grids"] if not g.get("model")) < 50: bad.append("fewer than 50 radar cells")
    for g in d["grids"]:
        if g.get("depthFt"):   # model currents below the surface (model_depth.py): whole map, so no "west" line
            if not (g.get("cellsNow", 0) > 1000 and g.get("cellsDay", 0) > 1000): bad.append(f"{g['name']} grid looks wrong")
        elif g.get("model") and not (g.get("west", 0) < -118 and g.get("cellsNow", 0) > 500): bad.append("model grid looks wrong")
    return bad


LIM = {"waveFt": (0.1, 40), "waveS": (2, 28), "windKn": (0, 78), "gustKn": (0, 97), "waterF": (44, 90), "airF": (23, 113)}


def check_now(d, live=False):
    st = d.get("stations") or []
    bad = [] if len(st) >= 5 else [f"only {len(st)} stations"]
    for s in st:
        for k, (lo, hi) in LIM.items():
            if s.get(k) is not None and not lo <= s[k] <= hi: bad.append(f"{s.get('name')} {k}={s[k]}")
    if hours_old(d["built"]) > (12 if live else 3): bad.append(f"built {d['built']}")
    return bad


WIND_CHARS = "".join(chr(c) for c in range(35, 127) if c != 92)


def check_wind(d, live=False):
    live = live or bool(d.get("kept"))   # a last good copy (wind.py's or restore_wind's) is held to the live copy's limits, like currents' kept grids
    n, T = d["nx"] * d["ny"], len(d["t"]); bad = [] if T >= 9 else [f"only {T} forecast times"]
    for k in "sgdwrx":
        if len(d.get(k) or []) != T or any(len(f) != n for f in d[k]): bad.append(f"{k} is the wrong size")
    if bad: return bad
    have = sum(c != "!" for c in d["s"][0]) / n
    if have < .6: bad.append(f"wind at only {have:.0%} of the grid")
    top = max((WIND_CHARS.index(c) for f in d["s"] for c in f if c != "!"), default=0)
    if top > 80: bad.append(f"{top} kn sustained somewhere")
    seas = max((WIND_CHARS.index(c) for f in d["w"] for c in f if c != "!"), default=0) / 2
    if seas > 40: bad.append(f"{seas:.0f} ft seas somewhere")
    end = dt.datetime.fromisoformat(d["t"][-1])
    if end < dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=24 if live else 36): bad.append(f"forecast ends {d['t'][-1]}")
    if hours_old(d["built"]) > 30: bad.append(f"built {d['built']}")   # (a run that couldn't reach the NWS ships its kept copy: fine while it reaches ahead)
    f = d.get("far")
    if f:   # Baja (v0.16): its own grid and frame times
        fn, fT = f["nx"] * f["ny"], len(f.get("t") or [])
        if fT < 9 or any(len(f.get(k) or []) != fT or any(len(x) != fn for x in f[k]) for k in "sgdw"): bad.append("the Baja grid is the wrong size")
        elif max((WIND_CHARS.index(c) for x in f["s"] for c in x if c != "!"), default=0) > 90: bad.append("Baja wind out of range")
    return bad


def check_bait(d, live=False):
    b = d.get("barges") or []
    bad = [] if b else ["no barges"]
    for x in b:
        if not (32 < x.get("lat", 0) < 34 and -118.5 < x.get("lon", 0) < -117): bad.append(f"{x.get('name')} position")
        if not isinstance(x.get("bait"), list) or len(x["bait"]) > 6 or any(len(s) > 60 for s in x["bait"]): bad.append(f"{x.get('name')} bait list")
    if hours_old(d["built"]) > (24 * 7 if live else 3): bad.append(f"built {d['built']}")
    return bad


LANDINGS_MAX = 250_000   # bytes, landings.json as published (Dec 11, 2026: 9.7 KB for 3 days)


def check_landings(d, live=False):
    bad, t = [], d.get("trips") or []
    off, held = d.get("paused") is True, d.get("held") is True   # held: on again after a pause and no site has answered yet (landings.py)
    if not t and not off and not held: bad.append("no trips")   # (paused with no last copy to carry: an empty file that says so)
    if len(t) > 1500: bad.append(f"{len(t)} trips")
    size = len(json.dumps(d, separators=(",", ":")))   # v0.36: 7 report days a site (was 3); a busy summer week is well under this
    if size > LANDINGS_MAX: bad.append(f"{size} bytes (the limit is {LANDINGS_MAX})")
    for p in d.get("ports") or []:
        if not (32 < p.get("lat", 0) < 35 and -120.5 < p.get("lon", 0) < -117): bad.append(f"{p.get('n')} position")
    for l in d.get("landings") or []:   # links only back to the two source sites
        if l.get("url") and not re.match(r"https://www\.(sandiegofishreports|socalfishreports)\.com/landings/[^\s\"'<>]+$", l["url"]): bad.append(f"{l.get('n')} link")
    for x in t[:1500]:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(x.get("d"))) or not (0 <= x.get("a", -1) <= 600): bad.append(f"trip {x.get('b')}"); break
        if any(not (isinstance(f, list) and len(f) >= 3 and isinstance(f[0], str) and len(f[0]) <= 40 and 0 <= f[1] <= 20000 and 0 <= f[2] <= 20000)
               for f in x.get("f", [])): bad.append(f"fish on {x.get('b')}"); break
    if off or (held and live): return bad   # the fish counts switch is off (landings.py), or was: the last counts, kept as they were, however old
    newest = max((x.get("d", "") for x in t), default="")
    if newest and not held and dt.date.fromisoformat(newest) < dt.date.today() - dt.timedelta(days=21 if live else 10): bad.append(f"newest count {newest}")
    srcs = d.get("srcs") or []; rare = held or (srcs and all(x.get("stale") for x in srcs))   # both sites refuse: asked once a day at the least (landings.py), and the file waits with them
    if hours_old(d["built"]) > (24 * 7 if live else 26 if rare else 3): bad.append(f"built {d['built']}")
    return bad


def resumed(new, old):
    """The live copy of the fish counts to fall back on. When the counts are on again (landings.py's new file isn't marked paused) and that
    copy still says paused, it goes out as "held": the same counts and dates, never "paused" again."""
    try: d = json.loads(old)
    except (TypeError, ValueError): return old
    if not isinstance(new, dict) or new.get("paused") is True or not isinstance(d, dict) or d.pop("paused", None) is not True: return old
    return json.dumps({**d, "held": True}, separators=(",", ":")).encode()


def live_copy(name):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, rname = repo.split("/", 1)
    for attempt in range(3):   # v0.18.4: one blip no longer means "no good copy"
        try:
            with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{rname}/data/{name}", timeout=60) as r: return r.read()
        except Exception:  # noqa: BLE001
            if attempt < 2: time.sleep(5 * (attempt + 1))
    return None


def warn(msg): print(f"::warning::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"WARNING: {msg}")


WIND_LAST = "in/wind_last.json"   # wind.py's last good file, kept from run to run in the actions cache


def restore_wind(path):
    """The safety net for the wind forecast (Dec 13, 2026: wind.py was stopped from outside and the site went out without
    wind.json). The newest copy that passes the live copy's checks, of the cache copy (in/wind_last.json) and the live site's,
    is put in place, marked kept (the app's heads-up line then says so). (source, built), or None when neither is good."""
    best = None
    for src, get in (("cache copy", lambda: open(WIND_LAST, "rb").read()), ("live site", lambda: live_copy("wind.json"))):
        try:
            d = json.loads(get())
            if not check_wind(d, live=True) and (best is None or d["built"] > best[1]["built"]): best = (src, d)
        except Exception: continue  # noqa: BLE001
    if not best: return None
    src, d = best; d["kept"] = src
    json.dump(d, open(path, "w"), separators=(",", ":"))
    return src, d["built"]


def wind_reads(w, n, decode):
    """The forecast's wind part as the phone reads it: eight numbers a place, none blank, each place in a group that has winds, 73 hours of four real numbers a group."""
    import math
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    try:
        G, grp, W, gq = decode(w["g"]), decode(w["grp"]), w["w"], w.get("gq", .01)
        return (len(G) == n * 8 and 128 not in G and len(grp) == n and all(x <= min(len(W), 127) for x in grp) and num(gq) and 0 < gq <= 1
                and all(len(a) == 73 and all(len(r) == 4 and all(num(x) for x in r) for r in a) for a in W))
    except Exception: return False  # noqa: BLE001


def check_curfc(d, live=False, *, missing=False):
    """The current forecast: the pieces per radar cell, and its own two-week score. Too old to use is a failure for a new build
    and for the live copy alike (the app stops using a forecast 72 hours past its start)."""
    import base64, time
    # validate: Python skips a character outside the alphabet; the phone's atob() refuses the whole text (review, Dec 27, 2026)
    decode = lambda x: base64.b64decode(x, validate=True)
    p = []
    if d.get("v") != 1 or d.get("hours") != 72 or len(d.get("per") or []) != 5: p.append("not the format the app reads")
    age = time.time() / 3600 - (d.get("t0h") or 0)
    # A killed forecast job never reaches forecast_currents.keep_live. Use its
    # 40-hour cutoff only for that missing file, not for a failed validation.
    limit = 40 if missing else (48 if live else 20)
    if not -2 <= age <= limit: p.append(f"its newest radar hour is {age:.0f} hours old")
    grids = d.get("grids") or []
    if not grids or sum(g.get("cells", 0) for g in grids) < 300: p.append("too few cells with a forecast")
    for g in grids:
        n = g.get("nx", 0) * g.get("ny", 0)   # (from here on, what the phone's setFc would drop the whole grid for)
        try: P = decode(g["p"])
        except Exception: P = b""  # noqa: BLE001
        wet = [P[i:i + 26] for i in range(0, len(P), 26) if P[i] != 128]
        if len(P) != n * 26: p.append(f"{g.get('name')}: the cell data is the wrong size")
        elif any(128 in c for c in wet) or len(wet) != g.get("cells", len(wet)): p.append(f"{g.get('name')}: the cell data has places half filled or miscounted")
        if "ago" in g:   # hours each place had been silent at the start: the app carries the current to the hour it is only where it can read them
            try: ago = decode(g["ago"])
            except Exception: ago = b""  # noqa: BLE001
            if len(ago) != g.get("nx", 0) * g.get("ny", 0) or any(x > 127 for x in ago): p.append(f"{g.get('name')}: the hours each place had been silent can't be read")
        w = g.get("wind")
        if w and not wind_reads(w, n, decode): p.append("the wind part is the wrong size or can't be read")
    sc = (d.get("score") or {}).get("near") or {}
    if not all(str(L) in sc and 50 <= sc[str(L)].get("dir", 0) <= 100 for L in (6, 12, 24)): p.append("no two-week score near shore")
    elif sc["12"]["dir"] < 70: p.append(f"it called the way the water runs right only {sc['12']['dir']}% of the time 12 hours out: not good enough to show")
    return p


def check_pastcur(d, live=False):
    """The last days of measured currents (past_currents.py): whole maps, hours in order and inside the window, some water with a reading."""
    import time
    if d.get("v") != 1 or not isinstance(d.get("grids"), list) or not d["grids"]: return ["not the format the app reads"]
    p, now = [], time.time() / 3600; age = now - (d.get("newest") or 0)
    if not -2 <= age <= (48 if live else 20): p.append(f"its newest radar hour is {age:.0f} hours old")
    for g in d["grids"]:
        n, hs = g.get("nx", 0) * g.get("ny", 0), g.get("h") or []
        if g.get("name") not in ("2 km", "6 km") or n < 100 or not hs or len(hs) != len(g.get("u") or []) or len(hs) != len(g.get("v") or []): p.append(f"{g.get('name')}: maps and hours don't match"); continue
        if any(not isinstance(h, int) for h in hs) or any(b <= a for a, b in zip(hs, hs[1:])): p.append(f"{g['name']}: hours out of order"); continue
        if hs[-1] > min(now, d.get("newest") or 0) or hs[0] < now - 24 * 6 - (48 if live else 4): p.append(f"{g['name']}: hours outside the days it covers"); continue
        try: maps = [(raw(a, "i8:"), raw(b, "i8:")) for a, b in zip(g["u"], g["v"])]
        except Exception: maps = [(b"", b"")]  # noqa: BLE001
        if any(len(a) != n or len(b) != n for a, b in maps): p.append(f"{g['name']}: a map is the wrong size"); continue
        if any(sum(x != 128 for x in a) < 4 or [x == 128 for x in a] != [x == 128 for x in b] for a, b in maps): p.append(f"{g['name']}: a map is blank or half missing")
    return p


def check_daypass(d, live=False, now=None, *, baja=False):
    """One satellite pass (day_pass.py). None is fine ("pass": null). One that is there must be whole, over the chart, under 24 hours old,
    checked against its buoys, and hold about as much water as it says."""
    if d.get("v") != 1 or "pass" not in d: return ["not the format the app reads"]
    x = d["pass"]
    if x is None: return []
    from zoneinfo import ZoneInfo
    p, now, g, b = [], now or dt.datetime.now(dt.timezone.utc), x["grid"], x["buoys"]
    t = dt.datetime.strptime(x["t"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc); age = (now - t).total_seconds() / 3600
    if not 0 <= age < 24: p.append(f"the pass is {age:.1f} hours old")
    if x["day"] != t.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat(): p.append("its day isn't its time's")
    if baja:
        if d.get("region") != "baja": p.append("the pass isn't marked for Baja")
        if [g["nx"], g["ny"], g["res"], g["lat0"], g["lon0"]] != [497, 504, 0.02, 21.89, -118.81]:
            p.append("the map isn't over Baja")
    elif [g["nx"], g["ny"], g["res"], round(g["lat0"], 2), round(g["lon0"], 2)] != [242, 212, 0.02, 30.29, -120.61]: p.append("the map isn't over the chart")
    # The shared decoder skips stray characters. Pass files must match the writer exactly.
    cells = raw(x["t16"], "t16:")
    if x["t16"] != "t16:" + base64.b64encode(cells).decode("ascii"):
        p.append("the pass readings are not valid base64")
    v = [45 + 0.16 * c for c in cells if c != 255]
    if len(cells) != g["nx"] * g["ny"]: p.append("the map is the wrong size")
    if not 20 <= x["seen"] <= 100 or not 0.5 <= len(v) / (g["nx"] * g["ny"] * 0.7 * x["seen"] / 100) <= 2: p.append(f"it says it saw {x['seen']}% of the water and holds {len(v)} readings")
    if v and not (45.9 <= min(v) and max(v) <= 82.1): p.append(f"temperatures of {min(v):.1f} to {max(v):.1f} F")
    if (baja and not live and type(b.get("n")) is int
            and b == {"n": 0, "mid": None, "check": "main-only"}):
        from day_pass import matched_baja
        if not matched_baja(d):
            p.append("no matching main chart decision")
    elif ("check" in b or type(b.get("n")) is not int or b["n"] < 3
          or type(b.get("mid")) not in (int, float) or not -2 <= b["mid"] <= 2):
        p.append("invalid buoy check")
    return p


def check_baja_daypass(d, live=False):
    return check_daypass(d, live, baja=True)


def check_baja(d, live=False):
    """Baja to Cabo (baja.py): NASA's satellite temperatures ("t") and the Navy model's drift ("c"). Either part may be missing
    (the app shows what's there), but what's there must be whole, in a range Baja's water can have, and young enough."""
    import array
    if d.get("v") != 1 or not isinstance(d.get("box"), list): return ["not the format the app reads"]
    t, c, p = d.get("t"), d.get("c"), []
    if not t and not c: return ["neither temperatures nor currents"]
    if t:
        try: v = raw(t["temp"], "t15:")
        except Exception: v = b""  # noqa: BLE001
        n = t.get("nx", 0) * t.get("ny", 0)
        if len(v) != n or n < 10000: p.append("the temperature grid is the wrong size")
        else:
            F = sorted(50 + .15 * x for x in v if x != 255)
            if len(F) < .3 * n: p.append(f"only {len(F)} of {n} cells have a temperature")
            else:
                lo, hi = F[len(F) // 100], F[-1 - len(F) // 100]
                if not (50 <= lo and hi <= 92 and hi - lo >= 1): p.append(f"temperatures of {lo:.1f} to {hi:.1f} F don't look like Baja's")
        try: age = (NOW - dt.datetime.fromisoformat(t["day"] + "T12:00:00+00:00")).total_seconds() / 3600
        except Exception: age = 1e9  # noqa: BLE001
        if age > (96 if live else 72): p.append(f"the satellite map is from {t.get('day')}, too old")
        if not isinstance(t.get("land"), list) or len(t["land"]) < 20: p.append("no coastline")
    if c:
        try: u, v = array.array("b", raw(c["u"], "i8:")), array.array("b", raw(c["v"], "i8:"))
        except Exception: u = v = array.array("b")  # noqa: BLE001
        k = c.get("nx", 0) * c.get("ny", 0)
        if c.get("n", 0) < 5 or len(u) != k * c["n"] or len(v) != len(u): p.append("the current frames are the wrong size")
        else:
            sp = sorted((a * a + b * b) ** .5 for a, b in zip(u[:k], v[:k]) if a != -128 and b != -128)
            if len(sp) < .3 * k: p.append(f"only {len(sp)} of {k} cells have a current")
            elif sp[len(sp) // 2] > 100: p.append(f"a typical current of {sp[len(sp) // 2]} cm/s is too strong to be real")
        age = NOW.timestamp() / 3600 - c.get("h0", 0)
        if not -6 <= age <= (60 if live else 30): p.append(f"the model's first frame is {age:.0f} hours old")
    return p


def check_storms(d, live=False):
    """Active hurricanes (storms.py). An empty list is fine; a warning too old to trust is not (the app would show it)."""
    if d.get("v") != 1 or not isinstance(d.get("storms"), list): return ["not the format the app reads"]
    p = []
    if hours_old(d.get("built") or "2000-01-01T00:00") > (12 if live else 3): p.append("too old to show")
    for x in d["storms"]:
        if not (-60 <= x.get("lat", 99) <= 60 and -180 <= x.get("lon", 999) <= 180): p.append(f"{x.get('name')}: no position")
        if any(not (-60 <= q.get("lat", 99) <= 60 and -180 <= q.get("lon", 999) <= 180) for q in x.get("track") or []): p.append(f"{x.get('name')}: a track point off the globe")
    return p


def check_tides(d, live=False, now=None):
    """The highs and lows (tides.py): every table whole, and still reaching past today."""
    import tides
    if d.get("v") != 1 or not isinstance(d.get("st"), dict) or not d["st"]: return ["not the format the app reads"]
    p, soon = [] if tides.when(d.get("built")) else ["doesn't say when it was made"], tides.minutes((now or dt.datetime.now(dt.timezone.utc)) + dt.timedelta(days=1))
    for s, x in d["st"].items():
        try: tides.events(x)
        except Exception as e: p.append(f"{s}: {e}"); continue  # noqa: BLE001
        if x[1] < soon: p.append(f"{s}: ran out")
    return p


def history_with_live_chart(refused=False):
    """The past-day maps (history.json) belong to the chart they were built with. When the live site's app.json goes out again (the
    build failed, or the gate refused its chart), so does the live site's history.json. One that can't be had, can't be read or is
    from another build is left out, with one warning: the app then says the past days aren't available. Never fails the build."""
    path, why = os.path.join(DATA, "history.json"), None
    try:
        with open(os.path.join(DATA, "app.json")) as src: built = json.load(src)["built"]
        try:
            with open(path) as src: own = json.load(src)
            if not refused and own["built"] == built and isinstance(own["days"], list) and own["days"]: print("history.json: already from the build of the chart that goes out"); return
        except Exception: pass  # noqa: BLE001  (none, or not usable: the live site's then; a refused build's own never count, even from the same minute)
        old = live_copy("history.json")
        d = json.loads(old) if old is not None else None
        if d is None: why = "no copy on the live site to go with it"
        elif not isinstance(d.get("days"), list) or not d["days"]: why = "the live copy has no days in it"
        elif d.get("built") != built: why = f"the live copy is from another build ({d.get('built')})"
        else:
            with open(path, "wb") as out: out.write(old)
    except Exception as e: why = f"no usable live copy ({type(e).__name__})"  # noqa: BLE001
    if not why: print("history.json: the live site's copy, to go with its chart"); return
    if os.path.exists(path): os.remove(path)   # the refused build's own, or half a file
    warn(f"history.json: {why}: left out of this update; the app goes without the past days until a good build")


def main():
    dry = "--dry" in sys.argv; failed = 0; stop = False; live_chart = os.path.exists("build_failed")   # (daily.yml's mark: app.json is already the live one)
    for name, fn, required in (("app.json", check_app, True), ("currents.json", check_currents, False), ("now.json", check_now, False),
                               ("wind.json", check_wind, False), ("bait.json", check_bait, False),
                               ("landings.json", check_landings, False), ("curfc.json", check_curfc, False), ("pastcur.json", check_pastcur, False), ("daypass.json", check_daypass, False),
                               ("daypass-baja.json", check_baja_daypass, False), ("baja.json", check_baja, False), ("storms.json", check_storms, False),
                               ("tides.json", check_tides, False)):
        path = os.path.join(DATA, name)
        missing = not os.path.exists(path)
        if missing and name == "wind.json" and not dry:   # the wind map is not left out for want of a run that finished
            got = restore_wind(path)
            if got: warn(f"wind.json: not built this run; restored the last good copy ({got[0]}, built {got[1]})"); continue
            warn("wind.json: not built this run, and no good copy to restore (cache copy or live site): the app goes without the wind forecast this update"); continue
        current = None
        if missing:
            if dry or name not in ("currents.json", "curfc.json"):
                print(f"{name}: not built this run"); continue
            # No new rows to compare. Only carry forward the currently published
            # file, never an archive that could reintroduce a dropped grid or hour.
            # This cannot detect a new withdrawal during the outage: reuse_currents
            # marks every grid reused and removes any earlier keptNewer evidence.
        else:
            try:
                with open(path) as src:
                    current = json.load(src)
                problems = fn(current)
            except Exception as e: problems = [f"unreadable ({e})"]  # noqa: BLE001
            if not problems: print(f"{name}: passed"); continue
            failed += 1; warn(f"{name} failed the publish checks: {'; '.join(problems[:5])}")
            if dry: continue
        if name == "wind.json":
            got = restore_wind(path)
            if got: warn(f"wind.json: restored the last good copy ({got[0]}, built {got[1]})"); continue
            os.remove(path); warn("wind.json: no good copy to restore (cache copy or live site): left out of this update; the app goes without the wind forecast until a good copy arrives"); continue
        old = live_copy(name)
        if name == "landings.json": old = resumed(current, old)
        if name == "currents.json":
            try: previous = json.loads(old) if old else {}
            except (ValueError, RecursionError): previous = {}
            try: repaired = recover_radar(current, previous)
            except Exception as e:  # malformed new file: retain the normal whole-file safety net
                warn(f"currents.json: cannot isolate delayed radar ({e})")
                repaired = None
            if repaired:
                with open(path, "w") as out:
                    json.dump(repaired, out, separators=(",", ":"))
                state = ", ".join(f"{g['name']} {g['nowEnd']}" + (" (reused)" if g.get("reused") else "")
                                  for g in repaired["grids"] if not g.get("model"))
                warn(f"currents.json: isolated delayed radar. Publishing {state}")
                continue
        try:
            if missing and name == "curfc.json":
                old_ok = old is not None and not check_curfc(json.loads(old), live=True, missing=True)
            else:
                old_ok = old is not None and not fn(previous if name == "currents.json" else json.loads(old), live=True)
            if old_ok and name == "currents.json":
                fallback = reuse_currents(current, previous)
                old_ok = fallback is not None
                if old_ok:
                    old = json.dumps(fallback, separators=(",", ":")).encode()
        except Exception: old_ok = False  # noqa: BLE001
        reason = "not built this run; " if missing else ""
        if old_ok:
            with open(path, "wb") as out: out.write(old)
            warn(f"{name}: {reason}kept the last good copy from the live site")
            if name == "app.json":
                live_chart = True; open("gate_kept_app", "w").write("1")   # heads.py then says the chart isn't from this run
                day = chart_day(json.loads(old))[1]; days = hours_old(day + "T12:00") / 24
                if days > 10: warn(f"app.json: the chart's newest satellite day is {day}, {days:.0f} days old. It stays up with its age, and everything else in this update goes out")
        elif required: stop = True; warn(f"{name}: no good copy on the live site either. Nothing is published this run: the live site keeps what it has")   # v0.18.4: was "publishing the new one anyway"
        else:
            if not missing: os.remove(path)
            warn(f"{name}: {reason}left out of this update; the app hides it until a good copy arrives")
    if live_chart and not dry and not stop and os.environ.get("SFC_LANE") not in ("quick", "hourly"): history_with_live_chart(refused=os.path.exists("gate_kept_app"))   # (those lanes took both files from the live site already: lanes.py)
    print(f"publish checks done: {failed} file(s) failed")
    if stop: sys.exit(1)   # fails the build before the deploy step


if __name__ == "__main__":
    main()
