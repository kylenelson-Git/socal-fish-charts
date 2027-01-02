"""Offline chart print checks with invented fields. Run with run_gate.py --only print_chart.py."""
import asyncio
import base64
import datetime
import hashlib
import json
import os
from playwright.async_api import async_playwright

from map_waits import until_async
from test_plan_short import open_plan, DEC, choose, errors

async def leave_play(browser):
    """An angler leaves Play running, makes a plan and opens Print twice."""
    from test_trip_restrictions import to_plan
    page = await open_plan(browser, DEC)
    await page.set_viewport_size(dict(width=320, height=568))
    await page.evaluate("""() => {
      sfcT.plan.enablePrint(); sfcT.plan.enableChart?.();
      sfcT.S.mode='temps'; sfcT.S.ov='temp';
      sfcT.home.go('map'); sfcT.map.setView([33,-118],9,{animate:false});
    }""")
    grid = await page.evaluate("fetch('data/app.json').then(r=>r.json()).then(d=>d.grid)")
    index = dict(v=1, region='main', days=[], passes=[], missing=[])
    files = {}
    for i in (6, 7, 8, 9):
        day = f'2026-12-{i:02}'
        packed = base64.b64encode(bytes([110+i]) * (grid['nx']*grid['ny'])).decode()
        raw = json.dumps(dict(v=1, region='main', day=day, grid=grid, brk=[], clear=80, temp='t16:'+packed)).encode()
        name = day+'.'+hashlib.sha256(raw).hexdigest()[:16]+'.json'
        index['days'].append(dict(day=day, file=name, bytes=len(raw)))
        files[name] = raw

    async def history(route):
        name = route.request.url.split('?')[0].split('/')[-1]
        if name == 'index.json':
            await route.fulfill(json=index)
        else:
            await route.fulfill(body=files[name], content_type='application/json')
    await page.route('**/data/temp-loop/main/**', history)
    await page.evaluate("document.querySelector('#tempsDay').click()")
    await page.locator('#wbShelf .dayPlay').tap()
    await until_async(page, "sfcT.layers.reading(33,-118).day==='2026-12-06'", timeout=10000)
    await to_plan(page)
    await page.evaluate(choose('Halibut'))
    await page.locator('#planPrint').wait_for()
    days = []
    for _ in range(2):
        await page.evaluate("document.querySelector('#planPrint').click()")
        label = await page.locator('#tripPaper canvas').get_attribute('aria-label')
        days.append(next(line for line in label.splitlines() if 'Chart day' in line))
        await page.locator('#paperClose').click()
        await page.wait_for_timeout(1700)  # longer than Play's 1.4-second frame
    await page.evaluate("sfcT.home.go('map')")
    await page.wait_for_timeout(1600)
    returned = await page.evaluate("sfcT.layers.reading(33,-118).day")
    assert all('Sun, Dec 6' in label for label in days) and returned == '2026-12-06', (days, returned)
    assert 'Stop' not in await page.locator('#wbShelf .dayPlay').inner_text()

    # The tab bar and browser history both change sections without a Home tap.
    for via in ('tab', 'back', 'background', 'pagehide'):
        # history.back() queues a traversal. Let Play's first read finish on
        # Map so the two actions cannot race before the popstate event.
        if via == 'back':
            previous = await page.evaluate("sfcT.layers.reading(33,-118).day")
        await page.locator('#wbShelf .dayPlay').tap()
        if via == 'back':
            await until_async(page, "sfcT.layers.reading(33,-118).day !== " + json.dumps(previous))
        await until_async(page, "document.querySelector('#wbShelf .dayPlay')?.innerText.includes('Stop')")
        selected = await page.evaluate("""how => {
          const day = sfcT.layers.reading(33,-118).day;
          if (how === 'tab') document.querySelector('#hbar [data-bar=plan]').click();
          if (how === 'back') history.back();
          if (how === 'background') {
            Object.defineProperty(document,'hidden',{value:true,configurable:true});
            document.dispatchEvent(new Event('visibilitychange'));
            delete document.hidden;
            document.dispatchEvent(new Event('visibilitychange'));
          }
          if (how === 'pagehide') window.dispatchEvent(new Event('pagehide'));
          return day;
        }""", via)
        if via in ('tab','back'):
            await until_async(page, "document.body.dataset.sec !== 'map'")
            await page.evaluate("sfcT.home.go('map')")
        await until_async(page, "document.querySelector('#wbShelf .dayPlay')?.innerText.includes('Play')")
        await page.wait_for_timeout(1550)
        assert await page.evaluate("sfcT.layers.reading(33,-118).day") == selected, via
    await page.context.close()
    print('PASS leaving Play keeps the mapped day on two prints and on return')


async def preview(browser):
    from test_trip_restrictions import to_plan
    page = await open_plan(browser, DEC, marks=[dict(id='p', name='Example Shoal', type='pin', lat=33.03, lon=-118.82)])
    await page.evaluate("sfcT.plan.enablePrint(); sfcT.plan.enableChart?.()")
    await page.evaluate(choose("Halibut"))
    await page.locator("#planPrint").wait_for()
    await page.wait_for_timeout(600)
    assert await page.evaluate("!!sfcT.plan.paper()")
    async def show():
        await page.evaluate("document.querySelector('#planPrint').click()")
        assert await page.locator("#paperMap").count(), "Current map is missing"
        await page.locator('#tripPaper canvas').wait_for()
    async def close():
        await page.locator('#paperClose').click()
        await page.locator('#tripPaper').wait_for(state='detached')
    await show()
    assert await page.locator('#paperMap').count() == 1, 'Current map is missing'
    assert await page.locator('#paperSketch').get_attribute('aria-pressed') == 'true'
    await close()
    await page.evaluate("sfcT.S.mode='temps'; sfcT.S.ov='temp'; sfcT.home.go('map')")
    await until_async(page, "sfcT.map.getSize().x > 0 && sfcT.temp(33,-118) != null", timeout=12000)
    await page.evaluate("void sfcT.map.setView([33,-118.5],9,{animate:false})")
    await to_plan(page)
    await show()
    await page.evaluate("window.printed=false; window.print=()=>window.printed=true; 0")
    box = page.get_by_label('Show my spots on this page')
    canvas = page.locator('#tripPaper canvas')
    assert not await box.is_checked()
    assert await page.locator('#paperMap').get_attribute('aria-pressed') == 'true'
    assert await canvas.evaluate('c=>!!c.chartBox')
    assert 'Example Shoal' not in await canvas.get_attribute('aria-label')
    assert await page.evaluate("document.querySelector('#tripPaper').scrollWidth<=innerWidth")
    if folder := os.getenv("PRINT_CHART_SHOTS"):
        await page.screenshot(path=folder+"/color.png")
        await canvas.screenshot(path=folder+"/page.png")
    await page.locator('#paperInk').click()
    if folder:
        await page.screenshot(path=folder+"/ink.png")
    assert await canvas.evaluate("""c=>{
        const pixels=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
        for(let i=0;i<pixels.length;i+=4)if(pixels[i]!==pixels[i+1]||pixels[i]!==pixels[i+2])return false;
        return true;
    }""")
    await page.evaluate("""() => {
        Object.defineProperty(navigator,'canShare',{value:()=>true,configurable:true});
        Object.defineProperty(navigator,'share',{value:async ({files})=>window.chartPDF=await files[0].arrayBuffer(),configurable:true});
    }""")
    await page.locator('#paperShare').click()
    await until_async(page, '!!window.chartPDF', timeout=12000)
    assert await page.evaluate("""() => {
        const pdf=new TextDecoder().decode(window.chartPDF);
        return pdf.startsWith('%PDF') && pdf.includes('/Count 1') && pdf.includes('/MediaBox [0 0 612 792]');
    }""")
    await box.check()
    assert 'Example Shoal' in await canvas.get_attribute('aria-label')
    await close()
    await show()
    assert not await box.is_checked()
    assert 'Example Shoal' not in await canvas.get_attribute('aria-label')
    await page.set_viewport_size({"width":320,"height":568})
    assert await page.evaluate("""() => {
        const d=document.querySelector('#tripPaper');
        return d.scrollWidth<=innerWidth && [...d.querySelectorAll('button')].every(b=>b.scrollWidth<=b.clientWidth+1)
    }""")
    await page.locator('#paperSketch').click()
    assert not await canvas.evaluate('c=>!!c.chartBox')
    await page.evaluate("window.realPaint=CanvasRenderingContext2D.prototype.putImageData; CanvasRenderingContext2D.prototype.putImageData=function(...args){if(this.canvas.width===1632)throw Error('drawing failed'); return window.realPaint.apply(this,args)}; 0")
    await page.locator('#paperMap').click()
    assert 'Not for navigation' in await canvas.get_attribute('aria-label')
    assert await page.locator('#paperSketch').get_attribute('aria-pressed')=='true'
    assert not await page.evaluate('!!window.printed')
    await page.locator('#paperPrint').click()
    assert await page.evaluate('!!window.printed')
    await page.evaluate("CanvasRenderingContext2D.prototype.putImageData=window.realPaint; 0")
    await page.context.close()
    print("PASS current map, sketch fallback, ink, optional spots and privacy reset")

async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        await leave_play(browser)
        await preview(browser)
        page = await open_plan(browser, DEC)
        await page.evaluate("sfcT.plan.enablePrint()")
        await page.evaluate(choose("Halibut"))
        await page.wait_for_selector("#planShare", state="attached")
        await until_async(page, "sfcT.plan.paper()?.stops?.length", timeout=12000)
        assert await page.evaluate("typeof sfcT.plan.chart === 'function'"), "Missing offline chart renderer"
        # Each place's own wind and seas are on the page as on the screen, not only the harbor's. Invented lines.
        there = await page.evaluate('''() => {
          const said=['14–19 kn, seas to 6 ft at 9 s (the wind map’s, 8 hours old)', '8–12 kn, seas to 4 ft at 12 s'];
          const places=[...document.querySelectorAll('.planspots > li')], added=[];
          [said[0],said[1],said[0]].forEach((t,i)=>{
            const e=document.createElement('div'); e.className='fine planthere'; e.textContent='Forecast there: '+t; places[i].append(e); added.push(e);
          });
          document.querySelector('#planPrint').click();
          const text=document.querySelector('#tripPaper canvas').getAttribute('aria-label').replace(/\\s+/g,' ');
          document.querySelector('#paperClose').click(); added.forEach(e=>e.remove());
          return {said,text};
        }''')
        assert 'HARBOR WIND & SEAS' in there['text'], 'the wind beside the map must say it is the harbor’s'
        missing = [t for t in there['said'] if t not in there['text']]
        assert not missing, ('the printed page leaves out the forecast at a place', missing)
        assert there['text'].count(there['said'][0]) == 1 and '1, 3: ' + there['said'][0] in there['text'], 'the same forecast at two places is said once'
        await page.evaluate("""() => {
          const plan = sfcT.plan, initial=plan.chartOn(), bounds = [-118,32.5,-117,33.5];
          const check = (v,k) => { if(!v) throw Error(k); };
          const field = (lat,lon) => lon < -117.7 ? NaN : lon < -117.4 ? 62 : 68;
          const base = {bounds, day:'2026-12-08', field, land:[], range:[60,70], kind:'temp'};
          check(!plan.chart(base,false), 'no chart with the switch off');
          check(!!plan.chart(base)===plan.chartOn(), 'default follows the build switch');
          const oldFetch=window.fetch;
          window.fetch = () => { throw Error('network during print'); };
          try {
            for(const [kind,title] of [['temp','Water temperature'],['chl','Water color'],['bottom','Bottom']]) {
              for (const ink of [false,true]) {
                const f = {...base,kind,ink};
                if(kind==='chl') Object.assign(f,{field:(a,b)=>field(a,b)-65,range:[-3,3]});
                if(kind==='bottom') Object.assign(f,{field:(a,b)=>(field(a,b)-60)*100,range:[0,1000]});
                const el=plan.chart(f,true);
                check(el && el.width===1632 && el.height===2112 && !el.isConnected,'one detached Letter page');
                const text=el.getAttribute('aria-label');
                for(const label of [title,'Tue, Dec 8','No data','nm','′N','′W','1 of 1','Not for navigation','NOAA','CDFW'])
                  check(text.includes(label),kind+' missing '+label);
                const box=el.chartBox, ctx=el.getContext('2d');
                const sample=(u,v)=>Array.from(ctx.getImageData(Math.round(2*(box.x+box.w*u)),Math.round(2*(box.y+box.h*v)),1,1).data).slice(0,3);
                const left=sample(.42,.43),right=sample(.77,.43);
                check(left.join()!=right.join(),'chart range');
                check((new Set(left).size===1)===ink && (new Set(right).size===1)===ink,'ink mode');
                check(sample(.12,.43).join()==='255,255,255','no data stays blank');
              }
            }
            const example={...base,field:()=>65,bounds:[-118.45,32.9,-117.95,33.2],range:[61,68],day:'2026-12-11'};
            const page=plan.chart(example,true).getAttribute('aria-label');
            for (const name of ['Chart day','Fri, Dec 11','One-way runs from','Bearings true','0','5 nm'])
              check(page.includes(name),'missing '+name);
            const labels=page.split('\\n');
            for (const mark of ['118°12′W','33°06′N'])
              check(labels.filter(s=>s===mark).length===2,'two edges '+mark+' in '+labels.filter(v=>v.includes('′')));
            for(let n=61;n<=68;n++) check(labels.includes(String(n)),'degree '+n);
            const old=sfcT.S.magnetic;
            sfcT.S.magnetic=true;
            const magnetic=plan.chart(example,true).getAttribute('aria-label');
            sfcT.S.magnetic=old;
            check(magnetic.includes('Bearings magnetic') && magnetic.includes('Course °M'),'magnetic course');
            check(!magnetic.includes('Course °T') && !magnetic.includes('Drift areas /'),'one course setting');
            const wide=plan.chart({...base,bounds:[-118,32.7,-117,33.3]},true);
            check(wide.chartBox.w>390 && wide.chartBox.h>280,'wide view should fill the page');
            check(wide.getAttribute('aria-label').includes('Course °T'),'explicit true bearings');
            for (const kind of ['temp','bottom']) {
              const bottom=kind==='bottom';
              const lines=plan.chart({...base,kind,bounds:[-118,32.7,-117,33.3],
                range:bottom?[0,900]:[60,69],
                field:(lat,lon)=>bottom?(lon+118)*900:60+(lon+118)*9},true);
              check(lines.getAttribute('aria-label').includes(bottom?'400 ft':'64°F'),'printed chart has contour labels');
            }
            const gap=plan.chart({...base,cloudWater:()=>65},true);
            check(gap.getAttribute('aria-label').includes('Cloud'),'cloud key');
            const {x,y,w,h}=gap.chartBox, values=new Set(gap.getContext('2d').getImageData(2*(x+.12*w),2*(y+.44*h),32,1).data);
            check(values.has(150)&&values.has(236),'cloud stripes without copying the daily temperature');
            const ring=[[-117.7,32.7],[-117.3,32.7],[-117.3,33.3],[-117.7,33.3]];
            for (const land of [[],[ring]]) {
              const coast=plan.chart({...base,land,bajaLand:[ring]},true);
              const color=coast.getContext('2d').getImageData(2*x+w,2*y+h,1,1).data;
              check(color[0]===221 && color[1]===221 && color[2]===221,'Baja coast stays land in the overlap');
            }
            check(!plan.chart({...base,bounds:[0,0,0,0]},true),'reject empty extent');
            check(!plan.chart({...base,day:null},true),'never substitute today');
            check(plan.chartOn()===initial && !!plan.chart(base)===initial,'drawing leaves the build switch unchanged');
            check(!document.querySelector('#tripPaper'),'no preview opened');
          } finally {window.fetch=oldFetch;}
        }""")
        # Exercise the actual chart adapters as well as the deliberately sparse fields.
        await page.evaluate("sfcT.S.mode='temps'; sfcT.S.ov='temp'; sfcT.home.go('map')")
        await until_async(page, "sfcT.map.getSize().x > 0 && sfcT.temp(33,-118) != null", timeout=12000)
        await page.evaluate("void sfcT.map.setView([33,-118],9,{animate:false})")
        await page.evaluate("""() => {
          const {plan,S}=sfcT;
          if(!plan.paper()) throw Error('no plan after changing views');
          const get=window.fetch;
          window.fetch=()=>{ throw Error('remote lookup'); };
          try {
            for (const [mode,ov,label] of [['temps','temp','Water temperature'],['gray','none','Bottom']]) {
              S.mode=mode; S.ov=ov;
              const out=plan.chart(null,true);
              if (!out || !out.getAttribute('aria-label').includes(label)) throw Error('local '+label);
            }
          } finally {window.fetch=get;}
        }""")
        # A regional seam may contain two dates even when the center is on one side.
        south = dict(lat0=27, lon0=-119, res=.05, nx=121, ny=101, brk=[], range=[60,78],
                     day='2026-12-08', temp='t15:'+base64.b64encode(bytes([120])*(121*101)).decode())
        await page.route('**/data/baja.json*', lambda r: r.fulfill(json=dict(v=1, built='2026-12-11T20:00Z', t=south)))
        await page.evaluate("sfcT.S.mode='temps'; sfcT.S.ov='temp'; sfcT.D.stats.fromSharp='2026-12-10'; sfcT.loadBaja(true)")
        assert await page.evaluate("sfcT.BT?.day") == south["day"]
        mismatches = []
        async def heading():
            return await page.evaluate("""() => sfcT.plan.chart(null,true)?.getAttribute('aria-label')
                .split('\\n').find(t=>/^(Water temperature|Water color)/.test(t)) || 'missing chart'""")
        for lat, zoom, main, baja in [(33,10,True,False), (29,10,False,True), (30.5,9,True,True),
                                       (30.2,9,True,True), (30.375,14,True,True)]:
            await page.evaluate("([lat,z])=>void sfcT.map.setView([lat,-117.5],z,{animate:false})", [lat,zoom])
            result = await heading()
            if (('Thu, Dec 10' in result) != main or ('Tue, Dec 8' in result) != baja or
                    (main and baja and ('Main' not in result or 'Baja' not in result))):
                mismatches.append((lat, result))
        # The newest Baja estimate is still a dated file after the phone's clock changes.
        day = '2026-12-10'
        grid = dict(lat0=21.9375, lon0=-118.77083333333334, res=1/24, nx=237, ny=241)
        credit = ('Generated using E.U. Copernicus Marine Service Information. '
                  'Generated using CMEMS Products, production centre ACRI-ST. https://doi.org/10.48670/moi-00279')
        raw = json.dumps(dict(v=1, region='color-baja', day=day, grid=grid, credit=credit, estimate=True,
                              chl='c8:'+base64.b64encode(bytes([80])*(237*241)).decode())).encode()
        name = day+'.'+hashlib.sha256(raw).hexdigest()[:16]+'.json'
        row = dict(day=day, file=name, bytes=len(raw))
        await page.route('**/data/temp-loop/color-baja/index.json*', lambda r: r.fulfill(
            json=dict(v=1, region='color-baja', days=[row], missing=[])))
        await page.route('**/data/temp-loop/color-baja/'+name, lambda r: r.fulfill(body=raw, content_type='application/json'))
        await page.evaluate("sfcT.S.ov='chl'; void sfcT.map.setView([28,-114],9,{animate:false})")
        await page.locator("#stamp").filter(has_text="Dec 10").wait_for()
        for ago in (0,2,4):
            await page.clock.set_fixed_time(DEC - datetime.timedelta(days=ago))
            result = await heading()
            if 'Thu, Dec 10' not in result:
                mismatches.append(('Baja color clock -'+str(ago), result))
        assert not mismatches, mismatches
        print('PASS single regions, both map centers, seam and saved color after clock rollback')
        await browser.close()
        assert not errors, errors
        print("PASS three chart types, both inks, gap handling, dates, map edges, Letter and off state")

if __name__ == '__main__':
    asyncio.run(main())
