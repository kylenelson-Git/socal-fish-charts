"""Data runs deploy only a commit whose push run passed the gate (tools/gated_commit.py), and the workflow wires it in.
Plain Python: no browser, no network (a local server stands in for GitHub).   python3 tools/test_gated_commit.py"""
import json, os, re, shutil, subprocess, sys, tempfile, textwrap, threading, time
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
check('e: a check that gets no answer is no evidence, and the line says so', r[:2] == (HEAD, 'run') and 'didn\'t answer' in r[2], r)

# c and d: an older commit also counts when its own push run was cancelled and a later data run passed the gate on it. Dec 24: v174 went live that way,
# the next push failed, and the hourly runs put v173 back.
yes = lambda x: True
E_ = sha('d')
for end in ('failure', None):
    top = run('a', end, 'completed' if end else 'in_progress', at=D(18))
    r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=yes)
    check(f'c/d ({end or "still running"}): an older commit whose push run was cancelled and a data run passed the gate on it wins over an older push', r[:2] == (B, 'skip') and 'data run' in r[2] and B[:7] in r[2] and HEAD[:7] in r[2], r)
top = run('a', 'failure', at=D(18))
r = P(top, data('b', 15), run('c', at=D(11)), gate_passed=yes)
check('c: ... but not a commit with no push run on record (it is not clear when it reached main)', r[:2] == (C, 'skip'), r)
r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), gate_passed=yes)
check('c: ... and when no push run ever passed', r[:2] == (B, 'skip'), r)
r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), run('c', at=D(11)))
check('c: ... but never without a check that the gate step ran', r[:2] == (C, 'skip'), r)
r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=lambda x: False)
check('c: ... nor when that check says it did not run', r[:2] == (C, 'skip'), r)
def crash(x): raise RuntimeError('x')
r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=crash)
check('c: ... nor when that check gets no answer, and then the line says that a newer commit may have passed', r[:2] == (C, 'skip') and B[:7] in r[2] and 'didn\'t answer' in r[2], r)
r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=lambda x: False)
check('c: ... which it does not say when the answer was a plain no', 'didn\'t answer' not in r[2] and B[:7] not in r[2], r)
r = P(top, data('b', 15), run('b', 'cancelled', at=D(12)), gate_passed=crash)
check('c: ... and when nothing else passed it says so too', r[:2] == (HEAD, 'run') and 'didn\'t answer' in r[2], r)
for end, st in (('failure', 'completed'), ('timed_out', 'completed'), (None, 'in_progress'), ('weird', 'completed')):
    r = P(top, data('b', 15), run('b', end, st, at=D(12)), run('c', at=D(11)), gate_passed=yes)
    check(f'c: a data run does not clear an older commit whose own push run is {st}/{end}', r[:2] == (C, 'skip'), r)
r = P(top, run('b', 'failure', at=D(14)), data('b', 13), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=yes)
check('c: only the newest push run of an older commit counts', r[:2] == (C, 'skip'), r)
r = P(top, run('b', 'cancelled', at=D(14)), data('b', 13), run('c', at=D(11)), gate_passed=yes)
check('c: a data run from before that commit\'s push run is no evidence', r[:2] == (C, 'skip'), r)
r = P(top, run('b', 'cancelled', at='2026-12-12T09:00:00Z'), run('b', event='schedule', at='2026-12-12T19:59:59Z'), run('c', at='2026-12-12T08:00:00Z'), gate_passed=yes)
check('c: nor is one from before RULE_SINCE', r[:2] == (C, 'skip'), r)
for co, st in (('failure', 'completed'), ('cancelled', 'completed'), (None, 'in_progress')):
    r = P(top, data('b', 15, co, st), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=yes)
    check(f'c: nor is a data run that is {st}/{co}', r[:2] == (C, 'skip'), r)
r = P(top, data('b', 15, branch='x'), run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=yes)
check('c: nor is one on another branch', r[:2] == (C, 'skip'), r)
r = P(top, run('c', at=D(16)), data('b', 15), run('b', 'cancelled', at=D(12)), gate_passed=yes)
check('c: a push that passed later than that data run is newer, so it wins', r[:2] == (C, 'skip') and 'push deploy passed' in r[2], r)
r = P(top, data('d', 17), run('d', 'cancelled', at=D(16)), data('b', 15), run('b', 'cancelled', at=D(12)), gate_passed=lambda x: x['head_sha'] == B)
check('c: a newer cancelled commit nobody tested is passed over for the next one that was', r[:2] == (B, 'skip'), r)
r = P(top, data('d', 17), run('d', 'cancelled', at=D(16)), data('b', 15), run('b', 'cancelled', at=D(12)), gate_passed=yes)
check('c: of two commits proven by data runs, the newer', r[:2] == (E_, 'skip'), r)
r = P(top, data('a', 19), run('c', at=D(11)), gate_passed=yes)
check('c still wins over e with the gate check given: a data run on HEAD does not clear its failed push run', r[:2] == (C, 'skip'), r)
asked = []
r = P(top, data('c', 17), data('c', 16), run('c', at=D(15)), data('b', 14), run('b', 'cancelled', at=D(12)), gate_passed=lambda x: asked.append(x) or True)
check('c: nothing is asked about a commit whose push passed, or about anything older', r[:2] == (C, 'skip') and not asked, (r, asked))
many = [data('b', 13, created_at=f'2026-12-14T{h:02d}:{m:02d}:00Z', n=h * 60 + m) for h in range(23, -1, -1) for m in (30, 0)]
# the gate takes 40 minutes or more and a data run without it a few, so the longest runs are asked about first (a commit can be the newest for 200 runs)
def lasting(x, minutes):
    return dict(x, updated_at=(gc._when(x['created_at']) + gc.dt.timedelta(minutes=minutes)).isoformat())
for gate_n in (0, 1050, 1410):
    asked = []
    r = P(run('a', 'failure', at=D(1, 15)), *[lasting(x, 45 if x['n'] == gate_n else 4) for x in many], run('b', 'cancelled', at=D(12)), run('c', at=D(11)),
          gate_passed=lambda x: asked.append(x['n']) or x['n'] == gate_n)
    check(f'c: the gate ran in the data run of minute {gate_n}: found with the first question', r[:2] == (B, 'skip') and asked == [gate_n], (r, asked))
    asked = []
    r = P(*[lasting(dict(x, head_sha=HEAD), 45 if x['n'] == gate_n else 4) for x in many], run('a', 'cancelled', at=D(12)), gate_passed=lambda x: asked.append(x['n']) or x['n'] == gate_n)
    check(f'e: ... the same for HEAD ({gate_n})', r[:2] == (HEAD, 'skip') and asked == [gate_n], (r, asked))
for odd in (None, 5, 'soon'):
    r = P(run('a', 'failure', at=D(1, 15)), *[dict(x, updated_at=odd) for x in many], run('b', 'cancelled', at=D(12), updated_at=odd), run('c', at=D(11)), gate_passed=lambda x: x['n'] == 1050)
    check(f'c: an end time of {odd!r} only changes the order', r[:2] == (B, 'skip'), r)
# the fresh review's cases
r = P(data('a', 19), top, run('b', 'cancelled', at=D(12)), run('c', at=D(11)), gate_passed=yes)
check('c: a data run that passed on HEAD proves nothing about an older cancelled commit nobody tested', r[:2] == (C, 'skip'), r)
r = P(top, data('b', 17), run('c', at=D(15)), run('b', at=D(14)), gate_passed=yes)
check('c: a late data run on an older commit does not make that commit the newest', r[:2] == (C, 'skip'), r)
r = P(top, data('b', 17), run('c', at=D(15)), run('b', 'cancelled', at=D(14)), gate_passed=yes)
check('c: ... the same when its push run was cancelled', r[:2] == (C, 'skip'), r)

# the newest 100 runs are about a day: when an older commit's runs are not among them, GitHub is asked for main's pushes and that commit's runs
wants = []
def more_of(pushes=(), **runs_of):
    def more(s):
        wants.append(s and s[0]); return list(pushes) if s is None else runs_of.get(s[0], [])
    return more
old_b, old_c, proof_b = run('b', 'cancelled', at=D(12), updated_at=D(13)), run('c', at=D(11)), data('b', 14, id=7, updated_at=D(15))
r = P(top, data('a', 19), gate_passed=yes, more=more_of([top, old_b, old_c], b=[proof_b, old_b]))
check('c: a proven commit that is no longer in the first list is still found', r[:2] == (B, 'skip') and wants == [None, 'b'], (r, wants))
r = P(top, data('a', 19), gate_passed=yes, more=more_of([top, old_c]))
check('c: ... and so is a commit whose push run passed', r[:2] == (C, 'skip'), r)
r = P(top, old_b, gate_passed=yes, more=more_of([top, old_b, old_c], b=[proof_b, old_b]))
check('c: ... and a data run that proves a commit, when only its push run is in the first list', r[:2] == (B, 'skip'), r)
r = P(top, old_b, gate_passed=yes, more=more_of([top, old_b, old_c], b=[dict(proof_b, head_sha=C)]))
check('c: an answer about another commit is no evidence for this one', r[:2] == (C, 'skip'), r)
r = P(top, gate_passed=yes, more=more_of([data('b', 17), dict(old_c, head_branch='x')]))
check('c: only push runs on main count in the longer list', r[:2] == (HEAD, 'run'), r)
wants.clear(); r = P(top, old_c, data('c', 12), gate_passed=yes, more=more_of([]))
check('c: nothing more is asked when the first list has the answer', r[:2] == (C, 'skip') and not wants, (r, wants))
hp = lambda end, st='completed': run('a', end, st, at=D(12))
late = [data('a', 14, id=1), data('a', 15, id=2)]
r = P(*late, gate_passed=lambda x: False, more=more_of([hp('failure'), old_b, old_c], b=[proof_b]))
check('c: HEAD\'s failed push run is found when it is no longer in the first list: the older commit that passed (here without proof for b)', r[:2] == (C, 'skip') and 'failed' in r[2], r)
r = P(*late, gate_passed=yes, more=more_of([hp('failure'), old_b, old_c], b=[proof_b]))
check('c: ... and no data run on HEAD clears it', r[:2] == (B, 'skip'), r)
wants.clear(); r = P(*late, gate_passed=lambda x: False, more=more_of([hp('success'), old_c]))
check('b: ... and so is a passed one: HEAD, no gate again', r[:2] == (HEAD, 'skip') and wants == [None], (r, wants))
wants.clear(); r = P(*late, gate_passed=yes, more=more_of([hp('cancelled'), old_c]))
check('e: ... and a cancelled one, with a data run that proves HEAD', r[:2] == (HEAD, 'skip') and wants == [None], (r, wants))
wants.clear(); r = P(run('a', 'failure', at=D(12)), gate_passed=yes, more=more_of([hp('failure')]))
check('c: the list of pushes is asked for once at most', wants.count(None) == 1, wants)
for what, m in (('crashes', crash), ('says nothing', lambda s: None), ('is odd', lambda s: [5, None, {}, {'head_sha': B}]), ('is no list', lambda s: 5)):
    r = P(top, gate_passed=yes, more=m)
    check(f'c: a longer list that {what}: HEAD, run', r[:2] == (HEAD, 'run'), r)
    r = P(top, old_b, proof_b, old_c, gate_passed=yes, more=m)
    check(f'c: ... and with the proof in the first list that is still used ({what})', r[:2] == (B, 'skip'), r)
r = P(top, gate_passed=yes, more=crash)
check('c: ... and the line says the older push deploys could not be read', 'didn\'t answer about older push deploys' in r[2], r)
r = P(data('a', 14, 'failure'), gate_passed=yes, more=crash)
check('e: ... the same when HEAD\'s push run could not be looked up', r[:2] == (HEAD, 'run') and 'didn\'t answer about older push deploys' in r[2], r)
r = P(top, old_b, proof_b, gate_passed=yes, more=crash)
check('c: ... but not once the commit it is about was proven anyway', r[:2] == (B, 'skip') and 'didn\'t answer' not in r[2], r)
wants.clear()
for rr in (run('a', at=D(18)), run('a', 'cancelled', at=D(18))):
    P(rr, gate_passed=yes, more=more_of([]))
check('b and e: nothing more is asked when HEAD\'s push run is in the first list', not wants, wants)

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
            time.sleep(state.get('hang', 0))
            if state.get('fail_first'):
                state['fail_first'] -= 1; self.send_response(502); self.end_headers(); return
            code, body = state['jobs'].get(m.group(1), (404, b'{}'))
            state['jobs_asked'] = state.get('jobs_asked', []) + [m.group(1)]
            self.send_response(code); self.end_headers(); self.wfile.write(body); return
        extra = next((v for k, v in state.get('more', {}).items() if k in self.path), False)
        if extra is None:
            self.send_response(502); self.end_headers(); return
        if extra is not False:
            self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({'workflow_runs': extra}).encode()); return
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
state['jobs'] = {'81': (500, b'oops'), '80': (200, b'<html>')}
p, lines = cli('schedule')
check('cancelled push run + the jobs unreadable: HEAD, run, exit 0', p.returncode == 0 and lines == [f'ref={HEAD}', 'gate=run'], (p.stdout, p.stderr, lines))
state.update(body=json.dumps({'workflow_runs': [run('a', 'failure', at=D(18)), data('b', 15, id=91), data('b', 14, id=90), run('b', 'cancelled', at=D(12)), run('c', at=D(11))]}).encode())
state['jobs'] = {'91': (200, jobs('skipped')), '90': (200, jobs('success'))}
p, lines = cli('schedule')
check('failed push run + an older commit a data run passed the gate on: that commit, skip', p.returncode == 0 and lines == [f'ref={B}', 'gate=skip'] and 'data run' in p.stdout, (p.stdout, p.stderr, lines))
state['jobs'] = {'91': (200, jobs('skipped')), '90': (200, jobs('skipped'))}
p, lines = cli('schedule')
check('... but not when its gate step was skipped: the older pushed commit', p.returncode == 0 and lines == [f'ref={C}', 'gate=skip'], (p.stdout, p.stderr, lines))
state['jobs'] = {'91': (500, b'oops'), '90': (200, b'<html>')}
p, lines = cli('schedule')
check('... nor when GitHub\'s answer about it stays unreadable, and the line says so', p.returncode == 0 and lines == [f'ref={C}', 'gate=skip'] and 'didn\'t answer' in p.stdout, (p.stdout, p.stderr, lines))
state['jobs'] = {'91': (200, jobs('skipped')), '90': (200, jobs('success'))}
for n in (1, 2):
    state['fail_first'] = n; p, lines = cli('schedule')
    check(f'{n} failed question(s) to GitHub are asked again, so they never put an older version live', p.returncode == 0 and lines == [f'ref={B}', 'gate=skip'], (p.stdout, p.stderr, lines))
state['fail_first'] = 0
# the longer lists on the command line, and a GitHub that never answers: the job has 3 minutes, and it must always get to an answer
state['jobs'] = {'90': (200, jobs('success'))}
state.update(body=json.dumps({'workflow_runs': [run('a', 'failure', at=D(18))]}).encode())
state['more'] = {'&event=push': [run('a', 'failure', at=D(18)), run('b', 'cancelled', at=D(12))], f'&head_sha={B}': [data('b', 14, id=90)]}
p, lines = cli('schedule')
check('older runs than the newest 100: GitHub is asked for main\'s pushes and that commit\'s runs', p.returncode == 0 and lines == [f'ref={B}', 'gate=skip'], (p.stdout, p.stderr, lines))
state['more'] = {'&event=push': [run('a', 'failure', at=D(18)), run('b', 'cancelled', at=D(12)), run('c', at=D(11))], f'&head_sha={B}': None}
p, lines = cli('schedule')
check('... and when that commit\'s runs can\'t be read, the line says so', lines == [f'ref={C}', 'gate=skip'] and f'didn\'t answer about {B[:7]}' in p.stdout, (p.stdout, p.stderr, lines))
state['more'] = {}
for kind, conc, want in (('c', 'failure', [f'ref={C}', 'gate=skip']), ('e', 'cancelled', [f'ref={HEAD}', 'gate=run'])):
    state.update(body=json.dumps({'workflow_runs': [run('a', conc, at=D(13))] + [data(x, 14 + i, id=700 + i) for x in 'ab' for i in range(6)]
                                  + [run('b', 'cancelled', at=D(12)), run('c', at=D(11))]}).encode(), hang=1.0)
    t0 = time.monotonic(); p, lines = cli('schedule', extra={'GATED_COMMIT_ASK_S': '2'}); took = time.monotonic() - t0
    check(f'{kind}: a GitHub that is slow with every answer about a run: an answer anyway, inside the time set for it', p.returncode == 0 and lines == want and took < 8, (took, p.stdout, p.stderr, lines))
state['hang'] = 0
wf = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read(); fresh = wf[wf.index('\n  fresh:'):wf.index('\n  build:')]; pick = fresh[fresh.index('- id: pick'):]
job_m, pick_m = int(re.search(r'\n    timeout-minutes: (\d+)', fresh).group(1)), re.search(r'\n        timeout-minutes: (\d+)', pick)
check('daily.yml: the pick has its own time limit, longer than its questions can take (43 s for the first list) and with 2 minutes over in the job, and goes on without it',
      pick_m and 43 + gc.ASK_S < int(pick_m.group(1)) * 60 <= job_m * 60 - 120 and 'continue-on-error: true' in pick, (job_m, pick))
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
check('the fresh job exposes ref and gate from the pick step', 'ref: ${{ steps.pick.outputs.ref }}' in fresh and 'gate: ${{ steps.pick.outputs.gate }}' in fresh, fresh)
check('the fresh job fetches only its two scripts, not all of tools/, and the pushed commit with its parents',
      'sparse-checkout: |\n            tools/gated_commit.py\n            tools/tested_already.py\n' in fresh and 'fetch-depth: 2' in fresh and 'sparse-checkout-cone-mode: false' in fresh, fresh)
check('the pick step runs tools/gated_commit.py with the workflow token and can\'t fail the job',
      'tools/gated_commit.py' in fresh and 'GITHUB_TOKEN: ${{ github.token }}' in fresh and fresh.count('continue-on-error: true') >= 3, fresh)
ask = block(fresh, r'^      - id: asked', r'^      - (?!id: asked)')
check('a push asks whether these exact files already passed Tests on the branch; a question that fails or hangs means: test',
      "if: steps.age.outputs.go == 'true' && github.event_name == 'push'" in ask and 'run: python3 tools/tested_already.py' in ask and 'GH_TOKEN: ${{ github.token }}' in ask
      and 'continue-on-error: true' in ask and 'timeout-minutes: 1' in ask and 'tested: ${{ steps.asked.outputs.run }}' in fresh, ask)
check('the fresh job keeps its age rule (45 minutes since Dec 12, 2026, set once as MAX_AGE_MIN; tools/test_safety_net.py checks the number)',
      'if [ "$age" -ge "$MAX_AGE_MIN" ]' in fresh and 'MAX_AGE_MIN: "45"' in fresh and 'go: ${{ steps.age.outputs.go }}' in fresh, fresh)
check('the build job waits for fresh and still needs go', re.search(r'needs: fresh\s+if: needs.fresh.outputs.go == \'true\'', build) is not None, build)
co = block(build, r'^      - id: code\n', r'^      - (?!id: code)')
check('the build job checks out the picked ref (an empty one falls back to the triggering commit)', 'actions/checkout@v5' in co and 'ref: ${{ needs.fresh.outputs.ref || github.sha }}' in co, co)
fb = block(build, r'^      - name: [^\n]*can\'t be fetched', r'^      - (?!name: [^\n]*can\'t be fetched)')
check('if that commit can\'t be fetched, the triggering commit is checked out instead', "steps.code.outcome == 'failure'" in fb and 'ref: ${{ github.sha }}' in fb, fb)
jobs = {n: block(wf, rf'^  {n}:', r'^  \S') for n in re.findall(r'^  (\w+):$', wf[wf.index('\njobs:'):], re.M)}
needs = {n: set(re.findall(r'\w+', (re.search(r'^    needs: (.+)$', j, re.M) or ['', ''])[1])) for n, j in jobs.items()}
check('the jobs are fresh, part, gate, build and deploy, and the deploy waits for the build and the gate',
      needs == {'fresh': set(), 'part': {'fresh'}, 'gate': {'fresh', 'part'}, 'build': {'fresh'}, 'deploy': {'fresh', 'build', 'gate'}}, needs)
check('every needs.* reference points at a job that exists and is listed in needs',
      all(m in needs[n] for n, j in jobs.items() for m in re.findall(r'needs\.(\w+)\.', j)) and 'needs.fresh.outputs.ref' in build and 'needs.fresh.outputs.gate' in build, needs)
gate = block(build, r'^      - name: The test gate before a code deploy', r'^      - (?!name: The test gate)')
ifline = next((l for l in gate.splitlines() if l.strip().startswith('if:')), '')
check('the build runs the whole gate itself only when the pick\'s commit had passed but couldn\'t be fetched, so no other machine tests what it built',
      ifline.strip() == "if: steps.code.outcome == 'failure' && github.event_name != 'push' && needs.fresh.outputs.gate == 'skip'", ifline)
check('the gate step still runs tools/run_gate.py, whole', gate.rstrip().endswith('python3 tools/run_gate.py') or '\n          python3 tools/run_gate.py\n' in gate, gate)


def job_if(n):   # the job's condition as Python, to ask it about every case (only what these conditions use: && || ! == != and names)
    e = re.search(r'^    if: (.+)$', jobs[n], re.M)[1].strip()
    e = e[3:-2] if e.startswith('${{') else e
    if '!cancelled()' not in e:   # GitHub's rule: without a status function in it, a job whose needed job failed or was skipped is skipped too
        e = ' && '.join([f"needs.{x}.result == 'success'" for x in sorted(needs[n])] + [f'({e})'])
    e = e.replace('!cancelled()', 'True').replace('&&', ' and ').replace('||', ' or ')
    return re.sub(r"[a-z_]+(?:\.[a-z_]+)+", lambda m: f'v[{m[0]!r}]', e)


COND = {n: job_if(n) for n in ('part', 'gate', 'build', 'deploy')}
bad = []
for ev in ('push', 'schedule', 'workflow_dispatch', 'workflow_run'):
    for go in ('true', 'false', ''):
        for pick, tested in [(p, t) for p in ('skip', 'run', '') for t in ('no', 'yes', '')]:
            for tests in ('success', 'failure', 'cancelled'):
                for made in ('success', 'failure', 'cancelled'):
                    for pages in ('true', 'false', ''):
                        v = {'github.event_name': ev, 'needs.fresh.result': 'success', 'needs.fresh.outputs.go': go, 'needs.fresh.outputs.gate': pick, 'needs.fresh.outputs.tested': tested}
                        must = go == 'true' and (tested != 'no' if ev == 'push' else pick != 'skip')   # a push unless these files surely passed Tests (the word "no"); another run unless the pick is a sure "skip"
                        v['needs.part.result'] = tests if eval(COND['part'], {'v': v}) else 'skipped'
                        joined = 'success' if v['needs.part.result'] == 'success' else 'failure'
                        v['needs.gate.result'] = joined if eval(COND['gate'], {'v': v}) else 'skipped'
                        v['needs.build.result'] = made if eval(COND['build'], {'v': v}) else 'skipped'
                        v['needs.build.outputs.pages'] = pages if v['needs.build.result'] == 'success' else ''
                        out = bool(eval(COND['deploy'], {'v': v}))
                        want = go == 'true' and made == 'success' and pages == 'true' and (tests == 'success' if must else True)
                        if (v['needs.part.result'] != 'skipped') != must or (v['needs.gate.result'] != 'skipped') != must or out != want:
                            bad.append((ev, go, pick, tested, tests, made, pages, out, want))
check('in every case the gate runs when it must and only then, and the deploy goes out only with a build that worked and a gate that passed (or none needed)', not bad, bad[:5])
for lost in ('failure', 'cancelled', 'skipped'):   # a gate job that ended badly though its machines did well
    v = {'github.event_name': 'push', 'needs.fresh.result': 'success', 'needs.fresh.outputs.go': 'true', 'needs.fresh.outputs.gate': 'run', 'needs.fresh.outputs.tested': 'yes', 'needs.gate.result': lost, 'needs.build.result': 'success', 'needs.build.outputs.pages': 'true'}
    check(f'a push whose gate job ended "{lost}" publishes nothing', not eval(COND['deploy'], {'v': v}), COND['deploy'])
gj, pj, dj = jobs['gate'], jobs['part'], jobs['deploy']
nums = [int(x) for x in re.search(r'part: \[([\d, ]+)\]', pj).group(1).split(',')]
check('every machine has a part of its own, tests the minified code, and hands its answer on under a name of its own',
      nums == list(range(1, len(nums) + 1)) and [int(a) for a, b in re.findall(r'^      p(\d+): \$\{\{ steps\.answer\.outputs\.p(\d+) \}\}$', pj, re.M) if a == b] == nums
      and '\n        run: python3 tools/run_gate.py --minified --part ${{ matrix.part }}/${{ strategy.job-total }} --part-result "$RUNNER_TEMP/part.json"\n' in pj and 'fail-fast: false' in pj, pj)
check('the parts, the join and the build take the same commit', all('ref: ${{ needs.fresh.outputs.ref || github.sha }}' in j for j in (pj, gj, build)), '')
check('the parts use the build\'s pinned versions', all(x in pj for x in re.findall(r'\b(?:numpy|scipy|pandas|matplotlib|playwright|pillow|cryptography|h5py)==[\d.]+', build)) and 'python-version: "3.13"' in pj and 'python-version: "3.13"' in build, pj)
JOIN = """      - name: The test gate before a code deploy
        id: join
        env:
          PARTS: ${{ toJSON(needs.part.outputs) }}
          RESULT: ${{ needs.part.result }}
        run: |
          printf '%s' "$PARTS" > "$RUNNER_TEMP/parts.json"
          python3 tools/run_gate.py --minified --join "$RUNNER_TEMP/parts.json" --tested "$RUNNER_TEMP/tested"
          [ "$RESULT" = success ] || { echo "::error::a machine did not end well ($RESULT)"; exit 1; }
          echo "code=${{ github.run_attempt }} $(cat "$RUNNER_TEMP/tested")" >> "$GITHUB_OUTPUT"
"""
check('the step that adds the parts up is exactly this one, under the name gated_commit.py looks for, and nothing in these jobs is excused',
      gj[gj.index('      - name: '):].startswith(JOIN + '      - name: What to do now\n        if: failure()\n') and gj.count('      - ') == 3 and f'name: {gc.GATE_STEP}\n' in JOIN and 'continue-on-error' not in gj + pj, gj)
SAME = r"""      - name: What goes out is what was tested
        if: needs.gate.result == 'success'
        env:
          TESTED: ${{ needs.gate.outputs.code }}
          BUILT: ${{ needs.build.outputs.code }}
        run: |
          [ -n "$TESTED" ] && [ "$TESTED" = "$BUILT" ] || { echo "::error::The build is not what the gate tested (built $BUILT, tested $TESTED), so nothing was published. Run all jobs again."; exit 1; }
"""
mini = block(build, r'^      - name: Minify the app\'s code', r'^      # |^      - (?!name: Minify)')
LESS = r"""      - name: Without tests here, only the compressed code goes out, as Tests had it
        if: github.event_name == 'push' && needs.gate.result == 'skipped'
        env:
          MIN: ${{ needs.build.outputs.min }}
        run: |
          [ "$MIN" = yes ] || { echo "::error::The code couldn't be compressed this time, and Tests tested it compressed, so nothing was published. Run all jobs again."; exit 1; }
"""
check('a push published on the strength of its Tests run goes out only as the compressed code, which is what Tests tested: the word comes from the one line that puts it in place',
      'min: ${{ steps.min.outputs.min }}' in build and 'id: min\n' in mini and wf.count('min=yes') == 1 and 'cp /tmp/min/*.js /tmp/min/app.css web/; wc -c web/app.js web/app.css; echo "min=yes" >> "$GITHUB_OUTPUT"\n          else' in mini, mini)
check('before anything is published the deploy compares the attempt, commit and code that were built with what was tested, in exactly this step; an empty answer is no match',
      dj[dj.index('    steps:\n') + 11:].startswith(SAME + LESS + '      - id: deployment\n        uses: actions/deploy-pages@v5\n') and 'code: ${{ steps.join.outputs.code }}' in gj and 'code: ${{ steps.shipped.outputs.code }}' in build, dj[:1800])
UPLOAD = r"""      - id: shipped
        run: echo "code=${{ github.run_attempt }} $(git rev-parse HEAD) $(cd web && sha256sum app.js depth.js relief.js depthwork.js native.js sw.js home.js pages.js friends.js logpage.js boot.js app.css 2>/dev/null | sha256sum | cut -d' ' -f1)" >> "$GITHUB_OUTPUT"
      - if: steps.pages.outputs.on == 'true'
        uses: actions/configure-pages@v6
      - id: manifest
        if: steps.pages.outputs.on == 'true'
        run: echo "data=$(python3 tools/live_check.py manifest web/data)" >> "$GITHUB_OUTPUT"
      - if: steps.pages.outputs.on == 'true'
        uses: actions/upload-pages-artifact@v5
        with:
          name: github-pages-${{ github.run_attempt }}   # each attempt's own: with two of one name in a run, the deploy step stops ("Re-run all jobs" after a red gate)
          path: web
"""
up = re.sub(r'^ *#.*\n', '', build[build.index('      - id: shipped'):], flags=re.M)
check('from finding the site\'s number to handing it to the deploy the steps are exactly these, so nothing changes the site in between', up == UPLOAD, up)
pub = re.findall(r'uses: actions/deploy-pages@v5\n(.*\n.*\n)', dj)
check('each attempt\'s upload has its own name, and both publishing steps ask for the one the build made ("Re-run all jobs" after a red gate would find two)',
      pub == ['        with:\n          artifact_name: ${{ needs.build.outputs.site }}\n'] * 2 and re.search(r'^      site: github-pages-\$\{\{ github\.run_attempt \}\}(?: |$)', build, re.M) is not None, pub)
check('one deploy at a time, and none is cut off', '\nconcurrency:\n  group: pages\n  cancel-in-progress: false\n' in wf, '')
check('and a waiting run keeps its place when another arrives (queue: max): on Dec 29, 2026 the ten-minute timer threw a release\'s waiting publish out of the one waiting place', '\nconcurrency:\n  group: pages\n  cancel-in-progress: false\n  queue: max' in wf, '')
check('the minifier is asked for twice', 'run: npx --yes esbuild@0.25.0 --version || { sleep 15; npx --yes esbuild@0.25.0 --version; }' in pj and 'run: npx --yes esbuild@0.25.0 --version || sleep 15' in build, '')
check('no other shell anywhere: without -e a step would go on after a line that failed', not re.search(r'\bdefaults:|\bshell:', re.sub(r'#.*', '', wf)), '')
check('a build that fails is never excused (only the fetch of the picked commit may fail)', build.count('continue-on-error') == 1 and 'continue-on-error: true' in co and 'continue-on-error: true\n' in dj and dj.count('continue-on-error') == 1 and '- id: live\n        continue-on-error: true' in dj, '')
# The feeds' and buoys' copies ride from run to run in GitHub's cache, which saves them when the job ends well. The build job can now end well while the gate fails:
# what a refused commit wrote must not reach the next hourly run, so a run with a gate only reads them.
WHERE = {'feeds': 'in', 'buoys': 'buoys'}
KEEP = {'feeds': "env.SFC_LANE != 'quick' && ", 'buoys': ''}
for name, also in KEEP.items():
    steps = [x for x in re.split(r'^(?=      - )', build, flags=re.M) if f'restore-keys: {name}-' in x and f'path: pipeline/{WHERE[name]}\n' in x and f'key: {name}-${{{{ github.run_id }}}}-${{{{ github.run_attempt }}}}\n' in x]
    ifs = {re.search(r'uses: (\S+)', x)[1]: (re.search(r'^        if: (.+?)(?:   #.*)?$', x, re.M) or ['', ''])[1] for x in steps}
    orig = "github.event_name == 'push' || needs.fresh.outputs.gate != 'skip'"
    check(f'the {name} cache is saved only by a run that needs no gate, and read by every run', len(steps) == 2 and ifs ==
          {'actions/cache@v5': also + "github.event_name != 'push' && needs.fresh.outputs.gate == 'skip'", 'actions/cache/restore@v5': also + (f'({orig})' if also else orig)}, ifs)
check('nothing else is saved but the text reader, which is checked by its hash', re.findall(r'uses: (actions/cache(?:/save)?@\S+)', wf) == ['actions/cache@v5'] * 3 and 'key: ocr-' in wf, '')
sys.path.insert(0, os.path.join(ROOT, 'tools')); import run_gate   # noqa: E402
line = re.search(r'- id: shipped\n        run: echo "code=\$\{\{ github\.run_attempt \}\} \$\(git rev-parse HEAD\) \$\((.+)\)" >> "\$GITHUB_OUTPUT"\n', build)
there = subprocess.run(['bash', '-c', line[1]], cwd=ROOT, capture_output=True, text=True).stdout.strip() if line else ''
check('the build and the gate\'s machines find the same number for the same code files', there == run_gate.code_mark(os.path.join(ROOT, 'web')) and len(there) == 64, there)
# The offline code's checksums (tools/app_sums.py): the build fills them in only if daily.yml has the step, and then the gate's machines do too, from their folder of minified copies
step = re.search(r'^      - name: Checksums[^\n]*\n        run: "?(.+?)"?\n', build, re.M)
do = step[1] if step else '[ ! -f tools/app_sums.py ] || python3 tools/app_sums.py web'
check('the gate fills in the checksums only when the build does, and a line taken out by # counts as gone', run_gate.sums_too() == bool(step) and run_gate.sums_too('        run: "' + do + '"\n') and not run_gate.sums_too('        # run: "' + do + '"\n'), step and step[0])
with tempfile.TemporaryDirectory() as t:
    shutil.copytree(os.path.join(ROOT, 'web'), os.path.join(t, 'web'), ignore=shutil.ignore_patterns('data', 'tiles', 'ocr')); os.makedirs(os.path.join(t, 'tools')); os.makedirs(os.path.join(t, 'min'))
    shutil.copy2(os.path.join(ROOT, 'tools', 'app_sums.py'), os.path.join(t, 'tools'))
    with open(os.path.join(t, 'web', 'sw.js'), encoding='utf-8') as f: sw = f.read()
    with open(os.path.join(t, 'web', 'sw.js'), 'w', encoding='utf-8') as f: f.write(re.sub(r'^const SUMS = \{.*\};$', 'const SUMS = {};', sw, flags=re.M))   # (the gate's packed copy has them already)
    for f in run_gate.CODE_FILES: shutil.copy2(os.path.join(t, 'web', f), os.path.join(t, 'min', f))
    plain = run_gate.code_mark(os.path.join(t, 'web')); a = subprocess.run(['bash', '-ec', do], cwd=t, capture_output=True, text=True); b = subprocess.run([sys.executable, 'tools/app_sums.py', 'min', '--rest', 'web'], cwd=t, capture_output=True, text=True)
    marks = [run_gate.code_mark(os.path.join(t, d)) for d in ('web', 'min')]; check('with the checksums in, both still find one number, another than without them', a.returncode == b.returncode == 0 and marks[0] == marks[1] != plain, [a.stderr[-300:], b.stderr[-300:], marks, plain])
if step: check('the checksums come right after minifying and before anything is tested or numbered', build.index("name: Minify the app's code") < build.index(step[0]) < build.index('name: Smoke test the build') and not re.search(r'^      - ', build[build.index("name: Minify the app's code"):build.index(step[0])], re.M), step[0])
check('the minify step is inline (the deploy does not depend on a helper file), skips a file an older commit lacks, and checks home.js and friends.js',
      'esbuild@0.25.0' in mini and 'tools/minify_web.sh' not in mini and '[ -f "$f" ] || continue' in mini and 'web/home.js' in mini and 'web/friends.js' in mini, mini)
pos = lambda s: build.find(s)
check('order: minify, then smoke test, then the gate, then the Pages upload',
      0 < pos("name: Minify the app's code") < pos('name: Smoke test the build') < pos('name: The test gate before a code deploy') < pos('- id: shipped') < pos('uses: actions/upload-pages-artifact'), '')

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

# A minifier that says it worked but leaves one file out, or empty (found in review, Jan 1, 2027: depth.js went out as written under the word "compressed",
# so a push proven by its Tests run would have published code nobody tested). Both builders run as written, with a stand-in for esbuild.
STAND_IN = r"""#!/bin/bash
out=; files=()
for a in "$@"; do case "$a" in --outdir=*) out="${a#*=}";; --outfile=*) out="$(dirname "${a#*=}")";; -*|esbuild@*) ;; *) files+=("$a");; esac; done
for f in "${files[@]}"; do n="$(basename "$f")"; [ "$n" = "$MISSING" ] && continue; if [ "$n" = "$EMPTY" ]; then : > "$out/$n"; else echo "/**/" > "$out/$n"; fi; done
"""


def minify_with(builder, missing='', empty=''):
    """(exit code, did it say "compressed", were all the files left as written)"""
    with tempfile.TemporaryDirectory() as t:
        for x in ('web', 'bin'): os.makedirs(os.path.join(t, x))
        for f in sorted(SEVEN) + ['app.css']:
            with open(os.path.join(t, 'web', f), 'w') as o: o.write('/* as written */\n')
        npx = os.path.join(t, 'bin', 'npx')
        with open(npx, 'w') as o: o.write(STAND_IN)
        os.chmod(npx, 0o755)
        env = dict(os.environ, PATH=os.path.join(t, 'bin') + os.pathsep + os.environ['PATH'], MISSING=missing, EMPTY=empty, GITHUB_OUTPUT=os.path.join(t, 'out'), MINIFY_STRICT='1')
        open(env['GITHUB_OUTPUT'], 'w').close()
        if builder == 'daily.yml':
            code = textwrap.dedent(mini[mini.index('run: |\n') + 7:]).replace('/tmp/min', os.path.join(t, 'min'))
            r = subprocess.run(['bash', '-e', '-c', code], cwd=t, env=env, capture_output=True, text=True, timeout=120)
        else:
            r = subprocess.run(['bash', sh_path, 'web'], cwd=t, env=env, capture_output=True, text=True, timeout=120)
        said = 'min=yes' in open(env['GITHUB_OUTPUT']).read() if builder == 'daily.yml' else r.returncode == 0
        plain = all('as written' in open(os.path.join(t, 'web', f)).read() for f in FIVE + ['app.css'])
        return r.returncode, said, plain


for b in ('daily.yml', 'minify_web.sh'):
    r = minify_with(b)
    check(f'minify: {b} with every file there: compressed, and it says so', r == (0, True, False), r)
    for f in FIVE + ['app.css']:
        for how in ('missing', 'empty'):
            r = minify_with(b, **{how: f})
            check(f'minify: {b} with {f} {how} though esbuild said it worked: not called compressed, and every file stays as written', r == (0 if b == 'daily.yml' else 3, False, True), r)

print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
