"""Offline 189 phone checks. Optional FINE_MEASURE=1 adds throttled redraw and V8 figures."""
import base64
import math
import os
import re
import statistics
import sys
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/'
MEASURE = os.getenv('FINE_MEASURE') == '1'
CLOCK = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)


def piece(name, case):
    main = name == 'main'
    if main:
        row = col = 0
        nx, ny, lat, lon = 649, 568, 30.3, -120.6
    else:
        row, col = map(int, name.split('-')[1:])
        nx, ny, lat, lon = 661, 671, 21.9, -118.8
    x, y = col * (nx - 1), row * (ny - 1)
    # A continuous ramp crossing both interior boundaries and their intersection.
    a = [round(15 * math.sin((i + x - 660) / 15)) for i in range(nx)]
    field = bytearray()
    for j in range(ny):
        v = (120 if main else 170) + round(15 * math.sin((j + y - 670) / 15))
        field.extend(bytes(v + z for z in a))
    if case == 'gap':
        # Both taps are valid on the ordinary grids. A complete file can
        # still be missing an interior patch of otherwise known water.
        cx, cy = (304, 396) if main else (660, 670)
        start, end = max(0, cx-15-x), min(nx, cx+16-x)
        if start < end:
            for j in range(max(0, cy-16-y), min(ny, cy+17-y)):
                field[j*nx+start:j*nx+end] = bytes([255]) * (end-start)
    if case == 'blank':
        field[:] = bytes([255]) * len(field)
    if case == 'seam' and row == col == 1:
        field[0] += 1
    grid = dict(nx=nx, ny=ny, res=.0075, lat0=lat + y * .0075, lon0=lon + x * .0075)
    item = dict(v=1, region='main' if main else 'baja', row=row, col=col, grid=grid,
                day='2026-12-09' if main else '2026-12-10', built='2026-12-11T19:35Z' if main else '2026-12-11T19:42Z',
                temp='t16:' + base64.b64encode(field).decode())
    if case == 'old' and (main or row == col == 1):
        item['built'] = '2026-12-11T18:22Z'
    if case == 'short' and (main or row == col == 1):
        item['temp'] = 't16:AAAA'
    return item


def measure(ctx, page, case, region, lat, lon):
    session = ctx.new_cdp_session(page)
    session.send('Emulation.setCPUThrottlingRate', {'rate': 4})
    def memory():
        session.send('HeapProfiler.collectGarbage')
        u = session.send('Runtime.getHeapUsage')
        return [round(u[k] / 1048576, 2) for k in ('usedSize', 'backingStorageSize')]
    page.wait_for_timeout(1600)
    redraw = """async () => {const a=performance.now(); sfcT.maps.redraw();
        await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
        return performance.now()-a}"""
    page.evaluate(redraw)
    times = [round(page.evaluate(redraw)) for _ in range(7)]
    for z in (8, 9, 10, 9, 8, 9, 10, 9, 8):
        page.evaluate('p=>void sfcT.map.setView(p.slice(0,2),p[2],{animate:false})',
                      [lat + (z-8)*.14, lon + (z-8)*.12, z])
        page.wait_for_timeout(800)
    page.wait_for_timeout(1600)
    print(case, region, 'median ms', statistics.median(times), times, 'heap/backing MiB', memory(), flush=True)
    session.detach()


def check(browser, case):
    ctx = browser.new_context(viewport=dict(width=390, height=844), device_scale_factor=2,
                              is_mobile=True, has_touch=True, service_workers='block',
                              reduced_motion='reduce', timezone_id='America/Los_Angeles')
    page = ctx.new_page()
    page.clock.set_fixed_time(CLOCK)
    page.add_init_script("""for(const [k,v] of Object.entries({test:1,portSet:1,ver:'9.9.9',tipsSeen:1,
      state:{port:2,breaks:false,iso:false,mode:'temps',under:'gray',screen:'day',speed:20,cur:'off',
      ov:'temp'}}))localStorage.setItem('sfc.'+k,JSON.stringify(v))""")
    errors, calls = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    def set_switch(r):
        value = 'false' if case == 'off' else 'true'
        js, n = re.subn(r'\bfineGrid:\s*(?:true|false|![01])\b', 'fineGrid:' + value, r.fetch().text())
        if n != 1:
            errors.append(f'expected one fineGrid switch, found {n}')
        r.fulfill(body=js, content_type='application/javascript')
    def serve(r):
        name = r.request.url.split('/')[-1].split('.')[0]
        calls.append(name)
        if case == 'missing' and name == 'baja-0-1' and calls.count(name) == 1:
            r.fulfill(status=404)
        else:
            r.fulfill(json=piece(name, case))
    def baseline(r):
        data = r.fetch().json()
        main = 'app.json' in r.request.url
        layer = data if main else data['t']
        grid = data['grid'] if main else layer
        field = bytes([110 if main else 145]) * (grid['nx'] * grid['ny'])
        layer.pop('temp15', None)
        layer['temp'] = 't16:' + base64.b64encode(field).decode()
        layer.update(brk=[], iso=[])
        r.fulfill(json=data)
    page.route('**/data/app.json*', baseline)
    page.route('**/data/baja.json*', baseline)
    page.route('**/app.js', set_switch)
    page.route('**/data/fine/*', serve)
    page.goto(BASE, wait_until='domcontentloaded')
    page.wait_for_selector('body[data-ready="1"]', timeout=30000)
    assert not errors, errors
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate('void sfcT.map.setView([33.27,-118.32],8,{animate:false})')
    page.wait_for_timeout(800)
    assert calls == ([] if case == 'off' else ['main']), calls
    north = page.evaluate('sfcT.layers.today(33.27,-118.32)')
    if MEASURE and case in ('off', 'good'):
        measure(ctx, page, case, 'main', 33.27, -118.32)
    page.evaluate('void sfcT.map.setView([26.925,-113.85],8,{animate:false})')
    def until(expression):
        for _ in range(80):
            if page.evaluate(expression):
                return
            page.wait_for_timeout(100)
        raise AssertionError((expression, calls, errors))
    until('sfcT.layers.today(26.925,-113.85) != null')
    if case == 'good':
        until('Math.abs(sfcT.layers.today(26.925,-113.85)-72.2)<1e-6')
    page.wait_for_timeout(750)
    if MEASURE and case in ('off', 'good'):
        measure(ctx, page, case, 'baja', 26.925, -113.85)
    assert sorted(calls) == ([] if case == 'off' else
        ['baja-0-0', 'baja-0-1', 'baja-1-0', 'baja-1-1', 'main']), calls
    cross = page.evaluate("""[-1,-.5,0,.5,1].flatMap(y=>[-1,-.5,0,.5,1].map(x=>
        sfcT.layers.today(26.925+y*.0075,-113.85+x*.0075)))""")
    if case == 'good':
        for i, reading in enumerate(cross):
            assert abs(reading - (72.2 + .08 * (i//5 + i%5 - 4))) < 1e-5, cross
    if case == 'missing':
        assert abs(cross[12] - 68.2) < 1e-5
        page.evaluate("sfcT.layers.refresh(true)")
        until('Math.abs(sfcT.layers.today(26.925,-113.85)-72.2)<1e-6')
        assert calls.count('main') == 1 and calls.count('baja-0-1') == 2, calls
        page.evaluate("sfcT.layers.refresh(true)")
        assert len(calls) == 9, calls
    assert not errors, errors
    ctx.close()
    print('checked', case, north, cross[12], flush=True)
    return north, cross


if __name__ == '__main__':
    with sync_playwright() as p:
        b = p.chromium.launch()
        base = check(b, 'off')
        assert abs(base[0]-62.6)<1e-6 and abs(base[1][12]-68.2)<1e-6, base
        fine = check(b, 'good')
        assert fine[0] != base[0] and fine[1] != base[1]
        for fault in ('missing', 'seam'):
            assert check(b, fault) == (fine[0], base[1])
        for fault in ('gap', 'old', 'short', 'blank'):
            assert check(b, fault) == base
        b.close()
        print('PASS fine grid')
