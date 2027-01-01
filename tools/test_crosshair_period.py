"""The surface current at the crosshair follows the selected arrow period.
Run with python3 tools/run_gate.py --only test_crosshair_period.py.
"""
import asyncio
import base64
import datetime as dt
import sys

from playwright.async_api import async_playwright
import patient  # use the same browser waits as the other map tests

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/'
NOON = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)


def currents(day):
    def plane(value):
        return 'i8:' + base64.b64encode(bytes([value % 256]) * 41**2).decode()
    # A northward live reading and a different day vector at every cell.
    return dict(v=1, built='2026-12-11T20:05Z', grids=[dict(
        name='2 km', lat0=32.6, lon0=-118., dlat=.02, dlon=.02, nx=41, ny=41,
        nowEnd='2026-12-11T20:00Z', dayEnd='2026-12-11T19:00Z',
        nu=plane(0), nv=plane(56), du=plane(day), dv=plane(-128 if day == -128 else 0))])


async def main():
    failed = []
    def check(name, ok, text):
        print('PASS' if ok else 'FAIL', name, text)
        if not ok:
            failed.append(name)

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for day in (-41, -128, 0):
            ctx = await browser.new_context(viewport=dict(width=390, height=844), is_mobile=True,
                has_touch=True, device_scale_factor=2, timezone_id='America/Los_Angeles',
                service_workers='block', reduced_motion='reduce')
            await ctx.add_init_script("""
              for (const k of ['test', 'portSet', 'tipsSeen']) localStorage.setItem('sfc.' + k, '1');
              localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));
              localStorage.setItem('sfc.state', JSON.stringify({port:2, cross:true, cur:'now', mode:'gray', screen:'day'}));
            """)
            pg = await ctx.new_page()
            errors = []
            pg.on('pageerror', lambda e: errors.append(str(e)))
            await pg.clock.install(time=NOON)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route('**/data/currents.json*', lambda r: r.fulfill(json=currents(day)))
            await pg.route('**/data/baja.json*', lambda r: r.fulfill(status=404, body=''))
            await pg.goto(BASE)
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await patient.until(pg, 'sfcT.layers.ready() && !!sfcT.C', 20000)
            await pg.evaluate("document.querySelector('#mapTile').click()")
            await pg.wait_for_selector('#hud .hudt')
            await pg.evaluate("void sfcT.map.setView([33, -117.6], 10, {animate:false})")

            async def read(mode):
                # Use the layer controls, leaving the map stationary.
                await pg.evaluate("""async m => {
                  if (m) document.querySelector('#curMode [data-cur='+m+']').click();
                  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
                }""", mode)
                return ' '.join((await pg.locator('#hud .hudt').inner_text()).split())

            live = await read('now')
            check('north now', '1.1 kn to N' in live and 'avg' not in live, live)
            avg = await read('day')
            if day == -41:
                check('west average', '24 h avg' in avg and '0.8 kn to W' in avg and '1.1 kn' not in avg, avg)
            elif day == -128:
                check('missing average', '24 h avg unavailable' in avg and ' kn' not in avg and 'slack' not in avg, avg)
            else:
                check('measured zero', '24 h avg' in avg and '0.0 kn' in avg and 'unavailable' not in avg and ' to N' not in avg, avg)
            again = await read('now')
            check('back to now', '1.1 kn to N' in again and 'avg' not in again, again)
            # Turn the release switch on only in this browser. Read real tile pixels,
            # away from the arrows, in map coordinates.
            await pg.evaluate("sfcT.speedColors(true)")
            speed = pg.locator('#speedColor')
            check('initially off', not await speed.is_checked(), day)
            await speed.evaluate("b => b.click()")

            async def pixel(lat, lon):
                return await pg.evaluate("""([a,o]) => {
                  const m = sfcT.map, z = m.getZoom(), pt = m.project([a,o],z);
                  const x = Math.floor(pt.x/256), y = Math.floor(pt.y/256);
                  const tile = m.getPane('water').querySelector('canvas[data-speed="'+[x,y,z]+'"]');
                  if (!tile) return null;
                  return [...tile.getContext('2d').getImageData(
                    (pt.x/256-x)*tile.width,(pt.y/256-y)*tile.height,1,1).data];
                }""", [lat, lon])

            await read('now')
            live_color = await pixel(32.995, -117.605)
            key = await pg.locator('#legend').inner_text()
            check('noon speed', live_color and live_color[-1] and 'kn' in key and '12:00 PM' in key, key)
            check('inland blank', (await pixel(33.24, -117.39))[-1] == 0, day)
            check('outside blank', (await pixel(32.99, -118.01))[-1] == 0, day)
            await read('day')
            color = await pixel(32.995, -117.605)
            key = await pg.locator('#legend').inner_text()
            check('average hour', ('No reading' if day == -128 else '11:00 AM') in key, key)
            if day == -128:
                check('missing is blank', color[-1] == 0, color)
            else:
                check('zero blue or west average', color[-1] and color != live_color and
                      (day or color[2] > color[0]), color)
            await read('off')
            check('off removes paint', await speed.is_disabled() and not await pixel(33, -117.6), day)
            await read('now')
            check('remembered', await pg.evaluate("JSON.parse(localStorage['sfc.state']).speedColor === true")
                  and await pixel(32.995, -117.605) == live_color, day)
            if day == -41:
                await pg.evaluate("""() => {
                  sfcT.layers.S.mode='temps'; sfcT.layers.S.ov='temp'; sfcT.layers.apply();
                }""")
                check('one field', await pg.evaluate("!sfcT.layers.on().includes('water')") and
                      'Temps' not in await pg.locator('#stamp').inner_text(), 'temperature hidden')
                await pg.evaluate("sfcT.hourBars.on(true)")
                await patient.until(pg, "!!sfcT.FC", 15000)
                await pg.evaluate("""() => {
                  const b = document.querySelector('#btnFc');
                  if (b && b.getAttribute('aria-expanded') !== 'true') b.click();
                  document.querySelector('#curDay').click();
                }""")
                await patient.until(pg, "!document.querySelector('#wbShelf').innerText.includes('Loading')", 9000)
                await pg.locator("#wbShelf [data-day='2026-12-12']").click(timeout=7500)
                await pg.wait_for_timeout(550)
                for stop in ('min', 'max'):
                    await pg.evaluate("""stop => {
                      const r = document.querySelector('#hrSlide');
                      r.value = r[stop]; r.dispatchEvent(new Event('input', {bubbles:true}));
                    }""", stop)
                    reading = await pg.evaluate("sfcT.layers.reading(32.938,-117.628).cur")
                    key = await pg.locator('.speedKey').inner_text()
                    if not reading or not reading["t"]:
                        raise AssertionError([errors, await pg.locator("#wbShelf").inner_text()])
                    stamp = dt.datetime.fromtimestamp(reading['t']/1000, dt.timezone.utc) - dt.timedelta(hours=8)
                    check('forecast ' + stop, reading['kind'] == 'fc' and stamp.strftime('%-I:%M %p') in key
                          and (await pixel(32.938, -117.628))[-1] > 0, [reading, key])
            await speed.evaluate("b => b.click()")
            if day == -41:
                check('water returns', await pg.evaluate("sfcT.layers.on().includes('water')"), 'temperature')
            check('back to arrows', not await pixel(33, -117.6), day)
            if day == -41:
                await read('day')
                await pg.clock.set_fixed_time(NOON + dt.timedelta(hours=5))
                await pg.evaluate('sfcT.layers.tick()')
                expired = await read(None)
                check('average expired while now is fresh', '24 h avg unavailable' in expired and ' kn' not in expired, expired)
            check('no page errors', not errors, errors)
            await ctx.close()
        await browser.close()
    if failed:
        raise SystemExit('Failed: ' + ', '.join(failed))


if __name__ == '__main__':
    asyncio.run(main())
