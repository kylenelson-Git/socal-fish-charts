"""Invented boat data in temporary, offline browser contexts only."""
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from test_late_history import WEB, BASE, chart


def serve(route):
    url = urlsplit(route.request.url)
    if url.netloc != urlsplit(BASE).netloc:
        return route.abort()
    name = url.path.lstrip('/') or 'index.html'
    if name == 'data/app.json':
        return route.fulfill(json=chart())
    if name == 'data/spots.json':
        return route.fulfill(json=dict(ports=[dict(n='Test', lat=32, lon=-117)], spots=[], boundary=[]))
    path = WEB / name
    if name.startswith('data/') or not path.is_file() or not path.resolve().is_relative_to(WEB.resolve()):
        return route.fulfill(status=404, json={})
    return route.fulfill(path=path)


def open_page(browser):
    ctx = browser.new_context(viewport=dict(width=390,height=844), service_workers='block')
    ctx.route('**/*', serve)
    ctx.add_init_script("localStorage.setItem('sfc.test','1');localStorage.setItem('sfc.portSet','1')")
    p = ctx.new_page()
    p.set_default_timeout(6000)
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1'")
    return p


def show(p, settings):
    if settings:
        p.evaluate("sfcT.home.go('settings')")
        sel = '#fuelSettings'
    else:
        p.evaluate("""() => {
          sfcT.home.go('plan');
          document.querySelector('#hpage [data-pt=trip]').click();
        }""")
        sel = '#fuelPlan'
    node = p.locator(sel)
    assert node.is_visible(), (sel,p.evaluate('sfcT.home.cur'))
    if not node.evaluate('el=>el.open'):
        node.locator('summary').click()


def test(browser):
    p = open_page(browser)
    show(p, True)
    p.select_option('#fuelType','Gasoline')
    for k,v in dict(Kn='20',Burn='10',Tank='100',Price='4.5',Troll='3').items():
        p.fill('#fuel'+k,v)
    p.click('#fuelSave')
    assert 'Saved' in p.inner_text('#fuelNote')
    show(p, False)
    for k,v in dict(Miles='60',Aboard='80',Trolling='2',Idling='0',Split='3').items():
        p.fill('#fuel'+k,v)
    out = p.inner_text('#fuelResult')
    for s in ('36 gal','44 gal','$162','$54','Reserve not set'):
        assert s in out, (s,out)
    print("PASS hand calculation")

    def result():
        return p.inner_text('#fuelResult')

    def fit(panel):
        for width in (320,390):
            p.set_viewport_size(dict(width=width,height=844))
            for look in ('day','night','sun','nv'):
                p.evaluate("v=>document.documentElement.dataset.sd=v", look)
                style = p.add_style_tag(content='.fuel, .fuel * {font-size:32px!important}')
                bad = p.locator(panel).evaluate("""el=>[el,...el.querySelectorAll('summary,label,p,button,input,select,div')]
                    .filter(e=>e.getBoundingClientRect().right>innerWidth+1 || e.getBoundingClientRect().left < -1 ||
                       (e.tagName!=='INPUT' && e.scrollWidth>e.clientWidth+2))
                    .map(e=>[e.id||e.tagName,e.clientWidth,e.scrollWidth])""")
                assert not bad, (panel,width,look,bad)
                style.evaluate("e=>e.remove()")
        print('PASS doubled lettering, two widths, four looks',panel)

    fit('#fuelPlan')
    assert p.get_by_label('Fuel aboard (US gal)',exact=True).is_visible()
    for k,v,label in [('Miles','','distance'),('Miles','0','distance'),('Miles','2e4','distance'),('Miles','1,000','distance'),
                      ('Aboard','0','aboard'),('Aboard','101','capacity'),('Split','1.1','whole'),
                      ('Trolling','','time'),('Idling','-1','time'),('Idling','1','idle rate')]:
        field = p.locator('#fuel'+k)
        old = field.input_value()
        field.fill(v)
        assert label in result() and 'gal' not in result() and '$' not in result(), (k,v,result())
        field.fill(old)
    p.fill('#fuelMiles','240')
    assert 'exceeds tank capacity' in result() and 'shortfall · 46 gal' in result(), result()
    p.fill('#fuelMiles','60')
    p.click('#fuelEdit')
    p.wait_for_selector('#fuelSettings[open]',state='visible')
    fit('#fuelSettings')
    for k,v,label in [('Kn','0','speed'),('Burn','-1','burn'),('Price','abc','price'),
                      ('Tank','','capacity'),('Reserve','0','reserve'),('Reserve','101','capacity')]:
        field = p.locator('#fuel'+k)
        old = field.input_value()
        field.fill(v)
        p.click('#fuelSave')
        assert label in p.inner_text('#fuelNote'), p.inner_text('#fuelNote')
        assert '$' not in p.text_content('#fuelResult')
        field.fill(old)
    for n,word in [(45,'below'),(44,'at'),(40,'above')]:
        p.fill('#fuelReserve',str(n))
        p.click('#fuelSave')
        assert word+' your reserve' in p.text_content('#fuelResult'), p.text_content('#fuelResult')
    print('PASS missing, invalid, shortfall, reserve and accessible edit link')
    backup = p.evaluate("async()=>JSON.parse(await sfcT.links.backup())")
    assert backup['fuel']['Reserve']=='40' and 'Miles' not in backup['fuel']
    old = {k:v for k,v in backup.items() if k!='fuel'}
    restore = "async d=>sfcDoor.restore(new File([JSON.stringify(d)], 'example.json'))"
    p.evaluate(restore, old)
    assert p.input_value('#fuelReserve')=='40'
    other = open_page(browser)
    other.evaluate(restore, old)
    assert not other.evaluate("localStorage.getItem('sfc.fuel')")
    other.evaluate(restore, dict(backup,fuel=dict(backup['fuel'],Burn='oops')))
    assert not other.evaluate("localStorage.getItem('sfc.fuel')")
    other.evaluate(restore, backup)
    assert other.input_value('#fuelReserve')=='40'
    other.reload(wait_until='domcontentloaded')
    other.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1'")
    assert other.input_value('#fuelBurn')=='10'
    assert other.evaluate('sfcDoor.clear()')
    assert not other.evaluate("localStorage.getItem('sfc.fuel')")
    assert not other.input_value('#fuelReserve')
    print("PASS old file, malformed file section, clean restore, reload, removal")
    other.context.close()
    p.context.close()


def test_two_settings(browser):
    """Sleeping tabs miss storage events. Their next save must still merge with the phone."""
    a = open_page(browser)
    show(a, True)
    a.select_option('#fuelType','Gasoline')
    for k,v in dict(Kn='20', Burn='10', Tank='100', Price='4.5', Troll='3').items():
        a.fill('#fuel'+k,v)
    a.click('#fuelSave')
    b = a.context.new_page()
    b.add_init_script("addEventListener('storage',e=>{if(window.asleep)e.stopImmediatePropagation()},true)")
    b.goto(BASE,wait_until='domcontentloaded')
    b.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1'")
    show(b, True)
    def stored(k='state'):
        return b.evaluate("k=>JSON.parse(localStorage['sfc.'+k])",k)
    def depth(v):
        a.evaluate("""v=>{
            const el=document.querySelector('#dShallowFt');
            el.value=v; el.dispatchEvent(new Event('change',{bubbles:true}));
        }""",v)
    b.fill('#fuelPrice','6')
    a.fill('#fuelTank','125')
    a.click('#fuelSave')
    b.wait_for_function("()=>document.querySelector('#fuelTank').value==='125'")
    draft = b.input_value('#fuelPrice')
    b.evaluate("window.asleep=true")
    b.fill('#fuelPrice','7')
    a.fill('#fuelTank','150')
    a.click('#fuelSave')
    depth(25)
    # Exercise only the stored radius, without starting an anchor watch.
    a.evaluate("document.querySelector('#anFt [data-ft=\"150\"]').click()")
    before = stored()
    assert (before['dShallowFt'],before['dShallow'],before['anFt']) == (25,True,150)
    b.evaluate("document.querySelector('#setDash').click()")
    b.click('#fuelSave')
    after = stored()
    depth(35)
    got = b.evaluate("sfcDoor.put('setting',[{id:'speed',v:27}])")
    assert got['done']==['speed'], got
    applied = stored()
    # The two pages may run in separate browser processes. Confirm the prior save is visible.
    a.wait_for_function("()=>JSON.parse(localStorage['sfc.state']).speed===27", timeout=3000)
    depth(40)
    final = stored()
    actual = (after['dShallowFt'],after['dShallow'],after.get('anFt'),after['navDash'],
              applied['dShallowFt'],final['dShallowFt'],final['speed'],final.get('navDash'),
              draft,stored('fuel')['Tank'],stored('fuel')['Price'])
    assert actual == (25,True,150,False,35,40,27,False,'6','150','7'), actual
    # A missed removal must not bring a cleared boat back.
    a.evaluate("localStorage.removeItem('sfc.fuel')")
    b.wait_for_function("()=>!localStorage.getItem('sfc.fuel')")
    b.click('#fuelSave')
    assert not b.evaluate("localStorage.getItem('sfc.fuel')")
    print('PASS two tabs: depth, shading, anchor radius, dashboard, speed, tank, price and unsaved draft')
    a.context.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        test_two_settings(br)
        test(br)
        br.close()
