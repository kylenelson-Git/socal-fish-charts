"""San Clemente Island safety zones, with no network or vessel location."""
import json
import os
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from map_waits import until

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/'
# Inside each section, away from the published boundaries.
SITES = [(33.053, -118.572), (32.947, -118.460), (32.87, -118.39),
         (32.792, -118.414), (32.866, -118.555), (32.957, -118.586),
         (33.024, -118.632), (32.998, -118.517)]


def check(browser, screen, enabled=True, width=320):
    ctx = browser.new_context(viewport=dict(width=width, height=568 if width==320 else 844),
                              device_scale_factor=2, is_mobile=True, has_touch=True, service_workers='block',
                              timezone_id='America/Los_Angeles', reduced_motion='reduce')
    page = ctx.new_page()
    page.set_default_timeout(7000)
    errors, requests = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: requests.append(r.url))
    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def switch(r):
        js, n = re.subn(r'\bnavyZones:\s*(?:true|false|![01])\b', 'navyZones:'+json.dumps(enabled), r.fetch().text())
        if n != 1:
            errors.append('missing Navy zones switch')
        r.fulfill(body=js, content_type='application/javascript')
    page.route('**/app.js', switch)
    if width == 320:
        page.route('**/data/mpa.json*', lambda r: r.fulfill(json={'areas': []}))
    state = dict(test=1, portSet=1, ver='9.9.9', tipsSeen=1, state=dict(
        port=2, mode='chart', screen='night' if screen=='nv' else screen, nightRed=screen=='nv',
        spots=False, buoys=False, breaks=False, places=False, legMini=True))
    page.add_init_script('for (const [k,v] of Object.entries('+json.dumps(state)+')) localStorage.setItem("sfc."+k,JSON.stringify(v))')
    page.goto(BASE, wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]', timeout=40000)
    page.evaluate("document.querySelector('#mapTile').click()")
    assert page.locator('html').get_attribute('data-sd') == screen
    page.evaluate("void sfcT.map.setView([32.947,-118.46],11,{animate:false})")
    assert not page.locator('.navyZone').count()
    assert page.locator('#lNavy').count() == int(enabled), (screen, errors)
    if not enabled:
        assert not errors, errors
        ctx.close()
        return
    ctx.set_offline(True)
    until(page, '() => !navigator.onLine')
    if width == 320:
        page.evaluate("document.documentElement.style.webkitTextSizeAdjust='200%'")
    page.locator('#btnLayers').tap()
    page.locator("#btnAll").tap()
    row = page.locator('#sheet label:has(#lNavy)')
    row.scroll_into_view_if_needed()
    row.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
    assert row.evaluate("e=>e.previousElementSibling.querySelector('#lMpa')!==null && e.scrollWidth<=e.clientWidth+1")
    assert not page.is_checked('#lNavy')
    def shot(label):
        if os.getenv('NAVY_SHOTS'):
            page.screenshot(path=str(Path(os.environ['NAVY_SHOTS'])/f'{screen}-{width}-{label}.png'),scale='css')
    shot('layers')
    row.tap()
    assert page.is_checked('#lNavy') and page.is_checked('#lMpa')
    page.locator('#sheetClose').tap()
    until(page, "()=>document.querySelectorAll('.navyZone').length===8")
    assert page.locator('#navyApprox').is_visible()
    if width == 320:
        warning = page.locator('#legend .dnote').filter(has_text='Protected areas not loaded')
        warning.wait_for()
        page.locator('#toast').wait_for(state='hidden',timeout=20000)
        page.evaluate('document.fonts.ready.then(()=>true)')
        # Wider fonts can put the warning stamp on one more line than on Linux.
        # Reserve less room for the words to exercise that layout on every host.
        if screen == 'day':
            page.add_style_tag(content='#stamp .sl { max-width: 156px }')
            page.evaluate('new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))')
        shot('unavailable')
        assert warning.evaluate('e=>e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1')
        bounds = page.evaluate('''() => {
            const rect = s => document.querySelector(s).getBoundingClientRect().toJSON();
            return [rect('#views'), rect('#legend .dnote'),rect('#lowLeft'),
                    document.elementFromPoint(160,284).outerHTML.slice(0,100)]
        }''')
        assert max(bounds[0]['bottom'], bounds[1]['bottom']) <= 262 and bounds[2]['top'] >= 306, bounds
        assert page.evaluate('''() => [262,284,305].every(y=>[138,160,181].every(x=>
            document.elementFromPoint(x,y)?.closest('#map')))'''), bounds
    card = page.locator('#navyCard')
    if width == 320 and screen == 'day':
        centers = page.evaluate('''() => {
            const sites = [];
            sfcT.map.eachLayer(l => {
                if (l.options?.icon?.options?.className === 'navyTag') sites.push([l.getElement().textContent,l.getLatLng()]);
            });
            return sites;
        }''')
        assert sorted(tag for tag, point in centers) == list('ABCDEFG')+['Wilson Cove']
        for tag, center in centers:
            # Separate successive taps at exactly the same pixel past Leaflet's double-tap window.
            page.wait_for_timeout(350)
            page.evaluate('p=>void sfcT.map.setView(p,11,{animate:false})',center)
            assert page.evaluate('p=>sfcT.map.getZoom()===11 && sfcT.map.latLngToContainerPoint(p).distanceTo([160,284])<=2',center)
            page.touchscreen.tap(160,284)
            card.wait_for()
            name = tag if tag == 'Wilson Cove' else 'Section '+tag
            assert card.locator('h2').inner_text().endswith(name), (name, center, card.locator('h2').inner_text())
            card.locator('button').tap()
            until(page, "()=>!document.querySelector('.navyZone.selected')")
        page.wait_for_timeout(350)
        # The seaward arc around the southern tip extends beyond both radial endpoints.
        page.evaluate("void sfcT.map.setView([32.755,-118.423],16,{animate:false})")
        assert page.locator('#navyApprox').is_visible(), 'southern edge missing'
        page.touchscreen.tap(160,284)
        card.wait_for()
        assert card.locator('h2').inner_text().endswith('Section D')
        card.locator('button').tap()
        until(page, "()=>!document.querySelector('.navyZone.selected')")
        page.evaluate("void sfcT.map.setView([33.45,-117.9],12,{animate:false})")
        assert not page.locator('#navyApprox').is_visible() and not page.locator('.navyZone').count()
    for i,site in enumerate(SITES):
        name = 'Wilson Cove' if i==7 else 'Section '+chr(65+i)
        page.evaluate('ll=>void sfcT.map.setView(ll,12,{animate:false})',site)
        page.evaluate('document.fonts.ready.then(()=>true)')
        if i==1:
            shot('map')
        page.touchscreen.tap(width//2, page.viewport_size['height']//2)
        card.wait_for()
        title = card.locator('h2')
        assert title.inner_text().endswith(name), (name,title.inner_text())
        text = card.inner_text().lower()
        assert 'approximate' in text and 'permission' in text and 'doesn’t know' in text, text
        assert ('suspension' in text) == (i<6), text
        assert not re.search(r'\b(open|starburst|kraken|vhf|82a|619)\b',text)
        assert card.locator('a').evaluate_all('a=>a.map(x=>x.href)') == [
            'http://www.scisland.org/', 'https://www.ecfr.gov/current/title-33/section-165.1141']
        assert card.evaluate('e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().bottom<=innerHeight')
        assert card.evaluate("e=>parseFloat(getComputedStyle(e.querySelector('p')).fontSize)") >= (28 if width==320 else 14)
        assert page.locator('.navyZone.selected').count()==1
        if i==1:
            shot('card')
        for link in card.locator('a').all():
            link.scroll_into_view_if_needed()
            assert link.evaluate("""e=>{const b=e.getBoundingClientRect();return b.height>=44 &&
                e.contains(document.elementFromPoint(b.left+b.width/2,b.top+b.height/2))}""")
        card.locator('button').tap()
        until(page, "() => !document.querySelector('#navyCard').open && !document.querySelector('.navyZone.selected')", timeout=3000)
    page.locator('#btnLayers').tap()
    page.locator("#btnAll").tap()
    row.tap()
    page.locator('#sheetClose').tap()
    assert not page.locator('.navyZone').count() and not page.locator('#navyApprox').is_visible()
    assert not any('scisland.org' in url or 'ecfr.gov' in url for url in requests)
    assert not errors, errors
    print(screen, width, 'all eight sections offline, links, large text and off passed',flush=True)
    ctx.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        check(b, 'day')
        check(b, 'day', False)
        for look in ['sun', 'night', 'nv']:
            check(b, look)
        check(b, 'day', width=390)
        b.close()
