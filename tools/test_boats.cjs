// Synthetic phone storage. No backups or real boat records are opened.
const test = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync(require('node:path').join(__dirname, '../web/app.js'), 'utf8');
function block(start, end) {
  const i = src.indexOf(start), j = src.indexOf(end, i);
  assert.ok(i >= 0 && j > i, start);
  return src.slice(i, j);
}
const code = block('const fuelFields =', 'function fuelBackup(') +
  block('const serviceText =', 'function readService(') +
  block('// Local boat profiles', '// End local boat profiles');
const oldId = '12000000-0000-4000-8000-000000000001';
const fresh = '12000000-0000-4000-8000-000000000002';
const service = {v:1, boatId:oldId, name:'Demo', engine:'Outboard', service:'', flare:'',
  events:[{id:fresh, kind:'meter', at:1234, hours:0}]};
const fuel = {Type:'Diesel', Kn:'19', Burn:'7', Tank:'36', Price:'5', Reserve:'6', Troll:'', Idle:''};
const fleetKey = 'sfc.boats';
function phone() {
  const rows = new Map();
  const put = (k,v) => rows.set('sfc.'+k, JSON.stringify(v));
  put('state',{speed:23, port:0, magnetic:false, driftMin:30, dShallow:true, planRange:40,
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
  const locks = {request(key,fn) {
    assert.equal(key,'sfc-boats');
    const work = turn.then(fn); turn = work.catch(()=>{}); return work;
  }};
  function tab(id=fresh, guard=locks) {
    return Function('localStorage','navigator','crypto', code + '\nreturn firstBoat;')(
      storage,{locks:guard},{randomUUID:()=>id});
  }
  return {rows,put,storage,tab,writes,original};
}
test('one atomic copy, explicit port zero and zero meter survive, old tracks untouched', async () => {
  const p = phone(), migrate = p.tab();
  const first = await migrate();
  assert.deepEqual(first,{v:1,rev:1,active:oldId,boats:[{
    id:oldId, name:'Demo', engine:'Outboard', state:{speed:23,port:0,magnetic:false,driftMin:30,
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
