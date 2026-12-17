"""Fixes from the live review of v0.36.12 (Dec 15), one check group per item:
  1. the map readout's buttons never show raw code: no "${" in any button (the group button sat in a single-quoted string), and no
     single- or double-quoted string in web/*.js holds "${" (it would print as-is);
  2. a bait report from an earlier day says its day: "yesterday 7:30 PM", "Sun 7:05 AM" within a week, "Dec 2" past that, plain "8:16 AM" today
     (Plan's Today list, the trip plan's words and the Plan page card all use baitWhen; the bait card says "As of yesterday 7:30 PM");
  9. at 320x640 on the Map with Temps on and a NOAA outage notice: the notice is one tappable line that opens in full, the map keeps at least half
     the screen above the bar, and the "Temperature" / "Water color" labels neither overlap nor overflow their buttons;
 12. offline, when the Chart layer's tiles fail, a line says the chart isn't saved on this phone;
 13. a spot inside a bay (Mission Bay's Fiesta Bay, South San Diego Bay) says "Bay: tide sets the flow" instead of the ocean radar's current,
     in the spot list and when its water is tapped; an ocean spot keeps its current;
 15a. the NWS zone forecast's issue time: one 1 hour or more in the future that is in the past 12 hours earlier is the feed's AM/PM slip and is shown
     12 hours earlier ("3:30 PM" read at 12:15 PM shows "3:30 AM"); one in the past is shown as given;
 15b. Log catch from a tapped spot says "the spot you tapped", never "center of the map (no GPS fix)".
(Item 3, Home's Current cell age, is covered by tools/test_home_aging.py.)
    python3 tools/run_gate.py --only test_live_review.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_live_review.py)"""
import asyncio, datetime, glob, json, os, re, sys, urllib.request
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
HERE = os.path.dirname(os.path.abspath(__file__))
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the gate's clock: 12:15 PM in San Diego on Fri Dec 11
OUT = os.environ.get('BAIT_SHOTS', '/tmp/live-review'); os.makedirs(OUT, exist_ok=True)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())

# ---- 1, static: a rough JavaScript reader (comments, regular expressions and nested template literals skipped) that lists every
# '...' or "..." string holding "${"
IDR = re.compile(r'[A-Za-z_$][\w$]*')
def quoted_dollar(src):
    out, i, n, stack, depth, line, prev = [], 0, len(src), [], 0, 1, ''
    def template(i, line):
        while i < n:
            d = src[i]
            if d == '\\': i += 2; continue
            if d == '\n': line += 1
            if d == '`': return i + 1, line
            if d == '$' and src[i + 1:i + 2] == '{': stack.append(depth); return i + 2, line
            i += 1
        return i, line
    while i < n:
        c = src[i]
        if c == '\n': line += 1
        if stack and c == '}' and depth == stack[-1]:
            stack.pop(); i, line = template(i + 1, line); prev = 'x'; continue
        if c == '{': depth += 1
        elif c == '}': depth -= 1
        if src.startswith('//', i): j = src.find('\n', i); i = j if j >= 0 else n; continue
        if src.startswith('/*', i): j = src.find('*/', i); line += src[i:j].count('\n'); i = j + 2; continue
        if c in '\'"':
            j = i + 1
            while j < n and src[j] != c and src[j] != '\n':
                j += 2 if src[j] == '\\' else 1
            if '${' in src[i:j + 1]: out.append((line, src[i:j + 1][:100]))
            i = j + 1; prev = 'x'; continue
        if c == '`': i, line = template(i + 1, line); prev = 'x'; continue
        if c == '/' and re.match(r'[(,=:\[!&|?{};+\-*%<>~^]$|return$|typeof$|^$', prev):
            j, cls = i + 1, False
            while j < n and src[j] != '\n':
                d = src[j]
                if d == '\\': j += 2; continue
                if d == '[': cls = True
                elif d == ']': cls = False
                elif d == '/' and not cls: break
                j += 1
            i = j + 1; prev = 'x'; continue
        if not c.isspace():
            m = IDR.match(src, i)
            if m: prev = m.group(0); i = m.end(); continue
            prev = c
        i += 1
    return out

STATE = {"port": 2}   # Mission Bay
NWS_UPDATED = {'v': '2026-12-11T15:30:00-08:00'}   # 3 h 15 min after the clock: the feed's AM/PM slip for 3:30 AM
def zone_forecast():
    return json.dumps({'properties': {'updated': NWS_UPDATED['v'], 'periods': [{'name': 'This Afternoon', 'detailedForecast': 'W wind 5 to 10 kt. Seas 2 to 3 ft.'},
                                                                              {'name': 'Tonight', 'detailedForecast': 'NW wind 10 kt. Seas 3 ft.'}]}})
def bait_body():
    d = json.load(urllib.request.urlopen(BASE + "data/bait.json"))
    for b in d['barges']:
        if b['id'] == 'mb': b.update(asof='12/10 - 7:30p', asofIso='2026-12-10T19:30:00-08:00')   # 16 h 45 min before the clock: yesterday
    return json.dumps(d)

ROWS = """(() => { const r = s => [...document.querySelectorAll(s)].map(b => { const x = b.getBoundingClientRect(); return { t: b.innerText.trim(), l: x.left, r: x.right, top: x.top, b: x.bottom, sw: b.scrollWidth, cw: b.clientWidth }; });
  const bar = document.querySelector('#dayBar').getBoundingClientRect(), top = document.querySelector('#top').getBoundingClientRect(), n = document.querySelector('#tbNote'), nr = n.getBoundingClientRect();
  return { ov: r('#ovPick button'), src: r('#srcPick button'), barTop: bar.top, barH: bar.height, topBottom: top.bottom, vh: innerHeight, vw: innerWidth,
    note: { warn: n.classList.contains('warn'), open: n.classList.contains('open'), h: nr.height, lh: parseFloat(getComputedStyle(n).lineHeight) || 16, t: n.innerText, role: n.getAttribute('role'), exp: n.getAttribute('aria-expanded') },
    tab: (document.querySelector('.tabs .on') || {}).dataset ? document.querySelector('.tabs .on').dataset.tab : null, sheet: document.querySelector('#sheet').dataset.state, page: (p => !!p && !p.hidden)(document.querySelector('#hpage')) }; })()"""

async def main():
    # ---- 1, static
    bad = [(os.path.basename(f), l, s) for f in sorted(glob.glob(os.path.join(HERE, '..', 'web', '*.js'))) for l, s in quoted_dollar(open(f, encoding='utf-8').read())]
    check("1_no_quoted_string_in_web_js_holds_a_template_placeholder", not bad, bad[:5])
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=STATE, extra='', offline_ok=False):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1');" + seed(state=state) + seed(ver="0.31.0", portSet=1) + extra + " } catch (e) {}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            nws = lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=zone_forecast())
            async def route_all(r):
                u = r.request.url
                if re.match(r'https://api\.weather\.gov/zones/coastal/[^/]+/forecast', u): await nws(r)
                elif u.startswith('https://api.weather.gov/alerts/active'): await r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({'type': 'FeatureCollection', 'features': []}))
                elif u.startswith(BASE): await r.continue_()
                else: await r.abort()
            await pg.route('**/*', route_all)
            body = bait_body()
            await pg.route("**/data/bait.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=body))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(1500)
            return ctx, pg, errs
        async def poll(pg, js, ms=8000):
            v = None
            for _ in range(ms // 250):
                v = await pg.evaluate(js)
                if v: return v
                await pg.wait_for_timeout(250)
            return v

        # Both forms must remain usable without permission and ignore obsolete GPS callbacks.
        fake = """window.fixes = [];
          Object.defineProperty(navigator, 'geolocation', {value: {
            getCurrentPosition: (ok, fail) => fixes.push(good => good ?
              ok({coords:{latitude:33.1,longitude:-119.5,accuracy:9},timestamp:Date.now()}) : fail({code:1})),
            watchPosition: () => 0, clearWatch: () => {}
          }});"""
        # A first-use prompt must request GPS. Never silently save map center while waiting.
        for btn,prefix,savebtn in [('btnCatch','lf','lfSave'),('btnCatch','lf','lfQuick'),('btnSpot','sf','sfSave')]:
            ctx, pg, errs = await page(vp=(375,740), extra=fake + """
              Object.defineProperty(navigator,'permissions',{value:{query:async()=>({state:'prompt'})}});
              localStorage.setItem('sfc.logLast',JSON.stringify({species:'Calico bass',kept:'released'}));""")
            pg.set_default_timeout(5500)
            panel = '#spotForm' if prefix=='sf' else '#logForm'
            await pg.tap('#'+btn)
            check(savebtn+'_prompt_starts_fix',await pg.evaluate('fixes.length===1'))
            check(savebtn+'_available',await pg.is_visible('#'+savebtn))
            await pg.tap('#'+savebtn)
            await pg.wait_for_timeout(250)
            def items():
                return 'sfcT.marks' if prefix=='sf' else 'sfcT.catches'
            check(savebtn+'_no_pending_write',await pg.is_visible(panel) and await pg.evaluate(items()+'.length===0'))
            await pg.evaluate('fixes.pop()(true)')
            await pg.wait_for_function("key=>document.getElementById(key).textContent.includes('your GPS position')",arg=prefix+'Pos')
            check(savebtn+'_no_auto_commit',await pg.evaluate(items()+'.length===0'))
            await pg.tap('#'+savebtn)
            await poll(pg,items()+'.length===1')
            row=await pg.evaluate(items()+'[0]')
            check(savebtn+'_retry_saved_fix',row.get('src')=='gps' and row.get('lat')==33.1 and row.get('lon')==-119.5)
            check(savebtn+'_no_page_errors',not errs,errs)
            await ctx.close()

        ctx, pg, errs = await page(vp=(320, 640), extra=fake)
        pg.set_default_timeout(6000)
        for btn, prefix, field in [('btnSpot','sf','sfName'), ('btnCatch','lf','lfBait')]:
            root = '#' + prefix
            await pg.tap('#' + btn)
            check(prefix+'_manual_available_now', await pg.is_visible(root+'Coords'))
            await pg.tap(root+'GPS')
            await pg.evaluate('fixes.pop()(false)')
            check(prefix+'_denied_shows_hint', await pg.is_visible(root+'Hint'))
            await pg.tap(root+'GPS')
            await pg.tap(root+'GPS')
            await pg.evaluate('fixes.pop()(true)')
            await pg.evaluate('fixes.pop()(false)')
            check(prefix+'_newest_fix_wins', 'your GPS position' in await pg.inner_text(root+'Pos')
                  and not await pg.is_visible(root+'Hint'))
            await pg.tap(root+'GPS')
            await pg.wait_for_function('fixes.length > 0')
            await pg.fill('#'+field, 'Test draft')
            await pg.tap(root+'Coords')
            for bad in ['33.5 S, 119.5 E', '-33.5 N, -119.5', '33 60 N 119 30 W', '33.5, +119.5', '33.5, 119.5', '33.5, -119.5 extra',
                        '33′.5, -119.5', '33.5, -129.5', '33 30 N 119 60 W']:
                await pg.fill('#posInput', bad)
                check(prefix+'_invalid_'+bad, await pg.is_disabled('#posUse'))
            await pg.fill('#posInput', '33° 30.000′ N · 119° 15.000′ W' if prefix=='sf' else '33.5, -119.25')
            await pg.tap('#posUse')
            await pg.evaluate('fixes.splice(0).forEach(f => f(true))')
            check(prefix+'_choice_beats_late_fix', '119° 15.000' in await pg.inner_text(root+'Pos'))
            await pg.tap(root+'Pin')
            await pg.locator('#posMap').tap(position={'x':87,'y':94})
            await pg.tap('#posCancel')
            check(prefix+'_cancel_keeps_point_and_draft', '119° 15.000' in await pg.inner_text(root+'Pos') and
                  await pg.input_value('#'+field)=='Test draft')
            check(prefix+'_fits_320', await pg.evaluate("p => {const a=document.querySelector(p); return a.scrollWidth<=a.clientWidth+1}",
                  '#spotForm' if prefix=='sf' else '#logForm .lf-body'))
            if prefix=='sf':
                await pg.tap('#sfSave')
                await pg.wait_for_selector('#spotForm[hidden]', state='attached')
                check('spot_saved_chosen_point', await pg.evaluate("""() => {const m=JSON.parse(localStorage.getItem('sfc.marks')).pop();
                  return m.lat===33.5 && m.lon===-119.25 && m.name==='Test draft' && m.src==='typed'}"""))
            else:
                await pg.tap('#lfSpecies button[data-s] >> nth=0')
                await pg.fill('#lfSeenF','68.2')
                await pg.fill('#lfTime','2026-12-01T10:15')
                await pg.tap('#lfSave')
                await pg.wait_for_selector('#logForm[hidden]', state='attached',timeout=15000)
                read = """async () => new Promise(resolve => { const r=indexedDB.open('sfc');
                  r.onsuccess=()=>{const db=r.result,q=db.transaction('log').objectStore('log').getAll();
                    q.onsuccess=()=>{db.close();resolve(q.result[0])}}})"""
                e=await pg.evaluate(read)
                check('log_saved_point_time_and_gauge',e['lat']==33.5 and e['lon']==-119.25 and e['bait']=='Test draft' and e['src']=='typed'
                      and e['seen']['f']==68.2 and not e['cond']['live'] and 'sst' not in e['cond'])
                await pg.wait_for_timeout(300)
                await pg.evaluate('id=>sfcT.v036.edit(id)',e['id'])
                await pg.tap('#lfPin')
                await pg.locator('#posMap').tap(position={'x':87,'y':94})
                await pg.tap('#posUse')
                await pg.tap('#lfSave')
                await pg.wait_for_selector('#logForm[hidden]', state='attached',timeout=15000)
                changed=await pg.evaluate(read)
                check('pin_edit_retains_original_readings',changed['lon']!=e['lon'] and changed['cond']['beforeEdit']['port']==e['cond']['port']
                      and changed['src']=='pin' and changed['seen']==e['seen'] and changed['t']==e['t'])
        # Playwright can scroll hidden buttons into view automatically, so measure before tapping.
        await pg.set_viewport_size({'width':568,'height':320})
        await pg.tap('#btnSpot')
        for mode in ['Coords','Pin']:
            await pg.tap('#sf'+mode)
            fits=await pg.evaluate("""() => {
                const rect=q=>document.querySelector(q).getBoundingClientRect(), d=rect('#posDialog');
                return ['#posMap','#posTitle','#posTip','#posInput','#posPreview','#posUse','#posCancel'].every(q=>{
                  const b=rect(q);
                  return !b.height || (b.top>=d.top && b.left>=d.left && b.bottom<=d.bottom && b.right<=d.right)
                }) && rect('#posUse').height>=44;
            }""")
            check('landscape_'+mode+'_has_visible_actions',fits)
            await pg.keyboard.press('Escape')
        await pg.tap('#sfClose')
        check('location_no_page_errors', not errs, errs)
        await ctx.close()

        # New drafts must not inherit an old boat fix or silently take a rough location.
        fresh = """window.fixes = []
          Object.defineProperty(navigator, 'permissions', {value:{query: async()=>({state:'granted'})}})
          Object.defineProperty(navigator, 'geolocation', {value:{
            getCurrentPosition: (ok, fail, opts) => {
              window.maxAge = opts.maximumAge
              fixes.push((age, accuracy) => ok({coords:{latitude:33.1,longitude:-119.5,accuracy},timestamp:Date.now()-age}))
            },watchPosition:()=>0,clearWatch:()=>{}
          }})"""
        ctx,pg,errs=await page(vp=(320,640),extra=fresh)
        pg.set_default_timeout(6000)
        for btn, prefix in [('btnSpot','sf'),('btnCatch','lf'),('btnSpot','sf')]:
            root='#'+prefix
            await pg.tap('#'+btn)
            await pg.wait_for_timeout(140)
            original=await pg.inner_text(root+'Pos')
            new=await pg.evaluate('fixes.length===1 && window.maxAge===0')
            check(prefix+'_requests_fresh_position',new and 'your GPS position' not in original)
            for i,(kind,age,precision) in enumerate([('coarse',10,1500),('old',19000,9),('invalid',10,-10),('fresh',10,9)]):
                if i or not await pg.evaluate('fixes.length'): await pg.tap(root+'GPS')
                await pg.wait_for_function('fixes.length>0')
                await pg.evaluate('args=>fixes.pop()(...args)',[age,precision])
                await pg.wait_for_function("key=>document.querySelector(key).textContent==='Use GPS'",arg=root+'GPS')
                label=await pg.inner_text(root+'Pos')
                hint=await pg.is_visible(root+'Hint')
                if kind=='fresh':
                    check(prefix+'_fresh_shows_precision','your GPS position' in label and '30 ft' in label and not hint)
                else:
                    check(prefix+'_'+kind+'_keeps_original',label==original and hint)
            await pg.tap(root+'Close')
        check('fresh_gps_no_errors',not errs,errs)
        await ctx.close()

        # A correction to notes or position must not change a catch's original instant, including
        # the second 1:30 AM of a Pacific clock change. Calendar gaps must leave a draft intact.
        ctx, pg, errs = await page(vp=(375,750), extra=fake)
        pg.set_default_timeout(6000)
        def logcase(tag, **extra):
            return dict({'id':tag, 'species':'Calico bass', 'lat':33.5, 'lon':-119.25,
                         't':'2026-10-01T12:30:37.000Z', 'notes':'Original'}, **extra)
        async def restore_cases(*rows):
            await pg.evaluate('data=>sfcT.imp.restore(data)',json.dumps({'app':'socal-fish-charts','log':rows}))
        async def stored_case(tag):
            return await pg.evaluate('id=>sfcT.catches.find(e=>e.id===id)',tag)
        key='test'*10
        await restore_cases(logcase(key),logcase('time1'),logcase('time2',t='2026-11-01T09:30:37.000Z'))
        await restore_cases(logcase(key+'x',notes='Truncated'),logcase('twice'),logcase('twice',notes='Duplicate'))
        check('restore_keeps_matching_id_prefix',(await stored_case(key))['notes']=='Original')
        check('restore_first_duplicate_survives',(await stored_case('twice'))['notes']=='Original')
        for tag in ['time1','time2']:
            original=await stored_case(tag)
            await pg.evaluate('id=>sfcT.v036.edit(id)',tag)
            await pg.fill('#lfNotes','Corrected')
            await pg.tap('#lfSave')
            await pg.wait_for_selector('#logForm[hidden]',state='attached')
            await poll(pg,"sfcT.catches.find(e=>e.id==='"+tag+"').notes==='Corrected'")
            saved_case=await stored_case(tag)
            check(tag+'_edit_keeps_instant',saved_case['t']==original['t'] and saved_case['notes']=='Corrected')
        for bad_time in ['2026-03-08T02:30','']:
            await pg.evaluate("sfcT.v036.edit('time1')")
            await pg.fill('#lfTime',bad_time)
            await pg.fill('#lfNotes','Keep draft')
            await pg.tap('#lfSave')
            await pg.wait_for_timeout(200)
            check('reject_'+('gap' if bad_time else 'empty')+'_keep_draft',await pg.is_visible('#logForm') and
                  await pg.input_value('#lfNotes')=='Keep draft' and (await stored_case('time1'))['notes']=='Corrected')
            if await pg.is_visible('#logForm'): await pg.tap('#lfClose')
        # A time correction must only retain the original observations. Derived fields follow the edited time.
        base_time='2026-10-01T16:00:00.000Z'
        earlier={'sun':{'txt':'original light'}, 'moon':{'name':'Full moon','lit':100},
                 'tide':{'ft':1.1,'station':'Original','sinceMin':7},'filled':{'sun':True,'moon':True,'tide':True}}
        await restore_cases(logcase('calc',t=base_time,cond=earlier),
                            logcase('late',t=base_time,cond={**earlier,'live':False,'depthFt':140}),
                            logcase('mixed',t=base_time,cond={**earlier,'live':True,'sst':{'f':65.4}}))
        async def retime(tag,local):
            await pg.evaluate('id=>sfcT.v036.edit(id)',tag)
            await pg.fill('#lfTime',local)
            await pg.tap('#lfSave')
            await pg.wait_for_selector('#logForm[hidden]',state='attached')
            await pg.wait_for_timeout(250)
            return (await stored_case(tag))['cond']
        for tag in ['calc','late','mixed']:
            c=await retime(tag,'2026-10-01T06:10')
            check(tag+'_recompute_on_edit',c.get('sun',{}).get('txt') not in [None,'original light'] and
                  c.get('moon',{}).get('lit',100)<100 and c.get('filled',{}).get('sun') and c.get('filled',{}).get('moon'))
            check(tag+'_remove_obsolete_tide',not c.get('tide') and not (set(c.get('beforeEdit',{})) & {'sun','moon','tide','filled'}))
            if tag=='calc': check('derived_only_needs_no_snapshot','beforeEdit' not in c)
            if tag=='late': check('edit_keeps_late_note',c.get('live') is False and c.get('beforeEdit',{}).get('depthFt')==140)
        check('only_original_temperature',c.get('beforeEdit',{}).get('sst')=={'f':65.4} and 'sst' not in c)
        c=await retime('mixed','2026-10-02T09:00')
        check('same_clock_different_day_keeps_separate','sst' not in c and 'beforeEdit' in c)
        c=await retime('mixed','2026-10-01T09:00')
        check('exact_return_recovers_original',c.get('sst')=={'f':65.4} and 'beforeEdit' not in c and c.get('sun',{}).get('txt')!='original light')
        damaged={'sst':{'f':'70'},'waves':{'ft':'bad'},'cur':{'word':'Uphill'},'tide':{'ft':{}},'chl':{'mg':0.31}}
        await restore_cases(logcase('broken',cond=damaged),logcase('prev',cond={'beforeEdit':damaged}))
        for tag in ['broken','prev']:
            opened=False
            try:
                await pg.evaluate('id=>sfcT.v036.edit(id)',tag)
                readings=await pg.inner_text('#lfCond')
                opened='0.31 mg' in readings and ('Original readings' in readings)==(tag=='prev')
            except Exception:
                pass
            check(tag+'_restore_keeps_valid_readings',opened)
            if await pg.is_visible('#logForm'): await pg.tap('#lfClose')
        # Two overlapping imports must never replace live notes or leave duplicate photos.
        pix='data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
        photo_row=logcase('retry',photo='p1',notes='Older backup')
        data=json.dumps({'app':'socal-fish-charts','log':[photo_row],'photos':{'p1':pix}})
        await restore_cases(logcase('retry',notes='Keep local notes'))
        await pg.evaluate('data=>Promise.all([sfcT.imp.restore(data),sfcT.imp.restore(data)])',data)
        async def photo_count():
            return await pg.evaluate("""() => new Promise((resolve,reject)=>{
              const r=indexedDB.open('sfc',1);
              r.onsuccess=()=>{const db=r.result,q=db.transaction('photos').objectStore('photos').count();
                q.onsuccess=()=>{db.close();resolve(q.result)}; q.onerror=()=>reject(q.error)};
              r.onerror=()=>reject(r.error)})""")
        row=await stored_case('retry')
        check('simultaneous_retry_keeps_one_photo_and_notes',row['notes']=='Keep local notes' and row['photo'] and await photo_count()==1)
        # Simulate a failure after photo insertion and before saving that catch. Both changes must roll back.
        retry=json.dumps({'app':'socal-fish-charts','log':[logcase('interrupted',photo='p1')],'photos':{'p1':pix}})
        await pg.evaluate("""async data=>{
          const raw=IDBObjectStore.prototype.put;
          IDBObjectStore.prototype.put=function(v,...args){
            if(this.name==='log' && v.id==='interrupted' && v.photo) throw Error('Simulated interruption');
            return raw.call(this,v,...args)};
          try {await sfcT.imp.restore(data)} finally {IDBObjectStore.prototype.put=raw}
        }""",retry)
        row=await stored_case('interrupted')
        check('retry_after_storage_error_keeps_text_no_orphan',row and not row['photo'] and await photo_count()==1)
        await pg.evaluate('data=>sfcT.imp.restore(data)',retry)
        row=await stored_case('interrupted')
        check('retry_after_storage_error_recovers_photo',row and row['photo'] and await photo_count()==2)
        # Delayed photo processing must not cross edits or attach the earlier of two selections.
        import base64
        async def choose_photo(width):
            src=await pg.evaluate("""w=>{const c=document.createElement('canvas');
                c.width=w;c.height=10;return c.toDataURL()}""",width)
            await pg.set_input_files('#lfPhoto',{'name':'sample.png','mimeType':'image/png',
                                                'buffer':base64.b64decode(src.split(',')[1])})
        async def attached(pid):
            return await pg.evaluate("""id=>new Promise((res,rej)=>{
              const r=indexedDB.open('sfc',1);r.onerror=()=>rej(r.error);
              r.onsuccess=()=>{const db=r.result,q=db.transaction('photos').objectStore('photos').get(id);
                q.onerror=()=>rej(q.error);q.onsuccess=async()=>{db.close();if(!q.result)return res(0);
                  const b=await createImageBitmap(q.result);res(b.width);b.close()}}})""",pid)
        await restore_cases(logcase('otherPhoto'))
        await pg.evaluate("sfcT.v036.edit('interrupted')")
        await pg.wait_for_function("()=>document.querySelector('#lfThumb').naturalWidth===1")
        first_id=row['photo']
        await choose_photo(24)
        await pg.wait_for_function("()=>document.querySelector('#lfThumb').naturalWidth===24")
        await pg.evaluate("""()=>{
          const proto=IDBObjectStore.prototype, raw=proto.put;
          proto.put=function(v,...args){
            const result=raw.call(this,v,...args);
            if(this.name==='log'&&v.id==='interrupted'&&v.photo){
                proto.put=raw;window.abortedPhoto=true;this.transaction.abort()}
            return result}
        }""")
        await pg.tap('#lfSave')
        await pg.wait_for_function("()=>window.abortedPhoto&&!document.querySelector('#lfSave').disabled")
        check('replacement_failure_retains_original_photo',await attached(first_id)==1)
        check('replacement_failure_has_no_orphan',await photo_count()==2)
        await pg.tap('#lfSave')
        await pg.wait_for_selector('#logForm[hidden]',state='attached')
        await pg.wait_for_function("id=>sfcT.catches.find(e=>e.id==='interrupted').photo!==id",arg=first_id)
        second_id=(await stored_case('interrupted'))['photo']
        check('photo_retry_replaces_only_the_right_attachment',await attached(second_id)==24 and await attached(first_id)==0 and await photo_count()==2)
        await pg.evaluate("""()=>{
          const encode=HTMLCanvasElement.prototype.toBlob;
          window.queuedPhoto=[];window.donePhoto=[];
          HTMLCanvasElement.prototype.toBlob=function(fn,...args){
            const w=this.width;
            if(![20,32,40].includes(w))return encode.call(this,fn,...args);
            queuedPhoto.push(()=>encode.call(this,blob=>{fn(blob);donePhoto.push(w)},...args))
          }
        }""")
        await pg.evaluate("sfcT.v036.edit('otherPhoto')")
        await choose_photo(20)
        await pg.wait_for_function("()=>queuedPhoto.length===1")
        await choose_photo(32)
        await pg.wait_for_function("()=>queuedPhoto.length===2")
        await pg.evaluate('queuedPhoto[1]()')
        await pg.wait_for_function("()=>document.querySelector('#lfThumb').naturalWidth===32")
        await pg.evaluate('queuedPhoto[0]()')
        await pg.wait_for_function('()=>donePhoto.includes(20)')
        await pg.evaluate("()=>document.querySelector('#lfThumb').decode()")
        check('photo_latest_selection_wins_preview',await pg.evaluate("document.querySelector('#lfThumb').naturalWidth===32"))
        await pg.tap('#lfSave')
        await pg.wait_for_function("()=>!!sfcT.catches.find(e=>e.id==='otherPhoto').photo")
        check('photo_latest_selection_wins_storage',await attached((await stored_case('otherPhoto'))['photo'])==32)
        await pg.evaluate("sfcT.v036.edit('otherPhoto')")
        await choose_photo(40)
        await pg.wait_for_function('()=>queuedPhoto.length===3')
        await pg.tap('#lfSave')
        check('no_silent_save_while_preparing',await pg.is_visible('#logForm') and await pg.is_enabled('#lfSave'))
        if await pg.is_visible('#logForm') and await pg.is_enabled('#lfSave'): await pg.tap('#lfClose')
        await pg.wait_for_selector('#logForm[hidden]',state='attached')
        await pg.evaluate("sfcT.v036.edit('interrupted')")
        await pg.wait_for_function("()=>document.querySelector('#lfThumb').naturalWidth===24")
        await pg.evaluate("queuedPhoto[2]()")
        await pg.wait_for_function("()=>donePhoto.includes(40)")
        await pg.evaluate("()=>document.querySelector('#lfThumb').decode()")
        check('cancelled_photo_stays_out_of_next_form',await pg.evaluate("document.querySelector('#lfThumb').naturalWidth===24"))
        await pg.tap('#lfClose')
        check('restored_data_does_not_break_editor',not errs,errs)
        await ctx.close()

        # Keep the readings already saved with an older catch. Only new drafts capture conditions.
        ctx, pg, errs = await page(vp=(1024, 770), extra=fake)
        pg.set_default_timeout(7000)
        history = {'live':True, 'sst':{'f':67.4}, 'chl':{'mg':0.31}, 'cur':{'kn':1.1,'word':'Uphill','dir':315},
                   'wind':{'kn':9,'at':'Test'}, 'waves':{'ft':3,'at':'Test'}, 'buoy':{'f':67.8,'at':'Test'}}
        backup = {'app':'socal-fish-charts', 'marks':[{'lat':33.5,'lon':-119.25,'name':'Synthetic','src':'typed'},
                   {'lat':33.4,'lon':-119.5,'src':'unknown'}], 'log':[{'id':'old','lat':33.5,'lon':-119.25,
                   't':'2026-10-01T17:00:00.000Z','species':'Calico bass','cond':history,'seen':{'f':67.5}}]}
        await pg.evaluate('file => sfcT.imp.restore(file)',json.dumps(backup))
        restored=await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks')).slice(-2)")
        check('location_restore_source',restored[0].get('src')=='typed')
        check('location_restore_ignores_unknown_source','src' not in restored[1])
        for how in ['time','Coords','Pin','GPS']:
            # Re-edit the same entry. Later edits must not nest or overwrite the original snapshot.
            await pg.evaluate("sfcT.v036.edit('old')")
            if how=='time':
                await pg.fill('#lfTime','2026-10-01T10:10')
                await pg.locator('#lfTime').dispatch_event('change')
            elif how=='GPS':
                await pg.tap('#lfGPS')
                await pg.evaluate('fixes.pop()(true)')
            else:
                await pg.tap('#lf'+how)
                if how=='Coords': await pg.fill('#posInput','33.45, -119.15')
                else: await pg.locator('#posMap').tap(position={'x':90,'y':112})
                await pg.tap('#posUse')
            await pg.tap('#lfSave')
            await pg.wait_for_selector('#logForm[hidden]',state='attached',timeout=12000)
            await pg.wait_for_timeout(250)
            saved=await pg.evaluate(read)
            check('edit_preserves_history_'+how, all(saved['cond'].get('beforeEdit',{}).get(k)==v for k,v in history.items())
                  and saved['seen']['f']==67.5)
            check('edit_labels_history_'+how, 'sst' not in saved['cond'] and
                  'Original readings' in await pg.inner_text('#lfCond') and '67.4°F' in await pg.inner_text('#lfCond'))
        # A restored edited entry keeps the original snapshot intact through another edit.
        clone={**saved,'id':'archive-copy'}
        await pg.evaluate('data => sfcT.imp.restore(data)',json.dumps({'app':'socal-fish-charts','log':[clone]}))
        copy=await pg.evaluate("sfcT.catches.find(x=>x.id==='archive-copy')")
        check('restored_snapshot_keeps_nested_values',copy['cond']==saved['cond'])
        await pg.evaluate("sfcT.v036.edit('archive-copy')")
        check('restored_snapshot_visible', '67.4°F' in await pg.inner_text('#lfCond'))
        await pg.tap('#lfClose')
        # Two desktop opens in the same JS task guarantee the first save is still awaiting conditions.
        await pg.evaluate("sfcT.num.tap(33.51,-119.22); 0")
        await pg.wait_for_selector('#logIt',state='attached')
        await pg.evaluate("document.getElementById('btnCatch').click(); fixes.pop()(true)")
        await pg.wait_for_function("()=>document.getElementById('lfPos').textContent.includes('your GPS position')")
        await pg.evaluate("""() => {
          const click = id => document.getElementById(id).click();
          document.getElementById('lfBait').value='Pending save';
          click('lfSave');
          click('logIt');
          sfcT.v036.edit('old');
        }""")
        saved=await poll(pg,"sfcT.catches.filter(x=>x.bait==='Pending save').length")
        check('new_catch_survives_competing_desktop_opens',saved==1)
        check('no_errors_while_saving',not errs,errs)
        await ctx.close()

        # ---- 1. the readout's buttons, with a group relay set (the button that showed "${TELL}")
        ctx, pg, errs = await page(extra=seed(crewApi='https://relay.example.test'))
        await pg.evaluate("sfcT.num.tap(32.70, -117.40); 0"); await pg.wait_for_timeout(400)
        rb = await pg.evaluate("[...document.querySelectorAll('#readout button')].map(b => b.innerText.trim() + ' ' + (b.getAttribute('aria-label') || ''))")
        check("1_readout_buttons_never_show_a_template_placeholder", rb and not any('${' in x for x in rb), rb)
        check("1_the_group_button_says_its_name", any(re.search(r'Tell (my group|friends or groups)', x) for x in rb), rb)

        # ---- 15b. Log catch from the tapped spot
        await pg.evaluate("document.querySelector('#logIt').click()"); await pg.wait_for_timeout(500)
        pos = await pg.evaluate("(document.querySelector('#lfPos') || {}).innerText || ''")
        check("15b_log_catch_from_a_tapped_spot_says_the_spot_you_tapped", 'the spot you tapped' in pos and 'center of the map' not in pos, pos)
        await pg.evaluate("document.querySelector('#logForm').hidden = true; 0")

        # ---- 13a. no current data at all (currents.json missing): the bay still says the tide sets the flow, the ocean has nothing to say
        ctx2, pg2, errs2 = await page()
        await pg2.evaluate("sfcT.lr.noCur(); 0")
        await pg2.evaluate("sfcT.num.tap(32.783, -117.222); 0"); await pg2.wait_for_timeout(400)
        nb = await pg2.evaluate("(document.querySelector('#rdCur') || {}).innerText || ''")
        check("13_with_no_current_data_a_tapped_bay_still_says_the_tide_sets_the_flow", 'Bay: tide sets the flow' in nb, nb)
        await ctx2.close()

        # ---- 13. bays: the tapped water and the spot list
        await pg.evaluate("sfcT.num.tap(32.783, -117.222); 0"); await pg.wait_for_timeout(400)   # Fiesta Bay, inside Mission Bay
        cur = await pg.evaluate("(document.querySelector('#rdCur') || {}).innerText || ''")
        check("13_tapped_water_inside_mission_bay_says_the_tide_sets_the_flow", 'Bay: tide sets the flow' in cur and not re.search(r'uphill|downhill|\d kn', cur, re.I), cur)
        await pg.evaluate("sfcT.num.tap(32.85, -117.30); 0"); await pg.wait_for_timeout(400)   # La Jolla, open ocean
        cur2 = await pg.evaluate("(document.querySelector('#rdCur') || {}).innerText || ''")
        check("13_tapped_ocean_water_keeps_the_radar_current", cur2 and 'Bay:' not in cur2 and re.search(r'kn|no radar', cur2), cur2)
        sl = await pg.evaluate("[...document.querySelectorAll('#spotList li')].map(li => li.innerText.replace(/\\s+/g, ' ').trim())")
        fiesta = next((x for x in sl if 'Fiesta Bay' in x), ''); south = next((x for x in sl if 'South Bay flats' in x), ''); ljc = next((x for x in sl if 'La Jolla Canyon' in x), '')
        check("13_spot_list_bay_spots_say_the_tide_sets_the_flow", 'Bay: tide sets the flow' in fiesta and 'Bay: tide sets the flow' in south and 'current ' not in fiesta and 'current ' not in south, [fiesta, south])
        check("13_spot_list_ocean_spot_keeps_its_current", 'current ' in ljc and 'Bay:' not in ljc, ljc)

        # ---- 2. bait times
        hook = await pg.evaluate("""(() => { const L = sfcT.lr; if (!L) return null; const w = iso => L.baitWhen({ asofIso: iso }), a = iso => L.baitAsof({ asofIso: iso });
          return { today: w('2026-12-11T08:16:00-08:00'), yest: w('2026-12-10T19:30:00-08:00'), yestEarly: w('2026-12-10T06:05:00-08:00'), week: w('2026-12-06T07:05:00-08:00'), old: w('2026-12-02T09:00:00-08:00'),
            cardYest: a('2026-12-10T19:30:00-08:00'), cardWeek: a('2026-12-06T07:05:00-08:00'), cardToday: a('2026-12-11T08:16:00-08:00') }; })()""")
        check("2_bait_time_today_is_the_clock_alone", hook and hook['today'] == '8:16 AM', hook)
        check("2_bait_time_from_yesterday_says_yesterday", hook and hook['yest'] == 'yesterday 7:30 PM' and hook['yestEarly'].startswith('yesterday 6:05 AM'), hook)
        check("2_bait_time_within_a_week_says_the_weekday", hook and hook['week'].startswith('Sun 7:05 AM'), hook)
        check("2_bait_time_past_a_week_says_the_date", hook and hook['old'].startswith('Dec 2') and ':' not in hook['old'].split('(')[0], hook)
        check("2_bait_card_says_the_day_the_same_way", hook and hook['cardYest'] == 'As of yesterday 7:30 PM' and hook['cardWeek'] == 'As of Sun 7:05 AM' and hook['cardToday'] == 'As of 8:16 AM', hook)
        here = await poll(pg, "(document.querySelector('#baitList .here') || {}).innerText || ''")
        check("2_plans_bait_list_shows_mission_bays_report_from_yesterday_with_its_day", 'as of yesterday 7:30 PM' in (here or ''), here)

        # ---- 15a. the zone forecast's issue time (served 3:30 PM, 3 h 15 min after the clock)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()")   # Today loads the zone forecast
        mf = await poll(pg, "(t => /issued/.test(t) ? t : '')((document.querySelector('#mfText') || {}).innerText || '')", 15000)
        check("15a_a_future_issue_time_from_the_ampm_slip_is_shown_12_hours_earlier", 'issued Fri, Dec 11, 3:30 AM' in (mf or ''), mf)
        iss = await pg.evaluate("sfcT.lr && sfcT.lr.issued ? [sfcT.lr.issued('2026-12-11T08:00:00-08:00'), sfcT.lr.issued('2026-12-11T15:30:00-08:00'), sfcT.lr.issued('2026-12-12T09:00:00-08:00'), sfcT.lr.issued('2026-12-11T12:40:00-08:00')] : null")
        want = [datetime.datetime(2026, 12, 11, 16, 0, tzinfo=UTC), datetime.datetime(2026, 12, 11, 11, 30, tzinfo=UTC), datetime.datetime(2026, 12, 12, 17, 0, tzinfo=UTC), datetime.datetime(2026, 12, 11, 20, 40, tzinfo=UTC)]
        check("15a_past_times_and_far_future_times_are_shown_as_given_a_slip_is_moved", iss and [x == int(w.timestamp() * 1000) for x, w in zip(iss, want)] == [True] * 4, [iss, [int(w.timestamp() * 1000) for w in want]])
        am = await pg.evaluate("sfcT.lr.issued('2026-12-12T00:10:00-08:00')")
        check("15a_a_future_time_labeled_am_is_not_the_pm_slip_so_it_is_shown_as_given", am == int(datetime.datetime(2026, 12, 12, 8, 10, tzinfo=UTC).timestamp() * 1000), am)
        # a cached forecast keeps its issue time: the correction follows the fetch time, not the clock (review: 03:30 became 15:30 one second later)
        fetched = int(datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC).timestamp() * 1000)   # 12:15 PST, when it was fetched
        two = []
        for hh, mm, ss in ((22, 29, 59), (22, 30, 0), (22, 30, 1), (23, 45, 0)):   # 14:29:59, 14:30:00, 14:30:01 PST, and later
            await pg.clock.set_system_time(datetime.datetime(2026, 12, 11, hh, mm, ss, tzinfo=UTC))
            two.append(await pg.evaluate("f => sfcT.lr.issued('2026-12-11T15:30:00-08:00', f)", fetched))
        shown = int(datetime.datetime(2026, 12, 11, 11, 30, tzinfo=UTC).timestamp() * 1000)
        check("15a_a_cached_issue_time_is_the_same_across_the_one_hour_boundary", two == [shown] * 4, two)
        grid = await pg.evaluate("sfcT.lr.issued('2026-12-11T15:30:00-08:00', null)")
        check("15a_a_time_with_no_fetch_time_such_as_the_grid_update_is_shown_as_given", grid == int(datetime.datetime(2026, 12, 11, 23, 30, tzinfo=UTC).timestamp() * 1000), grid)
        # offshore currents on bay catches (review): a catch inside a bay stores no current; open water keeps its reading
        fill = 'i8:' + __import__('base64').b64encode(bytes([20]) * 2500).decode()
        fillv = 'i8:' + __import__('base64').b64encode(bytes([10]) * 2500).decode()
        grid = {"name": "2 km", "lon0": -117.5, "lat0": 32.5, "dlon": .01, "dlat": .01, "nx": 50, "ny": 50, "nu": fill, "nv": fillv, "du": fill, "dv": fillv, "nowEnd": "2026-12-11T19:00Z", "nowHours": 1}
        cb = await pg.evaluate("g => { sfcT.lr.setCur({ grids: [g] }); return Promise.all([sfcT.lr.capture(L.latLng(32.783, -117.222), Date.now()), sfcT.lr.capture(L.latLng(32.70, -117.40), Date.now())]).then(r => r.map(c => c.cur || null)); }", grid)
        check("15c_a_catch_inside_a_bay_saves_no_offshore_current", cb and cb[0] is None, cb)
        check("15c_a_catch_in_open_water_keeps_its_current", cb and cb[1] is not None, cb)
        check("no_page_errors_1", not errs, errs[:3]); await ctx.close()

        # ---- 2 (the card itself): Mission Bay's barge tapped on the map
        ctx, pg, errs = await page()
        bg = next(x for x in json.loads(bait_body())['barges'] if x['id'] == 'mb')
        await pg.evaluate(f"sfcT.map.setView([{bg['lat']}, {bg['lon']}], 11, {{ animate: false }}); 0"); await pg.wait_for_timeout(600)
        await pg.locator(f'.baiticon[title="{bg["name"]}"]').tap(); await pg.wait_for_timeout(400)
        when = await pg.evaluate("(document.querySelector('#baitCard .bcwhen') || {}).innerText || ''")
        check("2_bait_card_for_yesterdays_report_says_yesterday", when.startswith('As of yesterday 7:30 PM') and '17 hours old' in when, when)
        check("no_page_errors_2", not errs, errs[:3]); await ctx.close()

        # ---- 9. 320x640, Map, Temps, with the pinned data's outage notes
        ctx, pg, errs = await page(vp=(320, 640))
        await pg.click('#modes button[data-mode="temps"]'); await pg.wait_for_timeout(1200)
        s = await pg.evaluate(ROWS); await pg.screenshot(path=f"{OUT}/lr-temps-320.png")
        check("9_the_outage_notice_shows", s['note']['warn'], s['note'])
        check("9_the_notice_is_one_line_until_tapped", s['note']['h'] <= s['note']['lh'] * 1.6 + 12 and not s['note']['open'], s['note'])
        check("9_the_map_keeps_at_least_half_the_screen", s['barTop'] - s['topBottom'] >= s['vh'] * .5, {k: s[k] for k in ('barTop', 'topBottom', 'vh', 'barH')})
        ov = s['ov']
        check("9_temperature_and_water_color_labels_do_not_overlap", len(ov) == 2 and ov[0]['r'] <= ov[1]['l'] + .5, ov)
        check("9_labels_fit_inside_their_buttons", all(x['sw'] <= x['cw'] for x in ov + s['src']), ov + s['src'])
        check("9_the_buttons_stay_inside_the_bar", all(x['r'] <= s['vw'] for x in ov + s['src']), ov)
        await pg.click('#tbNote'); await pg.wait_for_timeout(400); s2 = await pg.evaluate(ROWS)
        check("9_tapping_the_notice_opens_it_in_full", s2['note']['open'] and s2['note']['h'] > s['note']['h'] + 10 and s2['note']['exp'] == 'true', s2['note'])
        await pg.screenshot(path=f"{OUT}/lr-temps-320-open.png")
        await pg.evaluate("document.querySelector('#tbNote').click()"); await pg.wait_for_timeout(900); s3 = await pg.evaluate(ROWS)
        check("9_tapping_the_open_notice_goes_to_todays_heads_up", s3['tab'] == 'today' and (s3['sheet'] != 'closed' or s3['page']), {k: s3[k] for k in ('tab', 'sheet', 'page')})   # (the Plan page, or the sheet where Plan has no page)
        check("no_page_errors_9", not errs, errs[:3]); await ctx.close()

        # ---- 12. offline, Chart
        ctx, pg, errs = await page()
        await ctx.set_offline(True); await pg.wait_for_timeout(300)
        await pg.click('#modes button[data-mode="chart"]')
        msg = await poll(pg, "(t => /chart isn.t saved/i.test(t) ? t : '')([...document.querySelectorAll('#toast, #chartOff')].filter(e => !e.hidden).map(e => e.innerText).join(' '))", 10000)
        check("12_offline_chart_says_it_isnt_saved_on_this_phone", bool(msg) and 'saved on this phone' in msg, msg)
        await pg.screenshot(path=f"{OUT}/lr-offline-chart.png")
        check("no_page_errors_12", not errs, errs[:3]); await ctx.close()
        ctx, pg, errs = await page(extra=seed(boat={"at": 1, "port": "x", "nm": 5, "z": 12, "near": 1, "n": 10, "failed": 0}))
        await ctx.set_offline(True); await pg.wait_for_timeout(300)
        await pg.click('#modes button[data-mode="chart"]')
        msg = await poll(pg, "(t => /chart isn.t saved/i.test(t) ? t : '')([...document.querySelectorAll('#toast, #chartOff')].filter(e => !e.hidden).map(e => e.innerText).join(' '))", 10000)
        check("12_offline_with_a_saved_area_says_bottom_is_saved_only_inside_it", bool(msg) and 'only inside' in msg and 'Bottom is:' not in msg, msg)
        await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else ''))
    sys.exit(1 if fails else 0)

asyncio.run(main())
