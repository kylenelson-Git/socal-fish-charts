"""Go To keeps its start line when the app opens again (Dec 28, 2026).
OFF LINE is how far the boat is from the straight line it started on. An iPhone reloads the app by itself after a while in the background, and the
line then began again where the boat was: 0.34 nm off became "0.00 nm, on it". The boat, its course and the spot here are invented.
    python3 tools/run_gate.py --only test_start_line.py"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = 1797020100   # the pinned data's moment, Dec 11, 2026, 12:15 PM in San Diego, in seconds
START, OFF, SPOT = (32.80, -117.38), (32.83, -117.373), (32.861, -117.402)   # off La Jolla; OFF: under way, right of the line from START to SPOT
TILE = "(() => { const d = [...document.querySelectorAll('#navDash .nd')].find(d => d.querySelector('small').textContent.startsWith('OFF ')); return [d.querySelector('b').textContent, d.querySelector('i').textContent, document.querySelector('#navDash .nd-more').textContent, d.querySelector('small').textContent]; })()"
FIT = "(() => { const o = document.querySelector('#navbar').getBoundingClientRect(); return [...document.querySelectorAll('#navDash .nd small, #navDash .nd i, #navDash .nd-more')].filter(e => e.checkVisibility() && e.textContent.trim()).filter(e => { const r = document.createRange(); r.selectNodeContents(e); const b = r.getBoundingClientRect(), p = (e.closest('.nd') || e).getBoundingClientRect(); return b.left < p.left - .5 || b.right > p.right + .5 || b.bottom > o.bottom + .5 || b.right > innerWidth; }).map(e => e.textContent); })()"
HAND = "(() => { let cb = null, n = 0; navigator.geolocation.watchPosition = ok => { cb = ok; return ++n; }; navigator.geolocation.clearWatch = () => { cb = null; }; window.__pos = (p, ago, acc) => cb && cb({ timestamp: Date.now() - ago * 1000, coords: { latitude: p[0], longitude: p[1], accuracy: acc, speed: null, heading: null } }); })()"
STAMPED = "(() => { const g = navigator.geolocation, w = g.watchPosition.bind(g), c = g.getCurrentPosition.bind(g), now = ok => p => ok({ timestamp: Date.now(), coords: p.coords }); g.watchPosition = (ok, bad, o) => w(now(ok), bad, o); g.getCurrentPosition = (ok, bad, o) => c(now(ok), bad, o); })()"
SAID = "Off line counts from where the app reopened"
passes, fails = 0, []
def check(name, ok, info=""):
    global passes
    if ok: passes += 1; print("PASS", name, flush=True)
    else: fails.append(name); print("FAIL", name + ":", json.dumps(info, default=str)[:600], flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def stamp(pg):   # the position again, measured now: the browser hands one over with the moment it was set, where a real GPS measures every second
            if pg.gps: await pg.context.set_geolocation({"latitude": pg.gps[0], "longitude": pg.gps[1], "accuracy": 5}); await pg.wait_for_timeout(200)
        async def pick(pg, at): await stamp(pg); await pg.evaluate(f"sfcT.map.setView([{at[0]}, {at[1]}], 12); sfcT.map.fire('click', {{ latlng: L.latLng({at[0]}, {at[1]}) }}); 0"); await pg.wait_for_timeout(1500); await pg.click("#goIt"); await pg.wait_for_timeout(2500)

        async def opened(at, nav=None, vp=(390, 844), gps=True, hand=False):   # hand: the positions come from the test, with hand() below
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block", permissions=["geolocation"] if gps else [], geolocation={"latitude": at[0], "longitude": at[1], "accuracy": 5})
            seed = {"sfc.test": "1", "sfc.state": json.dumps({"port": 11, "screen": "day", "navDash": True}), "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.ver": '"9.9.9"', "sfc.lastBackup": str(FIX * 1000), **({"sfc.navTo": json.dumps(nav)} if nav else {})}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            # sail() moves only the page's clock. The browser stamps a position with its own, so give each one the page's time, as a phone does.
            await ctx.add_init_script(HAND if hand else STAMPED)
            pg = await ctx.new_page(); pg.errs = []; pg.gps = at if gps else None; patient.limit(pg, 8000); pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_system_time(FIX)
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await ready(pg); await stamp(pg); return ctx, pg

        async def ready(pg): await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)
        async def again(pg): await pg.reload(wait_until="domcontentloaded"); await ready(pg); await stamp(pg)
        async def sail(ctx, pg, at):
            # Up to 1.85 nm between fixes. The course must survive real travel time.
            await pg.clock.set_system_time((await pg.evaluate("Date.now()")) / 1000 + 240)
            pg.gps = at
            await ctx.set_geolocation({"latitude": at[0], "longitude": at[1], "accuracy": 5})
            await pg.wait_for_timeout(2500)
        saved = "JSON.parse(localStorage.getItem('sfc.navTo'))"; near = lambda a, b: a is not None and abs(a[0] - b[0]) < 1e-4 and abs(a[1] - b[1]) < 1e-4
        course = {"lat": SPOT[0], "lon": SPOT[1], "name": "Gull Rock"}

        # a course begun at START, the boat now well right of its line; the app is closed and opened, twice
        ctx, pg = await opened(START); await pick(pg, SPOT)
        n = await pg.evaluate(saved); t = await pg.evaluate(TILE); check("1_a_new_course_starts_where_the_boat_is", near(n.get("from"), START) and not n.get("again") and SAID not in t[2], [n, t])
        await sail(ctx, pg, OFF); t0 = await pg.evaluate(TILE); check("1_off_its_line_it_says_so", float(t0[0]) > .3 and t0[1] == "nm right" and t0[3] == "OFF LINE", t0)
        for k in (1, 2):
            await again(pg); t = await pg.evaluate(TILE); n = await pg.evaluate(saved)
            check(f"1_opened_again_{k}_it_says_the_same", t[:2] == t0[:2] and SAID not in t[2], [t0, t]); check(f"1_opened_again_{k}_the_start_is_kept", near(n.get("from"), START) and not n.get("again"), n)
        check("1_no_errors", not pg.errs, pg.errs); await ctx.close()

        # a course saved with no start (no position yet when it was set), or a damaged one: the line begins where the app opened again, and it says so
        for tag, nav in (("none", course), ("damaged", {**course, "from": ["x", None]}), ("off_the_earth", {**course, "from": [932, 5]})):
            ctx, pg = await opened(OFF, nav); t = await pg.evaluate(TILE); n = await pg.evaluate(saved); check(f"2_{tag}_it_never_says_on_it", "on it" not in t[1] and "new start" in t[1] and SAID in t[2], t); check(f"2_{tag}_the_line_begins_at_the_boat", near(n.get("from"), OFF), n)
            await sail(ctx, pg, (32.84, -117.37)); t = await pg.evaluate(TILE); check(f"2_{tag}_and_counts_from_there", t[0] not in ("—", "0.00") and t[1] == "nm right" and SAID in t[2] and t[3] == "OFF NEW LINE", t)   # (the label too: the last line gives way on a small phone while a track records)
            if tag == "none": await again(pg); t2 = await pg.evaluate(TILE); check("2_opened_again_it_still_says_so", t2[:2] == t[:2] and SAID in t2[2], [t, t2])
            check(f"2_{tag}_no_errors", not pg.errs, pg.errs); await ctx.close()

        # opened again with no position yet, another course is picked and undone: the first one comes back and still says that its start is new
        ctx, pg = await opened(OFF, course, gps=False); await pick(pg, (32.90, -117.42)); n = await pg.evaluate(saved); check("4_another_course_has_no_such_mark", not n.get("again") and n["lat"] != SPOT[0], n)
        await pg.get_by_text("Undo", exact=True).first.click(); await pg.wait_for_timeout(800); n = await pg.evaluate(saved); check("4_undone_it_is_back_with_its_mark", n["lat"] == SPOT[0] and n.get("again") is True and not n.get("from"), n)
        await ctx.grant_permissions(["geolocation"]); await ctx.set_geolocation({"latitude": OFF[0], "longitude": OFF[1], "accuracy": 5}); await again(pg); t = await pg.evaluate(TILE); check("4_and_never_says_on_it", "on it" not in t[1] and SAID in t[2], t); check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        # a new course starts where the boat is now, not where it was seen up to two minutes ago (Dec 28: 0.66 nm at 20 knots). None but a 5 second old one counts without a new look
        OLD = (32.78, -117.40)
        async def go(pg, at=SPOT): await stamp(pg); await pg.evaluate(f"sfcT.map.setView([{at[0]}, {at[1]}], 12, {{ animate: false }}); sfcT.map.fire('click', {{ latlng: L.latLng({at[0]}, {at[1]}) }}); document.querySelector('#goIt').click()"); await pg.wait_for_timeout(300)
        seen = lambda pg, s: pg.evaluate(f"sfcT.short.fix({OLD[0]}, {OLD[1]}, {s * 1000})")
        ctx, pg = await opened(START); await seen(pg, 100); await go(pg); await pg.wait_for_timeout(2500); n = await pg.evaluate(saved); check("5_the_line_starts_at_the_boat_not_where_it_was_seen", near(n.get("from"), START), n)
        await sail(ctx, pg, OFF); t = await pg.evaluate(TILE); check("5_and_off_line_counts_from_there", t[:2] == t0[:2] and t[3] == "OFF LINE", [t0, t]); check("5_no_errors", not pg.errs, pg.errs); await ctx.close()
        for s, ok in ((100, False), (2, True)):
            ctx, pg = await opened(START, gps=False); await seen(pg, s); await go(pg); n = await pg.evaluate(saved); check(f"5_no_answer_yet_and_seen_{s}_seconds_ago", near(n.get("from"), OLD) if ok else not n.get("from"), n); await ctx.close()

        # a phone that first hands over a position it kept, then one from now; and one whose clock is 30 seconds fast, so every position looks that old
        for tag, first, late, want in (("a_kept_position_comes_first", 100, 0, START), ("a_kept_position_of_20_seconds_ago", 20, 0, START), ("a_fast_clock", 30, 30, START), ("only_one_position_comes_20_seconds_late", 20, None, OLD)):
            # Keep the 20 s and fast-clock controls distinct from the 2.9 km jump below.
            # With equal clock offsets the first two samples are only 0.8 s apart.
            prior = (32.79985, START[1]) if late == 30 else (32.799, START[1]) if late == 0 and first == 20 else OLD
            ctx, pg = await opened(START); await pg.evaluate("([ll, old, first, late]) => { let k = 0; const at = (p, ago) => ({ timestamp: Date.now() - ago * 1000, coords: { latitude: p[0], longitude: p[1], accuracy: 5, speed: null, heading: null } }); navigator.geolocation.watchPosition = ok => { setTimeout(() => ok(at(old, first)), 200); return late === null ? 1 : setInterval(() => ok(at(ll, late)), 1000); }; }", [list(START), list(prior), first, late])
            await go(pg); n0 = await pg.evaluate(saved); await pg.wait_for_timeout(200); n1 = await pg.evaluate(saved); await pg.wait_for_timeout(5000); n = await pg.evaluate(saved); check(f"6_{tag}_the_line_starts_at_the_{'boat' if late is not None else 'only_place_known'}", near(n.get("from"), want), [n0, n1, n]); check(f"6_{tag}_no_errors", not pg.errs, pg.errs); await ctx.close()

        # in the first moment after opening, before the saved course is back: another course is picked, or none is wanted any more
        ctx, pg = await opened(START, {**course, "from": list(START)}); await pg.reload(wait_until="commit"); 
        for _ in range(1500):
            try: up = await pg.evaluate("!!(window.sfcT && sfcT.map && sfcT.short)")
            except Exception: up = False   # (the page is still changing over)
            if up: break
            await asyncio.sleep(.01)
        early = await pg.evaluate("document.querySelector('#navbar').hidden")
        await pg.evaluate("window.__shut = 0; new MutationObserver(() => { if (document.querySelector('#navAsk').hidden) window.__shut++; }).observe(document.querySelector('#navAsk'), { attributes: true })"); await go(pg, (32.90, -117.42)); await pg.wait_for_timeout(1800)
        n = await pg.evaluate(saved); up = await pg.evaluate("[document.querySelector('#navAsk').hidden, window.__shut]"); check("7_it_was_picked_before_the_saved_one_was_back", early); check("7_another_course_at_once_keeps_its_undo", up == [False, 0] and abs(n["lat"] - 32.90) < 1e-4, [up, n]); check("7_and_isnt_called_a_reopened_one", not n.get("again"), n); check("7_no_errors", not pg.errs, pg.errs); await ctx.close()

        # old positions one after the other are still old: it's a fast clock only when each comes just as late, seconds apart
        async def hand(pg, at, ago=0, acc=5, wait=250): await pg.evaluate("([p, ago, acc]) => window.__pos(p, ago, acc)", [list(at), ago, acc]); await pg.wait_for_timeout(wait)
        # Keep consecutive measured positions within boating speed. The old
        # 1.45 km step in 20 seconds is a GPS spike, not a usable start.
        recent, recent2 = (32.799, START[1]), (32.79915, START[1])
        NEXT = (32.90, -117.42)
        for tag, olds in (("100_then_70_seconds_old", ((recent, 100), (recent2, 70))), ("40_then_20_seconds_old", ((recent, 40), (recent2, 20))), ("two_at_once_20_and_19_seconds_old", ((recent, 20), (recent2, 19)))):
            ctx, pg = await opened(START, gps=False, hand=True); await go(pg)
            for at, ago in olds: await hand(pg, at, ago)
            await hand(pg, START); n = await pg.evaluate(saved); await hand(pg, (32.80004, START[1])); n2 = await pg.evaluate(saved); check(f"8_{tag}_the_line_starts_at_the_first_new_one", near(n.get("from"), START) and near(n2.get("from"), START), [n, n2]); await ctx.close()

        # The original long jumps must leave the provisional line alone.
        ctx, pg = await opened(START, gps=False, hand=True)
        await go(pg)
        await hand(pg, OLD, 40)
        await hand(pg, (32.79, -117.39), 20)
        await hand(pg, START)
        n = await pg.evaluate(saved)
        check("8_jump_never_sets_the_start", n.get("soft") and near(n.get("from"), OLD), n)
        await ctx.close()

        # a start from an old position, and then the app opens again, or another course is picked and undone: it isn't taken for the boat's
        ctx, pg = await opened(START, gps=False, hand=True); await go(pg); await hand(pg, OLD, 20); n0 = await pg.evaluate(saved); await again(pg); await hand(pg, OFF); n = await pg.evaluate(saved); t = await pg.evaluate(TILE)
        check("9_opened_again_the_old_start_goes_and_it_says_so", near(n0.get("from"), OLD) and near(n.get("from"), OFF) and SAID in t[2] and t[3] == "OFF NEW LINE", [n0, n, t]); await ctx.close()
        for tag, wait in (("no_new_one_yet", False), ("a_new_one_meanwhile", True)):
            ctx, pg = await opened(START, gps=False, hand=True); await go(pg); await hand(pg, recent, 20); await go(pg, NEXT)
            if wait: await hand(pg, START)
            await pg.wait_for_timeout(1000); await pg.click("#navAskDo"); await pg.wait_for_timeout(200); n0 = await pg.evaluate(saved); await hand(pg, START); n = await pg.evaluate(saved)
            check(f"9_undone_{tag}_it_starts_at_the_boat", abs(n["lat"] - SPOT[0]) < 1e-4 and near(n.get("from"), START), [n0, n]); check(f"9_undone_{tag}_no_errors", not pg.errs, pg.errs); await ctx.close()

        # opened again with a course that has no start, another picked before it is back, and undone: its line is still a new one
        async def early(pg):
            await pg.reload(wait_until="commit")
            for _ in range(1500):
                try:
                    if await pg.evaluate("!!(window.sfcT && sfcT.map && sfcT.short)"): break
                except Exception: pass   # (the page is still changing over)
                await asyncio.sleep(.01)
            return await pg.evaluate("document.querySelector('#navbar').hidden")
        ctx, pg = await opened(START, gps=False, hand=True); await pg.evaluate("n => localStorage.setItem('sfc.navTo', n)", json.dumps(course)); e = await early(pg); await go(pg, NEXT); await pg.wait_for_timeout(1200); await pg.click("#navAskDo"); await pg.wait_for_timeout(200); await hand(pg, OFF); n = await pg.evaluate(saved); t = await pg.evaluate(TILE)
        check("9_picked_before_it_was_back_and_undone_it_still_says_new_line", e and abs(n["lat"] - SPOT[0]) < 1e-4 and n.get("again") is True and t[3] == "OFF NEW LINE", [e, n, t]); await ctx.close()

        # a position good to exactly 100 m counts as good everywhere in Go To, so it starts the line too; a rougher one starts none, and the panel says why
        for acc, ok in ((100, True), (101, False)):
            ctx, pg = await opened(START, gps=False, hand=True); await go(pg); await hand(pg, START, acc=acc); n = await pg.evaluate(saved); t = (await pg.evaluate("document.querySelector('#navbar').innerText")).lower(); check(f"9_{acc}_m_{'starts_the_line' if ok else 'is_rough_and_says_so'}", near(n.get("from"), START) and "rough" not in t if ok else not n.get("from") and "rough" in t, [n, t]); await ctx.close()

        # the words fit, also on the small phone and held sideways
        for vp in ((320, 568), (390, 844), (844, 390)):
            ctx, pg = await opened(OFF, course, vp); x = await pg.evaluate(FIT); check(f"3_{vp[0]}_the_words_fit", x == [], x); await pg.screenshot(path=f"/tmp/start-line-{vp[0]}.png"); await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
