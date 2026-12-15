"""Night vision, Kyle Dec 15 (verbatim): "A. Map keeps its real colors, just dimmer. Rest of the screen stays red. Make all text easy to read
at night." (replaces Dec 12's "Stick with red" for the map layer only)
- Home's map card in Night vision draws the data's real colors (the same canvas as Night's), dimmed (brightness, no hue change), and its
  color scale too; water past the scale is washed pale as in every look (no longer toward black).
- The full Map keeps its real colors under the dimming (tools/test_printmaker.py checks those pixels).
- Every piece of text on Home and on the Map's panels, chips and scale reads at night: at least 4.5 to 1 against what's behind it (3 to 1 for
  big type), with the red filter (#sdnv) worked out on both the words and their background where it applies.
    python3 tools/run_gate.py --only test_nv_readable.py      (or serve web/ with the fixture's data, then: python3 tools/test_nv_readable.py http://127.0.0.1:PORT/)"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('BAIT_SHOTS', os.environ.get('HOME_SHOTS', '/tmp/home-shots')); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
NV = {"screen": "night", "nightRed": True}; NIGHT = {"screen": "night", "nightRed": False}
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:4000] if info is not None else ''}", flush=True)

# every visible piece of text under the given roots: its color and its background's, each through the red filter when an ancestor has it,
# and the contrast between them. Text with nothing opaque behind it up to the map is "over the map" (the map's own labels are the map layer).
SCAN = """(roots) => {
  const M = [[1, .7152, .0722], [.12, .0858, .0087], [0, 0, 0]];
  const rgba = s => { const m = String(s).match(/[\\d.]+/g); return m ? [+m[0], +m[1], +m[2], m[3] == null ? 1 : +m[3]] : [0, 0, 0, 0]; };
  const red = c => M.map(r => Math.min(255, r[0] * c[0] + r[1] * c[1] + r[2] * c[2]));
  const lin = v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
  const L = c => .2126 * lin(c[0]) + .7152 * lin(c[1]) + .0722 * lin(c[2]);
  const filtered = e => { for (let a = e; a && a !== document.documentElement; a = a.parentElement) if (/sdnv/.test(getComputedStyle(a).filter)) return true; return false; };
  const out = [], seen = new Set();
  for (const sel of roots) for (const root of document.querySelectorAll(sel)) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const t = n.textContent.trim(); if (!t) continue; const e = n.parentElement; if (!e || seen.has(e)) continue; seen.add(e);
      if (e.closest('.leaflet-map-pane, svg, canvas')) continue;   // the map layer itself
      const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
      if (!r.width || !r.height || cs.visibility === 'hidden' || +cs.opacity === 0 || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
      if (!e.checkVisibility || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      let bg = null, over = null;
      for (let a = e; a; a = a.parentElement) { const c = rgba(getComputedStyle(a).backgroundColor); if (c[3] >= .5) { bg = c; break; } if (a.id === 'map' || a.classList.contains('leaflet-marker-icon')) { over = a.id || 'marker'; break; } }
      if (!bg) { out.push({ t: t.slice(0, 40), over: over || 'page' }); continue; }
      let fg = rgba(cs.color); fg = [0, 1, 2].map(k => fg[k] * fg[3] + bg[k] * (1 - fg[3]));
      const f = filtered(e), F = f ? red(fg) : fg, B = f ? red(bg) : bg, l1 = L(F), l2 = L(B), cr = (Math.max(l1, l2) + .05) / (Math.min(l1, l2) + .05);
      const px = parseFloat(cs.fontSize), big = px >= 24 || (px >= 18.66 && +cs.fontWeight >= 700);
      out.push({ t: t.slice(0, 40), sel: e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\\s+/).join('.') : ''),
        cr: +cr.toFixed(2), need: big ? 3 : 4.5, fg: F.map(Math.round), bg: B.map(Math.round), f, px });
    }
  }
  return out; }"""
PIX = """([pts]) => { const c = document.querySelector('#homePic'), dpr = c.width / c.clientWidth, x = c.getContext('2d');
  return pts.map(([la, lo]) => { const p = sfcT.home.picXY(la, lo); return [...x.getImageData(Math.round(p[0] * dpr), Math.round(p[1] * dpr), 1, 1).data].slice(0, 3); }); }"""
PTS = [[32.75, -117.40], [32.85, -117.50], [32.70, -117.35], [32.645, -117.125], [32.90, -117.30]]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state, vp=(390, 844), path="index.html", wait=1500):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.portSet', '1');"
                f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, **state}))}); }} catch (e) {{}}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + path, wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", state='attached', timeout=60000); await pg.wait_for_timeout(wait)
            return ctx, pg, errs

        # ---- 1. Home's map card: Night's real colors, dimmed
        ctx, pg, errs = await page(NIGHT); night = await pg.evaluate(PIX, [PTS]); await ctx.close()
        ctx, pg, errs = await page(NV); nv = await pg.evaluate(PIX, [PTS])
        f = await pg.evaluate("[getComputedStyle(document.querySelector('#homePic')).filter, getComputedStyle(document.querySelector('#picScale .hsbar')).filter, document.documentElement.dataset.sd]")
        check("nv: home's map card draws the data's real colors (the same canvas as Night's)", f[2] == 'nv' and nv == night and any(c[2] > c[0] for c in nv), {'nv': nv, 'night': night})
        check("nv: the card and its color scale are dimmed (brightness only, no hue change)", f[0] == 'brightness(0.55)' and f[1] == 'brightness(0.55)', f)
        for vp in ((390, 844), (320, 568)):
            if vp[0] == 320: await ctx.close(); ctx, pg, errs = await page(NV, vp=vp)
            await pg.screenshot(path=f"{OUT}/nv-home-{vp[0]}.png")
            rows = await pg.evaluate(SCAN, ['#home'])
            bad = [r for r in rows if 'cr' in r and r['cr'] < r['need']]
            check(f"nv: {vp[0]}: every word on Home reads at night (4.5 to 1, 3 to 1 for big type)", rows and not bad, bad[:12])
            loose = [r for r in rows if 'over' in r]
            check(f"nv: {vp[0]}: no word on Home sits on the picture without its own backing", not loose, loose[:8])
            check(f"nv: {vp[0]}: no page errors on Home", not errs, errs)
        await ctx.close()

        # ---- 2. the Map in Night vision: its panels, chips, the Temps bar and the key
        for vp in ((390, 844), (320, 568)):
            ctx, pg, errs = await page({**NV, "mode": "temps", "ov": "temp", "fold": {}, "legMini": False}, vp=vp, path="index.html#map", wait=2500)
            await pg.screenshot(path=f"{OUT}/nv-map-{vp[0]}.png")
            rows = await pg.evaluate(SCAN, ['#top', '#modes', '#tools', '#dayBar', '#legend', '#stamp'])
            bad = [r for r in rows if 'cr' in r and r['cr'] < r['need']]
            check(f"nv: {vp[0]}: every word on the Map's panels, chips, Temps bar and key reads at night", rows and not bad, bad[:12])
            loose = [r for r in rows if 'over' in r]
            check(f"nv: {vp[0]}: no word on the Map's panels sits on the map without its own backing", not loose, loose[:8])
            dim = await pg.evaluate("+getComputedStyle(document.querySelector('#nightDim')).opacity")
            check(f"nv: {vp[0]}: the full map keeps its dimming", abs(dim - .45) < .01, dim)
            check(f"nv: {vp[0]}: no page errors on the Map", not errs, errs); await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else ""))
    sys.exit(1 if fails else 0)

asyncio.run(main())
