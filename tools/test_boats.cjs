// Synthetic phone storage. No backups or real boat records are opened.
const test = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync(require('node:path').join(__dirname, '../web/app.js'), 'utf8');
function block(start, end) {
  const i = src.indexOf(start), j = src.indexOf(end, i);
  assert.ok(i >= 0 && j > i, start);
  return src.slice(i, j);
}
const code = block('const fuelTrip =', 'function fuelBackup(') +
  block('// Local boat profiles', 'function readService(') +
  block('// Boat profile inputs', 'const store = {');
const oldId = '12000000-0000-4000-8000-000000000001';
const fresh = '12000000-0000-4000-8000-000000000002';
const service = {v:1, boatId:oldId, name:'Demo', engine:'Outboard', service:'', flare:'',
  events:[{id:fresh, kind:'meter', at:1234, hours:0}]};
const fuel = {Type:'Diesel', Kn:'19', Burn:'7', Tank:'36', Price:'5', Reserve:'6', Troll:'', Idle:''};
const fleetKey = 'sfc.boats';
function phone() {
  const rows = new Map();
  const put = (k,v) => rows.set('sfc.'+k, JSON.stringify(v));
  put('state',{speed:23, port:0, magnetic:false, navDash:false, driftMin:30, dShallow:true, planRange:40,
    planSmall:false, fm:false, screen:'dark', hide:true});
  put('portSet',1);
  put('service',service);
  put('fuel',{...fuel,Aboard:'17'});
  put('tracks',[{id:'old'},{id:'new',boatId:oldId}]);
  put('boat',{savedChart:true});
  const original = [...rows];
  const writes = [];
  const storage = {
    get length() { return rows.size; },
    key:i=>[...rows.keys()][i] ?? null,
    getItem:k=>rows.get(k) ?? null,
    setItem(k,v) { writes.push(k); rows.set(k,v); }
  };
  let turn = Promise.resolve();
  const locks = {request(key,fn,workWithLock) {
    if (key==='sfc-boat-recording') {
      assert.equal(fn.ifAvailable,true);
      return workWithLock({});
    }
    assert.equal(key,'sfc-boats');
    const work = turn.then(fn); turn = work.catch(()=>{}); return work;
  }};
  function tab(id=fresh, guard=locks) {
    return Function('localStorage','navigator','crypto', code + '\nreturn firstBoat;')(
      storage,{locks:guard},{randomUUID:()=>id});
  }
  return {rows,put,storage,tab,writes,original,locks};
}
test('one atomic copy, explicit port zero and zero meter survive, old tracks untouched', async () => {
  const p = phone(), migrate = p.tab();
  const first = await migrate();
  assert.deepEqual(first,{v:1,rev:1,active:oldId,boats:[{
    id:oldId, name:'Demo', engine:'Outboard', state:{speed:23,port:0,magnetic:false,navDash:false,driftMin:30,
      dShallow:true,planRange:40,planSmall:false,fm:false},service,fuel
  }]});
  assert.deepEqual(JSON.parse(p.rows.get(fleetKey)),first);
  assert.deepEqual(await migrate(), first);
  assert.deepEqual(p.writes,[fleetKey]);
  assert.deepEqual([...p.rows].filter(([k])=>k!==fleetKey),p.original);
});
test('two tabs create one identity, no guessed port or service record', async () => {
  const p = phone(); p.rows.delete('sfc.service'); p.rows.delete('sfc.portSet');
  const [a,b] = await Promise.all([p.tab()(),p.tab(oldId)()]);
  assert.equal(a.active,fresh); assert.deepEqual(a,b);
  assert.equal(a.boats[0].service,null); assert.equal('port' in a.boats[0].state,false);
  assert.deepEqual(p.writes,[fleetKey]);
});
test('quota failure leaves every old key in place', async () => {
  const p = phone(); p.storage.setItem = () => { throw Error('quota'); };
  await assert.rejects(p.tab()(), /quota/);
  assert.deepEqual([...p.rows],p.original);
});
test('interruption after writing, before verification, recovers the same ID once', async () => {
  const p = phone(); p.rows.delete('sfc.service');
  const get = p.storage.getItem;
  p.storage.getItem = k => { if (p.writes.length) throw Error('interrupted'); return get(k); };
  await assert.rejects(p.tab()(), /interrupted/);
  p.storage.getItem = get;
  assert.equal((await p.tab(oldId)()).active, fresh);
  assert.deepEqual(p.writes,[fleetKey]);
});
test('a silently lost write never confirms migration', async () => {
  const p = phone(); p.storage.setItem = () => {};
  await assert.rejects(p.tab()(), /verify/);
  assert.deepEqual([...p.rows],p.original);
});
test('corrupt, partial or newer data stays available for recovery', async () => {
  for (const [key,raw] of [['boats','{'],['boats','null'],['boats','{"v":2}'],['boats','{"v":1,"boats":[]}'],
    ['service','{}'],['fuel','{}'],['state','null'],['portSet','"unknown"']]) {
    const p = phone(); p.rows.set('sfc.'+key,raw);
    const before = [...p.rows];
    await assert.rejects(p.tab()());
    assert.deepEqual([...p.rows],before); assert.deepEqual(p.writes,[]);
  }
});
test('no cross-tab lock means no migration', async () => {
  const p = phone();
  await assert.rejects(p.tab(fresh,null)(), /coordinate/);
  assert.deepEqual([...p.rows],p.original);
});

test('a live or interrupted activity in another tab leaves the original phone alone', async () => {
  for (const [key,label] of [['anchor',/anchor watch/],['navTo',/Go To/],['drift',/drift/],
    ['trackLive',/recording/],['tail.123.0',/recording/]]) {
    const p = phone();
    const next = p.tab()();
    p.put(key,{started:1});
    const before = [...p.rows];
    await assert.rejects(next,label);
    assert.deepEqual([...p.rows],before);
    assert.deepEqual(p.writes,[]);
    p.rows.delete('sfc.'+key);
    assert.equal((await p.tab()()).active,oldId);
  }
});
test('ended Go To marker is not a live course', async () => {
  const p = phone(); p.put('navTo',false);
  assert.equal((await p.tab()()).active,oldId);
});
test('a partial state or a mismatched log never replaces the original', async () => {
  const p = phone(); p.put('state',{speed:24});
  await assert.rejects(p.tab()(),/port/);
  assert.deepEqual(p.writes,[]);
  const b = phone(), saved = await b.tab()();
  saved.boats[0].service.boatId = fresh; b.put('boats',saved);
  await assert.rejects(b.tab()(),/saved boat/);
  assert.deepEqual(b.writes,[fleetKey]);
});

const label = {boatId:oldId, boatName:'Demo'};
function history(p) {
  return Function('localStorage', 'navigator', 'crypto', code +
    block('const trackOf = ', 'function detachRecording(') +
    block('function boatItinerary(', 'async function harborTiles(') +
    block('function entryOf(', 'async function saveOver(') +
    block('const cleanOf = {', '}, PHOTO_ID =') +
    '};' + testContext)(p.storage,{}, {});
}
const testContext = 'const fmtStamp={format:()=>"now"}, $=()=>({value:""}), newId=()=>"x", ' +
  'sanitizeSeen=()=>null, sanitizeCond=()=>null, cleanStr=(s,n)=>String(s||"").slice(0,n), ' +
  'okNum=(n,a,b)=>Number.isFinite(n)&&n>=a&&n<=b, S={hide:false}, port={}, lastPlan={port}, ' +
  'planPaper=()=>({times:["test"],stops:[],warnings:[]}); ' +
  'return {trackOf, entryOf, cleanOf, boatItinerary, port, savedBoatRef, recoverBoatRef, pageBoat};';
test('the same trip, catch and track keep a local snapshot across a rename or switch', async () => {
  const p = phone(), fleet = await p.tab()();
  const api = history(p);
  assert.deepEqual(api.pageBoat,label);
  fleet.boats[0].name = 'Changed';
  fleet.boats.push({id:fresh, name:'Second', engine:'', state:{}, service:null, fuel:null});
  fleet.active=fresh;
  p.put('boats',fleet);
  const trip = api.boatItinerary(api.port);
  const track = api.trackOf({...label,start:1000,dist:0,pts:[[32,-117,0],[32,-117,8]]});
  const caught = api.entryOf({boat:api.pageBoat, species:'Example'},1234);
  for (const row of [trip, track, caught, api.cleanOf.track(track), api.cleanOf.catch(caught)])
    assert.deepEqual(api.savedBoatRef(row),label);
  assert.deepEqual(history(p).pageBoat,{boatId:fresh,boatName:'Second'});
});
test('editing or restoring an older catch never assigns this boat by default', async () => {
  const p = phone(); await p.tab()();
  const api = history(p);
  for (const original of [{}, {boatId:fresh}, {boatId:fresh,boatName:'Prior'}]) {
    const e = api.entryOf({entry:{id:'old',...original},boat:label},1001);
    assert.deepEqual(api.savedBoatRef(e),original);
    assert.deepEqual(api.savedBoatRef(api.cleanOf.catch(e)),original);
  }
  assert.deepEqual(api.savedBoatRef({boatName:'Unknown'}),{});
  assert.deepEqual(api.savedBoatRef({boatId:fresh,boatName:'a\nb'}),{boatId:fresh});
});
test('recover an interrupted track only from matching saved pieces, never the selected boat', async () => {
  const p = phone(); await p.tab()();
  const {recoverBoatRef} = history(p);
  assert.deepEqual(recoverBoatRef(null,[label,label]),label);
  assert.deepEqual(recoverBoatRef(null,[{},{}]),{});
  assert.deepEqual(recoverBoatRef(null,[label,{}]),{});
  assert.deepEqual(recoverBoatRef(null,[label,{boatId:fresh}]),{});
  assert.deepEqual(recoverBoatRef({},[label]),{});
  assert.deepEqual(recoverBoatRef(label,[{boatId:fresh}]),label);
});
test('single-boat mode and unreadable profiles never tag a new catch', () => {
  const p=phone();
  assert.deepEqual(history(p).pageBoat,{});
  p.rows.set(fleetKey,'{');
  assert.deepEqual(history(p).pageBoat,{});
});

function session(p, runtime={}, id=fresh) {
  const sandbox = 'let rec, anchor, navTo, DRIFT; const $=()=>null;\n' +
    '({rec,anchor,navTo,DRIFT}=runtime);\n';
  return Function('localStorage','navigator','crypto','runtime',sandbox+code+
    '\nreturn {changeBoat,boatTicket,boatCurrent};')(p.storage,{locks:p.locks},{randomUUID:()=>id},runtime);
}
async function twoBoats() {
  const p = phone(), one = await p.tab()();
  const add = session(p), next = await add.changeBoat(add.boatTicket(),{kind:'add',name:'  Second  '});
  return {p, one, next};
}
test('adding a boat never copies another boat’s readings, gear, speed or fuel',async()=>{
  const {p,one,next}=await twoBoats();
  assert.equal(next.active,oldId);
  assert.equal(next.rev,one.rev+1);
  assert.deepEqual(next.boats,[one.boats[0],{id:fresh,name:'Second',engine:'',state:{},service:null,fuel:null}]);
  assert.equal(p.rows.get('sfc.service'),JSON.stringify(service));
});
test('a completed switch invalidates queued edits even after switching back',async()=>{
  const {p,one}=await twoBoats();
  const a=session(p), b=session(p);
  const before=a.boatTicket(), x=b.boatTicket();
  const switched=await b.changeBoat(x,{kind:'select',id:fresh});
  assert.equal(switched.active,fresh);
  assert.equal(a.boatCurrent(before),false);
  await assert.rejects(a.changeBoat(before,{kind:'rename',id:fresh,name:'Wrong'}),/changed/);
  const c=session(p);
  await c.changeBoat(c.boatTicket(),{kind:'select',id:oldId});
  assert.equal(a.boatCurrent(before),false);
  assert.deepEqual(JSON.parse(p.rows.get(fleetKey)).boats[0],one.boats[0]);
});
test('a persisted activity in a different tab blocks selection without ending it',async()=>{
  for(const [k,word] of [['anchor',/anchor watch/],['navTo',/Go To/],['drift',/drift/],
      ['tail.123.5',/recording/],['trackLive',/recording/]]) {
    const {p}=await twoBoats(), api=session(p);
    const queued=api.changeBoat(api.boatTicket(),{kind:'select',id:fresh});
    p.put(k,{active:1});
    const before=[...p.rows];
    await assert.rejects(queued,word);
    assert.deepEqual([...p.rows],before);
    p.rows.delete('sfc.'+k);
    assert.equal((await api.changeBoat(api.boatTicket(),{kind:'select',id:fresh})).active,fresh);
  }
});
test('local activity blocks changes before the first fix or after a storage error',async()=>{
  for(const live of [{rec:{}},{anchor:{}},{navTo:{}},{DRIFT:{on:()=>true}}]) {
    const {p}=await twoBoats(), api=session(p,live), before=[...p.rows];
    await assert.rejects(api.changeBoat(api.boatTicket(),{kind:'select',id:fresh}),/before changing/);
    assert.deepEqual([...p.rows],before);
  }
});
test('a full disk, missing target or invalid name never changes the selected boat',async()=>{
  const {p}=await twoBoats(), a=session(p), before=[...p.rows];
  for(const op of [{kind:'select',id:'gone'}, {kind:'add',name:'  '},
      {kind:'rename',id:fresh,name:'demo'}, {kind:'archive',id:oldId}])
    await assert.rejects(a.changeBoat(a.boatTicket(),op));
  p.storage.setItem=()=>{ throw Error('full'); };
  await assert.rejects(a.changeBoat(a.boatTicket(),{kind:'select',id:fresh}),/full/);
  assert.deepEqual([...p.rows],before);
});
test('rename and archive keep stable IDs, history and the last active boat',async()=>{
  const {p,one}=await twoBoats();
  const apply = op=>{const a=session(p);return a.changeBoat(a.boatTicket(),op);};
  const renamed=await apply({kind:'rename',id:oldId,name:'Renamed'});
  assert.equal(renamed.boats[0].name,'Renamed');
  assert.equal(renamed.boats[0].service.name,'Renamed');
  await apply({kind:'select',id:fresh});
  const out=await apply({kind:'archive',id:oldId});
  assert.equal(out.boats[0].archived,true);
  assert.deepEqual(out.boats[0].service.events,one.boats[0].service.events);
  await assert.rejects(apply({kind:'select',id:oldId}));
  assert.equal(JSON.parse(p.rows.get(fleetKey)).active,fresh);
});

test('another tab recording without a position blocks the switch immediately', async () => {
  const {p}=await twoBoats();
  const original=p.locks.request;
  p.locks.request=(key,opt,run)=>key==='sfc-boat-recording' ? run(null) : original(key,opt,run);
  const a=session(p), before=[...p.rows];
  await assert.rejects(a.changeBoat(a.boatTicket(),{kind:'select',id:fresh}),/recording/);
  assert.deepEqual([...p.rows],before);
});

function settings(p) {
  return Function('localStorage', 'navigator', 'crypto', code +
    block('const store = {', '// Has a home port been picked?') +
    '\nlet portPicked = false; return { store, pick(){portPicked=true;} };')(
    p.storage,{locks:p.locks},{randomUUID:()=>fresh});
}
async function select(p,id) {
  const a = session(p);
  return a.changeBoat(a.boatTicket(),{kind:'select',id});
}
test('new boat never inherits speed, depth, drift or port, common appearance follows the phone', async()=>{
  const {p}=await twoBoats(), first=settings(p), s=first.store.get('state');
  assert.equal(s.port,0);
  assert.equal(first.store.get('portSet',0),1);
  assert.ok(first.store.set('state',{...s,screen:'red',speed:29}));
  await select(p,fresh);
  const b=settings(p);
  assert.deepEqual(b.store.get('state'),{screen:'red',hide:true});
  assert.equal(b.store.get('portSet',0),0);
  assert.ok(b.store.set('state',{screen:'red',hide:true,port:0,speed:12,driftMin:60}));
  assert.equal(settings(p).store.get('portSet',0),0);
  b.pick();
  assert.ok(b.store.set('state',{screen:'light',hide:true,port:0,speed:12,driftMin:60}));
  assert.equal(settings(p).store.get('portSet',0),1);
  await select(p,oldId);
  assert.deepEqual(settings(p).store.get('state'),{...s,screen:'light',speed:29});
  await select(p,fresh);
  assert.deepEqual(settings(p).store.get('state'),{screen:'light',hide:true,port:0,speed:12,driftMin:60});
  for(const [k,v] of p.original) assert.equal(p.rows.get(k),v,k);
});
test('late page cannot change either boat even after switching back',async()=>{
  const {p}=await twoBoats(), a=settings(p);
  const old=a.store.get('state');
  await select(p,fresh);
  const snapshot=[...p.rows];
  assert.equal(a.store.set('state',{...old,speed:5}),false);
  assert.deepEqual([...p.rows],snapshot);
  await select(p,oldId);
  assert.equal(a.store.set('state',{...old,speed:6}),false);
  assert.deepEqual(settings(p).store.get('state'),old);
});
test('a failed settings write leaves the chosen port and preferences together',async()=>{
  const {p}=await twoBoats(); await select(p,fresh);
  const a=settings(p), before=[...p.rows];
  a.pick();
  p.storage.setItem=()=>{throw Error('full');};
  assert.equal(a.store.set('state',{port:1,speed:19}),false);
  assert.equal(settings(p).store.get('portSet',0),0);
  assert.deepEqual([...p.rows],before);
});
test('malformed preferences cannot be silently overwritten with defaults or another boat',async()=>{
  const {p}=await twoBoats();
  p.rows.set('sfc.boatSettings','{');
  const before=[...p.rows], a=settings(p);
  assert.deepEqual(a.store.get('state',{}),{});
  assert.equal(a.store.get('portSet',0),0);
  assert.equal(a.store.set('state',{port:2,speed:18}),false);
  assert.deepEqual([...p.rows],before);
});
test('ordinary phone still reads and writes the original state without creating a fleet',()=>{
  const p=phone(), a=settings(p), state=a.store.get('state');
  assert.equal(state.speed,23);
  assert.equal(a.store.set('state',{...state,speed:31}),true);
  assert.equal(JSON.parse(p.rows.get('sfc.state')).speed,31);
  assert.equal(p.rows.has(fleetKey),false);
  assert.equal(p.rows.has('sfc.boatSettings'),false);
});

test('fuel and service follow the boat ID with zero preserved and no trip details',async()=>{
  const {p}=await twoBoats();
  const a=settings(p).store;
  assert.deepEqual(a.get('service',null),service);
  assert.deepEqual(a.get('fuel',null),fuel);
  await select(p,fresh);
  const b=settings(p).store;
  assert.equal(b.get('fuel',null),null);
  assert.equal(b.get('service',null),null);
  assert.equal(b.set('service',service),false);
  const log={...service,boatId:fresh,name:'Second',events:[{...service.events[0],hours:15}]};
  assert.ok(b.set('service',log));
  assert.ok(b.set('fuel',{...fuel,Tank:'44',Aboard:'13',Miles:'50'}));
  assert.deepEqual(b.get('fuel',null),{...fuel,Tank:'44'});
  assert.deepEqual(b.get('service',null),log);
  await select(p,oldId);
  assert.equal(b.set('service',log),false);
  assert.equal(b.set('fuel',fuel),false);
  assert.deepEqual(settings(p).store.get('service',null),service);
  assert.deepEqual(settings(p).store.get('fuel',null),fuel);
  for (const [k,v] of p.original) assert.equal(p.rows.get(k),v,k);
});
test('rename keeps updated meter history, failed or invalid writes keep both records',async()=>{
  const {p}=await twoBoats(), a=settings(p).store;
  const log={...service,events:[...service.events,{...service.events[0],id:oldId,hours:15}]};
  assert.ok(a.set('service',log));
  const t=session(p);
  await t.changeBoat(t.boatTicket(),{kind:'rename',id:oldId,name:'Original'});
  const s=settings(p).store;
  const before=[...p.rows];
  assert.equal(s.set('fuel',{...fuel,Tank:''}),false);
  p.storage.setItem=()=>{throw Error('full');};
  assert.equal(s.set('service',service),false);
  assert.equal(s.set('fuel',{...fuel,Tank:'70'}),false);
  assert.deepEqual(s.get('service',null),{...log,name:'Original'});
  assert.deepEqual([...p.rows],before);
});
test('a page open before migration cannot edit the retained fuel or service',async()=>{
  const p=phone(), a=settings(p).store;
  await p.tab()();
  const before=[...p.rows];
  assert.equal(a.set('fuel',{...fuel,Tank:'100'}),false);
  assert.equal(a.set('service',{...service,name:'Late'}),false);
  assert.deepEqual([...p.rows],before);
});

function restorePhone(p) {
  const locks = {request:(_name, work)=>work()};
  return Function('localStorage','navigator','crypto',code +
    '\nreturn {previewBoatFile, applyBoatFile, readBoatRecord};')(p.storage,{locks},{randomUUID:()=>fresh});
}
test('legacy preview is read only and the user can skip both sections',async()=>{
  const {p}=await twoBoats(); await select(p,fresh);
  const a=restorePhone(p), before=[...p.rows];
  const plan=a.previewBoatFile({fuel:{...fuel,Aboard:'31'},speed:39});
  assert.equal(plan.name,'Second');
  assert.deepEqual(plan.fuel.next,fuel);
  assert.equal(plan.service.next,null);
  assert.deepEqual([...p.rows],before);
  assert.deepEqual(await a.applyBoatFile(plan,[]),[]);
  assert.deepEqual([...p.rows],before);
});
test('an identified service log cannot relabel another boat or bring its fuel with it',async()=>{
  const {p}=await twoBoats(); await select(p,fresh);
  const a=restorePhone(p), before=[...p.rows];
  for(const bad of [service,{...service,name:'Second'}, {...service,boatId:'bad'}]){
    const plan=a.previewBoatFile({fuel,service:bad});
    assert.equal(plan.service.next,null);
    assert.equal(plan.fuel.next,null);
    await assert.rejects(a.applyBoatFile(plan,['service']),/unavailable/i);
  }
  assert.deepEqual([...p.rows],before);
});
test('only selected records restore and a repeated file adds nothing',async()=>{
  const {p}=await twoBoats(); await select(p,fresh);
  const a=restorePhone(p), file={fuel,service:{...service,boatId:fresh, name:'Old name'}};
  const first=a.previewBoatFile(file);
  assert.deepEqual(await a.applyBoatFile(first,['service']),['service']);
  assert.equal(a.readBoatRecord('service').name,'Second');
  assert.equal(a.readBoatRecord('service').events[0].hours,0);
  assert.equal(a.readBoatRecord('fuel'),null);
  const again=a.previewBoatFile(file);
  assert.equal(again.service.next,null);
  assert.deepEqual(await a.applyBoatFile(again,['fuel']),['fuel']);
  assert.deepEqual(a.readBoatRecord('fuel'),fuel);
  const done=a.previewBoatFile(file);
  assert.equal(done.fuel.next,null);
  assert.equal(done.service.next,null);
  for(const [k,v] of p.original) assert.equal(p.rows.get(k),v);
});
test('conflicting readings and tank values stay on the phone, a missing earlier event can be added',async()=>{
  const {p}=await twoBoats(), a=restorePhone(p);
  const earlier={id:oldId,kind:'meter',at:123,hours:4};
  const file={fuel:{...fuel,Tank:'200'},service:{...service,engine:'Other',
    events:[earlier,{...service.events[0],hours:123}]}};
  const plan=a.previewBoatFile(file);
  assert.equal(plan.fuel.next,null);
  assert.match(plan.fuel.note,/differ/i);
  assert.match(plan.service.note,/conflict/i);
  assert.deepEqual(await a.applyBoatFile(plan,['service']),['service']);
  assert.deepEqual(a.readBoatRecord('service'),{...service,events:[earlier,...service.events]});
  assert.deepEqual(a.readBoatRecord('fuel'),fuel);
  assert.equal(a.previewBoatFile(file).service.next,null);
});
test('an intervening save or a changed selection invalidates the preview without writing',async()=>{
  const {p}=await twoBoats(); await select(p,fresh);
  const a=restorePhone(p), preview=a.previewBoatFile({fuel});
  assert.ok(settings(p).store.set('fuel',{...fuel,Tank:'88'}));
  const before=[...p.rows];
  await assert.rejects(a.applyBoatFile(preview,['fuel']),/changed/i);
  assert.deepEqual([...p.rows],before);
  const next=a.previewBoatFile({service:{...service,boatId:fresh}});
  await select(p,oldId);
  const after=[...p.rows];
  await assert.rejects(a.applyBoatFile(next,['service']),/changed/i);
  assert.deepEqual([...p.rows],after);
});
test('interruption between two sections keeps the first and offers only the missing one',async()=>{
  const {p}=await twoBoats(); await select(p,fresh);
  const a=restorePhone(p), file={fuel,service:{...service,boatId:fresh}};
  const write=p.storage.setItem;
  p.storage.setItem=(k,v)=>{if(k.endsWith('.service'))throw Error('full');write(k,v);};
  await assert.rejects(a.applyBoatFile(a.previewBoatFile(file),['fuel','service']),/full/);
  p.storage.setItem=write;
  const reopened=restorePhone(p), retry=reopened.previewBoatFile(file);
  assert.equal(retry.fuel.next,null);
  assert.ok(retry.service.next);
  await reopened.applyBoatFile(retry,['service']);
  assert.deepEqual(reopened.readBoatRecord('fuel'),fuel);
  assert.equal(reopened.readBoatRecord('service').events.length,1);
});

const thirdId='12000000-0000-4000-8000-000000000003';
const thirdLog={...service,name:'Third',boatId:thirdId};
test('a new boat from an older file has only the selected sections and keeps its ID',async()=>{
  const {p,next}=await twoBoats(), a=session(p,{},'12000000-0000-4000-8000-000000000004'), ticket=a.boatTicket();
  const added=await a.changeBoat(ticket,{kind:'add',name:'New boat',
    imported:{file:{fuel,service:thirdLog,speed:41},selected:['service']}});
  assert.deepEqual(added.boats.slice(0,2),next.boats);
  assert.equal(added.active,oldId);
  assert.deepEqual(added.boats[2],{id:thirdId,name:'New boat',engine:thirdLog.engine,state:{},fuel:null,
    service:{...thirdLog,name:'New boat'}});
  assert.equal(a.boatCurrent(ticket),false);
  assert.equal(a.boatCurrent(a.boatTicket()),true);
  const written=[...p.rows];
  await assert.rejects(a.changeBoat(a.boatTicket(),{kind:'add',name:'Copy',
    imported:{file:{service:thirdLog},selected:['service']}}),/already/i);
  assert.deepEqual([...p.rows],written);
});
test('an old file cannot revive an archived ID or select empty or malformed sections',async()=>{
  const {p}=await twoBoats(), a=session(p,{},'12000000-0000-4000-8000-000000000004');
  await a.changeBoat(a.boatTicket(),{kind:'archive',id:fresh});
  const before=[...p.rows];
  for (const [file,selected] of [
    [{service:{...service,boatId:fresh}},['service']],
    [{service:thirdLog},[]],
    [{fuel},['service']],
    [{service:{...thirdLog,events:[{}]},fuel},['fuel']],
    [{fuel:{...fuel,Tank:'0'}},['fuel']]
  ]) {
    const b=session(p,{},'12000000-0000-4000-8000-000000000004');
    await assert.rejects(b.changeBoat(b.boatTicket(),{kind:'add',name:'Third',imported:{file,selected}}));
    assert.deepEqual([...p.rows],before);
  }
});
test('new-boat import cannot absorb an existing record or survive a full-disk failure as an empty boat',async()=>{
  const {p}=await twoBoats(), a=session(p,{},'12000000-0000-4000-8000-000000000004'), ticket=a.boatTicket();
  const op={kind:'add',name:'Third',imported:{file:{service:thirdLog,fuel},selected:['fuel','service']}};
  const k='sfc.boat.'+thirdId+'.fuel';
  p.rows.set(k,JSON.stringify(fuel));
  await assert.rejects(a.changeBoat(ticket,op));
  p.rows.delete(k);
  const before=[...p.rows];
  p.storage.setItem=()=>{throw Error('full');};
  await assert.rejects(a.changeBoat(ticket,op),/full/);
  assert.deepEqual([...p.rows],before);
  assert.ok(a.boatCurrent(ticket));
});

function fleetSession(p, runtime={}) {
  return Function('localStorage','navigator','crypto','runtime',
    'let {rec,anchor,navTo,DRIFT}=runtime;\n'+code+
    '\nreturn {fleetFile,reviewFleet,addFleet,current:()=>pageBoat,service:()=>readBoatRecord("service")};')(p.storage,{locks:p.locks},{randomUUID:()=>fresh},runtime);
}
test('fleet file includes inactive and archived profiles, overriding stale seed values and omitting common data', async()=>{
  const {p,next}=await twoBoats();
  next.boats[1].archived=true;
  p.put('boats',next);
  p.put('boatSettings',{v:1,common:{hide:true},profiles:{[oldId]:{speed:31,port:0},[fresh]:{speed:16}}});
  p.put('boat.'+oldId+'.fuel',null);
  p.put('boat.'+fresh+'.fuel',{...fuel,Aboard:'30'});
  p.put('boat.'+fresh+'.service',{...service,boatId:fresh,name:'Old name'});
  const {fleet}=fleetSession(p).fleetFile();
  assert.equal(fleet.v,1);
  assert.equal(fleet.boats.length,2);
  const [a,b]=fleet.boats;
  assert.deepEqual(a.state,{speed:31,port:0});
  assert.equal(a.fuel,null);
  assert.equal(b.archived,true);
  assert.equal(b.service.name,'Second');
  assert.equal(b.service.events[0].hours,0);
  assert.deepEqual(b.fuel,fuel);
  assert.equal(b.state.speed,16);
  assert.equal('common' in fleet,false);
});
test('fleet file fails closed on unreadable inactive records and stale pages',async()=>{
  const {p,next}=await twoBoats(), page=fleetSession(p);
  p.put('boat.'+fresh+'.service',service);
  assert.throws(()=>page.fleetFile());
  p.rows.delete('sfc.boat.'+fresh+'.service');
  p.put('boats',{...next,rev:3});
  assert.throws(()=>page.fleetFile());
  p.rows.set(fleetKey,'{');
  assert.throws(()=>fleetSession(p).fleetFile());
});
test('restore selected IDs only, keeping local settings, active boat and history on repeat',async()=>{
  const {p}=await twoBoats(), file=fleetSession(p).fleetFile();
  const dest=phone(); await dest.tab()();
  const a=fleetSession(dest), history=dest.rows.get('sfc.tracks');
  file.fleet.boats[0].name='Changed name';
  file.fleet.boats[1].state={speed:24,hide:true};
  const plan=a.reviewFleet(file);
  assert.deepEqual(plan.add.map(b=>b.id),[fresh]);
  assert.equal(plan.skipped.length,1);
  await assert.rejects(a.addFleet(plan,[oldId]));
  assert.equal(await a.addFleet(plan,[fresh]),1);
  const d=JSON.parse(dest.rows.get(fleetKey));
  assert.equal(d.active,oldId);
  assert.equal(d.boats[0].name,'Demo');
  assert.deepEqual(d.boats[1].state,{speed:24});
  assert.deepEqual(a.reviewFleet(file).add,[]);
  assert.equal(dest.rows.get('sfc.tracks'),history);
});
test('ambiguous names, corrupt IDs and foreign service IDs never overwrite local boats',async()=>{
  const {p}=await twoBoats(), file=fleetSession(p).fleetFile();
  const dest=phone(); await dest.tab()();
  const a=fleetSession(dest), before=[...dest.rows];
  file.fleet.boats[1].name='  dEMo ';
  assert.equal(a.reviewFleet(file).add.length,0);
  file.fleet.boats[1].service=service;
  assert.throws(()=>a.reviewFleet(file));
  file.fleet.boats[1].id=oldId;
  assert.throws(()=>a.reviewFleet(file));
  assert.deepEqual([...dest.rows],before);
});
test('fleet restore never switches during a watch, loses an update or partly writes on quota',async()=>{
  const {p}=await twoBoats(), file=fleetSession(p).fleetFile();
  const dest=phone(); await dest.tab()();
  const a=fleetSession(dest), plan=a.reviewFleet(file), before=[...dest.rows];
  dest.put('anchor',{on:true});
  await assert.rejects(a.addFleet(plan,[fresh]),/anchor/);
  dest.rows.delete('sfc.anchor');
  dest.storage.setItem=()=>{throw Error('quota');};
  await assert.rejects(a.addFleet(plan,[fresh]),/quota/);
  assert.deepEqual([...dest.rows],before);
  dest.put('boat.'+fresh+'.fuel',fuel);
  await assert.rejects(a.addFleet(plan,[fresh]));
  assert.equal(dest.rows.get(fleetKey),before.find(([k])=>k===fleetKey)[1]);
});

test('first fleet import immediately binds future saves to the retained local boat', async()=>{
  const {p}=await twoBoats(), file=fleetSession(p).fleetFile();
  const dest=phone(), a=fleetSession(dest);
  const old=a.current();
  assert.deepEqual(old,{});
  const review=a.reviewFleet(file);
  assert.equal(await a.addFleet(review,[fresh]),1);
  assert.deepEqual(a.current(),{boatId:oldId,boatName:'Demo'});
  assert.deepEqual(old,{});
  assert.equal(a.service().name,'Demo');
  assert.equal(a.fleetFile().fleet.boats.length,2);
});
test('a fuel-only file cannot repeatedly create new boats without an ID after a rename',async()=>{
  const {p}=await twoBoats(), a=session(p,{},thirdId);
  const spec={kind:'add',name:'Another',imported:{file:{fuel:{...fuel,Tank:'47'}},selected:['fuel']}};
  await a.changeBoat(a.boatTicket(),spec);
  const b=session(p);
  await b.changeBoat(b.boatTicket(),{kind:'rename',id:thirdId,name:'Renamed'});
  const c=session(p,{},'12000000-0000-4000-8000-000000000004');
  const before=[...p.rows];
  await assert.rejects(c.changeBoat(c.boatTicket(),spec),/already/i);
  assert.deepEqual([...p.rows],before);
});
