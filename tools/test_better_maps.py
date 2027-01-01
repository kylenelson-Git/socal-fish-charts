"""Maps better than the rivals' (spec: "Better maps than the rivals", parts 1 to 3; approved by Kyle Dec 23, 2026).
1. Each temperature break is one line down its steepest part, thicker where it is sharper, with the warm and the cool side's temperature on the sharpest.
2. The bottom shows through the temperature colors, and the color has no stairs. 3. Close in, the color stops at the real shoreline.
Drawing only: taps, the crosshair and the Trip plan read the same numbers as before, and NOAA is asked for nothing new.
    python3 tools/run_gate.py --only test_better_maps.py"""
import asyncio, base64, datetime, io, json, math, os, re, sys, urllib.parse
import math as M   # (one of the checks below is called math)
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
from still_boxes import still_boxes
from target_species import enable_targets
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('MAPS_SHOTS', '/tmp/maps-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
LOOKS = {"day": {"screen": "auto"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
OFFSHORE, LOMA, HOLE = (32.6, -118.6), (32.68, -117.25), (32.6, -118.2); FAR = (32.6, -119.9)   # no ship sonar in sight, even zoomed out: there Sharp is drawn from real depths, not from this test's pictures
fails, why, passes = [], [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); why.append(f"{name} {json.dumps(info, default=str, ensure_ascii=False)[:300]}"); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
# NOAA's relief picture, made up: the colors its server gives flat bottom at a depth, and its land green
SEA = {"shallow": (112, 170, 182), "mid": (90, 145, 179), "deep": (72, 114, 156), "abyss": (68, 100, 137), "floor": (65, 83, 95), "floor2": (64, 82, 94)}; LAND = (54, 87, 67)
# The deep bottom is steep nearly everywhere, and NOAA draws it in shadow: each of red, green and blue raised to a power (measured on 483 of its pictures, Dec 25, 2026). These are the deep
# colors as dark as they usually are, which is what the key's own color stands for there; and the same three times as dark, a real slope in the shade
def shadow(c, dark): k = math.log(c[1] * (1 - dark) / 255) / math.log(c[1] / 255); return tuple(round(255 * (v / 255) ** k) for v in c)
USUAL = {"deep": .10, "abyss": .17, "floor": .12, "floor2": .09}; FLATS = dict(SEA); SEA.update({k: shadow(SEA[k], u) for k, u in USUAL.items()})
def picture(kind):
    im = Image.new('RGB', (512, 512), SEA.get(kind, SEA["mid"])); p = im.load()
    if kind == "slopes":   # stripes of slope: lit, flat, dark
        for x in range(512):
            c = (tuple(min(255, int(v * 1.3)) for v in SEA["mid"]), SEA["mid"], shadow(SEA["mid"], .4), SEA["mid"])[x // 128]
            for y in range(512): p[x, y] = c
    if kind == "shore":   # land on the left half of every tile
        for x in range(256):
            for y in range(512): p[x, y] = LAND
    if kind == "steep":   # the abyss: as it usually is, three times as dark, and flat
        for x in range(512):
            c = (SEA["abyss"], shadow(FLATS["abyss"], .5), SEA["abyss"], FLATS["abyss"])[x // 128]
            for y in range(512): p[x, y] = c
    if kind in ("white", "black", "blank"): im.paste({"white": (255,) * 3, "black": (0,) * 3, "blank": (204,) * 3}[kind], (0, 0, 512, 512))   # what a server can send in place of a picture
    if kind == "gray":   # the plain side-lit picture: flat is 180
        for x in range(512):
            for y in range(512): p[x, y] = ((180, 90)[x // 128 % 2],) * 3
    b = io.BytesIO(); im.save(b, 'JPEG', quality=80); return b.getvalue()
PICS = {k: picture(k) for k in ("shallow", "mid", "deep", "abyss", "floor", "floor2", "slopes", "shore", "gray", "steep", "white", "black", "blank")}
def gappy(a):   # the day's file with no reading on land, and none in a square of open water
    g = a["grid"]; k = 4; im = Image.new('1', (g["nx"] * k, g["ny"] * k)); dr = ImageDraw.Draw(im); at = lambda q: ((q[0] - g["lon0"]) / g["res"] * k, (q[1] - g["lat0"]) / g["res"] * k)
    for r in [a["land"], *a["rings"]]: dr.polygon([at(q) for q in r], fill=1)
    p = im.load(); a = dict(a)
    for key in ("temp", "temp15"):
        t, b = a[key].split(':', 1); b = bytearray(base64.b64decode(b))
        for y in range(g["ny"]):
            for x in range(g["nx"]):
                la, lo = g["lat0"] + y * g["res"], g["lon0"] + x * g["res"]
                if p[x * k, y * k] or (abs(la - HOLE[0]) < .05 and abs(lo - HOLE[1]) < .05): b[y * g["nx"] + x] = 255
        a[key] = t + ':' + base64.b64encode(bytes(b)).decode()
    return a
def hotland(a):   # the day's file with a number in every land cell that is far off the water's: 80 F
    a = dict(a); g = a["grid"]; rings = [a["land"], *a["rings"]]; hot = []
    for y in range(g["ny"]):   # even-odd: a bay is an outline inside the land's
        la = g["lat0"] + y * g["res"] + 1e-7; X = sorted(((q[0] - p[0]) * (la - p[1]) / (q[1] - p[1]) + p[0] - g["lon0"]) / g["res"] for r in rings for p, q in zip(r, r[-1:] + r[:-1]) if (p[1] > la) != (q[1] > la))
        for u, v in zip(X[::2], X[1::2]): hot += [y * g["nx"] + x for x in range(max(0, math.ceil(u)), min(g["nx"] - 1, math.floor(v)) + 1)]
    for key in ("temp", "temp15"):
        t, b = a[key].split(':', 1); b = bytearray(base64.b64decode(b))
        for k in hot: b[k] = {"t8": 250, "t15": 200}[t]
        a[key] = t + ':' + base64.b64encode(bytes(b)).decode()
    return a
NEAR = """(a, o, rings) => { const k = Math.cos(a * Math.PI / 180); let inn = false, best = 1e9; for (const r of rings) for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
  if ((r[i][1] > a) !== (r[j][1] > a) && o < (r[j][0] - r[i][0]) * (a - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0]) inn = !inn; if (!i) continue;
  const ax = (r[i - 1][0] - o) * k, ay = r[i - 1][1] - a, bx = (r[i][0] - o) * k, by = r[i][1] - a, d = (bx - ax) ** 2 + (by - ay) ** 2, t = d ? Math.max(0, Math.min(1, -(ax * (bx - ax) + ay * (by - ay)) / d)) : 0; best = Math.min(best, Math.hypot(ax + t * (bx - ax), ay + t * (by - ay)) * 60); } return [inn, best]; }"""

# A color as each kind of eye sees it (Machado and others, 2009), in Lab, where a distance of about 2 can just be told apart
EYES = {"plain": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "protan": ((.152286, 1.052583, -.204868), (.114503, .786281, .099216), (-.003882, -.048116, 1.051998)), "deutan": ((.367322, .860646, -.227968), (.280085, .672501, .047413), (-.01182, .04294, .968881)), "tritan": ((1.255528, -.076749, -.178779), (-.078411, .930809, .147602), (.004733, .691367, .3039))}
def eye(c, m):
    mul = lambda t, v: [sum(a * b for a, b in zip(r, v)) for r in t]; l = [min(1, max(0, v)) for v in mul(m, [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in (v / 255 for v in c)])]
    x, y, z = [v ** (1 / 3) if v > .008856 else 7.787 * v + 16 / 116 for v in (q / w for q, w in zip(mul(((.4124, .3576, .1805), (.2126, .7152, .0722), (.0193, .1192, .9505)), l), (.9505, 1, 1.089)))]; return (116 * y - 16, 500 * (x - y), 200 * (y - z))
async def until(pg, js, timeout=15000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:140])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, pic="mid", files=None, dsf=2, slow=0, init='', targets=False):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=dsf, is_mobile=vp[0] < 1000, has_touch=vp[0] < 1000, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            st = json.dumps(json.dumps({"mode": "temps", "ov": "temp", "breaks": True, "cur": "off", "cross": False, **(state or {})}))
            await ctx.add_init_script(f"{init};localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', {st});")
            pg = await ctx.new_page(); pg.errs = []; pg.asked = []; pg.pic = pic; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            async def net(r):
                u = r.request.url
                if u.startswith(BASE) or u.startswith('blob:') or u.startswith('data:'): return await r.continue_()
                pg.asked.append(u)
                if 'global_mosaic_hillshade' in u and pg.pic:
                    if slow: await asyncio.sleep(slow)
                    return await r.fulfill(status=200, content_type='image/jpeg', headers={'Access-Control-Allow-Origin': '*'}, body=PICS[pg.pic])
                if 'DEM' in u and '/exportImage' in u and pg.pic: return await r.fulfill(status=200, content_type='image/jpeg', headers={'Access-Control-Allow-Origin': '*'}, body=PICS['gray'])
                await r.abort()
            await pg.route('**/*', net)
            for name, f in (files or {}).items():
                async def serve(route, _req=None, f=f): await route.fulfill(status=200, content_type='application/json', body=json.dumps(f(json.loads(await (await route.fetch()).text()))))
                await pg.route(f"**/data/{name}.json", serve)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body='{"features": []}'))
            if targets: await enable_targets(pg)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "sfcT.maps && sfcT.layers.ready()")
            await pg.evaluate("document.querySelector('#mapTile')?.click()"); await pg.wait_for_timeout(200); return ctx, pg
        async def at(pg, ll, z):
            await pg.evaluate("([a, o, z]) => { sfcT.map.setView([a, o], z, { animate: false }); }", [*ll, z]); await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(120)
        async def close(ctx, pg, n): check(f"{n}_no_page_errors", not pg.errs, pg.errs); await ctx.close()

        async def lines():   # part 1: which water is a break doesn't change; how it is drawn does
            for past in (False, True):
                ctx, pg = await page(); n = "past_day_" if past else ""
                if past: await pg.evaluate("sfcT.layers.day(2)")
                await until(pg, "sfcT.maps.breaks().length")
                r = await pg.evaluate("""() => { const near = %s, D = sfcT.D, L = sfcT.maps.breaks(); let out = 0, pts = 0, bare = []; for (const l of L) for (const q of l.p) { pts++; const [inn, d] = near(q[0], q[1], D.brk); if (!inn && d > .3) out++; }
                    for (const r of D.brk) { let nm = 0; for (let i = 1; i < r.length; i++) nm += Math.hypot((r[i][0] - r[i - 1][0]) * .84, r[i][1] - r[i - 1][1]) * 60; if (nm < 3 || near(r[0][1], r[0][0], D.brk.filter(o => o !== r))[0]) continue; let best = 1e9; for (const l of L) best = Math.min(best, ...r.map(c => near(c[1], c[0], [l.p.map(q => [q[1], q[0]])])[1])); if (best > 2) bare.push([r[0], nm, best]); }
                    const wide = D.brk.filter(r => r.length > 2).map(r => [Math.min(...r.map(q => q[0])), Math.max(...r.map(q => q[0]))]);
                    return { lines: L.length, outlines: D.brk.length, pts, out, bare: bare.length, bare1: bare.slice(0, 3), g: L.slice(0, 3).map(l => l.max), sorted: L.every((l, i) => !i || l.max <= L[i - 1].max), nm: L.reduce((s, l) => s + l.nm, 0), was: D.brk.reduce((s, r) => s + r.reduce((t, q, i) => t + (i ? Math.hypot((q[0] - r[i - 1][0]) * .84, q[1] - r[i - 1][1]) * 60 : 0), 0), 0) }; }""" % NEAR)
                check(f"{n}every_point_of_a_line_is_inside_an_outline", r["pts"] > 300 and r["out"] == 0, r)
                check(f"{n}every_outline_has_its_line", r["bare"] <= 2, r)   # (a handful are thinner than a reading; one inside another outline is the rim of slower water in a wide break, not a break of its own)
                check(f"{n}one_line_not_two_sides", r["nm"] < .6 * r["was"], r); check(f"{n}sharpest_first", r["sorted"] and r["g"][0] >= .5, r)
                if not past:   # its strength is the one the Trip plan reads there
                    s = await pg.evaluate("""() => sfcT.maps.breaks().slice(0, 12).map(l => { const i = l.g.indexOf(Math.max(...l.g)), x = sfcT.maps.planG(l.p.map(q => [q[1], q[0]]), i); return [l.max, x]; })""")
                    check("a_line_is_as_strong_as_the_plan_says", all(b and abs(a - b) <= max(.08, .2 * b) for a, b in s), s)
                    check("the_plan_still_reads_the_outlines", await pg.evaluate("JSON.stringify(sfcT.D.brk).length") == await pg.evaluate("fetch('data/app.json').then(r => r.json()).then(a => JSON.stringify(a.brk).length)"))
                await close(ctx, pg, f"{n}lines")
        async def math():   # the arithmetic itself, on made-up water and on the pinned days
            ctx, pg = await page()
            r = await pg.evaluate("""() => { const nx = 200, ny = 80, lat0 = 32, lon0 = -119, res = .01, v = new Float32Array(nx * ny), c = (x, a, b) => Math.max(a, Math.min(b, x));   // a straight break 40 nm long at .58°F a nm, with a patch of slow water on its side
                for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) v[y * nx + x] = (60 + .58 * c((y - 30) * .6, 0, 4.2)) * 100; const a = -118.8, b = a + 40 / 60 / .846, m = (a + b) / 2;
                const ring = [[a, 32.3], [b, 32.3], [b, 32.37], [m + .06, 32.37], [m + .06, 32.47], [m - .06, 32.47], [m - .06, 32.37], [a, 32.37], [a, 32.3]], o = { rings: [ring], v, nx, ny, lat0, lon0, res, per: 100 }, L = SFCWater.breakLines(o);
                let bad = null; try { bad = SFCWater.breakLines({ ...o, rings: [ring, [[a, 32.6], null, [b, 32.6]], [[NaN, 1], [2, 3], [4, 5]], []] }).length; } catch (e) { bad = String(e); } return { n: L.length, nm: L[0].nm, max: L[0].max, bad }; }""")
            check("a_slow_patch_doesnt_take_the_line", r["nm"] > 34 and r["max"] > .5, r); check("one_bad_outline_doesnt_lose_the_others", r["bad"] == r["n"], r)
            for d in (None, 0, 2, 5):   # every part of a break that is sharp has its line beside it
                if d is not None: await pg.evaluate(f"sfcT.layers.day({d})")
                await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled() && sfcT.maps.breaks().length"); r = await pg.evaluate("sfcT.maps.bare()"); check(f"sharp_water_has_its_line_day_{d}", r["n"] > 200 and r["far"] <= .01 * r["n"], r)
            await close(ctx, pg, "math")
        async def false_bottom():   # where NOAA's bottom is known to be wrong, its cliffs aren't drawn into the color
            ctx, pg = await page(pic="slopes")
            for name, ll, z in (("north_coronado", (32.426, -117.298), 12), ("south_of_it", (32.355, -117.29), 12), ("away_from_it", (32.425, -117.55), 12), ("north_coronado_zoomed_out", (32.426, -117.298), 11), ("south_of_san_nicolas", (33.197, -119.5), 13), ("away_the_43", (32.6535, -117.9695), 13)):
                await at(pg, ll, z); r = await pg.evaluate("q => sfcT.maps.lightAt(...q)", [*ll, 36 if z != 11 else 28]); check(f"false_bottom_{name}", r is not None and ((r["shaded"] > .15) if name.startswith("away") else (r["shaded"] == 0)), r)
            await at(pg, (33.85, -118.65), 12); r = await pg.evaluate("[sfcT.maps.lightAt(33.85, -118.65, 1, 60), sfcT.maps.lightAt(33.87, -118.65, 1, 60)]"); check("no_seam_where_two_surveys_meet", r[0] and r[0]["shaded"] == 0 and r[1]["shaded"] > .15, r)
            await close(ctx, pg, "false_bottom")
        async def zooms():   # by zoom: sharp ones first, then moderate, then all; thickness follows the strength
            ctx, pg = await page(); got = {}
            for z in (7, 8, 9, 10, 11): await at(pg, OFFSHORE, z); got[z] = await pg.evaluate("sfcT.maps.drawn()")
            check("whole_coast_sharp_only", got[8]["shown"] and min(got[8]["max"]) >= .5, got[8]); check("moderate_from_9", min(got[9]["max"]) >= .33 and min(got[9]["max"]) < .5, got[9])
            check("every_break_from_10", got[10]["shown"] == got[10]["all"] == got[11]["shown"] and min(got[10]["max"]) < .33, {k: (v["shown"], v["all"]) for k, v in got.items()})
            check("thicker_where_sharper", all(sorted({w for g, w in got[10]["pieces"] if lo <= g < hi}) == [k] for lo, hi, k in ((.5, 9, 3.4), (.33, .5, 2.2), (0, .33, 1.4))), got[10]["pieces"][:6])
            for z, says in ((8, "moderate"), (9, "weak")):
                await at(pg, OFFSHORE, z); t = await pg.evaluate("document.querySelector('#legend').textContent"); check(f"the_key_says_what_waits_at_{z}", "break" in t and says in t and "zoom in" in t.lower(), t)
            await at(pg, OFFSHORE, 10); t = await pg.evaluate("document.querySelector('#legend').textContent"); check("the_key_at_10", "break" in t and "zoom in for" not in t.lower(), t)
            await pg.evaluate("sfcT.layers.S.breaks = false; sfcT.layers.apply()"); await pg.wait_for_timeout(200)
            check("breaks_off", await pg.evaluate("!document.querySelector('.brkt') && !/break/.test(document.querySelector('#legend').textContent)"))
            await close(ctx, pg, "zooms")
        async def sides():   # the warm side and the cool side, on the sharpest breaks, never over anything
            for vp in ((390, 844), (375, 667), (320, 568), (844, 390)):
                ctx, pg = await page(vp); w = vp[0]; some = 0
                for ll, z in ((OFFSHORE, 8), (OFFSHORE, 9), ((32.45, -118.9), 10), ((32.0, -119.0), 11)):
                    await at(pg, ll, z); r = await pg.evaluate("""() => { const box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; }, T = [...document.querySelectorAll('.brkt')].map(e => { const s = e.firstElementChild; return { warm: s.classList.contains('w'), t: parseFloat(s.textContent), text: s.textContent, b: box(s), bg: getComputedStyle(s).backgroundColor, font: parseFloat(getComputedStyle(s).fontSize) }; });
                        const other = [...document.querySelectorAll('#brandHome, #stamp, #views, #tools button, #waterBtns > *, #legend, .buoytag, .buoydot, .lmc, .lml, .plc span, .borderlbl, .sname .lbl, .leaflet-marks-pane path')].filter(e => e.getClientRects().length).map(box), hit = (a, b) => a[0] < b[2] - 1 && b[0] < a[2] - 1 && a[1] < b[3] - 1 && b[1] < a[3] - 1;
                        return { T, over: T.flatMap((t, i) => [...other.filter(o => hit(t.b, o)).map(o => [t.text, o]), ...T.slice(i + 1).filter(u => hit(t.b, u.b)).map(u => [t.text, u.text])]), off: T.filter(t => t.b[0] < 0 || t.b[1] < 0 || t.b[2] > innerWidth || t.b[3] > innerHeight).length, pairs: sfcT.maps.pairs() }; }""")
                    k = f"{w}_zoom_{z}"; some += len(r["pairs"]); check(f"sides_{k}_clear", not r["over"] and not r["off"], r["over"][:4])
                    check(f"sides_{k}_in_pairs", len(r["T"]) == 2 * len(r["pairs"]) and len(r["pairs"]) <= (4 if z <= 8 else 6), [len(r["T"]), len(r["pairs"])])
                    check(f"sides_{k}_warm_is_warmer", all(q["warm"] > q["cool"] and abs(q["warmAt"] - q["warm"]) < .051 and abs(q["coolAt"] - q["cool"]) < .051 and q["g"] >= .33 for q in r["pairs"]), r["pairs"][:3])
                    if r["T"] and w == 390 and z == 9: await pg.screenshot(path=f"{OUT}/sides-{w}-{z}.png")
                check(f"sides_{w}_seen", some >= 2, some); await close(ctx, pg, f"sides_{w}")
        async def smooth():   # part 2: no stairs, the same numbers
            ctx, pg = await page(); await at(pg, OFFSHORE, 9)
            r = await pg.evaluate("""() => { const G = sfcT.D.grid, u = s => { const b = atob(s.slice(s.indexOf(':') + 1)); return Uint8Array.from(b, c => c.charCodeAt(0)); }, t = u(sfcT.D.temp), at = (y, x) => t[y * G.nx + x]; let worst = 0, n = 0, both = 0, stair = 0, was = 0, tap = 0;
                const la = [], lo = []; for (let i = 0; i < 300; i++) { la.push(G.lat0 + .3 + i * .0101); lo.push(G.lon0 + .2 + i * .0113); } const v = sfcT.maps.paint(la, lo);
                for (let i = 0; i < 300; i++) for (let j = 0; j < 300; j++) { const y = (la[i] - G.lat0) / G.res, x = (lo[j] - G.lon0) / G.res, a = Math.floor(y), b = Math.floor(x), fy = y - a, fx = x - b, c = [at(a, b), at(a, b + 1), at(a + 1, b), at(a + 1, b + 1)], p = v[i * 300 + j], tp = sfcT.temp(la[i], lo[j]);
                  if ((tp == null) !== (p == null || p !== p)) both++; if (c.some(q => q === 255 || q === 254 || !q) || p !== p) continue; n++; worst = Math.max(worst, Math.abs(p - 55 - ((c[0] * (1 - fx) + c[1] * fx) * (1 - fy) + (c[2] * (1 - fx) + c[3] * fx) * fy) / 10)); tap = Math.max(tap, Math.abs(p - tp)); }
                const la2 = [32.6], lo2 = []; for (let i = 0; i < 4000; i++) lo2.push(-119.4 + i * .0005); const w = sfcT.maps.paint(la2, lo2), q = lo2.map(o => sfcT.temp(32.6, o)), rough = z => { let s = 0; for (let i = 20; i < z.length; i += 20) if (i + 20 < z.length) s += Math.abs(z[i - 20] - 2 * z[i] + z[i + 20]); return s; };
                return { n, worst, both, tap, rough: rough([...w]), was: rough(q) }; }""")
            check("no_point_moves_past_the_files_rounding", r["n"] > 30000 and r["worst"] <= .0501, r); check("color_exactly_where_there_was_color", r["both"] == 0, r); check("no_stairs", r["rough"] < .62 * r["was"], r)
            for d in (0, 1):   # a day with gaps: right up to the last reading the color is the tap's number
                await pg.evaluate(f"sfcT.layers.day({d})"); await pg.wait_for_timeout(200)
                q = await pg.evaluate("""() => { const G = sfcT.D.grid, la = [], lo = []; for (let i = 0; i < 900; i++) { la.push(G.lat0 + .01 + i * (G.res * (G.ny - 1) - .02) / 900); lo.push(G.lon0 + .01 + i * (G.res * (G.nx - 1) - .02) / 900); } const v = sfcT.maps.paint(la, lo); let worst = 0, both = 0, n = 0, none = 0;
                    for (let i = 0; i < 900; i++) for (let j = 0; j < 900; j++) { const t = sfcT.temp(la[i], lo[j]), p = v[i * 900 + j]; if ((t == null) !== (p !== p)) both++; if (t == null) none++; else { n++; worst = Math.max(worst, Math.abs(p - t)); } } return { worst, both, n, none }; }""")
                check(f"color_is_the_taps_number_beside_a_gap_{d}", q["n"] > 9e4 and q["worst"] <= .081 and not q["both"], q)
            await pg.evaluate("sfcT.layers.day(null)"); await pg.wait_for_timeout(200)
            t = await pg.evaluate("[[32.6, -118.6], [33.1, -118.0], [32.3, -119.2]].map(q => sfcT.temp(...q))"); raw = await pg.evaluate("""async () => { const a = await fetch('data/app.json').then(r => r.json()), b = atob(a.temp15.split(':')[1]), G = a.grid; return [[32.6, -118.6], [33.1, -118.0], [32.3, -119.2]].map(([la, lo]) => 50 + .15 * b.charCodeAt(Math.round((la - G.lat0) / G.res) * G.nx + Math.round((lo - G.lon0) / G.res))); }""")
            check("a_tap_reads_the_file", all(abs(a - c) < .011 for a, c in zip(t, raw)), [t, raw])
            await pg.evaluate("sfcT.layers.S.ov = 'chl'; sfcT.layers.apply(); sfcT.maps.redraw()"); await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled()")
            c = await pg.evaluate("(() => { const s = sfcT.maps.mid(); return s && s.a; })()"); check("water_color_draws", c is not None, c); await close(ctx, pg, "smooth")
        MID = "sfcT.maps.colors()"
        async def bottom():   # flat bottom matches the key at any depth, a slope only lightens or darkens it, and the picture is the one already here
            for kind in ("shallow", "mid", "deep", "abyss", "floor", "floor2"):
                ctx, pg = await page(pic=kind); await at(pg, OFFSHORE, 9); r = await pg.evaluate(MID); check(f"flat_bottom_matches_the_key_{kind}", r["n"] > 5000 and r["p99"] <= 6, r); await close(ctx, pg, f"flat_{kind}")
            ctx, pg = await page(pic="slopes"); await at(pg, OFFSHORE, 9); r = await pg.evaluate(MID); check("a_slope_shows", r["lit"] > 1500 and r["dark"] > 1500, r); check("a_slope_only_lightens_or_darkens", r["mixed"] < .01 * r["n"], r); await pg.screenshot(path=f"{OUT}/slopes.png")
            for z in (7, 8, 10, 12): await at(pg, OFFSHORE, z); r = await pg.evaluate(MID); check(f"a_slope_shows_at_{z}", r["dark"] > .2 * r["n"], r)
            other = [u for u in pg.asked if 'gis.ngdc.noaa.gov' in u and 'global_mosaic_hillshade' not in u]; twice = len(pg.asked) - len(set(pg.asked)); shade = [u for u in pg.asked if 'global_mosaic_hillshade' in u]
            check("nothing_new_is_asked_of_noaa", not other, other[:2]); check("each_picture_once", len(shade) == len(set(shade)), [len(shade), len(set(shade)), [u[u.index("bbox"):][:110] for u in set(shade) if shade.count(u) > 1]])
            await pg.evaluate("sfcT.layers.S.under = 'chart'; sfcT.layers.apply()"); await at(pg, OFFSHORE, 9); r = await pg.evaluate(MID); check("over_the_chart_no_shading", r["p99"] <= 2, r); await close(ctx, pg, "bottom")
            ctx, pg = await page(pic=None); await at(pg, OFFSHORE, 9); r = await pg.evaluate(MID); check("no_picture_plain_color", r["n"] > 5000 and r["p99"] <= 2, r); await close(ctx, pg, "no_picture")
            ctx, pg = await page(pic="slopes", slow=1.5); await pg.evaluate("() => { sfcT.map.setView([32.6, -118.6], 10, { animate: false }); }"); await pg.wait_for_timeout(500); r = await pg.evaluate(MID); check("the_color_doesnt_wait_for_the_picture", r["n"] > 5000 and not r["dark"], r)
            await pg.wait_for_timeout(1800); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(200); r = await pg.evaluate(MID); check("then_the_bottom_comes_in", r["dark"] > 1000, r); await close(ctx, pg, "slow")
        async def shore():   # part 3
            ctx, pg = await page(pic="shore"); SEEN = "sfcT.maps.halves()"
            await at(pg, (32.7, -117.35), 11); r = await pg.evaluate(SEEN); check("the_color_stops_at_the_pictures_land", r["tiles"] >= 4 and r["left"] == 0 and r["right"] > .98, r)
            await at(pg, (32.7, -117.6), 10); r = await pg.evaluate(SEEN); check("zoomed_out_as_before", r["left"] > .9, r); await close(ctx, pg, "shore")
            ctx, pg = await page(pic=None); await at(pg, LOMA, 12); r = await pg.evaluate("sfcT.maps.cover()"); check("without_a_picture_the_old_shoreline", r["cut"] > .1 and r["none"] == 0, r); await close(ctx, pg, "loma_none")
            ctx, pg = await page(pic="mid")   # a picture that says water everywhere: color no more than a mile past the chart's own coast
            for z in (11, 12): await at(pg, (32.85, -117.2), z); r = await pg.evaluate("sfcT.maps.inland()"); check(f"never_far_inland_{z}", r["n"] > 100 and r["strip"] > 0 and r["far"] == 0, r)
            await close(ctx, pg, "inland")
            ctx, pg = await page(pic="mid", files={"app": gappy}); await at(pg, LOMA, 12); f = await pg.evaluate("sfcT.maps.filled()")   # no readings on land, and a hole in open water
            check("color_past_the_last_reading_at_most_a_mile", f and max(q[2] for q in f) <= 1.35 and all(q[3] for q in f), f[:3])
            if f:
                await pg.evaluate("q => sfcT.short.tap(q[0], q[1])", f[0]); await pg.wait_for_timeout(300); T = "document.querySelector('#rdNums').textContent"; t = await pg.evaluate(T); check("a_tap_there_says_nearest_water", "Nearest water" in t and "°F" in t, t)
                await pg.evaluate("sfcT.maps.redraw(); sfcT.short.fresh()"); t = await pg.evaluate(T); check("and_still_while_it_is_repainted", "Nearest water" in t and "°F" in t, t)
                await at(pg, LOMA, 9); await pg.evaluate("sfcT.short.fresh()"); t = await pg.evaluate(T); check("and_not_once_the_strip_is_gone", not ("Nearest water" in t and "°F" in t), t)
            await at(pg, HOLE, 11); r = await pg.evaluate("({ holes: sfcT.maps.seaHoles(true), filled: sfcT.maps.filled() })"); check("a_hole_in_the_water_stays_empty", r["holes"] > 5 and all(q[3] and (abs(q[0] - HOLE[0]) > .08 or abs(q[1] - HOLE[1]) > .08) for q in r["filled"]), r); await close(ctx, pg, "gappy")
        async def hidden():   # where a map has no number it stays empty: a day's clouds are never filled
            ctx, pg = await page(pic="mid"); await pg.evaluate("sfcT.layers.day(0)"); await at(pg, (33.0, -117.6), 11)
            f = await pg.evaluate("sfcT.maps.filled()"); g = await pg.evaluate("sfcT.maps.seaHoles()"); check("a_days_clouds_stay_empty", g and all(q[3] for q in f), [len(f or []), g]); await close(ctx, pg, "hidden")
        async def blend():   # no sharp map: no breaks, as before
            ctx, pg = await page(files={"app": lambda a: {**a, "brk": [], "sdays": []}}); await at(pg, OFFSHORE, 9)
            check("no_sharp_map_no_breaks", await pg.evaluate("sfcT.maps.breaks().length === 0 && !document.querySelector('.brkt')")); await close(ctx, pg, "blend")
        async def fresh():   # what shows is always the map that is chosen, over the picture that is there
            ctx, pg = await page(pic="mid"); await at(pg, OFFSHORE, 9)
            await pg.evaluate("sfcT.layers.day(0)"); await pg.wait_for_timeout(800); await until(pg, "sfcT.maps.settled()")   # (each day is a file of its own: the map changes in the same step its file is read)
            r = await pg.evaluate("async () => { await sfcT.layers.day(3); return sfcT.maps.colors(); }"); check("a_new_day_is_there_at_once", r["n"] > 5000 and r["p99"] <= 8, r)
            await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled()"); await pg.evaluate("sfcT.layers.S.ov = 'chl'; sfcT.layers.apply(); sfcT.maps.redraw()"); await pg.wait_for_timeout(400); await until(pg, "sfcT.maps.settled()")
            r = await pg.evaluate("() => { sfcT.layers.S.ov = 'temp'; sfcT.layers.apply(); sfcT.maps.redraw(); return sfcT.maps.colors(); }"); check("back_to_temperature_at_once", r["n"] > 5000 and r["p99"] <= 8, r)
            for d in (2, 4, 2): await pg.evaluate(f"sfcT.layers.day({d})"); await pg.wait_for_timeout(500); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(500)
            r = await pg.evaluate("sfcT.maps.pairs()"); check("labels_are_that_days", r and all(abs(q["warmAt"] - q["warm"]) < .051 and abs(q["coolAt"] - q["cool"]) < .051 for q in r), r[:3]); await close(ctx, pg, "fresh")
            ctx, pg = await page(pic="slopes"); await at(pg, OFFSHORE, 12)   # the pictures load again while tiles wait to be painted
            await pg.evaluate("sfcT.layers.day(0)"); await pg.wait_for_timeout(800); await until(pg, "sfcT.maps.settled()")
            await pg.evaluate("() => { sfcT.layers.day(1); sfcT.maps.reliefAgain(); }"); await pg.wait_for_timeout(600); await until(pg, "sfcT.maps.settled()"); r = await pg.evaluate(MID); check("pictures_loaded_again", r["n"] > 5000 and r["dark"] > .2 * r["n"] and r["lit"] > .2 * r["n"], r)
            await at(pg, FAR, 9); await pg.evaluate("document.querySelector('#botStyle [data-tone=sharp]').click()"); await pg.wait_for_timeout(600); await until(pg, "sfcT.maps.settled()")
            r = await pg.evaluate("({ ...sfcT.maps.colors(), kind: sfcT.maps.reliefKind() })"); check("a_new_bottom_style_relights", r["kind"] == "sharp" and r["n"] > 5000 and r["lit"] < .02 * r["n"] and r["dark"] > .3 * r["n"], r); await close(ctx, pg, "relief_again")
            ctx, pg = await page(pic=None)   # no pictures for a while: the background worker is still used once they're back
            for z in (9, 10, 11): await at(pg, OFFSHORE, z)
            for z in (13, 14, 15): await at(pg, (32.82, -117.29), z); await pg.wait_for_timeout(700); r = await pg.evaluate("sfcT.maps.cover()"); check(f"no_signal_still_colors_{z}", r["n"] > 500 and r["wet"] < .02, r)   # (near shore the app draws the picture itself)
            check("missing_pictures_dont_stop_the_worker", await pg.evaluate("sfcT.maps.pics()")); await close(ctx, pg, "pictures_missing")
        async def nowork():   # no background worker: the page draws the breaks itself, the same ones
            got = []
            for init in ("", "window.sfcNoWorker = true"):
                ctx, pg = await page(init=init); await until(pg, "sfcT.maps.breaks().length", 30000); got.append(await pg.evaluate("JSON.stringify(sfcT.maps.breaks().map(l => [l.p, l.g, l.max, l.nm]))")); await close(ctx, pg, "nowork" if init else "worker")
            check("the_same_lines_without_a_worker", got[0] == got[1], [len(g) for g in got])
        async def mislead():   # nothing drawn says what the water or the bottom doesn't (the review of Dec 25, 2026)
            ctx, pg = await page(pic="mid", files={"app": hotland}); await at(pg, LOMA, 12); await pg.wait_for_timeout(300)
            r = await pg.evaluate("""() => { const G = sfcT.D.grid, out = []; for (let i = 0; i < 60; i++) for (let j = 0; j < 60; j++) { const la = 32.62 + i * .002, lo = -117.28 + j * .002, c = sfcT.maps.coastAt(la, lo); if (c < 1) continue; const v = sfcT.maps.paint([la], [lo], 1)[0]; if (v === v) out.push([v, la, lo]); }
                out.sort((a, b) => b[0] - a[0]); const wet = []; for (let i = 0; i < 30; i++) wet.push(sfcT.temp(32.62 + i * .004, -117.33)); return { n: out.length, hot: out[0], wet: Math.max(...wet) }; }""")
            check("the_beach_takes_the_waters_number_not_the_lands", r["n"] > 50 and r["hot"][0] < r["wet"] + 2, r)
            if r["hot"]:
                await pg.evaluate("q => sfcT.short.tap(q[1], q[2])", r["hot"])
                await pg.wait_for_timeout(300)
                read = pg.locator("#rdNums .nm > span:first-child")
                expected = f"{M.floor(r['hot'][0] * 2 + .5) / 2:g}°F"
                check("and_so_does_a_tap_there", "Nearest water" in await read.text_content()
                      and await read.locator("b").text_content() == expected, [await read.text_content(), r["hot"]])
            await close(ctx, pg, "hotland")
            ctx, pg = await page(pic="steep"); await at(pg, OFFSHORE, 9); r = await pg.evaluate("sfcT.maps.lightBands()")   # four bands: usual, in the shade, usual, flat
            check("deep_water_as_a_whole_isnt_darker", r and all(abs(r[i]) <= 5 for i in (0, 2)), r); check("a_deep_slope_still_shows", r and r[1] <= -25 and 5 <= r[3] <= 30, r); await close(ctx, pg, "steep")
            for cvd, most in ((False, 35), (True, 14)):
                ctx, pg = await page(pic="slopes", state={"cvd": cvd}); await at(pg, OFFSHORE, 9); r = await pg.evaluate("sfcT.maps.softest()"); check(f"light_and_dark_have_a_limit{'_colorblind' if cvd else ''}", r and r[0] >= -most and r[1] <= most, r); await close(ctx, pg, "soft")
            for k in ("white", "black", "blank"):
                ctx, pg = await page(pic=k); await at(pg, LOMA, 12); r = await pg.evaluate("sfcT.maps.cover()"); check(f"an_empty_picture_is_no_picture_{k}", r["cut"] > .1 and r["none"] == 0, r); r = await pg.evaluate(MID); check(f"and_the_color_lies_flat_{k}", r["n"] > 1000 and r["p99"] <= 2, r); await close(ctx, pg, k)
            ctx, pg = await page(pic="slopes")
            for n, ll in (("119_14", (33.87, -119.14)), ("120_51", (33.88, -120.51))): await at(pg, ll, 12); r = await pg.evaluate("q => sfcT.maps.lightAt(...q)", [*ll, 40, 1]); r2 = await pg.evaluate("q => sfcT.maps.lightAt(...q)", [ll[0], ll[1] + .03, 40, 40]); check(f"no_seam_at_{n}", r and r["shaded"] == 0 and r2["shaded"] > .15, [r, r2])
            await close(ctx, pg, "seams"); ctx, pg = await page(); seen = 0
            for ll in (OFFSHORE, (31.8, -118.2), (33.2, -119.4)):   # a number stands where the water reads that number
                for z in (7, 8, 9, 10):
                    await at(pg, ll, z); r = await pg.evaluate("""() => [...document.querySelectorAll('.brkt span')].map(e => { const b = e.getBoundingClientRect(), m = document.querySelector('#map').getBoundingClientRect(), q = sfcT.map.containerPointToLatLng([(b.left + b.right) / 2 - m.left, (b.top + b.bottom) / 2 - m.top]); return [parseFloat(e.textContent), sfcT.temp(q.lat, q.lng)]; })""")
                    seen += len(r); check(f"a_number_stands_in_its_own_water_{ll[0]}_{z}", all(t is not None and abs(v - t) <= .62 for v, t in r), r)
            check("numbers_seen", seen >= 12, seen)
            await at(pg, OFFSHORE, 8); d = await pg.evaluate("sfcT.maps.drawn()"); t = await pg.evaluate("document.querySelector('.brkk').innerHTML"); w = set(d["widths"])
            check("the_key_has_every_width_on_the_map", all((k in w) == (c in t) for k, c in ((2.2, 'class="b2"'), (1.4, 'class="b1"'))), [sorted(w), t]); await close(ctx, pg, "key")
        async def agree():   # what a card says is what the map around it shows (GPT's review of Dec 25, 2026)
            def flat(a): a = dict(a); a["temp"] = "t8:" + base64.b64encode(bytes([100]) * len(base64.b64decode(a["temp"].split(":", 1)[1]))).decode(); a.pop("temp15", None); a.pop("temp16", None); return a   # 65 F everywhere, under the day's own outlines
            ctx, pg = await page(files={"app": flat}); await at(pg, OFFSHORE, 10); r = await pg.evaluate("({ n: sfcT.maps.drawn().shown, t: document.querySelectorAll('.brkt').length, out: sfcT.D.brk.length, v: sfcT.temp(32.6, -118.6) })")
            check("no_break_line_where_the_water_doesnt_change", r["n"] == 0 and r["t"] == 0 and r["out"] > 50 and abs(r["v"] - 65) < .01, r); await close(ctx, pg, "flat")
            ctx, pg = await page(); await until(pg, "sfcT.maps.breaks().length"); g = await pg.evaluate("sfcT.maps.breaks().flatMap(l => l.g)"); check("and_no_real_line_is_near_that_limit", min(g) > .15, min(g)); await close(ctx, pg, "real")
            # Taps show the chart estimate to the nearest half degree, even beyond the last reading.
            ctx, pg = await page(files={"app": gappy}); await at(pg, LOMA, 11)
            r = await pg.evaluate("""() => {
              const q = sfcT.maps.strip();
              let bad = 0;
              for (const [a, o, v] of q) {
                sfcT.short.tap(a, o);
                const text = document.querySelector('#rdNums b').textContent;
                if (!Number.isFinite(v) || text !== Math.round(v * 2) / 2 + '°F') bad++;
              }
              return [q.length, bad];
            }""")
            check("every_painted_pixel_past_the_last_reading_reads_as_painted", r[0] > 100 and r[1] == 0, r); await close(ctx, pg, "strip")
            # water color close in: a tap on a painted pixel past the last reading gives the reading painted there
            ctx, pg = await page(state={"ov": "chl"}); got = 0
            for z in (11, 13):
                await at(pg, LOMA, z); q = await pg.evaluate("sfcT.maps.strip()"); got += len(q)
                for la, lo, v in q[:: max(1, len(q) // 6)][:6]:
                    await pg.evaluate("q => sfcT.short.tap(q[0], q[1])", [la, lo]); await pg.wait_for_timeout(60); t = await pg.evaluate("document.querySelector('#rdColor').textContent")
                    m = re.search(r"([\d.]+) mg", t); check(f"a_tap_on_painted_color_reads_it_{z}", m and abs(float(m[1]) - 10 ** v) < .006 + .01 * 10 ** v and "nearest water" in t, [la, lo, 10 ** v, t])
            check("painted_color_past_the_last_reading_seen", got > 10, got); await close(ctx, pg, "color")
            for ov, sel in (("temp", "#rdNums b"), ("chl", "#rdColor")):   # and moving in closer never blanks an open card there
                ctx, pg = await page(state={"ov": ov}, files={"app": gappy}, slow=.3); await at(pg, LOMA, 11); near = f"sfcT.maps.strip().filter(x => Math.abs(x[0] - {LOMA[0]}) < .1)"; await until(pg, near + ".length"); q = await pg.evaluate(near); q = q[len(q) // 2]; await pg.evaluate("q => sfcT.short.tap(q[0], q[1])", q[:2]); T = f"document.querySelector('{sel}').textContent"; a = await pg.evaluate(T)
                await pg.evaluate("q => { sfcT.map.setView(q, 13, { animate: false }); sfcT.short.fresh(); }", q[:2]); await pg.wait_for_timeout(400); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(300); b_ = await pg.evaluate(T); check(f"closer_in_a_beach_card_keeps_its_reading_{ov}", re.search(r"\d", a) and re.search(r"\d", b_), [q, a, b_]); await close(ctx, pg, f"beach_{ov}")
            # the opened details follow the map to another day, as the three numbers do
            ctx, pg = await page(); await at(pg, OFFSHORE, 9); await pg.evaluate("q => sfcT.short.tap(q[0], q[1])", list(OFFSHORE)); await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#rdMore').click()"); T = "[document.querySelector('#rdNums b').textContent, document.querySelector('#rdWater .big').textContent, document.querySelector('#rdWater').textContent]"
            seen = [await pg.evaluate(T)]
            for d in ("0", "3", "null"): await pg.evaluate(f"sfcT.layers.day({d})"); await pg.wait_for_timeout(500); seen.append(await pg.evaluate(T))
            check("open_details_follow_the_day", all(a == b_ for a, b_, _ in seen) and len({a for a, _, _ in seen}) > 1 and "buoys through" in seen[-1][2] and "buoys through" not in seen[1][2], seen); await close(ctx, pg, "details")
            # the Mexico line: the warning starts at the drawn line, and its name is there to read at every zoom
            ctx, pg = await page(); bad = []; r = await pg.evaluate("fetch('data/spots.json').then(r => r.json()).then(s => s.boundary)")
            for a, c in list(zip(r, r[1:]))[1:]:
                m = await pg.evaluate("""([a, c]) => { const M = sfcT.map, p = M.project(a, 17), q = M.project(c, 17), m = p.add(q).divideBy(2), up = d => { const l = M.unproject(m.add([0, d]), 17); return [l.lat, l.lng]; }; return [up(-6), up(6), up(0)]; }""", [a, c])
                for k, want in ((0, False), (1, True)):
                    await pg.evaluate("q => sfcT.short.tap(q[0], q[1])", m[k]); mx = await pg.evaluate("[...document.querySelectorAll('#readout .mxrow')].some(e => e.textContent.includes('Mexican waters'))")
                    if mx != want: bad.append([a, c, want])
            check("the_mexico_warning_starts_at_the_drawn_line", not bad, bad); await pg.evaluate("document.querySelector('#readout .x').click()")
            for z in (13, 17):
                a, c = r[4], r[5]; m = await pg.evaluate("([a, c]) => { const M = sfcT.map, l = M.unproject(M.project(a, 17).add(M.project(c, 17)).divideBy(2), 17); return [l.lat, l.lng]; }", [a, c]); await at(pg, m, z)
                n = await pg.evaluate("[...document.querySelectorAll('.borderlbl')].filter(e => { const b = e.getBoundingClientRect(); return b.width && b.left >= 0 && b.right <= innerWidth && b.top >= 0 && b.bottom <= innerHeight; }).length"); check(f"the_mexico_line_has_its_name_{z}", n == 1, n)
            await close(ctx, pg, "border")
        async def pipes():   # a pipe never looks like a break: over the temperatures it is a thin broken line, everywhere else as it was
            ctx, pg = await page(); HB = (33.66, -118.12); PIPE = "[...document.querySelectorAll('.leaflet-pane path')].filter(e => sfcT.pipeDrawn.length && e.closest('.leaflet-pipes-pane')).map(e => [e.getAttribute('stroke'), +e.getAttribute('stroke-width'), +e.getAttribute('stroke-opacity'), e.getAttribute('stroke-dasharray')]).filter(e => e[2] > 0)"
            await at(pg, HB, 10); await until(pg, "sfcT.pipeDrawn.length"); r = await pg.evaluate(PIPE); check("a_pipe_is_no_break_line", r and all(q[3] and q[1] < 2.5 and q[0] != "#fff" for q in r), r[:4])
            await pg.evaluate("document.querySelector('#btnTemps').click()"); await pg.wait_for_timeout(500); r = await pg.evaluate(PIPE); check("without_the_temperatures_pipes_are_as_before", any(q[0] == "#fff" for q in r) and not any(q[3] for q in r), r[:4])
            await pg.evaluate("document.querySelector('#btnTemps').click()"); await pg.wait_for_timeout(500); r = await pg.evaluate(PIPE); check("and_broken_again_with_them", r and all(q[3] for q in r), r[:4])
            q = await pg.evaluate("[...document.querySelectorAll('.leaflet-pipes-pane path')].filter(e => +e.getAttribute('stroke-width') === 20).length === sfcT.pipeDrawn.length"); check("a_pipe_still_takes_a_tap", q); await close(ctx, pg, "pipes")
        async def backup():   # zoomed out, a plain gray answer in place of the bottom's picture brings the same backup as no answer (GPT's review of Dec 25, 2026)
            for k, want in (("blank", True), (None, True), ("slopes", False)):
                ctx, pg = await page(pic=k, state={"mode": "gray", "tone": "relief"}); await at(pg, OFFSHORE, 8); await pg.wait_for_timeout(1200); n = await pg.evaluate("document.querySelectorAll('.coarseDepth').length"); check(f"the_backup_bottom_shows_{k}", bool(n) == want, n); await close(ctx, pg, f"backup_{k}")
        async def match():   # water that matches (Kyle, Dec 25, 2026): what fits every pick keeps its color, the rest turns gray, and no reading never fits
            ctx, pg = await page(files={"app": gappy}); check("match_is_on_in_the_app", re.search(r"\bmatch: ?(true|!0),", await pg.evaluate("fetch('app.js').then(r => r.text())")) is not None); await at(pg, OFFSHORE, 9)
            async def pick(q, z=None):
                await pg.evaluate("q => sfcT.maps.pick(q)", q); await pg.wait_for_timeout(200); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(200); return await pg.evaluate("sfcT.maps.matched()")
            def judge(n, r, fits, sure, both=True):   # fits: does it match by its own numbers; sure: far enough from the edge of a pick that rounding can't matter
                r = [q for q in r if sure(q)]; bad = [q for q in r if bool(q["m"]) != fits(q)]; yes = sum(1 for q in r if q["m"]); check(f"match_{n}", len(r) > 150 and not bad and (not both or 0 < yes < len(r)), [len(r), yes, len(bad), bad[:2]])
                g = [q for q in r if q["gray"] == bool(q["m"])]; check(f"match_{n}_gray_is_what_doesnt_match", not g, [len(g), g[:2]])
            for cvd in (False, True):   # every eye tells the gray from every color of the key (the three common kinds of color blindness, full strength)
                c2, p2 = await page(state={"cvd": cvd}); G = await p2.evaluate("sfcT.maps.grays()"); await c2.close()
                for name, (key, gray) in zip(("temperature", "color"), G):
                    rows = lambda a: [a[i:i + 3] for i in range(0, 1024, 16)]; w = {k: min(M.dist(a, b) for a in [eye(q, m) for q in rows(key)] for b in [eye(q, m) for q in rows(gray)]) for k, m in EYES.items()}; check(f"gray_is_told_from_every_{name}{'_safe_colors' if cvd else ''}", min(w.values()) > 10, w)
            r = await pick(None); check("match_none_picked_nothing_gray", len(r) > 150 and not any(q["gray"] for q in r), len(r))
            T = sorted(q["t"] for q in r if q["t"] is not None); lo, hi = round(T[len(T) // 3], 1), round(T[len(T) * 3 // 4], 1)
            r = await pick({"t": [lo, hi]}); judge("temperature", r, lambda q: lo <= q["t"] <= hi, lambda q: q["t"] is not None); r2 = await pick({"t": [hi, lo]}); check("match_either_way_round", [q["m"] for q in r] == [q["m"] for q in r2])
            r = await pick({"d": [600, 3600]}); judge("depth", r, lambda q: q["d"] is not None and 600 <= q["d"] <= 3600 and not q["bad"], lambda q: True)
            # a depth survey tile with a hole in it: a tap there shows a dash, so it never matches, whatever the rough chart says. An older copy's hole is filled from a wider tile, or stays a dash
            GRID = "(half, old, wide) => { const D = SFCDepth, g = f => Int16Array.from({ length: D.M * D.M }, (_, i) => f(i % D.M)), full = -1000 / D.FT * D.SCALE, a = g(x => half && x > D.M / 2 ? D.NODATA : full), b = g(() => full), z0 = Math.round(sfcT.map.getZoom()), was = window.__dl = window.__dl || { peek: D.peek, isOld: D.isOld }; if (half == null) Object.assign(D, was); else { D.peek = z => z === z0 ? a : wide && z === 9 ? b : null; D.isOld = z => old && z === z0; } dispatchEvent(new Event('sfc-depth-in')); }"
            await at(pg, OFFSHORE, 10)
            for n, a in (("a_hole_in_the_survey", [True, False, True]), ("an_old_copys_hole", [True, True, False]), ("an_old_copys_hole_filled", [True, True, True])):
                await pg.evaluate(f"a => ({GRID})(...a)", a); r = await pick({"d": [900, 1200]}); judge(n, r, lambda q: q["d"] is not None and 900 <= q["d"] <= 1200 and not q["bad"], lambda q: True, both=n[-6:] != "filled")
            # a newer survey tile takes the place of a kept one, with a hole in it, after the map was drawn (depth.js swap says so with its own event): the water follows with nothing touched
            await pg.evaluate(f"({GRID})(false, false, false)"); r = await pick({"d": [900, 1200]}); await pg.evaluate(f"({GRID.replace('depth-in', 'depth-new')})(true, false, false)"); await pg.wait_for_timeout(600); await until(pg, "sfcT.maps.settled()"); r2 = await pg.evaluate("sfcT.maps.matched()")
            check("match_follows_a_newer_survey", all(q["m"] for q in r if not q["bad"]) and any(q["d"] is None for q in r2) and not [q for q in r2 if q["d"] is None and (q["m"] or not q["gray"])], [len(r), len(r2), sum(1 for q in r2 if q["d"] is None and q["m"])])
            await pg.evaluate(f"({GRID})(null)"); await at(pg, OFFSHORE, 9)
            r = await pick({"c": ["blue", "green"]}); judge("color", r, lambda q: q["c"] is not None and (q["c"] < .12 or .25 <= q["c"] < .6), lambda q: q["c"] is None or all(abs(q["c"] / e - 1) > 1e-6 for e in (.12, .25, .6)))
            L = await pg.evaluate("sfcT.maps.breaks().map(l => ({ p: l.p, g: l.g }))")
            def nm(q):
                best = 99; k = M.cos(M.radians(q["a"]))
                for l in L:
                    for i in range(1, len(l["p"])):
                        if max(l["g"][i - 1], l["g"][i]) < .33: continue
                        ax, ay, bx, by = (l["p"][i - 1][1] - q["o"]) * k * 60, (l["p"][i - 1][0] - q["a"]) * 60, (l["p"][i][1] - q["o"]) * k * 60, (l["p"][i][0] - q["a"]) * 60; d = (bx - ax) ** 2 + (by - ay) ** 2; t = max(0, min(1, -(ax * (bx - ax) + ay * (by - ay)) / d)) if d else 0; best = min(best, M.hypot(ax + t * (bx - ax), ay + t * (by - ay)))
                return best
            r = await pick({"b": True}); [q.update(nm=nm(q)) for q in r]; judge("near_a_break", r, lambda q: q["nm"] <= 3, lambda q: abs(q["nm"] - 3) > .12)
            r = await pick({"t": [lo, hi], "d": [600, 1e5], "b": True}); [q.update(nm=nm(q)) for q in r]; judge("all_of_them", r, lambda q: q["d"] is not None and lo <= q["t"] <= hi and q["d"] >= 600 and not q["bad"] and q["nm"] <= 3, lambda q: q["t"] is not None and abs(q["nm"] - 3) > .12)
            # south of the chart's own edge the breaks are Baja's, and count the same
            await pg.evaluate("sfcT.maps.pick(null)"); await at(pg, (30.25, -117.3), 9); await pg.wait_for_timeout(1500); await until(pg, "sfcT.maps.settled() && sfcT.maps.breaks().some(l => l.p.some(p => p[0] < 30.1))"); L = await pg.evaluate("sfcT.maps.breaks().map(l => ({ p: l.p, g: l.g }))"); r = await pick({"b": True}); [q.update(nm=nm(q)) for q in r]
            for n, w in (("south_of_the_chart", lambda q: q["a"] < 30.28), ("north_of_its_edge", lambda q: q["a"] > 30.32)): judge(f"near_a_break_{n}", [q for q in r if w(q)], lambda q: q["nm"] <= 3, lambda q: abs(q["nm"] - 3) > .12)
            await at(pg, OFFSHORE, 9)
            await pg.evaluate("sfcT.layers.day(2)"); await pg.wait_for_timeout(300); r = await pick({"t": [lo, hi]}); judge("past_day_temperature", r, lambda q: lo <= q["t"] <= hi, lambda q: q["t"] is not None, both=False)
            await pg.evaluate("sfcT.maps.pick(null)"); await pg.evaluate("sfcT.maps.redraw()"); await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled()"); r = await pg.evaluate("sfcT.maps.matched()"); check("match_cleared_the_color_is_back", not any(q["gray"] for q in r), len(r)); await close(ctx, pg, "match")
        async def match_quick():   # a drag isn't held up: a new tile's picks are worked out in blocks first, and every pixel follows by itself, with and without a bottom picture
            for pic in ("mid", None):
                ctx, pg = await page(pic=pic); await at(pg, OFFSHORE, 10); T = [round(await pg.evaluate("sfcT.maps.matched().map(q => q.t).sort((a, b) => a - b)[%s]" % i), 1) for i in (80, 160)]; await pg.evaluate("t => sfcT.maps.pick({ t })", T); await pg.wait_for_timeout(200); await until(pg, "sfcT.maps.settled()")
                n = await pg.evaluate("() => { const M = sfcT.map; M.setView(M.unproject(M.project(M.getCenter()).add([380, 0])), M.getZoom(), { animate: false }); return sfcT.maps.quick(); }"); check(f"a_new_tile_is_quick_first_{pic}", n[0] > 0 and n[1] > 0, n)
                await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled()"); n = await pg.evaluate("sfcT.maps.quick()"); r = await pg.evaluate("sfcT.maps.matched()"); bad = [q for q in r if q["t"] is not None and (q["gray"] == (T[0] <= q["t"] <= T[1]))]; check(f"then_every_pixel_is_done_{pic}", n[0] == 0 and len(r) > 150 and not bad, [n, len(r), bad[:3]]); await close(ctx, pg, f"match_quick_{pic}")
        async def match_goto():   # while Go To runs, the card and the panel stay clear of its numbers and buttons, and a tap on Close only closes (GPT's review of Dec 26, 2026)
            GPS = "(() => { let ok = null, last = null; const g = { watchPosition(a) { ok = a; if (last) setTimeout(() => ok && ok(last)); return 7; }, clearWatch() { ok = null; }, getCurrentPosition(a) { if (last) setTimeout(() => a(last)); } }; Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g }); window.__fix = (lat, lon) => { last = { coords: { latitude: lat, longitude: lon, accuracy: 6, speed: 5, heading: 170 }, timestamp: Date.now() }; if (ok) ok(last); }; })()"
            HIT = "s => { const e = typeof s === 'string' ? document.querySelector(s) : s, b = e && e.getBoundingClientRect(); if (!b || !b.width || getComputedStyle(e).visibility === 'hidden') return null; const h = document.elementFromPoint((b.left + b.right) / 2, (b.top + b.bottom) / 2); return !!h && (e === h || e.contains(h)); }"
            for vp in ((390, 844), (320, 568), (844, 390), (568, 320)):
                for dash in (False, True):
                    n = f"{vp[0]}x{vp[1]}{'_big' if dash else ''}"; ctx, pg = await page(vp=vp, init=GPS, state={"navDash": dash, "port": 2}); await at(pg, (32.71, -118.77), 11); await pg.evaluate("sfcT.maps.pick({ t: [60, 70], d: [120, 4500], b: true, c: ['blue', 'mix', 'green'] })")
                    await pg.evaluate("__fix(32.71, -118.77)"); await pg.evaluate("sfcT.short.tap(32.73, -118.77)"); await pg.wait_for_timeout(500); await pg.click('#goIt'); await pg.wait_for_timeout(300); await pg.evaluate("__fix(32.71, -118.77)"); await pg.wait_for_timeout(600); await pg.evaluate("document.querySelector('#toast').hidden = true")
                    await pg.screenshot(path=f"{OUT}/match-goto-{n}.png"); nav = "document.body.classList.contains('navigating') && !document.querySelector('#navbar').hidden"; check(f"goto_runs_{n}", await pg.evaluate(nav))
                    BTN = f"() => {{ const hit = {HIT}; return Object.fromEntries(['#btnLayers', '#navEnd', '#navDashBtn', '#ndAct button', '#btnTemps', '#mqCard .mqx', '#mqCard .mqe'].map(s => [s, hit(s)])); }}"; r = await pg.evaluate(BTN); check(f"goto_the_card_covers_no_button_{n}", False not in r.values() and (dash or r["#btnLayers"]), r)
                    await pg.evaluate("sfcT.maps.pick({ t: [40, 41], b: true })"); await until(pg, "document.querySelector('#mqCard i').textContent.includes('No water here matches')"); await pg.wait_for_timeout(100)
                    await still_boxes(pg, "#mqCard", "#navbar")
                    r2 = await pg.evaluate(BTN); check(f"goto_nor_with_something_to_say_{n}", False not in r2.values(), r2); await pg.screenshot(path=f"{OUT}/match-goto-none-{n}.png")
                    await pg.evaluate("sfcT.maps.pick({ t: [60, 70], d: [120, 4500], b: true, c: ['blue', 'mix', 'green'] })")
                    if dash: await pg.evaluate("document.querySelector('#navDashBtn').click()"); await pg.wait_for_timeout(300)
                    await pg.click('#btnLayers'); await pg.evaluate("document.querySelector('#mqOpen').scrollIntoView()"); await pg.click('#mqOpen')
                    if dash: await pg.evaluate("document.querySelector('#navDashBtn').click()")
                    await pg.wait_for_timeout(400)
                    await still_boxes(pg, "#mqP", "#navbar")
                    await pg.screenshot(path=f"{OUT}/match-goto-panel-{n}.png")
                    r = await pg.evaluate(f"() => {{ const hit = {HIT}, P = document.querySelector('#mqP'), p = P.getBoundingClientRect(), v = document.querySelector('#navbar').getBoundingClientRect(), out = {{ apart: p.top >= v.bottom - 1 || p.left >= v.right - 1, tall: p.height, wide: p.width, in: p.top >= 0 && p.bottom <= innerHeight + 1 && p.right <= innerWidth && P.scrollWidth <= P.clientWidth }}; const no = []; for (const e of P.querySelectorAll('button')) {{ if (!e.closest('.ophead')) e.scrollIntoView({{ block: 'center' }}); if (!hit(e)) no.push(e.className + e.textContent); }} P.scrollTop = 0; return {{ ...out, no }}; }}")
                    check(f"goto_the_panel_stays_clear_{n}", r["apart"] and r["in"] and r["tall"] >= 90 and r["wide"] >= 280, r); check(f"goto_all_of_the_panel_in_reach_{n}", not r["no"], r["no"])
                    x = await pg.evaluate("(() => { const b = document.querySelector('#mqP .opx').getBoundingClientRect(); return [(b.left + b.right) / 2, (b.top + b.bottom) / 2]; })()"); await pg.touchscreen.tap(*x); await pg.wait_for_timeout(300)
                    r = await pg.evaluate(f"[document.querySelector('#mqP').hidden, !!document.querySelector('#navAsk:not([hidden])'), {nav}, document.body.classList.contains('navdash')]"); check(f"goto_close_only_closes_{n}", r == [True, False, True, dash], r); await close(ctx, pg, f"match_goto_{n}")
        async def match_drift():   # with a drift on (0.36.94), the button that brings its card back and the picks' card never share a place, on the map or in Go To
            GPS = "(() => { let ok = null, last = null; const g = { watchPosition(a) { ok = a; if (last) setTimeout(() => ok && ok(last)); return 7; }, clearWatch() { ok = null; }, getCurrentPosition(a) { if (last) setTimeout(() => a(last)); } }; Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g }); window.__fix = (lat, lon) => { last = { coords: { latitude: lat, longitude: lon, accuracy: 6, speed: .3, heading: 180 }, timestamp: Date.now() }; if (ok) ok(last); }; })();"
            for vp in ((320, 568), (375, 667), (390, 844), (430, 932), (844, 390)):
                n = f"{vp[0]}x{vp[1]}"; ctx, pg = await page(vp=vp, init=GPS, state={"port": 2}); await at(pg, (33.44, -117.72), 11); await pg.evaluate("() => { sfcT.drift.set({ cur: { u: 0, v: -.3, sp: .3 }, wind: { kn: 5, dir: 270 } }); sfcT.short.tap(33.44, -117.72); }"); await until(pg, "document.querySelector('#driftIt')")
                await pg.evaluate("document.querySelector('#driftIt').click()"); await until(pg, "document.querySelector('[data-dp=go-live]')"); await pg.evaluate("() => { document.querySelector('[data-dp=go-live]').click(); __fix(33.44, -117.72); document.querySelector('#readout .x').click(); }")
                for go in (False, True):
                    if go: await pg.evaluate("() => { sfcT.maps.pick(null); sfcT.short.tap(33.2, -117.8); document.querySelector('#goIt').click(); }")
                    await pg.evaluate("sfcT.maps.pick({ t: [60, 64.5], d: [600, 3600], b: true, c: ['blue', 'mix'] })")
                    await pg.wait_for_timeout(700)
                    await still_boxes(pg, "#mqCard", "#driftBack")
                    r = await pg.evaluate("() => ['#mqCard', '#driftBack'].map(q => { const e = document.querySelector(q), b = e.getBoundingClientRect(); return e.getClientRects().length ? [b.left, b.top, b.right, b.bottom].map(Math.round) : null; })")
                    a, b = r; check(f"the_picks_leave_the_drift_its_button_{n}{'_goto' if go else ''}", bool(a and b) and (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]) and a[2] - a[0] >= 150 and a[2] <= vp[0], r)
                await close(ctx, pg, f"match_drift_{n}")
        async def match_banks():   # zoomed far out the depths are the rough chart's, NOAA's own: where NOAA is wrong nothing fits, also at the banks our sonar tiles have right by now (a tap there says Uncertain until its own tile comes in)
            ctx, pg = await page(); await until(pg, "SFCDepth.banks().length === 7"); shown = 0
            for name, ll in (("osborn", [33.37, -119.05]), ("209", [33.09, -117.87]), ("60_mile", [32.05, -118.25])):
                await at(pg, ll, 8); await pg.evaluate("q => sfcT.maps.pick(q)", {"d": [10, 9000]}); await pg.wait_for_timeout(300); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(200)
                r = await pg.evaluate("""() => { const D = SFCDepth, has = (l, q) => l.some(b => q.a > b[0] && q.a < b[2] && q.o > b[1] && q.o < b[3]); return sfcT.maps.matched(5).map(q => ({ ...q, noaa: has(D.NOAA_DOUBT, q), now: has(D.DOUBT, q) })); }""")
                bad = [q for q in r if q["noaa"]]; shown += sum(1 for q in bad if not q["now"]); check(f"match_far_out_none_where_noaa_is_wrong_{name}", not [q for q in bad if q["m"]] and sum(1 for q in r if q["m"]) > 100, [len(r), len(bad), [q for q in bad if q["m"]][:2]])
            check("match_far_out_looked_at_our_sonar_banks", shown > 5, shown)
            # the list of uncertain places changes with nothing else: the water is worked out again
            await at(pg, OFFSHORE, 10); await pg.evaluate("sfcT.maps.pick({ d: [10, 9000] })"); await until(pg, "sfcT.maps.settled()"); await pg.wait_for_timeout(300); n = "sfcT.maps.matched(5).filter(q => q.m).length"; was = await pg.evaluate(n)
            await pg.evaluate("b => { for (const l of [SFCDepth.DOUBT, SFCDepth.NOAA_DOUBT]) l.push(b); dispatchEvent(new Event('sfc-doubt')); }", [30, -122, 35, -115]); await pg.wait_for_timeout(700); await until(pg, "sfcT.maps.settled()"); now = await pg.evaluate(n)
            check("match_follows_the_list_of_uncertain_places", was > 100 and now == 0, [was, now]); await close(ctx, pg, "match_banks")
        async def match_panel():   # its row in Layers, its panel and the card on the map
            ctx, pg = await page()
            async def off(r): f = await r.fetch(); await r.fulfill(response=f, body=re.sub(r"\bmatch: ?(true|!0),", "match:false,", await f.text(), count=1))
            await pg.route("**/app.js", off); await pg.reload(); await until(pg, "document.body.dataset.ready === '1' && !!window.sfcT"); check("nothing_of_it_while_its_off", await pg.evaluate("!document.querySelector('#mqOpen, #mqCard, #mqP')")); await close(ctx, pg, "match_off")
            for vp in ((390, 844), (320, 568), (844, 390)):
                n = f"{vp[0]}x{vp[1]}"; ctx, pg = await page(vp=vp, files={"app": gappy}); await at(pg, OFFSHORE, 9); await pg.evaluate("sfcT.maps.pick(null)"); card = "document.querySelector('#mqCard')"
                check(f"no_card_with_nothing_picked_{n}", await pg.evaluate(card + ".hidden")); await pg.click('#btnLayers'); await pg.click('#mqOpen')
                await pg.wait_for_timeout(200)
                await still_boxes(pg, "#mqP")
                async def slide(k, i, v): await pg.evaluate("([k, i, v]) => { const e = document.querySelectorAll(`#mqP input[data-k=\"${k}\"]`)[i]; e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", [k, i, v]); await pg.wait_for_timeout(300)
                r = await pg.evaluate("() => { const p = document.querySelector('#mqP'), b = p.getBoundingClientRect(); return { in: b.top >= 40 && b.left >= 0 && b.right <= innerWidth && p.scrollWidth <= p.clientWidth, small: [...p.querySelectorAll('button')].filter(e => { const q = e.getBoundingClientRect(); return q.height < 44 || q.width < 44 || e.scrollWidth > e.clientWidth + 1; }).map(e => e.textContent), layers: document.querySelector('#optPanel').hidden }; }"); check(f"the_panel_fits_{n}", r["in"] and not r["small"] and r["layers"], r)
                await slide('t', 0, 60); await slide('t', 1, 64.5); await slide('d', 0, 6); await pg.click('#mqNear'); await pg.click('#mqP [data-c=blue]'); await pg.click('#mqP [data-c=mix]'); await pg.wait_for_timeout(400)
                q = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.state')).mq"); check(f"the_picks_are_kept_{n}", q == {"t": [60, 64.5], "d": [600, 100000], "b": True, "c": ["blue", "mix"]}, q)
                t = (await pg.evaluate(card + ".querySelector('span').textContent")).replace("\u00a0", " "); check(f"the_card_lists_them_{n}", t == "60 to 64.5°F · Deeper than 600 ft · Within 3 nm of a break · Clear blue or blue-green", t)
                w = await pg.evaluate(card + ".textContent + document.querySelector('#mqP').textContent"); check(f"it_never_says_fish_or_go_{n}", not re.search(r"\b(fish|bite|best|go|safe)\b", w, re.I), w)
                await slide('t', 0, 70); r = await pg.evaluate("[...document.querySelectorAll('#mqP input[data-k=t]')].map(e => +e.value)"); check(f"the_ends_dont_cross_{n}", r[0] <= r[1], r)
                await slide('t', 0, 50); await slide('t', 1, 50); await pg.click('#mqP .opx'); await until(pg, card + ".querySelector('i').textContent.startsWith('No water here matches')"); check(f"says_when_nothing_matches_{n}", (await pg.evaluate("sfcT.maps.count()"))["yes"] == 0)
                await slide('t', 1, 80); check(f"both_ends_out_is_any_{n}", not (await pg.evaluate("JSON.parse(localStorage.getItem('sfc.state')).mq")).get("t"))
                r = await pg.evaluate("() => { const c = document.querySelector('#mqCard').getBoundingClientRect(), hit = [...document.querySelectorAll('#tools button, #lowLeft, #views, #stamp, #brandHome')].filter(e => { const b = e.getBoundingClientRect(); return b.width && b.left < c.right - 1 && b.right > c.left + 1 && b.top < c.bottom - 1 && b.bottom > c.top + 1; }).map(e => e.id); return [hit, c.right <= innerWidth, c.height]; }"); check(f"the_card_covers_no_control_{n}", not r[0] and r[1], r)
                await pg.evaluate("sfcT.maps.pick({ t: [40, 99] })"); await at(pg, HOLE, 11); await until(pg, card + ".querySelector('i').textContent.includes('no reading')"); check(f"says_where_there_is_no_reading_{n}", True)
                await pg.click('#mqCard .mqx'); await pg.wait_for_timeout(200); check(f"clear_takes_it_all_off_{n}", await pg.evaluate(card + ".hidden && JSON.parse(localStorage.getItem('sfc.state')).mq === null && document.activeElement.id === 'btnLayers'"))
                await pg.evaluate("sfcT.maps.pick({ b: true })"); await pg.click('#mqCard .mqe'); await pg.keyboard.press('Escape'); check(f"escape_closes_the_panel_{n}", await pg.evaluate("document.querySelector('#mqP').hidden")); await close(ctx, pg, f"match_panel_{n}")
            # a Quick view is a whole look of its own: the last one's range, and any pick, go with it
            ctx, pg = await page(targets=True); await at(pg, OFFSHORE, 9); view = "k => { document.querySelector(`#presets [data-preset=${k}]`).click(); return [sfcT.map && JSON.parse(localStorage.getItem('sfc.state')).mq, document.querySelector('#mqCard').hidden]; }"
            await pg.evaluate("sfcT.maps.pick({ d: [600, 3600] })"); a, b, c = [await pg.evaluate(view, k) for k in ("bluefin", "yellowfin", "offshore")]; T = lambda r: (r[0] or {}).get("t")
            check("a_quick_view_brings_its_own_range_alone", T(a) == [58, 68] and list(a[0]) == ["t"] and not a[1] and T(b) and T(b) != T(a) and list(b[0]) == ["t"], [a, b]); check("a_view_with_no_range_clears_the_last_ones", c == [None, True], c); await close(ctx, pg, "match_views")
            ctx, pg = await page(state={"tBand": True, "tMin": 61, "tMax": 65}); await pg.evaluate("document.querySelector('#mqOpen') || sfcT.maps.pick(null)"); q = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.state')).mq"); t = await pg.evaluate("document.querySelector('#mqCard span').textContent"); check("the_old_highlight_is_a_pick_now", "61" in t and "65" in t, [q, t]); await close(ctx, pg, "match_old")
        async def credits():   # the credit line is measured again only when something about it changed: each measure lays the whole page out
            ctx, pg = await page(); await at(pg, OFFSHORE, 9); fits = "(() => { const e = document.querySelector('#crSrc'); return [e.textContent, e.clientWidth > 0 && e.scrollWidth <= e.clientWidth]; })()"
            await pg.evaluate("() => { window.__n = 0; new MutationObserver(m => { __n += m.length; }).observe(document.querySelector('#crSrc'), { childList: true, characterData: true, subtree: true }); }"); a = await pg.evaluate(fits)
            for z in (10, 9, 10, 9): await at(pg, OFFSHORE, z)
            n = await pg.evaluate("__n"); check("credits_arent_measured_again_for_nothing", n == 0 and a[1], [n, a])
            await pg.set_viewport_size({"width": 320, "height": 640}); await pg.wait_for_timeout(500)
            await still_boxes(pg, "#crSrc")
            b_ = await pg.evaluate(fits); check("credits_fit_a_narrower_screen", b_[1] and len(b_[0]) <= len(a[0]), [a, b_])
            await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(500)
            await still_boxes(pg, "#crSrc")
            c = await pg.evaluate(fits); check("credits_come_back_on_a_wider_one", c == a, [a, c])
            await pg.evaluate("document.querySelector('[data-mode=wind]').click()")
            await pg.wait_for_timeout(1500)
            await until(pg, "document.querySelector('#modes [data-mode=wind]').classList.contains('on')", timeout=5000)
            await still_boxes(pg, "#crSrc")
            d = await pg.evaluate(fits); check("credits_change_with_the_view", d[1] and d[0] != a[0], [a, d]); await close(ctx, pg, "credits")
        async def looks():
            for l, s in LOOKS.items():
                ctx, pg = await page(state=s, pic="slopes"); await at(pg, OFFSHORE, 9); n = await pg.evaluate("sfcT.maps.pairs().length"); await pg.screenshot(path=f"{OUT}/look-{l}.png")
                check(f"look_{l}", n >= 1, n); await close(ctx, pg, f"look_{l}")
        for f in (lines, math, false_bottom, zooms, sides, smooth, bottom, shore, hidden, blend, fresh, nowork, mislead, agree, pipes, credits, backup, match, match_quick, match_banks, match_panel, match_goto, match_drift, looks):
            if only and f.__name__ not in only.split(','): continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, f"{type(e).__name__}: {str(e)[:300]}")
        await b.close()
    if fails: print("FAILED: " + "; ".join(why))
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)
asyncio.run(main())
