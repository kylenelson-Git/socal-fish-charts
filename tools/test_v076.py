"""v0.7.6: trip length in the plan, and plan fixes
- Today › Plan for: Half day / Full day / Long day buttons set "Run up to" from the boat speed (0.5, 1.5 and 3 hours each way)
  and make the plan; a line says the distance and the run time; picking a distance by hand clears the buttons
- a boat speed box (shared with the route tool) changes the distance a trip length reaches
- every spot shows its run time, and the plan says when to leave to be on the first spot at first light
- a long run always offers at least one spot in the outer half of the range
- depths written in fathoms count as fathoms, and rockfish spots obey the 50 fm rule while it's in force

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v076.py http://127.0.0.1:8796/
"""
import asyncio, json, re, sys, datetime as dt
from zoneinfo import ZoneInfo
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0, "speed": 20}

async def settle(pg, want, tries=150):   # wait until the plan's text holds `want` (polling: the page's CSP forbids string evals)
    for _ in range(tries):
        t = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
        if want in t: return t
        await pg.wait_for_timeout(200)
    return await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(2500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(2500)
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'"); await pg.wait_for_timeout(500)
        ST = "({ on: [...document.querySelectorAll('#planTrip .on')].map(b => b.dataset.trip), range: document.querySelector('#planRange').value, note: document.querySelector('#planTripNote').innerText, speed: document.querySelector('#planSpeed').value })"

        s0 = await pg.evaluate(ST); out["start"] = s0
        trips = await pg.evaluate("[...document.querySelectorAll('#planTrip button')].map(b => [b.dataset.trip, b.innerText.replace(/\\n/g, ' / '), b.offsetHeight])")
        check("three_trip_buttons", [t[0] for t in trips] == ["half", "full", "long"] and all(t[2] >= 44 for t in trips), trips)
        check("starts_unpicked", s0["on"] == [] and s0["range"] == "15" and "15 nm" in s0["note"] and "45 min" in s0["note"] and s0["speed"] == "20", s0)

        await pg.click("#planTrip [data-trip=half]"); plan = await settle(pg, "First light")
        s1 = await pg.evaluate(ST)
        check("half_day", s1["on"] == ["half"] and s1["range"] == "10" and s1["note"].startswith("Half day") and "30 min" in s1["note"], s1)
        nms = [float(x) for x in re.findall(r"([\d.]+) nm · [\dh min ]+ run", plan)]
        check("half_day_spots_in_range", "First light" in plan and all(n <= 10 for n in nms), nms)
        check("spots_show_run_time", bool(nms) and "min run" in plan or not nms, plan[:400])
        check("spots_show_their_own_forecast", (not nms) or plan.count("Forecast there:") == len(nms), plan[plan.find("WHERE"):][:500])
        check("leave_by_line", (not nms) or ("start reaches" in plan and "at first light" in plan), plan[:500])

        await pg.click("#planTrip [data-trip=long]"); await pg.wait_for_timeout(600); plan = await settle(pg, "First light")
        s2 = await pg.evaluate(ST)
        nms = [float(x) for x in re.findall(r"([\d.]+) nm · [\dh min ]+ run", plan)]; out["long_spots"] = nms
        check("long_day", s2["on"] == ["long"] and s2["range"] == "60" and "3 h" in s2["note"], s2)
        check("long_day_offers_a_far_spot", len(nms) < 3 or max(nms) > 30, nms)

        # boat speed: the trip keeps its hours, the distance follows
        await pg.fill("#planSpeed", "10"); await pg.evaluate("document.querySelector('#planSpeed').dispatchEvent(new Event('change', { bubbles: true }))"); await pg.wait_for_timeout(1500)
        s3 = await pg.evaluate(ST)
        check("speed_changes_reach", s3["on"] == ["long"] and s3["range"] == "30" and "10 kn" in s3["note"] and json.loads(await pg.evaluate("localStorage.getItem('sfc.state')"))["speed"] == 10, s3)
        await pg.fill("#planSpeed", "500"); await pg.evaluate("document.querySelector('#planSpeed').dispatchEvent(new Event('change', { bubbles: true }))"); await pg.wait_for_timeout(500)
        check("silly_speed_refused", (await pg.evaluate(ST))["speed"] == "10")
        await pg.fill("#planSpeed", "20"); await pg.evaluate("document.querySelector('#planSpeed').dispatchEvent(new Event('change', { bubbles: true }))"); await pg.wait_for_timeout(1500)

        # a distance picked by hand clears the buttons and redoes the plan
        await pg.select_option("#planRange", "25"); await pg.wait_for_timeout(1500)
        s4 = await pg.evaluate(ST)
        check("hand_distance_clears_trip", s4["on"] == [] and s4["range"] == "25" and s4["note"].startswith("Spots up to 25 nm"), s4)

        # rockfish: fathoms read as fathoms, and the 50 fm rule is a hard line while it's in force
        await pg.click("#planTrip [data-trip=full]"); await pg.wait_for_timeout(500)
        await pg.select_option("#planFish", "Rockfish"); await pg.wait_for_timeout(500); plan = await settle(pg, ": Rockfish"); out["rockfish"] = plan[:120]
        today = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
        if today <= dt.date(2026, 12, 30):
            check("rockfish_obeys_50fm", "The Ace" not in plan and ("deeper than the 50 fm rule" in plan or "No rockfish spots" in plan), plan[plan.find("WHERE"):][:400])
        check("no_600fm_rockfish", "The 267" not in plan and "The 209" not in plan, plan[plan.find("WHERE"):][:400])
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
