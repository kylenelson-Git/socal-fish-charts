"""Check long messages at phone widths. Run through tools/run_gate.py --only toast_wrap.py."""
import os
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright


def check(browser, base, width, height):
    page = browser.new_page(viewport={"width": width, "height": height}, is_mobile=True,
                            has_touch=True, device_scale_factor=2, service_workers="block")
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
    page.add_init_script("localStorage.setItem('sfc.test','1'); localStorage.setItem('sfc.tipsSeen','1')")
    page.goto(base, wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1']", state="attached")
    page.evaluate("""() => document.querySelector('[data-sd-pick="nv"]').click()""")
    page.wait_for_function("() => (document.documentElement.dataset.sd === 'nv')")
    page.evaluate("document.fonts.ready")
    message = 'Open this invitation link: https://example.invalid/#crew=' + 'sample' * 38
    metrics = page.evaluate("""text => {
        sfcT.say(text, 10000);
        const note = document.querySelector('#toast'), box = note.getBoundingClientRect();
        return [document.documentElement.scrollWidth, note.scrollWidth, note.clientWidth,
                box.left, box.right, box.top, box.bottom, note.textContent === text, note.checkVisibility()];
    }""", message)
    if os.environ.get("TOAST_SHOTS"):
        page.screenshot(path=Path(os.environ["TOAST_SHOTS"]) / f"{width}.png")
    page.close()
    doc, content, inside, left, right, top, bottom, intact, visible = metrics
    ok = (doc <= width + 1 and content <= inside + 1 and 0 <= left < right <= width + 1
          and 0 <= top < bottom <= height + 1 and intact and visible)
    print("PASS" if ok else "FAIL", width, metrics)
    return ok


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        results = [check(browser, sys.argv[1], w, h) for w, h in ((320, 568), (390, 844))]
        browser.close()
        sys.exit(0 if all(results) else 1)
