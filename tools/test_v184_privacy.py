"""v0.18.4: a full phone never loses or silently drops marks and tracks; a catch's depth never asks for a close-up tile around it.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184_privacy.py http://127.0.0.1:8796/"""
import asyncio, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
async def main():
    fails = []
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await (await b.new_context(bypass_csp=True, viewport={'width': 390, 'height': 844})).new_page()   # the test injects a script; the app's own policy forbids that
        await pg.route("**/sw.js", lambda r: r.abort())
        await pg.goto(sys.argv[1] + "index.html#map"); await pg.evaluate("localStorage.setItem('sfc.test', '1')"); await pg.reload()
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        # 1. depth for a catch asks only for a wide zoom-9 tile, even zoomed right in
        await pg.add_script_tag(content="""window.__z = (async () => { const { mapNow: map, depthLoader: DL, fetchDepth } = sfcT; map.setView([32.7, -117.25], 16); await new Promise(r => setTimeout(r, 4000)); const seen = []; const g = DL.get; DL.get = (z, x, y) => { seen.push(z); return g.call(DL, z, x, y); };
            try { await fetchDepth(window.L.latLng(32.68, -117.27), true); } catch (e) {} DL.get = g; return seen; })();""")
        z = await pg.evaluate("window.__z")
        if not z or max(z) > 9: fails.append(f'catch depth zooms {z}')
        # 2. a full phone: the save says so, and no track is dropped
        await pg.add_script_tag(content="""window.__r = (() => { const { keep } = sfcT, tracks = sfcT.tracksNow; tracks.push({ id: 't1', name: 'old', start: 0, pts: [[32.7, -117.2, 0]], dist: 0, dur: 0 }); keep('tracks', tracks);
            const n0 = tracks.length; let i = 0; try { for (;; i++) localStorage.setItem('junk' + i, 'x'.repeat(200000)); } catch (e) {}
            tracks.push({ id: 't2', name: 'new', start: 0, pts: Array.from({ length: 4000 }, (_, k) => [32.7, -117.2, k]), dist: 0, dur: 0 });
            const ok = keep('tracks', tracks); const n1 = tracks.length; for (let k = 0; k <= i; k++) localStorage.removeItem('junk' + k);
            return { ok, n0, n1 }; })();""")
        r = await pg.evaluate("window.__r")
        await pg.wait_for_timeout(300)
        toast = await pg.evaluate("[...document.querySelectorAll('.toast, #toast')].map(t => t.textContent).join(' ')")
        if r['ok'] or r['n1'] != r['n0'] + 1: fails.append(f'full storage {r}')
        if 'Not saved' not in toast: fails.append(f'no warning: {toast[:80]}')
        await b.close()
    print('ALL PASS' if not fails else f'FAIL {fails}'); return fails
sys.exit(1 if asyncio.run(main()) else 0)
