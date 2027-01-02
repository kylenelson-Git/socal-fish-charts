"""Service-worker test (website): the last good copy of the data is served and marked when the network fails or the server
hiccups (so ↻ Refresh says "no connection" instead of "up to date"), a server error never replaces the good copy, and the old
PNG relief tiles are cleared when the new worker takes over.

    python3 -m http.server 8796 -d web &   then   python3 tools/test_sw_offline.py http://127.0.0.1:8796/
"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
RELIEF_PNG = "https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic_hillshade/ImageServer/exportImage?bbox=1&format=png&f=image"
CHART_PNG = "https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/MapServer/exts/MaritimeChartService/MapServer/export?bbox=1&format=png&f=image"

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        # an old PNG relief tile and a chart tile in the tile cache, as an older version would have left them
        await pg.evaluate(f"""async () => {{ const c = await caches.open('sfc-tiles2');
            await c.put('{RELIEF_PNG}', new Response('old relief', {{ headers: {{ 'Content-Type': 'image/png' }} }}));
            await c.put('{CHART_PNG}', new Response('chart', {{ headers: {{ 'Content-Type': 'image/png' }} }})); }}""")
        # the site registers its worker only over https; register it here the same way
        await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready)")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.wait_for_timeout(1500)
        check("worker_in_control", await pg.evaluate("!!navigator.serviceWorker.controller"))
        left = await pg.evaluate("caches.open('sfc-tiles2').then(c => c.keys()).then(ks => ks.map(r => r.url))")
        check("old_png_relief_cleared", RELIEF_PNG not in left and CHART_PNG in left, left)
        probe = "fetch('data/app.json', { cache: 'no-cache' }).then(async r => ({ status: r.status, saved: r.headers.get('X-SFC-Saved'), built: (await r.json()).built }))"
        live = await pg.evaluate(probe); out["online"] = live
        check("online_is_fresh", live["status"] == 200 and live["saved"] is None and live["built"], live)

        async def down(route): await route.abort("internetdisconnected")
        await ctx.route("**/data/app.json*", down)
        off = await pg.evaluate(probe); out["no_signal"] = off
        check("no_signal_serves_marked_copy", off["status"] == 200 and off["saved"] == "1" and off["built"] == live["built"], off)
        await ctx.unroute("**/data/app.json*", down)

        async def broken(route): await route.fulfill(status=500, body="server error")
        await ctx.route("**/data/app.json*", broken)
        err = await pg.evaluate(probe); out["server_error"] = err
        check("server_error_serves_marked_copy", err["status"] == 200 and err["saved"] == "1", err)
        await ctx.unroute("**/data/app.json*", broken)
        again = await pg.evaluate(probe)
        check("good_copy_not_replaced", again["status"] == 200 and again["saved"] is None, again)

        # Use separate data URLs outside the installed files and the map's own requests.
        # A valid empty list means "checked, none". A bare object carries no answer.
        read = """async url => {
            let r;
            try { r = await fetch(url, {cache: 'no-cache'}); }
            catch (e) { if (e instanceof TypeError) return null; throw e; }
            return [r.status, r.headers.get('X-SFC-Saved'), await r.json()];
        }"""
        stored = """async ([url, expected]) => {
            const r = await (await caches.open('sfc-data')).match(url);
            return !!r && JSON.stringify(await r.json()) === JSON.stringify(expected);
        }"""
        async def empty(route): await route.fulfill(status=200, content_type="application/json", body=" { } ")
        cases = {"no_copy": None, "populated": {"items": [1]}, "empty_list": [], "empty_items": {"items": []}}
        for i, (name, value) in enumerate(cases.items()):
            url = BASE + f"data/fine/baja-900-{i}.json"
            if value is not None:
                async def good(route): await route.fulfill(status=200, json=value)
                await ctx.route(url, good)
                fresh = await pg.evaluate(read, url)
                check(f"{name}_is_fresh", fresh == [200, None, value], fresh)
                await ctx.unroute(url, good)
                if fresh == [200, None, value]:
                    await pg.wait_for_function(stored, arg=[url, value], timeout=10000)

            await ctx.route(url, empty)
            result = await pg.evaluate(read, url)
            await ctx.unroute(url, empty)
            expected = None if value is None else [200, "1", value]
            check(f"empty_object_{name}_uses_only_saved_data", result == expected, result)
            await ctx.route(url, down)
            offline = await pg.evaluate(read, url)
            await ctx.unroute(url, down)
            check(f"empty_object_{name}_never_replaces_cache", offline == expected, offline)

        # ↻ Refresh while the data host is unreachable (the phone still thinks it's online)
        await ctx.route("**/data/app.json*", down)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(500)
        await pg.click("#p-today [data-refresh]")
        t = ""
        for _ in range(80):
            t = await pg.text_content("#toast") or ""
            if "reach the server" in t or "Up to date" in t or "Updated" in t: break
            await pg.wait_for_timeout(250)
        out["refresh_toast"] = t
        check("refresh_no_signal_honest", "reach the server" in t, t)
        await ctx.unroute("**/data/app.json*", down)
        check("no_page_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1))
    print("FAILED:" if fails else "ALL PASS", fails)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
