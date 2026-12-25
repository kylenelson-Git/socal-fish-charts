"""The site's chart when the first answer was no good (with tools/test_open_fast.py, test_open_swap.py and test_open_days.py):
  - after a download that stopped, the next try has as long as the first; an older answer never takes the place of a newer saved chart;
  - after a failed opening, ↻ Refresh says Updated only when the site itself answered.
    python3 tools/run_gate.py --only test_open_again.py        (needs: cryptography)"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import HALF, HOLD, OFF, SAY, SWAP, built, chart, check, done, now, phones, ready, until
from test_open_swap import warmer


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        old, new = now(3), now(0.2); LOOK = 'sfcT.chart()'; TAP = "document.querySelector('%s').click()"
        # 16. after a download that stopped: the next try has as long as the first; an older answer never takes the place of a newer saved chart
        c, pg = await phone(http_, chart(old)); SWAP['data/app.json'] = chart(new); HALF['data/app.json'] = 200; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await asyncio.sleep(13); HALF['data/app.json'] = 5
        check('16a the next try gets through though it comes slowly', await until(pg, built(new), 45), (await pg.evaluate(SAY))['built']); HALF.clear(); await c.close()
        c, pg = await phone(http_, chart(new)); SWAP['data/app.json'] = chart(old, 2, **warmer()); HOLD['data/app.json'] = 2.5; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 2); await asyncio.sleep(4); s = await pg.evaluate(SAY); k = await pg.evaluate(LOOK)
        check('16b an older answer leaves the newer saved chart up, and doesn’t count as checked', s['built'] == new and k['okAt'] == 0, [s['built'], k]); await c.close()
        # the first load fails (no harbors), then ↻ Refresh with the chart still out of reach: it doesn't say Updated
        c, pg = await phone(http_, chart(old)); await c.add_init_script("window.__said = []; addEventListener('DOMContentLoaded', () => new MutationObserver(() => __said.push(document.querySelector('#toast').textContent)).observe(document.querySelector('#toast'), { childList: true, characterData: true, subtree: true })); { const f = window.fetch; window.fetch = function (u, ...a) { return String(u).includes('data/spots.json') && !window.__harbors ? Promise.reject(new TypeError('no')) : f.call(this, u, ...a); }; }")
        OFF.add('data/app.json'); await pg.goto(http_, wait_until='commit'); await until(pg, "__said.some(x => /Couldn.t load today/.test(x))", 12); await pg.evaluate("window.__harbors = 1, __said.length = 0"); await pg.evaluate(TAP % '[data-refresh]'); await until(pg, "__said.some(x => /Updated|Couldn.t reach/.test(x))", 25); said = await pg.evaluate('__said')
        check('16c ↻ Refresh after a failed opening says so when only the saved chart came', any('Couldn’t reach' in x for x in said) and not any('Updated' in x for x in said) and (await pg.evaluate(SAY))['built'] == old, said); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
