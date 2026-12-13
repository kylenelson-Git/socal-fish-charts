"""v0.6.3 phone test: "What you saw" on a catch, a conditions-only report (from the form and from a tapped point),
"the app vs what you saw", two-tap CSV with the seen columns, and catch-log privacy: no request carries the catch spot,
and a catch logged before the day's tide tables are saved asks NOAA for every station, not just the nearest."""
import asyncio, json, re, sys, urllib.parse
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8794/"
SECRET = (32.86123, -117.31456)
NEEDLES = ["32.861", "117.314", "-117.31", "3286123", "11731456"]
async def run():
    out, reqs = {}, []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, accept_downloads=True,
                                  geolocation={"latitude": SECRET[0], "longitude": SECRET[1], "accuracy": 5}, permissions=["geolocation"], timezone_id="America/Los_Angeles")
        pg = await ctx.new_page(); pg.set_default_timeout(20000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.type + ": " + m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        pg.on("request", lambda r: reqs.append({"url": r.url, "body": r.post_data or "", "t": asyncio.get_event_loop().time()}))
        async def tides(route):   # answer like NOAA, for any station: a simple 6-hour hi/lo table
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(route.request.url).query); bd = q.get("begin_date", ["20261204"])[0]
            import datetime as dt
            t0 = dt.datetime.strptime(bd, "%Y%m%d"); preds = []
            for k in range(17): t = t0 + dt.timedelta(hours=6.2 * k); preds.append({"t": t.strftime("%Y-%m-%d %H:%M"), "v": "5.1" if k % 2 else "0.4", "type": "H" if k % 2 else "L"})
            await route.fulfill(status=200, content_type="application/json", body=json.dumps({"predictions": preds}), headers={"Access-Control-Allow-Origin": "*"})
        await pg.route("https://api.tidesandcurrents.noaa.gov/**", tides)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=45000); await pg.wait_for_timeout(2500)
        await pg.evaluate("document.querySelector('#toast').hidden = true")
        # 1. a catch logged right away (before the 12-second tide save) with what you saw
        t_catch = asyncio.get_event_loop().time()
        await pg.click("#btnCatch"); await pg.wait_for_timeout(5000)
        tide_reqs = [r["url"] for r in reqs if "tidesandcurrents" in r["url"] and r["t"] >= t_catch]
        out["tide_stations_asked_during_catch"] = sorted({re.search(r"station=(\w+)", u).group(1) for u in tide_reqs if "time_zone=gmt" in u})
        await pg.click("#lfSpecies button >> nth=0")
        await pg.click("#lfSeenCur [data-v=downhill]"); await pg.click("#lfSeenStr [data-v=strong]"); await pg.fill("#lfSeenF", "66.4"); await pg.click("#lfSeenColor [data-v=green]")
        out["form_cond_current"] = await pg.evaluate("[...document.querySelectorAll('#lfCond dt')].filter(d => d.textContent === 'Current').map(d => d.nextElementSibling.textContent)[0] || null")
        await pg.screenshot(path="/tmp/v062/5_seen_form.png", full_page=False)
        await pg.click("#lfSave"); await pg.wait_for_timeout(1500); out["toast_catch"] = await pg.text_content("#toast")
        # 2. conditions only, from the form
        await pg.click("#btnCatch"); await pg.wait_for_timeout(3500)
        await pg.click("#lfSpecies [data-obs]"); out["obs_title"] = await pg.text_content("#lfTitle"); out["obs_save_label"] = await pg.text_content("#lfSave")
        out["obs_hides_count_size"] = await pg.evaluate("document.querySelector('#lfStep').closest('.lf-row').hidden && document.querySelector('#lfSize').closest('.lf-row').hidden && getComputedStyle(document.querySelector('#lfStep').closest('.lf-row')).display === 'none'")
        await pg.click("#lfSeenCur [data-v=uphill]"); await pg.click("#lfSave"); await pg.wait_for_timeout(1500); out["toast_obs"] = await pg.text_content("#toast")
        # 3. conditions only, from a tapped point
        await pg.evaluate("document.querySelector('#toast').hidden = true")
        await pg.mouse.click(150, 420); await pg.wait_for_timeout(2500)
        await pg.click("#rdMore"); await pg.click("#obsIt"); await pg.wait_for_timeout(3500); out["readout_obs_title"] = await pg.text_content("#lfTitle")
        await pg.click("#lfSeenCur [data-v=slack]"); await pg.click("#lfSave"); await pg.wait_for_timeout(1500)
        # 4. the log
        if await pg.query_selector("#hlog"):   # v0.33: the old catch log (its list, patterns and CSV) is Log book's Patterns tab until those slices are built
            await pg.evaluate("location.hash = 'log'"); await pg.wait_for_timeout(800)   # (Log book's own address: Home would first ask this new phone its harbor)
            await pg.click(".hlogtabs [data-lt=patterns]"); await pg.wait_for_timeout(1200)
        else: await pg.evaluate("document.querySelector('.tabs [data-tab=log]').click()"); await pg.wait_for_timeout(1200)
        out["stats"] = await pg.text_content("#logStats")
        out["app_vs_seen"] = await pg.evaluate("[...document.querySelectorAll('#logPatterns .patterns')].map(p => p.textContent.replace(/\\s+/g, ' ').trim()).filter(t => /app vs what you saw/.test(t))")
        out["list_lines"] = await pg.evaluate("[...document.querySelectorAll('#logList .le .t')].map(t => t.textContent.replace(/\\s+/g, ' ').trim())")
        out["markers"] = await pg.evaluate("[...document.querySelectorAll('.ck')].map(e => e.textContent)")
        await pg.click("#logList .le .lhead >> nth=-1"); await pg.wait_for_timeout(1500)   # oldest = the catch
        out["detail_you_saw"] = await pg.evaluate("[...document.querySelectorAll('.ldetail dt')].filter(d => d.textContent === 'You saw').map(d => d.nextElementSibling.textContent)")
        stored = await pg.evaluate("new Promise(r => { const q = indexedDB.open('sfc'); q.onsuccess = () => { const g = q.result.transaction('log').objectStore('log').getAll(); g.onsuccess = () => r(g.result.map(e => ({species: e.species, count: e.count, kept: e.kept, obs: !!e.obs, seen: e.seen || null}))); }; })")
        out["stored"] = stored
        # 5. CSV: two taps, seen columns
        n_before = len(reqs)
        await pg.click("#logCsv"); await pg.wait_for_timeout(300); out["csv_first_tap_label"] = await pg.text_content("#logCsv"); out["csv_first_tap_toast"] = await pg.text_content("#toast")
        async with pg.expect_download() as dl: await pg.click("#logCsv")
        csv = open(await (await dl.value).path()).read().splitlines()
        hdr = csv[0].split(","); out["csv_seen_cols"] = [h for h in hdr if h.startswith("seen_")]
        rows = [dict(zip(hdr, r.split(","))) for r in csv[1:]]
        out["csv_rows"] = [{k: r.get(k) for k in ("species", "count", "seen_current", "seen_strength", "seen_water_f", "seen_color")} for r in rows]
        out["requests_during_export"] = len(reqs) - n_before
        out["errors"] = errs[:6]
        await ctx.close(); await b.close()
    out["LEAKS"] = [urllib.parse.unquote(r["url"])[:200] for r in reqs if any(n in urllib.parse.unquote(r["url"]) + r["body"] for n in NEEDLES)]
    out["point_lookups"] = [r["url"][:150] for r in reqs if re.search(r"identify|esriGeometryPoint", r["url"])]
    print(json.dumps(out, indent=1, ensure_ascii=False))
asyncio.run(run())
