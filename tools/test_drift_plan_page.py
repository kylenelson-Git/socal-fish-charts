"""Drift plan in a disconnected browser with only synthetic positions and forecasts."""
import os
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
    for path in ('vendor/leaflet.js', 'depth.js', 'drift.js'):
        page.add_script_tag(content=(web/path).read_text(encoding='utf-8-sig'))
    page.evaluate(HOST, POINTS)
    page.evaluate("""() => {
      const host = document.createElement('details');
      host.id='trialPage'; host.open=true;
      host.style='position:fixed;inset:0;z-index:9999;background:var(--panel);overflow:auto;font-size:16px';
      document.body.append(host);
      const issued = Date.now();
      window.data = {wind:{kt:8,dir:270},current:{u:.6*.514444,v:0},issued,origin:Date.UTC(2026,11,11,19)};
      window.shown=[];
      const settings = {showStart:p=>shown.push(p),windAge:12*3600000,currentAge:6*3600000,fish:'Halibut', spots:[{name:'Reef 01', lat:0,lon:0},{name:'Bank',lat:0,lon:.001}],
        hours:[8,12,16,18].map(h=>({label:h===12?'Noon':h===8?'8 AM':h===16?'4 PM':'6 PM',time:Date.UTC(2026,11,12,h+8)})),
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
        return panel.locator('.drpPin.end').count() == 1
    def refresh():
        page.clock.run_for(3100)
    check(panel.locator('.drpLead').count() == 1 and 'west of Reef 01' in panel.inner_text()
          and panel.locator('[data-show]:visible').count() == 1, 'start before chart with one map action')
    check('Depth lines aren’t on this phone.' in panel.inner_text() and
          all(t in panel.inner_text() for t in ('Start here','Your spot','In 15 min','525 ft')), 'offline diagram is honest')
    check(panel.locator('.drpLead').bounding_box()['y'] < panel.locator('svg').bounding_box()['y'], 'read before chart')
    show = panel.locator('[data-show]')
    show.evaluate('e=>e.click()')
    check(page.evaluate('shown.length===1 && Math.abs(shown[0].lat)<1e-12 && Math.abs(shown[0].lon+.514444*300/111195)<1e-8 && trial.count()===0'),
          'only exact five-minute start passed to map, no GPS')
    page.evaluate('trial.supply({reserve:true})')
    show.evaluate('e=>e.click()')
    check(page.evaluate('shown.length===1') and 'Trial patch' in panel.inner_text() and not show.is_visible()
          and not panel.locator('.drpHow').evaluate('e=>e.open'), 'closure wins tap before refresh even with details shut')
    page.evaluate('trial.supply({reserve:false})')
    # An invented sloping bed, through the real contour code. Never use the app's actual tiles.
    page.evaluate("""() => {
      const dl=SFCDepth, {M,PAD,SCALE,FT}=dl;
      dl.savedGrid=async(z,x,y)=>{
        if(z!==15)return null;
        const g=new Int16Array(M*M);
        for(let j=0;j<M;j++) for(let i=0;i<M;i++){
          const a=(x-16384)*256+i-PAD,b=(y-16384)*256+j-PAD;
          g[j*M+i]=Math.round(-(90+.1*b+.04*a+2*Math.sin(.09*a+.06*b)+.45*Math.cos(.28*b-.16*a))*SCALE/FT);
        }
        return g;
      };
    }""")
    refresh()
    check(panel.locator('[data-depth] polyline').count()>0 and not panel.locator('[data-depth-note]').is_visible(),
          'offline depth grid draws projected contours')
    def fits():
        return panel.evaluate("""e=>[e,...e.querySelectorAll('.drp,button,summary,.drpLead,[data-range],.drpNote')].every(n=>
          !n.clientWidth || n.scrollWidth<=n.clientWidth+1)""")
    for look in ('day','sun','night','nv'):
        page.evaluate("""look=>{const e=document.documentElement;e.className=e.dataset.sd=look;
            trialPage.style.fontSize='32px'}""", look)
        for state in (False,True):
            panel.locator('.drpHow').evaluate('(e,v)=>e.open=v',state)
            check(fits(),look+' at 320px double text, details '+str(state))
    page.evaluate("document.documentElement.className=document.documentElement.dataset.sd='day';trialPage.style.fontSize='16px'")
    panel.locator('.drpHow').evaluate('e=>e.open=false')
    page.set_viewport_size({'width':390,'height':900})
    def shot(name):
        if os.environ.get('DRIFT_SHOTS'):
            panel.evaluate('e=>e.scrollTop=0')
            panel.locator('.drp').screenshot(path=name+'.png', animations='disabled')
    panel.locator('[data-hour="2"]').evaluate('e=>e.click()')
    shot('d1built')
    page.evaluate('window.both={...data};data.wind=null')
    refresh()
    check('Wind forecast unavailable' in panel.inner_text() and 'Current forecast' not in panel.inner_text(), 'only wind missing')
    page.evaluate('data.current=null')
    refresh()
    check('Current forecast unavailable' in panel.inner_text() and 'Wind forecast unavailable' in panel.inner_text()
          and panel.locator('[data-trial]').is_visible() and not show.is_visible() and not drawn(), 'no invented drift when both missing')
    shot('d1missing')
    page.evaluate("window.data=both;trialPage.style.fontSize='20px'")
    panel.locator('[data-hour="0"]').evaluate('e=>e.click()')
    panel.locator('.drpHow').evaluate('e=>e.open=true')
    check(drawn() and '1.0 kn E' in panel.inner_text() and '525 ft' in panel.inner_text(), 'first guess and uncertainty')
    check('12:15 PM' in panel.inner_text() and 'Pacific' in panel.inner_text(), 'issue time')
    def source():
        return ' '.join(panel.locator('[data-source]').text_content().split())
    check('Current forecast for Sat 8 AM · Based on Fri 11 AM radar' in source(), 'forecast and radar use separate Pacific hours')
    for width in (320, 390):
        page.set_viewport_size({'width':width, 'height':750})
        check(panel.evaluate('e=>e.scrollWidth<=e.clientWidth'), 'large text fits '+str(width))
    panel.locator('[data-hour="2"]').evaluate('e=>e.click()')
    check(panel.locator('[data-hour="2"]').get_attribute('aria-pressed') == 'true', 'time changes')
    afternoon = 'Current forecast for Sat 4 PM · Based on Fri 11 AM radar'
    check(afternoon in source() and 'Sat 8 AM' not in source(), 'changing time keeps the radar observation')
    panel.locator('[data-spot]').select_option('1')
    check(not drawn() and 'current' in panel.inner_text().lower(), 'no coverage at other spot')
    page.evaluate('window.opposite=true')
    refresh()
    check('1.0 kn W' in panel.inner_text(), 'opposite drift at stop two')
    page.evaluate('refreshWarning([0,1])')
    check(afternoon in source(), 'warning redraw retains both times')
    check('1.0 kn W' in source() and panel.locator('[data-hour="2"]').get_attribute('aria-pressed')=='true',
          'warning update keeps west stop and 4 PM')
    page.evaluate('refreshWarning([1,0])')
    check(panel.locator('[data-spot]').input_value()=='0' and '1.0 kn W' in source(), 'identity after reorder')
    page.evaluate('refreshWarning([0])')
    check(not drawn() and 'unavailable' in panel.inner_text().lower(), 'removed stop clears result')
    panel.locator('.drpHow').evaluate('e=>e.open=true')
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
    page.evaluate('trial.supply({cut:true})')
    refresh()
    check('reach land' in panel.inner_text() and not show.is_visible(), 'no map start across land')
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
    check(drawn() and '0.6 kn N' in source(), 'boat replaces east guess with north measurement')
    check('Based on' not in source() and 'Current forecast for' not in source(), 'measured drift has no forecast label')
    last_fix = page.evaluate('trial.api.place().t')
    page.clock.run_for(66000)
    check(not drawn(), 'stale GPS removes measured line')
    # Wall time goes backwards but still reads later than the last fix.
    # Expired motion must stay unavailable until a new measurement arrives.
    page.clock.set_system_time(last_fix / 1000 + 15)
    refresh()
    check(not drawn() and 'GPS signal too old' in panel.inner_text(), 'expired drift stays expired after clock rollback')
    check(page.evaluate('trial.api.place().stale'), 'Map agrees with Trip Plan after rollback')
    page.evaluate('p=>trial.fix(p)', [.6*.514444*203/111195,0])
    refresh()
    check(not page.evaluate('trial.api.place().stale'), 'a new fix after rollback restores the position')
    # One shared drift controller. Leaving Trip Plan must not strand a GPS
    # watcher or put the Map into measured mode when the user plans a drift.
    page.evaluate("""() => {
      const page = document.querySelector('#trialPage');
      page.open = false;
      page.hidden = true;  // simulate leaving the full-screen Trip Plan fixture
      trial.supply({wind:{kt:10,dir:0,made:''},flow:{u:.25,v:0,from:'test radar'}});
      trial.start();
    }""")
    refresh()
    card = page.locator('#readout.dp')
    assert 'ended the drift' in page.evaluate('window.endMessage')
    assert card.is_visible() and 'First guess' in card.inner_text()
    assert page.evaluate("trial.count() === 0 && trial.api.state().mode === 'plan'")
    card.locator('[data-dp="m15"]').click()
    refresh()
    assert page.evaluate("trial.api.state().min === 15 && trial.count() === 0")
    print('PASS Map drift after Trip Plan, time choice and watcher cleanup')
    check(not errors, 'no page errors '+str(errors))
    browser.close()
