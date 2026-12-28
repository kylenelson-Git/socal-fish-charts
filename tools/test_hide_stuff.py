"""Hide my stuff can be switched off again after the app restarts (spec: "0.36.87 (Hide my stuff), the requirement").
Found Dec 27, 2026: with it on, the Log book said "Turn it off in My spots", but My spots left out the only way to the switch, so a
person's spots looked lost. Every spot and catch here is invented, and nothing may leave the phone.
    python3 tools/run_gate.py --only test_hide_stuff.py"""
import asyncio, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get("HIDE_SHOTS", "/tmp/hide-shots"); os.makedirs(OUT, exist_ok=True)
FIX = 1797020100000   # the pinned data's moment, Dec 11, 2026, 12:15 PM in San Diego
NAMES = ["Gull Rock", "Tin Can Reef"]
MARKS = [{"id": "m1", "name": NAMES[0], "lat": 32.861, "lon": -117.402, "type": "reef", "t": "2026-09-01T15:00:00Z"}, {"id": "m2", "name": NAMES[1], "lat": 32.705, "lon": -117.331, "type": "reef", "t": "2026-09-02T15:00:00Z"}]
LOG = [{"id": "k1", "v": 1, "t": "2026-12-09T15:10:00Z", "lat": 32.861, "lon": -117.402, "src": "gps", "species": "Yellowtail", "count": 3, "kept": "kept", "size": None, "bait": "Sardine", "method": "Drift", "notes": "", "photo": None,
        "cond": {"live": True, "spot": {"n": NAMES[0], "nm": 0.2}}}]
SEED = """async es => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1);
  r.onupgradeneeded = () => { const d = r.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  await new Promise((res, rej) => { const tx = db.transaction(['log'], 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = res; tx.onerror = () => rej(tx.error); }); db.close(); }"""
# what a view shows, and its button: in sight, big enough, and nothing over it
LOOK = """sel => { const box = document.querySelector(sel), see = e => !!e && e.checkVisibility() && e.getClientRects().length > 0, b = [...document.querySelectorAll('#hlog button, #logForm button')].filter(e => see(e) && box.contains(e) && e.textContent.trim() === 'Show my stuff');
  const at = b.map(e => { e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(), h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return { w: Math.round(r.width), h: Math.round(r.height), on: !!h && e.contains(h), out: r.right > innerWidth || r.left < 0 }; });
  return { text: see(box) ? box.innerText.replace(/\\s+/g, ' ') : '', b: at }; }"""
HIDDEN = "JSON.parse(localStorage.getItem('sfc.state')).hide"
passes, fails = 0, []
def check(name, ok, info=""):
    global passes
    if ok: passes += 1; print("PASS", name, flush=True)
    else: fails.append(name); print("FAIL", name + ":", json.dumps(info, default=str)[:700], flush=True)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(hide=True, vp=(390, 844), extra="", **state):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block")
            seed = {"sfc.test": "1", "sfc.state": json.dumps({"port": 2, "screen": "day", "hide": hide, **state}), "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.ver": '"9.9.9"', "sfc.lastBackup": str(FIX), "sfc.marks": json.dumps(MARKS)}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); }} catch (e) {{}}" + extra)
            pg = await ctx.new_page(); pg.errs, pg.out = [], []; patient.limit(pg, 8000); pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_system_time(FIX)
            def gate(r):
                if r.request.url.startswith(BASE): return r.continue_()
                pg.out.append(r.request.url[:200]); return r.abort()
            await pg.route("**/*", gate); await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.evaluate(SEED, LOG); await restart(pg); return ctx, pg

        async def restart(pg): await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1000)
        async def tap(pg, sel, ms=700): await pg.click(sel); await pg.wait_for_timeout(ms)
        async def openlog(pg):
            if await pg.is_hidden("#home") and await pg.is_hidden("#hbar"): await tap(pg, "#brandHome")
            await tap(pg, "#tiles [data-go=log]" if await pg.is_visible("#home") else "#hbar [data-bar=log]", 900)
        async def view(pg, v): await tap(pg, f".hlogtabs [data-lt={v}]", 900)
        good = lambda x: len(x["b"]) == 1 and x["b"][0]["h"] >= 44 and x["b"][0]["on"] and not x["b"][0]["out"]
        bare = lambda x: not any(n in x["text"] for n in NAMES) and "Yellowtail" not in x["text"]
        VIEWS = {"catches": ("#hlog", "Yellowtail"), "patterns": ("#hlogPat", "Yellowtail"), "spots": ("#hlogSpots", NAMES[1])}

        # the way a tester does it: hide in Routes, tracks and more, restart, then look for the way back
        ctx, pg = await page(hide=False); await openlog(pg); await view(pg, "spots"); await tap(pg, "#hlogSpots [data-sa=more]", 900); await tap(pg, "#hideBtn"); check("1_hidden_from_routes_tracks_and_more", await pg.evaluate(HIDDEN) is True)
        await restart(pg); check("1_still_hidden_after_a_restart", await pg.evaluate(HIDDEN) is True); await openlog(pg)
        for v, (box, back) in VIEWS.items():
            await view(pg, v); x = await pg.evaluate(LOOK, box); await pg.screenshot(path=f"{OUT}/hidden-{v}.png")
            check(f"2_{v}_has_one_show_my_stuff_button", good(x), x); check(f"2_{v}_says_nothing_was_deleted_and_names_nothing", "Hide my stuff is on" in x["text"] and "Nothing was deleted" in x["text"] and bare(x), x["text"])
        await ctx.close()

        # each view's button brings everything back, and it stays back
        for v, (box, back) in VIEWS.items():
            ctx, pg = await page(); await openlog(pg); await view(pg, v); n = (await pg.evaluate(LOOK, box))["b"]
            if n: await tap(pg, f"{box} button:text-is('Show my stuff'):visible", 1200)
            x = await pg.evaluate(LOOK, box); f = await pg.evaluate("(() => { const a = document.activeElement; return !!a && a !== document.body && a.checkVisibility() && !!a.closest('#hlog'); })()"); await pg.screenshot(path=f"{OUT}/shown-{v}.png")
            check(f"3_{v}_one_tap_brings_it_back", back in x["text"] and not x["b"] and "Hide my stuff is on" not in x["text"], x); check(f"3_{v}_the_keyboard_stays_on_the_page", f, f); check(f"3_{v}_the_map_has_its_spots_again", await pg.evaluate(HIDDEN) is False)
            await restart(pg); await openlog(pg)
            for w, (bx, bk) in VIEWS.items(): await view(pg, w); x = await pg.evaluate(LOOK, bx); check(f"3_{v}_{w}_is_back_after_a_restart", bk in x["text"] and not x["b"], x)
            check(f"3_{v}_no_errors_and_nothing_sent", not pg.errs and not any(str(m["lat"]) in u for m in MARKS for u in pg.out), [pg.errs, pg.out]); await ctx.close()

        # the catch form's list of your spots
        ctx, pg = await page(); await openlog(pg); await pg.evaluate("document.querySelector('#hlogNew').click()"); await pg.wait_for_selector("#lfMore:visible"); await pg.wait_for_timeout(1500); await tap(pg, "#lfMore", 1500)   # (a tap too soon after a form opens is ignored on purpose)
        if await pg.evaluate("document.querySelector('#lfWays').hidden"): await tap(pg, "#lfMove")
        await tap(pg, "#lfWays [data-way=spots]"); x = await pg.evaluate(LOOK, "#lfMineL"); await pg.screenshot(path=f"{OUT}/form.png"); check("4_the_catch_forms_list_has_the_button_too", good(x) and bare(x), x)
        if x["b"]: await tap(pg, "#lfMineL button:text-is('Show my stuff')", 800)
        x = await pg.evaluate(LOOK, "#lfMineL"); check("4_and_it_lists_your_spots", all(n in x["text"] for n in NAMES) and await pg.is_visible("#logForm"), x); check("4_no_errors", not pg.errs, pg.errs); await ctx.close()

        # the small phone, Night vision and full sun: in sight, nothing off the edge
        for name, vp, st in (("320", (320, 568), {}), ("side", (844, 390), {}), ("nv", (390, 844), {"screen": "night", "nightRed": True}), ("sun", (390, 844), {"screen": "sun"})):
            ctx, pg = await page(vp=vp, **st); await openlog(pg)
            for v, (box, _) in VIEWS.items(): await view(pg, v); x = await pg.evaluate(LOOK, box); await pg.screenshot(path=f"{OUT}/{name}-{v}.png"); check(f"5_{name}_{v}_button_in_sight", good(x), x)
            await ctx.close()

        # a log the phone can't read, with things hidden: My spots still has the way back
        ctx, pg = await page(extra="const _o = IDBFactory.prototype.open; IDBFactory.prototype.open = function (n, ...a) { if (n === 'sfc' && localStorage.getItem('t.nolog')) throw new Error('blocked'); return _o.call(this, n, ...a); };")
        await pg.evaluate("localStorage.setItem('t.nolog', '1')"); await restart(pg); await openlog(pg); await view(pg, "spots"); x = await pg.evaluate(LOOK, "#hlogSpots"); check("6_with_an_unreadable_log_the_button_is_there", good(x) and "Can’t read" in x["text"], x); await ctx.close()
        # Trip Plan's warning times: the app never says "safe" (Kyle), and the margin is an hour
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js")).read()
        check("7_the_trip_plan_says_1_hour_margin", "safety margin" not in src and src.count("Within your 1-hour margin") == 2, src.count("Within your 1-hour margin"))
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
