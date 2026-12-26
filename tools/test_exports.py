"""Every name the app's side pieces (home.js, pages.js, friends.js, logpage.js, native.js) read from outside themselves exists.
Static, plain Python, a few seconds; no browser, no server.
  - A.<name> (and const { name } = A): the kit app.js hands over. app.js is one IIFE; it builds that kit as an object literal at the
    call (window.sfcHomeStart({...}) for home.js, which passes the same A on to pages.js and logpage.js; window.sfcFriendsStart({...})
    for friends.js). Every key read must be a key of that literal (or set on A by the file itself).
  - H.<name> in pages.js and logpage.js (home.js's literal at window.sfcPagesStart(A, {...})), K.<name> in logpage.js (pages.js's literal
    at window.sfcLogPage(A, H, {...})): the same check.
  - window.sfc<Name>: assigned somewhere in web/ (any .js, or index.html), by a file index.html loads.
  - window.sfcT.<x> read (not set, not deleted): set somewhere.
  - typeof <name> on a bare name: declared in that file, or a browser global. This is how home.js once read app.js's internal curAgeH
    (typeof curAgeH, always 'undefined' outside app.js's IIFE) and never saw it.
    python3 tools/test_exports.py"""
import os, re, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
WEB = os.path.join(ROOT, 'web')
FILES = ['home.js', 'pages.js', 'friends.js', 'logpage.js', 'native.js']
ID = r'[A-Za-z_$][\w$]*'
fails, passes = [], 0


def check(name, ok, info=''):
    global passes
    if ok:
        passes += 1; print(f'PASS {name}', flush=True)
    else:
        fails.append(name); print(f'FAIL {name}: {info}', flush=True)


def read(f):
    with open(os.path.join(WEB, f), encoding='utf-8') as h:
        return h.read()


REGEX_BEFORE = set('(,=:[!&|?{};+-*%<>~^')
REGEX_WORDS = {'return', 'typeof', 'case', 'do', 'else', 'in', 'of', 'new', 'delete', 'void', 'throw', 'instanceof', 'yield', 'await'}


def strip(src):
    """The code with comments, string, template-text and regex contents blanked (same length, newlines kept), so the regexes below see
    only code. Template ${...} expressions stay code."""
    out, i, n = list(src), 0, len(src)
    stack = []   # for templates: the brace depth at each ${

    def blank(a, b):
        for k in range(a, b):
            if out[k] != '\n':
                out[k] = ' '
    depth = 0
    while i < n:
        c = src[i]
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            j = src.find('\n', i); j = n if j < 0 else j
            blank(i, j); i = j; continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2
            blank(i, j); i = j; continue
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n':
                j += 2 if src[j] == '\\' else 1
            blank(i + 1, j); i = j + 1; continue
        if c == '`' or (c == '}' and stack and stack[-1] == depth):
            if c == '}':
                stack.pop()
            j = i + 1
            while j < n and src[j] != '`' and not (src[j] == '$' and j + 1 < n and src[j + 1] == '{'):
                j += 2 if src[j] == '\\' else 1
            blank(i + 1, j)
            if j < n and src[j] == '$':
                stack.append(depth); i = j + 2; continue
            i = j + 1; continue
        if c == '/':
            k = i - 1
            while k >= 0 and src[k] in ' \t\r\n':
                k -= 1
            w = re.search(r'([\w$]+)$', src[max(0, k - 12):k + 1]) if k >= 0 else None
            if k < 0 or src[k] in REGEX_BEFORE or (w and w.group(1) in REGEX_WORDS):
                j, cls = i + 1, False
                while j < n and src[j] != '\n':
                    if src[j] == '\\':
                        j += 2; continue
                    if src[j] == '[':
                        cls = True
                    elif src[j] == ']':
                        cls = False
                    elif src[j] == '/' and not cls:
                        break
                    j += 1
                blank(i + 1, j); i = j + 1; continue
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        i += 1
    return ''.join(out)


def literal_at(code, start):
    """The object literal whose { is the first one at or after start: (its text, its end)."""
    a = code.index('{', start)
    d, j = 0, a
    for j in range(a, len(code)):
        if code[j] in '{[(':
            d += 1
        elif code[j] in '}])':
            d -= 1
            if d == 0:
                break
    return code[a + 1:j], j


def top_split(body):
    parts, d, cur = [], 0, []
    for ch in body:
        if ch in '{[(':
            d += 1
        elif ch in '}])':
            d -= 1
        if ch == ',' and d == 0:
            parts.append(''.join(cur)); cur = []
        else:
            cur.append(ch)
    parts.append(''.join(cur))
    return [p.strip() for p in parts if p.strip()]


def keys_of(body):
    """The keys an object literal makes (shorthand, key: value, get/set key(), key() {}); '...' if it spreads something in."""
    keys = set()
    for p in top_split(body):
        m = re.match(r'(?:get|set|async)\s+(' + ID + r')\s*\(', p) or re.match(r'(' + ID + r')\s*[:(]', p) or re.fullmatch(r'(' + ID + r')', p)
        if p.startswith('...'):
            keys.add('...')
        elif m:
            keys.add(m.group(1))
    return keys


def call_literal(code, call, argn=0):
    """Keys of the object literal passed as argument argn at code's call `call(`."""
    m = re.search(re.escape(call) + r'\s*\(', code)
    if not m:
        return None
    i = m.end()
    for _ in range(argn):   # skip earlier arguments (plain names here)
        i = code.index(',', i) + 1
    body, _ = literal_at(code, i)
    return keys_of(body)


def reads_of(code, v):
    """Names read as v.<name> or destructured from v (const { a, b: c } = v), and names set as v.<name> = ..."""
    reads, sets = {}, set()
    for m in re.finditer(r'(?<![\w$.])' + v + r'\.(' + ID + r')', code):
        after = code[m.end():m.end() + 3]
        if re.match(r'\s*=(?!=)', after):
            sets.add(m.group(1))
        else:
            reads.setdefault(m.group(1), code.count('\n', 0, m.start()) + 1)
    for m in re.finditer(r'(?:const|let|var)\s*\{([^{}]*)\}\s*=\s*' + v + r'(?![\w$.])', code):
        for p in top_split(m.group(1)):
            k = re.match(r'(' + ID + r')', p)
            if k:
                reads.setdefault(k.group(1), code.count('\n', 0, m.start()) + 1)
    return reads, sets


SRC = {f: read(f) for f in os.listdir(WEB) if f.endswith('.js') or f.endswith('.html')}
CODE = {f: (strip(s) if f.endswith('.js') else s) for f, s in SRC.items()}
app = CODE['app.js']

# ---------- the kits: A (app.js -> home.js -> pages.js -> logpage.js; app.js -> friends.js), H (home.js -> pages.js -> logpage.js), K ----------
KITS = {
    'home': call_literal(app, 'window.sfcHomeStart'),
    'friends': call_literal(app, 'window.sfcFriendsStart'),
    'share': call_literal(app, 'window.sfcChatShareStart'),
    'H': call_literal(CODE['home.js'], 'window.sfcPagesStart', 1),
    'K': call_literal(CODE['pages.js'], 'window.sfcLogPage', 2),
}
for k, v in KITS.items():
    check(f'the {k} kit literal is found and read', bool(v) and len(v) > 3, v)
for need in ('refreshData', 'fitRange', 'curAgeH', 'CUR_OLD_H', 'log'):
    check(f'app.js hands home.js {need}', need in (KITS['home'] or ()), sorted(KITS['home'] or ()))
USES = {'home.js': [('A', 'home')], 'pages.js': [('A', 'home'), ('H', 'H')], 'logpage.js': [('A', 'home'), ('H', 'H'), ('K', 'K')], 'friends.js': [('A', 'friends'), ('B', 'share')], 'native.js': []}
set_on_A = set()
for f in ('home.js', 'pages.js', 'logpage.js'):
    set_on_A |= reads_of(CODE[f], 'A')[1]
for f, uses in USES.items():
    for v, kit in uses:
        reads, sets = reads_of(CODE[f], v)
        have = (KITS[kit] or set()) | sets | (set_on_A if kit == 'home' else set())
        if '...' in have:
            continue
        missing = {n: ln for n, ln in reads.items() if n not in have}
        check(f'{f}: every {v}.<name> it reads ({len(reads)}) is in its kit ({kit})', not missing,
              ', '.join(f'{n} (line {ln})' for n, ln in sorted(missing.items(), key=lambda x: x[1])))

# ---------- window.sfc*: read in the five files, assigned somewhere in web/, in a file index.html loads ----------
LOADED = set(re.findall(r'<script src="([^"]+)"', SRC['index.html'])) | {'index.html'}
owners = {}
for f, c in CODE.items():
    for m in re.finditer(r'(?<![\w$.])(?:window\.)?(sfc[A-Z][\w$]*)\s*(?:=(?!=)|\|\|=|\?\?=)', c):
        owners.setdefault(m.group(1), set()).add(f)
for f in FILES:
    names = {}
    for m in re.finditer(r'(?<![\w$.])(?:window\.)?(sfc[A-Z][\w$]*)(?![\w$])', CODE[f]):
        if not re.match(r'\s*=(?!=)', CODE[f][m.end():m.end() + 3]):
            names.setdefault(m.group(1), CODE[f].count('\n', 0, m.start()) + 1)
    bad = {n: ln for n, ln in names.items() if not (owners.get(n, set()) & LOADED)}
    check(f'{f}: every window.sfc* it reads ({len(names)}) is assigned in a loaded file', not bad,
          ', '.join(f'{n} (line {ln}, assigned in: {sorted(owners.get(n, [])) or "nowhere"})' for n, ln in bad.items()))
# the ones an audit flagged as read but never assigned in app.js: each has its owner elsewhere
for name, owner in (('sfcPagesStart', 'pages.js'), ('sfcLogPage', 'logpage.js'), ('sfcHomeUp', 'home.js'), ('sfcFish', 'fish.js'), ('sfcGrpUp', 'pages.js')):
    got = sorted(owners.get(name, []))
    check(f'{name} is assigned by {owner} (index.html loads it, before app.js)', owner in got and owner in LOADED
          and SRC['index.html'].find(f'src="{owner}"') < SRC['index.html'].find('src="app.js"'), f'assigned in {got}')

# ---------- window.sfcT.<x>: read in the five files (not set, not deleted), set somewhere ----------
t_set = set()
for c in CODE.values():
    t_set |= set(re.findall(r'sfcT\.(' + ID + r')\s*=(?!=)', c))
    m = re.search(r'window\.sfcT\s*=\s*\{', c)
    if m:
        t_set |= keys_of(literal_at(c, m.start())[0])
for f in FILES:
    bad = []
    for m in re.finditer(r'(?<!delete )(?:window\.)?sfcT\.(' + ID + r')', CODE[f]):
        if not re.match(r'\s*=(?!=)', CODE[f][m.end():m.end() + 3]) and m.group(1) not in t_set:
            bad.append(f'{m.group(1)} (line {CODE[f].count(chr(10), 0, m.start()) + 1})')
    check(f'{f}: every sfcT.<x> it reads is set somewhere', not bad, ', '.join(bad))

# ---------- typeof <bare name>: declared in the file, or a browser global ----------
GLOBALS = {'window', 'document', 'navigator', 'globalThis', 'self', 'location', 'history', 'localStorage', 'sessionStorage', 'indexedDB',
           'caches', 'Intl', 'Worker', 'ImageData', 'fetch', 'Promise', 'Notification', 'IntersectionObserver', 'ResizeObserver',
           'requestAnimationFrame', 'requestIdleCallback', 'structuredClone', 'queueMicrotask', 'BroadcastChannel', 'AbortController',
           'crypto', 'performance', 'console', 'URL', 'Blob', 'File', 'FileReader', 'TextEncoder', 'TextDecoder', 'CompressionStream',
           'DecompressionStream', 'OffscreenCanvas', 'createImageBitmap', 'matchMedia', 'visualViewport', 'screen', 'Symbol', 'BigInt',
           'WeakRef', 'L', 'Capacitor'}   # L: Leaflet (vendor/leaflet.js, loaded before app.js); Capacitor: the iPhone app's bridge


def declared(code, name):
    n = re.escape(name)
    pats = [r'\b(?:const|let|var|function|class)\s+' + n + r'\b',
            r'\b(?:const|let|var)\s*[{\[][^;=]*?(?<![\w$.:])' + n + r'\b[^;=]*?[}\]]\s*=',
            r'\b(?:const|let|var)\s+' + ID + r'\s*=[^;]*?,\s*' + n + r'\s*=(?![=>])',
            r'\(([^()]*?(?<![\w$.])' + n + r'\b[^()]*?)\)\s*(?:=>|\{)',
            r'(?<![\w$.])' + n + r'\s*=>',
            r'catch\s*\(\s*' + n + r'\b',
            r'\bfor\s*\(\s*(?:const|let|var)\s+' + n + r'\b']
    return any(re.search(p, code) for p in pats)


for f in FILES:
    bad = []
    seen = set()
    for m in re.finditer(r'\btypeof\s+(' + ID + r')(?![\w$])\s*(\.)?', CODE[f]):
        name = m.group(1)
        if name in seen:
            continue
        seen.add(name)
        if name not in GLOBALS and not declared(CODE[f], name):
            bad.append(f'typeof {name} (line {CODE[f].count(chr(10), 0, m.start()) + 1})')
    check(f'{f}: every typeof on a bare name ({len(seen)}) names something declared there or a browser global', not bad, ', '.join(bad))

# the check itself: a typeof of app.js's internal name (as home.js once had) is caught
probe = strip('window.sfcX = A => { const q = 1; if (typeof curAgeH === "function") q(); };')
check('(self-test) typeof on a name only app.js declares is caught', not declared(probe, 'curAgeH') and declared(probe, 'q'))
probe2 = strip("const s = 'A.fake'; /* A.fake2 */ const r = /A.fake3/; x = A.real;")
check('(self-test) strings, comments and regexes are not read as code', set(reads_of(probe2, 'A')[0]) == {'real'}, reads_of(probe2, 'A'))

print(f'{passes} passed, {len(fails)} failed', flush=True)
if fails:
    print('FAILED: ' + '; '.join(fails), flush=True)
    sys.exit(1)
