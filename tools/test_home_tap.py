"""Home's tiles stay under the finger, and an old day says its date (requirement: the spec's "Tester faults found Dec 23, 2026", W8 and W7).
A warning that comes in while a finger is on a Home tile changes neither which tile opens nor that it opens; the warning shows a moment after.
Made-up warnings only; the local fixture with all outside requests blocked.
    python3 tools/run_gate.py --only test_home_tap.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_home_tap.py)"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: Fri Dec 11, 12:15 PM
H = lambda h: datetime.timedelta(hours=h)
SHOTS = os.environ.get("TEST_SHOTS", "")   # a folder: pictures for a person to look at
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
def gale(now):
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%S+00:00")
    p = {"id": "w1", "sender": "x", "sent": iso(now - H(1)), "messageType": "Alert", "status": "Actual", "event": "Gale Warning", "geocode": {"UGC": ["PZZ740", "PZZ745"]},
         "effective": iso(now - H(1)), "onset": iso(now - H(1)), "ends": iso(now + H(30)), "expires": iso(now + H(30)), "severity": "Severe", "certainty": "Likely", "urgency": "Expected",
         "headline": "Gale Warning", "description": "* WHAT...West winds 35 to 45 kt.", "references": []}
    return {"type": "FeatureCollection", "updated": iso(now), "features": [{"id": "w1", "geometry": None, "properties": p}]}
TILES = {"map": "#mapTile", "groups": "#tiles [data-go=groups]", "plan": "#tiles [data-go=plan]", "log": "#tiles [data-go=log]", "settings": "#tiles [data-go=settings]"}
BOX = "s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round); }"
SEC = "document.body.dataset.sec"
CHIP = "(() => { const c = document.querySelector('#warnChip'); return c.checkVisibility() && /Gale/.test(c.textContent); })()"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(when=FIX, vp=(390, 844), state=None, answer=0, more={}, init=""):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            ls = {"sfc.test": "1", "sfc.ver": '"0.36.71"', "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps({"port": 3, "screen": "day", **(state or {})}), **more}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(ls)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300]))
            pg.answer = {"type": "FeatureCollection", "updated": FIX.strftime("%Y-%m-%dT%H:%M:%S+00:00"), "features": []} if answer == 0 else answer; pg.gate = asyncio.Event(); pg.gate.set(); pg.asked = 0
            await pg.clock.set_system_time(when)
            if init: await pg.add_init_script(init)   # (after the clock, which puts its own timers in)
            async def net(r):
                u = r.request.url
                if u.startswith(BASE): return await (r.abort() if u.endswith("sw.js") else r.continue_())
                if "/alerts/active" not in u or pg.answer is None: return await r.abort()
                pg.asked += 1; await pg.gate.wait()
                try: await r.fulfill(json=pg.answer, headers={"Access-Control-Allow-Origin": "*"})
                except Exception: pass   # (the page has gone)
            await pg.route("**/*", net)
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(900); pg.cdp = await ctx.new_cdp_session(pg)
            return ctx, pg

        async def ask(pg):   # the app back on screen 21 minutes later asks for the warnings; the answer waits for pg.gate
            pg.gate.clear(); n = pg.asked; now = FIX + datetime.timedelta(minutes=21); pg.answer = gale(now)
            await pg.clock.set_system_time(now); await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            for _ in range(60):
                if pg.asked > n: break
                await pg.wait_for_timeout(50)
            check_asked = pg.asked > n; await pg.wait_for_timeout(700); return check_asked   # (everything else that came back with it has been drawn)
        async def down(pg, x, y): await pg.cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        async def up(pg): await pg.cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        async def banner(pg, ms):   # how long until the warning shows, or None
            t = asyncio.get_event_loop().time()
            while (asyncio.get_event_loop().time() - t) * 1000 < ms:
                if await pg.evaluate(CHIP): return round((asyncio.get_event_loop().time() - t) * 1000)
                await pg.wait_for_timeout(25)
            return None

        async def s_held():   # a finger down when the warning comes in, lifted after it: that tile opens
            for k, fy in [("map", .1), ("map", .9), ("groups", .1), ("groups", .9), ("plan", .1), ("plan", .9), ("log", .5), ("settings", .5)]:
                ctx, pg = await page(); 
                if not await ask(pg): check("8_the_warnings_are_asked_for_again", False); return await ctx.close()
                x, y, w, h = await pg.evaluate(BOX, TILES[k]); await down(pg, x + w / 2, y + h * fy); await pg.wait_for_timeout(40); pg.gate.set()
                await pg.wait_for_timeout(280); at = await pg.evaluate(BOX, TILES[k]); await up(pg); await pg.wait_for_timeout(450)
                got = await pg.evaluate(SEC); check(f"8_held_on_{k}_{'top' if fy < .4 else 'bottom' if fy > .6 else 'middle'}_opens_it", got == k and at == [x, y, w, h], {"opened": got, "was": [x, y, w, h], "at": at})
                check("8_no_errors", not pg.errs, pg.errs) if pg.errs else None; await ctx.close()

        async def s_after():   # A visible warning owns the old Map edge. Other taps in flight keep their tile.
            for k, ms in [("warning", 0), ("map", 0), ("groups", 0), ("plan", 0), ("log", 0), ("groups", 150), ("plan", 150), ("settings", 150)]:
                ctx, pg = await page(); await ask(pg)
                tile = TILES["map" if k == "warning" else k]
                x, y, w, h = await pg.evaluate(BOX, tile); pg.gate.set()
                seen = await banner(pg, 3000); await pg.wait_for_timeout(ms)
                px, py = x + w / 2, y + (h / 2 if k == "map" else 12)
                if k in ("warning", "map"):
                    target = "#warnChip" if k == "warning" else tile
                    assert await pg.evaluate("([x,y,s]) => !!document.elementFromPoint(x,y)?.closest(s)", [px, py, target]), target
                await down(pg, px, py); await pg.wait_for_timeout(60); await up(pg); await pg.wait_for_timeout(450)
                got = await pg.evaluate(SEC)
                if k == "warning":
                    notices = pg.locator("#alertBox:visible")
                    check("8_warning_on_former_map_edge_opens_notices", seen is not None and await notices.is_visible()
                          and "Gale" in await notices.inner_text(), {"opened": got})
                else:
                    check(f"8_a_tap_{ms}_ms_after_the_move_opens_{k}", seen is not None and got == k, {"opened": got})
                await ctx.close()

        async def s_scrolled():   # After a redraw and a scroll, tap Log at its new position.
            for vp in ((320, 568), (844, 390)):
                ctx, pg = await page(vp=vp); await ask(pg); pg.gate.set(); seen = await banner(pg, 3000)
                x, y, w, h, scrolled = await pg.evaluate("""s => {
                    const home = document.querySelector('#home'), tile = document.querySelector(s), top = home.scrollTop;
                    tile.scrollIntoView({block: 'end', behavior: 'instant'});
                    const r = tile.getBoundingClientRect();
                    return [r.x, r.y, r.width, r.height, home.scrollTop - top];
                }""", TILES["log"])
                await down(pg, x + w / 2, y + h / 2); await pg.wait_for_timeout(60); await up(pg); await pg.wait_for_timeout(450)
                got = await pg.evaluate(SEC)
                check(f"8_a_tap_after_the_move_and_a_scroll_opens_the_tile_under_it_{vp[0]}", seen is not None and scrolled > 20 and got == "log", {"opened": got, "scrolled": scrolled})
                await ctx.close()

        async def s_shown():   # the warning isn't kept back: at once with no finger down, a moment after one lifts, about 2 s at the longest
            ctx, pg = await page(); await ask(pg); pg.gate.set(); t = await banner(pg, 3000)
            check("8_with_no_finger_down_the_warning_shows_at_once", t is not None and t < 700, t)
            await pg.wait_for_timeout(700); x, y, w, h = await pg.evaluate(BOX, TILES["log"]); await pg.touchscreen.tap(x + w / 2, y + 12); await pg.wait_for_timeout(400)
            check("8_later_taps_go_where_the_tiles_are_now", await pg.evaluate(SEC) == "log", await pg.evaluate(SEC)); await ctx.close()
            ctx, pg = await page(); await ask(pg); x, y, w, h = await pg.evaluate(BOX, "#styleBtn"); await down(pg, x + w / 2, y + h / 2); await pg.wait_for_timeout(40); pg.gate.set(); t = await banner(pg, 3000); await up(pg)
            check("8_a_finger_on_the_top_row_holds_nothing_back", t is not None and t < 700, t); await ctx.close()
            ctx, pg = await page(); await ask(pg); r = await pg.evaluate("(() => { const r = document.querySelector('#tiles').getBoundingClientRect(); return [r.x, r.y]; })()")
            await down(pg, 3, r[1] + 40); await pg.wait_for_timeout(40); pg.gate.set(); await pg.wait_for_timeout(200); early = await pg.evaluate(CHIP); await up(pg); t = await banner(pg, 3000)
            check("8_a_moment_after_the_finger_lifts_it_shows", not early and t is not None and 250 <= t <= 900, [early, t]); await ctx.close()
            ctx, pg = await page(); await ask(pg); await down(pg, 3, r[1] + 40); await pg.wait_for_timeout(40); pg.gate.set(); t = await banner(pg, 4000); await up(pg)
            check("8_a_finger_that_stays_never_hides_it_past_2_seconds", t is not None and t <= 2400, t); await ctx.close()

        async def s_minute():   # the once-a-minute redraw waits for the finger too (review of Dec 24, finding 3)
            KEEP = "window.__min = []; { const s = window.setInterval; window.setInterval = (f, ms, ...x) => { if (ms === 60000) __min.push(f); return s(f, ms, ...x); }; }"; TICK = "__min.forEach(f => f())"
            for k in ("plan", "log", "map"):
                ctx, pg = await page(init=KEEP); await ask(pg); x, y, w, h = await pg.evaluate(BOX, TILES[k]); await down(pg, x + w / 2, y + 12); await pg.wait_for_timeout(40); pg.gate.set()
                await pg.wait_for_timeout(250); ticks = await pg.evaluate("__min.length"); await pg.evaluate(TICK); at = await pg.evaluate(BOX, TILES[k]); await up(pg); await pg.wait_for_timeout(450)
                got = await pg.evaluate(SEC); check(f"8_the_minutes_redraw_moves_nothing_under_a_finger_on_{k}", ticks > 0 and got == k and at == [x, y, w, h], {"opened": got, "was": [x, y, w, h], "at": at, "ticks": ticks}); check("8_no_errors_minute", not pg.errs, pg.errs) if pg.errs else None; await ctx.close()
            ctx, pg = await page(init=KEEP); await pg.clock.set_system_time(FIX + H(30)); await pg.evaluate(TICK); a = await pg.evaluate("document.querySelector('#line').innerText"); check("8_with_no_finger_down_the_minute_redraws_at_once", "Over 12 h old" in a, a); await ctx.close()

        async def s_dates():   # W7: a phone that last had a signal on Dec 11. Three days on, a weekday is enough; 25 days on, every old day says its date
            at = int(FIX.timestamp() * 1000); saved = {"sfc.alerts": json.dumps({"schema": 2, "at": at, "list": [], "damaged": False, "history": [], "partial": False, "seen": []}), "sfc.boat": json.dumps({"at": at, "port": "Point Loma", "nm": 15, "z": 13, "near": 0, "n": 10, "failed": 0})}
            for days in (3, 25):
                ctx, pg = await page(FIX + H(24 * days), answer=None, more=saved); await pg.wait_for_timeout(600); old = days > 6
                chip = await pg.evaluate("document.querySelector('#warnChip').innerText.trim()"); want = "Warnings not checked since Fri " + ("Dec 11, " if old else "") + "12:15 PM"
                check(f"7_warnings_not_checked_since_{days}_days_ago", chip == want, chip)
                if old: await pg.screenshot(path=SHOTS + "readings-w7-home.png") if SHOTS else None
                await pg.evaluate("sfcT.home.go('plan')"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('[data-card=offline] .hcbtn').click()"); await pg.wait_for_timeout(300)
                boat = await pg.evaluate("document.querySelector('#boatList').innerText"); card = await pg.evaluate("document.querySelector('[data-card=offline]').innerText")
                check(f"7_the_offline_card_{days}_days_on", ("Fri Dec 11, 12:15 PM" if old else "Fri 12:15 PM") in boat and ("Fri Dec 11, 12:15 PM" if old else "Fri 12:15 PM") in card and ("forecast through Wed Dec 16\n" if old else "forecast through Wed\n") in boat + "\n", [boat, card])
                await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(900)
                tags = await pg.evaluate("[...document.querySelectorAll('.lml')].map(e => e.innerText.replace(/\\s+/g, ' ').trim()).filter(t => / · (Sun|Mon|Tue|Wed|Thu|Fri|Sat|Dec \\d+)$/.test(t))")
                bare = [t for t in tags if not t[-1].isdigit()]; check(f"7_fish_counts_on_the_map_{days}_days_on", len(tags) > 0 and (len(bare) == 0 if old else len(bare) == len(tags)), tags)
                await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); await pg.wait_for_timeout(1200); fold = await pg.evaluate("document.querySelector('#btnFc').innerText.replace(/\\s+/g, ' ')"); check(f"7_the_folded_wind_{days}_days_on", ("Wed Dec 16" in fold and "Old forecast" in fold) if old else fold.startswith("From Fri") and "Now" not in fold, fold)
                await pg.evaluate("document.querySelector('#btnFc').click()"); await pg.wait_for_timeout(400)   # the wind's hours are folded behind the Forecast button
                lab = await pg.evaluate("document.querySelector('#wxLabel').innerText"); ds = await pg.evaluate("[...document.querySelectorAll('#wxDays span')].map(e => e.innerText)"); fits = await pg.evaluate("(() => { const e = document.querySelector('#wxLabel'); return e.scrollWidth <= e.clientWidth; })()")
                check(f"7_the_wind_view_{days}_days_on", (lab == "Wed Dec 16, 11 AM · old forecast" and len(ds) > 0 and all(d.startswith("Dec ") for d in ds)) if old else (lab.startswith("Mon ") and "Tue" in ds and "Dec" not in lab), [lab, ds]); check(f"7_the_wind_bars_words_fit_{days}_days_on", fits, lab)
                if old: await pg.screenshot(path=SHOTS + "readings-w7-wind.png") if SHOTS else None
                check("7_no_errors", not pg.errs, pg.errs); await ctx.close()

        ran = set(sys.argv[2:])
        for f in (s_held, s_after, s_scrolled, s_shown, s_minute, s_dates):
            if ran and f.__name__ not in ran: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)


asyncio.run(main())
