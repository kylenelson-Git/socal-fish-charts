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
print('ALL PASS' if not fails else f'FAIL {fails}'); sys.exit(1 if fails else 0)
