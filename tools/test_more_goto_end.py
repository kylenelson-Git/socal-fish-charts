"""Exercise Go To confirmation and Undo with an offline chart and synthetic GPS.

Run with python tools/test_more_goto_end.py using Playwright's Chromium.
"""

import asyncio
import base64
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

ORIGIN = 'https://navigation.invalid/'
NOW = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
POSITION = (33.4445, -117.699)
DESTINATION = (33.4115, -117.692)
REPLACEMENT = (33.38, -117.72)
REEF = 'Example Reef'

SHELL = '''
index.html boot.js app.js app.css home.js home.css fish.js fish.css
logpage.js logpage.css friends.js friends.css pages.js native.js
vendor/leaflet.js vendor/leaflet.css depth.js depthwork.js relief.js drift.js woodcut.css
'''.split()
CONTENT_TYPES = {
    '.css': 'text/css', '.html': 'text/html',
    '.js': 'application/javascript', '.json': 'application/json',
}
BROWSER_ARGS = [
    '--disable-background-networking', '--disable-component-update',
    '--disable-sync', '--disable-quic', '--dns-prefetch-disable',
    '--host-resolver-rules=MAP * ~NOTFOUND', '--no-proxy-server',
    '--disable-features=PreconnectToSearch,MediaRouter',
    '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
]
GPS = """
(() => {
    const watches = new Map();
    let id = 0;
    let last;
    const gps = {
        watchPosition(callback) {
            const key = ++id;
            watches.set(key, callback);
            if (last) setTimeout(() => watches.get(key)?.(last), 0);
            return key;
        },
        clearWatch(key) { watches.delete(key); },
        getCurrentPosition(callback, error) {
            setTimeout(() => last ? callback(last) : error?.({ code: 2 }), 0);
        },
    };
    Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => gps });
    window.testLocationWatches = () => [...watches.keys()];
    window.testPosition = ([latitude, longitude]) => {
        last = {
            coords: { latitude, longitude, accuracy: 6, heading: 170, speed: 5 },
            timestamp: Date.now(),
        };
        for (const callback of watches.values()) callback(last);
    };
    for (const key of ['WebSocket', 'WebTransport', 'RTCPeerConnection',
                       'webkitRTCPeerConnection', 'EventSource']) {
        Object.defineProperty(window, key, { value: undefined });
    }
})();
"""


def offline_assets(web):
    assets = {name: (web / name).read_bytes() for name in SHELL}
    built = NOW.replace(minute=0)
    day = built.date().isoformat()
    grid = dict(lat0=31, lon0=-120, res=.25, nx=21, ny=21)
    points = grid['nx'] * grid['ny']

    def packed(encoding, value):
        return encoding + ':' + base64.b64encode(bytes([value]) * points).decode('ascii')

    chart = dict(
        built=built.isoformat(), grid=grid, temp=packed('t8', 113),
        depth=packed('u8', 64), range=[65, 68],
        land=[[-116, 34], [-116, 35], [-115, 35], [-115, 34]],
        rings=[], iso=[], contFm=[], brk=[], buoys=[],
        headline=dict(h1='Example chart', lede='Synthetic conditions', buoyEnd='12:00'),
        stats=dict(fromSharp=day), days=[day], sdays=[day], heads=[],
    )
    wind = dict(**grid, built=built.isoformat(),
                t=[(built + timedelta(hours=hour)).isoformat() for hour in range(48)])
    for key, value in zip('sgwrdxpq', [7, 9, 3, 0, 40, 0, 10, 40]):
        wind[key] = [chr(35 + value) * points] * len(wind['t'])
    ports = [dict(n=f'Example Port {i}', lat=33.5 + i * .01, lon=-117.61)
             for i in range(3)]
    data = dict(app=chart, wind=wind, spots=dict(spots=[], ports=ports, boundary=[]),
                mpa=dict(areas=[]), blocks=dict(blocks=[]),
                structure=dict(items=[]), pipes=dict(pipes=[]))
    assets.update({f'data/{name}.json': json.dumps(value).encode('utf8')
                   for name, value in data.items()})
    return assets


async def advance(page, milliseconds):
    await page.clock.run_for(milliseconds)
    await asyncio.sleep(.025)


@asynccontextmanager
async def chart_page(browser, assets, page_errors):
    async def serve(route):
        request = route.request
        path = urlsplit(request.url).path.lstrip('/')
        if request.method == 'GET' and request.url.startswith(ORIGIN) and path in assets:
            await route.fulfill(body=assets[path], content_type=CONTENT_TYPES[Path(path).suffix])
        else:
            await route.abort()

    async def deny_socket(socket):
        await socket.close()

    context = await browser.new_context(
        viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True,
        timezone_id='America/Los_Angeles', reduced_motion='reduce',
        offline=True, service_workers='block', permissions=[], accept_downloads=False,
    )
    try:
        await context.route('**/*', serve)
        await context.route_web_socket('**/*', deny_socket)
        state = {
            'sfc.test': '1', 'sfc.portSet': '1', 'sfc.tipsSeen': '1',
            'sfc.state': json.dumps({'port': 2, 'mode': 'temps', 'navDash': True}),
        }
        await context.add_init_script(GPS + f"""
            for (const [key, value] of Object.entries({json.dumps(state)})) {{
                localStorage.setItem(key, value);
            }}
        """)
        page = await context.new_page()
        page.set_default_timeout(6000)
        page.on('pageerror', lambda error: page_errors.append(str(error)))
        await page.clock.install(time=NOW)
        await page.clock.pause_at(NOW + timedelta(minutes=1))
        # Opening gets a minute of the machine's time: on a crowded GitHub machine the page took over 6 seconds to arrive (Dec 29, 2026,
        # run 52678942173) and the test stopped before it began. The page's own clock still gets 8 seconds and no more, and the
        # 6 seconds for every step after this one stay.
        await page.goto(ORIGIN + 'index.html#map', wait_until='domcontentloaded', timeout=60000)
        for step in range(320):
            if await page.evaluate("document.body.dataset.ready === '1' && !!window.sfcT?.layers?.ready()"):
                break
            if step < 80:
                await advance(page, 100)
            else:
                await asyncio.sleep(.25)   # the page's 8 seconds are used up: now only the machine gets time, a minute at most
        else:
            raise RuntimeError('The synthetic chart did not load')
        await advance(page, 400)
        await page.evaluate('window.testPosition', POSITION)
        yield page
    finally:
        await context.close()


async def click(page, selector):
    await page.locator(selector).evaluate('(element) => element.click()')


async def open_catalog(page, destination, name):
    await page.evaluate(
        'spot => window.sfcT.short.open(spot)',
        dict(lat=destination[0], lon=destination[1], s=name, n=name, id='example-reef'),
    )


async def go_to(page, destination, name=None):
    if name:
        await open_catalog(page, destination, name)
    else:
        await page.evaluate(
            'point => void sfcT.map.fire("click", { latlng: L.latLng(point) })',
            destination,
        )
    await advance(page, 700)
    await click(page, '#goIt')


async def confirm_end(page, check):
    await go_to(page, DESTINATION)
    ask = page.locator('#navAsk')
    await click(page, '#navEnd')
    dialog = page.get_by_role('alertdialog', name='End navigation?', exact=True)
    check('end_dialog_has_an_accessible_question', await dialog.count() == 1)

    await advance(page, 600)
    await click(page, '#navAskQ')
    check('tapping_the_question_keeps_it_open', await ask.is_visible())

    await click(page, '#navEnd')
    await page.evaluate("""() => {
        window.testEscapes = 0;
        document.addEventListener('keydown', event => {
            if (event.key === 'Escape') window.testEscapes++;
        });
    }""")
    await page.keyboard.press('Escape')
    check('escape_stays_with_the_open_prompt',
          await ask.is_hidden() and await page.evaluate('window.testEscapes') == 0)

    await click(page, '#navEnd')
    await page.evaluate("window.testEscapes = 0; location.hash = '#log'")
    await advance(page, 700)
    if not await ask.evaluate('(element) => !element.hidden && element.inert'):
        raise RuntimeError('The Log book did not cover the confirmation prompt')
    await page.keyboard.press('Escape')
    delivered = await page.evaluate('window.testEscapes')
    await page.evaluate("location.hash = '#map'")
    await advance(page, 700)
    check('a_covered_prompt_leaves_escape_to_the_page',
          delivered == 1 and await ask.is_visible())


async def end_cleanup(page, check):
    earlier_watches = set(await page.evaluate('window.testLocationWatches()'))
    await go_to(page, DESTINATION)
    course_watches = set(await page.evaluate('window.testLocationWatches()')) - earlier_watches
    has_marker = await page.evaluate("""point => {
        sfcT.map.eachLayer(layer => {
            if (layer instanceof L.CircleMarker && layer.options.pane === 'marks'
                && layer.getLatLng().equals(point)) window.testDestinationMarker = layer;
        });
        return !!window.testDestinationMarker;
    }""", DESTINATION)
    if not course_watches or not has_marker:
        raise RuntimeError('The course did not start a location watch and place a marker')
    await click(page, '#navEnd')
    await advance(page, 600)
    await click(page, '#navAskDo')
    check('ending_removes_the_destination_marker',
          await page.evaluate('!sfcT.map.hasLayer(window.testDestinationMarker)'))
    remaining = await page.evaluate('window.testLocationWatches()')
    check('ending_releases_the_course_location_watch', course_watches.isdisjoint(remaining))


async def undo_change(page, check):
    await go_to(page, DESTINATION, REEF)
    if await page.locator('#navName').text_content() != REEF:
        raise RuntimeError('The named destination was not selected')
    await go_to(page, REPLACEMENT)
    check('changing_course_focuses_ok', await page.evaluate('document.activeElement.id') == 'navAskNo')
    await advance(page, 1100)
    await click(page, '#navAskDo')
    check('undo_restores_the_destination_name', await page.locator('#navName').text_content() == REEF)

    await go_to(page, REPLACEMENT)
    await advance(page, 9000)
    check('undo_is_still_available_after_nine_seconds',
          await page.locator('#navAskDo').is_visible())


async def change_latitude(page, check):
    async def destination():
        return await page.evaluate("""() => {
            const course = JSON.parse(localStorage.getItem('sfc.navTo'));
            return course && [course.lat, course.lon];
        }""")

    await go_to(page, DESTINATION)
    north_south = (REPLACEMENT[0], DESTINATION[1])
    await go_to(page, north_south)
    undo = page.locator('#navAskDo')
    offered = await undo.is_visible() and await undo.text_content() == 'Undo'
    changed = await destination()
    await advance(page, 1100)
    await click(page, '#navAskDo')
    check('latitude_only_change_offers_undo',
          offered and changed == list(north_south) and await destination() == list(DESTINATION))


async def touch_undo(page, check):
    await go_to(page, DESTINATION, REEF)
    await go_to(page, REPLACEMENT)
    await advance(page, 1100)
    name = page.locator('#navName')
    undo = page.get_by_role('button', name='Undo', exact=True)
    bounds = await undo.bounding_box()
    if not bounds or await name.text_content() == REEF:
        raise RuntimeError('Expected a different destination with Undo available')
    # Tap the screen at the button center so the browser chooses the hit target.
    await page.touchscreen.tap(bounds['x'] + bounds['width'] / 2,
                               bounds['y'] + bounds['height'] / 2)
    check('touching_undo_restores_the_named_destination',
          await name.text_content() == REEF and await page.locator('#navAsk').is_hidden())


async def change_from_full_map(page, check):
    await go_to(page, DESTINATION)
    await click(page, '#navFull')
    check('full_map_hides_steering_and_shows_back',
          await page.locator('#navbar').is_hidden() and await page.locator('#navBack').is_visible())
    await go_to(page, (DESTINATION[0], REPLACEMENT[1]))
    undo = page.locator('#navAskDo')
    check('changing_one_coordinate_offers_undo',
          await undo.is_visible() and await undo.text_content() == 'Undo')
    check('a_new_course_shows_the_steering_panel',
          await page.locator('#navbar').is_visible() and await page.locator('#navBack').is_hidden())


CLEAR_MAP = dict(areas=[dict(
    name="Invented Outer Reserve", type="Reserve", noTake=True, rule="No fishing.",
    rings=[[[31.49, -118.76], [31.49, -118.74], [31.51, -118.74],
            [31.51, -118.76], [31.49, -118.76]]],
)])
CLOSED_MAP = dict(areas=[dict(
    name="Invented Reef Reserve", type="Reserve", noTake=True, rule="No fishing.",
    rings=[[[33.40, -117.70], [33.40, -117.68], [33.42, -117.68],
            [33.42, -117.70], [33.40, -117.70]]],
)])
MISSING_NOTE = "The reserve map hasn’t loaded, so this spot isn’t checked against the reserves."


def with_reserve(assets, data):
    return {**assets, 'data/mpa.json': json.dumps(data).encode('utf8')}


async def wait_for_reserve(page, data):
    # Advance the paused clock until the app has consumed the intended polygon.
    for _ in range(40):
        if await page.evaluate('sfcT.labels.areas()') == [data['areas'][0]['rings']]:
            return
        await advance(page, 100)
    raise RuntimeError("The expected synthetic reserve did not load")


async def blocked_catalog(page, check, reason):
    await open_catalog(page, DESTINATION, REEF)
    await advance(page, 700)
    card = page.locator('#readout')
    check(reason + '_catalog_card', await card.is_visible() and
          await card.locator('#rdName b').text_content() == REEF)
    check(reason + '_catalog_no_directions',
          await card.locator('#goIt, #routeIt').count() == 0)
    notes = await card.locator('.mparow:visible').all_inner_texts()
    message = ' '.join(' '.join(notes).split())
    expected = 'Inside Invented Reef Reserve: No fishing.' if reason == 'closed' else MISSING_NOTE
    check(reason + '_catalog_explains_block', expected in message)


async def own_mark(page, check, available):
    # Same position as the blocked catalog card. Use the saved mark representation.
    mark = dict(id='mtest140', type='pin', name='Invented Buoy',
                lat=DESTINATION[0], lon=DESTINATION[1], t=NOW.isoformat())
    await page.evaluate('m => sfcT.as.mark(m)', mark)
    await page.evaluate("""id => {
        const m = sfcT.marks.find(item => item.id === id);
        sfcT.short.tap(m.lat, m.lon, sfcT.short.mark(m));
    }""", mark['id'])
    await advance(page, 700)
    card = page.locator('#readout')
    notes = await card.locator('.mparow:visible').all_inner_texts()
    check('own_mark_named_' + str(available), await card.locator('#rdName b').text_content() == mark['name'])
    if not available:
        check('own_mark_still_warns_without_map', MISSING_NOTE in ' '.join(' '.join(notes).split()))
        check('own_mark_can_route_without_map', await card.locator('#routeIt:enabled').count() == 1)
    go = card.locator('#goIt')
    ready = (await card.locator('#rdName b').text_content() == mark['name']
             and await go.is_visible() and await go.is_enabled())
    check('own_mark_can_go_after_clear_check' if available else 'own_mark_can_go_without_map', ready)
    if not ready:
        return
    await click(page, '#readout #goIt')
    await advance(page, 300)
    course = await page.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
    check('own_mark_started_named_course_after_clear_check' if available else 'own_mark_started_named_course_without_map',
          await page.locator('#navName').text_content() == mark['name'] and
          course and (course['lat'], course['lon']) == DESTINATION)


async def reserve_mark(page, check, source, action, missing=False):
    # A mooring can be inside a no-fishing reserve. Exercise the actual two entry points.
    mark = dict(id='mtest141', type='pin', name='Test Mooring',
                lat=DESTINATION[0], lon=DESTINATION[1], t=NOW.isoformat())
    await page.evaluate('m => sfcT.as.mark(m)', mark)
    await advance(page, 500)
    if source == 'pin':
        await page.evaluate('p => void sfcT.map.setView(p, 13, {animate:false})', DESTINATION)
        await advance(page, 500)
        await page.locator('.mk.pin').tap()
    else:
        for selector in ('#brandHome', '#tiles [data-go=log]', '#hlogTabs [data-lt=spots]',
                         '#hlogSpots button[data-go="0"]'):
            await page.locator(selector).tap()
            await advance(page, 400)
    await advance(page, 700)
    card = page.locator('#readout')
    label = f'reserve_mark_{source}_{action}'
    if missing:
        label += '_unchecked'
    expected = MISSING_NOTE if missing else 'Inside Invented Reef Reserve: No fishing.'
    notes = await card.locator('.mparow:visible').all_inner_texts()
    check(label + '_warns', await card.is_visible() and
          await card.locator('#rdName b').all_text_contents() == [mark['name']] and
          expected in ' '.join(' '.join(notes).split()))
    # The brief card offers Go to directly. Route here is under More.
    if action == 'route' and await card.locator('#rdMore').is_visible():
        await card.locator('#rdMore').tap()
        await advance(page, 350)
    ready = (await card.locator('#goIt:visible:enabled').count() == 1 and
             await card.locator('#routeIt:enabled').count() == 1)
    check(label + '_both_directions', ready)
    if not ready:
        return
    await card.locator('#goIt' if action == 'go' else '#routeIt').tap()
    await advance(page, 500)
    if action == 'go':
        course = await page.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
        check(label + '_named_course', course and (course['lat'], course['lon']) == DESTINATION
              and await page.locator('#navName').text_content() == mark['name'])
    else:
        stops = await page.evaluate('sfcT.labels.route()')
        check(label + '_last_stop', stops and tuple(stops[-1]) == DESTINATION)


async def repeated_target(page, case, check):
    await wait_for_reserve(page, CLEAR_MAP)
    go = page.locator('#hpage #spotList [data-nav=bravo]')
    undo = page.locator('#navAsk.undo #navAskDo')
    for selector in ('#brandHome', '#tiles [data-go=plan]', '#hpage [data-pt=spots]',
                     '#hpage #spotList [data-nav=alpha]'):
        await page.locator(selector).tap()
        await advance(page, 400)

    async def state(label, target, card, elapsed=None):
        # Back covers the pending card without dismissing it.
        data = await page.evaluate("""() => {
            const el = id => document.getElementById(id), box = el('navAsk');
            return {now: performance.now(), section: document.body.dataset.sec,
                course: JSON.parse(localStorage.getItem('sfc.navTo')),
                name: el('navName').checkVisibility() && el('navName').textContent.trim(),
                hidden: box.hidden, inert: box.inert, visible: box.checkVisibility(),
                undo: box.classList.contains('undo'), caption: el('navAskQ').textContent.trim()};
        }""")
        course = data['course'] or {}
        covered = card == 'covered'
        name, point = target
        ok = ((course.get('name'), course.get('lat'), course.get('lon')) == (name, *point)
              and (elapsed is None or data['now'] - start == elapsed)
              and data['section'] == ('plan' if covered else 'map')
              and (covered or data['name'] == name)
              and data['hidden'] == (card == 'gone') and data['inert'] == covered
              and data['visible'] == (card == 'shown')
              and (card == 'gone' or (data['undo'] and data['caption'] == 'Changed to ' + name)))
        if card == 'shown':
            ok = ok and await undo.is_visible() and await undo.inner_text() == 'Undo'
        check(f'repeat_{case}_{label}', ok)
        return course

    a, b = (REEF, DESTINATION), ('Test Bank B', REPLACEMENT)
    original = await state('first_course', a, 'gone')
    await page.go_back()
    await go.wait_for(state='visible')
    start = await page.evaluate('performance.now()')
    await go.tap()
    await state('changed', b, 'shown', 0)
    repeat = 500 if case == 'guard' else 8000
    await advance(page, repeat)
    await page.go_back()
    await go.wait_for(state='visible')
    await state('back', b, 'covered', repeat)
    if case == 'guard':
        await go.press('Enter')
        check('repeat_keyboard_focus_on_ok', await page.evaluate("document.activeElement.id === 'navAskNo'"))
    else:
        await go.tap()
    await state('same_target', b, 'shown', repeat)

    if case == 'expiry':
        await advance(page, 9999 - repeat)
        await state('still_available', b, 'shown', 9999)
        await advance(page, 1)
        await state('original_deadline', b, 'gone', 10000)
        return
    if case == 'guard':
        await advance(page, 999 - repeat)
        await undo.tap()
        await state('early_tap_ignored', b, 'shown', 999)
        await advance(page, 1)
        await undo.press('Enter')  # Avoid a double-tap gesture at the boundary.
        when = 1000
    else:
        when = 9200  # Past even a restarted guard, still inside the original deadline.
        await advance(page, when - repeat)
        await state('before_undo', b, 'shown', when)
        await undo.tap()
    restored = await state('restored', a, 'gone', when)
    # Undo starts a fresh navigation session so late callbacks can't change it.
    before_id, after_id = original.pop('courseId', None), restored.pop('courseId', None)
    check(f'repeat_{case}_new_session', bool(before_id and after_id and before_id != after_id))
    check(f'repeat_{case}_original_course', restored == original)


async def main():
    assets = offline_assets(Path(__file__).resolve().parents[1] / 'web')
    results, page_errors = [], []

    def check(name, condition):
        results.append(bool(condition))
        print(f"{'PASS' if condition else 'FAIL'} {name}", flush=True)

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(args=BROWSER_ARGS)
        try:
            # Only the two named-reef Undo scenarios need a checked, clear map.
            clear = with_reserve(assets, CLEAR_MAP)
            for scenario in (confirm_end, end_cleanup, undo_change, change_from_full_map,
                             change_latitude, touch_undo):
                named = scenario in (undo_change, touch_undo)
                async with chart_page(browser, clear if named else assets, page_errors) as page:
                    if named:
                        await wait_for_reserve(page, CLEAR_MAP)
                    await scenario(page, check)

            # Missing requests are aborted by serve. An empty response is a separate case.
            missing = {k: v for k, v in assets.items() if k != 'data/mpa.json'}
            closed = with_reserve(assets, CLOSED_MAP)
            for reason, files in (('missing', missing), ('empty', assets), ('closed', closed)):
                async with chart_page(browser, files, page_errors) as page:
                    if reason == 'closed':
                        await wait_for_reserve(page, CLOSED_MAP)
                    await blocked_catalog(page, check, reason)
            async with chart_page(browser, missing, page_errors) as page:
                await own_mark(page, check, False)
            async with chart_page(browser, clear, page_errors) as page:
                await wait_for_reserve(page, CLEAR_MAP)
                await own_mark(page, check, True)

            for source in ('pin', 'list'):
                for action in ('go', 'route'):
                    async with chart_page(browser, closed, page_errors) as page:
                        await wait_for_reserve(page, CLOSED_MAP)
                        await reserve_mark(page, check, source, action)

            for action in ('go', 'route'):
                async with chart_page(browser, missing, page_errors) as page:
                    await reserve_mark(page, check, 'list', action, missing=True)

            catalog = json.loads(clear['data/spots.json'])
            catalog.update(boundary=[[32, -117], [32, -120]], spots=[
                dict(id='alpha', n=REEF, s=REEF, lat=DESTINATION[0], lon=DESTINATION[1]),
                dict(id='bravo', n='Test Bank B', s='Test Bank B', lat=REPLACEMENT[0], lon=REPLACEMENT[1]),
            ])
            repeated = {**clear, 'data/spots.json': json.dumps(catalog).encode('utf8')}
            for case in ('guard', 'expiry', 'callback'):
                try:
                    async with chart_page(browser, repeated, page_errors) as page:
                        await repeated_target(page, case, check)
                except Exception as exc:
                    check(f'repeat_{case}_ran', False)
                    print(repr(exc), flush=True)
        finally:
            await browser.close()
    check('no_page_errors', not page_errors)
    for error in page_errors:
        print(error)
    failed = results.count(False)
    print(f'{results.count(True)} passed, {failed} failed')
    return int(bool(failed))


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
