"""Data runs deploy only a commit whose push run passed the gate (tools/gated_commit.py), and the workflow wires it in.
Plain Python: no browser, no network (a local server stands in for GitHub).   python3 tools/test_gated_commit.py"""
import json, os, re, subprocess, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
TOOL = os.path.join(ROOT, 'tools', 'gated_commit.py')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gated_commit as gc

fails = []


def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-1500:]))
    if not ok:
        fails.append(name)


def sha(c):
    return (c * 40)[:40]


def run(c, conclusion='success', status='completed', event='push', branch='main', at='2026-12-12T10:00:00Z', **kw):
    d = {'head_sha': sha(c), 'status': status, 'conclusion': conclusion, 'head_branch': branch, 'event': event, 'created_at': at}
    d.update(kw)
    return d


HEAD = sha('a')

# ---- choose(): the rule
r = gc.choose({'workflow_runs': [run('a', at='2026-12-12T12:00:00Z'), run('b', at='2026-12-12T11:00:00Z')]}, HEAD)
check('newest push run passed: that commit, gate skipped', r[:2] == (HEAD, 'skip'), r)

r = gc.choose({'workflow_runs': [run('a', 'failure', at='2026-12-12T12:00:00Z'), run('b', at='2026-12-12T11:00:00Z')]}, HEAD)
check('newest failed, older passed: the older one, gate skipped', r[:2] == (sha('b'), 'skip'), r)
check('the reason names both commits and why', sha('b')[:7] in r[2] and HEAD[:7] in r[2] and 'failed' in r[2] and r[2].startswith('Using '), r)

r = gc.choose({'workflow_runs': [run('a', None, 'in_progress', at='2026-12-12T12:00:00Z'), run('b', at='2026-12-12T11:00:00Z')]}, HEAD)
check('newest still running: the older passed one', r[:2] == (sha('b'), 'skip') and 'still running' in r[2], r)

r = gc.choose({'workflow_runs': [run('a', 'cancelled', at='2026-12-12T12:00:00Z'), run('b', at='2026-12-12T11:00:00Z')]}, HEAD)
check('newest cancelled: the older passed one', r[:2] == (sha('b'), 'skip') and 'cancelled' in r[2], r)

r = gc.choose({'workflow_runs': [run('b', at='2026-12-12T11:00:00Z')]}, HEAD)
check('main has no push run yet: the passed one, and the reason says so', r[:2] == (sha('b'), 'skip') and 'no push' in r[2], r)

r = gc.choose({'workflow_runs': [run('a', 'failure'), run('b', 'failure'), run('c', 'cancelled')]}, HEAD)
check('none passed: HEAD, gate runs', r[:2] == (HEAD, 'run') and r[2].startswith('Using ' + HEAD[:7]), r)

r = gc.choose({'workflow_runs': []}, HEAD)
check('empty list: HEAD, gate runs', r[:2] == (HEAD, 'run'), r)

r = gc.choose({'workflow_runs': [run('b', branch='feature', at='2026-12-12T12:00:00Z'), run('c', event='schedule', at='2026-12-12T11:30:00Z'),
                                run('d', event='workflow_dispatch', at='2026-12-12T11:20:00Z'), run('e', at='2026-12-12T11:00:00Z')]}, HEAD)
check('a run on another branch or from another event is ignored', r[:2] == (sha('e'), 'skip'), r)

r = gc.choose({'workflow_runs': [run('x' * 1, at='2026-12-12T12:00:00Z', head_sha='nothex'), run('b', head_sha='abc123', at='2026-12-12T11:00:00Z'),
                                run('c', head_sha=sha('F').upper() + 'ZZ', at='2026-12-12T10:30:00Z'), run('d', at='2026-12-12T10:00:00Z')]}, HEAD)
check('a run whose sha is not 40 hex characters is ignored', r[:2] == (sha('d'), 'skip'), r)

r = gc.choose({'workflow_runs': [run('b', at='2026-12-12T10:00:00Z'), run('c', at='2026-12-12T12:00:00Z')]}, HEAD)
check('newest is decided by created_at, not list position', r[:2] == (sha('c'), 'skip'), r)

bad = [None, [], 'text', 5, {}, {'workflow_runs': None}, {'workflow_runs': 'x'}, {'workflow_runs': {'a': 1}}, {'workflow_runs': [None]},
       {'workflow_runs': ['x']}, {'workflow_runs': [{}]}, {'message': 'Not Found'}, {'workflow_runs': [{'head_sha': sha('b')}]},
       {'workflow_runs': [run('b', created_at=None)]}, {'workflow_runs': [run('b', conclusion=['success'])]}]
for b in bad:
    r = gc.choose(b, HEAD)
    check(f'malformed answer {json.dumps(b)[:50]}: HEAD, gate runs, a reason', r[0] == HEAD and r[1] == 'run' and len(r[2]) > 10, r)
r = gc.choose({'workflow_runs': [run('b')]}, 'not-a-sha')
check('a bad HEAD sha never gets "skip"', r[1] == 'run', r)
r = gc.choose({'workflow_runs': [run('a')]}, HEAD.upper())
check('sha case does not matter for a match', r[1] == 'skip', r)
check('only exactly "skip" or "run"', all(gc.choose(b, HEAD)[1] in ('skip', 'run') for b in bad), '')

# ---- the command line
out_file = os.path.join(tempfile.mkdtemp(prefix='scb-gc-'), 'out')
state = {'body': b'{}', 'code': 200, 'hits': 0, 'path': '', 'auth': ''}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        state['hits'] += 1; state['path'] = self.path; state['auth'] = self.headers.get('Authorization', '')
        self.send_response(state['code']); self.end_headers(); self.wfile.write(state['body'])
    def log_message(self, *a): pass


srv = HTTPServer(('127.0.0.1', 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = f'http://127.0.0.1:{srv.server_port}'


def cli(event, api=API, extra=None, output=True):
    open(out_file, 'w').close()
    env = {k: v for k, v in os.environ.items() if not k.startswith('GITHUB_')}
    env.update(GITHUB_REPOSITORY='me/repo', GITHUB_SHA=HEAD, GITHUB_EVENT_NAME=event, GITHUB_API_URL=api, GATED_COMMIT_RETRY_WAIT='0')
    if output:
        env['GITHUB_OUTPUT'] = out_file
    env.update(extra or {})
    p = subprocess.run([sys.executable, TOOL], env=env, capture_output=True, text=True, timeout=120)
    return p, open(out_file).read().splitlines()


state['hits'] = 0
p, lines = cli('push')
check('a push run: ref is its own commit, gate=run, no call to GitHub', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'] and state['hits'] == 0, (p.stdout, p.stderr, lines))
check('a push run still says in one line what it uses', len([l for l in p.stdout.splitlines() if l.strip()]) == 1 and 'push' in p.stdout and HEAD[:7] in p.stdout, p.stdout)

state.update(body=json.dumps({'workflow_runs': [run('a', 'failure', at='2026-12-12T12:00:00Z'), run('b', at='2026-12-12T11:00:00Z')]}).encode(), code=200)
for ev in ('schedule', 'workflow_dispatch', 'workflow_run'):
    p, lines = cli(ev, extra={'GITHUB_TOKEN': 'tok'})
    check(f'{ev}: the newest passed commit and gate=skip written to $GITHUB_OUTPUT', p.returncode == 0 and lines == [f'ref={sha("b")}', 'gate=skip'], (p.stdout, p.stderr, lines))
check('the request asks for this workflow\'s push runs on main, 50 at a time, with the token',
      '/repos/me/repo/actions/workflows/daily.yml/runs' in state['path'] and 'branch=main' in state['path'] and 'event=push' in state['path']
      and 'per_page=50' in state['path'] and state['auth'] == 'Bearer tok', state)
check('the log line is one plain line naming both commits', len([l for l in p.stdout.splitlines() if l.strip()]) == 1 and sha('b')[:7] in p.stdout and HEAD[:7] in p.stdout, p.stdout)

p, lines = cli('schedule', output=False)
check('no $GITHUB_OUTPUT: still exits 0 and prints the line', p.returncode == 0 and sha('b')[:7] in p.stdout, (p.stdout, p.stderr))

for what, body, code in (('bad JSON', b'<html>', 200), ('an error answer', b'{"message":"Bad credentials"}', 401), ('a server error', b'oops', 500), ('missing fields', b'{"workflow_runs":[{"x":1}]}', 200)):
    state.update(body=body, code=code)
    p, lines = cli('schedule')
    check(f'{what}: HEAD, gate=run, exit 0', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))

s = HTTPServer(('127.0.0.1', 0), H); dead = s.server_port; s.server_close()   # a port nobody listens on
p, lines = cli('schedule', api=f'http://127.0.0.1:{dead}')
check('API unreachable: HEAD, gate=run, exit 0, and the line says why', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'] and 'running the gate' in p.stdout, (p.stdout, p.stderr, lines))
p, lines = cli('schedule', extra={'GITHUB_REPOSITORY': ''})
check('no repository named: HEAD, gate=run, exit 0', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))
state.update(body=b'x', code=200, hits=0)
p, lines = cli('schedule', extra={'GITHUB_SHA': ''})
check('no commit given: empty ref and gate=run, exit 0 (the workflow then uses its own commit)', p.returncode == 0 and lines == ['ref=', 'gate=run'], (p.stdout, p.stderr, lines))
srv.shutdown()

# ---- the workflow and the minify script, read as text (PyYAML isn't installed on the runners)
wf = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()


def block(text, start_pat, end_pat):
    m = re.search(start_pat, text, re.M)
    if not m:
        return ''
    e = re.search(end_pat, text[m.end():], re.M)
    return text[m.start(): m.end() + (e.start() if e else len(text))]


perm = block(wf, r'^permissions:', r'^\S')
check('daily.yml: permissions has actions: read, with a comment saying why', re.search(r'^\s+actions: read\s+#', perm, re.M) is not None, perm)
fresh = block(wf, r'^  fresh:', r'^  \S')
build = block(wf, r'^  build:', r'^  \S')
check('the fresh job exposes ref and gate from the pick step', 'ref: ${{ steps.pick.outputs.ref }}' in fresh and 'gate: ${{ steps.pick.outputs.gate }}' in fresh, fresh)
check('the pick step runs tools/gated_commit.py with the workflow token and can\'t fail the job',
      'tools/gated_commit.py' in fresh and 'GITHUB_TOKEN: ${{ github.token }}' in fresh and fresh.count('continue-on-error: true') >= 2, fresh)
check('the fresh job keeps its 100-minute rule', 'if [ "$age" -ge 100 ]' in fresh and 'go: ${{ steps.age.outputs.go }}' in fresh, fresh)
check('the build job waits for fresh and still needs go', re.search(r'needs: fresh\s+if: needs.fresh.outputs.go == \'true\'', build) is not None, build)
co = block(build, r'^      - id: code\n', r'^      - (?!id: code)')
check('the build job checks out the picked ref (an empty one falls back to the triggering commit)', 'actions/checkout@v5' in co and 'ref: ${{ needs.fresh.outputs.ref || github.sha }}' in co, co)
fb = block(build, r'^      - name: [^\n]*can\'t be fetched', r'^      - (?!name: [^\n]*can\'t be fetched)')
check('if that commit can\'t be fetched, the triggering commit is checked out instead', "steps.code.outcome == 'failure'" in fb and 'ref: ${{ github.sha }}' in fb, fb)
check('every needs.* reference points at a job that exists and is listed in needs',
      all(m in ('fresh', 'build') for m in re.findall(r'needs\.(\w+)\.outputs\.', wf)) and 'needs.fresh.outputs.ref' in build and 'needs.fresh.outputs.gate' in build, '')
gate = block(build, r'^      - name: The test gate before a code deploy', r'^      - (?!name: The test gate)')
ifline = next((l for l in gate.splitlines() if l.strip().startswith('if:')), '')
check('the gate step runs on a push, or when the pick says run (anything but skip), or when the pick\'s commit failed to fetch',
      "github.event_name == 'push'" in ifline and "needs.fresh.outputs.gate != 'skip'" in ifline and "steps.code.outcome == 'failure'" in ifline, ifline)
check('the gate step still runs tools/run_gate.py', 'python3 tools/run_gate.py' in gate, gate)
mini = block(build, r'^      - name: Minify the app\'s code', r'^      # |^      - (?!name: Minify)')
check('the minify step calls tools/minify_web.sh on web', 'bash tools/minify_web.sh web' in mini and 'esbuild' not in mini, mini)
pos = lambda s: build.find(s)
check('order: minify, then smoke test, then the gate, then the Pages upload',
      0 < pos("name: Minify the app's code") < pos('name: Smoke test the build') < pos('name: The test gate before a code deploy') < pos('uses: actions/upload-pages-artifact'), '')

sh_path = os.path.join(ROOT, 'tools', 'minify_web.sh')
sh = open(sh_path).read() if os.path.isfile(sh_path) else ''
check('minify_web.sh pins esbuild@0.25.0', sh.count('esbuild@0.25.0') == 2, sh[:300])
check('minify_web.sh minifies exactly the five files (and checks home.js and sw.js without minifying them)',
      'app.js" "$W/depth.js" "$W/relief.js" "$W/depthwork.js" "$W/native.js' in sh and 'app.css' in sh
      and re.search(r'home\.js', sh) and not re.search(r'esbuild[^\n]*home\.js', sh), sh)
p = subprocess.run(['bash', '-n', sh_path], capture_output=True, text=True)
check('bash -n tools/minify_web.sh passes', p.returncode == 0, p.stderr)

print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
