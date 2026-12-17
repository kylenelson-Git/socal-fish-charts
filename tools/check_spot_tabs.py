"""Point this at the local fixture server. Use only invented data in a clean browser."""
import asyncio
import json
import sys
from urllib.parse import urlsplit
from playwright.async_api import async_playwright

base = sys.argv[1]
assert urlsplit(base).hostname in ('127.0.0.1', 'localhost')
failures, passed = [], []
def check(name, ok):
    (passed if ok else failures).append(name)
    print('PASS' if ok else 'FAIL', name, flush=True)

async def until(page, expression):
    for _ in range(100):
        if await page.evaluate(expression):return
        await page.wait_for_timeout(30)
    raise AssertionError(expression)
async def click(page, selector):
    await page.locator(selector).evaluate('el=>el.click()')
async def names(page):
    return await page.evaluate("() => JSON.parse(localStorage.getItem('sfc.marks') || '[]').map(m=>m.name)")
async def reload(page):
    await page.goto(base+'index.html#map', wait_until='domcontentloaded')
    await page.reload(wait_until='domcontentloaded')
    await page.wait_for_selector("body[data-ready='1']", timeout=20000)
async def start(page, name):
    await click(page, '#btnSpot')
    await page.fill('#sfName', name)
    await click(page, '#sfType [data-t=kelp]')
async def save(page, name):
    await start(page, name)
    await click(page, '#sfSave')
    await page.wait_for_selector('#spotForm[hidden]', state='attached')
async def renamed(page, i, value):
    await click(page, f'#markList [data-ed="{i}"]')
    await page.locator('#markList input').evaluate('(e,v)=>{e.value=v}', value)
    await click(page, f'#markList [data-ok="{i}"]')
    await until(page, "!document.querySelector('#markList input')")
async def restore(page, data):
    return await page.evaluate('s=>sfcT.imp.restore(s)',json.dumps({'app':'socal-fish-charts', **data}))

async def run(browser):
    ctx = await browser.new_context(viewport={'width':375,'height':750}, is_mobile=True, has_touch=True, service_workers='block')
    errors = []
    try:
        await ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(base) else r.abort())
        await ctx.add_init_script("""localStorage.setItem('sfc.test','1');
          localStorage.setItem('sfc.state','{"port":2}');localStorage.setItem('sfc.ver','"0.31.0"');
          localStorage.setItem('sfc.portSet','1');
          Object.defineProperty(navigator,'geolocation',{value:{getCurrentPosition:(ok,err)=>err({code:1}),watchPosition:()=>0,clearWatch:()=>{}}});
          Object.defineProperty(navigator,'permissions',{value:{query:async()=>({state:'denied'})}})""")
        a,b = await ctx.new_page(), await ctx.new_page()
        for p in (a,b):
            p.set_default_timeout(5500)
            p.on('pageerror',lambda e:errors.append(e))
            await p.goto(base+'index.html#map',wait_until='domcontentloaded')
            await p.wait_for_selector("body[data-ready='1']",timeout=20000)
        await save(a,'Alpha')
        await save(b,'Beta')
        await reload(a)
        check('both acknowledged saves survive reopen', await names(a)==['Alpha','Beta'])
        if failures:return
        await renamed(a,0,'Reef')
        await renamed(b,0,'Old edit')
        check('stale edit refused',await names(a)==['Reef','Beta'])
        await renamed(a,1,'Kelp')
        await click(b,'#markList [data-del="1"]')
        await until(b, "document.querySelector('#toast').textContent.includes('another window')")
        check('stale delete refused',await names(a)==['Reef','Kelp'])
        await click(a,'#markList [data-del="0"]')
        await a.wait_for_selector('#toast .undo')
        await save(b,'Gamma')
        check('new save preserves deletion',await names(b)==['Kelp','Gamma'])
        await click(a,'#toast .undo')
        await until(a, "JSON.parse(localStorage.getItem('sfc.marks')).length===3")
        check('undo retains the other tab’s addition',await names(a)==['Reef','Kelp','Gamma'])
        await restore(b,{'marks':[{'lat':33.5,'lon':-119.25,'name':'Restored'}]})
        check('merge against latest during restore',await names(b)==['Reef','Kelp','Gamma','Restored'])
        await a.evaluate('s=>sfcT.imp.gpx(s)','<gpx version="1.1"><wpt lat="33.65" lon="-119.43"><name>GPX</name></wpt></gpx>')
        expected=['Reef','Kelp','Gamma','Restored','GPX']
        check('GPX keeps other marks',await names(a)==expected)
        await until(b, "JSON.parse(localStorage.getItem('sfc.marks')).length===5")
        check('both tabs converge after GPX',await names(b)==expected)
        await restore(b,{'log':[]})
        check('empty restore makes no old write',await names(a)==expected)
        await start(b,'Retry')
        await b.evaluate("""()=>{const write=Storage.prototype.setItem;
            Storage.prototype.setItem=function(k,v){if(k==='sfc.marks')throw new DOMException('full','QuotaExceededError');return write.call(this,k,v)};
            window.releaseSpace=()=>{Storage.prototype.setItem=write}}""")
        await click(b,'#sfSave')
        await until(b, "!document.querySelector('#spotForm').inert")
        check('failed save keeps original and retryable draft',await names(a)==expected and
            await b.is_visible('#spotForm') and await b.input_value('#sfName')=='Retry')
        await b.evaluate("releaseSpace()")
        await click(b,'#sfSave')
        await b.wait_for_selector('#spotForm[hidden]',state='attached')
        expected.append('Retry')
        check('retry adds exactly once',await names(b)==expected)
        await start(a,'One')
        await start(b,'Two')
        await a.evaluate("""()=>{navigator.locks.request('sfc.marks',()=>new Promise(r=>{window.unlock=r}))}""")
        await until(a, "!!window.unlock")
        await asyncio.gather(a.evaluate("()=>{const el=document.querySelector('#sfSave');el.click();el.click()}"),click(b,'#sfSave'))
        await until(a, "async()=> (await navigator.locks.query()).pending.filter(x=>x.name==='sfc.marks').length>=2")
        check('writes wait for shared lock',await names(b)==expected)
        await a.evaluate("unlock()")
        for p in (a,b):await p.wait_for_selector('#spotForm[hidden]',state='attached')
        for p in (a,b):
            await until(p, "JSON.parse(localStorage.getItem('sfc.marks')).length===8")
        check('simultaneous saves each written once',sorted(await names(a))==sorted(expected+['One','Two']) and await names(a)==await names(b))
        await b.evaluate("Object.defineProperty(navigator,'locks',{value:undefined})")
        await save(a,'Later')
        await save(b,'Fallback')
        check('older browser re-reads for sequential writes',(await names(b))[-2:]==['Later','Fallback'])
        await b.evaluate("""()=>{
            const get=Storage.prototype.getItem;
            window.staleCount=0;
            Storage.prototype.getItem=function(k){
                if(k==='sfc.marks' && staleCount++<3)return '[]';
                return get.call(this,k);
            }
            window.refreshReads=()=>{Storage.prototype.getItem=get}
        }""")
        await save(b,'After delay')
        await b.evaluate("window.staleCount=0")
        async with b.expect_download() as dl:
            await b.evaluate("document.querySelector('#setBackup').onclick()")
        with open(await (await dl.value).path()) as f:
            snapshot=json.load(f)
        check('backup also rejects three stale reads',len(snapshot.get('marks',[]))==11 and
              'hash' not in snapshot and 'guard' not in snapshot)
        await b.evaluate("refreshReads()")
        check('three outdated reads cannot clear saved spots',len(await names(b))==11 and (await names(b))[-1]=='After delay')
        await b.evaluate("""()=>{
            const get=Storage.prototype.getItem;
            Storage.prototype.getItem=function(k){return k==='sfc.marks' ? '[]' : get.call(this,k)};
            window.refreshReads=()=>{Storage.prototype.getItem=get}
        }""")
        await start(b,'Hold')
        await click(b,'#sfSave')
        await until(b, "!document.querySelector('#spotForm').inert")
        more=[]
        b.on('download',lambda d:more.append(d))
        await b.evaluate("document.querySelector('#setBackup').onclick()")
        await until(b, "document.querySelector('#toast').textContent.includes('another window')")
        check('unresolved stale read blocks backup',not more and 'another window' in (await b.inner_text('#toast')))
        await b.evaluate("refreshReads()")
        check('persistent disagreement leaves original and draft intact',len(await names(a))==11 and await b.is_visible('#spotForm'))
        await click(b,'#sfClose')
        await a.evaluate("localStorage.setItem('sfc.marks','broken')")
        await start(b,'Keep')
        await click(b,'#sfSave')
        await until(b, "!document.querySelector('#spotForm').inert")
        check('unreadable list never replaced',await b.evaluate("localStorage.getItem('sfc.marks')")== 'broken' and await b.is_visible('#spotForm'))
        check('no page errors',not errors)
    finally:
        await ctx.close()

async def main():
    async with async_playwright() as pw:
        b=await pw.chromium.launch()
        try:await run(b)
        finally:await b.close()
    print(len(passed),'passed',len(failures),'failed')
    if failures:sys.exit(1)
if __name__=='__main__':asyncio.run(main())
