"""After a merge to main, Tests (tests.yml) and the publishing step (daily.yml, since Jan 1, 2027) ask this first: did these exact files already pass
Tests on the branch that was merged?

Only a proven yes skips the run (plans/tests-in-parts.md, Dec 29, 2026). It is proven when all of this holds:
  - this run was started by a push to main, and the pushed commit is a merge of one branch;
  - the merge's files are exactly the files of that branch's newest commit (the same git tree), so that commit already held
    everything main had and the merge added nothing;
  - GitHub lists a finished, green Tests run that was started by hand on that exact commit.
Anything else means: test. So does every doubt: GitHub not answering, a token that may not read runs, an answer in another shape, a
commit this copy doesn't hold, an error in here. A push run never counts as proof, because it may itself have skipped the parts.

It leaves run=no or run=yes for the next jobs (GITHUB_OUTPUT) and always ends well: the workflow runs the parts unless it reads "no".
        python3 tools/tested_already.py        (in the workflow; GH_TOKEN needs "actions: read")
"""
import json, os, subprocess, sys, urllib.request

WORKFLOW = '.github/workflows/tests.yml'


def git(root, *a):
    r = subprocess.run(['git', '-C', root, *a], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f'git {" ".join(a)}: {r.stderr.strip()[:200]}')
    return r.stdout.strip()


def green_runs(repo, sha, token, api):
    """GitHub's finished green Tests runs for one commit."""
    req = urllib.request.Request(f'{api}/repos/{repo}/actions/workflows/tests.yml/runs?head_sha={sha}&status=success&per_page=30',
                                 headers={'Accept': 'application/vnd.github+json', 'Authorization': f'Bearer {token}',
                                          'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'saltwater-dashboard-tests'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)['workflow_runs']


def decide(root, event, ref, sha, runs):
    """('no', why) when these files are proven tested, ('yes', why) otherwise. `runs(commit)` gives GitHub's green Tests runs for it."""
    try:
        if event != 'push':
            return 'yes', 'started by hand'
        if ref != 'refs/heads/main':
            return 'yes', 'not a push to main'
        line = git(root, 'rev-list', '--parents', '-n', '1', sha).split()
        if len(line) != 3 or line[0] != sha:
            return 'yes', 'not a merge of one branch'
        head = line[2]
        if git(root, 'rev-parse', f'{sha}^{{tree}}') != git(root, 'rev-parse', f'{head}^{{tree}}'):
            return 'yes', f'the merge has files that {head[:8]} did not have, so its run never saw them'
        for r in runs(head):
            if (isinstance(r, dict) and r.get('head_sha') == head and r.get('event') == 'workflow_dispatch' and r.get('status') == 'completed'
                    and r.get('conclusion') == 'success' and r.get('path') == WORKFLOW and r.get('id')):
                return 'no', f'these exact files passed Tests as {head[:8]} (run {r["id"]}), so they are not tested again here'
        return 'yes', f'GitHub lists no green Tests run started by hand for {head[:8]}'
    except Exception as e:   # every doubt means: test
        return 'yes', f'could not find out ({type(e).__name__}: {str(e)[:200]})'


def main():
    e = os.environ
    try:
        answer, why = decide(e.get('GITHUB_WORKSPACE') or os.getcwd(), e.get('GITHUB_EVENT_NAME', ''), e.get('GITHUB_REF', ''), e.get('GITHUB_SHA', ''),
                             lambda sha: green_runs(e['GITHUB_REPOSITORY'], sha, e['GH_TOKEN'], e.get('GITHUB_API_URL') or 'https://api.github.com'))
    except Exception as x:
        answer, why = 'yes', f'could not find out ({type(x).__name__})'
    if answer != 'no':
        answer = 'yes'
    print(f'::notice::Tests: {why}.' if answer == 'no' else f'Tests run: {why}.')
    if e.get('GITHUB_OUTPUT'):
        with open(e['GITHUB_OUTPUT'], 'a') as f:
            f.write(f'run={answer}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
