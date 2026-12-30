"""The current forecast hour by hour at a tapped place (spec: "Current forecast, hour by hour", approved by Kyle Dec 25, 2026). Built switched off
(CFG.hourBars in web/app.js). One day at a time, one bar an hour, from the forecast already on the phone: nothing new is downloaded.
    python3 tools/run_gate.py --only test_hour_bars.py"""
import asyncio, datetime, io, json, os, re, sys
from PIL import Image
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('HOUR_SHOTS', '/tmp/hour-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # Fri Dec 11, 12:15 PM Pacific; the sample forecast starts at 9 AM and ends Mon Dec 14, 9 AM
SIZES = {"320": (320, 568), "390": (390, 844), "430": (430, 932), "side": (844, 390), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
AT, BAJA, LANDED, NEAR = (33.2, -118.9), (29.2, -116.2), (33.7, -117.6), (33.24, -117.64)   # open water the radar reaches; past the radar, where only the daily average reaches; a hillside; close in, where both radars reach
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

STATE = """(sel => { const b = document.querySelector(sel + ' .hrday'); if (!b) return null; const q = s => [...b.querySelectorAll(s)], box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(v => Math.round(v * 10) / 10); }, bars = b.querySelector('.hrbars');
  const over = q('*').filter(e => !(e instanceof SVGElement) && !e.matches('.hrarrow') && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').map(e => e.className + ':' + e.textContent.slice(0, 30));
  return { days: q('[data-hrday]').map(e => ({ t: e.textContent, on: e.classList.contains('on'), pressed: e.getAttribute('aria-pressed'), b: box(e) })), head: b.querySelector('.hrhead').textContent.replace(/\\s+/g, ' ').trim(), say: b.querySelector('.hrsay') ? b.querySelector('.hrsay').textContent : null,
    bars: q('.hrbars [data-t]').map(e => ({ t: +e.dataset.t, c: e.getAttribute('class'), dash: getComputedStyle(e).strokeDasharray, h: +e.getAttribute('height'), b: box(e) })), slots: +bars.dataset.slots, key: q('.hrkey span').map(e => e.textContent.trim()), fine: q('.fine').map(e => e.textContent).join(' '), arrows: q('.hrarrow').length, out: q('.hrarrow i, .hrticks span').filter(e => { const r = e.getBoundingClientRect(), o = b.getBoundingClientRect(); return r.left < o.left - 4 || r.right > o.right + 4; }).length, box: box(b), plot: box(bars), marker: box(b.querySelector('.hrat')),
    role: bars.getAttribute('role'), tab: bars.tabIndex, label: bars.getAttribute('aria-label'), text: bars.getAttribute('aria-valuetext'), min: +bars.getAttribute('aria-valuemin'), max: +bars.getAttribute('aria-valuemax'), now: +bars.getAttribute('aria-valuenow'), focus: document.activeElement === bars, over }; })"""
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .8) return c; } return [255, 255, 255]; };
  const ratio = (a, b) => { a = lum(a); b = lum(b); return +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2); }, box = document.querySelector('#rdCur .hrday'), out = [];
  for (const e of box.querySelectorAll('*')) { const svg = e instanceof SVGElement, cs = getComputedStyle(e); if (svg) { if (e.tagName === 'text') out.push(['text ' + e.textContent, ratio(rgb(cs.fill), bgOf(box)), 4.5]); else if (e.dataset.t) out.push(['bar ' + e.getAttribute('class'), ratio(rgb(cs.stroke === 'none' ? cs.fill : cs.stroke).slice(0, 3).map((v, i) => v * cs.opacity + bgOf(box)[i] * (1 - cs.opacity)), bgOf(box)), 3]); }
    else if ([...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())) out.push([e.textContent.slice(0, 24), ratio(rgb(cs.color), bgOf(e)), 4.5]); }
  return out.filter(x => x[1] < x[2]); })()"""
CLOCK = re.compile(r"\d")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, on=True, fix=FIX, curfc=None, later=0, readings=True):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", "cur": "now", **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.asked = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); pg.on("request", lambda r: pg.asked.append(r.url)); await pg.clock.install(time=fix)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if later:   # the whole sample forecast and its radar, that many hours later
                async def shift(route):
                    d = await (await route.fetch()).json(); move = lambda v: (datetime.datetime.strptime(v, "%Y-%m-%dT%H:%MZ") + datetime.timedelta(hours=later)).strftime("%Y-%m-%dT%H:%MZ")
                    if "t0h" in d: d["t0h"] += later
                    for o in (d, *d["grids"]):
                        for q in ("built", "nowEnd", "dayStart", "dayEnd", "freshEnd"):
                            if o.get(q): o[q] = move(o[q])
                        if o is not d and "t0h" in o: o["t0h"] += later
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(d))
                await pg.route("**/data/curfc.json*", shift); await pg.route("**/data/currents.json*", shift)
            if curfc is not None:
                async def serve(route):
                    r = await route.fetch(); d = await r.json(); curfc(d); await route.fulfill(status=200, content_type='application/json', body=json.dumps(d))
                await pg.route("**/data/curfc.json*", serve)
            if not readings: await pg.route("**/data/currents.json*", lambda r: r.abort())   # the radar's own file doesn't come
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"type": "FeatureCollection", "updated": fix.isoformat(), "features": []})))
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_function("() => sfcT.layers.ready() && sfcT.FC !== undefined", timeout=20000)
            pg.shipped = await pg.evaluate("sfcT.hourBars.on()"); await pg.evaluate("on => sfcT.hourBars.on(on)", on)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400); return ctx, pg, errs
        async def tap(pg, at):
            await pg.evaluate("([a, o]) => { sfcT.map.setView([a, o], 10, { animate: false }); sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }", list(at)); await pg.wait_for_timeout(500)
            await pg.evaluate("(() => { const m = [...document.querySelectorAll('#readout button')].find(e => /^More/.test(e.textContent.trim())); if (m && m.getAttribute('aria-expanded') !== 'true') m.click(); const d = document.querySelector('#rdCur .hrday, #rdCur .fcbox'); if (d) d.scrollIntoView({ block: 'center' }); })()"); await pg.wait_for_timeout(300)
            return await st(pg)
        async def st(pg, sel='#rdCur'): await pg.wait_for_timeout(120); return await pg.evaluate(f"{STATE}({json.dumps(sel)})")
        async def day(pg, n): await pg.click(f"#rdCur [data-hrday] >> nth={n}"); return await st(pg)
        async def truth(pg, t): return await pg.evaluate("([a, o, t]) => { const f = sfcT.fcAt(a, o, t), d = f && sfcT.curDesc(f, a, o); return d && { kn: d.kn, way: d.way, word: d.word, comp: d.comp }; }", [*AT, t])
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); [await x.unroute_all(behavior="ignoreErrors") for x in ctx.pages]; await ctx.close()   # (a file still being served as the page goes isn't a fault)
        hour = lambda t: datetime.datetime.fromtimestamp(t / 1000, UTC).astimezone(datetime.timezone(datetime.timedelta(hours=-8)))

        async def off():
            ctx, pg, errs = await page(on=False); s = await tap(pg, AT)
            check("hour_bars_default", pg.shipped is (os.environ.get("EXPECT_HOUR_BARS") == "1"), pg.shipped)
            check("off_the_six_looks_are_as_they_were", s is None and await pg.evaluate("document.querySelectorAll('#rdCur .fcc').length") == 6 and "First forecast" in await pg.inner_text("#rdCur"), await pg.inner_text("#rdCur")); was = {u.split('?')[0] for u in pg.asked if u.startswith(BASE)}; await close(ctx, "off", errs)
            ctx, pg, errs = await page(); await tap(pg, AT); await day(pg, 1); now = {u.split('?')[0] for u in pg.asked if u.startswith(BASE) and '/tiles/' not in u}
            check("on_nothing_new_is_downloaded", now <= was, sorted(now - was)); await close(ctx, "asked", errs)

        async def bars():
            ctx, pg, errs = await page(); s = await tap(pg, AT)
            if not s: check("a_tapped_place_shows_the_hours", False, await pg.evaluate("(document.querySelector('#rdCur') || {}).innerText")); await ctx.close(); return
            check("today_and_the_next_three_days", [x["t"] for x in s["days"]] == ["Today", "Sat", "Sun", "Mon"] and [x["on"] for x in s["days"]] == [True, False, False, False] and [x["pressed"] for x in s["days"]] == ["true", "false", "false", "false"], s["days"])
            check("today_starts_at_the_next_hour", [hour(x["t"]).hour for x in s["bars"]] == list(range(13, 24)) and s["slots"] == 24 and s["head"].startswith("1 PM"), [len(s["bars"]), s["head"]])
            check("today_leaves_the_hours_gone_by_empty", s["bars"][0]["b"][0] > s["plot"][0] + (s["plot"][2] - s["plot"][0]) * 12.9 / 24, [s["bars"][0], s["plot"]])
            check("the_six_looks_are_gone", await pg.evaluate("document.querySelectorAll('#rdCur .fcc').length") == 0)
            sat = await day(pg, 1); H = [hour(x["t"]) for x in sat["bars"]]
            check("saturday_has_every_hour", [(h.day, h.hour) for h in H] == [(12, n) for n in range(24)] and sat["days"][1]["on"], [str(h) for h in H])
            want = [await truth(pg, x["t"]) for x in sat["bars"]]; top = max(w["kn"] for w in want); tall = max(x["h"] for x in sat["bars"])
            check("a_bars_height_is_the_speed", all(abs(x["h"] / tall - w["kn"] / top) < .04 or w["kn"] < .04 for x, w in zip(sat["bars"], want)), [(x["h"], round(w["kn"], 2)) for x, w in zip(sat["bars"], want)])
            name = {"up": "u", "down": "d", "cross": "c", "slack": "s"}
            check("a_bars_color_is_its_way", all(name[w["way"]] in x["c"].split() for x, w in zip(sat["bars"], want)) and len({w["way"] for w in want}) >= 3, [(x["c"], w["way"]) for x, w in zip(sat["bars"], want)])
            check("the_key_names_only_the_ways_shown", sat["key"] == ["Uphill", "Downhill", "Across", "Slack"], sat["key"])
            check("an_arrow_every_third_hour", sat["arrows"] == 8, sat["arrows"])
            x = sat["bars"][17]; await pg.mouse.click((x["b"][0] + x["b"][2]) / 2, sat["plot"][1] + 6); s = await st(pg); w = want[17]
            check("a_tap_reads_that_hour_out", s["head"].startswith("5 PM") and w["word"] in s["head"] and f"{w['kn']:.1f} kn" in s["head"] and f"toward {w['comp']}" in s["head"], [s["head"], w])
            check("the_marker_sits_on_it", abs((s["marker"][0] + s["marker"][2]) / 2 - (x["b"][0] + x["b"][2]) / 2) < 1, [s["marker"], x])
            sun = await day(pg, 2); check("changing_the_day_keeps_the_hour", sun["head"].startswith("5 PM") and [hour(x["t"]).day for x in sun["bars"]] == [13] * 24, sun["head"])
            mon = await day(pg, 3); check("the_last_day_stops_where_the_forecast_does", [hour(x["t"]).hour for x in mon["bars"]] == list(range(10)) and "Monday 9 AM" in mon["fine"], [len(mon["bars"]), mon["fine"]])
            check("an_hour_it_doesnt_have_becomes_the_nearest", mon["head"].startswith("9 AM"), mon["head"])
            sat = await day(pg, 1); check("and_the_hour_picked_comes_back", sat["head"].startswith("5 PM"), sat["head"])
            check("the_top_says_its_speed", await pg.inner_text("#rdCur .hrbars small") == f"{max(top, .4):.1f} kn", [await pg.inner_text("#rdCur .hrbars small"), top])
            check("speeds_compare_from_day_to_day", abs(tall - max(x["h"] for x in sat["bars"])) < .1)
            check("it_says_what_it_is_made_of_and_how_rough", "coastal radar" in sat["fine"] and "Fri 9 AM" in sat["fine"] and "often 2 to 4 hours off" in sat["fine"], sat["fine"])
            check("the_last_days_words_say_it_runs_out", mon["say"].startswith("Monday, while the forecast lasts: ") and not CLOCK.search(mon["say"]), mon["say"])
            check("the_words_for_the_day_name_no_hour", sat["say"].startswith("Saturday: ") and not CLOCK.search(sat["say"]), sat["say"])
            check("todays_words_are_for_what_is_left", (await day(pg, 0))["say"].startswith("Rest of today: "))
            await day(pg, 1); await pg.evaluate("void sfcT.layers.tick()"); await pg.wait_for_timeout(500); s = await st(pg)
            check("a_refresh_keeps_the_day_and_hour", s["head"].startswith("5 PM") and s["days"][1]["on"], s["head"])
            s = await tap(pg, (33.4, -118.9)); check("another_place_starts_at_today", bool(s) and s["days"][0]["on"] and s["head"].startswith("1 PM"), s and s["head"])
            await tap(pg, (33.0, -118.9)); tops = []
            for n in (1, 2):
                s = await day(pg, n); tops.append((max(x["h"] for x in s["bars"]), await pg.evaluate("ts => Math.max(...ts.map(t => sfcT.curDesc(sfcT.fcAt(33, -118.9, t), 33, -118.9).kn))", [x["t"] for x in s["bars"]])))
            (h1, k1), (h2, k2) = tops; check("each_day_is_drawn_to_the_same_scale", abs(k1 - k2) > .05 and abs(h1 / h2 - k1 / k2) < .02, tops)
            await close(ctx, "bars", errs)

        async def keys():
            ctx, pg, errs = await page(); s = await tap(pg, AT)
            if not s: check("keyboard", False); await ctx.close(); return
            await day(pg, 1); await pg.focus("#rdCur .hrbars"); s = await st(pg)
            check("the_bars_are_one_slider", s["role"] == "slider" and s["tab"] == 0 and "Saturday" in s["label"] and s["text"] == s["head"] and (s["min"], s["max"], s["now"]) == (0, 23, 13), [s[k] for k in ("role", "tab", "label", "text", "min", "max", "now", "head")])
            await pg.keyboard.press("ArrowRight"); s = await st(pg); check("right_is_an_hour_later", s["head"].startswith("2 PM") and s["now"] == 14 and s["focus"], [s["head"], s["focus"]])
            await pg.keyboard.press("ArrowLeft"); await pg.keyboard.press("ArrowLeft"); s = await st(pg); check("left_is_an_hour_earlier", s["head"].startswith("12 PM"), s["head"])
            await pg.keyboard.press("End"); a = (await st(pg))["head"]; await pg.keyboard.press("ArrowRight"); e = (await st(pg))["head"]; await pg.keyboard.press("Home"); h = (await st(pg))["head"]
            check("home_and_end_and_no_further", a.startswith("11 PM") and e == a and h.startswith("12 AM"), [a, e, h])
            await pg.evaluate("void sfcT.layers.tick()"); await pg.wait_for_timeout(400); check("a_refresh_keeps_the_keyboards_place", (await st(pg))["focus"])
            await pg.focus("#rdCur [data-hrday] >> nth=2"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(200)
            check("a_day_picked_by_key_keeps_the_keyboards_place", await pg.evaluate("(document.activeElement.dataset || {}).hrday") == "2026-12-13", await pg.evaluate("document.activeElement.outerHTML.slice(0, 120)"))
            s = await day(pg, 1); x0, x1, y = s["bars"][3]["b"][0] + 4, s["bars"][20]["b"][0] + 4, s["plot"][1] + 20
            await pg.mouse.move(x0, y); await pg.mouse.down(); a = (await st(pg))["head"]; await pg.mouse.move((x0 + x1) / 2, y); await pg.mouse.move(x1, y + 60); c = (await st(pg))["head"]; await pg.mouse.up(); await pg.mouse.move(x0, y); d = (await st(pg))["head"]
            check("a_finger_slides_through_the_hours", a.startswith("3 AM") and c.startswith("8 PM") and d == c, [a, c, d])
            s = await st(pg); mid = lambda n: ((s["bars"][n]["b"][0] + s["bars"][n]["b"][2]) / 2, s["plot"][1] + 60); await pg.touchscreen.tap(*mid(10)); h = (await st(pg))["head"]; check("a_finger_tap_picks", h.startswith("10 AM"), h)
            cdp = await pg.context.new_cdp_session(pg); touch = lambda kind, *at: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": at[0], "y": at[1]}] if at else []})
            x, y = mid(4); await touch("touchStart", x, y); await pg.wait_for_timeout(60); a = (await st(pg))["head"]
            for k in range(1, 9): await touch("touchMove", x, y - 12 * k); await pg.wait_for_timeout(20)
            await touch("touchEnd"); d = (await st(pg))["head"]; check("scrolling_past_picks_nothing", a == h and d == h, [h, a, d])
            await pg.evaluate("document.querySelector('#rdCur .hrday').scrollIntoView({ block: 'center' })"); s = await st(pg); x, y = mid(4); await touch("touchStart", x, y)
            for k in range(1, 9): await touch("touchMove", x + (mid(18)[0] - x) * k / 8, y); await pg.wait_for_timeout(20)
            a = (await st(pg))["head"]; await touch("touchEnd"); d = (await st(pg))["head"]; check("a_finger_slides_sideways", a.startswith("6 PM") and d == a, [a, d])
            check("up_and_down_still_scrolls_the_card", await pg.evaluate("getComputedStyle(document.querySelector('#rdCur .hrbars')).touchAction") == "pan-y"); await close(ctx, "keys", errs)

        async def with_map():
            ctx, pg, errs = await page(); await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_timeout(600); await pg.click("#wbShelf [data-day='2026-12-13']"); await pg.wait_for_timeout(400)
            on = await pg.evaluate("document.querySelector('#curDay').innerText.replace(/\\s+/g, ' ')"); await tap(pg, AT); s = await tap(pg, AT)   # (the first tap only folds the days away)
            check("a_tap_with_the_map_ahead_opens_on_its_day_and_hour", bool(s) and "Sun" in on and "2 PM" in on and s["days"][2]["on"] and s["head"].startswith("2 PM"), [on, s and s["head"]])
            await pg.evaluate("document.querySelector('#wbShelf').hidden && document.querySelector('#curDay').click()"); await pg.wait_for_timeout(400); await pg.evaluate("document.querySelector('#wbShelf [data-hr=\"1\"]').click()"); s = await st(pg)
            check("and_follows_the_maps_hour", bool(s) and s["head"].startswith("3 PM"), s and s["head"])   # (one step is one hour with the slider: test_hour_slider.py)
            await close(ctx, "with_map", errs)

        async def words():
            """the day's words from a made-up day: a letter an hour (u uphill, d downhill, c across, s slack, - no forecast), 0.3 kn unless given"""
            ctx, pg, errs = await page()
            js = """([days, kn, first, last]) => sfcT.hourBars.say([...days].map((c, h) => c === '-' ? { h } : { h, d: { kn: c === 's' ? .05 : kn ? kn[h] : .3, way: { u: 'up', d: 'down', c: 'cross', s: 'slack', n: 'none' }[c] } }))"""
            async def say(d, kn=None): return await pg.evaluate(js, [d, kn, 0, 0])
            rise = [round(.1 + .02 * h, 2) for h in range(24)]
            cases = {"one_way_all_day": ("u" * 24, None, "uphill most of the day. About the same strength all day."), "one_way_and_stronger": ("d" * 24, rise, "downhill most of the day. Strongest at night."),
                "a_turn": ("u" * 15 + "d" * 9, None, "uphill first, downhill by late afternoon. About the same strength all day."), "a_turn_before_dawn": ("u" * 3 + "d" * 21, None, "uphill first, downhill before dawn. About the same strength all day."), "a_turn_at_night": ("c" * 21 + "d" * 3, None, "across the coast first, downhill at night. About the same strength all day."),
                "three_ways": ("u" * 8 + "c" * 6 + "d" * 10, rise, "uphill first, across the coast by early morning, downhill by early afternoon."), "a_blip_isnt_a_turn": ("u" * 10 + "dd" + "u" * 12, None, "uphill most of the day. About the same strength all day."),
                "a_lull_isnt_a_turn": ("u" * 6 + "sss" + "u" * 5 + "ccc" + "ddd" + "cccc", rise, "uphill first, across the coast by early afternoon, downhill by late afternoon, across the coast by evening."), "a_turn_through_slack": ("u" * 9 + "ssss" + "d" * 11, rise, "uphill first, little current by late morning, downhill by early afternoon."),
                "never_twice_in_one_part": ("u" * 5 + "ddd" + "u" * 16, rise, "changes direction several times."), "the_other_way_isnt_hidden": ("-" * 14 + "dddddddd" + "uu", None, "mostly downhill. About the same strength throughout."), "no_way_has_most_of_it": ("-" * 14 + "sddddd" + "uu" + "ss", None, "changes direction several times."),
                "the_other_way_at_its_strongest": ("dd" + "u" * 22, [1.4] * 2 + [.3] * 22, "uphill most of the day."), "mostly_isnt_throughout": ("-" * 14 + "uuuuuuu" + "ccc", rise, "uphill first, across the coast at night. Strongest at night."), "a_stray_hour": ("-" * 14 + "uuuuuuuuu" + "c", None, "mostly uphill. About the same strength throughout."),
                "strongest_is_the_tallest_bar": ("u" * 24, [.8] + [.2] * 8 + [.5] * 3 + [.3] * 12, "uphill most of the day. Strongest before dawn."), "two_parts_as_strong": ("u" * 24, [.8] + [.2] * 16 + [.78] + [.3] * 6, "uphill most of the day."),
                "half_isnt_most": ("u" * 12 + "s" * 12, None, "uphill first, little current by early afternoon."), "how_long_the_rest_runs": ("u" * 8 + "s" * 16, None, "little current most of the day, uphill from before dawn to early morning."),
                "too_many_turns": (("uuu" + "ddd") * 4, None, "changes direction several times. About the same strength all day."), "slack_all_day": ("s" * 24, None, "little current all day."), "mostly_slack": ("s" * 15 + "ddddd" + "ssss", None, "little current most of the day, downhill from late afternoon to evening."),
                "no_coast_to_name_it_by": ("n" * 24, rise, "strongest at night."), "a_gap": ("u" * 9 + "-" + "u" * 14, None, None), "gone_by_isnt_a_gap": ("-" * 13 + "u" * 11, None, "uphill throughout. About the same strength throughout."), "an_end_isnt_a_gap": ("d" * 10 + "-" * 14, None, "downhill throughout. About the same strength throughout."), "two_hours_say_nothing": ("-" * 22 + "uu", None, None)}
            for k, (d, kn, want) in cases.items():
                try: got = await say(d, kn)
                except Exception as e: got = str(e)[:120]
                check(f"words_{k}", got == want, got)
            await close(ctx, "words", errs)

        async def true_words():
            """over the whole sample forecast: every sentence fits the bars it stands over"""
            ctx, pg, errs = await page(); part = lambda h: next(p for n, p in ((5, "before dawn"), (9, "early morning"), (12, "late morning"), (15, "early afternoon"), (18, "late afternoon"), (21, "evening"), (24, "night")) if h < n)
            got = await pg.evaluate("""() => { const o = [], now = Date.now(); for (let a = 32.45; a < 34.1; a += .1) for (let l = -119.6; l < -117.2; l += .1) { const at = t => { const f = sfcT.fcAt(a, l, t); return f && !f.near && !f.baja ? sfcT.curDesc(f, a, l) : null; };
              for (const d of sfcT.hourBars.days(at, now)) { const s = sfcT.hourBars.say(d.hours); if (s) o.push({ at: [a.toFixed(2), l.toFixed(2), d.day], s, all: d.hours.every(x => x.d), h: d.hours.filter(x => x.d).map(x => [x.h, x.d.way, x.d.kn]) }); } } return o; }""")
            NAMES, AGAINST, bad = {"uphill": "up", "downhill": "down", "across the coast": "cross", "little current": "slack"}, {"up": "down", "down": "up"}, []
            for g in got:
                s, H = g["s"], g["h"]; way, _, force = s.partition(". "); way = way.rstrip("."); top = max(H, key=lambda x: x[2]); why = None
                if CLOCK.search(s): why = "names an hour"
                if force.startswith("Strongest") and part(top[0]) not in force: why = "the tallest bar is elsewhere"
                if force.startswith("About") and max(x[2] for x in H) - min(x[2] for x in H) >= .1: why = "not the same strength"
                for n, w in NAMES.items():
                    k = [x[1] == w for x in H]
                    if way == f"{n} throughout" and not all(k): why = "throughout isn't true"
                    if (way.startswith(f"{n} most of") or way == f"mostly {n}") and sum(k) * 2 <= len(k): why = "not most of it"
                if " first, " in way:
                    bits = way.split(", "); ps = [re.sub(r".* (?=before dawn|early|late|evening|night)", "", b) for b in bits[1:]]; order = [p for _, p in ((0, "before dawn"), (0, "early morning"), (0, "late morning"), (0, "early afternoon"), (0, "late afternoon"), (0, "evening"), (0, "night"))]
                    if len(set(ps)) < len(ps): why = "one part named twice"
                    for i, b in enumerate(bits):   # between the parts it names, the water never runs the opposite way
                        w = next(v for n, v in NAMES.items() if b.startswith(n)); lo = order.index(ps[i - 1]) if i else -1; hi = order.index(ps[i]) if i < len(ps) else 99
                        if any(lo < order.index(part(h)) < hi and v == AGAINST.get(w) for h, v, _ in H): why = "hides the opposite way"
                if why: bad.append([why, g["at"], s, "".join({"up": "u", "down": "d", "cross": "c", "slack": "s", "none": "n"}[x[1]] for x in H)])
            check("every_sentence_fits_its_bars", len(got) > 300 and not bad, [len(got), len(bad), bad[:5]]); told = sum(not g["s"].startswith("changes") for g in got) / max(1, len(got)); print("sentences that say more than 'changes direction several times':", round(told, 2)); check("most_days_get_real_words", told > .7, told); await close(ctx, "true_words", errs)

        async def time_passes():
            ctx, pg, errs = await page(fix=FIX + datetime.timedelta(hours=10), later=11); s = await tap(pg, AT); x = s["bars"][-1]; await pg.mouse.click((x["b"][0] + x["b"][2]) / 2, s["plot"][1] + 40); a = (await st(pg))["head"]
            await pg.clock.fast_forward("01:00:00"); await pg.evaluate("void sfcT.layers.tick()"); await pg.wait_for_timeout(500); s = await st(pg)
            check("an_hour_gone_by_gives_way_to_the_next", a.startswith("11 PM") and s["days"][0]["t"] == "Sat" and s["days"][0]["on"] and s["head"].startswith("12 AM"), [a, s["head"], s["days"][:2]]); await close(ctx, "time_passes", errs)
            ctx, pg, errs = await page(); s = await tap(pg, AT); s = await day(pg, 1); y = s["plot"][1] + 40; await pg.mouse.move(s["bars"][3]["b"][0] + 4, y); await pg.mouse.down()
            await pg.evaluate("(() => { const b = document.querySelector('#rdCur'), h = b.innerHTML; b.innerHTML = ''; b.innerHTML = h; })()"); await pg.mouse.move(s["bars"][20]["b"][0] + 4, y); a = (await st(pg))["head"]; await pg.mouse.up()
            check("a_slide_lives_through_a_redraw", a.startswith("8 PM"), a)
            await pg.mouse.move(s["bars"][3]["b"][0] + 4, y); await pg.mouse.down(); await pg.evaluate("addEventListener('pointerup', e => e.stopImmediatePropagation(), { capture: true, once: true })"); await pg.mouse.up(); await pg.mouse.move(s["bars"][20]["b"][0] + 4, y); a = (await st(pg))["head"]
            check("a_lost_lift_ends_the_slide", a.startswith("3 AM"), a); await close(ctx, "slides", errs)

        async def forecast_changes():
            ctx, pg, errs = await page(); await tap(pg, NEAR); s = await day(pg, 1); a = await pg.evaluate("sfcT.fcAt(33.24, -117.64, Date.now() + 36e5).g")
            b4 = [x["h"] for x in s["bars"]]; await pg.evaluate("fetch('data/curfc.json').then(r => r.json()).then(d => { d.grids.find(x => x.name === '2 km').t0h -= 8; sfcT.hourBars.put(d); })")   # (the close-in radar's own forecast is too old; the readings' hour no longer decides it: test_forecast_hour.py)
            await pg.evaluate("document.querySelector('#readout .x').click()"); g = await pg.evaluate("(sfcT.fcAt(33.24, -117.64, Date.now() + 36e5) || {}).g"); s = await tap(pg, NEAR); check("bars_follow_a_radar_that_drops_out", a == "2 km" and g != a and (s is None or [x["h"] for x in (await day(pg, 1))["bars"]] != b4), [a, g]); await close(ctx, "radar", errs)
            ctx, pg, errs = await page(); await tap(pg, AT); await pg.evaluate("fetch('data/curfc.json').then(r => r.json()).then(d => sfcT.hourBars.put({ ...d, hours: 20 }))"); await pg.wait_for_timeout(300); s = await tap(pg, AT)
            check("a_new_forecast_replaces_the_bars", bool(s) and "Saturday 5 AM" in s["fine"], s and s["fine"]); await close(ctx, "new_forecast", errs)
            def one(d): d["grids"][0]["hours"] = 20
            ctx, pg, errs = await page(curfc=one); await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_timeout(600); await pg.click("#wbShelf [data-day='2026-12-13']"); await pg.wait_for_timeout(400); await tap(pg, NEAR); s = await tap(pg, NEAR)
            check("the_graph_holds_the_maps_hour", bool(s) and next(x["t"] for x in s["days"] if x["on"]) == "Sun" and s["head"].startswith("2 PM"), s and [s["days"], s["head"]]); await close(ctx, "map_hour", errs)
            def tonight(d): d["hours"] = 9
            ctx, pg, errs = await page(curfc=tonight); s = await tap(pg, AT); check("a_day_cut_short_says_so", bool(s) and s["say"].startswith("Rest of today, while the forecast lasts: "), s and s["say"]); await close(ctx, "tonight", errs)

        async def calendar():
            ctx, pg, errs = await page()
            js = """([now, n]) => sfcT.hourBars.days(t => t <= Date.parse(now) + n * 36e5 ? { kn: .3, way: 'up' } : null, Date.parse(now)).map(d => ({ day: d.day, slots: d.hours.length, first: d.hours[0].h, last: d.hours[d.hours.length - 1].h, has: d.hours.filter(x => x.d).length }))"""
            async def days(now, n=72):
                try: return await pg.evaluate(js, [now, n])
                except Exception as e: return str(e)[:160]
            d = await days("2026-12-12T07:30:00Z"); check("the_last_half_hour_of_a_day_starts_with_tomorrow", isinstance(d, list) and [x["day"] for x in d] == ["2026-12-12", "2026-12-13", "2026-12-14"] and d[0]["has"] == 24, d)
            d = await days("2027-03-13T20:15:00Z"); check("a_spring_day_has_23_hours", isinstance(d, list) and [(x["day"], x["slots"], x["has"]) for x in d][1:3] == [("2027-03-14", 23, 23), ("2027-03-15", 24, 24)], d)
            d = await days("2026-10-31T20:15:00Z"); check("a_fall_day_has_25_hours", isinstance(d, list) and [(x["day"], x["slots"], x["has"]) for x in d][1:3] == [("2026-11-01", 25, 25), ("2026-11-02", 24, 24)], d)
            d = await pg.evaluate("sfcT.hourBars.days(t => ({ kn: .3, way: 'up' }), Date.parse('2026-10-31T20:15:00Z'))[1].hours.map(x => sfcT.hourBars.hour(x)).slice(0, 4)"); check("the_hour_that_comes_twice_says_so", d == ["12 AM", "1 AM", "1 AM again", "2 AM"], d)
            d = await days("2026-12-11T20:15:00Z", 0); check("no_forecast_no_days", d == [], d); await close(ctx, "calendar", errs)

        async def without():
            ctx, pg, errs = await page(); await tap(pg, BAJA); await pg.wait_for_function("() => !!sfcT.BC", timeout=20000); await tap(pg, BAJA); t = await pg.inner_text("#rdCur")
            s = await st(pg); check("past_the_radar_there_are_no_bars_and_it_says_why", s is None and "average over the day" in t and "no hour by hour" in t and await pg.evaluate("document.querySelectorAll('#rdCur .fcc').length") >= 5, t)
            s = await tap(pg, LANDED); check("on_land_nothing", s is None and "On land" in await pg.inner_text("#rdCur")); await close(ctx, "past_the_radar", errs)
            for on in (True, False):   # the readings' file fails: the forecast is another file, and it's still good
                ctx, pg, errs = await page(readings=False, on=on); k = "bars" if on else "looks"; s = await tap(pg, AT); t = await pg.inner_text("#rdCur"); check(f"without_the_readings_file_the_forecast_still_shows_{k}", (bool(s) and [x["t"] for x in s["days"]] == ["Today", "Sat", "Sun", "Mon"]) if on else s is None and "First forecast" in t and "Sun" in t, t)
                check(f"and_no_reading_is_made_up_{k}", "No radar reading" in t and "Measured" not in t, t)
                await pg.click("#readout .x"); await pg.wait_for_timeout(300); now = await pg.evaluate("[document.querySelector('#btnCur').getAttribute('aria-pressed'), document.querySelector('#btnFc').textContent, sfcT.layers.reading(33.2, -118.9).cur]"); check(f"now_says_there_is_no_radar_{k}", now[0] == "true" and "No radar" in now[1] and now[2] is None, now)
                await pg.click("#btnFc"); await pg.click("#curDay"); await pg.wait_for_timeout(900); await pg.click("#wbShelf .days button:has-text('Sat')"); await pg.wait_for_timeout(500); m = await pg.evaluate("[sfcT.layers.reading(33.2, -118.9).cur, document.querySelector('#legend').textContent]")
                check(f"and_the_map_shows_its_days_{k}", bool(m[0]) and m[0]["kind"] == "fc" and "Current forecast, Sat 2 PM" in m[1].replace("\xa0", " "), m); await close(ctx, f"no_readings_{k}", errs)
            def old(d):
                d["t0h"] -= 120
                for g in d["grids"]: g["t0h"] -= 120
            ctx, pg, errs = await page(curfc=old); s = await tap(pg, AT); check("an_old_forecast_isnt_used", s is None and await pg.evaluate("document.querySelectorAll('#rdCur .hrday').length") == 0); await close(ctx, "old", errs)
            def short(d): d["hours"] = 30
            ctx, pg, errs = await page(curfc=short); s = await tap(pg, AT); check("a_short_forecast_has_fewer_days", bool(s) and [x["t"] for x in s["days"]] == ["Today", "Sat"] and "Saturday 3 PM" in s["fine"], s and [s["days"], s["fine"]]); await close(ctx, "short", errs)
            def one(d): d["grids"][0]["hours"] = 20   # the close-in grid ends early, and the wide one runs on
            ctx, pg, errs = await page(curfc=one); s = await tap(pg, NEAR); far = await pg.evaluate("([a, o]) => sfcT.fcAt(a, o, Date.now() + 30 * 36e5).g", list(NEAR))
            check("two_grids_are_never_mixed", far == "6 km" and bool(s) and [x["t"] for x in s["days"]] == ["Today", "Sat"] and "Saturday 5 AM" in s["fine"], [far, s and s["days"], s and s["fine"]]); await close(ctx, "one_grid", errs)

        async def home_card():
            ctx, pg, errs = await page(); draw = "sfcT.hourBars.on(true)"; ok = await pg.evaluate("(() => { const n = document.querySelector('#curNow'), box = document.createElement('div'); box.style.cssText = 'position:fixed;inset:0;z-index:99999;background:#fff;color:#000'; document.body.append(box); box.append(n); return !!n.querySelector('.hrday'); })()")
            s = ok and await st(pg, "#curNow"); check("the_harbors_card_shows_the_same", bool(s) and [x["t"] for x in s["days"]] == ["Today", "Sat", "Sun", "Mon"], await pg.inner_text("#curNow"))
            if s:
                await pg.click("#curNow [data-hrday] >> nth=1"); s = await st(pg, "#curNow"); x = s["bars"][17]; await pg.mouse.click((x["b"][0] + x["b"][2]) / 2, s["plot"][1] + 40); await pg.keyboard.press("ArrowRight"); s = await st(pg, "#curNow")
                check("the_harbors_card_works_too", s["days"][1]["on"] and s["head"].startswith("6 PM") and s["focus"], s["head"])
                await pg.clock.fast_forward("01:00:00"); await pg.evaluate(draw); s = await st(pg, "#curNow"); a = s["focus"]; await pg.click("#curNow [data-hrday] >> nth=0"); await pg.clock.fast_forward("01:00:00"); await pg.evaluate(draw); k = await pg.evaluate("document.activeElement.outerHTML.slice(0, 90)"); check("the_harbors_card_keeps_the_keyboards_place", a and "data-hrday" in k, [a, k, s["head"]])
            await close(ctx, "harbor", errs)

        async def fits():
            for z, vp in SIZES.items():
                for look, extra in LOOKS.items():
                    if look != "day" and z not in ("320", "390"): continue
                    ctx, pg, errs = await page(vp, state=extra); s = await tap(pg, AT); k = f"{z}_{look}"
                    if not s: check(f"{k}_shows", False); await ctx.close(); continue
                    s = await day(pg, 1); await pg.evaluate("document.querySelector('#rdCur .hrday').scrollIntoView({ block: 'center' })"); s = await st(pg)
                    check(f"{k}_fits", not s["over"] and not s["out"] and s["box"][0] >= 0 and s["box"][2] <= vp[0] and all(x["b"][3] - x["b"][1] >= 44 and x["b"][2] - x["b"][0] >= 44 for x in s["days"]) and s["plot"][3] - s["plot"][1] >= 80, [s["over"], s["out"], s["box"], s["days"], s["plot"]])
                    im = Image.open(io.BytesIO(await pg.screenshot())).convert("RGB"); seen, dash = {}, {}
                    for x in s["bars"]:
                        if x["b"][3] - x["b"][1] > 8 and x["b"][3] < s["plot"][3] and hour(x["t"]).hour != 13: dash[x["c"]] = x["dash"]; seen[x["c"]] = im.getpixel((round((x["b"][0] + x["b"][2]) / 2), round((x["b"][1] + x["b"][3]) / 2)))
                    apart = min(max(abs(i - j) for i, j in zip(seen[m], seen[n])) for m in seen for n in seen if m < n and dash[m] == dash[n]); check(f"{k}_ways_look_different", len(seen) >= 3 and apart >= 40, [apart, seen])
                    c = await pg.evaluate(CONTRAST); check(f"{k}_reads", not c, c); await pg.screenshot(path=f"{OUT}/{k}.png"); await close(ctx, k, errs)
        await asyncio.gather(*[f() for f in (off, bars, keys, with_map)]); await asyncio.gather(*[f() for f in (words, calendar, without, home_card)]); await asyncio.gather(*[f() for f in (true_words, time_passes, forecast_changes)]); await fits(); await b.close()

asyncio.run(main())
print(f"{passes} passed, {len(fails)} failed"); print("FAILED:" if fails else "ALL PASSED", fails or ""); sys.exit(1 if fails else 0)
