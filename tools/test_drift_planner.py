"""The drift planner's screens (spec: "Drift planner for halibut and rockfish"; Kyle approved the pictures Dec 25, 2026). The math has its own file, test_drift_math.mjs.
Every boat and position here is invented.
    python3 tools/run_gate.py --only test_drift_planner.py"""
import asyncio, datetime, json, math, os, re, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get('DRIFT_SHOTS', '/tmp/drift-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: 12:15 PM Pacific
SIZES = {"390": (390, 844), "320": (320, 568), "side": (844, 390), "side_small": (568, 320), "ipad": (1024, 768)}
HAL = (33.6914, -118.2738)   # sand with rock edges in about 95 ft off San Pedro, inside the app's own depth tiles and the state's rock map
E1 = {"u": .25, "v": 0, "from": "radar, test"}; CALM = {"kt": 0, "dir": 270, "made": ""}   # half a knot to the east, no wind
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
# a GPS the test drives: __fix(lat, lon, m/s, course, ±m) is a position, __gpsErr(1) is "blocked"
GPS = """(() => { const w = new Map(); let n = 0, last = null; const g = { watchPosition(a, b) { w.set(++n, [a, b]); return n; }, clearWatch(k) { w.delete(k); }, getCurrentPosition(a, b) { last ? a(last) : b && b({ code: 3 }); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g }); window.__watches = () => w.size;
  window.__fix = (lat, lon, speed = 5, heading = 170, accuracy = 6) => { last = { coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() }; for (const [a] of [...w.values()]) a(last); };
  window.__gpsErr = code => { last = null; for (const [, b] of [...w.values()]) if (b) b({ code }); };
  let on = 0; window.__awake = () => on; Object.defineProperty(Navigator.prototype, 'wakeLock', { configurable: true, get: () => ({ request: async () => { on++; return { release() { on--; } }; } }) }); })();"""
STATE = """(() => { const $ = s => document.querySelector(s), r = $('#readout'), vis = e => !!e && e.checkVisibility() && e.getBoundingClientRect().height > 0, t = s => vis($(s)) ? $(s).innerText.replace(/\\s+/g, ' ').trim() : '', D = sfcT.drift && sfcT.drift.D, box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); };
  const card = vis(r) && r.classList.contains('dp'), btn = [...r.querySelectorAll('button')].filter(vis), hit = e => { const b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && e.contains(h); };
  const tags = [...document.querySelectorAll('.dtag')].filter(vis);
  return { card, title: t('#dpT'), nums: t('#dpN'), stop: t('#dpR'), warn: t('#dpW'), say: t('#dpS'), also: t('#dpO'), fine: t('#dpF'), text: card ? r.innerText.replace(/\\s+/g, ' ') : '', chart: vis($('#dpC')), alt: $('#dpC') ? $('#dpC').getAttribute('aria-label') : '',
    btn: btn.map(e => ({ k: e.dataset.dp, t: e.innerText.trim(), b: box(e), off: e.disabled, reach: hit(e), cut: e.scrollWidth > e.clientWidth + 1 })), tags: tags.map(e => ({ t: e.textContent, b: box(e) })), dim: getComputedStyle($('.leaflet-drift-pane') || document.body).opacity,
    lines: document.querySelectorAll('.leaflet-drift-pane path').length, reds: document.querySelectorAll('.leaflet-drift-pane path[stroke="#d3121f"]').length, panel: box(r), wide: r.scrollWidth > r.clientWidth + 1 || document.documentElement.scrollWidth > innerWidth, W: innerWidth, H: innerHeight,
    tab: t('#driftBack'), tabB: vis($('#driftBack')) ? [...box($('#driftBack')), hit($('#driftBack'))] : null, mode: D && D.mode, nav: vis($('#navbar')) ? t('#navName') || 'on' : '', watches: __watches(), awake: __awake(), min: D && D.min, plan: D && D.plan && D.plan.from, over: D && D.over }; })()"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(vp=(390, 844), look='day', cur=E1, wind=CALM, wide=False, route=None, **state):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=vp[0] < 1000, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            st = {"port": 2, "mode": "temps", "speed": 20, "navDash": True, "screen": "night" if look == "nv" else look, "nightRed": look == "nv", **state}; st.update({"cur": st.pop("arrows")} if "arrows" in st else {})   # arrows: the map's own switch for currents
            keep = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps(st)}
            await ctx.add_init_script(GPS + f"if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(keep)})) localStorage.setItem(k, v);")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300])); await pg.clock.install(time=FIX)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if route: await route(pg)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
            if wide: await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's wider letters
            if cur != 'real': await pg.evaluate("a => sfcT.drift && sfcT.drift.set({ cur: a[0], wind: a[1] })", [cur, wind])
            await pg.evaluate("document.querySelector('#toast').hidden = true"); return ctx, pg
        async def st(pg, ms=250): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def see(pg, q): return await pg.evaluate("s => { const e = document.querySelector(s); return !!e && e.checkVisibility(); }", q)
        async def press(pg, q, ms=300):
            ok = await pg.evaluate("s => { const e = document.querySelector(s); if (!e || !e.checkVisibility() || e.disabled) return false; e.click(); return true; }", q)
            if not ok: print(f"INFO nothing to press: {q}", flush=True)
            return await st(pg, ms)
        async def tap(pg, at, z=15): await pg.evaluate("([a, o, z]) => { sfcT.map.setView([a, o], z, { animate: false }); sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }", [*at, z]); await pg.wait_for_timeout(400)
        async def plan(pg, at=HAL):   # tap, then Drift, then let the depths and the rock map come in
            await tap(pg, at); await press(pg, '#driftIt'); s = await st(pg)
            for _ in range(20):
                if 'Checking' not in s['text'] + (s['alt'] or ''): break
                await pg.clock.run_for(500); s = await st(pg, 150)
            return s
        async def boat(pg, at, kn, to, minutes, step=5, acc=6):   # a boat going straight; returns where it ends
            v, r = kn * .514444, math.radians(to); la, lo = at
            for _ in range(round(minutes * 60 / step)):
                la += v * step * math.cos(r) / 111195; lo += v * step * math.sin(r) / (111195 * math.cos(math.radians(la)))
                await pg.clock.run_for(step * 1000); await pg.evaluate("a => window.__fix(...a)", [la, lo, v, to, acc])
            await pg.clock.run_for(3100); return la, lo
        async def drifting(pg, kn=.6, to=112, minutes=5):
            s = await plan(pg); at = (s['plan']['lat'], s['plan']['lon']) if s['plan'] else HAL; await press(pg, '[data-dp=go-live]'); await pg.evaluate("a => window.__fix(...a)", [*at, .3, to, 6]); at = await boat(pg, at, kn, to, minutes); return at, await st(pg)
        clear = lambda s, tags=True: s['card'] and not s['wide'] and all(x['reach'] and not x['cut'] and x['b'][3] - x['b'][1] >= 44 for x in s['btn']) and (not tags or all(x['b'][0] >= 0 and x['b'][2] <= s['W'] and x['b'][1] >= 0 for x in s['tags']))
        info = lambda s: {k: s[k] for k in ('btn', 'tags', 'panel', 'wide', 'W', 'H')}

        async def s_plan():   # tap a spot, then Drift: where to start, the likely line, the bottom by minute
            ctx, pg = await page(); await tap(pg, HAL); ids = await pg.evaluate("[...document.querySelectorAll('#readout .row button')].filter(e => e.checkVisibility()).map(e => e.id)"); check("1_a_tap_on_water_offers_drift", 'driftIt' in ids, ids)
            s = await plan(pg); await pg.screenshot(path=f"{OUT}/plan.png")
            check("1_the_card_opens", s['card'] and s['title'] == 'Drift plan' and s['mode'] == 'plan', s['title'])
            check("1_start_is_up_the_drift", re.search(r'500 ft W Start, from spot 0.5 kn to E Likely drift 1,500 ft in 30 min', s['nums']), s['nums'])   # 10 minutes of half a knot to the east
            check("1_it_says_first_guess_and_how_far_off", 'First guess: in 30 min it can be 1,000 ft or more off' in s['warn'] and '3 minutes' in s['warn'], s['warn'])
            check("1_rock_and_sand_by_minute", s['chart'] and 'rock' in s['say'].lower() and 'sand or mud' in s['say'].lower() and 'min' in s['say'] and s['say'].startswith(('Rock', 'Sand', 'Patchy')), s['say'])
            check("1_it_says_where_the_numbers_come_from", 'Wind calm (forecast)' in s['fine'] and 'Current 0.5 kn to E (radar, test)' in s['fine'] and 'state’s seafloor map' in s['fine'], s['fine'])
            check("1_a_fan_and_never_a_bare_line", s['lines'] >= 6 and [t['t'] for t in s['tags']] == ['Start here', '30 min'], [s['lines'], s['tags']])
            for m, ft, off in ((15, '750 ft', '550 ft'), (60, '3,000 ft', '2,000 ft')):
                q = await press(pg, f'[data-dp=m{m}]', 500); check(f"1_{m}_minutes", f'{ft} in {m} min' in q['nums'] and f'it can be {off} or more off' in q['warn'] and f'{m} min' in [t['t'] for t in q['tags']], [q['nums'], q['warn'], q['tags']])
            await press(pg, '#readout .x'); s = await st(pg); check("1_closing_it_clears_the_map", not s['card'] and s['mode'] is None and s['lines'] == 0 and not s['tab'] and not s['tags'], s)
            s = await plan(pg, (33.688, -118.27)); check("1_the_length_is_remembered", s['min'] == 60, s['min']); await tap(pg, (33.69, -118.28)); s = await st(pg); check("1_another_tap_puts_it_away", not s['card'] and s['mode'] is None and s['lines'] == 0 and await see(pg, '#goIt'), s)
            check("1_no_errors_and_no_gps_asked", not pg.errs and s['watches'] == 0, [pg.errs, s['watches']]); await ctx.close()

        async def s_real():   # the forecast on the phone, not a made-up one
            ctx, pg = await page(cur='real'); s = await plan(pg); check("2_real_wind_and_radar_with_its_hour", re.search(r'Wind \d+ kn from [NSEW]+ \(forecast\)\. Current .*worked out from radar, .*Dec 11', s['fine']), s['fine'])
            s = await plan(pg, (32.30, -117.45)); check("2_mexican_waters_carry_their_note", 'Mexican waters' in s['also'] and 'CONAPESCA' in s['also'], s['also'] or s['text']); check("2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_none():   # nothing to guess from, or too slow, or in a harbor: no start point, and the boat's own drift still works
            for n, cur, wind, at, want in (("no_current", None, CALM, HAL, 'current reading'), ("no_wind", E1, None, HAL, 'wind forecast'), ("neither", None, None, HAL, 'wind or current'), ("too_slow", {**E1, "u": .05}, CALM, HAL, 'too slow to call'), ("harbor", E1, CALM, (32.690, -117.232), 'inside harbors and bays')):
                ctx, pg = await page(cur=cur, wind=wind); s = await plan(pg, at); check(f"3_{n}_gives_no_start_point", s['card'] and want in s['warn'] and not s['plan'] and not any('Start here' in t['t'] for t in s['tags']) and [x['k'] for x in s['btn'] if x['k'] not in ('x', 'm15', 'm30', 'm60')] == ['go-live'], [s['warn'], s['btn'], s['tags']])
                if n in ("neither", "harbor"): await press(pg, '[data-dp=go-live]'); await boat(pg, at, .6, 112, 4); s = await st(pg); check(f"3_{n}_but_the_boats_own_drift_works", '0.6 kn to ESE' in s['nums'] and '15 min' in [t['t'] for t in s['tags']], [s['nums'], s['tags'], s['warn']])
                check(f"3_{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_live():   # the boat's own GPS takes over after 3 minutes
            ctx, pg = await page(); s = await plan(pg); at = (s['plan']['lat'], s['plan']['lon']); s = await press(pg, '[data-dp=go-live]'); check("4_waits_for_gps", s['mode'] == 'live' and 'Waiting for GPS' in s['warn'] and s['watches'] == 1 and s['awake'] == 1, s)
            await pg.evaluate("a => window.__fix(...a)", [*at, .3, 112, 6]); at = await boat(pg, at, .6, 112, 1); s = await st(pg); check("4_watching_says_how_long", '2 more minutes' in s['warn'] and 'neutral' in s['warn'] and [t['t'] for t in s['tags']] == ['First guess'], [s['warn'], s['tags']])
            at = await boat(pg, at, .6, 112, 4); s = await st(pg); await pg.screenshot(path=f"{OUT}/live.png"); check("4_then_the_line_is_the_boats_own", s['title'] == 'Drifting · 5 min' and '0.6 kn to ESE Your real drift' in s['nums'] and 'Under you now' in s['nums'], [s['title'], s['nums']])
            check("4_it_says_what_it_used_and_how_close", 'your boat’s last 5 minutes' in s['say'] and 'likely within about 200 ft' in s['say'], s['say']); check("4_the_first_guess_stays_faintly", 'First guess' in [t['t'] for t in s['tags']] and '15 min' in [t['t'] for t in s['tags']], s['tags'])
            await press(pg, '#readout .x'); s = await st(pg); check("4_closed_the_drift_goes_on", not s['card'] and s['tab'] == '5 min' and s['tabB'][4] and s['watches'] == 1 and s['lines'] > 4, [s['tab'], s['tabB'], s['watches']])
            at = await boat(pg, at, .6, 112, 1); s = await st(pg); check("4_and_the_button_counts", s['tab'] == '6 min', s['tab']); await tap(pg, (33.69, -118.28), 15); s = await st(pg); check("4_a_tap_still_shows_a_spot", await see(pg, '#goIt') and s['tab'] and s['mode'] == 'live', s['tab'])
            s = await press(pg, '#driftBack'); check("4_the_button_brings_the_card_back", s['card'] and s['title'].startswith('Drifting') and not s['tab'], s['title'])
            s = await press(pg, '[data-dp=end]'); check("4_end_lets_go_of_the_gps_and_the_screen", not s['card'] and s['mode'] is None and s['watches'] == 0 and s['awake'] == 0 and s['lines'] == 0, s)
            s = await press(pg, '#toast .undo'); check("4_undo_brings_it_back", s['card'] and s['mode'] == 'live' and s['watches'] == 1, s); check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_lost():   # rough, lost, blocked: the line stops, dims and says why, and starts over by itself
            ctx, pg = await page(); at, s = await drifting(pg); check("5_drifting", s['title'] == 'Drifting · 5 min' and float(s['dim']) == 1, s['title'])
            await pg.clock.run_for(66000); s = await st(pg); check("5_lost_after_a_minute", 'no GPS for over a minute' in s['warn'] and float(s['dim']) < .6 and 'real drift' not in s['nums'] and s['lines'] > 4, [s['warn'], s['dim'], s['nums']])
            await press(pg, '#readout .x'); s = await st(pg); check("5_the_button_says_so_too", s['tab'] == 'No GPS', s['tab']); await press(pg, '#driftBack')
            at = await boat(pg, at, .6, 200, 1); s = await st(pg); check("5_it_watches_again_by_itself", 'more minute' in s['warn'] and float(s['dim']) == 1, [s['warn'], s['dim']]); at = await boat(pg, at, .6, 200, 3); s = await st(pg); check("5_and_the_new_drift_is_its_own", 'to SSW Your real drift' in s['nums'] and 'pass 2' not in s['title'], [s['nums'], s['title']])   # it came back where that drift would have taken it: still pass 1
            await boat(pg, at, .6, 200, 1.2, acc=90); s = await st(pg); check("5_rough_gps_says_how_rough", 'GPS is rough (±90 m)' in s['warn'] and float(s['dim']) < .6, s['warn'])
            await pg.evaluate("__gpsErr(1)"); await pg.clock.run_for(66000); s = await st(pg); check("5_blocked_says_location_is_off", 'Location is off' in s['warn'] and 'Show me how' in s['warn'] and await see(pg, '#locCard'), s['warn']); check("5_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_pass():   # the engine ends the drift; the next pass sets itself up from the drift just made
            ctx, pg = await page(); at, s = await drifting(pg, minutes=12); at = await boat(pg, at, 7, 290, 1); s = await st(pg); await pg.screenshot(path=f"{OUT}/next.png")
            check("6_the_engine_ends_the_drift", s['title'] == 'Next pass' and 'Pass 1' in [t['t'] for t in s['tags']] and 'Start pass 2' in [t['t'] for t in s['tags']], [s['title'], s['tags']]); check("6_same_line_first", 'Same line as your last pass' in s['nums'] and re.search(r'of 12 min over rock', s['nums']), s['nums'])
            for k, want in (('left', '250 ft left'), ('left', '500 ft left'), ('right', '250 ft right'), ('same', 'Same line')): s = await press(pg, f'[data-dp={k}]'); check(f"6_{want.replace(' ', '_')}", want in s['nums'], s['nums'])
            s = await press(pg, '[data-dp=left]'); g = await pg.evaluate("(() => { const D = sfcT.drift.D, a = D.pass[0], b = D.goal.from, R = Math.PI / 180; return [(b.lon - a.lon) * 111195 * Math.cos(a.lat * R) * 3.28084, (b.lat - a.lat) * 111195 * 3.28084]; })()")
            check("6_left_is_left_facing_down_the_drift", abs(math.hypot(*g) - 250) < 8 and abs((math.degrees(math.atan2(*g)) % 360) - 22) < 4, g)   # drifting toward 112, left is 22
            s = await press(pg, '[data-dp=go-pass]', 600); check("6_go_to_start_uses_go_to", s['nav'] == 'Start pass 2' and not s['card'] and s['tabB'] and s['tabB'][4], [s['nav'], s['tab'], s['tabB']])
            q = await pg.evaluate("(() => { const p = sfcT.drift.D.goal.from; return [p.lat, p.lon]; })()"); at = await boat(pg, q, .6, 112, 4); s = await st(pg); check("6_drifting_again_brings_the_line_back", s['card'] and s['mode'] == 'live' and s['title'].startswith('Drifting, pass 2') and not s['nav'], [s['title'], s['mode'], s['nav']])
            s = await press(pg, '[data-dp=go-next]'); check("6_next_pass_while_still_drifting", s['title'] == 'Next pass' and [x['t'] for x in s['btn'] if x['k'] == 'back'] == ['Back'], s['btn']); at = await boat(pg, at, .6, 112, 1); s = await st(pg); check("6_and_it_stays_until_you_go_back", s['title'] == 'Next pass', s['title']); s = await press(pg, '[data-dp=back]'); check("6_back_to_the_drift", s['title'].startswith('Drifting'), s['title'])
            check("6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_start():   # Go to start, then Start drifting ends that trip
            ctx, pg = await page(); s = await plan(pg); q = s['plan']; s = await press(pg, '[data-dp=go-start]', 600); check("7_go_to_the_start", s['nav'] == 'Drift start' and not s['card'] and s['tab'] == 'Drift' and s['lines'] > 4 and s['tabB'][4], [s['nav'], s['tab'], s['tabB'], s['lines']])
            await boat(pg, (q['lat'] - .0002, q['lon']), 3, 0, .2); s = await st(pg); check("7_at_the_start_the_button_says_so", s['tab'] == 'Start', s['tab']); r = await press(pg, '#driftBack'); check("7_the_plan_is_the_same_one", r['plan'] == q and r['card'], [r['plan'], q]); s = await press(pg, '[data-dp=go-live]'); check("7_start_drifting_ends_that_trip", s['mode'] == 'live' and not await pg.evaluate("!!localStorage.getItem('sfc.navTo') && localStorage.getItem('sfc.navTo') !== 'null'"), s['mode'])
            await press(pg, '[data-dp=end]'); await tap(pg, (33.66, -118.25)); await press(pg, '#goIt'); await plan(pg); s = await press(pg, '[data-dp=go-live]'); check("7_another_trip_is_left_alone", await pg.evaluate("!!localStorage.getItem('sfc.navTo') && localStorage.getItem('sfc.navTo') !== 'null'"), s['nav']); check("7_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_closed():   # closed water: said first, in red, on the card and on the line
            ctx, pg = await page(cur={**E1, "u": 0, "v": .3}); s = await plan(pg, (33.4995, -117.79)); r = await pg.evaluate("(() => { const a = sfcT.drift.D.said; return a.red.map(x => x.txt); })()")
            await pg.screenshot(path=f"{OUT}/closed.png"); check("8_a_closed_area_is_said_with_its_rule", 'Laguna Beach' in s['stop'] and 'no fishing of any kind' in s['stop'] and re.search(r'at about \d+ min', s['stop']), [s['stop'], r]); check("8_and_the_line_turns_red_there", s['reds'] >= 1, s['reds'])
            s = await plan(pg, (33.535, -117.79)); check("8_starting_inside_one", 'This drift starts inside Laguna Beach' in s['stop'] and 'at about' not in s['stop'].split('.')[0], s['stop']); await ctx.close()
            async def cut(pg): await pg.route('**/data/mpa.json', lambda r: r.abort())
            ctx, pg = await page(route=cut); s = await plan(pg); check("8_no_reserve_map_says_so", 'isn’t checked against the reserves' in s['stop'], s['stop']); await ctx.close()
            ctx, pg = await page(); s = await plan(pg, (32.65, -117.95)); check("8_groundfish_area_noted_for_any_fish", 'Groundfish Exclusion Area' in s['also'] and not s['stop'], [s['also'], s['stop']])
            await pg.evaluate("(() => { const f = document.querySelector('#planFish'); f.value = 'Rockfish'; })()"); s = await plan(pg, (32.65, -117.95)); check("8_and_in_red_for_rockfish", 'Groundfish Exclusion Area' in s['stop'] and s['reds'] >= 1, [s['stop'], s['also']]); check("8_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_gap():   # closed water stays said while the watch starts over, a drift just begun can be brought back, and a corner clipped between two samples is red on the map
            ctx, pg = await page(); await plan(pg, (33.47, -117.80)); await press(pg, '[data-dp=go-live]'); at = await boat(pg, (33.535, -117.79), .6, 112, 4); s = await st(pg); check("16_inside_a_reserve", 'The boat is inside Laguna Beach' in s['stop'], s['stop'])
            await pg.clock.run_for(75000); at = await boat(pg, at, .6, 112, .5); s = await st(pg); check("16_and_still_said_after_a_gap", 'more minute' in s['warn'] and 'The boat is inside Laguna Beach' in s['stop'], [s['warn'], s['stop']])
            await press(pg, '#readout .x'); s = await st(pg); check("16_and_on_the_button", s['tab'] == 'Closed', s['tab']); await press(pg, '#driftBack'); await press(pg, '[data-dp=end]')
            await plan(pg); await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .6, 112, .5); await plan(pg, (33.688, -118.27)); check("16_a_young_drift_has_undo_too", await see(pg, '#toast .undo')); await press(pg, '#toast .undo'); s = await st(pg); check("16_and_comes_back", s['mode'] == 'live' and s['watches'] == 1, [s['mode'], s['watches']]); check("16_no_errors", not pg.errs, pg.errs); await ctx.close()
            async def thin(pg):   # five invented no-fishing strips 2 ft wide across the line, 5 ft apart: most fall between two samples
                ft = 1 / 3.28084 / (111195 * math.cos(math.radians(HAL[0]))); la = HAL[0]
                strip = lambda lo: [[[la - .001, lo], [la + .001, lo], [la + .001, lo + 2 * ft], [la - .001, lo + 2 * ft]]]
                await pg.route('**/data/mpa.json', lambda r: r.fulfill(json={"areas": [{"name": f"Strip {i}", "noTake": True, "rule": "No fishing", "rings": strip(HAL[1] + (200 + 5 * i) * ft)} for i in range(5)]}))
            ctx, pg = await page(route=thin); s = await plan(pg); check("16_a_thin_strip_is_said_and_red_on_the_map", all(f'Strip {i}' in s['stop'] for i in range(5)) and s['reds'] >= 5, [s['stop'], s['reds']]); await ctx.close()

        async def s_mexico():   # past the radar: the Navy model's daily average, named as one, and the permit note
            for at in ((31.85, -116.95), (31.6, -117.2)):
                ctx, pg = await page(cur='real'); s = await plan(pg, at); await pg.clock.run_for(4000); s = await st(pg); cur = await pg.evaluate("([a, o]) => !!sfcT.bcAt(a, o)", at)
                check(f"17_mexico_{at[0]}", cur and 'daily average' in s['fine'] and ('Likely drift' in s['nums'] or 'too slow' in s['warn']) and 'CONAPESCA' in s['also'], [cur, s['nums'], s['warn'], s['fine'], s['also']]); check(f"17_no_errors_{at[0]}", not pg.errs, pg.errs); await ctx.close()

        async def s_dash():   # the card opened from its button is never under Go To's panel: a red warning there would be missed
            for k in ('320', 'side_small', 'side', '390', 'ipad'):
                ctx, pg = await page(SIZES[k], cur={**E1, "u": 0, "v": .3}); await plan(pg, (33.4995, -117.79)); await press(pg, '[data-dp=go-start]', 600); s = await st(pg); check(f"18_{k}_the_button_says_closed", s['tab'] == 'Closed', s['tab'])
                s = await press(pg, '#driftBack', 700); u = await pg.evaluate("(() => { const r = document.querySelector('#readout'), v = r.getBoundingClientRect(), b = document.querySelector('#dpR .stop').getBoundingClientRect(); let n = 0, hit = 0; for (let x = b.left + 3; x < b.right; x += 12) for (let y = b.top + 3; y < b.bottom; y += 6) { n++; const q = document.elementFromPoint(x, y); if (q && q.closest('#readout')) hit++; } return [n, hit]; })()")
                check(f"18_{k}_and_opens_on_the_warning", 'Laguna Beach' in s['stop'] and u[0] > 20 and u[1] == u[0], [u, s['stop'], s['nav']]); check(f"18_{k}_go_to_goes_on", await see(pg, '#navBack') or bool(s['nav']), s['nav'])
                await press(pg, '#readout .x'); check(f"18_{k}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_panel():   # the boat inside closed water, a next pass under way with Go To's big panel up: the card opened from its button has the whole red line in sight
            async def one(k, vp):
                ctx, pg = await page(vp, route=box_at); at, s = await drifting(pg); s = await press(pg, "[data-dp=go-next]"); await pg.wait_for_timeout(800); await press(pg, '[data-dp=left]'); await press(pg, '[data-dp=x]'); await tap(pg, (33.60, -118.30)); await press(pg, '#goIt', 900); await pg.evaluate("document.querySelector('#toast').hidden = true"); s = await press(pg, '#driftBack', 900)
                u = await pg.evaluate("(() => { const e = document.querySelector('#dpR .stop'); if (!e) return null; const b = e.getBoundingClientRect(); let n = 0, hit = 0; for (let x = b.left + 3; x < b.right; x += 12) for (let y = b.top + 3; y < b.bottom; y += 6) { n++; const q = document.elementFromPoint(x, y); if (q && q.closest('#dpR')) hit++; } return [n, hit, document.body.className]; })()"); await pg.screenshot(path=f"{OUT}/18b_{k}.png"); check(f"18_{k}_the_red_line_of_a_next_pass_is_whole", bool(u) and u[0] > 20 and u[1] == u[0] and 'inside Box' in s['stop'], [u, s['stop'], s['mode']]); await ctx.close()
            await asyncio.gather(*[one(k, v) for k, v in {'320': (320, 568), '360': (360, 640), '375': (375, 667), '390': (390, 844)}.items()])

        async def s_gea():   # a groundfish area's corner is found between two points, and at the fan's edge; no way to a start inside one
            ctx, pg = await page(cur={**E1, "u": .5, "v": .5}); fish = "(() => { const f = document.querySelector('#planFish'); f.value = 'Rockfish'; })()"; await pg.evaluate(fish)
            s = await plan(pg, (32.70128602904807, -117.99923562960483)); check("19_a_clipped_corner_is_said", 'enters a Groundfish Exclusion Area at about 5 min' in s['stop'] and s['reds'] >= 1, [s['stop'], s['also'], s['reds']])
            s = await plan(pg, (32.70148387967085, -117.99926234705848)); check("19_the_fans_edge_too", 'could also drift into a Groundfish Exclusion Area' in s['also'], [s['stop'], s['also']])
            s = await plan(pg, (32.65, -117.95)); check("19_no_way_to_a_start_inside", 'starts inside a Groundfish Exclusion Area' in s['stop'] and next(x['off'] for x in s['btn'] if x['k'] == 'go-start') and 'Start here' not in [t['t'] for t in s['tags']], [s['stop'], s['btn'], s['tags']])
            await pg.evaluate("(() => { const f = document.querySelector('#planFish'); f.value = ''; })()"); s = await plan(pg, (32.65, -117.95)); check("19_for_other_fish_the_way_there_stays", not s['stop'] and not next(x['off'] for x in s['btn'] if x['k'] == 'go-start'), [s['stop'], s['btn']]); check("19_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_minutes():   # new minutes move the start: the card says where Go To is still heading
            ctx, pg = await page(); await plan(pg); await press(pg, '[data-dp=m15]'); await press(pg, '[data-dp=go-start]', 600); s = await press(pg, '#driftBack'); check("20_the_same_start_says_nothing", 'still heads' not in s['also'], s['also'])
            s = await press(pg, '[data-dp=m60]'); check("20_the_old_start_is_named", 'Go To still heads for the start of the 15 min drift' in s['also'] and re.search(r'[\d,]+ ft E of this one', s['also']), s['also'])
            s = await press(pg, '[data-dp=go-start]', 600); s = await press(pg, '#driftBack'); at = await pg.evaluate("(() => { const n = JSON.parse(localStorage.getItem('sfc.navTo')), f = sfcT.drift.D.plan.from; return [Math.abs(n.lat - f.lat), Math.abs(n.lon - f.lon)]; })()"); check("20_go_to_start_again_steers_for_the_new_one", max(at) < 2e-6 and 'still heads' not in s['also'], [at, s['also']]); check("20_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(cur={**E1, "u": 0, "v": .5}); await plan(pg, (33.6515, -118.003)); s = await press(pg, '[data-dp=m60]'); await pg.clock.run_for(4000); s = await st(pg); n = re.search(r'in (\d+) min', s['nums']); e = await pg.evaluate("sfcT.drift.D.said.a.at(-1).t"); check("20_card_and_side_view_end_together", n and abs(int(n[1]) - e) <= .5, [s['nums'], e]); await ctx.close()

        async def box_at(pg, ns=35, ew=150):   # an invented reserve around HAL: feet are meters here
            la, lo = HAL; a, o = ns / 111195, ew / (111195 * math.cos(math.radians(la)))
            await pg.route('**/data/mpa.json', lambda r: r.fulfill(json={"areas": [{"name": "Box", "noTake": True, "rule": "No fishing", "rings": [[[la - a, lo - o], [la + a, lo - o], [la + a, lo + o], [la - a, lo + o]]]}]}))
        async def s_inside():   # inside closed water stays said while a next pass is looked at, and after the GPS is lost
            ctx, pg = await page(route=box_at); await plan(pg, (33.37, -118.22)); await press(pg, '[data-dp=go-live]'); at = await boat(pg, (HAL[0], HAL[1] - .0008), .6, 90, 4); s = await st(pg); check("21_inside", 'The boat is inside Box' in s['stop'], s['stop'])
            await press(pg, '[data-dp=go-next]'); s = await press(pg, '[data-dp=left]'); check("21_still_said_on_a_next_pass_outside", 'The boat is inside Box' in s['stop'] and not next(x['off'] for x in s['btn'] if x['k'] == 'go-pass'), [s['stop'], s['btn']]); await press(pg, '#readout .x'); s = await st(pg); check("21_and_on_the_button", s['tab'] == 'Closed', s['tab'])
            await press(pg, '#driftBack'); await press(pg, '[data-dp=back]'); await pg.clock.run_for(66000); s = await st(pg); check("21_lost_says_was_and_last_position", 'The boat was inside Box at its last position' in s['stop'] and 'is inside' not in s['stop'], s['stop']); await press(pg, '[data-dp=end]'); await ctx.close()
            ctx, pg = await page(route=box_at); await plan(pg, (33.37, -118.22)); await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .3, 90, .2); await pg.clock.run_for(66000); s = await st(pg); check("21_a_young_drift_lost_says_so_too", 'Lost the boat' in s['warn'] and 'The boat was inside Box at its last position' in s['stop'], [s['warn'], s['stop']]); check("21_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(route=box_at, cur={**E1, "u": .5}); s = await plan(pg, (HAL[0], HAL[1] - .003)); check("21_the_first_guess_enters", 'This drift enters Box' in s['stop'], s['stop']); s = await press(pg, '[data-dp=go-live]'); check("21_and_that_stays_until_the_boats_own_line", 'The first guess enters Box' in s['stop'], s['stop']); await ctx.close()

        async def s_guess_closed():   # the dashed first guess is on the map as long as the drift: what it crosses stays said, also when the boat's own line goes another way
            ctx, pg = await page(route=box_at, cur={**E1, "u": .5}); s = await plan(pg, (HAL[0], HAL[1] - .003)); at = (s['plan']['lat'], s['plan']['lon']); await press(pg, '[data-dp=go-live]')
            await pg.evaluate("a => window.__fix(...a)", [*at, .3, 180, 6]); at = await boat(pg, at, .6, 180, 4); s = await st(pg)
            check("25_the_boats_own_line_misses_it", s['title'].startswith('Drifting') and 'min' in s['title'] and not s['stop'], [s['title'], s['stop']]); check("25_the_guess_is_still_named", 'The first guess, the thin line, enters Box' in s['also'] and 'No fishing' in s['also'], s['also'])
            await press(pg, '#readout .x'); s = await st(pg); check("25_the_button_speaks_of_the_boats_line", 'Closed' not in s['tab'], s['tab']); await press(pg, '#driftBack')
            await pg.clock.run_for(66000); s = await st(pg); check("25_also_with_the_gps_lost", 'Lost the boat' in s['warn'] and 'enters Box' in s['also'], [s['warn'], s['also']]); check("25_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(route=box_at, cur={**E1, "u": .5}); s = await plan(pg, (HAL[0], HAL[1] - .003)); at = (s['plan']['lat'], s['plan']['lon']); await press(pg, '[data-dp=go-live]')
            await pg.evaluate("a => window.__fix(...a)", [*at, .03, 180, 6]); await boat(pg, at, .05, 180, 4); s = await st(pg); check("25_red_while_the_boat_is_too_slow_for_a_line", 'barely moving' in s['warn'] and 'The first guess enters Box' in s['stop'] and 'enters Box' not in s['also'], [s['warn'], s['stop'], s['also']])
            await press(pg, '#readout .x'); s = await st(pg); check("25_and_on_the_button", 'Closed' in s['tab'], s['tab']); await ctx.close()
            for k in ('320', 'side_small'):   # and all of it can be reached on the smallest phones
                ctx, pg = await page(SIZES[k], route=box_at, cur={**E1, "u": .5}); s = await plan(pg, (HAL[0], HAL[1] - .003)); at = (s['plan']['lat'], s['plan']['lon']); await press(pg, '[data-dp=go-live]')
                await pg.evaluate("a => window.__fix(...a)", [*at, .3, 180, 6]); await boat(pg, at, .6, 180, 4); s = await st(pg); await pg.screenshot(path=f"{OUT}/25_{k}.png"); check(f"25_{k}_fits", clear(s) and 'enters Box' in s['also'], info(s)); await ctx.close()
            ctx, pg = await page(route=box_at, cur={**E1, "u": .5}); s = await plan(pg, (HAL[0], HAL[1] - .003)); at = (s['plan']['lat'], s['plan']['lon']); await press(pg, '[data-dp=go-live]')
            await boat(pg, (at[0] - .004, at[1]), .3, 180, .5); s = await st(pg); check("25_named_with_the_boat_away_from_its_start", 'The first guess enters Box' in s['stop'], s['stop']); await ctx.close()
            ctx, pg = await page(route=box_at, cur={**E1, "u": .5}); s = await plan(pg, (HAL[0], HAL[1] + .0025)); check("25_a_start_inside", 'starts inside Box' in s['stop'], s['stop']); await press(pg, '[data-dp=go-live]')
            await boat(pg, (HAL[0] - .004, HAL[1]), .3, 180, .5); s = await st(pg); check("25_a_guess_that_starts_inside_is_named", 'The first guess starts inside Box' in s['stop'], s['stop']); await ctx.close()

        async def s_closed_gaps():   # three ways an area on the map or under the boat went unsaid
            async def hold(pg): await pg.clock.pause_at(await pg.evaluate("Date.now()") / 1000 + 5)   # from here only the test moves the time: a slow machine would make a drift of 3:12 longer, and the pass would count
            gea = (32.65, -117.95); ctx, pg = await page(); s = await plan(pg, gea); check("26_the_plan_notes_a_groundfish_area", 'Groundfish Exclusion Area' in s['also'], s['also'])
            await press(pg, '[data-dp=go-live]'); at = await boat(pg, (32.60, -117.60), .3, 180, .5); s = await st(pg); check("26_and_the_first_guess_goes_on_noting_it", 'The first guess starts inside a Groundfish Exclusion Area' in s['also'], s['also'])
            at = await boat(pg, at, .6, 180, 4); s = await st(pg); check("26_with_the_boats_own_line_too", 'The first guess, the thin line, starts inside a Groundfish Exclusion Area' in s['also'], s['also']); await ctx.close()
            ctx, pg = await page(cur={**E1, "u": 0, "v": -.5}); s = await plan(pg, (32.560, -117.30)); check("26_the_plan_reaches_mexico", 'Mexican waters from about' in s['also'], s['also']); when = re.search(r'about (\d+) min', s['also'])[1]
            await press(pg, '[data-dp=go-live]'); await boat(pg, (32.70, -117.35), .3, 180, .5); s = await st(pg); check("26_the_guess_into_mexico_keeps_its_note", 'The first guess reaches Mexican waters at about' in s['also'] and 'permit' in s['also'] and re.search(r'about (\d+) min', s['also'])[1] == when, [when, s['also']]); await ctx.close()
            ctx, pg = await page(); await plan(pg, gea); await press(pg, '[data-dp=go-live]'); await boat(pg, gea, .3, 180, .5); s = await st(pg); check("26_named_once_with_the_boat_in_it", s['also'].count('Groundfish Exclusion Area') == 1, s['also']); await ctx.close()
            ctx, pg = await page(); await plan(pg, gea); await press(pg, '[data-dp=go-live]'); await boat(pg, (32.70025, -117.95), .6, 90, 4); s = await st(pg)   # just north of the area's edge: the boat's own line could drift into it
            check("26_what_the_boat_could_do_doesnt_hide_the_guess", 'It could also drift into a Groundfish Exclusion Area' in s['also'] and 'The first guess, the thin line, starts inside a Groundfish Exclusion Area' in s['also'], s['also']); await ctx.close()
            ctx, pg = await page(route=box_at); await plan(pg, (33.37, -118.22)); await press(pg, '[data-dp=go-live]'); await hold(pg); v = .6 * .514444 * 190 / (111195 * math.cos(math.radians(HAL[0]))); at = (HAL[0], HAL[1] - .008 - v); await boat(pg, at, .6, 90, 3.2); s = await st(pg); check("26_a_line_of_its_own", '3 min' in s['title'], s['title'])
            await boat(pg, (HAL[0], HAL[1] - .008), 6, 90, .75); s = await st(pg); check("26_the_motor_is_on", 'Under way' in s['warn'] and 'min' not in s['title'], [s['title'], s['warn']])
            await pg.evaluate("a => window.__fix(...a)", [*HAL, 3, 90, 6]); await pg.clock.run_for(66000); s = await st(pg); check("26_then_lost_inside_it_says_so", 'Lost the boat' in s['warn'] and 'The boat was inside Box at its last position' in s['stop'], [s['title'], s['warn'], s['stop']]); await ctx.close()
            ctx, pg = await page(route=box_at); await plan(pg, (33.37, -118.22)); await press(pg, '[data-dp=go-live]'); await hold(pg); await boat(pg, at, .6, 90, 3.2); await press(pg, '[data-dp=go-next]')   # the same, with the next pass set up before the motor ran
            await boat(pg, (HAL[0], HAL[1] - .008), 6, 90, .75); await pg.evaluate("a => window.__fix(...a)", [*HAL, 3, 90, 6]); await pg.clock.run_for(66000); s = await press(pg, '[data-dp=back]'); check("26_also_after_back_from_a_next_pass", 'The boat was inside Box at its last position' in s['stop'], [s['title'], s['warn'], s['stop']]); await ctx.close()
            shore = (33.7089, -118.2830); ctx, pg = await page(route=lambda pg: pg.route('**/data/mpa.json', lambda r: r.fulfill(json={"areas": [{"name": "Box", "noTake": True, "rule": "No fishing", "rings": [[[shore[0] - .004, shore[1] - .004], [shore[0] + .004, shore[1] - .004], [shore[0] + .004, shore[1] + .004], [shore[0] - .004, shore[1] + .004]]]}]})))
            await plan(pg, (33.37, -118.22)); await press(pg, '[data-dp=go-live]'); at = await boat(pg, shore, .3, 90, 1); s = await st(pg); check("26_at_the_shore_while_watching", 'The boat is inside Box' in s['stop'], s['stop'])
            await boat(pg, at, .3, 90, 4); s = await st(pg); check("26_at_the_shore_with_no_water_ahead", 'min' in s['title'] and 'The boat is inside Box' in s['stop'], [s['title'], s['stop'], s['nums']]); check("26_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_closed_more():   # found by random steps: a closed or groundfish area the boat is in goes unsaid, or a fan that isn't drawn is spoken of
            label = "document.querySelector('#driftBack').getAttribute('aria-label')"
            box = lambda la0, lo0, la1, lo1: (lambda pg: pg.route('**/data/mpa.json', lambda r: r.fulfill(json={"areas": [{"name": "Box", "noTake": True, "rule": "No fishing", "rings": [[[la0, lo0], [la1, lo0], [la1, lo1], [la0, lo1]]]}]})))
            far = (33.37, -118.22)   # (open water, no areas)
            ctx, pg = await page(route=box(HAL[0] + .0008, HAL[1] - .02, HAL[0] + .02, HAL[1] + .02)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); at = await boat(pg, (HAL[0], HAL[1] - .003), .6, 90, 4); await press(pg, '[data-dp=go-next]')
            at = await boat(pg, at, .6, 0, 7); s = await st(pg); check("27_drifted_in_with_a_next_pass_up", s['title'] == 'Next pass' and 'The boat is inside Box' in s['stop'], [s['title'], s['stop']]); await pg.clock.run_for(66000); s = await press(pg, '[data-dp=back]')
            check("27_back_has_the_boats_last_position", 'The boat was inside Box at its last position' in s['stop'], [s['title'], s['stop']]); check("27_no_errors", not pg.errs, pg.errs); await ctx.close()
            for n, at in (('groundfish', (32.6985, -117.95)), ('mexico', (32.557, -117.30))):
                ctx, pg = await page(); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, at, .6, 90, 4); s = await press(pg, '[data-dp=go-next]')
                for _ in range(7): s = await press(pg, '[data-dp=left]', 100)
                want = 'The boat is inside a Groundfish Exclusion Area' if n == 'groundfish' else 'The boat is in Mexican waters'; check(f"27_{n}_said_with_the_next_pass_elsewhere", s['title'] == 'Next pass' and want in s['also'], [s['title'], s['also']]); await ctx.close()
            ctx, pg = await page(route=box(HAL[0] - .01, HAL[1] - .02, HAL[0] + .01, HAL[1] + .02)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); at = await boat(pg, HAL, .6, 90, .5); at = await boat(pg, at, 5, 90, 1.2); s = await st(pg)
            check("27_motor_on_inside_is_said", 'Under way' in s['warn'] and 'The boat is inside Box' in s['stop'], [s['warn'], s['stop']]); await press(pg, '#readout .x'); s = await st(pg); t = await pg.evaluate(label); check("27_and_on_the_button", s['tab'] == 'Closed' and 'The boat is in closed water' in t and 'line' not in t, [s['tab'], t]); await ctx.close()
            ctx, pg = await page(route=box(HAL[0] - .01, HAL[1] - .02, HAL[0] + .01, HAL[1] + .02)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); at = await boat(pg, HAL, .6, 90, 4); at = await boat(pg, at, 5, 270, 1.2); s = await st(pg)
            check("27_motor_on_inside_with_a_next_pass_up", s['title'] == 'Next pass' and 'The boat is inside Box' in s['stop'], [s['title'], s['stop']]); await ctx.close()
            shore = (33.7089, -118.2830); ctx, pg = await page(route=box(shore[0] - .004, shore[1] - .003, shore[0] - .00005, shore[1] + .003)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, shore, .3, 90, 4); s = await st(pg)
            check("27_no_fan_no_word_of_one", 'reaches land' in s['stop'] and 'fan' not in s['also'], [s['stop'], s['also']]); await ctx.close()

        async def s_closed_last():   # from the last review: a stale last position after a short look at the phone, a map that never loaded, and a noted area the boat is in while the next pass meets it too
            box = lambda la0, lo0, la1, lo1: (lambda pg: pg.route('**/data/mpa.json', lambda r: r.fulfill(json={"areas": [{"name": "Box", "noTake": True, "rule": "No fishing", "rings": [[[la0, lo0], [la1, lo0], [la1, lo1], [la0, lo1]]]}]})))
            far, label = (33.37, -118.22), "document.querySelector('#driftBack').getAttribute('aria-label')"
            for n, start, there in (('in', (HAL[0], HAL[1] - .016), HAL), ('out', HAL, (HAL[0], HAL[1] - .016))):   # the phone wakes for one position a mile off, and sleeps again before the next redraw
                ctx, pg = await page(route=box(HAL[0] - .004, HAL[1] - .006, HAL[0] + .004, HAL[1] + .006)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, start, .6, 90, 4); s = await st(pg); check(f"28_{n}_its_own_line_first", '4 min' in s['title'] or '3 min' in s['title'], s['title'])
                await pg.clock.fast_forward(240000); await pg.evaluate("a => window.__fix(...a)", [*there, .6, 90, 6]); await pg.clock.fast_forward(90000); s = await st(pg)
                check(f"28_{n}_goes_by_the_newest_position", 'Lost the boat' in s['warn'] and ('The boat was inside Box at its last position' in s['stop']) == (n == 'in'), [s['title'], s['warn'], s['stop']]); check(f"28_{n}_no_errors", not pg.errs, pg.errs); await ctx.close()
            async def cut(pg): await pg.route('**/data/mpa.json', lambda r: r.abort())
            ctx, pg = await page(route=cut); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .05, 90, 4); s = await press(pg, '[data-dp=go-next]')
            check("28_no_area_map_is_said_without_a_line_too", 'barely moved' in s['warn'] and 'hasn’t loaded' in s['stop'], [s['warn'], s['stop']]); await ctx.close()
            ctx, pg = await page(route=cut); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .6, 90, 4); s = await press(pg, '[data-dp=go-next]'); check("28_and_once_with_one", s['title'] == 'Next pass' and s['stop'].count('hasn’t loaded') == 1, [s['title'], s['stop']]); await ctx.close()
            ctx, pg = await page(); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, (32.65, -117.95), .05, 90, 4); s = await press(pg, '[data-dp=go-next]')
            check("28_a_groundfish_area_without_a_line", 'barely moved' in s['warn'] and 'The boat is inside a Groundfish Exclusion Area' in s['also'], [s['warn'], s['also']]); await ctx.close()
            ctx, pg = await page(); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, (32.56049, -117.30), .6, 180, 6); s = await press(pg, '[data-dp=go-next]')   # over the border during the pass, so the next pass crosses it too
            check("28_mexico_now_and_on_the_next_pass", 'The boat is in Mexican waters' in s['also'] and 'Mexican waters from about' in s['also'], s['also']); await pg.clock.run_for(66000); s = await st(pg)
            check("28_was_in_mexico_once_lost", 'The boat was in Mexican waters at its last position' in s['also'] and 'The boat is in' not in s['also'], s['also']); await ctx.close()
            ctx, pg = await page(route=box(HAL[0] - .01, HAL[1] - .02, HAL[0] + .01, HAL[1] + .02)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .6, 90, 4); await press(pg, '[data-dp=go-next]'); await press(pg, '#readout .x'); s = await st(pg); t = await pg.evaluate(label)
            check("28_the_button_with_a_next_pass", s['tab'] == 'Closed' and 'The boat is in closed water' in t, [s['tab'], t]); await ctx.close()

        async def s_closed_ends():   # GPT's check, Dec 28: a closed area that comes into the fan by its two short ends, and the last position when the GPS goes just after it came in
            box = lambda la0, lo0, la1, lo1: (lambda pg: pg.route('**/data/mpa.json', lambda r: r.fulfill(json={"areas": [{"name": "Box", "noTake": True, "rule": "No fishing", "rings": [[[la0, lo0], [la1, lo0], [la1, lo1], [la0, lo1]]]}]})))
            far, m = (33.37, -118.22), 1 / 111195; x = m / math.cos(math.radians(HAL[0]))
            ctx, pg = await page(route=box(HAL[0] + 3 * m, HAL[1] - .02, HAL[0] + 5 * m, HAL[1] + .02)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .6, 90, 5); s = await st(pg)   # a strip beside the line, the whole length of the fan
            check("29_a_strip_through_both_ends_of_the_boats_fan", 'The fan already touches Box' in s['also'] and 'Box' not in s['stop'], [s['stop'], s['also']]); s = await press(pg, '[data-dp=go-next]')
            check("29_and_of_the_next_pass", s['title'] == 'Next pass' and 'The fan already touches Box' in s['also'] and 'Box' not in s['stop'], [s['title'], s['stop'], s['also']]); check("29_no_errors", not pg.errs, pg.errs); await ctx.close()
            for n, lo0, lo1, was in (('in', 5, 2000, True), ('out', -2000, 5, False)):   # 5 m from the edge at the last redraw; 50 s with the phone asleep, one position across the edge, and asleep again
                ctx, pg = await page(route=box(HAL[0] - .01, HAL[1] + lo0 * x, HAL[0] + .01, HAL[1] + lo1 * x)); await plan(pg, far); await press(pg, '[data-dp=go-live]'); await boat(pg, (HAL[0], HAL[1] - 75 * x), .6, 90, 4); s = await st(pg); check(f"29_{n}_before", ('The boat is inside Box' in s['stop']) != was and re.search('[34] min', s['title']), [s['title'], s['stop']])
                await pg.clock.fast_forward(50000); await pg.evaluate("a => window.__fix(...a)", [HAL[0], HAL[1] + 14 * x, .6, 90, 6]); await pg.clock.fast_forward(90000); s = await st(pg)
                check(f"29_{n}_goes_by_the_last_position", 'Lost the boat' in s['warn'] and ('The boat was inside Box at its last position' in s['stop']) == was, [s['title'], s['warn'], s['stop']]); await ctx.close()

        async def s_unseen():   # minutes with no GPS aren't drawn as if the boat was seen there
            q = "[...document.querySelectorAll('.leaflet-drift-pane path')].filter(e => ['#ff7a1a'].includes(e.getAttribute('stroke'))).map(e => e.getAttribute('stroke-dasharray') ? 'dots' : 'line')"
            ctx, pg = await page(); at, s = await drifting(pg, minutes=4); await boat(pg, at, .6, 112, 1.2, acc=90); await pg.clock.run_for(100000); v = .6 * .514444 * 175 / 111195; at = (at[0] + v * math.cos(math.radians(112)), at[1] + v * math.sin(math.radians(112)) / math.cos(math.radians(at[0])))
            at = await boat(pg, at, .6, 112, 4); at = await boat(pg, at, 7, 290, 1); s = await st(pg); o = await pg.evaluate(q); check("22_the_gap_is_dotted", s['title'] == 'Next pass' and sorted(o) == ['dots', 'line', 'line'] and 'Pass 2' not in str(s['tags']), [s['title'], o, s['tags']]); check("22_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_reload():   # the phone loads the app again mid-drift: the drift goes on. An old one, or one that was ended, doesn't come back
            ctx, pg = await page(); at, s = await drifting(pg); n = await pg.evaluate("sfcT.drift.D.watch.now.length"); await pg.reload(); await pg.wait_for_function("() => (window.sfcT && sfcT.map)"); await pg.evaluate("c => sfcT.drift.set({ cur: c })", E1); s = await st(pg, 600)
            check("23_the_button_is_there", bool(s['tab']) and s['watches'] == 1 and s['mode'] == 'live', [s['tab'], s['watches'], s['mode']]); at = await boat(pg, at, .6, 112, .5); s = await press(pg, '#driftBack'); check("23_with_its_minutes_and_line", re.search(r'Drifting · [56] min', s['title']) and re.search(r'0\.[56] kn to ESE', s['nums']), [s['title'], s['nums'], n])
            await press(pg, '[data-dp=end]'); check("23_ended_is_gone_from_the_phone", await pg.evaluate("localStorage.getItem('sfc.drift')") is None); await pg.reload(); await pg.wait_for_function("() => (window.sfcT && sfcT.map)"); s = await st(pg, 600); check("23_and_doesnt_come_back", not s['tab'] and s['watches'] == 0, [s['tab'], s['watches']]); await ctx.close()
            ctx, pg = await page(); await drifting(pg); await pg.evaluate("(() => { const k = JSON.parse(localStorage.getItem('sfc.drift')); k.seen -= 11 * 6e4; localStorage.setItem('sfc.drift', JSON.stringify(k)); })()"); await pg.reload(); await pg.wait_for_function("() => (window.sfcT && sfcT.map)"); s = await st(pg, 600)
            check("23_an_old_one_is_dropped", not s['tab'] and await pg.evaluate("localStorage.getItem('sfc.drift')") is None, s['tab']); check("23_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_corner():   # Dana Point Harbor's corner between two points of the line, with no depths on the phone
            async def cut(pg): await pg.route(re.compile(r'/tiles/'), lambda r: r.abort())
            ctx, pg = await page(route=cut); await plan(pg, (33.45, -117.69)); await press(pg, '[data-dp=go-live]'); lo = -117.6914 - 242.95 / (111195 * math.cos(math.radians(33.454211))); await boat(pg, (33.454211, lo), .5 / .514444, 90, 4); s = await st(pg); check("24_the_line_stops_at_the_harbors_corner", 'Dana Point Harbor' in s['stop'], [s['stop'], s['warn'], s['nums']]); await ctx.close()

        async def s_dana():   # Kyle, Dec 25: "Don't recommend halibut fishing inside Dana point harbor."
            ctx, pg = await page(cur={**E1, "u": 0, "v": -.3}); await tap(pg, (33.4600, -117.7000)); check("9_no_drift_offered_inside_the_harbor", not await see(pg, '#driftIt') and await see(pg, '#goIt'))
            await tap(pg, (33.4590, -117.7075)); check("9_but_it_is_just_outside_the_wall", await see(pg, '#driftIt'))
            s = await plan(pg, (33.4560, -117.7010)); check("9_a_start_that_lands_inside_is_not_given", 'inside Dana Point Harbor' in s['warn'] and not s['plan'] and not any('Start here' in t['t'] for t in s['tags']), [s['warn'], s['tags']])
            await pg.evaluate("a => sfcT.drift.set({ cur: a })", {**E1, "u": 0, "v": .3}); s = await plan(pg, (33.4545, -117.7010)); end = await pg.evaluate("(() => { const D = sfcT.drift.D; return D.plan && [D.plan.min, SFCDrift.barred(D.plan.to)]; })()"); check("9_a_line_stops_at_the_harbor", end and end[0] < 30 and not end[1] and 'stops at Dana Point Harbor' in s['stop'], [end, s['stop'], s['warn']])
            await press(pg, '[data-dp=go-live]'); await boat(pg, (33.4600, -117.7000), .5, 90, 4); s = await st(pg); check("9_a_boat_inside_gets_no_line", 'No drift line inside Dana Point Harbor' in s['warn'] and not any('min' in t['t'] for t in s['tags'] if t['t'] != 'First guess'), [s['warn'], s['tags']]); check("9_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_land():   # a line that meets the beach stops there; a tap on land offers nothing
            ctx, pg = await page(cur={**E1, "u": 0, "v": .5}); s = await plan(pg, (33.6515, -118.003)); check("10_the_line_reaches_land", 'reaches land' in s['stop'], [s['stop'], s['warn'], s['nums']]); m = re.search(r'([\d,]+) ft in (\d+) min', s['nums']); check("10_and_the_distance_stops_there_too", m and int(m[2]) < 30 and abs(int(m[1].replace(',', '')) - int(m[2]) * 50.6 * 2) < 160 and f'in {m[2]} min it can be' in s['warn'], [s['nums'], s['warn']]); await tap(pg, (33.65, -117.80)); check("10_no_drift_on_land", not await see(pg, '#driftIt')); check("10_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_offline():   # depths and rock that aren't on the phone: said, never made up
            async def cut(pg): await pg.route(re.compile(r'/tiles/'), lambda r: r.abort())
            ctx, pg = await page(route=cut); s = await plan(pg); await pg.clock.run_for(12000); s = await st(pg); check("11_no_depths_or_rock_says_so", 'aren’t on the phone' in s['say'] and 'aren’t mapped' in s['say'] and s['plan'], [s['say'], s['chart']])
            await press(pg, '[data-dp=go-live]'); await boat(pg, HAL, .6, 112, 4); s = await st(pg); check("11_the_boats_drift_still_works", '0.6 kn to ESE' in s['nums'], s['nums']); check("11_no_errors", not pg.errs, pg.errs); await ctx.close()
            async def gone(pg): await pg.route('**/drift.js*', lambda r: r.fulfill(status=200, content_type='text/javascript', body=''))
            ctx, pg = await page(route=gone, cur='real'); await tap(pg, HAL); check("11_without_its_file_nothing_offers_it", await see(pg, '#goIt') and not await see(pg, '#driftIt') and not pg.errs, pg.errs); await ctx.close()

        async def s_share():   # the other users of the boat's GPS go on: a recording, the copy card, the anchor
            ctx, pg = await page(); await pg.evaluate("document.querySelector('#btnTrack').click()"); at, s = await drifting(pg); check("12_a_track_records_along", s['watches'] == 2 and await pg.evaluate("document.querySelector('#recPill') && !document.querySelector('#recPill').hidden"), s['watches'])
            await pg.evaluate("document.querySelector('.boat').dispatchEvent(new MouseEvent('click', { bubbles: true }))"); await pg.wait_for_timeout(300); s = await st(pg); check("12_a_tap_on_the_boat_copies_as_before", await see(pg, '#meGo') and s['mode'] == 'live' and s['tab'], s['tab']); await press(pg, '#driftBack'); s = await press(pg, '[data-dp=end]'); check("12_ending_the_drift_leaves_the_track", s['watches'] == 1 and s['awake'] == 1 and await see(pg, '.boat'), [s['watches'], s['awake']]); check("12_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_hide():   # Hide my stuff: a saved spot and a catch right where the drift is never show, by name or by mark, on the card, the lines, the button or Go To
            own = {"sfc.marks": [{"name": "Zebra ledge", "lat": HAL[0], "lon": HAL[1], "type": "pin", "t": "2026-12-01T18:00:00Z"}]}; fish = {"id": "c1", "species": "Zebraperch", "lat": HAL[0], "lon": HAL[1], "t": "2026-12-01T18:00:00Z", "note": "Zebra bait"}
            async def said(hide):
                ctx, pg = await page(hide=hide); await pg.evaluate("o => { for (const [k, v] of Object.entries(o)) localStorage.setItem(k, JSON.stringify(v)); }", own); await pg.evaluate("e => new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const t = o.result.transaction('log', 'readwrite'); t.objectStore('log').put(e); t.oncomplete = () => { o.result.close(); r(); }; }; })", fish)
                await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900); logged = await pg.evaluate("new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').count(); q.onsuccess = () => { o.result.close(); r(q.result); }; }; })"); await pg.evaluate("a => sfcT.drift.set({ cur: a[0], wind: a[1] })", [E1, CALM])
                look = lambda: pg.evaluate("[document.body.innerText, ...[...document.querySelectorAll('[aria-label], [title], canvas')].filter(e => e.checkVisibility()).map(e => (e.getAttribute('aria-label') || '') + ' ' + (e.title || ''))].join('\\n') + ' marks:' + [...document.querySelectorAll('.mk, .ck')].filter(e => e.checkVisibility()).length")
                out = []; at, s = await drifting(pg); out.append(await look()); at = await boat(pg, at, 7, 290, 1); s = await press(pg, '[data-dp=same]'); out.append(await look()); s = await press(pg, '[data-dp=go-pass]', 700); out.append(await look()); m = s['mode'] if logged == 1 else 'no catch'; errs = pg.errs; await ctx.close(); return out, m, errs
            (off, m1, e1), (on, m2, e2) = await asyncio.gather(said(False), said(True)); shows = lambda o: [bool(re.search('zebra', t, re.I)) or not t.endswith('marks:0') for t in o]
            check("15_the_check_can_see_a_saved_spot", all(shows(off)) and m1 == 'next', shows(off)); check("15_nothing_of_mine_shows_while_hidden", not any(shows(on)) and m2 == 'next', shows(on)); check("15_no_errors", not e1 + e2, e1 + e2)

        async def s_other_time():   # Go To's big panel up, the map at another day: the button that names the day and the Drift button stand side by side
            boxes = "['#mapAt', '#driftBack', '#navbar', '#navbar button', '.nd-more', '#navFull', '#ndAct', '#routebar', '#low', '#stamp', '#navBack', '#tools button', '#views'].flatMap(q => [...document.querySelectorAll(q)].map(e => [q, e])).filter(([q, e]) => e.checkVisibility() && e.getClientRects().length).map(([q, e]) => { const b = e.getBoundingClientRect(), hit = [[.1, .15], [.9, .15], [.5, .5], [.1, .85], [.9, .85]].filter(([x, y]) => { const h = document.elementFromPoint(b.left + b.width * x, b.top + b.height * y); return h && (h === e || e.contains(h)); }).length; return { q, b: [b.left, b.top, b.right, b.bottom], hit, cut: e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1, t: e.innerText.replace(/\\s+/g, ' ').trim() }; })"
            meet = lambda x, y: x[0] < y[2] - 1 and x[2] > y[0] + 1 and x[1] < y[3] - 1 and x[3] > y[1] + 1
            async def one(k, vp, route=False, wide=False):
                n = f"16_{k}{'_route' if route else ''}{'_wide' if wide else ''}"; ctx, pg = await page(vp, wide=wide, arrows="now")
                day = "!!document.querySelector(\"#wbShelf [data-day='2026-12-10']\")"
                for _ in range(20):   # (the days come with the currents' file, which can be late on a busy machine)
                    if await pg.evaluate(day): break
                    q = await pg.evaluate("document.querySelector('#curDay').checkVisibility() ? '#curDay' : '#btnFc'"); await press(pg, q, 700)
                await pg.wait_for_selector("#wbShelf [data-day='2026-12-10']", state="attached", timeout=5000); await pg.evaluate("document.querySelector(\"#wbShelf [data-day='2026-12-10']\").click()"); await pg.wait_for_timeout(1000); await press(pg, '#btnFc'); await plan(pg); await press(pg, '[data-dp=go-start]', 900)
                if route: await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(700)
                await pg.evaluate("a => window.__fix(...a)", [HAL[0] - .01, HAL[1], 4, 10, 6]); await pg.wait_for_timeout(400)
                await pg.evaluate("document.querySelector('#toast').hidden = true"); await pg.wait_for_timeout(300)
                await still_boxes(pg, "#driftBack", "#navbar")
                await pg.screenshot(path=f"{OUT}/{n}.png"); o = await pg.evaluate(boxes); by = {x['q']: x for x in o}; d, m = by.get('#driftBack'), by.get('#mapAt')
                room = k in ('320', 'side_small', 'side_mid') and route   # (there the map goes back to now instead: 0.36.83)
                check(f"{n}_both_are_there", bool(d) and (bool(m) and m['t'].startswith('Currents Thu') and m['t'].endswith('Show now') or room and not m), [x['q'] + ' ' + x['t'][:40] for x in o]); check(f"{n}_and_neither_covers_anything", all(x['hit'] == 5 and not x['cut'] and not [y['q'] for y in o if y is not x and not (route and k == '320' and y['q'] == '#navbar') and meet(x['b'], y['b'])] for x in (d, m) if x), [(x['q'], x['b'], x['hit'], x['cut'], [y['q'] for y in o if y is not x and not (route and k == '320' and y['q'] == '#navbar') and meet(x['b'], y['b'])]) for x in (d, m) if x])
                if k == '320' and wide and not route:
                    # End used to put the steering panel over both buttons. Check
                    # the saved hour and touch targets again after Keep going.
                    await pg.evaluate("document.documentElement.style.webkitTextSizeAdjust='200%'")
                    await pg.wait_for_selector('#navbar.largeCopy')
                    for width, height in [(480, 320), (320, 568)]:
                        await pg.set_viewport_size(dict(width=width, height=height))
                        for step, button in [('go', None), ('ask', '#navEnd'), ('kept', '#navAskNo')]:
                            if button:
                                await pg.tap(button, timeout=5000)
                            # The End prompt ignores repeat taps for 500 ms.
                            await pg.wait_for_timeout(750)
                            if button:
                                await pg.wait_for_selector("#navAsk", state="visible" if step == "ask" else "hidden", timeout=5000)
                            await still_boxes(pg, "#mapAt", "#driftBack", "#navbar")
                            pair = [x for x in await pg.evaluate(boxes) if x['q'] in ('#mapAt', '#driftBack')]
                            check(f"{n}_{width}_{step}", len(pair) == 2 and
                                  all(x['hit'] == 5 and not x['cut'] for x in pair) and
                                  not meet(pair[0]['b'], pair[1]['b']) and
                                  m and any(x['q'] == '#mapAt' and x['t'].replace(' ', '') == m['t'].replace(' ', '') for x in pair) and
                                  await pg.is_visible('#navAsk') == (step == 'ask'), pair)
                check(f"{n}_no_errors", not pg.errs, pg.errs)
                await ctx.close()
            every = {**SIZES, 'side_mid': (667, 375), '375': (375, 667), '360': (360, 640), 'pad': (768, 1024)}; await asyncio.gather(*[one(k, v) for k, v in every.items()]); await asyncio.gather(*[one(k, v, True) for k, v in every.items()]); await asyncio.gather(one('320', SIZES['320'], wide=True), one('390', SIZES['390'], wide=True), one('side', SIZES['side'], wide=True))

        async def s_button():   # the folded Drift button covers no other button or notice, and nothing covers it: with a route, a recording and Go To, big or hidden, in every mix
            near = "(() => { const d = document.querySelector('#driftBack'); if (!d.checkVisibility()) return null; const b = d.getBoundingClientRect(), out = [], n = [[.1, .15], [.9, .15], [.5, .5], [.1, .85], [.9, .85]].filter(([x, y]) => { const h = document.elementFromPoint(b.left + b.width * x, b.top + b.height * y); return h && d.contains(h); }).length; for (const e of document.querySelectorAll('button, input, a, #stamp, #low, #recPill, #legend, .nd, .nd-more')) { if (e === d || d.contains(e) || e.closest('.leaflet-map-pane') || !e.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue; const r = e.getBoundingClientRect(), x = Math.min(b.right, r.right) - Math.max(b.left, r.left), y = Math.min(b.bottom, r.bottom) - Math.max(b.top, r.top); if (x > 1 && y > 1) out.push([e.id || e.className || e.textContent.trim().slice(0, 20), Math.round(x), Math.round(y)]); } return { b: [b.left, b.top, b.right, b.bottom].map(Math.round), in: b.left >= 0 && b.top >= 0 && b.right <= innerWidth && b.bottom <= innerHeight, n, out }; })()"
            async def one(k, vp, rec, wide=False):
                n = f"17_{k}{'_rec' if rec else ''}{'_wide' if wide else ''}"; ctx, pg = await page(vp, wide=wide); at, s = await drifting(pg)
                async def look(name):
                    await pg.evaluate("document.querySelector('#toast').hidden = true")
                    targets = ("#driftBack", "#recPill") if rec and name != 'plain' else ("#driftBack",)
                    await pg.wait_for_timeout(500)
                    await still_boxes(pg, *targets)
                    u = await pg.evaluate(near); await pg.screenshot(path=f"{OUT}/{n}-{name}.png"); check(f"{n}_{name}", bool(u) and u['in'] and u['n'] == 5 and not u['out'], u)
                    if rec and name != 'plain': u = await pg.evaluate("(() => { const p = document.querySelector('#recPill'), b = p.querySelector('b').getBoundingClientRect(), r = document.createRange(); r.selectNodeContents(p.firstChild); const q = r.getBoundingClientRect(), a = p.getBoundingClientRect(), t = document.querySelector('#stamp').getBoundingClientRect(); return { ok: q.right <= b.left && q.left >= a.left && q.top >= a.top - 1 && q.bottom <= a.bottom + 1 && b.right <= a.right && b.bottom <= a.bottom && p.querySelector('b').scrollWidth <= Math.ceil(b.width) && !(a.left < t.right && a.top < t.bottom && a.right > t.left && a.bottom > t.top), q: [q.left, q.top, q.right, q.bottom], b: [b.left, b.right], a: [a.left, a.top, a.right, a.bottom], t: t.right }; })()"); check(f"{n}_{name}_recording_is_whole", u['ok'], u)
                click = lambda q: pg.evaluate("q => document.querySelector(q).click()", q)
                await press(pg, '[data-dp=x]'); await look('plain')
                if rec: await click('#btnTrack'); await pg.evaluate("a => window.__fix(...a)", [*at, .3, 112, 6]); await look('recording')
                await click('#btnRuler'); await look('route'); await click('#rbClose')
                await press(pg, '#driftBack'); at = await boat(pg, at, 7, 290, 1); await press(pg, '[data-dp=same]'); await press(pg, '[data-dp=go-pass]', 700); await look('go_to')
                await click('#btnRuler'); await look('go_to_route'); await click('#navFull'); await look('hidden_route'); await click('#rbClose'); await look('hidden'); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()
            every = {**SIZES, 'side_mid': (667, 375), '375': (375, 667), '360': (360, 640), 'pad': (768, 1024)}; todo = [(k, v, r) for k, v in every.items() for r in (False, True)] + [('320', SIZES['320'], True, True), ('side_small', SIZES['side_small'], True, True)]
            for i in range(0, len(todo), 4): await asyncio.gather(*[one(*x) for x in todo[i:i + 4]])

        async def s_frame():   # Go To's first look at a trip shows the boat and the spot, neither under the folded Drift button
            seen = "(() => { const d = document.querySelector('#driftBack'), b = d.getBoundingClientRect(), m = sfcT.map.getContainer().getBoundingClientRect(), t = JSON.parse(localStorage.getItem('sfc.navTo')); let boat; sfcT.map.eachLayer(l => { if (l.options.icon?.options.className === 'boat') boat = l.getLatLng(); }); return d.checkVisibility() && [boat, [t.lat, t.lon]].map(p => { const q = sfcT.map.latLngToContainerPoint(p), x = q.x + m.left, y = q.y + m.top; return Math.round(Math.max(b.left - x, x - b.right, b.top - y, y - b.bottom)); }); })()"
            async def one(k, vp):
                ctx, pg = await page(vp); at, s = await drifting(pg); await press(pg, '[data-dp=x]'); got = {}
                for deg in range(0, 360, 45):
                    for nm in (.7, 4):
                        to = [at[0] + nm / 60 * math.cos(math.radians(deg)), at[1] + nm / 50 * math.sin(math.radians(deg))]
                        await pg.evaluate("([a, o]) => { sfcT.short.tap(a, o); document.querySelector('#goIt').click(); }", to); await pg.wait_for_timeout(250); got[f"{deg}/{nm}"] = await pg.evaluate(seen)
                        if got[f"{deg}/{nm}"] and min(got[f"{deg}/{nm}"]) < 9: await pg.screenshot(path=f"{OUT}/24_{k}_{deg}_{nm}.png")
                check(f"24_{k}_boat_and_spot_clear_of_the_button", all(v and min(v) >= 9 for v in got.values()), {a: v for a, v in got.items() if not v or min(v) < 9}); await ctx.close()
            async def own(k, vp):   # the same for the planner's own trip to a start, where the button only appears as the trip begins
                got = {}
                for deg in (0, 90, 180, 270):
                    ctx, pg = await page(vp); await plan(pg); f = await pg.evaluate("sfcT.drift.D.plan.from"); await pg.evaluate("a => sfcT.short.fix(...a, 0)", [f['lat'] + math.cos(math.radians(deg)) / 60, f['lon'] + math.sin(math.radians(deg)) / 50])
                    await press(pg, '[data-dp=go-start]', 400); await pg.evaluate("a => window.__fix(...a)", [f['lat'] + math.cos(math.radians(deg)) / 60, f['lon'] + math.sin(math.radians(deg)) / 50, .1, 112, 6]); await pg.wait_for_timeout(300); got[deg] = await pg.evaluate(seen); await ctx.close()
                check(f"24_{k}_own_trip_too", all(v and min(v) >= 9 for v in got.values()), got)
            await asyncio.gather(*[one(k, v) for k, v in SIZES.items()]); await asyncio.gather(own('320', SIZES['320']), own('side_small', SIZES['side_small']))

        async def s_words():   # conditions only, and nothing sent
            ctx, pg = await page(); sent = []; pg.on('request', lambda r: sent.append(r.url)); at, s = await drifting(pg); text = s['text']; at = await boat(pg, at, 7, 290, 1); text += (await st(pg))['text']; bad = [u for u in sent if not re.search(r'/tiles/|gis\.ngdc|/data/|weather\.gov|noaa|arcgis|\.png|\.webp|\.woff2', u)]; check("13_nothing_about_the_drift_is_sent", not bad and not any(re.search(r'33\.69\d', u) for u in sent), bad[:5])
            src = await pg.evaluate("fetch('drift.js').then(r => r.text())"); check("13_never_go_no_go_or_safe", not re.search(r'\b(safe|safely|no-go|good to go|hot ?spot|best bite)\b', re.sub(r'search-and-rescue', '', src), re.I) and 'safe' not in text.lower()); await ctx.close()

        async def s_sizes():   # every size, and Night, Sun and Night vision: all in reach, nothing cut, the tags on the map
            async def one(k, look='day', wide=False):
                n = f"14_{k}_{look}{'_wide' if wide else ''}"; ctx, pg = await page(SIZES[k], look, wide=wide); await tap(pg, HAL); await pg.screenshot(path=f"{OUT}/{n}-tap.png"); q = await pg.evaluate("[...document.querySelectorAll('#readout .row button')].filter(e => e.checkVisibility()).map(e => { const r = document.createRange(); r.selectNodeContents(e); const a = r.getBoundingClientRect(), b = e.getBoundingClientRect(); return [e.id, a.left >= b.left && a.right <= b.right && b.right <= document.querySelector('#readout').getBoundingClientRect().right, Math.round(b.width), Math.round(b.height)]; })"); ids = [x[0] for x in q]; check(f"{n}_the_four_buttons_fit_and_3d_with_room", [i for i in ids if i != "b3dReadout"] == ["goIt", "markIt", "driftIt", "rdMore"] and ("b3dReadout" in ids) == (k in ("390", "ipad")) and all(x[1] and x[2] >= 44 and x[3] >= 44 for x in q), q)
                s = await plan(pg); await pg.screenshot(path=f"{OUT}/{n}-plan.png"); check(f"{n}_plan_fits", clear(s), info(s)); at, s = await drifting(pg); await pg.screenshot(path=f"{OUT}/{n}-live.png"); check(f"{n}_live_fits", clear(s), info(s))
                at = await boat(pg, at, 7, 290, 1); s = await press(pg, '[data-dp=left]', 500); await pg.screenshot(path=f"{OUT}/{n}-next.png"); check(f"{n}_next_fits", clear(s), info(s)); s = await press(pg, '[data-dp=go-pass]', 700); await pg.screenshot(path=f"{OUT}/{n}-goto.png"); check(f"{n}_the_way_back_is_in_reach", s['tabB'] and s['tabB'][4], s['tabB']); u = await pg.evaluate("(() => { const e = document.querySelector('#driftBack'), b = e.getBoundingClientRect(), hit = [[.2, .15], [.8, .15], [.5, .5], [.2, .85], [.8, .85]].filter(([x, y]) => { const q = document.elementFromPoint(b.left + b.width * x, b.top + b.height * y); return q && q.closest('#driftBack'); }).length; return [hit, Math.round(b.width), Math.round(b.height)]; })()"); check(f"{n}_and_nothing_covers_it", u[0] == 5 and min(u[1:]) >= 44, u); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()
            await asyncio.gather(*[one(k) for k in SIZES]); await asyncio.gather(one('390', 'nv'), one('320', 'sun'), one('side', 'night'), one('320', wide=True), one('390', wide=True))

        jobs = {k: f for k, f in locals().items() if k.startswith('s_')}; gate = asyncio.Semaphore(3)
        async def run(k):
            async with gate:
                try: await jobs[k]()
                except Exception as e: check(f"{k}_ran", False, f"{type(e).__name__}: {e}"[:600])
        await asyncio.gather(*[run(k) for k in (ONLY or jobs)]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else '')); sys.exit(1 if fails else 0)
if __name__ == "__main__": asyncio.run(main())
