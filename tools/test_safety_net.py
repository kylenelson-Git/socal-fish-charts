"""Step 0, part 1 of the rebuild plan (the safety net): checks the test gate itself, so a pass can be trusted.

Each check builds a small fake repository in a temporary folder with a copy of tools/run_gate.py and runs it:
a file in no list, a missing file, a file in two lists, a hang, a crash, a printed failure, the pinned clock,
the pinned data, the blocked network and a damaged fixture must all come out right. Then it checks the real
repository's lists and pinned data.        python3 tools/test_safety_net.py
"""
import contextlib, difflib, hashlib, io, json, os, random, re, shutil, socket, subprocess, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
RUNNER = os.path.join(ROOT, 'tools', 'run_gate.py')
fails, made = [], []


def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-1500:].replace('\n', '\n     ')))   # (five spaces: the gate shows a failure's detail lines)
    if not ok:
        fails.append(name)


def free_port(n=30):
    """The first of `n` free ports in a row: inside a gate run each file of a run gets the next one. They are below the range the machine hands
    out to whoever connects (from 32768 on Linux). From inside it, one was sometimes taken before its test server started, and that run
    stopped: 4 of 896 here, and once on GitHub (Dec 26)."""
    top = max(20000, int(open('/proc/sys/net/ipv4/ip_local_port_range').read().split()[0])) if os.path.exists('/proc/sys/net/ipv4/ip_local_port_range') else 32768
    for _ in range(200):
        first = random.randrange(10000, top - n)
        held = []
        try:
            for p in range(first, first + n):
                held.append(socket.socket()); held[-1].bind(('127.0.0.1', p))
            return first
        except OSError:
            continue
        finally:
            for s in held: s.close()
    raise RuntimeError('no free ports')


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


def mini(lists, tests, fixture=None, bugs=None, extra=None, timeouts=None, args=None, more=None):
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
              'timeouts': timeouts or {}, 'args': args or {}, **(more or {})}
    json.dump(suites, open(os.path.join(d, 'tools', 'suites.json'), 'w'))
    return d


def run(d, *extra_args, timeout=180, extra_env=None):
    env = {k: v for k, v in os.environ.items() if k != 'SCB_GATE_MINDIR'}   # nothing of an outer gate run's minified build leaks in
    env['GITHUB_RUN_ATTEMPT'] = '1'   # nor its attempt: on GitHub's second attempt these checks still make up their own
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
WAIT = "pg.wait_for_function(%s, timeout=9000)\n"
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK + "if 0: " + WAIT % '"window.n > 0"'}), '--check-lists')
check('a wait the page would refuse to ask twice is named', rc != 0 and 'test_ok.py' in out and '() =>' in out, out)
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK + "if 0: " + WAIT % '"() => window.n > 0"' + "if 0: " + WAIT % '"""({a, b}) => a > b"""' + "if 0: " + WAIT % 'READY'}), '--check-lists')
check('a wait written as a function is fine', rc == 0 and 'LISTS OK' in out, out)

# 3. anything that isn't a clean pass is a failure
rc, out = run(mini({'gate': ['test_hang.py']}, {'test_hang.py': HANG}, timeouts={'test_hang.py': 3}))
check('a test that hangs past its time limit fails', rc != 0 and 'timed out' in out and '1 failed' in summary(out), out)
rc, out = run(mini({'gate': ['test_crash.py']}, {'test_crash.py': CRASH}))
check('a test that crashes fails', rc != 0 and '1 failed' in summary(out), out)
rc, out = run(mini({'gate': ['test_failline.py']}, {'test_failline.py': FAIL_LINE}))
check('a test that prints FAIL but exits 0 fails', rc != 0 and '1 failed' in summary(out), out)
# A busy page asks for many files at once: the gate's server keeps them all waiting, and turns none away (Python's own lets 5 wait; the rest stall or are lost)
CROWD = """import re, socket, sys
port = int(re.search(r':(\\d+)/', sys.argv[1]).group(1))
def turned_away():
    a, b = [x.split() for x in open('/proc/net/netstat') if x.startswith('TcpExt:')]; return int(b[a.index('ListenOverflows')])
was, many = turned_away(), []
for _ in range(300):
    s = socket.socket(); s.setblocking(False); s.connect_ex(('127.0.0.1', port)); many.append(s)
got = 0
for s in many:
    s.settimeout(20); s.sendall(b'GET /index.html HTTP/1.0\\r\\n\\r\\n'); got += b'<title>mini' in b''.join(iter(lambda: s.recv(9999), b''))
print('answered', got, 'turned away', turned_away() - was); assert got == 300
print('ALL PASS' if turned_away() == was else 'FAIL turned away')
"""
rc, out = run(mini({'gate': ['test_crowd.py']}, {'test_crowd.py': CROWD}))
check('300 requests at once: none is turned away', rc == 0 and 'answered 300 turned away 0' in out, out)
LATE = "import socket, sys, re\nport = int(re.search(r':(\\d+)/', sys.argv[1]).group(1))\ns = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(1)\nc = []\nfor _ in range(9):\n    x = socket.socket(); x.setblocking(False); x.connect_ex(s.getsockname()); c.append(x)\nimport time; time.sleep(1.5)\nprint('FAIL on purpose'); sys.exit(1)\n"
rc, out = run(mini({'gate': ['test_late.py']}, {'test_late.py': LATE}))
check('a failed file says when connections were turned away while it ran', rc == 1 and 'connections turned away while it ran' in out, out)
# On a busy computer a page can stand still for a second: a test's wait counts the page's own time (tools/patient.py), and a button that isn't there still fails in its own limit
PATIENT = f"""import asyncio, sys, time
sys.path.insert(0, {os.path.join(os.path.realpath(ROOT), 'tools')!r})
from playwright.async_api import async_playwright
import patient
async def main():
    async with async_playwright() as p:
        pg = await (await p.chromium.launch()).new_page(); await pg.goto(sys.argv[1]); patient.limit(pg, 1500)
        await pg.evaluate("() => {{ setTimeout(() => {{ const e = performance.now() + 1500; while (performance.now() < e); setTimeout(() => setTimeout(() => {{ window.done = 1; }}, 60), 60); }}, 20); }}")
        await pg.wait_for_timeout(300); print('stood still:', 'done' if await pg.evaluate('window.done') else 'looked too soon')
        t = time.monotonic(); await pg.wait_for_timeout(1000); print('quick:', time.monotonic() - t < 1.4)
        await pg.evaluate("() => {{ window.taps = 0; const b = document.createElement('button'); b.id = 'b'; b.textContent = 'b'; b.onclick = () => window.taps++; document.body.append(b); setTimeout(() => {{ const e = performance.now() + 2500; while (performance.now() < e); }}, 0); }}")
        await pg.click('#b'); print('tapped after a standstill:', await pg.evaluate('window.taps'))
        await pg.evaluate("() => {{ document.querySelector('#b').disabled = true; setTimeout(() => {{ document.querySelector('#b').disabled = false; }}, 3000); }}")
        t = time.monotonic()
        try: await pg.click('#b'); print('a dead button was tapped')
        except Exception as e: print('a dead button fails:', type(e).__name__, time.monotonic() - t < 2.9)
asyncio.run(main())
"""
rc, out = run(mini({'gate': ['test_patient.py']}, {'test_patient.py': PATIENT + "print('ALL PASS')"}))
check('a wait counts the time the page was really running', 'stood still: done' in out and 'quick: True' in out, out)
check('a tap waits out a page that stands still, and a button dead longer than its limit still fails', 'tapped after a standstill: 1' in out and 'a dead button fails: TimeoutError True' in out, out)
# A message counts as heard once it stayed up long enough to read; an app that freezes for 10 seconds fails, and a shorter standstill is named
STILL = PATIENT.split("        await pg.evaluate(")[0] + """        await pg.evaluate("() => { const t = document.createElement('div'); t.id = 'toast'; t.textContent = 'old'; document.body.append(t); window.say = (s, ms) => { t.textContent = s; t.hidden = false; setTimeout(() => { t.hidden = true; }, ms); }; }")
        await patient.hear(pg); await pg.evaluate("document.querySelector('#toast').classList.toggle('x')"); await pg.wait_for_timeout(1300); print('from before:', repr(await patient.flashed(pg)))
        await pg.evaluate("() => { say('said just before', 5000); (" + patient.HEAR + ")(); document.querySelector('#toast').classList.toggle('x'); }"); await pg.wait_for_timeout(1300); print('and again:', repr(await patient.flashed(pg)))
        await pg.evaluate("() => { say('a flash', 40); setTimeout(() => say('a message', 1800), 300); }"); await pg.wait_for_timeout(2600)
        print('heard:', await patient.heard(pg), '/', await patient.flashed(pg))
        block = "ms => { setTimeout(() => { const e = performance.now() + ms; while (performance.now() < e); }, 20); }"
        await pg.evaluate(block, 4000); await pg.wait_for_timeout(300); print('went on')
        await pg.evaluate(block, 14000)
        try: await pg.wait_for_timeout(300); print('a frozen app went by')
        except Exception as e: print('a frozen app fails:', type(e).__name__)
asyncio.run(main())
print('ALL PASS')
"""
rc, out = run(mini({'gate': ['test_still.py']}, {'test_still.py': STILL}))
check('a message counts as heard only when it stayed up long enough to read, and one from before does not', 'heard: a message / a flash | a message' in out and "from before: ''" in out and "and again: ''" in out, out)
check('an app that freezes for 10 seconds fails, and a shorter standstill is named', 'went on' in out and 'a frozen app fails: TimeoutError' in out and re.search(r'A PAGE STOOD STILL: \d times? for 3 seconds or more, the longest [\d.]+ s', out), out)
# A page that lost one of the app's files fails with an error that names something else: the gate says which file and why. One the test held back itself isn't lost
LOST = f"""import asyncio, socket, sys, threading
sys.path.insert(0, {os.path.join(os.path.realpath(ROOT), 'tools')!r})
from playwright.async_api import async_playwright
import patient
drop = socket.socket(); drop.bind(('127.0.0.1', 0)); drop.listen(9)
def hang_up():
    while True: c = drop.accept()[0]; c.recv(999); c.close()
threading.Thread(target=hang_up, daemon=True).start()
async def main():
    async with async_playwright() as p:
        pg = await (await p.chromium.launch()).new_page(); await pg.route('**/held.js', lambda r: r.abort()); await pg.goto(sys.argv[1])
        await pg.evaluate("p => Promise.all(['held.js', `http://127.0.0.1:${{p}}/home.js?v=1`].map(u => new Promise(r => {{ const s = document.createElement('script'); s.onerror = s.onload = r; s.src = u; document.head.append(s); }})))", drop.getsockname()[1])
        await pg.wait_for_timeout(300)
asyncio.run(main())
"""
rc, out = run(mini({'gate': ['test_lost.py']}, {'test_lost.py': LOST + "print('FAIL a button is missing'); sys.exit(1)"}))
check('a failed file names the app files its pages lost, and why', rc == 1 and re.search(r"test_lost\.py \(exit code 1; app files did not load: home\.js \(net::ERR_\w+, \dx, first at [\d.]+ s\)", summary(out) + out) and 'held.js' not in out.split('app files did not load', 1)[1], out)
rc, out = run(mini({'gate': ['test_lost.py']}, {'test_lost.py': LOST + "print('ALL PASS')"}))
check('one that passes all the same still says so', rc == 0 and '1 passed' in summary(out) and 'APP FILES THAT DID NOT LOAD: home.js' in out, out)
ONCE = LOST.replace("asyncio.run(main())", "import os\nif not os.path.exists('once'): open('once', 'w').close(); asyncio.run(main())\nelse: print('FAIL something else'); sys.exit(1)")
rc, out = run(mini({'gate': ['test_lost.py']}, {'test_lost.py': ONCE}), '--repeat', '2')
check('a file lost in one round is not blamed for the next', rc == 1 and out.count('home.js') == 1 and 'FAIL something else' in out, out)
EARLY = "print('FAIL the early one: 3')\nfor i in range(40): print('PASS', i)\nprint('40 passed, 1 failed')\n"
for more in ([], ['--jobs', '2']):
    rc, out = run(mini({'gate': ['test_early.py', 'test_ok.py']}, {'test_early.py': EARLY, 'test_ok.py': OK}), *more)
    check(f'a failure far up in a long printout is still shown {more}', rc == 1 and out.count('FAIL the early one: 3') == 1, out)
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
# Chrome drops every file it's loading at the moment one of the computer's network addresses appears or changes. Linux gives a new link an
# IPv6 address of its own accord and checks it for a second or two, so a page opened meanwhile could lose its code (GitHub, Dec 24).
STILL = """import subprocess, time
def look(): return subprocess.run(['ip', '-o', 'addr', 'show'], capture_output=True, text=True).stdout
was = look(); assert 'scbgate0' in was, was
end = time.time() + 4
while time.time() < end:
    now = look(); assert now == was, 'an address changed:\\n' + was + now
    time.sleep(0.1)
print('tentative' in was, 'FAIL not settled' if 'tentative' in was else 'ALL PASS')
"""
rc, out = run(mini({'gate': ['test_still.py']}, {'test_still.py': STILL}))
check('no network address appears or changes while a test runs', rc == 0, out)
LOOK = "def look(): return subprocess.run(['ip', '-o', 'addr', 'show'], capture_output=True, text=True).stdout\n"; assert LOOK in STILL
CHANGES = STILL.replace(LOOK, "looks = []\ndef look(): looks.append(1); return 'scbgate0' + (' inet6 fe80::1/64' if len(looks) > 5 else '')\n")   # made up: inside a gate run no new network can be made
rc, out = run(mini({'gate': ['test_still.py']}, {'test_still.py': CHANGES}))
check('an address that appears while a test runs is seen', rc == 1 and 'an address changed' in out, out)
sys.path.insert(0, os.path.dirname(RUNNER)); import run_gate   # noqa: E402
UP = '2: scbgate0@scbgate1: <UP> state UP\n3: scbgate1@scbgate0: <UP> state UP\n'
looks = [UP.replace('state UP', 'state LOWERLAYERDOWN'), UP, UP + 'inet6 fe80::1/64 tentative', UP + 'inet6 fe80::1/64 tentative', UP + 'inet6 fe80::1/64', UP + 'inet6 fe80::1/64', 'never asked']
rest = iter(looks)
check('the gate waits for both links, and for every address to be checked and stay the same', run_gate.settled(lambda: next(rest), pause=0) and list(rest) == ['never asked'])
check('a network that never settles is said, not run on', not run_gate.settled(lambda: UP + 'tentative', limit=0.3, pause=0.05))
rc, out = run(mini({'gate': ['test_online.py']}, {'test_online.py': ONLINE}))
check('the browser reports online (like a phone with signal) but every outside request is refused', rc == 0, out)
rc, out = run(mini({'gate': ['test_args.py']}, {'test_args.py': ARGS}, args={'test_args.py': 'none'}))
check('a test can be run with no arguments', rc == 0, out)

# 4b. several files at once (--jobs, or "jobs" in suites.json): each still runs once, apart from the others, and can still fail the gate.
# The tests here leave notes in a shared folder: when each started and ended (by the machine's clock, which the pinned one doesn't touch).
NOTE = """import os, subprocess, sys, time, urllib.request, json
notes, me = os.environ['SCB_NOTES'], os.path.basename(__file__)
now = lambda: float(open('/proc/uptime').read().split()[0])
def note(k): open(os.path.join(notes, f'{me}.{k}'), 'a').write(f'{now()}\\n')
def seen(k): return len([n for n in os.listdir(notes) if n.endswith('.' + k)])
note('start')
"""
MEET = NOTE + """for _ in range(200):
    if seen('start') >= %d: break
    time.sleep(.1)
ok = seen('start') >= %d; note('end'); print('met', ok); sys.exit(0 if ok else 1)
"""
SLOW = NOTE + "time.sleep(1.5); note('end'); print('ALL PASS')\n"
OWN = NOTE + """root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); f = os.path.join(root, 'web', 'data', 'now.json')
open(f, 'w').write(json.dumps({'mine': me}))   # another file's copy of the site must not show this
time.sleep(2); got = [json.load(open(f)), json.load(urllib.request.urlopen(sys.argv[1] + 'data/now.json', timeout=5))]
print(got); sys.exit(0 if got == [{'mine': me}] * 2 else 1)
"""
WAITED = NOTE + "print('page ' + me); time.sleep(1); print('FAIL ' + me)\n"
# what can happen to a file's own run after its test: it finds the run's folder from its own path (the site copy lies in it)
RESULT = NOTE + """import signal
box = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
"""
PASSED_THEN_KILLED = RESULT + "open(os.path.join(box, 'result.json'), 'w').write(json.dumps({'verdict': 'passed', 'why': '', 'secs': 1, 'text': 'ALL PASS'})); os.kill(os.getppid(), signal.SIGKILL); time.sleep(1)\n"
ODD_RESULT = "import os, signal\nopen(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'result.json'), 'w').write('[1]'); os.kill(os.getppid(), signal.SIGKILL)\n"
NO_SERVER = """import os, signal, sys
port = sys.argv[1].rstrip('/').rsplit(':', 1)[1]
for pid in filter(str.isdigit, os.listdir('/proc')):
    try: c = open(f'/proc/{pid}/cmdline', 'rb').read().split(b'\\0')
    except OSError: continue
    if any(b'serve_forever' in x for x in c) and port.encode() in c and os.path.dirname(os.path.dirname(os.path.abspath(__file__))).encode() in b' '.join(c): os.kill(int(pid), signal.SIGKILL)
print('ALL PASS')
"""
STUCK = "import os, signal; os.kill(os.getppid(), signal.SIGSTOP); print('ALL PASS')\n"   # the file's own run never ends
STRAY = NOTE + """if os.fork() == 0:
    os.setsid(); [os.close(k) for k in (0, 1, 2)]; os.execv(sys.executable, [sys.executable, '-c', 'import time; time.sleep(60)', os.path.abspath(__file__)])
os.kill(os.getppid(), 9)
"""
KILLED = NOTE + "import signal; print('about to stop the runner', flush=True); os.kill(os.getppid(), signal.SIGKILL); time.sleep(1)\n"


def noted(d):   # {file: [starts, ends]}
    out = {}
    for n in os.listdir(d):
        f, k = n.rsplit('.', 1); out.setdefault(f, {'start': [], 'end': []})[k] = [float(x) for x in open(os.path.join(d, n)).read().split()]
    return out


def many(tests, *extra, lists=None, **kw):
    notes = tempfile.mkdtemp(prefix='scb-notes-'); os.chmod(notes, 0o777); made.append(notes)
    rc, out = run(mini(lists or {'gate': list(tests)}, tests, **kw), *extra, extra_env={'SCB_NOTES': notes})
    return rc, out, noted(notes)


rc, out, seen = many({'test_a.py': MEET % (2, 2), 'test_b.py': MEET % (2, 2)}, '--jobs', '2')
check('--jobs 2 runs two files at the same time', rc == 0 and '2 passed, 0 failed' in summary(out) and '2 at a time' in summary(out), out)
rc, out, seen = many({f'test_{c}.py': SLOW for c in 'abcdefg'}, '--jobs', '3')
check('every file runs once, whatever the number at a time', rc == 0 and '7 passed' in summary(out) and len(seen) == 7 and all(len(v['start']) == len(v['end']) == 1 for v in seen.values()), [seen, out])
top = max(sum(1 for w in seen.values() if w['start'][0] <= v['start'][0] < w['end'][0]) for v in seen.values()) if seen else 0
check('and never more at a time than asked', 2 <= top <= 3, [top, seen])
rc, out, seen = many({f'test_{c}.py': OWN for c in 'abc'}, '--jobs', '3')
check('each file has its own copy of the site and its own server', rc == 0 and '3 passed' in summary(out), out)
rc, out, seen = many({'test_a.py': NET, 'test_b.py': CLOCK, 'test_c.py': DATA, 'test_d.py': ARGS}, '--jobs', '4', args={'test_d.py': 'none'})
check('the blocked network, the pinned clock, the pinned data and a file\'s own arguments hold for each', rc == 0 and '4 passed' in summary(out) and 'Network: off' in summary(out), out)
BAD = {'a crash': CRASH, 'a printed FAIL': FAIL_LINE, 'a list of FAILS': FAILS_LIST, 'an exit code': "import sys; sys.exit(3)\n", 'its runner stopped': KILLED,
       'a result that says passed from a run that then died': PASSED_THEN_KILLED, 'a result that makes no sense': ODD_RESULT, 'the test server stopped': NO_SERVER}
for why, body in BAD.items():
    rc, out, seen = many({'test_a.py': OK, 'test_bad.py': body, 'test_c.py': OK, 'test_d.py': OK}, '--jobs', '3')
    check(f'one bad file among several still fails the gate ({why}), and the others still run', rc == 1 and '3 passed, 1 failed' in summary(out) and 'FAILED: test_bad.py' in out and '::error::test_bad.py failed' in out, out)
rc, out, seen = many({'test_a.py': OK, 'test_hang.py': HANG, 'test_c.py': OK}, '--jobs', '2', timeouts={'test_hang.py': 3})
check('a hang among several times out and fails', rc == 1 and '2 passed, 1 failed' in summary(out) and 'FAILED: test_hang.py (timed out after 3 s)' in out, out)
os.environ['SCB_GATE_RUN_EXTRA_S'] = '4'
rc, out, seen = many({'test_a.py': OK, 'test_stuck.py': STUCK, 'test_c.py': OK}, '--jobs', '2', timeouts={'test_stuck.py': 3})
del os.environ['SCB_GATE_RUN_EXTRA_S']
check('a file whose own run never ends is stopped and fails', rc == 1 and '2 passed, 1 failed' in summary(out) and 'FAILED: test_stuck.py' in out, out)
WHY = "print('NOTE try 1 of 3 was slow'); print('FAIL the tide\\n     it read 3.1, not 4.0\\n     second line'); print('\\n'.join(f'PASS {i}' for i in range(60))); print('     a detail of nothing'); print('\\n'.join('PASS' for i in range(30)))\n"
rc, out, seen = many({'test_a.py': WHY, 'test_b.py': OK}, '--jobs', '2')
check('a note and a failure early in a long output are shown, the failure with its detail lines (an intermittent one can\'t be asked again)',
      rc == 1 and 'NOTE try 1 of 3 was slow\nFAIL the tide\n     it read 3.1, not 4.0\n     second line' in out and 'a detail of nothing' not in out and 'PASS 5\n' not in out, out)
MANY = "print('\\n'.join('FAIL %d\\n' % i + '\\n'.join('     more' for _ in range(5)) for i in range(50))); print('FAIL last\\n' + '     more\\n' * 130 + 'FAIL after\\n' + 'PASS\\n' * 30)\n"
rc, out, seen = many({'test_a.py': MANY, 'test_b.py': OK}, '--jobs', '2')
check('and no number of detail lines hides a failure', rc == 1 and all(f'\nFAIL {i}\n' in out for i in [*range(50), 'last', 'after']) and out.count('     more') <= 60, out)
NOTES = "print('\\n'.join('NOTE %d\\n     detail' % i for i in range(130))); print('FAIL the last\\n     why it failed\\n' + 'PASS\\n' * 30)\n"
rc, out, seen = many({'test_a.py': NOTES, 'test_b.py': OK}, '--jobs', '2')
check('and no number of notes hides a failure or its details', rc == 1 and '\nFAIL the last\n     why it failed\n' in out and out.count('\nNOTE ') == 60, out)


def gate_report(log, verdict='failed'):
    with contextlib.redirect_stdout(io.StringIO()) as buf:
        run_gate.show('test_example.py', verdict, 'exit code 1' if verdict == 'failed' else '', 1, log)
    return buf.getvalue()


trace = ('Traceback (most recent call last):\n  File "example.py", line 8, in folded_toolbar\n'
         '    assert selected\nAssertionError: wind tap missed\n')
tail = ''.join(f'PASS case {i}\n' for i in range(25))
report = gate_report('FAIL folded_toolbar\n' + trace + 'unrelated output\n' + tail)
check('the whole early traceback survives alongside the case and the last 25 lines',
      report.startswith('FAIL folded_toolbar\n' + trace + tail), report)
report = gate_report('FAIL near end\n' + trace + 'PASS later\n' * 23)
check('a traceback crossing the last 25 lines appears once', report.count(trace) == 1 and
      report.count('AssertionError:') == 1, report)
check('a passing test does not start printing earlier exceptions', 'AssertionError:' not in gate_report(trace + tail, 'passed'))

stray = f'test_stray{os.getpid()}.py'
rc, out, seen = many({stray: STRAY, 'test_b.py': SLOW}, '--jobs', '2')
def running(word): return [p for p in filter(str.isdigit, os.listdir('/proc')) if os.path.exists(f'/proc/{p}/cmdline') and word in open(f'/proc/{p}/cmdline', 'rb').read()]
check('nothing a dead run left behind goes on beside the next files', rc == 1 and stray in seen and not running(stray.encode()), [running(stray.encode()), out])
def broken_setup(d):   # the second file's own run can't be set up: it takes the pinned clock's library away from itself
    p = os.path.join(d, 'tools', 'run_gate.py'); t = open(p).read(); a = "    lib = faketime_lib()\n"; assert a in t
    open(p, 'w').write(t.replace(a, a + "    if a.only == ['test_b.py']: lib = None\n"))
notes = tempfile.mkdtemp(prefix='scb-notes-'); os.chmod(notes, 0o777); made.append(notes)
d = mini({'gate': [f'test_{c}.py' for c in 'abcdef']}, {**{f'test_{c}.py': SLOW for c in 'bcdef'}, 'test_a.py': WAITED}); broken_setup(d)
rc, out = run(d, '--jobs', '2', extra_env={'SCB_NOTES': notes})
check('a run that can\'t be set up stops the gate with exit 2 and starts no more, and the file beside it is still heard', rc == 2 and 'libfaketime is missing' in out and '::error::test_a.py failed' in out and not {'test_e.py', 'test_f.py'} & set(noted(notes)), out)
rc, out, seen = many({f'test_{c}.py': SLOW for c in 'abcd'}, '--jobs', '1')
check('--jobs 1 runs every file, one at a time', rc == 0 and '4 passed' in summary(out) and len(seen) == 4 and 'at a time' not in summary(out), out)
rc, out, seen = many({'test_a.py': OK, 'test_dead.py': NO_SERVER, 'test_c.py': OK, 'test_d.py': OK}, '--jobs', '1')
check('one at a time, a test server that stops fails the gate, and the files that never ran are counted', rc == 1 and 'the local test server stopped' in out and '2 more' in out, out)
rc, out, seen = many({f'test_{c}.py': SLOW for c in 'abcdefghij'[:(os.cpu_count() or 1) + 2]}, more={'jobs': {'gate': 99}})
cores = (os.cpu_count() or 1) - 1
check('suites.json never gets more at once than the machine\'s cores less one', rc == 0 and (f'{cores} at a time' in summary(out) or cores < 2), [cores, summary(out)])
rc, out, seen = many({'test_a.py': OK, 'test_skip.py': SKIP}, '--jobs', '2')
check('a skip among several is still counted and named', rc == 0 and '1 passed, 0 failed' in summary(out) and '1 skipped' in summary(out) and 'SKIPPED: test_skip.py' in out, out)
rc, out, seen = many({'test_a.py': SLOW, 'test_alone.py': SLOW, 'test_c.py': SLOW, 'test_d.py': SLOW, 'test_alone2.py': SLOW}, '--jobs', '3', more={'alone': ['test_alone.py', 'test_alone2.py']})
over = [f'{f} never ran' for f in ('test_alone.py', 'test_alone2.py') if f not in seen] or [(a, b) for a in ('test_alone.py', 'test_alone2.py') for b in seen if a != b and seen[a]['start'][0] < seen[b]['end'][0] and seen[b]['start'][0] < seen[a]['end'][0]]
check('a file marked to run alone never shares its time with another', rc == 0 and '5 passed' in summary(out) and not over, [over, out])
rc, out, seen = many({'test_a.py': SLOW, 'test_b.py': SLOW}, more={'alone': ['test_gone.py']})
check('a name in "alone" that is no gate file fails the run (a typo would drop the protection)', rc == 2 and 'test_gone.py' in out and not seen, out)
rc, out, seen = many({'test_a.py': SLOW, 'test_b.py': SLOW, 'test_c.py': SLOW}, '--jobs', '3', more={'first': ['test_gone.py']})
check('and so does one in "first"', rc == 2 and 'test_gone.py' in out and not seen, out)
rc, out, seen = many({'test_a.py': SLOW, 'test_b.py': SLOW, 'test_long.py': SLOW}, '--jobs', '2', more={'first': ['test_long.py']})
check('a long file named in "first" starts in the first round', rc == 0 and seen['test_long.py']['start'][0] < max(v['start'][0] for v in seen.values()), seen)
rc, out, seen = many({f'test_{c}.py': SLOW for c in 'abcd'}, more={'jobs': {'gate': 2}})
check('suites.json sets how many the gate runs at once', rc == 0 and (f'{min(2, (os.cpu_count() or 2) - 1)} at a time' in summary(out) or (os.cpu_count() or 1) < 3), out)
rc, out, seen = many({'test_a.py': SLOW, 'test_b.py': SLOW}, '--list', 'server', lists={'gate': [], 'server': ['test_a.py', 'test_b.py']}, more={'jobs': {'gate': 2}})
check('and only for the gate: another list still runs one at a time', rc == 0 and 'at a time' not in summary(out) and max(v['start'][0] for v in seen.values()) >= min(v['end'][0] for v in seen.values()), [seen, out])
rc, out, seen = many({'test_a.py': OK, 'test_b.py': SLOW}, '--jobs', '2', '--repeat', '2')
check('--repeat with several at once runs each file that many times', rc == 0 and '4 passed' in summary(out) and len(seen['test_b.py']['start']) == 2, out)
rc, out, seen = many({'test_a.py': OK}, '--jobs', '0')
check('--jobs 0 is refused', rc == 2 and 'GATE SUMMARY' not in out, out)
rc, out, seen = many({f'test_{c}.py': "print('page %s')\nimport time; time.sleep(.3)\nprint('page %s')\n" % (c, c) for c in 'abcd'}, '--jobs', '4')
blocks = [b.split('::endgroup::')[0] for b in out.split('::group::')[1:]]
check('each file\'s output is printed whole, not mixed with another\'s', len(blocks) == 4 and all(b.count(f'page {b[5]}') == 2 and b.count('page ') == 2 for b in blocks), out)

# 4c. the gate in parts (Tests on several machines, tests.yml; plans/tests-in-parts.md): --part K/N runs one part of the list, --join adds the
# parts up. The join is what says pass, so every way a file can be missed, doubled, skipped or failed must turn it red.
def in_git(d):   # the parts and the join say which commit they ran on
    for c in (['init', '-q'], ['add', '-A'], ['-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '-m', 'x']):
        subprocess.run(['git', '-C', d, *c], check=True, capture_output=True, env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull))   # this machine's own git settings (signing, say) stay out of it
    return d


def part(d, k, n, *extra, env=None):
    out = os.path.join(d, 'gate-part.json')
    if os.path.exists(out):
        os.remove(out)
    rc, said = run(d, '--part', f'{k}/{n}', '--part-result', out, *extra, extra_env=env)
    return rc, said, open(out).read() if os.path.exists(out) else None


def join(d, answers, env=None):   # answers: what GitHub hands the last job, {"p1": "<the first part's answer>", ...}
    f = os.path.join(d, 'gate-parts.json'); open(f, 'w').write(answers if isinstance(answers, str) else json.dumps(answers))
    return run(d, '--join', f, extra_env=env)


SEVEN = {f'test_{c}.py': OK for c in 'abcdefg'}
d = in_git(mini({'gate': list(SEVEN), 'unsorted': ['test_later.py']}, {**SEVEN, 'test_later.py': CRASH}, more={'jobs': {'gate': 2}}))
got = [part(d, k, 3) for k in (1, 2, 3)]
good = {f'p{k + 1}': g[2] for k, g in enumerate(got)}
ran = [f for g in got if g[2] for f, *_ in json.loads(g[2])['results']]
check('three parts run every file of the list once between them', all(g[0] == 0 for g in got) and sorted(ran) == sorted(SEVEN), [ran, [g[1][-600:] for g in got]])
check('a part never says GATE SUMMARY: only the whole gate does', not any(summary(g[1]) for g in got) and all(f'GATE PART {k + 1} OF 3: ' in g[1] for k, g in enumerate(got)), [g[1][-600:] for g in got])
rc, out = join(d, good)
check('the join of all parts passes, in the usual summary line', rc == 0 and summary(out).startswith('GATE SUMMARY: 7 passed, 0 failed, 0 known bugs, 0 skipped, 1 unsorted') and '3 machines' in summary(out) and all(f in out for f in SEVEN), out)


x = json.loads(part(d, 1, 3, env={'GITHUB_RUN_ATTEMPT': '3'})[2] or '{}')
check('a part says which attempt, commit, list and build it is of', [x.get(k) for k in ('attempt', 'commit', 'lists', 'network', 'build', 'part', 'of')] ==
      ['3', subprocess.run(['git', '-C', d, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(), ['gate'], 'off', 'as written', 1, 3], x)


def wrong(name, answers, *words, env=None, at=None):
    rc, out = join(at or d, answers, env)
    check(f'the join fails: {name}', rc == 1 and 'NOT A PASS' in out and all(w in out for w in words) and 'Traceback' not in out, [rc, out])


def changed_part(p, **new):   # the good answers with one part's own words changed
    x = json.loads(good[p] or '{}'); x.update(new); return {**good, p: json.dumps(x)}


res = lambda p: json.loads(good[p] or '{"results": []}')['results']
lost = res('p2')[0][0] if res('p2') else '?'
wrong('a part gave no answer', {k: v for k, v in good.items() if k != 'p2'}, 'part 2 of 3', lost)
wrong('an empty answer', {**good, 'p2': ''}, 'part 2 of 3')
wrong('no answers at all', {})
wrong('an answer cut short', {**good, 'p2': (good['p2'] or '')[:40]}, 'p2')
wrong('answers that are no list of answers', '[1, 2]')
wrong('unreadable answers', '{"p1": ')
wrong('an answer of another shape', {**good, 'p2': '[1]'}, 'p2')
wrong('results of another shape', changed_part('p2', results=[1, 'x']), 'p2')
wrong('a part left a file out', changed_part('p2', results=res('p2')[1:]), lost, 'never ran')
wrong('a file ran twice', changed_part('p1', results=res('p1') + res('p2')[:1]), lost, 'ran 2 times')
wrong('a file twice, and another left out', changed_part('p2', results=res('p2')[1:] + res('p1')[:1]), lost, 'never ran', 'ran 2 times')
wrong('the same part twice', {**good, 'p2': good['p1']}, 'part 1 of 3', 'part 2 of 3')
wrong('a file that is not in the list', changed_part('p2', results=res('p2') + [['test_later.py', 'passed', 1]]), 'test_later.py', 'not in the list')
wrong('a time that makes no sense', changed_part('p2', took=float('nan')), 'p2')
for v in ('failed', 'skipped', 'Passed', '', None, True):
    wrong(f'a file whose verdict is {v!r}', changed_part('p2', results=[[lost, v, 1]] + res('p2')[1:]), lost)
wrong('a part from another commit', changed_part('p2', commit='0' * 40), 'commit')
wrong('a part that couldn\'t tell its commit', changed_part('p2', commit=''), 'commit')
wrong('a part from an earlier attempt ("re-run failed jobs")', good, 'attempt', env={'GITHUB_RUN_ATTEMPT': '2'})
wrong('parts of different splits', changed_part('p2', of=4), 'agree on the split')
wrong('a part of another list', changed_part('p2', lists=['server']), 'list')
wrong('a part with the network on', changed_part('p2', network='on'), 'network')
wrong('parts of different builds', changed_part('p2', build='minified'), 'build')
bare = mini({'gate': list(SEVEN)}, SEVEN)
wrong('no commit to compare with', good, 'commit', at=bare)

BADS = {'a failing file': (FAIL_LINE, 1, 'test_bad.py'), 'a skipped file': (SKIP, 0, 'skipped'), 'a file whose runner is stopped': (KILLED, 1, 'test_bad.py')}
for why, (body, code, word) in BADS.items():
    notes = tempfile.mkdtemp(prefix='scb-notes-'); os.chmod(notes, 0o777); made.append(notes)
    files = {'test_a.py': OK, 'test_bad.py': body, 'test_c.py': OK, 'test_d.py': OK}
    b = in_git(mini({'gate': list(files)}, files, more={'jobs': {'gate': 2}}))
    two = [part(b, k, 2, env={'SCB_NOTES': notes}) for k in (1, 2)]
    check(f'{why}: only its own part is affected, and the others still run', sorted(g[0] for g in two) == [0, code] and all(g[2] for g in two), [g[1][-800:] for g in two])
    wrong(f'{why}, for real', {'p1': two[0][2], 'p2': two[1][2]}, word, at=b)
# a file added to the list but not to the parts' answers: the same commit check catches it, and so does the list itself
more_files = {**SEVEN, 'test_new.py': OK}
e = in_git(mini({'gate': list(more_files)}, more_files))
here = subprocess.run(['git', '-C', e, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
wrong('a listed file that no part had', {p: json.dumps({**json.loads(v or '{}'), 'commit': here}) for p, v in good.items()}, 'test_new.py', 'never ran', at=e)

for arg in ('0/3', '4/3', '1', 'x/3', '1/0', '-1/3', '1/3/3'):
    rc, out, ans = part(d, *arg.split('/', 1)) if arg.count('/') == 1 else (*run(d, '--part', arg), None)
    check(f'--part {arg} is refused', rc == 2 and 'PASS' not in out and not ans, out)
rc, out, ans = part(d, 1, 8)
check('more parts than files is refused: a part with nothing to run must not look like a pass', rc == 2 and not ans, out)
for extra in (['--only', 'test_a.py'], ['--repeat', '2'], ['--allow-network']):
    rc, out, ans = part(d, 1, 3, *extra)
    check(f'--part with {extra[0]} is refused', rc == 2 and not ans, out)

# the deploy's gate (daily.yml): the same on the minified build
dep = {p: json.dumps({**json.loads(v or '{}'), 'build': 'minified', 'code': 'c0de'}) for p, v in good.items()}


def dep_join(name, ok, answers, *words, at=d, commit=None):
    f, tested = os.path.join(at, 'gate-parts.json'), os.path.join(at, 'gate-tested'); open(f, 'w').write(json.dumps(answers))
    if os.path.exists(tested): os.remove(tested)
    rc, out = run(at, '--minified', '--join', f, '--tested', tested)
    said = open(tested).read() if os.path.exists(tested) else ''
    check(f'the deploy\'s join: {name}', (rc == 0 and re.fullmatch(r'[0-9a-f]{40} c0de\n', said) if ok else rc == 1 and not said and 'NOT A PASS' in out) and all(w in out for w in words), [rc, said, out])


dep_join('all passed on the minified build, and it says which commit and code', True, dep, 'Build: minified.')
dep_join('parts that tested the plain build fail it', False, good, 'as written')
wrong('minified parts in the Tests run', dep, 'minified')
dep_join('parts that tested different code fail it', False, {**dep, 'p2': dep['p2'].replace('c0de', 'beef')}, 'different code')
dep_join('a part left out fails it', False, {k: v for k, v in dep.items() if k != 'p1'}, 'part 1 of 3')
said_skip = lambda f: {p: v.replace(f'["{f}", "passed"', f'["{f}", "skipped"') for p, v in dep.items()}
dep_join('a skipped file fails it', False, said_skip('test_a.py'), 'test_a.py skipped')
reads = {**SEVEN, 'test_pipeline_fixes.py': SKIP}; pf = in_git(mini({'gate': list(reads)}, reads)); one = json.loads(part(pf, 1, 1)[2])
dep_join('but the one file that by design leaves out a part on minified code may say so', True, {'p1': json.dumps({**one, 'build': 'minified', 'code': 'c0de'})}, '1 skipped', at=pf)
wrong('that file skipped in the Tests run', {'p1': json.dumps(one)}, 'test_pipeline_fixes.py skipped', at=pf)
dep_join('and it may not fail', False, {'p1': json.dumps({**one, 'build': 'minified', 'code': 'c0de'}).replace('"skipped"', '"failed"')}, 'test_pipeline_fixes.py failed', at=pf)


def whole(tests, **kw):   # everything as one part, 1/1: a file in a part runs as it does in the gate
    notes = tempfile.mkdtemp(prefix='scb-notes-'); os.chmod(notes, 0o777); made.append(notes)
    rc, out, ans = part(in_git(mini({'gate': list(tests)}, tests, **kw)), 1, 1, env={'SCB_NOTES': notes})
    return rc, out, json.loads(ans or '{"results": []}'), noted(notes)


rc, out, ans, seen = whole({'test_a.py': NET, 'test_b.py': CLOCK, 'test_c.py': DATA, 'test_d.py': ARGS}, args={'test_d.py': 'none'}, more={'jobs': {'gate': 2}})
check('in a part the blocked network, the pinned clock, the pinned data and a file\'s own arguments hold too', rc == 0 and '4 passed' in out and 'Network: off' in out and ans.get('network') == 'off', out)
FIRST_FAILS = NOTE + "bad = seen('end') == 0; note('end'); print('FAIL the first time' if bad else 'ALL PASS'); sys.exit(1 if bad else 0)\n"
for jobs in (1, 2):
    rc, out, ans, seen = whole({'test_a.py': FIRST_FAILS, 'test_b.py': OK}, more={'jobs': {'gate': jobs}})
    check(f'in a part a file that fails is not tried again (jobs {jobs})', rc == 1 and len(seen['test_a.py']['start']) == 1 and ['test_a.py', 'failed'] in [x[:2] for x in ans['results']], [seen, out])
rc, out, ans, seen = whole({'test_a.py': OK, 'test_hang.py': HANG}, timeouts={'test_hang.py': 3}, more={'jobs': {'gate': 2}})
check('in a part a file\'s own time limit holds', rc == 1 and 'FAILED: test_hang.py (timed out after 3 s)' in out, out)
for why, body in {'hangs': 'time.sleep(600)', 'stops its runner': 'import signal; os.kill(os.getppid(), signal.SIGKILL); time.sleep(1)'}.items():
    rc, out, ans, seen = whole({'test_a.py': NOTE + f"if len(open(os.path.join(notes, me + '.start')).read().split()) == 1: {body}\nprint('ALL PASS')\n", 'test_b.py': OK}, timeouts={'test_a.py': 3}, more={'jobs': {'gate': 2}})
    check(f'in a part a file that {why} the first time is not tried again', rc == 1 and len(seen['test_a.py']['start']) == 1 and ['test_a.py', 'failed'] in [x[:2] for x in ans['results']], [seen, out])
rc, out, ans, seen = whole({f'test_{c}.py': SLOW for c in 'abcdefg'[:cores + 3]}, more={'jobs': {'gate': 99}})
top = max(sum(1 for w in seen.values() if w['start'][0] <= v['start'][0] < w['end'][0]) for v in seen.values()) if seen else 0
check('in a part never more run at once than the machine\'s cores less one', rc == 0 and top <= max(1, cores), [top, cores, out])
rc, out, ans, seen = whole({'test_a.py': SLOW, 'test_alone.py': SLOW, 'test_c.py': SLOW}, more={'jobs': {'gate': 3}, 'alone': ['test_alone.py']})
me = seen.get('test_alone.py')
check('in a part a file marked to run alone runs alone', rc == 0 and me and all(v['end'][0] <= me['start'][0] or v['start'][0] >= me['end'][0] for f, v in seen.items() if f != 'test_alone.py'), [seen, out])

T = {f'test_{i:02d}.py': 30 + 7 * i for i in range(40)}; T['test_39.py'] = 900
names = list(T)
for what, secs in (('known', T), ('none known', {}), ('one unknown', {k: v for k, v in T.items() if k != 'test_05.py'}), ('an old name', {**T, 'test_gone.py': 50}), ('nonsense', {**T, 'test_01.py': 'x', 'test_02.py': -5, 'test_03.py': None, 'test_04.py': True})):
    for n in (1, 2, 5, 40):
        ps = run_gate.split_files(names, n, 3, secs)
        check(f'the split gives each file to exactly one of {n} parts, none empty, the same every time (times: {what})',
              len(ps) == n and all(ps) and sorted(f for p in ps for f in p) == sorted(names) and ps == run_gate.split_files(names[::-1], n, 3, secs), ps)
loads = [sum(T[f] for f in p) for p in run_gate.split_files(names, 5, 3, T)]
check('and shares the work evenly', max(loads) < 1.35 * min(loads), loads)
real = json.load(open(os.path.join(ROOT, 'tools', 'suites.json')))
ps = run_gate.split_files(real['lists']['gate'], 7, real['jobs']['gate'], run_gate.file_times(), real.get('alone', ()))
check('the real list, in 7 parts as tests.yml shares it: every file in exactly one, and no part is empty', sorted(f for p in ps for f in p) == sorted(real['lists']['gate']) and all(ps), ps)
check('test_bottom_bank.py runs with nothing beside it: on Dec 29, 2026 its page stood still 7.8 s beside two drift tests on one of seven machines (run 52675197904)', 'test_bottom_bank.py' in real.get('alone', ()), real.get('alone'))
tight = [(f, t, real.get('timeouts', {}).get(f, real.get('timeout_s', 300))) for f, t in run_gate.file_times().items() if f in real['lists']['gate'] and isinstance(t, (int, float)) and not isinstance(t, bool)]
tight = [x for x in tight if x[1] > x[2] / 2]
check('no gate file usually takes over half of its time limit: a slow machine cut two good files off at 300 s and stopped a publish (Dec 29, 2026, run 52688287825). Give such a file three times its usual time in tools/suites.json', not tight, tight)
b = mini({'gate': list(SEVEN)}, SEVEN); open(os.path.join(b, 'tools', 'gate_times.json'), 'w').write('{"secs": [')
rc, out, ans = part(in_git(b), 1, 2)
check('an unreadable tools/gate_times.json never stops the gate', rc == 0 and ans, out)

# tests.yml, word for word but for its comments and the installing: "|| true", a comment sign, one more condition, another shell (without -e a
# failed join would be ignored), a path filter or a second try would each excuse a failure. Change both on purpose or not at all.
TESTS_YML = r'''name: Tests
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  actions: read
concurrency:
  group: tests-${{ github.ref }}
  cancel-in-progress: true
jobs:
  need:
    runs-on: ubuntu-latest
    timeout-minutes: 5
    outputs:
      run: ${{ steps.ask.outputs.run }}
    steps:
      - uses: actions/checkout@v5
        with:
          fetch-depth: 2
      - name: Did these exact files already pass Tests on the branch that was merged?
        id: ask
        env:
          GH_TOKEN: ${{ github.token }}
        run: python3 tools/tested_already.py
  part:
    needs: need
    if: ${{ !cancelled() && needs.need.outputs.run != 'no' }}
    runs-on: ubuntu-latest
    timeout-minutes: 180
    strategy:
      fail-fast: false
      matrix:
        part: [1, 2, 3, 4, 5, 6, 7]
    outputs:
      p1: ${{ steps.answer.outputs.p1 }}
      p2: ${{ steps.answer.outputs.p2 }}
      p3: ${{ steps.answer.outputs.p3 }}
      p4: ${{ steps.answer.outputs.p4 }}
      p5: ${{ steps.answer.outputs.p5 }}
      p6: ${{ steps.answer.outputs.p6 }}
      p7: ${{ steps.answer.outputs.p7 }}
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13"
      - name: Install the browser
        run: |
      - name: Get the minifier (a second try if npm doesn't answer)
        run: npx --yes esbuild@0.25.0 --version || { sleep 15; npx --yes esbuild@0.25.0 --version; }
      - name: Run this machine's part of the tests
        run: python3 tools/run_gate.py --minified --part ${{ matrix.part }}/${{ strategy.job-total }} --part-result "$RUNNER_TEMP/part.json"
      - name: Hand its answer to the last job
        id: answer
        if: ${{ !cancelled() }}
        run: echo "p${{ matrix.part }}=$(cat "$RUNNER_TEMP/part.json")" >> "$GITHUB_OUTPUT"
      - name: The checks that read the app's code as written
        if: matrix.part == 1
        run: python3 tools/run_gate.py --only test_pipeline_fixes.py
  browser:
    needs: [need, part]
    if: ${{ !cancelled() && needs.need.outputs.run != 'no' }}
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13"
      - name: Every listed file ran once and passed
        env:
          PARTS: ${{ toJSON(needs.part.outputs) }}
          RESULT: ${{ needs.part.result }}
        run: |
          printf '%s' "$PARTS" > "$RUNNER_TEMP/parts.json"
          python3 tools/run_gate.py --minified --join "$RUNNER_TEMP/parts.json"
          [ "$RESULT" = success ] || { echo "::error::a machine did not end well ($RESULT)"; exit 1; }
'''
ty = '\n'.join(re.sub(r'\s+#.*$', '', x) for x in open(os.path.join(ROOT, '.github', 'workflows', 'tests.yml')).read().splitlines() if not x.strip().startswith('#')) + '\n'
ty = re.sub(r'(      - name: Install the browser\n        run: \|\n)(?:          .*\n)+', r'\1', ty)
nums = [int(x) for x in re.search(r'part: \[([\d, ]+)\]', ty).group(1).split(',')] if 'part: [' in ty else []
check('tests.yml is the one these checks know', ty == TESTS_YML, ''.join(difflib.unified_diff(TESTS_YML.splitlines(True), ty.splitlines(True), n=1)))
check('tests.yml: every machine has a part of its own, and its answer a name of its own',
      nums == list(range(1, len(nums) + 1)) and len(nums) > 1 and [int(a) for a, b in re.findall(r'^      p(\d+): \$\{\{ steps\.answer\.outputs\.p(\d+) \}\}$', ty, re.M) if a == b] == nums, nums)

# 4d. No repeat run on main (plans/tests-in-parts.md, Dec 29, 2026). After a merge, tests.yml asks tools/tested_already.py whether these exact
# files already passed Tests on the merged branch. Only a proven yes skips the parts; every doubt runs them.
import http.server, threading   # noqa: E402
import tested_already   # noqa: E402
GITENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull)
def g(d, *a):
    return subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@example.com', *a], check=True, capture_output=True, text=True, env=GITENV).stdout.strip()


def merged(moved=False, plain=False):   # a made-up repository: main, a branch with one more commit, and the merge. Returns (folder, merge, branch head)
    d = tempfile.mkdtemp(prefix='tested-'); made.append(d)
    g(d, 'init', '-q', '-b', 'main'); open(os.path.join(d, 'a.txt'), 'w').write('a\n'); g(d, 'add', '-A'); g(d, 'commit', '-q', '-m', 'a')
    g(d, 'checkout', '-q', '-b', 'work'); open(os.path.join(d, 'b.txt'), 'w').write('b\n'); g(d, 'add', '-A'); g(d, 'commit', '-q', '-m', 'b')
    head = g(d, 'rev-parse', 'HEAD'); g(d, 'checkout', '-q', 'main')
    if plain:
        return d, head, head
    if moved:   # main got a file the branch's run never saw
        open(os.path.join(d, 'c.txt'), 'w').write('c\n'); g(d, 'add', '-A'); g(d, 'commit', '-q', '-m', 'c')
    g(d, 'merge', '-q', '--no-ff', '-m', 'Merge pull request', 'work')
    return d, g(d, 'rev-parse', 'HEAD'), head


def green(sha, **new):   # GitHub's line for a finished green Tests run started by hand
    return dict({'id': 7, 'head_sha': sha, 'event': 'workflow_dispatch', 'status': 'completed', 'conclusion': 'success', 'path': '.github/workflows/tests.yml'}, **new)


d, m, h = merged()
ask = lambda runs, event='push', ref='refs/heads/main', d=d, m=m: tested_already.decide(d, event, ref, m, runs)[0]   # noqa: E731
check('after a merge: the same files and a green run by hand for the merged commit: the parts are not run again', ask(lambda sha: [green(h)]) == 'no', tested_already.decide(d, 'push', 'refs/heads/main', m, lambda sha: [green(h)]))
check('after a merge: the question is asked about the merged branch\'s newest commit, no other', [ask(lambda sha: [green(h)] if sha == h else [])] == ['no'] and ask(lambda sha: [green(h)] if sha == m else []) == 'yes')
check('started by hand: always tested, also on main with the same proof', ask(lambda sha: [green(h)], event='workflow_dispatch') == 'yes')
check('a push to another branch: tested', ask(lambda sha: [green(h)], ref='refs/heads/work') == 'yes')
for name, runs in (('no run for that commit', lambda sha: []),
                   ('the run failed', lambda sha: [green(h, conclusion='failure')]),
                   ('the run was cancelled', lambda sha: [green(h, conclusion='cancelled')]),
                   ('the run is still going', lambda sha: [green(h, status='in_progress', conclusion=None)]),
                   ('the only green run was a push run, which may itself have skipped the parts', lambda sha: [green(h, event='push')]),
                   ('the green run is another commit\'s', lambda sha: [green('0' * 40)]),
                   ('the green run is another workflow\'s', lambda sha: [green(h, path='.github/workflows/daily.yml')]),
                   ('GitHub does not answer', lambda sha: 1 / 0),
                   ('GitHub answers with something else', lambda sha: {'message': 'Bad credentials'}),
                   ('GitHub answers with half a line', lambda sha: [{'head_sha': h}])):
    check(f'after a merge: {name}: tested', ask(runs) == 'yes', ask(runs))
d2, m2, h2 = merged(moved=True)
check('after a merge that brought main\'s own newer files together with the branch: tested, the branch\'s run never saw them', tested_already.decide(d2, 'push', 'refs/heads/main', m2, lambda sha: [green(h2)])[0] == 'yes')
d3, m3, h3 = merged(plain=True)
check('a plain push to main, no merge: tested', tested_already.decide(d3, 'push', 'refs/heads/main', m3, lambda sha: [green(m3)])[0] == 'yes')
check('a commit this copy does not hold: tested', tested_already.decide(d, 'push', 'refs/heads/main', 'f' * 40, lambda sha: [green(h)])[0] == 'yes')


class FakeGitHub(http.server.BaseHTTPRequestHandler):
    answer, asked = (200, b'{}'), []
    def do_GET(self):
        FakeGitHub.asked.append((self.path, self.headers.get('Authorization')))
        self.send_response(FakeGitHub.answer[0]); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(FakeGitHub.answer[1])
    def log_message(self, *a):
        pass


port = free_port(1); srv = http.server.ThreadingHTTPServer(('127.0.0.1', port), FakeGitHub); threading.Thread(target=srv.serve_forever, daemon=True).start()
def program(answer, api=f'http://127.0.0.1:{port}', event='push', token='t0ken'):   # the script as the workflow runs it; what it left for the next jobs
    FakeGitHub.answer, FakeGitHub.asked = answer, []
    out = os.path.join(d, 'github-output'); open(out, 'w').close()
    env = dict(GITENV, GITHUB_EVENT_NAME=event, GITHUB_REF='refs/heads/main', GITHUB_SHA=m, GITHUB_REPOSITORY='someone/app', GITHUB_API_URL=api, GITHUB_OUTPUT=out, GITHUB_WORKSPACE=d, GH_TOKEN=token)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'tested_already.py')], capture_output=True, text=True, env=env, timeout=120)
    return r.returncode, open(out).read(), r.stdout + r.stderr


rc, left, said = program((200, json.dumps({'workflow_runs': [green(h)]}).encode()))
check('as the workflow runs it: proven, it leaves run=no and names the run that stands for this one', rc == 0 and left == 'run=no\n' and '::notice::' in said and 'run 7' in said, (rc, left, said))
check('as the workflow runs it: it asks GitHub for green Tests runs of the merged commit, with the token', len(FakeGitHub.asked) == 1 and f'/repos/someone/app/actions/workflows/tests.yml/runs?head_sha={h}&' in FakeGitHub.asked[0][0] and FakeGitHub.asked[0][1] == 'Bearer t0ken', FakeGitHub.asked)
for name, kw in (('GitHub says no (403)', dict(answer=(403, b'{"message": "Resource not accessible by integration"}'))),
                 ('GitHub is down (500)', dict(answer=(500, b'oops'))),
                 ('GitHub sends half an answer', dict(answer=(200, b'{"workflow_runs": [{'))),
                 ('GitHub lists no run', dict(answer=(200, b'{"workflow_runs": []}'))),
                 ('nothing listens there', dict(answer=(200, b'{}'), api='http://127.0.0.1:9')),
                 ('started by hand', dict(answer=(200, json.dumps({'workflow_runs': [green(h)]}).encode()), event='workflow_dispatch'))):
    rc, left, said = program(**kw)
    check(f'as the workflow runs it: {name}: it leaves run=yes and ends well, so the parts run', rc == 0 and left == 'run=yes\n', (rc, left, said))
srv.shutdown()
# GitHub compares words without regard to capitals, so "NO" in the output would skip too: the script may only ever write these two words
for odd in ('NO', 'No', ' no', 'no ', 'yes', '', None, True):
    was, tested_already.decide = tested_already.decide, lambda *a, odd=odd: (odd, 'a made-up answer')
    keep = {k: os.environ.get(k) for k in ('GITHUB_OUTPUT',)}; os.environ['GITHUB_OUTPUT'] = os.path.join(d, 'github-output'); open(os.environ['GITHUB_OUTPUT'], 'w').close()
    try: tested_already.main(); left = open(os.environ['GITHUB_OUTPUT']).read()
    finally:
        tested_already.decide = was; os.environ.pop('GITHUB_OUTPUT')
        if keep['GITHUB_OUTPUT'] is not None: os.environ['GITHUB_OUTPUT'] = keep['GITHUB_OUTPUT']
    check(f'an answer that is not exactly "no" ({odd!r}) is written as run=yes', left == 'run=yes\n', left)
check('tests.yml: only the exact word "no" skips the parts, on both jobs, and a failed question still runs them',
      ty.count("if: ${{ !cancelled() && needs.need.outputs.run != 'no' }}") == 2 and 'needs: need\n' in ty and 'needs: [need, part]\n' in ty, '')
check('tests.yml: seven machines, so that two branches and a publish (6) fit GitHub\'s 20 at once', nums == [1, 2, 3, 4, 5, 6, 7], nums)
check('tests.yml: every branch has a queue of its own: a new start cancels only an older run of the same branch, never another branch\'s or main\'s',
      re.search(r'^concurrency:\n  group: tests-\$\{\{ github\.ref \}\}\n  cancel-in-progress: true\n', ty, re.M) is not None, '')
check('tests.yml: it can still be started by hand', re.search(r'^on:\n(?:  .*\n)*?  workflow_dispatch:\n', ty, re.M) is not None, '')
dy = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
check('daily.yml: the publishing step still runs the whole gate on the compressed code, in parts and added up',
      'python3 tools/run_gate.py --minified --part ${{ matrix.part }}/${{ strategy.job-total }} --part-result' in dy and 'python3 tools/run_gate.py --minified --join' in dy, '')
# Since Jan 1, 2027 (Kyle's yes) a push that Tests already passed is published without testing the same files again. That holds only while Tests
# does everything the publishing step's machines do: the compressed code, the same Python, the same versions. What skips there runs as written too.
ins = lambda y, job: sorted(re.findall(r'\b[a-z0-9]+==[\d.]+', re.search(rf'^  {job}:\n(.*?)(?=^  \w+:)', y, re.M | re.S)[1]))
tj = open(os.path.join(ROOT, '.github', 'workflows', 'tests.yml')).read()
py = lambda y: set(re.findall(r'python-version: "([\d.]+)"', y))
check('tests.yml tests what the publishing step would: the compressed code, the same Python and the same pinned versions',
      ty.count('tools/run_gate.py --minified --part') == 1 and ty.count('tools/run_gate.py --minified --join') == 1 and py(tj) == py(dy) and len(py(tj)) == 1 and ins(tj, 'part') == ins(dy, 'part') and len(ins(tj, 'part')) == 8
      and re.findall(r'esbuild@[\d.]+', ty) == ['esbuild@0.25.0'] * 2, (py(tj), py(dy), ins(tj, 'part'), ins(dy, 'part')))
skips = re.search(r'^SKIPS_MINIFIED = \{(.*?)\}', open(RUNNER).read(), re.M)[1]
check('tests.yml: every file that leaves checks out on the compressed code also runs on the code as written', sorted(re.findall(r'test_\w+\.py', skips)) == sorted(re.findall(r'run_gate\.py --only (test_\w+\.py)', ty)) != [], skips)

# 4e. A second try for a file that failed by chance (plans/tests-in-parts.md, Dec 30, 2026).
# Only a file named in suites.json, only where files run side by side, only when every failure of the run is such a file and there are at
# most two; alone, after the others; said loudly; and over by itself after the date.
TRIES = NOTE + "tries = len(open(os.path.join(notes, me + '.start')).read().split())\n"
CHANCE = TRIES + "if tries == 1: print('FAIL the box is 3 px too low: ' + me); sys.exit(1)\ntime.sleep(.5); note('end'); print('ALL PASS')\n"   # fails its first try only
TWICE = TRIES + "print(f'FAIL the box is 3 px too low: try {tries}'); sys.exit(1)\n"
THEN_SKIP = TRIES + "print('FAIL the box is 3 px too low' if tries == 1 else 'SKIP: needs the kelp tiles'); sys.exit(1 if tries == 1 else 0)\n"
THEN_HANG = TRIES + "time.sleep(600 if tries == 1 else 0); print('ALL PASS')\n"
may = lambda *names, until='2999-01-01': {'second_try': {'until': until, 'files': list(names)}}
tries = lambda seen, f: len(seen.get(f, {}).get('start', []))
again = lambda out: [l for l in out.splitlines() if l.startswith('::warning::SECOND TRY')]
FOUR = {'test_a.py': SLOW, 'test_chance.py': CHANCE, 'test_c.py': SLOW, 'test_d.py': SLOW}

rc, out, seen = many(FOUR, '--jobs', '3', more=may('test_chance.py'))
check('a second try: a named file that failed once runs once more, and its pass counts', rc == 0 and '4 passed, 0 failed' in summary(out) and tries(seen, 'test_chance.py') == 2
      and all(tries(seen, f) == 1 for f in FOUR if f != 'test_chance.py'), [seen, out])
check('and it runs alone, after every other file has ended', tries(seen, 'test_chance.py') == 2 and seen['test_chance.py']['start'][1] >= max(v['end'][0] for f, v in seen.items() if f != 'test_chance.py' and v['end']), seen)
check('and the run says so: a warning with the file and the check that failed, and a count in the summary line',
      len(again(out)) == 1 and 'test_chance.py' in again(out)[0] and 'the box is 3 px too low' in again(out)[0] and 'Second try: 1 ' in summary(out), out)
rc, out, seen = many(FOUR, '--jobs', '3')
check('no second try for a file that is not named: one failure fails the run, as before', rc == 1 and '3 passed, 1 failed' in summary(out) and tries(seen, 'test_chance.py') == 1 and not again(out), [seen, out])
rc, out, seen = many(FOUR, '--jobs', '3', more=may('test_a.py'))
check('nor when only another file is named', rc == 1 and tries(seen, 'test_chance.py') == 1 and not again(out), [seen, out])
rc, out, seen = many({**FOUR, 'test_chance.py': TWICE}, '--jobs', '3', more=may('test_chance.py'))
check('a file that fails its second try too has failed, and the run says both', rc == 1 and '3 passed, 1 failed' in summary(out) and tries(seen, 'test_chance.py') == 2
      and 'failed twice' in out and 'try 1' in out and 'try 2' in out and not again(out), [seen, out])
check('the summary counts second failures and reports both reasons', 'Second try: 1 failed twice' in summary(out)
      and any(line.startswith('::error::SECOND TRY: test_chance.py') and 'try 1' in line and 'try 2' in line for line in out.splitlines()), out)
rc, out, seen = many({**FOUR, 'test_chance.py': THEN_SKIP}, '--jobs', '3', more=may('test_chance.py'))
check('a second try that is skipped has failed', rc == 1 and '1 failed' in summary(out) and tries(seen, 'test_chance.py') == 2 and not again(out), [seen, out])
rc, out, seen = many({**FOUR, 'test_chance.py': THEN_HANG}, '--jobs', '3', more=may('test_chance.py'), timeouts={'test_chance.py': 3})
check('a file that ran out of time gets it too, and the warning says that', rc == 0 and len(again(out)) == 1 and 'timed out after 3 s' in again(out)[0], out)
rc, out, seen = many({**FOUR, 'test_c.py': CHANCE}, '--jobs', '3', more=may('test_chance.py', 'test_c.py'))
check('two named files may each have one', rc == 0 and '4 passed, 0 failed' in summary(out) and tries(seen, 'test_chance.py') == tries(seen, 'test_c.py') == 2 and len(again(out)) == 2 and 'Second try: 2 ' in summary(out), [seen, out])
rc, out, seen = many({**FOUR, 'test_c.py': CHANCE, 'test_d.py': CHANCE}, '--jobs', '3', more=may('test_chance.py', 'test_c.py', 'test_d.py'))
check('three failures are not chance: nobody has a second try, and the run says why', rc == 1 and '1 passed, 3 failed' in summary(out) and all(tries(seen, f) == 1 for f in FOUR) and 'No second try' in out, [seen, out])
rc, out, seen = many({**FOUR, 'test_c.py': CRASH}, '--jobs', '3', more=may('test_chance.py'))
check('a failure of a file that is not named beside it: nobody has a second try', rc == 1 and '2 passed, 2 failed' in summary(out) and tries(seen, 'test_chance.py') == 1 and 'No second try' in out, [seen, out])
for why, until in (('the day after the trial\'s last day', '2020-01-01'), ('a date that can\'t be read', 'soon'), ('no date', '')):
    rc, out, seen = many(FOUR, '--jobs', '3', more=may('test_chance.py', until=until))
    check(f'no second try with {why}', rc == 1 and tries(seen, 'test_chance.py') == 1 and not again(out), [seen, out])
for why, extra in (('one file at a time', ['--jobs', '1']), ('--repeat', ['--jobs', '3', '--repeat', '2']), ('--list', ['--jobs', '3', '--list', 'gate']),
                   ('--only', ['--jobs', '3'] + [x for f in FOUR for x in ('--only', f)]), ('--allow-network', ['--jobs', '3', '--allow-network'])):
    rc, out, seen = many(FOUR, *extra, more=may('test_chance.py'))
    check(f'no second try with {why}', rc == 1 and tries(seen, 'test_chance.py') == (2 if why == '--repeat' else 1) and not again(out), [seen, out])   # --repeat: its second round, not a second try
rc, out = run(mini({'gate': ['test_ok.py']}, {'test_ok.py': OK}, more=may('test_gone.py')), '--check-lists')
check('a name for a second try that is not a file of the gate\'s list is refused', rc != 0 and 'test_gone.py' in out and 'second try' in out, out)

# the same in parts: the part says it in its answer, and the join counts, checks the name itself and says it again
notes2 = tempfile.mkdtemp(prefix='scb-notes-'); os.chmod(notes2, 0o777); made.append(notes2)
page = os.path.join(notes2, 'page.md')
d2 = in_git(mini({'gate': list(SEVEN) + ['test_chance.py']}, {**SEVEN, 'test_chance.py': CHANCE}, more={'jobs': {'gate': 2}, **may('test_chance.py', 'test_a.py', 'test_b.py')}))
got2 = [part(d2, k, 2, env={'SCB_NOTES': notes2, 'GITHUB_STEP_SUMMARY': page}) for k in (1, 2)]
good2 = {f'p{k + 1}': g[2] for k, g in enumerate(got2)}
rows2 = [r for g in got2 if g[2] for r in json.loads(g[2])['results']]
check('in parts: the part passes and its answer carries the second try', all(g[0] == 0 for g in got2) and [r[0] for r in rows2 if len(r) == 4] == ['test_chance.py']
      and sum(len(again(g[1])) for g in got2) == 1, [rows2, [g[1][-800:] for g in got2]])
rc, out = join(d2, good2, env={'GITHUB_STEP_SUMMARY': page})
check('the join passes and says it: in the summary line, as a warning, and on the run\'s page', rc == 0 and 'none failed' in summary(out) and 'Second try: 1 ' in summary(out) and len(again(out)) == 1
      and 'the box is 3 px too low' in again(out)[0] and os.path.exists(page) and open(page).read().count('test_chance.py') >= 2, [out, os.path.exists(page) and open(page).read()])
note2 = next((r[3] for r in rows2 if len(r) == 4), 'on a second try; the first failed: x')
def with_notes(*files, shape=None):   # the good answers, with these files said to have passed on a second try
    new = {}
    for p, text in good2.items():
        x = json.loads(text or '{}'); x['results'] = [(shape(r) if shape else r[:3] + [note2]) if r[0] in files else r[:3] for r in x.get('results', [])]; new[p] = json.dumps(x)
    return new
two_bad = with_notes('test_a.py', shape=lambda r: [r[0], 'failed', r[2], 'failed twice: first FAIL one; then FAIL two'])
rc, out = join(d2, two_bad, env={'GITHUB_STEP_SUMMARY': page})
check('a second failure stays red and appears in the joined report', rc == 1 and 'Second try: 1 failed twice' in summary(out)
      and 'test_a.py failed twice: first FAIL one; then FAIL two' in out and '`test_a.py` failed twice: first FAIL one; then FAIL two' in open(page).read(), out)
wrong('a passed file with a failure note', with_notes('test_a.py', shape=lambda r: r[:3] + ['failed twice: first FAIL one; then FAIL two']), at=d2)
rc, out = join(d2, with_notes('test_a.py', 'test_b.py'))
check('the join lets two files pass on a second try', rc == 0 and 'Second try: 2 ' in summary(out), out)
wrong('three files passed only on a second try', with_notes('test_a.py', 'test_b.py', 'test_chance.py'), 'more than two', at=d2)
wrong('a second try for a file that is not named, whatever its part said', with_notes('test_c.py'), 'test_c.py', 'may have one', at=d2)
wrong('a second try of another shape', with_notes('test_a.py', shape=lambda r: r[:3] + [note2, 1]), at=d2)
wrong('a second try whose note is not words', with_notes('test_a.py', shape=lambda r: r[:3] + [7]), at=d2)
wrong('a second try with an empty note', with_notes('test_a.py', shape=lambda r: r[:3] + ['']), at=d2)
wrong('a failed file with a second try\'s note', with_notes('test_a.py', shape=lambda r: [r[0], 'failed', r[2], note2]), 'test_a.py', at=d2)

# the real list: held word for word, so a new name takes a change here too, and a review. Only files that check how the screen is drawn or
# how fast. Never saved things, privacy, groups, chat, friends, warnings, closed areas, ages, tides, the data build, steering, GPS, fishing
# rules, money, the gate's own tests or our manners with NOAA. A new test file is not in it.
SECOND_TRY = []
check('the real list of files that may have a second try is the reviewed one, word for word, and it ends on January 11, 2027',
      real.get('second_try') == {'until': '2027-01-11', 'files': SECOND_TRY}, real.get('second_try'))
check('and every name in it is a file of the gate\'s list', all(f in real['lists']['gate'] for f in SECOND_TRY), SECOND_TRY)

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
    d = mini_min(SEES_MIN); shutil.copy(os.path.join(d, 'tools', 'test_min.py'), os.path.join(d, 'tools', 'test_min2.py'))
    j = json.load(open(os.path.join(d, 'tools', 'suites.json'))); j['lists']['gate'].append('test_min2.py'); json.dump(j, open(os.path.join(d, 'tools', 'suites.json'), 'w'))
    own = tempfile.mkdtemp(prefix='scb-own-'); os.chmod(own, 0o777); made.append(own)
    rc, out = run(d, '--minified', '--jobs', '2', extra_env={'TMPDIR': own})
    check('--minified with several at once: each sees the minified code', rc == 0 and '2 passed' in summary(out) and 'Build: minified.' in summary(out), out)
    in_git(d); rc, out, ans = part(d, 1, 1, '--minified'); x = json.loads(ans or '{}')
    check('--minified in a part: it sees the minified code, and its number is that code\'s, not the plain one\'s', rc == 0 and '2 passed' in out and x.get('build') == 'minified' and len(x.get('code', '')) == 64 and x['code'] != run_gate.code_mark(os.path.join(d, 'web')), out)
    check('and nothing is left behind in the temporary folder', not os.listdir(own), os.listdir(own))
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

# 6. the real repository
p = subprocess.run([sys.executable, RUNNER, '--check-lists'], capture_output=True, text=True, timeout=60)
check('every test file in this repository is in exactly one list', p.returncode == 0, p.stdout + p.stderr)
p = subprocess.run([sys.executable, RUNNER, '--check-fixture'], capture_output=True, text=True, timeout=60)
check('the pinned data is complete and unchanged', p.returncode == 0, p.stdout + p.stderr)
suites = json.load(open(os.path.join(ROOT, 'tools', 'suites.json')))
man = json.load(open(os.path.join(ROOT, suites['fixture'], 'MANIFEST.json')))
daily = {'now', 'currents', 'wind', 'bait', 'landings', 'kelp', 'curfc', 'pastcur', 'baja', 'storms', 'status', 'history', 'accuracy', 'daypass'}
committed = {f[:-5] for f in os.listdir(os.path.join(ROOT, 'web', 'data')) if f.endswith('.json')}
have = {f[:-5] for f in man['files'] if f.endswith('.json')}
check('the pinned data holds every file the app reads (the committed ones and the 14 built daily)',
      (daily | committed) <= have, sorted((daily | committed) - have))

# 7. the data schedule (Dec 12, 2026: the data rebuilds every hour): the timer, the age rule and its comment, read as text
import re
wf = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
crons = re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', wf, re.M)
check('daily.yml: the timer fires every 10 minutes, so a dropped firing costs minutes, not an hour (and only that timer)', crons == ['7,17,27,37,47,57 * * * *'], crons)
ages = re.findall(r'MAX_AGE_MIN:\s*"?(\d+)"?', wf)
check('daily.yml: the age rule is one number, 45 minutes, set once and used by the check', ages == ['45'] and wf.count('"$age" -ge "$MAX_AGE_MIN"') == 1, ages)
check('daily.yml: no 100-minute rule is left in the check or in the comments', '-ge 100' not in wf and not re.search(r'\b100 minutes', wf), '')
limits = re.findall(r"if: needs\.fresh\.outputs\.go == 'true'\n\s*runs-on: [^\n]+\n(?:\s*#[^\n]*\n)*\s*timeout-minutes:\s*(\d+)", wf)
check('daily.yml: the build job has 180 minutes, enough for a slow data build plus the test gate (30 cut a push run off on Dec 12; Dec 15 runs took 54 to 60; Dec 23, 86 of 90, then 86 of 120)', limits == ['180'], limits)
timer_comment = wf[wf.index('on:'):wf.index('cron:')]
check('daily.yml: the timer comment says why every 10 minutes (GitHub drops timer runs) and mentions 45 minutes', '45 minutes' in timer_comment and 'every 10 minutes' in timer_comment and 'drops' in timer_comment, timer_comment)

for d in made:
    shutil.rmtree(d, ignore_errors=True)
print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
