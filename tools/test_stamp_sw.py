"""Rebuild plan, step 0, part 2: the offline cache's name comes from the app's code (tools/stamp_sw.py).
A code change gives a new name, a data change doesn't, the same files always give the same name, and nothing else
in sw.js changes.        python3 tools/test_stamp_sw.py"""
import os, shutil, sys, tempfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from stamp_sw import code_files, stamp

WEB = os.path.join(ROOT, 'web')
fails, made = [], []


def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  {info}'))
    if not ok:
        fails.append(name)


def copy_site():
    d = tempfile.mkdtemp(prefix='scb-stamp-'); made.append(d)
    text = open(os.path.join(WEB, 'sw.js'), encoding='utf-8').read()
    for n in code_files(text) + ['sw.js', 'data/app.json']:
        os.makedirs(os.path.dirname(os.path.join(d, n)), exist_ok=True)
        shutil.copy(os.path.join(WEB, n), os.path.join(d, n))
    return d


real = open(os.path.join(WEB, 'sw.js'), encoding='utf-8').read()
files = code_files(real)
check('sw.js lists the app code (index.html, app.js, the icons and more), and no data files',
      {'index.html', 'app.js', 'app.css'} <= set(files) and not any(f.startswith('data/') for f in files), files)
check('every code file sw.js lists exists', all(os.path.isfile(os.path.join(WEB, f)) for f in files),
      [f for f in files if not os.path.isfile(os.path.join(WEB, f))])

a, b = copy_site(), copy_site()
na, nb = stamp(a), stamp(b)
check('the same files give the same name', na == nb and na.startswith('sfc-shell-') and len(na) == len('sfc-shell-') + 12, (na, nb))
after = open(os.path.join(a, 'sw.js'), encoding='utf-8').read()
check('only the SHELL name changes in sw.js',
      after.replace(na, 'X') == real.replace(real.split("const SHELL = '")[1].split("'")[0], 'X'))
check('stamping twice keeps the name', stamp(a) == na)

c = copy_site()
open(os.path.join(c, 'app.js'), 'a', encoding='utf-8').write('\n// a one-line change\n')
check('a code change gives a new name', stamp(c) != na)

d = copy_site()
open(os.path.join(d, 'data', 'app.json'), 'a', encoding='utf-8').write(' ')
check('a data change keeps the name (no hourly re-download)', stamp(d) == na)

e = copy_site()
os.remove(os.path.join(e, 'relief.js'))
try:
    stamp(e); check('a missing code file stops the build', False, 'no error')
except SystemExit as x:
    check('a missing code file stops the build', 'relief.js' in str(x), x)

for d in made:
    shutil.rmtree(d, ignore_errors=True)
print('ALL PASS' if not fails else f'FAILED: {fails}')
sys.exit(1 if fails else 0)
