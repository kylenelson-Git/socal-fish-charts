"""Picks the passing build that redeploy.yml puts back on the live site (rebuild plan, step 0, part 2).

Reads the kept passing builds on stdin, one per line: "green-YYYYMMDD-HHMM-abc1234 <full commit sha>" (the tags that
daily.yml's mark-green job keeps, the 5 newest), in any order.
  python3 tools/redeploy_pick.py <live sha> [<wanted>]
<live sha> is what the tag last-green points at now. <wanted> empty: the newest kept build older than the live one
(one step back). Otherwise a green-... tag, or the start of a commit sha (at least 7 characters), of a kept build:
forward or back. Prints the commit sha to deploy; exits 1 with the reason if there's no such build.
"""
import re, sys

TAG = re.compile(r'^green-\d{8}-\d{4}-[0-9a-f]{7}$')


def pick(lines, live, wanted=''):
    builds = []
    for ln in lines:
        parts = ln.split()
        if len(parts) == 2 and TAG.match(parts[0]) and re.fullmatch(r'[0-9a-f]{40}', parts[1]):
            builds.append((parts[0], parts[1]))
    builds.sort()                       # the tag names sort oldest first
    if not builds:
        raise LookupError('no passing builds are kept yet (no green-... tags)')
    wanted = (wanted or '').strip()
    if not wanted:
        idx = [i for i, (_, sha) in enumerate(builds) if sha == live]
        if not idx:
            raise LookupError('the live build (last-green) is not one of the kept builds, so "one step back" is unclear: name one')
        if idx[-1] == 0:
            raise LookupError('the live build is the oldest one kept: there is no earlier passing build to go back to')
        return builds[idx[-1] - 1][1]
    if TAG.match(wanted):
        hit = [sha for tag, sha in builds if tag == wanted]
    elif re.fullmatch(r'[0-9a-f]{7,40}', wanted):
        hit = sorted({sha for _, sha in builds if sha.startswith(wanted)})
    else:
        raise LookupError(f'"{wanted}" is neither a green-... tag nor a commit (7 or more hex characters)')
    if not hit:
        raise LookupError(f'"{wanted}" is not one of the kept passing builds')
    if len(hit) > 1:
        raise LookupError(f'"{wanted}" matches more than one kept build: give more of the commit')
    return hit[0]


if __name__ == '__main__':
    try:
        print(pick(sys.stdin.read().splitlines(), sys.argv[1] if len(sys.argv) > 1 else '', sys.argv[2] if len(sys.argv) > 2 else ''))
    except LookupError as e:
        print(f'redeploy_pick: {e}', file=sys.stderr)
        sys.exit(1)
