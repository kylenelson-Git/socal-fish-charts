"""v0.12: the navigation dashboard
A phone with a simulated GPS heads for a spot with ➤ Go to:
- the dashboard is open by default: a steering line and nine tiles (heading, to spot, speed, distance, time to go, arrive,
  closing speed, off the line, depth), with the water, the current and the GPS accuracy under them
- running straight at the spot at about 8 kn: on course, the speed and closing speed near 8 kn, almost nothing off the line
- turning hard to one side: the steering says which way and how much, and "off the line" grows on that side
- Less folds it back to the thin bar, and that's remembered through a reload (the trip itself carries on); End clears it all

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v120_nav.py http://127.0.0.1:8796/
"""
import asyncio, json, math, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:400]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False, "speed": 20}
A, T = (33.40, -117.72), (33.43, -117.69)   # off Dana Point, heading NE
def move(p, brg, m):   # a point m meters from p on a bearing
    r = math.radians(brg); return (p[0] + m * math.cos(r) / 111320, p[1] + m * math.sin(r) / (111320 * math.cos(math.radians(p[0]))))
def brg_of(a, b):
    y = math.sin(math.radians(b[1] - a[1])) * math.cos(math.radians(b[0])); x = math.cos(math.radians(a[0])) * math.sin(math.radians(b[0])) - math.sin(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.cos(math.radians(b[1] - a[1]))
    return (math.degrees(math.atan2(y, x)) + 360) % 360
TILES = "Object.fromEntries([...document.querySelectorAll('#navDash .nd')].map(d => [d.querySelector('small').textContent, d.querySelector('b').textContent + ' ' + d.querySelector('i').textContent]))"

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                  geolocation={"latitude": A[0], "longitude": A[1], "accuracy": 8}, permissions=["geolocation"], timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }}")
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
        await pg.evaluate(f"sfcT.map.setView([{T[0]}, {T[1]}], 12); sfcT.map.fire('click', {{ latlng: L.latLng({T[0]}, {T[1]}) }}); 0"); await pg.wait_for_timeout(2000)
        await pg.click("#goIt"); await pg.wait_for_timeout(2500)
        st = await pg.evaluate("({ bar: !document.querySelector('#navbar').hidden, dash: !document.querySelector('#navDash').hidden, nums: !document.querySelector('#navNums').hidden, btn: document.querySelector('#navDashBtn').textContent, cls: document.body.classList.contains('navdash') })")
        check("dash_open_by_default", st == {"bar": True, "dash": True, "nums": False, "btn": "Less ▴", "cls": True}, st)
        # run straight at the spot, about 8 kn (4.1 m/s), a fix every 2 s
        pos, course = A, brg_of(A, T)
        for _ in range(6):
            pos = move(pos, course, 8.4); await ctx.set_geolocation({"latitude": pos[0], "longitude": pos[1], "accuracy": 6}); await pg.wait_for_timeout(2050)
        tl = await pg.evaluate(TILES); steer = await pg.evaluate("document.querySelector('#navDash .nd-steer').innerText"); out["straight"] = {"tiles": tl, "steer": steer}
        check("nine_tiles", len(tl) == 9 and all(k in tl for k in ("HEADING", "TO SPOT", "SPEED", "DISTANCE", "TIME TO GO", "ARRIVE", "CLOSING", "OFF LINE", "CHART DEPTH")), list(tl))
        spd = float(re.match(r"[\d.]+", tl.get("SPEED", "0")).group()); clo = float((re.match(r"-?[\d.]+", tl.get("CLOSING", "x")) or [0])[0]) if re.match(r"-?[\d.]+", tl.get("CLOSING", "x")) else -1
        check("on_course_straight_at_it", "On course" in steer and 6.5 < spd < 9.5 and 6 < clo < 9.5, (steer, spd, clo))
        xte = float((re.match(r"[\d.]+", tl.get("OFF LINE", "9")) or ["9"])[0])
        check("on_the_line", xte <= .02, tl.get("OFF LINE"))
        hd = int(re.match(r"\d+", tl.get("HEADING", "0")).group()); want = round(course)
        check("heading_is_the_course", abs(((hd - want + 540) % 360) - 180) <= 6, (hd, want))
        more = await pg.evaluate("document.querySelector('#navDash .nd-more').textContent"); out["more"] = more
        check("water_and_gps_under_the_tiles", "Water" in more and "°F" in more and "GPS ±" in more, more)
        # turn hard right, 90°: the spot is now off to the left, and the boat drifts right of the line
        for _ in range(6):
            pos = move(pos, (course + 90) % 360, 8.4); await ctx.set_geolocation({"latitude": pos[0], "longitude": pos[1], "accuracy": 6}); await pg.wait_for_timeout(2050)
        tl2 = await pg.evaluate(TILES); steer2 = await pg.evaluate("document.querySelector('#navDash .nd-steer').innerText"); out["turned"] = {"tiles": tl2, "steer": steer2}
        m = re.search(r"(\d+)° (left|right)", steer2)
        check("steer_back_left", bool(m) and m.group(2) == "left" and int(m.group(1)) > 45, steer2)
        check("off_the_line_to_the_right", "right" in tl2.get("OFF LINE", "") and float(re.match(r"[\d.]+", tl2["OFF LINE"]).group()) >= .01, tl2.get("OFF LINE"))
        # hide it: the thin bar is back, and it stays hidden through a reload while the trip carries on
        await pg.click("#navDashBtn"); await pg.wait_for_timeout(300)
        st2 = await pg.evaluate("({ dash: !document.querySelector('#navDash').hidden, nums: !document.querySelector('#navNums').hidden, btn: document.querySelector('#navDashBtn').textContent })")
        check("hide_folds_it", st2 == {"dash": False, "nums": True, "btn": "Dash ▾"}, st2)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)
        st3 = await pg.evaluate("({ bar: !document.querySelector('#navbar').hidden, dash: !document.querySelector('#navDash').hidden, name: document.querySelector('#navName').textContent })")
        check("remembered_after_reload", st3["bar"] and not st3["dash"], st3)
        await pg.click("#navDashBtn"); await pg.wait_for_timeout(300); await pg.click("#navEnd"); await pg.wait_for_timeout(600); await pg.click("#navAskDo"); await pg.wait_for_timeout(300)
        st4 = await pg.evaluate("({ bar: !document.querySelector('#navbar').hidden, cls: document.body.className })")
        check("end_clears_it", not st4["bar"] and "navdash" not in st4["cls"] and "navigating" not in st4["cls"], st4)
        await pg.screenshot(path="/tmp/nav_end.png")
        check("no_page_errors", not errs, errs[:3])
        await b.close()

asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
