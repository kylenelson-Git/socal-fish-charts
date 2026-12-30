"""First visit on a slow connection. Real Plan and Home with a local chart and synthetic warnings."""
import asyncio
from playwright.async_api import async_playwright
import test_weather_asks as sim

# The first port in the local chart is Dana Point. It is not a choice made by the visitor.
INIT = sim.PHONE.replace("PZZ740", "PZZ655") + """
localStorage.removeItem('sfc.portSet');
localStorage.removeItem('sfc.state');
net.event = null;
const fetchLocal = window.fetch;
const chart = new Promise(resolve => net.chart = resolve);
const ports = new Promise(resolve => net.ports = resolve);
window.fetch = async (input, opts) => {
    const path = new URL(input.url || input, location.href).pathname;
    if (path.endsWith('/data/app.json')) await chart;
    if (path.endsWith('/data/spots.json')) await ports;
    return fetchLocal(input, opts);
};
"""
WARN = '#hpage [data-card=warn]'
PLAN = '#tiles [data-go=plan]'


async def visitor(ctx, zone="PZZ655", viewport=None):
    p = await ctx.new_page()
    if viewport:
        await p.set_viewport_size(viewport)
    p.on("pageerror", lambda e: sim.check("page error", False, e))
    await p.clock.set_system_time(sim.NOW)
    await p.add_init_script(INIT.replace("PZZ655", zone))
    await p.goto(sim.BASE + 'index.html', wait_until='domcontentloaded')
    await sim.until(p, "window.sfcHomeUp && window.sfcT?.wx")
    sim.check("no port picked on arrival", not await p.evaluate("sfcT.home.portSet()"))
    return p


async def plan_first(ctx):
    p = await visitor(ctx)
    await p.locator(PLAN).click(timeout=5000)
    await sim.until(p, "sfcT.home.cur === 'plan'")
    await p.evaluate("net.ports(); net.chart()")
    await sim.until(p, "document.body.dataset.ready === '1' && sfcT.wx.at > 0")
    await sim.until(p, "document.querySelector('#hpage [data-card=now]')?.innerText.includes('Pick your home port on Home first')")
    warn = p.locator(WARN)
    text = (await warn.text_content()).strip()
    sim.check("fresh empty feed gives no all-clear before a choice",
              "No marine warnings" not in text and not await p.evaluate("sfcT.home.portSet()"), text)
    await p.evaluate("net.event='Gale Warning'; sfcT.wx.loadAlerts()")
    await sim.until(p, "/Gale warning/i.test(document.querySelector('#hpage [data-card=warn]').innerText)")
    text = await warn.inner_text()
    sim.check("unpicked harbor keeps the active warning and names its actual area",
              await warn.is_visible() and "Point Mugu" in text and "No marine warnings" not in text, text)


async def pick_first(ctx):
    p = await visitor(ctx)
    await p.evaluate("net.ports()")
    await p.wait_for_selector('#ports:not([hidden]) #portList button[data-i="0"]', timeout=5000)
    sim.check("harbors available without the chart", not await p.evaluate("document.body.dataset.ready === '1'"))
    await p.locator('#portList button[data-i="0"]').click(timeout=5000)
    await p.evaluate("net.chart()")
    await sim.until(p, "document.body.dataset.ready === '1' && sfcT.wx.at > 0")
    await p.locator(PLAN).click(timeout=5000)
    await sim.until(p, "document.querySelector('#hpage [data-card=warn]')?.innerText.includes('No marine warnings for Dana Point Harbor')")
    sim.check("a deliberate choice of the default harbor can show a fresh all-clear",
              await p.evaluate("sfcT.home.portSet()") and await p.locator(WARN).is_visible())


async def pick_other(ctx):
    p = await visitor(ctx, "PZZ740")
    await p.evaluate("net.event='Gale Warning'; net.ports()")
    await p.locator('#portList button[data-i="2"]').click(timeout=5000)
    sim.check("early Mission Bay pick saves the right port and waters before the chart",
              await p.evaluate("""sfcT.home.portSet() && sfcT.wx.store.get('state').port === 2 &&
                                  sfcT.wx.portZones()[0] === 'PZZ740' && !sfcT.wx.ports.length"""))
    await p.evaluate("net.chart()")
    await sim.until(p, "document.body.dataset.ready === '1' && sfcT.wx.at > 0")
    await sim.until(p, "document.querySelector('#portBtn .hpn').textContent === 'Mission Bay'")
    await sim.until(p, "/Gale warning/i.test(document.querySelector('#warnChip').innerText)")
    sim.check("Home shows the Mission Bay gale", await p.locator("#warnChip").is_visible())
    # Home honors the previous tile positions for 300 ms after the banner moves them.
    # Aim at the new position once it has settled.
    await p.wait_for_timeout(400)
    await p.locator(PLAN).click(timeout=5000)
    await sim.until(p, "sfcT.home.cur === 'plan'")
    warn = p.locator(WARN)
    await warn.wait_for(state="visible", timeout=5000)
    await sim.until(p, "/Gale warning/i.test(document.querySelector('#hpage [data-card=warn] .hclab')?.innerText)")
    text = await warn.inner_text()
    zones = await p.evaluate("sfcT.wx.portZones()")
    sim.check("Mission Bay gale is still visible after the chart arrives",
              await warn.is_visible() and "gale warning" in text.lower() and "No marine warnings" not in text
              and zones[0] == "PZZ740", (zones, text))


async def finger_down(ctx):
    p = await visitor(ctx)
    await p.locator(PLAN).dispatch_event("pointerdown", {"pointerId": 8, "pointerType": "touch"})
    await p.evaluate("net.ports(); net.chart()")
    await sim.until(p, "document.body.dataset.ready === '1'")
    await p.wait_for_timeout(2200)  # longer than the normal cap on deferring a redraw
    sim.check("the first question cannot take over during a long press",
              await p.evaluate("document.querySelector('#ports').hidden && !document.querySelector('#home').inert"))
    await p.locator(PLAN).dispatch_event("pointercancel", {"pointerId": 8, "pointerType": "touch"})
    await p.wait_for_selector("#ports:not([hidden])", timeout=5000)
    sim.check("the question still appears after release", await p.locator("#portsTitle").is_visible())


async def scroll_hold(ctx):
    p = await visitor(ctx, viewport={"width": 320, "height": 568})
    cdp = await ctx.new_cdp_session(p)
    await p.evaluate("""() => {
        window.eventsSeen = [];
        for (const type of ['pointerdown', 'pointercancel', 'touchstart', 'touchend', 'touchcancel'])
            window.addEventListener(type, () => eventsSeen.push(type), {capture: true, passive: true});
    }""")
    for kind, y in (("touchStart", 410), ("touchMove", 350), ("touchMove", 260)):
        await cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": 215, "y": y}]})
    await sim.until(p, "eventsSeen.includes('pointercancel')")
    await p.evaluate("net.ports(); net.chart()")
    await sim.until(p, "document.body.dataset.ready === '1'")
    await p.wait_for_timeout(1250)
    events = await p.evaluate("eventsSeen")
    sim.check("scroll cancels the pointer while the touch is still held",
              "touchstart" in events and "pointercancel" in events
              and "touchend" not in events and "touchcancel" not in events, events)
    sim.check("scrolling cannot open the picker before touchend",
              await p.evaluate("document.querySelector('#ports').hidden && !document.querySelector('#home').inert"))
    await cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    await p.wait_for_selector("#ports:not([hidden])", timeout=5000)
    sim.check("the picker is available after the scrolling finger lifts",
              await p.evaluate("eventsSeen.includes('touchend')") and await p.locator("#portsTitle").is_visible())


CASES = (plan_first, pick_first, pick_other, finger_down, scroll_hold)


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for case in CASES:
            ctx = await browser.new_context(service_workers='block', timezone_id='America/Los_Angeles',
                                            viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            await ctx.route("**/*", sim.route)
            try:
                await asyncio.wait_for(case(ctx), 32)
            except Exception as e:
                sim.check(case.__name__ + " completed", False, repr(e))
            finally:
                await ctx.close()
        await browser.close()
    sim.check("no provider requests", not any("weather.gov" in u or "tidesandcurrents.noaa.gov" in u for u in sim.blocked))
    print(f"{sim.passed} passed, {len(sim.failed)} failed")
    raise SystemExit(bool(sim.failed))


if __name__ == "__main__":
    asyncio.run(main())
