"""Offline Settings, chart spacing and Go To collision checks with invented positions."""
import os
import re
import sys
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8796/"
HOOK = """;window.testGrid = {
  // A settled pan fits all labels synchronously on moveend. The grid must not
  // also enqueue a second fit for the following frame.
  pan:async()=>{
    for(let i=0;i<20;i++){
      await new Promise(requestAnimationFrame);
      if(!labRaf){
        map.panBy([15,0],{animate:false});
        return !labRaf;
      }
    }
    throw Error('Chart did not settle before pan');
  },
  zoom:z=>void map.setView([32.4,-118.2],z,{animate:false}),
  nav:dash=>{
    navTo={name:'Example',lat:32.43,lon:-118.11,from:[32.4,-118.2]};
    navFix={ll:L.latLng(32.4,-118.2),t:Date.now(),sog:16,cog:72,acc:5};
    navLost=navDenied=false; S.navDash=dash; navShow(); navHud();
  }
};})();"""

COLLISIONS = """() => {
  const blocks = [...document.querySelectorAll('#scaleNm,#stamp,#views,#navbar,#navNums,#navDash,#dayLabel,#low,#navBack,#navFull,#tools button,#fcRow,#wbShelf,#difDays')];
  const hits=[];
  for (const label of document.querySelectorAll('.chartGrid span')){
    const a=label.getBoundingClientRect();
    if (!a.width || a.left<0 || a.top<0 || a.right>innerWidth || a.bottom>innerHeight) hits.push('edge');
    for (const b of blocks) {
      const r=b.getBoundingClientRect();
      if (r.width && r.height && a.left<r.right && a.right>r.left && a.top<r.bottom && a.bottom>r.top)
        hits.push([label.textContent,b.id||b.tagName]);
    }
    blocks.push(label);
  }
  return hits;
}"""

def check(browser, width, height, enabled, screen):
    page = browser.new_page(viewport=dict(width=width,height=height),device_scale_factor=2,
                            is_mobile=True,has_touch=True,timezone_id="America/Los_Angeles",
                            service_workers="block",reduced_motion="reduce")
    page.clock.set_fixed_time(datetime(2026,12,11,20,15,tzinfo=timezone.utc))
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
      state:{port:2,screen:'SCREEN',cur:'off',ov:'temp',mode:'temps',under:'gray',buoys:false,spots:false,counts:false,places:false,bait:false,mpa:false}}))
      localStorage.setItem('sfc.'+k,JSON.stringify(v))""".replace('SCREEN',screen))
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def set_switch(route):
        value = 'true' if enabled else 'false'
        js, n = re.subn(r'\blatLonGrid:\s*(?:true|false|![01])\b', 'latLonGrid:' + value, route.fetch().text())
        if n != 1:
            errors.append(f'expected one latLonGrid switch, found {n}')
        if enabled:
            js = js.rsplit('})();', 1)[0] + HOOK
        route.fulfill(body=js, content_type='application/javascript')
    page.route('**/app.js', set_switch)
    page.goto(BASE,wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]',timeout=40000)
    page.evaluate("document.querySelector('#mapTile').click()")
    panel=page.locator('#btnLayers')
    panel.tap()
    assert not page.locator('#optPanel .gridChoice, #optPanel #gridToggle').count(), 'grid row in Layers'
    page.locator('#btnSet').tap()
    toggle=page.locator('#gridToggle')
    lines=page.locator('.chartGrid i')
    labels=page.locator('.chartGrid span')
    assert not lines.count()
    if not enabled:
        assert not toggle.count() and not errors, errors
        page.close()
        return
    assert toggle.is_visible() and toggle.get_attribute("aria-checked")=="false", errors
    assert page.evaluate("testGrid.pan()"), 'grid off queued a second label pass'
    def shot(tag):
        if os.environ.get("GRID_SHOTS"):
            page.screenshot(path=f"{os.environ['GRID_SHOTS']}/{tag}-{width}-{screen}.png")
    setting = page.locator('#hset:visible, #setCard:visible')
    assert setting.locator('.gridChoice #gridToggle').count() == 1
    if page.locator('#bearingOpen').count():
        assert page.locator('#bearingOpen + .gridChoice').count() == 1
    assert toggle.get_attribute('aria-label') == 'Lat / lon grid'
    assert page.locator('#gridHint').inner_text() == 'Show latitude and longitude along the edges of the map.'
    toggle.scroll_into_view_if_needed()
    assert toggle.bounding_box()['height'] >= 44
    assert setting.evaluate('e => e.scrollWidth <= e.clientWidth + 1')
    shot("settings")
    toggle.tap()
    assert toggle.get_attribute("aria-checked")=="true"
    page.locator('#setClose').tap()
    assert page.evaluate("testGrid.pan()"), 'grid on queued a second label pass'
    counts=[]
    for zoom in (6,8,10):
        page.evaluate('z=>testGrid.zoom(z)',zoom)
        page.wait_for_timeout(350)
        counts.append(lines.count())
        assert counts[-1]>0
        assert page.evaluate("getComputedStyle(document.querySelector('.chartGrid')).pointerEvents")=="none"
        assert not page.evaluate(COLLISIONS),page.evaluate(COLLISIONS)
        if zoom==8:
            text=labels.all_text_contents()
            assert any(x.endswith('N') for x in text) and any(x.endswith('W') for x in text),text
            assert all('°' in x and '′' in x for x in text),text
            shot('map')
    assert counts[0]<counts[1] and counts[0]<counts[2],counts
    page.evaluate("document.documentElement.style.webkitTextSizeAdjust='200%'; testGrid.zoom(9)")
    page.wait_for_timeout(450)
    enlarged = page.evaluate("""() => [...document.querySelectorAll('.chartGrid span')].map(e => {
        const r = document.createRange(), a = e.getBoundingClientRect();
        r.selectNodeContents(e);
        const b = r.getBoundingClientRect();
        return [e.textContent, parseFloat(getComputedStyle(e).fontSize),
                b.left >= a.left - 1 && b.right <= a.right + 1 && b.top >= a.top - 1 && b.bottom <= a.bottom + 1];
    })""")
    assert enlarged and all(size >= 23 and fits for _,size,fits in enlarged), enlarged
    assert not page.evaluate(COLLISIONS), page.evaluate(COLLISIONS)
    page.evaluate("document.documentElement.style.webkitTextSizeAdjust='100%'; testGrid.zoom(10)")
    page.wait_for_timeout(350)
    for dash in (True,False):
        page.evaluate("d=>testGrid.nav(d)",dash)
        page.wait_for_timeout(450)
        assert page.locator('#navbar').is_visible()
        assert labels.count() and not page.evaluate(COLLISIONS),page.evaluate(COLLISIONS)
        shot('dash' if dash else 'bar')
    assert page.evaluate("JSON.parse(localStorage.getItem('sfc.state')).latLonGrid") is True
    panel.tap()
    page.locator('#btnSet').tap()
    assert toggle.get_attribute('aria-checked') == 'true'
    toggle.tap()
    page.locator('#setClose').tap()
    page.wait_for_timeout(150)
    assert not lines.count() and not errors,errors
    print('PASS grid',width,screen,counts,'no overlaps')
    page.close()


if __name__=='__main__':
    with sync_playwright() as p:
        browser=p.chromium.launch()
        check(browser,320,568,False,'night')
        for w,h in [(390,844),(320,568)]:
            for screen in ('day','night'):
                check(browser,w,h,True,screen)
        browser.close()
