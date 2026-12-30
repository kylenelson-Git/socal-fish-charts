"""More of what must stay right when the site's newest chart takes the place of the saved one (tools/test_open_swap.py has the rest):
  - a past day of the currents, or a day tapped while its file is still on the way, holds the newer chart back; answers for the past days that cross don't mix;
  - a plan made with no signal stops saying so; other water color counts as newer water;
  - a view chosen meanwhile stays; the Log book's spot match is worked out again; ↻ Refresh on a first visit doesn't promise a new version.
    python3 tools/run_gate.py --only test_open_days.py        (needs: cryptography)"""
import asyncio, base64, datetime as dt, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import CHART, HOLD, SAY, SWAP, WEB, built, chart, check, done, now, phones, ready, reset, until
from test_open_swap import warmer
from plan_steps import plan_form

LOOP = 'data/temp-loop/main/index.json'   # the saved days' list


def playback_days(today):
    # Keep Play available even when the fixture's saved days have aged out.
    grid = CHART['grid']
    days = []
    for ago in (2, 1):
        day = (today - dt.timedelta(days=ago)).isoformat()
        cells = bytes([100 + 10 * ago]) * (grid['nx'] * grid['ny'])
        temp = 't8:' + base64.b64encode(cells).decode()
        frame = json.dumps(dict(v=1, region='main', day=day, grid=grid, temp=temp,
                                brk=[], clear=74, note='Invented daily map')).encode()
        name = f"{day}.{hashlib.sha256(frame).hexdigest()[:16]}.json"
        SWAP[os.path.join(os.path.dirname(LOOP), name)] = frame
        days.append(dict(day=day, file=name, bytes=len(frame)))
    SWAP[LOOP] = json.dumps(dict(v=1, region='main', days=days, missing=[])).encode()


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        old, new = now(3), now(0.2); LOOK = 'sfcT.chart()'; OUT = "(document.querySelector('#planOut') || {}).textContent || ''"; NEWER = 'Newer water maps came in'
        nochl = json.loads(chart(old)); nochl.pop('chl'); d1 = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=8, days=4)).strftime('%Y-%m-%d'); lab = lambda d: dt.date.fromisoformat(d).strftime('%b ') + str(int(d[-2:]))
        # 12. a past day of the currents, and a day tapped while its file is on the way
        TAP = "document.querySelector('%s').click()"; histf = json.load(open(os.path.join(WEB, LOOP)))
        c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new, 2, **warmer()); HOLD['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8)
        await pg.evaluate("sfcT.home.go('map')"); await until(pg, "document.querySelector('#home').hidden", 5); await until(pg, 'sfcT.layers.ready()', 8); await pg.evaluate("(() => { if (sfcT.layers.S.mode === 'temps') document.querySelector('#btnTemps').click(); if (sfcT.layers.S.cur === 'off') document.querySelector('#btnCur').click(); })()"); await pg.evaluate("async () => { const h = await fetch('data/pastcur.json').then(r => r.json()); const d = new Date(h.grids[0].h[0] * 36e5 + 864e5).toLocaleDateString('en-CA', { timeZone: 'America/Los_Angeles' }); await sfcT.chart.past(); await sfcT.chart.pick('cur', d); return d; }")
        a = (await pg.evaluate(LOOK)).get('cur'); HOLD.clear(); await until(pg, "performance.getEntriesByType('resource').some(e => /data.app.json/.test(e.name) && e.responseEnd > 0)", 10); await asyncio.sleep(2.5); k = await pg.evaluate(LOOK); s = await pg.evaluate(SAY)
        check('12a a past day picked for the currents alone stays', a == 'past' and k.get('cur') == 'past' and s['built'] == old, [a, k, s['built']]); await pg.evaluate("sfcT.chart.pick('cur', null)"); check('12b and back at now the site’s chart takes its place', await until(pg, built(new), 5)); await c.close()
        c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new, 2, **warmer())
        today = await pg.evaluate("new Date().toLocaleDateString('en-CA', {timeZone:'America/Los_Angeles'})")
        playback_days(dt.date.fromisoformat(today))
        HOLD.update({'data/app.json': 3, LOOP: 6}); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 3)
        await pg.evaluate("sfcT.home.go('map')"); await until(pg, "document.querySelector('#home').hidden", 5); await pg.evaluate(TAP % '#tempsDay'); await asyncio.sleep(4.5); mid = (await pg.evaluate(SAY))['built']; HOLD.pop(LOOP, None); days = await until(pg, "(b => !!b && (b.click(), true))(document.querySelector('#wbShelf .dayPlay'))", 8)   # tapped in the same moment it's seen: the newer chart, let in once the list is here, draws the row again
        up = days and await until(pg, "sfcT.chart().day != null", 6); check('12c the days opened while their list is on the way hold the newer chart back, and Play then plays them', mid == old and up, [mid, days, up, (await pg.evaluate(SAY))['day'], await pg.evaluate(LOOK), old])
        check('12d and the new chart comes when it has played', (await pg.evaluate("(document.querySelector('#wbShelf .dayPlay').click(), sfcT.layers.day(null))") or True) and await until(pg, built(new), 5)); await c.close()

        # 13. two answers for the past days that cross: the one asked for with the chart before is not used
        c, pg = await phone(http_, chart(old)); await c.add_init_script("{ const f = window.fetch; let n = 0; window.fetch = function (u, ...a) { const r = f.call(this, u, ...a); return String(u).includes('temp-loop/main/index.json') && !n++ ? r.then(x => new Promise(ok => { window.__late = () => ok(x); })) : r; }; }")
        SWAP['data/app.json'] = chart(old); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await pg.evaluate("void sfcT.layers.day(1)"); await until(pg, '!!window.__late', 5); SWAP['data/app.json'] = chart(new); later = json.loads(json.dumps(histf)); later['days'] = later['days'][1:]; SWAP[LOOP] = json.dumps(later).encode()
        await pg.evaluate(TAP % '[data-refresh]'); await until(pg, built(new), 15); await pg.evaluate("void sfcT.layers.day(1)"); await until(pg, '!!sfcT.chart().hist', 5); await pg.evaluate('__late()'); await asyncio.sleep(.7); k = await pg.evaluate(LOOK)
        check('13a the days shown are the newer chart’s', k.get('hist') == [d['day'] for d in later['days']], k.get('hist')); await c.close()

        # 14. a plan made with no signal: with newer water it no longer says the phone is offline
        c, pg = await phone(http_, chart(old, stats={**CHART['stats'], 'fromSharp': d1})); await pg.evaluate("document.querySelector('[data-tab=\"plan\"]')?.click()"); await c.set_offline(True); await pg.reload(wait_until='commit'); await until(pg, ready, 15); await asyncio.sleep(1)
        await plan_form(pg); await pg.evaluate("sfcT.plan.fix({ chl: 0.5, cur: { u: .12, v: .12 }, wx: {} })"); n0 = await pg.evaluate('sfcT.plan.stamp()'); await pg.evaluate("document.querySelector('#planGo').click()"); await until(pg, f'sfcT.plan.stamp() > {n0}', 45); plan0 = await pg.evaluate(OUT)
        await c.set_offline(False); SWAP['data/app.json'] = chart(new, 2, chl={**CHART['chl'], 'cbrk': []}); await pg.evaluate(TAP % '[data-refresh]'); await until(pg, built(new), 15); await asyncio.sleep(1); plan1 = await pg.evaluate(OUT)
        check('14a a plan made offline stops saying so once newer water is in', 'Your phone is offline' in plan0 and 'Your phone is offline' not in plan1 and f'from {lab(d1)}' in plan1, re.findall('Water temperatures are from.{0,160}', plan0 + plan1)); check('14b water color counts as newer water too', NEWER in plan1, plan1[:300]); await c.close()

        # the same water in a newer chart, come while a past day (with its own breaks) is on the map: a plan has nothing newer to say
        c, pg = await phone(http_, chart(old)); await pg.evaluate("document.querySelector('[data-tab=\"plan\"]')?.click()"); await plan_form(pg); await pg.evaluate("sfcT.plan.fix({ chl: 0.5, cur: { u: .12, v: .12 }, wx: {} })"); n0 = await pg.evaluate('sfcT.plan.stamp()'); await pg.evaluate("document.querySelector('#planGo').click()"); made = await until(pg, f'sfcT.plan.stamp() > {n0}', 45)
        await pg.evaluate('sfcT.layers.day(1)'); up = await pg.evaluate('sfcT.chart().day'); SWAP['data/app.json'] = chart(new); await pg.evaluate(TAP % '[data-refresh]'); got = await until(pg, built(new), 15); await asyncio.sleep(1); plan1 = await pg.evaluate(OUT)
        check('14c a newer chart with the same water says nothing of newer water', made and up == 1 and got and NEWER not in plan1 and len(plan1) > 200, [made, up, got, NEWER in plan1]); await c.close()

        # 15. choosing a view gives up the saved Water color one; the Log book's spot match; ↻ Refresh on a first visit
        c, pg = await phone(http_, chart(old)); await pg.evaluate("t => { const s = JSON.parse(localStorage.getItem('sfc.state')); s.ov = 'chl'; s.mode = 'temps'; localStorage.setItem('sfc.state', JSON.stringify(s)); return caches.open('sfc-data').then(k => k.put(new URL('data/app.json', document.baseURI).href, new Response(t, { headers: { 'Content-Type': 'application/json' } }))); }", json.dumps(nochl))
        SWAP['data/app.json'] = chart(new); HOLD['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await pg.evaluate(TAP % '#ovPick [data-ov=temp]')
        await pg.evaluate("sfcT.as.mark({ id: 't1', name: 'Made-up spot', lat: 33.1, lon: -117.5, t: new Date().toISOString() }); sfcT.home.go('log')"); await until(pg, "!!document.querySelector('#hlog [data-lt=spots]')", 5); await pg.evaluate("document.querySelector('#hlog [data-lt=spots]').click()"); await until(pg, "!!document.querySelector('#hlogSm') && !/Working out/.test(document.querySelector('#hlogSm').textContent)", 5)
        await asyncio.sleep(2.5); await pg.evaluate("document.querySelector('#hlogSm').insertAdjacentHTML('beforeend', '<i id=oldmark></i>')"); HOLD.clear(); await until(pg, built(new), 15); await asyncio.sleep(.5); check('15c the Log book’s spot match is worked out again', await pg.evaluate("!!document.querySelector('#hlogSm') && !document.querySelector('#oldmark')")); z = await pg.evaluate('sfcT.layers.S.ov'); check('15a temperatures chosen meanwhile stay', z == 'temp', z); await c.close()
        reset(); SWAP['data/app.json'] = chart(new); c = await ctx_(tls); pg = await c.new_page(); await c.add_init_script("window.__said = []; addEventListener('DOMContentLoaded', () => new MutationObserver(() => __said.push(document.querySelector('#toast').textContent)).observe(document.querySelector('#toast'), { childList: true, characterData: true, subtree: true }))"); await pg.goto(tls, wait_until='commit'); await until(pg, ready, 10); HOLD['app.js'] = 8; await pg.evaluate(TAP % '[data-refresh]'); await until(pg, "__said.some(x => /newest version|Updated|from the|Couldn/.test(x))", 20); said = await pg.evaluate('__said')
        check('15b ↻ Refresh on a first visit doesn’t promise a new version', said and not any('newest version' in x for x in said), said); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
