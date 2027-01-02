"""Opening with a poor signal, where the saved chart, the site's answer, the retries and Refresh meet (Dec 28, 2026).
  - a Refresh that gets no answer doesn't stop the app from asking again by itself;
  - a saved chart that can't be drawn, with no signal: the catches and the areas are there all the same, and the site's chart comes by itself with the signal;
  - a Refresh tapped while the app is already trying again by itself, and gets the chart, doesn't say the server couldn't be reached;
  - a chart that can't be drawn is asked for less and less often, not every 30 seconds.
    python3 tools/run_gate.py --only test_open_refresh.py        (needs: cryptography)"""
import asyncio, datetime as dt, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import HOLD, OFF, SEEN, SWAP, asked, built, chart, check, done, now, phones, ready, reset, until
from test_open_again import PUT
FAST = "(() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 1500 : ms === 120000 ? 2000 : ms, ...a); })()"   # 30 seconds and 2 minutes pass faster here
TAP = "document.querySelector('[data-refresh]').click()"
KEEP = "async t => { const k = await caches.open('sfc-data'), u = new URL('data/app.json', document.baseURI).href; await k.put(u, new Response(t, { headers: { 'Content-Type': 'application/json' } })); }"

async def waits(pg, *ms):   # the app's own waits before it tries for the first chart again, shorter here
    async def f(r):
        js, n = re.subn(r'\[(30000|3e4), ?(120000|12e4), ?(600000|6e5)\]', str(list(ms)), await (await r.fetch()).text()); assert n == 1, n; await r.fulfill(body=js, content_type='text/javascript')
    await pg.route('**/app.js', f)


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        # 1. the saved chart is up, the site's answer is on its way, and a Refresh fails: the app still asks again by itself
        old, new = now(3), now(.2); c, pg = await phone(http_, chart(old)); await pg.add_init_script(FAST); HOLD['data/app.json'] = 3; OFF.add('data/app.json'); await pg.goto(http_, wait_until='commit'); up = await until(pg, ready, 8) and await until(pg, built(old), 1)
        await pg.evaluate(TAP); said = await until(pg, "/Couldn’t reach the server/.test(document.querySelector('#toast').textContent)", 20); n = len(asked('data/app.json')); HOLD.clear(); OFF.clear(); SWAP['data/app.json'] = chart(new)
        check('1a the newest chart comes by itself after a Refresh that failed', up and said and await until(pg, built(new), 12), [up, said, n, len(asked('data/app.json'))]); check('1b no error', not pg.errs, pg.errs); await c.close()
        # 2. the phone's chart is whole but can't be drawn, and there's no signal
        c, pg = await phone(http_, chart(old)); t = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:00.000Z')
        await pg.evaluate(PUT, [{'id': 'made1', 'v': 1, 't': t, 'lat': 33.2, 'lon': -117.5, 'src': 'map', 'species': 'Yellowtail', 'count': 1, 'kept': 'kept', 'size': None, 'bait': '', 'method': '', 'notes': '', 'photo': None, 'cond': {'live': False}}])
        bad = json.loads(chart(old)); bad['contFm'] = [{'label': 50, 'lines': None}]; await pg.evaluate(KEEP, json.dumps(bad)); await pg.add_init_script(FAST); OFF.add('data/app.json'); await pg.goto(http_, wait_until='commit')
        seen = await until(pg, "!!window.sfcT && /Yellowtail/.test(document.querySelector('#logList').textContent)", 20); area = await until(pg, "!!sfcT.mpaAtT", 5) and len(asked('data/mpa.json')) + await pg.evaluate("performance.getEntriesByType('resource').filter(e => /mpa\\.json/.test(e.name)).length")
        check('2a the catches and the protected areas are there', seen and area > 0, [seen, area]); OFF.clear(); SWAP['data/app.json'] = chart(new)
        check('2b the site’s chart comes by itself with the signal', await until(pg, built(new), 45) and await until(pg, ready, 5), await pg.evaluate("[document.body.dataset.ready, sfcT.D && sfcT.D.built]"))
        check('2c and the catches are still there', await pg.evaluate("/Yellowtail/.test(document.querySelector('#logList').textContent)")); await c.close()
        # 3. nothing came at first; the app tries again by itself and has the chart, the harbors are still on their way, and Refresh is tapped
        reset(); c = await ctx_(http_, sw='block'); pg = await c.new_page(); await waits(pg, 1500, 20000, 20000); OFF.update({'data/app.json', 'data/spots.json'}); await pg.goto(http_, wait_until='commit')
        lost = await until(pg, "/Today’s readings(?: and chart)? didn’t load[.]/.test((document.querySelector('#toast') || {}).textContent)", 20); OFF.clear(); HOLD['data/spots.json'] = 4; SEEN.clear(); end = asyncio.get_running_loop().time() + 15
        while not (asked('data/app.json') and asked('data/app.json')[0][2]) and asyncio.get_running_loop().time() < end: await asyncio.sleep(.05)
        await asyncio.sleep(.7); early = await pg.evaluate("!sfcT.D"); await pg.evaluate(TAP); up = await until(pg, ready, 15); told = await until(pg, "/Couldn’t reach the server|from the .* update/.test(document.querySelector('#toast').textContent)", 30); words = await pg.evaluate("document.querySelector('#toast').textContent")
        check('3 Refresh during the app’s own second try says what came', lost and early and up and told and 'reach the server' not in words, [lost, early, up, told, words]); await c.close()
        # 4. the site's chart can't be drawn: the second try after the first wait, the third only after the longer one
        reset(); c = await ctx_(http_, sw='block'); pg = await c.new_page(); await waits(pg, 1000, 20000, 20000); SWAP['data/app.json'] = json.dumps(bad).encode(); await pg.goto(http_, wait_until='commit'); again = await until(pg, "/Today’s readings(?: and chart)? didn’t load[.]/.test((document.querySelector('#toast') || {}).textContent)", 20)
        await asyncio.sleep(9); n = len(asked('data/app.json')); check('4 a chart that can’t be drawn is asked for less and less often', again and n == 2, [again, n]); await c.close()
        # 5. nothing but the plain chart is up (depths, coastline); a day's chart is on the phone by now, but the harbors don't come: a Refresh leaves what's up as it is
        deep = "sfcT.num.depthM(33.2, -117.6)"; reset(); c = await ctx_(http_, sw='block'); pg = await c.new_page(); OFF.add('data/app.json'); await pg.goto(http_, wait_until='commit'); had = await until(pg, f"!!window.sfcT && {deep} != null", 20) and await until(pg, "/Today’s readings(?: and chart)? didn’t load[.]/.test(document.querySelector('#toast').textContent)", 20)
        await pg.evaluate(KEEP, chart(old).decode()); OFF.update({'data/spots.json', 'data/chart.json'}); before = await pg.evaluate(deep); await pg.evaluate(TAP); await asyncio.sleep(4); after = await pg.evaluate(deep); check('5 the depths stay when a Refresh gets nowhere', had and before is not None and after == before, [had, before, after]); await c.close()
        # 6. the day's data was refused at first; then it's allowed, but its chart can't be drawn: not called new, and asked for again
        reset(); c = await ctx_(http_, sw='block'); pg = await c.new_page(); await waits(pg, 3000, 3000, 3000); no = [True]
        async def refuse(r): await (r.fulfill(status=402, body='') if no[0] else r.fallback())
        await pg.route('**/data/app.json', refuse); await pg.goto(http_, wait_until='commit'); up = await until(pg, ready, 20); await asyncio.sleep(1); no[0] = False; SWAP['data/app.json'] = json.dumps(bad).encode(); await pg.evaluate(TAP); told = await until(pg, "/Couldn’t|Updated/.test(document.querySelector('#toast').textContent)", 20); words = await pg.evaluate("document.querySelector('#toast').textContent"); half = await pg.evaluate("!!sfcT.D")
        SWAP['data/app.json'] = chart(new); check('6a a chart that can’t be drawn isn’t called new', up and told and 'Updated' not in words and not half, [up, told, words, half]); check('6b the next one comes by itself', await until(pg, built(new), 12)); await c.close()
        # 7. the same, but the app's next try gets no answer at all: it goes on asking
        reset(); c = await ctx_(http_, sw='block'); pg = await c.new_page(); await waits(pg, 3000, 3000, 3000); no = [True]; await pg.route('**/data/app.json', refuse); await pg.goto(http_, wait_until='commit'); up = await until(pg, ready, 20); await asyncio.sleep(1); no[0] = False; SWAP['data/app.json'] = json.dumps(bad).encode(); await pg.evaluate(TAP)
        told = await until(pg, "/Couldn’t|Updated/.test(document.querySelector('#toast').textContent)", 20); OFF.add('data/app.json'); n = len(asked('data/app.json')); end = asyncio.get_running_loop().time() + 15
        while len(asked('data/app.json')) == n and asyncio.get_running_loop().time() < end: await asyncio.sleep(.1)
        tried = len(asked('data/app.json')) > n; await asyncio.sleep(1.5); OFF.clear(); SWAP['data/app.json'] = chart(new); check('7 a try without an answer isn’t the last one', up and told and tried and await until(pg, built(new), 25), [up, told, tried, len(asked('data/app.json')) - n]); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
