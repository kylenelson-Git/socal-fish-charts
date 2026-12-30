"""v0.18.4: the buoy wave filter (pipeline/now.py clean) keeps a sea that builds over hours and still drops a lone spike.
Before, a rise to 4.2 m (14 ft) over six hours was published as 2.8 m.   python3 tools/test_now_clean.py"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import pandas as pd, now
def frame(wv, step_h=1.0, gap_before_last=None):
    t0 = pd.Timestamp('2026-12-08T00:00:00Z'); times = [t0 + pd.Timedelta(hours=step_h * i) for i in range(len(wv))]
    if gap_before_last: times[-1] = times[-2] + pd.Timedelta(hours=gap_before_last)
    d = {c: [float('nan')] * len(wv) for c in now.LIMITS}; d['WVHT'] = wv; d['time'] = times
    return pd.DataFrame(d)
def newest(wv, **k):
    out = now.clean(frame(wv, **k), '46000', 'test'); g = out[0] if isinstance(out, tuple) else out
    return float(g['WVHT'].dropna().iloc[-1])
fails = []
a = newest([1.0, 1.1, 1.2, 1.5, 2.0, 2.8, 4.2])
if a != 4.2: fails.append(f'a building sea reads {a} m, not 4.2')
b = newest([1.2, 1.2, 1.3, 1.2, 1.2, 1.3, 4.4], step_h=0.5)
if b != 1.3: fails.append(f'a lone spike was kept: {b}')
c = newest([1.2, 1.2, 1.3, 1.2, 4.4], gap_before_last=5)
if c != 4.4: fails.append(f'a high reading after a 5-hour gap was dropped: {c}')

# A measured value and its qualifiers must be from the same accepted row.
# Use the writer's local input path and a disposable output, never a station request.
def paired_readings():
    import csv, json, tempfile
    from pathlib import Path
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as tmp:
        source, result = Path(tmp) / 'stations.csv', Path(tmp) / 'now.json'
        with source.open('w', newline='') as f:
            w = csv.writer(f)
            w.writerow('station station_name longitude latitude time WD WSPD GST WVHT DPD MWD ATMP WTMP'.split())
            w.writerow([''] * 13)  # units
            def at(station, hour, wd=None, speed=None, gust=None, height=None, period=None, direction=None):
                w.writerow([station, 'Test station', -117, 33, f'2026-12-11T{hour:02}:00:00Z',
                            wd, speed, gust, height, period, direction, 19, 17])

            # New primary readings, no qualifiers. An older complete record was received out of order.
            at('blank', 20, speed=5, height=1)
            at('blank', 19, 270, 4, 9, 2, 12, 180)
            # Different instruments can have different latest measurement hours.
            at('split', 18, 0, 6, 9, 3, 12, 135)
            at('split', 19, 270, None, 12, 1, 6, 0)
            at('split', 20, 90, None, 13, None, 9, 270)
            # A rejected primary reading cannot overwrite an older accepted one.
            at('bad', 19, 180, 5, 8, 1, 10, 90)
            at('bad', 20, 45, 99, 16, 18, 4, 270)
            at('range', 19, 90, 5, 8, 2, 9, 45)
            at('range', 20, 400, 6, 51, 1, 55, -2)
            at('orphan', 20, 45, None, 12, None, 8, 270)
            at('calm', 20, 0, 0, 0, 1, 6, 360)
            at('weak', 20, 135, 9, 3)
        with patch.object(sys, 'argv', ['now.py', '--local', str(source)]), patch.object(now, 'OUT', str(result)), \
                patch.object(now, 'download', side_effect=AssertionError('local only')):
            now.main()
        stations = {r['id']: r for r in json.loads(result.read_text())['stations']}
    cols = 'windKn windDir gustKn windT waveFt waveS waveDir waveT'.split()
    h18, h19, h20 = (f'2026-12-11T{h}:00Z' for h in (18, 19, 20))
    for station, expected in {
        'blank': [9.7, None, None, h20, 3.3, None, None, h20],
        'split': [11.7, 0, 17.5, h18, 3.3, 6, 0, h19],
        'bad': [9.7, 180, 15.6, h19, 3.3, 10, 90, h19],
        'range': [11.7, None, None, h20, 3.3, None, None, h20],
        'orphan': [None] * 8,
        'calm': [0, 0, 0, h20, 3.3, 6, 360, h20],
        'weak': [17.5, 135, None, h20, None, None, None, None],
    }.items():
        actual = [stations[station][key] for key in cols]
        if actual != expected:
            fails.append(f'{station}: {actual}, expected {expected}')
        else:
            print('PASS', station)


paired_readings()
print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
