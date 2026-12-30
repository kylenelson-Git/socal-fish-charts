"""The trip planner states conditions, not verdicts (owner's decision Dec 12: "Yes, plain flags"; he asked for a paid app that describes
conditions and never tells anyone to go, not to go, or that it's safe). Same limits and math as before, new words only:
"Over your small-boat limit at 10 AM: wind to 18 kn (limit 15 kn)", "wind 6 kn, seas to 2 ft at 12 s" (a range whose two ends are equal is one number), "A 5:30 AM start reaches it at first light".
Checked here, in the plan's own text (#planOut), the planner's controls and the share/copy text, in a calm morning, a rough one, the
Small boat switch over its limit, an early-wind day, a closed season, a Mexico port, a Small Craft Advisory and a Watch:
  - none of the banned words ("no-go", "go for it", "good day", "great day", "safe", "unsafe", "not today", "stay home", "should go",
    "shouldn't go", and "go" / "don't go" as advice; the "Go to" button is a different thing) appears, in any letter case;
  - the facts are still there: the wind and seas numbers, the limit, the times, the Weather Service's own product names.
The deploy runs this on the minified build: nothing here depends on app.js's exact text.
    python3 tools/run_gate.py --only test_plan_words.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_words.py)"""
import asyncio, datetime, json, os, re, sys
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
# Dec 13 evening (Kyle's icons): the app draws its emoji as icons (<i class="ic ic-<name>">). Before reading words, each icon is read back as
# the emoji it stands for, so these checks still see the same symbol in the same place.
ICON_AS_TEXT = """(() => { const M = { rules: '📋', alert: '⚠️', tide: '🌙', go: '➤', stop: '⛔', ok: '✅', catch: '🐟', fishing: '🎣', fish: '🦑', wind: '💨', temps: '🌡️', flag: '🇲🇽', share: '📤' };
  for (const i of document.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })()"""
OUT = os.environ.get('BAIT_SHOTS', '/tmp/bait-card'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # where the gate starts the clock: 12:15 PM in San Diego; the plan is for Sat Dec 12
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'words-log.txt'), 'w')
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}")
    LOG.write(f"{'PASS' if ok else 'FAIL'} {name} {json.dumps(info, default=str)[:1200] if not ok else ''}\n"); LOG.flush()
BANNED = [r"no[- ]?go", r"go for it", r"good day", r"great day", r"\bsafe\b", r"\bunsafe\b", r"not today", r"stay home", r"should go", r"shouldn['’]t go", r"don['’]t go", r"\bgo\b"]
def banned(text):   # the words that must not appear, in any case; the "Go to" button is not advice
    t = re.sub(r"(?i)\bGo to\b", "", text)
    return [w for w in BANNED if re.search(w, t, re.I)]
def forecast(at_ms, t0, kn=6, wave=0.6, gust=None, later=None, hours=80):   # km/h and m, the Weather Service's units; later=(hour index, kn) steps the wind up
    ser = lambda f: [[t0 + h * 3600000, 3600000, f(h)] for h in range(hours)]
    k = lambda h: (later[1] if later and h >= later[0] else kn)
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(lambda h: k(h) * 1.852), 'gust': ser(lambda h: (gust or k(h) + 2) * 1.852), 'dir': ser(lambda h: 270),
            'wave': ser(lambda h: wave), 'per': ser(lambda h: 12), 'swell': ser(lambda h: 0.5), 'swellDir': ser(lambda h: 280)}
def iso(dt): return dt.strftime('%Y-%m-%dT%H:%M:%S+00:00')
def alert(event, zones=("PZZ740", "PZZ745")):
    return {"features": [{"properties": {"event": event, "onset": iso(FIX - datetime.timedelta(hours=2)), "ends": iso(FIX + datetime.timedelta(days=2)), "headline": "test",
            "description": f"* WHAT...Northwest winds 20 to 30 kt.\n\n* WHERE...test", "geocode": {"UGC": list(zones)}}}]}
SHARE = "window.__shared = null; navigator.share = async d => { window.__shared = d.text; };"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(now=FIX, alerts=None, vp=(390, 844), screen=None, edits=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); pg.errs = []; pg.ctx = ctx
            pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for glob, fn in (edits or {}).items():   # (fixes-data) a data file as served, with a change: { "**/data/wind.json": fn(body) }
                def edit_with(fn):   # (fn bound here: Playwright passes a handler's second argument the request)
                    async def edited(route):
                        resp = await route.fetch(); body = json.loads(await resp.text()); fn(body)
                        await route.fulfill(response=resp, body=json.dumps(body))
                    return edited
                await pg.route(glob, edit_with(fn))
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            if alerts: await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');" + SHARE)
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
            await pg.evaluate("o => sfcT.plan.fix(o)", {'t': 66, 'chl': 0.5, 'cur': {'u': 0.1, 'v': 0.1}, 'wx': {}})
            return pg
        async def plan(pg, port, fish='best', rng='15', fc=None, small=False, day=None):
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", pg.ports[port]); await pg.wait_for_timeout(500)
            if await pg.evaluate("document.querySelector('#planSmall').checked") != small: await plan_form(pg); await pg.click('#planSmall')
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000, **(fc or {})))])
            if day: await pg.evaluate("d => document.querySelector(`#planDays [data-day='${d}']`) && document.querySelector(`#planDays [data-day='${d}']`).click()", day)
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", rng); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None
            await pg.wait_for_timeout(600)
            await pg.evaluate(ICON_AS_TEXT); P = await pg.evaluate("sfcT.plan.last()"); out = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
            await pg.evaluate("window.__shared = null"); await pg.click('#planShare'); await pg.wait_for_timeout(200); shared = await pg.evaluate("window.__shared") or ''
            return {'P': P, 'out': out, 'share': shared, 'top': (P or {}).get('verdict') or {}}
        # ---- the planner's controls: every label and help text in the Plan for box, before any plan is made
        # A calm forecast alone can't establish a complete alert check.
        pg = await page(alerts={"type": "FeatureCollection", "updated": FIX.isoformat(), "features": []})
        await plan_form(pg); ctl = await pg.evaluate("""(() => { const b = document.querySelector('#planBox'); const all = [...b.querySelectorAll('*')].flatMap(e => [e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('placeholder')]).filter(Boolean);
          return { text: b.innerText, attrs: all, small: document.querySelector('.plansmall:has(#planSmall)').innerText, smallAria: document.querySelector('#planSmall').getAttribute('aria-label') }; })()""")
        check("the_planners_controls_use_none_of_the_banned_words", not banned(ctl['text'] + '\n' + '\n'.join(ctl['attrs'])), banned(ctl['text'] + '\n'.join(ctl['attrs'])))
        check("the_small_boat_switch_still_names_its_limits_15_kn_and_3_ft", re.search(r"15 kn", ctl['small']) and re.search(r"3 ft", ctl['small']) and '15' in ctl['smallAria'] and '3 feet' in ctl['smallAria'].replace('3 feet', '3 feet'), ctl)
        check("the_small_boat_label_says_flag_not_verdict", re.search(r"(?i)flag", ctl['small']) and re.search(r"(?i)flag", ctl['smallAria']), ctl)

        # ---- 1. a calm morning
        R = await plan(pg, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}); t = R['out']
        check("calm_plan_has_none_of_the_banned_words_on_screen_or_in_the_share_text", R['out'] and R['share'] and not banned(t) and not banned(R['share']), (banned(t), banned(R['share'])))
        check("calm_plan_keeps_the_wind_and_seas_numbers", re.search(r"wind 6 kn", R['top']['txt']) and 'seas to 2 ft at 12 s' in R['top']['txt'] and R['top']['cls'] == 'good', R['top'])
        same = re.findall(r"\b(\d+(?:\.\d+)?)[–-]\1\b", t + "\n" + R['share'])
        check("a_range_whose_ends_are_equal_reads_as_one_number", not same, same)
        check("calm_plan_states_the_start_time_math_not_an_order", re.search(r"\b\d{1,2}:\d{2} [AP]M start reaches .* at first light \(.*at 20 kn\)", t) and 'Leave the harbor' not in t, [l for l in t.split('\n') if 'light' in l])
        check("calm_plan_share_text_carries_the_same_facts", R['share'] and 'wind 6 kn' in R['share'] and 'seas to 2 ft' in R['share'] and 'Fishing plan for' in R['share'], R['share'][:300])
        check("calm_plan_the_top_line_is_not_a_check_mark_verdict", '✅' not in t and '✅' not in R['share'], t[:200])
        # Dec 14 review, item 6: a plan for another day says that day in If things change, never "today"
        bk = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut .planbk') || {}).innerText || ''")
        check("dec14_6_a_plan_for_another_day_never_says_today_in_if_things_change", R['P'] and not R['P'].get('isToday') and bk and not re.search(r"(?i)\btoday\b", bk), {"isToday": (R['P'] or {}).get('isToday'), "bk": bk})
        # Dec 14 review, item 7 (Kyle: "Tap a place to open it on the map"): every place named in If things change opens that place on the map
        bkb = await pg.evaluate("[...document.querySelectorAll('#planOut .planbk button[data-plan-bk]')].map(b => b.textContent)")
        names = [x for x in re.findall(r"(?:move to |early: |off\) \(colder or dirtier than the chart showed\): )?([A-Z][^,\n]+?), \d+\.\d nm from the harbor", bk)]
        moved = None
        if bkb:
            await pg.evaluate("document.querySelector('#planOut .planbk button[data-plan-bk]').click()"); await pg.wait_for_timeout(700)
            moved = await pg.evaluate("(() => { const c = sfcT.mapNow.getCenter(), k = document.querySelector('#planOut .planbk button[data-plan-bk]').dataset.planBk, s = (sfcT.plan.last().backups || []).find(b => b.k === k); return s && !document.querySelector('#readout').hidden ? Math.hypot(c.lat - s.lat, c.lng - s.lon) : null; })()")
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)   # back to the planner
        check("dec14_7_each_place_in_if_things_change_is_a_button_that_opens_it_on_the_map", bkb and len(bkb) == len(names) and moved is not None and moved < 0.01, {"buttons": bkb, "names": names, "moved": moved})
        await pg.evaluate("document.querySelector('#planBox').scrollIntoView()"); await pg.screenshot(path=f"{OUT}/plan-calm.png")

        # ---- 2. a rough one: 24 kn and 10 ft seas at the harbor
        R = await plan(pg, 'Mission Bay', fc={'kn': 24, 'wave': 3.0}); t = R['out']
        check("rough_plan_has_none_of_the_banned_words", t and not banned(t) and not banned(R['share']), (banned(t), banned(R['share'])))
        check("rough_plan_flags_the_numbers_and_is_still_marked_as_a_warning", R['top']['cls'] == 'rough' and R['top']['nogo'] and '24 kn' in R['top']['txt'] and '10 ft' in R['top']['txt'] and R['top']['txt'].startswith('⚠️'), R['top'])
        check("rough_plan_gives_no_start_time_and_no_order", 'start reaches' not in t and not re.search(r"(?i)pick another day|stay close in", t), [l for l in t.split('\n') if 'start' in l or 'another' in l])
        check("rough_plan_the_warning_line_has_the_warning_class", await pg.evaluate("document.querySelector('#planOut .planverdict').classList.contains('rough')"))

        # ---- 3. Small boat on, wind over the limit
        R = await plan(pg, 'Mission Bay', fc={'kn': 16, 'wave': 0.6}, small=True); t = R['out']
        check("small_boat_over_the_limit_has_none_of_the_banned_words", t and not banned(t) and not banned(R['share']), (banned(t), banned(R['share'])))
        check("small_boat_over_the_limit_says_so_with_the_wind_and_the_limit", R['top']['cls'] == 'rough' and R['top']['txt'].startswith('⚠️') and re.search(r"(?i)over your small-boat limit", R['top']['txt']) and '16 kn' in R['top']['txt'] and '15 kn' in R['top']['txt'], R['top'])
        check("small_boat_the_share_text_carries_the_limit_too", '16 kn' in R['share'] and '15 kn' in R['share'], R['share'][:300])
        await pg.evaluate("document.querySelector('#planBox').scrollIntoView()"); await pg.screenshot(path=f"{OUT}/plan-small-boat-over.png")
        R = await plan(pg, 'Mission Bay', fc={'kn': 6, 'wave': 1.0}, small=True)
        check("small_boat_3_ft_seas_flagged_with_the_numbers", R['top']['cls'] == 'rough' and '3 ft' in R['top']['txt'] and re.search(r"seas to 3 ft", R['top']['txt']) and not banned(R['out']), R['top'])
        R = await plan(pg, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}, small=True)
        check("small_boat_inside_its_limits_states_the_limits_and_nothing_more", R['top']['cls'] == 'good' and re.search(r"(?i)inside the small-boat limit \(15 kn", R['top']['txt']) and not banned(R['out']), R['top'])

        # Dec 14 review, verify item: 10 kn of wind (gusts 14) is inside the 15 kn small-boat limit and never flagged as over it
        R = await plan(pg, 'Point Loma', fc={'kn': 10, 'wave': 0.6, 'gust': 14}, small=True)
        check("dec14_v_small_boat_10_kn_is_inside_the_limit_and_not_flagged", R and R['top'].get('cls') in ('good', 'breezy') and not re.search(r"(?i)over your small-boat limit", R['top'].get('txt', '')), R and R['top'])
        # Duet's Dec 14 review of Sunday's Small boat plan at Point Loma (Kyle's job 3, Dec 14 evening): the spot order stays as without Small
        # boat (a plain flag, Kyle's decision: no reorder); a spot over a limit is flagged and says which limit (4 ft of sea over the 3 ft one),
        # a 10 kn wind is never called over the 15 kn limit, and a spot under both limits isn't flagged. Each spot's wind and seas are pinned.
        PIN = {'t': 66, 'chl': 0.5, 'cur': {'u': .1, 'v': .1}}
        calm, big = {'lo': 6, 'hi': 10, 'seas': 2, 'per': 12}, {'lo': 6, 'hi': 10, 'seas': 4, 'per': 12}
        async def pinned(wx, small):
            await pg.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': wx})
            return await plan(pg, 'Point Loma', fish='Halibut', rng='25', fc={'kn': 10, 'wave': 0.6, 'gust': 14}, small=small)
        names = lambda R: [x.get('n') for x in ((R or {}).get('P') or {}).get('spots') or []]
        R0 = await pinned({'*': calm}, False); order = names(R0)
        first, second = (order + [None, None])[:2]
        ten_over = lambda t: re.search(r"wind to 10 kn(?! \(inside the 15 kn limit\))", ' '.join(l for l in (t or '').split('\n') if re.search(r"(?i)over (?:your|the)", l)))   # in a flag, 10 kn is always marked inside
        R1 = await pinned({first: big, '*': calm}, True); t1 = R1 and R1['top'].get('txt', '')
        R1off = await pinned({first: big, '*': calm}, False)
        check("duet_small_boat_keeps_the_spot_order_a_plain_flag", len(order) >= 2 and names(R1) == order and names(R1off) == order, {"off": order, "on": names(R1), "pinned_off": names(R1off)})
        check("duet_the_first_spot_at_4_ft_gets_the_over_limit_flag_for_its_seas", R1 and R1['top'].get('cls') == 'rough' and first and first in t1 and re.search(r"seas to 4 ft[^.;]*3 ft limit", t1), {"first": first, "top": R1 and R1['top']})
        check("duet_a_10_kn_wind_is_never_called_over_the_limit_first_spot", R1 and not ten_over(t1) and not ten_over(R1['share']), t1)
        check("duet_the_2_ft_spots_after_it_are_not_flagged", R1 and not any(re.search(r"(?i)over your small-boat limit at " + re.escape(n), R1['out']) for n in order[1:] if n), [l for l in (R1 or {}).get('out', '').split('\n') if 'limit' in l])
        R2 = await pinned({second: big, '*': calm}, True) if second else None; t2 = (R2 or {}).get('out', '')
        check("duet_a_later_spot_at_4_ft_gets_its_own_flag_for_its_seas", R2 and R2['top'].get('cls') != 'rough' and second and re.search(r"(?i)over your small-boat limit at " + re.escape(second) + r"[^.]*seas to 4 ft[^.]*3 ft", t2), [l for l in t2.split('\n') if 'limit' in l])
        check("duet_a_10_kn_wind_is_never_called_over_the_limit_later_spot", R2 and not ten_over(t2), [l for l in t2.split('\n') if 'limit' in l])
        R3 = await pinned({'*': calm}, True); t3 = (R3 or {}).get('out', '')
        check("duet_spots_under_both_limits_get_no_flag", R3 and R3['top'].get('cls') != 'rough' and not re.search(r"(?i)over your small-boat limit", t3), [l for l in t3.split('\n') if 'limit' in l])
        # the review (Dec 14): the harbor's own Small boat flag, 10 kn and 4 ft off the harbor, says the same
        await pg.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {'*': calm}})
        R4 = await plan(pg, 'Point Loma', rng='25', fc={'kn': 10, 'wave': 1.2, 'gust': 14}, small=True); t4 = (R4 or {}).get('out', '') + '\n' + (R4 or {}).get('share', '')
        check("duet_the_harbors_4_ft_flag_names_the_seas_limit", R4 and R4['top'].get('cls') == 'rough' and re.search(r"seas to 4 ft[^.;]*\(over the 3 ft limit\)", R4['top'].get('txt', '')), R4 and R4['top'])
        check("duet_a_10_kn_wind_is_never_called_over_the_limit_harbor", R4 and not ten_over(t4), [l for l in t4.split('\n') if 'limit' in l])
        await pg.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {}})   # back to the page's own pin (no forecast at any spot), as every later check expects
        # ---- 4. calm until midday, then 17 kn: the timing is a statement (a normal boat, then a small one)
        fc = {'kn': 6, 'later': (44, 17), 'gust': None}
        R = await plan(pg, 'Mission Bay', fc=fc); t = R['out']
        check("wind_that_comes_up_at_noon_states_the_hours_without_an_order", R['top']['cls'] == 'early' and re.search(r"(?i)under 12 kn until about 12:\d\d PM, then up to 17 kn", R['top']['txt']) and not banned(t) and not banned(R['share']), R['top'])
        R = await plan(pg, 'Mission Bay', fc=fc, small=True); t = R['out']
        check("small_boat_with_the_wind_coming_up_states_the_hours_and_the_limits", R['top']['cls'] == 'early' and re.search(r"(?i)small boat: under 12 kn until about", R['top']['txt']) and '17 kn' in R['top']['txt'] and '15 kn' in R['top']['txt'] and not banned(t), R['top'])

        # ---- 5. a closed season for boats (sheephead, from Jan 1)
        pj = await page(datetime.datetime(2027, 1, 10, 20, 0, tzinfo=UTC))
        R = await plan(pj, 'Point Loma', fish='Sheephead', rng='15', fc={'kn': 6, 'wave': 0.6}); t = R['out'] if R else ''
        check("a_closed_season_plan_says_closed_with_the_date_and_no_banned_words", R and re.search(r"(?i)closed", t) and '⛔' in t and re.search(r"(?i)mar(ch)? 1", t) and not banned(t) and not banned(R['share']), t[:400])
        await pj.ctx.close()

        # ---- 6. a Mexico port
        pm = await page(); PORT_MX = next(k for k in pm.ports if k.lower().startswith('ensenada'))
        R = await plan(pm, PORT_MX, rng='15', fc={'kn': 8, 'wave': 0.6}); t = R['out'] if R else ''
        check("a_mexico_port_plan_has_none_of_the_banned_words_and_keeps_its_license_note", R and t and not banned(t) and not banned(R['share']) and re.search(r"(?i)Mexic", t), (banned(t), t[:300]))
        await pm.ctx.close()

        # ---- 7. the Weather Service's own names stay as written
        pa = await page(alerts=alert("Small Craft Advisory"))
        R = await plan(pa, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}); t = R['out']
        check("small_craft_advisory_keeps_its_name_and_the_plan_has_no_banned_words", 'Small Craft Advisory' in t and 'Small Craft Advisory' in R['share'] and not banned(t) and not banned(R['share']), (banned(t), t[:300]))
        R = await plan(pa, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}, small=True); t = R['out']
        check("with_small_boat_on_the_advisory_is_flagged_by_name", R['top']['cls'] == 'rough' and R['top']['txt'].startswith('⚠️') and 'Small Craft Advisory' in R['top']['txt'] and not banned(t), R['top'])
        await pa.ctx.close()
        pw = await page(alerts=alert("Gale Watch"))
        R = await plan(pw, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}); t = R['out']
        check("a_watch_is_named_and_explained_without_banned_words", 'Gale Watch' in t and not banned(t) and not banned(R['share']), (banned(t), t[:300]))
        await pw.ctx.close()
        pg2 = await page(alerts=alert("Gale Warning"))
        R = await plan(pg2, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}); t = R['out']
        check("a_warning_flags_the_plan_by_name_and_has_no_order", R['top']['cls'] == 'rough' and 'Gale Warning' in R['top']['txt'] and not banned(t) and not re.search(r"(?i)pick another day", t), R['top'])
        await pg2.ctx.close()

        # ---- 7b. every fish the Plan offers, in two seasons: the rules, how-to and backup lines under each plan are plan text too
        fish = await pg.eval_on_selector_all("#planFish option", "o => o.map(x => x.value)")
        hits = []
        for when, label in ((None, 'winter'), (datetime.datetime(2027, 4, 20, 20, 0, tzinfo=UTC), 'spring')):
            q = pg if when is None else await page(when)
            for f in fish[(0 if when is None else 1)::2]:   # every fish once: half in winter, half in spring (the rules differ by date)
                R = await plan(q, 'Point Loma', fish=f, rng='40', fc={'kn': 6, 'wave': 0.6})
                if R and (banned(R['out']) or banned(R['share'])): hits.append((label, f, banned(R['out']) + banned(R['share'])))
            if q is not pg: await q.ctx.close()
        check("every_fish_in_a_winter_or_spring_plan_without_the_banned_words", not hits, hits)

        # ---- 8. a day past the forecast and a day with no forecast saved: the notes under the plan
        R = await plan(pg, 'Mission Bay', fc={'kn': 6, 'wave': 0.6, 'hours': 20}, day='2026-12-14')
        if R: check("a_day_past_the_forecast_says_so_without_banned_words", not banned(R['out']), banned(R['out']))
        await pg.evaluate("localStorage.removeItem('sfc.' + sfcT.plan.fcKey())")
        # ---- fixes-data (Dec 14; plans/status/fixes-data.md): the plan says how old its readings are, and its flags go by the numbers it prints
        PIN = {'t': 66, 'chl': 0.5, 'cur': {'u': .1, 'v': .1}}
        old_built = lambda h: (lambda body: body.update(built=(FIX - datetime.timedelta(hours=h)).strftime('%Y-%m-%dT%H:%M:%S+00:00')))
        def cur_end(hours):   # every surface grid's newest radar hour set so many hours before the pinned clock
            t = (FIX - datetime.timedelta(hours=hours)).strftime('%Y-%m-%dT%H:00Z')
            def fn(body):
                for g in body['grids']: g['nowEnd'] = t
            return fn
        # 13. the forecast includes the return and margin. Sunset is 4:44 PM, sunrise 6:43 AM.
        pt = await page()
        R = await plan(pt, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}, day='2026-12-11'); t13 = ((R or {}).get('top') or {}).get('txt', '')
        check("fixes_data_13_today_covers_now_through_return_margin", 'now to Fri, Dec 11, 6:12 PM' in t13 and 'sunrise to sunset' not in t13, R and R['top'])
        check("fixes_data_1_currents_show_both_grid_ages", R and '2 km 3 hours old' in R['out'] and '6 km 3 hours old' in R['out'], [l for l in (R or {}).get('out', '').split('\n') if 'readings' in l])
        R = await plan(pt, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}, day='2026-12-12'); t13b = ((R or {}).get('top') or {}).get('txt', '')
        # Off Mission Beach, first light 06:16:17. The 1.312 nm run at 20 kn takes 3m 56s.
        # Depart 06:13. At 20 kn the longest 8.767 nm leg after sunset
        # ends at 17:11:04 Friday and 17:11:16 Saturday. Return 17:12.
        # Keep a full hour of coverage at each end.
        check("fixes_data_13_tomorrow_covers_predawn_through_return_margin", 'Sat, Dec 12, 5:13 AM to Sat, Dec 12, 6:12 PM' in t13b and 'sunrise to sunset' not in t13b, R and R['top'])
        # 5. the flags go by the rounded numbers the plan prints: 19.6 kn reads "20 kn" and 7.6 ft reads "8 ft", so both are flagged
        await pt.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {'*': {'lo': 6, 'hi': 19.6, 'seas': 2, 'per': 12}}})
        R = await plan(pt, 'Point Loma', rng='25', fc={'kn': 10, 'wave': 0.6, 'gust': 14}, day='2026-12-12')
        check("fixes_data_5_a_spot_at_19_6_kn_reads_20_kn_and_is_flagged_at_the_20_kn_level", R and R['top'].get('cls') == 'rough' and 'wind to 20 kn' in R['top'].get('txt', ''), R and R['top'])
        await pt.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {'*': {'lo': 6, 'hi': 10, 'seas': 7.6, 'per': 12}}})
        R = await plan(pt, 'Point Loma', rng='25', fc={'kn': 10, 'wave': 0.6, 'gust': 14}, day='2026-12-12')
        check("fixes_data_5_a_spot_with_7_6_ft_seas_reads_8_ft_and_is_flagged_at_the_8_ft_level", R and R['top'].get('cls') == 'rough' and 'seas to 8 ft' in R['top'].get('txt', ''), R and R['top'])
        await pt.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {'*': {'lo': 6, 'hi': 19.4, 'seas': 7.4, 'per': 12}}})
        R = await plan(pt, 'Point Loma', rng='25', fc={'kn': 10, 'wave': 0.6, 'gust': 14}, day='2026-12-12')
        check("fixes_data_5_19_4_kn_and_7_4_ft_read_19_and_7_and_are_not_flagged", R and R['top'].get('cls') != 'rough', R and R['top'])
        check("fixes_data_no_page_errors_today_and_rounding", not pt.errs, pt.errs)
        await pt.ctx.close()
        # 4. the spots' forecasts come from the wind map: built 20 hours ago (past the 6 hours the harbor's line allows), a calm spot isn't called
        #    calm, a rough one is still flagged, and both say how old the forecast is
        po = await page(edits={"**/data/wind.json": old_built(20)})
        await po.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {'*': {'lo': 6, 'hi': 8, 'seas': 2, 'per': 12}}})
        R = await plan(po, 'Point Loma', rng='25', fc={'kn': 6, 'wave': 0.6}, day='2026-12-12')
        check("fixes_data_4_a_wind_map_20_hours_old_never_makes_the_first_spot_read_calm", R and R['top'].get('cls') not in ('good', 'breezy') and '20 hours old' in R['top'].get('txt', '') and not banned(R['out']), R and R['top'])
        check("fixes_data_4_each_spots_forecast_line_says_the_wind_maps_age", R and all('20 hours old' in l for l in R['out'].split('\n') if 'Forecast there' in l) and 'Forecast there' in R['out'], [l for l in (R or {}).get('out', '').split('\n') if 'Forecast there' in l])
        await po.evaluate("o => sfcT.plan.fix(o)", {**PIN, 'wx': {'*': {'lo': 27, 'hi': 30, 'seas': 13, 'per': 9}}})
        R = await plan(po, 'Point Loma', rng='25', fc={'kn': 6, 'wave': 0.6}, day='2026-12-12')
        check("fixes_data_4_an_old_rough_spot_forecast_is_still_flagged_and_says_its_age", R and R['top'].get('cls') == 'rough' and 'wind to 30 kn' in R['top'].get('txt', '') and '20 hours old' in R['top'].get('txt', ''), R and R['top'])
        check("fixes_data_no_page_errors_old_wind_map", not po.errs, po.errs)
        await po.ctx.close()
        # 1. currents 15 hours old are never "today's readings" in the plan: it says how old they are
        pc = await page(edits={"**/data/currents.json": cur_end(15)})
        R = await plan(pc, 'Mission Bay', fc={'kn': 6, 'wave': 0.6}, day='2026-12-11'); o1 = (R or {}).get('out', '')
        check("fixes_data_1_currents_15_hours_old_are_not_called_todays_readings_and_their_age_is_said", R and 'Water and currents are today’s readings' not in o1 and '15 hours old' in o1 and not banned(o1),
              [l for l in o1.split('\n') if 'readings' in l or 'old' in l])
        check("fixes_data_no_page_errors_old_currents", not pc.errs, pc.errs)
        await pc.ctx.close()
        check("no_page_errors", not pg.errs, pg.errs)
        await pg.ctx.close(); await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
