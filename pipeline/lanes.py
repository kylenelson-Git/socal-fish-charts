"""The outside data timer's side of the build (Dec 13, 2026; data-timer/README.md). The timer, a Cloudflare Worker, starts daily.yml
with one lane; every other kind of run is "full", the build as it was before.

  quick    buoys and shore stations only (now.py)
  hourly   quick + radar currents, the ocean model, wind and seas, the current forecast, hurricanes, bait and fish counts
  full     everything: the satellite chart (fetch.py to make_app_data.py, heads.py) and Baja too

    python3 lanes.py carry         (quick, hourly) the data files this lane doesn't rebuild, from the live site, byte for byte
    python3 lanes.py stamp         ../web/data/stamps.json: what the timer reads to decide what is due (every lane; never fails)
    python3 lanes.py timer-check   the guard (.github/workflows/data-timer-check.yml): exit 1 when the timer stopped starting builds

    python3 lanes.py age           how many minutes ago the last build was made, from the public time file (9999: can't be told)

Reads SFC_LANE, SFC_ASKED (the timer's tick), GITHUB_EVENT_NAME and GITHUB_REPOSITORY. SFC_LIVE_BASE overrides the live site: in tests, and from the
day the public files close a folder (file:///.../) with the last copy from our private storage (tools/private_copy.py pull; plans/closing-public-files.md).
Every script of the pipeline that falls back on the last published copy asks live_base() where it is. Requests go to our own site only. Tested by tools/test_data_timer.py.
"""
import datetime as dt, json, os, sys, time, urllib.error, urllib.parse, urllib.request

LANES = ("quick", "hourly", "full")
# Switch-on (after the dry run, Kyle's token in Cloudflare and the WCOFS cache): True here, and daily.yml's timer hourly. The guard
# then also speaks up when the timer never started a build at all. Before that it speaks only once the timer has started one.
TIMER_ON = False
CARRY = {"quick": ["app.json", "history.json", "status.json", "currents.json", "curfc.json", "pastcur.json", "daypass.json", "daypass-baja.json", "wind.json", "bait.json", "landings.json", "baja.json", "storms.json", "tides.json"],
         "hourly": ["app.json", "history.json", "status.json", "baja.json"],
         "full": []}
EXTRA = {"daypass.json": b'{"v":1,"pass":null}', "daypass-baja.json": b'{"v":1,"region":"baja","pass":null}'}   # extra choices on the map (day_pass.py): when the live site can't give it, the run goes on with none
REQUIRED = {"app.json"}          # without the chart the app has nothing to show: such a run publishes nothing
FUTURE_MIN, ASKED_MAX_H = 15, 6  # a time further ahead can't be right; a tick older than this isn't this run's
STALE_MIN, FIRST_ALERT_MIN, ALERT_HOUR_UTC = 120, 240, 15
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "web", "data")


def lane(env=os.environ):
    v = env.get("SFC_LANE", "")
    return v if v in ("quick", "hourly") else "full"


def live_base(env=os.environ):
    if env.get("SFC_LIVE_BASE"): return env["SFC_LIVE_BASE"].rstrip("/") + "/"
    owner, _, repo = env.get("GITHUB_REPOSITORY", "kylenelson-Git/socal-fish-charts").partition("/")
    return f"https://{owner.lower()}.github.io/{repo}/"


def get(url, tries=3, timeout=60):
    """(HTTP status, bytes): 404 at once; anything else but 200 tried again (5 s, then 10 s). Status None: no answer."""
    status, body = None, b""
    if url.startswith("file:"): return from_folder(url)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Cache-Control": "no-cache"}), timeout=timeout) as r:
                status, body = r.status, r.read()
        except urllib.error.HTTPError as e: status, body = e.code, b""
        except Exception: status, body = None, b""  # noqa: BLE001
        if status in (200, 404): break
        if attempt < tries - 1: time.sleep(5 * (attempt + 1))
    return status, body


def from_folder(url):
    """The same answers from a folder: 404 for a file the last build didn't have, no answer when the folder isn't there whole."""
    path = urllib.request.url2pathname(urllib.parse.urlsplit(url).path)
    if not os.path.exists(os.path.join(os.path.dirname(path), "..", "whole.json")): return None, b""
    try:
        with open(path, "rb") as f: return 200, f.read()
    except FileNotFoundError: return 404, b""
    except OSError: return None, b""


def carry(lane_, base, data=DATA, getter=get):
    """The files lane_ doesn't rebuild, from the live site, as they are. 0: all here (a file the live site doesn't have stays out,
    as it is there); 1: one couldn't be had whole, so nothing should be published this run (the live site keeps what it has)."""
    bad, stamp = [], int(time.time())
    for name in CARRY.get(lane_, []):
        status, raw = getter(f"{base}data/{name}?t={stamp}")
        if status == 404 and name not in REQUIRED:
            if os.path.exists(os.path.join(data, name)): os.remove(os.path.join(data, name))
            print(f"carry: {name}: the live site doesn't have it, so it stays out"); continue
        why = None if status == 200 else ("no answer" if status is None else f"HTTP {status}")
        if why is None:
            try: json.loads(raw); why = None if raw.strip() else "empty"
            except ValueError: why = "empty" if not raw.strip() else "not valid JSON"
        if why and name in EXTRA: raw, why = EXTRA[name], print(f"::warning::carry: {name} ({why}): none this run")
        if why: bad.append(f"{name} ({why})"); continue
        try:
            with open(os.path.join(data, name), "wb") as f: f.write(raw)
        except OSError as e: bad.append(f"{name} (can't write it here: {e.strerror})"); continue
        print(f"carry: {name}: {len(raw):,} bytes from the live site")
    if bad:
        print(f"::error::The {lane_} lane couldn't take {', '.join(bad)} from the live site, so nothing is published this run; the live site keeps what it has")
        return 1
    print(f"carry: the {lane_} lane took {len(CARRY.get(lane_, []))} files' worth from the live site")
    return 0


# ---------- the stamp file ----------
def when(s):
    """A UTC datetime for "2026-12-13T21:00Z", "...:00Z", "...+00:00"; None for anything else (no time zone included)."""
    if not isinstance(s, str) or "T" not in s: return None
    try: t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError: return None
    return t.astimezone(dt.timezone.utc) if t.tzinfo else None


iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ") if t else None


def ok_time(s, now):
    t = when(s)
    return None if t is None or t > now + dt.timedelta(minutes=FUTURE_MIN) else min(t, now)


def read_stamps(raw, now):
    try: d = json.loads(raw)
    except (ValueError, TypeError): return None
    return d if isinstance(d, dict) and d.get("v") == 1 and isinstance(d.get("lanes"), dict) else None


def sat_times(report):
    """{datasetID: the newest time the chart was built from} from fetch_report.json: the oldest "last" of the feeds made from each
    dataset (pipeline/polite.py HOLD_REFRESH_MIN names them). A dataset with a feed missing is left out (the timer then waits for
    the 3-hour full build instead of asking again and again)."""
    import polite
    by_ds = {}
    for feed, (ds, _, _) in polite.HOLD_REFRESH_MIN.items(): by_ds.setdefault(ds, []).append(feed)
    out = {}
    for ds, feeds in sorted(by_ds.items()):
        ts = [(when((report.get(f) or {}).get("last")), report[f]["last"]) for f in feeds if (report.get(f) or {}).get("ok")]
        if len(ts) == len(feeds) and all(t for t, _ in ts): out[ds] = min(ts)[1]
    return out


def newest_times(data=DATA):
    """The newest time in each data file going out (for the log and the dry run's comparison; the timer decides on lanes and sat)."""
    out = {}
    def load(n):
        try: return json.load(open(os.path.join(data, n)))
        except (OSError, ValueError): return None
    def put(k, f):
        try:
            v = f()
            if v: out[k] = v
        except Exception: pass  # noqa: BLE001
    now_, cur, app = load("now.json"), load("currents.json"), load("app.json")
    put("buoys", lambda: max(s[k] for s in now_["stations"] for k in ("waveT", "windT", "waterT") if s.get(k)))
    put("radar", lambda: max(g["nowEnd"] for g in cur["grids"] if not g.get("model")))
    put("model", lambda: next(g["run"] for g in cur["grids"] if g.get("model") and not g.get("depthFt")))
    for k, n in (("wind", "wind.json"), ("storms", "storms.json"), ("bait", "bait.json"), ("landings", "landings.json")):
        put(k, lambda n=n: load(n)["built"])
    put("curfc", lambda: iso(dt.datetime.fromtimestamp(load("curfc.json")["t0h"] * 3600, dt.timezone.utc)))
    put("baja", lambda: load("baja.json")["t"]["day"])
    put("chart", lambda: app["built"])
    put("chart_day", lambda: app["sdays"][-1])
    return out


def build_stamp(now, lane_, event, asked_raw, live, report=None, chart_here=False, feeds=None):
    """The stamp for this run. Lane times: the timer's tick for its own runs (its clock), this run's time for any other; a lane
    stamps itself and the smaller ones, the bigger ones carry over from the live stamp (never moving back). A full run counts even
    when its chart failed (B5). sat: from this run's fetch_report.json only when this run built the chart, else carried over."""
    live = live or {}
    asked = when(asked_raw)
    if asked and not (now - dt.timedelta(hours=ASKED_MAX_H) <= asked <= now + dt.timedelta(minutes=FUTURE_MIN)): asked = None
    by = {"schedule": "schedule", "push": "push", "workflow_run": "kelp"}.get(event) or (("timer" if asked else "hand") if event == "workflow_dispatch" else (event or "other"))
    t = asked if by == "timer" else now
    lanes = {l: ok_time((live.get("lanes") or {}).get(l), now) for l in LANES}
    for l in LANES[:LANES.index(lane_) + 1]: lanes[l] = max(lanes[l], t) if lanes[l] else t
    timer = ok_time(live.get("timer"), now)
    if by == "timer": timer = max(timer, t) if timer else t
    sat = sat_times(report or {}) if chart_here else {k: v for k, v in (live.get("sat") or {}).items() if isinstance(v, str) and when(v)}
    return {"v": 1, "built": iso(now), "lane": lane_, "by": by, "lanes": {l: iso(lanes[l]) for l in LANES}, "timer": iso(timer), "sat": sat, "feeds": feeds or {}}


def stamp_main(env=os.environ, now=None, data=None, here=None, getter=get):
    data, here = data or DATA, here or HERE
    now = now or dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    lane_ = lane(env)
    status, raw = getter(f"{live_base(env)}data/stamps.json?t={int(now.timestamp())}")
    live = read_stamps(raw, now) if status == 200 else None
    if live_base(env).startswith("file:"):   # (the paid data is closed: when builds ran is in the time file that stays public, also when one couldn't be saved privately)
        st_, raw_ = getter(f"{live_base({**env, 'SFC_LIVE_BASE': ''})}data/stamps.json?t={int(now.timestamp())}"); live = (read_stamps(raw_, now) if st_ == 200 else None) or live
    if live is None: print(f"stamp: no readable stamp on the live site ({'HTTP ' + str(status) if status else 'no answer'}): the lanes not run here start fresh")
    report = None
    try:
        report = json.load(open(os.path.join(here, "fetch_report.json")))
        rt = when(report.get("run_utc"))
        if rt is None or abs((now - rt).total_seconds()) > 3 * 3600: report = None   # left over from another run
    except (OSError, ValueError): report = None
    failed = any(os.path.exists(os.path.join(here, f)) for f in ("build_failed", "gate_kept_app"))
    chart_here = lane_ == "full" and report is not None and not failed
    st = build_stamp(now, lane_, env.get("GITHUB_EVENT_NAME", ""), env.get("SFC_ASKED", ""), live, report, chart_here, newest_times(data))
    json.dump(st, open(os.path.join(data, "stamps.json"), "w"), separators=(",", ":"))
    print(f"stamp: {st['lane']} lane, started by {st['by']}; lanes {st['lanes']}; timer {st['timer']}; "
          f"satellite days {'from this build' if chart_here else 'carried over'} ({len(st['sat'])})")
    return st


# ---------- the guard ----------
def timer_check(raw, now, timer_on=TIMER_ON):
    """(exit code, line). 1 only when the timer should be starting builds and none published for STALE_MIN minutes, and only in
    its first FIRST_ALERT_MIN minutes or in the ALERT_HOUR_UTC hour (GitHub emails each red run: about one when it stops, one a day after)."""
    st = read_stamps(raw, now) if raw else None
    if st is None: return 0, "::warning::The stamp file (data/stamps.json) can't be read, so whether the outside data timer is running can't be told this time."
    t = ok_time(st.get("timer"), now)
    if t is None and not timer_on: return 0, "The outside data timer hasn't started a build yet (a dry run, or not switched on): nothing to check."
    silent = None if t is None else int((now - t).total_seconds() // 60)
    if silent is not None and silent < STALE_MIN: return 0, f"The outside data timer started a build that published {silent} min ago."
    since = f"since {iso(t)} ({silent // 60} h {silent % 60} min)" if t else "since it was switched on"
    msg = (f"The outside data timer (the Cloudflare Worker saltwater-dashboard-data-timer) hasn't started a data build that published {since}. "
           "Its GitHub token (GITHUB_DISPATCH_TOKEN) may have expired or been refused, or the Worker stopped. GitHub's own timer keeps the data "
           "building meanwhile, at its slower pace. Check Cloudflare: Workers & Pages > saltwater-dashboard-data-timer > Logs (one line a tick says what it did).")
    if silent is None or silent < FIRST_ALERT_MIN or now.hour == ALERT_HOUR_UTC: return 1, "::error::" + msg
    return 0, "::warning::" + msg + f" (The email went out when it stopped; the next one at {ALERT_HOUR_UTC}:00 UTC.)"


def main(argv=sys.argv[1:], env=os.environ):
    cmd = argv[0] if argv else ""
    if cmd == "carry": return carry(lane(env), live_base(env))
    if cmd == "stamp":
        try: stamp_main(env)
        except Exception as e:  # noqa: BLE001 - the stamp never fails the build
            print(f"::warning::The stamp file couldn't be written ({type(e).__name__}: {e}); the timer then waits for the next build's")
        return 0
    if cmd == "age":
        now = dt.datetime.now(dt.timezone.utc); status, raw = get(f"{live_base(env)}data/stamps.json?t={int(now.timestamp())}", tries=1, timeout=30)
        t = when(((read_stamps(raw, now) if status == 200 else None) or {}).get("built")); print(int((now - t).total_seconds() // 60) if t else 9999); return 0
    if cmd == "timer-check":
        now = dt.datetime.now(dt.timezone.utc)
        status, raw = get(f"{live_base(env)}data/stamps.json?t={int(now.timestamp())}")
        code, line = timer_check(raw if status == 200 else None, now)
        print(line); return code
    print(__doc__); return 2


if __name__ == "__main__":
    sys.exit(main())
