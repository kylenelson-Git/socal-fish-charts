"""v0.6.2 phone test: feedback form (Web3Forms send, offline queue then auto-send, share-menu fallback with no key),
↻ Refresh, and catch logging with tide + moon when the tide server can't be reached (offshore, no signal)."""
import asyncio, json, re, sys, time, datetime as dt
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8792/"
OUT = "/tmp/v062"
def la_begin(days_back):
    d = dt.datetime.now(dt.timezone(dt.timedelta(hours=-8))) - dt.timedelta(days=days_back)
    return d.strftime("%Y%m%d")
async def run():
    out, posts = {}, []
    now_ms = int(time.time() * 1000); H = 3600_000
    # a saved La Jolla tide table from 3 days ago that still covers now (what tidePrefetch leaves behind)
    seed = [[now_ms - 26 * H, 4.8, 1], [now_ms - 20 * H, 0.9, 0], [now_ms - 14 * H, 5.0, 1], [now_ms - 8 * H, 0.2, 0],
            [now_ms - 2 * H, 1.1, 0], [now_ms + 4 * H, 5.6, 1], [now_ms + 10 * H, 0.4, 0], [now_ms + 16 * H, 4.9, 1]]
    seed[4] = [now_ms - 2 * H, 0.3, 0]; seed[3] = [now_ms - 8 * H, 4.7, 1]   # keep highs and lows alternating
    init = f"localStorage.setItem('sfc.tg.9410230.{la_begin(3)}', {json.dumps(json.dumps(seed))}); localStorage.setItem('sfc.ver', '\"0.6.1\"');"
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def ctx_page(key):
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                      geolocation={"latitude": 32.835, "longitude": -117.29, "accuracy": 6}, permissions=["geolocation"],
                                      timezone_id="America/Los_Angeles")
            await ctx.add_init_script(init)
            pg = await ctx.new_page(); pg.set_default_timeout(15000); errs = []
            pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
            pg.on("console", lambda m: errs.append(m.type + ": " + m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
            if key is not None:
                src = re.sub(r"feedbackKey: '[^']*',", f"feedbackKey: '{key}',", open("web/app.js").read(), count=1); assert key in src
                await pg.route("**/app.js", lambda r: r.fulfill(body=src, content_type="application/javascript"))
            await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.abort())   # no signal for tides
            return ctx, pg, errs
        # ---------- 1. with a key: send, then offline queue + auto-send ----------
        ctx, pg, errs = await ctx_page("TESTKEY")
        mode = {"fail": False}
        async def w3f(route):
            if mode["fail"]: await route.abort(); return
            posts.append(json.loads(route.request.post_data or "{}"))
            await route.fulfill(status=200, content_type="application/json", body='{"success":true,"message":"Email sent"}',
                                headers={"Access-Control-Allow-Origin": "*"})
        await pg.route("https://api.web3forms.com/**", w3f)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=45000); await pg.wait_for_timeout(4500)
        out["whats_new"] = await pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent")
        await pg.screenshot(path=f"{OUT}/1_header.png", clip={"x": 0, "y": 0, "width": 390, "height": 120})
        out["stamp_overflow"] = await pg.evaluate("(() => { const s = document.querySelector('#stamp'); return s.scrollWidth > s.clientWidth + 1; })()")
        await pg.click("#btnLayers"); await pg.click("#optPanel .beta"); await pg.wait_for_timeout(300)
        out["sheet_open"] = await pg.evaluate("!document.querySelector('#fbForm').hidden")
        await pg.click("#fbKind [data-k=idea]"); await pg.fill("#fbText", "Add a button to share a catch with the crew")
        await pg.fill("#fbWho", "kyle@example.com")
        out["info"] = await pg.text_content("#fbInfo")
        await pg.screenshot(path=f"{OUT}/2_feedback.png")
        await pg.click("#fbSend"); await pg.wait_for_timeout(1200)
        out["toast_sent"] = await pg.text_content("#toast"); out["sheet_closed"] = await pg.evaluate("document.querySelector('#fbForm').hidden")
        out["post1"] = posts[-1] if posts else None
        # offline: no signal -> saved, then sent by itself when back online
        mode["fail"] = True; await ctx.set_offline(True)
        await pg.click("#btnLayers"); await pg.click("#optPanel .beta"); await pg.fill("#fbText", "Map froze near the 182"); await pg.click("#fbSend"); await pg.wait_for_timeout(800)
        out["toast_offline"] = await pg.text_content("#toast")
        out["queued"] = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.fbQueue') || '[]').length")
        mode["fail"] = False; n_before = len(posts); await ctx.set_offline(False)
        await pg.evaluate("window.dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(5000)
        out["flushed"] = {"posts_added": len(posts) - n_before, "queue_left": await pg.evaluate("localStorage.getItem('sfc.fbQueue')"),
                          "msg": posts[-1].get("message") if len(posts) > n_before else None, "toast": await pg.text_content("#toast")}
        # ---------- 2. refresh ----------
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(600)
        await pg.screenshot(path=f"{OUT}/3_today_head.png", clip={"x": 0, "y": 300, "width": 390, "height": 300})
        await pg.click("#p-today .refresh"); await pg.wait_for_timeout(300)
        out["refresh_spinning"] = await pg.evaluate("document.querySelector('#p-today .refresh').classList.contains('spin')")
        await pg.wait_for_timeout(9000)
        out["refresh_toast"] = await pg.text_content("#toast")
        out["refresh_done"] = not await pg.evaluate("document.querySelector('#p-today .refresh').classList.contains('spin')")
        # ---------- 3. catch with no tide signal ----------
        await pg.click("#sheetClose") if await pg.is_visible("#sheetClose") else None
        await pg.click("#btnCatch"); await pg.wait_for_timeout(4000)
        out["catch_cond"] = await pg.evaluate("[...document.querySelectorAll('#lfCond dt')].map(dt => dt.textContent + ': ' + dt.nextElementSibling.textContent)")
        await pg.screenshot(path=f"{OUT}/4_catch_form.png")
        await pg.click("#lfSpecies button >> nth=0"); await pg.click("#lfSave"); await pg.wait_for_timeout(1500)
        await pg.evaluate("document.querySelector('.tabs [data-tab=log]').click()"); await pg.wait_for_timeout(800)
        out["log_line"] = await pg.evaluate("(document.querySelector('#p-log .le small') || {}).textContent")
        out["errors_with_key"] = errs[:8]
        await ctx.close()
        # ---------- 4. no key: share menu ----------
        ctx, pg, errs = await ctx_page("")   # no key: the share menu (the shipped app has a key since Dec 14)
        await pg.add_init_script("window.__shared = null; navigator.share = d => { window.__shared = d; return Promise.resolve(); };")
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=45000); await pg.wait_for_timeout(3500)
        await pg.click("#btnLayers"); await pg.click("#btnSet"); await pg.wait_for_timeout(300); await pg.click(":is(#setCard, #hset) [data-fb]:visible"); await pg.wait_for_timeout(300)
        out["info_nokey"] = await pg.text_content("#fbInfo")
        await pg.fill("#fbText", "Tide was wrong at Oceanside"); await pg.click("#fbSend"); await pg.wait_for_timeout(600)
        out["shared"] = await pg.evaluate("window.__shared"); out["closed_after_share"] = await pg.evaluate("document.querySelector('#fbForm').hidden")
        out["errors_nokey"] = errs[:8]
        await ctx.close(); await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
asyncio.run(run())
