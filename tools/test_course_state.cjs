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
  part('const bearing =', 'const brg3 ='),
  part('let gpsLag =', 'let clockOff ='),
  'const pinsStarted = false;', // These synthetic phones never mount the map pin layer.
  part('function pinProtection()', 'function changePin('),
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
      $: k => k === '#navAsk.undo:not([hidden])' ? null : (nodes[k] ||= { hidden: true, nextSibling: {}, classList: { toggle: noop }, getAttribute: noop, setAttribute: noop }),
      aheadBack: noop, shelfUI: noop, rdAside: noop, sheet: noop, optShow: noop, navShow: noop, navWatchOn: noop, wakeOn: noop, wakeOff: noop,
      boatUsers: new Set(), boatPaint: noop, boatDone: noop, homeHook: noop, navSay: noop, boatTrouble: noop, clockCheck: noop, boatAt: null };
    return Function(...Object.keys(env), [
      'let tapMarker, lastFix, undo, resume; const navAsk = (q,y,fn) => undo=fn, setTimeout = fn => resume=fn;',
      'const navHid = () => !!navTo?.hid, navHud = () => { if (navTo) lineNote(); }, navAge = navHud;', code,
      'return {start:(lat=34,lon=-118)=>startNav([lat,lon],"Test"), resume:()=>resume?.(), undo:()=>undo(), end:stopNav, hidePage:rememberStep, active:()=>!!navTo, scroll:v=>{$("#navDash").scrollTop=$("#navScroll").scrollTop=v;}, offsets:()=>[$("#navDash").scrollTop,$("#navScroll").scrollTop], lose:()=>{navLost=true;lineNote()},',
      'measure:p=>{onNavFix(p); return {stamp:navFix?.stamp,sog:navFix?.sog,cog:navFix?.cog,doubt:navDoubt()?.kind};},',
      'folded:()=>$("#straight").hidden, fix:(m,acc,age,speed=5)=>onNavFix({timestamp:Date.now()-age,',
      'coords:{latitude:33+m/100000,longitude:-118,accuracy:acc,speed,heading:0}})}'
    ].join('\n'))(...Object.values(env));
  };
  mem.move = (tab, m, acc = 6, age = 0) => { now += 20000; tab.fix(m, acc, age); };
  mem.step = (tab, m, seconds, speed = 0) => { now += seconds * 1000; tab.fix(m, 5, 100, speed); };
  mem.advance = ms => (now += ms);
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
  assert.equal(a.folded(),true);
  const before = structuredClone(p.saved);
  a.start(); assert.equal(a.folded(),false);
  assert.notEqual(p.saved.courseId, before.courseId);
  assert.deepEqual(p.saved.from, before.from);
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

// The two panels consume navFix.sog and navFix.cog. Exercise the actual GPS
// calculation, independent of the marker and the synthetic lineNote-only HUD.
function motionTrip() {
  const p = phone(), tab = p.tab();
  tab.start(33.4115, -117.692);
  function fix(speed, heading, north = 0, accuracy = 6, elapsed = 1500) {
    const timestamp = p.advance(elapsed) - 100;
    const result = tab.measure({timestamp, coords: {
      latitude: 33.4445 + north / 100000, longitude: -117.699, accuracy, speed, heading
    }});
    assert.equal(result.stamp, timestamp, 'the new measurement must be accepted');
    return result;
  }
  return {fix, lose:tab.lose};
}

for (const [name, north, speed, heading, stopNorth = 0] of [
  ['rough displacement', 25, 3.2, null],
  ['rough same point', 0, 5, null],
  ['rough then phone heading', 25, 5, 120],
  ['no outage, phone heading', null, null, 120],
  ['no outage, position jump', null, null, null, 25]
]) test('explicit zero stops guidance after ' + name, () => {
  const {fix} = motionTrip();
  const live = fix(5, 120);
  assert.equal(live.doubt, undefined);
  assert.ok(live.sog > 9 && live.cog === 120);
  if (north !== null) assert.equal(fix(speed, 120, north, 175).doubt, 'rough');
  const stopped = fix(0, heading, stopNorth);
  assert.equal(stopped.doubt, undefined);
  assert.equal(stopped.sog, 0, JSON.stringify(stopped));
  if (heading === null) assert.equal(stopped.cog, null, 'no inferred course at zero speed');
});

for (const gap of ['rough', 'lost', 'aged']) test('no inferred travel across ' + gap + ' GPS', () => {
  const {fix, lose} = motionTrip();
  fix(5, 120);
  if (gap === 'rough') assert.equal(fix(5, 120, 0, 175).doubt, 'rough');
  if (gap === 'lost') lose();
  const next = fix(null, null, 25, 6, gap === 'aged' ? 66000 : 1500);
  assert.equal(next.doubt, undefined);
  assert.equal(next.sog, null, JSON.stringify(next));
  assert.equal(next.cog, null);
});

test('fresh measured motion after rough GPS starts without the rough sample', () => {
  const {fix} = motionTrip();
  fix(5, 120);
  assert.equal(fix(5, 120, 25, 175).doubt, 'rough');
  const next = fix(3, 160);
  assert.equal(next.doubt, undefined);
  assert.ok(Math.abs(next.sog - 3 * 1.94384) < 1e-6 && next.cog === 160, JSON.stringify(next));
});

test('two good fixes still supply motion when speed and heading are missing', () => {
  const {fix} = motionTrip();
  fix(null, null);
  const next = fix(null, null, 25, 6, 5000);
  assert.equal(next.doubt, undefined);
  assert.ok(Math.abs(next.sog - 5 * 1.94384) < 1e-6 && next.cog === 0, JSON.stringify(next));
});

for (const [distance, precision] of [[5, 6], [11, 6], [9, 2], [24, 18]]) {
  test('a stopped fix then GPS scatter of ' + distance + ' m does not start a turn', () => {
    const {fix} = motionTrip();
    fix(0, null, 0, precision);
    const next = fix(null, null, distance, precision, 3000);
    assert.equal(next.doubt, undefined);
    assert.equal(next.sog, null, JSON.stringify(next));
    assert.equal(next.cog, null);
  });
}
test('real displacement after a stop can still start navigation', () => {
  const {fix} = motionTrip();
  fix(0, null);
  const next = fix(null, null, 30, 6, 5000);
  assert.ok(Math.abs(next.sog - 6 * 1.94384) < 1e-6 && next.cog === 0, JSON.stringify(next));
});

test('small successive fixes can establish motion beyond GPS scatter', () => {
  const {fix} = motionTrip();
  fix(0, null);
  for (const north of [5, 10]) assert.equal(fix(null, null, north, 6, 2000).sog, null);
  const moving = fix(null, null, 15, 6, 2000);
  assert.ok(Math.abs(moving.sog - 2.5 * 1.94384) < 1e-6 && moving.cog === 0, JSON.stringify(moving));
});
for (const gap of ['lost', 'rough', 'stop', 'expired']) {
  test('do not carry a motion reference through ' + gap, () => {
    const {fix, lose} = motionTrip();
    fix(0, null);
    fix(null, null, 8, 6, 2000);
    if (gap === 'lost') lose();
    if (gap === 'rough') fix(null, null, 8, 175);
    if (gap === 'stop') fix(0, 180, 8);
    const next = fix(null, null, 16, 6, gap === 'expired' ? 59000 : 2000);
    assert.equal(next.sog, null);
    assert.equal(next.cog, null);
  });
}

// Paired watches. Use the real callbacks, panel formatters and marker painter.
// Only the phone, map, recording sink and DOM are in memory. Read immediately
// after delivery: calling navHud from this test would mask a missed redraw.
const watches = [
  // Single-boat phone with no saved profile. Load the same recording helpers as the app.
  'const pageSelection = {ticket:null}, pageBoat = {};',
  part('const serviceText =', '// Pinned for this page.'),
  part('function savedBoatRef(', 'function recoverBoatRef('),
  part('function boatTicket()', 'function boatCurrent('),
  part('let trackPending =', 'function startTrack()'),
  part('const nmBetween =', 'const fmtDur ='),
  part('const fmtHM =', '\n'),
  part('function startTrack()', '// Every point is put away'),
  part('function rememberSpotPoint(', 'function spotPreview('),
  part('const boatUsers =', '// the map goes along'),
  part('function boatDone(', '// ---------- copy the boat'),
  'const pinsStarted = false;', // These synthetic phones never mount the map pin layer.
  part('function pinProtection()', 'function changePin('),
  part('let navTo = store.get(', 'const navFromOk ='),
  part('const navHid =', 'function navShow('),
  part('function navDoubt()', "window.addEventListener('pagehide', rememberStep)"),
  part('function onNavFix(', '// The boat and the target'),
  part('const navVmg =', "$('#navEnd').onclick"),
  part('const hmTile =', 'function navDashBuild('),
  part('function navDash(msg)', "$('#navDashBtn').onclick")
].join('\n');

function paired(dash) {
  const noop = () => {}, nodes = {}, callbacks = [];
  const node = () => {
    const keys = new Set();
    return {hidden:true, dataset:{}, style:{}, textContent:'', setAttribute:noop,
      querySelector:node, classList:{contains:k=>keys.has(k),
        toggle:(k,on)=>on ? keys.add(k) : keys.delete(k)}};
  };
  const $ = k => nodes[k] ||= node();
  const el = $('#navDash')._el = {msg:node(), steer:node(), big:node(), sub:node(),
    arrow:node(), more:node(), rot:0, tiles:Array.from({length:9}, () => ({b:node(), i:node(), d:node()}))};
  // navAge can update just the last compact tile, without rebuilding the row.
  const eta = $('#navNums .nb:last-child');
  Object.defineProperty($('#navNums'), 'innerHTML', {
    set(html) { eta.innerHTML = html.split('<span class="nb">').pop(); }
  });
  Object.defineProperty($('#navSub'), 'innerHTML', {set(html) { this.textContent = html; }});
  const marker = node(), drawn = new Set();
  const layer = (points, options) => ({
    options, addTo() { drawn.add(this); return this; }, setLatLng() { return this; }, setRadius:noop,
    getLatLngs:()=>points, setLatLngs:next=>{ points=next; }, bringToBack:noop,
    addLatLng:noop, getElement:()=>marker
  });
  const ll = (lat,lng) => Array.isArray(lat) ? ll(...lat) : typeof lat === 'object' ? lat :
    {lat,lng, equals:p=>lat === p.lat && lng === p.lng};
  const start = 1700000000000;
  let now = start;
  let recorded;
  const env = {
    $, Date:class extends Date { static now() { return now; } }, performance:{now:()=>now-start},
    navigator:{geolocation:{watchPosition(fn) { return callbacks.push(fn); }}},
    store:{get:()=>({lat:33.4115,lon:-117.692,from:[33.4445,-117.699],name:'Trial'})},
    L:{latLng:ll,polyline:layer,circle:layer,marker:layer,divIcon:noop},
    map:{on:noop, removeLayer:l=>drawn.delete(l),
      project:p=>({add:([x,y])=>ll(p.lat-y/1e4, p.lng+x/1e4)}), unproject:p=>p,
      distance:(a,b)=>Math.abs(ll(a).lat-ll(b).lat)*111200},
    document:{body:node()}, CFG:{bearingChoice:false}, S:{navDash:dash,speed:20}, C:null, placing:false, meC:null,
    setInterval:noop, wakeOn:noop, soon:()=>({then:noop}), trackUI:noop,
    // No completed removal in this in-memory recording. Both watches see the same storage state.
    keptRaw:key=>{ assert.equal(key,'tracksEmptied'); return null; },
    recSave:r=>{ recorded = {points:r.pts.map(p=>p[0]), metres:r.dist*1852}; },
    labBoat:noop, meFresh:noop, boatKeep:noop, boatTaps:noop, meOpen:()=>false,
    lineProgress:noop, lineNote:noop, wxUI:noop, navDashMore:noop, todayTemp:noop, curThere:()=>false,
    navDepthFt:()=>null, fmtClock:{format:()=> '1:00 PM'}, icon:()=>'', esc:s=>s
  };
  const read = Function(...Object.keys(env), watches + '\n' +
    'let rec, lastFix; startTrack(); navFitted=true; boatUsers.add("nav"); navWatchOn();' +
    'return () => ({doubt:navDoubt()?.kind, navStamp:navFix?.stamp, boatTime:boatAt?.t});')(...Object.values(env));
  assert.equal(callbacks.length, 2);
  return (who, stamp, accuracy=6, heading=120, north=0) => {
    now = Math.max(now+10, start+stamp+100);
    callbacks[who]({timestamp:start+stamp, coords:{
      latitude:33.4445+north/111200,longitude:-117.699,speed:5,heading,accuracy
    }});
    const head = [...drawn].some(l=>l.options?.color === '#e8112d' && l.options.pane === 'trk');
    return {...read(), head, recorded, cog:String(marker.dataset.cog), uncertain:marker.classList.contains('uncertain'),
      turn:dash ? el.big.textContent : $('#navSub').textContent,
      notice:dash ? (el.msg.hidden ? '' : el.msg.textContent) : $('#navSub').textContent,
      motion:dash ? [0,2,4,5,6].map(i=>el.tiles[i].b.textContent) : [eta.innerHTML]};
  };
}

const TRACK = 0, NAV = 1;
for (const dash of [false,true]) {
  const panel = dash ? 'Dash' : 'compact';
  function live(r) {
    assert.equal(r.doubt, undefined, JSON.stringify(r));
    assert.ok(r.head && !r.uncertain && r.cog === '120', JSON.stringify(r));
    assert.match(r.turn, /50° right/);
    if (dash) {
      assert.equal(r.motion[1], '9.7');
      assert.ok(r.motion.every(v=>v && v !== '—'), JSON.stringify(r));
    } else assert.match(r.motion[0], /<b>\d/);
  }
  function rough(r) {
    assert.equal(r.doubt, 'rough', JSON.stringify(r));
    assert.match(r.notice, /±175 m/);
    assert.doesNotMatch(r.turn, /right|left|on course| kn/i);
    assert.ok(!r.head && r.uncertain && r.cog === '', JSON.stringify(r));
    if (dash) assert.deepEqual(r.motion, Array(5).fill('—'));
    else assert.match(r.motion[0], /<b>—<\/b><small>ETA/);
  }
  function moving() {
    const deliver = paired(dash);
    deliver(TRACK, 0);
    live(deliver(NAV, 0));
    return deliver;
  }
  // Each watch advances from the shared first fix to a point 15 m north.
  // The second delivery is 200 ms behind its peer, not behind its own first fix.
  test(panel + ': Track records its next good point 200 ms behind Go To', () => {
    const fix = moving();
    const ahead = fix(NAV, 3200, 6, 120, 15);
    const later = fix(TRACK, 3000, 6, 120, 15);
    assert.deepEqual(later.recorded.points, [33.4445, +(33.4445 + 15/111200).toFixed(6)]);
    assert.ok(Math.abs(later.recorded.metres - 15) < .01, JSON.stringify(later.recorded));
    assert.equal(later.boatTime, ahead.navStamp, 'recording must not rewind the marker');
    live(later);
  });
  test(panel + ': Go To advances its turn 200 ms behind Track', () => {
    const fix = moving();
    const ahead = fix(TRACK, 3200, 6, 270, 15);
    const later = fix(NAV, 3000, 6, 270, 15);
    assert.equal(later.navStamp, ahead.boatTime - 200, JSON.stringify(later));
    assert.equal(later.boatTime, ahead.boatTime, 'steering must not rewind the marker');
    assert.equal(later.cog, '270');
    assert.equal(later.doubt, undefined);
    assert.match(later.turn, /100° (?:← )?left/);
  });
  test(panel + ': both rough, earlier and equal good Go To cannot restore motion', () => {
    const fix = moving();
    fix(TRACK, 1500, 175);
    rough(fix(NAV, 1500, 175));
    rough(fix(NAV, 1300, 6, 270));
    rough(fix(NAV, 1500, 6, 270));
  });
  for (const who of [TRACK,NAV]) {
    const name = who === TRACK ? 'Track' : 'Go To';
    test(panel + ': rough ' + name + ' alone invalidates both, including a displaced peer replay', () => {
      const fix = moving();
      rough(fix(who, 1500, 175));
      rough(fix(1-who, 1500, 6, 270, 25));
    });
    test(panel + ': rough ' + name + ' wins when the peer already delivered good at that time', () => {
      const fix = moving();
      fix(1-who, 1500);
      rough(fix(who, 1500, 175));
    });
    test(panel + ': ignore older rough ' + name + ' after newer good fixes', () => {
      const fix = moving();
      fix(TRACK, 1500);
      live(fix(NAV, 1500));
      live(fix(who, 1300, 175, 270, 25));
    });
    test(panel + ': first good time after rough, ' + name + ' first, peer at same NEW time', () => {
      const fix = moving();
      fix(TRACK, 1500, 175);
      rough(fix(NAV, 1500, 175));
      fix(who, 1501);
      live(fix(1-who, 1501));
      live(fix(who, 1500, 175, 270, 25));
    });
  }
}

for (const [label, step, speed] of [
  ['moving', 2000, 3], ['stopped', 2000, 0], ['just past a minute', 60500, 3]
]) test('a position jump cannot issue a turn with a plausible speed - ' + label, () => {
  const p = phone(), tab = p.tab();
  tab.start();
  const read = (elapsed, north) => tab.measure({
    timestamp: p.advance(elapsed) - 100,
    coords: {latitude:33 + north / 100000, longitude:-118, accuracy:5, speed, heading:180}
  });
  const start = read(1500, 0);
  const jump = read(step, 5000);
  assert.equal(jump.doubt, 'lost');
  assert.equal(jump.stamp, start.stamp);
  assert.equal(read(0, 0).doubt, 'lost', 'replaying the jump time cannot restore guidance');
  const recovery = read(2000, -10);
  assert.equal(recovery.doubt, undefined);
  assert.ok(recovery.stamp > start.stamp);
});
