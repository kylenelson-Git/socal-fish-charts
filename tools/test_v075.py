"""v0.7.5: pick the day you're planning to fish
- Today tab: "Plan for" with a row of day buttons (Today, then each day the NWS forecast reaches) and a calendar for later
- tomorrow is picked to start; picking a day makes the plan for that day right away
- the wind map opens at that morning the next time Wind is tapped (once), and the plan has a button that goes there
- a date past the forecast still gives tides, sunrise, moon and season rules, and says wind and seas aren't forecast yet
- season rules follow the day picked (a January date gets the new-year groundfish note)
- the day buttons scroll sideways and never push the panel wider than the phone

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v075.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, datetime as dt
from zoneinfo import ZoneInfo
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}
WK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
CHIPS = "[...document.querySelectorAll('#planDays > *')].map(e => ({ t: e.innerText.trim(), on: e.classList.contains('on'), day: e.dataset.day || '' }))"

async def title_is(pg, prefix, tries=150):   # wait for the plan's title to start with the day (polling: the page's CSP forbids string evals)
    for _ in range(tries):
        t = await pg.evaluate("(document.querySelector('#planOut .plantitle') || {}).innerText || ''")
        if t.startswith(prefix): return True
        await pg.wait_for_timeout(200)
    return False

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    today = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
    name = lambda d: f"{WK[d.weekday()]} {d.day}"
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(2500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(3000)
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'"); await pg.wait_for_timeout(500)

        # the row: Today, the forecast days, then the calendar; tomorrow picked
        head = (await pg.inner_text("#planBox .planhead")).strip()
        chips = await pg.evaluate(CHIPS); out["chips"] = [c["t"] + ("*" if c["on"] else "") for c in chips]
        tom = today + dt.timedelta(days=1)
        check("heading_plan_for", "Plan for" in head and "Tomorrow" not in head, head)
        check("days_row", chips[0]["t"] == "Today" and chips[1]["t"] == name(tom) and chips[-1]["t"].endswith("Later") and 4 <= len(chips) <= 9, out["chips"])
        check("days_in_order", [c["day"] for c in chips[:-1]] == [(today + dt.timedelta(days=k)).isoformat() for k in range(len(chips) - 1)], [c["day"] for c in chips])
        check("tomorrow_by_default", [c["t"] for c in chips if c["on"]] == [name(tom)], out["chips"])
        fit = await pg.evaluate("() => { const r = document.querySelector('#planDays'), p = document.querySelector('#p-today'); return { rowScrolls: r.scrollWidth >= r.clientWidth, panelWide: p.scrollWidth - p.clientWidth, h: Math.min(...[...r.querySelectorAll('button')].map(b => b.offsetHeight)) }; }")
        check("row_fits_phone", fit["panelWide"] <= 1 and fit["h"] >= 40, fit)

        # the plain button still plans tomorrow
        await pg.click("#planGo"); await pg.wait_for_selector("#planOut .plantitle", timeout=30000)
        t0 = await pg.inner_text("#planOut .plantitle")
        check("default_plan_is_tomorrow", t0.startswith(f"{WK[tom.weekday()]} {MON[tom.month - 1]} {tom.day} "), t0)

        # picking a day makes that day's plan
        d3 = today + dt.timedelta(days=3)
        await pg.click(f"#planDays button[data-day='{d3.isoformat()}']"); await title_is(pg, f"{WK[d3.weekday()]} {MON[d3.month - 1]} {d3.day} ")
        await pg.evaluate("document.querySelectorAll('#planOut details').forEach(d => { d.open = true; })"); plan = await pg.inner_text("#planOut"); out["day3"] = plan[:260]
        chips = await pg.evaluate(CHIPS)
        check("pick_day_makes_plan", [c["t"] for c in chips if c["on"]] == [name(d3)] and plan.startswith(f"{WK[d3.weekday()]} {MON[d3.month - 1]} {d3.day} ") and "First light" in plan and "Moon:" in plan, plan[:200])
        check("day3_has_weather", any(w in plan for w in ("Forecast, sunrise to sunset", "Under 12 kn until", "Small boat: under 12 kn", "Flagged:", "Flags:", "short and steep")), plan[:200])
        check("day3_no_bait_line", "Bait at the" not in plan, plan[:400])
        check("wind_map_button", f"wind map for {WK[d3.weekday()]} morning" in plan, plan[:300])

        # the wind map opens at that morning, once
        await pg.click("#planWxBtn"); await pg.wait_for_timeout(2500)
        wx = await pg.evaluate("({ mode: document.querySelector('#modes .on').dataset.mode, label: document.querySelector('#wxLabel').textContent, back: !document.querySelector('#wxNow').hidden, sheet: document.querySelector('#sheet').dataset.state })")
        out["wind_at"] = wx
        check("wind_opens_that_morning", wx["mode"] == "wind" and wx["label"].startswith(WK[d3.weekday()] + " ") and " AM" in wx["label"] and wx["back"] and wx["sheet"] == "closed", wx)
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(600); await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(1200)
        check("then_back_to_now", (await pg.text_content("#wxLabel")).endswith("now"), await pg.text_content("#wxLabel"))
        # picked from another view, the morning waits for the next look at Wind
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        d2 = today + dt.timedelta(days=2)
        await pg.click(f"#planDays button[data-day='{d2.isoformat()}']"); await title_is(pg, f"{WK[d2.weekday()]} ")
        await pg.evaluate("document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(500)
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(1500)
        lab2 = await pg.text_content("#wxLabel")
        check("wind_waits_for_next_look", lab2.startswith(WK[d2.weekday()] + " ") and " AM" in lab2, lab2)
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(500)

        # a later date from the calendar: no weather promised, the rest still there, rules for that date
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        await pg.select_option("#planFish", "Rockfish")
        far = dt.date(today.year + 1, 1, 5)
        await pg.evaluate(f"() => {{ const i = document.querySelector('#planDate'); i.value = '{far.isoformat()}'; i.dispatchEvent(new Event('change', {{ bubbles: true }})); }}")
        await title_is(pg, f"{WK[far.weekday()]} Jan 5 ")
        await pg.evaluate("document.querySelectorAll('#planOut details').forEach(d => { d.open = true; })"); plan = await pg.inner_text("#planOut"); chips = await pg.evaluate(CHIPS); out["later"] = plan[:330]
        inp = await pg.evaluate("({ min: document.querySelector('#planDate').min, max: document.querySelector('#planDate').max })")
        check("later_chip_shows_date", chips[-1]["on"] and f"{WK[far.weekday()]} Jan 5" in chips[-1]["t"] and not any(c["on"] for c in chips[:-1]), [c["t"] for c in chips])
        check("later_says_no_forecast_yet", "aren’t forecast that far out yet" in plan and "NWS forecast reaches" in plan and "wind map for" not in plan, plan[:300])
        check("later_keeps_tides_sun_moon", "First light" in plan and "sunrise" in plan and "Tides at" in plan and "Moon:" in plan, plan[:500])
        check("later_rules_for_that_date", "Groundfish rules changed Jan 1" in plan, plan[-600:])
        check("later_water_caveat", "will have changed by then" in plan, plan[-400:])
        check("calendar_limits", inp["min"] == today.isoformat() and inp["max"] > far.isoformat(), inp)

        # Today
        await pg.click("#planDays button[data-day='%s']" % today.isoformat()); await title_is(pg, f"{WK[today.weekday()]} {MON[today.month - 1]} {today.day} ")
        await pg.evaluate("document.querySelectorAll('#planOut details').forEach(d => { d.open = true; })"); plan = await pg.inner_text("#planOut"); out["today"] = plan[:200]
        check("today_plan", "First light" in plan and ("today’s readings." in plan), plan[-300:])
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
