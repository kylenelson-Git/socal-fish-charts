#!/usr/bin/env python3
"""Variants of the pinned data day (tools/suites.json "fixture"), for tools/test_conditions.py: the same real day, with only the fields
the app reads changed to make one condition (a gale, a cold bay, a missing file, a clock on a DST change...).

    python3 tools/make_fixture_variant.py [OUT] [--only calm,gale,...]

Writes one folder per variant under OUT (a new temporary folder when OUT is left out; never inside the repository). A folder holds only
the data files the variant changes, and variant.json: the clock to start the app at (clock_utc), the files the server should answer 404
for (missing), the NWS alerts to answer with (alerts, or null for none), and a note. Every other file is the fixture's own.

Formats (web/app.js unpack()): a temperature grid is "<tag>:<base64 of one byte a cell>", south row first, 255 = no value;
  t8: 55 + 0.1 v °F (app.json "temp", history.json days' "t"); t15: 50 + 0.15 v °F (app.json "temp15", read first);
  t16: 45 + 0.16 v °F (history.json days' "t16", read first; pipeline/make_app_data.py history_days(), Dec 15, 2026).
wind.json grids are one character a cell (WCH: codes 35..126 without the backslash, in order, are 0..90; anything else is no value),
in steps of WSC: s and g 1 kn, w 0.5 ft.
"""
import argparse, base64, copy, datetime as dt, json, os, re, sys, tempfile
import numpy as np

TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
UTC = dt.timezone.utc


def fixture_dir():
    s = json.load(open(os.path.join(TOOLS, 'suites.json'), encoding='utf-8'))
    return os.path.join(ROOT, s['fixture'])


def fixture_clock():
    man = json.load(open(os.path.join(fixture_dir(), 'MANIFEST.json'), encoding='utf-8'))
    return dt.datetime.fromisoformat(man['clock_utc'].replace('Z', '+00:00'))


# ---------- the grids ----------
SCALES = {'t8': (55.0, 0.1), 't15': (50.0, 0.15), 't16': (45.0, 0.16)}


def grid_f(s):
    """'t8:...' -> (tag, float array of °F with NaN for no value)"""
    tag, b = s.split(':', 1)
    u = np.frombuffer(base64.b64decode(b), 'u1')
    lo, step = SCALES[tag]
    f = lo + step * u.astype(float)
    f[u == 255] = np.nan
    return tag, f


def grid_s(tag, f):
    lo, step = SCALES[tag]
    v = np.clip(np.rint((f - lo) / step), 0, 254)
    v[np.isnan(f)] = 255
    return tag + ':' + base64.b64encode(v.astype('u1').tobytes()).decode()


def regrid(s, fn):
    tag, f = grid_f(s)
    return grid_s(tag, fn(f))


# ---------- the bays (cell centers inside these outlines; land in them is drawn over by the app) ----------
# San Diego Bay from the entrance channel to the south bay, kept to the bay side of Point Loma and the Silver Strand (lat, lon)
SD_BAY = [(32.690, -117.236), (32.722, -117.232), (32.736, -117.200), (32.728, -117.168), (32.703, -117.150), (32.665, -117.118),
          (32.622, -117.098), (32.585, -117.098), (32.582, -117.122), (32.618, -117.132), (32.648, -117.150), (32.672, -117.165),
          (32.688, -117.185), (32.692, -117.212)]
MISSION_BAY = [(32.758, -117.243), (32.772, -117.245), (32.802, -117.238), (32.812, -117.212), (32.796, -117.195), (32.770, -117.200),
               (32.757, -117.222)]


def inside(poly, la, lo):
    n, c = len(poly), np.zeros(la.shape, bool)
    for k in range(n):
        (a1, o1), (a2, o2) = poly[k], poly[(k + 1) % n]
        hit = ((a1 > la) != (a2 > la)) & (lo < (o2 - o1) * (la - a1) / ((a2 - a1) or 1e-12) + o1)
        c ^= hit
    return c


def bay_mask(grid):
    j, i = np.mgrid[0:grid['ny'], 0:grid['nx']]
    la, lo = grid['lat0'] + j * grid['res'], grid['lon0'] + i * grid['res']
    return (inside(SD_BAY, la, lo) | inside(MISSION_BAY, la, lo)).ravel()


# ---------- wind.json ----------
def wch_dec(c):
    o = ord(c)
    if o < 35 or o > 126 or o == 92:
        return None
    return o - 35 - (1 if o > 92 else 0)


def wch_enc(v):
    v = max(0, min(90, int(round(v))))
    o = 35 + v
    return chr(o + 1 if o >= 92 else o)


def wind_set(w, kn, gust, ft):
    """every cell with a value, every hour: wind kn, gusts gust, seas ft (wind.json and its far grid)"""
    for g in (w, w.get('far') or {}):
        for key, val in (('s', kn), ('g', gust), ('w', ft * 2)):
            if key in g:
                g[key] = [''.join(c if wch_dec(c) is None else wch_enc(val) for c in row) for row in g[key]]
    return w


def now_set(n, kn, gust, ft):
    for s in n.get('stations', []):
        if s.get('windKn') is not None: s['windKn'] = float(kn)
        if s.get('gustKn') is not None: s['gustKn'] = float(gust)
        if s.get('waveFt') is not None: s['waveFt'] = float(ft)
    return n


# ---------- the clock: every date in the daily build's files moved as far as the clock moves ----------
DAILY = ['app.json', 'history.json', 'now.json', 'currents.json', 'wind.json', 'bait.json', 'landings.json', 'kelp.json', 'curfc.json',
         'baja.json', 'storms.json', 'status.json', 'accuracy.json']
DATE = re.compile(r'^(\d{4}-\d{2}-\d{2})$')
STAMP = re.compile(r'^(\d{4}-\d{2}-\d{2})T(\d{2})(?::(\d{2}))?(?::(\d{2}))?(Z|[+-]\d{2}:\d{2})?$')


def shift_str(s, delta, days):
    if DATE.match(s):
        return (dt.date.fromisoformat(s) + dt.timedelta(days=days)).isoformat()
    m = STAMP.match(s)
    if not m:
        return s
    d, hh, mm, ss, tz = m.groups()
    off = dt.timedelta(0) if tz in (None, 'Z') else (1 if tz[0] == '+' else -1) * dt.timedelta(hours=int(tz[1:3]), minutes=int(tz[4:6]))
    t = dt.datetime.fromisoformat(f'{d}T{hh}:{mm or "00"}:{ss or "00"}') + delta   # in the string's own offset
    out = t.strftime('%Y-%m-%dT%H') + (t.strftime(':%M') if mm is not None else '') + (t.strftime(':%S') if ss is not None else '')
    return out + (tz or '')


def shift(v, delta, days):
    if isinstance(v, dict):
        return {shift_str(k, delta, days): shift(x, delta, days) for k, x in v.items()}
    if isinstance(v, list):
        return [shift(x, delta, days) for x in v]
    if isinstance(v, str):
        return shift_str(v, delta, days)
    return v


LA = None
try:
    from zoneinfo import ZoneInfo
    LA = ZoneInfo('America/Los_Angeles')
except Exception:   # (Windows without tzdata: the fixed dates below are worked out by hand)
    pass


def local_date(t, fallback_offset_h):
    return (t.astimezone(LA) if LA else t + dt.timedelta(hours=fallback_offset_h)).date()


# ---------- the variants ----------
class Fx:
    def __init__(self):
        self.dir, self.cache = fixture_dir(), {}

    def get(self, name):
        if name not in self.cache:
            self.cache[name] = json.load(open(os.path.join(self.dir, name), encoding='utf-8'))
        return copy.deepcopy(self.cache[name])


def v_calm(fx):
    return {'wind.json': wind_set(fx.get('wind.json'), 1, 2, 0.5), 'now.json': now_set(fx.get('now.json'), 1, 2, 0.5)}, {
        'note': 'wind 1 kn, gusts 2 kn, seas 0.5 ft everywhere and every hour (the forecast and the buoys)'}


GALE_ALERT = {"features": [{"properties": {"event": "Gale Warning", "onset": "2026-12-11T19:00:00+00:00", "ends": "2026-12-12T20:00:00+00:00",
    "headline": "Gale Warning issued December 11 at 9:00AM PST until December 12 at 12:00PM PST by NWS San Diego CA",
    "description": "* WHAT...West winds 25 to 35 kt with gusts up to 40 kt and seas 10 to 14 ft.", "geocode": {"UGC": ["PZZ775", "PZZ750", "PZZ745"]}}}]}


def v_gale(fx):
    return {'wind.json': wind_set(fx.get('wind.json'), 30, 38, 12), 'now.json': now_set(fx.get('now.json'), 30, 38, 12)}, {
        'alerts': GALE_ALERT, 'note': 'wind 30 kn, gusts 38 kn, seas 12 ft everywhere and every hour (forecast and buoys), and an NWS Gale Warning'}


def v_cloudy(fx):
    a, h = fx.get('app.json'), fx.get('history.json')
    # the build had no usable sharp map (pipeline SFC_BLEND_FALLBACK, as tools/test_blend_fallback_app.py writes it): the blend tuned to the buoys
    a['sdays'] = []; a['brk'] = []
    a['stats'].update(fromSharp=None, src='blend', blendDay='2026-12-10', w=0.0)
    a['heads'] = ['No sharp satellite map since Wed Dec 9, 8:00 AM: NOAA’s server hasn’t delivered it and the last copy is over 72 hours old. '
                  'This chart is NASA’s smoother gap-free blend tuned to the buoys, so temperature breaks aren’t drawn and it’s less sure away from the buoys.']
    # and the satellite days mostly cloud: each day's map is that day's blend under the clouds (history_days' fill), a few % clear
    blend = a['temp']
    for k, d in enumerate(h['days']):
        d['t'] = blend if k == len(h['days']) - 1 else d['t']
        d['clear'] = [9, 6, 4, 7, 5, 2][k % 6]
        d['brk'] = []
    return {'app.json': a, 'history.json': h}, {'note': 'no sharp satellite map (stats.src blend, no breaks), every satellite day 2-9% clear, the newest all blend'}


def v_coldbay(fx):
    a, h = fx.get('app.json'), fx.get('history.json')
    m = bay_mask(a['grid'])

    def cold(f):
        f = f.copy(); f[m & ~np.isnan(f)] = 55.0; return f
    a['temp'] = regrid(a['temp'], cold); a['temp15'] = regrid(a['temp15'], cold)
    for d in h['days']:
        d['t'] = regrid(d['t'], cold)
        if 't16' in d: d['t16'] = regrid(d['t16'], cold)
    return {'app.json': a, 'history.json': h}, {'note': f'San Diego Bay and Mission Bay ({int(m.sum())} cells) at 55°F against about 70°F open water'}


SUMMER = 9.5   # °F added: the pinned day's 70-71°F off San Diego becomes about 80°F


def v_summer(fx):
    a, h, n = fx.get('app.json'), fx.get('history.json'), fx.get('now.json')
    warm = lambda f: f + SUMMER
    a['temp'] = regrid(a['temp'], warm); a['temp15'] = regrid(a['temp15'], warm)
    a['range'] = [round(x + SUMMER, 2) for x in a['range']]
    for g in a.get('iso') or []: g['f'] = round(g['f'] + SUMMER, 2)
    for b in a.get('buoys') or []:
        for k in ('f', 'f24'):
            if isinstance(b.get(k), (int, float)): b[k] = round(b[k] + SUMMER, 2)
    for d in h['days']: d['t'] = regrid(d['t'], warm)   # (t8 tops out at 80.4°F: the warmest days' cells read 80.4 there)
    for s in n.get('stations', []):
        if isinstance(s.get('waterF'), (int, float)): s['waterF'] = round(s['waterF'] + SUMMER, 1)
    return {'app.json': a, 'history.json': h, 'now.json': n}, {
        'note': f'every temperature +{SUMMER}°F (grids, range, isotherms, buoys, now.json water): about 80°F off San Diego; headline text unchanged'}


def v_nonow(fx):
    return {}, {'missing': ['now.json'], 'note': 'now.json answers 404 (the buoy and shore readings file is missing)'}


def clock_variant(fx, at, la_offset_h, note):
    pin = fixture_clock()
    delta = at - pin
    days = (local_date(at, la_offset_h) - local_date(pin, -8)).days
    files = {f: shift(fx.get(f), delta, days) for f in DAILY if os.path.exists(os.path.join(fx.dir, f))}
    return files, {'clock_utc': at.strftime('%Y-%m-%dT%H:%M:%SZ'), 'note': note + f' (every date in the daily files moved {delta}, day-only dates {days} days)'}


def v_dst_spring(fx):
    return clock_variant(fx, dt.datetime(2026, 3, 8, 9, 30, tzinfo=UTC), -8, 'clock 1:30 AM PST Sun Mar 8, 2026, half an hour before the clocks go forward')


def v_dst_fall(fx):
    return clock_variant(fx, dt.datetime(2026, 11, 1, 8, 30, tzinfo=UTC), -7, 'clock 1:30 AM PDT Sun Nov 1, 2026, the first of the two 1:30s')


def v_yearend(fx):
    return clock_variant(fx, dt.datetime(2027, 1, 1, 7, 50, tzinfo=UTC), -8, 'clock 11:50 PM PST Thu Dec 31, 2026; the forecast and stamps run into Jan 2027')


def v_t16(fx):
    h = fx.get('history.json')
    for d in h['days']:
        tag, f = grid_f(d['t'])
        d['t16'] = grid_s('t16', f)   # the same map on 45 to 85.6°F, beside "t" (as pipeline/make_app_data.py history_days() writes it)
    return {'history.json': h}, {'note': 'history.json days carry "t16" (45-85.6°F) beside "t", made from "t"; app.json carries no cube16 '
                                         '(cube16/scube16 are the pipeline\'s site data, read by the app only through history "t16")'}


VARIANTS = {'calm': v_calm, 'gale': v_gale, 'cloudy': v_cloudy, 'coldbay': v_coldbay, 'summer': v_summer, 'nonow': v_nonow,
            'dst_spring': v_dst_spring, 'dst_fall': v_dst_fall, 'yearend': v_yearend, 't16': v_t16}


def build(out=None, only=None):
    """Write the variants under out (a new temp folder when None). Returns {name: {dir, clock_utc, missing, alerts, note, files}}."""
    out = os.path.realpath(out or tempfile.mkdtemp(prefix='scb-variants-'))
    if out == ROOT or out.startswith(ROOT + os.sep):
        raise SystemExit(f'make_fixture_variant: {out} is inside the repository; variants go in a temporary folder')
    fx, pin, res = Fx(), fixture_clock(), {}
    for name in only or VARIANTS:
        files, meta = VARIANTS[name](fx)
        d = os.path.join(out, name); os.makedirs(d, exist_ok=True)
        for f, data in files.items():
            with open(os.path.join(d, f), 'w', encoding='utf-8') as fh:
                json.dump(data, fh, separators=(',', ':'), ensure_ascii=False)
        meta = {'clock_utc': pin.strftime('%Y-%m-%dT%H:%M:%SZ'), 'missing': [], 'alerts': None, **meta, 'files': sorted(files)}
        json.dump(meta, open(os.path.join(d, 'variant.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
        res[name] = {'dir': d, **meta}
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('out', nargs='?')
    ap.add_argument('--only')
    a = ap.parse_args()
    for name, m in build(a.out, a.only.split(',') if a.only else None).items():
        print(f'{name}: {m["dir"]} clock {m["clock_utc"]}; {m["note"]}')
