"""Tomorrow's plan and Save to Drive/Files (v0.6.8):
- plan for a chosen fish and for "Best bet": verdict, when (light, tides, moon), where (spots in range with reasons), the
  fisherman's own pattern once 3 catches are logged, spot buttons that show the place on the map, no requests carrying spots
- backup on a phone: the share menu (Save to Files / Drive) on a fresh tap, then "Last backup: today"
- backup reminder after 14 days, "Later" snoozes it; on a computer the backup downloads

    python3 -m http.server 8796 -d web &   then   python3 tools/test_plan_backup.py http://127.0.0.1:8796/
"""
import asyncio, hashlib, json, re, sys, tempfile, time
from pathlib import Path
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = Path("/tmp/plan_test"); SHOTS.mkdir(exist_ok=True)
NOAA_TIDES = Path(__file__).resolve().parent / "fixtures" / "noaa-tides"
SECRET = ("32.69", "-117.26")   # the seeded catches and mark: must never show up in a request

def catch(i, lat, lon, f, cur, rising):
    return {"id": f"c{i}", "v": 1, "t": f"2026-11-{10 + i:02d}T15:00:00Z", "lat": lat, "lon": lon, "species": "Calico bass", "count": 2, "kept": "released", "bait": "Swimbait",
            "cond": {"sst": {"f": f}, "cur": {"word": cur}, "tide": {"rising": rising, "ft": 3.1}, "sun": {"phase": "dawn"}, "moon": {"name": "Waxing", "lit": 40}}}

SEED = {"app": "socal-fish-charts", "v": 1, "exported": "2026-12-05T20:00:00Z",
        "marks": [{"name": "My kelp edge", "lat": 32.69123, "lon": -117.26789, "type": "kelp"}], "routes": [], "tracks": [],
        "log": [catch(1, 32.6912, -117.2671, 70.5, "Downhill", True), catch(2, 32.6915, -117.2675, 71.4, "Downhill", True), catch(3, 32.6909, -117.2669, 72.0, "Uphill", False),
                catch(4, 32.6918, -117.2680, 71.0, "Downhill", True)], "photos": {}}

async def run():
    out, fails, reqs = {}, [], []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    seed = Path(tempfile.mkdtemp()) / "seed.json"; seed.write_text(json.dumps(SEED))
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").is_file() else None, args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                  accept_downloads=True, timezone_id="America/Los_Angeles")
        async def tides(route):   # Dec 11, 2026: NOAA's real tide answers, saved once (tools/fixtures/noaa-tides), so the test gate needs no NOAA
            key = hashlib.sha1(route.request.url.encode()).hexdigest()[:16]; saved = NOAA_TIDES / f"{key}.json"
            if saved.is_file():
                await route.fulfill(status=200, body=saved.read_text(), headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}); return
            try:
                r = await route.fetch(); body = await r.text()   # none saved yet: the real answer (network needed), saved for next time
            except Exception:
                await route.abort(); return   # no network (the test gate) and none saved: NOAA is "down" for this station, as the app expects at times
            if r.status == 200 and '"predictions"' in body:
                NOAA_TIDES.mkdir(parents=True, exist_ok=True); saved.write_text(body); (NOAA_TIDES / f"{key}.url").write_text(route.request.url)
            await route.fulfill(response=r, body=body)
        await ctx.route("**/api.tidesandcurrents.noaa.gov/**", tides)
        await ctx.add_init_script("navigator.canShare = () => true; navigator.share = async d => { window.__shared = (d.files && d.files[0] && d.files[0].name) || d.text || 'x'; };")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text and "net::" not in m.text and "blocked by CORS policy" not in m.text else None)   # (an outside service answering badly is not this app's error: NOAA's tide service did on Dec 9)
        pg.on("request", lambda r: reqs.append(r.url + " " + (r.post_data or "")))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        await pg.evaluate("localStorage.setItem('sfc.bkNudge', String(Date.now()))")   # keep the reminder out of the way for now
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate("document.querySelector('#btnSet').click()"); await pg.wait_for_timeout(300)
        async with pg.expect_file_chooser() as fc: await pg.click("#setRestore")
        await (await fc.value).set_files(str(seed)); await pg.wait_for_timeout(2500)

        # plan for calico bass from the default harbor
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(500)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
        opts = await pg.eval_on_selector_all("#planFish option", "o => o.map(x => x.value)")
        check("fish_list", opts[0] == "best" and opts[1] == "Calico bass" and "Yellowtail" in opts, opts[:4])
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(300); await pg.select_option("#port2", label="Point Loma"); await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(300)   # (the list runs north to south since v0.18.2; the harbor is picked in Today)
        await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15")
        reqs.clear()
        await pg.click("#planGo"); await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(500)
        how = await pg.text_content(".planhow") if await pg.query_selector(".planhow") else ""
        check("plan says how to fish calico bass (v0.18.4)", "How to fish it" in how and "swimbait" in how.lower(), how[:120])
        plan = await pg.evaluate("""() => ({ title: document.querySelector('.plantitle').textContent, verdict: [...document.querySelectorAll('.planverdict')].map(v => v.className + ' | ' + v.textContent),
            when: [...document.querySelectorAll('.planlist li')].map(l => l.textContent), where: [...document.querySelectorAll('.planspots li')].map(l => l.textContent.replace(/\\s+/g, ' ').trim()),
            text: document.querySelector('#planOut').textContent })""")
        out["plan"] = plan
        check("plan_title", "Calico bass" in plan["title"] and "Point Loma" in plan["title"], plan["title"])
        check("plan_verdict", plan["verdict"] and any(c in plan["verdict"][0] for c in ("good", "early", "breezy", "rough", "unk")), plan["verdict"])
        check("plan_when", any("First light" in w for w in plan["when"]) and any("Moon" in w for w in plan["when"]), plan["when"])
        check("plan_tides", any("Tides at" in w for w in plan["when"]), plan["when"])
        check("plan_where", 1 <= len(plan["where"]) <= 3 and all("nm" in w for w in plan["where"]), plan["where"])
        check("plan_uses_own_log", "From your log (8 fish)" in plan["text"] and "Swimbait" in plan["text"], plan["text"][-400:])
        check("plan_own_spot_ranks", any("My kelp edge" in w for w in plan["where"]), plan["where"])
        leaks = [r for r in reqs if any(x in r for x in SECRET)]
        check("plan_sends_no_spots", not leaks, leaks[:3])
        box = await pg.query_selector("#planBox"); await box.scroll_into_view_if_needed(); await pg.wait_for_timeout(300)
        await box.screenshot(path=str(SHOTS / "plan_calico.png"))
        # a spot button shows it on the map
        await pg.click("[data-plan-spot='0']"); await pg.wait_for_timeout(1200)
        check("plan_spot_shows_on_map", await pg.evaluate("document.querySelector('#sheet').dataset.state") == "closed" and await pg.is_visible("#readout"))

        # best bet
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(500)
        await plan_form(pg); await pg.select_option("#planFish", "best"); await pg.select_option("#planRange", "25")
        # (a selector wait, not wait_for_function: the page's security policy blocks the eval that wait_for_function polls with)
        await pg.click("#planGo"); await pg.locator('.plantitle', has_text=re.compile('best bet')).first.wait_for(timeout=40000)
        bb = await pg.evaluate("document.querySelector('#planOut').textContent")
        out["best_bet"] = bb[:300]
        check("best_bet", "(best bet)" in bb and "Where" in bb, bb[:200])
        box = await pg.query_selector("#planBox"); await box.screenshot(path=str(SHOTS / "plan_best.png"))

        # backup on a phone: share menu on a fresh tap
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate("document.querySelector('#btnSet').click()"); await pg.wait_for_timeout(300); await pg.click("#setBackup"); await pg.wait_for_selector("#bkCard:not([hidden])", timeout=15000)
        info = await pg.text_content("#bkInfo"); out["bk_info"] = info
        await pg.screenshot(path=str(SHOTS / "backup_card.png"))
        await pg.click("#bkShare"); await pg.wait_for_timeout(800)
        shared = await pg.evaluate("window.__shared || null")
        check("backup_share_menu", bool(shared) and shared.startswith("saltwater-dashboard-backup-") and await pg.is_hidden("#bkCard"), shared)
        check("backup_last_today", "Last backup: today" in (await pg.text_content("#bkLast") or ""), await pg.text_content("#bkLast"))

        # reminder after 14 days: a note at the top once a week and a button in Mine, never a card over the map
        await pg.evaluate(f"localStorage.setItem('sfc.lastBackup', '{int((time.time() - 20 * 86400) * 1000)}'); localStorage.removeItem('sfc.bkNudge')")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
        t = ""
        for _ in range(100):   # the note comes 9 s after loading; a busy machine can run late
            t = await pg.text_content("#toast") or ""
            if "Time for a backup" in t: break
            await pg.wait_for_timeout(250)
        # v0.33: the user's way in is Log book (Home, then Log book): its page shows the reminder and Back up now under its Backup button;
        # Mine (the page's My spots) still has its own Back up now. With the Log book page off (no #hlog), Mine is the Log book screen as before.
        if await pg.query_selector("#hlog"):
            if not await pg.is_visible("#hlog"):
                if await pg.is_hidden("#home") and await pg.is_hidden("#hbar"): await pg.click("#brandHome"); await pg.wait_for_timeout(400)
                await pg.click("#tiles [data-go=log]" if await pg.is_visible("#home") else "#hbar [data-bar=log]"); await pg.wait_for_timeout(600)
            page_ok = await pg.is_visible("#hlogBkNow") and "Time for a backup" in (await pg.text_content("#hlogDue") or "")
            await pg.click(".hlogtabs [data-lt=spots]"); await pg.wait_for_timeout(600)
            if await pg.query_selector("#hlogSpots:not([hidden]) [data-sa=more]"):   # v0.36.0: My spots is a page too; Mine is its Routes, tracks and more
                await pg.click("#hlogSpots [data-sa=more]"); await pg.wait_for_timeout(600)
        else:
            page_ok = True
            await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(400)
        out["nudge"] = [t, await pg.text_content("#bkLast"), page_ok]
        check("nudge_note_not_card", "Time for a backup" in t and await pg.is_hidden("#bkCard") and page_ok and await pg.is_visible("#bkNow"), out["nudge"])
        check("no_page_errors", not errs, errs[:3])

        # a computer: plain download
        c2 = await b.new_context(service_workers="block", viewport={"width": 1280, "height": 860}, accept_downloads=True)
        p2 = await c2.new_page(); await p2.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await p2.wait_for_selector("body[data-ready='1']", timeout=45000)
        await p2.evaluate("localStorage.setItem('sfc.marks', JSON.stringify([{name:'a',lat:32.7,lon:-117.3,type:'pin'}]))")
        await p2.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await p2.wait_for_timeout(400)
        await p2.evaluate("document.querySelector('#btnSet').click()"); await p2.wait_for_timeout(300)
        async with p2.expect_download() as dl: await p2.click("#setBackup")
        check("computer_downloads", (await dl.value).suggested_filename.startswith("saltwater-dashboard-backup-"))
        await b.close()
    print(json.dumps(out, indent=1, default=str)[:4000])
    print("FAILED:" if fails else "ALL PASS", fails)
    return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
