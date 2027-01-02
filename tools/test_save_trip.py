"""Synthetic Save trip checks. No network, real map, private marks or device storage."""
import json

from playwright.sync_api import sync_playwright
import test_offline_spot_coverage as offline


def check_previous(browser, width, failure):
    errors = []
    ctx = browser.new_context(offline=True, service_workers="block",
                              viewport=dict(width=width, height=568 if width == 320 else 844),
                              is_mobile=True, has_touch=True, reduced_motion="reduce",
                              timezone_id="America/Los_Angeles")
    offline.DATA['data/spots.json'] = dict(ports=[offline.PORT, dict(offline.PORT, n='Sample Cove',
                                                            lat=34.4, lon=-119.6)], spots=[])
    ctx.route("**/*", offline.serve)
    ctx.route_web_socket("**/*", lambda w: w.close())
    seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9",
                state=dict(port=0, planRange=10, screen="day", speed=20, hide=False))
    ctx.add_init_script(f"({offline.INIT})(localStorage.getItem('sfc.test') ? {{}} : {json.dumps(seed)});")
    p = ctx.new_page()
    p.clock.set_fixed_time(offline.NOW)
    p.set_default_timeout(10000)
    p.on("pageerror", lambda e: errors.append(str(e)))

    def open_card():
        if p.url == "about:blank":
            p.goto(offline.ORIGIN + "index.html#plan", wait_until="domcontentloaded")
        else:
            p.reload(wait_until="domcontentloaded")
        p.wait_for_selector("body[data-ready='1'] #hch-offline")
        if not p.locator("#boatGo").is_visible():
            p.locator("#hch-offline").tap()
        p.wait_for_selector("#boatGo")
        p.wait_for_timeout(350)

    def save():
        b = p.locator("#boatGo")
        b.tap()
        if b.get_attribute("data-armed") == "1":
            b.tap()
        p.wait_for_selector("#boatGo:enabled", timeout=30000)
        p.wait_for_timeout(280)

    open_card()
    assert p.locator("#boatGo").text_content() == "Save trip", "expected Save trip"
    save()
    first = p.evaluate("JSON.parse(localStorage['sfc.boat'])")
    assert first['port'] == 'Example Bay' and first['n'] and first['failed'] == 0, first
    old = p.evaluate("async () => (await (await caches.open('sfc-keep')).keys()).map(r => r.url)")
    assert len(old) == first['n']
    p.evaluate("""localStorage['sfc.state'] = JSON.stringify({...JSON.parse(localStorage['sfc.state']), port:1})""")
    open_card()
    p.evaluate("""failure => {
        window.limit = failure;
        if (failure !== 'full') return;
        const open = caches.open.bind(caches);
        caches.open = async key => {
            const c = await open(key);
            if (key === 'sfc-tiles2') c.put = async () => {throw new DOMException('Full', 'QuotaExceededError')};
            return c;
        };
    }""", failure)
    save()
    kept, either = p.evaluate("""async old => {
        const urls = async k => (await (await caches.open(k)).keys()).map(r => r.url);
        const protectedTiles = new Set(await urls('sfc-keep'));
        const anyTiles = new Set([...protectedTiles, ...await urls('sfc-tiles2')]);
        return [old.filter(u => protectedTiles.has(u)).length, old.filter(u => anyTiles.has(u)).length];
    }""", old)
    rec = p.evaluate("JSON.parse(localStorage['sfc.boat'])")
    print(f"{width} {failure} original protected {kept}/{len(old)}, in either cache {either}, receipt {rec['port']}, missing {rec.get('attempt', rec).get('failed')}")
    assert not errors, errors
    assert kept == len(old), "the last good map must remain protected"
    attempt = rec.pop("attempt")
    assert rec == first, "the last good trip must not be replaced on failure"
    assert attempt['port'] == 'Sample Cove' and attempt['failed'] > 0
    assert "Map partly saved" in p.locator("#hch-offline").inner_text()
    assert "Sample Cove" in p.locator("#boatTrip").inner_text()
    assert "Previous save · Example Bay" in p.locator("#boatTrip").inner_text()
    assert p.locator("#boatGo").text_content() == f"Retry {attempt['failed']} tiles"
    if width == 320:
        p.add_style_tag(content="#boatTrip *, #boatGo {font-size:24px!important}")
    p.locator("#boatTrip summary").first.tap()
    assert p.locator("#boatTrip").evaluate("""b => b.scrollWidth <= b.clientWidth + 1 &&
        [...b.querySelectorAll('summary'), document.querySelector('#boatGo')].every(e =>
          e.offsetHeight>=44 && e.clientWidth+1>=e.scrollWidth && e.getBoundingClientRect().right<=innerWidth+1)""")
    p.evaluate("window.limit = ''; window.pins = 0")
    open_card()
    assert "Map partly saved" in p.locator("#hch-offline").inner_text()
    save()
    complete = p.evaluate("JSON.parse(localStorage['sfc.boat'])")
    assert p.evaluate("window.pins") == attempt["failed"]
    assert complete["port"] == "Sample Cove" and complete["failed"] == 0 and "attempt" not in complete
    assert not errors, errors
    print("PASS", width, failure, "previous map, failed retry and replacement")
    ctx.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, failure in ((320, "full"), (390, "signal")):
            check_previous(browser, width, failure)
        browser.close()
