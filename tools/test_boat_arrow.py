"""Boat icon, displayed direction and position warnings. Pass a loopback web/ URL.
All data, GPS samples and clipboard writes are local to a fresh browser context.
"""
import asyncio
import base64
import datetime as dt
import json
import sys
from urllib.parse import urlsplit

from playwright.async_api import async_playwright


NOW = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)
# A synthetic square of water. The target is southeast, never the default heading.
LAT, LON = 33.4445, -117.699
GRID = base64.b64encode(bytes([70]) * (241 * 241)).decode()
CHART = dict(built="2026-12-11T20:00:00Z", days=["Dec 11"], sdays=[],
             grid=dict(lat0=33.19, lon0=-117.94, res=.002, nx=241, ny=241),
             temp="t8:" + GRID, depth="q8:" + GRID, land=[], rings=[], brk=[],
             contFm=[], range=[58, 68], buoys=[], stats={},
             headline=dict(h1="Test chart", lede="", buoyEnd="Dec 11"))
PORT = dict(n="Test Cove", lat=33.45, lon=-117.68, out=0, tide=None, z=["PZZ655"])
DATA = {"app": CHART, "chart": CHART, "spots": dict(ports=[PORT], spots=[]),
        "mpa": dict(areas=[]), "pipes": dict(pipes=[]),
        "storms": dict(v=1, built=CHART["built"], storms=[])}

INIT = """
(() => {
  if (!localStorage.getItem('sfc.test')) {
    Object.assign(localStorage, {'sfc.test':'1','sfc.portSet':'1','sfc.tipsSeen':'1',
      'sfc.ver':'"9.9.9"','sfc.lastBackup':String(Date.now()),
      'sfc.state':JSON.stringify({port:0,mode:'temps',ov:'temp',navDash:false,speed:20})});
  }
  const watches = new Map();
  let id = 0;
  const gps = {
    watchPosition(ok, bad) { watches.set(++id, [ok, bad]); return id; },
    clearWatch(k) { watches.delete(k); },
    getCurrentPosition(ok, bad) { queueMicrotask(() => bad?.({code:2})); }
  };
  Object.defineProperty(navigator,'geolocation',{value:gps});
  window.copies = [];
  Object.defineProperty(navigator,'clipboard',{value:{writeText:async text => copies.push(text)}});
  window.watchCount = () => watches.size;
  // Deliver to one watch. Registration order reverses across the two scenarios.
  window.oneFix = (index,fix) => {
    if(watches.size!==2) throw Error('Expected two GPS consumers');
    const [ok,bad]=[...watches.values()][index];
    if(fix) ok(fix); else bad({code:2});
  };
  window.deliver = (coords, age = 0, latestOnly = false) => {
    if (!watches.size) throw Error('No GPS consumer');
    const fix = {coords,timestamp:Date.now()-age};
    if (coords) window.replayFix = changed => {
      const replay = changed ? {...fix, coords:{...coords, latitude:coords.latitude + .001, speed:5, heading:270}} : fix;
      for (const [ok] of watches.values()) ok(replay);
    };
    for (const [ok,bad] of [...watches.values()].slice(latestOnly ? -1 : 0)) coords ? ok(fix) : bad({code:2});
  };
})();
"""

# Inspect the painted SVG, not just the class or the reported course.
ICON = """() => {
  const all = document.querySelectorAll('.boat'), e = all[0];
  if (!e) return {count:0};
  const visible = sel => {
    const n = e.querySelector(sel);
    return !!n && n.checkVisibility({opacityProperty:true,visibilityProperty:true})
      && n.getBoundingClientRect().width > 0;
  };
  const s = e.querySelector('svg'), m = new DOMMatrix(getComputedStyle(s).transform);
  const degrees = (Math.round(Math.atan2(m.b,m.a)*180/Math.PI)+360)%360;
  return {count:all.length,arrow:visible('.arrow'),dot:visible('.dot'),
          degrees,cog:e.dataset.cog};
}"""

# Compare a held position with the same stationary live position. Ignore rotation,
# Leaflet placement and the pulse animation. Do not prescribe a particular colour.
APPEARANCE = """() => {
  const e = document.querySelector('.boat');
  const style = s => [s.opacity,s.visibility,s.display,s.fill,s.stroke,s.strokeDasharray,
    s.filter,s.backgroundColor,s.border,s.boxShadow,s.content];
  const pseudo = (n, which) => {
    const s = getComputedStyle(n,which);
    return s.content === 'none' || s.display === 'none' ? null : style(s);
  };
  return [e,...e.querySelectorAll('*:not(.pulse)')]
    .filter(n => n.checkVisibility({opacityProperty:true,visibilityProperty:true}))
    .map(n => [style(getComputedStyle(n)),pseudo(n,'::before'),pseudo(n,'::after'),
               n.childElementCount ? '' : n.textContent.trim()]);
}"""


async def run(browser, base):
    if urlsplit(base).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("A loopback URL is required")
    base = base.rstrip("/") + "/"
    ctx = await browser.new_context(service_workers="block", is_mobile=True, has_touch=True,
                                    viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    timezone_id="America/Los_Angeles", reduced_motion="reduce")
    errors, failed = [], []
    passed = 0

    async def serve(route):
        url = route.request.url
        if not url.startswith(base):
            return await route.abort()
        path = urlsplit(url[len(base):]).path
        if path.startswith("data/"):
            key = path[5:].removesuffix(".json")
            if key in DATA:
                return await route.fulfill(json=DATA[key])
            return await route.abort()
        if path.endswith((".js", ".css", ".html", ".woff2", ".svg", ".png", ".webp", ".webmanifest")):
            return await route.continue_()
        await route.abort()

    def check(name, ok, detail=None):
        nonlocal passed
        if ok:
            passed += 1
        else:
            failed.append(name)
        print("PASS" if ok else "FAIL", name, "" if detail is None else json.dumps(detail))

    async def icon(name, deg, cog="", arrow=True):
        b = await p.evaluate(ICON)
        check(name, b["count"] == 1 and b["arrow"] == arrow and b["dot"] != arrow
              and b["cog"] == cog and (not arrow or b["degrees"] == deg), b)

    async def fix(speed=0, heading=None, acc=6, north=0, age=0):
        coords = dict(latitude=LAT + north / 111200, longitude=LON,
                      speed=speed, heading=heading, accuracy=acc)
        await p.evaluate("a => deliver(...a)", [coords, age])

    async def replays(label, live, direction):
        for changed in (False, True):
            case = label + (" changed position" if changed else " identical fix")
            await p.evaluate("changed => replayFix(changed)", changed)
            check(case + " keeps the GPS warning", "GPS lost. Wait for a current position before using these numbers." in await p.inner_text("#navSub"))
            check(case + " keeps the uncertain marker", live != await p.evaluate(APPEARANCE))
            await icon(case + " gives no new course", direction)

    async def watches(n):
        await p.wait_for_function("n => watchCount() === n", arg=n)

    async def goto():
        await p.evaluate("sfcT.map.fire('click',{latlng:L.latLng(33.4115,-117.692)});0")
        await p.locator("#goIt").tap()
        await p.wait_for_selector("#navbar")

    async def end():
        await p.locator("#navEnd").tap()
        await p.wait_for_selector("#navAskDo")
        await p.clock.fast_forward(600)  # the confirmation ignores the first half-second
        await p.locator("#navAskDo").tap()
        await p.wait_for_selector("#navbar", state="hidden")

    async def track():
        await p.locator("#btnLayers").tap()
        await p.locator("#btnTrack").tap()
        await p.wait_for_selector("#recPill")

    async def stop():
        await p.locator("#recPill").tap()
        await p.locator("#recPill.confirm").tap()
        await p.wait_for_selector("#recPill", state="hidden")

    async def card(name, reason, tag, deg):
        await p.evaluate("a => { sfcT.map.stop().setView(a,13,{animate:false}) }", [LAT, LON])
        before = await p.evaluate("copies.length")
        await p.locator(".boat").tap()
        await p.wait_for_selector("#readout.me #meGo")
        text = await p.inner_text("#readout.me")
        check(name + " held", "Not copied" in text and reason in text and "Copy anyway" in text
              and await p.evaluate("copies.length") == before, text)
        await icon(name + " card open", deg)
        await p.locator("#meGo").tap()
        copies = await p.evaluate("copies")
        check(name + " tagged copy", len(copies) == before + 1 and tag in copies[-1])
        await p.locator("#meX").tap()

    try:
        await ctx.route("**/*", serve)
        await ctx.route_web_socket("**/*", lambda ws: ws.close())
        await ctx.add_init_script(INIT)
        p = await ctx.new_page()
        p.set_default_timeout(7000)
        p.on("pageerror", lambda exc: errors.append(str(exc)))
        await p.clock.install(time=NOW)
        await p.goto(base + "index.html#map", wait_until="domcontentloaded")
        await p.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        await p.wait_for_function("() => (!!window.sfcT?.map)")
        await p.locator("#btnLocate").tap()
        await watches(1)
        await fix()
        await icon("Locate alone stopped", 0, arrow=False)
        await p.locator("#btnLocate").tap()
        await watches(0)
        await track()
        await watches(1)
        await icon("Track last seen before first live fix", 0)
        seen = await p.evaluate(APPEARANCE)
        await card("last seen", "last seen", "GPS from", 0)
        await fix()
        await icon("Track no direction ever", 0)
        live = await p.evaluate(APPEARANCE)
        check("last seen visually distinct from live", seen != live)
        await fix(5, 270)
        await icon("Track moving west", 270, "270")
        await fix(.2, 35)
        await icon("Track slow", 270)
        await fix()
        await icon("Track stopped", 270)
        await p.clock.fast_forward(3000)
        await fix(None, None, north=3)
        await icon("Track small anchor jump", 270)
        await fix(5, None)
        await icon("Track underway without direction", 270)
        await fix(0, None, acc=15)
        await p.clock.fast_forward(3000)
        await fix(None, None, acc=15, north=8)  # inside the accuracy radius
        await icon("Track anchor drift inside GPS uncertainty", 270)
        await fix(5, 270)
        await fix()
        live = await p.evaluate(APPEARANCE)
        await p.evaluate("deliver(null)")
        check("Track error ring", await p.eval_on_selector(".boat .pulse",
              "e => getComputedStyle(e).borderStyle === 'dashed' && getComputedStyle(e).opacity === '1'"))
        await icon("Track GPS error", 270)
        check("Track lost visually distinct from live", live != await p.evaluate(APPEARANCE))
        await fix()
        await p.clock.fast_forward(65000)
        await icon("Track old GPS", 270)
        check("Track still warns no GPS", "no GPS" in await p.inner_text("#recPill"))
        await stop()
        await watches(0)
        check("Track ended", await p.locator(".boat").count() == 0)

        await p.reload(wait_until="domcontentloaded")
        await p.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        await goto()
        await watches(1)
        await fix()
        await icon("Go To no direction ever, north not target", 0)
        await fix(5, 90)
        await icon("Go To measured east", 90, "90")
        # A heading at zero speed cannot turn the icon, even while the
        # navigation panel's smoothed speed still exceeds its moving threshold.
        await fix(0, 270)
        await icon("Go To immediate stop with spurious heading", 90)
        await fix(5, 90)
        await fix(5, None)
        await icon("Go To direction lost underway", 90)
        await fix(0, None)
        await icon("Go To stopped", 90)
        await p.clock.fast_forward(3000)
        await fix(None, None, north=3)
        await icon("Go To small anchor jump", 90)
        await fix(.2, 270)
        await icon("Go To slow", 90)
        await fix(0, None, acc=15)
        await p.clock.fast_forward(3000)
        await fix(None, None, acc=15, north=8)
        await icon("Go To anchor drift inside GPS uncertainty", 90)
        await p.clock.fast_forward(2000)
        await fix(5, None, north=508)
        await icon("Go To impossible displacement", 90)
        await fix(33.5, 310)
        await icon("Go To rejected speed spike", 90)
        await fix(5, 90)
        await p.clock.fast_forward(30000)
        await p.evaluate("deliver(null)")
        await p.clock.fast_forward(10000)
        await fix(None, None, north=15)
        await icon("Go To GPS timeout cannot create movement", 90)
        await fix(5, 90)
        await p.clock.fast_forward(5000)
        await p.evaluate("deliver(null)")
        await p.clock.fast_forward(5000)
        await fix(None, None, north=15)
        await icon("Go To short outage cannot create movement", 90)
        await p.clock.fast_forward(15000)
        await fix(5, 90, age=10000)
        await fix(None, None, north=20)
        await icon("Two good fixes use GPS time despite batched delivery", 0, "0")
        await fix(5, 90)
        for offset in range(5, 31, 5):
            await p.clock.fast_forward(1000)
            await fix(None, None, north=offset)
        check("Sustained movement with frequent fixes updates direction",
              (await p.evaluate(ICON))["degrees"] == 0)
        await p.clock.fast_forward(1500)  # give the return from 30 m to 8 m its own GPS time
        await fix(0, None, north=8)  # isolate subsequent controls from derived course
        await fix(5, 90)
        await fix()
        live = await p.evaluate(APPEARANCE)
        await p.clock.fast_forward(125000)
        await icon("Go To GPS aged without a callback", 90)
        check("old panel", "2 minutes old" in await p.inner_text("#navSub"))
        check("aged visually distinct from live", live != await p.evaluate(APPEARANCE))
        await card("old", "2 minutes old", "GPS from", 90)
        await fix(acc=170)
        check("rough panel", "rough" in await p.inner_text("#navSub"))
        await card("rough", "±170 m", "rough GPS", 90)
        await fix()
        live = await p.evaluate(APPEARANCE)
        await p.evaluate("deliver(null)")
        await icon("Go To GPS error", 90)
        check("lost panel", "GPS lost. Wait for a current position before using these numbers." in await p.inner_text("#navSub"))
        check("lost visually distinct from live", live != await p.evaluate(APPEARANCE))
        await replays("Go To alone", live, 90)
        await fix(5, 270, age=9000)
        check("Older callback keeps the GPS warning", "GPS lost. Wait for a current position before using these numbers." in await p.inner_text("#navSub"))
        await icon("Old callback cannot turn the arrow", 90)
        await card("lost", "stopped answering", "GPS from", 90)
        await fix()
        check("live appearance returns", live == await p.evaluate(APPEARANCE))
        await fix(5, 90)
        await icon("heading before reload", 90, "90")
        await p.reload(wait_until="domcontentloaded")
        await p.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        await watches(1)
        await p.wait_for_selector("#navbar")
        check("course resumed without invented position",
              "Waiting for GPS" in await p.inner_text("#navSub") and not await p.locator(".boat").count())
        await fix()
        # A build with no retained direction may legitimately start north again.
        resumed = await p.evaluate(ICON)
        check("first stationary fix after reload", resumed["count"] == 1 and resumed["arrow"]
              and not resumed["dot"] and resumed["cog"] == "" and resumed["degrees"] in (0, 90), resumed)

        for first in ("Track", "Go To"):
            if first == "Go To":
                await track()
                await goto()
            else:
                await track()
            await watches(2)
            await fix(5, 180)
            await icon(first + " ends first, both moving", 180, "180")
            await fix()
            await icon(first + " ends first, both stopped", 180)
            live = await p.evaluate(APPEARANCE)
            await p.evaluate("deliver(null)")
            await replays(first + " ends first", live, 180)
            await p.clock.fast_forward(1500)
            await fix()
            check(first + " ends first, fresh fix restores panel and marker",
                  "Waiting for GPS" not in await p.inner_text("#navSub") and "GPS lost" not in await p.inner_text("#navSub") and live == await p.evaluate(APPEARANCE))
            # Track has a newer fix when both watches lose GPS. Go To must
            # not resume steering on a replay of that pre-loss measurement.
            nav = 0 if first == "Track" else 1
            track_id = 1 - nav
            await p.clock.fast_forward(1500)
            sample = dict(coords=dict(latitude=LAT, longitude=LON, speed=5, heading=180, accuracy=6),
                          timestamp=await p.evaluate("Date.now()"))
            async def send(index, value):
                await p.evaluate("a => oneFix(...a)", [index, value])
            await send(track_id, sample)
            await icon(first+" ends first, Track leads", 180, "180")
            for index in (0, 1):
                await send(index, None)
            for changed in (False, True):
                replay = dict(sample, coords=dict(sample["coords"], heading=270, latitude=LAT+.001)) if changed else sample
                await send(nav, replay)
                label = first + " ends first, staggered replay " + ("changed" if changed else "identical")
                check(label + " keeps GPS warning", "GPS lost. Wait for a current position before using these numbers." in await p.inner_text("#navSub"))
                await icon(label + " gives no course", 180)
            await p.clock.fast_forward(1500)
            # Track alone recovered, then both watches lost GPS again.
            second = dict(sample, timestamp=await p.evaluate("Date.now()"))
            await send(track_id, second)
            for index in (1, 0):
                await send(index, None)
            await send(nav, second)
            check(first+" ends first, second loss blocks replay",
                  "GPS lost. Wait for a current position before using these numbers." in await p.inner_text("#navSub"))
            await icon(first+" ends first, second replay gives no course", 180)
            await p.clock.fast_forward(1500)
            fresh = dict(sample, timestamp=await p.evaluate("Date.now()"))
            for index in (1, 0):
                await send(index, fresh)
            check(first+" ends first, same new fix reaches both watches",
                  "Waiting for GPS" not in await p.inner_text("#navSub") and "GPS lost" not in await p.inner_text("#navSub"))
            await icon(first+" ends first, fresh course returns", 180, "180")
            await p.clock.fast_forward(1000)
            await fix()
            if first == "Track":
                await stop()
            else:
                await end()
            await watches(1)
            await icon(first + " ended, other still active", 180)
            await fix()
            await icon(first + " ended, next stopped fix", 180)
            if first == "Track":
                await end()
            else:
                await stop()
            await watches(0)
            check(first + " ended first, both ended", not await p.locator(".boat").count())

        await p.locator("#btnLocate").tap()
        await watches(1)
        await fix(5, 0)
        await icon("Locate alone moving north", 0, "0")
        await fix()
        await icon("Locate alone still uses dot", 0, arrow=False)
        await track()
        await watches(2)
        await fix()
        await icon("Locate with Track", 0)
        await p.evaluate("deliver(null, 0, true)")  # only Track loses GPS
        await stop()
        await watches(1)
        await icon("Locate alone again immediately", 0, arrow=False)
        await p.evaluate("replayFix(true)")
        await icon("Locate alone keeps its own update rules", 270, "270")
        await p.locator("#btnLocate").tap()
        await watches(0)
        await p.locator("#btnLocate").tap()
        await watches(1)
        await fix()
        await p.clock.fast_forward(125000)
        await track()
        await watches(2)
        await p.locator("#btnLocate").tap()
        await watches(1)
        await icon("Track keeps old position when Locate ends", 0)
        await stop()
        await watches(0)
        await p.reload(wait_until="domcontentloaded")
        await p.wait_for_selector("body[data-ready='1']", state="attached")
        await track()
        await p.locator("#btnLocate").tap()
        await watches(2)
        await p.evaluate("c => deliver(c, 0, true)", dict(latitude=LAT, longitude=LON,
                                                       speed=0, heading=None, accuracy=6))
        await icon("Only Locate has received a fix", 0)
        await p.locator("#btnLocate").tap()
        await watches(1)
        await icon("Track keeps the only Locate fix", 0)
        await stop()
        await watches(0)

        # Save the original callback payload, including its timestamp. Opposite
        # courses avoid smoothing and give opposite turns for the same target.
        await p.reload(wait_until="domcontentloaded")
        await p.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        await goto()
        await watches(1)
        sub = p.locator("#navSub")
        await fix(5, 90)
        await p.evaluate("() => { window.olderFix = replayFix; }")
        check("A steers right", await sub.is_visible() and "right" in await sub.inner_text())
        await p.evaluate("deliver(null)")
        check("A loses GPS", "GPS lost. Wait for a current position before using these numbers." in await sub.inner_text())
        await p.clock.fast_forward(1200)
        await fix(5, 270, north=6)
        recovered = await sub.inner_text()
        check("fresh B steers left", await sub.is_visible() and "left" in recovered
              and "course 270°" in recovered, recovered)
        await icon("fresh B points west", 270, "270")
        await p.evaluate("olderFix(false)")
        for delay, stage in ((0, "immediate"), (5100, "after panel tick")):
            if delay:
                await p.clock.fast_forward(delay)
            text = await sub.inner_text()
            check("delayed A preserves B steering " + stage,
                  await sub.is_visible() and text == recovered, text)
            await icon("delayed A preserves B marker " + stage, 270, "270")

        # Read only the visible warning and steering area, excluding bearing
        # labels in the instrument grid and the map's separate boat arrow.
        async def dash():
            return await p.locator("#navDash").evaluate("""box => {
              const visible = e => !!e && e.checkVisibility({opacityProperty:true, visibilityProperty:true})
                && e.getBoundingClientRect().width > 0 && e.getBoundingClientRect().height > 0;
              const text = [...box.querySelectorAll('.nd-msg, .nd-big, .nd-t small')]
                .filter(visible).map(e => e.innerText).join(' ');
              return [text, visible(box.querySelector('.nd-arrow'))];
            }""")

        await fix(5, 90)
        await p.locator("#navDashBtn").tap()
        await p.wait_for_selector("#navDash")
        text, arrow = await dash()
        check("Dash live right turn", arrow and "° right" in text and "Waiting for GPS" not in text and "GPS lost" not in text, text)
        await p.evaluate("deliver(null)")
        for delay, stage in ((0, "immediate"), (5100, "after panel tick")):
            if delay:
                await p.clock.fast_forward(delay)
            text, arrow = await dash()
            check("Dash shows GPS loss " + stage, "GPS lost. Wait for a current position before using these numbers." in text, text)
            check("Dash hides steering arrow " + stage, not arrow)
            check("Dash gives no steering command " + stage, not any(word in text.lower()
                  for word in ("steer", "right", "left", "on course", "you’re there", "you're there")), text)
        await fix(5, 270, north=6)
        text, arrow = await dash()
        check("Dash fresh left turn", arrow and "° left" in text and "Waiting for GPS" not in text and "GPS lost" not in text, text)

        # No error callback. Let the last measurement expire on the normal timer.
        await p.clock.fast_forward(66000)
        text, arrow = await dash()
        check("Dash explains silent GPS expiry", "minute" in text and "old" in text, text)
        check("expired Dash hides the arrow and turn", not arrow and not any(word in text.lower()
              for word in ("steer", "right", "left", "on course", "you’re there", "you're there")), text)
        await fix(5, 90)
        text, arrow = await dash()
        check("Dash recovers after silent expiry", arrow and "° right" in text and "old" not in text, text)

        # Eastbound closes on this target. Require real readings before checking
        # their removal. Space fixes so a recovery cannot share the previous stamp.
        async def east(acc=6):
            await p.clock.fast_forward(1100)
            await fix(5, 90, acc=acc)

        async def readings(selector):
            return await p.locator(selector).evaluate_all("""cells => Object.fromEntries(
                cells.map(cell => {
                    const b = cell.querySelector('b');
                    return [cell.querySelector('small').textContent.trim(),
                            b && b.checkVisibility({opacityProperty:true, visibilityProperty:true})
                                ? b.innerText.trim() : ''];
                }))""")

        def numeric(value):
            return any(c.isdigit() for c in value)

        instruments = ("COURSE", "SPEED", "CLOSING", "TIME TO GO", "ARRIVE")

        async def live_dash(stage):
            text, arrow = await dash()
            values = await readings("#navDash .nd")
            check(stage, arrow and "° right" in text and "rough" not in text.lower()
                  and all(numeric(values.get(k, "")) for k in instruments), [text, values])

        await east()
        await live_dash("Dash has live speed and arrival before rough fix")
        await east(175)
        text, arrow = await dash()
        values = await readings("#navDash .nd")
        check("Dash shows rough accuracy", "rough" in text.lower() and "±175 m" in text, text)
        check("rough Dash gives no active steering", not arrow and not any(word in text.lower()
              for word in ("steer", "right", "left", "on course", "you’re there", "you're there")), text)
        check("rough Dash clears heading, speed and closing",
              not any(numeric(values.get(k, "")) for k in ("COURSE", "SPEED", "CLOSING")), values)
        check("rough Dash clears time to go and arrival",
              all(values.get(k, "") in ("", "—") for k in ("TIME TO GO", "ARRIVE")), values)
        await east()
        await live_dash("accurate fix restores Dash guidance, speed and arrival")

        await p.locator("#navDashBtn").tap()
        await sub.wait_for(state="visible")

        async def compact(stage, warning=None):
            text = await sub.inner_text()
            values = await readings("#navNums .nb")
            eta = [v for k, v in values.items() if k.startswith("ETA")]
            if warning is None:
                ok = "course 090°" in text and "right" in text and len(eta) == 1 and numeric(eta[0])
            else:
                ok = warning in text and all(v in ("", "—") for v in eta)
            check(stage, await sub.is_visible() and ok, [text, values])

        await compact("compact has live ETA before loss")
        await p.evaluate("deliver(null)")
        await compact("compact clears ETA on GPS loss", "GPS lost. Wait for a current position before using these numbers.")
        await east()
        await compact("fresh fix restores compact ETA before expiry")
        # Stay compact. Cross the strict one-minute cutoff and a full age tick.
        await p.clock.fast_forward(61000)
        await p.clock.run_for(5100)
        await compact("compact clears ETA on silent GPS expiry", "minute old")
        await east()
        await compact("fresh fix restores compact ETA after expiry")

        # Track registers first. Keep each panel open through the bad fix and
        # recovery. A stopped boat can still show the bearing and a cruise estimate.
        await end()
        await watches(0)
        await track()
        await watches(1)

        async def both(stamp, speed, heading, north=0, acc=6):
            sample = dict(timestamp=stamp, coords=dict(latitude=LAT + north / 111200,
                          longitude=LON, accuracy=acc, speed=speed, heading=heading))
            await p.evaluate("s => { oneFix(0, s); oneFix(1, s); }", sample)

        for expanded in (False, True):
            await goto()
            await watches(2)
            panel = "Dash" if expanded else "compact"
            if expanded:
                await p.locator("#navDashBtn").tap()
                await p.wait_for_selector("#navDash")
            else:
                await sub.wait_for(state="visible")
            for case, offset, speed, heading in (
                    ("rough displacement then stop", 25, 0, None),
                    ("rough same point then stop", 0, 0, None),
                    ("rough then zero with heading", 25, 0, 120),
                    ("zero without heading while live", None, 0, None),
                    ("zero with heading while live", None, 0, 120),
                    ("new motion after rough GPS", 25, 3, 210)):
                label = panel + " " + case
                await p.clock.fast_forward(1500)
                await fix(5, 120)
                if expanded:
                    text, arrow = await dash()
                    check(label + " starts moving", arrow and "50° right" in text, text)
                else:
                    text = await sub.inner_text()
                    check(label + " starts moving", await sub.is_visible() and "right" in text
                          and "course 120°" in text, text)
                await p.clock.fast_forward(1500)
                stamp = await p.evaluate("Date.now() - 50")
                if offset is not None:
                    await both(stamp, 5, 120, offset, 175)
                    warning = (await dash())[0] if expanded else await sub.inner_text()
                    check(label + " sees rough fix", "±175 m" in warning, warning)
                # Use measurement time, independent of time spent inspecting the UI.
                await p.clock.fast_forward(1500)
                await both(stamp + 1500, speed, heading)
                if expanded:
                    text, arrow = await dash()
                    v = await readings("#navDash .nd")
                    if speed:
                        check(label, arrow and "° left" in text and v.get("COURSE") == "210°T"
                              and v.get("SPEED") == "5.8" and numeric(v.get("ARRIVE", "")), [text, v])
                    else:
                        check(label, not arrow and "° right" not in text and "° left" not in text
                              and "On course" not in text and "rough" not in text.lower()
                              and v.get("SPEED") == "0.0" and v.get("COURSE") == "—"
                              and v.get("CLOSING") == "—", [text, v])
                        units = await p.locator("#navDash .nd i:visible").all_inner_texts()
                        check(label + " cruise estimate", v.get("TIME TO GO") == "6"
                              and any("min at 20 kn" in u.lower() for u in units), [v, units])
                else:
                    text = await sub.inner_text()
                    v = await readings("#navNums .nb")
                    if speed:
                        check(label, await sub.is_visible() and "left" in text and "course 210°" in text
                              and "5.8 kn" in text and numeric(v.get("ETA", "")), [text, v])
                    else:
                        check(label, await sub.is_visible() and text.startswith(("0.0 kn", "Stopped"))
                              and "course" not in text.lower() and "Steer" not in text
                              and v.get("ETA AT 20 KN") == "6 min", [text, v])
                await icon(label + " marker", 210 if speed else 120, "210" if speed else "")

            # A slower rough sample must not bleed into a measured stop.
            # Start from rest so the live control really is 5 m/s at 120 degrees.
            async def step(ms, speed, heading, north=0, acc=6):
                nonlocal stamp
                await p.clock.fast_forward(ms)
                stamp += ms
                await both(stamp, speed, heading, north, acc)

            stamp = await p.evaluate("Date.now() - 50")
            await step(1500, 0, None)
            await step(1500, 5, 120)
            if expanded:
                text, arrow = await dash()
                v = await readings("#navDash .nd")
                check("Dash before slower rough fix", arrow and "50° right" in text
                      and v.get("SPEED") == "9.7" and v.get("COURSE") == "120°T", [text, v])
            else:
                text = await sub.inner_text()
                check("compact before slower rough fix", await sub.is_visible()
                      and "course 120°" in text and "9.7 kn" in text, text)
            await step(1500, 3.2, 120, 25, 175)
            warning = (await dash())[0] if expanded else await sub.inner_text()
            check(panel + " slower rough fix reported", "±175 m" in warning, warning)
            await step(1500, 0, None)

            # Both fixes have 6 m accuracy. The second lies inside the first
            # accuracy circle and has neither a speed nor a course of its own.
            for jitter in (False, True):
                if jitter:
                    await step(3000, None, None, -5)
                label = panel + (" 5 m jitter in 3 s" if jitter else " stopped after 3.2 m/s rough fix")
                if expanded:
                    text, arrow = await dash()
                    v = await readings("#navDash .nd")
                    check(label + " no turn", not arrow and "° right" not in text and "° left" not in text
                          and "On course" not in text and "rough" not in text.lower()
                          and v.get("COURSE") == "—" and v.get("CLOSING") == "—", [text, v])
                    check(label + " speed", v.get("SPEED") == ("—" if jitter else "0.0"), v)
                    units = await p.locator("#navDash .nd i:visible").all_inner_texts()
                    check(label + " cruise estimate only", v.get("TIME TO GO") == "6"
                          and sum("at 20 kn" in u.lower() for u in units) == 2, [v, units])
                else:
                    text = await sub.inner_text()
                    v = await readings("#navNums .nb")
                    check(label + " no turn or motion", await sub.is_visible()
                          and text.startswith("Stopped" if jitter else "0.0 kn")
                          and "course" not in text.lower() and "Steer" not in text, text)
                    check(label + " cruise estimate only", v.get("ETA AT 20 KN") == "6 min", v)
                await icon(label + " holds arrow without course", 120)

            # From rest, three small steps clear the two 6 m accuracy circles
            # together. The full 15 m over 6 seconds is 4.9 kn due south.
            await step(1500, 0, None, 0)
            for north in (-5, -10, -15):
                await step(2000, None, None, north)
            await icon(panel + " consecutive steps turn the arrow south", 180, "180")
            if expanded:
                v = await readings("#navDash .nd")
                check("Dash measures 15 m across three steps",
                      v.get("COURSE") == "180°T" and v.get("SPEED") == "4.9", v)
            else:
                text = await sub.inner_text()
                check("compact measures 15 m across three steps", await sub.is_visible()
                      and "course 180°" in text and "4.9 kn" in text.split(" · "), text)

            # Same interval and missing motion fields, now beyond both circles.
            await step(1500, 0, None)
            await step(3000, None, None, -18)
            await icon(panel + " 18 m movement turns the arrow south", 180, "180")
            if expanded:
                text, arrow = await dash()
                v = await readings("#navDash .nd")
                check("Dash infers movement beyond accuracy", arrow and "° left" in text
                      and v.get("COURSE") == "180°T" and numeric(v.get("SPEED", ""))
                      and numeric(v.get("ARRIVE", "")), [text, v])
            else:
                text = await sub.inner_text()
                v = await readings("#navNums .nb")
                check("compact infers movement beyond accuracy", await sub.is_visible()
                      and "left" in text and "course 180°" in text and numeric(v.get("ETA", "")), [text, v])

            # A rough measurement on either watch invalidates both displays.
            # Use the GPS timestamp, not callback arrival time, for the cutoff.
            async def steering(stage, heading=None):
                text, arrow = await dash() if expanded else (await sub.inner_text(), False)
                v = await readings("#navDash .nd" if expanded else "#navNums .nb")
                if heading is None:
                    muted = (all(v.get(k, "") in ("", "—") for k in instruments) if expanded
                             else all(not numeric(val) for k, val in v.items() if k.startswith("ETA")))
                    ok = (("±175 m" in text or "GPS lost. Wait for a current position before using these numbers." in text) and not arrow and muted
                          and not any(w in text.lower() for w in ("steer", "course", "right", "left", " kn")))
                elif expanded:
                    ok = (arrow and "° right" in text and v.get("COURSE") == f"{heading}°T"
                          and v.get("SPEED") == "9.7" and numeric(v.get("ARRIVE", "")))
                else:
                    ok = (f"course {heading}°" in text and "right" in text and "9.7 kn" in text
                          and numeric(v.get("ETA", "")))
                check(stage, ok and (expanded or await sub.is_visible()), [text, v])
                await icon(stage + " marker", heading or 120, str(heading) if heading else "")
                check(stage + " marker uncertainty", await p.locator(".boat.uncertain").count()
                      == int(heading is None))

            for source, recipients in (("Track only", (0,)), ("Go To only", (1,)), ("both", (0, 1))):
                label = panel + " rough via " + source
                await step(1500, 0, None)
                await step(1500, 5, 120)
                await steering(label + " live", 120)
                await p.clock.fast_forward(1500)
                stamp += 1500
                coords = dict(latitude=LAT, longitude=LON, accuracy=175, speed=5, heading=120)
                for index in recipients:
                    await send(index, dict(timestamp=stamp, coords=coords))
                await steering(label + " immediate")
                for lag in (200, 0):
                    await send(1, dict(timestamp=stamp - lag, coords=dict(coords, accuracy=6, heading=270)))
                    await steering(label + f" Go To replay T-{lag}ms")
                await p.clock.fast_forward(1500)
                stamp += 1500
                await send(1, dict(timestamp=stamp, coords=dict(coords, accuracy=6, heading=150)))
                await steering(label + " newer Go To", 150)

            if not expanded:
                await end()
                await watches(1)

        check("no page errors", not errors, errors)
        print(f"{passed} passed, {len(failed)} failed")
        return bool(failed)
    finally:
        await ctx.close()


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--disable-background-networking",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost"])
        try:
            base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
            return await asyncio.wait_for(run(browser, base), timeout=120)
        finally:
            await browser.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
