"""Readings that come late to a catch never undo what was put right meanwhile (with tools/test_catch_swap.py, test_open_again.py and test_catch_saved.py):
  - a late tide leaves the temperature and water color read again from the site's newest chart, and an edit's readings, as they are;
  - a catch whose place was set in another open copy while it was being read gets that place's water, never the first one's;
  - an edit saved while the buoys are still on their way doesn't end the wait for them.
    python3 tools/run_gate.py --only test_catch_late.py        (needs: cryptography)"""
import asyncio, datetime as dt, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import HALF, HOLD, SAY, SWAP, built, chart, check, done, now, phones, ready, until
from test_open_again import LOGS, PUT
from test_open_swap import warmer
AT = (33.4, -118.6)
def tides():   # a made-up table: a high and a low every 6 hours
    t0 = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, hour=0, minute=0, second=0) - dt.timedelta(days=1); return {'predictions': [{'t': (t0 + dt.timedelta(hours=6 * i)).strftime('%Y-%m-%d %H:%M'), 'v': '5.0' if i % 2 else '1.0', 'type': 'H' if i % 2 else 'L'} for i in range(17)]}

SOONER = "(() => { const t = document.querySelector('#lfTime'), d = new Date(Date.parse(t.value + 'Z') - 12e5); t.value = d.toISOString().slice(0, 16); t.dispatchEvent(new Event('change', { bubbles: true })); })()"   # 20 minutes earlier


def kit(http_, phone):   # what each part uses, here and in test_catch_swap.py
    old, new = now(3), now(0.2); cond = lambda l: (l[0].get('cond') or {}) if l else {}; f = lambda l: (cond(l).get('sst') or {}).get('f')
    async def go(wait):   # opened with the saved chart up, every tide held until gate.set()
        c, pg = await phone(http_, chart(old)); gate = asyncio.Event(); SWAP['data/app.json'] = chart(new, 3, **warmer()) if wait else chart(old); HOLD['data/app.json'] = wait
        gate.asked = 0
        async def tide(r):
            gate.asked += 1
            try: await asyncio.wait_for(gate.wait(), 90); await r.fulfill(status=200, json=tides(), headers={'Access-Control-Allow-Origin': '*'})
            except Exception: pass
        await c.route(lambda u: 'product=predictions' in u, tide); return c, pg, gate
    async def form(pg): await pg.evaluate("a => sfcT.fastTap(...a)", list(AT)); assert await until(pg, "document.querySelector('#logForm').classList.contains('fast')", 20), 'the quick form did not open'; await asyncio.sleep(.9)   # (waited for: a fish tapped before it is open isn't saved)
    async def tap(pg, sel): await pg.evaluate("s => document.querySelector(s).click()", sel)
    async def fish(pg):   # one tap that counts: the form lets taps go until 0.6 s after it is drawn, and on a slow machine that is later than the 0.9 s above (1 of 80 on Dec 29: nothing saved, the form still open). As a person would: once more, only while the quick form is still open
        for _ in range(8):
            if not await pg.evaluate("s => { const f = document.querySelector('#logForm'), open = !f.hidden && f.classList.contains('fast'); if (open) document.querySelector(s).click(); return open; }", FISH): return
            await until(pg, "document.querySelector('#logForm').hidden", 1)
    FISH = '#lfSpecies button[data-s=Yellowtail]'; T = "a => sfcT.temp(...a)"
    async def half(pg):
        await form(pg); quick = await until(pg, "document.querySelector('#logForm').classList.contains('fast')", 20); await asyncio.sleep(.6); await tap(pg, '#lfMore'); whole = await until(pg, "!document.querySelector('#logForm').classList.contains('fast') && /\\d°/.test(document.querySelector('#lfCond').innerText)", 12); await asyncio.sleep(.6)   # (20: on GitHub's busy machine the quick form once opened after 3 seconds; "More" was tapped too early, and the fish then saved through the quick form)
        assert quick and whole, f'the form did not open in time: quick {quick}, whole {whole}'   # (a late form is said as that, never as a wrong catch)
        await tap(pg, FISH); await tap(pg, '#lfSave'); await until(pg, f"{LOGS}.then(l => l.length === 1)", 5); return await pg.evaluate(LOGS)
    brief = lambda l: [l[0]['t'], {k: cond(l).get(k) for k in ('pend', 'sst', 'cur', 'waves', 'wind', 'buoy')}]
    WET = ('waves', 'wind', 'buoy'); wet = lambda l: any(k in cond(l) for k in WET); FULL = f"{LOGS}.then(l => !l[0].cond.pend && {list(WET)}.some(k => l[0].cond[k]))"
    return old, new, cond, f, go, form, tap, FISH, T, half, brief, wet, FULL, fish


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        old, new, cond, f, go, form, tap, FISH, T, half, brief, wet, FULL, fish = kit(http_, phone)
        # 1. saved with the older chart's water, put right when the newest came, and then the tide arrives
        c, pg, gate = await go(8); HALF['data/app.json'] = 6; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 3); a = await half(pg)
        await until(pg, built(new), 20); await until(pg, f"{LOGS}.then(l => Math.abs(l[0].cond.sst.f - {f(a) or 0} - 3) < .3)", 8); b = await pg.evaluate(LOGS); gate.set(); got = await until(pg, f"{LOGS}.then(l => !!l[0].cond.tide)", 12); await asyncio.sleep(1); z = await pg.evaluate(LOGS)
        check('1a the temperature was put right before the tide came', f(a) is not None and abs(f(b) - f(a) - 3) < .3 and not cond(b).get('tide'), [f(a), f(b), cond(b).get('tide')])
        check('1b the late tide is added, and the temperature stays right', got and f(z) == f(b), [got, f(b), f(z)])
        check('1c nothing else changed', {k: v for k, v in cond(z).items() if k != 'tide'} == cond(b), [cond(b), cond(z)]); check('1d no errors', not pg.errs, pg.errs); await c.close()
        # 2. another open copy puts the catch somewhere else while this one is reading
        c, pg, gate = await go(0); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await asyncio.sleep(1.5); t0 = await pg.evaluate(T, list(AT)); far = None
        for p in ((32.6, -117.9), (32.3, -118.2), (33.9, -119.6), (31.9, -117.4), (34.0, -120.2)):
            t = await pg.evaluate(T, list(p))
            if t is not None and abs(t - t0) > .5: far = p; break
        await form(pg); await fish(pg); await until(pg, f"{LOGS}.then(l => l.length === 1)", 3); await asyncio.sleep(1); e = (await pg.evaluate(LOGS))[0]; mid = e['cond'].get('pend'); await pg.evaluate(PUT, [{**e, 'lat': far[0], 'lon': far[1], 'src': 'gps'}])
        await until(pg, f"{LOGS}.then(l => !l[0].cond.pend)", 20); z = await pg.evaluate(LOGS); t = await pg.evaluate(T, list(far)); check('2 it gets the water of the place it has', mid is True and (z[0]['lat'], z[0]['lon']) == far and f(z) is not None and abs(f(z) - t) < .06, [mid, far, t0, t, z[0]]); await c.close()
        # 3. a note added while the buoys are on their way
        c, pg, gate = await go(0); gate.set(); await pg.evaluate("navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"); HOLD['data/now.json'] = 25;   # (25, and no offline copy to answer sooner: a slow machine needs the time)
        await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await form(pg); await fish(pg); await until(pg, f"{LOGS}.then(l => l.length === 1)", 10); assert await until(pg, "document.querySelector('#svDetails').checkVisibility()", 20), 'no card for the saved catch'; await asyncio.sleep(.9); await tap(pg, '#svDetails')   # (the card comes a moment after the catch is saved, and takes no tap at first: a slow machine tapped too soon, Dec 29)
        assert await until(pg, "document.querySelector('#lfNotes').checkVisibility()", 10), 'Details did not open the catch'
        await pg.fill('#lfNotes', 'on the kelp'); await tap(pg, '#lfSave'); await until(pg, f"{LOGS}.then(l => l[0].notes === 'on the kelp')", 6); a = await pg.evaluate(LOGS); await until(pg, f"{LOGS}.then(l => !l[0].cond.pend && ['waves', 'wind', 'buoy'].some(k => l[0].cond[k]))", 40); z = await pg.evaluate(LOGS); late = any(k in cond(a) for k in ('waves', 'wind', 'buoy'))
        check('3 the note is kept and the buoys’ readings still come', not late and len(z) == 1 and z[0]['notes'] == 'on the kelp' and not cond(z).get('pend') and f(z) is not None and any(k in cond(z) for k in ('waves', 'wind', 'buoy')), [late, z]); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
