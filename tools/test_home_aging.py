"""Home's readings age as the app intends while the app stays open (home.js lineCells, drawPicture; redrawn every minute on Home).
The page's clock starts at the pinned data's moment and is moved on 1, 6 and 30 hours after load; at each, Home's cells and the Map card's date chip
are read back:
  - Wind, Waves, Water (the nearest buoy within 25 nm): plain while the reading is 1.5 hours old or less (OLD_H); past that the cell says "N h old" in the
    old style; past 12 hours the buoy is dropped: Wind and Waves show "—", "Over 12 h old", and Water falls back to the temperature map at the harbor
    ("Satellite, <day>"), old when the temps are (tempsOld);
  - Current: plain while the radar grid's newest hour is 6 hours old or less (app.js CUR_OLD_H, handed to home.js), then "N h old" in the old style;
  - the Map card's chip (#ageChip): "Temps <day>", old once the day is before yesterday or the chart (D.asof) is over 24 hours old.
Point Loma: its buoys are fresh at the pinned moment (0.5 to 1.5 h) and its current 3 h old. data/app.json is served with today's sharp map
(stats.fromSharp = the pinned day, no build notes) so the chip starts fresh; its asof (10:55 UTC) makes the chart 9.3 h old at the pinned moment.
Waits are plain polls on page.evaluate: frame-based waits stall under a pinned clock.
    python3 tools/run_gate.py --only test_home_aging.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_home_aging.py)"""
import asyncio, datetime, json, re, sys, time
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment (12:15 PM in San Diego)
PORT = 3   # Point Loma
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
READ = """(() => { const cells = {}; for (const c of document.querySelectorAll('#line .hcell')) { const s = c.querySelector('.hsub');
    cells[c.querySelector('.hlab').textContent] = { value: c.querySelector('.hval').textContent, sub: s.textContent, old: s.classList.contains('old'), color: getComputedStyle(s).color }; }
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
        await pg.goto(BASE + "index.html")
        for _ in range(600):   # a plain poll
            if await pg.evaluate("document.body.dataset.ready === '1' && document.querySelectorAll('#line .hcell').length >= 4 && !document.querySelector('#ageChip').hidden"): break
            await asyncio.sleep(0.1)
        await asyncio.sleep(1)
        st = {0: await pg.evaluate(READ)}
        check("home_is_up_on_point_loma_with_its_four_cells", st[0]['cur'] == 'home' and set(st[0]['cells']) == {'Wind', 'Waves', 'Water', 'Current'}, st[0])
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
        for k in ('Wind', 'Waves', 'Water', 'Current'):
            check(f"at_load_{k.lower()}_is_plain", c[0][k]['value'] != '—' and not c[0][k]['old'] and age(c[0][k]) is None, c[0][k])
        check("at_load_the_map_cards_chip_says_todays_temps_and_is_not_old", st[0]['chip'] and st[0]['chip']['text'] == 'TEMPS DEC 11' and not st[0]['chip']['old'], st[0]['chip'])

        # +1 h: the buoys past 1.5 h say their age, old style; the current (4 h) is the radar's usual lag, plain
        for k in ('Wind', 'Waves', 'Water'):
            check(f"plus_1h_{k.lower()}_says_its_age_in_the_old_style", c[1][k]['value'] == c[0][k]['value'] and c[1][k]['old'] and age(c[1][k]) in (2, 3), c[1][k])
            check(f"plus_1h_{k.lower()}_old_style_looks_different", c[1][k]['color'] != c[0][k]['color'], [c[0][k]['color'], c[1][k]['color']])
        check("plus_1h_current_4h_old_is_still_plain", not c[1]['Current']['old'] and age(c[1]['Current']) is None and c[1]['Current']['sub'] == c[0]['Current']['sub'], c[1]['Current'])
        check("plus_1h_chip_still_fresh", st[1]['chip'] and not st[1]['chip']['old'], st[1]['chip'])

        # +6 h: the buoys 5 h older than at +1; the current past CUR_OLD_H (6 h) says its age, and the spoken line says it too
        for k in ('Wind', 'Waves', 'Water'):
            check(f"plus_6h_{k.lower()}_is_5h_older", c[6][k]['old'] and age(c[6][k]) is not None and age(c[1][k]) is not None and age(c[6][k]) - age(c[1][k]) == 5, [c[1][k], c[6][k]])
        cn = age(c[6]['Current'])
        check("plus_6h_current_past_6h_says_its_age_in_the_old_style", c[6]['Current']['old'] and cn is not None and 6 < cn <= 10 and c[6]['Current']['color'] != c[0]['Current']['color'], c[6]['Current'])
        check("plus_6h_the_spoken_line_says_the_currents_age", cn is not None and f"{cn} h old" in st[6]['line'], st[6]['line'])
        check("plus_6h_chip_still_fresh_chart_15h_old", st[6]['chip'] and not st[6]['chip']['old'], st[6]['chip'])

        # +30 h: the buoys past 12 h are dropped; Water falls back to the map, old with the temps; the current 24 h older; the chip old
        for k in ('Wind', 'Waves'):
            check(f"plus_30h_{k.lower()}_reading_over_12h_is_dropped", c[30][k]['value'] == '—' and c[30][k]['sub'] == 'Over 12 h old' and c[30][k]['old'], c[30][k])
        check("plus_30h_water_falls_back_to_the_map_and_is_old_with_the_temps", c[30]['Water']['value'] != '—' and c[30]['Water']['sub'] == 'Satellite, Dec 11' and c[30]['Water']['old'], c[30]['Water'])
        check("plus_30h_current_is_24h_older_than_at_plus_6h", c[30]['Current']['old'] and age(c[30]['Current']) is not None and cn is not None and age(c[30]['Current']) - cn == 24, [c[6]['Current'], c[30]['Current']])
        check("plus_30h_chip_is_old_chart_over_24h", st[30]['chip'] and st[30]['chip']['text'] == 'TEMPS DEC 11' and st[30]['chip']['old'] and st[30]['chip']['bg'] != st[0]['chip']['bg'], [st[0]['chip'], st[30]['chip']])
        check("the_clock_moved_as_asked", all(abs(st[h]['now'] - (FIX.timestamp() * 1000 + h * 3600000)) < 120000 for h in st), {h: st[h]['now'] for h in st})
        check("no_page_errors", not errs, errs[:5])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed in {time.monotonic() - t0:.0f} s", flush=True)
    if fails: print("FAILED: " + "; ".join(fails), flush=True); sys.exit(1)
asyncio.run(main())
