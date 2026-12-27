"""Run python3 tools/test_chart_dates.py with Node 18+ and invented grids, offline."""

import re
import subprocess
from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / 'web/app.js').read_text(encoding='utf-8')


def block(first, after):
    start = APP.index('\n' + first)
    return APP[start:APP.index('\n' + after, start + 1)]


COMMON = """
const assert = require('node:assert/strict');
const grid = {lon0:-120, lat0:31, nx:2, ny:2, res:1};
const pack = (n, t='t8') => t + ':' + Buffer.from([n,n,n,n]).toString('base64');
const data = {built:'2027-05-24T10:00Z', days:['May 22'], sdays:['2027-05-22'],
  stats:{fromSharp:'2027-05-22'}, range:[60,80], grid, temp:pack(80), depth:pack(6,'q8'),
  land:[], rings:[], buoys:[], contFm:[], headline:{buoyEnd:'time'}};
const noop = () => {}, creditWater = noop, copyYears = noop, soon = x => x, S = {port:0};
let D = null, dayIdx = null, NOWD = null, temp, depth, chlAge, chlNow, SP = {ports:[]};
""" + block('const TZ =', '// ---------- color ramps')


def check_catches():
    production = '\n'.join([
        *re.findall(r'^const (?:tempsDay|tempsBlend|fmtMonDay|todayTemp) = .*$', APP, re.M),
        block('function moon(date)', 'let tideData ='),
        block('function validReportDay', '// Shared source'),
        block('async function captureConditions', '// what you saw'),
        block('function condRows', '// v0.36.0 (Log book slice 6)'),
        block('function sstChart', 'const nmTxt ='),
        block('async function chartFrom', 'async function load()'),
    ])
    cases = """
const visibleSpots = () => [], loadBlocks = async () => {}, blockAt = noop, sunPhase = noop;
const C = null, nearestObs = noop, curDesc = noop, depthAt = () => null, tideAt = async () => {};
const MOON_ICON = {}, ROW_KEY = {}, filledText = noop;
(async () => {
  const when = Date.parse('2027-05-24T20:00Z');
  Date.now = () => when;
  useChart(await chartFrom(Response.json(data)));
  function baja(g, day) {
    BT = {...g, top:g.lat0+1, day, f:sampler(unpack(pack(190)), 100, -9000, g)};
  }
  const south = {...grid, lon0:-115, lat0:26};
  baja(south, '2027-05-17');
  const read = (lat, lng) => captureConditions({lat, lng}, when);
  const main = await read(31.44, -119.6), other = await read(26.44, -114.6);
  assert.deepEqual(main.sst, {f:63, day:'2027-05-22'});
  assert.deepEqual(other.sst, {f:74, day:'2027-05-17'});
  assert.equal(condRows(other, when)[0][1], '74.0°F, chart of May 17');
  D.stats = {src:'blend', blendDay:'2027-05-21'};
  NOWD = {temp}; dayIdx = 0; temp = () => 49;
  assert.deepEqual((await read(31.44, -119.6)).sst, {f:63, day:'2027-05-21', src:'blend'});
  assert.deepEqual((await read(26.44, -114.6)).sst, other.sst);
  baja(south, null);
  assert.equal(condRows(await read(26.44, -114.6), when)[0][1], '74.0°F');
  baja(grid, '2027-05-17');
  assert.deepEqual((await read(31, -119.6)).sst, other.sst);
  assert.equal(condRows(await read(31.075, -119.6), when)[0][1], '68.5°F');
  baja(grid, '2027-05-21');
  assert.deepEqual((await read(31.075, -119.6)).sst, {f:68.5, day:'2027-05-21'});
  assert.deepEqual(other.sst, {f:74, day:'2027-05-17'});
  console.log('Catch readings and chart labels: 10/10');
})();
"""
    subprocess.run(['node'], input=COMMON + production + cases, text=True, check=True)


def check_startup():
    production = block('async function chartFrom', '// ↻ Refresh')
    cases = """
const $ = () => ({}), esc = String, document = {body:{dataset:{}}}, water = {redraw:noop};
const NATIVE = false, mfAsked = false, measuring = false, setTimeout = noop, clearTimeout = noop;
const loadBlocks = async () => null, wxLiveOn = noop, bajaWanted = noop;
let loadBad = false, wetIn, wetHere, form, chartOkAt, playT, HIST, histP, PAST, pastP, pastBad;
let curSel, dayPick = 0, shelfOf, starts, draws;
const planInit = () => starts++, buildLines = () => draws++;
for (const name of [
  'keepWaters renderAlerts loadAlerts mapToPort planPortUI buildMarkers buildBuoyTags drawMarks',
  'drawSaved renderSpots renderToday computeRange apply drawBorder loadCurrents loadNow loadTides',
  'loadForecast loadCatches wetGo farAgain pendFinish loadWind loadBait loadLandings loadStorms',
  'loadMpa loadStruct loadPipes drawBlocks loadPlaces loadRock loadUsgs homeHook toast',
  'legend shelf dayUI spotsNote'
].join(' ').split(' ')) global[name] = noop;
const requests = [];
const pullWhole = async file => file.includes('spots') ? Response.json({ports:[{n:'Test'}]}) :
  new Promise(resolve => requests.push(resolve));
const old = {...data, built:'2027-05-20T10:00Z', temp:pack(80)};
const latest = {...data, temp:pack(180)};
const saved = body => Response.json(body, {headers:{'X-SFC-Saved':'1'}});
(async () => {
  for (const refreshFirst of [false, true]) {
    for (const order of ['saved first', 'live first', 'same build']) {
      D = null; SP = {ports:[]}; chartOkAt = starts = draws = requests.length = 0;
      document.body.dataset = {};
      const calls = [load(), refreshData(true)];
      const first = Number(refreshFirst), second = 1 - first;
      const cached = saved(order === 'same build' ? latest : old), live = Response.json(latest);
      requests[first](order === 'live first' ? live : cached);
      await calls[first];
      assert.equal(!!chartOkAt, order === 'live first');
      requests[second](order === 'live first' ? cached : live);
      await calls[second];
      assert.equal(D.built, latest.built, order);
      assert.equal(temp(31.44, -119.6), 73, order);
      assert.ok(chartOkAt);
      assert.equal(starts, 1);
      assert.equal(draws, order === 'saved first' ? 2 : 1);
      if (refreshFirst === (order === 'live first')) {
        assert.deepEqual(await calls[1], {ok:true, fresh:order !== 'same build'});
      }
    }
  }
  console.log('Concurrent chart loads: 6/6');
})();
"""
    subprocess.run(['node'], input=COMMON + production + cases, text=True, check=True)


if __name__ == '__main__':
    check_catches()
    check_startup()
