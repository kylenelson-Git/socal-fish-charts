"""Opening with a poor signal, where the saved chart, the site's answer, the retries and Refresh meet (Dec 28, 2026).
  - a Refresh that gets no answer doesn't stop the app from asking again by itself;
  - a saved chart that can't be drawn, with no signal: the catches and the areas are there all the same, and the site's chart comes by itself with the signal.
    python3 tools/run_gate.py --only test_open_refresh.py        (needs: cryptography)"""
import asyncio, datetime as dt, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import HOLD, OFF, SWAP, asked, built, chart, check, done, now, phones, ready, until
from test_open_again import PUT
FAST = "(() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 1500 : ms === 120000 ? 2000 : ms, ...a); })()"   # 30 seconds and 2 minutes pass faster here
TAP = "document.querySelector('[data-refresh]').click()"
KEEP = "async t => { const k = await caches.open('sfc-data'), u = new URL('data/app.json', document.baseURI).href; await k.put(u, new Response(t, { headers: { 'Content-Type': 'application/json' } })); }"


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
    done()
if __name__ == '__main__': asyncio.run(main())
