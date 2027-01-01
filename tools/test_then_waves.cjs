const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js','utf8');

// Both the original and whitespace-minified builds keep declaration names.
function extract(name) {
  const i = src.indexOf('function '+name+'(');
  assert.ok(i >= 0, name);
  const start = src.slice(i-6,i) === 'async ' ? i-6 : i;
  for (let end=src.indexOf('}',i); end>=0 && end-i<16000; end=src.indexOf('}',end+1)) {
    const code = '('+src.slice(start,end+1)+')';
    try { return eval(code); }
    catch (err) { if (!(err instanceof SyntaxError)) throw err; }
  }
  assert.fail(name);
}

const L = {latLng:(lat,lng)=>({lat,lng})}, nmBetween = (_,p)=>p.lng;
const NOW = {stations:[]}, OBS_T = {waveFt:'waveT'}, OBS_AHEAD_MS = 600000;
const hasPos = ()=>true, curThere = ()=>false, tideAt = ()=>null, moon = ()=>({lit:0}), todayTemp = ()=>null;
const validReportDay = extract('validReportDay'), obsMillis = extract('obsMillis');
const obsAhead = t=>obsMillis(t)-Date.now()>OBS_AHEAD_MS;
const obsAgeH = t=>(Date.now()-obsMillis(t))/3600000;
const nearestObs = extract('nearestObs'), compare = extract('thenVsNow');
test('Then vs now respects wave time independently of wind and catch age',async t=>{
  t.mock.timers.enable({apis:['Date'],now:Date.parse('2026-12-31T12:00Z')});
  const at = hours=>new Date(Date.now()-hours*3600000).toISOString();
  const buoy = (age,lon=1,waveFt=4)=>({lat:0,lon,waveFt,waveT:age==null?null:at(age),windT:at(0)});
  async function waves(...stations) {
    NOW.stations = stations;
    const rows = await compare({lat:0,lon:0,cond:{waves:{ft:4}}});
    return rows.find(row=>row[0]==='Waves');
  }
  const blank = ['Waves','4.0 ft','—',null];
  assert.deepEqual(await waves(buoy(30)),blank);
  assert.deepEqual(await waves(buoy(12)),['Waves','4.0 ft','4.0 ft',true]);
  assert.deepEqual(await waves(buoy(12.01)),blank);
  assert.deepEqual(await waves(buoy(null)),blank);
  assert.deepEqual(await waves(buoy(-1)),blank);
  assert.deepEqual(await waves(buoy(30),buoy(1,12,0)),['Waves','4.0 ft','0.0 ft',false]);
  assert.deepEqual(await waves(buoy(1,36)),blank);
});
