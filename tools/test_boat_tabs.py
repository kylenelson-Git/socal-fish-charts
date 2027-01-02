"""Synthetic watch in one tab, switching and delayed weather in another."""
import json
from urllib.parse import urlsplit
from test_trip_fuel import BASE, WEB, serve, sync_playwright

A, B = [f'20000000-0000-4000-8000-{i:012d}' for i in (1, 2)]


def boat(key, name, port, speed, minutes):
    return dict(id=key, name=name, engine='', service=None,
                state=dict(port=port, speed=speed, driftMin=minutes),
                fuel=dict(Type='Diesel', Kn=str(speed), Burn='7', Tank='36',
                          Price='5', Reserve='6', Troll='', Idle=''))


fleet = dict(v=1, rev=2, active=A, boats=[boat(A, 'First', 0, 18, 15), boat(B, 'Second', 1, 24, 60)])
hook = """
window.twin = {
  select: id => changeBoat(boatTicket(), {kind:'select',id}).then(d=>d.active,e=>e.message),
  alarm: () => { Object.assign(S,{dShallow:true,dShallowFt:25}); return save(); },
  settings: () => [S.dShallow,S.dShallowFt,S.navDash],
  startTrack, recording: () => !!rec,
  migrate: () => firstBoat().then(()=>true,()=>false),
  anStart, anStop, fix: lat => fixes.get(anWatch)(position(lat)),
  watch: () => [!!anchor, fixes.has(anWatch), anLast?.d],
  write: (speed,driftMin,Tank) => {
    Object.assign(S,{speed,driftMin});
    return [save(),store.set('fuel',{...pageSelection.fuel,Tank})];
  },
  profile: () => [boatTicket().active,S.port,S.speed,S.driftMin,store.get('fuel').Tank],
  log: async () => (await DB.all()).map(x=>[x.species,x.boatId,x.boatName]).sort(),
  fastSave, warnings: () => ALERTS.filter(x=>mineAlert(x)).map(x=>x.id),
  deliver: hazard => {
    const pending = weatherRequests.get('alerts').promise;
    const iso = ms => new Date(Date.now()+ms).toISOString();
    const properties = {id:'B1',event:'Gale Warning',geocode:{UGC:['PZZ655']},
      sent:iso(-10000),onset:iso(-5000),ends:iso(3600000),expires:iso(3600000)};
    reply(Response.json({type:'FeatureCollection',updated:iso(hazard ? 0 : -60000),
      features:hazard ? [{properties}] : []}));
    return pending;
  }
};
"""
init = """
localStorage.setItem('sfc.test','1');
if (!localStorage.getItem('sfc.boats')) localStorage.setItem('sfc.boats',JSON.stringify(%s));
window.AudioContext = window.webkitAudioContext = undefined;
let watchId = 0;
window.fixes = new Map();
window.position = latitude => ({coords:{latitude,longitude:-117,accuracy:3},timestamp:Date.now()});
Object.defineProperty(navigator,'geolocation',{value:{
  getCurrentPosition: cb => queueMicrotask(()=>cb(position(32))),
  watchPosition: cb => { const id = ++watchId; fixes.set(id,cb); return id },
  clearWatch: id => fixes.delete(id)
}});
const realFetch = window.fetch.bind(window);
window.fetch = (url,...args) => String(url).startsWith('https://api.weather.gov/alerts/')
  ? new Promise(resolve=>window.reply=resolve) : realFetch(url,...args);
""" % json.dumps(fleet)


def route(r):
    url = urlsplit(r.request.url)
    if url.netloc == urlsplit(BASE).netloc:
        if url.path == '/app.js':
            src = (WEB / 'app.js').read_text(encoding='utf8')
            mark = 'function readService('
            assert src.count(mark) == 1
            return r.fulfill(content_type='application/javascript', body=src.replace(mark, hook + mark))
        if url.path == '/data/spots.json':
            ports = [dict(n='South', lat=32, lon=-117), dict(n='North', lat=34, lon=-118)]
            return r.fulfill(json=dict(ports=ports, spots=[], boundary=[]))
    serve(r)


def open_tab(p):
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function("()=>window.twin && window.reply && document.body.dataset.ready==='1'")


def races(browser):
    failures, errors = [], []

    def check(label, ok):
        print('PASS' if ok else 'FAIL', label, flush=True)
        if not ok:
            failures.append(label)

    def close_activity(active, other):
        active.close()
        other.wait_for_function("async()=>!(await navigator.locks.query()).held.some(l=>l.name==='sfc-boat-recording')")

    def pair(old=False):
        ctx = browser.new_context(viewport=dict(width=390, height=844), service_workers='block')
        ctx.set_default_timeout(6000)
        ctx.route('**/*', route)
        ctx.add_init_script(init.replace("if (!localStorage.getItem('sfc.boats'))", "if (false)") if old else init)
        pages = ctx.new_page(), ctx.new_page()
        for p in pages:
            p.on('pageerror', lambda e: errors.append(str(e)))
            open_tab(p)
        return pages

    a, b = pair()
    b.evaluate('twin.deliver(true)')
    ids = "JSON.parse(localStorage['sfc.alerts']).list.map(x=>x.id)"
    assert b.evaluate(ids) == ['B1']
    a.wait_for_function("()=>JSON.parse(localStorage.getItem('sfc.alerts'))?.list[0]?.id==='B1'")
    a.evaluate('twin.deliver(false)')
    open_tab(b)
    check('same boat retains newer gale', b.evaluate(ids) == ['B1'])
    assert a.evaluate('twin.alarm()')
    # Wait for cross-process delivery, leaving the second tab's controls untouched.
    b.wait_for_function("id=>JSON.parse(localStorage.getItem('sfc.boatSettings'))?.profiles[id]?.dShallowFt===25", arg=A)
    assert b.evaluate('twin.settings().slice(0,2)') == [False, 10]
    dash = b.evaluate("document.querySelector('#setDash').click(); twin.settings()[2]")
    open_tab(b)
    saved = b.evaluate('twin.settings()')
    check(f'dashboard and alarm saved together {saved} vs {dash}', saved == [True, 25, dash])
    a.context.close()

    a, b = pair()
    a.evaluate("sfcT.drift.api().plan(L.latLng(32.65,-117.28),30)")
    a.locator('[data-dp=go-live]').evaluate('el=>el.click()')
    a.wait_for_function("()=>JSON.parse(localStorage.getItem('sfc.driftOwner'))?.startsWith('+')")
    assert not a.evaluate("localStorage.getItem('sfc.drift')")
    check('drift before GPS blocks switch', b.evaluate('twin.select', B) != B)
    close_activity(a, b)
    check('closed pre-fix drift releases switch', b.evaluate("JSON.parse(localStorage['sfc.boats']).active") == B
          or b.evaluate('twin.select', B) == B)
    b.context.close()

    a, b = pair()
    assert b.evaluate('twin.select', B) == B
    a.wait_for_function("id=>JSON.parse(localStorage['sfc.boats']).active===id", arg=B)
    a.evaluate("sfcT.ahead.nav(32.2,-117.2)")
    open_tab(b)
    check('stale course cannot follow new boat', not b.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))"))
    a.context.close()

    a, b = pair(True)
    a.evaluate('twin.startTrack()')
    a.wait_for_function('()=>twin.recording()')
    check('legacy recording before GPS blocks enrollment', not b.evaluate('twin.migrate()'))
    close_activity(a, b)
    check('closed legacy tab releases enrollment', b.evaluate('twin.migrate()'))
    b.context.close()
    assert not errors and not failures, (errors, failures)


def test(browser):
    ctx = browser.new_context(viewport=dict(width=390, height=844), service_workers='block')
    ctx.set_default_timeout(6000)
    ctx.route('**/*', route)
    ctx.add_init_script(init)
    errors, failures = [], []

    def check(label, got, want):
        if got != want:
            failures.append(label)
        print('PASS' if got == want else 'FAIL', label, got)

    a, b = ctx.new_page(), ctx.new_page()
    for page in (a, b):
        page.on('pageerror', lambda e: errors.append(str(e)))
        open_tab(page)
    a.evaluate("twin.anStart()")  # Hidden in this build. Leave all feature flags alone.
    a.wait_for_function("()=>twin.watch()[1]")
    marker = a.evaluate("localStorage.getItem('sfc.anchor')")
    assert marker and a.evaluate("twin.profile()") == [A, 0, 18, 15, '36']
    blocked = b.evaluate("twin.select", B)
    assert 'anchor watch' in blocked and b.evaluate("JSON.parse(localStorage['sfc.boats'])") == fleet
    print('PASS existing tab B blocked:', blocked)
    assert a.evaluate("localStorage.getItem('sfc.anchor')") == marker
    a.evaluate("sfcT.fastTap(32,-117)")  # Finish this A catch after B's switch.
    open_tab(b)  # Reopen B while A still owns the live GPS callback.
    check('B reopen retains watch', b.evaluate("localStorage.getItem('sfc.anchor')") == marker, True)
    result = b.evaluate("twin.select", B)
    selected = b.evaluate("JSON.parse(localStorage['sfc.boats']).active")
    check('B still blocked while A watches', [result, selected], [blocked, A])
    live, registered, distance = a.evaluate("twin.fix(32.0001); twin.watch()")
    assert live and registered and 10 < distance < 12
    print('PASS A still processing GPS, metres', round(distance, 2))
    a.evaluate("twin.anStop()")
    assert a.evaluate("twin.watch().slice(0,2)") == [False, False]
    if selected == A:  # If B already switched, keep that failure and still test late writes.
        assert b.evaluate("twin.select", B) == B
        print('PASS switch after normal stop')
    else:
        assert selected == B
    open_tab(b)  # Page tickets are fixed at startup.
    assert b.evaluate("twin.write(27,60,'88')") == [True, True]
    assert b.evaluate("twin.deliver(true)") and b.evaluate("twin.warnings()") == ['B1']
    b.evaluate("sfcT.fastTap(34,-118); twin.fastSave('Yellowtail','released')")
    assert b.evaluate("JSON.parse(localStorage['sfc.alerts']).list.map(x=>x.id)") == ['B1']
    before = b.evaluate("localStorage.getItem('sfc.boatSettings')")
    assert before and b.evaluate("twin.log()") == [['Yellowtail', B, 'Second']]
    print('PASS normal stop, B settings, warning and catch')
    check('late settings and fuel refused', a.evaluate("twin.write(9,30,'11')"), [False, False])
    a.evaluate("twin.fastSave('Calico bass','released')")
    assert a.evaluate("twin.deliver(false)")  # A's older, empty response arrives last.
    check('B live warning', b.evaluate("twin.warnings()"), ['B1'])
    check('shared warning cache', b.evaluate(
        "JSON.parse(localStorage['sfc.alerts']).list.map(x=>x.id)"), ['B1'])
    assert b.evaluate("localStorage.getItem('sfc.boatSettings')") == before
    open_tab(b)  # Next warning fetch is held so only persisted warnings can appear.
    check('B reopened profile', b.evaluate("twin.profile()"), [B, 1, 27, 60, '88'])
    check('catch history', b.evaluate("twin.log()"),
          [['Calico bass', A, 'First'], ['Yellowtail', B, 'Second']])
    check('B reopened warning', b.evaluate("twin.warnings()"), ['B1'])
    ctx.close()
    assert not errors and not failures, (errors, failures)


if __name__ == '__main__':
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        try:
            races(br)
            test(br)
        finally:
            br.close()
