"""How old a forecast is, on every screen (requirement: release 0.36.82, readings 1, 2, 5, 6 and 8; Dec 25, 2026).
1. a Weather Service forecast is as old as when it was issued, never as its download: over 12 h Home's Wind and Plan's Wind card say so, over 18 h neither shows it as the
   wind now, the Trip Plan says its age and nothing is a best bet. When the Weather Service itself is late nobody is told to tap for a new one
2. an issue time over an hour ahead, or none, is not known: never shown as the wind now, no best bet
5. with the phone's storage full every place reads the newest forecast, and a trip from another port doesn't take it away
6. Plan's Wind card: a blow of one hour is in its bar and in "Strongest", whichever hour it is
8. a phone clock that ran ahead asks again once it's right; a new harbor's strip never shows the last harbor's wind; no answer in 20 s is no answer
The Weather Service and the wind map are made up; the phone is test_plan_old_forecast.py's.
    python3 tools/run_gate.py --only test_forecast_age.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_forecast_age.py [address] [part ...])"""
import asyncio, copy, datetime, re, sys, time
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
import test_plan_old_forecast as T
from test_plan_old_forecast import FIX, H, check, iso
PT = datetime.timezone(-8 * H)
CELL = """n => { const c = [...document.querySelectorAll('#line .hcell')].find(x => x.querySelector('.hlab').textContent === n); return c ? { val: c.querySelector('.hval').innerText.replace(/\\s+/g, ' ').trim(), sub: [...c.querySelectorAll('.hsub')].map(e => e.innerText.replace(/\\s+/g, ' ').trim()), old: !!c.querySelector('.hsub.old') } : null; }"""


class Phone(T.Phone):
    """issued: the forecast's own time (a moment, None for none, or what the answer says word for word). kn: a number, or a function of San Diego's time. late: requests with this in them are never answered."""
    def __init__(s, now=FIX, issued=None, age=None): super().__init__(now); s.issued = now - age * H if age is not None else issued; s.late, s.asked, s.hung, s.gone = None, [], [], None
    async def nws(s, r):
        u = r.request.url; s.asked.append(u)
        if s.late and s.late in u: s.hung.append(r); return
        if s.gone and s.gone in u: return await r.fulfill(status=404, json={'title': 'Not Found', 'status': 404}, headers={'Access-Control-Allow-Origin': '*'})
        if s.signal and '/zones/coastal/' in u: return await r.fulfill(json={'properties': {'updated': iso(s.now - H), 'periods': [{'name': 'Tonight', 'detailedForecast': 'W wind 5 kt.'}] * 4}}, headers={'Access-Control-Allow-Origin': '*'})
        if not s.signal or '/gridpoints/' not in u: return await super().nws(r)
        t0 = s.now.replace(minute=0, second=0, microsecond=0) - 6 * H; kn = s.kn if callable(s.kn) else (lambda t: s.kn)
        ser = lambda f: {'values': [{'validTime': iso(t0 + i * H) + '/PT1H', 'value': f((t0 + i * H).astimezone(PT))} for i in range(174)]}
        await r.fulfill(json={'properties': {'updateTime': iso(s.issued) if isinstance(s.issued, datetime.datetime) else s.issued, 'windSpeed': ser(lambda t: kn(t) * 1.852), 'windGust': ser(lambda t: kn(t) * 1.852), 'windDirection': ser(lambda t: 290),
            'waveHeight': ser(lambda t: s.ft / 3.28084), 'wavePeriod': ser(lambda t: 12)}}, headers={'Access-Control-Allow-Origin': '*'})
    async def windmap(s, r):
        s.asked.append(r.request.url)
        if s.late and s.late in r.request.url: s.hung.append(r); return
        m = copy.copy(s); m.kn = 6 if callable(s.kn) else s.kn; await T.Phone.windmap(m, r)
    def n(s, part): return sum(part in u for u in s.asked)
    async def bar(s, to): await s.pg.evaluate("t => document.querySelector(`#hbar [data-bar=${t}]`).click()", to); await s.pg.wait_for_timeout(500)
    async def screens(s):   # Home's line and next days, and Plan's Wind card
        await s.bar('home'); w = await s.pg.evaluate(CELL, 'Wind'); said = await s.pg.evaluate("document.querySelector('#line').getAttribute('aria-label')"); near = await s.text('#nextDays tr[data-row=near]')
        await s.go('plan'); await s.tap('.hpgtabs [data-pt="today"]'); await s.pg.wait_for_timeout(400); c = await s.text('[data-card="wind"]'); return {'wind': w, 'said': said, 'near': near, 'card': c}
    async def trip(s, day='2026-12-12'): r = await s.plan(day); t = await s.home(); return r, t
    async def port(s, i): await s.pg.evaluate("i => { const e = document.querySelector('#port'); e.value = i; e.dispatchEvent(new Event('change', { bubbles: true })); }", str(i)); await s.pg.wait_for_timeout(500)
    async def until(s, js, ms=6000): return await patient.until(s.pg, js, ms)
KN = r"\b\d+ (kn|KN)\b"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def s_issued():   # 1
            f = await Phone(age=8).open(b); d = await f.screens(); check("1_8_h_old_nobody_says_an_age", d['wind']['val'] == 'WNW 6 KN' and d['wind']['sub'] == ['Forecast'] and ' old' not in d['card'] + d['said'] and re.search(KN, d['card']), d); await f.ctx.close()
            f = await Phone(age=13).open(b); d = await f.screens()
            check("1_13_h_old_home_says_its_age", d['wind']['val'] == 'WNW 6 KN' and d['wind']['sub'] == ['Forecast, 13 h old'] and d['wind']['old'], d); check("1_13_h_old_home_speaks_its_age", re.search(r"forecast wind west-northwest 6 knots, 13 hours old", d['said'], re.I), d['said'])
            check("1_13_h_old_plans_card_says_its_age", re.search(KN, d['card']) and '13 h old' in d['card'], d['card']); r, t = await f.trip()
            check("1_13_h_old_the_plan_keeps_its_best_bet", '(best bet)' in r['title'] and 'hours old' not in r['top'] and not r['again'] and 'Best bet' in t, [r, t]); check("1_13_h_no_errors", not f.errs, f.errs); await f.ctx.close()
            f = await Phone(age=20).open(b); d = await f.screens()
            check("1_20_h_old_home_shows_no_wind_and_says_why", d['wind']['val'] == '—' and d['wind']['sub'] == ['Over 18 h old'] and not re.search(r"forecast wind", d['said'], re.I), d)
            check("1_20_h_old_plans_card_shows_no_wind", not re.search(KN, d['card']), d['card']); check("1_20_h_old_and_just_loaded_no_tap_can_help", 'The newest forecast is 20 hours old.' in d['card'] and 'load a new one' not in d['card'], d['card'])
            check("1_next_days_say_the_same_age", '20 h old' in d['near'], d['near']); r, t = await f.trip(); x = await f.share()
            check("1_20_h_old_the_plan_says_so", 'newest forecast is 20 hours old' in r['top'] and 'couldn’t be updated' not in r['all'], r); check("1_20_h_old_no_best_bet_anywhere", 'best bet' not in (r['all'] + t + x).lower() and not r['good'] and '20 hours old' in t and '20 hours old' in x, [r['title'], t, x]); await f.ctx.close()

        async def s_offline():   # 1: it grows old on the open screens, from its issue time
            f = await Phone(age=10).open(b); r, t = await f.trip(); check("1_a_plan_on_a_10_hour_old_forecast_has_its_best_bet", 'best bet' in (r['title'] + t).lower(), [r['title'], t]); f.signal = False
            await f.wake(FIX + 5 * H); d = await f.screens(); check("1_5_h_without_signal_the_ages_are_from_its_issue_time", d['wind']['sub'] == ['Forecast, 15 h old'] and '15 h old' in d['card'] and '15 h old' in d['near'], d)
            await f.bar('home'); await f.go('plan'); await f.tap('.hpgtabs [data-pt="trip"]'); await f.pg.wait_for_timeout(400); r = await f.look(); check("1_and_the_plan_stays_as_it_was", 'best bet' in r['title'] and 'hours old' not in r['top'], r)
            await f.wake(FIX + 9 * H); d = await f.screens(); check("1_9_h_without_signal_no_wind_is_shown_as_now", d['wind']['val'] == '—' and d['wind']['sub'] == ['Over 18 h old'] and not re.search(KN, d['card']) and 'saved forecast is 19 hours old. Tap to load a new one' in d['card'], d)
            await f.tap('.hpgtabs [data-pt="trip"]'); await f.pg.wait_for_timeout(400); r = await f.look(); t = await f.home(); check("1_the_plan_says_the_issue_times_age", 'forecast is 19 hours old' in r['top'] and '9 hours' not in r['top'].replace('19 hours', '') and 'best bet' not in (r['all'] + t).lower() and r['again'] == 1, [r, t])
            r, t = await f.trip(); check("1_made_again_without_signal_it_says_both", 'forecast is 19 hours old and couldn’t be updated' in r['top'] and 'best bet' not in (r['all'] + t).lower(), [r['top'], t]); check("1_no_errors_offline", not f.errs, f.errs); await f.ctx.close()
            f = await Phone(age=1).open(b); await f.screens(); f.signal = False; await f.wake(FIX + 13 * H); d = await f.screens(); check("1_13_h_without_signal_home_says_why_too", d['wind']['val'] == '—' and d['wind']['sub'] == ['Over 12 h old'] and 'saved forecast is over 12 hours old' in d['card'], d); await f.ctx.close()
            # the Weather Service comes back with a newer download of the same late forecast: still old. Then with a new one: current again
            f = await Phone(age=17).open(b); await f.wake(FIX + 2 * H); d = await f.screens(); check("1_downloaded_again_it_is_no_younger", d['wind']['sub'] == ['Over 18 h old'] and 'newest forecast is 19 hours old' in d['card'], d)
            f.issued = FIX + 3 * H; await f.wake(FIX + 4 * H); d = await f.screens(); check("1_a_new_one_is_the_wind_again", d['wind']['sub'] == ['Forecast'] and re.search(KN, d['card']) and ' old' not in d['card'], d); await f.ctx.close()

        async def s_rougher():   # 1: a rougher one that is itself 19 h old when it comes in
            f = await Phone(age=2).open(b); await f.plan('2026-12-13'); f.kn = 28; f.issued = FIX - 17 * H; await f.wake(FIX + 2 * H, 2000); r = await f.look(); check("1_a_rougher_late_one_says_its_age", 'rougher than when this plan was made' in r['all'] and '19 hours old' in r['top'] and 'best bet' not in r['title'], r); await f.ctx.close()

        async def s_unknown():   # 2
            for name, issued in (('5_h_ahead', FIX + 5 * H), ('30_h_ahead', FIX + 30 * H), ('no_time', None), ('not_a_time', 'soon')):
                f = await Phone(issued=issued).open(b); d = await f.screens(); check(f"2_{name}_isnt_the_wind_now", d['wind']['val'] == '—' and 'forecast wind' not in d['said'].lower() and not re.search(KN, d['card']) and not re.search(r"\d (kn|ft)", d['near']), d)
                check(f"2_{name}_no_wrong_reason", d['wind']['sub'] == ['Age unknown'] and 'load' not in d['card'].lower(), d); r, t = await f.trip(); check(f"2_{name}_no_best_bet", 'best bet' not in (r['all'] + t).lower() and 'of unknown age' in r['top'] and not re.search(r"NaN|Infinity|null", r['all'] + t + d['card']), [r, t]); await f.ctx.close()
            f = await Phone(issued=FIX + 5 * H).open(b); await f.screens(); await f.tap('[data-card="wind"] .hcbtn'); await f.until("document.querySelectorAll('#fcStrip .fw').length > 10"); s = await f.text('#fcNote'); check("2_a_time_that_cant_be_right_isnt_printed", 'of unknown age' in s and 'issued' not in s, s); await f.ctx.close()
            f = await Phone(issued=FIX + .7 * H).open(b); d = await f.screens(); r, t = await f.trip(); check("2_under_an_hour_ahead_is_a_clock_a_little_off", d['wind']['val'] == 'WNW 6 KN' and d['wind']['sub'] == ['Forecast'] and 'best bet' in r['title'], [d, r['title']]); await f.ctx.close()

        async def s_full():   # 5
            f = await Phone(age=1).open(b); await f.screens(); await f.pg.evaluate("(() => { const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k.startsWith('sfc.fc.')) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); }; })()")
            f.kn, f.ft, f.issued = 28, 9, FIX + 3 * H; await f.wake(FIX + 4 * H, 2000); d = await f.screens()
            check("5_storage_full_home_shows_the_newest", d['wind']['val'] == 'WNW 28 KN' and '28 kn' in d['near'], d); check("5_and_plans_card", re.search(r"Wind up to 28 kn from the WNW\b", d['card']) and 'Strongest: 28 kn' in d['card'], d['card'])
            r, t = await f.trip(); check("5_and_the_trip_plan", 'wind to 28 kn' in r['top'] and 'best bet' not in (r['title'] + t).lower(), [r['top'], t])
            await f.pg.evaluate("() => { const s = document.querySelector('#planPort'), o = [...s.options].find(o => /Santa Barbara/.test(o.textContent)); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }"); r, t = await f.trip()
            check("5_a_trip_from_another_port_has_its_own", 'wind to 28 kn' in r['top'], r['top']); d = await f.screens(); check("5_and_home_still_has_the_newest", d['wind']['val'] == 'WNW 28 KN' and '28 kn' in d['near'] and 'Strongest: 28 kn' in d['card'], d)
            await f.pg.clock.set_system_time(FIX + 4.9 * H); await f.pg.evaluate("sfcT.layers.tick()"); await f.pg.wait_for_timeout(500); s = await f.pg.evaluate("[...document.querySelectorAll('#fcStrip .fw')].slice(1).map(e => e.textContent.trim())"); check("5_and_the_strip_after_the_hour_turns", s and set(s) == {'28'}, s); check("5_no_errors", not f.errs, f.errs)
            # another open copy could save a newer one since: that one counts, also without a signal
            f.signal = False; await f.pg.evaluate("(() => { const k = Object.keys(localStorage).find(k => k.startsWith('sfc.fc.')), d = JSON.parse(localStorage.getItem(k)); d.at = Date.now() - 6e4; d.updated = new Date(Date.now() - 36e5).toISOString(); d.wind = d.wind.map(([a, b]) => [a, b, 15 * 1.852]); for (const x of Object.keys(localStorage).filter(k => k.startsWith('sfc.fc.'))) localStorage[x] = JSON.stringify(d); })()")
            await f.wake(FIX + 5 * H); d = await f.screens(); check("5_a_newer_one_saved_by_another_copy_counts", d['wind']['val'].endswith('15 KN') and '15 kn' in d['card'], d); await f.ctx.close()

        async def s_bars():   # 6
            for h in (14, 15, 16):
                f = Phone(age=1); f.kn = lambda t, h=h: 27 if (t.day, t.hour) == (12, h) else 9; await f.open(b); d = await f.screens(); bars = await f.pg.evaluate("[...document.querySelectorAll('.hcbars i')].map(e => [e.className, e.style.height])")
                check(f"6_a_blow_of_one_hour_at_{h}", f'Strongest: 27 kn, Sat {h - 12}:00 PM' in d['card'], d['card']); check(f"6_its_bar_shows_it_{h}", len(bars) == 16 and [x[0] for x in bars].count('hi') == 1 and bars[(h + 24 - 13) // 3] == ['hi', '100%'], bars); await f.ctx.close()

        async def s_clock():   # 8a
            f = await Phone(age=1).open(b); await f.screens(); await f.tap('[data-card="wind"] .hcbtn'); await f.pg.wait_for_timeout(600); f.issued = FIX + 71 * H; await f.wake(FIX + 72 * H, 2000); n, m = f.n('/gridpoints/'), f.n('/zones/coastal/')   # the phone's clock runs 3 days ahead
            f.kn, f.ft, f.issued = 28, 9, FIX + 1 * H; await f.wake(FIX + 2 * H, 2000); d = await f.screens(); check("8_the_clock_set_right_it_asks_again", f.n('/gridpoints/') > n and d['wind']['val'] == 'WNW 28 KN' and 'Strongest: 28 kn' in d['card'], [f.n('/gridpoints/'), n, d])
            check("8_and_the_marine_text_too", m and f.n('/zones/coastal/') > m, [f.n('/zones/coastal/'), m]); r, t = await f.trip(); check("8_and_the_plan_has_the_new_wind", 'wind to 28 kn' in r['top'], r['top']); await f.ctx.close()

        async def s_harbor():   # 8b, on a signal that hangs
            f = await Phone(age=1).open(b); await f.screens(); await f.tap('[data-card="wind"] .hcbtn'); await f.pg.wait_for_timeout(600); STRIP = "({ cols: document.querySelectorAll('#fcStrip .fw').length, note: document.querySelector('#fcNote').textContent, shown: document.querySelector('#fcBox').checkVisibility() })"
            s0 = await f.pg.evaluate(STRIP); f.late = 'api.weather.gov'; await f.port(4); s = await f.pg.evaluate(STRIP); check("8_a_new_harbor_the_strip_is_cleared_at_once", s0['cols'] > 10 and s['cols'] == 0 and 'Loading' in s['note'] and 'Dana Point' not in s['note'] and s['shown'], [s0, s])
            await f.port(0); s = await f.pg.evaluate(STRIP); check("8_back_at_the_first_its_saved_one_is_there", s['cols'] > 10 and 'Dana Point' in s['note'], s); await f.ctx.close()

        async def s_hang():   # 8c: "Loading…" ends
            for name, part in (('points', '/points/'), ('forecast', '/gridpoints/'), ('wind_map', 'wind.json')):
                f = Phone(age=1); f.late = part; row = 'out' if part == 'wind.json' else 'near'; opening = asyncio.ensure_future(f.open(b))
                await opening; got = f"document.querySelector('#nextDays tr[data-row={row}]').innerText"; a = await f.pg.evaluate(got); t0 = time.monotonic()
                while time.monotonic() - t0 < 45 and 'Loading' in await f.pg.evaluate(got): await f.pg.wait_for_timeout(500)
                z = await f.pg.evaluate(got); check(f"8_{name}_never_answered_home_stops_waiting", f.hung and 'Loading' in a and 'No forecast' in z, [len(f.hung), a, z, round(time.monotonic() - t0)])
                if part == 'wind.json':   # it comes after all: it's used
                    f.late = None; await f.windmap(f.hung[0]); z = await f.until(f"/\\d\\s*kn/.test({got})", 6000); check("8_a_slow_wind_map_that_still_comes_is_used", z, await f.pg.evaluate(got))
                await f.ctx.close()

        async def s_moved():   # 9: the Weather Service moves a harbor's forecast to another address: looked up again, once, not kept for good
            f = await Phone(age=1).open(b); await f.pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.fcgrid.')).forEach(k => localStorage.setItem(k, JSON.stringify('https://api.weather.gov/gridpoints/OLD/1,1')))")
            f.gone = '/gridpoints/OLD/'; f.kn, f.issued = 28, FIX + 1 * H; n = f.n('/points/'); await f.wake(FIX + 2 * H, 2000); d = await f.screens()
            check("9_an_address_that_moved_is_looked_up_again", f.n('/points/') == n + 1 and d['wind']['val'] == 'WNW 28 KN' and '28 kn' in d['near'], [f.n('/points/'), n, d]); n = f.n('/points/'); await f.wake(FIX + 4 * H, 2000); check("9_and_kept_from_then_on", f.n('/points/') == n and f.n('/gridpoints/OLD/') == 1, [f.n('/points/'), n, f.n('/gridpoints/OLD/')])
            f.gone = '/gridpoints/'; await f.wake(FIX + 6 * H, 2000); check("9_gone_everywhere_it_asks_once_more_and_stops", f.n('/points/') == n + 1 and (await f.screens())['wind']['val'] == 'WNW 28 KN', [f.n('/points/'), n]); check("9_no_errors", not f.errs, f.errs); await f.ctx.close()

        only = sys.argv[2:]; jobs = (('issued', s_issued), ('offline', s_offline), ('rougher', s_rougher), ('unknown', s_unknown), ('full', s_full), ('bars', s_bars), ('clock', s_clock), ('harbor', s_harbor), ('moved', s_moved), ('hang', s_hang))
        async def one(name, job):
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        todo = [(n, j) for n, j in jobs if not only or n in only]; hang = [x for x in todo if x[0] == 'hang']   # the one that waits 20 s runs beside the others
        async def rest():
            for n, j in todo:
                if n != 'hang': await one(n, j)
        await asyncio.gather(rest(), *(one(*x) for x in hang)); await b.close()
    print(f"{T.passes} passed, {len(T.fails)} failed" + (f": {T.fails}" if T.fails else "")); sys.exit(1 if T.fails else 0)
if __name__ == '__main__': asyncio.run(main())
