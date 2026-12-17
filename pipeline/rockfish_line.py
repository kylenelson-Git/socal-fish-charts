#!/usr/bin/env python3
"""The rockfish depth limit overlay's data, web/data/rockfish.json (plans/rockfish-layer.md).

The 50-fathom line south of Point Conception, transcribed from 50 CFR 660.72 as eCFR publishes it, plus California's dated
recreational groundfish depth rules for the Southern Management Area. Run by hand (not by the daily build):

    python3 pipeline/rockfish_line.py                       from the eCFR copy kept in pipeline/sources/
    python3 pipeline/rockfish_line.py --fetch 2027-01-05    fetch that eCFR date first (saved next to the old copy), then build

An in-season change or next year's rules: edit RULES below (with the new verifiedOn), raise REVISION, run this, copy the file
into the gate fixture (tools/fixtures/<data-day>/rockfish.json and its MANIFEST.json hash) and run tools/test_rockfish.py.
Never carry a year forward: a date with no rule here shows as "not verified" in the app. Never lower REVISION: offline, the
app shows the highest revision it has kept (the data cache's or the installed shell's), so a lower one would never be seen.
"""
import argparse, datetime as dt, gzip, json, math, os, re, sys, urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC_DIR = os.path.join(ROOT, 'pipeline', 'sources')
OUT = os.path.join(ROOT, 'web', 'data', 'rockfish.json')
ECFR_DATE = '2026-12-15'            # eCFR's "up to date as of" for the kept copy
VERIFIED = '2026-12-16'             # the day the line and the rules were checked against eCFR and CDFW
REVISION = 2026121701               # YYYYMMDDnn, the day of the edit and its number that day: only ever goes up
ECFR_PAGE = 'https://www.ecfr.gov/current/title-50/section-660.72'
CDFW_GF = 'https://wildlife.ca.gov/Fishing/Ocean/Regulations/Groundfish-Summary'
CDFW_VERSION = 'CDFW Groundfish Summary, Southern Management Area (14 CCR 27.45(a)), updated June 23, 2026'

# (our piece id, its name, the 660.72 paragraph, first point number, last point number or None for all)
PIECES = [
    ('mainland', 'Mainland coast', 'a', 138, 201),   # 138 is 34°27.00' N, Point Conception; 201 is near the Mexico border
    ('n-channel-islands', 'Northern Channel Islands', 'c', 1, None),
    ('san-clemente', 'San Clemente Island', 'd', 1, None),
    ('catalina', 'Santa Catalina Island', 'e', 1, None),
    ('santa-barbara-island', 'Santa Barbara Island', 'f', 1, None),
    ('tanner-bank', 'Tanner Bank', 'g', 1, None),
    ('san-nicolas', 'San Nicolas Island', 'h', 1, None),
    ('cortes-bank', 'Cortes Bank', 'i', 1, None),
]
BOX = (32.0, 34.5, -121.0, -117.0)   # south, north, west, east: every point must fall inside

GROUPS = {'nearshore': 'nearshore rockfish, cabezon and greenlings', 'shelf': 'shelf and slope rockfish and lingcod'}
GROUPS_SHORT = {'nearshore': 'nearshore', 'shelf': 'shelf/slope'}   # the collapsed chip's names
ALL_GROUPS = 'rockfish, cabezon, greenlings and lingcod'


def rule(a, b, group, mode, side=None):
    return {'effectiveFrom': a, 'effectiveTo': b, 'jurisdiction': 'CA', 'speciesGroup': group, 'mode': mode,
            'lineId': 'rca50' if mode == 'line' else None, 'prohibitedSide': side, 'sourceUrl': CDFW_GF,
            'sourceVersion': CDFW_VERSION, 'verifiedOn': VERIFIED}


# Pacific calendar days, both ends included. 2027: none yet (CDFW hasn't posted them).
RULES = [
    rule('2026-01-01', '2026-03-31', 'nearshore', 'closed'), rule('2026-01-01', '2026-03-31', 'shelf', 'closed'),
    rule('2026-04-01', '2026-06-30', 'nearshore', 'allDepths'), rule('2026-04-01', '2026-06-30', 'shelf', 'allDepths'),
    rule('2026-07-01', '2026-09-30', 'nearshore', 'line', 'seaward'), rule('2026-07-01', '2026-09-30', 'shelf', 'line', 'seaward'),
    rule('2026-10-01', '2026-12-31', 'nearshore', 'closed'), rule('2026-10-01', '2026-12-31', 'shelf', 'line', 'shoreward'),
]

PT = re.compile(r"^\((\d+)\)\s*(\d+)°\s*([\d.]+)′\s*N\.?\s*lat\.?,\s*(\d+)°\s*([\d.]+)′\s*W\.?\s*long\.?\s*[;.]?\s*(and)?\s*$")
HEAD = re.compile(r"^\(([a-z])\) The (\d+)[ -]fm \(\d+[ -]m\) depth contour")


def check_rules(rules, line_ids):
    """The app's own checks (web/rockfish.js), so a bad edit stops here instead of showing "not verified" to everyone."""
    day = re.compile(r'^\d{4}-\d{2}-\d{2}$')
    for r in rules:
        for k in ('effectiveFrom', 'effectiveTo', 'verifiedOn'):
            if not day.match(r[k]):
                raise SystemExit(f'rule {r}: {k} is not a YYYY-MM-DD date')
            dt.date.fromisoformat(r[k])
        if r['effectiveFrom'] > r['effectiveTo'] or r['speciesGroup'] not in GROUPS:
            raise SystemExit(f'rule {r}: dates reversed or an unknown group')
        if r['mode'] == 'line':
            if r['lineId'] not in line_ids or r['prohibitedSide'] not in ('seaward', 'shoreward'):
                raise SystemExit(f'rule {r}: a line rule needs a known lineId and a prohibitedSide')
        elif r['mode'] not in ('closed', 'allDepths') or r['lineId'] is not None or r['prohibitedSide'] is not None:
            raise SystemExit(f'rule {r}: an unknown mode, or a side on a rule without a line')
    for g in GROUPS:
        rs = sorted((r for r in rules if r['speciesGroup'] == g), key=lambda r: r['effectiveFrom'])
        if any(b['effectiveFrom'] <= a['effectiveTo'] for a, b in zip(rs, rs[1:])):
            raise SystemExit(f'{g}: two rules overlap')


def paragraphs(xml):
    return [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', p)).strip() for p in re.findall(r'<P>(.*?)</P>', xml, re.S)]


def sections(xml):
    """{letter: [(number, lat, lon), ...]} for the 50-fathom paragraphs, every point line checked."""
    out, cur = {}, None
    for p in paragraphs(xml):
        h = HEAD.match(p)
        if h:
            cur = h.group(1) if h.group(2) == '50' else None
            if cur: out[cur] = []
            continue
        if cur is None or not p.startswith('('):
            continue
        m = PT.match(p)
        if not m:
            raise SystemExit(f'660.72({cur}): a point line that does not parse: {p!r}')
        n, la_d, la_m, lo_d, lo_m = int(m.group(1)), int(m.group(2)), float(m.group(3)), int(m.group(4)), float(m.group(5))
        if la_m >= 60 or lo_m >= 60:
            raise SystemExit(f'660.72({cur}) point {n}: minutes over 60: {p!r}')
        if out[cur] and n != out[cur][-1][0] + 1:
            raise SystemExit(f'660.72({cur}): point {n} follows point {out[cur][-1][0]}')
        out[cur].append((n, round(la_d + la_m / 60, 6), round(-(lo_d + lo_m / 60), 6)))
    return out


def signed_area(pts):   # x = lon, y = lat; > 0 is counterclockwise (the inside on the left)
    return sum(a[1] * b[0] - b[1] * a[0] for a, b in zip(pts, pts[1:])) / 2


def crosses(p, q, r, s):
    d = lambda a, b, c: (b[1] - a[1]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[1] - a[1])
    return d(p, q, r) * d(p, q, s) < 0 and d(r, s, p) * d(r, s, q) < 0


def simple(pts):
    segs = list(zip(pts, pts[1:]))
    return not any(crosses(*segs[i], *segs[j]) for i in range(len(segs)) for j in range(i + 2, len(segs)))


def build(xml):
    sec, pieces = sections(xml), []
    for pid, name, letter, first, last in PIECES:
        pts = [(n, la, lo) for n, la, lo in sec[letter] if n >= first and (last is None or n <= last)]
        if last is not None and (pts[0][0], pts[-1][0]) != (first, last):
            raise SystemExit(f'{pid}: points {first}-{last} not all found')
        ll = [[la, lo] for _, la, lo in pts]
        closed = last is None
        if closed and ll[0] != ll[-1]:
            raise SystemExit(f'{pid}: the ring does not close')
        if not all(BOX[0] <= la <= BOX[1] and BOX[2] <= lo <= BOX[3] for la, lo in ll):
            raise SystemExit(f'{pid}: a point outside Southern California')
        if not simple(ll):
            raise SystemExit(f'{pid}: the line crosses itself')
        # rings: the inside is shallower (shoreward); the mainland path, listed north to south, has the land on its left
        shore = ('left' if signed_area(ll) > 0 else 'right') if closed else 'left'
        pieces.append({'id': pid, 'name': name, 'cfr': f'50 CFR 660.72({letter}) points {pts[0][0]}-{pts[-1][0]}',
                       'closed': closed, 'shoreward': shore, 'pts': ll})
    segs = sum(len(p['pts']) - 1 for p in pieces)
    if len(pieces) != 8 or segs != 155:
        raise SystemExit(f'expected 8 pieces and 155 segments, got {len(pieces)} and {segs}')
    check_rules(RULES, {'rca50'})
    return {
        'revision': REVISION,
        'about': 'Rockfish depth limit overlay (plans/rockfish-layer.md), made by pipeline/rockfish_line.py. Not the official text: '
                 'check CDFW before fishing.',
        'coverage': {'name': 'Southern California U.S. waters, Point Conception (34°27′ N) to the Mexico border',
                     'north': 34.45, 'south': 31.5, 'west': -121.5, 'east': -117.0},
        'exempt': 'Shore anglers and spear divers are exempt.',
        'groups': GROUPS, 'groupsShort': GROUPS_SHORT, 'allGroups': ALL_GROUPS,
        'lines': [{'id': 'rca50', 'name': '50-fathom line (Rockfish Conservation Area boundary)',
                   'source': {'title': '50 CFR 660.72', 'url': ECFR_PAGE, 'ecfrDate': ECFR_DATE, 'verifiedOn': VERIFIED,
                              'copy': f'pipeline/sources/ecfr-50cfr660.72-{ECFR_DATE}.xml'},
                   'pieces': pieces}],
        'rules': RULES,
    }


def write(d, out=OUT):
    txt = json.dumps(d, ensure_ascii=False, indent=1)
    # each piece's points on one line
    txt = re.sub(r'"pts": \[\s*(.*?)\s*\]\n(\s*)\}', lambda m: '"pts": ' + json.dumps([[la, lo] for la, lo in
                 json.loads('[' + m.group(1) + ']')], separators=(',', ':')) + '\n' + m.group(2) + '}', txt, flags=re.S)
    json.loads(txt)
    with open(out, 'w', encoding='utf-8', newline='') as f:
        f.write(txt + '\n')


def fetch(date):
    sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
    import polite
    url = f'https://www.ecfr.gov/api/versioner/v1/full/{date}/title-50.xml?part=660&section=660.72'
    req = urllib.request.Request(url, headers={'User-Agent': polite.UA, 'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        if r.headers.get('Content-Encoding') == 'gzip':
            raw = gzip.decompress(raw)
    path = os.path.join(SRC_DIR, f'ecfr-50cfr660.72-{date}.xml')
    with open(path, 'wb') as f:
        f.write(raw)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fetch', metavar='DATE', help="an eCFR date (YYYY-MM-DD) to fetch first; set ECFR_DATE to it after checking")
    ap.add_argument('--out', default=OUT, help='where to write (default web/data/rockfish.json; the test regenerates into a temp file)')
    a = ap.parse_args()
    src = fetch(a.fetch) if a.fetch else os.path.join(SRC_DIR, f'ecfr-50cfr660.72-{ECFR_DATE}.xml')
    with open(src, encoding='utf-8') as f:
        d = build(f.read())
    write(d, a.out)
    p = d['lines'][0]['pieces']
    print(f'{a.out}: {len(p)} pieces, {sum(len(x["pts"]) - 1 for x in p)} segments, {len(d["rules"])} rules')


if __name__ == '__main__':
    main()
