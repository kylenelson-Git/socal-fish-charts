// Use the same arrival calculation and tile text as the Go To dashboard.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js', 'utf8');
const defs = ['TZ','partsFmt','laParts','laDay','dayAdd','fmtClock','fmtWkd','hmTile']
  .map(name => src.split(/\r?\n/).find(line => line.startsWith('const ' + name + ' ='))).join('\n');
const start = src.indexOf('  const [tv, tu] =', src.indexOf('function navDash(msg)'));
const row = src.indexOf('    [eta ?', start);
assert.ok(start > 0 && row > start);
const tile = Function('Date','hrs','moving','here','away', defs + '\n' +
  'const S = {speed:20}, rough = false, navFix = {};\n' +
  src.slice(start, src.indexOf('  const readings =', start)) +
  'return ' + src.slice(row, src.indexOf('\n',row)).trim().replace(/,$/, ''));
function at(iso, hours, moving = true, here = false, away = false) {
  class Clock extends Date { static now() { return Date.parse(iso); } }
  return tile(Clock, hours, moving, here, away);
}
test('arrival uses Pacific calendar days across midnight and New Year', () => {
  const t = '2026-12-31T23:30:00-08:00';
  assert.deepEqual(at(t, .25, false), ['11:45', 'PM at 20 kn']);
  assert.deepEqual(at(t, .5), ['12:00', 'AM Fri']);
  assert.deepEqual(at(t, 144), ['11:30', 'PM Wed']);
  assert.deepEqual(at(t, 145, false), ['12:30', 'AM Thu 1/7']);
  assert.deepEqual(at(t, 200 + 13/60), ['7:43', 'AM Sat 1/9']);
});
test('calendar threshold survives short and long Pacific days', () => {
  assert.deepEqual(at('2026-03-02T23:30:00-08:00', 144), ['12:30', 'AM Mon 3/9']);
  assert.deepEqual(at('2026-10-26T00:00:00-07:00', 144), ['12:00', 'AM Sun']);
});
test('no fabricated day for here or not closing', () => {
  const t = '2026-12-31T23:30:00-08:00';
  assert.deepEqual(at(t, 0, false, true), ['Now', '']);
  assert.deepEqual(at(t, Infinity, true, false, true), ['\u2014', '']);
});
