"""Wind map and live bait (v0.6.9):
- Wind mode paints wind colors over water (not land) with arrows; Gusts, Seas and Rain repaint; the slider, Now and play change the time
- the legend matches the view; the live station readings show only at "now"; the time bar hides while a readout is open
- tapping the water shows that spot's forecast and a 5-day strip; tapping a strip column moves the map's time
- other modes show a one-line forecast in the readout; the Today tab shows the harbor's bait barge and the others; the plan names the bait
- nothing in this feature sends a position anywhere (wind.json and bait.json come from the app's own server)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_wind_bait.py http://127.0.0.1:8796/
"""
import asyncio, json, sys
from pathlib import Path
from plan_steps import plan_form
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = Path("/tmp/wind_test"); SHOTS.mkdir(exist_ok=True)
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
PIX = """() => { let sampled = 0, painted = 0;   // wind-layer pixels on screen (tiles kept around the edges don't count)
  for (const c of document.querySelectorAll('.leaflet-wind-pane canvas')) {
    const r = c.getBoundingClientRect(), k = c.width / r.width, g = c.getContext('2d');
    for (let y = Math.max(0, r.top); y < Math.min(innerHeight, r.bottom); y += 9) for (let x = Math.max(0, r.left); x < Math.min(innerWidth, r.right); x += 9) {
      sampled++; if (g.getImageData(Math.floor((x - r.left) * k), Math.floor((y - r.top) * k), 1, 1).data[3] > 0) painted++; } }
  return { painted, sampled }; }"""

async def run():
    out, fails, reqs = {}, [], []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text else None)
        pg.on("request", lambda r: reqs.append(r.url))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.evaluate("localStorage.setItem('sfc.bkNudge', String(Date.now()))")
        await pg.wait_for_timeout(1500)
        wind = json.loads(Path("web/data/wind.json").read_text())
        check("data_loaded", any(u.endswith("data/wind.json") for u in reqs) and any(u.endswith("data/bait.json") for u in reqs))

        # Wind mode over the Coronados: colors over water, arrows, legend, time bar
        await pg.evaluate(VIEW % (32.6, -117.5, 9)); await pg.wait_for_timeout(800)
        check("bar_hidden_before", await pg.evaluate("document.querySelector('#wxBar').hidden"))
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(2500)
        await pg.screenshot(path=str(SHOTS / "wind.png"))
        px = await pg.evaluate(PIX); out["pixels_wind"] = px
        check("wind_painted", px["sampled"] > 0 and px["painted"] / px["sampled"] > .3, px)
        st = await pg.evaluate("""() => ({ bar: !document.querySelector('#wxBar').hidden, label: document.querySelector('#wxLabel').textContent,
            legend: document.querySelector('#legend').textContent, max: +document.querySelector('#wxSlider').max, days: document.querySelector('#wxDays').textContent,
            on: document.querySelector('#modes .on').dataset.mode })""")
        out["wind_state"] = st
        check("bar_shown", st["bar"] and st["on"] == "wind" and st["label"].endswith("now"), st)
        check("slider_frames", st["max"] == len(wind["t"]) - 1, (st["max"], len(wind["t"])))
        check("legend_wind", "Wind, knots" in st["legend"] and "Arrows point where the wind blows" in st["legend"], st["legend"][:120])
        check("day_names", sum(d in st["days"] for d in ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")) >= 3, st["days"])
        # land stays clear: the back country east of San Diego has no wind color
        await pg.evaluate(VIEW % (32.85, -116.65, 11)); await pg.wait_for_timeout(1500)
        land = await pg.evaluate(PIX); out["pixels_land"] = land
        check("land_clear", land["painted"] / max(1, land["sampled"]) < .05, land)
        await pg.evaluate(VIEW % (32.6, -117.5, 9)); await pg.wait_for_timeout(1200)

        # each view repaints and relabels
        for v, word in (("gust", "Gusts, knots"), ("seas", "Seas"), ("rain", "Chance of rain")):
            await pg.click(f"#wxView [data-v={v}]"); await pg.wait_for_timeout(900)
            leg = await pg.evaluate("document.querySelector('#legend').textContent")
            check(f"view_{v}", word in leg and await pg.evaluate(f"document.querySelector('#wxView [data-v={v}]').classList.contains('on')"), leg[:80])
            await pg.screenshot(path=str(SHOTS / f"{v}.png"))
        seas_px = await pg.evaluate(PIX)
        await pg.click("#wxView [data-v=seas]"); await pg.wait_for_timeout(800); seas_px = await pg.evaluate(PIX)
        check("seas_painted", seas_px["painted"] / max(1, seas_px["sampled"]) > .3, seas_px)
        await pg.click("#wxView [data-v=wind]"); await pg.wait_for_timeout(600)
        check("view_saved", json.loads(await pg.evaluate("localStorage.getItem('sfc.state')"))["wxv"] == "wind")

        # time: slider, live readings only at "now", Now button, play
        live_now = await pg.evaluate("document.querySelectorAll('.wxicon').length")
        await pg.evaluate("(() => { const s = document.querySelector('#wxSlider'); s.value = 12; s.dispatchEvent(new Event('input')); })()"); await pg.wait_for_timeout(900)
        t12 = await pg.evaluate("({ label: document.querySelector('#wxLabel').textContent, live: document.querySelectorAll('.wxicon').length, now: document.querySelector('#wxNow').disabled })")
        out["frame12"] = t12
        check("slider_moves", " in " in t12["label"] and not t12["now"], t12)
        check("live_only_now", t12["live"] == 0, (live_now, t12["live"]))
        await pg.click("#wxNow"); await pg.wait_for_timeout(700)
        check("now_button", (await pg.evaluate("document.querySelector('#wxLabel').textContent")).endswith("now"))
        v0 = int(await pg.evaluate("document.querySelector('#wxSlider').value"))
        await pg.click("#wxPlay"); await pg.wait_for_timeout(1900)
        v1 = int(await pg.evaluate("document.querySelector('#wxSlider').value")); await pg.click("#wxPlay")
        check("play", v1 >= v0 + 2 and await pg.evaluate("document.querySelector('#wxPlay').textContent") == "▶", (v0, v1))
        await pg.click("#wxNow"); await pg.wait_for_timeout(500)

        # tap the water: spot forecast and strip; a strip column moves the map's time
        await pg.mouse.click(160, 560); await pg.wait_for_timeout(1500)
        ro = await pg.evaluate("""() => ({ has: !!document.querySelector('#rdWx'), now: (document.querySelector('#rdWxNow') || {}).textContent || '',
            cols: document.querySelectorAll('#rdWx .fc[data-wxf]').length, bar: document.querySelector('#wxBar').hidden })""")
        out["readout"] = ro
        check("readout_wind", ro["has"] and " kn" in ro["now"] and "NWS forecast for" in ro["now"], ro["now"][:100])
        check("readout_strip", ro["cols"] >= 20, ro["cols"])
        check("bar_hides_under_readout", ro["bar"])
        await pg.screenshot(path=str(SHOTS / "readout.png"))
        cols = await pg.query_selector_all("#rdWx .fc[data-wxf]"); target = cols[6]; f6 = int(await target.get_attribute("data-wxf"))
        await target.click(); await pg.wait_for_timeout(900)
        moved = await pg.evaluate(f"""() => ({{ sel: document.querySelector('#rdWx .fc.sel') ? +document.querySelector('#rdWx .fc.sel').dataset.wxf : -1, slider: +document.querySelector('#wxSlider').value,
            now: document.querySelector('#rdWxNow').textContent }})""")
        check("strip_moves_time", moved["sel"] == f6 and "(now)" not in moved["now"], (f6, moved))
        await pg.click("#readout .x"); await pg.wait_for_timeout(500)
        back = await pg.evaluate("({ hidden: document.querySelector('#wxBar').hidden, slider: +document.querySelector('#wxSlider').value })")
        check("bar_back_after_readout", not back["hidden"] and back["slider"] == f6, (f6, back))

        # other modes: one forecast line in the readout, no time bar
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(1200)
        check("bar_gone_other_mode", await pg.evaluate("document.querySelector('#wxBar').hidden"))
        await pg.mouse.click(160, 560); await pg.wait_for_timeout(1200)
        row = await pg.evaluate("[...document.querySelectorAll('#readout dt')].map(d => d.textContent + ': ' + d.nextElementSibling.textContent).find(t => t.startsWith('Wind')) || ''")
        check("readout_row_other_mode", " kn" in row or "Calm" in row, row)
        await pg.click("#readout .x"); await pg.wait_for_timeout(300)
        px_off = await pg.evaluate(PIX)
        check("layer_off_other_mode", px_off["sampled"] == 0 or px_off["painted"] == 0, px_off)

        # bait: Today tab for Point Loma (its barge first) and Oceanside (no report of its own); markers; the plan's bait line
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(500)
        await pg.select_option("#port2", label="Point Loma"); await pg.wait_for_timeout(500)
        bait = await pg.evaluate("""() => ({ hidden: document.querySelector('#baitBox').hidden, here: (document.querySelector('#baitList .bait.here') || {}).textContent || '',
            all: document.querySelector('#baitList').textContent, note: document.querySelector('#baitNote').textContent,
            links: [...document.querySelectorAll('#baitNote a')].map(a => a.getAttribute('href')) })""")
        out["bait_point_loma"] = bait
        check("bait_box", not bait["hidden"] and "San Diego Bay bait barge" in bait["here"] and "as of" in bait["here"], bait["here"])
        check("bait_others", "Mission Bay bait barge" in bait["all"] and "Dana Point bait barge" in bait["all"], bait["all"][:200])
        check("bait_links", any("baitbarge.com" in h for h in bait["links"]) and any(h.startswith("tel:") for h in bait["links"]), bait["links"])
        await pg.locator("#baitBox").scroll_into_view_if_needed(); await pg.screenshot(path=str(SHOTS / "bait.png"))
        await pg.select_option("#port2", label="Oceanside Harbor"); await pg.wait_for_timeout(400)
        oc = await pg.evaluate("document.querySelector('#baitList').textContent")
        check("bait_oceanside", "doesn’t post its bait online" in oc and "Dana Point bait barge" in oc, oc[:160])
        await pg.select_option("#port2", label="Point Loma"); await pg.wait_for_timeout(300)
        check("bait_markers", await pg.evaluate("document.querySelectorAll('.baiticon').length") == 3)
        await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15")
        await pg.click("#planGo"); await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(400)
        plan = await pg.evaluate("[...document.querySelectorAll('.planlist li')].map(l => l.textContent).join(' | ')")
        check("plan_bait", "Bait at the San Diego Bay bait barge" in plan, plan[-200:])

        # nothing about this feature leaves the phone with a position
        outside = [u for u in reqs if any(h in u for h in ("digital.weather.gov", "docs.google.com", "baitbarge.com", "instagram.com"))]
        check("no_outside_requests", not outside, outside[:3])
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, default=str))
    print(f"\n{len(out) - sum(1 for v in out.values() if isinstance(v, (dict, list)))} checks, {len(fails)} failed: {fails}" if fails else "\nALL PASSED")
    sys.exit(1 if fails else 0)

asyncio.run(run())
