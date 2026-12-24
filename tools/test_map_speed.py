"""Moving the map and opening the day's data don't make the phone do the same work over and over (Kyle, Dec 23, 2026: speed).
These count work, not time: how often the page is laid out, measured or worked out again. What's drawn has to stay the same, so each check has
its other half: the names sit where Leaflet would put them, the credits still fit their line, the colors are the same to the pixel. Every spot here is made up.
    python3 tools/run_gate.py --only test_map_speed.py"""
import asyncio, datetime, json, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
MARKS = [{"name": f"Made up {i}" + (" with a long name" if i % 7 == 0 else ""), "lat": round(33.20 + (i % 8) * .05, 5), "lon": round(-118.2 + (i // 8) * .08, 5), "type": "pin", "t": "2026-12-01T00:00:00Z"} for i in range(40)]
# counts each time the page reads a size, by the element it's read from
COUNT = """(() => { const n = window.__n = { cr: 0, stamp: 0, floor: 0, labels: 0, tiles: 0 }, who = e => e.id === 'crSrc' ? 'cr' : e.closest && e.closest('#stamp') ? 'stamp' : '';
  for (const [p, k] of [[Element.prototype, 'scrollWidth'], [Element.prototype, 'clientWidth']]) { const d = Object.getOwnPropertyDescriptor(p, k); Object.defineProperty(p, k, { configurable: true, get() { const w = who(this); if (w) n[w]++; return d.get.call(this); } }); }
  // each pass of the labels asks where the controls are once; each colored tile is put on its canvas once. Kept as they were the moment the day's data was in
  const q = Document.prototype.querySelectorAll; Document.prototype.querySelectorAll = function (s) { if (String(s).startsWith('#brandHome, #stamp')) n.labels++; return q.call(this, s); };
  const put = CanvasRenderingContext2D.prototype.putImageData; CanvasRenderingContext2D.prototype.putImageData = function (i, ...a) { if (this.canvas.classList.contains('leaflet-tile') || i.width === 256) n.tiles++; return put.call(this, i, ...a); };
  new MutationObserver((r, o) => { if (document.body && document.body.dataset.ready === '1') { o.disconnect(); window.__at = { ...n }; } }).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-ready'] });
  const f = Math.floor; Math.floor = x => { n.floor++; return f(x); }; })();"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, marks=(), at=(33.35, -117.95), z=10, vp=(390, 844)):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(COUNT + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); "
                + f"sessionStorage.setItem('sfc.view', '[{at[0]},{at[1]},{z}]'); localStorage.setItem('sfc.marks', {json.dumps(json.dumps(list(marks)))}); localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'speed': 20, **(state or {})}))}); }}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(1200)
            cdp = await ctx.new_cdp_session(pg); await cdp.send('Performance.enable'); return ctx, pg, cdp, errs
        async def work(cdp): return {m['name']: m['value'] for m in (await cdp.send('Performance.getMetrics'))['metrics']}
        async def during(cdp, pg, code):   # layouts and style passes while the page runs this, and nothing else of the page's own
            a = await work(cdp); await pg.evaluate(code); c = await work(cdp); return [c['LayoutCount'] - a['LayoutCount'], c['RecalcStyleCount'] - a['RecalcStyleCount']]
        async def drag(cdp, dx, dy):
            async def t(k, *at): await cdp.send('Input.dispatchTouchEvent', {'type': k, 'touchPoints': [{'x': x, 'y': y} for x, y in at]})
            await t('touchStart', (195, 430))
            for i in range(1, 9): await t('touchMove', (195 + dx * i / 8, 430 + dy * i / 8))
            await t('touchEnd')

        async def names():   # the saved spots' names
            ctx, pg, cdp, errs = await page(marks=MARKS); n = await pg.evaluate("document.querySelectorAll('.leaflet-tooltip-pane .lbl').length"); check("every_saved_name_is_on_the_map", n == len(MARKS), n)
            AT = """() => { const out = []; sfcT.map.eachLayer(m => { const t = m.getTooltip && m.getTooltip(), e = t && t.options.permanent && t.getElement(); if (!e || !m._icon) return; const q = sfcT.map.latLngToLayerPoint(m.getLatLng()), at = L.DomUtil.getPosition(e);
              out.push([m._icon.textContent, at.x - q.x, at.y - q.y + Math.round(e.offsetHeight / 2), e.classList.contains('leaflet-tooltip-right'), getComputedStyle(e).visibility]); }); return out; }"""
            good = lambda at: len(at) == len(MARKS) and all(abs(a[1] - 14) <= 1 and abs(a[2]) <= 1 and a[3] and a[4] == 'visible' for a in at)
            at = await pg.evaluate(AT); check("each_beside_its_mark", good(at), [a for a in at if abs(a[1] - 14) > 1 or abs(a[2]) > 1][:4])
            w = await during(cdp, pg, "(async () => { sfcT.map.fire('zoom'); await 0; })()"); check("a_step_of_a_pinch_measures_them_together", w[1] <= 12, w)
            w = await during(cdp, pg, f"(async () => {{ await sfcT.imp.restore(JSON.stringify({{ app: 'socal-fish-charts', v: 1, marks: [{{ name: 'Made up extra', lat: 33.31, lon: -117.71, type: 'pin', t: '2026-12-02T00:00:00Z' }}] }})); }})()"); check("drawing_the_marks_again_is_a_few_layouts_not_one_each", w[0] <= 24, w)
            MARKS.append({}); await pg.evaluate("void sfcT.map.setZoom(11, { animate: false })"); await pg.wait_for_timeout(300); at = await pg.evaluate(AT); check("and_after_a_zoom_each_is_beside_its_mark", good(at), [len(at), at[:3]]); MARKS.pop()
            await cdp.detach(); check("names_no_page_errors", not errs, errs); await ctx.close()

        async def credits():   # the one line of sources
            ctx, pg, cdp, errs = await page({'cur': 'now'}); fits = "(() => { const e = document.querySelector('#crSrc'); return [e.textContent, e.scrollWidth <= e.clientWidth]; })()"; s0 = await pg.evaluate(fits); check("the_credits_fit_their_line", s0[1] and s0[0].startswith("NOAA, NASA"), s0)
            await pg.evaluate("__n.cr = 0"); await drag(cdp, -90, -80); await pg.wait_for_timeout(900); n = await pg.evaluate("__n.cr"); check("a_move_doesnt_measure_the_credits_again", n == 0, n)
            await pg.set_viewport_size({'width': 320, 'height': 568}); await pg.wait_for_timeout(500); s = await pg.evaluate(fits); check("they_still_fit_a_narrow_screen", s[1] and s0[0].startswith(s[0]), [s0, s])
            await pg.set_viewport_size({'width': 390, 'height': 844}); await pg.wait_for_timeout(500); s = await pg.evaluate(fits); check("and_the_room_back_brings_them_back", s == s0, [s0, s])
            await pg.evaluate("document.querySelector('#credits').style.fontSize = '15px'"); await pg.wait_for_timeout(300); s = await pg.evaluate(fits); check("larger_text_fits_them_again", s[1] and len(s[0]) < len(s0[0]), [s0, s]); await pg.evaluate("document.querySelector('#credits').style.fontSize = ''"); await pg.wait_for_timeout(300)
            await pg.evaluate("document.querySelector('#modes [data-mode=chart], #modes button').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#credits').click()"); await pg.wait_for_timeout(200); check("the_whole_list_still_opens", await pg.evaluate("!document.querySelector('#credCard').hidden && document.querySelectorAll('#credCard li').length > 2"))
            check("credits_no_page_errors", not errs, errs); await ctx.close()

        async def label():   # the label at the top: a finger on the map changes nothing it sits by
            ctx, pg, cdp, errs = await page(); await pg.evaluate("__n.stamp = 0"); await drag(cdp, 60, 50); await pg.wait_for_timeout(200); n = await pg.evaluate("__n.stamp"); check("a_drag_doesnt_fit_the_label_again", n == 0, n)
            await pg.evaluate("document.body.classList.add('made-up')"); await pg.wait_for_timeout(100); n = await pg.evaluate("__n.stamp"); check("but_a_real_change_of_the_screen_does", n > 0, n); check("label_no_page_errors", not errs, errs); await ctx.close()

        async def water():   # the temperature colors
            ctx, pg, cdp, errs = await page({'stretch': False}); TILES = """list => { let water = null; sfcT.map.eachLayer(l => { if (l.getPane && l.options.pane === 'water') water = l; }); const out = [];
              for (const [x, y, z] of list) { __n.floor = 0; const t = water.createTile(L.extend(L.point(x, y), { z })), floors = __n.floor, a = t.getContext('2d').getImageData(0, 0, 256, 256).data, n = 256 * 2 ** z; let bad = 0, sea = 0;
                const lut = new Map(); let clash = 0; for (let j = 0; j < 256; j += 3) for (let i = 0; i < 256; i += 3) { const p = (j * 256 + i) * 4; if (a[p + 3] !== 255) continue; sea++;
                  const m = Math.PI * (1 - 2 * (y * 256 + j + .5) / n), v = sfcT.temp(Math.atan(Math.sinh(m)) * 180 / Math.PI, (x * 256 + i + .5) / n * 360 - 180); if (v == null) { bad++; continue; }
                  const [lo, hi] = sfcT.range, k = Math.max(0, Math.min(255, Math.round((v - lo) / (hi - lo) * 255))), c = `${a[p]},${a[p + 1]},${a[p + 2]}`; if (!lut.has(k)) lut.set(k, c); else if (lut.get(k) !== c) clash++; }
                out.push({ at: [x, y, z].join('/'), floors, sea, bad, clash, colors: lut.size }); } return out; }"""
            o = await pg.evaluate(TILES, [[176, 410, 10], [177, 411, 10], [175, 412, 10], [179, 414, 10], [173, 407, 10], [353, 821, 11], [44, 103, 8]]); check("the_tiles_have_sea_on_them", sum(t["sea"] > 200 for t in o) >= 4, o); check("a_tile_works_out_each_row_and_column_once", all(t["floors"] < 3000 for t in o), [t["floors"] for t in o])
            check("each_color_is_the_reading_under_a_tap", all(not t["bad"] and not t["clash"] for t in o), o)
            await pg.evaluate("void sfcT.map.setView([30.4, -117.0], 8, { animate: false })"); 
            for _ in range(60):
                if await pg.evaluate("sfcT.temp(29.6, -116.6) != null"): break
                await pg.wait_for_timeout(200)
            await pg.wait_for_timeout(900);
            o = await pg.evaluate(TILES, [[179, 420, 10], [178, 421, 10], [179, 422, 10], [44, 105, 8], [89, 210, 9]])
            check("also_across_the_seam_with_the_baja_map", sum(t["sea"] > 200 for t in o) >= 4 and all(not t["bad"] and not t["clash"] for t in o), o); check("water_no_page_errors", not errs, errs); await ctx.close()

        async def opening():   # the day's data arrives while Home is up
            ctx, pg, cdp, errs = await page(marks=MARKS[:5]); n = await pg.evaluate("__at"); check("the_labels_are_placed_once_as_the_data_arrives", n["labels"] == 1, n); check("the_map_under_home_is_colored_after_home_is_ready", n["tiles"] == 0, n)
            sea = await pg.evaluate("(() => [...document.querySelectorAll('.leaflet-water-pane canvas')].filter(c => { const d = c.getContext('2d').getImageData(0, 0, 256, 256).data; for (let i = 3; i < d.length; i += 400) if (d[i]) return true; return false; }).length)()"); check("and_it_is_colored_when_it_opens", sea >= 4, sea)
            t = await pg.evaluate("[document.querySelectorAll('.lm').length, document.querySelectorAll('.buoyd').length, document.querySelectorAll('.borderlbl').length]"); check("with_its_labels", t[0] >= 1 and t[1] >= 1, t); check("opening_no_page_errors", not errs, errs); await ctx.close()

        for f in [names, credits, label, water, opening]:
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, repr(e))
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
