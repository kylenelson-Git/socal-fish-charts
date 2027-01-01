const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js','utf8').replaceAll('\r','');
function get(name) {
  const i = src.indexOf('function '+name+'(');
  assert.ok(i >= 0, name);
  return eval('('+src.slice(i,src.indexOf('\n}',i)+2)+')');
}
const SWORD = {reef:'Artificial reef',wreck:'Wreck','wreck!':'Dangerous wreck'};
const L = {latLng:(lat,lng)=>({lat,lng})};
const reef = ['reef',33,-118,'Topanga Reef',27,'fish haven',{source:'state'}];
const wreck = ['wreck!',33,-118,'Loop',58,'dangerous wreck',{source:'survey'}];
const pile = ['obstruction',33,-118,'Santa Monica Bay Reef',null,'reef pile',{source:'study'}];
const harbor = ['wreck',33,-118,'',52,'wreck',{harbor:true}];
test('tap source, depth, and reserve',()=>{
  const tap = get('structureText');
  assert.equal(tap(reef), "Topanga Reef: artificial reef, charted at 27 ft. Position from NOAA's chart, name from California's reef list.");
  assert.equal(tap(wreck), "Loop: dangerous wreck, charted at 58 ft. Position from NOAA's chart, name from NOAA's survey report.");
  assert.equal(tap(pile),'Santa Monica Bay Reef: rock pile. Position from a 2026 reef study.');
  for(const [name,source,words] of [['Ruby E','usgs',"the USGS seafloor survey, name from California's reef list."],['Yukon','foundation',"NOAA's chart, name from the San Diego Oceans Foundation."],['Olympic','study',"NOAA's chart, name from a 2026 reef study."],['Star of Scotland','study',"NOAA's chart, name from a 2026 reef study."],['Georgia Straits','study',"NOAA's chart, name from a 2026 reef study."]]){
    assert.equal(tap(['wreck',33,-118,name,null,'wreck',{source}]),name+': wreck. Position from '+words);
  }
  assert.match(tap(harbor,{name:'Test reserve',rule:'no take'}),/From NOAA charts\. .*Test reserve.*no take/);
});
test('zoom gates, warning priority and single label',()=>{
  const label=get('structureLabel');
  const labels=r=>[10,11,12,13,14,15].map(z=>label(r,z,''));
  assert.deepEqual(labels(harbor),[null,null,null,'','Wreck','Wreck']);
  assert.deepEqual(labels(pile),[null,'','','','','Rock pile']);
  assert.deepEqual(labels(reef),['','','Topanga Reef','Topanga Reef','Topanga Reef','Topanga Reef']);
  assert.equal(label([...reef.slice(0,6),{secondary:true}],15,''),'');
  assert.equal(label(wreck,12,''),'Loop');
  assert.match(label(wreck,14,''),/Dangerous wreck/);
});
const STRUCT={items:[]}, depth=null, nmBetween=()=>9, inHarbor=(lat,lon)=>lon===-117;
test('four synthetic departure areas keep hazards, harbor-only wrecks and piles out of Plan',()=>{
  for(const lat of [33.74,33.76,32.76,32.68]){
    STRUCT.items=[wreck,harbor,pile,['wreck',lat,-117,'Port',50,'wreck'],['wreck',lat,-118,'Dry',50,'shows above water'],reef];
    const items=get('planCharted')([]);
    assert.equal(items.length,1);
    assert.match(items[0].n,/Topanga/);
  }
});
const structureUI = 'fixture';
const map = {getContainer:()=>({getBoundingClientRect:()=>({left:21,top:80})})};
const document = {querySelectorAll:()=>[
  {getBoundingClientRect:()=>({left:45,right:189,top:97,bottom:132,width:144,height:35})},
  {getBoundingClientRect:()=>({width:0,height:0})}
]};
test('chart controls reserve map-relative space with a gap, ignoring hidden controls',()=>{
  const boxes=get('structureControls')();
  assert.deepEqual(boxes,[{left:19,right:173,top:12,bottom:57}]);
});
test('night vision tints both the structure symbols and their names',()=>{
  const css=require('node:fs').readFileSync('web/app.css','utf8');
  assert.ok(/html\[data-sd="nv"\] \.stk, html\[data-sd="nv"\] \.reefWord\s*\{\s*filter: url\(#sdnv\)/.test(css));
  assert.ok(css.includes('.reefWord { color: #fff; background: #000; }'));
  assert.ok(src.includes("className: cls + ' reefWord'"));
});

test('Plan and bait keep eligible wrecks and exclude missing, shallow and hazardous ones', () => {
  const deep = ['wreck', 33, -118, 'Test hull', 85, 'wreck', {plan: [1, '']}];
  const row = (name, ft, meta) => ['wreck', 33, -118, name, ft, 'wreck', meta];
  STRUCT.items = [deep, row('No depth', null), row('Shallow', 29), row('Harbor', 55, {harbor:true}),
                  row('Display', 60, {displayOnly:true}), wreck, row('Boundary', 30), reef];
  assert.deepEqual(get('planCharted')([]).map(c => c.n), ['Test hull (wreck)', 'Boundary (wreck)', reef[3]]);
});

// Project one chart unit per pixel. Exercise the renderer even for hazards
// whose text is hidden at this zoom. The route tap must use the same point.
function drawFixture(items) {
  const points = [], tips = [], routes = [];
  const marker = pos => {
    points.push(pos);
    return {
      bindTooltip(text, opts) { tips.push([text, opts.direction]); },
      on(event, click) { click({}); }
    };
  };
  const tools = {
    BOT: null, STRUCT: {items}, S: {struct: true}, SWORD, BLET: {}, structCv: {},
    structL: {clearLayers() {}, addLayer() {}}, measuring: true,
    addRoutePt: p => routes.push(p), esc: text => text, structureControls: () => [],
    L: {marker, circleMarker: marker, divIcon() {}, DomEvent: {stopPropagation() {}}, latLng: p => p},
    document: {createElement: () => ({
      children: [], appendChild(c) { this.children.push(c); }, remove() {}, style: {},
      getBoundingClientRect() { return {width: 90, height: 20}; }
    })},
    map: {
      getZoom: () => 13, getBounds: () => ({contains: () => true, pad() { return this; }}),
      getSize: () => ({x: 390, y: 640, divideBy() { return {}; }}),
      getContainer: () => ({appendChild() {}}),
      latLngToContainerPoint: ([x, y]) => ({x, y, distanceTo: () => 0})
    }
  };
  const functions = ['structureLabel', 'structureWords', 'drawStruct'].map(name => get(name).toString());
  Function(...Object.keys(tools), functions.join('\n') + '\ndrawStruct();')(...Object.values(tools));
  return {points, routes, tips};
}

test('an unnamed hazard with no label still reserves its map position', () => {
  for (const type of ['rock', 'obstruction', 'wreck!']) {
    const row = [type, 205, 200, '', null, type, {harbor: true}];
    const {tips} = drawFixture([['reef', 145, 200, 'Test reef', null, 'fish haven'], row]);
    assert.deepEqual(tips, [['Test reef', 'left']], type);
  }
});

test('reef tap, symbol and route stay on the chart point even with older display metadata', () => {
  const {points, routes} = drawFixture([['reef', 140, 200, 'Test reef', 33, 'fish haven', {symbol: [155, 204]}]]);
  assert.deepEqual(points, [[140, 200]]);
  assert.deepEqual(routes, points);
});

test('bottom words yield to a wreck name or symbol and return when the layer moves away', () => {
  const word = (left, top, width) => ({
    style: {},
    getBoundingClientRect: () => ({left, top, right:left+width, bottom:top+18, width, height:18})
  });
  const mud = word(94, 136, 33), sand = word(245, 141, 52), clear = word(97, 179, 90);
  const samples = [mud, sand, clear];
  let marks = [word(121, 125, 118), word(258, 125, 24)];
  const root = {querySelectorAll: selector => selector.includes('.reefWord') ? marks : samples};
  const sync = get('clearBottomOverlap');
  sync(root);
  assert.deepEqual(samples.map(w => w.style.visibility), ['hidden','hidden','']);
  marks[0].style.opacity = '0';  // a fading tooltip can still have its old bounds
  marks.pop();
  sync(root);
  assert.deepEqual(samples.map(w => w.style.visibility), ['','','']);
});
