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


def main(argv):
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
