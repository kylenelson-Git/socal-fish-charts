"""A buoy's missing bearing must not become north, a gust or a period on Home or Wind."""
import asyncio
from playwright.async_api import async_playwright
from test_warning_connection import phone, sim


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
        finally:
            await ctx.close()
            await browser.close()
    sim.check('station data stayed in the simulator', not any('weather.gov' in u or 'tidesandcurrents.noaa.gov' in u for u in sim.blocked))
    print(f"{sim.passed} passed, {len(sim.failed)} failed")
    raise SystemExit(bool(sim.failed))


if __name__ == "__main__":
    asyncio.run(main())
