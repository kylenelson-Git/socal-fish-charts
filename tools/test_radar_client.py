"""Mobile radar overview, taps and cached arrows on either side of the six-hour cutoff.

Run via tools/run_gate.py --only test_radar_client.py, also with --minified.
All browser requests use the supplied web directory or are blocked.
"""
import datetime as dt
import json
import mimetypes
from pathlib import Path
import shutil
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ORIGIN = 'https://radar.invalid/'
# Native 6 km center in a populated 2 km neighborhood in the pinned fixture.
POINT = [33.16276, -117.6170606]
START = dt.datetime(2026, 12, 11, 19, 59, tzinfo=dt.timezone.utc)
STATE = dict(mode='gray', cur='now', curDepth=0, port=3, places=False, spots=False,
             counts=False, bait=False, mpa=False, legMini=False)

# Compare the actual visible canvases with a fresh render at the same coordinates.
# Never trigger a redraw in the test. The app must replace cached arrows itself.
TILES = """() => {
    const {map, curL} = sfcT;
    let count = 0, ink = false, stale = 0;
    for (const {current, coords, el} of Object.values(curL._tiles)) {
        if (!current || !el.isConnected || coords.z !== map.getZoom()) continue;
        const pixels = c => c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        const a = pixels(el), b = pixels(curL.createTile(coords));
        count++;
        if (a.some(v => v)) ink = true;
        if (a.some((v, i) => v !== b[i])) stale++;
    }
    return {count, ink, stale};
}"""


def scenario(browser, web, aging, zoom, source):
    feed = json.loads((web / 'data/currents.json').read_bytes())
    grids = {g['name']: g for g in feed['grids']}
    feed['grids'] = [grids['2 km']]
    if aging:
        feed['grids'].append(grids['6 km'])
        # Move one grid's original 17:00 UTC observation to 14:00 UTC.
        for field in ('nowEnd', 'nowStart', 'dayEnd', 'dayStart'):
            if field in grids[aging]:
                value = dt.datetime.fromisoformat(grids[aging][field].replace('Z', '+00:00'))
                grids[aging][field] = (value - dt.timedelta(hours=3)).strftime('%Y-%m-%dT%H:%MZ')

    def serve(route):
        url = route.request.url
        name = urlsplit(url).path.lstrip('/')
        if not url.startswith(ORIGIN) or '..' in name:
            return route.abort()
        if name == 'data/currents.json':
            return route.fulfill(json=feed)
        if name in ('data/baja.json', 'data/curfc.json') or not (web / name).is_file():
            return route.fulfill(status=404)
        return route.fulfill(path=web / name, content_type=mimetypes.guess_type(name)[0] or 'application/octet-stream')

    with browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True,
                             service_workers='block', timezone_id='America/Los_Angeles') as context:
        context.route('**/*', serve)
        context.add_init_script("""localStorage.setItem('sfc.test', '1');
            localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));
            localStorage.setItem('sfc.tipsSeen', '1');
            localStorage.setItem('sfc.bkNudge', String(Date.now()));
            localStorage.setItem('sfc.state', JSON.stringify(%s));""" % json.dumps(STATE))
        errors = []
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.clock.install(time=START)
        page.goto(ORIGIN + 'index.html#map', wait_until='domcontentloaded')
        page.wait_for_function("""() => document.body.dataset.ready === '1' &&
            window.sfcT?.map?.hasLayer(sfcT.curL) && !document.querySelector('#curBox').hidden""")
        context.set_offline(True)
        xy = page.evaluate("""([ll, z]) => {
            if (document.querySelector('#sheet').dataset.state !== 'closed') document.querySelector('#sheetClose').click();
            const m = sfcT.map.setView(ll, z, {animate:false});
            const p = m.latLngToContainerPoint(ll), r = m.getContainer().getBoundingClientRect();
            return [r.left + p.x, r.top + p.y];
        }""", [POINT, zoom])
        before = page.evaluate(TILES)
        assert before['ink'] and not before['stale'], (aging, zoom, before)
        page.touchscreen.tap(*xy)
        row = page.locator('#rdCur')
        row.wait_for(state='visible')
        assert 'HF radar' in row.text_content(), row.text_content()
        if aging:
            more = page.locator('#rdMore').element_handle()
            more.click()
            page.clock.fast_forward(90_000)
            after = page.evaluate(TILES)
            assert after['ink'] and not after['stale'], (aging, zoom, after)
            assert source in row.text_content(), (aging, row.text_content())
            assert more.get_attribute('aria-expanded') == 'true'

            # A newly delivered measurement replaces the aged grid while the
            # previous leader is held. No second tap or age timer should be needed.
            context.set_offline(False)
            grids[source]['reused'] = True
            grids[aging].update(dayStart='2026-12-10T18:00Z', dayEnd='2026-12-11T18:00Z')
            for hour, hours, label in [(18, 1, 'last hour'), (19, 2, 'last 2 h')]:
                # The second response changes the reading without changing priority.
                grids[aging].update(nowEnd=f'2026-12-11T{hour}:00Z', nowHours=hours)
                page.evaluate("() => document.querySelector('[data-refresh]').onclick()")
                assert page.evaluate("name => sfcT.C.G.find(g => g.name === name).nowHours", aging) == hours
                current = row.text_content()
                assert aging in current and label in current, ('replacement', aging, current)
                assert more.evaluate("el => el.isConnected && el.getAttribute('aria-expanded') === 'true'")
                fresh = page.evaluate(TILES)
                assert fresh['ink'] and not fresh['stale'], (aging, zoom, fresh)
            print(f"PASS open readout switches to {aging} and updates the next reading")
        assert not errors, errors
        print(f"PASS zoom {zoom}, " + (f"{aging} ages, showing {source}" if aging else "2 km only"))


if __name__ == '__main__':
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'web'
    with sync_playwright() as pw:
        executable = None if Path(pw.chromium.executable_path).is_file() else shutil.which('chromium')
        with pw.chromium.launch(executable_path=executable, args=['--disable-background-networking',
                '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND']) as chromium:
            scenario(chromium, root, None, 10, None)
            scenario(chromium, root, '6 km', 10, '2 km')
            scenario(chromium, root, '2 km', 12, '6 km')
