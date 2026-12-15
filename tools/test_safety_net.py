"""Step 0, part 1 of the rebuild plan (the safety net): checks the test gate itself, so a pass can be trusted.

Each check builds a small fake repository in a temporary folder with a copy of tools/run_gate.py and runs it:
a file in no list, a missing file, a file in two lists, a hang, a crash, a printed failure, the pinned clock,
the pinned data, the blocked network and a damaged fixture must all come out right. Then it checks the real
repository's lists and pinned data.        python3 tools/test_safety_net.py
"""
import hashlib, json, os, shutil, socket, subprocess, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RUNNER = os.path.join(ROOT, 'tools', 'run_gate.py')
fails, made = [], []


def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-1500:]))
    if not ok:
        fails.append(name)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


OK = "print('ALL PASS')\n"
HANG = "import time\ntime.sleep(600)\n"
CRASH = "raise RuntimeError('boom')\n"
FAIL_LINE = "print('FAIL the tap card shows 70.5')\n"            # exits 0 but says it failed
FAILS_LIST = "print(\"FAILS: ['swordfish_rule']\")\n"
FAILS_NONE = "print('FAILS: none')\n"
SKIP = "print('SKIP: needs the kelp tiles')\n"
CLOCK = """import datetime, sys
d = datetime.datetime.now(datetime.timezone.utc)
print('clock', d.isoformat()); sys.exit(0 if d.strftime('%Y-%m-%d %H') == '2030-01-02 03' else 1)
"""
DATA = """import json, os, sys, urllib.request
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
disk = json.load(open(os.path.join(root, 'web', 'data', 'now.json')))
served = json.load(urllib.request.urlopen(sys.argv[1] + 'data/now.json', timeout=5))
print('disk', disk, 'served', served); sys.exit(0 if disk == served == {'pinned': True} else 1)
"""
NET = """import os, socket, sys, urllib.request
local = urllib.request.urlopen(sys.argv[1] + 'index.html', timeout=5).read().startswith(b'<!doctype')
outside = False
for host in ('1.1.1.1', 'github.com'):
    try: socket.create_connection((host, 443), timeout=3).close(); outside = True
    except OSError: pass
print('local', local, 'outside', outside); sys.exit(0 if local and not outside else 1)
"""
ONLINE = """import asyncio, sys
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        await pg.goto(sys.argv[1] + 'index.html#map')
        online = await pg.evaluate('navigator.onLine')
        outside = await pg.evaluate("fetch('https://example.com/', {mode: 'no-cors'}).then(() => 'reached', () => 'refused')")
        local = await pg.evaluate("fetch('index.html').then(r => r.ok, () => false)")
        await b.close()
    print('online', online, 'outside', outside, 'local', local)
    sys.exit(0 if online is True and outside == 'refused' and local is True else 1)
asyncio.run(main())
"""
ARGS = """import sys
print('args', sys.argv[1:]); sys.exit(0 if sys.argv[1:] == [] else 1)
"""


def mini(lists, tests, fixture=None, bugs=None, extra=None, timeouts=None, args=None):
    """A fake repository: web/ with the day's own (unpinned) data, a pinned fixture, the runner and some tests."""
    d = tempfile.mkdtemp(prefix='scb-mini-'); made.append(d)
    fx = os.path.join(d, 'tools', 'fixtures', 'data-test')
    os.makedirs(fx); os.makedirs(os.path.join(d, 'web', 'data'))
    shutil.copy(RUNNER, os.path.join(d, 'tools', 'run_gate.py'))
    open(os.path.join(d, 'web', 'index.html'), 'w').write('<!doctype html><title>mini</title>')
    json.dump({'live': True}, open(os.path.join(d, 'web', 'data', 'now.json'), 'w'))   # the day's data: the gate must not use it
    man = {'source': 'test', 'captured_utc': '2030-01-02T02:30:00Z', 'clock_utc': '2030-01-02T03:04:05Z', 'files': {}}
    for n, obj in (fixture or {'now.json': {'pinned': True}}).items():
        raw = json.dumps(obj).encode(); open(os.path.join(fx, n), 'wb').write(raw)
        man['files'][n] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    if extra:
        extra(fx, man)
    json.dump(man, open(os.path.join(fx, 'MANIFEST.json'), 'w'))
    for n, body in tests.items():
        open(os.path.join(d, 'tools', n), 'w').write(body)
    suites = {'fixture': 'tools/fixtures/data-test', 'timeout_s': 60, 'lists': lists, 'bugs': bugs or {},
              'timeouts': timeouts or {}, 'args': args or {}}
    json.dump(suites, open(os.path.join(d, 'tools', 'suites.json'), 'w'))
    return d


def run(d, *extra_args, timeout=180, extra_env=None):
    env = {k: v for k, v in os.environ.items() if k != 'SCB_GATE_MINDIR'}   # nothing of an outer gate run's minified build leaks in
    env.update(extra_env or {})
    p = subprocess.run([sys.executable, os.path.join(d, 'tools', 'run_gate.py'), '--port', str(free_port()), *extra_args],
                       capture_output=True, text=True, timeout=timeout, env=env)
    return p.returncode, p.stdout + p.stderr


def summary(out):
    return next((l for l in out.splitlines() if l.startswith('GATE SUMMARY:')), '')


# 1. a clean pass, and its one summary line
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK}))
check('a passing test passes the gate', rc == 0, out)
check('the run ends with one summary line', summary(out).startswith('GATE SUMMARY: 1 passed, 0 failed, 0 known bugs, 0 skipped'), out)

# 2. the lists: every test file in exactly one, none missing
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK, 'test_orphan.py': OK}))
check('a test file in no list fails the run', rc != 0 and 'test_orphan.py is in no list' in out, out)
rc, out = run(mini({'gate': ['test_ok.py'], 'audit': ['test_ok.py']}, {'test_ok.py': OK}))
check('a test file in two lists fails the run', rc != 0 and 'more than one list' in out, out)
rc, out = run(mini({'gate': ['test_ok.py', 'test_gone.py']}, {'test_ok.py': OK}))
check('a listed file that is missing fails the run', rc != 0 and 'test_gone.py' in out and 'missing' in out, out)
rc, out = run(mini({'gate': ['test_ok.py'], 'known_bugs': ['test_bug.py']}, {'test_ok.py': OK, 'test_bug.py': OK}))
check('a known bug must name its bug', rc != 0 and 'test_bug.py' in out and 'bug' in out, out)
rc, out = run(mini({'gate': ['test_ok.py'], 'known_bugs': ['test_bug.py'], 'unsorted': ['test_later.py']},
                   {'test_ok.py': OK, 'test_bug.py': CRASH, 'test_later.py': CRASH}, bugs={'test_bug.py': 'swordfish rule prints nothing'}))
check('known bugs and unsorted files are counted, not run in the gate',
      rc == 0 and '1 known bugs' in summary(out) and '1 unsorted' in summary(out), out)
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK, 'test_orphan.py': OK}), '--check-lists')
check('--check-lists alone finds the orphan', rc != 0 and 'test_orphan.py' in out, out)

# 3. anything that isn't a clean pass is a failure
rc, out = run(mini({'gate': ['test_hang.py']}, {'test_hang.py': HANG}, timeouts={'test_hang.py': 3}))
check('a test that hangs past its time limit fails', rc != 0 and 'timed out' in out and '1 failed' in summary(out), out)
rc, out = run(mini({'gate': ['test_crash.py']}, {'test_crash.py': CRASH}))
check('a test that crashes fails', rc != 0 and '1 failed' in summary(out), out)
rc, out = run(mini({'gate': ['test_failline.py']}, {'test_failline.py': FAIL_LINE}))
check('a test that prints FAIL but exits 0 fails', rc != 0 and '1 failed' in summary(out), out)
rc, out = run(mini({'gate': ['test_failslist.py']}, {'test_failslist.py': FAILS_LIST}))
check('a test that prints a list of FAILS fails', rc != 0, out)
rc, out = run(mini({'gate': ['test_failsnone.py']}, {'test_failsnone.py': FAILS_NONE}))
check('"FAILS: none" is a pass', rc == 0, out)
rc, out = run(mini({'gate': ['test_skip.py']}, {'test_skip.py': SKIP}))
check('a skipped test is counted as skipped and named', rc == 0 and '1 skipped' in summary(out) and 'test_skip.py' in out, out)
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK}), '--list', 'nosuchlist')
check('an unknown list fails the run', rc != 0, out)

# 4. the pinned clock, the pinned data and the blocked network reach every test
rc, out = run(mini({'gate': ['test_clock.py']}, {'test_clock.py': CLOCK}))
check('tests see the pinned clock (2030-01-02 03:04 UTC)', rc == 0, out)
rc, out = run(mini({'gate': ['test_data.py']}, {'test_data.py': DATA}))
check('tests read the pinned data, on disk and over the local server, never the day\'s', rc == 0, out)
rc, out = run(mini({'gate': ['test_net.py']}, {'test_net.py': NET}))
check('tests reach the local server but nothing outside', rc == 0 and 'Network: off' in summary(out), out)
rc, out = run(mini({'gate': ['test_online.py']}, {'test_online.py': ONLINE}))
check('the browser reports online (like a phone with signal) but every outside request is refused', rc == 0, out)
rc, out = run(mini({'gate': ['test_args.py']}, {'test_args.py': ARGS}, args={'test_args.py': 'none'}))
check('a test can be run with no arguments', rc == 0, out)

# 5. a damaged fixture stops the run before any test
def changed(fx, man):
    open(os.path.join(fx, 'now.json'), 'w').write('{"pinned": false}')
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK}, extra=changed))
check('a pinned file changed since it was pinned fails the run', rc != 0 and 'now.json' in out, out)
def missing(fx, man):
    man['files']['wind.json'] = {'bytes': 2, 'sha256': '0' * 64}
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK}, extra=missing))
check('a pinned file that is missing fails the run', rc != 0 and 'wind.json' in out, out)
def unlisted(fx, man):
    open(os.path.join(fx, 'stray.json'), 'w').write('{}')
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK}, extra=unlisted))
check('a file in the fixture folder that MANIFEST.json does not list fails the run', rc != 0 and 'stray.json' in out, out)

# 5b. --minified: a minified copy of the code files is what the tests see, and a failed minify is never a silent plain run.
# esbuild needs the network (npx), so a fake npx on the PATH stands in: it drops whole-line comments, like the real one.
FAKE_NPX = """#!/usr/bin/env python3
import os, sys
a = sys.argv[1:]
if os.environ.get('FAKE_NPX_FAIL'): sys.exit(1)
outdir = next((x.split('=', 1)[1] for x in a if x.startswith('--outdir=')), None)
outfile = next((x.split('=', 1)[1] for x in a if x.startswith('--outfile=')), None)
for f in [x for x in a if not x.startswith('-') and not x.startswith('esbuild@')]:
    keep = [l for l in open(f).read().splitlines() if not l.lstrip().startswith(('//', '/*'))]
    open(outfile or os.path.join(outdir, os.path.basename(f)), 'w').write('\\n'.join(keep) + '\\n')
"""
SEES_MIN = """import os, sys
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web')
rd = lambda n: open(os.path.join(root, n)).read()
ok = '// a comment' not in rd('app.js') and 'a comment' not in rd('app.css') and '// a comment' in rd('home.js') and '// a comment' in rd('index.html')
print('app.js', rd('app.js')[:30].replace(chr(10), ' '), 'ok', ok); sys.exit(0 if ok else 1)
"""


def mini_min(test):
    d = mini({'gate': ['test_min.py']}, {'test_min.py': test})
    for n in ('app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'sw.js', 'home.js', 'pages.js', 'friends.js', 'logpage.js', 'boot.js'):
        open(os.path.join(d, 'web', n), 'w').write('// a comment\nvar x = 1;\n')
    open(os.path.join(d, 'web', 'app.css'), 'w').write('/* a comment */\nbody { margin: 0 }\n')
    open(os.path.join(d, 'web', 'index.html'), 'w').write('<!doctype html><title>mini</title>\n// a comment\n')
    shutil.copy(os.path.join(ROOT, 'tools', 'minify_web.sh'), os.path.join(d, 'tools', 'minify_web.sh'))
    return d


fakebin = tempfile.mkdtemp(prefix='scb-npx-'); made.append(fakebin)
open(os.path.join(fakebin, 'npx'), 'w').write(FAKE_NPX); os.chmod(os.path.join(fakebin, 'npx'), 0o755)
old_path = os.environ['PATH']
os.environ['PATH'] = fakebin + os.pathsep + old_path
try:
    rc, out = run(mini_min(SEES_MIN), '--minified')
    check('--minified: the tests see the minified code files, and the summary says so',
          rc == 0 and 'Build: minified.' in summary(out) and '1 passed' in summary(out), out)
    rc, out = run(mini_min(OK), '--allow-network')
    check('a plain run says Build: as written.', 'Build: as written.' in summary(out), out)
    rc, out = run(mini_min(SEES_MIN), '--minified', '--allow-network')
    check('--minified works with --allow-network too', rc == 0 and 'Build: minified.' in summary(out), out)
    os.environ['FAKE_NPX_FAIL'] = '1'
    rc, out = run(mini_min(OK), '--minified')
    check('--minified with a minify that fails: SETUP FAILED, exit 2, no test run', rc == 2 and 'SETUP FAILED' in out and 'GATE SUMMARY' not in out, out)
    del os.environ['FAKE_NPX_FAIL']
    d = mini_min(OK); open(os.path.join(d, 'web', 'depth.js'), 'w').write('var = ;\n')
    rc, out = run(d, '--minified')
    check('--minified with a file that does not parse: SETUP FAILED, exit 2', rc == 2 and 'SETUP FAILED' in out and 'GATE SUMMARY' not in out, out)
    stray = tempfile.mkdtemp(prefix='scb-min-'); made.append(stray)   # someone's shell, or an outer run: plain files in a leftover variable
    for n in ('app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'sw.js', 'home.js', 'pages.js', 'friends.js', 'logpage.js', 'boot.js'):
        open(os.path.join(stray, n), 'w').write('// a comment\nvar x = 1;\n')
    open(os.path.join(stray, 'app.css'), 'w').write('/* a comment */\nbody { margin: 0 }\n')
    rc, out = run(mini_min(SEES_MIN), '--minified', extra_env={'SCB_GATE_MINDIR': stray})
    check('a stray SCB_GATE_MINDIR is not trusted: the run minifies for itself', rc == 0 and 'Build: minified.' in summary(out), out)
    rc, out = run(mini_min(OK), '--minified', '--minified-dir', stray)
    check('--minified-dir naming a folder this script did not make is refused', rc == 2 and 'SETUP FAILED' in out and 'GATE SUMMARY' not in out, out)
    rc, out = run(mini_min(OK), '--minified-dir', stray)
    check('--minified-dir without --minified is refused', rc == 2 and 'SETUP FAILED' in out, out)
    rc, out = run(mini_min(OK), '--minified', '--check-lists')
    check('--minified --check-lists still works', rc == 0 and 'LISTS OK' in out, out)
finally:
    os.environ['PATH'] = old_path
    os.environ.pop('FAKE_NPX_FAIL', None)

# 5b. --shard I/N (Dec 15, 2026): the gate split into parts that run side by side (tests.yml, daily.yml's gate job)
import importlib.util, types
if 'pwd' not in sys.modules:
    try:
        import pwd   # noqa: F401  (Linux; a stand-in elsewhere, so the split can be checked on any machine)
    except ImportError:
        sys.modules['pwd'] = types.ModuleType('pwd')
spec = importlib.util.spec_from_file_location('run_gate_under_test', RUNNER)
rg = importlib.util.module_from_spec(spec); spec.loader.exec_module(rg)
check('--shard: "I/N" is read, anything else refused', rg.parse_shard('2/4') == (2, 4) and rg.parse_shard('1/1') == (1, 1)
      and all(rg.parse_shard(x) is None for x in ('0/4', '5/4', '4', 'a/b', '', '2/0', '-1/4')), '')
real = json.load(open(os.path.join(ROOT, 'tools', 'suites.json')))
gate_files, secs = real['lists']['gate'], real.get('secs', {})
for n in (1, 2, 3, 4, 7):
    parts = [rg.shard_files(gate_files, secs, i, n) for i in range(1, n + 1)]
    flat = [f for p_ in parts for f in p_]
    check(f'--shard x/{n}: every gate file is in exactly one part, each part in list order',
          sorted(flat) == sorted(gate_files) and len(flat) == len(set(flat)) and all(p_ == [f for f in gate_files if f in p_] for p_ in parts), parts)
    check(f'--shard x/{n}: the same parts every time', parts == [rg.shard_files(list(gate_files), dict(secs), i, n) for i in range(1, n + 1)], '')
parts = [rg.shard_files(gate_files, secs, i, 4) for i in range(1, 5)]
load = [sum(secs.get(f, rg.DEFAULT_SECS) for f in p_) for p_ in parts]
check('--shard x/4: the 4 parts of the real gate take within 20% of each other (by "secs" in tools/suites.json)',
      min(load) > 0 and max(load) <= 1.2 * min(load), load)
check('"secs" in tools/suites.json: whole seconds only', all(isinstance(v, int) and v >= 0 for v in secs.values()), secs)
no_secs = sorted(set(gate_files) - set(secs))
if no_secs:   # the one rule: a file with no time counts DEFAULT_SECS (60 s); a warning, not a failure, so a new test never blocks
    print(f'WARNING: no "secs" in tools/suites.json for {", ".join(no_secs)}: counted as {rg.DEFAULT_SECS} s each for --shard')
fake = ['t_a', 't_b', 't_c', 't_d', 't_e']
check('--shard: a file with no time counts DEFAULT_SECS, and the longest go first to the emptiest part',
      [rg.shard_files(fake, {'t_a': 100, 't_b': 90, 't_c': 10}, i, 2) for i in (1, 2)] == [['t_a', 't_e'], ['t_b', 't_c', 't_d']], '')   # a 100 and b 90 open the parts; d and e (60 each) go to b's then a's; c (10) to the lighter
tests = {f'test_s{k}.py': OK for k in range(5)}
for i in (1, 2, 3):
    rc, out = run(mini({'gate': sorted(tests)}, tests), '--shard', f'{i}/3', '--allow-network')
    ran = sorted(l.split('::group::')[1] for l in out.splitlines() if l.startswith('::group::'))
    check(f'--shard {i}/3 runs only its part, and the summary names it',
          rc == 0 and ran == rg.shard_files(sorted(tests), {}, i, 3) and f'Shard: {i} of 3 ({len(ran)} files).' in summary(out), out)
rc, out = run(mini({'gate': sorted(tests)}, tests), '--allow-network')
check('no --shard: every file runs and the summary names no shard', rc == 0 and '5 passed' in summary(out) and 'Shard' not in summary(out), out)
rc, out = run(mini({'gate': sorted(tests)}, tests), '--shard', '4/3', '--allow-network')
check('--shard 4/3: SETUP FAILED, exit 2, nothing run', rc == 2 and 'SETUP FAILED' in out and '--shard' in out and 'GATE SUMMARY' not in out, out)
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK, 'test_orphan.py': OK}), '--shard', '2/2', '--allow-network')
check('--shard: the list check still runs in every part (an orphan fails part 2 of 2 too)', rc != 0 and 'test_orphan.py is in no list' in out, out)

# 6. the real repository
p = subprocess.run([sys.executable, RUNNER, '--check-lists'], capture_output=True, text=True, timeout=60)
check('every test file in this repository is in exactly one list', p.returncode == 0, p.stdout + p.stderr)
p = subprocess.run([sys.executable, RUNNER, '--check-fixture'], capture_output=True, text=True, timeout=60)
check('the pinned data is complete and unchanged', p.returncode == 0, p.stdout + p.stderr)
suites = json.load(open(os.path.join(ROOT, 'tools', 'suites.json')))
man = json.load(open(os.path.join(ROOT, suites['fixture'], 'MANIFEST.json')))
daily = {'now', 'currents', 'wind', 'bait', 'landings', 'kelp', 'curfc', 'baja', 'storms', 'status', 'history', 'accuracy'}
committed = {f[:-5] for f in os.listdir(os.path.join(ROOT, 'web', 'data')) if f.endswith('.json')}
have = {f[:-5] for f in man['files'] if f.endswith('.json')}
check('the pinned data holds every file the app reads (the committed ones and the 12 built daily)',
      (daily | committed) <= have, sorted((daily | committed) - have))

# 7. the data schedule (Dec 12, 2026: the data rebuilds every hour): the timer, the age rule and its comment, read as text
import re
wf = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
crons = re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', wf, re.M)
check('daily.yml: the timer fires every 10 minutes, so a dropped firing costs minutes, not an hour (and only that timer)', crons == ['7,17,27,37,47,57 * * * *'], crons)
ages = re.findall(r'MAX_AGE_MIN:\s*"?(\d+)"?', wf)
check('daily.yml: the age rule is one number, 45 minutes, set once and used by the check', ages == ['45'] and wf.count('"$age" -ge "$MAX_AGE_MIN"') == 1, ages)
check('daily.yml: no 100-minute rule is left in the check or in the comments', '-ge 100' not in wf and not re.search(r'\b100 minutes', wf), '')
limits = re.findall(r"^  build:\n\s+needs: fresh\n\s+if: needs\.fresh\.outputs\.go == 'true'\n\s*runs-on: [^\n]+\n(?:\s*#[^\n]*\n)*\s*timeout-minutes:\s*(\d+)", wf, re.M)
check('daily.yml: the build job has 90 minutes, enough for a slow data build (30 cut a push run off on Dec 12; Dec 15 runs took 54 to 60 with the gate inside)', limits == ['90'], limits)
timer_comment = wf[wf.index('on:'):wf.index('cron:')]
check('daily.yml: the timer comment says why every 10 minutes (GitHub drops timer runs) and mentions 45 minutes', '45 minutes' in timer_comment and 'every 10 minutes' in timer_comment and 'drops' in timer_comment, timer_comment)

for d in made:
    shutil.rmtree(d, ignore_errors=True)
print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
