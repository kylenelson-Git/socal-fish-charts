"""Go To keeps the original start for OFF LINE across restarts and Undo.
All positions are invented. Run with python3 tools/run_gate.py --only test_course_resume.py
"""
import sys
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/'
A, B, T, U = [33.48, -117.692], [33.46, -117.722], [33.4115, -117.692], [33.38, -117.72]
GPS = """(() => {
  const watches = new Map(); let id = 0;
  Object.defineProperty(Navigator.prototype, 'geolocation', {get: () => ({
    watchPosition(fn) { watches.set(++id, fn); return id; },
    clearWatch(i) { watches.delete(i); }, getCurrentPosition() {}
  })});
  window.fix = ([latitude, longitude]) => {
    for (const f of watches.values()) f({coords:{latitude, longitude, accuracy:5, speed:5, heading:180}, timestamp:Date.now()});
  };
  if (!localStorage.getItem('sfc.test')) {
    for (const [k,v] of Object.entries({test:1, portSet:1, tipsSeen:1, ver:'9.9.9', state:{port:2, navDash:true}}))
      localStorage.setItem('sfc.' + k, JSON.stringify(v));
  }
})()"""
fails = []
def check(label, got, want):
    if got != want:
        fails.append(label)
        print(f'FAIL {label}: got {got}, expected {want}')
    else:
        print(f'PASS {label}')

def course(pg):
    return pg.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")

def off(pg):
    return pg.locator('#navDash .nd').nth(7).locator('b,i').all_text_contents()

def go(pg, target):
    pg.evaluate("a => void sfcT.map.fire('click', {latlng:L.latLng(a)})", target)
    pg.locator('#goIt').evaluate('e => e.click()')

def open_map(context):
    pg = context.new_page()
    pg.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
    pg.wait_for_function('() => window.sfcT?.layers.ready()', timeout=60000)
    return pg

def run(context):
    pg = open_map(context)
    go(pg, T)
    pg.evaluate('fix', A)
    pg.clock.fast_forward(720000)
    pg.evaluate('fix', B)
    original = course(pg)
    check('start', original.get('from'), A)
    check('off to the right', off(pg), ['1.50', 'nm right'])
    for hidden in (False, True):
        if hidden:
            pg.locator('#navFull').evaluate('e => e.click()')
        pg.close()
        pg = open_map(context)
        pg.wait_for_selector('#navBack' if hidden else '#navDash .nd')
        check(f'origin before GPS, hidden={hidden}', course(pg).get('from'), A)
        pg.evaluate('fix', B)
        if hidden:
            pg.locator('#navBack').evaluate('e => e.click()')
        check(f'same course after GPS, hidden={hidden}', course(pg), original)
        check(f'off line after GPS, hidden={hidden}', off(pg), ['1.50', 'nm right'])

    go(pg, U)
    check('new destination', course(pg)['lat'], U[0])
    check('new course starts here', course(pg).get('from'), B)
    pg.wait_for_selector('#navAskDo')
    pg.clock.fast_forward(1100)  # Undo ignores taps in its first second
    pg.locator('#navAskDo').evaluate('e => e.click()')
    check('Undo restores the course', course(pg), original)
    check('Undo restores OFF LINE', off(pg), ['1.50', 'nm right'])
    pg.close()

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={'width':390, 'height':844}, timezone_id='America/Los_Angeles', service_workers='block')
    ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    ctx.add_init_script(GPS)
    ctx.clock.install()
    run(ctx)
    browser.close()
if fails:
    sys.exit(f'{len(fails)} checks failed')
