// Run from the repository root with node tools/check_alert_updates.cjs.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.resolve(__dirname, '../web/app.js'), 'utf8');
const start = source.indexOf('const Safety = (() => {');
const end = source.indexOf('\n})();', start);
assert(start > 0 && end > start);
const api = vm.runInNewContext(source.slice(start, end + 6) + '\nSafety;');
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
