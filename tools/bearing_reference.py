"""Offline bearing display checks using invented destinations and NOAA WMM2025_TEST_VALUES.txt."""
import os
import re
import sys
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:8796/"
# https://www.ncei.noaa.gov/sites/default/files/2025-02/WMM2025_TEST_VALUES.txt
# Date, height km, geodetic latitude and longitude, east declination in degrees.
VECTORS = [
    [2025.0, 0.0, 80.0, 0.0, 1.28],
    [2025.0, 0.0, 0.0, 120.0, -0.16],
    [2025.0, 0.0, -80.0, 240.0, 68.78],
    [2025.0, 100.0, 80.0, 0.0, 0.85],
    [2025.0, 100.0, 0.0, 120.0, -0.15],
    [2025.0, 100.0, -80.0, 240.0, 68.21],
    [2027.5, 0.0, 80.0, 0.0, 2.59],
    [2027.5, 0.0, 0.0, 120.0, -0.24],
    [2027.5, 0.0, -80.0, 240.0, 68.49],
    [2027.5, 100.0, 80.0, 0.0, 2.16],
    [2027.5, 100.0, 0.0, 120.0, -0.23],
    [2027.5, 100.0, -80.0, 240.0, 67.93],
]

HOOK = """;window.testBearing = {
  model:(...args)=>wmm2025(...args),
  format:(...args)=>displayBearing(...args),
  loaded:()=>!navDep?.busy,
  setup:()=>{
    const ll=L.latLng(33,-118);
    navTo={name:'Example',lat:33.03,lon:-117.75,from:[33,-118]};
    navFix={ll,t:Date.now(),sog:16,cog:72,acc:5};navLost=navDenied=false;
    store.set('navTo',navTo);
    rpts=[ll,L.latLng(navTo.lat,navTo.lon)];
    routes.push({id:'example',n:'Example',pts:[[33,-118],[33.03,-117.75]]});
    marks.push({id:'position',n:'Sample',lat:33.03,lon:-117.75});
    shown.routes.add('example');
    drawSaved();routeLinesDraw();navShow();navHud();
  },
  checkCatch:(year)=>{
    const p=homePort(), origin=L.latLng(p.lat,p.lon);
    $('#lfTime').value=year+'-04-12T11:00';
    const when=formWhen({});
    for (let i=0;i<150;i++) {
      $('#lfLL').value='33.2000, '+(-118.5+i*.002).toFixed(4);
      const ll=readTyped(), course=bearing(origin,ll), brg=Math.round(course);
      const expected=displayBearing(course,origin,when);
      if (year>2024 && expected===displayBearing(brg,origin,when)) continue;
      const c={port:{n:p.n,nm:1,brg}};
      const detail=condRows(c,when,ll).find(row=>row[0]==='From')[1];
      return [expected,$('#lfLLRead').textContent,detail,c.port.brg===brg];
    }
  },
  age:()=>{
    navFix.t=Date.UTC(2024,0,1);
    navHud();
    const before=$('#navSub').textContent;
    navAge();
    return [before,$('#navSub').textContent,$('#navNums').textContent];
  },
  snapshot:()=>{
    S.navDash=true;navHud();
    const tiles=[...document.querySelectorAll('#navDash .nd')].map(e=>e.innerText);
    const big=tiles.slice(0,2), turn=$('.nd-big').textContent, arrow=$('.nd-arrow').style.transform;
    S.navDash=false;navHud();
    const nums=[...document.querySelectorAll('#navNums .nb')].map(e=>e.innerText);
    return {big, small:nums[0], course:$('#navSub').textContent, leg:legLabel(...rpts).options.icon.options.html,
      fixed:[turn,arrow,tiles.slice(2),nums.slice(1),navLine.getLatLngs(),navTo,navFix.ll,rpts,
        navFix.cog,store.get('navTo'),routes,marks]};
  }
};})();"""


def check(browser, width, height, enabled):
    page = browser.new_page(viewport=dict(width=width,height=height),device_scale_factor=2,
                            is_mobile=True,has_touch=True,timezone_id="America/Los_Angeles",
                            service_workers="block",reduced_motion="reduce")
    page.clock.set_fixed_time(datetime(2026,12,11,20,15,tzinfo=timezone.utc))
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
      state:{port:2,screen:'SCREEN',cur:'off',ov:'temp',mode:'temps',under:'gray',buoys:false,spots:false}}))
      localStorage.setItem('sfc.'+k,JSON.stringify(v))""".replace('SCREEN','day' if width==390 else 'night'))
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.route("**/*",lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def set_switch(route):
        value = 'true' if enabled else 'false'
        js, n = re.subn(r'\bbearingChoice:\s*(?:true|false|![01])\b', 'bearingChoice:' + value, route.fetch().text())
        if n != 1:
            errors.append(f'expected one bearingChoice switch, found {n}')
        if enabled:
            js = js.rsplit('})();', 1)[0] + HOOK
        route.fulfill(body=js, content_type='application/javascript')
    page.route('**/app.js', set_switch)
    page.goto(BASE,wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]',timeout=40000)
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("document.querySelector('#btnSet').click()")
    link = page.locator('#bearingOpen')
    if not enabled:
        assert not link.is_visible() and not errors, errors
        page.close()
        return
    assert link.is_visible(), errors
    link.tap()
    card=page.locator("#bearingCard")
    assert card.is_visible() and "Match the setting on your chartplotter." in card.inner_text()
    assert card.locator('[data-north="true"]').get_attribute('aria-pressed')=='true'
    for year, alt, lat, lon, expected in VECTORS:
        actual=page.evaluate("a=>testBearing.model(...a)",[lat,lon,year,alt])
        assert abs(actual-expected)<.006, (actual,expected)
    def shot(name):
        if os.getenv("BEARING_SHOTS"):
            page.screenshot(path=os.path.join(os.environ["BEARING_SHOTS"],f"{name}-{width}.png"))
    page.wait_for_timeout(350)
    shot('true')
    magnetic=card.locator('[data-north="magnetic"]')
    magnetic.tap()
    shot('magnetic')
    card.locator('[data-north="true"]').tap()
    page.evaluate("testBearing.setup()")
    for _ in range(100):
        if page.evaluate("testBearing.loaded()"):
            break
        page.wait_for_timeout(100)
    assert page.evaluate("testBearing.loaded()")
    original=page.evaluate("testBearing.snapshot()")
    card.locator('[data-north="magnetic"]').tap()
    assert card.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    assert card.locator('svg').count() and '↗' not in card.inner_text()
    mag=page.evaluate("testBearing.snapshot()")
    assert original['fixed']==mag['fixed'], (original, mag)
    assert original['fixed'][0] and original['fixed'][1] and len(original['fixed'][2])==7
    for record,unit in [(original,'T'),(mag,'M')]:
        for line in record['big']+[record['small'],record['course'],record['leg']]:
            assert '°'+unit in line, line
    assert original['big']!=mag['big']
    assert page.evaluate("()=>testBearing.format(2,{lat:33,lng:-118},Date.now())").startswith("35")
    for bad in ['null,Date.now()', '{lat:33,lng:-118},null','{lat:33,lng:-118},Date.UTC(2030,0,1)']:
        text=page.evaluate("()=>testBearing.format(359.7,"+bad+")")
        assert text.startswith("000°T") and len(text)>8, text
    results=[page.evaluate('year=>testBearing.checkCatch(year)',y) for y in (2024,2026)]
    age=page.evaluate('testBearing.age()')
    failures=[]
    for expected,typed,saved,unchanged in results:
        if expected not in typed or expected not in saved or not unchanged:
            failures.append((expected,typed,saved,unchanged))
    if 'outside WMM2025 dates' not in age[0] or age[0]!=age[1] or '—' not in age[2]:
        failures.append(age)
    assert not failures,failures
    assert not errors,errors
    print("PASS bearings",width,len(VECTORS),"NOAA checks, unchanged course geometry, turn and ETA")
    page.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        b=p.chromium.launch()
        check(b,390,844,False)
        check(b,390,844,True)
        check(b,320,568,True)
        b.close()
