"""An empty local phone, invented service records, no external requests."""
from playwright.sync_api import sync_playwright
from test_trip_fuel import open_page, BASE

KEY = "sfc.service"

def show(p):
    p.evaluate("sfcT.home.go('settings')")
    p.locator('#serviceLog summary').first.wait_for()
    if not p.locator('#serviceLog').evaluate('e=>e.open'):
        p.locator('#serviceLog summary').first.click()
    p.locator('#svcMeter').wait_for()

def saved(p):
    return p.evaluate("k=>JSON.parse(localStorage.getItem(k))", KEY)

def success(p):
    p.locator('#svcStatus').filter(has_text="Saved").wait_for()

def service_reminder(browser):
    p = open_page(browser)
    def log():
        p.evaluate("sfcT.home.go('log')")
        p.locator('#hlog').wait_for()
    log()
    assert not p.is_visible('#hlogDue') and not p.locator('#bkNow').count()
    show(p)
    p.click('#svcRead')
    p.fill('#svcHours','12.5')
    p.click('#svcSubmit')
    success(p)
    log()
    assert p.is_visible('#hlogDue'), 'service alone must trigger the Log book reminder'
    assert p.locator('#bkLast #bkNow').count() == 1, 'Mine needs a backup action too'
    assert not p.evaluate("localStorage.getItem('sfc.lastBackup')")
    # Simulate the receipt timestamp only, without opening a file picker.
    for days, due in [(1,False),(15,True)]:
        show(p)
        p.evaluate("days=>localStorage.setItem('sfc.lastBackup',JSON.stringify(Date.now()-days*86400000))",days)
        log()
        assert p.is_visible('#hlogDue') == due, days
    assert saved(p)['events'][0]['hours'] == 12.5
    p.context.close()
    print('PASS service only, empty phone, recent and due backup reminders')

def run(browser):
    p=open_page(browser)
    errors=[]
    p.on('pageerror',lambda error: errors.append(str(error)))
    show(p)
    assert 'No reading' in p.inner_text('#svcMeter') and not saved(p)
    assert 'unavailable' in p.inner_text('#svcEstimate').lower()
    p.click('#svcRead')
    p.fill('#svcHours','-1')
    p.click('#svcSubmit')
    p.locator('#svcStatus').filter(has_text='one decimal').wait_for()
    assert not saved(p)
    p.fill('#svcHours','184.6')
    p.click('#svcSubmit')
    success(p)
    first=saved(p)
    assert first['boatId'] and first['events'][0]['hours']==184.6
    p.click('#svcEdit')
    p.fill('#svcName','Blue Skiff')
    p.fill('#svcEngine','Port outboard')
    p.click('#svcSubmit')
    success(p)
    assert saved(p)['boatId']==first['boatId']
    for key,date in [('service','2026-12-01'),('flare','2032-01-04')]:
        p.click('#svc'+key)
        p.fill('#svcDate',date)
        p.click('#svcSubmit')
        success(p)
    assert 'Due' in p.inner_text('#svcservice') and '2032' in p.inner_text('#svcflare')
    assert 'Due' in p.inner_text('#serviceLog summary')
    print('PASS empty, typed reading, boat identity and owner reminders')
    p.click('#svcAdd')
    p.select_option('#svcKind','repair')
    p.fill('#svcWork','Repair <bow> line')
    p.click('#svcSubmit')
    success(p)
    assert 'Repair <bow> line' in p.inner_text('#svcOpen') and p.locator('#svcOpen bow').count()==0
    p.click('#svcOpen button')
    success(p)
    assert 'Repair <bow> line' in p.inner_text('#svcHistory') and not p.locator('#svcOpen button').count()
    p.click('#svcAdd')
    p.fill('#svcWork','Oil change')
    p.click('#svcSubmit')
    success(p)
    assert 'Oil change' in p.inner_text('#svcHistory') and '184.6' in p.inner_text('#svcMeter')
    original=saved(p)
    p.reload()
    show(p)
    assert saved(p)==original and 'Blue Skiff' in p.inner_text('#serviceLog')
    assert 'Port outboard' in p.inner_text('#serviceLog')
    print('PASS repair, completion, service, escaped note and reload')
    for width in [320,390]:
        p.set_viewport_size(dict(width=width,height=660))
        style=p.add_style_tag(content='#serviceLog, #serviceLog * {font-size:32px!important}')
        for k in ['svcEdit','svcAdd','svcRead','svcservice']:
            p.locator('#'+k).click()
            assert p.locator('#serviceLog').evaluate("""root=>[root,...root.querySelectorAll('button,input,select,summary,p')].every(e=>
                !e.checkVisibility() || (e.getBoundingClientRect().right<=innerWidth+1 &&
                (e.matches('input,select') || e.scrollWidth<=e.clientWidth+2) &&
                (!e.matches('button,input,summary,select') || e.getBoundingClientRect().height>=44)))"""),(width,k)
            p.click('#svcCancel')
        style.evaluate('e=>e.remove()')
    print('PASS double type at 320 and 390, tap sizes and fit')
    p.click('#svcRead')
    p.fill('#svcHours','186')
    p.evaluate("""() => {window.normalSet=Storage.prototype.setItem; Storage.prototype.setItem=function(k,v) {
        if(k==='sfc.service')throw Error('test quota');return normalSet.call(this,k,v)}}""")
    p.click('#svcSubmit')
    p.locator('#svcStatus').filter(has_text='Could not save').wait_for()
    assert saved(p)==original and p.input_value('#svcHours')=='186'
    p.evaluate("() => {Storage.prototype.setItem=normalSet}")
    q=p.context.new_page()
    q.set_default_timeout(6000)
    q.goto(BASE, wait_until='domcontentloaded')
    q.wait_for_function("()=>document.body.dataset.ready==='1'")
    show(q)
    q.click('#svcRead')
    q.fill('#svcHours','190')
    q.click('#svcSubmit')
    success(q)
    p.click('#svcSubmit')
    p.locator('#svcStatus').filter(has_text='changed').wait_for()
    assert saved(p)['events'][-1]['hours']==190
    p.click('#svcCancel')
    assert '190' in p.inner_text('#svcMeter')
    q.close()
    print('PASS full storage and stale tab preserve saved data')
    file=p.evaluate("async()=>JSON.parse(await sfcT.links.backup())")
    assert file['service']==saved(p)
    other=open_page(browser)
    restore="async d=>sfcDoor.restore(new File([JSON.stringify(d)], 'synthetic.json'))"
    other.evaluate(restore,dict(file,service=dict(file['service'],events=[{}])))
    assert not saved(other)
    other.evaluate(restore,file)
    assert saved(other)==file['service']
    other.evaluate(restore,{k:v for k,v in file.items() if k!='service'})
    other.evaluate(restore,dict(file,service=original))
    assert saved(other)==file['service']
    assert other.evaluate('sfcDoor.clear()') and not saved(other)
    other.context.close()
    p.evaluate("document.querySelector('#hideBtn').click()")
    assert 'Blue Skiff' not in p.inner_text('#serviceLog')
    assert not errors,errors
    print('PASS local round trip, malformed, older file, conflicts, clear and hide')
    p.context.close()

def coverage(browser):
    from test_remove_recording import phone, record
    ctx=phone(browser)
    p=ctx.pages[0]
    show(p)
    p.click('#svcRead')
    p.fill('#svcHours','0')
    p.click('#svcSubmit')
    success(p)
    first=saved(p)
    assert first['events'][0]['hours']==0
    p.evaluate("sfcT.home.go('map')")
    record(p)
    p.evaluate("document.querySelector('#btnTrack').click()")
    p.wait_for_function('async () => (await sfcT.trk.db.all()).tracks.length===1')
    assert p.evaluate("async () => (await sfcT.trk.db.all()).tracks[0].boatId")==first['boatId']
    ctx.close()
    print('PASS zero is a reading and a newly recorded track keeps its boat')

    other=open_page(browser)
    now=other.evaluate("Date.now()")
    log=dict(first,name='Sample Skiff',engine='Single outboard',service='2027-02-01',flare='2027-04-01',
             events=[dict(first['events'][0],hours=184.6,at=now-10_800_000)])
    track=dict(name='Test',id='t1',boatId=log['boatId'],start=now-9_000_000,
               pts=[[33,-118,n*60,0] for n in range(139)],dist=0,dur=8280)
    file=dict(app='socal-fish-charts',v=1,service=log,tracks=[track,dict(track,id='t2',boatId=None,start=now-8_500_000)])
    other.evaluate("d=>sfcDoor.restore(new File([JSON.stringify(d)],'sample.json'))",file)
    show(other)
    assert '+2.3 h' in other.inner_text('#svcEstimate'),other.inner_text('#svcEstimate')
    assert '184.6 h' in other.inner_text('#svcMeter')
    assert saved(other)==log
    print('PASS only assigned track time shown separately, unchanged typed meter')
    other.context.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        b=pw.chromium.launch()
        service_reminder(b)
        run(b)
        coverage(b)
        b.close()
