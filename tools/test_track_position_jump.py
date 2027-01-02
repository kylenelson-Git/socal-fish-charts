"""Track and Go To receive the same invented fixes, in either callback order."""
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from map_waits import until
from test_late_history import BASE, WEB, serve


def local(route):
    url = urlsplit(route.request.url)
    if url.netloc == urlsplit(BASE).netloc and url.path == '/data/mpa.json':
        return route.fulfill(json={'areas': []})
    if url.netloc != urlsplit(BASE).netloc or url.path != '/app.js':
        return serve(route)
    source = (WEB / 'app.js').read_text(encoding='utf8').rsplit('})();', 1)[0]
    source += """
      window.jumpTest = {
        start() { startTrack(); startNav([32.75, -117.8], 'Test'); },
        ready() { return Number.isFinite(spotCard.quiet); },
        saved() { return marks.map(m => [m.name, m.lat, m.lon]); },
        manual() { openSpotForm([32.7, -117.5], 'where you tapped'); },
        reset() { detachRecording(); startTrack(); saveSpotHere(null, false); },
        read() {
          return {
            boat: boatAt?.ll.lat, marker: boatM?.getLatLng().lat,
            last: lastFix?.ll.lat, nav: navFix?.ll.lat, state: navDoubt()?.kind || 'ok',
            points: rec.pts.map(p => p[0]), miles: rec.dist
          };
        }
      };
    })();"""
    route.fulfill(body=source, content_type='application/javascript')


def check(browser, track_first, jump_ms):
    page = browser.new_page(service_workers='block', viewport={'width': 390, 'height': 844})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', local)
    page.add_init_script("""
      Object.assign(localStorage, {'sfc.test':'1', 'sfc.portSet':'1','sfc.ver':'"9.9.9"', 'sfc.tipsSeen':'1'});
      const watches = new Map();
      let next = 0;
      Object.defineProperty(navigator, 'geolocation', {value:{
        watchPosition(cb) { watches.set(++next, cb); return next; },
        clearWatch(i) { watches.delete(i); },
        getCurrentPosition() {}
      }});
      window.deliver = (lat, at, first) => {
        const callbacks = [...watches.values()];
        if (callbacks.length !== 2) throw Error('Expected Track and Go To');
        const fix = {timestamp: at, coords:{latitude:lat, longitude:-117.8, speed:3, heading:180, accuracy:5}};
        return (first ? callbacks : callbacks.reverse()).map(cb => { cb(fix); return jumpTest.read(); });
      };
    """)
    page.goto(BASE+'index.html', wait_until='domcontentloaded')
    page.locator('body[data-ready="1"]').wait_for(state='attached')
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("jumpTest.start()")
    start = page.evaluate('Date.now()') - 5000

    def fix(lat, ms):
        return page.evaluate('args => deliver(...args)', [lat, start + ms, track_first])

    initial = fix(33, 0)[-1]
    repeat = fix(33, 0)
    spike = fix(33.045, jump_ms)
    replay = fix(33, jump_ms)
    back = fix(32.99991, 4200)[-1]
    page.close()
    assert not errors, errors
    assert initial['points'] == [33] and initial['state'] == 'ok', initial
    assert repeat == [initial, initial], repeat
    for row in spike + replay:
        assert all(row[k] == 33 for k in ('boat', 'marker', 'last', 'nav')), row
        assert row['points'] == [33] and row['miles'] == 0, row
    assert all(row['state'] == 'lost' for row in spike + replay), (spike, replay)
    assert back['points'] == [33, 32.99991] and 0.005 < back['miles'] < 0.006, back
    assert back['state'] == 'ok' and back['boat'] == back['nav'] == 32.99991, back
    print('PASS', 'Track first' if track_first else 'Go To first', jump_ms, 'ms')


def check_history(browser, width, first):
    page = browser.new_page(service_workers='block', viewport={'width': width, 'height': 568})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', local)
    page.add_init_script("""
      Object.assign(localStorage, {'sfc.test':'1', 'sfc.portSet':'1','sfc.ver':'"9.9.9"', 'sfc.tipsSeen':'1'});
      const watches = new Map();
      let next = 0;
      Object.defineProperty(navigator, 'geolocation', {value:{
        watchPosition(cb) { watches.set(++next, cb); return next; },
        clearWatch(i) { watches.delete(i); },
        getCurrentPosition() {}
      }});
      window.step = (s, lat, first, shift) => {
        const time = Date.parse('2027-01-01T15:10:00Z') + s * 1000 + shift;
        Date.now = () => time;
        performance.now = () => 1000000 + s * 1000;
        if (!lat) return;
        const fix = {timestamp:time, coords:{latitude:lat,longitude:-117.8,speed:3,heading:180,accuracy:5}};
        const order = [...watches.values()];
        if (order.length !== 2) throw Error('Expected Track and Go To');
        for (const cb of first ? order : order.reverse()) cb(fix);
      };
    """)
    page.goto(BASE+'index.html', wait_until='domcontentloaded')
    page.locator('body[data-ready="1"]').wait_for(state='attached')
    page.set_default_timeout(4500)
    page.evaluate("document.querySelector('#mapTile').click()")
    if width == 320:
        page.evaluate("""
          document.documentElement.style.fontSize = '200%';
          for (const e of document.querySelectorAll('#spotForm *')) e.style.setProperty('font-size','24px','important');
        """)

    def step(seconds, lat=None, shift=0):
        page.evaluate('args => step(...args)', [seconds, lat, first, shift])

    step(0)
    page.evaluate("jumpTest.start()")
    for sec in [0, 90, 180, 240, 270]:
        step(sec, 33 + sec / 100000)
    page.evaluate("document.querySelector('#ndSpot').click()")
    panel = page.locator('#spotForm')
    assert panel.is_visible()
    choices = panel.locator('[data-ago]')
    assert not page.locator('#toast').is_visible(), 'message covering preview: ' + page.locator('#toast').inner_text()
    assert choices.count() == 5, 'Missing Now / 30s / 1m / 2m / 5m picker'
    until(page, 'jumpTest.ready()', timeout=4500)
    step(300, 33.003)
    save = panel.locator('#sfSave')
    pos = panel.locator('#sfPos')

    def pick(seconds):
        btn = panel.locator(f'[data-ago="{seconds}"]')
        btn.click()
        assert btn.get_attribute('aria-pressed') == 'true'
        assert panel.evaluate('el => el.scrollWidth <= el.clientWidth + 1'), 'card overflow'
        assert choices.evaluate_all('els => els.every(e => e.scrollWidth <= e.clientWidth + 1 && e.offsetHeight >= 44)')

    for ago, stamp in [(30, '7:14:30'), (60, '7:14:00'), (120, '7:13:00'), (300, '7:10:00')]:
        pick(ago)
        assert save.is_enabled() and stamp in pos.inner_text() and '±16 ft' in pos.inner_text(), pos.inner_text()
    pick(0)
    assert save.is_enabled() and '7:15:00' in pos.inner_text()
    assert panel.locator('#sfPreview svg').is_visible()
    pick(30)
    assert panel.locator('#sfPreview svg').evaluate('''svg => {
        const label = svg.querySelector('text').getBBox(), marker = svg.querySelector('circle[fill="none"]').getBBox();
        return label.x > marker.x + marker.width || label.x + label.width < marker.x ||
               label.y > marker.y + marker.height || label.y + label.height < marker.y;
    }''')
    step(313)
    pick(30)
    assert save.is_disabled() and not panel.locator('#sfPreview svg').count()
    pick(0)
    assert save.is_disabled()
    step(330, 33.055)
    step(360, 33.0036)
    pick(30)
    assert save.is_disabled() and 'No recorded point' in pos.inner_text(), pos.inner_text()
    page.evaluate("document.querySelector('#sfSave').click()")
    assert page.evaluate('jumpTest.saved()') == []
    step(360, shift=3600000 if first else -3600000)
    pick(60)
    frozen = pos.inner_text()
    assert '7:15:00' in frozen and save.is_enabled(), frozen
    preview = panel.locator('#sfPreview svg')
    snapshot = preview.inner_html()
    step(425, 33.00425)
    panel.locator('#sfName').fill('Pick')
    assert preview.inner_html() == snapshot, 'preview moved while naming the spot'
    assert preview.locator('text').text_content() == 'At pick', 'the frozen endpoint is not live'
    assert pos.inner_text() == frozen and page.evaluate('jumpTest.saved()') == []
    save.click()
    panel.wait_for(state='hidden')
    assert page.evaluate('jumpTest.saved()') == [['Pick', 33.003, -117.8]]
    page.evaluate('jumpTest.manual()')
    assert panel.is_visible() and not choices.first.is_visible() and save.is_enabled()
    panel.locator('#sfClose').click()
    page.evaluate('jumpTest.reset()')
    assert panel.is_visible() and save.is_disabled() and choices.first.is_visible()
    assert not panel.locator('#sfPreview svg').count()
    assert not errors, errors
    page.close()
    print('PASS recorded spot, rejected jump, clock shift, frozen save and manual pin', width)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for order in (True, False):
            for ms in (0, 2100):
                check(browser, order, ms)
        check_history(browser, 320, True)
        check_history(browser, 390, False)
        browser.close()
