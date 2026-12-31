const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js','utf8');
// The shipped build removes whitespace and comments and may group declarations.
const block = (name, end) => {
  const from = src.search(new RegExp('\\b'+name+'\\s*='));
  const until = src.indexOf('function '+end+'(', from);
  assert.ok(from > 0 && until > from, name);
  return 'const '+src.slice(from,until);
};
let BAIT;
const baitFor = () => BAIT;
const baitTxt = b => b.bait.join(', ');
const baitWhen = () => '9 AM';
const {baitFallback,planBaitLine} = eval('(()=>{'+block('LURE','planBackups')+
  block('MACK_FOR','planClosedToday')+';return {baitFallback,planBaitLine}})()');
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
