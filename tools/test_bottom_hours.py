"""The surface current by the hour in the 3-D view (spec: "Better maps than the rivals", part 5, "Current by the hour in 3-D", Kyle, Dec 29, 2026): a slider from Now to 24 hours
ahead moves the arrows, the pink and the words together, always said as a forecast. The ground and its water are invented, but for the last test, which reads a made-up forecast through the app itself.
    python3 tools/run_gate.py --only test_bottom_hours.py"""
import base64, re
import test_bottom_screen as T
from test_bottom_bank import opened, drawn, SKINS, STEEP, PINK_SIDES
from test_bottom_boat import boat, drift
from test_bottom_join import until

# Now it runs north-northwest (the harness's own reading); from the third hour on it runs back.
TURNS = "k => k > 24 ? null : k < 3 ? {u: -.05, v: .1, kn: .22} : {u: .05, v: -.1, kn: .22}"
ENDS = "k => k > 10 ? null : {u: .05, v: -.1, kn: .22}"
ROUGH = "often 2 to 4 hours off"
async def says(page, q): return await page.evaluate("q => { const e = document.querySelector(q); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : null; }", q)
async def slide(page, h): await page.evaluate("h => { const e = document.querySelector('#b3dHourIn'); e.value = h; e.dispatchEvent(new Event('input', {bubbles: true})); }", h); await page.wait_for_timeout(700)
STATE = "() => { const e = document.querySelector('#b3dHourIn'); return [+e.value, e.getAttribute('aria-valuetext'), +e.min, +e.max]; }"
ARROWS = "() => [...document.querySelectorAll('#b3dOverlay .b3dArrow')].map(e => e.getAttribute('d') || '').join('')"
LOOK = "document.dispatchEvent(new Event('visibilitychange'))"
LATER = "m => { const now = Date.now(); Date.now = () => now + m * 60000; }"
async def tap(page, dx, dy):
    x, y = await page.evaluate("([a, b]) => { const q = trial.view.at(...trial.at(a, b)); return [q.x, q.y]; }", [dx, dy]); await page.touchscreen.tap(x, y); await page.wait_for_timeout(150); return await says(page, "#b3dPick")


async def one_hour_for_all(browser, base):
    async with opened(browser, base, STEEP, hours=TURNS) as page:   # noon on a Friday
        await drawn(page); await page.evaluate(SKINS); assert await says(page, "#b3dHour") == "Now · measured by radar" and await page.evaluate(STATE) == [0, "Now, measured by radar", 0, 24]
        words = await says(page, "#b3dFlow"); assert "radar, 7 PM" in words and ROUGH not in words, words
        a, arrows, look = await page.evaluate(PINK_SIDES), await page.evaluate(ARROWS), await page.evaluate("trial.view.look()"); assert a[0] > a[1] + 40, a
        n = await page.evaluate("trial.asked.length"); told = await tap(page, 120, -330); assert told.endswith("faces the surface current"), told
        await slide(page, 4); assert await says(page, "#b3dHour") == "Fri 4 PM · forecast" and await page.evaluate(STATE) == [4, "Fri 4 PM, forecast", 0, 24]
        b, words = await page.evaluate(PINK_SIDES), await says(page, "#b3dFlow"); assert b[1] > b[0] + 40, ("the pink is on the other side", b)
        assert words.startswith("Surface current 0.22 kn, forecast for Fri 4 PM, " + ROUGH) and "steep sides facing the surface current" in words, words
        assert await page.evaluate(ARROWS) not in ("", arrows) and "face" not in (told := await says(page, "#b3dPick")), ("the place that was tapped is told again", told)
        told = await tap(page, -120, 330); assert told.endswith("would face the surface current Fri 4 PM"), told
        assert await page.evaluate("trial.view.look()") == look and await page.evaluate("trial.asked.length") == n, "the view stays, and nothing is loaded"
        await slide(page, 0); c = await page.evaluate(PINK_SIDES); assert c[0] > c[1] + 40 and await page.evaluate(ARROWS) == arrows and ROUGH not in await says(page, "#b3dFlow"), "back to Now"
        await slide(page, 14); assert await says(page, "#b3dHour") == "Sat 2 AM · forecast"
        # Current switched off takes it away and goes back to Now; the other colors keep the hour
        await slide(page, 4); await page.locator("#b3dTemp").click(); await page.wait_for_timeout(300); assert await says(page, "#b3dHour") == "Fri 4 PM · forecast" and "Fri 4 PM" in await says(page, "#b3dFlow")
        await page.locator("#b3dCurrent").click(); await page.wait_for_timeout(300); assert await says(page, "#b3dHours") is None and await page.evaluate(ARROWS) == ""
        await page.locator("#b3dCurrent").click(); await page.wait_for_timeout(300); assert await says(page, "#b3dHour") == "Now · measured by radar" and "radar, 7 PM" in await says(page, "#b3dFlow")


async def buttons_and_keys(browser, base):
    async with opened(browser, base, STEEP, hours=TURNS) as page:
        await drawn(page); less, more = page.get_by_role("button", name="One hour earlier"), page.get_by_role("button", name="One hour later")
        for b in (less, more): r = await b.bounding_box(); assert r["width"] >= 44 and r["height"] >= 44, r
        assert await less.get_attribute("aria-disabled") == "true" and await more.get_attribute("aria-disabled") == "false"; await less.click(force=True); assert (await page.evaluate(STATE))[0] == 0
        for _ in range(3): await more.click()
        await page.wait_for_timeout(500); assert await says(page, "#b3dHour") == "Fri 3 PM · forecast" and "Fri 3 PM" in await says(page, "#b3dFlow") and await less.get_attribute("aria-disabled") == "false"
        await less.click(); await page.wait_for_timeout(500); assert (await page.evaluate(STATE))[0] == 2 and "Fri 2 PM" in await says(page, "#b3dFlow")
        await slide(page, 24); assert await more.get_attribute("aria-disabled") == "true"; await more.focus(); await page.keyboard.press("Enter"); await page.wait_for_timeout(200); assert (await page.evaluate(STATE))[0] == 24 and await page.evaluate("document.activeElement.getAttribute('aria-label')") == "One hour later"
        await page.locator("#b3dHourIn").focus(); await page.keyboard.press("ArrowLeft"); await page.wait_for_timeout(500); assert (await page.evaluate(STATE))[:2] == [23, "Sat 11 AM, forecast"] and "Sat 11 AM" in await says(page, "#b3dFlow")
        assert await page.locator("#b3dHourIn").get_attribute("aria-label") == "Hour of the surface current"
        # a finger along it: the picture ends on the hour the finger ends on, painted a few times and not for every step
        r = await page.locator("#b3dHourIn").bounding_box(); assert r["height"] >= 28, r; await page.evaluate("() => { trial.skins = 0; const v = trial.view, real = v.skin; v.skin = i => { trial.skins++; return real(i); }; }"); await slide(page, 0)
        await page.evaluate("() => { trial.skins = 0; const e = document.querySelector('#b3dHourIn'); for (let h = 1; h <= 20; h++) { e.value = h; e.dispatchEvent(new Event('input', {bubbles: true})); } }")
        assert await says(page, "#b3dHour") == "Sat 8 AM · forecast", "the title goes with the finger"; await page.wait_for_timeout(700); assert 1 <= await page.evaluate("trial.skins") <= 2 and "Sat 8 AM" in await says(page, "#b3dFlow")


async def no_forecast(browser, base):
    async with opened(browser, base, STEEP) as page:   # none on the phone: the view is as it was
        await drawn(page); assert await says(page, "#b3dHours") is None and "radar, 7 PM" in await says(page, "#b3dFlow")
    async with opened(browser, base, STEEP, hours=ENDS) as page:   # it ends before the slider does: said, and nothing drawn
        await drawn(page); await page.evaluate(SKINS); await slide(page, 12); words = await says(page, "#b3dFlow"); assert words == "No surface current forecast for Sat 12 AM here", words
        assert await page.evaluate(ARROWS) == "" and max(await page.evaluate(PINK_SIDES)) < 5 and await says(page, "#b3dHour") == "Sat 12 AM · no forecast", await says(page, "#b3dHour")
        await slide(page, 10); assert "Fri 10 PM" in await says(page, "#b3dFlow") and await page.evaluate(ARROWS)
        # it goes while the view is open: back to Now, and the slider goes too
        await page.evaluate("() => { trial.blind = true; }"); await page.evaluate(LOOK); await page.wait_for_timeout(500); assert await says(page, "#b3dHours") is None and "radar, 7 PM" in await says(page, "#b3dFlow")
        await page.evaluate("() => { trial.blind = false; }"); await page.evaluate(LOOK); await page.wait_for_timeout(500); assert await says(page, "#b3dHour") == "Now · measured by radar", "and it comes with a new forecast"
    # no reading now, but a forecast
    async with opened(browser, base, STEEP, hours=TURNS, now=None) as page:
        await drawn(page); assert await says(page, "#b3dHour") == "Now" and await says(page, "#b3dFlow") == "No surface current reading here"; await slide(page, 4); assert "Fri 4 PM" in await says(page, "#b3dFlow")


async def time_passes(browser, base):
    async with opened(browser, base, STEEP, hours=TURNS) as page:
        await drawn(page); await slide(page, 4); await page.evaluate(LATER, 61); await page.evaluate(LOOK); await page.wait_for_timeout(500)
        assert (await page.evaluate(STATE))[0] == 3 and await says(page, "#b3dHour") == "Fri 4 PM · forecast", await page.evaluate(STATE)
        await page.evaluate(LATER, 180); await page.evaluate(LOOK); await page.wait_for_timeout(500); assert (await page.evaluate(STATE))[0] == 0 and await says(page, "#b3dHour") == "Now · measured by radar" and "radar, 7 PM" in await says(page, "#b3dFlow")


async def just_after_the_hour(browser, base):
    # the clock has turned and nothing was read again yet: a step goes from the hour that's shown
    for later, name, says_now in ((True, "One hour later", "Fri 5 PM · forecast"), (False, "One hour earlier", "Fri 3 PM · forecast")):
        async with opened(browser, base, STEEP, hours=TURNS) as page:
            await drawn(page); await slide(page, 4); await page.evaluate(LATER, 61); await page.evaluate("name => document.querySelector(`[aria-label='${name}']`).click()", name); assert await says(page, "#b3dHour") == says_now, (name, await says(page, "#b3dHour"))
    async with opened(browser, base, STEEP, hours=TURNS) as page:
        await drawn(page); await slide(page, 1); await page.evaluate(LATER, 61); await page.evaluate("document.querySelector('#b3dEarlier').click()"); await page.wait_for_timeout(500); assert await says(page, "#b3dHour") == "Now · measured by radar" and "radar, 7 PM" in await says(page, "#b3dFlow")
        await slide(page, 24); await page.evaluate("document.querySelector('#b3dLater').click()"); assert (await page.evaluate(STATE))[0] == 24


async def other_squares_and_boat(browser, base):
    async with opened(browser, base, STEEP, hours=TURNS) as page:   # out and in again: the hour stays
        await drawn(page); await slide(page, 4); await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, 2); assert await says(page, "#b3dHour") == "Fri 4 PM · forecast" and "Fri 4 PM" in await says(page, "#b3dFlow")
    async with opened(browser, base, STEEP, hours=TURNS, boat=boat(100, 100)) as page:   # a boat that isn't drifting: both are there
        await drawn(page); await slide(page, 4); assert "Under the boat" in await says(page, "#b3dTrip") and await says(page, "#b3dHour") == "Fri 4 PM · forecast"
        await page.evaluate("d => { trial.drift = d; }", drift(100, 100)); await until(page, "!document.querySelector('#b3dHours').checkVisibility()"); await page.wait_for_timeout(500); assert "radar, 7 PM" in await page.locator("#b3dFlowText").inner_text(), "a drift is about now"
        await page.evaluate("() => { trial.drift = null; }"); await until(page, "document.querySelector('#b3dHours').checkVisibility()"); assert await says(page, "#b3dHour") == "Now · measured by radar"


LONG = "k => ({u: .02, v: -.05, kn: .1, words: 'Surface current ' + (k ? '0.1 kn slight downhill (ESE), forecast for Sat 12 AM, often 2 to 4 hours off' : '0.1 kn slight downhill (ESE), radar, 11:00 AM')})"   # the app's longest usual words


async def fits(browser, base):
    for size in ((320, 568), (375, 667), (390, 844), (568, 320), (844, 390), (820, 1180)):
        async with opened(browser, base, viewport=size, hours=LONG) as page:
            await drawn(page); await slide(page, 12)
            for told in (False, True):
                if told: await page.touchscreen.tap(size[0] * (.8 if size[1] < 481 else .5), size[1] * .42); await page.wait_for_timeout(300)
                bad = [] if told else await page.evaluate("""() => { const e = document.querySelector('#b3dHour'), was = e.textContent, out = []; for (const t of ['Now · measured by radar', 'Now · Navy drift model', 'Wed 12 PM · no forecast']) { e.textContent = t; const r = document.createRange(); r.selectNodeContents(e); const w = r.getBoundingClientRect(), b = e.getBoundingClientRect(); if (w.width > b.width + .5 || b.height > 24) out.push([t, w.width, b.width]); } e.textContent = was; return out; }""")
                bad += await page.evaluate("""told => { const out = [], box = q => document.querySelector(q).getBoundingClientRect(), h = box('#b3dHours'), hit = (a, b) => a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5;
                    if (h.left < 0 || h.right > innerWidth + .5 || h.bottom > innerHeight) out.push(['off', h.left, h.right, h.bottom]);
                    for (const q of ['.b3dBar', '.b3dControls', '.b3dFoot', '#b3dFacts']) if (hit(h, box(q))) out.push(['on', q]);
                    for (const e of document.querySelectorAll('#b3dHours *')) if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' && e.tagName !== 'INPUT') out.push(['cut', e.id || e.tagName, e.scrollWidth, e.clientWidth]);
                    if (box('#b3dHour').height > 24) out.push(['two lines', box('#b3dHour').height]);
                    const plates = [...document.querySelectorAll('#b3dLabels .b3dLabel, #b3dLabels .b3dNum, #b3dLabels .b3dKnots')].map(e => e.getBoundingClientRect()); if (plates.some(p => hit(p, h))) out.push('labels touch');
                    const free = box('#b3dHours').top - box('.b3dTop').bottom; if (!told && innerHeight > 500 && free < innerHeight * (innerHeight < 600 ? .33 : .4)) out.push(['little of the bottom left', free]);
                    if (!document.querySelector('.b3dFoot').innerText.includes('not for navigation') || box('.b3dFoot').bottom > innerHeight) out.push(['the advisory', box('.b3dFoot').bottom, box('.b3dTop').bottom, box('#b3dFacts').height, h.height, box('.b3dFoot').height]); return out; }""", told)
                assert not bad, (size, told, bad)


async def night_red(browser, base):
    async with opened(browser, base, STEEP, hours=TURNS) as page:   # nothing white-hot in the dark, and the bar still tells where the hour is
        await drawn(page); await page.evaluate("document.documentElement.classList.contains('night') || document.querySelectorAll('html, body').forEach(e => e.classList.add('night', 'red'))"); await slide(page, 12)
        got = await page.evaluate("""() => { const e = document.querySelector('#b3dHourIn'), s = getComputedStyle(e), ink = getComputedStyle(document.querySelector('#b3dScreen')).getPropertyValue('--ink3d').trim(); return [s.getPropertyValue('--track').trim() === ink, s.getPropertyValue('--rest').trim(), getComputedStyle(document.querySelector('#b3dHour')).color]; }""")
        assert got == [True, "#5b2a22", "rgb(185, 185, 185)"], got


async def through_the_app(browser, base):
    """The app's own reader: a forecast on radar water, the Navy's day average off Mexico, nothing on land."""
    enc = lambda a: base64.b64encode(bytes(v & 255 for v in a)).decode()
    ny = nx = 21; day = [0] * 26; day[0], day[13], day[14] = -5, 10, -40   # cm/s: north-northwest in the end, at first pushed south, so it turns as the hours go
    t0h = int(T.DAY.timestamp() // 3600) - 1
    forecast = dict(v=1, built="2026-12-25T19:20Z", t0="2026-12-25T19:00Z", t0h=t0h, hours=72, per=[12.42, 12.0, 12.66, 23.93, 25.82], tauB=6, tauF=3, box=[32, 34, -119, -117], leads=[24, 48], score={}, grids=[dict(name="2 km", lat0=32.5, lon0=-118.8, dlat=.02, dlon=.02, nx=nx, ny=ny, t0h=t0h, hours=72, cells=nx * ny, p=enc(day * (nx * ny)))])
    n = nx * ny; raw = lambda v: "i8:" + base64.b64encode(bytes([v & 255]) * n).decode(); hour = "2026-12-25T19:00Z"   # the radar's own reading beside it
    currents = dict(v=1, built="2026-12-25T19:20Z", source="test", grids=[dict(name="2 km", lat0=32.5, lon0=-118.8, dlat=.02, dlon=.02, nx=nx, ny=ny, nu=raw(-5), nv=raw(10), du=raw(-5), dv=raw(10), nowEnd=hour, nowHours=1, dayStart="2026-12-24T19:00Z", dayEnd=hour, dayHours=25, cellsNow=n, cellsDay=n, qc={})])
    async with T.app(browser, base, enabled=True) as (page, _):
        await page.route("**/data/curfc.json*", lambda r: r.fulfill(json=forecast)); await page.route("**/data/currents.json*", lambda r: r.fulfill(json=currents))
        await page.route(re.compile(r"/bottomscreen\.js"), lambda r: r.fulfill(content_type="text/javascript", body="window.SFCBottomScreen = {open: o => { window.asked = o.data; return true; }};"))
        await page.reload(wait_until="domcontentloaded"); await until(page, "document.body.dataset.ready === '1'"); await page.evaluate("() => { SFCDepth.get = async () => new Int16Array(258 * 258).fill(-2000); }")
        await T.tap_place(page); await page.evaluate("document.querySelector('#b3dReadout').hidden = false"); await page.locator("#b3dReadout").click(); await until(page, "window.asked"); await until(page, "asked.ahead({lat: 32.7, lng: -118.6}, Date.now() + 36e5)")
        at = "([lat, lng, h]) => { const t = Math.floor(Date.now() / 36e5) * 36e5 + h * 36e5; return [asked.current({lat, lng}, t), asked.ahead({lat, lng}, t), asked.clock(t)]; }"
        early, late = [await page.evaluate(at, [32.7, -118.6, h]) for h in (1, 23)]
        assert early[2] == "Fri 1 PM" and late[2] == "Sat 11 AM" and early[1] and late[1], (early, late)
        assert early[0]["v"] < 0 < late[0]["v"] and re.search(r"^Surface current \d\.\d kn [a-z ]+ \(SSW\), forecast for Fri 1 PM, often 2 to 4 hours off$", early[0]["words"]) and re.search(r"^Surface current 0\.2 kn [a-z ]+ \(NNW\), forecast for Sat 11 AM, often 2 to 4 hours off$", late[0]["words"]), (early, late)
        for place in ([32.67, -117.05, 6], [31.0, -119.5, 6], [32.7, -118.6, 90]): r = await page.evaluate(at, place); assert r[0] is None and not r[1], (place, r)   # on land, past the forecast, past its end


if __name__ == "__main__":
    raise SystemExit(T.main({"01-one-hour-for-all": one_hour_for_all, "02-buttons-and-keys": buttons_and_keys, "03-no-forecast": no_forecast, "04-time-passes": time_passes, "05-other-squares-and-boat": other_squares_and_boat, "06-fits": fits, "07-through-the-app": through_the_app, "08-night-red": night_red, "09-just-after-the-hour": just_after_the_hour}))
