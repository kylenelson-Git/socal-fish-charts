"""Fixes from the live review of v0.36.12 (Dec 15), one check group per item:
  1. the map readout's buttons never show raw code: no "${" in any button (the group button sat in a single-quoted string), and no
     single- or double-quoted string in web/*.js holds "${" (it would print as-is);
  2. a bait report from an earlier day says its day: "yesterday 7:30 PM", "Sun 7:05 AM" within a week, "Dec 2" past that, plain "8:16 AM" today
     (Plan's Today list, the trip plan's words and the Plan page card all use baitWhen; the bait card says "As of yesterday 7:30 PM");
  9. at 320x640 on the Map with Temps on and a NOAA outage notice: the notice is one tappable line that opens in full, the map keeps at least half
     the screen above the bar without Sea height (43.5% with its row, losing at most 58 px), and the "Temperature" / "Water color" labels neither overlap nor overflow their buttons;
 12. offline, when the Chart layer's tiles fail, a line says the chart isn't saved on this phone;
 13. a spot inside a bay (Mission Bay's Fiesta Bay, South San Diego Bay) says "Bay: tide sets the flow" instead of the ocean radar's current,
     in the spot list and when its water is tapped; an ocean spot keeps its current;
 15a. the NWS zone forecast's issue time: one 1 hour or more in the future that is in the past 12 hours earlier is the feed's AM/PM slip and is shown
     12 hours earlier ("3:30 PM" read at 12:15 PM shows "3:30 AM"); one in the past is shown as given;
 15b. Log catch from a tapped spot says "the spot you tapped", never "center of the map (no GPS fix)".
 16. a two-finger zoom on the map stops at its closest and farthest zoom while the fingers are still moving (Kyle, Dec 22: zoomed in really
     close, the map went to a blur and jumped back out when let go); a zoom inside the limits still follows the fingers;
(Item 3, Home's Current cell age, is covered by tools/test_home_aging.py.)
    python3 tools/run_gate.py --only test_live_review.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_live_review.py)"""
import asyncio, datetime, glob, json, os, re, sys, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
HERE = os.path.dirname(os.path.abspath(__file__))
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the gate's clock: 12:15 PM in San Diego on Fri Dec 11
OUT = os.environ.get('BAIT_SHOTS', '/tmp/live-review'); os.makedirs(OUT, exist_ok=True)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())

# ---- 1, static: a rough JavaScript reader (comments, regular expressions and nested template literals skipped) that lists every
# '...' or "..." string holding "${"
IDR = re.compile(r'[A-Za-z_$][\w$]*')
def quoted_dollar(src):
    out, i, n, stack, depth, line, prev = [], 0, len(src), [], 0, 1, ''
    def template(i, line):
        while i < n:
            d = src[i]
            if d == '\\': i += 2; continue
            if d == '\n': line += 1
            if d == '`': return i + 1, line
            if d == '$' and src[i + 1:i + 2] == '{': stack.append(depth); return i + 2, line
            i += 1
        return i, line
    while i < n:
        c = src[i]
        if c == '\n': line += 1
        if stack and c == '}' and depth == stack[-1]:
            stack.pop(); i, line = template(i + 1, line); prev = 'x'; continue
        if c == '{': depth += 1
        elif c == '}': depth -= 1
        if src.startswith('//', i): j = src.find('\n', i); i = j if j >= 0 else n; continue
        if src.startswith('/*', i): j = src.find('*/', i); line += src[i:j].count('\n'); i = j + 2; continue
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n':
                j += 2 if src[j] == '\\' else 1
            if '${' in src[i:j + 1]: out.append((line, src[i:j + 1][:100]))
            i = j + 1; prev = 'x'; continue
        if c == '`': i, line = template(i + 1, line); prev = 'x'; continue
        if c == '/' and re.match(r'[(,=:\[!&|?{};+\-*%<>~^]$|return$|typeof$|^$', prev):
            j, cls = i + 1, False
            while j < n and src[j] != '\n':
                d = src[j]
                if d == '\\': j += 2; continue
                if d == '[': cls = True
                elif d == ']': cls = False
                elif d == '/' and not cls: break
                j += 1
            i = j + 1; prev = 'x'; continue
        if not c.isspace():
            m = IDR.match(src, i)
            if m: prev = m.group(0); i = m.end(); continue
            prev = c
        i += 1
    return out

STATE = {"port": 2}   # Mission Bay
NWS_UPDATED = {'v': '2026-12-11T15:30:00-08:00'}   # 3 h 15 min after the clock: the feed's AM/PM slip for 3:30 AM
def zone_forecast():
    return json.dumps({'properties': {'updated': NWS_UPDATED['v'], 'periods': [{'name': 'This Afternoon', 'detailedForecast': 'W wind 5 to 10 kt. Seas 2 to 3 ft.'},
                                                                              {'name': 'Tonight', 'detailedForecast': 'NW wind 10 kt. Seas 3 ft.'}]}})
def bait_body():
    d = json.load(urllib.request.urlopen(BASE + "data/bait.json"))
    for b in d['barges']:
        if b['id'] == 'mb': b.update(asof='12/10 - 7:30p', asofIso='2026-12-10T19:30:00-08:00')   # 16 h 45 min before the clock: yesterday
    return json.dumps(d)

ROWS = """(() => { const r = s => [...document.querySelectorAll(s)].map(b => { const x = b.getBoundingClientRect(); return { t: b.innerText.trim(), l: x.left, r: x.right, top: x.top, b: x.bottom, sw: b.scrollWidth, cw: b.clientWidth }; });
  const bar = document.querySelector('#dayBar').getBoundingClientRect(), top = document.querySelector('#top').getBoundingClientRect(), n = document.querySelector('#tbNote'), nr = n.getBoundingClientRect();
  return { ov: r('#ovPick button'), src: r('#srcPick button'), barTop: bar.top, barH: bar.height, topBottom: top.bottom, vh: innerHeight, vw: innerWidth,
    note: { warn: n.classList.contains('warn'), open: n.classList.contains('open'), h: nr.height, lh: parseFloat(getComputedStyle(n).lineHeight) || 16, t: n.innerText, role: n.getAttribute('role'), exp: n.getAttribute('aria-expanded') },
    tab: (document.querySelector('.tabs .on') || {}).dataset ? document.querySelector('.tabs .on').dataset.tab : null, sheet: document.querySelector('#sheet').dataset.state, page: (p => !!p && !p.hidden)(document.querySelector('#hpage')) }; })()"""

async def main():
    # ---- 1, static
    bad = [(os.path.basename(f), l, s) for f in sorted(glob.glob(os.path.join(HERE, '..', 'web', '*.js'))) for l, s in quoted_dollar(open(f, encoding='utf-8').read())]
    check("1_no_quoted_string_in_web_js_holds_a_template_placeholder", not bad, bad[:5])
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=STATE, extra='', offline_ok=False):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1');" + seed(state=state) + seed(ver="0.31.0", portSet=1) + extra + " } catch (e) {}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            nws = lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=zone_forecast())
            async def route_all(r):
                u = r.request.url
                if re.match(r'https://api\.weather\.gov/zones/coastal/[^/]+/forecast', u): await nws(r)
                elif u.startswith('https://api.weather.gov/alerts/active'): await r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({'type': 'FeatureCollection', 'updated': FIX.isoformat(), 'features': []}))
                elif u.startswith(BASE): await r.continue_()
                else: await r.abort()
            await pg.route('**/*', route_all)
            body = bait_body()
            await pg.route("**/data/bait.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=body))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(1500)
            return ctx, pg, errs
        async def poll(pg, js, ms=8000):
            v = None
            for _ in range(ms // 250):
                v = await pg.evaluate(js)
                if v: return v
                await pg.wait_for_timeout(250)
            return v

        # ---- 1. the readout's buttons, with a group relay set (the button that showed "${TELL}")
        ctx, pg, errs = await page(extra=seed(crewApi='https://relay.example.test'))
        await pg.evaluate("sfcT.num.tap(32.70, -117.40); 0"); await pg.wait_for_timeout(400)
        rb = await pg.evaluate("[...document.querySelectorAll('#readout button')].map(b => b.innerText.trim() + ' ' + (b.getAttribute('aria-label') || ''))")
        check("1_readout_buttons_never_show_a_template_placeholder", rb and not any('${' in x for x in rb), rb)
        check("1_the_group_button_says_its_name", any(re.search(r'Tell (my group|friends or groups)', x) for x in rb), rb)

        # ---- 15b. Log catch from the tapped spot
        await pg.evaluate("document.querySelector('#logIt').click()"); await pg.wait_for_timeout(500)
        pos = await pg.evaluate("(document.querySelector('#lfPos') || {}).innerText || ''")
        check("15b_log_catch_from_a_tapped_spot_says_the_spot_you_tapped", 'the spot you tapped' in pos and 'center of the map' not in pos, pos)
        await pg.evaluate("document.querySelector('#logForm').hidden = true; 0")

        # ---- 13a. no current data at all (currents.json missing): the bay still says the tide sets the flow, the ocean has nothing to say
        ctx2, pg2, errs2 = await page()
        await pg2.evaluate("sfcT.lr.noCur(); 0")
        await pg2.evaluate("sfcT.num.tap(32.783, -117.222); 0"); await pg2.wait_for_timeout(400)
        nb = await pg2.evaluate("(document.querySelector('#rdCur') || {}).innerText || ''")
        check("13_with_no_current_data_a_tapped_bay_still_says_the_tide_sets_the_flow", 'Bay: tide sets the flow' in nb, nb)
        await ctx2.close()

        # ---- 13. bays: the tapped water and the spot list
        await pg.evaluate("sfcT.num.tap(32.783, -117.222); 0"); await pg.wait_for_timeout(400)   # Fiesta Bay, inside Mission Bay
        cur = await pg.evaluate("(document.querySelector('#rdCur') || {}).innerText || ''")
        check("13_tapped_water_inside_mission_bay_says_the_tide_sets_the_flow", 'Bay: tide sets the flow' in cur and not re.search(r'uphill|downhill|\d kn', cur, re.I), cur)
        await pg.evaluate("sfcT.num.tap(32.85, -117.30); 0"); await pg.wait_for_timeout(400)   # La Jolla, open ocean
        cur2 = await pg.evaluate("(document.querySelector('#rdCur') || {}).innerText || ''")
        check("13_tapped_ocean_water_keeps_the_radar_current", cur2 and 'Bay:' not in cur2 and re.search(r'kn|no radar', cur2), cur2)
        sl = await pg.evaluate("[...document.querySelectorAll('#spotList li')].map(li => li.innerText.replace(/\\s+/g, ' ').trim())")
        fiesta = next((x for x in sl if 'Fiesta Bay' in x), ''); south = next((x for x in sl if 'South Bay flats' in x), ''); ljc = next((x for x in sl if 'La Jolla Canyon' in x), '')
        check("13_spot_list_bay_spots_say_the_tide_sets_the_flow", 'Bay: tide sets the flow' in fiesta and 'Bay: tide sets the flow' in south and 'current ' not in fiesta.lower() and 'current ' not in south.lower(), [fiesta, south])
        check("13_spot_list_ocean_spot_keeps_its_current", 'Current ' in ljc and 'Bay:' not in ljc, ljc)   # (its own line, with a capital, since the list became a page: Dec 23)

        # ---- 2. bait times
        hook = await pg.evaluate("""(() => { const L = sfcT.lr; if (!L) return null; const w = iso => L.baitWhen({ asofIso: iso }), a = iso => L.baitAsof({ asofIso: iso });
          return { today: w('2026-12-11T08:16:00-08:00'), yest: w('2026-12-10T19:30:00-08:00'), yestEarly: w('2026-12-10T06:05:00-08:00'), week: w('2026-12-06T07:05:00-08:00'), old: w('2026-12-02T09:00:00-08:00'),
            cardYest: a('2026-12-10T19:30:00-08:00'), cardWeek: a('2026-12-06T07:05:00-08:00'), cardToday: a('2026-12-11T08:16:00-08:00') }; })()""")
        check("2_bait_time_today_is_the_clock_alone", hook and hook['today'] == '8:16 AM', hook)
        check("2_bait_time_from_yesterday_says_yesterday", hook and hook['yest'] == 'yesterday 7:30 PM' and hook['yestEarly'].startswith('yesterday 6:05 AM'), hook)
        check("2_bait_time_within_a_week_says_the_weekday", hook and hook['week'].startswith('Sun 7:05 AM'), hook)
        check("2_bait_time_past_a_week_says_the_date", hook and hook['old'].startswith('Dec 2') and ':' not in hook['old'].split('(')[0], hook)
        check("2_bait_card_says_the_day_the_same_way", hook and hook['cardYest'] == 'As of yesterday 7:30 PM' and hook['cardWeek'] == 'As of Sun 7:05 AM' and hook['cardToday'] == 'As of 8:16 AM', hook)
        here = await poll(pg, "(document.querySelector('#baitList .here') || {}).innerText || ''")
        check("2_plans_bait_list_shows_mission_bays_report_from_yesterday_with_its_day", 'as of yesterday 7:30 PM' in (here or ''), here)

        # ---- 15a. the zone forecast's issue time (served 3:30 PM, 3 h 15 min after the clock)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()")   # Today loads the zone forecast
        mf = await poll(pg, "(t => /issued/.test(t) ? t : '')((document.querySelector('#mfText') || {}).innerText || '')", 15000)
        check("15a_a_future_issue_time_from_the_ampm_slip_is_shown_12_hours_earlier", 'issued Fri, Dec 11, 3:30 AM' in (mf or ''), mf)
        iss = await pg.evaluate("sfcT.lr && sfcT.lr.issued ? [sfcT.lr.issued('2026-12-11T08:00:00-08:00'), sfcT.lr.issued('2026-12-11T15:30:00-08:00'), sfcT.lr.issued('2026-12-12T09:00:00-08:00'), sfcT.lr.issued('2026-12-11T12:40:00-08:00')] : null")
        want = [datetime.datetime(2026, 12, 11, 16, 0, tzinfo=UTC), datetime.datetime(2026, 12, 11, 11, 30, tzinfo=UTC), datetime.datetime(2026, 12, 12, 17, 0, tzinfo=UTC), datetime.datetime(2026, 12, 11, 20, 40, tzinfo=UTC)]
        check("15a_past_times_and_far_future_times_are_shown_as_given_a_slip_is_moved", iss and [x == int(w.timestamp() * 1000) for x, w in zip(iss, want)] == [True] * 4, [iss, [int(w.timestamp() * 1000) for w in want]])
        am = await pg.evaluate("sfcT.lr.issued('2026-12-12T00:10:00-08:00')")
        check("15a_a_future_time_labeled_am_is_not_the_pm_slip_so_it_is_shown_as_given", am == int(datetime.datetime(2026, 12, 12, 8, 10, tzinfo=UTC).timestamp() * 1000), am)
        # a cached forecast keeps its issue time: the correction follows the fetch time, not the clock (review: 03:30 became 15:30 one second later)
        fetched = int(datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC).timestamp() * 1000)   # 12:15 PST, when it was fetched
        two = []
        for hh, mm, ss in ((22, 29, 59), (22, 30, 0), (22, 30, 1), (23, 45, 0)):   # 14:29:59, 14:30:00, 14:30:01 PST, and later
            await pg.clock.set_system_time(datetime.datetime(2026, 12, 11, hh, mm, ss, tzinfo=UTC))
            two.append(await pg.evaluate("f => sfcT.lr.issued('2026-12-11T15:30:00-08:00', f)", fetched))
        shown = int(datetime.datetime(2026, 12, 11, 11, 30, tzinfo=UTC).timestamp() * 1000)
        check("15a_a_cached_issue_time_is_the_same_across_the_one_hour_boundary", two == [shown] * 4, two)
        grid = await pg.evaluate("sfcT.lr.issued('2026-12-11T15:30:00-08:00', null)")
        check("15a_a_time_with_no_fetch_time_such_as_the_grid_update_is_shown_as_given", grid == int(datetime.datetime(2026, 12, 11, 23, 30, tzinfo=UTC).timestamp() * 1000), grid)
        # offshore currents on bay catches (review): a catch inside a bay stores no current; open water keeps its reading
        fill = 'i8:' + __import__('base64').b64encode(bytes([20]) * 2500).decode()
        fillv = 'i8:' + __import__('base64').b64encode(bytes([10]) * 2500).decode()
        grid = {"name": "2 km", "lon0": -117.5, "lat0": 32.5, "dlon": .01, "dlat": .01, "nx": 50, "ny": 50, "nu": fill, "nv": fillv, "du": fill, "dv": fillv, "nowEnd": "2026-12-11T19:00Z", "nowHours": 1}
        cb = await pg.evaluate("g => { sfcT.lr.setCur({ grids: [g] }); return Promise.all([sfcT.lr.capture(L.latLng(32.783, -117.222), Date.now()), sfcT.lr.capture(L.latLng(32.70, -117.40), Date.now())]).then(r => r.map(c => c.cur || null)); }", grid)
        check("15c_a_catch_inside_a_bay_saves_no_offshore_current", cb and cb[0] is None, cb)
        check("15c_a_catch_in_open_water_keeps_its_current", cb and cb[1] is not None, cb)
        check("no_page_errors_1", not errs, errs[:3]); await ctx.close()

        # ---- 2 (the card itself): Mission Bay's barge tapped on the map
        ctx, pg, errs = await page()
        bg = next(x for x in json.loads(bait_body())['barges'] if x['id'] == 'mb')
        await pg.evaluate(f"sfcT.map.setView([{bg['lat']}, {bg['lon']}], 14, {{ animate: false }}); 0"); await pg.wait_for_timeout(600)
        await pg.locator(f'.baiticon[title="{bg["name"]}"]').tap(); await pg.wait_for_timeout(400)
        when = await pg.evaluate("(document.querySelector('#baitCard .bcwhen') || {}).innerText || ''")
        check("2_bait_card_for_yesterdays_report_says_yesterday", when.startswith('As of yesterday 7:30 PM') and '17 hours old' in when, when)
        check("no_page_errors_2", not errs, errs[:3]); await ctx.close()

        # ---- 9. 320x640, Map, Temps, with the pinned data's outage notes
        ctx, pg, errs = await page(vp=(320, 640))
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.click('#btnLayers'); await pg.wait_for_timeout(1200)   # (the map's own switches are in the Layers panel, Dec 22)
        s = await pg.evaluate(ROWS); await pg.screenshot(path=f"{OUT}/lr-temps-320.png")
        check("9_the_outage_notice_shows", s['note']['warn'], s['note'])
        check("9_the_notice_is_one_line_until_tapped", s['note']['h'] <= s['note']['lh'] * 1.6 + 12 and not s['note']['open'], s['note'])
        # Keep the original half-screen check, isolating the optional row's cost.
        sea = await pg.evaluate("""() => {
          const row = document.querySelector('#seaOpt:not([hidden])');
          if (!row) return null;
          const box = document.querySelector('#optPanel').getBoundingClientRect();
          const fits = e => {
            if (!e) return false;
            const r = e.getBoundingClientRect(), range = document.createRange();
            range.selectNodeContents(e);
            const t = range.getBoundingClientRect();
            return !!e.innerText.trim() && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility === 'visible' &&
              r.top >= box.top && r.bottom <= box.bottom && r.left >= box.left && r.right <= box.right &&
              t.left >= r.left - 1 && t.right <= r.right + 1 && t.top >= r.top - 1 && t.bottom <= r.bottom + 1;
          };
          return {button: fits(row.querySelector('button')), note: fits(row.querySelector('div'))};
        }""")
        baseline = s
        if sea:
            try:
                await pg.evaluate("document.querySelector('#seaOpt').hidden = true")
                baseline = await pg.evaluate(ROWS)
            finally:
                await pg.evaluate("document.querySelector('#seaOpt').hidden = false")
            visible = s['barTop'] - s['topBottom']
            lost = baseline['barTop'] - baseline['topBottom'] - visible
            check("9_sea_height_button_and_note_fit", sea['button'] and sea['note'], sea)
            check("9_sea_height_costs_at_most_58_px", 0 < lost <= 58, lost)
            check("9_map_with_sea_height_keeps_43_5_percent", visible >= s['vh'] * .435, visible)
        check("9_the_map_keeps_at_least_half_the_screen", baseline['barTop'] - baseline['topBottom'] >= baseline['vh'] * .5, {k: baseline[k] for k in ('barTop', 'topBottom', 'vh', 'barH')})
        ov = s['ov']
        check("9_temperature_and_water_color_labels_do_not_overlap", len(ov) == 2 and ov[0]['r'] <= ov[1]['l'] + .5, ov)
        check("9_labels_fit_inside_their_buttons", all(x['sw'] <= x['cw'] for x in ov + s['src']), ov + s['src'])
        check("9_the_buttons_stay_inside_the_bar", all(x['r'] <= s['vw'] for x in ov + s['src']), ov)
        await pg.click('#tbNote'); await pg.wait_for_timeout(400); s2 = await pg.evaluate(ROWS)
        check("9_tapping_the_notice_opens_it_in_full", s2['note']['open'] and s2['note']['h'] > s['note']['h'] + 10 and s2['note']['exp'] == 'true', s2['note'])
        await pg.screenshot(path=f"{OUT}/lr-temps-320-open.png")
        await pg.evaluate("document.querySelector('#tbNote').click()"); await pg.wait_for_timeout(900); s3 = await pg.evaluate(ROWS)
        check("9_tapping_the_open_notice_goes_to_todays_heads_up", s3['tab'] == 'today' and (s3['sheet'] != 'closed' or s3['page']), {k: s3[k] for k in ('tab', 'sheet', 'page')})   # (the Plan page, or the sheet where Plan has no page)
        check("no_page_errors_9", not errs, errs[:3]); await ctx.close()

        # ---- 16. a pinch never runs past the map's own limits (it used to blow up to a blur, then jump back out when the fingers lifted)
        ctx, pg, errs = await page()
        cdp = await ctx.new_cdp_session(pg)
        async def pinch(z, apart0, apart1):   # two fingers around the middle of the map, from apart0 to apart1 px: the furthest zooms shown while they moved, and where it settled
            await pg.evaluate("z => { const m = sfcT.map; m.setView([32.68, -117.27], z, { animate: false }); window.pz = [m.getZoom()]; if (!window.pzOn) { window.pzOn = 1; m.on('zoom', () => window.pz.push(m.getZoom())); } }", z)
            await pg.wait_for_timeout(300)
            pts = lambda d: [{"x": 170 - d * .35, "y": 400 - d * .35, "id": 0}, {"x": 170 + d * .35, "y": 400 + d * .35, "id": 1}]
            await cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": pts(apart0)})
            for k in range(1, 11):
                await cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": pts(apart0 + (apart1 - apart0) * k / 10)}); await pg.wait_for_timeout(30)
            held = await pg.evaluate("sfcT.map.getZoom()")
            await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}); await pg.wait_for_timeout(700)
            zs = await pg.evaluate("window.pz")
            return {"held": round(held, 2), "min": round(min(zs), 2), "max": round(max(zs), 2), "end": await pg.evaluate("sfcT.map.getZoom()")}
        r = await pinch(16, 40, 400)
        check("16_zooming_in_with_two_fingers_stops_at_the_closest_zoom", r["max"] <= 17 and r["held"] == 17 and r["end"] == 17, r)
        r = await pinch(7, 400, 40)
        check("16_zooming_out_with_two_fingers_stops_at_the_farthest_zoom", r["min"] >= 6 and r["held"] == 6 and r["end"] == 6, r)
        r = await pinch(12, 100, 300)
        check("16_a_zoom_inside_the_limits_still_follows_the_fingers", 13.3 < r["held"] < 13.8 and r["end"] in (13, 14), r)
        check("no_page_errors_16", not errs, errs[:3]); await ctx.close()

        # ---- 12. offline, Chart
        ctx, pg, errs = await page()
        await ctx.set_offline(True); await pg.wait_for_timeout(300)
        await pg.click('#modes button[data-mode="chart"]')
        msg = await poll(pg, "(t => /chart isn.t saved/i.test(t) ? t : '')([...document.querySelectorAll('#toast, #chartOff')].filter(e => !e.hidden).map(e => e.innerText).join(' '))", 10000)
        check("12_offline_chart_says_it_isnt_saved_on_this_phone", bool(msg) and 'saved on this phone' in msg, msg)
        await pg.screenshot(path=f"{OUT}/lr-offline-chart.png")
        check("no_page_errors_12", not errs, errs[:3]); await ctx.close()
        ctx, pg, errs = await page(extra=seed(boat={"at": 1, "port": "x", "nm": 5, "z": 12, "near": 1, "n": 10, "failed": 0}))
        await ctx.set_offline(True); await pg.wait_for_timeout(300)
        await pg.click('#modes button[data-mode="chart"]')
        msg = await poll(pg, "(t => /chart isn.t saved/i.test(t) ? t : '')([...document.querySelectorAll('#toast, #chartOff')].filter(e => !e.hidden).map(e => e.innerText).join(' '))", 10000)
        check("12_offline_with_a_saved_area_says_bottom_is_saved_only_inside_it", bool(msg) and 'only inside' in msg and 'Bottom is:' not in msg, msg)
        await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else ''))
    sys.exit(1 if fails else 0)

asyncio.run(main())
