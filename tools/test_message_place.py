"""Pop-up messages stay off page titles and buttons (spec: "Tester fixes 2", point 4). On Home, the section pages and the forms a message takes the lowest
free place on the screen (a tall card that is all one button may lose a strip: taps go through a message; one of the longest messages may cover one small button
when a full screen leaves no room, never a title, a close or a back button; Log a catch opens as a wall of fish: once it's scrolled a message may lie over one row of them); on the map it stays at the top, where it has always been.
    python3 tools/run_gate.py --only test_message_place.py"""
import asyncio, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('MSG_SHOTS', '/tmp/msg-shots'); os.makedirs(OUT, exist_ok=True)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:800]}", flush=True)
SHORT, USUAL, LONG = "Up to date", "Couldn’t reach the server. Check your signal and try again.", "Couldn’t reach the server. Showing the last saved data. Try again when you have a signal, and the app gets the newest chart, warnings and buoys."
# what the message covers: titles and controls that can be seen and tapped where they are
HIT = """(() => { const t = document.querySelector('#toast'), r = t.getBoundingClientRect(), out = [];
  for (const e of document.querySelectorAll('h1, button, a[href], select, input, textarea, summary, [role=button]')) { if (t.contains(e)) continue; const b = e.getBoundingClientRect(); if (b.width < 2 || b.height < 2) continue;
    const x = Math.min(Math.max(b.left + b.width / 2, 1), innerWidth - 2), y = Math.min(Math.max(b.top + b.height / 2, 1), innerHeight - 2), h = document.elementFromPoint(x, y); if (!h || !(e.contains(h) || h.contains(e) && h.tagName === 'LABEL')) continue;
    if (Math.min(r.right, b.right) - Math.max(r.left, b.left) > 1 && Math.min(r.bottom, b.bottom) - Math.max(r.top, b.top) > 1) out.push([e.tagName, e.id || e.className || '', (e.textContent || '').trim().slice(0, 24), b.height > 100, /^H/.test(e.tagName) || /close|back/i.test(e.id)]); }
  return { covers: out.filter(o => !o[3]), cards: out.filter(o => o[3]).length, titles: out.filter(o => o[4]), top: Math.round(r.top), bottom: Math.round(r.bottom), inside: r.top >= 0 && r.bottom <= innerHeight && r.left >= 0 && r.right <= innerWidth && r.height > 10, h: innerHeight }; })()"""
WHERE = (("home", "sfcT.home.go('home')", "#home"), ("plan", "sfcT.home.go('plan')", "#hpage"), ("log", "sfcT.home.go('log')", "#hlog"), ("groups", "sfcT.home.go('groups')", "#hgrp"), ("settings", "sfcT.home.go('settings')", "#hset"),
         ("log_a_catch_fast", "sfcT.home.go('log'); [...document.querySelectorAll('#hlog button')].find(b => /log a catch/i.test(b.textContent)).click()", "#logForm .lf-body"), ("log_a_catch", "document.querySelector('#lfMore').click()", "#logForm .lf-body"))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def size(w, h):
            ctx = await b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', geolocation={"latitude": 32.7, "longitude": -117.4}, permissions=["geolocation"])
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', '{\"port\":2}');")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
            for name, go, scroller in WHERE:
                await pg.evaluate(f"void (() => {{ {go} }})()"); await pg.wait_for_timeout(1300); bad = []
                for frac in (0, .5, 1):
                    await pg.evaluate("([s, f]) => { const e = document.querySelector(s); e.scrollTop = (e.scrollHeight - e.clientHeight) * f; }", [scroller, frac])
                    for text in (SHORT, USUAL, LONG):
                        await pg.evaluate("t => sfcT.say(t, 0)", text); await pg.wait_for_timeout(400); r = await pg.evaluate(HIT)
                        if name == 'log_a_catch_fast' and frac: over = len(r["covers"]) > 2 or any(c[1] == 'lfClose' for c in r["covers"])
                        else: over = r["covers"] if text != LONG else len(r["covers"]) > 1
                        if r["titles"] or not r["inside"] or over: bad.append((frac, len(text), r))
                        if frac == 0 and text == LONG: await pg.screenshot(path=f"{OUT}/{name}-{w}.png")
                check(f"{w}x{h}_{name}: a_message_covers_no_title_and_no_button", not bad, bad)
            # a message with Undo grows after it is placed; a turn of the phone, another section, a form closing and the keyboard move what is free
            async def settled(name, titles_only=False):
                await pg.wait_for_timeout(450); r = await pg.evaluate(HIT); check(f"{w}x{h}: {name}", r["inside"] and not (r["titles"] if titles_only else r["covers"]), r)
            GO = "s => sfcT.home.go(s)"
            await pg.evaluate("document.querySelector('#logForm').hidden = true"); await pg.evaluate(GO, "log"); await pg.wait_for_timeout(500)
            await pg.evaluate("sfcT.sayUndo('Logged Yellowtail ×12 · 71.0°F · 120 ft · rising tide', () => {}, 0)"); await settled("a_message_with_undo_covers_nothing_and_is_all_on_screen"); await pg.screenshot(path=f"{OUT}/undo-{w}.png")
            bad = []
            for sec, sel in (("settings", "#hset"), ("log", "#hlog"), ("groups", "#hgrp")):
                await pg.evaluate(GO, sec); await pg.wait_for_timeout(700)
                for frac in (0, .5, 1):
                    await pg.evaluate("([s, f]) => { const e = document.querySelector(s); e.scrollTop = (e.scrollHeight - e.clientHeight) * f; }", [sel, frac])
                    await pg.evaluate("sfcT.sayUndo('Logged Yellowtail ×12 · 71.0°F · 120 ft', () => {}, 0)"); await pg.wait_for_timeout(250); r = await pg.evaluate(HIT)
                    await pg.evaluate("document.querySelector('#toast .undo').style.pointerEvents = 'none'"); clear = await pg.evaluate(HIT)   # (Undo takes taps: what is under it only shows without)
                    if r["covers"] or clear["covers"] or not r["inside"]: bad.append((sec, frac, clear))
            check(f"{w}x{h}: undo_covers_nothing_at_any_scroll", not bad, bad); await pg.evaluate(GO, "plan"); await pg.wait_for_timeout(700)
            await pg.evaluate("t => sfcT.say(t, 0)", USUAL); await pg.wait_for_timeout(200); await pg.evaluate("[...document.querySelectorAll('#hpage button')].find(b => b.textContent.trim() === 'Trip plan').click()"); await pg.wait_for_timeout(450); r = await pg.evaluate(HIT)
            await pg.evaluate("t => sfcT.say(t, 0)", USUAL); q = await pg.evaluate(HIT); check(f"{w}x{h}: another_tab_moves_a_message_to_its_own_best_place", r["top"] == q["top"] and not r["titles"] and len(r["covers"]) < 2, (r, q))   # (the small phone's Trip plan has no free place)
            await pg.evaluate(GO, "log"); await pg.wait_for_timeout(500); await pg.evaluate("sfcT.sayUndo('Logged Yellowtail', () => {}, 0)"); await pg.wait_for_timeout(200)
            await pg.set_viewport_size({"width": h, "height": w}); await settled("turning_the_phone_keeps_undo_on_screen", True); await pg.set_viewport_size({"width": w, "height": h}); await settled("and_turning_it_back")
            await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(500); await pg.evaluate("t => sfcT.say(t, 0)", SHORT); await pg.evaluate(GO, "settings"); await settled("a_message_from_the_map_moves_off_the_settings_title")
            await pg.evaluate("document.querySelector('#hset [data-fb]').click()"); await pg.wait_for_timeout(500); await pg.evaluate("t => sfcT.say(t, 0)", USUAL); await pg.wait_for_timeout(200)
            await pg.evaluate("document.querySelector('#fbClose').click()"); await settled("a_form_that_closes_under_a_message_leaves_it_clear")
            await pg.evaluate("document.querySelector('#hset [data-fb]').click()"); await pg.wait_for_timeout(400)
            await pg.evaluate("(() => { const v = window.visualViewport; Object.defineProperty(v, 'height', { get: () => innerHeight * .55, configurable: true }); v.dispatchEvent(new Event('resize')); })()")
            await pg.evaluate("t => sfcT.say(t, 0)", SHORT); await pg.wait_for_timeout(300); r = await pg.evaluate(HIT); check(f"{w}x{h}: a_message_stays_above_the_keyboard", r["bottom"] <= h * .55 and r["inside"], r)
            await pg.evaluate("(() => { const v = window.visualViewport; Object.defineProperty(v, 'offsetTop', { get: () => innerHeight * .45, configurable: true }); v.dispatchEvent(new Event('scroll')); })()")
            await pg.wait_for_timeout(200); r = await pg.evaluate(HIT); check(f"{w}x{h}: and_follows_the_page_when_it_slides_up", r["top"] >= h * .45 and r["inside"], r)
            await pg.evaluate("delete window.visualViewport.height; delete window.visualViewport.offsetTop; document.querySelector('#fbClose').click()"); await pg.wait_for_timeout(500)
            await pg.evaluate("document.querySelector('#logForm').hidden = true; sfcT.home.go('map')"); await pg.wait_for_timeout(500); await pg.evaluate("t => sfcT.say(t, 0)", SHORT); await pg.wait_for_timeout(400)
            r = await pg.evaluate(HIT); lab = await pg.evaluate("Math.max(...['#stamp', '#views'].map(s => document.querySelector(s).getBoundingClientRect().bottom))"); check(f"{w}x{h}_map: it_is_under_the_label_and_the_views", lab < r["top"] <= lab + 12 and r["inside"], [r, lab])
            check(f"{w}x{h}: no_page_errors", not errs, errs); await ctx.close()
        await asyncio.gather(size(390, 844), size(320, 640)); await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); return 1 if fails else 0
sys.exit(asyncio.run(main()))
