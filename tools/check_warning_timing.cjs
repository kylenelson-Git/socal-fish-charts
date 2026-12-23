// Four warning-timing cases that must never drop a warning. Run with node tools/check_warning_timing.cjs [app.js].
// Saturday, Dec 12, 2026, Pacific: sunrise 6:43 AM, sunset 4:44 PM. The clock reads noon on Dec 11.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(process.argv[2] || path.resolve(__dirname, '../web/app.js'), 'utf8');
const start = source.indexOf('const Safety = (() => {');
const end = source.indexOf('\n})();', start);
assert(start > 0 && end > start);
const Safety = vm.runInNewContext(source.slice(start, end + 6) + '\nSafety;');

const at = clock => Date.parse(`2026-12-12T${clock}:00-08:00`);
const now = Date.parse('2026-12-11T12:00:00-08:00');
const sun = {rise: at('06:43'), set: at('16:44')};
const scope = {zones: new Set(['PZZ740']), direct: new Set(['PZZ740']), legs: [], unknown: false};
const warning = (from, to) => ({zones: ['PZZ740'], onset: at(from), ends: at(to)});
const says = (plan, from, to) => Safety.relevance(warning(from, to), scope, plan);
let failed = 0;
function check(name, run) {
  try { run(); console.log('PASS', name); }
  catch (e) { failed++; console.log('FAIL', name, '-', e.message.split('\n').slice(0, 6).join(' ')); }
}

const full = Safety.windows(sun, at('04:00'), at('18:30'), now);
check('pre-dawn gap: a warning that ends before sunrise counts on a 4:00 AM start', () => {
  assert.equal(full.issues.length, 0);
  assert.equal(says(full, '05:00', '06:40'), 'match');
});
check('the hour before departure and the hour after return count', () => {
  assert.equal(says(full, '02:00', '03:30'), 'match');
  assert.equal(says(full, '19:00', '23:00'), 'match');
});

check('missing clock: said once, the warning still counts, and the feed is not called fresh', () => {
  const plan = Safety.windows(sun, at('04:00'), at('18:30'), NaN);
  assert.equal(plan.issues.length, 1);
  assert.match(plan.issues[0], /^Current time is unknown/);
  assert.equal(says(plan, '05:00', '06:40'), 'match');
  assert.equal(Safety.staleFeed(now, NaN), true);
});

const gale = id => ({properties: {...(id ? {id} : {}), sender: 'examples.invalid', sent: '2026-12-11T18:00:00Z', messageType: 'Alert',
  event: 'Gale Warning', geocode: {UGC: ['PZZ740']}, onset: '2026-12-12T13:00:00Z', ends: '2026-12-13T03:00:00Z'}});
const read = (features, prior, t) => Safety.reconcile(features, prior, t, () => true, {complete: true}).list;
check('lost warning ID: a gale without one is kept beside a gale with one', () => {
  assert.equal(read([gale(), gale('B')], [], now).length, 2);
});
check('lost warning ID: a gale that loses its ID on a refresh is still kept, once', () => {
  const first = read([gale('A')], [], now);
  assert.equal(first.length, 1);
  assert.equal(read([gale()], first, now + 1).length, 1);
});

check('missing return time: said once, the pre-dawn warning counts, and an evening one is uncertain, never dropped', () => {
  const plan = Safety.windows(sun, at('04:00'), null, now);
  assert.equal(plan.issues.length, 1);
  assert.match(plan.issues[0], /^Return time or departure is unknown/);
  assert.equal(says(plan, '05:00', '06:40'), 'match');
  assert.equal(says(plan, '18:00', '23:00'), 'trip hours uncertain');
});
process.exit(failed ? 1 : 0);
