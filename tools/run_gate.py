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
  python3 tools/run_gate.py --shard 2/4         only the second of 4 parts of the list (the workflows run all 4 side by side)
  python3 tools/run_gate.py --check-lists       only: every test file is in exactly one list
  python3 tools/run_gate.py --check-fixture     only: the pinned data is complete and unchanged
  --minified        the code files (app.js, app.css and the rest) minified as the deploy minifies them (tools/minify_web.sh), so the
                    tests see the build that goes live; if minifying fails the run stops (SETUP FAILED, exit 2), never a plain build
  --allow-network   run with the network on (local debugging only: the summary says it isn't a gate run)
  --port N          the local test server's port (default 8796, which the tests expect)
  --shard I/N       part I of N: the files are dealt into N parts by their usual run time ("secs" in tools/suites.json, the
                    longest first, each to the part with the least time so far; a file with no time counts DEFAULT_SECS), so the
                    parts take about as long as each other. Every file is in exactly one part, always the same one for the same
                    list and times. The list and fixture checks run in every part. The summary line names the part.
Needs: Python 3.10+, libfaketime (apt-get install faketime) and, to block the network, root or passwordless sudo.
"""
import argparse, datetime as dt, hashlib, json, os, pwd, re, shutil, signal, socket, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
TOOLS = os.path.join(ROOT, 'tools')
LISTS = ('gate', 'server', 'audit', 'known_bugs', 'unsorted')
TEST_FILE = re.compile(r'^(test_.+\.(py|mjs)|smoke\.py|.+_test\.py)$')
FAKETIME_LIBS = ['/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1', '/usr/lib/aarch64-linux-gnu/faketime/libfaketime.so.1',
                 '/usr/local/lib/faketime/libfaketime.so.1', '/usr/lib/faketime/libfaketime.so.1']
# a printed failure, whatever the exit code: "FAIL ...", "FAILED: [...]", "FAILS: [...]" (not "FAILS: none" or "FAILS: []"), "3 passed, 1 failed"
PRINTED_FAIL = re.compile(r'^(FAIL\b|FAILED:|FAILS: (?!none\b|\[\]))|^\s*\d+ passed, [1-9]\d* failed', re.M)
SKIPPED = re.compile(r'^SKIP\b', re.M)
FIXTURE_EXTRAS = {'MANIFEST.json', 'README.md'}
MINIFIED_MARK = '.scb-minified'   # in a folder minified_web() made: the inner run trusts --minified-dir only for a folder with it
DEFAULT_SECS = 60   # --shard: the run time assumed for a file with none in "secs" (a new test)
CODE_FILES = ['app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'sw.js', 'home.js', 'pages.js', 'friends.js', 'logpage.js', 'boot.js', 'app.css']   # what tools/minify_web.sh reads (it minifies all but sw.js, home.js, pages.js, friends.js and boot.js)


def load_suites():
    return json.load(open(os.path.join(TOOLS, 'suites.json')))


def test_files():
    return sorted(f for f in os.listdir(TOOLS) if TEST_FILE.match(f) and os.path.isfile(os.path.join(TOOLS, f)))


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
    return errs


def parse_shard(text):
    """'I/N' -> (I, N) with 1 <= I <= N; anything else -> None."""
    m = re.fullmatch(r'\s*(\d+)\s*/\s*(\d+)\s*', text or '')
    if not m:
        return None
    i, n = int(m.group(1)), int(m.group(2))
    return (i, n) if 1 <= i <= n else None


def shard_files(files, secs, i, n):
    """Part i of n (1-based) of files, in their list order. Greedy: the longest file first (by secs, DEFAULT_SECS if it has
    none; ties by list position), each to the part with the least time so far (ties: the lowest part). Deterministic."""
    t = lambda f: secs.get(f, DEFAULT_SECS) if isinstance(secs.get(f, DEFAULT_SECS), (int, float)) else DEFAULT_SECS
    load, part = [0.0] * n, {}
    for k in sorted(range(len(files)), key=lambda k: (-t(files[k]), k)):
        b = min(range(n), key=lambda j: (load[j], j))
        load[b] += t(files[k])
        part[k] = b
    return [f for k, f in enumerate(files) if part[k] == i - 1]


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
    stray = sorted(set(os.listdir(d)) - set(man.get('files', {})) - FIXTURE_EXTRAS)
    if stray:
        errs.append(f'fixture: {", ".join(stray)} in {s["fixture"]} but not in its MANIFEST.json')
    try:
        clock(man)
    except Exception:
        errs.append('fixture: MANIFEST.json needs clock_utc, the moment the gate starts its clock at')
    return errs, man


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


def netns_child():
    """Inside the new network namespace, as root: set up the blocked network, then go back to the user who started the gate."""
    user = os.environ.pop('SCB_GATE_LO_UP', None)
    if user is None:
        return
    path = os.environ.pop('SCB_GATE_PATH', os.environ.get('PATH', ''))
    for cmd in NETNS_SETUP:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            print(f'SETUP FAILED: couldn\'t set up the blocked network at "{" ".join(cmd)}": {p.stderr.strip()}', flush=True)
            sys.exit(2)
    if shutil.which('ip6tables'):
        for cmd in NETNS_SETUP_V6:
            subprocess.run(cmd, capture_output=True)
    os.environ['SCB_GATE_NETNS'] = '1'
    if os.geteuid() == 0 and user != 'root':
        os.execvp('sudo', ['sudo', '-n', '-E', '-u', user, 'env', f'PATH={path}', 'SCB_GATE_NETNS=1',
                           sys.executable, os.path.abspath(__file__)] + sys.argv[1:])


def build_farm(fixture, minified=None):
    """A throwaway copy of the repository: web/data is the fixture, the kelp tiles (day-dependent) are left out,
    tools/ holds copies so a test's own path leads back here, and everything else links to the repository
    (the code files link to the minified copies instead, with --minified)."""
    farm = tempfile.mkdtemp(prefix='scb-gate-')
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


def start_server(web, port):
    p = subprocess.Popen([sys.executable, '-m', 'http.server', str(port), '--bind', '127.0.0.1', '--directory', web],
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


def run_one(f, s, farm, url, env):
    path = os.path.join(farm, 'tools', f)
    style = s.get('args', {}).get(f, 'url')
    cmd = (['node', path] if f.endswith('.mjs') else [sys.executable, path]) + {'url': [url], 'web': [os.path.join(farm, 'web')], 'none': []}[style]
    limit = s.get('timeouts', {}).get(f, s.get('timeout_s', 300))
    log = os.path.join(farm, 'gate-logs', f + '.log')
    t0 = time.monotonic()
    with open(log, 'w') as out:
        p = subprocess.Popen(cmd, cwd=farm, env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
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
    return verdict, why, secs, text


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
    ap.add_argument('--check-lists', action='store_true')
    ap.add_argument('--check-fixture', action='store_true')
    ap.add_argument('--shard', help='I/N: only part I of N of the files')
    a = ap.parse_args()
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
    shard = None
    if a.shard is not None:
        shard = parse_shard(a.shard)
        if not shard:
            errs.append(f'--shard {a.shard}: give I/N, two whole numbers with 1 <= I <= N (such as 2/4)')
    if errs or ferrs:
        print('SETUP FAILED: nothing was run.\n  ' + '\n  '.join(errs + ferrs), flush=True)
        sys.exit(2)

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

    names = a.lists or ['gate']
    files = a.only or [f for n in names if n not in ('known_bugs', 'unsorted') for f in s['lists'].get(n, [])]
    if shard:
        files = shard_files(files, s.get('secs', {}), *shard)
    pin = clock(man)
    farm = build_farm(os.path.join(ROOT, s['fixture']), minidir)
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
                print('\n'.join(text.rstrip().splitlines()[-25:]))
                print(f'-> {verdict.upper()} in {secs:.0f} s' + (f' ({why})' if why else ''))
                print('::endgroup::', flush=True)
                if verdict == 'failed':
                    print(f'::error::{f} failed: {why}', flush=True)
                results.append((f, verdict, why))
                if server.poll() is not None:
                    print('::error::the local test server stopped during the run', flush=True)
                    results.append(('(local test server)', 'failed', 'stopped'))
                    break
    finally:
        stop(server)
        shutil.rmtree(farm, ignore_errors=True)
        if minidir:
            shutil.rmtree(minidir, ignore_errors=True)
    n = {v: sum(1 for r in results if r[1] == v) for v in ('passed', 'failed', 'skipped')}
    mins, secs = divmod(int(time.monotonic() - t_all), 60)
    print(f'GATE SUMMARY: {n["passed"]} passed, {n["failed"]} failed, {len(s["lists"].get("known_bugs", []))} known bugs, '
          f'{n["skipped"]} skipped, {len(s["lists"].get("unsorted", []))} unsorted, in {mins} min {secs} s. '
          f'Lists: {", ".join(names) if not a.only else "only " + ", ".join(a.only)}. '
          + (f'Shard: {shard[0]} of {shard[1]} ({len(files)} files). ' if shard else '') +
          f'Data: {os.path.basename(s["fixture"])}, clock {pin:%Y-%m-%d %H:%M} UTC. '
          f'Network: {"ON (not a gate run)" if a.allow_network else "off"}. '
          f'Build: {"minified" if minidir else "as written"}.', flush=True)
    for f, v, why in results:
        if v != 'passed':
            print(f'  {v.upper()}: {f} ({why})')
    sys.exit(1 if n['failed'] or not results else 0)


if __name__ == '__main__':
    main()
