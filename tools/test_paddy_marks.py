"""Kelp paddy marks (spec: "Kelp paddies and pockets of water: the requirement", the paddy part; Kyle, Dec 25, 2026: "Paddies first, water later").
A mark that moves with the current: a likely area that grows by the hour, never a point, and nothing at all where there's no current to go by.
The current here is made up (one steady push in the measured file, another in the forecast), so where a mark must end up is plain arithmetic.
Every position is made up.
    python3 tools/run_gate.py --only test_paddy_marks.py"""
import asyncio, base64, datetime, json, math, os, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('PADDY_SHOTS', '/tmp/paddy-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # Fri Dec 11, 12:15 PM Pacific; the radar's newest hour is 9 AM Pacific
SEA, FAR, NEARMX = (32.95, -117.75), (30.9, -120.9), (32.568, -117.40)   # in the radar's reach; outside it; close to the border
FC_UV, PAST_UV = (20, 10), (-15, 20)   # cm/s east, north
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, 'fixtures', 'data-2026-12-11')
KM, NM = 111.32, 1.852
def enc(b): return base64.b64encode(bytes(x & 255 for x in b)).decode()
def dec(s): return [x - 256 if x > 127 else x for x in base64.b64decode(s)]
def forecast(uv=FC_UV, later=0):   # the day's own file with one steady current in every cell the radar covers
    d = json.load(open(f'{DATA}/curfc.json')); d['t0h'] += later
    for g in d['grids']:
        p = dec(g['p']); g['t0h'] += later; g.pop('wind', None)
        for i in range(0, len(p), 26):
            if p[i] != -128: p[i:i + 26] = [uv[0]] + [0] * 12 + [uv[1]] + [0] * 12
        g['p'] = enc(p)
    return json.dumps(d)
def measured(uv=PAST_UV, drop=()):   # drop: the hours (from the newest, back) the radar missed
    d = json.load(open(f'{DATA}/pastcur.json'))
    for g in d['grids']:
        for k, v in (('u', uv[0]), ('v', uv[1])): g[k] = ['i8:' + enc([x if x == -128 else v for x in dec(s[3:])]) for s in g[k]]
        keep = [i for i, h in enumerate(g['h']) if d['newest'] - h not in drop]
        for k in ('h', 'u', 'v'): g[k] = [g[k][i] for i in keep]
    return json.dumps(d)
def moved(at, uv, hours): return (at[0] + uv[1] / 1e5 * hours * 3600 / KM, at[1] + uv[0] / 1e5 * hours * 3600 / (KM * math.cos(math.radians(at[0]))))
def nm(a, b): return math.hypot((b[0] - a[0]) * KM, (b[1] - a[1]) * KM * math.cos(math.radians(a[0]))) / NM
ms = lambda t: int(t.timestamp() * 1000)
MOCK = """(() => { const on = new Map(); let n = 0, last = null; const g = { watchPosition(a, b) { const k = ++n; on.set(k, [a, b]); if (last) setTimeout(() => on.has(k) && a(last), 0); return k; }, clearWatch(k) { on.delete(k); },
    getCurrentPosition(a, b) { setTimeout(() => window.__once ? a(window.__once()) : b({ code: 2 }), window.__slow || 5); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  const pos = (lat, lon, accuracy = 6, old = 0) => ({ coords: { latitude: lat, longitude: lon, accuracy, speed: .2, heading: 170 }, timestamp: Date.now() - old }); window.__pos = pos;
  window.__fix = (...a) => { last = pos(...a); for (const [f] of [...on.values()]) f(last); };
  Object.defineProperty(Navigator.prototype, 'clipboard', { get: () => ({ writeText: t => { window.__clip = t; return Promise.resolve(); } }) }); Object.defineProperty(Navigator.prototype, 'canShare', { get: () => undefined }); })();"""
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', rd = $('#readout'), pd = $('#readout .pdc'), open = vis(pd), box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => +v.toFixed(1)); };
  const btn = open ? [...pd.querySelectorAll('button')].filter(vis) : [], cut = open ? [...rd.querySelectorAll('*')].filter(e => vis(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).filter(e => { const r = document.createRange(); r.selectNodeContents(e); const a = r.getBoundingClientRect(), b = (e.closest('button') || rd).getBoundingClientRect(); return a.left < b.left - 1 || a.right > b.right + 1 || a.right > innerWidth + 1; }).map(e => e.innerText) : [];
  const L0 = JSON.parse(localStorage.getItem('sfc.paddies') || '[]'), P = window.sfcT.pad;
  return { open, card: open ? pd.innerText.replace(/\\s+/g, ' ').trim() : '', rd: vis(rd) ? rd.innerText.replace(/\\s+/g, ' ').trim() : '', box: open ? box(rd) : null, W: innerWidth, H: innerHeight, btn: btn.map(b => [b.id, b.innerText.trim(), Math.round(b.getBoundingClientRect().height), Math.round(b.getBoundingClientRect().width)]), cut,
    list: L0, at: P ? P.list().map(p => P.where(p.id)) : null, areas: document.querySelectorAll('.leaflet-paddy-pane path.pdarea').length, dots: document.querySelectorAll('.leaflet-marks-pane .pdm').length, lines: document.querySelectorAll('.leaflet-paddy-pane path.pdline').length, labs: [...document.querySelectorAll('.pdl')].filter(vis).map(e => e.innerText.trim()),
    toast: vis($('#toast')) ? $('#toast').innerText.trim() : '', placing: document.body.classList.contains('placing'), mine: vis($('#paddyBox')) ? $('#paddyBox').innerText.replace(/\\s+/g, ' ') : '', over: document.documentElement.scrollWidth > innerWidth, me: rd.classList.contains('me') && vis(rd) }; })()"""
INK = """(() => { const rgb = s => { const c = s.match(/[\\d.]+/g).map(Number); return c.length < 4 ? [...c, 1] : c; }, lum = c => { const [r, g, b] = c.map(v => { v = Math.min(255, v) / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bar = document.querySelector('#readout'), red = getComputedStyle(bar).filter.includes('sdnv'), seen = ([r, g, b]) => red ? [r + .7152 * g + .0722 * b, .12 * r + .0858 * g + .0087 * b, 0] : [r, g, b];
  const back = e => { const c = rgb(getComputedStyle(e).backgroundColor); return c[3] >= 1 || e === bar ? c.slice(0, 3) : back(e.parentElement); };
  return [...bar.querySelectorAll('*')].filter(e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const a = lum(seen(rgb(getComputedStyle(e).color))), b = lum(seen(back(e))); return [e.innerText.slice(0, 30), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }); })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(at=FIX, vp=(390, 844), state=None, paddies=None, fc=None, past=None, sees=None, ctx=None, store=''):
            touch = vp[0] < 1000; own = ctx is None
            if own:
                ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block', accept_downloads=True)
                await ctx.add_init_script(MOCK + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"');"
                    + (f"localStorage.setItem('sfc.paddies', {json.dumps(json.dumps(paddies))});" if paddies is not None else '') + store
                    + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'speed': 20, 'navDash': False, **(state or {})}))}); }}")
            pg = await ctx.new_page(); pg.errs = []; pg.net = {'on': True, 'fc': fc or forecast(), 'past': past}; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=at)
            async def serve(r):
                u = r.request.url
                if sees is not None: sees.append(u + ' ' + (r.request.post_data or ''))
                if not u.startswith(BASE) or not pg.net['on']: await r.abort()
                elif 'data/curfc.json' in u: await r.fulfill(body=pg.net['fc'], content_type='application/json')
                elif 'data/pastcur.json' in u: await (r.fulfill(body=pg.net['past'], content_type='application/json') if pg.net['past'] else r.abort())
                else: await r.continue_()
            await pg.route('**/*', serve); await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
            return ctx, pg
        async def st(pg, wait=250): await pg.wait_for_timeout(wait); return await pg.evaluate(STATE)
        async def js(pg, code, wait=300): await pg.evaluate(f"void ({code})"); return await st(pg, wait)
        async def press(pg, sel, wait=350): await pg.click(sel, timeout=5000); return await st(pg, wait)
        async def boat(pg, at=SEA, *a):   # the boat drawn at a position, and its card open
            await js(pg, "document.querySelector('#btnLocate').click()", 100); await pg.evaluate("a => window.__fix(...a)", [*at, *a]); await pg.wait_for_timeout(500)
            return await js(pg, "document.querySelector('.boat').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))", 400)
        async def later(pg, hours): await pg.clock.fast_forward(int(hours * 3600 * 1000)); return await st(pg, 600)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, name, pg): check(f"{name}_no_page_errors", not pg.errs, pg.errs); await ctx.close()
        def mark(at=SEA, hours=4, **k): return {'id': 'k' + k.pop('id', 'aaaaaaaa'), 't': ms(FIX) - int(hours * 36e5), 'lat': at[0], 'lon': at[1], 'by': 'boat', **k}

        async def basics():   # marked from the boat, found again hours later, with no signal at all
            sees = []; ctx, pg = await page(sees=sees); s = await boat(pg)
            check("boat_card_offers_it", await pg.locator('#readout.me #mePad').is_visible() and s['me'], s['rd'])
            n = len(sees); s = await press(pg, '#mePad'); it = (s['list'] or [{}])[0]
            check("marked_where_the_boat_is", len(s['list']) == 1 and abs(it['lat'] - SEA[0]) < 1e-5 and abs(it['lon'] - SEA[1]) < 1e-5 and abs(it['t'] - ms(FIX)) < 60000 and it['by'] == 'boat', s['list'])
            check("keeps_temperature_and_current", 50 < it.get('f', 0) < 75 and it.get('cu') and it['cu']['kn'] >= 0, it)
            check("its_card_opens", s['open'] and 'Kelp paddy' in s['card'] and 'Marked today, 12:1' in s['card'], s['card'])
            check("an_area_from_the_start", s['areas'] >= 1 and .35 <= s['at'][0]['r'] <= .5, s['at'])
            pg.net['on'] = False; s = await later(pg, 4); w = s['at'][0]; age = (await pg.evaluate("Date.now()") - it['t']) / 36e5; want = moved(SEA, FC_UV, age)
            check("moved_with_the_current", nm((w['lat'], w['lon']), want) < .03, [w, want])
            check("area_grew_by_the_table", abs(w['r'] - (.9 + (age - 3) / 3)) < .06, w)
            check("card_says_how_far_and_give_or_take", '1.7 nm ENE' in s['card'] and 'Likely moved' in s['card'] and '1.2 nm' in s['card'] and 'give or take' in s['card'] and '4 hours' in s['card'], s['card'])
            check("says_likely_and_no_odds", 'ikely' in s['card'] and not any(q in s['card'] for q in ('8 times', '8 in 10', '80%', 'will be', 'is here')), s['card'])
            check("says_not_a_sighting", 'Not a sighting' in s['card'], s['card'])
            check("map_shows_mark_line_area_middle", s['areas'] >= 1 and s['lines'] >= 1 and 'Likely here now' in s['labs'] and 'Marked' in s['labs'], s)
            await shot(pg, 'four-hours')
            s = await later(pg, 10); w = s['at'][0]   # 17 hours after the radar's newest reading: the map's own current is long gone
            check("no_signal_all_day_still_moves", not w['gap'] and nm((w['lat'], w['lon']), moved(SEA, FC_UV, (await pg.evaluate('Date.now()') - it['t']) / 36e5)) < .06 and w['r'] > 3.7, w)
            check("the_maps_own_current_still_stops", await pg.evaluate("sfcT.pad.mapFc(%f, %f)" % SEA) is None)
            out = [u for u in sees[n:] if not u.startswith(BASE)]; mine = [u for u in sees[n:] if '32.95' in u or '117.75' in u]
            check("nothing_sent_about_it", not mine and not any('scb-api' in u for u in out), [mine[:3], out[:3]])
            await close(ctx, 'basics', pg)

        async def measured_wins():   # a mark from before the forecast starts: the measured hours carry it, then the forecast
            m = mark(hours=12.25); ctx, pg = await page(paddies=[m], past=measured()); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 1200); s = await st(pg); w = s['at'][0]   # marked at midnight; radar to 9 AM (its last step is 7 AM, good to 8:30)
            want = moved(moved(SEA, PAST_UV, 9), FC_UV, 3.25)
            check("measured_first_then_forecast", nm((w['lat'], w['lon']), want) < .25 and w['m'] > 8 and w['f'] > 3, [w, want]); check("smaller_area_when_measured", 2.6 < w['r'] < 3.3, w['r'])
            check("says_measured_then_forecast", 'measured, then forecast' in s['card'], s['card']); await close(ctx, 'measured', pg)
            for name, drop, ok in (("six_hours", (5, 8), True), ("nine_hours", (5, 8, 11), False)):   # hours with no reading of their own, whichever side they're filled from
                ctx, pg = await page(paddies=[mark(hours=20.25)], past=measured(drop=drop)); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 1200); s = await st(pg); w = s['at'][0]
                check(f"a_hole_of_{name}", (not w['gap'] and w['r'] > 5.5 and w['h'] >= 5.5) if ok else (w['gap'] and s['areas'] == 0 and 'No current reading here' in s['card']), [w, s['card']]); await close(ctx, name, pg)   # (5.5: the forecast's own table; measured all the way it would be 4.7)
            # the signal comes back: the measured current takes the forecast's place
            ctx, pg = await page(at=FIX, paddies=[mark(hours=0)]); pg.net['on'] = False; s = await later(pg, 9); a = s['at'][0]
            d = json.loads(measured()); 
            for g in d['grids']:
                for k in range(3): g['h'].append(g['h'][-1] + 3); g['u'].append(g['u'][-1]); g['v'].append(g['v'][-1])
            pg.net.update(on=True, fc=forecast(later=9), past=json.dumps(d)); await js(pg, "sfcT.pad.fresh()", 2500); s = await st(pg, 500); c = s['at'][0]
            check("measured_replaces_forecast", a['m'] == 0 and c['m'] > 4 and c['lon'] < a['lon'] - .02, [a, c]); await close(ctx, 'back', pg)

        async def weak_signal():   # the area never vanishes because a new forecast came and the big file of measured hours didn't
            ctx, pg = await page(paddies=[mark(hours=0)]); pg.net['on'] = False; s = await later(pg, 14); a = s['at'][0]; pg.net.update(on=True, fc=forecast(later=14)); await js(pg, "sfcT.pad.fresh()", 2500); c = (await st(pg, 500))['at'][0]
            check("area_stays_when_the_signal_is_weak", a['r'] and c['r'] and abs(c['r'] - a['r']) < .3 and nm((a['lat'], a['lon']), (c['lat'], c['lon'])) < .3, [a, c])
            _, p2 = await page(at=FIX + datetime.timedelta(hours=14.2), ctx=ctx, fc=forecast(later=14)); c = (await st(p2, 1200))['at'][0]; check("and_after_the_app_is_opened_again", c['r'] and nm((a['lat'], a['lon']), (c['lat'], c['lon'])) < .4, c)
            check("what_is_kept_has_no_position", '32.9' not in (w := await p2.evaluate("localStorage.getItem('sfc.paddyWay')")) and '117.' not in w, w[:200]); await close(ctx, 'weak', p2)
            ctx, pg = await page(paddies=[mark(hours=20.25)], past=measured(), store="Object.defineProperty(Navigator.prototype, 'onLine', { get: () => false });"); s = await st(pg, 1500); check("opened_with_no_signal_uses_the_saved_file", s['at'][0]['r'], s['at']); await close(ctx, 'offline', pg)
            ctx, pg = await page(paddies=[mark(hours=20.25)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 1500); s = await st(pg); check("not_loaded_isnt_called_no_reading", s['at'][0]['need'] and 'loaded' in s['card'] and 'No current reading' not in s['card'] and s['areas'] == 0, [s['at'], s['card']]); await close(ctx, 'need', pg)

        async def clock():   # a phone clock that was ahead when it was marked: no small, sure area that never grows
            ctx, pg = await page(paddies=[mark(hours=-3)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 700); s = await st(pg); check("marked_later_than_now_isnt_guessed", s['at'][0]['clock'] and s['at'][0]['r'] is None and s['areas'] == 0 and 'clock' in s['card'], [s['at'], s['card']])
            await pg.evaluate("a => { window.__once = () => window.__pos(...a); }", list(SEA)); s = await press(pg, '#pdSee', 700); x = s['list'][0]['s'][0]; check("seen_again_puts_it_right", abs(x['t'] - await pg.evaluate("Date.now()")) < 60000 and s['at'][0]['r'] and s['at'][0]['r'] < .5, [x, s['at']]); s = await later(pg, 3); check("and_it_grows_again", s['at'][0]['r'] > .8, s['at']); await close(ctx, 'clock', pg)

        async def nothing_known():   # outside the radar's reach, and after two days
            ctx, pg = await page(paddies=[mark(FAR, 3)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 700); s = await st(pg); w = s['at'][0]
            check("no_current_no_guess", w['gap'] and w['r'] is None and s['areas'] == 0 and s['lines'] == 0 and s['dots'] == 1, s)
            check("no_current_says_so", 'No current reading here' in s['card'] and 'give or take' not in s['card'] and 'Go to your mark' in s['card'], s['card']); await shot(pg, 'no-current'); await close(ctx, 'none', pg)
            ctx, pg = await page(paddies=[mark(hours=47.5)], past=measured()); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 1000); s = await st(pg); check("just_under_two_days_still_an_area", s['at'][0]['r'] and s['areas'] >= 1, s['at'])
            s = await later(pg, 1); check("two_days_stops", s['at'][0]['old'] and s['at'][0]['r'] is None and s['areas'] == 0 and 'stopped guessing' in s['card'] and 'I see it again' in s['card'] and 'Delete mark' in s['card'], [s['at'], s['card']]); await shot(pg, 'too-old')
            s = await later(pg, 24 * 20); check("stays_until_deleted", len(s['list']) == 1 and s['dots'] == 1, s['list']); await close(ctx, 'old', pg)

        async def buttons():   # seen again, gone, undo, more, go
            ctx, pg = await page(paddies=[mark(hours=3)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 700); s0 = await st(pg); w0 = s0['at'][0]; at = (w0['lat'] + .01, w0['lon'])
            await pg.evaluate("a => { window.__once = () => window.__pos(...a); }", list(at)); s = await press(pg, '#pdSee', 700); w = s['at'][0]
            check("seen_again_starts_over", len(s['list'][0].get('s', [])) == 1 and w['r'] < .5 and abs(w['lat'] - at[0]) < .002 and 'Seen again today' in s['card'] and s['list'][0]['lat'] == SEA[0], [s['list'], s['card']])
            s = await js(pg, "document.querySelector('#toast .undo').click()", 400); check("seen_again_can_be_undone", not s['list'][0].get('s') and s['at'][0]['r'] > .8, s['list'])
            await pg.evaluate("() => { window.__once = () => window.__pos(33.6, -118.1); }"); s = await press(pg, '#pdSee', 700)
            check("seen_from_far_away_asks_where", s['placing'] and not s['list'][0].get('s'), s); s = await press(pg, '#plUse', 500); check("placed_by_hand", len(s['list'][0].get('s', [])) == 1 and s['open'], s['list'])
            s = await press(pg, '#pdMore', 300); check("more_shows_what_was_kept", 'First marked' in s['card'] and "117° 45.000" in s['card'], s['card'])
            s = await press(pg, '#pdGone', 400); check("gone_deletes", s['list'] == [] and not s['open'] and s['dots'] == 0 and s['areas'] == 0, s)
            s = await js(pg, "document.querySelector('#toast .undo').click()", 400); check("gone_can_be_undone", len(s['list']) == 1 and s['dots'] == 1, s['list'])
            await js(pg, "sfcT.pad.open('kaaaaaaaa')", 400); w = (await st(pg))['at'][0]; await pg.evaluate("a => { window.__once = () => window.__pos(...a); window.__slow = 900; }", [w['lat'], w['lon']]); n = len(s['list'][0].get('s', []))
            await js(pg, "(document.querySelector('#pdSee').click(), document.querySelector('#pdSee').click())", 100); await pg.wait_for_timeout(1500); s = await st(pg); check("a_double_tap_counts_once", len(s['list'][0].get('s', [])) == n + 1, s['list'])
            await js(pg, "document.querySelector('#pdSee').click()", 100); await press(pg, '#pdX', 100); await pg.wait_for_timeout(1500); s = await st(pg); check("closed_while_it_looked_changes_nothing", len(s['list'][0].get('s', [])) == n + 1 and not s['open'], s['list'])
            await js(pg, "sfcT.pad.open('kaaaaaaaa')", 400); s = await press(pg, '#pdGo', 500); nav = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))"); w = s['at'][0]
            check("go_to_the_middle", nav and abs(nav['lat'] - w['lat']) < .003 and 'paddy' in nav['name'].lower(), nav); await close(ctx, 'buttons', pg)

        async def tapped():   # from any tapped place, by a finger on the dot, hidden with the rest, listed in Mine
            ctx, pg = await page(); await js(pg, f"sfcT.map.setView([{SEA[0]}, {SEA[1]}], 11, {{ animate: false }}), sfcT.map.fire('click', {{ latlng: L.latLng({SEA[0]}, {SEA[1]}) }})", 700); await press(pg, '#rdMore'); s = await press(pg, '#padIt', 500)
            check("marked_from_a_tap", len(s['list']) == 1 and s['list'][0]['by'] == 'map' and s['open'], s['list']); s = await press(pg, '#pdX'); check("card_closes", not s['open'] and s['dots'] == 1 and s['areas'] >= 1, s)
            c = await pg.evaluate("(() => { const b = document.querySelector('.pdm').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, b.width]; })()"); await pg.touchscreen.tap(c[0] + 14, c[1] + 10); s = await st(pg, 500); check("dot_opens_it_with_a_thumb", s['open'] and c[2] >= 44, [c, s['rd'][:80]])
            s = await js(pg, "sfcT.map.fire('click', { latlng: L.latLng(33.0, -117.9) })", 500); check("another_place_replaces_it", not s['open'] and 'Marked' not in s['labs'], s['labs'])
            s = await js(pg, "sfcT.pad.open(sfcT.pad.list()[0].id)", 400); check("opened_again", s['open']); await js(pg, "document.querySelector('#hideBtn').click()", 400); s = await st(pg); check("hide_my_stuff_hides_it", s['dots'] == 0 and s['areas'] == 0 and not s['open'] and '32°' not in s['rd'], s)
            s = await js(pg, "document.querySelector('#hideBtn').click()", 400); check("and_shows_it_again", s['dots'] == 1, s['dots']); check("listed_with_my_spots", await pg.evaluate("!document.querySelector('#paddyBox').hidden && /Marked today/.test(document.querySelector('#paddyList').textContent)"))
            await js(pg, "document.querySelector('#lMarks').click()", 400); s = await js(pg, "document.querySelector('[data-pd]').click()", 600); check("show_brings_its_drawing_back", s['open'] and s['dots'] == 1 and s['areas'] >= 1, s)
            n = len(s['list']); await js(pg, "sfcT.map.fire('click', { latlng: L.latLng(33.2, -117.2) })", 900); await press(pg, '#rdMore'); s = await press(pg, '#padIt', 400); check("not_on_land", len(s['list']) == n and 'land' in s['toast'], [s['toast'], s['list']]); await close(ctx, 'tapped', pg)

        async def old_gps():   # an old or lost position is never taken as where the paddy is
            ctx, pg = await page(); await boat(pg); await pg.clock.fast_forward(300000); s = await js(pg, "document.querySelector('.boat').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))", 600)
            s = await press(pg, '#mePad', 500); check("old_gps_asks_where", s['list'] == [] and s['placing'], s); await press(pg, '#plUse', 500); s = await st(pg); check("then_marks_the_place_chosen", len(s['list']) == 1 and s['list'][0]['by'] == 'map', s['list']); await close(ctx, 'oldgps', pg)

        async def notes():   # Mexican waters, protected areas and land
            ctx, pg = await page(paddies=[mark(NEARMX, 4)], past=measured()); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 900); s = await st(pg); check("mexico_note", 'Mexican waters' in s['card'] and 'CONAPESCA' in s['card'], s['card']); await shot(pg, 'mexico'); await close(ctx, 'mexico', pg)
            ctx, pg = await page(paddies=[mark((32.86, -117.30), 4)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 1500); s = await st(pg); r = await pg.evaluate("sfcT.pad.shape('kaaaaaaaa')")
            check("reserve_note", 'San Diego-Scripps Coastal SMCA' in s['card'] and 'CDFW' in s['card'], s['card']); check("land_cut_out", r['wet'] and r['dry'] == 0 and r['cut'], r); await shot(pg, 'land'); await close(ctx, 'reserve', pg)
            ctx, pg = await page(paddies=[mark(hours=2)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 900); s = await st(pg); check("no_note_in_open_water", 'Mexic' not in s['card'] and 'Inside' not in s['card'] and 'touches' not in s['card'], s['card']); await close(ctx, 'open', pg)

        async def stored():   # two copies of the app, a damaged list, a full phone, the backup
            ctx, pg = await page(paddies=[mark(hours=1)]); _, p2 = await page(ctx=ctx); await js(pg, "sfcT.pad.add(32.9, -117.7, 'map')"); s = await js(p2, "sfcT.pad.add(32.8, -117.8, 'map')", 600); check("two_copies_keep_both", len(s['list']) == 3 and len((await st(pg, 600))['at']) == 3, s['list'])
            await js(p2, "sfcT.pad.open('kaaaaaaaa')", 300); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 300); await press(pg, '#pdGone', 500); s = await st(p2, 700); check("deleted_elsewhere_closes_its_card", not s['open'], s['card']); s = await js(p2, "sfcT.pad.add(32.7, -117.9, 'map')", 600); check("a_deleted_one_stays_deleted", sorted(x['id'] == 'kaaaaaaaa' for x in s['list']) == [False] * 3, s['list'])
            async with pg.expect_download() as dl: await pg.evaluate("void sfcT.pad.backup()")
            path = f'{OUT}/backup.json'; await (await dl.value).save_as(path); d = json.load(open(path)); check("in_the_backup", len(d.get('paddies', [])) == 3, list(d)); await close(ctx, 'copies', pg)
            d['paddies'] += [{'id': 'kbad', 't': 'x', 'lat': 1, 'lon': 2}, None, {'id': 'kccccccccc', 't': ms(FIX), 'lat': 99, 'lon': 2}, {'id': '<img src=x onerror=boom>', 't': ms(FIX) - 1000, 'lat': 32.5, 'lon': -118, 'by': '<b>', 'f': '<b>', 's': [{'t': 1}, {'t': ms(FIX), 'lat': 32.51, 'lon': -118.01}, 'x']}]; json.dump(d, open(path, 'w'))
            ctx, pg = await page(paddies=[d['paddies'][0]]); text = open(path).read(); await pg.evaluate("async t => { await sfcT.pad.restore(new File([t], 'b.json')); }", text); s = await st(pg, 600); x = [q for q in s['list'] if q['lat'] == 32.5]
            check("restored_without_doubles", len(s['list']) == 4 and len({q['id'] for q in s['list']}) == 4 and '3 kelp paddies' in s['toast'], [s['list'], s['toast']]); check("only_clean_values_restored", x and '<' not in json.dumps(x) and len(x[0]['s']) == 1, x); await close(ctx, 'backup', pg)
            ctx, pg = await page(store="localStorage.setItem('sfc.paddies', '[{\"id\":\"kq1q1q1q1\"},5,{\"id\":\"kw\",\"t\":\"now\",\"lat\":null}]');"); s = await js(pg, "sfcT.pad.add(32.9, -117.7, 'map')", 400); check("damaged_marks_break_nothing", s['dots'] == 1, s)
            good = json.dumps({'app': 'socal-fish-charts', 'v': 1, 'paddies': [mark(id='q1q1q1q1')]}); await pg.evaluate("async t => { await sfcT.pad.restore(new File([t], 'b.json')); }", good); s = await js(pg, "sfcT.pad.open(sfcT.pad.list().find(p => p.lat === 32.95).id)", 500); check("a_damaged_twin_doesnt_shadow_it", s['open'] and 'Marked today' in s['card'], s['card']); await close(ctx, 'damaged', pg)
            ctx, pg = await page(); await pg.evaluate("void (Storage.prototype.setItem = () => { throw new Error('full'); })"); s = await js(pg, "sfcT.pad.add(32.9, -117.7, 'map')", 500); check("a_full_phone_is_told", 'Not saved' in s['toast'], s['toast']); await close(ctx, 'full', pg)

        async def screens():   # phone sizes and looks
            for name, vp in {"320": (320, 568), "375": (375, 667), "390": (390, 844), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}.items():
                ctx, pg = await page(vp=vp, paddies=[mark(NEARMX, 23, id='aaaaaaaa')], past=measured()); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 1200); s = await st(pg); m = await pg.evaluate("(() => { const b = document.querySelector('.pdm').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()"); x = s['box']
                check(f"fits_{name}", not s['cut'] and not s['over'] and x[0] >= -1 and x[2] <= s['W'] + 1 and x[3] <= s['H'] + 1 and all(q[2] >= 44 and q[3] >= 44 for q in s['btn']), [s['cut'], x, s['btn']]); check(f"middle_in_sight_{name}", 0 < m[0] < s['W'] and 0 < m[1] < s['H'] and not (x[0] < m[0] < x[2] and x[1] < m[1] < x[3]), [m, x]); await shot(pg, f'size-{name}')
                await js(pg, "document.querySelector('#pdX').click()"); await boat(pg); r = await pg.evaluate("(() => { const r = document.querySelector('#readout').getBoundingClientRect(), b = [...document.querySelectorAll('#readout .row button')].map(e => { const q = e.getBoundingClientRect(), a = document.createRange(); a.selectNodeContents(e); const t = a.getBoundingClientRect(); return [e.id, q.width, q.height, q.left >= r.left - 1 && q.right <= r.right + 1 && q.bottom <= innerHeight + 1, t.left >= q.left && t.right <= q.right]; }); return b; })()")
                check(f"boat_card_fits_{name}", len(r) == 3 and all(q[1] >= 44 and q[2] >= 44 and q[3] and q[4] for q in r), r); await shot(pg, f'boat-{name}'); await close(ctx, f'size_{name}', pg)
            ctx, pg = await page(vp=(375, 553), paddies=[mark(NEARMX, 60)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 900); s = await st(pg); check("small_phone_still_says_why_no_area", 'stopped guessing' in s['card'] and 'Mexican' in s['card'], s['card']); await close(ctx, 'why', pg)
            ctx, pg = await page(vp=(320, 568), paddies=[mark(NEARMX, 3)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 900); s = await st(pg); check("small_phone_still_says_not_a_sighting", 'Not a sighting' in s['card'] and 'Likely moved' in s['card'], s['card']); await close(ctx, 'sighting', pg)
            for name, look in LOOKS.items():
                ctx, pg = await page(state=look, paddies=[mark(NEARMX, 6)]); await js(pg, "sfcT.pad.open('kaaaaaaaa')", 900); await press(pg, '#pdMore'); ink = await pg.evaluate(INK); check(f"words_readable_{name}", ink and min(q[1] for q in ink) >= 4.5, sorted(ink, key=lambda q: q[1])[:4]); await shot(pg, f'look-{name}'); await close(ctx, f'look_{name}', pg)

        for f in (basics, measured_wins, weak_signal, clock, nothing_known, buttons, tapped, old_gps, notes, stored, screens):
            if only and f.__name__ not in only.split(','): continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else ''))
    sys.exit(1 if fails else 0)
asyncio.run(main())
