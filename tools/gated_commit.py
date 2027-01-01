"""Which commit a data run (the hourly timer, a manual run, a new week's kelp) builds and deploys.

A commit counts as tested when its push run of this workflow (daily.yml) finished with conclusion "success": that run
included the test gate, or had GitHub's proof that these exact files passed the same tests on the merged branch (tools/tested_already.py). HEAD is main's newest commit. A push run uses its own commit (and runs the gate on it). Every other
run (a data run) decides in this order, from the newest 100 runs on main and, when a push run it needs is not among them, the
newest 100 push runs:
  a. head_push = the newest push run of HEAD.
  b. It passed: HEAD, no gate needed.
  c. It failed (or timed out, or couldn't start, or needed approval): the newest other commit that passed the gate, no gate needed;
     none: HEAD, and this run runs the gate on it. An older commit passed if its newest push run did, or if that push run was
     cancelled and a later data run ran the gate on it and passed (that is how it went live; see PROOF below).
  d. It's not finished: the same as c (HEAD's own push run deploys it right after this run).
  e. It was cancelled, skipped, neutral or stale, or HEAD has no push run: HEAD, and this run runs the gate on it, unless an earlier
     data run already passed the gate on HEAD (see RULE_SINCE below), then no gate is needed. Only the newest 100 runs are looked at
     for that, about a day of them, so a HEAD that stays longer gets the gate again.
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
GATE_STEP = 'The test gate before a code deploy'   # the step in daily.yml's gate job that adds the machines' parts up, or in the build job when that runs the gate itself (tools/test_gated_commit.py checks the name)
# Data runs from before this rule never ran the gate, so a "success" from before this moment says nothing about the gate.
RULE_SINCE = '2026-12-12T20:00:00Z'
# Why a data run that passed on HEAD is proof that the gate passed on HEAD (case e): under this rule a data run that finds HEAD's
# push run cancelled or missing always runs the gate on HEAD, and it only succeeds if the gate passed. A data run that picked an
# older commit did so because HEAD's push run had failed or was still going (c and d are decided before e). A data run created
# before HEAD's push run is left out by the created_at test. And a data run can end "success" without having built anything (the
# hourly timer skips while the live data is fresh), so the command line also checks, run by run, that the gate step itself passed.
# PROOF for an older commit (cases c and d) is the same, and stricter: without that check of the gate step it never counts. The gate
# step only runs on the commit the run started from (every other pick has gate=skip), so a run's head_sha is what its gate tested.
# On Dec 24 0.36.66 failed the gate by chance (two test files), its re-run was cancelled, a data run then passed the gate on it and put it live. When
# the next push failed, the data runs, which counted passed pushes only, put the version before it back.
ASK_S = 45.0   # all questions after the first list share this many seconds (daily.yml stops the pick after 2 minutes; the build then runs the gate on HEAD)


def _when(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(dt.timezone.utc)


def _longest_first(x):
    """Sorts (time, position, sha, run): the gate takes 15 minutes or more and a data run without it a few, so its run is among the longest."""
    try:
        long = (_when(x[3]['updated_at']) - x[0]).total_seconds()
    except (KeyError, ValueError, TypeError, AttributeError):
        long = 0.0
    return -long, x[0]


def _what_happened(r):
    st, co = r['status'], r['conclusion']
    if st in PENDING:
        return 'is still running'
    return {'failure': 'failed', 'cancelled': 'was cancelled', 'timed_out': 'timed out'}.get(co, f'ended "{co}"')


def _readable(raw):
    """-> (runs, unreadable): this workflow's runs on main as (time, position, sha, run), newest first; and the commits of runs that say too little."""
    runs, unreadable = [], set()
    for pos, r in enumerate(raw):
        s = r.get('head_sha') if isinstance(r, dict) else None
        if not (isinstance(s, str) and SHA.match(s.lower()) and r.get('head_branch') == 'main' and isinstance(r.get('event'), str)):
            continue
        try:
            good = isinstance(r.get('status'), str) and isinstance(r.get('conclusion'), (str, type(None))) and isinstance(r.get('created_at'), str)
            t = _when(r['created_at']) if good else None
        except (ValueError, TypeError):
            t = None
        if t is None:
            unreadable.add(s.lower())
        else:
            runs.append((t, pos, s.lower(), r))
    return sorted(runs, key=lambda x: (x[0], -x[1]), reverse=True), unreadable   # the list's own order breaks ties


def choose(runs_json, head_sha, gate_passed=None, more=None):
    """-> (sha, gate, reason). gate is "skip" (that commit's push run, or an earlier data run, already passed the gate) or "run".
    gate_passed(run) -> bool, if given, must also be true for a data run to count as proof in case e.
    more(sha) -> more of GitHub's runs, asked in cases c and d only: main's push runs (sha None), or one commit's runs. The newest 100
    runs of every kind are only about a day, so an older commit's own runs may not be among them."""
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
    runs, unreadable = _readable(raw)
    if head in unreadable:
        return fallback('GitHub\'s record of a run on this commit was unreadable')
    pushes = [x for x in runs if x[3]['event'] == 'push']
    older_pushes, unsure = None, []   # unsure: what GitHub didn't answer about, for the line that says which commit and why

    def push_list():   # main's push runs beyond the first list, asked for once at most
        nonlocal older_pushes
        if older_pushes is None:
            older_pushes = []
            try:
                older_pushes = [x for x in _readable(more(None))[0] if x[3]['event'] == 'push'] if more else []
            except Exception:
                unsure.append('older push deploys')
        return older_pushes

    head_push = next((x for x in pushes if x[2] == head), None) or next((x for x in push_list() if x[2] == head), None)

    def data_proof(sha, last_push):   # True if a data run passed the gate on an older commit after its newest push run was cancelled
        if gate_passed is None:
            return False
        began, mine = last_push[0], []
        try:
            mine = _readable(more(sha))[0] if more else []
        except Exception:
            unsure.append(sha[:7])
        proof = {}
        for x in runs + mine:
            t, _, s, r = x
            if s == sha and r['event'] != 'push' and r['status'] == 'completed' and r['conclusion'] == 'success' and t > began and t >= _when(RULE_SINCE):
                proof[r.get('id', (t, r.get('updated_at')))] = x
        for x in sorted(proof.values(), key=_longest_first):
            try:
                if gate_passed(x[3]):
                    return True
            except Exception:
                if sha[:7] not in unsure:
                    unsure.append(sha[:7])
        return False

    def older_passed(why):   # c and d: the newest other commit that passed the gate, in its push run or in a data run
        seen = {head}
        for known in (lambda: pushes, push_list):   # newest first: the first list, then the pushes before it
            for t, pos, s, r in known():
                if s in seen:   # only a commit's newest push run counts
                    continue
                seen.add(s)
                done, end = r['status'] == 'completed', r['conclusion']
                how = ('whose push deploy passed the gate' if done and end == 'success' else
                       'that passed the gate, in a data run' if done and end in NOT_RUN and data_proof(s, (t, pos, s, r)) else '')
                if how:
                    maybe = [u for u in unsure if u != s[:7]]
                    note = f' GitHub didn\'t answer about {" and ".join(maybe)}, so a newer commit may have passed too.' if maybe else ''
                    return s, 'skip', f'Using {s[:7]} (newest commit {how}; main is at {short}, whose push deploy {why}).{note}'
        note = f' (GitHub didn\'t answer about {" and ".join(unsure)})' if unsure else ''
        return fallback(f'its push deploy {why} and no other commit has passed the gate in the runs GitHub lists{note}')

    if head_push:
        r = head_push[3]
        if r['status'] == 'completed' and r['conclusion'] == 'success':
            return head, 'skip', f'Using {short} (main\'s newest commit; its push deploy passed the gate).'
        if r['status'] in PENDING or (r['status'] == 'completed' and r['conclusion'] in BAD_ENDS):
            return older_passed(_what_happened(r))
        if not (r['status'] == 'completed' and r['conclusion'] in NOT_RUN):
            return fallback(f'its push deploy is in a state this script doesn\'t know ({r["status"]}/{r["conclusion"]})')
    since = max(_when(RULE_SINCE), head_push[0] if head_push else _when(RULE_SINCE))
    for t, _, s, r in sorted(runs, key=_longest_first):
        if r['event'] == 'push' or s != head or r['status'] != 'completed' or r['conclusion'] != 'success':
            continue
        if t < since or (head_push and t <= head_push[0]):
            continue
        try:
            if gate_passed is None or gate_passed(r):
                return head, 'skip', f'Using {short} (main\'s newest commit; an earlier data run already passed the gate on it).'
        except Exception:
            if 'every data run' not in unsure:
                unsure.append('every data run')
    what = f'its push deploy {_what_happened(head_push[3])}' if head_push else 'it has no push deploy on record'
    note = f' (GitHub didn\'t answer about {" and ".join(unsure)})' if unsure else ''
    return fallback(f'{what}, and no earlier data run has passed the gate on it{note}')


def get_json(url, token, tries=2, wait=3.0, timeout=lambda: 20.0):
    """-> (answer, None) or (None, why not). timeout() gives the seconds for each try, or raises when there is no time left."""
    headers = {'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'saltwater-dashboard-deploy'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    err = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout()) as resp:
                return json.loads(resp.read(8_000_000).decode('utf-8')), None
        except Exception as e:   # network, HTTP error, bad JSON: all the same to us
            err = f'GitHub\'s list of runs couldn\'t be read ({type(e).__name__})'
            if i + 1 < tries:
                time.sleep(wait)
    return None, err


def fetch(api, repo, token, tries=2, wait=3.0, only='', timeout=lambda: 20.0):
    return get_json(f'{api.rstrip("/")}/repos/{repo}/actions/workflows/daily.yml/runs?branch=main&per_page=100{only}', token, tries, wait, timeout)


def gate_ran(api, repo, token, run, wait=1.0, timeout=lambda: 20.0):
    """True if that run's gate step finished with success (a run can end "success" with its build job skipped). Raises if GitHub doesn't say."""
    data, err = get_json(f'{api.rstrip("/")}/repos/{repo}/actions/runs/{int(run["id"])}/jobs?per_page=100', token, 3, wait, timeout)
    if err:
        raise OSError(err)
    return any(st.get('name') == GATE_STEP and st.get('conclusion') == 'success' for job in data['jobs'] for st in job.get('steps', []))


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
    until, wait = time.monotonic() + float(env.get('GATED_COMMIT_ASK_S', ASK_S)), min(1.0, float(env.get('GATED_COMMIT_RETRY_WAIT', '1')))

    def left():   # seconds for the next try; none left counts as no answer
        s = min(10.0, until - time.monotonic())
        if s <= 0:
            raise TimeoutError
        return s

    def more(commit):
        d, err = fetch(api, repo, token, 3, wait, '&event=push' if commit is None else f'&head_sha={commit}', left)
        if err:
            raise OSError(err)
        return d['workflow_runs']
    return choose(data, sha, lambda run: gate_ran(api, repo, token, run, wait, left), more)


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
