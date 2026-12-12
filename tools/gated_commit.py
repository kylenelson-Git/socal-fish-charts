#!/usr/bin/env python3
"""Which commit a data run (the hourly timer, a manual run, a new week's kelp) builds and deploys.

The newest commit on main whose push run of this workflow (daily.yml) finished with conclusion "success": that run
included the test gate, so its code has been tested. Never a newer commit whose push run failed, was cancelled or is still
running. A push run uses its own commit (and runs the gate itself). If no passed push run can be found (GitHub keeps run
records about 90 days) or GitHub's answer can't be read, the run uses the newest commit and runs the gate itself.

In the workflow (job "fresh"):  python3 tools/gated_commit.py
  reads GITHUB_REPOSITORY, GITHUB_TOKEN (optional), GITHUB_SHA, GITHUB_EVENT_NAME, GITHUB_OUTPUT (GITHUB_API_URL for tests)
  writes ref=<commit> and gate=skip|run to $GITHUB_OUTPUT, prints one plain line saying which commit and why.
  Never exits non-zero for an API problem: it falls back to the newest commit with gate=run.
Dependency-free (urllib only).   Tested by tools/test_gated_commit.py
"""
import datetime as dt, json, os, re, sys, time, urllib.request

SHA = re.compile(r'^[0-9a-f]{40}$')
PENDING = ('queued', 'in_progress', 'waiting', 'pending', 'requested')


def _when(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).astimezone(dt.timezone.utc)


def _what_happened(r):
    st, co = r.get('status'), r.get('conclusion')
    if st in PENDING:
        return 'is still running'
    if co == 'success':
        return 'passed'
    if co == 'failure':
        return 'failed'
    if co == 'cancelled':
        return 'was cancelled'
    return f'ended "{co}"' if co else f'is "{st}"'


def choose(runs_json, head_sha):
    """-> (sha, gate, reason). gate is "skip" (that commit's push run already passed the gate) or "run"."""
    head = head_sha if isinstance(head_sha, str) else ''
    short = head[:7] or 'the commit that started this run'

    def fallback(why):
        return head, 'run', f'Using {short} (main\'s newest commit) and running the gate itself: {why}.'

    if not SHA.match(head.lower()):
        return fallback('the newest commit\'s id is unreadable')
    head = head.lower()
    runs = runs_json.get('workflow_runs') if isinstance(runs_json, dict) else None
    if not isinstance(runs, list):
        return fallback('GitHub\'s answer had no list of runs')
    if not all(isinstance(r, dict) for r in runs):
        return fallback('GitHub\'s answer was not in the expected shape')
    mine = []   # this workflow's push runs on main, with a readable id and time
    for r in runs:
        s = r.get('head_sha')
        try:
            ok = (r.get('event') == 'push' and r.get('head_branch') == 'main' and isinstance(s, str) and SHA.match(s.lower())
                  and isinstance(r.get('status'), str) and isinstance(r.get('created_at'), str))
            if ok:
                mine.append((_when(r['created_at']), len(mine), s.lower(), r))
        except (ValueError, TypeError):
            pass
    if not runs:
        return fallback('no earlier push runs were found')
    mine.sort(key=lambda t: (t[0], -t[1]), reverse=True)   # newest first; the list's own order breaks ties
    passed = [t for t in mine if t[3].get('status') == 'completed' and t[3].get('conclusion') == 'success']
    if not passed:
        return fallback('no push run of this workflow has passed the gate in the runs GitHub lists')
    pick = passed[0][2]
    if pick == head:
        return pick, 'skip', f'Using {pick[:7]} (main\'s newest commit; its push deploy passed the gate).'
    of_head = [t for t in mine if t[2] == head]
    why = f'whose push deploy {_what_happened(of_head[0][3])}' if of_head else 'which has no push deploy on record yet'
    return pick, 'skip', f'Using {pick[:7]} (newest commit whose push deploy passed the gate; main is at {head[:7]}, {why}).'


def fetch(api, repo, token, tries=2, wait=3.0):
    url = f'{api.rstrip("/")}/repos/{repo}/actions/workflows/daily.yml/runs?branch=main&event=push&per_page=50'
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
    return choose(data, sha)


def main(env=None):
    env = os.environ if env is None else env
    try:
        ref, gate, why = decide(env)
    except Exception as e:   # whatever goes wrong, the deploy still goes ahead, with the gate
        ref, gate, why = env.get('GITHUB_SHA', ''), 'run', f'Using the commit that started this run and running the gate itself: the pick failed ({type(e).__name__}).'
    print(why, flush=True)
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
