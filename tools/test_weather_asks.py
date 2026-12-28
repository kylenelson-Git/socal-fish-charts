"""Weather on the phone, with a local chart, a controlled clock and synthetic HTTP responses.

    python3 tools/run_gate.py --only test_weather_asks.py
"""
import asyncio
import datetime as dt
import re
import sys
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
NOW = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)
HOUR = 3600000
failed = []
passed = 0
outside = []
blocked = []


def check(name, ok, detail=None):
    global passed
    if ok:
        passed += 1
        print("PASS", name, flush=True)
    else:
        failed.append(name)
        print("FAIL", name, str(detail)[:450], flush=True)


# Hold the answer, including its original contents, until the test releases it.
# The browser's routes below also block any request that doesn't use fetch.
PHONE = r"""
if (!localStorage.getItem('sfc.test')) {
  Object.assign(localStorage, {'sfc.test':'1','sfc.portSet':'1','sfc.ver':'"9.9.9"',
    'sfc.tipsSeen':'1','sfc.state':JSON.stringify({port:2,mode:'gray',cur:'off'})});
}
const net = window.net = {
  calls:[], site:[], held:[], hold:[], status:{}, retry:{}, grid:'A', wind:8, event:'Gale Warning',
  count(s) { return this.calls.filter(u => u.includes(s)).length; },
  counts() { const c={}; for (const u of this.calls) c[u]=(c[u]||0)+1; return c; },
  first(n) { this.held.splice(0, n).forEach(f => f()); },
  release() { this.hold=[]; this.held.splice(0).forEach(f => f()); }
};
const realFetch = window.fetch.bind(window);
window.fetch = async (input, opts) => {
  const u = new URL(input.url || input, location.href), path = u.pathname;
  const pier = u.origin === 'https://api.tidesandcurrents.noaa.gov';
  if (!pier && u.origin !== 'https://api.weather.gov') { net.site.push(path); return realFetch(input, opts); }
  const key = pier ? u.searchParams.get('product') : path.split('/')[1];
  if (key === "predictions") net.tables = (net.tables || 0)+1;
  else net.calls.push(u.href);
  const status = net.status[path] ?? net.status[key] ?? 200;
  const headers = {'Content-Type':'application/geo+json'};
  if (net.retry[key] != null) headers['Retry-After'] = net.retry[key];
  const iso = (h=0) => new Date(Date.now()+h*36e5).toISOString();
  let p = {}, body = {properties:p};
  if (key === 'alerts') {
    const a = {id:'synthetic',event:net.event,geocode:{UGC:['PZZ740']},sender:'test@example.invalid',
      sent:iso(-1),messageType:'Alert',status:'Actual',severity:'Moderate',certainty:'Likely',
      urgency:'Expected',onset:iso(-1),expires:iso(5),ends:iso(8),references:[]};
    body = {type:'FeatureCollection',updated:iso(net.offset),features:net.event?[{properties:a}]:[],partial:!!net.partial};
  } else if (key === 'points') {
    p.forecastGridData = net.address ?? 'https://api.weather.gov/gridpoints/'+net.grid+'/'+path.split('/').pop();
  } else if (key === 'gridpoints') {
    p.updateTime = iso();
    p.windSpeed = {values:net.empty ? [] : [{validTime:iso()+'/PT60H',value:net.wind*1.852}]};
  } else if (key === 'zones') {
    p.updated = iso(); p.periods = [{name:'Today',detailedForecast:net.wind+' knots'}];
  } else if (key === 'stations') {
    p.timestamp = iso(); p.windSpeed = {value:net.wind*1.852};
  } else if (key === 'wind') {
    body = {data:[{t:iso().slice(0,16).replace('T',' '),s:String(net.wind),d:'45'}]};
  } else if (net.hold.includes(key)) {   // a tide table that doesn't come: held, then none
    await new Promise(resolve => net.held.push(resolve)); throw new TypeError('No local table');
  } else throw new TypeError('No local table');
  if (net.hold.includes(key)) await new Promise((resolve, reject) => {
    net.held.push(resolve); opts?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')));
  });
  if (!status) throw new TypeError('Offline');
  return new Response(JSON.stringify(body), {status,headers});
};
"""

# Expose the same entry points in the local response for both builds. The deploy
# minifier keeps names. No extra requests or callbacks run on a normal phone.
HOOK = """wx:{load,loadForecast,loadMarine,loadAlerts,loadLive,planForecast,freshWind,
    refreshAll,setPort,renderMarine,portZones,store,get ports(){return SP.ports},
    get live(){return LIVE},get at(){return alertsAt},get tried(){return alertsTried},
    get failed(){return alertsFailed},get last(){return fcOkAt?{key:fcTried}:null},get busy(){return refreshing},get plan(){return lastPlan},run:()=>planRun()},"""


async def route(r):
    url = r.request.url
    if not url.startswith(BASE):
        blocked.append(url)
        return await r.abort()
    if urlsplit(url).path.endswith('/app.js'):
        response = await r.fetch(max_redirects=0)
        js, n = re.subn(r"window\.sfcT\s*=\s*\{", lambda m: m[0] + HOOK, await response.text(), count=1)
        assert n == 1
        return await r.fulfill(response=response, body=js)
    await r.continue_()


async def until(pg, expr):
    for _ in range(240):
        if await pg.evaluate(expr):
            return
        await asyncio.sleep(.025)
    raise AssertionError(expr)


async def open_page(ctx, init="", ms=0):
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: check("page error", False, e))
    t = NOW + dt.timedelta(milliseconds=ms)
    await pg.clock.install(time=t - dt.timedelta(minutes=1))
    await pg.clock.pause_at(t)
    await pg.add_init_script(PHONE + init)
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
    await until(pg, "document.body.dataset.ready === '1' && !!window.sfcT?.wx")
    await pg.evaluate("""() => {
      window.w=sfcT.wx; window.key=sfcT.plan.fcKey(); window.pos=key.slice(3);
      window.read=k=>w.store.get(k); window.fc=()=>read(key);
      window.text=id=>document.getElementById(id).textContent;
      window.strip=()=>document.querySelector('#fcStrip .fc:not(.keycol) .fw')?.textContent.trim();
      window.ask=()=>Promise.all([w.loadForecast(true),w.loadMarine(true),w.loadAlerts()]);
      window.tap=()=>document.querySelector('[data-refresh]').click();
      window.homeZone=w.portZones()[0];
    }""")
    return pg


async def ready(ctx, ms=0):
    pg = await open_page(ctx, ms=ms)
    await until(pg, "w.tried && !!fc()")
    return pg


async def expect(pg, name, expr):
    ok = await pg.evaluate("Boolean(" + expr + ")")
    check(name, ok, None if ok else await pg.evaluate("[net.counts(),text('toast'),text('mfText'),strip()]"))


async def move(pg, ms):
    await pg.clock.set_system_time(NOW + dt.timedelta(milliseconds=ms))


async def sharing(ctx):
    pg = await open_page(ctx, "net.hold=['gridpoints','zones','alerts','stations','wind']")
    await pg.evaluate("document.querySelector('#stamp').click()")
    await until(pg, "net.count('/zones/') && net.count('/gridpoints/') && net.count('/stations/')")
    await expect(pg, "opening Conditions shares startup", """
        net.count('/points/')===1 && net.count('/gridpoints/')===1 && net.count('/alerts/')===1 &&
        net.count('/zones/')===2 && net.count('/stations/')===7 && net.count('product=wind')===4""")
    await pg.evaluate("window.firstPort=w.ports[2]; w.setPort(1); w.ports.forEach((p,i)=>w.ports[i]={...p}); w.setPort(2)")   # (a harbor list that came again: the same harbors, other objects)
    await pg.evaluate("w.load()")
    await expect(pg, "back at the same position with new port objects", """
        firstPort!==w.ports[2] && net.count('/points/')===2 && net.count('/gridpoints/')===2 &&
        net.count('/zones/')===2 && net.count('/alerts/')===1 &&
        Object.entries(net.counts()).every(([u,n])=>n===1)""")
    await move(pg, 2000)
    await pg.evaluate("tap();tap();window.done=0;w.freshWind().then(()=>done++);void w.loadAlerts().then(()=>done++)")
    await until(pg, "w.busy && net.count('/alerts/')")
    await pg.wait_for_timeout(500)
    await expect(pg, "two taps join both checks and each station", """
        !done && net.count('/alerts/')===1 && net.count('/gridpoints/')===2 &&
        net.count('/zones/')===2 && net.count('/stations/')===7 && net.count('product=wind')===4""")
    print("Startup, return and Refresh", await pg.evaluate("net.counts()"))
    await pg.evaluate("net.release();w.busy")
    await until(pg, "done===2")
    await expect(pg, "all callers see the drawn forecast", "strip()==='8' && text('mfText').includes('8 knots') && w.last.key===key")
    await expect(pg, "joined good checks and warning send time", """
        /warnings and forecasts|warnings, forecasts/i.test(text('toast')) &&
        /checked just now/i.test(text('toast')) && !/couldn’t check (warnings|forecasts)/i.test(text('toast')) &&
        w.at===Date.now()-2000 && read('alerts').at===w.at""")
    await pg.evaluate("net.calls=[];net.wind=25;w.planForecast(w.ports[5])")
    await expect(pg, "another departure has its own forecast", """
        net.count('/gridpoints/')===1 && strip()==='8' && w.last.key===key && fc().wind[0][2]===8*1.852""")
    await pg.evaluate("net.partial=true;w.refreshAll()")
    await expect(pg, "partial warnings and good forecast reported separately", """
        /forecasts and wind checked just now/i.test(text('toast')) && /couldn’t check warnings just now/i.test(text('toast'))""")
    await pg.evaluate("net.partial=false;net.status={alerts:500,gridpoints:500}; w.refreshAll()")
    await expect(pg, "failed checks never counted at the same clock time",
                 "/couldn’t check warnings(,| and) forecasts/i.test(text('toast'))")
    await pg.evaluate("net.status={};net.calls=[];tap();tap();w.busy")
    await expect(pg, "two normal taps send exactly one of each", """
        net.count('/gridpoints/')===1 && net.count('/alerts/')===1 && net.count('/zones/')===2 &&
        net.count('/points/')===0 && net.count('/stations/')===7 && net.count('product=wind')===4 &&
        Object.entries(net.counts()).every(([u,n])=>n===1)""")
    print("Refresh counts", await pg.evaluate("net.counts()"))


async def timing(ctx):
    pg = await ready(ctx)
    await pg.evaluate("net.calls=[];net.hold=['gridpoints','zones','alerts'];window.old=ask();window.joins=0")
    await move(pg, 14999)
    await pg.evaluate("void ask().then(()=>joins++)")
    await expect(pg, "14999 ms still waits", """
        !joins && net.count('/alerts/')===1 && net.count('/gridpoints/')===1 && net.count('/zones/')===2""")
    await move(pg, 15000)
    await pg.evaluate("net.hold=[];net.wind=21;net.event=null;void (window.newer=ask())")
    await expect(pg, "15000 ms sends again", """
        net.count('/alerts/')===2 && net.count('/gridpoints/')===2 && net.count('/zones/')===4""")
    await pg.evaluate("newer")
    await move(pg, 20000)
    await pg.evaluate("net.release();old")
    await expect(pg, "late copies leave the latest data and times intact", """
        joins===1 && strip()==='21' && text('mfText').includes('21 knots') &&
        !read('alerts').list.length && w.at===Date.now()-5000 &&
        fc().at===w.at && read('mf.'+homeZone).at===w.at""")
    await pg.evaluate("net.calls=[];net.hold=['gridpoints','zones','alerts'];window.followed=false;void ask().then(()=>followed=true)")
    await move(pg, 19000)
    await pg.evaluate("net.wind=17;net.hold=[];ask()")
    await expect(pg, "clock reversal passes requests that never answer", """
        net.count('/alerts/')===2 && net.count('/gridpoints/')===2 && net.count('/zones/')===4 &&
        strip()==='17' && text('mfText').includes('17 knots') && w.at===Date.now()""")
    await expect(pg, "callers of a stuck request finish with the replacement", "followed")
    await pg.evaluate("net.calls=[];net.hold=['gridpoints','zones','alerts'];tap()")
    await until(pg, "net.count('/alerts/')")
    await move(pg, 34000)
    await pg.evaluate("net.hold=[];tap()")
    await pg.wait_for_timeout(500)
    await expect(pg, "Refresh can replace a stuck check", """
        net.count('/alerts/')===2 && net.count('/gridpoints/')===2 && net.count('/zones/')===4""")
    await pg.evaluate("net.release()")
    await until(pg, "!w.busy")
    await pg.evaluate("net.calls=[];net.hold=['alerts','gridpoints','zones'];void ask()")
    await move(pg, 48000)
    await pg.evaluate("tap()")
    await move(pg, 49000)
    await pg.evaluate("net.hold=[];tap()")
    await pg.wait_for_timeout(500)
    await expect(pg, "joined requests expire from send time, not tap time", """
        net.count('/alerts/')===2 && net.count('/gridpoints/')===2 && net.count('/zones/')===4""")
    await pg.evaluate("net.release()")
    await until(pg, "!w.busy")
    await pg.evaluate("net.calls=[];net.hold=['points'];void (window.trip=w.planForecast(w.ports[4]))")
    await move(pg, 69000)
    await pg.evaluate("net.hold=[];net.grid='B';w.planForecast(w.ports[4])")
    await pg.evaluate("net.release();trip")
    await expect(pg, "a delayed address cannot replace the new one", """
        net.count('/points/')===2 && net.count('/gridpoints/B/')===1 && !net.count('/gridpoints/A/') &&
        Object.keys(localStorage).some(k=>k.startsWith('sfc.fcgrid.') && localStorage[k].includes('/B/'))""")


async def warnings(ctx):
    pg = await open_page(ctx, "net.hold=['alerts']")
    await pg.clock.fast_forward(15000)
    await expect(pg, "warning check late", "text('alertBox').includes('couldn’t be checked')")
    await pg.evaluate("net.release()")
    await until(pg, "w.tried")
    await expect(pg, "first complete warning dated when sent", "w.at===Date.now()-15000 && read('alerts').list.length===1")
    await pg.evaluate("window.sent=w.at;net.event=null;net.offset=-1;w.loadAlerts()")
    await expect(pg, "older list leaves previous check", "w.at===sent && read('alerts').list.length===1")
    await pg.evaluate("net.offset=0;net.partial=true;w.loadAlerts()")
    await expect(pg, "partial list keeps warning", """
        w.at===sent && read('alerts').list.length===1 && /Incomplete/.test(text('alertBox'))""")


async def retry(ctx, status):
    pg = await ready(ctx)
    await pg.close()
    pg = await open_page(ctx, "net.status.alerts=" + str(status), 5000)
    await until(pg, "w.tried")
    await expect(pg, f"{status} shows last known warning", """
        w.failed && w.at===Date.now()-5000 && read('alerts').list.length===1 &&
        /Last known · Gale Warning/.test(text('alertBox')) && /not checked since/.test(text('alertBox')) &&
        !/no (marine )?warnings/i.test(text('alertBox')+text('warnChip'))""")
    await pg.clock.fast_forward(59999)
    await pg.evaluate("void w.loadAlerts()")
    await expect(pg, f"{status} automatic checks wait a minute", "net.count('/alerts/')===1")
    if status == 403:
        await pg.evaluate("Object.defineProperty(document,'visibilityState',{value:'hidden',configurable:true})")
    await pg.clock.fast_forward(1)
    if status == 403:
        await expect(pg, "retry waits while hidden", "net.count('/alerts/')===1")
        await pg.evaluate("delete document.visibilityState;document.dispatchEvent(new Event('visibilitychange'))")
    await expect(pg, f"{status} one retry", "net.count('/alerts/')===2 && w.failed")
    await pg.clock.fast_forward(60000)
    await expect(pg, f"{status} retry does not chain", "net.count('/alerts/')===2")
    await pg.clock.fast_forward(480000)
    await expect(pg, f"{status} ten minute timer still runs", "net.count('/alerts/')===3")
    await pg.evaluate("net.status={};w.refreshAll()")
    await expect(pg, f"{status} manual check during wait", "net.count('/alerts/')===4 && !w.failed && w.at===Date.now()")
    await pg.clock.fast_forward(60000)
    await expect(pg, f"{status} successful manual check cancels retry", "net.count('/alerts/')===4")


async def paused(ctx):
    pg = await ready(ctx)
    await pg.evaluate("Promise.all([w.loadLive(),w.loadMarine()])")
    await pg.evaluate("window.start=Date.now();net.status.gridpoints=429;w.loadForecast(true)")
    await expect(pg, "pause marks the marine copy already on screen", "text('mfText').includes('saved copy, couldn’t check just now')")
    await move(pg, 599999)
    await pg.evaluate("net.calls=[];net.wind=12;net.status={};Promise.all([ask(),w.loadLive(true),w.planForecast(w.ports[5])])")
    await expect(pg, "429 pauses grids, points, zones and airports", """
        net.count('api.weather.gov')===1 && net.count('/alerts/')===1 && net.count('product=wind')===4""")
    await expect(pg, "saved data keeps original dates", """
        read('mf.'+homeZone).at===start && fc().at===start && /saved copy/.test(text('fcNote')) &&
        text('mfText').includes('saved copy, couldn’t check just now')""")
    await expect(pg, "four new piers beside seven retained airports", """
        w.live.filter(o=>o.id.startsWith('K') && o.t===start).length===7 &&
        w.live.filter(o=>!o.id.startsWith('K') && o.kn===12).length===4""")
    await pg.evaluate("Object.defineProperty(navigator,'onLine',{value:false,configurable:true});w.renderMarine()")
    await expect(pg, "offline copy", "text('mfText').includes('saved copy, no connection')")
    await pg.evaluate("delete navigator.onLine;net.calls=[]")
    await move(pg, 600000)
    await pg.evaluate("Promise.all([ask(),w.loadLive(true)])")
    await expect(pg, "429 expires exactly at ten minutes", """
        net.count('/gridpoints/')===1 && net.count('/zones/')===2 && net.count('/stations/')===7 &&
        net.count('product=wind')===4 && strip()==='12' && !/saved copy/.test(text('mfText'))""")
    await move(pg, 600000 + 3*HOUR + 1)
    await pg.evaluate("net.status.zones=403;w.loadMarine(true)")
    await pg.evaluate("net.calls=[];w.loadLive(true)")
    await expect(pg, "airports retained before four hours", "w.live.length===11 && !net.count('/stations/')")
    await move(pg, 600000 + 4*HOUR)
    await pg.evaluate("w.loadLive(true)")
    await expect(pg, "airports expire at four hours", "w.live.length===4 && net.count('product=wind')===8")


async def limits(ctx):
    pg = await ready(ctx)
    await pg.evaluate("net.status.stations=403;w.loadLive(true)")
    await pg.close()
    pg = await open_page(ctx, ms=HOUR-1)
    await pg.evaluate("Promise.all([ask(),w.loadLive(true)])")
    await expect(pg, "403 from airport survives reopen for an hour", """
        net.count('/alerts/')>0 && net.count('/stations/')+net.count('/points/')+net.count('/gridpoints/')+net.count('/zones/')===0 &&
        text('mfText').includes('Couldn’t load the NWS marine forecast right now.')""")
    await move(pg, HOUR)
    await pg.evaluate("net.calls=[];net.status.zones=500;ask()")
    await expect(pg, "normal at one hour and no marine copy", """
        net.count('/gridpoints/')===1 && net.count('/zones/')===2 &&
        text('mfText').includes('Couldn’t load the NWS marine forecast right now.')""")
    await pg.evaluate("net.status={};net.hold=['zones'];void w.loadMarine(true)")
    await expect(pg, "loading only while asking", "/Loading/.test(text('mfText'))")
    await pg.evaluate("net.release()")
    await pg.evaluate("net.status.points=429;net.retry.points='7';w.planForecast(w.ports[5])")
    await move(pg, HOUR+6999)
    await pg.evaluate("net.calls=[];w.loadForecast(true)")
    await expect(pg, "address limit uses seconds", "!net.calls.length")
    await move(pg, HOUR+7000)
    await pg.evaluate("net.status={gridpoints:403};net.retry.gridpoints=new Date(Date.now()+9000).toUTCString();w.loadForecast(true)")
    await expect(pg, "seconds boundary", "net.count('/gridpoints/')===1")
    await move(pg, HOUR+15999)
    await pg.evaluate("net.calls=[];w.loadForecast(true)")
    await expect(pg, "date wait", "!net.calls.length")
    await move(pg, HOUR+16000)
    await pg.evaluate("net.status={};w.loadForecast(true)")
    await expect(pg, "date boundary", "net.count('/gridpoints/')===1")
    await pg.evaluate("""net.status={alerts:429};net.retry.alerts='99999';w.loadAlerts()""")
    await pg.evaluate("net.retry.alerts='2';w.refreshAll()")
    await move(pg, 2*HOUR+15999)
    await pg.evaluate("net.calls=[];w.loadForecast(true)")
    await expect(pg, "shorter wait never cuts longer one short", "!net.calls.length")
    await move(pg, 2*HOUR+16000)
    await pg.evaluate("w.loadForecast(true)")
    await expect(pg, "one hour maximum", "net.count('/gridpoints/')===1")


async def clocks(ctx):
    pg = await ready(ctx, 48*HOUR)
    await pg.evaluate("net.status.gridpoints=403;w.loadForecast(true)")
    await move(pg, 0)
    await pg.evaluate("net.status={};net.calls=[];w.loadForecast(true)")
    await expect(pg, "two days fast then corrected", "net.count('/points/')===1 && net.count('/gridpoints/')===1")
    await pg.evaluate("""Storage.prototype.setItem=()=>{throw new DOMException('Full','QuotaExceededError')};
        net.status.zones=429;w.loadMarine(true)""")
    await pg.evaluate("net.calls=[];net.status={};w.refreshAll()")
    await expect(pg, "wait with full storage", "net.count('api.weather.gov')===1 && net.count('/alerts/')===1")


async def addresses(ctx):
    pg = await ready(ctx)
    await pg.evaluate("window.addr='fcgrid.'+pos;window.dateKey='fcgridAt.'+pos;window.saved=JSON.stringify(fc())")
    await expect(pg, "plain address and separate date", """
        typeof read(addr)==='string' && read(addr).startsWith('https://api.weather.gov/gridpoints/') && read(dateKey)===Date.now()""")
    for code in (0, 503, 404):
        await move(pg, 1000+code)
        await pg.evaluate(f"net.calls=[];net.wind=30;net.status.gridpoints={code};w.loadForecast(true)")
        await expect(pg, f"grid {code} preserves data and age", "JSON.stringify(fc())===saved && strip()==='8'")
        await expect(pg, f"grid {code} exact request count",
                     f"net.count('/points/')==={int(code==404)} && net.count('/gridpoints/')===1")
    await move(pg, HOUR+1403)
    await pg.evaluate("net.calls=[];net.grid='B';w.refreshAll()")
    await expect(pg, "Refresh honors repair interval", "net.count('/points/')===0 && net.count('/gridpoints/')===1")
    await move(pg, HOUR+1404)
    await pg.evaluate("""net.calls=[];net.status={['/gridpoints/A/'+pos]:410};w.loadForecast(true)""")
    await expect(pg, "changed address exactly once at one hour", """
        net.count('/points/')===1 && net.count('/gridpoints/A/')===1 && net.count('/gridpoints/B/')===1 &&
        read(addr).includes('/B/') && strip()==='30'""")
    await move(pg, 2*HOUR+1404)
    await pg.evaluate("net.calls=[];net.status={};net.empty=true;window.beforeEmpty=JSON.stringify(fc());w.loadForecast(true)")
    await expect(pg, "empty wind prompts one lookup", "net.count('/points/')===1 && net.count('/gridpoints/')===1")
    await expect(pg, "empty series keeps saved forecast and timestamp", "JSON.stringify(fc())===beforeEmpty && strip()==='30'")
    await move(pg, 3*HOUR+1404)
    await pg.evaluate("net.calls=[];net.grid='C';w.loadForecast(true)")
    await expect(pg, "empty replacement stops after one try", """
        net.count('/points/')===1 && net.count('/gridpoints/')===2 && JSON.stringify(fc())===beforeEmpty""")


async def age(ctx):
    pg = await ready(ctx)
    await pg.evaluate("window.addr='fcgrid.'+pos;window.original=read(addr);window.dateKey='fcgridAt.'+pos;net.calls=[]")
    await move(pg, 720*HOUR)
    await pg.evaluate("w.loadForecast(true)")
    await expect(pg, "exactly 30 days still good", "net.count('/points/')===0 && net.count('/gridpoints/')===1")
    await move(pg, 720*HOUR+1)
    await pg.evaluate("net.calls=[];net.status.points=500;net.grid='B';w.loadForecast(true)")
    await expect(pg, "over 30 days tries first then uses old address", """
        net.calls.length===2 && net.calls[0].includes('/points/') && net.count('/gridpoints/A/')===1 && read(addr)===original""")
    await pg.close()
    pg = await ready(ctx, 721*HOUR)
    await pg.evaluate("net.calls=[];net.grid='B';w.loadForecast(true)")
    await expect(pg, "lookup wait persists on reopen", "net.count('/points/')===0 && net.count('/gridpoints/A/')===1")
    await move(pg, 721*HOUR+1)
    await pg.evaluate("net.calls=[];w.loadForecast(true)")
    await expect(pg, "fresh address after lookup wait", "net.count('/points/')===1 && net.count('/gridpoints/B/')===1")
    await move(pg, 722*HOUR+1)
    await pg.evaluate("""window.addr='fcgrid.'+pos;w.store.set('fcgridAt.'+pos,null);
        net.calls=[];net.address='https://example.invalid/gridpoints/test';w.loadForecast(true)""")
    await expect(pg, "undated entry checked and unrelated address refused", """
        net.count('/points/')===1 && net.count('/gridpoints/B/')===1 && read(addr).includes('/B/')""")
    await move(pg, 723*HOUR+1)
    await pg.evaluate("w.store.set('fcgridAt.'+pos,Date.now()+1);net.calls=[];net.address=null;w.loadForecast(true)")
    await expect(pg, "future date triggers lookup", "net.count('/points/')===1 && net.count('/gridpoints/B/')===1")


async def normal(ctx):
    pg = await ready(ctx)
    await pg.evaluate("w.loadMarine()")
    await move(pg, 1799999)
    await pg.evaluate("net.calls=[];Promise.all([w.loadMarine(),w.loadForecast()])")
    await expect(pg, "under half an hour no asks", "!net.calls.length")
    await move(pg, 1800000)
    await pg.evaluate("Promise.all([w.loadMarine(),w.loadForecast()])")
    await expect(pg, "half hour zone boundary", "net.count('/zones/')===2 && !net.count('/gridpoints/')")
    await move(pg, HOUR-1)
    await pg.evaluate("net.calls=[];w.freshWind()")
    await expect(pg, "under an hour reuses wind", "!net.calls.length")
    await move(pg, HOUR)
    await pg.evaluate("w.freshWind()")
    await expect(pg, "one hour wind boundary", "net.count('/gridpoints/')===1 && !net.count('/zones/')")
    await expect(pg, "tide fallback remains independent", "net.tables>0")
    await pg.evaluate("net.calls=[];w.setPort(12);Promise.all([ask(),w.loadLive(true)])")
    await expect(pg, "Mexican harbor has the wind map's forecast, and the warnings and live wind of the whole chart", """
        net.count('/alerts/')===1 && net.count('/stations/')===7 && net.count('product=wind')===4 &&
        net.count('api.weather.gov')===8 && text('mfText').includes('Mexican waters')""")
    await pg.evaluate("net.event='Storm Warning';w.loadAlerts()")
    await expect(pg, "a warning issued since reaches a phone with a Mexican harbor", "read('alerts').list.some(a=>a.event==='Storm Warning')")


async def weak(ctx):   # a signal so weak that every answer takes longer than the 15 seconds
    pg = await ready(ctx)
    await pg.evaluate("w.loadMarine().then(()=>{net.wind=11;w.setPort(1);return w.loadForecast(true)}).then(()=>w.setPort(2))")
    await move(pg, 1000)
    await pg.evaluate("net.calls=[];net.hold=['gridpoints','zones','alerts'];net.wind=14;net.event='Storm Warning';void ask()")
    await pg.evaluate("window.planned=null;void w.planForecast(w.ports[2]).then(f=>planned=f.wind[0][2])")
    await pg.wait_for_timeout(100)
    await expect(pg, "a trip plan doesn't wait for a request when the saved forecast is fresh", "planned===8*1.852")
    await pg.evaluate("w.setPort(1)")
    await expect(pg, "another harbor shows its own", "strip()==='11'")
    await pg.evaluate("w.setPort(2)")
    await expect(pg, "back at a harbor, its saved forecast shows while the new one is on its way", "strip()==='8' && !text('fcNote').includes('saved copy')")
    await move(pg, 17000)
    await pg.evaluate("window.n=net.held.length;net.wind=19;net.event=null;void ask()")
    await pg.evaluate("net.first(n)")
    await until(pg, "fc().at===Date.now()")
    await expect(pg, "a late answer counts while a newer request is still out", """
        strip()==='14' && text('mfText').includes('14 knots') && read('alerts').list.some(a=>a.event==='Storm Warning')""")
    await move(pg, 40000)
    await pg.evaluate("net.release()")
    await until(pg, "fc().at===Date.now()")
    await expect(pg, "and the newer answer has the last word", "strip()==='19' && text('mfText').includes('19 knots') && !read('alerts').list.length")
    await pg.evaluate("net.calls=[];net.site=[];net.hold=['gridpoints','zones','alerts'];tap()")
    await until(pg, "net.count('/alerts/') && net.count('/gridpoints/') && net.site.includes(new URL('data/app.json',location.href).pathname)")
    for i, t in enumerate((57000, 74000)):
        await move(pg, t)
        await pg.evaluate("tap()")
        await pg.wait_for_timeout(200)
        await expect(pg, f"another tap {t//1000 - 40} seconds on asks for the weather again and for nothing else", f"""
            net.count('/alerts/')==={i + 2} && net.count('/gridpoints/')==={i + 2} && net.site.filter(p=>p.endsWith('/data/app.json')).length===1""")
    await pg.evaluate("net.release()")
    await until(pg, "!w.busy")
    await expect(pg, "and Refresh ends with what came", "/warnings, forecasts|warnings and forecasts/i.test(text('toast')) && /checked just now/i.test(text('toast'))")


async def late_address(ctx):   # two lookups out at once, and the first one's answer comes after the second's
    pg = await ready(ctx)
    await pg.evaluate("w.loadMarine()")
    await pg.evaluate("window.addr='fcgrid.'+pos;for(const k of [addr,'fcgridAt.'+pos])localStorage.removeItem('sfc.'+k);net.calls=[];net.hold=['points','gridpoints'];net.grid='OLD';void w.loadForecast(true)")
    await until(pg, "net.count('/points/')===1")
    await move(pg, 16000)
    await pg.evaluate("net.grid='NEW';void w.loadForecast(true)")
    await until(pg, "net.held.length===2")
    await pg.evaluate("net.held.pop()()")
    await until(pg, "read(addr)?.includes('/NEW/')")
    await pg.evaluate("net.first(1)")
    await pg.wait_for_timeout(200)
    await expect(pg, "a late old address never replaces a newer one", "read(addr).includes('/NEW/') && !net.count('/gridpoints/OLD/')")


async def stuck(ctx):   # requests that never answer
    pg = await ready(ctx)
    await pg.evaluate("w.loadMarine()")
    await pg.evaluate("net.calls=[];net.hold=['stations'];tap()")
    await until(pg, "net.count('/stations/')===7")
    await pg.clock.run_for(50000)
    await expect(pg, "a slow airport is waited for", "!!w.busy")
    await pg.clock.run_for(11000)
    await until(pg, "!w.busy")
    await pg.evaluate("net.release();net.hold=['gridpoints'];tap()")
    await until(pg, "!!w.busy && net.held.length")
    await pg.evaluate("w.setPort(1);net.release();net.hold=[]")
    await until(pg, "!w.busy")
    await pg.evaluate("w.setPort(2);net.hold=['gridpoints'];tap()")
    await until(pg, "!!w.busy && net.held.length")
    await pg.evaluate("net.hold=[];w.setPort(1)")
    await pg.clock.run_for(61000)
    await until(pg, "!w.busy")
    await expect(pg, "Refresh ends after a minute though the harbor was changed under it", "!w.busy && !document.querySelector('[data-refresh].spin')")


async def plan_waits(ctx):   # Make my plan with the forecast answers held up: after 20 seconds it goes on with the saved one, and a late answer is still kept
    pg = await ready(ctx)
    for name, wind in (("", 33), (" with the address to look up again", 34)):
        await pg.evaluate("""([gone, wind]) => { const f=fc(); f.at-=4*36e5; w.store.set(key,f); window.wasAt=f.at; if (gone) localStorage.removeItem('sfc.fcgridAt.'+pos);
          net.hold=['gridpoints','points']; net.wind=wind; window.plan=null; void w.planForecast(w.ports[2]).then(x=>{plan=x||'none'}); }""", [bool(name), wind])
        await pg.clock.run_for(19000)
        await expect(pg, "a plan waits for a new forecast" + name, "plan===null")
        await pg.clock.run_for(1500)
        await expect(pg, "for 20 seconds, then the saved one does" + name, "plan && plan.at===wasAt && plan.wind.length>0")
        await pg.evaluate("net.release()")
        await until(pg, "fc().at>wasAt")   # (after the address comes one more request: on a slow machine the first look came before its answer)
        await expect(pg, "and the late answer is kept" + name, f"fc().at>wasAt && fc().wind[0][2]==={wind}*1.852")


async def plan_takes_the_newest(ctx):   # a rougher forecast that comes while the plan is still waiting for the tides is the one the finished plan shows
    pg = await ready(ctx)
    await pg.evaluate("net.hold=['predictions'];net.held=[];void w.run()")
    await until(pg, "net.held.length>0")
    await pg.wait_for_timeout(300)
    await expect(pg, "the plan is still waiting", "!w.plan && fc().wind[0][2]===8*1.852")
    await move(pg, 2000)
    await pg.evaluate("net.wind=33;w.loadForecast(true)")
    await until(pg, "fc().wind[0][2]===33*1.852")
    await pg.evaluate("net.release()")
    await until(pg, "!!w.plan")
    await expect(pg, "a plan is finished on the newest forecast", "Math.round(w.plan.fresh.wx.hi)===33 && /33/.test(document.querySelector('#planOut').innerText)")


async def early_refresh(ctx):   # Refresh tapped while the first chart is still coming: its forecast was checked, and it says so
    let = asyncio.Event()
    async def slow(r):
        await let.wait()
        await r.continue_()
    await ctx.route("**/data/app.json*", slow)
    opening = asyncio.create_task(open_page(ctx))
    while not ctx.pages or not ctx.pages[0].url.startswith(BASE):
        await asyncio.sleep(.05)
    pg = ctx.pages[0]
    await until(pg, "!!window.sfcT && !sfcT.D && !!document.querySelector('[data-refresh]').onclick")
    await pg.evaluate("document.querySelector('[data-refresh]').click()")
    await pg.wait_for_timeout(300)
    let.set()
    await opening
    await until(pg, "!w.busy")
    await expect(pg, "a Refresh before the chart is up says the forecast was checked", "/forecasts[^.]*checked just now/.test(text('toast')) && !/Couldn’t check[^.]*forecasts/.test(text('toast'))")
    await expect(pg, "and the forecast was asked for twice at the most", "net.count('/gridpoints/')<=2")


async def words(ctx):
    pg = await ready(ctx)
    await pg.evaluate("net.status.gridpoints=500;w.loadForecast(true)")
    await expect(pg, "forecast copy with a signal", "text('fcNote').includes('(saved copy; couldn’t check just now)')")
    await pg.evaluate("Object.defineProperty(navigator,'onLine',{value:false,configurable:true});net.status={gridpoints:0,zones:0};Promise.all([w.loadForecast(true),w.loadMarine(true)])")
    await expect(pg, "forecast copy without one", "text('fcNote').includes('(saved copy; no connection)')")
    await expect(pg, "no marine copy and no signal", "text('mfText').includes('The NWS marine forecast needs a connection.')")


async def main():
    assert urlsplit(BASE).hostname in ('localhost', '127.0.0.1', '::1') and BASE.endswith('/')
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for scenario, *args in [(sharing,), (timing,), (warnings,), (retry, 403), (retry, 429),
                                (paused,), (limits,), (clocks,), (addresses,), (age,), (normal,), (weak,), (late_address,), (stuck,), (plan_waits,), (plan_takes_the_newest,), (early_refresh,), (words,)]:
            ctx = await browser.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                            viewport={"width": 390, "height": 844}, is_mobile=True)
            await ctx.route("**/*", route)
            ctx.on("response", lambda r: outside.append(r.url) if not r.url.startswith(BASE) else None)
            try:
                await asyncio.wait_for(scenario(ctx, *args), timeout=25)
            except Exception as e:
                check(scenario.__name__+" completed", False, repr(e))
            finally:
                await ctx.close()
        await browser.close()
    check("provider requests stay in the simulator", not any("weather.gov" in u or "api.tidesandcurrents.noaa.gov" in u for u in blocked), blocked[:3])
    check(f"outside responses {len(outside)}, other requests aborted {len(blocked)}", not outside, outside[:3])
    print(f"{passed} passed, {len(failed)} failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    asyncio.run(main())
