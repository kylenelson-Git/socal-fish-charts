// The timer's rules, with no network (requirement W2, W3, W9, W10): node --test data-timer/test/
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import {
  LISTINGS, UA, listingUrl, parseTime, readStamp, dueLane, ages, parseListing, newerDays, busyRun, EVERY_MIN, SLACK_MIN, FUTURE_MIN,
} from '../src/decide.js';

const MIN = 60e3;
const T0 = Date.parse('2026-12-13T21:00:00Z');
const iso = ms => new Date(ms).toISOString().slice(0, 16) + 'Z';
const stamp = (q, h, f, extra = {}) => JSON.stringify({ v: 1, built: iso(T0 - 5 * MIN), lanes: { quick: q == null ? null : iso(T0 - q * MIN), hourly: h == null ? null : iso(T0 - h * MIN), full: f == null ? null : iso(T0 - f * MIN) }, ...extra });
const FIX = fileURLToPath(new URL('../../tools/fixtures/noaa/', import.meta.url));

test('W3: the listing asks exactly the datasets and hosts of pipeline/polite.py HOLD_REFRESH_MIN, in its URL form', () => {
  assert.deepEqual(Object.keys(LISTINGS).sort(), ['coastwatch.noaa.gov', 'coastwatch.pfeg.noaa.gov']);
  assert.equal(listingUrl('coastwatch.noaa.gov', LISTINGS['coastwatch.noaa.gov']),
    'https://coastwatch.noaa.gov/erddap/tabledap/allDatasets.csv?datasetID,maxTime&datasetID=~%22%28noaacwLEOACSPOSSTL3SnrtCDaily%7CnoaacwN20VIIRSchlaSectorUSDaily%7CnoaacwN21VIIRSchlaSectorUSDaily%7CnoaacwS3AOLCIchlaSectorCIDaily%7CnoaacwS3AOLCIchlaSectorDIDaily%7CnoaacwS3BOLCIchlaSectorCIDaily%7CnoaacwS3BOLCIchlaSectorDIDaily%29%22');
  assert.equal(listingUrl('coastwatch.pfeg.noaa.gov', ['jplMURSST41', 'erdMWchla1day']),
    'https://coastwatch.pfeg.noaa.gov/erddap/tabledap/allDatasets.csv?datasetID,maxTime&datasetID=~%22%28erdMWchla1day%7CjplMURSST41%29%22');
  assert.match(UA, /^SaltwaterDashboard\/1\.0 \(\+https:\/\/kylenelson-git\.github\.io\/socal-fish-charts; support@saltwaterdashboard\.com\)$/);
});

test('times: minutes or seconds, Z or an offset; no time zone or nonsense is unreadable', () => {
  assert.equal(parseTime('2026-12-13T21:00Z'), T0);
  assert.equal(parseTime('2026-12-13T21:00:00Z'), T0);
  assert.equal(parseTime('2026-12-13T13:00:00-08:00'), T0);
  assert.equal(parseTime('2026-12-13T21:00:00'), null);
  assert.equal(parseTime('yesterday'), null);
  assert.equal(parseTime(null), null);
});

test('W2: each lane is due at its pace less 2 minutes of slack, and the biggest due lane is the one sent', () => {
  assert.equal(SLACK_MIN, 2); assert.deepEqual(EVERY_MIN, { quick: 20, hourly: 60, full: 180 });
  const due = (q, h, f) => dueLane(readStamp(stamp(q, h, f), T0), T0).lane;
  assert.equal(due(17, 37, 97), null);
  assert.equal(due(18, 38, 98), 'quick');
  assert.equal(due(18, 57, 97), 'quick');
  assert.equal(due(18, 58, 98), 'hourly');
  assert.equal(due(5, 58, 98), 'hourly');          // hourly carries quick with it
  assert.equal(due(5, 5, 177), null);
  assert.equal(due(5, 5, 178), 'full');            // full carries everything
  assert.equal(due(30, 70, 200), 'full');
});

test('W2: lanes nest: a full build counts as hourly and quick too, whatever the stamp says about those', () => {
  const s = readStamp(stamp(300, 300, 5), T0);
  assert.equal(s.lanes.quick, T0 - 5 * MIN); assert.equal(s.lanes.hourly, T0 - 5 * MIN);
  assert.equal(dueLane(s, T0).lane, null);
  assert.match(ages(s, T0), /^quick 5 min ago, hourly 5, full 5$/);
});

test('W9: a stamp time up to 15 minutes ahead counts as now; further ahead it is unknown, so that lane is due', () => {
  assert.equal(FUTURE_MIN, 15);
  const near = readStamp(stamp(-10, 5, 5), T0);
  assert.equal(near.lanes.quick, T0); assert.equal(dueLane(near, T0).lane, null);
  const far = readStamp(stamp(-20, 5, 5), T0);
  assert.equal(far.lanes.quick, T0 - 5 * MIN);     // the hourly time (5 min ago) still covers quick
  const farAll = readStamp(stamp(-20, -20, -20), T0);
  assert.equal(farAll.ok, false);                  // no lane time left: like a missing stamp (W10)
  const farFull = readStamp(stamp(5, 5, -30), T0);
  assert.equal(farFull.lanes.full, null); assert.equal(dueLane(farFull, T0).lane, 'full');
});

test('W10: a stamp that is missing its lanes, not JSON or another file is not ok, and says why', () => {
  assert.equal(readStamp('', T0).ok, false);
  assert.equal(readStamp('<html>404</html>', T0).ok, false);
  assert.equal(readStamp(JSON.stringify({ v: 2, lanes: {} }), T0).ok, false);
  assert.equal(readStamp(JSON.stringify({ v: 1 }), T0).ok, false);
  assert.match(readStamp('{', T0).why, /JSON/);
});

test('W3: NOAA\'s recorded listings (Dec 13, 08:12Z) read as dataset times; a dataset the server leaves out is simply absent', () => {
  const pfeg = parseListing(readFileSync(FIX + 'alldatasets-coastwatch.pfeg.noaa.gov-2026-12-13T0812Z.csv', 'utf8'), LISTINGS['coastwatch.pfeg.noaa.gov']);
  assert.deepEqual(pfeg, { erdMWchla1day: Date.parse('2026-12-11T12:00:00Z'), jplMURSST41: Date.parse('2026-12-11T09:00:00Z') });
  const cw = parseListing(readFileSync(FIX + 'alldatasets-coastwatch.noaa.gov-2026-12-13T0812Z.csv', 'utf8'), LISTINGS['coastwatch.noaa.gov']);
  assert.deepEqual(cw, {});                         // that morning NOAA listed none of them (its outage)
  assert.deepEqual(parseListing('<html>Error</html>', ['jplMURSST41']), {});
});

test('W3: a newer day than the stamp has is found; the same day, an older one or one the stamp has no time for is not', () => {
  const s = readStamp(stamp(5, 5, 5, { sat: { jplMURSST41: '2026-12-11T09:00:00Z', noaacwS3AOLCIchlaSectorDIDaily: '2026-12-12T18:00:00Z' } }), T0);
  const listing = { jplMURSST41: Date.parse('2026-12-12T09:00:00Z'), noaacwS3AOLCIchlaSectorDIDaily: Date.parse('2026-12-12T18:00:00Z'), erdMWchla1day: Date.parse('2026-12-13T12:00:00Z') };
  assert.deepEqual(newerDays(listing, s).map(n => n.id), ['jplMURSST41']);
});

test('W7: any run that is not completed means a build is already queued or running', () => {
  const runs = st => JSON.stringify({ workflow_runs: st.map((s, i) => ({ id: 100 + i, status: s, event: 'workflow_dispatch' })) });
  assert.equal(busyRun(runs(['completed', 'completed'])), null);
  for (const s of ['queued', 'in_progress', 'waiting', 'pending', 'requested']) assert.equal(busyRun(runs(['completed', s])).status, s);
  assert.throws(() => busyRun('not json'));
});
