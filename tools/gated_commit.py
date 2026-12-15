"""Which commit a data run (the hourly timer, a manual run, a new week's kelp) builds and deploys.

A commit counts as tested when its push run of this workflow (daily.yml) finished with conclusion "success": that run
included the test gate. HEAD is main's newest commit. A push run uses its own commit (and runs the gate on it). Every other
run (a data run) decides in this order, from the newest 100 runs on main:
  a. head_push = the newest push run of HEAD.
  b. It passed: HEAD, no gate needed.
  c. It failed (or timed out, or couldn't start, or needed approval): the newest commit whose push run passed, no gate needed;
     none: HEAD, and this run runs the gate on it.
  d. It's not finished: the same as c (HEAD's own push run deploys it right after this run).
  e. It was cancelled, skipped, neutral or stale, or HEAD has no push run: HEAD, and this run runs the gate on it, unless an earlier
     data run already passed the gate on HEAD (see RULE_SINCE below), then no gate is needed.
Anything unknown or unreadable: HEAD, and this run runs the gate on it.

In the workflow (job "fresh"):  python3 tools/gated_commit.py
  reads GITHUB_REPOSITORY, GITHUB_TOKEN (optional), GITHUB_SHA, GITHUB_EVENT_NAME, GITHUB_OUTPUT, GITHUB_STEP_SUMMARY (and GITHUB_API_URL, for tests)
  writes ref=<commit> and gate=skip|run to $GITHUB_OUTPUT; prints one plain line saying which commit and why (and adds it to the run's summary page).
  Never exits non-zero for an API problem: it falls back to the newest commit with gate=run.
Dependency-free (urllib only).   Tested by tools/test_gated_commit.py
"""
import datetime as dt, json, os, re, sys, time, urllib.request

SHA = re.compile(r'^[0-9a-f]{40}$')
PENDING = ('queued', 'in_progress', 'waiting', 'pending', 'requested')
BAD_ENDS = ('failure', 'timed_out', 'startup_failure', 'action_required')
NOT_RUN = ('cancelled', 'skipped', 'neutral', 'stale')
GATE_STEP = 'The test gate before a code deploy'   # the step in daily.yml's gate job, one per part (the build job's, before Dec 15, 2026; tools/test_gated_commit.py checks the name)
# Data runs from before this rule never ran the gate, so a "success" from before this moment says nothing about the gate.
RULE_SINCE = '2026-12-12T20:00:00Z'
# Why a data run that passed on HEAD is proof that the gate passed on HEAD (case e): under this rule a data run that finds HEAD's
# push run cancelled or missing always runs the gate on HEAD, and it only succeeds if the gate passed. A data run that picked an
# older commit did so because HEAD's push run had failed, and that run stays failed (c is decided before e). A data run created
# before HEAD's push run is left out by the created_at test. And a data run can end "success" without having built anything (the
# hourly timer skips while the live data is fresh), so the command line also checks, run by run, that the gate step itself passed.


def _when(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(dt.timezone.utc)


def _what_happened(r):
    st, co = r['status'], r['conclusion']
    if st in PENDING:
        return 'is still running'
    return {'failure': 'failed', 'cancelled': 'was cancelled', 'timed_out': 'timed out'}.get(co, f'ended "{co}"')


def choose(runs_json, head_sha, gate_passed=None):
    """-> (sha, gate, reason). gate is "skip" (that commit's push run, or an earlier data run, already passed the gate) or "run".
    gate_passed(run) -> bool, if given, must also be true for a data run to count as proof in case e."""
    head = head_sha if isinstance(head_sha, str) else ''
    short = head[:7] or 'the commit that started this run'

    def fallback(why):
        return head, 'run', f'Using {short} (main\'s newest commit) and running the gate itself: {why}.'

    if not SHA.match(head.lower()):
        return fallback('the newest commit\'s id is unreadable')
    head = head.lower()
    raw = runs_json.get('workflow_runs') if isinstance(runs_json, dict) else None
    if not isinstance(raw, list):
        return fallback('GitHub\'s answer had no list of runs')
    if not all(isinstance(r, dict) for r in raw):
        return fallback('GitHub\'s answer was not in the expected shape')
    runs = []   # this workflow's runs on main with a readable id, kind, state and time: (time, position, sha, run)
    for pos, r in enumerate(raw):
        s = r.get('head_sha')
        if not (isinstance(s, str) and SHA.match(s.lower()) and r.get('head_branch') == 'main' and isinstance(r.get('event'), str)):
            continue
        try:
            good = isinstance(r.get('status'), str) and isinstance(r.get('conclusion'), (str, type(None))) and isinstance(r.get('created_at'), str)
            t = _when(r['created_at']) if good else None
        except (ValueError, TypeError):
            t = None
        if t is None:
            if s.lower() == head:
                return fallback('GitHub\'s record of a run on this commit was unreadable')
            continue
        runs.append((t, pos, s.lower(), r))
    runs.sort(key=lambda x: (x[0], -x[1]), reverse=True)   # newest first; the list's own order breaks ties
    pushes = [x for x in runs if x[3]['event'] == 'push']
    head_push = next((x for x in pushes if x[2] == head), None)

    def older_passed(why):   # c and d: the newest other commit whose push run passed
        pick = next((x for x in pushes if x[2] != head and x[3]['status'] == 'completed' and x[3]['conclusion'] == 'success'), None)
        if pick:
            return pick[2], 'skip', f'Using {pick[2][:7]} (newest commit whose push deploy passed the gate; main is at {short}, whose push deploy {why}).'
        return fallback(f'its push deploy {why} and no other commit\'s push deploy has passed the gate in the runs GitHub lists')

    if head_push:
        r = head_push[3]
        if r['status'] == 'completed' and r['conclusion'] == 'success':
            return head, 'skip', f'Using {short} (main\'s newest commit; its push deploy passed the gate).'
        if r['status'] in PENDING or (r['status'] == 'completed' and r['conclusion'] in BAD_ENDS):
            return older_passed(_what_happened(r))
        if not (r['status'] == 'completed' and r['conclusion'] in NOT_RUN):
            return fallback(f'its push deploy is in a state this script doesn\'t know ({r["status"]}/{r["conclusion"]})')
    since = max(_when(RULE_SINCE), head_push[0] if head_push else _when(RULE_SINCE))
    for t, _, s, r in runs:
        if r['event'] == 'push' or s != head or r['status'] != 'completed' or r['conclusion'] != 'success':
            continue
        if t < since or (head_push and t <= head_push[0]):
            continue
        try:
            if gate_passed is None or gate_passed(r):
                return head, 'skip', f'Using {short} (main\'s newest commit; an earlier data run already passed the gate on it).'
        except Exception:
            pass
    what = f'its push deploy {_what_happened(head_push[3])}' if head_push else 'it has no push deploy on record'
    return fallback(f'{what}, and no earlier data run has passed the gate on it')


def get_json(url, token, tries=2, wait=3.0):
    headers = {'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'saltwater-dashboard-deploy'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as resp:
                return json.loads(resp.read(8_000_000).decode('utf-8')), None
        except Exception as e:   # network, HTTP error, bad JSON: all the same to us
            err = f'GitHub\'s list of runs couldn\'t be read ({type(e).__name__})'
            if i + 1 < tries:
                time.sleep(wait)
    return None, err


def fetch(api, repo, token, tries=2, wait=3.0):
    return get_json(f'{api.rstrip("/")}/repos/{repo}/actions/workflows/daily.yml/runs?branch=main&per_page=100', token, tries, wait)


def gate_ran(api, repo, token, run, wait=3.0):
    """True if that run ran the gate step and every copy of it finished with success (a run can end "success" with its build and
    gate jobs skipped). Since Dec 15, 2026 the gate runs in 4 parts, one step each; older runs have one, in the build job."""
    data, err = get_json(f'{api.rstrip("/")}/repos/{repo}/actions/runs/{int(run["id"])}/jobs?per_page=100', token, 1, wait)
    if err:
        return False
    found = [st.get('conclusion') for job in data['jobs'] for st in job.get('steps', []) if st.get('name') == GATE_STEP]
    return bool(found) and all(c == 'success' for c in found)


def decide(env):
    sha, event = env.get('GITHUB_SHA', ''), env.get('GITHUB_EVENT_NAME', '')
    if event == 'push':
        return sha, 'run', f'Using {sha[:7]} (the commit just pushed) and running the gate on it before it deploys.'
    repo = env.get('GITHUB_REPOSITORY', '')
    if not repo:
        return choose(None, sha)[0], 'run', f'Using {sha[:7] or "the commit that started this run"} (main\'s newest commit) and running the gate itself: no repository name given.'
    data, err = fetch(env.get('GITHUB_API_URL') or 'https://api.github.com', repo, env.get('GITHUB_TOKEN', ''),
                      wait=float(env.get('GATED_COMMIT_RETRY_WAIT', '3')))
    if err:
        return sha, 'run', f'Using {sha[:7] or "the commit that started this run"} (main\'s newest commit) and running the gate itself: {err}.'
    api, token = env.get('GITHUB_API_URL') or 'https://api.github.com', env.get('GITHUB_TOKEN', '')
    return choose(data, sha, lambda run: gate_ran(api, repo, token, run))


def main(env=None):
    env = os.environ if env is None else env
    try:
        ref, gate, why = decide(env)
    except Exception as e:   # whatever goes wrong, the deploy still goes ahead, with the gate
        ref, gate, why = env.get('GITHUB_SHA', ''), 'run', f'Using the commit that started this run and running the gate itself: the pick failed ({type(e).__name__}).'
    print(why, flush=True)
    summary = env.get('GITHUB_STEP_SUMMARY')
    if summary:   # the run's summary page: the choice, without opening the log
        try:
            with open(summary, 'a') as f:
                f.write(why + '\n')
        except OSError:
            pass
    out = env.get('GITHUB_OUTPUT')
    if out:
        try:
            with open(out, 'a') as f:
                f.write(f'ref={ref}\ngate={gate}\n')
        except OSError as e:
            print(f'::warning::Couldn\'t write the pick ({e}): the run uses its own commit and the gate.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
