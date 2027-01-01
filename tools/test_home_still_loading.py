#!/usr/bin/env python3
"""Drive Home's buoy loader and rendering with invented responses. Requires Node."""
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


app = (ROOT / "web/app.js").read_text()
home = (ROOT / "web/home.js").read_text()
# esbuild removes indentation and optional semicolons. The Home bridge is the
# one where the S getter immediately precedes SP.
# Timestamp parsing in the loader also uses the app's calendar check.
loader = section(app, "function validReportDay(", "function knownBy(") + "\n" + section(app, "let NOW", "function qcLine(")
sp = app.index("get SP()")
bridge = app[app.rindex("get S()", 0, sp):app.index("get SST()", sp)]
cells = section(home, "  const OLD_H = ", "  // Try again,")
alerts = section(home, "  function drawAlert()", "  const when = ")

program = r"""
const assert = require('node:assert/strict');
const test = require('node:test');

function setup(bearingChoice = false, magnetic = false) {
  const CFG = { bearingChoice };
  const harbor = { n: 'Sample Harbor', lat: 33, lon: -118, out: 270 };
  const S = { port: 0, magnetic }, SP = { ports: [harbor] }, D = {}, C = null;
  const navigator = { onLine: true };
  const LIVE = [], COMPASS = 'N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split(' ');
  const L = { latLng: (lat, lng) => ({ lat, lng }) };
  const nmBetween = (a, b) => Math.hypot(a.lat - b.lat, a.lng - b.lng) * 60;
  const laDay = d => d.toISOString().slice(0, 10);
  const fmtClock = new Intl.DateTimeFormat('en', { timeZone: 'UTC', timeStyle: 'short' });
  const esc = v => String(v), emo = esc, setIc = () => {}, qcLine = () => '';
  const wkd = () => 'Wednesday';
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
  const line = $('#line'), chip = $('#warnChip'), title = make();
  chip.querySelector = () => title;
  const document = { createElement: make };
  const port = () => harbor, portSet = () => true, todayTemp = () => null;
  const dataReady = true, failed = false, fcKey = () => null, upcomingTide = () => null, curAt = () => null, curNow = () => null;
  const stormHits = () => [], stormTitle = () => '';
  const wxLiveOn = () => false, drawWx = () => {};   // the map's wind markers, closed here
  let warning = false;
  const when = () => '';
  const harborWindAlert = () => warning ? {
    dir: 'NW', lo: 25, hi: 35, gust: 40, event: 'Gale Warning',
  } : null;
  const fetches = [];
  const fetch = path => {
    assert.equal(path, 'data/now.json');
    return new Promise((resolve, reject) => fetches.push({ resolve, reject }));
  };
  const sea = (name, opt) => fetch(`data/${name}.json`, opt);   // (app.js: the ocean data, wherever this site keeps it)
  const homeHook = kind => { if (kind === 'draw') { drawLine(); drawAlert(); } };

  /* LOADER */
  const A = {
    /* BRIDGE */
    fcNow: () => false,
    homeNotices: () => warning ? [{ warn: true, title: 'Gale Warning', detail: 'Sample waters' }] : [],
  };
  /* CELLS */
  /* ALERTS */

  function cell(label) {
    const matches = [...line.innerHTML.matchAll(/<span class="hcell[^"]*"><span class="hlab">([^<]+)<\/span>(.*?)<\/span>(?=<span class="hrule"|$)/g)];
    const html = matches.find(x => x[1] === label)?.[2] ?? '';
    return {
      html,
      sub: html.match(/<span class="hsub(?: old)?">([^<]+)/)?.[1],
      old: html.includes('class="hsub old"'),
    };
  }
  function response(request, stations, saved = false) {
    fetches[request].resolve(new Response(JSON.stringify({ stations }), {
      headers: saved ? { 'X-SFC-Saved': '1' } : {},
    }));
  }
  function reading(hours) {
    const time = new Date(Date.now() - hours * 36e5).toISOString().slice(0, 16) + 'Z';
    return { id: '46000', name: 'Test Buoy', lat: 33, lon: -118, windT: time, windKn: 12, windDir: 315,
      waveT: time, waveFt: 3.2, waveS: 8 };
  }
  return {
    loadNow, cell, draw() { drawLine(); drawAlert(); }, fetches, navigator, response, reading,
    warn() { warning = true; homeHook('draw'); },
    planConditions: () => lineCells().cells.slice(0, 2).map(c => c.sub),
    accessible: () => line.attrs['aria-label'],
    warning: () => chip.hidden ? '' : chip.attrs['aria-label'],
  };
}

const WIND = 'Wind', WAVES = 'Waves';
function status(app, text) {
  for (const label of [WIND, WAVES]) assert.equal(app.cell(label).sub, text, label);
}
function measured(app, wind, waves) {
  assert.match(app.cell(WIND).html, wind);
  assert.match(app.cell(WAVES).html, waves);
}

test('slow request and body show loading, then measured readings', async () => {
  const app = setup();
  app.draw();
  status(app, 'Loading…');
  const pending = app.loadNow();
  status(app, 'Loading…');
  let finishBody;
  app.fetches[0].resolve({ ok: true, headers: new Headers(), json: () => new Promise(r => { finishBody = r; }) });
  await new Promise(setImmediate);
  status(app, 'Loading…');
  finishBody({ stations: [app.reading(0.5)] });
  await pending;
  measured(app, /NW 12 KN/, /3\.2 FT/);
  assert.equal(app.cell(WIND).old, false);
  assert.equal(app.cell(WAVES).old, false);
});

test('magnetic bearings label a measured wind direction as true, true ones leave it as it was', async () => {
  for (const [magnetic, says] of [[true, /NW true 12 KN/], [false, /NW 12 KN/]]) {
    const app = setup(true, magnetic), pending = app.loadNow();
    app.response(0, [app.reading(0.5)]);
    await pending;
    measured(app, says, /3\.2 FT/);
  }
});

test('server failure says Didn’t load after it answers', async () => {
  const app = setup(), pending = app.loadNow();
  app.draw();
  status(app, 'Loading…');
  app.fetches[0].resolve(new Response('', { status: 503 }));
  await pending;
  status(app, 'Didn’t load');
});

test('a retry returns to loading before the readings arrive', async () => {
  const app = setup();
  const first = app.loadNow();
  app.fetches[0].reject(new TypeError('network error'));
  await first;
  status(app, 'Didn’t load');
  const retry = app.loadNow();
  status(app, 'Loading…');
  app.response(1, [app.reading(0.5)]);
  await retry;
  measured(app, /NW 12 KN/, /3\.2 FT/);
});

test('offline saved readings keep their age, then expire', async () => {
  const app = setup();
  app.navigator.onLine = false;
  const pending = app.loadNow();
  app.response(0, [app.reading(4)], true);
  await pending;
  status(app, '4 h old');
  measured(app, /NW 12 KN/, /3\.2 FT/);
  assert.ok(app.cell(WIND).old && app.cell(WAVES).old);
  assert.match(app.accessible(), /4 hours old/);
  const refresh = app.loadNow();
  app.fetches[1].reject(new TypeError('offline'));
  await refresh;
  status(app, '4 h old');
  const later = app.loadNow();
  app.response(2, [app.reading(14)], true);
  await later;
  status(app, 'Over 12 h old');
  assert.doesNotMatch(app.cell(WIND).html + app.cell(WAVES).html, /12 KN|3\.2 FT/);
});

test('offline without saved readings says No signal', async () => {
  const app = setup();
  app.navigator.onLine = false;
  const pending = app.loadNow();
  app.draw();
  status(app, 'No signal');
  app.fetches[0].reject(new TypeError('offline'));
  await pending;
  status(app, 'No signal');
});

test('a warning leads even while the buoy request is pending', async () => {
  const app = setup(), pending = app.loadNow();
  app.warn();
  assert.match(app.warning(), /Gale Warning/);
  assert.equal(app.cell(WIND).sub, 'Gale Warning');
  assert.match(app.cell(WIND).html, /25–35 KN/);
  assert.equal(app.cell(WAVES).sub, 'Loading…');
  app.response(0, [app.reading(4)]);
  await pending;
  assert.match(app.cell(WIND).html, /Station NW 12 KN, 4 h old/);
  assert.match(app.warning(), /Gale Warning/);
});

test('Plan keeps its existing words while Home shows loading and offline ages', async () => {
  const app = setup(), pending = app.loadNow();
  status(app, 'Loading…');
  assert.deepEqual(app.planConditions(), ['Didn’t load', 'Didn’t load']);
  app.navigator.onLine = false;
  app.response(0, [app.reading(0.5)], true);
  await pending;
  for (const label of [WIND, WAVES]) assert.match(app.cell(label).sub, /^3[01] min old$/);
  assert.deepEqual(app.planConditions(), ['Moderate', '8 s period']);
});

test('worker fallback shows the age even with the connection still reported online', async () => {
  const app = setup(), pending = app.loadNow();
  assert.equal(app.navigator.onLine, true);
  app.response(0, [app.reading(0.5)], true);
  await pending;
  for (const label of [WIND, WAVES]) assert.match(app.cell(label).sub, /^3[01] min old$/);
  assert.match(app.accessible(), /minutes old/);
  assert.deepEqual(app.planConditions(), ['Moderate', '8 s period']);
});

for (const [minutes, spoken] of [[1, '1 minute'], [11, '11 minutes'], [60, '1 hour'], [120, '2 hours']]) {
  test(`saved wind and waves say ${spoken} old under a warning`, async t => {
    t.mock.method(Date, 'now', () => Date.UTC(2026, 5, 15, 12, 0, 10));
    const app = setup();
    app.warn();
    const pending = app.loadNow();
    app.response(0, [app.reading(minutes / 60)], true);
    await pending;
    assert.equal(app.accessible().split(`${spoken} old`).length - 1, 2, app.accessible());
  });
}

test('a completed request with no station says None nearby', async () => {
  const app = setup(), pending = app.loadNow();
  app.response(0, []);
  await pending;
  status(app, 'None nearby');
});
"""
for marker, source in {"LOADER": loader, "BRIDGE": bridge, "CELLS": cells, "ALERTS": alerts}.items():
    program = program.replace(f"/* {marker} */", source)
subprocess.run(["node", "--input-type=commonjs", "-"], input=program, text=True, check=True)
