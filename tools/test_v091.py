"""v0.9.1: rock near shore from the state's seafloor map (CDFW ds3091)
- data/rock.json and tiles/rock: the tile list matches the files, the coverage grid is there, Point Loma's reef is rock
- the app: the Rocky bottom option shows the rock tiles from zoom 9 (only listed tiles are asked for: no 404s), the key says
  where rock comes from, and a tap says rock or sand inside the state's map, but not outside it (Tanner Bank)
- the offline saves carry the rock tiles

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v091.py http://127.0.0.1:8796/
"""
import asyncio, re, base64, json, math, os, sys, pathlib
import numpy as np
from PIL import Image
ROOT = pathlib.Path(__file__).resolve().parent.parent; WEB = ROOT / "web"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROCK_PT, SAND_PT, OUT_PT = (32.695841, -117.26193), (32.775, -117.262), (32.70, -119.13)   # Point Loma reef, off Mission Beach, Tanner Bank
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)

# ---------- the files ----------
R = json.load(open(WEB / "data/rock.json")); c = R["cov"]
listed = {(int(z), x, y) for z, v in R["t"].items() for x, y in v}
files = {(int(p.parts[-3]), int(p.parts[-2]), int(p.stem)) for p in (WEB / "tiles/rock").rglob("*.png")}
check("tile_list_matches_files", listed == files and len(files) > 1500, (len(listed), len(files), len(listed ^ files)))
bits = np.unpackbits(np.frombuffer(base64.b64decode(c["bits"]), np.uint8))[:c["nx"] * c["ny"]].reshape(c["ny"], c["nx"])
def cov(la, lo):
    i = int((la - c["lat0"]) // c["res"]); j = int((lo - c["lon0"]) // c["res"]); return 0 <= i < c["ny"] and 0 <= j < c["nx"] and bool(bits[i, j])
check("coverage", cov(*ROCK_PT) and cov(*SAND_PT) and not cov(*OUT_PT) and 0.05 < bits.mean() < 0.4, bits.mean())
def merc(la, lo, z): n = 2 ** z; return (lo + 180) / 360 * n * 256, (1 - math.log(math.tan(math.radians(la)) + 1 / math.cos(math.radians(la))) / math.pi) / 2 * n * 256
X, Y = merc(*ROCK_PT, 14); p = WEB / f"tiles/rock/14/{int(X // 256)}/{int(Y // 256)}.png"
a = np.array(Image.open(p).convert("RGBA")) if p.exists() else None
check("point_loma_reef_is_rock", a is not None and a[int(Y % 256), int(X % 256), 3] >= 170 and tuple(a[int(Y % 256), int(X % 256), :3]) == (255, 106, 0), p)
check("credit", "CC BY 4.0" in R["src"] and "ds3091" in R["src"] and "Department of Fish and Wildlife" in (WEB / "index.html").read_text())

# ---------- the app ----------
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": False, "port": 0, "hard": True, "places": False}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
async def run():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs, rock_resp = [], []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("response", lambda r: rock_resp.append((r.status, r.url)) if "/tiles/rock/" in r.url else None)
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2000)
        await pg.evaluate(VIEW % (32.75, -117.25, 12)); await pg.wait_for_timeout(3500)
        imgs = await pg.evaluate("[...document.querySelectorAll('.leaflet-depth-pane img')].filter(i => i.src.includes('/tiles/rock/12/') && i.complete && i.naturalWidth === 256).length")
        leg = await pg.evaluate("document.querySelector('#legend').textContent")
        check("rock_tiles_show_at_zoom_12", imgs >= 2, imgs)
        check("key_says_where_rock_comes_from", "rock: the state’s seafloor map" in leg, leg[-300:])
        check("only_listed_tiles_asked_for", rock_resp and all(s == 200 for s, _ in rock_resp), [x for x in rock_resp if x[0] != 200][:5])
        # Rocky bottom off: the layer goes
        await pg.evaluate("document.querySelector('#botOpts [data-opt=dHard]').click()"); await pg.wait_for_timeout(800)
        off = await pg.evaluate("document.querySelectorAll('.leaflet-depth-pane img[src*=\"/tiles/rock/\"]').length")
        check("option_turns_it_off", off == 0, off)
        await pg.evaluate("document.querySelector('#botOpts [data-opt=dHard]').click()"); await pg.wait_for_timeout(800)
        # taps: rock, sand, outside the state's map
        async def tap(pt):
            await pg.evaluate("!document.querySelector('#readout').hidden && document.querySelector('#readout .pos .x') && document.querySelector('#readout .pos .x').click()"); await pg.wait_for_timeout(500)
            await pg.evaluate(VIEW % (pt[0], pt[1], 15)); await pg.wait_for_timeout(1800)
            bb = await (await pg.query_selector("#map")).bounding_box()
            for _ in range(2):   # on a phone, a tap while the panel is up first just closes the panel
                await pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2); await pg.wait_for_timeout(2500)
                at = await pg.evaluate("(() => { const e = document.querySelector('#rdBottom'); return e && !document.querySelector('#readout').hidden ? [+e.dataset.lat, +e.dataset.lon, e.textContent] : null; })()")
                if at and abs(at[0] - pt[0]) < 2e-4 and abs(at[1] - pt[1]) < 2e-4: return at[2]
            ro = await pg.evaluate("document.querySelector('#readout').hidden ? 'closed' : document.querySelector('#readout').innerText")
            return f"(no Bottom line for this tap) {ro[:200]}"
        r1 = await tap(ROCK_PT); r2 = await tap(SAND_PT); r3 = await tap(OUT_PT)
        check("tap_rock", r1.startswith("rock or reef, on the state’s seafloor map") or "· rock or reef, on the state’s seafloor map" in r1, r1)
        check("tap_sand", "sand or mud, on the state’s seafloor map" in r2, r2)
        check("tap_outside_uses_texture_or_chart", "state’s seafloor map" not in r3, r3)
        # offline: the whole-map save and Ready for the boat carry rock tiles
        await b.close()
    check("no_page_errors", not errs, errs)
asyncio.run(run())
src = (WEB / "app.js").read_text()
check("offline_saves_carry_rock", "out.push(...rockJobs(b, z));" in src and "add([rockUrl(+z, x, y), 'rock'])" in src and "jobs.push(...rockJobs(b, z));" in src and re.search(r"rock: 3[ ,}]", src) is not None)
check("texture_steps_aside_in_state_waters", "if (Rs && !(CV && CV[(sy | 0) * 256 + (sx | 0)]))" in (WEB / "relief.js").read_text() and "cv: hard ? rockMask(z, c) : null" in src)   # v0.9.12: the drawing moved to relief.js
print(json.dumps(out, indent=1, ensure_ascii=False))
print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
sys.exit(1 if fails else 0)
