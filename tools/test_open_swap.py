"""The saved chart shows first (tools/test_open_fast.py), then the site's newest takes its place. What that must not get wrong:
  - an open spot card, a trip plan and the Log's spot match say which water they are about;
  - a chart counts as checked from when the site's whole answer came, and only the chart that is up; an answer that stops halfway is no answer;
  - a past day someone is looking at stays; a saved Water color view comes back; a chart whose age isn't known doesn't show first;
  - the offline copy waits 15 seconds at the most, or until the app is left.
    python3 tools/run_gate.py --only test_open_swap.py        (needs: cryptography)"""
import asyncio, base64, datetime as dt, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import CHART, HALF, HOLD, OFF, SAY, SWAP, asked, built, chart, check, done, now, phones, ready, reset, until
from plan_steps import plan_form


def warmer():   # the same water 3°F up (t8 holds a byte for every 0.1°F and t15 for every 0.15; 255 is land)
    out = {}
    for name in ('temp', 'temp15'):
        if not CHART.get(name): continue
        kind, raw = CHART[name].split(':', 1); up = {'t8': 30, 't15': 20}[kind]; out[name] = kind + ':' + base64.b64encode(bytes(v if v == 255 else min(254, v + up) for v in base64.b64decode(raw))).decode()
    return out


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        # 8. what is open when the site's chart comes: its water is 3°F warmer and its buoys 2°F
        old, new = now(3), now(0.2); c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new, 2, **warmer()); HOLD['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8)
        await pg.evaluate("document.querySelector('[data-tab=\"plan\"]')?.click()"); await plan_form(pg)
        await pg.evaluate("sfcT.plan.fix({ chl: 0.5, cur: { u: .12, v: .12 }, wx: {} })"); n0 = await pg.evaluate('sfcT.plan.stamp()'); await pg.evaluate("document.querySelector('#planGo').click()"); made = await until(pg, f'sfcT.plan.stamp() > {n0}', 45)
        OUT = "(document.querySelector('#planOut') || {}).textContent || ''"; plan0 = await pg.evaluate(OUT); NEWER = 'Newer water maps came in'
        buoy = next(b for b in CHART['buoys'] if isinstance(b.get('f'), (int, float))); await pg.evaluate("i => { const b = sfcT.D.buoys.find(y => y.id === i); sfcT.short.tap(b.lat, b.lon, null, b); }", buoy['id'])
        CARD = "({ water: document.querySelector('#rdWater .big').textContent, card: document.querySelector('#readout').textContent, up: !document.querySelector('#readout').hidden })"; one = await pg.evaluate(CARD)
        HOLD.clear(); await until(pg, built(new), 15); await asyncio.sleep(1); two = await pg.evaluate(CARD); deg = lambda x: float(re.sub(r'[^0-9.]', '', x) or 0)
        check('8a an open spot card shows the new chart’s water', one['up'] and two['up'] and abs(deg(two['water']) - deg(one['water']) - 3) < .25, [one['water'], two['water']])
        check('8b and its buoy the new reading', f"latest {buoy['f'] + 2:.1f}°F" in two['card'] and f"latest {buoy['f']:.1f}°F" in one['card'], [buoy['f'], re.findall('latest [^ ]*', one['card'] + two['card'])])
        plan1 = await pg.evaluate(OUT); check('8c a plan made on the saved chart says newer water came in', made and NEWER not in plan0 and NEWER in plan1, [made, plan1[:300]]); check('8d no error', not pg.errs, pg.errs); await c.close()
        # the saved chart's water is from two days before the site's: the plan keeps the day it was ranked on; the Log's spot match is worked out again
        d1, d2 = [(dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8, days=k)).strftime('%Y-%m-%d') for k in (4, 1)]; lab = lambda d: dt.date.fromisoformat(d).strftime('%b ') + str(int(d[-2:]))
        c, pg = await phone(http_, chart(old, stats={**CHART['stats'], 'fromSharp': d1})); SWAP['data/app.json'] = chart(new, 2, **warmer(), stats={**CHART['stats'], 'fromSharp': d2}); HOLD['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8)
        await pg.evaluate("document.querySelector('[data-tab=\"plan\"]')?.click()"); await plan_form(pg); await pg.evaluate("sfcT.plan.fix({ chl: 0.5, cur: { u: .12, v: .12 }, wx: {} })"); n0 = await pg.evaluate('sfcT.plan.stamp()'); await pg.evaluate("document.querySelector('#planGo').click()"); await until(pg, f'sfcT.plan.stamp() > {n0}', 45)
        plan0 = await pg.evaluate(OUT); await pg.evaluate("document.querySelector('[data-tab=\"log\"]')?.click()"); await asyncio.sleep(.5); await pg.evaluate("document.querySelector('#logSpots').insertAdjacentHTML('beforeend', '<i id=stalemark></i>')"); HOLD.clear(); await until(pg, built(new), 15); await asyncio.sleep(1); plan1 = await pg.evaluate(OUT)
        check('8e a plan goes on naming the day of the water it was ranked on', f'from {lab(d1)}' in plan0 and f'from {lab(d1)}' in plan1 and lab(d2) not in plan1, [d1, d2, re.findall('Water temperatures are from[^.]*', plan0 + plan1)])
        check('8f the Log’s spot match is worked out again', await pg.evaluate("!document.querySelector('#p-log').hidden && !document.querySelector('#stalemark')")); await c.close()

        # 9. what counts as checked: from when the site's whole answer came, and only for the chart that is up
        LOOK = "(sfcT.chart ? sfcT.chart() : {})"; T = lambda: pg.evaluate('Date.now()')
        old, new = now(3), now(0.2); c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new); HOLD['data/app.json'] = 1.5; HALF['data/app.json'] = 4; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 5); await asyncio.sleep(2.5)
        await pg.evaluate("sfcT.home.go('map')"); await until(pg, "document.querySelector('#home').hidden", 5); await pg.evaluate('sfcT.layers.day(2)'); d = (await pg.evaluate(SAY))['day']; await asyncio.sleep(5.5); s = await pg.evaluate(SAY); k = await pg.evaluate(LOOK)
        check('9a a past day picked while the chart is half here stays', bool(d) and s['day'] == d and s['built'] == old, [d, s['day'], s['built']]); check('9b and the chart that’s up isn’t called checked for an answer that waits', k.get('okAt') == 0, k); here = await T()
        await asyncio.sleep(3); await pg.evaluate('sfcT.layers.day(null)'); await until(pg, built(new), 6); k = await pg.evaluate(LOOK); check('9c once up, it counts as checked from when it came, not from when it was put up', 0 < k.get('okAt', 0) <= here, [k, here]); await c.close()
        # it stops halfway: 15 seconds, then the lines may say it couldn't be checked
        c, pg = await phone(http_, chart(old, stats={**CHART['stats'], 'fromSharp': d1})); SWAP['data/app.json'] = chart(new); HALF['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 5); await asyncio.sleep(3); a = await pg.evaluate(SAY); ok = await until(pg, "/couldn.t check for a newer chart/.test((document.querySelector('#headsBox') || {}).textContent)", 17)
        check('9d an answer that stops halfway: after 15 seconds the app says it couldn’t check', 'couldn’t check for a newer' not in a['words'] and ok, a['stamp']); HALF.clear(); check('9e and once the signal is back the newer chart comes by itself', await until(pg, built(new), 40)); await c.close()

        # 10. Water color was the view, and the saved chart has none; a phone whose clock is behind
        nochl = json.loads(chart(old)); nochl.pop('chl'); c, pg = await phone(http_, chart(old)); await pg.add_init_script("{ const s = JSON.parse(localStorage.getItem('sfc.state') || '{}'); s.ov = 'chl'; s.mode = 'temps'; localStorage.setItem('sfc.state', JSON.stringify(s)); }")   # (set as the next page opens: the page that's up can still save its own settings over it on a slow machine)
        await pg.evaluate("t => { return caches.open('sfc-data').then(k => k.put(new URL('data/app.json', document.baseURI).href, new Response(t, { headers: { 'Content-Type': 'application/json' } }))); }", json.dumps(nochl))
        SWAP['data/app.json'] = chart(new); HOLD['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); a = await pg.evaluate('sfcT.layers.S.ov'); HOLD.clear(); await until(pg, built(new), 15); z = await pg.evaluate('sfcT.layers.S.ov')
        check('10a a saved Water color view comes back with the chart that has it', a == 'temp' and z == 'chl', [a, z]); await c.close()
        c, pg = await phone(http_, chart(now(-5))); SWAP['data/app.json'] = chart(now(-6)); HOLD['data/app.json'] = 4; await pg.goto(http_, wait_until='commit'); await asyncio.sleep(2.5); s = await pg.evaluate(SAY)
        check('10b a saved chart built later than the phone’s own clock says doesn’t show first: its age isn’t known', not s['ready'], s['built']); await c.close()

        # 11. a first visit on a very weak signal that ends early: the offline copy starts as the app is left
        reset(); HOLD['data/app.json'] = 60; c = await ctx_(tls); pg = await c.new_page(); await pg.goto(tls, wait_until='commit'); await until(pg, '!!window.sfcT', 10); await asyncio.sleep(1); a = len(asked('sw.js'))
        await pg.evaluate("Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' }); document.dispatchEvent(new Event('visibilitychange'))"); await asyncio.sleep(1.5)
        check('11a leaving the app starts the offline copy', a == 0 and len(asked('sw.js')) > 0, [a, len(asked('sw.js'))]); await c.close()
        reset(); HOLD['data/app.json'] = 60; c = await ctx_(tls); pg = await c.new_page(); await pg.goto(tls, wait_until='commit'); await until(pg, '!!window.sfcT', 10); end = time.time() + 19
        while time.time() < end and not asked('sw.js'): await asyncio.sleep(.2)
        check('11b and it waits 15 seconds at the most', bool(asked('sw.js')), len(asked('sw.js'))); await c.close()
        # 12. Refresh is answered first, with a chart in between; then the answer asked for at the start brings the newest
        old, mid, new = now(5), now(2), now(0.2); c, pg = await phone(http_, chart(old)); await pg.evaluate("navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"); gate, asks = asyncio.Event(), []
        async def two(r):
            asks.append(1); first = len(asks) == 1
            if first: await gate.wait()
            await r.fulfill(status=200, content_type='application/json', body=chart(new if first else mid))
        await c.route(lambda u: 'data/app.json' in u, two); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await pg.evaluate("document.querySelector('[data-refresh]').click()"); a = await until(pg, built(mid), 10); gate.set()
        check('12a the newest chart is up, also when it was asked for first and came last', a and await until(pg, built(new), 6), [a, len(asks), (await pg.evaluate(SAY))['built']]); check('12b no error', not pg.errs, pg.errs); await c.close()
        # 13. Refresh gets only the phone's copy; then the site answers what was asked at the start, with the same chart: that's checked
        old, new = now(5), now(0.2); GONE = "navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"; c, pg = await phone(http_, chart(old)); await pg.evaluate(GONE); gate, asks = asyncio.Event(), []
        async def same(r):
            asks.append(1); first = len(asks) == 1
            if first: await gate.wait()
            await r.fulfill(status=200, content_type='application/json', headers={} if first else {'X-SFC-Saved': '1'}, body=chart(old))
        await c.route(lambda u: 'data/app.json' in u, same); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await asyncio.sleep(2.5); a = (await pg.evaluate(LOOK)).get('okAt'); gate.set()
        check('13a the site’s answer counts, also when a Refresh after it got only the phone’s copy', len(asks) == 2 and a == 0 and await until(pg, "sfcT.chart().okAt > 0", 6), [len(asks), a]); check('13b no error', not pg.errs, pg.errs); await c.close()

        # 14. Refresh before anything shows starts a second opening; its harbors come late, and the newest chart is up by then
        c, pg = await phone(http_, chart(old)); await pg.evaluate(GONE); asks, ports = [], []
        async def once(r):
            asks.append(1)
            if len(asks) > 1: return await r.abort()
            await r.fulfill(status=200, content_type='application/json', body=chart(new))
        async def late(r):
            ports.append(1); await asyncio.sleep(2 if len(ports) == 1 else 8); await r.continue_()
        await c.route(lambda u: 'data/app.json' in u, once); await c.route(lambda u: 'data/spots.json' in u, late); await pg.goto(http_, wait_until='commit'); await until(pg, '!!window.sfcT && !sfcT.D', 5); await pg.evaluate("document.querySelector('[data-refresh]').click()")
        a = await until(pg, built(new), 12); await asyncio.sleep(9); s = await pg.evaluate(SAY)
        check('14a the newest chart stays up', len(ports) == 2 and a and s['built'] == new, [len(ports), len(asks), a, s['built']]); check('14b no error', not pg.errs, pg.errs); await c.close()
        # 15. the same, where both openings get only the phone's copy, too old to show first: the site is asked again (30 seconds and 2 minutes pass faster here)
        stale = now(30); c, pg = await phone(http_, chart(stale)); await pg.evaluate(GONE); asks, ports = [], []
        async def copy(r):
            asks.append(1); k = len(asks) < 3; await r.fulfill(status=200, content_type='application/json', headers={'X-SFC-Saved': '1'} if k else {}, body=chart(stale if k else new))
        async def late2(r):
            ports.append(1); await asyncio.sleep(2 if len(ports) == 1 else 5); await r.continue_()
        await c.route(lambda u: 'data/app.json' in u, copy); await c.route(lambda u: 'data/spots.json' in u, late2); await pg.goto(http_, wait_until='commit'); await until(pg, '!!window.sfcT && !sfcT.D', 5); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.evaluate("(() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 1500 : ms === 120000 ? 2000 : ms, ...a); })()")
        a = await until(pg, built(stale), 8); z = await until(pg, built(new), 12); check('15a the newest chart comes by itself', len(ports) == 2 and a and z, [len(ports), len(asks), a, z]); check('15b no error', not pg.errs, pg.errs); await c.close()
        # 16. the saved chart is up, the site is slow, and a Refresh fails: the app still asks again by itself (30 seconds and 2 minutes pass faster here)
        FAST = "(() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 1500 : ms === 120000 ? 2000 : ms, ...a); })()"; TAP = "document.querySelector('[data-refresh]').click()"; reset()
        c, pg = await phone(http_, chart(old)); await pg.add_init_script(FAST); HOLD['data/app.json'] = 3; OFF.add('data/app.json'); await pg.goto(http_, wait_until='commit'); up = await until(pg, ready, 8) and await pg.evaluate(built(old)); await pg.evaluate(TAP)
        said = await until(pg, "/Couldn’t reach the server/.test(document.querySelector('#toast').textContent)", 20); HOLD.clear(); OFF.clear(); SWAP['data/app.json'] = chart(new); check('16a the newest chart comes by itself after a Refresh that failed', up and said and await until(pg, built(new), 12), [up, said]); check('16b no error', not pg.errs, pg.errs); await c.close()

        # 17. the phone's chart is whole but can't be drawn, and there's no signal: once there is, Refresh brings the site's
        bad = json.loads(chart(old)); bad['contFm'] = [{'label': 50, 'lines': None}]; c, pg = await phone(http_, chart(old)); await pg.evaluate("t => caches.open('sfc-data').then(k => k.put(new URL('data/app.json', document.baseURI).href, new Response(t, { headers: { 'Content-Type': 'application/json' } })))", json.dumps(bad))
        OFF.add('data/app.json'); await pg.goto(http_, wait_until='commit'); said = await until(pg, "/Today’s readings(?: and chart)? didn’t load[.]/.test((document.querySelector('#toast') || {}).textContent)", 20); OFF.clear(); SWAP['data/app.json'] = chart(new); await pg.evaluate(TAP)
        check('17 the site’s chart is up and the app is ready', said and await until(pg, built(new), 20) and await until(pg, ready, 5), [said, await pg.evaluate("[document.body.dataset.ready, sfcT.D && sfcT.D.built]")]); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
