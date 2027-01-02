"""Synthetic narrow phone pages with double type. Run python tools/test_narrow_labels.py."""
from datetime import timedelta
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from test_late_history import BASE, DAY, serve


def local(route):
    url = urlsplit(route.request.url)
    if url.netloc == 'api.weather.gov' and url.path.startswith('/alerts/active'):
        gale = dict(id='urn:test:gale:1', event='Gale Warning', headline='Test',
                    description='* WHAT...Test wind.', geocode={'UGC': ['PZZ740', 'PZZ745']},
                    onset=(DAY - timedelta(hours=1)).isoformat(),
                    ends=(DAY + timedelta(hours=5)).isoformat())
        return route.fulfill(headers={'Access-Control-Allow-Origin': '*'},
                             json={'type': 'FeatureCollection', 'features': [{'properties': gale}]})
    if url.netloc == urlsplit(BASE).netloc and url.path == '/data/pipes.json':
        return route.fulfill(json={'pipes': []})
    return serve(route)


def check(browser, area, width=320, offline=False):
    page = browser.new_page(viewport={'width': width, 'height': 844 if width == 390 else 568}, locale='en-US', is_mobile=True,
                            has_touch=True, service_workers='block', reduced_motion='reduce',
                            timezone_id='America/Los_Angeles')
    page.route('**/*', local)
    page.set_default_timeout(8000)
    page.add_init_script("""
        for (const k of ['test','portSet','tipsSeen']) localStorage.setItem('sfc.'+k,'1');
        localStorage.setItem('sfc.ver','"9.9.9"');
        localStorage.setItem('sfc.state',JSON.stringify({port:0,mode:'temps',screen:'day'}));
    """)
    page.clock.set_fixed_time(DAY)
    if offline:
        page.context.set_offline(True)
    page.goto(BASE + 'index.html')
    page.wait_for_selector("body[data-ready='1']")
    if area != 'home':
        tile = 'plan' if area == 'spots' else area
        if offline:
            # This measures the settled Plan page. test_home_tap covers taps aimed
            # at the previous tile positions during Home's 300 ms warning shift.
            page.locator('#warnChip').filter(has_text='Gale Warning').wait_for()
            page.evaluate("document.fonts.ready")
            page.wait_for_function("""() => {
                const top = document.querySelector('#tiles [data-go=plan]').getBoundingClientRect().top;
                if (window.__planTop !== top) {
                    window.__planTop = top;
                    window.__planSince = performance.now();
                }
                return performance.now() - window.__planSince > 300;
            }""")
        page.locator(f'#tiles [data-go={tile}]').first.tap()
    if area == 'spots':
        page.locator('#hpage [data-pt=spots]').first.tap()
    page.locator({'home': '#mapTile', 'log': '#hlogBackup', 'settings': '#hset',
                  'plan': '#hpage #port2', 'spots': '#hpage #p-spots'}[area]).wait_for()
    if area == 'home':
        page.locator('#warnChip').filter(has_text='Gale Warning').wait_for()
    if offline:
        assert not page.evaluate('navigator.onLine')
        page.locator('#hch-now .hccs').filter(has_text='Satellite blend').wait_for()
        page.locator('#hch-warn').wait_for()
        assert page.locator('#hch-now .hcc').evaluate_all("""cells =>
            cells.length === 3 && new Set(cells.map(c => c.offsetTop)).size === 1
        """), 'ordinary text keeps one row'
    page.evaluate("document.fonts.ready")
    # Measure first so inherited sizes only double once.
    page.evaluate("""async () => {
      const els = [...document.querySelectorAll('body *')].filter(e =>
        e.getClientRects().length && e instanceof HTMLElement);
      const sizes = els.map(e => parseFloat(getComputedStyle(e).fontSize));
      els.forEach((e,i) => e.style.setProperty('font-size',2*sizes[i]+'px','important'));
      await document.fonts.ready;
    }""")
    session = page.context.new_cdp_session(page)
    tree = session.send('Accessibility.getFullAXTree')['nodes']
    buttons = [n for n in tree if not n['ignored'] and n.get('role', {}).get('value') == 'button']
    assert buttons and all(n.get('name', {}).get('value', '').strip() for n in buttons), area
    if area in ('home', 'plan'):
        assert any('gale warning' in n.get('name', {}).get('value', '').lower() for n in tree), area
    if area == 'home':
        assert page.locator('.hhead').evaluate('e => e.scrollWidth <= e.clientWidth + 1')
        assert page.locator('#portBtn .hpn').evaluate('''e =>
            e.scrollWidth <= e.clientWidth + 1 && e.offsetHeight <= 2 * parseFloat(getComputedStyle(e).lineHeight) + 1
        '''), 'Test Harbor must fit on two lines or fewer'
    if area == 'plan':
        assert page.locator('#hpage #port2').evaluate('e => e.clientWidth >= 100'), 'harbor collapsed'
    if offline:
        assert page.locator('#hch-now').evaluate("""e =>
            e.scrollWidth <= e.clientWidth + 1 &&
            [...e.querySelectorAll('.hcc,.hclab,.hcaside')].every(c => c.scrollWidth <= c.clientWidth + 1)
        """), 'offline Now card overflow'
    failures = page.evaluate("""() => {
      const bad = [];
      for (const el of document.querySelectorAll('button,[role=button]')) {
        if (el.disabled || el.closest('[inert],[aria-hidden=true]') || !el.offsetHeight ||
            !el.offsetWidth || !el.checkVisibility({visibilityProperty:true})) continue;
        el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
        const r = el.getBoundingClientRect();
        const hit = [.1,.5,.9].some(x => [.2,.5,.8].some(y =>
          el.contains(document.elementFromPoint(r.left+r.width*x,r.top+r.height*y))));
        if (!hit || (el.closest('#hbar') && (r.left < -1 || r.right > innerWidth+1)) ||
            el.scrollWidth > el.clientWidth+2 || el.scrollHeight > el.clientHeight+2)
          bad.push([el.id || el.className,el.innerText.slice(0,32),hit]);
      }
      return bad;
    }""")
    assert not failures, (area, failures)
    print(width, area, len(buttons), 'named buttons')
    page.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for screen in ('home', 'plan', 'spots', 'log', 'settings'):
            check(browser, screen)
        check(browser, 'home', 390)
        for width in (320, 390):
            check(browser, 'plan', width, offline=True)
        browser.close()
