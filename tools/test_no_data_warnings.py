"""Today's data doesn't load (the chart file, the harbor list, or both): the map's top label, Home and Plan still tell the home harbor's own marine
warning, saved or new, and the label says the data didn't load on its second line (spec: "Three small screen faults", 1). Before Dec 23, 2026 the label
said only "Couldn't load today's data", and without the harbor list every harbor got San Diego's warnings.
    python3 tools/run_gate.py --only test_no_data_warnings.py"""
import asyncio, datetime, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc); H = datetime.timedelta(hours=1)   # Friday Dec 11, 12:15 PM in San Diego
GALE, SCA, FAIL, NOT = "Gale Warning", "Small Craft Advisory", "Couldn’t load today’s data", "Warnings not checked"
def ms(h): return int((FIX + h * H).timestamp() * 1000)
def iso(h): return (FIX + h * H).isoformat()
def alert(event, zone, start=-1, end=20): return {"properties": {"id": f"{event} {zone}", "event": event, "headline": "test", "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": [zone]},
    "sender": "w-nws.webmaster@noaa.gov", "sent": iso(-2), "messageType": "Alert", "status": "Actual", "severity": "Moderate", "certainty": "Likely", "urgency": "Expected", "onset": iso(start), "expires": iso(end), "ends": iso(end), "references": []}}
def reply(*a): return {"type": "FeatureCollection", "updated": iso(-0.02), "features": list(a)}
def led(g, event): return g["first"].lower().removeprefix("last known · ").startswith(event.lower())
def unsaid(g, event): return event.lower() not in str(g).lower()
APP, SPOTS = "app.json", "spots.json"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900]}", flush=True)
TOLD = """(() => { const t = document.querySelector('#stamp'), c = document.querySelector('#warnChip'), b = document.querySelector('#alertBox'), w = s => (s || '').replace(/\\s+/g, ' ').trim();
  return { first: w((t.querySelector('.sl b') || {}).textContent), second: w((t.querySelector('.sl small') || {}).textContent), all: w(t.textContent), said: t.getAttribute('aria-label'), red: t.classList.contains('warn'),
    cut: [...t.querySelectorAll('.sl b, .sl small')].some(e => e.scrollWidth > e.clientWidth + 1), home: c.hidden ? '' : w(c.textContent), plan: b.hidden ? '' : w(b.textContent), card: w((document.querySelector('[data-card="warn"]') || {}).textContent), marine: w(document.querySelector('#mfText').textContent) }; })()"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(port, live, before=None, blocked=(APP,), width=390, fixed=True, slow=None, slow2=None, forget=False):
            """A phone with this home port. `before`: the Weather Service's answer on an ordinary start first, so the phone has a saved warning and knows its harbor; `live`: its answer once
            the data is blocked (None: no answer)."""
            box = {"reply": before if before is not None else live, "asked": 0, "calls": []}   # "hang": the Weather Service never answers
            ctx = await b.new_context(viewport={'width': width, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', '{\"port\":%d}');" % port)
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
            await (pg.clock.set_fixed_time(FIX) if fixed else pg.clock.install(time=FIX))
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def nws(r):
                box["asked"] += 1
                if box["reply"] == "hang": box["calls"].append(r); return
                await answer(r, box["reply"])
            await pg.route("https://api.weather.gov/alerts/active*", nws)
            if before is not None:
                await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await settle(pg, fixed); box.update(reply=live, asked=0)
            if forget: await pg.evaluate("localStorage.removeItem('sfc.homeWaters')")
            box["held"] = []
            if slow: await pg.route(f"**/data/{slow}*", lambda r: box["held"].append(r))   # no answer until the test gives one
            box["held2"] = []
            if slow2: await pg.route(f"**/data/{slow2}*", lambda r: box["held2"].append(r))
            for f in blocked: await pg.route(f"**/data/{f}*", lambda r: r.abort())
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("#line .hfail" if blocked else "#home" if slow else "body[data-ready='1']", state="attached", timeout=60000); await settle(pg, fixed)
            return ctx, pg, errs, box
        async def answer(r, a):
            if a is None: await r.abort()
            else: await r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(a))
        BACK = "document.dispatchEvent(new Event('visibilitychange')); dispatchEvent(new Event('online'))"   # the phone wakes with a signal
        async def until(pg, ok, step=200, most=60):   # the page's clock is ours, the network's isn't: a little of each until it's so
            for _ in range(most):
                await pg.clock.run_for(step); await asyncio.sleep(.05); g = await pg.evaluate(TOLD)
                if ok(g): break
            await pg.clock.run_for(400); await asyncio.sleep(.05); return await pg.evaluate(TOLD)   # Home draws just after the label
        async def settle(pg, fixed): await (pg.wait_for_timeout(900) if fixed else pg.clock.run_for(1500))

        # ---- the harbor's warning leads, the failure is under it; saved (the Weather Service doesn't answer either) or just issued
        for files in ((APP,), (SPOTS,), (APP, SPOTS)):
            n = "+".join(f[:-5] for f in files)
            ctx, pg, errs, box = await phone(2, None, before=reply(alert(GALE, "PZZ740")), blocked=files); g = await pg.evaluate(TOLD)
            check(f"{n}: a_saved_warning_leads_the_label", led(g, GALE) and g["second"] == FAIL and g["red"] and not g["cut"] and not errs, [g, errs])
            check(f"{n}: and_a_screen_reader_hears_both", GALE.lower() in g["said"].lower() and FAIL in g["said"], g["said"])
            check(f"{n}: and_home_and_plan_tell_it", GALE in g["home"] and GALE in g["plan"], g)
            check(f"{n}: and_the_weather_service_was_asked", box["asked"] >= 1, box["asked"]); await ctx.close()
        # A saved pair of LA forecast zones is also used by ports outside the extra warning area.
        for port in (0, 8):
            ctx, pg, errs, box = await phone(port, None, before=reply(alert(GALE, "PZZ745")), blocked=(APP, SPOTS))
            g = await pg.evaluate(TOLD)
            saved = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.homeWaters'))")
            check(f"chartless_{port}_keeps_its_waters", saved == {"port": port, "z": ["PZZ655", "PZZ676"]} and
                  (led(g, GALE) and GALE in g["home"] and GALE in g["plan"] if port == 0 else unsaid(g, GALE))
                  and not errs, [g, saved, errs])
            await ctx.close()
        ctx, pg, errs, box = await phone(2, reply(alert(SCA, "PZZ745")), before=reply()); g = await pg.evaluate(TOLD)
        check("a_warning_issued_since_is_told", led(g, SCA) and "offshore" in g["first"] and g["second"] == FAIL and SCA in g["home"] and not errs, [g, errs]); await ctx.close()
        ctx, pg, errs, box = await phone(2, reply(alert(GALE, "PZZ740")), before=reply(), width=320); g = await pg.evaluate(TOLD)
        check("the_label_fits_the_smallest_phone", led(g, GALE) and g["second"] == FAIL and not g["cut"], g); await ctx.close()

        # The original pair stays the same. A southern coastal warning applies only to the two nearest harbors.
        for port in (0, 11, 9):
            ctx, pg, errs, box = await phone(port, None, before=reply(alert(GALE, "PZZ740")), blocked=(APP, SPOTS))
            g = await pg.evaluate(TOLD)
            saved = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.homeWaters'))")
            check(f"chartless_southern_inshore_{port}", saved == {"port": port, "z": ["PZZ655", "PZZ676"]} and
                  (led(g, GALE) and GALE in g["home"] and GALE in g["plan"] and "offshore" not in g["said"].lower()
                   if port in (0, 11) else unsaid(g, GALE)) and not errs, [g, saved, errs])
            await ctx.close()
        # ---- nothing to warn of, or not known
        ctx, pg, errs, box = await phone(2, reply(), before=reply(alert(GALE, "PZZ740"))); g = await pg.evaluate(TOLD)
        check("a_warning_that_is_gone_goes", g["all"] == FAIL and g["said"].startswith(FAIL) and not g["home"] and not g["plan"] and not g["red"], g); await ctx.close()
        ctx, pg, errs, box = await phone(2, None); g = await pg.evaluate(TOLD)
        check("no_answer_and_nothing_saved_says_not_checked", g["first"] == NOT and g["second"] == FAIL and "check" in g["home"].lower() and g["plan"], g); await ctx.close()

        ctx, pg, errs, box = await phone(2, "hang"); g = await pg.evaluate(TOLD)
        check("no_answer_yet_says_not_checked_too", g["first"] == NOT and g["second"] == FAIL and g["home"].startswith("Couldn’t check") and "couldn’t be checked" in g["plan"], g); await ctx.close()
        ctx, pg, errs, box = await phone(2, "hang", blocked=(), fixed=False); g0 = await pg.evaluate(TOLD)   # an ordinary start, and the Weather Service never answers
        await pg.clock.run_for(16000); g = await pg.evaluate(TOLD); check("nor_does_an_ordinary_start_stay_silent", g["first"] == NOT and FAIL not in g["all"] and g["home"].startswith("Couldn’t check"), [g0, g]); await ctx.close()

        ctx, pg, errs, box = await phone(12, "hang", blocked=(), fixed=False); await pg.clock.run_for(16000); g = await pg.evaluate(TOLD)
        check("ensenada_has_nothing_to_wait_for", NOT not in g["all"] and not g["home"] and "check" not in g["plan"], g); await ctx.close()
        ctx, pg, errs, box = await phone(2, None, fixed=False)   # no signal at the start, and it comes back in 20 seconds
        box["reply"] = reply(alert(GALE, "PZZ740")); await pg.clock.run_for(20000); await pg.evaluate("dispatchEvent(new Event('online'))"); g = await until(pg, lambda g: led(g, GALE))
        check("a_signal_back_in_20_seconds_tells_the_warning", led(g, GALE) and g["second"] == FAIL, g); await ctx.close()
        ctx, pg, errs, box = await phone(2, reply(alert(GALE, "PZZ740")), blocked=(), slow=APP, fixed=False)   # the chart neither comes nor fails
        await pg.clock.run_for(9000); g = await until(pg, lambda g: led(g, GALE)); check("a_chart_that_hangs_doesnt_hold_the_warnings", led(g, GALE) and g["second"].startswith("Loading") and GALE in g["home"], g); await ctx.close()
        ctx, pg, errs, box = await phone(5, reply(), slow=SPOTS, fixed=False)   # Plan's marine forecast, asked for before the harbor list came
        await pg.evaluate("document.querySelector('#stamp').click()"); await pg.clock.run_for(500); body = json.dumps({"properties": {"updated": iso(-2), "periods": [{"name": "TODAY", "detailedForecast": "W wind 25 kt in the channel."}]}})
        await pg.route("https://api.weather.gov/zones/coastal/PZZ650/forecast", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=body))
        g0 = await pg.evaluate(TOLD); await box["held"][0].continue_()
        g = await until(pg, lambda g: "channel" in g["marine"])
        check("a_late_harbor_list_brings_plans_marine_forecast", "harbors" in g0["marine"] and "in the channel" in g["marine"], [g0, g]); await ctx.close()

        # ---- several checks at once (the third review, Dec 23): a good answer counts even while a newer check hangs, and a signal that flaps doesn't ask each time
        gale = reply(alert(GALE, "PZZ740"))
        ctx, pg, errs, box = await phone(2, None, fixed=False); await pg.clock.run_for(20000); box.update(reply="hang", asked=0)
        for _ in range(10): await pg.evaluate(BACK); await pg.clock.run_for(300)
        check("a_flapping_signal_asks_once", box["asked"] == 1, box["asked"])
        await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.clock.run_for(16000); await pg.evaluate(BACK); await pg.clock.run_for(500); n = len(box["calls"]); await answer(box["calls"][0], gale); g = await until(pg, lambda g: led(g, GALE))
        check("a_good_answer_counts_while_a_newer_check_hangs", n >= 2 and led(g, GALE) and GALE in g["home"] and GALE in g["plan"], [n, g])
        await answer(box["calls"][-1], reply()); g = await until(pg, lambda g: unsaid(g, GALE)); check("and_the_newer_answer_has_the_last_word", unsaid(g, GALE), g); await ctx.close()
        def dated(minutes, *w): return {**reply(*w), "updated": iso(-minutes / 60)}   # the service's list as it stood that many minutes ago
        ctx, pg, errs, box = await phone(2, "hang", before=dated(5), blocked=(), fixed=False); await pg.clock.run_for(16000); await pg.evaluate("document.querySelector('[data-refresh]').click()")   # (a second request goes out only when the first has had 15 seconds)
        await pg.clock.run_for(500)
        await until(pg, lambda g: len(box["calls"]) >= 2)
        await answer(box["calls"][-1], dated(60)); await until(pg, lambda g: False, most=8); await answer(box["calls"][0], dated(1, alert(GALE, "PZZ740"))); g = await until(pg, lambda g: led(g, GALE))
        check("an_old_copy_from_a_newer_check_never_blocks_the_new_list", len(box["calls"]) >= 2 and led(g, GALE) and GALE in g["home"], [len(box["calls"]), g]); await ctx.close()
        ctx, pg, errs, box = await phone(2, None, fixed=False); box["reply"] = gale; await pg.evaluate(BACK); await pg.clock.run_for(5000); g = await until(pg, lambda g: led(g, GALE))
        check("a_signal_back_in_2_seconds_isnt_missed", led(g, GALE), g); await ctx.close()
        ctx, pg, errs, box = await phone(2, "hang", blocked=(), slow=APP, fixed=False); await pg.clock.run_for(10000); n = len(box["calls"]); await box["held"][0].continue_()   # the chart comes just after the 10-second check went out
        await until(pg, lambda g: "Loading" not in g["all"])   # (the check that is out is the chart's too: no second request within 15 seconds)
        await answer(box["calls"][0], gale); g = await until(pg, lambda g: led(g, GALE))
        check("the_10_second_checks_answer_counts_after_the_chart_comes", n == 1 and len(box["calls"]) == 1 and led(g, GALE) and GALE in g["home"] and "Loading" not in g["all"], [n, g]); await ctx.close()
        ctx, pg, errs, box = await phone(2, None, blocked=(), slow=APP, fixed=False); await pg.clock.run_for(12000); box["reply"] = gale; await pg.evaluate(BACK); await pg.clock.run_for(5000); g = await until(pg, lambda g: led(g, GALE))
        check("a_signal_back_while_the_chart_hangs_asks_too", led(g, GALE), g); await ctx.close()
        ctx, pg, errs, box = await phone(12, "hang", blocked=(), fixed=False); await pg.clock.run_for(16000); await pg.evaluate("(() => { const p = document.querySelector('#port'); p.value = '2'; p.dispatchEvent(new Event('change')); })()"); await pg.clock.run_for(1500); g = await pg.evaluate(TOLD)
        check("from_ensenada_to_mission_bay_says_not_checked", g["first"] == NOT and g["home"].startswith("Couldn’t check") and "couldn’t be checked" in g["plan"], g); await ctx.close()
        ctx, pg, errs, box = await phone(2, "hang", before=gale, blocked=(), slow=APP); g = await pg.evaluate(TOLD)
        check("a_saved_warning_leads_the_label_from_the_start", led(g, GALE) and g["second"].startswith("Loading") and GALE in g["plan"] and not box["asked"], g); await ctx.close()
        ctx, pg, errs, box = await phone(2, gale, blocked=(), slow=APP, slow2=SPOTS, fixed=False); await pg.clock.run_for(9000); g0 = await until(pg, lambda g: g["first"] == NOT); await box["held2"][0].continue_()
        g = await until(pg, lambda g: led(g, GALE))
        check("a_harbor_list_after_the_check_updates_every_screen", g0["first"] == NOT and "still loading" in g0["plan"] and led(g, GALE) and GALE in g["home"] and GALE in g["plan"] and "harbors" not in g["plan"], [g0, g]); await ctx.close()

        # ---- two loads at once: the one that dies says nothing over the one that got through; and a slow chart doesn't hide a saved warning
        both = reply(alert(GALE, "PZZ650"), alert(SCA, "PZZ740")); here = reply(alert(GALE, "PZZ740"))
        ctx, pg, errs, box = await phone(2, here, before=here, blocked=(), slow=APP); g = await pg.evaluate(TOLD)
        check("while_the_chart_is_on_its_way_home_tells_the_warning", GALE in g["home"], g)
        await pg.unroute(f"**/data/{APP}*"); await pg.evaluate("document.querySelector('[data-refresh]').click()"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
        await box["held"][0].abort(); await pg.wait_for_timeout(700); g = await pg.evaluate(TOLD); check("a_late_failure_never_covers_a_good_load", FAIL not in g["all"] and led(g, GALE), g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, before=both, blocked=(), slow=APP, forget=True); g = await pg.evaluate(TOLD)
        check("the_first_start_after_the_update_too", GALE in g["home"] and unsaid(g, SCA), g); await ctx.close()

        # ---- the harbor's own waters, not San Diego's (Ventura: PZZ650 and PZZ676)
        for files in ((APP,), (SPOTS,), (APP, SPOTS)):
            n = "+".join(f[:-5] for f in files)
            ctx, pg, errs, box = await phone(5, both, before=both, blocked=files); g = await pg.evaluate(TOLD)
            check(f"{n}: ventura_gets_its_own_warning_and_only_that", led(g, GALE) and "offshore" not in g["first"] and unsaid(g, SCA) and GALE in g["home"] and GALE in g["plan"], g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, blocked=(APP,)); g = await pg.evaluate(TOLD)   # its first start ever: the harbor list alone says which waters
        check("the_harbor_list_alone_is_enough", led(g, GALE) and unsaid(g, SCA), g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, before=both, blocked=(APP,), slow=SPOTS); g = await pg.evaluate(TOLD)
        check("a_harbor_list_still_on_its_way_holds_nothing_up", led(g, GALE) and unsaid(g, SCA) and g["second"] == FAIL, g); await ctx.close()
        for port, name in ((5, "ventura"), (2, "mission_bay")):
            ctx, pg, errs, box = await phone(port, both, blocked=(SPOTS,)); g = await pg.evaluate(TOLD)
            check(f"{name}: waters_not_known_says_not_checked", g["first"] == NOT and g["second"] == FAIL and g["home"].startswith("Couldn’t check warnings") and "Marine warnings couldn’t be checked" in g["plan"] and unsaid(g, GALE) and not errs, [g, errs])
            check(f"{name}: and_why_with_no_time", "list of harbors didn’t load" in g["plan"] and "No answer" not in g["plan"] and "since" not in g["home"] + g["plan"] and "Last complete check" not in g["card"], g)
            await pg.evaluate("document.querySelector('#stamp').click()"); await pg.wait_for_timeout(700); g = await pg.evaluate(TOLD); href = await pg.evaluate("document.querySelector('#alertBox .adv a').href")
            check(f"{name}: and_never_mexican_or_another_harbors_waters", "Mexican" not in str(g) and "harbor" in g["marine"] and "740" not in href, [g, href])
            await pg.unroute(f"**/data/{SPOTS}*"); await pg.evaluate("document.querySelector('#homeRetry').click()"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200); g = await pg.evaluate(TOLD)
            check(f"{name}: try_again_brings_the_harbors_own", led(g, GALE if port == 5 else SCA) and FAIL not in g["all"] and "Mexican" not in str(g) and "harbor" not in g["marine"], g); await ctx.close()
        ctx, pg, errs, box = await phone(12, both, before=both, blocked=(SPOTS,)); g = await pg.evaluate(TOLD)
        check("ensenada_never_gets_san_diegos", unsaid(g, SCA) and unsaid(g, GALE), g)
        check("and_is_told_what_it_always_is", g["all"] == FAIL and not g["home"] and "Mexican waters" in g["plan"] and "checked" not in g["plan"], g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, before=both, blocked=(SPOTS,))
        await pg.evaluate("(() => { const s = JSON.parse(localStorage.getItem('sfc.state')); s.port = 2; localStorage.setItem('sfc.state', JSON.stringify(s)); })()"); await pg.goto("about:blank"); await pg.goto(BASE + "index.html")
        await pg.wait_for_selector("#line .hfail", state="attached", timeout=60000); await pg.wait_for_timeout(900); g = await pg.evaluate(TOLD)
        check("another_harbors_waters_are_never_used", g["first"] == NOT and unsaid(g, GALE), g); await ctx.close()

        # ---- a warning that starts, and one that ends, while the data is still missing; then Try again
        ctx, pg, errs, box = await phone(2, None, before=reply(alert(SCA, "PZZ740", 13, 14)), fixed=False); g = await pg.evaluate(TOLD)
        check("one_over_12_hours_away_isnt_on_the_label", SCA.lower() not in g["first"].lower() and SCA in g["home"], g)
        await pg.clock.fast_forward("01:05:00"); await pg.clock.run_for(35000); g = await pg.evaluate(TOLD)
        check("then_it_is", SCA.lower() in g["first"].lower(), g)
        n = box["asked"]; await pg.evaluate("dispatchEvent(new Event('online'))"); await until(pg, lambda g: box["asked"] > n, most=30); check("a_signal_back_asks_for_warnings_at_once", box["asked"] == n + 1, [n, box["asked"]])
        n = box["asked"]; await pg.clock.run_for(11 * 60000); check("and_warnings_are_asked_for_every_10_minutes", box["asked"] > n, [n, box["asked"]])
        await pg.unroute(f"**/data/{APP}*"); box["reply"] = reply(alert(GALE, "PZZ740")); await pg.evaluate("document.querySelector('#homeRetry').click()")
        for _ in range(60):
            await pg.clock.run_for(500)
            if await pg.evaluate("document.body.dataset.ready === '1'"): break
        await pg.clock.run_for(1500); g = await pg.evaluate(TOLD)
        check("try_again_brings_the_ordinary_label", FAIL not in g["all"] and led(g, GALE) and g["second"] and not errs, [g, errs]); await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); return len(fails)
sys.exit(1 if asyncio.run(main()) else 0)
