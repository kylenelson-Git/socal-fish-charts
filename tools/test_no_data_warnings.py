"""Today's data doesn't load (the chart file, the harbor list, or both): the map's top label, Home and Plan still tell the home harbor's own marine
warning, saved or new, and the label says the data didn't load on its second line (spec: "Three small screen faults", 1). Before Dec 23, 2026 the label
said only "Couldn't load today's data", and without the harbor list every harbor got San Diego's warnings.
    python3 tools/run_gate.py --only test_no_data_warnings.py"""
import asyncio, datetime, json, sys
from playwright.async_api import async_playwright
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
    cut: [...t.querySelectorAll('.sl b, .sl small')].some(e => e.scrollWidth > e.clientWidth + 1), home: c.hidden ? '' : w(c.textContent), plan: b.hidden ? '' : w(b.textContent) }; })()"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(port, live, before=None, blocked=(APP,), width=390, fixed=True, slow=False):
            """A phone with this home port. `before`: the Weather Service's answer on an ordinary start first, so the phone has a saved warning and knows its harbor; `live`: its answer once
            the data is blocked (None: no answer)."""
            box = {"reply": before if before is not None else live, "asked": 0}
            ctx = await b.new_context(viewport={'width': width, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', '{\"port\":%d}');" % port)
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
            await (pg.clock.set_fixed_time(FIX) if fixed else pg.clock.install(time=FIX))
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def nws(r):
                box["asked"] += 1
                if box["reply"] is None: await r.abort()
                else: await r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(box["reply"]))
            await pg.route("https://api.weather.gov/alerts/active*", nws)
            if before is not None:
                await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await settle(pg, fixed); box.update(reply=live, asked=0)
            if slow: await pg.route(f"**/data/{SPOTS}*", lambda r: None)   # never answers
            for f in blocked: await pg.route(f"**/data/{f}*", lambda r: r.abort())
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("#line .hfail", state="attached", timeout=60000); await settle(pg, fixed)
            return ctx, pg, errs, box
        async def settle(pg, fixed): await (pg.wait_for_timeout(900) if fixed else pg.clock.run_for(1500))

        # ---- the harbor's warning leads, the failure is under it; saved (the Weather Service doesn't answer either) or just issued
        for files in ((APP,), (SPOTS,), (APP, SPOTS)):
            n = "+".join(f[:-5] for f in files)
            ctx, pg, errs, box = await phone(2, None, before=reply(alert(GALE, "PZZ740")), blocked=files); g = await pg.evaluate(TOLD)
            check(f"{n}: a_saved_warning_leads_the_label", led(g, GALE) and g["second"] == FAIL and g["red"] and not g["cut"] and not errs, [g, errs])
            check(f"{n}: and_a_screen_reader_hears_both", GALE.lower() in g["said"].lower() and FAIL in g["said"], g["said"])
            check(f"{n}: and_home_and_plan_tell_it", GALE in g["home"] and GALE in g["plan"], g)
            check(f"{n}: and_the_weather_service_was_asked", box["asked"] >= 1, box["asked"]); await ctx.close()
        ctx, pg, errs, box = await phone(2, reply(alert(SCA, "PZZ745")), before=reply()); g = await pg.evaluate(TOLD)
        check("a_warning_issued_since_is_told", led(g, SCA) and "offshore" in g["first"] and g["second"] == FAIL and SCA in g["home"] and not errs, [g, errs]); await ctx.close()
        ctx, pg, errs, box = await phone(2, reply(alert(GALE, "PZZ740")), before=reply(), width=320); g = await pg.evaluate(TOLD)
        check("the_label_fits_the_smallest_phone", led(g, GALE) and g["second"] == FAIL and not g["cut"], g); await ctx.close()

        # ---- nothing to warn of, or not known
        ctx, pg, errs, box = await phone(2, reply(), before=reply(alert(GALE, "PZZ740"))); g = await pg.evaluate(TOLD)
        check("a_warning_that_is_gone_goes", g["all"] == FAIL and g["said"].startswith(FAIL) and not g["home"] and not g["plan"] and not g["red"], g); await ctx.close()
        ctx, pg, errs, box = await phone(2, None); g = await pg.evaluate(TOLD)
        check("no_answer_and_nothing_saved_says_not_checked", g["first"] == NOT and g["second"] == FAIL and "check" in g["home"].lower() and g["plan"], g); await ctx.close()

        # ---- the harbor's own waters, not San Diego's (Ventura: PZZ650 and PZZ676)
        both = reply(alert(GALE, "PZZ650"), alert(SCA, "PZZ740"))
        for files in ((APP,), (SPOTS,), (APP, SPOTS)):
            n = "+".join(f[:-5] for f in files)
            ctx, pg, errs, box = await phone(5, both, before=both, blocked=files); g = await pg.evaluate(TOLD)
            check(f"{n}: ventura_gets_its_own_warning_and_only_that", led(g, GALE) and "offshore" not in g["first"] and unsaid(g, SCA) and GALE in g["home"] and GALE in g["plan"], g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, blocked=(APP,)); g = await pg.evaluate(TOLD)   # its first start ever: the harbor list alone says which waters
        check("the_harbor_list_alone_is_enough", led(g, GALE) and unsaid(g, SCA), g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, before=both, blocked=(APP,), slow=True); g = await pg.evaluate(TOLD)
        check("a_harbor_list_still_on_its_way_holds_nothing_up", led(g, GALE) and unsaid(g, SCA) and g["second"] == FAIL, g); await ctx.close()
        for port, name in ((5, "ventura"), (2, "mission_bay")):
            ctx, pg, errs, box = await phone(port, both, blocked=(SPOTS,)); g = await pg.evaluate(TOLD)
            check(f"{name}: waters_not_known_says_not_checked", g["first"] == NOT and g["second"] == FAIL and "check" in g["home"].lower() and "checked" in g["plan"] and unsaid(g, GALE) and not errs, [g, errs]); await ctx.close()
        ctx, pg, errs, box = await phone(12, both, before=both, blocked=(SPOTS,)); g = await pg.evaluate(TOLD)
        check("ensenada_never_gets_san_diegos", unsaid(g, SCA) and unsaid(g, GALE), g); await ctx.close()
        ctx, pg, errs, box = await phone(5, both, before=both, blocked=(SPOTS,))
        await pg.evaluate("(() => { const s = JSON.parse(localStorage.getItem('sfc.state')); s.port = 2; localStorage.setItem('sfc.state', JSON.stringify(s)); })()"); await pg.goto("about:blank"); await pg.goto(BASE + "index.html")
        await pg.wait_for_selector("#line .hfail", state="attached", timeout=60000); await pg.wait_for_timeout(900); g = await pg.evaluate(TOLD)
        check("another_harbors_waters_are_never_used", g["first"] == NOT and unsaid(g, GALE), g); await ctx.close()

        # ---- a warning that starts, and one that ends, while the data is still missing; then Try again
        ctx, pg, errs, box = await phone(2, None, before=reply(alert(SCA, "PZZ740", 13, 14)), fixed=False); g = await pg.evaluate(TOLD)
        check("one_over_12_hours_away_isnt_on_the_label", SCA.lower() not in g["first"].lower() and SCA in g["home"], g)
        await pg.clock.fast_forward("01:05:00"); await pg.clock.run_for(35000); g = await pg.evaluate(TOLD)
        check("then_it_is", SCA.lower() in g["first"].lower(), g)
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
