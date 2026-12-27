#!/usr/bin/env python3
"""The map's memory on a phone (spec: "The map stays open on a phone", Dec 26, 2026).
Every drawing sheet laid over the map (Leaflet's svg or canvas for lines, marks and areas) is a picture larger than the screen, kept by the phone whether or not
anything is drawn on it. One with nothing on this part of the map must take no room, come back by itself with what belongs there, and the background workers must
hand back each picture they worked on.
    python3 tools/run_gate.py --only test_map_memory.py"""
import asyncio, datetime, json, sys
from pathlib import Path
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
TILES = Path(__file__).parent / 'fixtures/noaa-tiles'
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900]}", flush=True)
# each sheet over the map: which pane, its size on an iPhone in MB (3 pixels a point for svg, its own pixels for a canvas), and whether anything is drawn on it
SHEETS = """() => [...document.querySelectorAll('#map svg.leaflet-zoom-animated, #map canvas.leaflet-zoom-animated')].map(e => { const b = e.getBoundingClientRect(), cv = e.tagName === 'CANVAS';
  let ink = false; if (cv) { if (e.width) { const d = e.getContext('2d').getImageData(0, 0, e.width, e.height).data; for (let i = 3; i < d.length; i += 4) if (d[i]) { ink = true; break; } } }
  else ink = [...e.querySelectorAll('g > path')].some(p => !/^(M0 0)?$/.test(p.getAttribute('d') || ''));
  return { pane: e.closest('.leaflet-pane').className.replace(/leaflet-|-pane|pane /g, '').trim(), cv, mb: Math.round((cv ? e.width * e.height : b.width * b.height * 9) * 4 / 1e5) / 10, ink }; })"""
# a spy in the worker: the bytes of every OffscreenCanvas made there and not handed back
SPY = """{ const O = self.OffscreenCanvas, all = [], ch = new BroadcastChannel('mem'); let n = 0;
  if (O) self.OffscreenCanvas = class extends O { constructor(w, h) { super(w, h); all.push(this); n++; } };
  setInterval(() => ch.postMessage({ me: self.__id = self.__id || Math.random(), n, live: all.reduce((s, c) => s + c.width * c.height * 4, 0) }), 100); }\n"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        c = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=3, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', service_workers='block')
        await c.add_init_script("localStorage.setItem('sfc.test', '1'); window.__w = {}; new BroadcastChannel('mem').onmessage = e => { __w[e.data.me] = e.data; }; if (!localStorage.getItem('sfc.state')) { localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.state', JSON.stringify({ port: 2, mode: 'temps' })); }")
        async def tiles(r):
            u = r.request.url; H = {'access-control-allow-origin': '*'}
            if u.startswith(BASE):
                if u.split('?')[0].endswith('/depthwork.js'):
                    a = await r.fetch(); return await r.fulfill(body=SPY + await a.text(), content_type='text/javascript')
                return await r.continue_()
            k = ('dem' if 'S16' in u else 'relief') if 'gis.ngdc' in u else 'relief' if 'basemap' in u else None
            if k: return await r.fulfill(body=(TILES / f'{k}.bin').read_bytes(), content_type='image/tiff' if k == 'dem' else 'image/jpeg', headers=H)
            await r.fulfill(status=503, body='{}', headers=H)
        pg = await c.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
        await c.route('**/*', tiles); await pg.clock.install(time=FIX); await pg.goto(BASE + 'index.html#map'); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        async def see(la, lo, z):
            await pg.evaluate(f"() => {{ sfcT.map.setView([{la}, {lo}], {z}, {{ animate: false }}); }}"); await pg.wait_for_timeout(700); return await pg.evaluate(SHEETS)
        def blank(s): return [x for x in s if x['mb'] > .1 and not x['ink']]
        OPEN, DOUBT, BAY = (33.55, -118.35, 15), (32.40, -117.29, 12), (33.75, -118.2, 12)
        s = await see(*OPEN)
        check('sheets_seen', len(s) >= 5, s)   # they are there to look at, or the checks below would pass on nothing
        check('empty_sheets_take_no_room', not blank(s), s)
        check('open_water_total', sum(x['mb'] for x in s) < 45, s)
        s = await see(*DOUBT)
        check('uncertain_places_come_back', any(x['pane'] == 'doubt' and x['ink'] and x['mb'] > 1 for x in s), s); check('no_empty_ones_there', not blank(s), s)
        await see(*OPEN); await pg.evaluate("() => { const q = document.querySelector('[data-base=gray], [data-view=gray]'); if (q) q.click(); }"); s = await see(*BAY)
        pipes = [x for x in s if x['pane'] == 'pipes']
        shown = await pg.evaluate("() => [...document.querySelectorAll('.leaflet-pipes-pane path')].filter(p => !/^(M0 0)?$/.test(p.getAttribute('d') || '')).length")
        check('pipes_as_wanted', bool(pipes) and pipes[0]['ink'] == (shown > 0) == (pipes[0]['mb'] > 1), [pipes, shown])
        # one shape added to a resting sheet shows at once, moved off it rests again, moved back it returns, taken away it rests
        for kind in ('svg', 'canvas'):
            await see(*OPEN)
            r = await pg.evaluate("""async kind => { const m = sfcT.map, c = m.getCenter(), R = L[kind]({ pane: 'lines', padding: .2 }), out = [];
              // after the time asked for, until the redraw and the rest that were already on their way have run (a slow machine is late with both), 5 s at most
              const nap = ms => new Promise(r => setTimeout(r, ms)), wait = async ms => { await nap(ms); for (let i = 0; i < 100 && (R._redrawRequest || R._restT); i++) await nap(50); };
              const far = L.polyline([[30, -121], [30.1, -121]], { renderer: R }).addTo(m), on = () => { const a = R._container, b = a.getBoundingClientRect(); return b.width > 100 && (kind === 'svg' || a.width > 100); };
              const ink = () => { const a = R._container; return kind === 'svg' ? !!a.querySelector('path[d]:not([d="M0 0"])') : !!a.width && a.getContext('2d').getImageData(0, 0, a.width, a.height).data.some(v => v); };
              await wait(250); out.push(on()); const l = L.polyline([[c.lat, c.lng], [c.lat + .002, c.lng + .002]], { renderer: R }).addTo(m); await wait(250); out.push(on() && ink());
              l.setLatLngs([[30, -121], [30.1, -121]]); await wait(250); out.push(on()); l.setLatLngs([[c.lat, c.lng], [c.lat + .002, c.lng + .002]]); await wait(250); out.push(on() && ink());
              m.panBy([2000, 0], { animate: false }); await wait(250); out.push(on()); m.panBy([-2000, 0], { animate: false }); await wait(250); out.push(on() && ink());
              m.setZoom(m.getZoom() - 1, { animate: true }); await wait(900); out.push(on() && ink());
              m.touchZoom._zooming = true; m.panBy([2000, 0], { animate: false }); l.setLatLngs([[c.lat, c.lng], [c.lat + .002, c.lng + .002]]); m.panBy([-2000, 0], { animate: false }); m.touchZoom._zooming = false; await wait(250); out.push(on() && ink());
              l.remove(); await wait(250); out.push(on()); m.removeLayer(R); far.setStyle({ color: 'red' }); far.setLatLngs([[30, -121], [30.2, -121]]); m.addLayer(R); l.addTo(m); await wait(250); out.push(on() && ink()); l.remove(); far.remove(); R.remove(); return out; }""", kind)
            check(f'{kind}_rests_and_wakes', r == [False, True, False, True, False, True, True, True, False, True], r)
        w = {}
        for _ in range(30):
            await pg.wait_for_timeout(200); w = await pg.evaluate("() => __w")
            if w and sum(x['n'] for x in w.values()) >= 4 and not sum(x['live'] for x in w.values()): break
        check('worker_pictures_made', sum(x['n'] for x in w.values()) >= 4, w)
        check('worker_pictures_handed_back', bool(w) and not sum(x['live'] for x in w.values()), w)
        check('no_page_errors', not errs, errs[:3]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print('\n'.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
