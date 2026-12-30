#!/usr/bin/env python3
"""Every data request the live build makes says who we are (plans/ua-fix.md, Dec 15, 2026).

polite.UA carries support@saltwaterdashboard.com. This runs each pipeline script's fetch functions with the network faked
(urllib.request.urlopen, urllib's OpenerDirector.open, curl through subprocess.run; real sockets refuse) and checks that every
request to a data provider (NOAA with CoastWatch, NDBC, CO-OPS and NCEI, the Weather Service, NASA, CDIP, PacIOOS, HYCOM)
carries polite.UA. Plus static checks: no old agent strings, no remote file opened by netCDF4/xarray/pydap (which can't send our
agent), workflow curl calls to a provider carry -A. And fetch.py's one polite retry after a 403.

    python3 tools/test_user_agent.py [ignored]
"""
import contextlib, datetime as dt, io, os, re, socket, subprocess, sys, tempfile, time, urllib.error, urllib.parse, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PIPE = os.path.join(ROOT, 'pipeline')
TMP = tempfile.mkdtemp(prefix='scb-ua-')
os.environ.update(SFC_REQ_LOG=os.path.join(TMP, 'req.log'), SFC_DEAD_FILE=os.path.join(TMP, 'dead.txt'), SFC_USGS_WORK=os.path.join(TMP, 'usgs'), SFC_WCOFS_CACHE=os.path.join(TMP, 'wcofs'))
os.environ.pop('SFC_POLITE_HOLDS', None)

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-900:]))
    if not ok: fails.append(name)

PROVIDER = re.compile(r'(^|\.)(noaa\.gov|weather\.gov|nasa\.gov|ucsd\.edu|pacioos\.hawaii\.edu|hycom\.org)$')   # ucsd.edu: CDIP
is_provider = lambda host: bool(PROVIDER.search((host or '').lower()))

# ---------- the network, faked before any pipeline module is imported (polite.install() wraps whatever urlopen is then) ----------
SEEN = []   # (via, url, user agent, who)
WHO = ['?']
def blocked(*a, **k): raise ConnectionRefusedError('test: network blocked')
socket.create_connection = blocked
socket.socket.connect = lambda self, *a, **k: blocked()
def fake_urlopen(url, data=None, timeout=None, *a, **k):
    req = url if isinstance(url, urllib.request.Request) else urllib.request.Request(url)
    SEEN.append(('urllib', req.full_url, req.get_header('User-agent'), WHO[0]))
    raise urllib.error.URLError('test: network blocked')
urllib.request.urlopen = fake_urlopen
def fake_open(self, req, data=None, timeout=None):
    req = req if isinstance(req, urllib.request.Request) else urllib.request.Request(req)
    SEEN.append(('opener', req.full_url, req.get_header('User-agent'), WHO[0]))
    raise urllib.error.URLError('test: network blocked')
urllib.request.OpenerDirector.open = fake_open
REAL_RUN = subprocess.run
CURL_ANSWER = [lambda args: (22, 'curl: (22) The requested URL returned error: 400')]
def fake_run(args, *a, **k):
    if not (isinstance(args, (list, tuple)) and args and os.path.basename(str(args[0])) == 'curl'): return REAL_RUN(args, *a, **k)
    url = next((x for x in reversed(args) if str(x).startswith('http')), '')
    SEEN.append(('curl', url, args[args.index('-A') + 1] if '-A' in args else None, WHO[0]))
    rc, err = CURL_ANSWER[0](args)
    text = k.get('text') or k.get('universal_newlines')
    return subprocess.CompletedProcess(args, rc, '' if text else b'', err if text else err.encode())
subprocess.run = fake_run
time.sleep = lambda s: None

sys.path.insert(0, PIPE); sys.path.insert(0, os.path.join(ROOT, 'tools'))
os.makedirs(os.path.join(TMP, 'in'), exist_ok=True); os.chdir(TMP)
import polite
check('0. polite.UA names the app and support@saltwaterdashboard.com', 'support@saltwaterdashboard.com' in polite.UA and polite.UA.startswith('SaltwaterDashboard/'), polite.UA)

# ---------- 1. static: no old agent strings in the scripts the live build runs ----------
OLD = re.compile(r'SoCalFishCharts|SCB-SoCalBight|SCB SoCal Bight|SCB-pace|SCB/0\.|socal-fish-charts \(|socal-fish-charts spot check')
NOT_PROVIDERS = {'landings.py': 'fishing report sites (tools/test_v036.py pins their agent)', 'bait.py': 'a Google Sheet and bait barge pages',
                 'vendor_ocr.py': 'the npm registry (the screenshot reader)'}
wf_dir = os.path.join(ROOT, '.github', 'workflows')
wf = ''.join(open(os.path.join(wf_dir, f), encoding='utf-8').read() for f in sorted(os.listdir(wf_dir)))
scripts = sorted(f for f in os.listdir(PIPE) if f.endswith('.py'))
tools_run = sorted(set(re.findall(r'python3 (tools/\w+\.py)', wf)))
old_hits = [(f, m.group(0)) for f in scripts if f not in NOT_PROVIDERS for m in OLD.finditer(open(os.path.join(PIPE, f), encoding='utf-8').read())]
old_hits += [(t, m.group(0)) for t in tools_run + ['tools/spot_tops.py'] for m in OLD.finditer(open(os.path.join(ROOT, t), encoding='utf-8').read())]
check('1a. no old user agent string in pipeline/ (except the non-provider scripts) or the tools a workflow runs', not old_hits, old_hits)
lit = [(f, m.group(0)) for f in scripts if f not in NOT_PROVIDERS and f != 'polite.py'
       for m in re.finditer(r'''["']User-Agent["']\s*:\s*["'][^"']+["']|-A["']?\s*,\s*["'][^"']+["']|^UA\s*=\s*["']''',
                            open(os.path.join(PIPE, f), encoding='utf-8').read(), re.M)]
check('1b. no pipeline script hard-codes an agent of its own: each uses polite.UA', not lit, lit)
# Copernicus Marine's toolkit and three local fixture lines. Match the entire
# line in its own file before shortening any diagnostic for display.
SEA_LOCAL = {
    ('sea_height.py', 'return copernicusmarine.open_dataset(**request)'),
    ('test_sea_height.py', 'import xarray as xr'),
    ('test_sea_height.py', r'"def open_dataset(**kw):\n"'),
    ('test_sea_height.py', "call = Mock(return_value=xr.open_dataset(path, engine='scipy'))"),
}
# Copernicus Marine's toolkit and two local fixture lines. Match the entire
# line in its own file before shortening any diagnostic for display.
BAJA_LOCAL = {
    ('baja_color.py', 'return copernicusmarine.open_dataset(**request)'),
    ('test_baja_color.py', 'import xarray as xr'),
    ('test_baja_color.py', "get = Mock(return_value=xr.open_dataset(path, engine='scipy'))"),
}


def remote_read(f, line):
    l = line.strip()
    return (f, l) not in SEA_LOCAL and (f, l) not in BAJA_LOCAL and not l.startswith('#') and bool(re.search(r'\b(netCDF4|xarray|pydap)\b|open_dataset\(|\bDataset\(\s*["\']?https?', l))


remote_nc = [(f, l.strip()[:120]) for f in scripts if f != 'copernicus.py' for l in open(os.path.join(PIPE, f), encoding='utf-8')
             if remote_read(f, l)]
check('1c. OPeNDAP: no script opens a remote file with netCDF4, xarray or pydap (no way to send our agent); WCOFS is read as '
      'OPeNDAP ASCII through urllib (Copernicus Marine uses its own toolkit)', not remote_nc, remote_nc)
probe = 'xr.open_dataset("https://example.invalid/remote.nc")'
check('1c. both sea height files still reject another remote read, even after an allowed expression',
      all(remote_read(f, probe) and remote_read(f, line + '; ' + probe) for f, line in SEA_LOCAL))
check('1c. both Baja color files still reject another remote read, even after an allowed expression',
      all(remote_read(f, probe) and remote_read(f, line + '; ' + probe) for f, line in BAJA_LOCAL))
curl_wf = [l.strip()[:140] for l in wf.splitlines() if re.search(r'\bcurl\b', l) and re.search(r'https?://[^\s"]*(noaa\.gov|weather\.gov|nasa\.gov)', l) and ' -A ' not in l]
check('1d. no workflow curl call to a NOAA, NWS or NASA host without -A', not curl_wf, curl_wf)
mc = open(os.path.join(PIPE, 'model_currents.py'), encoding='utf-8').read()
check('1e. model_currents.py reads WCOFS through urllib (OPeNDAP .ascii and .das) and installs polite', 'polite.install()' in mc
      and '.ascii?' in mc and 'urllib.request.urlopen' in mc, '')

# ---------- 2. every fetch function, run with the network faked ----------
import importlib
NOW = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
def drive(who, fn):
    WHO[0] = who; n0 = len(SEEN); out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out): fn()
    except BaseException as e:  # noqa: BLE001
        if isinstance(e, KeyboardInterrupt): raise
    return SEEN[n0:]
mods = {}
for name in ('fetch', 'goes', 'currents', 'now', 'forecast_currents', 'model_currents', 'model_depth', 'wind', 'baja', 'storms', 'ndbc',
             'kelp', 'static_layers', 'places', 'make_base', 'usgs_depth', 'zones', 'pace', 'spot_tops'):
    WHO[0] = name
    try: mods[name] = importlib.import_module(name)
    except BaseException as e:  # noqa: BLE001
        check(f'2. {name} imports with the network faked', False, repr(e))
M = mods
F = M.get('fetch')
JOBS = []
if F:
    report = {}
    for g in F.GRID:
        JOBS.append((f'fetch.py {g[0]} ({g[1]})', lambda g=g: F.get(g[0], list(F.grid_urls(*g[1:])), report)))
    JOBS.append(('fetch.py m_buoy', lambda: F.get('m_buoy', list(F.buoy_urls()), report)))
    JOBS.append(('fetch.py info page', lambda: (F._known.clear(), F.dataset_known(next(F.grid_urls(*F.GRID[1][1:]))))))
if 'goes' in M: JOBS.append(('goes.py', lambda: M['goes'].download(M['goes'].url('2026-12-12'), os.path.join(TMP, 'g.nc'), 30)))
if 'currents' in M:
    for sv in M['currents'].SERVERS: JOBS.append((f'currents.py {sv}', lambda sv=sv: M['currents'].fetch(sv + '/griddap/ucsdHfrW6.csv?u', 5)))
if 'now' in M: JOBS.append(('now.py', lambda: M['now'].download()))
if 'forecast_currents' in M:
    fc = M['forecast_currents']
    JOBS.append(('forecast_currents.py ERDDAP', lambda: fc.get(fc.SERVERS[0] + '/griddap/ucsdHfrW6.csv?u', tries=1)))
    JOBS.append(('forecast_currents.py NDBC', lambda: fc.get('https://www.ndbc.noaa.gov/data/realtime2/46025.txt', tries=1)))
if 'model_currents' in M:
    JOBS.append(('model_currents.py WCOFS (OPeNDAP)', lambda: M['model_currents'].latest_run(NOW)))
if 'model_depth' in M: JOBS.append(('model_depth.py WCOFS (OPeNDAP)', lambda: M['model_depth'].fetch_one(NOW.strftime('%Y%m%d'), 'wcofs.t03z.x.regulargrid.f003.nc', 'u_eastward', 8)))
if 'wind' in M:
    W = M['wind']
    JOBS.append(('wind.py NWS', lambda: W.fetch([(33.0, -118.0)])))
    JOBS.append(('wind.py waves (PacIOOS, urllib and curl)', lambda: W.ww3([NOW, NOW + dt.timedelta(hours=3)])))
if 'baja' in M:
    JOBS.append(('baja.py MUR (ERDDAP)', lambda: M['baja'].sst()))
    JOBS.append(('baja.py HYCOM', lambda: M['baja'].get(M['baja'].HYCOM + '?var=water_u', tries=1)))
if 'storms' in M: JOBS.append(('storms.py', lambda: M['storms'].get(M['storms'].FEED, tries=1)))
if 'ndbc' in M: JOBS.append(('ndbc.py', lambda: M['ndbc'].stations(-121, -115, 29, 35)))
if 'kelp' in M: JOBS.append(('kelp.py NCEI', lambda: M['kelp'].http(M['kelp'].NOAA + '?f=image', tries=1)))
if 'static_layers' in M: JOBS.append(('static_layers.py', lambda: M['static_layers'].get(M['static_layers'].ENC + '/enc_coastal/MapServer/33/query', {'f': 'json'})))
if 'places' in M: JOBS.append(('places.py', lambda: M['places'].query('enc_approach/MapServer/147', '1=1', 'OBJNAM')))
if 'make_base' in M: JOBS.append(('make_base.py', lambda: M['make_base'].fetch_dem()))
if 'usgs_depth' in M: JOBS.append(('usgs_depth.py', lambda: M['usgs_depth'].http(M['usgs_depth'].NOAA + '?f=image', tries=1)))
if 'zones' in M: JOBS.append(('zones.py', lambda: M['zones'].fetch('PZZ740')))
if 'pace' in M:
    P = M['pace']
    JOBS.append(('pace.py login', lambda: P.get_token('u', 'p', P.default_http(), P.Clock(60))))
    JOBS.append(('pace.py catalog', lambda: P.search(NOW, P.default_http(), P.Clock(60))))
    JOBS.append(('pace.py download', lambda: P.download('https://obdaac-tea.earthdatacloud.nasa.gov/x.nc', os.path.join(TMP, 'p.nc'), 't', P.default_http(), P.Clock(60))))
if 'spot_tops' in M: JOBS.append(('tools/spot_tops.py', lambda: M['spot_tops'].grid(32.0, -118.0, 32.01, -117.99)))

silent, bad, asked = [], [], 0
for who, fn in JOBS:
    got = drive(who, fn)
    prov = [g for g in got if is_provider(urllib.parse.urlsplit(g[1]).hostname)]
    if not prov: silent.append(who)
    asked += len(prov)
    bad += [(who, g[0], urllib.parse.urlsplit(g[1]).hostname, g[2]) for g in prov if g[2] != polite.UA]
check(f'2a. each of the {len(JOBS)} fetch functions reached the (fake) network with a provider request', not silent, silent)
check(f'2b. all {asked} provider requests carry polite.UA with support@saltwaterdashboard.com (urllib, pace\'s opener and curl)', not bad and asked > 30, bad[:8])
ww = [g for g in SEEN if g[3].startswith('wind.py waves')]
check('2c. wind.py\'s wave step: urllib tries AND the curl try reach PacIOOS with polite.UA',
      {g[0] for g in ww} == {'urllib', 'curl'} and all(g[2] == polite.UA for g in ww), [(g[0], g[2]) for g in ww])
erd = {(urllib.parse.urlsplit(g[1]).hostname, g[3].split(' (')[-1].rstrip(')')) for g in SEEN if g[3].startswith('fetch.py ')}
check('2d. MUR, Aqua and every CoastWatch feed asked by fetch.py carry polite.UA (coastwatch.pfeg, upwell, coastwatch.noaa.gov)',
      {('coastwatch.pfeg.noaa.gov', 'jplMURSST41'), ('upwell.pfeg.noaa.gov', 'jplMURSST41'), ('coastwatch.pfeg.noaa.gov', 'erdMWchla1day'),
       ('coastwatch.noaa.gov', 'noaacwLEOACSPOSSTL3SnrtCDaily')} <= erd
      and all(g[2] == polite.UA for g in SEEN if g[3].startswith('fetch.py ')), sorted(erd)[:6])

# ---------- 3. fetch.py: one polite retry after an HTTP 403, 20 s later, once per host per build ----------
if F:
    waits = []; time.sleep = lambda s: waits.append(s)
    R403 = getattr(F, 'RETRY_403_S', 20)
    mur = next(g for g in F.GRID if g[0] == 'm_mur'); aq = next(g for g in F.GRID if g[0] == 'v_AQ')
    def reset():
        for p in (F.DEAD_FILE, polite.LOG):
            if os.path.exists(p): os.remove(p)
        F._known.clear(); F._polite_retried.clear() if hasattr(F, '_polite_retried') else None; waits.clear()
    def run_get(g):
        n0 = len(SEEN); WHO[0] = 'retry'; rep = {}
        with contextlib.redirect_stdout(io.StringIO()): ok = F.get(g[0], list(F.grid_urls(*g[1:])), rep)
        return ok, [x for x in SEEN[n0:] if '-w' not in x[1] and '/info/' not in x[1]]
    pfeg = lambda calls: [c for c in calls if urllib.parse.urlsplit(c[1]).hostname == 'coastwatch.pfeg.noaa.gov']
    # a 403 once, then the file: the build gets MUR from coastwatch.pfeg after one 20 s pause
    state = {'n': 0}
    def once_403(args):
        state['n'] += 1
        if state['n'] == 1: return 22, 'curl: (22) The requested URL returned error: 403'
        out = args[args.index('-o') + 1]
        open(out, 'w').write('time,latitude,longitude,analysed_sst\nUTC,degrees_north,degrees_east,degree_C\n'
                             + ''.join(f'2026-12-{d:02d}T09:00:00Z,33.0,-118.0,16.0\n' for d in range(8, 14)))
        return 0, ''
    reset(); CURL_ANSWER[0] = once_403
    ok, calls = run_get(mur)
    check('3a. a 403: the same address once more after 20 s, and the file arrives', ok and len(calls) == 2 and calls[0][1] == calls[1][1]
          and waits.count(R403) == 1 and R403 == 20, (ok, len(calls), waits))
    # 403 every time: two requests to that address, the host marked dead, the next feed skips it with no wait
    reset(); CURL_ANSWER[0] = lambda args: (22, 'curl: (22) The requested URL returned error: 403')
    ok, calls = run_get(mur)
    dead = open(F.DEAD_FILE).read().split() if os.path.exists(F.DEAD_FILE) else []
    check('3b. 403 twice: coastwatch.pfeg asked twice (never a burst: one 20 s pause per host; upwell, the second server, its own), then marked dead',
          not ok and len(pfeg(calls)) == 2 and waits == [R403, R403] and 'coastwatch.pfeg.noaa.gov' in dead, (len(pfeg(calls)), waits, dead))
    n_wait = len(waits); ok2, calls2 = run_get(aq)
    check('3c. ... the next feed (Aqua) skips coastwatch.pfeg with no request and no wait (one retry per host per build)',
          not pfeg(calls2) and len(waits) == n_wait, (len(pfeg(calls2)), waits))
    reset(); CURL_ANSWER[0] = lambda args: (22, 'curl: (22) The requested URL returned error: 400')
    ok, calls = run_get(mur)
    check('3d. no retry and no wait on a 400 (a bad query, not a refusal)', len(pfeg(calls)) == len([u for u in F.grid_urls(*mur[1:]) if urllib.parse.urlsplit(u).hostname == 'coastwatch.pfeg.noaa.gov'])
          and R403 not in waits, (len(pfeg(calls)), waits))
    reset(); CURL_ANSWER[0] = lambda args: (22, 'curl: (22) The requested URL returned error: 403'); F_BUDGET = F.BUDGET
    real_now = F.dt.datetime
    class Late(real_now):   # the file's budget nearly spent at the first answer: no room for the pause and a second try
        calls = 0
        @classmethod
        def now(cls, tz=None):
            Late.calls += 1; return real_now.now(tz) + dt.timedelta(seconds=0 if Late.calls == 1 else F_BUDGET - 45)
    F.dt.datetime = Late
    try: ok, calls = run_get(mur)
    finally: F.dt.datetime = real_now
    check('3e. no retry when the file\'s time budget can\'t hold the pause and another try', len(pfeg(calls)) == 1 and not waits, (len(pfeg(calls)), waits))
    CURL_ANSWER[0] = lambda args: (22, 'curl: (22) The requested URL returned error: 400')

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
