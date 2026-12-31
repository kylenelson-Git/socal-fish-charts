const {test} = require('node:test');
const assert = require('node:assert/strict');
const src = require('node:fs').readFileSync('web/app.js','utf8').replaceAll('\r','');
// Read the actual expressions in both builds. The minifier joins declarations
// and removes comments and line breaks, but keeps the function names.
function expression(start, ends) {
  assert.ok(start >= 0);
  for (let i=start; i<src.length; i++) {
    if (!ends.includes(src[i])) continue;
    const text=src.slice(start,src[i]==='}' ? i+1 : i);
    try { return eval('('+text+')'); }
    catch (e) { if (!(e instanceof SyntaxError)) throw e; }
  }
  throw new Error('Missing expression at '+start);
}
const fn = name => expression(src.indexOf('function '+name+'('), '}');
const line = name => {
  const m=new RegExp('\\b'+name+'\\s*=\\s*(?=\\w+\\s*=>)').exec(src);
  assert.ok(m, name);
  return expression(m.index+m[0].length, ',;');
};
const laDay = d=>new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Los_Angeles'}).format(d);
const validReportDay = fn('validReportDay'), sunTimes = fn('sunTimes');
const lab = d=>'Dec '+Number(d.slice(-2)), nOf = (n,w)=>n+' '+w+(n===1?'':'s');
const half = line('half');
const daysOld = line('daysOld'), daysSince = line('daysSince');
test('chart only rounds at the quarter, missing stays missing',()=>{
  assert.deepEqual([64.2,64.25,64.7,64.75,null,NaN].map(line('chartDegrees')),['64','64.5','64.5','65','—','—']);
  assert.match(src, /o\.sst\s*=\s*\{\s*f:\s*\+t\.toFixed\(1\)/);
  assert.ok(src.replace(/\s/g,'').includes('t>=pt.sst[0]-.3&&t<=pt.sst[2]+.3'));
});
test('history age crosses Pacific midnight and does not use build time',t=>{
  const label=fn('chartDate');
  t.mock.timers.enable({apis:['Date'], now:Date.parse('2026-12-11T07:59:59Z')});
  assert.equal(label('2026-12-09'),'Dec 9 · 1 day old');
  t.mock.timers.tick(1000);
  assert.equal(label('2026-12-09',80),'Dec 9 · 80% clear · 2 days old');
  assert.equal(label(null),'Temperature date unknown');
  assert.equal(label('2026-12-09',0),'Dec 9 · 0% clear · 2 days old');
});
test('single pass uses solar window across the grid, never a mixed day or twilight',()=>{
  const light=fn('passLight'), p={day:'2026-12-09',f:{raw:{grid:{lat0:30,lon0:-121,nx:51,ny:61,res:.1}}}};
  const at=time=>light({...p,t:Date.parse(p.day+'T'+time+'Z')});
  assert.equal(at('21:00'),' · Day');
  assert.equal(at('10:00'),' · Night');
  assert.equal(at('14:45'),'');
  assert.equal(light({day:p.day}),'');
});
