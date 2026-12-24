"""Home's tiles stay under the finger, and an old day says its date (requirement: the spec's "Tester faults found Dec 23, 2026", W8 and W7).
A warning that comes in while a finger is on a Home tile changes neither which tile opens nor that it opens; the warning shows a moment after.
Made-up warnings only; the local fixture with all outside requests blocked.
    python3 tools/run_gate.py --only test_home_tap.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_home_tap.py)"""
import asyncio, datetime, json, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: Fri Dec 11, 12:15 PM
H = lambda h: datetime.timedelta(hours=h)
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

        async def page(when=FIX, vp=(390, 844), state=None):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            ls = {"sfc.test": "1", "sfc.ver": '"0.36.71"', "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(FIX.timestamp() * 1000)), "sfc.state": json.dumps({"port": 3, "screen": "day", **(state or {})})}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(ls)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300]))
            pg.answer = {"type": "FeatureCollection", "updated": FIX.strftime("%Y-%m-%dT%H:%M:%S+00:00"), "features": []}; pg.gate = asyncio.Event(); pg.gate.set(); pg.asked = 0
            await pg.clock.set_system_time(when)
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

        async def s_after():   # a tap already on its way when the warning moves the tiles: the tile that was there opens, never another
            for k, ms in [("map", 0), ("groups", 0), ("plan", 0), ("log", 0), ("groups", 150), ("plan", 150), ("settings", 150)]:
                ctx, pg = await page(); await ask(pg); x, y, w, h = await pg.evaluate(BOX, TILES[k]); pg.gate.set()
                seen = await banner(pg, 3000); await pg.wait_for_timeout(ms); await down(pg, x + w / 2, y + 12); await pg.wait_for_timeout(60); await up(pg); await pg.wait_for_timeout(450)
                got = await pg.evaluate(SEC); check(f"8_a_tap_{ms}_ms_after_the_move_opens_{k}", seen is not None and got == k, {"opened": got}); await ctx.close()

        async def s_shown():   # the warning isn't kept back: at once with no finger down, a moment after one lifts, about 2 s at the longest
            ctx, pg = await page(); await ask(pg); pg.gate.set(); t = await banner(pg, 3000)
            check("8_with_no_finger_down_the_warning_shows_at_once", t is not None and t < 700, t)
            await pg.wait_for_timeout(700); x, y, w, h = await pg.evaluate(BOX, TILES["log"]); await pg.touchscreen.tap(x + w / 2, y + 12); await pg.wait_for_timeout(400)
            check("8_later_taps_go_where_the_tiles_are_now", await pg.evaluate(SEC) == "log", await pg.evaluate(SEC)); await ctx.close()
            ctx, pg = await page(); await ask(pg); r = await pg.evaluate("(() => { const r = document.querySelector('#tiles').getBoundingClientRect(); return [r.x, r.y]; })()")
            await down(pg, 3, r[1] + 40); await pg.wait_for_timeout(40); pg.gate.set(); await pg.wait_for_timeout(200); early = await pg.evaluate(CHIP); await up(pg); t = await banner(pg, 3000)
            check("8_a_moment_after_the_finger_lifts_it_shows", not early and t is not None and 250 <= t <= 900, [early, t]); await ctx.close()
            ctx, pg = await page(); await ask(pg); await down(pg, 3, r[1] + 40); await pg.wait_for_timeout(40); pg.gate.set(); t = await banner(pg, 4000); await up(pg)
            check("8_a_finger_that_stays_never_hides_it_past_2_seconds", t is not None and t <= 2400, t); await ctx.close()

        ran = set(sys.argv[2:])
        for f in (s_held, s_after, s_shown):
            if ran and f.__name__ not in ran: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)


asyncio.run(main())
