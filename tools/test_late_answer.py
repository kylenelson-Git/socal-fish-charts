"""Run python3 tools/test_late_answer.py [web directory] with Node 18+.

Exercise the app's refresh and temperature sampler with two pending requests.
The chart is already open. No browser, network or data files are needed.
"""
import subprocess
import sys
from pathlib import Path

web = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "web"
app = (web / "app.js").read_text(encoding="utf-8")


def section(start, stop):
    i = app.index(start)
    return app[i:app.index(stop, i + 1)]


source = (
    section("function unpack(", "const inChartGrid")
    + section("let chartOkAt", "function tempsLook(")
    + section("async function pullWhole(", "let refreshing")
)

test = r"""
const assert = require('node:assert/strict');
const noop = () => {}, S = {}, water = {redraw: noop};
for (const name of [
  'creditWater', 'copyYears', 'buildLines', 'buildMarkers', 'buildBuoyTags', 'renderSpots',
  'renderToday', 'computeRange', 'apply', 'legend', 'shelf', 'dayUI', 'spotsNote',
  'loadNow', 'loadCurrents', 'loadAlerts', 'loadWind', 'loadBait', 'loadLandings', 'loadStorms'
]) globalThis[name] = noop;
let D, temp, depth, chlNow, chlAge, playT, NOWD, dayIdx, HIST, histP, PAST, pastP, pastBad,
    curSel, dayPick, shelfOf, loadBad, now;
Date.now = () => now;
const pending = [];
const fetch = () => new Promise(resolve => pending.push(resolve));
const built = n => `2029-01-0${n}T00:00Z`;
function chart(n) {
  return {
    built: built(n), grid: {lat0: 1, lon0: 2, nx: 2, ny: 2, res: 1},
    temp: 't8:' + Buffer.alloc(4, n * 50).toString('base64'), depth: 'q8:CAgICA==',
    days: ['day'], sdays: [], range: [50, 75], buoys: [], land: [], rings: [],
    headline: {buoyEnd: 'test'}, contFm: []
  };
}
function reply(n, saved) {
  return Response.json(chart(n), {headers: saved ? {'X-SFC-Saved': '1'} : {}});
}

async function run(first, savedFirst, savedLast, last) {
  D = chart(1);
  now = chartOkAt = dayPick = pending.length = 0;
  const jobs = [refreshData(true), refreshData(true)];
  assert.equal(pending.length, 2);
  now = 1000;
  pending[first](reply(2, savedFirst));
  assert.deepEqual(await jobs[first], {fresh: true, ok: !savedFirst});
  assert.equal(temp(1, 2), 65);
  assert.equal(chartOkAt, savedFirst ? 0 : 1000);

  dayIdx = 1;  // A person selects a day between the two replies.
  now = 2000;
  pending[1 - first](reply(last, savedLast));
  const result = await jobs[1 - first];
  const checked = !savedLast && last >= 2;
  assert.equal(D.built, built(Math.max(2, last)));
  assert.equal(temp(1, 2), last === 3 ? 70 : 65);
  assert.equal(dayIdx, last === 3 ? null : 1);
  assert.equal(dayPick, last === 3 ? 2 : 1);
  assert.equal(chartOkAt, checked ? 2000 : savedFirst ? 0 : 1000);
  assert.deepEqual(result, {fresh: last === 3, ok: checked});
}

process.exitCode = 1;  // An unresolved promise must not look like success.
(async () => {
  let passed = 0;
  for (const first of [0, 1]) for (const savedFirst of [false, true])
    for (const savedLast of [false, true]) for (const last of [1, 2, 3]) {
      try { await run(first, savedFirst, savedLast, last); passed++; }
      catch (e) { console.error({first, savedFirst, savedLast, last}, e.message); }
    }
  console.log(`${passed}/24 overlapping refresh cases passed`);
  assert.equal(passed, 24);
  process.exitCode = 0;
})().catch(e => { console.error(e); process.exitCode = 1; });
"""
subprocess.run(["node", "-"], input=source + test, text=True, check=True, timeout=30)
