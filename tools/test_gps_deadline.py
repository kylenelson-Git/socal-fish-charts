"""Use GPS on the catch and spot forms: the 10-second limit holds on both clocks.

A position typed by hand (or set with the pin) is the fisherman's own. Tapping Use GPS asks for a fix for 10 seconds; after
that the button says "GPS timed out. Check the position before saving." and the typed position must stay, even if the GPS
answer turns up later. Two ways it used to turn up late and still win:
  - the main thread is held across the deadline (a long task from +9.0 s to +10.1 s), the answer is queued at +9.5 s and is
    handled before the 10-second timer gets its turn;
  - the phone sleeps: the wall clock jumps 60 s while performance.now (and with it the timer) stands still, and the answer
    arrives on waking.
The guard (3c66b06f) judges the answer on both clocks. These cases, through the app's own buttons (the GPS and the two
clocks are stand-ins this script controls; nothing inside the app is called):
  1. ordinary timeout: no answer for 10 s, the hint shows, a later answer changes nothing;
  2. a good fix at 8.5 s is taken;
  3. the main thread held across the deadline, a fresh fix queued inside it: the typed position stays and is what's saved;
  4. wall clock +60 s with performance.now frozen (sleep): the typed position stays; a retry after waking works;
  5. wall clock set back 30 s while performance.now runs: kept with the hint (a retry works) or the exact fix taken;
  6. wall clock frozen while performance.now runs: the same;
  7. the main thread held across the deadline while the wall clock is set back 60 s: the typed position stays;
  8. a request from a closed form never reaches the reopened one (catch form and spot form);
  9. typed and pin positions against GPS: the last thing the fisherman did wins, a late answer never;
 10. a photo that fails to read and is chosen again, with a late GPS answer in between: the photo and the typed position save;
 11. the spot form: the sleep case keeps the typed position, and Save spot stores it.
On 56fd5703 (before the guard) 3, 4, 7, 10 and 11 fail; on 3c66b06f all pass, as written and minified.

    python3 -m http.server 8796 -d web &   then   python3 tools/test_gps_deadline.py http://127.0.0.1:8796/
"""
import asyncio, json, struct, sys, zlib
from pathlib import Path
from urllib.parse import urlsplit
from playwright.async_api import async_playwright

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
assert urlsplit(base).hostname in ('127.0.0.1', 'localhost')
CHROME = "/usr/bin/google-chrome"   # the gate's browser; where it isn't installed (a Windows or Mac desk), Playwright's own Chromium
failures, passed = [], []
def check(name, ok, info=None):
    (passed if ok else failures).append(name)
    print('PASS' if ok else 'FAIL', name, '' if ok or info is None else json.dumps(info, default=str)[:700], flush=True)

def png():
    w = h = 8
    raw = b''.join(b'\x00' + b'\x20\x80\xc0' * w for _ in range(h))
    def chunk(t, d): return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b'')

TYPED = '32.71, -117.25'           # typed by hand
TYPED_LL = [32.71, -117.25]
FIX = [32.9, -117.5]               # what the GPS stand-in answers

# The GPS and the two clocks. getCurrentPosition never answers by itself (as a native plugin that ignores the timeout option);
# the script answers each request when it chooses. Date.now and performance.now can be shifted or frozen separately.
INIT = """localStorage.setItem('sfc.test','1');
localStorage.setItem('sfc.state','{"port":2}');localStorage.setItem('sfc.ver','"0.36.30"');localStorage.setItem('sfc.tipsSeen','1');
localStorage.setItem('sfc.portSet','1');
(() => {
  const realNow = Date.now.bind(Date), realPerf = performance.now.bind(performance);
  const clk = { wall: 0, perf: 0, wallAt: null, perfAt: null };
  Date.now = () => clk.wallAt !== null ? clk.wallAt : realNow() + clk.wall;
  performance.now = () => clk.perfAt !== null ? clk.perfAt : realPerf() + clk.perf;
  const calls = [];
  const T = window.__T = { calls, clk, realPerf,
    reset() { clk.wall = clk.perf = 0; clk.wallAt = clk.perfAt = null; },
    count() { return calls.length; },
    send(i, lat, lon, acc = 8) { const c = calls[i]; c.done = true;
      c.ok({ coords: { latitude: lat, longitude: lon, accuracy: acc, altitude: null, altitudeAccuracy: null, heading: null, speed: null }, timestamp: Date.now() }); },
    at(i, ms) { return new Promise(r => setTimeout(r, Math.max(0, calls[i].t + ms - realPerf()))); },
    // hold the main thread from +from to +to ms after request i; the answer is queued at +send ms (inside the hold)
    async hold(i, from, send, to, lat, lon, before) {
      await T.at(i, from);
      const began = realPerf() - calls[i].t;
      setTimeout(() => T.send(i, lat, lon), Math.max(0, calls[i].t + send - realPerf()));
      if (before) before();
      while (realPerf() < calls[i].t + to) {}
      await new Promise(r => setTimeout(r, 300));
      return began;
    } };
  Object.defineProperty(navigator, 'geolocation', { value: {
    getCurrentPosition: (ok, err, opt) => { calls.push({ ok, err, opt, t: realPerf() }); },
    watchPosition: () => 0, clearWatch: () => {} } });
  Object.defineProperty(navigator, 'permissions', { value: { query: async () => ({ state: 'denied' }) } });
  window.__toasts = [];
  document.addEventListener('DOMContentLoaded', () => {
    const t = document.querySelector('#toast');
    if (t) new MutationObserver(() => { if (!t.hidden && t.textContent) window.__toasts.push(t.textContent); })
      .observe(t, { childList: true, characterData: true, subtree: true, attributes: true, attributeFilter: ['hidden'] });
  });
})();"""
READ = """async () => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const out = await new Promise((res, rej) => { const tx = db.transaction(['log', 'photos'], 'readonly'), q = tx.objectStore('log').getAll(), k = tx.objectStore('photos').getAllKeys();
    tx.oncomplete = () => res({ log: q.result, photos: k.result }); tx.onerror = () => rej(tx.error); }); db.close(); return out; }"""

async def until(page, expression, n=150):
    for _ in range(n):
        if await page.evaluate(expression): return True
        await page.wait_for_timeout(40)
    return False
async def click(page, selector): await page.locator(selector).evaluate('el=>el.click()')

async def state(page, p):
    """What the form shows: its position line, the GPS button, the hint (or None when hidden)."""
    return await page.evaluate("""p => { const q = s => document.querySelector('#' + p + s);
      return { pos: q('Pos').textContent.trim(), gps: q('GPS').textContent.trim(), hint: q('Hint').hidden ? null : q('Hint').textContent.trim() }; }""", p)
def src(st):
    pos = st['pos']
    for word in ('entered coordinates', 'your GPS position', 'map pin', 'map center'):
        if word in pos: return word
    return pos
def kept_after_timeout(st): return src(st) == 'entered coordinates' and st['gps'] == 'Use GPS' and st['hint'] == 'GPS timed out. Check the position before saving.'
def took_fix(st): return src(st) == 'your GPS position' and '32° 54.000′ N' in st['pos'] and '117° 30.000′ W' in st['pos'] and st['gps'] == 'Use GPS' and st['hint'] is None

async def new_call(page, before):
    ok = await until(page, f"__T.count() === {before + 1}", 50)
    return before if ok else None
async def open_catch(page):
    n = await page.evaluate("__T.count()")
    await click(page, '#btnCatch')
    await page.wait_for_selector('#logForm:not([hidden])', state='attached')
    return await new_call(page, n)   # opening the catch form asks for GPS at once
async def open_spot(page):
    n = await page.evaluate("__T.count()")
    await click(page, '#btnSpot')
    await page.wait_for_selector('#spotForm:not([hidden])', state='attached')
    return await new_call(page, n)
async def close_catch(page):
    await click(page, '#lfClose'); await page.wait_for_selector('#logForm[hidden]', state='attached')
async def typed(page, p, text=TYPED):
    await click(page, f'#{p}Coords')
    await page.wait_for_selector('#posDialog[open]', state='attached')
    await page.fill('#posInput', text)
    await click(page, '#posUse')
    await page.wait_for_selector('#posDialog:not([open])', state='attached')
async def pin(page, p):
    await click(page, f'#{p}Pin')
    await page.wait_for_selector('#posDialog[open]', state='attached')
    await page.wait_for_timeout(300)
    box = await page.locator('#posMap').bounding_box()
    if box: await page.mouse.click(box['x'] + box['width'] * .7, box['y'] + box['height'] * .35)
    await page.wait_for_timeout(200)
    await click(page, '#posUse')
    await page.wait_for_selector('#posDialog:not([open])', state='attached')
async def use_gps(page, p):
    n = await page.evaluate("__T.count()")
    await click(page, f'#{p}GPS')
    i = await new_call(page, n)
    return i, await page.evaluate(f"document.querySelector('#{p}GPS').textContent") == 'Locating…'
async def save_catch(page):
    await click(page, '#lfSave')
    return await until(page, "document.querySelector('#logForm').hidden", 200)
async def newest(page):
    d = await page.evaluate(READ)
    log = sorted(d['log'], key=lambda e: e['id'])
    return (log[-1] if log else None), d['photos'], len(log)

async def run(browser):
    ctx = await browser.new_context(viewport={'width': 375, 'height': 750}, is_mobile=True, has_touch=True, service_workers='block')
    errors = []
    try:
        await ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        await ctx.add_init_script(INIT)
        page = await ctx.new_page()
        page.set_default_timeout(8000)
        page.on('pageerror', lambda e: errors.append(str(e)))
        await page.goto(base + 'index.html#map', wait_until='domcontentloaded')
        await page.wait_for_selector("body[data-ready='1']", timeout=30000)
        P, S = 'lf', 'sf'
        send = lambda i, ll=FIX: page.evaluate(f"__T.send({i}, {ll[0]}, {ll[1]})")
        settle = lambda: page.wait_for_timeout(250)

        # 1. ordinary timeout
        a0 = await open_catch(page)
        check('the catch form asks for GPS on opening', a0 is not None)
        await typed(page, P)
        st = await state(page, P)
        check('typed position shown, the opening request dropped', src(st) == 'entered coordinates' and st['gps'] == 'Use GPS', st)
        g, locating = await use_gps(page, P)
        check('Use GPS asks again and says Locating…', g is not None and locating)
        await page.evaluate(f"__T.at({g}, 10400)")
        st = await state(page, P)
        check('1 timeout: hint shown, typed position kept, button back', kept_after_timeout(st), st)
        await send(g); await send(a0); await settle()
        st = await state(page, P)
        check('1 timeout: answers after the timeout change nothing', kept_after_timeout(st), st)

        # 2. a good fix at 8.5 s is taken
        g, _ = await use_gps(page, P)
        await page.evaluate(f"__T.at({g}, 8500)"); await send(g); await settle()
        st = await state(page, P)
        check('2 fix at 8.5 s: taken', took_fix(st), st)

        # 3. the main thread held from +9.0 to +10.1 s, a fresh fix queued at +9.5 s
        await typed(page, P)
        g, _ = await use_gps(page, P)
        began = await page.evaluate(f"__T.hold({g}, 9000, 9500, 10100, {FIX[0]}, {FIX[1]})")
        check('3 held thread: the hold began before the deadline', began < 9500, began)
        st = await state(page, P)
        check('3 held thread: typed position kept, timed out', kept_after_timeout(st), st)
        saved = await save_catch(page)
        e, _, _ = await newest(page)
        check('3 held thread: the catch saves at the typed position', saved and e and [e['lat'], e['lon']] == TYPED_LL and e.get('src') == 'typed', e)

        # 4. sleep: the wall clock jumps 60 s, performance.now stands still; then a retry after waking
        a = await open_catch(page)
        await typed(page, P)
        g, _ = await use_gps(page, P)
        await page.evaluate(f"__T.at({g}, 1000)")
        await page.evaluate(f"(() => {{ __T.clk.perfAt = performance.now(); __T.clk.wall += 60000; __T.send({g}, {FIX[0]}, {FIX[1]}); }})()")
        await settle()
        st = await state(page, P)
        check('4 sleep (+60 s wall, perf frozen): typed position kept', kept_after_timeout(st), st)
        await page.evaluate("__T.reset()")
        g, _ = await use_gps(page, P)
        await page.evaluate(f"__T.at({g}, 500)"); await send(g); await settle()
        st = await state(page, P)
        check('4 sleep: a retry after waking takes the fix', took_fix(st), st)

        # 5. the wall clock set back 30 s while performance.now runs; 6. the wall clock frozen while it runs
        for case, shift in (('5 wall set back', "__T.clk.wall -= 30000"), ('6 wall frozen', "__T.clk.wallAt = Date.now()")):
            await typed(page, P)
            g, _ = await use_gps(page, P)
            await page.evaluate(f"__T.at({g}, 1200)")
            await page.evaluate(shift)
            await page.evaluate(f"__T.at({g}, 2500)"); await send(g); await settle()
            st = await state(page, P)
            ok = took_fix(st) or kept_after_timeout(st)
            check(f'{case}: the exact fix, or the typed position with the timeout hint', ok, st)
            print('   ', case, '->', 'fix taken' if took_fix(st) else 'kept, needs a retry' if kept_after_timeout(st) else st, flush=True)
            if not took_fix(st):
                g, _ = await use_gps(page, P)   # the clock still off: a retry answered at once is taken
                await page.evaluate(f"__T.at({g}, 300)"); await send(g); await settle()
                st = await state(page, P)
                check(f'{case}: a retry takes the fix', took_fix(st), st)
            await page.evaluate("__T.reset()")

        # 7. the main thread held across the deadline while the wall clock is set back 60 s
        await typed(page, P)
        g, _ = await use_gps(page, P)
        began = await page.evaluate(f"__T.hold({g}, 9000, 9500, 10100, {FIX[0]}, {FIX[1]}, () => {{ __T.clk.wall -= 60000; }})")
        st = await state(page, P)
        check('7 held thread, wall set back 60 s: typed position kept', began < 9500 and kept_after_timeout(st), [began, st])
        await page.evaluate("__T.reset()")
        await close_catch(page)

        # 8. a request from a closed form never reaches the reopened one
        a1 = await open_catch(page); await close_catch(page)
        a2 = await open_catch(page)
        await send(a1); await settle()
        st = await state(page, P)
        check('8 catch: the closed form\'s answer is ignored', src(st) == 'map center' and st['gps'] == 'Locating…', st)
        await send(a2); await settle()
        st = await state(page, P)
        check('8 catch: the reopened form\'s own answer is taken', took_fix(st), st)
        await close_catch(page)
        s1 = await open_spot(page)
        await click(page, '#sfClose'); await page.wait_for_selector('#spotForm[hidden]', state='attached')
        s2 = await open_spot(page)
        check('8 spot: the spot form asks for GPS on opening', s1 is not None and s2 is not None)
        await send(s1); await settle()
        st = await state(page, S)
        check('8 spot: the closed form\'s answer is ignored', src(st) == 'map center' and st['gps'] == 'Locating…', st)
        await send(s2); await settle()
        st = await state(page, S)
        check('8 spot: the reopened form\'s own answer is taken', 'your GPS position' in st['pos'] and st['gps'] == 'Use GPS', st)
        await click(page, '#sfClose'); await page.wait_for_selector('#spotForm[hidden]', state='attached')

        # 9. typed and pin against GPS: the last thing done wins
        a = await open_catch(page)
        await typed(page, P)
        await send(a); await settle()
        st = await state(page, P)
        check('9 typed while GPS is asked: an answer in time doesn\'t replace it', src(st) == 'entered coordinates' and st['hint'] is None, st)
        g, _ = await use_gps(page, P)
        await pin(page, P)
        await send(g); await settle()
        st = await state(page, P)
        check('9 pin moved while GPS is asked: the pin stays', src(st) == 'map pin' and st['gps'] == 'Use GPS', st)
        g, _ = await use_gps(page, P)
        await page.evaluate(f"__T.at({g}, 300)"); await send(g); await settle()
        st = await state(page, P)
        check('9 Use GPS after the pin: the fix replaces it', took_fix(st), st)
        await typed(page, P)
        saved = await save_catch(page)
        e, _, _ = await newest(page)
        check('9 typed after the fix: the typed position saves', saved and e and [e['lat'], e['lon']] == TYPED_LL, e)

        # 10. a photo that fails, chosen again, with a late GPS answer in between
        a = await open_catch(page)
        await typed(page, P)
        g, _ = await use_gps(page, P)
        await page.evaluate("window.__toasts = []")
        await page.locator('#lfPhoto').set_input_files(files=[{'name': 'bad.jpg', 'mimeType': 'image/jpeg', 'buffer': b'not a picture'}])
        bad = await until(page, "window.__toasts.some(t => t.includes('read that photo'))")
        check('10 photo: a broken photo is refused', bad, await page.evaluate("window.__toasts"))
        await page.locator('#lfPhoto').set_input_files(files=[{'name': 'tiny.png', 'mimeType': 'image/png', 'buffer': png()}])
        shown = await until(page, "!document.querySelector('#lfThumb').hidden")
        check('10 photo: chosen again, it shows', shown)
        await click(page, '#lfSave')
        waited = await until(page, "window.__toasts.some(t => t.includes('Waiting for GPS'))", 50)
        check('10 Save while GPS is asked: waits, form stays open', waited and await page.evaluate("!document.querySelector('#logForm').hidden"))
        await page.evaluate(f"__T.at({g}, 1000)")
        await page.evaluate(f"(() => {{ __T.clk.perfAt = performance.now(); __T.clk.wall += 60000; __T.send({g}, {FIX[0]}, {FIX[1]}); }})()")
        await settle()
        st = await state(page, P)
        await page.evaluate("__T.reset()")
        check('10 photo: the late answer leaves the typed position', kept_after_timeout(st), st)
        saved = await save_catch(page)
        e, photos, _ = await newest(page)
        check('10 photo: the catch saves with its photo', saved and e and e.get('photo') in photos, [e, photos])
        check('10 photo: the catch saves at the typed position', saved and e and [e['lat'], e['lon']] == TYPED_LL, e)

        # 11. the spot form: the sleep case
        s = await open_spot(page)
        await typed(page, S)
        g, _ = await use_gps(page, S)
        await page.evaluate(f"__T.at({g}, 800)")
        await page.evaluate(f"(() => {{ __T.clk.perfAt = performance.now(); __T.clk.wall += 60000; __T.send({g}, {FIX[0]}, {FIX[1]}); }})()")
        await settle()
        st = await state(page, S)
        await page.evaluate("__T.reset()")
        check('11 spot sleep: typed position kept', kept_after_timeout(st), st)
        await page.fill('#sfName', 'Typed drop')
        await click(page, '#sfSave')
        await until(page, "document.querySelector('#spotForm').hidden")
        marks = await page.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")
        m = next((x for x in marks if x.get('name') == 'Typed drop'), None)
        check('11 spot sleep: Save spot stores the typed position', m is not None and [m['lat'], m['lon']] == TYPED_LL and m.get('src') == 'typed', m)
    finally:
        check('no page errors', not errors, errors[:5])
        await ctx.close()

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(args=["--no-sandbox"], **({"executable_path": CHROME} if Path(CHROME).is_file() else {}))
        try: await run(b)
        finally: await b.close()
    print(f'{len(passed)} passed, {len(failures)} failed', flush=True)
    return 1 if failures else 0

if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
