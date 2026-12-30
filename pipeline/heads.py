"""Writes the app's "Heads up" lines: plain sentences for when a feed is older than it should be.

Run after the water build, whether it worked or not:
    python3 heads.py            the build worked (some feeds may be last good copies: fetch.py's settle())
    python3 heads.py --failed   the build failed and the live app.json was reused

Reads fetch_report.json and in/status.json (both from fetch.py) and puts into ../web/data/app.json:
    heads   a list of sentences; empty when everything downloaded fresh
    asof    when the chart's data is from: now, or the download time of the oldest last-good copy it was built from
            (a copy's line names that download and, when known, the copy's newest observation, apart)
            (left alone with --failed: the reused chart keeps its own time)
A feed NOAA's servers have answered "unknown datasetID" or "not found" for since 36 hours ago is called out as possibly
retired or renamed. Also writes ../web/data/status.json (the same facts, for looking at from outside).
The wind forecast (../web/data/wind.json, after check.py) gets a line too when it is a last good copy or missing (Dec 13, 2026).
"""
import datetime as dt, json, os, sys
from zoneinfo import ZoneInfo

NOW = dt.datetime.now(dt.timezone.utc)
LA = ZoneInfo("America/Los_Angeles")
NAMES = {"m_l3s": "the sharp satellite temperature map (NOAA ACSPO)", "m_mur": "the gap-free temperature blend (NASA MUR)",
         "m_buoy": "the buoy readings (NOAA NDBC)", "chl": "the water color map (Sentinel-3)"}
CHL = ("m_S3A", "m_S3B", "olci_S3A", "olci_S3B")
VIIRS = ("v_N20", "v_N21", "v_AQ")   # afternoon gap fill for the water color (NOAA-20/21 VIIRS, Aqua MODIS): in status.json,
                                    # but no heads-up line (the map works without them)
RETIRED_H = 36
MAX_COPY_H = 72   # fetch.py's MAX_AGE_H for the sharp map: past it, a build with SFC_BLEND_FALLBACK=1 uses the blend and buoys alone
# v0.18.4: a feed can download without a hitch and still be stuck: the server answers, but with the same old data (NOAA's afternoon passes
# stopped on Dec 2, 2026 and counted as fresh for days). fetch.py records each file's newest observation as "last"; past these ages it is called out.
# The satellite maps normally run 1.5 to 2.5 days behind, the water color 2 to 3, the buoys an hour.
OLD_H = {"m_l3s": 84, "m_mur": 84, "m_buoy": 6, "chl": 120}

def when(s):
    try: return dt.datetime.strptime(s, "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError): return None
def say(t):   # "Fri Dec 4, 6 PM" in San Diego time
    t = t.astimezone(LA); return f"{t.strftime('%a %b')} {t.day}, {t.hour % 12 or 12}{':%02d' % t.minute if t.minute else ''} {'AM' if t.hour < 12 else 'PM'}"
def hours(t): return (NOW - t).total_seconds() / 3600
def obs(s):   # fetch_report's "last", "2026-12-06T12:00:00Z"
    try: return dt.datetime.strptime(s[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError): return None

# Hours: a VIIRS/Aqua file whose newest observation is older than this is stale even when the download answered 200 (Dec 15, 2026).
# Their maps normally run 1.5 to 2.5 days behind; NOAA's VIIRS stalled on Dec 2 and still downloaded fine.
VIIRS_OLD_H = 120
def feeds_now(env=os.environ):
    """The feeds status.json lists: without Aqua when it isn't asked for (SFC_AQUA=0, fetch.py)."""
    return tuple(f for f in ("m_l3s", "m_mur", "m_buoy") + CHL + VIIRS if f != "v_AQ" or env.get("SFC_AQUA", "1").strip() != "0")

def feed_entry(f, status, report):
    """One feed's line in status.json. For the afternoon satellites the data's age is judged apart from the HTTP success."""
    r = report.get(f, {})
    e = {k: v for k, v in status.get(f, {}).items() if k in ("good", "tried", "fails", "unknownSince", "error")}
    old = f in VIIRS and (lambda t: t is not None and hours(t) > VIIRS_OLD_H)(obs(r.get("last")))
    if r.get("stale") or old: e["stale"] = True
    if r.get("last"): e["last"] = r["last"]
    if r.get("via"): e["via"] = r["via"]
    return e

def lines(report, status, failed):
    """The sentences, most important first, and the time of the oldest last-good copy in use (or None)."""
    out, oldest = [], None
    groups = [("m_l3s", ("m_l3s",)), ("m_mur", ("m_mur",)), ("m_buoy", ("m_buoy",)), ("chl", CHL)]
    for key, feeds in groups:
        name = NAMES[key]; Name = name[0].upper() + name[1:]
        # a last good copy: "from" is when it was downloaded (status good), "last" its newest observation (fetch.check). Both are
        # named, apart; with no "last" the line gives the download alone and never guesses an observation time (Dec 16, 2026).
        copies = [(when(report[f].get("from")), obs(report[f].get("last"))) for f in feeds if report.get(f, {}).get("stale")]
        copies = [c for c in copies if c[0]]
        stale = [c[0] for c in copies]
        unk = [when(status.get(f, {}).get("unknownSince")) for f in feeds if status.get(f, {}).get("unknownSince")]
        unk = [t for t in unk if t]
        if key == "m_mur" and report.get("m_mur", {}).get("via") and not stale: unk = []   # NASA's own copy (mur_nasa.py): the same map from its maker, nothing to say unless it is old
        missing = any(not report.get(f, {}).get("ok") for f in feeds) if report else False
        dl, seen = min(copies, key=lambda c: c[0]) if copies else (None, None)
        kept = f" The chart is using the last good copy, from the {say(dl)} download{f' (newest observation {say(seen)})' if seen else ''}." if copies else ""
        if stale and key != "chl": oldest = min([min(stale)] + ([oldest] if oldest else []))
        if key == "m_l3s" and report.get("blend_only") and not failed:   # SFC_BLEND_FALLBACK: built without the sharp map (fetch.py)
            good = when(status.get("m_l3s", {}).get("good"))
            out.append(f"No sharp satellite map{f' since {say(good)}' if good else ''}: NOAA’s server hasn’t delivered it and the last copy "
                       f"is over {MAX_COPY_H} hours old. This chart is NASA’s smoother gap-free blend tuned to the buoys, so temperature breaks "
                       f"aren’t drawn and it’s less sure away from the buoys.")
        elif key == "chl" and report.get("chl_alone") and not failed:   # fetch.py: no Sentinel-3 copy young enough, NOAA-21 stands alone
            day = report["chl_alone"].get("day")   # the newest day in the map itself (main)
            out.append(f"Sentinel-3’s water color isn’t arriving, so this map uses the {report['chl_alone']['by']} satellite alone{f' (newest look {day})' if day else ''}. Its colors use an estimated calibration.")
        elif key == "chl" and missing and not failed:   # a required Sentinel-3 file is missing: the build skips the color map
            # (chl_ok false, no in/CHL_OK in daily.yml), so a kept copy or an unknown dataset elsewhere can't be what's shown (Dec 16, 2026)
            out.append(f"{Name} didn’t download, and there’s no recent copy to fall back on, so it’s missing today.")
        elif key == "m_l3s" and report.get("m_l3s", {}).get("via") and not report["m_l3s"].get("nasa_first") and not stale and not failed:   # l3s_nasa.py: the same NOAA map from NASA's archive
            new = obs(report["m_l3s"].get("last"))
            out.append(f"NOAA’s server isn’t delivering its newest sharp temperature map, so this chart uses NASA’s copy of the same map{f' (newest day {new:%a %b} {new.day})' if new else ''}.")
        elif unk:
            h = hours(min(unk))
            if h >= RETIRED_H: out.append(f"NOAA’s servers haven’t listed {name} for {h:.0f} hours. It may have been retired or renamed, and the chart will need an update to follow it.{kept}")
            else: out.append(f"NOAA’s servers aren’t listing {name} right now (since {say(min(unk))}). That usually clears up within hours.{kept}")
        elif stale: out.append(f"{Name} didn’t download this time.{kept}")
        elif missing and failed: out.append(f"{Name} didn’t download, and there’s no recent copy to fall back on.")
        else:
            newest = [t for t in (obs(report.get(f, {}).get("last")) for f in feeds) if t]
            if newest and hours(max(newest)) > OLD_H[key]:
                h = hours(max(newest)); age = f"{h:.0f} hours" if h < 48 else f"{h / 24:.0f} days"
                out.append(f"{Name}: nothing new since {say(max(newest))} ({age}). The servers are answering, but with old data.")
    if failed: out.insert(0, "Today’s chart couldn’t be built, so this is the last good one.")
    return out, oldest

WIND_OLD_H = 6   # wind.json is rebuilt every build (about every 2 hours); a copy older than this is called out even when not marked kept

def wind_lines(wind):
    """The wind forecast's line: [] when it was built this run, one sentence when it is a last good copy (wind.py's or check.py's,
    marked "kept", or simply old) or missing."""
    if not wind: return ["The wind forecast didn’t download this time, and there’s no recent copy to fall back on, so the Wind map’s forecast is missing for now."]
    try: built = dt.datetime.fromisoformat(wind["built"])
    except (KeyError, TypeError, ValueError): return ["The wind forecast couldn’t be read this time, so the Wind map’s forecast is missing for now."]
    if not wind.get("kept") and hours(built) <= WIND_OLD_H: return []
    try: end = f" It runs to {say(dt.datetime.fromisoformat(wind['t'][-1]))}."
    except (KeyError, IndexError, TypeError, ValueError): end = ""
    return [f"The wind forecast didn’t download this time. The Wind map is using the last good copy, from {say(built)}.{end}"]

def main():
    failed = "--failed" in sys.argv[1:]
    def load(p, d):
        try: return json.load(open(p))
        except (OSError, ValueError): return d
    report, status = load("fetch_report.json", {}), load("in/status.json", {})
    if report.get("run_utc") and (when(report["run_utc"]) is None or hours(when(report["run_utc"])) > 3): report = {}   # a report left over from an older run says nothing about this one
    if report.get("chl_alone"):
        days = ((load("../web/data/app.json", None) or {}).get("chl") or {}).get("days")
        if days: report["chl_alone"]["day"] = days[-1]
        else: report.pop("chl_alone")   # big_chl.py couldn't make the map after all
    heads, oldest = lines(report, status, failed)
    wind = load("../web/data/wind.json", None)
    heads += wind_lines(wind)
    path = "../web/data/app.json"
    app = load(path, None)
    if app is None: print("heads.py: no app.json to write to"); return
    app["heads"] = heads
    if not failed: app["asof"] = (oldest or NOW).strftime("%Y-%m-%dT%H:%MZ")
    json.dump(app, open(path, "w"), separators=(",", ":"))
    feeds = {f: feed_entry(f, status, report)
             for f in feeds_now()}
    wst = {"built": wind.get("built"), **({"kept": wind["kept"]} if wind.get("kept") else {})} if isinstance(wind, dict) else {"missing": True}
    json.dump({"checked": NOW.strftime("%Y-%m-%dT%H:%MZ"), "built": not failed, "heads": heads, "feeds": feeds, "wind": wst}, open("../web/data/status.json", "w"), indent=1)
    print(f"heads.py: {len(heads)} heads-up line(s){'; chart data as of ' + app.get('asof', '?') if app.get('asof') else ''}")
    for h in heads: print("  -", h)

if __name__ == "__main__":
    main()
