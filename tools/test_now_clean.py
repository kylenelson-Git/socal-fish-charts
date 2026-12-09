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
print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
