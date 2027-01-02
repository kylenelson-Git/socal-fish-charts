"""Close a tab between saving the spots and saving a track. All records are invented."""
import json
import re

from playwright.sync_api import sync_playwright
from test_trip_fuel import BASE, WEB, serve


KEY = 'sfc.restorePending'
NOTICE = '#restoreNotice'
STAMP = '2026-12-11T18:00:00Z'
POINTS = [[33.21, -118.11], [33.23, -118.13]]
COPY = json.dumps(dict(app='socal-fish-charts', v=1,
    marks=[dict(name='Sample reef', type='reef', lat=33.1, lon=-118.1, t=STAMP)],
    routes=[dict(name='Sample route', id='demo-route', pts=POINTS, t=STAMP)],
    tracks=[dict(name='Sample track', id='demo-track', start=1797012000000, pts=POINTS)]))
READY = "() => window.sfcT?.home && document.body.dataset.ready === '1'"


def setup(browser, enabled=True):
    ctx = browser.new_context(viewport=dict(width=320, height=568), is_mobile=True, has_touch=True,
                              service_workers='block', reduced_motion='reduce')
    ctx.set_default_timeout(10000)
    ctx.route('**/*', serve)
    ctx.add_init_script("localStorage.setItem('sfc.test','1');localStorage.setItem('sfc.portSet','1')")
    # The normal path must exercise the shipped script, including minification.
    # Only override it to check the disabled fallback.
    if not enabled:
        js = (WEB / 'app.js').read_text()
        js, changed = re.subn(r'\binterruptedRestore:\s*(?:true|!0)\b', 'interruptedRestore:false', js, count=1)
        assert changed == 1
        ctx.route(re.compile(re.escape(BASE) + r'app\.js(?:\?.*)?$'),
                  lambda r: r.fulfill(content_type='application/javascript', body=js))
    return ctx


def open_app(ctx):
    p = ctx.new_page()
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function(READY)
    p.wait_for_function('() => sfcT.trk.ready()')
    return p


def settings(p):
    p.evaluate("sfcT.home.go('settings')")
    p.locator('#hset').wait_for()


def interrupt(p):
    p.evaluate("""text => {
      sfcT.trk.db.put = () => new Promise(() => { window.atTrack = true; });
      void sfcT.imp.restore(text);
    }""", COPY)
    p.wait_for_function('() => window.atTrack')
    assert p.evaluate("JSON.parse(localStorage['sfc.routes']).length") == 1


def interrupted(browser):
    ctx = setup(browser)
    p = open_app(ctx)
    p.evaluate("sfcT.imp.restore(JSON.stringify({app:'socal-fish-charts',marks:[{name:'Old',lat:33,lon:-118}]}))")
    other = open_app(ctx)
    interrupt(p)
    before = p.evaluate("[localStorage['sfc.marks'],localStorage['sfc.routes']]")
    settings(other)
    assert other.evaluate("k => localStorage.getItem(k)", KEY) == '1'
    other.wait_for_function("""async () => (await navigator.locks.query()).pending.some(
        l=>l.name==='sfc-manual-restore' && l.mode==='shared')""")
    assert other.locator(NOTICE).count() == 0
    p.close()
    other.locator(NOTICE).wait_for()
    other.reload(wait_until='domcontentloaded')
    other.wait_for_function(READY)
    settings(other)
    card = other.locator(NOTICE)
    card.get_by_text('Restore interrupted', exact=True).wait_for()
    other.wait_for_function("""() => [...document.querySelectorAll('#restoreNotice dd')]
        .every(e=>e.textContent!=='…')""")
    assert card.locator('dd').all_text_contents() == ['2', '1', '0', '0', '0']
    assert 'Sample reef' not in card.inner_text() and 'Sample route' not in card.inner_text()
    assert before == other.evaluate("[localStorage['sfc.marks'],localStorage['sfc.routes']]")
    assert other.evaluate("sfcT.trk.db.all().then(d=>d.tracks.length)") == 0
    assert card.evaluate("""e => [e,...e.querySelectorAll('button,dt,dd')].every(
        x=>x.scrollWidth<=x.clientWidth+1 && x.getBoundingClientRect().right<=innerWidth+1)""")
    other.evaluate("document.querySelector('#hideBtn').click()")
    assert other.locator(NOTICE).count() == 0
    other.evaluate("document.querySelector('#hideBtn').click()")
    card.wait_for()
    card.get_by_role('button', name='Review saved items').click()
    other.locator('#p-marks').wait_for()
    other.locator('#markList').get_by_text('Sample reef', exact=False).first.wait_for()
    settings(other)
    pick = card.get_by_role('button', name='Choose backup file')
    with other.expect_file_chooser() as event:
        pick.click()
    event.value.set_files([])
    assert card.is_visible()
    other.evaluate("sfcT.imp.restore('wrong file')")
    assert card.is_visible()
    # Retry with Settings already showing the previous interruption in two tabs.
    retry = open_app(ctx)
    settings(retry)
    retry.locator(NOTICE).wait_for()
    interrupt(retry)
    card.wait_for(state='detached')
    assert retry.locator(NOTICE).count() == 0
    assert other.evaluate("k => localStorage.getItem(k) !== null", KEY)
    third = open_app(ctx)
    third.evaluate("""() => {
      const count = IDBObjectStore.prototype.count;
      IDBObjectStore.prototype.count = function(...args) {
        if (this.name==='photos') throw Error('Unreadable');
        return count.apply(this,args);
      };
    }""")
    settings(third)
    third.wait_for_function("""async () => (await navigator.locks.query()).pending.filter(
        l=>l.name==='sfc-manual-restore' && l.mode==='shared').length >= 2""")
    assert card.count() == third.locator(NOTICE).count() == 0
    retry.close()
    card.wait_for()
    other.wait_for_function("""() => [...document.querySelectorAll('#restoreNotice dd')]
        .map(e=>e.textContent).join(',')==='2,1,0,0,0'""")
    assert 'Sample reef' not in card.inner_text() and 'Sample route' not in card.inner_text()
    third.locator(NOTICE).get_by_text('Unknown', exact=True).wait_for()
    assert third.locator('#restoreNotice dd').last.inner_text() == 'Unknown'
    clipped = third.locator(NOTICE).evaluate("""async card => {
        const parts = [...card.querySelectorAll('button,p,dt,dd,h2,h3,strong')];
        const sizes = parts.map(e=>parseFloat(getComputedStyle(e).fontSize));
        parts.forEach((e,i)=>e.style.setProperty('font-size',2*sizes[i]+'px','important'));
        await document.fonts.ready;
        return [card,...parts].filter(e=>e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1)
            .map(e=>[e.tagName,e.id,e.textContent.slice(0,12),e.clientWidth,e.scrollWidth,e.clientHeight,e.scrollHeight]);
    }""")
    assert not clipped, clipped
    with other.expect_file_chooser() as event:
        pick.click()
    event.value.set_files(dict(name='synthetic.json', mimeType='application/json', buffer=COPY.encode()))
    other.wait_for_function("key => !localStorage.getItem(key)", arg=KEY)
    card.wait_for(state='detached')
    third.locator(NOTICE).wait_for(state='detached')
    assert other.evaluate('sfcDoor.count()') == dict(mark=2, route=1, track=1, catch=0, photo=0)
    other.reload(wait_until='domcontentloaded')
    other.wait_for_function(READY)
    settings(other)
    assert other.locator(NOTICE).count() == 0
    ctx.close()
    print('PASS interrupted restore, counts, review, cancel, invalid file, explicit retry and other tabs')


def ordinary(browser):
    ctx = setup(browser, enabled=False)
    p = open_app(ctx)
    interrupt(p)
    assert p.evaluate("k => localStorage.getItem(k)", KEY) is None
    p.close()
    q = open_app(ctx)
    settings(q)
    assert q.locator(NOTICE).count() == 0
    ctx.close()
    print('PASS no marker or reminder with the feature disabled')
    ctx = setup(browser)
    p = open_app(ctx)
    settings(p)
    p.evaluate("sfcT.imp.restore('bad')")
    assert p.evaluate("k => localStorage.getItem(k)", KEY) is None
    p.evaluate("""k => {
      const put = Storage.prototype.setItem;
      Storage.prototype.setItem = function(a,b) {
        if (a===k) throw new DOMException('full','QuotaExceededError');
        return put.call(this,a,b);
      };
    }""", KEY)
    p.evaluate('t=>sfcT.imp.restore(t)', COPY)
    assert p.evaluate('sfcDoor.count()') == dict(mark=1, route=1, track=1, catch=0, photo=0)
    assert p.locator(NOTICE).count() == 0
    ctx.close()
    print('PASS no warning on bad input or a completed restore without marker storage')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        interrupted(browser)
        ordinary(browser)
        browser.close()
