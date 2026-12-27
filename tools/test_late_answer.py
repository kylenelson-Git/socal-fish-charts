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
    + section("const fmtWkd =", "const curWhen =")
    + section("const under = (at, ms)", "\n") + "\n"
    + section("let chartOkAt", "function renderHeads(")
    + section("let HIST =", "$('#ovPick').onclick")
    + section("async function pullWhole(", "\n$$('[data-refresh]')")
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
  'renderToday', 'computeRange', 'legend', 'spotsNote', 'paintStamp', 'rdFresh', 'upNow',
  'bajaView', 'loadMarine', 'loadLive', 'fbFlush', 'tidePrefetch', 'crewPoll', 'curWhen',
  'loadNow', 'loadCurrents', 'loadAlerts', 'loadWind', 'loadBait', 'loadLandings', 'loadStorms'
]) globalThis[name] = noop;
let D, temp, depth, chlNow, chlAge, PAST, pastP, pastBad, curSel, dayPick, shelfOf,
    loadBad, now, tbBaja, message, finish, shelfDay;
const navigator = {onLine: true, serviceWorker: {controller: {}}};
const document = {body: {dataset: {}}}, boxes = {}, $$ = () => [], esc = String;
const $ = id => boxes[id] ??= {classList: {toggle: noop, remove: noop}, setAttribute: noop};
const setIc = (e, text) => e.textContent = text, tempsOn = () => true, apply = () => dayUI();
const shelf = of => { shelfOf = of; if (of) shelfDay = tempsLook().day; };
const toast = text => message = text, swCheck = () => new Promise(resolve => finish = resolve);
const alertsAt = 0, alertsFailed = false, windOkAt = 0, fcOkAt = 0;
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
  assert.ok(['data/app.json', 'data/spots.json', 'data/history.json'].includes(url));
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
  dayIdx = NOWD = HIST = histP = shelfOf = shelfDay = message = finish = null;
  SP = {ports: [], spots: []};
  S.port = 0;
  S.ov = 'temp';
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
async function changedChart(before, after, signal = true) {
  await openChart(3);
  D.stats = before;
  const job = refreshAll();
  pending.shift()(Response.json({...chart(4), built: new Date().toISOString(), stats: after}));
  if (!signal) await refresh(Response.json({...chart(5), built: new Date(now + 1000).toISOString(), stats: before}), false);
  finish();
  await job;
  assert.match(message, /Chart updated/);
  assert.doesNotMatch(message, /New temps|about every hour/);
  assert.match(message, /Couldn’t check warnings, forecasts and wind/);
}
const cases = {
  async unchangedObservations() {
    const day = {fromSharp: '2028-12-29'};
    await changedChart(day, day);
    assert.match(message, /7 days old/);
  },
  async intentionalReissue() {
    await changedChart({fromSharp: '2029-01-05'}, {fromSharp: '2029-01-01'});
    assert.match(message, /4 days old/);
    assert.equal(D.stats.fromSharp, '2029-01-01');
  },
  async blendOnly() {
    await changedChart({fromSharp: '2029-01-05'}, {src: 'blend', blendDay: '2029-01-03'});
    assert.match(message, /blend.*2 days old/i);
  },
  async blendWithSharpMetadata() {
    await changedChart({}, {src: 'blend', blendDay: '2028-12-31', fromSharp: '2029-01-05'});
    assert.match(message, /blend.*5 days old/i);
  },
  async noObservationDate() {
    await changedChart(undefined, undefined);
    assert.match(message, /age unknown/i);
  },
  async impossibleObservationDay() {
    await changedChart({}, {fromSharp: '2028-11-31'});
    assert.match(message, /age unknown/i);
  },
  async futureObservationDay() {
    await changedChart({}, {fromSharp: '2029-01-06'});
    assert.match(message, /age unknown/i);
  },
  async sameDayAgain() {
    const same = {fromSharp: '2029-01-05'};
    await changedChart(same, same);
    assert.match(message, /today/i);
  },
  async finalChartWins() {
    await changedChart({fromSharp: '2028-12-29'}, {fromSharp: '2029-01-05'}, false);
    assert.match(message, /7 days old/);
  },
  async savedFallbackMessage() {
    await openChart(2, true);
    const job = refreshAll();
    pending.shift()(reply(2, true));
    finish();
    await job;
    assert.equal(temp(1, 2), 65);
    assert.equal(message, 'Couldn’t reach the server. Showing what’s saved on your phone. Try again in a minute.');
  },
  async connectionFailureMessage() {
    await openChart(2);
    const job = refreshAll();
    pending.shift()(Promise.reject(new TypeError('No connection')));
    finish();
    await job;
    assert.equal(temp(1, 2), 65);
    assert.equal(message, 'Couldn’t reach the server. Showing what’s saved on your phone. Try again in a minute.');
  },
  async newerStartupAfterDayPick() {
    const slow = load(), fast = refreshData(true);
    pending[1](reply(3));
    await tick();
    pending[2](ports());
    pending[3](reply(2, true));
    await fast;
    const latePorts = pending[0];
    pending.length = 0;
    const history = loadHist();
    pending.shift()(Response.json({days: [{day: '2028-12-30', t: chart(1).temp}]}));
    await history;
    await setDay(0);
    shelf('temps');
    assert.equal(temp(1, 2), 60);
    assert.equal(todayTemp()(1, 2), 65);
    assert.match($('#tbNote').textContent, /2028-12-30/);
    latePorts(ports());
    await slow;
    assert.equal(temp(1, 2), 70);
    assert.equal(todayTemp()(1, 2), 70);
    assert.equal(dayIdx, null);
    assert.equal(HIST, null);
    assert.equal(NOWD, null);
    assert.equal(shelfDay, '2029-01-02');
    assert.match($('#tbNote').textContent, /2029-01-02/);
    await setDay(null);
    assert.equal(temp(1, 2), 70);
  },
  async savedDuringManualRefresh() {
    await openChart(1, true);
    const job = refreshAll();
    pending.shift()(reply(2));
    await tick();
    assert.equal(temp(1, 2), 65);
    await refresh(reply(3, true), false);
    finish();
    await job;
    assert.equal(temp(1, 2), 70);
    assert.equal(chartNewest(), false);
    assert.doesNotMatch(message, /reach the server|Updated|New temps|checked just now/);
    assert.match(message, /saved|confirm/i);
  },
  async olderLiveReply() {
    await openChart(3, true);
    const job = refreshAll();
    pending.shift()(reply(2));
    finish();
    await job;
    assert.equal(temp(1, 2), 70);
    assert.doesNotMatch(message, /reach the server|Updated|New temps/);
    assert.match(message, /saved|confirm/i);
  },
  async clockSetBack() {
    await openChart(2);
    assert.equal(chartNewest(), true);
    now -= 36e5;
    assert.equal(chartNewest(), false);
    await refresh(reply(2));
    assert.equal(chartNewest(), true);
    assert.equal(chartOkAt, now);
  },
  async sameDayStartAndUpdate() {
    now = Date.parse('2029-01-03T01:00Z');
    await openChart(3);
    assert.equal(tempsLook().days, 0);
    assert.equal(chartNewest(), true);
    D.stats = {fromSharp: '2029-01-01'};
    const job = refreshAll();
    pending.shift()(Response.json({...chart(4), built: new Date().toISOString(), stats: {fromSharp: '2029-01-02'}}));
    finish();
    await job;
    assert.equal(todayTemp()(1, 2), 75);
    assert.match(message, /Updated.*New temps/);
  },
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
