"""Same-day water color says when it was seen (Kyle, Dec 29, 2026, on a picture: "Color 12 PM / Today", "Yes, turn it on when it's ready").
The build adds chl.pass = {t, pct} while one PACE pass is most of the newest day (big_chl.py). Without it, or on another day, the label is the older one.
    python3 tools/run_gate.py --only test_color_pass.py"""
import asyncio, base64, datetime, json, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 23, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 3:15 PM Pacific
DAYS = ["Dec 5", "Dec 6", "Dec 7", "Dec 8", "Dec 9", "Dec 10", "Dec 11"]
fails = []
def check(name, ok, info=None):
    print(f"{'PASS' if ok else 'FAIL'} {name}" + ("" if ok else f": {json.dumps(info, default=str, ensure_ascii=False)[:600]}"), flush=True)
    if not ok: fails.append(name)
def share(age, n, pct):   # the days' map with today's color on about pct% of the colored water
    kind, raw = age.split(":", 1); v = bytearray(base64.b64decode(raw)); seen = 0
    for i, a in enumerate(v):
        if a == 255: continue
        seen += 1; v[i] = n - 1 if seen * 37 % 100 < pct else n - 2
    return kind + ":" + base64.b64encode(bytes(v)).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def look(one, days=DAYS, hours=0, vp=(390, 844), ov="chl", cur="off", by=None, thin=False):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
            await ctx.add_init_script("localStorage.setItem('sfc.test','1');localStorage.setItem('sfc.portSet','1');localStorage.setItem('sfc.ver','\"9.9.9\"');"
                                      + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'under': 'gray', 'speed': 20, 'screen': 'day', 'ov': ov, 'cur': cur}))});")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX + datetime.timedelta(hours=hours))
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def give(r):
                a = await (await r.fetch()).json(); a["chl"]["days"] = days; a["chl"].pop("pass", None); a["chl"].pop("est", None)
                if by: a["chl"]["pmBy"] = by
                a["chl"]["age"] = share(a["chl"]["age"], len(days), 15 if thin else 90)
                if one is not None: a["chl"]["pass"] = one
                await r.fulfill(status=200, content_type="application/json", body=json.dumps(a))
            await pg.route("**/data/app.json*", give)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(900)
            s = await pg.evaluate("""(() => { const b = document.querySelector('#btnFc'), r = b.getBoundingClientRect(), k = [...document.querySelectorAll('#waterBtns button, #tools button')].filter(e => e !== b && e.checkVisibility()).map(e => e.getBoundingClientRect());
              return { t: b.innerText.replace(/\\s+/g, ' ').trim(), say: b.getAttribute('aria-label'), cut: b.scrollWidth > b.clientWidth + 1 || r.right > innerWidth, hit: k.some(q => q.left < r.right - 1 && r.left < q.right - 1 && q.top < r.bottom - 1 && r.top < q.bottom - 1), note: document.querySelector('#tbNote').textContent, credit: document.querySelector('.leaflet-control-attribution').textContent }; })()""")
            await ctx.close(); check(f"no_script_errors_{len(seen)}", not errs, errs); seen.append(s); return s
        seen = []; T = "2026-12-11T19:55Z"
        s = await look({"t": T, "pct": 67}); check("most_of_the_map_from_todays_pass", s["t"] == "Color 12 PM ▴ Today" and "water color of today, 11:55 AM" in s["say"], s)
        check("the_note_names_the_pass", "Today 11:55 AM" in s["note"] and "67%" in s["note"], s["note"])
        s = await look({"t": T, "pct": 31}); check("a_partial_pass_says_part", s["t"] == "Color 12 PM ▴ Part today" and "part" in s["say"], s)
        s = await look({"t": T, "pct": 67}, vp=(320, 568)); check("fits_a_320_phone", s["t"] == "Color 12 PM ▴ Today" and not s["cut"] and not s["hit"], s)
        s = await look({"t": T, "pct": 31}, vp=(320, 568)); check("part_fits_a_320_phone", not s["cut"] and not s["hit"], s)
        s = await look({"t": T, "pct": 67}, hours=10); check("after_midnight_it_is_yesterdays_color", s["t"] == "Color Dec 11 ▴ Latest", s)
        s = await look(None); check("today_without_one_pass_is_not_called_now", s["t"] == "Color today ▴ Latest", s)
        s = await look(None, thin=True); check("a_little_of_today_says_so", s["t"] == "Color today ▴ Part of map" and "part of the map" in s["say"] and "15%" in s["note"], s)
        s = await look(None, thin=True, vp=(320, 568)); check("that_fits_a_320_phone", s["t"] == "Color today ▴ Part of map" and not s["cut"] and not s["hit"], s)
        s = await look({"t": "2026-12-10T19:55Z", "pct": 67}); check("yesterdays_pass_never_times_todays_color", s["t"] == "Color today ▴ Latest", s)
        s = await look(None, days=DAYS[:-1]); check("yesterdays_color_as_before", s["t"] == "Color Dec 10 ▴ Latest", s)
        for n, bad in enumerate(({"t": "soon", "pct": 67}, {"t": T}, {"t": T, "pct": "x"}, "x", {"t": "2026-12-12T04:00Z", "pct": 67})):
            s = await look(bad); check(f"a_broken_pass_is_left_out_{n}", s["t"] == "Color today ▴ Latest", s)
        s = await look({"t": T, "pct": 67}, ov="temp"); check("temperatures_keep_their_label", "Color" not in s["t"], s)
        s = await look({"t": T, "pct": 67}, cur="now"); check("no_radar_still_comes_first", s["t"] == "No radar ▴ Currents", s)   # (this copy has no currents: that warning is never pushed aside by the color's time)
        check("the_credit_names_pace_only_when_its_used", "PACE" not in s["credit"], s["credit"])
        s = await look({"t": T, "pct": 67}, by="NOAA-20/21 + PACE"); check("the_credit_names_pace", "NASA PACE" in s["credit"] and "Sentinel-3" in s["credit"], s["credit"])
        await b.close()
    print("ALL PASS" if not fails else f"FAILED: {fails}"); sys.exit(bool(fails))
asyncio.run(main())
