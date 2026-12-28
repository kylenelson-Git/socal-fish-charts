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
SAID = "Off line counts from where the app reopened"
passes, fails = 0, []
def check(name, ok, info=""):
    global passes
    if ok: passes += 1; print("PASS", name, flush=True)
    else: fails.append(name); print("FAIL", name + ":", json.dumps(info, default=str)[:600], flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def pick(pg, at): await pg.evaluate(f"sfcT.map.setView([{at[0]}, {at[1]}], 12); sfcT.map.fire('click', {{ latlng: L.latLng({at[0]}, {at[1]}) }}); 0"); await pg.wait_for_timeout(1500); await pg.click("#goIt"); await pg.wait_for_timeout(2500)

        async def opened(at, nav=None, vp=(390, 844), gps=True):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block", permissions=["geolocation"] if gps else [], geolocation={"latitude": at[0], "longitude": at[1], "accuracy": 5})
            seed = {"sfc.test": "1", "sfc.state": json.dumps({"port": 11, "screen": "day", "navDash": True}), "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.ver": '"9.9.9"', "sfc.lastBackup": str(FIX * 1000), **({"sfc.navTo": json.dumps(nav)} if nav else {})}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.errs = []; patient.limit(pg, 8000); pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_system_time(FIX)
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await ready(pg); return ctx, pg

        async def ready(pg): await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)
        async def again(pg): await pg.reload(wait_until="domcontentloaded"); await ready(pg)
        async def sail(ctx, pg, at): await ctx.set_geolocation({"latitude": at[0], "longitude": at[1], "accuracy": 5}); await pg.wait_for_timeout(2500)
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

        # the words fit, also on the small phone and held sideways
        for vp in ((320, 568), (390, 844), (844, 390)):
            ctx, pg = await opened(OFF, course, vp); x = await pg.evaluate(FIT); check(f"3_{vp[0]}_the_words_fit", x == [], x); await pg.screenshot(path=f"/tmp/start-line-{vp[0]}.png"); await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
