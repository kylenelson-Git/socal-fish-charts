"""The Log book page, slices 2 to 6 (spec: "Log book page: the requirement", criteria 4 to 9 and the "Build slices" rows 2 to 6;
acceptance criteria in plans/requirements/logbook-slices-2-6.md). Kyle Dec 13: build them next after v0.35.0.
  2 catch details (CFG.pages.logDetail)      3 Bring in, save out (logIO)     4 Patterns with counts (logPatterns)
  5 My spots with Spot match (logSpots)      6 tide, moon and light filled in for old catches (logFill)
Each slice has its own switch; off is slice 1 as it was (tools/test_logbook.py checks that way). Every catch, spot and position
here is invented. Nothing may leave the phone: the test server is the only host, and no request may hold a catch or spot position.
    python3 tools/run_gate.py --only test_logbook2.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_logbook2.py)"""
import asyncio, datetime, json, math, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('LOGBOOK_SHOTS', '/tmp/logbook2-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment (12:15 PM in San Diego)
LA = datetime.timezone(datetime.timedelta(hours=-8))           # Pacific standard time all through these invented dates
ON = r"(?:true|!0)"
def off(k): return (r"(pages:\s*\{[^}]*?" + k + r":\s*)" + ON, r"\1false")
BANNED = [r"no[- ]?go\b", r"go for it", r"\bsafe\b", r"\bAI\b", r"undefined", r"NaN", r"\bnull\b", r"\[object"]
def banned(text): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in BANNED if re.search(w, t, re.I if w != r"\bAI\b" else 0)]

# ---------- invented spots and catches (made-up names and positions) ----------
SPOTS = {"Gull Rock": (32.861, -117.402), "Tin Can Reef": (32.705, -117.331), "Mile 9 Kelp": (32.792, -117.318)}
MARKS = [{"name": "Gull Rock", "lat": 32.861, "lon": -117.402, "type": "reef", "t": "2026-09-01T15:00:00Z"},
         {"name": "Tin Can Reef", "lat": 32.705, "lon": -117.331, "type": "reef", "t": "2026-09-02T15:00:00Z"},
         {"name": "Mile 9 Kelp", "lat": 32.792, "lon": -117.318, "type": "kelp", "t": "2026-09-03T15:00:00Z"},
         {"name": "Rock Pile 3", "lat": 32.95, "lon": -117.30, "type": "pin", "t": "2026-10-05T15:00:00Z"}]
MOON = {"new": ("New moon", 3), "cres": ("Waxing crescent", 30), "half": ("First quarter", 50), "gib": ("Waxing gibbous", 70), "full": ("Full moon", 98)}
N = [0]
def entry(sp, day, hm, spot, count=1, sst=None, tide=("in", 70, None), moon="gib", sun="day", depth=40, bait="Sardine", size=None, cur=None, cond=True, obs=False, notes="", photo=False):
    i = N[0]; N[0] += 1
    when = datetime.datetime(2026, day[0], day[1], hm[0], hm[1], tzinfo=LA)
    la, lo = SPOTS[spot]
    c = None
    if cond:
        rising = tide[0] != "out"; since = "low" if rising else "high"
        c = {"live": True, "spot": {"n": spot, "nm": 0.2}, "depthFt": depth,
             "tide": {"rising": rising, "since": since, "sinceMin": tide[1], "ft": 2.1, "swing": 3.9, "station": "La Jolla"},
             "sun": {"phase": sun, "txt": {"day": "2h 00m after sunrise", "dawn": "20 min before sunrise", "dusk": "15 min after sunset", "night": "after dark"}[sun]},
             "moon": {"name": MOON[moon][0], "lit": MOON[moon][1]}}
        if tide[2] is not None: c["tide"]["next"] = {"type": "high" if rising else "low", "t": int(when.timestamp() * 1000) + tide[2] * 60000, "ft": 4.2}
        if sst is not None: c["sst"] = {"f": sst}
        if cur: c["cur"] = {"kn": 0.6, "dir": 140, "word": cur, "comp": "SE"}
    e = {"id": f"k{i:03d}", "v": 1, "t": when.astimezone(UTC).isoformat().replace("+00:00", "Z"), "lat": la + i * 0.0001, "lon": lo, "src": "gps",
         "species": sp, "count": 0 if obs else count, "kept": None if obs else "kept", "size": {"v": size, "u": "lb"} if size else None, "bait": bait, "method": "Drift",
         "notes": notes, "photo": "p000" if photo else None, "cond": c}
    if obs: e["obs"] = True
    return e
LOG = [
    # trip 1: Dec 9, Gull Rock
    entry("Yellowtail", (12, 9), (7, 10), "Gull Rock", count=3, sst=67.2, size=18, bait="Surface iron", depth=45, cur="Uphill", notes="Birds working the kelp line", photo=True),
    entry("Yellowtail", (12, 9), (8, 45), "Gull Rock", count=1, sst=67.8, size=12, depth=50, cur="Uphill"),
    entry("Yellowtail", (12, 9), (10, 5), "Gull Rock", obs=True, sst=67.5),   # conditions only: never a fish
    # trip 6: Dec 7, Gull Rock (calico, too few for a pattern)
    entry("Calico bass", (12, 7), (9, 0), "Gull Rock", sst=66.8, bait="Plastic"),
    entry("Calico bass", (12, 7), (9, 40), "Gull Rock", sst=67.1, bait="Plastic"),
    # trip 2: Dec 3, Tin Can Reef (a bonito logged with no conditions)
    entry("Yellowtail", (12, 3), (6, 50), "Tin Can Reef", count=2, sst=66.4, moon="full", sun="dawn", depth=95, bait="Surface iron", size=15),
    entry("Bonito", (12, 3), (8, 0), "Tin Can Reef", cond=False, bait="Feather"),
    # trip 3: Nov 27, Mile 9 Kelp (on the slack: 12 minutes after the low)
    entry("Yellowtail", (11, 27), (6, 30), "Mile 9 Kelp", count=2, sst=68.1, tide=("in", 12, None), moon="new", depth=140, bait="Live squid", size=31),
    entry("White seabass", (11, 27), (7, 15), "Mile 9 Kelp", sst=68.0, tide=("in", 20, None), bait="Live squid", size=28),
    # trip 4: Nov 21, Gull Rock
    entry("Yellowtail", (11, 21), (9, 20), "Gull Rock", count=1, sst=64.5, moon="half", depth=40, size=14),
    entry("Yellowtail", (11, 21), (16, 50), "Gull Rock", count=1, sst=62.0, moon="half", sun="dusk", depth=25),
    # trip 5: Nov 15, Tin Can Reef (on the slack: 15 minutes after the low)
    entry("Yellowtail", (11, 15), (11, 0), "Tin Can Reef", count=2, sst=69.5, tide=("in", 15, None), moon="cres", depth=70, bait="Live squid", size=22),
]
BY = {e["id"]: e for e in LOG}

# ---------- the rules, worked out here independently of the app ----------
SLACK_MIN, MIN_FISH, MIN_TRIPS = 30, 5, 3
def stage(e):
    td = e["cond"]["tide"]
    if 0 <= td["sinceMin"] <= SLACK_MIN: return "slack-" + td["since"]
    nx = td.get("next")
    if nx:
        m = (nx["t"] - datetime.datetime.fromisoformat(e["t"].replace("Z", "+00:00")).timestamp() * 1000) / 60000
        if 0 <= m <= SLACK_MIN: return "slack-" + nx["type"]
    return "incoming" if td["rising"] else "outgoing"
def la_day(e): return datetime.datetime.fromisoformat(e["t"].replace("Z", "+00:00")).astimezone(LA).date().isoformat()
def trip(e): return (la_day(e), e["cond"]["spot"]["n"] if e["cond"] else None)
def water(f): return "lt63" if f < 63 else "63-66" if f < 66 else "66-69" if f < 69 else "69+"
FISHES = [e for e in LOG if not e.get("obs")]
def tally(sp, get):
    out = {}
    for e in FISHES:
        if sp and e["species"] != sp: continue
        k = get(e)
        if k is None: continue
        b = out.setdefault(k, [0, set()]); b[0] += e["count"]; b[1].add(trip(e))
    return out
def nm(a, b):   # nautical miles, flat-earth (as close as the app needs within half a mile)
    dy = (a[0] - b[0]) * 60; dx = (a[1] - b[1]) * 60 * math.cos(math.radians(a[0])); return math.hypot(dx, dy)

SEED = """async ([es, photo]) => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1);
  r.onupgradeneeded = () => { const d = r.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  let blob = null; if (photo) { const c = document.createElement('canvas'); c.width = 120; c.height = 90; const g = c.getContext('2d'); g.fillStyle = '#2b5d78'; g.fillRect(0, 0, 120, 90); blob = await new Promise(r => c.toBlob(r, 'image/png')); }
  await new Promise((res, rej) => { const tx = db.transaction(['log', 'photos'], 'readwrite'); for (const e of es) tx.objectStore('log').put(e); if (blob) tx.objectStore('photos').put(blob, 'p000'); tx.oncomplete = res; tx.onerror = () => rej(tx.error); });
  db.close(); return true; }"""
READ_DB = """async () => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const all = await new Promise((res, rej) => { const tx = db.transaction('log', 'readonly'), q = tx.objectStore('log').getAll(); q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error); }); db.close(); return all; }"""
STATE = """(() => { const p = document.querySelector('#hlog'), bar = document.querySelector('#hbar'), vis = s => { const e = document.querySelector(s); return !!e && !e.hidden && e.offsetParent !== null; };
  return { sec: document.body.dataset.sec, page: !!p && !p.hidden, mark: bar ? [...bar.querySelectorAll('[aria-current=page]')].map(b => b.dataset.bar) : [],
    view: p ? p.dataset.view || '' : '', main: vis('#hlogMain'), detail: vis('#hlogDetail'), io: vis('#hlogIO'), pat: vis('#hlogPat'), spots: vis('#hlogSpots'),
    tabs: p ? [...p.querySelectorAll('.hlogtabs [aria-pressed=true]')].map(b => b.dataset.lt) : [], sheet: document.querySelector('#sheet').dataset.state,
    panel: [...document.querySelectorAll('.panel')].filter(x => !x.hidden && x.offsetParent !== null).map(x => x.id),
    form: !document.querySelector('#logForm').hidden, addSpots: !document.querySelector('#addSpots').hidden, spotForm: !document.querySelector('#spotForm').hidden,
    routebar: !document.querySelector('#routebar').hidden }; })()"""
TXT = "(s => { const e = document.querySelector(s); return e ? e.innerText.replace(/[ \\t]+/g, ' ') : ''; })"
CONTRAST = """(sel => { const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = c.match(/[\\d.]+/g); return m.length > 3 ? +m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return 'rgb(10, 11, 12)'; };
  const out = []; for (const el of document.querySelectorAll(sel)) { if (!el.offsetParent) continue;
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const a = lum(getComputedStyle(el).color), b = lum(bg(el)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (r < 4.5) out.push([el.className || el.tagName, el.textContent.trim().slice(0, 30), r.toFixed(2)]); } return out; })"""
TARGETS = """(sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null && !e.disabled)
  .map(e => { const r = e.getBoundingClientRect(); return [e.id || e.dataset.act || e.dataset.fv || e.dataset.lt || e.className, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w > 0 && (w < 44 || h < 44)))"""
NAMES = """[...document.querySelectorAll('#hlog button, #hlog input')].filter(e => e.offsetParent !== null).filter(e => !(e.getAttribute('aria-label') || e.innerText.trim() || (e.labels && e.labels.length))).map(e => e.outerHTML.slice(0, 80))"""
OVERFLOW = "(() => { const p = document.querySelector('#hlog'); return [...p.querySelectorAll('*')].filter(e => e.offsetParent !== null && e.getBoundingClientRect().right > innerWidth + 1).map(e => (e.id || e.className || e.tagName) + ':' + Math.round(e.getBoundingClientRect().right)) .concat([...p.querySelectorAll('button, h1, h2, h3, label')].filter(e => e.offsetParent !== null && e.scrollWidth > e.clientWidth + 1).map(e => (e.id || e.className) + ' clipped')).slice(0, 8); })()"
# Night vision: red only (the same rules as tools/test_styles.py)
NVCOLORS = """(sel => { const ch = c => (c.match(/[\\d.]+/g) || []).map(Number);
  const L = (r, g, b) => [r, g, b].map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  const bad = []; const test = (el, prop, c) => { if (!c || c === 'none' || !/rgb/.test(c)) return; for (const m of c.matchAll(/rgba?\\([^)]*\\)/g)) { const [r, g, b, a] = ch(m[0]); if (a === 0) continue;
      if (b > 0 || g > .42 * r + .5 || L(r, g, b) > .25) bad.push([el.id || String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className).slice(0, 20) || el.tagName, prop, m[0]]); } };
  for (const root of document.querySelectorAll(sel)) for (const el of [root, ...root.querySelectorAll('*')]) {
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[hidden]') || !el.getClientRects().length) continue;
    if (el.closest('.hcbody, #p-trip > :not(#hpgYour)')) continue;   // the old boxes: drawn through the Night vision filter (the pixels are checked)
    const text = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (text) test(el, 'color', cs.color);
    test(el, 'background', cs.backgroundColor + ' ' + cs.backgroundImage); if (parseFloat(cs.borderTopWidth) > 0) test(el, 'border', cs.borderTopColor);
    if (el instanceof SVGElement) { test(el, 'stroke', cs.stroke); test(el, 'fill', cs.fill); }
    if (cs.boxShadow !== 'none') test(el, 'shadow', cs.boxShadow); if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) test(el, 'outline', cs.outlineColor); }
  return bad.slice(0, 20); })"""
NVPIX = """(async b64 => { const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode(); const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
  const x = c.getContext('2d'); x.drawImage(img, 0, 0); const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0, worst = null, maxR = 0;
  for (let i = 0; i < d.length; i += 4) { const r = d[i], g = d[i + 1], bl = d[i + 2]; if (r > maxR) maxR = r; if (bl > 3 || g > .42 * r + 4) { n++; if (!worst) worst = [r, g, bl, (i / 4) % c.width, Math.floor(i / 4 / c.width)]; } }
  return { bad: n, worst, maxR, total: d.length / 4 }; })"""
EMOJI = "[...document.querySelector('#hlog').innerText.matchAll(/\\p{Extended_Pictographic}/gu)].map(m => m[0])"

fails, passes = [], 0
LOGF = open(os.path.join(OUT, 'test_logbook2.log'), 'w')
def say(line): print(line, flush=True); LOGF.write(line + "\n"); LOGF.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(log=LOG, photo=True, vp=(390, 844), patch=None, extra=None, marks=MARKS, screen="day", wait=900, at=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', accept_downloads=True)
            st0 = {"port": 2, "screen": screen, "nightRed": False}
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', " + json.dumps(json.dumps(st0)) + "); localStorage.setItem('sfc.portSet', '1');"
                                      " localStorage.setItem('sfc.ver', JSON.stringify('0.31.1')); localStorage.setItem('sfc.lastBackup', '" + str(int((FIX - datetime.timedelta(days=3)).timestamp() * 1000)) + "');"
                                      " if (!localStorage.getItem('sfc.marks')) localStorage.setItem('sfc.marks', " + json.dumps(json.dumps(marks)) + "); } catch (e) {}" + (extra or ""))
            pg = await ctx.new_page(); errs, outside = [], []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await (pg.clock.install(time=at) if at else pg.clock.set_system_time(FIX))
            await pg.route("**/sw.js", lambda r: r.abort())
            def gate(r):
                u = r.request.url
                if u.startswith(BASE): return r.continue_()
                outside.append(u[:200]); return r.abort()
            await pg.route('**/*', gate)
            if patch:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat, to in patch:
                        body, n = re.subn(pat, to, body, count=1)
                        if n != 1: errs.append(f"switch not found in app.js as served: {pat}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            if log:
                await pg.evaluate(SEED, [log, photo]); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs, outside
        st = lambda pg: pg.evaluate(STATE)
        txt = lambda pg, s: pg.evaluate(TXT + f"({json.dumps(s)})")
        async def tap(pg, sel, ms=500): await pg.click(sel); await pg.wait_for_timeout(ms)
        async def openlog(pg):   # from the map (no bottom bar there) by way of its Home button
            if await pg.is_hidden('#home') and await pg.is_hidden('#hbar'): await tap(pg, '#brandHome', 600)
            await tap(pg, '#tiles [data-go=log]' if await pg.is_visible('#home') else '#hbar [data-bar=log]', 900)
        async def looks(pg, view, name):   # contrast, targets and names, in the view as it stands
            con = await pg.evaluate(CONTRAST + "('#hlog *')"); tg = await pg.evaluate(TARGETS + "('#hlog button, #hlog input')"); nmz = await pg.evaluate(NAMES); emo = await pg.evaluate(EMOJI)
            check(f"{view}_{name}_text_contrast_at_least_4_5_to_1", not con, con)
            check(f"{view}_{name}_every_control_at_least_44_px_and_named", not tg and not nmz, {"small": tg, "unnamed": nmz})
            check(f"{view}_{name}_no_emoji", not emo, emo)
        shots = os.environ.get('LOGBOOK2_SCREENS')   # when set, the iPhone-size screens for Kyle are saved there too
        async def shot(pg, name):
            await pg.screenshot(path=f"{OUT}/{name}.png")
            if shots: os.makedirs(shots, exist_ok=True); await pg.screenshot(path=f"{shots}/{name}.png")

        for screen in ("day", "night"):
            # ======== slice 2: catch details ========
            ctx, pg, errs, outside = await page(screen=screen)
            await openlog(pg)
            await tap(pg, '#hlogFilt', 300); await tap(pg, '#hlogPanel [data-fk=fish] [data-fv="Yellowtail"]', 300); await tap(pg, '#hlogFilt', 300)
            c_before = await txt(pg, '#hlogCount')
            await pg.evaluate("document.querySelector('#hlog').scrollTo({ top: 260 })"); await pg.wait_for_timeout(200)
            y0 = await pg.evaluate("document.querySelector('#hlog').scrollTop")
            await tap(pg, '#hlogList .hlrow[data-id="k000"]', 700); s = await st(pg)
            check(f"{screen}_a_catch_opens_its_own_details_on_the_page_with_log_book_still_marked", s["detail"] and not s["main"] and s["page"] and s["mark"] == ["log"] and s["sec"] == "log", s)
            d = await txt(pg, '#hlogDetail')
            await shot(pg, f"detail-{screen}")
            if screen == "day":
                check("the_details_title_is_the_fish_and_count_with_day_time_spot_and_kept", re.search(r"Yellowtail\s*×\s*3", d, re.I) and re.search(r"Wed, Dec 9", d) and re.search(r"7:10", d) and re.search(r"Gull Rock", d) and re.search(r"kept", d, re.I), d[:400])
                rows = await pg.evaluate("[...document.querySelectorAll('#hlogDetail .hlogcond dt')].map((t, i) => [t.innerText.trim(), t.nextElementSibling.innerText.trim()])")
                lab = [r[0] for r in rows]; val = dict(rows)
                check("every_condition_has_a_row_water_tide_moon_light_current_wind_waves_depth", all(k in lab for k in ["Water", "Tide", "Moon", "Light", "Current", "Wind", "Waves", "Depth"]), rows)
                check("a_condition_the_catch_lacks_reads_not_saved", val.get("Wind") == "Not saved" and val.get("Waves") == "Not saved" and re.search(r"67\.2", val.get("Water", "")), rows)
                check("the_tide_row_names_the_stage_in_words", re.search(r"incoming", val.get("Tide", ""), re.I), val.get("Tide"))
                check("size_bait_method_and_notes_show_under_the_conditions", re.search(r"18 lb", d) and re.search(r"Surface iron", d) and re.search(r"Drift", d) and re.search(r"Birds working the kelp line", d), d[-400:])
                check("details_never_show_a_dash_blank_or_broken_value", not banned(d) and not re.search(r"(^|\s)—(\s|$)", d), banned(d))
                btns = await pg.evaluate("[...document.querySelectorAll('#hlogDetail [data-act]')].map(b => b.dataset.act + ':' + b.innerText.trim())")
                check("details_have_edit_on_chart_and_route", any(x.startswith("edit:") for x in btns) and any(x.startswith("chart:") for x in btns) and any(x.startswith("route:") for x in btns), btns)
            await looks(pg, "details", screen)
            await tap(pg, '#hlogDetail [data-act=back]', 600); s = await st(pg)
            c_after = await txt(pg, '#hlogCount'); y1 = await pg.evaluate("document.querySelector('#hlog').scrollTop")
            check(f"{screen}_back_returns_to_the_list_with_the_same_filters_and_place", s["main"] and not s["detail"] and c_after == c_before and abs(y1 - y0) < 40, {"s": s, "c": [c_before, c_after], "y": [y0, y1]})
            if screen == "day":
                await tap(pg, '#hlogClear', 400)
                await tap(pg, '#hlogList .hlrow[data-id="k006"]', 600)   # the bonito logged with no conditions
                rows = dict(await pg.evaluate("[...document.querySelectorAll('#hlogDetail .hlogcond dt')].map(t => [t.innerText.trim(), t.nextElementSibling.innerText.trim()])"))
                d2 = await txt(pg, '#hlogDetail')
                # (slice 6 works out its moon and light when the page opens: those say so; everything else was never saved)
                check("a_catch_with_no_conditions_shows_every_one_as_not_saved_and_says_why", rows and all(v == "Not saved" for k, v in rows.items() if k not in ("Moon", "Light"))
                      and all(re.search(r"Worked out from the time and place", rows.get(k, "")) for k in ("Moon", "Light")) and re.search(r"No conditions were saved", d2), {"rows": rows, "d": d2[:300]})
                await tap(pg, '#hlogDetail [data-act=back]', 400)
                await tap(pg, '#hlogList .hlrow[data-id="k007"]', 600)   # 12 minutes after the low
                tide = await pg.evaluate("(r => r ? r.nextElementSibling.innerText : '')([...document.querySelectorAll('#hlogDetail .hlogcond dt')].find(t => t.innerText.trim() === 'Tide'))")
                check("a_catch_on_the_slack_says_slack_low_in_its_tide_row", re.search(r"slack \(low\)", tide, re.I), tide)
                await tap(pg, '#hlogDetail [data-act=edit]', 800); s = await st(pg)
                check("edit_in_the_details_opens_the_catch_form", s["form"], s)
                await pg.evaluate("document.querySelector('#logForm').hidden = true"); await pg.wait_for_timeout(300)
                await tap(pg, '#hlogDetail [data-act=route]', 900); s = await st(pg)
                check("route_in_the_details_draws_a_route_to_the_catch_on_the_map", s["sec"] == "map" and s["routebar"] and not s["page"], s)
                await pg.evaluate("document.querySelector('#rbClose') && document.querySelector('#rbClose').click()"); await pg.wait_for_timeout(300)
                await openlog(pg); s = await st(pg)
                check("coming_back_after_route_lands_on_the_list", s["main"] and not s["detail"], s)
                await tap(pg, '#hlogList .hlrow[data-id="k000"]', 600); await tap(pg, '#hlogDetail [data-act=chart]', 900); s = await st(pg)
                check("on_chart_in_the_details_shows_the_catch_on_the_map", s["sec"] == "map" and not s["page"], s)
                # a catch tapped on the map opens straight into its details
                await pg.evaluate("(sfcT.map.setView([32.861, -117.402], 15), true)"); await pg.wait_for_timeout(900)
                ck = await pg.evaluate("document.querySelectorAll('.ck').length")
                if ck:
                    await pg.evaluate("(() => { const all = [...document.querySelectorAll('.ck')]; const r = el => el.getBoundingClientRect(); all.sort((a, b2) => Math.hypot(r(a).x - innerWidth / 2, r(a).y - innerHeight / 2) - Math.hypot(r(b2).x - innerWidth / 2, r(b2).y - innerHeight / 2)); all[0].click(); })()")
                    await pg.wait_for_timeout(1200)
                s = await st(pg); d3 = await txt(pg, '#hlogDetail')
                check("a_catch_tapped_on_the_map_opens_straight_into_its_details", ck and s["page"] and s["detail"] and re.search(r"Gull Rock", d3), {"markers": ck, "s": s})
            check(f"{screen}_no_page_errors_details", not errs, errs)
            await ctx.close()

            # ======== slice 3: Bring in, save out ========
            due = f"localStorage.setItem('sfc.lastBackup', '{int((FIX - datetime.timedelta(days=40)).timestamp() * 1000)}');" if screen == "night" else ""
            ctx, pg, errs, outside = await page(screen=screen, extra=due)
            await openlog(pg); await tap(pg, '#hlogBackup', 700); s = await st(pg)
            check(f"{screen}_backup_opens_bring_in_save_out_on_the_page", s["io"] and not s["main"] and s["page"] and s["mark"] == ["log"], s)
            io = await txt(pg, '#hlogIO')
            await shot(pg, f"backup-{screen}")
            nlog = len(LOG)
            if screen == "day":
                check("the_screen_is_titled_bring_in_save_out", re.search(r"bring in, save out", io, re.I), io[:200])
                check("the_backup_card_says_when_the_last_backup_was_and_its_age", re.search(r"Last backup: \w{3} \d+, 3 days ago", io), io[:400])
                check("the_backup_card_says_what_a_backup_holds_now", re.search(rf"{nlog} catches", io) and re.search(r"1 photo\b", io) and re.search(r"4 spots", io), io[:500])
                rows = await pg.evaluate("[...document.querySelectorAll('#hlogIO [data-io]')].map(b => [b.dataset.io, b.closest('.hlio').innerText.replace(/\\s+/g, ' ').trim()])")
                keys = [r[0] for r in rows]
                check("rows_back_up_everything_restore_add_spots_export_csv_and_share_my_spots", keys == ["backup", "restore", "add", "csv", "share"], rows)
                check("each_row_says_in_one_plain_line_what_it_does", all(len(r[1].split()) >= 5 for r in rows), rows)
                check("a_line_says_backups_and_exports_hold_exact_spots_and_to_keep_them_private", re.search(r"exact spots", io) and re.search(r"private", io, re.I), io[-300:])
                # the spreadsheet: two taps (the first says what it holds), then the file
                got = []
                pg.on('download', lambda dl: got.append(dl.suggested_filename))
                await tap(pg, '#hlogIO [data-io=csv]', 500)
                warn = await txt(pg, '#hlogIO [data-io=csv]')
                check("export_spreadsheet_first_tap_says_it_holds_every_catchs_exact_spot_and_makes_no_file", not got and re.search(r"exact spot", warn, re.I) and re.search(r"tap again", warn, re.I), {"got": got, "warn": warn})
                async with pg.expect_download(timeout=8000) as dl: await pg.click('#hlogIO [data-io=csv]')
                f = await dl.value; name = f.suggested_filename; body = open(await f.path()).read()
                check("export_spreadsheet_second_tap_saves_the_catch_spreadsheet", name.startswith("catch-log-") and name.endswith(".csv") and body.startswith("date,time,species") and body.count("\n") == nlog + 1, {"name": name, "lines": body.count("\n")})
                await tap(pg, '#hlogIO [data-io=share]', 500)
                warn = await txt(pg, '#hlogIO [data-io=share]')
                check("share_my_spots_first_tap_says_who_could_see_them", re.search(r"4 spots", warn) and re.search(r"tap again", warn, re.I), warn)
                async with pg.expect_download(timeout=8000) as dl: await pg.click('#hlogIO [data-io=share]')
                f = await dl.value; body = open(await f.path()).read()
                check("share_my_spots_second_tap_makes_the_gpx_file_of_your_spots", f.suggested_filename == "my-fishing-spots.gpx" and body.count("<wpt") == 4, f.suggested_filename)
                async with pg.expect_download(timeout=8000) as dl: await pg.click('#hlogIO [data-io=backup]')
                f = await dl.value
                check("back_up_everything_saves_the_backup_file", f.suggested_filename.startswith("saltwater-dashboard-backup-"), f.suggested_filename)
                await pg.click("#bkConfirm")
                await pg.wait_for_timeout(600); io2 = await txt(pg, '#hlogIO')
                check("after_a_backup_the_card_says_today", re.search(r"Last backup: \w{3} \d+, today", io2), io2[:200])
                try:
                    async with pg.expect_file_chooser(timeout=4000) as fc: await pg.click('#hlogIO [data-io=restore]')
                    ok = (await fc.value) is not None
                except Exception: ok = False
                check("restore_a_backup_asks_for_the_backup_file", ok)
                await tap(pg, '#hlogIO [data-io=add]', 700); s = await st(pg)
                check("add_spots_opens_the_add_spots_card", s["addSpots"], s)
                await pg.evaluate("document.querySelector('#addSpots').hidden = true"); await pg.wait_for_timeout(300)
                await openlog(pg)
                if not (await st(pg))["io"]: await tap(pg, '#hlogBackup', 500)
            else:
                cls = await pg.evaluate("document.querySelector('#hlogIO .hlogbk').className")
                check("a_due_backup_has_the_orange_border_and_its_age_in_words", "due" in cls and re.search(r"6 weeks ago", io) and re.search(r"time for a backup", io, re.I), {"cls": cls, "io": io[:300]})
            await looks(pg, "backup", screen)
            await tap(pg, '#hlogIO [data-act=back]', 500); s = await st(pg)
            check(f"{screen}_back_from_bring_in_save_out_returns_to_the_list", s["main"] and not s["io"], s)
            check(f"{screen}_no_page_errors_backup", not errs, errs)
            await ctx.close()

            # ======== slice 4: Patterns with counts ========
            ctx, pg, errs, outside = await page(screen=screen)
            await openlog(pg); await tap(pg, '.hlogtabs [data-lt=patterns]', 800); s = await st(pg)
            check(f"{screen}_patterns_opens_on_the_page_not_the_old_panel", s["pat"] and s["page"] and s["tabs"] == ["patterns"] and s["sheet"] == "closed", s)
            await shot(pg, f"patterns-{screen}")
            if screen == "day":
                chips = await pg.evaluate("[...document.querySelectorAll('#hlogPat [data-pf]')].map(b => [b.dataset.pf, b.getAttribute('aria-pressed')])")
                check("a_chip_per_fish_most_fish_first_ties_by_name_then_all_fish_and_the_top_fish_picked", [c[0] for c in chips] == ["Yellowtail", "Calico bass", "Bonito", "White seabass", "*"] and chips[0][1] == "true", chips)
                cards = await pg.evaluate("Object.fromEntries([...document.querySelectorAll('#hlogPat [data-pc]')].map(c => [c.dataset.pc, c.innerText.replace(/\\s+/g, ' ').trim()]))")
                w = tally("Yellowtail", lambda e: water(e["cond"]["sst"]["f"]) if e["cond"] and e["cond"].get("sst") else None)
                tot = sum(v[0] for v in w.values()); top = max(w.items(), key=lambda kv: kv[1][0]); trips_all = len(set().union(*[v[1] for v in w.values()]))
                check("the_water_card_states_counts_in_words", re.search(rf"{top[1][0]} of your {tot} yellowtail came in 66 to 69°F water", cards.get("water", "")) and re.search(rf"{len(top[1][1])} different trips", cards.get("water", ""))
                      and re.search(rf"{tot} yellowtail have a water temperature saved, from {trips_all} trips", cards.get("water", "")), {"card": cards.get("water"), "want": [top[0], top[1][0], tot]})
                check("each_bucket_row_says_x_of_n_in_words", re.search(rf"66–69°F {top[1][0]} of {tot}", cards.get("water", "")) and re.search(rf"Under 63°F 1 of {tot}", cards.get("water", "")), cards.get("water"))
                t = tally("Yellowtail", lambda e: stage(e) if e["cond"] else None); tt = sum(v[0] for v in t.values())
                check("the_tide_card_counts_the_slack_as_its_own_stage", re.search(rf"{t['incoming'][0]} of your {tt} yellowtail came on an incoming tide", cards.get("tide", ""))
                      and re.search(rf"Slack \(low\) {t['slack-low'][0]} of {tt}", cards.get("tide", "")) and t["slack-low"][0] == 4, {"card": cards.get("tide"), "t": {k: v[0] for k, v in t.items()}})
                check("a_condition_with_no_bucket_over_half_says_no_clear_pattern_yet_with_the_spread", re.search(r"No clear pattern yet", cards.get("moon", "")) and re.search(r"spread", cards.get("moon", "")), cards.get("moon"))
                check("a_condition_saved_on_too_few_fish_or_trips_says_what_it_has_and_needs_and_draws_no_rows",
                      re.search(r"4 yellowtail from 1 trip have the current saved", cards.get("current", "")) and re.search(r"log 1 more yellowtail on 2 more trips", cards.get("current", ""), re.I)
                      and not await pg.evaluate("document.querySelectorAll('#hlogPat [data-pc=current] .hlpr').length"), cards.get("current"))
                check("light_depth_and_bait_cards_are_there", all(k in cards for k in ["light", "depth", "bait"]) and re.search(r"9 of your 12 yellowtail came in daylight", cards.get("light", "")), {k: cards.get(k) for k in ["light", "depth", "bait"]})
                check("the_sizes_card_says_where_the_bigger_half_came", re.search(r"Your 3 biggest yellowtail \(18 to 31 lb\): 2 of 3 came on the slack \(low\)", cards.get("size", "")), cards.get("size"))
                pt = await txt(pg, '#hlogPat')
                check("conditions_only_entries_never_count_as_fish", "13 yellowtail" not in pt and "of 13" not in pt, None)
                check("patterns_show_no_percentages_and_no_banned_words", "%" not in pt and not banned(pt), banned(pt))
                check("patterns_say_they_are_counted_from_your_own_log_on_this_phone", re.search(r"your own log on this phone", pt, re.I), pt[-200:])
                await tap(pg, '#hlogPat [data-pf="White seabass"]', 500)
                pt2 = await txt(pg, '#hlogPat')
                check("too_few_says_not_enough_catches_what_it_has_and_how_many_more", re.search(r"Not enough catches for a pattern yet", pt2) and re.search(r"You have 1 white seabass, from 1 trip", pt2)
                      and re.search(r"Log 4 more white seabass on 2 more trips", pt2) and not await pg.evaluate("document.querySelectorAll('#hlogPat [data-pc]').length"), pt2[:600])
                check("too_few_shows_what_it_has_so_far", re.search(r"68\.0°F", pt2) and re.search(r"slack \(low\)", pt2, re.I), pt2[:600])
                await shot(pg, "patterns-too-few-day")
                await tap(pg, '#hlogPat [data-pf="*"]', 500)
                pt3 = await txt(pg, '#hlogPat')
                fish_all = sum(e["count"] for e in FISHES if e["cond"] and e["cond"].get("sst"))
                check("all_fish_counts_every_fish_with_its_condition_saved", re.search(rf"of your {fish_all} fish came in", pt3), pt3[:400])
            await looks(pg, "patterns", screen)
            check(f"{screen}_no_page_errors_patterns", not errs, errs)
            await ctx.close()

            # ======== slice 5: My spots with Spot match ========
            ctx, pg, errs, outside = await page(screen=screen)
            await openlog(pg); await tap(pg, '.hlogtabs [data-lt=spots]', 1500); s = await st(pg)
            check(f"{screen}_my_spots_opens_on_the_page_not_the_old_panel", s["spots"] and s["page"] and s["tabs"] == ["spots"] and s["sheet"] == "closed", s)
            await pg.wait_for_timeout(1200)
            await shot(pg, f"spots-{screen}")
            if screen == "day":
                rows = await pg.evaluate("[...document.querySelectorAll('#hlogSpots .hlspot')].map(r => r.innerText.replace(/\\s+/g, ' ').trim())")
                want = []
                for m in MARKS:
                    near = [e for e in FISHES if nm((e["lat"], e["lon"]), (m["lat"], m["lon"])) <= 0.35]
                    want.append((m["name"], sum(e["count"] for e in near), max((la_day(e) for e in near), default="")))   # Kyle, Dec 14, 7:42 AM: "My spots counts total fish" (it counted entries)
                want.sort(key=lambda w: w[2], reverse=True)
                check("spots_sorted_by_last_catch_with_catch_counts_and_last_date", len(rows) == 4 and all(rows[i].startswith(w[0]) for i, w in enumerate(want))
                      and re.search(rf"\b{want[0][1]} fish · last Dec 9", rows[0]) and want[0][1] == 8 and re.search(r"No catches yet", rows[3]), {"rows": rows, "want": want})
                btn = await pg.evaluate("[...document.querySelectorAll('#hlogSpots [data-sa]')].map(b => b.dataset.sa + ':' + b.innerText.trim())")
                check("save_a_spot_add_spots_and_routes_tracks_and_more_are_there", any(x.startswith("save:") for x in btn) and any(x.startswith("add:") for x in btn) and any(x.startswith("more:") for x in btn), btn)
                sm = await txt(pg, '#hlogSm')
                check("spot_match_is_on_my_spots_in_words", re.search(r"Spot match", sm, re.I) and (re.search(r"Matches your log|Mixed|Differs from your log|Not enough logged yet", sm) or re.search(r"Log two or more times at a spot", sm)), sm[:500])
                check("spot_match_says_no_emoji_and_no_banned_words", not banned(sm) and not await pg.evaluate(EMOJI), banned(sm))
                await tap(pg, '#hlogSpots .hlspot [data-go]', 900); s = await st(pg)
                check("go_shows_the_spot_on_the_map", s["sec"] == "map" and not s["page"], s)
                await openlog(pg); await tap(pg, '.hlogtabs [data-lt=spots]', 900)
                await tap(pg, '#hlogSpots [data-sa=more]', 900); s = await st(pg)
                check("routes_tracks_and_more_opens_the_old_my_spots_panel", s["panel"] == ["p-marks"] and s["sheet"] == "full" and not s["page"], s)
                await tap(pg, '#brandHome', 500); await openlog(pg); s = await st(pg)
                check("coming_back_lands_on_catches", s["main"] and s["tabs"] == ["catches"], s)
                await tap(pg, '.hlogtabs [data-lt=spots]', 900); await tap(pg, '#hlogSpots [data-sa=add]', 800); s = await st(pg)
                check("add_spots_on_my_spots_opens_the_add_spots_card", s["addSpots"], s)
            await looks(pg, "spots", screen)
            leaked = [u for u in outside if any(f"{v:.3f}" in u for m in MARKS for v in (m["lat"], m["lon"])) or any(m["name"].replace(" ", "%20") in u for m in MARKS)]
            check(f"{screen}_nothing_about_a_spot_or_catch_leaves_the_phone", not leaked, leaked)
            check(f"{screen}_no_page_errors_spots", not errs, errs)
            await ctx.close()

        ctx, pg, errs, _ = await page(marks=[])
        await openlog(pg); await tap(pg, '.hlogtabs [data-lt=spots]', 900)
        e = await txt(pg, '#hlogSpots')
        check("no_spots_shows_a_plain_empty_state_with_save_a_spot_and_add_spots", re.search(r"No spots saved yet", e, re.I) and re.search(r"Save a spot", e, re.I) and re.search(r"Add spots", e, re.I), e[:300])
        await tap(pg, '#hlogSpots [data-sa=save]', 900); s = await st(pg)   # (no GPS here: Kyle, Dec 22: the spot is placed first, never the middle of the map by itself)
        check("save_a_spot_without_gps_asks_for_the_place_on_the_map", not s["spotForm"] and s["sec"] == "map" and await pg.evaluate("!document.querySelector('#placeCard').hidden && !document.querySelector('#map').inert"), s)
        await tap(pg, '#plUse', 400); s = await st(pg)
        check("save_a_spot_opens_the_save_a_spot_form_on_the_map", s["spotForm"] and s["sec"] == "map", s)
        await ctx.close()

        # ======== slice 6: tide, moon and light filled in ========
        def raw(i, when, cond):
            return {"id": f"f{i}", "v": 1, "t": when.astimezone(UTC).isoformat().replace("+00:00", "Z"), "lat": 32.858, "lon": -117.262, "src": "gps", "species": "Calico bass", "count": 1,
                    "kept": "released", "size": None, "bait": "Plastic", "method": "Drift", "notes": "", "photo": None, "cond": cond}
        F1 = raw(1, datetime.datetime(2026, 12, 9, 3, 0, tzinfo=LA), None)                                  # no conditions; a tide table saved on the phone covers it
        F2 = raw(2, datetime.datetime(2026, 11, 24, 20, 0, tzinfo=LA), {"live": False, "depthFt": 50})     # the night of a full moon; no saved table covers it
        F3 = raw(3, datetime.datetime(2026, 12, 9, 9, 0, tzinfo=LA), {"live": True, "tide": {"rising": False, "since": "high", "sinceMin": 200, "ft": 3.0, "swing": 4.0, "station": "La Jolla"},
                 "moon": {"name": "New moon", "lit": 1}, "sun": {"phase": "day", "txt": "2h 00m after sunrise"}})   # everything saved: left exactly as it is
        F4 = raw(4, datetime.datetime(2026, 12, 9, 7, 10, tzinfo=LA), {"live": True, "depthFt": 30})       # morning: daylight
        ms = lambda y, mo, d, h, mi: int(datetime.datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp() * 1000)
        table = [[ms(2026, 12, 8, 22, 40), 4.6, 1], [ms(2026, 12, 9, 10, 45), 0.4, 0], [ms(2026, 12, 9, 16, 50), 5.1, 1], [ms(2026, 12, 9, 23, 30), 1.0, 0], [ms(2026, 12, 10, 5, 50), 4.0, 1], [ms(2026, 12, 11, 23, 0), 0.8, 0]]
        tide_init = f"localStorage.setItem('sfc.tg.9410230.20261208', {json.dumps(json.dumps(table))});"
        fill_log = [F1, F2, F3, F4]
        ctx, pg, errs, outside = await page(log=fill_log, extra=tide_init, wait=1500)
        before = {e["id"]: e for e in await pg.evaluate(READ_DB)}
        check("nothing_is_filled_before_the_log_book_opens", before["f1"]["cond"] is None, before["f1"])
        await openlog(pg); await pg.wait_for_timeout(2000)
        db = {e["id"]: e for e in await pg.evaluate(READ_DB)}
        c1, c2, c3, c4 = (db[k]["cond"] or {} for k in ("f1", "f2", "f3", "f4"))
        check("a_catch_with_no_conditions_gets_its_moon_and_light_worked_out_and_saved", c1.get("moon", {}).get("name") and 0 <= c1["moon"].get("lit", -1) <= 100 and c1.get("sun", {}).get("phase") == "night", c1)
        check("the_full_moon_night_is_worked_out_as_full_and_night", c2.get("moon", {}).get("lit", 0) >= 90 and c2.get("sun", {}).get("phase") == "night", c2)
        check("morning_light_is_worked_out_as_daylight", c4.get("sun", {}).get("phase") == "day", c4)
        t1 = c1.get("tide") or {}
        check("a_saved_tide_table_on_the_phone_fills_the_tide_with_the_slack_minutes", t1.get("since") == "low" and t1.get("sinceMin") == 15 and t1.get("rising") is True and t1.get("next", {}).get("type") == "high" and t1.get("station"), t1)
        check("with_no_saved_table_the_tide_stays_unfilled", "tide" not in c2, c2)
        check("each_filled_condition_is_marked_in_the_record", (c1.get("filled") or {}).get("moon") and c1["filled"].get("sun") and c1["filled"].get("tide") and (c2.get("filled") or {}).get("moon") and not (c2.get("filled") or {}).get("tide"), [c1.get("filled"), c2.get("filled")])
        check("a_saved_reading_is_never_replaced", db["f3"]["cond"] == before["f3"]["cond"] and c2.get("depthFt") == 50 and c2.get("live") is False, [db["f3"]["cond"], c2])
        # Kyle, Dec 14, 7:42 AM: fill the tide for older catches by asking NOAA for those dates (it made no request). Here NOAA can't be reached (every
        # outside request fails): the first failure stops the asking, and the tide stays "Not saved"
        tide_reqs = [u for u in outside if "tidesandcurrents" in u and ("begin_date=202611" in u or "begin_date=2026120" in u)]
        check("an_old_catchs_tide_is_asked_of_noaa_and_one_failed_request_stops_the_asking", len(tide_reqs) == 1, tide_reqs)
        await tap(pg, '#hlogList .hlrow[data-id="f2"]', 600)
        rows = dict(await pg.evaluate("[...document.querySelectorAll('#hlogDetail .hlogcond dt')].map(t => [t.innerText.trim(), t.nextElementSibling.innerText.trim()])"))
        check("the_details_say_a_filled_condition_was_worked_out_later_and_the_missing_tide_reads_not_saved", re.search(r"worked out from the time and place", rows.get("Moon", ""), re.I) and rows.get("Tide") == "Not saved", rows)
        await tap(pg, '#hlogDetail [data-act=back]', 400)
        await tap(pg, '#hlogFilt', 300); await tap(pg, '#hlogPanel [data-fk=moon] [data-fv=full]', 400)
        c = await txt(pg, '#hlogCount'); rows = await pg.evaluate("[...document.querySelectorAll('#hlogList .hlrow')].map(r => r.dataset.id)")
        check("filled_values_count_in_the_filters", "f2" in rows, {"c": c, "rows": rows})
        await tap(pg, '#hlogClear', 300); await tap(pg, '#hlogPanel [data-fk=tide] [data-fv=slack-low]', 400)
        rows = await pg.evaluate("[...document.querySelectorAll('#hlogList .hlrow')].map(r => r.dataset.id)")
        check("a_filled_tide_counts_as_its_stage", rows == ["f1"], rows)
        # the filled values ride in a backup and come back from it
        async with pg.expect_download(timeout=8000) as dl: await pg.click('#hlogBackup'); await pg.wait_for_timeout(500); await pg.click('#hlogIO [data-io=backup]')
        f = await dl.value; bk = json.loads(open(await f.path()).read())
        b1 = next((e for e in bk.get("log", []) if e["id"] == "f1"), {})
        check("filled_values_ride_in_the_backup", (b1.get("cond") or {}).get("filled", {}).get("tide") and b1["cond"].get("moon"), b1.get("cond"))
        check("no_page_errors_fill", not errs, errs)
        await ctx.close()
        # offline works the same; and the switch off fills nothing
        ctx, pg, errs, outside = await page(log=fill_log, extra=tide_init + "Object.defineProperty(navigator, 'onLine', { get: () => false });", wait=1200)
        await openlog(pg); await pg.wait_for_timeout(1500)
        db = {e["id"]: e for e in await pg.evaluate(READ_DB)}
        check("offline_the_moon_light_and_saved_table_tide_still_fill", (db["f1"]["cond"] or {}).get("tide", {}).get("sinceMin") == 15 and (db["f2"]["cond"] or {}).get("moon"), db["f1"]["cond"])
        await ctx.close()
        ctx, pg, errs, outside = await page(log=fill_log, extra=tide_init, patch=[off("logFill")], wait=1200)
        await openlog(pg); await pg.wait_for_timeout(1500)
        db = {e["id"]: e for e in await pg.evaluate(READ_DB)}
        check("switched_off_nothing_is_filled", db["f1"]["cond"] is None and "moon" not in db["f2"]["cond"], [db["f1"]["cond"], db["f2"]["cond"]])
        check("no_page_errors_fill_off", not errs, errs)
        await ctx.close()

        # ======== Kyle, Dec 14 (7:42 AM): the tide for older catches from NOAA's predictions for those dates ========
        # The same request the app already makes (hi/lo predictions, 4 days, every station at once so no request points at a catch), one set per 4-day window
        # that old catches need, one request at a time, saved on the phone; a 403 or 429 stops it (and it waits a day); a saved reading is never replaced.
        F5 = raw(5, datetime.datetime(2026, 11, 25, 10, 0, tzinfo=LA), None)   # the next morning: the same 4-day window as F2, so no more requests
        def preds(begin):   # made-up hi/lo predictions: from 00:00 GMT on begin_date, a high then a low every 6 h 12 min, 96 hours
            t0 = datetime.datetime.strptime(begin, "%Y%m%d").replace(tzinfo=UTC); out = []
            for k in range(16):
                t = t0 + datetime.timedelta(minutes=372 * k); out.append({"t": t.strftime("%Y-%m-%d %H:%M"), "v": "4.500" if k % 2 == 0 else "0.500", "type": "H" if k % 2 == 0 else "L"})
            return {"predictions": out}
        def noaa(status):   # NOAA's tide service, made up: the old dates' requests are recorded (and get `status`); today's tables (the harbor's tide) are answered as usual
            seen = []
            async def h(route):
                u = route.request.url; m = re.search(r"begin_date=(\d{8})", u); old = bool(m and m[1] < "20261201")
                if old: seen.append(u)
                if old and status != 200: return await route.fulfill(status=status, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{"error": {"message": "Too many requests"}}')
                await route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(preds(m[1])))
            return seen, h
        seen, h = noaa(200)
        no_prefetch = "localStorage.setItem('sfc.tgDay', JSON.stringify('2026-12-11'));"   # today's tables already saved ahead: only the fill-in asks
        ctx, pg, errs, outside = await page(log=fill_log + [F5], extra=tide_init + no_prefetch, wait=1200)
        await pg.route("https://api.tidesandcurrents.noaa.gov/**", h)
        await openlog(pg); await pg.wait_for_timeout(4000)
        db = {e["id"]: e for e in await pg.evaluate(READ_DB)}
        t2, t5 = (db["f2"]["cond"] or {}).get("tide") or {}, (db["f5"]["cond"] or {}).get("tide") or {}
        # F2: Nov 24, 8 PM PST = Nov 25 04:00 GMT. The made-up table from Nov 23 00:00 GMT: event 8 (a high) at Nov 25 01:36, event 9 (a low) at Nov 25 07:48:
        # 2 h 24 min after the high, falling. F5 (Nov 25 18:00 GMT) sits in the same 4 days: no second window
        check("an_old_catch_gets_its_tide_from_noaas_predictions_for_that_date", t2.get("since") == "high" and t2.get("sinceMin") == 144 and t2.get("rising") is False and t2.get("next", {}).get("type") == "low" and t2.get("station"), t2)
        check("and_it_is_marked_filled_and_said_worked_out_later", (db["f2"]["cond"].get("filled") or {}).get("tide") and (db["f5"]["cond"].get("filled") or {}).get("tide") and t5.get("since"), [db["f2"]["cond"].get("filled"), t5])
        begins = sorted({re.search(r"begin_date=(\d{8})", u)[1] for u in seen}); stations = [re.search(r"station=([A-Z0-9]+)", u)[1] for u in seen]
        check("one_set_of_requests_for_one_4_day_window_every_station_once", begins == ["20261123"] and len(stations) == len(set(stations)) >= 20, {"begins": begins, "n": len(stations)})
        check("the_requests_are_the_apps_own_and_hold_no_position", all("product=predictions" in u and "interval=hilo" in u and "range=96" in u and "application=SoCalFishCharts" in u and "lat" not in u and "32.8" not in u for u in seen), seen[:2])
        net = await pg.evaluate("sfcT.net ? sfcT.net() : null")
        check("requests_are_counted_per_host", net and net.get("api.tidesandcurrents.noaa.gov", 0) >= len(seen) > 0, {"net": net, "seen": len(seen)})
        check("a_saved_reading_is_still_never_replaced_after_asking_noaa", db["f3"]["cond"] == before["f3"]["cond"] and (db["f1"]["cond"].get("tide") or {}).get("sinceMin") == 15, [db["f3"]["cond"], db["f1"]["cond"].get("tide")])
        await tap(pg, '#hlogList .hlrow[data-id="f2"]', 600)
        rows = dict(await pg.evaluate("[...document.querySelectorAll('#hlogDetail .hlogcond dt')].map(t => [t.innerText.trim(), t.nextElementSibling.innerText.trim()])"))
        check("the_details_show_the_filled_tide_and_say_it_was_worked_out_later", re.search(r"worked out from the time and place", rows.get("Tide", ""), re.I) and re.search(r"outgoing", rows.get("Tide", ""), re.I), rows)
        n1 = len(seen); await tap(pg, '#hlogDetail [data-act=back]', 300); await tap(pg, '#hbar [data-bar=home]', 500); await openlog(pg); await pg.wait_for_timeout(1500)
        check("a_second_visit_asks_nothing_more", len(seen) == n1, len(seen) - n1)
        check("no_page_errors_noaa_fill", not errs, errs)
        await ctx.close()
        for code in (429, 403):
            seen, h = noaa(code)
            ctx, pg, errs, outside = await page(log=fill_log + [F5], extra=tide_init + no_prefetch, wait=1200)
            await pg.route("https://api.tidesandcurrents.noaa.gov/**", h)
            await openlog(pg); await pg.wait_for_timeout(2500)
            db = {e["id"]: e for e in await pg.evaluate(READ_DB)}
            check(f"a_{code}_stops_the_asking_at_once_and_the_tide_stays_not_saved", len(seen) == 1 and "tide" not in (db["f2"]["cond"] or {}), {"n": len(seen), "c": db["f2"]["cond"]})
            await tap(pg, '#hbar [data-bar=home]', 500); await openlog(pg); await pg.wait_for_timeout(1500)
            check(f"after_a_{code}_the_next_visit_waits_and_asks_nothing", len(seen) == 1, len(seen))
            await ctx.close()

        # ======== Kyle, Dec 14 (7:42 AM): the phone's back swipe from a catch's page, or from Bring in, save out, returns to the list ========
        ctx, pg, errs, _ = await page()
        await openlog(pg)
        await tap(pg, '#hlogFilt', 300); await tap(pg, '#hlogPanel [data-fk=fish] [data-fv="Yellowtail"]', 300); await tap(pg, '#hlogFilt', 300)
        c0 = await txt(pg, '#hlogCount')
        await tap(pg, '#hlogList .hlrow[data-id="k000"]', 600); await pg.go_back(); await pg.wait_for_timeout(600); s = await st(pg)
        check("back_swipe_from_a_catchs_page_returns_to_the_list", s["sec"] == "log" and s["page"] and s["main"] and not s["detail"] and s["view"] == "list", s)
        check("with_the_same_filters", await txt(pg, '#hlogCount') == c0, [c0, await txt(pg, '#hlogCount')])
        await tap(pg, '#hlogBackup', 600); await pg.go_back(); await pg.wait_for_timeout(600); s = await st(pg)
        check("back_swipe_from_bring_in_save_out_returns_to_the_list", s["sec"] == "log" and s["main"] and not s["io"] and s["view"] == "list", s)
        await tap(pg, '#hlogList .hlrow[data-id="k000"]', 600); await tap(pg, '#hlogDetail [data-act=back]', 500); s = await st(pg)
        check("the_pages_own_back_button_still_returns_to_the_list", s["main"] and not s["detail"], s)
        await pg.go_back(); await pg.wait_for_timeout(700); s = await st(pg)
        check("and_leaves_no_extra_step_behind_the_next_back_swipe_leaves_the_log_book", s["sec"] == "home" and not s["page"], s)
        await pg.go_forward(); await pg.wait_for_timeout(700); s = await st(pg)
        check("forward_comes_back_to_the_log_book_list", s["sec"] == "log" and s["main"], s)
        check("no_page_errors_back_swipe", not errs, errs)
        await ctx.close()

        # ======== fixes-nav (Dec 14 code-reading hunt; plans/status/fixes-nav.md) ========
        NEAREST = "(() => { const all = [...document.querySelectorAll('.ck')]; const r = el => el.getBoundingClientRect(); all.sort((a, b2) => Math.hypot(r(a).x - innerWidth / 2, r(a).y - innerHeight / 2) - Math.hypot(r(b2).x - innerWidth / 2, r(b2).y - innerHeight / 2)); if (all[0]) { window.__ckTapped = [...document.querySelectorAll('.ck')].indexOf(all[0]); all[0].click(); } return all.length; })()"
        SAME = "(() => { const c = document.querySelectorAll('.ck')[window.__ckTapped]; if (!c) return 0; c.click(); return 1; })()"   # (several catches share a rock: tap that very marker again)
        hs = lambda pg: pg.evaluate("history.state || {}")
        ctx, pg, errs, _ = await page()
        await tap(pg, '#mapTile', 700)
        await pg.evaluate("(sfcT.map.setView([32.861, -117.402], 15), true)"); await pg.wait_for_timeout(900)
        n1 = await pg.evaluate(NEAREST); await pg.wait_for_timeout(1200); s = await st(pg); h1 = await hs(pg)
        check("a_catch_tapped_on_the_map_opens_its_details", n1 and s["page"] and s["detail"] and h1.get("sub") == "detail", {"n": n1, "s": s, "h": h1})
        # bug 3: the same catch tapped on the map a second time opens its details again (not the list)
        await tap(pg, '#hlogDetail [data-act=chart]', 900)
        n2 = await pg.evaluate(SAME); await pg.wait_for_timeout(1200); s = await st(pg); h2 = await hs(pg)
        check("the_same_catch_tapped_on_the_map_again_opens_its_details_again", n2 and s["page"] and s["detail"] and h2.get("sub") == "detail" and h2.get("id") == h1.get("id"), {"s": s, "h": [h1, h2]})
        # bug 1: Map > catch > back to the list > My spots > Go: one step back to that map, never a second step or back on the page
        await tap(pg, '#hlogDetail [data-act=back]', 700); dl = (await hs(pg)).get("d")
        await tap(pg, '.hlogtabs [data-lt=spots]', 1200)
        await tap(pg, '#hlogSpots .hlspot [data-go]', 1500); s = await st(pg); h3 = await hs(pg)
        check("my_spots_go_from_a_log_book_opened_from_the_map_steps_back_to_that_map", s["sec"] == "map" and not s["page"] and h3.get("sfc") == "map" and dl is not None and h3.get("d") == dl - 1, {"s": s, "h": h3, "list_d": dl})
        check("fixes_nav_no_page_errors_map", not errs, errs)
        await ctx.close()
        ctx, pg, errs, _ = await page()
        # bug 4: deleting a catch from its details returns to the list off the details' step, so the next Back leaves the Log book
        await openlog(pg)
        await tap(pg, '#hlogList .hlrow[data-id="k004"]', 700)
        await tap(pg, '#hlogDetail [data-act=edit]', 800)
        await pg.locator("#lfDelete").click()
        # Safe deletes opens a dialog. Use its real button after the double-tap guard.
        ask = pg.locator("#deleteAsk[open]")
        await ask.get_by_role("button", name="Keep it", exact=True).wait_for(state="visible")
        await ask.get_by_role("button", name="Delete", exact=True).click()
        await pg.wait_for_timeout(1200); s = await st(pg); h4 = await hs(pg)
        check("deleting_a_catch_from_its_details_returns_to_the_list_off_the_details_step", s["page"] and s["main"] and not s["detail"] and not s["form"] and not h4.get("sub") and h4.get("d") == 1, {"s": s, "h": h4})
        await pg.go_back(); await pg.wait_for_timeout(700); s = await st(pg)
        check("and_the_next_back_after_deleting_leaves_the_log_book", s["sec"] == "home" and not s["page"], s)
        # bug 5: a reload on a catch's details, or on Bring in, save out, shows it again; Back then returns to the list, then Home
        await openlog(pg)
        await tap(pg, '#hlogList .hlrow[data-id="k000"]', 700)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500); s = await st(pg); h5 = await hs(pg)
        check("a_reload_on_a_catchs_details_shows_those_details_again", s["sec"] == "log" and s["page"] and s["detail"] and h5.get("sub") == "detail" and h5.get("id") == "k000" and "Yellowtail" in await pg.evaluate("document.querySelector('#hlogDetail').textContent"), {"s": s, "h": h5})
        await pg.go_back(); await pg.wait_for_timeout(700); s = await st(pg)
        ok1 = s["sec"] == "log" and s["main"] and not s["detail"]
        await pg.go_back(); await pg.wait_for_timeout(700); s = await st(pg)
        check("and_back_after_that_reload_is_the_list_then_home", ok1 and s["sec"] == "home" and not s["page"], {"list": ok1, "s": s})
        await openlog(pg)
        await tap(pg, '#hlogBackup', 700)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500); s = await st(pg)
        check("a_reload_on_bring_in_save_out_shows_it_again", s["sec"] == "log" and s["page"] and s["io"] and (await hs(pg)).get("sub") == "io", s)
        await pg.go_back(); await pg.wait_for_timeout(700); s = await st(pg)
        check("and_back_after_that_reload_is_the_list", s["sec"] == "log" and s["main"] and not s["io"], s)
        check("fixes_nav_no_page_errors_delete_reload", not errs, errs)
        await ctx.close()

        # A saved-spot notification can beat the first read of the log.
        # Hold that read across the old four-second fallback, then let it finish.
        ctx, pg, errs, _ = await page()
        await openlog(pg)
        await tap(pg, '#hlogList .hlrow[data-id="k000"]', 700)
        await pg.add_init_script("""(() => {
          const open = IDBFactory.prototype.open;
          IDBFactory.prototype.open = function (...args) {
            const r = open.apply(this,args);
            if (args[0] === 'sfc') {
              IDBFactory.prototype.open = open;
              r.addEventListener('success', event => {
                event.stopImmediatePropagation();
                window.finishLogOpen = () => r.onsuccess.call(r,event);
              }, {once:true});
            }
            return r;
          };
        })()""")
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.wait_for_function("() => (typeof window.finishLogOpen === 'function')")
        await pg.evaluate("""() => {
          const key = 'sfc.marks', rows = JSON.parse(localStorage.getItem(key));
          rows[0].name = 'Renamed in another tab';
          localStorage.setItem(key,JSON.stringify(rows));
          dispatchEvent(new StorageEvent('storage',{key}));
        }""")
        await pg.wait_for_timeout(300)
        early = await hs(pg)
        await pg.wait_for_timeout(4000)
        pending = await hs(pg)
        await pg.evaluate("window.finishLogOpen()")
        await pg.wait_for_timeout(1500)
        final = await hs(pg)
        check("a_slow_log_read_preserves_the_requested_catch_across_a_spot_change",
              all(state.get("sub") == "detail" and state.get("id") == "k000" for state in (early, pending, final))
              and (await st(pg))["detail"] and "Yellowtail" in await pg.locator("#hlogDetail").text_content() and not errs,
              [early, pending, final, errs])
        await ctx.close()

        # ======== each switch off is slice 1 ========
        ctx, pg, errs, _ = await page(patch=[off("logDetail"), off("logIO"), off("logPatterns"), off("logSpots")])
        await openlog(pg)
        await tap(pg, '#hlogList .hlrow[data-id="k000"]', 600); s = await st(pg)
        ex = await pg.evaluate("document.querySelector('#hlogList .hlrow[data-id=\"k000\"]').getAttribute('aria-expanded')")
        check("details_switched_off_open_in_place", ex == "true" and not s["detail"] and s["main"], {"ex": ex, "s": s})
        await tap(pg, '#hlogBackup', 800); s = await st(pg)
        check("bring_in_save_out_switched_off_opens_settings", not s["io"] and not await pg.evaluate("document.querySelector('#setCard').hidden"), s)
        await pg.go_back(); await pg.wait_for_timeout(700)
        await tap(pg, '.hlogtabs [data-lt=patterns]', 900); s = await st(pg)
        check("patterns_switched_off_opens_the_old_panel", s["panel"] == ["p-log"] and not s["page"], s)
        await tap(pg, '#brandHome', 500); await openlog(pg); await tap(pg, '.hlogtabs [data-lt=spots]', 900); s = await st(pg)
        check("my_spots_switched_off_opens_the_old_panel", s["panel"] == ["p-marks"] and not s["page"], s)
        check("no_page_errors_switches_off", not errs, errs)
        await ctx.close()

        # ======== Night vision (red only, no blue or green light) and Bright sun (contrast), every new view ========
        import base64
        for sd, st0 in (("nv", {"screen": "night", "nightRed": True}), ("sun", {"screen": "sun", "nightRed": False})):
            extra = f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, **st0}))});"
            ctx, pg, errs, _ = await page(extra=extra)
            await openlog(pg)
            for v, go, back in (("detail", '#hlogList .hlrow[data-id="k000"]', '#hlogDetail [data-act=back]'), ("backup", '#hlogBackup', '#hlogIO [data-act=back]'),
                                ("patterns", '.hlogtabs [data-lt=patterns]', None), ("spots", '.hlogtabs [data-lt=spots]', None)):
                await tap(pg, go, 1200 if v == "spots" else 700)
                if sd == "nv":
                    bad = await pg.evaluate(NVCOLORS, '#hlog, #hbar')
                    px = await pg.evaluate(NVPIX, base64.b64encode(await pg.screenshot(path=f"{OUT}/{v}-nv.png")).decode())
                    check(f"nv_{v}_every_color_is_red_and_no_pixel_has_blue_or_green_light", not bad and px["bad"] == 0, [bad, {k: px[k] for k in ("bad", "worst")}])
                else:
                    await looks(pg, v, "sun")
                if back: await tap(pg, back, 500)
            check(f"no_page_errors_{sd}", not errs, errs)
            await ctx.close()

        # ======== 320 px with large text, every new view ========
        big = "document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = '#hlog { font-size: 125% !important; }'; document.head.appendChild(s); });"
        ctx, pg, errs, _ = await page(vp=(320, 640), extra=big)
        await openlog(pg)
        await tap(pg, '#hlogList .hlrow[data-id="k000"]', 600); o1 = await pg.evaluate(OVERFLOW); await tap(pg, '#hlogDetail [data-act=back]', 400)
        await tap(pg, '#hlogBackup', 600); o2 = await pg.evaluate(OVERFLOW); await tap(pg, '#hlogIO [data-act=back]', 400)
        await tap(pg, '.hlogtabs [data-lt=patterns]', 700); o3 = await pg.evaluate(OVERFLOW)
        await tap(pg, '.hlogtabs [data-lt=spots]', 1200); o4 = await pg.evaluate(OVERFLOW)
        check("320_px_wide_with_large_text_nothing_runs_off_in_details_backup_patterns_or_my_spots", not (o1 or o2 or o3 or o4), {"detail": o1, "backup": o2, "patterns": o3, "spots": o4})
        check("no_page_errors_320", not errs, errs)
        await ctx.close()

        # ======== New Year: a page left open past midnight, and dates of another year ========
        def ny(i, when, m): return {**raw(i, when, None), "lat": MARKS[m]["lat"], "lon": MARKS[m]["lon"]}
        L25, L26, D31 = ny(1, datetime.datetime(2026, 1, 1, 9, 0, tzinfo=LA), 0), ny(2, datetime.datetime(2026, 12, 20, 9, 0, tzinfo=LA), 1), ny(3, datetime.datetime(2026, 12, 31, 14, 0, tzinfo=LA), 1)
        J2 = ny(4, datetime.datetime(2027, 1, 2, 9, 0, tzinfo=LA), 2)
        listed = "(() => [...document.querySelectorAll('#hlogList .hlrow')].map(r => r.dataset.id))()"
        for how in ("open", "asleep"):   # open: the page's own minute; asleep: the phone's clock moved on and no timer ran
            ctx, pg, errs, _ = await page(log=[L25, L26, D31], photo=False, at=datetime.datetime(2026, 12, 31, 23, 58, 30, tzinfo=LA))
            await openlog(pg); await tap(pg, '#hlogFilt', 400); await tap(pg, '#hlogPanel [data-fk=when] [data-fv=season]', 500)
            ids = await pg.evaluate(listed); check(f"new_year_{how}_this_year_has_every_2026_catch_before_midnight", len(ids) == 3, ids)
            if how == "open": await pg.clock.fast_forward(180000)
            else:
                await pg.clock.pause_at(datetime.datetime(2026, 12, 31, 23, 59, 40, tzinfo=LA)); await pg.clock.set_system_time(datetime.datetime(2027, 1, 1, 7, 0, tzinfo=LA)); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            await pg.wait_for_timeout(400); ids = await pg.evaluate(listed); t = await txt(pg, '#hlogList')
            check(f"new_year_{how}_this_year_is_the_new_year_with_nothing_tapped", not ids and "No catches match" in t, [ids, t[:200]])
            await pg.evaluate("document.querySelector('#hlogPanel [data-fk=when] [data-fv=season]').click()"); await pg.wait_for_timeout(300); ids = await pg.evaluate(listed); check(f"new_year_{how}_they_are_all_still_there", len(ids) == 3, ids)
            check(f"new_year_{how}_no_page_errors", not errs, errs); await ctx.close()
        # My spots is drawn again on the new day: a letter typed in its search that very moment stays
        ctx, pg, errs, _ = await page(log=[L25], photo=False, marks=[{**MARKS[0], "name": f"Kelp {i}", "lat": MARKS[0]["lat"] + i / 50} for i in range(10)], at=datetime.datetime(2026, 12, 31, 23, 58, 30, tzinfo=LA)); await openlog(pg); await tap(pg, '.hlogtabs [data-lt=spots]', 900)
        await pg.clock.pause_at(datetime.datetime(2026, 12, 31, 23, 59, 40, tzinfo=LA)); await pg.clock.set_system_time(datetime.datetime(2027, 1, 1, 7, 0, tzinfo=LA))
        await pg.evaluate("(() => { const i = document.querySelector('#hlogSpQ'); i.focus(); i.value = 'kelp 7'; i.dispatchEvent(new Event('input', { bubbles: true })); document.dispatchEvent(new Event('visibilitychange')); })()"); await pg.clock.run_for(400)
        q = await pg.evaluate("[document.querySelector('#hlogSpQ').value, document.querySelectorAll('#hlogSpots .hlspot').length]"); check("new_year_the_letters_being_typed_in_my_spots_stay", q == ["kelp 7", 1], q); check("new_year_typing_no_page_errors", not errs, errs); await ctx.close()
        ctx, pg, errs, _ = await page(log=[L25, L26, D31, J2], photo=False, at=datetime.datetime(2027, 1, 4, 8, 0, tzinfo=LA))
        await openlog(pg); await tap(pg, '.hlogtabs [data-lt=spots]', 900)
        rows = await pg.evaluate("[...document.querySelectorAll('#hlogSpots .hlspot')].map(e => e.innerText.replace(/\\s+/g, ' '))"); one = lambda n: next((r for r in rows if r.startswith(n)), "")
        check("my_spots_says_the_year_of_a_last_catch_from_another_year", "last Jan 1, 2026" in one("Gull Rock") and "last Dec 31, 2026" in one("Tin Can Reef"), rows)
        check("my_spots_leaves_this_year_out", re.search(r"last Jan 2(?!,)", one("Mile 9 Kelp")), rows)
        check("a_spot_saved_in_another_year_says_so_too", "saved Oct 5, 2026" in one("Rock Pile 3"), rows); await shot(pg, "spots-new-year")
        await tap(pg, '.hlogtabs [data-lt=catches]', 500); await tap(pg, '#hlogBackup', 600); t = await txt(pg, '#hlogIO'); check("so_does_the_last_backup", re.search(r"Last backup: Dec \d+, 2026,", t), t[:300])
        check("new_year_spots_no_page_errors", not errs, errs); await ctx.close()

        # ======== the colors still come from the --pg-* tokens only ========
        css = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'logpage.css')).read()
        body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        raw_c = [m.group(0)[:80] for m in re.finditer(r":[^;{}]*(?:#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\()[^;{}]*", body)]
        check("logpage_css_still_takes_every_color_from_the_pg_tokens", not raw_c, raw_c)
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
