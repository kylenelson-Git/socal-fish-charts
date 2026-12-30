"""The outside data timer (Dec 13, 2026; requirement /home/claude/plans/data-timer/requirement.md, data-timer/README.md).

  A. the Worker's own tests (node --test data-timer/test/): W1 to W11 (W8, a NOAA listing down, went with the listings), every request faked
  B. the Worker asks our own site and GitHub, never NOAA (Dec 25, 2026), with the pipeline's user agent
  C. B1: the lane: quick or hourly only when the timer asks; anything else is full
  D. B2: carry: the files a lane doesn't rebuild come from the live site byte for byte; a missing one stays out; a broken one stops it
  E. B2: a quick build changes only now.json and stamps.json (a fake live site made of the pinned data)
  F. B4, B5: the stamp file
  G. G1: the guard
  H. B1, B3: daily.yml and the guard's workflow, read as text
No network: the live site is a local server or a fake. python3 tools/test_data_timer.py
"""
import contextlib, datetime as dt, functools, http.server, io, json, os, re, shutil, subprocess, sys, tempfile, threading

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import lanes, polite

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-900:]))
    if not ok: fails.append(name)

TMP = tempfile.mkdtemp(prefix='saltwater-dashboard-timer-')
FIX = os.path.join(ROOT, 'tools', 'fixtures', 'data-2026-12-11')
T = lambda s: dt.datetime.fromisoformat(s.replace('Z', '+00:00'))

# ---- A. the Worker's tests (22: the ones about NOAA's listings went with the listings, Dec 25, 2026)
p = subprocess.run(['node', '--test', '--test-reporter=spec'] + sorted(os.path.join(ROOT, 'data-timer', 'test', f) for f in os.listdir(os.path.join(ROOT, 'data-timer', 'test')) if f.endswith('.test.js')),
                   capture_output=True, text=True, timeout=120, cwd=os.path.join(ROOT, 'data-timer'))
out = p.stdout + p.stderr
n_pass = re.search(r'ℹ pass (\d+)', out); n_fail = re.search(r'ℹ fail (\d+)', out)
print('\n'.join(l for l in out.splitlines() if l.startswith(('✔', '✖', 'ℹ tests', 'ℹ pass', 'ℹ fail'))))
check(f'A. the Worker\'s tests pass under node --test ({n_pass.group(1) if n_pass else "?"} passed)',
      p.returncode == 0 and n_pass and int(n_pass.group(1)) >= 22 and n_fail and n_fail.group(1) == '0', out[-1500:])

# ---- B. the Worker asks NOAA for nothing (until Dec 25, 2026 it asked two dataset listings every half hour)
src = ''.join(open(os.path.join(ROOT, 'data-timer', 'src', f)).read() for f in sorted(os.listdir(os.path.join(ROOT, 'data-timer', 'src'))))
p = subprocess.run(['node', '--input-type=module', '-e', "import {UA} from './src/decide.js'; console.log(UA)"], capture_output=True, text=True, timeout=60, cwd=os.path.join(ROOT, 'data-timer'))
check('B. the only hosts in the Worker\'s code are our own site and GitHub\'s', set(re.findall(r'https?://([A-Za-z0-9.-]+)', src)) == {'kylenelson-git.github.io', 'api.github.com'}, re.findall(r'https?://[^\s\'"`]+', src))
check('B. ... no NOAA or NASA host is named and no ERDDAP address is built, in any form', not re.search(r'noaa\.gov|nasa\.gov|coastwatch|erddap|allDatasets|pfeg|upwell', src, re.I), re.findall(r'.*(?:noaa\.gov|nasa\.gov|coastwatch|erddap).*', src))
check('B. ... with the pipeline\'s user agent', p.stdout.strip() == polite.UA, p.stdout + p.stderr[-300:])

# ---- C. the lane
for env, want_lane in (({}, 'full'), ({'SFC_LANE': 'full'}, 'full'), ({'SFC_LANE': 'hourly'}, 'hourly'), ({'SFC_LANE': 'quick'}, 'quick'),
                       ({'SFC_LANE': 'Quick'}, 'full'), ({'SFC_LANE': 'quick '}, 'full'), ({'SFC_LANE': 'everything'}, 'full')):
    check(f'C. SFC_LANE={env.get("SFC_LANE")!r} means {want_lane}', lanes.lane(env) == want_lane, lanes.lane(env))
check('C. what each lane takes from the live site: quick everything but now.json, hourly the chart and Baja, full nothing',
      set(lanes.CARRY['quick']) == {'app.json', 'history.json', 'status.json', 'currents.json', 'curfc.json', 'pastcur.json', 'daypass.json', 'daypass-baja.json', 'wind.json', 'bait.json', 'landings.json', 'baja.json', 'storms.json', 'tides.json'}
      and set(lanes.CARRY['hourly']) == {'app.json', 'history.json', 'status.json', 'baja.json'} and lanes.CARRY['full'] == [] and lanes.REQUIRED == {'app.json'})

# ---- D. carry, against a local live site
SITE = os.path.join(TMP, 'site'); os.makedirs(os.path.join(SITE, 'data'))
SPECIAL = {}
class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        name = self.path.split('?')[0].rsplit('/', 1)[-1]
        if name in SPECIAL:
            code, body = SPECIAL[name]; self.send_response(code); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body); return
        return super().do_GET()
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Site, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{srv.server_address[1]}/'
quick_get = lambda u: lanes.get(u, tries=1, timeout=10)
def live_site(names):
    shutil.rmtree(os.path.join(SITE, 'data')); os.makedirs(os.path.join(SITE, 'data'))
    for n in names:
        if n == 'tides.json': open(os.path.join(SITE, 'data', n), 'w').write('{"v":1,"st":{}}'); continue   # (not in the pinned data, on purpose: its README)
        if n == 'daypass-baja.json': open(os.path.join(SITE, 'data', n), 'w').write('{"v":1,"region":"baja","pass":null,"built":"2026-12-11T20:00Z"}'); continue   # (newer than the pinned data)
        shutil.copy2(os.path.join(FIX, n), os.path.join(SITE, 'data', n))
def run_carry(lane_, data):
    log = io.StringIO()
    with contextlib.redirect_stdout(log): code = lanes.carry(lane_, BASE, data, getter=quick_get)
    return code, log.getvalue()
GEN = lanes.CARRY['quick']
live_site(GEN + ['now.json'])
for lane_ in ('quick', 'hourly'):
    d = os.path.join(TMP, 'carry-' + lane_); os.makedirs(d)
    code, log = run_carry(lane_, d)
    got = sorted(os.listdir(d))
    check(f'D. {lane_}: every file it doesn\'t rebuild, byte for byte from the live site, and nothing else', code == 0 and got == sorted(lanes.CARRY[lane_])
          and all(open(os.path.join(d, n), 'rb').read() == open(os.path.join(SITE, 'data', n), 'rb').read() for n in got), (code, got, log))
d = os.path.join(TMP, 'carry-full'); os.makedirs(d)
check('D. full takes nothing from the live site', run_carry('full', d)[0] == 0 and os.listdir(d) == [])
live_site([n for n in GEN if n != 'storms.json'])
d = os.path.join(TMP, 'carry-404'); os.makedirs(d)
code, log = run_carry('quick', d)
check('D. a file the live site doesn\'t have (404) stays out, as it is there, and the run goes on', code == 0 and 'storms.json' not in os.listdir(d) and "doesn't have it" in log, (code, log))
live_site(GEN)
for name, (status, body), why in (('wind.json', (200, b''), 'empty'), ('bait.json', (200, b'{"barges": ['), 'not valid JSON'),
                                   ('curfc.json', (500, b'oops'), 'HTTP 500'), ('app.json', (404, b'Not Found'), 'HTTP 404')):
    SPECIAL.clear(); SPECIAL[name] = (status, body)
    d = os.path.join(TMP, 'carry-bad-' + name); os.makedirs(d)
    code, log = run_carry('quick', d)
    check(f'D. {name} {why} on the live site: the run stops before publishing (exit 1, one ::error:: line naming it)',
          code == 1 and f'{name} ({why})' in log and log.count('::error::') == 1, (code, log))
for name, none in (('daypass.json', {'v': 1, 'pass': None}), ('daypass-baja.json', {'v': 1, 'region': 'baja', 'pass': None})):   # the two extras that never hold up the buoys (day_pass.py)
    for status, body in ((503, b'oops'), (200, b''), (200, b'{"v": 1, "pa'), (None, b'')):
        SPECIAL.clear(); SPECIAL[name] = (status, body)
        d = os.path.join(TMP, f'carry-pass-{name}-{status}-{len(body)}'); os.makedirs(d)
        code, log = run_carry('quick', d)
        check(f'D. {name}: a satellite pass file the live site can\'t give ({status}, {len(body)} bytes): the run goes on without a pass', code == 0 and json.load(open(os.path.join(d, name))) == none and '::warning::' in log, (code, log))
SPECIAL.clear()
code, log = run_carry('quick', os.path.join(TMP, 'carry-gone'))   # (a folder that isn't there: can't write)
check('D. ... and so does a file it can\'t write (exit 1 and the line, not a crash)', code == 1 and "can't write" in log, log)

# ---- E. a quick build changes only now.json and stamps.json
# The live site as a build of this commit made it: the committed data files plus the pinned day's built ones.
COMMITTED = sorted(f for f in os.listdir(os.path.join(ROOT, 'web', 'data')) if f.endswith('.json'))
live_site(GEN + ['now.json'])
for n in COMMITTED:
    if n != 'app.json': shutil.copy2(os.path.join(ROOT, 'web', 'data', n), os.path.join(SITE, 'data', n))
build = os.path.join(TMP, 'quick-build'); shutil.copytree(os.path.join(ROOT, 'web', 'data'), build, ignore=shutil.ignore_patterns('temp-loop'))   # what a fresh checkout has (the saved days are never committed: their own step makes them in every build)
code, log = run_carry('quick', build)
fresh_now = json.load(open(os.path.join(FIX, 'now.json'))); fresh_now['built'] = '2026-12-11T20:20Z'
json.dump(fresh_now, open(os.path.join(build, 'now.json'), 'w'), separators=(',', ':'))   # what now.py writes
live_st = {'v': 1, 'built': '2026-12-11T20:05Z', 'lane': 'hourly', 'by': 'timer', 'lanes': {'quick': '2026-12-11T20:00Z', 'hourly': '2026-12-11T20:00Z', 'full': '2026-12-11T19:30Z'},
           'timer': '2026-12-11T20:00Z', 'sat': {'jplMURSST41': '2026-12-10T09:00:00Z'}, 'feeds': {}}
json.dump(live_st, open(os.path.join(SITE, 'data', 'stamps.json'), 'w'))
env = {'SFC_LANE': 'quick', 'SFC_ASKED': '2026-12-11T20:20Z', 'GITHUB_EVENT_NAME': 'workflow_dispatch', 'SFC_LIVE_BASE': BASE}
with contextlib.redirect_stdout(io.StringIO()): st = lanes.stamp_main(env, now=T('2026-12-11T20:24Z'), data=build, here=os.path.join(TMP, 'no-pipeline'), getter=quick_get)
changed = sorted(n for n in os.listdir(os.path.join(SITE, 'data')) if n != 'stamps.json'
                 and (not os.path.exists(os.path.join(build, n)) or open(os.path.join(build, n), 'rb').read() != open(os.path.join(SITE, 'data', n), 'rb').read()))
extra = sorted(set(os.listdir(build)) - set(os.listdir(os.path.join(SITE, 'data'))))
check('E. a quick build: every data file but now.json goes out exactly as the live site has it, and only stamps.json is new',
      code == 0 and changed == ['now.json'] and extra == [], (code, changed, extra, log[-300:]))
check('E. ... its stamp: quick at the timer\'s tick, hourly and full carried over, the timer\'s time, the satellite days carried',
      st['lane'] == 'quick' and st['by'] == 'timer' and st['lanes'] == {'quick': '2026-12-11T20:20Z', 'hourly': '2026-12-11T20:00Z', 'full': '2026-12-11T19:30Z'}
      and st['timer'] == '2026-12-11T20:20Z' and st['sat'] == live_st['sat'] and json.load(open(os.path.join(build, 'stamps.json'))) == st, st)
check('E. ... and it names the newest time in each data file (buoys from the new now.json)',
      {'buoys', 'radar', 'model', 'wind', 'curfc', 'storms', 'bait', 'landings', 'baja', 'chart', 'chart_day'} <= set(st['feeds'])
      and st['feeds']['buoys'] == max(s[k] for s in fresh_now['stations'] for k in ('waveT', 'windT', 'waterT') if s.get(k)) and st['feeds']['model'].endswith('T03Z'), st['feeds'])

# ---- F. the stamp file
NOW = T('2026-12-13T21:04Z')
report = {'run_utc': '2026-12-13T20:52Z'}
for feed, (ds, _, _) in polite.HOLD_REFRESH_MIN.items(): report[feed] = {'ok': True, 'last': '2026-12-12T12:00:00Z'}
report['olci_S3A'] = {'ok': True, 'stale': True, 'last': '2026-12-11T18:00:00Z'}        # one box on its last good copy: the older time counts
report['v_N21'] = {'ok': False}                                                         # no copy at all: that dataset is left out
s = lanes.build_stamp(NOW, 'full', 'schedule', '', live_st, report, chart_here=True)
check('F. a full build by GitHub\'s timer: every lane at its own time, the timer\'s time carried over',
      s['by'] == 'schedule' and s['lanes'] == {'quick': '2026-12-13T21:04Z', 'hourly': '2026-12-13T21:04Z', 'full': '2026-12-13T21:04Z'} and s['timer'] == '2026-12-11T20:00Z', s)
check('F. ... the satellite days it was built from: per dataset the oldest feed made from it; a dataset with a feed missing left out',
      s['sat']['noaacwS3AOLCIchlaSectorDIDaily'] == '2026-12-11T18:00:00Z' and s['sat']['jplMURSST41'] == '2026-12-12T12:00:00Z'
      and 'noaacwN21VIIRSchlaSectorUSDaily' not in s['sat'] and len(s['sat']) == 8, s['sat'])
s = lanes.build_stamp(NOW, 'full', 'schedule', '', live_st, report, chart_here=False)
check('F. B5: a full build whose chart failed still stamps the full lane (no asking NOAA again every 10 minutes), but keeps the satellite days of the chart on the site',
      s['lanes']['full'] == '2026-12-13T21:04Z' and s['sat'] == live_st['sat'], s)
s = lanes.build_stamp(NOW, 'hourly', 'workflow_dispatch', '2026-12-13T21:00Z', live_st)
check('F. an hourly run by the timer: hourly and quick at its tick, full carried, the timer\'s time is the tick',
      s['by'] == 'timer' and s['lanes'] == {'quick': '2026-12-13T21:00Z', 'hourly': '2026-12-13T21:00Z', 'full': '2026-12-11T19:30Z'} and s['timer'] == '2026-12-13T21:00Z', s)
for asked_raw, why in (('', 'empty'), ('soon', 'not a time'), ('2026-12-13T21:00', 'no time zone'), ('2026-12-13T09:00Z', '12 hours old'), ('2026-12-13T22:00Z', 'an hour ahead')):
    s = lanes.build_stamp(NOW, 'quick', 'workflow_dispatch', asked_raw, live_st)
    check(f'F. a run by hand ({why} tick): stamped "hand" at its own time, the timer\'s time untouched', s['by'] == 'hand' and s['lanes']['quick'] == '2026-12-13T21:04Z' and s['timer'] == live_st['timer'], s)
s = lanes.build_stamp(NOW, 'full', 'push', '', None)
check('F. no stamp on the live site: this run\'s lanes stamped, the rest unknown, no crash', s['lanes'] == {'quick': '2026-12-13T21:04Z', 'hourly': '2026-12-13T21:04Z', 'full': '2026-12-13T21:04Z'} and s['timer'] is None and s['sat'] == {}, s)
s = lanes.build_stamp(NOW, 'quick', 'workflow_dispatch', '2026-12-13T21:00Z', dict(live_st, lanes={'quick': '2026-12-14T09:00Z', 'hourly': 'x', 'full': None}))
check('F. lane times on the live stamp from a clock far ahead, or unreadable, are dropped, never carried', s['lanes'] == {'quick': '2026-12-13T21:00Z', 'hourly': None, 'full': None}, s)
s = lanes.build_stamp(NOW, 'quick', 'workflow_dispatch', '2026-12-13T20:50Z', dict(live_st, lanes={'quick': '2026-12-13T21:00Z', 'hourly': '2026-12-13T21:00Z', 'full': None}))
check('F. a lane time never moves back', s['lanes']['quick'] == '2026-12-13T21:00Z', s)
check('F. kelp and push runs are named as such', lanes.build_stamp(NOW, 'full', 'workflow_run', '', None)['by'] == 'kelp' and lanes.build_stamp(NOW, 'full', 'push', '', None)['by'] == 'push')
here = os.path.join(TMP, 'pipe'); os.makedirs(here); json.dump(dict(report, run_utc='2026-12-11T20:10Z'), open(os.path.join(here, 'fetch_report.json'), 'w'))
data = os.path.join(TMP, 'stampdata'); os.makedirs(data)
env = {'SFC_LANE': 'full', 'GITHUB_EVENT_NAME': 'schedule', 'SFC_LIVE_BASE': BASE}
with contextlib.redirect_stdout(io.StringIO()): s = lanes.stamp_main(env, now=T('2026-12-11T20:24Z'), data=data, here=here, getter=quick_get)
check('F. stamp_main, a full build with this run\'s fetch_report.json: the satellite days from it', s['sat'].get('jplMURSST41') == '2026-12-12T12:00:00Z', s)
open(os.path.join(here, 'build_failed'), 'w').write('1')
with contextlib.redirect_stdout(io.StringIO()): s = lanes.stamp_main(env, now=T('2026-12-11T20:24Z'), data=data, here=here, getter=quick_get)
check('F. ... with build_failed (or check.py\'s gate_kept_app): carried over', s['sat'] == live_st['sat'] and s['lanes']['full'] == '2026-12-11T20:24Z', s)
log = io.StringIO()
lanes_data, lanes.DATA = lanes.DATA, os.path.join(TMP, 'no-such-folder')
with contextlib.redirect_stdout(log): code = lanes.main(['stamp'], {'SFC_LANE': 'quick', 'SFC_LIVE_BASE': BASE, 'GITHUB_EVENT_NAME': 'schedule'})
lanes.DATA = lanes_data
check('F. writing the stamp never fails the build: a folder it can\'t write gives one warning and exit 0', code == 0 and '::warning::' in log.getvalue(), log.getvalue())

# ---- G. the guard
def guard(timer, now, on=False, raw=None):
    st = raw if raw is not None else json.dumps(dict(live_st, timer=timer))
    return lanes.timer_check(st, T(now), on)
code, line = guard(None, '2026-12-13T21:13Z')
check('G. before the switch-on, a timer that never started a build (the dry run): quiet', code == 0 and '::' not in line, line)
code, line = guard('2026-12-13T20:00Z', '2026-12-13T21:13Z')
check('G. the timer started a build 73 minutes ago: fine', code == 0 and '73 min ago' in line, line)
code, line = guard('2026-12-13T19:00Z', '2026-12-13T21:13Z')
check('G. silent 2 h 13 min: a red run with one ::error:: line saying what to check', code == 1 and line.startswith('::error::') and '2 h 13 min' in line
      and 'GITHUB_DISPATCH_TOKEN' in line and 'expired' in line and 'saltwater-dashboard-data-timer > Logs' in line, line)
code, line = guard('2026-12-13T12:00Z', '2026-12-13T21:13Z')
check('G. silent 9 hours, not 15 UTC: a warning only (the email went out when it stopped)', code == 0 and line.startswith('::warning::'), line)
code, line = guard('2026-12-13T12:00Z', '2026-12-14T15:13Z')
check('G. ... and once a day at 15 UTC, red again', code == 1, line)
code, line = guard(None, '2026-12-13T21:13Z', on=True)
check('G. switched on (TIMER_ON) and the timer never started a build: red', code == 1 and 'since it was switched on' in line, line)
code, line = guard(None, '2026-12-13T21:13Z', raw='')
code2, line2 = guard(None, '2026-12-13T21:13Z', raw='<html>')
check('G. the stamp unreadable: a warning, not a red run', code == 0 and code2 == 0 and line.startswith('::warning::') and line2.startswith('::warning::'), (line, line2))
check('G. TIMER_ON is off until the switch-on', lanes.TIMER_ON is False)

# ---- H. the workflows, read as text (PyYAML isn't on the runners)
wf = open(os.path.join(ROOT, '.github', 'workflows', 'daily.yml')).read()
def step(name):
    m = re.search(r'^      - name: ' + re.escape(name) + r'\n(.*?)(?=^      - |^      # |^  \S|\Z)', wf, re.M | re.S)
    return m.group(0) if m else ''
def ifline(block): return next((l.strip() for l in block.splitlines() if l.strip().startswith('if:')), '')
disp = wf[wf.index('  workflow_dispatch:'):wf.index('  push:')]
check('H. B1: the dispatch takes a lane (full, hourly or quick; full by default), the tick and why, all defaulting to a run by hand as before',
      re.search(r'lane:\n\s+description: [^\n]+\n\s+type: choice\n\s+options: \[full, hourly, quick\]\n\s+default: full', disp)
      and re.search(r'asked:\n\s+description: [^\n]+\n\s+default: ""', disp) and re.search(r'why:\n\s+description: [^\n]+\n\s+default: ""', disp), disp)
check('H. B1: the build\'s lane is quick or hourly only for a dispatch asking for one; full for everything else',
      "SFC_LANE: ${{ github.event_name == 'workflow_dispatch' && (inputs.lane == 'quick' || inputs.lane == 'hourly') && inputs.lane || 'full' }}" in wf
      and "SFC_ASKED: ${{ github.event_name == 'workflow_dispatch' && inputs.asked || '' }}" in wf, '')
# (two steps read the feeds' copies since the gate runs beside the build: one saves them again, one doesn't. tools/test_gated_commit.py says which when)
want_if = {'Last good copies of the NOAA feeds': "if: env.SFC_LANE != 'quick' && github.event_name != 'push' && needs.fresh.outputs.gate == 'skip'",
           'Last good copies of the NOAA feeds (a run with the gate reads them and saves none)': "if: env.SFC_LANE != 'quick' && (github.event_name == 'push' || needs.fresh.outputs.gate != 'skip')",
           'NASA PACE water color (only when SFC_PACE is 1)': "if: env.SFC_PACE == '1' && env.SFC_LANE == 'full'",
           "What this lane doesn't rebuild, from the live site": "if: env.SFC_LANE != 'full'",
           'Build the water data': "if: env.SFC_LANE == 'full'",
           "Surface currents, buoy readings, the wind map, live bait, the landings' fish counts, Baja and hurricanes": "if: env.SFC_LANE != 'quick'",
           "Buoy readings only (the outside data timer's quick lane)": "if: env.SFC_LANE == 'quick'",
           'Heads up lines for the app': "if: env.SFC_LANE == 'full'"}
for name, want_ in want_if.items():
    check(f'H. step "{name[:48]}": {want_}', ifline(step(name)).split('#')[0].strip() == want_, ifline(step(name)))
for name in ('Publish gate (sanity checks; keeps the last good data if anything looks wrong)', 'The stamp file for the outside data timer', "The accuracy log's scores",
             'This season\'s kelp (from the weekly kelp run)', 'Minify the app\'s code', 'Smoke test the build'):
    check(f'H. B3: "{name[:48]}" runs in every lane', step(name) and not ifline(step(name)), step(name)[:300])
big = step("Surface currents, buoy readings, the wind map, live bait, the landings' fish counts, Baja and hurricanes")
check('H. Baja runs with the chart only (full); the hourly lane runs the rest of that step as before',
      'if [ "$SFC_LANE" = full ]; then timeout 420 python3 baja.py' in big and 'python3 past_currents.py' in big and big.count('timeout ') == 11 + ('timeout 240 python3 tides.py' in big), big)   # (the weekly tide file is the twelfth, once its line is in)
q = step("Buoy readings only (the outside data timer's quick lane)")
check('H. the quick lane runs now.py with its usual limit, and the NOAA request count', 'timeout 420 python3 now.py' in q and 'python3 polite.py --end' in q, q)
carry_s = step("What this lane doesn't rebuild, from the live site")
pos = lambda s_: wf.find('      - name: ' + s_)
check('H. order: carry before the build, check.py, heads, then the stamp, before the accuracy scores and the upload',
      'python3 lanes.py carry' in carry_s and 0 < pos("What this lane doesn't rebuild") < pos('Build the water data') < pos('Publish gate') < pos('Heads up lines')
      < pos('The stamp file for the outside data timer') < pos("The accuracy log's scores") < wf.find('upload-pages-artifact'), '')
check('H. the stamp step can\'t fail the run', 'python3 lanes.py stamp || echo "::warning::' in step('The stamp file for the outside data timer'))
check('H. GitHub\'s own timer is unchanged until the switch-on (every 10 minutes, the 45-minute rule)', re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', wf, re.M) == ['7,17,27,37,47,57 * * * *'] and 'MAX_AGE_MIN: "45"' in wf)
# one full build each afternoon for NASA's noon water color, whatever the outside timer's 3 hours say: the job's own lines, with a made-up clock and site
AGE = re.search(r"- id: age\n.*?run: \|\n(.*?)\n      # Which commit", wf, re.S)[1]
def goes(now, built, full, event='schedule'):
    with tempfile.TemporaryDirectory() as d:
        for n, text in (('date', f'#!/bin/sh\necho {now}\n'), ('curl', '#!/bin/sh\nfor a; do :; done\ncase "$*" in *stamps.json*) f=stamps;; *) f=now;; esac\n[ -f "$SITE/$f" ] && cat "$SITE/$f" || exit 22\n')):
            open(os.path.join(d, n), 'w').write(text); os.chmod(os.path.join(d, n), 0o755)
        open(os.path.join(d, 'now'), 'w').write(json.dumps({'built': built}))
        if full is not None: open(os.path.join(d, 'stamps'), 'w').write(full if full.startswith('<') else json.dumps({'v': 1, 'lanes': {'full': full}}))
        out = os.path.join(d, 'out'); open(out, 'w').close()
        r = subprocess.run(['bash', '-e', '-c', AGE.replace('${{ github.event_name }}', event)], capture_output=True, text=True, timeout=30,
                           env={'PATH': d + ':' + os.environ['PATH'], 'SITE': d, 'GITHUB_OUTPUT': out, 'GITHUB_REPOSITORY_OWNER': 'Someone', 'GITHUB_REPOSITORY': 'Someone/there', 'MAX_AGE_MIN': '100000'})
        return (r.returncode, open(out).read().split())
YES, NO = (0, ['go=true']), (0, ['go=false'])   # (the 45 minutes set far away: only this rule can start one)
F = '2026-12-30T'
for what, now, full, want in (
        ('at 3:27 PM Pacific, the last full build at noon', F + '23:27Z', F + '20:05Z', YES), ('a minute before 3:20 PM', F + '23:19Z', F + '20:05Z', NO),
        ('at 3:37 PM, once that build is out', F + '23:37Z', F + '23:31Z', NO), ('a firing GitHub held back until 4:50 PM', '2026-12-31T00:50Z', F + '20:05Z', YES),
        ('at 5:30 PM it is over', '2026-12-31T01:30Z', F + '20:05Z', NO), ('in the morning', F + '17:27Z', F + '14:05Z', NO),
        ('no stamp file on the site', F + '23:27Z', None, NO), ('a stamp that can\'t be read', F + '23:27Z', '<html>', NO)):
    got = goes(now, now, full); check(f'H. a full build for the noon water color: {what}: {"starts" if want == YES else "none"}', got == want, got)
check('H. ... a push builds at once, as always', goes(F + '17:27Z', F + '17:20Z', None, 'push') == YES)
g = open(os.path.join(ROOT, '.github', 'workflows', 'data-timer-check.yml')).read()
check('H. G1: the guard runs every 3 hours (and by hand), reads only our stamp file through lanes.py, with read-only rights',
      re.findall(r'^\s*-\s*cron:\s*"([^"]+)"', g, re.M) == ['13 */3 * * *'] and 'workflow_dispatch:' in g and 'python3 pipeline/lanes.py timer-check' in g
      and re.search(r'permissions:\n  contents: read\n', g) and 'sparse-checkout: pipeline/lanes.py' in g and 'secrets.' not in g, g)
toml = open(os.path.join(ROOT, 'data-timer', 'wrangler.toml')).read()
check('H. wrangler.toml: the name, one cron every 10 minutes, no bindings, no secret in it',
      'name = "saltwater-dashboard-data-timer"' in toml and re.findall(r'crons = \[(.*)\]', toml) == ['"*/10 * * * *"'] and 'main = "src/index.js"' in toml
      and not re.search(r'^\[\[|^\[vars\]|kv_namespaces|durable_objects|r2_buckets', toml, re.M) and 'ghp_' not in toml and 'github_pat_' not in toml, toml)
names = ' '.join(os.listdir(os.path.join(ROOT, 'data-timer'))) + toml + open(os.path.join(ROOT, 'data-timer', 'package.json')).read()
check('H. new names say saltwater-dashboard, never scb', 'scb' not in names.lower(), names)

srv.shutdown()
shutil.rmtree(TMP, ignore_errors=True)
print('ALL PASS' if not fails else f'FAILS: {fails}')
sys.exit(1 if fails else 0)
