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
  "let planForm='folded',planDropped=false; const document={},drawn=()=>true,planFormFocus=()=>{},box={contains:()=>false},$=()=>box,laDay=()=>today,dayAdd=(d,n)=>'2026-12-'+(Number(d.slice(-2))+n),planFcEnd=()=>0,dayWk=()=>'',lab=()=>'',showPlanStatus=()=>{};",
  section('function invalidateTripPlan(', 'async function makePlan('),
  section('function planDaysUI()', 'function pickPlanDay('),
  "({paint:planDaysUI,midnight:()=>{today='2026-12-22'},read:()=>[planDay,planRevision,!!lastPlan],form:()=>[planForm,planDropped]})"
].join('\n'));
ui.paint();
assert.deepEqual(Array.from(ui.read()),['2026-12-21',2,true]);
assert.deepEqual(Array.from(ui.form()),['folded',false]);
ui.midnight();
ui.paint();
assert.deepEqual(Array.from(ui.read()),['2026-12-23',3,false]);
assert.deepEqual(Array.from(ui.form()),['setup',true]);   // the setup form is back, led by why the plan went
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
