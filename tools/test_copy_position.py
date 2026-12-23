"""Copy my position from the map (spec: "Copy my position from the map"; Kyle, Dec 23, 2026).
One tap on the boat copies its GPS position, in degrees and decimal minutes, and a short card shows what was copied. An old, rough or lost position is
never copied as a current one. Every position here is made up.
    python3 tools/run_gate.py --only test_copy_position.py"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('COPY_SHOTS', '/tmp/copy-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
A, B, T = (33.4115, -117.6920), (33.4215, -117.7020), (33.3950, -117.6800)
TXT, TXTB = "33°24.690'N 117°41.520'W", "33°25.290'N 117°42.120'W"
# a GPS the test drives, which feeds every part of the app that is listening, as a phone does; and a clipboard that can refuse
MOCK = """(() => { const on = new Map(); let n = 0, last = null; window.__asked = 0; window.__once = null;
  const g = { watchPosition(a, b) { const k = ++n; on.set(k, [a, b]); if (last) setTimeout(() => on.has(k) && a(last), 0); return k; }, clearWatch(k) { on.delete(k); },
    getCurrentPosition(a, b, o) { window.__asked++; window.__opts = o; setTimeout(() => { if (window.__once === 'wait') return; if (window.__once) a(window.__once); else b({ code: window.__code || 3 }); }, 20); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  const pos = window.__pos = (lat, lon, accuracy = 6, old = 0, speed = 0.2, heading = 170) => ({ coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() - old });
  window.__fix = (...a) => { last = pos(...a); for (const [f] of [...on.values()]) f(last); last = null; }; window.__keep = (...a) => { last = pos(...a); for (const [f] of [...on.values()]) f(last); };
  window.__err = code => { for (const [, f] of [...on.values()]) f({ code }); };
  window.__clip = 'before'; window.__mode = 'ok'; const c = { writeText: t => window.__mode === 'refuse' ? Promise.reject(new Error('no')) : window.__mode === 'hang' ? new Promise(() => {}) : (window.__clip = t, Promise.resolve()), readText: () => Promise.resolve(window.__clip) };
  Object.defineProperty(Navigator.prototype, 'clipboard', { get: () => c }); })();"""
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', $ = s => document.querySelector(s), box = s => { const e = typeof s === 'string' ? $(s) : s; if (!vis(e)) return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v)); };
  const rd = $('#readout'), me = vis(rd) && rd.classList.contains('me'), txt = s => vis($(s)) ? $(s).innerText.replace(/\\s+/g, ' ').trim() : '', words = me ? [...rd.querySelectorAll('*')].filter(e => vis(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())) : [];
  const size = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); }, cut = words.filter(e => { const r = size(e), p = rd.getBoundingClientRect(), b = (e.closest('button') || e).getBoundingClientRect(); return r.right > Math.min(p.right, b.right) + 1 || r.left < p.left - 1 || r.bottom > p.bottom + 1 || r.top < p.top - 1; }).map(e => e.textContent);
  const reach = e => { if (!vis(e)) return 0; const b = e.getBoundingClientRect(); let n = 0; for (let i = 0; i < 25; i++) { const h = document.elementFromPoint(b.left + b.width * (i % 5 + .5) / 5, b.top + b.height * (Math.floor(i / 5) + .5) / 5); if (h && (h === e || e.contains(h))) n++; } return n * 4; };
  return { W: innerWidth, H: innerHeight, me, spot: vis(rd) && !me ? rd.innerText.replace(/\\s+/g, ' ') : '', card: box(rd), text: me ? txt('#readout') : '', head: txt('.mest'), why: txt('.mewhy'), at: txt('.mepos'), sub: txt('.mesub'), age: txt('#meAge'), go: txt('#meGo'), goBox: box('#meGo'), hereBox: box('#meHere'), x: box('#readout .x'), reach: me ? ['#meGo', '#meHere', '#readout .x'].map(s => reach($(s))) : [],
    cut, clip: window.__clip, asked: window.__asked, tools: [...document.querySelectorAll('#tools button')].map(e => e.id).join(), boat: box('.boat'), boats: document.querySelectorAll('.boat').length, toast: txt('#toast'), loc: vis($('#locCard')), nav: box('#navbar'), back: box('#navBack'), rec: box('#recPill'), low: box('#low'), home: box('#brandHome'), stamp: box('#stamp'), form: txt('#sfPos'),
    scrolls: rd.scrollHeight > rd.clientHeight + 1, over: document.documentElement.scrollWidth > innerWidth }; })()"""
# every word on the card against what's behind it, as Night vision's red filter shows both
INK = """(() => { const rgb = s => { const c = s.match(/[\\d.]+/g).map(Number); return c.length < 4 ? [...c, 1] : c; }, lum = c => { const [r, g, b] = c.map(v => { v = Math.min(255, v) / 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bar = document.querySelector('#readout'), red = getComputedStyle(bar).filter.includes('sdnv'), seen = ([r, g, b]) => red ? [r + .7152 * g + .0722 * b, .12 * r + .0858 * g + .0087 * b, 0] : [r, g, b];
  const back = e => { const c = rgb(getComputedStyle(e).backgroundColor); return c[3] >= 1 || e === bar ? c.slice(0, 3) : back(e.parentElement); };
  return [...bar.querySelectorAll('*')].filter(e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const a = lum(seen(rgb(getComputedStyle(e).color))), b = lum(seen(back(e))); return [e.textContent.trim().slice(0, 30), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }); })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, marks=(), sees=None):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(MOCK + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); "
                + f"localStorage.setItem('sfc.marks', {json.dumps(json.dumps(list(marks)))}); localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'speed': 20, 'navDash': False, **(state or {})}))}); }}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            if sees is not None: pg.on("request", lambda r: sees.append(r.url + ' ' + (r.post_data or '')))
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700); await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500); return ctx, pg, errs
        async def st(pg, ms=250): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def fix(pg, at, *a, ms=200): await pg.evaluate("a => window.__fix(...a)", [*at, *a]); return await st(pg, ms)
        async def js(pg, code, ms=300): await pg.evaluate(f"void ({code})"); return await st(pg, ms)
        async def see(pg, at, z=14, dy=0): return await js(pg, f"sfcT.map.stop().setView([{at[0]}, {at[1]}], {z}, {{ animate: false }}).panBy([0, {-dy}], {{ animate: false }})", 500)
        async def tap(pg, dx=0, dy=0, ms=350):   # a finger on the boat, or beside it
            c = await pg.evaluate("(() => { const e = document.querySelector('.boat'); if (!e) return null; const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2, innerWidth]; })()")
            if not c: return await st(pg, ms)
            await (pg.touchscreen.tap(c[0] + dx, c[1] + dy) if c[2] < 1000 else pg.mouse.click(c[0] + dx, c[1] + dy)); return await st(pg, ms)
        async def press(pg, sel, ms=300): await pg.click(sel, timeout=3000); return await st(pg, ms)
        async def locate(pg, at=A, *a): await js(pg, "document.querySelector('#btnLocate').click()", 100); await fix(pg, at, *a, ms=700); return await see(pg, at)
        async def steer(pg, at=A, dy=0): await js(pg, f"sfcT.map.fire('click', {{ latlng: L.latLng({T[0]}, {T[1]}) }})", 500); await pg.click('#goIt'); await fix(pg, at); return await see(pg, at, dy=dy)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()

        async def basics():   # 1, 2, 3 and 5
            ctx, pg, errs = await page(); s0 = await st(pg); await js(pg, "document.querySelector('#btnLocate').click()", 100); s = await fix(pg, A); check("locating_says_the_boat_can_be_tapped", "You’re here (±6 m)" in s["toast"] and "Tap the boat to copy your position" in s["toast"], s["toast"])
            s = await see(pg, A); check("no_new_button_on_the_map", s["tools"] == s0["tools"] and not s["me"], [s0["tools"], s["tools"]]); s = await tap(pg); await shot(pg, "390-copied")
            check("one_tap_copies_the_gps_position", s["clip"] == TXT, s["clip"]); check("and_says_so", s["me"] and s["head"] == "Copied", [s["me"], s["head"]]); check("the_position_is_shown", s["at"] == "33° 24.690′ N 117° 41.520′ W", s["at"])
            check("with_its_accuracy_and_age", "GPS ±6 m" in s["sub"] and s["age"] == "just now", s["sub"]); check("no_warning_on_a_good_one", not s["why"], s["why"])
            s = await js(pg, "document.querySelector('#readout .x').click()"); await pg.evaluate("window.__clip = 'before'"); s = await tap(pg, 9, -9); check("a_tap_off_the_middle_copies_the_boat_not_the_finger", s["clip"] == TXT, s["clip"])
            s = await fix(pg, B); check("the_card_keeps_what_was_copied", s["at"].startswith("33° 24.690′") and s["head"] == "Copied" and s["clip"] == TXT, [s["at"], s["clip"]]); await pg.clock.run_for(32000); s = await st(pg); check("and_its_age_counts_on", "3" in s["age"] and "seconds ago" in s["age"], s["age"])
            await fix(pg, B); s = await press(pg, "#meGo"); check("copy_again_takes_the_newest", s["clip"] == TXTB and s["at"].startswith("33° 25.290′") and s["head"] == "Copied", [s["clip"], s["at"]])
            hit_ = await pg.evaluate("t => sfcT.imp.parseLine(t)", TXT); check("it_pastes_back_as_the_same_place_with_no_name", hit_ and abs(hit_["lat"] - A[0]) < 1e-5 and abs(hit_["lon"] - A[1]) < 1e-5 and hit_["name"] == "", hit_)
            s = await press(pg, "#readout .x"); check("the_card_closes", not s["me"] and not s["spot"] and s["boats"] == 1, s["me"]); await close(ctx, "basics", errs)

        async def old():   # 4: an old position
            ctx, pg, errs = await page(); await locate(pg); await pg.clock.fast_forward(55000); await pg.evaluate("window.__clip = 'before'"); s = await tap(pg); check("under_a_minute_is_current", s["clip"] == TXT and "seconds ago" in s["age"], [s["clip"], s["age"]]); await press(pg, "#readout .x")
            await pg.evaluate("window.__clip = 'before'"); await pg.clock.fast_forward(240000); n = (await st(pg))["asked"]; s = await tap(pg); await shot(pg, "390-old"); check("an_old_position_is_not_copied", s["me"] and s["clip"] == "before" and s["head"] == "Not copied", [s["clip"], s["head"]])
            check("it_says_how_old", "4 minutes old" in s["why"] and s["go"] == "Copy anyway", [s["why"], s["go"]]); check("and_asks_the_phone_once", s["asked"] == n + 1 and (await pg.evaluate("window.__opts.maximumAge")) == 0 and "no new one yet" in s["why"], [n, s["asked"], s["why"]])
            await pg.clock.run_for(70000); s = await st(pg); check("its_age_counts_on", "5 minutes old" in s["why"] or "6 minutes old" in s["why"], s["why"]); check("without_asking_again", s["asked"] == n + 1, s["asked"])
            s = await press(pg, "#meGo"); check("copy_anyway_carries_its_time", s["clip"] == f"{TXT} (GPS from 12:15 PM)" and s["head"].startswith("Copied, with"), [s["clip"], s["head"]]); hit_ = await pg.evaluate("t => sfcT.imp.parseLine(t)", s["clip"]); check("which_still_pastes_as_the_place", hit_ and abs(hit_["lat"] - A[0]) < 1e-5 and abs(hit_["lon"] - A[1]) < 1e-5 and "GPS from" in hit_["name"], hit_)
            await pg.evaluate("window.__clip = 'before'"); s = await press(pg, "#meGo"); check("copy_again_with_nothing_newer_holds_it_again", s["clip"] == "before" and s["head"] == "Not copied", [s["clip"], s["head"]])
            s = await fix(pg, B); check("a_new_position_takes_its_place", s["head"] == "New position" and s["at"].startswith("33° 25.290′") and s["go"] == "Copy position" and s["clip"] == "before", [s["head"], s["at"], s["go"], s["clip"]]); s = await press(pg, "#meGo"); check("and_copies_clean", s["clip"] == TXTB and s["head"] == "Copied", s["clip"])
            await press(pg, "#readout .x"); await pg.evaluate("window.__clip = 'before'"); await pg.clock.fast_forward(200000); await pg.evaluate(f"window.__once = window.__pos({A[0]}, {A[1]})"); s = await tap(pg); check("the_phones_answer_shows_at_once", s["at"].startswith("33° 24.690′") and s["go"] == "Copy position" and s["clip"] == "before", [s["at"], s["go"], s["clip"]])
            await pg.clock.fast_forward(26 * 3600000); await pg.evaluate("window.__once = null"); await press(pg, "#readout .x"); await tap(pg); s = await press(pg, "#meGo"); check("yesterdays_carries_its_day", "Dec 11" in s["clip"], s["clip"])
            await press(pg, "#readout .x"); await pg.evaluate(f"window.__once = 'wait'"); s = await tap(pg); check("while_waiting_it_says_so", "Asking the phone" in s["why"], s["why"]); await close(ctx, "old", errs)

        async def rough():   # 4: rough, late, last seen, lost and blocked
            ctx, pg, errs = await page(); await locate(pg, A, 250); s = await tap(pg); await shot(pg, "390-rough"); check("a_rough_position_is_not_copied", s["me"] and s["clip"] == "before" and "rough" in s["why"] and "±250 m" in s["why"], [s["clip"], s["why"]]); s = await press(pg, "#meGo"); check("its_copy_says_rough", s["clip"] == f"{TXT} (rough GPS, ±250 m)", s["clip"])
            await press(pg, "#readout .x"); await pg.evaluate("window.__clip = 'before'"); await fix(pg, A, 100); s = await tap(pg); check("100_m_is_the_limit", s["clip"] == TXT and "±100 m" in s["sub"], [s["clip"], s["sub"]]); await press(pg, "#readout .x"); await pg.evaluate("window.__clip = 'before'")
            await fix(pg, A, 250, 300000); await pg.clock.fast_forward(240000); s = await tap(pg); check("old_and_rough_says_both", "minutes old" in s["why"] and s["clip"] == "before", s["why"]); await close(ctx, "rough", errs)
            ctx, pg, errs = await page(); await js(pg, "document.querySelector('#btnLocate').click()", 100); await fix(pg, A, 6, 5 * 60000); await see(pg, A); s = await tap(pg); check("a_late_delivered_position_has_its_own_age", s["clip"] == "before" and "5 minutes old" in s["why"], [s["clip"], s["why"]]); await close(ctx, "late", errs)
            ctx, pg, errs = await page(); await locate(pg); await js(pg, "document.querySelector('#btnLocate').click()"); s = await st(pg); check("the_boat_goes_with_location_off", s["boats"] == 0, s["boats"]); await js(pg, "document.querySelector('#btnTrack').click()", 300); await see(pg, A); s = await tap(pg)
            check("where_it_was_last_seen_is_not_copied", s["me"] and s["clip"] == "before" and "last seen" in s["why"] and "±" not in s["sub"], [s["clip"], s["why"], s["sub"]]); s = await fix(pg, B); check("until_the_gps_answers", s["head"] == "New position" and "±6 m" in s["sub"], [s["head"], s["sub"]]); await close(ctx, "seen", errs)
            ctx, pg, errs = await page(); await steer(pg); await js(pg, "window.__err(3)"); s = await tap(pg); check("a_lost_gps_is_not_copied", s["me"] and s["clip"] == "before" and "stopped answering" in s["why"], [s["clip"], s["why"]]); await fix(pg, A); await press(pg, "#readout .x"); s = await tap(pg); check("until_its_back", s["clip"] == TXT, s["clip"])
            await press(pg, "#readout .x"); await pg.evaluate("window.__clip = 'before'; window.__code = 1"); await js(pg, "window.__err(1)"); s = await tap(pg); check("blocked_location_is_not_copied", s["me"] and s["clip"] == "before" and "Location is off" in s["why"] and "Show me how" in s["why"], [s["clip"], s["why"]]); s = await press(pg, ".mewhy .lochelp"); check("with_the_way_to_turn_it_on", s["loc"], s["loc"]); await close(ctx, "lost", errs)
            ctx, pg, errs = await page(); await js(pg, "document.querySelector('#btnLocate').click()", 100); s = await js(pg, "window.__err(1)"); check("no_boat_and_no_location_opens_the_help", s["loc"] and s["boats"] == 0 and s["clip"] == "before", [s["loc"], s["boats"]]); await close(ctx, "blocked", errs)

        async def beside():   # 6: what's under the boat, and what's beside it
            near = (A[0], A[1] + 0.00190)   # about 22 px east of the boat at zoom 14
            ctx, pg, errs = await page(marks=[{"name": "Test reef", "lat": A[0], "lon": A[1], "type": "pin", "t": "2026-12-01T00:00:00Z"}, {"name": "Side reef", "lat": near[0], "lon": near[1], "type": "pin", "t": "2026-12-01T00:00:00Z"}])
            await locate(pg); s = await tap(pg); check("a_boat_on_a_mark_copies", s["clip"] == TXT and s["me"], s["clip"]); s = await press(pg, "#meHere", 500); check("whats_here_opens_the_mark_under_it", s["spot"].startswith("Test reef") and not s["me"], s["spot"][:60]); await press(pg, "#readout .x"); await pg.evaluate("window.__clip = 'before'")
            s = await tap(pg, 24, 0, 500); check("a_mark_beside_the_boat_opens_by_its_own_tap", s["spot"].startswith("Side reef") and s["clip"] == "before", [s["spot"][:60], s["clip"], s["me"]]); await press(pg, "#readout .x"); await tap(pg); s = await js(pg, f"sfcT.map.fire('click', {{ latlng: L.latLng({T[0]}, {T[1]}) }})", 500); check("a_spot_takes_the_cards_place", s["spot"] and not s["me"], s["spot"][:60])
            await press(pg, "#readout .x"); await see(pg, A); c = s["boat"]; c = (await st(pg))["boat"]; await pg.mouse.click((c[0] + c[2]) / 2, (c[1] + c[3]) / 2, button="right"); s = await st(pg); check("press_and_hold_still_saves_a_spot", "33° 24.690′" in s["form"], s["form"]); await close(ctx, "beside", errs)
            ctx, pg, errs = await page(); await locate(pg); await tap(pg); s = await press(pg, "#meHere", 700); check("whats_here_on_open_water", "33° 24.690′ N · 117° 41.520′ W" in s["spot"] and "Depth" in s["spot"], s["spot"][:80])
            await press(pg, "#readout .x"); await tap(pg); await see(pg, (33.2, -118.2)); s = await press(pg, "#meHere", 700); check("also_with_the_boat_off_the_screen", "33° 24.690′ N" in s["spot"], s["spot"][:80]); await close(ctx, "water", errs)

        async def everywhere():   # 7
            ctx, pg, errs = await page(); await js(pg, "document.querySelector('#btnTrack').click()", 100); s = await st(pg); check("recording_says_it_too", "tap it to copy your position" in s["toast"], s["toast"]); await fix(pg, A); await see(pg, A); s = await tap(pg); check("while_recording", s["clip"] == TXT, s["clip"]); await close(ctx, "recording", errs)
            ctx, pg, errs = await page(); await steer(pg); s = await tap(pg); check("with_go_to_showing", s["clip"] == TXT and s["nav"], s["clip"]); await press(pg, "#readout .x"); await press(pg, "#navFull"); await fix(pg, B); await see(pg, B); s = await tap(pg); check("with_go_to_hidden", s["clip"] == TXTB and s["back"] and not s["nav"], s["clip"])
            await press(pg, "#readout .x"); await js(pg, "document.querySelector('#btnTrack').click()", 200); await fix(pg, A); await see(pg, A); await pg.evaluate("window.__clip = 'before'"); s = await tap(pg); check("recording_under_go_to", s["clip"] == TXT and s["boats"] == 1, s["clip"]); await close(ctx, "goto", errs)
            ctx, pg, errs = await page(); await locate(pg); await js(pg, "document.querySelector('#btnRuler').click()"); n = await pg.evaluate("document.querySelector('#routebar').innerText"); await tap(pg); await js(pg, f"sfcT.map.fire('click', {{ latlng: L.latLng({T[0]}, {T[1]}) }})"); s = await st(pg); r = await pg.evaluate("document.querySelector('#routebar').innerText"); check("a_route_takes_the_boat_as_a_point", not s["me"] and s["clip"] == "before" and "1.2 nm" in r and "1 leg" in r and r != n, [n, r, s["me"], s["clip"]]); await close(ctx, "route", errs)
            ctx, pg, errs = await page(); await js(pg, "document.querySelector('#btnSpot').click()", 1500); await js(pg, "document.querySelector('#btnTrack').click()", 100); await fix(pg, A); await see(pg, A); placing = await pg.evaluate("document.body.classList.contains('placing')"); await js(pg, "sfcT.map.fire('click', { latlng: L.latLng(33.405, -117.70) })"); s = await tap(pg); at = await pg.evaluate("(document.querySelector('#plAt') || {}).innerText || ''")
            check("placing_a_pin_moves_the_pin", placing and not s["me"] and s["clip"] == "before" and "33° 24.69" in at, [placing, s["me"], s["clip"], at]); await close(ctx, "placing", errs)

        async def refused():   # 8
            ctx, pg, errs = await page(); await locate(pg); await pg.evaluate("window.__mode = 'hang'"); s = await tap(pg); check("nothing_says_copied_before_it_is", s["head"] == "Copying…", s["head"]); await press(pg, "#readout .x"); await pg.evaluate("window.__mode = 'refuse'"); s = await tap(pg); await shot(pg, "390-refused")
            check("a_refused_copy_never_says_copied", s["me"] and "Copied" not in s["text"] and "Couldn’t copy" in s["head"], s["text"]); check("and_the_numbers_can_be_held", "Press and hold" in s["why"] and await pg.evaluate("getComputedStyle(document.querySelector('.mepos')).userSelect") == "text", s["why"]); await pg.evaluate("window.__mode = 'ok'"); s = await press(pg, "#meGo"); check("try_again_works", s["head"] == "Copied" and s["clip"] == TXT, s["head"]); await close(ctx, "refused", errs)

        async def quietly():   # privacy, the keyboard, a screen reader, and a map that keeps following
            sees = []; ctx, pg, errs = await page(sees=sees); await locate(pg); before = await pg.evaluate("JSON.stringify(localStorage)"); sees.clear(); await tap(pg); await press(pg, "#meGo"); after = await pg.evaluate("JSON.stringify(localStorage)")
            check("the_position_is_not_sent", not [u for u in sees if "33.41" in u or "24.69" in u or "117.69" in u], sees[:5]); check("or_kept", "24.690" not in after and "33.4115" not in after and before == after, len(after)); await press(pg, "#readout .x"); await pg.evaluate("window.__clip = 'before'")
            a = await pg.evaluate("(() => { const e = document.querySelector('.boat'); return [e.getAttribute('role'), e.getAttribute('aria-label') || '', e.tabIndex]; })()"); check("a_screen_reader_finds_the_boat", a[0] == "button" and "Copy" in a[1] and a[2] == 0, a); await pg.focus(".boat"); await pg.keyboard.press("Enter"); s = await st(pg); check("the_enter_key_copies", s["clip"] == TXT, s["clip"])
            live = await pg.evaluate("[document.querySelector('#readout').getAttribute('aria-live'), document.querySelector('#meAge').getAttribute('aria-live')]"); check("it_hears_copied_but_not_every_second", live == ["polite", "off"], live)
            n = await pg.evaluate("(() => { window.__n = 0; new MutationObserver(r => { window.__n += r.filter(x => !(x.target.id === 'meAge')).length; }).observe(document.querySelector('#readout'), { childList: true, subtree: true }); return 0; })()"); await pg.clock.run_for(8000); check("the_card_isnt_redrawn_while_it_waits", await pg.evaluate("window.__n") == n, await pg.evaluate("window.__n"))
            size = await pg.evaluate("(() => { const b = document.querySelector('.boat').getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2; return [[26, 0], [-26, 0], [0, 26], [0, -26]].every(([a, c]) => { const e = document.elementFromPoint(x + a, y + c); return e && e.classList.contains('boat'); }); })()"); check("the_boat_is_56_points_to_a_finger", size, size); await close(ctx, "quietly", errs)

        async def sizes(k):
            side = SIZES[k][1] < 480
            for name in ("showing", "hidden"):
                ctx, pg, errs = await page(SIZES[k]); await steer(pg, dy=60 if side and name == "showing" else 0); await js(pg, "document.querySelector('#btnTrack').click()", 200)
                if name == "hidden": await press(pg, "#navFull", 500)
                await fix(pg, A); await see(pg, A, dy=(60 if k == "side" else 85) if side and name == "showing" else 0); await js(pg, "document.querySelector('#toast').hidden = true", 50)
                for state in ("copied", "old", "rough", "noted", "refused"):
                    if state == "old": await pg.clock.fast_forward(11 * 60000)
                    if state == "rough": await pg.evaluate("a => window.__fix(...a)", [*A, 250, 0])
                    if state == "refused": await pg.evaluate("window.__mode = 'refuse'"); await fix(pg, A)
                    if state == "noted": s = await press(pg, "#meGo")
                    else: s = await js(pg, "document.querySelector('.boat').dispatchEvent(new MouseEvent('click', { bubbles: true }))", 400)
                    await shot(pg, f"{k}-{name}-{state}"); n = f"{k}_{name}_{state}"; touch = {o: s[o] for o in ("nav", "back", "rec", "low", "home", "stamp") if hit(s["card"], s[o])}
                    check(f"{n}_fits", s["me"] and not touch and not s["cut"] and not s["scrolls"] and not s["over"] and s["card"][0] >= 0 and s["card"][2] <= s["W"] and s["card"][3] <= s["H"], [s["me"], touch, s["cut"], s["scrolls"], s["card"]])
                    check(f"{n}_buttons", all(b and b[3] - b[1] >= 48 and b[2] - b[0] >= 90 for b in (s["goBox"], s["hereBox"])) and s["x"] and s["x"][3] - s["x"][1] >= 44 and all(r >= n for r, n in zip(s["reach"], (95, 95, 80))) and not hit(s["goBox"], s["hereBox"]), [s["goBox"], s["hereBox"], s["x"], s["reach"]])
                if k in ("390", "side"):
                    s = await js(pg, "document.querySelector('#anchorBar').hidden = false", 500); await shot(pg, f"{k}-{name}-anchor"); a = await pg.evaluate("(() => { const b = document.querySelector('#anchorBar').getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; })()"); check(f"{k}_{name}_the_anchor_watch_stays_clear", a[3] > a[1] and not hit(a, s["card"]) and a[1] >= 0, [a, s["card"]])
                await close(ctx, f"size_{k}_{name}", errs)

        async def look(k):
            ctx, pg, errs = await page(state=LOOKS[k]); await locate(pg)
            for state in ("copied", "old", "refused"):
                if state == "old": await pg.clock.fast_forward(11 * 60000)
                if state == "refused": await pg.evaluate("window.__mode = 'refuse'"); await fix(pg, A)
                s = await js(pg, "document.querySelector('.boat').dispatchEvent(new MouseEvent('click', { bubbles: true }))", 400); await shot(pg, f"look-{k}-{state}"); w = await pg.evaluate(INK); low = [x for x in w if x[1] < 4.5]; check(f"{k}_{state}_reads_4_5_to_1", s["me"] and len(w) >= 6 and not low, low or len(w))
            await close(ctx, f"look_{k}", errs)

        jobs = [("basics", basics), ("old", old), ("rough", rough), ("beside", beside), ("everywhere", everywhere), ("refused", refused), ("quietly", quietly)] + [(f"size_{k}", lambda k=k: sizes(k)) for k in SIZES] + [(f"look_{k}", lambda k=k: look(k)) for k in LOOKS]
        sem = asyncio.Semaphore(4)
        async def run(name, f):
            if only and name not in only.split(','): return
            async with sem:
                try: await f()
                except Exception as e: check(f"{name}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print('\n'.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
