"""Two-tab catch conflicts: edits, deletes, Undo and photo changes made in one tab while another has the same catch open.
Point this at the local fixture server. Invented data, clean browser."""
import asyncio, json, os, struct, sys, tempfile, zlib
from urllib.parse import urlsplit
from playwright.async_api import async_playwright

base = sys.argv[1]
assert urlsplit(base).hostname in ('127.0.0.1', 'localhost')
failures, passed = [], []
def check(name, ok, info=None):
    (passed if ok else failures).append(name)
    print('PASS' if ok else 'FAIL', name, '' if ok or info is None else json.dumps(info, default=str)[:700], flush=True)

def png(path):
    w = h = 8
    raw = b''.join(b'\x00' + b'\x20\x80\xc0' * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))

def catch(id, species, lat, lon, notes='orig', photo=None, cond=None):
    return {'id': id, 'v': 1, 't': '2026-12-10T18:00:00.000Z', 'lat': lat, 'lon': lon, 'src': 'map', 'species': species, 'count': 1, 'kept': 'kept',
            'size': None, 'bait': '', 'method': '', 'notes': notes, 'photo': photo, 'cond': cond if cond is not None else {'sst': {'f': 64.2}, 'live': False}}
LOG = [catch('c1', 'Yellowtail', 32.85, -117.35), catch('c2', 'Calico bass', 32.86, -117.36), catch('c2b', 'Sand bass', 32.87, -117.37),
       catch('c3', 'Bonito', 32.88, -117.38, photo='pA'), catch('c5', 'Sculpin', 32.84, -117.34, cond={'sst': {'f': 63.5}, 'live': False}),
       catch('c6', 'Sheephead', 32.83, -117.33),
       {'species': 'Halibut', 'id': 'c4', 'lon': -117.4, 'lat': 32.8, 't': '2026-12-09T18:00:00.000Z', 'count': 2, 'kept': 'released', 'notes': 'legacy'}]
SEED = """async es => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1);
  r.onupgradeneeded = () => { const d = r.result; d.createObjectStore('log', { keyPath: 'id' }); d.createObjectStore('photos'); };
  r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  await new Promise((res, rej) => { const tx = db.transaction(['log', 'photos'], 'readwrite'); for (const e of es) tx.objectStore('log').put(e);
    tx.objectStore('photos').put(new Blob(['x'], { type: 'image/jpeg' }), 'pA'); tx.oncomplete = res; tx.onerror = () => rej(tx.error); });
  db.close(); return true; }"""
READ = """async () => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const out = await new Promise((res, rej) => { const tx = db.transaction(['log', 'photos'], 'readonly'), q = tx.objectStore('log').getAll(), k = tx.objectStore('photos').getAllKeys();
    tx.oncomplete = () => res({ log: q.result, photos: k.result }); tx.onerror = () => rej(tx.error); }); db.close(); return out; }"""

async def until(page, expression, n=150):
    for _ in range(n):
        if await page.evaluate(expression): return True
        await page.wait_for_timeout(40)
    return False
async def click(page, selector): await page.locator(selector).evaluate('el=>el.click()')
async def db(page):
    d = await page.evaluate(READ)
    return {e['id']: e for e in d['log']}, d['photos']
async def toast(page): return await page.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent")
async def edit(page, id):
    await page.evaluate("id => sfcT.v036.edit(id)", id)
    await page.wait_for_selector('#logForm:not([hidden])', state='attached')
async def coords(page, text):
    await click(page, '#lfCoords')
    await page.fill('#posInput', text)
    await click(page, '#posUse')
async def save_ok(page):
    await click(page, '#lfSave')
    await page.wait_for_selector('#logForm[hidden]', state='attached')
async def save_refused(page, word='another window'):
    await click(page, '#lfSave')
    ok = await until(page, f"!document.querySelector('#lfSave').disabled && !document.querySelector('#toast').hidden && document.querySelector('#toast').textContent.includes({json.dumps(word)})")
    return ok and await page.evaluate("!document.querySelector('#logForm').hidden && !document.querySelector('#logForm .lf-body').inert")
async def notes(page, text): await page.fill('#lfNotes', text)
async def close(page):
    await click(page, '#lfClose'); await page.wait_for_selector('#logForm[hidden]', state='attached')
async def fresh(page):
    await page.goto(base + 'index.html#map', wait_until='domcontentloaded'); await page.reload(wait_until='domcontentloaded')
    await page.wait_for_selector("body[data-ready='1']", timeout=30000)
    await until(page, "sfcT.catches.length > 0")

async def run(browser, tmp):
    ctx = await browser.new_context(viewport={'width': 375, 'height': 750}, is_mobile=True, has_touch=True, service_workers='block')
    errors = []
    pic = os.path.join(tmp, 'tiny.png'); png(pic)
    try:
        await ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        s = await ctx.new_page(); await s.goto(base + 'data/app.json'); await s.evaluate(SEED, LOG); await s.close()
        await ctx.add_init_script("""localStorage.setItem('sfc.test','1');
          localStorage.setItem('sfc.state','{"port":2}');localStorage.setItem('sfc.ver','"0.36.29"');localStorage.setItem('sfc.tipsSeen','1');
          localStorage.setItem('sfc.portSet','1');
          Object.defineProperty(navigator,'geolocation',{value:{getCurrentPosition:(ok,err)=>err({code:1}),watchPosition:()=>0,clearWatch:()=>{}}});
          Object.defineProperty(navigator,'permissions',{value:{query:async()=>({state:'denied'})}})""")
        a, b = await ctx.new_page(), await ctx.new_page()
        for p in (a, b):
            p.set_default_timeout(8000)
            p.on('pageerror', lambda e: errors.append(str(e)))
            await p.goto(base + 'index.html#map', wait_until='domcontentloaded')
            await p.wait_for_selector("body[data-ready='1']", timeout=30000)
            await until(p, "sfcT.catches.length === 7")
        check('seeded log loads in both tabs', await a.evaluate("sfcT.catches.length") == 7 and await b.evaluate("sfcT.catches.length") == 7)

        # ---- P1 a: A corrects coordinates, B edits only notes
        await edit(a, 'c1'); await edit(b, 'c1')
        await coords(a, '32.9, -117.4'); await save_ok(a)
        log, _ = await db(a)
        check('A: corrected position stored', log['c1']['lat'] == 32.9 and log['c1']['lon'] == -117.4, log['c1'])
        await notes(b, 'B notes only')
        refused = await save_refused(b)
        log, _ = await db(a)
        check('P1a: B notes-only save refused, position stays corrected', refused and log['c1']['lat'] == 32.9 and log['c1']['lon'] == -117.4 and log['c1']['notes'] == 'orig',
              {'refused': refused, 'rec': log['c1'], 'toast': await toast(b)})
        check('P1a: B keeps its draft', await b.input_value('#lfNotes') == 'B notes only')
        seen = await b.evaluate("(() => { const e = sfcT.catches.find(x => x.id === 'c1'); return e && [e.lat, e.lon]; })()")
        check('P1a: B log refreshed to the corrected record', seen == [32.9, -117.4], seen)
        print('   toast B:', await toast(b))
        refused = await save_refused(b)
        log, _ = await db(a)
        check('P1a: pressing Save again is still refused', refused and log['c1']['lat'] == 32.9 and log['c1']['notes'] == 'orig', log['c1'])
        await close(b); await edit(b, 'c1')
        pos = await b.inner_text('#lfPos')
        await notes(b, 'B notes only'); await save_ok(b)
        log, _ = await db(a)
        check('P1a: after reopening, B notes save on the corrected position', log['c1']['lat'] == 32.9 and log['c1']['lon'] == -117.4 and log['c1']['notes'] == 'B notes only', [log['c1'], pos])

        # ---- P1 b: A corrects coordinates, B deletes
        await a.evaluate("sfcT.loadCatches()"); await edit(a, 'c2'); await edit(b, 'c2')
        await coords(a, '32.95, -117.45'); await save_ok(a)
        await click(b, '#lfDelete'); await click(b, '#lfDelete')
        ok = await until(b, "!document.querySelector('#lfSave').disabled && document.querySelector('#toast').textContent.includes('another window')")
        log, _ = await db(a)
        check('P1b: stale delete refused, corrected catch remains', ok and 'c2' in log and log['c2']['lat'] == 32.95, {'ok': ok, 'rec': log.get('c2'), 'toast': await toast(b)})
        check('P1b: form stays open, Delete disarmed', await b.evaluate("!document.querySelector('#logForm').hidden && document.querySelector('#lfDelete').textContent === 'Delete' && document.querySelector('#lfDelete').dataset.armed === ''"))
        await b.wait_for_timeout(3200)   # the arming timer must not re-arm anything
        check('P1b: Delete still disarmed after the timer', await b.evaluate("document.querySelector('#lfDelete').dataset.armed === ''"))
        await close(b)

        # ---- reverse: A deletes, B saves a stale edit: must not revive
        await a.evaluate("sfcT.loadCatches()"); await edit(a, 'c2b'); await edit(b, 'c2b')
        await click(a, '#lfDelete'); await click(a, '#lfDelete'); await a.wait_for_selector('#logForm[hidden]', state='attached')
        await notes(b, 'ghost'); refused = await save_refused(b)
        log, _ = await db(a)
        check('stale save does not revive a deleted catch', refused and 'c2b' not in log, {'refused': refused, 'toast': await toast(b)})
        check('B list no longer shows the deleted catch', await b.evaluate("!sfcT.catches.some(e => e.id === 'c2b')"))
        await close(b)

        # ---- stale Undo
        async def log_new(page):
            before = set((await db(page))[0])
            await click(page, '#btnCatch'); await page.wait_for_selector('#logForm:not([hidden])', state='attached')
            await page.wait_for_timeout(300); await click(page, '#lfSave')
            await page.wait_for_selector('#toast .undo', state='attached')
            return (set((await db(page))[0]) - before).pop()
        n1 = await log_new(a)
        await b.evaluate("sfcT.loadCatches()"); await edit(b, n1); await coords(b, '33.1, -117.6'); await save_ok(b)
        await click(a, '#toast .undo')
        ok = await until(a, "document.querySelector('#toast').textContent.includes('undo')")
        log, _ = await db(a)
        check('stale Undo refused after the other tab corrected the catch', ok and n1 in log and log[n1]['lat'] == 33.1, {'toast': await toast(a), 'rec': log.get(n1)})
        print('   toast A:', await toast(a))
        await a.wait_for_timeout(1100)
        n2 = await log_new(a)
        await b.evaluate("sfcT.loadCatches()"); await edit(b, n2); await click(b, '#lfDelete'); await click(b, '#lfDelete'); await b.wait_for_selector('#logForm[hidden]', state='attached')
        await click(a, '#toast .undo')
        ok = await until(a, "document.querySelector('#toast').textContent.includes('undo')")
        log, _ = await db(a)
        check('stale Undo after the other tab deleted: stays deleted, says so', ok and n2 not in log and n1 in log, {'toast': await toast(a)})
        check('A list refreshed after the stale Undo', await a.evaluate("id => !sfcT.catches.some(e => e.id === id)", n2))
        # undo twice in one tab (button clicked twice quickly)
        await a.wait_for_timeout(1100)
        n3 = await log_new(a)
        await a.evaluate("(() => { const u = document.querySelector('#toast .undo'); u.click(); u.click(); })()")
        await a.wait_for_timeout(800)
        log, _ = await db(a)
        check('double Undo removes once without an error', n3 not in log, await toast(a))
        print('   toast A after double undo:', await toast(a))

        # ---- photo retention
        await a.evaluate("sfcT.loadCatches()"); await b.evaluate("sfcT.loadCatches()")
        await edit(a, 'c3'); await edit(b, 'c3')
        await coords(a, '33.0, -117.5'); await save_ok(a)
        log, ph = await db(a)
        check('photo kept when the position is corrected', log['c3']['photo'] == 'pA' and ph == ['pA'], [log['c3'], ph])
        await notes(b, 'photo draft'); refused = await save_refused(b)
        await b.set_input_files('#lfPhoto', pic)
        got = await until(b, "!document.querySelector('#lfThumb').hidden && document.querySelector('#lfThumb').src.startsWith('blob:')")
        await b.wait_for_timeout(300)
        refused2 = await save_refused(b)
        log, ph = await db(a)
        check('stale save with a new photo refused, no stray photo stored', refused and got and refused2 and ph == ['pA'] and log['c3']['photo'] == 'pA', {'r': refused, 'got': got, 'r2': refused2, 'ph': ph})
        check('B keeps the photo draft and notes', await b.evaluate("!document.querySelector('#lfThumb').hidden") and await b.input_value('#lfNotes') == 'photo draft')
        await close(b); await edit(b, 'c3'); await b.set_input_files('#lfPhoto', pic)
        await until(b, "!document.querySelector('#lfThumb').hidden && document.querySelector('#lfThumb').src.startsWith('blob:')"); await b.wait_for_timeout(300)
        await save_ok(b)
        log, ph = await db(a)
        check('fresh photo replacement: one photo, old one removed', len(ph) == 1 and ph[0] == log['c3']['photo'] and ph[0] != 'pA' and log['c3']['lat'] == 33.0, [log['c3'], ph])
        await edit(a, 'c3')   # A's list is stale (still photo pA)
        await click(a, '#lfDelete'); await click(a, '#lfDelete')
        ok = await until(a, "!document.querySelector('#lfSave').disabled && document.querySelector('#toast').textContent.includes('another window')")
        log2, ph2 = await db(a)
        check('stale delete after a photo replacement refused, photo kept', ok and 'c3' in log2 and ph2 == ph, [ph2, await toast(a)])
        await close(a)

        # ---- tide enrichment: a real background fill (DB.fill) while B edits
        await a.evaluate("sfcT.loadCatches()"); await b.evaluate("sfcT.loadCatches()")
        await edit(b, 'c5')
        tide = {'station': 'La Jolla', 'id': '9410230', 'ft': 3.1, 'rising': True, 'since': 'low', 'sinceMin': 60, 'next': {'type': 'high', 't': 1796932800000, 'ft': 5}, 'swing': 4.2}
        filled = await a.evaluate("async tide => { const e = (await sfcT.DB.all()).find(x => x.id === 'c5'); return sfcT.DB.fill(e, { tide }); }", tide)
        await notes(b, 'tide kept?'); await save_ok(b)
        log, _ = await db(a)
        c = log['c5'].get('cond') or {}
        check('cond-only change is not a conflict; newer tide kept at unchanged time/position', filled and log['c5']['notes'] == 'tide kept?' and (c.get('tide') or {}).get('ft') == 3.1 and (c.get('sst') or {}).get('f') == 63.5 and (c.get('filled') or {}).get('tide') is True, c)
        # a stale tab that moves the catch after a fill: new readings, original kept
        await edit(a, 'c5')    # A's in-memory list predates B's save: stale notes -> refused
        await coords(a, '33.2, -117.7'); refused = await save_refused(a)
        check('stale tab moving the catch after another tab edited notes: refused', refused, await toast(a))
        await close(a); await edit(a, 'c5'); await coords(a, '33.2, -117.7'); await save_ok(a)
        log, _ = await db(a); c = log['c5'].get('cond') or {}
        check('moved catch keeps the original readings under beforeEdit, notes kept', log['c5']['notes'] == 'tide kept?' and ((c.get('beforeEdit') or {}).get('sst') or {}).get('f') == 63.5 and log['c5']['lat'] == 33.2, c)

        # ---- failed refresh in B
        await b.evaluate("sfcT.loadCatches()"); await a.evaluate("sfcT.loadCatches()")
        await edit(a, 'c6'); await edit(b, 'c6')
        await coords(a, '33.3, -117.8'); await save_ok(a)
        await b.evaluate("""() => { const g = IDBObjectStore.prototype.getAll;
          IDBObjectStore.prototype.getAll = function () { if (this.transaction.mode === 'readonly') throw new DOMException('blocked', 'InvalidStateError'); return g.apply(this, arguments); };
          window.fixRead = () => { IDBObjectStore.prototype.getAll = g; }; }""")
        await notes(b, 'draft through a failed refresh')
        refused = await save_refused(b, 'Reload the log book')
        log, _ = await db(a)
        st = await b.evaluate("({ n: sfcT.catches.length, failed: sfcT.home ? null : null })")
        check('failed refresh: save refused, record untouched, draft and form kept', refused and log['c6']['lat'] == 33.3 and log['c6']['notes'] == 'orig' and await b.input_value('#lfNotes') == 'draft through a failed refresh',
              {'refused': refused, 'toast': await toast(b), 'rec': log['c6']})
        print('   toast B (failed refresh):', await toast(b), '| catches in memory:', st['n'])
        await click(b, '#lfDelete'); await click(b, '#lfDelete')
        ok = await until(b, "!document.querySelector('#lfSave').disabled && document.querySelector('#toast').textContent.includes('Reload the log book')")
        log, _ = await db(a)
        check('failed refresh: stale delete refused too', ok and 'c6' in log, await toast(b))
        await b.evaluate("fixRead()")
        refused = await save_refused(b)
        check('after reads recover: still refused, log refreshed', refused and await b.evaluate("sfcT.catches.some(e => e.id === 'c6' && e.lat === 33.3)"), await toast(b))
        await close(b)

        # ---- legacy-shaped record (other key order, missing fields)
        await a.evaluate("sfcT.loadCatches()"); await b.evaluate("sfcT.loadCatches()")
        await edit(a, 'c4'); await edit(b, 'c4')
        await save_ok(a)    # no change at all
        log, _ = await db(a)
        check('legacy record: one tab can save it (no false conflict)', list(log['c4'].keys())[:3] == ['id', 'v', 't'] and log['c4']['notes'] == 'legacy' and log['c4']['count'] == 2 and log['c4']['kept'] == 'released', log['c4'])
        await notes(b, 'after no-op'); refused = await save_refused(b)
        check('KNOWN LIMIT: a no-change save elsewhere refuses this tab (same values, new field order)', refused, await toast(b))
        await close(b); await edit(b, 'c4'); await notes(b, 'after no-op'); await save_ok(b)
        log, _ = await db(a)
        check('legacy record: reopening clears the false conflict', log['c4']['notes'] == 'after no-op')

        # ---- restore of an existing log: duplicates skipped, new one editable; restore during an open edit
        await a.evaluate("sfcT.loadCatches()")
        await edit(a, 'c1')
        backup = {'app': 'socal-fish-charts', 'log': [dict(catch('c1', 'Yellowtail', 30.0, -116.0, notes='from backup')), catch('r1', 'Lingcod', 32.7, -117.3, notes='restored')]}
        await b.evaluate("s => sfcT.imp.restore(s)", json.dumps(backup))
        log, _ = await db(a)
        check('restore keeps the edited record, adds the new one', log['c1']['lat'] == 32.9 and log['c1']['notes'] == 'B notes only' and log.get('r1', {}).get('notes') == 'restored', [log['c1'], log.get('r1')])
        await notes(a, 'A after restore'); await save_ok(a)
        log, _ = await db(a)
        check('an edit open during a restore of the same id still saves (record unchanged)', log['c1']['notes'] == 'A after restore' and log['c1']['lat'] == 32.9)
        await edit(b, 'r1'); await notes(b, 'restored, edited'); await save_ok(b)
        log, _ = await db(a)
        check('a restored catch can be edited', log['r1']['notes'] == 'restored, edited')

        # ---- "older tab": the previous version writes with a plain put (no check). The new tab must notice.
        await a.evaluate("sfcT.loadCatches()"); await b.evaluate("sfcT.loadCatches()")
        await edit(b, 'r1')
        await a.evaluate("async () => { const e = (await sfcT.DB.all()).find(x => x.id === 'r1'); e.bait = 'old tab bait'; await sfcT.DB.put(e); }")
        await notes(b, 'new tab'); refused = await save_refused(b)
        log, _ = await db(a)
        check('new tab notices an old-version tab’s plain write', refused and log['r1']['bait'] == 'old tab bait' and log['r1']['notes'] == 'restored, edited')
        await close(b)
        check('no page errors', not errors, errors)
    finally:
        await ctx.close()

async def main():
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        try:
            with tempfile.TemporaryDirectory() as tmp: await run(br, tmp)
        finally: await br.close()
    print(len(passed), 'passed', len(failures), 'failed')
    if failures: sys.exit(1)
if __name__ == '__main__': asyncio.run(main())
