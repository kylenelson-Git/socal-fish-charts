"""Track and Go To receive the same invented fixes, in either callback order."""
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from test_late_history import BASE, WEB, serve


def local(route):
    url = urlsplit(route.request.url)
    if url.netloc != urlsplit(BASE).netloc or url.path != '/app.js':
        return serve(route)
    source = (WEB / 'app.js').read_text(encoding='utf8').rsplit('})();', 1)[0]
    source += """
      window.jumpTest = {
        start() { startTrack(); startNav([32.75, -117.8], 'Test'); },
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


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for order in (True, False):
            for ms in (0, 2100):
                check(browser, order, ms)
        browser.close()
