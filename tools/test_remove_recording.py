"""Invented positions in temporary, offline browser contexts only."""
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


def phone(browser):
    ctx = browser.new_context(service_workers="block")
    ctx.route("**/*", serve)
    ctx.add_init_script("""localStorage.setItem('sfc.test','1');
      window.watches = new Map();
      let id = 0;
      Object.defineProperty(navigator,'geolocation',{value:{
        watchPosition: cb => {watches.set(++id,cb);return id},
        clearWatch: k=>watches.delete(k),getCurrentPosition:()=>{}
      }});""")
    for _ in range(2):
        page = ctx.new_page()
        page.set_default_timeout(5000)
        page.goto(BASE, wait_until='domcontentloaded')
        page.wait_for_function("()=>window.sfcT?.trk?.ready() && !!window.sfcDoor?.clear")
    return ctx


def record(page):
    page.evaluate("""() => {
      document.querySelector('#btnTrack').click();
      window.fix = [...watches.values()].at(-1);
      for(let i=0;i<28;i++) fix({timestamp:Date.now()-30000+i*1000,coords:{
        latitude:32+i*.00012,longitude:-117,accuracy:3,speed:null,heading:null}});
    }""")
    page.wait_for_function('async () => (await sfcT.trk.db.all()).live.length > 0')
    page.wait_for_function("()=>Object.keys(localStorage).some(k=>k.startsWith('sfc.tail.'))")


def state(page):
    return page.evaluate("""async () => {
      const db=await sfcT.trk.db.all();
      return [document.body.classList.contains('tracking'), [...watches.values()].includes(window.fix),
        Object.keys(localStorage).filter(k=>k.startsWith('sfc.tail.') || k==='sfc.trackLive'),
        db.tracks.length, db.live.length, (await sfcDoor.count()).track];
    }""")


def remove(browser, other):
    ctx = phone(browser)
    a, b = ctx.pages
    record(a)
    a.evaluate("localStorage.setItem('sfc.trackLive',localStorage[Object.keys(localStorage).find(k=>k.startsWith('sfc.tail.'))])")
    # Cancellation at the host boundary means no call to the clear API.
    before = state(a)
    assert before[0] and before[1] and before[2] and before[4], before
    b.evaluate("window.finishRemoval=confirmed=>confirmed && sfcDoor.clear()")
    assert not b.evaluate("finishRemoval(false)")
    assert state(a) == before
    assert (b if other else a).evaluate('sfcDoor.clear()')
    a.wait_for_timeout(300)
    a.evaluate("""fix({timestamp:Date.now(),coords:{latitude:32.1,longitude:-117,accuracy:2}})""")
    for page in (a, b):
        assert state(page) == [False, False, [], 0, 0, 0], state(page)
    # A fresh recording after a confirmed removal is not the old one.
    record(a)
    assert state(a)[0] and state(a)[4]
    assert a.evaluate('sfcDoor.clear()')
    for page in (a, b):
        assert state(page) == [False, False, [], 0, 0, 0], state(page)
        page.reload(wait_until='domcontentloaded')
        page.wait_for_function("()=>window.sfcT?.trk?.ready() && !!window.sfcDoor?.clear")
        assert state(page) == [False, False, [], 0, 0, 0], state(page)
    ctx.close()
    print("PASS confirmed removal, other window", other)


def controls(browser):
    ctx = phone(browser)
    a, b = ctx.pages
    record(a)
    # An ordinary store update and a single-track deletion must not stop GPS.
    b.evaluate("""async () => {
      localStorage.setItem('sfc.tracksAt','"update"');
      await sfcT.trk.db.del({id:'other', start:100});
    }""")
    a.wait_for_timeout(100)
    assert state(a)[0] and state(a)[4]
    # Simulate a rejected removal after the earlier, general storage notice.
    b.evaluate("""() => {window.originalWipe=sfcT.trk.db.wipe;
      sfcT.trk.db.wipe=async()=>{throw Error('invented storage refusal')} }""")
    assert not b.evaluate("sfcDoor.clear()")
    a.wait_for_timeout(150)
    still = state(a)
    assert still[0] and still[1] and still[2] and still[4], still
    b.evaluate("() => {sfcT.trk.db.wipe=window.originalWipe}")
    b.evaluate("Object.defineProperty(navigator,'locks',{value:null})")
    assert not b.evaluate("sfcDoor.clear()")
    assert state(a)[0] and state(a)[4]
    b.evaluate("localStorage.clear()")
    a.wait_for_timeout(150)
    assert state(a)[0] and state(a)[4]
    a.evaluate("document.querySelector('#btnTrack').click()")
    a.wait_for_function('async () => (await sfcT.trk.db.all()).tracks.length===1')
    ctx.close()
    print("PASS other delete, update, refusal, storage clear, normal stop")


def interleave(browser, failure):
    ctx = phone(browser)
    a, b = ctx.pages
    record(a)
    before = state(a)
    b.evaluate("""failure => {
      const db = sfcT.trk.db, wipe = db.wipe;
      db.wipe = async (...args) => {
        const result = await wipe(...args);
        await new Promise(resolve => {window.resumeWipe = resolve});
        return result;
      };
      const set = Storage.prototype.setItem, remove = Storage.prototype.removeItem;
      Storage.prototype.setItem = function(k,v) {
        if (failure==='stamp' && k==='sfc.tracksEmptied') throw Error('refused');
        return set.call(this,k,v);
      };
      Storage.prototype.removeItem = function(k) {
        if (failure==='tail' && k.startsWith('sfc.tail.')) throw Error('refused');
        return remove.call(this,k);
      };
      window.result = sfcDoor.clear();
    }""", failure)
    b.wait_for_function("()=>!!window.resumeWipe")
    if not failure:
        a.evaluate("document.querySelector('#btnTrack').click()")
        a.wait_for_timeout(200)
    result = b.evaluate("() => {resumeWipe(); return result}")
    a.wait_for_timeout(200)
    assert result == (not failure), (failure, result, state(a))
    if failure:
        assert state(a) == before, (failure, before, state(a))
        assert not b.evaluate("localStorage.getItem('sfc.tracksEmptied')")
        a.evaluate("document.querySelector('#btnTrack').click()")
        a.wait_for_function("async ()=> (await sfcT.trk.db.all()).tracks.length===1")
        a.wait_for_timeout(150)
    expected = [False, False, [], int(bool(failure)), 0, int(bool(failure))]
    for p in (a, b):
        assert state(p) == expected, (failure, state(p))
        p.reload(wait_until='domcontentloaded')
        p.wait_for_function("()=>window.sfcT?.trk?.ready() && !!window.sfcDoor?.clear")
        assert state(p) == expected, (failure, state(p))
    ctx.close()
    print("PASS", failure or "Stop after wipe", "and reload")


def startup(browser, kind):
    ctx = phone(browser)
    a, b = ctx.pages
    record(a)
    c = ctx.new_page()
    c.set_default_timeout(7000)
    c.add_init_script("""{
      // Delay the first recovery write, after the snapshot has been read.
      let test, tracker;
      Object.defineProperty(window,'sfcT',{configurable:true,get:()=>test,set(t){
        test=t;
        Object.defineProperty(t,'trk',{configurable:true,get:()=>tracker,set(v){
          tracker=v;
          const put=v.db.put;
          v.db.put=async (...args)=>{
            v.db.put=put;
            const fail=await new Promise(resolve=>{window.proceed=resolve});
            if(fail) throw Error('try small store');
            return put(...args);
          };
        }});
      }});
    }""")
    c.goto(BASE, wait_until='domcontentloaded')
    c.wait_for_function("()=>!!window.proceed")
    if kind == 'refused':
        b.evaluate("Object.defineProperty(navigator,'locks',{value:null})")
    if kind != 'cancel':
        b.evaluate("() => {window.removal=sfcDoor.clear().then(v=>window.outcome=v)}")
        b.wait_for_function("""async ()=>window.outcome!==undefined ||
          (await navigator.locks.query()).pending.some(x=>x.name==='sfc-recording')""")
    c.evaluate("fail => window.proceed(fail)", kind == 'fallback')
    c.wait_for_function("()=>sfcT.trk.ready()")
    if kind != 'cancel':
        assert b.evaluate("removal") == (kind != 'refused')
    a.wait_for_timeout(250)
    if kind in ('cancel','refused'):
        assert state(a)[0], kind
        a.evaluate("document.querySelector('#btnTrack').click()")
        a.wait_for_timeout(300)
        assert state(a)[3] == 1
    else:
        for p in (a,b,c):
            assert state(p) == [False,False,[],0,0,0], (kind,state(p))
            assert not p.evaluate("JSON.parse(localStorage.getItem('sfc.tracks')||'[]').length")
            p.reload(wait_until='domcontentloaded')
            p.wait_for_function("()=>window.sfcT?.trk?.ready()")
            assert state(p) == [False,False,[],0,0,0], (kind,'reload',state(p))
    ctx.close()
    print("PASS startup",kind)


if __name__ == '__main__':
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        for kind in ('normal','fallback','cancel','refused'):
            startup(br, kind)
        remove(br, True)
        remove(br, False)
        controls(br)
        for failure in ('','stamp','tail'):
            interleave(br, failure)
        br.close()
