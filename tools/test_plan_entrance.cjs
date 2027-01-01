// Offline Trip Plan entrance references. No network or location permission.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const src = fs.readFileSync('web/app.js', 'utf8').replaceAll('\r', '');
const ports = JSON.parse(fs.readFileSync('web/data/spots.json', 'utf8')).ports;
const now = Date.UTC(2026, 11, 10, 16), hour = 3600000;
function render(name, changes = {}, from = now) {
  const i = src.indexOf('function planEntrance(');
  assert.ok(i >= 0, 'Trip Plan entrance reference');
  const code = src.slice(i, src.indexOf('\n}', i) + 2);
  const fcAgeH = at => at > 0 ? (now - at) / hour : Infinity;
  const hrsOld = age => Number.isFinite(age) ? age + ' hours old' : 'of unknown age';
  const fcMade = f => f.made, esc = String;
  const planEntrance = eval('(' + code + ')');
  const forecast = { made: now - 9 * hour, at: now, swellUnit: 'wmoUnit:m', swell: [[now, hour, 1.2]], ...changes };
  return planEntrance({ port: { n: name }, fresh: { src: forecast }, from });
}
test('only the two named departures get their own standing reference', () => {
  const results = ports.map(p => render(p.n));
  assert.equal(results.filter(Boolean).length, 2);
  assert.ok(render('Mission Bay').includes('Large swells from almost any direction can break across the entire entrance in any season.'));
  assert.ok(render('Oceanside Harbor').includes('Severe waves and shoaling can affect the entrance. Buoy positions can change.'));
  for (const port of ['Mission Bay North', 'Oceanside', '', 'Newport Beach']) assert.equal(render(port), '');
});
test('swell uses its own period of validity, units, and forecast age', () => {
  assert.match(render('Mission Bay'), /3.9 ft.*9 hours old/);
  assert.match(render('Mission Bay', { swell: [[now, hour, 0]] }), /0.0 ft/);
  assert.match(render('Mission Bay', {}, now + hour), /Swell unavailable/);
  for (const changes of [{ swellUnit: null }, { swell: null, wave: [[now, hour, 2]] }, { swell: [[now, hour, null]] },
    { swell: [null] }, { swell: [[now, hour, -1]] }, { swell: [[now, hour, '2']] }]) {
    const line = render('Oceanside Harbor', changes);
    assert.match(line, /Swell unavailable/);
    assert.match(line, /NOAA Coast Pilot 7/);
    assert.doesNotMatch(line, /0\.0 ft/);
  }
});
test('the static note follows all warning groups and a departure change clears the plan', () => {
  const i = src.indexOf('function renderPlan('), j = src.indexOf("$('#planOut').innerHTML", i);
  const body = src.slice(i, j);
  const note = body.indexOf('h.push(planEntrance(P))');
  assert.ok(note > 0 && note > body.lastIndexOf('warningGroups(') && note > body.lastIndexOf('warningBody('));
  assert.ok(src.includes("$('#planPort').onchange =") && /pickedDeparture = [^;]+;[^}]+invalidateTripPlan\(/.test(src));
  assert.equal(src.split('planEntrance(P)').length, 3);
});