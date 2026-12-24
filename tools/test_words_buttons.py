"""Bigger words on a finished trip plan, and the main button stands out (requirement: the spec's "Six interface improvements", parts 4 and 5; approved by Kyle
from the pictures, Dec 23, 2026, 7:00 PM).
    python3 tools/run_gate.py --only test_words_buttons.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_words_buttons.py)"""
import asyncio, datetime, json, sys
from playwright.async_api import async_playwright
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}", flush=True)
# every second-choice button in the app beside the main button it would be in the same place
GHOSTS = """() => {
  const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).map(Number).map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; }, ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const solid = c => !/^rgba\\(.*, 0\\)$|transparent/.test(c), under = e => { for (let p = e.parentElement; p; p = p.parentElement) { const c = getComputedStyle(p).backgroundColor; if (solid(c) && !/rgba\\(.*0?\\.\\d+\\)/.test(c)) return c; } return 'rgb(255, 255, 255)'; };
  return [...document.querySelectorAll('.btn.ghost')].map(e => {
    const m = document.createElement('button'); m.className = e.closest('#hgrpCards') ? 'btn hgrpmain' : 'btn'; e.after(m);   // (Groups' main button; Settings has none: every button there is an outline)
    const a = getComputedStyle(e), b = getComputedStyle(m), bg = solid(a.backgroundColor) ? a.backgroundColor : under(e);
    const sh = /inset/.test(a.boxShadow) ? (a.boxShadow.match(/rgba?\\([^)]*\\)/) || [''])[0] : '', w = parseFloat(a.borderTopWidth) > 0 && a.borderTopStyle !== 'none', edge = sh || (w ? a.borderTopColor : '');
    const r = { id: e.id || e.textContent.trim().slice(0, 24), in: (e.closest('[id]:not(button)') || {}).id, same: !e.closest('#hsetCards') && a.backgroundColor === b.backgroundColor, text: +ratio(a.color, bg).toFixed(1), own: !!e.closest('#hset, #hgrp, #hsetCards, #hgrpCards'), edge: edge ? +ratio(edge, bg).toFixed(1) : 0, bg, main: b.backgroundColor }; m.remove(); return r; }); }"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(look='day', vp=(390, 844), hash_='map'):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script(f"try {{ localStorage.setItem('sfc.state', JSON.stringify({json.dumps({'screen': 'night' if look == 'nv' else look, 'nightRed': look == 'nv', 'port': 0})})); localStorage.setItem('sfc.ver', '\"0.36.46\"'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(5000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300])); await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            await pg.goto(BASE + "index.html#" + hash_, wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900); return ctx, pg

        async def s_buttons():
            for look in ('day', 'night', 'sun', 'nv'):
                ctx, pg = await page(look); g = await pg.evaluate(GHOSTS)
                check(f"5_{look}_no_second_choice_looks_like_the_main_button", len(g) >= 30 and not [x for x in g if x["same"]], [len(g), [x["id"] for x in g if x["same"]]])
                check(f"5_{look}_their_words_read", not [x for x in g if x["text"] < 4.5], [x for x in g if x["text"] < 4.5][:5])
                dim = [x for x in g if x["edge"] < (2.5 if look == 'nv' else 3) and not (look == 'nv' and x["own"])]   # (Night vision's colors are read before its red filter; its Settings and Groups pages keep their own dim edges)
                check(f"5_{look}_each_has_an_edge", not dim, dim[:6])
                check(f"5_{look}_no_errors", not pg.errs, pg.errs); await ctx.close()

        for f in (s_buttons,):
            if ONLY and f.__name__ not in ONLY: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:400])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
