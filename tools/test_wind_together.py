"""A buoy's missing bearing must not become north, a gust or a period on Home or Wind."""
import asyncio
import datetime as dt
from playwright.async_api import async_playwright
from test_warning_connection import phone, sim


sim.HOOK += """clockTest:(on,look)=>{CFG.oldReadingClock=on;if(look)screenPick(look)},"""


async def ages(p):
    await p.set_viewport_size(dict(width=320, height=568))
    await p.evaluate("sfcT.home.go('map');connect(false)")
    await p.clock.run_for(600)
    await p.clock.set_system_time(dt.datetime(2027, 1, 1, 7, 59, 55, tzinfo=dt.timezone.utc))

    async def sample(wind, waves, extra=""):
        return await p.evaluate("""([wind,waves,extra])=>{
            const time=minutes=>minutes==null?null:new Date(Date.now()-minutes*60000).toISOString();
            const station={lat:32.74,lon:-117.27,id:'a',name:'Sample',windKn:12,windT:time(wind),waveFt:4,waveT:time(waves)};
            const other={...station,id:'b',name:'Other',lat:32.764};
            const pier={id:'c',name:'Pier',live:true,lat:station.lat,lon:station.lon,kn:9,t:Date.now()-wind*60000};
            sfcT.sampleWind(extra==='pier'?[pier]:[],extra==='pair'?[station,other]:[station]);
            return document.querySelectorAll('.wxm').length;
        }""", [wind,waves,extra])

    async def read():
        return await p.evaluate("""()=>[...document.querySelectorAll('.wxm')].map(e=>[
          e.querySelector('b')?.textContent,e.querySelector('i')?.textContent,
          [...e.querySelectorAll('.wxAge')].map(a=>a.textContent),e.getAttribute('aria-label')])""")

    await p.evaluate("sfcT.clockTest(false)")
    await sample(200, 330)
    assert (await read())[0][2] == []
    await p.evaluate("sfcT.clockTest(true)")
    await sample(179.95, 665)
    before = (await read())[0]
    assert before[:3] == ['12','4′',['11h']], before
    await p.clock.run_for(6000)
    after = (await read())[0]
    assert after[2] == ['3h','11h'] and '3 hours old' in after[3] and '11 hours old' in after[3], after
    await sample(192, 20, 'pier')
    assert (await read())[0][:3] == ['9','4′',['3h']]
    await sample(None, -11)
    assert await read() == []
    await sample(-2, None)
    unknown = (await read())[0]
    assert unknown[1:3] == [None,['?']] and 'unknown' in unknown[3], unknown
    assert 'age unknown' in await p.evaluate('sfcT.tapWind()')
    await sample(720, 721)
    assert (await read())[0][:3] == ['12',None,['12h']]
    await p.clock.run_for(1100)
    assert await read() == []
    await sample(181, 239.95)
    await p.clock.run_for(4000)
    assert (await read())[0][2] == ['3h','4h']
    for look in ('day','sun','night','nv'):
        await p.evaluate("look=>{sfcT.clockTest(true,look);document.documentElement.style.webkitTextSizeAdjust='200%'}",look)
        await p.clock.run_for(250)
        assert await sample(201, 661, 'pair') == 2
        await p.clock.run_for(180)
        assert await p.locator('html').get_attribute('data-sd') == look
        boxes = await p.locator('.wxm').evaluate_all("""es=>es.map(e=>{
          const b=e.getBoundingClientRect();return [b.top,b.bottom,b.left,b.right,e.scrollWidth<=e.clientWidth+1]
        })""")
        a,b=sorted(boxes)
        assert a[1]<=b[0]+.5 and all(row[4] and row[2]>=0 and row[3]<=320 for row in boxes), (look,boxes)
    print("PASS separate wind and sea clocks, merged pier, missing and future times, cutoff, offline New Year and four looks")


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                        viewport={"width":390, "height":844}, is_mobile=True, has_touch=True)
        await ctx.route("**/*", sim.route)
        try:
            p = await phone(ctx)
            station = await p.evaluate("""() => {
                const port = sfcT.wx.ports[2];
                return {id:'test', name:'Trial station', lat:port.lat, lon:port.lon,
                        windKn:10, windT:'2026-12-11T20:00Z', waveFt:3.3, waveT:'2026-12-11T20:00Z'};
            }""")
            for label, direction, period, gust in [('north', 0, 9, 17), ('missing', None, None, None)]:
                obs = dict(station, windDir=direction, waveDir=direction, waveS=period, gustKn=gust)
                result = await p.evaluate("""b => {
                    const tap = sfcT.sampleWind([], [b]);
                    const marker = document.querySelector('.wxm.buoy b');
                    return {tap, speed:marker?.textContent, arrow:!!marker?.querySelector('svg')};
                }""", obs)
                known = direction is not None
                sim.check(label + ' map speed and arrow',
                          result.get('speed') == '10' and result['arrow'] == known, result)
                wind = '10 kn from N, gusts 17' if known else '10 kn'
                seas = 'seas 3.3 ft @ 9 s' if known else 'seas 3.3 ft'
                tap = result['tap'] or ''
                sim.check(label + ' tap pairs only available quantities',
                          f'{wind} · ' in tap and f'{seas} · ' in tap, tap)
                await p.evaluate("document.querySelector('#hbar [data-bar=home]').click()")
                await p.clock.run_for(800)
                cells = await p.evaluate("""() => Object.fromEntries([...document.querySelectorAll('#line .hcell')]
                    .map(c => [c.querySelector('.hlab').textContent,
                               [c.querySelector('.hval').textContent, c.querySelector('.hsub').textContent]]))""")
                sim.check(label + ' Home wind', cells.get('Wind', [''])[0] == ('N 10 KN' if known else '10 KN'), cells)
                sim.check(label + ' Home waves', cells.get('Waves') == ['3.3 FT', '9 s period' if known else 'Height'], cells)
                if known:
                    await p.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
                    await p.clock.run_for(650)
            await ages(p)
        finally:
            await ctx.close()
            await browser.close()
    sim.check('station data stayed in the simulator', not any('weather.gov' in u or 'tidesandcurrents.noaa.gov' in u for u in sim.blocked))
    print(f"{sim.passed} passed, {len(sim.failed)} failed")
    raise SystemExit(bool(sim.failed))


if __name__ == "__main__":
    asyncio.run(main())
