"""Paused fish counts in the app (Kyle, Dec 15: "the app keeps showing the last counts with their date and says they're paused, with no
errors"; plans/fishcount-switch.md). data/landings.json carries "paused": true when the switch in daily.yml is off.

Everywhere counts show, with paused data: the last counts, their date, and one line, "Fish counts are paused. Showing the last report
from Dec 8.", with no page errors, no "didn't load" and no empty card:
  - the map's landing pins (the counts and their date; the pin's name says paused) and the landing's card
  - Plan's Fish counts card (its summary and the counts box inside it)
  - with no last copy to carry (an empty paused file), Plan's card and the trip plan say the counts are paused, never that they didn't load
  - the Trip plan's What's biting: recent counts are still used, with the paused line; counts too old to pick by say paused, not "N days old"
With the same data not paused, no paused line shows anywhere.

    python3 tools/run_gate.py --only test_fishcount_paused.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_fishcount_paused.py)"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
from plan_steps import plan_ready
import patient   # waits count the page's own time (tools/patient.py)
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('BAIT_SHOTS', '/tmp/fishcount-paused'); os.makedirs(OUT, exist_ok=True)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")
UTC = datetime.timezone.utc
LINE = "Fish counts are paused. Showing the last report from Dec 8."

def landings(day0, paused):   # three report days ending day0, Point Loma and Mission Bay half-day boats (150 anglers), as in test_plan_biting.py
    d = lambda k: (day0 - datetime.timedelta(days=k)).isoformat()
    rows = [(2, 'hm', '1/2 Day AM', 60, [['Calico bass', 40, 150, ''], ['Bonito', 20, 0, ''], ['Sheephead', 15, 0, '']]),
            (1, 'sf', '1/2 Day PM', 40, [['Calico bass', 20, 60, ''], ['Whitefish', 10, 0, ''], ['Sculpin', 23, 0, '']]),
            (0, 'hm', '1/2 Day AM', 50, [['Calico bass', 29, 55, ''], ['Bonito', 12, 0, ''], ['Sheephead', 13, 0, '']]),
            (0, 'sf', '3/4 Day', 31, [['Yellowtail', 20, 0, ''], ['Bonito', 47, 0, '']]),
            (0, 'dw', '1/2 Day AM', 50, [['Calico bass', 13, 100, ''], ['Whitefish', 7, 0, '']])]
    out = {'v': 1, 'built': (day0 + datetime.timedelta(days=1)).isoformat() + 'T03:15:02+00:00', 'source': 'Fish Reports Network', 'note': 'test',
           'srcs': [{'id': 'sd', 'name': 'SanDiegoFishReports.com', 'url': 'https://www.sandiegofishreports.com/dock_totals/boats.php'}],
           'ports': [{'id': 'pl', 'n': 'Point Loma', 'lat': 32.7228, 'lon': -117.2278}, {'id': 'mb', 'n': 'Mission Bay', 'lat': 32.7643, 'lon': -117.2343}, {'id': 'dp', 'n': 'Dana Point', 'lat': 33.4611, 'lon': -117.6862}],
           'landings': [{'id': 'hm', 'n': 'H&M Landing', 'port': 'pl', 'city': 'San Diego', 'url': 'https://www.sandiegofishreports.com/landings/hm', 'src': 'sd'},
                        {'id': 'sf', 'n': 'Seaforth', 'port': 'mb', 'city': 'San Diego', 'url': 'https://www.sandiegofishreports.com/landings/sf', 'src': 'sd'},
                        {'id': 'dw', 'n': 'Dana Wharf', 'port': 'dp', 'city': 'Dana Point', 'url': 'https://www.sandiegofishreports.com/landings/dw', 'src': 'sd'}],
           'trips': [{'d': d(k), 'l': l, 'b': f'Boat {i}', 't': t, 'a': a, 'f': f} for i, (k, l, t, a, f) in enumerate(rows)], 'have': {'sd': [d(0), d(1), d(2)]}}
    if paused: out['paused'] = True
    return out
EMPTY = {'v': 1, 'paused': True, 'srcs': [], 'ports': [], 'landings': [], 'trips': []}   # paused, and there was no last copy to carry

D0 = datetime.date(2026, 12, 8)
RECENT = datetime.datetime(2026, 12, 9, 20, 0, tzinfo=UTC)    # the counts are a day old
OLD = datetime.datetime(2026, 12, 20, 20, 0, tzinfo=UTC)      # twelve days old: a long pause

PINS = """[...document.querySelectorAll('.landicon')].map(e => ({ t: e.getAttribute('title') || '', lab: e.innerText.replace(/\\s+/g, ' ').trim() }))"""
CARD = """(() => { const c = document.querySelector('#landCard'); return { open: !c.hidden, txt: c.innerText.replace(/\\s+/g, ' ').trim() }; })()"""
PLANCARD = """(() => { const c = document.querySelector('#hpage [data-card=counts]'); if (!c) return null;
  return { hidden: c.hidden, sum: c.querySelector('.hcsum').innerText.replace(/\\s+/g, ' ').trim(), box: document.querySelector('#landBox').textContent.replace(/\\s+/g, ' ').trim(), boxHidden: document.querySelector('#landBox').hidden }; })()"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(now, land):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
            await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            await pg.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(land)))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');")
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
            ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", ports['Mission Bay']); await pg.wait_for_timeout(600)
            return ctx, pg, errs
        async def plan(pg):
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("sfcT.plan.fix({ t: 66, chl: 0.5, cur: { u: 0.1, v: 0.1 }, wx: {} })")
            n0 = await pg.evaluate("sfcT.plan.stamp ? sfcT.plan.stamp() : -1")
            await pg.select_option("#planFish", 'best'); await pg.select_option("#planRange", '15'); await pg.click("#planGo")
            try: await plan_ready(pg, n0)
            except Exception: return None, '', ''
            await pg.wait_for_timeout(300)
            top = await pg.evaluate("document.querySelector('#planOut').innerText.replace(/\\s+/g, ' ')")   # what shows without a tap
            await pg.evaluate("document.querySelectorAll('#planOut details').forEach(d => { d.open = true; })")
            return await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("document.querySelector('#planOut').innerText.replace(/\\s+/g, ' ')"), top
        async def plan_page(pg):
            await pg.evaluate("location.hash = '#plan'")
            try: await pg.wait_for_function("() => ((() => { const c = document.querySelector('#hpage [data-card=counts] .hcsum'); return c && c.innerText.trim() && !/Loading/.test(c.innerText); })())", timeout=20000)
            except Exception: pass
            await pg.wait_for_timeout(300)
            return await pg.evaluate(PLANCARD)
        async def card(pg, pid):
            await pg.evaluate(f"sfcT.landOpen('{pid}'); 0"); await pg.wait_for_timeout(300)
            got = await pg.evaluate(CARD)
            await pg.evaluate("(document.querySelector('#landCard [data-lx]') || { click() {} }).click()"); await pg.wait_for_timeout(200)
            return got
        async def close_in(pg):   # the coast in view shares marks and drops words; close in, each landing has its own mark and count (test_map_labels.py)
            wide, one = await pg.evaluate(PINS), []
            for n, at in (('Point Loma', [32.7228, -117.2278]), ('Mission Bay', [32.7643, -117.2343]), ('Dana Point', [33.4611, -117.6862])):
                await pg.evaluate("at => { sfcT.map.setView(at, 12, { animate: false }); }", at); await pg.wait_for_timeout(500)
                one += [x for x in await pg.evaluate(PINS) if x['t'].startswith(n + ' landings')]
            return wide, one
        bad_words = re.compile(r"didn.t load|couldn.t|error|unavailable", re.I)

        for name, now, paused in (('recent', RECENT, True), ('old', OLD, True), ('not_paused', OLD, False)):
            ctx, pg, errs = await page(now, landings(D0, paused))
            wide, pins = await close_in(pg)
            c = await card(pg, 'mb')
            await pg.screenshot(path=f"{OUT}/fishcount-{name}-card.png")
            P, txt, top = await plan(pg)
            await pg.screenshot(path=f"{OUT}/fishcount-{name}-plan.png")
            pc = await plan_page(pg)
            await pg.screenshot(path=f"{OUT}/fishcount-{name}-plancard.png")
            every = ' '.join([*(x['t'] + ' ' + x['lab'] for x in wide + pins), c['txt'], txt, (pc or {}).get('sum', ''), (pc or {}).get('box', '')])
            if paused:
                check(f"{name}: the map's pins show the last counts", len(pins) == 3 and all(re.search(r'\d+ [a-z]', x['lab']) for x in pins), pins)
                check(f"{name}: each pin's name says the counts are paused", wide and all('paused' in x['t'].lower() for x in wide + pins), wide + pins)
                if name == 'old': check(f"{name}: an old pin shows the report's date", all('Dec 8' in x['lab'] for x in pins), pins)
                check(f"{name}: the landing's card shows the counts, their date and the paused line", c['open'] and ('Tue, Dec 8' in c['txt'] or 'Yesterday' in c['txt']) and LINE in c['txt']
                      and '20 yellowtail' in c['txt'] and '47 bonito' in c['txt'], c)
                check(f"{name}: the card doesn't say the last check couldn't reach the site", "couldn’t reach" not in c['txt'], c)
                check(f"{name}: Plan's Fish counts card shows the counts, their date and the paused line", pc and not pc['hidden'] and 'Dec 8' in pc['sum'] and LINE in pc['sum']
                      and re.search(r'\d+ [a-z]', pc['sum']) and 'didn’t load' not in pc['sum'], pc)
                check(f"{name}: the counts box inside it shows the counts, the date and the paused line", pc and 'Dec 8' in pc['box'] and LINE in pc['box'] and 'Around the Bight' in pc['box'], pc)
                if name == 'recent':
                    check(f"{name}: the Trip plan still uses day-old counts, with the paused line", P and P.get('bite') and P['bite']['anglers'] == 150 and 'Trip comparison' in txt and txt.count(LINE) == 1, (P and P.get('bite'), txt[:900]))
                else:
                    check(f"{name}: counts too old to pick by aren't used, and the plan says they're paused and when the last report was",
                          P and not P.get('bite') and txt.count('Fish counts are paused') == 2 and 'Fish counts are paused' in top and 'near Mission Bay, from Dec 8, is too old to pick by' in top and not re.search(r'counts?.{0,60}\d+ days old', txt), (P and P.get('biteWhy'), txt[:900]))
            else:
                check(f"{name}: no paused line anywhere", 'paused' not in every.lower(), every[:900])
                check(f"{name}: the old counts still read as before (N days old)", 'near Mission Bay is 12 days old' in txt, txt[:600])
            check(f"{name}: no page errors", errs == [], errs)
            check(f"{name}: no error words where counts show", not bad_words.search(' '.join([c['txt'], (pc or {}).get('sum', ''), (pc or {}).get('box', '')])), every[:900])
            await ctx.close()
        late = landings(D0, True); late['trips'] = [dict(t, d='2026-12-06') if t['l'] == 'dw' else t for t in late['trips']]   # Dana Point's last report is two days older than the others'
        ctx, pg, errs = await page(RECENT, late); c = await card(pg, 'dp'); m = await card(pg, 'mb')
        await pg.evaluate("(() => { const s = document.querySelector('#port'), o = [...s.options].find(x => /Dana Point/.test(x.textContent)); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(600)
        pc = await plan_page(pg)
        check("each harbor's paused line gives its own last report's date, on the landing's card", 'the last report from Dec 6.' in c['txt'] and 'Dec 8' not in c['txt'] and LINE in m['txt'], (c, m))
        check("and on Plan's Fish counts card", pc and 'the last report from Dec 6.' in pc['sum'] and 'Dec 8' not in pc['sum'], pc)
        check("the box under it, which shows two dates, doesn't put one date on both", pc and 'Dec 6' in pc['box'] and 'Fish counts are paused. Each count here shows its own date.' in pc['box'] and 'the last report from' not in pc['box'], pc)
        await ctx.close()
        far = landings(D0, True); far['ports'], far['landings'] = far['ports'][2:], far['landings'][2:]; far['trips'] = [t for t in far['trips'] if t['l'] == 'dw']   # paused, and nothing near this harbor
        ctx, pg, errs = await page(RECENT, far); P, txt, top = await plan(pg)
        check("no landing near: the plan still says without a tap that the counts are paused, and that none are near", P and P.get('biteWhy') == 'none' and 'Fish counts are paused.' in top
              and 'No recent counts from the landings near Mission Bay' in top, (P and P.get('biteWhy'), top[:900], txt[-500:]))
        await ctx.close()
        ctx, pg, errs = await page(RECENT, EMPTY)
        pins = await pg.evaluate(PINS); P, txt, top = await plan(pg); pc = await plan_page(pg)
        await pg.screenshot(path=f"{OUT}/fishcount-empty-plancard.png")
        check("empty: no pins, and Plan's card says the counts are paused", pins == [] and pc and not pc['hidden'] and pc['sum'] == 'Fish counts are paused' and pc['boxHidden'], (pins, pc))
        check("empty: the trip plan is made without counts and says they're paused", P and not P.get('bite') and 'Fish counts are paused.' in top, (P and P.get('biteWhy'), top[:900]))
        check("empty: no error words where counts show, and no page errors", errs == [] and not bad_words.search((pc or {}).get('sum', '')), (errs, pc))
        await ctx.close()
        # Start with a full saved copy and an open plan or report using it.
        for change in ('empty', 'one gone', 'late empty', 'late one gone'):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, timezone_id='America/Los_Angeles')
            pg = await ctx.new_page()
            errs, now = [], {'file': landings(D0, True)}
            pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
            async def paused_file(r):
                if now.get('delay'):
                    now['calls'] += 1
                    await asyncio.sleep(11)   # beyond sw.js's nine-second wait for this file
                await r.fulfill(json=now["file"])
            await ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await ctx.route("**/data/landings.json*", paused_file)
            await pg.add_init_script("""localStorage.setItem("sfc.test","1"); navigator.share=async d=>{window.shared=d.text};""")
            await pg.clock.set_fixed_time(RECENT)
            await pg.goto(BASE + "index.html#map")
            await pg.evaluate("navigator.serviceWorker.register('sw.js').then(()=>navigator.serviceWorker.ready).then(()=>0)")
            await pg.reload()
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(1400)
            await pg.select_option("#port", label="Mission Bay", force=True)
            await pg.wait_for_timeout(600)
            P, txt, top = await plan(pg)
            check("transition starts with a report in the plan", P and P.get("bite") and "Dec 8" in txt)
            if change.endswith('one gone'):
                part = landings(D0, True)
                part['ports'] = [x for x in part['ports'] if x['id'] != 'mb']
                part['landings'] = [x for x in part['landings'] if x['id'] != 'sf']
                part['trips'] = [x for x in part['trips'] if x['l'] != 'sf']
            if change == 'late one gone':
                # Leave the old plan visible past the worker fallback. The first tap
                # after plan folding is protected against double-taps for 500 ms.
                async def share():
                    await pg.wait_for_timeout(700)
                    await pg.evaluate("window.shared = ''")
                    await pg.locator("#planShare").click()
                    await pg.wait_for_function("() => !!window.shared", timeout=6000)
                    return await pg.evaluate("window.shared")
                check("visible plan and Share start at 150 anglers", "150 anglers" in txt and "150 anglers" in await share())
                saved = []
                pg.on('response', lambda r: saved.append(r.headers.get('x-sfc-saved')) if '/data/landings.json' in r.url else None)
                now.update(file=part, delay=True, calls=0)
                await pg.evaluate("sfcT.refresh()")
                await pg.wait_for_function("""async () => {
                    const hit = await caches.match('data/landings.json', {cacheName:'sfc-data', ignoreSearch:true});
                    return hit && (await hit.json()).trips.length === 3;
                }""", timeout=20000)
                await pg.wait_for_timeout(3700)
                check("one delayed partial withdrawal, saved response first", now['calls'] == 1 and any(saved))
                now['delay'] = False
                dropped = not await pg.evaluate("sfcT.plan.last() || !!document.querySelector('#planShare')")
                check("late withdrawal drops the old plan and Share", dropped and
                      '150 anglers' not in await pg.locator('#planOut').inner_text())
                if dropped:
                    P, txt, top = await plan(pg)
                    out = await share()
                    check("visible plan and Share now use 110 anglers", "110 anglers" in txt and
                          "110 anglers" in out and "150 anglers" not in txt + out)
                check("no page errors after late withdrawal", not errs, errs[:2])
                await ctx.close()
                continue
            await pg.evaluate("location.hash='#map'")
            await pg.wait_for_timeout(400)
            await pg.evaluate("sfcT.landOpen('mb');0")
            cache = """async()=>{const r=await (await caches.open('sfc-data')).match('data/landings.json',{ignoreSearch:true});
                if(!r) return -1; const data=await r.json();return data.paused ? data.trips.length : -2}"""
            check("old count card open and full copy saved", (await pg.evaluate(CARD))["open"] and await pg.evaluate(cache) > 0)
            if change == 'one gone':
                await pg.evaluate("sfcT.refresh()")
                await pg.wait_for_timeout(550)
                check("same report keeps the open plan", await pg.evaluate("!!sfcT.plan.last() && !!document.querySelector('#planShare')"))
                now["file"] = part
                await pg.evaluate("sfcT.refresh()")
                await pg.wait_for_timeout(700)
                pins = await pg.evaluate(PINS)
                check("one withdrawn report closes its card", not (await pg.evaluate(CARD))["open"])
                check("a plan made with that report cannot still be shared", not await pg.evaluate("sfcT.plan.last() || !!document.querySelector('#planShare')"))
                left = [await card(pg, pid) for pid in ('pl', 'dp')]
                check("the two other reports remain available", await pg.evaluate(cache) == 3 and pins and
                      all(got['open'] and town in got['txt'] for got, town in zip(left, ('Point Loma', 'Dana Point'))))
                check("no page errors on withdrawal", not errs, errs[:2])
                await ctx.close()
                continue
            now.update(file=EMPTY, delay=change == 'late empty', calls=0)
            await pg.evaluate("sfcT.refresh()")
            if now['delay']:
                # The saved report answered first. Let the original, delayed answer reach the worker.
                await pg.wait_for_function("""async () => {
                    const hit = await caches.match('data/landings.json', {cacheName:'sfc-data', ignoreSearch:true});
                    return hit && (await hit.json()).trips.length === 0;
                }""", timeout=20000)
                await pg.wait_for_timeout(3700)
                check("no second request after fallback", now['calls'] == 1)
                now['delay'] = False
            await pg.wait_for_timeout(700)
            check("refresh clears pins and any old count card", not await pg.evaluate(PINS) and not (await pg.evaluate(CARD))["open"])
            check("the offline cache now holds the empty paused file", await pg.evaluate(cache) == 0)
            check("the old plan and Share are gone", not await pg.evaluate("sfcT.plan.last() || !!document.querySelector('#planShare')") and
                  'Fish counts are paused.' in await pg.locator("#planOut").text_content())
            pc = await plan_page(pg)
            check("Plan drops the old box and names the pause", pc and pc["sum"] == "Fish counts are paused" and pc["boxHidden"])
            await ctx.set_offline(True)
            await pg.reload(wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
            await pg.wait_for_timeout(900)
            pc = await plan_page(pg)
            check("paused after reopening offline", pc and pc["sum"] == "Fish counts are paused" and not await pg.evaluate(PINS))
            P, txt, top = await plan(pg)
            check("offline plan uses no counts", P and not P.get('bite') and 'Fish counts are paused.' in top)
            await pg.evaluate("document.querySelector('#planShare')?.click()")
            await pg.wait_for_timeout(400)
            share = await pg.evaluate("window.shared || ''")
            check("new offline Share includes no old report", "Saltwater Dashboard" in share and LINE not in share and "20 yellowtail" not in share.lower())
            check("no page errors on transition", not errs, errs[:2])
            await ctx.close()
        # on again while no site answers ("held", landings.py): a phone that saved the paused copy loses the paused line, and the old counts keep their date
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); errs = []; now = {'file': landings(D0, True)}
        pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        async def counts(r): await r.fulfill(status=200, content_type='application/json', body=json.dumps(now['file']))
        await ctx.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await ctx.route("**/data/landings.json*", counts)
        await pg.add_init_script("localStorage.setItem('sfc.test', '1');"); await pg.clock.set_fixed_time(OLD + datetime.timedelta(days=20))   # 32 days after the newest count
        await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.evaluate("navigator.serviceWorker.register('sw.js').then(() => navigator.serviceWorker.ready).then(() => 0)"); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
        first = await card(pg, 'mb'); sw = await pg.evaluate("!!navigator.serviceWorker.controller")
        held = landings(D0, False); held['held'] = True; held['srcs'][0]['stale'] = True; now['file'] = held
        await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500); c = await card(pg, 'mb'); pc = await plan_page(pg)
        await pg.screenshot(path=f"{OUT}/fishcount-held.png")
        check("on again with no site answering: the phone that saved the paused copy stops saying paused, and the counts keep their date", sw and LINE in first['txt'] and 'paused' not in (c['txt'] + pc['sum'] + pc['box']).lower() and 'Tue, Dec 8' in c['txt']
              and 'the last check couldn’t reach the site, so these may be behind' in c['txt'] and 'Dec 8' in pc['sum'], (sw, first, c, pc))
        empty = dict(EMPTY, held=True); del empty['paused']; now['file'] = empty
        await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500); pc = await plan_page(pg)
        check("on again with no counts at all: nothing says paused, and no page errors", 'paused' not in (pc['sum'] + pc['box']).lower() and errs == [], (pc, errs))
        await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ''))
    sys.exit(1 if fails else 0)

asyncio.run(main())
