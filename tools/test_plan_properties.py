"""Trip plan, a property over every place: every line of a plan that names a place in Mexican waters or inside a marine reserve says so.
tools/test_plan_followups.py (notes_ok) checks this on the places the pinned day's own plans happen to name. This file checks it for every place the plan
can name that is in Mexican waters (sfcT.plan.mex) or inside a reserve (sfcT.num.mpaAt): the spots in data/spots.json, the named grounds with a point (a kelp bed
is placed on kelp outside every reserve by app.js, so it is not forced here) and the known
grounds in data/grounds.json, and the charted structure the plan offers (sfcT.plan.charted()).
For each such place X, the plan is forced to name it: data/grounds.json is served with two known grounds for Yellowtail from the nearest harbor that reaches
it (a calm "decoy" ground 3 nm off the harbor first, X second; a known ground in a limited-take reserve names it, as Salt Creek does). Two plans:
  1. rough at X, calm elsewhere: the decoy leads and the plan carries "Wind and seas are higher out at X", which must carry X's note;
  2. rough at the decoy: X leads (the decoy is moved down), so the first-spot lines name X.
In both, every line naming X (and any other flagged place the plan names) carries "Mexican waters" or the reserve's name, as notes_ok does.
A place inside a no-take reserve is never offered at all (app.js planSpots): for it, the check is that no line names it.
    python3 tools/run_gate.py --only test_plan_properties.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_properties.py)"""
import asyncio, datetime, json, math, os, sys, time
from plan_steps import plan_form, READY
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # where the gate starts the clock: 12:15 PM in San Diego on the pinned day
ICON_AS_TEXT = """(() => { const M = { alert: '⚠️', flag: '🇲🇽' };
  for (const i of document.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })()"""
RANGES = [5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80]
CALM, ROUGH = {'lo': 4, 'hi': 8, 'seas': 2, 'per': 12}, {'lo': 18, 'hi': 26, 'seas': 9, 'per': 10}
DECOY = 'Test decoy ground'
FISH = 'Yellowtail'
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:1200] if info is not None else ''}", flush=True)
def nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians((a[0] + b[0]) / 2)))
def forecast(at_ms, t0, kn=6, wave=0.6):
    ser = lambda v: [[t0 + h * 3600000, 3600000, v] for h in range(90)]
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(kn * 1.852), 'gust': ser((kn + 2) * 1.852), 'dir': ser(270), 'wave': ser(wave), 'per': ser(12), 'swell': ser(0.5), 'swellDir': ser(280)}

async def main():
    t_start = time.monotonic()
    async with async_playwright() as p:
        b = await p.chromium.launch(); errs = []
        async def page(known=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page()
            pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/kelp.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps({'v': 1, 'z': 14, 'tiles': []})))
            if known is not None:
                async def grounds(route):
                    resp = await route.fetch(); j = json.loads(await resp.text()); j['known'] = known
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
                await pg.route("**/data/grounds.json*", grounds)
            await pg.add_init_script("localStorage.setItem('sfc.test', '1');")
            await pg.goto(BASE + "index.html#map")
            for _ in range(600):   # a plain poll: frame-based waits can stall under a pinned clock
                if await pg.evaluate("document.body.dataset.ready === '1'"): break
                await asyncio.sleep(0.1)
            else: raise RuntimeError('the app never got ready (body[data-ready=1]) in 60 s')
            await asyncio.sleep(1)
            pg.ports = dict((t, v) for v, t in await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"))
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await asyncio.sleep(0.3)
            return pg
        async def plan(pg, port, rng, wx):
            await pg.evaluate("o => sfcT.plan.fix(o)", {'t': 66, 'chl': 0.5, 'cur': {'u': .1, 'v': .1}, 'wx': wx})
            await pg.evaluate("v => { const s = document.querySelector('#port'); if (s.value !== v || !sfcT.home.portSet()) { s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); } }", pg.ports[port]); await asyncio.sleep(0.5)
            now = await pg.evaluate("Date.now()"); key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000))])
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", FISH); await pg.select_option("#planRange", str(rng)); await pg.click("#planGo")
            for _ in range(450):   # a plain poll (the clock is pinned)
                if await pg.evaluate(READY, n0): break
                await asyncio.sleep(0.1)
            else: return None, ''
            await asyncio.sleep(0.3); await pg.evaluate(ICON_AS_TEXT)
            return await pg.evaluate("sfcT.plan.last()"), await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
        async def flag(pg, la, lo):
            mx = await pg.evaluate("p => sfcT.plan.mex(p[0], p[1])", [la, lo]); mp = await pg.evaluate("p => sfcT.num.mpaAt(p[0], p[1])", [la, lo])
            return mx, mp, (['Mexican waters'] if mx else []) + ([mp['name']] if mp else [])

        # ---- every place the plan can name, and which of them are in Mexican waters or inside a reserve
        base = await page()
        spots = await base.evaluate("fetch('data/spots.json').then(r => r.json())"); gr = await base.evaluate("fetch('data/grounds.json').then(r => r.json())")
        charted = await base.evaluate("sfcT.plan.charted()")
        cands = [('spot', s['n'], s['lat'], s['lon']) for s in spots['spots'] if isinstance(s.get('lat'), (int, float))]
        for g in gr.get('grounds', []):
            if isinstance(g.get('lat'), (int, float)): cands.append(('ground', g['n'], g['lat'], g['lon']))
        cands += [('known', g['n'], g['lat'], g['lon']) for g in gr.get('known', [])] + [('charted', c['n'], c['lat'], c['lon']) for c in charted]
        flagged = []
        for k, n, la, lo in cands:
            mx, mp, need = await flag(base, la, lo)
            if need: flagged.append(dict(kind=k, n=n, lat=la, lon=lo, mx=mx, mp=mp, need=need))
        ports = {pp['n']: (pp['lat'], pp['lon']) for pp in spots['ports'] if pp['n'] in base.ports}
        await base.context.close()
        print(f"{len(cands)} places the plan can name; {len(flagged)} in Mexican waters or a reserve:", flush=True)
        for f in flagged: print(f"  {f['kind']}: {f['n']} ({f['lat']}, {f['lon']}): {', '.join(f['need'])}" + (' (no-take)' if f['mp'] and f['mp'].get('noTake') else ''), flush=True)
        check("the_places_in_mexican_waters_and_reserves_are_found", len([f for f in flagged if f['kind'] == 'spot']) >= 7, [f['n'] for f in flagged])
        names_flagged = {}
        for f in flagged: names_flagged.setdefault(f['n'], []).append(f)
        unique_flagged = {n: fs[0] for n, fs in names_flagged.items() if len(fs) == 1 and not n.lower().startswith('charted ')}   # a generic name ("Charted wreck") is checked by its place, not its name

        def lines_ok(Q, txt, X):
            """Every line naming a flagged place carries its note: the plan's own places (spots, backups) by position, and any uniquely named flagged place by name."""
            L_ = txt.split('\n'); bad = []
            places = [dict(n=s['n'], lat=s['lat'], lon=s['lon']) for s in (Q or {}).get('spots', [])] + [dict(n=x['n'], lat=x['lat'], lon=x['lon']) for x in (Q or {}).get('backups', []) if x.get('n')]
            need_by_name = {}
            for s in places:
                need = s.get('need')
                if need is None:
                    f = next((f for f in flagged if f['n'] == s['n'] and abs(f['lat'] - s['lat']) < 1e-3 and abs(f['lon'] - s['lon']) < 1e-3), None)
                    need = f['need'] if f else (X['need'] if s['n'] == X['n'] else [])
                need_by_name.setdefault(s['n'], []).append(need)
            for n, f in unique_flagged.items(): need_by_name.setdefault(n, []).append(f['need'])
            for n, needs in need_by_name.items():
                if any(not nd for nd in needs) or not any(needs): continue   # an unflagged place of the same name in this plan: its lines can't be told apart
                need = needs[0]
                for i, l in enumerate(L_):
                    if n not in l: continue
                    whole = l + ' ' + L_[i + 1] if l.startswith(n) and i + 1 < len(L_) else l   # a Where entry: its name, then its reasons on the next line
                    if not all(w in whole for w in need): bad.append((n, need, l[:200]))
            return bad

        # ---- force a plan naming each flagged place, with rough water there and then at the decoy
        skipped, walked = [], []
        for X in flagged:
            reach = sorted((nm(c, (X['lat'], X['lon'])), pn) for pn, c in ports.items())
            port = next((pn for d, pn in reach if d <= RANGES[-1] - 1), None)
            if not port:
                skipped.append(f"{X['n']}: {reach[0][0]:.0f} nm from the nearest harbor ({reach[0][1]}), past the plan's longest run ({RANGES[-1]} nm)"); continue
            h = ports[port]; dl = (h[0], h[1] - 3 / (60 * math.cos(math.radians(h[0]))))
            rng = next(r for r in RANGES if r >= max(nm(h, (X['lat'], X['lon'])), 3) + 1)
            notake = bool(X['mp'] and X['mp'].get('noTake'))
            kg = lambda n, la, lo, mpa=None: dict(n=n, lat=la, lon=lo, r=1.0, conf='confirmed', **({'for': {port: [FISH]}}), **({'mpa': mpa} if mpa else {}))
            pg = await page(known=[kg(DECOY, *dl), kg(X['n'], X['lat'], X['lon'], X['mp']['name'] if X['mp'] else None)])
            tag = f"{X['kind']} {X['n']} from {port} at {rng} nm"
            Q1, t1 = await plan(pg, port, rng, {X['n']: ROUGH, '*': CALM})
            Q2, t2 = await plan(pg, port, rng, {DECOY: ROUGH, '*': CALM})
            await pg.context.close()
            if Q1 is None or Q2 is None:
                check(f"{tag}: the plans are made", False, 'no plan within 45 s'); continue
            names1, names2 = [s['n'] for s in Q1['spots']], [s['n'] for s in Q2['spots']]
            walked.append(tag)
            if notake:
                check(f"{tag}: inside a no-take reserve, never named", X['n'] not in t1 and X['n'] not in t2, [names1, names2]); continue
            check(f"{tag}: rough there, the plan names it after the decoy", names1[:1] == [DECOY] and X['n'] in names1, names1)
            worse = [l for l in t1.split('\n') if 'Wind and seas are higher out at' in l]
            check(f"{tag}: the 'Wind and seas are higher out at' line names it and carries {X['need']}",
                  len(worse) == 1 and X['n'] in worse[0] and all(w in worse[0] for w in X['need']), worse or t1[:600])
            check(f"{tag}: rough at the decoy, it leads", names2[:1] == [X['n']], names2)
            if X['mx']: check(f"{tag}: leading, the plan says the first spot is in Mexican waters", 'Your first spot is in Mexican waters' in t2, t2[:600])
            b1, b2 = lines_ok(Q1, t1, X), lines_ok(Q2, t2, X)
            check(f"{tag}: every line naming it, or another such place, carries its note", not b1 and not b2, b1 + b2)
        for s in skipped: print(f"NOTE out of reach, not walked: {s}", flush=True)
        check("every_flagged_place_in_reach_was_walked", len(walked) + len(skipped) == len(flagged) and len(walked) >= 8, {'walked': walked, 'skipped': skipped})
        check("no_page_errors", not errs, errs[:5])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed in {time.monotonic() - t_start:.0f} s", flush=True)
    if fails: print("FAILED: " + "; ".join(fails), flush=True); sys.exit(1)
asyncio.run(main())
