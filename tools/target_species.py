"""Layers' Target species switch. Run directly for a phone check with synthetic settings and no network."""
import asyncio
import os
from pathlib import Path
import re
import shutil
from urllib.parse import urlsplit


def targets_on(source):
    source, count = re.subn(r'\btargetSpecies:\s*(?:false|true|![01])\b', 'targetSpecies:true', source, count=1)
    assert count == 1, "Expected the Target species switch"
    return source


async def enable_targets(page):
    """Exercise the optional fish buttons in the existing preset tests, including minified builds."""
    async def enable(route):
        response = await route.fetch()
        await route.fulfill(response=response, body=targets_on(await response.text()))
    await page.route(re.compile(r"/app\.js(?:\?.*)?$"), enable)


async def check():
    from playwright.async_api import async_playwright
    web = Path(os.environ.get('LAYERS_WEB') or Path(__file__).resolve().parents[1] / 'web')
    origin = 'https://layers.test'
    enabled = False
    errors = []

    async def serve(route):
        url = urlsplit(route.request.url)
        if url.hostname != 'layers.test':
            return await route.abort()
        if url.path == '/data/spots.json':
            return await route.fulfill(json={'ports': [{'n': 'Test', 'lat': 33, 'lon': -118}], 'spots': []})
        path = web / url.path.lstrip('/')
        if path.suffix not in {'.js', '.html', '.css', '.woff2', '.svg'} or not path.is_file():
            return await route.fulfill(status=404)
        if enabled and path.name == 'app.js':
            return await route.fulfill(content_type='application/javascript', body=targets_on(path.read_text()))
        await route.fulfill(path=path)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=shutil.which('chromium'))
        pg = await browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, device_scale_factor=2,
                                    service_workers='block')
        pg.on('pageerror', lambda e: errors.append(str(e)))
        await pg.route('**/*', serve)
        await pg.add_init_script('''localStorage.setItem('sfc.test','1'); localStorage.setItem('sfc.portSet','1');
            if (sessionStorage.seed) { localStorage.setItem('sfc.state', sessionStorage.seed); delete sessionStorage.seed; }''')

        async def load(state=None, on=False):
            nonlocal enabled
            enabled = on
            if state is not None:
                await pg.evaluate("s => sessionStorage.setItem('seed', JSON.stringify(s))", state)
            if pg.url == 'about:blank':
                await pg.goto(origin + '/index.html#map', wait_until='domcontentloaded')
            else:
                await pg.reload(wait_until='domcontentloaded')   # goto with the same #map can stay in the old document
            await pg.wait_for_function("() => (window.sfcT && document.querySelector('#planFish option'))")
            assert not errors, errors
            return await pg.evaluate("sfcT.S")

        await load()
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()")
        if shot := os.environ.get("LAYERS_SHOT"):
            await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'")
            await pg.wait_for_selector('#home', state='hidden')
            await pg.wait_for_selector('#setCard', state='hidden')
            await pg.screenshot(path=shot, animations='disabled')
        assert await pg.locator('#presets button:visible').evaluate_all("bs => bs.map(b => b.dataset.preset)") == [
            'rocks', 'offshore', 'chart'], "Only Quick views should be offered in Layers"
        assert not await pg.get_by_role('heading', name='Target species').count()
        assert await pg.evaluate('''html => new DOMParser().parseFromString(html, "text/html")
            .querySelector('[data-preset=bluefin]').closest('[hidden]') !== null''', (web / 'index.html').read_text())
        assert await pg.locator('#planFish option[value="Bluefin tuna"]').count()
        await pg.evaluate("document.querySelector('#btnCatch').click()")
        assert await pg.locator('#lfSpecies button[data-s="Bluefin tuna"]').count()

        custom = dict(planFish='Halibut', spots=False, btype=False, hard=True, speed=13, breaks=False)
        blue = dict(custom, preset='bluefin', mode='temps', under='sat', tMin=58, tMax=68,
                    mq={'t': [58, 68], 'b': True}, contrast=1.2, chartOp=.15, ovOp=.85, cur='now', stretch=False)
        s = await load(blue)
        assert not s['preset'] and not s['tBand'] and s.get('mq') == {'b': True}, s
        assert (s['tMin'], s['tMax'], s['stretch'], s['cur'], s['under']) == (61, 67, True, 'off', 'sat')
        assert all(s[k] == v for k, v in custom.items())
        assert not await pg.locator('#tip').text_content()
        await pg.evaluate("document.querySelector('[data-preset=yellowtail]')?.click()")
        assert not await pg.evaluate('sfcT.S.preset')
        assert not (await load())['preset']
        s = await load(on=True)
        assert s['preset'] == 'bluefin' and s['mq'] == blue['mq'] and s['under'] == 'sat'
        assert await pg.locator('#presets [data-preset=bluefin].on').count()
        assert '58–68°F' in await pg.locator('#tip').text_content()

        await pg.evaluate("document.querySelector('[data-preset=rockfish]').click()")
        s = await load()
        assert not s['preset'] and not s['dBand'] and s['mode'] == 'temps' and s['dMax'] == 80
        assert not await pg.locator('#tip').text_content()
        for view, mode in [('rocks', 'gray'), ('offshore', 'temps'), ('chart', 'chart')]:
            await pg.evaluate("v => document.querySelector('[data-preset=' + v + ']').click()", view)
            assert await pg.evaluate('[sfcT.S.preset, sfcT.S.mode]') == [view, mode]
        assert (await load(on=True))['preset'] == 'chart'

        manual = dict(custom, dBand=True, dMin=100, dMax=600, mq={'t': [58, 68]}, cur='now')
        s = await load(manual)
        assert all(s[k] == v for k, v in manual.items())
        await load(on=True)
        await pg.evaluate("document.querySelector('[data-preset=yellowtail]').click()")
        s = await load()
        assert not s['preset'] and all(s[k] == v for k, v in manual.items()), s
        await pg.evaluate("document.querySelector('#lSpots').click()")
        s = await load(on=True)
        assert s['preset'] == 'yellowtail' and s['dMin'] == 150 and s['spots']

        old_blue = dict(preset='bluefin', tBand=True, tMin=61, tMax=67)
        s = await load(old_blue)
        assert not s['preset'] and not s['tBand'] and not s.get('mq')
        assert (await load(on=True))['mq']['t'] == [58, 68]
        for pair in ([61, 67], [62, 66]):
            legacy = dict(old_blue, tBand=False, mq={'t': pair, 'b': True})
            s = await load(legacy)
            assert s['mq'] == ({'b': True} if pair == [61, 67] else legacy['mq'])
            s = await load(on=True)
            assert s['mq'] == ({'t': [58, 68], 'b': True} if pair == [61, 67] else legacy['mq'])
        typed = dict(blue, mq={'t': [61, 67], 'b': True})
        assert (await load(typed))['mq'] == typed['mq']
        assert (await load(on=True))['mq'] == typed['mq']
        await load(old_blue)
        await pg.evaluate("sfcT.maps.pick({t: [62, 65], d: [60, 300]})")
        s = await load(on=True)
        assert not s['preset'] and s['mq'] == {'t': [62, 65], 'd': [60, 300]}, s
        await load(dict(preset='rockfish', dBand=True, dMin=300, dMax=600, mode='gray'))
        await pg.evaluate('''document.querySelector('#dQuick [data-r="60,150"]').click()''')
        s = await load(on=True)
        assert not s['preset'] and s['dBand'] and (s['dMin'], s['dMax']) == (60, 150), s
        # The second fish doesn't write all the first one's fields. Switch both ways, with
        # independent depth, current and water choices, and a manual edit between picks.
        initial = dict(dBand=True, dMin=60, dMax=150, cur='off', stretch=True, ovOp=.72,
                       breaks=True, under='sat', mq={'d': [60, 300]})
        for first, last in [('rockfish', 'bluefin'), ('bluefin', 'rockfish')]:
            await load(initial, on=True)
            await pg.evaluate("p => document.querySelector('[data-preset=' + p + ']').click()", first)
            await pg.evaluate("document.querySelector('#lBreaks').click()")
            await pg.evaluate("p => document.querySelector('[data-preset=' + p + ']').click()", last)
            assert await pg.evaluate("sfcT.S.preset") == last
            s = await load()
            expected = dict(initial, breaks=False, preset=None)
            assert all(s[k] == v for k, v in expected.items()), (first, last, s)
            assert (await load(on=True))['preset'] == last
        for fish, temps in [('bluefin', False), ('rockfish', True)]:
            await load(dict(mode='wind', under='chart', temps=temps), on=True)
            await pg.evaluate("p => document.querySelector('[data-preset=' + p + ']').click()", fish)
            s = await load()
            assert (s['mode'], s['under'], s['temps']) == ('wind', 'chart', temps), s
        assert not errors, errors
        await browser.close()
        print("PASS Layers defaults, saved fish, re-enable, Quick views, Plan, Log and independent settings")


if __name__ == '__main__':
    asyncio.run(check())
