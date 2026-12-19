"""Mobile radar overview, taps and cached arrows on either side of the six-hour cutoff.

Run via tools/run_gate.py --only test_radar_client.py, also with --minified.
All browser requests use the supplied web directory or are blocked.
"""
import base64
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


def check_private_rows(page):
    page.locator('[data-pt=spots]').click()
    user = page.locator('#sdSpotFilter [data-source=user]')
    user.click()
    row = page.locator('#spotList [data-user-show]').element_handle()
    row.focus()
    # Reject a pending log read while the list is open, then finish an older
    # successful read. Neither response may leave the private row visible.
    page.evaluate('''() => {
        const fetchLog = sfcT.DB.all;
        const start = () => {
            let finish;
            sfcT.DB.all = () => new Promise((resolve, reject) => {
                finish = ok => ok ? resolve([]) : reject(new Error('storage unavailable'));
            });
            const pending = sfcT.loadCatches();
            sfcT.DB.all = fetchLog;
            return async ok => { finish(ok); await pending; };
        };
        window.older = start();
        window.latest = start();
    }''')
    assert row.evaluate('el => el.isConnected && document.activeElement === el')
    page.evaluate('() => window.latest(false)')
    assert not row.evaluate('el => el.isConnected')
    assert user.evaluate('el => document.activeElement === el')
    page.evaluate('() => window.older(true)')
    assert page.locator('#spotList').text_content() == ''
    assert 'unavailable' in page.locator('#spotsNote').text_content()
    page.evaluate('() => sfcT.loadCatches()')
    assert page.locator('#spotList [data-user-show]').count() == 1
    assert user.evaluate('el => document.activeElement === el')

    # Hide while unavailable. Recovery must respect Hide until the user opts back in.
    page.evaluate('() => sfcT.v036.failLog(true)')
    assert page.locator('#spotList').text_content() == ''
    page.evaluate("() => document.querySelector('#hideBtn').click()")
    page.evaluate('() => sfcT.loadCatches()')
    assert user.is_disabled() and not page.locator('#spotList [data-user-show]').count()
    assert 'Private fixture' not in page.locator('#spotList').text_content()
    page.evaluate("() => document.querySelector('#hideBtn').click()")
    assert user.is_enabled() and page.locator('#spotList [data-spot]').count()
    assert page.evaluate('sfcT.marks[0].name') == 'Private fixture'
    print('PASS delayed storage failure, out-of-order success, recovery, focus and Hide')


def check_spot_row(page, grids, chart):
    # At Avalon Bank these fixture vectors round to 0.3 kn (6 km) and 0.4 kn (2 km).
    # The held fine hour is newer. It wins once the unheld coarse hour expires.
    page.locator('[data-pt=spots]').click()
    button = page.locator('#spotList [data-spot=avalonb]').element_handle()
    button.focus()

    def check(speed, reused=False):
        text = button.evaluate("el => el.closest('li')?.textContent")
        assert text and f'{speed} kn' in text, text
        assert ('reused' in text) == reused and 'old reading' not in text, text
        assert button.evaluate('el => el.isConnected && document.activeElement === el')

    check('0.3')
    page.clock.fast_forward(90_000)
    check('0.4', reused=True)
    # The 209 has no direct fine reading. Do not substitute a neighboring cell.
    edge = page.locator('#spotList li').filter(has=page.locator('[data-spot=r209]')).text_content()
    assert '0.3 kn' in edge and 'old reading' in edge, edge

    # A different chart arrives before the observations. The old reading stays
    # labelled until they arrive, then updates without waiting for the forecast.
    chart['built'] = '2026-12-11T20:00Z'
    grids['6 km'].update(nowStart='2026-12-11T18:00Z', nowEnd='2026-12-11T20:00Z',
                         dayStart='2026-12-10T20:00Z', dayEnd='2026-12-11T20:00Z')
    page.evaluate('''() => {
        const fetch = window.fetch;
        window.fetch = (url, ...args) => {
            if (url === 'data/currents.json') return new Promise(done => {
                window.sendGrid = () => done(fetch(url, ...args));
            });
            if (url !== 'data/curfc.json' || !window.sendGrid) return fetch(url, ...args);
            window.fetch = fetch;
            return new Promise(done => {
                window.finishForecast = () => done(new Response(null, {status:404}));
            });
        };
        window.refreshDone = document.querySelector('[data-refresh]').onclick();
    }''')
    page.wait_for_function('() => !!window.sendGrid')
    assert page.evaluate('sfcT.D.built') == chart['built']
    check('0.4', reused=True)
    page.evaluate('() => window.sendGrid()')
    page.wait_for_function('() => !!window.finishForecast')
    check('0.3')
    page.evaluate('() => { window.finishForecast(); return window.refreshDone; }')
    check('0.3')
    button.click()
    card = page.locator('#rdCur').text_content().split(' · 24-h avg', 1)[0]
    assert '6 km' in card and '0.3 kn' in card and 'old reading' not in card, card
    print('PASS spot list, expiry, held labels, focus and delayed refresh match Show')


def check_baja_rows(page, web):
    """The independent model refreshes two southern rows without relabelling radar."""
    page.locator('[data-pt=spots]').click()
    points = {p['id']: p for p in json.loads((web / 'data/spots.json').read_bytes())['spots']}
    names = ['todossantos', 'sanmartin']
    buttons = [page.locator(f'#spotList [data-spot={name}]').element_handle() for name in names]
    buttons[0].focus()

    def check(model):
        for button in buttons:
            value = button.evaluate("el => el.closest('li').querySelector('[data-spot-current]').textContent")
            if model:
                assert '0.4 kn (model)' in value and 'old reading' not in value and 'reused' not in value, value
            else:
                assert not value, value
        assert buttons[0].evaluate('el => el.isConnected && document.activeElement === el')

    def deliver(serial, east=20, north=0, start=11):
        # Two frames of one uniform vector. Missing components use the producer's -128 sentinel.
        payload = dict(v=1, built=f'fixture-{serial}')
        if start is not None:
            packed = lambda v: 'i8:' + base64.b64encode(bytes([v % 256]) * 8).decode()
            payload['c'] = dict(nx=2, ny=2, n=2, step=6, h0=int(START.timestamp() // 86400) * 24 + start,
                                lat0=min(points[n]['lat'] for n in names) - .01,
                                lon0=min(points[n]['lon'] for n in names) - .01,
                                dlat=2, dlon=2, u=packed(east), v=packed(north))
        page.evaluate("""async b => {
            const fetch = window.fetch;
            window.fetch = (url, ...args) => url === 'data/baja.json' ?
                Promise.resolve(new Response(JSON.stringify(b))) : fetch(url, ...args);
            try { await sfcT.loadBaja(true); } finally { window.fetch = fetch; }
        }""", payload)

    check(False)
    deliver(1)
    check(True)
    # Model expiry and the coarse radar's six-hour cutoff both occur at 20:00 UTC.
    page.clock.fast_forward(90_000)
    check(False)
    deliver(2, start=20)
    check(True)
    radar = lambda name: page.locator(f'#spotList [data-spot={name}]').evaluate(
        "el => el.closest('li').querySelector('[data-spot-current]').textContent")
    assert 'old reading' in radar('r209') and 'reused' in radar('avalonb')
    deliver(3, north=-128, start=20)
    check(False)
    deliver(4, east=-128, start=20)
    check(False)
    page.evaluate('() => sfcT.lr.noCur()')
    # With no radar timer due, end this model at 20:03 UTC.
    deliver(5, start=11 + 3 / 60)
    check(True)
    assert not radar('avalonb')
    page.clock.fast_forward(210_000)
    check(False)
    deliver(6, start=20)
    check(True)
    buttons[0].click()
    card = page.locator('#rdCur')
    assert 'Navy' in card.text_content() and '0.4 kn' in card.text_content()
    deliver(7, start=None)
    assert '0.4 kn' not in card.text_content() and not radar('todossantos')
    # Reopen with neither source. The delayed model can add a missing line safely.
    buttons[0].evaluate('el => el.click()')
    assert card.count() == 0
    deliver(8, start=20)
    assert 'Navy' in card.text_content()
    card.evaluate("""el => { el.innerHTML = '<span class="mut">on land</span>'; }""")
    deliver(9, start=None)
    assert card.text_content() == 'on land'
    print('PASS Baja-only arrivals, missing pairs, independent expiry, held radar, focused Show and land warning')



def scenario(browser, web, aging, zoom, source, *, spots=False, privacy=False, baja=False):
    chart = json.loads((web / 'data/app.json').read_bytes()) if spots else None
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

    # The unheld 6 km reading leads for the first minute, even though the
    # reused 2 km reading is newer. At expiry the reused reading wins.
    if aging == '6 km':
        grids[source]['reused'] = True

    def serve(route):
        url = route.request.url
        name = urlsplit(url).path.lstrip('/')
        if not url.startswith(ORIGIN) or '..' in name:
            return route.abort()
        if spots and name == 'data/app.json':
            return route.fulfill(json=chart)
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
        if privacy:
            page.add_init_script('''localStorage.setItem('sfc.marks', JSON.stringify([
                {name:'Private fixture', lat:33.54, lon:-118.43, type:'pin', plan:false}
            ]));''')
        if privacy or spots or baja:
            page.goto(ORIGIN + 'index.html#plan', wait_until='domcontentloaded')
            page.wait_for_function("() => document.body.dataset.ready === '1' && window.sfcT?.C?.G?.length === 2")
            if privacy:
                check_private_rows(page)
            elif baja:
                check_baja_rows(page, web)
            else:
                check_spot_row(page, grids, chart)
            assert not errors, errors
            return
        page.goto(ORIGIN + 'index.html#map', wait_until='domcontentloaded')
        page.wait_for_function("""() => document.body.dataset.ready === '1' &&
            window.sfcT?.map?.hasLayer(sfcT.curL) && !document.querySelector('#curBox').hidden""")
        context.set_offline(True)
        page.evaluate("document.querySelector('#btnCross').click()")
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

        def reading():
            # A separate daily average can legitimately cite another grid.
            return row.text_content().split(' · 24-h avg', 1)[0]

        def crosshair(grid):
            # The center label must move with the tapped point, even without another pan.
            page.wait_for_function("name => document.querySelector('#hud').innerText.includes(name)", arg=grid, timeout=6000)
            label = page.locator('#hud')
            short = label.inner_text()
            for marker in ('old reading', 'reused'):
                assert (marker in short) == (marker in reading()), (short, reading())
            speed = 'slack' if 'Slack' in reading() else reading().split(' (')[0].split(' · ')[-1]
            assert speed in short, (short, reading())
            bounds = label.bounding_box()
            assert bounds and bounds['x'] >= 0 and bounds['x'] + bounds['width'] <= page.viewport_size['width'], bounds

        assert 'HF radar' in reading(), reading()
        if not aging:
            # A lone stream still needs an age warning on the open reading.
            assert 'old reading' not in reading()
            page.clock.fast_forward(3 * 3600_000 + 2 * 60_000)
            assert '2 km' in reading() and 'old reading' in reading()
            crosshair('2 km')
        if aging:
            first = aging if grids[source].get('reused') else source
            assert first in reading(), ('two recent hours', reading())
            crosshair(first)
            summary = page.locator('#curNote').text_content()
            assert '2 km to' in summary and '6 km to' in summary, summary
            more = page.locator('#rdMore').element_handle()
            more.click()
            page.clock.fast_forward(90_000)
            after = page.evaluate(TILES)
            assert after['ink'] and not after['stale'], (aging, zoom, after)
            assert source in reading(), (aging, reading())
            crosshair(source)
            assert ('reused' in reading()) == bool(grids[source].get('reused'))
            assert more.get_attribute('aria-expanded') == 'true'

            # A newly delivered measurement replaces the aged grid while the
            # previous leader is held. No second tap or age timer should be needed.
            context.set_offline(False)
            grids[source]['reused'] = True
            for hour, hours, label in [(18, 1, 'last hour'), (19, 2, 'last 2 h')]:
                # The second response changes the reading without changing priority.
                end = f'2026-12-11T{hour}:00Z'
                grids[aging].update(nowEnd=end, nowHours=hours, dayEnd=end, dayStart=f'2026-12-10T{hour}:00Z')
                if hour == 18:
                    # Hold just the forecast response. Check the actual map
                    # and the open reading while Refresh is still pending.
                    page.evaluate('''() => {
                        const fetch = window.fetch;
                        window.fetch = (url, ...args) => {
                            if (url !== 'data/curfc.json') return fetch(url, ...args);
                            window.fetch = fetch;
                            return new Promise(done => {
                                window.finishForecast = () => done(new Response(null, {status:404}));
                            });
                        };
                        window.refreshDone = document.querySelector('[data-refresh]').onclick();
                    }''')
                    page.wait_for_function("() => !!window.finishForecast")
                    assert aging in reading() and label in reading(), ('pending', reading())
                    pending = page.evaluate(TILES)
                    assert pending['ink'] and not pending['stale'], pending
                    page.evaluate("() => { window.finishForecast(); return window.refreshDone; }")
                else:
                    page.evaluate("() => document.querySelector('[data-refresh]').onclick()")
                assert page.evaluate("name => sfcT.C.G.find(g => g.name === name).nowHours", aging) == hours
                current = reading()
                assert aging in current and label in current, ('replacement', aging, current)
                assert more.evaluate("el => el.isConnected && el.getAttribute('aria-expanded') === 'true'")
                fresh = page.evaluate(TILES)
                assert fresh['ink'] and not fresh['stale'], (aging, zoom, fresh)
            # Without a download both hours eventually go stale. The newer
            # measurement and the expanded details must survive that boundary.
            context.set_offline(True)
            assert 'old reading' not in reading()
            page.clock.fast_forward(5 * 3600_000 + 60_000)
            for resume in (False, True):
                if resume:
                    page.evaluate("() => window.dispatchEvent(new Event('pageshow'))")
                text = reading()
                assert aging in text and 'old reading' in text, (aging, text)
                assert more.evaluate("el => el.isConnected && el.getAttribute('aria-expanded') === 'true'")
                aged = page.evaluate(TILES)
                assert aged['ink'] and not aged['stale'], (aging, zoom, aged)
            # At about 01:01 UTC both readings are old. Refresh the
            # newer one with a held copy, then keep both held into expiry.
            context.set_offline(False)
            grids[aging].update(held=True, nowEnd='2026-12-11T20:00Z',
                                dayStart='2026-12-10T20:00Z', dayEnd='2026-12-11T20:00Z')
            page.evaluate("() => document.querySelector('[data-refresh]').onclick()")
            text = reading()
            assert aging in text and 'reused' in text and 'old reading' not in text, text
            context.set_offline(True)
            page.clock.fast_forward(3600_000)
            text = reading()
            assert aging in text and 'reused' in text and 'old reading' in text, text
            assert more.evaluate("el => el.isConnected && el.getAttribute('aria-expanded') === 'true'")
            held = page.evaluate(TILES)
            assert held['ink'] and not held['stale'], held
            # The publisher can keep a verified newer reading when a
            # provider regresses. It has its own end time and provenance.
            context.set_offline(False)
            grids[source].update(nowEnd='2026-12-12T00:00Z', dayEnd='2026-12-12T00:00Z',
                                 dayStart='2026-12-11T00:00Z', keptNewer=True, freshEnd='2026-12-11T22:00Z')
            page.evaluate("() => document.querySelector('[data-refresh]').onclick()")
            text = reading()
            assert source in text and 'kept newer' in text and 'old reading' not in text, text
            notice = page.locator('#toast').text_content()
            assert '2 km to' in notice and '6 km to' in notice, notice
            if zoom == 10:
                # Only a distant coarse cell is available. Its presence must
                # not hide the nearshore detail across this whole viewport.
                g = grids['6 km']
                u, v = (base64.b64decode(g[k][3:]) for k in ('nu', 'nv'))
                cell = next(i for i in range(len(u)) if u[i] != 128 and v[i] != 128
                            and g['lon0'] + (i % g['nx']) * g['dlon'] < -119.5)
                for key, data in [('nu', u), ('nv', v)]:
                    masked = bytearray([128]) * len(data)
                    masked[cell] = data[cell]
                    g[key] = 'i8:' + base64.b64encode(masked).decode()
                g.update(cellsNow=1, held=False, nowEnd='2026-12-12T01:00Z',
                         dayStart='2026-12-11T01:00Z', dayEnd='2026-12-12T01:00Z')
                page.evaluate("() => document.querySelector('[data-refresh]').onclick()")
                sparse = page.evaluate(TILES)
                assert sparse['ink'] and not sparse['stale'], sparse
                assert '2 km' in reading() and 'kept newer' in reading()
            print(f"PASS open readout switches to {aging}, then ages with both readings held")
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
            scenario(chromium, root, '6 km', 10, '2 km', spots=True)
            scenario(chromium, root, '6 km', 10, '2 km', privacy=True)
            scenario(chromium, root, '6 km', 10, '2 km', baja=True)
