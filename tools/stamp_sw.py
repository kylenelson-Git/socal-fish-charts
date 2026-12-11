"""Names the app's offline cache (SHELL in sw.js) from the contents of the app's code files (rebuild plan, step 0, part 2).

Every release, and every rollback to an earlier build, then installs on phones as one consistent set, with no
hand-made sfc-shell-vNN bump to forget. The data files in FILES are left out on purpose: the live ones change every
hour, the service worker refreshes them on its own, and a new name every hour would make every phone download the
whole app again. sw.js itself is left out too (it's the file being changed; a change to it reaches phones anyway).

Run on the built site just before it's published, never on the repository's copy:   python3 tools/stamp_sw.py web
"""
import hashlib, os, re, sys


def code_files(sw_text):
    m = re.search(r"const FILES = \[(.*?)\];", sw_text, re.S)
    if not m:
        raise SystemExit('stamp_sw: no FILES list in sw.js')
    return [n for n in re.findall(r"'([^']+)'", m.group(1)) if n != './' and not n.startswith('data/')]


def stamp(web):
    path = os.path.join(web, 'sw.js')
    text = open(path, encoding='utf-8').read()
    h = hashlib.sha256()
    for n in code_files(text):
        f = os.path.join(web, n)
        if not os.path.isfile(f):
            raise SystemExit(f"stamp_sw: {n} is in sw.js's FILES but missing from {web}")
        h.update(n.encode() + b'\0' + open(f, 'rb').read() + b'\0')
    name = 'sfc-shell-' + h.hexdigest()[:12]
    new, count = re.subn(r"const SHELL = '[^']*'", f"const SHELL = '{name}'", text, count=1)
    if count != 1:
        raise SystemExit('stamp_sw: no SHELL name in sw.js')
    open(path, 'w', encoding='utf-8').write(new)
    return name


if __name__ == '__main__':
    print('SHELL =', stamp(sys.argv[1] if len(sys.argv) > 1 else 'web'))
