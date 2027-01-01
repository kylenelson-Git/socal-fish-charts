"""Home's readings age as the app intends while the app stays open (home.js lineCells, drawPicture; redrawn every minute on Home).
The page's clock starts at the pinned data's moment and is moved on 1, 6 and 30 hours after load; at each, Home's cells and the Map card's date chip
are read back:
  - Wind, Waves, Water (the nearest buoy within 25 nm): plain while the reading is 1.5 hours old or less (OLD_H); past that the cell says "N h old" in the
    old style; past 12 hours the buoy is dropped: Wind and Waves show "—", "Over 12 h old", and Water falls back to the temperature map at the harbor
    ("Satellite, <day>"), old when the temps are (tempsOld);
  - Tide: the next predicted high or low, including day on rollover, unavailable when exhausted.
  - the Map card's chip (#ageChip): "Temps <day>", ages in Pacific days. A verified look from yesterday is still fresh.
Point Loma: its buoys are fresh at the pinned moment (0.5 to 1.5 h) and its current 3 h old. data/app.json is served with today's sharp map
(stats.fromSharp = the pinned day, no build notes) so the chip starts fresh; its asof (10:55 UTC) makes the chart 9.3 h old at the pinned moment.
Waits are plain polls on page.evaluate: frame-based waits stall under a pinned clock.
    python3 tools/run_gate.py --only test_home_aging.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_home_aging.py)"""
import asyncio, datetime, json, re, sys, time
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment (12:15 PM in San Diego)
PORT = 3   # Point Loma
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
READ = """(() => { const cells = {}; for (const c of document.querySelectorAll('#line .hcell')) { const s = c.querySelector('.hsub');
    cells[c.querySelector('.hlab').textContent.replace('Next tide', 'Tide')] = { value: c.querySelector('.hval').textContent, sub: s.textContent, old: s.classList.contains('old'), color: getComputedStyle(s).color }; }
  const chip = document.querySelector('#ageChip');
  return { cells, line: document.querySelector('#line').getAttribute('aria-label') || '', now: Date.now(), cur: window.sfcT && sfcT.home ? sfcT.home.cur : null,
    chip: chip.hidden ? null : { text: chip.innerText.trim(), old: chip.classList.contains('old'), bg: getComputedStyle(chip).backgroundColor } }; })()"""
AGE = re.compile(r"^(\d+) h old$")

async def main():
    t0 = time.monotonic()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
        pg = await ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await pg.clock.install(time=FIX)   # time runs on from the pinned moment; fast_forward moves it on
        await pg.route("**/sw.js", lambda r: r.abort())
        await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        async def fresh_temps(route):   # today's sharp map, no build notes: the chip starts fresh
            resp = await route.fetch(); body = json.loads(await resp.text())
            body['stats']['fromSharp'] = FIX.strftime('%Y-%m-%d'); body['heads'] = []
            await route.fulfill(response=resp, body=json.dumps(body))
        await pg.route("**/data/app.json*", fresh_temps)
        await pg.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: %d })); localStorage.setItem('sfc.ver', JSON.stringify('0.28.0')); } catch (e) {}" % PORT)
        levels = {"predictions":[{"type":"H","v":"3.3","t":"2026-12-11 13:05"},
                                {"type":"L","v":"-0.9","t":"2026-12-11 17:35"},
                                {"type":"H","v":"4.1","t":"2026-12-12 03:00"},
                                {"type":"L","v":None,"t":"2026-12-11 12:25"},
                                {"type":"H","v":" ","t":"2026-12-12 23:15"}]}
        await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(json=levels,headers={"Access-Control-Allow-Origin":"*"}))
        await pg.goto(BASE + "index.html")
        for _ in range(600):   # a plain poll
            if await pg.evaluate("document.body.dataset.ready === '1' && document.querySelectorAll('#line .hcell').length >= 4 && !document.querySelector('#ageChip').hidden"): break
            await asyncio.sleep(0.1)
        # the buoys (data/now.json) and the tide come after the page is up, on a slow machine seconds after: until their cells are filled, 20 s at most. The checks decide
        # (20 s is under the line's minute, so an app that doesn't redraw when they come still fails)
        for _ in range(200):
            if await pg.evaluate("(v => ['Wind', 'Waves', 'Tide'].every(k => v[k] && v[k] !== '—'))(Object.fromEntries([...document.querySelectorAll('#line .hcell')].map(c => [c.querySelector('.hlab').textContent.replace('Next tide', 'Tide'), c.querySelector('.hval').textContent])))"): break
            await asyncio.sleep(0.1)
        await asyncio.sleep(1)
        st = {0: await pg.evaluate(READ)}
        check("home_is_up_on_point_loma_with_its_four_cells", st[0]['cur'] == 'home' and set(st[0]['cells']) == {'Wind', 'Waves', 'Water', 'Tide'}, st[0])
        for gone, h in ((0, 1), (1, 6), (6, 30)):
            await pg.clock.fast_forward((h - gone) * 3600000)   # fires the minute's redraw once
            want = FIX.timestamp() * 1000 + h * 3600000; r = None
            for _ in range(100):   # until the redraw after the jump has run (the line is redrawn every minute on Home)
                r = await pg.evaluate(READ)
                if r['now'] >= want: break
                await asyncio.sleep(0.1)
            await asyncio.sleep(1.2); st[h] = await pg.evaluate(READ)
        c = {h: s['cells'] for h, s in st.items()}
        age = lambda cell: int(AGE.match(cell['sub']).group(1)) if cell and AGE.match(cell['sub']) else None

        # at load: every reading fresh, plain; the chip fresh
        for k in ('Wind', 'Waves', 'Water', 'Tide'):
            check(f"at_load_{k.lower()}_is_plain", c[0][k]['value'] != '—' and not c[0][k]['old'] and age(c[0][k]) is None, c[0][k])
        check("at_load_the_map_cards_chip_says_todays_temps_and_is_not_old", st[0]['chip'] and st[0]['chip']['text'] == 'TEMPS DEC 11 · TODAY' and not st[0]['chip']['old'], st[0]['chip'])

        # +1 h: the buoys past 1.5 h say their age, old style; the next tide has changed
        for k in ('Wind', 'Waves', 'Water'):
            check(f"plus_1h_{k.lower()}_says_its_age_in_the_old_style", c[1][k]['value'] == c[0][k]['value'] and c[1][k]['old'] and age(c[1][k]) in (2, 3), c[1][k])
            check(f"plus_1h_{k.lower()}_old_style_looks_different", c[1][k]['color'] != c[0][k]['color'], [c[0][k]['color'], c[1][k]['color']])
        check("at_load_next_high", c[0]['Tide']['value']=='HIGH' and c[0]['Tide']['sub']=='3.3 ft' and '1:05 PM' in st[0]['line'], st[0])
        check("plus_1h_next_low_including_negative_height", c[1]['Tide']['value']=='LOW' and c[1]['Tide']['sub']=='-0.9 ft' and '5:35 PM' in st[1]['line'] and 'minus 0.9 feet' in st[1]['line'], st[1])
        check("plus_1h_chip_still_fresh", st[1]['chip'] and not st[1]['chip']['old'], st[1]['chip'])

        # +6 h: the buoys 5 h older than at +1; the next high is tomorrow
        for k in ('Wind', 'Waves', 'Water'):
            check(f"plus_6h_{k.lower()}_is_5h_older", c[6][k]['old'] and age(c[6][k]) is not None and age(c[1][k]) is not None and age(c[6][k]) - age(c[1][k]) == 5, [c[1][k], c[6][k]])
        check("plus_6h_tomorrows_high_shows_day", c[6]['Tide']['value']=='HIGH' and c[6]['Tide']['sub']=='4.1 ft' and 'Sat 3:00 AM' in st[6]['line'], st[6])
        check("plus_6h_chip_still_fresh_chart_15h_old", st[6]['chip'] and not st[6]['chip']['old'], st[6]['chip'])

        # +30 h: the buoys past 12 h are dropped; Water falls back to the map; no remaining tide predictions. Yesterday's satellite look on the newest
        # chart is 1 day old, so nothing is marked old: the age counts from the look, not from the build (Tester fixes 1; it was the build's 24 hours)
        for k in ('Wind', 'Waves'):
            check(f"plus_30h_{k.lower()}_reading_over_12h_is_dropped", c[30][k]['value'] == '—' and c[30][k]['sub'] == 'Over 12 h old' and c[30][k]['old'], c[30][k])
        check("plus_30h_water_falls_back_to_the_map_and_yesterdays_look_is_not_old", c[30]['Water']['value'] != '—' and c[30]['Water']['sub'] == 'Satellite, Dec 11' and not c[30]['Water']['old'], c[30]['Water'])
        check("plus_30h_past_or_malformed_predictions_cannot_be_a_zero_tide", c[30]['Tide']['value']=='—' and c[30]['Tide']['sub']=='No data' and 'next tide unavailable' in st[30]['line'], st[30])
        check("plus_30h_chip_counts_from_the_look_not_the_build", st[30]['chip'] and st[30]['chip']['text'] == 'TEMPS DEC 11 · 1 DAY OLD' and not st[30]['chip']['old'], [st[0]['chip'], st[30]['chip']])
        check("the_clock_moved_as_asked", all(abs(st[h]['now'] - (FIX.timestamp() * 1000 + h * 3600000)) < 120000 for h in st), {h: st[h]['now'] for h in st})
        # Delay the first harbor until after the second has saved a real zero.
        # Use the normal harbor selector. Nothing leaves the offline fixture.
        await pg.evaluate("""async () => {
          const normal = window.fetch;
          window.tideWait = {};
          window.fetch = (url, ...args) => {
            const u = new URL(url.url || url, location.href);
            if (u.hostname!=='api.tidesandcurrents.noaa.gov' || u.searchParams.get('interval')!=='hilo') return normal(url,...args);
            return new Promise(done => {
              tideWait[u.searchParams.get('station')] = (type,v) => done(new Response(JSON.stringify({
                predictions:[{t:'2026-12-12 20:05',type,v}]
              }),{headers:{'Content-Type':'application/json'}}));
            });
          };
          for (const k of Object.keys(localStorage)) if (k.startsWith('sfc.tide.')) localStorage.removeItem(k);
          window.changeHarbor = p => {
            const sel=document.querySelector('#port'); sel.value=p; sel.dispatchEvent(new Event('change',{bubbles:true}));
          };
          changeHarbor(2);
          await new Promise(ok => setTimeout(ok, 300));   // its request is on the way (one passed over before that is never made)
          changeHarbor(3);
        }""")
        await asyncio.sleep(.2)
        wait = await pg.evaluate(READ)
        check("no_previous_height_while_switching_harbors", wait['cells']['Tide']['value']=='—',wait)
        await pg.evaluate("tideWait.TWC0405('H','0.0')")
        await asyncio.sleep(.3)
        await pg.evaluate("tideWait.TWC0413('L','-0.9')")
        await asyncio.sleep(.3)
        result = await pg.evaluate(READ)
        keys = await pg.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('sfc.tide.'))")
        check("late_response_cannot_replace_new_harbor_or_its_saved_zero", result['cells']['Tide']['value']=='HIGH' and result['cells']['Tide']['sub']=='0.0 ft' and len(keys)==1 and keys[0].startswith('sfc.tide.TWC0405.'), [result,keys])
        await pg.evaluate("changeHarbor(3)")
        await asyncio.sleep(.2)
        saved = await pg.evaluate(READ)
        check("saved_tide_is_identified_on_reselection_without_a_network_response", 'saved prediction' in saved['line'] and '0.0 feet' in saved['line'] and 'Saved' in await pg.locator('#tideNote').text_content(),saved)
        check("no_page_errors", not errs, errs[:5])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed in {time.monotonic() - t0:.0f} s", flush=True)
    if fails: print("FAILED: " + "; ".join(fails), flush=True); sys.exit(1)
asyncio.run(main())
