// The timer's rules, with no network (requirement W2, W3, W9, W10): node --test data-timer/test/
import test from 'node:test';
import assert from 'node:assert/strict';
import * as decide from '../src/decide.js';
import { UA, parseTime, readStamp, dueLane, ages, busyRun, EVERY_MIN, SLACK_MIN, FUTURE_MIN } from '../src/decide.js';

const MIN = 60e3;
const T0 = Date.parse('2026-12-13T21:00:00Z');
const iso = ms => new Date(ms).toISOString().slice(0, 16) + 'Z';
const stamp = (q, h, f, extra = {}) => JSON.stringify({ v: 1, built: iso(T0 - 5 * MIN), lanes: { quick: q == null ? null : iso(T0 - q * MIN), hourly: h == null ? null : iso(T0 - h * MIN), full: f == null ? null : iso(T0 - f * MIN) }, ...extra });

test('W3: the timer has no address but our own site and GitHub, and says who we are', () => {
  const hosts = JSON.stringify(Object.values(decide)).match(/[a-z0-9-]+(\.[a-z0-9-]+)*\.(com|gov|io|net|org)\b/g).filter(h => h !== 'saltwaterdashboard.com');   // (the contact address)
  assert.deepEqual([...new Set(hosts)].sort(), ['api.github.com', 'kylenelson-git.github.io']);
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

test('W3: the satellite days in the stamp change nothing: old, new, missing or garbled, the clock decides', () => {
  for (const sat of [undefined, null, {}, 'x', { jplMURSST41: '2026-12-01T09:00:00Z' }, { jplMURSST41: 'garbled' }]) {
    const s = readStamp(stamp(5, 5, 177, { sat }), T0);
    assert.equal(s.ok, true); assert.equal(dueLane(s, T0).lane, null);
    assert.equal(dueLane(readStamp(stamp(5, 5, 178, { sat }), T0), T0).lane, 'full');
  }
});

test('W7: any run that is not completed means a build is already queued or running', () => {
  const runs = st => JSON.stringify({ workflow_runs: st.map((s, i) => ({ id: 100 + i, status: s, event: 'workflow_dispatch' })) });
  assert.equal(busyRun(runs(['completed', 'completed'])), null);
  for (const s of ['queued', 'in_progress', 'waiting', 'pending', 'requested']) assert.equal(busyRun(runs(['completed', s])).status, s);
  assert.throws(() => busyRun('not json'));
});
