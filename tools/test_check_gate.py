"""v0.18.4: the publish gate (pipeline/check.py) refuses a temperature map whose buoy check is off by more than 1.5 °F.
The old limit of 3.0 let through a map built with one buoy stuck about 8 °F high.
And the past-day maps go out with the chart they belong to (offline: the live site is faked).   python3 tools/test_check_gate.py"""
import sys, os, json, copy
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import check
d = json.load(open(os.path.join(ROOT, 'web', 'data', 'app.json')))
miss = lambda x: [p for p in check.check_app(x, live=True) if 'accuracy check' in p]
fails = []
if miss(d): fails.append(f'today\'s map fails the accuracy gate: {miss(d)}')
for loo, want in ((1.4, False), (2.36, True), (0, True)):
    x = copy.deepcopy(d); x['stats']['loo'] = loo
    if bool(miss(x)) != want: fails.append(f'loo {loo}: gate {"failed" if miss(x) else "passed"}, expected {"fail" if want else "pass"}')
# the published grid against its buoys, read from the file the way the app reads it
import base64
pub = lambda x: [p for p in check.check_app(x, live=True) if 'published map' in p or 'sit on the published' in p]
if pub(d): fails.append(f"today's published map fails its buoy check: {pub(d)}")
def shifted(step):   # every temperature moved by step tenths of a degree
    x = copy.deepcopy(d); x.pop('temp15', None); b = bytearray(base64.b64decode(x['temp'][3:]))   # the old scale on its own; tools/test_temp_wide.py covers the wide one
    for i, v in enumerate(b):
        if v != 255: b[i] = max(0, min(254, v + step))
    x['temp'] = 't8:' + base64.b64encode(bytes(b)).decode(); return x
for step, want in ((3, False), (30, True), (-30, True)):
    if bool(pub(shifted(step))) != want: fails.append(f'grid moved {step / 10}°F: check {"failed" if pub(shifted(step)) else "passed"}, expected {"fail" if want else "pass"}')
x = copy.deepcopy(d); x.pop('temp15', None); g = x['grid']; b = base64.b64decode(x['temp'][3:]); rows = [b[j * g['nx']:(j + 1) * g['nx']] for j in range(g['ny'])]
x['temp'] = 't8:' + base64.b64encode(b''.join(reversed(rows))).decode()   # north and south swapped
if not pub(x): fails.append('grid flipped north to south passed the buoy check')
# the past-day maps (history.json) go out with the chart they belong to: when the live site's app.json goes out again, so does its history.json
import contextlib, datetime as dt, io, tempfile
from unittest.mock import MagicMock, patch
raws = {n: open(os.path.join(ROOT, 'tools', 'fixtures', 'data-2026-12-11', n), 'rb').read() for n in ('app.json', 'history.json')}
APP, HIST = (json.loads(raws[n]) for n in ('app.json', 'history.json')); BUILT = dt.datetime.fromisoformat(APP['built'].replace('Z', '+00:00'))
if APP['built'] != HIST['built']: fails.append('the saved app.json and history.json are not from one build')
pack = lambda x: json.dumps(x, separators=(',', ':')).encode()
NEXT = (BUILT + dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%MZ'); GOOD = pack({**APP, 'built': NEXT}); REFUSED = pack({**APP, 'built': NEXT, 'stats': {**APP['stats'], 'loo': 2.36}})
OWN = pack({**HIST, 'built': NEXT})   # the past days this run built
def gate(app, own=None, failed=False, live=raws['history.json'], live_app=raws['app.json'], lane='full', hours=1, args=(), full_disk=False):
    """check.py's main() with the live site faked: (history.json as it goes out or None, times it was asked for, its warnings, exit code, app.json as it goes out)"""
    asked, said, cwd, code = [], io.StringIO(), os.getcwd(), 0
    def site(name): asked.append(name); return {'app.json': live_app, 'history.json': live}.get(name)
    def opener(path, mode='r', *a, **k):   # a disk that fills up halfway through the file
        f = open(path, mode, *a, **k)
        if full_disk and 'w' in mode and os.path.basename(str(path)).startswith('history.json'):
            real = f.write
            def half(b): real(b[:len(b) // 2]); f.flush(); raise OSError(28, 'No space left on device')
            f = MagicMock(wraps=f); f.write = half; f.__enter__.return_value = f; f.__exit__.side_effect = lambda *e: f.close()
        return f
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(f'{t}/pipeline'); os.makedirs(f'{t}/web/data'); data = f'{t}/web/data'
        open(f'{data}/app.json', 'wb').write(app)
        if own is not None: open(f'{data}/history.json', 'wb').write(own)
        if failed: open(f'{t}/pipeline/build_failed', 'w').close()
        os.chdir(f'{t}/pipeline')
        try:
            with patch.object(check, 'live_copy', site), patch.object(check, 'NOW', BUILT + dt.timedelta(hours=hours)), patch.object(check, 'open', opener, create=True), \
                 patch.object(sys, 'argv', ['check.py', *args]), patch.dict(os.environ, {'SFC_LANE': lane, 'GITHUB_ACTIONS': 'true'}), contextlib.redirect_stdout(said):
                try: check.main()
                except SystemExit as e: code = e.code
        finally: os.chdir(cwd)
        extra = set(os.listdir(data)) - {'app.json', 'history.json'}
        if extra: fails.append(f'left behind in web/data: {extra}')
        out = open(f'{data}/history.json', 'rb').read() if os.path.exists(f'{data}/history.json') else None
        return out, asked.count('history.json'), [l for l in said.getvalue().splitlines() if l.startswith('::warning::') and 'history.json' in l], code, open(f'{data}/app.json', 'rb').read()
def ck(name, ok, got=''):
    if not ok: fails.append(f'{name}: {str(got)[:300]}')
short = lambda r: (r[0] and len(r[0]), *r[1:4])
LIVE = raws['history.json']
r = gate(raws['app.json'], failed=True); ck('the build failed: the live past days go out with the live chart', r[0] == LIVE and r[1:4] == (1, [], 0), short(r))
r = gate(raws['app.json'], own=OWN, failed=True); ck('the build failed after it wrote its own past days: the live ones go out', r[0] == LIVE and r[1:4] == (1, [], 0), short(r))
r = gate(GOOD, own=OWN, failed=True); ck('the build failed late and the live chart couldn\'t be copied, so this run\'s own chart goes out: its own past days stay', r[0] == OWN and r[4] == GOOD and r[1:4] == (0, [], 0), short(r))
SAME = pack({**HIST, 'days': HIST['days'][:1]}); r = gate(pack({**APP, 'stats': {**APP['stats'], 'loo': 2.36}}), own=SAME); ck('a refused build from the same minute as the live chart: still the live past days', r[4] == raws['app.json'] and r[0] == LIVE and r[1:4] == (1, [], 0), short(r))
r = gate(raws['app.json'], failed=True, hours=7); ck('the build failed and the live chart is over 6 hours old: the same', r[0] == LIVE and r[1:4] == (1, [], 0), short(r))
r = gate(REFUSED, own=OWN); ck('the gate refused the new chart: the past days are the live ones, not the refused build\'s', r[4] == raws['app.json'] and r[0] == LIVE and r[1:4] == (1, [], 0), short(r))
for what, live in (('not to be had', None), ('empty', b''), ('cut short', LIVE[:len(LIVE) // 2]), ('a web page', b'<html>404</html>'), ('not UTF-8', b'\xff\xfe\x00'), ('a list', b'[]'), ('without days', pack({**HIST, 'days': []})),
                   ('days not a list', pack({**HIST, 'days': 6})), ('from another build', pack({**HIST, 'built': '2026-12-10T19:35Z'}))):
    for how, r in (('the build failed', gate(raws['app.json'], own=OWN, failed=True, live=live)), ('the gate refused the chart', gate(REFUSED, own=OWN, live=live))):
        ck(f'{how}, the live past days are {what}: left out, one warning, the build goes on', r[0] is None and r[1] == 1 and len(r[2]) == 1 and r[3] == 0, short(r))
r = gate(REFUSED, own=OWN, full_disk=True); ck('half a file is never left', r[0] is None and len(r[2]) == 1 and r[3] == 0, short(r))
r = gate(GOOD, own=OWN); ck('a good build: its own files, byte for byte, and nothing asked', r[0] == OWN and r[4] == GOOD and r[1:4] == (0, [], 0), short(r))
r = gate(REFUSED, own=OWN, args=('--dry',)); ck('--dry changes nothing', r[0] == OWN and r[4] == REFUSED and r[1] == 0, short(r))
r = gate(REFUSED, own=OWN, live_app=None); ck('no good chart at all: the build stops, as before', r[1] == 0 and r[3] == 1, short(r))
for lane in ('quick', 'hourly'):   # lanes.py carried both files already, or found that the live site has no history.json
    for own in (LIVE, None):
        r = gate(raws['app.json'], own=own, lane=lane, hours=7); ck(f'{lane} lane: what lanes.py carried stays, not asked for again', r[0] == own and r[4] == raws['app.json'] and r[1:4] == (0, [], 0), short(r))
# An old chart never stops the rest (Dec 28, 2026, plans/old-chart.md): past ten days without a new satellite day the live chart was refused, and buoys, wind and fish counts stopped with it
FIX = os.path.join(ROOT, 'tools', 'fixtures', 'data-2026-12-11'); day = lambda n: (BUILT - dt.timedelta(days=n)).strftime('%Y-%m-%d')
def aged(n, **more):   # a chart like the live one whose newest satellite day is n days before the update
    move = (dt.date.fromisoformat(APP['sdays'][-1]) - dt.date.fromisoformat(day(n))).days
    return {**APP, 'sdays': [(dt.date.fromisoformat(x) - dt.timedelta(days=move)).isoformat() for x in APP['sdays']], 'built': (BUILT - dt.timedelta(days=n - 2)).strftime('%Y-%m-%dT%H:%MZ'), **more}
def rest(app, live_app, lane='full', failed=False, now=None):
    """check.py's main() on an update with buoy readings beside the chart: (exit code, the chart as it goes out, the buoys as they go out or None, the log, gate_kept_app made)"""
    said, cwd, code = io.StringIO(), os.getcwd(), 0; now = now or pack({**json.load(open(f'{FIX}/now.json')), 'built': BUILT.isoformat()})
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(f'{t}/pipeline'); os.makedirs(f'{t}/web/data')
        for n, b in (('app.json', app), ('now.json', now)): open(f'{t}/web/data/{n}', 'wb').write(b)
        if failed: open(f'{t}/pipeline/build_failed', 'w').close()
        os.chdir(f'{t}/pipeline')
        try:
            with patch.object(check, 'live_copy', lambda n: {'app.json': live_app}.get(n)), patch.object(check, 'NOW', BUILT), patch.object(sys, 'argv', ['check.py']), \
                 patch.dict(os.environ, {'SFC_LANE': lane, 'GITHUB_ACTIONS': 'true'}), contextlib.redirect_stdout(said):
                try: check.main()
                except SystemExit as e: code = e.code
        finally: os.chdir(cwd)
        b = f'{t}/web/data/now.json'; return code, open(f'{t}/web/data/app.json', 'rb').read(), open(b, 'rb').read() if os.path.exists(b) else None, said.getvalue(), os.path.exists(f'{t}/pipeline/gate_kept_app'), now
brief = lambda r: (r[0], len(r[1]), r[2] and len(r[2]), r[3][-300:])
for n in (9, 11, 12, 40):
    old = pack(aged(n))
    for how, a in (('the build failed', dict(app=old, failed=True)), ('the new chart was refused', dict(app=REFUSED)), ('an hourly update', dict(app=old, lane='hourly')), ('a buoys-only update', dict(app=old, lane='quick'))):
        r = rest(live_app=old, **a); ck(f'{how}, the live chart is {n} days old: it goes out byte for byte and the buoys with it', r[0] == 0 and r[1] == old and r[2] == r[5] and r[4], brief(r))
        told = [l for l in r[3].splitlines() if l.startswith('::warning::') and day(n) in l and 'days old' in l]; ck(f'{how}, {n} days old: past ten days one warning names the chart\'s day', len(told) == (n > 10), told)
for what, live in (('not to be had', None), ('cut short', pack(aged(12))[:9000]), ('a web page', b'<html>404</html>'), ('missing half its grid', pack(aged(12, temp=APP['temp'][:4003]))), ('without a satellite day', pack(aged(12, sdays=[]))),
                   ('from an impossible day', pack(aged(12, sdays=['soon']))), ('off its buoys', pack(aged(12, stats={**APP['stats'], 'loo': 2.36})))):
    r = rest(pack(aged(12)), live, failed=True); ck(f'the live chart is {what}: still nothing is published', r[0] == 1, brief(r))
r = rest(pack(aged(8, built=BUILT.strftime('%Y-%m-%dT%H:%MZ'))), pack(aged(3))); ck('a new chart is still held to 7 days', r[0] == 0 and r[1] == pack(aged(3)) and r[4], brief(r))
blend = lambda n: pack(aged(n, sdays=[], stats={**{k: v for k, v in APP['stats'].items() if k != 'fromSharp'}, 'src': 'blend', 'blendDay': day(n)}, brk=[]))
r = rest(blend(12), blend(12), failed=True); ck('a chart from the blend alone, 12 days old: the same', r[0] == 0 and r[1] == blend(12) and r[2] == r[5], brief(r))
print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
