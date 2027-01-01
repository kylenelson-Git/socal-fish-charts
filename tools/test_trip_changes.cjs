// node --test tools/test_trip_changes.cjs — invented forecast intervals, Pacific time.
const {test} = require('node:test');
const assert = require('node:assert/strict');
const source = require('node:fs').readFileSync('web/app.js','utf8');
const piece = (a,b) => source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const TZ = 'America/Los_Angeles';
const clock = options => new Intl.DateTimeFormat('en-US',{timeZone:TZ,...options});
const fmtClock = clock({hour:'numeric',minute:'2-digit'});
const fmtStamp = clock({month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const fmtWkd = clock({weekday:'short'});
const laParts = d => ({hour:clock({hour:'numeric',hourCycle:'h23'}).format(d)});
const laDay = d => clock({day:'numeric'}).format(d);
const span = (a,b) => a+'–'+b;
const Safety = {segments:s => s || []};
const {tripChange,changeText} = eval('(()=>{'+piece('const SEA_RISE_FT','function spotWx(')+';return {tripChange,changeText}})()');
const hour = 3600000, departure = Date.parse('2025-05-10T09:00:00-07:00');
const travel = {trip:true,departure,back:departure+8*hour};
const series = a => a.map((k,i) => [departure+i*hour,hour,k*1.852]);
const f = {wind:series([8,8,8,8,8,12,15,15]),gust:series(Array(8).fill(10))};
const made = departure-3*hour;
const change = (data=f,small=false,map=false,at=made) => tripChange(data,travel,false,small,map,at);
test('first sustained crossing, original issue and age',()=>{
  const c = change();
  assert.equal(c.at,departure+5*hour);
  const plan = {fresh:{change:c},summary:''};
  assert.match(changeText(plan,false,departure),/Wind picks up around 2 PM PT off the harbor\. The forecast used for this plan is 3 hours old\./);
  assert.match(changeText(plan,true,departure),/Forecast issued .*6:00 AM PT/);
  assert.match(changeText(plan,false,departure+hour),/4 hours old/);
  plan.fresh.news = {};
  assert.equal(changeText(plan,false,departure),'');
});
test('no inference across gaps, unverified issue or assumed final frame',()=>{
  assert.equal(change({...f,wind:f.wind.filter((_,i)=>i!==2)}),null);
  assert.equal(change(f,false,false,0),null);
  assert.equal(change({...f,frameEnd:travel.back-hour},false,true),null);
  assert.ok(change({...f,frameEnd:travel.back},false,true).map);
});
test('gust, early high wind, small boat and rough weather stay separate',()=>{
  for (const [wind,gust] of [[[8,8,8,8,8,12,14,14],10],[[8,8,8,8,8,12,15,15],18],
    [[12,8,8,8,8,12,15,15],10],[[8,8,8,8,8,12,20,20],10]]) {
    assert.equal(change({wind:series(wind),gust:series(Array(8).fill(gust))}),null);
  }
  assert.equal(change(f,true),null);
});
test('a sustained rise counts once, inside trip, without offshore waves in bay',()=>{
  const waves = {...f,wave:[[departure,hour*2,2/3.28084],[departure+hour*2,hour*2,3/3.28084]]};
  assert.equal(change(waves).at,departure+hour*2);
  assert.equal(tripChange(waves,travel,true,false,false,made).at,departure+hour*5);
  assert.equal(tripChange(waves,{...travel,trip:false},false,false,false,made),null);
  const flat={wind:series(Array(8).fill(8))};
  const high=[departure+2*hour,hour,3/3.28084];
  assert.equal(change({...flat,wave:[waves.wave[0],high,high]}),null);
});
