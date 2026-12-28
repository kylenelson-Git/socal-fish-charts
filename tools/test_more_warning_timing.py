"""Trip margins, feed freshness and the times that let a warning replace an earlier one.

    python3 tools/test_more_warning_timing.py
"""
import subprocess
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SOURCE = TOOLS.parent / "web" / "app.js"

CHECKS = r"""
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');

function safety(file) {
  if (fs.existsSync('./safety_section.cjs')) return require('./safety_section.cjs')(file);
  // For a source-only checkout, run just the Safety closure.
  const source = fs.readFileSync(file, 'utf8');
  const section = source.match(/^const\s+Safety\s*=.*?^\}\)\(\);/ms);
  assert(section, 'Cannot locate Safety');
  return require('node:vm').runInNewContext(section[0] + '\nSafety');
}
const api = safety(process.argv[2]);
const minute = 60000;
const at = clock => Date.parse(`2026-12-12T${clock}:00-08:00`);
const now = at('00:00');
const sun = {rise: at('06:43'), set: at('16:44')};
const zone = 'PZZ740';
const scope = {zones: new Set([zone]), direct: new Set([zone]), legs: [], unknown: false};
const plan = (start, end, time = now) => api.windows(sun, at(start), at(end), time);
const matches = (trip, start, end) =>
  api.relevance({zones: [zone], onset: at(start), ends: at(end)}, scope, trip);

// Touching the edge of the hour's margin is different from overlapping it.
const full = plan('04:00', '18:30');
assert.equal(matches(full, '02:00', '03:00'), '');
assert.equal(matches(full, '02:00', '03:01'), 'match');
assert.equal(matches(full, '19:29', '20:00'), 'match');
assert.equal(matches(full, '19:30', '20:00'), '');
console.log('PASS first and last minute of the trip margins');

const late = plan('20:00', '22:00');
assert.equal(matches(late, '08:00', '09:00'), 'match');
assert.equal(matches(late, '17:00', '18:00'), '');
assert.equal(matches(late, '20:00', '21:00'), 'match');
const remaining = plan('04:00', '18:30', at('12:00'));
assert.deepEqual(Array.from(remaining.ranges, r => Array.from(r)), [[at('12:00'), at('19:30')]]);
console.log('PASS separate daylight and evening hours, and hours left at noon');

assert.equal(api.staleFeed(now - 30 * minute, now), false);
assert.equal(api.staleFeed(now - 30 * minute - 1, now), true);
assert.equal(api.staleFeed(now + minute, now), true);
console.log('PASS feed age at the limit and a clock ahead of ours');

const stamp = minutes => new Date(now + minutes * minute).toISOString();
const gale = {
  id: 'A', sender: 'examples.invalid', sent: stamp(-60), messageType: 'Alert',
  event: 'Gale Warning', geocode: {UGC: [zone]}, onset: stamp(-30)
};
const read = (properties, prior = []) =>
  api.reconcile([{properties}], prior, now, z => z === zone, {complete: true});

const open = read({...gale, expires: stamp(15)});
assert.equal(open.damaged, false);
assert.equal(open.list.length, 1);
assert.equal(open.list[0].expires, now + 15 * minute);
assert.equal(open.list[0].ends, null);
assert(api.possible(open.list[0]));
console.log('PASS bulletin expiration leaves the event end unknown');

const prior = read({...gale, ends: stamp(120)}).list;
assert.equal(prior.length, 1);
const revision = {
  ...gale, id: 'B', references: [{identifier: gale.id, sender: gale.sender, sent: gale.sent}]
};
function keepsGale(result) {
  assert.equal(result.damaged, true);
  assert.equal(result.notices.length, 0);
  assert(result.list.some(a => a.id === gale.id && a.cached && a.ends === now + 120 * minute));
}

const cancel = t => read({...revision, messageType: 'Cancel', sent: stamp(t)}, prior);
keepsGale(cancel(-60));  // no newer than the warning
keepsGale(cancel(1));    // not issued yet
const valid = cancel(-10);
assert.equal(valid.damaged, false);
assert.equal(valid.list.length, 0);
assert.equal(valid.notices.length, 1);
console.log('PASS only a later cancellation already issued can clear the gale');

const update = {...revision, messageType: 'Update', sent: stamp(-20), onset: stamp(60)};
keepsGale(read({...update, ends: stamp(30)}, prior));
const replacement = read({...update, ends: stamp(90)}, prior);
assert.equal(replacement.damaged, false);
assert.deepEqual(Array.from(replacement.list, a => a.id), ['B']);
console.log('PASS a reversed time range cannot replace a saved warning');
"""

if __name__ == "__main__":
    result = subprocess.run(["node", "-", str(SOURCE)], cwd=TOOLS, input=CHECKS, text=True, timeout=60)
    if result.returncode:
        raise SystemExit(result.returncode)
    print("ALL PASS")
