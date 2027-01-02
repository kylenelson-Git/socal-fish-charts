"""Manual anchoring. Invented readings and a local browser, with all requests intercepted."""
import re

from playwright.sync_api import sync_playwright
from test_trip_fuel import BASE, WEB, open_page, serve


def trip(p):
    p.evaluate("""() => {
        sfcT.home.go('plan');
        document.querySelector('#hpage [data-pt=trip]').click();
    }""")
    p.locator('#planBox').wait_for()


def disabled(browser):
    # Exercise the shipped app for the normal path. Override only the fallback.
    ctx = browser.new_context(viewport=dict(width=390, height=844), service_workers='block')
    ctx.route('**/*', serve)
    ctx.add_init_script("localStorage.setItem('sfc.test','1');localStorage.setItem('sfc.portSet','1')")
    source, changed = re.subn(r'\banchorPlan:\s*(?:true|!0)\b', 'anchorPlan:false',
                             (WEB / 'app.js').read_text(encoding='utf8'))
    assert changed == 1
    ctx.route(re.compile(re.escape(BASE) + r'app\.js(?:\?.*)?$'),
              lambda r: r.fulfill(content_type='application/javascript', body=source))
    p = ctx.new_page()
    p.set_default_timeout(8000)
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function("() => window.sfcT?.home && document.body.dataset.ready === '1'")
    return p


def check(browser):
    p = open_page(browser)
    trip(p)
    assert p.locator('#anchorPlan').is_visible(), 'Anchoring missing in Trip plan'
    p.locator('#anchorPlan > summary').click()
    off = disabled(browser)
    trip(off)
    assert off.locator('#anchorPlan').evaluate('el => el.hidden')
    assert off.locator('#anchorBox').evaluate('el => el.hidden')
    off.context.close()
    box = p.locator('#anchorPlan')
    assert 'does not watch your anchor' in box.inner_text()
    assert p.locator('#anchorBox').evaluate('el => el.hidden')
    p.click('#apSwing')
    assert p.locator('#apDepth').evaluate("el => document.activeElement === el && el.ariaInvalid === 'true'")

    def absent(words):
        assert words in p.inner_text('#apPrompt'), p.inner_text('#apPrompt')
        assert p.locator('#apResult').is_hidden()
        for key in ('Need', 'Math', 'Radius', 'Set', 'Summary', 'Basis'):
            assert not p.text_content('#ap' + key), key

    absent('chart depth')
    case = dict(Depth='24', Low='+1', High='5', Bow='3', Boat='21', Scope='7', Aboard='200')
    for k, val in case.items():
        p.fill('#ap' + k, val)
    absent('kind of line')
    p.select_option('#apKind', 'Rope')
    p.select_option('#apWind', 'W')
    p.select_option('#apCurrent', 'E')
    p.click('#apChange')
    assert p.locator('#apDiagram').is_visible()
    assert '24 ft short at high water' in p.inner_text('#apNeed')
    assert 'Rope · 200 ft aboard' in p.inner_text('#apSummary')
    for text in ('24 + 5 + 3 = 32 ft', '32 × 7 = 224 ft', '24 + 1 + 3 = 28 ft'):
        assert text in p.inner_text('#apMath')
    assert '244 ft estimated radius' in p.inner_text('#apRadius')
    assert 'required 224 ft' in p.inner_text('#apBasis')
    assert '√(224² − 28²) + 21' in p.inner_text('#apBasis')
    assert 'may move the boat E' in p.inner_text('#apSet')
    assert p.get_attribute('#apDirection','visibility') == 'visible'
    print('PASS default on, disabled fallback, separate watch, shortage, high-water scope, low-water swing')

    # Sample the rendered hull across the line of pull, independently of its rotation.
    directions = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
    wrong = []
    for i, toward in enumerate(directions):
        p.click('#apLine')
        p.select_option('#apWind', directions[(i + 4) % 8])
        p.select_option('#apCurrent', toward)
        p.click('#apSwing')
        assert 'may move the boat ' + toward + '.' in p.inner_text('#apSet')
        shape = p.locator('#apDirection').evaluate("""(g, i) => {
            const [line, hull] = g.querySelectorAll('path');
            const angle = i * Math.PI / 4, dx = Math.sin(angle), dy = -Math.cos(angle);
            const toDiagram = g.ownerSVGElement.getCTM().inverse().multiply(line.getCTM());
            const start = line.getPointAtLength(0).matrixTransform(toDiagram);
            const end = line.getPointAtLength(line.getTotalLength()).matrixTransform(toDiagram);
            const toHull = hull.getCTM().inverse().multiply(g.ownerSVGElement.getCTM());
            const inside = (along, across) => hull.isPointInFill(new DOMPoint(
                end.x + dx*along - dy*across, end.y + dy*along + dx*across
            ).matrixTransform(toHull));
            const section = distance => [-3, 0, 3].map(side => inside(distance, side));
            return {
                visible: getComputedStyle(g).visibility === 'visible',
                fromAnchor: Math.hypot(start.x-150, start.y-80) < .1,
                downwind: Math.hypot(end.x-150-48*dx, end.y-80-48*dy) < .1,
                bow: section(1), stern: section(19)
            };
        }""", i)
        if shape != dict(visible=True, fromAnchor=True, downwind=True,
                         bow=[False, True, False], stern=[True, True, True]):
            wrong.append((toward, shape))
    assert not wrong, ('Anchor line must meet the pointed bow', wrong)
    print('PASS bow toward anchor, stern downwind in all eight directions')
    p.click('#apLine')
    p.select_option('#apWind', 'W')
    p.select_option('#apCurrent', 'E')
    p.click('#apSwing')

    def fit():
        for w in (320, 390):
            p.set_viewport_size(dict(width=w, height=844))
            for look in ('day', 'night', 'sun', 'nv'):
                p.evaluate('look => document.documentElement.dataset.sd = look', look)
                style = p.add_style_tag(content='#anchorPlan :is(p,label,button,dt,dd,strong,summary){font-size:32px!important}')
                bad = box.evaluate("""root => [root,...root.querySelectorAll('label,input,select,button,p,dt,dd')]
                    .filter(e => e.offsetWidth && (e.getBoundingClientRect().right > innerWidth+1 ||
                    e.getBoundingClientRect().left < -1 || (!e.matches('input,select') && e.scrollWidth>e.clientWidth+2)))
                    .map(e=>e.id||e.tagName)""")
                assert not bad, (w, look, bad)
                style.evaluate('e => e.remove()')

    fit()
    p.click('#apChange')
    fit()
    for k, label in [('Depth','chart depth'), ('High','high tide'), ('Low','low tide'),
                     ('Bow','bow height'), ('Boat','boat length'), ('Scope','scope'), ('Aboard','usable line')]:
        p.fill('#ap' + k, '')
        absent(label)
        p.fill('#ap' + k, case[k])
        assert '24 ft short' in p.inner_text('#apNeed')
    for k, val, hint in [('Low','6','higher'), ('Low','-24','No water'), ('Bow','0','positive'),
                         ('Scope','1','scope'), ('Depth','1e2','chart depth'), ('Aboard','-1','zero')]:
        p.fill('#ap' + k, val)
        absent(hint)
        p.fill('#ap' + k, case[k])
    p.fill('#apAboard', '224')
    assert 'short' not in p.inner_text('#apNeed')
    p.fill('#apLow', '−1')
    p.fill('#apHigh', '0')
    p.select_option('#apCurrent', 'W')
    p.click('#apSwing')
    assert '24 − 1 + 3 = 26 ft' in p.inner_text('#apMath')
    assert '189 ft of line' in p.inner_text('#apNeed')
    assert p.get_attribute('#apDirection','visibility') == 'hidden'
    assert 'No direction estimate' in p.inner_text('#apSet')
    p.click('#apLine')
    p.fill('#apHigh', '.01')
    p.fill('#apAboard', '189.99')
    assert '0.01 ft short' in p.inner_text('#apNeed')
    assert '189.07 ft · round up to 190 ft' in p.inner_text('#apMath')
    p.select_option('#apKind','Chain')
    absent('usable line')
    assert not p.input_value('#apScope')
    p.fill('#apAboard', '210')
    p.fill('#apScope', '7')
    p.click('#apSwing')
    assert 'Chain · 210 ft aboard' in p.inner_text('#apSummary')
    p.locator('#planDays [data-day]:not(.on)').first.evaluate('el => el.click()')
    absent('chart depth')
    assert not p.input_value('#apHigh') and not p.input_value('#apWind')
    assert p.input_value('#apBoat') == '21'
    assert p.locator('#anchorBox').evaluate('el => el.hidden')
    print('PASS invalid and missing values, signed tides, rounding, direction limits, new day, large text')
    p.context.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        check(browser)
        browser.close()
