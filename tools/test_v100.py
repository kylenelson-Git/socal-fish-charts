"""v0.10: color-blind safe colors, the short tap readout
- off by default; the Layers checkbox turns it on: depth runs yellow (shallow) to blue (viridis) on the Relief map and in the key,
  water temperature dark blue to yellow (plasma), wind light to dark; <html> gets class "cvd"; it survives a reload; off again
  brings the classic colors back
- a tap shows the short readout: no source notes or extra buttons until More, then all of them
- depth tiles are drawn in background workers (v0.9.12), with no failures; so are the rock, kelp and land-photo tiles (v0.10.1)
- NOAA depth tiles come as LERC (v0.10.0); with LERC failing, the TIFF gives the same picture
- Screen (v0.10.0), with the phone in dark mode: Auto, Day (light anyway), Bright sun (black text), Night (dark, dimmed), red

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v100.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:400]}"
    if not ok: fails.append(name)
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
ST = {"cur": "off", "places": False, "spots": False, "catches": False, "buoys": False, "bait": False, "mpa": False, "fm": False, "port": 3, "legMini": False}
# a shallow pixel's color on the Relief map: the depth canvas pixel nearest the screen point
SHALLOW_PX = """(([x, y]) => { for (const t of Object.values(sfcT.depthL._tiles)) { const r = t.el.getBoundingClientRect(); if (x < r.left || x >= r.right || y < r.top || y >= r.bottom) continue;
  const k = t.el.width / r.width, d = t.el.getContext('2d').getImageData(Math.floor((x - r.left) * k), Math.floor((y - r.top) * k), 1, 1).data; return [d[0], d[1], d[2], d[3]]; } return null; })"""

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 760}, device_scale_factor=2, is_mobile=True, has_touch=True)
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(ST))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.test', '1'); }}")
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        reqs = []; pg.on("request", lambda r: reqs.append(r.url) if "DEM_global_mosaic/ImageServer/exportImage" in r.url else None)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        # La Jolla Shores: a wide shallow shelf (20-60 ft) right off the beach
        await pg.evaluate(VIEW % (32.858, -117.262, 15)); await pg.wait_for_timeout(9000)
        st = await pg.evaluate("({ cvd: sfcT.S.cvd, cls: document.documentElement.classList.contains('cvd'), box: document.querySelector('#lCvd').checked })")
        check("off_by_default", st == {"cvd": False, "cls": False, "box": False}, st)
        px0 = await pg.evaluate(SHALLOW_PX + "([195, 420])"); out["classic_px"] = px0
        key0 = await pg.evaluate("(document.querySelector('#legend .bar') || {}).outerHTML || ''")
        check("classic_key_red", "rgb(214, 38, 38)" in key0 or "rgb(214,38,38)" in key0, key0[:200])
        # turn it on from the Layers sheet
        await pg.evaluate("document.querySelector('#lCvd').click()"); await pg.wait_for_timeout(6000)
        st = await pg.evaluate("({ cvd: sfcT.S.cvd, cls: document.documentElement.classList.contains('cvd') })")
        check("turns_on", st == {"cvd": True, "cls": True}, st)
        key1 = await pg.evaluate("(document.querySelector('#legend .bar') || {}).outerHTML || ''")
        check("key_viridis", ("rgb(253, 231, 37)" in key1 or "rgb(253,231,37)" in key1) and "214, 38, 38" not in key1 and "214,38,38" not in key1, key1[:200])
        px1 = await pg.evaluate(SHALLOW_PX + "([195, 420])"); out["cvd_px"] = px1
        # viridis has no red: green at least as strong as red, and the pixel changed
        check("tiles_redrawn_no_red", px0 and px1 and px1 != px0 and px1[1] >= px1[0] * .9 and px1[3] > 0, (px0, px1))
        # temperature and wind keys
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(2500)
        tk = await pg.evaluate("(document.querySelector('#legend .bar') || {}).outerHTML || ''")
        check("temps_key_plasma", "rgb(38,5,145)" in tk.replace(' ', ''), tk[:220])
        await pg.evaluate("document.querySelector('[data-mode=\"wind\"]').click()"); await pg.wait_for_timeout(2500)
        wk = await pg.evaluate("(document.querySelector('#legend .bar') || {}).outerHTML || ''")
        check("wind_key_plasma", "#f4ed27" in wk.lower(), wk[:220])
        # it stays on after a reload
        await pg.evaluate("document.querySelector('[data-mode=\"gray\"]').click()"); await pg.wait_for_timeout(1000)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(5000)
        st = await pg.evaluate("({ cvd: sfcT.S.cvd, cls: document.documentElement.classList.contains('cvd'), box: document.querySelector('#lCvd').checked, key: (document.querySelector('#legend .bar') || {}).outerHTML || '' })")
        check("survives_reload", st["cvd"] and st["cls"] and st["box"] and ("253, 231, 37" in st["key"] or "253,231,37" in st["key"]), {k: v for k, v in st.items() if k != "key"})
        # and off again: classic
        await pg.evaluate("document.querySelector('#lCvd').click()"); await pg.wait_for_timeout(4000)
        st = await pg.evaluate("({ cvd: sfcT.S.cvd, cls: document.documentElement.classList.contains('cvd'), key: (document.querySelector('#legend .bar') || {}).outerHTML || '' })")
        check("off_again_classic", not st["cvd"] and not st["cls"] and ("214, 38, 38" in st["key"] or "214,38,38" in st["key"]), {k: v for k, v in st.items() if k != "key"})
        # the short tap readout
        await pg.evaluate(VIEW % (33.0747, -117.4548, 10)); await pg.wait_for_timeout(4000)
        await pg.evaluate("sfcT.map.fire('click', { latlng: L.latLng(33.0747, -117.4548) }), 0"); await pg.wait_for_timeout(3000)
        ro = await pg.evaluate("""(() => { const r = document.querySelector('#readout'), vis = s => [...r.querySelectorAll(s)].filter(e => e.offsetParent !== null).length;
          return { open: !r.hidden, brief: r.classList.contains('brief'), h: Math.round(r.getBoundingClientRect().height), fine: vis('.fine'), xb: vis('.xb'), types: vis('.types'), go: vis('#goIt'), mark: vis('#markIt'), more: vis('#rdMore'), text: r.innerText }; })()""")
        out["readout_brief"] = {k: v for k, v in ro.items() if k != "text"}
        check("readout_short", ro["open"] and ro["brief"] and ro["fine"] == 0 and ro["xb"] == 0 and ro["types"] == 0 and ro["go"] and ro["mark"] and ro["more"] and "Depth" in ro["text"] and "Water" in ro["text"], out["readout_brief"])
        await pg.click("#rdMore"); await pg.wait_for_timeout(500)
        ro2 = await pg.evaluate("""(() => { const r = document.querySelector('#readout'), vis = s => [...r.querySelectorAll(s)].filter(e => e.offsetParent !== null).length;
          return { brief: r.classList.contains('brief'), fine: vis('.fine'), xb: vis('.xb'), types: vis('.types'), label: document.querySelector('#rdMore').textContent }; })()""")
        out["readout_more"] = ro2
        check("readout_more_shows_all", not ro2["brief"] and ro2["fine"] > 0 and ro2["xb"] >= 4 and ro2["types"] == 1 and "Less" in ro2["label"], ro2)
        # a new tap starts short again
        await pg.evaluate("sfcT.map.fire('click', { latlng: L.latLng(33.06, -117.44) }), 0"); await pg.wait_for_timeout(1500)
        check("new_tap_short_again", await pg.evaluate("document.querySelector('#readout').classList.contains('brief') && document.querySelector('#rdMore').textContent.includes('More')"))
        # NOAA depth tiles come as LERC (v0.10.0), not the TIFF
        lerc = sum("format=lerc" in x for x in reqs); tiff = sum("format=tiff" in x for x in reqs); out["noaa_requests"] = {"lerc": lerc, "tiff": tiff}
        check("noaa_depth_as_lerc", lerc >= 4 and tiff == 0, out["noaa_requests"])
        # depth tiles drawn in background workers: jobs went out and came back, none failed, and zooming past skips work
        dw = await pg.evaluate("sfcT.dw()"); out["workers"] = dw
        check("depth_drawn_in_workers", dw["workers"] >= 1 and not dw["dead"] and dw["back"] >= 8 and dw["failed"] == 0, dw)
        # the Bottom type pictures (rock dots, kelp, photos on land) are worked out there too (v0.10.1): zoomed in on Point Loma's rock
        await pg.evaluate(VIEW % (32.672, -117.258, 15)); await pg.wait_for_timeout(8000)
        dw2 = await pg.evaluate("({ ...sfcT.dw(), rock: Object.values(sfcT.btHatchL._tiles).filter(t => { const c = t.el; if (!c.width) return false; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 64) if (d[i]) return true; return false; }).length })")
        out["pictures"] = dw2
        check("rock_kelp_land_in_workers", dw2["pics"] >= 3 and dw2["failed"] == 0 and dw2["rock"] >= 1, dw2)
        check("no_page_errors", not errs, errs[:3])
        await b.close()

async def lerc_fallback():   # NOAA's LERC failing (or a map saved before v0.10.0, offline): the TIFF, same picture
    async with async_playwright() as p:
        res = {}
        for mode in ("lerc", "broken"):
            b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 760}, device_scale_factor=2)
            await fresh_data(ctx)
            if mode == "broken":
                async def fail(route): await route.fulfill(status=500, body="no")
                await ctx.route("**/exportImage?*format=lerc*", fail)
            await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(ST))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.test', '1'); }}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.evaluate(VIEW % (32.65, -117.40, 12)); await pg.wait_for_timeout(9000)
            res[mode] = await pg.evaluate("""(() => { const o = {}; for (const [k, t] of Object.entries(sfcT.depthL._tiles)) { const d = t.el.getContext('2d').getImageData(0, 0, t.el.width, t.el.height).data; let h = 2166136261 >>> 0; for (let i = 0; i < d.length; i++) { h ^= d[i]; h = Math.imul(h, 16777619) >>> 0; } o[k] = h; } return o; })()""")
            res[mode + "_errs"] = errs; await b.close()
        common = set(res["lerc"]) & set(res["broken"]); same = sum(res["lerc"][k] == res["broken"][k] for k in common)
        out["lerc_fallback"] = {"tiles": len(common), "same": same}
        check("tiff_fallback_same_picture", len(common) >= 6 and same == len(common) and not res["broken_errs"], (out["lerc_fallback"], res["broken_errs"][:2]))

async def screens():   # Layers → Screen (v0.10.0), with the phone in dark mode
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 760}, device_scale_factor=2, color_scheme="dark")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(ST))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.test', '1'); }}")
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
        ST_JS = """(() => { const r = document.documentElement, cs = getComputedStyle(r); return { cls: r.className, screen: sfcT.S.screen, now: sfcT.screenNow(), panel: cs.getPropertyValue('--panel').trim(), ink: cs.getPropertyValue('--ink').trim(),
          dim: +getComputedStyle(document.querySelector('#nightDim')).opacity, red: getComputedStyle(document.querySelector('#nightRed')).display }; })()"""
        st = await pg.evaluate(ST_JS); out["screen_auto"] = st
        night = st["now"] == "autonight"
        check("auto_follows_phone_or_dark_out", st["screen"] == "auto" and ("night" in st["cls"]) == night and st["panel"] == "#0f1d2e", st)   # the phone is dark: dark panels either way
        async def pick(v): await pg.evaluate(f"document.querySelector('#screenMode button[data-screen=\"{v}\"]').click()"); await pg.wait_for_timeout(900); return await pg.evaluate(ST_JS)
        st = await pick("day"); out["screen_day"] = st
        check("day_light_despite_dark_phone", "day" in st["cls"] and st["panel"] == "#ffffff" and st["dim"] == 0, st)
        st = await pick("sun"); out["screen_sun"] = st
        check("bright_sun_black_text", "sun" in st["cls"] and st["ink"] == "#000" and st["panel"] == "#fff", st)
        st = await pick("night"); out["screen_night"] = st
        check("night_dark_and_dimmed", "night" in st["cls"] and st["panel"] == "#0f1d2e" and abs(st["dim"] - .45) < .02 and st["red"] == "none", st)
        await pg.evaluate("document.querySelector('#lRed').click()"); await pg.wait_for_timeout(600); st = await pg.evaluate(ST_JS); out["screen_red"] = st
        check("red_at_night", "red" in st["cls"] and st["red"] == "none", st)   # (v0.35.0, Kyle 5:38 PM Dec 13, "Go with B": no red sheet over the map; the frame is red by its own colors)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
        st = await pg.evaluate(ST_JS); check("screen_survives_reload", st["screen"] == "night" and "red" in st["cls"], st)
        st = await pick("auto"); check("back_to_auto", st["screen"] == "auto" and "day" not in st["cls"] and "sun" not in st["cls"], st)
        check("screen_no_page_errors", not errs, errs[:3]); await b.close()

asyncio.run(run()); asyncio.run(lerc_fallback()); asyncio.run(screens())
print(json.dumps(out, indent=1)); print("FAILS:", fails or "none"); sys.exit(1 if fails else 0)
