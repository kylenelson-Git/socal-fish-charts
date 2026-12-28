"""The 2-hour pace for the landings' fish counts (pipeline/landings.py) and the bait report (pipeline/bait.py), with the rest of the
data rebuilding every hour (Dec 12, 2026). No network: the live copy and the fetches are faked.

  - a copy built under 110 minutes ago is reused as it is (its own "built" time stays) and no site is fetched; the log says so in one line
  - a copy 110 minutes old or more means fetch
  - a missing, unreadable or empty copy, a missing, unreadable, future or time-zone-less "built", and a copy that isn't the right kind
    of file all mean fetch, and none of them makes the throttle itself fail

    python3 tools/test_throttle.py
"""
import datetime as dt, io, json, os, sys, tempfile, contextlib

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import throttle, landings, bait

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-800:]))
    if not ok: fails.append(name)

NOW = dt.datetime.now(dt.timezone.utc)
iso = lambda minutes_ago: (NOW - dt.timedelta(minutes=minutes_ago)).isoformat(timespec='seconds')
TMP = tempfile.mkdtemp(prefix='scb-throttle-')

class Fetched(Exception): pass

def run(mod, body, kind):
    """Run one script's main() with `body` as the live copy (None: none). Returns (fetches, written bytes or None, log, exit)."""
    out = os.path.join(TMP, mod.__name__ + '.json')
    if os.path.exists(out): os.remove(out)
    mod.OUT, calls = out, []
    if mod is landings: landings.LAST = os.path.join(tempfile.mkdtemp(dir=TMP), 'last.json')   # what earlier runs kept: nothing, each time
    mod.live_copy = lambda: body
    def fake(*a, **k): calls.append(1); raise Fetched('no network in this test')
    if mod is landings: landings.get = fake
    else: bait.urllib.request.urlopen = fake
    log, code = io.StringIO(), 0
    with contextlib.redirect_stdout(log):
        try: mod.main()
        except SystemExit as e: code = e.code
        except Exception as e: code = 'crash: %r' % e
    return len(calls), (open(out, 'rb').read() if os.path.exists(out) else None), log.getvalue(), code

def copy(key, built, extra=None):
    d = {key: [{'x': 1}], 'v': 1}
    if built is not None: d['built'] = built
    d.update(extra or {})
    return json.dumps(d).encode()

for mod, key, name in ((landings, 'trips', 'landings'), (bait, 'barges', 'bait')):
    young = copy(key, iso(30))
    n, written, log, code = run(mod, young, key)
    check(f'{name}: a copy built 30 minutes ago is reused, with no fetch', n == 0 and written == young and code == 0, (n, code, log))
    check(f'{name}: the reused file keeps its own built time (byte for byte)', written is not None and json.loads(written)['built'] == json.loads(young)['built'], written)
    line = log.strip().splitlines()
    want = f"{name}: reusing the copy from {(NOW - dt.timedelta(minutes=30)):%H:%M}Z (fetched under 2 hours ago)"
    check(f'{name}: the log says so in one line', line == [want], log)
    n, written, log, code = run(mod, copy(key, iso(109)), key)
    check(f'{name}: 109 minutes old is still reused', n == 0 and written is not None, (n, log))
    for mins in (111, 125, 600):
        n, written, log, code = run(mod, copy(key, iso(mins)), key)
        check(f'{name}: a copy {mins} minutes old means fetch', n >= 1 and 'reusing' not in log, (n, log))
    # failure cases: fetch as today, never a crash from the throttle
    cases = {
        'no live copy': None,
        'an empty file': b'',
        'text that is not JSON': b'<html>502</html>',
        'JSON that is not an object': b'[1,2]',
        'a copy with no built time': copy(key, None),
        'a built time that is not a date': copy(key, 'yesterday-ish'),
        'a built time that is empty': copy(key, ''),
        'a built time with no time zone': copy(key, (NOW - dt.timedelta(minutes=10)).replace(tzinfo=None).isoformat(timespec='seconds')),
        'a built time in the future (clock skew)': copy(key, iso(-20)),
        'a built time a day ahead': copy(key, iso(-1440)),
        'a built number instead of text': copy(key, 12345),
        'a copy without its data': json.dumps({'built': iso(5), 'v': 1}).encode(),
        'a copy with its data empty': json.dumps({key: [], 'built': iso(5)}).encode(),
    }
    for what, body in cases.items():
        n, written, log, code = run(mod, body, key)
        ok = n >= 1 and 'reusing' not in log and not str(code).startswith('crash')
        check(f'{name}: {what}: fetch as today (the throttle does not fail the build)', ok, (n, code, log))
    # a fetch that fails with an old copy keeps that copy and its old built time (never stamped fresh)
    old = copy(key, iso(300))
    n, written, log, code = run(mod, old, key)
    check(f'{name}: old copy and a failed fetch: the old copy is kept with its own built time', n >= 1 and written == old and code == 0, (n, code, log))
    # the throttle can't write: fetch
    mod.OUT = '/nonexistent-dir/x.json'
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        r = throttle.reuse(young, key, mod.OUT, name)
    check(f'{name}: a young copy that cannot be written means fetch, not a crash', r is False and 'reusing' not in log.getvalue(), log.getvalue())

# the helper itself, with a fixed clock
t0 = dt.datetime(2026, 12, 12, 14, 41, tzinfo=dt.timezone.utc)
mk = lambda b: json.dumps({'trips': [1], 'built': b}).encode()
check('throttle: exactly 110 minutes old is not young (fetch)', throttle.young_built(mk('2026-12-12T12:51:00+00:00'), 'trips', t0) is None)
check('throttle: 109 minutes 59 seconds is young', throttle.young_built(mk('2026-12-12T12:51:01+00:00'), 'trips', t0) is not None)
check('throttle: a Z time and an offset time are read the same', throttle.young_built(mk('2026-12-12T14:11:00Z'), 'trips', t0) == throttle.young_built(mk('2026-12-12T06:11:00-08:00'), 'trips', t0) and throttle.young_built(mk('2026-12-12T14:11:00Z'), 'trips', t0) is not None)
check('throttle: built exactly now is young; one second ahead is not', throttle.young_built(mk('2026-12-12T14:41:00+00:00'), 'trips', t0) is not None and throttle.young_built(mk('2026-12-12T14:41:01+00:00'), 'trips', t0) is None)
check('throttle: the gap is 110 minutes', throttle.MIN_GAP_MIN == 110)

print('ALL PASS' if not fails else f'FAILS: {fails}')
sys.exit(1 if fails else 0)
