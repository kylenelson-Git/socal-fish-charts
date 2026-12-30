"""The next days on Home (requirement: the spec's "Six interface improvements", part 2; approved by Kyle from the pictures, Dec 23, 2026, 7:00 PM).
The next three half-days not yet started (6 AM to noon, noon to 6 PM Pacific), near port (the Weather Service point forecast Plan's card shows) and
20 nm out (the wind map at a point fixed for each harbor). What must never happen: a wrong day, a wrong place, or an old number that looks fresh.
The numbers 20 nm out are worked out here again, in Python, from the pinned wind.json, and compared.
    python3 tools/run_gate.py --only test_home_days.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_home_days.py)"""
import asyncio, copy, datetime, json, math, os, re, sys, urllib.request
from zoneinfo import ZoneInfo
from playwright.async_api import async_playwright
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
UTC, LA, H = datetime.timezone.utc, ZoneInfo("America/Los_Angeles"), 3600
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment: Fri 12:15 PM Pacific
def la(y, mo, d, h=0, mi=0, s=0): return datetime.datetime(y, mo, d, h, mi, s, tzinfo=LA).astimezone(UTC)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
CORS = {"Access-Control-Allow-Origin": "*"}
WIND = json.load(urllib.request.urlopen(BASE + "data/wind.json")); PORTS = json.load(urllib.request.urlopen(BASE + "data/spots.json"))["ports"]
PI = {p["n"]: i for i, p in enumerate(PORTS)}
# the 12 fixed points about 20 nm out (checked for the plan: 20 nm from the harbor, 5 nm or more from land, in US waters, outside protected areas)
OUT = {"Dana Point Harbor": (33.291, -118.039), "Oceanside Harbor": (33.039, -117.750), "Mission Bay": (32.673, -117.639), "Point Loma": (32.680, -117.635), "Santa Barbara": (34.168, -119.974), "Ventura": (34.214, -119.671),
       "Channel Islands Harbor": (34.247, -119.617), "Marina del Rey": (33.797, -118.804), "Redondo Beach": (33.678, -118.743), "San Pedro": (33.402, -118.118), "Long Beach": (33.410, -118.100), "Newport Beach": (33.280, -118.018)}
COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
r0 = lambda v: math.floor(v + .5)

# ---- the wind map, read again here: speed, direction and seas at a place, each frame ----
ALPHA = {chr(c): i for i, c in enumerate(c for c in range(35, 127) if c != 92)}
def at(g, i, lat, lon):
    x, y = (lon - g["lon0"]) / g["res"], (lat - g["lat0"]) / g["res"]; q, r = int(x), int(y); fx, fy = x - q, y - r
    pts = [(r * g["nx"] + q, (1 - fx) * (1 - fy)), (r * g["nx"] + q + 1, fx * (1 - fy)), ((r + 1) * g["nx"] + q, (1 - fx) * fy), ((r + 1) * g["nx"] + q + 1, fx * fy)]
    val = lambda k, n: ALPHA.get(g[k][i][n])
    full = all(val(k, n) is not None for k in "sdw" for n, _ in pts)
    if not full: return None
    e = sum(val("s", n) * math.sin(math.radians(val("d", n) * 4)) * w for n, w in pts); n_ = sum(val("s", n) * math.cos(math.radians(val("d", n) * 4)) * w for n, w in pts)
    return sum(val("s", n) * w for n, w in pts), math.degrees(math.atan2(e, n_)) % 360, sum(val("w", n) * w for n, w in pts) * .5, sum(val("g", n) * w for n, w in pts) if all(val("g", n) is not None for n, _ in pts) else 0   # (gusts: a place without them has none to say)
def slots(now, n=3):   # the next half-days not yet started
    out, day = [], now.astimezone(LA).date()
    while len(out) < n:
        for h in (6, 12):
            a = la(day.year, day.month, day.day, h)
            if a > now and len(out) < n: out.append((a, a + datetime.timedelta(hours=6), f"{a.astimezone(LA):%a} {'6 AM–noon' if h == 6 else 'Noon–6'}"))
        day += datetime.timedelta(days=1)
    return out
def words(rows):   # rows: (kn, dir, ft, and on the wind map the gust) hour by hour, or None when the half-day isn't covered
    if rows is None: return "No forecast"
    lo, hi = min(r[0] for r in rows), max(r[0] for r in rows); d = COMPASS[r0(next(r[1] for r in rows if r[0] == hi) / 22.5) % 16]
    ft = lambda v: "<1" if r0(v) < 1 else str(r0(v)); sl, sh = min(r[2] for r in rows), max(r[2] for r in rows)
    seas = "<1" if sh < 1 else ft(sl) if ft(sl) == ft(sh) else f"{ft(sl)}–{ft(sh)}"
    top = r0(max([r[3] for r in rows if len(r) > 3] or [0])); gust = f"gusts {top} " if top >= 20 and top >= r0(hi) + 5 else ""   # (strong ones only: Dec 24)
    return ("Calm " if hi < 1 else f"{d} {r0(lo) if r0(lo) == r0(hi) else f'{r0(lo)}–{r0(hi)}'} {gust}kn · ") + f"{seas} ft"
def out_words(place, now, g=WIND, shift=0):   # the map's hours are moments: between two of them the value is on its way from one to the other, at both ends of the half-day too (Dec 24 review)
    T = [datetime.datetime.fromisoformat(t).timestamp() + shift for t in g["t"]]; res = []; P = [at(g, i, *place) for i in range(len(T))]
    def edge(t):   # (kn, direction of the nearer hour, ft) at moment t
        i = max((k for k in range(len(T)) if T[k] <= t), default=None)
        if i is None or P[i] is None: return None
        j = next((k for k in range(i + 1, len(T)) if P[k] is not None), None)
        if T[i] == t or j is None or T[j] - T[i] > 6 * H: return P[i]
        f = (t - T[i]) / (T[j] - T[i]); return P[i][0] + (P[j][0] - P[i][0]) * f, P[j if f > .5 else i][1], P[i][2] + (P[j][2] - P[i][2]) * f, P[i][3] + (P[j][3] - P[i][3]) * f
    for a, b, _ in slots(now):
        a, b = a.timestamp(), b.timestamp(); rows = [P[i] for i in range(len(T)) if T[i] < b and (T[i + 1] if i + 1 < len(T) else T[i] + 3 * H) > a]
        res.append(words([edge(a), *[P[i] for i in range(len(T)) if a < T[i] < b], edge(b)] if rows and None not in rows and T[0] <= a and T[-1] + 3 * H >= b else None))
    return res
# ---- an invented Weather Service forecast, different at every place: hour by hour from `start` ----
def nws(updated, start, f, hours=144, drop=(), nulls=(), wave=None, gust=None):
    u = lambda t: t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00"); hrs = [h for h in range(hours) if h not in drop]
    ser = lambda k: {"values": [{"validTime": u(start + datetime.timedelta(hours=h)) + "/PT1H", "value": None if h in nulls else [f(h)[0] * 1.852, f(h)[1], f(h)[2] / 3.28084][k]} for h in hrs]}
    return {"properties": {"updateTime": updated if isinstance(updated, str) or updated is None else u(updated), "windSpeed": ser(0), "windGust": ser(0) if gust is None else {"values": [{"validTime": u(start + datetime.timedelta(hours=h)) + "/PT1H", "value": None if gust(h) is None else gust(h) * 1.852} for h in hrs]}, "windDirection": ser(1), "waveHeight": ser(2) if wave is None else wave}}
def near_words(now, start, f):
    return [words([f(int((a - start).total_seconds() // H) + k) for k in range(6)]) for a, _, _ in slots(now)]
T0 = la(2026, 12, 11, 10)   # 10 AM: when the invented forecast was made, and its first hour
def F1(lat=33.7): return lambda h: (4 + (h * 7) % 11 + round(lat * 10) % 9, (h * 37 + round(lat * 100)) % 360, 1 + (h * 3) % 5 + .2)
READ = """(() => { const e = document.querySelector('#nextDays'), w = x => (x.innerText || '').replace(/\\s+/g, ' ').trim(); if (!e) return { shown: false, missing: true };
  const row = k => { const r = e.querySelector(`tr[data-row=${k}]`); return r ? { label: w(r.querySelector('th')), cells: [...r.querySelectorAll('td')].map(w), said: [...r.querySelectorAll('td')].map(c => c.getAttribute('aria-label') || '') } : null; };
  return { shown: e.checkVisibility(), made: w(e.querySelector('.hdmade') || e), cols: [...e.querySelectorAll('thead th')].map(w), near: row('near'), out: row('out'), text: w(e) }; })()"""
# what touches what on the picture: the chips, the scale and the harbor's dot
DOT = """(() => { const c = document.querySelector('#homePic'), r = c.getBoundingClientRect(), [x, y] = (c.dataset.dot || '').split(',').map(Number), out = [];
  if (!(x > 8 && y > 8 && x < r.width - 8 && y < r.height - 8)) out.push('the dot is off the picture ' + c.dataset.dot);
  const it = ['#warnChip', '#ageChip', '#picScale'].map(s => document.querySelector(s)).filter(e => !e.hidden).map(e => [e.id, e.getBoundingClientRect()]).filter(([i, b]) => !(i === 'warnChip' && b.bottom <= r.top));
  for (const [i, b] of it) { if (Math.hypot(Math.max(b.left, Math.min(r.left + x, b.right)) - r.left - x, Math.max(b.top, Math.min(r.top + y, b.bottom)) - r.top - y) < 9.25) out.push(i + ' covers the dot');
    if (b.left < r.left || b.right > r.right || b.top < r.top || b.bottom > r.bottom) out.push(i + ' runs off'); }
  for (let i = 0; i < it.length; i++) for (let j = i + 1; j < it.length; j++) { const a = it[i][1], b = it[j][1]; if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) out.push(it[i][0] + ' on ' + it[j][0]); }
  return out; })()"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        # now: the phone's clock. grid: what the Weather Service answers, by place (a function of lat, lon), 'down', or an event to wait for. wind: wind.json, changed, 'down', or an event
        async def page(port="Long Beach", now=FIX, grid=None, wind=None, vp=(390, 844), look="day", tz="America/Los_Angeles", keep=None, down=(), scale=1, wait=900, ready=True):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=scale, is_mobile=vp[0] < 900, has_touch=True, timezone_id=tz)
            state = {"screen": "night" if look == "nv" else look, "nightRed": look == "nv", **({"port": PI[port]} if port else {})}
            put = {"state": state, "ver": "0.36.46", "tipsSeen": 1, "lastBackup": int(FIX.timestamp() * 1000), **({"portSet": 1} if port else {}), **(keep or {})}
            await ctx.add_init_script("try { if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); " + "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in put.items()) + " } } catch (e) {}")
            pg = await ctx.new_page(); pg.set_default_timeout(6000); pg.errs, pg.asked = [], []
            pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300])); pg.on("request", lambda r: pg.asked.append(r.url))
            await pg.clock.set_system_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            pg.grid = grid or (lambda lat, lon: nws(T0, T0, F1(lat))); pg.wind = wind
            async def alerts(r):
                await r.fulfill(json={"type": "FeatureCollection", "updated": now.isoformat(), "features": []}, headers=CORS)
            async def points(r):
                if pg.grid == "down": return await r.abort()
                await r.fulfill(json={"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/T/" + r.request.url.split("/points/")[1]}}, headers=CORS)
            async def gridpoint(r):
                if isinstance(pg.grid, asyncio.Event): await pg.grid.wait(); pg.grid = lambda lat, lon: nws(T0, T0, F1(lat))
                if pg.grid == "down": return await r.abort()
                lat, lon = map(float, r.request.url.split("/T/")[1].split(",")); await r.fulfill(json=pg.grid(lat, lon), headers=CORS)
            async def windfile(r):
                w = pg.wind
                if isinstance(w, asyncio.Event): await w.wait(); return await r.fulfill(json=WIND)
                if w == "down": return await r.abort()
                await (r.fulfill(json=w) if w else r.continue_())
            async def tides(r): await r.fulfill(json={"predictions": [{"t": f"2026-12-{d} {h}", "v": "4.4", "type": k} for d in range(11, 15) for h, k in (("06:36", "L"), ("13:36", "H"))]}, headers=CORS)
            await pg.route("https://api.weather.gov/alerts/active*", alerts); await pg.route("https://api.weather.gov/points/**", points); await pg.route("https://api.weather.gov/gridpoints/**", gridpoint); await pg.route("**/data/wind.json", windfile)
            await pg.route("https://api.tidesandcurrents.noaa.gov/**", tides)
            for u in down: await pg.route(u, lambda r: r.abort())
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000)
            if ready: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            for _ in range(80 if ready and not isinstance(grid, asyncio.Event) and not isinstance(wind, asyncio.Event) else 0):   # a slow machine is still loading then: up to 8 s more, and an app that loads for good still fails
                if "Loading…" not in str((await read(pg)).get("text", "")): break
                await pg.wait_for_timeout(100)
            return ctx, pg
        read = lambda pg: pg.evaluate(READ)
        async def until(pg, f, ms=6000):   # f: what Home says, right yet?
            for _ in range(ms // 150):
                d = await read(pg)
                if f(d): return d
                await pg.wait_for_timeout(150)
            return await read(pg)
        async def drawn(pg, ms, name=None):   # the page's own timer, so a redraw asked for before it has been done, however slow the machine; with a harbor's name, until Home says it
            for _ in range(60):
                if await pg.evaluate("([ms, n]) => new Promise(ok => setTimeout(() => ok(!n || document.querySelector('#portBtn .hpn').textContent === n), ms))", [ms, name]): return
                ms = 100
        async def clock(pg, t, *, fixed=False):
            # A slow redraw can take 05:59:59 past 6 AM. Hold the requested instant for
            # the boundary checks while letting the page's timers and redraws run.
            if fixed: await pg.clock.set_fixed_time(t)
            else: await pg.clock.set_system_time(t)
            await pg.evaluate("window.sfcHome('draw')"); await drawn(pg, 250); return await read(pg)
        async def harbor(pg, n, ms=450): await pg.evaluate("i => { const s = document.querySelector('#port'); s.value = i; s.dispatchEvent(new Event('change', { bubbles: true })); }", str(PI[n])); await drawn(pg, ms, n); return await until(pg, lambda d: 'Loading' not in str(d))   # (Home draws the harbor's name and its numbers together: until the name is there, a slow machine still shows the last harbor)
        near_lat = lambda n: round(PORTS[PI[n]]["lat"] + 3 / 60 * math.cos(math.radians(PORTS[PI[n]].get("out", 240))), 4)
        cells = lambda d, k: d[k]["cells"] if d.get(k) else None

        async def s_now():
            ctx, pg = await page(); d = await read(pg)
            check("1_the_box_shows", d["shown"], d)
            check("1_between_the_picture_and_the_tiles", await pg.evaluate("(() => { const e = document.querySelector('#nextDays'); return !!e && e.previousElementSibling.matches('.homeChart') && e.nextElementSibling.id === 'tiles'; })()"))
            check("1_the_next_three_half_days", d.get("cols", [])[-3:] == ["Sat 6 AM–noon", "Sat Noon–6", "Sun 6 AM–noon"], d.get("cols"))
            want = near_words(FIX, T0, F1(near_lat("Long Beach"))); check("1_near_port_is_the_weather_service_forecast", cells(d, "near") == want and d["near"]["label"] == "Near port", [d.get("near"), want])
            want = out_words(OUT["Long Beach"], FIX); check("1_20_nm_out_is_the_wind_map_at_its_point", cells(d, "out") == want and "No forecast" not in want and d["out"]["label"] == "20 nm out", [d.get("out"), want])
            check("1_it_says_when_the_older_one_was_made", d.get("made") == "Forecast, 10 AM", d.get("made"))
            check("1_nothing_new_is_asked_for", [sum(k in u for u in pg.asked) for k in ("/data/wind.json", "/points/", "/gridpoints/", "/zones/")] == [1, 1, 1, 0], [u for u in pg.asked if "wind.json" in u or "weather.gov" in u])
            check("1_no_words_about_going", not re.search(r"\b(go|no-go|safe|good|bad|ok)\b", d.get("text", "") + " ".join(sum([d[k]["said"] for k in ("near", "out") if d.get(k)], [])), re.I), d)
            t = await pg.evaluate("[...document.querySelectorAll('#tiles .htile')].map(e => e.innerText.replace(/\\s+/g, ' ').trim())")
            check("1_plans_tile_keeps_the_tide_and_drops_the_forecast", any("PLAN High 4.4 ft 1:36 PM" in x.replace("Plan", "PLAN") for x in t) and not any(re.search(r"\bkn\b", x) for x in t), t)
            check("1_the_tiles_short_lines", any("Your fishing buddies" in x for x in t) and any("Port, boat, backups" in x for x in t), t)
            sem = await pg.evaluate("(() => { const e = document.querySelector('#nextDays'); return e && { t: !!e.querySelector('table'), col: [...e.querySelectorAll('thead th[scope=col]')].map(x => x.getAttribute('aria-label') || x.innerText), row: e.querySelectorAll('tbody th[scope=row]').length, name: (e.querySelector('table').getAttribute('aria-label') || '') + (e.querySelector('caption') || {}).textContent, btn: [...e.querySelectorAll('button')].map(x => [x.getAttribute('aria-label'), x.offsetWidth, x.offsetHeight]) }; })()")
            check("1_a_real_table_for_a_screen_reader", sem and sem["t"] and sem["row"] == 2 and "Saturday, 6 AM to noon" in sem["col"] and "Next days" in sem["name"] and len(sem["btn"]) == 1 and "Plan" in sem["btn"][0][0] and sem["btn"][0][2] > 100, sem)
            check("1_each_cell_in_words", bool(cells(d, "near")) and bool(re.search(r"^Wind from the [a-z-]+, \d+( to \d+)? knots, seas .*\d+ (foot|feet)$", d["near"]["said"][0])), d.get("near"))
            r = await pg.evaluate("(() => { const r = document.querySelector('#nextDays tbody td').getBoundingClientRect(); return [r.left + 20, r.top + 15]; })()"); await pg.touchscreen.tap(*r); await pg.wait_for_timeout(700)
            check("1_a_tap_opens_plan", await pg.evaluate("sfcT.home.cur") == "plan" and await pg.evaluate("location.hash") == "#plan"); check("1_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(grid=lambda lat, lon: nws(la(2026, 12, 11, 12), T0, F1(lat))); d = await read(pg)
            check("1_the_wind_maps_time_when_its_older", d.get("made") == "Wind map, 11:37 AM", d.get("made")); await ctx.close()

        async def s_harbors():   # every harbor, one after the other on the same phone: its own numbers, never the last one's
            ctx, pg = await page("Santa Barbara"); bad, seen = [], set()
            for n in PI:
                d = await harbor(pg, n)
                if n == "Ensenada":
                    f = await pg.evaluate("JSON.parse(localStorage.getItem(sfcT.home.fcKey() ? 'sfc.' + sfcT.home.fcKey() : ''))"); S = lambda k: {x[0]: x for x in f[k]}; W, D_, V = S("wind"), S("dir"), S("wave"); want = []
                    for a, e, _ in slots(FIX):
                        a, e = a.timestamp() * 1000, e.timestamp() * 1000; ts = [t for t in W if t < e and t + W[t][1] > a]
                        K = sorted(set(W) & set(V)); val = lambda t: (W[t][2] / 1.852, D_[t][2], V[t][2] * 3.28084)
                        def edge(t):   # (as out_words: on the way from one of the map's hours to the next)
                            i = max(x for x in K if x <= t); j = next((x for x in K if x > t), None)
                            if j is None or j - i > 6 * 3600000: return val(i)
                            q = (t - i) / (j - i); return val(i)[0] + (val(j)[0] - val(i)[0]) * q, val(j if q > .5 else i)[1], val(i)[2] + (val(j)[2] - val(i)[2]) * q
                        want.append(words([edge(a), *[val(t) for t in K if a < t < e], edge(e)]) if ts and all(t in V for t in ts) else "No forecast")
                    check("2_a_mexican_harbor_has_only_its_own_row", d["shown"] and d["out"] is None and cells(d, "near") == want and all(re.search(r"\d", c) for c in want) and d["made"] == "Wind map, 11:37 AM", [d, want]); continue
                want = [near_words(FIX, T0, F1(near_lat(n))), out_words(OUT[n], FIX)]; got = [cells(d, "near"), cells(d, "out")]; seen.add(json.dumps(got))
                if got != want or not all(re.search(r"\d ft$", c) for c in sum(want, [])): bad.append([n, got, want])
            check("2_all_12_harbors_have_two_rows_with_the_right_numbers", not bad and len(seen) == 12, [len(seen), bad[:2]])
            nm = {n: 3440.065 * 2 * math.asin(math.sqrt(math.sin(math.radians(a - PORTS[PI[n]]["lat"]) / 2) ** 2 + math.cos(math.radians(a)) * math.cos(math.radians(PORTS[PI[n]]["lat"])) * math.sin(math.radians(o - PORTS[PI[n]]["lon"]) / 2) ** 2)) for n, (a, o) in OUT.items()}
            check("2_the_points_are_20_nm_from_their_harbors", len(OUT) == 12 and all(19.5 < v < 20.5 for v in nm.values()), nm)
            check("2_and_the_app_reads_the_same_points", await pg.evaluate("sfcT.home.OUT20") == {k: list(v) for k, v in OUT.items()}, await pg.evaluate("sfcT.home.OUT20 || null")); check("2_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(None); d = await read(pg); check("2_no_harbor_no_box", not d["shown"] and not d.get("missing"), d)
            await pg.click('#portList button:has-text("Mission Bay")'); d = await until(pg, lambda d: d["shown"] and re.search(r"\d", str(cells(d, "near")))); check("2_until_one_is_picked", cells(d, "near") == near_words(FIX, T0, F1(near_lat("Mission Bay"))) and cells(d, "out") == out_words(OUT["Mission Bay"], FIX), d); await ctx.close()
            ctx, pg = await page("Dana Point Harbor"); pg.grid = "down"; d = await harbor(pg, "Oceanside Harbor", 900)   # the signal went: never the last harbor's numbers
            check("2_a_new_harbor_with_no_signal_never_keeps_the_old_ones_numbers", set(cells(d, "near") or []) == {"No forecast"} and cells(d, "out") == out_words(OUT["Oceanside Harbor"], FIX), d); await ctx.close()

        async def s_times():   # which half-days, at each kind of moment
            ctx, pg = await page(); D = (2026, 12, 12)
            for name, t in (("before_6_am", la(*D, 5, 59, 59)), ("just_after_6_am", la(*D, 6, 0, 1)), ("just_before_noon", la(*D, 11, 59, 50)), ("exactly_noon", la(*D, 12)), ("before_midnight", la(*D, 23, 59, 50)), ("after_midnight", la(2026, 12, 13, 0, 0, 5)), ("evening", la(*D, 18, 30))):
                d = await clock(pg, t, fixed=True); want = [s[2] for s in slots(t + datetime.timedelta(seconds=.3))]
                check(f"3_{name}", d.get("cols", [])[-3:] == want and cells(d, "near") == near_words(t + datetime.timedelta(seconds=.3), T0, F1(near_lat("Long Beach"))) and cells(d, "out") == out_words(OUT["Long Beach"], t + datetime.timedelta(seconds=.3)), [d, want])
            await pg.clock.set_system_time(la(2026, 12, 12, 5)); await pg.evaluate("window.sfcHome('draw')"); await pg.wait_for_timeout(250); await pg.clock.set_system_time(la(*D, 13)); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(300); d = await read(pg)
            check("3_coming_back_to_the_app_later_shows_the_next_ones", d.get("cols", [])[-3:] == ["Sun 6 AM–noon", "Sun Noon–6", "Mon 6 AM–noon"], d.get("cols")); await ctx.close()
            ctx, pg = await page(tz="Asia/Tokyo"); d = await read(pg)
            check("3_a_phone_set_to_another_time_zone_says_the_same", d.get("cols", [])[-3:] == ["Sat 6 AM–noon", "Sat Noon–6", "Sun 6 AM–noon"] and cells(d, "near") == near_words(FIX, T0, F1(near_lat("Long Beach"))) and cells(d, "out") == out_words(OUT["Long Beach"], FIX) and d["made"] == "Forecast, 10 AM", d); await ctx.close()
            for name, now, first in (("spring", la(2027, 3, 13, 20), la(2027, 3, 14, 6)), ("fall", la(2027, 11, 6, 20), la(2027, 11, 7, 6))):   # the clocks change at 2 AM: 6 AM is 6 AM on the new clock
                sh = (now - FIX).total_seconds() // (3 * H) * 3 * H; w = copy.deepcopy(WIND); mv = lambda t: (datetime.datetime.fromisoformat(t) + datetime.timedelta(seconds=sh)).isoformat(); w["t"] = [mv(t) for t in w["t"]]; w["far"]["t"] = [mv(t) for t in w["far"]["t"]]; w["built"] = mv(w["built"])
                st = now - datetime.timedelta(hours=2); f = lambda h: (h + 1, h * 9 % 360, 2 + h / 10); ctx, pg = await page(now=now, wind=w, grid=lambda lat, lon: nws(st, st, f)); d = await read(pg)
                h0 = int((first - st).total_seconds() // H); check(f"3_the_{name}_clock_change", first.hour == {"spring": 13, "fall": 14}[name] and d.get("cols", [])[-3:] == ["Sun 6 AM–noon", "Sun Noon–6", "Mon 6 AM–noon"] and f" {h0 + 1}–{h0 + 6} kn" in cells(d, "near")[0] and cells(d, "near") == near_words(now, st, f) and cells(d, "out") == out_words(OUT["Long Beach"], now, w), [d, h0]); await ctx.close()

        async def s_age():   # how old each row is, by its own time
            hrs = lambda h: FIX - datetime.timedelta(hours=h); G = lambda h: (lambda lat, lon: nws(hrs(h), hrs(h), F1(lat))); W = lambda h: {**WIND, "built": hrs(h).isoformat(), "wbuilt": FIX.isoformat()}
            for name, g, w, near, out, made in (("both_fresh", 2, 1, "Near port", "20 nm out", "Forecast, 10:15 AM"), ("near_13_h", 13, 1, "Near port 13 h old", "20 nm out", "Forecast, Thu 11:15 PM"), ("out_13_h", 2, 13, "Near port", "20 nm out 13 h old", "Wind map, Thu 11:15 PM"), ("near_47_h", 47, 1, "Near port 47 h old", "20 nm out", "Forecast, Wed 1:15 PM")):
                ctx, pg = await page(grid=G(g), wind=W(w)); d = await read(pg)
                check(f"4_{name}", d["shown"] and d["near"]["label"] == near and d["out"]["label"] == out and d["made"] == made and all(re.search(r"\d", c) for c in cells(d, "near") + cells(d, "out")), d); await ctx.close()
            ctx, pg = await page(grid=G(49), wind=W(1)); d = await read(pg)
            check("4_near_49_h_its_numbers_go", d["shown"] and len(cells(d, "near")) == 1 and "2 days old" in cells(d, "near")[0] and not re.search(r"kn|ft", cells(d, "near")[0]) and cells(d, "out") == out_words(OUT["Long Beach"], FIX) and d["made"] == "Wind map, 11:15 AM", d); await ctx.close()
            ctx, pg = await page(grid=G(49), wind=W(100)); d = await read(pg)
            check("4_both_old_no_numbers_at_all", d["shown"] and "2 days old" in cells(d, "near")[0] and "4 days old" in cells(d, "out")[0] and not re.search(r"\d (kn|ft)|Forecast,|Wind map,", d["text"]), d); await ctx.close()
            f, key = nws(hrs(30), hrs(30), F1())["properties"], "fc.%s,%s" % (near_lat("Long Beach"), -118.17); ms = lambda v: int(datetime.datetime.fromisoformat(v["validTime"][:-5]).timestamp() * 1000)
            kept = {"at": int(hrs(14).timestamp() * 1000), "updated": f["updateTime"], **{k: [[ms(v), 3600000, v["value"]] for v in f[n]["values"]] for k, n in (("wind", "windSpeed"), ("dir", "windDirection"), ("wave", "waveHeight"))}}
            ctx, pg = await page(grid="down", wind="down", keep={key: kept}); d = await until(pg, lambda d: d["out"] and "Loading" not in str(d["out"]))
            check("4_no_signal_the_saved_copy_says_its_own_age_not_when_it_was_fetched", d["shown"] and d["near"]["label"] == "Near port 30 h old" and all("kn" in c for c in cells(d, "near")) and set(cells(d, "out")) == {"No forecast"} and d["made"] == "Forecast, Thu 6:15 AM", d)
            d = await clock(pg, FIX + datetime.timedelta(hours=19)); check("4_and_it_grows_old_on_an_open_screen", "2 days old" in str(cells(d, "near")) and "kn" not in str(cells(d, "near")), d); await ctx.close()
            ctx, pg = await page(grid=lambda lat, lon: nws("2026-12-11T19:10:00+00:00", T0, F1(lat)), now=la(2026, 12, 11, 8, 40)); d = await read(pg)   # the feed's AM/PM slip (issuedMs, Dec 15 review)
            check("4_a_time_12_hours_ahead_is_the_feeds_slip", d["made"] == "Forecast, Thu 11:10 PM", d["made"]); await ctx.close()
            ctx, pg = await page(wind={**WIND, "built": None}); d = await read(pg); check("4_a_wind_map_with_no_time_shows_no_numbers", set(cells(d, "out")) == {"No forecast"} and d["made"] == "Forecast, 10 AM", d); await ctx.close()

        async def s_gaps():   # never a number from part of a half-day; zeros are numbers
            sat = int((la(2026, 12, 12, 6) - T0).total_seconds() // H); f = F1(near_lat("Long Beach")); full = near_words(FIX, T0, f); wv = lambda drop: {"values": [v for i, v in enumerate(nws(T0, T0, f)["properties"]["waveHeight"]["values"]) if i not in drop]}
            for name, kw, want in (("an_hour_missing", {"drop": (sat + 3,)}, ["No forecast", *full[1:]]), ("an_hour_empty", {"nulls": (sat + 7,)}, [full[0], "No forecast", full[2]]), ("the_seas_missing_an_hour", {"wave": wv((sat,))}, ["No forecast", *full[1:]]),
                                   ("it_ends_midway", {"hours": sat + 9}, [full[0], "No forecast", "No forecast"]), ("the_hours_around_it_dont_count", {"drop": (sat - 1, sat + 12)}, full), ("no_seas_at_all", {"wave": {"values": []}}, ["No forecast"] * 3)):
                ctx, pg = await page(grid=lambda lat, lon: nws(T0, T0, f, **kw)); d = await read(pg); check(f"5_{name}", cells(d, "near") == want, [cells(d, "near"), want]); await ctx.close()
            def says(rows): return lambda h: rows[(h - sat) % 6] if 0 <= h - sat < 6 else (30, 180, 9)
            for name, rows, want in (("no_wind_at_all", [(0, 0, 3)] * 6, "Calm 3 ft"), ("wind_under_1", [(.4, 90, 3), (.94, 90, 3)] * 3, "Calm 3 ft"), ("wind_of_1", [(1, 90, 3)] * 6, "E 1 kn · 3 ft"), ("a_calm_hour_in_a_windy_morning", [(0, 0, 3), (5, 270, 3)] * 3, "W 0–5 kn · 3 ft"), ("flat_seas", [(8, 270, 0)] * 6, "W 8 kn · <1 ft"),
                                     ("seas_under_a_foot", [(8, 270, .96)] * 6, "W 8 kn · <1 ft"), ("seas_from_under_a_foot", [(8, 270, .3), (8, 270, 2)] * 3, "W 8 kn · <1–2 ft"), ("direction_at_the_strongest_hour", [(5, 0, 3), (6, 45, 3), (14, 292, 3), (7, 180, 4), (7, 180, 4), (3, 90, 2)], "WNW 3–14 kn · 2–4 ft")):
                ctx, pg = await page(grid=lambda lat, lon: nws(T0, T0, says(rows))); d = await read(pg); check(f"5_{name}", cells(d, "near")[0] == want and cells(d, "near")[1] == "S 30 kn · 9 ft", [cells(d, "near"), want]); await ctx.close()
            # a value good for several hours counts in every half-day it reaches into, and only those
            six = {"values": [{"validTime": f"2026-12-12T{a}:00:00+00:00/PT6H", "value": v} for a, v in (("08", 3 * 1.852), ("20", 9 * 1.852))] + [{"validTime": "2026-12-12T14:00:00+00:00/PT6H", "value": 6 * 1.852}, {"validTime": "2026-12-13T02:00:00+00:00/P1DT0H", "value": 12 * 1.852}]}
            def long(lat, lon): g = nws(T0, T0, lambda h: (1, 270, 3)); g["properties"]["windSpeed"] = six; return g
            ctx, pg = await page(grid=long); d = await read(pg); check("5_values_that_last_hours", cells(d, "near") == ["W 6 kn · 3 ft", "W 9 kn · 3 ft", "W 12 kn · 3 ft"], cells(d, "near")); await ctx.close()
            w = copy.deepcopy(WIND); k = w["t"].index("2026-12-12T22:00:00+00:00")
            for q in "sdw": w[q][k] = " " * len(w[q][k])
            want = out_words(OUT["Long Beach"], FIX, w); ctx, pg = await page(wind=w); d = await read(pg); check("5_the_wind_map_with_an_hour_empty", cells(d, "out") == want and want[1] == "No forecast" and "kn" in want[0] + want[2], [cells(d, "out"), want]); await ctx.close()
            w = copy.deepcopy(WIND)
            for q in ("t", "s", "g", "d", "w", "r", "x", "p", "q"): del w[q][k - 1:k + 2]   # 11 AM, 2 PM and 5 PM gone: 8 AM can't stand for the whole afternoon
            ctx, pg = await page(wind=w); d = await read(pg); check("5_the_wind_map_missing_hours_never_fills_them", cells(d, "out")[1] == "No forecast" and cells(d, "out")[2] == want[2], [cells(d, "out"), want]); await ctx.close()

        async def s_loading():   # not tried yet is "Loading…"; tried and failed is "No forecast"
            # Keep one reply held. Read both rows once the other row leaves Loading, even if it failed.
            async def other_row(pg, key):
                return await until(pg, lambda d: cells(d, key) and cells(d, key) != ["Loading…"], 20000)

            ev = asyncio.Event(); ctx, pg = await page(grid=ev); d = await other_row(pg, "out")
            check("6_near_port_loading", cells(d, "near") == ["Loading…"] and cells(d, "out") == out_words(OUT["Long Beach"], FIX) and d["made"] == "Wind map, 11:37 AM", d)
            ev.set(); d = await until(pg, lambda d: "kn" in str(cells(d, "near"))); check("6_then_its_numbers", cells(d, "near") == near_words(FIX, T0, F1(near_lat("Long Beach"))), d); await ctx.close()
            ev = asyncio.Event(); ctx, pg = await page(wind=ev); d = await other_row(pg, "near")
            check("6_20_nm_out_loading", cells(d, "out") == ["Loading…"] and "kn" in str(cells(d, "near")), d)
            ev.set(); d = await until(pg, lambda d: "kn" in str(cells(d, "out")), 1500); check("6_the_wind_draws_home_when_it_comes", cells(d, "out") == out_words(OUT["Long Beach"], FIX), d); await ctx.close()
            ctx, pg = await page(grid="down", wind="down"); d = await read(pg); check("6_no_signal_and_nothing_saved", set(cells(d, "near")) == {"No forecast"} == set(cells(d, "out")) and "Forecast," not in d["made"], d); await ctx.close()
            ctx, pg = await page("Ensenada", wind="down"); d = await read(pg); check("6_a_mexican_harbor_without_the_wind_map", set(cells(d, "near")) == {"No forecast"} and d["out"] is None, d); await ctx.close()
            ctx, pg = await page(down=["**/data/app.json"], ready=False, wait=2500); d = await read(pg); check("6_the_days_data_didnt_load_never_loading_for_good", not d.get("missing") and "Loading" not in d["text"], d); check("6_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(keep={"fc.%s,%s" % (near_lat("Long Beach"), -118.17): {"at": int(FIX.timestamp() * 1000), "updated": FIX.isoformat(), "wind": 5, "dir": None, "wave": [[1], None, "x"]}}); d = await read(pg)
            check("6_a_broken_saved_copy_says_no_forecast", set(cells(d, "near")) == {"No forecast"} and "kn" in str(cells(d, "out")) and await pg.evaluate("document.querySelectorAll('#tiles .htile').length") == 4, d); await ctx.close()

        async def s_review():   # what a fresh reviewer found (Dec 24)
            Z = json.load(urllib.request.urlopen(BASE + "data/zones.json"))["zones"]
            def rings(x): return [x] if x and isinstance(x[0], list) and x[0] and isinstance(x[0][0], (int, float)) else [q for y in x if isinstance(y, list) for q in rings(y)]
            def inside(la_, lo, ring):
                c, pts = False, [(q if abs(q[0]) > 90 else (q[1], q[0])) for q in ring]
                for (x1, y1), (x2, y2) in zip(pts, pts[-1:] + pts[:-1]):
                    if (y1 > la_) != (y2 > la_) and lo < (x2 - x1) * (la_ - y1) / (y2 - y1) + x1: c = not c
                return c
            off = {n: [k for k, v in Z.items() if any(inside(*OUT[n], q) for q in rings(v["rings"]))] for n in OUT}
            watched = lambda n: PORTS[PI[n]].get("z") or (["PZZ655", "PZZ676"] if PORTS[PI[n]]["lat"] > 33.39 else ["PZZ740", "PZZ745"])   # (portZones in app.js)
            check("8_a_warning_for_each_point_is_one_its_harbor_shows", all(len(z) == 1 and z[0] in watched(n) for n, z in off.items()), {n: [z, watched(n)] for n, z in off.items() if not z or z[0] not in watched(n)})
            # the app left open: the forecast near port is asked for again, at most once an hour
            ctx, pg = await page(now=la(2026, 12, 11, 12, 15)); n = lambda: sum("/gridpoints/" in u for u in pg.asked); was = n(); pg.grid = lambda lat, lon: nws(la(2026, 12, 11, 15), T0, lambda h: (28, 292, 10)); back = "document.dispatchEvent(new Event('visibilitychange'))"
            await pg.clock.set_system_time(la(2026, 12, 11, 12, 50)); await pg.evaluate(back); await pg.wait_for_timeout(900); check("8_back_after_half_an_hour_asks_for_nothing", n() == was, [n(), was])
            await pg.clock.set_system_time(la(2026, 12, 11, 15, 55)); await pg.evaluate(back); d = await until(pg, lambda d: "28 kn" in str(cells(d, "near"))); check("8_back_after_hours_shows_the_new_forecast", cells(d, "near") == ["WNW 28 kn · 10 ft"] * 3 and d["made"] == "Wind map, 11:37 AM" and n() == was + 1, [d, n(), was]); await ctx.close()
            # Ensenada: the wind map's shore cell says seas of exactly 0 while the water beside it has 5 ft
            e = PORTS[PI["Ensenada"]]; out = math.radians(e.get("out", 240)); here = (round(e["lat"] + 3 / 60 * math.cos(out), 4), round(e["lon"] + 3 / 60 * math.sin(out) / math.cos(math.radians(e["lat"])), 4)); g = WIND; x, y = int((here[1] - g["lon0"]) / g["res"]), int((here[0] - g["lat0"]) / g["res"])
            ctx, pg = await page("Ensenada"); d = await read(pg); near_ft = [[v * .5 for v in (ALPHA.get(g["w"][i][(y + dy) * g["nx"] + x + dx]) for dx in (0, 1) for dy in (0, 1)) if v] for i in range(8, 11)]; top = [int(re.search(r"(\d+) ft", c)[1]) for c in cells(d, "near")]
            check("8_seas_of_exactly_zero_at_the_shore_arent_a_forecast", all(near_ft) and top[0] >= r0(min(map(min, near_ft))), [top, near_ft]); await ctx.close()
            # the phone's storage is full: the forecast that loaded is the one shown
            ctx, pg = await page(); await pg.evaluate("(() => { const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k.startsWith('sfc.fc.')) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); }; })()")
            pg.grid = lambda lat, lon: nws(la(2026, 12, 11, 15), T0, lambda h: (28, 292, 10)); await pg.clock.set_system_time(la(2026, 12, 11, 15, 55)); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); d = await until(pg, lambda d: "28 kn" in str(cells(d, "near"))); check("8_with_storage_full_home_shows_what_loaded", cells(d, "near") == ["WNW 28 kn · 10 ft"] * 3, d); await ctx.close()
            # wind that builds through the afternoon: the 6 PM end counts
            w = copy.deepcopy(WIND); C = {v: k for k, v in ALPHA.items()}
            for i, t in enumerate(w["t"]):
                h = (datetime.datetime.fromisoformat(t) - la(2026, 12, 12, 12)).total_seconds() / H; v = C[int(max(5, min(35, 10 + 3 * h)))]; w["s"][i] = "".join(v if c in ALPHA else c for c in w["s"][i])
            ctx, pg = await page(wind=w); d = await read(pg); want = out_words(OUT["Long Beach"], FIX, w); check("8_building_wind_counts_to_the_end", cells(d, "out") == want and int(re.search(r"(\d+) kn", cells(d, "out")[1])[1]) >= 27, [cells(d, "out"), want]); await ctx.close()
            # Plan says where the second row is
            ctx, pg = await page("Dana Point Harbor"); t = await pg.evaluate("(document.querySelector('#fcOut') || {}).textContent || ''"); check("8_plan_says_where_20_nm_out_is", "20 nm" in t and "west-southwest of Dana Point Harbor" in t and "wind map" in t, t); await harbor(pg, "Ensenada"); t = await pg.evaluate("(document.querySelector('#fcOut') || { hidden: true }).hidden"); check("8_but_not_for_a_harbor_without_one", t is True, t); check("8_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_gusts():   # strong gusts are said (Dec 24): 20 kn or more, and at least 5 over the strongest wind; the condition only
            # the first half-day shown is 20 to 26 hours after 10 AM (Sat 6 AM to noon), then 26 to 32, then 44 to 50
            async def one(name, g, want, f=lambda h: (14, 292, 3), said=None):
                ctx, pg = await page(grid=lambda lat, lon: nws(T0, T0, f, gust=g)); d = await read(pg); check(f"9_{name}", cells(d, "near") == want and (said is None or d["near"]["said"][0] == said) and not pg.errs, d["near"]); await ctx.close()
            plain = ["WNW 14 kn · 3 ft"] * 3
            await one("strong_gusts_are_said", lambda h: 28.4 if h == 23 else 15, ["WNW 14 gusts 28 kn · 3 ft"] + plain[1:], said="Wind from the west-northwest, 14 knots, gusts to 28 knots, seas 3 feet")
            await one("gusts_of_20_and_6_over", lambda h: 20, ["WNW 14 gusts 20 kn · 3 ft"] * 3)
            await one("under_20_stays_quiet", lambda h: 19.4, plain)
            await one("under_5_over_the_wind_stays_quiet", lambda h: 26, ["WNW 22 kn · 3 ft"] * 3, f=lambda h: (22, 292, 3))
            await one("measured_against_the_strongest_wind_shown", lambda h: 24, ["WNW 10–20 kn · 3 ft"] * 3, f=lambda h: (20 if h % 6 == 0 else 10, 292, 3))
            await one("a_gust_just_before_or_after_isnt_in_it", lambda h: 30 if h in (19, 32) else 15, plain)
            await one("no_gust_forecast_hides_nothing", lambda h: None, plain)
            await one("one_known_strong_gust_is_enough", lambda h: 30 if h == 21 else None, ["WNW 14 gusts 30 kn · 3 ft"] + plain[1:])
            ctx, pg = await page(grid=lambda lat, lon: nws(T0, T0, lambda h: (14, 292, 3), gust=lambda h: 28)); t = (await read(pg))["text"]; check("9_no_words_about_going", not re.search(r"\b(go|no-go|safe|unsafe|danger)", t, re.I), t); await ctx.close()

        async def s_fit():   # every size and look: nothing cut, big enough to read, the five tiles on one screen
            BOX = """(() => { const e = document.querySelector('#nextDays'), r = e.getBoundingClientRect(), h = document.querySelector('#home'), txt = [], over = [];
              for (const x of e.querySelectorAll('*')) { const own = [...x.childNodes].filter(n => n.nodeType === 3 && n.data.trim()); if (!own.length) continue; const px = parseFloat(getComputedStyle(x).fontSize); txt.push([own[0].data.trim(), px, !!x.closest('td b') && !x.matches('.hddir')]);
                const c = (x.closest('td, th') || e).getBoundingClientRect(); for (const n of own) { const g = document.createRange(); g.selectNodeContents(n); const q = g.getBoundingClientRect(); if (q.right > c.right + 1 || q.left < c.left - 1 || q.bottom > r.bottom || q.right > r.right) over.push([n.data.trim(), Math.round(q.right - c.right)]); } }
              const cut = [...document.querySelectorAll('#tiles .htile')].filter(t => { const i = t.querySelector('.hinner'); return i.scrollHeight > i.clientHeight + 1 || i.scrollWidth > i.clientWidth + 1 || t.querySelector('.htsub').scrollHeight > t.querySelector('.htsub').clientHeight + 1 || t.querySelector('.htname').getBoundingClientRect().top < t.querySelector('.htop .ic').getBoundingClientRect().bottom; }).map(t => [t.innerText, t.querySelector('.hinner').scrollHeight, t.querySelector('.hinner').clientHeight]);
              const big = document.querySelector('.hbig .hinner'), lines = Math.max(...[...document.querySelectorAll('#line .hcell')].map(x => x.getBoundingClientRect().bottom)) <= document.querySelector('.hbelow').getBoundingClientRect().bottom;
              return { min: Math.min(...txt.map(t => t[1])), num: Math.min(...txt.filter(t => t[2]).map(t => t[1])), over, cut, map: lines, pic: document.querySelector('#homePic').clientHeight, last: [...document.querySelectorAll('#tiles .htile')].pop().getBoundingClientRect().bottom, H: innerHeight, side: h.scrollWidth <= h.clientWidth, box: Math.round(r.height), n: document.querySelectorAll('#home .htile').length }; })()"""
            wide = lambda lat, lon: nws(FIX - datetime.timedelta(hours=26), T0, lambda h: (10 + h % 6 * 3, 292, 8 + h % 6), gust=lambda h: 38)   # the widest it gets: "WNW 10–25", "gusts 38", "8–13 ft", "26 h old"
            for vp, look in [((390, 844), l) for l in ("day", "night", "sun", "nv")] + [((375, 667), "day"), ((320, 568), "day"), ((320, 568), "sun"), ((844, 390), "day"), ((568, 320), "day"), ((1280, 900), "day")]:
                for g in (None, wide):
                    ctx, pg = await page(vp=vp, look=look, grid=g); d, m = await read(pg), await pg.evaluate(BOX); tag = f"{look}_{vp[0]}{'_widest' if g else ''}"
                    if g: check(f"7_the_widest_is_there_{tag}", cells(d, "near")[0] == "WNW 10–25 gusts 38 kn · 8–13 ft" and d["near"]["label"] == "Near port 26 h old", d)
                    check(f"7_nothing_cut_{tag}", not m["over"] and not m["cut"] and m["map"] and m["side"], m); check(f"7_big_enough_{tag}", m["min"] >= 13 and m["num"] >= 15, m)
                    if vp == (390, 844): check(f"7_five_tiles_on_one_screen_{tag}", m["last"] <= m["H"] and m["pic"] < 130, m)
                    if look == "nv": check(f"7_night_vision_is_red_{tag}", await pg.evaluate("""(() => { const bad = []; for (const x of document.querySelectorAll('#nextDays, #nextDays *')) { const s = getComputedStyle(x); for (const k of ['color', 'backgroundColor', 'borderTopColor']) { const [r, g, b, a = 1] = s[k].match(/[\\d.]+/g).map(Number); if (a && (b > 0 || g > .43 * r)) bad.push([x.tagName, k, s[k]]); } } return bad; })()""") == [])
                    await ctx.close()
            for vp in ((390, 844), (375, 667), (320, 568), (844, 390), (1280, 900)):
                ctx, pg = await page(vp=vp); bad = []
                for n in PI:
                    await harbor(pg, n, 350); o = await pg.evaluate(DOT)
                    if o: bad.append([n, o])
                check(f"7_the_shorter_picture_shows_every_harbors_dot_and_its_words_{vp[0]}", not bad, bad); await ctx.close()
            ctx, pg = await page(down=["**/fonts/**"], grid=wide); m = await pg.evaluate(BOX); check("7_nothing_cut_in_a_wider_font", not m["over"] and m["side"], m); await ctx.close()
            ctx, pg = await page(down=["https://api.weather.gov/alerts/**"], wait=2500); o = await pg.evaluate(DOT); check("7_warnings_not_checked_covers_nothing", not o and await pg.evaluate("!document.querySelector('#warnChip').hidden"), o); await ctx.close()

        for f in (s_now, s_harbors, s_times, s_age, s_gaps, s_loading, s_review, s_gusts, s_fit):
            if ONLY and f.__name__ not in ONLY: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
