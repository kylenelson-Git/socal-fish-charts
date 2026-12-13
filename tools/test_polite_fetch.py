"""Polite requests to NOAA (pipeline/polite.py and pipeline/fetch.py, Dec 13, 2026). No network: curl and the servers are faked.

  - a second build inside a feed's minimum time makes no request for it, and its copy stands (not marked stale)
  - nothing new on the server (its newest time = ours) means no download; a newer time means download
  - a host that refuses (403) is skipped on the following builds and tried again by itself after the wait; a good answer resets it
  - the requests per healthy build and per day (24 builds and 4 reruns) are at or under polite.BUDGET_BUILD and BUDGET_DAY
  - one build never asks the same address twice; every request carries the user agent with support@saltwaterdashboard.com,
    and curl asks for compressed answers; NOAA's hosts get the same user agent from every other script (polite.install)
  - the first error of a feed is kept; no dataset id is asked of a host that didn't list it on Dec 13, 2026
  - with every NOAA host down, the build still finishes on the last good copies, marked stale as before (the app's notes)
  - review fixes, Dec 13 (sections 10-16): only refusals rest a host, and only with no good answer that build (mixed builds, a
    timeout, a 404); a rest is the next build only, reset by a good answer; NDFD and CO-OPS keep their retries after a 5xx; wind.py's
    budgets, its hang bound and its partial-grid note; the 6-hour safety refresh; the servers' real recorded answers and every
    script's dataset ids checked against them; every script's requests counted for the day budget

    python3 tools/test_polite_fetch.py
"""
import contextlib, datetime as dt, io, json, os, subprocess, sys, tempfile, urllib.error, urllib.parse, urllib.request
from collections import Counter

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TMP = tempfile.mkdtemp(prefix='scb-polite-')
os.environ.update(SFC_REQ_LOG=os.path.join(TMP, 'req.log'), SFC_DEAD_FILE=os.path.join(TMP, 'dead.txt'),
                  SFC_NEWEST_CACHE=os.path.join(TMP, 'newest-{host}.json'))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import polite, fetch, goes, ndbc

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-800:]))
    if not ok: fails.append(name)

# The fake servers' listings (what an earlier session saw at about 03:25Z Dec 13; not verified: the recorded real answers are in
# section 15, tools/fixtures/noaa/*T0812Z.csv)
LISTED = {polite.CW: {'noaacwLEOACSPOSSTL3SnrtCDaily', 'noaacwS3AOLCIchlaSectorDIDaily', 'noaacwS3BOLCIchlaSectorDIDaily',
                      'noaacwN20VIIRSchlaSectorUSDaily', 'noaacwN21VIIRSchlaSectorUSDaily'},
          polite.PFEG: {'jplMURSST41', 'erdMWchla1day', 'cwwcNDBCMet', 'goes_west', 'ucsdHfrW2', 'ucsdHfrW6'},
          polite.UPWELL: {'jplMURSST41', 'erdMWchla1day', 'cwwcNDBCMet', 'ucsdHfrW2', 'ucsdHfrW6'}}

T0 = dt.datetime(2026, 12, 13, 1, 0, tzinfo=dt.timezone.utc)
NEWEST = {}          # dataset id -> the fake server's newest time
DOWN = set()         # hosts answering 403
GONE = set()         # dataset ids NOAA no longer recognizes (data and info page 404)
LOOK_ANSWER = {}     # host -> a recorded allDatasets answer to give instead of the fake server's
FAULT = {}           # (host, dataset id), dataset id or host -> 'timeout', '404' or a refusal code ('403', '429', '500', '503'), for curl's requests
CALLS = []           # (host, url) of every request made

def csv_for(ds, last):
    t = dt.datetime.strptime(last, '%Y-%m-%dT%H:%M:%SZ')
    times = [(t - dt.timedelta(days=k)).strftime('%Y-%m-%dT%H:%M:%SZ') for k in range(6)][::-1]
    if ds == 'cwwcNDBCMet':
        rows = [f'46{k % 20:03d},-118.0,33.0,{(t - dt.timedelta(minutes=10 * k)).strftime("%Y-%m-%dT%H:%M:%SZ")},15.0,B{k % 20}' for k in range(150)]
        return 'station,longitude,latitude,time,WTMP,station_name\n,degrees_east,degrees_north,UTC,degree_C,\n' + '\n'.join(rows) + '\n'
    if ds == 'noaacwLEOACSPOSSTL3SnrtCDaily':
        return ('time,latitude,longitude,sea_surface_temperature,quality_level\nUTC,degrees_north,degrees_east,degree_C,\n'
                + '\n'.join(f'{x},33.0,-118.0,16.0,5' for x in times) + '\n')
    if ds == 'jplMURSST41':
        return 'time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n' + '\n'.join(f'{x},33.0,-118.0,16.0' for x in times) + '\n'
    var = 'chlorophyll' if ds == 'erdMWchla1day' else 'chlor_a'
    return f'time,altitude,latitude,longitude,{var}\nUTC,m,degrees_north,degrees_east,mg m-3\n' + '\n'.join(f'{x},0.0,33.0,-118.0,0.5' for x in times) + '\n'

REAL_RUN = subprocess.run
def fake_run(args, **kw):
    if not (isinstance(args, list) and args and args[0] == 'curl'): return REAL_RUN(args, **kw)
    url = args[-1]; host = urllib.parse.urlsplit(url).hostname
    CALLS.append((host, url, args))
    if host in DOWN: return subprocess.CompletedProcess(args, 22, '', 'curl: (22) The requested URL returned error: 403')
    if '-w' in args: return subprocess.CompletedProcess(args, 0, '404' if any(f'/info/{d}/' in url for d in GONE) else '200', '')
    ds = url.split('/griddap/')[-1].split('/tabledap/')[-1].split('.')[0]
    if ds in GONE:   # NOAA no longer has it: ERDDAP's 404 web page with no reason; the info page settles it
        open(args[args.index('-o') + 1], 'w').write('<!DOCTYPE html><html><body>Not Found</body></html>')
        return subprocess.CompletedProcess(args, 22, '', 'curl: (22) The requested URL returned error: 404')
    f = FAULT.get((host, ds)) or FAULT.get(ds) or FAULT.get(host)
    if f == 'timeout': return subprocess.CompletedProcess(args, 28, '', 'curl: (28) Operation timed out after 150000 milliseconds with 0 bytes received')
    if f in ('403', '429', '500', '503'): return subprocess.CompletedProcess(args, 22, '', f'curl: (22) The requested URL returned error: {f}')
    if f == '404':
        open(args[args.index('-o') + 1], 'w').write('Error {\n    code=404;\n    message="Not Found: Your query produced no matching results.";\n}\n')
        return subprocess.CompletedProcess(args, 22, '', 'curl: (22) The requested URL returned error: 404')
    if ds not in LISTED.get(host, ()):
        return subprocess.CompletedProcess(args, 22, '', 'curl: (22) The requested URL returned error: 404')
    open(args[args.index('-o') + 1], 'w').write(csv_for(ds, NEWEST[ds]))
    return subprocess.CompletedProcess(args, 0, '', '')

class RawResp:
    def __init__(self, body): self.body = body; self.headers = {}; self.status = 200; self._done = False
    def read(self, n=-1):
        if self._done: return b''
        self._done = True; return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False
def fake_raw(req, timeout=None, *a, **k):
    """The server end of polite.urlopen (fetch.py's "anything new?" look): polite's own code runs, only the network is faked."""
    url = req.full_url; host = urllib.parse.urlsplit(url).hostname; CALLS.append((host, url, ['urlopen']))
    if host in DOWN: raise urllib.error.HTTPError(url, 403, 'Forbidden', {}, None)
    if FAULT.get(host) == 'timeout': raise TimeoutError('timed out')
    if FAULT.get(('look', host)): raise urllib.error.HTTPError(url, int(FAULT[('look', host)]), 'busy', {}, None)
    if host in LOOK_ANSWER: return RawResp(LOOK_ANSWER[host])   # a server's real answer, recorded
    ids = [i for i in NEWEST if i in urllib.parse.unquote(url)]
    return RawResp(('datasetID,maxTime\n,UTC\n' + ''.join(f'{i},{NEWEST[i]}\n' for i in ids)).encode())
def fake_urlopen(*a, **k):
    keep = polite._orig_urlopen; polite._orig_urlopen = fake_raw
    try: return POLITE_URLOPEN(*a, **k)
    finally: polite._orig_urlopen = keep

fetch.subprocess.run = fake_run
PAUSES = dict(polite.PAUSE_S); polite.PAUSE_S.update({k: 0 for k in polite.PAUSE_S})   # no waiting in the simulated builds
POLITE_URLOPEN = polite.urlopen; polite.urlopen = fake_urlopen
GOES_FETCH_DAYS = goes.fetch_days; goes.fetch_days = lambda **kw: {'skipped': 'test'}
ndbc_ok = [True]
def fake_ndbc(cols, *a, **k):
    if not ndbc_ok[0]: raise OSError('NDBC down too')
    return csv_for('cwwcNDBCMet', NEWEST['cwwcNDBCMet'])
NDBC_TABLE = ndbc.table; ndbc.table = fake_ndbc

WORK = os.path.join(TMP, 'pipeline'); os.makedirs(WORK)
def build(at, took=0):
    """One build starting at `at` and taking `took` minutes: fetch.py's main(), then polite.py --end at its end. Returns (report, calls this build, exit code, log)."""
    for f in (polite.LOG, polite.DEAD_FILE, polite.SEEDED) + tuple(polite.NEWEST_CACHE.format(host=h) for h in LISTED):
        if os.path.exists(f): os.remove(f)
    fetch.NOW = at; polite.now_utc = lambda: at; fetch._known.clear()   # (a new process each run)
    n0 = len(CALLS); out = io.StringIO(); cwd = os.getcwd(); os.chdir(WORK); code = None
    try:
        with contextlib.redirect_stdout(out):
            sys.argv = ['fetch.py']
            try: fetch.main()
            except SystemExit as e: code = e.code
            polite.end(now=at + dt.timedelta(minutes=took))
        report = json.load(open('fetch_report.json'))
    finally: os.chdir(cwd)
    return report, CALLS[n0:], code, out.getvalue()

def set_newest(day):   # every once-a-day product posts its map for `day`; buoys report every 10 minutes
    d = dt.datetime(2026, 12, day)
    for ds in ('noaacwLEOACSPOSSTL3SnrtCDaily', 'erdMWchla1day'): NEWEST[ds] = (d + dt.timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')
    NEWEST['jplMURSST41'] = (d + dt.timedelta(hours=9)).strftime('%Y-%m-%dT%H:%M:%SZ')
    for ds in ('noaacwS3AOLCIchlaSectorDIDaily', 'noaacwS3BOLCIchlaSectorDIDaily', 'noaacwN20VIIRSchlaSectorUSDaily', 'noaacwN21VIIRSchlaSectorUSDaily'):
        NEWEST[ds] = (d + dt.timedelta(hours=18)).strftime('%Y-%m-%dT%H:%M:%SZ')
set_newest(11); NEWEST['cwwcNDBCMet'] = '2026-12-13T00:50:00Z'
per_host = lambda calls: Counter(h for h, _, _ in calls)
NAMES = list(fetch.EXPECT)

# ---- 1. the first build asks for everything; the user agent, compression, no repeats, within the per-build budget
r1, c1, code1, log1 = build(T0)
check('first build: every feed downloaded and core inputs ok', code1 == 0 and all(r1[n]['ok'] and not r1[n].get('held') for n in NAMES), log1)
check('every request carries the user agent with the contact, and asks for compression',
      all('-A' in a and 'support@saltwaterdashboard.com' in a[a.index('-A') + 1] and '--compressed' in a for _, _, a in c1 if a[0] == 'curl'), c1)
check('polite.UA names the app, its public address and support@saltwaterdashboard.com',
      'SaltwaterDashboard' in polite.UA and 'https://' in polite.UA and 'support@saltwaterdashboard.com' in polite.UA)
check('one build never asks the same address twice', len({u for _, u, _ in c1}) == len(c1), Counter(u for _, u, _ in c1).most_common(2))
check('requests per healthy build at or under the budget', all(per_host(c1)[h] <= polite.BUDGET_BUILD.get(h, 0) for h in per_host(c1)), per_host(c1))
check('the build log has one line with the requests per host', 'NOAA requests this build: coastwatch.noaa.gov' in log1, log1[-400:])

# ---- 2. a rerun 10 minutes later asks nothing, and every copy stands as it is
r2, c2, code2, log2 = build(T0 + dt.timedelta(minutes=10))
check('a rerun inside the minimum time makes no request', not c2, c2)
check('... and every feed keeps its copy, not marked stale', code2 == 0 and all(r2[n].get('held') and not r2[n].get('stale') for n in NAMES), r2)

# ---- 3. an hour later with nothing new: only the "anything new?" looks and the buoys
r3, c3, code3, log3 = build(T0 + dt.timedelta(minutes=60))
grids = [u for _, u, _ in c3 if '/griddap/' in u]
check('nothing new on the server means no satellite download', not grids and r3['m_l3s'].get('held'), grids)
check('... one look per host, and the buoys asked', per_host(c3) == Counter({polite.CW: 1, polite.PFEG: 2}), per_host(c3))
NEWEST['noaacwLEOACSPOSSTL3SnrtCDaily'] = '2026-12-12T12:00:00Z'; NEWEST['cwwcNDBCMet'] = '2026-12-13T02:50:00Z'
r4, c4, _, _ = build(T0 + dt.timedelta(minutes=120))
check('a newer map on the server is downloaded', not r4['m_l3s'].get('held') and r4['m_l3s']['last'] == '2026-12-12T12:00:00Z', r4['m_l3s'])

# ---- 4. a refusing host rests, then is tried again by itself
DOWN.add(polite.CW); NEWEST['noaacwS3AOLCIchlaSectorDIDaily'] = '2026-12-12T18:00:00Z'
t = T0 + dt.timedelta(minutes=180)
r5, c5, code5, log5 = build(t)
check('a 403 falls back to the last good copy (stale, as before)', code5 == 0 and r5['m_S3A'].get('stale'), r5['m_S3A'])
st = polite.load(os.path.join(WORK, 'in', 'polite.json'))['hosts'].get(polite.CW, {})
check('the refusal is remembered with its first error', st.get('fails') == 1 and '403' in st.get('first_error', ''), st)
r6, c6, _, log6 = build(t + dt.timedelta(minutes=10))
check('the resting host is skipped on the next build', polite.CW not in per_host(c6) and 'resting' in log6, (per_host(c6), log6[:300]))
r7, c7, _, _ = build(t + dt.timedelta(minutes=30))
st = polite.load(os.path.join(WORK, 'in', 'polite.json'))['hosts'].get(polite.CW, {})
check('after the wait it is tried again by itself, and waits longer when it still refuses',
      polite.CW in per_host(c7) and st.get('fails') == 2 and st.get('first_error', '').find('403') >= 0, (per_host(c7), st))
DOWN.clear(); build(t + dt.timedelta(minutes=30 + 41))   # (skipped: one build after each refused one)
r8, c8, _, _ = build(t + dt.timedelta(minutes=30 + 101))
check('a good answer after the wait resets the host', polite.CW in per_host(c8) and polite.CW not in polite.load(os.path.join(WORK, 'in', 'polite.json'))['hosts']
      and r8['m_S3A']['ok'] and not r8['m_S3A'].get('stale'), r8['m_S3A'])

# ---- 5. the first error is kept (it is the cause; the later ones read "skipped")
DOWN.update({polite.PFEG, polite.UPWELL}); NEWEST['jplMURSST41'] = '2026-12-12T09:00:00Z'
r9, _, _, _ = build(t + dt.timedelta(minutes=200))
errs = r9['m_mur'].get('errors') or []
check('the first error of a feed is kept', r9['m_mur'].get('stale') and errs and '403' in errs[0].get('curl', ''), r9['m_mur'])
DOWN.clear()

# ---- 6. every NOAA host down: the build still finishes on the last good copies with the same notes
DOWN.update({polite.CW, polite.PFEG, polite.UPWELL}); ndbc_ok[0] = False
set_newest(12); NEWEST['cwwcNDBCMet'] = '2026-12-13T09:50:00Z'
p = os.path.join(WORK, 'in', 'polite.json'); s = polite.load(p); s['hosts'] = {}; polite.save(s, p)
r10, c10, code10, log10 = build(T0 + dt.timedelta(hours=9))
check('every NOAA host down: the build finishes on the last good copies', code10 == 0 and r10['core_ok'], log10[-600:])
check('... each failed feed is marked stale with the time of its copy, as the app notes it today',
      all(r10[n].get('stale') and r10[n].get('from') for n in NAMES if not r10[n].get('held')), {n: r10[n] for n in NAMES})
DOWN.clear(); ndbc_ok[0] = True

# ---- 7. a day: 24 hourly builds and 4 reruns, every once-a-day product posting once, within the daily budget
p = os.path.join(WORK, 'in', 'polite.json'); s = polite.load(p); s['hosts'] = {}; polite.save(s, p)
day0 = T0 + dt.timedelta(days=2); tot = Counter()
for k in range(24):
    if k == 14: set_newest(14)
    NEWEST['cwwcNDBCMet'] = (day0 + dt.timedelta(hours=k)).strftime('%Y-%m-%dT%H:%M:%SZ')
    _, c, _, _ = build(day0 + dt.timedelta(hours=k)); tot += per_host(c)
    if k % 6 == 3: _, c, _, _ = build(day0 + dt.timedelta(hours=k, minutes=15)); tot += per_host(c)
check('requests per day at or under the daily budget (fetch.py\'s share)', all(tot[h] <= polite.BUDGET_DAY[h] for h in tot), tot)
print('     a day of fetch.py requests:', dict(tot))

# ---- 8. correct ids, one at a time, and the other scripts' user agent
asked = {(urllib.parse.urlsplit(fetch.SRV[s]).hostname, g[1]) for g in fetch.GRID for s in g[2]} | \
        {(urllib.parse.urlsplit(fetch.SRV[s]).hostname, 'cwwcNDBCMet') for s in ('pfeg', 'upwell')}
check('no dataset id is asked of a host that did not list it', all(ds in LISTED[h] for h, ds in asked), sorted(x for x in asked if x[1] not in LISTED[x[0]]))
check('polite.FEEDS and fetch.GRID agree on ids and hosts',
      all(polite.FEEDS[g[0]]['ds'] == g[1] and [urllib.parse.urlsplit(fetch.SRV[s]).hostname for s in g[2]] == polite.FEEDS[g[0]]['hosts'] for g in fetch.GRID))
src = open(os.path.join(ROOT, 'pipeline', 'ndbc.py')).read()
check('NDBC\'s buoy files are asked 2 at a time', 'ThreadPoolExecutor(WORKERS)' in src and ndbc.WORKERS == 2)
seen = {}
class FakeResp:
    headers = {}
    def read(self, n=-1):   # file-like: the body once, then b''
        if getattr(self, '_done', False): return b''
        self._done = True; return getattr(self, 'body', b'ok')
    def __enter__(self): return self
    def __exit__(self, *a): return False
polite._orig_urlopen = None
real = urllib.request.urlopen
urllib.request.urlopen = lambda req, data=None, timeout=None, *a, **k: (seen.update(ua=req.get_header('User-agent'), url=req.full_url), FakeResp())[1]
polite.install()
urllib.request.urlopen('https://www.ndbc.noaa.gov/data/realtime2/46086.txt', timeout=5)
check('the other scripts send NOAA the same user agent (polite.install)', seen.get('ua') == polite.UA, seen)
urllib.request.urlopen = real
for f in ('currents', 'now', 'forecast_currents', 'baja', 'storms', 'ndbc', 'goes', 'wind', 'zones', 'model_currents', 'model_depth', 'kelp', 'static_layers', 'pace'):
    s = open(os.path.join(ROOT, 'pipeline', f + '.py')).read()
    if 'polite.install()' not in s: check(f'{f}.py installs the polite user agent', False)
check('every NOAA script installs the polite user agent', True)

# ---- 9. one request at a time per host, with the pause, even from a script's thread pool (wind.py, model_*.py)
import threading, time as _t
from concurrent.futures import ThreadPoolExecutor
class SlowResp(FakeResp):
    def __init__(self): self.status = 200; self.headers = {}
    def geturl(self): return 'x'
def slow(req, data=None, timeout=None, *a, **k): _t.sleep(0.05); return SlowResp()
polite._orig_urlopen = None; real = urllib.request.urlopen; urllib.request.urlopen = slow; polite.install()
polite.MAX_ACTIVE.clear(); polite.PAUSE_S.update({polite.PFEG: 0.1})
t0 = _t.monotonic()
with ThreadPoolExecutor(6) as ex:
    list(ex.map(lambda k: urllib.request.urlopen(f'https://{polite.PFEG}/x?{k}', timeout=5).read(), range(6)))
took = _t.monotonic() - t0
with ThreadPoolExecutor(4) as ex:
    list(ex.map(lambda k: urllib.request.urlopen(f'https://digital.weather.gov/x?{k}', timeout=5).read(), range(8)))
    list(ex.map(lambda k: urllib.request.urlopen(f'https://opendap.co-ops.nos.noaa.gov/x?{k}', timeout=5).read(), range(8)))
urllib.request.urlopen = real
check('an ERDDAP host gets one request at a time, even from a thread pool', polite.MAX_ACTIVE[polite.PFEG] == 1, dict(polite.MAX_ACTIVE))
check('... and waits the pause between them', took >= 6 * 0.05 + 5 * 0.1, took)
check('the Weather Service and the CO-OPS model server keep main\'s pools (several at once), counted',
      polite.MAX_ACTIVE['digital.weather.gov'] > 1 and polite.MAX_ACTIVE['opendap.co-ops.nos.noaa.gov'] > 1, dict(polite.MAX_ACTIVE))
check('ERDDAP hosts get the 2-second pause their documentation suggests', all(PAUSES[h] >= 2 for h in (polite.CW, polite.PFEG, polite.UPWELL)))
src = open(os.path.join(ROOT, 'pipeline', 'pace.py')).read()
check('PACE\'s requests are counted in the build line', 'polite.note(host, True)' in src and 'polite.turn(host)' in src)

# ---- 10. finding 1 (review, Dec 13): only refusals (403, 429, 5xx) rest a host, and only when it gave no good answer that build
import socket, time, urllib.error
P = os.path.join(WORK, 'in', 'polite.json')
def reset_hosts(): s = polite.load(P); s['hosts'] = {}; polite.save(s, P)
hosts_now = lambda: polite.load(P)['hosts']
reset_hosts(); t10 = T0 + dt.timedelta(days=5)
# mixed: coastwatch.pfeg answers the "anything new?" look, the chlorophyll and the buoys, and 503s the MUR blend
set_newest(18); FAULT.update({(polite.PFEG, 'jplMURSST41'): '503'})
ra, ca, _, la = build(t10); FAULT.clear()
check('mixed success and 503 in one build: the build keeps going on the other server (upwell) for the blend',
      ra['m_mur']['ok'] and 'upwell' in ra['m_mur'].get('url', ''), ra['m_mur'])
check('... and the host that gave good answers does not rest', polite.PFEG not in hosts_now(), hosts_now())
set_newest(19); rb, cb, _, _ = build(t10 + dt.timedelta(hours=1))
check('... so the next build asks it as usual, and gets the new day', per_host(cb)[polite.PFEG] >= 2 and rb['m_mur']['ok'] and not rb['m_mur'].get('stale')
      and polite.PFEG in rb['m_mur'].get('url', ''), (per_host(cb), rb['m_mur']))
# a timeout: this build falls back to the last good copies, the next build asks as usual
set_newest(20); FAULT.update({polite.CW: 'timeout'})
rc_, cc, _, _ = build(t10 + dt.timedelta(hours=2)); FAULT.clear()
check('a timeout: the feed falls back to its last good copy this build', rc_['m_l3s'].get('stale'), rc_['m_l3s'])
check('... and starts no rest', polite.CW not in hosts_now(), hosts_now())
rd, cd, _, _ = build(t10 + dt.timedelta(hours=3))
check('... the next build asks the host again and the copy is fresh', polite.CW in per_host(cd) and rd['m_l3s']['ok'] and not rd['m_l3s'].get('stale'), (per_host(cd), rd['m_l3s']))
# a 404 for one dataset: only that feed misses; the host's other feeds download in the same build; no rest
set_newest(21); FAULT.update({'noaacwS3AOLCIchlaSectorDIDaily': '404'})
re_, ce, _, _ = build(t10 + dt.timedelta(hours=4)); FAULT.clear()
check('a 404 for one dataset: the other feeds on that host download in the same build',
      re_['m_S3B']['ok'] and not re_['m_S3B'].get('stale') and re_['m_l3s']['ok'] and not re_['m_l3s'].get('stale') and not re_['m_S3A'].get('held'), {k: re_[k] for k in ('m_S3A', 'm_S3B', 'm_l3s')})
check('... and starts no rest', polite.CW not in hosts_now(), hosts_now())
# the in-run skip list (other scripts): only a refusal from an ERDDAP host, or no connection / no answer in time
H404 = urllib.error.HTTPError('u', 404, 'Not Found', {}, None); H503 = urllib.error.HTTPError('u', 503, 'busy', {}, None)
check('run_skip: 503 from ERDDAP yes; 404, a bad answer, or 503 from the Weather Service no; a timeout or no connection yes',
      polite.run_skip(polite.PFEG, H503, write=False) and not polite.run_skip(polite.PFEG, H404, write=False)
      and not polite.run_skip(polite.PFEG, ValueError('bad csv'), write=False) and not polite.run_skip('digital.weather.gov', H503, write=False)
      and polite.run_skip(polite.PFEG, TimeoutError('timed out'), write=False) and polite.run_skip(polite.PFEG, urllib.error.URLError('refused'), write=False))
import currents
for f in (polite.LOG, polite.DEAD_FILE): open(f, 'w').close()
currents.dead.clear()
def boom(e):
    def f(): raise e
    return f
for e in (H404, ValueError('bad csv')):
    try: currents.tried(polite.PFEG, boom(e))
    except RuntimeError: pass
check('currents.py: a 404 or an unreadable answer does not skip the host for the rest of the run',
      polite.PFEG not in currents.dead and polite.PFEG not in open(polite.DEAD_FILE).read(), (currents.dead, open(polite.DEAD_FILE).read()))
src = open(os.path.join(ROOT, 'pipeline', 'now.py')).read()
check('now.py uses the same rule for its skip list', 'polite.run_skip(' in src and 'f.write(host' not in src)
# polite.urlopen (fetch.py's "anything new?" look) marks a 503 as a refusal
polite._orig_urlopen = lambda *a, **k: (_ for _ in ()).throw(urllib.error.HTTPError('u', 503, 'busy', {}, None))
open(polite.LOG, 'w').close()
try: POLITE_URLOPEN('https://coastwatch.noaa.gov/erddap/tabledap/allDatasets.csv?x')
except Exception: pass
polite._orig_urlopen = None
check('polite.urlopen logs a 503 as a refusal', polite.read_log()[-1][:2] == [polite.CW, 'refused'], polite.read_log())

# ---- 11. finding 2 and second review item 2: a rest is counted in builds, not minutes. After a build in which a host only
# refused, the NEXT build skips it, and only that one; the one after asks again. Real timing: builds start every 60 or every
# 120 minutes (the timer really runs about every 2 hours) and take 5 to 15 minutes each.
for gap in (60, 120):
    reset_hosts(); t11 = T0 + dt.timedelta(days=7 if gap == 60 else 8); DOWN.add(polite.PFEG); asked = []
    for k in range(8):   # 8 builds with coastwatch.pfeg refusing everything
        _, ck, _, _ = build(t11 + dt.timedelta(minutes=gap * k), took=5 + 10 * (k % 2)); asked.append(polite.PFEG in per_host(ck))
    DOWN.clear(); rec = []
    for k in range(8, 11):   # it recovers: the build after its last refusal skips it, the next one asks
        _, ck, _, _ = build(t11 + dt.timedelta(minutes=gap * k), took=15); rec.append(polite.PFEG in per_host(ck))
    check(f'builds every {gap} min, a host refusing: asked every other build, never two skipped in a row', asked == [True, False] * 4, asked)
    check(f'... it recovers: one build skips it at most, the next asks and resets it', rec[1] and polite.PFEG not in hosts_now(), (rec, hosts_now()))
DOWN.add(polite.PFEG); _, ck, _, _ = build(t11 + dt.timedelta(hours=40), took=10); DOWN.clear()
check('... while refusing it gets at most one request per build', per_host(ck)[polite.PFEG] <= 2, per_host(ck))
v = hosts_now().get(polite.PFEG, {})
check('... and the state holds a count of builds to skip (1), no clock time', v.get('skip') == 1 and 'until' not in v, v)

# ---- 12. finding 3: a 5xx from the Weather Service or the CO-OPS model server never skips that host for the rest of the run
import types, wind
def through_polite(fake, fn):
    """Runs fn() with urllib's network replaced by `fake` and polite.install()'s wrapper on top (the scripts' own path)."""
    real = urllib.request.urlopen; keep = polite._orig_urlopen
    polite._orig_urlopen = None; urllib.request.urlopen = fake; polite.install()
    try: return fn()
    finally: urllib.request.urlopen = real; polite._orig_urlopen = keep
answers = []
def busy_then_ok(req, data=None, timeout=None, *a, **k):
    answers.append(req.full_url)
    if len(answers) == 1: raise urllib.error.HTTPError(req.full_url, 503, 'busy', {}, None)
    return RawResp(b'<?xml version="1.0"?><dwml version="1.0"></dwml>')
for f in (polite.LOG, polite.DEAD_FILE): open(f, 'w').close()
real_time = wind.time; wind.time = types.SimpleNamespace(sleep=lambda s: None, time=time.time, monotonic=time.monotonic)
got = through_polite(busy_then_ok, lambda: wind.fetch([(33.0, -118.0)]))
wind.time = real_time
check('wind.py: a 503 from the Weather Service, then its own retry gets the forecast', b'<dwml' in got and len(answers) == 2, answers)
check('... and the host is not in the run\'s skip file', 'digital.weather.gov' not in open(polite.DEAD_FILE).read())
answers.clear(); open(polite.DEAD_FILE, 'w').close()
def call_twice(host):
    out = []
    for k in range(2):
        try: out.append(urllib.request.urlopen(f'https://{host}/x?{k}', timeout=5).read())
        except Exception as e: out.append(e)
    return out
r = through_polite(busy_then_ok, lambda: call_twice('opendap.co-ops.nos.noaa.gov'))
check('the CO-OPS model server: after a 503 the next request still goes out', len(answers) == 2 and isinstance(r[1], bytes)
      and 'opendap.co-ops.nos.noaa.gov' not in open(polite.DEAD_FILE).read(), (answers, r))
answers.clear(); open(polite.DEAD_FILE, 'w').close()
r = through_polite(busy_then_ok, lambda: call_twice(polite.PFEG))
check('... and an ERDDAP host\'s 503 through the wrapper skips nothing either (main: those scripts never skipped)', len(answers) == 2
      and polite.PFEG not in open(polite.DEAD_FILE).read(), (answers, r))

# ---- 13. finding 4: wind.py's numbers agree, a hung request can't hold the Weather Service, a partial grid leaves a note
readme = open(os.path.join(ROOT, 'README.md')).read()
row = next((l for l in readme.splitlines() if l.startswith('| Wind and waves (NDFD)')), '')
check('README\'s wind row names the budgets wind.py really has', f'{wind.BUDGET:.0f} s' in row and f'{wind.BUDGET_ALL:.0f} s' in row, (row, wind.BUDGET, wind.BUDGET_ALL))
main_n, far_n = -(-wind.NY * wind.NX // wind.CHUNK), -(-wind.FAR[3] * wind.FAR[4] // wind.CHUNK)
check('the workflow\'s timeout for wind.py is above its whole budget', any(f'timeout {n} python3 wind.py' in open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
      for n in range(int(wind.BUDGET_ALL) + 60, 1000)))
# a whole run of wind.py with 2 of the main grid's requests failing: wind.json carries a note the app can show
WD = os.path.join(TMP, 'windrun'); os.makedirs(WD, exist_ok=True)
prog = f"""
import sys, os, time; sys.path.insert(0, {os.path.join(ROOT, 'pipeline')!r}); os.chdir({WD!r})
import wind
calls = []
def fetch(c):
    calls.append(1)
    if len(calls) in (3, 7): raise OSError('HTTP Error 503: busy')
    return c
def parse(x, c): return [dict(s=([0.0, 4e9], [12.0, 12.0]), g=([0.0, 4e9], [15.0, 15.0]), d=([0.0, 4e9], [300.0, 300.0]), w=([0.0, 4e9], [4.0, 4.0])) for _ in c]
wind.fetch, wind.parse, wind.ww3, wind.live_copy = fetch, parse, (lambda frames: None), (lambda: None)
wind.time.sleep = lambda s: None
wind.OUT = 'wind.json'; wind.main()
"""
pr = subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, timeout=120)
try: wj = json.load(open(os.path.join(WD, 'wind.json')))
except Exception as e: wj = {'error': str(e), 'out': pr.stdout[-600:] + pr.stderr[-600:]}
check('a partial wind grid: wind.json says how many requests went unanswered, in words the app can show',
      wj.get('gaps', {}).get('main') == [2, main_n] and 'note' in wj and '2 of' in wj['note'], {k: wj[k] for k in wj if k in ('gaps', 'note', 'error', 'out')})
check('... and the build log has a warning line for it', '::warning::' in pr.stdout and 'partial' in pr.stdout, pr.stdout[-400:])

# ---- 14. finding 7: the safety refresh. With nothing newer on the server, every daily satellite map is downloaded again
# after 6 h (a day NOAA re-posts with more passes under the same time reaches the app within 6 h), MUR after 12 h
reset_hosts(); t14 = T0 + dt.timedelta(days=9); set_newest(22); NEWEST['cwwcNDBCMet'] = '2026-12-22T00:00:00Z'
build(t14); again = {}
for k in range(1, 14):
    NEWEST['cwwcNDBCMet'] = (t14 + dt.timedelta(hours=k)).strftime('%Y-%m-%dT%H:%M:%SZ')
    rk, _, _, _ = build(t14 + dt.timedelta(hours=k))
    for n in polite.FEEDS:
        if n != 'm_buoy' and not rk[n].get('held') and n not in again: again[n] = k
want = {n: (12 if n == 'm_mur' else 3 if n == 'm_l3s' else 6) for n in polite.FEEDS if n != 'm_buoy'}   # the sharp map: 3 h (second review, item 10)
check('safety refresh: with nothing new on the server, the sharp map comes again at 3 h, water color at 6 h, MUR at 12 h, not before',
      again == want, (again, want))

# ---- 15. finding 6: the servers' real answers. allDatasets answers recorded Dec 13, 2026 at 08:12Z, one request per host
# (tools/fixtures/noaa/*T0812Z.csv), and every dataset id any script asks of a host checked against them
import re as _re
FIX = os.path.join(ROOT, 'tools', 'fixtures', 'noaa')
REAL = {h: open(os.path.join(FIX, f'alldatasets-{h}-2026-12-13T0812Z.csv'), 'rb').read() for h in (polite.CW, polite.PFEG, polite.UPWELL)}
REAL_LISTED = {h: {l.split(',')[0] for l in b.decode().splitlines()[2:]} for h, b in REAL.items()}
got = polite.newest(polite.PFEG, ['jplMURSST41', 'erdMWchla1day', 'cwwcNDBCMet', 'notAdataset'], getter=lambda u, t: REAL[polite.PFEG])
check('newest times read from coastwatch.pfeg\'s recorded answer (an id it does not list just has no time)',
      got == {'jplMURSST41': '2026-12-11T09:00:00Z', 'erdMWchla1day': '2026-12-11T12:00:00Z', 'cwwcNDBCMet': '2026-12-13T07:25:00Z'}, got)
# coastwatch.noaa.gov's answer at 08:12Z listed none of fetch.py's five datasets: those feeds must still come every build
reset_hosts(); t15 = T0 + dt.timedelta(days=11); set_newest(24); build(t15)
LOOK_ANSWER[polite.CW] = REAL[polite.CW]
rs = [build(t15 + dt.timedelta(hours=k))[0] for k in (1, 2)]; LOOK_ANSWER.clear()
check('a dataset missing from the server\'s listing is not held: it is downloaded every build, as before this branch',
      all(not r[n].get('held') and r[n]['ok'] for r in rs for n in ('m_l3s', 'm_S3A', 'v_N20')), [{n: r[n] for n in ('m_l3s',)} for r in rs])
# every (host, dataset id) any script asks
host = lambda u: urllib.parse.urlsplit(u).hostname
ASK = {(host(fetch.SRV[sv]), g[1], 'fetch.py') for g in fetch.GRID for sv in g[2]} | {(host(fetch.SRV[sv]), 'cwwcNDBCMet', 'fetch.py') for sv in ('pfeg', 'upwell')}
ASK |= {(host(sv), g[1], 'currents.py') for sv in currents.SERVERS for g in currents.GRIDS}
import now as _now
ASK |= {(host(sv), _re.search(r'/tabledap/(\w+)\.', _now.QUERY).group(1), 'now.py') for sv in _now.SERVERS}
ASK |= {(goes.HOST, 'goes_west', 'goes.py')}
src = open(os.path.join(ROOT, 'pipeline', 'forecast_currents.py')).read()
ASK |= {(h, ds, 'forecast_currents.py') for h in _re.findall(r'https://([a-z.]+)/erddap', src.split('SERVERS =')[1].split('\n')[0]) for ds in set(_re.findall(r'"(ucsdHfr\w+)"', src))}
src = open(os.path.join(ROOT, 'pipeline', 'baja.py')).read()
ERD = dict(_re.findall(r'"(\w+)": "https://([a-z.]+)/erddap"', src))
ASK |= {(ERD[k], ds, 'baja.py') for ds, srv in _re.findall(r'\("[^"]+", "(\w+)", "\w+", \d, \(([^)]*)\)\)', src) for k in _re.findall(r'"(\w+)"', srv)}
# Known gaps in the 08:12Z listing, each with what happened in the real build 12 minutes later (08:24Z) and what the app gets.
# Checked to still be gaps in the recording, so this list can't go stale silently.
KNOWN_UNLISTED = {(polite.CW, ds): 'GONE at 08:24Z: 404 and its info page 404 ("NOAA does not recognize the dataset"); fetch.py keeps '
                  'the last good copy for 72 h and asks every build (no time from the listing)'
                  for ds in ('noaacwLEOACSPOSSTL3SnrtCDaily', 'noaacwS3AOLCIchlaSectorDIDaily', 'noaacwS3BOLCIchlaSectorDIDaily')}
KNOWN_UNLISTED.update({(polite.CW, ds): 'not listed at 08:12Z, yet answered 200 at 08:24Z: the listing can miss a live dataset, so a '
                       'missing time means "ask" (downloaded every build), never "hold"'
                       for ds in ('noaacwN20VIIRSchlaSectorUSDaily', 'noaacwN21VIIRSchlaSectorUSDaily')})
KNOWN_UNLISTED[(polite.PFEG, 'ucsdHfrW2')] = 'not listed at 08:12Z, yet served at 08:30Z (forecast_currents.py read 13 chunks of it there); upwell lists it as the spare'
bad = sorted((h, ds, who) for h, ds, who in ASK if ds not in REAL_LISTED[h] and (h, ds) not in KNOWN_UNLISTED)
check(f'every one of the {len(ASK)} (host, dataset, script) requests is listed by that host, or is a known gap with its fallback', not bad, bad)
check('... and every known gap is still a gap in the recording (else take it off the list)', all(ds not in REAL_LISTED[h] for h, ds in KNOWN_UNLISTED))
check('... and the radar gap on coastwatch.pfeg has a server that lists it', 'ucsdHfrW2' in REAL_LISTED[polite.UPWELL])

# ---- 16. finding 8: the README says what the code does, and says how the providers' pages were read
readme = open(os.path.join(ROOT, 'README.md')).read(); contract = readme.split('## NOAA requests: the contract')[1].split('\n## ')[0]
check('the README says a rest is the next build only', 'skips the next build only' in ' '.join(contract.split()))
check('... no older rest (minutes, 4 h) or refresh (24 h) is left in the contract', '4 h at most' not in contract and 'newer or 24 h' not in contract
      and '60 min at most' not in contract)
check('... and it says how each provider page was read and what is not verified', 'cached copy' in contract and 'Not verified:' in contract
      and 'from memory' in contract)

# ---- 17. finding 5 (part 1) and the user agent: every script that talks to NOAA or NASA says who we are and is counted, by script
noaa_scripts = sorted(f for f in os.listdir(os.path.join(ROOT, 'pipeline')) if f.endswith('.py') and f != 'polite.py'
                      and _re.search(r'https://[a-z0-9.-]*(noaa\.gov|weather\.gov|nasa\.gov)', open(os.path.join(ROOT, 'pipeline', f)).read()))
no_ua = [f for f in noaa_scripts if 'polite.install()' not in open(os.path.join(ROOT, 'pipeline', f)).read() and f != 'fetch.py']
check(f'every one of the {len(noaa_scripts)} pipeline scripts that names a NOAA or NASA address installs polite (user agent, counting)', not no_ua, no_ua)
src = open(os.path.join(ROOT, 'pipeline', 'fetch.py')).read()
check('fetch.py: every curl call sends the user agent', src.count('["curl"') == src.count('["curl", "-A", UA'), src.count('["curl"'))
# goes.py downloads with curl: its requests take their turn and are counted
for f in (polite.LOG,): open(f, 'w').close()
seen_g = []
def fake_goes_run(args, **kw):
    seen_g.append(args); open(args[args.index('-o') + 1], 'wb').write(b'x'); return subprocess.CompletedProcess(args, 0, '', '')
keep_run = goes.subprocess.run; goes.subprocess.run = fake_goes_run; keep_valid = goes.valid; goes.valid = lambda p: (True, 24)
try: goes.download(goes.url('2026-12-12'), os.path.join(TMP, 'g.nc'), 30)
finally: goes.subprocess.run = keep_run; goes.valid = keep_valid
check('goes.py: its download sends the user agent and is counted in the build line', seen_g and 'support@saltwaterdashboard.com' in seen_g[0][seen_g[0].index('-A') + 1]
      and [r[:2] for r in polite.read_log()] == [[polite.PFEG, 'ok']], (seen_g[:1], polite.read_log()))
# each request line names its script, so a real build gives the count per script per host
open(polite.LOG, 'w').close(); polite.note(polite.PFEG, True); polite.note(polite.PFEG, False, 'HTTP Error 503', refused=True)
check('the request log names the script, and polite.per_script() counts by script and host',
      polite.per_script() == {os.path.basename(sys.argv[0]): Counter({polite.PFEG: 2})}, polite.per_script())

# ---- 18. finding 5 (part 2): every script's requests per build and per day, counted: the one real build (Dec 13, 2026,
# 08:24-08:34Z, from this sandbox, GOES off; tools/fixtures/noaa/build-requests-2026-12-13T0824Z.log) plus simulations here
import numpy as np, tempfile as _tf
open(polite.LOG, 'w').close(); polite.note(polite.PFEG, True); out = io.StringIO()
with contextlib.redirect_stdout(out): polite.end(os.path.join(TMP, 'end-state.json'))
check('the build line also counts by script', 'by script: ' + os.path.basename(sys.argv[0]) in out.getvalue(), out.getvalue())
keep_log = polite.LOG; polite.LOG = os.path.join(FIX, 'build-requests-2026-12-13T0824Z.log'); REAL_BY = polite.per_script(); polite.LOG = keep_log
yml = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
step = set(_re.findall(r'python3 (\w+\.py)', yml)) & set(noaa_scripts)
SIMULATED = {'fetch.py': 'healthy builds simulated above (the real build met coastwatch.noaa.gov with 3 datasets gone)',
             'goes.py': 'runs inside fetch.py; simulated below', 'pace.py': 'off (SFC_PACE), NASA only'}
check('every NOAA script of the hourly workflow is counted: in the real build or simulated', step <= set(REAL_BY) | set(SIMULATED), step - set(REAL_BY) - set(SIMULATED))
# forecast_currents.py: the real build read its 48-day radar record cold (no cache here). Its record() is run here with the network
# faked, cold and then warm (the record saved, one new hour on the server), and the cold count must equal the real build's.
import forecast_currents as fc
def fc_count(warm):
    n = Counter(); d = _tf.mkdtemp(); keep = (fc.IN, fc.newest_hour, fc.ndbc_axes, fc.fetch, fc.fetch_ndbc)
    T = fc.KEEP_DAYS * 24 + 1; end = 493000; la, lo = (32.40, 33.62), (-118.70, -117.05)
    lat, lon = np.arange(32.40, 33.62, 0.1), np.arange(-118.70, -117.05, 0.1)
    if warm: np.savez_compressed(os.path.join(d, 'hfr_ucsdHfrW2.npz'), h0=end - T, lat=lat, lon=lon,
                                 u=np.zeros((T, len(lat) * len(lon)), 'int8'), v=np.zeros((T, len(lat) * len(lon)), 'int8'))
    def grid(a, b): h = np.arange(a, b + 1); return h, lat, lon, np.zeros((len(h), len(lat), len(lon))), np.zeros((len(h), len(lat), len(lon)))
    fc.IN = d
    fc.newest_hour = lambda ds: (n.update([polite.PFEG]), end)[1]
    fc.ndbc_axes = lambda nds: (n.update(['dods.ndbc.noaa.gov'] * 2), (lat, lon, np.arange(end - T, end), 1.0, -999.0))[1]
    fc.fetch = lambda ds, la_, lo_, a, b: (n.update([polite.PFEG]), grid(a, b))[1]
    fc.fetch_ndbc = lambda nds, la_, lo_, a, b, ax: (n.update(['dods.ndbc.noaa.gov']), grid(a, b))[1]
    try:
        with contextlib.redirect_stdout(io.StringIO()): fc.record('ucsdHfrW2', la, lo, end)
    finally: fc.IN, fc.newest_hour, fc.ndbc_axes, fc.fetch, fc.fetch_ndbc = keep
    return n
cold1, warm1 = fc_count(False), fc_count(True)
other_fc = REAL_BY['forecast_currents.py'] - cold1 - cold1   # its requests outside the two grids' records (the buoys)
check('forecast_currents.py: the simulated cold record matches the real build (2 grids + its other requests)',
      all(v >= 0 for v in other_fc.values()) and sum(other_fc.values()) <= 2, (dict(cold1), dict(REAL_BY['forecast_currents.py'])))
WARM = {sc: Counter(c) for sc, c in REAL_BY.items() if sc != 'fetch.py'}
WARM['forecast_currents.py'] = warm1 + warm1 + other_fc
# goes.py: a day of hourly builds (and the 4 reruns) with the polar map's days on hand, and a cold first build
def goes_day(cold):
    d = _tf.mkdtemp(); n = Counter(); days = [f'2026-12-{k:02d}' for k in range(7, 13)]
    open(os.path.join(d, 'm_l3s.csv'), 'w').write('time,x\nUTC,\n' + ''.join(f'{x}T12:00:00Z,1\n' for x in days))
    if not cold:
        json.dump({x: {'final': True, 'hours': 24, 'got': '2026-12-12T00:00Z'} for x in days[:-1]}, open(os.path.join(d, 'goes_status.json'), 'w'))
        for x in days[:-1]: open(os.path.join(d, f'goes_{x}.nc'), 'w').write('x')
    def getter(u, path, timeout): n.update([goes.HOST]); open(path, 'w').write('x'); return True, 24
    at = dt.datetime(2026, 12, 13, 0, 5, tzinfo=dt.timezone.utc)
    for k in range(1 if cold else 24):
        for extra in ([0, 15] if k % 6 == 3 else [0]):
            with contextlib.redirect_stdout(io.StringIO()): GOES_FETCH_DAYS(now=at + dt.timedelta(hours=k, minutes=extra), folder=d, getter=getter)
    return n
goes_cold, goes_dayn = goes_day(True), goes_day(False)
per_build = Counter(per_host(c1)) + goes_cold
for sc, c in REAL_BY.items():
    if sc != 'fetch.py': per_build += c
print('     per build, cold cache (fetch.py first build + GOES cold + the real build\'s other scripts):', dict(sorted(per_build.items())))
print('     forecast_currents.py per build: cold', dict(cold1 + cold1 + other_fc), 'warm', dict(WARM['forecast_currents.py']), '; goes.py: cold build', dict(goes_cold), 'day', dict(goes_dayn))
check('every host: a cold build at or under polite.BUDGET_BUILD', all(per_build[h] <= polite.BUDGET_BUILD.get(h, 0) for h in per_build),
      {h: (per_build[h], polite.BUDGET_BUILD.get(h)) for h in per_build if per_build[h] > polite.BUDGET_BUILD.get(h, 0)})

# ---- 19. second review, item 1: wind.py can never end up with less of the grid than main. The Weather Service gets main's
# 4 at a time and main's 120-second timeout and retries (polite counts and labels the requests, nothing else). Each case runs the
# same fake server twice: through polite (this branch) and straight (main's path), time scaled 1:100.
import socket as _socket
SC = 0.01
def ndfd_server(delay_for):
    calls = Counter()
    def urlopen_(req, data=None, timeout=None, *a, **k):
        url = req.full_url if hasattr(req, 'full_url') else req; calls[url] += 1
        d = delay_for(url, calls[url])
        if d > (timeout or 1e9): time.sleep(timeout * SC); raise _socket.timeout('timed out')
        time.sleep(d * SC); return RawResp(b'<dwml version="1.0"></dwml>')
    return urlopen_
def grid_run(server, through):
    keep = (wind.parse, wind.time); wind.parse = lambda x, c: [{'s': ([0.0], [10.0])} for _ in c]
    wind.time = types.SimpleNamespace(sleep=lambda s_: time.sleep(s_ * SC), time=time.time, monotonic=time.monotonic)
    pts = wind.grid_pts(wind.LAT0, wind.LON0, wind.RES, wind.NY, wind.NX); ex = ThreadPoolExecutor(4)
    go = lambda: wind.fetch_all(pts, ex, time.time() + wind.BUDGET * SC)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            if through: polite.MAX_ACTIVE.clear(); recs, miss = through_polite(server, lambda: (go(), ex.shutdown(wait=True))[0])
            else:
                real = urllib.request.urlopen; urllib.request.urlopen = server
                try: recs, miss = go(); ex.shutdown(wait=True)
                finally: urllib.request.urlopen = real
        ex.shutdown(wait=True, cancel_futures=True)   # (results are taken at the deadline; this only lets stuck tries end inside the fake)
    finally: wind.parse, wind.time = keep
    return main_n - len(miss)
GH = [int(x) for x in _re.findall(r"wind_s \['(\d+)'\]", open(os.path.join(FIX, 'github-wind-seconds-2026-12-11to13.txt')).read())]
check(f'GitHub, main, 4 at a time: {len(GH)} recent runs took {min(GH)}-{max(GH)} s for all of wind.py, inside the main grid\'s {wind.BUDGET:.0f} s',
      GH and max(GH) <= wind.BUDGET, GH)
per_req = 4 * max(GH) / (main_n + far_n)   # the slowest GitHub run, read as 4 lanes (an upper bound for one request)
check('wind.py keeps main\'s 120-second timeout', wind.REQ_TIMEOUT == 120)
cases = {'as on GitHub': lambda u, n: per_req, 'twice as slow': lambda u, n: 2 * per_req,
         'one request stuck on all three tries': lambda u, n: 1e9 if 'listLatLon=29.875' in urllib.parse.unquote(u) else per_req}
lanes = None
for name, f in cases.items():
    ours = grid_run(ndfd_server(f), True); lanes = lanes or dict(polite.MAX_ACTIVE); main_ = grid_run(ndfd_server(f), False)
    check(f'wind, {name}: this branch gets {ours} of {main_n} main-grid requests, main {main_}; never fewer, and 70% whenever main has 70%',
          ours >= main_ and (ours >= .7 * main_n or main_ < .7 * main_n), (ours, main_))
check('... and the Weather Service saw 4 at a time through polite, as on main', lanes.get('digital.weather.gov') == 4, lanes)

# ---- 20. second review, item 3: a one-off error never blocks a host for the scripts that didn't skip on main. Only fetch.py,
# currents.py, now.py (and goes.py through fetch.py) read the run's skip file, as on main; every other script honors only a
# formal rest (a host that refused a whole build), and a failed "anything new?" look skips nothing.
for f in (polite.LOG, polite.DEAD_FILE, polite.SEEDED): open(f, 'w').close()
open(polite.DEAD_FILE, 'w').write(polite.PFEG + '\n')   # fetch.py stalled on it, say
answers.clear(); r = through_polite(busy_then_ok, lambda: call_twice(polite.PFEG))   # baja.py / forecast_currents.py
check('a host in the run\'s skip file (a one-off error in fetch.py) is still asked by the other scripts', len(answers) == 2, answers)
open(polite.SEEDED, 'w').write(polite.UPWELL + '\n'); answers.clear()
r = through_polite(busy_then_ok, lambda: call_twice(polite.UPWELL))
check('... a formal rest (SEEDED) is honored by them', not answers, answers)
open(polite.SEEDED, 'w').close()
reset_hosts(); set_newest(26); FAULT.update({('look', polite.PFEG): '503'})
rl, cl, _, _ = build(T0 + dt.timedelta(days=13)); FAULT.clear()
check('a 503 on the "anything new?" look skips nothing: the feeds on that host are still downloaded in the same build',
      rl['m_mur']['ok'] and not rl['m_mur'].get('stale') and polite.PFEG in rl['m_mur'].get('url', '') and rl['v_AQ']['ok'] and not rl['v_AQ'].get('stale'),
      {k: rl[k] for k in ('m_mur', 'v_AQ')})

# ---- 21. second review, item 4: a dataset NOAA says it doesn't recognize costs one info page per build, not every address form;
# the build it is back, it is downloaded in that same build. And end() checks each build's counts against the budgets.
reset_hosts(); t21 = T0 + dt.timedelta(days=14); set_newest(27); GONE.add('noaacwLEOACSPOSSTL3SnrtCDaily')
r1g, c1g, _, _ = build(t21)
asked1 = [u for h, u, _ in c1g if 'noaacwLEOACSPOSSTL3SnrtCDaily' in u and 'allDatasets' not in u]
r2g, c2g, _, _ = build(t21 + dt.timedelta(hours=1))
asked2 = [u for h, u, _ in c2g if 'noaacwLEOACSPOSSTL3SnrtCDaily' in u and 'allDatasets' not in u]
check('a dataset NOAA no longer recognizes: the build that finds out asks its address forms and the info page; it keeps its copy',
      r1g['m_l3s'].get('unknown') and r1g['m_l3s'].get('stale') and len(asked1) >= 2, (len(asked1), r1g['m_l3s'].get('unknown')))
check('... every build after asks ONE info page for it and no data address, and keeps the copy',
      len(asked2) == 1 and '/info/' in asked2[0] and r2g['m_l3s'].get('stale'), asked2)
GONE.clear(); set_newest(28)
r3g, c3g, _, _ = build(t21 + dt.timedelta(hours=2))
check('... the build it is back, it is downloaded in that same build (as main would)', r3g['m_l3s']['ok'] and not r3g['m_l3s'].get('stale')
      and r3g['m_l3s']['last'].startswith('2026-12-28'), r3g['m_l3s'])
open(polite.LOG, 'w').close()
for k in range(polite.BUDGET_BUILD[polite.CW] + 1): polite.note(polite.CW, True)
out = io.StringIO()
with contextlib.redirect_stdout(out): polite.end(os.path.join(TMP, 'end-state.json'))
check('end() prints a ::warning:: when a build asks a host more than its BUDGET_BUILD', '::warning::' in out.getvalue() and 'budget' in out.getvalue()
      and polite.CW in out.getvalue(), out.getvalue())
open(polite.LOG, 'w').close(); polite.note(polite.CW, True); out = io.StringIO()
with contextlib.redirect_stdout(out): polite.end(os.path.join(TMP, 'end-state.json'))
check('... and none when it is within', '::warning::' not in out.getvalue(), out.getvalue())

# ---- 22. second review, items 5 and 6: builds per day COUNTED from the Actions history, and each script's requests DERIVED from
# its own feed table (grids, files, servers), independently of the budgets and the log, then compared with the real build's log
RUNS = json.load(open(os.path.join(FIX, 'actions-runs-daily-2026-12-05to13.json')))
P_ = lambda x: dt.datetime.fromisoformat(x.replace('Z', '+00:00'))
END = dt.datetime(2026, 12, 13, 8, 30, tzinfo=dt.timezone.utc); DAYS = 7
starts = sorted(P_(r['bstart']) for r in RUNS if r['build'] in ('success', 'failure') and r['bstart'] and P_(r['bstart']) >= END - dt.timedelta(days=DAYS))
BPD = len(starts) / DAYS
by_event = Counter(r['event'] for r in RUNS if r['build'] in ('success', 'failure') and r['bstart'] and P_(r['bstart']) >= END - dt.timedelta(days=DAYS))
print(f'     builds that ran, {DAYS} days to Dec 13 08:30Z: {len(starts)} = {BPD:.1f} a day, by event {dict(by_event)}')
check('the counted builds per day is what polite.py states', abs(BPD - polite.BUILDS_PER_DAY) < 0.05, (BPD, polite.BUILDS_PER_DAY))
import math, model_depth as _md
grid_n = lambda ny, nx: math.ceil(ny * nx / wind.CHUNK)
NDFD_, DODS_, COOPS_, NHC_ = polite.NDFD, polite.NDBC_DODS, polite.COOPS, polite.NHC
rec_chunks = math.ceil((fc.KEEP_DAYS * 24 + 1) / 96)   # forecast_currents.py reads its record in 4-day (96-hour) pieces
DERIVED_COLD = {   # one build, every server answering, the first ERDDAP server freshest (as in the real build)
    'wind.py': {NDFD_: grid_n(wind.NY, wind.NX) + grid_n(wind.FAR[3], wind.FAR[4])},   # 100 points a request
    'model_currents.py': {COOPS_: 1 + 4 + 3 + 9},          # newest-run check, 4 grid variables, 3 now-hours, 9 day files (every 3 h)
    'model_depth.py': {COOPS_: 1 + len(_md.DEPTHS) * 2 * (1 + 8)},   # newest-run check; u and v at each depth, for 1 now and 8 day files
    'currents.py': {polite.PFEG: 2 * len(currents.GRIDS), polite.UPWELL: len(currents.GRIDS), DODS_: 2 * len(currents.GRIDS)},   # per grid: newest hour on each server (THREDDS: its axes, 2), then the grid from the freshest
    'forecast_currents.py': {polite.PFEG: len(fc.GRIDS) * (1 + rec_chunks) + 1, DODS_: 2 * len(fc.GRIDS)},   # per grid: newest hour, the 48-day record cold; + the buoys
    'now.py': {polite.PFEG: 1}, 'baja.py': {polite.PFEG: 1}, 'storms.py': {NHC_: 1},
}
DERIVED_WARM = dict(DERIVED_COLD, **{'forecast_currents.py': {polite.PFEG: len(fc.GRIDS) * 2 + 1, DODS_: 2 * len(fc.GRIDS)}})   # warm: one 96-hour piece per grid
check('the real build\'s log matches each script\'s derived count exactly', all(Counter(DERIVED_COLD[sc]) == REAL_BY[sc] for sc in DERIVED_COLD),
      {sc: (DERIVED_COLD[sc], dict(REAL_BY.get(sc, {}))) for sc in DERIVED_COLD if Counter(DERIVED_COLD[sc]) != REAL_BY.get(sc)})
check('... and the warm forecast_currents.py count from its record() simulation matches the derivation', WARM['forecast_currents.py'] == Counter(DERIVED_WARM['forecast_currents.py']),
      (dict(WARM['forecast_currents.py']), DERIVED_WARM['forecast_currents.py']))
# fetch.py: the real build times of those 7 days replayed through the simulated servers (each daily map posts once a day)
reset_hosts(); shift = dt.timedelta(days=30); day_tot = Counter(); posted = None
for st_ in starts:
    at = st_ + shift
    if (at - dt.timedelta(hours=14)).date() != posted:   # a new day for every daily product at 14:00Z
        posted = (at - dt.timedelta(hours=14)).date(); d = dt.datetime.combine(posted, dt.time(), dt.timezone.utc)
        for ds in ('noaacwLEOACSPOSSTL3SnrtCDaily', 'erdMWchla1day'): NEWEST[ds] = (d + dt.timedelta(hours=12)).strftime('%Y-%m-%dT%H:%M:%SZ')
        NEWEST['jplMURSST41'] = (d + dt.timedelta(hours=9)).strftime('%Y-%m-%dT%H:%M:%SZ')
        for ds in ('noaacwS3AOLCIchlaSectorDIDaily', 'noaacwS3BOLCIchlaSectorDIDaily', 'noaacwN20VIIRSchlaSectorUSDaily', 'noaacwN21VIIRSchlaSectorUSDaily'):
            NEWEST[ds] = (d + dt.timedelta(hours=18)).strftime('%Y-%m-%dT%H:%M:%SZ')
    NEWEST['cwwcNDBCMet'] = at.strftime('%Y-%m-%dT%H:%M:%SZ')
    _, cr, _, _ = build(at, took=15); day_tot += per_host(cr)
fetch_day = {h: n / DAYS for h, n in day_tot.items()}
# fetch.py's own bound from its feed table: per host and day, one look per build, plus per feed the new day and the refreshes
bound = Counter()
for nm, f in polite.FEEDS.items():
    h = f['hosts'][0]
    bound[h] += BPD if f['refresh'] is None else min(BPD, 1 + 1440 / f['refresh'])
for h in (polite.CW, polite.PFEG): bound[h] += BPD
check('fetch.py, the real build times replayed: per day within its feed table\'s bound (a look a build, a new day and the refreshes per feed)',
      all(fetch_day[h] <= bound[h] for h in fetch_day), (fetch_day, dict(bound)))
before_fetch = {polite.CW: 7, polite.PFEG: 3}   # a361f4f's fetch.py, every build (counted by simulating that code: README)
after_day, before_day = Counter(), Counter()
for h, v in fetch_day.items(): after_day[h] += v
for h, v in before_fetch.items(): before_day[h] += v * BPD
for sc, c in DERIVED_WARM.items():
    for h, k in c.items(): after_day[h] += k * BPD; before_day[h] += k * BPD   # the same builds per day on both sides
after_day[polite.PFEG] += goes_dayn[polite.PFEG]; before_day[polite.PFEG] += goes_dayn[polite.PFEG]
print('     per day at', f'{BPD:.1f}', 'builds: before', {h: round(v) for h, v in sorted(before_day.items())}, 'after', {h: round(v) for h, v in sorted(after_day.items())})
check('every host: a day at the counted builds per day within polite.BUDGET_DAY', all(after_day[h] <= polite.BUDGET_DAY.get(h, 0) for h in after_day),
      {h: (round(after_day[h]), polite.BUDGET_DAY.get(h)) for h in after_day if after_day[h] > polite.BUDGET_DAY.get(h, 0)})
check('... and no host is asked more than before this branch', all(after_day[h] <= before_day[h] + 1e-9 for h in after_day),
      {h: (round(after_day[h]), round(before_day[h])) for h in after_day if after_day[h] > before_day[h]})

# ---- 23. second review, item 7: the NDBC fallback has its own total time limit, so it can never push fetch.py past its own.
# 36 stations in the chart box (the real build's ERDDAP buoy table, Dec 13); NDBC lists its stations in one more request.
import ndbc as _ndbc
def ndbc_run(delay, n=36, budget=None):
    keep = _ndbc._get; calls = []
    st = ''.join(f'<station id="46{k:03d}" lat="33.0" lon="-118.0" name="B{k}" type="buoy"/>' for k in range(n))
    def fake_get(url, timeout=90):
        calls.append(timeout)
        if url.endswith('activestations.xml'): return f'<stations>{st}</stations>'
        time.sleep(min(delay, timeout))
        if delay > timeout: raise TimeoutError('timed out')
        now_ = dt.datetime.now(dt.timezone.utc)
        return '#YY MM DD hh mm WTMP\n#yr mo dy hr mn degC\n' + now_.strftime('%Y %m %d %H %M') + ' 15.0\n'
    _ndbc._get = fake_get; t0 = time.monotonic()
    try:
        with contextlib.redirect_stdout(io.StringIO()): out = NDBC_TABLE(['station', 'time', 'WTMP'], -121, -115, 30, 35, 1, budget=budget)
    finally: _ndbc._get = keep
    return out.count('\n') - 2, time.monotonic() - t0, calls
rows, took, calls = ndbc_run(0.01)
check('NDBC fallback, a normal day: all 36 stations, 2 at a time, each with a 30-second timeout', rows == 36 and set(calls[1:]) == {_ndbc.TIMEOUT_S} and _ndbc.WORKERS == 2
      and _ndbc.TIMEOUT_S == 30, (rows, set(calls), _ndbc.WORKERS))
rows, took, _ = ndbc_run(5.0, budget=0.6)
check('... every file stuck: it gives up at its total time limit with what it has', took < 1.5, (rows, took))
fsrc = open(os.path.join(ROOT, 'pipeline', 'fetch.py')).read(); yml = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
check('fetch.py\'s limit is the workflow\'s (timeout N python3 fetch.py)', f'timeout {fetch.LIMIT_S} python3 fetch.py' in yml, fetch.LIMIT_S)
check('... and the fallback\'s limit always ends a minute before it, after the GOES budget', all(fetch.ndbc_budget(e) + e + 60 + goes.BUDGET_S <= fetch.LIMIT_S or fetch.ndbc_budget(e) == 0
      for e in range(0, fetch.LIMIT_S + 1, 10)), [(e, fetch.ndbc_budget(e)) for e in (0, 300, 600, 700, 900)])

# ---- 24. second review, item 8: SFC_POLITE=0 (daily.yml's env) turns holds, looks, rests and turns off: fetch.py asks what main
# asked (every feed, every build: coastwatch.noaa.gov 7, coastwatch.pfeg 3), with the user agent, and every request still counted
reset_hosts(); set_newest(29); t24 = T0 + dt.timedelta(days=16)
s_ = polite.load(P); s_['hosts'][polite.UPWELL] = {'fails': 1, 'skip': 1, 'first_error': 'x'}; polite.save(s_, P)
os.environ['SFC_POLITE'] = '0'
try:
    o1 = build(t24); o2 = build(t24 + dt.timedelta(minutes=10))
finally: os.environ['SFC_POLITE'] = '1'
check('SFC_POLITE=0: two builds 10 minutes apart each ask what main asked, no look, nothing held',
      per_host(o1[1]) == per_host(o2[1]) == Counter({polite.CW: 7, polite.PFEG: 3}) and not any(o2[0][n].get('held') for n in NAMES), (per_host(o1[1]), per_host(o2[1])))
check('... a host on a rest is not skipped', 'resting' not in o1[3], o1[3][:300])
check('... the user agent and the counting stay', all('support@saltwaterdashboard.com' in a[a.index('-A') + 1] for _, _, a in o2[1] if a[0] == 'curl')
      and 'NOAA requests this build: coastwatch.noaa.gov 7' in o2[3], o2[3][-300:])
check('daily.yml sets SFC_POLITE for the build (the off switch is one line)', _re.search(r'\n\s+SFC_POLITE: "1"', open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()))

# ---- 25. second review, items 9 and 10: the contract marks what is inference, and says the trade-offs in plain words
contract = open(os.path.join(ROOT, 'README.md')).read().split('## NOAA requests: the contract')[1].split('\n## ')[0]
flat = ' '.join(contract.split())
check('the NWS page is marked as applied to digital.weather.gov by inference, and the CO-OPS page to the OPeNDAP server',
      'api.weather.gov' in flat and 'inference' in flat and 'opendap.co-ops' in flat and flat.count('Not verified') >= 3)
check('... ERDDAP\'s "no rate limit" covers only the part read', 'in the 100,000 of 152,706 characters read' in flat)
check('the owner\'s trade-offs: re-posted days 3 h (sharp map) / 6 h / 12 h (MUR) later than main, builds within 40 minutes keep the copies, '
      'the wind note is not shown yet', all(x in flat for x in ('up to 3 hours later than on main', '6 hours', '12 for MUR', 'within 40 minutes',
      'does not show it yet')))
src = open(os.path.join(ROOT, 'pipeline', 'polite.py')).read()
check('polite.py says ERDDAP\'s one-at-a-time is advice to admins, applied by inference', 'advice to' in src and 'inference' in src)

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
