"""Touch hit targets for a catch beside chat and the sticky share picker.

    python3 tools/test_ipad_layout_fixes.py http://127.0.0.1:8796/
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import TimeoutError as PlaywrightTimeout, async_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/").rstrip("/") + "/"
ORIGIN = urlsplit(BASE)
FIX = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
GROUP = "J" * 22
CATCH_DRAFT = "Unfinished catch — first line\nSecond line with trailing space "
CHAT_DRAFT = "Unsaved chat — still typing… "
SHOTS = os.environ.get("IPAD_SHOTS")
RESULTS = []
HITS = """selectors => Object.fromEntries(selectors.map(selector => {
    const el = document.querySelector(selector), r = el.getBoundingClientRect();
    const hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    return [selector, el.contains(hit) ? true : (hit?.closest('[id]')?.id || false)];
}))"""


async def check(page, name, ok, details=None, *, screenshot=False):
    RESULTS.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (
        f" {json.dumps(details)}" if details is not None else ""), flush=True)
    if SHOTS and (screenshot or not ok):
        await page.screenshot(path=Path(SHOTS) / f"{name}.png")


async def open_app(browser, width, height, section):
    context = await browser.new_context(
        viewport={"width": width, "height": height}, is_mobile=True, has_touch=True,
        device_scale_factor=2, reduced_motion="reduce", service_workers="block",
        timezone_id="America/Los_Angeles",
    )
    writes = []

    async def route_request(route):
        request = route.request
        url = urlsplit(request.url)
        if (url.scheme, url.netloc) != (ORIGIN.scheme, ORIGIN.netloc):
            await route.abort("blockedbyclient")
        elif request.method != "GET":
            writes.append((request.method, url.path))
            await route.abort("blockedbyclient")
        elif url.path.startswith("/v1/"):
            await route.fulfill(status=503, json={"error": "Synthetic offline group"})
        else:
            await route.continue_()

    await context.route("**/*", route_request)
    await context.route_web_socket("**/*", lambda ws: ws.close())
    timestamp = int(FIX.timestamp() * 1000)
    spots = [{"id": f"test-{i}", "name": f"Test reef {i:02}", "type": "pin",
              "lat": 32.73 + .002 * i, "lon": -117.47 - .002 * i,
              "t": "2026-12-01T15:00:00Z"} for i in range(28)]
    crew = [{"i": GROUP, "k": "A" * 43, "j": "B" * 22, "m": "C" * 43,
             "mid": "D" * 22, "n": "Synthetic crew",
             "at": timestamp - 86400000, "own": True}]
    messages = {GROUP: [{"id": f"test-{i}", "ts": timestamp - (40 - i) * 60000,
                         "by": "Invented skipper", "x": f"Test message {i}"} for i in range(30)]}
    seed = {"test": "1", "portSet": "1", "ver": json.dumps("9.9.9"), "tipsSeen": "1"}
    seed.update({key: json.dumps(value) for key, value in {
        "state": {"port": 2, "mode": "gray", "speed": 20, "screen": "day"},
        "marks": spots, "crews": crew, "crewApi": BASE.rstrip("/"), "crewChat": messages,
        "crewMe": "Synthetic skipper",
    }.items()})
    await context.add_init_script(f"""if (!sessionStorage.getItem('ipad-layout-seeded')) {{
        for (const [key, value] of Object.entries({json.dumps(seed)})) {{
            localStorage.setItem('sfc.' + key, value);
        }}
        sessionStorage.setItem('ipad-layout-seeded', '1');
    }}""")
    page = await context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(8000)
    await page.clock.install(time=FIX)
    await page.goto(BASE + "#" + section, wait_until="domcontentloaded")
    await page.locator('body[data-ready="1"]').wait_for(state="attached", timeout=30000)
    await page.evaluate("document.fonts.ready.then(() => true)")
    return page, errors, writes


async def open_chat(page):
    await page.locator("#chPlus:visible, #hgrp .cwrow:visible").first.wait_for()
    if not await page.locator("#chPlus").is_visible():
        await page.locator("#hgrp .cwrow").first.tap()
        await page.locator("#cwChat").tap()


async def resize(page, width, height):
    await page.set_viewport_size({"width": width, "height": height})
    await page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")


async def tap_chat_target(page, selector, edge=False):
    point = await page.evaluate("""([selector, edge]) => {
        const button = document.querySelector(selector), box = button.getBoundingClientRect();
        const x = Math.round(edge ? box.right - 3 : (box.left + box.right) / 2);
        const y = Math.round((box.top + box.bottom) / 2);
        const hit = document.elementFromPoint(x, y);
        window.chatTap = null;
        document.addEventListener('click', event => {
            // Sample the genuine touch click without sending or dismissing either draft.
            event.preventDefault();
            event.stopImmediatePropagation();
            window.chatTap = {
                hit: button.contains(event.target),
                touch: event.isTrusted && event.sourceCapabilities?.firesTouchEvents,
                target: event.target.closest('[id]')?.id
            };
        }, {capture: true, once: true});
        return {x, y, hit: button.contains(hit), target: hit?.closest('[id]')?.id};
    }""", [selector, edge])
    await page.touchscreen.tap(point["x"], point["y"])
    await page.wait_for_function("window.chatTap !== null")
    tap = await page.evaluate("window.chatTap")
    return point["hit"] and tap["hit"] and tap["touch"], {"point": point, "tap": tap}


async def catch_chat_insets(page, notes, message):
    symmetric = (47, 47, 0, 22)
    clear = (0, 0, 0, 0)
    cases = [
        ("900x600-zero", 900, 600, clear, True),
        ("900x600-mixed", 900, 600, (14, 47, 24, 22), True),
        ("900x600-symmetric", 900, 600, symmetric, True),
        ("900x599-symmetric", 900, 599, symmetric, True),
        ("900x601-symmetric", 900, 601, symmetric, True),
        ("700x481-symmetric", 700, 481, symmetric, True),
        ("699x481-overlay", 699, 481, symmetric, False),
        ("700x480-overlay", 700, 480, symmetric, False),
        ("700x481-zero", 700, 481, clear, True),
    ]
    for name, width, height, insets, parallel in cases:
        await resize(page, width, height)
        await page.evaluate("""insets => {
            ['l', 'r', 't', 'b'].forEach((side, i) =>
                document.documentElement.style.setProperty('--safe-' + side, insets[i] + 'px'));
        }""", insets)
        await page.wait_for_timeout(180)
        geometry = await page.evaluate("""() => {
            const groups = document.querySelector('#hgrp');
            const card = document.querySelector('#crewCard').getBoundingClientRect();
            const form = document.querySelector('#logForm').getBoundingClientRect();
            return {gap: form.left - card.right, overflow: groups.scrollWidth - groups.clientWidth,
                    form: [form.left, form.right], card: [card.left, card.right]};
        }""")
        if parallel:
            fits = geometry["gap"] >= 15.9 and geometry["overflow"] <= 1
        else:
            left, right = geometry["form"]
            fits = geometry["gap"] < 0 and left == insets[0] and right == width - insets[1]
        await check(page, f"insets-{name}-layout", fits, geometry, screenshot=bool(insets[0]))
        if parallel:
            send, send_details = await tap_chat_target(page, "#chGo", edge=True)
            close, close_details = await tap_chat_target(page, "#crewCard .chhead [data-cx]")
            await check(page, f"insets-{name}-send-edge-touch", send, send_details)
            await check(page, f"insets-{name}-chat-close-touch", close, close_details)
        await check(page, f"insets-{name}-exact-drafts",
                    await notes.input_value() == CATCH_DRAFT
                    and await message.input_value() == CHAT_DRAFT)
    await resize(page, 900, 601)


async def catch_and_chat(browser):
    page, errors, writes = await open_app(browser, 1366, 920, "map")
    try:
        notes, message = page.locator("#lfNotes"), page.locator("#chText")
        await page.locator("#btnCatch").tap()
        await page.clock.run_for(850)  # The fast form ignores the opening tap's follow-up.
        await page.locator("#lfMore").tap()
        await notes.fill(CATCH_DRAFT)
        await page.locator("#brandHome").tap()
        await page.locator('#tiles [data-go="groups"]').tap()
        await open_chat(page)
        await message.fill(CHAT_DRAFT)

        selectors = ["#chPlus", "#chText", "#chGo", "#lfClose"]
        sizes = [(900, 601), (900, 600), (899, 601), (744, 1035), (700, 601), (900, 601)]
        for index, (width, height) in enumerate(sizes, 1):
            await resize(page, width, height)
            name = f"parallel-{index}-{width}x{height}"
            hits = await page.evaluate(HITS, selectors)
            await check(page, name, all(hit is True for hit in hits.values()), hits,
                        screenshot=(width, height) in [(900, 600), (899, 601)])
            await check(page, name + "-exact-drafts",
                        await notes.input_value() == CATCH_DRAFT
                        and await message.input_value() == CHAT_DRAFT)

        await catch_chat_insets(page, notes, message)
        before = await page.locator("#crewCard").bounding_box()
        await page.locator("#lfClose").tap()
        await notes.wait_for(state="hidden")
        after = await page.locator("#crewCard").bounding_box()
        await check(page, "parallel-close-restores-chat", after["width"] > before["width"]
                    and await message.input_value() == CHAT_DRAFT)
        await check(page, "parallel-reads-only", not errors and not writes, [errors, writes])
    finally:
        await page.context.close()


async def share_footer(browser):
    page, errors, writes = await open_app(browser, 1024, 1268, "groups")
    try:
        await open_chat(page)
        await page.locator("#chPlus").tap()
        await page.locator('#chShare [data-sh="s"]').tap()
        await page.locator("#shList .shpick").first.tap()
        next_button = page.locator("#shNext")
        count = page.locator("#shN")
        review = page.get_by_text("Check first", exact=True)
        cases = [
            ("portrait-top", 1024, 1268, 0, 0),
            ("portrait-middle", 1024, 1268, 0, 0.4),
            ("below-zoom-width", 999, 1268, 0, 0),
            ("safe-area", 1024, 1268, 20, 0),
            ("landscape", 1366, 920, 0, 0),
            ("rotate-back", 1024, 1268, 0, 0),
        ]
        for name, width, height, safe_bottom, fraction in cases:
            await resize(page, width, height)
            await page.evaluate("""([safeBottom, fraction]) => {
                document.documentElement.style.setProperty('--safe-b', safeBottom + 'px');
                const groups = document.querySelector('#hgrp');
                groups.scrollTop = fraction * (groups.scrollHeight - groups.clientHeight);
            }""", [safe_bottom, fraction])
            # Let the compositor catch up with the resized, scrolled touch targets.
            await page.wait_for_timeout(180)
            hit = await next_button.evaluate("""button => {
                const r = button.getBoundingClientRect(), bar = document.querySelector('#hbar');
                const barTop = bar.getBoundingClientRect().top;
                const x = Math.round(r.left + r.width * .75), y = Math.floor(r.bottom - 1);
                const atEdge = document.elementFromPoint(x, y);
                return {x, y, center: Math.round((r.top + r.bottom) / 2),
                    edge: button.contains(atEdge), overlap: r.bottom - barTop,
                    target: atEdge?.closest('[id]')?.id};
            }""")
            # Keep the near-edge control inside the subpixel clearance at 999 px.
            hit["touchY"] = hit["y"] - 2 if width == 999 else hit["y"]
            await check(page, f"share-{name}-edge",
                        hit["edge"] and hit["overlap"] <= 1 and await count.inner_text() == "1 of 28 picked",
                        hit, screenshot=name in ("portrait-top", "portrait-middle"))
            await page.touchscreen.tap(hit["x"], hit["touchY"])
            try:
                await review.wait_for(timeout=750)
                opened = True
            except PlaywrightTimeout:
                opened = False
            await check(page, f"share-{name}-edge-touch-opens-review", opened)
            if not opened:
                await page.touchscreen.tap(hit["x"], hit["center"])
                await review.wait_for()
                await check(page, f"share-{name}-center-touch-control", await review.is_visible())
            await page.locator("#shBack").tap()
            await next_button.wait_for()
            await check(page, f"share-{name}-selection-restored", await count.inner_text() == "1 of 28 picked")
        await check(page, "share-reads-only", not errors and not writes, [errors, writes])
    finally:
        await page.context.close()


async def main():
    if ORIGIN.scheme != "http" or ORIGIN.hostname != "127.0.0.1" or ORIGIN.path != "/":
        raise SystemExit("Use the loopback fixture server at http://127.0.0.1:PORT/.")
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(args=[
            "--proxy-server=http://127.0.0.1:1",
            f"--proxy-bypass-list=<-loopback>;{ORIGIN.netloc}",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            "--disable-background-networking", "--disable-quic",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        ])
        print(f"Chromium {browser.version}, fixture {BASE}", flush=True)
        try:
            await catch_and_chat(browser)
            await share_footer(browser)
        finally:
            await browser.close()
    failures = RESULTS.count(False)
    print(f"{sum(RESULTS)} passed, {failures} failed", flush=True)
    return bool(failures)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
