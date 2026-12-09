"""v0.18.4: the publish gate (pipeline/check.py) refuses a temperature map whose buoy check is off by more than 1.5 °F.
The old limit of 3.0 let through a map built with one buoy stuck about 8 °F high.   python3 tools/test_check_gate.py"""
import sys, os, json, copy
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import check
d = json.load(open(os.path.join(ROOT, 'web', 'data', 'app.json')))
miss = lambda x: [p for p in check.check_app(x, live=True) if 'accuracy check' in p]
fails = []
if miss(d): fails.append(f'today\'s map fails the accuracy gate: {miss(d)}')
for loo, want in ((1.4, False), (2.36, True), (0, True)):
    x = copy.deepcopy(d); x['stats']['loo'] = loo
    if bool(miss(x)) != want: fails.append(f'loo {loo}: gate {"failed" if miss(x) else "passed"}, expected {"fail" if want else "pass"}')
# the published grid against its buoys, read from the file the way the app reads it
import base64
pub = lambda x: [p for p in check.check_app(x, live=True) if 'published map' in p or 'sit on the published' in p]
if pub(d): fails.append(f"today's published map fails its buoy check: {pub(d)}")
def shifted(step):   # every temperature moved by step tenths of a degree
    x = copy.deepcopy(d); x.pop('temp15', None); b = bytearray(base64.b64decode(x['temp'][3:]))   # the old scale on its own; tools/test_temp_wide.py covers the wide one
    for i, v in enumerate(b):
        if v != 255: b[i] = max(0, min(254, v + step))
    x['temp'] = 't8:' + base64.b64encode(bytes(b)).decode(); return x
for step, want in ((3, False), (30, True), (-30, True)):
    if bool(pub(shifted(step))) != want: fails.append(f'grid moved {step / 10}°F: check {"failed" if pub(shifted(step)) else "passed"}, expected {"fail" if want else "pass"}')
x = copy.deepcopy(d); x.pop('temp15', None); g = x['grid']; b = base64.b64decode(x['temp'][3:]); rows = [b[j * g['nx']:(j + 1) * g['nx']] for j in range(g['ny'])]
x['temp'] = 't8:' + base64.b64encode(b''.join(reversed(rows))).decode()   # north and south swapped
if not pub(x): fails.append('grid flipped north to south passed the buoy check')
print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
