"""v0.8.8: town and pier names along the coast
- data/places.json (pipeline/places.py: NOAA's charts, plus Mexico's coastal towns and the piers placed on the charted piers)
- big towns from zoom 8, the rest from 10, piers from 11; labels never overlap each other; Layers can turn them off and on

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v088.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
LAB = """() => { const els = [...document.querySelectorAll('.plc span')], r = els.map(e => e.getBoundingClientRect()); let over = 0;
  for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) if (r[i].left < r[j].right && r[i].right > r[j].left && r[i].top < r[j].bottom && r[i].bottom > r[j].top) over++;
  return { names: els.map(e => e.innerText), piers: document.querySelectorAll('.plc.pier').length, over }; }"""

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    d = json.load(open(pathlib.Path(__file__).resolve().parent.parent / "web" / "data" / "places.json", encoding="utf-8"))
    check("data_file", len(d["towns"]) >= 45 and len(d["piers"]) >= 18 and all(p[3] == 1 for p in d["piers"]) and any(t[0] == "Ensenada" for t in d["towns"]), (len(d["towns"]), len(d["piers"])))
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
        await pg.evaluate(VIEW % (33.2, -117.6, 8)); await pg.wait_for_timeout(1500)
        z8 = await pg.evaluate(LAB); out["z8"] = z8["names"]
        check("z8_big_towns_only", z8["names"] and "Oceanside" in z8["names"] and "Leucadia" not in z8["names"] and z8["piers"] == 0 and z8["over"] == 0, z8)
        await pg.evaluate(VIEW % (32.80, -117.25, 11)); await pg.wait_for_timeout(1500)
        z11 = await pg.evaluate(LAB); out["z11"] = z11["names"]
        check("z11_towns_and_piers", {"Pacific Beach", "Crystal Pier"} <= set(z11["names"]) and z11["piers"] >= 1 and z11["over"] == 0, z11)
        await pg.evaluate(VIEW % (31.86, -116.65, 10)); await pg.wait_for_timeout(1500)
        mx = await pg.evaluate(LAB)
        check("mexico_towns", "Ensenada" in mx["names"], mx["names"])
        await pg.evaluate(VIEW % (32.80, -117.25, 11)); await pg.wait_for_timeout(800)
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate("(() => { const c = document.querySelector('#lPlaces'); c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(400)
        check("turns_off", await pg.evaluate("document.querySelectorAll('.plc').length") == 0 and json.loads(await pg.evaluate("localStorage.getItem('sfc.state')"))["places"] is False)
        await pg.evaluate("(() => { const c = document.querySelector('#lPlaces'); c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(400)
        check("turns_on", await pg.evaluate("document.querySelectorAll('.plc').length") > 3)
        check("no_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
