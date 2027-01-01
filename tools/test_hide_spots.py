"""Offline map visibility checks with the invented spot-list catalog."""
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from test_spot_lists import intercept, run, SEED, MARKS, HAZ, REEF, OWN, BANK, row, opening

WEB = Path(__file__).resolve().parents[1] / 'web'


def check(ctx, p, panel, errors):
    other, peer = opening(ctx,errors)
    before = p.evaluate("localStorage.getItem('sfc.marks')")
    assert not row(panel,HAZ).locator('[data-chart-toggle]').count()
    ana = row(panel,OWN).locator('[data-chart-toggle]')
    assert ana.is_visible(), "Hide spot missing on own spot"
    ana.tap()
    expect(ana).to_have_text('Show')
    expect(row(peer,OWN).locator('[data-chart-toggle]')).to_have_text('Show')
    assert p.evaluate("localStorage.getItem('sfc.marks')")==before
    p.locator('#toast .undo').tap()
    expect(ana).to_have_text('Hide')
    print('PASS hide, two windows, unchanged source, hazard and undo')

    p.locator('#spotFind input').fill('pinon')
    ana.tap()
    expect(row(panel,OWN)).to_contain_text('Hidden on map')
    assert p.evaluate("vis.counts()")==[2,2]
    p.locator('#spotFind input').fill('')
    row(panel,REEF).locator('[data-chart-toggle]').tap()
    assert p.evaluate("vis.counts()")==[1,2]
    assert '2 spots hidden' in p.text_content('#hiddenPins')
    pick = p.evaluate("async()=>JSON.parse(await sfcT.links.backup())")
    assert set(pick['hiddenPins'])=={'app:cafe01','own:mpinon01'}
    assert pick['marks']==p.evaluate("JSON.parse(localStorage['sfc.marks'])")
    p.evaluate("vis.nav()")
    p.wait_for_function("()=>vis.counts()[1]===3")
    p.evaluate("vis.stop()")
    p.wait_for_function("()=>vis.counts()[1]===2")
    p.evaluate("vis.route(true)")
    p.wait_for_function("()=>vis.counts()[0]===2")
    p.evaluate("vis.route(false)")
    p.wait_for_function("()=>vis.counts()[0]===1")
    p.evaluate("vis.saved(true)")
    p.wait_for_function("()=>vis.counts()[1]===3")
    p.evaluate("vis.saved(false)")
    p.wait_for_function("()=>vis.counts()[1]===2")
    print('PASS filtered search, map pin counts, Go To and route protection')
    p.evaluate("vis.private(true)")
    assert p.locator('#hiddenPins').is_hidden()
    assert OWN not in p.text_content('#spotList')
    p.evaluate("vis.private(false)")
    assert p.evaluate("vis.counts()")==[1,2]
    p.evaluate("sfcT.home.go('map')")
    p.locator('#hiddenPins').tap()
    expect(p.locator('#pinList')).to_contain_text(OWN)
    p.get_by_role('button',name='Show on map · '+OWN).tap()
    p.locator('#pinList').get_by_text('Show all',exact=True).tap()
    assert p.locator('#hiddenPins').is_hidden()
    assert p.evaluate("vis.counts()")==[2,3]
    p.evaluate("vis.open()")
    act = p.locator('#readout [data-chart-toggle]')
    expect(act).to_be_visible()
    act.tap()
    assert p.evaluate("vis.counts()")==[1,3]
    p.locator('#hiddenPins').tap()
    p.locator('#pinList').get_by_text('Show all',exact=True).tap()
    print('PASS private view, map dialog, Show, Show all and panel Hide')
    restore = "d=>sfcDoor.restore(new File([JSON.stringify(d)],'invented.json'))"
    assert p.evaluate("sfcDoor.clear()")
    p.evaluate(restore,pick)
    p.evaluate(restore,{k:v for k,v in pick.items() if k!='hiddenPins'})
    assert p.evaluate("vis.counts()")==[1,2]
    p.reload(wait_until='domcontentloaded')
    p.wait_for_function("()=>window.vis && vis.counts().join() === '1,2'")
    p.evaluate("vis.show()")
    assert p.evaluate("vis.counts()")==[2,3]
    p.evaluate("""() => {
       const set=Storage.prototype.setItem;
       Storage.prototype.setItem=function(k,v){
          if(k.startsWith('sfc.mapHidden.')) throw Error('full');
          return set.call(this,k,v);
       };
       vis.open();
    }""")
    act.tap()
    expect(p.locator('#toast')).to_contain_text('storage')
    assert p.evaluate("vis.counts()")==[2,3]
    print('PASS restore, old format, reload and full storage')


def layouts(ctx,p,panel,errors):
    row(panel,OWN).locator('[data-chart-toggle]').tap()
    row(panel,REEF).locator('[data-chart-toggle]').tap()
    p.wait_for_timeout(200)
    assert 'Hidden' in panel.aria_snapshot()
    for w in (320,390):
        p.set_viewport_size(dict(width=w,height=568 if w==320 else 844))
        for look in ('day','night','sun','nv'):
            p.evaluate("v=>document.documentElement.dataset.sd=v",look)
            style=p.add_style_tag(content="""#hiddenPins, #pinList button, #hiddenPlaces button,
               #spotList [data-chart-toggle], #placeEditor [data-chart-toggle],
               #readout [data-chart-toggle] {font-size:32px!important}""")
            def fit(selector):
                bad=p.locator(selector).evaluate_all("""els=>els.filter(e=>e.offsetWidth && (
                  e.getBoundingClientRect().right>innerWidth+1 || e.getBoundingClientRect().left < -1 ||
                  e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1)).map(e=>[e.id,e.textContent])""")
                assert not bad,(selector,w,look,bad)
            fit('#hiddenPlaces button, #spotList [data-chart-toggle]')
            p.evaluate("sfcT.home.go('map')")
            p.locator('#hiddenPins').tap()
            fit('#pinList button, #hiddenPins')
            assert 'Show on map' in p.locator('#pinList').aria_snapshot()
            p.locator('#pinList').get_by_text('Close',exact=True).tap()
            p.evaluate("vis.open()")
            fit('#readout [data-chart-toggle]')
            p.locator('#editPlace').evaluate('e=>e.click()')
            expect(p.locator('#placeEditor [data-chart-toggle]')).to_be_visible()
            fit('#placeEditor [data-chart-toggle]')
            p.locator('#placeEditor header button').tap()
            p.locator('#readout .x').tap()
            p.evaluate("""() => {sfcT.home.go('plan');document.querySelector('#hpage [data-pt=spots]').click()}""")
            style.evaluate("e=>e.remove()")
    print('PASS 320/390, four themes, 2x action lettering and accessible names')


def late_catalog(ctx, page, panel, errors):
    export = "async()=>JSON.parse(await sfcT.links.backup())"
    restore = "d=>sfcDoor.restore(new File([JSON.stringify(d)],'invented.json'))"
    wanted = {'app:cafe01', 'own:mpinon01'}
    pick = page.evaluate(export)
    pick['hiddenPins'] = sorted(wanted) + ['own:missing', 'own:mcopper02', 'app:', 'app:unknown', None]
    held = []

    def restart():
        page.reload(wait_until='domcontentloaded')
        for _ in range(80):
            if held and page.evaluate("!!window.vis && !!window.sfcDoor?.restore"):
                break
            page.wait_for_timeout(50)
        assert page.evaluate("!!window.vis && !!window.sfcDoor?.restore")

    def verify(pending=False):
        saved = page.evaluate(export)
        assert set(saved['hiddenPins']) == (wanted | {'app:unknown'} if pending else wanted), saved['hiddenPins']
        assert saved['marks'] == pick['marks']

    page.route("**/data/spots.json*", lambda route: held.append(route))
    restart()
    assert held
    assert page.evaluate("sfcDoor.clear()")
    page.evaluate(restore, pick)
    verify(pending=True)
    held.pop().abort()
    restart()
    verify(pending=True)
    assert held
    held.pop().fallback()
    for _ in range(80):
        if page.evaluate("vis.counts()") == [1, 2]:
            break
        page.wait_for_timeout(50)
    assert page.evaluate("vis.counts()") == [1, 2]
    verify()
    page.unroute("**/data/spots.json*")
    page.reload(wait_until='domcontentloaded')
    expect(page.locator('#hiddenPins')).to_contain_text('2 spots hidden')
    assert page.evaluate("vis.counts()") == [1, 2]
    verify()
    page.evaluate("vis.show()")
    assert page.evaluate("vis.counts()") == [2, 3]
    assert not page.evaluate(export).get('hiddenPins')
    assert not errors, errors
    print('PASS restore before catalog, offline backup, delayed catalog, reload and Show all')


def instrument(web,route,enabled):
    if route.request.url.split('?')[0].endswith('/app.js'):
        js=(web/'app.js').read_text(encoding='utf8').rsplit('})();',1)[0]
        js+=""";window.vis={
          counts:()=>[spotsL.getLayers().length,marksL.getLayers().length],
          nav:()=>startNav([33.1,-118.35],'Sample'),stop:()=>stopNav(),
          private:setHide,show:showEveryPin,
          saved:on=>{if(on) {routes.push({id:'example',name:'Example',pts:[[33.1,-118.35],[33.2,-118.4]]});
             shown.routes.add('example')} else {shown.routes.delete('example');routes.pop()} drawSaved()},
          route:on=>{rpts=on?[L.latLng(33.15,-118.35),L.latLng(33.2,-118.4)]:[];routeDraw()},
          open:()=>{const s=localSpots()[0];showReadout(L.latLng(s.lat,s.lon),s)}
        };})();"""
        return route.fulfill(body=js,content_type='text/javascript')
    return intercept(web,route,enabled)

if __name__ == '__main__':
    with sync_playwright() as pw, patch.dict(SEED,{'sfc.marks':MARKS,'sfc.test':1}):
        browser = pw.chromium.launch()
        with patch('test_spot_lists.intercept',instrument):
            run(browser,WEB,check)
            run(browser,WEB,layouts)
            run(browser,WEB,late_catalog)
        browser.close()
