// node --test tools/test_course_state.cjs  (source tree, no browser or dependencies)
const test = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync(require('node:path').join(__dirname, '../web/app.js'), 'utf8');
function part(begin, end) {
  const i = src.indexOf(begin), j = src.indexOf(end, i + 1);
  assert.ok(i >= 0 && j > i, begin);
  return src.slice(i, j);
}
// Run the actual start, GPS, End, Undo and delayed reopen code with a metre scale and an in-memory phone.
const code = [
  part('let gpsLag =', 'let clockOff ='),
  part('let navTo = store.get(', 'function navWatchOn('),
  part('const navFromOk =', '// End asks first'),
  part('function stopNav()', '// Full map (Kyle'),
  part('function navDoubt()', 'function navSaid('),
  part('function onNavFix(', '// The boat and the target'),
  src.match(/^if \(navTo\) \{ const was = navTo; if \(was\.soft.*\r?\n.*900\); \}/m)[0]
].join('\n');
function phone(saved = null) {
  let now = 1700000000000, serial = 0;
  const mem = { saved, progress:null, warnings:0, fail: false, unreadable: false };
  const store = {
    get(k, fallback) { assert.ok(['navTo','navDisclosure'].includes(k));
      return mem.unreadable ? fallback : structuredClone(k === 'navTo' ? mem.saved : mem.progress); },
    set(k, v) { assert.ok(['navTo','navDisclosure'].includes(k));
      if (mem.fail || (mem.failDelete && v == null)) return false;
      if (mem.interleave) { const run = mem.interleave; mem.interleave = null; run(); }
      mem[k === 'navTo' ? 'saved' : 'progress'] = JSON.parse(JSON.stringify(v)); return true; }
  };
  mem.tab = (session = new Map()) => {
    const nodes = {}, noop = () => {};
    const ll = (lat, lng) => Array.isArray(lat) ? ll(...lat) : typeof lat === 'object' ? lat : { lat, lng };
    const env = { CH: null, store, sessionStorage: {
        getItem: k => session.get(k) ?? null, setItem: (k,v) => session.set(k,v), removeItem: k => session.delete(k)
      }, localStorage: { getItem: () => {
        if (mem.unreadable) throw Error('simulated read failure');
        return JSON.stringify(mem.saved);
      } }, keepSay: () => mem.warnings++, Date: { now: () => now }, newId: () => 'id' + ++serial,
      okNum: (v, lo, hi) => typeof v === 'number' && v >= lo && v <= hi,
      L: { latLng: ll, circleMarker: () => ({ addTo: noop }) },
      map: { distance: (a, b) => Math.abs(ll(a).lat - ll(b).lat) * 100000, removeLayer: noop, setView: noop, getZoom: () => 12 },
      $: k => nodes[k] ||= { hidden: true, nextSibling: {}, classList: { toggle: noop }, getAttribute: noop, setAttribute: noop },
      rdAside: noop, sheet: noop, optShow: noop, navShow: noop, navWatchOn: noop, wakeOn: noop, wakeOff: noop,
      boatDone: noop, homeHook: noop, navSay: noop, boatTrouble: noop };
    return Function(...Object.keys(env), [
      'let tapMarker, lastFix, undo, resume; const navAsk = (q,y,fn) => undo=fn, setTimeout = fn => resume=fn;',
      'const navHid = () => !!navTo?.hid, navHud = () => { if (navTo) lineNote(); };', code,
      'return {start:(lat=34)=>startNav([lat,-118],"Test"), resume:()=>resume?.(), undo:()=>undo(), end:stopNav, hidePage:rememberStep, active:()=>!!navTo, scroll:v=>{$("#navDash").scrollTop=$("#navScroll").scrollTop=v;}, offsets:()=>[$("#navDash").scrollTop,$("#navScroll").scrollTop], lose:()=>{navLost=true;lineNote()},',
      'folded:()=>$("#straight").hidden, fix:(m,acc,age,speed=5)=>onNavFix({timestamp:Date.now()-age,',
      'coords:{latitude:33+m/100000,longitude:-118,accuracy:acc,speed,heading:0}})}'
    ].join('\n'))(...Object.values(env));
  };
  mem.move = (tab, m, acc = 6, age = 0) => { now += 20000; tab.fix(m, acc, age); };
  mem.step = (tab, m, seconds, speed = 0) => { now += seconds * 1000; tab.fix(m, 5, 100, speed); };
  return mem;
}
test('100 m + reload + 100 m folds, keeping the original reference and accuracy checks', () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0); p.move(a, 100);
  const b = p.tab(); b.resume(); p.move(b, 100); p.move(b, 184); assert.equal(b.folded(), false);
  p.move(b, 200); assert.equal(b.folded(), true);
  const c = p.tab(); c.resume(); assert.equal(c.folded(), false);
  p.move(c, 200); assert.equal(c.folded(), true);
  p.move(c, 200, 150); assert.equal(c.folded(), false);
  p.move(c, 200); c.start(35); assert.equal(c.folded(), false);
});
for (const change of ['replace','restart','end']) test('late travel cannot undo ' + change, () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0);
  const b = p.tab(); b.resume();
  if (change === 'replace') b.start(35);
  else { b.end(); if (change === 'restart') { b.start(); p.move(b, 0); } }
  const before = structuredClone(p.saved);
  p.move(a, 220); assert.deepEqual(p.saved, before);
});
test('a delayed first fix and delayed reopen cannot resurrect an ended course', () => {
  const p = phone(), a = p.tab(); a.start(); const b = p.tab(), c = p.tab();
  b.resume(); b.end(); p.move(a, 0); assert.equal(p.saved, null);
  c.resume(); assert.equal(p.saved, null);
});
test('legacy line start, stale and inaccurate fixes cannot seed travel', () => {
  const p = phone({lat:34,lon:-118,name:'Test',from:[33,-118]}), a = p.tab(); a.resume();
  p.move(a, 0, 160); p.move(a, 0, 6, 75000); p.move(a, 240); assert.equal(a.folded(), false);
  p.move(a, 440); assert.equal(a.folded(), true);
});
test('restore preserves uncertainty and Undo returns to the original course', () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0, 100);
  a.start(35); a.undo(); const b = p.tab(); b.resume();
  p.move(b, 190, 100); assert.equal(b.folded(), false);
  p.move(b, 220, 100); assert.equal(b.folded(), true);
});
for (const fault of ['fail','unreadable']) test('keep warning open on storage fault: ' + fault, () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0);
  const before = structuredClone(p.saved); p[fault] = true; p.move(a, 210);
  assert.deepEqual(p.saved, before); assert.equal(a.folded(), false);
});
test('End still clears this course after a second window saves progress', () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0);
  const b = p.tab(); b.resume(); p.move(b, 210); assert.equal((p.progress || p.saved).lineFolded, true); a.end(); assert.equal(p.saved, null);
});
test('failure to save a new course cannot later replace the previous one', () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0);
  const before = structuredClone(p.saved); p.fail = true; a.start(35); p.fail = false;
  p.move(a, 200); p.move(a, 410); assert.deepEqual(p.saved, before); assert.equal(a.folded(), false);
});
test('same destination restarted with the same first fix has its own progress', () => {
  const p = phone(), a = p.tab(); a.start(); p.move(a, 0);
  const b = p.tab(); b.resume(); b.start(); p.move(b, 0);
  const before = structuredClone(p.saved); p.move(a, 210);
  assert.deepEqual(p.saved, before); p.move(b, 205); assert.equal(b.folded(), true);
});

test('late Undo must leave a newer course selected', () => {
  const p=phone(), a=p.tab(); a.start(); a.start(35);
  const b=p.tab(); b.start(36); a.undo(); assert.equal(p.saved.lat,36);
});
test('new trip to identical point begins with the full warning', () => {
  const p=phone(), a=p.tab(); a.start(); p.move(a,0); p.move(a,210);
  assert.equal(a.folded(),true); a.start(); assert.equal(a.folded(),false);
});
test('same trip folding during startup still resumes and respects its progress', () => {
  const p=phone(), a=p.tab(); a.start(); p.move(a,0); const b=p.tab();
  p.move(a,210); b.resume(); p.move(b,0); assert.equal(b.folded(),true);
});
test('a newer selection during an automatic fold must not be replaced', () => {
  const p=phone(), a=p.tab(); a.start(); p.move(a,0); const b=p.tab();
  p.interleave=()=>b.start(35); p.move(a,210); assert.equal(p.saved.lat,35);
});
test('End handles a failed removal and reports inaccessible storage', () => {
  const p=phone(), a=p.tab(); a.start(); p.failDelete=true; a.end();
  assert.ok(!p.saved); assert.equal(a.active(),false);
  p.failDelete=false; a.start(); p.unreadable=true; a.end();
  assert.equal(a.active(),false); assert.ok(p.warnings>0);
});
test('new loss after rough GPS returns to the warning, identical events allow scrolling', () => {
  const p=phone(), a=p.tab(); a.start(); p.move(a,0); p.move(a,30,180);
  a.scroll(130); a.lose(); assert.deepEqual(a.offsets(),[0,0]);
  a.scroll(130); a.lose(); assert.deepEqual(a.offsets(),[130,130]);
});

test('a peer can finish folding after a first fix elsewhere on the same course', () => {
  const p=phone(), a=p.tab(); a.start(); const b=p.tab(); b.resume();
  p.move(a,0); p.move(b,0); p.move(b,210);
  assert.equal(b.folded(),true);
  const c=p.tab(); c.resume(); p.move(c,210); assert.equal(c.folded(),true);
});
test('a peer cannot erase a completed fold with an initial GPS fix', () => {
  const p=phone(), a=p.tab(); a.start(); p.move(a,0); const b=p.tab(); b.resume();
  p.move(a,210); p.move(b,0); assert.equal(b.folded(),true);
  assert.equal(p.progress.lineFolded,true);
});
test('first GPS fix arrives in another window during startup delay', () => {
  const p=phone(), a=p.tab(); a.start(); const b=p.tab();
  p.move(a,0); b.resume(); p.move(b,210);
  assert.equal(b.folded(),true);
});

function stationaryStart() {
  const p = phone(), a = p.tab();
  a.start();
  for (let t = 0; t <= 40; t++) p.step(a, 0, t ? 1 : 0);
  assert.equal(a.folded(), false);
  assert.ok(p.progress.lineOrigin);
  return { p, a };
}

test('a 187 m jump in one second after 40 seconds stationary leaves the warning open', () => {
  const { p, a } = stationaryStart(), before = structuredClone(p.progress);
  p.step(a, 187, 1);
  assert.equal(a.folded(), false);
  assert.deepEqual(p.progress, before);
  const b = p.tab(); b.resume(); p.step(b, 0, 1);
  assert.equal(b.folded(), false);
});

test('rejected jumps do not anchor the next step or prevent real travel', () => {
  const { p, a } = stationaryStart();
  p.step(a, 187, 1, null);
  p.step(a, 188, 1, null);
  assert.equal(a.folded(), false);
  p.step(a, 0, 1);
  for (let m = 5; m <= 190; m += 5) {
    p.step(a, m, 1, 5);
    assert.equal(a.folded(), m >= 185.2, 'distance ' + m);
  }
  assert.equal(p.progress.lineFolded, true);
});

test('187 m in seven seconds is within the speed limit', () => {
  const { p, a } = stationaryStart();
  p.step(a, 187, 7, 187 / 7);
  assert.equal(a.folded(), true);
});

test('sparse fixes across reload still count from the original start', () => {
  const p = phone(), a = p.tab();
  a.start(); p.step(a, 0, 0); p.step(a, 100, 20, 5);
  const b = p.tab(); b.resume();
  p.step(b, 184, 16.8, 5);
  assert.equal(b.folded(), false);
  p.step(b, 200, 3.2, 5);
  assert.equal(b.folded(), true);
  assert.equal(p.progress.lineFolded, true);
});

for (const sign of [1, -1]) test('reload checks the direction of travel, sign ' + sign, () => {
  const p = phone(), stash = new Map(), a = p.tab(stash);
  a.start(); p.step(a, 0, 0); p.step(a, 100, 20); a.hidePage();
  assert.equal(stash.size, 1);
  const b = p.tab(stash); b.resume(); assert.equal(stash.size, 0);
  p.step(b, sign * 200, 5, null);
  assert.equal(b.folded(), sign > 0);
  b.end(); b.hidePage(); assert.equal(stash.size, 0);
});
test('fresh selection does not inherit an earlier tab step', () => {
  const p = phone(), stash = new Map(), a = p.tab(stash);
  a.start(); p.step(a, 0, 0); a.hidePage(); a.start(35);
  assert.equal(stash.size, 0); assert.equal(a.folded(), false);
});
