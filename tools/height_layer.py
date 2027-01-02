"""Invented, on-device sea heights. No requests beyond the local test server."""
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

from map_waits import until

BASE = sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8796/'
CLOCK = datetime(2026,12,11,20,15,tzinfo=timezone.utc)


def grid():
    south, west = 21.9375, -120.5625
    def height(lat, lon):
        def hill(x, y):
            return math.exp(-((lat-x)**2 + (lon-y)**2)/.095)
        return round(235*(hill(32.125,-119.5)-hill(31.5,-118.75)+hill(33.38,-118.4)+hill(32.75,-117.24)+hill(26.5,-115.5)))
    return dict(v=1, region='both', lat0=south, lon0=west, nx=94, ny=101, res=.125,
                credit='Generated using E.U. Copernicus Marine Service Information', day='2026-12-11',
                mm=[height(south+j/8,west+i/8) for j in range(101) for i in range(94)])


def sparse_and_open(browser):
    """A 1 cm bump inside one contour band and a grid with no complete cells."""
    page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block',
                            timezone_id='America/Los_Angeles', reduced_motion='reduce')
    page.clock.set_fixed_time(CLOCK)
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,mode:'temps',under:'gray',screen:'day'}}))
        localStorage.setItem('sfc.'+k,JSON.stringify(v))""")
    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    field = grid()
    nx = field['nx']
    field['mm'] = [None if i//nx%2 else x for i,x in enumerate(field['mm'])]
    page.route('**/data/sea-height.json',lambda r:r.fulfill(json=field))
    page.goto(BASE,wait_until='domcontentloaded')
    page.locator('body[data-ready="1"]').wait_for()
    page.locator('#mapTile').click()
    page.evaluate("void sfcT.map.setView([31.82,-119.17],8,{animate:false})")
    def toggle():
        page.locator('#btnLayers').click()
        page.locator('#seaOpt button').click()
        page.locator('#optClose').click()
    def show():
        with page.expect_event('requestfinished', predicate=lambda r:r.url.endswith('/data/sea-height.json')):
            toggle()
        # Let the app consume the response and finish its synchronous draw.
        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))")
        page.locator('#seaNote b').filter(has_not_text='Loading').wait_for()
        return page.locator('#seaNote').inner_text(), page.locator('.seaTurn').all_text_contents()
    sparse = show()
    toggle()
    # Two opposite extrema on a flat field, both below the next contour.
    mm = field['mm'] = [25]*len(field['mm'])
    a,b = 81*nx+9, 76*nx+14
    mm[a],mm[b] = 35,15
    flat = show()
    toggle()
    # A partial rim around each center is not a closed contour.
    mm[a],mm[b] = 75,-25
    mm[a+2] = mm[b+2] = None
    mm[a+1],mm[b+1] = 65,-15
    broken = show()
    toggle()
    mm[a+2] = mm[b+2] = 25
    closed = show()
    page.close()
    print('Sea height cases',sparse,flat,broken,closed,flush=True)
    assert 'not available' in sparse[0].lower() and not sparse[1], sparse
    assert not flat[1] and 'offshore eddies' not in flat[0], flat
    assert not broken[1], broken
    assert {'High','Low'} <= set(closed[1]), closed


def saved_refresh(browser):
    ctx=browser.new_context(viewport=dict(width=390,height=844),service_workers='block',
                            timezone_id='America/Los_Angeles',is_mobile=True,has_touch=True)
    page=ctx.new_page()
    page.set_default_timeout(15000)
    page.clock.set_fixed_time(CLOCK.replace(day=12,hour=7,minute=59))
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,mode:'temps',under:'gray',speed:20,cur:'off',ov:'temp'}}))
        localStorage.setItem('sfc.'+k,JSON.stringify(v))""")
    calls, errors, held = [], [], []
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def serve(r):
        calls.append(1)
        if len(calls)==1: r.fulfill(json=dict(grid(),day='2026-12-10'),headers={'X-SFC-Saved':'1'})
        elif len(calls)==2: r.fulfill(json=grid())
        elif len(calls)==3: r.fulfill(json=dict(grid(),day='2026-12-12'))
        elif len(calls)==5: held.append(r)
        elif len(calls)==6: r.fulfill(json=dict(grid(),day='2026-12-13'))
        else: r.fulfill(json=grid())  # successful response, older than the retained map
    page.route('**/data/sea-height.json',serve)
    page.goto(BASE,wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]',timeout=30000)
    page.evaluate("document.querySelector('#mapTile').click()")
    note=page.locator('#seaNote b')
    toggle="document.querySelector('#seaOpt button').click()"
    page.evaluate(toggle)
    note.filter(has_text='Dec 10').wait_for()
    saved=note.inner_text()
    refresh="document.querySelector('[data-refresh]').click()"
    page.evaluate(refresh)
    page.locator("[data-refresh].spin").first.wait_for(state="detached",timeout=30000)
    after=(len(calls),note.inner_text())
    page.clock.set_fixed_time(CLOCK.replace(day=12,hour=8,minute=1))
    wake="document.dispatchEvent(new Event('visibilitychange'))"
    page.evaluate(wake)
    page.evaluate(wake)
    page.wait_for_timeout(650)
    midnight=(len(calls),note.inner_text())
    print('worker, refresh, midnight',saved,after,midnight,flush=True)
    assert 'saved' in saved.lower(), saved
    assert after[0]==2 and 'Dec 11' in after[1] and 'saved' not in after[1].lower(), after
    assert midnight[0]==3 and 'Dec 12' in midnight[1], midnight
    page.evaluate(refresh)
    page.locator("[data-refresh].spin").first.wait_for(state="detached",timeout=30000)
    assert len(calls)==4 and 'Dec 12' in note.inner_text() and 'saved' in note.inner_text().lower()
    page.evaluate(toggle)
    page.evaluate(refresh)
    page.locator("[data-refresh].spin").first.wait_for(state="detached",timeout=30000)
    assert len(calls)==4 and not errors, (len(calls),errors)
    # A request starting before midnight must not count as tomorrow's check.
    page.clock.set_fixed_time(CLOCK.replace(day=13,hour=7,minute=59))
    with page.expect_request('**/data/sea-height.json'):
        page.evaluate(toggle)
    page.clock.set_fixed_time(CLOCK.replace(day=13,hour=8,minute=1))
    page.evaluate(wake)
    page.evaluate(wake)
    assert len(calls)==5
    with page.expect_event("requestfailed",predicate=lambda r:r.url.endswith('/data/sea-height.json')):
        held[0].abort()
    page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done())))")
    page.evaluate(wake)
    page.evaluate(wake)
    page.wait_for_timeout(650)
    assert len(calls)==6 and 'Dec 13' in note.inner_text(), (len(calls),note.inner_text())
    assert not errors, errors
    ctx.close()
    print('PASS saved height, one request per refresh and Pacific midnight',flush=True)


def check(browser, w, h):
    if w==390: sparse_and_open(browser)
    ctx=browser.new_context(viewport=dict(width=w,height=h),device_scale_factor=2,has_touch=True,
                            is_mobile=True,service_workers='block',timezone_id='America/Los_Angeles')
    page=ctx.new_page()
    page.set_default_timeout(15000)
    page.clock.set_fixed_time(CLOCK)
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,breaks:false,iso:false,mode:'temps',under:'gray',screen:'SCREEN',
        speed:20,cur:'off',ov:'temp'}}))localStorage.setItem('sfc.'+k,JSON.stringify(v))""".replace("SCREEN","day" if w==390 else "night"))
    errors, calls = [], []
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def enable(r):
        s = r.fetch().text()
        s, n = re.subn(r'seaHeight:\s*(?:false|true|![01])\b', 'seaHeight:true', s, count=1)
        assert n, "Missing seaHeight switch"
        r.fulfill(body=s,content_type='application/javascript')
    data=grid()
    data['prior']=dict(data,day='2026-12-10')
    def photo(name):
        if os.getenv('HEIGHT_SHOTS'):
            page.screenshot(path=os.path.join(os.environ['HEIGHT_SHOTS'], f"{name}-{w}.png"))
    def serve(r):
        if not calls:
            calls.append(0)
            r.fulfill(json=dict(v=1, region='both', day=None, attempt='2026-12-11'))
            return
        calls.append(1)
        if len(calls)==2: r.fulfill(json=data)
        elif len(calls)==3: r.fulfill(json=dict(data,mm=[2000]*len(data['mm'])))
        else: r.abort()
    page.route('**/app.js',enable)
    page.route('**/data/sea-height.json',serve)
    page.goto(BASE,wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]',timeout=30000)
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("void sfcT.map.setView([31.82,-119.17],8,{animate:false})")
    if w==320:
        page.add_style_tag(content='#seaOpt *,#seaNote *{font-size:22px!important}')
    def toggle():
        page.locator('#btnLayers').click()
        page.locator('#seaOpt button').click()
        page.locator('#optClose').click()
    note=page.locator('#seaNote')
    assert not calls and note.is_hidden()
    assert page.locator("#seaOpt button").count()==1
    toggle()
    page.wait_for_timeout(650)
    assert 'not available' in note.inner_text().lower(), note.inner_text()
    assert page.locator('.seaContour, .seaTurn').count()==0
    toggle()
    # 8 PM on Dec 10 in California, already Dec 11 in UTC.
    page.clock.set_fixed_time(CLOCK.replace(hour=4))
    toggle()
    page.wait_for_timeout(750)
    assert 'Dec 10' in note.inner_text() and 'Dec 11' not in note.inner_text(), note.inner_text()
    page.clock.set_fixed_time(CLOCK.replace(hour=8,minute=1))
    page.evaluate("void sfcT.map.fire('moveend')")
    note.get_by_text('Dec 11',exact=False).first.wait_for()
    assert 'Copernicus' in note.inner_text()
    photo("main")
    original=page.evaluate("document.documentElement.dataset.sd")
    page.evaluate("document.documentElement.dataset.sd='nv'")
    assert '#sdnv' in note.evaluate("n=>getComputedStyle(n).filter"), 'unfiltered sea height note'
    assert page.locator('.seaTurn').first.evaluate("n=>getComputedStyle(n).filter.includes('sdnv')")
    assert not page.locator('#map').evaluate("n=>getComputedStyle(n).filter.includes('sdnv')")
    page.evaluate("v=>{document.documentElement.dataset.sd=v}",original)
    page.locator('.seaTurn').first.wait_for()
    assert page.locator('.seaContour').count()>0
    assert {'High','Low'} <= {e.strip() for e in page.locator('.seaTurn').all_text_contents()}
    assert note.evaluate("n=>n.scrollWidth<=n.clientWidth+1")
    # Include synthetic peaks on Catalina and the mainland. Inspect every
    # segment, including ones outside the viewport, against the chart coast.
    stats = page.evaluate("""() => {
        const edges=[];
        for (let i=0;i<8;i++) {
          const at=j=>[32+.16*Math.cos(j*Math.PI/4),-119+.16*Math.sin(j*Math.PI/4)];
          edges.push({level:50,pair:[at(i),at(i+1)],near:false});
        }
        const result=sfcT.heightCurve(edges);
        let max=0, miss=0;
        result.forEach((points,k)=>{
          const [a,b]=edges[k].pair;
          for(const [p,q] of points){
            const x=b[0]-a[0], y=b[1]-a[1];
            const t=Math.max(0,Math.min(1,((p-a[0])*x+(q-a[1])*y)/(x*x+y*y)));
            max=Math.max(max,Math.hypot(p-a[0]-x*t,q-a[1]-y*t));
          }
          if(points[0]!==a || points.at(-1)!==b) miss++;
        });
        return [max,miss,result.length];
    }""")
    assert 0<stats[0]<=.0625 and stats[1:]==[0,8], stats
    count, distance = page.evaluate("""() => {
        let count=0, distance=Infinity;
        sfcT.map.eachLayer(l => {
          if(l.options.className!=='seaContour'||l.options.weight!==4) return;
          for(const pair of l.getLatLngs()) for(const p of pair) {
            if(p.lat<30.3) continue;
            count++;
            distance=Math.min(distance,sfcT.landDist(p).any);
          }
        });
        return [count,distance];
    }""")
    assert count>0 and distance>=15, (count,distance)
    print('Shore check',count,'points, minimum nm',distance,flush=True)
    for age in (2,5,8):
        page.clock.set_fixed_time(CLOCK+timedelta(days=age))
        page.evaluate("void sfcT.map.fire('moveend')")
        photo(f"age{age}")
        text=note.inner_text().lower()
        assert 'dec 11' in text and ('old' in text)==(age>=5), text
        assert ('hidden' in text)==(age>7), text
        assert (page.locator('.seaContour').count()>0)==(age<=7)
    page.clock.set_fixed_time(CLOCK)
    toggle()
    assert note.is_hidden()
    toggle()
    page.wait_for_timeout(450)
    assert 'Dec 11' in note.inner_text() and len(calls)==3
    page.evaluate("void sfcT.map.setView([26.5,-115.5],8,{animate:false})")
    photo("baja")
    page.locator('.seaTurn').filter(has_text='High').first.wait_for()
    toggle()
    ctx.set_offline(True)
    toggle()
    page.wait_for_timeout(400)
    assert 'Dec 11' in note.inner_text() and 'saved' in note.inner_text().lower()
    assert not errors, errors
    print('PASS sea height',w,h,flush=True)
    ctx.close()


def combined(browser, w, h):
    """One temperature day, measured currents, wind and Go To over the same offshore pair."""
    import base64
    import hashlib
    import json
    page = browser.new_page(viewport=dict(width=w, height=h), device_scale_factor=2, has_touch=True,
                            is_mobile=True, service_workers='block', timezone_id='America/Los_Angeles',
                            reduced_motion='reduce')
    page.set_default_timeout(9000)
    page.clock.install(time=CLOCK)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script("""for (const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,breaks:false,iso:false,buoys:false,spots:false,mode:'temps',under:'gray',screen:'SCREEN',
        speed:20,cur:'off',ov:'temp',legMini:true,tempColors:[60,69]}})) localStorage.setItem('sfc.'+k,JSON.stringify(v));
        Object.defineProperty(navigator, 'onLine', {get:()=>true});""".replace("SCREEN", "night" if w == 320 else "day"))
    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())

    def enable(r):
        js = r.fetch().text()
        for key in ('twentyDays', 'tempColors', 'seaHeight'):
            js, count = re.subn(key + r':\s*(?:false|true|![01])\b', key + ':true', js, count=1)
            assert count, 'Missing switch: '+key
        js = js.rsplit('})();', 1)[0] + """;window.layersTrial={shelf,pickDay,startNav,stopNav,navHide,
            sources:()=>[!!C,!!W,dayOn()?.day || null], grid:()=>G};})();"""
        r.fulfill(body=js, content_type='application/javascript')

    page.route('**/app.js', enable)
    page.route('**/data/sea-height.json*', lambda r: r.fulfill(json=grid()))
    page.goto(BASE, wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]', timeout=35000)
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("void sfcT.map.setView([31.82,-119.17],8,{animate:false})")
    g = page.evaluate("layersTrial.grid()")
    day = '2026-12-08'
    temp = 't8:' + base64.b64encode(bytes([100]) * (g['nx'] * g['ny'])).decode()
    raw = json.dumps(dict(day=day, region='main', grid=g, temp=temp, v=1, brk=[], clear=68)).encode()
    name = day + '.' + hashlib.sha256(raw).hexdigest()[:16] + '.json'
    index = dict(v=1, region='main', days=[dict(day=day,file=name,bytes=len(raw))], missing=[])
    # A selected pass adds the time row and a cloud key above the nautical scale.
    at = "2026-12-11T19:00Z"
    reading = dict(t=at, day=at[:10], sat="NOAA-20", seen=42, credit="Example", grid=g,
                   buoys=dict(n=5, mid=.1), t16="t16:" + base64.b64encode(bytes([135]) * (g["nx"] * g["ny"])).decode())
    body = json.dumps({"v":1, "pass":reading}).encode()
    file = at[:10] + "." + hashlib.sha256(body).hexdigest()[:16] + ".json"
    index.update(passDays=[at[:10]], passes=[dict(t=at, day=at[:10], seen=42, file=file, bytes=len(body))])
    page.route('**/data/temp-loop/main/' + file, lambda r: r.fulfill(body=body, content_type='application/json'))
    page.route('**/data/temp-loop/main/index.json*', lambda r: r.fulfill(json=index))
    page.route('**/data/temp-loop/main/' + name, lambda r: r.fulfill(body=raw, content_type='application/json'))
    until(page, "() => layersTrial.sources().slice(0,2).every(Boolean)", timeout=9000)
    elapsed = page.evaluate("""async () => {
        const start = performance.now();
        document.querySelector('#seaOpt button').click();
        while (!document.querySelector('.seaContour')) {
            if (performance.now()-start > 10000) throw Error('No lines');
            await new Promise(requestAnimationFrame);
        }
        await new Promise(requestAnimationFrame);
        return Math.round(performance.now()-start);
    }""")
    print('Sea height to first frame', w, elapsed, 'ms', flush=True)
    note = page.locator('#seaNote')

    collisions = []

    def inspect(stage):
        page.wait_for_timeout(400)
        assert note.is_visible() and 'Dec 11' in note.inner_text(), stage
        assert page.locator('.seaContour').count(), stage
        assert page.locator('#legend .keystrip:visible').count() <= 1, stage
        overlaps = page.evaluate("""() => {
            const controls = document.querySelectorAll(
                '#views, #seaNote, #stamp, #wbShelf, #wxBar, #scaleNm, .borderlbl, #tools button');
            const hits = [];
            for (const el of document.querySelectorAll('.seaTurn')) {
                if (!el.offsetWidth || getComputedStyle(el).visibility === 'hidden') continue;
                const a = el.getBoundingClientRect();
                for (const other of controls) {
                    const b = other.getBoundingClientRect();
                    if (b.width && b.height && b.top < a.bottom && b.left < a.right &&
                        b.bottom > a.top && b.right > a.left) hits.push([el.innerText, other.id || other.className]);
                }
            }
            const note=document.querySelector('#seaNote').getBoundingClientRect();
            for (const id of ['scaleNm','navBack']) {
                const box=document.getElementById(id).getBoundingClientRect();
                if (box.width && box.height && box.left<note.right && box.right>note.left &&
                    box.top<note.bottom && box.bottom>note.top) hits.push(['seaNote',id]);
            }
            return hits;
        }""")
        if overlaps:
            collisions.append((stage, w, overlaps))
        if os.getenv('HEIGHT_SHOTS'):
            page.screenshot(path=os.path.join(os.environ['HEIGHT_SHOTS'], f"{stage}-{w}.png"))

    inspect('height')
    page.evaluate("layersTrial.shelf('temps')")
    page.locator('#wbShelf [data-pass]').first.evaluate("b=>b.click()")
    page.locator('#wbShelf [data-pass][aria-pressed=true]').wait_for()
    inspect('pass')
    page.evaluate("layersTrial.pickDay('temps','2026-12-08')")
    inspect('days')
    assert "Dec 8" in page.locator('#stamp').inner_text()
    page.evaluate("layersTrial.shelf(null);document.querySelector('#btnCur').click()")
    # On moveend new eddy labels replace the fitted ones. Until the next
    # placement pass they must not cover the border or another fixed label.
    early = page.evaluate("""() => {
        sfcT.map.panBy([1,0], {animate:false});
        const turns = [...document.querySelectorAll('.seaTurn')];
        return [turns.length, turns.filter(el => getComputedStyle(el).visibility !== 'hidden')
            .map(el => el.innerText)];
    }""")
    assert early[0] and not early[1], ('unplaced eddies', early)
    until(page, """() => [...document.querySelectorAll('.seaTurn')].some(el =>
        el.offsetWidth && getComputedStyle(el).visibility === 'visible')""", timeout=9000)
    inspect('currents')
    assert page.evaluate("layersTrial.sources()[2]") == day
    page.evaluate("document.querySelector('[data-mode=wind]').click()")
    inspect('wind')
    assert "Wind" in page.locator('#legend').inner_text()
    page.evaluate("document.querySelector('[data-mode=gray]').click()")
    page.evaluate("layersTrial.startNav([31.9,-119.12],'Example')")
    page.wait_for_timeout(450)
    assert page.evaluate("layersTrial.sources()[2]") is None
    assert note.is_visible() or not page.locator('.seaContour, .seaTurn').count(), "Sea height must stay dated"
    page.evaluate("layersTrial.navHide(true)")
    inspect('full')
    page.evaluate("layersTrial.stopNav()")
    inspect('return')
    assert not errors, errors
    print('Label overlaps', collisions, flush=True)
    print('Combined layers passed', w, h, flush=True)
    page.close()
    return collisions


def night_panel(browser):
    """The panel follows Night vision, the chart beneath keeps its colors."""
    page = browser.new_page(viewport=dict(width=320, height=568), is_mobile=True, has_touch=True,
                            timezone_id='America/Los_Angeles', service_workers='block')
    page.clock.set_fixed_time(CLOCK + timedelta(days=5))
    page.add_init_script("""for (const [key,val] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,mode:'temps',screen:'night',nightRed:true}}))
        localStorage.setItem('sfc.'+key,JSON.stringify(val))""")
    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.route('**/data/sea-height.json',lambda r:r.fulfill(json=grid()))
    page.goto(BASE,wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]')
    page.locator('#mapTile').click()
    page.locator('#btnLayers').click()
    page.locator('#seaOpt button').click()
    page.locator('#optClose').click()
    note = page.locator('#seaNote')
    def inspect(stage):
        note.get_by_text('OLD',exact=False).wait_for()
        assert '5 days' in note.inner_text()
        assert note.evaluate("n=>n.scrollWidth<=n.clientWidth+1 && n.getBoundingClientRect().bottom<=innerHeight")
        assert page.locator('html').get_attribute('data-sd') == 'nv'
        assert '#sdnv' in note.evaluate("n=>getComputedStyle(n).filter"), stage
        assert '#sdnv' not in page.locator('#map').evaluate("n=>getComputedStyle(n).filter")
        if os.getenv('HEIGHT_SHOTS'):
            page.screenshot(path=os.path.join(os.environ['HEIGHT_SHOTS'], stage+'.png'))
    inspect('night-start')
    page.get_by_role("tab",name=re.compile(r"^Bottom:")).click()
    page.locator('#b3dMenu').click()
    page.locator('#b3dScreen').wait_for()
    page.locator('#b3dBack').click()
    page.locator('#b3dScreen').wait_for(state='hidden')
    inspect('night-return')
    page.close()
    print('Night vision warning at startup and after 3-D passed',flush=True)


def large_letters(browser, screen):
    ctx = browser.new_context(viewport=dict(width=320, height=568), device_scale_factor=2, has_touch=True,
                              is_mobile=True, service_workers="block", timezone_id="America/Los_Angeles")
    page = ctx.new_page()
    page.set_default_timeout(9000)
    page.clock.set_fixed_time(CLOCK)
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
        state:{port:2,breaks:false,iso:false,mode:'temps',under:'gray',screen:'SCREEN',nightRed:RED,
        speed:20,cur:'off',ov:'temp',legMini:true,tempColors:[62.25,68.75]}}))
        localStorage.setItem('sfc.'+k,JSON.stringify(v))""".replace("SCREEN","night" if screen=="nv" else screen)
        .replace("RED", "true" if screen=="nv" else "false"))
    errors = []
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.route('**/data/sea-height.json*',lambda r:r.fulfill(json=grid()))
    days = [dict(day=f"2026-12-{i:02}",file=f"2026-12-{i:02}.123456789abcdef0.json",bytes=120) for i in range(1,11)]
    page.route("**/data/temp-loop/main/index.json*",lambda r:r.fulfill(json=dict(v=1,region="main",days=days,missing=[])))
    page.goto(BASE,wait_until="domcontentloaded")
    page.wait_for_selector('body[data-ready="1"]',timeout=30000)
    page.evaluate("document.querySelector('#mapTile').click();void sfcT.map.setView([31.82,-119.17],8,{animate:false})")
    page.evaluate("""() => {
        document.querySelector('#btnLayers').click();
        document.querySelector('#seaOpt button').click();
        document.querySelector('#optClose').click();
    }""")
    page.locator("#seaNote").wait_for()
    page.evaluate("document.querySelector('#tempsDay').click()")
    page.locator("#wbShelf [data-day='2026-12-01']").wait_for()
    async_size = """async scale=>{
      document.documentElement.style.webkitTextSizeAdjust=scale+'%';
      await document.fonts.ready;
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
      return ['#wbShelf .dayRow button','#seaNote small'].map(s=>parseFloat(getComputedStyle(document.querySelector(s)).fontSize));
    }"""
    assert page.locator("html").get_attribute("data-sd") == screen
    before = page.evaluate(async_size, 100)
    after = page.evaluate(async_size, 200)
    assert all(abs(b-2*a)<.1 for a,b in zip(before,after)), (before,after)
    def examine(query, phase=None):
        page.wait_for_timeout(300)
        if os.getenv("LARGE_SHOTS"):
            page.screenshot(path=os.path.join(os.environ["LARGE_SHOTS"],screen+query[1:]+".png"))
        errors.extend(page.evaluate("""async ([query,phase])=>{
          const panel=document.querySelector(query), box=e=>e.getBoundingClientRect();
          const failures=[], name=e=>(e.innerText || e.tagName).slice(0,20);
          if(document.documentElement.dataset.sd==='nv' && ['#seaNote','#tempColors'].includes(query)
              && !getComputedStyle(panel).filter.includes('sdnv')) failures.push([query,'no red filter']);
          if(!['#modes','#waterBtns','#fcRow'].includes(query) && panel.scrollWidth>panel.clientWidth+1) failures.push([query,'wide',panel.scrollWidth,panel.clientWidth]);
          if(query==='#seaNote' && (box(panel).bottom>innerHeight || box(panel).height<44))
            failures.push(['note cut',box(panel).bottom]);
          const overlaps=(a,b)=>a.top<b.bottom-1 && a.bottom>b.top+1 && a.left<b.right-1 && a.right>b.left+1;
          if(query==='#seaNote') {
            const heading=box(panel.querySelector('b')), bounds=box(panel);
            if(heading.bottom>bounds.bottom) failures.push(['note heading cut',phase,
              {panel:bounds.toJSON(),heading:heading.toJSON(),fontStatus:document.fonts.status}]);
            for(const edge of [0,panel.scrollHeight]) {
              panel.scrollTop=edge;
              const credit=panel.querySelector('small');
              const y=edge ? box(credit).bottom-4 : box(panel.querySelector('b')).top+4;
              if(!panel.contains(document.elementFromPoint(box(panel).left+15,y))) failures.push(['note obscured',y]);
            }
            panel.scrollTop=0;
            for(const el of document.querySelectorAll('#tools button, #wbShelf, #scaleNm, #fcRow, #stamp, #legend')){
              if(el.offsetHeight && overlaps(box(el),box(panel))) failures.push(['note under',el.id]);
            }
          }
          if(query==='#wbShelf'){
            const row=panel.querySelector('.dayRow button'), b=box(row);
            if(b.top<box(panel).top || b.bottom>box(panel).bottom) failures.push(['date cut',b.height,box(panel).height]);
          }
          if(query==='#tempColors') {
            for(const e of panel.querySelectorAll('button')){
              if(box(e).bottom>box(panel).bottom) failures.push([name(e),'below panel']);
            }
          }
          for(const e of panel.querySelectorAll('button')){
            if(!e.getClientRects().length && ['#waterBtns','#fcRow'].includes(query)) continue;
            e.scrollIntoView({block:'nearest',inline:'center',behavior:'instant'});
            await new Promise(r=>requestAnimationFrame(r));
            const b=box(e);
            if(b.width<44 || b.height<44) failures.push([name(e),'small',b.width,b.height]);
            if(e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1) failures.push([name(e),'cut']);
            if(e.id==='btnFc'){
              // A tall font can cross the top edge without increasing scrollHeight.
              for(const line of e.children){
                const text=document.createRange();
                text.selectNodeContents(line);
                const r=box(text), top=b.top+e.clientTop;
                if(r.top<top || r.bottom>top+e.clientHeight) failures.push([name(line),'outside forecast button']);
              }
            }
            const x=b.x+b.width/2,y=b.y+b.height/2;
            if(!e.contains(document.elementFromPoint(x,y))) failures.push([name(e),'covered',x,y]);
          }
          return failures;
        }""",[query,phase]))
    examine("#seaNote", "days open")
    examine("#wbShelf")
    page.evaluate("document.querySelector('#tempsDay').click()")
    # Enlarging the warning can move the key without changing its height.
    page.evaluate(async_size, 100)
    page.wait_for_timeout(300)
    page.evaluate(async_size, 200)
    examine('#seaNote', 'days closed')
    if screen == 'sun':
        # Wider glyphs can wrap the source heading onto a fourth line.
        wide = page.add_style_tag(content='#seaNote b {letter-spacing:1.2px}')
        page.evaluate('document.fonts.ready.then(() => true)')
        examine('#seaNote', 'wide heading')
        # Check a shorter visible area with the same doubled text.
        page.set_viewport_size(dict(width=320, height=548))
        examine('#seaNote', 'wide heading at 320x548')
        page.set_viewport_size(dict(width=320, height=568))
        wide.evaluate('e => e.remove()')
    examine('#modes')
    examine('#waterBtns')
    examine('#fcRow')
    page.locator('#legend .keystrip > i').click()
    page.locator('#tempColors [data-custom]').click()
    examine("#tempColors")
    print("200%",screen,before,after,errors,flush=True)
    ctx.close()
    return errors


if __name__=='__main__':
    with sync_playwright() as p:
        b=p.chromium.launch()
        night_panel(b)
        saved_refresh(b)
        for size in ((390,844),(320,568)):check(b,*size)
        overlaps = [hit for size in ((390,844),(320,568)) for hit in combined(b,*size)]
        assert not overlaps, overlaps
        issues = [e for look in ('day','sun','night','nv') for e in large_letters(b,look)]
        assert not issues, issues
        b.close()
