"""What the app says of its position, its course and its fish when it can't vouch for them (requirements N1 to N4, Dec 24, 2026, and what the same testers found beside them).
A track that gets no usable position says so and why it wasn't saved; time to go and arrival are a dash while the boat isn't closing on the spot; "you're there" comes only
from a position good to 100 m; protected areas that didn't load are missed out loud; a closed fish is called closed as it's picked. Every position here is made up.
    python3 tools/run_gate.py --only test_position_words.py      (ONLY=track,... runs some of its parts)"""
import asyncio, datetime, json, math, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('WORDS_SHOTS', '/tmp/words-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
JAN = datetime.datetime(2027, 1, 5, 18, 0, tzinfo=datetime.timezone.utc)
SIZES = {"320": (320, 568), "390": (390, 844), "side_small": (568, 320)}
A, T = (33.4000, -117.8000), (33.3000, -117.8000)   # open water, and a spot 6 nm due south of it
def by(p, brg, nm): r = math.radians(brg); return (p[0] + nm / 60 * math.cos(r), p[1] + nm / 60 * math.sin(r) / math.cos(math.radians(p[0])))
KN = 1 / 1.94384
# a GPS the test drives, which feeds every part of the app that is listening, as a phone does; and a phone that may refuse to stay lit
MOCK = """(() => { const on = new Map(), w = []; let n = 0;
  const g = { watchPosition(a, b) { const k = ++n; on.set(k, [a, b]); return k; }, clearWatch(k) { on.delete(k); }, getCurrentPosition(a, b, o) { window.__asked = (window.__asked || 0) + 1; window.__opts = o; w.push([a, b]); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  const pos = (lat, lon, accuracy = 6, speed = null, heading = null, old = 0) => ({ coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() - old });
  window.__fix = (...a) => { const p = pos(...a); for (const [f] of [...on.values()]) f(p); }; window.__one = (...a) => { const p = pos(...a); for (const [f] of w.splice(0)) f(p); return p; }; window.__none = () => { for (const [, f] of w.splice(0)) f({ code: 3 }); };
  window.__err = code => { const was = [...on]; if (code === 1) for (const [k] of was) on.delete(k); for (const [, [, f]] of was) f({ code }); };
  window.__buzz = 0; Object.defineProperty(Navigator.prototype, 'vibrate', { value: () => { window.__buzz++; return true; } });
  Object.defineProperty(Navigator.prototype, 'wakeLock', { get: () => window.__dim === 'none' ? undefined : { request: () => window.__dim ? Promise.reject(new DOMException('battery low', 'NotAllowedError')) : Promise.resolve({ release() {} }) } }); })();"""
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', txt = s => vis($(s)) ? $(s).innerText.replace(/\\s+/g, ' ').trim() : '';
  const pill = $('#recPill'), room = () => { const r = document.createRange(); r.selectNodeContents(pill.firstChild); const a = r.getBoundingClientRect(), b = pill.querySelector('b').getBoundingClientRect(), p = pill.getBoundingClientRect(); return a.left >= p.left && b.left - a.right >= 2 && p.right <= innerWidth && p.left >= 0; };
  return { toast: txt('#toast'), pill: txt('#recPill'), pillFits: !vis(pill) || !pill.querySelector('b') || room(), loc: vis($('#locCard')), big: txt('#navDash .nd-big'), sub: txt('#navDash .nd-t small'), msg: txt('#navDash .nd-msg'), arrow: ($('#navDash .nd-steer') || {}).className || '',
    tiles: Object.fromEntries([...document.querySelectorAll('#navDash .nd')].map(d => [d.querySelector('small').textContent, [d.querySelector('b').textContent, d.querySelector('i').textContent.trim()]])), nums: [...document.querySelectorAll('#navNums .nb')].map(e => e.innerText.replace(/\\s+/g, ' ').trim()), thinSub: txt('#navSub'), back: txt('#navBack'),
    buzz: window.__buzz, key: $('#legend') && !$('#legend').hidden ? txt('#legend') : '', keyName: $('#legend').getAttribute('aria-label') || '', over: document.documentElement.scrollWidth > innerWidth, sec: document.body.dataset.sec || '' }; })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)

async def main():
    only = [x for x in os.environ.get('ONLY', '').split(',') if x]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, when=FIX, seed='', mpa=None, go=True):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(MOCK + seed + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); "
                + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'speed': 20, 'navDash': True, **(state or {})}))}); }}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=when)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if mpa: await pg.route('**/data/mpa.json*', mpa)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600)
            if go: await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400)
            return ctx, pg, errs
        async def st(pg, ms=150): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def js(pg, code, ms=250): await pg.evaluate(f"void ({code})"); return await st(pg, ms)
        async def quiet(pg): await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def fix(pg, at, acc=6, kn=None, brg=None, ms=120): await pg.evaluate("a => window.__fix(...a)", [*at, acc, None if kn is None else kn * KN, brg]); return await st(pg, ms)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        async def record(pg): return await js(pg, "document.querySelector('#btnTrack').click()", 200)
        async def stop(pg): await js(pg, "document.querySelector('#recPill').click()", 100); return await js(pg, "document.querySelector('#recPill').click()", 300)

        async def track():   # N1: a recording with no usable position for a minute says so, and why it wasn't saved
            ctx, pg, errs = await page(); await record(pg); at = A
            for _ in range(4): at = by(at, 90, .02); await fix(pg, at, 6, 18, 90); await pg.clock.run_for(4000)
            s = await st(pg); check("while_the_gps_answers_the_speed_shows", "18.0 kn" in s["pill"] and "GPS" not in s["pill"], s["pill"]); await quiet(pg)
            await pg.clock.run_for(45000); s = await st(pg); check("not_before_a_minute_is_up", "GPS" not in s["pill"] and not s["toast"], [s["pill"], s["toast"]])
            await pg.clock.run_for(16000); s = await st(pg); await shot(pg, "390-no-gps"); check("after_a_minute_the_button_says_no_gps", "no GPS" in s["pill"] and "kn" not in s["pill"] and "nm" in s["pill"] and s["pillFits"], s["pill"])
            check("and_a_note_says_why_the_line_stops", "No GPS position" in s["toast"] and "track" in s["toast"], s["toast"]); await quiet(pg); await pg.evaluate("window.__err(3)"); await pg.clock.run_for(70000); s = await st(pg); check("the_note_comes_once_and_the_button_stays", not s["toast"] and "no GPS" in s["pill"], [s["toast"], s["pill"]])
            at = by(at, 90, .05); s = await fix(pg, at, 6, 12, 90); check("a_new_position_takes_it_away", "12.0 kn" in s["pill"] and "GPS" not in s["pill"], s["pill"])
            for _ in range(7): await pg.clock.run_for(9000); await fix(pg, at, 900, 12, 90, 30)
            s = await st(pg); check("positions_worse_than_60_m_count_as_none", "rough GPS" in s["pill"] and "kn" not in s["pill"], s["pill"]); check("and_the_note_gives_the_number", "±900 m" in s["toast"] and "60 m" in s["toast"], s["toast"]); await shot(pg, "390-rough-gps")
            s = await stop(pg); check("what_it_had_is_saved", s["toast"].startswith("Saved Track") and len(await pg.evaluate("sfcT.tracksNow")) == 1, s["toast"]); await close(ctx, "track", errs)
        async def lost():   # N1: the boat's own card knows it too, and a phone that slept isn't scolded for it
            ctx, pg, errs = await page(); await record(pg); await fix(pg, A, 6, 0, 0); await quiet(pg); await pg.evaluate("window.__err(3)"); await js(pg, f"sfcT.map.stop().setView([{A[0]}, {A[1]}], 14, {{ animate: false }})", 400); c = await pg.evaluate("(() => { const r = document.querySelector('.boat').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()"); await pg.touchscreen.tap(*c); await pg.wait_for_timeout(300)
            r = await pg.evaluate("document.querySelector('#readout').innerText"); check("a_tap_on_the_boat_knows_the_gps_is_gone", "stopped answering" in r, r[:120]); await js(pg, "document.querySelector('#readout .x').click()")
            await pg.clock.fast_forward(1200000); await pg.clock.run_for(3000); s = await st(pg); check("after_a_sleep_no_note_for_ten_seconds", not s["toast"] and "kn" not in s["pill"], [s["toast"], s["pill"]]); s = await fix(pg, by(A, 90, 1), 6, 9, 90); check("and_none_when_the_gps_answers", not s["toast"] and "9.0 kn" in s["pill"], [s["toast"], s["pill"]])
            await pg.clock.fast_forward(1200000); await pg.clock.run_for(12000); s = await st(pg); check("but_one_when_it_doesnt", "No GPS position" in s["toast"], s["toast"]); await quiet(pg)
            await fix(pg, by(A, 90, 2), 6, 9, 90); await pg.clock.set_system_time(FIX - datetime.timedelta(hours=2)); await pg.clock.run_for(75000); s = await st(pg); check("a_clock_set_back_hides_nothing", "no GPS" in s["pill"], s["pill"]); await close(ctx, "lost", errs)
        async def why():   # N1: why it wasn't saved
            for name, fixes, wait, word in (("none", [], 3000, "no GPS position came in"), ("rough", [900, 900], 3000, "too rough (±900 m)"), ("one", [6], 90000, "only one good GPS position"), ("short", [6], 2000, "Track not saved. Record again until GPS captures two points.")):
                ctx, pg, errs = await page(); await record(pg); [await fix(pg, A, a) for a in fixes]; await pg.clock.run_for(wait); s = await stop(pg); check(f"not_saved_says_why_{name}", word in s["toast"] and not s["pill"] and (name == "short" or "not saved" in s["toast"]), s["toast"]); await close(ctx, f"why_{name}", errs)
            ctx, pg, errs = await page(); await record(pg); await fix(pg, A); await quiet(pg); s = await js(pg, "window.__err(1)", 300); check("location_turned_off_says_it_too", s["loc"] and "Track not saved: location was turned off" in s["toast"], [s["loc"], s["toast"]]); await close(ctx, "why_off", errs)
            ctx, pg, errs = await page(); await record(pg); await quiet(pg); s = await js(pg, "window.__err(1)", 300); check("a_refusal_before_anything_came_only_opens_the_card", s["loc"] and not s["toast"], [s["loc"], s["toast"]]); await close(ctx, "why_refused", errs)
        async def fits():   # the longest words fit the smallest phones
            for k in ("320", "side_small"):
                ctx, pg, errs = await page(SIZES[k]); await record(pg); await fix(pg, A, 900); await pg.clock.run_for(50000); await fix(pg, A, 900); await pg.clock.run_for(12000); await pg.evaluate("sfcT.track.set({ start: Date.now() - 11 * 3600e3, dist: 136.34 })"); s = await st(pg); await quiet(pg); await shot(pg, f"{k}-rough"); check(f"{k}_the_button_holds_the_words", "rough GPS" in s["pill"] and s["pillFits"] and not s["over"], s["pill"])
                await pg.evaluate("sfcT.track.set({ bad: true })"); s = await st(pg); check(f"{k}_and_both_troubles", "not saving · rough GPS" in s["pill"] and s["pillFits"] and not s["over"], s["pill"]); await close(ctx, f"fits_{k}", errs)

        async def steer(pg, to=T):   # the way a person starts it: tap the map, then Go to
            await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(to)); await pg.wait_for_timeout(500); await pg.click('#goIt'); await pg.wait_for_timeout(300); await quiet(pg)
        async def run(pg, at, brg, kn, n=8):   # n positions, five seconds apart
            for _ in range(n): at = by(at, brg, kn * 5 / 3600); await fix(pg, at, 6, kn, brg, 20); await pg.clock.run_for(5000)
            return at, await st(pg)
        async def closing():   # N2
            TTG, ARR = "TIME TO GO", "ARRIVE"; ctx, pg, errs = await page(); await steer(pg); at, s = await run(pg, A, 180, 20)
            check("closing_both_show", s["tiles"][TTG][0].isdigit() and ":" in s["tiles"][ARR][0], [s["tiles"].get(TTG), s["tiles"].get(ARR)]); at, s = await run(pg, at, 0, 20, 14); await shot(pg, "390-going-away")
            check("running_away_both_are_a_dash", s["tiles"][TTG] == ["—", "not closing"] and s["tiles"][ARR] == ["—", ""] and "going away" in s["tiles"]["CLOSING"][1], s["tiles"]); check("a_boat_turned_right_round_isnt_on_course", s["big"].startswith(("180°", "179°")), s["big"]); check("the_distance_still_counts", s["tiles"]["DISTANCE"][0] not in ("—", "") and s["tiles"]["SPEED"][0] == "20.0", s["tiles"])
            await pg.click('#navDashBtn'); s = await st(pg); await shot(pg, "390-going-away-bar"); check("the_thin_bar_too", s["nums"][2] == "— ETA" and "NM" in s["nums"][1] and s["nums"][1][0].isdigit(), s["nums"])
            at, s = await run(pg, at, 180, 20, 14); check("turned_back_the_bar_has_it_again", "min" in s["nums"][2], s["nums"]); await pg.click('#navDashBtn'); s = await st(pg); check("and_the_panel", s["tiles"][TTG][0].isdigit() and ":" in s["tiles"][ARR][0], s["tiles"])
            sq = math.degrees(math.atan2((T[1] - at[1]) * math.cos(math.radians(at[0])), T[0] - at[0])) + 90; [await fix(pg, at, 6, 20, sq % 360, 10) for _ in range(20)]; s = await st(pg); check("square_to_the_spot_isnt_closing", s["tiles"]["CLOSING"][0] in ("0.0", "-0.0") and s["tiles"][TTG][0] == "—" and s["tiles"][ARR][0] == "—", s["tiles"])
            [await fix(pg, at, 6, 0, None, 10) for _ in range(20)]; s = await st(pg); check("stopped_it_is_a_plan_at_cruising_speed_and_says_so", "at 20 kn" in s["tiles"][TTG][1] and "at 20 kn" in s["tiles"][ARR][1], s["tiles"]); await shot(pg, "390-stopped"); await close(ctx, "closing", errs)

        async def arriving():   # N3
            ctx, pg, errs = await page(); far = by(T, 0, 6); await steer(pg); await fix(pg, far, 6, 18, 180); await quiet(pg); s = await fix(pg, by(T, 0, .03), 1800, None, None); await shot(pg, "390-rough-there")
            check("a_rough_position_on_the_spot_announces_nothing", "You’re" not in s["toast"] and s["buzz"] == 0 and "there" not in s["big"], [s["toast"], s["buzz"], s["big"]]); check("the_panel_says_the_gps_is_rough", "±1800 m" in s["msg"] and "Here" not in str(s["tiles"]) and "Now" not in str(s["tiles"]), [s["msg"], s["tiles"]])
            await pg.click('#navDashBtn'); s = await st(pg); check("nor_does_the_thin_bar_say_here", "Here" not in str(s["nums"]), s["nums"]); await pg.click('#navDashBtn')
            s = await fix(pg, by(T, 0, 5.9), 6, 18, 180); check("the_next_good_one_steers_again", "there" not in s["big"] and s["tiles"]["DISTANCE"][0].startswith("5.9"), [s["big"], s["tiles"]]); s = await fix(pg, by(T, 0, .04), 101, 5, 180); check("101_m_isnt_enough", s["buzz"] == 0 and "You’re" not in s["toast"], [s["buzz"], s["toast"]])
            s = await fix(pg, by(T, 0, .03), 100, 5, 180); await shot(pg, "390-there"); check("the_real_arrival_has_its_message_and_buzz", "You’re at" in s["toast"] and s["buzz"] == 1 and s["big"] == "You’re there" and s["tiles"]["ARRIVE"][0] == "Now", [s["toast"], s["buzz"], s["big"], s["tiles"]]); await fix(pg, by(T, 0, .02), 6, 1, 180); s = await fix(pg, by(T, 0, .02), 900, 1, 180); s = await fix(pg, by(T, 0, .02), 6, 1, 180); check("once_a_trip", s["buzz"] == 1, s["buzz"]); await close(ctx, "arriving", errs)
            # where the boat was last seen is no arrival either: the phone's next answer is
            ctx, pg, errs = await page(); await pg.evaluate("a => sfcT.short.fix(a[0], a[1], 60000)", list(T)); await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(T)); await pg.wait_for_timeout(500); await pg.click('#goIt'); s = await st(pg); check("a_last_seen_place_isnt_an_arrival", s["buzz"] == 0 and "You’re at" not in s["toast"], [s["buzz"], s["toast"]]); s = await fix(pg, T, 6, 0, 0); check("the_first_answer_there_is", s["buzz"] == 1 and "You’re at" in s["toast"], [s["buzz"], s["toast"]]); await close(ctx, "seen", errs)

        async def areas():   # N4 (and RULES-3)
            async def no(r): await r.abort()
            async def bad(r): await r.fulfill(status=404, body='{"areas": []}')
            for name, answer in (("no_file", no), ("not_found", bad)):
                ctx, pg, errs = await page(mpa=answer, go=False); s = await st(pg); check(f"{name}_home_isnt_about_the_map", "protected areas" not in s["toast"], s["toast"]); s = await js(pg, "document.querySelector('#mapTile').click()", 600); await shot(pg, f"390-no-areas-{name}")
                check(f"{name}_opening_the_map_says_so", "protected areas" in s["toast"] and "none are showing" in s["toast"], s["toast"]); check(f"{name}_the_folded_key_keeps_saying_it", "Protected areas not loaded" in s["key"] and "Protected areas not loaded" in s["keyName"] and not s["over"], [s["key"], s["keyName"]]); await quiet(pg)
                await js(pg, "document.querySelector('#lMpa').click()"); s = await st(pg); check(f"{name}_layer_off_nothing_to_say", not s["toast"] and "not loaded" not in s["key"], [s["toast"], s["key"]]); s = await js(pg, "document.querySelector('#lMpa').click()", 500); check(f"{name}_on_again_still_missing_says_so", "protected areas" in s["toast"], s["toast"]); await quiet(pg)
                await pg.evaluate("a => void sfcT.map.fire('click', { latlng: L.latLng(a[0], a[1]) })", list(A)); s = await st(pg, 600); check(f"{name}_a_spot_says_it_in_its_own_card", not s["toast"] and "reserve map hasn’t loaded" in await pg.evaluate("document.querySelector('#readout').textContent"), s["toast"]); await js(pg, "document.querySelector('#readout .x').click()")
                await pg.unroute('**/data/mpa.json*'); await js(pg, "document.querySelector('#lMpa').click()"); s = await js(pg, "document.querySelector('#lMpa').click()", 900); check(f"{name}_loaded_at_last_it_goes", "not loaded" not in s["key"] and not s["toast"] and await pg.evaluate("sfcT.labels.areas().length") > 0, [s["key"], s["toast"]]); await close(ctx, name, errs)
            held = []
            async def slow(r): held.append(r)
            ctx, pg, errs = await page(mpa=slow); s = await st(pg); check("a_slow_file_isnt_a_missing_one_yet", "protected areas" not in s["toast"], s["toast"]); await pg.clock.run_for(13000); s = await st(pg); check("but_after_twelve_seconds_it_says_so", "protected areas" in s["toast"] and "not loaded" in s["key"], [s["toast"], s["key"]])
            for r in held: await r.continue_()
            await quiet(pg); s = await st(pg, 900); check("and_when_it_comes_after_all_its_drawn", "not loaded" not in s["key"] and await pg.evaluate("sfcT.labels.areas().length") > 0, s["key"]); await close(ctx, "slow", errs)
            ctx, pg, errs = await page(); s = await st(pg); check("with_the_file_not_a_word", "rotected areas" not in s["toast"] + s["key"], [s["toast"], s["key"]]); await close(ctx, "loaded", errs)

        for f in PARTS(locals()):
            if not only or f.__name__ in only: await f()
        await b.close()
def PARTS(here): return [here[n] for n in ("track", "lost", "why", "fits", "closing", "arriving", "areas") if n in here]
asyncio.run(main())
print(f"{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)
