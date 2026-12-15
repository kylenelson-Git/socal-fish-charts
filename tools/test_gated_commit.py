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

# ---- choose(): the rule (a to e, in this order)
D = lambda h, day=13: f'2026-12-{day:02d}T{h:02d}:00:00Z'   # a time; RULE_SINCE is 2026-12-12 20:00
data = lambda c, h, conclusion='success', status='completed', event='schedule', **kw: run(c, conclusion, status, event, at=D(h), **kw)
B, C = sha('b'), sha('c')
P = lambda *a, **kw: gc.choose({'workflow_runs': list(a)}, HEAD, **kw)

# b. HEAD's own push run passed
r = P(run('a', at=D(12)), run('b', at=D(11)))
check('b: HEAD\'s push run passed: HEAD, skip', r[:2] == (HEAD, 'skip') and 'passed the gate' in r[2], r)
r = P(run('b', at=D(11)), run('a', at=D(10)), data('a', 9, 'failure'))
check('b: it does not matter that other commits or data runs are newer', r[:2] == (HEAD, 'skip'), r)

# c. HEAD's push run failed (or ended badly): the newest push run of ANOTHER commit that passed
for bad_end in ('failure', 'timed_out', 'startup_failure', 'action_required'):
    r = P(run('a', bad_end, at=D(12)), run('b', at=D(11)))
    check(f'c: HEAD\'s push run ended {bad_end}: the older passed commit, skip, reason names both',
          r[:2] == (B, 'skip') and B[:7] in r[2] and HEAD[:7] in r[2] and r[2].startswith('Using '), r)
check('c: the reason says failed', 'failed' in P(run('a', 'failure', at=D(12)), run('b', at=D(11)))[2], '')
r = P(run('a', 'failure', at=D(12)), run('b', 'failure', at=D(11)), run('c', 'cancelled', at=D(10)))
check('c: none passed: HEAD, run', r[:2] == (HEAD, 'run') and HEAD[:7] in r[2], r)
r = P(run('a', 'failure', at=D(12)), data('a', 13), run('b', at=D(11)))
check('c wins over e: a later successful data run on HEAD does not clear a failed push run', r[:2] == (B, 'skip'), r)
r = P(run('b', at=D(10)), run('c', at=D(12)), run('a', 'failure', at=D(14)))
check('c: the newest passed push run of another commit is picked by created_at, not list position', r[:2] == (C, 'skip'), r)
r = P(run('a', 'failure', at=D(14)), run('a', 'success', at=D(10)), run('b', at=D(9)))
check('c: only the newest push run of HEAD counts, and HEAD itself is never "another commit"', r[:2] == (B, 'skip'), r)

# d. HEAD's push run isn't finished: its own run will deploy it right after this one
for st in ('queued', 'in_progress', 'waiting', 'pending', 'requested'):
    r = P(run('a', None, st, at=D(12)), run('b', at=D(11)))
    check(f'd: HEAD\'s push run is {st}: the older passed commit, skip', r[:2] == (B, 'skip') and 'still running' in r[2], r)
r = P(run('a', None, 'in_progress', at=D(12)), run('b', 'failure', at=D(11)))
check('d: and none passed: HEAD, run', r[:2] == (HEAD, 'run'), r)
r = P(run('a', None, 'in_progress', at=D(12)), data('a', 13))
check('d: a data run on HEAD is no evidence while HEAD\'s push run is running', r[:2] == (HEAD, 'run'), r)

# e. HEAD's push run was cancelled (or skipped, neutral, stale), or there is none: has a data run already gated HEAD?
for end in ('cancelled', 'skipped', 'neutral', 'stale'):
    r = P(run('a', end, at=D(12)), run('b', at=D(11)))
    check(f'e: push run {end}, no data run yet: HEAD, run (not the older commit)', r[:2] == (HEAD, 'run') and HEAD[:7] in r[2], r)
r = P(run('a', 'cancelled', at=D(12)), run('b', at=D(11)))
check('e: the reason says why', 'cancelled' in r[2] and 'gate itself' in r[2], r)
for ev in ('schedule', 'workflow_dispatch', 'workflow_run'):
    r = P(data('a', 14, event=ev), run('a', 'cancelled', at=D(12)), run('b', at=D(11)))
    check(f'e: push run cancelled, a later successful {ev} run on HEAD: HEAD, skip', r[:2] == (HEAD, 'skip') and 'earlier data run' in r[2], r)
r = P(data('a', 10), run('a', 'cancelled', at=D(12)), run('b', at=D(9)))
check('e: an EARLIER successful data run (created before the push run) is no evidence: HEAD, run', r[:2] == (HEAD, 'run'), r)
for st, co in (('completed', 'failure'), ('completed', 'cancelled'), ('in_progress', None), ('completed', 'skipped')):
    r = P(data('a', 14, co, st), run('a', 'cancelled', at=D(12)))
    check(f'e: a later data run on HEAD that is {st}/{co} is no evidence: HEAD, run', r[:2] == (HEAD, 'run'), r)
r = P(data('b', 14), run('a', 'cancelled', at=D(12)))
check('e: a successful data run on ANOTHER commit is no evidence', r[:2] == (HEAD, 'run'), r)
r = P(data('a', 14, branch='feature'), run('a', 'cancelled', at=D(12)))
check('e: a data run on another branch is no evidence', r[:2] == (HEAD, 'run'), r)
r = P(data('a', 14, event='pull_request'), run('a', 'cancelled', at=D(12)))
check('e: a run of an unexpected event kind is still a data run (not a push): evidence by the same test', r[:2] == (HEAD, 'skip'), r)
r = P(run('a', 'cancelled', at='2026-12-12T18:00:00Z'), run('a', 'success', event='schedule', at='2026-12-12T19:30:00Z'))
check('e: evidence older than RULE_SINCE is ignored (data runs then never ran the gate)', r[:2] == (HEAD, 'run'), r)
r = P(run('a', 'success', event='schedule', at=gc.RULE_SINCE), run('a', 'cancelled', at='2026-12-12T19:00:00Z'))
check('e: evidence created exactly at RULE_SINCE counts', r[:2] == (HEAD, 'skip'), r)
r = P(run('b', at=D(11)))
check('e: no push run for HEAD at all, no data run: HEAD, run', r[:2] == (HEAD, 'run') and 'no push' in r[2], r)
r = P(data('a', 14), run('b', at=D(11)))
check('e: no push run for HEAD, a successful data run on it: HEAD, skip (any data run counts when there is no push run)', r[:2] == (HEAD, 'skip'), r)
r = P(run('a', 'success', event='schedule', at='2026-12-12T05:00:00Z'), run('b', at=D(11)))
check('e: ... but not one older than RULE_SINCE', r[:2] == (HEAD, 'run'), r)
r = P(data('a', 14, id=1), data('a', 15, id=2), run('a', 'cancelled', at=D(12)), gate_passed=lambda x: x['id'] == 1)
check('e: with a check that the gate step ran, one run that did is enough', r[:2] == (HEAD, 'skip'), r)
r = P(data('a', 14, id=1), run('a', 'cancelled', at=D(12)), gate_passed=lambda x: False)
check('e: a successful run whose gate step did not run (the hourly skip) is no evidence', r[:2] == (HEAD, 'run'), r)
def boom(x): raise RuntimeError('x')
r = P(data('a', 14, id=1), run('a', 'cancelled', at=D(12)), gate_passed=boom)
check('e: a check that crashes is no evidence', r[:2] == (HEAD, 'run'), r)

# unknown or malformed: HEAD, run
for what, rr in (('an unknown conclusion string', run('a', 'weird', at=D(12))), ('an unknown status string', run('a', None, 'weird', at=D(12))),
                 ('a conclusion that is not text', run('a', ['success'], at=D(12))), ('a status that is not text', run('a', 'success', 5, at=D(12))),
                 ('a missing created_at', run('a', created_at=None)), ('an unreadable created_at', run('a', created_at='yesterday')),
                 ('a completed run with no conclusion', run('a', None, at=D(12)))):
    r = P(rr, run('b', at=D(11)), data('a', 14))
    check(f'{what} on HEAD\'s push run: HEAD, run', r[:2] == (HEAD, 'run') and len(r[2]) > 10, r)
r = P(run('a', 'failure', at=D(12)), run('b', 'weird', at=D(11)), run('c', at=D(10)))
check('an unknown conclusion on another commit is not a pass', r[:2] == (C, 'skip'), r)
r = P(run('a', 'failure', at=D(12)), run('b', head_sha='abc123', at=D(11)), run('c', head_sha=B.upper() + 'ZZ', at=D(10)), run('d', at=D(9)))
check('a run whose sha is not 40 hex characters is ignored', r[:2] == (sha('d'), 'skip'), r)
r = P(run('a', 'failure', at=D(12)), run('b', branch='feature', at=D(11)), run('c', event='schedule', at=D(10)), run('d', at=D(9)))
check('another commit counts only if its push run was on main and was a push', r[:2] == (sha('d'), 'skip'), r)

r = gc.choose({'workflow_runs': []}, HEAD)
check('empty list: HEAD, gate runs', r[:2] == (HEAD, 'run'), r)
bad = [None, [], 'text', 5, {}, {'workflow_runs': None}, {'workflow_runs': 'x'}, {'workflow_runs': {'a': 1}}, {'workflow_runs': [None]},
       {'workflow_runs': ['x']}, {'workflow_runs': [{}]}, {'message': 'Not Found'}, {'workflow_runs': [{'head_sha': sha('b')}]}]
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
state = {'body': b'{}', 'code': 200, 'hits': 0, 'path': '', 'auth': '', 'jobs': {}}


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        m = re.match(r'^/repos/me/repo/actions/runs/(\d+)/jobs', self.path)
        if m:   # one run's jobs and steps
            code, body = state['jobs'].get(m.group(1), (404, b'{}'))
            state['jobs_asked'] = state.get('jobs_asked', []) + [m.group(1)]
            self.send_response(code); self.end_headers(); self.wfile.write(body); return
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

state.update(body=json.dumps({'workflow_runs': [run('a', 'failure', at=D(12)), run('b', at=D(11))]}).encode(), code=200)
for ev in ('schedule', 'workflow_dispatch', 'workflow_run'):
    p, lines = cli(ev, extra={'GITHUB_TOKEN': 'tok'})
    check(f'{ev}: the newest passed commit and gate=skip written to $GITHUB_OUTPUT', p.returncode == 0 and lines == [f'ref={sha("b")}', 'gate=skip'], (p.stdout, p.stderr, lines))
check('the request asks for all of this workflow\'s runs on main, 100 at a time, with the token',
      '/repos/me/repo/actions/workflows/daily.yml/runs' in state['path'] and 'branch=main' in state['path'] and 'event=' not in state['path']
      and 'per_page=100' in state['path'] and state['auth'] == 'Bearer tok', state)
check('the log line is one plain line naming both commits', len([l for l in p.stdout.splitlines() if l.strip()]) == 1 and sha('b')[:7] in p.stdout and HEAD[:7] in p.stdout, p.stdout)

summ = os.path.join(os.path.dirname(out_file), 'summary.md')
open(summ, 'w').write('earlier line\n')
p, lines = cli('schedule', extra={'GITHUB_STEP_SUMMARY': summ})
check('the reason line is appended to $GITHUB_STEP_SUMMARY, after what was there',
      open(summ).read().splitlines() == ['earlier line', p.stdout.strip()] and sha('b')[:7] in open(summ).read(), (open(summ).read(), p.stdout))
open(summ, 'w').close()
p, lines = cli('push', extra={'GITHUB_STEP_SUMMARY': summ})
check('a push run writes its line to the summary too', open(summ).read().strip() == p.stdout.strip() != '', open(summ).read())
p, lines = cli('schedule', extra={'GITHUB_STEP_SUMMARY': os.path.join(os.path.dirname(out_file), 'no-such-dir', 'x')})
check('an unwritable summary file does not stop the pick', p.returncode == 0 and lines == [f'ref={sha("b")}', 'gate=skip'], (p.stdout, p.stderr, lines))
p, lines = cli('schedule', output=False)
check('no $GITHUB_OUTPUT: still exits 0 and prints the line', p.returncode == 0 and sha('b')[:7] in p.stdout, (p.stdout, p.stderr))

for what, body, code in (('bad JSON', b'<html>', 200), ('an error answer', b'{"message":"Bad credentials"}', 401), ('a server error', b'oops', 500), ('missing fields', b'{"workflow_runs":[{"x":1}]}', 200)):
    state.update(body=body, code=code)
    p, lines = cli('schedule')
    check(f'{what}: HEAD, gate=run, exit 0', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))

# a data run counts as evidence only if its build job's gate step really passed (an hourly run that skipped the build also ends "success")
jobs = lambda conclusion: json.dumps({'jobs': [{'name': 'fresh', 'steps': []}, {'name': 'build', 'steps': [
    {'name': 'Smoke test the build', 'conclusion': 'success'}, {'name': 'The test gate before a code deploy', 'conclusion': conclusion}]}]}).encode()
state.update(body=json.dumps({'workflow_runs': [data('a', 14, id=81), data('a', 13, id=80), run('a', 'cancelled', at=D(12)), run('b', at=D(11))]}).encode(), code=200)
state['jobs'] = {'81': (200, jobs('skipped')), '80': (200, jobs('success'))}
p, lines = cli('schedule')
check('cancelled push run + a data run whose gate step passed: HEAD, skip', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=skip'] and 'earlier data run' in p.stdout, (p.stdout, p.stderr, lines))
state['jobs'] = {'81': (200, jobs('skipped')), '80': (200, jobs('skipped'))}
p, lines = cli('schedule')
check('cancelled push run + data runs that ended "success" without running the gate: HEAD, run', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))
parts = lambda *cs: json.dumps({'jobs': [{'name': 'fresh', 'steps': []}, {'name': 'build', 'steps': [{'name': 'Smoke test the build', 'conclusion': 'success'}]}]
                                      + [{'name': f'gate (part {i + 1} of 4)', 'steps': [{'name': 'The test gate before a code deploy', 'conclusion': c}]} for i, c in enumerate(cs)]}).encode()
state['jobs'] = {'81': (200, jobs('skipped')), '80': (200, parts('success', 'success', 'success', 'success'))}
p, lines = cli('schedule')
check('since Dec 15 the gate is 4 jobs: all 4 parts passed counts as the gate passed', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=skip'], (p.stdout, p.stderr, lines))
state['jobs'] = {'81': (200, jobs('skipped')), '80': (200, parts('success', 'failure', 'success', 'success'))}
p, lines = cli('schedule')
check('... and one part that did not pass means the gate did not pass', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))
state['jobs'] = {'81': (500, b'oops'), '80': (200, b'<html>')}
p, lines = cli('schedule')
check('cancelled push run + the jobs unreadable: HEAD, run, exit 0', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))
state['jobs'] = {}; state['jobs_asked'] = []
state.update(body=json.dumps({'workflow_runs': [run('a', at=D(12))]}).encode())
p, lines = cli('schedule')
check('no jobs are asked about unless the evidence rule needs them', lines == [f'ref={HEAD}', 'gate=skip'] and not state['jobs_asked'], state)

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
check('the fresh job exposes ref and gate from its code step, which reads the pick', 'ref: ${{ steps.code.outputs.ref }}' in fresh and 'gate: ${{ steps.code.outputs.gate }}' in fresh
      and 'PICKED: ${{ steps.pick.outputs.ref }}' in fresh and 'PICK_GATE: ${{ steps.pick.outputs.gate }}' in fresh, fresh)
fco = block(fresh, r'^      - id: code\n', r'^      - |\Z')
check('the code step: the picked commit (none: the triggering one); one that can\'t be fetched gives way to the triggering one, with the gate',
      'ref="${PICKED:-$GITHUB_SHA}"' in fco and '! timeout 60 git fetch' in fco and 'ref="$GITHUB_SHA"; fetched=0' in fco and "if: steps.age.outputs.go == 'true'" in fco, fco)
check('the code step: the gate runs on a push, when the pick says anything but skip, or when the pick couldn\'t be fetched',
      '[ "$GITHUB_EVENT_NAME" = push ] || [ "$PICK_GATE" != skip ] || [ "$fetched" = 0 ]; then gate=run; else gate=skip; fi' in fco, fco)
check('the fresh job fetches only the one script, not all of tools/',
      'sparse-checkout: tools/gated_commit.py' in fresh and 'sparse-checkout-cone-mode: false' in fresh, fresh)
check('the pick step runs tools/gated_commit.py with the workflow token and can\'t fail the job',
      'tools/gated_commit.py' in fresh and 'GITHUB_TOKEN: ${{ github.token }}' in fresh and fresh.count('continue-on-error: true') >= 2, fresh)
check('the fresh job keeps its age rule (45 minutes since Dec 12, 2026, set once as MAX_AGE_MIN; tools/test_safety_net.py checks the number)',
      'if [ "$age" -ge "$MAX_AGE_MIN" ]' in fresh and 'MAX_AGE_MIN: "45"' in fresh and 'go: ${{ steps.age.outputs.go }}' in fresh, fresh)
check('the build job waits for fresh and still needs go', re.search(r'needs: fresh\s+if: needs.fresh.outputs.go == \'true\'', build) is not None, build)
co = block(build, r'^      - id: code\n', r'^      - (?!id: code)')
check('the build job checks out the picked ref (an empty one falls back to the triggering commit)', 'actions/checkout@v5' in co and 'ref: ${{ needs.fresh.outputs.ref || github.sha }}' in co, co)
fb = block(build, r'^      - name: [^\n]*can\'t be fetched', r'^      - (?!name: [^\n]*can\'t be fetched)')
check('if that commit can\'t be fetched, the triggering commit is checked out instead', "steps.code.outcome == 'failure'" in fb and 'ref: ${{ github.sha }}' in fb, fb)
gjob = block(wf, r'^  gate:', r'^  # |^  \S')
deploy = block(wf, r'^  deploy:', r'^  \S|\Z')
check('every needs.* reference points at a job that exists and is listed in needs',
      all(m in ('fresh', 'build', 'gate') for m in re.findall(r'needs\.(\w+)\.(?:outputs|result)', wf)) and 'needs.fresh.outputs.ref' in build and 'needs.fresh.outputs.gate' in build
      and 'needs: fresh' in gjob and 'needs: [build, gate]' in deploy, '')
check('the build job no longer runs the gate itself', 'The test gate before a code deploy' not in build and 'run_gate.py' not in build.replace('python3 tools/run_gate.py --minified', ''), '')
check('the build job hands on the commit it built and the gate rule as it saw it (the old gate step\'s if:)',
      'sha: ${{ steps.built.outputs.sha }}' in build and 'echo "sha=$(git rev-parse HEAD)"' in build
      and "gate: ${{ (github.event_name == 'push' || needs.fresh.outputs.gate != 'skip' || steps.code.outcome == 'failure') && 'run' || 'skip' }}" in build, build[:1500])
gifl = next((l.strip() for l in gjob.splitlines() if l.strip().startswith('if:')), '')
check('the gate job waits only for fresh (so it runs beside the build) and runs when fresh says the gate is needed',
      gifl == "if: needs.fresh.outputs.go == 'true' && needs.fresh.outputs.gate != 'skip'", gifl)
check('the gate job: 4 parts side by side, none cancelling the others, 25 minutes each',
      re.search(r'strategy:\n\s+fail-fast: false[^\n]*\n\s+matrix:\n\s+shard: \[1, 2, 3, 4\]', gjob) and re.search(r'timeout-minutes: 25\b', gjob), gjob[:900])
check('the gate job checks out the commit fresh settled on, the build\'s, and hands on the commit it tested',
      'ref: ${{ needs.fresh.outputs.ref || github.sha }}' in gjob and 'sha: ${{ steps.tested.outputs.sha }}' in gjob and 'ref: ${{ needs.fresh.outputs.ref || github.sha }}' in co, gjob[:900])
gate = block(gjob, r'^      - name: The test gate before a code deploy', r'^      - (?!name: The test gate)|\Z')
check('the gate step runs its part of tools/run_gate.py, with the tools it always had', 'python3 tools/run_gate.py --shard ${{ matrix.shard }}/4' in gate
      and 'faketime iproute2 iptables' in gate and 'pillow==11.3.0 cryptography==50.0.1 h5py==3.16.0' in gate and 'playwright==1.63.0' in gate, gate)
check('the gate job uses the build\'s Python and pins', 'python-version: "3.13"' in gjob and 'numpy==2.5.3 scipy==1.18.1 pandas==3.0.5 matplotlib==3.11.2' in gjob, gjob)
dif = deploy[deploy.index('if:'):deploy.index('runs-on:')]
check('deploy: only when the build succeeded with Pages on, and the gate passed on the very commit built, or was skipped when the build says it wasn\'t needed',
      ' '.join(dif.split()) == "if: >- !cancelled() && needs.build.result == 'success' && needs.build.outputs.pages == 'true' && "
      "((needs.gate.result == 'success' && needs.gate.outputs.sha == needs.build.outputs.sha && needs.build.outputs.minified == 'true') || "
      "(needs.gate.result == 'skipped' && needs.build.outputs.gate == 'skip'))", dif)
stamp = block(build, r'^      - id: stamp\n', r'^      - (?!id: stamp)')
check('the build stamps when it was made (output built, epoch seconds), just before the upload',
      'built: ${{ steps.stamp.outputs.built }}' in build and 'echo "built=$(date +%s)" >> "$GITHUB_OUTPUT"' in stamp
      and 0 < build.find('id: stamp') < build.find('uses: actions/upload-pages-artifact'), stamp)
age = deploy[deploy.find('name: The build is under 60 minutes old'):deploy.find('id: deployment')]
check('deploy refuses a build over 60 minutes old (a re-run of failed jobs reuses the first attempt\'s build) before it publishes, with a clear line',
      age and 'BUILT: ${{ needs.build.outputs.built }}' in age and '-gt 3600' in age and '::error::' in age and 'exit 1' in age
      and "''|*[!0-9]*) BUILT=0" in age and deploy.find('name: The build is under 60 minutes old') < deploy.find('id: deployment'), age)
check('the code step can\'t hang or fail fresh: the fetch has 60 seconds, and the step continues on error',
      'timeout 60 git fetch' in fco and 'continue-on-error: true' in fco, fco)
# the number of parts: the matrix list and the /N given to run_gate.py --shard must agree, in tests.yml and in daily.yml's gate job
tests_yml = open(os.path.join(ROOT, '.github', 'workflows', 'tests.yml')).read()
for what, text in (('tests.yml', tests_yml), ('daily.yml gate job', gjob)):
    mat = re.findall(r'^\s+shard: \[([\d, ]+)\]', text, re.M)
    ns = re.findall(r'--shard \$\{\{ matrix\.shard \}\}/(\d+)', text)
    want = list(range(1, int(ns[0]) + 1)) if len(ns) == 1 else None
    check(f'{what}: the matrix lists parts 1 to N, N as given to run_gate.py --shard I/N',
          len(mat) == 1 and want and [int(x) for x in mat[0].split(',')] == want, (mat, ns))
mini = block(build, r'^      - name: Minify the app\'s code', r'^      # |^      - (?!name: Minify)')
gmini = block(gjob, r'^      - name: Minify the app\'s code', r'^      # |^      - (?!name: Minify)')
pos = lambda s: build.find(s)
check('order: minify, then smoke test, then the Pages upload',
      0 < pos("name: Minify the app's code") < pos('name: Smoke test the build') < pos('uses: actions/upload-pages-artifact'), '')

sh_path = os.path.join(ROOT, 'tools', 'minify_web.sh')
sh = open(sh_path).read() if os.path.isfile(sh_path) else ''
p = subprocess.run(['bash', '-n', sh_path], capture_output=True, text=True)
check('bash -n tools/minify_web.sh passes', p.returncode == 0, p.stderr)

# daily.yml's inline minify step and tools/minify_web.sh (used by run_gate.py --minified) must not drift apart
SEVEN = {'app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js', 'sw.js', 'home.js', 'pages.js', 'friends.js', 'logpage.js', 'boot.js'}   # v0.31.0: pages.js, checked like home.js (not minified); v0.32: friends.js too (the name stays); v0.34.0: boot.js
FIVE = ['app.js', 'depth.js', 'relief.js', 'depthwork.js', 'native.js']


def esbuild_lines(text):
    out = []
    for l in text.splitlines():
        if 'npx --yes esbuild@' in l:
            seg = l[l.index('npx --yes'):]
            out.append((re.findall(r'esbuild@[\d.]+', seg), sorted(re.findall(r'[\w]+\.(?:js|css)\b', re.sub(r'--out\w+=\S+', '', seg))),
                        sorted(re.findall(r'(?<=\s)--[a-z-]+(?:=warning)?(?=\s|;|$)', seg))))
    return out


def check_list(text):
    l = next((l for l in text.splitlines() if re.search(r'for f in .*node --check', l)), '')
    return set(re.findall(r'[\w]+\.js\b', l.split('; do')[0]))


ey, es = esbuild_lines(mini), esbuild_lines(sh)
check('minify: the same two esbuild commands in daily.yml and minify_web.sh (version pin, flags, files)', len(ey) == 2 and ey == es and ey[0][0] == ['esbuild@0.25.0'], (ey, es))
check('minify: the JS command takes exactly the five files, the other takes app.css',
      ey and ey[0][1] == sorted(FIVE) and ey[1][1] == ['app.css'] and '--minify-whitespace' in ' '.join(ey[0][2]) and '--minify-syntax' in ' '.join(ey[0][2]), ey)
check('minify: both check the same files with node --check (pages.js, friends.js, logpage.js, boot.js too)', check_list(mini) == SEVEN == check_list(sh), (check_list(mini), check_list(sh)))
check('minify: neither minifies home.js, friends.js or sw.js', not any({'home.js', 'friends.js', 'sw.js'} & set(e[1]) for e in ey + es), (ey, es))
for what, text in (('daily.yml', mini), ('minify_web.sh', sh)):
    check(f'minify: {what} copies back only after every output parses and is not empty',
          'node --check "$f"' in text and '-s ' in text and 'app.css' in text and 'code goes out as written' in text, text[-600:])

check('the gate job minifies with the build\'s commands (same esbuild lines, same files checked), before its gate step',
      gmini and esbuild_lines(gmini) == esbuild_lines(mini) and check_list(gmini) == check_list(mini)
      and 0 < gjob.find("name: Minify the app's code") < gjob.find('name: The test gate before a code deploy'), (gmini, mini))
check('the gate job: a minify that fails stops the gate (it must test the code that goes live), never "goes out as written"',
      'code goes out as written' not in gmini and re.search(r'else echo "::error::[^\n]*"; exit 1; fi', gmini), gmini[-500:])
check('the build says whether it minified (output minified, true or false from its minify step)',
      'minified: ${{ steps.minify.outputs.minified }}' in build and 'id: minify' in mini
      and 'echo "minified=true" >> "$GITHUB_OUTPUT"' in mini and 'echo "minified=false" >> "$GITHUB_OUTPUT"' in mini, mini[-600:])
check('the minify step is inline (the deploy does not depend on a helper file), skips a file an older commit lacks, and checks home.js and friends.js',
      'esbuild@0.25.0' in mini and 'tools/minify_web.sh' not in mini and '[ -f "$f" ] || continue' in mini and 'web/home.js' in mini and 'web/friends.js' in mini, mini)
print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
