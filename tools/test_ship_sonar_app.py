"""Ship sonar at seven banks, on the phone (spec: "Better maps than the rivals", part 6): one bottom at every zoom, where a number comes from, the places
that stay uncertain, and what a phone shows when the sonar isn't there (no signal, a missing file, an old saved copy). NOAA's depth server here is a
pretend one: 20 m everywhere, so any 66 ft (61 where a model counts from high water, as at Osborn) at a bank is NOAA's. The builder and the tiles: test_ship_sonar.py.
    python3 tools/run_gate.py --only test_ship_sonar_app.py"""
import asyncio, base64, datetime, io, json, math, os, re, sys, urllib.parse
from PIL import Image
from playwright.async_api import async_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, struct, zlib
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = json.load(open(os.path.join(ROOT, "pipeline", "depth_places.json"))); LEFT = [p for p in P["uncertain"]["places"] if p.get("left")]; WRONG = [p["box"] for p in P.get("noaaWrong", {"places": []})["places"]]
TOP, SLOPE, TEN = (33.3500, -119.0360), (33.3800, -119.1000), (32.0650, -118.2520)   # Osborn's top, its northwest slope, the 60 Mile's top: in the boxes where NOAA's mosaic is wrong, and settled by the sonar
NOAAS = re.compile(r"\b(66|61) ft")
PLAIN = {"n": (32.0226, -118.2685), "b": (33.4160, -118.0364)}   # a point in the 60 Mile's frame where the list says NOAA's alone (n), and one between (b), both outside every listed place
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)
def lerc(w, h, v): return b"Lerc2 " + struct.pack("<iIIIiii3d", 2, h, w, h * w, 8, 6 + 28 + 24 + 4, 2, .5, v, v) + struct.pack("<I", 0)
def own(z, la, lo):   # what our tile says here, feet
    n = 2 ** z; X = (lo + 180) / 360 * n; Y = (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n; b = open(os.path.join(ROOT, "web", "tiles", "usgs", str(z), str(int(X)), f"{int(Y)}.bin"), "rb").read()
    d = np.frombuffer(zlib.decompress(b[4:]), "<i2").reshape(258, 258).astype(np.int64).copy(); d[:, 0] = np.cumsum(d[:, 0]); g = (np.cumsum(d, 1) + 32768) % 65536 - 32768; gx, gy = (X % 1) * 256 + .5, (Y % 1) * 256 + .5; i, j = int(gx), int(gy); fx, fy = gx - i, gy - j
    return -((g[j, i] * (1 - fx) + g[j, i + 1] * fx) * (1 - fy) + (g[j + 1, i] * (1 - fx) + g[j + 1, i + 1] * fx) * fy) / 4 * 3.28084
buf = io.BytesIO(); Image.new("RGB", (256, 256), (200, 40, 40)).save(buf, "JPEG"); RED = buf.getvalue()   # NOAA's picture: all red, so what we paint shows
AT = "async ([la, lo, z]) => { const D = SFCDepth, n = 2 ** z, X = (lo + 180) / 360 * n, Y = (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * n, x = Math.floor(X), y = Math.floor(Y), g = await D.get(z, x, y); return { ft: D.sample(g, (X - x) * 256, (Y - y) * 256), own: D.isUsgs(z, x, y) }; }"
TEXT = "s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }"
LABS = "() => [...document.querySelectorAll('.dbt .lbl')].filter(e => e.checkVisibility()).length"
BOXES = "() => SFCDepth.DOUBT.map(b => [...b])"; STRIPES = "() => [...document.querySelectorAll('.leaflet-doubt-pane path')].length"
TILE = """([la, lo]) => { const m = sfcT.mapNow, z = m.getZoom(), n = 2 ** z, X = (lo + 180) / 360 * n, Y = (1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * n, t = Object.values(sfcT.relief._tiles).find(t => t.coords.z === z && t.coords.x === Math.floor(X) && t.coords.y === Math.floor(Y)); if (!t) return null; if (t.el.tagName !== 'CANVAS') return 'noaa';
  const c = t.el, d = c.getContext('2d').getImageData(Math.floor((X % 1) * c.width), Math.floor((Y % 1) * c.height), 1, 1).data; return [...d].slice(0, 3); }"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, mode="on", see=None, save=None):
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block")
            st = {"port": 0, "mode": "gray", "ov": "none", "cur": "off", "places": False, "spots": False, "buoys": False, "mpa": False, "btype": False, **(state or {})}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', '{int(FIX.timestamp() * 1000)}'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(st))}); }} }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(6000); pg.errs, pg.asked, pg.mode, pg.hold = [], [], mode, asyncio.Event(); pg.hold.set(); pg.listed = asyncio.Event(); [pg.hold.clear() for _ in "x" if mode == "late-list"]; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300])); await pg.clock.set_system_time(FIX)
            async def net(r):
                u = r.request.url
                if u.startswith(BASE):
                    if "/tiles/usgs/" in u:
                        pg.asked.append(u); await pg.hold.wait()
                        if pg.mode == "missing": return await r.fulfill(status=404, body="")
                        if pg.mode == "no-new" and "?" in u: return await r.abort()
                    if pg.mode == "late-list" and "data/usgs.json" in u: await pg.listed.wait()
                    if pg.mode == "no-list" and "data/usgs.json" in u: return await r.fulfill(status=404, body="")
                    return await r.continue_()
                if "/DEM_global_mosaic/ImageServer/exportImage" in u and "format=lerc" in u:
                    await pg.hold.wait(); w, h = map(int, urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["size"][0].split(",")); return await r.fulfill(body=lerc(w, h, -80), content_type="application/octet-stream", headers={"access-control-allow-origin": "*"})
                if "exportImage" in u: return await r.fulfill(body=RED, content_type="image/jpeg", headers={"access-control-allow-origin": "*"})
                await r.abort()
            await pg.route("**/*", net); await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700); return ctx, pg
        T = lambda pg, s: pg.evaluate(TEXT, s)
        async def see(pg, la, lo, z, ms=1500): await pg.evaluate("([a, o, z]) => { sfcT.mapNow.stop().setView([a, o], z, { animate: false }); }", [la, lo, z]); await pg.wait_for_timeout(ms)
        async def tap(pg, la, lo, ms=500): await pg.evaluate("([a, o]) => { sfcT.num.tap(a, o); }", [la, lo]); await pg.wait_for_timeout(ms); return await T(pg, "#rdDeep"), (await pg.evaluate("(document.querySelector('#rdDepth') || {}).innerText || ''")).replace("\n", " ")
        ft = lambda s: float((re.search(r"([\d,]+) ft", s) or [0, "nan"])[1].replace(",", "")); inn = lambda a, o, boxes: any(q[0] <= a <= q[2] and q[1] <= o <= q[3] for q in boxes)

        # ---------- one bottom at every zoom, from our own tiles ----------
        ctx, pg = await page(state={"cross": True})
        for n, at in (("Osborn's top", TOP), ("Osborn's slope", SLOPE), ("the 60 Mile", TEN), ("the 209", (33.0953, -117.8724))):
            r = {z: await pg.evaluate(AT, [*at, z]) for z in range(9, 17)}; w = {z: own(z, *at) for z in range(9, 15)}; check(f"every_zoom_reads_our_tiles {n}", all(v["own"] for v in r.values()) and all(abs(r[z]["ft"] - w[z]) < 1 for z in w), [r, w])
            check(f"closest_zooms_are_the_same_bottom {n}", all(abs(r[z]["ft"] - r[14]["ft"]) < max(4, .01 * r[14]["ft"]) for z in (15, 16)), r); check(f"and_so_is_farther_out {n}", all(abs(r[z]["ft"] - r[14]["ft"]) < .12 * r[14]["ft"] for z in (12, 13)), r)
        r = {z: await pg.evaluate(AT, [33.10, -118.60, z]) for z in (9, 12, 14, 16)}; check("noaas_everywhere_else", all(abs(v["ft"] - 65.6) < .1 for v in r.values()), r)
        q = [await pg.evaluate("([a, o, z]) => { const n = 2 ** z; return SFCDepth.tileUrl(z, Math.floor((o + 180) / 360 * n), Math.floor((1 - Math.asinh(Math.tan(a * Math.PI / 180)) / Math.PI) / 2 * n)); }", [*TOP, z]) for z in (9, 11, 13, 14)]; check("saving_for_the_boat_takes_them", all(re.search(rf"/tiles/usgs/{z}/\d+/\d+\.bin", u) for z, u in zip((9, 11, 13, 14), q)), q)

        # ---------- where a number comes from, and what stays uncertain ----------
        for n, at, yr in (("Osborn's top", TOP, "2010 to 2021"), ("Osborn's slope", SLOPE, "2010 to 2021"), ("the 60 Mile", TEN, "2006 to 2021")):
            await see(pg, *at, 13); hud = await T(pg, "#hud"); d = await tap(pg, *at); w = own(13, *at); check(f"a_tap_gives_the_sonars_depth {n}", abs(ft(d[0]) - w) <= 1 and abs(ft(d[1]) - w) <= 1 and f"ship sonar ({yr}), cleaned by us" in d[1], [d, w]); check(f"the_crosshair_too {n}", "uncertain" not in hud and re.search(r"\d", hud), hud); await pg.evaluate("document.querySelector('#readout .x').click()")
        await see(pg, 32.85, -117.60, 9, 1800); d = await tap(pg, 32.85, -117.60); check("a_wide_tiles_depth_away_from_the_banks_is_noaas", "NOAA depth survey" in d[1], d); await pg.evaluate("document.querySelector('#readout .x').click()")
        check("only_the_open_places_are_left", sorted(await pg.evaluate(BOXES)) == sorted(q["box"] for q in P["uncertain"]["places"]) and await pg.evaluate(STRIPES) == len(P["uncertain"]["places"]) == 8 + sum("shapes" in q for q in P["uncertain"]["places"]) + len(LEFT) >= 9, [len(await pg.evaluate(BOXES)), await pg.evaluate(STRIPES)])
        for q in LEFT:
            s, w, n, e = q["box"]; at = ((s + n) / 2, (w + e) / 2); await see(pg, *at, 14, 900); d = await tap(pg, *at); check(f"left_open {q['name']}", d[0] == "Depth uncertain" and not any(c.isdigit() for c in d[1]) and await pg.evaluate(LABS) >= 1, d); await pg.evaluate("document.querySelector('#readout .x').click()")
        await see(pg, 32.06, -118.25, 12, 1800); n = await pg.evaluate(LABS); check("the_words_dont_cover_the_bank", 1 <= n <= 4, n)
        CR = "() => Object.entries(sfcT.mapNow.attributionControl._attributions).filter(([k, n]) => n > 0 && /Ship sonar: NOAA NCEI archive, cleaned by us/.test(k)).length"
        r = [await pg.evaluate(CR)]; await see(pg, 32.85, -117.30, 13, 900); r.append(await pg.evaluate(CR)); await see(pg, *TOP, 11, 900); r.append(await pg.evaluate(CR)); check("credited_while_its_on_the_screen", r == [1, 0, 1], r)
        await pg.evaluate("sfcT.layers.S.spots = true, sfcT.layers.apply()"); await see(pg, 33.3596, -119.0431, 13); r = await pg.evaluate("[...document.querySelectorAll('.leaflet-container .lbl')].map(e => e.innerText).filter(t => /Osborn/.test(t))"); check("a_listed_depth_read_from_noaas_survey_stays_hidden", r and not any("fm" in t for t in r), r); check("no_page_errors", not pg.errs, pg.errs); await ctx.close()

        # inside a bank's frame, but not on its sonar
        ctx, pg = await page(); r = {}
        for want, at in PLAIN.items():
            await see(pg, *at, 13); d = await tap(pg, *at); r[want] = d[1]; await pg.evaluate("document.querySelector('#readout .x').click()")
        check("noaas_depths_inside_a_banks_frame_are_called_noaas", "NOAA depth survey" in r["n"] and "ship sonar" not in r["n"].lower(), r); check("depths_between_the_two_say_so", "estimated between ship sonar and NOAA’s survey" in r["b"], r)
        u = [await pg.evaluate("([a, o, z]) => { const n = 2 ** z; return SFCDepth.tileUrl(z, Math.floor((o + 180) / 360 * n), Math.floor((1 - Math.asinh(Math.tan(a * Math.PI / 180)) / Math.PI) / 2 * n)); }", [*at, z]) for at in (TOP, TEN) for z in range(9, 17)]; check("every_sonar_tile_is_asked_for_by_its_version", all(re.search(r"\.bin\?v=\d+$", x) for x in u), u)
        await pg.evaluate("sfcT.layers.S.high = true, sfcT.layers.apply()"); await see(pg, *TOP, 12, 2500); n = await pg.evaluate("() => { const e = [...document.querySelectorAll('.hs')]; e.length && e[0].closest('.leaflet-marker-icon').click(); return e.length; }"); await pg.wait_for_timeout(500); note = await pg.evaluate("document.querySelector('#readout').textContent"); check("a_high_spot_says_what_found_it", n > 0 and re.search("Found in (ship sonar|depths estimated between ship sonar)", note), [n, note]); check("no_page_errors_words", not pg.errs, pg.errs); await ctx.close()

        # ---------- the pictures ----------
        for tone, z in (("sharp", 10), ("sharp", 12), ("color", 11), ("color", 13), ("color", 15)):
            ctx, pg = await page(state={"tone": tone}); await see(pg, *TOP, z, 2500); r = await pg.evaluate(TILE, [*TOP]); check(f"osborn_is_drawn_from_the_sonar {tone} z{z}", isinstance(r, list) and abs(r[0] - 200) > 40 and (tone == "color" or r[0] == r[1] == r[2]), r)
            await see(pg, 33.10, -118.60, z, 1500); r = await pg.evaluate(TILE, [33.10, -118.60]); check(f"noaas_picture_elsewhere {tone} z{z}", r == "noaa", r); check(f"no_page_errors {tone} z{z}", not pg.errs, pg.errs); await ctx.close()

        # ---------- while it loads, and when it isn't there ----------
        ctx, pg = await page(); pg.hold.clear(); await see(pg, *TOP, 13, 400); d = await tap(pg, *TOP, 300); check("no_rough_number_while_it_loads", d[0] == "Depth uncertain", d); pg.hold.set(); await pg.wait_for_timeout(1500); d = await T(pg, "#rdDeep"); check("then_the_sonars", abs(ft(d) - own(13, *TOP)) <= 1, d); await ctx.close()
        ctx, pg = await page(mode="missing"); await see(pg, *TOP, 13, 1800); d = await tap(pg, *TOP); r = await pg.evaluate(BOXES); check("missing_files_bring_the_marks_back", d[0] == "Depth uncertain" and not NOAAS.search(d[1]) and all(q in r for q in WRONG if q[0] > 33.33 and q[1] > -119.10) and await pg.evaluate(STRIPES) == len(r), [d, r])
        pg.mode = "on"; pg.asked[:] = []; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(3500); d = await T(pg, "#rdDeep"); r = await pg.evaluate(BOXES); check("signal_back_the_sonar_comes_by_itself", abs(ft(d) - own(13, *TOP)) <= 1 and not any(q in r for q in WRONG), [d, r]); check("no_page_errors_missing", not pg.errs, pg.errs); await ctx.close()
        # (the coast's rough picture, tiles/usgs/preview1, is another layer: the map asks for it whenever a close-up takes over 0.75 seconds, as on a slow machine)
        sonar = lambda: [u for u in pg.asked if "/preview1/" not in u]
        ctx, pg = await page(mode="missing"); await see(pg, *TOP, 13, 1800); pg.asked[:] = []; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(1500); check("a_dead_signal_costs_one_request", len(sonar()) == 1, pg.asked)
        first = sonar()[0]; pg.asked[:] = []; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(1500); check("and_the_next_try_asks_for_another_tile", len(sonar()) == 1 and sonar()[0] != first, [first, pg.asked]); await ctx.close()
        ctx, pg = await page(mode="no-list"); await see(pg, *TOP, 13, 1800); d = await tap(pg, *TOP); r = await pg.evaluate(BOXES); check("without_the_list_every_mark_stays", d[0] == "Depth uncertain" and all(q in r for q in WRONG), [d, r]); await see(pg, 33.10, -118.60, 12); d = await tap(pg, 33.10, -118.60); check("and_the_rest_of_the_map_works", d[0] == "Depth 66 ft", d); await ctx.close()
        # NOAA's answer still on the way when the list of our tiles comes in: never shown as the sonar's, on the card or for a catch (which asks for the wide tile)
        for z in (13, 9):
            ctx, pg = await page(mode="late-list"); at = TOP; await see(pg, *at, z, 300); await pg.evaluate("([a, o, z]) => { window.__got = " + AT.replace("await D.get(z, x, y)", "await D.get(z, x, y)") + "; window.__was = __got([a, o, z]); }", [*at, z]); await tap(pg, *at, 100)
            pg.listed.set(); [await pg.wait_for_timeout(100) for _ in range(100) if not await pg.evaluate("SFCDepth.banks().length")]; listed = await pg.evaluate("SFCDepth.banks().length"); pg.hold.set(); r = await pg.evaluate("__was"); await pg.wait_for_timeout(1200); d = await T(pg, "#rdDeep"); check(f"a_late_answer_of_noaas_is_never_the_sonars z{z}", listed and r["own"] and abs(r["ft"] - own(z, *at)) <= 1 and abs(ft(d) - own(z, *at)) <= 1, [listed, r, d, own(z, *at)]); await ctx.close()
        # an older saved copy of a close-up that now holds sonar: its number was NOAA's and USGS's, so it isn't shown
        ctx, pg = await page(); rows = json.load(open(os.path.join(ROOT, "web", "data", "usgs.json")))["tiles"]; sq = [(r[0], r[1]) for r in rows if len(r) > 4 and r[4] == 3]; mid = lambda x, y: (math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + .5) / 2 ** 14)))), (x + .5) / 2 ** 14 * 360 - 180); at = next(((x, y) for x, y in sq if inn(*mid(x, y), WRONG) and not inn(*mid(x, y), [q["box"] for q in P["uncertain"]["places"]])), None); check("a_close_up_at_osborn_holds_sonar", at is not None, len(sq))
        if at:
            flat = np.zeros((258, 258), "<i2"); flat[0, 0] = -400; body = base64.b64encode(b"SFD1" + zlib.compress(flat.tobytes())).decode()   # 328 ft everywhere
            await pg.evaluate("async ([b, us]) => { const u8 = Uint8Array.from(atob(b), c => c.charCodeAt(0)), c = await caches.open('sfc-tiles2'); for (const u of us) await c.put(new URL(u, document.baseURI).href, new Response(u8)); }", [body, [f"tiles/usgs/14/{at[0]}/{at[1]}.bin?v=1"] + [f"tiles/usgs/15/{2 * at[0] + i}/{2 * at[1] + j}.bin?v=1" for i in (0, 1) for j in (0, 1)]]); pg.mode = "no-new"
            r = await pg.evaluate("async ([x, y]) => { const g = await SFCDepth.get(14, x, y); return [g[5000], SFCDepth.isOld(14, x, y), SFCDepth.DOUBT.length]; }", list(at)); check("the_newest_saved_copy_opens_as_it_was", r[0] == -400 and r[1], r)
            await see(pg, *mid(*at), 14, 1800); d = await tap(pg, *mid(*at)); check("but_gives_no_number_there", d[0] == "Depth uncertain" and "328" not in d[1], d); pg.mode = "on"; await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(3500); d = await T(pg, "#rdDeep"); check("until_the_new_one_comes", abs(ft(d) - own(14, *mid(*at))) <= 2, [d, own(14, *mid(*at))])
        check("no_page_errors_old_copy", not pg.errs, pg.errs); await ctx.close(); await b.close()
    print(f"{passes} passed"); print("FAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
