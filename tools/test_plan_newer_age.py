"""When a newer forecast may keep a plan from being called old (requirement: the spec's "Tester faults found Dec 23, 2026", W1 and W2; the third review of Dec 24, 2026).
Only when it says about what the plan says: one that is higher, though not by enough to be news, leaves the plan its age and its Rebuild button, and so does a calm one on a plan
that is flagged as rough. And light wind that rises to light wind is not "rougher". The phone is test_plan_newer_judged.py's.
    python3 tools/run_gate.py --only test_plan_newer_age.py"""
import asyncio, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
import test_plan_newer_judged as J, test_plan_old_forecast as T
from test_plan_old_forecast import FIX, H, check
k = lambda n: (lambda t: n)
low, high = {'kn': k(11), 'g': k(12), 'ft': k(2)}, {'kn': k(15), 'g': k(20), 'ft': k(3)}   # 4 kn, 8 kn of gusts and 1 ft more: none of it news alone


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def made(before, day, now=FIX, later=0):
            f = J.Phone(now); f.f, f.m = before, before['kn']; await f.open(b)
            if later: f.signal = False; await f.wake(now + later * H, 1500)
            r = await f.plan(day); f.signal = True; return f, r
        async def then(f, after, later): f.f, f.m = after, after['kn']; await f.wake(FIX + later * H, 1800); return await f.look()

        async def s_higher():
            f, r = await made(low, '2026-12-13'); r = await then(f, high, 8)
            check("higher_the_plan_keeps_its_age", '8 hours old' in r['top'] and r['again'] == 1 and 'best bet' not in r['title'], r); t = ' '.join(x[0] for x in await f.tile()); check("higher_home_doesnt_call_it_the_best_bet", 'Best bet' not in t, t)
            x = await f.share(); check("higher_share_says_the_age", '8 hours old' in x, x[:500]); check("higher_no_errors", not f.errs, f.errs); await f.ctx.close()
            f, r = await made(low, '2026-12-13', later=9); check("higher_a_plan_made_on_an_old_forecast_says_so", '9 hours' in r['top'] and 'best bet' not in r['title'], r); r = await then(f, high, 10)
            check("higher_and_doesnt_turn_green", 'best bet' not in r['title'] and '10 hours' in r['top'] and r['again'] == 1, r); await f.ctx.close()
            f, r = await made(low, '2026-12-13'); r = await then(f, {'kn': k(12), 'g': k(13), 'ft': k(2)}, 8); check("higher_1_kn_isnt", 'hours old' not in r['top'] and not r['again'] and 'best bet' in r['title'], r); await f.ctx.close()

        async def s_calmer():
            f, r = await made({'kn': k(28), 'ft': k(9)}, '2026-12-13'); r = await then(f, {'kn': k(6)}, 8)
            check("calmer_a_flagged_plan_says_its_age_and_offers_a_new_one", 'Flags:' in r['top'] and '8 hours old' in r['all'] and r['again'] == 1, r)
            n0 = await f.pg.evaluate("sfcT.plan.stamp()"); await f.pg.locator('#planOut button', has_text='Rebuild this plan').click(); await f.made(n0); r = await f.look(); check("calmer_made_again_it_is_calm", 'Flags:' not in r['top'] and 'wind 6 kn' in r['top'], r); await f.ctx.close()

        async def s_small():   # over the small-boat limit at a stop only: flagged too
            f = J.Phone(); f.f, f.m = {'kn': k(7)}, k(17); await f.open(b); await f.small(); r0 = await f.plan('2026-12-13'); f.m = k(6); await f.wake(FIX + 8 * H, 1800); r = await f.look()
            check("small_a_stop_over_the_small_boat_limit_keeps_its_age", 'wind to 17 kn' in r0['all'] and ('wind to 17 kn' not in r['all'] or ('8 hours old' in r['all'] or '9 hours old' in r['all']) and r['again'] == 1), [r['title'], r['top'], r['gaps'], r['again']]); await f.ctx.close()

        async def s_light():
            f, r = await made({'kn': J.up(12, 18, 4)}, '2026-12-12'); r = await then(f, {'kn': k(10)}, 3); check("light_wind_and_a_lower_peak_isnt_rougher", J.AGAIN not in r['all'] and not r['again'], [r['top'], J.line(r)]); await f.ctx.close()
            f, r = await made({'kn': J.up(12, 18, 7)}, '2026-12-12'); r = await then(f, {'kn': lambda t: 18 if t.hour >= 12 else 12}, 3); check("light_a_rise_to_12_is", J.news(r) and '12 kn' in J.line(r), J.line(r)); await f.ctx.close()

        for name, job in (('higher', s_higher), ('calmer', s_calmer), ('small', s_small), ('light', s_light)):
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        await b.close()
    print(f"{T.passes} passed, {len(T.fails)} failed" + (f": {T.fails}" if T.fails else "")); sys.exit(1 if T.fails else 0)
if __name__ == '__main__': asyncio.run(main())
