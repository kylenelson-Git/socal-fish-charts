"""End asks before it stops Go To, and a new Go to over a running course can be undone (requirement: the spec's "End asks before it stops Go To"; Kyle, Dec 25, 2026).
Every position here is invented.
    python3 tools/run_gate.py --only test_goto_end.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_goto_end.py [s_sizes ...])"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get('GOTO_SHOTS', '/tmp/goto-end-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: 12:15 PM Pacific
SIZES = [(390, 844), (375, 667), (320, 568), (844, 390), (568, 320), (932, 430), (820, 1180)]
A, T, T2 = (33.4445, -117.6990), (33.4115, -117.692), (33.38, -117.72)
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
# the card, what it stands on, and the course as the phone keeps it
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.checkVisibility({ visibilityProperty: true }) && e.getBoundingClientRect().height > 0, box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v * 10) / 10); };
  const hit = (a, b) => a[0] < b[2] - .5 && b[0] < a[2] - .5 && a[1] < b[3] - .5 && b[1] < a[3] - .5, ask = $('#navAsk'), up = vis(ask), btns = up ? [...ask.querySelectorAll('button')] : [], card = up ? box(ask) : null;
  const reach = e => { const b = e.getBoundingClientRect(); let n = 0; for (let i = 0; i < 100; i++) { const h = document.elementFromPoint(b.left + b.width * (i % 10 + .5) / 10, b.top + b.height * (Math.floor(i / 10) + .5) / 10); if (h && (h === e || e.contains(h))) n++; } return n; };
  const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).map(Number).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, ratio = (a, b) => { a = lum(a); b = lum(b); return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(1); }, cs = e => getComputedStyle(e), solid = e => cs(e).backgroundColor === 'rgba(0, 0, 0, 0)' ? cs(ask).backgroundColor : cs(e).backgroundColor;
  const numbers = [...document.querySelectorAll('#navbar :is(.nd, .nd-steer, .nd-msg, .nd-more, .navnums, .navsub)')].filter(vis), to = JSON.parse(localStorage.getItem('sfc.navTo') || 'null');
  return { up, tight: !!ask && ask.classList.contains('tight'), q: up ? $('#navAskQ').textContent : '', words: btns.map(b => b.textContent), card, boxes: btns.map(box), reach: btns.map(reach), px: btns.map(b => parseFloat(cs(b).fontSize)), wide: btns.filter(b => b.scrollWidth > b.clientWidth + 1).length,
    on: up ? numbers.filter(e => { const c = box(e), n = box($('#navbar')); return hit(card, [c[0], Math.max(c[1], n[1]), c[2], Math.min(c[3], n[3])]); }).map(e => e.className) : [], numbers: numbers.length, low: box($('#low')), nav: vis($('#navbar')) ? box($('#navbar')) : null, end: vis($('#navEnd')) ? box($('#navEnd')) : null, act: vis($('#ndCatch')), tools: vis($('#btnLayers')),
    ratio: btns.map(b => ratio(cs(b).color, solid(b))).concat(up ? [ratio(cs($('#navAskQ')).color, cs(ask).backgroundColor)] : []), apart: btns.length > 1 ? ratio(solid(btns[1]), cs(ask).backgroundColor) : 0, filter: up ? cs(ask).filter : '', focus: document.activeElement && document.activeElement.id,
    course: to && [to.lat, to.lon], from: to && to.from, hid: !!(to && to.hid), dist: (document.querySelectorAll('#navDash .nd b')[3] || {}).textContent, name: $('#navName').textContent, W: innerWidth, H: innerHeight }; })()"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(vp=(390, 844), look='day', go=True, wide=False, **state):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=vp[0] < 1000, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            st0 = {"port": 2, "mode": "temps", "speed": 20, "navDash": True, "screen": "night" if look == "nv" else look, "nightRed": look == "nv", **state}
            keep = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps(st0)}
            await ctx.add_init_script(GPS + f"if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(keep)})) localStorage.setItem(k, v);")
            pg = await ctx.new_page(); pg.set_default_timeout(6000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300])); await pg.clock.install(time=FIX)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await load(pg)
            if wide: await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's machine has wider letters
            if go: await fix(pg, *A); await steer(pg)
            return ctx, pg
        async def load(pg, again=False):
            await (pg.reload(wait_until="domcontentloaded", timeout=60000) if again else pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000)); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "!!sfcT.layers.ready()", 20000); await pg.wait_for_timeout(400)
        async def until(pg, js, ms=9000):
            for _ in range(ms // 100):
                if await pg.evaluate(js): return True
                await pg.wait_for_timeout(100)
            return False
        async def fix(pg, *a, ms=250): await pg.evaluate("a => window.__fix(...a)", list(a)); await pg.wait_for_timeout(ms)
        async def steer(pg, at=T):   # the way a person starts it: tap the map, then Go to
            await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(at)); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def st(pg, ms=250): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=600): await pg.evaluate("s => { const e = document.querySelector(s); if (e) e.click(); }", sel); return await st(pg, ms)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        near = lambda a, c: bool(a) and abs(a[0] - c[0]) < 1e-4 and abs(a[1] - c[1]) < 1e-4
        END = ["Yes, end", "Keep going"]

        async def s_ask():   # what each answer does
            ctx, pg = await page(); s = await st(pg); check("1_no_card_without_a_tap", not s["up"] and near(s["course"], T), s["course"])
            s = await press(pg, "#navEnd"); check("1_end_asks", s["up"] and s["q"] == "End navigation?" and s["words"] == END and near(s["course"], T) and s["nav"], [s["q"], s["words"], s["course"]]); check("1_the_safe_answer_has_the_focus", s["focus"] == "navAskNo", s["focus"])
            check("1_it_takes_the_two_buttons_place", s["up"] and not s["act"] and not s["tools"], [s["act"], s["tools"]]); d = s["dist"]; await fix(pg, 33.43, -117.696); s = await st(pg); check("1_the_numbers_keep_updating_behind_it", s["up"] and s["dist"] != d, [d, s["dist"]])
            s = await press(pg, "#navAskNo"); check("1_keep_going_keeps_the_course", not s["up"] and near(s["course"], T) and s["nav"] and s["act"] and s["tools"], [s["up"], s["course"], s["act"]])
            await press(pg, "#navEnd"); await pg.keyboard.press("Escape"); s = await st(pg); check("1_escape_keeps_the_course", not s["up"] and near(s["course"], T) and s["focus"] == "navEnd", [s["up"], s["focus"]])
            await press(pg, "#navEnd"); s = await press(pg, "#navAskDo"); check("1_yes_ends_it", not s["up"] and s["course"] is None and not s["nav"] and s["tools"], [s["up"], s["course"], s["nav"]]); check("1_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_wait():   # no answer: it goes away and the course stays; a new tap starts the ten seconds again; a reload keeps the course
            ctx, pg = await page(); await press(pg, "#navEnd"); await pg.clock.run_for(8000); s = await st(pg); check("2_still_there_after_8_seconds", s["up"])
            s = await press(pg, "#navEnd"); await pg.clock.run_for(8000); s = await st(pg); check("2_a_new_tap_starts_again", s["up"]); await pg.clock.run_for(3000); s = await st(pg); check("2_gone_by_itself_with_the_course", not s["up"] and near(s["course"], T) and s["nav"] and s["act"], [s["up"], s["course"]])
            await press(pg, "#navEnd"); await load(pg, True); await until(pg, "!document.querySelector('#navbar').hidden"); s = await st(pg); check("2_a_reload_keeps_the_course_and_asks_nothing", near(s["course"], T) and s["nav"] and not s["up"], [s["course"], s["up"]])
            s = await press(pg, "#navEnd"); check("2_end_still_asks_after_a_reload", s["up"]); s = await press(pg, "#navFull"); check("2_full_map_puts_the_question_away", not s["up"] and near(s["course"], T) and s["hid"], [s["up"], s["hid"]]); check("2_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_double():   # a wet finger: two or three quick taps where End was never end the course
            for vp in SIZES:
                ctx, pg = await page(vp); s = await st(pg); x = s["end"]; at = ((x[0] + x[2]) / 2, (x[1] + x[3]) / 2)
                for gaps in ((90,), (90, 90), (700,)):
                    await pg.touchscreen.tap(*at)
                    for g in gaps: await pg.wait_for_timeout(g); await pg.touchscreen.tap(*at)
                    s = await st(pg, 700); check(f"3_{vp[0]}_taps_{len(gaps) + 1}_{gaps[0]}_keep_the_course", near(s["course"], T) and bool(s["nav"]), s["course"])
                    if s["up"]: await press(pg, "#navAskNo")
                await pg.evaluate("(() => { document.querySelector('#navEnd').click(); const e = document.querySelector('#navAskDo'); if (e) e.click(); })()"); s = await st(pg); check(f"3_{vp[0]}_no_answer_taken_in_the_first_half_second", s["up"] and near(s["course"], T), [s["up"], s["course"]]); await pg.wait_for_timeout(500); await press(pg, "#navAskNo")   # (a tap right after a save is ignored on purpose, and so is one in the card's first half second)
                if vp[1] > 480:   # Go to stands low on the screen too: its second tap neither undoes the change nor takes the way back away
                    for gap in (300, 700):
                        for turn in range(5):   # (the app ignores the card's buttons for one second after Go to. Taps that a slow machine set further apart than that are no wet finger: once more)
                            await fix(pg, *A); at2 = T2 if near((await st(pg))["course"], T) else T; await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(at2)); await pg.wait_for_timeout(700); g = await pg.evaluate("(() => { const b = document.querySelector('#goIt').getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()")
                            await pg.evaluate("window.__taps || addEventListener('touchstart', () => __taps.push(performance.now()), true); window.__taps = []")
                            await pg.touchscreen.tap(*g); await pg.wait_for_timeout(gap); await pg.touchscreen.tap(*g); s = await st(pg, 300); apart = await pg.evaluate("__taps[1] - __taps[0]")
                            if apart < 950 or turn == 4: break
                            if s["up"]: await pg.wait_for_timeout(800); await press(pg, "#navAskNo")
                        check(f"3_{vp[0]}_go_to_tapped_twice_{gap}_keeps_the_new_spot_and_undo", near(s["course"], at2) and s["up"] and s["words"][:1] == ["Undo"], [s["course"], s["words"]]); undo = s["boxes"][0] if s["boxes"] else [0, 0, 0, 0]
                        check(f"3_{vp[0]}_undo_is_not_where_go_to_was_{gap}", s["up"] and not (undo[0] - 8 < g[0] < undo[2] + 8 and undo[1] - 8 < g[1] < undo[3] + 8), [g, undo]); await pg.wait_for_timeout(800); await press(pg, "#navAskNo")
                check(f"3_{vp[0]}_no_errors", not pg.errs, pg.errs); await ctx.close()

        def looks(n, s):
            side = s["H"] <= 480 and s["W"] >= 480; h = 44 if side else 56 if s["tight"] else 64
            check(f"{n}_covers_no_steering_number", s["up"] and s["numbers"] >= 2 and not s["on"], [s["on"], s["card"], s["numbers"]])
            check(f"{n}_big_and_in_reach", s["up"] and all(x[3] - x[1] >= h and x[2] - x[0] >= 110 for x in s["boxes"]) and all(r >= 95 for r in s["reach"]) and all(x >= 18 for x in s["px"]) and not s["wide"], [s["boxes"], s["reach"], s["px"], s["wide"]])
            check(f"{n}_on_the_screen", s["up"] and s["card"][0] >= 0 and s["card"][2] <= s["W"] and s["card"][1] >= 0 and s["card"][3] <= (s["H"] if s["tight"] else s["low"][1]) + .5, [s["card"], s["low"]])
        async def s_sizes():
            for vp in SIZES:
                for dash in (True, False):
                    ctx, pg = await page(vp, wide=vp == (320, 568), navDash=dash); s = await press(pg, "#navEnd"); n = f"4_{vp[0]}_{'big' if dash else 'small'}"; await shot(pg, n); looks(n, s); check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_looks():
            for look in ('day', 'sun', 'night', 'nv'):
                ctx, pg = await page(look=look); s = await press(pg, "#navEnd"); await shot(pg, f"5_{look}"); looks(f"5_{look}", s)
                check(f"5_{look}_words_can_be_read", s["up"] and all(r >= 4.5 for r in s["ratio"]), s["ratio"]); check(f"5_{look}_keep_going_stands_out", s["up"] and s["apart"] >= 4.5, s["apart"])
                if look == 'nv': check("5_nv_goes_through_the_red_filter", "sdnv" in s["filter"], s["filter"])
                await ctx.close()

        async def s_larger():   # the phone's text set larger, and wider letters
            for vp in ((390, 844), (320, 568), (844, 390), (568, 320)):
                for wide in (False, True):
                    ctx, pg = await page(vp, wide=wide); await pg.evaluate("document.documentElement.style.cssText += '; -webkit-text-size-adjust: 130%; text-size-adjust: 130%'"); await pg.wait_for_timeout(300)
                    s = await press(pg, "#navEnd"); n = f"8_{vp[0]}{'_wide' if wide else ''}"; await shot(pg, n); looks(n, s); check(f"{n}_the_tight_card_only_where_it_must", s["tight"] == (vp == (320, 568)), s["tight"])
                    cut = await pg.evaluate("[...document.querySelectorAll('#navAsk button, #navAskQ')].filter(e => { const r = document.createRange(); r.selectNodeContents(e); const a = r.getBoundingClientRect(), c = e.getBoundingClientRect(); return e.scrollWidth > e.clientWidth + 1 || a.left < c.left - .5 || a.right > c.right + .5 || a.top < c.top - 1.5 || a.bottom > c.bottom + 1.5; }).map(e => e.textContent)"); check(f"{n}_no_word_cut", s["up"] and not cut, cut); await ctx.close()

        async def s_change():   # a new Go to over a running course: at once, with Undo
            ctx, pg = await page(); await fix(pg, *A); s = await st(pg); check("6_the_first_go_to_shows_no_card", not s["up"]); start = s["from"]; await fix(pg, 33.43, -117.696); await steer(pg, T2); s = await st(pg, 1100); await shot(pg, "6_change")
            check("6_another_spot_changes_it_and_says_so", s["up"] and near(s["course"], T2) and s["q"].startswith("Changed to ") and s["name"] in s["q"] and s["words"] == ["Undo", "OK"], [s["q"], s["words"], s["course"]]); looks("6_change", s)
            s = await press(pg, "#navAskDo"); check("6_undo_has_the_first_course_back", not s["up"] and near(s["course"], T) and bool(start) and s["from"] == start and s["nav"], [s["course"], s["from"], start])
            await steer(pg, T2); await st(pg, 1100); s = await press(pg, "#navAskNo"); check("6_ok_keeps_the_new_one", not s["up"] and near(s["course"], T2), s["course"])
            await steer(pg, T); await pg.clock.run_for(11000); s = await st(pg); check("6_no_answer_keeps_the_new_one", not s["up"] and near(s["course"], T), [s["up"], s["course"]])
            await steer(pg, T); s = await st(pg); check("6_the_same_spot_again_says_nothing", not s["up"] and near(s["course"], T), s["q"])
            await steer(pg, T2); await st(pg, 600); s = await press(pg, "#navEnd"); check("6_end_over_that_card_asks", s["words"] == END and near(s["course"], T2), s["words"]); s = await press(pg, "#navAskDo"); check("6_and_yes_ends_it_not_undoes_it", s["course"] is None and not s["nav"], s["course"])
            await steer(pg, T); s = await st(pg); check("6_a_go_to_after_the_end_shows_no_card", not s["up"] and near(s["course"], T), s["q"])
            await press(pg, "#navFull"); await steer(pg, T2); await st(pg, 1100); s = await press(pg, "#navAskDo"); check("6_undo_gives_a_hidden_panel_back_hidden", near(s["course"], T) and s["hid"] and not s["nav"] and s["focus"] == "navBack", [s["course"], s["hid"], s["nav"], s["focus"]]); check("6_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_company():   # with a card, a page or the spot panel up
            ctx, pg = await page(); await press(pg, "#ndSpot"); s = await press(pg, "#navEnd"); await shot(pg, "7_card"); check("7_a_card_is_open", await pg.evaluate("document.querySelector('#spotForm').checkVisibility()")); looks("7_over_a_card", s); s = await press(pg, "#navAskNo"); check("7_the_card_is_still_there", await pg.evaluate("document.querySelector('#spotForm').checkVisibility()") and near(s["course"], T)); await press(pg, "#sfClose")
            await press(pg, "#ndCatch", 900); await press(pg, '#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]', 200); ok = await until(pg, "document.querySelector('#logForm').hidden && !document.querySelector('#savedCard').hidden"); await pg.wait_for_timeout(900); s = await press(pg, "#navEnd"); check("7_a_fish_was_just_saved", ok); looks("7_over_the_saved_card", s)
            await pg.evaluate("document.querySelector('#map').focus()"); await pg.keyboard.press("Escape"); s = await st(pg); check("7_escape_works_from_anywhere", not s["up"] and near(s["course"], T), s["up"]); await press(pg, "#svClose")
            await press(pg, "#navEnd"); await pg.evaluate("location.hash = '#log'"); await pg.wait_for_timeout(700); s = await st(pg); check("7_out_of_reach_under_a_page", not s["up"] and await pg.evaluate("document.body.dataset.sec") == "log", s["up"])
            await pg.evaluate("(() => { const e = document.querySelector('#navAskDo'); e.focus(); return document.activeElement === e; })()") and check("7_yes_cannot_be_reached_under_a_page", False); s = await st(pg); await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(700); await press(pg, "#navEnd"); await pg.evaluate("document.querySelector('#brandHome').click()"); await pg.wait_for_timeout(700); h = await st(pg); check("7_out_of_reach_under_home", not h["up"] and await pg.evaluate("document.querySelector('#home').checkVisibility()"), h["up"])
            check("7_the_course_is_kept_under_a_page", near(s["course"], T), s["course"]); check("7_no_errors_first", not pg.errs, pg.errs); await ctx.close()
            for vp in ((390, 844), (844, 390)):
                ctx, pg = await page(vp); n = f"7_{vp[0]}"; await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(T2)); await pg.wait_for_timeout(700); s = await press(pg, "#navEnd"); await shot(pg, f"{n}_spot"); looks(f"{n}_over_a_spot", s); await press(pg, "#navAskNo")
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_readings():
            # The dashboard must use this fix for depth and the same bay rule as a tap.
            ctx, pg = await page(go=False)
            await pg.evaluate("""() => {
                const d = sfcT.depthLoader;
                window.sampleFt = 84;
                d.peek = () => sampleFt == null ? null : {ft: sampleFt};
                d.sample = g => g.ft;
                d.get = () => new Promise(resolve => { window.depthReply = resolve; });
                const grid = {name:'2 km', nx:3, ny:3, lat0:32.69, lon0:-117.20, dlat:.02, dlon:.02,
                    nu:'i8:'+btoa(String.fromCharCode(...Array(9).fill(45))),
                    nv:'i8:'+btoa(String.fromCharCode(...Array(9).fill(0))),
                    nowHours:1, nowEnd:'2026-12-11T20:00Z'};
                sfcT.lr.setCur({built:grid.nowEnd, grids:[grid]});
            }""")
            await fix(pg, *A)
            await steer(pg)
            depth = pg.locator('#navDash .nd b').last
            await depth.wait_for()
            check("dashboard_known_depth", await depth.inner_text() == '84')
            await pg.evaluate("window.sampleFt = null")
            for meters in (40, 210, 390, 410):
                await pg.clock.fast_forward(2000)
                await fix(pg, A[0] + meters / 111200, A[1])
                value = await depth.inner_text()
                check(f"dashboard_no_previous_depth_at_{meters}m", value == '…', value)
            await pg.evaluate("window.depthReply({ft:42})")
            await pg.clock.fast_forward(1500)
            await fix(pg, A[0] + 410 / 111200, A[1])
            check("late_sample_stays_at_its_original_position", await depth.inner_text() == '…')
            await pg.evaluate("window.sampleFt = 17")
            await pg.clock.fast_forward(2100)
            await fix(pg, A[0] + 421 / 111200, A[1])
            check("dashboard_new_depth", await depth.inner_text() == '17')
            more = pg.locator('#navDash .nd-more')
            await pg.clock.fast_forward(2100)
            await fix(pg, 32.71, -117.17)
            outside = await more.inner_text()
            check("dashboard_coastal_current", "0.9 kn" in outside, outside)
            await pg.clock.fast_forward(2100)
            await fix(pg, 32.71, -117.18)
            inside = await more.inner_text()
            await pg.evaluate("void sfcT.map.fire('click', {latlng:L.latLng(32.71,-117.18)})")
            tap = await pg.locator("#rdCur").inner_text()
            check("tap_identifies_bay", "tide sets the flow" in tap, tap)
            check("dashboard_no_coastal_radar_in_bay", "Current " not in inside and "GPS" in inside, inside)
            check("dashboard_no_errors", not pg.errs, pg.errs)
            await ctx.close()

        for f in (s_readings, s_ask, s_wait, s_double, s_sizes, s_looks, s_larger, s_change, s_company):
            if not ONLY or f.__name__ in ONLY: await f()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print("FAILS:", fails or "none"); sys.exit(1 if fails else 0)

asyncio.run(main())
