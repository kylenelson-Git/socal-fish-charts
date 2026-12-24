"""Tells Kyle when ocean data stops (Dec 23, 2026; requirement in the spec, "Tell Kyle when ocean data stops"; plans/data-watch.md).

Run about every 3 hours by .github/workflows/data-timer-check.yml, only while the repository variable SFC_DATA_ALERTS is "1".
It reads four small files the live site already publishes (stamps, status, currents, kelp), and asks nothing of NOAA or anyone else.
A problem becomes one GitHub issue, assigned to the repository's owner, which GitHub emails. It is closed, one more email, once the
source has worked for 24 hours. Nothing is said in between.

    python3 watch.py            what it would say now, in the log only
    python3 watch.py tell       opens and closes the issues (needs GITHUB_TOKEN and GITHUB_REPOSITORY)
    python3 watch.py trial      one test issue, opened and closed a minute later, to see that the emails arrive

The issue's last line holds what the check needs to remember: for each source, since when it has been out ("since"), since when it
has worked again ("ok"), and whether that has lasted 24 hours ("done"). Only issues this repository's own Actions wrote are read.
The issues are public, like the files: every word in them is written here, and only times come from the data.
Tested by tools/test_data_watch.py.
"""
import datetime as dt, json, os, re, sys, time, urllib.request
from zoneinfo import ZoneInfo

import lanes

LA = ZoneInfo("America/Los_Angeles")
OVER_H = 24                  # hours a source must have worked before its problem is over
WAITS = (20, 60, 120, 240)   # seconds between tries for the stamp file: a blip isn't a stopped site
FILES = ("stamps", "status", "currents", "kelp")
BOT = "github-actions[bot]"
MARK = re.compile(r"<!-- data-watch v1 (\{.*\}) -->\s*\Z")
COLOR = ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B")
FULL_H = 9                   # full builds run every 3 hours: past this the list of satellite downloads says nothing about now

# limit: hours before the message. gone: hours until people lose it (None: no set time). now, then: what people see, and once it's gone.
SOURCES = {
    "site": dict(name="The app's data updates", limit=5, gone=None, since="none since", what="The site hasn't published new data",
        now="Every reading in the app is as old as this, and is getting older. The app marks old readings.",
        then="It stays this way until a data build publishes again.",
        do="Tell Claude today: \"the site stopped updating\". The place to look is GitHub, Actions, \"Daily data and deploy\"."),
    "timer": dict(name="The timer that starts data builds", limit=4, gone=None, since="no build started since", what="It hasn't started a data build that published",
        now="Little or nothing. GitHub's own slower timer keeps the data building.",
        then="Buoy and wind readings update every hour or two instead of every 20 minutes.",
        do="Its GitHub key may have expired. The steps for a new one are in data-timer/README.md, under \"Switching it on\". Never paste the key in a chat."),
    "chart": dict(name="The temperature chart", limit=9, gone=None, since="not rebuilt since", what="It hasn't been rebuilt",
        now="The last good chart, with a line saying a new one couldn't be built.",
        then="It stays on its last day until a full build works again.",
        do="Tell Claude today: \"the temperature chart isn't building\". This one is usually ours to fix, not NOAA's."),
    "sharp": dict(name="The sharp temperature map", limit=24, gone=72, what="No new copy from NOAA, or from NASA's stand-in",
        now="The last good copy, with its date and a line saying so.",
        then="the chart switches to NASA's smoother map, without temperature breaks, and says so.",
        do="Nothing today. NOAA's outages have usually ended by themselves. If this is still open the day before that date, ask Claude to check whether NOAA moved the file and why NASA's copy didn't stand in."),
    "blend": dict(name="NASA's gap-free temperature map", limit=24, gone=72,
        now="The last good copy, with a line saying so.",
        then="the temperature chart can't be built, and stays on its last day.",
        do="Nothing today. If this is still open the day before that date, ask Claude for another source for it. The chart can't do without it."),
    "tuning": dict(name="The buoys that tune the temperature chart", limit=6, gone=24,
        now="A chart tuned to older buoy readings, with a line saying so.",
        then="the temperature chart can't be built, and stays on its last day.",
        do="Tell Claude today: \"the chart's buoys stopped\". Two NOAA servers have them, so both are out or something changed."),
    "color": dict(name="The water color map (Sentinel-3)", limit=24, gone=72,
        now="The last good copy, with a line saying so.",
        then="the map uses the NOAA-21 satellite alone and says its colors are estimated. If that one is out too, there is no color map.",
        do="Nothing today. If this is still open after that date, ask Claude to check whether NOAA moved the files. An email to NOAA's help desk needs your yes."),
    "radar2": dict(name="Radar currents near San Diego (2 km)", limit=12, gone=48,
        now="The last measured currents, marked old.",
        then="that grid leaves the map. The other radar grid and NOAA's ocean model fill in.",
        do="Nothing today. If this is still open a day from now, ask Claude to check NOAA's two copies of the radar."),
    "radar6": dict(name="Radar currents offshore (6 km)", limit=12, gone=48,
        now="The last measured currents, marked old.",
        then="that grid leaves the map. The other radar grid and NOAA's ocean model fill in.",
        do="Nothing today. If this is still open a day from now, ask Claude to check NOAA's two copies of the radar."),
    "model": dict(name="NOAA's ocean model currents", limit=54, gone=None,
        now="An older model run for currents past the radar and below the surface.",
        then="Those currents leave the map once the kept run has nothing left for the current hour.",
        do="Nothing today. If this is still open two days from now, ask Claude to check NOAA's model page."),
    "curfc": dict(name="The current forecast", limit=12, gone=48,
        now="The last forecast, which gets less useful each hour.",
        then="the forecast leaves the app.",
        do="Tell Claude today: \"the current forecast stopped but the radar is working\". That points at our own build."),
    "wind": dict(name="The wind and seas forecast", limit=12, gone=30,
        now="The last good forecast, with a line saying when it's from.",
        then="the Wind map and the forecast in Trip Plan have nothing to show.",
        do="Tell Claude today: \"the wind forecast stopped\". People plan trips on this one."),
    "buoys": dict(name="The buoy and shore readings", limit=6, gone=12,
        now="Older readings, each with its time.",
        then="the app stops showing them as the sea right now, and says why.",
        do="Tell Claude today: \"the buoy readings stopped\"."),
    "storms": dict(name="The hurricane check", limit=6, gone=12,
        now="The last storm list.",
        then="the app takes storm tracks off the map, says they aren't up to date, and links to the National Hurricane Center.",
        do="Tell Claude today: \"the hurricane check stopped\". Between June and November, treat it as urgent."),
    "bait": dict(name="The bait report", limit=24, gone=168,
        now="The last bait report, with its date.",
        then="the bait report leaves the app.",
        do="Nothing today. If this is still open in two days, ask Claude to check whether the bait site changed its page."),
    "counts": dict(name="The landings' fish counts", limit=24, gone=168,
        now="The last fish counts, each with its date.",
        then="the fish counts leave the app.",
        do="Nothing today. If this is still open in two days, ask Claude to check whether the count sites changed their pages."),
    "baja": dict(name="The Baja temperature map", limit=84, gone=96, what="No new satellite day",
        now="An older map south of Ensenada, with its date.",
        then="the Baja temperatures leave the map.",
        do="Nothing today. It comes from the same NASA map as the gap-free one, so look for a message about that first."),
    "kelp": dict(name="This season's kelp map", limit=240, gone=None,
        now="Kelp as it was seen in the last weekly build.",
        then="It stays as it is.",
        do="Nothing urgent. Ask Claude to run \"Kelp canopy (weekly)\" again."),
}


# ---------- reading ----------
def when(s):
    """A UTC datetime for the forms our files use: ...T12:00Z, ...T12:00:00Z, +00:00, ...T03Z, or a day (its noon, UTC). Else None."""
    if not isinstance(s, str): return None
    if re.fullmatch(r"\d{4}-\d\d-\d\d", s): s += "T12:00Z"
    elif re.fullmatch(r"\d{4}-\d\d-\d\dT\d\dZ", s): s = s[:-1] + ":00Z"
    return lanes.when(s)


def fetch(base, getter=lanes.get, now=None, pause=time.sleep):
    """{name: the file as a dict, or None}. The stamp file gets several more tries, because without it the site counts as stopped."""
    t = int((now or dt.datetime.now(dt.timezone.utc)).timestamp())
    def one(name):
        try:
            status, raw = getter(f"{base}data/{name}.json?t={t}")
            d = json.loads(raw) if status == 200 else None
            return d if isinstance(d, dict) else None
        except Exception: return None  # noqa: BLE001
    out = {n: one(n) for n in FILES}
    for s in WAITS:
        if lanes.read_stamps(json.dumps(out["stamps"]), dt.datetime.now(dt.timezone.utc)): break
        pause(s); out["stamps"] = one("stamps")
    return out


def assess(now, files):
    """({source: out since, or None when it's missing}, {sources working}). A source in neither can't be judged this time."""
    bad, ok = {}, set()
    def part(d, k, kind):
        v = d.get(k) if isinstance(d, dict) else None
        return v if isinstance(v, kind) else kind()
    def judge(key, t, ref=now, limit=None):
        if t is None or t > ref + dt.timedelta(minutes=90): return   # unreadable, or a time that can't be right
        if (ref - t).total_seconds() / 3600 > (limit or SOURCES[key]["limit"]): bad[key] = t
        else: ok.add(key)

    stamps = lanes.read_stamps(json.dumps(files.get("stamps")), now)
    built = when((stamps or {}).get("built"))
    if built is None: return {"site": None}, set()
    judge("site", built)
    if "site" in bad: return bad, set()
    judge("timer", when(stamps.get("timer")))

    feeds = part(stamps, "feeds", dict)
    for key, name in (("chart", "chart"), ("wind", "wind"), ("buoys", "buoys"), ("storms", "storms"), ("bait", "bait"), ("counts", "landings"), ("curfc", "curfc"), ("baja", "baja")):
        if feeds and name not in feeds: bad[key] = None   # the build left it out: the app has nothing to show
        else: judge(key, when(feeds.get(name)))

    # radar and model: the grids in currents.json, one by one
    grids = [g for g in part(files.get("currents"), "grids", list) if isinstance(g, dict)]
    if grids:
        for key, mine, t in (("radar2", lambda g: g.get("name") == "2 km", "nowEnd"), ("radar6", lambda g: g.get("name") == "6 km", "nowEnd"),
                             ("model", lambda g: g.get("model") and not g.get("depthFt"), "run")):
            g = next(filter(mine, grids), None)
            if g is None: bad[key] = None
            else: judge(key, when(g.get(t)))
    if "curfc" in bad and {"radar2", "radar6"} & set(bad): del bad["curfc"]   # made from the radar: the same problem

    # the satellites and the chart's buoys: the last full build's list, aged at the time of that build
    status = files.get("status"); looked = when(status.get("checked")) if isinstance(status, dict) else None
    ran_out = False
    if looked and dt.timedelta(minutes=-90) <= now - looked <= dt.timedelta(hours=FULL_H):
        st = part(status, "feeds", dict)
        for key, names, old in (("sharp", ("m_l3s",), 84), ("blend", ("m_mur",), 84), ("tuning", ("m_buoy",), 6), ("color", COLOR, 120)):
            es = [part(st, n, dict) for n in names]
            got, last = [when(e.get("good")) for e in es], [when(e.get("last")) for e in es]
            if None in got: continue
            judge(key, min(got), looked)            # when the copy in use was downloaded (each file is needed)
            if key != "color" and key in bad and (looked - min(got)).total_seconds() / 3600 > SOURCES[key]["gone"]: ran_out = True
            if key in ok and any(last):             # it downloads, but holds nothing new (heads.py's limits)
                ok.discard(key); judge(key, max(t for t in last if t), looked, old)
    if ran_out: bad.pop("chart", None)              # the chart can't be built without it: the same problem

    kelp = files.get("kelp")
    if isinstance(kelp, dict): judge("kelp", when(kelp.get("built")))
    return bad, ok


# ---------- the words ----------
def say(t):   # "Tue Dec 22, 5:15 PM", San Diego time
    t = t.astimezone(LA)
    return f"{t:%a %b} {t.day}, {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


low = lambda s: s if s.startswith(("NOAA", "NASA")) else s[0].lower() + s[1:]


def title(keys, since):
    s = SOURCES[keys[0]]; t = since.get(keys[0]); more = len(keys) - 1
    what = "can't be read" if keys[0] == "site" else "missing from the app"
    head = f"{s['name']}: " + (what if t is None else f"{s.get('since', 'nothing new since')} {t.astimezone(LA):%a %b} {t.astimezone(LA).day}")
    return head + (f" (and {more} more)" if more else "")


def words(keys, since, now):
    out = []
    for key in keys:
        s, t = SOURCES[key], since.get(key)
        if t is None: stopped = f"{s['name']} is missing from the app's files." if key != "site" else "The app's data files can't be read from the site."
        else:
            h = (now - t).total_seconds() / 3600
            stopped = f"{s.get('what') or 'Nothing new for ' + low(s['name'])} since {say(t)} ({f'{h:.0f} hours' if h < 72 else f'{h / 24:.0f} days'})."
        then = s["then"]
        if s["gone"]:
            end = t + dt.timedelta(hours=s["gone"]) if t else None
            if end is None: then = f"This has already happened: {then}"
            elif end <= now: then = f"The last copy ran out {say(end)}: {then}"
            else: then = f"If nothing new comes by {say(end)}, {then}"
        out.append(f"### {s['name']}\n\n**What stopped:** {stopped}\n\n**What people see now:** {s['now']}\n\n**What happens next:** {then}\n\n**What to do:** {s['do']}")
    return "\n\n".join(out) + (f"\n\n---\nTimes are Pacific. This is the only message about this. It closes by itself after {OVER_H} hours of working data. "
                               "Close it yourself to hear nothing more about it, including when it's fixed.")


# ---------- remembering, in the issues themselves ----------
iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ") if t else None


def memory(issue):
    """The sources this issue is about, or None when it isn't one of ours."""
    if not isinstance(issue, dict) or "pull_request" in issue or (issue.get("user") or {}).get("login") != BOT: return None
    m = MARK.search(issue.get("body") or "")
    try: d = json.loads(m.group(1)) if m else None
    except ValueError: return None
    if not isinstance(d, dict) or not d or any(k not in SOURCES or not isinstance(v, dict) for k, v in d.items()): return None
    return d


def with_memory(text, mem): return MARK.sub("", text).rstrip() + "\n\n<!-- data-watch v1 " + json.dumps(mem, separators=(",", ":")) + " -->"


def plan(now, bad, ok, issues):
    """(changes to our issues [(number, body fields)], the sources to say something new about)."""
    ours = sorted(((i, m) for i in issues for m in [memory(i)] if m), key=lambda x: -x[0]["number"])
    changes, held = [], set()
    for issue, mem in ours:
        text, before = issue["body"], json.dumps(mem)
        for key, st in mem.items():
            if st.get("done") or key in held: continue
            held.add(key)   # one live issue a source: the newest
            if key in bad: st["ok"] = None
            elif key in ok:
                since = when(st.get("ok"))
                if since is None: st["ok"] = iso(now)
                elif now - since >= dt.timedelta(hours=OVER_H):
                    st["done"] = True
                    text = f"**Working again since {say(since)}: {low(SOURCES[key]['name'])}.**\n\n" + text
        if json.dumps(mem) == before: continue
        new = {"body": with_memory(text, mem)}
        if issue.get("state") == "open" and all(st.get("done") for st in mem.values()): new.update(state="closed", state_reason="completed")
        changes.append((issue["number"], new))
    return changes, [k for k in SOURCES if k in bad and k not in held]


# ---------- GitHub ----------
def github(token, api="https://api.github.com"):
    def call(method, path, body=None):
        for attempt in range(1 if method == "POST" else 3):   # (a POST that failed may still have gone through: the next check looks first)
            try:
                r = urllib.request.Request(api + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                           headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "saltwater-dashboard"})
                with urllib.request.urlopen(r, timeout=30) as f: return json.loads(f.read())
            except Exception:  # noqa: BLE001
                if attempt == 2 or method == "POST": raise
                time.sleep(5 * (attempt + 1))
    return call


def report(now, bad, ok):
    for key, s in SOURCES.items():
        t = bad.get(key)
        print(f"{'STOPPED' if key in bad else 'ok     ' if key in ok else '?      '} {s['name']}" + (f": {f'since {say(t)}' if t else 'missing'}" if key in bad else "" if key in ok else ": can't be judged this time, or follows from another"))


def tell(now, files, api, repo, owner):
    """One check. 0, or 1 when there was something to say and GitHub didn't take it (the failed run's own email then goes out)."""
    bad, ok = assess(now, files); report(now, bad, ok)
    try:
        issues = api("GET", f"/repos/{repo}/issues?state=all&creator=github-actions%5Bbot%5D&sort=created&direction=desc&per_page=100")
        changes, new = plan(now, bad, ok, issues if isinstance(issues, list) else [])
        for number, body in changes: api("PATCH", f"/repos/{repo}/issues/{number}", body); print(f"issue {number}: {'closed' if body.get('state') else 'noted'}")
        if new:
            mem = {k: {"since": iso(bad[k]), "ok": None, "done": False} for k in new}
            made = api("POST", f"/repos/{repo}/issues", {"title": title(new, bad), "body": with_memory(words(new, bad, now), mem), "assignees": [owner]})
            print(f"issue {made.get('number')}: opened for {', '.join(new)}")
        else: print("Nothing new to say.")
    except Exception as e:  # noqa: BLE001
        what = f"GitHub didn't take it ({type(e).__name__}: {e})"
        if not bad: print(f"::warning::{what}; nothing needed saying."); return 0
        print(f"::error::{what}. Stopped now: {'; '.join(low(SOURCES[k]['name']) for k in bad)}."); return 1
    return 0


def trial(api, repo, owner, now, pause=time.sleep):
    made = api("POST", f"/repos/{repo}/issues", {"title": "Test: this is how a data warning reaches you", "assignees": [owner],
               "body": f"Sent {say(now)} Pacific to check that the email arrives. Nothing is wrong. It closes by itself in a minute, which sends the second email you'd get when a problem is over."})
    pause(60); api("PATCH", f"/repos/{repo}/issues/{made['number']}", {"state": "closed", "state_reason": "completed"})
    print(f"issue {made['number']}: test opened and closed"); return 0


def main(argv=sys.argv[1:], env=os.environ):
    cmd, now = (argv or ["look"])[0], dt.datetime.now(dt.timezone.utc)
    if cmd not in ("look", "tell", "trial"): print(__doc__); return 2
    if cmd == "look":
        bad, ok = assess(now, fetch(lanes.live_base(env), now=now)); report(now, bad, ok)
        if bad: ks = [k for k in SOURCES if k in bad]; print("\nIt would say:\n\n" + title(ks, bad) + "\n\n" + words(ks, bad, now))
        return 0
    repo = env["GITHUB_REPOSITORY"]; api, owner = github(env["GITHUB_TOKEN"]), repo.split("/")[0]
    return trial(api, repo, owner, now) if cmd == "trial" else tell(now, fetch(lanes.live_base(env), now=now), api, repo, owner)


if __name__ == "__main__":
    sys.exit(main())
