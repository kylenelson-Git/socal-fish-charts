"""Where each fish lives (v0.18.4). A tester: "each species needs location parameters". The Plan now keeps offshore fish off the beach,
inshore fish close to land and bay fish in bays, by distance from the mainland and the islands. This checks the distance itself against
a second calculation and known places, the table of limits, the rule, and that real plans from three harbors obey it.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_part6.py http://127.0.0.1:8796/"""
import asyncio, json, math, os, sys, datetime
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
APP = json.load(open(os.path.join(ROOT, 'web', 'data', 'app.json'))); SPOTS = json.load(open(os.path.join(ROOT, 'web', 'data', 'spots.json')))
fails = []
def check(name, ok, got=''):
    if not ok: fails.append(f'{name}: {got}')
def seg_nm(lat, lon, a, b):   # nm from a point to a stretch of coast, written separately from the app's
    k = math.cos(math.radians(lat)); px, py = lon * k, lat; ax, ay, bx, by = a[0] * k, a[1], b[0] * k, b[1]; dx, dy = bx - ax, by - ay; q = dx * dx + dy * dy
    t = 0 if q == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / q)); return math.hypot(px - ax - t * dx, py - ay - t * dy) * 60
def ring_nm(lat, lon, ring): return min(seg_nm(lat, lon, ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring)))
def land(lat, lon):
    m = ring_nm(lat, lon, APP['land']); return m, min([m] + [ring_nm(lat, lon, r) for r in APP['rings']])
# the limits, as agreed (change the app and this table together): nm from the mainland at least, nm from any land at most, bottom words required
WHERE = {'Calico bass': (None, 6, False), 'Sand bass': (None, 8, False), 'White seabass': (None, 6, False), 'Halibut': (None, 5, False), 'Barracuda': (None, 12, False),
         'Spotted bay bass': (None, None, True), 'Bonefish': (None, None, True), 'Striped bass': (None, None, True),
         'Bluefin tuna': (8, None, False), 'Yellowfin tuna': (4 * 1609.344 / 1852, None, False), 'Skipjack': (4 * 1609.344 / 1852, None, False),   # Kyle, Dec 14, 7:40 AM: skipjack follows yellowfin's rule (it was 8 nm)
         'Albacore': (20, None, False), 'Dorado': (5, None, False), 'Opah': (10, None, False),
         'Wahoo': (5, None, False)}   # v0.33.1: wahoo, an open-water fish kept 5 nm off the mainland like dorado (a distance in nm, not a bag limit)
UTC = datetime.timezone.utc
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={'width': 390, 'height': 844}, timezone_id='America/Los_Angeles'); pg = await ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.clock.set_fixed_time(datetime.datetime(2026, 7, 15, 16, 0, tzinfo=UTC))   # mid-July: everything here is in season
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
        await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
        # 1. the distance from land: the app's against the second calculation at every public spot, and against places whose distance is known
        pts = [[s['lat'], s['lon']] for s in SPOTS['spots']] + [[32.70, -117.45], [33.34, -118.32], [32.85, -117.28]]
        got = await pg.evaluate("pts => pts.map(([la, lo]) => sfcT.plan.landDist(la, lo))", pts)
        bad = [(pt, g, land(*pt)) for pt, g in zip(pts, got) if not g or abs(g['main'] - land(*pt)[0]) > .05 or abs(g['any'] - land(*pt)[1]) > .05]
        check(f'distance from land at {len(pts)} places', not bad, bad[:2])
        m9, _ = land(32.70, -117.45); check('10 nm west of Point Loma is 9 to 12 nm off the mainland', 9 < m9 < 12, m9)
        ma, aa = land(33.34, -118.32); check('Avalon is 17 to 24 nm off the mainland and under 1.5 nm from land', 17 < ma < 24 and aa < 1.5, (ma, aa))
        ml, _ = land(32.85, -117.28); check('off La Jolla Shores is under 2 nm off the mainland', ml < 2, ml)
        # 2. the table
        tbl = await pg.evaluate("sfcT.plan.fishWhere()")
        got_tbl = {n: (v['off'], v['near'], v['need']) for n, v in tbl.items() if v['off'] or v['near'] or v['need']}; check('the table of limits', got_tbl == WHERE, {k: v for k, v in got_tbl.items() if WHERE.get(k) != v} or sorted(set(WHERE) - set(got_tbl)))
        # 3. the rule
        fit = lambda *a: pg.evaluate("a => sfcT.plan.fits(...a)", list(a))
        check('bluefin: not 1.5 nm off La Jolla, however deep the canyon', await fit('Bluefin tuna', 32.85, -117.28) is False)
        check('bluefin: yes 10 nm off Point Loma', await fit('Bluefin tuna', 32.70, -117.45) is True)
        check('calico bass: not 10 nm off Point Loma', await fit('Calico bass', 32.70, -117.45) is False)
        check('calico bass: yes at Avalon, an island counts as land', await fit('Calico bass', 33.34, -118.32) is True)
        check('calico bass 10 nm out is kept if you have caught them there', await fit('Calico bass', 32.70, -117.45, '', True) is True)
        check('spotted bay bass: only where the spot says bay', await fit('Spotted bay bass', 32.71, -117.23, 'Kelp edge') is False and await fit('Spotted bay bass', 32.71, -117.23, 'Mission Bay flats') is True)
        check('yellowtail has no distance limit', await fit('Yellowtail', 32.70, -117.45) is True and await fit('Yellowtail', 32.85, -117.28) is True)
        # 4. real plans from three harbors obey it
        ports = await pg.eval_on_selector_all("#port option", "o => o.map(x => [x.value, x.textContent])"); n_spots = 0
        want = [pt for pt in ports if any(w in pt[1] for w in ('Mission Bay', 'Dana', 'Long Beach', 'San Pedro', 'Oceanside'))][:3] or ports[:3]
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(400)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
        for val, name in want:
            await pg.evaluate("v => { const s = document.querySelector('#port'); s.value = v; s.dispatchEvent(new Event('change', { bubbles: true })); }", val); await pg.wait_for_timeout(700)   # (the picker lives in Settings)
            for fish, rng in (('Bluefin tuna', '60'), ('Dorado', '40'), ('Calico bass', '25'), ('Halibut', '25'), ('Sand bass', '25'), ('Barracuda', '25'), ('Spotted bay bass', '15')):
                opts = await pg.eval_on_selector_all("#planRange option", "o => o.map(x => x.value)"); r = rng if rng in opts else opts[-1]
                await plan_form(pg); await pg.select_option("#planFish", fish); await pg.select_option("#planRange", r); await pg.click("#planGo")
                try: await pg.wait_for_function("f => { const P = sfcT.plan.last(); return P && P.pick === f; }", arg=fish, timeout=40000)
                except Exception: check(f'{name}: a plan for {fish}', False, 'no plan'); continue
                await pg.wait_for_timeout(200); P = await pg.evaluate("sfcT.plan.last()"); off, near, need = WHERE[fish]
                for s in P['spots']:
                    n_spots += 1; m, a = land(s['lat'], s['lon'])
                    if off and m < off - .05: check(f'{name}, {fish}: {s["n"]} is {m:.1f} nm off the mainland, under {off}', False)
                    if near and a > near + .05: check(f'{name}, {fish}: {s["n"]} is {a:.1f} nm from land, over {near}', False)
        check('the plans named enough places to judge', n_spots >= 20, n_spots)
        check('no page errors', not errs, errs[:2])
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
