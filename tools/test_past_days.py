#!/usr/bin/env python3
"""The past-day files behind "Fill in past catches" (pipeline/past_days.py; the spec's section of that name; plans/past-days.md), against a
made-up NOAA ERDDAP server: no network. Every value is worked out from its place and hour, so a wrong row, hour or unit shows.
    python3 tools/test_past_days.py [ignored]      all of it; SFC_PARTS=35 runs only parts 3 and 5, 0 part 10 (while fixing something)"""
import base64, contextlib, datetime as dt, gzip, io, json, math, os, re, shutil, socket, sys, tempfile, time, urllib.error, urllib.parse, urllib.request
import numpy as np
from scipy.io import netcdf_file
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); TMP = tempfile.mkdtemp(prefix='sfc-past-')
os.environ.update(SFC_REQ_LOG=os.path.join(TMP, 'req.log'), SFC_PAST_PAUSE='3')
fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-700:]))
    if not ok: fails.append(name)
def blocked(*a, **k): raise ConnectionRefusedError('test: network blocked')
socket.create_connection = blocked

D = dt.date; UTC = dt.timezone.utc; H = 3600
REQ, AGENTS, SLEPT = [], [], []
class S:   # what the made-up server does; reset() before each part
    status = {}; no_sst = set(); no_hours = set(); units = {}; last = None; bad = None; stuck = None; empty = None; cells = None; first = None; late = {}; few = None; obs_to = None; miss6 = False; harbor = False; wind = {}; water = {}; waves = {}; hole_on = None; quick = None; thin = False; near = False; area = 0; skew = 0; brk = None; none = None
def reset():
    REQ.clear(); AGENTS.clear(); S.status = {}; S.no_sst = set(); S.no_hours = set(); S.units = {}; S.last = None; S.bad = None; S.stuck = None; S.empty = None; S.cells = None; S.first = None; S.late = {}; S.few = None; S.obs_to = None; S.harbor = False; S.wind = {}; S.water = {}; S.waves = {}; S.hole_on = None; S.quick = None; S.thin = False; S.near = False; S.area = S.skew = 0; S.brk = S.none = None; SLEPT.clear()
secs = lambda s: int(dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())
def temp(t, la, lo): return 15 + (la - 30) * .5 + (lo + 118) * .2 + (t // 86400 % 7) * .1                          # degrees C
def uv(t, la, lo): return .1 + .05 * (la - 32) + .02 * (t // H % 5), -.2 + .03 * (lo + 118)                        # m/s
class Resp:
    def __init__(s, b): s.b = b
    def read(s, n=-1): b, s.b = s.b, b''; return b
    def __enter__(s): return s
    def __exit__(s, *a): return False
def nc(dims, data):
    b = io.BytesIO(); f = netcdf_file(b, 'w')
    for n, (v, u) in dims.items(): f.createDimension(n, len(v)); x = f.createVariable(n, 'f8' if n == 'time' else 'f4', (n,)); x[:] = v; x.units = S.units.get(n, u)
    for n, (v, u) in data.items(): x = f.createVariable(n, 'f4', tuple(dims)); x._FillValue = np.float32(-327.67); x[:] = np.where(np.isnan(v), -327.67, v); x.units = S.units.get(n, u)
    f.flush(); return b.getvalue()
def no(url, code, why): raise urllib.error.HTTPError(url, code, 'no', {}, io.BytesIO(f'Error {{\n    code={code};\n    message="{why}";\n}}\n'.encode()))
NONE = 'Not Found: Your query produced no matching results. '      # as NOAA's server words it (asked Dec 23, 2026)
def server(url):
    q = urllib.parse.unquote(url); kind = 'sst' if 'jplMUR' in q else 'w2' if 'HfrW2' in q else 'w6' if 'HfrW6' in q else 'obs'
    REQ.append((kind, q))
    if kind in S.status: no(url, S.status[kind], 'Not Found: Currently unknown datasetID=' + kind if S.status[kind] == 404 else 'busy')
    if S.none == kind: no(url, 404, NONE)
    a, b = [secs(x) for x in re.findall(r'\d{4}-\d\d-\d\dT[\d:]+Z', q)[:2]] if '(last)' not in q else (secs(re.search(r'\((2[^)]*)\)', q)[1]), 9e9)
    if S.brk and S.brk[0] == kind and a <= secs(f'{S.brk[1]}T20:00:00Z' if kind != 'sst' else f'{S.brk[1]}T09:00:00Z') <= b: no(url, 500, 'Internal error')
    if S.empty == kind: return b'<html>busy</html>'
    if kind == 'obs':
        a, b = secs(re.search(r'time>=([^&]+)', q)[1]), secs(re.search(r'time<([^&]+)', q)[1])
        out = ['station,station_name,longitude,latitude,time,WD,WSPD,GST,WVHT,DPD,MWD,WTMP', S.units.get('obs', ',,degrees_east,degrees_north,UTC,degrees_true,m s-1,m s-1,m,s,degrees_true,degree_C')]
        for t in range(a - a % 600, b, 600):
            if t < a: continue
            if t > (S.obs_to or S.late.get('obs') or t): continue
            m = t % H // 60; w1 = S.wind.get(t, None); wt = S.water.get(t, 18 + (t // H % 24) * .1); wv = S.waves.get(t, 1 + (t // H % 24) * .05); ts = dt.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ'); h = t // H % 24; same = S.stuck == '46025'
            out.append(f'46025,"Santa Monica Basin, CA",-119.045,33.755,{ts},{270},{5 if same else w1[0] if w1 else 2 + h * .25},{6 if same else w1[1] if w1 else 3 + h * .25},{wv if m == 50 else "NaN"},{14 if m == 50 else "NaN"},{200 if m == 50 else "NaN"},{wt}')
            if m == 0 and S.near: out += [f'{x},"Near {x}",{lo},33.7,{ts},NaN,NaN,NaN,NaN,NaN,NaN,18' for x, lo in (('A1', -119.1), ('A2', -119.0), ('A3', -118.9))]
            if m == 0 and S.harbor: out.append(f'SDBC1,"San Diego",-117.17,32.71,{ts},270,3,4,NaN,NaN,NaN,15')
            if m == 0: out.append(f'46232,"Point Loma South, CA",-117.431,32.53,{ts},NaN,NaN,NaN,{99 if S.bad == "wave" else 1.3},15,190,20.0')
        if len(out) == 2: no(url, 404, NONE + '(No data matches time>=x because the source max=y.)')
        return '\n'.join(out).encode() + b'\n'
    (t0, _, t1), (a0, st, a1), (o0, _, o1) = [re.fullmatch(r'\(([^)]*)\):(\d+):\(([^)]*)\)', x).groups() for x in re.findall(r'\[([^\]]*)\]', q)[:3]]
    end = S.late.get(kind, S.last) if S.late.get(kind, S.last) is not None else secs('2030-01-01T00:00:00Z')
    while kind == 'sst' and dt.datetime.fromtimestamp(end, UTC).date() in S.no_sst: end -= 86400
    t0, t1 = secs(t0), end if t1 == 'last' else secs(t1)
    if max(t0, t1) > end: no(url, 404, NONE + 'Query error: For variable=v axis#0=time Constraint="[]": "Stop" is greater than the axis maximum=x (and even y).')   # the whole request, not only the late part
    if S.first is not None and kind != 'sst' and t0 < S.first: no(url, 404, NONE + f'Query error: For variable=water_u axis#0=time Constraint="[]": Start="x" is less than the axis minimum={dt.datetime.fromtimestamp(S.first, UTC):%Y-%m-%dT%H:%M:%SZ} (and even y).')
    step = .01 * int(st) if kind == 'sst' else .25 if kind == 'w6' else .1
    la = np.round(np.arange(float(a0), float(a1) + 1e-6, step), 4); lo = np.round(np.arange(float(o0), float(o1) + 1e-6, step), 4)
    la = la + S.area; la[len(la) // 2] += S.skew * step
    ts = [t for t in range(t0, t1 + 1, 86400 if kind == 'sst' else H) if not (kind == 'sst' and dt.datetime.fromtimestamp(t, UTC).date() in S.no_sst) and not (kind != 'sst' and t in S.no_hours)]
    if not ts: no(url, 404, NONE)
    T, A, O = np.meshgrid(np.array(ts, 'f8'), la, lo, indexing='ij'); dims = {'time': (ts, 'seconds since 1970-01-01T00:00:00Z'), 'latitude': (la, 'degrees_north'), 'longitude': (lo, 'degrees_east')}
    if kind == 'sst':
        v = temp(T, A, O); v[O > -116.4] = np.nan
        if S.bad == 'sst': v[:, 5:9, 5:9] = 60
        for x, t in enumerate(ts):
            if S.bad == 'hole' or dt.datetime.fromtimestamp(t, UTC).date() == S.hole_on: v[x, :, 40:] = np.nan
        if S.quick: v += S.quick
        if S.thin: v[:, :, 120:140] = np.nan
        return nc(dims, {'analysed_sst': (v, 'degree_C')})
    u, v = uv(T, A, O); u = u + 0 * O; v = v + 0 * A; land = O > -117.3; u[land] = v[land] = np.nan
    if S.bad == 'fast': u[:, 3, 3] = 3.0
    if S.bad == 'scale':
        for x, t in enumerate(ts):
            if abs(t - secs('2026-10-10T20:00:00Z')) < 40 * H: u[x] *= 100; v[x] *= 100
    if S.bad == 'patch': u[:, 2:9, 2:9] = 2.0
    if S.bad == 'wild': u[:, 4, 4] += .9
    if S.cells: i, h = S.cells; k = [x for x, t in enumerate(ts) if t // H % 24 == h]; u[k, i, i] = v[k, i, i] = np.nan
    if S.few: u[:, :, 6:] = v[:, :, 6:] = np.nan; u[:, 3:] = v[:, 3:] = np.nan
    return nc(dims, {'water_u': (u, 'm s-1'), 'water_v': (v, 'm s-1')})
def fake(url, data=None, timeout=None, *a, **k):
    u = url.full_url if isinstance(url, urllib.request.Request) else url; AGENTS.append(url.get_header('User-agent') if isinstance(url, urllib.request.Request) else None); return Resp(server(u))
urllib.request.urlopen = fake
time.sleep = SLEPT.append
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
try: import past_days as P
except ImportError as e: print('FAIL past_days.py is there:', e); sys.exit(1)

P.CELLS = {'cur2': 50, 'cur6': 80}      # the made-up maps are coarser than the real ones
def run(root, today, cap=12):
    b = io.StringIO()
    with contextlib.redirect_stdout(b): P.update(root, today, cap)
    return b.getvalue()
def new(first=D(2026, 10, 1)):
    P.FIRST = first; return tempfile.mkdtemp(dir=TMP)
def day(root, d):
    try: return json.loads(gzip.open(os.path.join(root, f'{d:%Y}', f'{d}.json.gz')).read())
    except OSError: return None
def index(root): return json.load(open(os.path.join(root, 'index.json')))
i8 = lambda s: np.frombuffer(base64.b64decode(s), 'i1')
def sst(d, la, lo):   # as the app will read it
    s = d['sst']; q = np.cumsum(np.frombuffer(base64.b64decode(s['f10']), '<i2').reshape(s['ny'], s['nx']), 1).astype('<i2'); return q[round((la - s['lat0']) / s['dlat']), round((lo - s['lon0']) / s['dlon'])] / 10
def cur(d, name, t, la, lo):
    g = d[{'2 km': 'cur2', '6 km': 'cur6'}[name]]; m = np.unpackbits(np.frombuffer(base64.b64decode(g['m']), 'u1'))[:g['ny'] * g['nx']]; h = (t - d['t0']) // H
    k = round((la - g['lat0']) / g['dlat']) * g['nx'] + round((lo - g['lon0']) / g['dlon'])
    if not m[k]: return None
    n, c = int(m.sum()), int(m[:k].sum()); u, v = i8(g['u']), i8(g['v']); assert len(u) == n * d['nh']
    return None if u[h * n + c] == -128 else (u[h * n + c] / 100, v[h * n + c] / 100)

wanted = lambda n: str(n) in os.environ.get('SFC_PARTS', '1234567890')
NAMES = {'Santa Monica Basin - 33NM WSW of Santa Monica, CA': 'Santa Monica Basin', 'TANNER BANK - 121 NM West of San Diego, CA': 'Tanner Bank', 'WEST SANTA BARBARA  38 NM West of Santa Barbara, CA': 'West Santa Barbara',
         'Point Loma South, CA (191)': 'Point Loma South', '9410665 - Los Angeles Pier J, CA': 'Los Angeles Pier J', '9410692 - Los Angeles Pier S': 'Los Angeles Pier S', 'La Jolla, CA (073)': 'La Jolla'}   # as NOAA writes them (Dec 11, 2026)
if wanted(1): got = {k: P.short(k) for k in NAMES}; check('a_station_has_its_plain_name', got == NAMES, got)
at = secs('2026-10-05T14:00:00Z')
try:
    # ---------- 1. what a day holds ----------
    if wanted(1):
        reset(); r = new(); log = run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5))
        check('1a a day two days back and older is written, today and yesterday are not', day(r, D(2026, 10, 10)) and not day(r, D(2026, 10, 11)) and not day(r, D(2026, 10, 12)), log)
        want = temp(secs('2026-10-05T09:00:00Z'), 33.4, -118.0) * 1.8 + 32
        check('1b the temperature is that date\'s map at that place, in F', abs(sst(d, 33.4, -118.0) - want) <= .051, (sst(d, 33.4, -118.0), want))
        check('1c land has no temperature', sst(d, 33.4, -116.0) == 0)
        for n, la, lo in (('2 km', 33.4, -118.0), ('6 km', 31.3, -118.35)):
            g, w = cur(d, n, at, la, lo), uv(at, la, lo); check(f'1d {n} radar: that hour and place, toward east and north', g and max(abs(g[0] - w[0]), abs(g[1] - w[1])) <= .0051, (g, w))
        check('1e an hour later is a different map', cur(d, '2 km', at + H, 33.4, -118.0) != cur(d, '2 km', at, 33.4, -118.0))
        check('1f land has no current', cur(d, '2 km', at, 33.4, -117.1) is None)
        o = {x[0]: x for x in d['obs']}; b = o['46025']; h = (at - d['t0']) // H
        w = next(x for x in b[4] if x[0] == h); check('1g wind on the hour, in knots, with its minute', w == [h, h * 60, 270, round((2 + 14 * .25) * 1.94384), round((3 + 14 * .25) * 1.94384)], w)
        w = next(x for x in b[5] if x[0] == h); check('1h waves from the reading nearest the hour (10 minutes before), in feet', w == [h, h * 60 - 10, round((1 + 13 * .05) * 3.28084, 1), 14, 200], w)
        w = next(x for x in b[6] if x[0] == h); check('1i the buoy\'s water, in F', w == [h, h * 60, round((18 + 1.4) * 1.8 + 32, 1)], w)
        check('1j a station without wind has none', o['46232'][4] == [] and len(o['46232'][5]) == d['nh'], o['46232'][4][:2])
        check('1k names and places', b[1:4] == ['Santa Monica Basin', 33.755, -119.045], b[1:4])
        check('1l a week on, nothing is left to come; the newest three get a second look', 'pend' not in d and index(r)['pend'] == ['2026-10-08', '2026-10-09', '2026-10-10'], (d.get('pend'), index(r)['pend']))
        check('1m the list: first and last dates, first with radar', index(r)['have'] == [['2026-10-01', '2026-10-10']] and index(r)['curFrom'] == '2026-10-01' and index(r)['from'] == '2026-10-01', index(r))
        check('1n every request says who we are', AGENTS and all(a == P.polite.UA for a in AGENTS), set(AGENTS))
        n = len(REQ); run(r, D(2026, 10, 12)); check('1o a second run the same day asks for nothing', len(REQ) == n, REQ[n:])
        x = open(os.path.join(r, '2026', '2026-10-05.json.gz'), 'rb').read(); check('1p a day is small', len(x) < 200e3, len(x))
        n = len(REQ); run(r, D(2026, 10, 13)); check('1q the next day asks once per source for its new date and the second look', sorted(k for k, _ in REQ[n:]) == ['obs', 'sst', 'w2', 'w6'], REQ[n:])

    # ---------- 2. the clock changes ----------
    if wanted(2):
        for dd, nh, t0 in ((D(2026, 11, 1), 27, '2026-11-01T06:00:00Z'), (D(2026, 3, 8), 25, '2026-03-08T07:00:00Z'), (D(2026, 7, 4), 26, '2026-07-04T06:00:00Z')):
            reset(); r = new(dd); run(r, dd + dt.timedelta(days=2)); d = day(r, dd)
            check(f'2 {dd}: {nh} hours from an hour before midnight', d and d['nh'] == nh and d['t0'] == secs(t0) and d['cur2']['got'] == nh, d and (d['nh'], d['t0']))
            e = secs(t0) + (nh - 1) * H; check(f'2 {dd}: its last hour is the right hour', d and abs(cur(d, '2 km', e, 33.4, -118.0)[0] - uv(e, 33.4, -118.0)[0]) <= .0051)

    # ---------- 3. what isn't there yet, and what never will be ----------
    if wanted(3):
        def daily(r, a, b, cap=12, step=1):   # a run a day (or every few), first to last
            log = ''
            while a <= b: log = run(r, a, cap); a += dt.timedelta(days=step)
            return log
        reset(); S.no_sst = {D(2026, 10, 10)}; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 10))
        check('3a a map not posted yet is left out and named, never called missing', d and 'sst' not in d and 'sst' in d['pend'] and '2026-10-10' in index(r)['pend'], d and (d.get('sst', '-'), d.get('pend')))
        S.no_sst = set(); run(r, D(2026, 10, 13)); d = day(r, D(2026, 10, 10)); check('3b it comes in on a later run, the rest kept', d and d.get('sst') and d['obs'] and d['cur2'] and d['cur6'], d and d.get('pend'))
        daily(r, D(2026, 10, 14), D(2026, 10, 15)); check('3b settled after the second look, five days on', 'pend' not in day(r, D(2026, 10, 10)) and '2026-10-10' not in index(r)['pend'], day(r, D(2026, 10, 10)).get('pend'))
        reset(); S.no_sst = {D(2026, 10, 5)}; r = new(D(2026, 10, 5)); daily(r, D(2026, 10, 8), D(2026, 10, 15)); a = day(r, D(2026, 10, 5)); run(r, D(2026, 10, 16)); run(r, D(2026, 10, 17)); b = day(r, D(2026, 10, 5))
        check('3c still absent on two looks after 10 days, with later dates posted: settled as none', 'sst' not in a and a['pend'] == ['sst'] and b.get('sst', '-') is None and 'pend' not in b, (a.get('pend'), b.get('sst', '-')))
        n = len(REQ); run(r, D(2026, 10, 18)); check('3d a settled part is not asked for again', not any(k == 'sst' and '2026-10-05T' in q for k, q in REQ[n:]), REQ[n:])
        reset(); r = new(D(2026, 1, 1)); run(r, D(2026, 10, 12), 60); d = day(r, D(2026, 3, 1)); early = [q for k, q in REQ if k in ('w2', 'w6') and secs(re.search(r'\((2[^)]*)\)', q)[1]) < secs('2026-07-10T00:00:00Z')]
        check('3e older than the radar keeps: none, and never asked for', d and d.get('cur2', '-') is None and d.get('cur6', '-') is None and d['sst'] and d['obs'] and 'pend' not in d and not early, (d and d.get('pend'), early))
        reset(); t = secs('2026-10-10T07:00:00Z'); S.no_hours = {t + k * H for k in range(5, 20)}; r = new(); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10))
        check('3f a radar day with a long gap: kept, its gap empty, and still to come', a and 'cur2' in a['pend'] and cur(a, '2 km', t + 8 * H, 33.4, -118.0) is None and cur(a, '2 km', t + 2 * H, 33.4, -118.0), a and a.get('pend'))
        run(r, D(2026, 10, 15)); check('3f and still after the second look: half a day of radar is asked for again', day(r, D(2026, 10, 10)).get('pend') == ['cur2', 'cur6'], day(r, D(2026, 10, 10)).get('pend'))
        S.no_hours = set(); run(r, D(2026, 10, 16)); b = day(r, D(2026, 10, 10)); check('3g a fuller copy fills it', b and cur(b, '2 km', t + 8 * H, 33.4, -118.0) and b['cur2']['got'] == 26, b and b.get('pend'))
        reset(); r = new(D(2026, 10, 10)); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); S.no_hours = {t + k * H for k in range(2, 22)}; run(r, D(2026, 10, 15)); b = day(r, D(2026, 10, 10))
        check('3h a second look with fewer hours takes nothing away', any('2026-10-10' in q for _, q in REQ[4:]) and a['cur2'] == b['cur2'] and a['cur6'] == b['cur6'])
        reset(); r = new(D(2026, 10, 10)); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); S.few = True; run(r, D(2026, 10, 15)); b = day(r, D(2026, 10, 10))
        check('3h a second look with every hour but few places takes nothing away', a['cur2'] == b['cur2'] and a['cur2']['got'] == 26)
        reset(); S.few = True; r = new(D(2026, 10, 10)); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); check('3h a map with a few places an hour is not a whole one', a['cur2']['got'] == 0 and 'cur2' in a['pend'], a['cur2']['got'])
        S.few = None; run(r, D(2026, 10, 15)); check('3h and the full one replaces it', day(r, D(2026, 10, 10))['cur2']['got'] == 26)
        # the server's own end, with a map not posted yet, turns away the whole request; so does its beginning
        reset(); S.last = secs('2026-10-09T09:00:00Z'); r = new(); log = run(r, D(2026, 10, 12)); a, b = day(r, D(2026, 10, 9)), day(r, D(2026, 10, 10))
        check('3i the newest map not posted: the days before it are still filled', a and a.get('sst') and day(r, D(2026, 10, 5)).get('sst') and day(r, D(2026, 10, 8)).get('cur2') and b and not set(b) & {'sst', 'cur2', 'cur6'}, (log, b and b.get('pend')))
        for kind, p in (('sst', 'sst'), ('w6', 'cur6'), ('obs', 'obs')):
            reset(); S.status = {kind: 404}; r = new(D(2026, 9, 1)); log = run(r, D(2026, 10, 12), 40); S.status = {}; early = [day(r, D(2026, 9, 5)), day(r, D(2026, 10, 5))]; run(r, D(2026, 10, 12), 40); d = day(r, D(2026, 9, 5))
            check(f'3j {kind}: "unknown dataset" is an outage, never saved as no record', not any(x and x.get(p, 1) is None for x in early) and d and d.get('sst') and d.get('cur6') and d.get('obs'), log[-300:])
            reset(); r = new(D(2026, 10, 1)); run(r, D(2026, 10, 12)); P.FIRST = D(2026, 9, 1); S.status = {kind: 404}; run(r, D(2026, 10, 12), 40); a = day(r, D(2026, 9, 5))
            check(f'3j {kind}: nor when later dates are already on file', a and p not in a and p in a['pend'], a and a.get(p, '-'))
            reset(); r = new(D(2026, 9, 1)); run(r, D(2026, 9, 12)); S.late = {kind: secs('2026-09-11T06:00:00Z')}; daily(r, D(2026, 9, 13), D(2026, 10, 5), step=4); a = day(r, D(2026, 9, 15)); S.late = {}; daily(r, D(2026, 10, 6), D(2026, 10, 7)); b = day(r, D(2026, 9, 15))
            check(f'3k {kind}: three weeks behind, then caught up: nothing was called missing', (a is None or p not in a) and b and b.get(p), (a and a.get(p, '-'), b and b.get(p, '-') is None))
        reset(); S.first = secs('2026-07-18T03:00:00Z'); r = new(D(2026, 7, 10)); run(r, D(2026, 10, 12), 60); a, b = day(r, D(2026, 7, 19)), day(r, D(2026, 7, 16))
        check('3l the radar\'s first days gone early: the days it still has are kept', a and a.get('cur2') and a.get('cur6') and a['cur2']['got'] == 26, a and a.get('cur2', '-'))
        check('3l and a day it no longer has is not called missing while it might', b is None or 'cur2' not in b, b and b.get('cur2', '-'))
        run(r, D(2026, 10, 20), 12); check('3m past its time on the server, a day is settled as none without asking', day(r, D(2026, 7, 16)).get('cur2', '-') is None and 'pend' not in day(r, D(2026, 7, 16)), day(r, D(2026, 7, 16)).get('pend'))
        reset(); S.hole_on = D(2026, 9, 5); r = new(D(2026, 9, 1)); run(r, D(2026, 10, 12), 40); a = day(r, D(2026, 9, 5)); check('3n a broken map of an older day is not "no record"', a and 'sst' not in a and 'sst' in a['pend'] and day(r, D(2026, 9, 6))['sst'], a and a.get('sst', '-'))
        S.hole_on = None; run(r, D(2026, 10, 13), 40); check('3n and is filled once the server has it right', day(r, D(2026, 9, 5)).get('sst'))
        reset(); S.hole_on = D(2026, 9, 5); r = new(D(2026, 9, 1)); daily(r, D(2026, 10, 12), D(2026, 10, 18), 40); check('3n five broken answers on five days: none, and not asked again', day(r, D(2026, 9, 5)).get('sst', '-') is None, day(r, D(2026, 9, 5)).get('bad'))
        # a second look five days on: late buoy readings, and NASA's finished map in place of its first one
        reset(); S.obs_to = secs('2026-10-10T13:00:00Z'); r = new(D(2026, 10, 10)); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); S.obs_to = None; S.quick = .5; run(r, D(2026, 10, 15)); b = day(r, D(2026, 10, 10)); wind = lambda d: {x[0]: x for x in d['obs']}['46025'][4]
        check('3o buoy readings that came late are picked up', len(wind(a)) < 12 and len(wind(b)) == 26 and 'obs' in a['pend'], (len(wind(a)), len(wind(b))))
        check('3o the temperature is the finished map\'s', abs(sst(b, 33.4, -118.0) - sst(a, 33.4, -118.0) - .9) < .11, (sst(a, 33.4, -118.0), sst(b, 33.4, -118.0)))
        S.obs_to = secs('2026-10-11T13:00:00Z'); reset(); r = new(D(2026, 10, 10)); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); S.obs_to = secs('2026-10-10T13:00:00Z'); run(r, D(2026, 10, 15)); check('3o a thinner second look takes no buoy reading away', len(wind(day(r, D(2026, 10, 10)))) == 26)
        reset(); r = new(D(2026, 10, 10)); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); S.thin = True; run(r, D(2026, 10, 15)); check('3o a temperature map with holes does not replace a full one', a['sst'] == day(r, D(2026, 10, 10))['sst'])
        n = len(REQ); run(r, D(2026, 10, 16)); run(r, D(2026, 10, 17)); check('3p after that the day is left alone', not any('2026-10-10T' in q.split(')')[0] for _, q in REQ[n:]), REQ[n:])

    # ---------- 4. answers that aren't what was asked ----------
    if wanted(4):
        for part, name, unit in (('sst', 'analysed_sst', 'kelvin'), ('cur2', 'water_u', 'cm s-1'), ('cur6', 'time', 'hours since 1970-01-01'), ('sst', 'time', 'hours since 1970-01-01'), ('obs', 'obs', ',,degrees_east,degrees_north,UTC,degrees_true,knots,knots,ft,s,degrees_true,degree_F')):
            reset(); S.units = {name: unit}; r = new(); log = run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check(f'4a {name} in {unit[-12:]}: not used', (d is None or part not in d) and '::warning::' in log, (log[-300:], d and list(d)))
        reset(); S.bad = 'sst'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); s = d['sst']; check('4b a temperature no sea here has is dropped, the map kept', sst(d, s['lat0'] + 6 * .02, s['lon0'] + 6 * .02) == 0 and sst(d, 33.4, -118.0) > 0)
        reset(); S.bad = 'hole'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 10)); check('4c a mostly empty map is not used', d and 'sst' not in d and 'sst' in d['pend'], d and d.get('pend'))
        reset(); S.bad = 'fast'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check('4d a current over 1.2 m/s is dropped', cur(d, '2 km', at, 32.4 + .3, -118.7 + .3) is None and cur(d, '2 km', at, 33.4, -118.0))
        reset(); S.bad = 'wild'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check('4e a current far off its neighbors is dropped', cur(d, '2 km', at, 32.4 + .4, -118.7 + .4) is None and cur(d, '2 km', at, 32.4 + .5, -118.7 + .4))
        reset(); S.bad = 'wave'; r = new(); run(r, D(2026, 10, 12)); o = {x[0]: x for x in day(r, D(2026, 10, 5))['obs']}; check('4f a 99 m wave is dropped, the buoy\'s water kept', o['46232'][5] == [] and o['46232'][6])
        reset(); S.stuck = '46025'; r = new(); run(r, D(2026, 10, 12)); o = {x[0]: x for x in day(r, D(2026, 10, 5))['obs']}; check('4g a wind sensor stuck all day is dropped', o['46025'][4] == [] and o['46025'][5])
        o = lambda: {x[0]: x for x in day(r, D(2026, 10, 5))['obs']}; t0 = secs('2026-10-05T06:00:00Z')
        reset(); S.wind = {t: (5, 6) for t in range(t0 + 8 * H, t0 + 14 * H + 1, 600)}; r = new(); run(r, D(2026, 10, 12)); w = {x[0] for x in o()['46025'][4]}; check('4g a wind sensor stuck for six hours loses those hours only', not w & set(range(9, 14)) and {5, 6, 16, 20} <= w, w)
        reset(); S.wind = {t: (6, 4) for t in range(t0 + 10 * H, t0 + 10 * H + 1)}; r = new(); run(r, D(2026, 10, 12)); w = {x[0]: x for x in o()['46025'][4]}; check('4j a gust below the wind is dropped, the wind kept', w[10][3] == 12 and w[10][4] is None, w[10])
        reset(); S.water = {t0 + 10 * H: 26}; r = new(); run(r, D(2026, 10, 12)); w = {x[0]: x for x in o()['46025'][6]}; check('4k a jump of the water for one reading is dropped', 10 not in w or w[10][2] < 72, w.get(10))
        reset(); S.waves = {t0 + 10 * H - 600: 9}; r = new(); run(r, D(2026, 10, 12)); w = {x[0]: x for x in o()['46025'][5]}; check('4k a wave of 9 m between two of 1.5 m is dropped', 10 not in w or w[10][2] < 8, w.get(10))
        reset(); S.waves = {t0 + k * H - 600: 1 + max(0, k - 6) * .5 for k in range(27)}; r = new(); run(r, D(2026, 10, 12)); w = {x[0]: x for x in o()['46025'][5]}; check('4k a sea that builds over hours is kept', len(w) == 26 and w[25][2] > 33, len(w))
        reset(); S.waves = {t0 + 10 * H - 600: 'NaN'}; r = new(); run(r, D(2026, 10, 12)); w = {x[0] for x in o()['46025'][5]}; check('4o a reading 50 minutes from the hour is not that hour\'s', 10 not in w and {9, 11} <= w, w)
        reset(); S.waves = {t0 + k * H - 600: 5 for k in (10, 11)}; r = new(); run(r, D(2026, 10, 12)); w = {x[0]: x for x in o()['46025'][5]}; check('4k two high readings running are a sea, not a spike', 10 in w and w[10][2] > 16 and w[11][2] > 16, (w.get(10), w.get(11)))
        reset(); S.near = True; S.water = {t: 26 for t in range(t0 - H, t0 + 30 * H, 600)}; r = new(); run(r, D(2026, 10, 12)); check('4m water 14 F off three stations close by is dropped, theirs kept', o()['46025'][6] == [] and o()['46025'][4] and len(o()['A2'][6]) == 26, o()['46025'][6][:2])
        reset(); S.near = True; r = new(); run(r, D(2026, 10, 12)); check('4m water a few degrees off them is kept', len(o()['46025'][6]) == 26)
        for what in ('area', 'skew'):
            reset(); setattr(S, what, 1 if what == 'area' else .4); r = new(); log = run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check(f'4n a map of {"another area" if what == "area" else "uneven steps"} is not used', d and not set(d) & {'sst', 'cur2', 'cur6'} and d['obs'] and log.count('::warning::') >= 3, (list(d or {}), log[-200:]))
        reset(); S.bad = 'patch'; r = new(); run(r, D(2026, 10, 12)); check('4d a whole patch over 1.2 m/s is dropped', cur(day(r, D(2026, 10, 5)), '2 km', at, 32.4 + .5, -118.7 + .5) is None)
        reset(); S.harbor = True; r = new(); run(r, D(2026, 10, 12)); check('4l harbor stations are left out, as in the live app', 'SDBC1' not in o() and '46025' in o(), list(o()))
        reset(); S.empty = 'sst'; r = new(); log = run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 10)); check('4h an error page is not a map', d and 'sst' not in d and d['obs'] and '::warning::' in log, log[-300:])
        reset(); S.cells = (6, 14); r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); la, lo = 32.4 + .6, -118.7 + .6
        check('4i one cell missing one hour: only that hour is empty', cur(d, '2 km', at, la, lo) is None and cur(d, '2 km', at + H, la, lo) and cur(d, '2 km', at, la, lo + .1), cur(d, '2 km', at, la, lo))

    # ---------- 5. NOAA, politely ----------
    if wanted(5):
        reset(); r = new(D(2022, 1, 1)); run(r, D(2026, 10, 12), 8); check('5a never more requests than the cap', len(REQ) == 8, len(REQ))
        k = [x for x, _ in REQ]; q = [re.search(r'\((2[^)]*)\)', y)[1][:10] for x, y in REQ if x == 'w2']
        check('5b the radar days about to expire come first', k[:4] == ['w2', 'w6'] * 2 and q[0] < '2026-07-20', (k, q))
        check('5b a pause of 3 seconds between requests', SLEPT == [3.0] * 7, SLEPT)
        for z in range(60):
            n = len(REQ); run(r, D(2026, 10, 12), 12)
            if len(REQ) == n: break
        ix = index(r); check('5c a few runs fill every date from Jan 1, 2022', ix['have'] == [['2022-01-01', '2026-10-10']] and ix['pend'] == ['2026-10-08', '2026-10-09', '2026-10-10'], ix)
        check('5d the whole catch-up is under 200 requests', len(REQ) < 200, len(REQ))
        for code in (403, 429, 503):
            reset(); S.status = {k: code for k in ('sst', 'w2', 'w6', 'obs')}; r = new(); run(r, D(2026, 10, 12)); check(f'5e a server that answers {code} is asked once', len(REQ) == 1 and not os.path.exists(os.path.join(r, '2026')), REQ)
        S.status = {}; run(r, D(2026, 10, 12)); check('5f the next run picks up from there', day(r, D(2026, 10, 5)) and 'pend' not in day(r, D(2026, 10, 5)))
        for code in (404, 500):
            for kind, p in (('sst', 'sst'), ('w2', 'cur2'), ('w6', 'cur6'), ('obs', 'obs')):
                reset(); S.status = {kind: code}; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)) or {}; check(f'5g {kind} down ({code}): the other three still come in, and it is asked once', set(d) & {'sst', 'cur2', 'cur6', 'obs'} == {'sst', 'cur2', 'cur6', 'obs'} - {p} and len(REQ) == 4, (list(d), len(REQ)))
        firsts = set()
        for i in range(4): reset(); S.status = {k: 503 for k in ('sst', 'w2', 'w6', 'obs')}; run(new(), D(2026, 10, 12 + i)); firsts.add(REQ[0][0])
        check('5g no one source is always asked first', len(firsts) == 4, firsts)
        reset(); r = new(); run(r, D(2026, 10, 12)); parts = {p: '2026-10-10' for p in ('sst', 'cur2', 'cur6', 'obs')}; check('5h the list says the newest date of each kind', index(r).get('last') == parts, index(r).get('last'))
        check('5i all current: nothing to report', P.stale(r, D(2026, 10, 12)) == [])
        S.status = {'w2': 500}; run(r, D(2026, 10, 19)); check('5j one radar map with nothing new for over a week is reported, by name', len(P.stale(r, D(2026, 10, 19))) == 1 and 'cur2' in P.stale(r, D(2026, 10, 19))[0], index(r))
        check('5k nothing at all is reported too', len(P.stale(new(), D(2026, 10, 12))) == 4)

    # ---------- 6. damaged and half-written files ----------
    if wanted(6):
        reset(); r = new(); run(r, D(2026, 10, 12)); p = os.path.join(r, '2026', '2026-10-05.json.gz'); good = open(p, 'rb').read()
        for name, b in (('cut short', good[:len(good) // 2]), ('not a gzip', b'hello'), ('another date', open(os.path.join(r, '2026', '2026-10-06.json.gz'), 'rb').read())):
            open(p, 'wb').write(b); run(r, D(2026, 10, 12)); check(f'6 {name}: made again', open(p, 'rb').read() == good)
        reset(); r = new(D(2026, 7, 25)); run(r, D(2026, 8, 3)); p = os.path.join(r, '2026', '2026-07-25.json.gz'); half = open(p, 'rb').read(); half = half[:len(half) // 2]; open(p, 'wb').write(half); log = run(r, D(2026, 12, 20), 40)
        check('6 damaged after the radar\'s server dropped the day: said so, left as it is, not in the list', '::error::' in log and '2026-07-25' in log and open(p, 'rb').read() == half and index(r)['have'][0][0] == '2026-07-26' and any('2026-07-25' in x for x in P.stale(r, D(2026, 12, 20))), (log[-300:], index(r)['have']))
        open(p + '.tmp', 'w').write('x'); run(r, D(2026, 12, 20)); check('6 no half-written files left', not [f for _, _, fs in os.walk(r) for f in fs if f.endswith('.tmp')])
    # ---------- 7. long outages, stuck requests and second thoughts (the second review, Dec 22, 2026) ----------
    if wanted(7):
        X = D(2026, 10, 10); wind = lambda d, i=4: {x[0]: x for x in {q[0]: q for q in d['obs']}['46025'][i]}
        for stop, hour in (('2026-10-10T13:00:00Z', '6 AM'), ('2026-10-11T04:00:00Z', '9 PM')):
            for away in (3, 6, 12):
                reset(); r = new(X); t = secs(stop); b = X + dt.timedelta(days=1 + away)
                for k in range(2, away + 1, 2): S.obs_to = t; S.late = {'w2': t, 'w6': t}; run(r, X + dt.timedelta(days=k))
                S.obs_to = None; S.late = {}; run(r, max(b, D(2026, 10, 15))); d = day(r, X)
                check(f'7a everything stops at {hour} for {away} days: the day is whole in the end', len(wind(d)) == 26 and d['cur2']['got'] == 26 and d['cur6']['got'] == 26, (len(wind(d)), d['cur2']['got'], d.get('pend')))
        reset(); t0 = secs('2026-10-10T06:00:00Z'); S.no_hours = {t0 + k * H for k in range(-24, 50)}; r = new(D(2026, 10, 1))
        for k in range(12, 24): run(r, D(2026, 10, k))
        a = day(r, X); S.no_hours = set(); n = len(REQ)
        for k in range(24, 42): run(r, D(2026, 10, 1) + dt.timedelta(days=k - 1))
        b = day(r, X); check('7b a radar day posted two weeks late is picked up, and was never "no record"', 'cur2' not in a and 'cur2' in a['pend'] and b.get('cur2') and b['cur2']['got'] == 26, (a.get('cur2', '-'), b.get('cur2') is None, b.get('pend')))
        reset(); S.no_hours = {t0 + k * H for k in range(26)}; r = new(D(2026, 10, 1)); n = 0
        for k in [*range(20), 26, 32, 40, 48, 56, 64, 72, 80, 88, 92]: m = len(REQ); run(r, D(2026, 10, 12) + dt.timedelta(days=k)); n += sum(1 for kind, q in REQ[m:] if k > 12 and kind == 'w2' and secs(re.search(r'\((2[^)]*)\)', q)[1]) < secs('2026-10-12T00:00:00Z'))
        check('7b a radar day that never comes costs a few requests, then is none once the server has dropped it', day(r, X).get('cur2', '-') is None and 'pend' not in day(r, X) and n <= 7, (n, day(r, X).get('pend')))
        reset(); S.bad = 'scale'; r = new(D(2026, 10, 1))
        for k in (12, 14, 16, 18, 20, 21): run(r, D(2026, 10, k))
        a = day(r, X); S.bad = None
        for k in range(22, 38, 3): run(r, D(2026, 10, 1) + dt.timedelta(days=k - 1))
        check('7c a radar map in the wrong scale is "can\'t be used", not "no record"', 'cur2' not in a and day(r, X).get('cur2'), (a.get('cur2', '-'), a.get('pend')))
        for kind, p, brk in (('obs', 'obs', D(2025, 9, 9)), ('w2', 'cur2', D(2026, 8, 15)), ('sst', 'sst', D(2026, 10, 7))):
            reset(); S.brk = (kind, brk); r = new(D(2025, 8, 1) if kind == 'obs' else D(2026, 7, 20)); 
            for k in range(26): run(r, D(2026, 10, 12) + dt.timedelta(days=k))
            miss = [x for x in (P.FIRST + dt.timedelta(days=i) for i in range((D(2026, 11, 4) - P.FIRST).days)) if not (day(r, x) or {}).get(p) and not (p == 'cur2' and x < D(2026, 7, 20))]
            check(f'7d one date NOAA can\'t serve ({kind}): every other date comes in', set(miss) <= {brk, brk - dt.timedelta(days=1), brk + dt.timedelta(days=1)} and len(miss) >= 1, miss[:8])
            S.brk = None; [run(r, D(2026, 11, 7) + dt.timedelta(days=k)) for k in range(3)]; check(f'7d and that one too once it can ({kind})', all((day(r, x) or {}).get(p) for x in miss))
        reset(); S.wind = {t: (5, 6) for t in range(secs('2026-10-11T06:10:00Z'), secs('2026-10-11T12:00:00Z'), 600)}; r = new(X); run(r, D(2026, 10, 12)); a = wind(day(r, X)); check('7e a sensor that sticks late in the evening is caught that day', 25 not in a and 24 in a, sorted(a)[-4:])
        reset(); S.water = {t0 + 12 * H: 19.9}; r = new(X); run(r, D(2026, 10, 12)); a = wind(day(r, X), 6); S.water = {t0 + 12 * H + k * 600: 'NaN' for k in range(-4, 5)}; run(r, D(2026, 10, 15)); b = wind(day(r, X), 6); check('7e a reading NOAA has withdrawn goes, the rest stay', 12 in a and 12 not in b and len(b) == 25, (a.get(12), b.get(12), len(b)))
        reset(); S.hole_on = D(2026, 9, 5); r = new(D(2026, 9, 1)); [run(r, D(2026, 10, 12), 40) for _ in range(7)]; a = day(r, D(2026, 9, 5)); check('7f seven looks in one day are one look', 'sst' not in a and 'sst' in a['pend'], a.get('sst', '-'))
        reset(); r = new(D(2026, 10, 1)); run(r, D(2026, 10, 12)); S.few = True; [run(r, D(2026, 10, k)) for k in range(13, 26)]; x = P.stale(r, D(2026, 10, 25)); check('7g radar thinned to a few places is reported, both maps', len(x) == 2 and 'cur2' in x[0] and 'cur6' in x[1], x)
        reset(); r = new(D(2026, 10, 1)); run(r, D(2026, 10, 12)); P.FIRST = D(2026, 9, 1); S.none = 'obs'; run(r, D(2026, 10, 12), 40); a = day(r, D(2026, 9, 5)); S.none = None; run(r, D(2026, 10, 13), 40); check('7h one wrong "no matching results" writes nothing off', a and 'obs' not in a and day(r, D(2026, 9, 5)).get('obs'), a and a.get('obs', '-'))
        reset(); r = new(D(2026, 9, 20))     # both radar maps fail on the first day of the fill, with the oldest dates 3 to 5 days from being dropped
        for k in range(6):
            t = D(2026, 12, 23) + dt.timedelta(days=k); S.last = secs(f'{t}T00:00:00Z'); S.first = secs(f'{t - dt.timedelta(days=91)}T00:00:00Z'); S.status = {} if k else {'w2': 500, 'w6': 500}; run(r, t)
        lost = [f'{x} {p}' for x in (D(2026, 9, 26) + dt.timedelta(days=i) for i in range(6)) for p in ('cur2', 'cur6') if not (day(r, x) or {}).get(p)]; check('7i one failed day costs no radar that was about to be dropped', not lost, lost)

    # ---------- 8. the daily check of the published list (tools/audit_live.py part 4), with past.yml switched off (Dec 24, 2026) ----------
    if wanted(8):
        part4 = re.search(r'\n# -+ 4\. the past-day files.*?(?=\nprint\("\\nRESULT)', open(os.path.join(ROOT, 'tools', 'audit_live.py')).read(), re.S).group(0)
        def audit(now, ix=None, **last):   # what part 4 complains about, that day, with that list on the site
            def get(url):
                if ix == 'gone': raise RuntimeError('404')
                return json.dumps({'v': 1, 'have': [['2023-03-11', '2026-12-22']], 'last': {'sst': '2026-12-22', 'cur2': '2026-12-22', 'cur6': None, 'obs': '2026-12-21', **last}, **(ix or {})}).encode()
            ns = dict(json=json, dt=dt, BASE='', NOW=dt.datetime(*now, tzinfo=UTC), bad=[], get=get)
            with contextlib.redirect_stdout(io.StringIO()) as out: exec(part4, ns)
            return ns['bad'], out.getvalue()
        xmas = (2026, 12, 25); one = lambda b, *w: len(b) == 1 and all(x in b[0] for x in w)
        b, o = audit(xmas); check('8a job off: no complaint about the 6 km radar that never came', not b and 'switched off' in o, (b, o))
        b, o = audit((2027, 3, 1)); check('8a nor about dates getting old', not b, b)
        b, o = audit(xmas, 'gone'); check("8b job off: a list that can't be read is still a failure", one(b, "can't be read"), b)
        for p, d in (('sst', '2026-12-21'), ('cur2', '2026-12-21'), ('obs', '2026-12-20'), ('obs', None)):
            b, o = audit(xmas, **{p: d}); check(f'8b and so is {p} going back to {d}', one(b, 'missing', p), b)
        for name, ix in (('an empty list', {'have': []}), ('the oldest dates gone', {'have': [['2024-01-01', '2026-12-22']]}), ('a hole in the middle', {'have': [['2023-03-11', '2025-01-01'], ['2025-02-01', '2026-12-22']]})):
            b, o = audit(xmas, ix); check('8b and so is ' + name, one(b, 'missing'), b)
        for name, ix, last in (('a list the app would refuse', {'v': 2}, {}), ('a date that is no date', {}, {'sst': 'zzz'})):
            b, o = audit(xmas, ix, **last); check('8b and so is ' + name, one(b, "can't be read"), b)
        on = dict(sst='2027-02-27', cur2='2027-02-27', cur6='2027-02-27', obs='2027-02-27'); on_ix = {'have': [['2022-01-01', '2027-02-27']]}
        b, o = audit((2027, 3, 1), on_ix, **on); check('8c job back on (a newer date): fine, and no word of a pause', not b and 'switched off' not in o, (b, o))
        for p in ('cur2', 'cur6'):
            b, o = audit((2027, 3, 1), on_ix, **{p: '2027-02-27'}); check(f'8c one newer date is enough, here {p}: the others are late', one(b, 'nothing new', 'sst', 'obs') and p not in b[0], b)
        for name, ix, w in (('saved dates lost', {'have': [['2027-02-01', '2027-02-27']]}, 'missing'), ('no dates at all', {'have': []}, 'missing'), ('a broken list', {'have': None}, "can't be read")):
            b, o = audit((2027, 3, 1), ix, **on); check('8c job back on, and ' + name, one(b, w), b)
        for n, late in ((5, ''), (6, 'sst'), (7, 'sst obs'), (9, 'sst obs'), (10, 'sst cur2 cur6 obs')):      # the hourly build's copies hold the temperature for 6 days, the buoys for 9: said while they still do
            b, o = audit((2027, 3, n - 1), on_ix, **on); got = [p for p in ('sst', 'cur2', 'cur6', 'obs') if b and p in b[0]]; check(f'8c {n} days old: late are {late or "none"}', got == late.split(), b)
        b, o = audit((2027, 3, 10), on_ix, **{**on, 'sst': '2027-03-08'}); check('8c and only what is late is named', one(b, 'cur2', 'cur6', 'obs') and 'sst' not in b[0], b)
        b, o = audit((2027, 3, 1), on_ix, **{**on, 'cur6': None}); check('8c nor is a kind that never came', one(b, 'cur6 none'), b)

    # ---------- 9. from the hourly build's own copies, asking nobody (Dec 26, 2026) ----------
    if wanted(9) or wanted(0):
        import ndbc_all as N, mur_nasa as M
        DAY = dt.timedelta(days=1); ST = [['46025', 'Santa Monica Basin - 33NM WSW of Santa Monica, CA', 33.755, -119.045], ['46232', 'Point Loma South, CA (191)', 32.53, -117.431], ['46086', 'San Clemente Basin', 32.499, -118.052], ['SDBC1', '9410170 - San Diego, CA', 32.71, -117.17]]
        def copies(now, sst=6, step=.02, hh=9, buoys=9, radar=48, hole=None, sst_to=None, scale=1, blank=0, warm=0, north=0):
            """in/ and buoys/ as the hourly build leaves them at `now` (seconds): the build's own store code, the record's and the map's own layouts."""
            d = tempfile.mkdtemp(dir=TMP); top = now // H; t0 = (now // 86400) * 86400; last = sst_to or dt.datetime.fromtimestamp(now - 33 * H, UTC).date()
            la, lo = (np.round(np.arange(a, b + 1e-6, step), 4) for a, b in ((30.3 + north, 34.5 + north), (-120.6, -115.8))); O, A = np.meshgrid(lo, la)
            with open(f'{d}/m_mur.csv', 'w') as f:
                f.write(M.HEADER)
                for x in (last - DAY * k for k in range(sst - 1, -1, -1)):
                    if x == hole: continue
                    t = secs(f'{x}T09:00:00Z'); v = temp(t, A, O) + warm; v[O > -116.4] = np.nan; T = f'{x}T{hh:02d}:00:00Z'
                    f.write(''.join(f'{T},{A[i, j]:.2f},{O[i, j]:.2f},{"NaN" if np.isnan(v[i, j]) else format(v[i, j], ".3f")}\n' for i in range(len(la)) for j in range(len(lo))))
            for ds, gs, (a0, a1), (o0, o1) in (('ucsdHfrW2', .1, (32.4, 33.62), (-118.7, -117.05)), ('ucsdHfrW6', .25, (30.3, 34.5), (-120.6, -115.8))):
                la, lo = np.round(np.arange(a0, a1 + 1e-6, gs), 4), np.round(np.arange(o0, o1 + 1e-6, gs), 4); hrs = np.arange(top - radar * 24, top - 1); T, A, O = np.meshgrid(hrs * H, la, lo, indexing='ij')
                q = [np.where(O > -117.3, -128, np.clip(np.rint(x * 100 * scale), -127, 127)).astype('int8') for x in uv(T, A, O)]
                for x in q: x[len(x) - blank:] = -128
                np.savez_compressed(f'{d}/hfr_{ds}.npz', h0=top - radar * 24, lat=la.astype('f4'), lon=lo.astype('f4'), u=q[0].reshape(len(hrs), -1), v=q[1].reshape(len(hrs), -1))
            N.STORE = f'{d}/store.json.gz'; s = {**N.empty(), 'list': {'at': now, 'st': ST}, 'from': top - 24 * 20, 'wfrom': top - 45 * 24, 'sure': top - 22}
            for t in range((now - 45 * 86400) // 600 * 600, now, 600):
                h = t // H % 24; m = t % H // 60; R = {'46025': ['270', f'{2 + h * .25}', f'{3 + h * .25}', *([f'{1 + h * .05}', '14', '200'] if m == 50 else [None] * 3), None, f'{18 + h * .1}']}
                R['46086'] = R['46025']
                if m == 0: R['46232'] = [None, None, None, '1.3', '15', '190', None, '20.0']; R['SDBC1'] = ['270', '3', '4', None, None, None, None, '15']
                for k, v in R.items(): s['rows'].setdefault(k, {})[t // 60] = v
            N.save(s, now); return d      # (its own trimming: 9 days, 46 for the wind stations, of which 46086 and 46025 are two)
        def kept(root, today, d, log=None):
            b = io.StringIO()
            with contextlib.redirect_stdout(b): P.update(root, today, kept=P.Kept(d, d))
            return b.getvalue()
        NOW = secs('2026-10-12T14:23:00Z'); T = D(2026, 10, 12); at = secs('2026-10-08T14:00:00Z'); reset(); d0 = copies(NOW)
        def store(d, f):
            with gzip.open(f'{d}/store.json.gz', 'rt') as h: s = json.load(h)
            f(s)
            with gzip.open(f'{d}/store.json.gz', 'wt') as h: json.dump(s, h)
    if wanted(9):
        import subprocess; r = new(D(2026, 7, 1)); log = kept(r, T, d0); d = day(r, D(2026, 10, 8))
        check('9a the days are made from the copies without one request', d and all(d.get(p) for p in P.PARTS) and not REQ, (log, d and list(d), REQ[:2]))
        reset(); r2 = new(D(2026, 10, 1)); run(r2, T); e = day(r2, D(2026, 10, 8))
        for la, lo in ((33.4, -118.0), (30.3, -120.6), (34.5, -117.0)): check(f'9b the temperature at {la}, {lo} is what the server gives', abs(sst(d, la, lo) - sst(e, la, lo)) <= .11 and sst(d, la, lo) > 40, (sst(d, la, lo), sst(e, la, lo)))
        for n, la, lo in (('2 km', 33.4, -118.0), ('6 km', 31.3, -118.35)):
            g, w = cur(d, n, at, la, lo), uv(at, la, lo); check(f'9b {n} radar: that hour and place', g and max(abs(g[0] - w[0]), abs(g[1] - w[1])) <= .0051, (g, w))
        A, B = ({q[0]: q for q in x['obs']} for x in (d, e)); check('9b buoys: the same readings, names and places', A['46025'][1:] == B['46025'][1:] and A['46232'][1:] == B['46232'][1:], (A['46025'][:5], B['46025'][:5]))
        check('9b harbor stations left out', 'SDBC1' not in A and '46086' in A, list(A))
        # what each copy reaches, and nothing beyond it
        has = lambda p: [x for x in (D(2026, 8, 1) + DAY * k for k in range(75)) if (day(r, x) or {}).get(p)]; P_ = {p: has(p) for p in P.PARTS}; ix = index(r)
        check('9c temperature: the days in the copy, through two days back', (P_['sst'][0], P_['sst'][-1]) == (D(2026, 10, 6), D(2026, 10, 10)), P_['sst'])
        check('9c buoys: 9 days, not what only the four wind stations have', (P_['obs'][0], P_['obs'][-1]) == (D(2026, 10, 4), D(2026, 10, 10)), P_['obs'])
        check('9c radar, both maps: 48 days', P_['cur2'] == P_['cur6'] and (P_['cur2'][0], P_['cur2'][-1]) == (D(2026, 8, 26), D(2026, 10, 10)), (P_['cur2'][:1], P_['cur6'][:1]))
        check('9c the list says so', ix['last'] == {p: '2026-10-10' for p in P.PARTS} and ix['have'] == [['2026-08-26', '2026-10-10']] and 'hard' not in ix, ix)
        x = day(r, D(2026, 9, 1)); check('9c what a copy no longer reaches is still to come, never "no record"', 'sst' not in x and 'obs' not in x and {'sst', 'obs'} <= set(x['pend']), x.get('pend'))
        x = day(r, D(2026, 10, 7)); check('9c a day five days back is finished', 'pend' not in x and 'pend' in day(r, D(2026, 10, 8)), x.get('pend'))
        n = {f: open(os.path.join(a, f), 'rb').read() for a, _, fs in os.walk(r) for f in fs if f.endswith('.gz')}; kept(r, T, d0); check('9c a second run changes nothing', n == {f: open(os.path.join(a, f), 'rb').read() for a, _, fs in os.walk(r) for f in fs if f.endswith('.gz')})
        # day after day, with the files the server made before
        reset(); r = new(D(2026, 10, 1)); run(r, D(2026, 10, 9)); old = day(r, D(2026, 10, 3)); REQ.clear()
        for k in range(13, 19): kept(r, D(2026, 10, k), copies(secs(f'2026-10-{k}T14:23:00Z'), radar=20))
        x = [day(r, D(2026, 10, k)) for k in range(1, 17)]; check('9d a pause of some days, then the copies: every date whole, nothing asked', all(all(y.get(p) for p in P.PARTS) for y in x) and not REQ, [(y['day'], y.get('pend')) for y in x if not all(y.get(p) for p in P.PARTS)])
        check('9d and settled five days on, but for the two whose finished temperature map the copy had let go', index(r)['pend'] == [f'2026-10-{k:02d}' for k in (5, 6, 14, 15, 16)] and x[4]['pend'] == ['sst'] and x[2] == old, index(r)['pend'])
        # copies that aren't what they should be
        def without(name, **k):
            d = copies(NOW, **k)
            if name: name(d)
            r = new(D(2026, 10, 1)); log = kept(r, T, d); x = day(r, D(2026, 10, 8)) or {}; return {p for p in P.PARTS if x.get(p)}, log, r
        cut = lambda f: lambda d: open(f'{d}/{f}', 'r+b').truncate(os.path.getsize(f'{d}/{f}') // 2); gone = lambda f: lambda d: os.remove(f'{d}/{f}'); ALL = set(P.PARTS)
        def edit(f, a, b):
            def go(d): x = open(f'{d}/{f}').read(); assert a in x; open(f'{d}/{f}', 'w').write(x.replace(a, b, 1))
            return go
        for name, how, k, lost in (('no temperature copy', gone('m_mur.csv'), {}, {'sst'}), ('half a temperature copy', cut('m_mur.csv'), {}, {'sst'}), ('temperatures in kelvin', edit('m_mur.csv', 'degree_C', 'kelvin'), {}, {'sst'}), ('another map (a 0.05 degree grid)', None, {'step': .05}, {'sst'}),
                                   ('another map (another hour)', None, {'hh': 12}, {'sst'}), ('another map (another area)', None, {'north': 1}, {'sst'}), ('no radar record', gone('hfr_ucsdHfrW6.npz'), {}, {'cur6'}), ('half a radar record', cut('hfr_ucsdHfrW2.npz'), {}, {'cur2'}), ('no buoys', gone('store.json.gz'), {}, {'obs'}), ('half the buoy store', cut('store.json.gz'), {}, {'obs'})):
            got, log, _ = without(how, **k); check(f'9e {name}: only that part is missing, said, and nobody is asked', got == ALL - lost and '::warning::' in log and not REQ, (got, log[-300:]))
        def halfgrid(d): x = open(f'{d}/m_mur.csv').read().split('\n'); open(f'{d}/m_mur.csv', 'w').write('\n'.join(x[:9000] + x[9100:]))
        got, log, _ = without(halfgrid); check('9e a temperature copy with rows missing is not used', 'sst' not in got, log[-300:])
        def moved(d): os.rename(f'{d}/m_mur.csv', f'{d}/m_mur.last')
        got, log, _ = without(moved); check('9e the last good copy serves when the build was cut off', got == ALL, log[-300:])
        def nofrom(d):
            with gzip.open(f'{d}/store.json.gz', 'rt') as f: s = json.load(f)
            s['from'] = secs('2026-10-08T12:00:00Z') // H
            with gzip.open(f'{d}/store.json.gz', 'wt') as f: json.dump(s, f)
        got, log, r = without(nofrom); check('9e a buoy store whose history starts later: no half days', 'obs' not in got and (day(r, D(2026, 10, 9)) or {}).get('obs') and not (day(r, D(2026, 10, 7)) or {}).get('obs'), log[-300:])
        got, log, r = without(None, hole=D(2026, 10, 8)); check('9e a map missing between two others: still to come', 'sst' not in got and 'sst' in day(r, D(2026, 10, 8))['pend'] and day(r, D(2026, 10, 9)).get('sst'), log[-300:])
        # an old copy never finishes a day
        d = copies(secs('2026-10-10T19:00:00Z')); r = new(D(2026, 10, 1)); kept(r, D(2026, 10, 15), d); x = day(r, D(2026, 10, 10)); check('9f copies that stopped at noon: that day stays open', x and {'obs', 'cur2', 'cur6'} <= set(x['pend']), x and x.get('pend'))
        kept(r, D(2026, 10, 16), copies(secs('2026-10-16T14:23:00Z'))); x = day(r, D(2026, 10, 10)); check('9f and is whole once they run again', 'pend' not in x and x['cur2']['got'] == 26 and len({q[0]: q for q in x['obs']}['46025'][4]) == 26, x.get('pend'))
        d = copies(NOW, blank=60); r = new(D(2026, 10, 1)); kept(r, T, d); x = day(r, D(2026, 10, 10)); check('9f a radar record whose last hours are blank does not count as a look', x and 'cur2' not in x and 'cur2' not in x.get('asked', {}) and 'cur2' in x['pend'], x and (x.get('asked'), x.get('pend')))
        # what the rehearsal on the real copies showed (Dec 26, 2026)
        waves = lambda x: {q[0]: q for q in x['obs']}['46025'][5]; t8 = secs('2026-10-08T20:00:00Z') // 60
        def hourtops(s): s['rows']['46025'][str(t8)][3:6] = ['2.0', None, '200']      # a height on the hour without its period, the full reading 10 minutes before
        d = copies(NOW); store(d, hourtops); r = new(D(2026, 10, 8)); kept(r, T, d); w = [x for x in waves(day(r, D(2026, 10, 8))) if x[1] in (14 * 60 - 10, 14 * 60)]; check('9i a full wave reading goes before a nearer one without its period', len(w) == 1 and w[0][1] == 14 * 60 - 10 and w[0][3] == 14, w)
        def bare(s): s['rows']['46025'][str(t8 - 10)][4] = None
        d = copies(NOW); store(d, bare); r = new(D(2026, 10, 8)); kept(r, T, d); w = [x for x in waves(day(r, D(2026, 10, 8))) if x[1] == 14 * 60 - 10]; check('9i alone, it is kept as it is', w and w[0][3] is None and w[0][2] > 0, w)
        r = new(D(2026, 10, 8)); kept(r, D(2026, 10, 11), copies(secs('2026-10-11T14:23:00Z'))); kept(r, D(2026, 10, 13), d); w = [x for x in waves(day(r, D(2026, 10, 8))) if x[1] == 14 * 60 - 10]; check('9i a second look at the same reading never loses its period', w and w[0][3] == 14, w)
        def noname(s): s['list']['st'][0][1] = float('nan'); s['list']['st'][1][1] = ''
        d = copies(NOW); store(d, noname); r = new(D(2026, 10, 8)); kept(r, T, d); q = {x[0]: x[1] for x in day(r, D(2026, 10, 8))['obs']}; check('9i a station without a name goes by its number, never "nan"', q['46025'] == '46025' and q['46232'] == '46232', q)
        # a stop is reported before the copies run out; a damaged file older than they reach is left alone
        r = new(D(2026, 10, 1)); kept(r, T, d0); s_ = lambda n: P.stale(r, T + DAY * n, P.KEPT_STALE); check('9g two days without a run: nothing to say', s_(2) == [], s_(2)); check('9g three: the temperature, while its copy still has the days', len(s_(3)) == 1 and 'sst' in s_(3)[0], s_(3))
        p = os.path.join(r, '2026', '2026-10-08.json.gz'); good = open(p, 'rb').read(); open(p, 'wb').write(good[:900]); kept(r, T, d0); check('9g a damaged file the copies still cover is made again', open(p, 'rb').read() == good)
        p = os.path.join(r, '2026', '2026-10-05.json.gz'); open(p, 'wb').write(b'x'); log = kept(r, T, d0); check('9g an older one is reported and left', open(p, 'rb').read() == b'x' and '::error::' in log and index(r)['damaged'] == ['2026-10-05'], log[-300:])
        # the script as the workflow runs it, and the workflow
        r = new(); q = subprocess.run([sys.executable, '-c', "import sys, socket, runpy\ndef no(*a, **k): raise SystemExit('ASKED')\nsocket.socket.connect = no; socket.create_connection = no; socket.getaddrinfo = no\nsys.argv = sys.argv[1:]; sys.path.insert(0, 'pipeline'); runpy.run_path(sys.argv[0], run_name='__main__')", 'pipeline/past_days.py', r, '--kept', d0, d0, '--today', '2026-10-12'], cwd=ROOT, capture_output=True, text=True)
        check('9h the script reads the copies by default and connects to nothing', q.returncode in (0, 3) and 'ASKED' not in q.stdout + q.stderr and '0 requests' in q.stdout and all(day(r, D(2026, 10, 8)).get(p) for p in P.PARTS), (q.returncode, q.stdout[-300:], q.stderr[-300:]))
        wf, daily_ = (open(os.path.join(ROOT, '.github', 'workflows', f)).read() for f in ('past.yml', 'daily.yml')); part = lambda y: sorted(set(re.findall(r'uses: actions/cache(?:/restore)?@(v\d+)\n\s+with:\n\s+path: (pipeline/\S+)\n\s+key: \S.*\n\s+restore-keys: (\S+)', y)))
        check('9h the workflow restores the very paths the hourly build saves', part(wf) == [x for x in part(daily_) if x[1] in ('pipeline/in', 'pipeline/buoys')] and len(part(wf)) == 2, (part(wf), part(daily_)))
        check('9h and never writes to that cache, nor asks the server', not re.search(r'actions/cache(/save)?@', wf) and '--server' not in wf and re.search(r'python3 past_days\.py /tmp/past/past \|\|', wf))

    # ---------- 10. copies that stopped, went back or lack something (the fresh review of Dec 26, 2026) ----------
    if wanted(0):
        def go(r, days, d):
            for k in days: kept(r, D(2026, 10, k), d)
        d8 = copies(NOW, hole=D(2026, 10, 8)); r = new(D(2026, 10, 1)); go(r, (12, 13, 14, 15, 19, 20, 21, 22), d8); x = day(r, D(2026, 10, 8)); check('10 a copy that has stopped, with a map missing: never "no record"', 'sst' not in x and 'sst' in x.get('pend', []), (x.get('sst', '-'), x.get('pend')))
        r = new(D(2026, 10, 8)); go(r, (12, 13, 14, 15, 16), d0); x = day(r, D(2026, 10, 10)); check('10 looking again at a copy that has stopped is not the second look', x.get('pend') == list(P.PARTS) and max(x['asked'].values()) < 5, (x.get('pend'), x['asked']))
        w16 = copies(secs('2026-10-16T14:23:00Z'), warm=1); a = sst(x, 33.4, -118.0); kept(r, D(2026, 10, 16), w16); x = day(r, D(2026, 10, 10)); check('10 it comes when the copy runs again: the finished temperature', 'pend' not in x and abs(sst(x, 33.4, -118.0) - a - 1.8) <= .11, (x.get('pend'), a, sst(x, 33.4, -118.0)))
        w13 = copies(secs('2026-10-13T14:23:00Z'), warm=1); r = new(D(2026, 10, 8)); kept(r, D(2026, 10, 13), w13); p = os.path.join(r, '2026', '2026-10-11.json.gz'); good = open(p, 'rb').read(); kept(r, D(2026, 10, 16), d0); check('10 an older copy never goes over a newer one', open(p, 'rb').read() == good, day(r, D(2026, 10, 11))['asked'])
        both = copies(secs('2026-10-16T14:23:00Z')); shutil.copy(f'{w16}/m_mur.csv', f'{both}/m_mur.last'); r = new(D(2026, 10, 8)); kept(r, D(2026, 10, 16), both); check('10 the newest copy goes before the last good one', abs(sst(day(r, D(2026, 10, 11)), 33.4, -118.0) - (temp(secs('2026-10-11T09:00:00Z'), 33.4, -118.0) * 1.8 + 32)) <= .06, sst(day(r, D(2026, 10, 11)), 33.4, -118.0))
        # the finished map goes over the server's larger one, where it reaches; a thin one doesn't
        reset(); r = new(D(2026, 10, 8)); run(r, D(2026, 10, 13)); o = day(r, D(2026, 10, 11)); kept(r, D(2026, 10, 16), w16); x = day(r, D(2026, 10, 11))
        check('10 the finished map goes over the larger one the server gave', 'pend' not in x and abs(sst(x, 33.4, -118.0) - sst(o, 33.4, -118.0) - 1.8) <= .11 and sst(x, 30.0, -118.0) == sst(o, 30.0, -118.0) > 40 and [x['sst'][k] for k in ('ny', 'nx', 'lat0', 'n')] == [o['sst'][k] for k in ('ny', 'nx', 'lat0', 'n')], (x.get('pend'), sst(x, 33.4, -118.0), sst(o, 33.4, -118.0), sst(x, 30.0, -118.0)))
        def thin(d, k=10):
            f = f'{d}/m_mur.csv'; x = open(f).read().split('\n'); open(f, 'w').write('\n'.join(l.rsplit(',', 1)[0] + ',NaN' if i > 1 and i % k == 0 and l else l for i, l in enumerate(x)))
        t16 = tempfile.mkdtemp(dir=TMP); shutil.copytree(w16, t16, dirs_exist_ok=True); thin(t16); reset(); r = new(D(2026, 10, 8)); run(r, D(2026, 10, 13)); kept(r, D(2026, 10, 16), t16); x = day(r, D(2026, 10, 11)); check('10 a thinner one does not', x['sst'] == o['sst'], sst(x, 33.4, -118.0))
        t16 = tempfile.mkdtemp(dir=TMP); shutil.copytree(w16, t16, dirs_exist_ok=True); thin(t16, 100); reset(); r = new(D(2026, 10, 8)); run(r, D(2026, 10, 13)); kept(r, D(2026, 10, 16), t16); x = day(r, D(2026, 10, 11)); q, w = P.unpack_sst(o['sst']), P.unpack_sst(x['sst'])
        check('10 a cell or two without a value keep the old one', x['sst']['n'] == o['sst']['n'] and ((q > 0) == (w > 0)).all() and 100 < ((q == w) & (q > 0))[20:].sum() < 2000, (x['sst']['n'], o['sst']['n'], int(((q == w) & (q > 0))[20:].sum())))
        g = {**o['sst'], 'lat0': o['sst']['lat0'] + .01}; check('10 a map half a cell off is not laid over', P.lay_over(o['sst'], {**g, 'ny': g['ny'] - 1, 'f10': P.pack_sst(q[:-1])}) is None and P.lay_over(o['sst'], {**o['sst'], 'ny': g['ny'] - 1, 'f10': P.pack_sst(q[:-1])}))
        # radar: the record is never corrected later, so a second look fills in and changes nothing
        r = new(D(2026, 10, 8)); kept(r, D(2026, 10, 13), copies(secs('2026-10-13T14:23:00Z'))); a = day(r, D(2026, 10, 11)); kept(r, D(2026, 10, 16), copies(secs('2026-10-16T14:23:00Z'), scale=.5)); x = day(r, D(2026, 10, 11)); check('10 a second look at the radar only fills in', x['cur2'] == a['cur2'] and x['cur6'] == a['cur6'] and 'pend' not in x, x.get('pend'))
        r = new(D(2026, 10, 9)); kept(r, D(2026, 10, 12), copies(secs('2026-10-10T19:00:00Z'))); a = day(r, D(2026, 10, 10)); kept(r, D(2026, 10, 16), copies(secs('2026-10-16T14:23:00Z'), scale=.5)); x = day(r, D(2026, 10, 10)); t = secs('2026-10-10T16:00:00Z'); g = [cur(y, '2 km', t, 33.4, -118.0) for y in (a, x)]
        check('10 but after one that ended in the middle of the date, its hours are taken again', 'cur2' not in a.get('asked', {}) and all(g) and abs(g[1][1] - g[0][1] / 2) <= .011 and x['cur2']['got'] == 26, g)
        r = new(D(2026, 10, 11)); kept(r, D(2026, 10, 13), copies(secs('2026-10-13T14:23:00Z'))); kept(r, D(2026, 10, 16), copies(secs('2026-10-16T03:00:00Z'))); x = day(r, D(2026, 10, 11)); check('10 a copy from the evening before is a day younger (Pacific dates)', x['asked']['obs'] == x['asked']['cur2'] == 4 and {'obs', 'cur2'} <= set(x.get('pend', [])), x['asked'])
        # a station whose own file failed: the date waits for it
        def gap(s): s['gaps'] = ['46232']; del s['rows']['46232']
        d = copies(NOW); store(d, gap); r = new(D(2026, 10, 1)); kept(r, T, d); x = day(r, D(2026, 10, 7)); y = day(r, D(2026, 10, 5)); check('10 a buoy whose file failed: the date waits for it', x.get('pend') == ['obs'] and '46232' not in {q[0] for q in x['obs']}, x.get('pend'))
        check('10 but not for ever', 'obs' not in y.get('pend', []), y.get('pend'))
        kept(r, D(2026, 10, 13), copies(secs('2026-10-13T14:23:00Z'))); x = day(r, D(2026, 10, 7)); check('10 and has it the next day', 'pend' not in x and '46232' in {q[0] for q in x['obs']}, x.get('pend'))
        # one date missing between others is said while its copy may still get it; a damaged file is only made again whole
        r = new(D(2026, 10, 1)); kept(r, T, d8); x = [P.stale(r, T + DAY * n, P.KEPT_STALE) for n in (-1, 0, 2, 3)]; check('10 one missing date is reported four days on', '2026-10-08' not in str(x[0]) and len(x[1]) == 1 and '2026-10-08' in x[1][0] and 'sst' in x[1][0] and '2026-10-08' in str(x[2]) and '2026-10-08' not in str(x[3]), x)
        r = new(D(2026, 10, 1)); kept(r, T, d0); p = os.path.join(r, '2026', '2026-10-08.json.gz'); good = open(p, 'rb').read(); open(p, 'wb').write(b'x'); log = kept(r, T, d8); check('10 a damaged file is not replaced by one without its temperature', open(p, 'rb').read() == b'x' and index(r)['damaged'] == ['2026-10-08'], log[-300:])
        less = copies(NOW); store(less, gap); kept(r, T, less); check('10 nor by one with fewer stations', open(p, 'rb').read() == b'x' and index(r)['damaged'] == ['2026-10-08'], index(r).get('damaged'))
        half = copies(NOW)
        with np.load(f'{half}/hfr_ucsdHfrW2.npz') as z: z = dict(z)
        k = secs('2026-10-08T07:00:00Z') // H - int(z['h0']); z['u'][k:k + 26] = z['v'][k:k + 26] = -128; np.savez_compressed(f'{half}/hfr_ucsdHfrW2.npz', **z); kept(r, T, half); check('10 nor by one without its currents', open(p, 'rb').read() == b'x' and index(r)['damaged'] == ['2026-10-08'], index(r).get('damaged'))
        kept(r, T, d0); check('10 and is made again once all of it is there', open(p, 'rb').read() == good and 'damaged' not in index(r), index(r).get('damaged'))
        # as past.yml runs it: the two folders beside the script, and a red run when something stops
        import subprocess; here = tempfile.mkdtemp(dir=TMP); [shutil.copy(os.path.join(ROOT, 'pipeline', f), here) for f in os.listdir(os.path.join(ROOT, 'pipeline')) if f.endswith('.py')]; x = open(f'{here}/past_days.py').read(); y = re.sub(r'\nCELLS = \{.*', '\nCELLS = {"cur2": 50, "cur6": 80}', x); assert x != y; open(f'{here}/past_days.py', 'w').write(y); os.symlink(d0, f'{here}/in'); os.symlink(d0, f'{here}/buoys'); r = new(); said = {}
        for n in (12, 15, 16, 17, 18): q = subprocess.run([sys.executable, f'{here}/past_days.py', r, '--today', f'2026-10-{n}'], capture_output=True, text=True, env={**os.environ, 'HTTPS_PROXY': 'http://127.0.0.1:9', 'HTTP_PROXY': 'http://127.0.0.1:9'}); said[n] = (q.returncode, [x.split()[2] for x in q.stdout.splitlines() if '::error::' in x], q.stdout[-200:] + q.stderr[-200:])
        check('10 the workflow\'s own command: finds the copies, and ends red as soon as one has stopped', said[12][:2] == (0, []) and all(day(r, D(2026, 10, 8)).get(p) for p in P.PARTS) and said[15][:2] == (0, []) and said[16][:2] == (3, ['sst:']) and said[17][:2] == (3, ['sst:']) and said[18][:2] == (3, ['sst:', 'obs:']), said)

finally: shutil.rmtree(TMP, ignore_errors=True)
print(f"{'FAILED: ' + ', '.join(fails) if fails else 'all passed'}"); sys.exit(1 if fails else 0)
