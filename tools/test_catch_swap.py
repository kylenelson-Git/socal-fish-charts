"""A catch read from the chart kept on the phone, while the site's newest is on its way (with tools/test_catch_late.py):
  - a catch saved from the whole form before the buoys are in gets the newest chart's water too, also when they come long after that chart;
  - correcting the time of a catch that is only half read adds what it doesn't have yet;
  - a temperature from the older chart is put right also where that chart had no water color, and one put right stays so when an edit form was open meanwhile;
  - a form looked at and closed changes no saved catch;
  - a catch logged after the app gave up asking, or while a past day holds the newest chart back, gets the newest chart's temperature too;
  - Hide my stuff while Spot match waits for the tides: the spots stay hidden.
    python3 tools/run_gate.py --only test_catch_swap.py        (needs: cryptography)"""
import asyncio, datetime as dt, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_open_fast import HALF, HOLD, OFF, SWAP, asked, built, chart, check, done, phones, ready, until
from test_open_again import LOGS, PUT
from test_open_swap import warmer
from test_catch_late import AT, SOONER, kit


async def main():
    async with phones() as (http_, tls, ctx_, phone):
        old, new, cond, f, go, form, tap, FISH, T, half, brief, wet, FULL, fish = kit(http_, phone)
        # 4. the whole form, saved with the older chart's water before the buoys are in; they come 20 seconds after the newest chart
        c, pg, gate = await go(14); gate.set(); await pg.evaluate("navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"); HOLD['data/now.json'] = 36;   # (the newest chart comes after 14 seconds: with 6, GitHub's busy machine had the form filled in too late. the offline copy would answer for the buoys after 9 seconds; the currents' two files, one after the other, take as long as this)
        await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); a = await half(pg); await until(pg, built(new), 25); up = time.time(); got = await until(pg, FULL, 40); gone = round(time.time() - up); await asyncio.sleep(1.5); z = await pg.evaluate(LOGS)
        check('4 its temperature is the newest chart’s, and the buoys’ readings are in', cond(a).get('pend') is True and f(a) is not None and not wet(a) and got and gone > 15 and abs(f(z) - f(a) - 3) < .3, [f(a), f(z), gone, brief(a), brief(z)]); check('4 no errors', not pg.errs, pg.errs); await c.close()
        # 5. its time corrected by 20 minutes in a form opened while it was half read, and saved once the buoys are in
        c, pg, gate = await go(0); gate.set(); HOLD['data/now.json'] = 12; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); a = await half(pg); await pg.evaluate("id => void sfcT.v036.edit(id)", a[0]['id']); await asyncio.sleep(.9); await until(pg, FULL, 25)
        await pg.evaluate(SOONER); await asyncio.sleep(2); await tap(pg, '#lfSave'); await until(pg, f"{LOGS}.then(l => l[0].t !== {a[0]['t']!r})", 10); await asyncio.sleep(1); z = await pg.evaluate(LOGS)
        check('5 it has the time it was given, and all its readings', cond(a).get('pend') is True and not wet(a) and f(a) is not None and z[0]['t'] < a[0]['t'] and wet(z) and f(z) == f(a) and not cond(z).get('pend'), [brief(a), brief(z)]); check('5 no errors', not pg.errs, pg.errs); await c.close()
        # 6. as 4, where the phone's chart had no water color: the temperature is put right all the same
        c, pg = await phone(http_, chart(old, chl=None)); SWAP['data/app.json'] = chart(new, 3, **warmer()); HOLD['data/app.json'] = 14; HALF['data/app.json'] = 6; await pg.evaluate("navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"); HOLD['data/now.json'] = 25   # (14: as in 4)
        await pg.goto(http_, wait_until='commit'); await until(pg, ready, 3); a = await half(pg); await until(pg, built(new), 30); early = (await pg.evaluate(LOGS))[0]['cond'].get('pend'); got = await until(pg, FULL, 40); await asyncio.sleep(1.5); z = await pg.evaluate(LOGS)
        check('6 a chart without water color: the temperature is the newest chart’s, and the color is there', early is True and f(a) is not None and not cond(a).get('chl') and got and abs(f(z) - f(a) - 3) < .3 and bool(cond(z).get('chl')), [early, cond(a).get('chl'), cond(z).get('chl'), brief(a), brief(z)]); await c.close()
        # 7. an edit form open while the newest chart comes and puts the stored catch right; then its time is corrected
        c, pg, gate = await go(8); HALF['data/app.json'] = 6; gate.set(); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 3); a = await half(pg); await pg.evaluate("id => void sfcT.v036.edit(id)", a[0]['id']); await until(pg, "document.querySelector('#lfTitle').textContent === 'Edit catch'", 5); before = not await pg.evaluate(built(new))
        await until(pg, built(new), 20); await until(pg, f"{LOGS}.then(l => !l[0].cond.pend && Math.abs(l[0].cond.sst.f - {f(a) or 0} - 3) < .3)", 20); b = await pg.evaluate(LOGS); await pg.evaluate(SOONER); await asyncio.sleep(2); await tap(pg, '#lfSave'); await until(pg, f"{LOGS}.then(l => l[0].t !== {a[0]['t']!r})", 10); await asyncio.sleep(1); z = await pg.evaluate(LOGS)
        check('7 what was put right stays so', before and abs(f(b) - f(a) - 3) < .3 and z[0]['t'] < a[0]['t'] and f(z) == f(b), [before, brief(a), brief(b), brief(z)]); check('7 no errors', not pg.errs, pg.errs); await c.close()
        # 8. Hide my stuff while Spot match waits for the tides
        c, pg, gate = await go(0); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 8); await asyncio.sleep(1.5); one = {'v': 1, 'lat': AT[0], 'lon': AT[1], 'src': 'map', 'species': 'Yellowtail', 'count': 1, 'kept': 'kept', 'size': None, 'bait': '', 'method': '', 'notes': '', 'photo': None, 'cond': {'live': False}}
        await pg.evaluate(PUT, [{**one, 'id': f'made{i}', 't': (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=i + 1)).strftime('%Y-%m-%dT%H:%M:00.000Z')} for i in range(3)]); await pg.evaluate("void sfcT.catchPlace.reload()"); await asyncio.sleep(.6); n = gate.asked; await tap(pg, '[data-tab=log]')
        for _ in range(50):
            if gate.asked > n: break
            await asyncio.sleep(.1)   # (it is asking for the tides now)
        box = "document.querySelector('#logSpots').textContent.trim()"; first = await pg.evaluate(box); await tap(pg, '#hideBtn'); await pg.evaluate("window.__seen = []; new MutationObserver(() => __seen.push(document.querySelector('#logSpots').textContent.trim())).observe(document.querySelector('#logSpots'), { childList: true })")
        gate.set(); await asyncio.sleep(4); hid = ''.join(await pg.evaluate('__seen')) + await pg.evaluate(box);   # (not for a moment either)
        await tap(pg, '#hideBtn'); shown = await until(pg, f"/Spot match/.test({box}) && /trip|fish/i.test({box})", 8)
        check('8 the spots stay hidden, and come back when shown', gate.asked > n and first == '' and hid == '' and shown, [gate.asked - n, first[:80], hid[:200], (await pg.evaluate(box))[:200]]); check('8 no errors', not pg.errs, pg.errs); await c.close()
        # 9. a catch saved earlier with the same water; its form is opened, its time moved by half a minute, and closed without saving
        # A slow phone can still be editing when the old eight-second delay ends.
        # Send the first half on time so the worker will not fall back to its saved copy.
        # Release the rest when the form closes. The 90 s is a server backstop.
        c, pg, gate = await go(8); gate.set(); HALF['data/app.json'] = 90; await pg.goto(http_, wait_until='commit'); await until(pg, ready, 3)
        t = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M'); mine = {'id': 'made1', 'v': 1, 't': t + ':30.000Z', 'lat': AT[0], 'lon': AT[1], 'src': 'map', 'species': 'Yellowtail', 'count': 1, 'kept': 'kept', 'size': None, 'bait': '', 'method': '', 'notes': '', 'photo': None}
        await half(pg); e = (await pg.evaluate(LOGS))[0]; await pg.evaluate(PUT, [{**mine, 'cond': {k: v for k, v in e['cond'].items() if k != 'pend'}}]); await pg.evaluate("void sfcT.catchPlace.reload()"); await asyncio.sleep(.6); await pg.evaluate("void sfcT.v036.edit('made1')"); await until(pg, "document.querySelector('#lfTitle').textContent === 'Edit catch'", 5)
        await pg.evaluate("(() => { const t = document.querySelector('#lfTime'), d = new Date(Date.parse(t.value + 'Z') + 6e4); t.value = d.toISOString().slice(0, 16); t.dispatchEvent(new Event('change', { bubbles: true })); })()"); await asyncio.sleep(1); early = not await pg.evaluate(built(new)); await tap(pg, '#lfClose')
        if not await until(pg, "document.querySelector('#logForm').hidden", 5):
            raise AssertionError('the edit form did not close')
        HALF.pop('data/app.json')
        if not await until(pg, built(new), 15):
            raise AssertionError('the new chart did not arrive after closing the edit form')
        await asyncio.sleep(3); z = [x for x in await pg.evaluate(LOGS) if x['id'] == 'made1']
        check('9 a form that was only looked at changes no saved catch', early and f([e]) is not None and f(z) == f([e]), [early, brief([e]), brief(z)]); check('9 no errors', not pg.errs, pg.errs); await c.close()
        # 10. no signal: the app has asked three times and given up for now; a catch logged after that is put right all the same (30 seconds and 2 minutes pass faster here)
        c, pg, gate = await go(6); gate.set(); HOLD.clear(); OFF.add('data/app.json'); await pg.add_init_script("(() => { const later = window.setTimeout; window.setTimeout = (f, ms, ...a) => later(f, ms === 30000 ? 1500 : ms === 120000 ? 2000 : ms, ...a); })()")
        n = len(asked('data/app.json')); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 5); await asyncio.sleep(9); tries = len(asked('data/app.json')) - n; a = await half(pg); await until(pg, FULL, 20); OFF.discard('data/app.json'); await pg.evaluate("document.querySelector('[data-refresh]').click()")
        up = await until(pg, built(new), 15); await asyncio.sleep(2.5); z = await pg.evaluate(LOGS)
        check('10 its temperature is the newest chart’s', tries >= 3 and up and f(a) is not None and abs(f(z) - f(a) - 3) < .3, [tries, up, brief(a), brief(z)]); check('10 no errors', not pg.errs, pg.errs); await c.close()
        # 11. a past day is on the map and holds the newest chart back; a server that is behind answers a Refresh with the one that's up; then a catch is logged
        c, pg, gate = await go(4); gate.set(); await pg.goto(http_, wait_until='commit'); await until(pg, ready, 3); await pg.evaluate("sfcT.home.go('map')"); await until(pg, "document.querySelector('#home').hidden", 5); await pg.evaluate('sfcT.layers.day(2)'); day = (await pg.evaluate('sfcT.chart()'))['day']; await asyncio.sleep(6)
        SWAP['data/app.json'] = chart(old); HOLD.clear(); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await until(pg, 'sfcT.chart().okAt > 0', 10); await asyncio.sleep(1); k = await pg.evaluate('sfcT.chart()'); held = await pg.evaluate(built(old))
        check('11a the past day stays on the map', day == 2 and k['day'] == 2 and held, [day, k, held]); a = await half(pg); await until(pg, FULL, 20); await pg.evaluate('sfcT.layers.day(null)'); up = await until(pg, built(new), 6); await asyncio.sleep(2.5); z = await pg.evaluate(LOGS); k2 = await pg.evaluate('sfcT.chart()')
        check('11b the catch gets the newest chart’s temperature', up and f(a) is not None and abs(f(z) - f(a) - 3) < .3, [up, brief(a), brief(z)]); check('11c the last check’s time doesn’t go back', k2['okAt'] >= k['okAt'] > 0, [k, k2]); check('11 no errors', not pg.errs, pg.errs); await c.close()
        # 12. Refresh before anything shows starts a second opening, and that one fails while the first one's chart is up (20 seconds: with 9 the newest chart came before the form was saved on a busy machine)
        c, pg, gate = await go(20); gate.set(); await pg.evaluate("navigator.serviceWorker.getRegistrations().then(l => Promise.all(l.map(r => r.unregister()))).then(() => 1)"); ports = []
        async def harbors(r):
            ports.append(1); n = len(ports); await asyncio.sleep(1.5 if n == 1 else 3); await (r.continue_() if n == 1 else r.abort())
        await c.route(lambda u: 'data/spots.json' in u, harbors); await pg.goto(http_, wait_until='commit'); await until(pg, '!!window.sfcT && !sfcT.D', 5); await pg.evaluate("document.querySelector('[data-refresh]').click()")
        await until(pg, ready, 5); await asyncio.sleep(3); early = await pg.evaluate(built(old)); a = await half(pg); early = early and await pg.evaluate(built(old)); up = await until(pg, built(new), 40); await until(pg, FULL, 20); await asyncio.sleep(2.5); z = await pg.evaluate(LOGS)
        check('12 a catch logged after that gets the newest chart’s temperature', len(ports) >= 2 and early and up and f(a) is not None and abs(f(z) - f(a) - 3) < .3, [len(ports), early, up, brief(a), brief(z)]); await c.close()
    done()
if __name__ == '__main__': asyncio.run(main())
