"""Tells Kyle when ocean data stops (Dec 23, 2026; requirement in the spec, "Tell Kyle when ocean data stops"; plans/data-watch.md).

Run about every 3 hours by .github/workflows/data-timer-check.yml, only while the repository variable SFC_DATA_ALERTS is "1".
It reads six small files the live site already publishes (stamps, status, currents, now, landings, kelp) and GitHub's list of our own builds (did
they save the paid app's private copy?), and asks nothing of NOAA or anyone else.
A problem that is still there at a second look, 75 minutes later, becomes one GitHub issue, assigned to the repository's owner, which
GitHub emails. It is closed, one more email, once the source has worked for 24 hours. Nothing is said in between.

    python3 watch.py            what it would say now, in the log only
    python3 watch.py tell       opens and closes the issues (needs GITHUB_TOKEN and GITHUB_REPOSITORY)
    python3 watch.py trial      one test issue, opened and closed a minute later, to see that the emails arrive

The issue's last line holds what the check needs to remember: for each source, since when it has been out ("since"), since when it
has worked again ("ok"), and whether that has lasted 24 hours ("done"). Only issues this repository's own Actions wrote are read.
The issues are public, like the files: every word in them is written here, and only times come from the data.
Tested by tools/test_data_watch.py.
"""
import datetime as dt, json, os, re, subprocess, sys, tempfile, time, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

import lanes
HERE = os.path.dirname(os.path.abspath(__file__))

LA = ZoneInfo("America/Los_Angeles")
OVER_H = 24                  # hours a source must have worked before its problem is over
AGAIN_S = 75 * 60            # before the second look at a new problem: past the next hourly build
LOOKS = 3                    # more looks, at most, while a missing source waits for a newer build to try it (full builds are 3 hours apart)
FULL = ("list", "chart", "sharp", "blend", "tuning", "color", "baja")   # only full builds make these; hourly ones make the rest
WAITS = (20, 60, 240)        # seconds between tries for the stamp file
FILES = ("status", "currents", "now", "landings", "kelp")
FEW = 5                      # stations with a fresh reading, for waves, wind and water each (21, 18 and 24 on an ordinary evening)
SAVE_JOB, SAVED = "Private copy", "Saved whole"   # daily.yml's job, and the step in it that runs only after a save that worked
KEPT = {"past": "the past days", "kelp": "kelp", "accuracy": "the accuracy scores"}
BUILDS, TRIES = 40, 20       # how far back to look for it: several hours of builds
REST_GOES_ON = " An old chart doesn't hold up the rest of the app's data."
BOT = "github-actions[bot]"
MARK = re.compile(r"<!-- data-watch v1 (\{.*\}) -->")
COLOR = ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B")
OLD = {"sharp": 84, "blend": 84, "tuning": 6, "color": 120, "counts": 96}   # hours: the newest observation in a file that does download (heads.py's limits). Counts: from the end of the newest day with any; winter wind can keep every boat in for days
FULL_H = 9                   # full builds run every 3 hours: past this the list of satellite downloads says nothing about now

# limit: hours before the message. gone: hours until people lose it (None: no set time). now, then: what people see, and once it's gone.
SOURCES = {
    "site": dict(name="The app's data updates", limit=5, gone=None, since="none since", what="The site hasn't published new data",
        none="The app may not open or refresh. A phone that has it saved shows its last copy.",
        now="Every reading in the app is as old as this, and is getting older. The app marks old readings.",
        then="It stays this way until a data build publishes again.",
        do="Tell Claude today: \"the site stopped updating\". The place to look is GitHub, Actions, \"Daily data and deploy\"."),
    "timer": dict(name="The timer that starts data builds", limit=4, gone=None, since="no build started since", what="It hasn't started a data build that published",
        now="Little or nothing. GitHub's own slower timer keeps the data building.",
        then="Buoy and wind readings update every hour or two instead of every 20 minutes.",
        do="If a new app version has been going out for hours, this can be that, and it passes. Otherwise its GitHub key may have expired. The steps for a new one are in data-timer/README.md, under \"Switching it on\". Never paste the key in a chat."),
    "list": dict(name="The build's list of satellite downloads", limit=FULL_H, gone=None, since="not written since", what="It hasn't been written",
        none="Probably nothing. The app's Heads up lines about old satellite maps may be missing.",
        now="Probably nothing. The app's Heads up lines about old satellite maps may be missing or out of date.",
        then="Until it's back, this check can't see whether the satellite maps are arriving.",
        do="Tell Claude this week: \"status.json isn't being written\"."),
    "chart": dict(name="The temperature chart", limit=9, gone=None, since="not rebuilt since", what="It hasn't been rebuilt",
        now="The last good chart, with a line saying a new one couldn't be built.",
        then="It stays on its last day until a full build works again." + REST_GOES_ON,
        do="Tell Claude today: \"the temperature chart isn't building\". This one is usually ours to fix, not NOAA's."),
    "sharp": dict(name="The sharp temperature map", limit=24, gone=72, what="No new copy from NOAA, or from NASA's stand-in",
        none="NASA's smoother map, without temperature breaks, and a line saying so.",
        now="The last good copy, with its date and a line saying so.",
        then="the chart switches to NASA's smoother map, without temperature breaks, and says so.",
        do="Nothing today. NOAA's outages have usually ended by themselves. If this is still open the day before that date, ask Claude to check whether NOAA moved the file and why NASA's copy didn't stand in."),
    "blend": dict(name="NASA's gap-free temperature map", limit=24, gone=72,
        none="The last good chart. A new one can't be built without this map. The Baja map uses it too.",
        now="The last good copy, with a line saying so.",
        then="the temperature chart can't be built, and stays on its last day. The Baja map uses this one too, and can go with it." + REST_GOES_ON,
        do="Nothing today. If this is still open the day before that date, ask Claude for another source for it. The chart can't do without it."),
    "tuning": dict(name="The buoys that tune the temperature chart", limit=6, gone=24,
        none="The last good chart. A new one can't be built without these buoys.",
        now="A chart tuned to older buoy readings, with a line saying so.",
        then="the temperature chart can't be built, and stays on its last day." + REST_GOES_ON,
        do="Tell Claude today: \"the chart's buoys stopped\". Two NOAA servers have them, so both are out or something changed."),
    "color": dict(name="The water color map (Sentinel-3)", limit=24, gone=72,
        none="The NOAA-21 satellite's colors, marked estimated, or no color map.",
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
        then="Those currents leave the map as soon as a build can't read any recent run.",
        do="Nothing today. If this is still open two days from now, ask Claude to check NOAA's model page."),
    "curfc": dict(name="The current forecast", limit=12, gone=40,
        now="The last forecast, which gets less useful each hour.",
        then="the forecast leaves the app.",
        do="Tell Claude today: \"the current forecast stopped, and it isn't only the radar\". That points at our own build."),
    "wind": dict(name="The wind and seas forecast", limit=12, gone=30,
        now="The last good forecast, with a line saying when it's from.",
        then="the Wind map and the forecast in Trip Plan have nothing to show.",
        do="Tell Claude today: \"the wind forecast stopped\". People plan trips on this one."),
    "buoys": dict(name="The buoy and shore readings", limit=6, gone=12,
        now="Older readings, each with its time.",
        then="the app stops showing them as the sea right now, and says why.",
        do="Tell Claude today: \"the buoy readings stopped\"."),
    "storms": dict(name="The hurricane check", limit=6, gone=12,
        none="A line saying storm tracks couldn't be checked, with a link to the National Hurricane Center.",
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
        do="Nothing today. If this is still open in two days, ask Claude to check whether the count sites changed their pages or refuse our build."),
    "baja": dict(name="The Baja temperature map", limit=72, gone=None, what="No new satellite day",
        now="An older map south of Ensenada, with its date.",
        then="The Baja temperatures leave the map within about a day.",
        do="Nothing today. The map comes from NASA, or from NOAA's stand-in. If this is still open in two days, ask Claude to check both."),
    "kelp": dict(name="This season's kelp map", limit=240, gone=None,
        now="Kelp as it was seen in the last weekly build.",
        then="It stays as it is.",
        do="Nothing urgent. Ask Claude to run \"Kelp canopy (weekly)\" again."),
    "copy": dict(name="The paid app's private copy of the data", limit=3, gone=None, since="not saved since", what="It hasn't been saved",
        now="In the free app, nothing changes. The paid app shows the last copy that was saved, with its real times.",
        then="The paid app's readings keep getting older until a build saves a new copy.",
        do="Tell Claude today: \"the private copy isn't being saved\". If its storage key was changed or deleted in Cloudflare, it needs a new one (plans/private-copy.md). Never paste the key in a chat."),
}


# ---------- reading ----------
def when(s):
    """A UTC datetime for the forms our files use: ...T12:00Z, ...T12:00:00Z, +00:00, ...T03Z, or a day (its noon, UTC). Else None."""
    if not isinstance(s, str): return None
    if re.fullmatch(r"\d{4}-\d\d-\d\d", s): s += "T12:00Z"
    elif re.fullmatch(r"\d{4}-\d\d-\d\dT\d\dZ", s): s = s[:-1] + ":00Z"
    return lanes.when(s)


def day_end(day):
    """11:59 PM in San Diego on a day (YYYY-MM-DD), or None."""
    try: return dt.datetime.strptime(day, "%Y-%m-%d").replace(hour=23, minute=59, tzinfo=LA).astimezone(dt.timezone.utc)
    except (TypeError, ValueError, OverflowError): return None


def fetch(base, getter=lanes.get, now=None, pause=time.sleep):
    """{name: the file as a dict, or None}. The stamp file comes first and gets several tries: without it the site counts as stopped,
    and nothing else is asked. One 20-second try each, so a site that hangs can't use up the run's time."""
    t = int((now or dt.datetime.now(dt.timezone.utc)).timestamp())
    def one(name):
        try:
            status, raw = getter(f"{base}data/{name}.json?t={t}", tries=1, timeout=20)
            d = json.loads(raw) if status == 200 else None
            return d if isinstance(d, dict) else None
        except Exception: return None  # noqa: BLE001
    out = {"stamps": None, **{n: None for n in FILES}}
    for s in (0, *WAITS):
        if s: pause(s)
        out["stamps"] = one("stamps")
        if lanes.read_stamps(json.dumps(out["stamps"]), now): return {**out, **{n: one(n) for n in FILES}}
    return out


def last_copy(env):
    """Where the data is looked at: the live site. From the day the public files close (SFC_LAST is "private"; plans/closing-public-files.md) the folder
    SFC_LIVE_BASE names, filled anew from our private storage before each look. When that fails the folder is gone, and counts as a site that stopped."""
    base = lanes.live_base(env)
    if env.get("SFC_LAST") == "private" and base.startswith("file:"):
        subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "private_copy.py"), "pull", urllib.request.url2pathname(urllib.parse.urlsplit(base).path)], env=dict(env), timeout=600)
    return base


def copied(env):
    """What our private storage itself says of the copy in it (the saver's own words: "saved", and "carried", what it goes on with from an older build).
    None: not asked (saving is off, or this run has no key). {}: asked, and it can't be read."""
    closed = env.get("SFC_LAST") == "private"
    if not closed and not (env.get("SFC_PRIVATE_COPY") == "1" and env.get("PRIVATE_SECRET")): return None
    with tempfile.TemporaryDirectory() as t:
        if closed: folder = urllib.request.url2pathname(urllib.parse.urlsplit(lanes.live_base(env)).path)   # (last_copy has just filled it)
        else:
            folder = os.path.join(t, "copy")
            try: subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "private_copy.py"), "pull", folder, "--only", "stamps"], env=dict(env), timeout=600)
            except (OSError, subprocess.SubprocessError) as e: print(f"::warning::The private copy couldn't be looked at ({type(e).__name__})")
        try:
            with open(os.path.join(folder, "whole.json")) as f: d = json.load(f)
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError): return {}


def open_stamps(env, now):
    """Once the public files are closed: the time file that stays public, for when builds ran, also when one couldn't be saved. None while they are open; {}: unreadable."""
    if env.get("SFC_LAST") != "private": return None
    try:
        status, raw = lanes.get(f"{lanes.live_base({**env, 'SFC_LIVE_BASE': ''})}data/stamps.json?t={int(now.timestamp())}", tries=2, timeout=20)
        d = json.loads(raw) if status == 200 else {}
        return d if isinstance(d, dict) else {}
    except Exception: return {}  # noqa: BLE001


def saves(api, repo):
    """The last tries at saving the paid app's private copy, newest first, up to the newest that worked: [{"ok", "at"}]. None: can't be read.
    From GitHub's own list of this repository's builds (daily.yml's job SAVE_JOB). A build without that job, or cut off, isn't a try."""
    try:
        out = []
        for r in api("GET", f"/repos/{repo}/actions/workflows/daily.yml/runs?branch=main&status=completed&per_page={BUILDS}")["workflow_runs"][:BUILDS]:
            for j in api("GET", f"/repos/{repo}/actions/runs/{int(r['id'])}/jobs?per_page=50")["jobs"]:
                if j.get("name") != SAVE_JOB or j.get("conclusion") in (None, "skipped", "cancelled"): continue
                out.append({"ok": any(s.get("name") == SAVED and s.get("conclusion") == "success" for s in j.get("steps") or []), "at": j.get("completed_at")})
            if out and out[-1]["ok"] or len(out) >= TRIES: break
        return out
    except Exception as e: print(f"::warning::GitHub's list of builds can't be read ({type(e).__name__}), so this check can't tell whether the private copy is being saved. It needs actions: read"); return None  # noqa: BLE001


def assess(now, files):
    """({source: out since, or None when it's missing}, {sources working}, {source: (how, detail)}). A source in neither of the first two
    can't be judged this time. how: "stalled", it downloads but holds nothing new since then; "few", too few stations have a reading;
    "refused", neither fish count site could be read."""
    bad, ok, how = {}, set(), {}
    def part(d, k, kind):
        v = d.get(k) if isinstance(d, dict) else None
        return v if isinstance(v, kind) else kind()
    def judge(key, t, ref=now, limit=None):
        if t is None or t > ref + dt.timedelta(minutes=90): return   # unreadable, or a time that can't be right
        if (ref - t).total_seconds() / 3600 > (limit or SOURCES[key]["limit"]): bad[key] = t; ok.discard(key)
        else: ok.add(key)

    stamps = lanes.read_stamps(json.dumps(files.get("stamps")), now)
    built = when((stamps or {}).get("built"))
    # the paid app's private copy, by its own word, as old as its build (or, not asked, by the last save that worked: a build that never tries to save
    # isn't a failed one). It can't be newer than the last build, so an old one is only news when there has been a build since. Also out once two tries in a
    # row have failed, since the last that worked (or the oldest failure seen).
    copy, tried, closed = files.get("copy"), files.get("saves") or [], files.get("open") is not None
    last = when((lanes.read_stamps(json.dumps(files["open"]), now) or {}).get("built")) if closed else built
    twice = len(tried) > 1 and not tried[0]["ok"] and not tried[1]["ok"]
    if built is None:   # (closed, builds going on and none of them saved: the storage or its key is out, not the site)
        gone = closed and twice and last is not None and (now - last).total_seconds() / 3600 <= SOURCES["site"]["limit"]
        return {"copy": when(tried[-1]["at"])} if gone else {"site": None}, set(), {}
    held = min((t for t in (when(copy.get("saved")), when(copy.get("built"))) if t), default=None) if isinstance(copy, dict) and when(copy.get("saved")) else None
    old = held or (next((when(x["at"]) for x in tried if x["ok"]), None) if files.get("saving") else None)
    judge("copy", old)
    if old is None and tried and tried[0]["ok"]: ok.add("copy")
    if "copy" in bad and (last is None or last - old <= dt.timedelta(hours=1)): del bad["copy"]
    elif "copy" in bad and closed: return bad, set(), {}   # (builds go on, and all else here is read from that old copy)
    if tried and not tried[0]["ok"]:
        ok.discard("copy")
        if twice: bad["copy"] = held or when(tried[-1]["at"])
    copy = bad.pop("copy", None) if "copy" in bad else False   # (said beside the others, not when the site itself is out)
    judge("site", built)
    if "site" in bad: return bad, set(), {}
    if copy is not False: bad["copy"] = copy
    judge("timer", when(stamps.get("timer")))

    # what each build stamps: a file it left out is missing from the app
    feeds = part(stamps, "feeds", dict)
    if feeds:
        for key, name in (("chart", "chart"), ("wind", "wind"), ("storms", "storms"), ("bait", "bait"), ("counts", "landings"), ("curfc", "curfc"), ("baja", "baja")):
            if name not in feeds: bad[key] = None
            else: judge(key, when(feeds[name]))
        for key, name in (("buoys", "buoys"), ("radar2", "radar"), ("radar6", "radar"), ("model", "model")):
            if name not in feeds: bad[key] = None

    # the fish counts: every build writes the file anew, even when both sites refuse it and it only repeats the last counts, so the build
    # time says little. Each site it couldn't read is marked stale: both are, and the newest count is the last sign of life. Paused on
    # purpose (SFC_FISH_COUNTS), or a file that can't be read here: neither stopped nor working.
    f = files.get("landings"); f = f if isinstance(f, dict) and f else None
    if feeds and f and f.get("paused") is True: bad.pop("counts", None); ok.discard("counts")
    elif f is None and bad.get("counts"): del bad["counts"]   # (its age alone can't tell a pause from a stop)
    elif "counts" in ok or ("landings" in feeds and f and (f.get("held") is True or (refusing(f) and f.get("trips")))):   # held: on again after a pause with no site read yet. Then, and while both refuse, the file can be old or new (they're asked less and less); only the counts' days tell
        held = "held" if f and f.get("held") is True else ""; bad.pop("counts", None); ok.discard("counts")
        ends = [t for x in part(f, "trips", list) if isinstance(x, dict) for t in [day_end(x.get("d"))] if t and t <= now + dt.timedelta(hours=25)]   # (today's has yet to end)
        srcs = [x for x in part(f, "srcs", list) if isinstance(x, dict)]
        if held and not ends: bad["counts"] = None
        elif ends and srcs:
            refused = all(x.get("stale") is True for x in srcs)
            judge("counts", min(max(ends), now), limit=None if refused else OLD["counts"])
            if refused: ok.discard("counts")   # not out for long enough to say so, but not working
            if "counts" in bad: how["counts"] = "refused" if refused else "stalled", held

    # the buoys and stations: when the file was built, then the fifth newest reading of each kind, so a few live ones can't stand in for all
    if "buoys" in feeds: judge("buoys", when(feeds["buoys"]))
    stations = files["now"].get("stations") if isinstance(files.get("now"), dict) else None
    if "buoys" in ok and isinstance(stations, list):
        stations = [x for x in stations if isinstance(x, dict)]
        fresh = {w: sorted((t for x in stations for t in [when(x.get(k))] if t and t <= now + dt.timedelta(minutes=90)), reverse=True) for w, k in (("waves", "waveT"), ("wind", "windT"), ("water temperature", "waterT"))}
        few = {w: sum((now - t).total_seconds() / 3600 <= SOURCES["buoys"]["limit"] for t in ts) for w, ts in fresh.items()}
        newest = max((ts[0] for ts in fresh.values() if ts), default=None)
        judge("buoys", newest)
        if "buoys" in ok and min(few.values()) < FEW:
            ok.discard("buoys"); bad["buoys"] = None
            how["buoys"] = "few", ", ".join(f"{n} with {w}" for w, n in few.items())

    # radar and model: the grids in currents.json, one by one
    grids = [g for g in part(files.get("currents"), "grids", list) if isinstance(g, dict)]
    if grids:
        for key, mine, t in (("radar2", lambda g: g.get("name") == "2 km", "nowEnd"), ("radar6", lambda g: g.get("name") == "6 km", "nowEnd"),
                             ("model", lambda g: g.get("model") and not g.get("depthFt"), "run")):
            g = next(filter(mine, grids), None)
            if g is None: bad[key] = None
            elif key not in bad: judge(key, when(g.get(t)))
    # the current forecast is made from the radar: both grids out, or one out and the forecast only as old as it lets a grid be
    # (forecast_currents.py starts at the older grid's hour, up to 18 hours back), is the same problem
    radar = {"radar2", "radar6"} & set(bad)
    if not grids and len(radar) == 2 and "model" in bad and bad["model"] is None: del bad["model"]   # without the radar the whole currents file goes (check.py)
    if "curfc" in bad and (len(radar) == 2 or (radar and bad["curfc"] and (now - bad["curfc"]).total_seconds() / 3600 <= 20)): del bad["curfc"]

    # the satellites and the chart's buoys: the last full build's list, aged at the time of that build
    status = files.get("status"); looked = when(status.get("checked")) if isinstance(status, dict) else None
    full = when(part(stamps, "lanes", dict).get("full"))
    recent = lambda t: t is not None and dt.timedelta(minutes=-90) <= now - t <= dt.timedelta(hours=FULL_H)
    if recent(looked): ok.add("list")
    elif recent(full): bad["list"] = looked if looked and looked < now else None
    if recent(looked):
        st = part(status, "feeds", dict)
        for key, names in (("sharp", ("m_l3s",)), ("blend", ("m_mur",)), ("tuning", ("m_buoy",)), ("color", COLOR)):
            es = [part(st, n, dict) for n in names]
            got, last = [when(e.get("good")) for e in es], [t for e in es for t in [when(e.get("last"))] if t]
            if any(e.get("fails") and not g for e, g in zip(es, got)):
                bad[key] = None   # it fails, and there's no copy at all
                if key in ("blend", "tuning"): bad.pop("chart", None)
                continue
            if None in got: continue
            judge(key, min(got), looked)            # when the copy in use was downloaded (each file is needed)
            if key in ok and last:                  # it downloads, but holds nothing new
                ok.discard(key); judge(key, max(last), looked, OLD[key])
                if key in bad: how[key] = "stalled", ""
                if key == "sharp" and looked - max(last) > dt.timedelta(days=7): bad.pop("chart", None)   # check.py takes no such chart
            # without the blend or the buoys the chart can't be built: the same problem (without the sharp map it can: SFC_BLEND_FALLBACK)
            if key in ("blend", "tuning") and key in bad and key not in how and (looked - min(got)).total_seconds() / 3600 > SOURCES[key]["gone"]: bad.pop("chart", None)

    if "blend" in bad: bad.pop("baja", None); ok.discard("baja")   # the same NASA map

    kelp = files.get("kelp")
    if isinstance(kelp, dict): judge("kelp", when(kelp.get("built")))

    return bad, ok, how


# ---------- the words ----------
BOTH = "Once both radar grids are gone, all currents leave the map, NOAA's ocean model and the current forecast included."
LATER = "Nothing today. If this is still open in two days, ask Claude to check whether NOAA or NASA moved the file."
STALLED = {   # it downloads, but holds nothing new: what people see, what happens next, what to do
    "sharp": ("A chart from that day, with its date.", "It stays on that day until something newer arrives. After 7 days, no new chart passes the build's own check.", LATER),
    "blend": ("The chart, with its cloudy areas filled from that older map.", "It stays this way until something newer arrives. The Baja map uses this one too, and can leave the map.", LATER),
    "tuning": ("A chart tuned to those older readings.", "It stays this way until newer readings arrive.", SOURCES["tuning"]["do"]),
    "color": ("The color map from that day, with its date.", "It stays on that day until something newer arrives.", LATER),
    "counts": (SOURCES["counts"]["now"], "They stay until newer ones arrive. After about two and a half weeks without any, the fish counts leave the app.", SOURCES["counts"]["do"])}


def say(t):   # "Tue Dec 22, 5:15 PM", San Diego time
    t = t.astimezone(LA)
    return f"{t:%a %b} {t.day}, {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


low = lambda s: s if s.startswith(("NOAA", "NASA")) else s[0].lower() + s[1:]


def title(keys, since, how={}):
    s = SOURCES[keys[0]]; t = since.get(keys[0]); more = len(keys) - 1
    what = "can't be read" if keys[0] == "site" else "few are reporting" if keys[0] in how else "missing from the app"
    head = f"{s['name']}: " + (what if t is None else f"{s.get('since', 'nothing new since')} {t.astimezone(LA):%a %b} {t.astimezone(LA).day}")
    return head + (f" (and {more} more)" if more else "")


def words(keys, bad, now, how={}):
    """The message for keys. bad and how: everything assess found, since one source out changes what another's loss means."""
    out = []
    for key in keys:
        s, t = SOURCES[key], bad.get(key)
        kind, detail = how.get(key, ("", ""))
        sees, then, do = s["now"], s["then"], s["do"]
        if t: age = (now - t).total_seconds() / 3600; age = f"{age:.0f} hours" if age < 72 else f"{age / 24:.0f} days"
        if kind == "few":
            stopped = f"Few buoys and stations have a reading from the last {s['limit']} hours: {detail}. On an ordinary day about 20 have each."
            sees, then = "Only the stations still reporting. The others are left out.", "It stays this way until they report again."
        elif key == "counts" and kind:
            day = f"{t.astimezone(LA):%a %b} {t.astimezone(LA).day}"
            stopped = f"Neither count site could be read, and the newest counts are from {day}." if kind == "refused" else f"At least one count site answers, but the newest counts are from {day}."
            sees, then, do = STALLED[key]
            if detail == "held": then = "They stay, each with its date, until " + ("a site answers." if kind == "refused" else "a new file passes the build's own check.")
        elif kind == "stalled":
            stopped = f"The files arrive, but hold nothing newer than {say(t)} ({age})."
            sees, then, do = STALLED[key]
        elif t is None and key == "site":
            stopped, sees = "The app's data files can't be read from the site.", s["none"]
        elif t is None:
            stopped, sees, then = f"{s['name']}: it's missing from the app's files.", s.get("none") or "Nothing. It isn't in the app now.", "It comes back with the next build that can get it."
            if key in ("radar2", "radar6") and {"radar2", "radar6"} <= set(bad): then = BOTH
        else:
            stopped = f"{s.get('what') or 'Nothing new for ' + low(s['name'])} since {say(t)} ({age})."
            if key in ("radar2", "radar6") and {"radar2", "radar6"} <= set(bad): then = "that grid leaves the map. " + BOTH
            if s["gone"]:
                end = t + dt.timedelta(hours=s["gone"])
                then = f"The last copy ran out {say(end)}: {then}" if end <= now else f"If nothing new comes by {say(end)}, {then}"
        out.append(f"### {s['name']}\n\n**What stopped:** {stopped}\n\n**What people see now:** {sees}\n\n**What happens next:** {then}\n\n**What to do:** {do}")
    more = ", unless every station stops" if any(how.get(k, ("",))[0] == "few" for k in keys) else ""
    return "\n\n".join(out) + (f"\n\n---\nTimes are Pacific. This is the only message about this{more}. It closes by itself after {OVER_H} hours of working data. "
                               "Close it yourself to hear nothing more about it, including when it's fixed.")


# ---------- remembering, in the issues themselves ----------
iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ") if t else None


def memory(issue):
    """The sources this issue is about, or None when it isn't one of ours."""
    if not isinstance(issue, dict) or "pull_request" in issue or (issue.get("user") or {}).get("login") != BOT: return None
    m = MARK.findall(issue.get("body") or "")
    try: d = json.loads(m[-1]) if m else None
    except ValueError: return None
    if not isinstance(d, dict) or not d or any(k not in SOURCES or not isinstance(v, dict) for k, v in d.items()): return None
    return d


def with_memory(text, mem): return MARK.sub("", text).rstrip() + "\n\n<!-- data-watch v1 " + json.dumps(mem, separators=(",", ":")) + " -->"


def plan(now, bad, ok, issues, how={}):
    """(changes to our issues [(number, body fields)], the sources to say something new about)."""
    ours = sorted(((i, m) for i in issues for m in [memory(i)] if m), key=lambda x: -x[0]["number"])
    changes, held = [], set()
    for issue, mem in ours:
        text, before = issue["body"], json.dumps(mem)
        for key, st in mem.items():
            if st.get("done"): continue
            if not (st.get("few") and key in bad and key not in how): held.add(key)   # (said as "few", now a full stop: that is news)
            if key not in ok: st["ok"] = None   # out, or can't be judged
            else:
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
                                           headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
                with urllib.request.urlopen(r, timeout=30) as f: return json.loads(f.read())
            except Exception:  # noqa: BLE001
                if attempt == 2 or method == "POST": raise
                time.sleep(5 * (attempt + 1))
    return call


def report(now, bad, ok):
    for key, s in SOURCES.items():
        t = bad.get(key)
        print(f"{'STOPPED' if key in bad else 'ok     ' if key in ok else '?      '} {s['name']}" + (f": {f'since {say(t)}' if t else 'missing, or too little of it'}" if key in bad else "" if key in ok else ": can't be judged this time, or follows from another"))


def loud(start, new, bad, how):
    """Whether a message GitHub won't take should fail the run (its own email then goes out): at the check that finds the problem, then once a
    day (15 UTC, as the timer check does), not every 3 hours. start: when this check began."""
    limit = lambda k: OLD[k] if how.get(k, ("",))[0] == "stalled" else SOURCES[k]["limit"]
    half = 3 <= start.hour < 6   # (a missing source has no time to count from: twice a day)
    just = lambda k: k in bad and (half if bad[k] is None else (start - bad[k]).total_seconds() / 3600 <= limit(k) + 7)   # (3 hours between checks, 3 between full builds)
    return 15 <= start.hour < 18 or any(just(k) for k in new)


def refusing(f):
    """The fish count sites of landings.json when each one is marked as not read; [] otherwise."""
    srcs = f.get("srcs") if isinstance(f, dict) else None
    srcs = [x for x in srcs if isinstance(x, dict)] if isinstance(srcs, list) else []
    return srcs if srcs and all(x.get("stale") is True for x in srcs) else []


def newer(key, bad, before, files, how={}):
    """Whether a build that makes this source has run since the first look: one failed build isn't a stopped source. A source that is only
    old needs none, its age says it. The fish count sites are read at most every 2 hours: both refusing once isn't enough, a later read must too
    (the file says since when each refuses and when it was last asked, or a later file says it for them)."""
    if key in how and how[key][0] == "refused":
        if (s := refusing((files or {}).get("landings"))) and all(when(x.get("since")) and when(x.get("tried")) and when(x["tried"]) > when(x["since"]) for x in s): return True
        a, b = (when(((f or {}).get("landings") or {}).get("built")) for f in (before, files))
        return bool(a and b and b > a)
    if bad[key] is not None or key == "site": return True
    lane = ("full",) if key in FULL else ("full", "hourly", "quick") if key == "buoys" else ("full", "hourly")
    a, b = (max((t for n in lane for t in [when((((f or {}).get("stamps") or {}).get("lanes") or {}).get(n))] if t), default=None) for f in (before, files))
    return bool(b and (a is None or b > a))


def tell(now, files, api, repo, owner, again=None):
    """One check. again: waits, then returns (now, files) for another look at a new problem. 0, or 1 when there was something to say and
    GitHub didn't take it (loud)."""
    path = f"/repos/{repo}/issues"; new, start = None, now
    bad, ok, how = assess(now, files); report(now, bad, ok)
    try:
        read = lambda: (lambda x: x if isinstance(x, list) else [])(api("GET", path + "?state=all&creator=github-actions%5Bbot%5D&sort=created&direction=desc&per_page=100"))
        changes, new = plan(now, bad, ok, read(), how); first, wait = files, []
        for n in range(LOOKS if again else 0):
            if not new or (n and not wait): break
            print(f"New: {', '.join(new)}. Another look in {AGAIN_S // 60} minutes, before anything is said."); seen = set(new)
            now, files = again(); bad, ok, how = assess(now, files); report(now, bad, ok)
            changes, new = plan(now, bad, ok, read(), how); new = [k for k in new if k in seen]
            wait = [k for k in new if not newer(k, bad, first, files, how)]
            if len(wait) < len(new): break   # what is sure is said now; the rest starts again at the next check
        if wait: print(f"No build has tried again yet: {', '.join(wait)}. Left for the next check."); new = [k for k in new if k not in wait]
        if new:
            mem = {k: {"since": iso(bad[k]), "ok": None, "done": False, **({"few": True} if how.get(k, ("",))[0] == "few" else {})} for k in new}
            made = api("POST", path, {"title": title(new, bad, how), "body": with_memory(words(new, bad, now, how), mem), "assignees": [owner]})
            print(f"issue {made.get('number')}: opened for {', '.join(new)}")
        else: print("Nothing new to say.")
    except Exception as e:  # noqa: BLE001
        what = f"GitHub didn't take it ({type(e).__name__}: {e})"
        if not bad: print(f"::warning::{what}; nothing needed saying."); return 0
        fail = loud(start, new if new is not None else list(bad), bad, how)
        print(f"::{'error' if fail else 'warning'}::{what}. Stopped now: {'; '.join(low(SOURCES[k]['name']) for k in bad)}."); return int(fail)
    for number, body in changes:   # after the new message, and each on its own: one refusal doesn't stop the rest, and the next check does it again
        try: api("PATCH", f"{path}/{number}", body); print(f"issue {number}: {'closed' if body.get('state') else 'noted'}")
        except Exception as e: print(f"::warning::issue {number} couldn't be updated ({type(e).__name__}: {e}); the next check tries again")  # noqa: BLE001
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
        bad, ok, how = assess(now, fetch(lanes.live_base(env), now=now)); report(now, bad, ok)
        if bad: ks = [k for k in SOURCES if k in bad]; print("\nIt would say:\n\n" + title(ks, bad, how) + "\n\n" + words(ks, bad, now, how))
        return 0
    repo = env["GITHUB_REPOSITORY"]; api, owner = github(env["GITHUB_TOKEN"]), repo.split("/")[0]
    if cmd == "trial": return trial(api, repo, owner, now)
    saving = env.get("SFC_PRIVATE_COPY") == "1" or env.get("SFC_LAST") == "private"
    read = lambda t: {**fetch(last_copy(env), now=t), "saves": saves(api, repo) if saving else [], "copy": copied(env), "open": open_stamps(env, t), "saving": saving}
    def again(): time.sleep(AGAIN_S); t = dt.datetime.now(dt.timezone.utc); return t, read(t)
    files = read(now); code = tell(now, files, api, repo, owner, again)
    # saving is on and nobody could see it stop: a red run, which GitHub emails, once a day (GitHub starts a run up to a few hours late)
    daily = lanes.ALERT_HOUR_UTC <= now.hour < lanes.ALERT_HOUR_UTC + 3
    if env.get("SFC_PRIVATE_COPY") == "1" and files["saves"] is None and daily: print("::error::Whether the private copy is being saved can't be seen (above). Tell Claude today."); return 1
    if daily and files["copy"] == {}: time.sleep(60); last_copy(env); files["copy"] = copied(env)   # (a storage out for a moment is no news)
    if daily and files["copy"] == {}: print("::error::The paid app's private copy can't be read, so its age isn't known. Tell Claude today."); return 1
    # a build that couldn't read its past days, kelp or accuracy scores goes on with the last ones; for an hour that is fine, for a day somebody has to look
    carried = (files["copy"] or {}).get("carried"); long = [k for k, t in (carried if isinstance(carried, dict) else {}).items() if k in KEPT and (when(t) or now) < now - dt.timedelta(hours=24)]
    if daily and long: print(f"::error::For more than a day no build could read this, so the paid app goes on with an older copy: {', '.join(KEPT[k] for k in long)}. Tell Claude today."); return 1
    return code


if __name__ == "__main__":
    sys.exit(main())
