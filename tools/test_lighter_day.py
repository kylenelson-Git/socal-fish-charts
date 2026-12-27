"""Offline work counts and image checks for relief.js. Run with Python 3 and Node."""

import subprocess
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
SETUP = r"""
const assert = require("node:assert/strict");
const code = require("node:fs").readFileSync("relief.js", "utf8");
const self = {}, hits = {edge: 0, column: 0};
const begin = code.indexOf("(() => {", code.indexOf("Drawing only:"));
assert(begin > 0);
function water(source) {
  Function("self", "hits", source)(self, hits);
  return self.SFCWater;
}
const src = code.slice(begin);
const W = 64, size = W * W;
const grid = {nx: W, ny: W, floor: -9000, half: 5, scale: 100,
              v: Int16Array.from({length: size}, (_, i) => 5600 + i % 314)};
"""


def check(body):
    subprocess.run(["node", "-"], input=SETUP + body, text=True,
                   cwd=WEB, check=True, timeout=30)


if __name__ == "__main__":
    check(r"""
// Count the clamp used to find a relief column, wherever the loop places it.
const column = 'Math.max(0, Math.min(m - 1.001, (x + .5) / B - .5))';
assert(src.includes(column));
const api = water(src.replace(column, '(hits.column++, ' + column + ')'));
const tile = Uint8ClampedArray.from({length: size * 4}, (_, i) =>
  [84, 130 + ((i >> 2) % 13), 190, 255][i % 4]);
const result = api.reading(tile, W, false);
assert(result.sea.every(v => v === 1));
assert.equal(result.light.length, size);
assert(result.light.some(v => v !== 0));
console.log('Horizontal positions', hits.column);
assert.equal(hits.column, W);
""")
    check(r"""
// Each of the four corners should be read once on a fully covered tile.
const api = water(src), f = api.fine(grid, 0);
let reads = 0;
const v = new Proxy(grid.v, {get(a, i) { reads++; return a[i]; }});
const coord = Array.from({length: W}, (_, i) => i);
const out = api.sheet(f, {...grid, v}, {lat0: 0, lon0: 0, res: 1},
                      coord, coord, new Float32Array(size));
assert(out.every((t, i) => t === Math.fround(grid.v[i] / grid.scale)));
console.log('Grid reads', reads);
assert.equal(reads, 4 * size);
""")
    check(r"""
// Count edge decisions in the horizontal pass. Check the result against a
// clamped 3-tap filter, including rows with just one or two values.
let horizontal = src.slice(src.indexOf('function fine('), src.indexOf('// ---------- painting a tile'));
horizontal = horizontal.replaceAll('v[x ?', 'v[(hits.edge++, x) ?')
  .replaceAll('v[x < nx - 1 ?', 'v[(hits.edge++, x < nx - 1) ?')
  .replaceAll('if (nx === 1)', 'if ((hits.edge++, nx === 1))');
const api = water(src.slice(0, src.indexOf('function fine(')) + horizontal +
                  src.slice(src.indexOf('// ---------- painting a tile')));
for (const nx of [1, 2, 3, 17, W]) {
  const v = Int16Array.from({length: nx}, (_, i) => 10 + i % 7);
  const row = api.fine({...grid, nx, ny: 1, v}, 1).v;
  assert(row.every((t, i) => t ===
    (v[Math.max(0, i - 1)] + 2 * v[i] + v[Math.min(nx - 1, i + 1)]) / 4));
}
hits.edge = 0;
api.fine(grid, 8);
console.log('Horizontal edge decisions', hits.edge);
assert.equal(hits.edge, 8 * W);
""")
    check(r"""
const api = water(src);
const colors = Uint8ClampedArray.from({length: 768}, (_, i) => i % 251);
let reads = 0;
const lut = new Proxy(colors, {get(a, i) {
  if (typeof i === 'string' && /^\d+$/.test(i)) reads++;
  return a[i];
}});
const v = Float32Array.from(grid.v, (t, i) => i % 37 ? t / 100 : NaN);
const backing = new Uint8ClampedArray(size * 4 + 8).fill(14);
const out = backing.subarray(4, -4);
const args = {v, W, lo: 56.2, hi: 58.5, lut, out};
assert.equal(api.paint(args), out);
console.log('Flat palette reads', reads);
assert.equal(reads, colors.length);
// An all-inclusive band exercises the general path with the same opacity.
const reference = api.paint({...args, lut: colors, band: [-Infinity, Infinity],
                             out: new Uint8ClampedArray(out.length).fill(14)});
assert.deepEqual(out, reference);
assert(backing.subarray(0, 4).every(t => t === 14));
assert(backing.subarray(-4).every(t => t === 14));
""")
