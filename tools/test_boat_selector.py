"""Focused phone UI test. Route every request locally, use only invented records."""
from playwright.sync_api import sync_playwright
from test_trip_fuel import BASE, WEB, serve


def test(browser):
    ctx = browser.new_context(viewport=dict(width=390, height=844), device_scale_factor=2,
                              is_mobile=True, has_touch=True, service_workers='block')
    ctx.route('**/*', serve)
    ctx.route(BASE+'data/pipes.json', lambda r: r.fulfill(json=dict(pipes=[])))
    ctx.route(BASE+'data/structure.json', lambda r: r.fulfill(json=dict(items=[])))
    # Only this in-memory test page can invoke the app's private picker and simulate
    # a running watch whose marker hasn't been written yet.
    js = (WEB / 'app.js').read_text(encoding='utf-8').replace('function readService(', """
      window.demo = {pick:()=>showBoatPicker(), watch:v=>{anchor=v;}};
      function readService(""")
    ctx.route(BASE+'app.js', lambda route: route.fulfill(body=js, content_type='application/javascript'))
    ctx.add_init_script("""
      if (!localStorage.getItem('sfc.test')) {
        const put=(k,v)=>localStorage.setItem('sfc.'+k, JSON.stringify(v));
        put('test',1); put('portSet',1); put('state',{port:0,speed:23,screen:'night'});
        const boatId='12000000-0000-4000-8000-000000000001';
        put('service',{v:1, boatId, name:'Blue Skiff', engine:'Single outboard', service:'', flare:'',
          events:[{id:'12000000-0000-4000-8000-000000000002',kind:'meter',at:1234,hours:184.6}]});
        put('fuel',{Type:'Diesel',Kn:'19',Burn:'7',Tank:'36',Price:'5',Reserve:'6',Troll:'',Idle:''});
      }
    """)
    p = ctx.new_page()
    p.set_default_timeout(5000)
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    ready = "()=>window.sfcT?.home && document.body.dataset.ready==='1'"
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function(ready)
    p.evaluate("sfcT.home.go('settings')")
    dialog = p.locator('#boatDialog')
    rows = p.locator('#boatSelector .boatChoice')
    add = p.locator('#boatAdd')

    def fleet():
        return p.evaluate("JSON.parse(localStorage.getItem('sfc.boats'))")

    def press(label):
        dialog.get_by_role('button', name=label, exact=True).tap()

    def commit(label):
        with p.expect_navigation(wait_until='domcontentloaded'):
            press(label)
        p.wait_for_function(ready)
        assert p.evaluate("sfcT.home.cur") == 'settings'

    def edit(name):
        p.get_by_role('button', name='Edit '+name, exact=True).tap()

    def fail_next_change():
        p.evaluate("""() => {
          const write = Storage.prototype.setItem;
          Storage.prototype.setItem = function(k,v) {
            if (k==='sfc.boats' && JSON.parse(v).rev>1) {
              Storage.prototype.setItem = write;
              throw Error('Synthetic full storage.');
            }
            return write.call(this,k,v);
          };
        }""")

    assert add.is_visible() and rows.count() == 0, 'Missing single-boat Add a boat'
    assert p.locator('#serviceLog').evaluate("el=>el.nextElementSibling.id==='boatAdd'")
    assert not fleet()
    add.tap()
    press('Cancel')
    assert not fleet()
    add.tap()
    name = dialog.get_by_label('Boat name')
    name.fill('Harbor Runner')
    p.evaluate("demo.watch({r:25})")
    press('Add boat')
    assert 'anchor watch' in dialog.inner_text() and not fleet()
    p.evaluate('demo.watch(null)')
    fail_next_change()
    press('Add boat')
    dialog.get_by_text('Synthetic full storage.').wait_for()
    assert len(fleet()['boats']) == 1
    commit('Reopen current boat')
    assert not rows.count() and p.input_value('#fuelTank') == '36'
    add.tap()
    name.fill('Harbor Runner')
    commit('Add boat')
    first = fleet()
    a, b = first['boats']
    assert first['active'] == a['id'] and b['name'] == 'Harbor Runner'
    assert rows.count() == 2 and 'Selected' in rows.first.inner_text()
    assert p.input_value('#setKn') == '23' and p.input_value('#fuelTank') == '36'
    assert p.locator('#boatSelector').evaluate("""el=>[el,...el.querySelectorAll('button')].every(
        b=>b.scrollWidth<=b.clientWidth+1 && b.getBoundingClientRect().right<=innerWidth)""")
    p.locator('#boatHeading').evaluate("el=>el.scrollIntoView({block:'start'})")
    p.evaluate("document.fonts.ready")
    p.locator('#toast').wait_for(state='hidden', timeout=10000)
    if __import__('os').environ.get('BOAT_SCREENSHOT'):
        p.screenshot(path='boat-selector.png', scale='device', animations='disabled')
    print('PASS single, cancel, runtime guard before migration, Add, 390x844 Settings @2x')

    edit('Blue Skiff')
    assert dialog.get_by_role('button', name='Archive boat').count() == 0
    press('Cancel')
    edit('Harbor Runner')
    name.fill('blue skiff')
    press('Save name')
    dialog.get_by_text('Choose a different boat name.').wait_for()
    assert fleet() == first
    press('Cancel')
    p.evaluate('demo.pick()')
    dialog.locator('.boatChoice').last.tap()
    press('Cancel')
    assert fleet() == first
    rows.last.tap()
    p.evaluate("document.querySelector('#hideBtn').click()")
    assert not dialog.is_visible() and not add.is_visible()
    assert 'Blue Skiff' not in p.inner_text('#hset') and not dialog.text_content()
    p.evaluate('demo.pick()')
    assert not dialog.is_visible()
    p.evaluate("document.querySelector('#hideBtn').click()")
    print('PASS selected archive guard, duplicate, picker cancel and Hide')

    other = ctx.new_page()
    other.set_default_timeout(5000)
    other.goto(BASE, wait_until='domcontentloaded')
    other.wait_for_function(ready)
    other.evaluate("demo.pick()")
    other.locator('#boatDialog .boatChoice').last.tap()
    rows.last.tap()
    other.evaluate("localStorage.setItem('sfc.anchor','{}')")
    press('Switch boat')
    assert 'anchor watch' in dialog.inner_text() and fleet() == first
    assert other.evaluate("localStorage.getItem('sfc.anchor')") == '{}'
    other.evaluate("localStorage.removeItem('sfc.anchor')")
    fail_next_change()
    press('Switch boat')
    dialog.get_by_text('Synthetic full storage.').wait_for()
    assert fleet() == first and p.input_value('#fuelTank') == '36'
    commit('Switch boat')
    assert fleet()['active'] == b['id'] and 'Selected' in rows.last.inner_text()
    assert p.input_value('#setKn') == '20' and not p.input_value('#fuelTank')
    assert 'Harbor Runner' in p.inner_text('#toast')
    current = fleet()
    other.locator('#boatDialog').get_by_role('button', name='Switch boat').tap()
    other.get_by_text('Reopen your boats before making changes.', exact=True).wait_for()
    assert fleet() == current
    print('PASS second-tab watch and stale guards, failed writes, reload, speed, fuel and announcement')

    edit('Blue Skiff')
    name.fill('Blue & Gold')
    commit('Save name')
    changed = fleet()
    assert changed['boats'][0]['id'] == a['id'] and changed['active'] == b['id']
    edit('Blue & Gold')
    press('Archive boat')
    press('Cancel')
    assert fleet() == changed
    edit('Blue & Gold')
    press('Archive boat')
    commit('Confirm archive')
    old = fleet()['boats'][0]
    assert old['archived'] and old['id'] == a['id']
    assert old['service']['events'] == a['service']['events'] and old['fuel'] == a['fuel']
    assert rows.count() == 0 and add.is_visible() and 'Blue & Gold' not in p.inner_text('#hset')
    assert not errors, errors
    print('PASS rename, archive cancel, confirmed archive retains records, single view')
    ctx.close()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        test(browser)
        browser.close()
