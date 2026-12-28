"""The 2-hour pace for the two outside sites that haven't given written permission for hourly reads (Dec 12, 2026):
the landings' fish counts (landings.py: Sportfishing Report / Fish Reports Network pages) and the bait report (bait.py: Everingham Bros.).

The rest of the data rebuilds every hour; these two are fetched at most once every 2 hours. When the copy already on the live site was
built under MIN_GAP_MIN minutes ago, the build reuses it as it is (its own "built" time stays; it is never stamped as fresh) and says
so in one log line. A copy that is missing, unreadable, without a "built" time, with a "built" time in the future (a clock that
disagrees) or older than the gap means: fetch, as before. (A count site that refuses is asked less often still: landings.py.) Nothing here can fail a build.

When Kyle has the sites' written permission, set MIN_GAP_MIN to 0 (or remove the call in the two scripts).
"""
import datetime as dt, json

MIN_GAP_MIN = 110      # 2 hours less the timer's slack (the hourly build lands a few minutes either side of the hour)


def young_built(raw, need, now=None, gap=MIN_GAP_MIN):
    """The copy's "built" time (a UTC datetime) when `raw` (bytes or text of the live copy) is a readable file with the key `need`
    and was built from 0 up to `gap` minutes ago; otherwise None (fetch)."""
    try:
        d = json.loads(raw)
        if not isinstance(d, dict) or need not in d or not d[need]: return None
        built = dt.datetime.fromisoformat(str(d.get("built")).replace("Z", "+00:00"))
        if built.tzinfo is None: return None
        now = now or dt.datetime.now(dt.timezone.utc)
        age = (now - built).total_seconds() / 60
        return built.astimezone(dt.timezone.utc) if 0 <= age < gap else None
    except Exception:  # noqa: BLE001 - whatever is wrong with the copy, the answer is "fetch"
        return None


def reuse(raw, need, out, name, now=None):
    """True when the young copy `raw` was written to `out` unchanged and the log says so; False means fetch."""
    built = young_built(raw, need, now)
    if built is None: return False
    try:
        with open(out, "wb") as f: f.write(raw if isinstance(raw, bytes) else raw.encode())
    except Exception:  # noqa: BLE001
        return False
    print(f"{name}: reusing the copy from {built:%H:%M}Z (fetched under 2 hours ago)")
    return True
