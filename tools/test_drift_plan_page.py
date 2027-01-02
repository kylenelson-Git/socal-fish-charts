"""Drift plan in a disconnected browser with only synthetic positions and forecasts."""
from test_drift_parts import HERE, HOST, NOW, POINTS, shell, sync_playwright, timedelta

web = HERE.parent / 'web'
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=['--disable-background-networking'])
    page = browser.new_page(offline=True, service_workers='block', viewport={'width': 320, 'height': 750})
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.clock.install(time=NOW - timedelta(seconds=10))
    page.clock.pause_at(NOW)
    page.set_content(shell(web))
    for path in ('vendor/leaflet.js', 'drift.js'):
        page.add_script_tag(content=(web/path).read_text(encoding='utf-8-sig'))
    page.evaluate(HOST, POINTS)
    page.evaluate("""() => {
      const host = document.createElement('details');
      host.id='trialPage'; host.open=true;
      host.style='position:fixed;inset:0;z-index:9999;background:white;overflow:auto;font-size:20px';
      document.body.append(host);
      const issued = Date.now();
      window.data = {wind:{kt:8,dir:270},current:{u:.6*.514444,v:0},issued,origin:Date.UTC(2026,11,11,19)};
      const settings = {windAge:12*3600000,currentAge:6*3600000,fish:'Halibut', spots:[{name:'Reef 01', lat:0,lon:0},{name:'Bank',lat:0,lon:.001}],
        hours:[8,12,16].map(h=>({label:h===12?'Noon':h===8?'8 AM':'4 PM',time:Date.UTC(2026,11,12,h+8)})),
        day:'Saturday', at:(p,t)=>{if(window.broken)throw Error('bad input');return p.lon && window.opposite ? {...data,wind:{kt:8,dir:90},current:{u:-.6*.514444,v:0}} : {...data, current:p.lon ? null : data.current}},
        stamp:()=> '12:15 PM', leave:()=>{}, changeFish:()=>{}};
      trial.api.planner(host,settings);
      window.refreshWarning = (spots) => {
        const old = document.querySelector('#trialPage');
        const keep = old.driftChoice?.();
        const next = old.cloneNode(false);
        old.replaceWith(next);
        trial.api.planner(next,{...settings,spots:spots.map(i=>settings.spots[i]),keep});
      };
    }""")
    panel = page.locator('#trialPage')
    def check(ok, name):
        if not ok:
            raise AssertionError(name + ': ' + panel.inner_text()[:450])
        print('PASS', name)
    def drawn():
        return panel.locator('svg').count() == 1
    def refresh():
        page.clock.run_for(3100)
    check(drawn() and '1.0 kn E' in panel.inner_text() and '525 ft' in panel.inner_text(), 'first guess and uncertainty')
    check('12:15 PM' in panel.inner_text() and 'Pacific' in panel.inner_text(), 'issue time')
    def source():
        return ' '.join(panel.locator('[data-answer]').inner_text().split())
    check('Current forecast for Sat 8 AM · Based on Fri 11 AM radar' in source(), 'forecast and radar use separate Pacific hours')
    for width in (320, 390):
        page.set_viewport_size({'width':width, 'height':750})
        check(panel.evaluate('e=>e.scrollWidth<=e.clientWidth'), 'large text fits '+str(width))
    panel.locator('[data-hour="2"]').evaluate('e=>e.click()')
    check(panel.locator('[data-time]').input_value() == '2', 'time changes')
    afternoon = 'Current forecast for Sat 4 PM · Based on Fri 11 AM radar'
    check(afternoon in source() and 'Sat 8 AM' not in source(), 'changing time keeps the radar observation')
    panel.locator('[data-spot]').select_option('1')
    check(not drawn() and 'current' in panel.inner_text().lower(), 'no coverage at other spot')
    page.evaluate('window.opposite=true')
    refresh()
    check('1.0 kn W' in panel.inner_text(), 'opposite drift at stop two')
    page.evaluate('refreshWarning([0,1])')
    check(afternoon in source(), 'warning redraw retains both times')
    check('1.0 kn W' in panel.inner_text() and panel.locator('[data-time]').input_value()=='2',
          'warning update keeps west stop and 4 PM')
    page.evaluate('refreshWarning([1,0])')
    check(panel.locator('[data-spot]').input_value()=='0' and '1.0 kn W' in panel.inner_text(), 'identity after reorder')
    page.evaluate('refreshWarning([0])')
    check(not drawn() and 'unavailable' in panel.inner_text().lower(), 'removed stop clears result')
    panel.locator('[data-spot]').select_option('0')
    for key, value in [('issued','Date.now()-13*3600000'), ('origin','Date.now()-7*3600000'),
                       ('wind','null'), ('current','null'), ('issued','NaN'), ('origin','Date.now()+10000'),
                       ('wind','{kt:null,dir:10}'), ('current','{u:null,v:0}')]:
        page.evaluate(f'() => {{ window.saved=data.{key}; data.{key}={value}; }}')
        refresh()
        check(not drawn() and 'Based on' not in source(), key+' unavailable or invalid '+value)
        page.evaluate(f'() => {{ data.{key}=saved; }}')
    page.evaluate('window.broken=true')
    refresh()
    check(not drawn(), 'failed read clears line')
    page.evaluate('window.broken=false;data.current.u=0')
    refresh()
    check(drawn() and '0.4 kn E' in panel.inner_text(), 'zero is measured')
    page.evaluate('data.current.u=.6*.514444;trial.supply({reserve:true})')
    refresh()
    check('Trial patch' in panel.inner_text() and not drawn(), 'reserve warning retained')
    page.evaluate('trial.supply({reserve:false})')
    panel.locator('[data-measured]').evaluate('e=>e.click()')
    page.evaluate('refreshWarning([0])')
    check(panel.locator('[data-measured]').get_attribute('aria-pressed')=='true','keeps measured mode')
    check(not drawn() and page.evaluate('trial.count()') == 0, 'no fabricated measurement or automatic GPS')
    panel.locator('[data-trial]').evaluate('e=>e.click()')
    check(page.evaluate('trial.count()') == 1, 'one existing boat watcher')
    for i in range(38):
        if i:
            page.clock.run_for(5000)
        page.evaluate('p=>trial.fix(p)', [.6*.514444*i*5/111195,0])
        if i==35:
            check(not drawn(), 'no premature correction')
    refresh()
    check(drawn() and '0.6 kn N' in panel.inner_text(), 'boat replaces east guess with north measurement')
    check('Based on' not in source() and 'Current forecast for' not in source(), 'measured drift has no forecast label')
    page.clock.run_for(66000)
    check(not drawn(), 'stale GPS removes measured line')
    check(not errors, 'no page errors '+str(errors))
    browser.close()
