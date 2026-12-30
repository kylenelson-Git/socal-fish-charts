"""Where the map opens (spec: "Tester fixes 2", point 2; approved by Kyle Dec 15): on the home port, with the harbor in view. A shared link, a chosen
spot or the angler's last view in the same visit still wins. Before a port is picked the map starts where it always has.
    python3 tools/run_gate.py --only test_map_start.py"""
import asyncio, base64, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('START_SHOTS', '/tmp/start-shots'); os.makedirs(OUT, exist_ok=True)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700]}", flush=True)
MAP = "document.querySelector('#mapTile').click()"
VIEW = "(() => { const c = sfcT.map.getCenter(); return { lat: +c.lat.toFixed(4), lon: +c.lng.toFixed(4), z: sfcT.map.getZoom() }; })()"
# the harbor on the screen, clear of the bars at the top and bottom and the buttons at the right
SPOT = """(async () => { const p = (await (await fetch('data/spots.json')).json()).ports[sfcT.S.port], q = sfcT.map.latLngToContainerPoint([p.lat, p.lon]), m = document.querySelector('#map').getBoundingClientRect(), x = q.x + m.left, y = q.y + m.top;
  const r = s => { const e = document.querySelector(s), b = e && !e.hidden && e.getBoundingClientRect(); return b && b.height ? b : null; }, hit = s => { const b = r(s); return !!b && x > b.left && x < b.right && y > b.top && y < b.bottom; };
  return { port: p.n, x: Math.round(x), y: Math.round(y), inside: x > 8 && x < innerWidth - 8 && y > m.top + 8 && y < innerHeight - 60, covered: ['#top', '#modes', '#legend', '#tools', '#botBar', '#tempBar'].filter(hit) }; })()"""
near = lambda a, b: abs(a["lat"] - b["lat"]) < .01 and abs(a["lon"] - b["lon"]) < .01 and a["z"] == b["z"]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(port=2, picked=True, path="index.html", vp=(390, 844), ctx=None):
            if ctx is None:
                ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
                await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); " + ("localStorage.setItem('sfc.portSet', '1'); " if picked else "")
                    + "if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": port} if picked else {})) + ");")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await go(pg, path); return ctx, pg, errs
        async def go(pg, path=None):
            if path is None: await pg.reload()
            else: await pg.goto(BASE + path)
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
        async def drag(pg): await pg.evaluate("void sfcT.map.panBy([-140, 90], { animate: false })"); await pg.wait_for_timeout(200)

        # every harbor, on a regular and a small phone
        async def harbors(w, h):
            ctx, pg, errs = await phone(vp=(w, h)); n = await pg.evaluate("document.querySelectorAll('#port option').length"); bad = []; await ctx.close()
            for i in range(n):
                ctx, pg, e = await phone(i, vp=(w, h)); await pg.evaluate(MAP); await pg.wait_for_timeout(300); r = await pg.evaluate(SPOT); errs += e
                if not r["inside"] or r["covered"]: bad.append(r)
                if i in (4, 12): await pg.screenshot(path=f"{OUT}/port{i}-{w}.png")
                await ctx.close()
            check(f"{w}x{h}: the_map_opens_with_the_harbor_in_view_for_each_of_the_{n}_harbors", n == 13 and not bad, bad); check(f"{w}x{h}: no_page_errors", not errs, errs)
        await asyncio.gather(harbors(390, 844), harbors(320, 640))

        # the first open: the map waits where it always started, then goes to the port that's picked (also the one that was the silent default)
        for i in (4, 0):
            ctx, pg, errs = await phone(picked=False); v0 = await pg.evaluate(VIEW)
            check(f"before_a_port_is_picked_{i}: it_starts_where_it_always_has", near(v0, {"lat": 33.22, "lon": -117.78, "z": 9}), v0)
            await pg.click(f"#ports [data-i='{i}']"); await pg.wait_for_timeout(500); await pg.evaluate(MAP); await pg.wait_for_timeout(300); r = await pg.evaluate(SPOT); v = await pg.evaluate(VIEW)
            check(f"picking_port_{i}_on_the_first_open_takes_the_map_there", r["inside"] and not r["covered"] and not near(v, v0), (r, v)); await ctx.close()

        # another home port: the map follows until the angler has looked somewhere
        ctx, pg, errs = await phone(2); await pg.evaluate("(() => { const s = document.querySelector('#port'); s.value = '4'; s.dispatchEvent(new Event('change')); })()"); await pg.wait_for_timeout(300)
        r = await pg.evaluate(SPOT); check("a_new_home_port_moves_a_map_nobody_has_moved", r["port"] == "Santa Barbara" and r["inside"], r)
        await pg.evaluate(MAP); await drag(pg); mine = await pg.evaluate(VIEW)
        await pg.evaluate("(() => { const s = document.querySelector('#port'); s.value = '2'; s.dispatchEvent(new Event('change')); })()"); await pg.wait_for_timeout(300)
        v = await pg.evaluate(VIEW); check("a_new_home_port_leaves_the_anglers_own_view_alone", near(v, mine), (v, mine))
        # Home and back, a turn of the phone, and the reload an update makes, are all the same visit
        await pg.evaluate("document.querySelector('#brandHome').click()"); await pg.wait_for_timeout(300); await pg.evaluate(MAP); await pg.wait_for_timeout(300)
        v = await pg.evaluate(VIEW); check("home_and_back_keeps_the_view", near(v, mine), (v, mine))
        await go(pg); v = await pg.evaluate(VIEW); check("a_reload_in_the_same_visit_keeps_the_view", near(v, mine), (v, mine))
        # opened again later (a new visit): the home port
        c2, pg2, _ = await phone(ctx=ctx); r = await pg2.evaluate(SPOT); v = await pg2.evaluate(VIEW); check("the_next_visit_opens_on_the_home_port", r["port"] == "Mission Bay" and r["inside"] and not near(v, mine), (r, v))
        # a saved view that can't be read counts as none
        for junk in ("nope", "[1]", "[999, 5, 9]", "[33, null, 9]", "{}"):
            await pg2.evaluate("j => sessionStorage.setItem('sfc.view', j)", junk); await go(pg2); r = await pg2.evaluate(SPOT)
            if not (r["port"] == "Mission Bay" and r["inside"]): check("a_view_that_cant_be_read_is_ignored", False, (junk, r)); break
        else: check("a_view_that_cant_be_read_is_ignored", True)
        await ctx.close()
        # turning the phone isn't looking somewhere: a port picked after it still moves the map
        ctx, pg, errs = await phone(2); await pg.set_viewport_size({"width": 844, "height": 390}); await pg.wait_for_timeout(400); await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(400)
        await pg.evaluate("(() => { const s = document.querySelector('#port'); s.value = '4'; s.dispatchEvent(new Event('change')); })()"); await pg.wait_for_timeout(300)
        r = await pg.evaluate(SPOT); check("turning_the_phone_doesnt_count_as_looking_somewhere", r["port"] == "Santa Barbara" and r["inside"], r); await ctx.close()

        # Satellite's own zoom isn't looking somewhere either
        ctx, pg, errs = await phone(2); await pg.evaluate("document.querySelector('#modes [data-mode=sat]').click()"); await pg.wait_for_timeout(900)
        await pg.evaluate("(() => { const s = document.querySelector('#port'); s.value = '4'; s.dispatchEvent(new Event('change')); })()"); await pg.wait_for_timeout(500)
        r = await pg.evaluate(SPOT); z = await pg.evaluate("sfcT.map.getZoom()"); check("the_satellite_zoom_doesnt_count_as_looking_somewhere", r["port"] == "Santa Barbara" and r["inside"] and z == 10, (r, z)); await ctx.close()

        ctx, pg, errs = await phone(2); await pg.evaluate("(() => { document.querySelector('#modes [data-mode=sat]').click(); setTimeout(() => { const s = document.querySelector('#port'); s.value = '4'; s.dispatchEvent(new Event('change')); }, 100); })()"); await pg.wait_for_timeout(1200)
        r = await pg.evaluate(SPOT); check("a_port_picked_during_that_zoom_isnt_lost", r["port"] == "Santa Barbara" and r["inside"], r); await ctx.close()

        # a shared link wins
        code = base64.urlsafe_b64encode(json.dumps({"s": [["Made up A", 33.95, -119.3, "pin"], ["Made up B", 33.99, -119.2, "pin"]]}).encode()).decode().rstrip("=")
        ctx, pg, errs = await phone(2, path=f"index.html#spots={code}"); await pg.wait_for_timeout(600)
        r = await pg.evaluate("(() => { const b = sfcT.map.getBounds(); return { a: b.contains([33.95, -119.3]) && b.contains([33.99, -119.2]), v: %s }; })()" % VIEW)
        check("a_shared_spot_link_still_opens_on_its_spots", r["a"], r); await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); return 1 if fails else 0
sys.exit(asyncio.run(main()))
