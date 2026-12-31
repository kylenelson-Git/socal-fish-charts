const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js','utf8');
const block = (a,b) => src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
let BAIT;
const baitFor = () => BAIT;
const baitTxt = b => b.bait.join(', ');
const baitWhen = () => '9 AM';
const {baitFallback,planBaitLine} = eval('(()=>{'+block('const LURE =','function planBackups(')+
  block('const MACK_FOR =','// A late boat')+';return {baitFallback,planBaitLine}})()');
test('mackerel before species-specific alternatives without inventing a report',()=>{
  const suggestion = baitFallback('Yellowtail',null);
  assert.match(suggestion,/mackerel first.*sabiki.*Squid.*surface iron or yo-yo iron/);
  assert.match(baitFallback('Whitefish',null),/sabiki.*cut squid/);
  assert.match(baitFallback('Yellowtail',{k:'mackerel'}),/at the mackerel stop under Tides/);
});
test('a replaced squid report cannot supply the next bait stop',()=>{
  const plan = () => planBaitLine({},null,null,'Yellowtail',0,new Date('2026-12-10T19:00Z'));
  BAIT = {name:'Example',asofIso:'2026-12-10T17:00Z',bait:['Live squid','Sardines']};
  const squid = plan();
  assert.equal(squid.otherBait,'Sardines');
  assert.match(baitFallback('Yellowtail',squid),/squid report.*sabiki.*surface iron/);
  BAIT = {...BAIT,bait:['Anchovy']};
  assert.equal(plan(),null);
  BAIT = null;
  assert.equal(plan(),null);
});
