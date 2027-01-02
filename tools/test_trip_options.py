"""Trip Plan regressions on the local fixture. All outside network requests are blocked."""
import asyncio
import datetime as dt
import json
import os
from pathlib import Path
import sys

from plan_steps import plan_form, plan_ready
from trip_returns import check_returns
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
NOW = dt.datetime(2027, 4, 15, 17, tzinfo=dt.timezone.utc)
SHOTS = os.getenv("TRIP_SHOTS")
errors = []


def gale_at(now):
    return {"features": [{"properties": {
        "event": "Gale Warning", "onset": (now - dt.timedelta(hours=2)).isoformat(),
        "ends": (now + dt.timedelta(hours=48)).isoformat(), "headline": "Fixture",
        "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": ["PZZ740"]}}}]}


def check(name, passed):
    print("PASS" if passed else "FAIL", name, flush=True)
    if not passed:
        errors.append(name)


async def shot(pg, selector, name):
    if SHOTS:
        await pg.locator(selector).first.evaluate("el=>el.scrollIntoView({block:'center'})")
        await pg.wait_for_timeout(400)
        await pg.screenshot(path=str(Path(SHOTS) / (name + ".png")))


async def open_trip(b, isolated=False, now=NOW, turns=None, one_ground=False):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                              has_touch=True, device_scale_factor=2 if SHOTS else 1, timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    patient.limit(pg, 10000); pg.set_default_navigation_timeout(30000)
    pg.on("pageerror", lambda e: errors.append(str(e)[:150]))
    await pg.clock.set_fixed_time(now)
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route("**/sw.js", lambda r: r.abort())
    await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(
        json=gale_at(now), headers={"Access-Control-Allow-Origin": "*"}))
    marks = []
    if one_ground:
        async def only_sand(route):
            reply = await route.fetch()
            data = await reply.json()
            if "grounds" in data:
                data["grounds"] = [g for g in data["grounds"] if g["n"] == "Off Mission Beach"]
            else:
                data["spots"] = []
            await route.fulfill(response=reply, json=data)
        await pg.route("**/data/grounds.json*", only_sand)
        await pg.route("**/data/spots.json*", only_sand)
    if isolated:
        async def only_43(route):
            response = await route.fetch()
            data = await response.json()
            data["spots"] = [s for s in data["spots"] if s["id"] == "f43"]
            assert len(data["spots"]) == 1
            await route.fulfill(response=response, json=data)
        await pg.route("**/data/spots.json*", only_43)
        marks = [dict(id="fixture", name="Fixture bank", type="pin", lat=32.64, lon=-117.91)]
    await pg.add_init_script("""
        localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.state', JSON.stringify({port:2}));
        localStorage.setItem('sfc.ver', JSON.stringify('0.28.0'));
        localStorage.setItem('sfc.marks', JSON.stringify(%s));
    """ % json.dumps(marks))
    if turns:
        midnight = int(NOW.timestamp() * 1000) - 10 * 3600000  # April 15, Pacific daylight time
        tides = [[midnight + hour * 3600000, height, high] for hour, height, high in turns]
        await pg.add_init_script("localStorage.setItem('sfc.tg.TWC0413.20270414', JSON.stringify(%s))" % json.dumps(tides))
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await pg.wait_for_selector("#warnChip", state="visible", timeout=20000)   # the warning pushes the tiles down as it arrives: a tap at that very moment misses
    # Home honors the old tap positions for 300 ms when a warning moves the tiles.
    await pg.wait_for_timeout(400)
    await pg.tap("#tiles [data-go=plan]")
    await pg.tap("#hpage [data-pt=trip]")
    await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    return pg


async def run(pg, action):
    n = await pg.evaluate("sfcT.plan.stamp()")
    await action
    await pg.wait_for_function("n=>sfcT.plan.stamp()>n", arg=n, timeout=18000)
    await pg.wait_for_timeout(170)
    return await pg.evaluate("sfcT.plan.last()")


async def arrival_tides(b):
    # Mission Bay at 10 am. 1.312 nm at 6 kn takes 13m 7s. The first whole minute is 10:14.
    # The middle 60% of an 8-to-noon swing ends at 11:12, leaving less than an hour.
    low = (8, 0, False)
    for turns, back, expected in [
            # Noon return. The same 13m 7s leg home leaves until 11:46. Keep the warning
            # about the farther alternative, but don't subtract its 111 minutes here.
            ([(9, 0, False), (12.5, 6, True)], "12:00", "10:14 AM–11:46 AM"),
            ([low, (12, 6, True)], "", None),
            ([low, (13, 6, True)], "", "10:14 AM–12:00 PM"),
            ([low, (12, 6, True), (17, 4, False)], "", "1:00 PM–4:00 PM"),
            ([(6, 0, False), (11, 6, True)], "", None)]:
        pg = await open_trip(b, turns=turns)
        await plan_form(pg)
        await pg.select_option("#planFish", "Halibut")
        await pg.select_option("#planRange", "50")
        await pg.fill("#planSpeed", "6")
        await pg.locator("#planSpeed").blur()
        if back:
            await pg.fill("#backTime", back)
        await pg.evaluate("""Object.defineProperty(navigator, 'share', {
            value: async ({text}) => { window.tripText = text }
        })""")
        plan = await run(pg, pg.locator("#planDays [data-day]").first.click())
        first = plan["spots"][0]
        assert plan["departure"] == "Mission Bay" and 1.311 < first["nm"] < 1.313
        assert (await pg.locator(".tripTimes b").all_text_contents())[0] == "10:00 AM"
        await pg.locator("#planShare").evaluate("el => el.click()")
        await pg.wait_for_function("() => !!window.tripText")
        details = await pg.locator("#planOut [data-row=tides]").text_content()
        if back:
            assert max(s["nm"] for s in plan["spots"]) > 11
            assert "The run out and back to the farthest place" in await pg.locator("#planOut").text_content()
        assert "high 6.0 ft" in details, details  # keep the tide table, even if no run fits
        for view in (await pg.locator("#planOut .plantide").text_content(), details,
                     await pg.evaluate("window.tripText")):
            if expected:
                assert "Moving water " + expected in view, view[:150]
            else:
                assert "Moving water" not in view, view[:150]
        await pg.context.close()
    print("PASS arrival, short window, later swing and share")


async def offshore_dawn(b):
    # June 21. First light at Coronado Escarpment is 05:15:08 PDT, 63 s after Mission Bay.
    # 12.072 nm at 20 kn takes 36m 13s. 04:38 arrives early. 04:39 reaches it at 05:15:13.
    pg = await open_trip(b, now=dt.datetime(2027, 6, 20, 15, tzinfo=dt.timezone.utc))
    await plan_form(pg)
    await pg.select_option("#planFish", "Yellowtail")
    await pg.select_option("#planRange", "50")
    await pg.fill("#planSpeed", "20")
    await pg.locator("#planSpeed").blur()
    await run(pg, pg.locator("#planDays [data-day]").nth(1).click())
    await plan_form(pg)
    if not await pg.is_checked("#planOffshore"):
        await run(pg, pg.tap("#planOffshore"))
    await plan_form(pg)
    plan = await run(pg, pg.select_option("#planFish", "Bluefin tuna"))
    first = plan["spots"][0]
    assert first["n"] == "Coronado Escarpment" and 12.071 < first["nm"] < 12.073
    cells = await pg.locator(".tripTimes b").all_text_contents()
    detail = await pg.locator("#planOut [data-row=tides]").text_content()
    assert cells == ["4:39 AM", "5:15 AM", "8:01 PM", "9:18 PM"], cells
    assert "5:15 AM" in detail and "5:14 AM" in detail and "start reaches" not in detail, detail
    await pg.context.close()
    print("PASS first light at the first stop, harbor times and warning")


async def whole_minutes(b):
    # Mission Bay, April 15. Sunset 19:19:35 plus the longest leg (1:49:38)
    # puts the return at 21:09:13. The first usable whole minute is 21:10.
    pg = await open_trip(b, now=NOW - dt.timedelta(hours=1),
                         turns=[(9, 0, False), (14 + 1/60, 6, True)])
    await pg.evaluate("""Object.defineProperty(navigator, 'share', {
        value: async ({text}) => { window.tripText = text }
    })""")

    async def edit(field, value):
        await pg.fill(field, value)
        await pg.locator(field).blur()

    async def shared():
        await pg.evaluate("window.tripText = null")
        await pg.locator("#planShare").evaluate("el => el.click()")
        await pg.wait_for_function("() => !!window.tripText")
        return await pg.evaluate("window.tripText")

    await plan_form(pg)
    await pg.select_option("#planFish", "Halibut")
    await pg.select_option("#planRange", "50")
    await edit("#planSpeed", "6.1")
    plan = await run(pg, pg.locator("#planDays [data-day]").first.click())
    assert 11.146 < max(s["nm"] for s in plan["spots"]) < 11.147
    body = await shared()
    check("sunset seconds carry into return and alert window",
          (await pg.locator(".tripTimes b").all_text_contents())[-1] == "9:10 PM" and
          "9:10 PM PT" in body and "10:10 PM PT" in body)

    # The middle 60% starts at 10:00:12. The first leg takes 13m07s.
    # At 11:14 only 59 whole minutes fit. At 11:15 exactly 60 fit.
    await plan_form(pg)
    await run(pg, edit("#planSpeed", "6"))
    for clock, expected in [("11:14", None), ("11:15", "10:01 AM–11:01 AM")]:
        await plan_form(pg)
        plan = await run(pg, edit("#backTime", clock))
        assert 1.311 < plan["spots"][0]["nm"] < 1.313
        details = await pg.locator("#planOut [data-row=tides]").text_content()
        assert "low 0.0 ft 9:00 AM" in details
        views = [await pg.locator("#planOut .plantide").text_content(), details, await shared()]
        check("whole minutes of moving water, return " + clock,
              all(("Moving water " + expected in v) if expected else ("Moving water" not in v) for v in views))
    await pg.context.close()


async def return_tide(b):
    # Sunset at 19:19:35, plus 13m07s home, gives 19:33. Whether typed or
    # estimated, that leaves 19:19 as the last whole minute at the stop.
    # The 8:30 PM high is still in the harbor's daylight table (dusk plus
    # one hour), even though the run home shortens the fishing window.
    pg = await open_trip(b, turns=[(15, 0, False), (20.5, 6, True), (23, 1, False)], one_ground=True)
    await pg.evaluate("""Object.defineProperty(navigator, 'share', {
        value: async ({text}) => { window.tripText = text }
    })""")
    await plan_form(pg)
    await pg.select_option("#planFish", "Halibut")
    await pg.select_option("#planRange", "5")
    await pg.fill("#planSpeed", "6")
    await pg.locator("#planSpeed").blur()
    plan = await run(pg, pg.locator("#planDays [data-day]").first.click())
    assert len(plan["spots"]) == 1 and 1.311 < plan["spots"][0]["nm"] < 1.313, [s["n"] for s in plan["spots"]]
    for manual in (False, True):
        if manual:
            await plan_form(pg)
            await run(pg, pg.fill("#backTime", "19:33"))
        assert (await pg.locator(".tripTimes b").all_text_contents())[-1] == "7:33 PM"
        await pg.evaluate("window.tripText = null")
        await pg.locator("#planShare").evaluate("el => el.click()")
        await pg.wait_for_function("() => !!window.tripText")
        views = [await pg.locator("#planOut .plantide").text_content(),
                 await pg.locator("#planOut [data-row=tides]").text_content(), await pg.evaluate("window.tripText")]
        kind = "typed" if manual else "estimated"
        check(kind + " return allows the run home in all three views",
              all("Moving water 4:06 PM–7:19 PM" in v for v in views))
        check(kind + " return keeps the full daylight tide table",
              "low 0.0 ft 3:00 PM" in views[1] and "high 6.0 ft 8:30 PM" in views[1]
              and "low 1.0 ft 11:00 PM" not in views[1])
    await pg.context.close()


async def late_trip(b):
    # 6:54 pm Pacific. Four alternatives, the farthest 11.1467 nm away at 6 kn.
    pg = await open_trip(b, now=NOW + dt.timedelta(hours=8, minutes=54))
    await check_returns(pg)
    await plan_form(pg)
    await pg.select_option("#planFish", "Halibut")
    await pg.select_option("#planRange", "50")
    await pg.fill("#planSpeed", "6")
    await pg.locator("#planSpeed").blur()
    await pg.evaluate("""Object.defineProperty(navigator, 'share', {
        value: async ({text}) => { window.tripText = text }
    })""")
    plan = await run(pg, pg.locator("#planDays [data-day]").first.click())
    await pg.wait_for_timeout(500)
    radius = max(s["nm"] for s in plan["spots"])
    assert 11.14 < radius < 11.15, radius
    await pg.locator("#planShare").evaluate("el => el.click()")
    await pg.wait_for_function("() => !!window.tripText")
    shared = await pg.evaluate("window.tripText")
    # A late protected-area response can replace the plan between sharing and reading.
    # Wait for the row and read all its cells in one browser turn, without waiting for specific values.
    async def trip_times():
        return await pg.locator("#planOut .tripTimes").evaluate(
            "row => Array.from(row.querySelectorAll('b'), cell => cell.textContent)")

    times = await trip_times()
    print("Late trip", times)
    await pg.locator("#planOut .planning-details > summary").first.tap()
    await shot(pg, ".tripTimes", "late-return")
    # 222.934 minutes round trip, even with zero fishing time. Round up, including the seconds.
    assert times[0] == "6:54 PM" and times[-1] == "10:37 PM", times
    assert "10:37 PM PT" in shared and "11:37 PM PT" in shared
    assert "from the farthest stop at sunset" not in shared
    warning = "No fishing time included"
    assert warning in shared and warning in await pg.inner_text("#planOut")
    await plan_form(pg)
    await pg.fill("#backTime", "20:00")
    stamp = await pg.evaluate("sfcT.plan.stamp()")
    await pg.tap("#planGo")
    await plan_ready(pg, stamp)
    assert (await trip_times())[-1] == "8:00 PM"
    text = await pg.inner_text("#planOut")
    assert "The run out and back" in text and warning not in text
    await pg.context.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        await offshore_dawn(b)
        await arrival_tides(b)
        await whole_minutes(b)
        await return_tide(b)
        await late_trip(b)
        pg = await open_trip(b)
        await plan_form(pg); await pg.select_option("#planFish", "Halibut")
        plan = await run(pg, pg.tap('#planTrip [data-trip=full]'))
        check("full-day has distinct halibut drifts", plan["pick"] == "Halibut" and
              len({s["n"] for s in plan["spots"]}) == len(plan["spots"]) >= 2)
        check("chart exceptions distinguish offshore from island banks", await pg.evaluate("""
          () => ['m14','f43','mackerel','cortes'].every(id=>sfcT.plan.chartWater(id)==='offshore')
            && ['farns','coronados'].every(id=>sfcT.plan.chartWater(id)==='inshore')
            && sfcT.plan.waterAt(33.2795,-117.5747)==='inshore'"""))
        reasons = await pg.locator("#planOut .drift-why").all_text_contents()
        check("each drift has a reason", len(reasons) == len(plan["spots"]) and all(reasons))
        await plan_form(pg); await shot(pg, "#planPort", "departure")
        await pg.locator("#planOut .planning-details > summary").tap()
        await shot(pg, "#planOut .planspots", "drifts")
        await plan_form(pg, ask=True); await pg.fill("#planRequest", "closer but stay offshore and back by 2 pm")
        check("ambiguous feedback changes nothing", await pg.is_disabled("#applyRequest") and
              await pg.evaluate("sfcT.plan.last()") == plan)
        await plan_form(pg, ask=True); await pg.fill("#planRequest", "back by 2 am")
        check("feedback never turns early return into an overnight plan", await pg.is_disabled("#applyRequest")
              and not await pg.input_value("#backTime"))
        for message in ["more drifts", "closer", "within 10 nm", "back by 2 pm"]:
            prev = int(await pg.input_value("#planRange"))
            await plan_form(pg, ask=True); await pg.fill("#planRequest", message)
            if message == "back by 2 pm":
                await shot(pg, "#planRevise", "feedback")
            updated = await run(pg, pg.tap("#applyRequest"))
            nm = int(await pg.input_value("#planRange"))
            ok = {"closer": nm < prev, "within 10 nm": nm == 10,
                  "back by 2 pm": await pg.input_value("#backTime") == "14:00",
                  "more drifts": len(plan["spots"]) <= len(updated["spots"]) <= 5}
            check(message, ok[message] and all(s["nm"] <= nm for s in updated["spots"]))
        check("raw feedback stays out of saved state", "back by 2 pm" not in
              await pg.evaluate("JSON.stringify(localStorage)"))
        home = await pg.input_value("#port")
        await plan_form(pg)
        plan = await run(pg, pg.select_option("#planPort", label="Dana Point Harbor"))
        check("trip port changes independently", plan["departure"] == "Dana Point Harbor" and
              await pg.input_value("#port") == home and "Dana Point Harbor" in await pg.inner_text("#planOut .plantitle"))
        await run(pg, pg.select_option("#planPort", label="Mission Bay"))
        plan = await run(pg, pg.select_option("#planRange", "5"))
        for i in range(3):
            if i:
                plan = await run(pg, pg.tap("#planBay"))
            check("harbor gale stays relevant " + str(i), plan["bay"] == (i == 1) and plan["adv"]
                  and plan["adv"]["covers"] and "Gale Warning" in await pg.inner_text("#planOut")
                  and (i != 1 or await pg.is_disabled("#planOffshore")))
        await pg.tap("#planOffshore")
        check("conflict keeps warning and clears old stops", await pg.is_visible("#fishBubble")
              and await pg.is_disabled("#planGo") and not await pg.evaluate("sfcT.plan.last()")
              and "Gale Warning" in await pg.inner_text("#planOut") and "Gale Warning" in await pg.inner_text("#bubbleCaution")
              and not await pg.locator(".planspots").count())
        await shot(pg, "#fishBubble", "choice")
        plan = await run(pg, pg.tap("#fishInshore"))
        check("Fish inshore keeps halibut", not plan["offshore"] and plan["pick"] == "Halibut")
        await run(pg, pg.select_option("#planRange", "50"))
        await pg.tap("#planOffshore")
        await pg.tap("#pickOffshore")
        check("target requires explicit choice", await pg.is_visible("#offFish") and
              await pg.input_value("#planFish") == "Halibut")
        plan = await run(pg, pg.select_option("#offFish", "Bluefin tuna"))
        if await pg.locator("#planOut .planning-details:not([open]) > summary").count():
            await pg.locator("#planOut .planning-details > summary").tap()
        check("offshore returns search areas", plan["offshore"] and plan["spots"] and
              "no confirmed paddy sightings" in await pg.text_content("#planOut") and await pg.is_disabled("#planBay"))
        await shot(pg, "#planOut .planspots", "offshore")
        await pg.set_viewport_size({"width": 320, "height": 568})
        check("no document overflow", await pg.evaluate("document.documentElement.scrollWidth<=innerWidth"))
        await pg.context.close()
        pg = await open_trip(b, True)
        inside = [[33.73,-119.13],[33.5,-119.2],[33.27,-119.82],[33.07,-119.61],
                  [32.87,-119.39],[32.62,-119.55],[32.64,-117.91],[32.4,-119.57],
                  [32.7,-117-50/60],[32.7,-117.90],[32+36.44/60,-117-50.135/60]]
        check("all eight exclusion areas, vertex and edges", await pg.evaluate(
            "points=>points.every(p=>sfcT.plan.geaAt(...p)) && !sfcT.plan.geaAt(32.701,-117.9)", inside))
        await pg.select_option("#planRange", "50")
        await plan_form(pg); await pg.select_option("#planFish", "Rockfish")
        for fish in ["Rockfish", "Lingcod", "Sculpin", "Bocaccio", "Vermilion rockfish"]:
            await plan_form(pg)
            plan = await run(pg, pg.tap("#planGo") if fish == "Rockfish" else pg.select_option("#planFish", fish))
            check("no excluded " + fish + " spot, saved mark or backup", plan["pick"] == fish and
                  await pg.evaluate("""()=>{const p=sfcT.plan.last();return [...p.all,...p.spots,...p.backups]
                     .every(s=>s.lat==null||!sfcT.plan.geaAt(s.lat,s.lon))}"""))
        plan = await run(pg, pg.select_option("#planFish", "Yellowtail"))
        plan = await run(pg, pg.tap("#planOffshore"))
        check("non-groundfish can show The 43 with a possession warning",
              any("The 43" in s["n"] for s in plan["spots"]) and
              "groundfish aboard" in await pg.inner_text("#planOut"))
        await b.close()
    if errors:
        raise SystemExit("Failed: " + ", ".join(errors))
    print("ALL PASS")


asyncio.run(main())
