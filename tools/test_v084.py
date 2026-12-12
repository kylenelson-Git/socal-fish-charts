"""v0.8.4: anchor watch
- Today has an Anchor watch card: circle sizes (100-400 ft, 200 to start) and "Drop anchor here"
- dropping the anchor marks the boat's GPS spot, closes the panel, shows the anchor's bar on the map with the distance, and draws
  the circle; the view bars step aside while anchored
- two GPS fixes in a row outside the circle raise the alarm (red screen, beeping); one isn't enough; fixes looser than 165 ft
  don't count; "I'm on it" quiets it; back inside, it stops by itself
- the watch survives a reload; Bigger circle steps the circle up; Stop ends it and clears the map

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v084.py http://127.0.0.1:8796/
"""
import asyncio, json, math, sys
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
A = (32.6650, -117.2400)   # off Point Loma
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}
def off(m, brg=90):   # a point m meters from the anchor
    return {"latitude": A[0] + m * math.cos(math.radians(brg)) / 111320, "longitude": A[1] + m * math.sin(math.radians(brg)) / (111320 * math.cos(math.radians(A[0])))}

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox", "--autoplay-policy=no-user-gesture-required"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                                  permissions=["geolocation"], geolocation={"latitude": A[0], "longitude": A[1], "accuracy": 5})
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        await ctx.route("**/app.js*", lambda route: route.continue_())   # (the switch below is flipped in the served file)
        async def on(route):
            r = await route.fetch(); body = (await r.text()).replace("anchorWatch: false,", "anchorWatch: true,", 1)
            await route.fulfill(response=r, body=body, headers={**r.headers, "content-type": "application/javascript"})
        await ctx.route("**/app.js*", on)   # the anchor watch is on hold in the app (CFG.anchorWatch false): test it switched on
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1200)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        card = await pg.evaluate("({ sizes: [...document.querySelectorAll('#anFt button')].map(b => b.textContent + (b.classList.contains('on') ? '*' : '')), go: document.querySelector('#anGo').textContent })")
        check("card", card["sizes"] == ["100 ft", "150 ft", "200 ft*", "300 ft", "400 ft"] and "Drop anchor here" in card["go"], card)
        await pg.click("#anFt [data-ft='150']"); await pg.click("#anGo"); await pg.wait_for_timeout(1500)
        st = await pg.evaluate("({ a: JSON.parse(localStorage.getItem('sfc.anchor')), bar: !document.querySelector('#anchorBar').hidden, txt: document.querySelector('#anStatus').innerText, sheet: document.querySelector('#sheet').dataset.state, circle: document.querySelectorAll('.leaflet-lines-pane path').length, icon: !!document.querySelector('.anicon'), wx: getComputedStyle(document.querySelector('#botBar')).display })")
        out["dropped"] = st
        check("anchor_dropped", st["a"] and abs(st["a"]["lat"] - A[0]) < 1e-5 and abs(st["a"]["r"] - 45.72) < .1 and st["bar"] and st["sheet"] == "closed" and st["icon"] and st["circle"] >= 1, st)
        check("bars_step_aside", st["wx"] == "none")
        ALARM = "({ on: !document.querySelector('#anAlarm').hidden, body: document.body.classList.contains('anchorAlarm'), txt: document.querySelector('#anAlarmTxt').textContent, status: document.querySelector('#anStatus').innerText })"
        await ctx.set_geolocation(off(30)); await pg.wait_for_timeout(700)
        s1 = await pg.evaluate(ALARM)
        check("inside_no_alarm", not s1["on"] and s1["status"].startswith("98 ft from the anchor"), s1)
        await ctx.set_geolocation(off(70)); await pg.wait_for_timeout(700)
        s2 = await pg.evaluate(ALARM)
        check("one_fix_out_isnt_enough", not s2["on"] and ("230 ft" in s2["status"] or "229 ft" in s2["status"]), s2)
        await ctx.set_geolocation({**off(80), "accuracy": 120}); await pg.wait_for_timeout(700)
        s3 = await pg.evaluate(ALARM)
        check("loose_fix_doesnt_count", not s3["on"] and "GPS is weak" in s3["status"], s3)
        await ctx.set_geolocation(off(75)); await pg.wait_for_timeout(700)
        s4 = await pg.evaluate(ALARM); out["alarm"] = s4
        check("second_fix_out_alarms", s4["on"] and s4["body"] and "246 ft from the anchor" in s4["txt"], s4)
        await pg.click("#anOk"); await pg.wait_for_timeout(300)
        await ctx.set_geolocation(off(78)); await pg.wait_for_timeout(700)
        check("im_on_it_quiets", not (await pg.evaluate(ALARM))["on"])
        await ctx.set_geolocation(off(10)); await pg.wait_for_timeout(700)
        check("back_inside_ok", (await pg.evaluate(ALARM))["status"].startswith("33 ft"))
        # survives a reload
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)
        r = await pg.evaluate("({ bar: !document.querySelector('#anchorBar').hidden, txt: document.querySelector('#anStatus').innerText, icon: !!document.querySelector('.anicon') })")
        check("survives_reload", r["bar"] and r["icon"], r)
        await pg.click("#anBigger"); await pg.wait_for_timeout(300)
        check("bigger_circle", abs((await pg.evaluate("JSON.parse(localStorage.getItem('sfc.anchor')).r")) - 60.96) < .1)
        await pg.click("#anStop"); await pg.wait_for_timeout(500)
        e = await pg.evaluate("({ a: localStorage.getItem('sfc.anchor'), bar: !document.querySelector('#anchorBar').hidden, icon: !!document.querySelector('.anicon'), body: document.body.classList.contains('anchored') })")
        check("stop_clears", e["a"] is None and not e["bar"] and not e["icon"] and not e["body"], e)
        check("no_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
