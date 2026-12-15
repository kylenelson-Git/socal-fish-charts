#!/usr/bin/env python3
"""WCOFS asked once a day, not every build (plans/wcofs-cache.md, Dec 15, 2026). pipeline/wcofs_cache.py with
model_currents.py and model_depth.py, run against a fake NOAA OPeNDAP server (urllib faked; no network).

Checks: no request when the cache holds the newest run and the hours asked; a fetch when a newer run appears; recovery from a
corrupt, cut-short or missing cache; currents.json byte-identical to a fresh fetch; the requests per build and per day drop.

    python3 tools/test_wcofs_cache.py [ignored]
"""
import contextlib, datetime as dt, io, json, math, os, re, shutil, socket, sys, tempfile, time, types, urllib.error, urllib.parse, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
TMP = tempfile.mkdtemp(prefix='scb-wcofs-')
CACHE = os.path.join(TMP, 'cache')
os.environ.update(SFC_REQ_LOG=os.path.join(TMP, 'req.log'), SFC_DEAD_FILE=os.path.join(TMP, 'dead.txt'), SFC_WCOFS_CACHE=CACHE)

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-900:]))
    if not ok: fails.append(name)

# ---------- the fake NOAA OPeNDAP server (installed before polite wraps urlopen) ----------
RUNS = set()        # the runs the server has ("YYYYMMDD")
REQ = []            # every request's URL
BROKEN = set()      # file names whose answer is an error page (HTTP 200, not data) this build
def blocked(*a, **k): raise ConnectionRefusedError('test: network blocked')
socket.create_connection = blocked
class Resp:
    def __init__(self, b): self.b = b
    def read(self, n=-1): b, self.b = self.b, b''; return b
    def __enter__(self): return self
    def __exit__(self, *a): return False
def val(seed, j, i): return round(0.3 * math.sin(0.07 * j + 0.05 * i + seed) + 0.05 * math.cos(seed * 1.7 + j * 0.01), 4)
def table(name, nj, ni, seed, tail=''):
    rows = [f'{name}.{name}[1][{nj}][{ni}]']
    for j in range(nj): rows.append(f'[0][{j}], ' + ', '.join(str(val(seed, j, i)) for i in range(ni)))
    return '\n'.join(rows) + '\n' + tail
def server(url):
    REQ.append(url)
    m = re.search(r'/MODELS/(\d{4})/(\d\d)/(\d\d)/(wcofs\.t03z\.(\d{8})\.[\w.]+?\.nc)\.(das|ascii)\??(.*)$', url)
    if not m or m.group(5) not in RUNS: raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)
    run, fn, kind, q = m.group(5), m.group(4), m.group(6), urllib.parse.unquote(m.group(7))
    if kind == 'das': return b'Attributes {\n}\n'
    if fn in BROKEN: return b'Error {\n    code = 500;\n    message = "busy";\n};\n'
    seed = (int(run) % 97) * 0.37 + sum(map(ord, fn)) * 0.013
    out = ['Dataset {\n} x;\n---------------------------------------------\n']
    for part in q.split(','):
        name = part.split('[')[0]
        dims = [tuple(int(x) for x in d.split(':')) if ':' in d else (int(d), 1, int(d)) for d in re.findall(r'\[([\d:]+)\]', part)]
        a, s, b = dims[-2]; nj = (b - a) // s + 1; a, s, b = dims[-1]; ni = (b - a) // s + 1
        if name == 'lat_rho': out.append('\n'.join([f'{name}[{nj}][{ni}]'] + [f'[{j}], ' + ', '.join(str(round(29.8 + 4.8 * j / (nj - 1), 5)) for _ in range(ni)) for j in range(nj)]) + '\n')
        elif name == 'lon_rho': out.append('\n'.join([f'{name}[{nj}][{ni}]'] + [f'[{j}], ' + ', '.join(str(round(-120.9 + 5.6 * i / (ni - 1), 5)) for i in range(ni)) for j in range(nj)]) + '\n')
        elif name == 'mask_rho': out.append('\n'.join([f'{name}[{nj}][{ni}]'] + [f'[{j}], ' + ', '.join('1.0' for _ in range(ni)) for j in range(nj)]) + '\n')
        elif name == 'angle': out.append('\n'.join([f'{name}[{nj}][{ni}]'] + [f'[{j}], ' + ', '.join('0.0' for _ in range(ni)) for j in range(nj)]) + '\n')
        else: out.append(table(name, nj, ni, seed + (0.5 if name.startswith('v') else 0) + (dims[1][0] * 0.11 if len(dims) == 4 else 0)))
    return ''.join(out).encode()
def fake_urlopen(url, data=None, timeout=None, *a, **k):
    u = url.full_url if isinstance(url, urllib.request.Request) else url
    return Resp(server(u))
urllib.request.urlopen = fake_urlopen
time.sleep = lambda s: None

sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
WORK = os.path.join(TMP, 'pipeline'); os.makedirs(WORK); os.makedirs(os.path.join(TMP, 'web', 'data')); os.chdir(WORK)
import model_currents as MC, model_depth as MD
try: import wcofs_cache as WC
except ImportError: WC = None
check('0. pipeline/wcofs_cache.py exists', WC is not None)

class Clock:   # model_currents' and model_depth's dt, with a fixed "now"
    def __init__(self): self.now = None
    def install(self, t):
        self.now = t; real = dt.datetime; clock = self
        class D(real):
            @classmethod
            def now(cls, tz=None): return clock.now
        shim = types.SimpleNamespace(datetime=D, timezone=dt.timezone, timedelta=dt.timedelta)
        MC.dt = shim; MD.dt = shim
CLOCK = Clock()
OUT = os.path.join(TMP, 'web', 'data', 'currents.json')
def build(at, cache=CACHE):
    """One build's two WCOFS steps at time `at`: (requests made, currents.json bytes, printed lines)."""
    os.environ['SFC_WCOFS_CACHE'] = cache; CLOCK.install(at)
    json.dump({'grids': []}, open(OUT, 'w')); n0 = len(REQ); out = io.StringIO()
    with contextlib.redirect_stdout(out): MC.main(); MD.main()
    return REQ[n0:], open(OUT, 'rb').read(), out.getvalue()
fresh_n = [0]
def fresh(at):
    """The same build with the cache off: what the build fetched before the cache."""
    r = build(at, 'off'); fresh_n[0] += 1; return r

T = dt.datetime(2026, 12, 15, 10, 0, tzinfo=dt.timezone.utc)
RUNS.update({'20261214', '20261215'})
f1, o1, log1 = fresh(T)
check('1. the fake server serves a whole build (both steps write their grids)', b'"model"' in o1 and b'model 200 ft' in o1 and 'unavailable' not in log1, log1[-400:])
r1, b1, _ = build(T)
check('2a. first build, empty cache: asks NOAA for the same addresses as before, each once (the depth step\'s "now" file was asked twice)', set(r1) == set(f1) and len(r1) == len(set(r1)) < len(f1), (len(r1), len(f1)))
check('2b. ... and its currents.json is byte-identical to a fresh fetch', b1 == o1)
r2, b2, _ = build(T)
check('3a. the next build, same hour, cache holding the newest run: NO request at all (not even "is there a run?")', r2 == [], r2[:3])
check('3b. ... byte-identical to a fresh fetch', b2 == o1)
T2 = T + dt.timedelta(hours=1)
f3, o3, _ = fresh(T2); r3, b3, _ = build(T2)
check('4a. an hour later: only addresses no earlier build of this run asked (new hours; the 3-hourly day files shift with the hour), under a quarter of a fresh build',
      0 < len(r3) <= len(f3) // 4 and not set(r3) & set(r1) and all('.ascii?' in u for u in r3), [u.split('/')[-1][:60] for u in r3])
check('4b. ... byte-identical to a fresh fetch at that hour', b3 == o3)
print(f'     requests per build: fresh {len(f3)}, with the cache {len(r3)} (the next hour); {len(r2)} (the same hour)')

# a newer run: before it can exist, it isn't asked for; once it posts, it's found and fetched; the old run's folder goes
T4 = dt.datetime(2026, 12, 16, 2, 0, tzinfo=dt.timezone.utc)
r4, b4, _ = build(T4)
check('5a. Dec 16 02Z (before the 03z run): no "is there a run?" request; yesterday\'s run is used from the cache where it can be',
      not any(u.endswith('.das') for u in r4) and b4 == fresh(T4)[1], [u.split('/')[-1][:60] for u in r4][:4])
T5 = dt.datetime(2026, 12, 16, 5, 0, tzinfo=dt.timezone.utc)
r5a, b5a, _ = build(T5)
check('5b. 05Z, the new run not posted yet: one "is there a run?" request per WCOFS step (as before), the cached run used', sum(u.endswith('.das') for u in r5a) == 2
      and not any('.20261216.' in u and '.ascii?' in u for u in r5a) and b5a == fresh(T5)[1], [u.split('/')[-1][:60] for u in r5a][:4])
RUNS.add('20261216')
r5, b5, _ = build(T5)
f5, o5, _ = fresh(T5)
check('5c. once the newer run appears, the next build finds it and fetches it', any('20261216' in u and u.endswith('.das') for u in r5)
      and any('.20261216.' in u and '.ascii?' in u for u in r5) and b'2026-12-16T03Z' in b5, [u.split('/')[-1][:60] for u in r5][:4])
check('5d. ... byte-identical to a fresh fetch, and only the newest run is kept on disk', b5 == o5 and sorted(os.listdir(CACHE)) == ['20261216'], sorted(os.listdir(CACHE)))
r6, _, _ = build(T5)
check('5e. ... and the build after asks nothing', r6 == [], r6[:3])

# recovery
files = [os.path.join(CACHE, '20261216', f) for f in sorted(os.listdir(os.path.join(CACHE, '20261216'))) if f.endswith('.txt')]
raw = open(files[0], 'rb').read(); open(files[0], 'wb').write(raw[:-40] + b'9' * 40)   # changed on disk
open(files[1], 'wb').write(open(files[1], 'rb').read()[:200])                              # cut short
open(files[2], 'wb').write(b'')                                                            # empty
r7, b7, _ = build(T5)
check('6a. corrupt, cut-short and empty answers are each asked again (3 requests), and the output is byte-identical',
      len(r7) == 3 and b7 == o5, (len(r7), b7 == o5))
shutil.rmtree(CACHE)
r8, b8, _ = build(T5)
check('6b. cache folder missing: a full fetch, as fresh, byte-identical', set(r8) == set(f5) and b8 == o5, (len(r8), len(f5)))
bn = MC.fname('20261216', dt.datetime(2026, 12, 16, 3, tzinfo=dt.timezone.utc), T5 - dt.timedelta(hours=1)); BROKEN.add(bn)
shutil.rmtree(CACHE); r9, b9, l9 = build(T5); BROKEN.clear()
r10, b10, _ = build(T5)
check('6c. an error page (HTTP 200, not data) is never kept: the next build asks for it again',
      'unavailable' in l9 and any(bn in u for u in r10), (len(r10), l9[-200:]))
check('6d. ... and that build is byte-identical to a fresh fetch', b10 == o5)
os.environ['SFC_WCOFS_CACHE'] = 'off'
r11, b11, _ = build(T5, 'off')
check('6e. SFC_WCOFS_CACHE=off: every build asks everything, as before', sorted(r11) == sorted(f5) and b11 == o5, (len(r11), len(f5)))

# a day of builds: the request count per day, cache against none
RUNS.add('20261217'); shutil.rmtree(CACHE, ignore_errors=True)
day = [dt.datetime(2026, 12, 17, h, 10, tzinfo=dt.timezone.utc) for h in range(0, 24, 3)]   # every 3 hours (the test's time; hourly saves more)
day_cached = day_fresh = 0
for t in day:
    day_cached += len(build(t)[0])
    day_fresh += len(build(t, 'off')[0])
drop = 1 - day_cached / day_fresh
print(f'     a day of builds every 3 hours: {day_fresh} WCOFS requests without the cache, {day_cached} with it ({drop:.0%} fewer)')
check('7. the WCOFS requests per day drop by more than half (builds every 3 hours)', drop > 0.5, (day_fresh, day_cached))

# cleanup touches only the cache's own run folders; truncated answers are never kept
C2 = os.path.join(TMP, 'cache2'); shutil.rmtree(C2, ignore_errors=True); os.environ['SFC_WCOFS_CACHE'] = C2
os.makedirs(os.path.join(C2, '20261201')); open(os.path.join(C2, '20261201', 'run.ok'), 'w').write('x')
for name in ('20261202', 'photos', '20261201x'):   # not ours: an 8-digit folder holding someone's file, and other names
    os.makedirs(os.path.join(C2, name)); open(os.path.join(C2, name, 'mine.txt'), 'w').write('keep')
WC.found('20261217')
left = sorted(os.listdir(C2))
check("8a. cleanup removes only the cache's own older run folder, never unrelated folders or files (even 8-digit ones)",
      '20261201' not in left and {'photos', '20261201x', '20261202'} <= set(left) and os.path.isfile(os.path.join(C2, '20261202', 'mine.txt')), left)
U = 'https://x/MODELS/2026/12/17/wcofs.t03z.20261217.regulargrid.f003.nc.ascii?u_eastward[0:1:0][0:1:0][0:1:2][0:1:3]'
full = 'u_eastward.u_eastward[1][1][3][4]\n' + '\n'.join(f'[0][0][{j}], 0.1, 0.2, 0.3, 0.4' for j in range(3)) + '\n'
cut = 'u_eastward.u_eastward[1][1][3][4]\n' + '\n'.join(f'[0][0][{j}], 0.1, 0.2, 0.3, 0.4' for j in range(2)) + '\n'
cutrow = full.rsplit(',', 2)[0]
check('8b. a complete answer is kept', WC.write(U, full) and WC.read(U) == full)
for n, t in (('rows missing', cut), ('last row cut mid-line', cutrow), ('header grid smaller than asked', full.replace('[3][4]', '[2][4]'))):
    shutil.rmtree(C2, ignore_errors=True)
    check(f'8c. a truncated answer ({n}) is not cached', WC.write(U, t) is False and WC.read(U) is None, n)


print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
