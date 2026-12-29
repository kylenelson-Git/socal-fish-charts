"""Party-boat fish counts at the landings (web/data/landings.json).

Source: the Fish Reports Network's public dock totals: SanDiegoFishReports.com for the San Diego County landings and
SoCalFishReports.com for Dana Point up to Santa Barbara. These are the same counts the landings post on their own sites
(the network runs the count pages for most of them). Read with the rest of the data, a few pages a run, so phones never
contact the sites; each site's robots.txt rules are checked first, pages are fetched one at a time with a pause, and a
day that's already final is reused from the copy on the live site instead of being fetched again. The app shows each
count's date and links to the landing's page on the source site.

  python3 landings.py            build ../web/data/landings.json (keeps the last copy if the sites can't be read)
  python3 landings.py --probe    print what the parser sees (robots rules, page layout, the first trips); writes nothing
"""
import datetime as dt, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, urllib.robotparser
from html.parser import HTMLParser
from zoneinfo import ZoneInfo
import throttle

OUT = "../web/data/landings.json"
UA = "socal-fish-charts (github.com/kylenelson-Git/socal-fish-charts)"
TZ = ZoneInfo("America/Los_Angeles")
PAGE = "/dock_totals/boats.php"
DAYS = 7            # the latest day with counts and the six before it, per site (v0.36: the 7-day trend; was 3)
PAUSE = 2.0         # seconds between pages on the same site
LAST = "in/landings_last.json"   # the last counts published, kept from run to run in the actions cache (keep())
SOURCES = [
    {"id": "sd", "name": "SanDiegoFishReports.com", "base": "https://www.sandiegofishreports.com"},
    {"id": "sc", "name": "SoCalFishReports.com", "base": "https://www.socalfishreports.com"},
]
# One map icon per harbor; landings within a few hundred yards of each other share it
PORTS = {
    "pl": {"n": "Point Loma", "lat": 32.7228, "lon": -117.2278},        # America's Cup Harbor
    "mb": {"n": "Mission Bay", "lat": 32.7643, "lon": -117.2343},       # Quivira Basin
    "os": {"n": "Oceanside", "lat": 33.2070, "lon": -117.3950},
    "dp": {"n": "Dana Point", "lat": 33.4611, "lon": -117.6862},
    "nb": {"n": "Newport Beach", "lat": 33.6012, "lon": -117.8995},     # Balboa
    "lb": {"n": "Long Beach", "lat": 33.7618, "lon": -118.1950},
    "sp": {"n": "San Pedro", "lat": 33.7245, "lon": -118.2800},
    "rb": {"n": "Redondo Beach", "lat": 33.8448, "lon": -118.3957},
    "mdr": {"n": "Marina del Rey", "lat": 33.9790, "lon": -118.4468},
    "ox": {"n": "Oxnard", "lat": 34.1612, "lon": -119.2243},            # Channel Islands Harbor
    "ve": {"n": "Ventura", "lat": 34.2444, "lon": -119.2640},
    "sb": {"n": "Santa Barbara", "lat": 34.4040, "lon": -119.6930},
}
# (pattern on the landing's name, short id, port); a landing not listed here is kept, without a map icon
LANDINGS = [
    (r"\bh\s*&\s*m\b", "hm", "pl"), (r"fisherman.?s landing", "fl", "pl"), (r"point loma sport", "pls", "pl"),
    (r"seaforth", "sf", "mb"), (r"islandia", "isl", "mb"),
    (r"oceanside|helgren", "osc", "os"),
    (r"dana wharf", "dw", "dp"),
    (r"davey.?s locker", "dl", "nb"), (r"newport landing", "nl", "nb"),
    (r"long beach sport", "lbs", "lb"), (r"pierpoint", "pp", "lb"),
    (r"22nd street", "22", "sp"), (r"l\.?\s?a\.? harbor|los angeles harbor", "lah", "sp"), (r"l\.?\s?a\.? waterfront", "law", "sp"),
    (r"redondo", "rb", "rb"), (r"marina del rey", "mdr", "mdr"),
    (r"channel islands sport", "ci", "ox"), (r"hook.?s landing", "hook", "ox"),
    (r"ventura sport", "vs", "ve"), (r"santa barbara landing|sea landing", "sbl", "sb"),
]
# a landing that isn't listed goes with its town's harbor (San Diego has two, so it gets no icon)
CITY_PORT = {"oceanside": "os", "dana point": "dp", "newport beach": "nb", "balboa": "nb", "long beach": "lb", "san pedro": "sp",
             "wilmington": "sp", "redondo beach": "rb", "marina del rey": "mdr", "oxnard": "ox", "port hueneme": "ox", "ventura": "ve",
             "santa barbara": "sb"}
# central and northern coast: outside the Bight
SKIP = re.compile(r"morro bay|avila|patriot sport|port san luis|san simeon|cayucos|monterey|santa cruz|half moon|emeryville|"
                  r"berkeley|bodega|sausalito|san francisco|fort bragg|eureka", re.I)
# the counts' names -> the app's names (anything else keeps its own name, in sentence case)
SPECIES = [
    (r"(calico|kelp) bass", "Calico bass"), (r"spotted bay bass", "Spotted bay bass"), (r"(barred )?sand bass", "Sand bass"),
    (r"whitefish", "Whitefish"), (r"sculpin|scorpionfish", "Sculpin"), (r"sheephead", "Sheephead"),
    (r"vermill?ion|red snapper", "Vermilion rockfish"), (r"bocaccio", "Bocaccio"), (r"lingcod", "Lingcod"),
    (r"rock ?(fish|cod)", "Rockfish"), (r"yellowtail", "Yellowtail"), (r"bonito", "Bonito"), (r"barracuda", "Barracuda"),
    (r"halibut", "Halibut"), (r"white ?sea ?bass", "White seabass"), (r"(giant|black) sea ?bass", "Black sea bass"),
    (r"bluefin", "Bluefin tuna"), (r"yellowfin", "Yellowfin tuna"), (r"albacore", "Albacore"), (r"skipjack", "Skipjack"),
    (r"dorado|mahi|dolphin ?fish", "Dorado"), (r"striped marlin|^marlin", "Striped marlin"), (r"swordfish", "Swordfish"),
    (r"wahoo", "Wahoo"), (r"opah", "Opah"), (r"trigger ?fish", "Triggerfish"), (r"lobster", "Lobster"),
    (r"sand ?dabs?", "Sanddab"), (r"mako", "Mako shark"), (r"thresher", "Thresher shark"), (r"striped bass", "Striped bass"),
]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"br", "div", "p", "td", "th", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "ul", "ol"}
TABLEY = {"tr", "table", "tbody", "thead", "tfoot"}
MONTHS = "january february march april may june july august september october november december".split()
clean = lambda s: re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).strip()


# ---------- a small, forgiving HTML tree (the standard library's parser, plus the usual implied closing tags) ----------
class Node:
    __slots__ = ("tag", "attrs", "kids", "parent")

    def __init__(self, tag, attrs, parent): self.tag, self.attrs, self.kids, self.parent = tag, attrs, [], parent

    def iter(self, tag=None):
        for k in self.kids:
            if isinstance(k, Node):
                if tag is None or k.tag == tag: yield k
                yield from k.iter(tag)

    def text(self, links=True):
        out = []

        def walk(n):
            for k in n.kids:
                if isinstance(k, str): out.append(k)
                elif k.tag not in ("script", "style", "noscript") and (links or k.tag != "a"):
                    if k.tag in BLOCK: out.append(" ")
                    walk(k)
                    if k.tag in BLOCK: out.append(" ")
        walk(self)
        return clean("".join(out))


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.root = Node("#root", {}, None); self.cur = self.root

    def _close(self, closers, barriers):   # an open element the new one implicitly ends (an unclosed cell, row or item)
        x = self.cur
        while x is not self.root and x.tag not in barriers:
            if x.tag in closers: self.cur = x.parent; return
            x = x.parent

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"): self._close({"td", "th"}, TABLEY)
        elif tag == "tr": self._close({"td", "th"}, TABLEY); self._close({"tr"}, TABLEY - {"tr"})
        elif tag == "li": self._close({"li"}, {"ul", "ol"})
        elif tag in ("p", "option") and self.cur.tag == tag: self.cur = self.cur.parent
        n = Node(tag, {k: (v or "") for k, v in attrs}, self.cur); self.cur.kids.append(n)
        if tag not in VOID: self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(Node(tag, {k: (v or "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        x = self.cur
        while x is not self.root and x.tag != tag: x = x.parent
        if x is not self.root: self.cur = x.parent

    def handle_data(self, d): self.cur.kids.append(d)


def tree(html_text):
    t = Tree(); t.feed(html_text); t.close(); return t.root


# ---------- reading one dock-totals page ----------
def ymd(y, m, d):
    try: return dt.date(int(y), int(m), int(d)).isoformat()
    except ValueError: return None


def page_date(root):
    """The day the page shows: from its title or headings ("December 6, 2026"), or today if it says "Today"."""
    heads = [n.text() for tag in ("title", "h1", "h2") for n in root.iter(tag)][:12]
    for h in heads:
        m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", h, re.I)
        if m: return ymd(m[3], MONTHS.index(m[1].lower()) + 1, m[2])
        m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b", h)
        if m: return ymd(m[3], m[1], m[2])
    if any(re.search(r"\btoday\b", h, re.I) for h in heads): return dt.datetime.now(TZ).date().isoformat()
    return None


def prev_dates(root):
    """Dates the page links to (its "previous day" links), newest first."""
    out = set()
    for a in root.iter("a"):
        h = a.attrs.get("href", "")
        m = re.search(r"[?&]date=(\d{4})-(\d{2})-(\d{2})", h)
        if m and ("boats.php" in h or h.startswith("?")):
            d = ymd(m[1], m[2], m[3])
            if d: out.add(d)
    return sorted(out, reverse=True)


def fish(text):
    """'12 Yellowtail, 7 Lingcod (up to 13 pounds), 55 Calico Bass Released' -> {name: [kept, released, up-to]}"""
    parts, depth, cur = [], 0, ""
    for ch in text or "":
        if ch == "(": depth += 1
        elif ch == ")": depth = max(0, depth - 1)
        if ch == "," and depth == 0: parts.append(cur); cur = ""
        else: cur += ch
    parts.append(cur)
    out = {}
    for p in parts:
        m = re.match(r"\s*(\d[\d,]*)\s+(.+?)\s*$", p)
        if not m: continue
        n = int(m[1].replace(",", "")); label = m[2]; up = ""
        u = re.search(r"\(([^)]*)\)", label)
        if u:
            w = re.search(r"up to\s*([\d.,]+)\s*(pounds?|lbs?)", u[1], re.I)
            if w: up = f"{w[1]} lb"
            label = clean(label[:u.start()] + label[u.end():])
        rel = bool(re.search(r"\breleased\b", label, re.I))
        label = clean(re.sub(r"\breleased\b", "", label, flags=re.I)).strip(" -")
        if not label or n > 20000 or len(label) > 40: continue
        name = next((v for k, v in SPECIES if re.search(k, label, re.I)), label[:1].upper() + label[1:].lower())
        e = out.setdefault(name, [0, 0, ""])
        e[1 if rel else 0] += n
        if up and not e[2]: e[2] = up
    return out


def section_title(tr):
    """The "<Landing> Fish Counts for ..." heading just before the row's table, when the row has no landing link."""
    t = tr
    while t is not None and t.tag != "table": t = t.parent
    if t is None or t.parent is None: return ""
    sibs = [k for k in t.parent.kids if isinstance(k, Node)]
    for k in reversed(sibs[:sibs.index(t)]):
        m = re.match(r"(.+?)\s+Fish Counts\b", k.text(), re.I)
        if m: return m[1]
    return ""


def trips(root, base):
    """Every boat row on the page: the landing, the boat, the trip, the anglers and the fish."""
    out = []
    for tr in root.iter("tr"):
        cells = [k for k in tr.kids if isinstance(k, Node) and k.tag in ("td", "th")]
        if len(cells) < 3: continue
        t1 = cells[1].text(); m = re.search(r"\b(\d{1,4})\s+Anglers?\b", t1, re.I)
        if not m: continue
        boat = land = lurl = None
        for a in cells[0].iter("a"):
            h = a.attrs.get("href", "")
            if "/charter_boats/" in h and not boat: boat = a.text()
            elif "/landings/" in h and not land:
                land, lurl = a.text(), urllib.parse.urljoin(base + "/", h)
                if not lurl.startswith(base + "/landings/"): lurl = None      # only a link back to the same site's landing page
        t0, rest = cells[0].text(), cells[0].text(links=False)     # rest: the words outside the links, like "San Diego, CA"
        if not land: land = section_title(tr)
        if not boat: boat = clean(t0.replace(land or "", "").replace(rest, "")) or t0
        city = re.search(r"([A-Za-z][A-Za-z .']*?),\s*(CA|California|BC|B\.C\.|Mexico|B\.?C\.?N?)\b", rest or t0)
        when = None      # the trip's date, from its link ("?select=12-06-2026"); the page's date if it has none
        for a in cells[1].iter("a"):
            s = re.search(r"select=(\d{2})-(\d{2})-(\d{4})", a.attrs.get("href", ""))
            if s: when = ymd(s[3], s[1], s[2]); break
        out.append({"d": when, "land": clean(land), "lurl": lurl, "city": clean(city[1]) if city else "", "b": clean(boat)[:40],
                    "t": clean(t1[:m.start()] + " " + t1[m.end():])[:60], "a": int(m[1]), "f": fish(cells[2].text())})
    return out


# ---------- fetching, politely ----------
_robots, _last = {}, {}


def allowed(url):
    host = urllib.parse.urlsplit(url).netloc
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser(f"https://{host}/robots.txt")
        try:
            req = urllib.request.Request(f"https://{host}/robots.txt", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r: rp.parse(r.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429) or e.code >= 500: rp.disallow_all = True   # refused, or too busy or broken to say: its pages aren't asked for either
            else: rp.allow_all = True        # no robots.txt: no rules
        except Exception as e:  # noqa: BLE001 - can't read the rules: don't read the site this run
            print(f"landings: {host} robots.txt unreadable ({e}); skipping it this run"); rp.disallow_all = True
        _robots[host] = rp
    return _robots[host].can_fetch(UA, url)


def get(url):
    if not allowed(url): raise PermissionError(f"robots.txt doesn't allow {url}")
    host = urllib.parse.urlsplit(url).netloc
    wait = _last.get(host, 0) + PAUSE - time.time()
    if wait > 0: time.sleep(wait)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"}), timeout=45) as r:
            return r.read().decode("utf-8", "replace")
    finally: _last[host] = time.time()


def live_copy(wait=60):
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if "/" not in repo: return None
    owner, name = repo.split("/", 1)
    try:
        with urllib.request.urlopen(f"https://{owner.lower()}.github.io/{name}/data/landings.json", timeout=wait) as r: return r.read()
    except Exception:  # noqa: BLE001
        return None


def old_rows(old, sid, day=None):
    """A site's trips from the live copy, back in the parser's shape (to reuse a final day, or all of them if the site is down)."""
    lands = {l["id"]: l for l in old.get("landings", []) if l.get("src") == sid}
    return [{"d": t["d"], "land": lands[t["l"]]["n"], "lurl": lands[t["l"]].get("url"), "city": lands[t["l"]].get("city", ""), "b": t["b"],
             "t": t["t"], "a": t["a"], "f": {f[0]: [f[1], f[2], f[3] if len(f) > 3 else ""] for f in t["f"]}}
            for t in old.get("trips", []) if t["l"] in lands and (day is None or t["d"] == day)]


def dated(root, base, fallback=None):
    """A page's trips and the day they're for. "Fish Counts for Today" pages can show yesterday's trips early in the morning,
    so the trips' own dates win over the page's."""
    rows = trips(root, base)
    own = sorted({r["d"] for r in rows if r["d"]})
    day = own[-1] if own else (page_date(root) or fallback)
    for r in rows: r["d"] = r["d"] or day
    return day, rows


def day_before(d): return (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()


def read_source(src, old, today):
    """The latest DAYS days with counts on one site: [(date, [trip])], newest first. Days before yesterday come from the
    live copy when it has them (they're final), so a run usually reads one page per site."""
    days, url = [], src["base"] + PAGE
    root = tree(get(url)); day, rows = dated(root, src["base"])
    if not day: raise ValueError("no date on the page")
    days.append((day, rows)); back = [d for d in prev_dates(root) if d < day]
    while len(days) < DAYS and back:
        d = back[0]
        if d < (today - dt.timedelta(days=1)).isoformat() and d in old.get("have", {}).get(src["id"], []):
            days.append((d, old_rows(old, src["id"], d)))
            back = [x for x in old["have"][src["id"]] if x < d] or [x for x in back[1:] if x < d] or [day_before(d)]; continue   # the days before it, as the live copy has them (then the day before the oldest)
        r2 = tree(get(f"{url}?date={d}")); d2, rows2 = dated(r2, src["base"], d)
        days.append((d2 or d, rows2)); back = [x for x in prev_dates(r2) if x < min(d, d2 or d)] or [x for x in back[1:] if x < min(d, d2 or d)]
    return days


# When each site was last asked ("tried") and, while it refuses, since when ("since"): kept in the actions cache beside LAST, and for a site
# that refuses also in the published file. A site that refuses, or can't be read for any other reason, is asked again after 2 hours, then
# after as long again as it has been refusing, and at most once a day (plans/fishcount-switch.md).
RETRY_MIN, RETRY_MAX, SLACK = dt.timedelta(hours=2), dt.timedelta(hours=24), dt.timedelta(minutes=10)   # (the builds land a few minutes either side of the hour)


def asked_file(): return os.path.join(os.path.dirname(LAST), "landings_asked.json")


def load_asked(old):
    """Each site's entry: the later of the cache's and the published file's. A push run reads the cache and doesn't save it, so the file can
    know of a later try, or that the site has answered since."""
    try:
        with open(asked_file()) as f: d = json.load(f)
    except (OSError, ValueError): d = None
    d = {k: v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}
    if not isinstance(old, dict): return d
    for s in old.get("srcs") or []:
        if not isinstance(s, dict) or not s.get("id"): continue
        e = {k: s[k] for k in ("since", "tried") if k in s} if s.get("stale") else {"tried": old.get("built")}   # not marked stale: read when the file was made
        if later(e.get("tried"), (d.get(s["id"]) or {}).get("tried")): d[s["id"]] = e
    return d


def later(a, b):
    """Whether a is a time that can be right, and after b (or b isn't one)."""
    now = dt.datetime.now(dt.timezone.utc)
    if not past(a, now): return False
    return not past(b, now) or dt.datetime.fromisoformat(a) > dt.datetime.fromisoformat(b)


def save_asked(asked):
    try:
        os.makedirs(os.path.dirname(LAST) or ".", exist_ok=True)
        with open(asked_file(), "w") as f: json.dump(asked, f)
    except OSError as e: print(f"landings: when the count sites were asked couldn't be kept ({e})")


def past(s, now):
    try: return dt.datetime.fromisoformat(s) <= now
    except (TypeError, ValueError): return False


def next_try(e, now):
    """When a site may be asked again, or None: now. e: its entry above."""
    try:
        tried = dt.datetime.fromisoformat(e["tried"]); refusing = tried - dt.datetime.fromisoformat(e.get("since") or e["tried"])
        t = tried + min(max(refusing, RETRY_MIN), RETRY_MAX) - SLACK
        return t if tried <= now < t else None
    except (KeyError, TypeError, ValueError, AttributeError): return None


def build(old):
    today = dt.datetime.now(TZ).date(); now = dt.datetime.now(dt.timezone.utc); stamp = now.isoformat(timespec="seconds"); asked = load_asked(old)
    lands, raw, have, srcs, errs = {}, [], {}, [], []
    for src in SOURCES:
        e0 = asked.get(src["id"]); e0 = e0 if isinstance(e0, dict) else {}; wait = next_try(e0, now) if e0.get("since") else None
        try:
            if wait: raise ValueError(f"not asked: it has refused since {e0['since']}, and is asked again about {wait:%b %d %H:%M}Z")
            asked[src["id"]] = {"since": e0["since"] if past(e0.get("since"), now) else stamp, "tried": stamp}; save_asked(asked)   # before the reading: a run cut off here has asked too
            days = read_source(src, old, today)
            asked[src["id"]] = {"tried": stamp}; save_asked(asked)
        except Exception as e:  # noqa: BLE001
            errs.append(f"{src['name']}: {e}")
            prev = old_rows(old, src["id"])          # this site's last good days, marked as old in the app
            if prev: raw += [{**t, "src": src["id"]} for t in prev]; have[src["id"]] = old.get("have", {}).get(src["id"], []); srcs.append({**src, "stale": True, **asked[src["id"]]})
            continue
        have[src["id"]] = [d for d, _ in days]; srcs.append(src)
        for d, rows in days:
            raw += [{**t, "d": t["d"] or d, "src": src["id"]} for t in rows]
    raw = [t for t in raw if t["land"] and not SKIP.search(t["land"] + " " + t["city"])]
    if not raw: raise ValueError("; ".join(errs) or "no trips on any page")
    trips_out, seen = [], set()
    for t in raw:
        lid, port = next(((i, p) for pat, i, p in LANDINGS if re.search(pat, t["land"], re.I)), (None, None))
        if not lid: lid, port = re.sub(r"[^a-z0-9]+", "", t["land"].lower())[:12] or "x", CITY_PORT.get(t.get("city", "").lower())
        if lid not in lands:
            lands[lid] = {"id": lid, "n": t["land"], "port": port, "city": t.get("city", ""), "url": t.get("lurl") or "", "src": t["src"]}
        key = (t["d"], lid, t["b"], t["t"], t["a"], json.dumps(t["f"], sort_keys=True))
        if key in seen: continue
        seen.add(key)
        trips_out.append({"d": t["d"], "l": lid, "b": t["b"], "t": t["t"], "a": t["a"],
                          "f": sorted(([k, *v] for k, v in t["f"].items()), key=lambda x: -(x[1] + x[2]))})
    trips_out.sort(key=lambda t: (t["d"], t["l"], t["b"]), reverse=True)
    for l in lands.values():   # a landing the list above doesn't know: its counts are kept, but it has no place on the map until it's added
        if not l["port"]: print(f"::warning::landings: no harbor known for {l['n']} ({l['city'] or 'no town given'}); add it to LANDINGS")
    used = {l["port"] for l in lands.values() if l["port"]}
    res = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "source": "Fish Reports Network", "note": "Dock totals as the landings report them.",
           "srcs": [{"id": s["id"], "name": s["name"], "url": s["base"] + PAGE, **{k: s[k] for k in ("stale", "since", "tried") if k in s}} for s in srcs],
           "ports": [{"id": k, **v} for k, v in PORTS.items() if k in used],
           "landings": sorted(lands.values(), key=lambda l: (l["port"] or "zz", l["n"])), "trips": trips_out, "have": have}
    return res, errs


def probe():
    for src in SOURCES:
        url = src["base"] + PAGE
        print(f"\n===== {src['name']} =====")
        try:
            req = urllib.request.Request(src["base"] + "/robots.txt", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r: rb = r.read().decode("utf-8", "replace")
            print("robots.txt:\n  " + "\n  ".join(rb.splitlines()[:60]))
        except Exception as e: print(f"robots.txt: {e}")  # noqa: BLE001
        ok = allowed(url); print("allowed:", ok)
        if not ok: continue
        root = tree(get(url))
        print("title/headings:", [n.text()[:90] for tag in ("title", "h1", "h2") for n in root.iter(tag)][:8])
        print("page date:", page_date(root), "| linked dates:", prev_dates(root)[:6])
        day, rows = dated(root, src["base"]); print("trips are for:", day)
        print(f"trips: {len(rows)}")
        for r in rows[:6]: print("  ", json.dumps(r)[:400])
        tr = next((tr for tr in root.iter("tr") if re.search(r"\d+\s+Anglers?", tr.text(), re.I)), None)
        if tr is not None:
            def outline(n, ind=0):
                for k in n.kids:
                    if isinstance(k, str):
                        if k.strip(): print("    " + " " * ind + repr(clean(k)[:40]))
                    else:
                        a = {x: (v[:70] if x == "href" else v[:30]) for x, v in k.attrs.items() if x in ("class", "id", "href")}
                        print("    " + " " * ind + f"<{k.tag} {a}>"); outline(k, ind + 2)
            print("  first row's layout:"); outline(tr)


def counts_on():
    """The fish counts switch (Kyle, Dec 15; plans/fishcount-switch.md): the repository variable SFC_FISH_COUNTS, handed over in
    .github/workflows/daily.yml. "0" pauses the counts: no request to the count sites at all. Not set or anything else: on."""
    return os.environ.get("SFC_FISH_COUNTS", "1").strip() != "0"


def marked(raw, key):
    try: return json.loads(raw).get(key) is True
    except Exception: return False  # noqa: BLE001


def is_paused(raw): return marked(raw, "paused")


# "held": the counts are on again after a pause and neither site has answered yet, so the file still holds the counts from before the pause.
# It goes out however old they are, each with its date and without the paused line (check.py). With no file at all, a phone would go back to
# the copy it saved, which says paused. The first read that works drops the mark, and the ordinary age limits hold again.
def is_held(raw): return marked(raw, "held")


def counts_file(raw):
    try: d = json.loads(raw)
    except (TypeError, ValueError): return False
    return isinstance(d, dict) and (bool(d.get("trips")) or d.get("paused") is True or d.get("held") is True)


def last_kept():
    try:
        with open(LAST, "rb") as f: return f.read()
    except OSError: return None


# What "off" leaves in the app. False: no counts at all, an empty file marked paused, and no copy kept from run to run. True: the last counts stay
# up with their dates, marked paused, as from Dec 15 to 28, 2026.
KEEP_LAST = False


def paused():
    """Switch off: with KEEP_LAST the last published counts go out again unchanged (their dates and "built" time too), marked "paused": true, so the
    app shows them with their date and says they're paused. The count sites aren't read, so a copy lost here can't be read again: our own
    site is tried three times, and every run that reads the sites and every paused run keep a copy in the actions cache (LAST, keep()) for a run that can't reach it. With neither,
    an empty file marked paused goes out, so the app says "paused" and not that the counts didn't load."""
    if not KEEP_LAST:
        try: os.remove(LAST)
        except OSError: pass
        with open(OUT, "w") as f: json.dump({"v": 1, "srcs": [], "ports": [], "landings": [], "trips": [], "paused": True}, f, separators=(",", ":"))
        print("landings: fish counts are paused (SFC_FISH_COUNTS is 0): no request to the count sites, and no counts go out, only an empty file marked paused"); return
    def good(raw):
        try: d = json.loads(raw)
        except (TypeError, ValueError): return None
        return d if isinstance(d, dict) and (d.get("trips") or d.get("paused") is True) else None
    old = None
    for wait in (0, 5, 15):   # with 20 seconds a try: 80 in all, inside the step's 180
        if wait: time.sleep(wait)
        old = good(live_copy(20))
        if old: break
    if not (old and old.get("trips")):
        kept = good(last_kept())
        if kept and kept.get("trips"): old = kept; print("landings: no counts on the live site; the copy kept by an earlier paused run goes out")
    if old is None:
        old = {"v": 1, "srcs": [], "ports": [], "landings": [], "trips": []}
        print("::warning::landings: fish counts are paused (SFC_FISH_COUNTS is 0), and there's no last copy to carry; an empty file marked paused goes out")
    old["paused"] = True; old.pop("held", None)
    with open(OUT, "w") as f: json.dump(old, f, separators=(",", ":"))
    keep(old)
    newest = max((t.get("d", "") for t in old["trips"]), default="none")
    print(f"landings: fish counts are paused (SFC_FISH_COUNTS is 0): no request to the count sites; the last counts (newest {newest}) go out, marked paused")


def keep(d):
    """The counts just published, kept in the actions cache for a paused run that can't reach our own site. Renewed by every run that reads
    the sites, so the first paused run already has a copy and an old pause's copy never comes back."""
    if not d.get("trips"): return
    os.makedirs(os.path.dirname(LAST) or ".", exist_ok=True)
    with open(LAST, "w") as f: json.dump(d, f, separators=(",", ":"))


def after_pause(old):
    """The counts are on again and the live copy is a paused one: it was made partway through its last day, so that day and the one before
    it may be half counted. They're taken off its list of finished days, so read_source reads them again if they're still wanted."""
    try: cut = (dt.datetime.fromisoformat(old["built"]).astimezone(TZ).date() - dt.timedelta(days=1)).isoformat()
    except (KeyError, TypeError, ValueError): cut = ""   # no time on it: none of its days are taken as finished
    old["have"] = {k: [d for d in v if d < cut] for k, v in (old.get("have") or {}).items()}


def main():
    if not counts_on():
        if "--probe" in sys.argv: print("landings: fish counts are paused (SFC_FISH_COUNTS is 0); --probe reads nothing"); return
        paused(); return
    if "--probe" in sys.argv: probe(); return
    old_raw, old = live_copy(), {}
    if not counts_file(old_raw): old_raw = last_kept() or old_raw   # our own site didn't answer, or not with the counts
    waiting = is_paused(old_raw) or is_held(old_raw)
    if is_held(old_raw) and throttle.reuse(old_raw, "built", OUT, "landings"): return     # (it may hold no trips)
    if old_raw and not is_paused(old_raw) and throttle.reuse(old_raw, "trips", OUT, "landings"): return     # at most one fetch every 2 hours (throttle.py); a paused copy is never reused once the counts are on again
    try: old = json.loads(old_raw) if old_raw else {}
    except ValueError: old = {}
    if counts_file(old_raw) and not is_paused(old_raw):
        asked, now = load_asked(old), dt.datetime.now(dt.timezone.utc); due = [next_try(asked.get(s["id"]), now) for s in SOURCES]
        if all(due):   # each site was asked too recently, however old the copy is
            with open(OUT, "wb") as f: f.write(old_raw)
            print(f"landings: the count sites aren't asked this run; the copy goes out as it is (next try about {min(due):%b %d %H:%M}Z)"); return
    if counts_file(old_raw):   # first the last counts, so a run cut off while a site hangs leaves them; with no file they'd leave the app
        last = json.loads(old_raw)
        if last.pop("paused", None) is True: last["held"] = True
        with open(OUT, "w") as f: json.dump(last, f, separators=(",", ":"))
    if waiting: after_pause(old)
    try: res, errs = build(old)
    except Exception as e:  # noqa: BLE001
        print(f"landings: counts unavailable ({e})")
        if waiting:
            old.pop("paused", None); old.update(held=True, built=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
            with open(OUT, "w") as f: json.dump(old, f, separators=(",", ":"))
            print("landings: kept the counts from before the pause, no longer marked paused (the app shows each count's date)"); return
        if old_raw: open(OUT, "wb").write(old_raw); print("landings: kept the last copy from the live site (the app shows each count's date)"); return
        sys.exit(1)
    for e in errs: print(f"::warning::landings: {e}")
    if waiting and all(s.get("stale") for s in res["srcs"]): res["held"] = True
    json.dump(res, open(OUT, "w"), separators=(",", ":"))
    keep(res)
    by = {}
    for t in res["trips"]: by[t["d"]] = by.get(t["d"], 0) + 1
    print(f"landings.json: {len(res['landings'])} landings, {len(res['trips'])} trips; " + ", ".join(f"{d}: {n}" for d, n in sorted(by.items(), reverse=True)))


if __name__ == "__main__":
    main()
