"""Run python3 tools/test_late_answer.py [web directory] with Node 18+.

Exercise startup, refresh, the temperature sampler and the chart's age. No browser, network or data files are needed.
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
    + section("const TZ = 'America/Los_Angeles'", "const laMin")
    + section("const tempsBlend =", "const tempsLabel =")
    + section("let chartOkAt", "function headsList(")
    + section("async function pullWhole(", "let refreshing")
)

test = r"""
const assert = require('node:assert/strict');
const noop = () => {}, S = {}, water = {redraw: noop};
for (const name of [
  'keepWaters', 'renderAlerts', 'mapToPort', 'planPortUI', 'drawMarks', 'drawSaved',
  'drawBorder', 'loadTides', 'loadForecast', 'loadCatches', 'wetGo', 'farAgain',
  'pendFinish', 'bajaWanted', 'wxLiveOn', 'loadMpa', 'loadStruct', 'loadPipes',
  'drawBlocks', 'loadPlaces', 'loadRock', 'loadUsgs', 'homeHook', 'planInit', 'freshWind',
  'creditWater', 'copyYears', 'buildLines', 'buildMarkers', 'buildBuoyTags', 'renderSpots',
  'renderToday', 'computeRange', 'apply', 'legend', 'shelf', 'dayUI', 'spotsNote',
  'loadNow', 'loadCurrents', 'loadAlerts', 'loadWind', 'loadBait', 'loadLandings', 'loadStorms'
]) globalThis[name] = noop;
let D, temp, depth, chlNow, chlAge, playT, NOWD, dayIdx, HIST, histP, PAST, pastP, pastBad,
    curSel, dayPick, shelfOf, loadBad, now;
const navigator = {onLine: true, serviceWorker: {controller: {}}};
const document = {body: {dataset: {}}}, $ = () => ({}), esc = String;
const NATIVE = false, mfAsked = false, tideFor = null, form = null;
const loadBlocks = async () => {}, soon = p => p, lab = String, nOf = n => n + ' days';
const setTimeout = noop, clearTimeout = noop;
let SP, wetIn, wetHere;
globalThis.Date = class extends Date {
  constructor(...args) { super(...(args.length ? args : [now])); }
  static now() { return now; }
};
const pending = [];
const fetch = url => new Promise(resolve => {
  assert.ok(['data/app.json', 'data/spots.json'].includes(url));
  pending.push(resolve);
});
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

const ports = () => Response.json({ports: [{n: 'Pier A', lat: 1}], spots: []});
const startTime = Date.parse('2029-01-05T20:00Z');
const tick = () => new Promise(resolve => setImmediate(resolve));
function reset() {
  D = temp = null;
  SP = {ports: [], spots: []};
  S.port = 0;
  now = startTime;
  navigator.onLine = true;
  document.body.dataset = {};
  pending.length = dayPick = chartOkAt = 0;
}
async function openChart(n, saved = false) {
  const opening = load();
  pending[0](ports());
  pending[1](reply(n, saved));
  await opening;
  assert.equal(document.body.dataset.ready, '1');
  assert.equal(D.built, built(n));
  pending.length = 0;
}
async function refresh(r, manual = true) {
  const job = refreshData(manual);
  pending.shift()(r);
  return job;
}
const cases = {
  async savedStart() {
    await openChart(2, true);
    assert.equal(temp(1, 2), 65);
    assert.equal(chartOkAt, 0);
    assert.equal(tempsLook().unchecked, true);
  },
  async offlineRetryThenOnline() {
    navigator.onLine = false;
    const job = refreshData(true);
    pending.shift()(ports());
    pending.shift()(reply(2, true));
    assert.deepEqual(await job, {fresh: true, ok: false});
    assert.equal(chartNewest(), false);
    navigator.onLine = true;
    assert.equal(chartNewest(), false);
    assert.deepEqual(await refresh(reply(2, false)), {fresh: false, ok: true});
    assert.equal(chartNewest(), true);
  },
  async waitingForHarbors() {
    const opening = load();
    pending[1](reply(2, false));
    await tick();
    assert.equal(chartNewest(), false);
    now += 4 * 36e5;
    pending[0](ports());
    await opening;
    assert.equal(chartOkAt, startTime);
    assert.equal(chartNewest(), false);
  },
  async olderChartLast() {
    const slow = load(), fast = load();
    pending[0](ports());
    pending[2](ports());
    pending[3](reply(3, true));
    await fast;
    now += 1000;
    pending[1](reply(2, false));
    await slow;
    assert.equal(D.built, built(3));
    assert.equal(temp(1, 2), 70);
    assert.equal(chartNewest(), false);
  },
  async olderHarborsLast() {
    const slow = refreshData(true), fast = load();
    pending[1](reply(2, false));
    await tick();
    pending[2](ports());
    pending[3](reply(3, true));
    await fast;
    now += 1000;
    pending[0](ports());
    assert.deepEqual(await slow, {fresh: false, ok: false});
    assert.equal(D.built, built(3));
    assert.equal(temp(1, 2), 70);
    assert.equal(chartNewest(), false);
  },
  async newerSavedCopy() {
    await openChart(2);
    assert.equal(chartNewest(), true);
    now += 1000;
    assert.deepEqual(await refresh(reply(3, true)), {fresh: true, ok: false});
    assert.equal(chartNewest(), false);
    assert.equal(tempsLook().unchecked, true);
    assert.equal(temp(1, 2), 70);
  },
  async hourlyUpdate() {
    await openChart(2, true);
    now += 36e5;
    assert.deepEqual(await refresh(reply(3), false), {fresh: true, ok: true});
    assert.equal(temp(1, 2), 70);
    assert.equal(chartOkAt, now);
    assert.equal(tempsLook().old, true);
    assert.equal(tempsLook().days, 3);
  },
  async sourceWentBack() {
    await openChart(3);
    now += 4 * 36e5;
    assert.deepEqual(await refresh(reply(1), false), {fresh: false, ok: false});
    assert.equal(temp(1, 2), 70);
    assert.equal(chartOkAt, startTime);
    assert.equal(tempsLook().unchecked, true);
  },
  async sameInstant() {
    await openChart(2, true);
    now += 1000;
    const same = {...chart(1), built: '2029-01-01T16:00:00-08:00'};
    assert.deepEqual(await refresh(Response.json(same)), {fresh: false, ok: true});
    assert.equal(temp(1, 2), 65);
    assert.equal(chartOkAt, now);
  },
  async missingDate() {
    await openChart(3, true);
    const bad = {...chart(1), built: 'unknown'};
    assert.deepEqual(await refresh(Response.json(bad)), {fresh: false, ok: false});
    assert.equal(temp(1, 2), 70);
    assert.equal(chartOkAt, 0);
  },
  async oldObservation() {
    const r = {...chart(3), built: new Date().toISOString(), stats: {fromSharp: '2029-01-01'}};
    await openChart(1, true);
    assert.deepEqual(await refresh(Response.json(r)), {fresh: true, ok: true});
    assert.equal(tempsLook().days, 4);
    assert.equal(tempsLook().old, true);
    assert.equal(tempsLook().late, true);
  }
};
process.exitCode = 1;  // An unresolved promise must not look like success.
(async () => {
  let passed = 0;
  for (const first of [0, 1]) for (const savedFirst of [false, true])
    for (const savedLast of [false, true]) for (const last of [1, 2, 3]) {
      try { await run(first, savedFirst, savedLast, last); passed++; }
      catch (e) { console.error({first, savedFirst, savedLast, last}, e.message); }
    }
  console.log(`${passed}/24 overlapping refresh cases passed`);
  let extra = 0;
  for (const [name, check] of Object.entries(cases)) {
    reset();
    try { await check(); extra++; }
    catch (e) { console.error(name, e.message); }
  }
  console.log(`${extra}/${Object.keys(cases).length} startup and age cases passed`);
  assert.equal(passed, 24);
  assert.equal(extra, Object.keys(cases).length);
  process.exitCode = 0;
})().catch(e => { console.error(e); process.exitCode = 1; });
"""
subprocess.run(["node", "-"], input=source + test, text=True, check=True, timeout=30)
