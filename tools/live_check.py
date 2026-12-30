#!/usr/bin/env python3
"""Does the live site serve the data files that were just published? (Dec 13, 2026: from 19:25Z to 20:36Z GitHub Pages served
data/app.json, wind.json and landings.json with HTTP 200 and 0 bytes, although the run's bundle held whole files, and nothing
noticed: the app had no chart, wind forecast or fish counts for 71 minutes.)

  python3 tools/live_check.py manifest web/data
      one line of JSON, {file: bytes} for every .json file in web/data (daily.yml's build job, just before the upload)
  python3 tools/live_check.py check BASE MANIFEST_JSON [--wait S] [--every S] [--final]
      fetches BASE/data/<file>?v=<run>-<try> for each file and requires HTTP 200, exactly the published byte count and valid
      JSON. A file that fails is asked again every --every seconds (default 10) until --wait seconds (default 90) are up: a fresh
      deploy takes a moment to reach every server. Exit 0 when all pass; else exit 1 with a ::warning:: line (or ::error:: with
      --final) naming the files, and "bad=<files>" in $GITHUB_OUTPUT.
  python3 tools/live_check.py closed SITE_URL [--wait 90]
      From the day the public files close (plans/closing-public-files.md): exit 1 naming each paid file the old address still gives out.
Only our own site is asked: never NOAA or any other data source.
"""
import json, os, sys, time, urllib.error, urllib.request


def manifest(folder):
    return {f: os.path.getsize(os.path.join(folder, f)) for f in sorted(os.listdir(folder)) if f.endswith(".json") and os.path.isfile(os.path.join(folder, f))}


def one(base, name, want, tag):
    """None when the live copy is whole, else what is wrong with it"""
    url = f"{base.rstrip('/')}/data/{name}?v={tag}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Cache-Control": "no-cache", "User-Agent": "saltwater-dashboard-live-check"}), timeout=60) as r:
            st, body = r.status, r.read()
    except urllib.error.HTTPError as e: return f"HTTP {e.code}"
    except Exception as e: return f"no answer ({str(e)[:80]})"  # noqa: BLE001
    if st != 200: return f"HTTP {st}"
    if len(body) != want: return f"{len(body)} bytes, published {want}"
    try: json.loads(body)
    except ValueError: return f"{want} bytes but not valid JSON"
    return None


def check(base, man, wait=90, every=10, tag=None):
    """{file: problem} for the files still wrong after `wait` seconds; {} when every file is served whole"""
    tag = tag or f"{os.environ.get('GITHUB_RUN_ID', 'local')}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}-{int(time.time())}"
    end, n, todo, bad = time.time() + wait, 0, dict(man), {}
    while True:
        n += 1; bad = {f: p for f, w in todo.items() if (p := one(base, f, w, f"{tag}-{n}"))}
        if not bad or time.time() + every > end: return bad
        todo = {f: man[f] for f in bad}; time.sleep(every)


def still_open(base, wait=90, every=10):
    """The paid files the address still gives out after `wait` seconds; ["stamps.json isn't there"] when it answers nothing, which proves nothing."""
    import sealed
    def st(path):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{base.rstrip('/')}/{path}?v={int(time.time() * 1000)}", headers={"Cache-Control": "no-cache", "User-Agent": "saltwater-dashboard-live-check"}, method="HEAD"), timeout=60) as r: return r.status
        except urllib.error.HTTPError as e: return e.code
        except Exception: return None  # noqa: BLE001
    # (asked for by name, a folder is "not found" even while its files are open: so the files that are always in it)
    names, end = sorted([f"data/{n}" for n in sealed.BUILT if n not in sealed.FOLDERS] + [f"data/{d}/{f}" for d, fs in sealed.FOLDERS.items() for f in fs]) + ["data/past/index.json"], time.time() + wait
    while True:
        got = {n: st(n) for n in names}; bad = [n + ("" if s == 200 else f" (no clear answer: {s})") for n, s in got.items() if s != 404]
        if st("data/stamps.json") != 200: bad.append("data/stamps.json isn't there, so this address proves nothing")
        if not bad or time.time() + every > end: return bad
        time.sleep(every)


def main(argv):
    if argv[1:2] == ["closed"] and len(argv) >= 3:
        bad = still_open(argv[2], wait=float(argv[argv.index("--wait") + 1]) if "--wait" in argv else 90)
        print(f"::error::The old address still gives out: {', '.join(bad)}" if bad else "Closed: the old address gives out no paid file, and still has the time file."); return 1 if bad else 0
    if argv[1:2] == ["manifest"]: print(json.dumps(manifest(argv[2]), separators=(",", ":"))); return 0
    if argv[1:2] != ["check"] or len(argv) < 4: print(__doc__); return 2
    base, man = argv[2], json.loads(argv[3]); opt = lambda k, d: float(argv[argv.index(k) + 1]) if k in argv else d
    final = "--final" in argv
    bad = check(base, man, wait=opt("--wait", 90), every=opt("--every", 10))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f: f.write(f"bad={' '.join(sorted(bad))}\n")
    if not bad: print(f"The live site serves all {len(man)} data files whole (same bytes as published, valid JSON)."); return 0
    for f in sorted(bad): print(f"  {f}: {bad[f]}")
    print(f"::{'error' if final else 'warning'}::The live site does not serve {', '.join(sorted(bad))} as published"
          + (" even after publishing the same bundle again: the app is missing these files until the next good deploy" if final else "; publishing the same bundle once more"))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
