"""A feed that downloads fine but has stopped getting new data is called out (v0.18.4). Before, only a failed download was.
    python3 tools/test_heads.py"""
import datetime as dt, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import heads
heads.NOW = dt.datetime(2026, 12, 9, 18, 0, tzinfo=dt.timezone.utc)
ago = lambda h: (heads.NOW - dt.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%M:%SZ')
def report(l3s=36, mur=40, buoy=1, chl=(50, 52, 60, 70)):
    r = {'run_utc': '2026-12-09T17:50Z', 'm_l3s': {'ok': True, 'last': ago(l3s)}, 'm_mur': {'ok': True, 'last': ago(mur)}, 'm_buoy': {'ok': True, 'last': ago(buoy)}}
    for f, h in zip(heads.CHL, chl): r[f] = {'ok': True, 'last': ago(h)} if h is not None else {'ok': False}
    return r
fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f'{name}: {got}')
L = lambda r, status=None, failed=False: heads.lines(r, status or {}, failed)[0]
check('everything at its usual age: no line', L(report()) == [], L(report()))
x = L(report(l3s=120)); check('sharp satellite map stuck for 5 days', len(x) == 1 and 'sharp satellite' in x[0] and 'nothing new since Fri Dec 4' in x[0] and '5 days' in x[0], x)
x = L(report(mur=100)); check('blend stuck for 4 days', len(x) == 1 and 'blend' in x[0] and '4 days' in x[0], x)
x = L(report(buoy=9)); check('buoys 9 hours behind', len(x) == 1 and 'buoy readings' in x[0] and '9 hours' in x[0], x)
x = L(report(chl=(150, 160, 170, 180))); check('water color stuck on every satellite', len(x) == 1 and 'water color' in x[0], x)
check('water color fine if one satellite is current', L(report(chl=(150, 160, 170, 40))) == [], L(report(chl=(150, 160, 170, 40))))
check('the satellite maps\' normal 2.5-day lag is not called out', L(report(l3s=60, mur=62)) == [], L(report(l3s=60, mur=62)))
r = report(l3s=120); r['m_l3s'] = {'ok': True, 'stale': True, 'from': '2026-12-09T16:38Z', 'last': ago(120)}; x = L(r)
check('a failed download still gets its own line, once', len(x) == 1 and 'didn’t download this time' in x[0], x)
old = {'run_utc': '2026-12-09T17:50Z', 'm_l3s': {'ok': True}, 'm_mur': {'ok': True}, 'm_buoy': {'ok': True}}; check('a report with no observation times is left alone', L(old) == [] or all('new since' not in s for s in L(old)), L(old))
# A last good copy: its download time and its newest observation are told apart, and no observation time is made up (Dec 16, 2026 review:
# live lines dated ACSPO and Sentinel-3 copies by their Dec 16 download while both copies' data ended Dec 14).
r = report(); r['m_l3s'] = {'ok': True, 'stale': True, 'from': '2026-12-09T08:19Z', 'last': ago(52)}; x, oldest = heads.lines(r, {}, False)
check('stale copy: download and observation both named', len(x) == 1 and 'from the Wed Dec 9, 12:19 AM download' in x[0] and 'newest observation Mon Dec 7, 6 AM' in x[0]
      and 'last good copy, from Wed Dec 9' not in x[0], x)
check('stale copy: the chart time is still the download time', oldest == heads.when('2026-12-09T08:19Z'), oldest)
r = report(); r['m_l3s'] = {'ok': True, 'stale': True, 'from': '2026-12-09T08:19Z'}; x = L(r)
check('stale copy without an observation time: none is made up', len(x) == 1 and 'from the Wed Dec 9, 12:19 AM download' in x[0] and 'observation' not in x[0], x)
r = report(); r['m_S3A'] = {'ok': True, 'stale': True, 'from': '2026-12-09T08:19Z', 'last': ago(60)}; x = L(r)
check('Sentinel-3 copy: download and observation both named', len(x) == 1 and 'water color' in x[0] and 'from the Wed Dec 9, 12:19 AM download' in x[0]
      and 'newest observation Sun Dec 6, 10 PM' in x[0], x)
# Required color missing on a successful build: daily.yml skips the color map (no in/CHL_OK), so no line may say it uses a saved copy.
r = report(chl=(50, None, 60, 70)); r['m_S3A'] = {'ok': True, 'stale': True, 'from': '2026-12-09T08:19Z', 'last': ago(60)}; x = L(r)
check('kept S3A plus missing S3B: color is missing today', len(x) == 1 and 'water color' in x[0] and 'missing today' in x[0] and 'last good copy' not in x[0], x)
x = L(r, {'m_S3B': {'unknownSince': ago(40)}})
check('missing color wins over the unknown-dataset line too', len(x) == 1 and 'missing today' in x[0] and 'last good copy' not in x[0], x)
x = L(r, failed=True)
check('failed build: color lines unchanged', len(x) == 2 and 'couldn’t be built' in x[0] and 'didn’t download this time' in x[1] and 'last good copy' in x[1], x)
print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
