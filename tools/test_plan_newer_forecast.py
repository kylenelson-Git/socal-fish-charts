"""An open plan is judged on the newest forecast the phone holds (requirement: the spec's "Tester faults found Dec 23, 2026", W1 and W2; the review of Dec 24, finding 1).
When the saved harbor forecast or the wind map is newer than the plan's and rougher (test_plan_newer_judged.py has the rules),
the plan and Share say what got worse, Home says there is one, and they lose the "best bet" and the green, and the plan can be made again. When it is no rougher nothing changes, and nothing more is asked for.
The phone and its made-up Weather Service are test_plan_old_forecast.py's; the wind map can differ from the harbor's forecast here.
    python3 tools/run_gate.py --only test_plan_newer_forecast.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_newer_forecast.py)"""
import asyncio, datetime, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
import test_plan_old_forecast as T
from test_plan_old_forecast import BASE, FIX, H, check, iso
SHOTS = os.environ.get('TEST_SHOTS', '')   # a folder: pictures for a person to look at
AGAIN, HOME = 'rougher than when this plan was made', 'Rougher forecast now'   # the plan's and Share's words, and Home's, which have no number


class Phone(T.Phone):
    """mkn, mft: the wind map's own wind and seas (else kn + 1 and 2 ft); near (lat, lon, degrees): they hold only that near, 7 kn and 2 ft elsewhere. asked: what was asked for."""
    def __init__(s, now=FIX): super().__init__(now); s.mkn = s.mft = s.near = None; s.asked = []; s.byhour = None   # byhour: the harbor's wind by the hour in San Diego
    def n(s, part): return sum(part in u for u in s.asked)
    async def nws(s, r):
        u = r.request.url; s.asked.append(u)
        if not (s.byhour and s.signal and '/gridpoints/' in u): return await super().nws(r)
        t0 = s.now.replace(minute=0, second=0, microsecond=0) - 6 * H; ser = lambda f: {'values': [{'validTime': iso(t0 + i * H) + '/PT1H', 'value': f(((t0 + i * H).hour - 8) % 24)} for i in range(174)]}
        await r.fulfill(status=200, headers={'Access-Control-Allow-Origin': '*'}, json={'properties': {'updateTime': iso(s.now - H), 'windSpeed': ser(lambda h: s.byhour(h) * 1.852), 'windGust': ser(lambda h: s.byhour(h) * 1.852), 'windDirection': ser(lambda h: 290), 'waveHeight': ser(lambda h: .6), 'wavePeriod': ser(lambda h: 12)}})
    async def windmap(s, r):
        s.asked.append(r.request.url)
        if not s.signal or s.wind == 'fail': return await r.abort()
        w = await (await r.fetch()).json(); by = round((s.now - FIX) / H / 3) * 3 * H; mv = lambda t: iso(datetime.datetime.fromisoformat(t) + by); w['built'] = iso(s.now - .5 * H)
        kn, ft = s.kn + 1 if s.mkn is None else s.mkn, 2 if s.mft is None else s.mft
        for g in (w, w['far']):
            g['t'] = [mv(t) for t in g['t']]
            for k, v, calm in (('s', kn, 7), ('g', kn + 1, 8), ('w', ft * 2, 4)):
                g[k] = [''.join('!' if c == '!' else chr(35 + (v if s.near is None or max(abs(g['lat0'] + i // g['nx'] * g['res'] - s.near[0]), abs(g['lon0'] + i % g['nx'] * g['res'] - s.near[1])) <= s.near[2] else calm)) for i, c in enumerate(f)) for f in g[k]]
        await r.fulfill(status=200, json=w)
    async def all(s): return await s.look(), await s.home(), await s.share()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        # (hours on, the plan may say its currents have expired, as before: so its color isn't looked at here)
        calm = lambda r, t, x: 'best bet' in r['title'] and not r['again'] and AGAIN not in r['all'] + x and 'Best bet' in t and 'Rougher' not in t
        news = lambda r, t, x: 'best bet' not in (r['all'] + t + x).lower() and not r['good'] and r['again'] == 1 and AGAIN in r['all'] and AGAIN in x and HOME in t and not re.search(r'\d+ (kn|ft)\b', t)

        async def s_both():   # the harbor's forecast and the map both turn, 4 hours on
            f = await Phone().open(b); r = await f.plan('2026-12-12'); check("1_fresh_it_is_calm", 'best bet' in r['title'] and r['good'] and 'wind 6 kn' in r['top'], r)
            await f.pg.evaluate("document.querySelector('#hbar [data-bar=home]').click()"); await f.pg.wait_for_timeout(400); f.kn, f.ft, f.mft = 30, 9, 9; f.asked.clear()
            await f.wake(FIX + 4 * H, 1800); t = await f.text('#tiles [data-go="plan"]'); check("1_home_says_it_on_waking_beside_the_flag", 'best bet' not in t.lower() and 'Rough conditions flagged Rougher forecast now Plan Sat: Halibut' in t, t)
            check("1_and_nothing_of_it_is_cut_off", await f.pg.evaluate("[...document.querySelectorAll('#tiles [data-go=plan] .hl')].every(e => e.scrollWidth <= e.clientWidth + 1 && e.getBoundingClientRect().bottom <= e.closest('.htsub').getBoundingClientRect().bottom + 1)"))
            check("1_with_no_more_asked_for_than_before", f.n('/gridpoints/') == 1 and f.n('data/wind.json') == 1, f.asked)
            await f.pg.screenshot(path=SHOTS + 'plan-newer-home.png') if SHOTS else None
            await f.tap('#tiles [data-go="plan"]'); await f.pg.wait_for_timeout(500); r, t, x = await f.all(); await f.pg.screenshot(path=SHOTS + 'plan-newer-plan.png') if SHOTS else None; check("1_plan_home_and_share_all_say_it", news(r, t, x), [r, t, x])
            check("1_the_plan_flags_the_newer_numbers", 'Flags:' in r['top'] and 'wind to 30 kn' in r['top'] and 'seas to 9 ft' in r['top'] and '(from a newer forecast)' in r['top'], r['top'])
            check("1_and_says_what_it_was_made_on", 'off the harbor, wind to 30 kn (was 6), gusts to 36 kn (was 7), seas to 9 ft (was 2)' in r['all'] and re.search(r"at (its one place|both places|all \d places), wind to 31 kn \(was 7\)", r['all']), r['gaps'])
            check("1_each_stop_has_the_newer_forecast", r['with'] and r['all'].count('Forecast there') == len(re.findall(r"Forecast there: 31 kn(?:, seas to 9 ft[^()]*|, inside the bay, out of the swell) \(from a newer forecast, it was 7 kn", r['all'])), r['all'][:1800])
            check("1_share_has_the_newer_numbers_and_none_as_current", 'wind to 30 kn' in x and 'Available forecast' not in x and 'wind 6 kn' not in x, x)
            await f.wake(FIX + 5.5 * H, 1800); r, t, x = await f.all(); check("1_still_so_at_the_next_look", news(r, t, x), [r, t, x])
            n0 = await f.pg.evaluate("sfcT.plan.stamp()"); await f.pg.wait_for_timeout(700); await f.pg.locator('#planOut button', has_text='Rebuild this plan').click(); await f.made(n0); r = await f.look()
            check("1_made_again_it_is_a_plan_on_todays_wind", 'wind to 30 kn' in r['top'] and not r['again'] and AGAIN not in r['all'] and 'newer' not in r['all'], r); check("1_no_errors", not f.errs, f.errs); await f.ctx.close()

        async def s_one():   # only one of the two turns
            f = await Phone().open(b); await f.plan('2026-12-12'); f.kn, f.ft, f.mkn = 30, 9, 7; await f.wake(FIX + 3 * H, 1800); r, t, x = await f.all()
            check("1_only_the_harbors_forecast_turns", news(r, t, x) and 'wind to 30 kn (was 6)' in r['all'] and 'places, ' not in r['gaps'][0] and r['all'].count('Forecast there: 7 kn') == len(r['with']), [r, t]); await f.ctx.close()
            f = await Phone().open(b); await f.plan('2026-12-12'); f.mkn, f.mft = 26, 9; await f.wake(FIX + 3 * H, 1800); r, t, x = await f.all()
            check("1_only_the_wind_map_turns", news(r, t, x) and 'Flags:' in r['top'] and 'wind to 26 kn (was 7)' in r['all'] and 'wind to 26 kn' in x, [r, t]); await f.ctx.close()
            f = await Phone().open(b); r = await f.plan('2026-12-12', 40, fish='Yellowtail'); at = await f.pg.evaluate("sfcT.plan.last().spots"); far = len(at); f.mkn, f.mft, f.near = 26, 9, (at[-1]['lat'], at[-1]['lon'], .13); await f.wake(FIX + 3 * H, 1800); r, t, x = await f.all(); n = r['all'].count('(from a newer forecast, it was')
            check("1_only_some_stops_turn", n == 1 and far > 2 and r['all'].count('Forecast there: 7 kn') == far - 1 and news(r, t, x) and f'at 1 of its {far} places, wind to 26 kn (was 7)' in r['all'] and f"{at[-1]['n']}: wind to 26 kn" in x and 'A newer forecast is rougher at some of the places below. Off the harbor · wind 6 kn' in r['top'] and 'off the harbor, wind to' not in r['gaps'][0], [n, far, r, t]); check("1_no_errors_one", not f.errs, f.errs); await f.ctx.close()

        async def s_rise():   # rougher, under every flag level
            f = await Phone().open(b); await f.plan('2026-12-12'); f.kn = 13; await f.wake(FIX + 3 * H, 1800); r, t, x = await f.all()
            check("1_a_clear_rise_under_the_flag_levels_is_said", news(r, t, x) and 'Flags:' not in r['top'] and 'Newer forecast off the harbor: wind 13 kn' in r['top'] and '13 kn (was 6)' in x and 'flagged' not in t, [r, t, x])
            f.kn = 6; await f.wake(FIX + 4.5 * H, 1800); r, t, x = await f.all(); check("1_and_taken_back_when_the_forecast_calms_again", calm(r, t, x), [r, t]); await f.ctx.close()
            f = await Phone().open(b); await f.plan('2026-12-12'); f.ft = 4; await f.wake(FIX + 3 * H, 1800); r, t, x = await f.all(); check("1_two_feet_more_sea_is_said", news(r, t, x) and 'seas to 4 ft (was 2)' in r['all'], [r, t]); await f.ctx.close()

        async def s_hours():   # the same strongest wind, but from the morning on
            f = Phone(); f.byhour, f.mkn = (lambda h: 16 if h >= 13 else 7), 7; await f.open(b); r = await f.plan('2026-12-12'); check("1_calm_until_the_afternoon", 'Under 12 kn until about 1:00 PM' in r['top'] and 'best bet' in r['title'], r)
            await f.wake(FIX + 3 * H, 1800); r, t, x = await f.all(); check("1_the_same_hours_again_are_no_news", calm(r, t, x), [r, t])
            f.byhour = lambda h: 15 if h < 13 else 16; await f.wake(FIX + 4.5 * H, 1800); r, t, x = await f.all(); check("1_the_afternoons_wind_come_early_is_news", news(r, t, x) and '(was 1:00 PM)' in r['all'], [r, t]); await f.ctx.close()

        async def s_gap():   # a stop past the edge of the plan's wind map, which the newer map covers
            f = Phone(); f.wind = 'fail'; await f.open(b); r = await f.plan('2026-12-12'); check("1_no_wind_map_each_stop_is_without_a_forecast", r['without'] and any('No wind or seas forecast at' in g for g in r['gaps']), r); f.wind = 'ok'; f.mkn, f.mft = 7, 2; await f.wake(FIX + 2 * H, 1800); r = await f.look()
            check("1_a_calm_one_since_is_no_news", AGAIN not in r['all'] and not r['again'], r['gaps']); f.mkn, f.mft = 30, 9; await f.wake(FIX + 4 * H, 1800); r = await f.look(); check("1_a_rough_one_is_and_isnt_called_missing", AGAIN in r['all'] and r['with'] and not any('No wind or seas forecast at' in g for g in r['gaps']) and '30 kn' in r['all'], r); await f.ctx.close()

        async def s_none():   # no rougher: nothing changes
            for tag, kn, ft, mft in (('a_little_more', 10, 3, 3), ('the_same', 6, 2, 2), ('calmer', 3, 1, 1)):
                f = await Phone().open(b); await f.plan('2026-12-12'); f.kn, f.ft, f.mft = kn, ft, mft; await f.wake(FIX + 4 * H, 1800); r, t, x = await f.all(); check(f"1_{tag}_is_no_news", calm(r, t, x) and 'Flags' not in r['top'] and 'wind 6 kn' in r['top'], [r, t]); await f.ctx.close()
            f = await Phone().open(b); await f.plan('2026-12-12'); f.kn, f.ft, f.signal = 30, 9, False; await f.wake(FIX + 4 * H); r, t, x = await f.all(); check("1_without_a_signal_there_is_none", calm(r, t, x), [r, t]); await f.ctx.close()
            f = Phone(); f.kn, f.ft = 25, 9; await f.open(b); await f.plan('2026-12-12'); f.kn = 22; await f.wake(FIX + 3 * H, 1800); r = await f.look(); check("1_a_rough_plan_with_less_wind_now_is_as_it_was", 'wind to 25 kn' in r['top'] and not r['again'] and AGAIN not in r['all'], r)
            f.kn = 34; await f.wake(FIX + 5 * H, 1800); r = await f.look(); check("1_and_with_more_says_so", 'wind to 34 kn' in r['top'] and '(was 25)' in r['all'] and r['again'] == 1, r); await f.ctx.close()

        async def s_small():   # the small-boat limit is a flag level
            f = await Phone().open(b); await f.pg.evaluate("() => { const e = document.querySelector('#planSmall'); if (!e.checked) e.click(); }"); f.kn = 12; await f.wake(FIX + 1.1 * H, 1800); await f.plan('2026-12-12'); r = await f.look(); check("1_small_boat_inside_its_limit", 'Flags:' not in r['top'] and not r['again'], r)
            f.kn, f.mkn = 15, 13; await f.wake(FIX + 3 * H, 1800); r = await f.look(); t = await f.home(); check("1_small_boat_at_its_limit_now", 'Flags:' in r['top'] and 'small-boat limit' in r['top'] and '(was 12)' in r['all'] and 'best bet' not in (r['title'] + t).lower() and r['again'] == 1, [r, t]); await f.ctx.close()

        async def s_today():   # today's plan: only the hours left count, down to the last one
            f = await Phone().open(b); r = await f.plan('2026-12-11'); check("1_today_it_is_calm", 'best bet' in r['title'], r); f.kn, f.ft, f.mft = 30, 9, 9
            await f.wake(FIX + 3.3 * H, 1800); r, t, x = await f.all(); check("1_today_an_hour_before_dark_it_is_still_judged", news(r, t, x) and 'wind to 30 kn' in r['top'], [r, t])
            f.signal = False; await f.wake(FIX + 5 * H, 1500); r, t, x = await f.all(); check("1_today_after_dark_it_isnt_a_best_bet_again", 'best bet' not in (r['all'] + t).lower() and not r['good'], [r, t]); check("1_today_no_errors", not f.errs, f.errs); await f.ctx.close()

        async def s_hidden():   # a gale names no place until its details are opened, and a saved spot's forecast isn't shared
            f = await Phone().open(b); r = await f.plan('2026-12-12', 40, True); f.kn, f.ft, f.mft, f.gale = 30, 9, 9, True; await f.wake(FIX + 3 * H, 1800); seen = await f.text('#planOut')
            await f.pg.evaluate("document.querySelector('#planOut .planning-details').open = true"); r = await f.look(); names = r['with']; t = await f.home()
            check("1_under_a_gale_it_is_said_with_no_place_named", 'Gale Warning' in seen and AGAIN in seen and names and all(names) and not any(n in seen[seen.find(AGAIN):][:260] for n in names) and 'Gale Warning' in t and HOME in t, [names, seen[:900], t]); await f.ctx.close()
            f = await Phone().open(b, marks=[{'id': 'm1', 'name': 'My made up reef', 'lat': 33.452, 'lon': -117.712, 'type': 'kelp', 't': 1}]); r = await f.plan('2026-12-12', 15, fish='Calico bass'); f.kn, f.ft, f.mft = 30, 9, 9; await f.wake(FIX + 3 * H, 1800); r = await f.look(); x = await f.share()
            check("1_with_a_saved_spot_the_plan_says_it", 'My made up reef' in r['all'] and AGAIN in r['all'] and r['again'] == 1, r); check("1_and_share_says_it_with_no_numbers", AGAIN + ': wind, gusts, seas.' in x and not re.search(r"\(was|off the harbor|of its|\d places", x) and 'My made up reef' not in x, x); await f.ctx.close()

        async def s_mexico():   # Ensenada, whose forecast is the wind map's
            f = await Phone().open(b)
            await f.pg.evaluate("() => { const s = document.querySelector('#planPort'), o = [...s.options].find(o => /Ensenada/.test(o.textContent)); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }")
            r = await f.plan('2026-12-12', 25); check("1_ensenada_is_calm", r['title'] and 'wind 7 kn' in r['top'] and not r['again'], r); f.mkn, f.mft = 28, 9; await f.wake(FIX + 4 * H, 1800); r, t, x = await f.all()
            check("1_ensenada_follows_the_newer_map", news(r, t, x) and 'wind to 28 kn (was 7)' in r['all'] and 'Flags:' in r['top'], [r, t]); check("1_ensenada_no_errors", not f.errs, f.errs); await f.ctx.close()

        only = sys.argv[2:3]
        for name, job in (('both', s_both), ('one', s_one), ('rise', s_rise), ('hours', s_hours), ('gap', s_gap), ('none', s_none), ('small', s_small), ('today', s_today), ('hidden', s_hidden), ('mexico', s_mexico)):
            if only and name not in only: continue
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        await b.close()
    print(f"{T.passes} passed, {len(T.fails)} failed" + (f": {T.fails}" if T.fails else "")); sys.exit(1 if T.fails else 0)
if __name__ == '__main__': asyncio.run(main())
