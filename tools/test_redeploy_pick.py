"""Rebuild plan, step 0, part 2: which passing build a redeploy puts back (tools/redeploy_pick.py).
One step back by default, any kept build by tag or commit (back or forward), and a clear refusal for anything else,
so a rollback can never deploy a build that didn't pass the gate.        python3 tools/test_redeploy_pick.py"""
import os, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from redeploy_pick import pick

fails = []


def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  {info}'))
    if not ok:
        fails.append(name)


def refused(*a):
    try:
        return f'picked {pick(*a)}'
    except LookupError as e:
        return str(e)


A, B, C = 'a' * 40, 'b' * 40, 'c' * 40
KEPT = [f'green-20261212-0300-{C[:7]} {C}', f'green-20261211-2210-{A[:7]} {A}', f'green-20261211-2350-{B[:7]} {B}',
        'refs/whatever junk', '']     # out of order, with noise, as the API might hand them over

check('no build named: one step back from the live one', pick(KEPT, C) == B and pick(KEPT, B) == A)
check('the live build is the oldest kept: refused', 'oldest' in refused(KEPT, A))
check('the live build is not a kept one: refused, asks for a name', 'not one of the kept builds' in refused(KEPT, 'd' * 40))
check('a kept build by its tag, back or forward', pick(KEPT, A, f'green-20261212-0300-{C[:7]}') == C and pick(KEPT, C, f'green-20261211-2210-{A[:7]}') == A)
check('a kept build by the start of its commit', pick(KEPT, C, 'bbbbbbb') == B)
check('a commit that is not kept: refused', 'not one of the kept' in refused(KEPT, C, 'deadbee'))
check('too short a commit: refused', 'neither' in refused(KEPT, C, 'bbb'))
check('a tag that is not kept: refused', 'not one of the kept' in refused(KEPT, C, f'green-20250101-0000-{B[:7]}'))
check('nothing kept yet: refused', 'no passing builds' in refused([], C))
D1, D2 = 'abcdef1' + 'a' * 33, 'abcdef1' + 'b' * 33
check('an ambiguous commit start: refused', 'more than one' in refused(
    [f'green-20261211-0100-{D1[:7]} {D1}', f'green-20261211-0200-{D2[:7]} {D2}'], D2, 'abcdef1'))

p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'redeploy_pick.py'), C], input='\n'.join(KEPT), capture_output=True, text=True)
check('run as redeploy.yml runs it: prints the commit', p.returncode == 0 and p.stdout.strip() == B, p.stdout + p.stderr)
p = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'redeploy_pick.py'), A], input='\n'.join(KEPT), capture_output=True, text=True)
check('run as redeploy.yml runs it: a refusal exits 1 with the reason', p.returncode == 1 and 'oldest' in p.stderr, p.stdout + p.stderr)

print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
