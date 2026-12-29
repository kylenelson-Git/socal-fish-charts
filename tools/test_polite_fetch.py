"""Polite requests to NOAA (pipeline/polite.py and its callers, Dec 13, 2026). No network: curl and the servers are faked.

The target (README, "NOAA requests: the contract"): with DEFAULT settings the build downloads what main downloads, when main
downloads it, with only these differences:
  A. every request to NOAA, the Weather Service and NASA carries polite.UA (support@saltwaterdashboard.com)
  B. each dataset is asked only on the server that hosts it
  C. a dataset NOAA said it does not recognize costs its info page and the first data address per feed; all forms when it is back
  D. requests are counted per host and per script; a ::warning:: over a host's per-build budget; nothing is skipped for it
  E. the NDBC buoy fallback keeps main's pace (6 at a time, 90 s a file) and gains an overall limit before the script's own
Section 1 runs main's fetch.py (tools/fixtures/noaa/main-fetch-a361f4f.py, the code this branch started from) and this
branch's fetch.py against the SAME fake servers over a real day of builds, and checks that every build ends with data at least
as new as main's and differs in requests only by A to E. The option SFC_POLITE_HOLDS (off by default) is section 6.

    python3 tools/test_polite_fetch.py
"""
import contextlib, datetime as dt, importlib.util, io, json, math, os, re, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
FIX = os.path.join(ROOT, 'tools', 'fixtures', 'noaa')
TMP = tempfile.mkdtemp(prefix='scb-polite-')
os.environ.update(SFC_REQ_LOG=os.path.join(TMP, 'req.log'), SFC_DEAD_FILE=os.path.join(TMP, 'dead.txt'))
os.environ.pop('SFC_POLITE_HOLDS', None)
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import polite, fetch, goes, ndbc
spec = importlib.util.spec_from_file_location('fetch_main', os.path.join(FIX, 'main-fetch-a361f4f.py'))
fetch_main = importlib.util.module_from_spec(spec); spec.loader.exec_module(fetch_main)

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-900:]))
    if not ok: fails.append(name)

import hashlib
REF = open(os.path.join(FIX, 'main-fetch-a361f4f.py'), 'rb').read().split(b'\n', 2)[2]
check('0. the reference is main\'s fetch.py at a361f4f, unedited (git show a361f4f:pipeline/fetch.py | sha256sum)',
      hashlib.sha256(REF).hexdigest() == '330429c6a6e314a1605ae6bb981342fb935785ef3755270703388f8e887dd66e', hashlib.sha256(REF).hexdigest())

CW, PFEG, UPWELL = polite.CW, polite.PFEG, polite.UPWELL
L3S, MUR, S3A, S3B, N20, N21, AQ, BUOY = ('noaacwLEOACSPOSSTL3SnrtCDaily', 'jplMURSST41', 'noaacwS3AOLCIchlaSectorDIDaily',
    'noaacwS3BOLCIchlaSectorDIDaily', 'noaacwN20VIIRSchlaSectorUSDaily', 'noaacwN21VIIRSchlaSectorUSDaily', 'erdMWchla1day', 'cwwcNDBCMet')
# What each fake server lists. coastwatch.pfeg lists ACSPO L3S (its info page answers 200) but passes a request for its data
# through to coastwatch.noaa.gov and answers with whatever that server answers: its data, its stall, its refusal, or its 404 web
# page (production, GitHub runs 49086675026 and 49094524587 on Dec 13: main asking pfeg for it got coastwatch.noaa.gov's 404
# page). For coastwatch.noaa.gov's other datasets pfeg answers "unknown datasetID".
CIA, CIB = 'noaacwS3AOLCIchlaSectorCIDaily', 'noaacwS3BOLCIchlaSectorCIDaily'   # Dec 15, 2026: sector CI (answered like DI's data in fake_run)
LISTED = {CW: {L3S, S3A, S3B, N20, N21, CIA, CIB}, PFEG: {MUR, AQ, BUOY, L3S}, UPWELL: {MUR, AQ, BUOY}}
PASSES_THROUGH = {(PFEG, L3S): CW}

# ---------- the fake servers ----------
class _Newest(dict):   # sector CI (Dec 15, 2026) posts with its DI sibling: the same newest time
    def __missing__(self, k): return self[k.replace('SectorCI', 'SectorDI')]
NEWEST = _Newest()     # dataset id -> its newest time on the servers
EXTRA_ROWS = {}        # dataset id -> extra rows of its newest day (a re-post under the same time: more passes)
MODE = {}              # host -> '503' (refuses everything), 'stall' (no byte in time), or absent (healthy)
GONE = set()           # dataset ids (everywhere) or (host, dataset id) NOAA no longer recognizes: data and info page 404
INFO_SLOW = set()      # dataset ids whose info page doesn't answer in time
INFO_404 = set()       # dataset ids whose info page answers 404 while the data addresses work (NOAA's server inconsistent)
CALLS = []             # (side, host, url, args) of every request
SIDE = ['branch']

def csv_for(ds, last):
    t = dt.datetime.strptime(last, '%Y-%m-%dT%H:%M:%SZ')
    times = [(t - dt.timedelta(days=k)).strftime('%Y-%m-%dT%H:%M:%SZ') for k in range(6)][::-1]
    if ds == BUOY:
        rows = [f'46{k % 20:03d},-118.0,33.0,{(t - dt.timedelta(minutes=10 * k)).strftime("%Y-%m-%dT%H:%M:%SZ")},15.0,B{k % 20}' for k in range(150)]
        return 'station,longitude,latitude,time,WTMP,station_name\n,degrees_east,degrees_north,UTC,degree_C,\n' + '\n'.join(rows) + '\n'
    extra = ''.join(f'{times[-1]},33.{k + 1},-118.0,16.0,5\n' for k in range(EXTRA_ROWS.get(ds, 0)))
    if ds == L3S:
        return ('time,latitude,longitude,sea_surface_temperature,quality_level\nUTC,degrees_north,degrees_east,degree_C,\n'
                + '\n'.join(f'{x},33.0,-118.0,16.0,5' for x in times) + '\n' + extra)
    if ds == MUR:
        return ('time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n' + '\n'.join(f'{x},33.0,-118.0,16.0' for x in times) + '\n'
                + ''.join(f'{times[-1]},33.{k + 1},-118.0,16.0\n' for k in range(EXTRA_ROWS.get(ds, 0))))
    var = 'chlorophyll' if ds == AQ else 'chlor_a'
    extra = ''.join(f'{times[-1]},0.0,33.{k + 1},-118.0,0.5\n' for k in range(EXTRA_ROWS.get(ds, 0)))
    return f'time,altitude,latitude,longitude,{var}\nUTC,m,degrees_north,degrees_east,mg m-3\n' + '\n'.join(f'{x},0.0,33.0,-118.0,0.5' for x in times) + '\n' + extra

ds_of = lambda url: re.split(r'/(?:griddap|tabledap|info)/', url)[-1].split('.')[0].split('/')[0]
done = lambda args, rc, out='', err='': subprocess.CompletedProcess(args, rc, out, err)
REAL_RUN = subprocess.run
CI_N = Counter()   # requests for sector CI this build (polite counts them; they are left out of CALLS)
def fake_run(args, **kw):
    if not (isinstance(args, list) and args and args[0] == 'curl'): return REAL_RUN(args, **kw)
    url = args[-1]; host = urllib.parse.urlsplit(url).hostname; ds = ds_of(url); info = '-w' in args
    if 'SectorCI' in url:   # sector CI (Dec 15, 2026) is new in this branch, not in main: answered like DI's data, not part of the comparison with main's requests
        CI_N[host] += 1
        if '-w' in args: return done(args, 0, '200')
        open(args[args.index('-o') + 1], 'w').write(csv_for(S3A, NEWEST[S3A])); return done(args, 0)
    CALLS.append((SIDE[0], host, url, args))
    if not info and (host, ds) in PASSES_THROUGH:   # pfeg's ACSPO: coastwatch.noaa.gov's answer, whatever it is
        if MODE.get(host): pass
        else: host = PASSES_THROUGH[(host, ds)]
    if MODE.get(host) == 'stall' or (info and ds in INFO_SLOW):
        return done(args, 28, '000' if info else '', 'curl: (28) Operation timed out after 150000 milliseconds with 0 bytes received')
    if MODE.get(host) == '503': return done(args, 0, '503') if info else done(args, 22, '', 'curl: (22) The requested URL returned error: 503')
    gone = ds in GONE or (host, ds) in GONE
    if info: return done(args, 0, '404' if gone or ds in INFO_404 or ds not in LISTED.get(host, ()) else '200')
    out = args[args.index('-o') + 1]
    if gone:   # coastwatch.noaa.gov's 404 page, no reason given: the info page settles it
        open(out, 'w').write('<!DOCTYPE html><html><body>Not Found</body></html>')
        return done(args, 22, '', 'curl: (22) The requested URL returned error: 404')
    if ds not in LISTED.get(host, ()):
        open(out, 'w').write(f'Error {{\n    code=404;\n    message="Not Found: Currently unknown datasetID={ds}";\n}}\n')
        return done(args, 22, '', 'curl: (22) The requested URL returned error: 404')
    open(out, 'w').write(csv_for(ds, NEWEST[ds])); return done(args, 0)
subprocess.run = fake_run   # fetch.py, the main copy and goes.py all call subprocess.run

def fake_look(url, timeout):   # the server end of polite.newest (SFC_POLITE_HOLDS=1 only)
    host = urllib.parse.urlsplit(url).hostname; CALLS.append((SIDE[0], host, url, ['look']))
    if MODE.get(host): raise urllib.error.HTTPError(url, 503, 'busy', {}, None)
    ids = [i for i in LISTED[host] if i in urllib.parse.unquote(url)]
    return ('datasetID,maxTime\n,UTC\n' + ''.join(f'{i},{NEWEST[i]}\n' for i in ids)).encode()
REAL_NEWEST = polite.newest
polite.newest = lambda host, ids, getter=None, timeout=40: REAL_NEWEST(host, ids, getter=fake_look)
GOES_FETCH_DAYS = goes.fetch_days; goes.fetch_days = lambda **kw: {'skipped': 'test'}
NDBC_TABLE = ndbc.table
def fake_ndbc(cols, *a, **k):   # NDBC's own files (the buoy fallback): healthy, the same newest buoy time as ERDDAP
    CALLS.append((SIDE[0], 'www.ndbc.noaa.gov', 'ndbc.table', [str(k.get('limit'))])); return csv_for(BUOY, NEWEST[BUOY])
ndbc.table = fake_ndbc

def set_day(posted):   # every once-a-day product has posted its map for `posted` (a date)
    d = dt.datetime.combine(posted, dt.time())
    for ds, h in ((L3S, 12), (AQ, 12), (MUR, 9), (S3A, 18), (S3B, 18), (N20, 18), (N21, 18)):
        NEWEST[ds] = (d + dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%M:%SZ')

NAMES = list(fetch.EXPECT)
class Side:
    def __init__(self, name, mod, holds=False):
        self.name, self.mod, self.holds = name, mod, holds
        self.work = os.path.join(TMP, name); os.makedirs(self.work, exist_ok=True)
    def build(self, at):
        """One run of this side's fetch.py at `at` (a new process each run: the run's skip file, info-page answers and the
        request log start empty). Returns (report, newest time of each feed's file, calls, exit code, printed text)."""
        m = self.mod; m.DEAD_FILE = os.path.join(self.work, 'dead.txt'); polite.LOG = os.path.join(self.work, 'req.log')
        for f in (m.DEAD_FILE, polite.LOG):
            if os.path.exists(f): os.remove(f)
        m.NOW = at; m._known.clear(); SIDE[0] = self.name; n0 = len(CALLS); CI_N.clear(); out = io.StringIO(); code = None; cwd = os.getcwd()
        if self.holds: os.environ['SFC_POLITE_HOLDS'] = '1'
        os.chdir(self.work)
        try:
            with contextlib.redirect_stdout(out):
                sys.argv = ['fetch.py']
                try: m.main()
                except SystemExit as e: code = e.code
                if m is not fetch_main: polite.end()
            self.dead = set(open(m.DEAD_FILE).read().split()) if os.path.exists(m.DEAD_FILE) else set()
            report = json.load(open('fetch_report.json'))
            have = {}   # each feed's copy: (its newest time, its rows): newer, or the same day re-posted with more passes, is more
            for n in NAMES:
                ok, info = m.check(n, f'in/{n}.csv') if os.path.exists(f'in/{n}.csv') else (False, None)
                have[n] = (info['last'], info['rows']) if ok else ('', 0)
        finally:
            os.chdir(cwd); os.environ.pop('SFC_POLITE_HOLDS', None)
        return report, have, CALLS[n0:], code, out.getvalue()
per_host = lambda calls: Counter(h for _, h, _, _ in calls)
data_urls = lambda calls: [u for _, h, u, a in calls if a[0] == 'curl' and '-w' not in a]
info_urls = lambda calls: [u for _, h, u, a in calls if a[0] == 'curl' and '-w' in a]

# ---- 1. THE TARGET: main's fetch.py and this branch's against the same fake servers, the 37 real builds of Dec 9, 2026 (the
# busiest day in the Actions history, reruns minutes apart included), with: a healthy server (upwell), coastwatch.noaa.gov
# answering 404 for one dataset (Sentinel-3B, data and info page, until 16:10; its info page also slow 09:00-12:00),
# coastwatch.pfeg answering 503 for an hour (06:00-07:00), coastwatch.noaa.gov stalling (03:20-04:00) and refusing one build
# (13:58), and both buoy servers down at once (20:30-21:00: the NDBC fallback). Each daily map posts once (13:00-21:00) and is
# re-posted hourly with one more pass; the buoys report every 10 minutes.
RUNS = json.load(open(os.path.join(FIX, 'actions-runs-daily-2026-12-05to13.json')))
P_ = lambda x: dt.datetime.fromisoformat(x.replace('Z', '+00:00'))
ran = lambda r: r['build'] in ('success', 'failure') and r['bstart']
DAY = sorted(P_(r['bstart']) for r in RUNS if ran(r) and r['bstart'].startswith('2026-12-09'))
check('the real day has its 37 builds', len(DAY) == 37, len(DAY))
POSTS = {L3S: 14, AQ: 15, MUR: 13, S3A: 20, S3B: 20, N20: 21, N21: 21}   # the hour each daily map's new day appears
def servers_at(t, outage=True):
    """The fake servers at time t. Each daily map's newest day is re-posted every hour after it first appears, one more row each
    time (NOAA adding passes under the same date), so a copy kept one build too long is seen as older (fewer rows)."""
    MODE.clear(); GONE.clear(); INFO_SLOW.clear(); INFO_404.clear(); EXTRA_ROWS.clear()
    for ds, h in POSTS.items():
        NEWEST[ds] = (dt.datetime.combine(t.date() - dt.timedelta(days=1 if t.hour >= h else 2), dt.time())
                      + dt.timedelta(hours={L3S: 12, AQ: 12, MUR: 9}.get(ds, 18))).strftime('%Y-%m-%dT%H:%M:%SZ')
        EXTRA_ROWS[ds] = int((t - dt.datetime.combine(t.date() - dt.timedelta(days=0 if t.hour >= h else 1), dt.time(h), dt.timezone.utc)).total_seconds() // 3600)
    NEWEST[BUOY] = (t - dt.timedelta(minutes=t.minute % 10 + 10)).strftime('%Y-%m-%dT%H:%M:%SZ')
    if not outage: return
    hm = t.hour + t.minute / 60
    if hm < 16 + 10 / 60: GONE.add(S3B)
    if 9 <= hm < 12: INFO_SLOW.add(S3B)
    if 6 <= hm < 7: MODE[PFEG] = '503'
    if 3 + 20 / 60 <= hm < 4: MODE[CW] = 'stall'
    if 20.5 <= hm < 21: MODE[PFEG] = '503'; MODE[UPWELL] = 'stall'
    if 13.9 <= hm < 14.1: MODE[CW] = '503'   # one build refused (13:58): the next build must ask it again, as main does
main_side, ours = Side('main', fetch_main), Side('branch', fetch)
warm = DAY[0] - dt.timedelta(hours=2)
for sd in (main_side, ours): servers_at(warm, outage=False); sd.build(warm)   # both start from the same healthy build's copies
newer = []
b_dead = []
older, req_bad, more, ua_bad, count_bad, rows, extra_info, quiet = [], [], [], [], [], [], [], []
host = lambda u: urllib.parse.urlsplit(u).hostname
EVER_GONE = {S3B}
B_ROUTE = lambda u: urllib.parse.urlsplit(u).hostname == PFEG and ds_of(u) in LISTED[CW]   # main's pfeg addresses for cw's datasets
for at in DAY:
    servers_at(at); rm, hm_, cm, codem, _ = main_side.build(at)
    servers_at(at); rb, hb, cb, codeb, logb = ours.build(at)
    for n in NAMES:   # every feed at least as new as main's
        if hb[n] < hm_[n]: older.append((at.strftime('%H:%M'), n, hb[n], hm_[n]))
        elif hb[n] > hm_[n]: newer.append((at.strftime('%H:%M'), n))
    if codem == 0 and codeb != 0: older.append((at.strftime('%H:%M'), 'core', codeb, codem))
    if rm.get('chl_ok') and not rb.get('chl_ok'): older.append((at.strftime('%H:%M'), 'chl', rb.get('chl_ok'), rm.get('chl_ok')))
    # requests: per host never more than main; every request main made and this branch didn't is B (a pfeg address for a
    # coastwatch.noaa.gov dataset) or C (a data address of a dataset whose info page answered 404); every request this branch
    # made and main didn't is an info page (C) or an address of a host main had already skipped after a B request failed there
    # (a host main marked dead after a failed B request, a pfeg address for coastwatch.noaa.gov's ACSPO, which pfeg passes
    # through: main then skipped it for MUR, Aqua and the buoys; this branch asks it as usual: B's consequence (c), README)
    main_b_failed = {h for h in main_side.dead - ours.dead if any(B_ROUTE(u) and host(u) == h for u in data_urls(cm))}
    if main_b_failed: b_dead.append(at.strftime('%H:%M'))
    pb, pm = per_host(cb), per_host(cm); pb_data = pb - Counter(host(u) for u in info_urls(cb))
    if any(pb_data[h] > pm[h] for h in pb_data if h not in main_b_failed): more.append((at.strftime('%H:%M'), dict(pb), dict(pm)))
    if any(pb[h] > pm[h] for h in pb if h not in main_b_failed): extra_info.append(at.strftime('%H:%M'))
    gone_now = {ds_of(u) for u in info_urls(cb)} & GONE
    only_main = set(data_urls(cm)) - set(data_urls(cb)); only_ours = set(data_urls(cb)) - set(data_urls(cm))
    bad_m = [u for u in only_main if not B_ROUTE(u) and not (ds_of(u) in gone_now)
             and not (main_b_failed and host(u) == UPWELL and any(ds_of(v) == ds_of(u) and host(v) in main_b_failed for v in data_urls(cb)))]
    bad_o = [u for u in only_ours if urllib.parse.urlsplit(u).hostname not in main_b_failed]
    bad_o += [u for u in set(info_urls(cb)) - set(info_urls(cm)) if ds_of(u) not in EVER_GONE]
    if bad_m or bad_o: req_bad.append((at.strftime('%H:%M'), bad_m[:2], bad_o[:2]))
    ua_bad += [u for _, _, u, a in cb if a[0] == 'curl' and a[a.index('-A') + 1] != polite.UA]
    if polite.summary()[1] != Counter({h: c for h, c in (pb + CI_N).items() if h != 'www.ndbc.noaa.gov'}): count_bad.append((at.strftime('%H:%M'), dict(polite.summary()[1]), dict(pb)))
    if 'NOAA requests this build: ' not in logb: count_bad.append((at.strftime('%H:%M'), 'no build line'))
    rows.append((at, pm, pb))
    if not MODE and not GONE and not INFO_SLOW: quiet.append((at.strftime('%H:%M'), data_urls(cm) == data_urls(cb)))
check('1a. every one of the 37 builds ends with every feed at least as new as main\'s (core and chlorophyll too)', not older, older[:6])
print(f'     ... this branch newer than main in {len(newer)} feed-builds:', sorted({n for _, n in newer}))
check('1b. no build asks any host more data addresses than main did (info pages are C: next check), except a host main skipped '
      'after a failed B request (B\'s consequence (c))', not more, more[:3])
check('1b1. ... and that happens on this day: coastwatch.noaa.gov stalling or refusing marks pfeg dead on main, not here', b_dead == ['03:23', '03:32', '03:42', '03:52', '13:58'], b_dead)
check('1b2. ... with its info pages, more than main only on the build the gone dataset came back (C: one info page)',
      extra_info == [next(r[0] for r in rows if r[0].hour + r[0].minute / 60 >= 16 + 10 / 60).strftime('%H:%M')], extra_info)
check('1c. every request difference is B (route) or C (info page) or follows from them', not req_bad, req_bad[:3])
check('1d. A: every curl request this branch made carries polite.UA', not ua_bad and 'support@saltwaterdashboard.com' in polite.UA, ua_bad[:2])
check('1e. D: the build\'s count per host equals the requests made, and the build prints its line', not count_bad, count_bad[:3])
tot_m = sum((r[1] for r in rows), Counter()); tot_b = sum((r[2] for r in rows), Counter())
print('     the day, main:', dict(sorted(tot_m.items())), '\n     the day, this branch:', dict(sorted(tot_b.items())))
check('1f. every build with all servers healthy asks exactly main\'s addresses, in main\'s order', quiet and all(q for _, q in quiet), quiet)
check('1g. the in/ folder holds the same files on both sides (no state of this branch\'s own)',
      sorted(os.listdir(os.path.join(main_side.work, 'in'))) == sorted(f for f in os.listdir(os.path.join(ours.work, 'in')) if '_CI.' not in f and '_CI' not in f.split('.')[0][-3:]),
      (sorted(os.listdir(os.path.join(main_side.work, 'in'))), sorted(os.listdir(os.path.join(ours.work, 'in')))))
check('1h. no listing ("anything new?") request is made with the default settings', not any(a == ['look'] for _, _, _, a in CALLS))
check('1i. the NDBC fallback ran on both sides in the buoy outage, this branch with a limit', any(u == 'ndbc.table' and s == 'branch' and a[0] != 'None' for s, _, u, a in CALLS)
      and any(u == 'ndbc.table' and s == 'main' for s, _, u, a in CALLS))

# ---- 2. C in detail: a dataset NOAA said it does not recognize
def one(side, at, **faults):
    servers_at(at, outage=False); GONE.update(faults.get('gone', ())); INFO_SLOW.update(faults.get('slow', ())); MODE.update(faults.get('mode', {}))
    return side.build(at)
c_side = Side('c', fetch); t2 = dt.datetime(2026, 12, 20, 1, 0, tzinfo=dt.timezone.utc)
one(c_side, t2)
r1, h1, c1, _, _ = one(c_side, t2 + dt.timedelta(hours=1), gone={S3B})
r2, h2, c2, _, _ = one(c_side, t2 + dt.timedelta(hours=2), gone={S3B})
s3b = lambda calls: [u for u in data_urls(calls) + info_urls(calls) if S3B in u]
check('2a. the build that finds the dataset gone asks its address forms (as main) and keeps its last good copy',
      len(s3b(c1)) >= 5 and r1['m_S3B'].get('stale') and r1['m_S3B'].get('unknown'), (len(s3b(c1)), r1['m_S3B']))
first_of = lambda name: next(fetch.grid_urls(*next(g for g in fetch.GRID if g[0] == name)[1:]))
check('2b. every build after: ONE info page for the dataset (both feeds that use it) and only the FIRST data address of each feed; the copy stands',
      len([u for u in info_urls(c2) if S3B in u]) == 1 and [u for u in data_urls(c2) if S3B in u] == [first_of('m_S3B'), first_of('olci_S3B')]
      and r2['m_S3B'].get('stale') and r2['olci_S3B'].get('stale') and r2['m_S3B'].get('unknown'), s3b(c2))
r3, h3, c3, _, _ = one(c_side, t2 + dt.timedelta(hours=3), gone={S3B}, slow={S3B})
check('2c. its info page slow or erroring: the data addresses are asked anyway', len([u for u in data_urls(c3) if S3B in u]) >= 4, s3b(c3))
r4, h4, c4, _, _ = one(c_side, t2 + dt.timedelta(hours=4), gone={S3B}, mode={CW: 'stall'})
check('2d. its server already skipped this run (a stall earlier): no info page is asked (third review, item 3)',
      not info_urls(c4) and r4['m_S3B'].get('stale'), info_urls(c4))
r45, h45, c45, _, _ = one(c_side, t2 + dt.timedelta(hours=4, minutes=30), gone={S3B})
INFO_404.add(S3B); servers_at(t2 + dt.timedelta(hours=4, minutes=40), outage=False); INFO_404.add(S3B)
r46, h46, c46, _, _ = c_side.build(t2 + dt.timedelta(hours=4, minutes=40))
check('2f. the info page still answering 404 while the data is back (NOAA\'s server inconsistent): the data is downloaded that build',
      r46['m_S3B']['ok'] and not r46['m_S3B'].get('stale') and h46['m_S3B'][0] == NEWEST[S3B] and r46['olci_S3B']['ok'], (r46['m_S3B'], s3b(c46)))
r5, h5, c5, _, _ = one(c_side, t2 + dt.timedelta(hours=5))
check('2e. the build the info page knows it again, its data is downloaded in that same build',
      r5['m_S3B']['ok'] and not r5['m_S3B'].get('stale') and h5['m_S3B'][0] == NEWEST[S3B], (r5['m_S3B'], h5['m_S3B']))

# ---- 3. B: the routes, and the servers' real answers. allDatasets answers recorded Dec 13, 2026 at 08:12Z, one per host.
host = lambda u: urllib.parse.urlsplit(u).hostname
REAL = {h: open(os.path.join(FIX, f'alldatasets-{h}-2026-12-13T0812Z.csv'), 'rb').read() for h in (CW, PFEG, UPWELL)}
REAL_LISTED = {h: {l.split(',')[0] for l in b.decode().splitlines()[2:]} for h, b in REAL.items()}
ROUTES = {(g[0], g[1], tuple(host(fetch.SRV[s]) for s in g[2])) for g in fetch.GRID} | {('m_buoy', BUOY, (PFEG, UPWELL))}
check('3a. coastwatch.noaa.gov\'s datasets are asked there only; the others on coastwatch.pfeg then upwell',
      all(hs == ((CW,) if ds in LISTED[CW] else (PFEG, UPWELL)) for _, ds, hs in ROUTES), sorted(ROUTES))
import currents, now as _now, forecast_currents as fc, wind
ASK = {(h, ds, 'fetch.py') for _, ds, hs in ROUTES for h in hs}
ASK |= {(host(sv), g[1], 'currents.py') for sv in currents.SERVERS for g in currents.GRIDS}
ASK |= {(host(sv), re.search(r'/tabledap/(\w+)\.', _now.QUERY).group(1), 'now.py') for sv in _now.SERVERS}
ASK |= {(goes.HOST, 'goes_west', 'goes.py')}
src = open(os.path.join(ROOT, 'pipeline', 'forecast_currents.py')).read()
ASK |= {(h, ds, 'forecast_currents.py') for h in re.findall(r'https://([a-z.]+)/erddap', src.split('SERVERS =')[1].split('\n')[0]) for ds in set(re.findall(r'"(ucsdHfr\w+)"', src))}
src = open(os.path.join(ROOT, 'pipeline', 'baja.py')).read()
ERD = dict(re.findall(r'"(\w+)": "https://([a-z.]+)/erddap"', src))
ASK |= {(ERD[k], ds, 'baja.py') for ds, srv in re.findall(r'\("[^"]+", "(\w+)", "\w+", \d, \(([^)]*)\)\)', src) for k in re.findall(r'"(\w+)"', srv)}
# Known gaps in the 08:12Z listing, each with what happened in the real build 12 minutes later (08:24Z). Checked to still be gaps.
KNOWN_UNLISTED = {(CW, ds): 'gone at 08:24Z: 404, info page 404; the last good copy stands (72 h), one info page a build after'
                  for ds in (L3S, S3A, S3B)}
KNOWN_UNLISTED.update({(CW, ds): 'sector CI, added Dec 15, 2026; not in the Dec 13 recording' for ds in (CIA, CIB)})
KNOWN_UNLISTED.update({(CW, ds): 'not listed at 08:12Z, yet answered 200 at 08:24Z' for ds in (N20, N21)})
KNOWN_UNLISTED[(PFEG, 'ucsdHfrW2')] = 'not listed at 08:12Z, yet served at 08:30Z; upwell lists it as the spare'
bad = sorted((h, ds, who) for h, ds, who in ASK if ds not in REAL_LISTED[h] and (h, ds) not in KNOWN_UNLISTED)
check(f'3b. every one of the {len(ASK)} (host, dataset, script) requests is listed by that host, or is a known gap', not bad, bad)
check('3c. ... and every known gap is still a gap in the recording', all(ds not in REAL_LISTED[h] for h, ds in KNOWN_UNLISTED))
check('3d. coastwatch.pfeg\'s listing shows ACSPO L3S with an old newest day (its data requests pass through to coastwatch.noaa.gov)',
      b'noaacwLEOACSPOSSTL3SnrtCDaily,2026-12-05' in REAL[PFEG])
# ERDDAP's page to users: "Don't make multiple simultaneous requests". One ERDDAP request at a time across the whole build: one
# daily.yml run at a time, its steps and scripts one after another, and no script that names an ERDDAP host runs a pool or a
# background process. (fetch.py's NDBC fallback pool asks www.ndbc.noaa.gov's files, not ERDDAP.)
yml_ = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
erd_scripts = sorted(f for f in os.listdir(os.path.join(ROOT, 'pipeline')) if f.endswith('.py') and f not in ('polite.py', 'ndbc.py')
                     and re.search(r'https://(coastwatch\.noaa\.gov|coastwatch\.pfeg\.noaa\.gov|upwell\.pfeg\.noaa\.gov)', open(os.path.join(ROOT, 'pipeline', f)).read()))
pools = [f for f in erd_scripts if re.search(r'ThreadPoolExecutor|ProcessPool|multiprocessing|threading\.Thread|subprocess\.Popen', open(os.path.join(ROOT, 'pipeline', f)).read())]
# baja.py's timed() runs one part in a daemon thread and gives up on it after its budget; the thread can still be waiting on
# ERDDAP (MUR, its first part) while the second part runs, but that part asks HYCOM (ncss.hycom.org), not ERDDAP, and the thread
# ends with baja.py, before the next step.
bsrc = open(os.path.join(ROOT, 'pipeline', 'baja.py')).read()
baja_ok = (bsrc.count('threading.Thread') == 1 and 'def timed(' in bsrc and bsrc.count('ERD[') == 1
           and bsrc.index('ERD[') < bsrc.index('def currents_part') and 'ERD[' not in bsrc[bsrc.index('def currents_part'):])
check(f'3f. no script that asks ERDDAP ({", ".join(erd_scripts)}) runs ERDDAP requests side by side', erd_scripts and pools == ['baja.py'] and baja_ok, pools)
check('3g. daily.yml: one run at a time (concurrency group, never cancelled midway), and no step sends a script to the background',
      re.search(r'\nconcurrency:\n  group: pages\n  cancel-in-progress: false\n', yml_) and not re.search(r'python3 [^\n]*[^&]&\s*$', yml_, re.M)
      and set(re.findall(r'^    needs: \[(.+)\]', yml_, re.M)) == {'fresh, part', 'fresh, build, gate'})
# The test gate's jobs run beside the build (Dec 25, 2026), so more than one job at a time is fine as long as the build job alone runs the data scripts.
jobs_, job_ = {}, None
for x in yml_[yml_.index('\njobs:\n') + 7:].splitlines():   # any name YAML allows for a job, not only a plain word
    m = re.match(r'  ([^\s#][^:]*):', x)
    if m: job_ = m[1]
    jobs_[job_] = jobs_.get(job_, '') + x + '\n'
code_ = {n: re.sub(r'(^|\s)#.*', '', j) for n, j in jobs_.items()}
scripts_ = [f for f in os.listdir(os.path.join(ROOT, 'pipeline')) if f.endswith('.py')]
asks = {n for n, j in code_.items() if 'pipeline' in j or any(re.search(rf'(?<![\w/]){re.escape(f)}\b', j) for f in scripts_) or re.search(r'https?://(?!\$\{owner\}\.github\.io/)|\bcurl\b(?! -sf -m 30 "https://\$\{owner\})|\bwget\b', j)}
check('3h. daily.yml: only the build job runs the data scripts or names a data server, so the jobs beside it ask nobody for data',
      set(jobs_) == {'fresh', 'part', 'gate', 'build', 'deploy'} and asks == {'build'}, (sorted(jobs_), sorted(asks)))
readme = open(os.path.join(ROOT, 'README.md')).read(); contract = readme.split('## NOAA requests: the contract')[1].split('\n## ')[0]
flat = ' '.join(contract.split())
missing = [(h, ds) for h, ds, _ in ASK if f'{h} `{ds}`' not in flat]
check('3e. the README\'s route table names every (host, dataset) any script asks', not missing, missing)

# ---- 4. A and D for every script: the user agent and the count
noaa_scripts = sorted(f for f in os.listdir(os.path.join(ROOT, 'pipeline')) if f.endswith('.py') and f != 'polite.py'
                      and re.search(r'https://[a-z0-9.-]*(noaa\.gov|weather\.gov|nasa\.gov)', open(os.path.join(ROOT, 'pipeline', f)).read()))
no_ua = [f for f in noaa_scripts if 'polite.install()' not in open(os.path.join(ROOT, 'pipeline', f)).read() and f not in ('fetch.py', 'goes.py')]
check(f'4a. every one of the {len(noaa_scripts)} pipeline scripts that names a NOAA, NWS or NASA address installs polite', not no_ua, no_ua)
wf = ''.join(open(os.path.join(ROOT, '.github', 'workflows', f)).read() for f in os.listdir(os.path.join(ROOT, '.github', 'workflows')))
wf_tools = sorted(set(re.findall(r'python3 (tools/\w+\.py)', wf)))
noaa_tools = [t for t in wf_tools if re.search(r'https://[a-z0-9.-]*(noaa\.gov|weather\.gov|nasa\.gov)', open(os.path.join(ROOT, t)).read())]
check(f'4a2. every tools/ script a workflow runs that names a NOAA, NWS or NASA address installs polite ({", ".join(noaa_tools)})',
      noaa_tools and all('polite.install()' in open(os.path.join(ROOT, t)).read() for t in noaa_tools), noaa_tools)
prog = f"""
import sys, time, json, urllib.request
sys.path.insert(0, {os.path.join(ROOT, 'tools')!r}); seen = []
def fake(req, data=None, timeout=None, *a, **k): seen.append([req.get_header('User-agent'), timeout]); raise OSError('test: no network')
urllib.request.urlopen = fake; time.sleep = lambda s: None; sys.argv = ['spot_tops.py']
import spot_tops
try: spot_tops.grid(32.0, -118.0, 32.01, -117.99)
except Exception: pass
print(json.dumps(seen))
"""
pr = subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, timeout=60, env=dict(os.environ, SFC_REQ_LOG=os.path.join(TMP, 'spot.log')))
try: sp_seen = json.loads(pr.stdout.strip().splitlines()[-1])
except Exception: sp_seen = [pr.stdout[-300:], pr.stderr[-500:]]
check('4a3. tools/spot_tops.py, run by itself: NOAA\'s depth survey is asked with polite.UA and its own 120 s timeout',
      sp_seen and all(x == [polite.UA, 120] for x in sp_seen), sp_seen)
fsrc = open(os.path.join(ROOT, 'pipeline', 'fetch.py')).read()
check('4b. fetch.py: every curl call sends UA and is counted (the info page, the data, and the one retry after a 403: F, Dec 15)', fsrc.count('["curl"') == fsrc.count('["curl", "-A", UA') == 3 and fsrc.count('polite.note(') == 3)
class Resp:
    def __init__(self, body=b'ok'): self.body = body; self.status = 200; self.headers = {}
    def read(self, n=-1): b, self.body = self.body, b''; return b
    def close(self): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False
seen, active, top = [], [0], [0]; lock = threading.Lock()
def net(req, data=None, timeout=None, *a, **k):   # the network under polite.install(): records the user agent and how many at once
    seen.append((req.full_url if hasattr(req, 'full_url') else req, req.get_header('User-agent') if hasattr(req, 'get_header') else None, timeout))
    with lock: active[0] += 1; top[0] = max(top[0], active[0])
    time.sleep(0.05)
    with lock: active[0] -= 1
    if 'fail' in str(req.full_url if hasattr(req, 'full_url') else req): raise urllib.error.HTTPError(req.full_url, 503, 'busy', {}, None)
    r = Resp(); handed.append(r); return r
handed, got_back = [], []
keep_urlopen, keep_orig = urllib.request.urlopen, polite._orig_urlopen
polite._orig_urlopen = None; urllib.request.urlopen = net; polite.install()
open(polite.LOG, 'w').close()
try:
    r0 = urllib.request.urlopen(urllib.request.Request('https://www.ndbc.noaa.gov/x', headers={'User-Agent': 'old'}), timeout=7); got_back.append(r0); r0.read()
    urllib.request.urlopen('https://kylenelson-git.github.io/socal-fish-charts/data/now.json', timeout=8)
    try: urllib.request.urlopen('https://coastwatch.pfeg.noaa.gov/fail', timeout=9)
    except urllib.error.HTTPError: pass
    top[0] = 0
    with ThreadPoolExecutor(4) as ex: list(ex.map(lambda k: urllib.request.urlopen(f'https://{polite.NDFD}/x?{k}', timeout=120).read(), range(8)))
    with ThreadPoolExecutor(6) as ex: list(ex.map(lambda k: urllib.request.urlopen(f'https://{PFEG}/y?{k}', timeout=40).read(), range(6)))
finally: urllib.request.urlopen, polite._orig_urlopen = keep_urlopen, keep_orig
check('4c. install(): a NOAA request gets polite.UA (replacing the script\'s own) and keeps its timeout', seen[0][1] == polite.UA and seen[0][2] == 7, seen[0])
check('4d. ... another site keeps the script\'s own request untouched', seen[1][1] is None and seen[1][0].startswith('https://kylenelson'), seen[1])
check('4e. ... nothing waits or takes turns: 6 at once to an ERDDAP host from a pool of 6, as on main', top[0] == 6, top[0])
lg = polite.read_log()
noaa_net = [x for x in seen if 'noaa.gov' in str(x[0]) or 'weather.gov' in str(x[0])]
check('4f2. ... one network call per logged request (no retry of its own), failures included', len(noaa_net) == len(lg) == 16, (len(noaa_net), len(lg)))
check('4f3. ... the answer object handed back is the network\'s own (not read into memory and copied)', got_back[0] is handed[0], (got_back, handed[:1]))
# the caller's timeout reaches the socket: real urllib under the wrapper, only socket.create_connection faked (no network)
import socket as _socket
sock_t = []
def no_connect(address, timeout=None, *a, **k): sock_t.append(timeout); raise ConnectionRefusedError('test: no network')
keep_cc = _socket.create_connection; _socket.create_connection = no_connect
keep_env = {k: os.environ.pop(k) for k in list(os.environ) if k.lower() in ('https_proxy', 'http_proxy', 'all_proxy', 'no_proxy')}
open(polite.LOG, 'w').close()
try:
    for url_, t_ in (('https://digital.weather.gov/xml/x', 120), ('https://gis.ngdc.noaa.gov/x', 300)):
        try: urllib.request.urlopen(url_, timeout=t_)
        except Exception: pass
finally: _socket.create_connection = keep_cc; os.environ.update(keep_env)
check('4f4. ... the caller\'s timeout reaches the socket unchanged: wind.py\'s 120 s and make_base.py\'s 300 s', sock_t == [120, 300]
      and [r[:2] for r in polite.read_log()] == [['digital.weather.gov', 'fail'], ['gis.ngdc.noaa.gov', 'fail']], (sock_t, polite.read_log()))
# now.py: with ERDDAP failing, its NDBC fallback gets the limit it should (420 s less 5 s, less the time since now.py started)
keep_dl, keep_tab = _now.download, ndbc.table; lim = []
_now.download = lambda: (_ for _ in ()).throw(RuntimeError('ERDDAP refused (test)'))
def cap(*a, **k): lim.append((k.get('limit'), time.monotonic())); raise RuntimeError('stop here (test)')
ndbc.table = cap; keep_repo = os.environ.pop('GITHUB_REPOSITORY', None); sys.argv = ['now.py']
try:
    with contextlib.redirect_stdout(io.StringIO()):
        try: _now.main()
        except SystemExit: pass
finally:
    _now.download, ndbc.table = keep_dl, keep_tab
    if keep_repo: os.environ['GITHUB_REPOSITORY'] = keep_repo
want_lim = lim and _now.LIMIT_S - _now.NDBC_MARGIN_S - (lim[0][1] - _now.T_START)
check('4m. now.py: ERDDAP failing, the NDBC fallback gets the time to its hard limit less the margin', lim and abs(lim[0][0] - want_lim) < 1.0
      and lim[0][0] > 60, (lim, want_lim))
check('4f. ... every NOAA request is counted, failures too, and nothing else', Counter((r[0], r[1]) for r in lg) == Counter({('www.ndbc.noaa.gov', 'ok'): 1,
      (PFEG, 'fail'): 1, (polite.NDFD, 'ok'): 8, (PFEG, 'ok'): 6}), Counter((r[0], r[1]) for r in lg))
seen_g = []
def fake_goes_run(args, **kw): seen_g.append(args); open(args[args.index('-o') + 1], 'wb').write(b'x'); return done(args, 0)
keep_run, keep_valid = goes.subprocess.run, goes.valid
goes.subprocess.run = fake_goes_run; goes.valid = lambda p: (True, 24); open(polite.LOG, 'w').close()
try: goes.download(goes.url('2026-12-12'), os.path.join(TMP, 'g.nc'), 30)
finally: goes.subprocess.run, goes.valid = keep_run, keep_valid
check('4g. goes.py: its curl sends polite.UA and is counted', seen_g and seen_g[0][seen_g[0].index('-A') + 1] == polite.UA
      and [r[:2] for r in polite.read_log()] == [[PFEG, 'ok']], (seen_g[:1], polite.read_log()))
import pace
opened = []
keep_open = urllib.request.OpenerDirector.open
urllib.request.OpenerDirector.open = lambda self, req, data=None, timeout=None: (opened.append(req.get_header('User-agent')), Resp())[1]
open(polite.LOG, 'w').close()
try: pace.default_http()(urllib.request.Request(pace.CMR, headers={'User-Agent': pace.UA}), 30)
finally: urllib.request.OpenerDirector.open = keep_open
check('4h. pace.py: NASA gets polite.UA through its own opener, counted', opened == [polite.UA] and [r[:2] for r in polite.read_log()] == [['cmr.earthdata.nasa.gov', 'ok']],
      (opened, polite.read_log()))
open(polite.LOG, 'w').close(); polite.note(PFEG, True); polite.note(PFEG, False, 'HTTP Error 503')
check('4i. the log names the script, and the build line counts by script and host', polite.summary()[3] == {os.path.basename(sys.argv[0]): Counter({PFEG: 2})}
      and 'by script: ' + os.path.basename(sys.argv[0]) in polite.summary()[0], polite.summary())
open(polite.LOG, 'w').close()
for k in range(polite.BUDGET_BUILD[CW] + 1): polite.note(CW, True)
out = io.StringIO()
with contextlib.redirect_stdout(out): polite.end()
check('4j. end() prints a ::warning:: when a host goes over its per-build budget', '::warning::' in out.getvalue() and CW in out.getvalue(), out.getvalue())
open(polite.LOG, 'w').close(); polite.note(CW, True); out = io.StringIO()
with contextlib.redirect_stdout(out): polite.end()
check('4k. ... and none within it', '::warning::' not in out.getvalue(), out.getvalue())
psrc = open(os.path.join(ROOT, 'pipeline', 'polite.py')).read()
import ast
users = {f.name for f in ast.walk(ast.parse(psrc)) if isinstance(f, ast.FunctionDef) and any(isinstance(x, ast.Name) and x.id == 'BUDGET_BUILD' for x in ast.walk(f))}
users |= {f for f in noaa_scripts if 'BUDGET_BUILD' in open(os.path.join(ROOT, 'pipeline', f)).read()}
check('4l. a budget never skips anything: BUDGET_BUILD is read in polite.end() only, and polite.py writes no file but the log',
      users == {'end'} and 'json.dump' not in psrc and 'os.replace' not in psrc, users)

# ---- 5. E: the NDBC fallback. Main's pace (6 at a time, 90 s a file) and an overall limit that ends just before the script's own
# hard limit. Runs real threads and real sleeps (the test gate fakes the clock: no timed waits are used).
def ndbc_run(delay, n=36, limit=None, stuck=()):
    keep = ndbc._get; calls = []; act = [0, 0]; lk = threading.Lock()
    st = ''.join(f'<station id="46{k:03d}" lat="33.0" lon="-118.0" name="B{k}" type="buoy"/>' for k in range(n))
    def fake_get(url, timeout=90):
        calls.append(timeout)
        if url.endswith('activestations.xml'): return f'<stations>{st}</stations>'
        with lk: act[0] += 1; act[1] = max(act[1], act[0])
        try:
            d = 1e9 if any(s in url for s in stuck) else delay
            time.sleep(min(d, timeout))
            if d > timeout: raise TimeoutError('timed out')
        finally:
            with lk: act[0] -= 1
        return '#YY MM DD hh mm WTMP\n#yr mo dy hr mn degC\n' + dt.datetime.now(dt.timezone.utc).strftime('%Y %m %d %H %M') + ' 15.0\n'
    ndbc._get = fake_get; t0 = time.monotonic()
    try:
        with contextlib.redirect_stdout(io.StringIO()): out = NDBC_TABLE(['station', 'time', 'WTMP'], -121, -115, 30, 35, 1, limit=limit)
    finally: ndbc._get = keep
    return out.count('\n') - 2, time.monotonic() - t0, calls, act[1]
r_main, _, calls_main, lanes_main = ndbc_run(0.02)
r_lim, took, calls_lim, lanes_lim = ndbc_run(0.02, limit=600)
check('5a. a normal day: all 36 stations, 6 at a time, 90 s a file, with or without the limit (main\'s pace)',
      r_main == r_lim == 36 and lanes_main == lanes_lim == 6 and set(calls_main) == set(calls_lim) == {90}, (r_main, r_lim, lanes_main, lanes_lim, set(calls_lim)))
r_slow, took_slow, _, _ = ndbc_run(0.25, limit=3)
check('5b. slow files that all finish before the limit: every station, as main', r_slow == 36 and took_slow < 3, (r_slow, took_slow))
r_st, took_st, _, _ = ndbc_run(0.02, limit=1.0, stuck=('46001', '46002'))
check('5c. two files stuck: it returns at its limit with the other 34 (measured under the gate\'s faked clock too)', r_st == 34 and took_st < 1.6, (r_st, took_st))
prog = f"""
import sys, time; sys.path.insert(0, {os.path.join(ROOT, 'pipeline')!r})
import ndbc
ndbc._get = lambda url, timeout=90: ('<stations><station id="46001" lat="33" lon="-118" name="x" type="buoy"/></stations>'
                                    if url.endswith('xml') else time.sleep(30))
t0 = time.monotonic(); ndbc.table(['station', 'time', 'WTMP'], -121, -115, 30, 35, 1, limit=0.5); print('returned', round(time.monotonic() - t0, 1))
"""
t0 = time.monotonic(); pr = subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, timeout=60); took_p = time.monotonic() - t0
check('5d. the limit is a real stop: a download still hanging at the limit does not keep the script alive (daemon threads)',
      'returned' in pr.stdout and took_p < 10, (pr.stdout[-200:], pr.stderr[-300:], took_p))
yml = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
check('5e. fetch.py\'s and now.py\'s limits are the workflow\'s', f'timeout {fetch.LIMIT_S} python3 fetch.py' in yml and f'timeout {_now.LIMIT_S} python3 now.py' in yml)
check('5f. fetch.py: the fallback ends NDBC_MARGIN_S (10 s) before the hard limit, never earlier; now.py: 2 s (the work after it, measured: '
      'fetch.py at most 2.8 s with every feed on its last good copy at real sizes, now.py 0.2 s)',
      all(abs(fetch.ndbc_limit(e) + e - (fetch.LIMIT_S - 10)) < 1e-9 for e in range(0, fetch.LIMIT_S - 10, 7)) and fetch.ndbc_limit(fetch.LIMIT_S) == 0
      and fetch.NDBC_MARGIN_S == 10 and _now.NDBC_MARGIN_S == 2)
check('5h. GOES after the fallback gets the smaller of its 150 s and what is left less GOES_END_S (10 s): never past the hard limit',
      [fetch.goes_budget(e) for e in (0, 700, 790, 850, 897, 900)] == [150, 150, 100, 40, 0, 0] and fetch.GOES_END_S == 10)
# the whole of fetch.main late in its 900 s, both buoy servers down: the limits it really passes
lim5 = {}
def tab5(*a, **k): lim5['ndbc'] = k.get('limit'); return csv_for(BUOY, NEWEST[BUOY])
def goes5(**k): lim5['goes'] = k.get('budget'); return {'skipped': 'test'}
keep5 = (ndbc.table, goes.fetch_days, fetch.T_START); ndbc.table, goes.fetch_days = tab5, goes5
try:
    s5 = Side('e5', fetch); at5 = dt.datetime(2026, 12, 28, 1, 0, tzinfo=dt.timezone.utc)
    fetch.T_START = time.monotonic() - 800; servers_at(at5, outage=False); MODE.update({PFEG: '503', UPWELL: '503'}); r5_ = s5.build(at5)
finally: ndbc.table, goes.fetch_days, fetch.T_START = keep5
check('5i. fetch.main 800 s in, both buoy servers down: the NDBC fallback gets about 90 s, GOES about 90 s (not 150), so the build ends inside 900 s',
      85 <= lim5.get('ndbc', 0) <= 90 and 85 <= lim5.get('goes', 0) <= 90, lim5)
nsrc = open(os.path.join(ROOT, 'pipeline', 'ndbc.py')).read()
check('5g. limit=None is main\'s code path (ThreadPoolExecutor(6)), and the limited path keeps WORKERS 6 and FILE_S 90',
      'with ThreadPoolExecutor(6) as ex:' in nsrc and ndbc.WORKERS == 6 and ndbc.FILE_S == 90)

# ---- 6. the option SFC_POLITE_HOLDS (off by default): with it on, a daily map is held while the listing shows nothing newer,
# and downloaded again after its refresh window (a re-post under the same time). Off: no listing request at all (section 1h).
check('6a. off by default: daily.yml sets "0", and the code reads anything but "1" as off', re.search(r'\n\s+SFC_POLITE_HOLDS: "0"', yml)
      and not polite.holds_on())
w_side = Side('holds-word', fetch); tw = dt.datetime(2026, 12, 21, 0, 30, tzinfo=dt.timezone.utc); outs = {}
for val in ('true', 'yes', '0', ''):
    os.environ['SFC_POLITE_HOLDS'] = val; servers_at(tw, outage=False)
    try: _, _, cw_, _, ow_ = w_side.build(tw)
    finally: os.environ.pop('SFC_POLITE_HOLDS', None)
    outs[val] = ('::warning::' in ow_ and 'SFC_POLITE_HOLDS' in ow_, any(a_ == ['look'] for _, _, _, a_ in cw_))
check('6a2. SFC_POLITE_HOLDS other than "1", "0" or empty ("true", "yes"): off, with a ::warning:: that it was ignored; "0" and empty: no warning',
      outs == {'true': (True, False), 'yes': (True, False), '0': (False, False), '': (False, False)}, outs)
import inspect
check('6a3. a listing request waits at most 40 s and never marks its host dead (polite.py has no skip file), as the README says',
      inspect.signature(REAL_NEWEST).parameters['timeout'].default == 40 and 'DEAD' not in open(os.path.join(ROOT, 'pipeline', 'polite.py')).read()
      and 'up to 40 s' in flat and 'up to 80 s' in flat)
h_side = Side('holds', fetch, holds=True); t6 = dt.datetime(2026, 12, 22, 0, 30, tzinfo=dt.timezone.utc)
servers_at(t6, outage=False); h_side.build(t6)
again, first_hold = {}, None
for k in range(1, 14):
    at = t6 + dt.timedelta(hours=k); servers_at(t6, outage=False); NEWEST[BUOY] = (at - dt.timedelta(minutes=10)).strftime('%Y-%m-%dT%H:%M:%SZ')
    rk, hk, ck, codek, _ = h_side.build(at)
    if k == 1: first_hold = (rk, ck)
    for n in polite.HOLD_REFRESH_MIN:
        if not rk[n].get('held') and n not in again: again[n] = k
want = {n: v[2] // 60 for n, v in polite.HOLD_REFRESH_MIN.items()}
check('6b. holds on, nothing new: each map comes again at its refresh window (sharp map 3 h, water color 6 h, MUR 12 h), not before',
      again == want, (again, want))
check('6c. ... a held build asks one listing per host (2) and the buoys, and every held copy stands, not stale',
      Counter(h for _, h, _, _ in first_hold[1]) == Counter({CW: 1, PFEG: 2}) and all(first_hold[0][n].get('held') and not first_hold[0][n].get('stale')
      for n in polite.HOLD_REFRESH_MIN), Counter(h for _, h, _, _ in first_hold[1]))
at = t6 + dt.timedelta(hours=14); servers_at(at, outage=False); set_day((at - dt.timedelta(hours=10)).date())
rk, hk, _, _, _ = h_side.build(at)
check('6d. ... a newly posted day is downloaded the next build (no delay)', all(hk[n][0] == NEWEST[polite.HOLD_REFRESH_MIN[n][0]] for n in polite.HOLD_REFRESH_MIN), hk)
at2 = at + dt.timedelta(hours=1); servers_at(at, outage=False); set_day((at - dt.timedelta(hours=10)).date()); MODE[CW] = '503'
rk, hk, ck, _, _ = h_side.build(at2)
check('6e. ... the listing refusing: nothing on that host is held (its feeds are asked as usual)', not any(rk[n].get('held') for n in ('m_l3s', 'm_S3A')), {n: rk[n] for n in ('m_l3s',)})
MODE.clear()

# ---- 7. the numbers: requests a day per host, main / this branch (default) / this branch with holds on. fetch.py COUNTED by
# replaying the 163 real build times of the 7 days to Dec 13 08:30Z through each side's code (healthy servers; and the Dec 13
# outage, 3 coastwatch.noaa.gov datasets gone, over the real builds of Dec 9). The other scripts DERIVED from their feed tables
# and matched exactly against tools/fixtures/noaa/build-requests-2026-12-13T0824Z.log: a local sandbox build of Dec 13 08:24Z
# made with an EARLIER version of this branch. Its fetch.py lines come from that removed version and are not used (7d2); their code is main's plus the user agent and the count, so the same
# number is ASSUMED on both sides.
END = dt.datetime(2026, 12, 13, 8, 30, tzinfo=dt.timezone.utc); DAYS = 7
starts = sorted(P_(r['bstart']) for r in RUNS if ran(r) and P_(r['bstart']) >= END - dt.timedelta(days=DAYS))
BPD = len(starts) / DAYS
check('7a. builds per day counted from the Actions history is what the README states (163 in 7 days, 23.3 a day)',
      len(starts) == 163 and f'{BPD:.1f} builds a day' in flat and f'({len(starts)} in the {DAYS} days' in flat, (len(starts), BPD))
CODES = {}
def replay(side, times, outage=False):
    tot = Counter(); shift = dt.timedelta(days=60); CODES[side.name] = []
    for st_ in times:
        at = st_ + shift; servers_at(at, outage=False)
        if outage: GONE.update({(CW, L3S), (CW, S3A), (CW, S3B)})   # as seen on Dec 13 (pfeg keeps its old ACSPO copy)
        r_ = side.build(at); tot += per_host(r_[2]); CODES[side.name].append((r_[3], r_[1]['m_l3s']))
    return tot
day_n = {}
for nm, sd in (('main', Side('n-main', fetch_main)), ('default', Side('n-default', fetch)), ('holds', Side('n-holds', fetch, holds=True))):
    day_n[nm] = {h: v / DAYS for h, v in replay(sd, starts).items()}
out_n = {nm: replay(sd, DAY, outage=True) for nm, sd in (('main', Side('o-main', fetch_main)), ('default', Side('o-default', fetch)))}
check('7c2. the outage day from an empty cache: main and this branch end every build the same (no sharp map: "core inputs missing")',
      CODES['o-main'] == CODES['o-default'] and all(c == 2 for c, _ in CODES['o-main']), (CODES['o-main'][:2], CODES['o-default'][:2]))
check('7b. healthy servers: this branch\'s fetch.py asks exactly what main\'s asks, every host', day_n['main'] == day_n['default'], (day_n['main'], day_n['default']))
check('7c. the Dec 13 outage day: this branch asks coastwatch.noaa.gov less than main (C), the rest the same',
      out_n['default'][CW] < out_n['main'][CW] and all(out_n['default'][h] == out_n['main'][h] for h in out_n['main'] if h not in (CW, PFEG)), out_n)
import forecast_currents as fc, model_depth as _md
grid_n = lambda ny, nx: math.ceil(ny * nx / wind.CHUNK)
rec_chunks = math.ceil((fc.KEEP_DAYS * 24 + 1) / 96)
DERIVED_COLD = {
    'wind.py': {polite.NDFD: grid_n(wind.NY, wind.NX) + grid_n(wind.FAR[3], wind.FAR[4])},
    'model_currents.py': {polite.COOPS: 1 + 4 + 3 + 9},
    'model_depth.py': {polite.COOPS: 1 + len(_md.DEPTHS) * 2 * (1 + 8)},
    'currents.py': {PFEG: 2 * len(currents.GRIDS), UPWELL: len(currents.GRIDS), polite.NDBC_DODS: 2 * len(currents.GRIDS)},
    'forecast_currents.py': {PFEG: len(fc.GRIDS) * (1 + rec_chunks) + 1, polite.NDBC_DODS: 2 * len(fc.GRIDS)},
    'now.py': {PFEG: 1}, 'baja.py': {PFEG: 1}, 'storms.py': {polite.NHC: 1},
}
DERIVED_WARM = dict(DERIVED_COLD, **{'forecast_currents.py': {PFEG: len(fc.GRIDS) * 2 + 1, polite.NDBC_DODS: 2 * len(fc.GRIDS)}})
keep_log = polite.LOG; polite.LOG = os.path.join(FIX, 'build-requests-2026-12-13T0824Z.log'); REAL_BY = polite.summary()[3]; polite.LOG = keep_log
check('7d2. the recorded build\'s fetch.py lines (an earlier, removed version) are left out of every count here',
      'fetch.py' in REAL_BY and 'fetch.py' not in DERIVED_COLD and 'fetch.py' not in DERIVED_WARM)
check('7d. the recorded sandbox build\'s log matches each other script\'s derived count exactly', all(Counter(DERIVED_COLD[sc]) == REAL_BY[sc] for sc in DERIVED_COLD),
      {sc: (DERIVED_COLD[sc], dict(REAL_BY.get(sc, {}))) for sc in DERIVED_COLD if Counter(DERIVED_COLD[sc]) != REAL_BY.get(sc)})
def goes_day():   # goes.py through a day of builds with the polar map's days on hand (the same code on both sides)
    d = tempfile.mkdtemp(); n = Counter(); days = [f'2026-12-{k:02d}' for k in range(7, 13)]
    open(os.path.join(d, 'm_l3s.csv'), 'w').write('time,x\nUTC,\n' + ''.join(f'{x}T12:00:00Z,1\n' for x in days))
    json.dump({x: {'final': True, 'hours': 24, 'got': '2026-12-12T00:00Z'} for x in days[:-1]}, open(os.path.join(d, 'goes_status.json'), 'w'))
    for x in days[:-1]: open(os.path.join(d, f'goes_{x}.nc'), 'w').write('x')
    def getter(u, path, timeout): n.update([goes.HOST]); open(path, 'w').write('x'); return True, 24
    for st_ in [s for s in starts if s.date() == dt.date(2026, 12, 12)] or starts[:23]:
        with contextlib.redirect_stdout(io.StringIO()): GOES_FETCH_DAYS(now=st_.replace(year=2026, month=12, day=13), folder=d, getter=getter)
    return n
goes_n = goes_day()
others = Counter()
for sc, c in DERIVED_WARM.items():
    for h, k in c.items(): others[h] += k * BPD
others[PFEG] += goes_n[goes.HOST] * BPD / max(1, len([s for s in starts if s.date() == dt.date(2026, 12, 12)]))
TABLE = {nm: Counter({h: round(day_n[nm].get(h, 0) + others.get(h, 0)) for h in set(day_n[nm]) | set(others)}) for nm in day_n}
for nm, t in TABLE.items(): print(f'     requests a day ({nm}):', dict(sorted(t.items())))
print('     fetch.py on the outage day (main / branch):', dict(out_n['main']), '/', dict(out_n['default']))
NUMS = {'main': TABLE['main'], 'default': TABLE['default'], 'holds': TABLE['holds']}
miss = []
for h in (CW, PFEG, UPWELL, polite.NDFD, polite.NDBC_DODS, polite.COOPS, polite.NHC):
    row = f'| {h} | {NUMS["main"][h]:,} | {NUMS["default"][h]:,} | {NUMS["holds"][h]:,} |'
    if row not in contract: miss.append(row)
check('7e. the README\'s requests-a-day table states exactly these counts (main / default / holds on)', not miss, miss)
orows = [f'| {h}, fetch.py, Dec 13 outage day | {out_n["main"][h]:,} | {out_n["default"][h]:,} |' for h in (CW, PFEG)]
check('7f. ... and the outage day\'s counts', all(r in contract for r in orows), orows)
cold = Counter(); servers_at(DAY[0], outage=False); cold += per_host(Side('cold', fetch).build(DAY[0])[2])
for sc, c in DERIVED_COLD.items(): cold += Counter(c)
cold[PFEG] += 2   # goes.py cold: the polar map's days not final yet (at most 2 a build, its 150 s budget at 60 s a file)
check('7g. a healthy cold build is within polite.BUDGET_BUILD on every host', all(cold[h] <= polite.BUDGET_BUILD.get(h, 0) for h in cold),
      {h: (cold[h], polite.BUDGET_BUILD.get(h)) for h in cold})

# ---- 8. what is gone stays gone: rests, the 40-minute minimum, turns, the state file, run_skip
gone_words = ['skip the next build', 'skips the next build', 'resting', '40 minutes', 'take turns', 'polite.json', 'SFC_POLITE:', 'gzip', 'a rest']
left = [w for w in gone_words if w in flat]
check('8a. the README contract has none of the removed features\' words', not left, left)
left = [w for w in ('seed_dead', 'backing_off', 'run_skip', 'SEEDED', 'PAUSE_S', 'polite.turn', 'MAX_ACTIVE', 'BUDGET_DAY', '"every"', 'polite.json', 'polite.enabled', 'SFC_POLITE"')
        if w in psrc or any(w in open(os.path.join(ROOT, 'pipeline', f)).read() for f in noaa_scripts)]
check('8b. ... and the code none of their names', not left, left)
check('8c. daily.yml: no SFC_POLITE switch, no rest or listing files to clean', 'SFC_POLITE:' not in yml and 'backoff' not in yml and 'sfc-newest' not in yml)

# ---- 10. what B changes for a user (README, "Consequences of B"): coastwatch.noaa.gov stops recognizing ACSPO L3S for two days.
# Both sides keep the same last good copy (72 h); only the heads-up wording differs: main never marks the map unknown, because
# pfeg's info page still knows the dataset; this branch, asking only the server that hosts it, does.
import heads
hd = {}
for nm, mod in (('main', fetch_main), ('branch', fetch)):
    sd = Side('h10-' + nm, mod); t10 = dt.datetime(2026, 12, 27, 1, 0, tzinfo=dt.timezone.utc); servers_at(t10, outage=False); sd.build(t10)
    for k, hrs in enumerate((1, 2, 40)):
        at = t10 + dt.timedelta(hours=hrs); servers_at(t10, outage=False); GONE.add((CW, L3S))
        rep_, have_, calls_, _, _ = sd.build(at); heads.NOW = at
        st_ = json.load(open(os.path.join(sd.work, 'in', 'status.json')))
        hd[(nm, hrs)] = (heads.lines(rep_, st_, False)[0][:1], have_['m_l3s'], len([u for u in data_urls(calls_) + info_urls(calls_) if L3S in u]))
check('10a. (a) the same copy on both sides every build (data never older)', all(hd[('main', h)][1] == hd[('branch', h)][1] for h in (1, 2, 40)), hd)
check('10b. ... main says the map "didn\'t download this time"; this branch "NOAA\'s servers aren\'t listing", then after 36 h "retired or renamed"',
      all('didn’t download this time' in hd[('main', h)][0][0] for h in (1, 2, 40)) and 'aren’t listing' in hd[('branch', 2)][0][0]
      and 'retired or renamed' in hd[('branch', 40)][0][0], {k: v[0] for k, v in hd.items()})
check('10c. (b) C now applies to the sharp map: after the first build, fewer requests for it than main\'s address forms on both servers',
      hd[('branch', 2)][2] < hd[('main', 2)][2] and hd[('main', 2)][2] >= 8, {k: v[2] for k, v in hd.items()})

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
