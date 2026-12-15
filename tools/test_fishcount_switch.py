"""The fish counts switch (Kyle, Dec 15: "a one-place switch to pause automated reading of sportboat fish counts ... Off = no requests
to those sites; the app keeps showing the last counts with their date and says they're paused, with no errors"). plans/fishcount-switch.md.

The switch is SFC_FISH_COUNTS in .github/workflows/daily.yml ("1" on, "0" off; not set means on). No network: every request goes
through a fake HTTP layer that serves our live copy and two made-up count pages, and records what was asked for.

  - off: zero requests to the count sites (not even robots.txt), the last published counts go out unchanged with "paused": true,
    check.py accepts them however old they are, and --probe asks nothing either
  - on (and not set): the sites are read as before and the file has no "paused"; a paused live copy is never reused by the 2-hour pace
  - daily.yml has the switch, on

    python3 tools/test_fishcount_switch.py
"""
import contextlib, copy, io, json, os, re, sys, tempfile, urllib.error

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import landings, check as gate, throttle

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-800:]))
    if not ok: fails.append(name)

COUNT_HOSTS = re.compile(r'(sandiegofishreports|socalfishreports|fishreports|sportfishingreport|976-tuna)\.', re.I)
OLD = json.load(open(os.path.join(ROOT, 'tools', 'fixtures', 'data-2026-12-11', 'landings.json'), encoding='utf-8'))
OLD['built'] = '2026-12-01T19:42:09+00:00'     # two weeks old: a pause outlasts every age limit
PAGE = ('<html><head><title>Fish Counts for December 14, 2026</title></head><body><h1>Fish Counts for December 14, 2026</h1><table>'
        '<tr><td><a href="/charter_boats/x">Daily Double</a> <a href="/landings/hm">H&amp;M Landing</a> San Diego, CA</td>'
        '<td>1/2 Day AM 30 Anglers</td><td>12 Calico Bass, 40 Calico Bass Released</td></tr></table></body></html>')


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def run(env, live, argv=()):
    """landings.main() with SFC_FISH_COUNTS=env (None: not set) and `live` as the copy on our live site (None: none).
    Returns (every URL asked for, the written file or None, the log, the exit code)."""
    tmp = tempfile.mkdtemp(prefix='sfc-fishcount-'); out = os.path.join(tmp, 'landings.json')
    asked = []
    def urlopen(req, *a, **k):
        url = req if isinstance(req, str) else req.full_url; asked.append(url)
        if 'github.io' in url:
            if live is None: raise urllib.error.URLError('no live copy in this test')
            return Resp(json.dumps(live).encode())
        if COUNT_HOSTS.search(url):
            if url.endswith('/robots.txt'): return Resp(b'User-agent: *\nAllow: /\n')
            return Resp(PAGE.encode())
        raise AssertionError(f'unexpected request {url}')
    saved = (landings.urllib.request.urlopen, landings.OUT, landings._robots.copy(), landings._last.copy(), sys.argv, landings.PAUSE)
    landings.urllib.request.urlopen, landings.OUT, landings.PAUSE = urlopen, out, 0
    landings._robots.clear(); landings._last.clear(); sys.argv = ['landings.py', *argv]
    old_env = {k: os.environ.get(k) for k in ('SFC_FISH_COUNTS', 'GITHUB_REPOSITORY')}
    os.environ['GITHUB_REPOSITORY'] = 'someone/socal-fish-charts'
    if env is None: os.environ.pop('SFC_FISH_COUNTS', None)
    else: os.environ['SFC_FISH_COUNTS'] = env
    log, code = io.StringIO(), 0
    try:
        with contextlib.redirect_stdout(log):
            try: landings.main()
            except SystemExit as e: code = e.code
            except AssertionError as e: code = f'assert: {e}'
    finally:
        landings.urllib.request.urlopen, landings.OUT = saved[0], saved[1]
        landings._robots.clear(); landings._robots.update(saved[2]); landings._last.clear(); landings._last.update(saved[3]); sys.argv = saved[4]; landings.PAUSE = saved[5]
        for k, v in old_env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    body = json.load(open(out, encoding='utf-8')) if os.path.exists(out) else None
    return asked, body, log.getvalue(), code


site = lambda asked: [u for u in asked if COUNT_HOSTS.search(u)]

# ---- off
asked, body, log, code = run('0', copy.deepcopy(OLD))
check('off: zero requests to the count sites', site(asked) == [], asked)
check('off: the run ends without an error', code in (0, None), (code, log))
check('off: the file is written, with paused: true', body is not None and body.get('paused') is True, (body and {k: body[k] for k in body if k != 'trips'}, log))
check('off: the previous counts are unchanged (every other key, the trips and their dates, and the built time)',
      body is not None and {k: v for k, v in body.items() if k != 'paused'} == OLD, log)
check('off: the log says the counts are paused', 'paused' in log.lower(), log)
check('off: check.py accepts the paused file, however old', body is not None and gate.check_landings(body) == [] and gate.check_landings(body, live=True) == [],
      body and (gate.check_landings(body), gate.check_landings(body, live=True)))
P = dict(copy.deepcopy(OLD), paused=True)
check('check.py accepts a two-week-old paused file (here and as the live copy)', gate.check_landings(P) == [] and gate.check_landings(P, live=True) == [], (gate.check_landings(P), gate.check_landings(P, live=True)))
check('a running feed that old is still refused by check.py', gate.check_landings(copy.deepcopy(OLD)) != [], gate.check_landings(copy.deepcopy(OLD)))

asked, body, log, code = run('0', dict(copy.deepcopy(OLD), paused=True))
check('off, already paused: the same file again, no requests', site(asked) == [] and body is not None and body == dict(OLD, paused=True), (asked, log))

asked, body, log, code = run('0', None)
check('off, no live copy: no requests to the count sites, no error, nothing written (the app keeps its own copy)', site(asked) == [] and code in (0, None) and body is None, (asked, code, log))

asked, body, log, code = run('0', copy.deepcopy(OLD), argv=('--probe',))
check('off: --probe asks the count sites nothing', site(asked) == [] and code in (0, None), (asked, log))

# ---- on, and not set
for env in ('1', None):
    asked, body, log, code = run(env, copy.deepcopy(OLD))
    nm = 'on' if env else 'not set (on)'
    check(f'{nm}: the count sites are read as before (robots.txt, then the dock totals page)',
          any(u.endswith('sandiegofishreports.com/robots.txt') for u in asked) and any('sandiegofishreports.com/dock_totals/boats.php' in u for u in asked)
          and any('socalfishreports.com/dock_totals/boats.php' in u for u in asked), asked)
    check(f'{nm}: new counts, no paused flag', body is not None and 'paused' not in body and any(t['d'] == '2026-12-14' for t in body['trips']), (body and list(body), log))

young = dict(copy.deepcopy(OLD), paused=True, built=throttle.dt.datetime.now(throttle.dt.timezone.utc).isoformat(timespec='seconds'))
asked, body, log, code = run('1', young)
check('on again: a paused copy built minutes ago is not reused by the 2-hour pace; the sites are read', len(site(asked)) > 0 and body is not None and 'paused' not in body, (asked, log))
asked, body, log, code = run('1', {k: v for k, v in young.items() if k != 'paused'})
check('on: an unpaused copy built minutes ago is still reused (the pace is unchanged)', site(asked) == [] and body is not None and 'reusing' in log, (asked, log))
_build = landings.build
def _boom(old): raise RuntimeError('test: build failed')
landings.build = _boom
try: asked, body, log, code = run('1', young)
finally: landings.build = _build
check('on again, build fails: the kept copy drops paused (the app must not keep saying the counts are paused; check.py keeps its age checks)', body is not None and 'paused' not in body and body.get('trips') == young['trips'], (body and list(body), log))

# ---- the one switch, in daily.yml: exactly one line, "1" (on, production) or "0" (the owner paused the counts: the gate must not block then)
yml = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml'), encoding='utf-8').read()
sw = re.findall(r'^\s*SFC_FISH_COUNTS:\s*"([^"\n]*)"\s*(?:#.*)?$', yml, re.M)
check('daily.yml: the switch is in one place, set to "1" or "0"', len(re.findall(r'^\s*SFC_FISH_COUNTS:', yml, re.M)) == 1 and len(sw) == 1 and sw[0] in ('0', '1'),
      re.findall(r'.*SFC_FISH_COUNTS.*', yml))

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAILED: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
