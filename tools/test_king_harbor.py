"""Exercise the app's tide choices with invented catches and tables, offline.

Run with python3 tools/test_king_harbor.py. Requires Node. No browser or server.
"""
from pathlib import Path
import subprocess

WEB = Path(__file__).resolve().parents[1] / "web"
TESTS = r"""
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync(name + '.js', 'utf8');
const app = read('app'), home = read('home'), pages = read('pages'), log = read('logpage');

// Take complete JavaScript expressions, including function bodies. Let the JS
// parser find their ends so this works on the deploy's minified files too.
function expression(src, start, stops) {
  stops.lastIndex = start;
  for (let end; (end = stops.exec(src)) && end.index-start<50000; ) {
    const value = src.slice(start, end.index + (end[0] === '}' ? 1 : 0));
    try { return new vm.Script('(' + value + ')'); } catch { /* incomplete */ }
  }
  throw Error('Incomplete expression at ' + src.slice(start, start + 50));
}
const scripts = new Map();
function install(ctx, src, names) {
  if (!scripts.has(src)) scripts.set(src, new Map());
  const cache = scripts.get(src);
  for (const name of names.split(' ')) {
    if (cache.has(name)) { ctx[name] = cache.get(name).runInContext(ctx); continue; }
    const fn = new RegExp('\\b(?:async\\s+)?function\\s+' + name + '\\s*\\(').exec(src);
    const decl = fn || new RegExp('\\b' + name + '\\s*=(?![=>])').exec(src);
    assert.ok(decl, 'Missing ' + name);
    cache.set(name, expression(src, fn ? fn.index : decl.index + decl[0].length, fn ? /}/g : /[,;]/g));
    ctx[name] = cache.get(name).runInContext(ctx);
  }
}

const king = ['9410738', 'King Harbor', 33.8467, -118.398];
const la = ['9410660', 'Los Angeles Outer Harbor'];
const redondo = { n:'Redondo Beach', lat:33.8448, lon:-118.3957, tide:king };
const sanPedro = { n:'San Pedro', lat:33.715, lon:-118.255, tide:la };
const when = Date.parse('2026-06-12T19:00:00Z'), hour = 3600000;
const kingEvents = [[when-3*hour, -0.4, 0], [when+3*hour, 6.6, 1]];
const laEvents = [[when-3*hour, 5.1, 1], [when+3*hour, 1.1, 0]];
const cache = id => 'sfc.tg.' + id + '.20260611';
const entry = (id, p, tide) => ({id, lat:p.lat, lon:p.lon, t:new Date(when).toISOString(),
  cond:{moon:{}, sun:{}, ...(tide ? {tide} : {})}});

function fixture(saved = [], entries = []) {
  const data = new Map(saved.map(s => [cache(s[0]), s === king ? kingEvents : laEvents]));
  const requests = [];
  const ctx = vm.createContext({
    SP:{ports:[sanPedro,redondo]}, S:{port:0}, CFG:{tides:{},tideApi:'https://example.invalid/'},
    navigator:{onLine:false}, localStorage:{length:data.size,key:i=>[...data.keys()][i]},
    store:{get:(k,d)=>data.get('sfc.'+k) ?? d, set:(k,v)=>data.set('sfc.'+k,v)}, logFailed:false, fillBusy:false,
    DB:{all:async()=>entries, mend:async(id,edit)=>edit(entries.find(e=>e.id===id))},
    loadCatches:async()=>{}, URL, requests, NET:{}, tideBusy:{}, tideMem:{},
    fetch:async url=>{requests.push(new URL(url).searchParams.get('station')); throw Error('offline');},
    map:{distance:([a,b],[c,d])=>1852*60*Math.hypot(a-c,(b-d)*0.83)},
    $:s=>({value:s==='#planPort'?'1':''}), Date:class extends Date {
      constructor(...args){ super(...(args.length ? args : [when])); }
      static now(){ return when; }
    }
  });
  install(ctx, app, 'TZ partsFmt laParts laDay okNum esc nmBetween TIDE_ST tideStation nearestTide');
  if (/\bfunction\s+tideStations\s*\(/.test(app)) install(ctx,app,'tideStations');
  install(ctx, app, 'tideFrom tideSaved tideLoad tideEvents netCount tideFillOld logFill departurePort');
  return ctx;
}

async function planned(c) {
  assert.equal(c.tideStation()[0], la[0]);
  Object.assign(c, { D:{}, planRevision:1, planDay:'2026-06-12', planEvidence:()=>({today:c.planDay}),
    save(){}, showPlanStatus(){}, ZONES:{}, ROCK:{}, GROUNDS:{}, MPAS:{}, planDaysUI(){},
    sunTimes:()=>({rise:when-5*hour, set:when+5*hour}), planForecast:async()=>({}),
    W:{built:new Date(when).toISOString()}, dayNoon:()=>new Date(when), planCurT:0, lastPlan:null });
  install(c,app,'makePlan');
  const events = c.tideEvents;
  let picked;
  c.tideEvents = async (id,t) => { c.planRevision++; picked = [id, await events(id,t)]; return picked[1]; };
  await c.makePlan(1);
  return picked;
}

test('Plan follows the selected Redondo departure even when Home is San Pedro', async () => {
  const c = fixture([la,king]);
  assert.deepEqual(await planned(c), [king[0],kingEvents]);
  assert.deepEqual(c.requests, []);
});

test('A mapped departure takes precedence over a closer station', async () => {
  const c = fixture([king,la]);
  c.SP.ports[1] = {...sanPedro, n:'Example Harbor', tide:king};
  assert.deepEqual(await planned(c), [king[0],kingEvents]);
});

test('An offline Plan never borrows Los Angeles when King Harbor is missing', async () => {
  const c = fixture([la]);
  assert.equal(await planned(c), undefined);
  assert.deepEqual(c.requests,[king[0]]);
});

for (const [title,saved] of [['Los Angeles only',[la]], ['King Harbor only',[king]], ['both',[la,king]]]) {
  test('Offline Log, ' + title, async () => {
    const old = {station:'Los Angeles Outer Harbor',id:la[0],ft:5.5,rising:false};
    const entries = [entry(1,redondo),entry(2,redondo,{...old}),entry(3,sanPedro)];
    const c = fixture(saved,entries);
    await c.logFill();
    assert.deepEqual(c.requests, []);
    assert.deepEqual(entries[1].cond.tide, old);
    assert.equal(entries[2].cond.tide?.id, saved.includes(la) ? la[0] : undefined);
    const tide = entries[0].cond.tide;
    if (!saved.includes(king)) return assert.equal(tide, undefined);
    assert.equal(tide?.id,king[0]);
    assert.equal(tide.station,king[1]);
    assert.equal(tide.next.t,kingEvents[1][0]);
    assert.equal(tide.next.ft,6.6);
    assert.equal(tide.ft,3.1);
    assert.equal(entries[0].cond.filled.tide,true);
  });
}

test('Saving tables ahead includes the mapped station once, even if two harbors share it', () => {
  const c=fixture();
  c.SP.ports.push({...redondo,n:'Example Harbor'});
  c.navigator.onLine=true;
  const ids=[];
  Object.assign(c,{tidePaused:()=>false,setTimeout:fn=>fn(),tideEvents:async id=>ids.push(id)});
  install(c,app,'tidePrefetch');
  c.tidePrefetch();
  assert.equal(ids.filter(id=>id===king[0]).length,1);
  assert.equal(ids.filter(id=>id===la[0]).length,1);
});

test('Today names the station in the cell and the spoken summary', () => {
  const c = fixture();
  c.S.port=1;
  Object.assign(c,{A:{tideSaved:true,tideData:[{t:'2026-06-12 14:00',h:true,v:6.6}],
    tideStation:c.tideStation}, port:()=>redondo, harborPoint:()=>({}), why:()=>'', fcWind:()=>null});
  install(c,home,'upcomingTide lineCells');
  const result = c.lineCells(true);
  assert.match(Object.values(result.cells.find(x=>x.label==='Tide')).join(' '),/King Harbor/);
  assert.match(result.sentence,/King Harbor/);
});

test('Collapsed Tides names the station', () => {
  const c = fixture();
  c.S.port=1;
  let html;
  Object.assign(c,{A:{tideStation:c.tideStation}, H:{}, state:()=> 'ok', setCard:(_,s)=>{html=s;}});
  c.A.tideData=[{t:'2026-06-12 14:00',h:true,v:6.6}];
  install(c,home,'upcomingTide nextTide');
  c.H.nextTide=c.nextTide;
  install(c,pages,'line drawTides');
  c.drawTides();
  assert.match(html,/King Harbor/);
});

test('Log summary names each saved station once, even after a harbor change', () => {
  const c=fixture();
  install(c,log,'SLACK_MIN stage STAGE_WORD tripCond');
  const row=s=>entry(1,redondo,{station:s[1],rising:true});
  const text=c.tripCond([row(king),row(la),row(king)]);
  assert.equal(text.split('King Harbor').length,2);
  assert.match(text,/Los Angeles Outer Harbor/);
  assert.doesNotMatch(c.tripCond([row([])]),/undefined|King Harbor/);
});

test('Plan shows distance only beyond five nautical miles', () => {
  const c=fixture();
  c.tm=()=> '3 PM';
  const label=expression(app,app.lastIndexOf('`Tides at ${'),/\)/g);
  for (const miles of [1,5,5.01]) {
    c.P={st:{name:la[1],d:miles*1852},tides:{day:laEvents}};
    const text=label.runInContext(c);
    assert.match(text,/Los Angeles Outer Harbor/);
    if (miles>5) assert.match(text,/5\.01 nm away/);
    else assert.doesNotMatch(text,/nm away/);
  }
});
"""
if __name__ == "__main__":
    subprocess.run(["node", "--input-type=commonjs", "-"], cwd=WEB, input=TESTS, text=True, check=True)
