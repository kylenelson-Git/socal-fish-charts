"""Tell Kyle when ocean data stops (Dec 23, 2026; requirement in the spec, "Tell Kyle when ocean data stops"; plans/data-watch.md).

  A. healthy data: every source counts as working, nothing is said
  B. each source speaks past its limit and not before it
  C. one cause, one message: the site, the chart and the radar don't set off the ones that follow from them
  D. a file that can't be read, or a time that can't be right, changes nothing
  E. one message when a problem starts, one when it's over, 24 hours of working in between; closed by hand stays quiet
  F. only the check's own issues are believed
  G. the words: what stopped, what people see, what happens next and when, what to do; Pacific times; nothing but our own words
  H. the run against a fake GitHub: what is sent, and what fails the run
  I. the workflow: off unless the switch is 1, no new schedule, the timer check as it was when off
No network: the site and GitHub are fakes. python3 tools/test_data_watch.py
"""
import contextlib, copy, datetime as dt, io, json, os, re, sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import watch

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-900:]))
    if not ok: fails.append(name)

NOW = dt.datetime(2026, 12, 24, 3, 15, tzinfo=dt.timezone.utc)
ago = lambda h, now=NOW: (now - dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%MZ')
day_ago = lambda h: (NOW - dt.timedelta(hours=h)).strftime('%Y-%m-%d')

def good(now=NOW):
    """What the live site publishes on an ordinary evening (shapes as on Dec 24, 2026)."""
    a = lambda h: ago(h, now)
    run = (now - dt.timedelta(hours=24)).strftime('%Y-%m-%dT%HZ')   # the ocean model's: one a day
    feed = lambda g, last: {'good': a(g), 'fails': 0, 'unknownSince': None, 'last': a(last).replace('Z', ':00Z')}
    return {
        'stamps': {'v': 1, 'built': a(.2), 'lane': 'quick', 'by': 'timer', 'lanes': {'quick': a(.2), 'hourly': a(.8), 'full': a(1)}, 'timer': a(.2), 'sat': {},
                   'feeds': {'buoys': a(.6), 'radar': a(3), 'model': run, 'wind': (now - dt.timedelta(hours=.6)).isoformat(timespec='seconds'), 'storms': a(1), 'bait': a(1), 'landings': a(1),
                             'curfc': a(3), 'baja': (now - dt.timedelta(hours=60)).strftime('%Y-%m-%d'), 'chart': a(1), 'chart_day': '2026-12-22'}},
        'status': {'checked': a(1), 'built': True, 'heads': [], 'wind': {'built': a(1)},
                   'feeds': {'m_l3s': feed(1, 40), 'm_mur': feed(1, 43), 'm_buoy': feed(1, 1), 'm_S3A': feed(1, 60), 'm_S3B': feed(1, 60), 'olci_S3A': feed(1, 60), 'olci_S3B': feed(1, 60),
                             'v_N20': {'stale': True, 'good': a(28), 'last': '2026-12-10T19:40:21Z'}, 'v_N21': feed(1, 31), 'v_AQ': feed(1, 40)}},
        'currents': {'v': 1, 'grids': [{'name': '2 km', 'nowEnd': a(3)}, {'name': '6 km', 'nowEnd': a(4)}, {'name': 'model', 'model': True, 'run': run, 'nowEnd': a(3)},
                                       {'name': 'model 50 ft', 'model': True, 'depthFt': 50, 'run': run, 'nowEnd': a(3)}]},
        'kelp': {'v': 1, 'built': a(64)}}

def bad(f, now=NOW): return set(watch.assess(now, f)[0])

# ---- A
b, ok = watch.assess(NOW, good())
check('A1. an ordinary evening: no problem', b == {}, b)
check('A2. and every source counts as working', ok == set(watch.SOURCES), set(watch.SOURCES) ^ ok)

# ---- B. each limit, just under and just over
def setp(f, path, v):
    d = f
    for k in path[:-1]: d = d[k]
    d[path[-1]] = v
def edge(name, key, h, *paths, only=True, iso=lambda h: ago(h), pre=None):
    for hh, want in ((h - .2, False), (h + .2, True)):
        f = good()
        if pre: pre(f)
        for p in paths: setp(f, p, iso(hh))
        got = bad(f)
        check(f'B. {name}: {"speaks" if want else "quiet"} at {hh:g} hours', (key in got) == want and (not only or got <= {key}), got)
F = lambda n, k: ('status', 'feeds', n, k)
S = lambda k: ('stamps', 'feeds', k)
edge('the whole site', 'site', 5, ('stamps', 'built'))
edge('the data timer', 'timer', 4, ('stamps', 'timer'))
edge('the temperature chart', 'chart', 9, S('chart'))
rel = lambda h: ago(h + 1)   # a kept copy's age is counted when the build looked (an hour ago in these files)
edge('the sharp map, copy', 'sharp', 24, F('m_l3s', 'good'), iso=rel)
edge('the sharp map, newest day', 'sharp', 84, F('m_l3s', 'last'), iso=rel)
edge('the blend, copy', 'blend', 24, F('m_mur', 'good'), iso=rel)
edge('the blend, newest day', 'blend', 84, F('m_mur', 'last'), iso=rel)
edge('the chart\'s buoys', 'tuning', 6, F('m_buoy', 'good'), iso=rel)
edge('the chart\'s buoys, newest reading', 'tuning', 6, F('m_buoy', 'last'), iso=rel)
for one in ('m_S3A', 'm_S3B', 'olci_S3A', 'olci_S3B'): edge(f'water color, one of its four files ({one})', 'color', 24, F(one, 'good'), iso=rel)
edge('water color, newest look', 'color', 120, *[F(n, 'last') for n in ('m_S3A', 'm_S3B', 'olci_S3A', 'olci_S3B')], iso=rel)
f = good(); setp(f, F('m_S3A', 'last'), ago(200))
check('B. water color: one satellite old, the other fresh, is an ordinary cloudy week', bad(f) == set(), bad(f))
edge('radar, 2 km', 'radar2', 12, ('currents', 'grids', 0, 'nowEnd'))
edge('radar, 6 km', 'radar6', 12, ('currents', 'grids', 1, 'nowEnd'))
f = good(); del f['currents']['grids'][1]
check('B. a radar grid left out of the file speaks at once', bad(f) == {'radar6'}, bad(f))
edge('the ocean model', 'model', 54, ('currents', 'grids', 2, 'run'))
f = good(); f['currents']['grids'] = [g for g in f['currents']['grids'] if not g.get('model')]
check('B. the ocean model left out speaks', bad(f) == {'model'}, bad(f))
edge('the current forecast', 'curfc', 12, S('curfc'))
edge('wind and seas', 'wind', 12, S('wind'))
edge('buoy and shore readings', 'buoys', 6, S('buoys'))
edge('the hurricane check', 'storms', 6, S('storms'))
edge('the bait report', 'bait', 24, S('bait'))
edge('the fish counts', 'counts', 24, S('landings'))
f = good(); f['stamps']['feeds']['baja'] = day_ago(100)
check('B. Baja: a newest day over 84 hours old speaks', bad(f) == {'baja'}, bad(f))
f = good(); f['stamps']['feeds']['baja'] = '2026-12-21'   # noon UTC on the 21st: 63 hours
check('B. Baja: Dec 21\'s map on the evening of Dec 23 is ordinary', bad(f) == set(), bad(f))
for hh, want in ((23.5, set()), (24.5, {'baja'})):   # noon UTC on the 21st is 83.5, then 84.5 hours back
    t = dt.datetime(2026, 12, 24, tzinfo=dt.timezone.utc) + dt.timedelta(hours=hh); f = good(t); f['stamps']['feeds']['baja'] = '2026-12-21'
    check(f'B. Baja at {hh + 60:g} hours: {"speaks" if want else "quiet"}', bad(f, t) == want, bad(f, t))
edge('kelp', 'kelp', 240, ('kelp', 'built'))
for k in ('wind', 'storms', 'bait', 'landings', 'curfc', 'baja', 'buoys'):
    f = good(); del f['stamps']['feeds'][k]
    check(f'B. {k}: left out of the site speaks at once', bad(f) == {{'landings': 'counts'}.get(k, k)}, bad(f))
f = good(); f['status']['feeds']['m_l3s'].update(fails=16, unknownSince=ago(20), via='NASA', error='404')
check('B. NASA\'s copy standing in for the sharp map: people see the same map, so nothing is said', bad(f) == set(), bad(f))
f = good(); f['status']['feeds']['v_N20']['good'] = ago(500)
check('B. NOAA-20 only fills cloud gaps: nothing is said about it', bad(f) == set(), bad(f))

# ---- C
f = good(); f['stamps']['built'] = ago(6); f['stamps']['timer'] = ago(6)
for k in ('buoys', 'storms', 'wind'): f['stamps']['feeds'][k] = ago(14)
b, ok = watch.assess(NOW, f)
check('C1. the site stopped: that alone is said, and nothing else is judged', set(b) == {'site'} and ok == set(), (b, ok))
f = good(); f['currents']['grids'][0]['nowEnd'] = f['currents']['grids'][1]['nowEnd'] = f['stamps']['feeds']['curfc'] = ago(20)
b, ok = watch.assess(NOW, f)
check('C2. radar down: the forecast made from it isn\'t a second problem, nor counted as working', set(b) == {'radar2', 'radar6'} and 'curfc' not in ok, (b, ok))
f = good(); f['status']['built'] = False; f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_mur']['good'] = ago(80)
b, ok = watch.assess(NOW, f)
check('C3. the blend\'s copy ran out, so the chart can\'t be built: one problem', set(b) == {'blend'} and 'chart' not in ok, (b, ok))
f = good(); f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_mur']['good'] = ago(30)
check('C4. the blend is late but its copy is still good: a chart that isn\'t built has another cause, so both are said', bad(f) == {'chart', 'blend'}, bad(f))
f = good(); f['status']['checked'] = ago(12); f['stamps']['feeds']['chart'] = ago(12)
for n in ('m_l3s', 'm_mur', 'm_buoy'): f['status']['feeds'][n]['good'] = ago(12)
b, ok = watch.assess(NOW, f)
check('C5. no full build for 12 hours: the chart is said, the satellites aren\'t judged on the old list', set(b) == {'chart'} and not ok & {'sharp', 'blend', 'tuning', 'color'}, (b, ok))

# ---- D
for name in ('status', 'currents', 'kelp'):
    f = good(); f[name] = None
    b, ok = watch.assess(NOW, f)
    lost = {'status': {'sharp', 'blend', 'tuning', 'color'}, 'currents': {'radar2', 'radar6', 'model'}, 'kelp': {'kelp'}}[name]
    check(f'D1. {name}.json unreadable: its sources are neither a problem nor working', b == {} and ok >= set(watch.SOURCES) - lost - {'curfc'} and not ok & lost, (b, ok))
f = good(); f['stamps'] = None
b, ok = watch.assess(NOW, f)
check('D2. the stamp file unreadable after every try: the site is the problem', set(b) == {'site'} and ok == set(), (b, ok))
f = good(); f['stamps']['feeds'].update(wind='soon', storms=ago(-9), bait=7); f['status']['feeds']['m_mur']['good'] = None; f['currents']['grids'][0]['nowEnd'] = 'x'
b, ok = watch.assess(NOW, f)
check('D3. a time that can\'t be read, or is hours ahead, is not a problem and not working', b == {} and not ok & {'wind', 'storms', 'bait', 'blend', 'radar2'}, (b, ok))
for junk in ([], 3, 'x', {'v': 1}, {'feeds': 4}, {'grids': 'no'}, {'grids': [3, None]}, {'v': 1, 'lanes': {}, 'feeds': [1]}):
    try: watch.assess(NOW, {k: junk for k in ('stamps', 'status', 'currents', 'kelp')}); watch.assess(NOW, {**good(), 'status': junk, 'currents': junk, 'kelp': junk}); r = True
    except Exception as e: r = repr(e)  # noqa: BLE001
    check(f'D4. junk in the files doesn\'t stop the check ({json.dumps(junk)[:30]})', r is True, r)
f = good(); del f['status']['feeds']['m_l3s']
b, ok = watch.assess(NOW, f)
check('D5. a satellite missing from the list isn\'t judged', b == {} and 'sharp' not in ok, (b, ok))

# ---- a small GitHub, and a clock
class Hub:
    def __init__(self): self.issues, self.mail, self.calls = [], [], []
    def __call__(self, method, path, body=None):
        self.calls.append((method, path))
        if method == 'GET':
            return copy.deepcopy(sorted(self.issues, key=lambda i: -i['number']))
        if method == 'POST':
            i = {'number': len(self.issues) + 1, 'state': 'open', 'user': {'login': 'github-actions[bot]', 'type': 'Bot'}, **body}
            self.issues.append(i); self.mail.append(('new', i['number'], i['title'])); return copy.deepcopy(i)
        i = next(x for x in self.issues if path.endswith(f'/issues/{x["number"]}'))
        if body.get('state') == 'closed' and i['state'] == 'open': self.mail.append(('over', i['number'], i['title']))
        i.update(body); return copy.deepcopy(i)
def turn(hub, now, files):
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = watch.tell(now, files, hub, 'kylenelson-Git/socal-fish-charts', 'kylenelson-Git')
    return rc, o.getvalue()
def later(hours): return NOW + dt.timedelta(hours=hours)
def wind_out(now, h=13):
    f = good(now); f['stamps']['feeds']['wind'] = ago(h, now); return f

# ---- E
hub = Hub()
for k in range(0, 30, 3): turn(hub, later(k), wind_out(later(k), 13 + k))
check('E1. thirty hours of one problem, checked every 3 hours: one message', [m[0] for m in hub.mail] == ['new'], hub.mail)
check('E2. it goes to Kyle', hub.issues[0]['assignees'] == ['kylenelson-Git'], hub.issues[0])
for k in (30, 33): turn(hub, later(k), good(later(k)))
turn(hub, later(36), wind_out(later(36)))
for k in range(39, 63, 3): turn(hub, later(k), good(later(k)))
check('E3. back for 6 hours, gone again, back for 21: still the one problem, nothing more said', len(hub.mail) == 1 and hub.issues[0]['state'] == 'open', hub.mail)
turn(hub, later(63), good(later(63)))
check('E4. 24 hours of working: one message that it\'s over', [m[0] for m in hub.mail] == ['new', 'over'], hub.mail)
check('E5. and the issue says since when', 'Working again since' in hub.issues[0]['body'], hub.issues[0]['body'])
n = len([c for c in hub.calls if c[0] != 'GET'])
for k in (66, 69): turn(hub, later(k), good(later(k)))
check('E6. all well after that: nothing is written', len([c for c in hub.calls if c[0] != 'GET']) == n, hub.calls)
turn(hub, later(90), wind_out(later(90)))
check('E7. a new stop after that is a new problem', [m[0] for m in hub.mail] == ['new', 'over', 'new'], hub.mail)

hub = Hub(); f = wind_out(NOW); f['stamps']['feeds']['storms'] = ago(7); f['stamps']['feeds']['bait'] = ago(25)
turn(hub, NOW, f)
check('E8. three problems in one check share one message that names them all', len(hub.mail) == 1 and all(w in hub.issues[0]['body'] for w in ('wind and seas', 'urricane', 'ait')), hub.issues)
g2 = lambda k: {**good(later(k)), 'stamps': {**good(later(k))['stamps'], 'feeds': {**good(later(k))['stamps']['feeds'], 'bait': ago(25 + k, later(k) - dt.timedelta(hours=k))}}}
for k in range(3, 33, 3): turn(hub, later(k), g2(k))
check('E9. two of the three fixed: it stays open for the third', len(hub.mail) == 1 and hub.issues[0]['state'] == 'open', hub.mail)
for k in range(33, 63, 3): turn(hub, later(k), good(later(k)))
check('E10. all three fixed: over, once', [m[0] for m in hub.mail] == ['new', 'over'], hub.mail)

hub = Hub(); turn(hub, NOW, wind_out(NOW)); hub.issues[0]['state'] = 'closed'
for k in range(3, 30, 3): turn(hub, later(k), wind_out(later(k), 13 + k))
check('E11. Kyle closes it while it lasts: quiet', len(hub.mail) == 1, hub.mail)
for k in range(30, 60, 3): turn(hub, later(k), good(later(k)))
check('E12. fixed after that: still quiet, and not reopened', len(hub.mail) == 1 and hub.issues[0]['state'] == 'closed', hub.mail)
turn(hub, later(63), wind_out(later(63)))
check('E13. the next stop speaks again', len(hub.mail) == 2, hub.mail)

hub = Hub(); turn(hub, NOW, wind_out(NOW))
for k in range(3, 40, 3):
    f = good(later(k)); f['stamps']['feeds']['wind'] = 'unreadable'; turn(hub, later(k), f)
check('E14. a source that can\'t be judged is never counted as fixed', len(hub.mail) == 1 and '"ok":null' in hub.issues[0]['body'].replace(' ', ''), hub.issues[0]['body'][-300:])
hub = Hub(); f = good(); f['status']['feeds']['olci_S3A']['good'] = ago(30); turn(hub, NOW, f)
for k in range(3, 12, 3):
    f = good(later(k)); f['stamps']['built'] = ago(6, later(k)); turn(hub, later(k), f)
check('E15. the site stops during another problem: one more message, the first untouched', [m[0] for m in hub.mail] == ['new', 'new'] and hub.issues[0]['state'] == 'open', hub.mail)

# ---- F
hub = Hub(); mark = '<!-- data-watch v1 {"wind":{"since":null,"ok":null,"done":false}} -->'
hub.issues = [{'number': 1, 'state': 'open', 'title': 'x', 'body': mark, 'user': {'login': 'someone', 'type': 'User'}},
              {'number': 2, 'state': 'open', 'title': 'x', 'body': mark, 'user': {'login': 'github-actions[bot]', 'type': 'Bot'}, 'pull_request': {}},
              {'number': 3, 'state': 'open', 'title': 'x', 'body': 'no mark', 'user': {'login': 'github-actions[bot]', 'type': 'Bot'}},
              {'number': 4, 'state': 'open', 'title': 'x', 'body': '<!-- data-watch v1 {"wind": 3, "nonsense": {}} -->', 'user': {'login': 'github-actions[bot]', 'type': 'Bot'}},
              {'number': 5, 'state': 'open', 'title': 'x', 'body': None, 'user': None}]
before = copy.deepcopy(hub.issues); turn(hub, NOW, wind_out(NOW))
check('F1. a stranger\'s issue, a pull request or a broken mark can\'t keep the check quiet', [m[0] for m in hub.mail] == ['new'], hub.mail)
check('F2. and none of them is changed', hub.issues[:5] == before, hub.issues[:5])

# ---- G
seen = {}
for key, s in watch.SOURCES.items():
    hub = Hub(); body = watch.words([key], {key: NOW - dt.timedelta(hours=26)}, NOW); title = watch.title([key], {key: NOW - dt.timedelta(hours=26)})
    seen[key] = (title, body)
    check(f'G1. {key}: the message has the four parts', all(h in body for h in ('**What stopped:**', '**What people see now:**', '**What happens next:**', '**What to do:**')), body)
    check(f'G2. {key}: the title is short and says it', 15 < len(title) <= 90, title)
allt = '\n'.join(a + '\n' + b_ for a, b_ in seen.values())
check('G3. Pacific time with the day: 26 hours before 7:15 PM on Wed Dec 23 is Tue Dec 22, 5:15 PM', 'Tue Dec 22, 5:15 PM' in seen['wind'][1], seen['wind'][1])
check('G4. the date the copy runs out is worked out: 72 hours after Tue Dec 22, 5:15 PM', 'Fri Dec 25, 5:15 PM' in seen['color'][1], seen['color'][1])
b_ = watch.words(['radar6'], {'radar6': None}, NOW)
check('G5. already gone: no date is made up', 'None' not in b_ and 'missing' in b_, b_)
b_ = watch.words(['radar6'], {'radar6': NOW - dt.timedelta(hours=60)}, NOW)
check('G6. a date that has passed is said as passed', 'ran out' in b_ or 'already' in b_, b_)
check('G7. none of the words the app avoids, no @ that GitHub would turn into a notice, no raw server text', not re.search(r'\b(no-go|go fishing|safe)\b|@|http://|erddap|404', allt, re.I), re.findall(r'\b(no-go|go fishing|safe)\b|@|http://|erddap|404', allt, re.I))
check('G8. no old product name', not re.search(r'\bscb\b', allt, re.I))

# ---- H
hub = Hub(); rc, out = turn(hub, NOW, good())
check('H1. all well: exit 0, one look at GitHub, nothing written', rc == 0 and [c[0] for c in hub.calls] == ['GET'], (rc, hub.calls))
check('H2. the log lists every source', all(s['name'] in out for s in watch.SOURCES.values()), out)
check('H2b. nothing it writes for a missing source reads oddly', all('missing' in watch.title([k], {k: None}) or k == 'site' for k in watch.SOURCES) and "can't be read" in watch.title(['site'], {'site': None}), watch.title(['site'], {'site': None}))
def broken(method, path, body=None): raise OSError('GitHub is down')
rc, out = turn(broken, NOW, wind_out(NOW))
check('H3. GitHub refuses the message: the run fails, so its own email goes out, and the log names the problem', rc == 1 and '::error::' in out and 'wind and seas' in out, (rc, out))
rc, out = turn(broken, NOW, good())
check('H4. GitHub down and nothing to say: a line in the log, not a failure', rc == 0 and '::warning::' in out, (rc, out))
hub = Hub(); real = hub.__call__
def half(method, path, body=None):
    if method == 'POST': raise OSError('no')
    return real(method, path, body)
rc, out = turn(half, NOW, wind_out(NOW)); rc2, _ = turn(hub, later(3), wind_out(later(3)))
check('H5. a message that couldn\'t be sent is sent by the next check', rc == 1 and rc2 == 0 and len(hub.mail) == 1, (rc, rc2, hub.mail))
asked = []
def getter(url, **kw):
    asked.append(url); n = re.search(r'/data/(\w+)\.json', url).group(1); return 200, json.dumps(good()[n]).encode()
files = watch.fetch('https://example.test/app/', getter, NOW)
check('H6. it reads four files from our own site and nothing else', sorted(re.search(r'/data/(\w+)\.json', u).group(1) for u in asked) == ['currents', 'kelp', 'stamps', 'status'] and all(u.startswith('https://example.test/app/data/') for u in asked), asked)
check('H7. and they come through whole', files == good(), files)
files = watch.fetch('https://example.test/app/', lambda u, **kw: (200, b'<html>') if 'status' in u else (None, b''), NOW, pause=lambda s: None)
check('H8. a page that isn\'t JSON, or no answer, is None', all(v is None for v in files.values()), files)
tries = []
def flaky(url, **kw):
    if 'stamps' in url:
        tries.append(1)
        if len(tries) < 3: return None, b''
    return getter(url)
files = watch.fetch('https://example.test/app/', flaky, NOW, pause=lambda s: None)
check('H9. the stamp file is asked again over several minutes before the site is called stopped', files['stamps'] == good()['stamps'] and len(tries) == 3 and sum(watch.WAITS) >= 300, (tries, watch.WAITS))
hub = Hub()
with contextlib.redirect_stdout(io.StringIO()): rc = watch.trial(hub, 'kylenelson-Git/socal-fish-charts', 'kylenelson-Git', NOW, pause=lambda s: None)
check('H10. the trial message: one test issue, opened and closed, clearly a test', rc == 0 and [m[0] for m in hub.mail] == ['new', 'over'] and 'test' in hub.issues[0]['title'].lower(), hub.mail)
turn(hub, later(3), good(later(3)))
check('H11. the check leaves it alone afterwards', len(hub.mail) == 2, hub.mail)

# ---- I
w = open(os.path.join(ROOT, '.github', 'workflows', 'data-timer-check.yml')).read()
old, _, new = w.partition('\n  watch:\n')
check('I1. no new schedule: the timer check\'s one', re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', w, re.M) == ['13 */3 * * *'], w)
check('I2. the new check runs only with the switch at 1', "if: vars.SFC_DATA_ALERTS == '1'" in new, new)
check('I3. the timer check as it was unless the switch is 1', "if: vars.SFC_DATA_ALERTS != '1'" in old and 'python3 pipeline/lanes.py timer-check' in old, old)
check('I4. only the new check may write issues, and it may write nothing else', 'issues: write' in new and 'issues: write' not in old and re.findall(r'(\w+): write', w) == ['issues'], w)
check('I5. it gets the two scripts and no secret of ours', 'pipeline/watch.py' in new and 'pipeline/lanes.py' in new and 'secrets.' not in w, new)
check('I6. the trial is by hand only', re.search(r'trial:', old) and "github.event_name == 'workflow_dispatch'" in new, w)
check('I7. checks never overlap or get cut off half way', 'cancel-in-progress: false' in w, w)
print('ALL PASS' if not fails else f'FAILS: {fails}')
sys.exit(1 if fails else 0)
