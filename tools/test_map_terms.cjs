const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js','utf8');
const CHECK = 'Example rule';
// Both builds keep the property names, but a minified tip has no line of its own.
const tip = (key, next) => {
  const from = src.search(new RegExp('\\b'+key+':\\s*\\(\\)\\s*=>'));
  const until = src.indexOf(next+':',from);
  assert.ok(from > 0 && until > from, key);
  return eval('({'+src.slice(from,until)+'})')[key]();
};
test('fishing terms preserve the species rule and distance',()=>{
  assert.match(tip('yellowfin','albacore'),/68–76°F.*kelp paddies\.\nStay at least 50 yards from dolphins\..*Don’t cross through the group\.\nCDFW: 10 yellowfin.*Example rule/);
  assert.match(tip('albacore','marlin'),/“Clean” means less plankton here\. It tells you nothing about pollution\.\nCDFW:/);
});
test('water explanation follows the selected cell',()=>{
  let value = 0;
  const rdSure=false, southColor=false, chlAge=null, colorField=()=>null, paintedAt=()=>[value,false];
  const read=eval('('+src.slice(src.indexOf('function rdColorOf('),src.indexOf('function rdNums('))+')');
  assert.match(read({}),/dirty green.*1\.00/);
  assert.match(read({}),/“Dirty” means more plankton here\. It tells you nothing about pollution/);
  for(value of [-1,-0.4,null]) assert.doesNotMatch(read({}),/pollution/);
});
test('directions disappear for a compass bearing or missing report',()=>{
  const word=eval('('+src.slice(src.indexOf('function currentMeaning('),src.indexOf('function renderCurrent('))+')');
  assert.match(word({way:'up'}),/Point Conception/);
  assert.match(word({way:'down'}),/Mexico/);
  for(const d of [null,{}, {way:'cross'}, {way:'slack'}]) assert.equal(word(d),'');
});
