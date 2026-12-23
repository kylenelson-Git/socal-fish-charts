// Run with node tools/check_alert_updates.cjs [app.js]. The release suite runs it through tools/test_warning_timing.py.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const file = process.argv[2] || path.resolve(__dirname, '../web/app.js');
const source = fs.readFileSync(file, 'utf8');
const api = require('./safety_section.cjs')(file);
const now = Date.parse('2026-12-11T20:15:00Z');
const stamp = minutes => new Date(now + minutes * 60000).toISOString();
const make = (id, t, old=null, kind=old?'Update':'Alert', zones=['PZZ740']) => ({
  id, sender:'examples.invalid', sent:stamp(t), messageType:kind,
  event:'Gale Warning', geocode:{UGC:zones}, effective:stamp(-80), onset:stamp(900+t), ends:stamp(1150),
  references: old ? [{identifier:old.id, sent:old.sent, sender:old.sender}] : []
});
const read = (messages, prior={}, complete) => api.reconcile(messages.map(properties=>({properties})),
  prior.list||[], now, z=>['PZZ740','PZZ745'].includes(z), {complete,history:prior.history});
const ids = result => Array.from(result.list, a=>a.id).sort();
const a=make('A',-70), b=make('B',-60), c=make('C',-50,a,'Cancel');
const noStart=read([{...a, onset:null}]).list[0];
assert.equal(noStart.onset,null);
assert(api.possible(noStart));
const pair=read([a,b]);
const partial=read([c],pair,false);
assert.deepEqual(ids(partial),['B']);
assert.equal(partial.list[0].cached,true);
assert.equal(partial.notices.length,1);
assert.deepEqual(ids(read([],partial,true)),[]);
assert.deepEqual(ids(read([b],partial,true)),['B']);
assert(!read([b],partial,true).list[0].cached);
const area=read([{...a,geocode:{UGC:['PZZ740','PZZ745']}}]);
const split=read([c],area,false);
assert.deepEqual(Array.from(split.list[0].zones),['PZZ745']);
assert.deepEqual(ids(read([{...c,sender:'unrelated.invalid'}],pair,false)),['A','B']);
const v1=make('A1',-50), v2=make('A2',-40,v1), v3=make('A3',-30,v2);
const latest=read([v3], read([v2],read([v1])));
const saved=JSON.parse(JSON.stringify(latest));
assert.deepEqual(ids(read([v2],saved,false)),['A3']);
assert.deepEqual(ids(read([v2],saved,true)),['A3']);
assert.deepEqual(ids(read([v1],saved,false)),['A3']);
assert.deepEqual(ids(read([v2,v3,v1])),['A3']);
assert.deepEqual(ids(read([v3,v2,v1])),['A3']);
assert.deepEqual(ids(read([],saved,true)),[]);
assert.deepEqual(ids(read([v2],read([v3]),false)),['A3']);
assert.deepEqual(ids(read([a],partial,false)),['B']);
assert.deepEqual(ids(read([b],pair,false)),['A','B']);
// A 04:30 end is outside the 05:08 margin. At 04:40 it needs a fresh check
// before we can safely omit it. Keep the original schedule and respect zone scope.
const early={zones:['PZZ740'],onset:now-100*60000,ends:now-10*60000};
const scope={zones:new Set(['PZZ740']),direct:new Set(['PZZ740']),legs:[],unknown:false};
const plan={now,trip:true,ranges:[[now+28*60000,now+360*60000]]};
assert.equal(api.relevance(early,scope,plan),'');
assert.equal(api.relevance(early,scope,plan,true),'time uncertain');
assert.equal(early.ends,now-10*60000);
assert.equal(api.relevance({...early,zones:['PZZ655']},scope,plan,true),'');
assert.equal(api.relevance({...early,ends:now+120*60000},scope,plan),'match');
console.log('PASS warning times, partial updates, cancellation, sender, zone, late revisions, cache and complete snapshot');

// A response received after expiry may still describe the pre-expiry snapshot.
const atBoundary={...a,onset:stamp(-20),ends:stamp(0)};
const delayed=api.reconcile([{properties:atBoundary}],[],now+3000,()=>true,{complete:true,started:now-1000});
assert.deepEqual(ids(delayed),['A']);
assert.deepEqual(ids(api.reconcile([],delayed.list,now+4000,()=>true,{complete:true,started:now+3500})),[]);
const second=api.reconcile([{properties:atBoundary}],[],now+4000,()=>true,{complete:true,started:now+3500});
assert.deepEqual(ids(second),[]);

// Both a completed plan and an outstanding calculation must expire when
// the selected date moves. A repaint on the same day leaves them alone.
function section(first,next) {
  const i=source.indexOf(first),j=source.indexOf(next,i+first.length);
  assert(i>=0 && j>i);
  return source.slice(i,j);
}
const ui=vm.runInNewContext([
  "let today='2026-12-21',planDay=today,planDaysSig='',planRevision=2,lastPlan={};",
  "const box={},$=()=>box,laDay=()=>today,dayAdd=(d,n)=>'2026-12-'+(Number(d.slice(-2))+n),planFcEnd=()=>0,dayWk=()=>'',lab=()=>'',showPlanStatus=()=>{};",
  section('function invalidateTripPlan(', 'async function makePlan('),
  section('function planDaysUI()', 'function pickPlanDay('),
  "({paint:planDaysUI,midnight:()=>{today='2026-12-22'},read:()=>[planDay,planRevision,!!lastPlan]})"
].join('\n'));
ui.paint();
assert.deepEqual(Array.from(ui.read()),['2026-12-21',2,true]);
ui.midnight();
ui.paint();
assert.deepEqual(Array.from(ui.read()),['2026-12-23',3,false]);
ui.paint();
assert.deepEqual(Array.from(ui.read()),['2026-12-23',3,false]);
console.log('PASS delayed expiry and Pacific date rollover');

// Being absent from a request started just before the end does not establish
// what happened afterwards. A matching cancellation can still clear the row.
const priorBoundary=api.reconcile([{properties:atBoundary}],[],now-2000,()=>true,{complete:true});
const spanEnd=features=>api.reconcile(features,priorBoundary.list,now+3000,()=>true,{complete:true,started:now-1000});
assert.deepEqual(ids(spanEnd([])),['A']);
assert(spanEnd([]).list[0].cached);
assert.deepEqual(ids(spanEnd([{properties:atBoundary}])),['A']);
assert.deepEqual(ids(spanEnd([{properties:c}])),[]);
assert.deepEqual(ids(api.reconcile([],spanEnd([]).list,now+4000,()=>true,{complete:true,started:now+3500})),[]);
console.log('PASS stored warning at end boundary and explicit cancellation');

// A full list, asked for again and again (Dec 23). One phone's memory carries over between checks.
const phone=()=>{let mem={list:[],history:[]};return (list,options={})=>(mem=api.reconcile(list.map(properties=>({properties})),mem.list,now,
  z=>['PZZ740','PZZ745'].includes(z),{complete:true,history:mem.history,...options}));};
const clean=r=>!r.damaged&&!r.partial;
const both=['PZZ740','PZZ745'], wide=make('W',-70,null,'Alert',both), zonesOf=r=>Array.from(r.list,x=>x.id+':'+x.zones.join('+')).sort();
// a cancellation, or an update, for only one of its two waters: the message stays in the list for hours, and every check is still a good one
for(const kind of ['Cancel','Update']) {
  const check=phone(), one=make('W1',-50,wide,kind,['PZZ740']), left=kind==='Update'?['W1:PZZ740']:[];
  assert(clean(check([wide])));
  const first=check([one]); assert(clean(first),kind+' for one zone'); assert.deepEqual(zonesOf(first),['W:PZZ745',...left].sort()); assert(first.list.find(x=>x.id==='W').cached);
  for(let i=0;i<3;i++){const again=check([one]);assert(clean(again),kind+' for one zone, asked again');assert.deepEqual(zonesOf(again),left);}
}
// an update names the earlier messages for both waters while the other one still stands
{ const w1=make('S1',-60,null,'Alert',['PZZ740']), w2=make('S2',-60,null,'Alert',['PZZ745']), up=make('S3',-40,w1,'Update',['PZZ740']);
  up.references.push({identifier:w2.id,sent:w2.sent,sender:w2.sender}); const check=phone();
  for(let i=0;i<3;i++){const r=check([up,w2]);assert(clean(r),'an update that also names the other waters');assert.deepEqual(zonesOf(r),['S2:PZZ745','S3:PZZ740']);} }
// the earlier message still in the list beside its one-zone update: the newer one counts in its waters, the earlier in the rest
{ const up=make('W2',-40,wide,'Update',['PZZ740']), check=phone();
  for(let i=0;i<3;i++){const r=check([wide,up]);assert(clean(r),'both messages listed');assert.deepEqual(zonesOf(r),['W2:PZZ740','W:PZZ745']);}
  const back=check([wide]); assert(back.partial,'then an older list without the update'); assert(zonesOf(back).includes('W2:PZZ740')); }
// a wrong issue time or sender is still damage
assert(read([{...c,references:[{...c.references[0],sent:stamp(-71)}]}],pair,true).damaged);
// an older copy of the list, made before a warning this phone already has: a part of the picture, so that warning stands
{ const check=phone(), sca=make('B2',-50,b,'Update'), gale=make('G',-10,null,'Alert',['PZZ745']);
  assert(clean(check([sca,gale],{updated:stamp(-5)})));
  for(const list of [[sca],[]]) { const r=check(list,{updated:stamp(-30)}); assert(r.partial,'an older copy'); assert(r.list.find(x=>x.id==='G')?.cached); }
  const ended=check([sca],{updated:stamp(-1)}); assert(clean(ended)); assert.deepEqual(ids(ended),['B2']);
  assert(clean(check([sca,gale],{updated:stamp(-30)})),'a list that has it is not an older copy'); }
console.log('PASS repeated full lists, one-zone updates and an older copy of the list');
