"""The wider temperature scale (v0.18.4). The old one-byte scale stops at 55 and 80.4 °F; the wider one runs 50 to 88.1 °F in 0.15° steps.
Checks: the pipeline's packer, the app reading the wide map when the file has it (and the old one when it doesn't), and the publish gate
refusing a wide map that isn't the same map as the old one.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_temp_wide.py http://127.0.0.1:8796/"""
import asyncio, base64, copy, json, os, re, sys
import numpy as np
from playwright.async_api import async_playwright
from saved_days import saved_days
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].startswith('http') else "http://127.0.0.1:8796/"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import check
fails = []
def ok(name, cond, got=''):
    if not cond: fails.append(f'{name}: {got}')
# 1. the packers, lifted out of pipeline/big_export.py (the script itself needs the day's model files to run)
src = open(os.path.join(ROOT, 'pipeline', 'big_export.py')).read(); ns = {'np': np, 'base64': base64}
exec(re.search(r"^_b64 = .*$", src, re.M).group(0), ns); exec(re.search(r"^def T\(A\):.*\n.*\n", src, re.M).group(0), ns); exec(re.search(r"^def T15\(A\):(?:.*\n)+?(?=def )", src, re.M).group(0), ns)
vals = np.array([49.0, 50.0, 52.3, 55.0, 64.44, 71.26, 80.4, 81.3, 88.1, 95.0, np.nan])
kind, b = ns['T15'](vals).split(':', 1); v = np.frombuffer(base64.b64decode(b), 'u1'); back = np.where(v == 255, np.nan, 50 + 0.15 * v)
ok('wide scale is labelled t15', kind == 't15', kind)
ok('blank stays blank', np.isnan(back[-1]) and v[-1] == 255, v[-1])
ok('50 to 88.1 °F comes back within 0.075°', np.all(np.abs(back[1:9] - vals[1:9]) <= 0.0751), list(np.round(back[1:9] - vals[1:9], 3)))
ok('outside the scale pins to its ends, never to blank', back[0] == 50.0 and abs(back[9] - 88.1) < 1e-9, (back[0], back[9]))
old = np.frombuffer(base64.b64decode(ns['T'](vals).split(':', 1)[1]), 'u1'); ok('the old scale really does stop at 55 and 80.4', 55 + 0.1 * old[2] == 55.0 and abs(55 + 0.1 * old[7] - 80.4) < 1e-9, list(old))
# big_export.py refuses to write its file unless every key it sets is in its "order" list (this stopped the Dec 9 build when fused15 wasn't)
order = set(re.findall(r'"(\w+)"', re.search(r"^order = \[(?:.*\n)*?.*\]$", src, re.M).group(0))) | set(re.findall(r'^    order\.append\("(\w+)"\)\n    out\["\1"\] = ', src, re.M))   # ("seen" goes into both together, or into neither)
made = set(re.findall(r'out\["(\w+)"\]\s*=', src))
ok('every key the export sets is in its order list', made <= order and 'fused15' in made, sorted(made - order))
# 2. the publish gate
d = json.load(open(os.path.join(ROOT, 'web', 'data', 'app.json'))); d.pop('temp15', None); t8 = np.frombuffer(base64.b64decode(d['temp'][3:]), 'u1')
def wide(a8, move=0):   # the same map on the wide scale, optionally moved by some steps
    f = 55 + 0.1 * a8.astype(float); w = np.clip(np.rint((f - 50) / 0.15) + move, 0, 254); w[a8 == 255] = 255; return 't15:' + base64.b64encode(w.astype('u1').tobytes()).decode()
probs = lambda x: [p for p in check.check_app(x, live=True) if 'temp15' in p or 'published map' in p]
x = copy.deepcopy(d); x['temp15'] = wide(t8); ok('gate passes a wide map that matches', not probs(x), probs(x))
x = copy.deepcopy(d); x['temp15'] = wide(t8, 20); ok('gate refuses a wide map moved 3 °F', any('disagree' in p for p in probs(x)) and any('published map' in p for p in probs(x)), probs(x))
w = np.frombuffer(base64.b64decode(wide(t8)[4:]), 'u1').copy(); w[np.flatnonzero(w != 255)[:50]] = 255
x = copy.deepcopy(d); x['temp15'] = 't15:' + base64.b64encode(w.tobytes()).decode(); ok('gate refuses a wide map with water missing', any('different places' in p for p in probs(x)), probs(x))
x = copy.deepcopy(d); x['temp15'] = wide(t8)[:-400]; ok('gate refuses a short wide map', any('cells' in p for p in probs(x)), probs(x))
# 3. the app reads the wide map when the file has it: one patch of water set to 52.0 °F, which the old scale cannot hold
g = d['grid']
w = np.frombuffer(base64.b64decode(wide(t8)[4:]), 'u1').copy().reshape(g['ny'], g['nx'])
jj, ii = next((j, i) for j in range(40, g['ny'] - 40) for i in range(40, g['nx'] - 40) if np.all(t8.reshape(g['ny'], g['nx'])[j:j + 3, i:i + 3] != 255))
w[jj:jj + 3, ii:ii + 3] = round((52.0 - 50) / 0.15); lat, lon = g['lat0'] + (jj + 1) * g['res'], g['lon0'] + (ii + 1) * g['res']
# 4. a past day's file is blank on land (make_app_data.py, 0.36.85): at the beach a tap and the color painted there are the water's, 60.0 °F, never cooled, warmed or missing
q8 = np.frombuffer(base64.b64decode(d['depth'].split(':', 1)[1]), 'u1').reshape(g['ny'], g['nx']); wet = q8 > 0
day = np.where(wet, round((60 - 45) / 0.16), 255).astype('u1'); past = saved_days([{'day': d['sdays'][-1], 'clear': 50, 'temp': 't16:' + base64.b64encode(day.tobytes()).decode()}], g)
bj, bi = next((j, i) for j in range(40, g['ny'] - 40) for i in range(40, g['nx'] - 40) if wet[j - 1:j + 2, i - 1:i + 1].all() and not wet[j - 1:j + 2, i + 1:i + 3].any())   # water with land to its east
cj, ci = next((j, i) for j in range(40, g['ny'] - 40) for i in range(40, g['nx'] - 40) if wet[j, i] and not wet[j, i + 1] and not wet[j + 1, i] and not wet[j + 1, i + 1])   # one water cell with land on three sides of the tap
corner = [g['lat0'] + (cj + 0.6) * g['res'], g['lon0'] + (ci + 0.6) * g['res']]
beach = [g['lat0'] + bj * g['res'], g['lon0'] + (bi + 0.45) * g['res']]; inland = [g['lat0'] + bj * g['res'], g['lon0'] + (bi + 2) * g['res']]
with15 = copy.deepcopy(d); with15['temp15'] = 't15:' + base64.b64encode(w.tobytes()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def read(appjson):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("**/data/app.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(appjson)))
            await pg.add_init_script("localStorage.setItem('sfc.test', '1')")
            await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
            v = await pg.evaluate("([la, lo]) => sfcT.num.tempF(la, lo)", [lat, lon]); await ctx.close(); return v
        a = await read(with15); ok('app shows 52.0 °F from the wide map', a is not None and abs(a - 52.0) < 0.08, a)
        o = await read(d); want = 55 + 0.1 * float(t8.reshape(g['ny'], g['nx'])[jj + 1, ii + 1]); ok('app still reads the old map when that is all the file has', o is not None and abs(o - want) < 0.011, (o, want))
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.route("**/data/app.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(d))); await pg.route("**/data/temp-loop/main/*", lambda r: r.fulfill(status=200, content_type='application/json', body=past['data/' + r.request.url.split('/data/')[1].split('?')[0]]))
        await pg.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ mode: 'temps', ov: 'temp' }))")
        await pg.goto(BASE + "index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(800)
        chip = f'#wbShelf .dayRow [data-day="{d["sdays"][-1]}"]'; await pg.evaluate("document.querySelector('#tempsDay').click()"); await pg.wait_for_selector(chip, state='attached', timeout=10000); await pg.evaluate("s => document.querySelector(s).click()", chip); await pg.wait_for_timeout(1200)
        v = await pg.evaluate("ps => ps.map(([la, lo]) => sfcT.num.tempF(la, lo))", [beach, inland, corner])
        ok('on a past day a tap in the water at the beach reads the water, 60 °F', v[0] is not None and abs(v[0] - 60) < 0.1, v); ok('and where only one of the four cells around the tap is water, the water or no number', v[2] is None or abs(v[2] - 60) < 0.1, v); c = await pg.evaluate("ps => ps.map(([la, lo]) => { const x = sfcT.maps.paint([la], [lo], 1)[0]; return x === x ? +x.toFixed(2) : null; })", [beach, corner]); ok('and the color painted there is the same number', c[0] is not None and all(x is None or abs(x - 60) < 0.1 for x in c), (v, c))
        ok('and land well inside has none', v[1] is None, v)
        await b.close()
    print('ALL PASS' if not fails else 'FAIL ' + ' | '.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
