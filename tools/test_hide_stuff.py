"""Hide my stuff can be switched off again after the app restarts (spec: "0.36.87 (Hide my stuff), the requirement").
Found Dec 27, 2026: with it on, the Log book said "Turn it off in My spots", but My spots left out the only way to the switch, so a
person's spots looked lost. Every spot and catch here is invented, and nothing may leave the phone.
    python3 tools/run_gate.py --only test_hide_stuff.py"""
import asyncio, json, os, sys
from playwright.async_api import async_playwright
from plan_steps import plan_form, plan_ready
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get("HIDE_SHOTS", "/tmp/hide-shots"); os.makedirs(OUT, exist_ok=True)
FIX = 1797020100000   # the pinned data's moment, Dec 11, 2026, 12:15 PM in San Diego
NAMES = ["Gull Rock", "Tin Can Reef"]
MARKS = [{"id": "m1", "name": NAMES[0], "lat": 32.861, "lon": -117.402, "type": "reef", "t": "2026-09-01T15:00:00Z"}, {"id": "m2", "name": NAMES[1], "lat": 32.705, "lon": -117.331, "type": "reef", "t": "2026-09-02T15:00:00Z"}]
LOG = [{"id": "k1", "v": 1, "t": "2026-12-09T15:10:00Z", "lat": 32.861, "lon": -117.402, "src": "gps", "species": "Yellowtail", "count": 3, "kept": "kept", "size": None, "bait": "Sardine", "method": "Drift", "notes": "", "photo": None,
        "cond": {"live": True, "spot": {"n": NAMES[0], "nm": 0.2}}}]
EDGE = {"id": "m3", "name": "Old Kelp Edge", "lat": 32.69123, "lon": -117.26789, "type": "kelp", "t": "2026-09-03T15:00:00Z"}   # invented, off Point Loma: what Trip Plan offers for calico bass
CALICO = [{"id": f"c{i}", "v": 1, "t": f"2026-11-{10 + i}T15:00:00Z", "lat": 32.6912 + i * .0002, "lon": -117.2671, "species": "Calico bass", "count": 2, "kept": "released", "bait": "Swimbait",
           "cond": {"sst": {"f": 58 + i}, "cur": {"word": "Downhill"}, "tide": {"rising": True, "ft": 3.1}, "sun": {"phase": "dawn"}}} for i in range(1, 5)]
BAYSPOT = (33.4600, -117.6985, "Dana Point Harbor", "best")   # inside a harbor with one place of the app's own, which the test leaves out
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

        async def page(hide=True, vp=(390, 844), extra="", marks=MARKS, log=LOG, at=None, **state):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block", bypass_csp=True)
            seed = {"sfc.test": "1", "sfc.state": json.dumps({"port": 2, "screen": "day", "hide": hide, **state}), "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.ver": '"9.9.9"', "sfc.lastBackup": str(FIX), "sfc.marks": json.dumps(marks)}
            if at: await ctx.grant_permissions(["geolocation"]); await ctx.set_geolocation({"latitude": at[0], "longitude": at[1], "accuracy": 5})
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); }} catch (e) {{}}" + extra)
            pg = await ctx.new_page(); pg.errs, pg.out = [], []; patient.limit(pg, 8000); pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.set_system_time(FIX / 1000)
            def gate(r):
                if r.request.url.startswith(BASE): return r.continue_()
                pg.out.append(r.request.url[:200]); return r.abort()
            await pg.route("**/*", gate); await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.evaluate(SEED, log); await restart(pg); return ctx, pg

        async def restart(pg): await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1000)
        async def tap(pg, sel, ms=700): await pg.click(sel); await pg.wait_for_timeout(ms)
        async def openlog(pg):
            if await pg.is_hidden("#home") and await pg.is_hidden("#hbar"): await tap(pg, "#brandHome")
            await tap(pg, "#tiles [data-go=log]" if await pg.is_visible("#home") else "#hbar [data-bar=log]", 900)
        async def view(pg, v): await tap(pg, f".hlogtabs [data-lt={v}]", 900)
        good = lambda x: len(x["b"]) == 1 and x["b"][0]["h"] >= 44 and x["b"][0]["on"] and not x["b"][0]["out"]
        bare = lambda x: not any(n.lower() in x["text"].lower() for n in [*NAMES, "Yellowtail"])
        VIEWS = {"catches": ("#hlog", "Yellowtail"), "patterns": ("#hlogPat", "Yellowtail"), "spots": ("#hlogSpots", NAMES[1])}

        # A save is still a save when hidden. The phone's user can show everything again.
        hint = "It's hidden for now. Tap Show my stuff in the Log book."
        warning = "Nothing was deleted. Anyone using this phone can tap Show my stuff."
        async def words(pg, sel, phrase, tag, on):
            node = pg.locator(sel).first
            await node.wait_for(state="visible")
            msg = await node.inner_text()
            fits = await node.evaluate("""e => {
              const r = e.getBoundingClientRect();
              return r.left >= -1 && r.right <= innerWidth + 1 && e.scrollWidth <= e.clientWidth + 1
                && (e.id !== 'toast' || r.top >= 0 && r.bottom <= innerHeight);
            }""")
            check(tag, fits and msg.count(phrase) == int(on), [msg, fits])
            if on and sel == "#savedCard":
                room = await pg.evaluate("""() => document.querySelector('#svArt').getBoundingClientRect().right <= document.querySelector('#svT').getBoundingClientRect().left""")
                check(tag + "_title_clear_of_fish", room)
            if on: await pg.screenshot(path=f"{OUT}/{tag}.png")

        for width, height, scale, on in [(320, 568, 2, True), (390, 844, 1, True), (390, 844, 2, True), (320, 568, 1, False)]:
            ctx, pg = await page(hide=on, vp=(width, height), marks=[], log=[])
            tag = f"save_{width}_{scale}_{on}"
            await pg.evaluate("document.querySelector('#mapTile').click()")
            await pg.wait_for_timeout(500)
            if scale == 2:
                await pg.add_style_tag(content="#toast, #svNote, #svLine, .hlogmsg {font-size: 32px !important} #svT {font-size: 40px !important}")
            async def click(sel):
                await pg.locator(sel).first.evaluate("e => e.click()")
            async def pick():
                await pg.evaluate("sfcT.map.fire('click', {latlng:L.latLng(32.801,-117.38)}); 0")
            await pick(); await click("#markIt"); await click("#sfSave")
            await words(pg, "#toast", hint, tag + "_mark", on)
            await pick(); await click("#routeIt"); await click("#rbSave"); await click("#rbSave")
            await words(pg, "#toast", hint, tag + "_route", on)
            await pg.evaluate("""() => {
              navigator.geolocation.watchPosition = ok => { window.giveFix = ok; return 123; };
              navigator.geolocation.clearWatch = () => {};
              document.querySelector('#btnTrack').click();
              for (const latitude of [32.801, 32.802]) giveFix({timestamp:Date.now(),coords:{latitude,longitude:-117.38,accuracy:5}});
            }""")
            await pg.wait_for_timeout(1200)
            await click("#btnTrack")
            await pg.locator("#toast").filter(has_text="Saved ").wait_for(state="visible")
            await words(pg, "#toast", hint, tag + "_track", on)
            await click("#btnCatch"); await pg.wait_for_selector("#lfMore"); await pg.wait_for_timeout(820)
            await click('#lfSpecies [data-s="Yellowtail"]')
            await pg.wait_for_selector("#svUndo:visible")
            await words(pg, "#savedCard", hint, tag + "_quick", on)
            await pg.locator("#svDetails").scroll_into_view_if_needed()
            await pg.locator("#svDetails").click(trial=True)
            await pg.wait_for_timeout(1100); await click("#svClose"); await pg.wait_for_selector("#savedCard", state="hidden")
            await click("#btnCatch"); await pg.wait_for_selector("#lfMore"); await pg.wait_for_timeout(820)
            await click("#lfMore"); await pg.wait_for_timeout(820); await click('#lfSpecies [data-s="Yellowtail"]')
            await click("#lfSave"); await pg.wait_for_selector("#toast .undo")
            await words(pg, "#toast", hint, tag + "_form", on)
            if on:
                await pg.evaluate("document.querySelector('#toast').hidden = true")
                await openlog(pg)
                for v, (box, _) in VIEWS.items():
                    await view(pg, v)
                    await words(pg, box + " .hlogmsg", warning, tag + "_" + v, True)
                    show = pg.locator(box + " [data-act=show]")
                    await show.scroll_into_view_if_needed()
                    await show.click(trial=True)
                    check(tag + "_" + v + "_no_conflict", "Nobody else can see" not in await pg.locator(box).inner_text())
                await show.click()
                await pg.wait_for_timeout(350)
                check(tag + "_show", not await pg.evaluate(HIDDEN))
            check(tag + "_no_errors", not pg.errs, pg.errs)
            await ctx.close()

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
        # what else could name or count hidden things (GPT's review, Dec 27). Each is looked at with things showing first, so the check can't pass on an empty screen
        async def hide(pg): await pg.evaluate("document.querySelector('#hideBtn').click()"); await pg.wait_for_timeout(700)
        words = lambda pg, sel: pg.evaluate("s => (e => e ? e.innerText.replace(/\\s+/g, ' ') : '')(document.querySelector(s))", sel)
        at = (MARKS[0]["lat"], MARKS[0]["lon"])
        for on in (False, True):   # a catch logged on top of a saved spot
            ctx, pg = await page(hide=on, at=at); await openlog(pg); await pg.evaluate("document.querySelector('#hlogNew').click()"); await pg.wait_for_selector("#lfPos:visible"); await pg.wait_for_timeout(2500); x = await words(pg, "#lfPos")
            check(f"8_the_forms_place_{'does_not_name' if on else 'names'}_the_spot_it_is_at", "32°" in x and ("At " + NAMES[0] in x) is not on and (not on or NAMES[0] not in x), x); await ctx.close()

        # the catch form's fish: "Recent", the fish it starts on, its bait and the names you typed yourself all come from your catches
        LAST = "localStorage.setItem('sfc.logLast', JSON.stringify({ species: 'Yellowtail', kept: 'released', bait: 'Sardine', method: 'Drift', unit: 'lb' })); localStorage.setItem('sfc.logSpecies', JSON.stringify(['Moonfish']));"
        FISH = "(() => { const g = k => [...document.querySelectorAll(`#lfSpecies [data-g=${k}] [data-s]`)].map(b => b.dataset.s), on = document.querySelector('#lfSpecies .on'); return { recent: g('recent'), yours: g('yours'), on: on ? on.dataset.s : '', bait: document.querySelector('#lfBait').value, all: document.querySelectorAll('#lfSpecies [data-s]').length }; })()"
        for on in (False, True):
            ctx, pg = await page(hide=on, extra=LAST); await openlog(pg); await pg.evaluate("document.querySelector('#hlogNew').click()"); await pg.wait_for_selector("#lfMore:visible"); await pg.wait_for_timeout(1500); await tap(pg, "#lfMore", 1200); x = await pg.evaluate(FISH); await pg.screenshot(path=f"{OUT}/fish-{on}.png")
            if on: check("8_hidden_the_form_starts_fresh_and_names_no_catch", x["recent"] == [] and x["yours"] == [] and x["on"] == "Calico bass" and x["bait"] == "" and x["all"] > 20, x)
            else: check("8_the_form_offers_your_fish_when_they_show", x["recent"] == ["Yellowtail"] and x["yours"] == ["Moonfish"] and x["on"] == "Yellowtail" and x["bait"] == "Sardine", x)
            check(f"8_no_errors_{on}", not pg.errs, pg.errs); await ctx.close()
        # and a fish saved with one tap: it takes the last bait and method along only while your catches show
        ROWS = "async () => { const db = await new Promise((ok, no) => { const r = indexedDB.open('sfc'); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); }), all = await new Promise((ok, no) => { const r = db.transaction('log').objectStore('log').getAll(); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); }); db.close(); return all.map(e => [e.id, e.species, e.bait, e.method]); }"
        for on in (False, True):
            ctx, pg = await page(hide=on, extra=LAST); await openlog(pg); had = [r[0] for r in await pg.evaluate(ROWS)]; await pg.evaluate("document.querySelector('#hlogNew').click()"); await pg.wait_for_selector("#lfMore:visible"); await pg.wait_for_timeout(1500)
            await pg.locator('#lfSpecies [data-s="Yellowtail"]').first.click(); await pg.wait_for_selector("#svUndo:visible"); await pg.wait_for_timeout(1000); x = [r[1:] for r in await pg.evaluate(ROWS) if r[0] not in had]
            check(f"8_one_tap_{'while_hidden_brings_no_earlier_bait' if on else 'brings_the_last_bait_while_your_catches_show'}", x == [["Yellowtail", "", ""] if on else ["Yellowtail", "Sardine", "Drift"]], x); await ctx.close()

        # Trip Plan: your spots, your catches and your pattern
        ctx, pg = await page(hide=False, marks=[EDGE], log=CALICO, port=0); made = "document.querySelector('#planOut').textContent.replace(/\\s+/g, ' ')"; stamp = "sfcT.plan.stamp()"
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(300); await pg.select_option("#port2", label="Point Loma"); await pg.evaluate("document.querySelector('.tabs [data-tab=trip]').click()"); await pg.wait_for_timeout(500)
        await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15"); n = await pg.evaluate(stamp); await pg.click("#planGo"); await plan_ready(pg, n); await pg.wait_for_timeout(800)
        own = "(() => { const g = document.querySelector('#planFish optgroup'); return g ? g.label : ''; })()"; x = await pg.evaluate(made)
        check("9_the_plan_uses_your_spots_and_log_when_they_show", EDGE["name"] in x and "From your log (8 fish)" in x and await pg.evaluate(own) == "In your log" and "Hide my stuff" not in x, x[:600])
        n = await pg.evaluate(stamp); await hide(pg)
        try: await plan_ready(pg, n, 20000)
        except Exception: pass   # (no new plan: the checks below say so)
        await pg.wait_for_timeout(800); x = await pg.evaluate(made); await pg.screenshot(path=f"{OUT}/plan-hidden.png")
        check("9_hidden_the_plan_is_made_again_without_them", "Calico bass" in x and EDGE["name"] not in x and "· your spot" not in x and "From your log" not in x, [x[max(0, x.find(k) - 200):x.find(k) + 200] for k in (EDGE["name"], "· your spot", "From your log") if k in x] or x[:300])
        check("9_and_it_says_so_and_where_the_way_back_is", "Hide my stuff is on, so your spots and catches aren’t in this plan. The Log book has Show my stuff." in x, x[:900])
        check("9_the_fish_list_does_not_say_what_you_caught", await pg.evaluate(own) != "In your log" and await pg.evaluate("document.querySelector('#planFish').value") == "Calico bass", await pg.evaluate(own))
        n = await pg.evaluate(stamp); await hide(pg)   # the same button shows them again
        try: await plan_ready(pg, n, 20000)
        except Exception: pass
        await pg.wait_for_timeout(800); x = await pg.evaluate(made); check("9_shown_again_the_plan_has_them_back", EDGE["name"] in x and "From your log (8 fish)" in x and "Hide my stuff" not in x, x[:600]); check("9_no_errors", not pg.errs, pg.errs); await ctx.close()

        # a trip under way: its plan can't be made again (its start has gone by), so showing your stuff brings the same one back
        for tag, later, back in (("today", 40, "20:00"), ("past_midnight", 13 * 60, "04:00")):
            ctx, pg = await page(hide=False, marks=[EDGE], log=CALICO, port=0); await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(300); await pg.select_option("#port2", label="Point Loma"); await pg.evaluate("document.querySelector('.tabs [data-tab=trip]').click()"); await pg.wait_for_timeout(500)
            await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15"); await pg.click("#planDays [data-day='2026-12-11']"); await pg.fill("#backTime", back); await pg.wait_for_timeout(500)
            n = await pg.evaluate(stamp); await pg.click("#planGo"); await plan_ready(pg, n); await pg.wait_for_timeout(800)
            mid = "[document.querySelector('#planBox').innerText, document.querySelector('#planOut').innerText].join(' ').replace(/\\s+/g, ' ')"; places = "[...document.querySelectorAll('[data-plan-spot]')].map(e => e.textContent).join()"; start = "(e => e ? e.innerText.replace(/\\s+/g, ' ') : '')(document.querySelector('#planOut .tripTimes'))"
            x, p0, t0 = await pg.evaluate(mid), await pg.evaluate(places), await pg.evaluate(start); check(f"9_{tag}_the_plan_has_your_spot", EDGE["name"] in p0 and "Fri Dec 11" in x and t0, [p0, t0, x[:400]])
            await pg.clock.set_system_time(FIX / 1000 + later * 60); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(1500); p1 = await pg.evaluate(places); check(f"9_{tag}_still_there_later", p1 == p0, [p0, p1])
            await hide(pg); await pg.wait_for_timeout(6000); x = await pg.evaluate(mid); await pg.screenshot(path=f"{OUT}/plan-{tag}.png"); check(f"9_{tag}_hidden_it_names_nothing", EDGE["name"] not in x and "From your log" not in x, x[:500])
            if tag == "past_midnight": check("9_past_midnight_it_says_where_the_plan_went", "Your plan for this trip is hidden with your spots and catches. Show my stuff in the Log book brings it back." in x and "Trip date changed" not in x, x[:700])
            await hide(pg); await pg.wait_for_timeout(3000); x, p2, t2 = await pg.evaluate(mid), await pg.evaluate(places), await pg.evaluate(start)
            check(f"9_{tag}_shown_again_the_same_plan_is_back", p2 == p0 and t2 == t0 and "Fri Dec 11" in x and "is hidden with" not in x, [p2, t2, x[:500]]); 
            if tag == "past_midnight":   # hidden until after its return: it's over, and that's what it says
                await hide(pg); await pg.clock.set_system_time(FIX / 1000 + 18 * 3600); await hide(pg); await pg.wait_for_timeout(500); x = await pg.evaluate(mid); check("9_past_midnight_shown_after_its_return_it_is_over", "Trip date changed" in x and "is hidden with" not in x and not await pg.evaluate(places), x[:300])
            check(f"9_{tag}_no_errors", not pg.errs, pg.errs); await ctx.close()

        # a plan that stands only on your own spots (inside a harbor's bay): with nothing left to plan it is put away, and it comes back; a change made while hidden wins
        async def no_cove(r):   # the app's own place there is left out
            j = await (await r.fetch()).json(); k = "spots" if "spots" in j else "grounds"; j[k] = [x for x in j[k] if "Dana Cove" not in json.dumps(x)]; await r.fulfill(json=j)
        for tag in ("alone", "changed", "midnight"):
            ctx, pg = await page(hide=False, marks=[{**EDGE, "lat": BAYSPOT[0], "lon": BAYSPOT[1]}], log=[], port=0)
            for f in ("spots", "grounds"): await pg.route(f"**/data/{f}.json", no_cove)
            await restart(pg); await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(300); await pg.select_option("#port2", label=BAYSPOT[2]); await pg.evaluate("document.querySelector('.tabs [data-tab=trip]').click()"); await pg.wait_for_timeout(500)
            await plan_form(pg); await pg.select_option("#planFish", BAYSPOT[3]); await pg.evaluate("document.querySelector('#planBay').checked || document.querySelector('#planBay').click()"); await pg.click("#planDays [data-day='2026-12-11']")
            if tag == "midnight": await pg.fill("#backTime", "04:00")   # a trip that comes back after midnight
            await pg.click("#planGo"); await pg.wait_for_timeout(6000)
            p0 = await pg.evaluate(places); x = await pg.evaluate(mid); check(f"9_{tag}_the_plan_stands_on_your_spot", EDGE["name"] in p0 and "," not in p0, [p0, x[:500]])
            await hide(pg); await pg.wait_for_timeout(5000); x = await pg.evaluate(mid); check(f"9_{tag}_hidden_it_says_where_it_went", EDGE["name"] not in x and "Without your own spots there’s no plan for this trip. Show my stuff in the Log book brings it back." in x, x[:500])
            if tag == "changed": await plan_form(pg); await pg.click("#planDays [data-day='2026-12-12']"); await pg.wait_for_timeout(5000)
            if tag == "midnight": await pg.clock.set_system_time(FIX / 1000 + 13 * 3600); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(1500)
            await hide(pg); await pg.wait_for_timeout(3000); x, p2 = await pg.evaluate(mid), await pg.evaluate(places)
            if tag != "changed": check(f"9_{tag}_shown_again_it_is_back", p2 == p0 and "Fri Dec 11" in x and "Without your own spots" not in x, [p2, x[:500]])
            else: check("9_changed_the_old_days_plan_does_not_come_back", "Fri Dec 11" not in x and await pg.evaluate("document.querySelector('#planDays .on').dataset.day") == "2026-12-12", x[:500])
            check(f"9_{tag}_no_errors", not pg.errs, pg.errs); await ctx.close()

        # an open card of a saved spot goes with the spots; one of any other place stays
        ctx, pg = await page(hide=False); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
        CARD = "(e => e.checkVisibility() ? e.innerText : '')(document.querySelector('#readout'))"; await pg.evaluate("sfcT.short.tap(32.861, -117.402, sfcT.short.mark(sfcT.marks[0]))"); await pg.wait_for_timeout(600); x = await pg.evaluate(CARD); check("14_the_card_names_the_spot", NAMES[0].lower() in x.lower(), x[:300])
        await hide(pg); x = await pg.evaluate(CARD); check("14_hidden_its_card_is_gone", x == "", x[:300]); await pg.evaluate("sfcT.short.tap(32.80, -117.38)"); await hide(pg); await hide(pg); x = await pg.evaluate(CARD); check("14_a_card_of_open_water_stays", x != "", x[:200]); check("14_no_errors", not pg.errs, pg.errs); await ctx.close()

        # hidden while the older Log tab is still working out Spot match, or with the chartplotter box open: nothing comes back, no count stays
        ctx, pg = await page(hide=False, marks=[EDGE], log=CALICO); TAB = "document.querySelector('.tabs [data-tab=log]').click()"; await pg.evaluate(TAB); await pg.wait_for_timeout(1500); x = await pg.evaluate("document.querySelector('#logSpots').textContent"); check("15_spot_match_names_the_spot", "Spot match" in x and EDGE["name"] in x, x[:300])
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.evaluate("document.querySelector('#gpxBtn').click()"); x = await pg.evaluate("document.querySelector('#plotWhat').textContent"); check("15_the_open_chartplotter_box_counts", "1 spot" in x, x)
        await pg.evaluate("document.querySelector('#logSpots').innerHTML = ''; " + TAB + "; document.querySelector('#hideBtn').click()"); await pg.wait_for_timeout(1500); x = await pg.evaluate("[document.querySelector('#logSpots').textContent, document.querySelector('#plotWhat').textContent]")
        check("15_hidden_while_it_loads_it_stays_empty", x[0] == "", x[0][:300]); check("15_the_open_chartplotter_box_stops_counting", x[1].startswith("One file with all your spots"), x[1]); check("15_no_errors", not pg.errs, pg.errs); await ctx.close()

        # Go To set to a saved spot: guidance goes on, its name doesn't show, also after a restart
        ctx, pg = await page(hide=False, at=(32.80, -117.38), extra="if (!localStorage.getItem('t.nav')) { localStorage.setItem('t.nav', '1'); localStorage.setItem('sfc.navTo', JSON.stringify({ lat: %s, lon: %s, name: %s })); }" % (*at, json.dumps(NAMES[0])))
        await pg.wait_for_timeout(1500); x = await pg.evaluate("document.querySelector('#navName').textContent"); check("10_go_to_names_the_spot_when_it_shows", x == NAMES[0], x)
        bar = "[document.querySelector('#navName').textContent, document.querySelector('#navbar').innerText.replace(/\\s+/g, ' '), [...document.querySelectorAll('[aria-label^=\"Show Go To\"]')].map(e => e.getAttribute('aria-label')).join()]"
        await hide(pg); x = await pg.evaluate(bar); check("10_hidden_go_to_says_your_spot", x[0] == "Your spot" and NAMES[0] not in " ".join(x) and "nm" in x[1].lower(), x)
        await restart(pg); await pg.wait_for_timeout(1500); x = await pg.evaluate(bar); check("10_also_after_a_restart", x[0] == "Your spot" and NAMES[0] not in " ".join(x) and "nm" in x[1].lower(), x)
        await hide(pg); x = await pg.evaluate(bar); check("10_shown_again_the_name_is_back", x[0] == NAMES[0], x); check("10_no_errors", not pg.errs, pg.errs); await ctx.close()

        # Backup and the chartplotter file count nothing; a catch's own page doesn't open it
        for on in (False, True):
            ctx, pg = await page(hide=on); await openlog(pg); await pg.evaluate("document.querySelector('#hlogBackup').click()"); await pg.wait_for_timeout(900); x = await words(pg, "#hlogIO")
            if on: check("11_hidden_backup_counts_nothing_but_holds_everything", "back up everything" in x.lower() and "A backup holds everything, also what’s hidden." in x and "1 catch" not in x and "2 spots" not in x, x)
            else: check("11_backup_says_what_it_holds", "1 catch" in x and "2 spots" in x, x)
            await pg.evaluate("document.querySelector('#gpxBtn').click()"); await pg.wait_for_timeout(300); x = await pg.evaluate("document.querySelector('#plotWhat').textContent"); check(f"11_the_chartplotter_file_{'does_not_count' if on else 'counts'}", ("2 spots" in x) is not on and x.startswith("One file with"), x); await ctx.close()
        ctx, pg = await page(hide=False); await openlog(pg); await tap(pg, "#hlogMain .hlrow", 700)
        x = await words(pg, "#hlogDetail"); check("12_a_catchs_page_shows_it", "yellowtail" in x.lower(), x[:300]); await hide(pg); x = await pg.evaluate(LOOK, "#hlogDetail"); check("12_hidden_its_page_says_so_with_the_button", good(x) and bare(x) and "Nothing was deleted" in x["text"], x)
        await restart(pg); await pg.wait_for_timeout(1500); x = await words(pg, "#hlog"); check("12_and_after_a_restart_there", bare({"text": x}) and "Nothing was deleted" in x, x[:300]); check("12_no_errors", not pg.errs, pg.errs); await ctx.close()

        # the older lists, behind Routes, tracks and more
        ctx, pg = await page(); x = await pg.evaluate("['#markList', '#routeList', '#trackList', '#logList'].map(s => document.querySelector(s).textContent)"); check("13_the_older_lists_say_nothing_was_deleted", all("Hidden. Nothing was deleted." in t and "Show my stuff" in t for t in x), x); await ctx.close()

        # Trip Plan's warning times: the app never says "safe" (Kyle), and the margin is an hour
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web", "app.js")).read()
        check("7_the_trip_plan_says_1_hour_margin", "safety margin" not in src and src.count("Within your 1-hour margin") == 2, src.count("Within your 1-hour margin"))
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
