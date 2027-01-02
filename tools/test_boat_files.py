"""Local export and confirmation. All data and permissions are synthetic."""
from test_trip_fuel import BASE, serve, sync_playwright
import json
A,B,C=['13000000-0000-4000-8000-%012d'%i for i in (1,2,3)]
def boat(uid,name):
    return dict(id=uid,name=name,engine='',state=dict(port=0,speed=18),service=None,fuel=None)
def test(browser):
    ctx=browser.new_context(viewport=dict(width=320,height=568),service_workers='block',offline=True,reduced_motion='reduce')
    ctx.route('**/*',serve)
    p=ctx.new_page()
    p.set_default_timeout(6500)
    errors=[]
    p.on('pageerror',lambda ex:errors.append(str(ex)))
    p.add_init_script("""for(const k of ['test','portSet','tipsSeen'])localStorage.setItem('sfc.'+k,'1');""")
    p.goto(BASE,wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.links && document.body.dataset.ready==='1'")
    p.evaluate("d=>localStorage.setItem('sfc.boats',JSON.stringify(d))",
               dict(v=1,active=A,rev=2,boats=[boat(A,'First'),boat(B,'Second')]))
    def open_page():
        p.reload(wait_until='domcontentloaded')
        p.wait_for_function("()=>window.sfcT?.links && document.body.dataset.ready==='1' && sfcT.trk.ready()")
        p.evaluate("sfcT.home.go('settings');document.documentElement.style.webkitTextSizeAdjust='200%'")
    open_page()
    def export():
        return json.loads(p.evaluate("sfcT.links.backup()"))
    def stored():
        return p.evaluate("JSON.parse(localStorage.getItem('sfc.boats'))")
    original=stored()
    data=export()
    assert [b['id'] for b in data.get('fleet',{}).get('boats',[])]==[A,B],'missing profiles'
    assert 'fuel' not in data and 'service' not in data
    data['fleet']['boats'][0]['state']['speed']=70
    data['fleet']['boats'].append(boat(C,'Third <b>Demo</b>'))
    print('PASS exported both profiles, no ambiguous single-boat sections')
    d=p.locator('#boatRestore')
    def preview():
        p.evaluate("d=>{window.done=false;sfcT.imp.restore(JSON.stringify(d)).then(()=>window.done=true)}",data)
        d.wait_for()
        assert d.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        assert not d.locator('input:checked').count()
    def close(button):
        d.locator(button).click()
        p.wait_for_function('()=>window.done')
        assert not d.count()
    preview()
    assert d.locator('input').count()==1 and '<b>Demo</b>' in d.inner_text()
    close('#boatCancel')
    assert stored()==original
    print('PASS two matched IDs skipped, cancel left storage unchanged')
    preview()
    d.locator('input').check()
    close('#boatContinue')
    open_page()
    assert stored()['active']==A and stored()['boats'][:2]==original['boats']
    assert [b['id'] for b in export()['fleet']['boats']]==[A,B,C]
    preview()
    assert not d.locator('input').count()
    close('#boatContinue')
    assert len(stored()['boats'])==3
    print('PASS selected import, reopen and repeat preserve identity and original settings')
    assert not errors,errors
    ctx.close()
def contexts(browser):
    ctx=browser.new_context(viewport=dict(width=320,height=568),service_workers='block',offline=True,reduced_motion='reduce')
    ctx.route('**/*',serve)
    p=ctx.new_page()
    p.set_default_timeout(6500)
    errors=[]
    p.on('pageerror',lambda ex:errors.append(str(ex)))
    d=dict(v=1,active=A,rev=3,boats=[boat(A,'Blue Skiff'),boat(B,'Demo Boat')])
    p.add_init_script("""for(const k of ['test','portSet','tipsSeen'])localStorage.setItem('sfc.'+k,'1');
      localStorage.setItem('sfc.boats',JSON.stringify(%s))"""%json.dumps(d))
    p.goto(BASE,wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1' && sfcT.drift?.api()")
    p.evaluate("sfcT.home.go('settings')")
    for sel in ('#planBoat','#anchorPlan','#serviceLog','#fuelPlan','#fuelSettings'):
        assert p.locator(sel+' .boatContext').all_text_contents()==['Blue Skiff'],sel
    p.evaluate("document.querySelector('#hideBtn').click()")
    assert p.locator('.boatContext').count()==0
    p.evaluate("document.querySelector('#hideBtn').click()")
    print('PASS Plan, anchoring, service, fuel and Hide')
    p.evaluate("sfcT.home.go('map');sfcT.short.open({s:'Demo',lat:32.65,lon:-117.28})")
    assert p.locator('#readout .boatContext').all_text_contents()==['Blue Skiff']
    p.evaluate("sfcT.drift.api().plan(L.latLng(32.65,-117.28),30)")
    pick=p.locator('#readout button.boatContext')
    assert pick.inner_text().strip()=='Blue Skiff'
    pick.click()
    assert p.locator('#boatDialog .boatChoice').count()==2
    p.locator('#boatDialog').get_by_text('Cancel').click()
    assert p.evaluate("sfcT.drift.D.mode==='plan' && sfcT.drift.D.min===30")
    assert not errors,errors
    print('PASS Go To setup and existing Map Drift picker, cancel keeps draft')
    ctx.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        br=pw.chromium.launch()
        test(br)
        contexts(br)
        br.close()
