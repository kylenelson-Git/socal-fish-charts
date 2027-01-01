"""The numbers a user reads (v0.18.4). Each expected value below comes from outside the app: the definition of a knot and a
fathom, published sunrise times, CDFW's lobster season rule, a cosine tide curve worked by hand, charted depths, and a
second point-in-polygon written here in Python. If one of these fails, the app is showing a wrong number.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_numbers.py http://127.0.0.1:8796/"""
import asyncio, base64, json, math, os, random, sys, datetime
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f'{name}: {got}')
# --- reserves: an independent even-odd test over the same file the app loads
AREAS = json.load(open(os.path.join(ROOT, 'web', 'data', 'mpa.json')))['areas']
def in_ring(r, la, lo):
    c = False; j = len(r) - 1
    for i in range(len(r)):
        (ya, xa), (yb, xb) = r[i][:2], r[j][:2]
        if (ya > la) != (yb > la) and lo < (xb - xa) * (la - ya) / (yb - ya) + xa: c = not c
        j = i
    return c
def inside(a, la, lo):
    c = False
    for r in a['rings']:
        if in_ring(r, la, lo): c = not c
    return c
random.seed(582); PTS = []
for a in AREAS:
    pts = [p for r in a['rings'] for p in r]; la0, la1 = min(p[0] for p in pts), max(p[0] for p in pts); lo0, lo1 = min(p[1] for p in pts), max(p[1] for p in pts)
    dy, dx = (la1 - la0) * .15 + .002, (lo1 - lo0) * .15 + .002
    for _ in range(14): PTS.append([round(random.uniform(la0 - dy, la1 + dy), 6), round(random.uniform(lo0 - dx, lo1 + dx), 6)])
PTS += [[34.00547, -119.39481], [34.0237, -120.42919], [32.5, -118.0], [33.0, -119.9]]   # the two overlaps, and open water
# --- water temperature: the published grid decoded here, separately from the app (one byte a cell, 255 blank; 55 °F plus a tenth per step, or the wider 50 °F plus 0.15)
APPJ = json.load(open(os.path.join(ROOT, 'web', 'data', 'app.json'))); GR = APPJ['grid']
TKIND, TRAW = (APPJ.get('temp15') or APPJ['temp']).split(':', 1); TB = base64.b64decode(TRAW); F0, STEP = (50, 0.15) if TKIND == 't15' else (55, 0.1)   # t15 when the file has it, as the app does
def grid_f(lat, lon):
    x, y = (lon - GR['lon0']) / GR['res'], (lat - GR['lat0']) / GR['res']
    if not (0 <= x <= GR['nx'] - 1 and 0 <= y <= GR['ny'] - 1): return None
    i, j = int(x), int(y); fx, fy = x - i, y - j; i1, j1 = min(i + 1, GR['nx'] - 1), min(j + 1, GR['ny'] - 1); sm = w = 0.0
    for ii, jj, ww in ((i, j, (1 - fx) * (1 - fy)), (i1, j, fx * (1 - fy)), (i, j1, (1 - fx) * fy), (i1, j1, fx * fy)):
        v = TB[jj * GR['nx'] + ii]
        if v != 255 and ww > 0: sm += (F0 + STEP * v) * ww; w += ww
    return sm / w if w > 0.35 else None
random.seed(46086); TPTS = [[b['lat'], b['lon']] for b in APPJ['buoys']] + [[round(random.uniform(GR['lat0'], GR['lat0'] + GR['res'] * (GR['ny'] - 1)), 5), round(random.uniform(GR['lon0'], GR['lon0'] + GR['res'] * (GR['nx'] - 1)), 5)] for _ in range(400)]
def iso(dt): return dt.strftime('%Y-%m-%d %H:%M')
D0 = datetime.datetime(2026, 12, 10)
TIDES = {"predictions": [{"t": iso(D0 + datetime.timedelta(hours=h)), "v": f"{v:.3f}", "type": t} for h, v, t in ((-6, 1.0, 'L'), (0, 5.0, 'H'), (6, 0.0, 'L'), (12, 6.0, 'H'), (18, 1.0, 'L'), (24, 5.0, 'H'), (30, 0.5, 'L'))]}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(fixed, tz='America/Los_Angeles'):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id=tz); pg = await ctx.new_page()
            await pg.clock.set_fixed_time(fixed)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(TIDES)))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            return pg
        UTC = datetime.timezone.utc
        pg = await page(datetime.datetime(2026, 12, 9, 20, 0, 0, tzinfo=UTC))
        N = "sfcT.num"
        # --- the current call (v0.36): uphill is up the coast directly inshore of the point (pipeline/coastdir.py; off Point Loma about
        # 332° true); within 45° uphill or downhill, 45 to 70 slight, past 70 across the coast. u is east, v is north, in m/s; 1 m/s = 1.94384 kn
        PL = (32.68, -117.30); up = await pg.evaluate(f"([la, lo]) => sfcT.v036.upcoast(la, lo)", list(PL))
        check('up the coast off Point Loma is about 330° true', up is not None and abs(up - 330) <= 10, up)
        COMP = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW']
        def uv(deg, kn): s = kn / 1.94384; return {'u': s * math.sin(math.radians(deg)), 'v': s * math.cos(math.radians(deg)), 'lat': PL[0], 'lon': PL[1]}
        for off, kn, word in ((0, .5, 'Uphill'), (180, .5, 'Downhill'), (0, .05, 'Slack'), (90, .5, 'Across the coast'), (40, 1.0, 'Uphill'), (60, 1.0, 'Slight uphill'), (-120, 1.0, 'Slight downhill')):
            deg = ((up or 330) + off) % 360; comp = None if word == 'Slack' else COMP[round(deg / 22.5) % 16]
            d = await pg.evaluate(f"(c => {{ const d = {N}.curDesc(c); return {{ word: d.word, comp: d.comp, kn: d.kn, dir: d.dir }}; }})", uv(deg, kn))
            check(f'current toward {deg}° at {kn} kn', d['word'] == word and (comp is None or d['comp'] == comp) and abs(d['kn'] - kn) < .005 and abs((d['dir'] - deg + 180) % 360 - 180) < .01, d)
        # --- depth text: 6 feet to a fathom; one decimal under 10 fathoms
        for ft, want in ((100, '100 ft · 17 fm'), (30, '30 ft · 5.0 fm'), (59, '59 ft · 9.8 fm'), (600, '600 ft · 100 fm'), (0, 'land or dry'), (None, '—')):
            got = await pg.evaluate(f"(ft => {N}.ftText(ft))", ft); check(f'depth text for {ft} ft', got == want, got)
        # --- depth lookup against the chart: Catalina Basin runs about 1,300 m; a mile off Mission Beach about 30 m; inland is not water
        for name, la, lo, lo_m, hi_m in (('Catalina Basin', 33.2, -118.6, 900, 1500), ('off Mission Beach', 32.77, -117.285, 10, 70)):
            m = await pg.evaluate(f"([la, lo]) => {N}.depthM(la, lo)", [la, lo]); check(f'depth at {name} (m)', m is not None and lo_m <= m <= hi_m, m)
        m = await pg.evaluate(f"{N}.depthM(33.1, -116.9)"); check('depth inland', m is None or m <= 0, m)
        # --- sunrise and sunset at San Diego (published: Dec 21 6:47 AM and 4:47 PM PST; Jun 21 5:41 AM and 8:00 PM PDT), within 4 minutes
        for day, rise, sset in (('2026-12-21T20:00:00Z', '2026-12-21T14:47:00Z', '2026-12-22T00:47:00Z'), ('2026-06-21T19:00:00Z', '2026-06-21T12:41:00Z', '2026-06-22T03:00:00Z')):
            t = await pg.evaluate(f"(d => {{ const t = {N}.sunTimes(new Date(d), 32.72, -117.16); return {{ rise: +t.rise, set: +t.set, dawn: +t.dawn, dusk: +t.dusk }}; }})", day)
            ms = lambda z: datetime.datetime.fromisoformat(z.replace('Z', '+00:00')).timestamp() * 1000
            check(f'sunrise {day[:10]}', abs(t['rise'] - ms(rise)) < 4 * 60e3, (t['rise'] - ms(rise)) / 60e3)
            check(f'sunset {day[:10]}', abs(t['set'] - ms(sset)) < 4 * 60e3, (t['set'] - ms(sset)) / 60e3)
            check(f'first light {day[:10]}', 20 * 60e3 < t['rise'] - t['dawn'] < 33 * 60e3 and 20 * 60e3 < t['dusk'] - t['set'] < 33 * 60e3, (t['rise'] - t['dawn']) / 60e3)
        # --- tide height between a low and a high follows a cosine: halfway is the mean; a sixth of the way is 6.7% of the swing
        for hh, ft, rising, since, since_min, swing in ((9, 3.0, True, 'low', 180, 6.0), (15, 3.5, False, 'high', 180, 5.0), (7, 0.4, True, 'low', 60, 6.0), (12, 6.0, False, 'high', 0, 5.0)):
            when = int(datetime.datetime(2026, 12, 10, hh, tzinfo=datetime.timezone.utc).timestamp() * 1000)
            td = await pg.evaluate(f"(w => {N}.tideAt(32.72, -117.2, w))", when)
            ok = td and abs(td['ft'] - ft) < .051 and (hh == 12 or (td['swing'] == swing and td['rising'] == rising and td['since'] == since and td['sinceMin'] == since_min))   # at the turn itself either side is right
            check(f'tide at {hh}:00Z', ok, td and {k: td[k] for k in ('ft', 'rising', 'since', 'sinceMin', 'swing')})
        # --- water temperature: what the app reads at every buoy and at 400 random points, against the separate decoder above;
        # then a tap on the map at a buoy must show that number
        got = await pg.evaluate(f"(pts => pts.map(([la, lo]) => {N}.tempF(la, lo)))", TPTS); bad = []; nwater = 0
        for (la, lo), g_ in zip(TPTS, got):
            e = grid_f(la, lo); nwater += e is not None
            if (e is None) != (g_ is None) or (e is not None and abs(e - g_) > .011): bad.append((la, lo, g_, e))
        check(f'temperature at {len(TPTS)} points', not bad and nwater > 150, (bad[:3], nwater))
        # (How close the map is to the buoys depends on the day's water, so it is judged by the publish gate, pipeline/check.py, not here.
        #  A check of that kind sat here for a few hours on Dec 9 and stopped a code deploy when one buoy warmed up in the afternoon.)
        # A chart tap uses the sampled grid, even at a buoy. The independent
        # decoder above checks the sample. Round that same sample at quarter ties.
        i = next(i for i, bu in enumerate(APPJ['buoys']) if grid_f(bu['lat'], bu['lon']) is not None)
        bu = APPJ['buoys'][i]
        want = f"{math.floor(got[i] * 2 + .5) / 2:g}°F"
        await pg.evaluate(f"([la, lo]) => {{ {N}.tap(la, lo); }}", [bu['lat'], bu['lon']]); await pg.wait_for_timeout(600)
        txt = await pg.locator('#rdNums .nm > span:first-child b').inner_text()
        check(f"chart at buoy {bu['id']} shows {want}", txt == want, txt)
        # Sensor readings and 24-hour averages retain tenths independently of the chart.
        rows = await pg.locator('#buoyTable tbody tr').evaluate_all("""rs => rs.map(r =>
            [r.querySelector('.fine').textContent.split(' · ')[0], ...Array.from(r.querySelectorAll('.n'), c => c.textContent)])""")
        check('all buoy rows present', len(rows) == len(APPJ['buoys']), len(rows))
        for row, sample in zip(rows, APPJ['buoys']):
            check('buoy identity', row[0] == str(sample['id']), row)
            for field, cell in zip(('f', 'f24'), row[1:], strict=True):
                value = sample.get(field)
                ok = cell == '—' if value is None else (cell.endswith('°') and len(cell[:-1].partition('.')[2]) == 1
                     and abs(float(cell[:-1]) - value) <= .050001)
                check(f"buoy {sample['id']} {field} retains tenths", ok, (value, cell))
        # --- reserves: the app's answer against the independent test, at 14 random points in and around each of the areas
        got = await pg.evaluate(f"(pts => pts.map(([la, lo]) => {N}.mpaAt(la, lo)))", PTS)
        bad = []
        for (la, lo), g in zip(PTS, got):
            exp = [a for a in AREAS if inside(a, la, lo)]
            ok = (g is None) == (not exp) and (g is None or (g['name'] in [a['name'] for a in exp] and g['noTake'] == any(a['noTake'] for a in exp)))
            if not ok: bad.append((la, lo, g, [a['name'] for a in exp]))
        check(f'reserves at {len(PTS)} points', not bad, bad[:3]); n_in = sum(1 for g in got if g)
        check('reserve points cover inside and outside', n_in > 100 and len(PTS) - n_in > 100, n_in)
        sq = [[0, 0], [0, 1], [1, 1], [1, 0]]
        r = await pg.evaluate(f"(sq => [{N}.inRing(sq, .5, .5), {N}.inRing(sq, 1.5, .5), {N}.inRing(sq, .5, -.01), {N}.inRing(sq, .999, .999)])", sq); check('inRing on a square', r == [True, False, False, True], r)
        # --- seasons by date. 2026 rules end with Dec 31 Pacific time (08:00 UTC on Jan 1)
        r = await pg.evaluate(f"['2026-12-31T20:00:00Z', '2027-01-01T07:59:59.500Z', '2027-01-01T08:00:01Z', '2027-01-15T20:00:00Z'].map(d => {N}.inSeason2026(new Date(d)))"); check('2026 season boundary', r == [True, True, False, False], r)
        # 2027: boats are closed for rockfish and lingcod Jan 1–Mar 31 (NOAA's 2027–28 rule and CDFW's standing season) and for sheephead
        # Jan 1 through February (14 CCR 28.26). Midnight Pacific is 08:00 UTC in winter and 07:00 UTC from mid-March.
        for fish, when, want in (('Rockfish', '2027-03-31T20:00:00Z', True), ('Rockfish', '2027-04-01T06:59:00Z', True), ('Rockfish', '2027-04-01T07:00:01Z', False), ('Lingcod', '2027-02-10T20:00:00Z', True),
                                 ('Lingcod', '2027-04-02T20:00:00Z', False), ('Vermilion rockfish', '2027-06-10T20:00:00Z', False), ('Bocaccio', '2028-01-20T20:00:00Z', True),
                                 ('Sheephead', '2027-02-28T20:00:00Z', True), ('Sheephead', '2027-03-01T07:59:00Z', True), ('Sheephead', '2027-03-01T08:00:01Z', False), ('Sheephead', '2026-02-10T20:00:00Z', True), ('Sheephead', '2028-01-20T20:00:00Z', True)):
            r = await pg.evaluate(f"([f, d]) => {N}.fishClosed(f, d)", [fish, when]); check(f'{fish} closed at {when}', r == want, r)
        for fish, when, says in (('Rockfish', '2027-01-15T20:00:00Z', 'closed Jan 1 through Mar 31'), ('Lingcod', '2027-01-15T20:00:00Z', 'reopens Apr 1'), ('Rockfish', '2027-04-15T20:00:00Z', 'check CDFW'), ('Lingcod', '2027-04-15T20:00:00Z', 'descending device'), ('Vermilion rockfish', '2027-05-01T20:00:00Z', 'can never be kept'),
                                 ('Sheephead', '2027-01-15T20:00:00Z', 'reopens Mar 1'), ('Sheephead', '2027-05-15T20:00:00Z', 'Mar 1 through Dec 31'), ('Rockfish', '2026-12-15T20:00:00Z', 'through Dec 31')):
            r = await pg.evaluate(f"([f, d]) => {N}.fishRule(f, d)", [fish, when]); check(f'{fish} rule text at {when[:10]}', r and says in r, r and r[:120])
        for fish, dec, jan in (('Rockfish', False, True), ('Sheephead', False, True), ('Lingcod', False, True), ('Calico bass', False, False), ('Black sea bass', True, True), ('Coho salmon', True, True)):
            r = await pg.evaluate(f"(f => [{N}.fishClosed(f, '2026-12-15T20:00:00Z'), {N}.fishClosed(f, '2027-01-15T20:00:00Z')])", fish); check(f'{fish} closed Dec/Jan', r == [dec, jan], r)
        # --- lobster: CDFW's season runs from 6 PM on the Friday before the first Wednesday in October through the first Wednesday after March 15
        txt = await pg.evaluate(f"{N}.lobsterRule()"); check('lobster in December', 'season open through Mar 17, 2027' in txt, txt[:70])
        # --- the Plan's weather line against the National Weather Service's small-craft levels for California waters: sustained wind of
        # 21 kn or more, seas over 10 ft, or steep seas. A day that meets one must never read as good, breezy or go early. The app is
        # stricter in two ways, tested here as its own rules: two hours of gusts at 21 kn is rough, and so are seas of 8 ft.
        # The forecast arrives in km/h, metres and seconds, hour by hour; the day here runs 7 AM to 5 PM PST.
        T0 = int(datetime.datetime(2026, 12, 12, 12, tzinfo=UTC).timestamp() * 1000); RISE, SET = T0 + 3 * 3600000, T0 + 13 * 3600000
        def fc(wind, gust=None, seas=None, per=None):
            ser = lambda fn, k: [] if fn is None else [[T0 + h * 3600000, 3600000, fn(h + 4) * k] for h in range(24)]   # fn takes the PST hour
            return {'wind': ser(wind, 1.852), 'gust': ser(gust, 1.852), 'wave': ser(seas, 1 / 3.28084), 'per': ser(per, 1)}
        WX = (('calm', fc(lambda h: 6, lambda h: 8, lambda h: 2, lambda h: 12), ('good',), None),
              ('no gust or sea forecast', fc(lambda h: 6), ('good',), None),
              ('sustained 22 kn', fc(lambda h: 22, lambda h: 26, lambda h: 4, lambda h: 8), ('rough',), None),
              ('sustained 21 kn exactly', fc(lambda h: 21), ('rough',), None),
              ('12 to 18 kn with gusts to 25 all afternoon', fc(lambda h: 12 if h < 12 else 18, lambda h: 14 if h < 12 else 25, lambda h: 3, lambda h: 9), ('rough',), 'gusts to 25'),
              ('seas 10.5 ft, light wind', fc(lambda h: 6, lambda h: 8, lambda h: 10.5, lambda h: 14), ('rough',), 'seas to 11 ft at 14 s'),
              ('steep seas, 5 ft at 5 s', fc(lambda h: 8, lambda h: 10, lambda h: 5, lambda h: 5), ('rough',), '5 s'),
              ('long swell, 5 ft at 15 s', fc(lambda h: 8, lambda h: 10, lambda h: 5, lambda h: 15), ('good', 'breezy'), None),
              ('calm morning, 16 kn from noon', fc(lambda h: 6 if h < 12 else 16, lambda h: 8 if h < 12 else 19, lambda h: 3, lambda h: 10), ('early',), '12'),
              ('one hour of gusts to 22', fc(lambda h: 8, lambda h: 22 if h == 13 else 10, lambda h: 2, lambda h: 12), ('breezy',), 'gusts to 22'),
              ('seas 7.4 ft at 12 s, light wind', fc(lambda h: 6, lambda h: 8, lambda h: 7.4, lambda h: 12), ('breezy',), 'seas to 7 ft'),
              ('19.6 kn, which shows as 20', fc(lambda h: 19.6), ('rough',), 'wind to 20 kn'),
              ('gusts to 25 in the morning only, calm after', fc(lambda h: 8 if h < 11 else 16, lambda h: 25 if h < 9 else 12 if h < 11 else 18, lambda h: 2, lambda h: 12), ('rough', 'breezy'), 'gusts to 25'))
        for name, f, want, says in WX:
            w = await pg.evaluate(f"([f, a, b]) => {N}.planWeather(f, a, b)", [f, RISE, SET])
            check(f'weather line: {name}', w and w['cls'] in want and (says is None or says in w['txt']), w)
        pg2 = await page(datetime.datetime(2027, 4, 1, 20, 0, 0, tzinfo=UTC)); txt = await pg2.evaluate(f"{N}.lobsterRule()"); check('lobster in April', 'closed' in txt and '6 PM on Oct 1, 2027' in txt, txt[:80])
        # the opener, Oct 2, 2026, on a phone set to Eastern time: 4:30 PM Pacific is still closed, 6:30 PM Pacific is open
        pg3 = await page(datetime.datetime(2026, 10, 2, 23, 30, 0, tzinfo=UTC), tz='America/New_York'); txt = await pg3.evaluate(f"{N}.lobsterRule()"); check('lobster 90 minutes before the opener, Eastern phone', 'closed' in txt and 'Oct 2, 2026' in txt, txt[:80])
        pg4 = await page(datetime.datetime(2026, 10, 3, 1, 30, 0, tzinfo=UTC), tz='America/New_York'); txt = await pg4.evaluate(f"{N}.lobsterRule()"); check('lobster 30 minutes after the opener, Eastern phone', 'season open through Mar 17, 2027' in txt, txt[:80])
        # --- the catch form's time box: Pacific time on any phone, there and back, across both clock changes
        for who, pz in (('Pacific phone', pg), ('Eastern phone', pg3)):
            for box, utc in (('2026-12-10T06:30', (2026, 12, 10, 14, 30)), ('2026-07-04T05:15', (2026, 7, 4, 12, 15)), ('2026-03-08T03:30', (2026, 3, 8, 10, 30)), ('2026-03-08T01:30', (2026, 3, 8, 9, 30)),
                             ('2026-11-01T00:30', (2026, 11, 1, 7, 30)), ('2026-11-01T02:30', (2026, 11, 1, 10, 30)), ('2026-12-31T23:59', (2027, 1, 1, 7, 59))):
                ms = int(datetime.datetime(*utc, tzinfo=UTC).timestamp() * 1000)
                r = await pz.evaluate(f"([v, ms]) => [{N}.formMs(v), {N}.formTime(ms)]", [box, ms]); check(f'catch form {box} on a {who}', r == [ms, box], r)
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
