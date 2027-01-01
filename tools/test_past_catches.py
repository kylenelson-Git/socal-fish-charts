"""Fill in past catches, the Log book's side (requirement: the spec's "Fill in past catches"; Kyle, Dec 22, 2026: "make sure we can go back in
data and update past catches with current and temp and other data"; approved as pictured the same evening). Numbers in the check names are the
requirement's. The files for past days (pipeline/past_days.py, tools/test_past_days.py) are made up here: every reading, catch and place is invented.
    python3 tools/run_gate.py --only test_past_catches.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_past_catches.py)"""
import asyncio, base64, datetime, gzip, json, math, os, re, struct, sys, urllib.request
from zoneinfo import ZoneInfo
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = os.environ.get("SFC_SHOTS")
UTC, LA = datetime.timezone.utc, ZoneInfo("America/Los_Angeles")
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment
BANK, SOUTH, BAY = (33.4123, -118.0456), (32.6123, -117.4256), (32.7812, -117.2289)   # open water, open water, Mission Bay
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}", flush=True)
def at(y, mo, d, h=0, mi=0, fold=0): return datetime.datetime(y, mo, d, h, mi, tzinfo=LA, fold=fold).astimezone(UTC)
def iso(t): return t.strftime("%Y-%m-%dT%H:%M:%S.000Z")
def entry(i, when, pos, cond=None, **k):
    return {"id": i, "v": 1, "t": iso(when), "lat": pos[0] if pos else None, "lon": pos[1] if pos else None, "src": "gps", "species": "Yellowtail", "count": 3, "kept": "kept", "size": None,
            "bait": "Flylined bait", "method": "", "notes": "", "photo": None, "cond": {"live": False} if cond is None else cond, **k}
LIVE = {"live": True, "sst": {"f": 50.5, "day": "2026-10-14"}, "cur": {"kn": 1.9, "dir": 90, "word": "Across the coast", "comp": "E", "at": "2026-10-15T14:00Z"},
        "wind": {"kn": 33, "dir": 20, "gust": None, "at": "Angels Gate", "nm": 20}, "waves": {"ft": 9.9, "s": 9, "dir": 270, "at": "Nowhere", "nm": 5}}

# ---------- a made-up file for one date, in the shape tools/test_past_days.py checks ----------
def b64(b): return base64.b64encode(b).decode()
def t0_of(day): return int((datetime.datetime(day.year, day.month, day.day, tzinfo=LA).astimezone(UTC) - datetime.timedelta(hours=1)).timestamp())
def nh_of(day): n = day + datetime.timedelta(days=1); return int((datetime.datetime(n.year, n.month, n.day, tzinfo=LA).timestamp() - datetime.datetime(day.year, day.month, day.day, tzinfo=LA).timestamp()) // 3600) + 2
def sst(f):   # f(lat, lon) -> degrees F, or None for land
    la0, lo0, s, ny, nx, n, out = 29.9, -120.6, .02, 231, 261, 0, b""
    for j in range(ny):
        row = [0 if f(la0 + j * s, lo0 + i * s) is None else round(f(la0 + j * s, lo0 + i * s) * 10) for i in range(nx)]; n += sum(v != 0 for v in row)
        out += struct.pack(f"<{nx}h", *[v - (row[i - 1] if i else 0) for i, v in enumerate(row)])
    return {"src": "mur", "lat0": la0, "lon0": lo0, "dlat": s, "dlon": s, "ny": ny, "nx": nx, "n": n, "f10": b64(out)}
def radar(nh, uv, km=6):   # uv(hour index, lat, lon) -> (u, v) cm/s or None
    la0, lo0, s, ny, nx = (30.3, -120.6, .055, 77, 88) if km == 6 else (32.4, -118.7, .02, 62, 83)
    cells = [(la0 + j * s, lo0 + i * s) for j in range(ny) for i in range(nx)]; g = [[uv(h, *c) for c in cells] for h in range(nh)]
    m = [any(g[h][k] for h in range(nh)) for k in range(len(cells))]; bits = bytearray((len(cells) + 7) // 8)
    for k, x in enumerate(m):
        if x: bits[k // 8] |= 128 >> (k % 8)
    pick = lambda w: b64(bytes((g[h][k][w] if g[h][k] else -128) & 255 for h in range(nh) for k, x in enumerate(m) if x))
    return {"lat0": la0, "lon0": lo0, "dlat": s, "dlon": s, "ny": ny, "nx": nx, "got": nh, "n": sum(m), "m": b64(bytes(bits)), "u": pick(0), "v": pick(1)}
def buoy(i, name, la, lo, wind=None, waves=None, temp=None):   # each: [(minutes after the date's midnight, values...)]
    k = lambda rows: [[(m + 60) // 60, m + 60, *v] for m, *v in rows or []]
    return [i, name, la, lo, k(wind), k(waves), k(temp)]
def dayfile(day, pend=(), **parts):
    d = {"v": 1, "day": day.isoformat(), "t0": t0_of(day), "nh": nh_of(day), "pend": list(pend), "asked": {}, "tries": {}}
    for k in ("sst", "cur2", "cur6", "obs"):
        if k in parts: d[k] = parts[k]
        elif k not in pend: d[k] = None
    return gzip.compress(json.dumps(d).encode())
OCT15, AUG15 = datetime.date(2026, 10, 15), datetime.date(2025, 8, 15)
WARM = sst(lambda la, lo: 70.8 if la > 33 else 68.2)
NW = lambda h, la, lo: (-22, 22)      # toward the northwest, 0.6 kn: uphill here
def oct15(**k):
    return dayfile(OCT15, **{"sst": WARM, "cur2": None, "cur6": radar(26, NW), "obs": [
        buoy("46253", "San Pedro South", 33.576, -118.181, waves=[(416, 3.4, 15, 180), (446, 9, 9, 9)], temp=[(416, 72.7), (446, 60)]),
        buoy("PRJC1", "Pier J", 33.733, -118.186, wind=[(402, 1, 1, 1), (432, 340, 6, 8)])], **k})
def aug15(**k):
    return dayfile(AUG15, **{"sst": WARM, "cur2": None, "cur6": None, "obs": [buoy("46232", "Point Loma South", 32.517, -117.425, wind=[(432, 180, 6, 9)], waves=[(416, 4.3, 15, 180)], temp=[(416, 66.7)])], **k})
def index(*days, pend=(), **k): return {"v": 1, "built": "2026-12-11T14:30Z", "from": "2022-01-01", "to": "2026-12-09", "curFrom": "2026-09-23", "have": [[d, d] for d in sorted(days)] or [], "pend": list(pend), "last": {}, **k}
FILES = {"2026-10-15": oct15(), "2025-08-15": aug15()}

LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => { o.result.close(); r(q.result); }; q.onerror = () => r([]); }; })"
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
OVER = "[...document.querySelectorAll('#hlog *')].filter(e => e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1).map(e => (e.id || e.className || e.tagName) + ':' + Math.round(e.getBoundingClientRect().right)).slice(0, 6)"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(log=(), files=FILES, ix=None, vp=(390, 844), look='day', red=False, now=FIX, off=False, hold=None, init=None):
            """past: files served by date (bytes, or a number for that HTTP status); pg.past: what was asked for; hold: an Event the day files wait for."""
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2 if SHOTS else 1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', accept_downloads=True)
            state = json.dumps({"screen": look, "port": 0, "nightRed": red})
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({state}));"
                f" localStorage.setItem('sfc.ver', '\"0.36.46\"'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(now.timestamp() * 1000)}'); }} }} catch (e) {{}}")
            if init: await ctx.add_init_script(init)
            pg = await ctx.new_page(); patient.limit(pg, 5000); pg.set_default_navigation_timeout(30000); pg.errs, pg.past, pg.all = [], [], []
            pg.files, pg.ix, pg.hold = dict(files), index(*files) if ix is None else ix, hold
            pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            pg.on('console', lambda m: pg.errs.append(m.text[:300]) if m.type == 'error' and 'Failed to load' not in m.text and 'ERR_' not in m.text else None)   # (a mistake on the page is caught by its guard and only said here)
            pg.on('request', lambda r: pg.all.append(r.url + ' ' + (r.post_data or '')))
            await pg.clock.set_system_time(now)
            async def past(r):
                u = r.request.url.split('/data/past/')[1]; pg.past.append(u)
                if u == 'index.json': return await (r.fulfill(status=pg.ix) if isinstance(pg.ix, int) else r.fulfill(json=pg.ix))
                if pg.hold: await pg.hold.wait()
                f = pg.files.get(u[5:15], 404)
                await (r.fulfill(status=f) if isinstance(f, int) else r.fulfill(body=f, content_type='application/gzip'))
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            await pg.route("**/data/past/**", past)
            if off:
                async def app(r):
                    t = await (await r.fetch()).text(); t2 = re.sub(r"(logPast:\s*)(true|!0)", r"\1false", t); check("13_the_switch_is_there", t2 != t, [r.request.url, len(t)]); await r.fulfill(body=t2, content_type='text/javascript')
                await pg.route(re.compile(r"/app\.js(\?|$)"), app)
            if log: await pg.goto(BASE + "licenses.html"); await pg.evaluate(PUT, list(log))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
            return ctx, pg
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def tap(pg, sel): await pg.evaluate("s => document.querySelector(s).click()", sel)
        async def logs(pg): return {e["id"]: e for e in await pg.evaluate(LOGS)}
        async def book(pg, wait=None, ms=700):   # opens the Log book, as a tap on the bar does; waits for the fill
            await tap(pg, '#hbar [data-bar=map]'); await pg.wait_for_timeout(150); await tap(pg, '#hbar [data-bar=log]')
            for _ in range(60):
                await pg.wait_for_timeout(100)
                if wait is None or await wait(): break
            await pg.wait_for_timeout(ms); return await logs(pg)
        def has(pg, i, *ks):
            async def f(): c = ((await logs(pg)).get(i) or {}).get("cond") or {}; return all(k in c for k in ks)
            return f
        async def detail(pg, i):
            await tap(pg, f'.hlrow[data-id="{i}"]'); await pg.wait_for_timeout(350)
            rows = dict(await pg.evaluate("[...document.querySelectorAll('#hlogDetail .hlogcond dt')].map(d => [d.innerText.trim(), d.nextElementSibling.innerText.replace(/\\s+/g, ' ').trim()])"))
            t = await T(pg, '#hlogDetail'); return rows, t
        async def back(pg): await tap(pg, '#hlogDetail .hlogback'); await pg.wait_for_timeout(300)
        async def shot(pg, n):
            if SHOTS: await pg.screenshot(path=f"{SHOTS}/{n}.png")
        async def edit(pg, i): await pg.evaluate("i => sfcT.v036.edit(i)", i); await pg.wait_for_selector('#logForm:not([hidden])')
        async def move(pg, i, text):
            await edit(pg, i)
            if await pg.evaluate("document.querySelector('#lfWays').hidden"): await pg.click('#lfMove')
            await pg.click('#lfWays [data-way=type]'); await pg.fill('#lfLL', text); await pg.click('#lfLLUse'); await pg.click('#lfSave')
            for _ in range(80):
                await pg.wait_for_timeout(150)
                if await pg.evaluate("document.querySelector('#logForm').hidden"): break
            return (await logs(pg))[i]
        bare = lambda x: {k: v for k, v in x.items() if v is not None} if isinstance(x, dict) else x   # (a backup file leaves an empty value out, as it always has)
        reads = ("sst", "cur", "wind", "waves")

        async def s_fill():   # 1, 2, 3, 4, 5, 12
            mine = entry("mine", at(2026, 10, 15, 7, 10), BANK, cond={k: v for k, v in LIVE.items() if k != "wind"})
            log = [entry("a", at(2026, 10, 15, 7, 10), BANK), entry("b", at(2025, 8, 15, 7, 10), SOUTH, species="Bluefin tuna", count=1), mine, entry("np", at(2026, 10, 15, 7, 10), None),
                   entry("now", FIX - datetime.timedelta(hours=2), BANK, cond={"live": True}), entry("old", at(2019, 8, 15, 7, 10), SOUTH), entry("nc", at(2026, 10, 15, 7, 12), BANK, cond=None) | {"cond": None}]
            ctx, pg = await page(log); await shot(pg, "map"); got = await book(pg, has(pg, "b", "sst")); a, c = got["a"]["cond"], got["b"]["cond"]
            check("1_the_missing_readings_are_filled_in", all(k in a for k in reads), a)
            check("1_water_is_the_maps_nearest_cell_in_whole_degrees", a.get("sst", {}).get("f") == 71 and c.get("sst", {}).get("f") == 68, [a, c])
            u = a.get("cur") or {}; check("1_current", abs(u.get("kn", 0) - .6) < .02 and u.get("dir") == 315 and u.get("word") == "Uphill" and u.get("comp") == "NW" and not u.get("model"), u)
            w = a.get("wind") or {}; check("1_wind_is_the_reading_nearest_in_time", w.get("kn") == 6 and w.get("dir") == 340 and w.get("gust") == 8 and w.get("at") == "Pier J" and 19 <= w.get("nm", 0) <= 21, w)
            v = a.get("waves") or {}; check("1_waves", v.get("ft") == 3.4 and v.get("s") == 15 and v.get("dir") == 180 and 11 <= v.get("nm", 0) <= 13, v)
            check("1_a_catch_with_nothing_saved_at_all_fills_too", all(k in (got["nc"]["cond"] or {}) for k in reads), got["nc"])
            check("2_a_saved_reading_is_never_replaced", all(got["mine"]["cond"][k] == LIVE[k] for k in ("sst", "cur", "waves")) and got["mine"]["cond"].get("wind", {}).get("kn") == 6, got["mine"]["cond"])
            check("2_and_only_the_missing_one_is_marked", {k for k in (got["mine"]["cond"].get("filled") or {}) if k in reads} == {"wind"}, got["mine"]["cond"].get("filled"))
            check("3_marked_in_the_record", all(isinstance((a.get("filled") or {}).get(k), dict) for k in reads), a.get("filled"))
            check("4_no_radar_that_far_back_is_left_empty", "cur" not in c and "cur" not in (c.get("filled") or {}), c)
            check("5_no_position_is_left_alone", got["np"]["cond"] == {"live": False, "moon": got["np"]["cond"].get("moon")} or not any(k in got["np"]["cond"] for k in reads), got["np"]["cond"])
            check("1_a_live_catch_from_today_is_left_alone", not any(k in got["now"]["cond"] for k in reads), got["now"]["cond"])
            t = await T(pg, '.hlogfill'); check("1_the_line_at_the_top", re.match(r"Filled in 4 past catches with water temperature, current, wind and waves\. 1 of them has no current record\. OK$", t), t)
            check("1_ok_is_a_full_tap", await pg.evaluate("(() => { const b = document.querySelector('.hlogfill button'); if (!b) return 0; const r = b.getBoundingClientRect(); return Math.min(r.width, r.height); })()") >= 44)
            heads = await pg.evaluate("[...document.querySelectorAll('.hlthead b')].map(e => e.textContent)"); check("12_the_year_shows_for_another_year", any(re.match(r"Fri, Aug 15, 2025\b", h) for h in heads) and any(re.match(r"Thu, Oct 15( ·|$)", h) for h in heads), heads)
            conds = await pg.evaluate("[...document.querySelectorAll('.hltcond')].map(e => e.textContent)"); check("3_the_list_says_about", any(x.startswith("Water about 68°F") for x in conds), conds)
            await shot(pg, "list"); rows, t = await detail(pg, "a"); await pg.evaluate("document.querySelector('.hldtitle').scrollIntoView()"); await shot(pg, "detail")
            check("3_water_says_where_it_came_from", rows["Water"] == "About 71°F Filled in later · NASA’s satellite map for Oct 15. San Pedro South buoy, 12 nm away: 72.7°F", rows)
            check("3_current", rows["Current"] == "Uphill · 0.6 kn toward NW Filled in later · shore radar, 6 to 8 AM", rows)
            check("3_wind", rows["Wind"] == "6 kn from NNW, gusts 8 (Pier J) Filled in later · 20 nm away, 7:12 AM", rows)
            check("3_waves", rows["Waves"] == "3.4 ft @ 15 s from S (San Pedro South buoy) Filled in later · 12 nm away, 6:56 AM", rows)
            check("3_moon_and_light_say_so_quietly", all(rows[k].endswith("Worked out from the time and place") and "(" not in rows[k] for k in ("Moon", "Light")), rows)
            check("3_the_line_under_them", 'Lines marked “Filled in later” come from past records for that day and place, not from the moment you logged it.' in t and "Logged later" not in t and "No conditions were saved" not in t, t)
            await back(pg); rows, t = await detail(pg, "b"); await pg.evaluate("document.querySelector('.hldtitle').scrollIntoView()"); await shot(pg, "older")
            check("4_the_reason_is_shown", rows["Current"] == "No radar record that far back", rows); check("12_the_year_shows_on_its_page", "Fri, Aug 15, 2025 · 7:10 AM" in t, t)
            await back(pg); rows, t = await detail(pg, "old"); check("4_before_the_records_begin", all(rows[k] == "No record that far back" for k in ("Water", "Current", "Wind", "Waves")), rows)
            await back(pg); rows, t = await detail(pg, "mine"); check("3_only_the_filled_line_is_marked", rows["Water"] == "50.5°F, chart of Oct 14" and "Filled in later" in rows["Wind"], rows)
            await back(pg); await tap(pg, '.hlogfill button'); await pg.wait_for_timeout(200); check("1_ok_closes_it", await T(pg, '.hlogfill') == '')
            asked = sorted(pg.past); check("1_one_file_a_date_and_the_list", asked == ["2025/2025-08-15.json.gz", "2026/2026-10-15.json.gz", "index.json"], asked)
            bad = [u for u in pg.all if re.search(r"33\.41|118\.04|32\.61|117\.42|33%2E41", u)]; check("no_request_holds_a_catchs_place", not bad, bad)
            pg.past.clear(); await book(pg); check("2_a_second_visit_asks_for_nothing", pg.past == [] and await T(pg, '.hlogfill') == '', [pg.past, await T(pg, '.hlogfill')])
            check("1_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_rules():   # 4: when there is no honest reading
            D = datetime.date(2026, 10, 20); w = lambda h, **k: entry(k.pop("i"), at(2026, 10, 20, h, 0), k.pop("pos", BANK), **k)
            def uv(h, la, lo):   # hour index 1 = midnight. 33.4 N: good until 8 AM, one hour at noon, two at 4 PM; nothing at all north of 33.8
                if la > 33.8: return None
                hr = h - 1; return (-22, 22) if hr <= 8 or hr == 12 or hr in (16, 17) else None
            f = dayfile(D, sst=sst(lambda la, lo: None if (lo > -117.99 and la > 33.3) or (lo > -117.30 and la < 33.2) else 64.4), cur2=None, cur6=radar(26, uv), obs=[
                buoy("FAR01", "Far Pier", 34.1, -118.1, wind=[(m, 10, 5, 7) for m in range(0, 1440, 60)]), buoy("LATE1", "Late Pier", 33.45, -118.05, wind=[(6 * 60, 100, 9, 10)], waves=[(6 * 60, 2, 9, 200)])])
            log = [w(6, i="ok"), w(12, i="one"), w(16, i="two"), w(6, i="north", pos=(33.93, -118.52)), w(6, i="bay", pos=BAY), w(6, i="edge", pos=(33.4123, -117.985)), w(8, i="late"), w(6, i="inland", pos=(33.60, -117.75)), w(6, i="beach", pos=(33.008, -117.276)), w(6, i="valley", pos=(33.008, -117.255))]
            ctx, pg = await page(log, {"2026-10-20": f}); got = await book(pg, has(pg, "ok", "sst")); c = {k: v["cond"] for k, v in got.items()}
            check("4_one_hour_of_radar_is_not_enough", "cur" not in c["one"], c["one"]); check("4_two_of_three_hours_are", "cur" in c["two"] and "cur" in c["ok"], c["two"])
            check("4_no_radar_in_a_bay", "cur" not in c["bay"], c["bay"]); check("4_no_radar_where_it_never_reads", "cur" not in c["north"], c["north"])
            check("4_a_cell_of_land_uses_the_water_beside_it", c["edge"].get("sst", {}).get("f") == 64, c["edge"]); check("4_the_beach_gets_the_water_beside_it_but_not_a_place_farther_in", c["beach"].get("sst", {}).get("f") == 64 and "sst" not in c["valley"], [c["beach"], c["valley"]]); check("4_no_water_reading_far_inland", "sst" not in c["inland"], c["inland"])
            check("4_a_station_over_35_nm_away_is_not_used", c["one"].get("wind", {}).get("at") != "Far Pier" and "wind" not in c["one"], c["one"])
            check("4_a_reading_over_an_hour_off_is_not_used", "wind" in c["ok"] and "wind" not in c["late"] and "waves" not in c["late"], c["late"])
            for i, k, want in (("one", "Current", "No radar record that hour"), ("north", "Current", "No radar reading there"), ("bay", "Current", "No radar reading in the bay"), ("late", "Wind", "No record that hour"), ("inland", "Water", "No satellite reading there"), ("two", "Current", None)):
                rows, t = await detail(pg, i)
                check(f"4_the_reason {i}", rows[k] == want if want else rows[k].endswith("shore radar, 4 to 5 PM"), rows); await back(pg)
            check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_clock():   # near midnight, and the two clock changes
            days = [datetime.date(2026, 10, 31), datetime.date(2026, 11, 1), datetime.date(2026, 11, 2), datetime.date(2026, 3, 8)]
            f = {d.isoformat(): dayfile(d, sst=sst(lambda la, lo, d=d: 60 + d.day % 10), cur2=None, cur6=radar(nh_of(d), lambda h, la, lo: (h, 60)), obs=[buoy("46253", "San Pedro South", 33.5, -118.1, waves=[(m, m // 60, 9, 180) for m in range(-60, nh_of(d) * 60 - 60, 60)])]) for d in days}
            log = [entry("last", at(2026, 10, 31, 23, 58), BANK), entry("first", at(2026, 11, 1, 0, 2), BANK), entry("one1", at(2026, 11, 1, 1, 10), BANK), entry("one2", at(2026, 11, 1, 1, 10, 1), BANK), entry("eve", at(2026, 11, 1, 23, 40), BANK), entry("spring", at(2026, 3, 8, 3, 5), BANK), entry("next", at(2026, 11, 2, 5, 0), BANK)]
            ctx, pg = await page(log, f, index(*f, curFrom="2026-01-01")); got = await book(pg, has(pg, "spring", "sst")); c = {k: v["cond"] for k, v in got.items()}
            east = lambda x: round(math.sin(math.radians(x["cur"]["dir"])) * x["cur"]["kn"] / 1.94384 * 100) if "cur" in x else None   # the made-up eastward part is the hour index
            check("each_catch_uses_its_own_pacific_date", [c[k].get("sst", {}).get("f") for k in ("last", "first", "eve", "next", "spring")] == [61, 61, 61, 62, 68], {k: v.get("sst") for k, v in c.items()})
            check("near_midnight_the_right_hours", [round(c[k].get("waves", {}).get("ft", -9)) for k in ("last", "first", "eve")] == [24, 0, 25] or [round(c[k].get("waves", {}).get("ft", -9)) for k in ("last", "first", "eve")] == [24, 0, 24], {k: v.get("waves") for k, v in c.items()})
            check("the_doubled_hour_is_told_apart", [c["one1"].get("waves", {}).get("ft"), c["one2"].get("waves", {}).get("ft")] == [1, 2] and east(c["one2"]) - east(c["one1"]) == 1, [c["one1"], c["one2"]])
            check("the_skipped_hour", c["spring"].get("waves", {}).get("ft") == 2 and east(c["spring"]) == 3, c["spring"])
            check("clock_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_wait():   # 6: about two days after, and what is still to come
            D = datetime.date(2026, 12, 9); d = D.isoformat(); S = sst(lambda la, lo: 60)
            log = [entry("y", at(2026, 12, 10, 15, 0), BANK), entry("w", at(2026, 12, 9, 7, 0), BANK)]
            ctx, pg = await page(log[:1], {}); await book(pg); rows, t = await detail(pg, "y")
            check("6_yesterday_asks_for_nothing", pg.past == [], pg.past); check("6_it_says_when", "may fill in from past records later." in t, t); check("6_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(log[1:], {d: dayfile(D, pend=("cur2", "cur6", "obs"), sst=S)}, index(d, pend=[d])); got = await book(pg, has(pg, "w", "sst")); c = got["w"]["cond"]
            check("6_what_is_there_fills_in", c.get("sst", {}).get("f") == 60 and "cur" not in c, c); rows, t = await detail(pg, "w"); check("6_the_rest_says_it_is_to_come", rows["Current"] == rows["Wind"] == "Not posted yet. It may fill in later.", rows); await back(pg)
            pg.past.clear(); await book(pg); check("6_not_asked_again_the_same_day", pg.past == [], pg.past)
            pg.files[d] = dayfile(D, sst=sst(lambda la, lo: 66), cur2=None, cur6=radar(26, NW), obs=[buoy("46253", "San Pedro South", 33.5, -118.1, wind=[(420, 90, 7, None)], waves=[(420, 2, 9, 180)], temp=[(420, 61.2)])]); await tap(pg, '.hlogfill button')
            await pg.clock.set_system_time(FIX + datetime.timedelta(days=1)); got = await book(pg, has(pg, "w", "cur")); c = got["w"]["cond"]
            check("6_the_next_day_it_does", all(k in c for k in reads) and c["sst"]["f"] == 60, c); check("6_and_says_so", (await T(pg, '.hlogfill')).startswith("Filled in 1 past catch with current, wind and waves. OK"), await T(pg, '.hlogfill'))
            check("6_the_buoy_comes_along", (c.get("buoy") or {}).get("f") == 61.2, c); check("6_nothing_left_to_ask", not (c.get("past") or {}), c.get("past")); await ctx.close()
            # radar still thin for an old catch: looked at again only weekly
            o = oct15(cur6=radar(26, lambda h, la, lo: NW(h, la, lo) if h < 3 else None), pend=("cur6",)); ctx, pg = await page([entry("o", at(2026, 10, 15, 12, 0), BANK)], {"2026-10-15": o}); await book(pg, has(pg, "o", "sst")); pg.past.clear()
            await pg.clock.set_system_time(FIX + datetime.timedelta(days=3)); await book(pg); check("6_an_old_catch_is_not_asked_daily", pg.past == [], pg.past)
            await pg.clock.set_system_time(FIX + datetime.timedelta(days=8)); pg.files["2026-10-15"] = oct15(); got = await book(pg, has(pg, "o", "cur")); check("6_but_weekly", "cur" in got["o"]["cond"], got["o"]["cond"]); await ctx.close()

        async def s_fail():   # 7
            log = [entry("a", at(2026, 10, 15, 7, 10), BANK), entry("b", at(2025, 8, 15, 7, 10), SOUTH)]; good = dict(FILES)
            ctx, pg = await page(log); await ctx.set_offline(True); got = await book(pg); check("7_no_signal_changes_nothing", pg.past == [] and not any(k in e["cond"] for e in got.values() for k in (*reads, "past")), [pg.past, got])
            await ctx.set_offline(False)
            for name, ix, files in (("no_list", 503, good), ("a_damaged_list", {"v": 9}, good), ("a_missing_file", None, {"2026-10-15": 404, "2025-08-15": 500}), ("a_cut_off_file", None, {k: v[:len(v) // 2] for k, v in good.items()}),
                                    ("another_dates_file", None, {"2026-10-15": good["2025-08-15"], "2025-08-15": good["2026-10-15"]}), ("a_web_page_instead", None, {k: b"<html>hello" for k in good}), ("damaged_numbers", None, {"2026-10-15": oct15(sst={**WARM, "f10": WARM["f10"][:400]}, cur6={**radar(26, NW), "u": "AAAA"}, obs=[["x"]]), "2025-08-15": 404})):
                pg.ix = index(*good) if ix is None else ix; pg.files = files; got = await book(pg, ms=900); t = await T(pg, '.hlogfill')
                check(f"7_{name}_changes_nothing", not any(k in e["cond"] for e in got.values() for k in (*reads, "past")) and t == '' and "Fri, Aug 15, 2025" in await T(pg, '#hlogList') + '' or not any(k in e["cond"] for e in got.values() for k in (*reads, "past")) and t == '', [got, t])
            pg.ix, pg.files = index(*good), good; got = await book(pg, has(pg, "b", "sst")); check("7_the_next_visit_fills_them", all("sst" in e["cond"] for e in got.values()), got); check("7_no_errors", not pg.errs, pg.errs); await ctx.close()
            pg = None; ctx, pg = await page([entry("g", at(2026, 10, 16, 7, 0), BANK)], {}, index("2026-10-15", "2026-10-17")); got = await book(pg); check("7_a_date_not_made_yet_is_left_for_later", "past" not in got["g"]["cond"] and pg.past == ["index.json"], [got, pg.past]); await ctx.close()

        async def s_race():   # 8
            hold = asyncio.Event(); log = [entry(i, at(2026, 10, 15, 7, 10), BANK) for i in ("gone", "moved", "stays")]; ctx, pg = await page(log, hold=hold); await book(pg, ms=300)
            await edit(pg, "gone"); await pg.click('#lfDelete')
            await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click()
            await pg.wait_for_selector('#toast:not([hidden]) .undo')
            await move(pg, "moved", "32.6123 -117.4256"); hold.set()
            for _ in range(40):
                await pg.wait_for_timeout(100)
                if await has(pg, "stays", "sst")(): break
            await pg.wait_for_timeout(500); got = await logs(pg)
            check("8_deleted_meanwhile_stays_deleted", "gone" not in got, list(got)); check("8_moved_meanwhile_gets_nothing_for_the_old_place", not any(k in got["moved"]["cond"] for k in reads) and "past" not in got["moved"]["cond"], got["moved"]); check("8_the_others_fill", "sst" in got["stays"]["cond"])
            got = await book(pg, has(pg, "moved", "sst")); check("8_the_next_visit_fills_the_new_place", got["moved"]["cond"].get("sst", {}).get("f") == 68, got["moved"]); check("8_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_move():   # 5: a changed place or time
            ctx, pg = await page([entry("f", at(2026, 10, 15, 7, 10), BANK), entry("l", at(2026, 10, 15, 7, 10), BANK, cond=dict(LIVE)), entry("n", at(2026, 10, 15, 7, 10), BANK)]); await book(pg, has(pg, "f", "sst"))
            e = await move(pg, "f", "32.6123 -117.4256"); check("5_a_moved_catch_drops_what_was_filled_for_the_old_place", not any(k in e["cond"] for k in (*reads, "was", "past")), e["cond"])
            e = await move(pg, "l", "32.6123 -117.4256"); check("5_the_first_readings_are_set_aside", e["cond"].get("was", {}).get("sst", {}).get("f") == 50.5 and "sst" not in e["cond"], e["cond"])
            e = await move(pg, "n", "33.4130 -118.0460"); check("5_even_a_nudge_works_them_out_again", not any(k in e["cond"] for k in (*reads, "was", "past")) and not e["cond"].get("live"), e["cond"])
            got = await book(pg, has(pg, "l", "sst")); check("5_both_fill_for_the_new_place", [got[i]["cond"].get("sst", {}).get("f") for i in "fl"] == [68, 68], got); check("5_the_first_ones_are_still_kept", got["l"]["cond"].get("was", {}).get("sst", {}).get("f") == 50.5, got["l"]["cond"])
            rows, t = await detail(pg, "l"); check("5_and_not_shown_as_its_own", rows["Water"].startswith("About 68°F") and "50.5" not in t, t); await back(pg)
            await edit(pg, "f"); await pg.fill('#lfTime', '2025-08-15T07:10'); await pg.dispatch_event('#lfTime', 'change'); await pg.wait_for_timeout(400); await pg.click('#lfSave'); await pg.wait_for_timeout(1500)
            got = await book(pg, has(pg, "f", "sst")); check("5_a_changed_date_fills_for_that_date", got["f"]["cond"].get("waves", {}).get("ft") == 4.3 and "cur" not in got["f"]["cond"], got["f"]); check("5_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_count():   # 9, 10
            days = [datetime.date(2026, 10, d) for d in (13, 14, 15)]; f = {d.isoformat(): dayfile(d, sst=WARM, cur2=None, cur6=radar(26, NW), obs=[]) for d in days}
            log = [entry(f"c{d.day}", at(2026, 10, d.day, 7, 0), BANK, count=2) for d in days] + [entry("live", at(2026, 10, 16, 7, 0), BANK, cond={k: LIVE[k] for k in ("live", "sst", "cur", "wind", "waves")} | {"spot": {"n": "Gull Rock", "nm": .2}}, count=1)]
            ctx, pg = await page(log, f); await book(pg, has(pg, "c13", "sst")); await tap(pg, '.hlogtabs [data-lt=patterns]'); await pg.wait_for_timeout(400); w = await T(pg, '[data-pc=water]'); u = await T(pg, '[data-pc=current]')
            check("9_patterns_count_them", "6 of your 7 yellowtail came in 69°F and warmer water" in w and "6 of your 7 yellowtail came on an uphill current" in u, [w, u]); check("9_and_say_how_many", "6 of them use a reading filled in later" in w and "6 of them use a reading filled in later" in u, [w, u]); await shot(pg, "patterns")
            await tap(pg, '.hlogtabs [data-lt=catches]'); await pg.wait_for_timeout(200); await tap(pg, '#hlogFilt'); await pg.wait_for_timeout(200); await pg.evaluate("[...document.querySelectorAll('#hlogPanel button')].find(b => /69°F and up/.test(b.textContent)).click()"); await pg.wait_for_timeout(250)
            check("9_filters_find_them", "3 catches" in await T(pg, '#hlogCount'), await T(pg, '#hlogCount'))
            await tap(pg, '#hlogBackup'); await pg.wait_for_timeout(300)
            async with pg.expect_download(timeout=5000) as dl: await tap(pg, '#hlogIO [data-io=backup]')
            body = open(await (await dl.value).path()).read(); before = await logs(pg)
            await tap(pg, '#hlogIO [data-io=csv]'); await pg.wait_for_timeout(200)
            async with pg.expect_download(timeout=5000) as dl: await tap(pg, '#hlogIO [data-io=csv]')
            rows = [x.split(',') for x in open(await (await dl.value).path()).read().strip().split('\n')]; h = rows[0]; col = lambda k: [r[h.index(k)] for r in rows[1:]]
            check("10_the_spreadsheet_has_them_and_says_which", col("water_f") == ["71", "71", "71", "50.5"] and col("filled_in_later") == ["water current"] * 3 + [""], [h[-1], rows[1:]]); check("9_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(files={}); await pg.evaluate("t => sfcT.imp.restore(t)", body); await pg.wait_for_timeout(1500); got = await logs(pg)
            check("10_a_backup_brings_them_back_with_their_marks", all(bare(got[i]["cond"].get(k)) == bare(before[i]["cond"].get(k)) for i in before for k in (*reads, "filled", "past")) and len(got) == 4, [len(got), [(i, k, got[i]["cond"].get(k), before[i]["cond"].get(k)) for i in before if i in got for k in (*reads, "filled", "past") if got[i]["cond"].get(k) != before[i]["cond"].get(k)]])
            await book(pg); check("10_and_they_are_not_asked_for_again", pg.past == [], pg.past); await ctx.close()

        async def s_form():   # 11
            ctx, pg = await page([entry("a", at(2026, 10, 15, 7, 10), BANK)]); await edit(pg, "a"); note = lambda: T(pg, '#lfCond')
            async def when(v): await pg.fill('#lfTime', v); await pg.dispatch_event('#lfTime', 'change'); await pg.wait_for_timeout(700); return await note()
            t = await when('2026-10-14T07:10'); check("11_an_old_catch", "Too long ago to read live. Water temperature, current, waves and wind may fill in from past records the next time you open the Log book with signal." in t, t); await pg.evaluate("document.querySelector('#lfCond').scrollIntoView({ block: 'end' })"); await shot(pg, "form")
            t = await when('2026-12-10T15:00'); check("11_yesterday", "Too long ago to read live. Water temperature, current, waves and wind may fill in from past records later." in t, t)
            t = await when('2020-06-14T07:10'); check("11_before_the_records", "Too long ago to read live, and before the past records begin (January 2022)." in t and "fill in" not in t, t); await tap(pg, '#lfClose'); await ctx.close()
            ctx, pg = await page([entry("np", at(2026, 10, 15, 7, 10), None)]); await book(pg); rows, t = await detail(pg, "np"); check("11_no_position_says_it_can_still_fill", "Set the place to add its water, wind, tide and depth." in t and "6 hours" not in t, t); await ctx.close()

        async def s_off():   # 13
            fill = {"live": False, "sst": {"f": 71, "day": "2026-10-15", "src": "mur"}, "filled": {"sst": {"day": "2026-10-15"}}}
            ctx, pg = await page([entry("a", at(2026, 10, 15, 7, 10), BANK), entry("k", at(2026, 10, 14, 7, 10), BANK, cond=fill)], off=True); got = await book(pg, ms=900)
            check("13_off_asks_for_nothing_and_fills_nothing", pg.past == [] and not any(k in got["a"]["cond"] for k in reads), [pg.past, got["a"]]); check("13_what_was_filled_stays", got["k"]["cond"]["sst"]["f"] == 71)
            rows, t = await detail(pg, "k"); check("13_and_is_still_marked", rows["Water"].startswith("About 71°F, chart of Oct 15 Filled in later · NASA’s satellite map for Oct 15"), rows); await back(pg); rows, t = await detail(pg, "a"); check("13_and_nothing_is_promised", "fill in" not in t and "only saved for catches logged within 6 hours" in t, t)
            check("13_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_many():   # a long log: a few dates at a time, newest first
            days = [datetime.date(2026, 10, 15) - datetime.timedelta(days=k) for k in range(55)]; f = {d.isoformat(): dayfile(d, sst=WARM, obs=[]) for d in days[:1]}; body = f[days[0].isoformat()]
            def mk(d): x = json.loads(gzip.decompress(body)); x.update(day=d.isoformat(), t0=t0_of(d), nh=nh_of(d)); return gzip.compress(json.dumps(x).encode())
            ctx, pg = await page([entry(f"d{k:02d}", at(d.year, d.month, d.day, 7, 0), BANK) for k, d in enumerate(days)], {d.isoformat(): mk(d) for d in days}); got = await book(pg, has(pg, "d39", "sst"), 1500); n = [i for i in sorted(got) if "sst" in got[i]["cond"]]
            check("1_forty_dates_a_visit_newest_first", n == [f"d{k:02d}" for k in range(40)], [len(n), n[:2], n[-2:]]); got = await book(pg, has(pg, "d54", "sst"), 900); check("1_the_rest_the_next_visit", all("sst" in e["cond"] for e in got.values())); t = await T(pg, '.hlogfill'); check("1_the_line_adds_them_up", t.startswith("Filled in 55 past catches with water temperature."), t); await ctx.close()

        async def s_looks():
            for vp, look, red in (((320, 568), 'day', False), ((390, 844), 'night', False), ((390, 844), 'sun', False), ((390, 844), 'night', True)):
                name = f"{vp[0]} {look}{' red' if red else ''}"; ctx, pg = await page([entry("a", at(2026, 10, 15, 7, 10), BANK), entry("b", at(2025, 8, 15, 7, 10), SOUTH, species="Bluefin tuna")], vp=vp, look=look, red=red); await book(pg, has(pg, "b", "sst"))
                o = await pg.evaluate(OVER); check(f"looks_the_list_fits {name}", not o and await T(pg, '.hlogfill') != '', o); await shot(pg, f"look-{name}-list".replace(' ', '-')); await detail(pg, "a"); await pg.evaluate("document.querySelector('.hldtitle').scrollIntoView()"); o = await pg.evaluate(OVER); check(f"looks_the_page_fits {name}", not o, o); await shot(pg, f"look-{name}-detail".replace(' ', '-'))
                s = await pg.evaluate("(() => { const lum = c => c.match(/[\\d.]+/g).slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((a, v, i) => a + v * [.2126, .7152, .0722][i], 0); const e = document.querySelector('.hlpast'); if (!e) return [0, 0]; let b = e, c; do { c = getComputedStyle(b).backgroundColor; b = b.parentElement; } while (b && /, 0\\)|transparent/.test(c)); const x = lum(getComputedStyle(e).color), y = lum(c); return [(Math.max(x, y) + .05) / (Math.min(x, y) + .05), parseFloat(getComputedStyle(e).fontSize)]; })()")
                check(f"looks_the_small_line_reads {name}", s[0] >= 4.5 and s[1] >= 13, s)
                if vp[0] == 320:   # each machine has its own system font: this is a wide one
                    cut = "[...document.querySelectorAll('#hlog *')].filter(e => e.offsetParent && e.textContent.trim() && getComputedStyle(e).overflow !== 'visible' && !/auto|scroll/.test(getComputedStyle(e).overflow) && (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)).map(e => (e.className || e.tagName) + ': ' + e.textContent.trim().slice(0, 40))"
                    await pg.add_style_tag(content="body, button, input, select, textarea { font-family: 'DejaVu Sans' !important }"); await pg.wait_for_timeout(300); o = [await pg.evaluate(OVER), await pg.evaluate(cut)]; check("looks_the_page_fits_in_a_wide_system_font", o == [[], []], o); await shot(pg, "look-320-wide-detail")
                    await back(pg); o = [await pg.evaluate(OVER), await pg.evaluate(cut)]; check("looks_the_list_fits_in_a_wide_system_font", o == [[], []], o); await shot(pg, "look-320-wide-list")
                await ctx.close()

        # ---- the fresh review of Dec 23 (numbers: its findings) ----
        async def s_rev1():
            mine = {"live": True, "buoy": {"f": 64.4, "at": "Live Buoy", "nm": 3}, **{k: LIVE[k] for k in ("cur", "wind", "waves")}}
            thin = oct15(cur6=radar(26, lambda h, la, lo: NW(h, la, lo) if h < 3 else None), obs=[buoy("46253", "San Pedro South", 33.576, -118.181, waves=[(56, 3.4, 15, 180)])], pend=("cur6", "obs"))
            ctx, pg = await page([entry("b", at(2025, 8, 15, 7, 10), SOUTH, cond=mine), entry("t", at(2026, 10, 15, 12, 0), BANK)], {"2026-10-15": thin, "2025-08-15": aug15()}); got = await book(pg, has(pg, "b", "sst")); c = got["b"]["cond"]
            check("r1_a_saved_buoy_reading_is_never_replaced", c.get("buoy") == mine["buoy"] and "buoy" not in c["filled"] and c["sst"]["f"] == 68, c); t = await T(pg, '.hlogfill'); check("r2_what_may_still_come_is_not_called_missing", "no" not in t.replace("now", "").split("OK")[0].lower().split(), t)
            rows, t = await detail(pg, "b"); check("r1_and_still_shows", rows["Water"] == "About 68°F Filled in later · NASA’s satellite map for Aug 15. Live Buoy, 3 nm away: 64.4°F", rows); await back(pg)
            rows, t = await detail(pg, "t"); check("r2_the_rows_say_more_may_come", rows["Current"] == rows["Wind"] == rows["Waves"] == "No record yet. It may fill in later.", rows); check("r1_2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_rev3():
            async def when(i, v): await edit(pg, i); await pg.fill('#lfTime', v); await pg.dispatch_event('#lfTime', 'change'); await pg.wait_for_timeout(500); t = await T(pg, '#lfCond'); await pg.click('#lfSave'); await pg.wait_for_timeout(900); return (await logs(pg))[i]["cond"], t
            ctx, pg = await page([entry("l", at(2026, 10, 15, 7, 10), BANK, cond=dict(LIVE)), entry("old", at(2026, 10, 15, 7, 10), BANK, cond=dict(LIVE)), entry("np", at(2026, 10, 15, 7, 10), None), entry("n", at(2026, 10, 15, 7, 10), BANK, cond=None)])
            c, t = await when("l", '2026-10-15T08:40'); check("r6_a_catch_moved_in_time_says_it_will_fill", "First readings" in t and "fill in from past records" in t, t); got = await book(pg, has(pg, "l", "sst")); check("r3_filled_for_the_new_time", got["l"]["cond"]["sst"]["f"] == 71, got["l"]["cond"])
            c, t = await when("l", '2026-10-15T07:45'); check("r3_set_most_of_the_way_back_its_own_first_readings_return", c.get("sst", {}).get("f") == 50.5 and "was" not in c and "sst" not in (c.get("filled") or {}), c)
            c, t = await when("old", '2025-08-15T07:10'); check("r10_the_first_readings_say_their_year", "Thu, Oct 15, 2026" in t or "Oct 15, 2026" in t, t)
            c, t = await when("np", '2026-10-14T07:10'); check("r6_without_a_place_the_form_promises_nothing", "fill in from past records" not in t, t)
            await edit(pg, "n"); await pg.fill('#lfNotes', 'a note'); await pg.click('#lfSave'); await pg.wait_for_timeout(700); t = await T(pg, '#toast'); check("r9_saving_says_about", "about 71°F" in t and "71.0" not in t, t)
            check("r3_6_9_10_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_rev4():   # 4, 5: readings from across land
            D = datetime.date(2026, 10, 20); f = dayfile(D, sst=sst(lambda la, lo: 55 if lo <= -117.139 else 80), cur2=radar(26, NW, 2), cur6=radar(26, NW), obs=[]); six = lambda i, *p_: entry(i, at(2026, 10, 20, 6, 0), p_)
            ctx, pg = await page([six("cays", 32.625, -117.130), six("newport", 33.607, -117.905), six("sea", 32.60, -117.20)], {"2026-10-20": f}); got = await book(pg, has(pg, "sea", "sst")); c = {k: v["cond"] for k, v in got.items()}
            check("r4_a_bay_never_gets_the_ocean_side", c["cays"].get("sst", {}).get("f") in (None, 80), c["cays"]); check("r5_a_harbor_never_gets_the_open_oceans_current", "cur" not in c["newport"], c["newport"]); check("r4_5_open_water_still_fills", c["sea"]["sst"]["f"] == 55 and "cur" in c["sea"], c["sea"])
            rows, t = await detail(pg, "newport"); check("r5_and_says_so", rows["Current"] == "No radar reading there", rows); await ctx.close()

        async def s_rev7():   # 6b, 6c, 7
            days = [datetime.date(2026, 10, d) for d in (12, 13, 14)]; ctx, pg = await page([entry(f"x{d.day}", at(2026, 10, d.day, 7, 0), BANK) for d in days] + [entry("b", at(2025, 8, 15, 7, 10), SOUTH)], {**{d.isoformat(): 404 for d in days}, "2025-08-15": aug15()})
            await book(pg, ms=900); got = await book(pg, has(pg, "b", "sst"), 300); check("r7_files_that_fail_never_hold_up_the_others", "sst" in got["b"]["cond"], [got["b"]["cond"], pg.past])
            pg.files.update({d.isoformat(): (lambda x: gzip.compress(json.dumps({**x, "day": d.isoformat(), "t0": t0_of(d), "nh": nh_of(d)}).encode()))(json.loads(gzip.decompress(oct15()))) for d in days}); got = await book(pg, has(pg, "x12", "sst")); check("r7_and_fill_once_they_can", all("sst" in e["cond"] for e in got.values()), got); await ctx.close()
            wait = {"live": False, "past": {"cur": "wait", "wind": "wait", "waves": "wait", "sst": "far", "look": "2026-12-10"}}
            ctx, pg = await page([entry("w", at(2026, 12, 9, 7, 0), BANK, cond=wait)], off=True); await book(pg); rows, t = await detail(pg, "w"); check("r6_off_promises_nothing", rows["Current"] == "Not saved" and "fill" not in t, [rows, t]); await ctx.close()
            ctx, pg = await page([entry("a", at(2026, 10, 15, 7, 10), BANK)]); await pg.evaluate("delete window.DecompressionStream"); await book(pg); rows, t = await detail(pg, "a"); check("r6_an_older_phone_promises_nothing", pg.past == [] and "fill in" not in t and "within 6 hours" in t, [pg.past, t]); await ctx.close()

        async def s_worker():   # the service worker never answers for, or keeps, a past-day file (run on its own: the pages here load without it)
            js = await asyncio.to_thread(lambda: urllib.request.urlopen(BASE + "sw.js", timeout=20).read().decode())
            run_ = "const on = {}, any = new Proxy(function () {}, { get: (t, k) => k === 'then' ? undefined : any, apply: () => any }); globalThis.self = { addEventListener: (k, f) => on[k] = f, location: new URL('https://x.test/app/sw.js'), registration: { scope: 'https://x.test/app/' }, clients: any, skipWaiting() {} }; globalThis.location = self.location; globalThis.caches = { open: () => new Promise(() => {}), match: () => new Promise(() => {}), keys: () => new Promise(() => {}) }; globalThis.fetch = () => new Promise(() => {});" \
                "new Function(require('fs').readFileSync(0, 'utf8'))(); const asked = u => { let n = 0; on.fetch({ request: new Request('https://x.test/app/' + u), respondWith() { n++; }, waitUntil() {} }); return n; }; console.log(JSON.stringify(['data/past/index.json', 'data/past/2026/2026-10-15.json.gz', 'data/app.json', 'app.js'].map(asked))); process.exit(0)"
            q = await asyncio.create_subprocess_exec("node", "-e", run_, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE); o, er = await q.communicate(js.encode())
            check("c1_the_service_worker_leaves_past_days_alone_and_still_serves_the_rest", o.decode().strip() == "[0,0,1,1]", [o.decode()[:200], er.decode()[:400]])
        async def s_again():   # the short second review of Dec 23 (numbers: its findings)
            async def when(i, v): await edit(pg, i); await pg.fill('#lfTime', v); await pg.dispatch_event('#lfTime', 'change'); await pg.wait_for_timeout(500); await pg.click('#lfSave'); await pg.wait_for_timeout(900)
            D = datetime.date(2026, 10, 20); six = lambda i, *p_, h=6: entry(i, at(2026, 10, 20, h, 0), p_)
            f = dayfile(D, sst=sst(lambda la, lo: None if 32.75 < la < 32.81 and lo > -117.26 else 55 if lo <= (-117.139 if la < 32.66 else -117.236) else 80), cur2=None, cur6=radar(26, lambda h, la, lo: None if 11 <= h <= 15 else (-22, 22)), obs=[], pend=("cur2", "sst"))
            ctx, pg = await page([six("strand", 32.6301, -117.1360), six("strand2", 32.6258, -117.1333), six("loma", 32.7001, -117.2391), six("cays", 32.625, -117.130), six("pier", 33.6553, -118.0030), six("mission", 32.7752, -117.2252), six("ib", 32.57, -117.16, h=12)], {"2026-10-20": f}); got = await book(pg, has(pg, "cays", "sst")); c = {k: v["cond"] for k, v in got.items()}
            check("a1_the_bays_docks_and_beaches_get_the_bay", all(c[k].get("sst", {}).get("f") in (None, 80) for k in ("strand", "strand2", "loma", "cays")) and c["cays"]["sst"]["f"] == 80, {k: c[k].get("sst") for k in c}); check("a1_the_ocean_pier_gets_the_ocean", c["pier"].get("sst", {}).get("f") == 55, c["pier"])
            rows, t = await detail(pg, "pier"); check("a2_a_pier_is_not_promised_a_current", rows["Current"] == "No radar reading there", rows); await back(pg); rows, t = await detail(pg, "mission"); check("a2_nor_mission_bay_a_temperature", rows["Water"] == "No satellite reading there" and rows["Current"] == "No radar reading in the bay", rows)
            check("a2_and_neither_is_asked_for_again", "look" not in (c["pier"].get("past") or {}) and "look" not in c["mission"]["past"], [c["pier"], c["mission"]]); await ctx.close()
            f2 = dayfile(D, sst=WARM, cur2=None, cur6=radar(26, lambda h, la, lo: None if 11 <= h <= 15 else (-22, 22)), obs=[]); ctx, pg = await page([six("ib", 31.0425, -118.0425, h=12)], {"2026-10-20": f2}); await book(pg, has(pg, "ib", "sst")); rows, t = await detail(pg, "ib"); check("a6_hours_without_radar_are_not_blamed_on_the_place", rows["Current"] == "No radar record that hour", rows); await ctx.close()
            ctx, pg = await page([entry("y", at(2026, 10, 15, 7, 10), BANK, cond=dict(LIVE))]); await when("y", '2025-08-15T07:10'); await edit(pg, "y"); await pg.wait_for_timeout(300); t = await T(pg, '#lfCond'); check("a4_the_reopened_form_says_the_year", "Oct 15, 2026" in t, t); await ctx.close()
            fill = {"live": False, "sst": {"f": 71, "day": "2026-10-15", "src": "mur"}, "filled": {"sst": {"day": "2026-10-15"}}}; ctx, pg = await page([entry("k", at(2026, 10, 15, 7, 10), BANK, cond=fill), entry("far", at(2026, 10, 15, 7, 10), BANK, cond=fill)], off=True)
            e = await move(pg, "k", "33.4124 -118.0457"); check("a5_switched_off_a_nudge_keeps_what_was_filled", e["cond"].get("sst", {}).get("f") == 71 and isinstance(e["cond"]["filled"]["sst"], dict) and not e["cond"]["live"], e["cond"])
            e = await move(pg, "far", "32.6123 -117.4256"); check("a5_and_a_real_move_drops_it", "sst" not in e["cond"] and "was" not in e["cond"], e["cond"]); await ctx.close()

        async def s_third():   # the third review, of the second one's fixes (Dec 23)
            D = datetime.date(2026, 10, 20); six = lambda i, *p_: entry(i, at(2026, 10, 20, 6, 0), p_); PIER = (33.6553, -118.0030)
            dry = sst(lambda la, lo: None if 32.75 < la < 32.81 and -117.253 < lo < -117.19 else 70.8 if la > 33 else 68.2)   # (the real map has nothing inside Mission Bay)
            f = dayfile(D, sst=dry, cur2=None, cur6=None, obs=[]); ctx, pg = await page([six("harbor", 33.718, -118.062), six("lagoon", 33.144, -117.330), six("sand", 32.7750, -117.2530), six("pier", *PIER)], {"2026-10-20": f}); got = await book(pg, has(pg, "sand", "sst"))
            check("b1_a_harbor_or_lagoon_the_map_does_not_draw_never_gets_the_ocean", all("sst" not in got[k]["cond"] and got[k]["cond"]["past"]["sst"] == "here" for k in ("harbor", "lagoon")), got)
            check("b2_the_mission_beach_sand_gets_the_ocean", got["sand"]["cond"].get("sst", {}).get("f") == 68 and got["pier"]["cond"].get("sst", {}).get("f") == 71, got); await ctx.close()
            far = lambda la, lo: 55 if math.hypot((la - PIER[0]) * 60, (lo - PIER[1]) * 60 * math.cos(math.radians(la))) > 1.85 else None
            ctx, pg = await page([six("pier", *PIER), six("bank", *BANK)], {"2026-10-20": dayfile(D, sst=sst(far), cur2=None, cur6=None, obs=[])}); got = await book(pg, has(pg, "bank", "sst"))
            check("b3_nothing_from_more_than_1_8_nm_off_the_shore", "sst" not in got["pier"]["cond"], got["pier"]); await ctx.close()
            f = dayfile(D, cur2=None, cur6=None, obs=[], pend=("sst",)); ctx, pg = await page([six("mission", *BAY), six("inland", 33.06, -117.10), six("bank", *BANK)], {"2026-10-20": f}, ix=index("2026-10-20", pend=["2026-10-20"])); got = await book(pg, has(pg, "bank", "past"))
            check("b4_no_promise_where_the_map_never_reads", all(got[k]["cond"]["past"]["sst"] == "here" and "look" not in got[k]["cond"]["past"] for k in ("mission", "inland")), got); check("b4_open_water_still_waits_for_the_map", got["bank"]["cond"]["past"]["sst"] == "wait" and "look" in got["bank"]["cond"]["past"], got["bank"]); await ctx.close()
            # an iPhone writes "Oct 15, 2026 at 7:10 AM"
            ctx, pg = await page([entry("y", at(2026, 10, 15, 7, 10), BANK, cond=dict(LIVE))], init="{ const F = Intl.DateTimeFormat.prototype, g = Object.getOwnPropertyDescriptor(F, 'format').get; Object.defineProperty(F, 'format', { configurable: true, get() { const f = g.call(this), o = this.resolvedOptions(); return o.weekday && o.hour ? d => f(d).replace(/, (?=[^,]*$)/, ' at ') : f; } }); }")
            await edit(pg, "y"); await pg.fill('#lfTime', '2025-08-15T07:10'); await pg.dispatch_event('#lfTime', 'change'); await pg.wait_for_timeout(500); await pg.click('#lfSave'); await pg.wait_for_timeout(900); await edit(pg, "y"); await pg.wait_for_timeout(300); t = await T(pg, '#lfCond')
            check("b5_the_year_reads_right_on_an_iphone", re.search(r"Oct 15, 2026 at 7:10\sAM", t), t); await ctx.close()
            mine = {"live": False, "sst": {"f": 71, "day": "2026-10-15", "src": "mur"}, "filled": {"sst": {"day": "2026-10-15"}}, "was": {"lat": BANK[0], "lon": BANK[1], "t": iso(at(2026, 10, 15, 7, 10)), "nm": .3, "sst": dict(LIVE["sst"]), "wind": dict(LIVE["wind"])}}
            ctx, pg = await page([entry("k", at(2026, 10, 15, 7, 10), (33.4173, -118.0456), cond=mine)], off=True); e = await move(pg, "k", "33.4150 -118.0456")
            check("b6_switched_off_and_moved_back_its_own_readings_return", e["cond"].get("sst", {}).get("f") == 50.5 and e["cond"].get("wind", {}).get("kn") == 33 and "was" not in e["cond"] and "sst" not in (e["cond"].get("filled") or {}), e["cond"]); await ctx.close()

        async def run(f):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran_to_its_end", False, str(e)[:500])
        only = os.environ.get("SFC_ONLY", "").split()
        for group in ((s_fill, s_rules, s_clock), (s_wait, s_fail, s_race), (s_move, s_count, s_form), (s_off, s_many, s_looks), (s_rev1, s_rev3), (s_rev4, s_rev7), (s_again, s_third, s_worker)):
            await asyncio.gather(*(run(f) for f in group if not only or f.__name__ in only))
        await b.close()
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)

asyncio.run(main())
