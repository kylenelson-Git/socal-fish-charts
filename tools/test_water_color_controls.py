"""Check the active water layer's controls and date, and generic location help, on a phone."""
import json
import sys
from pathlib import Path
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright

from map_waits import until

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)


def exercise(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True,
                              has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
    page = ctx.new_page()
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.set_fixed_time(FIX)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(
        json={"features": []}, headers={"Access-Control-Allow-Origin": "*"}))
    seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9", lastBackup=int(FIX.timestamp()*1000),
                state=dict(port=2, mode="temps", ov="temp", screen="day", breaks=True, iso=True))
    page.add_init_script(f"for(const [k,v] of Object.entries({json.dumps(seed)})) localStorage.setItem('sfc.'+k,JSON.stringify(v))")
    page.goto(BASE + "index.html#map", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1'] #btnLayers")
    until(page, "() => sfcT.layers.ready()", timeout=10000)
    page.locator("#btnLayers").tap()
    page.locator("#ovPick [data-ov=chl]").tap()
    until(page, "() => sfcT.S.ov === 'chl'", timeout=10000)
    stamp = page.locator("#stamp")
    lines = page.locator("#tempOpts [data-opt=lBreaks], #tempOpts [data-opt=lIso]")
    page.wait_for_timeout(400)
    print("Water color", stamp.inner_text(), stamp.get_attribute("aria-label"))
    yield "no temperature lines lit in Water color", lines.count() == 2 and all(
        b.get_attribute("aria-pressed") == "false" and "on" not in (b.get_attribute("class") or "").split()
        and (b.is_disabled() or not b.is_visible()) for b in lines.all())
    # The pinned Dec 11 build has a Dec 7 water-color map and Dec 9 temperatures.
    yield "water-color label and accessible date", all("color" in label.lower() and "Dec 7" in label
        and "Temps" not in label for label in (stamp.inner_text(), stamp.get_attribute("aria-label")))
    page.locator("#ovPick [data-ov=temp]").tap()
    page.wait_for_timeout(400)
    yield "temperature date and preferences restored", "Temps Dec 9" in stamp.inner_text() and all(
        b.is_enabled() and b.get_attribute("aria-pressed") == "true" for b in lines.all())
    page.locator("#optClose").tap()
    page.locator("#setLoc").evaluate("el=>el.click()")
    why = page.locator("#locCard .why").inner_text()
    print("Location", why[:156])
    yield "generic location help lists available features", "anchor" not in why.lower() and "record a track" in why
    # Yesterday's color on a chart saved 25 hours ago. Even with no marine
    # warning, the phone has not checked whether a newer chart is available.
    saved = json.loads((Path(__file__).resolve().parents[1] / "web/data/app.json").read_text())
    saved["built"] = "2026-12-10T19:15:00Z"
    saved["chl"]["days"][-1] = "Dec 10"
    page.route("**/data/app.json*", lambda r: r.fulfill(json=saved, headers={"X-SFC-Saved": "1"}))
    page.add_init_script("Object.defineProperty(navigator,'onLine',{get:()=>false})")
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1'] #btnLayers")
    until(page, "() => sfcT.layers.ready()", timeout=10000)
    page.locator("#btnLayers").tap()
    page.locator("#ovPick [data-ov=chl]").tap()
    until(page, "() => sfcT.S.ov === 'chl'", timeout=10000)
    page.wait_for_timeout(400)
    visible, spoken = stamp.inner_text(), stamp.get_attribute("aria-label")
    print("Offline with old chart", visible, spoken)
    yield "unchecked chart keeps the age of yesterday's color", all(
        "Color Dec 10" in t and "1 day old" in t for t in (visible, spoken)) and "adv" in stamp.get_attribute("class").split()
    yield "no page errors", not errors
    if errors:
        print(errors)
    ctx.close()


if __name__ == "__main__":
    with sync_playwright() as api:
        browser = api.chromium.launch(args=["--disable-background-networking"])
        results = []
        try:
            for name, ok in exercise(browser):
                print("PASS" if ok else "FAIL", name, flush=True)
                results.append(ok)
        finally:
            browser.close()
        raise SystemExit(int(not all(results)))
