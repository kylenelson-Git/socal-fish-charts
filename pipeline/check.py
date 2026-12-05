"""Publish gate: sanity-checks the data files before the app is published.

A file that fails is swapped for the copy already on the live site (if that copy passes), so people keep the last
good data instead of seeing junk. Live readings (currents, buoys) that fail with no good copy are left out, and the
app hides those boxes. Every problem shows as a warning on the GitHub Actions run.

Usage:  python3 check.py            # check ../web/data, restore from the live site if needed
        python3 check.py --dry      # check only
"""
import base64, datetime as dt, json, math, os, sys, urllib.request

DATA = "../web/data"
NOW = dt.datetime.now(dt.timezone.utc)


def hours_old(stamp):
    t = dt.datetime.strptime(stamp[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
    return (NOW - t).total_seconds() / 3600


def raw(s, prefix):
    if not isinstance(s, str) or not s.startswith(prefix): raise ValueError(f"not {prefix} data")
    return base64.b64decode(s[len(prefix):])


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
    if not (0 < d["stats"].get("loo", 99) <= 3.0): bad.append(f"accuracy check failed: {d['stats'].get('loo')}°F typical miss at buoys")
    if hours_old(d["sdays"][-1] + "T12:00") > 24 * (10 if live else 7): bad.append(f"newest satellite day is {d['sdays'][-1]}")
    if not live and hours_old(d["built"]) > 6: bad.append(f"built {d['built']}, too old for a fresh build")
    return bad


def check_currents(d, live=False):
    bad = []
    if not d.get("grids"): return ["no grids"]
    for g in d["grids"]:
        n = g["nx"] * g["ny"]
        for k in ("nu", "nv", "du", "dv"):
            if len(raw(g[k], "i8:")) != n: bad.append(f"{g['name']} {k} has the wrong size")
        sp = [math.hypot(u if u < 128 else u - 256, v if v < 128 else v - 256) for u, v in zip(raw(g["nu"], "i8:"), raw(g["nv"], "i8:")) if u != 128 and v != 128]
        if sp and max(sp) > 127: bad.append(f"{g['name']}: impossible speed")
        # a grid kept from the live site (its sources were down) is held to the live copy's 48-hour limit
        if hours_old(g["nowEnd"]) > (48 if live or g.get("reused") else 12): bad.append(f"{g['name']} newest hour is {g['nowEnd']}")
    if sum(g.get("cellsNow", 0) for g in d["grids"]) < 50: bad.append("fewer than 50 radar cells")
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


def live_copy(name):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, rname = repo.split("/", 1)
    try:
        with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{rname}/data/{name}", timeout=60) as r: return r.read()
    except Exception:  # noqa: BLE001
        return None


def warn(msg): print(f"::warning::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"WARNING: {msg}")


def main():
    dry = "--dry" in sys.argv; failed = 0
    for name, fn, required in (("app.json", check_app, True), ("currents.json", check_currents, False), ("now.json", check_now, False)):
        path = os.path.join(DATA, name)
        if not os.path.exists(path):
            print(f"{name}: not built this run"); continue
        try: problems = fn(json.load(open(path)))
        except Exception as e: problems = [f"unreadable ({e})"]  # noqa: BLE001
        if not problems: print(f"{name}: passed"); continue
        failed += 1; warn(f"{name} failed the publish checks: {'; '.join(problems[:5])}")
        if dry: continue
        old = live_copy(name)
        try: old_ok = old is not None and not fn(json.loads(old), live=True)
        except Exception: old_ok = False  # noqa: BLE001
        if old_ok: open(path, "wb").write(old); warn(f"{name}: kept the last good copy from the live site")
        elif required: warn(f"{name}: no good copy on the live site; publishing the new one anyway")
        else: os.remove(path); warn(f"{name}: left out of this update; the app hides it until a good copy arrives")
    print(f"publish checks done: {failed} file(s) failed")


if __name__ == "__main__":
    main()
