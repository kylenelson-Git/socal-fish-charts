"""Fourth map release (spec: "Less covering the map", "Labels on the map"; approved by Kyle Dec 22, 2026).
What the map writes on itself follows one set of rules: a fixed mark never moves, a label takes a free place beside its mark or waits until
you zoom in, nothing written covers anything else, and each zoom level adds a little.
    python3 tools/run_gate.py --only test_map_labels.py"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
from target_species import enable_targets
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('LABEL_SHOTS', '/tmp/label-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "390": (390, 844), "side": (844, 390), "wide": (1280, 800)}
SEEN = {"san_diego": (32.72, -117.42), "los_angeles": (33.70, -118.35), "dana_point": (33.35, -117.75), "ventura": (34.10, -119.30), "mexico": (32.40, -117.30)}
LOOKS = {"sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
FISH = r"yellowfin|bluefin|yellowtail|rockfish|whitefish|sculpin|bass|dorado|bonito|halibut|sheephead|lingcod|bocaccio"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:1100] if info is not None else ''}", flush=True)
# everything the map writes, the marks that stay put, the controls, and what overlaps what
STATE = """(() => { const W = innerWidth, H = innerHeight, vis = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden' && +getComputedStyle(e).opacity > 0, box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v * 10) / 10); };
  const on = b => b[2] > 0 && b[0] < W && b[3] > 0 && b[1] < H, all = (s, k, t) => [...document.querySelectorAll(s)].filter(vis).map(e => ({ k, t: (t ? t(e) : e.innerText || '').replace(/\\s+/g, ' ').trim(), b: box(e) })).filter(o => on(o.b));
  const words = [...all('.plc.town span', 'town'), ...all('.plc.pier span', 'pier'), ...all('.plc.canyon span', 'canyon'), ...all('.landicon .lmt b', 'port'), ...all('.landicon .lml', 'count', e => e.textContent), ...all('.buoytag', 'temp'), ...all('.borderlbl', 'line'), ...all('.leaflet-tooltip.lbl, .sname .lbl', 'name')];
  const bait = all('.baiticon .bm', 'bait'), boats = [...document.querySelectorAll('.landicon .lm')].filter(vis).map(e => ({ k: 'boat', n: +(e.dataset.n || 1), old: e.classList.contains('old'), t: e.closest('.landicon').title, b: box(e.querySelector('.lmc')) })).filter(o => on(o.b));
  const pins = [...document.querySelectorAll('.leaflet-marks-pane path')].filter(vis).map(e => ({ k: 'pin', b: box(e) })).filter(o => on(o.b));
  const ui = ['#brandHome', '#stamp', '#views', '#recPill', '#tipStrip', '#waterBtns > *', '#difDays', '#wbShelf', '#low', '#readout', '#optPanel', '#navbar', '#navBack', '#routebar', '#anchorBar'].flatMap(s => all(s, 'ui', () => s)).concat(all('#tools button', 'ui', e => e.id));
  const hit = (a, b, m = 1) => a[0] < b[2] - m && b[0] < a[2] - m && a[1] < b[3] - m && b[1] < a[3] - m, over = [], movable = [...words, ...bait];
  for (let i = 0; i < movable.length; i++) { const a = movable[i]; for (let j = i + 1; j < movable.length; j++) { const b = movable[j]; if (hit(a.b, b.b)) over.push([a.k, a.t, b.k, b.t]); }
    for (const o of [...boats, ...pins]) if (hit(a.b, o.b, 2)) over.push([a.k, a.t, o.k, o.t || '']); }
  const under = movable.filter(a => ui.some(u => hit(a.b, u.b))).map(a => [a.k, a.t]);
  const map = sfcT.map, onLine = []; if (map.getZoom() >= 7) for (const a of (sfcT.labels ? sfcT.labels.areas() : [])) for (const r of a) { let p = null; for (let i = 0; i <= r.length; i++) { const c = r[i % r.length], q = map.latLngToContainerPoint([c[0], c[1]]); if (p) { const n = Math.min(400, Math.ceil(Math.hypot(q.x - p.x, q.y - p.y) / 2) || 1); for (let j = 0; j < n; j++) { const x = p.x + (q.x - p.x) * j / n, y = p.y + (q.y - p.y) * j / n; if (x < 0 || y < 0 || x > W || y > H) continue; for (const w of movable) if (x > w.b[0] + 1 && x < w.b[2] - 1 && y > w.b[1] + 1 && y < w.b[3] - 1 && !onLine.some(o => o[1] === w.t)) onLine.push([w.k, w.t]); } } p = q; } }
  return { z: map.getZoom(), words, bait, boats, pins: pins.length, over, under, onLine, off: words.filter(w => w.b[0] < 0 || w.b[2] > W || w.b[1] < 0 || w.b[3] > H).map(w => [w.k, w.t, w.b]), dots: [...document.querySelectorAll('.buoydot')].filter(vis).length }; })()"""

async def until(pg, js, timeout=9000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, files=None, marks=None):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");" + (f"localStorage.setItem('sfc.marks', {json.dumps(json.dumps(marks))});" if marks else ""))
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for name, f in (files or {}).items():
                async def serve(route, _req=None, f=f):
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(f(json.loads(await (await route.fetch()).text()))))
                await pg.route(f"**/data/{name}.json", serve)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body='{"features": []}'))
            if (state or {}).get('preset') == 'rockfish': await enable_targets(pg)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await until(pg, "sfcT.layers.ready() && document.querySelector('.landicon') && document.querySelector('.plc, .buoytag')", timeout=20000); await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(600)
            return ctx, pg, errs
        async def go(pg, at, z, wait=350):
            await pg.evaluate("([a, o, z]) => { sfcT.map.setView([a, o], z, { animate: false }); }", [*at, z]); await pg.wait_for_timeout(wait); return await pg.evaluate(STATE)
        async def shot(pg, n): await pg.screenshot(path=f"{OUT}/{n}.png")
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()

        async def sweep(k):   # nothing written covers anything, at every zoom, over five stretches of coast
            ctx, pg, errs = await page(SIZES[k]); folded = 0
            for place, at in SEEN.items():
                for z in range(7, 14):
                    s = await go(pg, at, z); n = f"{k}_{place}_{z}"; await shot(pg, n)
                    check(f"{n}_nothing_covers_anything", not s["over"], s["over"]); check(f"{n}_nothing_runs_under_the_controls", not s["under"], s["under"]); check(f"{n}_no_words_on_a_protected_areas_line", not s["onLine"], s["onLine"]); check(f"{n}_no_words_cut_by_the_edge", not s["off"], s["off"])
            await close(ctx, f"sweep_{k}", errs)

        async def zooms():   # what each zoom level adds
            ctx, pg, errs = await page(); at = SEEN["san_diego"]; got = {z: await go(pg, at, z) for z in range(7, 13)}; kinds = {z: [w["k"] for w in s["words"]] for z, s in got.items()}; text = {z: [w["t"] for w in s["words"] if w["k"] == "count"] for z, s in got.items()}
            check("7_shows_boats_spots_and_temperatures_only", got[7]["boats"] and got[7]["pins"] and "temp" in kinds[7] and not {"town", "port", "count", "pier", "canyon", "name"} & set(kinds[7]) and not got[7]["bait"], kinds[7])
            check("8_adds_big_towns", {"port", "town"} & set(kinds[8]) and "count" not in kinds[8], kinds[8])
            check("9_adds_counts_as_a_number", text[9] and all(re.search(r"\d|no count", t) for t in text[9]) and not any(re.search(FISH, t) for t in text[9]), text[9])
            check("9_names_the_day_of_an_older_count", any("Wed" in t for t in text[9]), text[9])
            s = await go(pg, SEEN["los_angeles"], 10); c = [w["t"] for w in s["words"] if w["k"] == "count"]; check("10_adds_the_fishs_name", any(re.search(FISH, t) for t in c), c)   # (off San Diego at 10 the land side is past the edge)
            check("10_has_no_small_towns_piers_or_bait", "pier" not in kinds[10] and not got[10]["bait"], kinds[10])
            s = [await go(pg, x, 11) for x in [*SEEN.values(), (32.73, -117.30), (33.42, -117.72)]]; check("11_adds_small_towns_piers_and_bait_boats", any(w["k"] == "pier" for q in s for w in q["words"]) and any(q["bait"] for q in s) and any(w["k"] == "name" for q in s for w in q["words"]), [len(q["bait"]) for q in s])
            small = await pg.evaluate("sfcT.labels.towns().filter(t => t[3] !== 1).map(t => t[0])"); seen10 = [w["t"] for x in SEEN.values() for w in (await go(pg, x, 10))["words"] if w["k"] == "town"]; seen11 = [w["t"] for x in SEEN.values() for w in (await go(pg, x, 11))["words"] if w["k"] == "town"]
            check("small_towns_wait_for_11", not set(small) & set(seen10) and set(small) & set(seen11), [seen10, seen11]); await close(ctx, "zooms", errs)

        async def ports():   # one label for a landing: the town's name with its count under it, on the land side; ones that would touch are one boat
            ctx, pg, errs = await page(); total = await pg.evaluate("sfcT.labels.ports().length")
            s = await go(pg, (33.4, -118.4), 7); check("every_landing_is_counted_in_a_boat", sum(x["n"] for x in s["boats"]) == total, [total, s["boats"]])
            for z in (7, 8, 9, 10):
                s = await go(pg, (33.4, -118.2), z); bs = s["boats"]; check(f"{z}_no_two_boats_touch", not [1 for i, x in enumerate(bs) for y in bs[i + 1:] if ((x["b"][0] - y["b"][0]) ** 2 + (x["b"][1] - y["b"][1]) ** 2) ** .5 < x["b"][2] - x["b"][0]], [x["b"] for x in bs])
            s = await go(pg, SEEN["san_diego"], 9); two = [w["t"] for w in s["words"] if "landings" in w["t"]]; await shot(pg, "two-landings")
            check("two_landings_are_one_boat_with_their_number", any(x["n"] == 2 for x in s["boats"]) and two == ["2 landings"], [s["boats"], two]); check("they_go_by_their_towns_name", any(w["k"] == "port" and w["t"] == "San Diego" for w in s["words"]), [w["t"] for w in s["words"]])
            check("never_a_total_of_fish", not any(re.search(r"\b417\b", w["t"]) for w in s["words"]), [w["t"] for w in s["words"]])
            i = await pg.evaluate("(() => { const e = [...document.querySelectorAll('.landicon')].find(e => e.querySelector('.lm').dataset.n === '2').querySelector('.lmc').getBoundingClientRect(); return [e.left + e.width / 2, e.top + e.height / 2]; })()"); await pg.touchscreen.tap(*i); await pg.wait_for_timeout(1200)
            await until(pg, "sfcT.map.getZoom() > 9 && !sfcT.map._animatingZoom && !sfcT.labels.held()"); await pg.wait_for_timeout(200); s2 = await pg.evaluate(STATE)   # (the labels are drawn when the zoom ends: on a busy machine that can take longer than the wait)
            check("a_tap_on_it_zooms_in_until_they_part", s2["z"] > 9 and len([x for x in s2["boats"] if x["n"] == 1]) >= 2, [s2["z"], s2["boats"]])
            for z in (8, 9):
                bad = []
                for at in SEEN.values():
                    s = await go(pg, at, z)
                    lab = await pg.evaluate("[...document.querySelectorAll('.landicon')].filter(e => e.querySelector('.lmt')).map(e => { const c = e.querySelector('.lmc').getBoundingClientRect(), t = e.querySelector('.lmt').getBoundingClientRect(); return [e.title, c.left, c.top, c.right, t.left, t.bottom]; })")
                    bad += [x[0] for x in lab if not (x[4] >= x[3] - 1 or x[5] <= x[2] + 1)]
                check(f"{z}_a_landings_words_are_on_the_land_side", not bad, bad)
            s = await go(pg, (33.2, -117.6), 10); pair = await pg.evaluate("[...document.querySelectorAll('.landicon .lmt')].map(e => [...e.children].map(c => c.getBoundingClientRect().top))"); check("the_count_is_under_the_name", any(len(x) == 2 and x[1] > x[0] for x in pair), pair)
            i = await pg.evaluate("(() => { const e = [...document.querySelectorAll('.landicon .lml')].map(e => e.getBoundingClientRect()).find(r => r.left > 0 && r.right < innerWidth && r.top > 160 && r.bottom < 600); return [e.left + e.width / 2, e.top + e.height / 2]; })()"); await pg.touchscreen.tap(*i); await pg.wait_for_timeout(700); check("a_tap_on_a_count_opens_the_landing", await pg.evaluate("!document.querySelector('#landCard').hidden"))
            await close(ctx, "ports", errs)

        async def first():   # what is never hidden, and who goes first
            for k in ("320", "390", "side"):
                ctx, pg, errs = await page(SIZES[k]); miss, low = [], []   # (low: a name drawn lower than the place kept for it)
                for z in range(8, 12):
                    for at in ((32.55, -117.45), (32.50, -117.30), (32.45, -117.7)):
                        s = await go(pg, at, z)
                        if not [w for w in s["words"] if w["k"] == "line"]: miss.append([z, at])
                        low += await pg.evaluate("[...document.querySelectorAll('.borderlbl')].map(e => Math.round(e.getBoundingClientRect().top - e.parentNode.getBoundingClientRect().top)).filter(d => d)")
                check(f"{k}_the_mexico_lines_name_shows_wherever_the_line_does", not miss, miss); check(f"{k}_and_sits_where_its_place_was_kept", not low, low[:4]); await close(ctx, f"first_{k}", errs)
            mk = [{"id": f"m{i}", "name": f"Kelp corner {i}", "lat": 32.72 + i * .05, "lon": -117.30 - i * .06, "type": "hazard" if i == 1 else "pin", "t": 1} for i in range(4)]
            ctx, pg, errs = await page(marks=mk)
            for z in (8, 9, 10, 11, 12):
                s = await go(pg, (32.8, -117.38), z, 500); m = await pg.evaluate("""(() => { const W = innerWidth, H = innerHeight, r = [...document.querySelectorAll('.mk')].map(e => e.getBoundingClientRect()); const w = [...document.querySelectorAll('.plc span, .landicon .lmt, .buoytag, .borderlbl, .baiticon .bm')].map(e => [e.innerText, e.getBoundingClientRect()]);
                  return [r.length, r.flatMap(a => w.filter(([, b]) => a.left < b.right - 2 && a.right > b.left + 2 && a.top < b.bottom - 2 && a.bottom > b.top + 2).map(x => x[0]))]; })()"""); check(f"{z}_saved_marks_are_never_covered", m[0] == 4 and not m[1], m); check(f"{z}_saved_marks_names_are_never_covered", not [o for o in s["over"] if "Kelp corner" in str(o) and not str(o).count("Kelp corner") == 2 and "pin" not in o and "boat" not in o], s["over"])
            await pg.evaluate("void sfcT.map.fire('click', { latlng: { lat: 32.70, lng: -117.2392 } })"); await pg.wait_for_timeout(900); t = await pg.evaluate("""(() => { const p = [...document.querySelectorAll('.leaflet-marks-pane path')].find(e => e.getAttribute('fill') === '#ff3d9a').getBoundingClientRect(); return [...document.querySelectorAll('.plc span, .landicon .lmt, .buoytag, .borderlbl, .baiticon .bm')].filter(e => { const b = e.getBoundingClientRect(); return p.left < b.right - 1 && p.right > b.left + 1 && p.top < b.bottom - 1 && p.bottom > b.top + 1; }).map(e => e.innerText); })()"""); await shot(pg, "tapped"); check("a_tapped_spot_is_never_covered", not t, t); await close(ctx, "marks", errs)
            # a temperature with no room leaves a small mark that still opens it
            ctx, pg, errs = await page(); got = None
            for z in (7, 8):
                for at in SEEN.values():
                    s = await go(pg, at, z); a = await pg.evaluate("sfcT.labels.temps().filter(b => { const q = sfcT.map.latLngToContainerPoint(b); return q.x > 20 && q.x < innerWidth - 60 && q.y > 170 && q.y < innerHeight - 120; }).length"); t = len([w for w in s["words"] if w["k"] == "temp" and 20 < (w["b"][0] + w["b"][2]) / 2 < 330 and 170 < w["b"][1] < 700])
                    if s["dots"] and not got: got = await pg.evaluate("(() => { const e = [...document.querySelectorAll('.buoydot')].map(e => e.getBoundingClientRect()).find(r => r.width && r.left > 10 && r.right < innerWidth - 60 && r.top > 170 && r.bottom < innerHeight - 130 && (document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) || {}).closest('.buoyd')); return e && [e.left + e.width / 2, e.top + e.height / 2]; })()"); 
                    if got: break
                if got: break
            check("a_folded_temperature_leaves_a_mark", bool(got))
            if got: await pg.touchscreen.tap(*got); await pg.wait_for_timeout(700); check("and_a_tap_on_it_opens_the_buoy", await pg.evaluate("!document.querySelector('#readout').hidden && /buoy|°/i.test(document.querySelector('#readout').innerText)"))
            await close(ctx, "folded", errs)

        async def dots():   # a spot's dot is smaller from far out, and a finger beside it still opens it
            ctx, pg, errs = await page(); s = {}
            for z in (7, 9, 10): await go(pg, SEEN["san_diego"], z); s[z] = await pg.evaluate("Math.max(...[...document.querySelectorAll('.leaflet-marks-pane path')].map(e => e.getBoundingClientRect().width))")
            check("dots_are_smaller_from_far_out", s[7] < s[9] < s[10], s); await go(pg, SEEN["san_diego"], 8)
            i = await pg.evaluate("(() => { const all = [...document.querySelectorAll('.leaflet-marks-pane path')].map(e => { const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }); return all.find(p => p[0] > 30 && p[0] < innerWidth - 80 && p[1] > 200 && p[1] < 700 && all.every(q => q === p || Math.hypot(p[0] - q[0], p[1] - q[1]) > 30)); })()")
            await pg.touchscreen.tap(i[0] + 9, i[1]); await pg.wait_for_timeout(800); t = await pg.evaluate("[document.querySelector('#readout').hidden, (document.querySelector('#rdName') || {}).innerText]"); check("a_finger_beside_a_dot_opens_it", not t[0] and "°" not in t[1], t); await close(ctx, "dots", errs)

        async def keys():   # a landing and a buoy can be reached and opened with a keyboard, and keep their place when the marks are drawn again
            ctx, pg, errs = await page(); await go(pg, SEEN["san_diego"], 10); r = await pg.evaluate("[...document.querySelectorAll('.landicon, .buoyd')].map(e => [e.title, e.tabIndex, e.getAttribute('role')])"); check("landings_and_buoys_are_buttons_for_a_keyboard", r and all(x[2] == "button" for x in r) and sum(x[1] == 0 for x in r) >= 3 and any(x[1] == 0 and "Point Loma" in x[0] for x in r), r)   # (those past the edge are skipped: see second)
            await pg.evaluate("[...document.querySelectorAll('.landicon')].find(e => /Point Loma/.test(e.title)).focus()"); await go(pg, SEEN["san_diego"], 11); t = await pg.evaluate("document.activeElement.title || document.activeElement.tagName"); check("the_keyboards_place_is_kept_when_the_marks_are_drawn_again", "Point Loma" in t, t)
            await pg.keyboard.press("Enter"); await pg.wait_for_timeout(700); check("enter_opens_the_landing", await pg.evaluate("!document.querySelector('#landCard').hidden"))
            await pg.evaluate("document.querySelector('#landCard [data-lx]').click()"); await pg.evaluate("[...document.querySelectorAll('.landicon')].find(e => /Point Loma/.test(e.title)).focus()"); await pg.keyboard.press("Tab"); await pg.keyboard.press("Shift+Tab"); await pg.wait_for_timeout(200); r = await pg.evaluate("(() => { const e = document.activeElement, c = e.querySelector('.lmc, .buoytag, .buoydot'), s = c && getComputedStyle(c); return [e.title, s && s.outlineStyle, s && s.outlineWidth]; })()"); check("the_keyboards_mark_has_a_ring_you_can_see", r[1] == "solid" and float((r[2] or "0px")[:-2]) >= 2, r)
            await pg.keyboard.press("Space"); await pg.wait_for_timeout(700); check("space_opens_it_too", await pg.evaluate("!document.querySelector('#landCard').hidden || !document.querySelector('#readout').hidden")); await close(ctx, "keys", errs)

        # ---- the fresh review's faults (Dec 23): each check here failed before its fix
        async def fingers(pg):
            cdp = await pg.context.new_cdp_session(pg)
            return lambda t, *p: cdp.send('Input.dispatchTouchEvent', {'type': t, 'touchPoints': [{'x': q[0], 'y': q[1], 'id': q[2] if len(q) > 2 else i} for i, q in enumerate(p)]})
        MID = "(sel) => { const e = [...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, e]; }).find(([x, y, e]) => x > 60 && x < innerWidth - 90 && y > 190 && y < innerHeight - 330 && e.contains(document.elementFromPoint(x, y))); return e && e.slice(0, 2); }"
        PANE, SHUT = "sfcT.map._getMapPanePos().y", "(() => { for (const s of ['#landCard', '#readout', '#baitCard']) document.querySelector(s).hidden = true; })()"
        async def drags():   # a drag that starts on a mark moves the map all the way, and the next tap counts
            ctx, pg, errs = await page(); ts = await fingers(pg); got, taps, n = [], [], 0
            for sel in (".landicon .lmc", ".landicon .lml", ".buoytag"):
                for at, z in (((33.30, -117.60), 10), ((32.95, -117.42), 9)):
                    await go(pg, at, z, 500); q = await pg.evaluate(MID, sel)
                    if not q: continue
                    c = await pg.evaluate(PANE); await ts('touchStart', q)
                    for i in range(1, 11): await ts('touchMove', (q[0], q[1] + i * 12)); await pg.wait_for_timeout(16)
                    await pg.wait_for_timeout(120); await ts('touchEnd'); await pg.wait_for_timeout(400); n += 1
                    got.append([sel, z, round(await pg.evaluate(PANE) - c), await pg.evaluate("!!sfcT.map.dragging._draggable._moving")]); await pg.evaluate(SHUT)
                    q = await pg.evaluate(MID, ".landicon .lmc")
                    if q: await ts('touchStart', q); await pg.wait_for_timeout(60); await ts('touchEnd'); await pg.wait_for_timeout(600); taps.append(await pg.evaluate("!document.querySelector('#landCard').hidden")); await pg.evaluate(SHUT)
            check("a_drag_from_a_mark_moves_the_map_all_the_way", n >= 4 and all(g[2] >= 100 and not g[3] for g in got), got); check("a_tap_right_after_that_drag_opens_the_landing", taps and all(taps), taps)
            await go(pg, (33.30, -117.60), 10, 500); same = await pg.evaluate("(() => { const a = [...document.querySelectorAll('.landicon')]; sfcT.map.panBy([0, 6], { animate: false }); return a; })().length"); keep = await pg.evaluate("new Promise(done => { const a = [...document.querySelectorAll('.landicon')]; sfcT.map.panBy([0, 6], { animate: false }); setTimeout(() => done(a.filter(e => e.isConnected).length / a.length), 300); })"); check("marks_that_did_not_change_are_not_built_again", keep > .7, [same, keep]); await close(ctx, "drags", errs)

        async def leaving():   # an opened landing never pulls the map back
            ctx, pg, errs = await page(); ts = await fingers(pg); await go(pg, (33.30, -117.60), 10, 500); q = await pg.evaluate(MID, ".landicon .lmc"); await pg.touchscreen.tap(*q); await pg.wait_for_timeout(600); opened = await pg.evaluate("!document.querySelector('#landCard').hidden")
            await pg.evaluate("document.querySelector('#landCard [data-lx]').click()"); await pg.wait_for_timeout(300); off = []
            for _ in range(4):
                await ts('touchStart', (120, 260))
                for i in range(1, 16): await ts('touchMove', (120, 260 + i * 20)); await pg.wait_for_timeout(12)
                await ts('touchEnd'); a = await pg.evaluate(PANE); await pg.wait_for_timeout(900); off.append(round(await pg.evaluate(PANE) - a))
            check("the_map_stays_where_it_was_put_after_a_landing_was_opened", opened and all(o >= -5 for o in off), [opened, off])
            await pg.evaluate("sfcT.map.setView([34.0, -119.5], 10, { animate: false }); 0"); await pg.wait_for_timeout(700); c = await pg.evaluate("[sfcT.map.getCenter().lat, sfcT.map.getCenter().lng]"); check("and_after_a_jump_to_another_place", abs(c[0] - 34.0) < .01 and abs(c[1] + 119.5) < .01, c); await close(ctx, "leaving", errs)

        async def refresh():   # new data reaches the marks already on the map
            ctx, pg, errs = await page(); bg = next(x for x in json.load(__import__('urllib.request').request.urlopen(BASE + "data/bait.json"))["barges"] if "San Diego" in x["name"]); await go(pg, (bg["lat"], bg["lon"]), 13, 500)
            async def new(route):
                d = json.loads(await (await route.fetch()).text())
                for x in d["barges"]: x["bait"] = ["9-10 inch Testfish"]
                await route.fulfill(status=200, content_type='application/json', body=json.dumps(d))
            await pg.route("**/data/bait.json*", new); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(3500)
            await pg.evaluate(f"[...document.querySelectorAll('.baiticon')].find(e => e.title === {json.dumps(bg['name'])}).click()"); await pg.wait_for_timeout(500); t = await pg.evaluate("document.querySelector('#baitCard').innerText"); check("a_bait_boats_card_shows_the_newest_report", "Testfish" in t, t[:200]); await close(ctx, "refresh", errs)

        async def broken():   # one bad record never takes the other labels with it
            def bad_bait(d): d["barges"] = [{"name": "No place"}, {"name": "Text", "lat": "x", "lon": None}, *d["barges"]]; return d
            def no_lists(d): d.pop("piers", None); d.pop("towns", None); return d
            def null_town(d): d['towns'] = [None, *d['towns']]; d['piers'] = [None, *d['piers']]; return d
            for nm, files in (("a_bait_boat_with_no_position", {"bait": bad_bait}), ("no_towns_or_piers", {"places": no_lists}), ("no_town_in_a_row", {"places": null_town})):
                ctx, pg, errs = await page(files=files); s = await go(pg, (32.74, -117.28), 12, 700); kinds = {w["k"] for w in s["words"]}; await go(pg, SEEN["san_diego"], 9); l = {w["k"] for w in (await pg.evaluate(STATE))["words"]}
                check(f"{nm}_leaves_the_rest", {"name", "port"} <= kinds and {"line", "temp", "port"} <= l and (nm[0] == "n" or s["bait"]), [sorted(kinds), sorted(l), s["bait"]]); await close(ctx, nm, errs)

        async def route():   # a route point goes where the finger went
            ctx, pg, errs = await page(); await go(pg, (32.9, -117.9), 8, 500)
            i = await pg.evaluate("(() => { const all = [...document.querySelectorAll('.leaflet-marks-pane path')].map(e => { const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; }); return all.find(p => p[0] > 40 && p[0] < innerWidth - 90 && p[1] > 220 && p[1] < 600 && all.every(q => q === p || Math.hypot(p[0] - q[0], p[1] - q[1]) > 34)); })()")
            await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(400); want = await pg.evaluate("([x, y]) => { const p = sfcT.map.containerPointToLatLng([x + 10, y]); return [p.lat, p.lng]; }", i); await pg.touchscreen.tap(i[0] + 10, i[1]); await pg.wait_for_timeout(500)
            got = await pg.evaluate("sfcT.labels.route()"); check("a_route_point_beside_a_spot_stays_where_it_was_tapped", got and abs(got[-1][0] - want[0]) < .004 and abs(got[-1][1] - want[1]) < .004, [got, want]); await close(ctx, "route", errs)

        async def reach():   # 44 points for a finger on every mark, and a landing wins inside its own circle
            ctx, pg, errs = await page(); small = []
            HIT = """(sel) => [...document.querySelectorAll(sel)].map(e => { const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; let w = e.offsetWidth, h = e.offsetHeight; for (const p of ['::before', '::after']) { const c = getComputedStyle(e, p); if (c.content !== 'none' && c.position === 'absolute' && c.pointerEvents !== 'none') { w = Math.max(w, parseFloat(c.width)); h = Math.max(h, parseFloat(c.height)); } } return [sel, Math.round(w), Math.round(h)]; }).filter(x => x[1] < 44 || x[2] < 44)"""
            for z in (7, 9, 10, 12):
                await go(pg, (32.70, -117.24) if z == 12 else SEEN["los_angeles"], z, 400)
                for sel in (".landicon .lmc", ".buoydot", ".buoytag", ".baiticon .bm"): small += [[z, *x] for x in (await pg.evaluate(HIT, sel))[:2]]
            check("every_mark_has_44_points_for_a_finger", not small, small[:8]); wrong = []
            for z in (7, 8):
                await go(pg, (33.2, -117.6), z, 400); q = await pg.evaluate("(() => { const r = [...document.querySelectorAll('.landicon')].find(e => /Oceanside/.test(e.title)).querySelector('.lmc').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
                await pg.touchscreen.tap(*q); await pg.wait_for_timeout(700)
                if await pg.evaluate("document.querySelector('#landCard').hidden"): wrong.append(z)
                await pg.evaluate(SHUT)
            check("a_tap_in_the_middle_of_a_landing_opens_the_landing", not wrong, wrong)
            for nm, ll, z in (("mission_bay", (32.762, -117.2383), 11), ("dana_point", (33.45825, -117.6907), 11), ("san_diego", (32.69532, -117.23837), 11), ("dana_point", (33.45825, -117.6907), 13), ("mission_bay", (32.762, -117.2383), 13)):
                await go(pg, ll, z, 400); n = await pg.evaluate("(() => { const at = (e, r = 24) => { const b = e.getBoundingClientRect(); return Math.hypot(b.left + b.width / 2 - innerWidth / 2, b.top + b.height / 2 - innerHeight / 2) < r; }; return [[...document.querySelectorAll('.baiticon .bm')].some(e => at(e, 4)), [...document.querySelectorAll('.landicon .lmc')].filter(e => at(e, 16)).length]; })()"); ok = n[0]
                if not ok and n[1]:   # the bait boat lies inside the landing's own circle: the landing's card leads to it
                    await pg.evaluate("(() => { const e = [...document.querySelectorAll('.landicon')].map(e => [e, e.querySelector('.lmc').getBoundingClientRect()]).sort((a, b) => Math.hypot(a[1].left - innerWidth / 2, a[1].top - innerHeight / 2) - Math.hypot(b[1].left - innerWidth / 2, b[1].top - innerHeight / 2))[0][0]; e.click(); })()"); await pg.wait_for_timeout(500)
                    if await pg.evaluate("!!document.querySelector('#landCard [data-lbait]')"): await pg.evaluate("document.querySelector('#landCard [data-lbait]').click()"); await pg.wait_for_timeout(400); ok = await pg.evaluate("!document.querySelector('#baitCard').hidden")
                    if z == 11 and nm == "dana_point": await pg.evaluate(SHUT); await pg.evaluate("sfcT.landOpen('dp')"); await pg.wait_for_timeout(400); await shot(pg, "landing-with-bait")
                check(f"{nm}_bait_boat_can_be_opened_at_{z}", ok, n); await pg.evaluate(SHUT)
            await close(ctx, "reach", errs)

        async def water():   # a count stays on its landing's land side at every view of the coast; a merged boat names its landings; a closed spot's word stays on the screen
            ctx, pg, errs = await page(); sea = []
            for z in (8, 9, 10, 11):
                for at in (SEEN["san_diego"], SEEN["mexico"], SEEN["los_angeles"], (33.3, -117.7), (32.8, -117.5)): await go(pg, at, z); sea += [[z, *x] for x in await pg.evaluate("[...document.querySelectorAll('.landicon')].filter(e => e.querySelector('.lml')).map(e => { const a = e.querySelector('.lml').getBoundingClientRect(), b = e.querySelector('.lmc').getBoundingClientRect(); return [e.title, Math.round(a.left + a.width / 2 - b.left - b.width / 2)]; }).filter(x => x[1] < -12)")]
            lost = []
            for z in (8, 9, 10):
                for at in ((33.845, -118.636), (34.129, -119.02), (32.9, -117.62), (33.5, -118.6)): await go(pg, at, z); lost += [[z, x] for x in await pg.evaluate("(() => { const on = r => r.width && r.right > 3 && r.left < innerWidth - 3 && r.bottom > 3 && r.top < innerHeight - 3; return [...document.querySelectorAll('.landicon, .buoyd, .sname')].filter(e => { const l = e.querySelector('.lmt, .buoytag, .lbl'), p = e.getBoundingClientRect(); return l && on(l.getBoundingClientRect()) && !(p.left > -18 && p.left < innerWidth + 18 && p.top > -18 && p.top < innerHeight + 18); }).map(e => e.title || e.innerText); })()")]
            check("no_label_shows_without_its_mark", not lost, lost[:6])
            check("no_count_sits_on_the_sea_side_of_its_landing", not sea, sea[:6]); await go(pg, SEEN["los_angeles"], 8); m = await pg.evaluate("[...document.querySelectorAll('.landicon')].filter(e => +e.querySelector('.lm').dataset.n > 1).map(e => [e.title, (e.querySelector('.lmt b') || {}).innerText])")
            check("a_shared_boats_title_names_every_landing", m and all("Long Beach" in t[0] and "San Pedro" in t[0] for t in m if "Beach" in t[0] or "Pedro" in t[0]), m); await close(ctx, "water", errs)
            ctx, pg, errs = await page((320, 568), state={"preset": "rockfish"}); cut = []; f = await pg.evaluate("sfcT.short.spots().filter(s => s.s === 'Farnsworth').map(s => [s.lat, s.lon])[0]")
            for z in (11, 12):
                s = await go(pg, f, z, 500); cut += [[z, w["t"], w["b"]] for w in s["words"] if "·" in w["t"] and w["k"] == "name" and (w["b"][0] < 0 or w["b"][2] > 320)]
                if not any("Farnsworth ·" in w["t"] for w in s["words"]): cut.append([z, "missing"])
            check("a_closed_spots_word_is_never_cut_by_the_edge", not cut, cut); await close(ctx, "farnsworth", errs)

        async def moving():   # what moves or comes later is made room for: the boat, a route's distances, many saved marks
            ctx, pg, errs = await page(); await go(pg, SEEN["san_diego"], 9, 500); hid = []
            HITS = "(sel) => { const o = [...document.querySelectorAll(sel)].map(e => e.getBoundingClientRect()).map(r => { const x = r.left + r.width / 2, y = r.top + r.height / 2, h = Math.min(r.width, r.height, 24) / 2; return sel === '.boat' ? { left: x - h, right: x + h, top: y - h, bottom: y + h } : r; }); return [...document.querySelectorAll('.landicon .lmt, .buoytag, .borderlbl, .plc span')].filter(e => { const b = e.getBoundingClientRect(); return o.some(a => a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1); }).map(e => e.innerText); }"
            for sel, at in ((".landicon .lmt", SEEN["los_angeles"]), (".buoytag", SEEN["san_diego"])):
                await go(pg, at, 9, 500); q = await pg.evaluate("(sel) => { const r = [...document.querySelectorAll(sel)].map(e => e.getBoundingClientRect()).find(r => r.width && r.left > 5 && r.right < innerWidth - 5 && r.top > 140 && r.bottom < innerHeight - 160), p = sfcT.map.containerPointToLatLng([r.left + r.width / 2, r.top + r.height / 2]); return [p.lat, p.lng]; }", sel)
                await pg.evaluate("([a, o]) => { sfcT.short.boat(a, o + .3); }", q); await pg.wait_for_timeout(500); await pg.evaluate("([a, o]) => { sfcT.short.boat(a, o); }", q); await pg.wait_for_timeout(700); hid += await pg.evaluate(HITS, ".boat")
            check("the_boat_never_covers_a_label", not hid, hid); await close(ctx, "boat", errs)
            many = [{"id": f"m{i}", "name": f"M {i}", "lat": 32.3 + (i % 20) * .06, "lon": -118.3 + (i // 20) * .11, "type": "pin", "t": 1} for i in range(280)]
            ctx, pg, errs = await page(marks=many); await go(pg, SEEN["san_diego"], 9, 700); c = await pg.evaluate("(ms) => { const w = [...document.querySelectorAll('.landicon .lmt, .buoytag, .borderlbl, .plc span')].map(e => [e.innerText, e.getBoundingClientRect()]); return ms.map(m => sfcT.map.latLngToContainerPoint([m.lat, m.lon])).flatMap(p => w.filter(([, b]) => p.x > b.left - 2 && p.x < b.right + 2 && p.y > b.top - 2 && p.y < b.bottom + 2).map(x => x[0])); }", many); check("no_label_covers_one_of_many_saved_marks", not c, c[:6]); await close(ctx, "many", errs)

        async def second():   # the second fresh review's faults (Dec 23), each failing before its fix
            ctx, pg, errs = await page(); ts = await fingers(pg); await go(pg, (33.30, -117.60), 9, 500); WORDS = "document.querySelectorAll('.landicon .lmt b').length"
            low = await pg.evaluate("(() => { const e = [...document.querySelectorAll('#tools button, #btnTemps, #views button, #low, #stamp')].find(e => !sfcT.map.getContainer().contains(e) && e.getBoundingClientRect().width), r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
            await ts('touchStart', (150, 450)); await ts('touchStart', (150, 450), low); await ts('touchEnd', (150, 450, 0)); await pg.wait_for_timeout(150); await ts('touchEnd'); await pg.wait_for_timeout(300); await pg.evaluate(SHUT)
            s = await go(pg, (32.72, -117.23), 12, 600); n = len([w for w in s["words"] if w["k"] in ("name", "town", "pier")]); check("labels_carry_on_after_a_second_finger_outside_the_map", n > 0 and not await pg.evaluate("!!(sfcT.labels.held && sfcT.labels.held())"), n)
            await go(pg, (33.30, -117.60), 9, 500); q = await pg.evaluate(MID, ".landicon .lmc"); await ts('touchStart', q); await pg.evaluate("([x, y]) => { window.__t = document.elementFromPoint(x, y); const c = document.querySelector('#lPlaces'); c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); }", q); await pg.wait_for_timeout(200)
            same = await pg.evaluate("__t.isConnected"); await ts('touchEnd'); await pg.wait_for_timeout(600); check("nothing_under_a_finger_is_taken_away", same and await pg.evaluate("!document.querySelector('#landCard').hidden") and not await pg.evaluate(WORDS), same)
            await pg.evaluate(SHUT); await pg.evaluate("(() => { const c = document.querySelector('#lPlaces'); c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); wrong = []
            NEAR = """() => { const out = [], mid = e => { const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, b.width / 2]; }, lm = [...document.querySelectorAll('.landicon .lmc')].map(mid), dots = [...document.querySelectorAll('.leaflet-marks-pane path')].map(mid);
              for (const d of dots) for (const [ux, uy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const x = d[0] + ux * (d[2] + 3), y = d[1] + uy * (d[2] + 3), e = document.elementFromPoint(x, y); if (x < 10 || x > innerWidth - 70 || y < 140 || y > innerHeight - 170 || !e || !e.closest('.landicon, .buoyd')) continue; if (lm.some(l => Math.hypot(l[0] - x, l[1] - y) < l[2] + 5)) continue;
                const drawn = [...document.querySelectorAll('.lmt, .buoytag, .buoydot')].some(k => { const b = k.getBoundingClientRect(); return x > b.left - 4 && x < b.right + 4 && y > b.top - 4 && y < b.bottom + 4; }); if (!drawn && dots.every(o => o === d || Math.hypot(o[0] - x, o[1] - y) > d[2] + 6)) out.push([x, y]); } return out.slice(0, 3); }"""
            seen = 0
            for at, z in (((33.2, -117.6), 7), ((33.2, -117.6), 8), ((33.5, -118.3), 8), ((33.1, -117.5), 9)):
                await go(pg, at, z, 100); await go(pg, at, z, 400)   # (twice: the map keeps to its limits for the old zoom on the first)
                for q in await pg.evaluate(NEAR):
                    seen += 1; await pg.touchscreen.tap(*q); await pg.wait_for_timeout(500); r = await pg.evaluate("[document.querySelector('#landCard').hidden && !document.querySelector('#readout').hidden, (document.querySelector('#rdName') || {}).innerText, sfcT.map.getZoom()]")
                    if not r[0] or "uoy" in (r[1] or "") or r[2] != z: wrong.append([z, q, r])
                    await pg.evaluate(SHUT); await go(pg, at, z, 300)
            check("a_finger_beside_a_dot_opens_the_dot_not_a_farther_mark", seen and not wrong, [seen, wrong])
            await go(pg, SEEN["los_angeles"], 9, 400); t = await pg.evaluate("[...document.querySelectorAll('.landicon, .buoyd')].map(e => { const r = e.getBoundingClientRect(); return [r.left > -1 && r.left < innerWidth + 1 && r.top > -1 && r.top < innerHeight + 1, e.tabIndex]; })"); check("a_keyboard_stops_only_at_marks_on_the_screen", t and all((x[1] == 0) == x[0] for x in t), t)
            await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(300); await go(pg, (33.0, -117.9), 8, 400); q = await pg.evaluate("(() => { for (const e of document.querySelectorAll('.buoytag')) { const r = e.getBoundingClientRect(), x = r.left + r.width / 2; for (const y of [r.bottom + 7, r.top - 7]) { const h = document.elementFromPoint(x, y); if (x > 20 && x < innerWidth - 80 && y > 180 && y < innerHeight - 260 && h && h.closest('.buoyd')) return [x, y]; } } })()")
            await pg.touchscreen.tap(*q); await pg.wait_for_timeout(400); check("a_route_point_beside_a_buoy_counts", len(await pg.evaluate("sfcT.labels.route()")) == 1 and await pg.evaluate("document.querySelector('#readout').hidden"), q); await close(ctx, "second", errs)
            ctx, pg, errs = await page(); await pg.evaluate("sfcT.landOpen('dp')"); await pg.wait_for_timeout(300)
            async def late(route):
                d = json.loads(await (await route.fetch()).text())
                for x in d["barges"]: x["bait"] = ["9-10 inch Testfish"]
                await pg.wait_for_timeout(1500); await route.fulfill(status=200, content_type='application/json', body=json.dumps(d))
            await pg.route("**/data/bait.json*", late); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_timeout(5000); await pg.evaluate("document.querySelector('#landCard [data-lbait]').click()"); await pg.wait_for_timeout(300); t = await pg.evaluate("document.querySelector('#baitCard').innerText"); check("the_landings_bait_button_opens_the_newest_report", "Testfish" in t, t[:120])
            await pg.evaluate("document.documentElement.style.setProperty('-webkit-text-size-adjust', '150%')"); await pg.evaluate(SHUT); s = await go(pg, SEEN["san_diego"], 9, 500); f = await pg.evaluate("[...document.querySelectorAll('.landicon .lmt b')].slice(0, 1).map(e => e.getBoundingClientRect().height)"); check("larger_text_in_the_browser_never_makes_labels_overlap", not s["over"], s["over"][:5]); await close(ctx, "second_b", errs)

        async def lines():   # weak and short breaks wait for zoom 10 (strength by zoom: test_better_maps.py), and the depth lines step back under the temperature colors
            ctx, pg, errs = await page(state={"breaks": True, "fm": True}); got = {}
            for z in (7, 8, 9, 10, 11): await go(pg, SEEN["san_diego"], z); got[z] = await pg.evaluate("sfcT.labels.lines()")
            check("the_smallest_breaks_wait_for_10", 0 < got[8]["shown"] < got[8]["all"] and got[7]["shown"] <= got[8]["shown"] <= got[9]["shown"] < got[10]["shown"] == got[10]["all"], got)
            check("a_break_strong_enough_for_the_zoom_hides_only_when_it_is_short", all(g["biggestHidden"] < 30 for g in got.values()) and not got[10]["biggestHidden"], got); check("depth_lines_are_fainter_under_the_temperatures", got[8]["depth"] < got[9]["depth"] < got[10]["depth"] <= .4, got)
            await pg.click("#btnTemps"); await pg.wait_for_timeout(500); g = await pg.evaluate("sfcT.labels.lines()"); check("and_full_strength_without_them", g["depth"] >= .55, g); await pg.click("#btnTemps"); await pg.wait_for_timeout(500); g = await pg.evaluate("sfcT.labels.lines()"); check("and_faint_again_with_them", g["depth"] <= .4, g); await close(ctx, "lines", errs)

        async def hidden(k):   # Go To, open and hidden for a full map: nothing written sits under its panel, its small button or the course's end
            ctx, pg, errs = await page(SIZES[k]); await go(pg, (33.35, -117.75), 10); await pg.evaluate("() => { sfcT.map.fire('click', { latlng: L.latLng(33.38, -117.72) }); }"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(700)
            for name, on in (("open", "#navbar"), ("hidden", "#navBack"), ("back", "#navbar")):
                if name != "open": await pg.evaluate("i => document.querySelector(i).click()", "#navFull" if name == "hidden" else "#navBack"); await pg.wait_for_timeout(500)
                s = await pg.evaluate(STATE); up = await pg.evaluate("i => document.querySelector(i).getClientRects().length > 0", on); check(f"hidden_{k}_{name}_nothing_under_the_controls_at_once", up and not s["under"] and not s["over"], [up, s["under"], s["over"]])
                for w, at in SEEN.items():
                    for z in (9, 10, 12): s = await go(pg, at, z); check(f"hidden_{k}_{name}_{w}_{z}_clear", not s["under"] and not s["over"] and not s["off"], [s["under"], s["over"], s["off"]])
                await go(pg, (33.35, -117.75), 10); await shot(pg, f"hidden-{k}-{name}")
            await close(ctx, f"hidden_{k}", errs)

        async def headed():   # the place Go To is headed for keeps its name, its temperature or its drawing, also with the boat on it
            see = "([a, o, q, t]) => { const m = sfcT.map, c = m.latLngToContainerPoint([a, o]), b = m.getContainer().getBoundingClientRect(), x = c.x + b.left, y = c.y + b.top; return [...document.querySelectorAll(q)].filter(e => { const r = e.getBoundingClientRect(); return r.width > 24 && Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom)) < 32 && (!t || e.textContent.includes(t)); }).length; }"
            for name, at, q, t in (("spot", (33.40089, -118.00555), ".sname .lbl", "14 Mile"), ("spot2", (33.325, -117.52833), ".sname .lbl", "Pendleton"), ("buoy", (32.75, -117.5), ".buoytag", "71.3"), ("bait", (32.69532, -117.23837), ".baiticon:not(.far) .bm", "")):
                for z in (12, 14):
                    ctx, pg, errs = await page(); await pg.evaluate("navigator.geolocation.watchPosition = () => 1"); await go(pg, at, z); was = await pg.evaluate(see, [*at, q, t]); await pg.evaluate("a => { sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) }); }", list(at)); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#navFull').click()"); s = await go(pg, at, z, 600); s["over"] = [o for o in s["over"] if not (name == "bait" and o[0] == "bait" and o[2] == "pin")]   # (the course ends at the bait boat itself)
                    now = await pg.evaluate(see, [*at, q, t]); check(f"headed_{name}_{z}_keeps_what_it_says", was == 1 and now == 1 and not s["over"], [was, now, s["over"]]); await shot(pg, f"headed-{name}-{z}"); await pg.evaluate("document.querySelector('#navEnd').click()"); await pg.wait_for_timeout(600); await pg.evaluate("document.querySelector('#navAskDo').click()")
                    if name != "bait":
                        await pg.evaluate("a => { sfcT.short.fix(a[0], a[1], 0); document.querySelector('#btnTrack').click(); }", list(at)); await pg.wait_for_timeout(500); s = await go(pg, at, z, 600); now = await pg.evaluate(see, [*at, q, t]); check(f"headed_{name}_{z}_with_the_boat_on_it", now == 1 and not s["over"] and await pg.evaluate("document.querySelectorAll('.boat').length") == 1, [now, s["over"]]); await shot(pg, f"on-{name}-{z}")
                    await close(ctx, f"headed_{name}_{z}", errs)

        async def headed_all(k):   # close in a name carries its depth and is wide: on a small phone too it finds room above or below Go To's ring, and the boat
            ctx, pg, errs = await page(SIZES[k]); await pg.evaluate("navigator.geolocation.watchPosition = () => 1"); lost, seen, wrong = {"ring": [], "boat": []}, 0, []
            spots = [s for s in json.loads(await pg.evaluate("fetch('data/spots.json').then(r => r.text())"))["spots"] if s["s"] in ("Carlsbad Reef", "14 Mile Bank", "Tanner Bank", "Cortes Bank", "Mackerel Bank", "Butterfly Bank", "9 Mile Bank", "Coronado Canyon")]
            has = "n => [...document.querySelectorAll('.sname .lbl')].some(e => e.textContent.startsWith(n))"
            for s in spots:
                at = (s["lat"], s["lon"]); await go(pg, at, 13, 250); was = await pg.evaluate(has, s["s"]); seen += was
                await pg.evaluate("a => { sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) }); }", list(at)); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#navFull').click()")
                t = await go(pg, at, 13, 350); wrong += [x for x in t["over"] + t["under"] + t["off"] if "pipe" not in str(x)]
                if was and not await pg.evaluate(has, s["s"]): lost["ring"].append(s["s"])
                await pg.evaluate("document.querySelector('#navEnd').click()"); await pg.wait_for_timeout(600); await pg.evaluate("document.querySelector('#navAskDo').click()")
            await pg.evaluate("a => { sfcT.short.fix(a[0], a[1], 0); document.querySelector('#btnTrack').click(); }", [spots[0]["lat"], spots[0]["lon"]]); await pg.wait_for_timeout(500)
            for s in spots:
                at = [s["lat"], s["lon"]]; await go(pg, (at[0] + .004, at[1]), 13, 200); was = await pg.evaluate(has, s["s"]); await pg.evaluate("a => sfcT.short.fix(a[0], a[1], 0)", at); t = await go(pg, at, 13, 450); wrong += [x for x in t["over"] + t["under"] + t["off"] if "pipe" not in str(x)]
                if not await pg.evaluate(has, s["s"]): lost["boat"].append(s["s"])
            check(f"headed_{k}_every_spot_keeps_its_name", seen >= 6 and not lost["ring"] and not lost["boat"] and not wrong, [seen, len(spots), lost, wrong]); await shot(pg, f"headed-all-{k}"); await close(ctx, f"headed_all_{k}", errs)

        async def switches():   # the Layers switches still do what they say, and labels follow the controls
            ctx, pg, errs = await page(); await go(pg, SEEN["san_diego"], 9)
            await pg.evaluate("sfcT.layers.S.counts = false; sfcT.layers.apply()"); await pg.wait_for_timeout(300); s = await pg.evaluate(STATE); check("counts_off_leaves_the_towns", not s["boats"] and "town" in [w["k"] for w in s["words"]], [w["t"] for w in s["words"]])
            await pg.evaluate("sfcT.layers.S.counts = true; sfcT.layers.apply(); document.querySelector('#lPlaces').click()"); await pg.wait_for_timeout(300); s = await pg.evaluate(STATE); ks = {w["k"] for w in s["words"]}; check("town_names_off_leaves_the_counts", s["boats"] and "count" in ks and not {"town", "port", "canyon"} & ks, [w["t"] for w in s["words"]]); await pg.evaluate("document.querySelector('#lPlaces').click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(900); s = await pg.evaluate(STATE); check("labels_make_room_for_a_recording", not s["under"], s["under"]); await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(700); s = await pg.evaluate(STATE); check("and_for_an_open_panel", not s["under"], s["under"])
            a = min([await pg.evaluate("sfcT.labels.time()") for _ in range(3)]); print("INFO one pass (the best of three) takes", a, "ms", flush=True); check("one_pass_is_quick", a < 60, a)
            n = await pg.evaluate("(() => { const a = document.querySelector('.plc span'); sfcT.labels.fit(); return a === document.querySelector('.plc span'); })()"); check("nothing_is_redrawn_when_nothing_changed", n)
            await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(900); s = await go(pg, SEEN["san_diego"], 9); check("the_wind_view_keeps_the_rules", not s["over"] and not s["under"] and not s["boats"], [s["over"], s["under"]]); await close(ctx, "switches", errs)
            # live wind labels, on the same map as the temperatures
            ctx, pg, errs = await page(state={"wind": True}); await pg.wait_for_timeout(1200)
            for z in (8, 9, 10):
                await go(pg, SEEN["san_diego"], z, 700); m = await pg.evaluate("(() => { const w = [...document.querySelectorAll('.wxm')].map(e => e.getBoundingClientRect()); return [w.length, [...document.querySelectorAll('.plc span, .landicon .lmt, .buoytag, .borderlbl')].filter(e => { const b = e.getBoundingClientRect(); return w.some(a => a.left < b.right - 1 && a.right > b.left + 1 && a.top < b.bottom - 1 && a.bottom > b.top + 1); }).map(e => e.innerText)]; })()"); check(f"{z}_wind_readings_are_not_covered", m[0] > 0 and not m[1], m)
            await close(ctx, "wind", errs)

        async def look(k):
            ctx, pg, errs = await page(state=LOOKS[k]); s = await go(pg, SEEN["san_diego"], 9, 700); await shot(pg, f"look-{k}"); check(f"{k}_keeps_the_rules", not s["over"] and not s["under"] and len(s["words"]) > 6, [s["over"], s["under"]]); await close(ctx, f"look_{k}", errs)

        jobs = [(f"sweep_{k}", lambda k=k: sweep(k)) for k in SIZES] + [("zooms", zooms), ("ports", ports), ("first", first), ("dots", dots), ("keys", keys), ("drags", drags), ("leaving", leaving), ("headed", headed), *[(f"headed_{k}", lambda k=k: headed_all(k)) for k in ("320", "390")], ("refresh", refresh), ("broken", broken), ("route", route), ("reach", reach), ("water", water), ("moving", moving), ("second", second), ("lines", lines), ("switches", switches), *[(f"hidden_{k}", lambda k=k: hidden(k)) for k in ("320", "390", "side")]] + [(f"look_{k}", lambda k=k: look(k)) for k in LOOKS]
        sem = asyncio.Semaphore(3)
        async def run(name, f):
            if only and name not in only.split(','): return
            async with sem:
                try: await f()
                except Exception as e: check(f"{name}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print('\n'.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
