"""Synthetic water color history on a local fixture server, including saved-day playback."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/'
CLOCK = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
GRID = dict(lat0=30.3, lon0=-120.6, res=.01, nx=481, ny=421)


def sample(day):
    cells = bytearray()
    for j in range(GRID['ny']):
        a = j / 23
        for i in range(GRID['nx']):
            b = i / 21
            v = -.75 + .47 * math.tanh((a + b*.7 + math.sin(a*.91)*1.4 + math.sin(b*1.6)*.8 - 17)*.6)
            v += .14*math.sin(a*1.1+b+.3*day) + .09*math.cos(a*1.4-b*.82)
            cells.append(round((2+v)*60))
    return dict(now='c8:' + base64.b64encode(cells).decode(), range=[-1.2, .45],
                days=[f'Dec {day-1}', f'Dec {day}'], pm=False, s3=True,
                age='i8:' + base64.b64encode(bytes([0, 0, 1])*(len(cells)//3)+bytes(len(cells)%3)).decode())


def archive():
    files, days = {}, []
    for d in range(5, 12):
        day = f'2026-12-{d:02}'
        data = dict(v=1, region='color', day=day, grid=GRID, chl=sample(d))
        raw = json.dumps(data, separators=(',', ':')).encode()
        name = day+'.'+hashlib.sha256(raw).hexdigest()[:16]+'.json'
        files[name] = raw
        days.append(dict(day=day, file=name, bytes=len(raw)))
    files['index.json'] = json.dumps(dict(v=1, region='color', days=days, missing=[])).encode()
    return files


def color_switches(js, enabled):
    value = 'true' if enabled else 'false'
    for key in ('colorDays', 'colorRange', 'bajaColorDays'):
        js, n = re.subn(r'\b' + key + r':\s*(?:true|false|![01])\b', key + ':' + value, js)
        if n != 1:
            raise AssertionError((key, n))
    return js


def check(browser, files, width, height, enabled=True):
    ctx = browser.new_context(viewport=dict(width=width, height=height), device_scale_factor=2,
                              is_mobile=True, has_touch=True, reduced_motion='reduce',
                              timezone_id='America/Los_Angeles', service_workers='block')
    ctx.add_init_script("""if (!localStorage.getItem('sfc.state')) for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
      state:{port:2,buoys:false,mode:'temps',under:'gray',speed:20,screen:'SCREEN',cur:'off',ov:'chl'}}))
      localStorage.setItem('sfc.'+k,JSON.stringify(v))""".replace('SCREEN', 'day' if width == 390 else 'night'))
    page = ctx.new_page()
    page.clock.install(time=CLOCK)
    page.set_default_timeout(12000)
    page.add_init_script("window.connected=true; Object.defineProperty(navigator,'onLine',{get:()=>connected})")
    errors, calls = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def set_switches(r):
        js = color_switches(r.fetch().text(), enabled)
        r.fulfill(body=js, content_type='application/javascript')
    def serve(r):
        name = r.request.url.split('/')[-1]
        calls.append(name)
        data = files[name]
        if name.startswith('2026-12-05'):
            data = data[:-1] + b'!'
        r.fulfill(body=data, content_type='application/json')
    def current(r):
        chart = r.fetch().json()
        chart['chl'] = json.loads(files[list(files)[6]])['chl']
        r.fulfill(json=chart)
    def shot(label):
        if os.getenv('COLOR_SHOTS'):
            page.wait_for_timeout(850)
            page.screenshot(path=os.path.join(os.environ['COLOR_SHOTS'], f'{label}-{width}.png'))
    page.route('**/app.js', set_switches)
    page.route('**/data/app.json*', current)
    temp = 't8:' + base64.b64encode(bytes([114])*GRID['nx']*GRID['ny']).decode()
    page.route('**/data/history.json*', lambda r: r.fulfill(json=dict(v=1,days=[
        dict(day=f'2026-12-{d:02}', t=temp, brk=[], clear=80) for d in (4,8,9)
    ])))
    page.route('**/data/temp-loop/color/*', serve)
    page.goto(BASE, wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]', timeout=45000)
    assert not errors, errors
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate('void sfcT.map.setView([33.07,-118.32],8,{animate:false})')
    page.wait_for_timeout(600)
    assert not calls, calls
    latest = page.locator('#btnFc').inner_text()
    page.locator('#btnFc').click()
    page.locator('#tempsDay').click()
    if not enabled:
        assert not calls and not page.locator('[data-color-day]').count()
        ctx.close()
        return
    shelf = page.locator('#wbShelf')
    def pick(n):
        return shelf.locator(f'[data-color-day="2026-12-{n:02}"]')
    pick(9).wait_for()
    assert calls == ['index.json'], calls
    assert shelf.locator('.colorActions').evaluate('n=>n.clientHeight<70')
    assert shelf.evaluate('n=>n.scrollWidth<=n.clientWidth+1')
    assert '0 of 20' in shelf.inner_text(), shelf.inner_text()
    assert not re.search(r'\b[KM]B\b', shelf.aria_snapshot(), re.I)
    pick(9).click()
    pick(9).and_(page.locator('[aria-pressed=true]')).wait_for()
    assert 'December 9' in shelf.inner_text() and '0 of 20' in shelf.inner_text()
    assert 'Color Dec 9' in page.locator('#stamp').inner_text()
    shot('selected')
    assert page.evaluate('sfcT.maps.colors().n') > 0
    if width == 390:
        def change(overlay):
            page.locator("#btnLayers").click()
            page.locator(f'#ovPick [data-ov="{overlay}"]').click()
            page.locator('#optClose').click()

        def reopen():
            if not page.locator('#tempsDay').is_visible():
                page.locator('#btnFc').click()
            if not shelf.is_visible():
                page.locator('#tempsDay').click()

        def selected(label):
            page.locator('#tempsDay').filter(has_text=label).wait_for(state='attached',timeout=4000)

        # An explicit archived day follows the layer switch in both directions.
        pick(8).click()
        pick(8).and_(page.locator('[aria-pressed=true]')).wait_for()
        change('temp')
        selected("Dec 8")
        assert 'Dec 8' in page.locator('#stamp').inner_text()
        change('chl')
        selected("Dec 8")
        reopen()
        pick(8).and_(page.locator('[aria-pressed=true]')).wait_for()

        # This date is in the color archive only. Explain the change and
        # avoid retaining the earlier selection under the current chart.
        pick(10).click()
        pick(10).and_(page.locator('[aria-pressed=true]')).wait_for()
        change('temp')
        page.locator('#toast').filter(has_text='Dec 10').wait_for(timeout=4000)
        assert 'latest' in page.locator('#toast').inner_text().lower()
        assert 'Dec 10' not in page.locator('#tempsDay').text_content()
        change('chl')
        reopen()
        pick(9).click()
        pick(9).and_(page.locator('[aria-pressed=true]')).wait_for()
    pick(5).click()
    shelf.get_by_text('Couldn’t load', exact=False).wait_for()
    assert pick(9).get_attribute('aria-pressed') == 'true'
    # A response in memory is not proof of a saved day. Simulate the worker
    # retaining just two valid files, then use only those while offline.
    for idx in (3, 4):
        name = list(files)[idx]
        page.evaluate("""async p => {const cache=await caches.open('fixture-days');
            await cache.put(p,await fetch(p))}""", 'data/temp-loop/color/'+name)
    # The row was already open while the worker completed both writes.
    page.evaluate("connected=false;window.dispatchEvent(new Event('offline'))")
    shelf.locator('[data-color-day]:disabled').first.wait_for(timeout=4000)
    shelf.locator('[data-color-day="2026-12-08"]:enabled').wait_for(timeout=4000)
    assert pick(9).is_enabled()
    page.locator('#tempsDay').click()
    page.locator('#tempsDay').click()
    shelf.get_by_text('2 of 20', exact=False).wait_for()
    before = len(calls)
    shelf.locator('[data-color-play]').click()
    pick(8).and_(page.locator('[aria-pressed=true]')).wait_for()
    shot('play')
    pick(9).and_(page.locator('[aria-pressed=true]')).wait_for()
    shelf.locator('[data-color-play]').click()
    assert len(calls) == before
    shelf.locator('[data-color-back]').click()
    assert page.locator('#btnFc').inner_text() == latest
    if width == 390:
        page.evaluate("sfcT.layers.S.tempColors=[64,70]")
    assert page.evaluate('sfcT.layers.S.ov') == 'chl'
    def reading():
        return page.evaluate("sfcT.colorReading(33.07,-118.32)")
    before_color = reading()
    assert before_color is not None
    page.locator('#legend').click()
    panel = page.locator('#chlScale')
    panel.wait_for()
    panel.locator('[data-chl-custom]').click()
    assert panel.locator('output').all_text_contents() == ['0.05','0.5']
    assert panel.evaluate('n=>n.scrollWidth<=n.clientWidth+1')
    assert panel.locator('button').evaluate_all("bs=>bs.every(b=>b.offsetWidth>=44 && b.offsetHeight>=44)")
    shot('custom')
    for _ in range(4):
        panel.locator('[data-chl-step="1,1"]').click()
    for _ in range(4):
        panel.locator('[data-chl-step="0,1"]').click()
    assert panel.locator('output').all_text_contents() == ['1','10']
    assert reading() == before_color
    panel.locator('[data-chl-close]').click()
    warn = page.locator('#chlWarning')
    warn.wait_for()
    shot('warning')
    assert 'Most water is outside your range.' in warn.inner_text()
    assert page.evaluate("JSON.parse(localStorage['sfc.state']).chlRange") == [1,10]
    if width == 390:
        assert page.evaluate("JSON.parse(localStorage['sfc.state']).tempColors") == [64,70]
    page.reload(wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]', timeout=45000)
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate('void sfcT.map.setView([33.07,-118.32],8,{animate:false})')
    warn.wait_for()
    assert 'Custom' in page.locator('#legend .keystrip').inner_text()
    warn.locator('button').click()
    assert warn.is_hidden() and reading() == before_color
    assert 'Custom' not in page.locator('#legend .keystrip').inner_text()
    if width == 390:
        assert page.evaluate("JSON.parse(localStorage['sfc.state']).tempColors") == [64,70]
    if width == 390:
        page.evaluate('connected=true')
        reopen()
        pick(8).click()
        pick(8).and_(page.locator('[aria-pressed=true]')).wait_for()
        page.locator('#tempsDay').click()
        page.evaluate("void sfcT.map.fire('click',{latlng:L.latLng(33.07,-118.32)})")
        page.locator('#goIt').click()
        page.locator('#navbar').wait_for()
        assert 'Color Dec 8' not in page.locator('#stamp').inner_text()
        assert reading() == before_color
    assert not errors, errors
    print('PASS water color days', width, flush=True)
    ctx.close()


def baja(browser, width, height, fault=None):
    """The south has dated estimates, no per-pixel observation dates."""
    ctx = browser.new_context(viewport=dict(width=width, height=height), device_scale_factor=2,
                              is_mobile=True, has_touch=True, reduced_motion='reduce',
                              timezone_id='America/Los_Angeles', service_workers='block')
    page = ctx.new_page()
    page.clock.install(time=CLOCK)
    page.set_default_timeout(10000)
    page.add_init_script("""Object.defineProperty(navigator,'onLine',{get:()=>true});
      for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,buoys:false,spots:false,mode:'temps',under:'gray',screen:'SCREEN',
               cur:'off',ov:'chl',legMini:true}})) localStorage.setItem('sfc.'+k,JSON.stringify(v))"""
                         .replace('SCREEN','day' if width == 390 else 'night'))
    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    errors, held, calls = [], [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    def enable(route):
        js = color_switches(route.fetch().text(), True)
        js = js.rsplit('})();',1)[0] + """;window.chlTest = {
          refresh:()=>chartDraw({...D,chl:null},false),
          read:(lat,lng)=>rdColorOf({lat,lng}), range:chlBounds, shelf, set:setChlRange};})();"""
        route.fulfill(body=js, content_type='application/javascript')
    page.route('**/app.js', enable)
    def current(r):
        chart = r.fetch().json()
        chart['chl'] = sample(11)
        r.fulfill(json=chart)
    page.route('**/data/app.json*', current)
    grid = dict(lat0=21.9375, lon0=-118.77083333333334, res=1/24, nx=237, ny=241)
    credit = ('Generated using E.U. Copernicus Marine Service Information. '
              'Generated using CMEMS Products, production centre ACRI-ST. https://doi.org/10.48670/moi-00279')
    files, days = {}, []
    for d in (4,5,6,7,8,9,10):
        day = f'2026-12-{d:02}'
        cells = bytearray(int(70+25*math.sin(i/5+d+math.cos(j/4))+18*math.sin(j/6+i/4)) for j in range(241) for i in range(237))
        cells[133*237+78] = 255
        data = dict(v=1, region='color-baja', day=day, grid=grid, credit=credit, estimate=d!=7,
                    chl='c8:'+base64.b64encode(cells).decode())
        raw = json.dumps(data).encode()
        name = day+'.'+hashlib.sha256(raw).hexdigest()[:16]+'.json'
        files[name] = raw
        days.append(dict(day=day,file=name,bytes=len(raw)))
    files['index.json'] = json.dumps(dict(v=1,region='color-baja',days=days,missing=[])).encode()
    def serve(r):
        name = r.request.url.split('/')[-1]
        calls.append(name)
        if fault=='missing' and name.startswith('2026-12-10'):
            r.fulfill(status=503)
        elif name.startswith('2026-12-06'):
            held.append((r, files[name]))
        else:
            r.fulfill(body=files[name], content_type='application/json')
    page.route('**/data/temp-loop/color-baja/*', serve)
    page.route('**/data/temp-loop/color/*', lambda r:r.fulfill(body=north[r.request.url.split('/')[-1]], content_type='application/json'))
    north = archive()
    page.goto(BASE, wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]',timeout=45000)
    page.evaluate("document.querySelector('#mapTile').click()")
    assert not calls, calls
    if fault == 'dates':
        # A saved reading keeps the day of the source across midnight or a clock correction.
        from datetime import timedelta
        # A wake-up can request another build. Keep the saved chart and exercise a failed refresh.
        page.route('**/data/app.json*', lambda r: r.fulfill(status=503))
        page.locator('#btnFc').click()
        problems = []
        for south, point, latest in [(False, [33.07, -118.32], 11), (True, [27.55, -115.5], 10)]:
            page.evaluate('ll=>void sfcT.map.setView(ll,8,{animate:false})', point)
            button = page.locator('#tempsDay')
            button.filter(has_text=f'Dec {latest}').wait_for(state='attached')
            for day in (latest, 9):
                if day != latest:
                    page.evaluate("chlTest.shelf('temps')")
                    page.locator('[data-color-day="2026-12-09"]').tap()
                    button.filter(has_text='Dec 9').wait_for(state='attached')
                    label = page.locator('[data-color-back]').inner_text()
                    if label != 'Latest':
                        problems.append((south, day, label))
                    page.evaluate('chlTest.shelf(null)')
                value = page.evaluate('p=>sfcT.colorReading(...p)', point)
                assert value is not None
                for age in (-1, -3, 2):
                    page.clock.set_system_time(CLOCK + timedelta(days=day-11+age))
                    got = page.evaluate("""p=>{
                        document.dispatchEvent(new Event('visibilitychange'));
                        return [sfcT.layers.reading(...p).day, sfcT.colorReading(...p),
                          document.querySelector('#tempsDay em').textContent,
                          document.querySelector('#stamp').textContent];
                    }""", point)
                    if (got[:3] != [f'2026-12-{day:02}', value, f'Dec {day}'] or
                            (not south and f'Color Dec {day}' not in got[3]) or
                            (age < 0 and day == 9 and 'today' in got[3].lower())):
                        problems.append((south, day, age, got))
                page.clock.set_system_time(CLOCK)
                page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        ctx.close()
        assert not errors and not problems, (errors, problems)
        print('PASS Main and Baja color dates on the latest and selected files', flush=True)
        return
    if fault=='missing':
        row = days[-2]
        page.evaluate("""async ([url,raw])=>{
          const c=await caches.open("color-example");
          await c.put(url,new Response(raw));
        }""", [BASE+'data/temp-loop/color-baja/'+row['file'],files[row['file']].decode()])
    page.evaluate('void sfcT.map.setView([27.55,-115.5],8,{animate:false})')
    stamp = page.locator('#stamp')
    if fault=='missing':
        page.evaluate("chlTest.shelf('temps')")
        shelf=page.locator('#wbShelf')
        shelf.locator('[role=status]').filter(has_not_text="Loading").wait_for(timeout=8000)
        assert shelf.locator('[data-color-day]').count()==7, shelf.inner_text()
        assert 'Dec 10' in shelf.locator('[role=status]').inner_text()
        assert not shelf.locator('[data-color-day].on').count()
        shelf.locator('[data-color-day="2026-12-09"]').tap()
        stamp.filter(has_text="Dec 9").wait_for(timeout=5000)
        assert 'estimate' in stamp.inner_text() and not errors, errors
        ctx.close()
        print('PASS earlier saved estimate after latest failed',width,flush=True)
        return
    stamp.filter(has_text="Dec 10").wait_for()
    assert 'estimate' in stamp.inner_text().lower(), stamp.inner_text()
    assert 'Dec 10 · 1 day old' in stamp.inner_text(), stamp.inner_text()
    assert page.evaluate('sfcT.colorReading(27.4791666667,-115.5208333333)') is None
    assert 'mg/m³' not in page.evaluate('chlTest.read(27.4791666667,-115.5208333333)')
    before = page.evaluate('chlTest.read(27.55,-115.5)')
    assert 'estimate' in before and 'Dec 10' in before and 'seen' not in before, before
    if fault=='refresh':
        page.evaluate("chlTest.refresh()")
        assert 'estimate' in stamp.inner_text().lower() and 'Dec 10' in stamp.inner_text(),stamp.inner_text()
        assert page.evaluate('chlTest.read(27.55,-115.5)')==before and not errors,errors
        ctx.close()
        print('PASS northern refresh without color',width,flush=True)
        return
    page.evaluate("chlTest.set([.05,.5]);chlTest.shelf('temps')")
    shelf = page.locator('#wbShelf')
    def pick(n):
        return shelf.locator(f'[data-color-day="2026-12-{n:02}"]')
    assert not pick(11).count()
    play = shelf.locator('[data-color-play]')
    play.tap()
    for d in (4,5):
        stamp.filter(has_text=f'Dec {d}').wait_for()
        assert 'estimate' in stamp.inner_text() and 'Stop' in play.inner_text()
        assert page.evaluate('chlTest.range()') == [math.log10(.05), math.log10(.5)]
    play.tap()
    pick(8).tap()
    stamp.filter(has_text='Dec 8').wait_for()
    assert 'Dec 8' in page.evaluate('chlTest.read(27.55,-115.5)')
    assert 'Dec 8 · 3 days old' in stamp.inner_text(), stamp.inner_text()
    assert 'estimate' in shelf.inner_text() and 'clear view' not in shelf.inner_text()
    assert page.evaluate('chlTest.range()') == [math.log10(.05), math.log10(.5)]
    if os.getenv('COLOR_SHOTS'):
        page.wait_for_timeout(500)
        page.screenshot(path=os.path.join(os.environ['COLOR_SHOTS'], f'baja-{width}.png'))
    pick(7).tap()
    shelf.locator('[role=status]').filter(has_text='Dec 7').wait_for()
    assert 'Dec 8' in stamp.inner_text()
    with page.expect_request("**/color-baja/2026-12-06.*"):
        pick(6).tap()
    page.evaluate('void sfcT.map.setView([33.07,-118.32],8,{animate:false})')
    pick(11).wait_for()
    r, raw = held.pop()
    r.fulfill(body=raw,content_type='application/json')
    pick(9).tap()
    stamp.filter(has_text='Color Dec 9').wait_for()
    assert 'estimate' not in stamp.inner_text().lower()
    assert not errors, errors
    ctx.close()
    print('PASS Baja color days', width, flush=True)


if __name__ == '__main__':
    files = archive()
    with sync_playwright() as p:
        b = p.chromium.launch()
        check(b, files, 390, 844, False)
        check(b, files, 390, 844)
        check(b, files, 320, 568)
        baja(b,390,844)
        baja(b,320,568)
        baja(b,390,844,'dates')
        baja(b,390,844,'missing')
        baja(b,320,568,'refresh')
        b.close()
