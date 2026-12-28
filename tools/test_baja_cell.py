"""Check the app's Baja current interpolation with invented grids, plain or compressed."""
from pathlib import Path
import subprocess

app = Path(__file__).resolve().parents[1] / "web" / "app.js"
source = app.read_text(encoding="utf-8")
start = source.index("function bcAt(")
end = source.index("function bajaCurNote(", start)
checks = r"""
const assert = require("node:assert/strict");
const BC = {nx: 2, ny: 2, n: 2, step: 6, h0: 0, lat0: 30, lon0: -118, dlat: 1, dlon: 1};
function sample(u, v, hours = 0, lat = 30, lon = -118) {
    BC.U = Int8Array.from(u);
    BC.V = Int8Array.from(v);
    const c = bcAt(lat, lon, hours * 36e5);
    return c && [c.u, c.v];
}
const z = Array(8).fill(0), gap = Array(8).fill(-128);
const east = Array(8).fill(20), north = Array(8).fill(10);
const cases = [
    ["zero is measured", sample(z,z), [0,0]],
    ["north missing", sample(z,gap), null],
    ["east missing", sample(gap,z), null],
    ["both missing", sample(gap,gap), null],
    ["complete vector", sample(east,north), [.2,.1]],
    ["later frame", sample(east, [...north.slice(0,4), ...gap.slice(4)],6), null],
    ["time interpolation drops invalid pair", sample(east,[...north.slice(0,4), ...gap.slice(4)],1), [.2,.1]],
    ["space interpolation drops invalid pair", sample(east,[-128,10,10,10,10,10,10,10],0,30.5,-117.5), [.2,.1]],
    ["opposite missing halves", sample([0,-128,0,-128,0,-128,0,-128],[-128,0,-128,0,-128,0,-128,0],0,30.5,-117.5), null],
];
let failures = 0;
for (const [name, result, expected] of cases) {
    try { assert.deepEqual(result, expected); }
    catch (error) { console.error(name, error.message); failures++; }
}
console.log(cases.length - failures, "passed,", failures, "failed");
process.exitCode = Number(failures > 0);
"""
if __name__ == "__main__":
    raise SystemExit(subprocess.run(["node", "-"], input=source[start:end] + "\n" + checks,
                                    encoding="utf-8", timeout=20).returncode)

