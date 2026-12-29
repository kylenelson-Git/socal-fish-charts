"""The drift planner on an iPad (spec: "iPad layout" and "Drift planner for halibut and rockfish"): its card, its button and Go To stand together at every iPad size, clear of each other.
Every boat and position here is invented.
    python3 tools/run_gate.py --only test_ipad_drift.py"""
import asyncio, datetime, json, math, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/"); ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get("IPAD_SHOTS", ""); FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
SIZES = {"11": (820, 1180), "11_side": (1180, 820), "13": (1024, 1366), "old_side": (1024, 768), "mini_side_safari": (1133, 640), "laptop": (1366, 768)}
HAL = (33.6914, -118.2738); E1 = {"u": .25, "v": 0, "from": "radar, test"}; CALM = {"kt": 0, "dir": 270, "made": ""}
GPS = """(() => { let n = 0, last = null; const w = new Map(), g = { watchPosition(a) { w.set(++n, a); return n; }, clearWatch(k) { w.delete(k); }, getCurrentPosition(a, b) { last ? a(last) : b && b({ code: 3 }); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g }); window.__fix = (lat, lon, speed = 5, heading = 170, accuracy = 6) => { last = { coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() }; for (const a of [...w.values()]) a(last); }; })();"""
BOXES = """(() => { const vis = e => !!e && e.checkVisibility() && e.getBoundingClientRect().height > 0, R = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); }, o = {};
  for (const [k, q] of Object.entries({ home: '#brandHome', stamp: '#stamp', views: '#views', low: '#low', row: '#waterBtns', card: '#readout', route: '#routebar', nav: '#navbar', full: '#navFull', catch: '#ndCatch', spot: '#ndSpot', back: '#navBack', sheet: '#sheet', rec: '#recPill', at: '#mapAt', drift: '#driftBack' })) { const e = document.querySelector(q); if (vis(e)) o[k] = R(e); }
  [...document.querySelectorAll('#tools button')].filter(vis).forEach((e, i) => { o['tool' + i] = R(e); });
  const r = document.querySelector('#readout'), btn = vis(r) ? [...r.querySelectorAll('button')].filter(vis) : [], hit = e => { const b = e.getBoundingClientRect(), h = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2); return !!h && e.contains(h); };
  return { o, W: innerWidth, H: innerHeight, dp: r.classList.contains('dp'), rest: vis(r) ? r.scrollHeight - r.clientHeight : 0, bad: btn.filter(e => !hit(e) || e.scrollWidth > e.clientWidth + 1 || e.getBoundingClientRect().height < 44).map(e => [e.innerText || e.className, R(e), hit(e)]), n: btn.length, end: vis(document.querySelector('#navEnd')) ? hit(document.querySelector('#navEnd')) : null, tab: vis(document.querySelector('#driftBack')) ? hit(document.querySelector('#driftBack')) : null }; })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1
def clash(s): o = {k: v for k, v in s["o"].items() if k != "sheet" or v[1] < s["H"] - 80}; n = list(o); return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(o[a], o[b]) and (a, b) != ("nav", "full")] + [k for k, b in o.items() if b[0] < 0 or b[1] < 0 or b[2] > s["W"] or b[3] > s["H"]]

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        async def page(vp, **state):
            ctx = await br.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
            keep = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps({"port": 2, "mode": "temps", "speed": 20, "navDash": True, "screen": "day", **state})}
            await ctx.add_init_script(GPS + f"for (const [k, v] of Object.entries({json.dumps(keep)})) localStorage.setItem(k, v);")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await pg.goto(BASE + "#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
            await pg.evaluate("a => sfcT.drift.set({ cur: a[0], wind: a[1] })", [E1, CALM]); return ctx, pg
        async def see(pg, name="", ms=500):
            await pg.wait_for_timeout(ms); await pg.evaluate("for (const q of ['#toast', '#tipStrip']) document.querySelector(q).hidden = true"); s = await pg.evaluate(BOXES)
            if OUT and name: await pg.screenshot(path=f"{OUT}/{name}.png")
            return s
        async def press(pg, q): await pg.evaluate("q => document.querySelector(q).click()", q); await pg.wait_for_timeout(300)
        async def tap(pg, at): await pg.evaluate("([a, o]) => { sfcT.map.setView([a, o], 15, { animate: false }); sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }", list(at)); await pg.wait_for_timeout(400)
        async def boat(pg, at, kn, to, minutes, step=5):
            v, r = kn * .514444, math.radians(to); la, lo = at
            for _ in range(round(minutes * 60 / step)):
                la += v * step * math.cos(r) / 111195; lo += v * step * math.sin(r) / (111195 * math.cos(math.radians(la))); await pg.clock.run_for(step * 1000); await pg.evaluate("a => __fix(...a)", [la, lo, v, to])
            await pg.clock.run_for(3100); return la, lo
        async def letters(pg): await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's wider letters
        async def list_open(pg): await pg.evaluate("document.querySelector('#btnLayers').click(); document.querySelector('#btnAll').click()"); await pg.wait_for_timeout(500)

        async def size(k, vp):
            side = vp[0] >= 900; edge = lambda b: not side or 0 <= b[0] <= 12; ctx, pg = await page(vp, cur="day"); await tap(pg, HAL)
            s = await see(pg, f"spot_{k}"); check(f"1_{k}_a_spot_with_its_drift_button", s["n"] >= 5 and not s["bad"] and not clash(s) and edge(s["o"]["card"]), [s["bad"], clash(s), s["o"].get("card")])
            await press(pg, "#driftIt"); await pg.clock.run_for(3000); s = await see(pg, f"plan_{k}"); check(f"1_{k}_the_plan", s["dp"] and (s["rest"] <= 1 or vp[1] < 700) and not s["bad"] and not clash(s) and edge(s["o"]["card"]), [s["rest"], s["bad"], clash(s), s["o"].get("card")])
            await letters(pg); s = await see(pg); check(f"1_{k}_the_plan_in_wide_letters", not s["bad"] and not clash(s), [s["bad"], clash(s)])
            await press(pg, "[data-dp=go-start]"); await pg.evaluate("a => __fix(...a)", [HAL[0] - .02, HAL[1] - .02]); s = await see(pg, f"goto_{k}"); check(f"2_{k}_go_to_with_the_drifts_button", bool(s["o"].get("nav")) and s["tab"] is True and edge(s["o"]["drift"]) and "at" in s["o"] and not clash(s), [s["tab"], s["o"].get("drift"), s["o"].get("at"), clash(s)])
            await press(pg, "#btnTrack"); s = await see(pg, f"gotorec_{k}"); check(f"2_{k}_and_a_recording", bool(s["o"].get("rec")) and not clash(s), clash(s))
            await press(pg, "#driftBack"); s = await see(pg, f"gotocard_{k}", 700); check(f"2_{k}_its_card_during_go_to", s["dp"] and s["end"] is not False and not s["bad"] and not clash(s), [s["end"], s["bad"], clash(s), s["rest"], s["o"].get("card"), s["o"].get("nav")]); await press(pg, "#readout .x")
            if side:
                if await pg.evaluate("!document.querySelector('#navBack').hidden"): await press(pg, "#navBack")
                await list_open(pg); s = await see(pg, f"gotolist_{k}"); check(f"2_{k}_beside_the_open_list", bool(s["o"].get("sheet")) and s["tab"] is True and not clash(s), [s["tab"], s["o"].get("drift"), clash(s)]); await press(pg, "#sheetClose")
            if await pg.evaluate("document.querySelector('#navBack').hidden"): await press(pg, "#navFull")
            s = await see(pg, f"hidden_{k}"); check(f"2_{k}_with_go_to_hidden", bool(s["o"].get("back")) and s["tab"] is True and not clash(s), [s["o"].get("back"), s["o"].get("drift"), clash(s)]); check(f"2_{k}_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(vp); await tap(pg, HAL); await press(pg, "#driftIt"); await pg.clock.run_for(3000); await press(pg, "[data-dp=go-live]"); await boat(pg, HAL, .6, 112, 5); s = await see(pg, f"live_{k}"); check(f"3_{k}_drifting", s["dp"] and (s["rest"] <= 1 or vp[1] < 700) and not s["bad"] and not clash(s) and edge(s["o"]["card"]), [s["rest"], s["bad"], clash(s)])
            await press(pg, "#readout .x"); s = await see(pg, f"tab_{k}"); check(f"3_{k}_its_button_on_the_map", s["tab"] is True and not clash(s), [s["tab"], s["o"].get("drift"), clash(s)])
            if side: await list_open(pg); s = await see(pg, f"tablist_{k}"); check(f"3_{k}_and_beside_the_list", bool(s["o"].get("sheet")) and s["tab"] is True and not clash(s), [s["tab"], clash(s)])
            check(f"3_{k}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def one(k, vp):
            try: await size(k, vp)
            except Exception as e: check(f"{k}_ran", False, str(e)[:500])
        for k, vp in SIZES.items():
            if not ONLY or k in ONLY: await one(k, vp)
        await br.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
