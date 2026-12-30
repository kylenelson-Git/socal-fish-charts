"""High and low tides for every station the app uses (web/data/tides.json), so phones don't ask NOAA for them and tides work for months
with no signal (the requirement: "The tide file", Dec 25, 2026). Tested by tools/test_tide_file.py.

NOAA CO-OPS tide predictions, the same highs and lows the app has always asked for (feet above mean lower low water), from 2 days back to
120 days ahead. A prediction doesn't change, so a station is asked for again only when its table reaches less than 113 days ahead: 25
requests a week. Every other build sends the last file out as it is, from the live site or the copy kept from run to run (in/tides.json).
A station that fails, or whose new table lacks a high or low the last one had, keeps its last good table, and nothing is asked again for 20 hours, whatever went wrong; "not allowed" (403), "too many"
(429) or three failures in a row stop the asking at once. The stations that failed are asked last the next time, so they never use up the others' turn. The file is written before the first request and after each answer, so a build that is
stopped half way, or a slow NOAA (three minutes at most), loses neither what came in nor the time of asking.

The file: { v: 1, built, tried, failed, st: { station: [from, to, first, [t, h, t, h, ...]] } }
  failed     the stations whose last answer was no good (left out when there are none)
  from, to   whole minutes since 1970, world time: the table holds every high and low between the two
  first      1: the first one is a high, 0: a low. They take turns
  t, h       whole minutes since the one before (the first: since from), and thousandths of a foot, as NOAA gives them
"""
import datetime as dt, json, os, sys, time, urllib.error, urllib.request
import lanes, polite   # (lanes.live_base(): where the last published copy is read)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT, KEPT = os.path.join(HERE, "..", "web", "data", "tides.json"), os.path.join(HERE, "in", "tides.json")
API = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
# web/app.js TIDE_ST, the same stations (the test compares the two lists)
STATIONS = ("9410580", "TWC0419", "9410230", "TWC0413", "TWC0405", "9410120", "9410079", "9410092", "9410032", "TWC0463", "9410068", "9410660", "9410840",
            "9411065", "9411340", "9410971", "9410962", "9410988", "TWC0403", "TWC0401", "TWC0399", "TWC0397", "TWC0389", "9507601", "TWC0387")
BACK, AHEAD, AGAIN = 2, 120, 113   # days: what a table covers, and the reach under which its station is asked again
WAIT_H, APART_S, IN_A_ROW, ALL_S = 20, 1.0, 3, 180   # ALL_S: seconds for all of them, less than the step's own limit
GAP_MIN, LOW_FT, HIGH_FT = 18 * 60, -10, 30   # the longest time between a high and a low (17.2 hours in the saved tables), and the heights that can be right (the upper Gulf's reach 20 feet)
EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
minutes = lambda t: int((t - EPOCH).total_seconds() // 60)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")


def events(table):
    """[(minute since 1970, feet, "H" or "L")] of one station's table; ValueError for one that can't be right."""
    if not (isinstance(table, list) and len(table) == 4): raise ValueError("not a table")
    a, b, first, d = table
    if not (all(type(x) is int for x in (a, b, first)) and first in (0, 1) and isinstance(d, list) and d and len(d) % 2 == 0 and all(type(x) is int for x in d)): raise ValueError("not whole numbers")
    out, t = [], a
    for i in range(0, len(d), 2):
        if not (0 if i == 0 else 1) <= d[i] <= GAP_MIN: raise ValueError(f"{d[i]} minutes between two tides")
        t += d[i]; ft = d[i + 1] / 1000
        if not LOW_FT <= ft <= HIGH_FT: raise ValueError(f"a height of {ft} feet")
        out.append((t, ft, "H" if (i // 2) % 2 != first else "L"))
    if not 0 <= b - t <= GAP_MIN: raise ValueError("the table doesn't reach its end")
    return out


def table(raw, begin):
    """One station's table from NOAA's answer to url(station, begin); ValueError when anything about it can't be right."""
    j = json.loads(raw); p = j.get("predictions") if isinstance(j, dict) else None
    if not p: raise ValueError((j.get("error") or {}).get("message") or "no predictions" if isinstance(j, dict) else "no predictions")
    if any(x["type"] not in ("H", "L") for x in p) or any(x["type"] == y["type"] for x, y in zip(p, p[1:])): raise ValueError("highs and lows don't take turns")
    a, d = minutes(begin), []; at = a
    for x in p:
        t = minutes(dt.datetime.strptime(x["t"], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)); d += [t - at, round(float(x["v"]) * 1000)]; at = t
    out = [a, a + (BACK + AHEAD) * 1440, int(p[0]["type"] == "H"), d]; events(out)
    return out


def lost(old, new):
    """How many highs and lows of the last good table the new one lacks, on the days both cover. A low and the high after it can be missing with the rest still
    taking turns and no wait too long, and a prediction doesn't go away. (Worked out again, NOAA's times may move some minutes: up to 90 count as the same, so within 90
    of the new table's own two ends one may have moved out of it.)"""
    a, b = new[0] + 90, new[1] - 90; there = events(new)
    return sum(1 for t, _, k in events(old) if a <= t <= b and not any(x[2] == k and abs(x[0] - t) <= 90 for x in there))


def url(station, begin):
    return (f"{API}?product=predictions&application=SaltwaterDashboard&begin_date={begin:%Y%m%d}&range={(BACK + AHEAD) * 24}&datum=MLLW"
            f"&station={station}&time_zone=gmt&units=english&interval=hilo&format=json")


def when(x):
    """The time in one of the file's own marks, or None."""
    try: t = dt.datetime.fromisoformat(x.replace("Z", "+00:00")); return t if t.tzinfo else None
    except Exception: return None  # noqa: BLE001


def read(raw, now):
    """(the good tables that still reach 2 days on, when NOAA was last asked, the stations that failed then) of a file's text; nothing from one that can't be read."""
    try: j = json.loads(raw); st = j["st"] if j["v"] == 1 else {}
    except Exception: return {}, None, []  # noqa: BLE001
    good = {}
    for s in STATIONS:
        try:
            events(st[s])
            if st[s][1] > minutes(now + dt.timedelta(days=2)): good[s] = st[s]   # (a day more than check.py asks for)
        except Exception: continue  # noqa: BLE001
    tried, failed = when(j.get("tried")), j.get("failed")
    return good, tried if tried and tried <= now + dt.timedelta(minutes=15) else None, [s for s in STATIONS if s in failed] if isinstance(failed, list) else []


def ask_noaa(u):
    with urllib.request.urlopen(urllib.request.Request(u), timeout=30) as r: return r.read()


def live_copy():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    try:
        with urllib.request.urlopen(lanes.live_base() + "data/tides.json", timeout=60) as r: return r.read()
    except Exception: return None  # noqa: BLE001


def from_disk(path):
    try: return open(path, "rb").read()
    except OSError: return None


def write(raw, *paths):   # all of it or none: a build stopped in the middle of writing leaves the last one
    for p in paths:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".new", "wb") as f: f.write(raw)
        os.replace(p + ".new", p)


def main(now=None, ask=ask_noaa, live=live_copy, sleep=time.sleep, clock=time.monotonic, out=OUT, kept=KEPT):
    now = now or dt.datetime.now(dt.timezone.utc)
    begin = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(days=BACK)
    have, tried, failed, raws = {}, None, [], [live(), from_disk(kept)]   # of the two copies, each station's longer table and the later time of asking, with who failed then
    for raw in raws:
        good, t, f = read(raw, now)
        for s, x in good.items():
            if s not in have or x[1] > have[s][1]: have[s] = x
        if t and (tried is None or t > tried): tried, failed = t, f
    due = [s for s in STATIONS if s not in have or have[s][1] < minutes(now + dt.timedelta(days=AGAIN))]
    due.sort(key=lambda s: s in failed)   # (the rest stay in their order)
    asked = new = row = 0

    def save(raw=None):
        raw = raw or json.dumps({"v": 1, "built": iso(now), "tried": iso(tried) if tried else None, **({"failed": failed} if failed else {}), "st": {s: have[s] for s in STATIONS if s in have}}, separators=(",", ":")).encode()
        write(raw, *([kept, out] if have else [kept]))
    if due and (tried is None or now - tried >= dt.timedelta(hours=WAIT_H)):
        tried, end = now, clock() + ALL_S
        save()
        for s in due:
            if asked: sleep(APART_S)
            if clock() > end: print("tides: NOAA is slow: no more requests until tomorrow"); break
            asked += 1
            try:
                x = table(ask(url(s, begin)), begin); gone = lost(have[s], x) if s in have else 0
                if gone: raise ValueError(f"{gone} highs and lows of the last table are missing")
                have[s] = x; new += 1; row = 0; failed = [f for f in failed if f != s]; save()
            except Exception as e:  # noqa: BLE001
                row += 1; print(f"tides: {s}: {type(e).__name__}: {e}; its last good table stays")
                if s not in failed: failed = [f for f in STATIONS if f in failed or f == s]; save()
                if getattr(e, "code", None) in (403, 429) or row >= IN_A_ROW: print("tides: no more requests until tomorrow"); break
    else:   # as it was, to the byte, when one of the two copies holds all of it
        save(next((raw for raw in raws if raw and have and read(raw, now) == (have, tried, failed) and len(json.loads(raw)["st"]) == len(have) and when(json.loads(raw).get("built"))), None))
    if have:
        print(f"tides.json: {len(have)} of {len(STATIONS)} stations, through {iso(EPOCH + dt.timedelta(minutes=min(x[1] for x in have.values())))[:10]} at least; NOAA asked {asked} times, {new} new")
    else: print("::warning::tides.json: no station's table this run, so it stays out and phones ask NOAA")
    return 0


if __name__ == "__main__":
    polite.install()   # who we are, and the count
    sys.exit(main())
