"""Live bait at the bait barges (web/data/bait.json).

Source: Everingham Bros. Bait Co.'s public bait report, a Google Sheet they publish on baitbarge.com/bait-report for their San Diego
Bay, Mission Bay and Dana Point Harbor barges. Read with the rest of the data (every couple of hours), so phones don't contact Google,
and the app always shows the barge's own "as of" time and links to the official report: bait can change many times a day.
"""
import csv, datetime as dt, io, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo
import throttle

OUT = "../web/data/bait.json"
SHEET = ("https://docs.google.com/spreadsheets/d/e/2PACX-1vSdG-EL9GxlkGH9N26rWvrbzHmXuIeNz1fsI9xGgmdNrqY70tlkIhl-Voh5mMEogdHUh21mKW88dXys"
         "/pub?gid=1941792441&single=true&output=csv")
UA = "socal-fish-charts (github.com/kylenelson-Git/socal-fish-charts)"
TZ = ZoneInfo("America/Los_Angeles")
# barge positions from baitbarge.com/locations (boat access only, open 24/7 except Christmas)
BARGES = [
    {"id": "sd", "match": "san diego", "name": "San Diego Bay bait barge", "port": "Point Loma", "lat": 32 + 41.719 / 60, "lon": -(117 + 14.302 / 60)},
    {"id": "mb", "match": "mission bay", "name": "Mission Bay bait barge", "port": "Mission Bay", "lat": 32 + 45.720 / 60, "lon": -(117 + 14.298 / 60)},
    {"id": "dp", "match": "dana point", "name": "Dana Point bait barge", "port": "Dana Point Harbor", "lat": 33 + 27.495 / 60, "lon": -(117 + 41.442 / 60)},
]
clean = lambda s: re.sub(r"\s+", " ", (s or "").replace("*", "")).strip()


def asof_iso(txt, now):   # "12/5 - 8:45a" -> ISO time in San Diego (the year it most likely was)
    m = re.search(r"(\d{1,2})/(\d{1,2})\D+(\d{1,2}):(\d{2})\s*([ap])", txt or "", re.I)
    if not m: return None
    mo, d, h, mi, ap = int(m[1]), int(m[2]), int(m[3]) % 12, int(m[4]), m[5].lower()
    h += 12 if ap == "p" else 0
    year = now.year - (1 if mo > now.month + 1 else 0)
    try: return dt.datetime(year, mo, d, h, mi, tzinfo=TZ).isoformat(timespec="seconds")
    except ValueError: return None


def parse(text, now):
    rows = [[clean(c) for c in r] for r in csv.reader(io.StringIO(text))]
    head = next((i for i, r in enumerate(rows) if sum("barge" in c.lower() for c in r) >= 2), None)
    if head is None: raise ValueError("no barge names in the sheet")
    serve = next(i for i, r in enumerate(rows) if i > head and any(c.lower().startswith("currently serving") for c in r))
    stop = next((i for i, r in enumerate(rows) if i > serve and any("monitor" in c.lower() or c.lower().startswith("as of") for c in r)), len(rows))
    asof = next((r for r in rows[serve:] if any(c.lower().startswith("as of") for c in r)), [])
    out = []
    for b in BARGES:
        col = next((j for j, c in enumerate(rows[head]) if b["match"] in c.lower()), None)
        if col is None: continue
        bait = [rows[i][col] for i in range(serve + 1, stop) if col < len(rows[i]) and rows[i][col]]
        when = asof[col + 1] if col + 1 < len(asof) else ""
        out.append({**{k: v for k, v in b.items() if k != "match"}, "lat": round(b["lat"], 5), "lon": round(b["lon"], 5),
                    "bait": bait[:4], "asof": when, "asofIso": asof_iso(when, now)})
    if not out or not any(b["bait"] for b in out): raise ValueError("no bait listed")
    note = next((clean(c) for r in rows[stop:] for c in r if "change" in c.lower()), "")
    return out, note


def live_copy():
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, name = repo.split("/", 1)
    try:
        with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{name}/data/bait.json", timeout=60) as r: return r.read()
    except Exception:  # noqa: BLE001
        return None


def main():
    now = dt.datetime.now(TZ)
    old = live_copy()
    if old and throttle.reuse(old, "barges", OUT, "bait"): return     # at most one fetch every 2 hours (throttle.py)
    try:
        with urllib.request.urlopen(urllib.request.Request(SHEET, headers={"User-Agent": UA}), timeout=60) as r:
            barges, note = parse(r.read().decode("utf-8", "replace"), now)
    except Exception as e:  # noqa: BLE001
        print(f"bait: report unavailable ({e})")
        if old: open(OUT, "wb").write(old); print("bait: kept the last copy from the live site (the app shows its time)"); return
        sys.exit(1)
    res = {"built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "source": "Everingham Bros. Bait Co.",
           "url": "https://baitbarge.com/bait-report", "phone": "(619) 477-2248", "insta": "https://www.instagram.com/everinghambaitbarge/",
           "note": note or "Bait can change many times a day; what's at the barge may differ from the report.", "barges": barges}
    json.dump(res, open(OUT, "w"), separators=(",", ":"))
    print("bait.json: " + "; ".join(f"{b['name']}: {', '.join(b['bait']) or 'nothing listed'} (as of {b['asof']})" for b in barges))


if __name__ == "__main__":
    main()
