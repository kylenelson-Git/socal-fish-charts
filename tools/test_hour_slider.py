"""Any hour of a forecast day for the map's current arrows: the slider in the Currents shelf (spec: "Current forecast, hour by hour", approved by
Kyle Dec 25, 2026). Built switched off with the place's bars (CFG.hourBars in web/app.js). Nothing new is downloaded.
    python3 tools/run_gate.py --only test_hour_slider.py        (ONLY=turn,shownow runs those parts; changes has its own file, test_hour_changes.py)"""
import asyncio, base64, datetime, json, os, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('SLIDER_SHOTS', '/tmp/slider-shots'); os.makedirs(OUT, exist_ok=True)
UTC, PT8 = datetime.timezone.utc, datetime.timedelta(hours=-8)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # Fri Dec 11, 12:15 PM Pacific; the sample forecast ends Mon Dec 14, 9 AM
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "low": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
AT = (33.2, -118.9)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
STATE = """(() => { const $ = s => document.querySelector(s), txt = s => $(s) ? $(s).textContent.replace(/\\s+/g, ' ').trim() : null, box = e => { const r = e.getBoundingClientRect(); return r.width ? [r.left, r.top, r.right, r.bottom].map(v => Math.round(v * 10) / 10) : null; }, el = $('#hrSlide'), shelf = $('#wbShelf'), c = sfcT.D && sfcT.layers.reading(33.2, -118.9).cur;
  const parts = shelf.hidden ? [] : [...shelf.querySelectorAll('button, .hrname, .hrmarks i')].filter(e => box(e)), over = ['#tools button', '#views', '#stamp', '#brandHome', '#btnFc', '#wbC', '#wbT', '#low'].flatMap(q => [...document.querySelectorAll(q)]).map(e => [e.id || e.textContent.slice(0, 20), box(e)]).filter(x => x[1]), S = box(shelf);
  return { open: !shelf.hidden, name: txt('#wbShelf .hr [role=status]'), s: el && box(el) ? { v: +el.value, min: +el.min, max: +el.max, label: el.getAttribute('aria-label'), text: el.getAttribute('aria-valuetext'), b: box(el), from: el.style.getPropertyValue('--a'), to: el.style.getPropertyValue('--b') } : null, there: !!el,
    btn: [...document.querySelectorAll('#wbShelf .hr button')].map(e => ({ off: e.disabled, b: box(e) })), marks: [...document.querySelectorAll('#wbShelf .hrmarks i')].filter(e => box(e)).map(e => ({ t: e.textContent, b: box(e) })), t: c && c.t, kind: c && c.kind, note: [...document.querySelectorAll('#legend .dnote')].map(e => e.textContent.replace(/\\s+/g, ' ').trim()).filter(x => /urrent/.test(x)).join('|'), day: txt('#curDay'), fc: txt('#btnFc'),
    shelf: S, clash: S ? over.filter(([, o]) => o[0] < S[2] - .5 && o[2] > S[0] + .5 && o[1] < S[3] - .5 && o[3] > S[1] + .5).map(x => x[0]) : [], cut: parts.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.textContent), out: parts.filter(e => { const r = e.getBoundingClientRect(); const row = getComputedStyle(e.closest('.hr') || e).position === 'absolute' ? [0, 0, innerWidth] : S; return r.left < row[0] - .5 || r.right > row[2] + .5 || r.top < 0 || r.bottom > innerHeight; }).map(e => e.textContent), focus: document.activeElement === el, rd: txt('#rdCur .hrhead') }; })()"""
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .8) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#wbShelf .hrname, #wbShelf .hrmarks i, #wbShelf .hr button:not(:disabled)')].filter(e => e.getBoundingClientRect().width).map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.textContent, +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5); })()"""
pt = lambda ms: datetime.datetime.fromtimestamp(ms / 1000, UTC) + PT8 if ms else None
at = lambda s: (pt(s["t"]).strftime("%a %-I %p") if s["t"] else None)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, on=True, fix=FIX, days=True, slow=None, chart=True):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", "cur": "now", **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.asked = []; pg.on("pageerror", lambda e: (errs.append(str(e)[:200]), print("page error:", (e.stack or str(e))[:300], flush=True))); pg.on("request", lambda r: pg.asked.append(r.url)); await pg.clock.install(time=fix)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if slow:
                async def cut(route): d = await (await route.fetch()).json(); slow(d); await route.fulfill(status=200, content_type='application/json', body=json.dumps(d))
                await pg.route("**/data/curfc.json*", cut)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"type": "FeatureCollection", "updated": fix.isoformat(), "features": []})))
            if not chart: await pg.route("**/data/app.json*", lambda r: r.fulfill(status=500, body="no"))
            await pg.goto(BASE); await (pg.wait_for_selector("body[data-ready='1']", timeout=60000) if chart else pg.wait_for_function("() => window.sfcT && sfcT.layers && sfcT.FC", timeout=60000))
            await pg.wait_for_function("() => sfcT.layers.ready() && sfcT.FC !== undefined", timeout=20000)
            await pg.evaluate("on => sfcT.hourBars.on(on)", on)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400)
            if days:
                await pg.click("#btnFc"); await pg.click("#curDay")
                await pg.wait_for_function("() => !document.querySelector('#wbShelf').hidden && !/Loading/.test(document.querySelector('#wbShelf').textContent)", timeout=9000)
            return ctx, pg, errs
        async def st(pg, ms=150): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def pick(pg, name): await pg.click(f"#wbShelf .days button:has-text('{name}')"); return await st(pg, 400)
        async def step(pg, k): await pg.click(f"#wbShelf .hr button[data-hr='{k}']"); return await st(pg)
        async def slide(pg, v): await pg.evaluate("v => { const e = document.querySelector('#hrSlide'); e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", v); return await st(pg)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); [await x.unroute_all(behavior="ignoreErrors") for x in ctx.pages]; await ctx.close()   # (a file still being served as the page goes isn't a fault)

        MORE = "(() => { const m = [...document.querySelectorAll('#readout button')].find(e => /^More/.test(e.textContent.trim())); if (m && m.getAttribute('aria-expanded') !== 'true') m.click(); })()"
        async def goto(ctx, pg):
            await ctx.grant_permissions(["geolocation"], origin=BASE.rstrip("/")); await ctx.set_geolocation({"latitude": 33.40, "longitude": -117.95, "accuracy": 8})
            await pg.evaluate("void sfcT.map.fire('click', { latlng: L.latLng(33.2, -118.2) })"); await pg.wait_for_timeout(700); await pg.click("#goIt"); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def panel(pg, big):
            if await pg.evaluate("document.body.classList.contains('navdash')") != big: await pg.click("#navDashBtn"); await pg.wait_for_timeout(500)

        async def off():
            ctx, pg, errs = await page(on=False); s = await pick(pg, "Sat"); check("off_there_is_no_slider", not s["there"] and s["name"] == "2 PM", s)
            s = await step(pg, 1); check("off_the_steps_are_three_hours_as_before", s["name"] == "5 PM" and at(s) == "Sat 5 PM", [s["name"], at(s)]); await close(ctx, "off", errs)

        async def hours():
            ctx, pg, errs = await page(); s = await pick(pg, "Sat"); n = len(pg.asked)
            check("a_forecast_day_has_a_slider_over_its_24_hours", s["s"] and [s["s"]["min"], s["s"]["max"], s["s"]["v"], s["s"]["from"], s["s"]["to"]] == [0, 23, 14, "0%", "100%"] and s["name"] == "2 PM", s)
            if not s["s"]: await ctx.close(); return
            check("its_clock_is_marked", [m["t"] for m in s["marks"]] == ["12 AM", "6", "Noon", "6", "11 PM"], s["marks"])
            s = await step(pg, 1); check("later_moves_one_hour", s["name"] == "3 PM" and s["s"]["v"] == 15 and at(s) == "Sat 3 PM" and s["kind"] == "fc", [s["name"], s["s"], at(s)])
            s = await step(pg, -1); s = await step(pg, -1); check("earlier_too", s["name"] == "1 PM" and at(s) == "Sat 1 PM", [s["name"], at(s)])
            s = await slide(pg, 6); check("the_arrows_the_strip_and_the_button_name_the_same_hour", at(s) == "Sat 6 AM" and s["note"] == "Current forecast, Sat 6 AM" and s["day"].startswith("Sat6 AM") and s["name"] == "6 AM" and s["s"]["text"] == "Sat 6 AM", s)
            got = []
            for v in range(24): s = await slide(pg, v); got.append(at(s))
            check("every_hour_of_the_day_can_be_shown", got == [(datetime.datetime(2026, 12, 12, h)).strftime("%a %-I %p") for h in range(24)], got)
            check("at_the_days_ends_a_step_stops", s["btn"][1]["off"] and not s["btn"][0]["off"], s["btn"]); s = await slide(pg, 0); check("and_at_its_start", s["btn"][0]["off"] and not s["btn"][1]["off"], s["btn"])
            s = await slide(pg, 19); s = await pick(pg, "Sun"); check("changing_the_day_keeps_the_hour", at(s) == "Sun 7 PM" and s["s"]["v"] == 19, [at(s), s["s"]])
            s = await pick(pg, "Mon"); check("a_day_without_that_hour_takes_the_nearest_it_has", at(s) == "Mon 9 AM" and s["s"]["v"] == 9 and s["btn"][1]["off"], [at(s), s["s"], s["btn"]])
            s = await slide(pg, 20); check("past_the_forecasts_end_cant_be_picked", at(s) == "Mon 9 AM" and s["s"]["v"] == 9, [at(s), s["s"]])
            check("nothing_was_downloaded", not [u for u in pg.asked[n:] if "/data/" in u or "ndbc" in u or "radar" in u], pg.asked[n:][:5])
            s = await pick(pg, "Thu"); check("a_past_day_keeps_its_three_hour_steps_and_no_slider", not s["there"] and s["note"].startswith("Measured current, Thu"), [s["there"], s["note"]])
            a = s["t"]; s = await step(pg, -1); check("a_past_step_is_a_radar_hour", a - s["t"] == 3 * 36e5, [a, s["t"]]); await close(ctx, "hours", errs)

        async def today():
            ctx, pg, errs = await page(); s = await st(pg); check("today_starts_at_now", s["s"] and s["name"] == "Now" and s["s"]["v"] == 12 and s["s"]["text"] == "Now" and s["btn"][0]["off"] and s["kind"] == "now", s)
            if not s["s"]: await ctx.close(); return
            s = await step(pg, 1); check("the_next_hour_is_the_forecasts", s["name"] == "1 PM" and at(s) == "Fri 1 PM" and s["note"] == "Current forecast, Fri 1 PM" and s["s"]["v"] == 13, [s["name"], at(s), s["note"], s["s"]])
            s = await slide(pg, 23); check("up_to_the_days_last", at(s) == "Fri 11 PM" and s["btn"][1]["off"], [at(s), s["btn"]])
            s = await slide(pg, 3); check("hours_already_passed_cant_be_picked_and_now_is_now", s["name"] == "Now" and s["s"]["v"] == 12 and not s["note"] and s["day"].startswith("Now"), [s["name"], s["s"], s["note"], s["day"]])
            await slide(pg, 13); await pg.clock.fast_forward("01:00:00"); s = await st(pg, 400); check("an_hour_that_has_come_goes_back_to_now", s["name"] == "Now" and s["s"]["v"] == 13 and not s["note"], [s["name"], s["s"], s["note"]]); await close(ctx, "today", errs)

        async def keys():
            ctx, pg, errs = await page(); s = await pick(pg, "Sat")
            if not s["s"]: check("keyboard", False); await ctx.close(); return
            check("it_is_named_for_a_screen_reader", s["s"]["label"] == "Hour of the day" and s["s"]["text"] == "Sat 2 PM", s["s"])
            await pg.focus("#hrSlide"); await pg.keyboard.press("ArrowRight"); s = await st(pg); check("the_arrow_keys_move_an_hour_and_keep_their_place", at(s) == "Sat 3 PM" and s["focus"] and s["s"]["text"] == "Sat 3 PM", [at(s), s["focus"], s["s"]])
            await pg.keyboard.press("Home"); s = await st(pg); check("home_is_the_days_first_hour", at(s) == "Sat 12 AM" and s["focus"], at(s)); await pg.keyboard.press("End"); s = await st(pg); check("end_is_its_last", at(s) == "Sat 11 PM", at(s))
            x = s["s"]["b"]; y = (x[1] + x[3]) / 2; await pg.mouse.move(x[2] - 14, y); await pg.mouse.down(); seen = []
            for k in range(1, 9): await pg.mouse.move(x[2] - 14 - k * (x[2] - x[0] - 28) / 10, y); seen.append(at(await st(pg, 40)))
            await pg.mouse.up(); s = await st(pg); check("dragging_moves_the_arrows_all_the_way", len(set(seen)) >= 7 and s["t"] < 1.7e12 + 1e12 and pt(s["t"]).hour in (4, 5), [seen, at(s)]); await close(ctx, "keys", errs)

        async def place():
            ctx, pg, errs = await page(); await pick(pg, "Sat"); await slide(pg, 9)
            tap = "([a, o]) => { sfcT.map.setView([a, o], 10, { animate: false }); sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }"
            await pg.evaluate(tap, list(AT)); await pg.wait_for_timeout(400); await pg.evaluate(tap, list(AT)); await pg.wait_for_timeout(500)
            await pg.evaluate("(() => { const m = [...document.querySelectorAll('#readout button')].find(e => /^More/.test(e.textContent.trim())); if (m && m.getAttribute('aria-expanded') !== 'true') m.click(); })()"); s = await st(pg, 400)
            check("a_tapped_place_opens_at_the_sliders_hour", bool(s["rd"]) and s["rd"].startswith("9 AM"), s["rd"]); await close(ctx, "place", errs)

        async def without():
            def short(d):
                d["hours"] = 30
                for g in d["grids"]: g["hours"] = 30
            ctx, pg, errs = await page(slow=short); s = await pick(pg, "Sat")
            check("a_short_forecast_ends_where_it_ends", bool(s["s"]) and at(s) == "Sat 2 PM", [at(s), s["s"]])
            if s["s"]: s = await slide(pg, 23); check("and_its_later_hours_are_out_of_reach", at(s) == "Sat 3 PM" and s["btn"][1]["off"], [at(s), s["s"]])
            await close(ctx, "short", errs)
            ctx, pg, errs = await page(fix=datetime.datetime(2026, 12, 12, 7, 30, tzinfo=UTC), days=False)   # 11:30 PM: nothing left of today
            await pg.click("#btnFc"); await pg.click("#curDay"); s = await st(pg, 900); check("late_at_night_today_has_no_slider", s["open"] and not s["there"], s); await close(ctx, "late", errs)
            ctx, pg, errs = await page(state={"cur": "day"}); s = await st(pg); check("the_average_is_never_called_now", bool(s["s"]) and s["name"] == "24 h avg" and s["s"]["text"] == "24 h avg", [s["name"], s["s"]]); await close(ctx, "average", errs)

        async def clocks():   # the days the clocks change: 23 and 25 hours, each once
            ctx, pg, errs = await page(days=False); q = "iso => sfcT.hourBars.clock ? sfcT.hourBars.clock(iso).map(t => new Date(t).toLocaleString('en-US', { timeZone: 'America/Los_Angeles', hour: 'numeric' })) : []"
            a, c, d = [await pg.evaluate(q, iso) for iso in ("2027-03-14", "2027-11-07", "2027-01-20")]
            check("spring_forward_has_23_hours", len(a) == 23 and a[1:3] == ["1 AM", "3 AM"], a); check("fall_back_has_25", len(c) == 25 and c[:4] == ["12 AM", "1 AM", "1 AM", "2 AM"] and c[-1] == "11 PM", c); check("any_other_day_24", len(d) == 24 and d[0] == "12 AM" and d[-1] == "11 PM", d); await close(ctx, "clocks", errs)

        async def maps(pg, date, parts):
            day = (date + datetime.timedelta(days=1)).date().isoformat()
            def pack(x): return base64.b64encode(bytes([x]) * 400).decode()
            data = dict(v=1, start=dict(am=str(date.date()), pm=str(date.date())), grid=dict(lat0=32.5, lon0=-119.4, res=.1, nx=20, ny=20))
            async def serve(route): await route.fulfill(json=data)
            await pg.route("**/data/ahead.json", serve)
            async def update(parts, minute):
                data.update(made=f"{date.date()}T19:{minute:02}:00Z", maps=[dict(day=day, part=p, t="t16:"+pack(90 if p=="am" else 100), w="u8:"+pack(9)) for p in parts])
                await pg.evaluate("sfcT.ahead.on({url:'data/ahead.json', map:true})")
            await update(parts, 30)
            return update

        async def repeated():
            fix = datetime.datetime(2027, 11, 6, 20, 15, tzinfo=UTC)
            def shift(d):
                d["built"] = "2027-11-06T20:00:00Z"
                for g in d["grids"]: g["t0h"] += (fix - FIX).days * 24
            ctx, pg, errs = await page(fix=fix, slow=shift)
            await maps(pg, fix, ["am", "pm"]); await pick(pg, "Sun")
            a = await slide(pg, 1); b = await slide(pg, 2)
            second = datetime.datetime(2027, 11, 7, 9, tzinfo=UTC).timestamp() * 1000
            check("both_one_oclocks_have_their_own_name", a["name"] == "1 AM" and b["name"] == "1 AM again" and b["s"]["text"] == "Sun 1 AM again" and "1 AM again" in b["day"] and b["t"] == second == a["t"] + 36e5, [a["s"], b["s"], b["day"]])
            await pg.click("#btnFc"); s = await st(pg)
            check("folded_forecast_names_the_second_hour", "1 AM again" in s["fc"] and "1 AM again" in await pg.get_attribute("#btnFc", "aria-label"), s["fc"])
            await pg.click("#btnFc"); await pg.click("#btnTemps"); await pg.click("#btnTemps"); await pg.click("#curDay"); s = await st(pg)
            check("temps_rejoins_the_exact_hour", s["t"] == second and s["s"]["v"] == 2 and await pg.evaluate("sfcT.ahead.on_screen()") == ["2027-11-07","am"], [s["t"], s["s"]])
            # the tapped place opens on the map's hour: Sunday picked again there keeps the second 1 AM, as the map does
            await pg.click("#btnFc"); await pg.wait_for_timeout(300); await pg.evaluate("([a, o]) => { sfcT.map.setView([a, o], 10, { animate: false }); sfcT.short.tap(a, o); }", list(AT)); await pg.wait_for_timeout(500); await pg.evaluate(MORE); s = await st(pg, 400)
            check("the_place_opens_at_the_second_hour", bool(s["rd"]) and s["rd"].startswith("1 AM again"), s["rd"])
            await pg.click("#rdCur [data-hrday='2027-11-07']"); r = await st(pg); check("its_day_picked_again_stays_there", bool(r["rd"]) and r["rd"].startswith("1 AM again") and r["t"] == second, [r["rd"], r["t"]])
            await pg.click("#rdCur [data-hrday='2027-11-08']"); r = await st(pg); check("another_day_has_one_of_them", bool(r["rd"]) and r["rd"].startswith("1 AM") and "again" not in r["rd"], r["rd"])
            await close(ctx, "repeated", errs)
            ctx, pg, errs = await page(fix=fix, slow=shift, days=False); await goto(ctx, pg); await panel(pg, False)
            await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); await pick(pg, "Sun"); await slide(pg, 2); await panel(pg, True)
            m = await pg.evaluate("(() => { const e = document.querySelector('#mapAt'), r = e.getBoundingClientRect(); return [e.hidden, e.textContent, e.getAttribute('aria-label'), e.scrollWidth <= e.clientWidth + 1 && r.left >= 0 && r.right <= innerWidth]; })()")
            check("go_to_names_the_second_hour_on_screen_and_aloud", not m[0] and "Sun 1 AM again" in m[1] and "Sun 1 AM again" in m[2] and m[3], m); await close(ctx, "repeated_goto", errs)

        # the map left open across the hour: Now moves on, and so do the thumb, its keys and a tapped place's hours
        async def turn():
            for m in (5, 50):   # (whether or not the radar's own age changes its words in the same minutes)
                fix = FIX.replace(minute=m); go = (70 - m) * 60000
                ctx, pg, errs = await page(fix=fix); s = await st(pg); check(f"turn_{m}_starts_at_noon", bool(s["s"]) and s["s"]["v"] == 12 and s["name"] == "Now", s["s"])
                await pg.focus("#hrSlide"); await pg.clock.run_for(go); s = await st(pg, 400); check(f"the_thumb_moves_on_with_now_{m}", s["name"] == "Now" and s["s"]["v"] == 13 and s["focus"], [s["name"], s["s"], s["focus"]])
                await pg.keyboard.press("ArrowRight"); s = await st(pg); check(f"and_the_right_arrow_is_the_next_hour_{m}", at(s) == "Fri 2 PM" and s["s"]["v"] == 14, [at(s), s["s"]]); await close(ctx, f"turn_{m}", errs)
                ctx, pg, errs = await page(fix=fix, days=False); await pg.evaluate("([a, o]) => { sfcT.map.setView([a, o], 10, { animate: false }); sfcT.short.tap(a, o); }", list(AT)); await pg.wait_for_timeout(500); await pg.evaluate(MORE); s = await st(pg, 400)
                check(f"a_place_opens_at_the_next_hour_{m}", bool(s["rd"]) and s["rd"].startswith("1 PM"), s["rd"])
                await pg.clock.run_for(go); s = await st(pg, 400); check(f"and_moves_on_with_the_clock_{m}", bool(s["rd"]) and s["rd"].startswith("2 PM"), s["rd"])
                await pg.focus("#rdCur .hrbars"); await pg.keyboard.press("ArrowRight"); s = await st(pg); check(f"its_right_arrow_skips_nothing_{m}", bool(s["rd"]) and s["rd"].startswith("3 PM"), s["rd"]); await close(ctx, f"turn_place_{m}", errs)

        # Go To's big panel over an open shelf: Show now there, and the shelf that comes back says so
        async def shownow():
            ctx, pg, errs = await page(days=False); await goto(ctx, pg); await panel(pg, False)
            await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); await pick(pg, "Sat"); s = await slide(pg, 16); check("shownow_starts_ahead", at(s) == "Sat 4 PM" and s["name"] == "4 PM", [at(s), s["name"]])
            await panel(pg, True); await pg.click("#mapAt"); await pg.wait_for_timeout(500); await panel(pg, False); s = await st(pg, 300)
            check("show_now_reaches_the_shelf_too", s["open"] and s["kind"] == "now" and s["name"] == "Now" and bool(s["s"]) and s["s"]["v"] == 12 and s["s"]["text"] == "Now" and s["day"].startswith("Now"), [s["open"], s["kind"], s["name"], s["s"], s["day"]]); await close(ctx, "shownow", errs)
            ctx, pg, errs = await page(); await pick(pg, "Sat"); await slide(pg, 16); await pg.evaluate("document.querySelector('#planCurrents').click()"); s = await st(pg, 500)
            check("so_does_trip_plans_way_to_the_currents", not s["open"] or (s["kind"] == "now" and s["name"] == "Now" and s["s"]["v"] == 12), [s["open"], s["kind"], s["name"], s["s"]]); await close(ctx, "shownow_plan", errs)

        # a course running: opening the days moves the map so the boat and its target stand clear of them, and closing them puts it back
        async def course():
            SEE = "(() => { const L_ = sfcT.map, m = L_.getContainer().getBoundingClientRect(), at = (a, o) => { const p = L_.latLngToContainerPoint([a, o]); return [p.x + m.left, p.y + m.top]; }, over = ['#wbShelf', '#difDays', '#views', '#navbar', '#navBack', '#navFull', '#low', '#stamp', '#btnFc', '#curDay', '#tempsDay', '#btnCur', '#btnTemps'].map(q => [q, document.querySelector(q)]).filter(x => x[1] && x[1].getClientRects().length).map(x => [x[0], x[1].getBoundingClientRect()]), under = p => over.filter(([, b]) => p[0] > b.left - 8 && p[0] < b.right + 8 && p[1] > b.top - 8 && p[1] < b.bottom + 8).map(x => x[0]).concat(p[0] < 8 || p[0] > innerWidth - 8 || p[1] < 8 || p[1] > innerHeight - 8 ? ['off the screen'] : []), c = L_.getCenter(); return { boat: under(at(33.40, -117.95)), to: under(at(33.2, -118.2)), view: [+c.lat.toFixed(4), +c.lng.toFixed(4), L_.getZoom()] }; })()"
            for vp, full in (((320, 568), True), ((375, 667), True), ((390, 844), True), ((390, 844), False), ((844, 390), True)):
                k = f"course_{vp[0]}x{vp[1]}{'' if full else '_panel'}"; ctx, pg, errs = await page(vp, days=False); await goto(ctx, pg); await panel(pg, False)
                if full: await pg.click("#navFull"); await pg.wait_for_timeout(400)
                # as someone looks at a trip: the boat low on the screen, where the days will open
                await pg.evaluate("([w, h]) => { const m = sfcT.map, z = m.getZoom(), p = m.project([33.40, -117.95], z); m.setView(m.unproject(p.subtract([w * .4, h * .62]).add([w / 2, h / 2]), z), z, { animate: false }); }", list(vp)); await pg.wait_for_timeout(300)
                was = await pg.evaluate(SEE); await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); await pg.wait_for_timeout(500); v = await pg.evaluate(SEE)
                check(f"{k}_the_boat_stays_in_view", not v["boat"], [was, v]); check(f"{k}_and_never_closer_than_it_was", v["view"][2] <= was["view"][2], [was["view"], v["view"]])
                await pick(pg, "Sat"); await slide(pg, 16); v = await pg.evaluate(SEE); check(f"{k}_and_at_an_hour_ahead", not v["boat"], v); await pg.screenshot(path=f"{OUT}/{k}.png")
                await pg.click("#curDay"); await pg.wait_for_timeout(400); s = await pg.evaluate(SEE); check(f"{k}_the_map_goes_back_as_it_was", s["view"][2] == was["view"][2] and all(abs(a - b) < .006 for a, b in zip(s["view"][:2], was["view"][:2])), [was["view"], s["view"]])   # (two pixels: Leaflet rounds a view to whole ones)
                # a map moved by hand meanwhile is left alone
                await pg.click("#curDay"); await pg.wait_for_timeout(500); await pg.evaluate("void sfcT.map.panBy([60, 40], { animate: false })"); await pg.wait_for_timeout(200); a = await pg.evaluate(SEE); await pg.click("#wbShelf .hr button[data-hr='1']"); await pg.wait_for_timeout(300); await pg.click("#curDay"); await pg.wait_for_timeout(400); b2 = await pg.evaluate(SEE)
                check(f"{k}_a_map_moved_by_hand_stays", a["view"] == b2["view"], [a["view"], b2["view"]]); await close(ctx, k, errs)
            IN = SEE.replace('- 8', '- 0').replace('+ 8', '+ 0')   # (on the smallest phone the big panel leaves the boat just past its edge)
            for vp in ((320, 568), (390, 844)):   # back to Go To's panel with the days still open: the map isn't left as they needed it, with the boat under the panel
                k = f"course_back_{vp[0]}"; ctx, pg, errs = await page(vp, days=False); await goto(ctx, pg); await panel(pg, True); big = await pg.evaluate(IN); check(f"{k}_starts_clear_of_the_panel", not big["boat"], big)
                await pg.click("#navFull"); await pg.wait_for_timeout(400); await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); await pg.wait_for_timeout(500); v = await pg.evaluate(IN)
                check(f"{k}_the_days_moved_it", v["view"] != big["view"] and not v["boat"], [big, v])
                await pg.click("#navBack"); await pg.wait_for_timeout(500); s = await pg.evaluate(IN); check(f"{k}_the_panel_finds_the_boat_clear", not s["boat"] and s["view"][2] == big["view"][2], [big, s])
                await panel(pg, False); await pg.wait_for_timeout(300); s = await pg.evaluate(IN); check(f"{k}_and_the_small_panel_with_the_days", not s["boat"], s); await panel(pg, True); await pg.wait_for_timeout(300); s = await pg.evaluate(IN); check(f"{k}_and_the_big_one_again", not s["boat"], s)
                await pg.screenshot(path=f"{OUT}/{k}.png"); await close(ctx, k, errs)
            ctx, pg, errs = await page((320, 568), days=False); a = await pg.evaluate(SEE); await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); await pg.wait_for_timeout(400)
            check("no_course_no_move", (await pg.evaluate(SEE))["view"] == a["view"], a); await close(ctx, "no_course", errs)

        # the map's chart, the clock, the phone's side or a file changes while the days are open (review, Dec 28, 2026)
        async def changes():
            async def newer(pg):
                async def go(route): d = await (await route.fetch()).json(); d["built"] = "2026-12-11T20:14:00Z"; await route.fulfill(status=200, content_type='application/json', body=json.dumps(d))
                await pg.route("**/data/app.json*", go); check("a_newer_chart_came", (await pg.evaluate("sfcT.refresh()"))["fresh"])
            for how in ("mouse", "touch"):
                ctx, pg, errs = await page(); await pick(pg, "Sat"); x, y, r, low = (await st(pg))["s"]["b"]; X = lambda h: x + 13 + (r - x - 26) * h / 23; Y = (y + low) / 2; cdp = await ctx.new_cdp_session(pg)
                async def finger(kind, h=None):
                    if how == "mouse": await (pg.mouse.up() if h is None else pg.mouse.move(X(h), Y)); await (pg.mouse.down() if kind == "Start" else asyncio.sleep(0))
                    else: await cdp.send("Input.dispatchTouchEvent", {"type": f"touch{kind}", "touchPoints": [] if h is None else [{"x": X(h), "y": Y}]})
                await finger("Start", 14); await finger("Move", 9); s = await st(pg); check(f"{how}_holds_9_am", at(s) == "Sat 9 AM", at(s))
                await newer(pg); await finger("Move", 12); await finger("Move", 18); s = await st(pg); check(f"{how}_still_slides_after_a_newer_chart", at(s) == "Sat 6 PM" and s["name"] == "6 PM", [at(s), s["name"]])
                await finger("End"); s = await st(pg, 400); check(f"{how}_and_the_days_are_whole_once_let_go", at(s) == "Sat 6 PM" and s["s"]["v"] == 18 and s["s"]["text"].startswith("Sat 6 PM") and "Loading" not in await pg.inner_text("#wbShelf"), [at(s), s["s"], await pg.inner_text("#wbShelf")])
                await pick(pg, "Sun"); s = await st(pg); check(f"{how}_and_another_day_can_be_picked", (at(s) or "").startswith("Sun"), at(s)); await close(ctx, f"held_{how}", errs)
            # the hour turns under a held thumb on today
            ctx, pg, errs = await page(fix=FIX.replace(minute=50)); x, y, r, low = (await st(pg))["s"]["b"]; X = lambda h: x + 13 + (r - x - 26) * h / 23; Y = (y + low) / 2
            await pg.mouse.move(X(12), Y); await pg.mouse.down(); await pg.mouse.move(X(18), Y); a = at(await st(pg)); await pg.clock.run_for(20 * 60000); await pg.mouse.move(X(21), Y); s = await st(pg); check("held_while_the_hour_turns", a == "Fri 6 PM" and at(s) == "Fri 9 PM", [a, at(s)])
            await pg.mouse.up(); s = await st(pg, 300); check("then_now_stands_an_hour_on", s["s"]["v"] == 21 and s["s"]["from"] != "" and (await step(pg, -1))["name"] == "8 PM", s["s"]); await close(ctx, "held_hour", errs)
            # no chart at all: the clock still runs
            ctx, pg, errs = await page(chart=False); s = await step(pg, 1); check("no_chart_an_hour_ahead", "1 PM" in s["day"] and s["s"]["v"] == 13, [s["day"], s["s"]])
            await pg.clock.run_for(2 * 3600000); s = await st(pg, 500); check("no_chart_a_past_hour_is_not_a_forecast", s["name"] == "Now" and s["s"]["v"] == 14 and "1 PM" not in s["day"] + s["fc"] + await pg.inner_text("#legend"), [s["name"], s["s"], s["day"], s["fc"], await pg.inner_text("#legend")])
            await pg.clock.fast_forward(8 * 3600000); await pg.clock.run_for(31000); s = await st(pg, 500); check("no_chart_an_old_reading_is_not_now", "stale" in await pg.text_content("#legend") and "No radar" in s["day"], [s["day"], await pg.text_content("#legend")]); await close(ctx, "no_chart", errs)
            # the phone turned with a course running
            BOAT = "(() => { const p = sfcT.map.latLngToContainerPoint([33.40, -117.95]), m = sfcT.map.getContainer().getBoundingClientRect(), x = p.x + m.left, y = p.y + m.top; return { x, y, off: x < 0 || y < 0 || x > innerWidth || y > innerHeight, under: ['#wbShelf', '#views', '#navbar', '#difDays'].filter(q => { const b = document.querySelector(q).getBoundingClientRect(); return b.height && x > b.left - 8 && x < b.right + 8 && y > b.top - 8 && y < b.bottom + 8; }), view: [sfcT.map.getCenter().lat, sfcT.map.getCenter().lng, sfcT.map.getZoom()] }; })()"
            async def rotate(pg, width, height):
                # Wait for the resize and the final course adjustment, independently
                # of where the boat ends up. Measure obstruction on each painted frame.
                await pg.evaluate("""([w,h]) => {
                    const m = sfcT.map, el = m.getContainer(), boat = () => BOAT_READING;
                    const started = performance.now(), elapsed = () => Math.round(performance.now() - started);
                    let resized = false, last = 0, covered = null, longest = 0, timer, quiet = false;
                    const moved = e => {
                        if (e.type === 'resize') resized = true;
                        last = elapsed(); quiet = false; clearTimeout(timer);
                        // Run after the map's own delayed course adjustment, even on a busy frame.
                        timer = setTimeout(() => { quiet = true; }, 250);
                    };
                    const events = 'resize movestart move moveend';
                    m.on(events, moved);
                    window.rotationDone = new Promise(resolve => {
                        function frame() {
                            const ms = elapsed(), turned = innerWidth === w && innerHeight === h;
                            if (turned) {
                                const p = boat();
                                if (covered !== null) longest = Math.max(longest, ms - covered);
                                covered = p.under.length ? covered ?? ms : null;
                            }
                            const size = m.getSize();
                            const ready = turned && resized && size.x === el.clientWidth && size.y === el.clientHeight &&
                                !m._animatingZoom && !m._panAnim?._inProgress && quiet;
                            if (!ready && ms < 10000) return requestAnimationFrame(frame);
                            clearTimeout(timer); m.off(events, moved);
                            resolve({ready, ms, lastMoveMs: last, coveredMs: longest});
                        }
                        requestAnimationFrame(frame);
                    });
                }""".replace("BOAT_READING", BOAT), [width, height])
                async def finish():
                    await pg.set_viewport_size({"width": width, "height": height})
                    return await pg.evaluate("window.rotationDone")
                timing = await asyncio.wait_for(finish(), 10)
                print(f"NOTE Turn to {width}x{height}", timing, flush=True)
                if not timing["ready"] or timing["ms"] > 10000: raise TimeoutError(str(timing))
                return await pg.evaluate(BOAT)

            for vp in ((844, 390), (390, 844), (820, 1180)):
                k = f"turned_{vp[0]}x{vp[1]}"; ctx, pg, errs = await page(vp, days=False); await goto(ctx, pg); await panel(pg, False); await pg.click("#navFull"); await pg.wait_for_timeout(400)
                await pg.evaluate("([w, h]) => { const m = sfcT.map, z = m.getZoom(), p = m.project([33.40, -117.95], z); m.setView(m.unproject(p.subtract([w * .4, h * .62]).add([w / 2, h / 2]), z), z, { animate: false }); }", list(vp)); was = await pg.evaluate(BOAT)
                await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); await pg.wait_for_timeout(400); await pick(pg, "Sat")
                v = await rotate(pg, vp[1], vp[0]); await pg.screenshot(path=f"{OUT}/{k}.png"); check(f"{k}_the_boat_is_in_view", not v["off"] and not v["under"], v)
                v = await rotate(pg, vp[0], vp[1]); check(f"{k}_and_turned_back", not v["off"] and not v["under"], v)
                await pg.click("#curDay"); await pg.wait_for_timeout(400); v = await pg.evaluate(BOAT); check(f"{k}_and_closing_brings_the_first_view_back", v["view"][2] == was["view"][2] and all(abs(a - b) < .02 for a, b in zip(v["view"], was["view"])), [was["view"], v["view"]]); await close(ctx, k, errs)
            # the server answers with an error: the forecast on screen stays. One that's gone for good goes, and its hours with it
            ctx, pg, errs = await page(); await pick(pg, "Sat"); n = {"status": 503}
            for f in ("currents", "curfc"): await pg.route(f"**/data/{f}.json*", lambda r: r.fulfill(status=n["status"], body="no"))
            await pg.evaluate("sfcT.refresh()"); s = await st(pg, 500); check("a_server_error_keeps_the_forecast", at(s) == "Sat 2 PM" and "missing" not in await pg.inner_text("#legend"), [at(s), await pg.inner_text("#legend")])
            n["status"] = 404; await pg.evaluate("sfcT.refresh()"); s = await st(pg, 500); check("one_that_is_gone_leaves_no_hours", not s["there"] and s["kind"] == "now" and s["day"].startswith("Now"), [s["there"], s["kind"], s["day"]]); await close(ctx, "server_error", errs)
            # a newer chart, with the keyboard on a place's hours
            ctx, pg, errs = await page(days=False); await pg.evaluate("([a, o]) => { sfcT.map.setView([a, o], 10, { animate: false }); sfcT.short.tap(a, o); }", list(AT)); await pg.wait_for_timeout(500); await pg.evaluate(MORE); await pg.wait_for_timeout(300)
            await pg.focus("#rdCur .hrbars"); await pg.keyboard.press("ArrowRight"); a = (await st(pg))["rd"]; await newer(pg); s = await st(pg, 400); check("the_keyboard_keeps_its_place_in_the_bars", s["rd"] == a and await pg.evaluate("document.activeElement.className") == "hrbars", [a, s["rd"], await pg.evaluate("document.activeElement.tagName")]); await close(ctx, "bars", errs)
            # Trip Plan's Currents while a day before is still on its way
            ctx, pg, errs = await page(days=False); hold = asyncio.Event()
            async def late(route): await hold.wait(); await route.continue_()
            await pg.route("**/data/pastcur.json*", late); await pg.click("#btnFc"); await pg.click("#tempsDay"); await pg.wait_for_function("() => document.querySelectorAll('#wbShelf .dayRow button').length > 2", timeout=9000); await pg.click("#wbShelf .dayRow button:nth-last-child(2)"); await pg.wait_for_timeout(400)
            await pg.evaluate("document.querySelector('#planCurrents').click()"); a = await st(pg, 300); hold.set(); s = await st(pg, 1200); check("trip_plans_currents_stay_on_now", a["kind"] == s["kind"] == "now" and s["day"].startswith("Now"), [a["day"], s["day"], s["kind"]]); await close(ctx, "plan_late", errs)

        # the open key never lies over the open shelf
        async def keyclear():
            for vp, cross in (((320, 568), False), ((320, 568), True), ((320, 580), False), ((320, 580), True), ((360, 640), True), ((375, 667), True), ((390, 844), True)):
                ctx, pg, errs = await page(vp, state={"mode": "wind", "wxCur": True, "cross": cross}, days=False); await pg.wait_for_function("() => document.querySelector('#modes [data-mode=wind]').classList.contains('on')", timeout=9000)
                k = f"{vp[0]}x{vp[1]}{'_crosshair' if cross else ''}"; await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000)
                for key in ("shut", "open", "open_ahead", "shut_ahead"):
                    if key == "open_ahead":
                        await pg.evaluate("[...document.querySelectorAll('#wbShelf .days button')].find(e => /^Sat/.test(e.textContent)).click()")
                        await pg.wait_for_timeout(500)
                    if key in ("open", "shut_ahead"):
                        await pg.evaluate("document.querySelector('#legend').click()")
                        await pg.wait_for_timeout(400)
                    await still_boxes(pg, "#legend", "#wbShelf")
                    hid = await pg.evaluate("[...document.querySelectorAll('#wbShelf button')].filter(e => { const r = e.getBoundingClientRect(), x = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2); return !x || x.closest('button') !== e; }).map(e => [e.textContent, (document.elementFromPoint(e.getBoundingClientRect().left + 20, e.getBoundingClientRect().top + 24) || {}).id])")
                    check(f"key_{key}_{k}_every_button_can_be_tapped", not hid, hid)
                    tag = await pg.evaluate("(() => { const e = document.querySelector('#difDays'), r = e.getBoundingClientRect(); return e.hidden || r.top >= document.querySelector('#legend').getBoundingClientRect().bottom - 2 || [r.top, r.bottom, document.querySelector('#legend').getBoundingClientRect().bottom]; })()")
                    if key != "open_ahead": check(f"key_{key}_{k}_leaves_different_days_in_view", tag is True, tag)   # (the key opened over it is the reader's own choice)
                    await pg.screenshot(path=f"{OUT}/key-{key}-{k}.png")
                await close(ctx, f"key_{k}", errs)

        async def joined():
            ctx, pg, errs = await page(state={"cross":True})
            await pg.evaluate("void sfcT.map.setView([33.2, -118.45], 10, {animate:false})")
            update = await maps(pg, FIX, ["am"]); await pick(pg, "Sat"); await slide(pg, 15)
            read = "sfcT.ahead.on_screen()"
            check("only_the_morning_is_available", await pg.evaluate(read) == ["2026-12-12", "am"])
            await update(["am", "pm"], 31); s = await st(pg)
            check("a_new_map_follows_the_selected_hour", at(s) == "Sat 3 PM" and await pg.evaluate(read) == ["2026-12-12", "pm"] and abs(await pg.evaluate("sfcT.temp(33.2, -118.45)") - 61) < .01, [at(s), await pg.evaluate(read)])
            a = await slide(pg, 9); b = await slide(pg, 10)
            check("the_slider_stays_put_when_the_map_changes", a["s"]["b"] == b["s"]["b"], [a["s"], b["s"]])
            for change in ("tick", "new_file"):
                s = await slide(pg, 0); await pg.evaluate("sfcT.layers.tick()")
                x, y, r, bottom = s["s"]["b"]
                async def move(f): await pg.mouse.move(x + 13 + (r-x-26)*f, (y+bottom)/2)
                await move(0); await pg.mouse.down(); await move(.25)
                if change == "tick": await pg.evaluate("sfcT.layers.tick()")
                else: await update(["am", "pm"], 32)
                await move(.5); await move(.81); await pg.mouse.up(); s = await st(pg)
                check("drag_through_" + change, at(s) == "Sat 7 PM" and await pg.evaluate(read) == ["2026-12-12","pm"], [at(s), await pg.evaluate(read)])
            await close(ctx, "joined", errs)

        async def fits(z, look):
            vp = SIZES[z]; ctx, pg, errs = await page(vp, state=LOOKS[look]); s = await pick(pg, "Sat"); k = f"{z}_{look}"; small = z == "low"
            check(f"{k}_fits", s["open"] and s["name"] == "2 PM" and not s["cut"] and not s["out"] and not s["clash"] and all(x["b"][3] - x["b"][1] >= 44 and x["b"][2] - x["b"][0] >= 44 for x in s["btn"]), [s["cut"], s["out"], s["clash"], s["btn"], s["shelf"]])
            if small: check(f"{k}_the_buttons_do_it_alone", s["there"] and not s["s"], s["s"])
            else:
                check(f"{k}_slider_is_easy_to_hold", s["s"] and s["s"]["b"][3] - s["s"]["b"][1] >= 44 and s["s"]["b"][2] - s["s"]["b"][0] >= (130 if z == "320" else 150), s["s"]); m = [x["b"] for x in s["marks"]]
                check(f"{k}_marks_stand_apart", all(a[2] + 3 <= c[0] for a, c in zip(m, m[1:])), m)
            c = await pg.evaluate(CONTRAST); check(f"{k}_reads", not c, c); await pg.screenshot(path=f"{OUT}/{k}.png"); await close(ctx, k, errs)
        async def nav():   # under Go To's small panel
            for z in ("390", "side", "low"):
                ctx, pg, errs = await page(SIZES[z], days=False); await ctx.grant_permissions(["geolocation"], origin=BASE.rstrip("/")); await ctx.set_geolocation({"latitude": 33.40, "longitude": -117.95, "accuracy": 8})
                await pg.evaluate("void sfcT.map.fire('click', { latlng: L.latLng(33.2, -118.2) })"); await pg.wait_for_timeout(700); await pg.click("#goIt"); await pg.wait_for_timeout(900); await pg.evaluate("document.querySelector('#toast').hidden = true")
                if await pg.evaluate("document.body.classList.contains('navdash')"): await pg.click("#navDashBtn"); await pg.wait_for_timeout(500)   # (the big panel puts the days away)
                on = await pg.evaluate("document.body.classList.contains('navigating') && !document.body.classList.contains('navdash') || document.body.className"); check(f"goto_{z}_is_on", on is True, on)
                await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_function("() => document.querySelector('#wbShelf .fu button')", timeout=9000); s = await pick(pg, "Sat"); s = await step(pg, 1)
                check(f"goto_{z}_fits", s["open"] and s["name"] == "3 PM" and at(s) == "Sat 3 PM" and not s["cut"] and not s["out"] and bool(s["s"]) == (z == "390"), [s["name"], at(s), s["cut"], s["out"], s["s"], s["shelf"]]); await pg.screenshot(path=f"{OUT}/goto-{z}.png"); await close(ctx, f"goto_{z}", errs)
        jobs_ = {f.__name__: f for f in (off, hours, today, keys, place, without, clocks, repeated, joined, nav, turn, shownow, course, changes, keyclear)}
        only = [x for x in os.environ.get('ONLY', '').split(',') if x]
        for f in [jobs_[x] for x in only] if only else []: await f()
        if only: await b.close(); return
        await asyncio.gather(off(), hours(), today()); await asyncio.gather(keys(), place(), without()); await clocks(); await repeated(); await joined(); await nav(); await turn(); await shownow(); await course(); await keyclear()
        jobs = [(z, k) for z in SIZES for k in LOOKS if k == "day" or z in ("320", "390")]
        for i in range(0, len(jobs), 3): await asyncio.gather(*[fits(*j) for j in jobs[i:i + 3]])
        await b.close()

asyncio.run(main())
print(f"{passes} passed, {len(fails)} failed"); print("FAILED:" if fails else "ALL PASSED", fails or ""); sys.exit(1 if fails else 0)
