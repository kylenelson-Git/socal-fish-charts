"""Home gives retained station observations an age. All data and responses are invented."""
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright
from test_late_history import DAY, chart

WEB = Path(__file__).resolve().parents[1] / 'web'
BASE = 'http://127.0.0.1:7067/'
AT = '2026-12-25T19:40:00Z'
DATA = dict(built=AT, stations=[dict(id='46998', name='Test buoy', lat=32.67, lon=-117.45,
            waterF=61.4, waterT=AT, waveFt=3.1, waveT=AT, waveS=8, windKn=6, windDir=180, windT=AT)])


def check(browser):
    page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block',
                            timezone_id='America/Los_Angeles')
    page.clock.set_fixed_time(DAY)
    page.add_init_script("""for (const [k,v] of Object.entries({test:1,portSet:1,tipsSeen:1,ver:'9.9.9',
        state:{port:0,screen:'day'}})) localStorage.setItem('sfc.'+k,JSON.stringify(v));""")
    kind = 'fresh'

    def serve(route):
        url = urlsplit(route.request.url)
        if url.netloc != urlsplit(BASE).netloc:
            return route.abort()
        name = url.path.lstrip('/') or 'index.html'
        if name == 'data/spots.json':
            return route.fulfill(json=dict(spots=[], ports=[dict(n='Test Harbor', lat=32.67, lon=-117.45)], boundary=[]))
        if name == 'data/app.json':
            return route.fulfill(json=chart())
        if name == 'data/now.json':
            if kind == 'missing':
                return route.fulfill(status=404, body='')
            if kind in ('empty', 'cut', 'object'):
                return route.fulfill(body={'empty':'','cut':'{"stations":[','object':'{}'}[kind],
                                     content_type='application/json')
            if kind == 'older':
                return route.fulfill(json=dict(DATA, built='2026-12-25T18:00:00Z', stations=[]))
            return route.fulfill(json=DATA, headers={'X-SFC-Saved':'1'} if kind == 'saved' else {})
        if name == 'app.js':
            js, tail = (WEB / name).read_text(encoding='utf-8').rsplit('})();', 1)
            return route.fulfill(body=js+';window.readStation=loadNow;})();'+tail, content_type='application/javascript')
        f = WEB / name
        if not name.startswith('data/') and f.is_file() and f.resolve().is_relative_to(WEB.resolve()):
            return route.fulfill(path=f)
        return route.fulfill(status=404, body='')

    page.route('**/*', serve)
    page.goto(BASE, wait_until='domcontentloaded')
    line = page.locator('#line')
    page.wait_for_function("()=>document.querySelector('#line').textContent.includes('61.4')", timeout=8000)
    failures = []
    for kind in ('fresh','saved','fresh','missing','fresh','empty','fresh','cut','fresh','object','fresh','older','fresh'):
        page.evaluate('()=>window.readStation()')
        expected = 0 if kind == 'fresh' else 3
        try:
            page.wait_for_function("""n=>{
              const e=document.querySelector('#line');
              return e.innerText.includes('61.4') && e.innerText.split('20 min old').length-1===n
                && (e.getAttribute('aria-label')||'').split('20 minutes old').length-1===n
            }""", arg=expected, timeout=1600)
        except PlaywrightTimeout:
            failures.append((kind, ' '.join(line.inner_text().split()), line.get_attribute('aria-label')))
    page.close()
    assert not failures, failures
    print('PASS Home wind, waves and water ages, spoken ages and fresh recovery')


if __name__ == '__main__':
    with sync_playwright() as p:
        browser = p.chromium.launch()
        check(browser)
        browser.close()
