#!/usr/bin/env python3
"""The test gate: step 0, part 1 of the rebuild plan ("the safety net").

Runs the test files in a list from tools/suites.json (the "gate" list by default) so that a pass can be trusted:
  - on a pinned copy of one real day's data (the fixture), never the day's own data;
  - with the clock started at the fixture's moment (libfaketime), so the data is always the same age;
  - with the network blocked except for the local test server (a separate network namespace);
  - in a throwaway copy of the site, so the repository's own web/data is never touched;
and fails the run on anything that isn't a clean pass: a test that fails, crashes, hangs past its time limit or
can't start, a test file in no list, a listed file that's missing, or a fixture file that changed.

  python3 tools/run_gate.py                     the gate (what a code deploy waits for)
  python3 tools/run_gate.py --list audit        another list; repeat --list for several
  python3 tools/run_gate.py --only test_x.py    one file, through the same harness
  python3 tools/run_gate.py --repeat 3          the whole list 3 times in a row (the flake check)
  python3 tools/run_gate.py --check-lists       only: every test file is in exactly one list
  python3 tools/run_gate.py --check-fixture     only: the pinned data is complete and unchanged
  --minified        the code files (app.js, app.css and the rest) minified as the deploy minifies them (tools/minify_web.sh), so the
                    tests see the build that goes live; if minifying fails the run stops (SETUP FAILED, exit 2), never a plain build
  --allow-network   run with the network on (local debugging only: the summary says it isn't a gate run)
  --port N          the local test server's port (default 8796, which the tests expect)
  --jobs N          that many test files at once. "jobs" in tools/suites.json sets it for a list (never more than the machine's cores
                    less one); without either, one at a time. Each file gets its own run of this script: its own blocked network, copy
                    of the site and test server. Files in "alone" there run after the others with nothing beside them, and files in
                    "first" (the longest) start first, so the run doesn't end waiting for one of them.
  --part K/N        part K of the list split in N, so N machines can share it (tests.yml); --part-result FILE leaves what happened for:
  --join FILE       add the parts up (FILE: GitHub's {"p1": "<part 1's result>", ...}). Only this says whether the gate passed: every listed
                    file must be in the parts exactly once, passed, on this commit and in this attempt (plans/tests-in-parts.md). With
                    --minified the parts must have tested the minified code, and --tested FILE names what they tested (daily.yml)
Needs: Python 3.10+, libfaketime (apt-get install faketime) and, to block the network, root or passwordless sudo.
"""
import argparse, datetime as dt, hashlib, json, os, pwd, re, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.request
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
TOOLS = os.path.join(ROOT, 'tools')
LISTS = ('gate', 'server', 'audit', 'known_bugs', 'unsorted')
TEST_FILE = re.compile(r'^(test_.+\.(py|mjs|cjs)|smoke\.py|.+_test\.py)$')
FAKETIME_LIBS = ['/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1', '/usr/lib/aarch64-linux-gnu/faketime/libfaketime.so.1',
                 '/usr/local/lib/faketime/libfaketime.so.1', '/usr/lib/faketime/libfaketime.so.1']
# a printed failure, whatever the exit code: "FAIL ...", "FAILED: [...]", "FAILS: [...]" (not "FAILS: none" or "FAILS: []"), "3 passed, 1 failed"
PRINTED_FAIL = re.compile(r'^(FAIL\b|FAILED:|FAILS: (?!none\b|\[\]))|^\s*\d+ passed, [1-9]\d* failed', re.M)
SKIPPED = re.compile(r'^SKIP\b', re.M)
FIXTURE_EXTRAS = {'MANIFEST.json', 'README.md'}
RUN_EXTRA_S = int(os.environ.get('SCB_GATE_RUN_EXTRA_S', 180))   # with --jobs: how long a file's run may take beyond the test's own limit (a check sets it low)
AGAIN = 'on a second try; the first failed: '   # how a result says that its file passed only on a second try (plans/tests-in-parts.md, Dec 30, 2026)
MINIFIED_MARK = '.scb-minified'   # in a folder minified_web() made: the inner run trusts --minified-dir only for a folder with it
CODE_FILES = ['app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'sw.js', 'home.js', 'pages.js', 'friends.js', 'logpage.js', 'boot.js', 'app.css']   # what tools/minify_web.sh reads (it minifies all but sw.js, home.js, pages.js, friends.js and boot.js)


SKIPS_MINIFIED = {'test_pipeline_fixes.py'}   # reads app.js's source text, so on the minified build it says SKIP for that part, by design; anything else that skips turns a split gate red


def load_suites():
    return json.load(open(os.path.join(TOOLS, 'suites.json')))


def test_files():
    return sorted(f for f in os.listdir(TOOLS) if TEST_FILE.match(f) and os.path.isfile(os.path.join(TOOLS, f)))


# wait_for_function with a plain expression. One with a function (function, x =>, (x) =>) is read once and then only called again.
BARE_WAIT = re.compile(r"""\.wait_for_function\(\s*[rf]{0,2}(?:\"{3}|'{3}|"(?!"")|'(?!''))(?!\s*(?:async\s+)?(?:function\b|\w+\s*=>|\([^()]*\)\s*=>))(.{1,60})""")


def check_lists(s):
    errs, seen = [], {}
    for k in s.get('lists', {}):
        if k not in LISTS:
            errs.append(f'unknown list "{k}" in tools/suites.json (the lists are {", ".join(LISTS)})')
    for name in LISTS:
        for f in s.get('lists', {}).get(name, []):
            if f in seen:
                errs.append(f'{f} is in more than one list ({seen[f]} and {name})')
                continue
            seen[f] = name
            if not os.path.isfile(os.path.join(TOOLS, f)):
                errs.append(f'{f} is listed in "{name}" but missing from tools/')
    for f in test_files():
        if f not in seen:
            errs.append(f'{f} is in no list: add it to tools/suites.json (gate, server, audit, known_bugs or unsorted)')
    for f in s.get('lists', {}).get('known_bugs', []):
        if not s.get('bugs', {}).get(f):
            errs.append(f'{f} is a known bug but "bugs" in tools/suites.json names no bug for it')
    for f in sorted(n for n in os.listdir(TOOLS) if n.endswith('.py') and n != 'test_safety_net.py'):   # (that one holds a wrong example)
        for m in BARE_WAIT.finditer(open(os.path.join(TOOLS, f), encoding='utf-8').read()):
            errs.append(f'{f} waits for {m[1].strip()[:60]!r}: the page\'s security policy refuses to read words as code a second time, so on a slow machine it fails at once. Write it as a function: "() => ..."')
    for k in ('alone', 'first'):   # a misspelled name here would quietly do nothing
        errs += [f'{f} is in "{k}" in tools/suites.json but in no list' for f in s.get(k, []) if f not in seen]
    st = s.get('second_try', {})
    if not isinstance(st, dict) or not isinstance(st.get('files', []), list):
        errs.append('"second_try" in tools/suites.json must be {"until": "YYYY-MM-DD", "files": [...]}')
    else:      # a second try is only for a file of the gate's own list
        errs += [f'{f} is named for a second try in tools/suites.json but is not in the gate\'s list' for f in st.get('files', []) if seen.get(f) != 'gate']
    return errs


def check_fixture(s):
    d = os.path.join(ROOT, s['fixture'])
    try:
        man = json.load(open(os.path.join(d, 'MANIFEST.json')))
    except Exception as e:
        return [f'fixture: no readable MANIFEST.json in {s["fixture"]} ({e})'], None
    errs = []
    for n, meta in man.get('files', {}).items():
        p = os.path.join(d, n)
        if not os.path.isfile(p):
            errs.append(f'fixture: {n} is missing from {s["fixture"]}')
            continue
        raw = open(p, 'rb').read()
        if hashlib.sha256(raw).hexdigest() != meta.get('sha256'):
            errs.append(f'fixture: {n} changed since it was pinned (its sha256 differs from MANIFEST.json)')
        if n.endswith('.json'):
            try:
                json.loads(raw)
            except ValueError:
                errs.append(f'fixture: {n} is not valid JSON')
    here = {os.path.relpath(os.path.join(b, n), d).replace(os.sep, '/') for b, _, names in os.walk(d) for n in names}   # folders too (temp-loop/)
    stray = sorted(here - set(man.get('files', {})) - FIXTURE_EXTRAS)
    if stray:
        errs.append(f'fixture: {", ".join(stray)} in {s["fixture"]} but not in its MANIFEST.json')
    try:
        clock(man)
    except Exception:
        errs.append('fixture: MANIFEST.json needs clock_utc, the moment the gate starts its clock at')
    return errs, man


def file_times():
    """About how many seconds each file takes on GitHub (tools/gate_times.json). It only balances the parts: a missing or wrong time never changes which files run."""
    try:
        return dict(json.load(open(os.path.join(TOOLS, 'gate_times.json')))['secs'])
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def split_files(files, n, at_once, secs, alone=()):
    """The files in n parts, each file in exactly one and the longest first: every file goes to the part that would start it soonest.
    Depends only on what is given, never on the machine, so every machine finds the same parts."""
    def known(f):
        return isinstance(secs.get(f), (int, float)) and not isinstance(secs[f], bool) and secs[f] > 0
    times = sorted(secs[f] for f in files if known(f))
    usual = times[len(times) // 2] if times else 60
    parts, busy = [[] for _ in range(n)], [[0] * at_once for _ in range(n)]
    for f in sorted(files, key=lambda f: (-(secs[f] if known(f) else usual), f)):
        k = min(range(n), key=lambda k: (min(busy[k]), sum(busy[k]), k))
        t = secs[f] if known(f) else usual
        if f in alone:
            busy[k] = [max(busy[k]) + t] * at_once
        else:
            busy[k][busy[k].index(min(busy[k]))] += t
        parts[k].append(f)
    return parts


def commit():
    """The commit checked out here, '' if git doesn't say."""
    try:
        return subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ''


def clock(man):
    return dt.datetime.fromisoformat(man['clock_utc'].replace('Z', '+00:00')).astimezone(dt.timezone.utc)


def faketime_lib():
    for p in FAKETIME_LIBS:
        if os.path.isfile(p):
            return p
    try:
        out = subprocess.run(['ldconfig', '-p'], capture_output=True, text=True).stdout
        m = re.search(r'=>\s*(\S*libfaketime\.so\.1)\s*$', out, re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def outside_reachable():
    hosts = [('1.1.1.1', 443), ('github.com', 443)]
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    m = re.match(r'^\w+://(?:[^@/]*@)?([^:/]+):(\d+)', proxy or '')
    if m:
        hosts.append((m.group(1), int(m.group(2))))
    for h in hosts:
        try:
            socket.create_connection(h, timeout=2).close()
            return f'{h[0]}:{h[1]}'
        except OSError:
            pass
    return None


def sums_too(workflow=None):
    """Does the deploy fill in the offline code's checksums (tools/app_sums.py) after minifying? Then the gate does the same, so what it tests is
    what goes out: the deploy publishes nothing else (code_mark). daily.yml alone decides, for both."""
    if workflow is None:
        try:
            with open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')) as f:
                workflow = f.read()
        except FileNotFoundError:   # a copy of the app without a deploy (the gate's own tests make some)
            return False
    return re.search(r'^(?! *#).*python3 tools/app_sums\.py web\b', workflow, re.M) is not None


def minified_web():
    """A temporary folder with minified copies of the code files, made by tools/minify_web.sh exactly as the deploy makes them.
    Done before the network namespace: npx needs the network, and inside there is none. Any problem: SETUP FAILED, exit 2."""
    d = tempfile.mkdtemp(prefix='scb-min-')
    why = None
    try:
        for f in CODE_FILES:
            shutil.copy2(os.path.join(ROOT, 'web', f), os.path.join(d, f))
        p = subprocess.run(['bash', os.path.join(TOOLS, 'minify_web.sh'), d], capture_output=True, text=True,
                           env=dict(os.environ, MINIFY_STRICT='1'), timeout=600)
        if p.returncode != 0:
            why = f'tools/minify_web.sh failed (exit {p.returncode}): {(p.stdout + p.stderr).strip()[-600:]}'
        elif os.path.getsize(os.path.join(d, 'app.js')) >= os.path.getsize(os.path.join(ROOT, 'web', 'app.js')):
            why = 'app.js came out no smaller than the original, so it was not minified'
        elif sums_too():
            p = subprocess.run([sys.executable, os.path.join(TOOLS, 'app_sums.py'), d, '--rest', os.path.join(ROOT, 'web')], capture_output=True, text=True, timeout=60)
            if p.returncode != 0:
                why = f'tools/app_sums.py failed (exit {p.returncode}): {(p.stdout + p.stderr).strip()[-600:]}'
    except (OSError, subprocess.TimeoutExpired) as e:
        why = f'tools/minify_web.sh could not run ({e})'
    if why:
        shutil.rmtree(d, ignore_errors=True)
        print(f'SETUP FAILED: --minified, but the code could not be minified: {why}', flush=True)
        sys.exit(2)
    open(os.path.join(d, MINIFIED_MARK), 'w').close()
    return d


def into_netns(argv):
    """Re-run this script in a new network namespace; it brings the loopback interface up as root there
    (lo_up), then carries on as the user who started it. (The minified copy, if any, is already built: the hidden --minified-dir argument names it. An argument, not an environment variable, so it
    can't leak into the tests' own nested runs or be left over in someone's shell.)"""
    missing = [t for t in ('unshare', 'ip', 'iptables') if not shutil.which(t) and not os.path.exists('/usr/sbin/' + t)]
    if missing:
        print(f'SETUP FAILED: the gate blocks the network with {", ".join(missing)}, which isn\'t installed '
              '(apt-get install util-linux iproute2 iptables).', flush=True)
        sys.exit(2)
    me = pwd.getpwuid(os.getuid()).pw_name
    inner = ['env', f'SCB_GATE_LO_UP={me}', f'SCB_GATE_PATH={os.environ.get("PATH", "")}',
             sys.executable, os.path.abspath(__file__)] + argv
    if os.geteuid() == 0:
        cmd = ['unshare', '-n', '--'] + inner
    elif shutil.which('sudo') and subprocess.run(['sudo', '-n', 'true'], capture_output=True).returncode == 0:
        cmd = ['sudo', '-n', '-E', 'unshare', '-n', '--'] + inner
    else:
        print('SETUP FAILED: can\'t block the network here: the gate needs root or passwordless sudo for a network namespace.\n'
              '  For a local debugging run with the network on, add --allow-network (it is then not a gate run).', flush=True)
        sys.exit(2)
    os.execvp(cmd[0], cmd)


# The blocked network. With only the loopback interface, Chrome decides the phone is offline (navigator.onLine is
# false) and the app holds back what it does online, so tests of those paths fail or pass without testing anything.
# So the namespace gets a live-looking link and a default route (Chrome reports online, like a phone with signal),
# and a firewall that refuses everything leaving the machine at once (like every outside server being down).
NETNS_SETUP = [
    ['ip', 'link', 'set', 'lo', 'up'],
    ['ip', 'link', 'add', 'scbgate0', 'type', 'veth', 'peer', 'name', 'scbgate1'],
    ['ip', 'addr', 'add', '10.255.255.1/24', 'dev', 'scbgate0'],
    ['ip', 'addr', 'add', '10.255.255.2/24', 'dev', 'scbgate1'],
    ['ip', 'link', 'set', 'scbgate0', 'up'],
    ['ip', 'link', 'set', 'scbgate1', 'up'],
    ['ip', 'route', 'add', 'default', 'via', '10.255.255.2', 'dev', 'scbgate0'],
    ['iptables', '-A', 'OUTPUT', '-o', 'lo', '-j', 'ACCEPT'],
    ['iptables', '-A', 'OUTPUT', '-p', 'tcp', '-j', 'REJECT', '--reject-with', 'tcp-reset'],
    ['iptables', '-A', 'OUTPUT', '-j', 'REJECT'],
]
NETNS_SETUP_V6 = [['ip6tables', '-A', 'OUTPUT', '-o', 'lo', '-j', 'ACCEPT'], ['ip6tables', '-A', 'OUTPUT', '-j', 'REJECT']]



def addresses():
    """The links and their addresses, as Linux says them now."""
    return ''.join(subprocess.run(['ip', '-o', what, 'show'], capture_output=True, text=True).stdout for what in ('link', 'addr'))


def settled(look=addresses, limit=10, pause=0.2):
    """Wait until the blocked network has stopped changing: both links up, no address still being checked ("tentative"), and the same twice.
    When an address appears or changes, Chrome drops every file it's loading: a page opened in the first seconds lost its code (Dec 24)."""
    end, was = time.monotonic() + limit, None
    while time.monotonic() < end:
        now = look()
        if now == was and now.count('state UP') == 2 and 'tentative' not in now:
            return True
        was = now
        time.sleep(pause)
    return False


def netns_child():
    """Inside the new network namespace, as root: set up the blocked network, then go back to the user who started the gate."""
    user = os.environ.pop('SCB_GATE_LO_UP', None)
    if user is None:
        return
    path = os.environ.pop('SCB_GATE_PATH', os.environ.get('PATH', ''))
    try:   # the two new links get no IPv6 address of their own accord (Linux would add one and check it for a second or two)
        with open('/proc/sys/net/ipv6/conf/default/disable_ipv6', 'w') as f:
            f.write('1')
    except OSError:
        pass   # no IPv6 here, or not ours to set: settled() below waits
    for cmd in NETNS_SETUP:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            print(f'SETUP FAILED: couldn\'t set up the blocked network at "{" ".join(cmd)}": {p.stderr.strip()}', flush=True)
            sys.exit(2)
    if shutil.which('ip6tables'):
        for cmd in NETNS_SETUP_V6:
            subprocess.run(cmd, capture_output=True)
    if not settled():
        print(f'SETUP FAILED: the blocked network didn\'t settle:\n{addresses()}', flush=True)
        sys.exit(2)
    os.environ['SCB_GATE_NETNS'] = '1'
    if os.geteuid() == 0 and user != 'root':
        os.execvp('sudo', ['sudo', '-n', '-E', '-u', user, 'env', f'PATH={path}', 'SCB_GATE_NETNS=1',
                           sys.executable, os.path.abspath(__file__)] + sys.argv[1:])


def build_farm(fixture, minified=None, into=None):
    """A throwaway copy of the repository: web/data is the fixture, the kelp tiles (day-dependent) are left out,
    tools/ holds copies so a test's own path leads back here, and everything else links to the repository
    (the code files link to the minified copies instead, with --minified)."""
    farm = tempfile.mkdtemp(prefix='scb-gate-', dir=into)
    for e in os.listdir(ROOT):
        if e not in ('web', 'tools', '.git'):
            os.symlink(os.path.join(ROOT, e), os.path.join(farm, e))
    web = os.path.join(farm, 'web')
    os.makedirs(os.path.join(web, 'data'))
    for e in os.listdir(os.path.join(ROOT, 'web')):
        if e == 'data':
            continue
        if e == 'tiles':
            os.makedirs(os.path.join(web, 'tiles'))
            for t in os.listdir(os.path.join(ROOT, 'web', 'tiles')):
                if t != 'kelp':
                    os.symlink(os.path.join(ROOT, 'web', 'tiles', t), os.path.join(web, 'tiles', t))
            continue
        src = os.path.join(minified, e) if minified and e in CODE_FILES and os.path.exists(os.path.join(minified, e)) else os.path.join(ROOT, 'web', e)
        os.symlink(src, os.path.join(web, e))
    for e in os.listdir(fixture):
        if e not in FIXTURE_EXTRAS:
            src = os.path.join(fixture, e)
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, os.path.join(web, 'data', e))
    os.makedirs(os.path.join(farm, 'tools'))
    for e in os.listdir(TOOLS):
        src = os.path.join(TOOLS, e)
        if os.path.isdir(src):
            os.symlink(src, os.path.join(farm, 'tools', e))
        else:
            shutil.copy2(src, os.path.join(farm, 'tools', e))
    os.makedirs(os.path.join(farm, 'gate-logs'))
    return farm


# Python's own http.server, with one change: 1024 connections may wait instead of 5. A page asks for dozens of files at once, and on a busy
# machine the sixth was turned away and came a second or more late, or never: a page without its data or its styles failed a good test.
SERVER = '''import functools, http.server as h, sys
class Server(h.ThreadingHTTPServer):
    request_queue_size = 1024
Server(('127.0.0.1', int(sys.argv[1])), functools.partial(h.SimpleHTTPRequestHandler, directory=sys.argv[2])).serve_forever()
'''


def turned_away():
    """How many connections this network has turned away because too many were waiting (0 if the machine doesn't say)."""
    try:
        names, counts = [x.split() for x in open('/proc/net/netstat') if x.startswith('TcpExt:')]
        return int(counts[names.index('ListenOverflows')])
    except (OSError, ValueError):
        return 0


def start_server(web, port):
    p = subprocess.Popen([sys.executable, '-c', SERVER, str(port), web],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(100):
        if p.poll() is not None:
            break
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{port}/index.html', timeout=1).read(1)
            return p
        except OSError:
            time.sleep(0.1)
    stop(p)
    print(f'SETUP FAILED: the local test server didn\'t start on port {port} (is the port in use?)', flush=True)
    sys.exit(2)


def stop(p):
    if p and p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()


def page_notes(path):
    """What tools/patient.py wrote about a test's pages, as [files they asked the local test server for and didn't get, how often they stood still]: a line each, or ''."""
    lost, still = {}, []
    for x in open(path) if os.path.exists(path) else []:
        try:
            kind, *what, at = json.loads(x)
        except ValueError:      # a test stopped while it wrote this line
            continue
        if kind == 'lost':
            lost.setdefault((what[0] or 'the page itself', what[1]), []).append(at)
        else:
            still.append(what[0])
    said = [f'{n} ({r}, {len(at)}x, first at {at[0]} s)' for (n, r), at in lost.items()]
    return [', '.join(said[:8]) + (f' and {len(said) - 8} more' if len(said) > 8 else ''),
            f'{len(still)} time{"s" if len(still) > 1 else ""} for 3 seconds or more, the longest {max(still)} s' if still else '']


def run_one(f, s, farm, url, env):
    # The course test extracts named functions from the source, even on the minified pass.
    # It reads only app.js. The Go To browser tests still exercise the served build in both passes.
    path = os.path.join(TOOLS if f == 'test_course_state.cjs' else os.path.join(farm, 'tools'), f)
    style = s.get('args', {}).get(f, 'url')
    cmd = (['node', path] if f.endswith(('.mjs', '.cjs')) else [sys.executable, path]) + {'url': [url], 'web': [os.path.join(farm, 'web')], 'none': []}[style]
    limit = s.get('timeouts', {}).get(f, s.get('timeout_s', 300))
    log = os.path.join(farm, 'gate-logs', f + '.log')
    if os.path.exists(log + '.lost'):      # the round before (--repeat)
        os.remove(log + '.lost')
    t0, away = time.monotonic(), turned_away()
    with open(log, 'w') as out:
        p = subprocess.Popen(cmd, cwd=farm, env=dict(env, SCB_GATE_LOST=log + '.lost'), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        try:
            rc, why = p.wait(timeout=limit), ''
        except subprocess.TimeoutExpired:
            stop(p)
            rc, why = None, f'timed out after {limit} s'
    secs = time.monotonic() - t0
    text = open(log, errors='replace').read()
    if rc is None:
        verdict = 'failed'
    elif rc != 0:
        verdict, why = 'failed', f'exit code {rc}'
    elif PRINTED_FAIL.search(text):
        verdict, why = 'failed', 'printed a failure'
    elif SKIPPED.search(text):
        verdict, why = 'skipped', SKIPPED.search(text) and text[SKIPPED.search(text).start():].splitlines()[0]
    else:
        verdict = 'passed'
    away = turned_away() - away
    if verdict == 'failed' and away:      # said, never excused: the file still failed
        text = text.rstrip() + f'\n(connections turned away while it ran: {away} times, retries counted; a page may have missed a file)\n'
    lost, still = page_notes(log + '.lost')
    if still:
        text = text.rstrip() + f'\nA PAGE STOOD STILL: {still}\n'
    if lost:      # the same: said, never excused. On a pass it's only said
        text = text.rstrip() + f'\nAPP FILES THAT DID NOT LOAD: {lost}\n'
        why += f'; app files did not load: {lost}' if verdict == 'failed' else ''
    return verdict, why, secs, text


def show(f, verdict, why, secs, text):
    lines = text.rstrip().splitlines()
    # the end of it, and before that every failure and every note (a slow try, say), each with its detail lines (five spaces). 60 failures,
    # 60 notes and 60 detail lines of each at most, counted apart so that notes never hide a failure
    early, kind, heads, more = [], '', {'FAIL': 0, 'NOTE': 0}, {'FAIL': 0, 'NOTE': 0}
    tracing, traces = False, 0
    for x in lines[:-25]:
        # Python frames start with two spaces. Keep them through the unindented exception
        # line, even when stderr precedes the FAIL on stdout. The tail is printed once below.
        if verdict == 'failed' and x == 'Traceback (most recent call last):' and traces < 60:
            kind, tracing = '', True
            traces += 1
            early.append(x)
            continue
        if tracing:
            early.append(x)
            tracing = not x or x[0].isspace()
            continue
        if x[:4] in heads:
            kind = x[:4]; heads[kind] += 1
            if heads[kind] > 60: kind = ''
        elif kind and x.startswith('     '):
            more[kind] += 1
            if more[kind] > 60: continue
        else:
            kind = ''
        if kind:
            early.append(x)
    print('\n'.join(early + lines[-25:]))
    print(f'-> {verdict.upper()} in {secs:.0f} s' + (f' ({why})' if why else ''))
    print('::endgroup::', flush=True)
    if verdict == 'failed':
        print(f'::error::{f} failed: {why}', flush=True)


def sweep(folder):
    """Stop everything still running out of this folder: a test, its server or its runner that outlived the run (they all name it)."""
    left = []
    for pid in filter(str.isdigit, os.listdir('/proc')):
        try:
            if (folder + '/').encode() in open(f'/proc/{pid}/cmdline', 'rb').read():
                left.append(pid)
                os.kill(int(pid), signal.SIGKILL)
        except PermissionError:      # sudo's own process is root's
            subprocess.run(['sudo', '-n', 'kill', '-9', pid], capture_output=True)
        except OSError:
            pass
    return left


def apart(f, box, port, limit, minidir, network):
    """One file in its own run of this script, in the folder `box`. What it says comes back in a file, not from its printout, and only a
    clean exit with that answer counts: a run that stops, hangs or can't start is a failure, whatever it printed."""
    os.mkdir(box)
    argv = [sys.executable, os.path.abspath(__file__), '--only', f, '--port', str(port), '--result', os.path.join(box, 'result.json')]
    if network:
        argv.append('--allow-network')
    try:
        if minidir:      # each run throws its copy away
            shutil.copytree(minidir, os.path.join(box, 'scb-min-copy'))
            argv += ['--minified', '--minified-dir', os.path.join(box, 'scb-min-copy')]
        t0 = time.monotonic()
        with open(os.path.join(box, 'log'), 'w') as out:
            p = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
            try:
                rc = p.wait(timeout=limit + RUN_EXTRA_S)      # the run has its own limit for the test: this is for the run itself
            except subprocess.TimeoutExpired:
                rc = None
        sweep(box)
        said = open(os.path.join(box, 'log'), errors='replace').read()
        try:
            r = json.load(open(os.path.join(box, 'result.json')))
            verdict, why, secs, text = r['verdict'], r['why'], r['secs'], r['text']
        except (OSError, ValueError, KeyError, TypeError):
            verdict, why, secs, text = 'failed', 'its run gave no result' + (f' (exit code {rc})' if rc is not None else ', and was stopped'), time.monotonic() - t0, said
        if verdict != 'failed' and rc != 0:
            verdict, why = 'failed', f'its run ended with exit code {rc}' if rc is not None else 'its run never ended, and was stopped'
        return verdict, why, secs, text, rc == 2      # 2: the gate itself couldn't be set up
    finally:
        shutil.rmtree(box, ignore_errors=True)


def may_try_again(s, a, names):
    """The files that may have a second try in this run (plans/tests-in-parts.md, Dec 30, 2026): the ones suites.json names, and only in a
    run of the gate's whole list, until the trial's last day. Anything else, or a date that can't be read: none."""
    st = s.get('second_try')
    if not isinstance(st, dict) or a.only or a.lists or names != ['gate'] or a.repeat != 1 or a.allow_network or a.result:
        return set()
    try:
        until = dt.date.fromisoformat(str(st.get('until')))
    except ValueError:
        return set()
    return set(st.get('files') or []) if dt.datetime.now(dt.timezone.utc).date() <= until else set()


def first_failure(why, text):
    """One line for what failed: the runner's own reason (a time limit, say) and the first line the test printed as a failure."""
    m = PRINTED_FAIL.search(text)
    line = ' '.join(text[m.start():].splitlines()[0].split()) if m else ''
    return ('; '.join(x for x in ('' if why == 'printed a failure' else why, line) if x) or 'failed')[:200]


TWICE = 'failed twice: first '


def again_note(verdict, why):
    prefix = {'passed': AGAIN, 'failed': TWICE}.get(verdict)
    return bool(prefix and isinstance(why, str) and why.startswith(prefix) and why != prefix)


def say_again(seconds, failed):
    """Report recoveries and failures separately in both the log and the job summary."""
    for f, first in seconds:
        print(f'::warning::SECOND TRY: {f} failed its first try ({first}) and passed its second', flush=True)
    for f, why in failed:
        print(f'::error::SECOND TRY: {f} {why}', flush=True)
    if (seconds or failed) and os.environ.get('GITHUB_STEP_SUMMARY'):
        try:
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
                out.write(''.join(f'- SECOND TRY: `{f}` failed its first try ({first}) and passed its second\n' for f, first in seconds))
                out.write(''.join(f'- SECOND TRY: `{f}` {why}\n' for f, why in failed))
        except OSError:
            pass


def run_many(files, s, jobs, a, minidir, again=()):
    """The files `jobs` at a time, then the ones that run alone. Then, for the files in `again`, a second try (see may_try_again).
    Returns (results, True if the gate couldn't be set up)."""
    first, alone, results, broken, n, firsts = s.get('first', []), s.get('alone', []), [], False, 0, {}
    # In its own network every run can have the same port. Where they share one (already inside a gate run, or --allow-network), each gets its own.
    shared = a.allow_network or os.environ.get('SCB_GATE_NETNS') == '1'
    top = tempfile.mkdtemp(prefix='scb-jobs-')
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))      # a run told to stop takes its files' runs with it (below), as Ctrl-C does
    try:
        for rnd in range(a.repeat):
            note = f' (run {rnd + 1} of {a.repeat})' if a.repeat > 1 else ''
            together = sorted((f for f in files if f not in alone), key=lambda f: first.index(f) if f in first else len(first))
            for batch, at_once in ((together, jobs), ([f for f in files if f in alone], 1)):
                with ThreadPoolExecutor(at_once) as pool:
                    waiting, going = list(batch), {}
                    try:
                        while going or (waiting and not broken):
                            while waiting and not broken and len(going) < at_once:
                                f = waiting.pop(0)
                                limit = s.get('timeouts', {}).get(f, s.get('timeout_s', 300))
                                going[pool.submit(apart, f, os.path.join(top, str(n)), a.port + (n if shared else 0), limit, minidir, a.allow_network)] = f
                                n += 1
                                print(f'started {f}{note}', flush=True)      # so a run that's cut off says what was going
                            for done in wait(going, return_when=FIRST_COMPLETED).done:
                                f = going.pop(done)
                                try:
                                    verdict, why, secs, text, bad = done.result()
                                except Exception as e:      # a full disk, say: this file wasn't tested, so it failed
                                    verdict, why, secs, text, bad = 'failed', f'its run couldn\'t be made ({e!r})', 0, '', False
                                print(f'::group::{f}{note}')
                                show(f, verdict, why, secs, text)
                                results.append((f, verdict, why, secs))
                                if verdict == 'failed':
                                    firsts[f] = first_failure(why, text)
                                broken = broken or bad      # the rest would fail the same way: start no more, but hear out the ones going
                    except BaseException:
                        sweep(top)
                        raise
        # A second try: only when every file that failed may have one and there are at most two, alone, after all the others.
        failed = [i for i, r in enumerate(results) if r[1] == 'failed']
        if failed and again and not broken:
            if len(failed) > 2 or not all(results[i][0] in again for i in failed):
                print(f'No second try: {len(failed)} files failed' + (', and more than two is not chance' if len(failed) > 2 else '')
                      + ('' if all(results[i][0] in again for i in failed) else ', and not every one of them is a file that may have one') + '.', flush=True)
            for i in failed if len(failed) <= 2 and all(results[j][0] in again for j in failed) else []:
                f, _, why, _ = results[i]
                print(f'started {f} (second try)', flush=True)
                try:
                    verdict, why2, secs, text, bad = apart(f, os.path.join(top, str(n)), a.port + (n if shared else 0), s.get('timeouts', {}).get(f, s.get('timeout_s', 300)), minidir, a.allow_network)
                except BaseException:
                    sweep(top)
                    raise
                n += 1
                print(f'::group::{f} (second try)')
                show(f, verdict, why2, secs, text)
                if bad:
                    broken = True
                    break
                if verdict == 'passed':
                    results[i] = (f, 'passed', AGAIN + firsts.get(f, why or 'failed'), secs)
                else:      # skipped counts as failed: the first try's failure stands
                    results[i] = (f, 'failed', f'{TWICE}{firsts.get(f, why or "failed")}; then {first_failure(why2, text) if verdict == "failed" else "its second try was " + verdict}', secs)
        return results, broken
    finally:
        sweep(top)
        shutil.rmtree(top, ignore_errors=True)


def code_mark(web):
    """One number for the code files in this folder, the same as daily.yml's "shipped" step finds for the build: what is published is what was tested."""
    lines = [f'{hashlib.sha256(open(os.path.join(web, f), "rb").read()).hexdigest()}  {f}\n' for f in CODE_FILES if os.path.isfile(os.path.join(web, f))]
    return hashlib.sha256(''.join(lines).encode()).hexdigest()


def join_parts(path, s, man, build, tested):
    """Add up what the parts of a split gate said (--join). A pass needs every listed file in them exactly once and passed; anything else, or
    anything unreadable, is a failure. Returns the exit code; on a pass the commit and its code_mark go into the file `tested`, if one is named."""
    listed, here, attempt = s['lists']['gate'], commit(), os.environ.get('GITHUB_RUN_ATTEMPT', '')
    wrong, parts, ran, codes = [], {}, [], set()
    try:
        answers = json.load(open(path))
        if not isinstance(answers, dict):
            raise ValueError('not a list of parts')
    except (OSError, ValueError) as e:
        answers = {}
        wrong.append(f'the parts\' answers can\'t be read ({e})')
    if not here:
        wrong.append('git doesn\'t say which commit this is, so the parts can\'t be checked against it')
    for name, text in sorted(answers.items()):
        try:
            x = json.loads(text)
            k, of, took = int(x['part']), int(x['of']), float(x['took'])
            rows = [(str(f), verdict, float(secs), *note) for f, verdict, secs, *note in x['results']]      # optional fourth value records both attempts
            if not all(len(r) == 3 or (len(r) == 4 and again_note(r[1], r[3])) for r in rows):
                raise ValueError('a second try that makes no sense')
            if not all(0 <= secs < 1e6 for secs in [took] + [r[2] for r in rows]):      # NaN too
                raise ValueError('a time that makes no sense')
            bad = ([f'it ran on commit {str(x["commit"])[:7] or "(unknown)"}, not {here[:7]}'] if x['commit'] != here else []) + \
                  ([f'it is from attempt {x["attempt"]}, not {attempt}: use "Re-run all jobs", never only the failed ones'] if x['attempt'] != attempt else []) + \
                  ([f'it ran the list {x["lists"]}, not the gate'] if x['lists'] != ['gate'] else []) + \
                  (['it ran with the network on'] if x['network'] != 'off' else []) + \
                  ([f'its build was "{x["build"]}"'] if x['build'] != build else [])
            codes.add(str(x['code']))
        except (ValueError, KeyError, TypeError) as e:
            wrong.append(f'{name}: its answer can\'t be read ({type(e).__name__})')
            continue
        wrong += [f'part {k} of {of}: {b}' for b in bad]
        if k in parts:
            wrong.append(f'part {k} of {of} answered twice')
        parts[k] = (of, took)
        ran += rows
    ofs = sorted({of for of, _ in parts.values()})
    if len(ofs) > 1:
        wrong.append(f'the parts don\'t agree on the split: some are of {" and some of ".join(map(str, ofs))}')
    for k in range(1, (ofs[-1] if ofs else 0) + 1):
        if k not in parts:
            wrong.append(f'part {k} of {ofs[-1]} gave no answer')
    if not parts:
        wrong.append('no part gave an answer')
    if len(codes) > 1:
        wrong.append('the parts tested different code files')
    count = {}
    for f, verdict, secs, *_ in ran:
        count.setdefault(f, []).append(verdict)
        print(f'{verdict} in {secs:.0f} s: {f}')
    for f in listed:
        said = count.get(f, [])
        if not said:
            wrong.append(f'{f} never ran')
        elif len(said) > 1:
            wrong.append(f'{f} ran {len(said)} times')
        wrong += [f'{f} {v if v in ("failed", "skipped") else f"has no verdict I know ({v!r})"}' for v in said
                  if v != 'passed' and not (v == 'skipped' and build == 'minified' and f in SKIPS_MINIFIED)]
    wrong += [f'{f} is not in the list, but a part ran it' for f in count if f not in listed]
    # Passed only on a second try: at most two in the whole run, and only files the list names, whatever a part said.
    named = s.get('second_try', {}).get('files', []) if isinstance(s.get('second_try'), dict) else []
    seconds = [(r[0], r[3][len(AGAIN):]) for r in ran if len(r) == 4 and r[1] == 'passed']
    failed_again = [(r[0], r[3]) for r in ran if len(r) == 4 and r[1] == 'failed']
    wrong += [f'{f} passed only on a second try, and it is not a file that may have one' for f, _ in seconds if f not in named]
    if len(seconds) > 2:
        wrong.append(f'{len(seconds)} files passed only on a second try ({", ".join(f for f, _ in seconds)}): more than two is not chance')
    n = {v: sum(1 for r in ran if r[1] == v) for v in ('passed', 'failed', 'skipped')}
    mins, secs = divmod(int(max([took for _, took in parts.values()] or [0])), 60)
    print(f'GATE SUMMARY: {n["passed"]} passed, {n["failed"]} failed, {len(s["lists"].get("known_bugs", []))} known bugs, '
          f'{n["skipped"]} skipped, {len(s["lists"].get("unsorted", []))} unsorted, of {len(listed)} in the list, in {mins} min {secs} s on '
          f'{len(parts)} machines (the slowest). Lists: gate. Build: {build}. Data: {os.path.basename(s["fixture"])}, clock {clock(man):%Y-%m-%d %H:%M} UTC. '
          f'Commit: {here[:7]}. {"NOT A PASS: " + str(len(wrong)) + " wrong" if wrong else "Every listed file ran once, and none failed"}.'
          + (f' Second try: {len(seconds)} passed only on a second try.' if seconds else '')
          + (f' Second try: {len(failed_again)} failed twice.' if failed_again else ''), flush=True)
    say_again(seconds, failed_again)
    for w in wrong:
        print(f'::error::{w}', flush=True)
    if tested and not wrong:
        with open(tested, 'w') as f:
            f.write(f'{here} {codes.pop()}\n')
    return 1 if wrong else 0


def finish(results, files, s, a, names, pin, minidir, took, at_once=''):
    """The summary line, what didn't pass, and the exit code."""
    missed = len(files) * a.repeat - sum(1 for r in results if r[0] in files)
    if missed > 0:      # never a pass with a file unaccounted for
        results.append((f'({missed} more)', 'failed', 'never ran', 0))
    if a.part:
        with open(a.part_result, 'w') as f:
            json.dump({'part': a.part[0], 'of': a.part[1], 'commit': commit(), 'attempt': os.environ.get('GITHUB_RUN_ATTEMPT', ''), 'lists': names, 'network': 'on' if a.allow_network else 'off',
                       'build': 'minified' if minidir else 'as written', 'code': a.code, 'took': round(took), 'results': [[f, v, round(t)] + ([why] if again_note(v, why) else []) for f, v, why, t in results]}, f)
    n = {v: sum(1 for r in results if r[1] == v) for v in ('passed', 'failed', 'skipped')}
    seconds = [(f, why[len(AGAIN):]) for f, v, why, _ in results if v == 'passed' and why.startswith(AGAIN)]
    failed_again = [(f, why) for f, v, why, _ in results if v == 'failed' and again_note(v, why)]
    mins, secs = divmod(int(took), 60)
    title = 'GATE SUMMARY' if not a.part else f'GATE PART {a.part[0]} OF {a.part[1]}'      # a part is never the gate: --join says whether that passed
    print(f'{title}: {n["passed"]} passed, {n["failed"]} failed, {len(s["lists"].get("known_bugs", []))} known bugs, '
          f'{n["skipped"]} skipped, {len(s["lists"].get("unsorted", []))} unsorted, in {mins} min {secs} s{at_once}. '
          f'Lists: {", ".join(names) if not a.only else "only " + ", ".join(a.only)}. '
          f'Data: {os.path.basename(s["fixture"])}, clock {pin:%Y-%m-%d %H:%M} UTC. '
          f'Network: {"ON (not a gate run)" if a.allow_network else "off"}. '
          f'Build: {"minified" if minidir else "as written"}.'
          + (f' Second try: {len(seconds)} passed only on a second try.' if seconds else '')
          + (f' Second try: {len(failed_again)} failed twice.' if failed_again else ''), flush=True)
    say_again(seconds, failed_again)
    for f, v, why, _ in results:
        if v != 'passed':
            print(f'  {v.upper()}: {f} ({why})')
    sys.exit(1 if n['failed'] or not results else 0)


def main():
    netns_child()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--list', action='append', dest='lists')
    ap.add_argument('--only', action='append')
    ap.add_argument('--repeat', type=int, default=1)
    ap.add_argument('--port', type=int, default=8796)
    ap.add_argument('--allow-network', action='store_true')
    ap.add_argument('--minified', action='store_true')
    ap.add_argument('--minified-dir', help=argparse.SUPPRESS)   # the inner re-run's: the minified copy the first run already made
    ap.add_argument('--jobs', type=int)
    ap.add_argument('--result', help=argparse.SUPPRESS)   # where one file's own run (--jobs) leaves what happened
    ap.add_argument('--part')
    ap.add_argument('--part-result')
    ap.add_argument('--join')
    ap.add_argument('--tested', help=argparse.SUPPRESS)
    ap.add_argument('--check-lists', action='store_true')
    ap.add_argument('--check-fixture', action='store_true')
    a = ap.parse_args()
    if a.jobs is not None and a.jobs < 1:
        ap.error('--jobs needs 1 or more')
    if bool(a.part) != bool(a.part_result):
        ap.error('--part and --part-result go together')
    if a.part:
        m = re.fullmatch(r'([1-9]\d?)/([1-9]\d?)', a.part)
        if not m or int(m[1]) > int(m[2]):
            ap.error('--part is K/N, such as 2/5')
        if a.only or a.lists or a.repeat != 1 or a.allow_network or a.join:
            ap.error('--part is part of one whole gate run: not with --only, --list, --repeat, --allow-network or --join')
        a.part = (int(m[1]), int(m[2]))
        if os.path.exists(a.part_result):      # an older answer must not stand in for this run's
            os.remove(a.part_result)
    s = load_suites()

    errs = check_lists(s)
    for name in a.lists or []:
        if name not in LISTS:
            errs.append(f'unknown list "{name}" (the lists are {", ".join(LISTS)})')
    if a.check_lists:
        print('\n'.join(errs) if errs else 'LISTS OK: every test file is in exactly one list')
        sys.exit(1 if errs else 0)
    ferrs, man = check_fixture(s)
    if a.check_fixture:
        print('\n'.join(ferrs) if ferrs else f'FIXTURE OK: {s["fixture"]}, {len(man["files"])} files, clock {man["clock_utc"]}')
        sys.exit(1 if ferrs else 0)
    if errs or ferrs:
        print('SETUP FAILED: nothing was run.\n  ' + '\n  '.join(errs + ferrs), flush=True)
        sys.exit(2)
    if a.join:
        sys.exit(join_parts(a.join, s, man, 'minified' if a.minified else 'as written', a.tested))

    names = a.lists or ['gate']
    files = a.only or [f for n in names if n not in ('known_bugs', 'unsorted') for f in s['lists'].get(n, [])]
    if a.part:
        if a.part[1] > len(files):
            print(f'SETUP FAILED: {a.part[1]} parts for {len(files)} files: a part would have nothing to run.', flush=True)
            sys.exit(2)
        files = split_files(files, a.part[1], max(1, s.get('jobs', {}).get('gate', 1)), file_times(), s.get('alone', []))[a.part[0] - 1]
    jobs = a.jobs or (min([s.get('jobs', {}).get(n, 1) for n in names] + [max(1, (os.cpu_count() or 1) - 1)]) if not a.only else 1)
    many = jobs > 1 and len(files) > 1 and not a.result
    minidir, argv = None, sys.argv[1:]
    if a.minified_dir and not a.minified:
        print('SETUP FAILED: --minified-dir is only for --minified runs.', flush=True)
        sys.exit(2)
    if a.minified:
        if a.minified_dir:    # the inner re-run: only a folder this script made (marker file, ours) is trusted
            md = a.minified_dir
            if not (os.path.isdir(md) and os.path.isfile(os.path.join(md, MINIFIED_MARK)) and os.stat(md).st_uid == os.getuid()
                    and os.path.basename(md.rstrip('/')).startswith('scb-min-')):
                print(f'SETUP FAILED: --minified-dir {md} is not a minified copy this script made.', flush=True)
                sys.exit(2)
            minidir = md
        else:
            minidir = minified_web()
            argv = argv + ['--minified-dir', minidir]
    a.code = code_mark(minidir or os.path.join(ROOT, 'web')) if a.part else ''
    if many:
        t_all = time.monotonic()
        try:
            results, broken = run_many(files, s, jobs, a, minidir, may_try_again(s, a, names))
        finally:
            if minidir:
                shutil.rmtree(minidir, ignore_errors=True)
        if broken:
            print('SETUP FAILED: the gate stopped at the file above; see why there.', flush=True)
            sys.exit(2)
        finish(results, files, s, a, names, clock(man), minidir, time.monotonic() - t_all, f', {jobs} at a time')
    if not a.allow_network and os.environ.get('SCB_GATE_NETNS') != '1':
        into_netns(argv)            # doesn't return
    leak = None if a.allow_network else outside_reachable()
    if leak:
        print(f'SETUP FAILED: the network isn\'t blocked ({leak} answered).', flush=True)
        sys.exit(2)
    lib = faketime_lib()
    if not lib:
        print('SETUP FAILED: libfaketime is missing, so the test clock can\'t be pinned (apt-get install faketime).', flush=True)
        sys.exit(2)

    pin = clock(man)
    farm = build_farm(os.path.join(ROOT, s['fixture']), minidir, os.path.dirname(a.result) if a.result else None)
    url = f'http://127.0.0.1:{a.port}/'
    server = start_server(os.path.join(farm, 'web'), a.port)
    # libfaketime starts the wall clock and the monotonic clock at the pin, and both then run at normal speed.
    # (Leaving the monotonic clock real, FAKETIME_DONT_FAKE_MONOTONIC=1, makes Python's time.sleep fail with EINVAL.)
    env = dict(os.environ, TZ='UTC', FAKETIME='@' + pin.strftime('%Y-%m-%d %H:%M:%S'),
               LD_PRELOAD=(lib + ' ' + os.environ.get('LD_PRELOAD', '')).strip(), SCB_GATE='1', PYTHONDONTWRITEBYTECODE='1')
    env.pop('FAKETIME_DONT_FAKE_MONOTONIC', None)
    results, t_all = [], time.monotonic()
    try:
        for rnd in range(a.repeat):
            for f in files:
                print(f'::group::{f}' + (f' (run {rnd + 1} of {a.repeat})' if a.repeat > 1 else ''), flush=True)
                verdict, why, secs, text = run_one(f, s, farm, url, env)
                show(f, verdict, why, secs, text)
                results.append((f, verdict, why, secs))
                dead = server.poll() is not None
                if dead:
                    print('::error::the local test server stopped during the run', flush=True)
                    results.append(('(local test server)', 'failed', 'stopped', 0))
                    verdict, why = 'failed', 'the local test server stopped during the run'
                if a.result:
                    json.dump({'verdict': verdict, 'why': why, 'secs': secs, 'text': text}, open(a.result, 'w'))
                if dead:
                    break
    finally:
        stop(server)
        shutil.rmtree(farm, ignore_errors=True)
        if minidir:
            shutil.rmtree(minidir, ignore_errors=True)
    finish(results, files, s, a, names, pin, minidir, time.monotonic() - t_all)


if __name__ == '__main__':
    main()
