#!/usr/bin/env python3
"""Run Home's Water, Tide and Next days loaders and rendering with invented data. Requires Node."""
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def section(source, start, end):
    i = source.index(start)
    return source[i:source.index(end, i)]


def app_sources(root=ROOT):
    app = (root / "web/app.js").read_text()
    home = (root / "web/home.js").read_text()
    bridge = app[app.index("window.sfcHomeStart({"):]
    return {
        "NOW": section(app, "let NOW = null", "function qcLine("),
        "TIDES": section(app, "let tideData = null", "function renderTides("),
        "FORECAST": section(app, "const isoDur = ", "// the harbor's wind forecast and the marine text"),
        "WIND": section(app, "async function loadWind()", "// ---------- upwelling outlook"),
        "BRIDGE": (
            section(bridge, "get W() { return W; }", ",\n")
            + ", " + section(bridge, "get tideData() { return tideData; }", ",\n")
            + ", " + section(bridge, "    get S() { return S; }, get SP()", "    get SST()")
        ),
        "UPCOMING": section(home, "  const fcKey = ", "  function nextTide()"),
        "DAYS": section(home, "  const OUT20 = ", "  // the home port's name"),
        "CELLS": section(home, "  const OLD_H = ", "  // Try again,"),
        "ALERTS": section(home, "  function drawAlert()", "  const when = "),
    }


PROGRAM = r"""
const assert = require('node:assert/strict');
const test = require('node:test');

function setup() {
  const dataTime = globalThis.Date.parse('2026-12-26T10:00:00Z');
  class Date extends globalThis.Date {
    constructor(...args) { super(...(args.length ? args : [dataTime])); }
    static now() { return dataTime; }
  }
  const harbor = { n: 'Dana Point Harbor', lat: 33, lon: -118, tide: ['test1', 'Test Station'] };
  const other = { n: 'Sample Harbor', lat: 33.5, lon: -118, tide: ['test2', 'Other Station'] };
  const mx = { n: 'Sample South', lat: 31, lon: -118, tide: null, mx: true };
  const S = { port: 0 }, SP = { ports: [harbor, other, mx] }, D = {}, C = null;
  const CFG = { tideApi: 'https://test.invalid/tides', tides: {} };
  const navigator = { onLine: true };
  const LIVE = [], COMPASS = 'N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split(' ');
  const L = { latLng: (lat, lng) => ({ lat, lng }) };
  const nmBetween = (a, b) => Math.hypot(a.lat - b.lat, a.lng - b.lng) * 60;
  const laDay = d => d.toISOString().slice(0, 10);
  const laParts = d => ({ year: d.getUTCFullYear(), month: d.toISOString().slice(5, 7),
    day: d.toISOString().slice(8, 10), hour: d.getUTCHours(), minute: d.toISOString().slice(14, 16) });
  const laInputMs = s => Date.parse(s + 'Z'), dayFrom = (d, n) => laDay(new Date(Date.parse(d) + n * 864e5));
  const fmtClock = new Intl.DateTimeFormat('en', { timeZone: 'UTC', timeStyle: 'short' });
  const fmtWkd = new Intl.DateTimeFormat('en', { timeZone: 'UTC', weekday: 'short' });
  const esc = v => String(v).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  const emo = esc, setIc = () => {}, qcLine = () => '', wkd = d => fmtWkd.format(d);
  const make = () => ({
    attrs: {}, children: [], hidden: false, innerHTML: '',
    setAttribute(k, v) { this.attrs[k] = v; },
    append(...x) { this.children.push(...x); },
    replaceChildren(...x) { this.children = x; },
  });
  const els = new Map();
  const $ = key => {
    if (key === '#homeRetry') return null;
    if (!els.has(key)) els.set(key, make());
    return els.get(key);
  };
  const line = $('#line'), chip = $('#warnChip'), table = $('table'), box = $('#nextDays');
  chip.querySelector = () => $('.ht');
  box.querySelector = $;
  const document = { createElement: make };
  const port = () => SP.ports[S.port], portSet = () => true, curAt = () => null;
  const dataReady = true, failed = false, when = t => fmtClock.format(t);
  const stormHits = () => [], stormTitle = () => '';
  let warning = false, sat = null;
  const todayTemp = () => sat == null ? null : () => sat, tempsDay = () => '2026-12-24';
  const harborWindAlert = () => warning ? {
    dir: 'NW', lo: 25, hi: 35, gust: 40, event: 'Gale Warning',
  } : null;
  const storage = new Map();
  const store = {
    get: (k, fallback) => storage.has(k) ? structuredClone(storage.get(k)) : fallback,
    set(k, v) { storage.set(k, structuredClone(v)); return true; },
  };
  const localStorage = {
    get length() { return storage.size; },
    key: i => 'sfc.' + [...storage.keys()][i],
    removeItem: k => storage.delete(k.slice(4)),
  };
  const fetches = [];
  const fetch = (path, opt) => new Promise((resolve, reject) => {
    fetches.push({ path, resolve, reject });
    opt?.signal?.addEventListener('abort', () => reject(new Error('timed out')), { once: true });
  });
  const timers = new Map();
  let timer = 0;
  const setTimeout = fn => { timers.set(++timer, fn); return timer; };
  const clearTimeout = id => timers.delete(id);
  const runTimers = () => { for (const [id, fn] of [...timers]) { timers.delete(id); fn(); } };
  const renderTides = () => {}, renderBoat = () => {}, renderMarine = () => {};
  const planDaysUI = () => {}, planNewer = () => {}, upUI = () => {}, rdFresh = () => {};
  const tempsOn = () => false, lastPlan = null, issuedMs = Date.parse;
  const renderForecast = () => homeHook('draw');
  let W = null, wxF = null, wxAtNow = null;
  const WCH = [], wxMasks = new Map();
  const series = (value, long = false) => Array.from({ length: long ? 32 : 16 },
    (_, i) => [dataTime + (i - 1) * 3 * 36e5, 3 * 36e5, value]);
  const wxAsForecast = () => W?.sample || null;
  const homeHook = kind => { if (kind === 'draw') draw(); };
  /* NOW */
  /* TIDES */
  /* FORECAST */
  /* WIND */
  const A = {
    /* BRIDGE */
    laInputMs, fcSaved, fcMade, wxAsForecast, fcNow, tempsDay, lab: d => d,
    tempsLook: () => ({ stale: true }), get homeMx() { return !!port().mx; },
    areaBanners: () => warning ? [{ warn: true, title: 'Gale Warning', detail: 'Sample waters' }] : [],
  };
  /* UPCOMING */
  /* DAYS */
  /* CELLS */
  /* ALERTS */

  function draw() { drawLine(); drawDays(); drawAlert(); }
  function cell(label) {
    const matches = [...line.innerHTML.matchAll(/<span class="hcell[^"]*"><span class="hlab">([^<]+)<\/span>(.*?)<\/span>(?=<span class="hrule"|$)/g)];
    const html = matches.find(x => x[1] === label)?.[2] ?? '';
    return { html, sub: html.match(/<span class="hsub(?: old)?">([^<]+)/)?.[1] };
  }
  const row = key => table.innerHTML.match(new RegExp('<tr data-row="' + key + '">(.*?)</tr>'))?.[1] ?? '';
  function reply(i, data, { saved = false, status = 200 } = {}) {
    fetches[i].resolve(new Response(JSON.stringify(data), {
      status, headers: saved ? { 'X-SFC-Saved': '1' } : {},
    }));
  }
  const reading = hours => ({ id: '46000', name: 'Test Buoy', lat: 33, lon: -118, waterF: 62.3,
    waterT: new Date(dataTime - hours * 36e5).toISOString().slice(0, 16) + 'Z' });
  const tide = { t: '2026-12-26 13:15', v: 4.2, h: true };
  const tideReply = { predictions: [{ t: tide.t, v: '4.2', type: 'H' }] };
  const grid = 'https://test.invalid/grid';
  function readyGrid() { store.set(fcKey().replace('fc.', 'fcgrid.'), grid); }
  function point(hours, covered = true) {
    const values = v => ({ values: covered ? series(v).map(([t, , value]) =>
      ({ validTime: new Date(t).toISOString() + '/PT3H', value })) : [] });
    return { properties: { updateTime: new Date(dataTime - hours * 36e5).toISOString(),
      windSpeed: values(22.224), waveHeight: values(1.22) } };
  }
  function savedPoint(hours, covered = true) {
    store.set(fcKey(), { at: dataTime - 120e3, updated: point(hours).properties.updateTime,
      wind: covered ? series(22.224) : [], wave: covered ? series(1.22) : [] });
  }
  function windMap(hours, covered = true) {
    return { built: new Date(dataTime - hours * 36e5).toISOString(),
      t: [new Date(dataTime).toISOString()], s: ['X'], w: ['X'],
      sample: covered ? { wind: series(27.78, true), wave: series(1.22, true) } : null };
  }
  return {
    loadNow, loadTides, loadForecast, loadWind, cell, row, draw, navigator, reply, reading, fetches,
    tideReply, readyGrid, point, savedPoint, windMap, runTimers,
    tideSaved(begin = '20261225', time = tide.t) {
      store.set('tide.test1.' + begin, [{ ...tide, t: time }]);
    },
    select(port) { S.port = port; draw(); },
    setSatellite(value) { sat = value; draw(); },
    warn() { warning = true; draw(); },
    aria: () => line.attrs['aria-label'],
    warning: () => chip.hidden ? null : chip.attrs['aria-label'],
    planWater: () => lineCells().cells.find(c => c.label === 'Water'),
  };
}
function wide(app, row, text) {
  assert.match(app.row(row), new RegExp('<td colspan="3" class="hdno">' + text + '</td>'), row);
}
function httpError(app, i) { app.reply(i, {}, { status: 503 }); }

test('Water stays loading while the buoy response body is pending', async () => {
  const app = setup();
  const ask = app.loadNow();
  let finish;
  app.fetches[0].resolve({ ok: true, headers: new Headers(), json: () => new Promise(r => { finish = r; }) });
  await new Promise(setImmediate);
  assert.equal(app.cell('Water').sub, 'Loading…');
  assert.match(app.aria(), /water, loading/i);
  assert.equal(app.planWater().sub, 'Didn’t load');
  finish({ stations: [app.reading(0.5)] });
  await ask;
  assert.equal(app.cell('Water').sub, 'Surface');
});

test('Water distinguishes failure, retry and no signal', async () => {
  const app = setup(), first = app.loadNow();
  httpError(app, 0);
  await first;
  assert.equal(app.cell('Water').sub, 'Didn’t load');
  assert.match(app.aria(), /water, didn’t load/i);
  const retry = app.loadNow();
  assert.equal(app.cell('Water').sub, 'Loading…');
  app.navigator.onLine = false;
  app.draw();
  assert.equal(app.cell('Water').sub, 'No signal');
  app.fetches[1].reject(new TypeError('offline'));
  await retry;
  assert.equal(app.cell('Water').sub, 'No signal');
});

test('Water reports no signal if the saved buoy file has no local water reading', async () => {
  const app = setup();
  app.navigator.onLine = false;
  const ask = app.loadNow();
  app.reply(0, { stations: [] }, { saved: true });
  await ask;
  assert.equal(app.cell('Water').sub, 'No signal');
});

test('Water ages a young saved buoy reading while Plan and warning stay intact', async () => {
  const app = setup(), ask = app.loadNow();
  app.warn();
  assert.match(app.warning(), /Gale Warning/);
  assert.equal(app.cell('Wind').sub, 'Gale Warning');
  app.reply(0, { stations: [app.reading(0.5)] }, { saved: true });
  await ask;
  assert.equal(app.cell('Water').sub, '30 min old');
  assert.match(app.cell('Water').html, /62\.3°/);
  assert.match(app.aria(), /water 62\.3 degrees, 30 minutes old/);
  assert.match(app.warning(), /Gale Warning/);
  assert.equal(app.planWater().sub, 'Surface');
  const stale = app.loadNow();
  app.reply(1, { stations: [app.reading(13)] }, { saved: true });
  await stale;
  assert.equal(app.cell('Water').sub, 'Over 12 h old');
  app.setSatellite(61);
  assert.equal(app.cell('Water').sub, 'Satellite, 2026-12-24');
});

test('Tide waits for the prediction body, then shows the next tide', async () => {
  const app = setup(), ask = app.loadTides();
  let finish;
  app.fetches[0].resolve({ ok: true, json: () => new Promise(r => { finish = r; }) });
  await new Promise(setImmediate);
  assert.equal(app.cell('Tide').sub, 'Loading…');
  assert.match(app.aria(), /next tide, loading/i);
  finish(app.tideReply);
  await ask;
  assert.equal(app.cell('Tide').sub, '4.2 ft');
  assert.match(app.aria(), /prediction, next tide high, 4\.2 feet/);
});

test('Tide distinguishes failure, retry, no signal and no station', async () => {
  const app = setup(), first = app.loadTides();
  httpError(app, 0);
  await first;
  assert.equal(app.cell('Tide').sub, 'Didn’t load');
  const retry = app.loadTides();
  assert.equal(app.cell('Tide').sub, 'Loading…');
  app.navigator.onLine = false;
  app.draw();
  assert.equal(app.cell('Tide').sub, 'No signal');
  app.fetches[1].reject(new TypeError('offline'));
  await retry;
  assert.equal(app.cell('Tide').sub, 'No signal');
  app.select(2);
  await app.loadTides();
  assert.equal(app.cell('Tide').sub, 'No data');
});

test('Tide marks a saved prediction visually and in its spoken summary', async () => {
  const app = setup();
  app.navigator.onLine = false;
  app.tideSaved();
  await app.loadTides();
  assert.match(app.cell('Tide').html, /4\.2 ft/);
  assert.match(app.cell('Tide').html, /Saved/);
  assert.match(app.aria(), /saved prediction, next tide high/);
  assert.equal(app.fetches.length, 0);
});

test('Tide answers for the selected harbor even when the other harbor is late', async () => {
  const app = setup(), first = app.loadTides();
  app.select(1);
  const second = app.loadTides();
  app.reply(0, app.tideReply);
  await first;
  assert.equal(app.cell('Tide').sub, 'Loading…');
  httpError(app, 1);
  await second;
  assert.equal(app.cell('Tide').sub, 'Didn’t load');
});

test('Next days distinguishes each row’s failure, retry and no signal', async () => {
  const app = setup();
  app.readyGrid();
  const near = app.loadForecast(), out = app.loadWind();
  app.draw();
  wide(app, 'near', 'Loading…');
  wide(app, 'out', 'Loading…');
  httpError(app, 0);
  await near;
  wide(app, 'near', 'Didn’t load');
  wide(app, 'out', 'Loading…');
  httpError(app, 1);
  await out;
  wide(app, 'out', 'Didn’t load');
  const nearRetry = app.loadForecast(), outRetry = app.loadWind();
  wide(app, 'near', 'Loading…');
  wide(app, 'out', 'Loading…');
  app.navigator.onLine = false;
  app.draw();
  wide(app, 'near', 'No signal');
  wide(app, 'out', 'No signal');
  app.fetches[2].reject(new TypeError('offline'));
  app.fetches[3].reject(new TypeError('offline'));
  await Promise.all([nearRetry, outRetry]);
  wide(app, 'near', 'No signal');
  wide(app, 'out', 'No signal');
});

test('Next days waits for wind data even after the caller’s 20-second limit', async () => {
  const app = setup(), ask = app.loadWind();
  let finish;
  app.fetches[0].resolve({ ok: true, headers: new Headers(), json: () => new Promise(r => { finish = r; }) });
  await new Promise(setImmediate);
  app.runTimers();
  await ask;
  wide(app, 'out', 'Loading…');
  finish(app.windMap(0.5));
  await new Promise(setImmediate);
  assert.match(app.row('out'), /15 knots/);
  assert.doesNotMatch(app.row('out'), /Saved|Loading|Didn’t load/);
});

test('Next days keeps the point row loading through lookup and body parsing', async () => {
  const app = setup();
  app.savedPoint(0.5, false);
  const ask = app.loadForecast(true);
  assert.match(app.fetches[0].path, /\/points\//);
  wide(app, 'near', 'Loading…');
  app.reply(0, { properties: { forecastGridData: 'https://test.invalid/grid' } });
  await new Promise(setImmediate);
  let finish;
  app.fetches[1].resolve({ ok: true, headers: new Headers(), json: () => new Promise(r => { finish = r; }) });
  await new Promise(setImmediate);
  wide(app, 'near', 'Loading…');
  finish(app.point(0.5));
  await ask;
  assert.match(app.row('near'), /12 knots/);
  assert.doesNotMatch(app.row('near'), /Saved|Loading|Didn’t load/);
});

test('Next days labels a point forecast from disk and a worker wind fallback with their issue ages', async () => {
  const app = setup();
  app.savedPoint(3);
  await app.loadForecast();
  const ask = app.loadWind();
  app.reply(0, app.windMap(2), { saved: true });
  await ask;
  for (const [row, hours, speed] of [['near', 3, 12], ['out', 2, 15]]) {
    assert.match(app.row(row), new RegExp('Saved.{0,10}' + hours + ' h old'));
    assert.match(app.row(row), new RegExp(speed + ' knots'));
  }
});

test('Next days reserves No forecast for a completed request without coverage', async () => {
  const app = setup();
  app.readyGrid();
  const near = app.loadForecast(), out = app.loadWind();
  app.reply(0, app.point(0.5, false));
  app.reply(1, app.windMap(0.5, false));
  await Promise.all([near, out]);
  assert.match(app.row('near'), /No forecast/);
  assert.match(app.row('out'), /No forecast/);
});

test('Next days treats a truncated wind package as a failed request', async () => {
  const app = setup(), ask = app.loadWind();
  const incomplete = app.windMap(0.5);
  delete incomplete.w;
  app.reply(0, incomplete);
  await ask;
  wide(app, 'out', 'Didn’t load');
});

test('Next days uses the wind request for a harbor with no separate point forecast', async () => {
  const app = setup();
  app.select(2);
  const near = app.loadForecast(), out = app.loadWind();
  await near;
  assert.equal(app.fetches.length, 1);
  wide(app, 'near', 'Loading…');
  assert.equal(app.row('out'), '');
  httpError(app, 0);
  await out;
  wide(app, 'near', 'Didn’t load');
});

test('Water empty prior response during unresolved retry', async () => {
  const app = setup();
  const start = app.loadNow();
  app.reply(0, { stations: [] }, { saved: true });
  await start;
  const retry = app.loadNow();
  try { assert.equal(app.cell('Water').sub, 'Loading…'); }
  finally { httpError(app, 1); await retry; }
});

test('Water empty saved response followed by exhausted retry', async () => {
  const app = setup();
  const start = app.loadNow();
  app.reply(0, { stations: [] }, { saved: true });
  await start;
  const retry = app.loadNow();
  httpError(app, 1);
  await retry;
  assert.equal(app.cell('Water').sub, 'Didn’t load');
});

test('Tide non-covering saved run still reports request error', async () => {
  const app = setup();
  app.tideSaved('20261224', '2026-12-26 09:00');
  const ask = app.loadTides();
  assert.equal(app.cell('Tide').sub, 'Loading…');
  httpError(app, 0);
  await ask;
  assert.equal(app.cell('Tide').sub, 'Didn’t load');
});

test('Next days expired forecast provides no row coverage offline', async () => {
  const app = setup();
  app.navigator.onLine = false;
  app.savedPoint(60);
  await app.loadForecast();
  wide(app, 'near', 'No signal');
});

test('Next days expired forecast while actual point request pending', async () => {
  const app = setup();
  app.savedPoint(60);
  app.readyGrid();
  const ask = app.loadForecast(true);
  try { wide(app, 'near', 'Loading…'); }
  finally { httpError(app, 0); await ask; }
});

test('Next days overlapping new point request and mature failure stays loading', async () => {
  const app = setup();
  app.readyGrid();
  const first = app.loadForecast(true), second = app.loadForecast(true);
  httpError(app, 0);
  await first;
  wide(app, 'near', 'Loading…');
  app.reply(1, app.point(1));
  await second;
  assert.match(app.row('near'), /12 knots/);
  assert.doesNotMatch(app.row('near'), /Saved|Loading|Didn’t load/);
});

test('Water age is restored for a locally held reading when reconnecting does not update it', async () => {
  const app = setup();
  const start = app.loadNow();
  app.reply(0, { stations: [app.reading(0.5)] });
  await start;
  assert.equal(app.cell('Water').sub, 'Surface');
  app.navigator.onLine = false;
  app.draw();
  assert.equal(app.cell('Water').sub, '30 min old');
  const offline = app.loadNow();
  app.fetches[1].reject(new TypeError('offline'));
  await offline;
  app.navigator.onLine = true;
  const retry = app.loadNow();
  httpError(app, 2);
  await retry;
  assert.equal(app.cell('Water').sub, '30 min old');
});

test('Point forecast served with saved header keeps age while online', async () => {
  const app = setup();
  app.readyGrid();
  const ask = app.loadForecast(true);
  app.reply(0, app.point(0.5), { saved: true });
  await ask;
  assert.match(app.row('near'), /Saved.{0,10}30 min old/);
});

test('Weather retry still pending preserves age of service-worker wind fallback', async () => {
  const app = setup();
  const first = app.loadWind();
  app.reply(0, app.windMap(0.5), { saved: true });
  await first;
  const second = app.loadWind();
  try { assert.match(app.row('out'), /Saved.{0,10}30 min old/); }
  finally { httpError(app, 1); await second; }
  assert.match(app.row('out'), /Saved.{0,10}30 min old/);
});
"""


if __name__ == "__main__":
    program = PROGRAM
    for marker, source in app_sources().items():
        program = program.replace(f"/* {marker} */", source)
    subprocess.run(["node", "--input-type=commonjs", "-"], input=program, text=True, check=True)
