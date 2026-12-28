"""Patterns counted in days, and the No bites today button (requirement: the spec's "Patterns from your own catches: the requirement (Dec 25)"; Kyle, Dec 25, 2026,
"as pictured"). The rules: a day counts once per fish, whatever was caught on it; under 10 days nothing is pointed out; from 10 days a condition is pointed out only
when at least 3 days in 4 share it; time of day, season, depth and bait are plain counts; from 10 no-bite days water, current and moon are compared, and "different"
means at least 5 days in 10 more common with the fish than without. CFG.pages.logDays switches it all off (then it's the screen from v0.36.0: tools/test_logbook2.py).
Every catch, place and day here is invented. No request may hold a catch, and nothing may leave the phone.
    python3 tools/run_gate.py --only test_catch_patterns.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_catch_patterns.py [address] [part ...])"""
import asyncio, base64, datetime, importlib.util, json, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
PARTS = sys.argv[2:]
OUT = os.environ.get('PATTERNS_SHOTS', '/tmp/patterns-shots'); os.makedirs(OUT, exist_ok=True)
UTC, LA = datetime.timezone.utc, datetime.timezone(datetime.timedelta(hours=-8))   # (Pacific standard time: every invented day here is in winter time or says its own UTC time)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment (12:15 PM in San Diego)
HERE = (32.80, -117.32)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:1100] if info is not None else ''}", flush=True)
def same(name, got, want): check(name, got == want, {"got": got, "want": want})
# the checks every Log book view gets (contrast, sizes, names, Night vision's red), as tools/test_logbook2.py has them
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_logbook2.py')).read()
_ns = {}; exec("\n".join(re.findall(r'^(?:CONTRAST|TARGETS|NAMES|OVERFLOW|NVCOLORS|NVPIX|EMOJI) = .*?(?=^\S)', _src, re.M | re.S)), _ns)
BANNED = [r"no[- ]?go\b", r"go for it", r"\bsafe\b", r"\bAI\b", r"undefined", r"NaN", r"\bnull\b", r"\[object", r"%", r"\bscore\b", r"\bbest\b"]
def banned(t): return [w for w in BANNED if re.search(w, t, 0 if w == r"\bAI\b" else re.I)]

# ---------- invented days ----------
MOON = {'new': ("New moon", 4), 'cres': ("Waxing crescent", 30), 'half': ("First quarter", 52), 'gib': ("Waxing gibbous", 80), 'full': ("Full moon", 98)}
A, B, C = 64.5, 67.5, 70.0   # three water groups: 63 to 66, 66 to 69, 69 and up
N = [0]
def e(day, sp='Yellowtail', n=1, f=A, cur='Uphill', tide='in', moon=None, h=(8, 0), dep=45, bait='Surface iron', size=None, nb=None, obs=False, seen=None, pos=HERE, filled=None, cid=None):
    """One entry. day: days back from Dec 6 (or a date); nb: a no-bite report and what they were after; obs: an old "No fish, just conditions" report."""
    N[0] += 1; i = N[0]
    d = day if isinstance(day, datetime.date) else datetime.date(2026, 12, 6) - datetime.timedelta(days=day); w = datetime.datetime(d.year, d.month, d.day, *h, tzinfo=LA)
    moon = moon or list(MOON)[i % 5]
    c = {"live": True, "spot": {"n": "Made-up Reef", "nm": .2}, "sun": {"phase": "day", "txt": "2h 00m after sunrise"}, "moon": {"name": MOON[moon][0], "lit": MOON[moon][1]}}
    if dep: c["depthFt"] = dep
    if f: c["sst"] = {"f": f}
    if cur: c["cur"] = {"kn": .5, "dir": 320 if cur == 'Uphill' else 140, "word": cur, "comp": "NW" if cur == 'Uphill' else 'SE'}
    if tide: c["tide"] = {"rising": tide != 'out', "since": "high" if tide == 'out' else "low", "sinceMin": 12 if tide == 'slack' else 120, "ft": 2.2, "swing": 3.8, "station": "La Jolla"}
    if filled: c["filled"] = {k: {"src": "mur" if k == "sst" else "radar"} for k in filled}
    x = {"id": cid or f"m{i:03d}", "v": 1, "t": w.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "lat": pos[0] if pos else None, "lon": pos[1] if pos else None, "src": "gps" if pos else "none", "species": sp, "count": n, "kept": "kept",
         "size": {"v": size, "u": "lb"} if size else None, "bait": bait, "method": "Drift", "notes": "", "photo": None, "cond": c}
    if nb or obs: x.update(species="Conditions only", count=0, kept=None, size=None, bait="", obs=True)
    if nb: x["after"] = nb
    if seen: x["seen"] = seen
    return x
def days(k, start=0, step=1, **kw): return [e(start + i * step, **kw) for i in range(k)]
MOONS, TIDES = ['new', 'cres', 'half', 'gib', 'full'], ['in', 'out', 'slack']
def spread(es):   # moon and tide shared out evenly, so neither stands out
    for i, x in enumerate(es):
        m = MOON[MOONS[i % 5]]; x["cond"]["moon"] = {"name": m[0], "lit": m[1]}
        t = TIDES[i % 3]; x["cond"]["tide"] = {"rising": t != 'out', "since": "high" if t == 'out' else "low", "sinceMin": 12 if t == 'slack' else 120, "ft": 2.2, "swing": 3.8, "station": "La Jolla"}
    return es

GEO = """(() => { const w = []; const at = (a, b) => ({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() });
  window.__geo = { go: (a, b) => { for (const f of w.splice(0)) f(at(a, b)); } };
  const g = { getCurrentPosition: ok => w.push(ok), watchPosition: () => 1, clearWatch: () => {} }; Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g }); })();"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => { o.result.close(); r(q.result); }; q.onerror = () => r([]); }; })"
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
CARDS = "Object.fromEntries([...document.querySelectorAll('#hlogPat [data-pc]')].filter(c => c.checkVisibility()).map(c => [c.dataset.pc, c.innerText.replace(/\\s+/g, ' ').trim()]))"
# a card's bars: [the words above them, the label, "x of n", drawn as the one that stands out]
BARS = """k => { const out = []; let h = ''; for (const x of document.querySelectorAll(`#hlogPat [data-pc="${k}"] .hlphead, #hlogPat [data-pc="${k}"] .hlpr`)) {
  if (x.classList.contains('hlphead')) h = x.innerText.trim(); else out.push([h, x.querySelector('.hlprl').innerText.trim(), x.querySelector('b').innerText.trim(), x.classList.contains('top')]); } return out; }"""
OFF = (r"(pages:\s*\{[^}]*?logDays:\s*)(?:true|!0)", r"\1false")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(log=None, vp=(390, 844), look='day', nv=False, patch=None, hide=False, extra="", pat=True):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', accept_downloads=True)
            state = json.dumps({"screen": look, "nightRed": nv, "port": 2, "hide": hide})
            await ctx.add_init_script(GEO + f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({state})); localStorage.setItem('sfc.ver', '\"0.36.46\"');"
                f" localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(FIX.timestamp() * 1000)}'); }} }} catch (e) {{}}" + extra)
            pg = await ctx.new_page(); patient.limit(pg, 4000); pg.errs, pg.sent = [], []
            pg.on('pageerror', lambda x: pg.errs.append(str(x)[:300])); pg.on('request', lambda r: pg.sent.append((r.url, r.post_data)))
            await pg.clock.set_system_time(FIX); await pg.route("**/sw.js", lambda r: r.abort()); await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            if patch:
                async def served(route):
                    resp = await route.fetch(); body, n = re.subn(patch[0], patch[1], await resp.text(), count=1)
                    if n != 1: pg.errs.append("the switch isn't in app.js as served")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            if log: await pg.goto(BASE + "licenses.html", timeout=60000); await pg.evaluate(PUT, log)
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
            await pg.click('#tiles [data-go=log]'); await pg.wait_for_timeout(700)
            if pat: await patterns(pg)
            return ctx, pg
        async def patterns(pg): await tap(pg, '.hlogtabs [data-lt=patterns]'); await pg.wait_for_timeout(300)
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def tap(pg, sel):
            if not await pg.evaluate("s => { const e = document.querySelector(s); if (e) e.click(); return !!e; }", sel): raise AssertionError(f"nothing to tap: {sel}")
        cards = lambda pg: pg.evaluate(CARDS)
        bars = lambda pg, k: pg.evaluate(BARS, k)
        async def logs(pg): return {x["id"]: x for x in await pg.evaluate(LOGS)}
        async def pick(pg, k): await tap(pg, f'#hlogPat [data-pf="{k}"]'); await pg.wait_for_timeout(150)
        async def more(pg): await tap(pg, '#hlogPat [data-pm]'); await pg.wait_for_timeout(200)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def done(ctx, pg, k): check(f"{k}_no_page_errors", not pg.errs, pg.errs); await ctx.close()
        async def nobite(pg, sel='#hlogNoBite', at=HERE):   # the form, with GPS answered
            await pg.click(sel); await pg.wait_for_timeout(200)
            if at: await pg.evaluate("a => __geo.go(...a)", list(at))
            await pg.wait_for_timeout(700)
        async def save(pg): await pg.click('#lfSave'); await pg.wait_for_selector('#logForm', state='hidden', timeout=12000); await pg.wait_for_timeout(400)

        # ======== 1: the picture's log, 11 yellowtail days ========
        PIC = [((12, 6), 4, 63.6, 'Uphill', 'in', 'cres', 48, (8, 10)), ((11, 22), 2, 64.1, 'Uphill', 'in', 'gib', 52, (7, 30)), ((11, 8), 1, 64.9, 'Uphill', 'out', 'new', 44, (9, 5)), ((11, 7), 6, 65.2, 'Uphill', 'in', 'full', 55, (7, 50)),
               ((11, 6), 3, 65.5, 'Downhill', 'out', 'new', 38, (8, 40)), ((11, 5), 2, 66.8, 'Uphill', 'slack', 'gib', 50, (11, 15)), ((11, 4), 5, 67.4, 'Uphill', 'in', 'cres', 42, (6, 45)), ((2, 23), 2, 65.8, 'Uphill', 'out', 'half', 70, (9, 20)),
               ((2, 14), 1, 64.4, 'Uphill', 'in', 'new', 64, (7, 15)), ((2, 8), 2, 63.9, 'Slack', 'out', 'gib', 46, (10, 30)), ((1, 17), 3, 63.4, 'Uphill', 'in', 'half', 72, (8, 0))]
        def pic(): return [e(datetime.date(2026, *d), n=n, f=f, cur=c, tide=t, moon=m, dep=dp, h=h) for d, n, f, c, t, m, dp, h in PIC]
        async def s_picture():
            ctx, pg = await page(pic() + days(2, sp='Calico bass', f=B)); c = await cards(pg); sh = c.get("shared", "")
            check("1_the_heading_names_the_fish", re.match(r"what your yellowtail days shared", sh, re.I), sh)
            same("1_water_and_current_are_pointed_out_in_days", await bars(pg, "shared"), [["Water 63 to 66°F", "Yellowtail days", "9 of 11", True], ["Uphill current", "Yellowtail days", "9 of 11", True]])
            check("1_the_rest_is_one_line", "No clear pattern in the tide or moon." in sh, sh); check("1_the_footer_says_why_days", "31 fish on 11 days. A day counts once, so one hot day can’t look like a rule." in sh, sh)
            check("1_it_asks_for_no_bite_days", "The app can’t tell yet. These may just be the days you go. Log 10 no-bite days after yellowtail and it compares them." in c.get("nobite", "") and re.search("log a no-bite day", c.get("nobite", ""), re.I), c.get("nobite"))
            w = c.get("where", ""); check("1_time_season_depth_and_bait_are_plain_counts", all(x in w for x in ("Time of day 6 to 10 AM, 9 of 11 days", "Season Fall, 6 of 11 days", "Depth 30 to 60 ft, 8 of 11 days", "Bait Surface iron, 11 of 11 days")), w)
            same("1_and_never_a_pattern", await bars(pg, "where"), []); same("1_the_cards_in_order", list(c), ["shared", "nobite", "where"])
            t = await T(pg, '#hlogPat'); check("1_no_score_or_advice", not banned(t), banned(t)); check("1_it_says_where_the_counts_come_from", "Counted from your own log on this phone. Nothing is sent anywhere." in t, t[-200:]); await shot(pg, "shared"); await done(ctx, pg, "1")

        # ======== 2: 9 days, 10 days ========
        async def s_early():
            ctx, pg = await page(days(9, n=2)); c = await cards(pg); x = c.get("early", "")
            check("2_nine_days_is_too_early", re.match(r"9 yellowtail days so far", x, re.I) and "Too early to call" in x, c); check("2_it_says_why", "18 yellowtail on 9 days. The app points out a pattern after 10 days, because fewer than that often match by luck." in x, x)
            check("2_the_counts_are_there_plain", "Water 63 to 66°F, 9 of 9 days" in x and "Current Uphill, 9 of 9 days" in x and "Tide Incoming, 9 of 9 days" in x and "Time of day 6 to 10 AM, 9 of 9 days" in x, x)
            same("2_nothing_is_highlighted", await pg.evaluate("document.querySelectorAll('#hlogPat .top').length"), 0); check("2_and_nothing_else_is_claimed", "shared" not in c and "nobite" not in c, list(c)); await done(ctx, pg, "2")
            ctx, pg = await page(days(10, n=2)); same("2_the_tenth_day_calls_it", (await bars(pg, "shared"))[:2], [["Water 63 to 66°F", "Yellowtail days", "10 of 10", True], ["Uphill current", "Yellowtail days", "10 of 10", True]]); await done(ctx, pg, "2b")
        async def s_one():
            ctx, pg = await page(days(1) + [e(0, sp='Bonito', n=1, f=A, h=(9, 0)), e(3, sp='Bonito', n=1, f=B)]); await pick(pg, 'Yellowtail'); x = (await cards(pg)).get("early", "")
            check("2_one_day_reads_right", re.match(r"1 yellowtail day so far", x, re.I) and "1 yellowtail on 1 day." in x and "Water 63 to 66°F, 1 of 1 day" in x and "1 days" not in x, x)
            await pick(pg, 'Bonito'); x = (await cards(pg)).get("early", ""); check("2_a_draw_is_spread_out", "Water spread out" in x and "Season Winter, 2 of 2 days" in x, x)
            await pick(pg, '*'); x = (await cards(pg)).get("early", ""); check("2_all_fish_on_a_day_is_one_day", re.match(r"2 fish days so far", x, re.I) and "3 fish on 2 days." in x, x); await done(ctx, pg, "2c")

        # ======== 3: exactly 3 days in 4 ========
        async def s_quarter():
            ctx, pg = await page(spread([e(i, f=A if i < 9 else B, cur='Uphill' if i < 8 else 'Downhill') for i in range(12)])); sh = (await cards(pg)).get("shared", "")
            same("3_nine_of_twelve_is_enough_and_eight_isnt", await bars(pg, "shared"), [["Water 63 to 66°F", "Yellowtail days", "9 of 12", True]]); check("3_the_ones_that_fall_short_are_named", "No clear pattern in the current, tide or moon." in sh, sh); await done(ctx, pg, "3")
            ctx, pg = await page(spread([e(i, f=A if i < 7 else B, cur='Uphill' if i < 5 else 'Downhill') for i in range(10)])); sh = (await cards(pg)).get("shared", "")
            check("3_none_of_them_says_nothing_stands_out_yet", "Nothing stands out yet" in sh and "No clear pattern in the water, current, tide or moon." in sh, sh); same("3_and_no_bars", await bars(pg, "shared"), []); await done(ctx, pg, "3b")

        # ======== 4: one vote a day ========
        async def s_vote():
            es = days(7, f=A) + [e(7, n=2, f=B, h=(9, 0), cid="zz1"), e(7, n=2, f=A, h=(7, 0), cid="zz2"), e(8, n=1, f=B, h=(6, 30)), e(8, n=3, f=A, h=(10, 0))] + days(3, start=9, f=B)   # (the draw's first fish is stored last)
            ctx, pg = await page(spread(es)); same("4_a_day_goes_where_most_of_its_fish_came_and_a_draw_to_the_first", (await bars(pg, "shared"))[0], ["Water 63 to 66°F", "Yellowtail days", "9 of 12", True]); await done(ctx, pg, "4")
            ctx, pg = await page(spread([e(0, n=20, f=B)] + days(10, start=1, f=A))); sh = (await cards(pg)).get("shared", "")
            same("4_twenty_fish_on_one_day_are_one_day", (await bars(pg, "shared"))[0], ["Water 63 to 66°F", "Yellowtail days", "10 of 11", True]); check("4_and_the_fish_are_still_counted", "30 fish on 11 days." in sh, sh); await done(ctx, pg, "4b")
            late = [e(datetime.date(2026, 11, 20), h=(23, 30)), e(datetime.date(2026, 11, 21), h=(0, 30))]   # (both Nov 21 in UTC)
            ctx, pg = await page(days(8) + late); check("4_days_are_pacific_days", "shared" in await cards(pg), await cards(pg)); await done(ctx, pg, "4c")

        # ======== 5: days without that reading, what the angler saw, readings filled in later, no position ========
        async def s_readings():
            es = spread([e(i, f=None if i == 0 else A, cur='Uphill' if i < 9 else None, pos=None if i in (0, 9, 10, 11) else HERE) for i in range(12)])
            ctx, pg = await page(es); sh = (await cards(pg)).get("shared", ""); same("5_days_without_a_reading_are_left_out", await bars(pg, "shared"), [["Water 63 to 66°F", "Yellowtail days", "11 of 11", True]])
            check("5_and_it_says_so", "Water is saved on 11 of these 12 days." in sh, sh); check("5_under_ten_days_with_it_is_too_few", "Current is saved on 9 of these 12 days, too few to call." in sh and "current" not in sh.split("No clear pattern")[1][:40], sh)
            check("5_a_catch_without_a_place_still_counts_its_moon", "Moon is saved" not in sh and "No clear pattern in the tide or moon." in sh, sh); await done(ctx, pg, "5")
            es = spread([e(i, f=B, cur='Downhill', seen={"cur": "uphill", "f": 64.0} if i < 9 else None) for i in range(12)])
            ctx, pg = await page(es); same("5_what_you_saw_beats_the_apps_reading", await bars(pg, "shared"), [["Water 63 to 66°F", "Yellowtail days", "9 of 12", True], ["Uphill current", "Yellowtail days", "9 of 12", True]]); await done(ctx, pg, "5b")
            es = spread([e(i, filled=["sst", "cur"] if i < 6 else ["sst"] if i == 6 else None, seen={"f": 64.2} if i == 0 else None) for i in range(12)])
            ctx, pg = await page(es); sh = (await cards(pg)).get("shared", ""); check("5_it_says_how_many_days_use_a_reading_filled_in_later", "Filled in later from past records: water on 6 days, current on 6 days." in sh, sh); await done(ctx, pg, "5c")

        # ======== 6: names typed two ways ========
        async def s_names():
            es = spread([e(i, sp=['Yellowtail', 'yellowtail', ' YELLOWTAIL '][i % 3]) for i in range(11)]) + [e(0, sp='Calico bass')]
            ctx, pg = await page(es); chips = await pg.evaluate("[...document.querySelectorAll('#hlogPat [data-pf]')].map(b => [b.innerText.trim(), b.getAttribute('aria-pressed')])")
            same("6_one_fish_whatever_way_it_was_typed", chips, [["Yellowtail", "true"], ["Calico bass", "false"], ["All fish", "false"]]); same("6_counted_together", (await bars(pg, "shared"))[0][2], "11 of 11"); await done(ctx, pg, "6")
            ctx, pg = await page(spread(days(10)) + [e(i, nb=['yellowtail', 'Yellowtail '][i % 2], f=B, cur='Downhill') for i in range(20, 30)]); check("6_no_bite_days_too", "different" in await cards(pg), await cards(pg)); await done(ctx, pg, "6b")

        # ======== 7: against the no-bite days ========
        async def s_against():
            fish = spread([e(i, f=A if i < 9 else B, cur='Uphill' if i < 8 else 'Downhill') for i in range(10)])
            none = [e(20 + i, nb='Yellowtail', f=A if i < 4 else B, cur='Uphill' if i < 4 else 'Downhill', moon=MOONS[i % 5]) for i in range(10)]   # water: 9 against 4, exactly 5 in 10 apart; current: 8 against 4, not enough
            ctx, pg = await page(fish + none); c = await cards(pg); d, n = c.get("different", ""), c.get("alike", "")
            same("7_five_days_in_ten_apart_is_different", await bars(pg, "different"), [["Water 63 to 66°F", "Yellowtail days", "9 of 10", True], ["Water 63 to 66°F", "No-bite days", "4 of 10", False]])
            check("7_the_heading_and_what_it_is", re.match(r"different on your no-bite days", d, re.I) and "10 yellowtail days against 10 no-bite days. It’s what happened in your log, not a forecast." in d, d)
            same("7_less_than_that_is_no_clear_difference_with_both_counts", await bars(pg, "alike"), [["Uphill current", "Yellowtail days", "8 of 10", True], ["Uphill current", "No-bite days", "4 of 10", False]])
            check("7_a_moon_spread_out_on_both_says_so", re.match(r"no clear difference", n, re.I) and "Moon: spread out on both." in n, n); w = c.get("where", ""); check("7_the_tide_and_time_are_counted_not_compared", "Tide Incoming, 4 of 10 days" in w and "Time of day 6 to 10 AM, 10 of 10 days" in w and "tide" not in (d + n).lower(), w)
            same("7_the_cards_in_order", list(c), ["different", "alike", "where"]); t = await T(pg, '#hlogPat'); check("7_no_score_or_advice", not banned(t), banned(t)); await shot(pg, "compared"); await done(ctx, pg, "7")
            ctx, pg = await page(fish + none[:9]); c = await cards(pg); check("7_nine_no_bite_days_are_not_compared", "different" not in c and "alike" not in c and "shared" in c, list(c)); check("7_and_it_says_how_many_there_are", "You have 9 so far." in c.get("nobite", ""), c.get("nobite")); await done(ctx, pg, "7b")
            same_days = [e(20 + i, nb='Yellowtail', f=A, cur='Uphill', moon=MOONS[i % 5]) for i in range(10)]
            ctx, pg = await page(spread(days(10)) + same_days); c = await cards(pg); check("7_no_difference_at_all_says_so", "Nothing stands out yet" in c.get("different", "") and "5 days in 10" in c.get("different", ""), c.get("different"))
            same("7_and_shows_both_counts", (await bars(pg, "alike"))[2:4], [["Water 63 to 66°F", "Yellowtail days", "10 of 10", True], ["Water 63 to 66°F", "No-bite days", "10 of 10", False]]); await done(ctx, pg, "7c")
            full = [e(20 + i, nb='Yellowtail', f=A, cur='Uphill' if i < 2 else None, moon='full', pos=None if i >= 2 else HERE) for i in range(10)]
            ctx, pg = await page(spread(days(10)) + full); n = (await cards(pg)).get("alike", ""); check("7_a_moon_that_was_the_same_on_every_no_bite_day_isnt_called_spread_out", "more common on your no-bite days" in n.lower() and ["Full moon", "Yellowtail days", "2 of 10", False] in await bars(pg, "alike") and ["Full moon", "No-bite days", "10 of 10", False] in await bars(pg, "alike"), n)
            check("7_too_few_no_bite_days_with_that_reading", "Current is saved on 2 of these 10 no-bite days, too few to compare." in n, n); await done(ctx, pg, "7d")

        # ======== 8: which no-bite days count ========
        async def s_which():
            fish = spread(days(10)) + [e(40, sp='Calico bass')]
            anything = [e(20 + i, nb='*', f=B, cur='Downhill') for i in range(10)]; old = [e(60 + i, obs=True, f=B, cur='Downhill') for i in range(12)]
            ctx, pg = await page(fish + anything + old); c = await cards(pg); check("8_anything_that_bites_isnt_a_yellowtail_no_bite_day", "different" not in c and "You have" not in c.get("nobite", ""), c.get("nobite"))
            await pick(pg, '*'); c = await cards(pg); check("8_it_counts_under_all_fish_and_old_reports_dont", "11 fish days against 10 no-bite days." in c.get("different", ""), c.get("different")); await done(ctx, pg, "8")
            both = [e(i, nb='Yellowtail', f=B, cur='Downhill', h=(6, 0)) for i in range(3)] + [e(40, nb='Yellowtail', f=B, cur='Downhill')] + [e(20 + i, nb='Yellowtail', f=B, cur='Downhill') for i in range(9)] + [e(20, nb='Yellowtail', f=B, h=(15, 0))]
            ctx, pg = await page(fish + both); c = await cards(pg); check("8_a_day_that_ended_with_the_fish_is_a_day_with_the_fish", "10 yellowtail days against 10 no-bite days." in c.get("different", ""), c)   # (the calico day still counts: no yellowtail on it; two reports on one day are one day)
            await pick(pg, '*'); c = await cards(pg); check("8_under_all_fish_any_fish_makes_it_a_fish_day", "You have 9 so far." in c.get("nobite", ""), c); await done(ctx, pg, "8b")

        ACTIVE = "document.activeElement.id || document.activeElement.dataset.ne || document.activeElement.dataset.act"

        # ======== 9: No bites today ========
        OURS = {f"m{i:03d}" for i in range(1, 5000)}
        async def s_form():
            ctx, pg = await page(days(3) + [e(5, sp='Calico bass')], pat=False)
            n0 = len(pg.sent)
            await pg.evaluate("""() => {
                document.querySelector('#hlogNoBite').click();
                document.querySelector('#lfAfter [data-a="Yellowtail"]').click();
            }""")
            same("c13_launch_ignores_the_second_tap", await pg.locator('#lfAfter [aria-pressed=true]').count(), 0)
            await pg.evaluate("a => __geo.go(...a)", list(HERE))
            await pg.wait_for_timeout(900)
            f = await pg.evaluate("""(() => { const v = s => { const e = document.querySelector(s); return !!e && e.checkVisibility(); };
                return { title: document.querySelector('#lfTitle').innerText, save: document.querySelector('#lfSave').innerText, ask: document.querySelector('#lfAfterH').innerText, on: document.querySelectorAll('#lfAfter .on, #lfAfter [aria-pressed=true]').length,
                  chips: [...document.querySelectorAll('#lfAfter button')].map(b => b.innerText.trim()), shown: ['#lfSpecies', '#lfStep', '#lfSize', '#lfKept', '#lfBait', '#lfMethod', '#lfPhoto', '#lfQuick', '#lfMore', '#lfTime', '#lfNotes', '#lfCond'].filter(v) }; })()""")
            same("9_the_title_the_question_and_the_button", [f["title"], f["ask"], f["save"]], ["No bites today", "What were you after?", "Save no-bite day"]); same("9_nothing_is_picked_for_them", f["on"], 0)
            check("9_the_fish_they_log_come_first", f["chips"][:2] == ["Yellowtail", "Calico bass"] and f["chips"][-2:] == ["Anything that bites", "Another fish"], f["chips"]); same("9_only_what_a_no_bite_day_needs", f["shown"], ["#lfTime", "#lfNotes", "#lfCond"]); await shot(pg, "form")
            same("c16_new_form_has_its_visible_name", await pg.locator('#logForm').get_attribute('aria-label'), "No bites today")
            await tap(pg, '#lfAfter [data-a="Yellowtail"]')
            same("c13_target_can_be_picked_after_launch", await pg.locator('#lfAfter [data-a="Yellowtail"]').get_attribute('aria-pressed'), 'true')
            await tap(pg, '#lfAfter [data-a="Yellowtail"]')
            same("c13_second_tap_clears_the_pick", await pg.locator('#lfAfter [aria-pressed=true]').count(), 0)
            await pg.click('#lfSave'); await pg.wait_for_timeout(400); check("9_save_without_a_fish_asks_and_saves_nothing", await pg.is_visible('#logForm') and "what you were after" in (await T(pg, '#toast')).lower() and len(await logs(pg)) == 4, await T(pg, '#toast'))
            same("c13_no_pick_saves_nothing", [len(await logs(pg)), await pg.is_visible('#logForm')], [4, True])
            await tap(pg, '#lfAfter [data-a="Yellowtail"]'); same("9_the_pick_shows", await pg.evaluate("[...document.querySelectorAll('#lfAfter [aria-pressed=true]')].map(b => b.innerText.trim())"), ["Yellowtail"]); await save(pg)
            same("c16_new_save_focuses_the_opener", await pg.evaluate(ACTIVE), 'hlogNoBite')
            new = [x for k, x in (await logs(pg)).items() if k not in OURS]; r = new[0] if new else {}
            same("9_what_is_saved", [len(new), r.get("obs"), r.get("after"), r.get("species"), r.get("count"), r.get("kept"), r.get("size"), r.get("lat"), r.get("lon")], [1, True, "Yellowtail", "Conditions only", 0, None, None, *HERE])
            check("9_with_the_conditions", r.get("cond", {}).get("moon") and r["cond"].get("sst"), r.get("cond")); check("9_it_says_so", "Saved your no-bite day" in await T(pg, '#toast') and "yellowtail" in await T(pg, '#toast'), await T(pg, '#toast'))
            check("9_it_isnt_a_catch", "4 catches" in await T(pg, '#hlogCount'), await T(pg, '#hlogCount')); await pg.evaluate("[...document.querySelectorAll('#toast button')].find(b => /undo/i.test(b.innerText)).click()"); await pg.wait_for_timeout(500); same("9_undo_takes_it_back", len(await logs(pg)), 4)
            check("9_the_next_catch_starts_as_before", await pg.evaluate("JSON.parse(localStorage.getItem('sfc.logLast') || 'null')") is None, None)
            leak = [u for u, d in pg.sent[n0:] if re.search(r"32\.80|117\.32|yellowtail|no.?bite", u + str(d or ""), re.I) or d]; check("9_no_request_holds_the_place_or_the_fish", not leak, leak[:4]); asked = {u.split('?')[0] for u, _ in pg.sent[n0:]}; await done(ctx, pg, "9")
            ctx, pg = await page(days(3), pat=False); n0 = len(pg.sent); await pg.click('#hlogNew'); await pg.wait_for_timeout(200); await pg.evaluate("a => __geo.go(...a)", list(HERE)); await pg.wait_for_timeout(800); await pg.click('#lfMore'); await pg.wait_for_timeout(900); await save(pg)
            same("9_nothing_is_asked_for_that_a_catch_doesnt_ask_for", sorted(asked - {u.split('?')[0] for u, _ in pg.sent[n0:]}), []); await done(ctx, pg, "9b")
        async def s_form2():
            ctx, pg = await page(spread(days(10)) + [e(20 + i, nb='Yellowtail', f=B, cur='Downhill') for i in range(9)]); await nobite(pg, '#hlogPat [data-pn]'); check("10_the_patterns_card_opens_the_same_form", await T(pg, '#lfTitle') == "No bites today", await T(pg, '#lfTitle'))
            await pg.fill('#lfTime', '2026-10-20T09:00'); await pg.dispatch_event('#lfTime', 'change'); await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await pg.wait_for_timeout(500); await save(pg)
            new = [x for k, x in (await logs(pg)).items() if k not in OURS]; same("10_a_past_day_by_changing_the_time", [x["t"] for x in new], ["2026-10-20T16:00:00.000Z"]); check("10_and_it_counts_at_once", "different" in await cards(pg) or "alike" in await cards(pg), list(await cards(pg))); await done(ctx, pg, "10")
            ctx, pg = await page(days(3), pat=False); await nobite(pg); await tap(pg, '#lfAfter [data-other]'); await pg.wait_for_timeout(150); check("10_another_fish_is_typed", await pg.is_visible('#lfAfterOther'), None)
            await pg.click('#lfSave'); await pg.wait_for_timeout(300); check("10_an_empty_box_isnt_a_fish", await pg.is_visible('#logForm') and len(await logs(pg)) == 3, None); await pg.fill('#lfAfterOther', ' white  SEABASS '); await save(pg)
            await nobite(pg, at=None); await tap(pg, '#lfAfter [data-a="*"]'); await pg.evaluate("a => __geo.go(...a)", list(HERE)); await pg.wait_for_timeout(500); await save(pg)
            got = sorted(x["after"] for x in (await logs(pg)).values() if x.get("obs")); same("10_a_known_fish_typed_any_way_and_anything", got, ["*", "White seabass"])
            await nobite(pg); first = await pg.evaluate("[...document.querySelectorAll('#lfAfter button')].map(b => b.innerText.trim())"); check("10_what_they_were_after_lately_is_offered", "White seabass" in first[:3], first); await pg.click('#lfClose'); await pg.wait_for_timeout(200)
            same("c16_new_close_focuses_the_opener", await pg.evaluate(ACTIVE), 'hlogNoBite')
            await pg.click('#hlogNew'); await pg.wait_for_timeout(300); check("10_log_a_catch_is_as_it_was", await T(pg, '#lfTitle') == "Log a catch" and not await pg.is_visible('#lfAfter') and await pg.is_visible('#lfSpecies'), await T(pg, '#lfTitle')); await done(ctx, pg, "10b")
        async def s_nogps():
            ctx, pg = await page()
            same("c15_empty_log_has_no_counts_button", await pg.locator('#hlogPat [data-pm]').count(), 0)
            await tap(pg, '.hlogtabs [data-lt=catches]')
            check("10_an_empty_log_has_the_button_too", await pg.is_visible('#hlogEmpty [data-act=nobite]'), None); await nobite(pg, '#hlogEmpty [data-act=nobite]', at=None); await pg.evaluate("Promise.resolve()")
            chips = await pg.evaluate("[...document.querySelectorAll('#lfAfter button')].map(b => b.innerText.trim())"); check("10_a_new_log_offers_some_fish", len(chips) >= 5, chips); await pg.evaluate("a => __geo.go(...a)", [None, None]); await pg.wait_for_timeout(400)
            await tap(pg, '#lfAfter [data-a="*"]'); await save(pg); r = list((await logs(pg)).values()); check("10_without_gps_it_saves_with_no_position", len(r) == 1 and r[0]["lat"] is None and r[0]["cond"].get("moon"), r); await done(ctx, pg, "10c")

        # ======== 11: every no-bite day can be found and changed; old reports count once a fish is picked ========
        async def s_edit():
            es = spread(days(10)) + [e(20 + i, nb='Yellowtail', f=B, cur='Downhill') for i in range(9)] + [e(50, obs=True, f=B, cur='Downhill', cid="old1", pos=None)]
            ctx, pg = await page(es); check("11_not_compared_yet", "nobite" in await cards(pg), None); await more(pg); x = (await cards(pg)).get("nbdays", ""); check("11_the_no_bite_days_are_listed", "Yellowtail" in x and "No fish picked, so it isn’t counted" in x, x)
            await tap(pg, '#hlogPat [data-ne="old1"]'); await pg.wait_for_timeout(500); check("11_an_old_report_opens_to_be_changed", "Edit" in await T(pg, '#lfTitle') and await T(pg, '#lfAfterH') == "What were you after?", await T(pg, '#lfTitle'))
            await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await save(pg); r = (await logs(pg))["old1"]; same("11_only_the_fish_is_added", [r.get("after"), r["obs"], r["species"], r["t"], r["cond"]["sst"]], ["Yellowtail", True, "Conditions only", es[-1]["t"], {"f": B}])
            check("11_and_now_it_counts", "10 yellowtail days against 10 no-bite days." in (await cards(pg)).get("different", ""), await cards(pg))
            i = es[10]["id"]; await tap(pg, f'#hlogPat [data-ne="{i}"]'); await pg.wait_for_timeout(500); same("11_its_fish_is_shown_picked", await pg.evaluate("[...document.querySelectorAll('#lfAfter [aria-pressed=true]')].map(b => b.innerText.trim())"), ["Yellowtail"])
            same("c16_edit_form_has_its_visible_name", await pg.locator('#logForm').get_attribute('aria-label'), "Edit no-bite day")
            same("c16_edit_focuses_the_form_title", await pg.evaluate(ACTIVE), 'lfTitle')
            await pg.click('#lfClose')
            same("c16_edit_close_returns_to_its_row", await pg.evaluate(ACTIVE), i)
            await pg.click(f'#hlogPat [data-ne="{i}"]')
            await pg.wait_for_selector('#logForm:not([hidden])')
            await tap(pg, '#lfAfter [data-a="*"]'); await save(pg); same("11_changed_to_anything", (await logs(pg))[i]["after"], "*"); check("11_and_the_count_follows", "You have 9 so far." in (await cards(pg)).get("nobite", ""), (await cards(pg)).get("nobite"))
            same("c13_changing_a_saved_target_still_saves_without_prompt", (await logs(pg))[i].get('after'), '*')
            same("c16_edit_save_returns_to_its_rebuilt_row", await pg.evaluate(ACTIVE), i)
            await tap(pg, f'#hlogPat [data-ne="{i}"]'); await pg.wait_for_timeout(500); await pg.click('#lfDelete'); await pg.wait_for_timeout(200); await pg.click('#lfDelete'); await pg.wait_for_timeout(500); check("11_and_deleted", i not in await logs(pg), None)
            same("c16_delete_focuses_the_next_row", await pg.evaluate(ACTIVE), es[11]["id"])
            await done(ctx, pg, "11")
            ctx, pg = await page([e(1, obs=True, cid="old1"), e(2)]); await pg.evaluate("i => sfcT.v036.edit(i)", "old1"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector(\"#lfSpecies [data-s='Yellowtail']\").click()"); await pg.click('#lfSave'); await pg.wait_for_timeout(1000); await pg.click('#lfAskOld')   # (the question ignores a tap in its first moment on purpose)
            await pg.wait_for_selector('#logForm', state='hidden', timeout=12000); await pg.wait_for_timeout(300); r = (await logs(pg))["old1"]; same("11_an_old_report_can_still_become_a_catch", [r["species"], r.get("obs"), r.get("after")], ["Yellowtail", None, None]); await done(ctx, pg, "11b")

        # ======== 12: See all the counts ========
        async def s_all():
            es = pic()
            for i, x in enumerate(es): x["size"] = {"v": 10 + i, "u": "lb"}
            es += [e(100 + i, nb='Yellowtail', f=B, cur='Downhill', moon='full') for i in range(10)]
            ctx, pg = await page(es); check("12_closed_at_first", "water" not in await cards(pg), None); await more(pg); c = await cards(pg)
            check("12_every_condition_is_there", all(k in c for k in ("water", "current", "moon", "tide", "time", "season", "depth", "bait", "light", "size")), list(c))
            same("12_every_group_in_days", [r[1:3] for r in await bars(pg, "water")][:4], [["Under 63°F", "0 of 11"], ["63 to 66°F", "9 of 11"], ["66 to 69°F", "2 of 11"], ["69°F and up", "0 of 11"]])
            same("12_the_no_bite_days_beside_them", [r[1:3] for r in await bars(pg, "water")][4:], [["Under 63°F", "0 of 10"], ["63 to 66°F", "0 of 10"], ["66 to 69°F", "10 of 10"], ["69°F and up", "0 of 10"]])
            same("12_the_slack_stays_its_own_stage", [r[1:3] for r in await bars(pg, "tide")], [["Incoming", "6 of 11"], ["Outgoing", "4 of 11"], ["Slack (high)", "0 of 11"], ["Slack (low)", "1 of 11"]])
            same("12_time_of_day", [r[1:3] for r in await bars(pg, "time")], [["Before 6 AM", "0 of 11"], ["6 to 10 AM", "9 of 11"], ["10 AM to 2 PM", "2 of 11"], ["After 2 PM", "0 of 11"]]); same("12_seasons", [r[1:3] for r in await bars(pg, "season")], [["Winter", "5 of 11"], ["Spring", "0 of 11"], ["Summer", "0 of 11"], ["Fall", "6 of 11"]])
            same("12_nothing_highlighted_there", await pg.evaluate("document.querySelectorAll('#hlogPat [data-pall] .top').length"), 0); check("12_sizes_keep_todays_card", "Your 6 biggest yellowtail (15 to 20 lb)" in c.get("size", ""), c.get("size"))
            t = await T(pg, '#hlogPat'); check("12_no_score_or_advice", not banned(t), banned(t)); await more(pg); check("12_and_it_closes_again", "water" not in await cards(pg), None); await done(ctx, pg, "12")

        # ======== 13: backup, restore, the spreadsheet ========
        async def s_backup():
            es = [e(0), e(1, nb='Yellowtail', cid="nb1"), e(2, nb='*', cid="nb2"), e(3, obs=True, cid="old1")]
            ctx, pg = await page(es, pat=False); await tap(pg, '#hlogBackup'); await pg.wait_for_timeout(300)
            async with pg.expect_download(timeout=8000) as dl: await tap(pg, '#hlogIO [data-io=backup]')
            body = open(await (await dl.value).path()).read(); same("13_a_backup_carries_it", {x["id"]: x.get("after") for x in json.loads(body)["log"] if x.get("obs")}, {"nb1": "Yellowtail", "nb2": "*", "old1": None})
            await tap(pg, '#hlogIO [data-io=csv]'); await pg.wait_for_timeout(200)
            async with pg.expect_download(timeout=8000) as dl: await tap(pg, '#hlogIO [data-io=csv]')
            import csv; rows = list(csv.DictReader(open(await (await dl.value).path()))); same("13_the_spreadsheet_says_what_they_were_after", [r.get("no_bite_after") for r in rows], ["", "Anything", "Yellowtail", ""]); await done(ctx, pg, "13")
            d = json.loads(body); d["log"] += [{**es[1], "id": "bad1", "after": {"x": 1}}, {**es[1], "id": "bad2", "after": "x" * 90}, {**es[0], "id": "bad3", "after": "Halibut"}]
            ctx, pg = await page(None, pat=False); await pg.evaluate("t => sfcT.imp.restore(t)", json.dumps(d)); await pg.wait_for_timeout(1200); got = {k: x.get("after") for k, x in (await logs(pg)).items()}
            same("13_restored_with_it_and_only_where_it_belongs", got, {es[0]["id"]: None, "nb1": "Yellowtail", "nb2": "*", "old1": None, "bad1": None, "bad2": "x" * 40, "bad3": None})
            es = [e(1, nb='  Bluefin \t tuna  ', cid='spaces'), e(2, nb=' \t ', cid='blank'),
                  e(3, nb=' * ', cid='anything'), e(4, n='3', cid='text'), e(5, cid='fish')]
            es[-1]['after'] = '*'
            es.append(e(-1, nb='yellowtail', cid='current'))
            await pg.evaluate("log => sfcT.imp.restore(JSON.stringify({app:'socal-fish-charts',log}))", es)
            got = await logs(pg)
            same("c17_restore_normalizes_report_targets", [got[k].get('after') for k in ('spaces','blank','anything','fish')], ['Bluefin tuna',None,'*',None])
            same("c17_restore_reads_the_text_count", [got['text']['count'],got['blank']['count']], [3,0])
            await pg.evaluate("sfcT.v036.edit('current')")
            chips = await pg.locator('#lfAfter [data-a]').evaluate_all("(bs) => bs.map(b=>b.dataset.a.toLowerCase())")
            same("c17_picker_keeps_one_chip_per_fish", chips.count('yellowtail'), 1)
            same("c17_existing_target_is_still_selected", await pg.locator('#lfAfter [aria-pressed=true]').get_attribute('data-a'), 'yellowtail')
            await done(ctx, pg, "13b")

        # ======== 14: the looks, the narrow phone, the switch, Hide my stuff ========
        LOOKS = {"day": ("day", False), "night": ("night", False), "sun": ("sun", False), "nv": ("night", True)}
        def full(): return pic() + [e(100 + i, nb='Yellowtail', f=B, cur='Downhill', moon='full') for i in range(10)] + [e(2, sp='Halibut')]
        async def s_look(k):
            look, nv = LOOKS[k]; ctx, pg = await page(full(), look=look, nv=nv)
            for v in ("compared", "all", "early"):
                if v == "all": await more(pg)
                if v == "early": await more(pg); await pick(pg, 'Halibut')
                if nv:
                    bad = await pg.evaluate(_ns['NVCOLORS'], '#hlog, #hbar'); px = await pg.evaluate(_ns['NVPIX'], base64.b64encode(await pg.screenshot(path=f"{OUT}/{v}-nv.png")).decode()); check(f"14_nv_{v}_only_red", not bad and px["bad"] == 0, [bad, px["worst"]])
                else:
                    con = await pg.evaluate(_ns['CONTRAST'] + "('#hlog *')"); check(f"14_{k}_{v}_readable", not con, con); await shot(pg, f"{v}-{k}")
                tg = await pg.evaluate(_ns['TARGETS'] + "('#hlog button')"); nm = await pg.evaluate(_ns['NAMES']); em = await pg.evaluate(_ns['EMOJI']); check(f"14_{k}_{v}_buttons_big_enough_and_named_no_emoji", not tg and not nm and not em, [tg, nm, em])
            await tap(pg, '.hlogtabs [data-lt=catches]'); await pg.wait_for_timeout(200); await nobite(pg); await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await pg.wait_for_timeout(200)
            if nv: px = await pg.evaluate(_ns['NVPIX'], base64.b64encode(await pg.screenshot(path=f"{OUT}/form-nv.png")).decode()); check("14_nv_form_only_red", px["bad"] == 0, px)
            else: con = await pg.evaluate(_ns['CONTRAST'] + "('#lfAfterBox, #lfAfterBox *')"); check(f"14_{k}_form_readable", not con, con); await shot(pg, f"form-{k}")
            tg = await pg.evaluate(_ns['TARGETS'] + "('#lfAfterBox button')"); check(f"14_{k}_form_buttons_big_enough", not tg, tg); await done(ctx, pg, f"14_{k}")
        async def s_narrow():
            big = "document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = '#hlog, #logForm { font-size: 125% !important; }'; document.head.appendChild(s); });"
            ctx, pg = await page(full(), vp=(320, 640), extra=big); o = {"compared": await pg.evaluate(_ns['OVERFLOW'])}; await shot(pg, "compared-320"); await more(pg); o["all"] = await pg.evaluate(_ns['OVERFLOW']); await more(pg); await pick(pg, 'Halibut'); o["early"] = await pg.evaluate(_ns['OVERFLOW'])
            await tap(pg, '.hlogtabs [data-lt=catches]'); await pg.wait_for_timeout(200); o["list"] = await pg.evaluate(_ns['OVERFLOW']); await nobite(pg); o["form"] = await pg.evaluate("[...document.querySelectorAll('#logForm *')].filter(e => e.checkVisibility() && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.id || e.className)"); await shot(pg, "form-320")
            check("14_320_px_with_large_text_nothing_runs_off", not any(o.values()), o); await done(ctx, pg, "14_320")
        async def s_off():
            ctx, pg = await page(pic(), patch=OFF, pat=False); check("15_switched_off_there_is_no_button", not await pg.evaluate("!!document.querySelector('#hlogNoBite') && document.querySelector('#hlogNoBite').checkVisibility()"), None); await patterns(pg); w = (await cards(pg)).get("water", "")
            check("15_and_the_screen_from_before", "24 of your 31 yellowtail came in 63 to 66°F water" in w, w)
            check("c15_days_off_has_no_new_comparison_or_expander", 'different' not in await cards(pg) and not await pg.is_visible('#hlogPat [data-pm]'), await cards(pg))
            check("c15_days_off_keeps_the_old_water_card", "water" in await cards(pg), await cards(pg))
            await done(ctx, pg, "15")
            ctx, pg = await page(pic(), hide=True); t = await T(pg, '#hlogPat'); check("15_hide_my_stuff_hides_it", "Hide my stuff is on" in t and "yellowtail" not in t.lower(), t); await done(ctx, pg, "15b")

        async def s_gaps():
            async def shown(es, **kw):
                ctx, pg = await page(es, **kw); c = await cards(pg); return ctx, pg, c
            fish = spread([e(i, cur='Uphill' if i < 9 else None) for i in range(10)]); none = [e(20 + i, nb='Yellowtail', f=B, cur='Downhill') for i in range(10)]
            ctx, pg, c = await shown(fish + none); check("g1_nine_fish_days_with_it_are_too_few", "Current is saved on 9 of these 10 yellowtail days, too few to compare." in c.get("alike", ""), c.get("alike")); await ctx.close()
            none9 = [e(20 + i, nb='Yellowtail', f=B, cur='Downhill' if i < 9 else None) for i in range(10)]
            ctx, pg, c = await shown(spread(days(10)) + none9); check("g2_nine_no_bite_days_with_it_are_too_few", "Current is saved on 9 of these 10 no-bite days, too few to compare." in c.get("alike", ""), c.get("alike")); await ctx.close()
            es = spread(days(10)) + none
            for i, x in enumerate(es): m = MOON[['new', 'new', 'new', 'new', 'new', 'cres', 'half', 'gib', 'full', 'cres'][i % 10] if i < 10 else ['new', 'new', 'new', 'cres', 'cres', 'half', 'half', 'gib', 'gib', 'full'][i - 10]]; x["cond"]["moon"] = {"name": m[0], "lit": m[1]}
            ctx, pg, c = await shown(es); check("g3_exactly_half_on_one_side_isnt_spread_out", "Moon: spread out on both." not in c.get("alike", "") and ["New moon", "Yellowtail days", "5 of 10", True] in await bars(pg, "alike"), c.get("alike")); await ctx.close()
            ctx, pg, c = await shown([e(i, moon='full', tide='in') for i in range(10)]); heads = [r[0] for r in await bars(pg, "shared")]; check("g4_tide_and_moon_can_be_pointed_out", "Incoming tide" in heads and "Full moon" in heads, heads); await ctx.close()
            ctx, pg, c = await shown([e(i, moon='full', filled=['sst'] if i < 3 else None) for i in range(10)] + [e(20 + i, nb='Yellowtail', f=A, cur='Downhill', moon='new') for i in range(10)])
            heads = [r[0] for r in await bars(pg, "different")]; check("g5_current_and_moon_can_be_different", "Uphill current" in heads and "Full moon" in heads, heads); check("g6_filled_in_readings_are_said_when_compared", "Filled in later from past records: water on 3 days." in c.get("different", ""), c.get("different")); await ctx.close()
            ctx, pg, c = await shown(days(3)); n = await pg.evaluate("!!document.querySelector('#hlogPat [data-pm]')"); check("g7_see_all_under_ten_days", n, c); await ctx.close()
            ctx, pg, c = await shown([e(i, seen={"cur": "cross"}) for i in range(10)]); heads = [r[0] for r in await bars(pg, "shared")]; check("g8_across_counts_as_slack_or_sideways", "Slack or sideways current" in heads, heads); await ctx.close()
            many = days(3) + [e(20 + i, nb='Yellowtail') for i in range(25)]
            ctx, pg = await page(many); await more(pg); n = "document.querySelectorAll('#hlogPat .hlnb li').length"; a = await pg.evaluate(n); await tap(pg, '#hlogPat [data-nall]'); await pg.wait_for_timeout(300); same("g9_show_all_shows_all", [a, await pg.evaluate(n)], [20, 25]); await ctx.close()
            # A catch keeps all its details when another copy saves a report.
            nb = e(1, nb='Yellowtail', cid="nb1"); ctx, pg = await page([nb, e(2)], pat=False); await pg.evaluate("sfcT.v036.edit('nb1')"); await pg.wait_for_timeout(500)
            await pg.evaluate(PUT, [{**{k: v for k, v in nb.items() if k not in ('obs', 'after')}, "species": "Bonito", "count": 2, "kept": "kept", "size": {"v": 8, "u": "lb"}}]); await tap(pg, '#lfAfter [data-a="*"]'); await save(pg)
            r = (await logs(pg))["nb1"]; same("g10_two_copies_keep_the_whole_catch", [r.get("obs"), r.get("after"), r["species"], r["count"], r["kept"], r["size"]], [None, None, "Bonito", 2, "kept", {"v": 8, "u": "lb"}]); await ctx.close()
            ctx, pg = await page([e(1, obs=True, cid="old1"), e(2)], pat=False); await pg.evaluate("sfcT.v036.edit('old1')"); await pg.wait_for_timeout(500); await pg.fill('#lfNotes', 'x'); await pg.click('#lfSave'); await pg.wait_for_timeout(800)
            r = (await logs(pg))["old1"]; same("g11_an_old_report_is_saved_without_picking_a_fish", [await pg.is_visible('#logForm'), r["notes"], r.get("after")], [False, "x", None]); await ctx.close()
            ctx, pg = await page([e(1, obs=True, cid="old1"), e(2)], pat=False); await pg.evaluate("sfcT.v036.edit('old1')"); await pg.wait_for_timeout(500); await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await tap(pg, "#lfSpecies [data-s='Yellowtail']"); await pg.click('#lfSave'); await pg.wait_for_timeout(1000); await pg.click('#lfAskOld')
            await pg.wait_for_selector('#logForm', state='hidden', timeout=12000); await pg.wait_for_timeout(300); r = (await logs(pg))["old1"]; same("g12_a_catch_never_keeps_after", [r.get("obs"), r.get("after")], [None, None]); await ctx.close()
            ctx, pg = await page(days(3), pat=False, extra="localStorage.setItem('sfc.logLast', JSON.stringify({ species: 'Yellowtail', kept: 'kept' }));"); await nobite(pg); same("g13_nothing_picked_even_after_a_logged_catch", await pg.evaluate("document.querySelectorAll('#lfAfter [aria-pressed=true]').length"), 0); await ctx.close()
            ctx, pg = await page([e(1, nb='Yellowtail', cid="nb1"), e(2)], pat=False); await pg.evaluate("sfcT.v036.edit('nb1')"); await pg.wait_for_timeout(700); await tap(pg, '#lfAfter [data-a="*"]'); await pg.click('#lfNew'); await pg.wait_for_timeout(500)
            same("g14_log_a_new_catch_leaves_the_target_behind", [await T(pg, '#lfTitle'), await pg.evaluate("[...document.querySelectorAll('#lfAfter [aria-pressed=true]')].map(b => b.innerText.trim())")], ["Log a catch", []]); await ctx.close()
            ctx, pg = await page(None, patch=OFF, pat=False); check("g15_switched_off_the_empty_log_has_no_button", not await pg.evaluate("!!document.querySelector('#hlogEmpty [data-act=nobite]')"), None); await ctx.close()
            ctx, pg = await page([e(1, obs=True, cid="old1"), e(2)], patch=OFF, pat=False); await pg.evaluate("sfcT.v036.edit('old1')"); await pg.wait_for_timeout(500); check("g16_switched_off_an_old_report_has_no_question", not await pg.is_visible('#lfAfterBox'), None); await ctx.close()
            mk = json.dumps(json.dumps([{"name": "Made-up Reef", "lat": HERE[0], "lon": HERE[1], "type": "reef", "t": "2026-09-01T15:00:00Z"}]))
            ctx, pg = await page(days(3), pat=False, extra=f"localStorage.setItem('sfc.marks', {mk});"); await tap(pg, '.hlogtabs [data-lt=spots]'); patient.limit(pg, 9000); await pg.wait_for_selector('#hlogSm [data-smnone]', timeout=12000); await tap(pg, '#hlogSm [data-smnone]'); await pg.wait_for_timeout(500); same("g17_spot_match_no_bite_opens_the_new_form", await T(pg, '#lfTitle'), "No bites today"); await ctx.close()
            ctx, pg = await page(days(3), pat=False); await nobite(pg); await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await save(pg); await pg.evaluate("[...document.querySelectorAll('#toast button')].find(b => /undo/i.test(b.innerText)).click()"); await pg.wait_for_timeout(500); check("g18_undo_says_no_bite_day", "Removed that no-bite day" in await T(pg, '#toast'), await T(pg, '#toast')); await ctx.close()
            ctx, pg = await page(spread(days(10)), pat=False); await ctx.set_offline(True); await nobite(pg); await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await save(pg); await patterns(pg); check("g19_offline_it_saves_and_counts", "You have 1 so far." in (await cards(pg)).get("nobite", ""), (await cards(pg)).get("nobite")); await ctx.close()


        async def s_gaps2():
            ctx, pg = await page([e(i, filled=['sst'] if i < 6 else None) for i in range(12)], patch=OFF); w = (await cards(pg)).get("water", ""); check("g20_switched_off_still_says_filled_in_later", "6 of them use a reading filled in later from past records." in w, w); await ctx.close()
            ctx, pg = await page(spread(days(10)) + [e(20 + i, nb='Yellowtail') for i in range(9)]); await more(pg); same("g21_all_counts_shows_no_bite_days_from_ten_only", len(await bars(pg, "water")), 4); await ctx.close()
            ctx, pg = await page(days(3), pat=False); await nobite(pg); await tap(pg, '#lfAfter [data-other]'); await pg.fill('#lfAfterOther', 'Made-up fish'); await save(pg); got = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.logSpecies') || '[]')"); check("g22_a_typed_fish_is_remembered", any(x.lower() == 'made-up fish' for x in got), got); await ctx.close()
            ctx, pg = await page([e(1, nb='Yellowtail', cid="nb1"), e(2)], pat=False); await pg.evaluate("sfcT.v036.edit('nb1')"); await pg.wait_for_timeout(700); await pg.fill('#lfNotes', 'x'); await pg.click('#lfSave'); await pg.wait_for_timeout(1000); t = await T(pg, '#toast'); check("g23_a_changed_no_bite_day_is_named_as_one", "Changed your no-bite day" in t, t); await ctx.close()


        async def s_report_fields():
            last = "localStorage.setItem('sfc.logLast', JSON.stringify({species:'Yellowtail', bait:'Iron', method:'Drift', kept:'released'}));"
            mark = "localStorage.setItem('sfc.marks', JSON.stringify([{name:'Made-up Reef', lat:32.80, lon:-117.32, type:'reef', t:'2026-09-01T15:00:00Z'}]));"
            for path, sel in [('log', '#hlogNoBite'), ('patterns', '#hlogPat [data-pn]'), ('empty', '#hlogEmpty [data-act=nobite]'),
                              ('spot', '#hlogSm [data-smnone]'), ('new', '#lfNew')]:
                es = [] if path == 'empty' else days(10)
                if path == 'new': es.append(e(20, nb='Yellowtail', cid='report'))
                ctx, pg = await page(es, pat=path == 'patterns', extra=last + (mark if path == 'spot' else ''))
                if path == 'spot':
                    await tap(pg, '.hlogtabs [data-lt=spots]')
                    await pg.wait_for_selector(sel, timeout=12000)
                if path == 'new':
                    await pg.evaluate("sfcT.v036.edit('report')")
                    await pg.fill('#lfNotes', 'New entry')
                await nobite(pg, sel)
                if await pg.is_visible('#lfAfterBox'):
                    await tap(pg, '#lfAfter [data-a="*"]')
                    await save(pg)
                    added = [r for k, r in (await logs(pg)).items() if k not in OURS and k != 'report']
                    same(f"a1_{path}_only_visible_fields", [[r.get(k) for k in ('after', 'bait', 'method', 'photo')] for r in added], [['*', '', '', None]])
                else:
                    same("a1_new_catch_shows_its_fields", [path, await T(pg, '#lfTitle'), await pg.is_visible('#lfSpecies')], ['new', 'Log a catch', True])
                await ctx.close()

            old = dict(e(1, obs=True, cid='plain'), bait='Jig')
            ctx, pg = await page([old, e(2)], pat=False, extra=last)
            await pg.evaluate("sfcT.v036.edit('plain')")
            await pg.fill('#lfNotes', 'Still plain')
            await save(pg)
            r = (await logs(pg))['plain']
            same("a1_plain_report_keeps_its_bait", [r['bait'], r['method'], r.get('after'), r['notes']], ['Jig', 'Drift', None, 'Still plain'])
            await ctx.close()

        async def s_target_wait():
            for action in ('another', 'typing', 'switch'):
                ctx, pg = await page(days(2), pat=False)
                await nobite(pg, at=None)
                if action == 'typing':
                    await tap(pg, '#lfAfter [data-other]')
                    await pg.fill('#lfAfterOther', 'Made-up fish')
                else:
                    await tap(pg, '#lfAfter [data-a="Yellowtail"]')
                await pg.click('#lfSave')
                waiting = await pg.is_disabled('#lfSave') and 'Finding your position' in await T(pg, '#lfSave')
                if action == 'typing': await pg.fill('#lfAfterOther', 'Made')
                elif action == 'switch': await tap(pg, '#lfAfter [data-a="*"]')
                else: await tap(pg, '#lfAfter [data-other]')
                stopped = await pg.is_enabled('#lfSave')
                await pg.evaluate("a => __geo.go(...a)", list(HERE))
                await pg.wait_for_timeout(2000)
                same(f"a2_{action}_stops_waiting_save", [waiting, stopped, await pg.is_visible('#logForm'), len(await logs(pg))], [True, True, True, 2])
                if action == 'another':
                    check("a2_empty_target_explained", 'Type what you were after' in await T(pg, '#toast'), await T(pg, '#toast'))
                if await pg.is_visible('#logForm'):
                    if action != 'switch': await pg.fill('#lfAfterOther', 'Made-up fish')
                    await save(pg)
                    same(f"a2_{action}_explicit_save", [x.get('after') for x in (await logs(pg)).values() if x.get('obs')], ['*' if action == 'switch' else 'Made-up fish'])
                await ctx.close()

        async def s_report_copies():
            old = e(1, obs=True, cid='report')
            ctx, pg = await page([old, e(2)], pat=False)
            await pg.evaluate("sfcT.v036.edit('report')")
            await pg.fill('#lfNotes', 'Changed here')
            await pg.fill('#lfTime', '2026-12-05T09:00')
            await pg.dispatch_event('#lfTime', 'change')
            await pg.click('#lfMove')
            await pg.click('#lfWays [data-way=type]')
            await pg.fill('#lfLL', '33.29, -118.27')
            await pg.click('#lfLLUse')
            await pg.evaluate(PUT, [e(1, sp='Bonito', n=3, size=7, cid='report')])
            await tap(pg, '#lfAfter [data-a="Yellowtail"]')
            await save(pg)
            r = (await logs(pg))['report']
            same("a3_report_edit_keeps_catch", [r.get(k) for k in ('species', 'count', 'kept', 'size', 'obs', 'after')], ['Bonito', 3, 'kept', {'v': 7, 'u': 'lb'}, None, None])
            same("a3_other_edits_come_along", [r[k] for k in ('notes', 't', 'lat', 'lon')], ['Changed here', '2026-12-05T17:00:00.000Z', 33.29, -118.27])
            same("a3_explains_target", await T(pg, '#toast'), "That report is a catch now, so what you were after wasn’t saved.")
            await ctx.close()

        async def s_report_count():
            for kept in ('kept', 'released'):
                last = "localStorage.setItem('sfc.logLast', JSON.stringify({species:'Yellowtail', kept:'" + kept + "'}));"
                old = e(1, obs=True, cid='report')
                ctx, pg = await page([old, e(2), e(3, n=0, cid='zero')], pat=False, extra=last)
                await pg.evaluate("sfcT.v036.edit('report')")
                await tap(pg, "#lfSpecies [data-s='Yellowtail']")
                same(f"a4_starts_at_one_{kept}", [await T(pg, '#lfCount'), await pg.evaluate("document.querySelector('#lfKept .on')?.dataset.k")], ['1', kept])
                await pg.evaluate(PUT, [dict(old, after='*', notes='Other copy')])
                await pg.click('#lfSave')
                await pg.wait_for_timeout(900)
                await pg.click('#lfAskOld')
                await pg.wait_for_timeout(900)
                check(f"a3_asks_before_a_newer_pick_is_replaced_{kept}", 'Another window' in await T(pg, '#lfAskT'), await T(pg, '#lfAskT'))
                await pg.click('#lfAskOld')
                await pg.wait_for_selector('#logForm', state='hidden', timeout=12000)
                stored = await logs(pg)
                r = stored['report']
                same(f"a3_conversion_wins_{kept}", [r.get(k) for k in ('species', 'obs', 'after', 'notes')], ['Yellowtail', None, None, 'Other copy'])
                same(f"a4_saved_one_{kept}", [r['count'], r['kept'], stored['zero']['count']], [1, kept, 0])
                await ctx.close()


        async def s_report_photo():
            ctx, pg = await page([dict(e(1, obs=True, cid='plain'), bait='Jig'), e(2)], pat=False,
                                 extra="localStorage.setItem('sfc.logLast', JSON.stringify({species:'Yellowtail', bait:'Iron', method:'Drift'}));")
            await pg.evaluate("sfcT.v036.edit('plain')")
            await tap(pg, '#lfAfter [data-a="*"]')
            await pg.fill('#lfBait', 'Plug')
            await pg.fill('#lfMethod', 'Troll')
            await pg.set_input_files('#lfPhoto', {"name": "sample.png", "mimeType": "image/png", "buffer": await pg.screenshot()})
            await pg.wait_for_selector('#lfThumb')
            await nobite(pg, '#lfNew')
            if await pg.is_visible('#lfAfterBox'):
                await save(pg)
                added = [r for k, r in (await logs(pg)).items() if k not in OURS and k != 'plain']
                same("a1_new_report_only_visible_fields", [[r['bait'], r['method'], r['photo']] for r in added], [['', '', None]])
            else:
                same("a1_new_catch_shows_its_photo", [await T(pg, '#lfTitle'), await pg.is_visible('#lfPhoto'), await pg.is_visible('#lfThumb')], ['Log a catch', True, True])
            await ctx.close()


        async def s_b_comparison():
            async def compare(fish, reports):
                ctx, pg = await page(fish + reports)
                return ctx, pg, await cards(pg)

            fish = spread(days(10, f=A))
            for i, r in enumerate(fish):
                if i < 8: r['cond']['sst']['f'] = B
            reports = spread([e(20+i, nb='Yellowtail', f=A) for i in range(10)])
            ctx, pg, c = await compare(fish, reports)
            check("b5_each_condition_is_shown_once", "Water 66 to 69°F" in c["different"] and "Water 63 to 66°F" not in c.get("alike", ""), c)
            check("b12_ten_and_ten_ends_with_luck", c["different"].endswith("With this few days, a gap like this can still be luck."), c["different"])
            await ctx.close()

            for i, r in enumerate(fish): r['cond']['sst']['f'] = A if i < 5 else (B if i < 8 else C)
            ctx, pg, c = await compare(fish, reports)
            expected = [["Water 63 to 66°F", "Yellowtail days", "5 of 10", False], ["Water 63 to 66°F", "No-bite days", "10 of 10", False]]
            rows = await bars(pg, "alike")
            check("b5_reverse_gap_has_its_own_heading_and_unhighlighted_bars", "more common on your no-bite days" in c.get("alike", "").lower() and all(r in rows for r in expected) and "Water 63 to 66°F" not in c["different"], [c, rows])
            check("b6_compared_heading_and_wording", c["different"].lower().startswith("your no-bite days compared nothing stands out yet nothing here was at least 5 days in 10 more common on your yellowtail days."), c["different"])
            check("b12_no_luck_without_a_fish_side_gap", all("a gap like this" not in t for t in c.values()), c)
            await shot(pg, "b-reverse-gap")
            await ctx.close()

            fish = spread([e(i, pos=None, f=None, cur=None) for i in range(10)])
            reports = spread([e(20+i, nb='Yellowtail', pos=None, f=None, cur=None) for i in range(10)])
            for r in fish + reports: r['cond'].pop('moon')
            ctx, pg, c = await compare(fish, reports)
            check("b6_no_comparable_readings_explained", c["different"].lower().startswith("your no-bite days compared nothing to compare yet too few of these days have a reading saved."), c["different"])
            check("b6_no_empty_comparison_bars", not await bars(pg, "different") and not await bars(pg, "alike"), c)
            await ctx.close()

            for n, m in [(15, 14), (14, 15), (15, 15)]:
                ctx, pg, c = await compare(spread(days(n)), spread([e(20+i, nb='Yellowtail', f=B) for i in range(m)]))
                check(f"b12_luck_at_{n}_{m}", ("With this few days, a gap like this can still be luck." in c["different"]) == (min(n, m) < 15), c["different"])
                await ctx.close()

        async def s_b_coverage():
            fish = spread([e(i, cur=None if i >= 9 else 'Uphill', filled=['sst'] if i < 3 else None) for i in range(12)])
            reports = spread([e(20+i, nb='Yellowtail', f=B if i < 10 else None, cur=None if i >= 8 else 'Downhill', filled=['sst'] if i < 10 else None) for i in range(12)])
            ctx, pg = await page(fish + reports)
            c = await cards(pg)
            check("b7_water_coverage_under_comparison", "Water is saved on 10 of these 12 no-bite days." in c["different"], c)
            check("b7_both_late_counts", "Filled in later from past records: water on 3 days." in c["different"] and "Filled in later from past records on your no-bite days: water on 10 days." in c["different"], c)
            check("b7_both_sides_with_too_few_readings", all(s in c.get("alike", "") for s in ("Current is saved on 9 of these 12 yellowtail days, too few to compare.", "Current is saved on 8 of these 12 no-bite days, too few to compare.")), c)
            await more(pg)
            c = await cards(pg)
            check("b7_all_counts_says_how_many_water_readings_were_saved", "Saved on 10 of your 12 no-bite days." in c["water"], c["water"])
            check("b7_all_counts_preserves_both_bar_denominators", ["", "66 to 69°F", "10 of 10", False] in await bars(pg, "water") and ["", "63 to 66°F", "12 of 12", False] in await bars(pg, "water"), await bars(pg, "water"))
            await shot(pg, "b-saved-readings")
            await ctx.close()

        async def s_c_reading_counts():
            fish = spread(days(20, f=A))
            reports = spread([e(30+i, nb='Yellowtail', f=B) for i in range(20)])

            def with_readings(yes, no, current):
                for es, n, water in ((fish, yes, A), (reports, no, B)):
                    for i, r in enumerate(es):
                        if i < n: r['cond']['sst'] = {'f': water}
                        else: r['cond'].pop('sst', None)
                        if i < current: r['cond']['cur'] = {'word': 'Uphill', 'kn': .5, 'dir': 320, 'comp': 'NW'}
                        else: r['cond'].pop('cur', None)
                for i, r in enumerate(reports):
                    r['cond']['filled'] = {k: {'src': src} for k, src, stop in [('sst','mur',min(no,10)), ('cur','radar',min(current,12))] if i < stop}

            luck = "With this few days, a gap like this can still be luck."
            with_readings(10, 20, 20)
            ctx, pg = await page(fish + reports)
            for yes, no, current in [(10, 20, 20), (20, 10, 20), (15, 15, 10)]:
                if yes != 10:
                    with_readings(yes, no, current)
                    await pg.evaluate(PUT, fish + reports)
                    await pg.evaluate("window.dispatchEvent(new Event('pageshow'))")
                    await pg.wait_for_function("""([yes,no]) => {
                        const b = [...document.querySelectorAll('#hlogPat [data-pc="different"] .hlpr b')];
                        return b.length === 2 && b[0].textContent === yes + ' of ' + yes && b[1].textContent === '0 of ' + no;
                    }""", arg=[yes,no])
                c = await cards(pg)
                d = c['different']
                check(f"c_reading_luck_{yes}_{no}", (luck in d) == (min(yes,no) < 15), d)
                same(f"c_reading_luck_only_on_different_{yes}_{no}", [key for key, card in c.items() if luck in card], ['different'] if min(yes,no) < 15 else [])
                if yes == 10:
                    late = "Filled in later from past records on your no-bite days: water on 10 days, current on 12 days."
                    check("c_no_bite_readings_name_the_source_without_fish_days_copy", late in d and "Filled in later from past records:" not in d, d)
                    await pg.locator('[data-pc="different"]').scroll_into_view_if_needed()
                    await shot(pg, "c-reading-coverage-and-luck")
            await ctx.close()

        async def s_b_empty():
            for log, n in [(None, 0), ([e(1, obs=True)], 0), ([e(1, nb='Yellowtail'), e(2, obs=True)], 1), ([e(1, nb='Yellowtail'), e(2, nb='*'), e(2, h=(9,0), nb='*')], 2)]:
                ctx, pg = await page(log, pat=False)
                same(f"b8_title_{n}", await T(pg, '#hlogEmpty h2'), "No catches yet" if n else "Your log is empty")
                msg = f"{n} no-bite {'day' if n == 1 else 'days'} saved. See {'it' if n == 1 else 'them'} in Patterns."
                same(f"b8_saved_days_{n}", msg in await T(pg, '#hlogEmpty'), bool(n))
                same(f"b8_empty_actions_{n}", await pg.locator('#hlogEmpty button').evaluate_all("(bs) => bs.map(b => b.dataset.act)"), ["new", "nobite", "restore"])
                await patterns(pg)
                same(f"b8_pattern_count_{n}", msg.split(" See")[0] in (await cards(pg)).get("early", ""), bool(n))
                if n == 0 and log:
                    check("c15_reports_alone_can_still_be_listed", await pg.is_visible('#hlogPat [data-pm]'))
                    await more(pg)
                    check("c15_reports_only_list_opens", "other reports" in (await cards(pg)).get("nbdays", "").lower(), await cards(pg))
                if n == 2: await shot(pg, "b-only-reports")
                await ctx.close()
            ctx, pg = await page(days(3) + [e(20, nb='Yellowtail')])
            check("b8_count_with_fewer_than_ten_fish_days", "1 no-bite day saved." in (await cards(pg))["early"], await cards(pg))
            await ctx.close()

        async def s_b_markers():
            for after, patch in [('Yellowtail', None), ('*', None), (None, None), ('*', OFF)]:
                ctx, pg = await page([e(1, nb=after, obs=True)], pat=False, patch=patch)
                await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded")
                await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
                await pg.evaluate("void sfcT.mapNow.setView([32.80, -117.32], 13, {animate: false})")
                await tap(pg, '#map .ck')
                await pg.wait_for_selector('#hlogDetail:not([hidden])')
                rows = await pg.locator('#hlogDetail dt').evaluate_all("(ds) => ds.filter(d => d.textContent === 'After').map(d => d.nextElementSibling.textContent)")
                same(f"b9_marker_title_and_after_{after}_{bool(patch)}", [await pg.text_content('#hlogDetail h2'), rows],
                     ['No bites', ['Anything that bites' if after == '*' else after]] if after and not patch else ['Conditions only', []])
                await ctx.close()

        async def s_b_new_catch():
            old = e(1, nb='Yellowtail', cid='report', seen={'f': 66.0})
            ctx, pg = await page([old, e(2)], pat=False)
            await pg.evaluate("sfcT.v036.edit('report')")
            await pg.wait_for_selector('#logForm:not([hidden])')
            await tap(pg, '#lfAfter [data-a="*"]')
            await pg.fill('#lfNotes', 'New notes')
            await pg.fill('#lfSeenF', '67.5')
            await tap(pg, '#lfSeenCur [data-v=downhill]')
            await pg.fill('#lfTime', '2026-12-05T07:20')
            await pg.dispatch_event('#lfTime', 'change')
            await tap(pg, '#lfMove')
            await tap(pg, '#lfWays [data-way=type]')
            await pg.fill('#lfLL', '33.29, -118.27')
            await pg.click('#lfLLUse')
            await nobite(pg, '#lfNew')
            same("b10_new_form_has_no_selection", [await T(pg, '#lfTitle'), await pg.is_visible('#lfSpecies'), await pg.is_visible('#lfAfterBox'), await pg.locator('#lfSpecies .on').count()], ['Log a catch', True, False, 0])
            same("b10_changed_notes_time_and_observations_follow", [await pg.input_value(k) for k in ('#lfNotes', '#lfTime', '#lfSeenF')], ['New notes', '2026-12-05T07:20', '67.5'])
            if await pg.is_visible('#lfSpecies'):
                await tap(pg, "#lfSpecies [data-s='Yellowtail']")
                await save(pg)
                got = await logs(pg)
                same("b10_original_report_stays", got['report'], old)
                r = next(r for k, r in got.items() if k != 'report' and k not in OURS)
                same("b10_new_catch_keeps_changed_place_and_observations", [r.get(k) for k in ('species','obs','after','lat','lon','seen')], ['Yellowtail', None, None, 33.29, -118.27, {'f': 67.5, 'cur': 'downhill'}])
            await ctx.close()

        async def s_b_two_conversions():
            async def edit_report(pg):
                await pg.evaluate("sfcT.v036.edit('report')")
                await pg.wait_for_selector('#logForm:not([hidden])')
            async def confirm(pg):
                await pg.click('#lfSave')
                await pg.wait_for_selector('#lfAskOld')
                await pg.wait_for_timeout(900)
                await pg.click('#lfAskOld')
                await pg.wait_for_function("() => document.querySelector('#logForm').hidden || /Another window/.test(document.querySelector('#lfAskT').textContent)")
                if await pg.is_hidden('#logForm'): return False
                await pg.wait_for_timeout(900)   # the other copy changed the same thing: asked once more
                await pg.click('#lfAskOld')
                await pg.wait_for_selector('#logForm', state='hidden', timeout=12000)
                return True
            fields = ('species', 'count', 'kept', 'size', 'obs', 'after')
            for case in ('different', 'same', 'changed', 'size_only'):
                ctx, first = await page([e(1, obs=True, cid='report'), e(2)], pat=False,
                                        extra="localStorage.setItem('sfc.logLast',JSON.stringify({species:'Yellowtail',kept:'kept'}));")
                second = await ctx.new_page()
                await second.clock.set_system_time(FIX)
                await second.route("**/sw.js", lambda r: r.abort())
                await second.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
                await second.goto(BASE + "index.html", wait_until="domcontentloaded")
                await second.wait_for_selector("body[data-ready='1']", timeout=60000)
                await edit_report(first); await edit_report(second)
                await tap(first, "#lfSpecies [data-s='Bonito']")
                for _ in range(2): await tap(first, '#lfStep [data-d="1"]')
                await tap(first, '#lfKept [data-k="released"]')
                await first.fill('#lfSize', '7')
                await first.fill('#lfNotes', 'First note')
                await confirm(first)
                r = (await logs(first))['report']
                same(f"b_conversion_first_{case}", [r.get(k) for k in fields], ['Bonito', 3, 'released', {'v': 7, 'u': 'lb'}, None, None])
                await tap(second, f"#lfSpecies [data-s={'Yellowtail' if case == 'different' else 'Bonito'}]")
                if case == 'changed':
                    await tap(second, '#lfStep [data-d="1"]')
                    await tap(second, '#lfKept [data-k="both"]')
                if case in ('changed', 'size_only'):
                    await second.fill('#lfSize', '12')
                    await tap(second, '#lfUnit [data-u="in"]')
                same(f"b_conversion_asks_only_when_something_would_be_replaced_{case}", await confirm(second), case != 'same')
                r = (await logs(second))['report']
                want = {'different': ['Yellowtail', 1, 'kept', None],
                        'same': ['Bonito', 3, 'released', {'v': 7, 'u': 'lb'}],
                        'changed': ['Bonito', 2, 'both', {'v': 12, 'u': 'in'}],
                        'size_only': ['Bonito', 3, 'released', {'v': 12, 'u': 'in'}]}[case]
                same(f"b_conversion_second_{case}", [r.get(k) for k in fields], want + [None, None])
                same(f"b_conversion_keeps_other_edits_{case}", r['notes'], 'First note')
                await ctx.close()



        async def s_c_list():
            es = days(10) + [e(0, nb='Yellowtail', h=(6,30), cid='caught'), e(21, nb='Yellowtail', h=(7,0), cid='nb7'),
                            e(21, nb='Yellowtail', h=(8,0), cid='nb8'), e(20, obs=True, cid='plain')]
            ctx, pg = await page(es)
            c = await cards(pg)
            check("c14_sentence_names_the_selected_fish", "Log 10 no-bite days after yellowtail and it compares them." in c["nobite"], c)
            await pick(pg, '*')
            check("c14_all_fish_keeps_the_existing_sentence", "Log 10 no-bite days and it compares them." in (await cards(pg))["nobite"], await cards(pg))
            await more(pg)
            b = '#hlogPat [data-pc="nbdays"]'
            sections = await pg.locator(b + ' ul').evaluate_all("(ls) => ls.map(l => [l.previousElementSibling.textContent,[...l.querySelectorAll('[data-ne]')].map(b => b.dataset.ne)])")
            same("c14_plain_reports_have_a_separate_heading", sections, [['Your no-bite days', ['caught','nb8','nb7']], ['Other reports', ['plain']]])
            check("c14_caught_that_day_and_plain_report_are_explained", "You caught one that day, so it isn’t counted" in await T(pg, b) and "No fish picked, so it isn’t counted" in await T(pg, b), await T(pg, b))
            for hour in (7,8):
                sel = f'{b} [data-ne="nb{hour}"]'
                name = await pg.locator(sel).get_attribute('aria-label')
                check(f"c14_{hour}_time_and_fish_in_edit_name", f'{hour}:00 AM' in name and 'Yellowtail' in name and 'Nov 15' in name, name)
                check(f"c14_{hour}_time_in_row", f'{hour}:00 AM' in await T(pg, f'li:has({sel.split(" ")[-1]})'), await T(pg,b))
            await pg.locator(b).scroll_into_view_if_needed()
            await shot(pg, "c-report-list"); await ctx.close()

        async def s_c_counts():
            fish = spread([e(i, f=A if i < 5 else B) for i in range(10)])
            reports = spread([e(20+i, nb='Yellowtail', f=C) for i in range(10)])
            ctx, pg = await page(fish + reports)
            heads = [r[0] for r in await bars(pg, 'different')]
            same("c15_tied_water_gaps_both_show", heads, ['Water 63 to 66°F'] * 2 + ['Water 66 to 69°F'] * 2)
            check("c15_weaker_reverse_heading_stays_off_the_different_card", "more common on your no-bite days" not in (await cards(pg))['different'].lower())
            await ctx.close()

        async def s_c_long():
            long = "WWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW"
            async def text_125(pg, selector):
                await pg.locator(selector).evaluate_all("""els => {
                    const sizes = els.map(e => parseFloat(getComputedStyle(e).fontSize));
                    els.forEach((e, i) => e.style.setProperty('font-size', (sizes[i] * 1.25) + 'px', 'important'));
                }""")
            async def fits(pg, sel, container):
                return await pg.evaluate("""([sel, owner]) => {
                    const e = document.querySelector(sel);
                    if (!e) return false;
                    const b = e.closest(owner).getBoundingClientRect();
                    const r = document.createRange(); r.selectNodeContents(e);
                    const s = e.getBoundingClientRect();
                    return [...r.getClientRects()].every(q => q.left >= Math.max(b.left,s.left) - 1 && q.right <= Math.min(b.right,s.right,innerWidth) + 1);
                }""", [sel, container])
            fish = spread(days(10, sp=long, bait=long))
            es = fish + [e(20, nb=long, cid='long')]
            ctx, pg = await page(es, vp=(320,844))
            for w in (320,390):
                if w == 390:
                    await pg.set_viewport_size({"width": w, "height": 844})
                    await patterns(pg)
                    await more(pg)  # close the counts from the first pass
                await text_125(pg, "#hlogPat .hlogchip, #hlogPat .hlsec")
                check(f"c16_long_pattern_chip_fits_{w}", await fits(pg, f'[data-pf="{long}"]', '.hlpchips'))
                check(f"c16_long_card_text_fits_{w}", await fits(pg, '[data-pc="shared"] .hlsec', '.hlpc'))
                await more(pg)
                await text_125(pg, '#hlogPat .hlprl')
                check(f"c16_long_bar_label_fits_{w}", await fits(pg, '[data-pc="bait"] .hlprl', '.hlpr'))
                await pg.locator('[data-pc="bait"]').scroll_into_view_if_needed()
                await shot(pg, f'c-long-counts-{w}')
                await tap(pg,'.hlogtabs [data-lt=catches]')
                await nobite(pg)
                await text_125(pg, '#lfAfter button')
                check(f"c16_long_form_chip_fits_{w}", await fits(pg, f'[data-a="{long}"]', '#lfAfter'))
                await shot(pg, f'c-long-form-{w}')
                await pg.click('#lfClose')
            await ctx.close()

        async def s_c_legacy():
            for enabled in (True,False):
                es = [e(i, f=A, tide=None, size=10+i, seen={'f': B}, n='3') for i in range(10)]
                ctx, pg = await page(es, patch=None if enabled else OFF)
                if enabled:
                    c = await cards(pg)
                    check("c17_text_counts_sum_in_patterns", "30 fish on 10 days." in c['shared'], c['shared'])
                    await more(pg)
                c = await cards(pg)
                group = "66 to 69°F" if enabled else "63 to 66°F"
                check(f"c17_sizes_water_days_switch_{enabled}", group in c.get('size',''), c.get('size'))
                if enabled:
                    await pg.evaluate("id => sfcT.v036.edit(id)", es[0]["id"])
                    await tap(pg, '#lfStep [data-d="1"]')
                    same("c17_edit_increments_a_text_count_numerically", await T(pg, '#lfCount'), '4')
                await ctx.close()


        async def s_d_copies():   # (the question itself: tools/test_two_tab_save.py)
            asked = "() => document.querySelector('#logForm').hidden || !document.querySelector('#lfAsk').hidden"
            ctx, pg = await page([e(1, cid='fish')], pat=False)
            await pg.evaluate("sfcT.v036.edit('fish')")
            other = await ctx.new_page()
            await other.goto(BASE + 'licenses.html')
            newer = dict(e(1, nb='Halibut', cid='fish'), notes='Another note')
            await other.evaluate(PUT, [newer])
            await pg.wait_for_timeout(700)
            await tap(pg, '#lfStep [data-d="1"]')
            await pg.click('#lfSave')
            await pg.wait_for_function(asked)
            ask = await T(pg, '#lfAskT')
            check('d1_asks_before_replacing_a_no_bite_day', 'Another window changed this report' in ask, ask)
            same('d1_another_copy_is_unchanged_until_confirmed', (await logs(other))['fish'], newer)
            if ask:
                await pg.wait_for_timeout(900)  # past the double tap guard
                latest = dict(newer, after='Bonito')
                await other.evaluate(PUT, [latest])
                await pg.click('#lfAskOld')
                await pg.wait_for_timeout(500)
                await pg.wait_for_function(asked)
                check('d1_a_different_target_needs_its_own_answer', 'Another window' in await T(pg, '#lfAskT'), await T(pg, '#lfAskT'))
                same('d1_the_new_target_stays', (await logs(other))['fish'], latest)
                await pg.wait_for_timeout(900)
                await pg.click('#lfAskOld')
                await pg.wait_for_selector('#logForm', state='hidden')
                r = (await logs(other))['fish']
                same('d1_confirmed_catch_keeps_other_edits', [r.get(k) for k in ('species','count','obs','after','notes')], ['Yellowtail',2,None,None,'Another note'])
            await done(ctx, pg, 'd1')

        async def s_d_off():
            ctx, pg = await page([e(1, nb='Bonito', cid='report'), e(2)], patch=OFF, pat=False)
            await pg.evaluate("sfcT.v036.edit('report')")
            await pg.fill('#lfNotes', 'First edit')
            await save(pg)
            same('d2_notes_keep_the_target', (await logs(pg))['report'].get('after'), 'Bonito')
            await pg.evaluate("sfcT.v036.edit('report')")
            await tap(pg, '#lfSpecies [data-s="Yellowtail"]')
            same('d2_shows_one_fish', await T(pg, '#lfCount'), '1')
            await pg.click('#lfSave')
            await pg.wait_for_selector('#lfAskOld')
            await pg.wait_for_timeout(900)
            await pg.click('#lfAskOld')
            await pg.wait_for_selector('#logForm', state='hidden')
            r = (await logs(pg))['report']
            same('d2_saves_one_fish', [r.get(k) for k in ('species','count','kept','obs','after','notes')], ['Yellowtail',1,'kept',None,None,'First edit'])
            await done(ctx, pg, 'd2')

        async def s_d_charts():   # the satellite chart is usually a day behind, two in the morning: those count. One from 3 or more days before (an outage) doesn't
            day = lambda x, back: (datetime.datetime.fromisoformat(x['t'].replace('Z', '+00:00')).astimezone(LA).date() - datetime.timedelta(days=back)).isoformat()
            fish = days(12)
            for i, x in enumerate(fish): x['cond']['sst']['day'] = day(x, [0, 1, 2, 2, 1, 1, 1, 1, 1, 1, 3, 40][i])
            ctx, pg = await page(fish)
            c = await cards(pg)
            check('d3_yesterdays_chart_counts', 'Water 63 to 66°F Yellowtail days 10 of 10' in c['shared'], c['shared'])
            check('d3_an_old_chart_is_left_out_and_said', 'On 2 days the water chart was 3 or more days old, so that reading isn’t counted.' in c['shared'], c['shared'])
            fish[11]['seen'] = {'f': B}
            await pg.evaluate(PUT, fish); await pg.evaluate("window.dispatchEvent(new Event('pageshow'))"); await pg.wait_for_timeout(500)
            c = await cards(pg)
            check('d3_what_the_angler_saw_counts_whatever_the_chart', '10 of 11' in c['shared'] and 'On 1 day the water chart' in c['shared'], c['shared'])
            await done(ctx, pg, 'd3')

        async def s_d_early():
            ctx, pg = await page(days(3) + [e(1, nb='Yellowtail'), e(5, nb='Yellowtail'), e(6, nb='Bonito')])
            early = (await cards(pg))['early'].lower()
            check('d4_says_how_many_count_for_this_fish', '3 no-bite days saved. 1 counts for yellowtail.' in early, early)
            await done(ctx, pg, 'd4')

        async def s_d_target():
            ctx, pg = await page(days(2), pat=False)
            await nobite(pg, at=None)
            await tap(pg, '#lfAfter [data-a="Yellowtail"]')
            await pg.click('#lfSave')
            await tap(pg, '#lfAfter [data-other]')
            await pg.evaluate("a => __geo.go(...a)", list(HERE))
            check('d5_empty_target_help_stays_by_the_box', 'Type what you were after' in await T(pg, '#lfAfterNote'), await T(pg, '#lfAfterNote'))
            await pg.fill('#lfAfterOther', 'Bonito')
            check('d5_clears_help_when_filled', 'Type what you were after' not in await T(pg, '#lfAfterNote'), await T(pg, '#lfAfterNote'))
            await done(ctx, pg, 'd5')

        async def s_d_notes():
            initial = e(1, cid='catch')
            ctx, pg = await page([initial], pat=False)
            await pg.evaluate("sfcT.v036.edit('catch')")
            await pg.fill('#lfNotes', 'Edited here')
            newer = dict(initial, notes='Edited there')
            await pg.evaluate(PUT, [newer])
            await pg.click('#lfSave')
            await pg.wait_for_function("() => document.querySelector('#logForm').hidden || !document.querySelector('#lfAsk').hidden")
            check('d1_asks_about_overlapping_notes', 'Another window' in await T(pg, '#lfAskT'), await T(pg, '#lfAskT'))
            same('d1_leaves_saved_notes_in_place', (await logs(pg))['catch']['notes'], 'Edited there')
            await done(ctx, pg, 'd1_notes')

        async def s_e_hidden():   # Hide my stuff (0.36.87): nothing here may count or name what they logged, and one tap shows it all again
            es = spread(days(10, sp='Cabezon')) + [e(20 + i, nb='Opaleye', f=B) for i in range(3)]
            chips = "[...document.querySelectorAll('#lfAfter button')].map(b => b.innerText.trim())"
            for hide in (False, True):
                ctx, pg = await page(es, hide=hide, pat=False); await pg.evaluate("document.querySelector('#hlogNoBite').click()"); await pg.evaluate("a => __geo.go(...a)", list(HERE)); await pg.wait_for_timeout(900)
                got = await pg.evaluate(chips); check(f"e1_the_form_{'offers_no_fish_from_the_hidden_log' if hide else 'offers_the_fish_they_log'}", len(got) >= 5 and [x in got for x in ('Cabezon', 'Opaleye')] == [not hide] * 2, got)
                if hide:
                    await tap(pg, '#lfAfter [data-a="Yellowtail"]'); await save(pg); same("e1_it_still_saves", [x["after"] for k, x in (await logs(pg)).items() if k not in OURS], ["Yellowtail"])
                    check("e1_and_stays_hidden", await pg.evaluate("JSON.parse(localStorage.getItem('sfc.state')).hide") is True and not re.search("cabezon|opaleye", await T(pg, '#hlog'), re.I), await T(pg, '#hlog'))
                await done(ctx, pg, f"e1_{hide}")
            ctx, pg = await page(es); check("e2_patterns_show", "cabezon" in (await T(pg, '#hlogPat')).lower(), None)
            await pg.evaluate("document.querySelector('#hideBtn').click()"); await pg.wait_for_timeout(700); t = await T(pg, '#hlogPat')
            check("e2_hidden_while_open", "Nothing was deleted" in t and not re.search(r"cabezon|opaleye|no-bite|\d+ of \d+", t, re.I), t); same("e2_no_cards", list(await cards(pg)), [])
            await tap(pg, '#hlogPat [data-act="show"]'); await pg.wait_for_timeout(700); c = await cards(pg); check("e2_one_tap_brings_them_back", "10 of 10" in c.get("shared", "") and "You have 3 so far." not in c.get("nobite", "") and "nobite" in c, c); await done(ctx, pg, "e2")

        async def run(f, *a):
            k = "_".join([f.__name__, *a])
            if PARTS and k not in PARTS and f.__name__ not in PARTS: return
            try: await f(*a)
            except Exception as x: check(f"{k}_ran_to_its_end", False, [str(x)[:300], [t.lineno for t in __import__('traceback').extract_tb(x.__traceback__) if 'test_catch' in t.filename]])
        todo = [(s_picture,), (s_early,), (s_one,), (s_quarter,), (s_vote,), (s_readings,), (s_names,), (s_against,), (s_which,), (s_form,), (s_form2,), (s_nogps,), (s_edit,), (s_all,), (s_backup,), *((s_look, k) for k in LOOKS), (s_narrow,), (s_off,), (s_gaps,), (s_gaps2,), (s_report_fields,), (s_target_wait,), (s_report_copies,), (s_report_count,), (s_report_photo,), (s_b_comparison,), (s_b_coverage,), (s_b_empty,), (s_b_markers,), (s_b_new_catch,), (s_b_two_conversions,), (s_c_list,), (s_c_counts,), (s_c_long,), (s_c_legacy,), (s_c_reading_counts,)]
        todo.extend([(s_d_copies,), (s_d_off,), (s_d_charts,), (s_d_early,), (s_d_target,), (s_d_notes,), (s_e_hidden,)])
        q = asyncio.Semaphore(3)
        async def turn(j):
            async with q: await run(*j)
        await asyncio.gather(*(turn(j) for j in todo)); await b.close()
    print(f"{passes} passed, {len(fails)} failed")
    if fails: print(f"FAILED: {fails}"); sys.exit(1)

asyncio.run(main())
