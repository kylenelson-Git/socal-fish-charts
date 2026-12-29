"""A refused destination must never change guidance or the course restored on reload."""
import asyncio
import json
import sys

from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
BOAT = [32.80, -117.38]
NORTH, SOUTH = [32.90, -117.38], [32.60, -117.38]
SEED = {"test": 1, "tipsSeen": 1, "portSet": 1, "ver": "9.9.9",
        "state": {"port": 0, "screen": "day", "navDash": True}}
SETUP = """() => {
    const remove = Storage.prototype.removeItem;
    Storage.prototype.removeItem = function(k) {
        if (k === 'sfc.navTo' && window.keepCourse) throw new DOMException('Test refusal', 'QuotaExceededError');
        return remove.call(this, k);
    };
    const put = Storage.prototype.setItem;
    window.refuse = false;
    window.blocked = 0;
    Storage.prototype.setItem = function (k, v) {
        if (k === 'sfc.navTo' && refuse) {
            ++window.blocked;
            throw new DOMException('Test refusal', 'QuotaExceededError');
        }
        return put.call(this, k, v);
    };
    navigator.geolocation.watchPosition = fn => { window.fixBoat = fn; return 1; };
    navigator.geolocation.clearWatch = () => { window.fixBoat = null; };
}"""
SAVED = "JSON.parse(localStorage.getItem('sfc.navTo'))"


async def run():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                        is_mobile=True, has_touch=True, service_workers="block")
        await ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await ctx.add_init_script("if (!localStorage.getItem('sfc.test')) for (const [k,v] of Object.entries("
                                  + json.dumps(SEED) + ")) localStorage.setItem('sfc.'+k, JSON.stringify(v));"
                                  + "(" + SETUP + ")()")
        pg = await ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await pg.clock.set_system_time(1797020100)
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']")
        await pg.wait_for_timeout(2500)

        async def pick(at, refuse):
            await pg.evaluate("""([at, fail]) => {
                window.refuse = fail;
                sfcT.map.setView(at, 12, {animate:false});
                sfcT.map.fire('click', {latlng:L.latLng(at)});
                document.querySelector('#goIt').click();
            }""", [at, refuse])
            await pg.wait_for_timeout(300)

        async def position(at):
            for _ in range(80):
                if await pg.evaluate("typeof window.fixBoat === 'function'"):
                    break
                await pg.wait_for_timeout(100)
            else:
                raise AssertionError("GPS watch never started")
            await pg.evaluate("""at => fixBoat({timestamp:Date.now(), coords:{
                latitude:at[0], longitude:at[1], accuracy:5, speed:null, heading:null}})""", at)
            await pg.wait_for_timeout(300)

        async def check_course(expected, bearing):
            assert await pg.evaluate(SAVED) == expected
            assert await pg.is_visible("#navbar")
            assert bearing in await pg.inner_text("#navDash .nd-big")

        await pick(NORTH, True)
        assert await pg.evaluate("blocked === 1 && !window.fixBoat")
        assert not await pg.is_visible("#navbar") and await pg.evaluate(SAVED) is None
        assert await pg.is_visible("#toast") and "save" in await pg.inner_text("#toast")
        print("PASS first course refused")
        await pick(NORTH, False)
        await position(BOAT)
        first = await pg.evaluate(SAVED)
        assert first["from"] == BOAT and first["lat"] == NORTH[0]
        await check_course(first, "000\u00b0")
        assert not await pg.is_visible("#toast") or "Couldn\u2019t save." not in await pg.inner_text("#toast")
        await pick(SOUTH, True)
        assert await pg.evaluate("blocked === 2")
        await check_course(first, "000\u00b0")
        assert not await pg.is_visible("#navAsk")
        assert await pg.is_visible("#toast") and "unchanged" in await pg.inner_text("#toast")
        await pg.screenshot(path="/tmp/course-refused.png")
        print("PASS replacement refused")
        await position([32.82, BOAT[1]])
        await pick(SOUTH, False)
        second = await pg.evaluate(SAVED)
        assert second["lat"] == SOUTH[0] and second["from"] != first["from"]
        await check_course(second, "180\u00b0")
        assert not await pg.is_visible("#toast") or "Couldn\u2019t save." not in await pg.inner_text("#toast")
        await pg.evaluate("window.refuse = true")
        await pg.wait_for_timeout(1100)
        await pg.click("#navAskDo")
        assert await pg.evaluate("blocked === 3")
        await check_course(second, "180\u00b0")
        assert await pg.is_visible("#navAsk") and "Undo failed" in await pg.inner_text("#navAskQ")
        await pg.screenshot(path="/tmp/undo-refused.png")
        print("PASS Undo refused")
        await pg.evaluate("window.refuse = false")
        await pg.wait_for_timeout(1100)
        await pg.click("#navAskDo")
        await check_course(first, "000\u00b0")
        await pg.reload(wait_until="domcontentloaded")
        await position(BOAT)
        await check_course(first, "000\u00b0")
        print("PASS retry and reload keep the original start")
        # Reopen directly after another refused Undo, without retrying.
        await pick(SOUTH, False)
        retained = await pg.evaluate(SAVED)
        assert retained["lat"] == SOUTH[0]
        await pg.evaluate("window.refuse = true")
        await pg.wait_for_timeout(1100)
        await pg.click("#navAskDo")
        assert await pg.evaluate("blocked === 1")
        assert await pg.inner_text("#navAskDo") == "Retry"
        await check_course(retained, "180\u00b0")
        await pg.reload(wait_until="domcontentloaded")
        await position(BOAT)
        await check_course(retained, "180\u00b0")
        print("PASS reopening after rejected Undo keeps the current destination")
        await pg.evaluate("""() => {
            const toast = document.querySelector('#toast');
            toast.textContent = 'Different test notice';
            toast.hidden = false;
        }""")
        await pick(NORTH, False)
        assert await pg.is_visible("#toast") and await pg.inner_text("#toast") == "Different test notice"
        print("PASS unrelated notice stays visible")
        await pg.evaluate("window.keepCourse = true")
        await pg.click("#navEnd")
        await pg.wait_for_timeout(700)
        await pg.click("#navAskDo")
        assert await pg.is_visible("#navbar") and await pg.is_visible("#navAsk")
        assert "End failed" in await pg.inner_text("#navAskQ")
        assert (await pg.evaluate(SAVED))["lat"] == NORTH[0]
        await pg.evaluate("window.keepCourse = false")
        await pg.wait_for_timeout(700)
        await pg.click("#navAskDo")
        assert not await pg.is_visible("#navbar") and await pg.evaluate(SAVED) is None
        print("PASS failed End stays explicit and can be retried")
        await pick(NORTH, False)
        await position(BOAT)
        await pick(SOUTH, False)
        await pg.evaluate("window.refuse = true")
        await pg.wait_for_timeout(1100)
        await pg.click("#navAskDo")
        peer = await ctx.new_page()
        # Only the second window's explicit write should be racing this retry.
        await peer.route(BASE + "peer.html", lambda r: r.fulfill(body="<title>Peer</title>", content_type="text/html"))
        await peer.goto(BASE + "peer.html")
        other = {"lat": 32.8, "lon": -117.5, "name": "Other point", "from": BOAT}
        await peer.evaluate("p => localStorage.setItem('sfc.navTo', JSON.stringify(p))", other)
        await pg.evaluate("window.refuse = false")
        await pg.wait_for_timeout(1100)
        assert await pg.evaluate(SAVED) == other
        await pg.click("#navAskDo")
        assert await pg.evaluate(SAVED) == other
        assert await pg.is_visible("#toast") and "another window" in await pg.inner_text("#toast")
        print("PASS stale Undo leaves a newer destination alone")
        await pg.click("#navEnd")
        await pg.wait_for_timeout(700)
        await pg.click("#navAskDo")
        assert await pg.evaluate(SAVED) == other
        assert not await pg.is_visible("#navbar")
        assert await pg.is_visible("#toast") and "another window" in await pg.inner_text("#toast")
        print("PASS End stops this window without deleting another course")
        # A first fix may arrive after the destination was committed.
        await peer.evaluate("localStorage.removeItem('sfc.navTo')")
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']")
        await pg.wait_for_timeout(1800)
        await pick(NORTH, False)
        assert "from" not in await pg.evaluate(SAVED)
        await pg.evaluate("window.refuse = true")
        await position(BOAT)
        assert await pg.evaluate("blocked === 1")
        await pg.evaluate("window.refuse = false")
        await pg.click("#navEnd")
        await pg.wait_for_timeout(700)
        await pg.click("#navAskDo")
        assert await pg.evaluate(SAVED) is None
        assert not await pg.is_visible("#navbar")
        print("PASS rejected GPS update does not resurrect an ended course")
        for mode in ("ended", "replaced", "refused"):
            await peer.evaluate("localStorage.removeItem('sfc.navTo')")
            await pg.reload(wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']")
            await pg.wait_for_timeout(1800)
            await pick(NORTH, False)
            base = await pg.evaluate(SAVED)
            assert base["lat"] == NORTH[0] and "from" not in base
            if mode == "refused":
                await pg.evaluate("window.refuse = true")
                await position(BOAT)
                assert await pg.evaluate("blocked === 1") and await pg.evaluate(SAVED) == base
                await pg.evaluate("window.refuse = false")
                expected = {**base, "from": BOAT}
            else:
                expected = other if mode == "replaced" else None
                await peer.evaluate("""p => p ? localStorage.setItem('sfc.navTo', JSON.stringify(p))
                                               : localStorage.removeItem('sfc.navTo')""", expected)
                await position(BOAT)
                assert await pg.evaluate(SAVED) == expected
            await position([32.81, BOAT[1]])
            assert await pg.evaluate(SAVED) == expected, mode
            print("PASS automatic GPS update preserves the committed course", mode)
        assert not errors, errors
        await browser.close()


if __name__ == "__main__":
    asyncio.run(run())
