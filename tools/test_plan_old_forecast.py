"""A plan never shows old or missing wind as current (requirement: the spec's "Tester faults found Dec 23, 2026", W2 and W3, and two small ones beside them).
1. a plan made hours ago: past 6 hours it says its forecast's age and loses its "best bet", on the plan, on Home and in Share, and offers to make it again
2. a plan for a day that has passed is gone, with or without signal; a trip that runs past midnight keeps its plan until its return
3. a stop with no forecast is named, there is no "best bet", and the harbor's line says it is the harbor's: past the end of the wind map, no wind map, an old one, a stop outside it
4. the zone shapes didn't load: no place is called past the coastal zones
5. a return time the run can't make is said, and the tide line doesn't blame the phone
The Weather Service, the wind map and the saved spot here are all made up.
    python3 tools/run_gate.py --only test_plan_old_forecast.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_old_forecast.py)"""
import asyncio, datetime, json, re, sys
from urllib.parse import parse_qs, urlparse
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC = datetime.timezone.utc; H = datetime.timedelta(hours=1)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment: Friday, 12:15 PM in San Diego
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
iso = lambda t: t.strftime('%Y-%m-%dT%H:%M:%S+00:00')
AGE = r"\b\d+ (hours|days) old\b"


class Phone:
    """One phone, one made-up Weather Service. kn, ft: its wind and seas. wind: how data/wind.json is served ('ok', 'fail', 'old'). west: stops west of this longitude are off the wind map. zones: the zone shapes load. stuck: there is a signal, but neither the harbor's forecast nor the wind map answers (one that answers with the same numbers keeps the plan from growing old: test_plan_newer_judged.py, test_plan_newer_age.py)."""
    stuck = False
    def __init__(s, now=FIX): s.now, s.kn, s.ft, s.signal, s.wind, s.west, s.zones, s.gale = now, 6, 2, True, 'ok', None, True, False

    async def nws(s, r):
        u = r.request.url
        J = lambda j: r.fulfill(status=200, json=j, headers={'Access-Control-Allow-Origin': '*'})
        if not s.signal: return await r.abort()
        if '/alerts/active' in u:
            gale = {'id': 'g1', 'sender': 'w-nws.webmaster@noaa.gov', 'sent': iso(s.now - H), 'messageType': 'Alert', 'status': 'Actual', 'event': 'Gale Warning', 'headline': 'Gale Warning', 'geocode': {'UGC': ['PZZ655', 'PZZ740', 'PZZ745']}, 'effective': iso(s.now - H), 'onset': iso(s.now - H),
                    'ends': iso(s.now + 40 * H), 'expires': iso(s.now + 40 * H), 'severity': 'Severe', 'certainty': 'Likely', 'urgency': 'Expected', 'description': '* WHAT...West winds 25 to 35 kt.\n\n* WHERE...Waters.\n\n* WHEN...Now.', 'references': []}
            return await J({'type': 'FeatureCollection', 'updated': iso(s.now), 'features': [{'id': 'g1', 'geometry': None, 'properties': gale}] if s.gale else []})
        if '/points/' in u: return await J({'properties': {'forecastGridData': 'https://api.weather.gov/gridpoints/SGX/1,1'}})
        if '/gridpoints/' in u and s.stuck: return await r.abort()
        if '/gridpoints/' in u:
            t0 = s.now.replace(minute=0, second=0, microsecond=0) - 6 * H
            ser = lambda v: {'values': [{'validTime': iso(t0 + i * H) + '/PT1H', 'value': v} for i in range(174)]}
            return await J({'properties': {'updateTime': iso(s.now - H), 'windSpeed': ser(s.kn * 1.852), 'windGust': ser(s.kn * 1.852 * 1.2), 'windDirection': ser(290), 'waveHeight': ser(s.ft / 3.28084), 'wavePeriod': ser(12), 'primarySwellHeight': ser(.5), 'primarySwellDirection': ser(280)}})
        if 'product=predictions' in u:
            d = datetime.datetime.strptime(parse_qs(urlparse(u).query)['begin_date'][0], '%Y%m%d') + 2 * H
            return await J({'predictions': [{'t': (d + i * 6.2 * H).strftime('%Y-%m-%d %H:%M'), 'v': '5.0' if i % 2 else '0.4', 'type': 'H' if i % 2 else 'L'} for i in range(15)]})
        await r.abort()

    async def windmap(s, r):
        if not s.signal: return await r.abort()
        if s.wind == 'fail' or s.stuck: return await r.fulfill(status=404, body='x')
        w = await (await r.fetch()).json(); by = round((s.now - FIX) / H / 3) * 3 * H   # built just now, its hours moved along with the clock
        mv = lambda t: iso(datetime.datetime.fromisoformat(t) + by); w['built'] = iso(s.now - (20 * H if s.wind == 'old' else .5 * H))
        for g in (w, w['far']):
            g['t'] = [mv(t) for t in g['t']]
            for k, v in (('s', s.kn + 1), ('g', s.kn + 2), ('w', 4)):   # one wind and one sea everywhere the map has any
                g[k] = [''.join(('!' if c == '!' or s.west and g['lon0'] + (i % g['nx']) * g['res'] < s.west else chr(35 + v)) for i, c in enumerate(f)) for f in g[k]]
        await r.fulfill(status=200, json=w)

    async def open(s, b, vp=(390, 844), marks=None):
        s.ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
        ls = {'sfc.test': '1', 'sfc.state': json.dumps({'port': 0, 'screen': 'day'}), 'sfc.ver': '"0.36.71"', 'sfc.portSet': '1', 'sfc.tipsSeen': '1', 'sfc.lastBackup': str(int(FIX.timestamp() * 1000)), **({'sfc.marks': json.dumps(marks)} if marks else {})}
        await s.ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(ls)})) localStorage.setItem(k, v); }} catch (e) {{}} window.__shared = null; navigator.share = async d => {{ window.__shared = d.text; }};")
        s.pg = pg = await s.ctx.new_page(); pg.set_default_timeout(8000); s.errs = []
        pg.on('pageerror', lambda e: s.errs.append(str(e)[:300]))
        await pg.clock.set_system_time(s.now)
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route(lambda u: not u.startswith(BASE), s.nws)
        await pg.route("**/data/wind.json", s.windmap)
        async def zones(r):
            await (r.continue_() if s.zones else r.fulfill(status=404, body='x'))
        await pg.route("**/data/zones.json", zones)
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        for _ in range(40):   # the wind map is in, unless it can't be
            if s.wind == 'fail' or await pg.evaluate("!!sfcT.W"): break
            await pg.wait_for_timeout(100)
        await pg.wait_for_timeout(500); return s

    async def tap(s, sel): await s.pg.evaluate("q => document.querySelector(q).click()", sel)
    async def go(s, where): await s.pg.evaluate("w => sfcHome('show', w)", where) if where == 'map' else await s.pg.evaluate("w => { location.hash = w; }", where); await s.pg.wait_for_timeout(500)
    async def text(s, sel): return await s.pg.evaluate("q => { const e = document.querySelector(q); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
    async def made(s, n0):
        for _ in range(300):
            if await s.pg.evaluate("n => sfcT.plan.stamp() > n && !!document.querySelector('#planShare')", n0): break
            await s.pg.wait_for_timeout(100)
        await s.pg.wait_for_timeout(300)

    async def plan(s, day, rng=15, offshore=False, back='', speed=20, fish='best'):
        await s.go('plan'); await s.tap('.hpgtabs [data-pt="trip"]'); await s.pg.wait_for_timeout(300)
        await s.pg.evaluate("""([d, r, off, back, kn, fish]) => { const q = x => document.querySelector(x), put = (x, v) => { q(x).value = v; q(x).dispatchEvent(new Event('change', { bubbles: true })); };
            q(`#planDays [data-day="${d}"]`).click(); put('#planRange', String(r)); if (q('#planOffshore').checked !== off) q('#planOffshore').click(); put('#planSpeed', String(kn)); put('#planRange', String(r)); put('#backTime', back); put('#planFish', fish); }""", [day, rng, offshore, back, speed, fish])
        n0 = await s.pg.evaluate("sfcT.plan.stamp()"); await s.tap('#planGo'); await s.made(n0); return await s.look()

    async def look(s):   # what the plan says, what it is colored, and which places have a forecast of their own
        return await s.pg.evaluate("""() => { const o = document.querySelector('#planOut'), T = e => e ? e.innerText.replace(/\\s+/g, ' ').trim() : '';
            return { all: T(o), title: T(o.querySelector('.plantitle')), top: [...o.querySelectorAll('.plancond, .planlead')].map(T).join(' | '), good: o.querySelectorAll('.good').length, gaps: [...o.querySelectorAll('.plangaps li')].map(T),
              with: [...o.querySelectorAll('.planspots li')].filter(l => l.querySelector('.planthere')).map(l => T(l.querySelector('.planspot'))), without: [...o.querySelectorAll('.planspots li')].filter(l => !l.querySelector('.planthere')).map(l => T(l.querySelector('.planspot'))),
              again: [...o.querySelectorAll('button')].filter(b => /^Rebuild this plan/.test(b.innerText) && b.checkVisibility()).length, tide: T(o.querySelector('.plantide')), times: T(o.querySelector('.tripTimes')) }; }""")

    async def home(s):
        await s.pg.evaluate("document.querySelector('#hbar [data-bar=home]').click()"); await s.pg.wait_for_timeout(500); t = await s.text('#tiles [data-go="plan"]')
        await s.tap('#tiles [data-go="plan"]'); await s.pg.wait_for_timeout(500); return t

    async def share(s):
        await s.pg.evaluate("window.__shared = null")
        for _ in range(2):   # (a plan redrawn by the tap asks for a second one)
            if await s.pg.evaluate("!!document.querySelector('#planShare')"): await s.tap('#planShare'); await s.pg.wait_for_timeout(200)
        return await s.pg.evaluate("window.__shared") or ''

    async def wake(s, when, ms=1500):
        s.now = when; await s.pg.clock.set_system_time(when); await s.pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); await s.pg.wait_for_timeout(ms)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def s_age(signal):   # 1: made Friday noon for Sunday; the phone sleeps, the forecast turns
            tag = 'signal' if signal else 'no_signal'
            f = await Phone().open(b); r = await f.plan('2026-12-13')
            check(f"1_{tag}_fresh_it_has_its_best_bet_and_no_age", '(best bet)' in r['title'] and 'wind 6 kn' in r['top'] and not re.search(AGE, r['top']) and not r['again'], r)
            t = await f.home(); check(f"1_{tag}_fresh_home_says_best_bet", 'Best bet Sun' in t, t)
            f.kn, f.ft, f.signal = *((9, 3) if signal else (28, 9)), signal   # with a signal the newer forecast is no rougher to speak of, so the plan stays as it was made and only ages (a rougher one: test_plan_newer_forecast.py)
            await f.wake(FIX + 5 * H); r = await f.look(); check(f"1_{tag}_5_hours_on_it_is_as_it_was", '(best bet)' in r['title'] and 'hours old' not in r['top'], r)
            await f.pg.evaluate("document.querySelector('#hbar [data-bar=home]').click()"); await f.pg.wait_for_timeout(400)
            await f.wake(FIX + 14 * H); t = await f.text('#tiles [data-go="plan"]')   # woken on Home
            check(f"1_{tag}_home_drops_best_bet_and_says_the_age_on_waking", t and 'best bet' not in t.lower() and re.search(AGE, t) and 'Halibut' in t, t)
            await f.tap('#tiles [data-go="plan"]'); await f.pg.wait_for_timeout(400); r = await f.look()
            check(f"1_{tag}_the_plan_says_how_old_its_forecast_is", 'forecast is 14 hours old' in r['top'], r)
            check(f"1_{tag}_no_best_bet_no_green_and_no_current_wind", 'best bet' not in r['all'].lower() and not r['good'] and 'Available forecast' not in r['all'], r)
            check(f"1_{tag}_each_stops_forecast_says_its_age", r['with'] and r['all'].count('Forecast there') == len(re.findall(r"Forecast there:[^()]*\(the wind map’s, \d+ hours old\)", r['all'])), r['all'][:1500])
            check(f"1_{tag}_it_offers_to_make_the_plan_again", r['again'] == 1, r)
            x = await f.share(); check(f"1_{tag}_share_says_the_age_and_no_current_wind", '14 hours old' in x and 'Available forecast' not in x and 'best bet' not in x.lower(), x)
            check(f"1_{tag}_it_never_says_the_update_failed", 'couldn’t be updated' not in r['all'] + x, r['top'])
            await f.wake(FIX + 14.2 * H); r2 = await f.look(); t = await f.home(); check(f"1_{tag}_and_at_the_next_redraw", 'forecast is 14 hours old' in r2['top'] and 'best bet' not in (r2['all'] + t).lower(), [r2['top'], t])
            n0 = await f.pg.evaluate("sfcT.plan.stamp()")
            if r2['again']: await f.pg.wait_for_timeout(700); await f.pg.locator('#planOut button', has_text='Rebuild this plan').click(); await f.made(n0)
            r = await f.look()
            if signal: check("1_signal_made_again_it_has_todays_wind", 'wind 9 kn' in r['top'] and not re.search(AGE, r['top']) and not r['again'] and 'Sun Dec 13' in r['title'], r)
            else: check("1_no_signal_made_again_it_still_says_the_age", r['title'] and re.search(AGE, r['all']) and 'best bet' not in r['all'].lower() and 'Available forecast' not in r['all'], r)
            check(f"1_{tag}_no_errors", not f.errs, f.errs); await f.ctx.close()

        async def s_rough():   # 1: an old rough forecast stays flagged, and says its age
            f = Phone(); f.kn, f.ft = 25, 9; await f.open(b); r = await f.plan('2026-12-12'); await f.wake(FIX + 9 * H); r = await f.look()
            check("1_an_old_rough_forecast_stays_flagged_with_its_age", 'Flags:' in r['top'] and 'wind to 25 kn' in r['top'] and '9 hours old' in r['all'] and r['again'] == 1, r); await f.ctx.close()

        async def s_passed():   # 2
            f = await Phone().open(b); await f.plan('2026-12-12'); f.signal = False; await f.wake(FIX + 46 * H); r = await f.look(); t = await f.home()   # Sunday 10:15 AM
            check("2_a_plan_for_yesterday_is_gone_without_signal", 'wind 6 kn' not in r['all'] and not r['title'] and 'Trip date changed' in await f.text('#planBox'), [r['all'][:300], await f.text('#planBox')]); check("2_home_has_no_plan_for_yesterday", 'Halibut' not in t, t)
            check("2_no_errors", not f.errs, f.errs); await f.ctx.close()
            f = await Phone(FIX + 10.25 * H).open(b); r = await f.plan('2026-12-11', back='04:00'); f.signal = False   # Friday 10:30 PM, back at 4 AM
            await f.wake(FIX + 12.5 * H); r = await f.look(); check("2_a_trip_past_midnight_keeps_its_plan", r['title'] and 'Fri Dec 11' in r['title'], r['all'][:300])
            await f.wake(FIX + 17 * H); r = await f.look(); check("2_and_loses_it_after_its_return", not r['title'], r['all'][:300]); await f.ctx.close()

            f = await Phone().open(b); r = await f.plan('2026-12-11'); f.signal = False   # Friday, back at sunset; a boat out later than planned still reads its plan, and its size limits, that night (test_sizes_2027.py)
            await f.wake(FIX + 12.25 * H); r = await f.look(); t = await f.home(); check("2_out_later_than_planned_it_stays_that_night", 'Fri Dec 11' in r['title'] and '12 hours old' in r['top'] and 'best bet' not in (r['all'] + t).lower() and not r['again'], [r['all'][:400], t])
            await f.wake(FIX + 15.25 * H); r = await f.look(); check("2_and_is_gone_from_3_in_the_morning", not r['title'], r['all'][:300]); check("2_no_errors_that_night", not f.errs, f.errs); await f.ctx.close()
            f = await Phone().open(b); r = await f.plan('2026-12-11'); f.signal = False; await f.wake(FIX + 61.25 * H); r = await f.look(); check("2_asleep_for_days_it_isnt_there_before_3_either", not r['title'], r['all'][:300]); await f.ctx.close()   # Monday 1:30 AM

            f = await Phone().open(b); r = await f.plan('2026-12-11', back='03:00'); f.stuck = True; await f.wake(FIX + 13 * H); r = await f.look()   # Friday noon, back at 3 AM; it is 1:15 AM
            check("2_a_trip_past_midnight_says_its_forecasts_age", 'Fri Dec 11' in r['title'] and '13 hours old' in r['top'] and 'best bet' not in r['all'].lower(), r['all'][:400])
            check("2_and_isnt_offered_for_yesterday_again", r['title'] and not r['again'], r['again'])
            await f.tap('#planGo'); await f.pg.wait_for_timeout(5000); r = await f.look(); check("2_nor_made_for_yesterday", 'Fri Dec 11' not in r['title'], r['all'][:300]); check("2_no_errors_past_midnight", not f.errs, f.errs); await f.ctx.close()

        async def s_speed():   # 1: the cruising speed was changed in the route tool after the plan was made
            f = await Phone().open(b); await f.plan('2026-12-13'); await f.pg.evaluate("() => { const e = document.querySelector('#rbSpeed'); e.value = '25'; e.dispatchEvent(new Event('change', { bubbles: true })); }")
            f.gale = f.stuck = True; await f.wake(FIX + 14 * H, 2500); r = await f.look(); t = await f.home()
            check("1_with_another_speed_set_since_it_still_says_the_age", '14 hours old' in r['all'] + t and 'best bet' not in (r['all'] + t).lower() and 'Available forecast' not in r['all'], [r['all'][:500], t]); check("1_and_a_new_gale_warning_reaches_it", 'Gale Warning' in r['all'], r['all'][:300]); await f.ctx.close()

        def nofc(tag, r, x, t, partial=''):   # 3: what every plan with an unforecast stop says
            line = next((g for g in r['gaps'] if g.startswith('No wind or seas forecast at ')), '')
            names = r['without'] or (r['with'] if partial else [])
            check(f"3_{tag}_each_stop_without_a_forecast_is_named", names and all(n in line for n in names) and (partial or not any(n in line for n in r['with'])) and partial in line, [line, r['without'], r['with']])
            check(f"3_{tag}_no_best_bet_and_no_green", 'best bet' not in (r['all'] + t).lower() and not r['good'], [r['title'], t])
            check(f"3_{tag}_the_harbors_wind_is_called_the_harbors", re.search(r"3 nm off Dana Point Harbor only", line) and ('off the harbor' in r['top'].lower()), [line, r['top']])
            check(f"3_{tag}_share_says_it_too", line and line in x and 'best bet' not in x.lower(), x)

        async def s_missing():   # 3
            f = await Phone().open(b)
            r = await f.plan('2026-12-17', 40, True); x = await f.share(); nofc('past_the_wind_maps_end', r, x, await f.home())
            r = await f.plan('2026-12-16', 40, True); x = await f.share(); nofc('the_wind_maps_last_day', r, x, await f.home(), 'after 2:00 PM')
            r = await f.plan('2026-12-12', 40, True); t = await f.home(); check("3_with_the_whole_day_forecast_nothing_is_added", r['with'] and not r['without'] and not any('No wind or seas' in g for g in r['gaps']) and 'best bet' in r['title'] and 'Best bet' in t and '3 nm off' not in r['all'], [r, t])
            check("3_no_errors", not f.errs, f.errs); await f.ctx.close()
            f = Phone(); f.wind = 'fail'; await f.open(b); r = await f.plan('2026-12-12', 40, True); x = await f.share(); nofc('no_wind_map', r, x, await f.home())
            f.wind = 'ok'; r = await f.plan('2026-12-12', 40, True); check("3_made_again_the_wind_map_is_asked_for_again", r['with'] and not r['without'] and 'best bet' in r['title'], r); await f.ctx.close()
            f = Phone(); f.wind = 'old'; await f.open(b); r = await f.plan('2026-12-12', 40, True); t = await f.home(); x = await f.share()
            check("3_an_old_wind_map_says_its_age_and_there_is_no_best_bet", '20 hours old' in r['all'] and '20 hours old' in x and 'best bet' not in (r['all'] + t).lower() and not r['good'], [r, t]); await f.ctx.close()
            f = Phone(); f.west = -117.9; await f.open(b); r = await f.plan('2026-12-12', 40, True); x = await f.share(); check("3_outside_the_map_some_stops_have_a_forecast_and_some_not", r['with'] or r['without'], r); nofc('outside_the_wind_map', r, x, await f.home()); await f.ctx.close()

        async def s_gale():   # 3: under a gale no place is named until Planning details is opened, and the gap is still said
            f = Phone(); f.wind, f.gale = 'fail', True; await f.open(b); r = await f.plan('2026-12-12', 40, True); seen = await f.text('#planOut')
            await f.pg.evaluate("document.querySelector('#planOut .planning-details').open = true"); r = await f.look(); names = r['without']   # their names can be read once it is open
            check("3_under_a_gale_the_gap_is_said_with_no_place_named", 'Gale Warning' in seen and names and all(names) and 'Some places have no wind or seas forecast' in seen and not any(n in seen for n in names), [names, seen[:700]])
            t = await f.text('#planOut'); line = t[t.find('No wind or seas forecast at '):][:300] if 'No wind or seas forecast at ' in t else ''
            check("3_under_a_gale_planning_details_names_them", line and all(n in line for n in names), t[:1500]); await f.ctx.close()

        async def s_mexico():   # 3: Ensenada, whose own forecast is the wind map's too
            f = Phone(); f.wind = 'fail'; await f.open(b)
            await f.pg.evaluate("() => { const s = document.querySelector('#planPort'), o = [...s.options].find(o => /Ensenada/.test(o.textContent)); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }")
            r = await f.plan('2026-12-12', 25); line = next((g for g in r['gaps'] if g.startswith('No wind or seas forecast at ')), '')
            check("3_ensenada_each_stop_is_named_with_its_mexico_note", r['without'] and all(n in line for n in r['without']) and line.count('Mexican waters') == len(r['without']) and '3 nm off' not in line and 'best bet' not in r['all'], [line, r['without']])
            f.wind = 'old'; r = await f.plan('2026-12-12', 25); check("3_ensenada_an_old_map_says_its_age", '20 hours old' in r['all'] or '20 hours ago' in r['all'], r); check("3_ensenada_and_no_current_wind", 'Available forecast' not in r['all'] and 'best bet' not in r['all'] and not r['good'], r); check("3_ensenada_no_errors", not f.errs, f.errs); await f.ctx.close()

        async def s_saved():   # 3: a saved spot's forecast, or the lack of one, would hint at where it is
            f = Phone(); f.wind = 'fail'; await f.open(b, marks=[{'id': 'm1', 'name': 'My made up reef', 'lat': 33.452, 'lon': -117.712, 'type': 'kelp', 't': 1}]); r = await f.plan('2026-12-12', 15, fish='Calico bass'); x = await f.share()
            check("3_a_saved_spot_is_in_the_plan", 'My made up reef' in r['all'], r['all'][:600]); check("3_with_a_saved_spot_share_says_nothing_of_it", x and 'My made up reef' not in x and 'No wind or seas forecast at' not in x and 'name hidden' in x, x); await f.ctx.close()

        async def s_small():   # 4 and 5
            f = Phone(); f.zones = False; await f.open(b); r = await f.plan('2026-12-12'); check("4_no_zone_shapes_no_place_is_called_past_the_zones", r['title'] and 'past the coastal' not in r['all'] and any('Zone coverage is incomplete' in g for g in r['gaps']), r['gaps']); await f.ctx.close()
            f = await Phone().open(b); r = await f.plan('2026-12-12', 50, True, back='08:00', speed=6); x = await f.share()
            late = [g for g in r['gaps'] if 'longer than the time' in g]
            check("5_a_return_the_run_cant_make_is_said_once", len(late) == 1 and any(late[0] in l for l in x.split('\n')), [r['gaps'], x])
            check("5_the_tide_line_doesnt_blame_the_phone", 'No daylight fishing time' in r['tide'] and 'tide table for that day' not in r['all'] and 'didn’t answer' not in r['all'], r['tide'])
            r = await f.plan('2026-12-12', 50, True, back='17:00', speed=30); check("5_a_return_with_time_enough_says_nothing", not any('longer than the time' in g for g in r['gaps']) and 'No daylight' not in r['tide'], [r['gaps'], r['tide']]); check("5_no_errors", not f.errs, f.errs); await f.ctx.close()
            f = await Phone(FIX + 10.25 * H).open(b); r = await f.plan('2026-12-11')
            # A known run after sunset has a minimum round trip, with no time to fish.
            check("5_after_dark_no_return_is_guessed_before_the_start",
                  'Plan start 10:30 PM' in r['times'] and 'Est. return 10:39 PM' in r['times']
                  and 'No fishing time included' in r['all'] and 'No daylight fishing time' in r['tide']
                  and 'tide table for that day' not in r['all'] and 'didn’t answer' not in r['all'],
                  [r['times'], r['tide'], r['gaps']]); await f.ctx.close()

        only = sys.argv[2:]
        for name, job in (('age', lambda: s_age(True)), ('ageoff', lambda: s_age(False)), ('rough', s_rough), ('passed', s_passed), ('speed', s_speed), ('missing', s_missing), ('gale', s_gale), ('mexico', s_mexico), ('saved', s_saved), ('small', s_small)):
            if only and name not in only: continue
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
if __name__ == '__main__': asyncio.run(main())
