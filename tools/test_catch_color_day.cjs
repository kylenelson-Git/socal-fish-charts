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

const MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ');
const laDay = d=>new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Los_Angeles'}).format(d);
const fmtMonDay = new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',timeZone:'America/Los_Angeles'});
const G = {lat0:0,lon0:0,res:1,nx:2,ny:2}, D = {built:'2027-01-02T06:00Z',chl:{days:['Dec 31','Jan 1']}};
const colorFrame = {age:[1,1,1,1]}, todayTemp = ()=>null, ROW_KEY = {}, filledText = ()=>'';
const validReportDay = extract('validReportDay'), sampler = extract('sampler');
const chlNow = sampler([0,0,0,-9999],1000), chlAge = [0,1,0,1];
const chartReads = extract('chartReads'), condRows = extract('condRows'), sanitizeCond = extract('sanitizeCond');
const sstChart = extract('sstChart');
const catchColorDay = src.includes('function catchColorDay(') ? extract('catchColorDay') : null;
const get = (lng,lat=0)=>chartReads({lat,lng}).chl;
const show = (chl,at='2027-01-02T06:30Z')=>condRows({chl,live:true},Date.parse(at))[0][1];
test('catch color follows the contributing pixels, not an open map or the capture day',()=>{
  assert.deepEqual(get(0),{mg:1,day:'2026-12-31'});
  assert.deepEqual(get(1),{mg:1,day:'2027-01-01'});
  assert.deepEqual(get(.5),{mg:1});
  assert.deepEqual(get(0,.5),{mg:1,day:'2026-12-31'});
  assert.equal(get(1,1),undefined);
  assert.deepEqual(get(.5,1),{mg:1,day:'2026-12-31'});
  const saved = sanitizeCond(JSON.parse(JSON.stringify({chl:get(0)})));
  assert.equal(show(saved.chl),'1.00 mg/m³, chart of Dec 31, 2026');
  assert.equal(show(get(1)),'1.00 mg/m³');
  assert.equal(show({mg:2.1}),'2.10 mg/m³');
  assert.equal(show({mg:2.1,day:'2026-02-30'}),'2.10 mg/m³');
  D.chl.days[0]='Feb 30';
  assert.deepEqual(get(0),{mg:1});
  D.chl.days[0]='2026-12-30';
  assert.equal(get(0).day,'2026-12-30');
  chlAge[0]=-1;
  assert.deepEqual(get(0),{mg:1});
});
