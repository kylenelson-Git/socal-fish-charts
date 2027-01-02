"""Offline VHF card. Synthetic fixes, no real geolocation, clipboard or network."""
import re
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright
from test_trip_fuel import BASE, serve


def check(browser):
    ctx = browser.new_context(viewport=dict(width=320, height=568), service_workers='block',
                              has_touch=True, is_mobile=True, reduced_motion='reduce')
    ctx.route('**/*', serve)
    ctx.add_init_script("""
        localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.portSet','1');
        localStorage.setItem('sfc.tipsSeen','1');
        window.calls = [0,0,0];
        Object.defineProperty(navigator,'geolocation',{value:{
            watchPosition(ok,bad){ window.fix=ok; window.lost=bad; ++calls[0]; return 1 },
            getCurrentPosition(){ ++calls[1] }, clearWatch(){}
        }});
        Object.defineProperty(navigator,'clipboard',{value:{
            writeText: async () => { ++calls[2] }
        }});
    """)
    p = ctx.new_page()
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.clock.install(time=datetime(2026,12,11,20,15,tzinfo=timezone.utc))
    p.set_default_timeout(9000)
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1'")
    ctx.set_offline(True)
    card = p.locator('#distress')

    def show(selector):
        entry = p.locator(selector)
        assert entry.is_visible(), selector + ' missing'
        calls = p.evaluate('window.calls')
        entry.tap()
        assert card.is_visible() and card.evaluate("e=>e.matches(':modal')")
        assert p.evaluate('window.calls') == calls
        assert p.locator('#distressClose').evaluate('e=>e===document.activeElement')

    def absent():
        assert 'No current GPS' in card.inner_text()
        assert 'Do not wait for GPS' in card.inner_text()
        assert not p.locator('#distressCoords').text_content().strip()
        assert '°' not in card.inner_text()

    def fit():
        for width,height in [(320,568),(390,844),(568,320)]:
            p.set_viewport_size(dict(width=width,height=height))
            for look in ('day','sun','night','nv'):
                p.evaluate("look=>document.documentElement.dataset.sd=look", look)
                style=p.add_style_tag(content='#distress, #distress * {font-size:32px!important}')
                assert card.evaluate("""e=>e.clientWidth >= e.scrollWidth-1 &&
                    [...e.querySelectorAll('*')].every(c=>c.scrollWidth<=c.clientWidth+1 || !c.clientWidth)"""), (look,width)
                p.locator('#distressEnd').scroll_into_view_if_needed()
                assert p.locator('#distressClose').bounding_box()['y'] >= 0
                assert p.locator('#distressEnd').evaluate("""e=>e.getBoundingClientRect().bottom<=innerHeight &&
                    e.getBoundingClientRect().top>=document.querySelector('#distressClose').getBoundingClientRect().bottom""")
                style.evaluate("s=>s.remove()")
        p.set_viewport_size(dict(width=320,height=568))

    def check_headings():
        # The original 320 px phone split SETTINGS and Offline even though neither overflowed.
        p.evaluate("document.documentElement.style.webkitTextSizeAdjust='200%'")
        p.evaluate("document.fonts.ready.then(()=>true)")
        issues = []
        for look in ('day','sun','night','nv'):
            p.evaluate("look=>document.documentElement.dataset.sd=look", look)
            for label, close in (('#hsetTitle', '#setClose'), ('#distress header span', '#distressClose')):
                if close == '#distressClose':
                    show('#setDistress')
                p.locator(close).scroll_into_view_if_needed()
                result = p.locator(label).evaluate("""(el,close)=>{
                    const r=document.createRange(), b=document.querySelector(close), box=b.getBoundingClientRect();
                    r.selectNodeContents(el.lastChild);
                    const lines=[...r.getClientRects()].filter(k=>k.width);
                    const hit=document.elementFromPoint(box.x+box.width/2,box.y+box.height/2);
                    return [lines.length,lines.every(k=>k.left>=0 && k.right<=innerWidth),
                            b.contains(hit),el.parentElement.scrollWidth<=el.parentElement.clientWidth+1];
                }""",close)
                if result != [1,True,True,True]:
                    issues.append((look,label,result))
                if close == '#distressClose':
                    p.locator(close).tap()
        p.evaluate("document.documentElement.style.webkitTextSizeAdjust=''")
        assert not issues, issues
        print('PASS Settings and Offline stay whole, Back and Close reachable, 320 doubled, four looks')

    p.evaluate("sfcT.home.go('settings')")
    check_headings()
    show('#setDistress')
    absent()
    # USCG Boater's Guide, p. 47, VHF MAYDAY steps 1–11 in order.
    words = ' '.join(card.inner_text().split()).casefold()
    for part in ('channel 16','grave and imminent danger','sends nothing','hold transmit',
                 'mayday, mayday, mayday.', 'this is [boat name], [boat name], [boat name].',
                 '[call sign or registration number].', 'mayday [boat name].',
                 'known landmark','true or magnetic','course, speed and destination',
                 '[number] people aboard.', '[what’s wrong].','we need [help needed].',
                 'medical attention', 'hull color','over.', 'release transmit and listen'):
        assert part in words, (part, words)
        words = words.split(part, 1)[1]
    assert not card.locator('a, input, form').count()
    fit()
    p.keyboard.press('Escape')
    assert not card.is_visible() and p.evaluate('window.calls') == [0,0,0]
    p.locator('#setLoc').tap()
    show('#locDistress')
    absent()
    p.locator('#distressClose').tap()
    assert p.locator('#locTry').is_visible()
    p.locator('#locCard [data-lx]').tap()
    print('PASS offline order, Settings, Locate help, four looks and doubled text')

    p.evaluate("sfcT.home.go('map')")
    p.locator('#btnLocate').tap()

    def fix(lat=33.25, lon=-117.75, acc=6, age=0):
        p.evaluate("""([latitude,longitude,accuracy,age])=>window.fix({
            coords:{latitude,longitude,accuracy},timestamp:Date.now()-age
        })""", [lat,lon,acc,age])
        p.clock.fast_forward(1100)

    fix()
    p.evaluate("sfcT.map.stop().setView([33.25,-117.75],14,{animate:false})")
    p.locator('.boat').tap()
    assert p.locator('#meGo').is_visible() and p.locator('#meHere').is_visible()
    larger = p.add_style_tag(content='#readout.me .row button {font-size:32px!important}')
    assert p.locator('#meDistress').evaluate("""e=>e.scrollWidth<=e.clientWidth+1 &&
        e.getBoundingClientRect().right<=innerWidth && e.getBoundingClientRect().height>=48""")
    show('#meDistress')
    larger.evaluate('e=>e.remove()')
    assert p.evaluate('window.calls') == [1,0,1]
    assert '33° 15.000′ North' in card.inner_text() and '117° 45.000′ West' in card.inner_text()
    assert '±6 m' in card.inner_text()
    fit()
    p.clock.fast_forward(61000)
    absent()
    fix(-12.125, 74.25)
    assert '12° 07.500′ South' in card.inner_text() and '74° 15.000′ East' in card.inner_text()
    fix(acc=101)
    absent()
    fix(age=90000)
    absent()
    fix(age=-5000)
    absent()
    fix()
    assert 'Current GPS' in card.inner_text()
    # Two evenly delayed positions look like phone clock skew to the map.
    # Copy must agree with the distress card about the original GPS time.
    fix(lat=33.2501, age=90000)
    p.clock.fast_forward(2200)
    fix(lat=33.2502, age=90000)
    absent()
    p.locator('#distressClose').tap()
    p.evaluate("sfcT.map.stop().setView([33.2502,-117.75],14,{animate:false})")
    p.locator('.boat').tap()
    assert p.evaluate('window.calls[2]') == 1, 'a repeated delay must not trigger a clean copy'
    assert 'Not copied' in p.inner_text('#readout') and 'minute' in p.inner_text('#readout .mewhy')
    assert 'just now' not in p.inner_text('#meAge')
    assert p.locator('#meGo').inner_text() == 'Copy anyway'
    fix()
    assert 'New position' in p.inner_text('#readout')
    assert p.evaluate('window.calls[2]') == 1, 'recovery still requires a tap'
    show('#meDistress')
    assert 'Current GPS' in card.inner_text()
    p.evaluate("window.lost({code:1})")
    p.clock.fast_forward(1100)
    absent()
    p.locator('#distressClose').tap()
    assert not card.is_visible() and not p.locator('#distressCoords').text_content().strip()
    assert p.evaluate('window.calls') == [1,1,1]
    assert not errors, errors
    print('PASS boat tap, directions, stale, rough, future, recovery and loss, no extra location or copy')
    ctx.close()


def check_native_time(browser):
    """Feed the shipped adapter invented watch and one-shot results without device access."""
    ctx = browser.new_context(viewport=dict(width=390, height=844), service_workers='block',
                              reduced_motion='reduce', offline=True)
    ctx.route('**/*', serve)
    ctx.route_web_socket('**/*', lambda ws: ws.close())
    ctx.add_init_script("""
      for (const k of ['test','portSet','tipsSeen']) localStorage.setItem('sfc.'+k,'1');
      window.Capacitor = {
        isNativePlatform: () => true,
        nativePromise: async (plugin,method) => {
          if (method === 'getCurrentPosition') return window.sample;
          if (method === 'readdir') return {files:[]};
          if (method === 'readFile') throw Error('No saved file');
          return {};
        },
        nativeCallback: (plugin,method,opts,cb) => {
          if (method === 'watchPosition') window.sendFix=cb;
          return 'test-watch';
        }
      };
    """)
    p = ctx.new_page()
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.set_default_timeout(6000)
    p.clock.set_fixed_time(datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc))
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1'")
    assert p.evaluate("window.SFCN.on")
    failures = []
    for case in ('missing', 'zero', 'fresh', 'old', 'future', 'null', 'string'):
        p.evaluate("sfcT.home.go('map')")
        locate = p.locator('#btnLocate')
        if locate.evaluate("el=>el.classList.contains('on')"):
            locate.click()
        p.evaluate("window.sendFix=null")
        locate.click()
        once = p.evaluate("""async kind => {
          const now = Date.now();
          const time = {zero:0, fresh:now-100, old:now-90000, future:now+5000, null:null, string:String(now)}[kind];
          window.sample = {coords:{latitude:33.25,longitude:-117.75,accuracy:6}};
          if(kind!=='missing') sample.timestamp=time;
          const result = await new Promise(resolve => navigator.geolocation.getCurrentPosition(
            p=>resolve(p.timestamp === time ? 'original' : 'changed'), e=>resolve(e.code)));
          window.sendFix(sample);
          return result;
        }""", case)
        p.evaluate("sfcT.home.go('settings')")
        p.locator('#setDistress').click()
        current = case == 'fresh'
        expected = 'original' if case in ('fresh', 'old', 'future') else 2
        status = p.locator('#distressStatus').inner_text()
        if (once != expected or status != ('Current GPS' if current else 'No current GPS')
                or bool(p.locator('#distressCoords').text_content().strip()) != current
                or p.locator('#distressLandmark').is_visible() == current):
            failures.append((case, once, status))
        p.locator('#distressClose').click()
    ctx.close()
    assert not errors, errors[:2]
    assert not failures, failures
    print('PASS native one-shot and watch time, Locate to distress card, seven cases')


if __name__ == '__main__':
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        check_native_time(br)
        check(br)
        br.close()
