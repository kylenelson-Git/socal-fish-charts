"""Run python3 tools/test_number_checks.py with Playwright and Chromium. No server or network."""

import math
import random
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1] / 'web'
PACIFIC = ZoneInfo('America/Los_Angeles')
fails = []
counts = {}


def check(group, name, ok, got):
    counts[group] = counts.get(group, 0) + 1
    if not ok:
        fails.append(f'{group} {name}: {got}')


def production():
    """Load the app's functions in a blank page. Keep file parsing, Leaflet and DOM rendering real."""
    src = (WEB / 'app.js').read_text(encoding='utf-8')

    def block(first, after):
        start = src.index('\n' + first)
        return src[start:src.index('\n' + after, start + 1)]

    helpers = re.findall(r'^(?:const (?:inBox|nOf|esc)|let tideGot) = .*$', src, re.M)
    return '\n'.join([
        *helpers,
        block('const dmStr =', 'function download('),
        block('const xmlFileText =', 'const gpxWrap ='),
        block('const TZ =', 'function unpack('),
        block('const navVmg =', "$('#navEnd').onclick"),
        block('const LATR =', 'async function unzipKml('),
        block('const BTAGS =', 'const markDesc ='),
        block('function spotPlan(', 'const asL ='),
        block('async function importAny(', "$('#asFile').onclick"),
        block('async function importGpx(', 'const IOS ='),
        block('function sunTimes(', 'let tideData ='),
        block('let tideData =', 'const tideStation ='),
        block('const TIDE_ST =', 'const nearestTide ='),
        block('async function loadTides(', 'setInterval('),
    ])


# Mock only inputs, storage and unrelated UI work. In particular importAny decides
# whether to use the table, the text parser or a review step before saving.
HARNESS = """
const noop = () => {}, $ = s => document.querySelector(s);
const map = L.CRS.Earth, S = {speed: 10, port: 0};
const navDenied = false, navFitted = true, navArrived = true;
const navDash = noop, navBackSay = noop, boatFix = noop, icon = noop, navDoubt = noop;
let navTo, navFix, navLine = {setLatLngs: noop}, navHead = navLine;
function leg([lat, lon, endLat, endLon, speed, course, accuracy]) {
    const a = L.latLng(lat, lon), b = L.latLng(endLat, endLon);
    navTo = {name: 'Test', lat: endLat, lon: endLon};
    navFix = {ll: a, sog: speed, cog: course, acc: accuracy};
    navHud();
    return [nmBetween(a, b), bearing(a, b), gps(b), gpsC(b), ...Array.from($('#navNums').querySelectorAll('b'), el => el.textContent)];
}
const marks = [], routes = [], tracksReady = Promise.resolve(), unsaved = new Set(), TYPES = {}, asLater = [];
const keep = () => true, keptCheck = noop, drawMarks = noop, drawSaved = noop, renderMine = noop;
const fitTo = noop, asShut = noop, sheet = noop, note = noop;
async function readSpot([kind, text]) {
    marks.length = asLater.length = 0;
    if (kind === 'paste') return parseSpots(text).spots;
    await importAny(new File([text], 'test.' + kind));
    return marks.slice();
}
const store = {get: () => null, set: noop}, localStorage = {length: 0}, CFG = {tideApi: ''};
const SP = {ports: [{lat: 30, lon: -120}]}, tideRun = noop, homeHook = noop;
let predictions;
const tideStation = () => ['test', 'test'], fetch = async () => ({ok: true, json: async () => ({predictions})});
async function tides(rows) {
    predictions = rows;
    await loadTides();
    return Array.from($('#tideList').children, el => el.textContent);
}
"""


def imports(page):
    rng = random.Random(286)
    cases = []
    for i in range(39):
        x, y = rng.randrange(10, 59), rng.randrange(10, 59)
        a, b = rng.randrange(10, 59), rng.randrange(10, 59)
        lat, lon = 29 + x/60 + a/3600, -(114 + y/60 + b/3600)
        # Decimal minutes in a TSV are rounded before import. Derive expected
        # degrees from the printed minutes, preserving that rounding.
        ns, ew = f'{x+a/60:.5f}', f'{y+b/60:.5f}'
        name = f'Test {chr(65 + i // 26)}{chr(65 + i % 26)}'
        for ext, text in [
            ('paste', f'{name} {lat:.6f}, {lon:.6f}'),
            ('txt', f'{name} 29° {x}′ {a}″ N 114° {y}′ {b}″ W'),
            ('csv', f'name,lat,lon\n"{name}",{lat:.6f},{lon:.6f}'),
            ('tsv', f'longitude\tlatitude\tname\n114 {ew} W\t29 {ns} N\t{name}'),
            ('gpx', f'<gpx version="1.1"><wpt lat="{lat:.6f}" lon="{lon:.6f}"><name>{name}</name></wpt></gpx>'),
        ]:
            expected = (29+float(ns)/60, -(114+float(ew)/60)) if ext == 'tsv' else (lat, lon)
            cases.append((ext, text, *expected, False))
    for a, b in [(18, 24), (22, 36), (36, 18), (25, 31), (30, 30)]:
        text = f'name,lat,NS,secondsN,lon,EW,secondsW\nTest,29 21,N,{a},114 39,W,{b}'
        cases.append(('csv', text, 29 + 21/60 + a/3600, -(114 + 39/60 + b/3600), True))

    results = page.evaluate('async xs => {const out = []; for (const x of xs) out.push(await readSpot(x)); return out}',
                            [c[:2] for c in cases])
    for i, ((kind, _, lat, lon, reviewable), rows) in enumerate(zip(cases, results, strict=True), 1):
        # Six decimal places in storage. Split fields may instead be declined or sent to review.
        correct = len(rows) == 1 and max(abs(rows[0]['lat']-lat), abs(rows[0]['lon']-lon)) <= 0.00000051
        check('Import', f'{kind} {i}', correct or (reviewable and not rows),
              f"expected {lat:.6f}, {lon:.6f}, got {[(x['lat'], x['lon']) for x in rows]}")


def destination(lat, lon, nm, true_deg):
    # Direct great-circle problem. Leaflet solves the inverse problem on a sphere of radius 6,371 km.
    p, t = map(math.radians, (lat, true_deg))
    d = 1852 * nm / 6371000
    q = math.asin(math.sin(p)*math.cos(d) + math.cos(p)*math.sin(d)*math.cos(t))
    dl = math.atan2(math.sin(t)*math.sin(d)*math.cos(p), math.cos(d)-math.sin(p)*math.sin(q))
    return math.degrees(q), lon + math.degrees(dl)


def eta(nm, speed, closing, accuracy):
    if nm < 0.1:
        return 'Here' if accuracy <= 100 else '—'
    if not closing:
        return '—'
    hours = nm / speed
    if hours >= 48:
        return f'{hours/24:.1f} days'
    if hours >= 10:
        return f'{math.floor(hours+0.5)} h'
    h, m = divmod(math.floor(60 * hours + 0.5), 60)
    return f'{h} h {m:02} min' if h else f'{m} min'


def navigation(page):
    rng = random.Random(447)
    legs = [(184/1852, 0, 10, 0, 5), (184/1852, 90, 10, 90, 101),
            (186/1852, 180, 10, 180, 5), (9.998, 359.99, 8, 0, 5),
            (10.04, 225, 8, 45, 5), (104.9, 75, 10, 75, 5),
            (105.1, 270, 10, 270, 5), (251, 180, 5, 180, 5)]
    for _ in range(200-len(legs)):
        angle = rng.uniform(0, 360)
        legs.append((rng.uniform(0.2, 180), angle, rng.uniform(5, 26), angle, 10))
    points = [[30, -115, *destination(30, -115, d, t), v, c, a] for d, t, v, c, a in legs]
    results = page.evaluate('xs => xs.map(leg)', points)
    for i, ((nm, deg, speed, course, acc), pt, row) in enumerate(zip(legs, points, results, strict=True), 1):
        distance, bearing, gps, compact, heading, shown, arrival = row
        check('Distance', i, abs(distance - nm) < 1e-7, (distance, nm))
        check('Bearing', i, abs((bearing - deg + 180) % 360 - 180) < 1e-6, (bearing, deg))
        check('Readout', i, heading == f'{math.floor(deg+0.5)%360:03}°' and
              shown == format(nm, '.2f' if nm < 10 else '.1f'), (heading, shown))
        dm = re.fullmatch(r'(\d+)° (\d{2}\.\d{3})′ N · (\d+)° (\d{2}\.\d{3})′ W', gps)
        check('Coordinates', i, dm and all(float(m) < 60 and abs((abs(x)-int(d))*60 - float(m)) <= 0.000501
              for x, d, m in [(pt[2], dm[1], dm[2]), (pt[3], dm[3], dm[4])]), gps)
        check('Compact', i, compact == gps.replace(' ', '').replace('·', ' '), compact)
        expected = eta(nm, speed, math.cos(math.radians(course-deg)) > 0, acc)
        check('ETA', i, arrival == expected, (arrival, expected))


# Independent solar calculator values for a synthetic grid point (30 N, 120 W).
# NOAA solar equations with declination and equation of time iterated to each event,
# solar altitude -6 degrees for civil twilight and -0.833 for rise/set. Pacific clock.
SUN = """
01-02 06:30 06:56 17:12 17:38
03-13 05:48 06:12 18:07 18:31
03-14 06:47 07:11 19:08 19:32
03-15 06:46 07:10 19:08 19:32
06-21 05:32 05:59 20:04 20:32
11-06 06:53 07:18 18:09 18:34
11-07 05:54 06:18 17:08 17:33
11-08 05:54 06:19 17:08 17:33
12-21 06:25 06:52 17:05 17:31
"""

# U.S. Naval Observatory, Fraction of Moon Illuminated (midnight UT) and Phases of the Moon, 2027 UT.
# https://aa.usno.navy.mil/data/MoonFraction and https://aa.usno.navy.mil/data/MoonPhases
LIGHT = [('01-15', 41), ('04-03', 16), ('09-22', 66), ('12-21', 43)]
PHASES = [('2027-01-07T20:24Z', 'New'), ('2027-08-17T07:29Z', 'Full')]


def daylight(page):
    for line in SUN.strip().splitlines():
        day, *times = line.split()
        actual = page.evaluate("""d => Object.fromEntries(Object.entries(sunTimes(new Date(d), 30, -120))
                               .map(([k,v]) => [k, fmtClock.format(v)]))""", f'2027-{day}T20:00Z')
        for event, wanted in zip(('dawn', 'rise', 'set', 'dusk'), times):
            clock = datetime.strptime(actual[event].replace('\u202f', ' '), '%I:%M %p')
            error = (clock - datetime.strptime(wanted, '%H:%M')).total_seconds()/60
            check('Sun', f'{day} {event}', abs(error) <= 2, (actual[event], wanted))

    for day, pct in LIGHT:
        got = page.evaluate('d => 100*moon(new Date(d)).lit', f'2027-{day}T00:00Z')
        check('Moon', day, abs(got-pct) <= 2, f'{got:.1f}% vs {pct}%')
    for at, kind in PHASES:
        hours = page.evaluate("([at, key]) => moon(new Date(Date.parse(at) - 48*3600e3))[key]*24", [at, 'to'+kind])
        check('Moon', f'{kind} {at}', abs(hours-48) <= 1, f'{hours-48:+.2f} hours')


# NOAA CO-OPS predictions, Jan 1–4 2027, MLLW, feet, interval=hilo, time_zone=lst_ldt.
# Per station and day, each field gives the Pacific time, H or L, and height.
TIDES = {
    '9410580': [
        '04:22H5.246 11:53L0.581 18:06H2.939 22:20L2.198',
        '05:10H5.429 12:46L0.064 19:20H3.127 23:18L2.44',
        '05:53H5.584 13:28L-0.315 20:08H3.312',
        '00:08L2.529 06:32H5.718 14:03L-0.561 20:43H3.445',
    ],
    '9410660': [
        '04:23H5.311 11:51L0.616 18:06H3.003 22:20L2.217',
        '05:10H5.486 12:44L0.096 19:21H3.182 23:18L2.474',
        '05:53H5.634 13:27L-0.287 20:11H3.361',
        '00:08L2.577 06:32H5.76 14:03L-0.537 20:47H3.486',
    ],
    '9410840': [
        '04:27H5.228 11:59L0.584 18:14H2.915 22:26L2.215',
        '05:14H5.41 12:51L0.055 19:30H3.126 23:22L2.456',
        '05:58H5.568 13:33L-0.332 20:16H3.316',
        '00:12L2.549 06:38H5.707 14:08L-0.582 20:49H3.438',
    ],
    '9411065': [
        '04:33H5.213 12:04L0.616 18:16H2.905 22:33L2.217',
        '05:20H5.387 12:57L0.096 19:31H3.084 23:31L2.474',
        '06:03H5.535 13:40L-0.287 20:21H3.262',
        '00:21L2.577 06:42H5.661 14:16L-0.537 20:57H3.387',
    ],
    '9411340': [
        '04:40H5.3 12:13L0.476 18:32H2.861 22:33L2.212',
        '05:26H5.476 13:07L-0.025 19:50H3.062 23:27L2.504',
        '06:09H5.612 13:50L-0.387 20:39H3.249',
        '00:17L2.646 06:49H5.717 14:27L-0.616 21:14H3.368',
    ],
    'TWC0403': [
        '04:01H5.021 11:37L0.656 17:31H2.853 22:08L1.968',
        '04:49H5.204 12:32L0.172 18:49H3.016 23:03L2.178',
        '05:33H5.36 13:14L-0.192 19:38H3.194 23:53L2.256',
        '06:13H5.491 13:49L-0.436 20:12H3.329',
    ],
    'TWC0405': [
        '04:11H5.021 11:46L0.678 17:41H2.853 22:17L2.034',
        '04:59H5.204 12:41L0.178 18:59H3.016 23:12L2.251',
        '05:43H5.36 13:23L-0.198 19:48H3.194',
        '00:02L2.332 06:23H5.491 13:58L-0.451 20:22H3.329',
    ],
    'TWC0413': [
        '04:25H5.185 11:52L0.7 17:55H2.946 22:23L2.101',
        '05:13H5.374 12:47L0.184 19:13H3.114 23:18L2.325',
        '05:57H5.534 13:29L-0.205 20:02H3.299',
        '00:08L2.408 06:37H5.67 14:04L-0.465 20:36H3.437',
    ],
    'TWC0419': [
        '04:05H5.021 11:37L0.678 17:35H2.853 22:08L2.034',
        '04:53H5.204 12:32L0.178 18:53H3.016 23:03L2.251',
        '05:37H5.36 13:14L-0.198 19:42H3.194 23:53L2.332',
        '06:17H5.491 13:49L-0.451 20:16H3.329',
    ],
}


def tides(page):
    for day in range(1, 5):
        date = datetime(2027, 1, day, tzinfo=PACIFIC)
        page.clock.set_fixed_time(date.astimezone(timezone.utc))
        for station, days in TIDES.items():
            fields = days[day-1].split()
            rows = [dict(t=f'{date:%Y-%m-%d} {s[:5]}', type=s[5], v=s[6:]) for s in fields]
            actual = page.evaluate('rows => tides(rows)', rows)
            for i, e in enumerate(rows):
                clock = datetime.strptime(e['t'], '%Y-%m-%d %H:%M').strftime('%I:%M %p').lstrip('0')
                turn = 'High' if e['type'] == 'H' else 'Low'
                got = actual[i] if i < len(actual) else ''
                match = re.fullmatch(r'(Low|High) (-?\d+\.\d) ft · (.+) today', got)
                check('Tide', f"{station} {e['t']}", len(actual) == len(rows) and match and
                      match[1] == turn and match[3] == clock and abs(float(match[2])-float(e['v'])) <= 0.050001, got)


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=None if Path(p.chromium.executable_path).exists()
                                    else shutil.which('chromium'))
        page = browser.new_page(offline=True, timezone_id='America/New_York', service_workers='block')
        page.route('**/*', lambda r: r.abort())
        ids = 'navName navNums navSub p-today sunFacts tideChart tideList tideNote'
        page.set_content(''.join(f'<div hidden id="{k}"></div>' for k in ids.split()))
        page.add_script_tag(path=WEB / 'vendor/leaflet.js')
        page.evaluate("() => {" + production() + HARNESS +
                      "Object.assign(window, {leg, readSpot, tides, sunTimes, moon, fmtClock})}")
        imports(page)
        navigation(page)
        daylight(page)
        tides(page)
        browser.close()
    n = sum(counts.values())
    print(', '.join(f'{k} {v}' for k, v in counts.items()))
    print(f'{n - len(fails)}/{n} checks passed')
    if fails:
        print('\n'.join(fails))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
