"""One line of predicted water on two spots (spec: "Next 2 days of water at a spot"; Kyle approved it Dec 22, 2026). Switched off as shipped.
In the short spot panel of The 209 and The 181 only: "Mornings, est. Sat 70.5-72.5° · Sun 70.5-73°F". A tap opens the afternoons, the readings
it starts from and what it can miss. Every number here is made up. Ranges, days and readings come finished from data/ahead.json.
    python3 tools/run_gate.py --only test_spot_ahead.py"""
import asyncio, base64, datetime, json, math, os, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('AHEAD_SHOTS', '/tmp/ahead-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
def pt(day, h, m=0): return datetime.datetime(2026, 12, day, h, m, tzinfo=datetime.timezone(datetime.timedelta(hours=-8)))   # December, so Pacific standard time
NOW = pt(11, 18)   # Friday 6 PM, an hour after the numbers came
SIZES = {"320": (320, 568), "360": (360, 740), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
POS = {"r209": (33.09529, -117.87244), "f181": (32.90343, -117.88443)}
GRID = {"lat0": 32.0, "lon0": -119.0, "res": .05, "nx": 41, "ny": 41}
SPLIT = 20   # rows from here up belong to The 209, rows below to The 181
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

# ---------- the made-up file (its shape: plans/ahead-file.md) ----------
def pack(kind, rows): return f"{kind}:" + base64.b64encode(bytes(rows)).decode()
def cell(lo, hi):
    """The bytes of a place whose range, rounded outward, is lo to hi."""
    t = round(((lo + hi) / 2 - 45) / .16); mid = 45 + .16 * t; w = math.floor((min(mid - lo, hi - mid) - .005) * 10)
    assert math.floor((mid - w / 10) * 2) / 2 == lo and math.ceil((mid + w / 10) * 2) / 2 == hi, (lo, hi, mid, w)
    return t, w
def one(day, part, a, b):
    """One map: a is The 209's (low, high), b The 181's; None leaves that water without a prediction."""
    A, B = [cell(*r) if r else (255, 0) for r in (a, b)]; rows = [A if j >= SPLIT else B for j in range(GRID["ny"]) for _ in range(GRID["nx"])]
    return {"day": day, "part": part, "t": pack("t16", [r[0] for r in rows]), "w": pack("u8", [r[1] for r in rows])}
SAT, SUN, MON = "2026-12-12", "2026-12-13", "2026-12-14"
USUAL = {(SAT, "am"): (70.5, 72.5), (SAT, "pm"): (71, 74), (SUN, "am"): (70.5, 73), (SUN, "pm"): (71.5, 74.5), (MON, "am"): (60, 64), (MON, "pm"): (60, 64)}
def sample(ranges=None, other=(64.5, 66.5), start=None, made=pt(11, 16, 45), **more):
    r = {**USUAL, **(ranges or {})}
    s = start or {"am": {"day": "2026-12-11", "f": 71.0}, "pm": {"day": "2026-12-11", "f": 72.3}}
    return {"v": 1, "made": made.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "why": None, "start": {"am": "2026-12-11", "pm": "2026-12-11"}, "grid": GRID,
            "maps": [one(d, p, x, other) for (d, p), x in r.items()], "spots": {"r209": s, "f181": {"am": {"day": "2026-12-11", "f": 65.4}, "pm": {"day": "2026-12-11", "f": 66.1}}}, "held": [2, 9], **more}

STATE = """(() => { const r = document.querySelector('#readout'), q = s => r.querySelector(s), vis = e => !!e && e.getClientRects().length > 0, one = e => vis(e) ? e.innerText.replace(/\\s+/g, ' ').trim() : '', box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); };
  const l = q('#rdAhead'), o = q('#rdAheadMore'), words = l ? [...l.querySelectorAll('span, b')].filter(vis) : [], tops = new Set(words.filter(e => !e.children.length).map(e => Math.round((e.getBoundingClientRect().top + e.getBoundingClientRect().bottom) / 2)));
  return { panel: !r.hidden, there: !!l, line: l ? one(l).replace(/ ?[▾▴]$/, '') : '', open: vis(o), more: one(o), expanded: l && l.getAttribute('aria-expanded'), controls: l && l.getAttribute('aria-controls'), tag: l && l.tagName, box: l && box(l),
    table: vis(o) ? [...o.querySelectorAll('tr')].map(t => [...t.children].map(c => c.innerText.trim())) : [], heads: o ? [...o.querySelectorAll('th')].map(e => e.scope) : [],
    lines: l ? Math.max(0, ...words.filter(e => !e.children.length).map(e => e.getClientRects().length)) : 0, level: tops.size && Math.max(...tops) - Math.min(...tops), over: l ? [l.scrollWidth, l.clientWidth, Math.round(Math.max(...words.map(e => e.getBoundingClientRect().right))), box(l)[2]] : null,
    size: l ? Math.min(...words.map(e => parseFloat(getComputedStyle(e).fontSize))) : 0, wide: r.scrollWidth > r.clientWidth + 1, brief: r.classList.contains('brief'), all: r.innerText.replace(/\\s+/g, ' '), rd: box(r), btn: [...r.querySelectorAll('.row button')].filter(vis).map(box), view: [innerWidth, innerHeight] }; })()"""
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .9) return c; } return [255, 255, 255]; };
  const all = [...document.querySelectorAll('#rdAhead, #rdAhead *, #rdAheadMore, #rdAheadMore *')].filter(e => e.getClientRects().length && e.innerText.trim()); return { n: all.length, low: all.map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.innerText.slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5) }; })()"""
FORBID = ("no-go", " safe", "good to go")

async def main():
    only = os.environ.get('ONLY', ''); books = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(data, vp=(390, 844), now=NOW, state=None, on=True, status=200, init=""):
            """data: the file, None = the server has none. Returns the page and what it asked for."""
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion='reduce', timezone_id='America/New_York')   # a phone set to another time zone still says Pacific days
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");" + init)
            pg = await ctx.new_page(); errs, asked, box = [], [], {"data": data, "status": status}; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(now)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def ahead(r):
                asked.append(r.request.url)
                if box["data"] is None: await r.fulfill(status=404, body='')
                else: await r.fulfill(status=box["status"], content_type='application/json', body=box["data"] if isinstance(box["data"], str) else json.dumps(box["data"]))
            await pg.route("**/ahead.json*", ahead)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400)
            if on: await switch(pg); await pg.wait_for_timeout(500)
            pg.box = box; books.append((sys._getframe(1).f_code.co_name, data if not isinstance(data, dict) else data.get("made"), errs)); return ctx, pg, errs, asked
        async def switch(pg, wait=True): await pg.evaluate("w => { const p = sfcT.ahead && sfcT.ahead.on({ url: 'data/ahead.json', map: false, line: true }); return w ? p : 0; }", wait)
        async def spot(pg, id="r209"):
            await pg.evaluate("document.querySelector('#readout').hidden || document.querySelector('#readout .x').click()")
            await pg.evaluate("i => sfcT.short.open(sfcT.short.spots().find(x => x.id === i))", id); await pg.wait_for_timeout(450); return await pg.evaluate(STATE)
        async def tap(pg):
            if await pg.evaluate("!!document.querySelector('#rdAhead')"): await pg.tap("#rdAhead"); await pg.wait_for_timeout(250)
            return await pg.evaluate(STATE)

        async def off():   # as shipped: nothing downloaded, nothing shown
            ctx, pg, errs, asked = await page(sample(), on=False); s = await spot(pg)
            check("shipped_off_no_line", s["panel"] and not s["there"] and "est. Sat" not in s["all"], s["all"][:300]); check("shipped_off_nothing_asked_for", not asked, asked)
            await pg.evaluate("sfcT.ahead && sfcT.ahead.on({ url: 'data/ahead.json', map: true, line: false })"); await pg.wait_for_timeout(400); s = await spot(pg); check("line_off_with_the_file_here", asked and not s["there"], [asked, s["there"]])
            check("off_no_page_errors", not errs, errs); await ctx.close()

        async def usual():
            ctx, pg, errs, asked = await page(sample()); s = await spot(pg); await pg.screenshot(path=f"{OUT}/1-line.png")
            check("line_says_both_mornings", s["line"] == "Mornings, est. Sat 70.5–72.5° · Sun 70.5–73°F", s["line"])
            check("closed_at_first", not s["open"] and s["expanded"] == "false", [s["open"], s["expanded"]])
            check("a_button_that_names_what_it_opens", s["tag"] == "BUTTON" and s["controls"] == "rdAheadMore", [s["tag"], s["controls"]])
            o = await tap(pg); await pg.screenshot(path=f"{OUT}/2-open.png")
            check("tap_opens_it", o["open"] and o["expanded"] == "true", [o["open"], o["expanded"]])
            check("table_two_days_two_times", o["table"] == [["°F", "Before 8 AM", "Noon–4 PM"], ["Sat", "70.5–72.5°", "71–74°"], ["Sun", "70.5–73°", "71.5–74.5°"]], o["table"])
            check("table_headings_for_a_screen_reader", o["heads"] == ["col", "col", "col", "row", "row"], o["heads"])
            check("names_the_readings_it_starts_from", "Our estimate, starting from Friday’s clear satellite readings: 71.0° early morning, 72.3° afternoon." in o["more"], o["more"])
            check("says_afternoon_is_surface_water", "Afternoon is surface water, and on calm, sunny days it can be warmer than your gauge." in o["more"], o["more"])
            check("says_what_it_can_miss", "It can miss a fast warm-up or cool-down." in o["more"], o["more"]); check("how_often_comes_from_the_file", "In past checks, later satellite readings landed inside the range about 2 times in 9." in o["more"], o["more"])
            check("credits_noaa", o["more"].endswith("NOAA satellite."), o["more"]); check("never_go_or_safe", not any(x in o["all"].lower() for x in FORBID), o["all"]); check("not_called_old", "old" not in s["line"] and "Older" not in o["more"], [s["line"], o["more"]])
            check("day_three_stays_out", "Mon" not in o["line"] + o["more"] and "60" not in o["more"], o["more"])
            o = await tap(pg); check("another_tap_closes_it", not o["open"] and o["expanded"] == "false", [o["open"], o["expanded"]])
            await pg.evaluate("document.querySelector('#rdAhead')?.focus()"); await pg.keyboard.press("Enter"); o = await pg.evaluate(STATE); check("opens_from_a_keyboard", o["open"], o["expanded"])
            await pg.evaluate("sfcT.short.again()"); o = await pg.evaluate(STATE); check("a_redraw_keeps_it_open", o["open"] and o["expanded"] == "true", [o["open"], o["expanded"]])
            await pg.tap("#rdMore"); await pg.wait_for_timeout(300); o = await pg.evaluate(STATE); check("stays_under_more_too", not o["brief"] and o["there"] and o["box"][3] > o["box"][1], [o["brief"], o["box"]])
            s = await spot(pg, "f181"); check("the_181_has_its_own", s["line"] in ("Mornings, est. Sat 64.5–66.5° · Sun 64.5–66.5°F", "AM est. Sat 64.5–66.5° · Sun 64.5–66.5°F") and not s["open"], s["line"]); o = await tap(pg); check("and_its_own_readings", "65.4° early morning, 66.1° afternoon" in o["more"], o["more"])
            # every other place: nothing
            ids = await pg.evaluate("sfcT.short.spots().map(s => s.id)"); seen = []
            for i in [x for x in ids if x not in POS]:
                await pg.evaluate("i => sfcT.short.open(sfcT.short.spots().find(x => x.id === i))", i)
                if await pg.evaluate("!!document.querySelector('#rdAhead')"): seen.append(i)
            check("no_other_spot_has_it", len(ids) > 30 and not seen, [len(ids), seen])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o)", POS["r209"]); s = await pg.evaluate(STATE); check("a_plain_tap_there_doesnt", s["panel"] and not s["there"], s["line"])
            await pg.evaluate("([a, o]) => sfcT.short.tap(a, o, { n: 'The 209', s: 'The 209', mine: true, note: '' })", POS["r209"]); check("a_mark_named_like_it_doesnt", not (await pg.evaluate(STATE))["there"])
            check("one_download", len(asked) == 1, asked); check("usual_no_page_errors", not errs, errs); await ctx.close()

        async def readings():   # each time of day from its own reading; older; none
            d = lambda n, f=70.2: {"day": f"2026-12-{n:02d}", "f": f}
            ctx, pg, errs, _ = await page(sample(start={"am": d(11, 71.0), "pm": d(10, 72.3)})); await spot(pg); o = await tap(pg)
            check("two_days_named_when_they_differ", "starting from clear satellite readings: 71.0° early Friday morning, 72.3° Thursday afternoon." in o["more"] and "old" not in o["line"], [o["line"], o["more"]]); await ctx.close()
            ctx, pg, errs, _ = await page(sample({(SAT, "am"): (70, 72.5), (SUN, "am"): (69.5, 73.5)}, start={"am": d(9), "pm": d(11, 72.3)})); await spot(pg); o = await tap(pg); await pg.screenshot(path=f"{OUT}/3-older.png")
            check("older_reading_says_old", o["line"] in ("Mornings, est., old Sat 70–72.5° · Sun 69.5–73.5°F", "AM, old est. Sat 70–72.5° · Sun 69.5–73.5°F"), o["line"]); check("and_why", "Older early morning reading, so wider ranges." in o["more"] and "70.2° early Wednesday morning" in o["more"], o["more"]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": d(11), "pm": d(9, 72.3)})); await spot(pg); o = await tap(pg); check("an_older_afternoon_only_in_the_open_part", "old" not in o["line"] and "Older afternoon reading, so wider ranges." in o["more"], [o["line"], o["more"]]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": d(9), "pm": d(9, 72.3)})); await spot(pg); o = await tap(pg); check("both_older", "Older readings, so wider ranges." in o["more"], o["more"]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": d(10), "pm": d(10, 72.3)})); await spot(pg); o = await tap(pg); check("yesterdays_reading_isnt_old", "old" not in o["line"] and "Older" not in o["more"] and "Thursday’s clear satellite readings" in o["more"], [o["line"], o["more"]]); await ctx.close()
            # nothing clear here for three nights: no range, even if the file has numbers for the water around it
            ctx, pg, errs, _ = await page(sample(start={"am": d(8), "pm": d(8, 72.3)})); await spot(pg); o = await tap(pg); await pg.screenshot(path=f"{OUT}/4-none.png")
            check("no_clear_reading_no_range", o["line"] == "Mornings: no range right now" and not o["table"] and "–" not in o["more"].replace("Noon–4", ""), [o["line"], o["table"], o["more"]]); check("names_the_last_clear_day", "No clear satellite reading here in the last 3 nights. The last one was Tue, Dec 8." in o["more"], o["more"]); await pg.clock.set_fixed_time(pt(12, 6)); await pg.evaluate("sfcT.short.fresh()"); o = await pg.evaluate(STATE)
            check("next_day_it_says_as_of_when", "No clear satellite reading here for 3 nights, as of Fri, Dec 11. The last one was Tue, Dec 8." in o["more"], o["more"]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": None, "pm": None})); await spot(pg); o = await tap(pg); check("no_reading_sent_isnt_called_unclear", o["line"] == "Mornings: no range right now" and "There’s no prediction for this spot right now." in o["more"] and "clear" not in o["more"], [o["line"], o["more"]]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": None, "pm": d(11, 72.3)})); await spot(pg); o = await tap(pg); check("a_missing_reading_is_explained", o["table"][1] == ["Sat", "no range", "71–74°"] and "There’s no early morning prediction for this spot right now." in o["more"] and "No clear" not in o["more"], [o["table"], o["more"]]); await ctx.close()
            ctx, pg, errs, _ = await page(sample({(SAT, "am"): None, (SUN, "am"): None})); await spot(pg); o = await tap(pg); check("blank_mornings_are_explained", o["line"] == "Mornings: no range right now" and "There’s no early morning prediction for this spot right now." in o["more"] and "72.3° Friday afternoon" in o["more"], [o["line"], o["more"]]); await ctx.close()
            none = {(x, y): None for x in (SAT, SUN, MON) for y in ("am", "pm")}
            ctx, pg, errs, _ = await page(sample(none)); await spot(pg); o = await tap(pg); check("map_blank_here_isnt_blamed_on_the_reading", o["line"] == "Mornings: no range right now" and "There’s no prediction for this spot right now. The last clear reading was Fri, Dec 11." in o["more"] and "No clear" not in o["more"], o["more"]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": d(8), "pm": d(11, 72.3)})); await spot(pg); o = await tap(pg)
            check("mornings_none_afternoons_stay", o["line"] == "Mornings: no range right now" and o["table"][1:] == [["Sat", "no range", "71–74°"], ["Sun", "no range", "71.5–74.5°"]] and "72.3° Friday afternoon" in o["more"] and "The last clear early morning reading was Tue, Dec 8." in o["more"], [o["line"], o["table"], o["more"]]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(start={"am": d(11, 71.0), "pm": d(8)})); await spot(pg); o = await tap(pg)
            check("afternoons_none_mornings_stay", o["line"].startswith("Mornings, est. Sat 70.5") and o["table"][1:] == [["Sat", "70.5–72.5°", "no range"], ["Sun", "70.5–73°", "no range"]] and "Afternoon is surface water" not in o["more"] and "The last clear afternoon reading was Tue, Dec 8." in o["more"], [o["line"], o["table"], o["more"]]); await ctx.close()
            # the file leaves a day out: that day says so, nothing is filled in
            ctx, pg, errs, _ = await page(sample({(SUN, "am"): None})); await spot(pg); o = await tap(pg); check("a_day_left_out_isnt_filled_in", o["line"] in ("Mornings, est. Sat 70.5–72.5°F · Sun no range", "AM est. Sat 70.5–72.5°F · Sun no range") and o["table"][2] == ["Sun", "no range", "71.5–74.5°"], [o["line"], o["table"]]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(held=None)); await spot(pg); o = await tap(pg); check("no_how_often_without_the_file_saying_so", o["open"] and "past checks" not in o["more"] and "times in" not in o["more"], o["more"]); await ctx.close()
            ctx, pg, errs, _ = await page(sample(none, other=None)); await spot(pg); o = await tap(pg); check("maps_blank_everywhere_arent_called_unclear", "There’s no prediction for this spot right now." in o["more"] and "No clear" not in o["more"], o["more"]); await ctx.close()
            for n, k in {"fresh": NOW, "days_later": pt(16, 9)}.items():   # stopped by us: nothing about the sky or the feed
                ctx, pg, errs, _ = await page({**sample(), "maps": [], "why": "paused", "start": {"am": None, "pm": None}, "spots": {}}, now=k); await spot(pg); o = await tap(pg); check(f"paused_{n}_says_only_no_range", o["line"] == "Mornings: no range right now" and o["more"].startswith("No range right now.") and not any(x in o["more"] for x in ("clear", "updated", "loaded")), [o["line"], o["more"]]); await ctx.close()
            cloud = {**sample(), "maps": [], "why": "cloud", "start": {"am": "2026-12-08", "pm": "2026-12-08"}, "spots": {}}
            ctx, pg, errs, _ = await page(cloud); await spot(pg); o = await tap(pg); check("no_maps_for_cloud", o["line"] == "Mornings: no range right now" and "No clear satellite reading here in the last 3 nights." in o["more"] and "The newest anywhere on the map was Tue, Dec 8." in o["more"] and "haven’t updated" not in o["more"], [o["line"], o["more"]]); check("readings_no_page_errors", not errs, errs); await ctx.close()

        async def times():   # each range leaves once its time has passed; old numbers never slide to another day
            async def at(now, **k): ctx, pg, errs, _ = await page(sample(**k), now=now); await spot(pg); o = await tap(pg); await ctx.close(); return o
            o = await at(pt(12, 7, 59)); check("before_8_its_morning_still_shows", o["line"] == "Mornings, est. Sat 70.5–72.5° · Sun 70.5–73°F", o["line"])
            o = await at(pt(12, 8, 1)); check("after_8_that_morning_is_gone", o["line"] == "Mornings, est. Sun 70.5–73°F" and o["table"][1] == ["Sat", "passed", "71–74°"], [o["line"], o["table"]])
            o = await at(pt(12, 16, 1)); check("after_4_that_day_is_gone", o["line"] == "Mornings, est. Sun 70.5–73°F" and [r[0] for r in o["table"]] == ["°F", "Sun"], [o["line"], o["table"]])
            o = await at(pt(13, 8, 1)); check("mornings_over_one_afternoon_left", o["line"] == "Mornings: no range right now" and o["table"][1:] == [["Sun", "passed", "71.5–74.5°"]], [o["line"], o["table"]])
            check("late_numbers_say_since_when", "The satellite numbers on this phone haven’t updated since Fri, Dec 11." in o["more"] and "cloud" not in o["more"].lower(), o["more"])
            o = await at(pt(13, 16, 1)); check("all_passed_no_range", o["line"] == "Mornings: no range right now" and not o["table"] and "No range right now. The satellite numbers on this phone haven’t updated since Fri, Dec 11." in o["more"] and "clear" not in o["more"], [o["line"], o["more"]])
            o = await at(pt(18, 18)); check("a_week_old_file_never_shows_a_range", o["line"] == "Mornings: no range right now" and not o["table"] and "since Fri, Dec 11." in o["more"], [o["line"], o["table"], o["more"]])
            o = await at(pt(13, 8, 1), made=pt(11, 22), start={"am": {"day": "2026-12-11", "f": 71.0}, "pm": None}); check("hours_that_passed_arent_called_missing", o["line"] == "Mornings: no range right now" and "The mornings it covered have passed." in o["more"] and "no prediction" not in o["more"], o["more"])
            o = await at(pt(13, 8, 1), made=pt(11, 22), ranges={(SAT, "am"): None, (SUN, "am"): None}, start={"am": {"day": "2026-12-11", "f": 71.0}, "pm": {"day": "2026-12-08", "f": 72.3}}); check("mornings_it_never_covered_arent_called_passed", "have passed" not in o["more"] and "There’s no prediction for this spot right now." in o["more"], o["more"])
            # made just after midnight: still the evening's numbers, so the same two days, and never a third
            o = await at(pt(12, 6), made=pt(12, 0, 30)); check("made_after_midnight_same_two_days", o["line"] == "Mornings, est. Sat 70.5–72.5° · Sun 70.5–73°F" and "Mon" not in o["more"], [o["line"], o["more"]])
            o = await at(pt(12, 6), made=pt(12, 0, 30), start={"am": {"day": "2026-12-09", "f": 70.2}, "pm": {"day": "2026-12-12", "f": 72.3}}); check("made_after_midnight_same_ages", o["line"].startswith(("Mornings, est., old Sat", "AM, old est. Sat")) and o["table"][1][2] == "71–74°", [o["line"], o["table"]])
            # the panel left open over 8 AM
            ctx, pg, errs, _ = await page(sample(), now=pt(12, 7, 58)); await spot(pg); await tap(pg); await pg.evaluate("document.querySelector('#rdAhead').focus()"); await pg.clock.set_fixed_time(pt(12, 8, 2)); await pg.wait_for_timeout(16500); o = await pg.evaluate(STATE)
            check("and_the_keyboard_keeps_its_place", await pg.evaluate("document.activeElement.id") == "rdAhead", await pg.evaluate("document.activeElement.id || document.activeElement.tagName"))
            check("an_open_panel_drops_it_by_itself", o["line"] == "Mornings, est. Sun 70.5–73°F" and o["open"] and o["table"][1][1] == "passed", [o["line"], o["open"], o["table"]]); check("times_no_page_errors", not errs, errs); await ctx.close()

        async def feed():   # the file missing, broken, late
            for n, k in {"missing": {"data": None}, "server_error": {"data": sample(), "status": 500}, "not_json": {"data": "<html>"}, "another_shape": {"data": {"v": 9}}}.items():
                ctx, pg, errs, _ = await page(**k); s = await spot(pg); o = await tap(pg)
                check(f"{n}_file_no_range_and_no_guess", o["line"] == "Mornings: no range right now" and not o["table"] and "The satellite numbers haven’t loaded on this phone yet." in o["more"] and "cloud" not in o["more"].lower(), [o["line"], o["more"]]); check(f"{n}_file_no_page_errors", not errs, errs); await ctx.close()
            ctx, pg, errs, _ = await page(sample(), on=False); await spot(pg); await switch(pg); await pg.wait_for_timeout(700); s = await pg.evaluate(STATE); check("an_open_panel_gets_it_when_it_arrives", s["line"].startswith("Mornings, est. Sat 70.5"), s["line"]); await ctx.close()

            # it never came: asked for again when the signal returns, and when one of the two spots is opened
            ctx, pg, errs, asked = await page(None); await spot(pg); pg.box["data"] = sample(); await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(700); s = await pg.evaluate(STATE); check("asks_again_when_the_signal_returns", s["line"].startswith("Mornings, est. Sat 70.5"), [s["line"], len(asked)]); await ctx.close()
            ctx, pg, errs, asked = await page(None); n = len(asked); await spot(pg); await spot(pg, "f181"); await spot(pg); check("not_with_every_tap", len(asked) - n <= 1, [n, len(asked)]); await pg.clock.set_fixed_time(NOW + datetime.timedelta(minutes=2)); pg.box["data"] = sample(); await spot(pg); await pg.wait_for_timeout(600); s = await pg.evaluate(STATE); check("asks_again_when_a_spot_opens", s["line"].startswith("Mornings, est. Sat 70.5"), [s["line"], len(asked)]); await ctx.close()
            # an old one is asked for again too; a signal that comes and goes doesn't ask each time; a request left hanging doesn't lose the turn
            ctx, pg, errs, asked = await page(sample(), now=pt(13, 18)); await spot(pg); n = len(asked); new = sample({("2026-12-14", "am"): (70.5, 72.5), ("2026-12-15", "am"): (70.5, 73)}, made=pt(13, 16, 45), start={"am": {"day": "2026-12-13", "f": 71.0}, "pm": {"day": "2026-12-13", "f": 72.3}}); new["maps"] = [m for m in new["maps"] if m["day"] > SUN]; new["start"] = {"am": SUN, "pm": SUN}
            pg.box["data"] = new; await pg.evaluate("for (let i = 0; i < 6; i++) dispatchEvent(new Event('online'))")
            await pg.wait_for_function("() => (" + STATE + ").line.includes('Mon 70.5')", timeout=10000)
            s = await pg.evaluate(STATE)
            check("an_old_file_is_asked_for_again", s["line"] in ("Mornings, est. Mon 70.5–72.5° · Tue 70.5–73°F", "AM est. Mon 70.5–72.5° · Tue 70.5–73°F"), [s["line"], asked[n:]])
            check("a_flickering_signal_asks_once", len(asked) - n == 1, len(asked) - n)
            await ctx.close()
            ctx, pg, errs, asked = await page(None, on=False); await pg.evaluate("window.__f = fetch; window.fetch = (u, o) => String(u).includes('ahead.json') && !window.__let ? new Promise((ok, no) => { window.__drop = () => { window.__let = 1; no(new TypeError('dead signal')); }; }) : __f(u, o); 0"); await switch(pg, wait=False); await spot(pg); pg.box["data"] = sample(); await pg.evaluate("dispatchEvent(new Event('online')); __drop()"); await pg.wait_for_timeout(800); s = await pg.evaluate(STATE)
            check("a_hanging_request_is_followed_by_another", s["line"].startswith("Mornings, est. Sat 70.5"), [s["line"], asked]); await ctx.close()
            # no signal: the copy saved on the phone, and only what's still ahead
            ctx, pg, errs, _ = await page(sample()); await spot(pg); pg.box["data"] = None; await pg.clock.set_fixed_time(pt(12, 9)); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await switch(pg); await pg.wait_for_timeout(600); s = await spot(pg); check("saved_copy_without_a_signal", s["line"] == "Mornings, est. Sun 70.5–73°F", s["line"]); check("saved_copy_no_page_errors", not errs, errs); await ctx.close()
            # with a predicted map on screen the panel's own number and the line agree
            ctx, pg, errs, _ = await page(sample()); await pg.evaluate("sfcT.ahead.on({ url: 'data/ahead.json', map: true, line: true })"); await pg.wait_for_timeout(500); await pg.tap("#btnFc"); await pg.wait_for_timeout(200); await pg.tap("#tempsDay"); await pg.wait_for_timeout(300); await pg.tap("#wbShelf [data-ahead='2026-12-12']"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#wbShelf [data-part=am]').click()"); await pg.wait_for_timeout(500); s = await spot(pg); await pg.screenshot(path=f"{OUT}/5-over-a-predicted-map.png")
            check("agrees_with_the_predicted_map", "Predicted, Sat 70.5–72.5°F" in s["all"].replace("tomorrow", "Sat").replace("Tomorrow", "Sat") and "Sat 70.5–72.5°" in s["line"] and not s["wide"], s["all"][:400]); check("map_and_line_no_page_errors", not errs, errs); await ctx.close()

        async def sizes(k):   # one line, with the longest numbers, normal and old
            long = {(SAT, "am"): (68.5, 72.5), (SUN, "am"): (68.5, 73.5)}; d = {"day": "2026-12-09", "f": 70.2}
            for n, data in {"usual": sample(), "longest": sample(long), "longest_old": sample(long, start={"am": d, "pm": d})}.items():
                ctx, pg, errs, _ = await page(data, SIZES[k]); s = await spot(pg); await pg.screenshot(path=f"{OUT}/{k}-{n}.png")
                small = SIZES[k][0] < 360; want = ("AM" if small else "") if n != "usual" else ("AM est. " if small else "Mornings, est. " if k in ("390", "430") else "")
                check(f"{k}_{n}_one_line", s["there"] and s["lines"] == 1 and s["level"] <= 3 and s["over"][0] <= s["over"][1] and s["over"][2] <= s["over"][3] + 1 and s["line"].startswith(want) and "est." in s["line"] and "Sat" in s["line"] and s["line"].endswith("°F") and ("old" in s["line"]) == ("old" in n), {x: s[x] for x in ("line", "lines", "level", "over")})
                check(f"{k}_{n}_readable_and_tappable", s["size"] >= 11.5 and s["box"] and s["box"][3] - s["box"][1] >= 44, [s["size"], s["box"]])
                check(f"{k}_{n}_panel_fits", not s["wide"] and s["rd"][1] >= 0 and all(x[3] <= s["view"][1] for x in s["btn"]), [s["rd"], s["btn"], s["view"]])
                o = await tap(pg); await pg.screenshot(path=f"{OUT}/{k}-{n}-open.png"); seen = await pg.evaluate("(() => { const r = document.querySelector('#readout').getBoundingClientRect(), h = document.querySelector('#readout .pos').getBoundingClientRect().bottom, t = document.querySelector('#rdAheadMore table'); if (!t) return false; const b = t.getBoundingClientRect(); return b.top >= h - 1 && b.bottom <= r.bottom + 1; })()"); check(f"{k}_{n}_both_days_in_view_once_open", seen, o["rd"])
                check(f"{k}_{n}_open_fits", o["open"] and not o["wide"] and o["rd"][1] >= 40 and o["rd"][3] <= o["view"][1], [o["open"], o["wide"], o["rd"]])
                if n == "longest": await pg.evaluate("document.documentElement.style.webkitTextSizeAdjust = '135%'"); s = await spot(pg); check(f"{k}_larger_text_never_cut", s["there"] and not s["wide"] and s["over"][0] <= s["over"][1] and s["over"][2] <= s["over"][3] + 1, s["over"])
                await ctx.close()

        async def beside(k):   # with Go To running, a phone turned, a panel redrawn while someone reads
            ctx, pg, errs, _ = await page(sample(), SIZES[k]); await spot(pg); await pg.tap("#goIt"); await pg.wait_for_timeout(600); await spot(pg); await tap(pg); await pg.screenshot(path=f"{OUT}/{k}-go-to.png")
            hit = "(() => { const b = document.querySelector('#rdAhead').getBoundingClientRect(), e = document.elementFromPoint(b.left + 60, b.top + b.height / 2), n = document.querySelector('#navbar').getBoundingClientRect(), t = document.querySelector('#rdAheadMore table').getBoundingClientRect(); const u = document.elementFromPoint(t.left + 30, t.bottom - 8); return { line: !!e && !!e.closest('#rdAhead'), days: !!u && !!u.closest('#rdAheadMore'), nav: Math.round(n.bottom), table: Math.round(t.top), panel: Math.round(document.querySelector('#readout').getBoundingClientRect().top) }; })()"
            h = await pg.evaluate(hit); check(f"{k}_line_and_table_clear_of_go_to", h["line"] and h["days"] and h["nav"] > 60, h); await tap(pg); check(f"{k}_and_go_to_is_back_on_top_once_closed", await pg.evaluate("+getComputedStyle(document.querySelector('#readout')).zIndex < +getComputedStyle(document.querySelector('#navbar')).zIndex")); await ctx.close()
            tops = "(() => { const b = s => { const e = document.querySelector(s), r = e && e.getClientRects().length ? e.getBoundingClientRect() : null; return r && [Math.round(r.top), Math.round(r.bottom)]; }, d = document.querySelector('#navDash'), q = d.querySelector('.nd-steer'), s = q && q.getBoundingClientRect(), u = s && document.elementFromPoint(s.left + s.width / 2, s.top + s.height / 2); return { bar: b('#navbar'), card: b('#readout'), dash: !d.hidden, steer: !!u && !!u.closest('.nd-steer'), open: document.querySelector('#rdAhead').getAttribute('aria-expanded') === 'true' }; })()"
            ctx, pg, errs, _ = await page(sample(), SIZES[k]); await spot(pg); await pg.tap("#goIt"); await pg.wait_for_timeout(600)
            if not await pg.evaluate("document.querySelector('#navDash').hidden"): await pg.tap("#navDashBtn"); await pg.wait_for_timeout(300)
            await spot(pg); await tap(pg); await pg.wait_for_timeout(200); h = await pg.evaluate(tops); check(f"{k}_the_opened_line_leaves_go_tos_small_panel_in_sight", h["open"] and not h["dash"] and h["card"][0] >= h["bar"][1], h)
            await pg.evaluate("sfcT.short.again()"); await pg.wait_for_timeout(200); h = await pg.evaluate(tops); check(f"{k}_also_after_a_redraw", h["open"] and h["card"][0] >= h["bar"][1], h)
            await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(200); h = await pg.evaluate(tops); check(f"{k}_also_with_everything_open", h["open"] and h["card"][0] >= h["bar"][1], h); await pg.evaluate("document.querySelector('#rdMore').click()")
            if SIZES[k][1] > 600: await pg.set_viewport_size({"width": SIZES[k][0], "height": SIZES[k][1] - 80}); await pg.wait_for_timeout(300); h = await pg.evaluate(tops); check(f"{k}_also_on_a_screen_that_got_shorter", h["open"] and h["card"][0] >= h["bar"][1], h); await pg.set_viewport_size({"width": SIZES[k][0], "height": SIZES[k][1]}); await pg.wait_for_timeout(300)
            await pg.tap("#navDashBtn"); await pg.wait_for_timeout(300); h = await pg.evaluate(tops); check(f"{k}_dash_closes_the_line_and_shows_the_dash", h["dash"] and not h["open"] and h["steer"], h)
            await pg.evaluate("document.querySelector('#rdAhead').click()"); await pg.wait_for_timeout(200); h = await pg.evaluate(tops); await pg.screenshot(path=f"{OUT}/{k}-dash.png"); check(f"{k}_opened_over_the_dash_it_leaves_the_steering", h["dash"] and h["open"] and h["steer"], h);
            await pg.evaluate("sfcT.short.tap(32.95, -117.75)"); await pg.wait_for_timeout(300); check(f"{k}_and_the_next_place_has_its_own_height", await pg.evaluate("(() => { const r = document.querySelector('#readout'), a = getComputedStyle(r).maxHeight; r.classList.remove('lroom'); return !r.querySelector('#rdAhead') && a === getComputedStyle(r).maxHeight; })()")); await ctx.close()
            ctx, pg, errs, _ = await page(sample(), SIZES[k]); await spot(pg); await tap(pg); await pg.evaluate("document.querySelector('#rdAhead').focus(); document.querySelector('#readout').scrollTop = 40"); top = await pg.evaluate("document.querySelector('#readout').scrollTop"); await pg.evaluate("sfcT.short.again()"); await pg.wait_for_timeout(300)
            r = await pg.evaluate("[document.activeElement.id, document.querySelector('#readout').scrollTop]"); check(f"{k}_a_redraw_keeps_the_keyboard_and_the_place", r == ["rdAhead", top], [r, top])
            await pg.set_viewport_size({"width": SIZES[k][1], "height": SIZES[k][0]}); await pg.wait_for_timeout(700); s = await pg.evaluate(STATE); check(f"{k}_turned_with_it_open", s["open"] and not s["wide"] and s["level"] <= 3 and s["over"][0] <= s["over"][1], [s["open"], s["wide"], s["level"], s["over"]]); await ctx.close()
        async def fonts():   # a wider typeface than this one: the smallest phone still has one line
            for vp in ((320, 568), (390, 844), (568, 320)):
                ctx, pg, errs, _ = await page(sample({(SAT, "am"): (68.5, 72.5), (SUN, "am"): (68.5, 73.5)}, start={x: {"day": "2026-12-09", "f": 70.2} for x in ("am", "pm")}), vp); await pg.add_style_tag(content="#readout, #readout * { font-family: 'DejaVu Sans', Verdana, sans-serif !important; }"); s = await spot(pg); await pg.screenshot(path=f"{OUT}/font-{vp[0]}.png")
                check(f"wide_typeface_{vp[0]}_one_line", s["there"] and s["level"] <= 3 and s["over"][0] <= s["over"][1] and s["size"] >= 10.5, {x: s[x] for x in ("line", "level", "over", "size")}); await ctx.close()

        async def looks(k):
            ctx, pg, errs, _ = await page(sample(), state=LOOKS[k]); await spot(pg); await tap(pg); await pg.screenshot(path=f"{OUT}/look-{k}.png"); c = await pg.evaluate(CONTRAST); check(f"look_{k}_readable", c["n"] > 8 and not c["low"], c); await ctx.close()

        jobs = {"off": off, "usual": usual, "readings": readings, "times": times, "feed": feed, "fonts": fonts, **{f"beside_{k}": (lambda k=k: beside(k)) for k in ("320", "375", "390")}, **{f"size_{k}": (lambda k=k: sizes(k)) for k in SIZES}, **{f"look_{k}": (lambda k=k: looks(k)) for k in LOOKS}}
        gate = asyncio.Semaphore(4)
        async def run(n, f):
            async with gate:
                try: await f()
                except Exception as e: check(f"{n}_ran", False, str(e)[:600])
        await asyncio.gather(*[run(n, f) for n, f in jobs.items() if not only or any(n.startswith(o) for o in only.split(','))])
        await b.close(); check("no_page_errors_anywhere", books and not any(e for *_, e in books), [x for x in books if x[2]])
    print(json.dumps({"passed": passes, "failed": fails})); sys.exit(1 if fails else 0)
asyncio.run(main())
