// The meter is the owner's reading. A track can show recorded time, never engine use.
const test = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync(require('node:path').join(__dirname, '../web/app.js'), 'utf8');
const i = src.indexOf('function serviceTrackSeconds(');
const j = src.indexOf('// End service track estimate', i);
assert.ok(i >= 0 && j > i, 'service track calculation is missing');
const estimate = Function(src.slice(i, j) + '\nreturn serviceTrackSeconds;')();
const t = Date.UTC(2027,0,1,12);
const track = (start, times, boatId='a') => ({
  boatId, start:t+start*1000,
  pts:times.map(x => [33, -118, ...(Array.isArray(x) ? [x[0], null, 'gap'] : [x, null])])
});
const read = (tracks, since=t, now=t+7200000) => estimate(tracks, 'a', since, now);
test('never implies zero hours without an entered reading or track evidence', () => {
  assert.equal(read([]),null);
  for (const at of [null, undefined, NaN, 0, t+7300000]) assert.equal(estimate([track(0,[0,50])],'a',at,t+7200000),null);
  assert.equal(read([track(-200,[0,80]),track(8000,[0,90])]),null);
});
test('exclude pauses, clock reversals and implausible breaks without joining their endpoints', () => {
  assert.equal(read([track(0,[0,30,[65],75,400,415])]),55);
  assert.equal(read([track(0,[0,40,20,30])]),null);
  assert.equal(read([track(0,[0,30,null,50,60])]),null);
  assert.equal(read([track(0,[0,0])]),null);
});
test('count overlapping segments only once and clip to the meter and current time', () => {
  const tracks=[track(10,[0,60,120]),track(-10,[0,60,100]),track(10,[0,60,120])];
  assert.equal(read(tracks),130);
  assert.equal(read(tracks,t+20000,t+100000),80);
  assert.equal(read(tracks.reverse()),130);
});
test('filter by stable boat identity, skip unknown ownership, and leave source data untouched', () => {
  const tracks=[track(0,[0,45]),track(50,[0,60],'b'),track(110,[0,80],null),{},null];
  const before=structuredClone(tracks);
  assert.equal(read(tracks),45);
  assert.equal(estimate(tracks,'b',t,t+7200000),60);
  assert.equal(estimate(tracks,null,t,t+7200000),null);
  assert.deepEqual(tracks,before);
});
test('2.3 recorded hours are 8280 seconds and stay separate from the meter', () => {
  const pts=Array.from({length:139},(_,i)=>60*i);
  assert.equal(read([track(0,pts)],t,t+86400000),8280);
});
