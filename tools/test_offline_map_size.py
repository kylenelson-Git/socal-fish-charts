"""Offline map updates with synthetic tiles, real Cache Storage and no network."""
import json

from playwright.sync_api import sync_playwright

from test_offline_spot_coverage import DATA, FAR, INIT, NEAR, NOW, ORIGIN, PORT, serve


def exercise(browser):
    other = dict(PORT, n="Second Bay", lon=-119.6)
    DATA["data/spots.json"] = dict(ports=[PORT, other], spots=[])
    ctx = browser.new_context(offline=True, service_workers="block", viewport=dict(width=390, height=844),
                              is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles")
    ctx.route("**/*", serve)
    ctx.route_web_socket("**/*", lambda w: w.close())
    seed = dict(lastBackup=int(NOW.timestamp()*1000), test=1, portSet=1, tipsSeen=1, ver="9.9.9", marks=[FAR, NEAR],
                state=dict(port=0, planRange=40, screen="day", speed=20, hide=False))
    ctx.add_init_script(f"({INIT})(localStorage.getItem('sfc.test') ? {{}} : {json.dumps(seed)});" + """
        const getTile = window.fetch, openCache = caches.open.bind(caches), write = Storage.prototype.setItem;
        window.requested = [];
        window.fetch = (u,o) => {
          if (o?.sfcPin) requested.push(new URL(u,location.href).href);
          if (o?.sfcPin && window.limit === 'stall' && requested.length > 12) return new Promise(() => {});
          return getTile(u,o);
        };
        caches.open = async key => {
          const c = await openCache(key), put = c.put.bind(c);
          if (key === 'sfc-keep') c.put = (u,r) => {
            if (window.limit === 'quota' && ++window.puts > 4) throw new DOMException('Full','QuotaExceededError');
            return put(u,r);
          };
          if (key === 'sfc-keep' && window.limit === 'cleanup')
            c.delete = () => { throw new Error('interrupted cleanup'); };
          return c;
        };
        Storage.prototype.setItem = function(k,v) {
          if (k === 'sfc.boat' && window.limit === 'record') throw new DOMException('Full','QuotaExceededError');
          return write.call(this,k,v);
        };
    """)
    p = ctx.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.clock.set_fixed_time(NOW)
    btn = p.locator("#boatGo")

    def open_card():
        p.set_default_timeout(8000)
        if p.url == "about:blank":
            p.goto(ORIGIN + "index.html#plan", wait_until="domcontentloaded")
        else:
            p.reload(wait_until="domcontentloaded")
        p.wait_for_selector("body[data-ready='1'] #hch-offline")
        if not btn.is_visible():
            p.locator("#hch-offline").tap()
        btn.wait_for()

    def snapshot():
        raw, keys = p.evaluate("""async () => [localStorage.getItem('sfc.boat'),
          (await (await caches.open('sfc-keep')).keys()).map(k=>k.url)]""")
        return raw, set(keys)

    def save(mode=""):
        p.evaluate("""m=>{window.limit=m; pins=0; requested=[]; window.puts=0;
          document.querySelector('#toast').textContent=''}""", mode)
        btn.tap()
        p.wait_for_selector("#boatGo:enabled", timeout=60000)
        if btn.get_attribute("data-armed") == "1":
            btn.tap()
            p.wait_for_selector("#boatGo:enabled", timeout=60000)
        msg = p.locator("#toast").text_content()
        urls = p.evaluate("requested")
        assert len(urls) == len(set(urls)) <= 1200, len(urls)
        return msg, set(urls)

    def distance(nm, port=0):
        p.evaluate("i=>{sfcT.S.port=i}", port)
        p.select_option("#planRange", str(nm), force=True)

    open_card()
    save()
    raw, original = snapshot()
    assert json.loads(raw)["nm"] == 40 and len(original) > 1000
    original_mb = json.loads(raw)["mb"]
    p.locator("#planTrip [data-trip=half]").evaluate("e=>e.click()")
    assert p.evaluate("sfcT.S.planRange") == 10
    label = btn.text_content()
    note = p.locator("#boatRange").inner_text()
    msg, requested = save()
    raw, after = snapshot()
    print("40 nm → Half day → Update", label, note, msg, "lost", len(original - after))
    yield "40 nm kept including its outer tiles", json.loads(raw)["nm"] == 40 and original <= after
    yield "button, note, card and result agree", all("40 nm" in s for s in (
        label, note, msg, p.locator("#hch-offline").inner_text()))
    yield "no repeat downloads", not requested
    yield "card still names the whole saved size", (
        json.loads(raw)["mb"] == original_mb and f"{original_mb} MB" in p.locator("#hch-offline").inner_text())
    distance(50)
    msg, requested = save()
    raw, expanded = snapshot()
    rec = json.loads(raw)
    print("40 → 50", len(requested), "new,", len(expanded), "kept")
    yield "50 nm with full detail, counting only new tiles", (
        rec["nm"] == 50 and rec["z"] == 12 and rec["n"] == len(expanded) > 1200 and
        original < expanded and requested == expanded - after and "50 nm" in msg)

    yield "50 nm card includes old and new tiles", rec["mb"] > original_mb
    # Start a small map with close-ups across the entire area. Isolate each
    # failure from the next even when testing a version that destroys the map.
    for mode, port in [("signal", 0), ("quota", 0), ("signal", 1), ("record", 1), ("unknown", 1)]:
        p.evaluate("""async()=>{localStorage.removeItem('sfc.boat'); await caches.delete('sfc-keep');
          await caches.delete('sfc-tiles2')}""")
        distance(10)
        save()
        before = snapshot()
        distance(20, port)
        if port:
            assert btn.text_content() == "Save for offline"
        msg, _ = save(mode)
        open_card()
        yield f"{mode}, port {port}: original record and tiles after reopening", (
            before == snapshot() and " nm around " not in msg)
    distance(40)
    msg, requested = save()
    raw, grown = snapshot()
    yield "10 → 40 keeps every old close-up", (
        json.loads(raw)["nm"] == 40 and before[1] < grown and requested == grown - before[1] and len(grown) > 1200)
    # Closing the page does not run JS cleanup. Let some new tiles reach disk first.
    distance(10, 1)
    p.evaluate("window.limit='stall'; requested=[]")
    btn.tap()
    if btn.get_attribute("data-armed") == "1":
        btn.tap()
    p.evaluate("""async () => { for(let i=0;i<200 && requested.length<16;i++) await new Promise(r=>setTimeout(r,20)); }""")
    assert p.evaluate("requested.length") == 16
    assert snapshot()[0] == raw and snapshot()[1] > grown
    p.close()
    p = ctx.new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.clock.set_fixed_time(NOW)
    btn = p.locator("#boatGo")
    open_card()
    distance(40)
    msg, requested = save()
    recovered, actual = snapshot()
    print("Close mid-replacement and update original harbor:", len(actual - grown), "extra tiles")
    yield "interrupted second harbor adds nothing to the first", (
        actual == grown and not requested and json.loads(recovered)["n"] == len(grown) and
        json.loads(recovered)["mb"] == json.loads(raw)["mb"])
    distance(10, 1)
    assert btn.text_content() == "Save for offline"
    msg, requested = save()
    raw, replaced = snapshot()
    yield "successful harbor change replaces previous area", (
        json.loads(raw)["port"] == other["n"] and "10 nm around Second Bay saved" in msg and
        requested == replaced - grown and len(replaced) < len(grown) and bool(grown - replaced))
    distance(10)
    msg, _ = save("cleanup")
    committed, not_clean = snapshot()
    assert json.loads(committed)["port"] == PORT["n"] and not_clean > before[1]
    open_card()
    distance(10)
    msg, requested = save()
    recovered, actual = snapshot()
    yield "cleanup failure after commit protects only the new map on retry", (
        not requested and actual == before[1] and json.loads(recovered)["n"] == len(actual))
    yield "no page errors", not errors
    if errors:
        print(errors)
    ctx.close()


if __name__ == "__main__":
    with sync_playwright() as api:
        browser = api.chromium.launch(args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"])
        results = []
        try:
            for name, ok in exercise(browser):
                print("PASS" if ok else "FAIL", name, flush=True)
                results.append(ok)
        finally:
            browser.close()
        raise SystemExit(int(not all(results)))
