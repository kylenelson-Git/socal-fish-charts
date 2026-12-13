"""What the app says about a chart built without NOAA's sharp map (SFC_BLEND_FALLBACK, Dec 13, 2026; tools/test_blend_fallback.py
checks the pipeline side). The pinned app.json is served as such a build makes it (no sharp days, stats.src "blend" and the
blend's day, no breaks, the build's heads-up line), and, as a control, as it is. Checked on a phone-size screen:
  - Home's chip and the stamp say "Temps <blend day> · blend", never a sharp day, and the chip has the warning look;
  - the map's Temps line leads with the heads-up (⚠️), its folded summary carries ⚠️, the legend says "blend, no sharp map";
  - Plan's Today facts say the sharp map is not in this build; "Latest satellite" says there are no sharp days in this build;
  - a trip plan for an open-water fish says no breaks are drawn and scores no spot on a break;
  - the control (the normal chart) shows none of these words; no page errors either way; no "AI", "safe" or "go" words added.
The deploy runs this on the minified build: nothing here depends on app.js's exact text.
    python3 tools/run_gate.py --only test_blend_fallback_app.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_blend_fallback_app.py)"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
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
            async def served(route):
                resp = await route.fetch(); body = json.loads(await resp.text()); change(body); await route.fulfill(response=resp, body=json.dumps(body))
            await pg.route("**/data/app.json", served)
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
            await pg.evaluate("document.querySelector('#modes [data-mode=temps]').click()"); await pg.wait_for_timeout(800)
            r['stamp'] = await pg.evaluate("document.querySelector('#stamp').textContent")
            r['note'] = await pg.evaluate("document.querySelector('#tbNote').textContent"); r['warn'] = await pg.evaluate("document.querySelector('#tbNote').classList.contains('warn')")
            r['legend'] = await pg.evaluate("document.querySelector('#legend').innerText")
            await pg.screenshot(path=f"{OUT}/{tag}-temps.png")
            await pg.evaluate("document.querySelector('#dayBar .barfold').click()"); await pg.wait_for_timeout(300)
            r['fold'] = await pg.evaluate("document.querySelector('#dayBar .barsum').textContent")
            await pg.evaluate("document.querySelector('#dayBar .barfold').click()"); await pg.wait_for_timeout(200)
            await pg.evaluate("document.querySelector('#srcPick [data-src=sat]').click()"); await pg.wait_for_timeout(900)
            r['toast'] = await pg.evaluate("(document.querySelector('#toast') || {}).textContent || ''")
            await pg.evaluate("document.querySelector('#srcPick [data-src=best]').click()"); await pg.wait_for_timeout(300)
            # Plan: Today's facts and a trip plan for yellowtail (an open-water fish: breaks count for it)
            await pg.evaluate("(document.querySelector('.tabs [data-tab=today]') || document.querySelector('.tabs [data-tab=trip]')).click()"); await pg.wait_for_timeout(500)
            r['facts'] = await pg.evaluate("document.querySelector('#facts').innerText")
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(fc(now))])
            n0 = await pg.evaluate("sfcT.plan.stamp()")
            fish = await pg.evaluate("[...document.querySelectorAll('#planFish option')].map(o => o.value).find(v => /yellowtail/i.test(v)) || 'best'")
            await pg.select_option("#planFish", fish); await pg.select_option("#planRange", await pg.evaluate("[...document.querySelectorAll('#planRange option')].map(o => o.value).pop()"))
            await pg.click("#planGo")
            try: await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n0, timeout=45000)
            except Exception: pass
            await pg.wait_for_timeout(300)
            r['plan'] = await pg.evaluate("document.querySelector('#planOut').innerText"); P = await pg.evaluate("sfcT.plan.last()") or {}
            r['brkSpots'] = sum(1 for s in (P.get('all') or []) + (P.get('spots') or []) if s.get('brk') or any('temperature break' in w for w in s.get('why') or []))
            await pg.evaluate("document.querySelector('#planBox').scrollIntoView()"); await pg.screenshot(path=f"{OUT}/{tag}-plan.png")
            await ctx.close(); return r

        B = await run(blend, "blend"); N = await run(same, "normal")
        print(json.dumps({'blend': {k: v for k, v in B.items() if k not in ('plan', 'facts')}, 'normal': {k: v for k, v in N.items() if k not in ('plan', 'facts')}}, ensure_ascii=False)[:2500])
        check("no_page_errors", not B['errs'] and not N['errs'], (B['errs'], N['errs']))
        check("home_chip_says_blend_day_and_looks_like_a_warning", B['chip'] and B['chip']['t'] == 'Temps Dec 10 · blend' and B['chip']['old'], B['chip'])
        check("control_home_chip_sharp_day_no_blend", N['chip'] and N['chip']['t'] == 'Temps Dec 9' and 'blend' not in N['chip']['t'], N['chip'])
        check("stamp_says_blend", B['stamp'].startswith('Temps Dec 10 · blend'), B['stamp'])
        check("temps_line_leads_with_the_heads_up", B['warn'] and B['note'].startswith('⚠️ No sharp satellite map'), B['note'])
        check("folded_summary_has_the_warning_sign", B['fold'].startswith('⚠️') and 'Best guess' in B['fold'], B['fold'])
        check("legend_says_blend_no_sharp_map", 'blend, no sharp map' in B['legend'], B['legend'])
        check("control_legend_plain", 'blend' not in N['legend'] and 'sharp' not in N['legend'], N['legend'])
        check("latest_satellite_says_no_sharp_days_this_build", 'No sharp satellite days in this build' in B['toast'], B['toast'])
        check("today_facts_say_the_sharp_map_is_not_in_this_build", re.search(r"Sharp satellite\s*not in this build", B['facts']), B['facts'][:400])
        check("control_today_facts_show_the_sharp_days", re.search(r"Sharp satellite\s*Dec 4.Dec 9", N['facts']), N['facts'][:400])
        check("plan_says_no_breaks_today", 'No temperature breaks today' in B['plan'], B['plan'][:600])
        check("plan_scores_no_spot_on_a_break", B['brkSpots'] == 0, B['brkSpots'])
        check("control_plan_has_no_blend_note", 'No temperature breaks today' not in N['plan'] and N['plan'].strip() != '', N['plan'][:300])
        added = " ".join([B['note'], B['legend'], B['toast'], B['chip']['t'] if B['chip'] else '', re.sub(r"(?i)\bGo to\b", "", B['plan'])])
        check("no_go_safe_or_ai_words", not [w for w in BANNED if re.search(w, added, re.I)], [w for w in BANNED if re.search(w, added, re.I)])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed")
    if fails: print("FAILED:", fails)
    sys.exit(1 if fails else 0)
asyncio.run(main())
