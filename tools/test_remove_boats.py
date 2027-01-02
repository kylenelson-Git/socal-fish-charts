"""Remove invented local boats from an ephemeral offline phone."""
from playwright.sync_api import sync_playwright
from test_trip_fuel import BASE, serve

A, B = [f'30000000-0000-4000-8000-{i:012d}' for i in (1, 2)]


def records(key, name, value):
    meter = dict(id=f'40000000-0000-4000-8000-{value:012d}', at=1700000000000,
                 kind='meter', hours=value)
    return dict(service=dict(v=1, boatId=key, name=name, engine='Synthetic',
                             service='', flare='', events=[meter]),
                fuel=dict(Type='Diesel', Kn='18', Burn='7', Tank=str(value),
                          Price='5', Reserve='6', Troll='', Idle=''))


def fixture():
    boats, profiles = [], {}
    data = {'sfc.' + k: v for k, v in records(A, 'Old seed', 41).items()}
    for key, name, value in [(A, 'Test active', 51), (B, 'Test archived', 61)]:
        boats.append(dict(id=key, name=name, archived=key == B, engine='Synthetic',
                          state=dict(speed=18), **records(key, name, value)))
        profiles[key] = dict(speed=value - 30, driftMin=15 if key == A else 60)
        for k, v in records(key, name, value + 1).items():
            data[f'sfc.boat.{key}.{k}'] = v
    data['sfc.boats'] = dict(v=1, rev=3, active=A, boats=boats)
    data['sfc.boatSettings'] = dict(v=1, common={}, profiles=profiles)
    return data


def stored(page):
    # Key presence matters even if a JSON null masks the original record.
    return page.evaluate("""() => Object.fromEntries(Object.keys(localStorage)
        .filter(k => ['sfc.boats','sfc.boatSettings','sfc.service','sfc.fuel'].includes(k)
                  || k.startsWith('sfc.boat.'))
        .map(k => [k, JSON.parse(localStorage.getItem(k))]))""")


def reopen(ctx):
    p = ctx.new_page()
    p.goto(BASE, wait_until='domcontentloaded')
    p.wait_for_function("()=>window.sfcT?.trk.ready() && document.body.dataset.ready==='1'")
    p.evaluate("document.querySelector('#serviceLog').open = true")
    p.locator('#svcMeter').wait_for(state='attached')
    return p, p.evaluate("""() => ['#svcBody h3','#svcMeter','#fuelTank'].map(sel => {
        const el = document.querySelector(sel);
        return el.value ?? el.textContent;
    })""")


def test(ctx):
    ctx.set_default_timeout(6000)
    ctx.route('**/*', serve)  # Local fixtures only. All other origins aborted.
    seed = ctx.new_page()
    seed.route(BASE + 'fixture', lambda r: r.fulfill(content_type='text/html', body='<title>Fixture</title>'))
    seed.goto(BASE + 'fixture')
    assert seed.evaluate('localStorage.length') == 0
    data = fixture()
    seed.evaluate("""data => {
        localStorage.setItem('sfc.test','1');
        for (const [k,v] of Object.entries(data)) localStorage.setItem(k,JSON.stringify(v));
    }""", data)
    assert stored(seed) == data
    seed.close()  # No init script can recreate a boat on reopen.

    p, before = reopen(ctx)
    assert before == ['Test active', '52 h', '52'], before
    # Startup can populate additional defaults. Check the seeded fields, not the defaults.
    original = stored(p)
    for key, value in data.items():
        if key == 'sfc.boatSettings':
            for boat_id, prefs in value['profiles'].items():
                assert prefs.items() <= original[key]['profiles'][boat_id].items(), boat_id
        else:
            assert original.get(key) == value, key
    print('Seed verified:', before, len(data), 'keys')
    ok = p.evaluate('sfcDoor.clear()')
    immediate = stored(p)
    p.close()
    fresh, shown = reopen(ctx)
    later = stored(fresh)
    print('clear returned:', ok)
    for stage, values in [('after clear', immediate), ('on reopen', later)]:
        print(stage, {k.replace(A, 'ACTIVE').replace(B, 'ARCHIVED'):
              'null' if v is None else 'retained' if v == original.get(k) else 'changed'
              for k, v in values.items()})
    print('Reopened name, meter, tank:', shown)
    assert ok is True and not immediate and not later and shown == ['Your boat', 'No reading', ''], \
        'Phone removal must erase profiles, overrides, settings and legacy seeds across reopen'


if __name__ == '__main__':
    with sync_playwright() as pw:
        with pw.chromium.launch() as browser:
            with browser.new_context(offline=True, service_workers='block',
                                     viewport=dict(width=390, height=844)) as ctx:
                test(ctx)
