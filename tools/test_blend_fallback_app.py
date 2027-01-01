"""What the app says about a chart built without NOAA's sharp map (SFC_BLEND_FALLBACK, Dec 13, 2026; tools/test_blend_fallback.py
checks the pipeline side). The pinned app.json is served as such a build makes it (no sharp days, stats.src "blend" and the
blend's day, no breaks, the build's heads-up line), and, as a control, as it is. Checked on a phone-size screen:
  - Home's chip and the stamp say "Temps <blend day> · <age> · blend", never a sharp day; yesterday's isn't marked old (by age only, Dec 23);
  - the map's Temps line says it's the blend, with no breaks; with the panel closed the label at the top carries the heads-up sign; the legend says "blend, no sharp map";
  - Plan's Today facts say the sharp map is not in this build; "Latest satellite" says there are no sharp days in this build;
  - a trip plan for an open-water fish says no breaks are drawn and scores no spot on a break;
  - (review, Dec 13) the tap readout names the blend; a fish tip that points at the break lines says there are none today;
    the plan's "beat NOAA's forecast" line isn't claimed for a blend chart; a catch logged now saves its water temperature's
    source ("blend"); the accuracy page says how many blend-chart checks its score leaves out (and nothing when there are none);
  - the control (the normal chart) shows none of these words; no page errors either way; no "AI", "safe" or "go" words added.
The deploy runs this on the minified build: nothing here depends on app.js's exact text.
    python3 tools/run_gate.py --only test_blend_fallback_app.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_blend_fallback_app.py)"""
import asyncio, datetime, json, os, re, sys
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
# Dec 13 evening (Kyle's icons): the app draws its emoji as icons (<i class="ic ic-<name>">). Every read of the page first reads each icon
# back as the emoji it stands for, so these checks still see the same symbol in the same place.
ICON_AS_TEXT = """(() => { const M = { alert: '⚠️', temps: '🌡️', wind: '🌬️', water: '🟢', chart: '🗺️', tide: '🌙' };
  for (const i of document.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })()"""
from playwright.async_api import Page as _Page
_evaluate = _Page.evaluate
async def _evaluate_icons(self, expression, arg=None):
    try: await _evaluate(self, ICON_AS_TEXT)
    except Exception: pass
    return await _evaluate(self, expression, arg)
_Page.evaluate = _evaluate_icons
OUT = os.environ.get('BLEND_SHOTS', '/tmp/blend-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # where the gate starts the clock (the pinned data's moment)
HEAD = ("No sharp satellite map since Wed Dec 9, 8:00 AM: NOAA’s server hasn’t delivered it and the last copy is over 72 hours old. "
        "This chart is NASA’s smoother gap-free blend tuned to the buoys, so temperature breaks aren’t drawn and it’s less sure away from the buoys.")
def blend(d):   # the pinned chart as a build without the sharp map writes it (pipeline: big_model, big_export, make_app_data, heads)
    d["sdays"] = []; d["brk"] = []; d["stats"].update(fromSharp=None, src="blend", blendDay="2026-12-10", w=0.0); d["heads"] = [HEAD]; d["asof"] = d["built"]
def same(d): pass
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)
BANNED = [r"no[- ]?go", r"\bsafe\b", r"\bAI\b", r"\bgo\b"]
def fc(now):   # a calm Weather Service forecast for the plan, in its own units
    t0 = now - now % 86400000; ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(80)]
    return {'at': now - 3600000, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(6 * 1.852), 'gust': ser(8 * 1.852), 'dir': ser(270), 'wave': ser(.6), 'per': ser(12), 'swell': ser(.5), 'swellDir': ser(280)}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def run(change, tag):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(json={"type": "FeatureCollection", "updated": FIX.isoformat(), "features": []}, headers={"Access-Control-Allow-Origin": "*"}))   # no warnings, so the map's label is about the temperatures alone
            async def served(route):
                resp = await route.fetch(); body = json.loads(await resp.text()); change(body); await route.fulfill(response=resp, body=json.dumps(body))
            await pg.route("**/data/app.json", served)
            await pg.route("**/data/curfc.json", lambda r: r.abort())   # no current forecast: the plan's next-day line is the "beat NOAA's forecast" one
            await pg.route("**/data/history.json", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'built': '2026-12-11T19:35Z', 'note': '', 'days': []}))
                           if change is blend else r.continue_())
            await pg.add_init_script("""localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: 2 })); localStorage.setItem('sfc.portSet', '1');""")
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            r = {'errs': errs}
            # Home (a harbor already picked): the chip over the temperature picture
            r['chip'] = await pg.evaluate("(() => { const c = document.querySelector('#ageChip'); return c && !c.hidden ? { t: c.querySelector('.ht').textContent, old: c.classList.contains('old') } : null; })()")
            await pg.screenshot(path=f"{OUT}/{tag}-home.png")
            # the map, Temps
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
            await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(800)
            r['stamp'] = await pg.evaluate("document.querySelector('#stamp').textContent")
            await pg.click('#btnLayers'); await pg.wait_for_timeout(300); r['note'] = await pg.evaluate("document.querySelector('#tbNote').textContent"); r['warn'] = await pg.evaluate("document.querySelector('#tbNote').classList.contains('warn')")
            r['legend'] = await pg.evaluate("(e => { e.click(); document.querySelector('#tempColors [data-key]').click(); const t = e.innerText; e.click(); return t; })(document.querySelector('#legend'))")   # the whole key: tap the scale, then Map key
            await pg.screenshot(path=f"{OUT}/{tag}-temps.png")
            await pg.click('#optClose'); await pg.wait_for_timeout(300); r['fold'] = await pg.evaluate("(e => e.getClientRects().length > 0 && (e.querySelector('.ic-alerts, .ic-warn, svg, .ic') || /⚠/.test(e.textContent)) && e.innerText)(document.querySelector('#stamp'))")   # with the panel closed, the label at the top still says it
            await pg.evaluate("document.querySelector('#tempsDay').click()"); await pg.wait_for_timeout(900)
            r['row'] = await pg.evaluate("[document.querySelector('#tempsDay').textContent, document.querySelector('#wbShelf').innerText].join(' / ')"); await pg.screenshot(path=f"{OUT}/{tag}-row.png")
            await pg.evaluate("document.querySelector('#tempsDay').click()"); await pg.wait_for_timeout(300)
            # Plan: Today's facts and a trip plan for yellowtail (an open-water fish: breaks count for it)
            await pg.evaluate("(document.querySelector('.tabs [data-tab=today]') || document.querySelector('.tabs [data-tab=trip]')).click()"); await pg.wait_for_timeout(500)
            r['facts'] = await pg.evaluate("document.querySelector('#facts').innerText")
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(fc(now))])
            n0 = await pg.evaluate("sfcT.plan.stamp()")
            fish = await pg.evaluate("[...document.querySelectorAll('#planFish option')].map(o => o.value).find(v => /yellowtail/i.test(v)) || 'best'")
            await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", await pg.evaluate("[...document.querySelectorAll('#planRange option')].map(o => o.value).pop()"))
            await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: pass
            await pg.wait_for_timeout(300)
            r['plan'] = await pg.evaluate("document.querySelector('#planOut').innerText"); P = await pg.evaluate("sfcT.plan.last()") or {}
            r['brkSpots'] = sum(1 for s in (P.get('all') or []) + (P.get('spots') or []) if s.get('brk') or any('temperature break' in w for w in s.get('why') or []))
            await pg.evaluate("document.querySelector('#planBox').scrollIntoView()"); await pg.screenshot(path=f"{OUT}/{tag}-plan.png")
            # the tap readout, the fish tips, a catch's saved conditions, the accuracy page's line
            await pg.evaluate("sfcT.num.tap(32.95, -117.75)"); await pg.wait_for_timeout(400)
            r['tap'] = await pg.evaluate("(document.querySelector('#rdWater') || {}).textContent || ''")
            r['tipOff'] = await pg.evaluate("sfcT.num.tip('offshore')"); r['tipBf'] = await pg.evaluate("sfcT.num.tip('bluefin')"); r['tipYt'] = await pg.evaluate("sfcT.num.tip('yellowtail')")
            r['sst'] = await pg.evaluate("sfcT.num.cond(32.95, -117.75).then(c => c.sst || null)")
            A = {'v': 1, 'since': '2026-11-01T00:00Z', 'built': '2026-12-11T18:00Z', 'w': {'30': {'temp': {'n': 300, 'in': 91}}}}
            r['acc'] = await pg.evaluate("A => sfcT.num.accHtml(A)", A)
            A['w']['30']['tempBlend'] = {'n': 24, 'in': 70.8}
            r['accB'] = await pg.evaluate("A => sfcT.num.accHtml(A)", A)
            await ctx.close(); return r

        B = await run(blend, "blend"); N = await run(same, "normal")
        print(json.dumps({'blend': {k: v for k, v in B.items() if k not in ('plan', 'facts')}, 'normal': {k: v for k, v in N.items() if k not in ('plan', 'facts')}}, ensure_ascii=False)[:2500])
        check("no_page_errors", not B['errs'] and not N['errs'], (B['errs'], N['errs']))
        check("home_chip_says_blend_and_yesterdays_isnt_old", B['chip'] and B['chip']['t'] == 'Temps Dec 10 · 1 day old · blend' and not B['chip']['old'], B['chip'])
        check("control_home_chip_sharp_day_no_blend", N['chip'] and N['chip']['t'] == 'Temps Dec 9 · 2 days old' and 'blend' not in N['chip']['t'], N['chip'])
        check("stamp_says_blend", B['stamp'].startswith('Temps Dec 10 · 1 day old · blend'), B['stamp'])
        check("temps_line_leads_with_the_blend_and_no_breaks", not B['warn'] and re.match(r"NASA’s gap-free blend \(Dec 10, 1 day old\), no sharp map or breaks", B['note'].strip()), B['note'])
        check("with_the_panel_closed_the_label_in_sight_has_the_warning_sign_and_says_blend", B['fold'] and 'blend' in B['fold'], B['fold'])
        check("legend_says_blend_no_sharp_map", 'blend, no sharp map' in B['legend'], B['legend'])
        check("control_legend_plain", 'blend' not in N['legend'] and 'sharp map' not in N['legend'], N['legend'])   # (the key names sharp breaks now)
        check("the_row_of_days_names_the_blends_day_not_today",
              'Best guessDec 10' in B['row'] and 'Latest map from Dec 10' in B['row']
              and re.search(r'\bLatest\s+Dec 10\b', B['row']) and 'Today' not in B['row'], B['row'])
        check("today_facts_say_the_sharp_map_is_not_in_this_build", re.search(r"Sharp satellite\s*not in this build", B['facts']), B['facts'][:400])
        check("control_today_facts_show_the_sharp_days", re.search(r"Sharp satellite\s*Dec 4.Dec 9", N['facts']), N['facts'][:400])
        check("plan_says_no_breaks_today", 'No temperature breaks today' in B['plan'], B['plan'][:600])
        check("plan_scores_no_spot_on_a_break", B['brkSpots'] == 0, B['brkSpots'])
        check("control_plan_has_no_blend_note", 'No temperature breaks today' not in N['plan'] and N['plan'].strip() != '', N['plan'][:300])
        check("tap_readout_names_the_blend", 'NASA’s blend tuned to the buoys' in B['tap'] and 'no sharp map' in B['tap'], B['tap'])
        check("control_tap_readout_best_guess", 'best guess' in N['tap'] and 'blend' not in N['tap'], N['tap'])
        check("tips_that_point_at_break_lines_say_there_are_none_today", B['tipOff'].startswith('⚠️ No break lines today') and B['tipBf'].startswith('⚠️ No break lines today'), (B['tipOff'][:120], B['tipBf'][:120]))
        check("tips_without_break_lines_unchanged", B['tipYt'] == N['tipYt'] and 'No break lines' not in B['tipYt'], B['tipYt'][:120])
        check("control_tips_plain", 'No break lines' not in N['tipOff'] + N['tipBf'] and N['tipOff'].startswith('White lines with dark edges'), N['tipOff'][:120])
        # Neither product has evidence here for a comparative forecast claim.
        check("plan_distinguishes_the_two_temperature_sources",
              'Water temperatures are from Dec 9, 2 days old' in N['plan'] and 'NASA’s blend tuned to the buoys' not in N['plan']
              and 'NASA’s blend tuned to the buoys' in B['plan'] and 'Water temperatures are from Dec 10, 1 day old' in B['plan'])
        check("plan_has_no_unverified_next_day_claim_for_either_chart",
              all('beat NOAA’s forecast' not in q['plan'] and 'does not predict trip-day water temperatures' in q['plan'] for q in (N, B)),
              (N['plan'][-400:], B['plan'][-400:]))
        check("catch_saves_the_water_temperatures_source", B['sst'] and B['sst'].get('src') == 'blend' and B['sst'].get('day') == '2026-12-10', B['sst'])
        check("control_catch_sst_sharp_day_no_src", N['sst'] and 'src' not in N['sst'] and N['sst'].get('day') == '2026-12-09', N['sst'])
        check("accuracy_page_says_how_many_blend_checks_it_leaves_out_with_no_percentage", 'Left out of the water temperature checks: 24' in B['accB'] and '71%' not in B['accB'] and 'Left out of' not in B['acc'], (B['accB'][-400:], B['acc'][-200:]))
        check("accuracy_page_hides_the_temperature_and_blend_percentages", not re.search(r'\b(91|71)\s*%', re.sub(r'<[^>]+>', ' ', B['acc'] + B['accB'] + N['acc'] + N['accB'])), (B['accB'][:700]))
        added = " ".join([B['note'], B['legend'], B['row'], B['tap'], B['tipOff'], B['chip']['t'] if B['chip'] else '', re.sub(r"(?i)\bGo to\b", "", B['plan'])])
        check("no_go_safe_or_ai_words", not [w for w in BANNED if re.search(w, added, re.I)], [w for w in BANNED if re.search(w, added, re.I)])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed")
    if fails: print("FAILED:", fails)
    sys.exit(1 if fails else 0)
asyncio.run(main())
