"""Synthetic trips in offline Chromium. No requests to the guide or data services."""
from playwright.sync_api import sync_playwright
from test_trip_fuel import open_page


def show(p):
    p.evaluate("""() => {
      sfcT.home.go('plan');
      document.querySelector('#hpage [data-pt=trip]').click();
    }""")
    assert p.locator('#packing').is_visible(), "Missing packing list"
    p.locator('#packing > summary').click()


def run(browser):
    p = open_page(browser)
    show(p)
    gear = p.locator('#packGear')
    assert not gear.locator('input').count()
    assert p.locator('#packing a').get_attribute('href').startswith('https://www.uscgboating.org/')
    p.check('#packPower')
    p.fill('#packLength','15.99')
    assert not gear.locator('input').count()
    p.fill('#packPeople','3')
    assert gear.locator('input').count() == 1 and '3 life jackets' in gear.inner_text()
    p.fill('#packLength','16')
    assert gear.locator('input').count() == 2 and 'throwable' in gear.inner_text()
    gear.locator('input').first.check()
    p.fill('#packPeople','4')
    assert not gear.locator('input').first.is_checked()
    for val in ('0','3.2','-1','oops',''):
        p.fill('#packPeople',val)
        assert not gear.locator('input').count()
    p.fill('#packPeople','3')
    p.uncheck('#packPower')
    assert not gear.locator('input').count()
    p.check('#packPower')
    print('PASS powerboat scope, incomplete or invalid data, people, threshold and recheck')

    def edit():
        p.click('#packEdit')
        p.fill('[data-edit="0"]','Water bottles')
        p.fill('#packExtra','Extra <glasses>')
        p.click('#packAdd')
        p.click('#packSave')

    def fit(panel):
        for width in (320,390):
            p.set_viewport_size(dict(width=width,height=844))
            for look in ('day','night','sun','nv'):
                p.evaluate("v=>document.documentElement.dataset.sd=v",look)
                style = p.add_style_tag(content='#packing, #packing * {font-size:32px!important}')
                bad = panel.evaluate("""el=>[...el.querySelectorAll('label,summary,p,button,input,div,h3,a')]
                  .filter(e=>e.offsetWidth && (e.getBoundingClientRect().right>innerWidth+1 ||
                     e.getBoundingClientRect().left < -1 || (e.tagName!=='INPUT' && e.scrollWidth>e.clientWidth+2)))
                  .map(e=>[e.id||e.tagName,e.clientWidth,e.scrollWidth])""")
                assert not bad, (width,look,bad)
                style.evaluate("e=>e.remove()")

    box = p.locator('#packing')
    items = p.locator('#packItems')
    items.locator('input').first.check()
    edit()
    assert items.locator('input').first.is_checked()
    assert 'Extra <glasses>' in items.inner_text() and not items.locator('glasses').count()
    for i in range(2):
        gear.locator('input').nth(i).check()
    for i in range(1,5):
        items.locator('input').nth(i).check()
    assert '7 of 7' in p.inner_text('#packCount')
    assert 'Partial list. Check all requirements' in box.inner_text()
    assert all(k not in box.inner_text().lower() for k in ('ready','complete','safe'))
    assert p.get_by_role('checkbox',name='3 life jackets',exact=False).count()==1
    fit(box)
    p.click('#packEdit')
    fit(box)
    p.click('#packCancel')
    print('PASS names, edits, checks, caution, 320 and 390 doubled text, four looks')
    trip = p.inner_text('#packTrip')
    original = p.locator('#planDays [data-day].on').get_attribute('data-day')
    p.locator('#planDays [data-day]:not(.on)').first.evaluate('e=>e.click()')
    assert p.inner_text('#packTrip') != trip and 'Extra' not in items.inner_text()
    p.locator(f'#planDays [data-day="{original}"]').evaluate('e=>e.click()')
    assert '7 of 7' in p.inner_text('#packCount')
    p.reload(wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.home && document.body.dataset.ready==='1'")
    show(p)
    assert '7 of 7' in p.inner_text('#packCount')
    backup = p.evaluate("async()=>JSON.parse(await sfcT.links.backup())")
    assert len(backup['packing'])==1
    old = {k:v for k,v in backup.items() if k!='packing'}
    restore = "d=>sfcDoor.restore(new File([JSON.stringify(d)],'demo.json'))"
    other = open_page(browser)
    other.evaluate(restore,old)
    show(other)
    assert not other.locator('#packGear input').count()
    other.evaluate(restore,backup)
    assert '7 of 7' in other.inner_text('#packCount')
    other.uncheck('#packItems input[data-pack="0"]')
    other.evaluate(restore,backup)
    assert '6 of 7' in other.inner_text('#packCount')
    assert other.evaluate('sfcDoor.clear()')
    assert not other.evaluate("localStorage.getItem('sfc.packing')")
    p.evaluate("""() => {
      const set=Storage.prototype.setItem;
      Storage.prototype.setItem=function(k,v){
        if(k==='sfc.packing') throw Error('full');
        return set.call(this,k,v);
      };
    }""")
    items.locator('input').first.click()  # The storage failure should revert this change.
    assert 'not saved' in p.inner_text('#packNote') and items.locator('input').first.is_checked()
    print('PASS day switch, reload, restore, older file, newer local choices, removal, storage failure')
    other.context.close()
    p.context.close()

if __name__ == '__main__':
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        run(br)
        br.close()
