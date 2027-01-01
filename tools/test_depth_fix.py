"""Depths you can trust (requirement: the spec's "Depths you can trust, and closed areas"; pictures shown to Kyle Dec 24, 2026).
Numbers in the check names are the requirement's. NOAA's depth server here is a pretend one: 20 m (65.6 ft) everywhere, except a shoal and dry land off
Ventura, two humps and an islet by North Coronado. So every number a screen should show is known. Every catch and position is invented.
    python3 tools/run_gate.py --only test_depth_fix.py"""
import asyncio, base64, datetime, json, math, os, struct, sys, urllib.parse, zlib
import numpy as np
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = os.environ.get("DEPTH_SHOTS", "")
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PJ = json.load(open(os.path.join(ROOT, "pipeline", "depth_places.json"))); ALL = PJ["uncertain"]["places"] + PJ["noaaWrong"]["places"]
# The places on a phone that can't open the app's own tiles, so without the ship sonar that settles most of Osborn Bank and the 60 Mile (Dec 28, 2026): the fifteen, and
# one the sonar leaves open that lies beyond them. With the sonar: test_ship_sonar_app.py.
PLACES = [p for p in PJ["uncertain"]["places"] if not p.get("left")] + [p for p in PJ["noaaWrong"]["places"] if not p.get("more")] + [p for p in PJ["uncertain"]["places"] if p["name"] == "Osborn Bank, northwest slope"]
ALONE = len(PJ["noaaWrong"]["places"]) + sum(not any(all(d >= -.0002 for d in (a["box"][0] - b["box"][0], a["box"][1] - b["box"][1], b["box"][2] - a["box"][2], b["box"][3] - a["box"][3])) for b in PJ["noaaWrong"]["places"]) for a in PJ["uncertain"]["places"])   # one inside another is drawn once
OLD_PHONE = "delete window.DecompressionStream;"
IN = {"mid-channel": (34.10, -119.50), "Santa Rosa": (33.80, -120.20), "Santa Monica Bay": (33.90, -118.75), "off Santa Barbara Island": (33.60, -119.03), "just north of 33.85": (33.852, -118.75), "just west of 118.90": (33.50, -118.902)}
OUT = {"off La Jolla": (32.90, -117.60), "off Catalina": (33.20, -118.65), "west of San Nicolas": (33.40, -119.90), "Cortes": (32.45, -119.20), "just south of 33.85": (33.848, -118.75), "just east of 118.90": (33.50, -118.898), "just south of 33.77": (33.768, -119.80)}
HUMP_IN, HUMP_OUT, ISLET = (32.418, -117.290), (32.470, -117.350), (32.4405, -117.2975)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)

def ground(la, lo):   # meters, up from the sea
    e = np.full(la.shape, -20.0); vent = (lo > -119.45) & (lo < -119.35)
    e[vent & (la > 34.10)] = -.6; e[vent & (la > 34.12)] = 3.0
    for (a, o), h, r in ((HUMP_IN, 14, 160), (HUMP_OUT, 14, 160), (ISLET, 45, 300)):
        d = np.hypot((la - a) * 111120, (lo - o) * 111120 * math.cos(math.radians(a))); e += h * np.exp(-(d / r) ** 2)
    return e
def grid(url):
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query); x0, y0, x1, y1 = map(float, q["bbox"][0].split(",")); w, h = map(int, q["size"][0].split(",")); R = 6378137.0
    X = x0 + (np.arange(w) + .5) * (x1 - x0) / w; Y = y1 - (np.arange(h) + .5) * (y1 - y0) / h; lo = np.degrees(X / R); la = np.degrees(2 * np.arctan(np.exp(Y / R)) - math.pi / 2)
    g = np.round(ground(*np.meshgrid(la, lo, indexing="ij")) * 4).astype("<i2"); return g, q["format"][0]
def lerc(g):   # LERC 2, version 2, every value written plainly
    h, w = g.shape; lo, hi = float(g.min()), float(g.max()); body = struct.pack("<I", 0) + (b"" if lo == hi else b"\x01" + g.tobytes())
    return b"Lerc2 " + struct.pack("<iIIIiii3d", 2, h, w, h * w, 8, 6 + 28 + 24 + len(body), 2, .5, lo, hi) + body
def tiff(g):
    h, w = g.shape; tags = [(256, 3, w), (257, 3, h), (258, 3, 16), (259, 3, 1), (273, 4, 8), (277, 3, 1), (278, 3, h), (279, 4, h * w * 2), (339, 3, 2)]
    ifd = struct.pack("<H", len(tags)) + b"".join(struct.pack("<HHI", t, k, 1) + (struct.pack("<HH", v, 0) if k == 3 else struct.pack("<I", v)) for t, k, v in tags) + b"\0\0\0\0"
    return b"II*\0" + struct.pack("<I", 8 + h * w * 2) + g.tobytes() + ifd
GPS = """(() => { const on = new Map(); let n = 0; const g = { watchPosition(a) { on.set(++n, a); return n; }, clearWatch(k) { on.delete(k); }, getCurrentPosition(a, b) { b({ code: 2 }); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g }); window.__fix = (la, lo) => { for (const f of [...on.values()]) f({ coords: { latitude: la, longitude: lo, accuracy: 6, speed: 5, heading: 170 }, timestamp: Date.now() }); }; })();"""
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
PENS = """(() => { const f = CanvasRenderingContext2D.prototype.fillText; window.__pens = new Map(); CanvasRenderingContext2D.prototype.fillText = function (s, x, y) { const c = this.canvas; if (/leaflet-tile/.test(c.className) && /^\\d+$/.test(s)) { const m = this.getTransform(); if (!__pens.has(c)) __pens.set(c, []); __pens.get(c).push([+s, m.e / c.width, m.f / c.height]); } return f.apply(this, arguments); }; })();"""   # the depth numbers drawn along the contour lines
PENNED = """() => { const out = [], o = sfcT.mapNow.getContainer().getBoundingClientRect(); for (const [c, l] of __pens) { if (!c.isConnected) continue; const b = c.getBoundingClientRect(); for (const [s, u, v] of l) { const p = sfcT.mapNow.containerPointToLatLng([b.left - o.left + u * b.width, b.top - o.top + v * b.height]); out.push([s, p.lat, p.lng]); } } return out; }"""
LOGS = "new Promise(r => { const o = indexedDB.open('sfc'); o.onsuccess = () => { const q = o.result.transaction('log').objectStore('log').getAll(); q.onsuccess = () => r(q.result); q.onerror = () => r([]); }; })"
AT = "async ([la, lo, z]) => { const D = SFCDepth, n = 2 ** z, X = (lo + 180) / 360 * n, Y = (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * n, x = Math.floor(X), y = Math.floor(Y), g = await D.get(z, x, y); return { ft: D.sample(g, (X - x) * 256, (Y - y) * 256), own: D.isUsgs(z, x, y) }; }"
TEXT = "s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }"
MARKS = """() => { const pane = document.querySelector('.leaflet-doubt-pane'), vis = e => { const b = e.getBoundingClientRect(); return b.width > 0 && b.right > 0 && b.left < innerWidth && b.bottom > 0 && b.top < innerHeight; };
  const labs = [...document.querySelectorAll('.dbt .lbl')].filter(e => e.checkVisibility() && vis(e)), rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const hits = (e, sel) => { const a = e.getBoundingClientRect(); return [...document.querySelectorAll(sel)].filter(o => o !== e && !e.contains(o) && o.checkVisibility()).filter(o => { const b = o.getBoundingClientRect(); return b.width && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1; }).map(o => o.className); };
  return { filled: !!pane && !!pane.querySelector('path') && getComputedStyle(pane.querySelector('path')).fill !== 'none', paths: pane ? [...pane.querySelectorAll('path')].filter(p => (p.getAttribute('d') || '').length > 8).length : 0, onscreen: pane ? [...pane.querySelectorAll('path')].filter(vis).length : 0, taps: pane ? getComputedStyle(pane).pointerEvents : '', striped: !!pane && [...pane.querySelectorAll('path')].every(p => { const f = p.getAttribute('fill') || '', id = (f.match(/#([\\w-]+)/) || [])[1]; return id && document.getElementById(id); }),
    labs: labs.map(e => { const s = getComputedStyle(e), a = lum(rgb(s.color).slice(0, 3)), b = lum(rgb(s.backgroundColor).slice(0, 3)), r = e.getBoundingClientRect(); return { t: e.innerText, ink: (Math.max(a, b) + .05) / (Math.min(a, b) + .05), px: parseFloat(s.fontSize), cut: r.left < 0 || r.right > innerWidth || e.scrollWidth > e.clientWidth + 1, over: hits(e, '.lbl, .plc span, .buoytag, #tools button, #views, #waterBtns > *') }; }) }; }"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, log=None, mode="lerc", hold=False, old=False, wide=True):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block")
            st = {"port": 0, "mode": "gray", "cur": "off", "places": False, "spots": False, "buoys": False, "mpa": False, **(state or {})}
            await ctx.add_init_script((OLD_PHONE if old else '') + GPS + PENS + f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(FIX.timestamp() * 1000)}'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(st))}); }} }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(6000); pg.errs, pg.asked, pg.mode, pg.hold = [], [], mode, asyncio.Event(); pg.go = asyncio.Event(); pg.wide = wide; pg.hold.clear() if hold else pg.hold.set(); pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300])); await pg.clock.set_system_time(FIX)
            async def net(r):
                u = r.request.url
                if u.startswith(BASE):
                    if any(f"/tiles/usgs/{z}/" in u for z in range(9, 14)):   # wide tiles with ship sonar (test_ship_sonar_app.py): there only when the rest of the new ones are
                        await pg.hold.wait()
                        if not pg.wide or pg.mode in ("no-new", "hang-new", "one-bad"): return await r.abort()
                    elif "/tiles/usgs/1" in u:
                        pg.asked.append(u)
                        if pg.mode == "no-new" and "?" in u: return await r.abort()
                        if pg.mode == "hang-new" and "?" in u: await pg.go.wait()
                        if pg.mode == "one-bad" and u.startswith(pg.bad): return await r.fulfill(status=404, body="")
                    return await r.continue_()
                if "/DEM_global_mosaic/ImageServer/exportImage" in u and pg.mode != "off":
                    await pg.hold.wait(); g, f = grid(u)
                    if pg.mode == "finer": q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query); x0, _, x1, _ = map(float, q["bbox"][0].split(",")); g = (g - 4 * round(math.log2(40075016.7 / 256 * int(q["size"][0].split(",")[0]) / (x1 - x0)))).astype("<i2")   # every closer zoom reads a meter deeper
                    if f == "lerc" and pg.mode == "tiff": return await r.abort()
                    return await r.fulfill(body=lerc(g) if f == "lerc" else tiff(g), content_type="application/octet-stream", headers={"access-control-allow-origin": "*"})
                await r.abort()
            await pg.route("**/*", net)
            if log: await pg.goto(BASE + "licenses.html"); await pg.evaluate(PUT, log)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900); return ctx, pg
        T = lambda pg, s: pg.evaluate(TEXT, s)
        async def see(pg, la, lo, z, ms=1500): await pg.evaluate("([a, o, z]) => { sfcT.mapNow.stop().setView([a, o], z, { animate: false }); }", [la, lo, z]); await pg.wait_for_timeout(ms)
        async def lines(pg, ms=20000):   # the depth lines once they're all drawn: on a slow machine none were yet after 2.5 seconds (GitHub, Dec 30, 2026)
            a, was = await pg.evaluate(PENNED), -1
            for _ in range(ms // 500):
                if len(a) > 2 and len(a) == was: break
                was = len(a); await pg.wait_for_timeout(500); a = await pg.evaluate(PENNED)
            return a
        async def tap(pg, la, lo, ms=500): await pg.evaluate("([a, o]) => { sfcT.num.tap(a, o); }", [la, lo]); await pg.wait_for_timeout(ms); return await T(pg, "#rdDeep"), await pg.evaluate("(document.querySelector('#rdDepth') || {}).innerText || ''")
        async def shot(pg, n):
            if SHOTS: os.makedirs(SHOTS, exist_ok=True); await pg.screenshot(path=f"{SHOTS}/{n}.png")

        # ---------- 1 and 3: the numbers, at every zoom ----------
        ctx, pg = await page()
        for name, (la, lo) in IN.items():
            r = {z: await pg.evaluate(AT, [la, lo, z]) for z in range(9, 17)}; check(f"1_shallower_at_every_zoom {name}", all(z == 9 if v["own"] else abs(v["ft"] - 74 / 4 * 3.28084) < .05 for z, v in r.items()), r)   # (a zoom-9 tile is 40 miles wide: some hold a bank's sonar, and NOAA's real depths around it)
        for name, (la, lo) in OUT.items():
            r = {z: await pg.evaluate(AT, [la, lo, z]) for z in range(9, 17)}; check(f"3_unchanged {name}", all(z == 9 if v["own"] else abs(v["ft"] - 20 * 3.28084) < .05 for z, v in r.items()), r)
        r = [(await pg.evaluate(AT, [34.11, -119.40, z]))["ft"] for z in (9, 11, 13)]; check("1_never_less_than_1_ft", all(.8 < f < 1 for f in r), r)
        r = [(await pg.evaluate(AT, [34.14, -119.40, z]))["ft"] for z in (9, 11, 13)]; check("1_land_stays_as_it_was", all(abs(f + 3 * 3.28084) < .05 for f in r), r)
        await see(pg, 34.10, -119.50, 12); d = await tap(pg, 34.10, -119.50); check("1_the_tap_card", d[0] == "Depth 61 ft" and d[1].startswith("61 ft · 10 fm") and "NOAA depth survey" in d[1], d)
        await see(pg, 33.848, -118.75, 12); a, c = await tap(pg, 33.856, -118.75), await tap(pg, 33.844, -118.75); check("1_both_sides_of_an_edge", a[0] == "Depth 61 ft" and c[0] == "Depth 66 ft", [a, c]); check("no_page_errors_numbers", not pg.errs, pg.errs); await ctx.close()

        # ---------- 9: maps saved before (NOAA's older TIFF; the app's own tiles under their old address) ----------
        ctx, pg = await page(mode="tiff"); r = await pg.evaluate(AT, [34.10, -119.50, 11]), await pg.evaluate(AT, [32.90, -117.60, 11]); check("9_saved_noaa_maps_are_corrected_too", abs(r[0]["ft"] - 60.7) < .1 and abs(r[1]["ft"] - 65.6) < .1, r); await ctx.close()
        rows = json.load(open(os.path.join(ROOT, "web", "data", "usgs.json")))["tiles"]; new = next(([x, y] for x, y, k, h, *v in rows if v and v[0] and k == 15 and h), None); old = next([x, y] for x, y, k, h, *v in rows if not (v and v[0]) and k == 15 and h); check("4_some_squares_are_rebuilt", bool(new), len(rows))
        GET = "async ([z, x, y]) => { await SFCDepth.get(z, x, y); return SFCDepth.isUsgs(z, x, y); }"
        ctx, pg = await page(); r = [await pg.evaluate(GET, [14, *(new or old)]), await pg.evaluate(GET, [15, 2 * (new or old)[0], 2 * (new or old)[1]]), await pg.evaluate(GET, [14, *old])]; q = [u for u in pg.asked if any(f"/{z}/{x}/{y}.bin" in u for z, x, y in ((14, *(new or old)), (15, 2 * (new or old)[0], 2 * (new or old)[1])))]
        check("4_a_rebuilt_square_has_a_new_address", all(r) and len(q) >= 2 and all("?" in u for u in q), [r, q]); check("4_the_others_keep_theirs", [u for u in pg.asked if u.endswith(f"/14/{old[0]}/{old[1]}.bin")], pg.asked[-4:])
        r = await pg.evaluate("([a, b]) => [SFCDepth.tileUrl(14, ...a), SFCDepth.tileUrl(15, b[0] * 2, b[1] * 2), SFCDepth.tileUrl(14, ...b)]", [new or old, new or old]); check("9_saving_for_the_boat_takes_the_new_ones", "?" in r[0] and "?" in r[1], r); await ctx.close()
        # A phone that saved a close-up before its square was built again. The saved one here slopes from 328 ft to 740 ft in every square, so it can't be mistaken for the new.
        sq = new or old; n14 = 2 ** 14; mid = lambda x, y: (math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + .3) / n14)))), (x + .3) / n14 * 360 - 180); at = mid(*sq); F43 = (32.6531, -117.9680); f43 = (int((F43[1] + 180) / 360 * n14), int((1 - math.asinh(math.tan(math.radians(F43[0]))) / math.pi) / 2 * n14))
        SAVE = "async ([b, us]) => { const u8 = Uint8Array.from(atob(b), c => c.charCodeAt(0)), c = await caches.open('sfc-tiles2'); for (const u of us) await c.put(new URL(u, document.baseURI).href, new Response(u8)); }"
        flat = np.full((258, 258), -2, "<i2"); flat[:, 0] = 0; flat[0, 0] = -400; body = base64.b64encode(b"SFD1" + zlib.compress(flat.tobytes())).decode()
        kids = lambda x, y: [f"tiles/usgs/14/{x}/{y}.bin"] + [f"tiles/usgs/15/{2 * x + a}/{2 * y + b}.bin" for a in (0, 1) for b in (0, 1)]
        PEEK = "([la, lo, z]) => { const D = SFCDepth, n = 2 ** z, x = Math.floor((lo + 180) / 360 * n), y = Math.floor((1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * n); return D.peek(z, x, y) ? [D.isOld(z, x, y), D.peek(z, x, y)[5000], [...D.peek(z, x, y)].filter(v => v === D.NODATA).length] : null; }"
        async def saved(mode):
            c, g = await page(mode="lerc", wide=False); await g.evaluate(SAVE, [body, kids(*sq) + kids(*f43) + kids(f43[0] - 1, f43[1])]); g.mode = mode; g.asked[:] = []; return c, g
        own_ft = json.load(open(os.path.join(ROOT, "pipeline", "depth_places.json")))["noaaInstead"]["places"]; near = lambda la, lo: any(q["box"][0] <= la <= q["box"][2] and q["box"][1] <= lo <= q["box"][3] for q in own_ft)
        card = "(document.querySelector('#rdDepth') || {}).innerText || ''"
        raw = lambda lo, z: (400 + 2 * ((lo + 180) / 360 * 2 ** z % 1 * 256 + .5)) / 4 * 3.28084   # what the saved copy itself says here, zoom 14 or 15
        ctx, pg = await saved("no-new"); await see(pg, *at, 15, 2500); d = await tap(pg, *at); low = await pg.evaluate("([f, a, o]) => SFCDepth.lowWaterFt(f, a, o)", [raw(at[1], 15), *at]); ft_ = float("".join(c for c in d[0] if c.isdigit()) or "nan")
        check("9_with_no_signal_the_saved_close_up_still_opens", abs(ft_ - low) < 2 and "older saved copy" in d[1], [d, low]); check("9_and_is_brought_to_low_water", low < raw(at[1], 15) - 4.5, [low, raw(at[1], 15)]); r = await pg.evaluate(AT, [*at, 16]); check("9_at_the_closest_zoom_too", abs(r["ft"] - low) < 2 and r["own"], r)
        check("9_the_old_address_is_never_asked_for", pg.asked and all("?" in u for u in pg.asked), pg.asked[:4])
        pg.mode = "lerc"; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(2500); d = await pg.evaluate("[document.querySelector('#rdDeep').innerText, " + card + "]"); r = [await pg.evaluate(PEEK, [*at, z]) for z in (15, 16)]; check("9_signal_back_the_open_card_follows", str(round(ft_)) not in d[0] and "older" not in d[1] and "ft" in d[1], d); check("9_and_the_map_at_every_zoom", all(x and not x[0] for x in r), r)
        await ctx.close(); ctx, pg = await saved("no-new"); await see(pg, F43[0], -117.9745, 15, 2500); a = await lines(pg); d = await tap(pg, *F43); hud = await T(pg, "#hud"); check("9_an_old_copy_of_the_43_gives_way_to_noaas", d[0] == "Depth 66 ft" and "NOAA depth survey" in d[1], [d, hud]); check("9_nor_along_its_lines", len(a) > 2 and not any(near(x[1], x[2]) for x in a), [len(a), [x for x in a if near(x[1], x[2])][:5]]); pg.mode = "lerc"
        for _ in range(80):   # no "online" from the phone: it asks again by itself, every 30 seconds
            if "66" not in await T(pg, "#rdDeep"): break
            await pg.wait_for_timeout(500)
        d = [await T(pg, "#rdDeep"), await pg.evaluate(card)]; check("9_it_asks_again_by_itself", d[0].startswith("Depth 3") and "ship sonar (2013 to 2024), cleaned by us" in d[1], d); check("no_page_errors_old_copies", not pg.errs, pg.errs); await ctx.close()
        ctx, pg = await saved("hang-new"); await see(pg, *at, 15, 4500); d = await tap(pg, *at); check("9_a_signal_that_hangs_shows_the_saved_one", d[0] == f"Depth {ft_:.0f} ft" and "older" in d[1], d); n = len(pg.asked); pg.mode = "lerc"; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(2500); d = await T(pg, "#rdDeep"); check("9_then_the_new_one_though_the_first_request_still_hangs", d.startswith("Depth") and f"{ft_:.0f}" not in d and len(pg.asked) > n, [d, n, len(pg.asked)]); pg.go.set(); await pg.wait_for_timeout(300); await ctx.close()
        ctx, pg = await saved("no-new"); await see(pg, *at, 15, 2500); await pg.evaluate("SFCDepth.get(14, %d, %d).then(() => 0)" % f43); pg.asked[:] = []; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(1200); check("9_a_dead_signal_costs_one_request_a_time", len(pg.asked) == 1, pg.asked)
        first = pg.asked[0].split("?")[0]; pg.bad = first; pg.mode = "one-bad"
        for _ in range(2): await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(1200)
        r = await pg.evaluate("l => l.filter(([z, x, y]) => SFCDepth.isOld(z, x, y))", [[int(q) for q in k[11:-4].split("/")] for k in kids(*sq) + kids(*f43)]); check("9_one_bad_file_never_holds_up_the_rest", len(r) <= 1, [r, first]); await ctx.close()
        ctx, pg = await saved("no-new"); await pg.evaluate("sessionStorage.setItem('sfc.view', '[%f, %f, 15]')" % F43); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(2500)   # opened again right there, as an app update does: no wider tile was ever loaded
        d = await tap(pg, *F43, 1500); check("9_a_blank_is_filled_from_a_wider_tile", d[0] == "Depth 66 ft", d); await ctx.close()
        ctx, pg = await page(); pg.mode = "hang-new"; pg.asked[:] = []; await see(pg, *at, 15, 4000); r = await pg.evaluate(PEEK, [*at, 15]); q = list(pg.asked); pg.go.set(); await pg.wait_for_timeout(1500); a = await pg.evaluate(PEEK, [*at, 15]); check("9_nothing_saved_it_waits_for_the_new_one", r is None and a and not a[0] and q and all("?" in u for u in q if any(k in u for k in kids(*sq))), [r, a, q[:4]]); await ctx.close()

        # ---------- an open card and the crosshair follow to the closer zoom's depth (GPT's review of Dec 25, 2026) ----------
        ctx, pg = await page(mode="finer", state={"cross": True}); C = OUT["Cortes"]; ft = lambda z: f"{round((20 + z) * 3.28084)} ft"; await see(pg, *C, 14, 2500); d = await tap(pg, *C); H = "document.querySelector('#hud').textContent"; a = [d[0], await pg.evaluate(H)]; await see(pg, *C, 15, 3500); d = [await T(pg, "#rdDeep"), await pg.evaluate("document.querySelector('#rdDepth').innerText"), await pg.evaluate(H)]
        check("closer_in_the_open_card_and_crosshair_follow", all(ft(14) in x for x in a) and all(ft(15) in x for x in d), [a, d]); await see(pg, *C, 12, 2500); d = await T(pg, "#rdDeep"); check("zooming_out_keeps_the_closer_depth", ft(15) in d, d); check("no_page_errors_closer", not pg.errs, pg.errs); await ctx.close()
        ctx, pg = await page(mode="finer", hold=True); await see(pg, *C, 15, 600); await tap(pg, *C, 200); await see(pg, *C, 12, 600); pg.hold.set(); await pg.wait_for_timeout(2500); d = await T(pg, "#rdDeep"); check("a_wider_depth_never_replaces_a_closer_one", ft(15) in d, d); await ctx.close()   # tapped close in on a slow signal, then zoomed out

        # ---------- 8: the rough depth while NOAA's loads ----------
        ctx, pg = await page(hold=True); rough = lambda la, lo: pg.evaluate("([a, o]) => sfcT.num.depthM(a, o) * 3.28084", [la, lo]); D = lambda s: float("".join(c for c in s.split("ft")[0] if c.isdigit() or c == ".") or "nan")
        await see(pg, 33.90, -118.75, 12, 300); a = await rough(33.90, -118.75); d = await tap(pg, 33.90, -118.75, 200); check("8_rough_depth_is_corrected", a > 50 and "≈" in d[0] and abs(D(d[0].replace(",", "")) - (a - 4.92)) <= 1 and "≈" in d[1], [a, d])
        await see(pg, 32.90, -117.60, 12, 300); a = await rough(32.90, -117.60); d = await tap(pg, 32.90, -117.60, 200); check("8_rough_depth_elsewhere_as_before", "≈" in d[0] and abs(D(d[0].replace(",", "")) - a) <= 1, [a, d])
        await see(pg, 32.40, -117.29, 12, 300); d = await tap(pg, 32.40, -117.29, 200); check("8_no_rough_number_in_an_uncertain_place", d[0] == "Depth uncertain" and not any(c.isdigit() for c in d[1]), d)
        pg.hold.set(); await pg.wait_for_timeout(1500); d = [await T(pg, "#rdDeep"), await pg.evaluate("document.querySelector('#rdDepth').innerText")]; check("8_nor_when_noaas_arrives", d[0] == "Depth uncertain" and "66" not in d[1], d); check("no_page_errors_rough", not pg.errs, pg.errs); await ctx.close()

        # ---------- 6: the fifteen places on the map, a tap and the crosshair ----------
        inn = lambda x: any(q["box"][0] <= x["lat"] <= q["box"][2] and q["box"][1] <= x["lon"] <= q["box"][3] for q in ALL)
        ctx, pg = await page(state={"cross": True}, old=True); m = await pg.evaluate(MARKS); await pg.evaluate("sfcT.mapNow.fitBounds([[32.3, -120.5], [34.2, -117.2]], { animate: false }), 0"); await pg.wait_for_timeout(900); m = await pg.evaluate(MARKS)
        check("6_every_place_is_striped", m["paths"] == ALONE and m["striped"] and m["taps"] == "none", m); check("6_no_words_when_zoomed_out", not m["labs"], m["labs"])
        for q in PLACES:
            s, w, n, e = q["box"]; la, lo = (s + n) / 2, (w + e) / 2; await see(pg, la, lo, 12, 900); m = await pg.evaluate(MARKS); hud = await T(pg, "#hud"); d = await tap(pg, la, lo)
            check(f"6_on_the_map {q['name']}", m["onscreen"] >= 1 and any(x["t"] == "Depth uncertain" for x in m["labs"]) and not any(x["cut"] or x["over"] for x in m["labs"]), m)
            check(f"6_a_tap {q['name']}", d[0] == "Depth uncertain" and "Uncertain" in d[1] and "NOAA’s depth sources disagree here. Use the chart and your sounder." in d[1] and not any(c.isdigit() for c in d[1]), d)
            check(f"6_the_crosshair {q['name']}", "depth uncertain" in hud and "66 ft" not in hud, hud); await pg.evaluate("document.querySelector('#readout .x').click()")
            out = next((a, o) for a, o in ((n + .004, lo), (s - .004, lo), (la, e + .005), (la, w - .005)) if not inn({"lat": a, "lon": o})); near = await tap(pg, *out); check(f"6_just_outside {q['name']}", near[0].startswith("Depth 6"), near); await pg.evaluate("document.querySelector('#readout .x').click()")
        for z in (13, 14, 15):   # the numbers along the contour lines
            await see(pg, 32.445, -117.32, z, 1800) if z < 15 else await see(pg, *HUMP_IN, z, 1800); a = await pg.evaluate(PENNED); await see(pg, *HUMP_OUT, z, 1800); a += await pg.evaluate(PENNED); i = [x for x in a if inn({"lat": x[1], "lon": x[2]})]
            check(f"6_no_contour_numbers_inside_one z{z}", len(a) > 0 and not i, [len(a), i[:6]])
        await see(pg, *ISLET, 13); d = await tap(pg, *ISLET); check("6_an_island_inside_is_still_land", d[0] == "On land", d); await pg.evaluate("document.querySelector('#readout .x').click()"); check("no_page_errors_places", not pg.errs, pg.errs)

        # ---------- 6: a named spot whose depth was read from NOAA's survey ----------
        await pg.evaluate("sfcT.layers.S.spots = true, sfcT.layers.apply()"); await see(pg, 32.0772, -118.2555, 13); d = await pg.evaluate("[...document.querySelectorAll('.leaflet-container .lbl')].map(e => e.innerText).filter(t => /Sixtymile/.test(t))"); p_ = await pg.evaluate("(() => { const p = sfcT.mapNow.latLngToContainerPoint([32.07703, -118.25552]), b = sfcT.mapNow.getContainer().getBoundingClientRect(); return [b.left + p.x, b.top + p.y]; })()"); await pg.touchscreen.tap(*p_); await pg.wait_for_timeout(700); c = await T(pg, "#readout"); check("6_a_named_spot_there_has_no_depth", d and not any("fm" in t for t in d) and "Sixtymile Bank" in c and "fm" not in c, [d, c]); await pg.evaluate("document.querySelector('#readout .x').click()")
        await see(pg, 32.0772, -118.2555, 13); l = await pg.evaluate("[...document.querySelectorAll('#spotList li')].map(e => e.textContent).filter(t => /Sixtymile|Osborn|Butterfly/.test(t))"); check("6_nor_in_the_list", len(l) == 3 and not any(("Sixtymile" in t or "Osborn" in t) and "fm" in t for t in l) and any("Butterfly" in t and "fm" in t for t in l), l)
        o = [33.35963, -119.0431]; await see(pg, *o, 13); d = await pg.evaluate("[...document.querySelectorAll('.leaflet-container .lbl')].map(e => e.innerText).filter(t => /Osborn/.test(t))"); p_ = await pg.evaluate("o => { const p = sfcT.mapNow.latLngToContainerPoint(o), b = sfcT.mapNow.getContainer().getBoundingClientRect(); return [b.left + p.x, b.top + p.y]; }", o); await pg.touchscreen.tap(*p_); await pg.wait_for_timeout(700); c = await T(pg, "#readout"); check("6_osborn_bank_has_no_depth_either", d and not any("fm" in t for t in d) and "Osborn Bank" in c and "fm" not in c and "uncertain" in c.lower(), [d, c]); await shot(pg, "osborn"); await pg.evaluate("document.querySelector('#readout .x').click()")
        NAMES = "() => [...document.querySelectorAll('.leaflet-container .lbl')].filter(e => e.checkVisibility()).map(e => e.innerText)"   # zoomed out, the bank's name and the words both show, wherever it lies on the screen
        await ctx.close(); ctx, pg = await page(state={"mode": "gray", "ov": "temp", "spots": True, "mpa": True}, old=True)   # with the protected areas' outlines beside Osborn, which no label may cross
        for n, (la, lo) in {"Osborn": o, "Sixtymile": (32.07703, -118.25552)}.items():
            r = []   # (four places on the screen)
            for a_, b_ in ((0, 0), (.05, 0), (-.05, .03), (.02, -.06)): await see(pg, la + a_, lo + b_, 11, 900); r.append(await pg.evaluate(NAMES))
            check(f"6_zoomed_out_the_name_stays {n}", all(any(n in t for t in x) and "Depth uncertain" in x for x in r), r)
        # ---------- 1 and 6: a charted reef's depth in the Trip Plan comes from the rough chart ----------
        r = await pg.evaluate("sfcT.plan.charted().then(l => l.map(c => ({ lat: c.lat, lon: c.lon, dep: c.dep, own: c.rough, raw: sfcT.num.depthM(c.lat, c.lon) * 3.28084, now: SFCDepth.lowWaterFt(sfcT.num.depthM(c.lat, c.lon) * 3.28084, c.lat, c.lon) })))")
        rough_ = [x for x in r if x["own"] is not None]; high = [x for x in rough_ if x["now"] < x["raw"] - 1 and not inn(x)]; dbt = [x for x in rough_ if inn(x)]
        check("1_the_plan_prints_the_corrected_depth", len(high) >= 3 and all(x["dep"] == f"{round(x['now'])} ft" and abs(x["own"] - x["raw"]) < 1 for x in high), high[:4]); check("6_the_plan_prints_none_in_an_uncertain_place", dbt and all(x["dep"] is None and x["own"] for x in dbt), dbt)

        # ---------- 6: the high-spot finder ----------
        await pg.evaluate("window.__hs = []; addEventListener('sfc-highspots', e => __hs.push(e.detail)); 0"); await pg.evaluate("sfcT.layers.S.high = true, sfcT.layers.apply()"); await see(pg, 32.445, -117.32, 13, 3500); h = await pg.evaluate("__hs.length ? __hs[__hs.length - 1].list : null"); far = lambda x, y: math.hypot((x["lat"] - y[0]) * 60, (x["lon"] - y[1]) * 50.6)
        check("6_high_spots_skip_it", h is not None and any(far(x, HUMP_OUT) < .15 for x in h) and not any(inn(x) for x in h), h); await shot(pg, "coronado"); await ctx.close()

        # ---------- 6: at the helm ----------
        ctx, pg = await page(state={"navDash": True}); await see(pg, 32.40, -117.29, 12); await pg.evaluate("window.__fix(32.40, -117.29)"); await tap(pg, 32.36, -117.29); await pg.click("#goIt"); await pg.wait_for_timeout(1300); await pg.evaluate("window.__fix(32.40, -117.29)"); await pg.wait_for_timeout(600)
        G = "(() => { const d = [...document.querySelectorAll('#navDash .nd')].find(e => e.querySelector('small').textContent === 'CHART DEPTH'); return d ? [d.querySelector('b').textContent, d.querySelector('i').textContent, d.checkVisibility()] : null; })()"
        d = await pg.evaluate(G); check("6_the_helm_shows_no_number", d and d[2] and d[0] == "—" and d[1] == "uncertain", d); await shot(pg, "helm")
        await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=6))  # about 3 nm out of the uncertain area
        await pg.evaluate("window.__fix(32.42, -117.343)"); await pg.wait_for_timeout(900); d = await pg.evaluate(G); check("6_and_the_number_is_back_outside", d and d[0] == "66", d); check("no_page_errors_helm", not pg.errs, pg.errs); await ctx.close()

        # ---------- 6 and 9: catches ----------
        iso = lambda h: (FIX - datetime.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        def entry(i, la, lo): return {"id": i, "v": 1, "t": iso(30), "lat": la, "lon": lo, "src": "gps", "species": "Yellowtail", "count": 2, "kept": "kept", "size": None, "bait": "Sardine", "method": "", "notes": "", "photo": None, "cond": {"live": True, "depthFt": 777, "sun": {"phase": "day", "txt": "seeded"}}}
        log = [entry("inside", 32.40, -117.29), entry("beside", 32.40, -117.3325), entry("channel", 34.10, -119.50)]; ctx, pg = await page(log=log)
        await see(pg, 32.40, -117.29, 12); c = [await pg.evaluate("([a, o]) => sfcT.num.cond(a, o)", x) for x in ((32.40, -117.29), (32.42, -117.343), (34.10, -119.50))]
        check("6_a_new_catch_there_saves_no_depth", "depthFt" not in c[0] and c[1].get("depthFt") == 66 and c[2].get("depthFt") == 61, [x.get("depthFt") for x in c])
        async def save(i, how):
            await pg.evaluate("i => sfcT.v036.edit(i)", i); await pg.wait_for_selector("#logForm:not([hidden])"); await how()
            await pg.click("#lfSave")
            for _ in range(80):
                if await pg.evaluate("document.querySelector('#logForm').hidden"): break
                await pg.wait_for_timeout(150)
            return next(e for e in await pg.evaluate(LOGS) if e["id"] == i)
        async def note(): await pg.evaluate("(() => { const n = document.querySelector('#lfNotes'); n.value = 'x'; n.dispatchEvent(new Event('input', { bubbles: true })); })()")
        async def typed(t):
            if await pg.evaluate("document.querySelector('#lfWays').hidden"): await pg.click("#lfMove")
            await pg.click("#lfWays [data-way=type]"); await pg.fill("#lfLL", t); await pg.click("#lfLLUse")
        e = await save("inside", note); check("9_a_logged_catch_keeps_its_depth", e["cond"].get("depthFt") == 777, e["cond"]); e = await save("channel", note); check("9_in_the_corrected_area_too", e["cond"].get("depthFt") == 777, e["cond"])
        e = await save("beside", lambda: typed("32.4000, -117.3290")); check("6_moved_into_one_it_drops_the_number", abs(e["lon"] + 117.329) < 1e-4 and "depthFt" not in e["cond"], e["cond"])
        await pg.evaluate("sfcT.v036.edit('inside')"); await pg.wait_for_selector("#logForm:not([hidden])"); await pg.click("#lfMove"); await pg.click("#lfWays [data-way=map]"); await pg.wait_for_timeout(900); d = await T(pg, "#plAt"); check("6_choosing_a_place_on_the_map", "Depth uncertain" in d and " fm" not in d, d); check("no_page_errors_catches", not pg.errs, pg.errs); await ctx.close()

        # ---------- 10: on every look, the temperature map and a small phone ----------
        for vp, look in (((390, 844), "day"), ((390, 844), "night"), ((390, 844), "sun"), ((320, 568), "day"), ((320, 568), "sun"), ((844, 390), "day")):
            for mode in ("temps", "gray", "chart"):
                ctx, pg = await page(vp, {"screen": look, "mode": mode, "ov": "temp", "spots": True, "places": True, "buoys": True, "mpa": True}); k = f"{vp[0]}_{look}_{mode}"; await see(pg, 32.417, -117.29, 11.5 if vp[1] < 500 else 12, 1600); m = await pg.evaluate(MARKS); lab = [x for x in m["labs"] if x["t"] == "Depth uncertain"]
                check(f"10_reads {k}", len(lab) == 1 and lab[0]["ink"] >= 4.5 and lab[0]["px"] >= 11 and not lab[0]["cut"] and not lab[0]["over"] and m["onscreen"] >= 1, m); check(f"10_stripes_never_over_noaas_chart {k}", m["filled"] == (mode != "chart"), m["filled"]); await shot(pg, k); check(f"no_page_errors {k}", not pg.errs, pg.errs); await ctx.close()
        await b.close()
    print(f"{passes} passed"); print("FAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
