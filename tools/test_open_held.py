"""The saved chart, the site's newest and Refresh (with tools/test_open_swap.py): what the last review before the release found.
  - a past day left on the map holds the newest chart back only while the map is up: Home, the Log book and a plan go by the newest;
  - after a chart that can't be drawn a tap on the water still answers, and a newest one that can't be drawn leaves the saved one up, not called checked, and the view as it was;
  - a Refresh answered with an older chart doesn't stop the app from asking again by itself.
    python3 tools/run_gate.py --only test_open_held.py        (needs: cryptography)"""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan_steps import plan_form
from test_open_fast import HOLD, OFF, SWAP, built, chart, check, done, now, phones, ready, reset, until
from test_open_swap import warmer
FAST = "(() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 1500 : ms === 120000 ? 2000 : ms, ...a); })()"   # 30 seconds and 2 minutes pass faster (called once the files are here: the downloads' own guard is 30 seconds too)
TAP = "document.querySelector('[data-refresh]').click()"; GONE = "navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"


def broken(built_, **more): return json.dumps({**json.loads(chart(built_, 3, **more)), 'contFm': [{'label': 50, 'lines': None}]}).encode()


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        old, new = now(3), now(.2)
        async def held():   # the saved chart is up, a past day is on the map, and the newest chart is here and waits
            c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new, 3, **warmer()); HOLD['data/app.json'] = 4; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 4)
            await pg.evaluate("sfcT.home.go('map')"); await until(pg, "document.querySelector('#home').hidden", 5); await pg.evaluate('sfcT.layers.day(2)'); await asyncio.sleep(6)
            return c, pg, await pg.evaluate(built(old)) and (await pg.evaluate('sfcT.chart()'))['day'] == 2
        # 1. Home and the Log book
        for page in ('home', 'log'):
            c, pg, waits = await held(); await pg.evaluate("p => sfcT.home.go(p)", page); up = await until(pg, built(new), 4); check(f'1 on the map the past day stays, and on the page {page} the newest chart is up', waits and up, [waits, up]); check('1 no error', not pg.errs, pg.errs); await c.close()
        # 2. a plan
        c, pg, waits = await held(); await pg.evaluate("document.querySelector('[data-tab=\"plan\"]')?.click()"); await pg.evaluate("sfcT.home.go('plan')"); await plan_form(pg); up = await until(pg, built(new), 4); await pg.evaluate("sfcT.plan.fix({ chl: 0.5, cur: { u: .12, v: .12 }, wx: {} })"); n0 = await pg.evaluate('sfcT.plan.stamp()')
        await pg.evaluate("document.querySelector('#planGo').click()"); made = await until(pg, f'sfcT.plan.stamp() > {n0}', 45); await asyncio.sleep(1.5); out = await pg.evaluate("document.querySelector('#planOut').textContent")
        check('2a a plan is made on the newest chart', waits and made and up and len(out) > 200 and 'Newer water maps came in' not in out, [waits, made, up, out[:200]]); check('2b no error', not pg.errs, pg.errs); await c.close()
        # 3. no saved chart, and the site's can't be drawn
        reset(); SWAP['data/app.json'] = broken(new); c = await ctx_(http_, 'block'); pg = await c.new_page(); await pg.goto(http_, wait_until='commit'); said = await until(pg, "/Today’s readings(?: and chart)? didn’t load[.]/.test((document.querySelector('#toast') || {}).textContent)", 20)
        await pg.evaluate("sfcT.home.go('map')"); await asyncio.sleep(2.5); card = await pg.evaluate("(() => { try { for (let a = 32.6; a < 33.9; a += .05) for (let o = -118.4; o < -117.1; o += .05) sfcT.short.tap(a, o); sfcT.short.tap(33.1, -117.5); return !document.querySelector('#readout').hidden; } catch (e) { return String(e); } })()"); check('3 a tap on the water opens its card', said and card is True, [said, card]); await c.close()
        # 4. a server that is behind answers twice with an older chart, the second time a Refresh
        c, pg = await phone(http_, chart(old)); await pg.evaluate(GONE); asks = []
        async def behind(r): asks.append(1); await r.fulfill(status=200, content_type='application/json', body=chart(now(5) if len(asks) < 3 else new))
        await c.route(lambda u: 'data/app.json' in u, behind); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await asyncio.sleep(1.5); await pg.evaluate(FAST); await pg.evaluate(TAP); await until(pg, "!/Refreshing/.test(document.querySelector('#toast').textContent)", 20); n = len(asks)
        check('4a the newest chart comes by itself', await until(pg, built(new), 12), [n, len(asks)]); check('4b no error', not pg.errs, pg.errs); await c.close()
        # 5. the saved chart is up with Water color, and the site's newest has none and can't be drawn; the one after it can
        VIEW = "[sfcT.D.built, sfcT.chart().okAt, sfcT.layers.S.ov, document.querySelector('#buoyTable tbody').textContent]"
        c, pg = await phone(http_, chart(old)); await pg.evaluate(GONE); await pg.evaluate("(() => { const s = JSON.parse(localStorage.getItem('sfc.state')); s.ov = 'chl'; s.mode = 'temps'; localStorage.setItem('sfc.state', JSON.stringify(s)); })()"); mid, asks = now(1), []
        async def bad(r):
            asks.append(1); k = len(asks)
            if k == 1: await asyncio.sleep(3)
            await r.fulfill(status=200, content_type='application/json', body=broken(mid, chl=None) if k < 3 else chart(new, 3, **warmer()))
        await c.route(lambda u: 'data/app.json' in u, bad); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); first = await pg.evaluate(VIEW); await asyncio.sleep(4.5); a = await pg.evaluate(VIEW); await pg.evaluate(FAST); await pg.evaluate(TAP)
        said = await until(pg, "/Couldn’t reach the server/.test(document.querySelector('#toast').textContent)", 20); b = await pg.evaluate(VIEW)
        check('5a the saved chart stays, whole and not called checked', first[:3] == [old, 0, 'chl'] and len(first[3]) > 40 and a == first and b == first and said, [first, a, b, said]); check('5b and the next one comes by itself', await until(pg, built(new), 12), len(asks)); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
