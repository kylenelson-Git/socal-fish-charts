#!/usr/bin/env python3
"""The past-day files behind "Fill in past catches" (pipeline/past_days.py; the spec's section of that name; plans/past-days.md), against a
made-up NOAA ERDDAP server: no network. Every value is worked out from its place and hour, so a wrong row, hour or unit shows.
    python3 tools/test_past_days.py [ignored]      all of it; SFC_PARTS=35 runs only parts 3 and 5 (while fixing something)"""
import base64, contextlib, datetime as dt, gzip, io, json, math, os, re, shutil, socket, sys, tempfile, urllib.error, urllib.parse, urllib.request
import numpy as np
from scipy.io import netcdf_file
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); TMP = tempfile.mkdtemp(prefix='sfc-past-')
os.environ.update(SFC_REQ_LOG=os.path.join(TMP, 'req.log'), SFC_PAST_PAUSE='0')
fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-700:]))
    if not ok: fails.append(name)
def blocked(*a, **k): raise ConnectionRefusedError('test: network blocked')
socket.create_connection = blocked

D = dt.date; UTC = dt.timezone.utc; H = 3600
REQ, AGENTS = [], []
class S:   # what the made-up server does; reset() before each part
    status = {}; no_sst = set(); no_hours = set(); units = {}; last = None; bad = None; stuck = None; empty = None; cells = None
def reset():
    REQ.clear(); AGENTS.clear(); S.status = {}; S.no_sst = set(); S.no_hours = set(); S.units = {}; S.last = None; S.bad = None; S.stuck = None; S.empty = None; S.cells = None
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
    if S.empty == kind: return b'<html>busy</html>'
    if kind == 'obs':
        a, b = secs(re.search(r'time>=([^&]+)', q)[1]), secs(re.search(r'time<([^&]+)', q)[1])
        out = ['station,station_name,longitude,latitude,time,WD,WSPD,GST,WVHT,DPD,MWD,WTMP', S.units.get('obs', ',,degrees_east,degrees_north,UTC,degrees_true,m s-1,m s-1,m,s,degrees_true,degree_C')]
        for t in range(a - a % 600, b, 600):
            if t < a: continue
            m = t % H // 60; ts = dt.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ'); h = t // H % 24; same = S.stuck == '46025'
            out.append(f'46025,"Santa Monica Basin, CA",-119.045,33.755,{ts},{270},{5 if same else 2 + h * .25},{6 if same else 3 + h * .25},{1 + h * .05 if m == 50 else "NaN"},{14 if m == 50 else "NaN"},{200 if m == 50 else "NaN"},{18 + h * .1}')
            if m == 0: out.append(f'46232,"Point Loma South, CA",-117.431,32.53,{ts},NaN,NaN,NaN,{99 if S.bad == "wave" else 1.3},15,190,20.0')
        return '\n'.join(out).encode() + b'\n'
    (t0, _, t1), (a0, st, a1), (o0, _, o1) = [re.fullmatch(r'\(([^)]*)\):(\d+):\(([^)]*)\)', x).groups() for x in re.findall(r'\[([^\]]*)\]', q)[:3]]
    end = S.last if S.last is not None and kind != "obs" else secs('2030-01-01T00:00:00Z')
    while kind == 'sst' and dt.datetime.fromtimestamp(end, UTC).date() in S.no_sst: end -= 86400
    t0, t1 = secs(t0), end if t1 == 'last' else secs(t1)
    if max(t0, t1) > end: no(url, 404, NONE + 'Query error: For variable=v axis#0=time Constraint="[]": "Stop" is greater than the axis maximum=x (and even y).')   # the whole request, not only the late part
    step = .01 * int(st) if kind == 'sst' else .25 if kind == 'w6' else .1
    la = np.round(np.arange(float(a0), float(a1) + 1e-6, step), 4); lo = np.round(np.arange(float(o0), float(o1) + 1e-6, step), 4)
    ts = [t for t in range(t0, t1 + 1, 86400 if kind == 'sst' else H) if not (kind == 'sst' and dt.datetime.fromtimestamp(t, UTC).date() in S.no_sst) and not (kind != 'sst' and t in S.no_hours)]
    if not ts: no(url, 404, NONE)
    T, A, O = np.meshgrid(np.array(ts, 'f8'), la, lo, indexing='ij'); dims = {'time': (ts, 'seconds since 1970-01-01T00:00:00Z'), 'latitude': (la, 'degrees_north'), 'longitude': (lo, 'degrees_east')}
    if kind == 'sst':
        v = temp(T, A, O); v[O > -116.4] = np.nan
        if S.bad == 'sst': v[:, 5:9, 5:9] = 60
        if S.bad == 'hole': v[:, :, 40:] = np.nan
        return nc(dims, {'analysed_sst': (v, 'degree_C')})
    u, v = uv(T, A, O); u = u + 0 * O; v = v + 0 * A; land = O > -117.3; u[land] = v[land] = np.nan
    if S.bad == 'fast': u[:, 3, 3] = 3.0
    if S.bad == 'wild': u[:, 4, 4] += .9
    if S.cells: i, h = S.cells; k = [x for x, t in enumerate(ts) if t // H % 24 == h]; u[k, i, i] = v[k, i, i] = np.nan
    return nc(dims, {'water_u': (u, 'm s-1'), 'water_v': (v, 'm s-1')})
def fake(url, data=None, timeout=None, *a, **k):
    u = url.full_url if isinstance(url, urllib.request.Request) else url; AGENTS.append(url.get_header('User-agent') if isinstance(url, urllib.request.Request) else None); return Resp(server(u))
urllib.request.urlopen = fake
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
try: import past_days as P
except ImportError as e: print('FAIL past_days.py is there:', e); sys.exit(1)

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
    g = next(x for x in d['cur'] if x['name'] == name); m = np.unpackbits(np.frombuffer(base64.b64decode(g['m']), 'u1'))[:g['ny'] * g['nx']]; h = (t - d['t0']) // H
    k = round((la - g['lat0']) / g['dlat']) * g['nx'] + round((lo - g['lon0']) / g['dlon'])
    if not m[k]: return None
    n, c = int(m.sum()), int(m[:k].sum()); u, v = i8(g['u']), i8(g['v']); assert len(u) == n * d['nh']
    return None if u[h * n + c] == -128 else (u[h * n + c] / 100, v[h * n + c] / 100)

wanted = lambda n: str(n) in os.environ.get('SFC_PARTS', '123456')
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
        check('1k names and places', b[1:4] == ['Santa Monica Basin, CA', 33.755, -119.045], b[1:4])
        check('1l nothing is left to come', 'pend' not in d and index(r)['pend'] == [], d.get('pend'))
        check('1m the list: first and last dates, first with radar', index(r)['have'] == [['2026-10-01', '2026-10-10']] and index(r)['curFrom'] == '2026-10-01' and index(r)['from'] == '2026-10-01', index(r))
        check('1n every request says who we are', AGENTS and all(a == P.polite.UA for a in AGENTS), set(AGENTS))
        n = len(REQ); run(r, D(2026, 10, 12)); check('1o a second run the same day asks for nothing', len(REQ) == n, REQ[n:])
        x = open(os.path.join(r, '2026', '2026-10-05.json.gz'), 'rb').read(); check('1p a day is small', len(x) < 200e3, len(x))
        n = len(REQ); run(r, D(2026, 10, 13)); check('1q the next day asks once per source for its one new date', sorted(k for k, _ in REQ[n:]) == ['obs', 'sst', 'w2', 'w6'], REQ[n:])

    # ---------- 2. the clock changes ----------
    if wanted(2):
        for dd, nh, t0 in ((D(2026, 11, 1), 27, '2026-11-01T06:00:00Z'), (D(2026, 3, 8), 25, '2026-03-08T07:00:00Z'), (D(2026, 7, 4), 26, '2026-07-04T06:00:00Z')):
            reset(); r = new(dd); run(r, dd + dt.timedelta(days=2)); d = day(r, dd)
            check(f'2 {dd}: {nh} hours from an hour before midnight', d and d['nh'] == nh and d['t0'] == secs(t0) and d['cur'][0]['got'] == nh, d and (d['nh'], d['t0']))
            e = secs(t0) + (nh - 1) * H; check(f'2 {dd}: its last hour is the right hour', d and abs(cur(d, '2 km', e, 33.4, -118.0)[0] - uv(e, 33.4, -118.0)[0]) <= .0051)

    # ---------- 3. what isn't there yet, and what never will be ----------
    if wanted(3):
        reset(); S.no_sst = {D(2026, 10, 10)}; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 10))
        check('3a a map not posted yet is left out and named, never called missing', d and 'sst' not in d and d['pend'] == ['sst'] and index(r)['pend'] == ['2026-10-10'], d and (d.get('sst', '-'), d.get('pend')))
        n = len(REQ); S.no_sst = set(); run(r, D(2026, 10, 13)); d = day(r, D(2026, 10, 10)); check('3b it comes in on a later run, the rest kept', d and d.get('sst') and d['obs'] and d['cur'] and 'pend' not in d and index(r)['pend'] == [], d and d.get('pend'))
        reset(); S.no_sst = {D(2026, 10, 5)}; r = new(D(2026, 10, 5)); run(r, D(2026, 10, 15)); a = day(r, D(2026, 10, 5)); run(r, D(2026, 10, 16)); b = day(r, D(2026, 10, 5))
        check('3c still absent after 10 days: settled as none', 'sst' not in a and a['pend'] == ['sst'] and b['sst'] is None and 'pend' not in b, (a.get('pend'), b.get('sst', '-')))
        n = len(REQ); run(r, D(2026, 10, 17)); check('3d a settled part is not asked for again', not any(k == 'sst' and '2026-10-05' in q for k, q in REQ[n:]), REQ[n:])
        reset(); r = new(D(2026, 1, 1)); run(r, D(2026, 10, 12), 60); d = day(r, D(2026, 3, 1))
        check('3e older than the radar keeps: none, and never asked for', d and d['cur'] is None and d['sst'] and d['obs'] and 'pend' not in d and not any(k in ('w2', 'w6') and secs(re.search(r'\((2[^)]*)\)', q)[1]) < secs('2026-07-10T00:00:00Z') for k, q in REQ), d and d.get('pend'))
        reset(); t = secs('2026-10-10T07:00:00Z'); S.no_hours = {t + k * H for k in range(5, 20)}; r = new(); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10))
        check('3f a radar day with a long gap: kept, its gap empty, and still to come', a and a['pend'] == ['cur'] and cur(a, '2 km', t + 8 * H, 33.4, -118.0) is None and cur(a, '2 km', t + 2 * H, 33.4, -118.0), a and a.get('pend'))
        S.no_hours = set(); run(r, D(2026, 10, 13)); b = day(r, D(2026, 10, 10)); check('3g a fuller copy replaces it', b and 'pend' not in b and cur(b, '2 km', t + 8 * H, 33.4, -118.0), b and b.get('pend'))
        reset(); S.no_hours = {t + k * H for k in range(5, 20)}; r = new(); run(r, D(2026, 10, 12)); a = day(r, D(2026, 10, 10)); S.no_hours = {t + k * H for k in range(2, 22)}; run(r, D(2026, 10, 13)); b = day(r, D(2026, 10, 10))
        check('3h a poorer copy never replaces what is there', a['cur'] == b['cur'])

        # the server's own end, with a map not posted yet, turns away the whole request
        reset(); S.last = secs('2026-10-09T09:00:00Z'); r = new(); log = run(r, D(2026, 10, 12)); a, b = day(r, D(2026, 10, 9)), day(r, D(2026, 10, 10))
        check('3i the newest map not posted: the days before it are still filled', a and a.get('sst') and day(r, D(2026, 10, 5)).get('sst') and day(r, D(2026, 10, 8)).get('cur') and b and 'sst' not in b and 'cur' not in b and b['pend'] == ['sst', 'cur'], (log, b and b.get('pend')))
        for part in ('sst', 'w6'):
            reset(); S.status = {part: 404}; r = new(D(2026, 9, 1)); log = run(r, D(2026, 10, 12), 40); S.status = {}; early = [day(r, D(2026, 9, 5)), day(r, D(2026, 10, 5))]; run(r, D(2026, 10, 12), 40); d = day(r, D(2026, 9, 5))
            check(f'3j {part}: "unknown dataset" is an outage, never saved as no record', not any(x and x.get('sst' if part == 'sst' else 'cur', 1) is None for x in early) and d and d['sst'] and d['cur'] and d['obs'], (log[-200:], early))
    # ---------- 4. answers that aren't what was asked ----------
    if wanted(4):
        for part, name, unit in (('sst', 'analysed_sst', 'kelvin'), ('cur', 'water_u', 'cm s-1'), ('cur', 'time', 'hours since 1970-01-01'), ('obs', 'obs', ',,degrees_east,degrees_north,UTC,degrees_true,knots,knots,ft,s,degrees_true,degree_F')):
            reset(); S.units = {name: unit}; r = new(); log = run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check(f'4a {name} in {unit[-12:]}: not used', (d is None or part not in d) and '::warning::' in log, (log[-300:], d and list(d)))
        reset(); S.bad = 'sst'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); s = d['sst']; check('4b a temperature no sea here has is dropped, the map kept', sst(d, s['lat0'] + 6 * .02, s['lon0'] + 6 * .02) == 0 and sst(d, 33.4, -118.0) > 0)
        reset(); S.bad = 'hole'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 10)); check('4c a mostly empty map is not used', d and 'sst' not in d and 'sst' in d['pend'], d and d.get('pend'))
        reset(); S.bad = 'fast'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check('4d a current over 1.2 m/s is dropped', cur(d, '2 km', at, 32.4 + .3, -118.7 + .3) is None and cur(d, '2 km', at, 33.4, -118.0))
        reset(); S.bad = 'wild'; r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); check('4e a current far off its neighbors is dropped', cur(d, '2 km', at, 32.4 + .4, -118.7 + .4) is None and cur(d, '2 km', at, 32.4 + .5, -118.7 + .4))
        reset(); S.bad = 'wave'; r = new(); run(r, D(2026, 10, 12)); o = {x[0]: x for x in day(r, D(2026, 10, 5))['obs']}; check('4f a 99 m wave is dropped, the buoy\'s water kept', o['46232'][5] == [] and o['46232'][6])
        reset(); S.stuck = '46025'; r = new(); run(r, D(2026, 10, 12)); o = {x[0]: x for x in day(r, D(2026, 10, 5))['obs']}; check('4g a wind sensor stuck all day is dropped', o['46025'][4] == [] and o['46025'][5])
        reset(); S.empty = 'sst'; r = new(); log = run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 10)); check('4h an error page is not a map', d and 'sst' not in d and d['obs'] and '::warning::' in log, log[-300:])
        reset(); S.cells = (6, 14); r = new(); run(r, D(2026, 10, 12)); d = day(r, D(2026, 10, 5)); la, lo = 32.4 + .6, -118.7 + .6
        check('4i one cell missing one hour: only that hour is empty', cur(d, '2 km', at, la, lo) is None and cur(d, '2 km', at + H, la, lo) and cur(d, '2 km', at, la, lo + .1), cur(d, '2 km', at, la, lo))

    # ---------- 5. NOAA, politely ----------
    if wanted(5):
        reset(); r = new(D(2022, 1, 1)); run(r, D(2026, 10, 12), 6); check('5a never more requests than the cap', len(REQ) == 6, len(REQ))
        k = [x for x, _ in REQ]; q = [re.search(r'\((2[^)]*)\)', y)[1][:10] for x, y in REQ if x == 'w2']
        check('5b the newest dates first, then the radar days about to expire', k == ['sst', 'w2', 'w6', 'obs', 'w2', 'w6'] and q[1] < '2026-07-20', (k, q))
        n = 0
        for z in range(60):
            n = len(REQ); run(r, D(2026, 10, 12), 12)
            if len(REQ) == n: break
        ix = index(r); check('5c a few runs fill every date from Jan 1, 2022', ix['have'] == [['2022-01-01', '2026-10-10']] and ix['pend'] == [], ix)
        check('5d the whole catch-up is under 200 requests', len(REQ) < 200, len(REQ))
        reset(); S.status = {'sst': 403}; r = new(); run(r, D(2026, 10, 12)); check('5e a server that refuses is asked once', len(REQ) == 1 and not os.path.exists(os.path.join(r, '2026')), REQ)
        S.status = {}; run(r, D(2026, 10, 12)); check('5f the next run picks up from there', day(r, D(2026, 10, 5)) and 'pend' not in day(r, D(2026, 10, 5)))
        reset(); S.status = {'w6': 503}; run(r, D(2026, 10, 13)); check('5g refused halfway: what was there stays, the list stays right', index(r)['have'][0][0] == '2026-10-01' and day(r, D(2026, 10, 5))['cur'])

        reset(); r = new(); run(r, D(2026, 10, 12)); check('5h the list says the newest date of each kind', index(r).get('last') == {'sst': '2026-10-10', 'cur': '2026-10-10', 'obs': '2026-10-10'}, index(r).get('last'))
        check('5i all current: nothing to report', getattr(P, 'stale', lambda *a: 'no stale()')(r, D(2026, 10, 12)) == [])
        S.status = {'w2': 500}; run(r, D(2026, 10, 19)); check('5j no new radar for over a week is reported, by name', getattr(P, 'stale', lambda *a: '')(r, D(2026, 10, 19)) and 'cur' in P.stale(r, D(2026, 10, 19))[0], index(r))
        check('5k nothing at all is reported too', len(getattr(P, 'stale', lambda *a: '')(new(), D(2026, 10, 12))) == 3)
    # ---------- 6. damaged files ----------
    if wanted(6):
        reset(); r = new(); run(r, D(2026, 10, 12)); p = os.path.join(r, '2026', '2026-10-05.json.gz'); good = open(p, 'rb').read()
        for name, b in (('cut short', good[:len(good) // 2]), ('not a gzip', b'hello'), ('another date', open(os.path.join(r, '2026', '2026-10-06.json.gz'), 'rb').read())):
            open(p, 'wb').write(b); run(r, D(2026, 10, 12)); check(f'6 {name}: made again', open(p, 'rb').read() == good)
        check('6 no half-written files left', not [f for _, _, fs in os.walk(r) for f in fs if f.endswith('.tmp')])
finally: shutil.rmtree(TMP, ignore_errors=True)
print(f"{'FAILED: ' + ', '.join(fails) if fails else 'all passed'}"); sys.exit(1 if fails else 0)
