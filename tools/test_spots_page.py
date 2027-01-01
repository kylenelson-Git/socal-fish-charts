"""Plan's Spots as a page (requirement: the spec's "Six interface improvements", part 6; approved by Kyle from the pictures, Dec 23, 2026, 7:00 PM).
The list opens like Today and Trip plan, with the bottom bar. Each row has the name, distance, run time, depth, current and water temperature;
a tap on it shows the spot on the map, and Back returns to the same place in the list. What must never happen: a place in Mexican waters or a
protected area named without its note, a closed place offered as one to go to, or a run time for a speed the boat no longer has.
Distances, run times, the border and the areas are worked out here again, in Python, from the pinned data.
    python3 tools/run_gate.py --only test_spots_page.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_spots_page.py)"""
import asyncio, datetime, json, math, os, re, sys, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
SHOTS = os.environ.get("SPOTS_SHOTS")
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
SP = json.load(urllib.request.urlopen(BASE + "data/spots.json")); AREAS = json.load(urllib.request.urlopen(BASE + "data/mpa.json"))["areas"]
SPOTS = [s for s in SP["spots"] if not s.get("private")]; PI = {p["n"]: i for i, p in enumerate(SP["ports"])}
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

def nm(a, b):
    p, q = map(math.radians, (a[0], b[0])); d = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(b[1] - a[1]) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(d)) / 1852
def run(d, kn): m = max(1, math.floor(d / kn * 60 + .5)); return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")
def mexico(la, lo):
    b = SP["boundary"]; merc = lambda y: math.log(math.tan(math.pi / 4 + math.radians(y) / 2))
    if lo >= b[0][1]: return la < b[0][0]
    for (a1, o1), (a2, o2) in zip(b, b[1:]):
        if o2 <= lo <= o1: return merc(la) < merc(a1) + (lo - o1) / (o2 - o1) * (merc(a2) - merc(a1))
    return la < b[-1][0]
def inside(ring, la, lo):
    hit = False
    for (a1, o1), (a2, o2) in zip(ring, ring[1:] + ring[:1]):
        if (a1 > la) != (a2 > la) and lo < (o2 - o1) * (la - a1) / (a2 - a1) + o1: hit = not hit
    return hit
def areas(s): return [a for a in AREAS if any(inside(r, s["lat"], s["lon"]) for r in a["rings"])]

ROWS = """(() => { const w = e => (e ? e.innerText : '').replace(/\\s+/g, ' ').trim(), sz = e => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; };
  return [...document.querySelectorAll('#spotList li')].map(li => { const show = li.querySelector('button[data-spot]'), go = li.querySelector('button[data-nav]');
    return { id: show && show.dataset.spot, name: w(li.querySelector('.spn')), text: w(li), note: w(li.querySelector('.spnote')), temp: w(li.querySelector('.v')), off: li.classList.contains('spot-off'),
      show: show && sz(show), go: go && sz(go), goSays: go && (go.getAttribute('aria-label') || w(go)) }; }); })()"""
ST = """(() => { const p = document.querySelector('#hpage'), b = document.querySelector('#hbar'), l = document.querySelector('#p-spots');
  return { sec: document.body.dataset.sec, page: !!p && !p.hidden, bar: !!b && !b.hidden, on: p ? [...p.querySelectorAll('.hpgtabs [aria-pressed=true]')].map(x => x.dataset.pt) : [], list: !!l && l.checkVisibility(), inPage: !!l && !!l.closest('#hpage'),
    sheet: document.querySelector('#sheet').dataset.state, card: !document.querySelector('#readout').hidden, top: p ? Math.round(p.scrollTop) : 0, note: document.querySelector('#spotsNote').innerText.replace(/\\s+/g, ' ') }; })()"""
# every word on the page: its size, and its contrast against what's behind it; and nothing past the sides or on top of something else
LOOK = """(() => { const lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, num = c => c.match(/[\\d.]+/g).map(Number);
  const back = e => { for (; e; e = e.parentElement) { const c = num(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .98) return c; } return [255, 255, 255]; };
  const dim = e => { let o = 1; for (; e; e = e.parentElement) o *= +getComputedStyle(e).opacity; return o; };
  const out = { small: new Set(), pale: new Set(), cut: new Set() }, t = document.createTreeWalker(document.querySelector('#p-spots'), NodeFilter.SHOW_TEXT); let n;
  while ((n = t.nextNode())) { const e = n.parentElement; if (!n.data.trim() || !e.checkVisibility()) continue; const s = getComputedStyle(e), size = parseFloat(s.fontSize), bg = back(e), o = dim(e), fg = num(s.color).slice(0, 3).map((v, i) => v * o + bg[i] * (1 - o));
    const a = lum(fg), b = lum(bg), k = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), said = n.data.trim().slice(0, 30);
    if (size < (e.closest('[data-nav]') ? 13 : 15)) out.small.add(said + ' ' + size); if (k < 4.5) out.pale.add(said + ' ' + k.toFixed(2));
    const g = document.createRange(); g.selectNodeContents(n); for (const r of g.getClientRects()) if (r.right > innerWidth - 6 || r.left < 6) out.cut.add(said); }
  const rows = [...document.querySelectorAll('#spotList li')]; for (const li of rows) { const v = li.querySelector('.v').getBoundingClientRect(), a = li.querySelector('.spa').getBoundingClientRect(), g = li.querySelector('[data-nav]'); if (a.right > v.left + 1 || (g && v.right > g.getBoundingClientRect().left + 1)) out.cut.add('over: ' + li.innerText.slice(0, 20)); }
  return { small: [...out.small].slice(0, 8), pale: [...out.pale].slice(0, 8), cut: [...out.cut].slice(0, 8), wide: document.querySelector('#hpage').scrollWidth - document.querySelector('#hpage').clientWidth }; })()"""


async def spot_updates(app, spots, rows):
    from base64 import b64encode
    def packed(tag, value, count): return tag + ":" + b64encode(bytes([value]) * count).decode()
    def point(key, lat, lon): return {"id": key, "n": key, "s": key, "lat": lat, "lon": lon}
    def reserve(name, rule, lat, lon, kind="Park", shut=False):
        ring = [[lat + a, lon + b] for a, b in ((-.01, -.01), (-.01, .01), (.01, .01), (.01, -.01))]
        return {"name": name, "rule": rule, "type": kind, "noTake": shut, "rings": [ring]}
    places = [point("double", 33.568, -118.391), point("shelf", 33.31357, -119.8261),
              point("bank", 33.3471, -119.8152), point("south", 29.43, -118.34), point("blend", 30.075, -118.34),
              *[point(f"open{i}", 33.45 + i / 100, -118.24) for i in range(16)]]
    chart = {"v": 1, "built": FIX.isoformat(), "asof": FIX.isoformat(), "days": ["2026-12-09"], "sdays": ["2026-12-09"],
             "grid": {"lat0": 30, "lon0": -121, "res": .5, "nx": 15, "ny": 13}, "temp": packed("t8", 120, 195),
             "depth": packed("q8", 50, 195), "range": [60, 75], "stats": {"fromSharp": "2026-12-09", "buoyEnd": FIX.isoformat()},
             "headline": {"h1": "Test", "lede": "Test", "buoyEnd": "Test"}, "brk": [], "iso": [], "contFm": [], "land": [], "rings": [], "buoys": [], "heads": []}
    ports = [{"n": "Test Harbor", "lat": 33.431, "lon": -118.231, "z": []}]
    area = [reserve("Test Refuge", "Entry prohibited.", 33.568, -118.391, "Special Closure"),
            reserve("Test Reserve", "No fishing", 33.568, -118.391, "Reserve", True),
            reserve("Test Park", "Certain techniques only", 33.31357, -119.8261)]
    ready = asyncio.Event()
    async def rules(r):
        await ready.wait()
        await r.fulfill(json={"areas": area})
    fixtures = {"spots": lambda r: r.fulfill(json={"ports": ports, "spots": places, "boundary": [[32, -117], [32, -120]]}),
                "app": lambda r: r.fulfill(json=chart), "mpa": rules}
    pg = await app(port=next(iter(PI)), down=("baja.json", "currents.json"), routes=fixtures)
    s = await spots(pg)
    check("11_before_rules_a_row_can_be_viewed_but_not_navigated", "reserve map hasn’t loaded" in s["note"] and not await pg.locator("#spotList [data-nav]").count(), s)
    await pg.tap("#spotList [data-spot=double]")
    await patient.until(pg, "document.body.dataset.sec === 'map' && !document.querySelector('#readout').hidden", 9000)
    check("11_before_rules_the_same_spot_card_has_no_directions", "double" in (await pg.locator("#rdName").inner_text()) and not await pg.locator("#readout #goIt,#readout #routeIt").count())
    # a newer chart draws the open card again: a spot that can't be checked yet still has no directions
    await pg.go_back()
    await pg.locator("#spotList").wait_for(state="visible")
    await pg.tap("#spotList [data-spot=open13]")
    await patient.until(pg, "document.body.dataset.sec === 'map' && !document.querySelector('#readout').hidden", 9000)
    chart["built"] = (FIX + datetime.timedelta(minutes=1)).isoformat()
    await pg.evaluate("document.querySelector('[data-refresh]').click()")
    fresh = await patient.until(pg, f"sfcT.D.built === '{chart['built']}'", 9000)
    await pg.wait_for_timeout(300)
    check("11_a_newer_chart_gives_an_unchecked_spot_no_directions", fresh and "open13" in (await pg.locator("#rdName").inner_text()) and not await pg.locator("#readout #goIt,#readout #routeIt").count(), fresh)
    await pg.go_back()
    await pg.locator("#spotList").wait_for(state="visible")
    row = pg.locator("#spotList [data-spot=open13]")
    # the rules arrive while the spot is on the map and what is above it changes: Back puts the picked row where it was on the screen
    AT = "e => Math.round(e.getBoundingClientRect().top)"
    await row.evaluate("e => e.scrollIntoView({block:'center'})")
    was, page_top = await row.evaluate(AT), (await pg.evaluate(ST))["top"]
    await row.press("Enter")
    await patient.until(pg, "document.body.dataset.sec === 'map'", 9000)
    ready.set()
    await patient.until(pg, "document.querySelector('#spotsNote').textContent.indexOf('reserve map') < 0", 9000)
    check("11_rules_that_come_meanwhile_give_the_open_card_its_directions", await pg.locator("#readout #goIt").count() == 1)
    await pg.go_back()
    await pg.locator("#spotList").wait_for(state="visible")
    now, now_top = await row.evaluate(AT), (await pg.evaluate(ST))["top"]
    check("11_back_keeps_the_picked_row_in_place_when_rows_above_change", abs(now + now_top - was - page_top) > 20 and abs(now - was) < 3 and await row.evaluate("e => e === document.activeElement"), [was, now, page_top, now_top])
    R = await rows(pg)
    check("11_focus_stays_on_the_row_when_rules_arrive", await row.evaluate("e => e === document.activeElement"))
    check("11_rules_enable_only_the_open_spot", R["open13"]["go"] and not R["double"]["go"] and not R["shelf"]["go"], R["double"])
    text = R["double"]["text"]
    check("11_each_overlapping_rule_once", text.startswith("double") and "Closed ·" in text and text.count("Test Refuge: Entry prohibited.") == text.count("Test Reserve: No fishing.") == 1 and ".." not in text, text)
    await pg.tap("#spotList [data-spot=double]")
    await pg.locator("#readout").wait_for(state="visible")
    readout = await pg.locator("#readout").inner_text()
    check("11_spot_card_keeps_both_rules", "Test Refuge" in readout and "Test Reserve" in readout and not await pg.locator("#readout #goIt").count(), readout)
    await pg.go_back()
    await pg.locator("#spotList").wait_for(state="visible")
    await row.evaluate("e => e.scrollIntoView({block:'center'})")
    top = (await pg.evaluate(ST))["top"]
    await row.press("Enter")
    await patient.until(pg, "document.body.dataset.sec === 'map'", 9000)
    await pg.go_back()
    await pg.locator("#spotList").wait_for(state="visible")
    check("11_back_restores_focus_and_scroll", top > 300 and abs((await pg.evaluate(ST))["top"] - top) < 3 and await row.evaluate("e => e === document.activeElement"), top)
    await pg.keyboard.press("Tab")
    check("11_tab_continues_on_the_same_row", await pg.evaluate("document.activeElement.dataset.nav === 'open13'") and abs((await pg.evaluate(ST))["top"] - top) < 3)

    for fish in ("Rockfish", "Yellowtail"):
        await pg.tap("#hpage [data-pt=trip]")
        await pg.select_option("#planFish", fish)
        await pg.tap("#hpage [data-pt=spots]")
        R = await rows(pg)
        a, b = R["shelf"], R["bank"]
        check(f"12_{fish}_both_groundfish_and_park_rules", not a["go"] and a["text"].count("Groundfish Exclusion Area") == 1 and "Test Park: Certain techniques only" in a["text"] and ("Closed ·" if fish == "Rockfish" else "Unconfirmed ·") in a["text"], a)
        check(f"12_{fish}_groundfish_alone", "Groundfish Exclusion Area" in b["text"] and (not b["go"] if fish == "Rockfish" else b["go"] and "groundfish aboard" in b["text"]), b)

    grid = {"lat0": 28, "lon0": -120, "nx": 8, "ny": 6}
    baja = {"v": 1, "built": FIX.isoformat(), "t": {**grid, "res": .5, "day": "2026-12-10", "temp": packed("t8", 180, 48)},
            "c": {**grid, "dlat": .5, "dlon": .5, "n": 2, "step": 6, "h0": int(FIX.timestamp() / 3600), "u": packed("i8", 30, 96), "v": packed("i8", 40, 96)}}
    await pg.route("**/data/baja.json*", lambda r: r.fulfill(json=baja))
    await pg.evaluate("sfcT.loadBaja(true)")
    after = await rows(pg)
    check("13_late_southern_temperature_and_current", R["south"]["temp"] == "—" and after["south"]["temp"] == "73°" and "1.0 kn (model)" in after["south"]["text"], after["south"])
    check("13_each_chart_says_its_own_day", "Dec 9" in (await pg.evaluate(ST))["note"] and "Dec 10" in after["south"]["text"] and "Dec 10" not in after["open13"]["text"], after["south"])
    check("13_blended_water_names_both_days", after["blend"]["temp"] == "70°" and all(d in after["blend"]["text"] for d in ("Dec 9", "Dec 10")), after["blend"])
    check("13_no_page_errors", not pg.errs, pg.errs)
    baja_browser = pg.context.browser
    await pg.context.close()

    # Without the northern chart, body[data-ready] never arrives. Wait for
    # the southern row and its reserve check instead. No manual redraw.
    async def baja_without_north(browser):
        south = next(s for s in places if s["id"] == "south")
        catalog = {"ports": ports, "spots": [south], "boundary": [[32, -117], [32, -120]]}
        requested, release = asyncio.Event(), asyncio.Event()
        errors, failed = [], set()

        async def serve(route):
            req = route.request
            if req.method != "GET" or not req.url.startswith(BASE):
                return await route.abort()
            key = req.url[len(BASE):].split("?", 1)[0]
            if key in ("data/app.json", "data/chart.json", "data/currents.json"):
                failed.add(key)
                return await route.fulfill(status=503, body="")
            if key == "data/spots.json":
                return await route.fulfill(json=catalog)
            if key == "data/mpa.json":
                return await route.fulfill(json={"areas": area})
            if key == "data/baja.json":
                requested.set()
                await release.wait()
                return await route.fulfill(json=baja)
            if key == "index.html" or (key != "sw.js" and not key.startswith("data/")
                                       and key.endswith((".js", ".css", ".woff2"))):
                return await route.continue_()
            await route.abort()

        ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                        has_touch=True, timezone_id="America/Los_Angeles", service_workers="block")
        try:
            await ctx.route("**/*", serve)
            await ctx.add_init_script("""
                localStorage.setItem('sfc.test', '1');
                localStorage.setItem('sfc.state', JSON.stringify({port:0, screen:'day'}));
                localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));
                localStorage.setItem('sfc.tipsSeen', '1');
                localStorage.setItem('sfc.portSet', '1');
                sessionStorage.setItem('sfc.view', '[29.43,-118.34,9]');
            """)
            page = await ctx.new_page()
            patient.limit(page, 4000)
            page.on("pageerror", lambda e: errors.append(str(e)[:300]))
            await page.clock.set_system_time(FIX)
            await page.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=9000)
            await page.locator("#spotList [data-nav=south]").wait_for(state="attached")
            await page.tap("#tiles [data-go=plan]")
            tab = page.locator("#hpage [data-pt=spots]")
            row = page.locator("#hpage #p-spots #spotList [data-spot=south]")
            await tab.tap()

            async def snapshot():
                await row.wait_for(state="visible")
                return await row.evaluate("""el => {
                    const c = sfcT.curAt(29.43, -118.34);
                    const lines = [...el.querySelectorAll('.spl')].filter(n => n.checkVisibility())
                        .map(n => n.innerText.trim()).filter(s => s.startsWith('Current '));
                    return {north: !!sfcT.D || !!sfcT.C, grid: !!sfcT.BC, model: !!c?.baja && !!c.model,
                            kn: c && (Math.hypot(c.u, c.v) * 1.94384).toFixed(1), lines};
                }""")

            try:
                await asyncio.wait_for(requested.wait(), 3)
            except asyncio.TimeoutError:
                check("20_baja_requested_for_southern_view", False, [sorted(failed), errors])
                return
            before = await snapshot()
            check("20_south_waits_without_northern_chart",
                  "data/app.json" in failed and not before["north"]
                  and not before["grid"] and not before["lines"], [before, sorted(failed)])
            release.set()
            arrived = await patient.until(page, "!!sfcT.BC", 3000)
            opened = await snapshot()
            check("20_baja_model_decoded_without_northern_chart",
                  arrived and not opened["north"] and opened["model"] and opened["kn"] == "1.0", opened)
            def shows_current(sample):
                lines = sample["lines"]
                return len(lines) == 1 and lines[0].endswith(" 1.0 kn (model)")

            check("20_late_baja_current_on_open_row", shows_current(opened), opened)
            await page.tap("#hpage [data-pt=today]")
            await row.wait_for(state="hidden")
            await tab.tap()
            reopened = await snapshot()
            check("20_baja_current_survives_reopening",
                  reopened == opened and shows_current(reopened),
                  [opened, reopened])
            # The last model frame is usable through 05:00 UTC. The chart is
            # still down when this open page wakes up on either side of that edge.
            async def wake(minutes):
                await page.clock.set_system_time(FIX + datetime.timedelta(minutes=minutes))
                await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                return await snapshot()

            last = await wake(524)
            check("20_south_current_before_expiry", last["model"] and shows_current(last), last)
            expired = await wake(526)
            check("20_expired_model_leaves_the_open_row",
                  not expired["north"] and expired["grid"] and expired["kn"] is None
                  and not expired["lines"], expired)
            await page.tap("#hpage [data-pt=today]")
            await row.wait_for(state="hidden")
            await tab.tap()
            again = await snapshot()
            check("20_no_old_current_when_reopened", again == expired and not again["lines"], again)
            check("20_no_page_errors", not errors, errors)
        finally:
            release.set()
            await ctx.close()

    await baja_without_north(baja_browser)

    pg = await app(port=next(iter(PI)), down=("mpa.json",), routes={"spots": fixtures["spots"], "app": fixtures["app"]})
    s = await spots(pg)
    check("14_failed_rules_keep_places_viewable_without_go_to", "reserve map hasn’t loaded" in s["note"] and len(await rows(pg)) == len(places) and not await pg.locator("#spotList [data-nav]").count(), s)
    await pg.context.close()
    # the same when the day's chart fails at first: the late one draws the open card again
    late = asyncio.Event()
    async def app_late(r):
        if late.is_set(): await r.fulfill(json=chart)
        else: await r.fulfill(status=503, body="")
    p2 = await app(port=next(iter(PI)), down=("baja.json", "currents.json"), routes={**fixtures, "app": app_late, "mpa": lambda r: r.abort()})
    await spots(p2)
    await p2.tap("#spotList [data-spot=open13]")
    await patient.until(p2, "document.body.dataset.sec === 'map' && !document.querySelector('#readout').hidden", 9000)
    no_chart = await p2.evaluate("!sfcT.D")
    late.set(); await p2.evaluate("document.querySelector('[data-refresh]').click()")
    came = await patient.until(p2, "!!sfcT.D", 15000)
    await p2.wait_for_timeout(500)
    check("11_a_chart_that_comes_late_gives_an_unchecked_spot_no_directions", no_chart and came and "open13" in (await p2.locator("#rdName").inner_text()) and not await p2.locator("#readout #goIt,#readout #routeIt").count(), [no_chart, came, await p2.locator("#readout").inner_text()])
    await p2.context.close()

    # The map pin and list must agree before a reserve check is possible.
    async def pin(page, key):
        spot = next(s for s in places if s["id"] == key)
        await page.evaluate("at => {sfcT.map.setView(at, 13, {animate:false})}", [spot["lat"], spot["lon"]])
        await page.wait_for_timeout(650)
        x, y = await page.evaluate("""at => {
            const m = sfcT.map, p = m.latLngToContainerPoint(at), b = m.getContainer().getBoundingClientRect();
            return [p.x + b.left, p.y + b.top];
        }""", [spot["lat"], spot["lon"]])
        await page.touchscreen.tap(x, y)
        await page.locator("#readout #rdName").filter(has_text=key).wait_for(state="visible")
        return await page.locator("#readout #goIt, #readout #routeIt").count()

    ready.clear()
    pg = await app(port=next(iter(PI)), vp=(320, 568), more={"spots": True}, routes=fixtures)
    await pg.tap("#mapTile")
    await pg.wait_for_timeout(500)
    check("15_no_directions_on_unchecked_pin", await pin(pg, "double") == 0 and
          "reserve map hasn’t loaded" in await pg.locator("#readout").inner_text())
    await pg.locator("#readout .x").tap()
    check("15_no_route_stop_on_unchecked_pin", await pg.evaluate("sfcT.plan.routeTap('double')") == 0)
    for name, spot in [("place", "null"), ("own_mark", "sfcT.short.mark({name:'My reef', type:'reef'})")]:
        await pg.evaluate(f"sfcT.short.tap(33.57, -118.26, {spot})")
        check("15_unchanged_" + name, await pg.locator("#readout #goIt, #readout #routeIt").count() == 2)
        await pg.locator("#readout .x").tap()
    check("15_pin_no_errors", not pg.errs, pg.errs)
    await pg.context.close()

    pg = await app(port=next(iter(PI)), vp=(320, 568), more={"spots": True}, routes=fixtures)
    await pg.tap("#mapTile")
    await pg.wait_for_timeout(500)
    check("15_open_pin_also_waits", await pin(pg, "open13") == 0)
    ready.set()
    await pg.locator("#readout #goIt").wait_for(state="attached")
    check("15_open_pin_gets_both_directions_when_checked", await pg.locator("#readout #routeIt").count() == 1)
    check("15_no_page_errors", not pg.errs, pg.errs)
    await pg.context.close()

    # After moving off course, asking for the same destination keeps the first start.
    places.append(point("Fictional bank", 32.861, -117.402))
    pg = await app(port=next(iter(PI)), vp=(320, 568), more={"navDash": True}, routes=fixtures)
    await pg.context.grant_permissions(["geolocation"])
    # Measured now by the page's own clock, which this case moves on below; the browser would use its own.
    await pg.evaluate("""(() => { const g = Geolocation.prototype; for (const k of ['getCurrentPosition', 'watchPosition']) { const was = g[k];
        g[k] = function (ok, ...r) { return was.call(this, p => ok({ coords: p.coords, timestamp: Date.now() }), ...r); }; } })()""")
    await pg.context.set_geolocation({"latitude": 32.8, "longitude": -117.38, "accuracy": 5})
    await spots(pg)
    target = pg.locator('#spotList [data-nav="Fictional bank"]')
    await target.tap()
    course = "JSON.parse(localStorage.getItem('sfc.navTo'))"
    await patient.until(pg, f"{course}?.from?.[0] === 32.8", 9000)
    await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=4))  # 1.83 nm from the start
    await pg.context.set_geolocation({"latitude": 32.83, "longitude": -117.373, "accuracy": 5})
    offset = "[...document.querySelectorAll('#navDash .nd')].find(d => d.querySelector('small').textContent.startsWith('OFF '))?.querySelector('b').textContent"
    await patient.until(pg, f"Number({offset}) > 0", 9000)
    before = await pg.evaluate(offset)
    await pg.go_back()
    await target.tap()
    await patient.until(pg, "document.body.dataset.sec === 'map'", 9000)
    saved = await pg.evaluate(course)
    check("16_same_course_keeps_start_and_offset", saved["from"] == [32.8, -117.38] and
          float(before) > 0 and await pg.evaluate(offset) == before, [saved, before])
    check("16_no_page_errors", not pg.errs, pg.errs)
    await pg.context.close()

    pg = await app(port=next(iter(PI)), routes=fixtures)
    await spots(pg)
    await pg.tap("#spotList [data-spot=double]")
    await pg.locator("#readout").wait_for(state="visible")
    words = await pg.locator("#readout").inner_text()
    check("16b_each_reserve_named_once", words.count("Test Reserve") == words.count("Test Refuge") == 1 and
          all(s in words for s in ["Closed", "No fishing", "Entry prohibited", "Check CDFW"]), words)
    await pg.context.close()

    pg = await app(port=next(iter(PI)), routes={**fixtures, "mpa": lambda r: r.fulfill(json={"areas": []})})
    s = await spots(pg)
    check("17_empty_map_is_not_clearance", "reserve map hasn’t loaded" in s["note"] and
          not await pg.locator("#spotList [data-nav]").count(), s)
    await pg.tap("#spotList [data-spot=open13]")
    await pg.locator("#readout").wait_for(state="visible")
    check("17_empty_map_blocks_directions", not await pg.locator("#readout #goIt, #readout #routeIt").count())
    await pg.context.close()

    # Back from the map to a shorter window: the keyboard focus still has to be visible above the bar.
    pg = await app(port=next(iter(PI)), vp=(390, 844), routes=fixtures)
    await spots(pg)
    row = pg.locator("#spotList [data-spot=open13]")
    await row.focus()
    await row.evaluate("e => e.scrollIntoView({block:'end'})")
    await row.press("Enter")
    await pg.locator("#readout").wait_for(state="visible")
    await pg.set_viewport_size({"width": 390, "height": 430})
    await pg.go_back()
    await row.wait_for(state="visible")
    in_view = """e => { const r = e.getBoundingClientRect();
        return [e === document.activeElement, r.top, r.bottom, document.querySelector('#hbar').getBoundingClientRect().top]; }"""
    focused, top, end, limit = await row.evaluate(in_view)
    check("18_back_keeps_focus_on_screen", focused and top >= -1 and end <= limit + 1, [focused, top, end, limit])
    await pg.context.close()


    # 19. The chosen fish can change while the map is open. A closed spot
    # loses Go to, but its view button still belongs to the same row.
    pg = await app(port=next(iter(PI)), vp=(390, 844), routes=fixtures)
    await spots(pg)
    await pg.tap("#hpage [data-pt=trip]")
    await pg.select_option("#planFish", "Yellowtail")
    await pg.tap("#hpage [data-pt=spots]")
    controls = """covered => ['recPill', 'driftBack', 'tempWarning', 'tempColors'].every(id => {
        const e = document.getElementById(id);
        return e && e.inert === covered && (e.getAttribute('aria-hidden') === 'true') === covered;
    })"""
    check("19_covered_map_controls_are_inert", await pg.evaluate(controls, True))
    go = pg.locator("#spotList [data-nav=bank]")
    await go.wait_for(state="visible")
    await go.focus()
    await go.evaluate("e => e.scrollIntoView({block:'center'})")
    await go.press("Enter")
    await pg.locator('body[data-sec=map] #navName').wait_for(state="visible")
    check("19_map_controls_released_on_map", await pg.evaluate(controls, False))
    await pg.evaluate("""() => {
        const fish = document.querySelector('#planFish');
        fish.value = 'Rockfish';
        fish.dispatchEvent(new Event('change', {bubbles:true}));
    }""")
    await go.wait_for(state="detached")
    await pg.go_back()
    row = pg.locator("#spotList [data-spot=bank]")
    await row.wait_for(state="visible")
    focused, top, end, limit = await row.evaluate(in_view)
    check("19_back_keeps_the_closed_spot_visible", focused and top >= -1 and end <= limit + 1
          and not await go.count() and "Closed" in await row.locator("..").inner_text(),
          [focused, top, end, limit])
    check("19_back_covers_map_controls_again", await pg.evaluate(controls, True))
    check("19_no_page_errors", not pg.errs, pg.errs)
    await pg.context.close()

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def app(port="Long Beach", vp=(390, 844), look="day", down=(), swap=None, more=None, routes=None):
            ctx = await b.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2 if SHOTS else 1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
            put = {"state": {"port": PI[port], "screen": "night" if look == "nv" else look, "nightRed": look == "nv", **(more or {})}, "ver": "9.9.9", "tipsSeen": 1, "portSet": 1, "lastBackup": int(FIX.timestamp() * 1000)}
            await ctx.add_init_script("if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); " + "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in put.items()) + " }")
            pg = await ctx.new_page(); patient.limit(pg, 9000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300]))
            await pg.clock.set_system_time(FIX)
            await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); await pg.route("**/sw.js", lambda r: r.abort())
            for f in down: await pg.route(f"**/data/{f}*", lambda r: r.abort())
            for f, handler in (routes or {}).items(): await pg.route(f"**/data/{f}.json*", handler)
            if swap:
                async def js(r): t = await (await r.fetch()).text(); n = re.sub(swap[0], swap[1], t); assert n != t, "the switch wasn't found"; await r.fulfill(body=n, content_type="text/javascript")
                await pg.route("**/app.js", js)
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await patient.until(pg, "document.body.dataset.ready === '1'", 30000); await pg.wait_for_timeout(500)
            return pg
        async def spots(pg):
            await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await pg.wait_for_timeout(500); await pg.tap("#hpage [data-pt=spots]"); await pg.wait_for_timeout(600); return await pg.evaluate(ST)
        async def rows(pg): return {r["name"]: r for r in await pg.evaluate(ROWS)}

        await spot_updates(app, spots, rows)

        # ---- 1. a page, like Today and Trip plan
        pg = await app(); s = await spots(pg)
        check("1_spots_opens_as_a_page_with_the_bar", s["page"] and s["bar"] and s["list"] and s["inPage"] and s["on"] == ["spots"] and s["sheet"] == "closed" and s["sec"] == "plan", s)
        await patient.until(pg, "document.querySelectorAll('#spotList .spnote').length > 5", 9000)   # the protected areas are in
        raw_rows = await pg.evaluate(ROWS)
        row_ids = [r["id"] for r in raw_rows]
        check("1_every_public_spot_id_once",
              len(row_ids) == len(SPOTS) == len(set(row_ids)) and
              set(row_ids) == {spot["id"] for spot in SPOTS}, row_ids)
        R = {r["name"]: r for r in raw_rows}
        home = SP["ports"][PI["Long Beach"]]; far = {x["n"]: nm((home["lat"], home["lon"]), (x["lat"], x["lon"])) for x in SPOTS}
        check("1_every_spot_once_nearest_first", list(R) == sorted(far, key=far.get), list(R)[:8])
        bad = [(n, r["text"]) for n, r in R.items() if f"{far[n]:.1f} nm" not in r["text"] or run(far[n], 20) not in r["text"]]
        check("2_distance_and_run_time_at_20_knots", R and not bad, bad[:4])
        bad = [(x["n"], x["dep"], R.get(x["n"], {}).get("text")) for x in SPOTS if x.get("dep") and x["n"] in ("14 Mile Bank", "Eagle Reef", "The 286") and x["dep"] not in R.get(x["n"], {}).get("text", "")]
        check("2_depth_of_the_top_as_the_map_says_it", R and not bad, bad)
        check("2_water_temperature_and_current", R.get("14 Mile Bank", {}).get("temp") == "72°" and re.search(r"current (slack|\S.* \d\.\d kn)", R["14 Mile Bank"]["text"], re.I), R.get("14 Mile Bank"))
        check("2_the_line_on_top_says_harbor_day_and_speed", all(w in s["note"] for w in ("46 spots", "Long Beach", "Dec 9", "20 kn", "straight line")), s["note"])

        # ---- 3. notes: Mexican waters, protected areas, closed
        mx = [x["n"] for x in SPOTS if mexico(x["lat"], x["lon"])]
        bad = [n for n in mx if "Mexican waters: fishing permit for each person" not in R.get(n, {}).get("note", "")]
        check("3_every_place_in_mexican_waters_carries_its_note", len(mx) >= 5 and not bad, [mx, bad])
        check("3_and_no_other_place_does", [n for n in R if n not in mx and "Mexican" in R[n]["text"]] == [], mx)
        prot = {x["n"]: areas(x) for x in SPOTS if areas(x)}
        bad = [(n, [a["name"] for a in l], R.get(n, {}).get("note")) for n, l in prot.items() if not any(f"nside {a['name']}: {a['rule']}" in R.get(n, {}).get("note", "") for a in l)]
        check("3_every_place_in_a_protected_area_says_which_and_its_rule", prot and not bad, bad[:3])
        shut = {n: r for n, r in R.items() if r["off"]}
        check("3_closed_and_unconfirmed_say_the_word_and_why", shut and all(re.match(r"(Closed|Unconfirmed) · .{15,}", r["note"]) for r in shut.values()), {n: r["note"] for n, r in shut.items()})
        check("3_and_offer_no_go_to", shut and not any(r["go"] for r in shut.values()) and all(r["go"] for n, r in R.items() if n not in shut), list(shut))

        # ---- 4. big enough, and what each button says
        bad = [(n, r["go"], r["show"]) for n, r in R.items() if (r["go"] and min(r["go"]) < 56) or not r["show"] or r["show"][1] < 56]
        check("4_go_to_is_56_or_more_and_so_is_the_row", R and not bad, bad[:4])
        check("4_go_to_names_its_place", R and all(r["goSays"] == f"Go to {n}" for n, r in R.items() if r["go"]), [r["goSays"] for r in R.values()][:3])

        # ---- 5. a tap on the row: the map, and Back to the same place in the list
        await pg.evaluate("document.querySelector('#spotList [data-spot=\"%s\"]')?.scrollIntoView({ block: 'center' })" % R["The 302"]["id"]); await pg.wait_for_timeout(200); at = (await pg.evaluate(ST))["top"]
        await pg.tap(f"#spotList [data-spot=\"{R['The 302']['id']}\"] .spn"); await pg.wait_for_timeout(900)
        await patient.until(pg, "!sfcT.mapNow._animatingZoom && !(sfcT.mapNow._panAnim && sfcT.mapNow._panAnim._inProgress)", 5000); s = await pg.evaluate(ST)   # (the map's own glide over: a busy machine draws it late)
        c = await pg.evaluate("(() => { const c = sfcT.mapNow.getCenter(); return [c.lat, c.lng, document.querySelector('#readout').innerText.includes('The 302')]; })()")
        check("5_a_tap_on_the_row_shows_the_spot_on_the_map", s["sec"] == "map" and not s["page"] and s["card"] and c[2] and nm(c[:2], (32.4437, -117.59074)) < 3, [s, c])
        await pg.go_back(); await pg.wait_for_timeout(700); s = await pg.evaluate(ST)
        check("5_back_is_the_list_where_it_was", s["page"] and s["on"] == ["spots"] and at > 300 and abs(s["top"] - at) < 3, [at, s])
        await pg.evaluate("document.querySelector('#hpage [data-pt=today]').click()"); await pg.wait_for_timeout(500); s = await pg.evaluate(ST)
        check("5_another_tab_starts_at_its_top", s["on"] == ["today"] and s["top"] == 0, s)
        await pg.evaluate("document.querySelector('#hpage [data-pt=spots]').click()"); await pg.wait_for_timeout(500); s = await pg.evaluate(ST)
        check("5_and_so_does_spots_opened_fresh", s["on"] == ["spots"] and s["top"] == 0, s)

        # ---- 6. Go to
        button = await pg.wait_for_selector("#spotList button[data-nav]", state="visible")
        nav_id = await button.get_attribute("data-nav")
        target = next((spot for spot in SPOTS if spot["id"] == nav_id), None)
        await button.tap()
        await pg.wait_for_timeout(900)
        s = await pg.evaluate(ST)
        to = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.navTo') || 'null')")
        check("6_go_to_starts_on_the_map", s["sec"] == "map" and not s["page"] and to and
              target is not None and abs(to["lat"] - target["lat"]) < 1e-4 and
              abs(to["lon"] - target["lon"]) < 1e-4 and
              await pg.evaluate("document.body.classList.contains('navigating')"), [s, to, nav_id, target])
        await pg.go_back(); await pg.wait_for_timeout(600); s = await pg.evaluate(ST); check("6_and_back_is_the_list", s["page"] and s["on"] == ["spots"], s)

        # ---- 7. the boat's speed and the harbor
        await pg.evaluate("(() => { const e = document.querySelector('#setKn'); e.value = 30; e.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(300); R = await rows(pg); s = await pg.evaluate(ST)
        bad = [(n, r["text"]) for n, r in R.items() if run(far[n], 30) not in r["text"]]
        check("7_a_new_speed_in_settings_changes_every_run_time", "30 kn" in s["note"] and not bad, [s["note"], bad[:2]])
        await pg.evaluate("(() => { const e = document.querySelector('#rbSpeed'); e.value = 12; e.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(300); s = await pg.evaluate(ST); R = await rows(pg)
        check("7_and_so_does_the_route_tools", "12 kn" in s["note"] and run(far["The 302"], 12) in R["The 302"]["text"], [s["note"], R["The 302"]["text"]])
        await pg.evaluate("(() => { const e = document.querySelector('#port'); e.value = '%d'; e.dispatchEvent(new Event('change', { bubbles: true })); })()" % PI["Oceanside Harbor"]); await pg.wait_for_timeout(700); s = await pg.evaluate(ST); R = await rows(pg)
        h = SP["ports"][PI["Oceanside Harbor"]]; near = min(SPOTS, key=lambda x: nm((h["lat"], h["lon"]), (x["lat"], x["lon"])))["n"]
        check("7_another_harbor_sorts_again", "Oceanside Harbor" in s["note"] and next(iter(R)) == near, [s["note"], near, list(R)[:2]])
        bay = R.get("South Bay flats") or next((r for n, r in R.items() if "Fiesta" in n or "South Bay" in n), None)
        check("7_a_place_inside_a_bay_says_the_way_is_longer", bay and "by water it’s farther" in bay["text"] and "Bay: tide sets the flow" in bay["text"], bay)
        check("no_page_errors", not pg.errs, pg.errs); await pg.context.close()

        # ---- 8. what didn't load is said
        pg = await app(down=("mpa.json",)); s = await spots(pg)
        check("8_without_the_reserve_map_the_list_says_it_isnt_checked", s["list"] and "reserve map hasn’t loaded" in s["note"], s); check("8_no_page_errors", not pg.errs, pg.errs); await pg.context.close()
        pg = await app(down=("currents.json", "now.json")); s = await spots(pg); R = await rows(pg)
        check("8_without_currents_the_rest_stands", s["list"] and len(R) == len(SPOTS) and not any(re.search("undefined|NaN|null", r["text"]) for r in R.values()), [s, list(R.values())[:1]]); check("8_no_page_errors_either", not pg.errs, pg.errs); await pg.context.close()

        # ---- 9. every look, every size
        for look, vp in (("day", (390, 844)), ("sun", (390, 844)), ("night", (390, 844)), ("nv", (390, 844)), ("day", (320, 568)), ("night", (375, 667)), ("day", (844, 390)), ("day", (820, 1180))):
            pg = await app(vp=vp, look=look); s = await spots(pg); await patient.until(pg, "document.querySelectorAll('#spotList .spnote').length > 5", 9000); r = await pg.evaluate(LOOK)
            check(f"9_words_big_clear_and_whole_{look}_{vp[0]}x{vp[1]}", s["list"] and s["inPage"] and not r["small"] and not r["pale"] and not r["cut"] and r["wide"] <= 0, r)
            if SHOTS:
                await pg.screenshot(path=f"{SHOTS}/{look}-{vp[0]}.png"); await pg.evaluate("(document.querySelector('#spotList .spot-off') || document.querySelector('#spotList li')).scrollIntoView({ block: 'center' })"); await pg.wait_for_timeout(200); await pg.screenshot(path=f"{SHOTS}/{look}-{vp[0]}-notes.png")
            await pg.context.close()

        # ---- 10. its own switch: off is the panel over the map, with the same rows
        pg = await app(swap=(r"(pages:\s*\{[^}]*?spots:\s*)(?:true|!0)", r"\1false")); s = await spots(pg); R = await rows(pg)
        check("10_switched_off_it_is_the_panel_over_the_map", not s["page"] and s["list"] and not s["inPage"] and s["sheet"] == "full" and len(R) == len(SPOTS), s)
        await pg.evaluate("document.querySelector('#spotList [data-spot]').click()"); await pg.wait_for_timeout(700); s = await pg.evaluate(ST); check("10_and_a_row_still_shows_on_the_map", s["sec"] == "map" and s["card"] and s["sheet"] == "closed", s)
        check("10_no_page_errors", not pg.errs, pg.errs); await pg.context.close(); await b.close()

asyncio.run(main())
print(f"{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else ""))
sys.exit(1 if fails else 0)
