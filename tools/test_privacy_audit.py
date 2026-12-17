"""Privacy audit: use the app like a secretive fisherman and record every request it makes.
Saves a mark and logs a catch at a "secret" GPS spot, taps the map (with NOAA's depth tiles failing, the old exact-point
fallback path), shares one spot and then all spots, sends feedback, refreshes, and saves offline maps.
Then checks that no request URL or body anywhere carries the secret coordinates, that nothing is sent to a single-point
lookup, and that share links keep the spots after the # (never sent to a server). Lists every host contacted."""
import asyncio, json, re, sys, urllib.parse
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8793/"
SECRET = (32.86123, -117.31456)            # where the GPS says we are: the mark and the catch go here
NEEDLES = ["32.861", "32.8612", "117.314", "117.3145", "-117.31", "32.86,", "3286123", "11731456"]
async def run():
    reqs, out = [], {}
    async with async_playwright() as p:
        fix = {"latitude": SECRET[0], "longitude": SECRET[1], "accuracy": 5}
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                  geolocation=fix, permissions=["geolocation"],
                                  timezone_id="America/Los_Angeles")
        src = re.sub(r"feedbackKey: '[^']*',", "feedbackKey: 'TESTKEY',", open("web/app.js").read(), count=1)
        await ctx.add_init_script("window.__shares = []; navigator.share = d => { window.__shares.push(d); return Promise.resolve(); };")
        # The map watches the browser's fixed location. Each editor also needs a fresh one-shot sample.
        await ctx.add_init_script("navigator.geolocation.getCurrentPosition = ok => setTimeout(() => "
                                  "ok({coords: " + json.dumps(fix) + ", timestamp: Date.now()}), 0);")
        pg = await ctx.new_page(); pg.set_default_timeout(20000)
        await pg.route("**/app.js", lambda r: r.fulfill(body=src, content_type="application/javascript"))
        await pg.route("https://api.web3forms.com/**", lambda r: r.fulfill(status=200, content_type="application/json", body='{"success":true}', headers={"Access-Control-Allow-Origin": "*"}))
        blocked = {"dem": False}
        async def dem(route):
            if blocked["dem"]: await route.abort()
            else: await route.continue_()
        await pg.route("https://gis.ngdc.noaa.gov/**", dem)
        pg.on("request", lambda r: reqs.append({"url": r.url, "method": r.method, "body": r.post_data or ""}))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=45000); await pg.wait_for_timeout(4000)
        await pg.evaluate("document.querySelector('#toast').hidden = true")
        # 1. go to the secret spot (GPS) and save a mark there
        await pg.click("#btnLocate"); await pg.wait_for_timeout(2500)
        await pg.click("#btnSpot")
        await pg.locator("#sfPos").filter(has_text="your GPS position").wait_for()
        out["mark_form_pos"] = await pg.text_content("#sfPos")
        await pg.fill("#sfName", "Secret hole"); await pg.click("#sfSave")
        await pg.wait_for_selector("#spotForm", state="hidden")
        # 2. log a catch there
        await pg.click("#btnCatch")
        await pg.locator("#lfPos").filter(has_text="your GPS position").wait_for()
        await pg.click("#lfSpecies button >> nth=0"); await pg.click("#lfSave")
        await pg.wait_for_selector("#logForm", state="hidden")
        # 3. tap the map near the spot with NOAA's depth tiles failing (the old exact-point fallback)
        blocked["dem"] = True; await pg.evaluate("document.querySelector('#toast').hidden = true")
        await pg.mouse.click(195, 470); await pg.wait_for_timeout(4000)
        out["tap_depth_text"] = await pg.evaluate("(document.querySelector('#rdDepth') || {}).textContent")
        await pg.keyboard.press("Escape"); blocked["dem"] = False
        # 4. share one spot, then all spots (two taps)
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(600)
        await pg.click("#p-marks [data-share='0']"); await pg.wait_for_timeout(500)
        await pg.click("#mineShare"); await pg.wait_for_timeout(400)
        out["share_all_after_one_tap"] = await pg.evaluate("window.__shares.length")
        out["share_all_button"] = await pg.text_content("#mineShare")
        await pg.click("#mineShare"); await pg.wait_for_timeout(400)
        out["shares"] = await pg.evaluate("window.__shares.map(s => ({url_before_hash: s.url.split('#')[0], has_hash: s.url.includes('#spots='), text: s.text}))")
        # 5. feedback, 6. refresh, 7. save offline maps of the area on screen
        await pg.click("#top button.beta"); await pg.fill("#fbText", "Love it. Found fish at my secret hole"); await pg.click("#fbSend"); await pg.wait_for_timeout(1500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(400); await pg.click("#p-today .refresh"); await pg.wait_for_timeout(6000)
        out["catches_saved"] = await pg.evaluate("new Promise(r => { const q = indexedDB.open('sfc'); q.onsuccess = () => { try { const db = q.result, t = db.transaction(db.objectStoreNames[0]).objectStore(db.objectStoreNames[0]).count(); t.onsuccess = () => r(t.result); } catch (e) { r('?'); } }; q.onerror = () => r('?'); })")
        out["marks_saved"] = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').length")
        await ctx.close(); await b.close()
    hosts = {}
    leaks, point_lookups = [], []
    for r in reqs:
        u = urllib.parse.unquote(r["url"]); h = urllib.parse.urlsplit(r["url"]).hostname
        hosts[h] = hosts.get(h, 0) + 1
        blob = u + " " + r["body"]
        if any(n in blob for n in NEEDLES): leaks.append({"url": u[:220], "body": r["body"][:300]})
        if re.search(r"identify|geometryType=esriGeometryPoint|getSamples", u): point_lookups.append(u[:200])
    out["requests"] = len(reqs); out["hosts"] = hosts; out["point_lookups"] = point_lookups; out["LEAKS"] = leaks
    out["feedback_bodies"] = [r["body"] for r in reqs if "web3forms" in r["url"]]
    print(json.dumps(out, indent=1, ensure_ascii=False))
    ok = out["catches_saved"] == out["marks_saved"] == 1 and not leaks and not point_lookups and all(s["has_hash"] and "spots=" not in s["url_before_hash"] for s in out["shares"]) and out["share_all_after_one_tap"] == 1
    print("PRIVACY AUDIT:", "PASS" if ok else "FAIL")
    return ok
sys.exit(0 if asyncio.run(run()) else 1)   # v0.18.4: it used to print FAIL and still exit 0, so nothing that ran it could tell
