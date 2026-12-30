"""Tell Kyle when ocean data stops (Dec 23, 2026; requirement in the spec, "Tell Kyle when ocean data stops"; plans/data-watch.md).

  A. healthy data: every source counts as working, nothing is said
  B. each source speaks past its limit and not before it
  C. one cause, one message: the site, the chart and the radar don't set off the ones that follow from them
  D. a file that can't be read, or a time that can't be right, changes nothing
  E. (a new problem gets a second look 75 minutes later first) one message when a problem starts, one when it's over, 24 hours of working in between; closed by hand stays quiet
  F. only the check's own issues are believed
  G. the words: what stopped, what people see, what happens next and when, what to do; Pacific times; nothing but our own words
  H. the run against a fake GitHub: what is sent, and what fails the run
  J. the paid app's private copy: a message once saving it has failed twice in a row ("Ocean data only for people who paid", criterion 15)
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

def counts(now, days=0, stale=(), built=1, **more):
    """landings.json: built `built` hours ago, its newest count `days` days back (San Diego's day), the sites in `stale` not read."""
    d = lambda n: (now.astimezone(watch.LA).date() - dt.timedelta(days=n)).isoformat()
    return {'v': 1, 'built': (now - dt.timedelta(hours=built)).isoformat(timespec='seconds'), 'srcs': [{'id': i, 'name': i, **({'stale': True} if i in stale else {})} for i in ('sd', 'socal')],
            'trips': [{'d': d(days + n), 'l': 'x', 'b': 'A boat', 't': '', 'a': 20, 'f': []} for n in (1, 0, 2)], **more}

def good(now=NOW):
    """What the live site publishes on an ordinary evening (shapes as on Dec 24, 2026)."""
    a = lambda h: ago(h, now)
    run = (now - dt.timedelta(hours=24)).strftime('%Y-%m-%dT%HZ')   # the ocean model's: one a day
    feed = lambda g, last: {'good': a(g), 'fails': 0, 'unknownSince': None, 'last': a(last).replace('Z', ':00Z')}
    return {
        'stamps': {'v': 1, 'built': a(.2), 'lane': 'quick', 'by': 'timer', 'lanes': {'quick': a(.2), 'hourly': a(.8), 'full': a(1)}, 'timer': a(.2), 'sat': {},
                   'feeds': {'buoys': a(.6), 'radar': a(3), 'model': run, 'wind': (now - dt.timedelta(hours=.6)).isoformat(timespec='seconds'), 'storms': a(1), 'bait': a(1), 'landings': a(1),
                             'curfc': a(3), 'baja': (now - dt.timedelta(hours=40)).strftime('%Y-%m-%d'), 'chart': a(1), 'chart_day': '2026-12-22'}},
        'status': {'checked': a(1), 'built': True, 'heads': [], 'wind': {'built': a(1)},
                   'feeds': {'m_l3s': feed(1, 40), 'm_mur': feed(1, 43), 'm_buoy': feed(1, 1), 'm_S3A': feed(1, 60), 'm_S3B': feed(1, 60), 'olci_S3A': feed(1, 60), 'olci_S3B': feed(1, 60),
                             'v_N20': {'stale': True, 'good': a(28), 'last': '2026-12-10T19:40:21Z'}, 'v_N21': feed(1, 31), 'v_AQ': feed(1, 40)}},
        'currents': {'v': 1, 'grids': [{'name': '2 km', 'nowEnd': a(3)}, {'name': '6 km', 'nowEnd': a(4)}, {'name': 'model', 'model': True, 'run': run, 'nowEnd': a(3)},
                                       {'name': 'model 50 ft', 'model': True, 'depthFt': 50, 'run': run, 'nowEnd': a(3)}]},
        'now': {'v': 1, 'built': a(.6), 'stations': [{'id': str(i), **({'waveT': a(1.5)} if i < 21 else {}), **({'windT': a(1)} if i > 5 else {}), 'waterT': a(1)} for i in range(24)]
                + [{'id': 'dead', 'waveT': a(90), 'windT': a(90), 'waterT': a(90)}]},
        'landings': counts(now),
        'kelp': {'v': 1, 'built': a(64)},
        'saves': [{'ok': True, 'at': a(.1)}]}   # the private copy's last saves, newest first (GitHub's own list of runs)

def bad(f, now=NOW): return set(watch.assess(now, f)[0])
def two(now, f): return watch.assess(now, f)[:2]

# ---- A
b, ok = two(NOW, good())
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
BOTH = ('sd', 'socal')
def fish(now=NOW, **kw): return {**good(now), 'landings': counts(now, **kw)}
pt = lambda d, h, m=0: dt.datetime(2026, 12, d, h, m, tzinfo=watch.LA).astimezone(dt.timezone.utc)
# the night it was missed: both sites refused from Sat Dec 26, 7:30 PM, while each build stamped the file as new
for t, days, want in ((pt(26, 21), 0, False), (pt(27, 23), 1, False), (pt(28, 1), 2, True), (pt(29, 9), 3, True)):
    got = watch.assess(t, fish(t, days=days, stale=BOTH)); check(f'B. fish counts, both sites refusing: {"speaks" if want else "quiet"} on {watch.say(t)}', set(got[0]) == ({'counts'} if want else set()), got[0])
    if want: check('B. and it counts from the end of the newest day with counts', got[0].get('counts') == pt(26, 23, 59) and got[2].get('counts', ('',))[0] == 'refused' and 'counts' not in got[1], got)
    else: check('B. and before that it isn\'t called working either, so an open message can\'t close as fixed while they refuse', 'counts' not in got[1], got[1])
f = fish(days=2, stale=('sd',)); check('B. fish counts: one site refusing while the other works is quiet', bad(f) == set(), bad(f))
f = fish(days=3); check('B. fish counts: both sites answer and boats stayed in for two days: quiet', bad(f) == set() and 'counts' in two(NOW, f)[1], bad(f))
# 96 hours past the end of the 20th falls at 11:59 PM on the 24th
for t, want in ((pt(24, 23, 30), False), (pt(25, 0, 30), True)): check(f'B. fish counts, sites answer, newest from Dec 20: {"speaks" if want else "quiet"} on {watch.say(t)}', bad(fish(t, days=4 if not want else 5), t) == ({'counts'} if want else set()), bad(fish(t, days=4 if not want else 5), t))
for y, m, d in ((2027, 3, 14), (2027, 11, 7)):   # the clocks change that day
    t = dt.datetime(y, m, d + 3, 12, tzinfo=watch.LA).astimezone(dt.timezone.utc); got = watch.assess(t, fish(t, days=3, stale=BOTH))[0]
    check(f'B. fish counts: the right day when the clocks change ({m}/{d})', 'counts' in got and watch.say(got['counts']).endswith(f' {d}, 11:59 PM'), got)
f = fish(days=6); got = watch.assess(NOW, f); check('B. fish counts: both sites answer but nothing is newer than six days: speaks', set(got[0]) == {'counts'} and got[2].get('counts', ('',))[0] == 'stalled', got)
for kw in (dict(days=9, stale=BOTH), dict(days=9, built=200), dict(days=0, built=30)):
    f = fish(paused=True, **kw); f['stamps']['feeds']['landings'] = ago(kw.get('built', 1)); b, ok = two(NOW, f)
    check(f'B. fish counts paused on purpose: quiet, and not called working either ({kw})', b == {} and 'counts' not in ok, (b, 'counts' in ok))
f = fish(paused=True); f['landings'].update(trips=[], srcs=[]); f['stamps']['feeds']['landings'] = ago(300)
check('B. paused with no counts to carry: quiet', bad(f) == set(), bad(f))
del f['stamps']['feeds']['landings']
check('B. paused with no counts to carry and no time in the stamp: quiet', bad(f) == set(), bad(f))
# on again after a pause while the sites still refuse ("held", landings.py): judged by the counts' own days, however new or old the file is
for built in (1, 300):
    f = fish(days=12, stale=BOTH, built=built, held=True); f['stamps']['feeds']['landings'] = ago(built); got = watch.assess(NOW, f); w = watch.words(['counts'], got[0], NOW, got[2])
    check(f'B. fish counts on again after 12 days, both sites refusing (file {built} hours old): speaks, from the newest counts\' own day', set(got[0]) == {'counts'} and got[2]['counts'][0] == 'refused' and got[0]['counts'] == watch.assess(NOW, fish(days=12, stale=BOTH))[0]['counts'], got)
    check(f'B. and it doesn\'t say they will leave the app (file {built} hours old)', 'until a site answers' in w and 'leave the app' not in w, w)
f = fish(days=12, held=True); got = watch.assess(NOW, f); w = watch.words(['counts'], got[0], NOW, got[2])
check('B. a site answers but its new file is refused: it doesn\'t say to wait for an answer, and points at the pages', 'At least one count site answers' in w and 'until a site answers' not in w and 'until a new file passes' in w and 'changed their pages' in w, w)
# the longer the sites refuse, the less often they're asked (landings.py): the file then says when it began and when they were last asked
def rare(now, first, last, built=1, **kw):
    f = fish(now, stale=BOTH, built=built, **kw); f['stamps']['feeds']['landings'] = ago(built, now)
    for x in f['landings']['srcs']: x.update(since=(now - dt.timedelta(hours=first)).isoformat(timespec='seconds'), tried=(now - dt.timedelta(hours=last)).isoformat(timespec='seconds'))
    return f
f = rare(NOW, 60, 25, 25, days=3); got = watch.assess(NOW, f); check('B. both refuse and the file is 25 hours old, between two daily tries: still from the newest counts\' day', got[0] == watch.assess(NOW, fish(days=3, stale=BOTH))[0] and got[2]['counts'][0] == 'refused', got)
how_ = {'counts': ('refused', '')}
check('B. two reads have failed already: no need to wait for a third', watch.newer('counts', {'counts': NOW}, f, f, how_))
f = rare(NOW, 2, 2, 2, days=3); check('B. only one read has failed: wait for another', not watch.newer('counts', {'counts': NOW}, f, f, how_))
f = fish(days=0, stale=BOTH, held=True); check('B. on again within a day, the sites refused once: quiet, and not called working', bad(f) == set() and 'counts' not in watch.assess(NOW, f)[1], bad(f))
f = fish(held=True); f['landings'].update(trips=[], srcs=[]); check('B. on again with no counts at all: missing', watch.assess(NOW, f)[0] == {'counts': None}, watch.assess(NOW, f)[0])
f = good(); f['stamps']['feeds']['baja'] = day_ago(100)
check('B. Baja: a newest day over 72 hours old speaks', bad(f) == {'baja'}, bad(f))
f = good(); f['stamps']['feeds']['baja'] = '2026-12-21'   # noon UTC on the 21st: 63 hours
check('B. Baja: Dec 21\'s map on the evening of Dec 23 is ordinary', bad(f) == set(), bad(f))
for hh, want in ((11.5, set()), (12.5, {'baja'})):   # noon UTC on the 21st is 71.5, then 72.5 hours back (check.py refuses it past 72)
    t = dt.datetime(2026, 12, 24, tzinfo=dt.timezone.utc) + dt.timedelta(hours=hh); f = good(t); f['stamps']['feeds']['baja'] = '2026-12-21'
    check(f'B. Baja at {hh + 60:g} hours: {"speaks" if want else "quiet"}', bad(f, t) == want, bad(f, t))
edge('kelp', 'kelp', 240, ('kelp', 'built'))
for k in ('wind', 'storms', 'bait', 'landings', 'curfc', 'baja', 'buoys', 'chart'):
    f = good(); del f['stamps']['feeds'][k]
    check(f'B. {k}: left out of the site speaks at once', bad(f) == {{'landings': 'counts'}.get(k, k)}, bad(f))
f = good(); f['currents'] = None; del f['stamps']['feeds']['radar'], f['stamps']['feeds']['model']
check('B. the currents file gone: that is the radar (the build drops the file without it), not the model as well', bad(f) == {'radar2', 'radar6'}, bad(f))
del f['stamps']['feeds']['curfc']
check('B. and the forecast that went with them is the same problem', bad(f) == {'radar2', 'radar6'}, bad(f))
f = good(); f['currents']['grids'][0]['nowEnd'] = f['currents']['grids'][1]['nowEnd'] = ago(20); f['currents']['grids'][2]['run'] = ago(60)
check('B. the model old on its own account is still said beside the radar', bad(f) == {'radar2', 'radar6', 'model'}, bad(f))
def few(f, kind, n, h=7):   # all but n of the stations with this kind of reading fall silent
    for x in [x for x in f['now']['stations'] if kind in x][n:]: x[kind] = ago(h)
for kind, word in (('waveT', 'waves'), ('windT', 'wind'), ('waterT', 'water temperature')):
    for n, want in ((5, set()), (4, {'buoys'})):
        f = good(); few(f, kind, n); b, ok, how = watch.assess(NOW, f)
        check(f'B. {n} stations left with {word}: {"speaks" if want else "quiet"}', set(b) == want and (not want or (f'4 with {word}' in how['buoys'][1] and 'buoys' not in ok)), (b, how))
f = good()
for k in ('waveT', 'windT', 'waterT'): few(f, k, 0, 9)
b, ok, how = watch.assess(NOW, f)
check('B. a fresh file of old readings: the buoys stopped when the newest reading was taken', set(b) == {'buoys'} and b['buoys'] == NOW - dt.timedelta(hours=9) and not how, (b, how))
f = good(); f['now']['stations'] = []
check('B. no station in the file at all speaks', bad(f) == {'buoys'}, bad(f))
for n, key in (('m_l3s', 'sharp'), ('m_mur', 'blend'), ('m_buoy', 'tuning'), ('olci_S3B', 'color')):
    f = good(); f['status']['feeds'][n] = {'good': None, 'fails': 4, 'last': None}
    check(f'B. {n}: failing with no copy at all speaks', bad(f) == {key}, bad(f))
f = good(); f['status']['feeds']['m_l3s'].update(fails=16, unknownSince=ago(20), via='NASA', error='404')
check('B. NASA\'s copy standing in for the sharp map: people see the same map, so nothing is said', bad(f) == set(), bad(f))
f = good(); f['status']['feeds']['v_N20']['good'] = ago(500)
check('B. NOAA-20 only fills cloud gaps: nothing is said about it', bad(f) == set(), bad(f))

# ---- C
f = good(); f['stamps']['built'] = ago(6); f['stamps']['timer'] = ago(6)
for k in ('buoys', 'storms', 'wind'): f['stamps']['feeds'][k] = ago(14)
b, ok = two(NOW, f)
check('C1. the site stopped: that alone is said, and nothing else is judged', set(b) == {'site'} and ok == set(), (b, ok))
f = good(); f['currents']['grids'][0]['nowEnd'] = f['currents']['grids'][1]['nowEnd'] = f['stamps']['feeds']['curfc'] = ago(20)
b, ok = two(NOW, f)
check('C2. radar down: the forecast made from it isn\'t a second problem, nor counted as working', set(b) == {'radar2', 'radar6'} and 'curfc' not in ok, (b, ok))
for h, want in ((15, {'radar6'}), (25, {'radar6', 'curfc'})):
    f = good(); f['currents']['grids'][1]['nowEnd'] = ago(40); f['stamps']['feeds']['curfc'] = ago(h)
    check(f'C2b. one radar grid out, the forecast {h} hours old: {"its own problem" if len(want) > 1 else "follows from the radar"}', bad(f) == want, bad(f))
f = good(); f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_mur'] = {'fails': 9, 'good': None}
check('C3b. the same when the blend has no copy at all', bad(f) == {'blend'}, bad(f))
f = good(); f['stamps']['feeds']['baja'] = '2026-12-19'; f['status']['feeds']['m_mur']['good'] = ago(30); b, ok = two(NOW, f)
f = good(); f['currents']['grids'] = [{**g, 'nowEnd': ago(14)} for g in f['currents']['grids'] if not g.get('model')]
check('C7. both radars late but still on the map, and no model: that is its own problem', bad(f) == {'radar2', 'radar6', 'model'}, bad(f))
f = good(); f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_l3s']['last'] = ago(175)
check('C8. nothing new in the sharp map for over 7 days, so no chart passes: one problem', bad(f) == {'sharp'}, bad(f))
f = good(); f['stamps']['feeds']['baja'] = '2026-12-19'; f['status']['feeds']['m_mur']['good'] = ago(30); b, ok = two(NOW, f)
for st in ({'fails': 9, 'good': None}, {'fails': 0, 'good': ago(1), 'last': ago(90)}):
    f['status']['feeds']['m_mur'] = st; b, ok, how = watch.assess(NOW, f)
    check(f'C6b. the blend, {"nothing new in it" if st["good"] else "no copy"}: the message still names Baja', set(b) == {'blend'} and 'Baja' in watch.words(['blend'], b, NOW, how), b)
b, ok = two(NOW, (lambda f: (f['stamps']['feeds'].update(baja='2026-12-19'), f['status']['feeds']['m_mur'].update(good=ago(30)), f)[-1])(good()))
check('C6. the Baja map comes from the blend: one problem, and the message names both', set(b) == {'blend'} and 'baja' not in ok and 'Baja' in watch.words(['blend'], b, NOW), (b, ok))
f = good(); f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_l3s']['good'] = ago(80)
check('C2c. the sharp map ran out and the chart isn\'t built: the build can do without that map, so both are said', bad(f) == {'chart', 'sharp'}, bad(f))
f = good(); f['status']['built'] = False; f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_mur']['good'] = ago(80)
b, ok = two(NOW, f)
check('C3. the blend\'s copy ran out, so the chart can\'t be built: one problem', set(b) == {'blend'} and 'chart' not in ok, (b, ok))
f = good(); f['stamps']['feeds']['chart'] = ago(12); f['status']['feeds']['m_mur']['good'] = ago(30)
check('C4. the blend is late but its copy is still good: a chart that isn\'t built has another cause, so both are said', bad(f) == {'chart', 'blend'}, bad(f))
f = good(); f['status']['checked'] = f['stamps']['lanes']['full'] = ago(12); f['stamps']['feeds']['chart'] = ago(12)
for n in ('m_l3s', 'm_mur', 'm_buoy'): f['status']['feeds'][n]['good'] = ago(12)
b, ok = two(NOW, f)
check('C5. no full build for 12 hours: the chart is said, the satellites aren\'t judged on the old list', set(b) == {'chart'} and not ok & {'sharp', 'blend', 'tuning', 'color'}, (b, ok))

# ---- D
for name in ('currents', 'now', 'kelp'):
    f = good(); f[name] = None
    b, ok = two(NOW, f)
    lost = {'currents': {'radar2', 'radar6', 'model'}, 'kelp': {'kelp'}}.get(name, set())
    check(f'D1. {name}.json unreadable: its sources are neither a problem nor working', b == {} and ok >= set(watch.SOURCES) - lost - {'curfc'} and not ok & lost, (b, ok))
SAT = {'sharp', 'blend', 'tuning', 'color'}
f = good(); f['status'] = None; b, ok = two(NOW, f)
check('D1b. the list of satellite downloads gone while full builds run: that is the problem, and the satellites aren\'t counted as working', b == {'list': None} and not ok & SAT, (b, ok))
f = good(); f['status']['checked'] = ago(10); b, ok = two(NOW, f)
check('D1c. the same when it\'s old', set(b) == {'list'} and b['list'] and not ok & SAT, (b, ok))
f['stamps']['lanes']['full'] = ago(10); b, ok = two(NOW, f)
check('D1d. no full build either: the list isn\'t blamed', b == {} and 'list' not in ok, (b, ok))
f = good(); f['stamps'] = None
b, ok = two(NOW, f)
check('D2. the stamp file unreadable after every try: the site is the problem', set(b) == {'site'} and ok == set(), (b, ok))
for x in (None, [], {}, {'srcs': 'x', 'trips': 'y'}, {'srcs': [], 'trips': [7, {'d': 5}, {'d': '2026-99-99'}, {'d': '2027-12-24'}]}, {'srcs': [{'stale': True}], 'trips': []}):
    f = good(); f['landings'] = x; f['stamps']['feeds']['landings'] = ago(30); b, ok = two(NOW, f)
    f['stamps']['feeds']['landings'] = ago(1); b2, ok2 = two(NOW, f)
    check(f'D2b. a fish count file that can\'t be read says nothing either way when its age can\'t settle it: {x}', b2 == {} and 'counts' not in ok2 and (b == {} if not x else set(b) == {'counts'}), (b, b2))
f = good(); f['stamps']['feeds'].update(wind='soon', storms=ago(-9), bait=7); f['status']['feeds']['m_mur']['good'] = None; f['currents']['grids'][0]['nowEnd'] = 'x'
b, ok = two(NOW, f)
check('D3. a time that can\'t be read, or is hours ahead, is not a problem and not working', b == {} and not ok & {'wind', 'storms', 'bait', 'blend', 'radar2'}, (b, ok))
for junk in ([], 3, 'x', {'v': 1}, {'feeds': 4}, {'grids': 'no'}, {'grids': [3, None]}, {'v': 1, 'lanes': {}, 'feeds': [1]}, {'stations': [3, {}, {'waveT': 5}]}):
    try: watch.assess(NOW, {k: junk for k in ('stamps', 'status', 'currents', 'now', 'kelp')}); watch.assess(NOW, {**good(), 'status': junk, 'currents': junk, 'now': junk, 'kelp': junk}); r = True
    except Exception as e: r = repr(e)  # noqa: BLE001
    check(f'D4. junk in the files doesn\'t stop the check ({json.dumps(junk)[:30]})', r is True, r)
f = good(); del f['status']['feeds']['m_l3s']
b, ok = two(NOW, f)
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
def turn(hub, now, files, again=None):
    with contextlib.redirect_stdout(io.StringIO()) as o:
        rc = watch.tell(now, files, hub, 'kylenelson-Git/socal-fish-charts', 'kylenelson-Git', again)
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

hub = Hub(); turn(hub, NOW, wind_out(NOW)); hub.issues[0]['body'] += '\n\nKyle: asked Claude about this'
for k in range(3, 33, 3): turn(hub, later(k), good(later(k)))
check('E16. a note typed under the message doesn\'t make the check forget it', [m[0] for m in hub.mail] == ['new', 'over'], hub.mail)

# the second look
hub = Hub(); looks = []
def then(f_): return lambda: (looks.append(1), (later(1.25), f_(later(1.25))))[1]
rc, out = turn(hub, NOW, {**good(), 'stamps': {**good()['stamps'], 'feeds': {k: v for k, v in good()['stamps']['feeds'].items() if k != 'model'}}}, then(good))
check('E17. gone at one look and back at the second, 75 minutes later: nothing is said', rc == 0 and hub.mail == [] and looks == [1], (hub.mail, looks))
turn(hub, NOW, wind_out(NOW), then(lambda t: wind_out(t, 14.25)))
check('E18. still gone at the second look: said once, with the age it has by then', len(hub.mail) == 1 and '14 hours' in hub.issues[0]['body'], (hub.mail, hub.issues))
looks.clear(); turn(hub, later(3), wind_out(later(3), 16), then(good))
check('E19. a problem already said gets no second look', looks == [], looks)
hub = Hub(); turn(hub, NOW, wind_out(NOW), then(lambda t: (lambda f: (f['stamps']['feeds'].update(bait=ago(30, t)), f)[1])(wind_out(t))))
check('E20. one that first shows at the second look waits for its own', len(hub.mail) == 1 and 'ait report' not in hub.issues[0]['body'], hub.issues)
def lanes_at(f, **k): f['stamps']['lanes'].update(k); return f
def no_model(now, **k): f = good(now); del f['stamps']['feeds']['model']; f['stamps']['lanes'].update(k); return f
def run(files, *looks_):   # one check, whose later looks are looks_, 75 minutes apart
    hub, it, used = Hub(), iter(enumerate(looks_, 1)), []
    def again(): n, f = next(it); used.append(n); return later(1.25 * n), f
    turn(hub, NOW, files, again); return hub, len(used)
A = ago(1)
hub, n = run(no_model(NOW, hourly=A, full=A), *[no_model(later(1.25 * i), hourly=A, full=A) for i in (1, 2, 3)])
check('E22. missing, and no build has tried again since: nothing is said, it waits for the next check', hub.mail == [] and n == watch.LOOKS, (hub.mail, n))
hub, n = run(no_model(NOW, hourly=A, full=A), no_model(later(1.25), hourly=A, full=A), no_model(later(2.5), hourly=ago(-2), full=A))
check('E23. missing, and still missing after a newer build: said at that look', [m[0] for m in hub.mail] == ['new'] and n == 2, (hub.mail, n))
def no_baja(now, **k): f = good(now); del f['stamps']['feeds']['baja']; f['stamps']['lanes'].update(k); return f
hub, n = run(no_baja(NOW, full=A), *[no_baja(later(1.25 * i), full=A) for i in (1, 2, 3)])
check('E24. Baja is made by full builds only: an hourly one since doesn\'t count', hub.mail == [], hub.mail)
hub, n = run(no_baja(NOW, full=A), no_baja(later(1.25), full=A), no_baja(later(2.5), full=ago(-2)))
check('E25. a full one does', [m[0] for m in hub.mail] == ['new'], hub.mail)
hub, n = run({**good(), 'stamps': None}, {**good(later(1.25)), 'stamps': None})
check('E26. a site that can\'t be read has no builds to wait for', [m[0] for m in hub.mail] == ['new'] and n == 1, (hub.mail, n))
hub = Hub(); f = good(); few(f, 'waveT', 2); turn(hub, NOW, f)
f = good(later(3)); f['now']['stations'] = [{**x, **{k: ago(9, later(3)) for k in ('waveT', 'windT', 'waterT') if k in x}} for x in f['now']['stations']]
turn(hub, later(3), f); turn(hub, later(6), {**f, **{k: good(later(6))[k] for k in ('stamps', 'saves')}})
check('E27. a few buoys missing, then all of them: one more message, once', [m[0] for m in hub.mail] == ['new', 'new'], hub.mail)
for k in range(9, 39, 3): turn(hub, later(k), good(later(k)))
check('E28. and both close when they are back', [i['state'] for i in hub.issues] == ['closed', 'closed'], hub.issues)
hub = Hub()
for k in range(0, 30, 3):
    f = good(later(k)); f['now']['stations'] = [{a_: v for a_, v in x.items() if a_ != 'waveT' or i < 2} for i, x in enumerate(f['now']['stations'])]; turn(hub, later(k), f)
check('E29. a few buoys missing for thirty hours: one message', [m[0] for m in hub.mail] == ['new'], hub.mail)
def wind_and_baja(now, h, **k): f = no_baja(now, **k); f['stamps']['feeds']['wind'] = ago(h, now); return f
hub, n = run(wind_and_baja(NOW, 13, full=A), *[wind_and_baja(later(1.25 * i), 13 + 1.25 * i, full=A) for i in (1, 2, 3)])
check('E30. one that is sure isn\'t held up by one still waiting for a build', n == 1 and [m[2] for m in hub.mail] == [watch.title(['wind'], {'wind': NOW - dt.timedelta(hours=13)})], (n, hub.mail))
hub, n = run((lambda f: (few(f, 'waveT', 2), lanes_at(f, hourly=A))[1])(good()), (lambda f: (f.update(now={'stations': []}), lanes_at(f, hourly=A, full=A, quick=ago(-1)))[1])(good(later(1.25))))
check('E31. the buoys are in every build, so a quick one counts for them', [m[0] for m in hub.mail] == ['new'] and n == 1, (n, hub.mail))
hub = Hub(); old_baja = lambda t: (lambda f: (f['stamps']['feeds'].update(baja='2026-12-19'), f)[1])(good(t))
turn(hub, NOW, old_baja(NOW)); turn(hub, later(3), good(later(3)))
for k in range(6, 60, 3): f = old_baja(later(k)); f['status']['feeds']['m_mur']['good'] = ago(30, later(k)); turn(hub, later(k), f)
turn(hub, later(60), good(later(60)))
check('E32. a time it couldn\'t be judged isn\'t counted as working', hub.issues[0]['state'] == 'open' and 'Working again' not in hub.issues[0]['body'], hub.issues[0])
hub, n = run(no_model(NOW, hourly=A, full=A), no_model(later(1.25), hourly=A, full=ago(-1)))
check('E33. a full build makes the hourly sources too, so it counts', [m[0] for m in hub.mail] == ['new'] and n == 1, (n, hub.mail))
check('E21. the second look is over an hour later: past the next hourly build', watch.AGAIN_S >= 70 * 60, watch.AGAIN_S)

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
check('G6b. and once it is close, the date to come is said', 'If nothing new comes by' in watch.words(['radar6'], {'radar6': NOW - dt.timedelta(hours=13)}, NOW))
for k in watch.SOURCES:
    b_ = watch.words([k], {k: None}, NOW); sees = re.search(r'see now:\*\* (.*)', b_).group(1)
    check(f'G9. {k}, missing: it doesn\'t claim a last copy is showing unless one is', 'None' not in b_ and ('last good copy' not in b_ and 'marked old' not in b_) and len(sees) > 10, b_)
both = {'radar2': NOW - dt.timedelta(hours=13), 'radar6': NOW - dt.timedelta(hours=14)}
check('G10. both radar grids out: every current goes with them, and it says so', all('all currents leave the map' in p for p in watch.words(['radar2', 'radar6'], both, NOW).split('###')[1:]))
early = {'radar2': NOW - dt.timedelta(hours=13), 'radar6': NOW - dt.timedelta(hours=40)}
b_ = watch.words(['radar6'], early, NOW)
check('G10b. of two radar grids out, the older one\'s date is only its own', 'by ' + watch.say(early['radar6'] + dt.timedelta(hours=48)) + ', that grid leaves the map' in b_, b_)
check('G10c. storms missing: what the app really shows', 'National Hurricane Center' in watch.words(['storms'], {'storms': None}, NOW).split('happens next')[0])
for k, n, h in (('sharp', 'm_l3s', 90), ('blend', 'm_mur', 90), ('tuning', 'm_buoy', 8)):
    f = good(); f['status']['feeds'][n]['last'] = ago(h); b, ok, how = watch.assess(NOW, f)
    check(f'G12b. {k}, nothing new in it: the advice points to no date it doesn\'t give', 'that date' not in watch.words([k], b, NOW, how), watch.words([k], b, NOW, how))
gone2 = {'radar2': None, 'radar6': None}
check('G10d. both missing outright: it says the model and the forecast went too', all('all currents leave the map' in p for p in watch.words(['radar2', 'radar6'], gone2, NOW).split('###')[1:]))
check('G11. one out: the others fill in', 'fill in' in watch.words(['radar6'], {'radar6': both['radar6']}, NOW))
f = good(); f['status']['feeds']['m_mur']['last'] = ago(90); b, ok, how = watch.assess(NOW, f); b_ = watch.words(['blend'], b, NOW, how)
check('G12. it downloads but holds nothing new: said that way, with no date for a copy running out', 'hold nothing newer than' in b_ and 'If nothing new comes by' not in b_ and 'ran out' not in b_, b_)
for kw, word in ((dict(days=2, stale=BOTH), 'Neither count site could be read'), (dict(days=6), 'answer')):
    b, ok, how = watch.assess(NOW, fish(**kw)); b_, t_ = watch.words(['counts'], b, NOW, how), watch.title(['counts'], b, how); day = f"{b['counts'].astimezone(watch.LA):%a %b} {b['counts'].astimezone(watch.LA).day}"
    check(f'G12c. fish counts, {how["counts"][0]}: which day the newest counts are from, and no made-up clock time or date they run out', word in b_ and f'from {day}' in b_ and t_.endswith(day) and '11:59' not in b_ and 'If nothing new comes by' not in b_ and 'ran out' not in b_, (t_, b_))
hub = Hub(); t0, t1 = pt(28, 1), pt(28, 2, 15); rc, out = turn(hub, t0, fish(t0, days=2, stale=BOTH), lambda: (t1, fish(t1, days=2, stale=BOTH)))
check('G12d. from the check to the message: one issue about the counts', rc == 0 and [m[0] for m in hub.mail] == ['new'] and 'fish counts' in hub.issues[0]['title'], (rc, hub.mail))
once = Hub(); same = counts(t0, days=2, stale=BOTH); looks = iter([1.25, 2.5, 3.75])   # one failed read, still published at each look
def again_same(): t = t0 + dt.timedelta(hours=next(looks)); return t, {**good(t), 'landings': same}
rc, out = turn(once, t0, fish(t0, days=2, stale=BOTH), again_same)
check('G12f. one failed read seen twice is one failure: nothing is said until another read has failed', rc == 0 and once.mail == [], (rc, once.mail))
t2 = pt(28, 5); turn(hub, t2, fish(t2, days=2, paused=True), lambda: (t2, fish(t2, days=2, paused=True)))
check('G12e. paused after the message: nothing more is said, and it isn\'t called working again', len(hub.mail) == 1 and 'Working again' not in hub.issues[0]['body'], hub.mail)
f = good(); few(f, 'waveT', 2); b, ok, how = watch.assess(NOW, f)
check('G13. few buoys: the title and the text say few, not missing', 'few' in watch.title(['buoys'], b, how) and '2 with waves' in watch.words(['buoys'], b, NOW, how) and 'missing' not in watch.title(['buoys'], b, how), (watch.title(['buoys'], b, how)))
check('G13b. few buoys: it says one more message can follow', 'unless' in watch.words(['buoys'], b, NOW, how) and 'unless' not in watch.words(['wind'], {'wind': NOW}, NOW))
check('G14. an old chart stops nothing else, and the ones that hold the chart back say so', all('hold up the rest' in watch.SOURCES[k]['then'] for k in ('chart', 'blend', 'tuning'))
      and not any(re.search(r'ten days|no build can publish', v, re.I) for s in watch.SOURCES.values() for v in s.values() if isinstance(v, str)), [watch.SOURCES[k]['then'] for k in ('chart', 'blend', 'tuning')])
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
quiet = [turn(broken, later(k), wind_out(later(k), 13 + k))[0] for k in range(0, 48, 3)]
check('H3b. GitHub refusing for two days: a red run when the problem starts and one a day, not one every 3 hours', quiet[0] == 1 and 2 <= sum(quiet[3:]) <= 3 and sum(quiet) <= 6, quiet)
for what, f in (('missing', wind_out(NOW)), ('few', good()), ('stalled', good()), ('the site', {**good(), 'stamps': None})):
    if what == 'missing': del f['stamps']['feeds']['wind']
    if what == 'few': few(f, 'waveT', 2)
    if what == 'stalled': f['status']['feeds']['m_l3s']['last'] = ago(87)
    red, _ = turn(broken, NOW, f); check(f'H3d. refused at a check that isn\'t the daily one ({what}): the run still fails', red == 1, red)
def no_wind(t): f = good(t); del f['stamps']['feeds']['wind']; return f
reds = [turn(broken, later(k), no_wind(later(k)))[0] for k in range(0, 48, 3)]
check('H3e. missing for two days with GitHub refusing: twice a day at most', 2 <= sum(reds) <= 4, reds)
calls = []
def second_fails(m, p, b=None):
    calls.append(m)
    if len(calls) > 1: raise OSError('down')
    return []
def bait_out(t): f = good(t); f['stamps']['feeds']['bait'] = ago(25, t); return f
try: red, said = turn(second_fails, NOW, wind_out(NOW), lambda: (later(1.25), bait_out(later(1.25))))
except Exception as e: red, said = None, repr(e)  # noqa: BLE001
check('H3f. GitHub fails between the looks and the problem has changed: a line in the log, no crash', red in (0, 1) and 'bait report' in said, (red, said))
t17 = NOW.replace(day=26, hour=17, minute=30)
late, _ = turn(lambda m, p, b=None: [] if m == 'GET' else broken(m, p), t17, wind_out(t17, 40), lambda: (t17 + dt.timedelta(minutes=75), wind_out(t17 + dt.timedelta(minutes=75), 41)))
check('H3c. the daily one goes by when the check began, not when its second look ended', late == 1, late)
check('H4. GitHub down and nothing to say: a line in the log, not a failure', rc == 0 and '::warning::' in out, (rc, out))
hub = Hub(); real = hub.__call__
def half(method, path, body=None):
    if method == 'POST': raise OSError('no')
    return real(method, path, body)
rc, out = turn(half, NOW, wind_out(NOW)); rc2, _ = turn(hub, later(3), wind_out(later(3)))
check('H5. a message that couldn\'t be sent is sent by the next check', rc == 1 and rc2 == 0 and len(hub.mail) == 1, (rc, rc2, hub.mail))
def nopatch(method, path, body=None):
    if method == 'PATCH': raise OSError('no')
    return hub(method, path, body)
f = good(later(6)); f['stamps']['feeds']['bait'] = ago(30, later(6)); rc, out = turn(nopatch, later(6), f)
check('H5b. an old message that can\'t be updated doesn\'t hold back a new one', rc == 0 and len(hub.mail) == 2 and '::warning::' in out, (rc, hub.mail, out))
asked = []; how_asked = []
def getter(url, **kw):
    asked.append(url); how_asked.append(kw); n = re.search(r'/data/(\w+)\.json', url).group(1); return 200, json.dumps(good()[n]).encode()
files = watch.fetch('https://example.test/app/', getter, NOW)
check('H6b. one short try each, so a site that hangs can\'t use up the run', all(k == {'tries': 1, 'timeout': 20} for k in how_asked), how_asked)
check('H6. it reads six files from our own site and nothing else', sorted(re.search(r'/data/(\w+)\.json', u).group(1) for u in asked) == ['currents', 'kelp', 'landings', 'now', 'stamps', 'status'] and all(u.startswith('https://example.test/app/data/') for u in asked), asked)
check('H7. and they come through whole', {**files, 'saves': None} == {**good(), 'saves': None}, files)
gone = []
files = watch.fetch('https://example.test/app/', lambda u, **kw: (gone.append(u), (None, b''))[1], NOW, pause=lambda s: None)
check('H7b. no stamp file: the others aren\'t asked for', all(v is None for v in files.values()) and len(gone) == 4 and all('stamps' in u for u in gone), gone)
files = watch.fetch('https://example.test/app/', lambda u, **kw: getter(u) if 'stamps' in u else (200, b'<html>') if 'status' in u else (None, b''), NOW, pause=lambda s: None); files.pop('stamps')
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

# ---- J
def runs(*kinds, extra=None):
    """A fake GitHub with these builds, newest first: saved, failed, broke (before the save), cut (cancelled), off (skipped), none (no such job)."""
    asked = []
    step = lambda name, c: {'name': name, 'conclusion': c}
    def job(kind, i):
        at = (NOW - dt.timedelta(minutes=40 * i + 5)).strftime('%Y-%m-%dT%H:%M:%SZ')
        steps = [step('Set up job', 'success'), step('Save it', 'success'), step(watch.SAVED, 'success' if kind == 'saved' else 'skipped')]
        return {'name': watch.SAVE_JOB, 'completed_at': at, 'conclusion': {'saved': 'success', 'failed': 'success', 'broke': 'failure', 'cut': 'cancelled', 'off': 'skipped'}[kind], 'steps': steps if kind != 'off' else []}
    def api(method, path, body=None):
        asked.append((method, path)); assert method == 'GET', method
        if '/workflows/daily.yml/runs' in path: return {'workflow_runs': [{'id': 100 + i} for i in range(len(kinds))]} if extra is None else extra
        i = int(re.search(r'/runs/(\d+)/jobs', path).group(1)) - 100
        return {'jobs': [{'name': 'build', 'conclusion': 'success', 'steps': []}] + ([job(kinds[i], i)] if kinds[i] != 'none' else [])}
    api.asked = asked; return api
def after(*kinds, **k):
    f = good(); f['saves'] = watch.saves(runs(*kinds, **k), 'o/r'); return watch.assess(NOW, f)
b, ok, _ = after('saved', 'failed', 'failed')
check('J1. the newest save worked: nothing to say', b == {} and 'copy' in ok, b)
b, ok, _ = after('failed', 'saved')
check('J2. one failed save isn\'t said, and isn\'t counted as working', b == {} and 'copy' not in ok, (b, ok))
b, ok, how = after('failed', 'broke', 'saved', 'saved')
check('J3. two in a row are, with the time of the last good one', set(b) == {'copy'} and b['copy'] == NOW - dt.timedelta(minutes=85), b)
b, ok, _ = after('none', 'failed', 'cut', 'off', 'none', 'failed', 'saved')
check('J4. builds that didn\'t try, or were cut off, don\'t count either way', set(b) == {'copy'}, b)
b, ok, _ = after('failed', 'failed', 'failed')
check('J5. no good one in sight: since the oldest try that failed', b.get('copy') == NOW - dt.timedelta(minutes=85), b)
b, ok, _ = after('none', 'none', 'off')
check('J6. not switched on: nothing is said, and it isn\'t called working', b == {} and 'copy' not in ok, (b, ok))
check('J7. an answer that makes no sense changes nothing', after('failed', 'failed', extra={'message': 'no'})[0] == {} and after('failed', extra=[])[0] == {})
def refuses(*a): raise OSError('403')
f = good(); f['saves'] = watch.saves(refuses, 'o/r'); check('J8. nor does GitHub not answering, or not allowing it', watch.assess(NOW, f)[0] == {} and f['saves'] is None, f['saves'])
a = runs('saved', 'saved', 'saved', 'saved'); watch.saves(a, 'o/r'); check('J9. it stops asking once it knows', len(a.asked) == 2, a.asked)
a = runs(*['none'] * 60); watch.saves(a, 'o/r'); check('J10. and never asks much', len(a.asked) <= 41 and 'branch=main' in a.asked[0][1], len(a.asked))
b, ok, _ = after('cut', 'cut', 'cut', 'saved'); check('J4b. builds that were cut off, however many, aren\'t failures', b == {} and 'copy' in ok, b)
fetched, sent, held_ = watch.fetch, [], watch.github
watch.fetch = lambda base, now=None, **k: good(now)
def hub_(method, path, body=None):
    if '/actions/' in path: return runs('failed', 'failed', 'saved')(method, path)
    if method == 'POST': sent.append(body); return {'number': 1}
    return []
watch.github, slept, watch.time.sleep = (lambda token, **k: hub_), watch.time.sleep, lambda s: None
try:
    with contextlib.redirect_stdout(io.StringIO()): rc = watch.main(['tell'], {'GITHUB_TOKEN': 't', 'GITHUB_REPOSITORY': 'o/r', 'SFC_PRIVATE_COPY': '1'})
    on = list(sent); sent.clear()
    with contextlib.redirect_stdout(io.StringIO()): off = [watch.main(['tell'], {'GITHUB_TOKEN': 't', 'GITHUB_REPOSITORY': 'o/r', **e}) for e in ({'SFC_PRIVATE_COPY': '0'}, {'SFC_PRIVATE_COPY': ''}, {})]
finally: watch.fetch, watch.github, watch.time.sleep = fetched, held_, slept
check('J13. the run itself asks for the saves, and says it', rc == 0 and len(on) == 1 and 'private copy' in on[0]['title'], on)
check('J13b. switched off after saves that failed: nothing has stopped, so nothing is said', off == [0, 0, 0] and not sent, (off, sent))
def quiet(hour, on):
    watch.fetch, watch.github, real = (lambda base, now=None, **k: good(now)), (lambda token, **k: lambda m, path, b=None: refuses() if '/actions/' in path else []), watch.dt
    class At(dt.datetime):
        @classmethod
        def now(cls, tz=None): return dt.datetime(2026, 12, 24, hour, 20, tzinfo=dt.timezone.utc)
    watch.dt = type('D', (), {**{k: getattr(dt, k) for k in ('timedelta', 'timezone', 'date', 'time')}, 'datetime': At})
    try:
        with contextlib.redirect_stdout(io.StringIO()): return watch.main(['tell'], {'GITHUB_TOKEN': 't', 'GITHUB_REPOSITORY': 'o/r', **({'SFC_PRIVATE_COPY': '1'} if on else {})})
    finally: watch.fetch, watch.github, watch.dt = fetched, held_, real
check('J15. saving is on and the builds can\'t be read: the run fails once a day, so GitHub\'s own email says it; off, never', (quiet(15, True), quiet(18, True), quiet(3, True), quiet(15, False)) == (1, 0, 0, 0), (quiet(15, True), quiet(18, True), quiet(3, True), quiet(15, False)))
ran, bases = [], []
def private(env, code=0):
    ran.clear(); bases.clear(); real = watch.subprocess.run; watch.fetch = lambda base, now=None, **k: bases.append((base, len(ran))) or good(now); watch.github, sl = (lambda token, **k: lambda m, path, b=None: []), watch.time.sleep
    watch.open_stamps, was_ = (lambda env, now: good(now)['stamps'] if env.get('SFC_LAST') else None), watch.open_stamps
    watch.subprocess.run, watch.time.sleep = (lambda cmd, **k: ran.append((cmd, k)) or type('R', (), {'returncode': code})()), lambda s: None
    try:
        with contextlib.redirect_stdout(io.StringIO()): return watch.main(['tell'], {'GITHUB_TOKEN': 't', 'GITHUB_REPOSITORY': 'o/r', **env})
    finally: watch.subprocess.run, watch.fetch, watch.github, watch.time.sleep, watch.open_stamps = real, fetched, held_, sl, was_
private({}); check('K1. as it is today: the live site is looked at, and nothing else runs', not ran and bases == [('https://o.github.io/r/', 0)], (ran, bases))
private({'SFC_LIVE_BASE': 'file:///tmp/made-up-last/', 'SFC_LAST': 'private', 'PRIVATE_SECRET': 's'}); check('K2. once the public files are closed: our private storage is asked first, then the folder it filled is looked at', len(ran) == 1 and ran[0][0][1:4] == [os.path.join(watch.HERE, '..', 'tools', 'private_copy.py'), 'pull', '/tmp/made-up-last/'] and bases == [('file:///tmp/made-up-last/', 1)], (ran, bases))
o = io.StringIO()
with contextlib.redirect_stdout(o): watch.saves(refuses, 'o/r')
check('J14. a list of builds it may not read is a warning in the log, not silence', '::warning::' in o.getvalue(), o.getvalue())
b, ok, how = after('failed', 'failed', 'saved'); t, w_ = watch.title(['copy'], b, how), watch.words(['copy'], b, NOW, how)
check('J11. the words: what stopped, what people see, what to do, and never a key', 'private copy' in t and 'not saved since' in t and 'free app' in w_ and 'Never paste the key' in w_ and 'None' not in w_, t + w_)
hub = Hub(); f = good(later(0)); f['saves'] = [{'ok': False, 'at': ago(.5)}, {'ok': False, 'at': ago(1.5)}, {'ok': True, 'at': ago(2.5)}]; turn(hub, NOW, f)
check('J12. one message, as for any stopped source', [m[0] for m in hub.mail] == ['new'], hub.mail)

# GPT's job 61, point 2: saves that are skipped or cut off aren't failures, so the copy's own age is looked at too
def aged(saved, *kinds, **over):
    f = {**good(), 'copy': saved, 'saving': True, **over, 'saves': watch.saves(runs(*kinds), 'o/r') if kinds else []}
    return watch.assess(NOW, f)
b, ok, how = aged({'saved': ago(4)}, 'off', 'cut', 'cut', 'off')
check('L1. builds go on and none of them saves: the copy\'s own age says it, without a failed save', b == {'copy': NOW - dt.timedelta(hours=4)} and 'copy' not in ok, (b, ok))
check('L2. a copy from the last builds is working', aged({'saved': ago(2.5)}, 'off', 'off')[0] == {} and 'copy' in aged({'saved': ago(2.5)}, 'off')[1])
b, ok, _ = aged({'saved': ago(1)}, 'failed', 'saved'); check('L3. one failed save is still no message, and not called working', b == {} and 'copy' not in ok, (b, ok))
b, _, _ = aged({'saved': ago(1.2)}, 'failed', 'failed', 'saved'); check('L4. two failed ones still are, since the copy that is there', b == {'copy': NOW - dt.timedelta(hours=1.2)}, b)
b, ok, _ = aged(None, 'off', 'off', 'cut', 'off', 'off', 'off', 'saved'); check('L5. the storage isn\'t asked (no key yet): the age of the last save that worked', set(b) == {'copy'} and 'copy' not in ok, (b, ok))
for n, c in (('nothing', {}), ('no time', {'saved': 'soon'}), ('a time to come', {'saved': ago(-9)}), ('another shape', [1])): check(f'L6. the storage says {n}: not judged by it', 'copy' not in aged(c)[0] and 'copy' not in aged(c)[1], aged(c))
was = {**good()['stamps'], 'built': ago(6)}; b, _, _ = aged({'saved': ago(6)}, stamps=was); check('L7. no build for hours: the site is said, and the copy, which can\'t be newer than the last build, isn\'t', set(b) == {'site'}, b)
b, _, _ = aged({'saved': ago(6)}, stamps=was, open=good()['stamps']); check('L7b. closed, all there is to look at is the copy: builds go on by the public time file, so it is the copy that stopped, and not the site or what is in the copy', b == {'copy': NOW - dt.timedelta(hours=6)}, b)
b, _, _ = aged({'saved': ago(6)}, stamps=was, open=was); check('L7c. closed, and no build for hours: the site', set(b) == {'site'}, b)
b, ok, _ = aged({'saved': ago(4.4)}, stamps={**good()['stamps'], 'built': ago(4.5)}); check('L7d. builds held up for over 4 hours by a release: nothing is said of the copy, and it isn\'t called working', 'copy' not in b and 'copy' not in ok, (b, ok))
b, _, _ = aged({'saved': ago(.2), 'built': ago(8)}); check('L7e. an old build saved only now, by hand: as old as the build', b == {'copy': NOW - dt.timedelta(hours=8)}, b)
b, _, _ = aged({}, 'failed', 'failed', 'saved', stamps=None, open=good()['stamps']); check('L7f. closed, the storage can\'t be read and two saves have failed, while builds go on: it is the copy that stopped, not the site', b == {'copy': NOW - dt.timedelta(minutes=85)}, b)
check('L7g. closed, nothing to read here or there, or saves that work: the site can\'t be read', all(set(aged({}, *k, stamps=None, open=o)[0]) == {'site'} for k, o in ((('failed', 'failed', 'saved'), {}), (('failed', 'failed', 'saved'), was), (('saved',), good()['stamps']))))
b, ok, _ = aged(None, 'off', 'off', 'off', 'off', 'off', 'off', 'off', 'saved', saving=False); check('L5b. saving was switched off on purpose: no message about it', 'copy' not in b, b)
f = good(); f['stamps']['feeds']['chart'] = ago(40); b, ok, _ = watch.assess(NOW, {**f, 'copy': {'saved': ago(.2)}})
check('L8. a copy saved minutes ago with a chart from two days back: the chart is said, the copy isn\'t', 'chart' in b and 'copy' in ok, (b, ok))
def looks(env, saved=None, hour=15, code=0):
    """One run with a made-up private_copy.py: (its return code, what it printed, what was asked of it)."""
    ran.clear(); real, realrun = watch.dt, watch.subprocess.run; watch.fetch, watch.github = (lambda base, now=None, **k: good(now)), (lambda token, **k: lambda m, path, b=None: {'jobs': [{'name': watch.SAVE_JOB, 'completed_at': f'2026-12-24T{hour - 1:02d}:50:00Z', 'conclusion': 'success', 'steps': [{'name': watch.SAVED, 'conclusion': 'success'}]}]} if path.endswith('jobs?per_page=50') else runs('saved')(m, path) if '/actions/' in path else [])
    class At(dt.datetime):
        @classmethod
        def now(cls, tz=None): return dt.datetime(2026, 12, 24, hour, 20, tzinfo=dt.timezone.utc)
    def pulls(cmd, **k):
        ran.append(cmd); mine = saved[min(len(ran), len(saved)) - 1] if isinstance(saved, list) else saved
        if mine is not None: os.makedirs(cmd[3], exist_ok=True); open(os.path.join(cmd[3], 'whole.json'), 'w').write(json.dumps(mine))
        return type('R', (), {'returncode': code})()
    watch.dt = type('D', (), {**{k: getattr(dt, k) for k in ('timedelta', 'timezone', 'date', 'time')}, 'datetime': At}); watch.subprocess.run, sl, watch.time.sleep = pulls, watch.time.sleep, lambda s: None; o = io.StringIO()
    try:
        with contextlib.redirect_stdout(o): return watch.main(['tell'], {'GITHUB_TOKEN': 't', 'GITHUB_REPOSITORY': 'o/r', **env}), o.getvalue(), list(ran)
    finally: watch.fetch, watch.github, watch.dt, watch.subprocess.run, watch.time.sleep = fetched, held_, real, realrun, sl
ON = {'SFC_PRIVATE_COPY': '1', 'PRIVATE_SECRET': 's'}; NEW = {'saved': '2026-12-24T15:40:00Z'}
rc, out, asked = looks(ON, NEW); check('L9. the files still public, saving on and a key there: our storage is asked for its own time', rc == 0 and len(asked) == 1 and asked[0][2] == 'pull' and asked[0][4:] == ['--only', 'stamps'] and 'ok      The paid app' in out, (rc, out, asked))
check('L10. no key, or saving off: it isn\'t', not looks({'SFC_PRIVATE_COPY': '1'})[2] and not looks({'PRIVATE_SECRET': 's'})[2])
rc, out, _ = looks(ON, None, code=1); check('L11. the storage can\'t be read: a red run once a day, not each time', (rc, looks(ON, None, 17, 1)[0], looks(ON, None, 18, 1)[0]) == (1, 1, 0) and 'so its age isn\'t known' in out.split('::error::')[-1], (rc, out))
rc, out, asked = looks(ON, [None, NEW]); check('L11b. it answers at a second try: no red run', rc == 0 and len(asked) == 2 and '::error::' not in out, (rc, out, asked))
old = {**NEW, 'carried': {'kelp': '2026-12-23T09:00:00Z', 'past': '2026-12-24T14:00:00Z'}}; rc, out, _ = looks(ON, old)
check('L12. kelp carried from an older build for more than a day: a red run once a day that names it; for an hour, nothing', (rc, looks(ON, old, 18)[0]) == (1, 0) and 'kelp' in out.split('::error::')[-1] and 'past' not in out.split('::error::')[-1] and looks(ON, {**NEW, 'carried': {'past': '2026-12-24T14:00:00Z'}})[0] == 0, (rc, out))

# ---- I
w = open(os.path.join(ROOT, '.github', 'workflows', 'data-timer-check.yml')).read()
old, _, new = w.partition('\n  watch:\n')
check('I1. no new schedule: the timer check\'s one', re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', w, re.M) == ['13 */3 * * *'], w)
check('I2. the new check runs only with the switch at 1', "if: vars.SFC_DATA_ALERTS == '1'" in new, new)
check('I3. the timer check as it was unless the switch is 1', "if: vars.SFC_DATA_ALERTS != '1'" in old and 'python3 pipeline/lanes.py timer-check' in old, old)
check('I4. only the new check may write issues, and it may write nothing else', 'issues: write' in new and 'issues: write' not in old and re.findall(r'(\w+): write', w) == ['issues'], w)
check('I5. it gets the two scripts and no secret of ours', 'pipeline/watch.py' in new and 'pipeline/lanes.py' in new and 'secrets.' not in w, new)
check('I6. the trial is by hand only', re.search(r'trial:', old) and "github.event_name == 'workflow_dispatch'" in new, w)
check('I8. the run has time for both looks', int(re.search(r'timeout-minutes: (\d+)', new).group(1)) * 60 > watch.LOOKS * watch.AGAIN_S + (watch.LOOKS + 1) * (sum(watch.WAITS) + 160) + 300, new)
check('I7. checks never overlap or get cut off half way', 'cancel-in-progress: false' in w, w)
print('ALL PASS' if not fails else f'FAILS: {fails}')
sys.exit(1 if fails else 0)
