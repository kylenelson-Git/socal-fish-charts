"""The fish counts switch (Kyle, Dec 15: "a one-place switch to pause automated reading of sportboat fish counts ... Off = no requests
to those sites; the app keeps showing the last counts with their date and says they're paused, with no errors"). plans/fishcount-switch.md.

The switch is the repository variable SFC_FISH_COUNTS, which .github/workflows/daily.yml hands to the build ("0" off; anything else, or not
set, on), so pausing the counts needs no release. No network: every request goes
through a fake HTTP layer that serves our live copy and two made-up count pages, and records what was asked for.

  - off: zero requests to the count sites (not even robots.txt), the last published counts go out unchanged with "paused": true,
    check.py accepts them however old they are, and --probe asks nothing either
  - on (and not set): the sites are read as before and the file has no "paused"; a paused live copy is never reused by the 2-hour pace
  - off, and our own live copy can't be read: three tries, then an empty file marked paused, so the app says "paused" and not "didn't load"
  - daily.yml reads the switch from the repository variable, on when it isn't set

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
# Keep the public test fleet invented, and retain the cases used by the planner and map.
sample = OLD["trips"]
check("all 42 trips use sample boats", len(sample) == 42 and all(re.fullmatch(r"Sample Vessel [0-9]{2}", row["b"]) for row in sample))
check("multiple landings, a missing trip day and both offshore and inshore species",
      len({r["l"] for r in sample}) > 1 and any(len({r["d"] for r in sample if r["l"] == l["id"]}) == 2 for l in OLD["landings"])
      and {"Yellowfin tuna", "White seabass"}.issubset({f[0] for r in sample for f in r["f"]}))
OLD['built'] = '2026-12-01T19:42:09+00:00'     # two weeks old: a pause outlasts every age limit
PAGE = ('<html><head><title>Fish Counts for December 14, 2026</title></head><body><h1>Fish Counts for December 14, 2026</h1><table>'
        '<tr><td><a href="/charter_boats/x">Sample 02</a> <a href="/landings/hm">H&amp;M Landing</a> San Diego, CA</td>'
        '<td>1/2 Day AM 30 Anglers</td><td>12 Calico Bass, 40 Calico Bass Released</td></tr></table></body></html>')


class Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def run(env, live, argv=(), misses=0, last=None, asked_before=None, now=None):
    """landings.main() with SFC_FISH_COUNTS=env (None: not set) and `live` as the copy on our live site (None: none);
    the live copy fails to load `misses` times first. `last`: the copy an earlier paused run kept (landings.LAST), None for none. run.last is that file afterwards.
    Returns (every URL asked for, the written file or None, the log, the exit code)."""
    tmp = tempfile.mkdtemp(prefix='sfc-fishcount-'); out = os.path.join(tmp, 'landings.json')
    asked = []; waits = run.waits = []
    def urlopen(req, *a, **k):
        url = req if isinstance(req, str) else req.full_url; asked.append(url)
        if 'github.io' in url: waits.append(k.get('timeout'))
        if 'github.io' in url:
            if live is None or sum('github.io' in u for u in asked) <= misses: raise urllib.error.URLError('no live copy in this test')
            return Resp(json.dumps(live).encode())
        if COUNT_HOSTS.search(url):
            if url.endswith('/robots.txt'): return Resp(b'User-agent: *\nAllow: /\n')
            return Resp(PAGE.encode())
        raise AssertionError(f'unexpected request {url}')
    saved = (landings.urllib.request.urlopen, landings.OUT, landings._robots.copy(), landings._last.copy(), sys.argv, landings.PAUSE, landings.time.sleep, landings.LAST)
    landings.urllib.request.urlopen, landings.OUT, landings.PAUSE = urlopen, out, 0
    landings.time.sleep = lambda s: None
    landings.LAST = os.path.join(tmp, 'landings_last.json')
    if last is not None: json.dump(last, open(landings.LAST, 'w'))
    kept = os.path.join(tmp, 'landings_asked.json')   # when each site was last asked, from run to run in the actions cache
    if asked_before is not None: open(kept, 'w').write(asked_before)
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
            except KeyboardInterrupt: code = 'cut off'   # the build step stops landings.py after 180 seconds
    finally:
        landings.urllib.request.urlopen, landings.OUT = saved[0], saved[1]
        landings._robots.clear(); landings._robots.update(saved[2]); landings._last.clear(); landings._last.update(saved[3]); sys.argv = saved[4]; landings.PAUSE, landings.time.sleep = saved[5], saved[6]
        for k, v in old_env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
    body = json.load(open(out, encoding='utf-8')) if os.path.exists(out) else None
    run.last = json.load(open(landings.LAST, encoding='utf-8')) if os.path.exists(landings.LAST) else None
    run.asked = open(kept).read() if os.path.exists(kept) else None
    landings.LAST = saved[7]
    return asked, body, log.getvalue(), code


less_ = lambda d: {k: v if not isinstance(v, list) else len(v) for k, v in d.items()}
site = lambda asked: [u for u in asked if COUNT_HOSTS.search(u)]

# ---- off, as shipped: no counts go out (KEEP_LAST in landings.py is False), and no copy of them is kept
check('as shipped, "off" keeps no counts up', getattr(landings, 'KEEP_LAST', None) is False)
EMPTY = {'v': 1, 'srcs': [], 'ports': [], 'landings': [], 'trips': [], 'paused': True}
for nm, live, last in (('the last counts are live', copy.deepcopy(OLD), None), ('they are live and marked paused, and a copy was kept', dict(copy.deepcopy(OLD), paused=True), dict(copy.deepcopy(OLD), paused=True)),
                       ('the live file is already empty, and a copy was kept', EMPTY, copy.deepcopy(OLD)), ('our own site is out, and a copy was kept', None, copy.deepcopy(OLD))):
    asked, body, log, code = run('0', live, last=last)
    check(f'off, {nm}: an empty file marked paused goes out, and no request is made to anyone', body == EMPTY and asked == [] and code in (0, None) and 'no counts go out' in log, (asked, body and less_(body), log, code))
    check(f'off, {nm}: no copy is kept for later runs', run.last is None, run.last and list(run.last))
    check(f'off, {nm}: check.py lets it out', body is not None and gate.check_landings(body) == [] and gate.check_landings(body, live=True) == [], body and gate.check_landings(body))
asked, body, log, code = run('1', EMPTY); check('on again from there: the sites are read', len(site(asked)) > 0 and 'paused' not in body and len(body['trips']) > 0, (asked, log))

# ---- off, when the last counts may stay up (KEEP_LAST True): everything from here on
landings.KEEP_LAST = True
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
check('off, no live copy after three tries: no requests to the count sites, no error, an empty file marked paused (never "didn\'t load")',
      site(asked) == [] and len(asked) == 3 and code in (0, None) and body is not None and body.get('paused') is True and body.get('trips') == [], (asked, code, log))
check('check.py accepts the empty paused file, and still refuses an empty running one', body is not None and gate.check_landings(body) == [] and gate.check_landings(body, live=True) == []
      and 'no trips' in gate.check_landings({**{k: v for k, v in body.items() if k != 'paused'}, 'built': '2026-12-01T19:42:09+00:00'}), body and gate.check_landings(body))
asked, body2, log, code = run('0', body)
check('off, the live copy is that empty file: the same again, no requests', site(asked) == [] and body2 == body, (asked, body2, log))
asked, body2, log, code = run('1', body)
check('on again after an empty paused file: the sites are read', len(site(asked)) > 0 and body2 is not None and 'paused' not in body2 and len(body2['trips']) > 0, (asked, log))
asked, body, log, code = run('0', copy.deepcopy(OLD), misses=2)
check('off, the live copy loads on the third try: the last counts are kept', site(asked) == [] and body == dict(OLD, paused=True), (asked, log))

asked, body, log, code = run('0', copy.deepcopy(OLD), argv=('--probe',))
check('off: --probe asks the count sites nothing', site(asked) == [] and code in (0, None), (asked, log))

asked, body, log, code = run('0', copy.deepcopy(OLD))
check('off: the counts are kept for later runs too', run.last == dict(OLD, paused=True), run.last and list(run.last))
KEPT = dict(copy.deepcopy(OLD), paused=True)
asked, body, log, code = run('0', None, last=KEPT)
check('off, our own site is out: the copy an earlier run kept goes out, not an empty file', site(asked) == [] and body == KEPT, (asked, log))
check('off, our own site is out: three tries and their waits fit in the step\'s 180 seconds', len(run.waits) == 3 and all(w and w <= 30 for w in run.waits), run.waits)
asked, body, log, code = run('0', {'v': 1, 'paused': True, 'srcs': [], 'ports': [], 'landings': [], 'trips': []}, last=KEPT)
check('off, the live copy is an empty paused file: the kept copy brings the counts back', body == KEPT, (asked, log))

# ---- on, and not set
for env in ('1', None):
    asked, body, log, code = run(env, copy.deepcopy(OLD))
    nm = 'on' if env else 'not set (on)'
    check(f'{nm}: the count sites are read as before (robots.txt, then the dock totals page)',
          any(u.endswith('sandiegofishreports.com/robots.txt') for u in asked) and any('sandiegofishreports.com/dock_totals/boats.php' in u for u in asked)
          and any('socalfishreports.com/dock_totals/boats.php' in u for u in asked), asked)
    check(f'{nm}: new counts, no paused flag', body is not None and 'paused' not in body and any(t['d'] == '2026-12-14' for t in body['trips']), (body and list(body), log))

# The kept copy is renewed by every good read while the counts are on, so the first paused run already has one and an old pause's copy can't come back
asked, body, log, code = run('1', copy.deepcopy(OLD), last=dict(copy.deepcopy(OLD), trips=OLD['trips'][:1], paused=True))
check('on: a good read replaces the kept copy with the counts it just read', body is not None and run.last == body and any(t['d'] == '2026-12-14' for t in run.last['trips']), run.last and len(run.last['trips']))
fresh = run.last
asked, body, log, code = run('0', None, last=fresh)
check('off for the first time while our own site is out: the counts read before the pause go out, marked paused', site(asked) == [] and body == dict(fresh, paused=True) and any(t['d'] == '2026-12-14' for t in body['trips']), (asked, log))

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

# ---- the one switch: the repository variable, handed over in one place, on when it isn't set. "0" there pauses the counts at the next hourly build, with no release
yml = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml'), encoding='utf-8').read()
check('daily.yml: the switch is in one place, read from the repository variable, on when not set',
      re.findall(r'^\s*SFC_FISH_COUNTS:\s*(.*?)\s*$', yml, re.M) == ["${{ vars.SFC_FISH_COUNTS || '1' }}"], re.findall(r'.*SFC_FISH_COUNTS.*', yml))
step = next((s for s in re.split(r'^      - ', yml, flags=re.M) if 'python3 landings.py' in s), '')
check('daily.yml: only the step that runs landings.py gets it (the test gate in the same job must not run with the counts paused)',
      re.search(r'^        env:\n(?:          .*\n)*          SFC_FISH_COUNTS:', step, re.M) is not None, step[:300])
# back on after a pause that began mid-day: that day's counts were half in, so they're read again, never taken from the paused copy as final
half = dict(copy.deepcopy(OLD), paused=True, built='2026-12-10T20:00:00+00:00')   # noon Pacific, Dec 10
src_days = [d for ds in half['have'].values() for d in ds]
seen = {}
_rs = landings.read_source
def _spy(src, old, today): seen.update({src['id']: list(old.get('have', {}).get(src['id'], []))}); raise RuntimeError('test: stop here')
landings.read_source = _spy
try: run('1', half)
finally: landings.read_source = _rs
check('on again: the pause day and the day before it are read again; earlier days are still final', any(d >= '2026-12-09' for d in src_days) and seen and all(d < '2026-12-09' for ds in seen.values() for d in ds)
      and any(ds for ds in seen.values()), (half['have'], seen))
for env in ('', 'on', ' 1 '):
    asked, body, log, code = run(env, copy.deepcopy(OLD))
    check(f'the variable set to {env!r}: on', len(site(asked)) > 0 and body is not None and 'paused' not in body, (asked, log))
asked, body, log, code = run(' 0 ', copy.deepcopy(OLD))
check("the variable set to ' 0 ' (a stray space): off", site(asked) == [] and body is not None and body.get('paused') is True, (asked, log))


# ---- on again after a long pause while both sites refuse: the paused copy is never put back (Dec 28, 2026; it said "paused" for good)
def publish(live, new):
    """check.py's main() on an update that holds only fish counts: (the file as it goes out or None, the exit code, the log)"""
    tmp = tempfile.mkdtemp(prefix='sfc-fishgate-'); data = os.path.join(tmp, 'web', 'data'); os.makedirs(data); os.makedirs(os.path.join(tmp, 'pipeline')); out = os.path.join(data, 'landings.json')
    json.dump(new, open(out, 'w'))
    if isinstance(new, str): open(out, 'w').write(new)
    cwd, argv, lc, log, code = os.getcwd(), sys.argv, gate.live_copy, io.StringIO(), 0
    os.chdir(os.path.join(tmp, 'pipeline')); sys.argv = ['check.py']; gate.live_copy = lambda n: json.dumps(live).encode() if n == 'landings.json' and live is not None else None
    try:
        with contextlib.redirect_stdout(log):
            try: gate.main()
            except SystemExit as e: code = e.code
    finally: os.chdir(cwd); sys.argv = argv; gate.live_copy = lc
    return (json.load(open(out)) if os.path.exists(out) else None), code, log.getvalue()
def refused(old):   # the counts are on and neither site can be read: what landings.py writes from the paused live copy
    def no(src, old, today): raise RuntimeError('test: HTTP 403')
    was = landings.read_source; landings.read_source = no
    try: return run('1', old)[1]
    finally: landings.read_source = was
def paused_for(n):   # the counts paused n days ago, on the day of their newest report
    last = max(t['d'] for t in OLD['trips']); shift = (gate.dt.date.today() - gate.dt.timedelta(days=n)) - gate.dt.date.fromisoformat(last)
    mv = lambda x: (gate.dt.date.fromisoformat(x) + shift).isoformat(); p = copy.deepcopy(OLD); p['paused'] = True
    for t in p['trips']: t['d'] = mv(t['d'])
    p['have'] = {k: [mv(x) for x in v] for k, v in p['have'].items()}; p['built'] = (gate.NOW - gate.dt.timedelta(days=n)).isoformat(timespec='seconds'); return p
# A file always goes out, never none: a phone answers a missing file with the copy it saved, and that one says paused
less = lambda b: b and {k: b[k] for k in b if k not in ('trips', 'landings', 'ports')}
for n in (1, 5, 12, 20, 23, 60, 200):
    live = paused_for(n); new = refused(live); body, code, log = publish(live, new)
    check(f'on again after {n} days, both sites refuse: the last counts stay up with their dates, never "paused" again',
          code == 0 and body == new and 'paused' not in body and body.get('held') is True and body['trips'] == live['trips'] and all(s.get('stale') for s in body['srcs']), (code, less(body), log))
empty = {'v': 1, 'paused': True, 'srcs': [], 'ports': [], 'landings': [], 'trips': []}
new = refused(empty); body, code, log = publish(empty, new)
check('on again after an empty paused file, both sites refuse: an empty file that isn\'t paused, so no phone keeps the paused one', code == 0 and body is not None and 'paused' not in body and body['held'] is True and body['trips'] == [], (code, body, log))
bad_row = lambda b: dict(b, trips=[dict(b['trips'][0], a=700), *b['trips'][1:]])   # one boat with more anglers than check.py allows
for n in (3, 12, 60):
    live = paused_for(n); body, code, log = publish(live, bad_row({k: v for k, v in run('1', live)[1].items() if k != 'held'}))
    check(f'on again after {n} days, and the first new file fails a check: the last counts go out, not paused, with their own days and time', code == 0 and body == dict({k: v for k, v in live.items() if k != 'paused'}, held=True), (code, less(body), log))
live = bad_row(paused_for(3)); body, code, log = publish(live, dict(live, paused=False)); check('on again, and neither file passes: none goes out', code == 0 and body is None, (code, less(body), log))
def weeks(live, says, hours=24 * 40, last=None):
    """One hourly build after another, each one's output the next one's live copy. says(h): do the sites answer? {hour: (the file, times the sites were asked)}"""
    out, real, was = {}, gate.dt.datetime, landings.read_source; t0 = gate.dt.datetime.now(gate.dt.timezone.utc); asked = [0]
    def no(src, old, today): asked[0] += 1; raise RuntimeError('test: HTTP 403')
    for h in range(0, hours, 5):
        class Then(real):
            @classmethod
            def now(cls, tz=None): return (t0 + gate.dt.timedelta(hours=h)).astimezone(tz) if tz else (t0 + gate.dt.timedelta(hours=h)).replace(tzinfo=None)
        class Day(gate.dt.date):
            @classmethod
            def today(cls): return (t0 + gate.dt.timedelta(hours=h)).date()
        gate.dt.datetime, gate_now, gate.NOW, day0 = Then, gate.NOW, t0 + gate.dt.timedelta(hours=h), gate.dt.date; gate.dt.date = Day
        landings.read_source = was if says(h) else no
        try:
            new = run('1', live, last=last)[1]; last = run.last or last
            live = publish(live, new)[0] if new is not None else None
        finally: gate.dt.datetime, gate.NOW, gate.dt.date, landings.read_source = real, gate_now, day0, was
        out[h] = live
    return out
live = paused_for(12); got = weeks(live, lambda h: False)
check('forty days of refusals after the switch: the counts never leave, never say paused, and their dates never move', all(b and b['trips'] == live['trips'] and 'paused' not in b and b['held'] is True for b in got.values()), {h: less(b) for h, b in got.items() if not b or b['trips'] != live['trips'] or 'paused' in b})
when = gate.dt.datetime.fromisoformat
check('and each file\'s own time is when the sites were last asked, a day ago at most', all(abs((when(b['built']) - when(x['tried'])).total_seconds()) < 5 for b in got.values() for x in b['srcs']) and len({b['built'] for b in got.values()}) >= 36, [(b['built'], b['srcs']) for b in got.values()][:4])
t3 = (gate.NOW - gate.dt.timedelta(hours=3)).isoformat(timespec='seconds'); before = dict(got[0], built=t3, srcs=[dict(x, since=t3, tried=t3) for x in got[0]['srcs']])   # three hours later
asked, body, log, code = run('1', before); check('the sites answer again: new counts, and nothing marks them any more', any(t['d'] == '2026-12-14' for t in body['trips']) and 'held' not in body and 'paused' not in body, (less(body), log))
asked, body, log, code = run('0', got[0]); check('paused again before a site answered: paused, with the same counts', body['paused'] is True and 'held' not in body and body['trips'] == live['trips'], (less(body), log))
young = dict(got[0], built=throttle.dt.datetime.now(throttle.dt.timezone.utc).isoformat(timespec='seconds'))
for nm, f in (('', young), (' with no counts in it', dict(young, trips=[]))): asked, body, log, code = run('1', f); check(f'waiting for a site, a copy made minutes ago{nm}: the 2-hour pace holds', site(asked) == [] and body == f, (asked, log))
landings_no = landings.read_source; landings.read_source = lambda *a: (_ for _ in ()).throw(RuntimeError('test: HTTP 403'))
try: asked, body, log, code = run('1', None, last=paused_for(12))
finally: landings.read_source = landings_no
check('on again while our own site and both count sites are out: the copy kept from the pause goes out, not paused', body is not None and 'paused' not in body and body['held'] is True and body['trips'] == paused_for(12)['trips'], (less(body), log))
live = paused_for(12); body, code, log = publish(live, live); check('still paused after 12 days: the paused copy goes out as before', code == 0 and body == live, (code, log))
live = {k: v for k, v in paused_for(12).items() if k != 'paused'}; live['built'] = (gate.NOW - gate.dt.timedelta(days=2)).isoformat(timespec='seconds'); body, code, log = publish(live, refused(live))
check('never paused, 12 days without a count: the live copy is kept as before', code == 0 and body == live, (code, log))

# ---- a site that refuses is asked less and less: after 2 hours, then as long again as it has refused, at most once a day (Dec 28, 2026; it was every hour once the counts were over 10 days old)
UTC = gate.dt.timezone.utc; hours = lambda n: gate.dt.timedelta(hours=n)
def hourly(live, says, span, start=0, step=1, cache=lambda h: True):
    """One build every `step` hours, each one's output the next one's live copy and cache. cache(h): is the actions cache saved (a push run only reads it)? says(site, h): what the site does at hour h: 'ok', 'no' (refuses), 'hang' (the run is cut off) or 'bad' (answers, with a row check.py refuses).
    ({site: [the hours it was asked]}, {hour: the file on the live site})"""
    real, day, was, t0, now0 = gate.dt.datetime, gate.dt.date, landings.read_source, gate.dt.datetime.now(UTC).replace(microsecond=0), gate.NOW
    asks, files, last, kept = {'sd': [], 'sc': []}, {}, None, None
    def site(src, old, today):
        asks[src['id']].append(h); s = says(src['id'], h)
        if s == 'no': raise RuntimeError('test: HTTP 403')
        if s == 'hang': raise KeyboardInterrupt
        d = today.isoformat(); return [(d, [{'d': d, 'land': 'H&M Landing' if src['id'] == 'sd' else 'Dana Wharf', 'lurl': '', 'city': '', 'b': 'A boat', 't': '1/2 Day', 'a': 700 if s == 'bad' else 20, 'f': {'Calico Bass': (3, 0)}}])]
    for h in range(start, start + span, step):
        class Then(real):
            @classmethod
            def now(cls, tz=None): t = t0 + hours(h); return t.astimezone(tz) if tz else t.replace(tzinfo=None)
        class Day(day):
            @classmethod
            def today(cls): return (t0 + hours(h)).date()
        gate.dt.datetime, gate.dt.date, gate.NOW, landings.read_source = Then, Day, t0 + hours(h), site
        try:
            new = run('1', live, last=last, asked_before=kept)[1]; last, kept = (run.last or last, run.asked) if cache(h) else (last, kept)
            live = publish(live, new)[0] if new is not None else None
        finally: gate.dt.datetime, gate.dt.date, gate.NOW, landings.read_source = real, day, now0, was
        files[h] = live
    return asks, files
def running(n):   # counts never paused, the newest from n days ago, in a file made two hours ago
    d = paused_for(n); del d['paused']; d['built'] = (gate.NOW - hours(2)).isoformat(timespec='seconds'); return d
LESS = [0, 2, 4, 8, 16, 32, 56, 80, 104]
for what, live in (('a day old', running(1)), ('12 days old', running(12)), ('on again after a 12-day pause', paused_for(12)), ('on again with no counts at all', copy.deepcopy(empty)), ('no longer in the app', None)):
    asks, files = hourly(live, lambda s, h: 'no', 120)
    check(f'both sites refuse, counts {what}: each is asked less and less, then once a day', asks == {'sd': LESS, 'sc': LESS}, asks)
    if live and live['trips']: check(f'both sites refuse, counts {what}: the counts stay as they were all the while', all(b and b['trips'] == live['trips'] and 'paused' not in b for b in files.values()), [h for h, b in files.items() if not b or b['trips'] != live['trips']])
asks, files = hourly(running(1), lambda s, h: 'no' if s == 'sc' else 'ok', 60)
check('one site refuses: it alone is asked less, the other every 2 hours', asks['sc'] == [0, 2, 4, 8, 16, 32, 56] and asks['sd'] == list(range(0, 60, 2)), asks)
check('and its last counts stay beside the new ones, marked as not read', all({t['d'] for t in b['trips']} and [bool(x.get('stale')) for x in b['srcs']] == [False, True] for b in files.values()), [b['srcs'] for b in files.values()][:2])
asks, files = hourly(running(1), lambda s, h: 'no' if h < 30 else 'ok', 60)
check('the sites answer again: seen at the next try, then every 2 hours as before', all(a[:6] == [0, 2, 4, 8, 16, 32] and a[6:] == list(range(34, 60, 2)) for a in asks.values()) and not any(x.get('stale') or 'since' in x for x in files[33]['srcs']), asks)
asks, files = hourly(running(1), lambda s, h: 'no' if h < 3 or h >= 20 else 'ok', 40)
check('and a new refusal later starts again at 2 hours', all(a[:3] == [0, 2, 4] and a[-5:] == [20, 22, 24, 28, 36] for a in asks.values()), asks)
asks, files = hourly(paused_for(12), lambda s, h: 'bad', 30)
check('the sites answer but check.py refuses the new file: asked every 2 hours, not every hour', asks['sd'] == list(range(0, 30, 2)), asks)
asks, files = hourly(running(1), lambda s, h: 'no', 60, cache=lambda h: False)
check('the cache is lost every time: the file itself says when they were asked', asks == {'sd': [0, 2, 4, 8, 16, 32, 56], 'sc': [0, 2, 4, 8, 16, 32, 56]}, asks)
# a push run reads the cache and doesn't save it, so the file it published can know more than the cache does
asks, files = hourly(running(1), lambda s, h: 'no' if h < 56 else 'ok', 66, cache=lambda h: h != 56)
check('the sites answer in a push run: every 2 hours again from there, and good counts are never held back', all(a == [0, 2, 4, 8, 16, 32, 56, 58, 60, 62, 64] for a in asks.values()) and all(b and not any(x.get('stale') for x in b['srcs']) for h, b in files.items() if h >= 56), (asks, [b and b['srcs'] for h, b in files.items() if h >= 56][:3]))
asks, files = hourly(running(1), lambda s, h: 'no' if s == 'sc' or h < 56 else 'ok', 66, cache=lambda h: h != 56)
check('one of them answers in a push run: each keeps its own pace', asks == {'sd': [0, 2, 4, 8, 16, 32, 56, 58, 60, 62, 64], 'sc': [0, 2, 4, 8, 16, 32, 56]}, asks)
asks, files = hourly(running(1), lambda s, h: 'no', 100, cache=lambda h: h not in (32, 56)); check('they refuse in a push run: that try counts too', asks == {'sd': LESS[:-1], 'sc': LESS[:-1]}, asks)
asks, files = hourly(running(1), lambda s, h: 'ok' if h < 30 else 'no', 60, cache=lambda h: h != 30); check('the first refusal is in a push run: 2 hours, then longer, from there', all(a[-5:] == [30, 32, 34, 38, 46] for a in asks.values()), asks)
ago_ = lambda n: (gate.NOW - hours(n)).isoformat(timespec='seconds'); both = lambda a, b: json.dumps({i: {'since': ago_(a), 'tried': ago_(b)} for i in ('sd', 'sc')})
answered = dict(running(1), built=ago_(2.5))   # published by a push run, which read both sites
asked, body, log, code = run('1', answered, asked_before=both(60, 3)); check('the cache still says they refuse, but the published file is newer and has their counts: read as usual', len(site(asked)) > 2 and not any(x.get('stale') for x in body['srcs']), (asked, log))
asked, body, log, code = run('1', dict(answered, built=ago_(30)), asked_before=both(60, 3)); check('the published file is older than the last try in the cache: the refusal counts', site(asked) == [], (asked, log))
tried = copy.deepcopy(answered)
for x in tried['srcs']: x.update(stale=True, since=ago_(60), tried=ago_(2.5))
asked, body, log, code = run('1', tried, asked_before=both(60, 25)); check('the published file knows of a later refused try than the cache: not asked again so soon', site(asked) == [], (asked, log))
def killed(old, before=None):   # the build step stops landings.py after 180 seconds
    def hang(*a): raise KeyboardInterrupt
    was = landings.read_source; landings.read_source = hang
    try: run('1', old, asked_before=before)
    except KeyboardInterrupt: pass
    finally: landings.read_source = was
folder = {}; make = tempfile.mkdtemp
tempfile.mkdtemp = lambda *a, **k: folder.setdefault('last', make(*a, **k))
try: killed(dict(running(1), built=ago_(10)), recent0 := json.dumps({'sd': {'since': (gate.NOW - hours(9)).isoformat(), 'tried': (gate.NOW - hours(8)).isoformat()}}))
finally: tempfile.mkdtemp = make
try: left = json.load(open(os.path.join(folder['last'], 'landings_asked.json')))
except OSError: left = {}
check('cut off while a site is being read: that try is on record, and it still says since when it refuses', left['sd']['since'] == json.loads(recent0)['sd']['since'] and abs((when(left['sd']['tried']) - gate.dt.datetime.now(UTC)).total_seconds()) < 60 and 'since' not in left.get('sc', {}), left)
for what, live, first in (('running counts', running(1), 4), ('counts on again after a 12-day pause', paused_for(12), 0), ('counts on again with none to carry', copy.deepcopy(empty), 0)):
    asks, files = hourly(live, lambda s, h: 'hang' if first <= h < 12 else 'ok', 24)
    check(f'a site hangs for hours and each run is cut off, {what}: there is a file all the while, never paused, and new counts once it answers', all(b and 'paused' not in b and b['trips'] == (files[first - 1] if first else live)['trips'] for h, b in files.items() if first <= h < 12)
          and files[23]['trips'] and not any(x.get('stale') for x in files[23]['srcs']) and 'held' not in files[23], ([(h, less(b)) for h, b in files.items() if not b or 'paused' in b][:3], asks))
    check(f'and it is asked less and less, {what}', [h - first for h in asks['sd'] if h >= first][:4] == [0, 2, 4, 8], asks)
# robots.txt: none there means no rules; a site too busy or broken to give it is refusing, so its pages aren't asked for either
for status, reads in ((404, True), (410, True), (403, False), (429, False), (500, False), (503, False)):
    def rules(req, *a, **k): raise urllib.error.HTTPError(req.full_url, status, 'test', {}, None)
    was, kept_ = landings.urllib.request.urlopen, landings._robots.copy(); landings._robots.clear(); landings.urllib.request.urlopen = rules
    try:
        with contextlib.redirect_stdout(io.StringIO()): got_ = landings.allowed('https://www.sandiegofishreports.com/dock_totals/boats.php')
    finally: landings.urllib.request.urlopen = was; landings._robots.clear(); landings._robots.update(kept_)
    check(f'robots.txt answers {status}: the site is {"read" if reads else "left alone this run"}', got_ is reads, got_)
for what, junk in (('not JSON', '{'), ('a list', '[]'), ('odd entries', '{"sd": 5, "sc": {"since": "x", "tried": 9}}'), ('a time ahead of the clock', json.dumps({i: {'since': '2090-01-01T00:00:00+00:00', 'tried': '2090-01-02T00:00:00+00:00'} for i in ('sd', 'sc')}))):
    asked, body, log, code = run('1', running(1), asked_before=junk); check(f'the kept times are {what}: the sites are read as usual', len(site(asked)) > 2 and code in (0, None) and any(t['d'] == '2026-12-14' for t in body['trips']), (asked, code, log))
recent = json.dumps({i: {'since': (gate.NOW - hours(9)).isoformat(), 'tried': (gate.NOW - hours(1)).isoformat()} for i in ('sd', 'sc')})
kept = running(1)
for what, junk in (('a web page', b'<html>502</html>'), ('a list', b'[]'), ('without counts', b'{"v":1}')):
    was = landings.live_copy; landings.live_copy = lambda *a: junk
    try: asked, body, log, code = run('1', None, asked_before=recent, last=kept)
    finally: landings.live_copy = was
    check(f'both sites refuse and our own copy comes back as {what}: it never goes out, the sites aren\'t asked, the kept counts do', site(asked) == [] and body is not None and body['trips'] == kept['trips'], (asked, body and less(body), log, code))
asked, body, log, code = run('0', running(1), asked_before='{}'); check('paused: still no request, whatever was kept', site(asked) == [], asked)

print(f"\n{'ALL PASS' if not fails else f'{len(fails)} FAILED: ' + ', '.join(fails)}")
sys.exit(1 if fails else 0)
