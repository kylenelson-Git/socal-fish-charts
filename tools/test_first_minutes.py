"""The first minutes on a phone that is full, or that lost its signal (Dec 28, 2026).
1. Storage full: the home port couldn't be saved, and Home asked for it again every time it opened. The pick holds until the app closes, and the app says so.
2. Opened with no signal: the Home port button did nothing, without a word.
    python3 tools/run_gate.py --only test_first_minutes.py"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
passes, fails = 0, []
def check(name, ok, info=""):
    global passes
    if ok: passes += 1; print("PASS", name, flush=True)
    else: fails.append(name); print("FAIL", name + ":", json.dumps(info, default=str)[:600], flush=True)
LOOK = "({ asks: !document.querySelector('#ports').hidden, port: document.querySelector('#portBtn .hpn').textContent, said: document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent })"
FULL = "(() => { const s = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (this === localStorage && %s) throw new DOMException('full', 'QuotaExceededError'); return s.call(this, k, v); }; })();"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def phone(full="", hold=None, vp=(390, 844)):   # a new phone; full: which keys don't fit any more; hold(route): what becomes of the chart and the harbors
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block")
            await ctx.add_init_script("try { for (const [k, v] of [['sfc.test', '1'], ['sfc.tipsSeen', '1'], ['sfc.ver', '\"9.9.9\"']]) if (!localStorage.getItem(k)) localStorage.setItem(k, v); } catch (e) {}" + (FULL % full if full else ""))
            await ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if hold:   # (the harbors come in their own file: when only the chart is missing, the list still opens)
                for f in ("app", "spots"): await ctx.route(f"**/data/{f}.json", hold)
            pg = await ctx.new_page(); pg.errs = []; await pg.clock.set_system_time(1797020100); pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300])); await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); return ctx, pg
        async def ready(pg): await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
        look = lambda pg: pg.evaluate(LOOK)
        async def pick(pg, n): await pg.click(f"#portList li:nth-child({n}) button"); await pg.wait_for_timeout(500); return await look(pg)
        async def round_trip(pg): await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(500); await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(700); return await look(pg)

        # 1. full: nothing fits; only the settings don't fit (the longer of the two); nothing full
        for tag, full in (("all_full", "/^sfc[.]/.test(k)"), ("settings_dont_fit", "k === 'sfc.state'"), ("room", "")):
            ctx, pg = await phone(full); await ready(pg); s = await look(pg); check(f"{tag}_a_new_phone_is_asked_for_its_port", s["asks"], s)
            name = await pg.evaluate("document.querySelector('#portList li:nth-child(3) button').firstChild.textContent"); s = await pick(pg, 3)
            check(f"{tag}_the_pick_is_taken", not s["asks"] and s["port"] == name, [name, s]); check(f"{tag}_it_says_when_it_isnt_saved", ("couldn’t save your port" in s["said"] and "ask again" in s["said"]) == bool(full), s)
            for k in (1, 2): s = await round_trip(pg); check(f"{tag}_home_again_{k}_doesnt_ask", not s["asks"] and s["port"] == name, s)
            await pg.evaluate("document.querySelector('#portBtn').click()"); await pg.wait_for_timeout(300); on = await pg.evaluate("[...document.querySelectorAll('#portList [aria-pressed=true]')].map(e => e.firstChild.textContent)"); check(f"{tag}_the_list_marks_it", on == [name], on)
            await pg.reload(wait_until="domcontentloaded"); await ready(pg); s = await look(pg); check(f"{tag}_opened_again", s["asks"] if tag != "room" else (not s["asks"] and s["port"] == name), s)
            check(f"{tag}_no_page_errors", not pg.errs, pg.errs); await ctx.close()

        # a port saved earlier, then a phone too full for the other settings: picking the same port again is no news, and it isn't asked for at the next opening
        ctx, pg = await phone(); await ready(pg); s = await pick(pg, 3); name = s["port"]; await pg.evaluate(FULL % "k === 'sfc.state'"); await pg.evaluate("document.querySelector('#toast').hidden = true; document.querySelector('#portBtn').click()"); await pg.wait_for_timeout(300); s = await pick(pg, 3)
        check("saved_before_no_false_warning", s["port"] == name and "couldn’t save" not in s["said"], [name, s]); await pg.reload(wait_until="domcontentloaded"); await ready(pg); s = await look(pg); check("saved_before_not_asked_again", not s["asks"] and s["port"] == name, [name, s]); await ctx.close()

        # the harbor the app already stands on, on a new phone with room: kept, and no warning
        ctx, pg = await phone(); await ready(pg); at = await pg.evaluate("document.querySelector(`#portList button[data-i='${sfcT.S.port}']`).firstChild.textContent"); await pg.evaluate("document.querySelector(`#portList button[data-i='${sfcT.S.port}']`).click()"); await pg.wait_for_timeout(500); s = await look(pg)
        check("the_same_harbor_is_kept_without_a_warning", not s["asks"] and s["port"] == at and "couldn’t save" not in s["said"], [at, s]); await pg.reload(wait_until="domcontentloaded"); await ready(pg); s = await look(pg); check("the_same_harbor_isnt_asked_again", not s["asks"] and s["port"] == at, s); await ctx.close()

        # a pick that didn't fit, then there's room again and another setting is saved: the port is saved with it, and it isn't asked for at the next opening
        ctx, pg = await phone("(window.__full ?? true) && k === 'sfc.state'"); await ready(pg); s = await pick(pg, 3); name = s["port"]; warned = "couldn’t save" in s["said"]; await pg.evaluate("window.__full = false; sfcT.home.go('map'); document.querySelector('#btnNight').click()"); await pg.wait_for_timeout(500)
        kept = await pg.evaluate("[JSON.parse(localStorage.getItem('sfc.state') || '{}').port === sfcT.S.port, !!localStorage.getItem('sfc.portSet')]"); check("room_again_the_port_is_saved_and_counts_as_picked", warned and kept == [True, True], [warned, kept, name]); await ctx.close()

        # 2. no signal at the first opening, on the small phone too
        for vp in ((390, 844), (320, 568)):
            down = [True]
            async def lost(r): await (r.abort() if down[0] else r.continue_())
            ctx, pg = await phone(hold=lost, vp=vp); await pg.wait_for_selector("#homeRetry:not([hidden])", timeout=60000); await pg.wait_for_timeout(500); await pg.click("#portBtn"); await pg.wait_for_timeout(400); s = await look(pg)
            check(f"no_signal_{vp[0]}_the_port_button_says_why", not s["asks"] and "harbors haven’t loaded" in s["said"] and "Try again" in s["said"], s); await pg.screenshot(path=f"/tmp/first-minutes-{vp[0]}.png")
            down[0] = False; await pg.click("#homeRetry"); await ready(pg); s = await look(pg); check(f"no_signal_{vp[0]}_with_a_signal_it_asks", s["asks"], s); check(f"no_signal_{vp[0]}_no_page_errors", not pg.errs, pg.errs); await ctx.close()

        # and while it's still loading
        held = []
        async def slow(r): held.append(r)
        ctx, pg = await phone(hold=slow); await pg.wait_for_selector("#portBtn", timeout=30000); await pg.wait_for_timeout(1500); await pg.click("#portBtn"); await pg.wait_for_timeout(400); s = await look(pg); check("still_loading_the_port_button_says_so", not s["asks"] and s["said"] == "Loading harbors… Stay on Home to choose yours.", s)
        for r in held: await r.continue_()
        await ready(pg); s = await look(pg); check("still_loading_then_it_asks", s["asks"], s); check("still_loading_no_page_errors", not pg.errs, pg.errs); await ctx.close(); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
