"""Log catch and Save spot on the big Go To screen, and words there that can be read on a moving boat (requirement: the spec's "Six interface improvements", part 1;
approved by Kyle from the pictures, Dec 23, 2026, 7:00 PM). Every position here is invented.
    python3 tools/run_gate.py --only test_goto_buttons.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_goto_buttons.py [s_sizes ...])"""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get('GOTO_SHOTS', '/tmp/goto-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: 12:15 PM Pacific
SIZES = [(390, 844), (375, 667), (320, 568), (844, 390), (568, 320)]
A, T = (33.4445, -117.6990), (33.4115, -117.692)   # off Dana Point, about 2 nm apart
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:800] if info is not None else ''}", flush=True)
# a GPS the test drives, for Go To, the recording and the anchor watch at once: __fix(lat, lon, m/s, course, ±m) is a position, __gpsErr(1) is "blocked"
GPS = """(() => { const w = new Map(); let n = 0, last = null; const g = { watchPosition(a, b) { w.set(++n, [a, b]); const k = n; if (last) setTimeout(() => w.has(k) && a(last), 0); return n; }, clearWatch(k) { w.delete(k); }, getCurrentPosition(a, b) { setTimeout(() => last ? a(last) : b && b({ code: 2 }), 0); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 5, heading = 170, accuracy = 6) => { last = { coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() }; for (const [a] of [...w.values()]) a(last); };
  window.__gpsErr = code => { last = null; for (const [, b] of [...w.values()]) if (b) b({ code }); }; })();"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => { o.result.close(); r(q.result.length); }; q.onerror = () => r(0); }; })"
# where everything is, what the two buttons touch, and what is cut. Sideways they stand in the panel's own empty corner, so there the panel itself isn't in their way, only what it holds
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.checkVisibility() && getComputedStyle(e).visibility !== 'hidden' && e.getBoundingClientRect().height > 0, box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v * 10) / 10); };
  const hit = (a, b) => a[0] < b[2] - .5 && b[0] < a[2] - .5 && a[1] < b[3] - .5 && b[1] < a[3] - .5, side = innerHeight <= 480 && innerWidth >= 480, act = $('#ndAct'), nav = vis($('#navbar')) ? box($('#navbar')) : null;
  const btns = [...(act ? act.querySelectorAll('button') : [])].filter(vis), solid = [...document.querySelectorAll('#navbar .nd, #navbar .nd-steer, #navbar .nd-msg, #navbar .nd-more, #navbar button, #navName, #low, #wxBar, #credits, #tools button, #anchorBar, #recPill, #brandHome, #stamp, #readout, #routebar, #optPanel, #credCard, .leaflet-control-zoom')].filter(vis);
  const pane = document.querySelector('#navDash').getBoundingClientRect(), shown = e => { const b = box(e); if (e.closest('#navDash')) { b[1] = Math.max(b[1], pane.top); b[3] = Math.min(b[3], pane.bottom); } return b; };   // (what the scrolled panel shows of it)
  const reach = e => { const b = e.getBoundingClientRect(); let n = 0; for (let i = 0; i < 100; i++) { const h = document.elementFromPoint(b.left + b.width * (i % 10 + .5) / 10, b.top + b.height * (Math.floor(i / 10) + .5) / 10); if (h && (h === e || e.contains(h))) n++; } return n; };
  const words = [...document.querySelectorAll('#navbar *, #ndAct *')].filter(e => vis(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())), size = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); }, dash = $('#navDash');
  return { W: innerWidth, H: innerHeight, cls: document.body.className, shown: btns.map(b => b.innerText.replace(/\\s+/g, ' ').trim()), dash: vis(dash), nav, boxes: btns.map(box), reach: btns.map(reach), px: btns.map(b => parseFloat(getComputedStyle(b).fontSize)), scrolls: dash.scrollHeight > dash.clientHeight + 1, low: box($('#low')), wx: vis($('#wxBar')), rec: vis($('#recPill')) ? box($('#recPill')) : null, anchor: vis($('#anchorBar')) ? box($('#anchorBar')) : null, layers: vis($('#btnLayers')) ? box($('#btnLayers')) : null,
    touch: btns.flatMap(b => solid.filter(o => hit(box(b), shown(o))).map(o => b.id + ' on ' + (o.id || o.className))).concat(!side && btns.length && nav && innerWidth < 900 ? btns.filter(b => hit(box(b), nav)).map(b => b.id + ' on the panel') : []).concat(btns.length > 1 && hit(box(btns[0]), box(btns[1])) ? ['each other'] : []),
    layersOn: vis($('#btnLayers')) ? solid.filter(o => o.id !== 'btnLayers' && hit(box($('#btnLayers')), box(o))).concat(btns.filter(b => hit(box($('#btnLayers')), box(b)))).map(o => o.id || o.className) : [],
    small: words.filter(e => e.closest('#navDash, #ndAct') && parseFloat(getComputedStyle(e).fontSize) < 13).map(e => e.textContent + ' ' + getComputedStyle(e).fontSize),
    cut: words.filter(e => { if (e.id === 'navName') return false; const a = size(e), p = e.closest('.nd, .nd-steer, .nd-more, button') || e, b = p.getBoundingClientRect(); return a.left < b.left - .5 || a.right > b.right + .5 || a.top < b.top - 1.5 || a.bottom > b.bottom + 1.5 || a.right > innerWidth || a.bottom > innerHeight || (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline'); }).map(e => e.textContent),
    tiles: [...document.querySelectorAll('#navDash .nd')].filter(vis).filter(e => reach(e) >= 95).length, steer: vis($('.nd-steer')) ? reach($('.nd-steer')) : 0, msg: vis($('.nd-msg')) ? $('.nd-msg').textContent : '', big: Math.min(99, ...[...document.querySelectorAll('.nd b')].filter(vis).map(e => parseFloat(getComputedStyle(e).fontSize))) }; })()"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(vp=(390, 844), look='day', go=True, wind=False, wide=False, **state):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=vp[0] < 1000, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            st = {"port": 2, "mode": "wind" if wind else "temps", "speed": 20, "navDash": True, "screen": "night" if look == "nv" else look, "nightRed": look == "nv", **state}
            keep = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps(st)}
            await ctx.add_init_script(GPS + f"if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(keep)})) localStorage.setItem(k, v);")
            pg = await ctx.new_page(); pg.set_default_timeout(6000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300])); await pg.clock.install(time=FIX)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "!!sfcT.layers.ready()", 20000); await pg.wait_for_timeout(400)
            if wide: await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's machine has wider letters
            if go: await steer(pg)
            return ctx, pg
        async def until(pg, js, ms=9000):
            for _ in range(ms // 100):
                if await pg.evaluate(js): return True
                await pg.wait_for_timeout(100)
            return False
        async def quiet(pg): await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def tap(pg, at, ms=700): await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(at)); await pg.wait_for_timeout(ms)
        async def fix(pg, *a, ms=250): await pg.evaluate("a => window.__fix(...a)", list(a)); await pg.wait_for_timeout(ms)
        async def steer(pg, at=T): await fix(pg, *A); await tap(pg, at); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(300); await quiet(pg); await fix(pg, *A)   # the way a person starts it: tap the map, then Go to
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=350): await pg.evaluate("s => document.querySelector(s).click()", sel); return await st(pg, ms)
        async def drawn(pg): await pg.evaluate("() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 700)))")   # a form takes no tap until 0.6 s after it's on the screen (hush in app.js), and a busy computer draws it late
        see = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return !!e && e.checkVisibility(); }", sel)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        both = lambda s: s["shown"] == ["Log catch", "Save spot"]
        def fits(name, s, h=None, msg=False):   # both there, big, all of them in reach, touching nothing; the nine tiles whole
            h = h or (48 if s["H"] <= 480 else 60)
            check(f"{name}_both_there_and_big", s["dash"] and both(s) and all(x[3] - x[1] >= h and x[2] - x[0] >= 70 for x in s["boxes"]) and all(x >= 15 for x in s["px"]), [s["shown"], s["boxes"], s["px"]])
            check(f"{name}_touching_nothing", both(s) and not s["touch"] and all(x >= 95 for x in s["reach"]), [s["touch"], s["reach"], s["boxes"], s["nav"], s["low"], s["rec"], s["anchor"]])
            check(f"{name}_above_the_bottom_strips", both(s) and all(x[3] <= s["low"][1] and x[0] >= 0 and x[2] <= s["W"] for x in s["boxes"]), [s["boxes"], s["low"]])
            check(f"{name}_layers_button_clear", not s["layersOn"], [s["layersOn"], s["layers"]])
            check(f"{name}_nine_tiles_whole", s["tiles"] == 9 and not s["cut"] and not s["scrolls"] and s["steer"] >= 95 and s["big"] >= 22 and s["nav"][3] <= s["low"][1] + 1, [s["tiles"], s["cut"], s["scrolls"], s["steer"], s["big"], s["nav"], s["low"]])
            check(f"{name}_no_word_under_13", s["dash"] and not s["small"], s["small"])

        async def s_do():   # what they do: the same as the map's own two buttons
            ctx, pg = await page(); s = await st(pg); check("1_both_buttons_on_the_big_screen", both(s) and s["dash"], [s["shown"], s["dash"]])
            await pg.tap('#ndCatch'); await pg.wait_for_timeout(900); check("1_log_catch_opens_the_form", await see(pg, '#logForm') and await see(pg, '#lfMore') and not await see(pg, '#ndAct')); before = s
            await pg.tap('#lfClose'); s = await st(pg); check("1_closing_it_is_the_same_screen", both(s) and s["boxes"] == before["boxes"] and s["nav"] == before["nav"] and "navdash" in s["cls"] and await pg.evaluate(LOGS) == 0, [s["boxes"], before["boxes"]])
            await pg.tap('#ndCatch'); await pg.wait_for_timeout(900); await pg.tap('#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]'); await until(pg, "document.querySelector('#logForm').hidden && !document.querySelector('#savedCard').hidden"); s = await st(pg)
            check("1_a_fish_is_saved_with_go_to_running", await pg.evaluate(LOGS) == 1 and s["dash"] and await see(pg, '#savedCard')); check("1_they_step_aside_for_the_saved_card", not s["shown"], s["shown"])
            await pg.wait_for_timeout(700); await pg.tap('#svClose'); s = await st(pg); check("1_and_come_back_after_it", both(s) and s["boxes"] == before["boxes"], s["shown"])
            await pg.tap('#ndSpot'); await pg.wait_for_timeout(500); t = await pg.evaluate("document.querySelector('#sfPos').textContent"); s = await st(pg); check("1_save_spot_opens_its_card_at_the_boat", await see(pg, '#spotForm') and "33° 26.670′ N" in t and "GPS" in t, t); check("1_they_step_aside_for_a_card", not s["shown"], s["shown"])
            await pg.tap('#sfClose'); s = await st(pg); check("1_back_from_the_spot_card", both(s) and "navdash" in s["cls"], s["shown"]); check("1_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_habit():   # Undo never lies where Log catch or Save spot was: a second tap from habit took the fish away (second bug hunt, Dec 25)
            for vp in ((320, 568), (375, 667), (390, 844), (430, 932), (568, 320), (844, 390)):
                ctx, pg = await page(vp); s = await st(pg); await pg.tap('#ndCatch'); await drawn(pg); await pg.tap('#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]'); await until(pg, "document.querySelector('#logForm').hidden && !document.querySelector('#savedCard').hidden"); await drawn(pg)
                hit = await pg.evaluate("rs => rs.map(r => [.05, .25, .5, .75, .95].flatMap(x => [.1, .5, .9].map(y => document.elementFromPoint(r[0] + (r[2] - r[0]) * x, r[1] + (r[3] - r[1]) * y))).filter(e => e && e.closest('#svUndo')).length)", s["boxes"])
                check(f"2_undo_is_not_where_the_two_buttons_were_{vp[0]}", both(s) and await see(pg, '#svUndo') and hit == [0, 0], [hit, s["boxes"], await pg.evaluate("[...document.querySelectorAll('#savedCard .svbtns button')].map(b => { const r = b.getBoundingClientRect(); return [b.id, r.left, r.top, r.right, r.bottom]; })")]); await ctx.close()

        async def s_double():   # the second half of a double tap saves nothing
            for vp in ((390, 844), (320, 568), (568, 320)):
                ctx, pg = await page(vp); s = await st(pg); n = f"2_{vp[0]}"
                if not both(s): check(f"{n}_a_double_tap_on_log_catch_saves_nothing", False, s["shown"]); await ctx.close(); continue
                async def twice(i, gap=90):
                    x = s["boxes"][i]; at = ((x[0] + x[2]) / 2, (x[1] + x[3]) / 2); await pg.touchscreen.tap(*at); await pg.wait_for_timeout(gap); await pg.touchscreen.tap(*at); await pg.wait_for_timeout(1000)
                await twice(0); check(f"{n}_a_double_tap_on_log_catch_saves_nothing", await pg.evaluate(LOGS) == 0 and await see(pg, '#logForm')); await pg.evaluate("document.querySelector('#lfClose').click()"); await pg.wait_for_timeout(300)
                await twice(1); check(f"{n}_a_double_tap_on_save_spot_saves_nothing", await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').length") == 0 and await see(pg, '#spotForm')); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_when():   # only on the big screen, and out of the way of what opens over it
            ctx, pg = await page(go=False); s = await st(pg); check("3_not_without_go_to", not s["shown"]); await steer(pg); s = await st(pg); check("3_on_the_big_screen", both(s))
            s = await press(pg, '#navDashBtn'); check("3_not_with_the_small_bar", not s["shown"] and not s["dash"] and await see(pg, '#btnCatch'), s["shown"]); s = await press(pg, '#navDashBtn'); check("3_back_with_the_big_one", both(s))
            s = await press(pg, '#navFull'); check("3_full_map_has_the_maps_own", not s["shown"] and await see(pg, '#navBack') and await see(pg, '#btnCatch') and await see(pg, '#btnSpot'), s["shown"])
            await fix(pg, 33.44, -117.698); s = await st(pg); check("3_a_new_position_doesnt_bring_them", not s["shown"]); s = await press(pg, '#navBack'); check("3_back_from_full_map", both(s) and not await see(pg, '#btnCatch'), s["shown"])
            await tap(pg, (33.38, -117.72)); s = await st(pg); check("3_aside_for_a_spots_panel", await see(pg, '#readout') and not s["shown"], s["shown"]); await pg.evaluate("document.querySelector('#readout .x').click()"); s = await st(pg); check("3_back_after_the_spot", both(s), s["shown"])
            await pg.tap('#btnLayers'); s = await st(pg); check("3_aside_for_layers", await see(pg, '#optPanel') and not s["shown"], s["shown"]); s = await press(pg, '#optClose'); check("3_back_after_layers", both(s), s["shown"])
            s = await press(pg, '#btnRuler'); check("3_aside_for_a_route", "routing" in s["cls"] and not s["shown"], [s["cls"], s["shown"]]); s = await press(pg, '#rbClose'); check("3_back_after_the_route", both(s), s["shown"])
            s = await press(pg, '#crAll'); check("3_aside_for_the_credits", await see(pg, '#credCard') and not s["shown"], s["shown"]); s = await press(pg, '#crAll'); check("3_back_after_the_credits", both(s), s["shown"])
            await pg.evaluate("document.querySelector('#landCard').hidden = false"); s = await st(pg); check("3_aside_for_any_card", not s["shown"], s["shown"]); await pg.evaluate("document.querySelector('#landCard').hidden = true")
            await pg.evaluate("document.querySelector('#fbForm').hidden = false"); s = await st(pg); check("3_aside_for_a_form", not s["shown"], s["shown"]); await pg.evaluate("document.querySelector('#fbForm').hidden = true"); s = await st(pg); check("3_and_back", both(s), s["shown"])
            await pg.evaluate("window.__gpsErr(2)"); await pg.clock.fast_forward(60000); await press(pg, '#ndSpot', 1200) if both(s) else None; s = await st(pg); check("3_aside_for_placing_the_pin", "placing" in s["cls"] and not s["shown"], [s["cls"], s["shown"]]); await press(pg, '#plCancel') if "placing" in s["cls"] else None; await fix(pg, *A); s = await st(pg); check("3_back_after_the_pin", both(s), s["shown"])
            await pg.evaluate("location.hash = 'settings'"); await pg.wait_for_timeout(700); r = await pg.evaluate("(() => { const e = document.querySelector('#ndAct'); return !!e && (!!e.closest('[inert]') || !e.checkVisibility()); })()"); check("3_a_page_puts_them_out_of_reach", r); await pg.evaluate("location.hash = 'map'"); await pg.wait_for_timeout(700)
            await press(pg, '#ndCatch', 800) if await see(pg, '#ndCatch') else None; f = await see(pg, '#logForm'); await pg.evaluate("document.querySelector('#navEnd').click()"); await pg.wait_for_timeout(600); await pg.evaluate("document.querySelector('#navAskDo').click()"); s = await st(pg); check("3_go_to_ended_under_the_form", f and await see(pg, '#logForm') and not s["shown"] and "navdash" not in s["cls"])
            await pg.evaluate("document.querySelector('#lfClose').click()"); s = await st(pg); check("3_then_the_plain_map", not s["shown"] and not s["nav"] and await see(pg, '#btnCatch') and await see(pg, '#btnSpot'), s["shown"]); check("3_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_sizes(vp):   # every screen, with whatever else Go To's screen can hold
            for wide in (False, True):
                n = f"4_{vp[0]}x{vp[1]}{'_wide_letters' if wide else ''}"; ctx, pg = await page(vp, wide=wide); s = await st(pg); await shot(pg, n); fits(f"{n}_plain", s)
                [await fix(pg, 33.4445 + i * .002, -117.72, 9, 355, ms=60) for i in range(12)]; s = await st(pg); fits(f"{n}_going_away", s)
                await fix(pg, 33.43, -117.696, 5, 170, 4000); s = await st(pg); fits(f"{n}_rough_gps", s); check(f"{n}_rough_gps_says_so", "rough" in s["msg"], s["msg"]); await fix(pg, *A)
                await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(500); await quiet(pg); s = await st(pg); await shot(pg, n + "_recording"); fits(f"{n}_recording", s); check(f"{n}_recording_shows", bool(s["rec"]))
                await pg.evaluate("window.__gpsErr(1)"); await pg.evaluate("document.querySelectorAll('.card').forEach(e => { e.hidden = true; })"); await quiet(pg); s = await st(pg); await shot(pg, n + "_location_off"); fits(f"{n}_location_off", s); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_wind(vp):   # above the wind's hours (which the lowest screens leave out under the big screen, as before)
            for wide in (False, True):
                n = f"5_{vp[0]}x{vp[1]}{'_wide_letters' if wide else ''}"; ctx, pg = await page(vp, wind=True, wide=wide)
                await pg.evaluate("(() => { const e = document.querySelector('#wxSlider'); e.value = 12; e.dispatchEvent(new Event('input', { bubbles: true })); })()")   # under the big screen the hours show when the map isn't at now (the rest is folded behind the Forecast button, Kyle, Dec 25)
                s = await st(pg, 700); await shot(pg, n + "_wind"); check(f"{n}_the_hours_show", s["wx"] == (vp[1] > 360), s["wx"]); fits(f"{n}_wind", s)
                if vp[1] > 360: r = await pg.evaluate("(() => { const e = document.querySelector('#wxPlay'), b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && e.contains(h); })()"); check(f"{n}_the_hours_in_reach", r)
                await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(500); await quiet(pg); s = await st(pg); await shot(pg, n + "_wind_recording"); fits(f"{n}_wind_recording", s); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_target():   # a new Go to shows the whole course: its target never starts out under the two buttons
            for vp, wind in (((390, 844), False), ((390, 844), True), ((375, 667), False), ((320, 568), False)):
                ctx, pg = await page(vp, wind=wind); s = await st(pg, 700); y = await pg.evaluate("a => { const m = sfcT.map; return m.latLngToContainerPoint(a).y + m.getContainer().getBoundingClientRect().top; }", list(T))
                check(f"9_{vp[0]}{'_wind' if wind else ''}_the_target_shows_between", both(s) and s["nav"][3] < y - 8 and y + 14 <= s["boxes"][0][1], [y, s["nav"], s["boxes"]]); await ctx.close()
            for vp in ((390, 844), (320, 568), (1280, 800)):   # the same when the phone already knows where the boat is (My position on)
                ctx, pg = await page(vp, go=False); await pg.evaluate("document.querySelector('#btnLocate').click()"); await pg.wait_for_timeout(200); await fix(pg, *A, ms=2500); await tap(pg, T, 1500); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(1500); await quiet(pg); await fix(pg, *A, ms=1200); s = await st(pg)
                r = await pg.evaluate("""a => a.map(q => { const m = sfcT.map, c = m.getContainer().getBoundingClientRect(), p = m.latLngToContainerPoint(q), x = p.x + c.left, y = p.y + c.top; return [Math.round(x), Math.round(y), x > 0 && y > 0 && x < innerWidth && y < innerHeight, ...['#navbar', '#ndAct button', '#low', '#tools button'].filter(k => [...document.querySelectorAll(k)].some(e => { const b = e.getBoundingClientRect(); return e.checkVisibility() && x > b.left - 4 && x < b.right + 4 && y > b.top - 4 && y < b.bottom + 4; }))]; })""", [list(A[:2]), list(T)])
                check(f"9_{vp[0]}_with_my_position_on_boat_and_target_both_show", both(s) and all(x[2] and len(x) == 3 for x in r), [r, s["boxes"]]); await ctx.close()

        async def s_follow():   # under way the boat never stays under the panel or the two buttons (My position on), and it isn't moved while it shows
            for vp in ((390, 844), (320, 568), (1280, 800), (844, 390)):
                ctx, pg = await page(vp, go=False); await pg.evaluate("document.querySelector('#btnLocate').click()"); await pg.wait_for_timeout(200); await fix(pg, *A, ms=2500); await tap(pg, T, 1500); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(1500); await quiet(pg); await fix(pg, *A, ms=1200)
                spot = lambda ll: pg.evaluate("""q => { const m = sfcT.map, c = m.getContainer().getBoundingClientRect(), p = m.latLngToContainerPoint(q), x = p.x + c.left, y = p.y + c.top; return [Math.round(x), Math.round(y), x > 0 && y > 0 && x < innerWidth && y < innerHeight, ['#navbar', '#ndAct', '#low'].filter(k => { const e = document.querySelector(k), b = e.getBoundingClientRect(); return e.checkVisibility() && x > b.left && x < b.right && y > b.top && y < b.bottom; })]; }""", list(ll))
                under = lambda q: pg.evaluate("q => { const b = document.querySelector(q).getBoundingClientRect(), m = sfcT.map, c = m.getContainer().getBoundingClientRect(), l = m.containerPointToLatLng([b.left + b.width / 2 - c.left, b.top + b.height / 2 - c.top]); return [l.lat, l.lng]; }", q)
                bad = []
                for q in ('#ndAct', '#navbar', '#low'):
                    ll = await under(q); await pg.clock.fast_forward(30000); await fix(pg, *ll, ms=900); r = await spot(ll)
                    if not r[2] or r[3]: bad.append([q, r])
                c0 = await pg.evaluate("sfcT.map.getCenter().lat"); p2 = [ll[0] + .0004, ll[1]]; await pg.clock.fast_forward(30000); await fix(pg, *p2, ms=900)
                check(f"9_{vp[0]}_the_boat_never_stays_under_anything", not bad, bad); check(f"9_{vp[0]}_and_the_map_holds_still_while_it_shows", c0 == await pg.evaluate("sfcT.map.getCenter().lat")); await ctx.close()

        async def s_anchor(vp):   # the anchor watch keeps its place above them; where a low screen has no room for both, the anchor watch stays
            BAR = "(() => { document.querySelector('#anStatus').innerHTML = '<b class=\"good\">1,240 ft</b> from the anchor · circle 200 ft · farthest 1,240 ft'; document.querySelector('#anchorBar').hidden = false; document.body.classList.add('anchored'); })()"   # (the watch itself is on hold, CFG.anchorWatch: its bar is shown by hand, as the older tests do)
            for wind in (False, True):
                n = f"6_{vp[0]}x{vp[1]}{'_wind' if wind else ''}"; ctx, pg = await page(vp, wind=wind); await pg.evaluate(BAR); s = await st(pg, 700); await shot(pg, n + "_anchor"); room = vp[1] > 480
                check(f"{n}_the_anchor_watch_shows", bool(s["anchor"]) and s["anchor"][3] <= s["low"][1] and "ft" in await pg.evaluate("document.querySelector('#anStatus').textContent"), s["anchor"])
                check(f"{n}_nothing_on_the_buttons", both(s) == room and not s["touch"] and all(x >= 95 for x in s["reach"]), [s["shown"], s["touch"], s["reach"], s["boxes"], s["anchor"], s["nav"]]); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_safe():   # an iPhone's clock, home bar and camera cut-out
            for vp, l, t, b_ in (((390, 844), 0, 47, 22), ((844, 390), 47, 0, 9), ((932, 430), 59, 0, 9), ((852, 393), 59, 0, 9)):
                for wind in (False, True):
                    n = f"7_{vp[0]}x{vp[1]}{'_wind' if wind else ''}"; ctx, pg = await page(vp, wind=wind); await pg.evaluate("([l, t, b]) => { const s = document.documentElement.style; for (const [k, v] of [['l', l], ['r', l], ['t', t], ['b', b]]) s.setProperty('--safe-' + k, v + 'px'); dispatchEvent(new Event('resize')); }", [l, t, b_])
                    s = await st(pg, 700); await shot(pg, n + "_safe"); fits(f"{n}_safe", s); check(f"{n}_clear_of_the_cutout_and_the_home_bar", both(s) and all(x[0] >= l and x[2] <= vp[0] - l and x[3] <= vp[1] - b_ - 17 for x in s["boxes"]), s["boxes"]); await ctx.close()

        async def s_more():   # the sizes between, a tablet and a computer
            for vp in ((360, 640), (375, 553), (390, 664), (430, 932), (768, 1024), (1280, 800)):
                ctx, pg = await page(vp, wind=True); s = await st(pg, 700); await shot(pg, f"7_{vp[0]}x{vp[1]}"); fits(f"7_{vp[0]}x{vp[1]}", s); await ctx.close()

        async def s_low():   # far too low: the panel scrolls, and nothing lies on anything
            for vp in ((360, 400), (568, 232)):
                ctx, pg = await page(vp); s = await st(pg); await shot(pg, f"7_{vp[0]}x{vp[1]}"); check(f"7_{vp[0]}x{vp[1]}_too_low_touches_nothing", s["dash"] and not s["touch"] and s["nav"][3] <= s["H"], [s["touch"], s["nav"], s["shown"]])
                await pg.evaluate("document.querySelector('#navDash').scrollTop = 9999"); await pg.wait_for_timeout(200); r = await pg.evaluate("[document.querySelectorAll('.nd')[8].getBoundingClientRect().bottom, document.querySelector('#navDash').getBoundingClientRect().bottom]"); check(f"7_{vp[0]}x{vp[1]}_the_last_tile_can_be_reached", r[0] <= r[1] + 1, r); await ctx.close()

        async def s_review():   # what a fresh reviewer found (Dec 24)
            sf = "document.querySelector('#sfPos').textContent"; BIG = "document.documentElement.style.cssText += '; -webkit-text-size-adjust: 130%; text-size-adjust: 130%'"
            ctx, pg = await page(cross=True); await pg.evaluate("void sfcT.map.setView([33.47, -117.75], 11, { animate: false })"); await pg.tap('#ndSpot'); await pg.wait_for_timeout(500); t = await pg.evaluate(sf); check("10_with_the_crosshair_on_it_still_saves_the_boats_place", "33° 26.670′ N" in t and "your GPS position" in t, t); await ctx.close()
            # GPS that answers when the test says: one card at most, and never over what was opened meanwhile
            HOLD = "(() => { window.__held = []; navigator.geolocation.getCurrentPosition = ok => { __held.push(ok); }; window.__ans = (a, b, acc = 6) => { for (const ok of __held.splice(0)) ok({ coords: { latitude: a, longitude: b, accuracy: acc, speed: 0, heading: null }, timestamp: Date.now() }); }; })()"
            ctx, pg = await page(); await pg.evaluate(HOLD); await pg.clock.fast_forward(45000); await pg.wait_for_timeout(300); await press(pg, '#ndSpot'); await press(pg, '#ndSpot'); n = await pg.evaluate("__held.length"); await press(pg, '#ndCatch', 900); await pg.evaluate("__ans(33.44, -117.7)"); await pg.wait_for_timeout(500)
            check("10_two_taps_look_once", n == 1, n); check("10_a_late_answer_opens_no_card_under_the_form", await see(pg, '#logForm') and not await see(pg, '#spotForm')); await ctx.close()
            ctx, pg = await page(); await pg.evaluate(HOLD); await pg.clock.fast_forward(45000); await pg.wait_for_timeout(300); await press(pg, '#ndSpot'); await pg.evaluate("__ans(33.44, -117.7, 4000)"); await pg.wait_for_timeout(500); t = await pg.evaluate(sf); check("10_a_rough_position_says_so", await see(pg, '#spotForm') and re.search(r"your GPS position, within about [\d.]+ nm", t), t)
            await pg.wait_for_timeout(700); await pg.tap('#sfClose'); await pg.wait_for_timeout(200); f = await pg.evaluate("document.activeElement.id"); check("10_closing_the_spot_card_gives_the_keyboard_back", f == 'ndSpot', f); await pg.evaluate("document.querySelector('#ndCatch').focus()"); await pg.keyboard.press('Enter'); await pg.wait_for_timeout(900); await pg.tap('#lfClose'); await pg.wait_for_timeout(200); f = await pg.evaluate("document.activeElement.id"); check("10_and_the_catch_form", f == 'ndCatch', f); await ctx.close()
            # a recording never lies across the last line's words
            OVER = "(() => { const m = document.querySelector('.nd-more'), p = document.querySelector('#recPill'), v = getComputedStyle(m).visibility !== 'hidden' && m.checkVisibility() && m.textContent.trim(); if (!v || !p.checkVisibility()) return ''; const r = document.createRange(); r.selectNodeContents(m); const a = r.getBoundingClientRect(), b = p.getBoundingClientRect(); return a.left < b.right && b.left < a.right && a.top < b.bottom - 1 && b.top < a.bottom - 1 ? 'over' : ''; })()"
            for vp, big in (((320, 568), False), ((320, 568), True), ((360, 640), True), ((375, 667), True), ((390, 844), False)):
                ctx, pg = await page(vp, wind=True); await pg.evaluate(BIG) if big else None; await fix(pg, 33.43, -117.696, 5, 170, 4000); await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(700); await quiet(pg)
                PILL = "(() => { const p = document.querySelector('#recPill').getBoundingClientRect(); return ['#navFull', '#ndAct button', '#navDash', '#wxBar'].filter(q => { const e = document.querySelector(q); if (!e || !e.checkVisibility()) return false; const r = e.getBoundingClientRect(); return r.left < p.right - 1 && p.left < r.right - 1 && r.top < p.bottom - 1 && p.top < r.bottom - 1; }); })()"
                for w in ('rough', 'ok'):
                    if w == 'ok': await fix(pg, *A)
                    await st(pg, 700); o = await pg.evaluate(PILL); check(f"10_{vp[0]}{'_big' if big else ''}_{w}_the_recording_covers_nothing", not o, o); await shot(pg, f"10_{vp[0]}{'_big' if big else ''}_rec_{w}")
                s = await st(pg, 100)
                check(f"10_{vp[0]}{'_big' if big else ''}_the_recording_isnt_on_the_last_line", bool(s["rec"]) and not await pg.evaluate(OVER), s["rec"]); await shot(pg, f"10_{vp[0]}{'_big' if big else ''}_rec"); await ctx.close()
            # sideways: the saved card leaves the steering words alone; the two buttons stay while the last line can give way
            for vp in ((568, 320), (667, 375), (844, 390)):
                ctx, pg = await page(vp); await press(pg, '#ndCatch', 900); await drawn(pg); await pg.tap('#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]'); await until(pg, "document.querySelector('#logForm').hidden && !document.querySelector('#savedCard').hidden", 4000); s = await st(pg, 700); await shot(pg, f"10_{vp[0]}_saved"); r = await pg.evaluate("(() => { const c = document.querySelector('#savedCard').getBoundingClientRect(); return [c.left, c.top, c.right, c.bottom, innerWidth, innerHeight]; })()")
                check(f"10_{vp[0]}_the_saved_card_leaves_the_steering", s["steer"] >= 95 and r[0] >= 0 and r[2] <= r[4] and r[1] >= 0 and r[3] <= r[5], [s["steer"], r]); await ctx.close()
            for vp, big, wind in (((667, 375), False, True), ((667, 375), True, False), ((844, 390), True, True), ((932, 430), True, True)):
                n = f"10_{vp[0]}{'_big' if big else ''}{'_wind' if wind else ''}"; ctx, pg = await page(vp, wind=wind); await pg.evaluate(BIG) if big else None; await pg.evaluate("(() => { const s = document.querySelector('#stamp'); s.style.minHeight = s.offsetHeight + 17 + 'px'; })()") if not big else None
                await fix(pg, 33.43, -117.696, 5, 170, 4000); s = await st(pg, 700); await shot(pg, n); check(f"{n}_the_buttons_stay", both(s) and not s["touch"], [s["shown"], s["touch"], s["scrolls"]]); cut = await pg.evaluate("[...document.querySelectorAll('#ndAct button')].filter(b => { const r = document.createRange(); r.selectNodeContents(b.querySelector('span:last-child') || b); const a = r.getBoundingClientRect(), q = b.getBoundingClientRect(); return a.right > q.right + .5 || a.left < q.left - .5; }).map(b => b.id)"); check(f"{n}_their_words_fit", not cut, cut)
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_looks():   # orange and paper, with an ink edge and the map's own pictures; readable; red in Night vision
            JS = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), red = getComputedStyle(document.querySelector('#ndAct') || document.body).filter.includes('sdnv'), seen = c => { const [r, g, b] = rgb(c); return red ? [Math.min(255, r + .7152 * g + .0722 * b), .12 * r + .0858 * g + .0087 * b, 0] : [r, g, b]; };
              const lum = c => { const [r, g, b] = seen(c).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, ratio = (a, b) => { a = lum(a); b = lum(b); return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2); }, g = (s, k) => { const e = document.querySelector(s); return e ? getComputedStyle(e)[k] : 'rgb(0, 0, 0)'; };
              const probe = document.createElement('i'); probe.style.color = 'var(--sd-panel)'; document.body.append(probe); const paper = getComputedStyle(probe).color; probe.remove();
              const o = { red, paper, map: [g('#btnCatch', 'backgroundColor'), g('#btnCatch', 'color')], edge: g('#btnCatch', 'borderTopColor') }; for (const k of ['ndCatch', 'ndSpot']) { const e = '#' + k, c = document.querySelector(e + ' .ic'); o[k] = { bg: g(e, 'backgroundColor'), ink: g(e, 'color'), ratio: ratio(g(e, 'color'), g(e, 'backgroundColor')), edge: g(e, 'borderTopColor'), w: parseFloat(g(e, 'borderTopWidth')), ic: c ? c.className : '', art: c ? getComputedStyle(c).maskImage || getComputedStyle(c).webkitMaskImage : '', icw: c ? c.getBoundingClientRect().width : 0 }; }
              o.arts = ['#btnCatch .ic', '#btnSpot .ic'].map(s => getComputedStyle(document.querySelector(s)).maskImage || getComputedStyle(document.querySelector(s)).webkitMaskImage); return o; })()"""
            for look in ('day', 'night', 'sun', 'nv'):
                ctx, pg = await page(look=look); await st(pg); await shot(pg, f"8_{look}"); o = await pg.evaluate(JS); c, s = o["ndCatch"], o["ndSpot"]
                check(f"8_{look}_log_catch_is_the_maps_orange", c["bg"] == o["map"][0] and c["ink"] == o["map"][1], [c, o["map"]]); check(f"8_{look}_save_spot_is_on_the_panels_color", s["bg"] == o["paper"] and s["bg"] != c["bg"], [s, o["paper"]])
                check(f"8_{look}_an_edge_like_the_maps_buttons", all(x["w"] >= 2 and x["edge"] == o["edge"] for x in (c, s)), [c, s, o["edge"]]); check(f"8_{look}_they_read", c["ratio"] >= 4.5 and s["ratio"] >= 4.5, [c["ratio"], s["ratio"]])
                check(f"8_{look}_the_maps_own_pictures", 'ic-catch' in c["ic"] and 'ic-mark' in s["ic"] and [c["art"], s["art"]] == o["arts"] and c["icw"] >= 28 and s["icw"] >= 28, [c["ic"], s["ic"], c["icw"]]); check(f"8_{look}_red_only_in_night_vision", bool(await pg.query_selector('#ndAct')) and o["red"] == (look == 'nv'), o["red"]); await ctx.close()
            ctx, pg = await page(); w = await pg.evaluate("(document.querySelector('#ndAct') || document.body).innerText"); check("8_no_words_about_going", 'Log catch' in w and not re.search(r'\b(go|no-go|safe)\b', w, re.I), w[:200])
            h = await pg.evaluate("[...document.querySelectorAll('#ndAct button')].map(b => [b.type, b.getAttribute('aria-label') || b.innerText.replace(/\\s+/g, ' ').trim()])"); check("8_said_aloud_as_written", h == [["button", "Log catch"], ["button", "Save spot"]], h); await ctx.close()

        jobs = [(f.__name__, f, ()) for f in (s_do, s_habit, s_double, s_when, s_safe, s_more, s_low, s_target, s_follow, s_looks, s_review)] + [(f.__name__, f, (vp,)) for f in (s_sizes, s_wind, s_anchor) for vp in SIZES]; sem = asyncio.Semaphore(3)
        async def run(name, f, a):
            if ONLY and name not in ONLY: return
            async with sem:
                try: await f(*a)
                except Exception as e: check(f"{name}{a or ''}_ran", False, str(e)[:400])
        await asyncio.gather(*(run(*j) for j in jobs))
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
