"""How an open plan is judged on a newer forecast (requirement: the spec's "Tester faults found Dec 23, 2026", W1 and W2; the second review of Dec 24, 2026).
Its own hours that are left, at the harbor and at every stop, hour by hour: a flag that wasn't there, wind 5 kn more in any hour, gusts 10 kn or seas 2 ft more, or 12 kn of wind two
hours sooner is news. The plan and Share name what got worse (Home: test_plan_newer_home.py). News doesn't come and go on 1 kn, and a newer forecast that is no
worse keeps the plan from being called old. The phone and its made-up Weather Service are test_plan_newer_forecast.py's.
    python3 tools/run_gate.py --only test_plan_newer_judged.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_newer_judged.py)"""
import asyncio, datetime, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
import test_plan_newer_forecast as N, test_plan_old_forecast as T
from test_plan_old_forecast import BASE, FIX, H, check, iso
AGAIN, NOW = 'rougher than when this plan was made', 'Rougher forecast now'
PT = datetime.timezone(-8 * H)
LINES = "[...document.querySelectorAll('#tiles [data-go=plan] .hl')].map(e => { const r = e.getBoundingClientRect(), t = e.closest('.htile').getBoundingClientRect(), b = e.closest('.htsub').getBoundingClientRect(); return [e.innerText, r.height > 14 && r.bottom <= b.bottom + 1 && r.bottom <= t.bottom + 1 && e.scrollWidth <= e.clientWidth + 1]; })"
up = lambda h0, hi, lo=7: (lambda t: hi if t.hour >= h0 else lo)   # hi from that hour in San Diego on


class Phone(N.Phone):
    """f: the harbor's forecast by the hour: kn, g, ft, per -> function(San Diego time), None for an hour it leaves out. m: the wind map's wind the same way."""
    def __init__(s, now=FIX): super().__init__(now); s.f = {}; s.m = None
    async def nws(s, r):
        u = r.request.url
        if not (s.f and s.signal and '/gridpoints/' in u): return await super().nws(r)
        s.asked.append(u); t0 = s.now.replace(minute=0, second=0, microsecond=0) - 6 * H; d = {'kn': lambda t: 7, 'ft': lambda t: 2, 'per': lambda t: 12, **s.f}; d.setdefault('g', d['kn'])
        ser = lambda k, by=1: {'values': [{'validTime': iso(t) + '/PT1H', 'value': v * by} for t in (t0 + i * H for i in range(174)) for v in [d[k](t.astimezone(PT))] if v is not None]}
        await r.fulfill(status=200, headers={'Access-Control-Allow-Origin': '*'}, json={'properties': {'updateTime': iso(s.now - H), 'windSpeed': ser('kn', 1.852), 'windGust': ser('g', 1.852), 'windDirection': {'values': [{'validTime': iso(t0) + '/P7D', 'value': 290}]}, 'waveHeight': ser('ft', 1 / 3.28084), 'wavePeriod': ser('per')}})
    async def windmap(s, r):
        if not (s.m and s.signal) or s.wind == 'fail': return await super().windmap(r)
        s.asked.append(r.request.url); w = await (await r.fetch()).json(); by = round((s.now - FIX) / H / 3) * 3 * H; w['built'] = iso(s.now - .5 * H)
        for g in (w, w['far']):
            ts = [datetime.datetime.fromisoformat(t) + by for t in g['t']]; g['t'] = [iso(t) for t in ts]
            for k, v in (('s', lambda t: s.m(t)), ('g', lambda t: s.m(t) + 1), ('w', lambda t: 4)): g[k] = [''.join('!' if c == '!' else chr(35 + v(ts[j].astimezone(PT))) for c in f) for j, f in enumerate(g[k])]
        await r.fulfill(status=200, json=w)
    async def small(s): await s.go('plan'); await s.tap('.hpgtabs [data-pt="trip"]'); await s.pg.evaluate("() => { const e = document.querySelector('#planSmall'); if (!e.checked) e.click(); }")
    async def tile(s): await s.pg.evaluate("document.querySelector('#hbar [data-bar=home]').click()"); await s.pg.wait_for_timeout(500); return await s.pg.evaluate(LINES)


news = lambda r: AGAIN in r['all'] and r['again'] == 1 and 'best bet' not in r['title'] and not r['good']
line = lambda r: next((g for g in r['gaps'] if AGAIN in g), '')


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def two(before, after, day='2026-12-12', now=FIX, later=3, small=False, m=(lambda t: 7), m2=None):   # a plan made on one forecast, looked at on the next
            f = Phone(now); f.f, f.m = before, m; await f.open(b)
            if small: await f.small()
            r0 = await f.plan(day); f.f, f.m = after, m2 or m; await f.wake(now + later * H, 1800); return f, r0, await f.look()

        async def s_words():   # what got worse is named, and only that
            k = lambda n: (lambda t: n)
            f, _, r = await two({'kn': k(8), 'g': k(10)}, {'kn': k(9), 'g': k(34)}); x = await f.share(); check("words_gusts", news(r) and 'off the harbor, gusts to 34 kn (was 10)' in line(r) and 'wind to' not in line(r) and 'gusts to 34 kn (was 10)' in x, [line(r), x[:500]]); await f.ctx.close()
            f, _, r = await two({'kn': k(8), 'ft': k(4)}, {'kn': k(8), 'ft': k(4), 'per': k(5)}); x = await f.share(); check("words_steep_seas", news(r) and 'short, steep seas, 4 ft at 5 s' in line(r) and 'wind' not in line(r) and 'short, steep seas, 4 ft at 5 s' in x, [line(r), x[:500]]); await f.ctx.close()
            f, _, r = await two({'kn': k(17), 'g': k(24)}, {'kn': k(20), 'g': k(45)}); check("words_a_flagged_plan_with_more_gusts", news(r) and 'gusts to 45 kn (was 24)' in line(r) and 'wind to 20 kn (was 17)' in line(r), line(r)); await f.ctx.close()
            f, _, r = await two({'kn': k(8)}, {'kn': k(8), 'ft': k(5)}); check("words_seas", news(r) and 'off the harbor, seas to 5 ft (was 2).' in line(r) and 'wind' not in line(r), line(r)); await f.ctx.close()
            f, _, r = await two({'kn': k(8), 'g': k(9)}, {'kn': k(8), 'g': lambda t: 40 if (t.day, t.hour) == (12, 13) else 9}); check("words_one_hour_of_gusts", news(r) and 'gusts to 40 kn (was 9)' in line(r), line(r)); await f.ctx.close()

        async def s_hours():   # hour by hour, and only the hours left
            f, r0, r = await two({'kn': up(15, 17)}, {'kn': up(11, 17)}); x = await f.share()
            check("hours_the_wind_comes_sooner", 'until about 3:00 PM' in r0['top'] and news(r) and 'wind at 12 kn from about 11:00 AM (was 3:00 PM)' in line(r) and 'from about 11:00 AM' in x, [r0['top'], line(r)]); await f.ctx.close()
            f, r0, r = await two({'kn': up(15, 17)}, {'kn': up(14, 17, 8)}); check("hours_one_hour_sooner_is_still_a_rise_in_that_hour", news(r) and 'wind 17 kn at about 2:00 PM (was 7)' in line(r), line(r)); await f.ctx.close()
            f, r0, r = await two({'kn': up(13, 16)}, {'kn': lambda t: 16}, small=True); t = ' '.join(x[0] for x in await f.tile()); check("hours_small_boat_over_its_limit_from_the_start", 'under 12 kn until about 1:00 PM' in r0['top'] and news(r) and '(was 1:00 PM)' in line(r) and 'Best bet' not in t and NOW in t, [r0['top'], line(r), t]); await f.ctx.close()
            f, r0, r = await two({'kn': lambda t: 7}, {'kn': lambda t: 7}, m=up(15, 17), m2=up(9, 17)); check("hours_the_same_at_the_stops", news(r) and re.search(r'at (its one place|both places|all \d places), wind at 12 kn from about', line(r)) and 'off the harbor' not in line(r), line(r)); await f.ctx.close()
            early = datetime.datetime(2026, 12, 11, 14, 15, tzinfo=datetime.timezone.utc)   # 6:15 AM in San Diego
            f, r0, r = await two({'kn': lambda t: 14 if t.hour < 10 else 5}, {'kn': lambda t: 18}, day='2026-12-11', now=early, later=5); check("hours_past_ones_of_the_plan_dont_hide_a_rise", '14 kn' in r0['top'] and news(r) and 'wind to 18 kn (was 5)' in line(r), [r0['top'], line(r)]); await f.ctx.close()
            f, r0, r = await two({'kn': lambda t: 6}, {'kn': lambda t: 30 if t.hour < 11 else 6}, day='2026-12-11', now=early, later=5); check("hours_past_ones_of_the_newer_forecast_dont_count", 'best bet' in r['title'] and AGAIN not in r['all'] and not r['again'], [r0['title'], r['title'], line(r)]); await f.ctx.close()

        async def s_steady():   # the news doesn't come and go on 1 kn
            for tag, small, was, turns, calm in (('a_rise', False, 10, (15, 14, 15, 14), 11), ('a_limit', True, 14, (15, 14, 15, 14), 11)):
                f = Phone(); f.f = {'kn': lambda t: was}; f.m = lambda t: 7; await f.open(b)
                if small: await f.small()
                r = await f.plan('2026-12-12'); out = [AGAIN in r['all']]
                for i, kn in enumerate(turns): f.f = {'kn': lambda t, kn=kn: kn}; await f.wake(FIX + 1.1 * (i + 1) * H, 1500); r = await f.look(); out.append((kn, news(r)))
                check(f"steady_{tag}_stays_said", out == [False] + [(kn, True) for kn in turns], out)
                f.f = {'kn': lambda t: calm}; await f.wake(FIX + 5.7 * H, 1500); r = await f.look(); check(f"steady_{tag}_is_over_when_clearly_calmer", AGAIN not in r['all'] and not r['again'], [r['title'], line(r)])
                await f.ctx.close()
            f, _, r = await two({'kn': lambda t: 14}, {'kn': lambda t: 15}, small=True); f.f = {'kn': lambda t: 14}; await f.wake(FIX + 4.2 * H, 1500); n0 = await f.pg.evaluate("sfcT.plan.stamp()"); await f.pg.locator('#planOut button', has_text='Rebuild this plan').click(); await f.made(n0); r = await f.look(); check("steady_until_the_plan_is_rebuilt", AGAIN not in r['all'] and not r['again'], r['gaps']); await f.ctx.close()

        async def s_age():   # a newer forecast that is no worse keeps the plan from being called old
            old = lambda r: re.search(r"hours old|outdated", r['top'] + ' '.join(r['gaps']) + ' '.join(re.findall(r"the wind map’s, \d+ hours old", r['all'])))
            f, _, r = await two({'kn': lambda t: 7}, {'kn': lambda t: 8}, later=7); l = await f.tile(); check("age_a_newer_calm_one_is_held", not old(r) and 'best bet' in r['title'] and not r['again'] and 'Best bet' in l[0][0], [r, l]); f.signal = False
            await f.tap('#tiles [data-go="plan"]'); await f.wake(FIX + 11 * H); r = await f.look(); check("age_and_isnt_old_until_that_one_is", not old(r), r); await f.wake(FIX + 15 * H); r = await f.look(); check("age_then_it_says_that_ones_age", 'is 8 hours old' in r['top'] and '15 hours' not in r['all'], r['top']); await f.ctx.close()
            gone = {'kn': lambda t: None if t.day == 12 else 7}
            f, _, r = await two({'kn': lambda t: 7}, gone, later=7); check("age_the_wind_map_can_be_the_newer_one", not old(r) and AGAIN not in r['all'], r['top']); await f.ctx.close()
            f = Phone(); f.f, f.m = {'kn': lambda t: 7}, (lambda t: 7); await f.open(b); await f.plan('2026-12-12'); f.f, f.wind = gone, 'fail'; await f.wake(FIX + 7 * H, 1800); r = await f.look(); check("age_one_without_the_plans_day_doesnt_count", old(r) and '7 hours old' in r['top'] and AGAIN not in r['all'], r['top']); await f.ctx.close()
            f, _, r = await two({'kn': lambda t: 7}, {'kn': lambda t: None if (t.day, t.hour < 10) == (12, True) else 24}, later=7); check("age_one_with_half_the_day_still_warns", news(r) and 'wind to 24 kn (was 7)' in line(r), [r['top'], line(r)]); await f.ctx.close()

        only = sys.argv[2:3]
        for name, job in (('words', s_words), ('hours', s_hours), ('steady', s_steady), ('age', s_age)):
            if only and name not in only: continue
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        await b.close()
    print(f"{T.passes} passed, {len(T.fails)} failed" + (f": {T.fails}" if T.fails else "")); sys.exit(1 if T.fails else 0)
if __name__ == '__main__': asyncio.run(main())
