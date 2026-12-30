"""Warnings & Wind map observation times. Only the local chart and simulated responses."""
import asyncio
import datetime as dt
from playwright.async_api import async_playwright
import test_weather_asks as sim
import first_harbor

# Same synthetic phone as the request tests. Only its local copy gets this hook.
sim.HOOK += """sampleWind:(live,stations)=>{
    S.wind=true; S.buoys=false; LIVE=live; liveAt=Date.now(); NOW={stations}; map.setView([32.74,-117.27],11,{animate:false});
    apply(); drawWx(); return sfcT.tapWind();
},reloadBuoys:loadNow,tapWind:()=>{
    const mark=wxL.getLayers()[0]; if(!mark || !map.hasLayer(mark)) return null;
    mark.fire('click',{originalEvent:new MouseEvent('click')});
    return document.getElementById('toast').textContent;
},"""
PHONE = """
window.signal=true;
Object.defineProperty(navigator,'onLine',{get:()=>signal});
window.connect=on=>{signal=on;dispatchEvent(new Event(on?'online':'offline'));};
Object.defineProperty(navigator,'share',{value:async ({text})=>{window.shared=text;}});
net.event=null;
window.card=()=>document.querySelector('#hpage [data-card=warn] .hcsum')?.textContent||'';
window.count=()=>net.count('/alerts/');
"""
check = sim.check


async def phone(ctx, extra="", ms=0):
    p = await sim.open_page(ctx, PHONE + extra, ms)
    await sim.until(p, "w.tried && !!fc()")
    await p.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
    await p.clock.run_for(650)
    await sim.until(p, "!!card()")
    return p


async def connection(ctx):
    p = await phone(ctx)
    await sim.expect(p, "clean check names harbor", "/No marine warnings/.test(card())")
    await p.evaluate("void w.run()")
    await p.clock.run_for(1000)
    await sim.until(p, "!!w.plan && !!document.querySelector('#planShare')")
    await p.clock.fast_forward(60000)
    await p.evaluate("connect(false)")
    await p.clock.run_for(500)
    summary = await p.evaluate("card()")
    check("lost signal replaces all-clear with time of last check",
          "Warnings not checked" in summary and "Last complete check" in summary and "No marine warnings" not in summary, summary)
    await sim.expect(p, "map strip and alert details", """
        /couldn’t be checked/.test(document.querySelector('#stamp').getAttribute('aria-label')) &&
        /not checked since/.test(text('alertBox'))""")
    await sim.expect(p, "open plan is no longer verified",
                     "/alerts unverified/i.test(text('planOut')) && !/Marine warnings checked/.test(text('planOut'))")
    await p.evaluate("document.querySelector('#planShare').click()")
    await p.clock.run_for(800)
    shared = await p.evaluate("window.shared || ''")
    check("shared plan reports uncertainty", "alerts unverified" in shared and "Marine warnings checked" not in shared,
          [l for l in shared.splitlines() if "check" in l.lower()])
    await p.evaluate("document.querySelector('#hbar [data-bar=home]').click()")
    await p.clock.run_for(750)
    await sim.expect(p, "home flags missing connection",
                     "!document.querySelector('#warnChip').hidden && /not checked since/i.test(text('warnChip'))")
    await p.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
    await p.clock.run_for(750)
    await p.evaluate("window.before=count();net.hold=['alerts'];connect(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "reconnect with a loaded chart starts a check", "count()===before+1")
    await sim.expect(p, "no all-clear while reconnect still waiting", "!/No marine warnings/.test(card())")
    await p.evaluate("net.release()")
    await p.clock.run_for(500)
    await sim.expect(p, "fresh success clears uncertainty", "/No marine warnings/.test(card()) && !w.failed")
    # A response from before the next outage must not certify the new connection.
    await p.evaluate("net.hold=['alerts']; void w.loadAlerts(true)")
    await sim.until(p, "net.held.length===1")
    await p.evaluate("connect(false);connect(true);net.release()")
    await p.clock.run_for(500)
    await sim.expect(p, "late response from prior signal cannot restore all-clear",
                     "/Warnings not checked/.test(card()) && !/No marine warnings/.test(card())")
    await p.evaluate("window.after=count();for(let i=0;i<4;i++){connect(false);connect(true)}")
    await p.clock.run_for(500)
    await sim.expect(p, "another outage still redraws", "/Warnings not checked/.test(card())")
    await p.clock.fast_forward(55000)
    await sim.expect(p, "flapping within a minute stays quiet", "count()===after")
    await p.clock.run_for(5500)
    await sim.expect(p, "one deferred check after a minute", "count()===after+1")
    await sim.expect(p, "deferred success verifies new connection", "/No marine warnings/.test(card())")
    await p.evaluate("net.status.alerts=0; w.loadAlerts(true)")
    await p.clock.run_for(400)
    await sim.expect(p, "failed even though phone says online", "w.failed && /Warnings not checked/.test(card())")
    # Force an age tick on the failure. Then the phone sleeps immediately after a
    # successful manual check, before another tick can see that success.
    await p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await p.evaluate("net.status.alerts=200; w.loadAlerts(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "good again", "/No marine warnings/.test(card())")
    await p.evaluate("net.hold=['alerts']")
    await p.clock.set_system_time(sim.NOW + dt.timedelta(minutes=35))
    await p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await p.clock.run_for(500)
    await sim.expect(p, "online but over 31 minutes old", "/Warnings not checked/.test(card()) && !/No marine warnings/.test(card())")


async def poll(ctx):
    p = await phone(ctx)
    await p.clock.fast_forward(590000)
    await p.evaluate("window.previous=count();connect(false);connect(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "reconnect just before a scheduled poll", "count()===previous+1")
    await p.clock.fast_forward(14000)
    await sim.expect(p, "poll shares the minute after reconnection", "count()===previous+1")


async def active(ctx):
    p = await phone(ctx, "net.event='Gale Warning';")
    await p.evaluate("connect(false)")
    await p.clock.run_for(500)
    view = await p.evaluate("""() => {
      const card=document.querySelector('#hpage [data-card=warn]');
      return {box:text('alertBox'),
        map:document.querySelector('#stamp').getAttribute('aria-label'), plan:card.textContent, red:card.classList.contains('red')};
    }""")
    await p.evaluate("document.querySelector('#hbar [data-bar=home]').click()")
    await p.clock.run_for(750)
    view["home"] = await p.evaluate("text('warnChip')")
    for k in ("box","home","map","plan"):
        check("gale stays prominent on "+k, "gale warning" in (view[k] or "").lower(),view[k])
    check("plan keeps red warning",view["red"])


async def late(ctx):
    p = await phone(ctx, "net.event='Gale Warning';")
    await p.evaluate("net.hold=['alerts'];net.event=null;window.sent=w.at;window.pending=w.loadAlerts(true);void 0")
    await sim.until(p, "net.held.length===1")
    await p.evaluate("connect(false);connect(true);net.release()")
    await p.clock.run_for(500)
    await sim.expect(p, "late empty reply cannot withdraw an active gale",
                     "/Gale Warning/i.test(document.querySelector('#hpage [data-card=warn]').textContent) && read('alerts').list.some(a=>a.event==='Gale Warning')")
    check("late reply does not count as a new check", not await p.evaluate("window.pending") and
          await p.evaluate("w.at===sent"))
    await p.clock.run_for(61000)
    await sim.expect(p, "next complete check can clear a gale", "/No marine warnings/.test(card())")
    await p.clock.fast_forward(300000)
    await p.evaluate("net.hold=['alerts'];net.event='Gale Warning';void w.loadAlerts(true)")
    await sim.until(p, "net.held.length===1")
    await p.evaluate("connect(false);net.release()")
    await p.clock.run_for(500)
    await sim.expect(p, "late new hazards still reach the phone", "/Gale Warning/i.test(document.querySelector('#hpage [data-card=warn]').textContent)")
    # The server may return a complete snapshot older than a warning received across the disconnect.
    await p.evaluate("net.event=null;net.offset=-3/60;connect(true)")
    await p.clock.run_for(61000)
    await sim.expect(p, "earlier empty snapshot cannot clear the later gale",
                     """/Gale Warning/i.test(document.querySelector('#hpage [data-card=warn]').textContent) &&
                     read('alerts').list.some(a=>a.event==='Gale Warning') && !/No marine warnings/.test(card())""")
    await p.evaluate("""async () => {
      const save = window.fetch;
      window.fetch = () => Promise.resolve(new Response(JSON.stringify({type:'FeatureCollection', features:[]})));
      try { await w.loadAlerts(true); } finally { window.fetch = save; }
    }""")
    await p.clock.run_for(500)
    await sim.expect(p, "undated reconnect cannot clear the gale",
                     "/Gale Warning/i.test(document.querySelector('#hpage [data-card=warn]').textContent)")
    await p.evaluate("net.offset=0;void w.loadAlerts(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "newer complete snapshot can clear it", "/No marine warnings/.test(card())")


async def reopen_empty(ctx):
    # No hazard to retain. A prior dated check still needs a dated replacement.
    p = await phone(ctx)
    await sim.expect(p, "dated empty list verified before outage",
                     """read('alerts').seen > 0 && /No marine warnings/.test(card())""")
    await p.evaluate("connect(false)")
    await p.clock.run_for(700)
    await sim.expect(p, "all-clear goes away on signal loss", "!/No marine warnings/.test(card())")
    await p.close()
    p = await phone(ctx, """
        window.normalFetch=window.fetch;
        window.fetch=(url,...args)=>String(url).includes('/alerts/') ? Promise.resolve(new Response(
            JSON.stringify({type:'FeatureCollection', features:[]}))) : normalFetch(url,...args);
    """)
    await sim.expect(p, "undated list cannot renew the all-clear after reopening",
                     "read('alerts').partial && !/No marine warnings/.test(card())")
    await p.clock.fast_forward(61000)
    await p.evaluate("window.fetch=normalFetch;void w.loadAlerts(true)")
    await p.clock.run_for(800)
    await sim.expect(p, "dated list verifies the reopened connection",
                     "!read('alerts').partial && /No marine warnings/.test(card())")


async def reopen_older(ctx):
    # 12:15 PT check, list updated at 12:13:48. The phone loses signal and closes.
    p = await phone(ctx, "net.offset=-72/3600;")
    at, seen = await p.evaluate("[w.at,read('alerts').seen]")
    check("saved check is newer than its empty list", at - seen == 72000)
    await sim.move(p, 60000)
    await p.evaluate("connect(false)")
    await p.close()
    p = await phone(ctx, "net.offset=-12/60;", ms=120000)  # 12:17, only a 12:05 copy
    check("older empty list cannot verify the reopened phone",
          await p.evaluate("read('alerts').partial && /Warnings not checked/.test(card()) && !/No marine warnings/.test(card())"),
          await p.evaluate("card()"))
    check("older copy preserves both saved times", await p.evaluate("[w.at,read('alerts').seen]") == [at, seen])
    await sim.move(p, 240000)
    await p.evaluate("net.offset=-30/3600; w.loadAlerts(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "12:18:30 list verifies the phone at 12:19",
                     "!read('alerts').partial && read('alerts').seen===w.at-30000 && /No marine warnings/.test(card())")


async def reconnect_race(ctx):
    # Hold the 12:16 Gale across signal loss. A second request answers first.
    p = await phone(ctx)
    await sim.move(p, 60000)
    await p.evaluate("""() => {
        window.savedCheck=w.at;
        const fetchSim=window.fetch;
        window.decoded=[];
        window.fetch=async (url,opts)=>{
            const r=await fetchSim(url,opts);
            if (!String(url).includes('/alerts/')) return r;
            const json=r.json.bind(r);
            r.json=async ()=>{
                const body=await json();
                if (!body.features.length && net.undated) {
                    delete body.updated;
                    if (net.cancel) body.features.push({properties:net.cancel});
                }
                decoded.push(body.updated||'undated');
                return body;
            };
            return r;
        };
        net.event='Gale Warning'; net.hold=['alerts']; void w.loadAlerts(true);
    }""")
    await sim.until(p, "net.held.length===1")
    await sim.move(p, 62000)
    await p.evaluate("connect(false)")
    await sim.move(p, 124000)
    await p.evaluate("net.hold=[];net.event=null;net.undated=true;connect(true)")
    await sim.until(p, "decoded[0]==='undated' && read('alerts').partial")
    await p.evaluate("net.release()")
    await sim.until(p, "decoded.length===2")
    await p.clock.run_for(500)
    await sim.expect(p, "undated reconnect cannot suppress the delayed dated gale",
                     """Date.parse(decoded[1])===savedCheck+60000 && read('alerts').partial && w.at===savedCheck &&
                     read('alerts').list.some(a=>a.event==='Gale Warning')""")
    for name, expr in (("map", "document.querySelector('#stamp').getAttribute('aria-label')"),
                       ("Plan", "document.querySelector('#hpage [data-card=warn]').textContent"),
                       ("details", "text('alertBox')")):
        await sim.expect(p, "delayed gale visible on "+name, f"/Gale Warning/i.test({expr})")
    await p.evaluate("net.undated=false;w.loadAlerts(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "newer dated empty list supersedes the delayed gale",
                     "!read('alerts').partial && !read('alerts').list.length && /No marine warnings/.test(card())")

    # Repeat with decisive answers before the held warning arrives. Even an
    # incomplete list can explicitly cancel that warning without verifying others.
    for start, cancel in ((180000, False), (300000, True)):
        await sim.move(p, start)
        await p.evaluate("""() => {
            decoded.length=0;
            window.issued=new Date(Date.now()-3600000).toISOString();
            net.event='Gale Warning'; net.hold=['alerts']; void w.loadAlerts(true);
        }""")
        await sim.until(p, "net.held.length===1")
        await sim.move(p, start+2000)
        await p.evaluate("connect(false)")
        await sim.move(p, start+64000)
        await p.evaluate("""cancel=>{
            const sender='test@example.invalid';
            if (cancel) net.cancel={id:'withdrawn',event:'Gale Warning',messageType:'Cancel',sender,
                geocode:{UGC:['PZZ740']},sent:new Date().toISOString(),
                references:[{identifier:'synthetic',sent:issued,sender}]};
            net.undated=cancel; net.hold=[]; net.event=null; connect(true);
        }""", cancel)
        await sim.until(p, "decoded.length===1 && read('alerts').partial===net.undated")
        await p.evaluate("net.release()")
        await sim.until(p, "decoded.length===2")
        await p.clock.run_for(500)
        await sim.expect(p, "late gale respects " + ("explicit cancellation" if cancel else "newer empty list"),
                         """!read('alerts').list.length && (net.undated
                            ? read('alerts').history.some(h=>h.id==='synthetic') && !/No marine warnings/.test(card())
                            : /No marine warnings/.test(card()))""")


async def reopen(ctx):
    # A late bulletin lands after signal loss. The next page gets only an undated empty list.
    p = await phone(ctx)
    await p.evaluate("net.hold=['alerts'];net.event='Gale Warning';void w.loadAlerts(true)")
    await sim.until(p, "net.held.length===1")
    await p.evaluate("connect(false);net.release()")
    await sim.until(p, "read('alerts').partial && read('alerts').list.some(a=>a.event==='Gale Warning')")
    await p.close()
    p = await phone(ctx, """
        window.normalFetch=window.fetch;
        window.fetch=(url,...args)=>String(url).includes('/alerts/') ? Promise.resolve(new Response(
            JSON.stringify({type:'FeatureCollection', features:[]}))) : normalFetch(url,...args);
    """)
    await sim.expect(p, "reopening with an undated list keeps a saved gale",
                     """read('alerts').list.some(a=>a.event==='Gale Warning') &&
                     /Gale Warning/i.test(document.querySelector('#hpage [data-card=warn]').textContent) &&
                     !/No marine warnings/.test(card())""")
    await p.clock.fast_forward(60000)
    await p.evaluate("window.fetch=normalFetch;void w.loadAlerts(true)")
    await p.clock.run_for(500)
    await sim.expect(p, "a fresh complete list after reopening can clear the gale",
                     "!read('alerts').partial && !read('alerts').list.length && /No marine warnings/.test(card())")
    await p.evaluate("net.event='Gale Warning';void w.loadAlerts(true)")
    await sim.until(p, "read('alerts').list.some(a=>a.event==='Gale Warning')")
    await p.evaluate("""async () => {
        window.fetch = () => Promise.resolve(new Response(JSON.stringify({type:'FeatureCollection',features:[]})));
        try { await w.loadAlerts(true); } finally { window.fetch=normalFetch; }
    }""")
    await p.clock.run_for(500)
    await sim.expect(p, "undated omission on the same connection still keeps a gale",
                     """read('alerts').list.some(a=>a.event==='Gale Warning') &&
                     /Gale Warning/i.test(document.querySelector('#hpage [data-card=warn]').textContent)""")


async def mexico(ctx):
    p = await phone(ctx, "localStorage.setItem('sfc.state',JSON.stringify({port:12}));")
    await p.evaluate("connect(false)")
    await p.clock.run_for(500)
    await sim.expect(p, "Mexican waters keep their own notice", "/Mexican waters/.test(card()) && !/No marine warnings/.test(card())")
    await sim.expect(p, "no US zones on the Mexican warning details or strip",
                     """!document.querySelector('#alertBox a[href*="PZZ740"]') &&
                     !/Warnings not checked|Marine warnings couldn’t/.test(document.querySelector('#stamp').getAttribute('aria-label'))""")
    await p.evaluate("document.querySelector('#hbar [data-bar=home]').click()")
    await p.clock.run_for(750)
    await sim.expect(p, "Mexican home has no contradictory warning chip", "document.querySelector('#warnChip').hidden")


async def waves(ctx):
    p = await phone(ctx)
    # 11 AM in California. Times in the station file are UTC to the minute.
    await p.clock.set_system_time(sim.NOW.replace(hour=19,minute=0))
    point = dict(lat=32.74,lon=-117.27,id="example",name="Example")
    pier = dict(point, t=await p.evaluate("Date.now()"),kn=12,dir=45,live=True)
    buoy = dict(point, windKn=8,windT="2026-12-11T19:00Z",waveFt=4,waveS=9,waveT="2026-12-11T07:00Z")
    async def tap(live, station):
        return await p.evaluate("([live,b])=>sfcT.sampleWind(live,[b])", [live,station])
    for label,live in [("nearby pier",[pier]),("one buoy",[])]:
        t = await tap(live, buoy)
        check(label+" has distinct wind and seas times", t and "11:00 AM" in t and "11:00 PM" in t and
              t.index("11:00 AM") < t.index("seas 4.0 ft") < t.index("11:00 PM") and "12 h old" in t, t)
    t = await tap([],dict(buoy,waveFt=None))
    check("no seas means one time", t and "seas" not in t and t.count("11:00 AM")==1 and "11:00 PM" not in t, t)
    t = await tap([],dict(buoy,windKn=None))
    check("waves alone keep their own age", t and t.count("11:00 PM")==1 and "12 h old" in t and "11:00 AM" not in t, t)
    t = await tap([pier],dict(buoy,waveT="2026-12-11T06:59Z"))
    check("older than 12 hours", t and "seas" not in t, t)
    await p.clock.set_system_time(sim.NOW.replace(hour=18,minute=0))
    t = await tap([pier],buoy)
    check("clock an hour behind drops future wind", t and "11:00 AM" not in t and "11:00 PM" in t, t)
    await p.clock.set_system_time(sim.NOW.replace(hour=20,minute=0))
    t = await tap([pier],buoy)
    check("clock an hour ahead drops expired waves", t and "seas" not in t and "11:00 AM" in t, t)


async def refreshed_waves(ctx):
    p = await phone(ctx)
    pier = dict(lat=32.74, lon=-117.27, id="pier", name="Test pier", live=True,
                t=await p.evaluate("Date.now()-40*60000"), kn=13, dir=210)
    def file(hour, feet):
        buoy = dict(lat=32.745, lon=-117.27, id="buoy", name="Test buoy",
                    waveT=f"2026-12-11T{hour}:00Z", waveFt=feet, waveS=7)
        return dict(stations=[buoy], built=f"2026-12-11T{hour}:05Z")
    old, new = file(18, 2), dict(file(19, 6), built="2026-12-11T20:05Z")
    first = await p.evaluate("([l,b])=>sfcT.sampleWind([l],b.stations)", [pier,old])
    check("pier starts with earlier seas", first and "seas 2.0 ft" in first and "10:00 AM" in first, first)
    # Use the normal station loader with local answers. No map motion or test redraws.
    async def deliver(data, late=None):
        return await p.evaluate("""async ([data, late])=>{
          const saved = window.fetch, pending = [];
          window.fetch = (url, opts)=>new URL(url,location.href).pathname.endsWith('/now.json')
            ? new Promise(resolve=>pending.push(d=>resolve(new Response(JSON.stringify(d)))))
            : saved(url,opts);
          try {
            const first = late && sfcT.reloadBuoys();
            const request = sfcT.reloadBuoys();
            pending.pop()(data); await request;
            if (first) { pending.pop()(late); await first; }
            return sfcT.tapWind();
          } finally { window.fetch = saved; }
        }""", [data,late])

    for label,data,late in [
            ("new file", new, None),
            ("delayed older file", new, old),
            ("delayed tie", new, dict(old,built=new["built"])),
            ("older copy", old, None),
            ("future stamp", dict(old,built="2099-01-01T01:00Z"), None)]:
        tap = await deliver(data,late)
        check(label+" keeps newer seas at the pier", tap and "seas 6.0 ft" in tap and
              "11:00 AM" in tap and "10:00 AM" not in tap, tap)

    await p.clock.set_system_time(sim.NOW.replace(hour=19, minute=45))
    tap = await deliver(old)
    check("clock correction does not demote the accepted file", tap and "seas 6.0 ft" in tap, tap)
    await p.clock.set_system_time(sim.NOW)
    # Wind off in the chart, no temperature tags changing and the live pier still cached.
    await p.evaluate("""()=>{
      document.querySelector("#lWind").click();
      document.querySelector("#modes [data-mode=wind]").click();
      document.querySelector("#modes [data-mode=gray]").click();
    }""")
    check("station layer detached", await p.evaluate("sfcT.tapWind()===null"))
    await deliver(dict(file(20, 7), built="2026-12-11T20:10Z"))
    await p.evaluate("document.querySelector('#modes [data-mode=wind]').click()")
    tap = await p.evaluate("sfcT.tapWind()")
    check("reopened Wind uses the new waves", tap and "seas 7.0 ft" in tap and "12:00 PM" in tap, tap)


async def clock_swap(ctx):
    # A later wind reading comes into range while the older wave expires.
    # There's still exactly one unusable field. Nothing new has downloaded.
    p = await phone(ctx)
    buoy = dict(lat=32.74, lon=-117.27, id="test", name="Test buoy",
                windKn=8, windDir=45, windT="2026-12-11T19:12Z",
                waveFt=4, waveS=9, waveT="2026-12-11T07:01Z")
    await p.clock.set_system_time(sim.NOW.replace(hour=19, minute=0))
    await p.evaluate("b=>sfcT.sampleWind([], [b])", buoy)

    async def visible_at(minute):
        await p.clock.set_system_time(sim.NOW.replace(hour=19, minute=minute))
        return await p.evaluate("""()=>{
            document.dispatchEvent(new Event('visibilitychange'));
            const marker = document.querySelector('.wxm');
            return [marker?.querySelector('b')?.textContent, marker?.querySelector('i')?.textContent,
                    sfcT.tapWind()];
        }""")

    wind, wave, tap = await visible_at(0)
    check("future wind leaves the wave alone", not wind and wave and "seas 4.0 ft" in tap, (wind, wave, tap))
    wind, wave, tap = await visible_at(3)
    check("resume swaps expired wave for eligible wind", wind and "8" in wind and not wave and
          "8 kn" in tap and "seas" not in tap, (wind, wave, tap))
    wind, wave, tap = await visible_at(0)
    check("clock correction restores the wave alone", not wind and wave and "seas 4.0 ft" in tap, (wind, wave, tap))


async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        for case in (connection, poll, active, late, reopen, reopen_empty, reopen_older, reconnect_race,
                     mexico, waves, refreshed_waves, clock_swap, *first_harbor.CASES):
            ctx = await b.new_context(service_workers="block",timezone_id="America/Los_Angeles",
                                      viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
            await ctx.route("**/*", sim.route)
            try:
                await asyncio.wait_for(case(ctx), 35)
            except Exception as exc:
                check(case.__name__+" completed",False,repr(exc))
            finally:
                await ctx.close()
        await b.close()
    check("all provider calls handled by simulator",not any("weather.gov" in url or "tidesandcurrents.noaa.gov" in url for url in sim.blocked))
    print(f"{sim.passed} passed, {len(sim.failed)} failed")
    raise SystemExit(bool(sim.failed))


if __name__ == "__main__":
    asyncio.run(main())
