"""v0.36 items (requirement: plans/v036-requirement.md; Kyle approved Dec 13, 11:27 AM to 12:00 PM; fish groups 11:18 PM).
  1 fish counts: fish per angler beside every count, and a 7-day trend for each harbor's headline fish (landings.py keeps 7 days)
  2 Log a catch: the fish picker in Kyle's groups (Pelagic, Inshore, Deepwater, Bait), Recent on top, "Your fish" for typed ones
  3 Log a catch: one tap logs 1 of the last fish, kept or released as last time, here, with the moment's conditions
  4 Home's Wind cell: the saved forecast, labeled, when no station within 25 nm has a reading under 12 hours old
  5 Home's Wind cell: a warning or advisory in effect now for the harbor's inshore zone leads, with the alert's own wind range
  7 uphill and downhill follow the mainland coast directly inshore of each point (a bearing per cell, published with the currents)
Words rule over everything new: conditions only; never "go", "no-go", "safe" or "AI"; nothing says or implies where a boat, a
landing or the fleet fished; counts stay counts. Every catch, spot and count here is invented.
    python3 tools/run_gate.py --only test_v036.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_v036.py)"""
import asyncio, base64, datetime, importlib, json, math, os, re, sys, types
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('V036_SHOTS', '/tmp/v036-shots'); os.makedirs(OUT, exist_ok=True)
SCREENS = os.environ.get('V036_SCREENS')   # when set, the phone-size screens for Kyle go there too
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment (12:15 PM Friday in San Diego)
MS = int(FIX.timestamp() * 1000)
LA = datetime.timezone(datetime.timedelta(hours=-8))
fails, passes = [], 0
LOGF = open(os.path.join(OUT, 'test_v036.log'), 'w')
def say(line): print(line, flush=True); LOGF.write(line + "\n"); LOGF.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")
BANNED = [r"no[- ]?go\b", r"go for it", r"\bsafe\b", r"\bAI\b", r"undefined", r"NaN", r"\bnull\b", r"\[object"]
def banned(text): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in BANNED if re.search(w, t, re.I if w != r"\bAI\b" else 0)]
PLACE = r"(?i)\b(nm|nautical|miles?|bank|banks|off\b|near|nearby|where|fished|spot|area|out at|outside)\b"   # words that tie a count to a place
EMOJI = "(s => [...(document.querySelector(s) || document.body).innerText.matchAll(/\\p{Extended_Pictographic}/gu)].map(m => m[0]))"

# ======================================================================================================================
# 1. counts: an invented week of landings, Dec 4 (Fri) to Dec 10 (Thu)
SD, SC = "https://www.sandiegofishreports.com", "https://www.socalfishreports.com"
def day(n): return (datetime.date(2026, 12, 10) - datetime.timedelta(days=n)).isoformat()   # n days before Thu Dec 10
def trip(d, l, b, t, a, f): return {"d": d, "l": l, "b": b, "t": t, "a": a, "f": f}
TRIPS = [
    # Mission Bay (Seaforth): calico bass, the harbor's headline. Rates by day: Fri 0.2, Sat 0.4, Sun none (a gap), Mon 0.1,
    # Tue under 10 anglers (no rate), Wed 0.3 (a boat with no anglers posted is left out of the rate), Thu 0.6
    trip(day(6), "sf", "Dolphin", "1/2 Day AM", 20, [["Calico bass", 4, 0, ""]]),
    trip(day(5), "sf", "Dolphin", "1/2 Day AM", 25, [["Calico bass", 10, 0, ""]]),
    trip(day(3), "sf", "Dolphin", "1/2 Day AM", 20, [["Calico bass", 2, 0, ""]]),
    trip(day(2), "sf", "Dolphin", "1/2 Day AM", 8, [["Calico bass", 6, 0, ""]]),
    trip(day(1), "sf", "Dolphin", "1/2 Day AM", 30, [["Calico bass", 9, 0, ""]]),
    trip(day(1), "sf", "Mystery", "1/2 Day PM", 0, [["Calico bass", 5, 0, ""]]),
    trip(day(0), "sf", "Dolphin", "1/2 Day AM", 20, [["Calico bass", 8, 40, ""], ["Bonito", 4, 0, ""]]),
    trip(day(0), "sf", "New Seaforth", "1/2 Day PM", 30, [["Calico bass", 22, 0, ""], ["Sand bass", 0, 12, ""]]),
    # Point Loma (H&M): only two days with counts: bars, no trend line
    trip(day(1), "hm", "Producer", "3/4 Day", 15, [["Yellowtail", 3, 0, ""]]),
    trip(day(0), "hm", "Producer", "3/4 Day", 12, [["Yellowtail", 6, 0, ""]]),
    # Dec 14 follow-ups (Kyle, 7:40 AM: "Per-angler rates split by trip length"): a half-day boat the same day, 2 yellowtail and 15 calico for 30 anglers.
    # The harbor's rows: each fish's rate per trip length; the trend: the trip length that caught the most of the headline fish (3/4 day: 6 against 2)
    trip(day(0), "hm", "Daily Double", "1/2 Day AM", 30, [["Yellowtail", 2, 0, ""], ["Calico bass", 15, 0, ""]]),
    # Oceanside: no anglers posted: the count alone
    trip(day(0), "osc", "Sea Star", "1/2 Day AM", 0, [["Halibut", 5, 0, ""]]),
    # Dana Point (SoCal site, marked stale: its last check couldn't reach the site): three days, all old copies
    trip(day(2), "dw", "Clemente", "1/2 Day AM", 20, [["Calico bass", 6, 0, ""]]),
    trip(day(1), "dw", "Clemente", "1/2 Day AM", 20, [["Calico bass", 4, 0, ""]]),
    trip(day(0), "dw", "Clemente", "1/2 Day AM", 20, [["Calico bass", 8, 0, ""]]),
]
WEEK = {"v": 1, "built": "2026-12-11T19:42:09+00:00", "source": "Fish Reports Network", "note": "Dock totals as the landings report them.",
  "srcs": [{"id": "sd", "name": "SanDiegoFishReports.com", "url": SD + "/dock_totals/boats.php"}, {"id": "sc", "name": "SoCalFishReports.com", "url": SC + "/dock_totals/boats.php", "stale": True}],
  "ports": [{"id": "pl", "n": "Point Loma", "lat": 32.7228, "lon": -117.2278}, {"id": "mb", "n": "Mission Bay", "lat": 32.7643, "lon": -117.2343},
            {"id": "os", "n": "Oceanside", "lat": 33.207, "lon": -117.395}, {"id": "dp", "n": "Dana Point", "lat": 33.4611, "lon": -117.6862}],
  "landings": [{"id": "hm", "n": "H&M Landing", "port": "pl", "city": "San Diego", "url": SD + "/landings/h&m_landing.php", "src": "sd"},
               {"id": "sf", "n": "Seaforth Sportfishing", "port": "mb", "city": "San Diego", "url": SD + "/landings/seaforth_sportfishing.php", "src": "sd"},
               {"id": "osc", "n": "Oceanside Sea Center", "port": "os", "city": "Oceanside", "url": SD + "/landings/oceanside_sea_center.php", "src": "sd"},
               {"id": "dw", "n": "Dana Wharf Sportfishing", "port": "dp", "city": "Dana Point", "url": SC + "/landings/dana_wharf_sportfishing.php", "src": "sc"}],
  "trips": TRIPS, "have": {"sd": [day(i) for i in range(7)], "sc": [day(i) for i in range(3)]}}

# ======================================================================================================================
# 2. Kyle's groups (11:18 PM Dec 13), in his order
GROUPS = [("Pelagic", ["Yellowtail", "Bluefin tuna", "Yellowfin tuna", "Skipjack", "Albacore", "Dorado", "Wahoo", "Bonito", "Barracuda", "White seabass",
                       "Chinook salmon", "Coho salmon", "Striped marlin", "Swordfish", "Opah", "Thresher shark", "Mako shark"]),
          ("Inshore", ["Calico bass", "Sand bass", "Spotted bay bass", "Halibut", "Sheephead", "Black sea bass", "Triggerfish", "Striped bass", "Bonefish", "Leopard shark", "Lobster"]),
          ("Deepwater", ["Rockfish", "Vermilion rockfish", "Bocaccio", "Lingcod", "Sculpin", "Whitefish"]),
          ("Bait", ["Sardine", "Mackerel", "Squid"])]
N = [0]
def catch(sp, days_ago, hm=(8, 0), obs=False, count=1, la=32.86, lo=-117.40):
    i = N[0]; N[0] += 1
    when = (datetime.datetime(2026, 12, 11, hm[0], hm[1], tzinfo=LA) - datetime.timedelta(days=days_ago)).astimezone(UTC)
    e = {"id": f"k{i:03d}", "v": 1, "t": when.isoformat().replace("+00:00", "Z"), "lat": la, "lon": lo, "src": "gps", "species": "Conditions only" if obs else sp,
         "count": 0 if obs else count, "kept": None if obs else "kept", "size": None, "bait": "Sardine", "method": "Drift", "notes": "", "photo": None, "cond": None}
    if obs: e["obs"] = True
    return e
# newest first: Yellowtail (today), conditions only, Calico x2, Opaleye (typed), Sculpin, Bonito, Halibut (the sixth different fish: not in Recent)
LOG = [catch("Yellowtail", 0), catch("Yellowtail", 0, obs=True, hm=(7, 0)), catch("Calico bass", 1), catch("Calico bass", 2), catch("Opaleye", 3),
       catch("Sculpin", 4), catch("Bonito", 5), catch("Halibut", 6), catch("Yellowtail", 7)]
RECENT = ["Yellowtail", "Calico bass", "Opaleye", "Sculpin", "Bonito"]
SEED = """async es => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1);
  r.onupgradeneeded = () => { const d = r.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  await new Promise((res, rej) => { const tx = db.transaction(['log'], 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = res; tx.onerror = () => rej(tx.error); });
  db.close(); return true; }"""
READ_DB = """async () => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const all = await new Promise((res, rej) => { const tx = db.transaction('log', 'readonly'), q = tx.objectStore('log').getAll(); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); }); db.close(); return all; }"""
PICKER = """(() => { const box = document.querySelector('#lfSpecies');
  return { groups: [...box.querySelectorAll('.lfgrp')].map(g => ({ g: g.dataset.g, head: (g.querySelector('.lfgh') || {}).textContent || '', fish: [...g.querySelectorAll('button[data-s]')].map(b => b.dataset.s),
      plain: [...g.querySelectorAll('button[data-s]')].filter(b => { const i = b.querySelector('img.fishart'); return !i || i.classList.contains('plain'); }).map(b => b.dataset.s) })),
    tail: [...box.children].filter(c => c.tagName === 'BUTTON').map(b => b.dataset.other ? 'other' : b.dataset.obs ? 'obs' : b.dataset.s),
    on: [...box.querySelectorAll('button.on')].map(b => b.dataset.s || (b.dataset.other ? 'other' : 'obs')),
    scroll: (cs => ({ oy: cs.overflowY, sh: box.scrollHeight, ch: box.clientHeight }))(getComputedStyle(box)),
    small: [...box.querySelectorAll('button')].filter(b => b.offsetParent !== null).map(b => { const r = b.getBoundingClientRect(); return [b.dataset.s || b.className, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w < 44 || h < 44) }; })()"""
# 3. My spots (invented); the first is 0.1 nm from the GPS fix, the second 0.4 nm
FIXLL = (32.8610, -117.4020)
MARKS = [{"name": "Gull Rock", "lat": 32.8620, "lon": -117.4030, "type": "reef", "t": "2026-09-01T15:00:00Z"},
         {"name": "Far Pile", "lat": 32.8677, "lon": -117.4020, "type": "reef", "t": "2026-09-02T15:00:00Z"}]

# ======================================================================================================================
# 5. warning texts (the WHAT paragraph as the app keeps it, first 300 characters). The Dec 12 PZZ655 gale warning, as the NWS
# words a gale warning (its text wasn't saved: the chip, the range and gusts are from the Dec 12 screenshots and notes)
GALE655 = "Northeast winds 15 to 25 kt with gusts up to 35 kt and seas 3 to 6 ft."
RANGES = [
    (GALE655, {"dir": "NE", "lo": 15, "hi": 25, "gust": 35}),
    ("Northwest winds 20 to 30 kt.", {"dir": "NW", "lo": 20, "hi": 30, "gust": None}),
    ("West winds 15 to 25 kt with gusts to 30 kt, becoming 10 to 20 kt after midnight.", {"dir": "W", "lo": 15, "hi": 25, "gust": 30}),
    ("Santa Ana winds 20 to 30 kt with gusts up to 40 kt.", {"dir": "", "lo": 20, "hi": 30, "gust": 40}),
    ("North to northeast winds 15 to 25 kt.", {"dir": "N-NE", "lo": 15, "hi": 25, "gust": None}),
    ("Combined seas 8 to 11 ft at 13 seconds.", None),             # seas only
    ("Hazardous seas expected.", None),
    ("Winds strong, timing uncertain.", None),                      # can't be read: never a guess
    ("", None),
]

# ======================================================================================================================
# 7. the coast's up-coast bearing: points and the answer the grid must give (degrees true; None: beyond the ends of the line)
UPCOAST = [   # (name, lat, lon, expected bearing, tolerance)
    ("off Dana Point", 33.40, -117.75, 300, 30),
    ("off Long Beach", 33.70, -118.15, 290, 35),
    ("off San Pedro / Palos Verdes", 33.68, -118.40, 315, 40),
    ("Santa Barbara Channel off Santa Barbara", 34.35, -119.70, 275, 25),
    ("off Point Loma", 32.68, -117.30, 340, 35),
    ("off Ensenada, outside Todos Santos Bay", 31.85, -116.85, 315, 35),
    # Kyle, Dec 14, 7:41 AM: "Yes, follow the island's coast" (it was the mainland directly inshore, by the Dec 13 rule): near an island the
    # island's own shore sets uphill. San Clemente Island runs NNW (Pyramid Head to its north end, about 316 degrees); Catalina's east end,
    # Avalon to the East End, about 335. The mainland directly inshore of these points runs about 262 (the old answer, outside each tolerance).
    ("off San Clemente Island's east side (the island's own coast)", 32.95, -118.50, 320, 25),
    ("off San Clemente Island's west side (the island's own coast)", 32.90, -118.60, 325, 25),
    ("off Catalina's east end by Avalon (the island's own coast)", 33.35, -118.30, 335, 25),
    ("inside San Diego Bay (the open coast across the mouth)", 32.70, -117.19, 335, 40),
    ("Cortes Bank, 100 nm out", 32.45, -119.12, 320, 45),
]
BEYOND = [("west of Point Conception", 34.47, -120.55), ("south of the chart (San Quintin)", 30.20, -116.10)]

ONLY = os.environ.get('V036_ONLY')
def section(k): return not ONLY or any(k.startswith(x) for x in ONLY.split(','))
def leaked(out): return [u for u in out if re.search(r'fishreports|32\.86|-117\.40', u)]   # the landing sites, a catch's position
def ang(a, b): d = abs((a - b) % 360); return min(d, 360 - d)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(screen="day", port=2, vp=(390, 844), log=None, marks=None, extra="", land=WEEK, now=None, alerts=None, geo=None, wait=900):
            kw = {'geolocation': {'latitude': geo[0], 'longitude': geo[1]}, 'permissions': ['geolocation']} if geo else {}
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', **kw)
            st0 = {"port": port, "screen": screen, "nightRed": False}
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', " + json.dumps(json.dumps(st0)) + "); localStorage.setItem('sfc.portSet', '1');"
                                      " localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.lastBackup', '" + str(MS) + "');"
                                      + (f" localStorage.setItem('sfc.marks', {json.dumps(json.dumps(marks))});" if marks is not None else "") + extra + " } catch (e) {}")
            pg = await ctx.new_page(); errs, outside = [], []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            def gate(r):
                u = r.request.url
                if u.startswith(BASE): return r.continue_()
                outside.append(u[:200]); return r.abort()
            await pg.route('**/*', gate)
            if land is not None: await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(land)))
            if alerts is not None: await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            if now is not None:
                async def nowf(route):
                    resp = await route.fetch(); body = json.loads(await resp.text()); now(body)
                    await route.fulfill(response=resp, body=json.dumps(body))
                await pg.route("**/data/now.json*", nowf)
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            if log:
                await pg.evaluate(SEED, log); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs, outside
        async def shot(pg, name, sel=None):
            el = pg.locator(sel) if sel else pg
            await el.screenshot(path=f"{OUT}/{name}.png")
            if SCREENS: os.makedirs(SCREENS, exist_ok=True); await el.screenshot(path=f"{SCREENS}/{name}.png")

        # ================================================================================================ 1. counts
        if section('1'):
            for screen in ("day", "night"):
                ctx, pg, errs, outside = await page(screen=screen)
                pill = await pg.evaluate("[...document.querySelectorAll('.lm .lml')].map(e => e.textContent.trim())")
                if screen == "day":
                    check("counts_map_pills_stay_raw_counts_only", sorted(pill) == sorted(["30 calico bass", "8 yellowtail", "5 halibut", "8 calico bass"])
                          and not any("angler" in x or "per" in x for x in pill), pill)
                await pg.evaluate("sfcT.landOpen('mb')"); await pg.wait_for_timeout(500)
                card = await pg.evaluate("document.querySelector('#landCard').innerText.replace(/[ \\t]+/g, ' ')")
                rows = await pg.evaluate("[...document.querySelectorAll('#landCard .ldsum .cntrow')].map(e => e.textContent.replace(/\\s+/g, ' ').trim())")
                boats = await pg.evaluate("[...document.querySelectorAll('#landCard .ldboats li')].map(e => e.innerText.replace(/\\s+/g, ' ').trim())")
                tr = await pg.evaluate("""(() => { const t = document.querySelector('#landCard .ldtrend'); if (!t) return null;
                  return { bars: [...t.querySelectorAll('.ldbar')].map(b => ({ d: b.dataset.d, v: b.dataset.v === undefined ? null : b.dataset.v, gap: b.classList.contains('gap'), h: Math.round(b.querySelector('i') ? b.querySelector('i').getBoundingClientRect().height : 0), lab: (b.querySelector('small') || {}).textContent })),
                    line: (t.querySelector('.ldtline') || {}).textContent || '', aria: t.getAttribute('aria-label') || '', head: (t.querySelector('.ldthead') || {}).textContent || '' }; })()""")
                if screen == "day":
                    check("counts_card_harbor_rows_count_first_then_rate", rows[:3] == ["30 calico bass (+40 released) · ½ day 0.6 per angler", "4 bonito · ½ day 0.08 per angler", "12 sand bass released · ½ day 0.2 released per angler"], rows)
                    check("counts_card_each_boat_its_own_rate", any(re.search(r"^Dolphin .*20 anglers.* 8 calico bass \(\+40 released\) · 0\.4 per angler 4 bonito · 0\.2 per angler", x) for x in boats)
                          and any(re.search(r"^New Seaforth .*30 anglers.* 22 calico bass · 0\.7 per angler 12 sand bass released · 0\.4 released per angler", x) for x in boats), boats)
                    wd = ["Fri", "Sat", "Sun", "Mon", "Tue", "Wed", "Thu"]
                    check("counts_trend_seven_bars_oldest_left_day_under_each", tr and [x["lab"] for x in tr["bars"]] == wd and [x["d"] for x in tr["bars"]] == [day(6 - i) for i in range(7)], tr)
                    vals = tr and [x["v"] for x in tr["bars"]]
                    check("counts_trend_values_and_gaps_never_zero", tr and vals == ["0.2", "0.4", None, "0.1", None, "0.3", "0.6"] and [x["gap"] for x in tr["bars"]] == [False, False, True, False, True, False, False]
                          and tr["bars"][2]["h"] == 0 and tr["bars"][4]["h"] == 0 and tr["bars"][6]["h"] > tr["bars"][1]["h"] > tr["bars"][0]["h"] > 0, tr)
                    check("counts_trend_line_words", tr and tr["line"] == "Last 7 days: 0.1 to 0.6 per angler; Thu 0.6" and "calico bass" in tr["head"].lower(), tr)
                    check("counts_trend_says_its_trip_length", tr and tr["head"] == "Calico bass, per angler, ½-day boats" and "½-day boats" in tr["aria"], tr)
                    check("counts_trend_has_a_spoken_label", tr and "calico bass" in tr["aria"].lower() and "Sunday: no rate" in tr["aria"] and "Thursday 0.6" in tr["aria"], tr and tr["aria"])
                    # another day picked: the trend stays the harbor's, for its headline fish
                    await pg.evaluate(f"document.querySelector('#ldDays [data-d=\"{day(1)}\"]').click()"); await pg.wait_for_timeout(300)
                    tr2 = await pg.evaluate("(document.querySelector('#landCard .ldtline') || {}).textContent || ''")
                    rows2 = await pg.evaluate("[...document.querySelectorAll('#landCard .ldsum .cntrow')].map(e => e.textContent.replace(/\\s+/g, ' ').trim())")
                    check("counts_another_day_its_own_rates_same_trend", tr2 == "Last 7 days: 0.1 to 0.6 per angler; Thu 0.6" and rows2[:1] == ["14 calico bass · ½ day 0.3 per angler"], {"line": tr2, "rows": rows2})
                    await pg.evaluate("sfcT.landOpen('mb')"); await pg.wait_for_timeout(300)
                barc = await pg.evaluate("""(() => { const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
              const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor, m = c.match(/[\\d.]+/g); if (m && (m.length < 4 || +m[3] > .5)) return c; } return 'rgb(255, 255, 255)'; };
              const i = document.querySelector('#landCard .ldbar i'); if (!i) return 0; const a = lum(getComputedStyle(i).backgroundColor), b = lum(bg(i.parentElement)); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); })()""")
                check(f"{screen}_counts_trend_bars_stand_out_3_to_1", barc >= 3, barc)
                check(f"{screen}_counts_card_no_banned_or_place_words", not banned(card) and not re.search(PLACE, re.sub(r"(?i)another harbor|SanDiegoFishReports\.com|SoCalFishReports\.com|Fish Reports Network|couldn.t reach the site", "", card)),
                      {"banned": banned(card), "place": re.findall(PLACE, card)})
                check(f"{screen}_counts_new_parts_no_emoji", not await pg.evaluate("[...document.querySelectorAll('#landCard .ldtrend, #landCard .cntrow')].flatMap(e => [...e.innerText.matchAll(/\\p{Extended_Pictographic}/gu)].map(m => m[0]))"))
                await shot(pg, f"landing-card-{screen}", "#landCard")
                if screen == "day":
                    # Point Loma: two days: the bars, no trend line
                    await pg.evaluate("sfcT.landOpen('pl')"); await pg.wait_for_timeout(300)
                    pl = await pg.evaluate("(() => { const t = document.querySelector('#landCard .ldtrend'); return t && { n: t.querySelectorAll('.ldbar:not(.gap)').length, line: !!t.querySelector('.ldtline'), head: (t.querySelector('.ldthead') || {}).textContent || '', vals: [...t.querySelectorAll('.ldbar:not(.gap)')].map(b => b.dataset.v), rows: [...document.querySelectorAll('#landCard .ldsum .cntrow')].map(e => e.textContent.replace(/\\s+/g, ' ').trim()), boats: [...document.querySelectorAll('#landCard .ldboats li')].map(e => e.innerText.replace(/\\s+/g, ' ').trim()) }; })()")
                    check("counts_under_three_days_bars_no_line", pl and pl["n"] == 2 and not pl["line"], pl)
                    # Kyle, Dec 14, 7:40 AM: per-angler rates split by trip length: a fish caught on two lengths gets a rate for each
                    check("counts_rates_split_by_trip_length", pl and pl["rows"][:2] == ["8 yellowtail · ½ day 0.07, ¾ day 0.5 per angler", "15 calico bass · ½ day 0.5 per angler"], pl)
                    check("counts_trend_uses_the_headline_trip_length", pl and pl["head"] == "Yellowtail, per angler, ¾-day boats" and pl["vals"] == ["0.2", "0.5"], pl)
                    check("counts_each_boat_keeps_its_own_rate", pl and any(re.search(r"^Daily Double .*30 anglers.* 2 yellowtail · 0\.07 per angler 15 calico bass · 0\.5 per angler", x) for x in pl["boats"]), pl and pl["boats"])
                    # Oceanside: no anglers posted: the count alone, no rate, no trend values
                    await pg.evaluate("sfcT.landOpen('os')"); await pg.wait_for_timeout(300)
                    os_ = await pg.evaluate("({ rows: [...document.querySelectorAll('#landCard .ldsum .cntrow')].map(e => e.textContent.replace(/\\s+/g, ' ').trim()), card: document.querySelector('#landCard').innerText })")
                    check("counts_no_anglers_count_alone", os_["rows"][:1] == ["5 halibut"] and "per angler" not in os_["card"], os_)
                    # Dana Point: its site is stale: the trend says which days are old copies
                    await pg.evaluate("sfcT.landOpen('dp')"); await pg.wait_for_timeout(300)
                    dp = await pg.evaluate("(document.querySelector('#landCard .ldtrend') || {}).innerText || ''")
                    check("counts_stale_site_trend_names_old_days", re.search(r"Last 7 days: 0\.2 to 0\.4 per angler; Thu 0\.4", dp) and re.search(r"[Oo]ld cop(y|ies).*Tue, Wed, Thu", dp.replace("\n", " ")), dp)
                    # Plan: the Fish counts box (the nearest harbor) and the Plan page's card
                    box = await pg.evaluate("document.querySelector('#landList').textContent.replace(/\\s+/g, ' ')")
                    check("counts_plan_box_rates_and_trend", "30 calico bass (+40 released) · ½ day 0.6 per angler" in box and "Last 7 days: 0.1 to 0.6 per angler; Thu 0.6" in box
                          and "Around the Bight" in box, box[:600])
                    bx = re.sub(r"(?i)Around the Bight|Every boat|landings post them|Fish Reports Network|on the map", "", box)
                    check("counts_plan_box_no_place_words", not re.search(PLACE, bx) and not banned(box), re.findall(PLACE, bx))
                    await pg.evaluate("document.querySelector('#hbar [data-bar=plan]').click()"); await pg.wait_for_timeout(900)
                    tile = await pg.evaluate("(c => c ? c.textContent.replace(/\\s+/g, ' ').trim() : null)(document.querySelector('[data-card=counts] .hcsum'))")
                    check("counts_plan_card_count_then_rate", tile and "30 calico bass" in tile and "½ day 0.6 per angler" in tile and tile.index("30 calico bass") < tile.index("½ day 0.6 per angler"), tile)
                check(f"{screen}_counts_no_page_errors_nothing_leaves", not errs and not leaked(outside), {"errs": errs, "out": outside[:3]})
                await ctx.close()
            # the full gate's own data (3 days, Dec 8 to 10) still draws: rates, and bars with a line from 3 days
            ctx, pg, errs, outside = await page(land=None)
            await pg.evaluate("sfcT.landOpen('mb')"); await pg.wait_for_timeout(400)
            real = await pg.evaluate("({ rows: [...document.querySelectorAll('#landCard .ldsum .cntrow')].map(e => e.textContent.replace(/\\s+/g, ' ').trim()), bars: document.querySelectorAll('#landCard .ldbar').length })")
            check("counts_pinned_data_rates_and_seven_bars", real["bars"] == 7 and any("per angler" in r for r in real["rows"]) and not errs, {"real": real, "errs": errs})
            await ctx.close()

            # ---- landings.py keeps 7 report days; days before yesterday come from the live copy, not fetched again
            sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
            os.environ.pop("GITHUB_REPOSITORY", None)
            lp = importlib.import_module('landings')
            src_txt = open(os.path.join(ROOT, 'pipeline', 'landings.py')).read()
            check("landings_py_keeps_7_days", lp.DAYS == 7, lp.DAYS)
            check("landings_py_same_manners", lp.UA == "socal-fish-charts (github.com/kylenelson-Git/socal-fish-charts)" and lp.PAUSE == 2.0 and 'throttle.reuse(old_raw, "trips", OUT, "landings")' in src_txt
                  and set(re.findall(r"https://[a-z0-9.]+", src_txt)) <= {"https://www.sandiegofishreports.com", "https://www.socalfishreports.com"}, sorted(set(re.findall(r"https://[a-z0-9.]+", src_txt))))
            fetched, MAIN = [], ["2026-12-10"]
            def fake_get(url): fetched.append(url); return url
            def fake_dated(root, base, fallback=None):
                m = re.search(r"date=(\d{4}-\d{2}-\d{2})", root); d = m[1] if m else MAIN[0]
                return d, [{"d": d, "land": "Seaforth Sportfishing", "lurl": "", "city": "San Diego", "b": "Dolphin", "t": "1/2 Day AM", "a": 20, "f": {"Calico bass": [4, 0, ""]}}]
            def fake_prev(root):   # each page links only the day before it
                m = re.search(r"date=(\d{4}-\d{2}-\d{2})", root); d = datetime.date.fromisoformat(m[1] if m else MAIN[0])
                return [(d - datetime.timedelta(days=1)).isoformat()]
            saved = (lp.get, lp.tree, lp.dated, lp.prev_dates)
            lp.get, lp.tree, lp.dated, lp.prev_dates = fake_get, (lambda h: h), fake_dated, fake_prev
            try:
                old = {"have": {"sd": ["2026-12-09", "2026-12-08", "2026-12-07"]}, "landings": [{"id": "sf", "n": "Seaforth Sportfishing", "src": "sd", "city": "San Diego"}],
                       "trips": [{"d": d, "l": "sf", "b": "Dolphin", "t": "1/2 Day AM", "a": 20, "f": [["Calico bass", 2, 0, ""]]} for d in ("2026-12-09", "2026-12-08", "2026-12-07")]}
                got = lp.read_source(lp.SOURCES[0], old, datetime.date(2026, 12, 11))
                days_got = [d for d, _ in got]
                want_fetch = [lp.SOURCES[0]["base"] + lp.PAGE] + [lp.SOURCES[0]["base"] + lp.PAGE + f"?date=2026-12-0{d}" for d in (6, 5, 4)]
                check("landings_py_first_week_reads_four_extra_pages_once", days_got == [f"2026-12-{d:02d}" for d in (10, 9, 8, 7, 6, 5, 4)] and fetched == want_fetch, {"days": days_got, "fetched": fetched})
                check("landings_py_reuses_the_live_copy_days", all(r[0]["f"]["Calico bass"][0] == 2 for d, r in got if d in ("2026-12-09", "2026-12-08", "2026-12-07")), [(d, r[:1]) for d, r in got])
                fetched.clear(); MAIN[0] = "2026-12-11"
                old7 = {**old, "have": {"sd": [f"2026-12-{d:02d}" for d in (10, 9, 8, 7, 6, 5, 4)]}, "trips": [{"d": f"2026-12-{d:02d}", "l": "sf", "b": "Dolphin", "t": "1/2 Day AM", "a": 20, "f": [["Calico bass", 2, 0, ""]]} for d in (10, 9, 8, 7, 6, 5, 4)]}
                got = lp.read_source(lp.SOURCES[0], old7, datetime.date(2026, 12, 12))   # the next day, early: the page shows yesterday's counts; the rest are final
                check("landings_py_after_that_same_reads_as_today", [d for d, _ in got] == [f"2026-12-{d:02d}" for d in (11, 10, 9, 8, 7, 6, 5)] and fetched == [lp.SOURCES[0]["base"] + lp.PAGE], {"days": [d for d, _ in got], "fetched": fetched})
            finally:
                lp.get, lp.tree, lp.dated, lp.prev_dates = saved
            ck = importlib.import_module('check')
            fixture = json.load(open(os.path.join(ROOT, 'tools/fixtures/data-2026-12-11/landings.json')))
            big = dict(fixture); big["trips"] = [dict(t, b=f"Boat {i}", f=t["f"] * 6) for i, t in enumerate(fixture["trips"] * 30)][:1400]
            sz = len(json.dumps(big, separators=(",", ":")))
            week_sz = len(json.dumps(dict(fixture, trips=fixture["trips"] * 3), separators=(",", ":")))
            probs_big = ck.check_landings(big, live=True); probs_ok = ck.check_landings(dict(fixture, trips=fixture["trips"] * 3), live=True)
            check("publish_check_holds_landings_json_size", any("bytes" in x or "KB" in x for x in probs_big) and not any("bytes" in x or "KB" in x for x in probs_ok), {"big": sz, "week": week_sz, "probs": probs_big[:3], "ok": probs_ok[:3]})
            say(f"INFO landings.json: pinned 3 days {len(json.dumps(fixture, separators=(',', ':')))} bytes; the same trips 3 times over (9 days' worth) {week_sz} bytes")

        # ================================================================================================ 2. the grouped picker
        if section('2'):
            for vp in ((390, 844), (320, 640)):
                ctx, pg, errs, outside = await page(log=LOG, extra=" localStorage.setItem('sfc.logSpecies', JSON.stringify(['Opaleye']));"
                                                    " localStorage.setItem('sfc.logLast', JSON.stringify({ species: 'Yellowtail', kept: 'kept', bait: 'Sardine', method: 'Drift', unit: 'lb' }));", vp=vp)
                await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(1500)
                pk = await pg.evaluate(PICKER)
                heads = [g["head"] for g in pk["groups"]]
                if vp[0] == 390:
                    check("picker_group_order", heads == ["Recent", "Pelagic", "Inshore", "Deepwater", "Bait", "Your fish"] and pk["tail"] == ["other", "obs"], {"heads": heads, "tail": pk["tail"]})
                    got = {g["head"]: g["fish"] for g in pk["groups"]}
                    check("picker_groups_are_kyles", all(got.get(h) == fish for h, fish in GROUPS), {h: got.get(h) for h, _ in GROUPS})
                    check("picker_recent_last_five_different_newest_first", got.get("Recent") == RECENT, got.get("Recent"))
                    check("picker_recent_fish_stay_in_their_group", "Calico bass" in got.get("Inshore", []) and "Yellowtail" in got.get("Pelagic", []))
                    check("picker_your_fish_holds_typed_fish", got.get("Your fish") == ["Opaleye"], got.get("Your fish"))
                    check("picker_every_group_fish_has_its_drawing", not [s for g in pk["groups"] if g["head"] in ("Pelagic", "Inshore", "Deepwater", "Bait") for s in g["plain"]],
                          [s for g in pk["groups"] for s in g["plain"]])
                    check("picker_selected_chip_is_the_last_fish", sorted(set(pk["on"])) == ["Yellowtail"] and pk["on"].count("Yellowtail") == 2, pk["on"])
                    check("picker_scrolls_within_the_form", pk["scroll"]["oy"] in ("auto", "scroll") and pk["scroll"]["sh"] > pk["scroll"]["ch"] + 20, pk["scroll"])
                    # tap a bait fish: it's a catch like any other; Other and No fish work as before
                    await pg.evaluate("document.querySelector('#lfSpecies .lfgrp[data-g=bait] button[data-s=Squid]').click()"); await pg.wait_for_timeout(200)
                    on = (await pg.evaluate(PICKER))["on"]
                    await pg.evaluate("document.querySelector('#lfSpecies button[data-other]').click()"); await pg.wait_for_timeout(200)
                    other = await pg.evaluate("!document.querySelector('#lfOther').hidden")
                    await pg.evaluate("document.querySelector('#lfSpecies button[data-obs]').click()"); await pg.wait_for_timeout(200)
                    obs = await pg.evaluate("({ t: document.querySelector('#lfTitle').textContent, on: [...document.querySelectorAll('#lfSpecies button.on')].map(b => b.dataset.obs ? 'obs' : b.dataset.s) })")
                    check("picker_taps_work_as_before", on == ["Squid"] and other and obs == {"t": "Log conditions", "on": ["obs"]}, {"on": on, "other": other, "obs": obs})
                    await pg.evaluate("document.querySelector('#lfSpecies button[data-obs]').click()"); await pg.wait_for_timeout(100)
                    await pg.evaluate("document.querySelector('#lfSpecies .lfgrp[data-g=inshore] button[data-s=\"Black sea bass\"]').click()"); await pg.wait_for_timeout(200)
                    nk = await pg.evaluate("({ hid: document.querySelector('#lfNoKeep').hidden, kept: [...document.querySelectorAll('#lfKept button.on')].map(b => b.dataset.k) })")
                    check("picker_no_keep_fish_keep_their_warning", not nk["hid"] and nk["kept"] == ["released"], nk)
                    await pg.evaluate("document.querySelector('#lfSpecies').scrollTop = 0")
                    await shot(pg, "log-picker-day", "#logForm")
                    txt = await pg.evaluate("document.querySelector('#lfSpecies').innerText")
                    check("picker_no_banned_words_no_emoji", not banned(txt) and not await pg.evaluate(EMOJI + "('#lfSpecies')"), banned(txt))
                check(f"picker_tap_targets_44px_at_{vp[0]}", not pk["small"], pk["small"][:6])
                check(f"picker_no_page_errors_at_{vp[0]}", not errs and not leaked(outside), {"errs": errs, "out": outside[:3]})
                await ctx.close()
            # no fish logged yet: no Recent heading, no Your fish
            ctx, pg, errs, outside = await page()
            await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(1500)
            pk = await pg.evaluate(PICKER)
            check("picker_none_logged_no_recent", [g["head"] for g in pk["groups"]] == ["Pelagic", "Inshore", "Deepwater", "Bait"], [g["head"] for g in pk["groups"]])
            check("picker_first_catch_no_one_tap", await pg.evaluate("(b => !b || b.hidden || b.offsetParent === null)(document.querySelector('#lfQuick'))"))
            await ctx.close()
            # an old catch whose fish isn't in the table keeps its name when edited
            ctx, pg, errs, outside = await page(log=[catch("Rock wrasse", 2)])
            await pg.evaluate("(async () => { const e = sfcT.catches[0]; sfcT.v036.edit(e.id); })()"); await pg.wait_for_timeout(900)
            pk = await pg.evaluate(PICKER)
            check("picker_edit_keeps_an_unknown_name", "Rock wrasse" in [s for g in pk["groups"] for s in g["fish"]] and "Rock wrasse" in pk["on"], pk["on"])
            check("one_tap_never_on_an_edit", await pg.evaluate("(b => !b || b.hidden || b.offsetParent === null)(document.querySelector('#lfQuick'))"))
            await ctx.close()

        # ================================================================================================ 3. one tap
        if section('3'):
            LAST = " localStorage.setItem('sfc.logLast', JSON.stringify({ species: 'Calico bass', kept: 'released', bait: 'Plastic', method: 'Drift', unit: 'lb' }));"
            for screen in ("day", "night"):
                ctx, pg, errs, outside = await page(screen=screen, log=[catch("Calico bass", 3)], marks=MARKS, extra=LAST, geo=FIXLL)
                await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(2500)
                q = await pg.evaluate("""(() => { const b = document.querySelector('#lfQuick'), f = document.querySelector('#logForm'), body = f.querySelector('.lf-body');
                  return { shown: !!b && !b.hidden && b.offsetParent !== null, txt: b ? b.textContent.replace(/\\s+/g, ' ').trim() : '', top: b ? b.getBoundingClientRect().top - f.getBoundingClientRect().top : null,
                    h: b ? Math.round(b.getBoundingClientRect().height) : 0, pos: document.querySelector('#lfPos').innerText.replace(/\\s+/g, ' '), save: document.querySelector('#lfSave').textContent }; })()""")
                if screen == "day":
                    check("one_tap_button_says_what_it_logs", q["shown"] and q["txt"] == "Log 1 calico bass, released, here" and q["h"] >= 44 and q["top"] < 140, q)
                    check("one_tap_names_my_spot_within_a_quarter_mile", "At Gull Rock" in q["pos"] and "Far Pile" not in q["pos"], q["pos"])
                await shot(pg, f"log-one-tap-{screen}", "#logForm")
                if screen == "day":
                    await pg.evaluate("document.querySelector('#lfQuick').click()"); await pg.wait_for_timeout(2500)
                    db = await pg.evaluate(READ_DB)
                    new = [e for e in db if e["id"] != "k%03d" % (N[0] - 1)]
                    toast = await pg.evaluate("({ t: document.querySelector('#toast').textContent, undo: !!document.querySelector('#toast button.undo'), form: document.querySelector('#logForm').hidden })")
                    e = new[0] if len(new) == 1 else {}
                    check("one_tap_saves_exactly_the_defaults", len(new) == 1 and e.get("species") == "Calico bass" and e.get("kept") == "released" and e.get("count") == 1 and e.get("src") == "gps"
                          and abs(e.get("lat", 0) - FIXLL[0]) < 1e-4 and abs(e.get("lon", 0) - FIXLL[1]) < 1e-4 and e.get("bait") == "Plastic" and e.get("method") == "Drift" and e.get("size") is None
                          and isinstance(e.get("cond"), dict) and e["cond"].get("live") is True and "sun" in e["cond"] and "moon" in e["cond"], e)
                    check("one_tap_toast_with_undo", toast["form"] and toast["undo"] and toast["t"].startswith("Logged Calico bass"), toast)
                    await pg.evaluate("document.querySelector('#toast button.undo').click()"); await pg.wait_for_timeout(1200)
                    check("one_tap_undo_removes_it", len(await pg.evaluate(READ_DB)) == 1)
                    # a change in the form hides the button; Save saves what's on screen
                    await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(1500)
                    await pg.evaluate("document.querySelector('#lfStep [data-d=\"1\"]').click()"); await pg.wait_for_timeout(200)
                    hid1 = await pg.evaluate("(b => b.hidden || b.offsetParent === null)(document.querySelector('#lfQuick'))")
                    await pg.evaluate("document.querySelector('#lfClose').click()"); await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(1500)
                    await pg.fill('#lfNotes', 'x'); await pg.wait_for_timeout(200)
                    hid2 = await pg.evaluate("(b => b.hidden || b.offsetParent === null)(document.querySelector('#lfQuick'))")
                    await pg.evaluate("document.querySelector('#lfClose').click()"); await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(1500)
                    await pg.evaluate("document.querySelector('#lfSpecies button[data-obs]').click()"); await pg.wait_for_timeout(200)
                    hid3 = await pg.evaluate("(b => b.hidden || b.offsetParent === null)(document.querySelector('#lfQuick'))")
                    check("one_tap_hides_after_any_change_and_in_conditions_mode", hid1 and hid2 and hid3, [hid1, hid2, hid3])
                    txt = await pg.evaluate("document.querySelector('#logForm').innerText")
                    check("one_tap_no_banned_words", not banned(txt), banned(txt))
                check(f"{screen}_one_tap_no_page_errors", not errs and not leaked(outside), {"errs": errs, "out": outside[:3]})
                await ctx.close()
            # no GPS: the button says so
            ctx, pg, errs, outside = await page(log=[catch("Calico bass", 3)], marks=MARKS, extra=LAST)
            await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(11000)
            q = await pg.evaluate("(b => b && !b.hidden ? b.textContent.replace(/\\s+/g, ' ').trim() : null)(document.querySelector('#lfQuick'))")
            check("one_tap_no_gps_says_maps_center", q == "Log 1 calico bass, released, at the map’s center", q)
            await ctx.close()
            # storage blocked: no button
            ctx, pg, errs, outside = await page(log=[catch("Calico bass", 3)], extra=LAST, geo=FIXLL)
            await pg.evaluate("sfcT.v036.failLog(true)"); await pg.evaluate("document.querySelector('#btnCatch').click()"); await pg.wait_for_timeout(2000)
            check("one_tap_hidden_when_storage_blocked", await pg.evaluate("(b => !b || b.hidden || b.offsetParent === null)(document.querySelector('#lfQuick'))"))
            await ctx.close()

        # ================================================================================================ 4 and 5. Home's Wind cell
        if section('4 and 5'):
            nostation = lambda d: [s.pop(k, None) for s in d["stations"] for k in ("windKn", "windDir", "windT", "gustKn")]
            KEYS = {}
            for pt in (2, 10):
                ctx, pg, errs, outside = await page(now=nostation, port=pt)
                KEYS[pt] = await pg.evaluate("sfcT.home.fcKey()")
                await ctx.close()
            H = 36e5
            def fc(at_ms, kn=11.2, deg=45, grid=False, made=None, port=2):
                key = KEYS[port]
                t0 = MS - 3 * 3600000
                d = {"at": at_ms, "updated": "2026-12-11T17:00:00+00:00", "wind": [[t0 + i * 3600000, 3600000, kn * 1.852] for i in range(24)], "dir": [[t0 + i * 3600000, 3600000, deg] for i in range(24)], "gust": [], "wave": []}
                if grid: d.update(src="grid", made=made or at_ms)
                return f" localStorage.setItem('sfc.{key}', {json.dumps(json.dumps(d))});"
            CELL = """(() => { const c = [...document.querySelectorAll('#line .hcell')].find(x => x.querySelector('.hlab').textContent === 'Wind');
              return c && { val: c.querySelector('.hval').textContent.replace(/\\s+/g, ' ').trim(), sub: [...c.querySelectorAll('.hsub')].map(s => s.textContent.trim()), aria: document.querySelector('#line').getAttribute('aria-label') }; })()"""
            async def wind(**kw):
                c, pg2, e2, o2 = await page(**kw); await pg2.wait_for_timeout(600)
                r = await pg2.evaluate(CELL); return c, pg2, e2, r
            c, pg2, e2, r = await wind(now=nostation, extra=fc(MS - 20 * 60000))
            check("wind_no_station_shows_forecast_labeled", r and r["val"] == "NE 11 KN" and r["sub"] == ["Forecast"], r)
            check("wind_forecast_spoken", r and "forecast wind northeast 11 knots" in r["aria"].lower(), r and r["aria"])
            await shot(pg2, "home-wind-forecast-day", "#home"); await c.close()
            c, pg2, e2, r = await wind(now=nostation, extra=fc(MS - 20 * 60000), screen="night")
            await shot(pg2, "home-wind-forecast-night", "#home"); await c.close()
            c, pg2, e2, r = await wind(extra=fc(MS - 20 * 60000))
            check("wind_station_wins", r and r["sub"] != ["Forecast"] and "KN" in r["val"] or (r and r["val"] == "CALM"), r); await c.close()
            c, pg2, e2, r = await wind(now=nostation, extra=fc(MS - 13 * 3600000))
            check("wind_forecast_over_12h_old_dash", r and r["val"] == "—" and r["sub"] == ["None nearby"], r); await c.close()
            c, pg2, e2, r = await wind(now=nostation, extra=fc(MS - 20 * 60000, kn=0.4))
            check("wind_forecast_calm", r and r["val"] == "CALM" and r["sub"] == ["Forecast"], r); await c.close()
            c, pg2, e2, r = await wind(now=nostation)
            check("wind_no_forecast_saved_as_today", r and r["val"] == "—" and r["sub"] == ["None nearby"], r); await c.close()
            # Mexico: the wind map's copy (Ensenada)
            c, pg2, e2, o2 = await page(port=12, now=nostation); await pg2.wait_for_timeout(900)
            r = await pg2.evaluate(CELL)
            check("wind_mexico_forecast_from_the_wind_map", r and r["sub"] == ["Forecast, wind map"] and re.fullmatch(r"([NSEW]{1,3} )?\d+ KN|CALM", r["val"]), r); await c.close()

            # the warning's own range: the parser on recorded texts
            ctx, pg, errs, outside = await page()
            parsed = await pg.evaluate("ts => ts.map(t => sfcT.v036.windRange(t))", [t for t, _ in RANGES])
            for (t, want), got in zip(RANGES, parsed):
                check(f"warning_range_read_word_for_word: {t[:40] or 'empty'}", (got is None and want is None) or (got is not None and want is not None and all(got.get(k) == v for k, v in want.items())), {"got": got, "want": want})
            await ctx.close()
            def alert(event, zones, onset_h=-1, what=GALE655):
                return {"features": [{"properties": {"event": event, "onset": (FIX + datetime.timedelta(hours=onset_h)).isoformat(), "ends": (FIX + datetime.timedelta(hours=30)).isoformat(),
                        "headline": "test", "description": f"* WHAT...{what}\n\n* WHERE...test", "geocode": {"UGC": zones}}}]}
            # Long Beach: inshore zone PZZ655 (the Dec 12 case)
            c, pg2, e2, r = await wind(port=10, now=nostation, alerts=alert("Gale Warning", ["PZZ655"]), extra=fc(MS - 20 * 60000, port=10))
            if r is None or r["val"] == "—": pass
            check("warning_leads_with_its_range", r and r["val"] == "NE 15–25 KN G35" and r["sub"][:1] == ["Gale warning"], r)
            check("warning_second_line_is_the_forecast", r and len(r["sub"]) == 2 and r["sub"][1] == "Forecast NE 11 KN", r)
            check("warning_spoken_first", r and re.search(r"gale warning, northeast winds 15 to 25 knots, gusts to 35 knots.*forecast wind northeast 11 knots", r["aria"], re.I), r and r["aria"])
            chip = await pg2.evaluate("document.querySelector('#warnChip').textContent.trim()")
            check("warning_chip_unchanged", chip == "Gale warning", chip)
            LAP = """(() => { const k = [...document.querySelectorAll('#line > *')].map(e => e.getBoundingClientRect()); const bad = [];
              for (let i = 0; i + 1 < k.length; i++) if (k[i].right > k[i + 1].left + .5) bad.push(i);
              const line = document.querySelector('#line').getBoundingClientRect(), inner = document.querySelector('#mapTile .hinner').getBoundingClientRect();
              const low = Math.max(...[...document.querySelectorAll('#line .hcell > *')].map(e => e.getBoundingClientRect().bottom));
              return { bad, out: k.some(r => r.right > line.right + .5 || r.left < line.left - .5), clipped: low > inner.bottom + .5 }; })()"""
            lap = await pg2.evaluate(LAP)
            check("warning_cell_fits_no_overlap_390", not lap["bad"] and not lap["out"] and not lap["clipped"], lap)
            await shot(pg2, "home-wind-warning-day", "#home"); await c.close()
            c, pg2, e2, r = await wind(port=10, now=nostation, alerts=alert("Gale Warning", ["PZZ655"]), extra=fc(MS - 20 * 60000, port=10), vp=(320, 640))
            lap = await pg2.evaluate(LAP)
            check("warning_cell_fits_no_overlap_320", r and r["val"] == "NE 15–25 KN G35" and not lap["bad"] and not lap["out"] and not lap["clipped"], {"lap": lap, "r": r}); await c.close()
            c, pg2, e2, r = await wind(port=10, now=nostation, alerts=alert("Gale Warning", ["PZZ655"]), extra=fc(MS - 20 * 60000, port=10), screen="night")
            await shot(pg2, "home-wind-warning-night", "#home"); await c.close()
            base = None
            c, pg2, e2, base = await wind(port=10, now=nostation, alerts={"features": []}, extra=fc(MS - 20 * 60000, port=10)); await c.close()
            for name, al in (("later_start", alert("Gale Warning", ["PZZ655"], onset_h=3)), ("offshore_only", alert("Gale Warning", ["PZZ676"])),
                             ("seas_only", alert("Hazardous Seas Warning", ["PZZ655"], what="Combined seas 10 to 14 ft.")), ("unreadable", alert("Small Craft Advisory", ["PZZ655"], what="Winds strong at times."))):
                c, pg2, e2, r = await wind(port=10, now=nostation, alerts=al, extra=fc(MS - 20 * 60000, port=10))
                check(f"warning_{name}_cell_unchanged", r == base and base and base["val"] == "NE 11 KN", {"r": r, "base": base}); await c.close()
            # warnings not checked (the fetch fails, an old saved list): no range
            old_alerts = json.dumps({"at": MS - 3 * 3600000, "list": [{"event": "Gale Warning", "zones": ["PZZ655"], "onset": MS - 3600000, "ends": MS + 86400000, "what": GALE655, "rank": 3}]})
            c, pg2, e2, o2 = await page(port=10, now=nostation, extra=fc(MS - 20 * 60000, port=10) + f" localStorage.setItem('sfc.alerts', {json.dumps(old_alerts)});"); await pg2.wait_for_timeout(600)
            r = await pg2.evaluate(CELL)
            check("warning_not_checked_no_range", r == base, {"r": r, "base": base}); await c.close()
            # with a station: the station's reading is the second line
            c, pg2, e2, r = await wind(port=10, alerts=alert("Small Craft Advisory", ["PZZ655"], what="West winds 15 to 25 kt."))
            check("warning_with_station_second_line", r and r["val"] == "W 15–25 KN" and r["sub"][0] == "Small craft advisory" and (len(r["sub"]) == 2 and re.fullmatch(r"(Station|Buoy) ([NSEW]{1,3} )?\d+ KN|(Station|Buoy) calm", r["sub"][1]) or len(r["sub"]) == 2 and r["sub"][1].startswith("Forecast")), r)
            await c.close()

        # ================================================================================================ 7. uphill and downhill
        if section('7'):
            ctx, pg, errs, outside = await page()
            up = await pg.evaluate("pts => pts.map(([n, la, lo]) => sfcT.v036.upcoast(la, lo))", [[n, la, lo] for n, la, lo, *_ in UPCOAST])
            for (n, la, lo, want, tol), got in zip(UPCOAST, up):
                check(f"upcoast_bearing {n}", got is not None and ang(got, want) <= tol, {"got": got, "want": want, "tol": tol})
            far = await pg.evaluate("pts => pts.map(([n, la, lo]) => sfcT.v036.upcoast(la, lo))", [[n, la, lo] for n, la, lo in BEYOND])
            check("upcoast_none_beyond_the_ends", far == [None, None], far)
            # the cut-offs, at their edges: a 1 kn current at an angle from up-coast off Dana Point
            b0 = up[0]
            words = await pg.evaluate("""([la, lo, b0, offs]) => offs.map(o => { const r = (b0 + o) * Math.PI / 180, kn = 1 / 1.94384;
                return sfcT.curDesc({ u: kn * Math.sin(r), v: kn * Math.cos(r), lat: la, lon: lo }).word; })""", [33.40, -117.75, b0, [0, 44, 46, 69, 71, 109, 111, 134, 136, 180, -44, -46, -71]])
            check("current_words_cut_offs", words == ["Uphill", "Uphill", "Slight uphill", "Slight uphill", "Across the coast", "Across the coast", "Slight downhill", "Slight downhill", "Downhill", "Downhill",
                                                      "Uphill", "Slight uphill", "Across the coast"], words)
            slack = await pg.evaluate("sfcT.curDesc({ u: 0.02, v: 0.02, lat: 33.4, lon: -117.75 }).word")
            check("current_words_slack_under_0_1_kn", slack == "Slack", slack)
            beyond = await pg.evaluate("sfcT.curDesc({ u: 0, v: 0.5, lat: 34.47, lon: -120.55 })")
            check("current_beyond_the_line_compass_only", beyond and beyond["word"] == "Toward N", beyond)
            # Long Beach: an eastward current runs DOWN the coast there (the coast runs east-west); 330 called it "slight" or "across"
            lb = await pg.evaluate("sfcT.curDesc({ u: 0.4, v: 0, lat: 33.70, lon: -118.15 }).word")
            check("current_long_beach_east_is_downhill", lb == "Downhill", lb)
            # Kyle, Dec 14: island shores get their own uphill and downhill. Off San Clemente Island's east side a current running up the island (toward 320)
            # is uphill, and down it (toward 140) downhill; by the mainland directly inshore (about 262) it was "slight" either way. Slight stays 45 to 70 degrees.
            isl = await pg.evaluate("[320, 140, 20].map(d => { const r = d * Math.PI / 180, kn = 0.6 / 1.94384; return sfcT.curDesc({ u: kn * Math.sin(r), v: kn * Math.cos(r), lat: 32.95, lon: -118.50 }).word; })")
            check("current_along_an_islands_coast_is_uphill_or_downhill_by_the_island", isl[:2] == ["Uphill", "Downhill"] and isl[2] == "Slight uphill", isl)
            note = await pg.evaluate("document.querySelector('#curNote') ? document.querySelector('#curNote').textContent : ''")
            check("current_note_drops_the_fixed_bearing", "330" not in note and "°T" not in note, note)
            # Home's Current cell: the way the water moves, never Northbound/Southbound
            cells = await pg.evaluate("sfcT.home.lineCells().cells.filter(c => c.label === 'Current')")
            check("home_current_sub_says_the_way_it_moves", cells and re.fullmatch(r"Toward [NSEW]{1,3}|Under 0\.1 kn", cells[0]["sub"]), cells)
            # an old catch keeps the word it was saved with
            check("current_no_page_errors", not errs and not leaked(outside), {"errs": errs, "out": outside[:3]})
            await ctx.close()
            # the grid itself: published with the currents, one bearing per cell, and the pipeline's along-coast part uses each cell's
            cd = importlib.import_module('coastdir')
            g = cd.grid()
            check("coastdir_grid_shape", g["step"] == 0.05 and g["nx"] * g["ny"] == len(base64.b64decode(g["b"])) and g["lat0"] <= 30.31 and g["lat1"] >= 34.49 and g["lon0"] <= -120.6, {k: g[k] for k in g if k != "b"})
            for n, la, lo, want, tol in UPCOAST:
                v = cd.bearing(la, lo, g)
                check(f"coastdir_python_matches_js {n}", v is not None and ang(v, want) <= tol, v)
            check("coastdir_python_none_beyond", [cd.bearing(la, lo, g) for _, la, lo in BEYOND] == [None, None])
            fcm = importlib.import_module('forecast_currents')
            src = {f: open(os.path.join(ROOT, 'pipeline', f)).read() for f in ('currents.py', 'forecast_currents.py', 'model_currents.py', 'baja.py')}
            check("pipeline_no_fixed_330_left", not any(re.search(r"UPHILL\s*=\s*330", s) for s in src.values()) and all("coastdir" in s for s in src.values()),
                  {f: bool(re.search(r"UPHILL\s*=\s*330", s)) for f, s in src.items()})
            la_lb, lo_lb = 33.70, -118.15
            al = fcm.along(0.4, 0.0, la_lb, lo_lb)
            check("pipeline_along_uses_the_cell_bearing", al is not None and al < -0.3, al)
            appjs = open(os.path.join(ROOT, 'web', 'app.js')).read()
            check("app_carries_the_same_grid_as_the_pipeline", g["b"] in appjs and '"coast": coastdir.published()' in src['currents.py'])
            say(f"INFO coast bearing grid: {g['nx']}x{g['ny']} cells, {len(g['b'])} characters in currents.json")

        # ================================================================================================ 8. Kyle's four groups everywhere
        # Kyle, Dec 14, 7:44 AM: "Four fish groups everywhere (rates, Layers target species, Trip plan)". Layers › Target species and the Trip plan's fish
        # picker use the same groups as Log a catch, in the same order; a group with no fish there (Bait: no map preset, no Trip plan rules) is left out.
        if section('8'):
            ctx, pg, errs, outside = await page(log=LOG)
            gl = await pg.evaluate("[...document.querySelectorAll('#presets h3.chipgrp')].map(h => [h.textContent.trim(), [...h.nextElementSibling.querySelectorAll('button[data-preset]')].map(b => b.dataset.preset)])")
            sp = await pg.evaluate("sfcT.v036.presetFish ? sfcT.v036.presetFish() : null")   # data-preset -> the fish's name
            named = [[h, [(sp or {}).get(k) for k in ks]] for h, ks in gl]
            want = [[g, [f for f in fs if f in (sp or {}).values()]] for g, fs in GROUPS]; want = [w for w in want if w[1]]
            check("layers_target_species_in_kyles_groups_in_his_order", sp and named == want, {"got": named, "want": want})
            check("layers_every_target_species_still_there", sp and sorted(k for _, ks in gl for k in ks) == sorted(sp.keys()), {"got": gl, "presets": sp})
            pf = await pg.evaluate("[...document.querySelectorAll('#planFish optgroup')].map(g => [g.label, [...g.querySelectorAll('option')].map(o => o.value)])")
            mine = next((o for l, o in pf if l == "In your log"), [])
            grp = [[l, o] for l, o in pf if l not in ("In your log", "More")]
            fishes = await pg.evaluate("Object.keys(sfcT.plan.fishWhere())")
            want = [[g, [f for f in fs if f in fishes and f not in mine]] for g, fs in GROUPS]; want = [w for w in want if w[1]]
            check("trip_plan_picker_in_kyles_groups_in_his_order", grp == want, {"got": pf, "want": want})
            check("trip_plan_picker_best_bet_first_then_your_log", (await pg.evaluate("document.querySelector('#planFish option').value")) == "best" and pf and pf[0][0] == "In your log", pf[:1])
            check("groups_no_page_errors", not errs, errs)
            await ctx.close()
        await b.close()

    print(f"{passes} passed, {len(fails)} failed")
    if fails: print("FAILED:", fails); sys.exit(1)

asyncio.run(main())
