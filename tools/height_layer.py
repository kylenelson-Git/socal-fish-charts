"""Invented, on-device sea heights. No requests beyond the local test server."""
import math
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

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


def check(browser, w, h):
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
        s, n = re.subn(r'seaHeight:\s*(?:false|!1)', 'seaHeight:true', s, count=1)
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
    assert 'Dec 11' in note.inner_text()
    assert not errors, errors
    print('PASS sea height',w,h,flush=True)
    ctx.close()


if __name__=='__main__':
    with sync_playwright() as p:
        b=p.chromium.launch()
        for size in ((390,844),(320,568)):check(b,*size)
        b.close()
