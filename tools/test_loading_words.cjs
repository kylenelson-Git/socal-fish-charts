// Run from the repository root with node --test tools/test_loading_words.cjs
const {test} = require('node:test');
const assert = require('node:assert/strict');
const read = file => require('node:fs').readFileSync('web/' + file + '.js','utf8').replaceAll('\r','');
const app = read('app').replace(/\\u2026/gi,'…'), home = read('home'), pages = read('pages');
function get(src,name,ctx = {}) {
  const i = src.indexOf('function '+name+'(');
  assert.ok(i >= 0, name);
  // Try complete declarations only. A minified file has no line breaks.
  for (let end=src.indexOf('}',i); end>=0 && end-i<4096; end=src.indexOf('}',end+1)) {
    try {
      return Function(...Object.keys(ctx), 'return ('+src.slice(i,end+1)+')')(...Object.values(ctx));
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
  }
  assert.fail('Could not read '+name);
}
test('a plan needs an explicit home or trip choice, including index zero', () => {
  const port = {n:'Demo'}, other = {n:'Test'};
  const chosen = get(app,'departureChosen',{SP:{ports:[port, other]},S:{port:0},portSet:()=>false,pickedDeparture:other});
  assert.equal(chosen(port),false);
  assert.equal(chosen(other),true);
  assert.equal(chosen(null),false);
  assert.equal(get(app,'departureChosen',{SP:{ports:[port]},S:{port:0},portSet:()=>true,pickedDeparture:null})(port),true);
  assert.match(app,/Choose a departure harbor before printing\./);
  assert.match(app,/Choose your departure harbor\./);
  assert.match(app,/Harbor saved\. Loading your trip options…/);
});
test('chart promise settles after a failed daily report', () => {
  const message = (CH,chartFile) => get(app,'chartFailureText',{CH,chartFile})();
  assert.equal(message(null,{}),'Today’s readings didn’t load. Still loading the chart.');
  assert.doesNotMatch(message(null,null),/still loading|still works/i);
  assert.doesNotMatch(message({},{}),/still loading/i);
  assert.doesNotMatch(home,/Couldn’t load today’s data\. The map still works/);
});
test('reports resolve separately even if two requests fail', () => {
  const A = {tideLoading:true,baitLoading:true,countsLoading:true};
  const waiting = get(pages,'reportWait',{A});
  assert.equal(waiting('tides'),'Checking tides, bait and fish counts…');
  A.baitLoading = false;
  assert.equal(waiting('bait'),'');
  assert.equal(waiting('tides'),'Checking tides…');
  A.tideLoading = false;
  assert.equal(waiting('counts'),'Checking fish counts…');
  A.countsLoading = false;
  assert.equal(waiting('counts'),'');
  assert.match(home,/Checking the next tide…/);
});
test('stop, retry and fix update the search status without a toast timer', () => {
  const box = {};
  const note = get(app,'locateNote',{$:()=>box});
  note('start'); assert.equal(box.textContent,'Finding your position… Tap again to stop.');
  note(); assert.equal(box.hidden,true);
  note('retry'); assert.equal(box.textContent,'Still looking for your position. No need to tap again.');
  note(); assert.equal(box.textContent,'');
});
test('pending words and source labels', () => {
  assert.match(app,/Checking fishing areas, weather and tides…/);
  assert.match(home,/Loading harbors… Stay on Home to choose yours\./);
  assert.match(home,/Satellite blend/);
  assert.doesNotMatch(home,/The harbors are still loading\. Try again/);
});
