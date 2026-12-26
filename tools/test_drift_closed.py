"""Run with python3 tools/test_drift_closed.py. Invented positions, Node, no network."""
import json
import random
import subprocess
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Expose the card's own warning builder in memory, without starting its map or GPS.
NODE = r"""
const fs = require('node:fs'), vm = require('node:vm');
const source = fs.readFileSync('web/drift.js', 'utf8');
const env = { window: {}, document: {querySelector: () => null},
  L: {layerGroup: () => ({addTo() {}}), latLng: (lat, lng) => ({lat, lng})} };
vm.runInNewContext(source.replace('  const doubtSay =', '  return {crosses, edgesOf}; const doubtSay ='), env);
const D = env.window.SFCDrift;
let areas;
const card = D.attach({areas: () => areas, esc: String, map: {createPane: () => ({style: {}})},
  gea: () => false, geas: [], mexico: () => false});
const results = JSON.parse(fs.readFileSync(0, 'utf8')).map(test => {
  areas = test.areas;
  const pts = test.path.map(([lat, lon, t]) => ({lat, lon, t}));
  if (test.fan) {
    const edges = card.edgesOf(pts[0], {u: 1, v: 0}, 10, 'boat');
    const [a, b] = edges[test.fan].slice(5, 7);
    const y = (a.lat + b.lat) / 2, x = (a.lon + b.lon) / 2, d = 1e-7;
    areas[0].rings = [[[y-d,x-d],[y+d,x-d],[y+d,x+d],[y-d,x+d]]];
    const end = D.move(pts[0], {u: 1, v: 0}, 600);
    return card.crosses([pts[0], {...end, t: 10}], 'plan', edges);
  }
  if (test.word) return card.crosses(pts, test.word);
  const hit = D.enters(pts, areas);
  return hit && {name: hit.name, t: hit.t};
});
console.log(JSON.stringify(results));
"""


def run(cases):
    raw = subprocess.check_output(['node', '-e', NODE], cwd=ROOT,
                                  input=json.dumps(cases), text=True)
    return json.loads(raw)


def box(left, right, half=1):
    return [[-half, left], [half, left], [half, right], [-half, right]]


def area(*rings, name='Reserve'):
    return dict(name=name, rule='Closed.', rings=rings)


def clip(tri, p, q):
    """Independent oracle: clip the time interval against three inward half-planes."""
    lo, hi = Fraction(0), Fraction(1)
    for i, a in enumerate(tri):
        b, c = tri[i-1], tri[i-2]

        def side(x):
            return (b[0]-a[0])*(x[1]-a[1]) - (b[1]-a[1])*(x[0]-a[0])

        sign = 1 if side(c) > 0 else -1
        u, v = sign * side(p), sign * side(q)
        if max(u, v) < 0:
            return None
        if u < 0:
            lo = max(lo, Fraction(u, u-v))
        if v < 0:
            hi = min(hi, Fraction(u, u-v))
    return float(lo) if lo <= hi else None


class ClosedWater(unittest.TestCase):
    def test_contacts(self):
        # Subdivide a tiny invented neighborhood with binary-exact offsets.
        d = 2**-20
        line = [[0, 0, 0], [0, 8*d, 4]]
        narrow = area(box(d, 2*d, d))
        donut = area(box(-6*d, 6*d, 6*d), box(-3*d, 3*d, 3*d))
        cases = [
            ('sliver', line, [narrow], .5),
            ('earliest', line, [area(box(5*d, 6*d)), narrow], .5),
            ('vertex', line, [area([[0,d], [d,2*d], [d,0]])], .5),
            ('collinear', line, [area([[0,2*d], [0,d], [d,0], [0,2*d]])], .5),
            ('endpoint', line, [area(box(8*d, 9*d))], 4),
            ('parallel miss', line, [area([[d,d], [d,2*d], [2*d,d]])], None),
            ('hole', line[:1]+[[0, 2*d, 2]], [donut], None),
            ('leaving hole', line, [donut], 1.5),
            ('bend', [[d,0,0], [0,0,3], [0,8*d,7]], [narrow], 3.5),
            ('stationary', [[0,d,0], [0,d,1]], [narrow], 0),
            ('one point on rim', [[0,2*d,0]], [narrow], 0),
            ('empty', [], [narrow], None),
            ('allowed', line, [area(box(d,2*d), name='Dana Point SMCA')], None),
        ]
        for island in ('San Miguel', 'Anacapa'):
            closed = area(box(-d, d), name=island + ' Island Special Closure')
            cases.append((island, line[:1], [closed], 0))
        results = run([dict(path=p, areas=a) for _, p, a, _ in cases])
        for (label, _, _, want), result in zip(cases, results, strict=True):
            with self.subTest(label=label):
                self.assertEqual(result and result['t'], want)

    def test_timing(self):
        tests = [('plan', -.1, 'starts inside', True),
                 ('plan', 0, 'boundary', True),
                 ('plan', .1, 'enters Reserve in less than a minute', False),
                 ('live', .4, 'enters Reserve in less than a minute', False),
                 ('Next pass', 1, 'enters Reserve at about 2 min', False)]
        results = run([dict(path=[[0,0,0], [0,2,4]], word=w, areas=[area(box(x,3))])
                       for w, x, _, _ in tests])
        for (_, _, phrase, blocked), result in zip(tests, results, strict=True):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, result['red'][0]['txt'])
                self.assertEqual(result['shut'], blocked)

    def test_fan(self):
        for edge in ('left', 'right'):
            with self.subTest(edge=edge):
                result, = run([dict(path=[[33,-118,0]], areas=[area()], fan=edge)])
                self.assertFalse(result['red'])
                self.assertIn('Reserve', result['note'][0])
                self.assertIn('about 3 min', result['note'][0])

    def test_triangles(self):
        rng = random.Random(3808)
        cases, expected = [], []
        while len(cases) < 200:
            a, b, c, p, q = [(rng.randrange(-100, 101), rng.randrange(-100, 101))
                              for _ in range(5)]
            if (b[0]-a[0])*(c[1]-a[1]) == (b[1]-a[1])*(c[0]-a[0]):
                continue

            def pos(x):
                return [33+x[0]/2**20, -118+x[1]/2**20]

            cases.append(dict(path=[pos(p)+[0], pos(q)+[1]], areas=[area(list(map(pos, (a,b,c))))]))
            expected.append(clip([a,b,c], p, q))
        for i, (got, want) in enumerate(zip(run(cases), expected, strict=True)):
            with self.subTest(case=i):
                self.assertEqual(got is None, want is None)
                if want is not None:
                    self.assertAlmostEqual(got['t'], want, places=10)


if __name__ == '__main__':
    unittest.main()
