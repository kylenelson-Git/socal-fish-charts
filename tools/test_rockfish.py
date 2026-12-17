"""Rockfish depth limit overlay (plans/rockfish-layer.md): the data file, the Pacific-day rules, the ticks' side, the line over
every base layer, and the chip's one-tap off that leaves the reserves alone.

    python3 tools/run_gate.py --only test_rockfish.py
    python3 -m http.server 8796 -d web &   then   python3 tools/test_rockfish.py http://127.0.0.1:8796/

Synthetic and offline: explicit instants, never the day's date. It reads only the public window.sfcRockfish API, element ids
and the DOM, so it runs the same on the deploy's minified build; rockfish.js itself is served esbuild-minified when esbuild
can run here (the deploy doesn't minify it). SCB_CHROME: another browser to run (empty: Playwright's own).
"""
import asyncio, copy, datetime as dt, json, math, os, re, shutil, subprocess, sys, tempfile
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
DATA = os.path.join(ROOT, 'web', 'data', 'rockfish.json')
WORDS = re.compile(r'\b(open|opens|opened|legal|legally)\b', re.I)
fails, passes = [], 0


def check(name, ok, info=''):
    global passes
    if ok:
        passes += 1; print(f'PASS {name}', flush=True)
    else:
        fails.append(name); print(f'FAIL {name}: {str(info)[:900]}', flush=True)


def dm(d, m):   # degrees and minutes as the CFR writes them
    return round(d + m / 60, 6)


# ---------------------------------------------------------------- the data file
try:
    D = json.load(open(DATA, encoding='utf-8'))
except Exception as e:
    D = None
check('data_file_loads', D is not None, DATA)
D = D or {'lines': [{'pieces': [], 'source': {}}], 'rules': []}
line = D['lines'][0] if D.get('lines') else {'pieces': [], 'source': {}}
P = {p.get('id'): p for p in line.get('pieces', [])}
check('one_line_eight_pieces', len(D.get('lines', [])) == 1 and len(P) == 8, list(P))
check('155_segments', sum(len(p['pts']) - 1 for p in P.values()) == 155, {k: len(p['pts']) for k, p in P.items()})
COUNTS = {'mainland': 64, 'n-channel-islands': 37, 'san-clemente': 13, 'catalina': 18, 'santa-barbara-island': 7, 'tanner-bank': 6, 'san-nicolas': 10, 'cortes-bank': 8}
check('points_per_piece', {k: len(p['pts']) for k, p in P.items()} == COUNTS, {k: len(p['pts']) for k, p in P.items()})
opn = [k for k, p in P.items() if not p.get('closed')]
check('only_the_mainland_is_open_and_never_closed', opn == ['mainland'] and P['mainland']['pts'][0] != P['mainland']['pts'][-1], opn)
check('rings_close_on_their_first_point', all(p['pts'][0] == p['pts'][-1] for k, p in P.items() if k != 'mainland'))
pts = [q for p in P.values() for q in p['pts']]
check('every_point_in_the_socal_box', pts and all(32.0 <= la <= 34.5 and -121.0 <= lo <= -117.0 for la, lo in pts))
check('no_fill_or_polygon_hint_in_the_data', all(set(p) <= {'id', 'name', 'cfr', 'closed', 'shoreward', 'pts'} for p in P.values()), [sorted(p) for p in P.values()][:2])
check('shoreward_side_named_per_piece', all(p.get('shoreward') in ('left', 'right') for p in P.values()))
# first and last points typed by hand from the eCFR text (50 CFR 660.72, eCFR as of Dec 15, 2026)
HAND = {'mainland': [(0, 34, 27.00, 120, 33.31), (36, 33, 37.47, 118, 16.62), (63, 32, 33.59, 117, 17.89)],
        'n-channel-islands': [(0, 34, 8.40, 120, 33.78), (17, 33, 58.76, 119, 32.27)],
        'san-clemente': [(0, 33, 3.73, 118, 36.98), (11, 33, 3.27, 118, 38.56)],
        'catalina': [(0, 33, 28.01, 118, 37.42), (16, 33, 25.65, 118, 34.11)],
        'santa-barbara-island': [(0, 33, 31.77, 119, 3.41), (5, 33, 30.67, 119, 0.88)],
        'tanner-bank': [(0, 32, 45.53, 119, 13.28), (2, 32, 38.45, 119, 4.92)],
        'san-nicolas': [(4, 33, 11.6, 119, 27.26), (8, 33, 20.73, 119, 27.33)],
        'cortes-bank': [(4, 32, 24.37, 119, 3.69), (6, 32, 26.04, 119, 0.46)]}
bad = [(k, i) for k, rows in HAND.items() for i, a, b, c, d in rows if k in P and P[k]['pts'][i] != [dm(a, b), -dm(c, d)]]
check('waypoints_match_the_ecfr_text', not bad and all(k in P for k in HAND), bad)
src = line.get('source', {})
check('line_source_fields', src.get('url', '').startswith('https://www.ecfr.gov/') and re.match(r'^\d{4}-\d{2}-\d{2}$', src.get('ecfrDate', '')) and re.match(r'^\d{4}-\d{2}-\d{2}$', src.get('verifiedOn', '')) and '660.72' in src.get('title', ''), src)
FIELDS = {'effectiveFrom', 'effectiveTo', 'jurisdiction', 'speciesGroup', 'mode', 'lineId', 'prohibitedSide', 'sourceUrl', 'sourceVersion', 'verifiedOn'}
R = D.get('rules', [])
check('rules_have_every_field', R and all(FIELDS <= set(r) for r in R), [sorted(FIELDS - set(r)) for r in R])
check('rules_sourced_and_dated', all(r['sourceUrl'].startswith('https://wildlife.ca.gov/') and r['sourceVersion'] and re.match(r'^\d{4}-\d{2}-\d{2}$', r['verifiedOn']) for r in R))
check('line_rules_name_the_line_and_a_side', all((r['mode'] == 'line') == (r['lineId'] == line.get('id') and r['prohibitedSide'] in ('seaward', 'shoreward')) and (r['mode'] == 'line' or r['prohibitedSide'] is None) for r in R) and all(r['mode'] in ('line', 'closed', 'allDepths') for r in R))
check('nothing_in_2027_or_later', all(r['effectiveTo'] <= '2026-12-31' and r['effectiveFrom'] >= '2026-01-01' for r in R))
days = [dt.date(2026, 1, 1) + dt.timedelta(n) for n in range(365)]
cover = {g: [sum(1 for r in R if r['speciesGroup'] == g and r['effectiveFrom'] <= d.isoformat() <= r['effectiveTo']) for d in days] for g in ('nearshore', 'shelf')}
check('each_group_has_exactly_one_rule_every_day_of_2026', all(c == [1] * 365 for c in cover.values()), {g: (c.count(0), max(c)) for g, c in cover.items()})
want = [('2026-01-01', '2026-03-31', 'nearshore', 'closed', None), ('2026-01-01', '2026-03-31', 'shelf', 'closed', None),
        ('2026-04-01', '2026-06-30', 'nearshore', 'allDepths', None), ('2026-04-01', '2026-06-30', 'shelf', 'allDepths', None),
        ('2026-07-01', '2026-09-30', 'nearshore', 'line', 'seaward'), ('2026-07-01', '2026-09-30', 'shelf', 'line', 'seaward'),
        ('2026-10-01', '2026-12-31', 'nearshore', 'closed', None), ('2026-10-01', '2026-12-31', 'shelf', 'line', 'shoreward')]
check('the_2026_california_rules', sorted((r['effectiveFrom'], r['effectiveTo'], r['speciesGroup'], r['mode'], r['prohibitedSide']) for r in R) == sorted(want), R)


def strings(x):
    if isinstance(x, str): yield x
    elif isinstance(x, dict):
        for k, v in x.items(): yield k; yield from strings(v)
    elif isinstance(x, list):
        for v in x: yield from strings(v)


check('no_open_or_legal_in_the_data', not [s for s in strings(D) if WORDS.search(s)], [s for s in strings(D) if WORDS.search(s)][:5])
try:
    fx = os.path.join(ROOT, json.load(open(os.path.join(ROOT, 'tools', 'suites.json')))['fixture'], 'rockfish.json')
    check('the_gate_fixture_has_the_same_file', os.path.isfile(fx) and open(fx, 'rb').read() == open(DATA, 'rb').read(), fx)
except Exception as e:
    fx = None
    check('the_gate_fixture_has_the_same_file', False, e)
# the file is made by the pipeline, never edited by hand: regenerating it gives the committed copy (and the fixture's) byte for byte
try:
    tmp = os.path.join(tempfile.mkdtemp(prefix='rf-'), 'rockfish.json')
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'pipeline', 'rockfish_line.py'), '--out', tmp], capture_output=True, text=True, encoding='utf-8', timeout=120)
    regen = open(tmp, 'rb').read() if p.returncode == 0 and os.path.isfile(tmp) else None
    check('pipeline_regenerates_the_data_file_byte_for_byte', regen is not None and regen == open(DATA, 'rb').read(), (p.returncode, (p.stderr or '')[-300:]))
    check('pipeline_regenerates_the_fixture_copy_byte_for_byte', regen is not None and fx and regen == open(fx, 'rb').read(), fx)
except Exception as e:
    check('pipeline_regenerates_the_data_file_byte_for_byte', False, e)
# a revision that only goes up (YYYYMMDDnn): offline, the newest saved copy is the one shown
check('data_has_a_revision', isinstance(D.get('revision'), int) and re.match(r'^20\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{2}$', str(D['revision'])) is not None, D.get('revision'))
check('data_exempt_text_is_exact', D.get('exempt') == 'Shore anglers and spear divers are exempt.', D.get('exempt'))


# ---------------------------------------------------------------- the service worker, the minify check, the wording
def rd(*a): return open(os.path.join(ROOT, *a), encoding='utf-8').read()
sw = rd('web', 'sw.js')
check('sw_shell_lists_rockfish_js_and_its_data', "'rockfish.js'" in sw and "'data/rockfish.json'" in sw, '')
dl = next((l for l in sw.splitlines() if 'accuracy' in l and r'\/data\/(' in l), '')
check('sw_serves_rockfish_data_network_first', bool(dl) and re.search(r'\|rockfish[|)]', dl) is not None, dl[:200])
check('minify_script_parse_checks_rockfish_js', re.search(r'for f in [^;]*\brockfish\.js\b', rd('tools', 'minify_web.sh')) is not None)
check('daily_workflow_parse_checks_rockfish_js', re.search(r'for f in [^;]*web/rockfish\.js\b', rd('.github', 'workflows', 'daily.yml')) is not None)
check('data_says_spear_divers', 'spear divers' in D.get('exempt', '') and 'spear divers' in rd('web', 'rockfish.js'), D.get('exempt'))


# ---------------------------------------------------------------- geometry helpers (independent of the app's)
def in_ring(r, la, lo):
    c, j = False, len(r) - 1
    for i in range(len(r)):
        (ya, xa), (yb, xb) = r[i], r[j]
        if (ya > la) != (yb > la) and lo < (xb - xa) * (la - ya) / (yb - ya) + xa: c = not c
        j = i
    return c


K = math.cos(math.radians(33.4))
def xy(q): return (q[1] * K, q[0])
def cross(a, b, p): a, b, p = xy(a), xy(b), xy(p); return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
def seg_dist(a, b, p):
    a, b, p = xy(a), xy(b), xy(p); dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(a[0] + t * dx - p[0], a[1] + t * dy - p[1])


LAND = (P['mainland']['pts'] + [[32.0, -116.0], [35.0, -116.0], [35.0, P['mainland']['pts'][0][1]]]) if 'mainland' in P else []
def shoreward_of(piece, q): return in_ring(LAND if piece == 'mainland' else P[piece]['pts'], q[0], q[1])
# a point shoreward and one seaward of each piece, a few miles from it (checked here against the data, not the app)
FIX = {'mainland': ((33.62, -118.0), (33.50, -118.0)), 'n-channel-islands': ((34.00, -119.75), (34.15, -119.75)),
       'san-clemente': ((32.90, -118.50), (32.90, -118.65)), 'catalina': ((33.40, -118.42), (33.33, -118.62)),
       'santa-barbara-island': ((33.475, -119.035), (33.40, -119.03)), 'tanner-bank': ((32.70, -119.12), (32.60, -119.20)),
       'san-nicolas': ((33.25, -119.50), (33.15, -119.50)), 'cortes-bank': ((32.47, -119.12), (32.40, -119.25))}
if len(P) == 8:
    check('fixture_points_sit_either_side_of_each_piece', all(shoreward_of(k, s) and not shoreward_of(k, w) for k, (s, w) in FIX.items()))


def esbuild_copy():
    npx = shutil.which('npx')
    if not npx: return None, 'no npx'
    try:
        p = subprocess.run([npx, '--yes', 'esbuild@0.25.0', os.path.join(ROOT, 'web', 'rockfish.js'), '--minify-whitespace', '--minify-syntax', '--log-level=warning'],
                           capture_output=True, text=True, encoding='utf-8', timeout=180)
    except Exception as e:
        return None, str(e)
    if p.returncode != 0 or not p.stdout.strip(): return None, (p.stderr or '')[-300:]
    return p.stdout, ''


async def run():
    code, why = esbuild_copy() if os.path.isfile(os.path.join(ROOT, 'web', 'rockfish.js')) else (None, 'no web/rockfish.js')
    print(f'NOTE rockfish.js served {"esbuild-minified (" + str(len(code)) + " bytes)" if code else "as written: " + why}', flush=True)
    exe = os.environ.get('SCB_CHROME', '/usr/bin/google-chrome')
    async with async_playwright() as pw:
        b = await pw.chromium.launch(executable_path=exe or None, args=['--no-sandbox'])
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
        await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.tipsSeen', '1'); } catch (e) {}")
        if code:
            async def mini(route): await route.fulfill(body=code, content_type='application/javascript')
            await ctx.route('**/rockfish.js', mini)
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; rfreq = []
        pg.on('request', lambda r: rfreq.append(r.url) if r.url.split('?')[0].endswith('data/rockfish.json') else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
        await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(1200)
        ok = await pg.evaluate("!!(window.sfcRockfish && window.sfcRockfish.ctl && typeof window.sfcRockfish.status === 'function' && typeof window.sfcRockfish.ticks === 'function')")
        check('module_loaded_with_its_api', ok)
        if not ok:
            check('no_page_errors', not errs, errs[:3]); await b.close(); return
        await pg.evaluate("async () => { window.__rfD = await (await fetch('data/rockfish.json')).json(); }")
        lbl = await pg.evaluate("(() => { const i = document.querySelector('#lRf'); return i ? { on: i.checked, txt: i.closest('label').textContent.trim(), hidden: i.closest('label').hidden } : null; })()")
        check('layers_switch_present_and_off_by_default', lbl and not lbl['on'] and not lbl['hidden'] and 'rockfish' in lbl['txt'].lower(), lbl)
        PANE = "(() => { const p = sfcT.map.getPane('rockfish'); return p ? [...p.querySelectorAll('path')].filter(x => (x.getAttribute('d') || '').length > 4).length : -1; })()"
        check('nothing_drawn_while_off', await pg.evaluate(PANE) <= 0 and await pg.evaluate("!document.querySelector('#rfChip') || document.querySelector('#rfChip').hidden"))

        # ---- the rules by Pacific calendar day
        ST = "([iso, where]) => { const s = window.sfcRockfish.status(window.__rfD, Date.parse(iso), where || null, ll => ll.lat < 32.53 && ll.lng > -117.3); return { state: s.state, sides: s.sides, day: s.day, text: s.text, short: s.short }; }"
        async def st(iso, where=None): return await pg.evaluate(ST, [iso, where])
        cases = [('2026-03-31T23:59:59-07:00', 'noLine', []), ('2026-04-01T00:00:00-07:00', 'noLine', []),
                 ('2026-04-01T03:00:00Z', 'noLine', []),   # 8 PM Mar 31 in California: still the closed season
                 ('2026-06-30T23:59:59-07:00', 'noLine', []), ('2026-07-01T00:00:00-07:00', 'line', ['seaward']),
                 ('2026-09-30T23:59:59-07:00', 'line', ['seaward']), ('2026-10-01T00:00:00-07:00', 'line', ['shoreward']),
                 ('2026-10-01T05:00:00Z', 'line', ['seaward']),    # 10 PM Sep 30 in California: the side hasn't flipped yet
                 ('2026-12-31T23:59:59-08:00', 'line', ['shoreward']), ('2027-01-01T00:00:00-08:00', 'unverified', []),
                 ('2027-01-01T05:00:00Z', 'line', ['shoreward']),  # 9 PM Dec 31 in California
                 ('2025-12-31T23:59:59-08:00', 'unverified', []), ('2026-01-01T00:00:00-08:00', 'noLine', [])]
        for iso, state, sides in cases:
            s = await st(iso)
            check(f'pacific_day_{iso}', s['state'] == state and s['sides'] == sides, (s['state'], s['sides'], s['day']))
        a, c = await st('2026-03-31T23:59:59-07:00'), await st('2026-04-01T00:00:00-07:00')
        check('mar31_closed_apr1_no_depth_limit', 'closed' in a['text'] and 'Mar 31, 2026' in a['text'] and 'No depth limit' in c['text'] and 'Apr 1' in c['text'] and 'Jun 30, 2026' in c['text'], (a['text'], c['text']))
        s9, s10 = await st('2026-09-30T12:00:00-07:00'), await st('2026-10-01T12:00:00-07:00')
        check('sep30_text_seaward', s9['text'].startswith('Boat-based take of rockfish, cabezon, greenlings and lingcod prohibited seaward of this line, Jul 1') and 'Sep 30, 2026.' in s9['text'], s9['text'])
        check('oct1_text_shoreward_and_nearshore_closed', s10['text'].startswith('Boat-based take of shelf and slope rockfish and lingcod prohibited shoreward of this line, Oct 1') and 'Dec 31, 2026' in s10['text'] and re.search(r'nearshore rockfish, cabezon and greenlings[^.]*closed', s10['text']), s10['text'])
        # Oct-Dec: both groups at once, in the collapsed chip and at the start of the full text (the nearshore closure never hidden)
        sh10 = s10['short']
        check('oct_short_text_names_both_groups', '50 fm line' in sh10 and re.search(r'shelf[^·]*prohibited shoreward', sh10) and re.search(r'nearshore[^·]*closed', sh10), sh10)
        first2 = ' '.join(re.split(r'(?<=\.) ', s10['text'])[:2])
        check('oct_long_text_names_both_groups_first', 'shelf and slope rockfish and lingcod prohibited shoreward' in first2 and re.search(r'nearshore rockfish, cabezon and greenlings closed', first2), s10['text'])
        for s in (a, c, s9, s10):
            check(f'verified_text_ends_right_{s["day"]}',re.search(r'Shore anglers and spear divers are exempt\. Exclusion areas and reserves still apply\. Verified Dec 16, 2026( \(\d+ days ago\))?\. Check CDFW before fishing\.$', s['text']), s['text'])
        s27 = await st('2027-01-01T00:00:00-08:00')
        check('2027_says_not_verified_and_no_line', 'not verified' in s27['text'] and 'no line' in s27['text'].lower() and 'Check CDFW before fishing.' in s27['text'], s27['text'])
        y27 = [(dt.datetime(2027, 1, 1, 20, tzinfo=dt.timezone.utc) + dt.timedelta(n)).isoformat() for n in range(365)] + ['2027-12-31T23:59:59-08:00', '2027-07-15T03:00:00Z']
        res = await pg.evaluate("isos => isos.map(i => window.sfcRockfish.status(window.__rfD, Date.parse(i)).state)", y27)
        check('every_day_of_2027_not_verified', res and all(x == 'unverified' for x in res), [y for y, x in zip(y27, res) if x != 'unverified'][:5])
        y26 = [(dt.datetime(2026, 1, 1, 20, tzinfo=dt.timezone.utc) + dt.timedelta(n)).isoformat() for n in range(365)]
        res = await pg.evaluate("isos => isos.map(i => window.sfcRockfish.status(window.__rfD, Date.parse(i)))", y26)
        check('every_day_of_2026_verified', all(x['state'] in ('line', 'noLine') for x in res), [y for y, x in zip(y26, res) if x['state'] not in ('line', 'noLine')][:5])
        check('every_verified_state_says_exclusion_areas_and_reserves_still_apply', all('Exclusion areas and reserves still apply.' in x['text'] for x in res), [x['day'] for x in res if 'Exclusion areas and reserves still apply.' not in x['text']][:3])
        fresh, stale = await st('2026-12-20T12:00:00-08:00'), await st('2026-12-31T12:00:00-08:00')
        check('stale_data_says_how_old', 'days ago' not in fresh['text'] and 'Verified Dec 16, 2026 (15 days ago).' in stale['text'], (fresh['text'], stale['text']))
        out = [await st('2026-10-15T12:00:00-07:00', w) for w in ({'lat': 35.2, 'lng': -120.9}, {'lat': 32.45, 'lng': -117.15}, {'lat': 33.0, 'lng': -125.0})]
        inn = await st('2026-10-15T12:00:00-07:00', {'lat': 33.6, 'lng': -118.0})
        check('outside_coverage_is_its_own_state', all(o['state'] == 'outside' and 'Southern California' in o['text'] for o in out) and inn['state'] == 'line', [o['state'] for o in out] + [inn['state']])
        texts = [x['text'] + ' ' + x['short'] for x in res] + [s27['text'], s27['short']] + [o['text'] + ' ' + o['short'] for o in out]
        check('no_open_or_legal_in_any_status', not [t for t in texts if WORDS.search(t)], [t for t in texts if WORDS.search(t)][:3])
        distinct = {x['short'] for x in res} | {s27['short']} | {o['short'] for o in out}
        check('the_states_read_differently', len(distinct) >= 4, distinct)

        # ---- a malformed or unknown rules file is "not verified" on every day: never a line, never "No depth limit"
        def bad(name, f):
            d = copy.deepcopy(D); f(d); return name, d
        def rl(d, frm, grp): return next(r for r in d['rules'] if r['effectiveFrom'] == frm and r['speciesGroup'] == grp)
        def put(d, frm, grp, **kw): rl(d, frm, grp).update(kw)
        BAD = [bad('unknown_mode', lambda d: put(d, '2026-04-01', 'nearshore', mode='depthOnly')),
               bad('unknown_mode_with_a_line', lambda d: put(d, '2026-10-01', 'shelf', mode='lineish')),
               bad('mode_missing', lambda d: rl(d, '2026-04-01', 'shelf').pop('mode')),
               bad('bad_side', lambda d: put(d, '2026-07-01', 'shelf', prohibitedSide='inshore')),
               bad('line_without_a_side', lambda d: put(d, '2026-10-01', 'shelf', prohibitedSide=None)),
               bad('closed_with_a_side', lambda d: put(d, '2026-01-01', 'shelf', prohibitedSide='seaward')),
               bad('missing_line_id', lambda d: put(d, '2026-07-01', 'nearshore', lineId='rca40')),
               bad('line_id_null', lambda d: put(d, '2026-10-01', 'shelf', lineId=None)),
               bad('impossible_date', lambda d: put(d, '2026-04-01', 'shelf', effectiveTo='2026-06-31')),
               bad('date_not_zero_padded', lambda d: put(d, '2026-07-01', 'nearshore', effectiveFrom='2026-7-01')),
               bad('dates_reversed', lambda d: put(d, '2026-01-01', 'nearshore', effectiveFrom='2026-03-31', effectiveTo='2026-01-01')),
               bad('verified_not_a_date', lambda d: put(d, '2026-10-01', 'nearshore', verifiedOn='Dec 16')),
               bad('overlapping_rules', lambda d: put(d, '2026-04-01', 'shelf', effectiveTo='2026-07-01')),
               bad('unknown_group', lambda d: put(d, '2026-07-01', 'shelf', speciesGroup='slope')),
               bad('no_revision', lambda d: d.pop('revision', None)),
               bad('revision_not_a_number', lambda d: d.update(revision='2026121701')),
               bad('no_coverage', lambda d: d.pop('coverage')),
               bad('coverage_upside_down', lambda d: d['coverage'].update(south=35.0)),
               bad('line_source_date_missing', lambda d: d['lines'][0]['source'].pop('verifiedOn')),
               bad('piece_without_points', lambda d: d['lines'][0]['pieces'][0].update(pts=[[33.0, -118.0]])),
               bad('rules_not_a_list', lambda d: d.update(rules={'a': 1}))]
        isos = ['2026-02-01T12:00:00-08:00', '2026-05-01T12:00:00-07:00', '2026-08-01T12:00:00-07:00', '2026-10-15T12:00:00-07:00']
        for name, d in BAD:
            res = await pg.evaluate("([d, isos]) => isos.map(i => { try { const s = window.sfcRockfish.status(d, Date.parse(i)); return { state: s.state, sides: s.sides, text: s.text, short: s.short }; } catch (e) { return { state: 'threw ' + e } } })", [d, isos])
            good = all(r['state'] == 'unverified' and r['sides'] == [] and 'not verified' in r['text'] and 'not verified' in r['short'] and 'No depth limit' not in r['text'] and 'no depth limit' not in r['short'] for r in res)
            check(f'malformed_{name}_is_not_verified', good, [(r['state'], r.get('short')) for r in res])
        # only an explicit allDepths rule says "No depth limit"
        ok = await pg.evaluate("([d]) => window.sfcRockfish.status(d, Date.parse('2026-05-01T12:00:00-07:00')).text", [D])
        check('all_depths_says_no_depth_limit', 'No depth limit' in ok, ok)

        # ---- ticks: on the prohibited side, for a point either side of every piece; and every tick against the rings
        TK = """([iso]) => { const R = window.sfcRockfish, m = sfcT.map, s = R.status(window.__rfD, Date.parse(iso));
            return { sides: s.sides, ticks: R.ticks(window.__rfD, s.sides, q => m.project(q, 13), p => m.unproject(p, 13), { gap: 20, len: 7 }) }; }"""
        for iso, side in (('2026-09-30T12:00:00-07:00', 'seaward'), ('2026-10-01T12:00:00-07:00', 'shoreward')):
            r = await pg.evaluate(TK, [iso]); T = r['ticks']
            check(f'ticks_{side}_cover_every_segment', len({(t['piece'], t['seg']) for t in T}) == 155 and all(t['side'] == side for t in T), (len(T), len({(t['piece'], t['seg']) for t in T})))
            check(f'ticks_{side}_are_short', T and all(0 < math.dist(xy(t['base']), xy(t['tip'])) < .003 for t in T))
            for k, (s, w) in FIX.items():
                segs = list(zip(P[k]['pts'], P[k]['pts'][1:]))
                for name, q, toward in (('shore_point', s, side == 'shoreward'), ('sea_point', w, side == 'seaward')):
                    i = min(range(len(segs)), key=lambda j: seg_dist(*segs[j], q))
                    mine = [t for t in T if t['piece'] == k and t['seg'] == i]
                    q_left = cross(*segs[i], q) > 0
                    good = bool(mine) and all((cross(*segs[i], t['tip']) > 0) == (q_left if toward else not q_left) for t in mine)
                    check(f'ticks_{side}_{k}_{name}', good, (i, len(mine)))
            wrong = [t for t in T if shoreward_of(t['piece'], t['tip']) != (side == 'shoreward')]
            check(f'ticks_{side}_every_tip_on_the_prohibited_side', not wrong, [(t['piece'], t['seg']) for t in wrong[:8]])

        LOW = "([iso, z]) => { const R = window.sfcRockfish, m = sfcT.map, s = R.status(window.__rfD, Date.parse(iso)); return R.ticks(window.__rfD, s.sides, q => m.project(q, z), p => m.unproject(p, z)); }"
        for z in (7, 8):
            for iso, side in (('2026-09-30T12:00:00-07:00', 'seaward'), ('2026-10-01T12:00:00-07:00', 'shoreward')):
                T = await pg.evaluate(LOW, [iso, z]); per = {k: sum(1 for t in T if t['piece'] == k) for k in P}
                check(f'low_zoom_{z}_{side}_every_piece_has_at_least_three_ticks', all(per[k] >= 3 for k in P) and all(t['side'] == side for t in T), per)
                wrong = [t for t in T if shoreward_of(t['piece'], t['tip']) != (side == 'shoreward')]
                check(f'low_zoom_{z}_{side}_ticks_on_the_prohibited_side', not wrong, [(t['piece'], t['seg']) for t in wrong[:6]])

        # ---- the layer on the map: the clock fixed through the controller, the switch, the chip
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-15T12:00:00-07:00'))")
        await pg.evaluate("(() => { const i = document.querySelector('#lRf'); if (!i.checked) i.click(); })()")
        await pg.evaluate("window.dispatchEvent(new CustomEvent('sfc-test-view', { detail: { lat: 33.6, lon: -118.05, z: 10 } }))")
        await pg.wait_for_timeout(1500)
        dr = await pg.evaluate("window.sfcRockfish.ctl.drawn()")
        check('switch_on_draws_the_line_with_ticks', await pg.evaluate("sfcT.S.rf === true") and dr['state'] == 'line' and dr['lines'] >= 8 and dr['ticks'] > 0 and await pg.evaluate(PANE) >= 2, dr)
        check('no_fill_on_any_path', await pg.evaluate("[...sfcT.map.getPane('rockfish').querySelectorAll('path')].every(p => (p.getAttribute('fill') || 'none') === 'none')"))
        BASES = [('chart', None, None), ('gray', None, None), ('sat', None, None), ('temps', 'temp', None), ('temps', 'chl', None), ('wind', None, None), ('gray', None, 'now')]
        for mode, ov, cur in BASES:
            await pg.evaluate("""([mode, ov, cur]) => { document.querySelector(`#modes [data-mode="${mode}"]`).click();
                if (ov) document.querySelector(`#overlays [data-ov="${ov}"]`).click();
                document.querySelector(`#curMode [data-cur="${cur || 'off'}"]`).click(); }""", [mode, ov, cur])
            await pg.wait_for_timeout(900)
            v = await pg.evaluate("""() => { const m = sfcT.map, p = m.getPane('rockfish'), cs = getComputedStyle(p), z = +cs.zIndex;
                const others = ['relief', 'sat', 'chart', 'water', 'depth', 'wind', 'cur', 'lines'].map(n => m.getPane(n)).filter(Boolean).map(e => +getComputedStyle(e).zIndex || 0);
                const vr = m.getContainer().getBoundingClientRect(), paths = [...p.querySelectorAll('path')].filter(x => (x.getAttribute('d') || '').length > 4);
                const seen = paths.filter(x => { const r = x.getBoundingClientRect(); return r.right > vr.left && r.left < vr.right && r.bottom > vr.top && r.top < vr.bottom; }).length;
                const strokes = [...new Set(paths.map(x => x.getAttribute('stroke')))];
                const o = document.querySelector('#rfOff'), b = o.getBoundingClientRect(), hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
                const offTop = b.width >= 40 && b.bottom <= innerHeight && !!hit && !!hit.closest('#rfOff');
                return { mode: sfcT.S.mode, ov: sfcT.S.ov, cur: sfcT.S.cur, z, top: Math.max(...others), shown: cs.display !== 'none' && cs.visibility !== 'hidden' && +cs.opacity === 1, seen, strokes, offTop }; }""")
            check(f'line_clear_over_{mode}{"_" + ov if ov else ""}{"_currents" if cur else ""}', v['mode'] == mode and (not ov or v['ov'] == ov) and (v['cur'] == (cur or 'off')) and v['shown'] and v['z'] > v['top'] and v['seen'] >= 2 and len(v['strokes']) >= 2, v)
            check(f'off_button_on_top_over_{mode}{"_" + ov if ov else ""}{"_currents" if cur else ""}', v['offTop'], v)
        await pg.evaluate("""() => { document.querySelector('#curMode [data-cur="off"]').click(); document.querySelector('#modes [data-mode="gray"]').click(); }""")
        # the side flips on the map with the date, and the no-line states draw nothing
        for iso, state, side in (('2026-09-15T12:00:00-07:00', 'line', 'seaward'), ('2026-02-01T12:00:00-08:00', 'noLine', None),
                                 ('2026-05-01T12:00:00-07:00', 'noLine', None), ('2027-01-05T12:00:00-08:00', 'unverified', None),
                                 ('2026-10-15T12:00:00-07:00', 'line', 'shoreward')):
            await pg.evaluate("iso => window.sfcRockfish.ctl.at(Date.parse(iso))", iso); await pg.wait_for_timeout(300)
            dr = await pg.evaluate("window.sfcRockfish.ctl.drawn()")
            chip = await pg.evaluate("(() => { const c = document.querySelector('#rfChip'); return c && !c.hidden ? c.textContent : null; })()")
            n = await pg.evaluate(PANE)
            good = dr['state'] == state and chip and ((n >= 2 and dr['side'] == [side]) if side else (n <= 0 and dr['ticks'] == 0))
            check(f'map_{state}_{iso[:10]}', good, (dr, n, chip))
        # a running session picks up in-season edits: the rules file is fetched again when the Pacific day changes (not otherwise)
        n0 = len(rfreq)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-15T18:00:00-07:00'))"); await pg.wait_for_timeout(800)
        n1 = len(rfreq)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-16T12:00:00-07:00'))"); await pg.wait_for_timeout(1200)
        n2 = len(rfreq)
        check('rules_file_fetched_again_after_a_day_change', n1 == n0 and n2 == n1 + 1 and await pg.evaluate("window.sfcRockfish.ctl.drawn().day") == '2026-10-16', (n0, n1, n2))
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-15T12:00:00-07:00'))"); await pg.wait_for_timeout(800)
        # the chip judges coverage by what is drawn: the rule shows wherever a piece of the line is on screen
        SHORT = "(() => { const c = document.querySelector('#rfChip'); return c && !c.hidden ? document.querySelector('#rfShort').textContent : null; })()"
        for name, la, lo, z, want in (('conception_centre_north_of_coverage', 34.47, -120.2, 9, 'line'), ('off_san_diego_south_of_the_border', 32.45, -117.15, 9, 'line'),
                                      ('baja_no_line_in_view', 30.0, -116.0, 9, 'outside')):
            await pg.evaluate("([la, lo, z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', { detail: { lat: la, lon: lo, z } }))", [la, lo, z]); await pg.wait_for_timeout(1300)
            dr, sh, n = await pg.evaluate("window.sfcRockfish.ctl.drawn()"), await pg.evaluate(SHORT), await pg.evaluate(PANE)
            check(f'coverage_{name}', dr['state'] == want and sh and (('50 fm line' in sh and dr['ticks'] > 0 and n >= 2) if want == 'line' else 'Southern California only' in sh), (dr, sh, n))
        await pg.evaluate("window.dispatchEvent(new CustomEvent('sfc-test-view', { detail: { lat: 33.6, lon: -118.05, z: 10 } }))"); await pg.wait_for_timeout(1200)
        check('chip_is_a_status_region', await pg.evaluate("document.querySelector('#rfChip').getAttribute('role')") == 'status')
        sh = await pg.evaluate(SHORT)
        check('chip_short_text_names_the_side', 'shoreward' in sh and 'seaward' not in sh.replace('shoreward', ''), sh)
        await pg.evaluate("window.sfcRockfish.ctl.at(null)")
        dr = await pg.evaluate("window.sfcRockfish.ctl.drawn()")
        check('without_a_test_time_it_uses_the_clock', dr['day'] == await pg.evaluate("window.sfcRockfish.pacificDay(Date.now())"), dr)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-15T12:00:00-07:00'))")
        # the chip: tap for the dated text, then the one-tap off
        await pg.click('#rfMore'); await pg.wait_for_timeout(300)
        full = await pg.evaluate("(() => { const t = document.querySelector('#rfText'); return t && !t.hidden ? t.textContent : ''; })()")
        check('chip_opens_the_dated_text_with_a_cdfw_link', 'prohibited shoreward of this line' in full and 'Verified Dec 16, 2026' in full and await pg.evaluate("!!document.querySelector('#rfText a[href^=\"https://wildlife.ca.gov/\"]')"), full)
        layer_words = await pg.evaluate("document.querySelector('#rfChip').textContent + ' ' + document.querySelector('#rfChip').innerHTML + ' ' + document.querySelector('#lRf').closest('label').textContent")
        check('no_open_or_legal_in_the_chip_or_switch', not WORDS.search(layer_words), WORDS.findall(layer_words))
        if not await pg.evaluate("sfcT.S.mpa"): await pg.evaluate("document.querySelector('#lMpa').click()")
        await pg.evaluate("window.dispatchEvent(new CustomEvent('sfc-test-view', { detail: { lat: 34.0, lon: -119.7, z: 10 } }))"); await pg.wait_for_timeout(1200)
        SNAP = "(() => ({ boxes: [...document.querySelectorAll('input[type=checkbox]')].filter(i => i.id !== 'lRf').map(i => i.id + ':' + i.checked).join(','), mpa: sfcT.S.mpa, mpaCanvas: sfcT.map.getPane('lines').querySelectorAll('canvas').length, mode: sfcT.S.mode, cur: sfcT.S.cur }))()"
        before = await pg.evaluate(SNAP)
        await pg.click('#rfOff'); await pg.wait_for_timeout(600)
        after = await pg.evaluate(SNAP)
        offd = await pg.evaluate("({ rf: sfcT.S.rf, box: document.querySelector('#lRf').checked, chip: !document.querySelector('#rfChip') || document.querySelector('#rfChip').hidden })")
        check('one_tap_off_turns_the_layer_off', offd['rf'] is False and not offd['box'] and offd['chip'] and await pg.evaluate(PANE) <= 0, offd)
        check('one_tap_off_moves_focus_to_the_layers_control', await pg.evaluate("document.activeElement && document.activeElement.id") == 'btnLayers', await pg.evaluate("document.activeElement && (document.activeElement.id || document.activeElement.tagName)"))
        check('one_tap_off_leaves_reserves_and_other_layers', before == after and after['mpa'] is True and after['mpaCanvas'] >= 1, (before, after))
        await pg.evaluate("document.querySelector('#lRf').click()"); await pg.wait_for_timeout(500)
        check('switch_turns_it_back_on', await pg.evaluate("sfcT.S.rf === true") and await pg.evaluate(PANE) >= 2)
        # a refetch that brings a lower revision (a late answer, no service worker in between) never replaces newer rules already loaded
        R0 = D.get('revision') if isinstance(D.get('revision'), int) else 2026121700
        n0 = len(rfreq)
        async def newer_file(route): await route.fulfill(body=json.dumps(revised(R0 + 50, '2026-12-16', True)), content_type='application/json')
        await ctx.route('**/data/rockfish.json*', newer_file)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-18T12:00:00-07:00'))"); await pg.wait_for_timeout(1500)
        d1 = await pg.evaluate("window.sfcRockfish.ctl.drawn()")
        await ctx.unroute('**/data/rockfish.json*', newer_file)
        async def older_file(route): await route.fulfill(body=json.dumps(revised(R0 + 49, '2026-12-16', False)), content_type='application/json')
        await ctx.route('**/data/rockfish.json*', older_file)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-19T12:00:00-07:00'))"); await pg.wait_for_timeout(1500)
        d2 = await pg.evaluate("window.sfcRockfish.ctl.drawn()")
        await ctx.unroute('**/data/rockfish.json*', older_file)
        check('page_never_steps_back_to_a_lower_revision', len(rfreq) >= n0 + 2 and d1['state'] == 'noLine' and d2['day'] == '2026-10-19' and d2['state'] == 'noLine' and d2['lines'] == 0
              and 'closed in all waters' in d2['text'], (len(rfreq) - n0, d1['state'], d2))
        # a rules file with an unknown mode, fetched at the next Pacific day: the chip says not verified and nothing is drawn
        weird = copy.deepcopy(D); rl(weird, '2026-10-01', 'shelf')['mode'] = 'depthOnly'
        async def weird_file(route): await route.fulfill(body=json.dumps(weird), content_type='application/json')
        await ctx.route('**/data/rockfish.json*', weird_file)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-17T12:00:00-07:00'))"); await pg.wait_for_timeout(1500)
        dr, sh = await pg.evaluate("window.sfcRockfish.ctl.drawn()"), await pg.evaluate(SHORT)
        check('map_malformed_file_not_verified_and_no_line', dr['state'] == 'unverified' and dr['lines'] == 0 and dr['ticks'] == 0 and await pg.evaluate(PANE) <= 0 and sh and 'not verified' in sh, (dr, sh))
        await ctx.unroute('**/data/rockfish.json*', weird_file)
        check('no_page_errors', not errs, errs[:3])
        await ctx.close()
        await sw_copies(b, code)
        await b.close()


def revised(rev, verified, oct_shelf_closed):
    """A copy of the data file at another revision: the Oct-Dec shelf rule closed (an in-season closure) or as published."""
    d = copy.deepcopy(D); d['revision'] = rev
    for r in d['rules']:
        r['verifiedOn'] = verified
        if r['effectiveFrom'] == '2026-10-01' and r['speciesGroup'] == 'shelf' and oct_shelf_closed:
            r.update(mode='closed', lineId=None, prohibitedSide=None)
    d['lines'][0]['source']['verifiedOn'] = verified
    return d


async def sw_copies(b, code):
    """The real service worker, offline: the data cache and the installed shell each keep a copy of the rules; the newest
    revision is the one shown (either way round), marked as the saved copy, and still after California's midnight. Online, an
    older or broken 200 never replaces a newer saved closure, on screen or in the cache (offline -> older 200 -> offline), nor
    does a late older answer when two fetches race; with no good copy anywhere it is "not verified"."""
    ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
    await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.tipsSeen', '1'); } catch (e) {}")
    if code:
        async def mini(route): await route.fulfill(body=code, content_type='application/javascript')
        await ctx.route('**/rockfish.js', mini)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
    await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
    await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready).then(() => 1)")   # (the app registers it only on https)
    await pg.reload(wait_until='domcontentloaded'); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
    check('sw_worker_in_control', await pg.evaluate("!!navigator.serviceWorker.controller"))
    shell = await pg.evaluate("caches.keys().then(ks => ks.find(k => /^sfc-shell-/.test(k)) || '')")
    check('sw_shell_cache_holds_the_rules', shell and await pg.evaluate("n => caches.open(n).then(c => c.match('data/rockfish.json')).then(r => !!r)", shell), shell)
    hits = []
    async def down(route): hits.append(route.request.url); await route.abort('internetdisconnected')
    await ctx.route('**/data/rockfish.json*', down)
    PUT = """async ([shell, a, b]) => { const u = new URL('data/rockfish.json', location.href).href;
        const put = async (n, d) => (await caches.open(n)).put(u, new Response(typeof d === 'string' ? d : JSON.stringify(d), { headers: { 'Content-Type': 'application/json' } }));
        await put('sfc-data', a); await put(shell, b); }"""
    VIEW = "() => window.dispatchEvent(new CustomEvent('sfc-test-view', { detail: { lat: 33.6, lon: -118.05, z: 10 } }))"
    LOOK = "(() => ({ dr: window.sfcRockfish.ctl.drawn(), short: document.querySelector('#rfShort').textContent, hidden: document.querySelector('#rfChip').hidden }))()"
    R = D.get('revision') if isinstance(D.get('revision'), int) else 2026121700
    # (name, data cache copy, shell copy, the newer copy's verified day, Oct 1 state and side)
    for name, in_data, in_shell, want_day, want_state, want_side in (
            ('newer_in_shell', revised(R, '2026-12-16', False), revised(R + 1, '2026-12-17', True), 'Dec 17, 2026', 'noLine', []),
            ('newer_in_data_cache', revised(R + 2, '2026-12-17', False), revised(R + 1, '2026-12-16', True), 'Dec 17, 2026', 'line', ['shoreward'])):
        await pg.evaluate(PUT, [shell, in_data, in_shell])
        await pg.reload(wait_until='domcontentloaded'); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(800)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-09-30T23:59:30-07:00'))")
        await pg.evaluate("(() => { const i = document.querySelector('#lRf'); if (!i.checked) i.click(); })()")
        await pg.evaluate(VIEW); await pg.wait_for_timeout(1500)
        v = await pg.evaluate(LOOK)
        check(f'sw_{name}_before_midnight_line_seaward_marked_saved', v['dr']['state'] == 'line' and v['dr']['side'] == ['seaward'] and not v['hidden']
              and f'saved copy, verified {want_day}' in v['short'] and f'Saved copy, verified {want_day}' in v['dr']['text'], v)
        await pg.evaluate("window.sfcRockfish.ctl.at(Date.parse('2026-10-01T00:00:30-07:00'))"); await pg.wait_for_timeout(1800)
        v = await pg.evaluate(LOOK)
        check(f'sw_{name}_after_midnight_uses_the_newest_revision', v['dr']['day'] == '2026-10-01' and v['dr']['state'] == want_state and v['dr']['side'] == want_side
              and (v['dr']['lines'] == 0 if want_state == 'noLine' else v['dr']['lines'] >= 8), v)
        check(f'sw_{name}_after_midnight_still_marked_saved', f'saved copy, verified {want_day}' in v['short'] and f'Saved copy, verified {want_day}' in v['dr']['text'], v)
        if want_state == 'noLine':
            check(f'sw_{name}_closure_named', re.search(r'shelf and slope rockfish and lingcod[^.]*closed in all waters', v['dr']['text']) or re.search(r'rockfish, cabezon, greenlings and lingcod closed in all waters', v['dr']['text']), v['dr']['text'])
    check('sw_the_network_was_refused_for_the_rules', len(hits) >= 2, hits)
    await ctx.unroute('**/data/rockfish.json*', down)

    asked = []
    async def network(body):   # the server's answer from now on (None: no connection)
        await ctx.unroute('**/data/rockfish.json*')
        async def h(route):
            asked.append(route.request.url)
            if body is None: await route.abort('internetdisconnected')
            else: await route.fulfill(body=body if isinstance(body, str) else json.dumps(body), content_type='application/json')
        await ctx.route('**/data/rockfish.json*', h)
    async def show(iso='2026-12-17T12:00:00-08:00'):   # the page loaded afresh at instant iso, the layer on, over the mainland line
        await pg.reload(wait_until='domcontentloaded'); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(800)
        await pg.evaluate("iso => window.sfcRockfish.ctl.at(Date.parse(iso))", iso)
        await pg.evaluate("(() => { const i = document.querySelector('#lRf'); if (!i.checked) i.click(); })()")
        await pg.evaluate(VIEW); await pg.wait_for_timeout(1500)
        return await pg.evaluate(LOOK)
    KEPT = """async ([shell]) => { const u = new URL('data/rockfish.json', location.href).href;
        const rev = async n => { const r = await (await caches.open(n)).match(u); if (!r) return null; try { return (await r.json()).revision; } catch (e) { return 'unreadable'; } };
        const extra = (await (await caches.open('sfc-data')).keys()).filter(r => r.url !== u && r.url.split('?')[0] === u).length;
        return extra ? ['extra copies', extra] : [await rev('sfc-data'), await rev(shell)]; }"""
    async def kept(): return await pg.evaluate(KEPT, [shell])
    def closed_saved(v, day='Dec 17, 2026'):   # Dec 17: both groups closed (an in-season closure), from the copy saved on this phone
        return (v['dr']['state'] == 'noLine' and v['dr']['side'] == [] and v['dr']['lines'] == 0 and not v['hidden'] and 'closed in all waters' in v['dr']['text']
                and f'saved copy, verified {day}' in v['short'] and f'Saved copy, verified {day}' in v['dr']['text'])

    # online again with a truly newer revision: the server's copy, not marked as saved, and it becomes the saved one
    await network(revised(R + 5, '2026-12-17', False))
    v = await show('2026-10-15T12:00:00-07:00')
    check('sw_online_copy_not_marked_saved', v['dr']['state'] == 'line' and 'saved copy' not in v['short'].lower() and 'saved copy' not in v['dr']['text'].lower(), v)
    check('sw_online_newer_copy_saved', (await kept())[0] == R + 5, await kept())

    # the hold: a newer saved closure (data cache), the shell and the server one revision older (partial). Offline, then the
    # older 200, then offline again: the newer saved closure throughout, marked saved, and never overwritten
    await network(None)
    await pg.evaluate(PUT, [shell, revised(R + 1, '2026-12-17', True), revised(R, '2026-12-16', False)])
    v = await show()
    check('sw_hold_offline_shows_the_newer_saved_closure', closed_saved(v), v)
    await network(revised(R, '2026-12-16', False)); n0 = len(asked)
    v = await show()
    check('sw_hold_older_200_never_replaces_the_newer_saved_closure', len(asked) > n0 and closed_saved(v), (len(asked) - n0, v))
    check('sw_hold_older_200_never_written_over_it', await kept() == [R + 1, R], await kept())
    await network(None)
    v = await show()
    check('sw_hold_offline_again_still_the_newer_saved_closure', closed_saved(v) and await kept() == [R + 1, R], (v, await kept()))
    # either way round: the newer closure only in the shell, the data cache and the server older
    await pg.evaluate(PUT, [shell, revised(R, '2026-12-16', False), revised(R + 1, '2026-12-17', True)])
    await network(revised(R, '2026-12-16', False)); n0 = len(asked)
    v = await show()
    check('sw_hold_older_200_never_replaces_a_newer_shell_closure', len(asked) > n0 and closed_saved(v), (len(asked) - n0, v))
    await network(None)
    v = await show()
    check('sw_hold_newer_shell_closure_still_shown_offline', closed_saved(v), (v, await kept()))

    # a broken answer (an unknown mode) never replaces a good saved copy, however high its revision; a broken saved copy never counts
    weird = revised(R + 9, '2026-12-17', False); weird['rules'][0]['mode'] = 'depthOnly'
    await pg.evaluate(PUT, [shell, revised(R + 1, '2026-12-17', True), revised(R, '2026-12-16', False)])
    await network(weird)
    v = await show()
    check('sw_broken_200_never_replaces_a_good_saved_copy', closed_saved(v) and (await kept())[0] == R + 1, (v, await kept()))
    await network(None)
    await pg.evaluate(PUT, [shell, weird, revised(R + 1, '2026-12-17', True)])
    v = await show()
    check('sw_broken_saved_copy_with_a_higher_revision_never_counts', closed_saved(v), v)
    # nothing good anywhere (unreadable and broken, online or not): not verified, never a line or "No depth limit"
    def not_verified(v): return v['dr']['state'] == 'unverified' and v['dr']['lines'] == 0 and 'not verified' in v['short'] and 'no depth limit' not in (v['short'] + v['dr']['text']).lower()
    await pg.evaluate(PUT, [shell, '{"revision": 20261217', weird])
    v = await show()
    check('sw_unreadable_and_broken_offline_not_verified', not_verified(v), v)
    await network(weird)
    v = await show()
    check('sw_unreadable_and_broken_online_not_verified', not_verified(v), v)

    # two fetches racing: the newer answer comes first, the older (still newer than what was saved) late. The late one never wins:
    # its fetch gets the newer copy, marked saved, and the data cache keeps the newer
    held = []
    async def hold(route): asked.append(route.request.url); held.append(route)
    # (each its own query, so the browser's HTTP cache can't queue the second behind the first; the worker keeps one copy either way)
    GET = "n => { window.__rf = window.__rf || []; window.__rf.push(fetch('data/rockfish.json?race=' + n, { cache: 'no-cache' }).then(async r => ({ saved: r.headers.get('X-SFC-Saved'), rev: (await r.json()).revision }))); }"
    async def wait_held(n):
        for _ in range(100):
            if len(held) >= n: return True
            await asyncio.sleep(.1)
        return False
    async def race(first_answers, both_at_once):
        """Two fetches held at the server; answered newer first (one at a time, or both at once). Returns the two results."""
        held.clear(); await pg.evaluate("window.__rf = []")
        await ctx.unroute('**/data/rockfish.json*'); await ctx.route('**/data/rockfish.json*', hold)
        await pg.evaluate(GET, 1); ok1 = await wait_held(1)
        await pg.evaluate(GET, 2); ok2 = await wait_held(2)
        if not (ok1 and ok2 and len(held) == 2): return None
        older, newer = first_answers
        body = lambda d: dict(body=json.dumps(d), content_type='application/json')
        if both_at_once:
            await asyncio.gather(held[1].fulfill(**body(newer)), held[0].fulfill(**body(older)))
        else:
            await held[1].fulfill(**body(newer))
            b = await pg.evaluate("window.__rf[1]")
            await held[0].fulfill(**body(older))
            return [await pg.evaluate("window.__rf[0]"), b]
        return [await pg.evaluate("window.__rf[0]"), await pg.evaluate("window.__rf[1]")]
    await network(None)
    await pg.evaluate(PUT, [shell, revised(R, '2026-12-16', False), revised(R, '2026-12-16', False)])
    await show()
    res = await race((revised(R + 2, '2026-12-17', False), revised(R + 3, '2026-12-17', True)), False)
    check('sw_race_late_older_reply_gets_the_newer_copy_marked_saved', res is not None and res[1] == {'saved': None, 'rev': R + 3} and res[0] == {'saved': '1', 'rev': R + 3}, res)
    check('sw_race_late_older_reply_never_written', await kept() == [R + 3, R], await kept())
    await network(None)
    v = await show()
    check('sw_race_offline_after_shows_the_newer_closure', closed_saved(v), v)
    # both answers at the same moment: whichever is weighed first, the newer one is what stays saved
    await pg.evaluate(PUT, [shell, revised(R, '2026-12-16', False), revised(R, '2026-12-16', False)])
    await show()
    res = await race((revised(R + 6, '2026-12-17', False), revised(R + 7, '2026-12-17', True)), True)
    check('sw_race_at_once_newer_kept', res is not None and res[1] == {'saved': None, 'rev': R + 7} and res[0] in ({'saved': '1', 'rev': R + 7}, {'saved': None, 'rev': R + 6})
          and await kept() == [R + 7, R], (res, await kept()))
    await network(None)
    v = await show()
    check('sw_race_at_once_offline_after_shows_the_newer_closure', closed_saved(v), v)
    await ctx.unroute('**/data/rockfish.json*')
    check('sw_no_page_errors', not errs, errs[:3])
    await ctx.close()


asyncio.run(run())
print(f'\n{passes} passed, {len(fails)} failed')
print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
