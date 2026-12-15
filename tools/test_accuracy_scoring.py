#!/usr/bin/env python3
"""Accuracy scoring, honest and fair (plans/accuracy-scoring.md, Dec 15, 2026). No network, no browser.

  (a) the water temperature score is a near-shore score and says so: accuracy.json, the Settings tile, the temps panel line
  (b) the current forecast and its "same as now" baseline are scored on the same checks (tools/accuracy_log.py cur_stats and
      pipeline/forecast_currents.py score())

    python3 tools/test_accuracy_scoring.py [ignored]
"""
import math, os, random, re, sys
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import accuracy_log as AL

fails = []
def check(name, ok, info=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '\n     ' + str(info)[-600:]))
    if not ok: fails.append(name)

# ---------- (b) accuracy_log.cur_stats ----------
up = math.radians(AL.UPHILL); vec = lambda a: (a * math.sin(up), a * math.cos(up))   # cm/s along the coast -> (u, v)
def pair(f, o, h): return (0, 'near', 24, *vec(f), *vec(o), *vec(h))
P = [pair(10, 8, 9), pair(-6, 8, 7),     # both pass: forecast right then wrong, held right both times
     pair(10, 8, 1),                     # the held reading too weak: before, counted for the forecast only
     pair(1, 8, -9),                     # the forecast too weak: before, counted for "same as now" only (wrong)
     pair(9, 1, 9)]                      # the radar too weak: neither
s = AL.cur_stats(P)
check('b1. cur_stats: forecast and "same as now" counted on the same checks (n == nh)', s['n'] == s['nh'] == 2, s)
check('b2. ... a check only one of them passes is left out of both: forecast 50% right, held 100%', s['dir'] == 50.0 and s['hold'] == 100.0, s)
random.seed(7); R = [pair(random.uniform(-15, 15), random.uniform(-15, 15), random.uniform(-15, 15)) for _ in range(500)]
s = AL.cur_stats(R)
check('b3. cur_stats on 500 random checks: n == nh', s['n'] == s['nh'] and s['n'] > 100, s)

# ---------- (b) forecast_currents.score() ----------
os.environ.setdefault('SFC_REQ_LOG', os.devnull)
import forecast_currents as FC
rng = np.random.default_rng(3); C = 40
T = (FC.FIT_DAYS + FC.SCORE_DAYS + 2) * 24
hours = (490000 + np.arange(T + FC.HOURS + 1)).astype('float64'); A = FC.design(hours)
amp = rng.uniform(8, 25, C); ph = rng.uniform(0, 6.28, C)
tide = lambda w: np.sin(2 * np.pi * hours[:T, None] / w + ph[None, :]) * amp[None, :]
U = tide(12.42) + rng.normal(0, 5, (T, C)); V = -0.6 * tide(12.42) + rng.normal(0, 5, (T, C))   # a tide strong enough to forecast, and noise
out, made = FC.score(A, U, V, np.ones(C, bool), up=np.full(C, math.radians(330.0)))
leads = sorted(out, key=int)
check('b4. forecast_currents.score() on a made-up radar record scores every lead', len(leads) == len(FC.LEADS) and made > 0, (leads, made))
check('b5. ... with forecast and "same as now" on the same checks at every lead (nh == n)', leads and all(out[L].get('nh') == out[L]['n'] for L in leads),
      {L: (out[L]['n'], out[L].get('nh')) for L in leads})

# ---------- (a) near shore ----------
recs = [{'at': '2026-12-14T00:00Z', '_h': AL.hrs('2026-12-14T00:00Z'), 'temp': [['46225', 60.0, 60.2, '2026-12-14T06:00Z']]}]
summ = AL.summarize(recs, AL.hrs('2026-12-14T12:00Z'))
check('a1. accuracy.json says where the water temperature is checked: near shore', str(summ.get('tempWhere', '')).startswith('near shore'), summ.get('tempWhere'))
check('a2. ... in plain words: buoys and shore stations, not the offshore banks', 'offshore' in str(summ.get('tempWhere', '')), summ.get('tempWhere'))
app = open(os.path.join(ROOT, 'web', 'app.js'), encoding='utf-8').read()
check('a3. Settings > Accuracy: the water temperature tile is labeled near shore',
      'Water temperature map, near shore' in app)
# a4/a5 read the text, not the layout: the same on the source and on the minified app.js the deploy gate tests (esbuild turns ’ into \\u2019,
# quotes into double quotes and joins lines). The wording is matched through those spellings.
APOS = r"(?:\u2019|\\u2019)"
check('a4. the temps panel: the hidden-buoy score reads "near shore" (and the old "near the buoys it\u2019s usually" is gone)',
      re.search(r"near shore, at the buoys, it" + APOS + r"s usually within \$\{", app) is not None and re.search(r"near the buoys it" + APOS + "s usually", app) is None)
m = re.search(r"""["'`]Accuracy check["'`]\s*,\s*`""", app)
ac = app[m.end():m.end() + 600] if m else ''   # the line's text (it holds nested template pieces, so a window, not a match to the closing quote)
check('a5. About the data: the "Accuracy check" line says near shore', 'a near shore score' in ac and 'Water color' not in ac.split('near shore score')[0], ac[:200])

print(f'\n{len(fails)} failed' if fails else '\nall passed')
sys.exit(1 if fails else 0)
