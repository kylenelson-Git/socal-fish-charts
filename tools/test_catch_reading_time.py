"""Offline catch form. Each station measurement has its own Pacific time."""
import datetime as dt
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/'
AT = dt.datetime(2026, 12, 11, 23, tzinfo=dt.timezone.utc)
SAMPLE = dict(id='demo', name='Sample Pier', lat=33.29, lon=-118.27,
              windKn=6, windDir=270, gustKn=9, windT='2026-12-11T13:00Z',
              waveFt=3.2, waveS=10, waveT='2026-12-11T17:35:00Z',
              waterF=64.5, waterT='2026-12-11T19:00:00.000Z')


def source(route):
    url = route.request.url
    if not url.startswith(BASE):
        return route.abort()
    if urlsplit(url).path.endswith('/data/now.json'):
        return route.fulfill(json={'built': AT.isoformat(), 'stations': [SAMPLE]},
                             headers={'X-SFC-Saved': '1'})
    return route.continue_()


def rows(page):
    page.wait_for_function("""() => [...document.querySelectorAll('#lfCond dt')]
        .some(d => d.textContent === 'Wind')""")
    return page.locator('#lfCond dt').evaluate_all("""items => Object.fromEntries(
        items.map(d => [d.textContent, d.nextElementSibling.innerText]))""")


def exercise(browser):
    ctx = browser.new_context(viewport=dict(width=390, height=844), device_scale_factor=1,
                              is_mobile=True, has_touch=True, service_workers='block',
                              timezone_id='America/New_York', reduced_motion='reduce')
    ctx.route('**/*', source)
    p = ctx.new_page()
    errors = []
    p.on('pageerror', lambda e: errors.append(str(e)))
    p.clock.set_fixed_time(AT)
    seed = dict(test=1, portSet=1, tipsSeen=1, ver='9.9.9', lastBackup=int(AT.timestamp()*1000),
                state=dict(port=2, screen='day'))
    p.add_init_script(f"for(const [k,v] of Object.entries({json.dumps(seed)})) localStorage.setItem('sfc.'+k,JSON.stringify(v))")
    p.goto(BASE+'index.html#map', wait_until='domcontentloaded')
    p.wait_for_function("() => document.body.dataset.ready === '1' && window.sfcT?.NOW?.stations[0]?.id === 'demo'")
    p.evaluate("sfcT.fastTap(33.29,-118.27)")
    p.locator('#lfMore').wait_for()
    p.wait_for_timeout(1200)
    p.locator('#lfMore').click()
    p.locator('#lfSave').wait_for(timeout=6000)
    p.wait_for_timeout(1200)
    p.locator('#lfSpecies [data-s=Dorado]').click()
    p.fill('#lfNotes', 'My wind was 4 kn at 3 PM')
    r = rows(p)
    assert '6 kn from W' in r['Wind'] and 'gusts 9 at 5 AM (Sample Pier)' in r['Wind'], r['Wind']
    assert 'at 9:35 AM (Sample Pier)' in r['Waves'], r['Waves']
    assert '64.5°F at 11 AM' in r['Water'], r['Water']
    print('PASS independent wind, wave and water times')
    p.locator('#lfSave').click()
    p.locator('#logForm').wait_for(state='hidden')
    p.reload(wait_until='domcontentloaded')
    p.wait_for_function("() => document.body.dataset.ready === '1' && window.sfcT?.catches.length === 1")
    e = p.evaluate("sfcT.catches[0]")
    assert e['notes'] == 'My wind was 4 kn at 3 PM'
    for field, key in [('wind', 'windT'), ('waves', 'waveT'), ('buoy', 'waterT')]:
        assert e['cond'][field]['observed'] == SAMPLE[key], e['cond'][field]
    p.evaluate('id => sfcT.v036.edit(id)', e['id'])
    assert rows(p) == r
    print('PASS saved readings and notes after reload')
    for width in (390, 320):
        p.set_viewport_size(dict(width=width, height=844))
        dl = p.locator('#lfCond')
        dl.evaluate("el => el.scrollIntoView({block:'center'})")
        p.wait_for_timeout(300)
        assert dl.evaluate('el => el.scrollWidth <= el.clientWidth + 1'), width
        if len(sys.argv) > 2:
            p.screenshot(path=str(Path(sys.argv[2])/f'readings-{width}.png'))
        print('PASS form width', width)
    p.fill('#lfNotes', 'Corrected note')
    p.locator('#lfSave').click()
    p.locator('#logForm').wait_for(state='hidden')
    edited = p.evaluate('sfcT.DB.all().then(a=>a[0])')
    assert edited['notes'] == 'Corrected note'
    for key in ('wind', 'waves', 'buoy'):
        assert edited['cond'][key] == e['cond'][key]
    print('PASS editing a note preserves each measurement')
    # Reopen pre-existing examples. Phone time and the current feed must have no effect.
    examples = [
        ('2026-12-11T17:00:00Z', '2026-12-11T15:00Z', ''),
        ('2026-12-11T17:00:01Z', '2026-12-11T15:00Z', ' at 7 AM'),
        ('2026-12-11T17:00:00Z', '2026-12-11T19:00Z', ''),
        ('2026-12-11T16:59:59Z', '2026-12-11T19:00Z', ' at 11 AM'),
        ('2026-12-11T09:00:00Z', '2026-12-11T06:59Z', ' at 10:59 PM on Dec 10'),
        ('2026-11-01T09:45:00Z', '2026-11-01T07:44Z', ' at 12:44 AM'),
        ('2026-03-08T10:30:00Z', '2026-03-08T08:31Z', ''),
        ('2026-12-11T17:00:00Z', None, ''),
        ('2026-12-11T17:00:00Z', '2026-02-30T12:00Z', ''),
    ]
    for i, (caught, read, expected) in enumerate(examples):
        item = dict(e, id='example'+str(i), t=caught,
                    cond=dict(live=True, wind=dict(kn=6, at='Test')))
        if read:
            item['cond']['wind']['observed'] = read
        p.evaluate('item => { sfcT.catches.push(item); sfcT.v036.edit(item.id); }', item)
        wind = rows(p)['Wind']
        assert wind == '6 kn'+expected+' (Test)', (caught, read, wind)
        print('PASS offset example', i+1)
    for i, (stamp, expected) in enumerate([
        ('2026-12-11T17:35Z', ', 9:35 AM'),
        ('2026-12-11T17:35:08Z', ', 9:35 AM'),
        ('not a time', ''),
        ('2026-02-30T12:00Z', ''),
        ({'t': 1}, ''),
    ]):
        item = dict(e, id='history'+str(i), cond=dict(live=True, wind=dict(kn=6, at='Test', nm=3),
                    filled=dict(wind=dict(t=stamp))))
        p.evaluate('item => { sfcT.catches.push(item); sfcT.v036.edit(item.id); }', item)
        wind = ' '.join(rows(p)['Wind'].split())
        assert wind == '6 kn (Test) Filled in later · 3 nm away'+expected, (stamp, wind)
        print('PASS historical timestamp', i+1)
    assert not errors, errors
    ctx.close()


if __name__ == '__main__':
    with sync_playwright() as api:
        b = api.chromium.launch()
        exercise(b)
        b.close()
