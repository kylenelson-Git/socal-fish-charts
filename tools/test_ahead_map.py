"""Predicted days on the Temps button (spec: "Prediction map, next 3 days", approved by Kyle Dec 22, 2026). Built switched off.
The app only shows finished numbers from one file (plans/ahead-file.md). Every number in this test is made up.
    python3 tools/run_gate.py --only test_ahead_map.py"""
import asyncio, base64, datetime, json, math, os, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('AHEAD_SHOTS', '/tmp/ahead-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc; H = datetime.timedelta(hours=1)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
GRID = {"lat0": 30.3, "lon0": -120.6, "res": .02, "nx": 241, "ny": 211}
AT, GAP = (32.95, -117.75), (32.4, -118.7)   # open water with a value, and in the made-up gap
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)

# ---------- a made-up file: a smooth slope, warmer in the afternoon and each day, with one square gap ----------
def value(la, lo, n, pm): return 60 + (34.5 - la) * 1.6 + (lo + 120.6) * .5 + n * .8 + (4 if pm else 0)
def wide(la, lo, n, pm): return 1.0 + .2 * n + (.3 if pm else 0) + (.2 if lo < -118.5 else 0)
def pack(kind, a): return f"{kind}:" + base64.b64encode(bytes(a)).decode()
def one(day, n, pm, gap=(32.0, 32.8, -119.2, -118.2), v=value, w=wide):
    t, u = [], []
    for j in range(GRID["ny"]):
        for i in range(GRID["nx"]):
            la, lo = GRID["lat0"] + j * GRID["res"], GRID["lon0"] + i * GRID["res"]
            hole = gap and gap[0] <= la <= gap[1] and gap[2] <= lo <= gap[3]
            t.append(255 if hole else round((v(la, lo, n, pm) - 45) / .16)); u.append(0 if hole else round(w(la, lo, n, pm) * 10))
    return {"day": day, "part": "pm" if pm else "am", "t": pack("t16", t), "w": pack("u8", u)}
DAYS = ["2026-12-12", "2026-12-13", "2026-12-14"]
FULL = [one(d, n, pm) for n, d in enumerate(DAYS) for pm in (False, True)]
def book(maps=None, **k):
    return {"v": 1, "made": "2026-12-11T19:45:00Z", "why": None, "start": {"am": "2026-12-11", "pm": "2026-12-10"}, "grid": dict(GRID), "maps": FULL if maps is None else maps,
            "spots": {"x1": {"am": {"day": "2026-12-11", "f": 62.4}, "pm": {"day": "2026-12-10", "f": 65.1}}}, **k}
def out_lo(x): return math.floor(x * 2 + 1e-6) / 2
def out_hi(x): return math.ceil(x * 2 - 1e-6) / 2

STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', q = s => [...document.querySelectorAll(s)].filter(vis), box = e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const txt = s => q(s).map(e => e.innerText.replace(/\\s+/g, ' ').trim()).join(' | '), one = s => q(s).map(box)[0], wordsWide = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width; };
  const list = s => q(s).map(e => ({ t: (e.innerText || '').replace(/\\s+/g, ' ').trim(), on: e.classList.contains('on'), pressed: e.getAttribute('aria-pressed'), dash: getComputedStyle(e).borderTopStyle === 'dashed', b: box(e) }));
  const room = e => e.matches('#wbShelf .dayRow') && ['auto', 'scroll'].includes(getComputedStyle(e).overflowX) && e.scrollWidth > e.clientWidth
    ? e.scrollWidth : e.getBoundingClientRect().width;
  const cut = q('#waterBtns *, #wbShelf *, #aheadNote *, .dnote, #credits *, #hud *, #stamp *, #sureCard li, #rdNums *').filter(e => wordsWide(e) > room(e) + 1 && getComputedStyle(e).display !== 'inline').map(e => (e.id || e.className || e.tagName) + ':' + e.innerText);
  return { W: innerWidth, H: innerHeight, tDay: txt('#tempsDay'), tSay: (document.querySelector('#tempsDay').getAttribute('aria-label') || ''), cDay: txt('#curDay'), dif: txt('#difDays'), heads: q('#wbShelf h6, #wbShelf .colorActions > b').map(e => e.innerText), days: list('#wbShelf .days button, #wbShelf .dayRow button'), ahead: list('#wbShelf [data-ahead]'), parts: list('#wbShelf [data-part]'), shelfText: txt('#wbShelf'), shelf: one('#wbShelf'), temps: one('#wbT'), curs: one('#wbC'),
    note: txt('#aheadNote'), noteBox: one('#aheadNote'), miss: list('#aheadNote button')[0], notes: txt('.dnote'), stamp: txt('#stamp'), top: one('#stamp'), home: one('#brandHome'), modes: one('#modes'), legend: one('#legend'), key: txt('.keystrip'), hud: txt('#hud'), hudBox: one('#hud'), credits: txt('#credits'), credBox: one('#credits'), sure: txt('#sureCard'), sureBox: one('#sureCard'), read: txt('#readout'), nums: txt('#rdNums'),
    tools: q('#tools button').map(e => box(e)), tags: q('.buoytag').length, none: q('.nopred').map(e => ({ t: e.innerText.trim(), b: box(e) })), toast: txt('#toast'), over: document.documentElement.scrollWidth > innerWidth, cut }; })()"""
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def clashes(s):
    parts = {k: s[k] for k in ("temps", "curs", "shelf", "noteBox", "sureBox", "credBox", "hudBox", "top", "home", "modes", "legend") if s[k]}
    parts.update({f"tool{i}": t for i, t in enumerate(s["tools"])}); n = list(parts)
    if s["sureBox"]: n = ["sureBox", "top", "home", "credBox", "hudBox"]; n = [k for k in n if k in parts]
    return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b])] + [k for k in n if parts[k][0] < 0 or parts[k][2] > s["W"] or parts[k][1] < 0 or parts[k][3] > s["H"]]
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .8) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#wbShelf *, #tempsDay *, #aheadNote *, #sureCard *, .nopred, #rdNums *, #hud *')].filter(e => e.getClientRects().length && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim())).map(e => { const a = lum(rgb(getComputedStyle(e).color)), b = lum(bgOf(e)); return [e.innerText.slice(0, 24), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(x => x[1] < 4.5); })()"""
# the water layer's own colors at a place: [r, g, b, alpha] of a small square around it
PAINT = """([la, lo]) => { const m = sfcT.map, p = m.latLngToContainerPoint([la, lo]), r0 = m.getContainer().getBoundingClientRect(), out = []; for (const c of m.getPane('water').querySelectorAll('canvas')) { const r = c.getBoundingClientRect(), x = p.x + r0.left - r.left, y = p.y + r0.top - r.top; if (x < 12 || y < 12 || x > r.width - 12 || y > r.height - 12) continue; const k = c.width / r.width, d = c.getContext('2d').getImageData((x - 12) * k, (y - 12) * k, 24 * k, 24 * k).data; for (let i = 0; i < d.length; i += 4) out.push([d[i], d[i + 1], d[i + 2], d[i + 3]].join()); } return [...new Set(out)]; }"""

# buttons at the lower left that can be seen but not pressed: another thing lies over a corner or the middle
ONTOP = """(() => {
  const shelf = document.querySelector('#wbShelf.withDays'), row = shelf?.querySelector('.dayRow');
  const top = shelf?.scrollTop, left = row?.scrollLeft;
  const covered = [...document.querySelectorAll('#lowLeft button')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden').filter(e => {
    if (shelf?.contains(e)) e.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
    const r = e.getBoundingClientRect(), x = [r.left + 5, (r.left + r.right) / 2, r.right - 5], y = [r.top + 5, (r.top + r.bottom) / 2, r.bottom - 5];
    return x.some(a => y.some(b => { const t = document.elementFromPoint(a, b); return !t || !(e === t || e.contains(t)); }));
  }).map(e => e.id || e.innerText.replace(/\\s+/g, ' '));
  if (row) row.scrollLeft = left;
  if (shelf) shelf.scrollTop = top;
  return covered;
})()"""

SWIPE = """() => {
  const shelf = document.querySelector('#wbShelf'), row = shelf.querySelector('.dayRow');
  const rail = row.getBoundingClientRect(), panel = shelf.getBoundingClientRect(), hint = shelf.querySelector('.dayHeading span');
  if (row.scrollWidth <= row.clientWidth + 1) return true;
  const h = hint?.getBoundingClientRect();
  if (h?.height && /Older/.test(hint.textContent) && h.top >= panel.top && h.bottom <= panel.bottom) return true;
  return [...row.querySelectorAll('button')].some(e => {
    const r = e.getBoundingClientRect(), visible = Math.min(rail.right, r.right) - Math.max(rail.left, r.left);
    return r.top >= panel.top && r.bottom <= panel.bottom && visible >= 4 && visible < r.width - 1;
  });
}"""

async def until(pg, js, timeout=9000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, data='full', on=True, fix=FIX, map_on=True, pass_file=None, setup=None):
            """data: the file as the phone gets it (a dict, a str sent as it is, or None for a missing one)"""
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.asked = []; pg.data = book() if data == 'full' else data; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); pg.on("request", lambda r: pg.asked.append(r.url)); await pg.clock.install(time=fix)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            async def serve(route):
                if pg.data is None: await route.fulfill(status=404, body=''); return
                await route.fulfill(status=200, content_type='application/json', body=pg.data if isinstance(pg.data, str) else json.dumps(pg.data))
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"type": "FeatureCollection", "updated": fix.isoformat(), "features": []})))
            if setup: await setup(pg)
            if pass_file: await pg.route("**/data/daypass.json", lambda r: r.fulfill(json=pass_file))
            await pg.route("**/data/ahead.json", serve); await start(pg, on, map_on); return ctx, pg, errs
        async def start(pg, on=True, map_on=True, fold=True):
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await until(pg, "sfcT.layers.ready()", timeout=20000)
            if on: await pg.evaluate("m => sfcT.ahead.on({ url: 'data/ahead.json', map: m, line: !m })", map_on)
            # layers.ready() and ahead.on() above already wait for their data.
            # Observe the actual transition on every phone, including reloads.
            await pg.evaluate("document.querySelector('#mapTile').click()")
            await until(pg, "document.body.dataset.sec === 'map'")
            if fold:
                await pg.evaluate("document.querySelector('#btnFc').click()")
                await until(pg, "document.querySelector('#btnFc').getAttribute('aria-expanded') === 'true'")
            await pg.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))")
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=350): await pg.click(sel); return await st(pg, ms)
        async def open_shelf(pg, ms=300):
            if await pg.evaluate("document.querySelector('#wbShelf').hidden"): await pg.click("#tempsDay")
            await until(pg, "!/Loading/.test(document.querySelector('#wbShelf').innerText)"); return await st(pg, ms)
        async def pick(pg, day, part=None):
            await open_shelf(pg, 50); await pg.click(f"#wbShelf [data-ahead='{day}']"); await pg.wait_for_timeout(200)
            if part: await pg.click(f"#wbShelf [data-part='{part}']")
            return await st(pg, 500)
        async def look(pg, at, z=9): await pg.evaluate("([p, z]) => void sfcT.map.setView(p, z, { animate: false })", [list(at), z]); await pg.wait_for_timeout(700)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        rng = "([a, o, d, p]) => sfcT.ahead.range(a, o, d, p)"

        async def latefine():
            # Today's finer grid may finish loading after a different day was chosen.
            release = asyncio.Event()
            async def routes(pg):
                async def serve(r):
                    if not r.request.url.endswith('/main.json'):
                        await r.fulfill(status=404)
                        return
                    await release.wait()
                    grid = dict(nx=649, ny=568, res=.0075, lat0=30.3, lon0=-120.6)
                    await r.fulfill(json=dict(v=1, region='main', row=0, col=0, grid=grid,
                        day='2026-12-09', built='2026-12-11T19:35Z',
                        temp='t16:' + base64.b64encode(bytes([160]) * (649 * 568)).decode()))
                await pg.route('**/data/fine/*', serve)
            ctx, pg, errs = await page(setup=routes)
            read = '([a,o]) => sfcT.layers.reading(a,o)'
            try:
                await pick(pg, DAYS[0])
                before = await pg.evaluate(read, AT)
                release.set()
                await until(pg, "Math.abs(sfcT.layers.today(32.95,-117.75)-70.6)<.001")
                after = await pg.evaluate(read, AT)
                check("late_detail_keeps_selected_reading", before["t"] is not None and before["t"] != 70.6 and
                      before["day"] == DAYS[0] and before == after, [before, after])
                await pg.click('#wbShelf .dayRow [data-day=""]')
                await until(pg, "sfcT.ahead.on_screen() == null")
                today = await pg.evaluate(read, AT)
                check("late_detail_available_today", today["t"] == 70.6, today)
            finally:
                release.set()
                await close(ctx, "late_detail", errs)

        async def selection():
            grid = dict(lat0=30.29, lon0=-120.61, res=.02, nx=242, ny=212)
            sample = {"v": 1, "built": "2026-12-11T20:05Z", "pass": {
                "sat": "NOAA-20", "t": "2026-12-11T19:40Z", "day": "2026-12-11", "seen": 47,
                "buoys": {"n": 9, "mid": .1}, "credit": "Test", "grid": grid,
                "t16": "t16:" + base64.b64encode(bytes([125]) * (grid["nx"] * grid["ny"])).decode()}}
            for width in ("320", "390"):
                ctx, pg, errs = await page(vp=SIZES[width], pass_file=sample)
                await open_shelf(pg)
                buttons = {"past": '.dayRow [data-day="2026-12-08"]', "pass": '[data-pass]',
                           "future": f'[data-ahead="{DAYS[0]}"]'}
                last = "today"
                for target in ("pass", "future", "past", "future", "pass"):
                    await pg.click("#wbShelf " + buttons[target], timeout=9000)
                    await open_shelf(pg)
                    await until(pg, "document.querySelector(" + json.dumps("#wbShelf " + buttons[target]) + ")?.getAttribute('aria-pressed') === 'true'")
                    active = await pg.evaluate("""() => [sfcT.chart().day, sfcT.ahead.on_screen(),
                        [...document.querySelectorAll('#wbShelf [aria-pressed=true]')].filter(b =>
                            b.hasAttribute('data-ahead') || b.hasAttribute('data-pass') ||
                            (b.closest('.dayRow') && b.dataset.day)).map(b =>
                            b.hasAttribute('data-ahead') ? 'future' : b.hasAttribute('data-pass') ? 'pass' : 'past')]""")
                    day, future, pressed = active
                    good = (day is None and future and future[0] == DAYS[0] if target == "future" else
                            not future and (day == -1 if target == "pass" else day is not None and day >= 0))
                    check(f"{width}_{last}_to_{target}", good and pressed == [target], active)
                    last = target
                await close(ctx, f"{width}_selection", errs)

        day_heads = ["Pick a day", "Today · latest map from Dec 9"]

        async def hidden():
            ctx, pg, errs = await page(on=False); s = await open_shelf(pg)
            check("off_as_shipped", await pg.evaluate("JSON.stringify(sfcT.ahead.cfg())") == '{"url":"","map":false,"line":false}', await pg.evaluate("sfcT.ahead.cfg()"))
            check("off_nothing_is_downloaded", not [u for u in pg.asked if "ahead" in u], [u for u in pg.asked if "ahead" in u])
            check("off_no_row_and_no_word_of_it", s["heads"] == day_heads and "redict" not in await pg.evaluate("document.body.innerText"), s["heads"]); await close(ctx, "off", errs)
            ctx, pg, errs = await page(on=False, state={"mode": "wind", "cross": True, "cur": "now", "wxCur": True, "wxTemps": True}); await look(pg, AT); await pg.evaluate("void sfcT.layers.tick()")
            await until(pg, "document.querySelector('#hud .s .cw')")
            w = await pg.evaluate("(() => { const e = document.querySelector('#hud .s .cw'), c = e && getComputedStyle(e); return c && [c.fontSize, c.fontWeight]; })()"); check("off_the_wind_views_crosshair_is_as_it_was", w == ["16px", "700"], [w, await pg.inner_text("#hud")]); await close(ctx, "off_wind", errs)
            ctx, pg, errs = await page(map_on=False); s = await open_shelf(pg)   # the spot line's switch alone: the numbers are here, the map stays as it was
            check("the_lines_switch_alone_shows_no_days", s["heads"] == day_heads and await pg.evaluate("!!sfcT.ahead.A") and await pg.evaluate(rng, [*AT, DAYS[0], "am"]) is not None, s["heads"]); await close(ctx, "line_only", errs)

        async def shelf():
            ctx, pg, errs = await page(); s = await open_shelf(pg)
            check("the_row_has_three_dashed_days", s["heads"] == day_heads + ["Predicted"] and [x["t"] for x in s["ahead"]] == ["Sat Dec 12", "Sun Dec 13", "Mon Dec 14"] and all(x["dash"] and not x["on"] for x in s["ahead"]), [s["heads"], s["ahead"]])
            check("no_times_until_a_day_is_picked", not s["parts"] and s["tDay"].startswith("Best guess Dec 9"), [s["parts"], s["tDay"]])
            s = await pick(pg, DAYS[1])
            check("a_day_opens_on_before_8_and_the_shelf_stays", [(x["t"], x["on"]) for x in s["parts"]] == [("Before 8 AM", True), ("Noon to 4 PM", False)] and s["shelf"] and [x["on"] for x in s["ahead"]] == [False, True, False] and not any(x["on"] for x in s["days"] if x not in s["ahead"]), [s["parts"], s["days"]])
            check("the_button_names_day_and_hours", s["tDay"].startswith("Sun before 8") and "Sun Dec 13, before 8 AM" in s["tSay"] and "redicted" in s["tSay"], [s["tDay"], s["tSay"]])
            s = await press(pg, "#wbShelf [data-part=pm]", 500); check("noon_to_4", s["tDay"].startswith("Sun noon–4") and [x["on"] for x in s["parts"]] == [False, True] and s["shelf"], [s["tDay"], s["parts"]])
            s = await press(pg, f"#wbShelf [data-ahead='{DAYS[2]}']", 500); check("another_day_keeps_the_time_of_day", s["tDay"].startswith("Mon noon–4"), s["tDay"])
            s = await press(pg, "#wbShelf .dayRow [data-day='']", 500); check("latest_is_the_apps_own_map", s["tDay"].startswith("Best guess Dec 9") and not s["note"] and s["shelf"] and any(x["on"] and x["t"].startswith("Today") for x in s["days"]) and "redict" not in s["stamp"], [s["tDay"], s["note"], s["stamp"]])
            await pick(pg, DAYS[0]); s = await press(pg, "#wbShelf .dayRow [data-day='2026-12-08']", 700); check("a_satellite_day_after_a_predicted_one", s["tDay"].startswith("Best guess Dec 8") and not s["note"] and "Satellite map" in s["stamp"], [s["tDay"], s["note"], s["stamp"]])
            await pick(pg, DAYS[0]); await pg.click("#btnTemps"); await pg.wait_for_timeout(300); await pg.click("#btnTemps"); s = await st(pg); check("off_and_on_is_the_latest", s["tDay"].startswith("Best guess") and not s["note"], [s["tDay"], s["note"]])
            await pick(pg, DAYS[0]); await pg.click("#btnLayers"); await pg.wait_for_timeout(200); note = await pg.inner_text("#tbNote"); on = await pg.evaluate("[...document.querySelectorAll('#srcPick .on')].length")
            check("the_options_panel_says_what_shows", "estimate" in note and "Sat Dec 12" in note and on == 0, [note, on])
            await pg.click("#optClose")
            await open_shelf(pg)
            s = await press(pg, "#wbShelf .dayChoices [data-day='']", 500)
            check("best_guess_leaves_it", s["tDay"].startswith("Best guess Dec 9") and not s["note"], s["tDay"])
            await pick(pg, DAYS[0]); await pg.click("#btnLayers"); await pg.click("#ovPick [data-ov=chl]"); await pg.click("#optClose"); s = await st(pg, 500); check("water_color_has_no_predicted_days", not s["note"] and "redict" not in s["stamp"], [s["note"], s["stamp"]]); s = await open_shelf(pg)
            check("and_no_row", s["heads"] == ["Water color"] and not s["ahead"] and not s["parts"], s["shelfText"])
            await close(ctx, "shelf", errs)
            ctx, pg, errs = await page(vp=(1280, 800)); await pg.focus("#tempsDay"); await pg.keyboard.press("Enter"); await st(pg, 800); await pg.focus(f"#wbShelf [data-ahead='{DAYS[1]}']"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(400)
            check("the_keyboard_stays_on_the_day", await pg.evaluate("document.activeElement.dataset.ahead") == DAYS[1]); await pg.focus("#wbShelf [data-part=pm]"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(400); check("and_on_the_time", await pg.evaluate("document.activeElement.dataset.part") == "pm"); await close(ctx, "keys", errs)

        async def shown():
            ctx, pg, errs = await page(state={"cross": True}); await look(pg, AT)
            # Compare two loaded crosshair readings with the day picker closed both times.
            await until(pg, "document.querySelector('#hud .d')?.innerText.includes(' ft')")
            s0 = await st(pg); before = await pg.evaluate("[sfcT.temp(32.95, -117.75), sfcT.layers.breaks()]")
            s = await pick(pg, DAYS[1], "am"); got = await pg.evaluate("sfcT.temp(32.95, -117.75)"); want = value(*AT, 1, False)
            check("the_map_is_the_files_numbers", abs(got - want) < .1, [got, want]); lo, hi = out_lo(got - 1.2), out_hi(got + 1.2)
            check("buoy_readings_step_aside", s0["tags"] > 0 and s["tags"] == 0, [s0["tags"], s["tags"]])
            check("no_breaks_or_degree_lines", (await pg.evaluate("sfcT.ahead.lines()")) == [0, 0], await pg.evaluate("sfcT.ahead.lines()"))
            check("the_strip_names_it", s["note"].startswith("Predicted, Sun before 8 AM") and "±1 to 1.5°F" in s["note"], s["note"])
            check("the_label_names_where_it_starts", s["stamp"] == "Predicted from Fri Dec 11", s["stamp"])
            say = await pg.evaluate(rng, [*AT, DAYS[1], "am"]); check("a_places_own_range_rounded_outward", say == {"lo": lo, "hi": hi}, [say, lo, hi])
            f = lambda x: f"{x:g}"
            check("the_crosshair_gives_the_range", "Predicted" in s["hud"] and f"{f(lo)}–{f(hi)}°F" in s["hud"] and "Sun before 8 AM" in s["hud"] and f"{got:.1f}°F" not in s["hud"], s["hud"])
            await pg.evaluate("sfcT.short.tap(32.95, -117.75)"); s = await st(pg); check("a_tap_gives_the_range", f"{f(lo)} to {f(hi)}°F" in s["nums"].replace("–", " to ") and "Predicted" in s["nums"] and "Sun" in s["nums"] and "before 8 AM" in s["nums"] and "est." not in s["nums"] and "Fri wind" in s["nums"] and "Fri seas" in s["nums"] and not s["cut"], [s["nums"], s["cut"]])
            await pg.click("#rdMore"); s = await st(pg); w = await pg.inner_text("#rdWater"); check("and_so_does_more", "estimate" in w and "Sun Dec 13" in w and f"{got:.1f}" not in w, w); await pg.click("#readout .x"); await pg.wait_for_timeout(200)
            check("logs_and_spots_keep_todays_water", abs(await pg.evaluate("sfcT.ahead.today(32.95, -117.75)") - before[0]) < .01, before)
            s = await pick(pg, DAYS[1], "pm"); check("afternoon_says_surface", s["note"].startswith("Predicted surface, Sun noon–4 PM") and "±1.5 to 2°F" in s["note"] and s["stamp"] == "Predicted from Thu Dec 10" and "Surface, Sun noon–4 PM" in s["hud"], [s["note"], s["stamp"], s["hud"]])
            await pick(pg, DAYS[1], "am"); await pg.evaluate("sfcT.ahead.wind()"); s = await st(pg, 900); check("the_wind_views_crosshair_names_the_day_too", "Predicted" in s["hud"] and "Sun before 8" in s["hud"], s["hud"]); await pg.evaluate("sfcT.ahead.wind(false)"); await pg.wait_for_timeout(300); await pg.click("#crAll"); s = await st(pg); full = await pg.evaluate("sfcT.layers.credits()")
            check("credited", "Prediction: Saltwater Dashboard, from NOAA satellite readings" in full, full); await pg.click("#credCard .opx"); await pg.wait_for_timeout(200)
            await open_shelf(pg)
            await press(pg, "#wbShelf .dayRow [data-day='']", 400)
            await pg.click("#tempsDay")
            await until(pg, "document.querySelector('#wbShelf').hidden")
            await look(pg, AT); s = await st(pg, 600); after = await pg.evaluate("[sfcT.temp(32.95, -117.75), sfcT.layers.breaks()]"); full = await pg.evaluate("sfcT.layers.credits()")
            check("back_to_latest_is_exactly_as_before", after == before and s["tags"] == s0["tags"] and s["stamp"] == s0["stamp"] and s["hud"] == s0["hud"] and not [x for x in full if "Prediction" in x], [before, after, s["stamp"], s["hud"]]); await close(ctx, "shown", errs)

        async def gaps():
            ctx, pg, errs = await page(state={"cross": True}); await look(pg, GAP); await pick(pg, DAYS[0], "am"); s = await press(pg, "#tempsDay", 900); await pg.screenshot(path=f"{OUT}/gap.png")
            check("the_words_are_on_the_stripes", 1 <= len(s["none"]) <= 4 and all(x["t"] == "No prediction" for x in s["none"]), s["none"])
            inside = await pg.evaluate("""() => [...document.querySelectorAll('.nopred')].map(e => { const b = e.getBoundingClientRect(), r = sfcT.map.getContainer().getBoundingClientRect(); return [[b.left, b.top], [b.right, b.top], [b.left, b.bottom], [b.right, b.bottom]].map(p => { const l = sfcT.map.containerPointToLatLng([p[0] - r.left, p[1] - r.top]); return sfcT.temp(l.lat, l.lng); }); })""")
            check("each_wholly_inside_a_gap", all(v is None for q in inside for v in q), inside)
            c = await pg.evaluate(PAINT, list(GAP)); rgb = [[int(v) for v in x.split(",")] for x in c]
            check("striped_gray_not_a_temperature", len(rgb) == 2 and all(max(x[:3]) - min(x[:3]) <= 14 and x[3] > 200 for x in rgb), c[:6])
            check("the_crosshair_says_none", "No prediction here" in s["hud"] and "Sat" in s["hud"] and "°F" not in s["hud"], s["hud"])
            near = (GAP[0] + .04, GAP[1] + .02); await look(pg, near, 11); c = await pg.evaluate(PAINT, list(near)); rgb = [[int(v) for v in x.split(",")] for x in c]; check("striped_close_in_too", len(rgb) == 2 and all(max(x[:3]) - min(x[:3]) <= 14 and x[3] > 200 for x in rgb), c[:6])
            # one tile's painting: stripes only inside the chart's area and, where the shoreline comes from the picture, only on its water; the bottom's light never touches them
            r = await pg.evaluate('''() => { const W = 64, v = new Float32Array(W * W).fill(NaN); for (let i = 0; i < W * 8; i++) v[i] = 60; const sea = new Uint8Array(W * W); for (let i = 0; i < W * W; i++) sea[i] = i % W < 40 ? 1 : 0; const light = new Int8Array(W * W).fill(-60);
              const go = o => { const px = SFCWater.paint({ v, W, lo: 50, hi: 70, lut: new Uint8Array(768).fill(9), light: null, sea: null, out: new Uint8ClampedArray(W * W * 4), ...o }); return (x, y) => [...px.slice((y * W + x) * 4, (y * W + x) * 4 + 4)]; };
              const gap = { x0: 4, x1: 60, y0: 0, y1: 30, at: 0, by: W }, a = go({ gap }), b = go({ gap, sea, light }), c = go({}), set = f => [...new Set(Array.from({ length: 16 }, (_, i) => f(10 + i, 20).join()))];
              return { inside: set(a), lit: set(b), land: b(50, 20), left: a(2, 20), below: a(20, 40), off: c(20, 20), number: a(20, 2) }; }''')
            check("painting_stripes_two_grays_the_light_leaves_alone", len(r["inside"]) == 2 and r["inside"] == r["lit"] and all(x.endswith(",255") for x in r["inside"]), r)
            check("painting_stripes_stay_in_the_charts_water", r["land"][3] == r["left"][3] == r["below"][3] == r["off"][3] == 0 and r["number"] == [9, 9, 9, 255], r); await look(pg, GAP)
            await pg.evaluate(f"sfcT.short.tap({GAP[0]}, {GAP[1]})"); s = await st(pg); check("a_tap_says_none", "No prediction here" in s["nums"] and "Sat" in s["nums"] and "°F" not in s["nums"].split("Wind")[0], s["nums"]); await pg.click("#readout .x")
            await look(pg, AT, 11); s = await st(pg, 500); check("no_words_where_there_is_a_map", not s["none"], s["none"]); c = await pg.evaluate(PAINT, list(AT)); check("and_no_stripes", len(c) > 2 or max(int(v) for v in c[0].split(",")[:3]) - min(int(v) for v in c[0].split(",")[:3]) > 14, c[:4])
            await look(pg, (32.9, -116.6), 10); c = await pg.evaluate(PAINT, [32.9, -116.6]); check("land_stays_land", c == ["0,0,0,0"], c[:4])
            await look(pg, GAP); await open_shelf(pg); await pg.click("#wbShelf .dayRow [data-day='']"); s = await st(pg, 700); check("gone_with_the_predicted_day", not s["none"], s["none"]); await close(ctx, "gaps", errs)

        async def names():   # the words on the stripes among the map's own names, marks and dots (the label rules)
            hits = """() => { const bx = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, hit = (a, b) => Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > 1 && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > 1;
              const L = [...document.querySelectorAll('.plc span, .sname .lbl, .borderlbl, .landicon .lmc, .landicon .lmt, .buoydot, .buoytag, .baiticon .bm, .mk, .boat, .leaflet-tooltip')].filter(e => e.getClientRects().length).map(e => [e.innerText.trim() || String(e.className), bx(e)]), n = [...document.querySelectorAll('.nopred')].map(bx);
              const r = sfcT.map.getContainer().getBoundingClientRect(), z = sfcT.map.getZoom(); sfcT.map.eachLayer(m => { if (m.sfcTap && m.getLatLng) { const q = sfcT.map.latLngToContainerPoint(m.getLatLng()); L.push(['dot ' + (m.sfcName || ''), [q.x + r.left - 4, q.y + r.top - 4, q.x + r.left + 4, q.y + r.top + 4]]); } });
              return { n: n.length, labels: L.length, over: n.flatMap(a => L.filter(b => hit(a, b[1])).map(b => b[0])) }; }"""
            big = [one(d, n, pm, (32.2, 33.6, -118.8, -117.2)) for n, d in enumerate(DAYS) for pm in (False, True)]
            for k in ("320", "390", "side"):
                ctx, pg, errs = await page(vp=SIZES[k], data=book(big)); await pg.evaluate("sfcT.ahead.set('2026-12-13', 'am')"); bad, seen, words = [], 0, 0
                for la, lo, z in ((32.9, -117.9, 9), (32.75, -117.6, 10), (32.9, -117.6, 11), (32.7, -117.45, 11), (33.0, -118.1, 10), (32.85, -118.35, 11), (32.5, -117.4, 10), (32.6, -117.35, 12), (33.3, -117.8, 11), (32.6, -117.7, 10), (32.45, -117.55, 11), (33.1, -117.5, 10)):
                    await look(pg, (la, lo), z); r = await pg.evaluate(hits); seen += r["labels"]; words += r["n"]; bad += [[la, lo, z, x] for x in r["over"]]
                check(f"names_{k}_the_words_keep_off_every_name_and_mark", not bad and seen > 20 and words >= 6, [bad[:8], len(bad), seen, words])
                await look(pg, (32.5, -117.4), 10); await pg.evaluate("sfcT.ahead.set('2026-12-14', 'am')"); await pg.wait_for_timeout(300); r = await pg.evaluate(hits); check(f"names_{k}_also_on_a_day_picked_without_a_move", not r["over"] and r["n"] > 0, r)
                if k == "390":   # a word already up stays the same word while nothing under it changed; a new map never waits for a lifted finger; one bad pass doesn't stop the next
                    same = await pg.evaluate("(() => { const a = [...document.querySelectorAll('.nopred')]; sfcT.labels.fit(); const b = [...document.querySelectorAll('.nopred')]; return a.length > 0 && a.length === b.length && a.every((e, i) => e === b[i]); })()"); check("names_the_words_dont_hop_or_redraw", same)
                    held = await pg.evaluate("(() => { const m = sfcT.map.getContainer(), e = t => new PointerEvent(t, { pointerId: 7, isPrimary: true, pointerType: 'touch', bubbles: true }); m.dispatchEvent(e('pointerdown')); sfcT.ahead.set('2026-12-13', 'pm'); const n = document.querySelectorAll('.nopred').length; dispatchEvent(e('pointerup')); return n; })()"); await pg.wait_for_timeout(400)
                    check("names_no_old_word_stays_under_a_held_finger", held == 0 and (await pg.evaluate(hits))["n"] > 0, held)
                    await pg.evaluate("(() => { const f = L.marker; L.marker = (ll, o) => { if (o && o.icon && /nopred/.test(o.icon.options.html || '')) throw new Error('made up'); return f(ll, o); }; try { sfcT.map.setView([32.6, -117.7], 10, { animate: false }); } catch (e) {} L.marker = f; })()"); await look(pg, (32.5, -117.4), 10); r = await pg.evaluate(hits); check("names_one_bad_pass_doesnt_stop_the_next", r["n"] > 0 and r["labels"] > 20, r)
                await close(ctx, f"names_{k}", errs)

        async def scale():
            ctx, pg, errs = await page(); await look(pg, AT); r = {}
            for d in DAYS:
                for q in ("am", "pm"): await pick(pg, d, q); r[d, q] = await pg.evaluate("sfcT.range")
            am, pm = [r[d, "am"] for d in DAYS], [r[d, "pm"] for d in DAYS]
            check("mornings_share_one_scale", am[0] == am[1] == am[2], am); check("afternoons_share_another", pm[0] == pm[1] == pm[2] and pm[0] != am[0], pm)
            seen = await pg.evaluate("""() => { const b = sfcT.map.getBounds(), v = []; for (const m of sfcT.ahead.A.maps) if (m.part === 'am') for (let a = b.getSouth(); a < b.getNorth(); a += .02) for (let o = b.getWest(); o < b.getEast(); o += .02) { const t = m.f(a, o); if (t != null) v.push(t); } return [Math.min(...v), Math.max(...v)]; }""")
            check("fit_to_what_is_on_screen", am[0][0] >= seen[0] - .6 and am[0][1] <= seen[1] + .6 and am[0][1] - am[0][0] > .6 * (seen[1] - seen[0]), [am[0], seen])
            await look(pg, (31.2, -118.0)); far = await pg.evaluate("sfcT.range"); check("and_again_when_the_map_moves", far != pm[0], [far, pm[0]])
            s = await st(pg); check("the_key_has_the_same_numbers", f"{far[0]:.1f}" in s["key"] and f"{far[1]:.1f}°F" in s["key"], [s["key"], far]); await close(ctx, "scale", errs)

        async def missing():
            async def row(name, data, **k): ctx, pg, errs = await page(data=data, **k); s = await open_shelf(pg); return ctx, pg, errs, s
            ctx, pg, errs, s = await row("part", book([m for m in FULL if not (m["day"] == DAYS[1] and m["part"] == "pm")])); s = await pick(pg, DAYS[1]); check("a_missing_afternoon_is_left_out", [x["t"] for x in s["parts"]] == ["Before 8 AM"], s["parts"])
            await pick(pg, DAYS[0], "pm"); s = await press(pg, f"#wbShelf [data-ahead='{DAYS[1]}']", 500); check("and_the_day_opens_on_what_it_has", s["tDay"].startswith("Sun before 8"), s["tDay"]); await close(ctx, "part", errs)
            ctx, pg, errs, s = await row("day", book([m for m in FULL if m["day"] != DAYS[1]])); check("a_missing_day_is_left_out", [x["t"] for x in s["ahead"]] == ["Sat Dec 12", "Mon Dec 14"], s["ahead"]); await close(ctx, "day", errs)
            ctx, pg, errs, s = await row("cloud", book([], why="cloud", start={"am": "2026-12-08", "pm": "2026-12-07"})); check("no_clear_reading_says_so", s["heads"][-1] == "Predicted" and "None right now" in s["shelfText"] and "No clear satellite reading since Tue Dec 8" in s["shelfText"] and not s["ahead"], s["shelfText"]); await close(ctx, "cloud", errs)
            ctx, pg, errs, s = await row("old", book(), fix=datetime.datetime(2026, 12, 16, 20, 0, tzinfo=UTC)); check("not_updated_never_blames_clouds", "None right now" in s["shelfText"] and "Not updated since Fri Dec 11" in s["shelfText"] and "clear" not in s["shelfText"] and not s["ahead"], s["shelfText"]); await close(ctx, "old", errs)
            ctx, pg, errs, s = await row("old_cloud", book([], why="cloud"), fix=datetime.datetime(2026, 12, 14, 20, 0, tzinfo=UTC)); check("an_old_cloudy_file_is_just_old", "Not updated since Fri Dec 11" in s["shelfText"] and "clear" not in s["shelfText"], s["shelfText"]); await close(ctx, "old_cloud", errs)
            ctx, pg, errs, s = await row("none", None); check("never_loaded_says_so", s["heads"][-1] == "Predicted" and "None right now" in s["shelfText"] and "load" in s["shelfText"] and not s["ahead"], s["shelfText"])
            pg.data = book(); await pg.click("#tempsDay"); await pg.wait_for_timeout(200); await open_shelf(pg, 700); s = await st(pg); check("and_opening_it_again_tries_again", len(s["ahead"]) == 3, s["shelfText"]); await close(ctx, "none", errs)
            ctx, pg, errs, s = await row("blank", book([one(DAYS[0], 0, False, gap=(0, 90, -180, 0))])); check("all_blank_never_blames_clouds_or_age", "None right now." in s["shelfText"] and "since" not in s["shelfText"] and "load" not in s["shelfText"], s["shelfText"]); await close(ctx, "blank", errs)
            ctx, pg, errs, s = await row("paused", book([], why="paused")); check("switched_off_by_us_never_blames_clouds", "None right now." in s["shelfText"] and "since" not in s["shelfText"] and "load" not in s["shelfText"] and await pg.evaluate("sfcT.ahead.old().why") == "paused", s["shelfText"]); await close(ctx, "paused", errs)
            ctx, pg, errs = await page(data=None); hold = asyncio.Event()
            async def slow(route): await hold.wait(); await route.fulfill(status=404, body='')
            await pg.route("**/data/ahead.json", slow); await pg.click("#tempsDay"); await pg.wait_for_timeout(1200); a = await pg.inner_text("#wbShelf"); hold.set(); await pg.wait_for_timeout(500); c = await pg.inner_text("#wbShelf"); check("still_loading_says_loading", "Loading" in a and "loaded" not in a and "couldn’t be loaded" in c, [a, c]); await close(ctx, "slow", errs)

        async def damaged():
            good, short = FULL[0], {**FULL[0], "t": "t16:" + base64.b64encode(b"\x60" * 100).decode()}
            bad = {"not_json": "<html>", "wrong_version": book(v=2), "short_map": book([short]), "twice_the_same": book([good, good]), "made_tomorrow": book(made="2026-12-13T12:00:00Z"), "made_in_two_hours": book(made="2026-12-11T22:15:00Z"), "seven_maps": book(FULL + [one("2026-12-11", 0, True)]), "no_such_day": book(FULL[:2], start={"am": "2026-11-31", "pm": "2026-12-10"}), "no_made": book(made="soon"), "day_before_it_was_made": book([one("2026-12-10", 0, False)]), "day_too_far": book([one("2026-12-15", 0, False)]),
                   "huge_grid": book(grid={**GRID, "nx": 5000, "ny": 5000}), "wrong_place": book(grid={**GRID, "lat0": 10}), "odd_part": book([{**good, "part": "night"}]), "wrong_code": book([{**good, "t": good["t"].replace("t16:", "i16:")}]), "empty_without_a_reason": book([]), "maps_with_a_reason_for_none": book(why="cloud"), "start_after_it_was_made": book(start={"am": "2026-12-14", "pm": None}), "not_a_map": "[]"}
            ctx, pg, errs = await page(data=None); got = {}
            for n, d in bad.items(): pg.data = d; await pg.evaluate("sfcT.ahead.load()"); got[n] = await pg.evaluate("!!sfcT.ahead.A")
            check("a_damaged_file_is_never_used", not any(got.values()), got)
            pg.data = book(held=[2, 9]); await pg.evaluate("sfcT.ahead.load()"); check("a_good_one_is", await pg.evaluate("!!sfcT.ahead.A && sfcT.ahead.A.held.join()") == "2,9")
            pg.data = book(made="2026-12-11T10:00:00Z"); await pg.evaluate("sfcT.ahead.load()"); made = await pg.evaluate("new Date(sfcT.ahead.A.made).toISOString()"); check("an_older_file_never_replaces_a_newer", made.startswith("2026-12-11T19:45"), made)
            for h in (["2", "9"], [9, 2], [0, 9], "most", [2, 9, 11]):
                pg.data = book(held=h, made="2026-12-11T20:00:00Z"); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()"); check(f"an_odd_held_is_dropped_{h}", await pg.evaluate("sfcT.ahead.A && sfcT.ahead.A.held") is None)
            hot = one(DAYS[0], 0, False, v=lambda la, lo, n, pm: 45.2 if la < 32 else 84 if la > 33.5 else 65); pg.data = book([hot]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
            v = [await pg.evaluate(rng, [la, -119, DAYS[0], "am"]) for la in (31.5, 33, 34)]; check("outside_46_to_82_is_blank", v[0] is None and v[1] is not None and v[2] is None, v)
            blank = one(DAYS[0], 0, False, gap=(0, 90, -180, 0)); pg.data = book([blank, FULL[1]]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()"); d = await pg.evaluate("sfcT.ahead.days()"); check("a_map_with_nothing_on_it_is_left_out", d == [{"day": DAYS[0], "part": "pm"}], d)
            pg.data = json.dumps(book()).replace('"x1":', '"__proto__": {"am": {"day": "2026-12-11", "f": 62}}, "x3": {"am": {"day": "2026-12-11", "f": "71.0"}}, "x1":'); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
            v = await pg.evaluate("[!!sfcT.ahead.A, ({}).am === undefined, sfcT.ahead.spot('x3', 'am'), sfcT.ahead.spot('x1', 'toString'), sfcT.ahead.spot('toString', 'am')]"); check("odd_spots_do_no_harm_and_words_are_not_numbers", v == [True, True, None, None, None], v)
            await close(ctx, "damaged", errs)

        async def ranges():
            ctx, pg, errs = await page()
            # rounding outward alone would make day 2 (70.0 to 72.0) look surer than day 1 (70.1 to 72.1)
            flat = lambda x: (lambda la, lo, n, pm: x); w1 = flat(1.0)
            pg.data = book([one(DAYS[0], 0, False, None, flat(70.12), w1), one(DAYS[1], 1, False, None, flat(70.92), flat(.9)), one(DAYS[1], 1, True, None, flat(75.88), flat(.9))]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
            v = [await pg.evaluate(rng, [*AT, d, q]) for d, q in ((DAYS[0], "am"), (DAYS[1], "am"), (DAYS[1], "pm"))]
            check("a_later_range_is_never_narrower", v == [{"lo": 69, "hi": 71.5}, {"lo": 69.5, "hi": 72}, {"lo": 74.5, "hi": 77}], v)
            # a day left out, or no morning that day, doesn't hide an earlier wider one
            hole = dict(gap=(32.8, 33.1, -117.9, -117.6)); pg.data = book([one(DAYS[0], 0, False, None, flat(65), flat(3)), one(DAYS[0], 0, True, None, flat(68), flat(4)), one(DAYS[1], 1, False, hole["gap"], flat(65), flat(3)), one(DAYS[1], 1, True, hole["gap"], flat(68), flat(4)), one(DAYS[2], 2, False, None, flat(65), flat(1)), one(DAYS[2], 2, True, None, flat(68), flat(1))]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
            v = [await pg.evaluate(rng, [*AT, d, q]) for d, q in ((DAYS[1], "am"), (DAYS[0], "am"), (DAYS[0], "pm"), (DAYS[2], "am"), (DAYS[2], "pm"))]; far = [x and x["hi"] - x["lo"] for x in v]; check("a_blank_day_between_hides_nothing", far[0] is None and far[1] >= 6 and far[2] >= 8 and far[3:] == far[1:3], v)
            pg.data = book([one(DAYS[0], 0, False, None, flat(65), flat(3)), one(DAYS[1], 1, True, None, flat(68), flat(1))]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()"); v = await pg.evaluate(rng, [*AT, DAYS[1], "pm"]); check("an_afternoon_is_held_to_the_mornings_before_it", v and v["hi"] - v["lo"] == 6, v)
            pg.data = book([one(DAYS[0], 0, False, None, flat(70.12), w1), one(DAYS[1], 1, False, None, flat(70.92), flat(.9)), one(DAYS[1], 1, True, None, flat(75.88), flat(.9))]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
            keep = pg.data; pg.data = book([one(DAYS[0], 0, False, None, flat(65), flat(3)), one(DAYS[1], 1, False, None, flat(65), flat(1))]); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()"); s = await pick(pg, DAYS[1], "am"); check("the_strip_is_no_surer_than_the_places", "±3°F" in s["note"], s["note"]); pg.data = keep; await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
            check("no_range_for_a_day_not_in_it", await pg.evaluate(rng, [*AT, DAYS[2], "am"]) is None and await pg.evaluate(rng, [*AT, DAYS[0], "pm"]) is None and await pg.evaluate(rng, [40, -130, DAYS[0], "am"]) is None)
            check("a_spots_start_or_nothing", await pg.evaluate("[sfcT.ahead.spot('x1', 'am'), sfcT.ahead.spot('x2', 'am'), sfcT.ahead.spot('x1', 'noon')]") == [{"day": "2026-12-11", "f": 62.4}, None, None])
            await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 16, 0, 30, tzinfo=UTC)); check("nothing_once_its_hours_have_passed", await pg.evaluate(rng, [*AT, DAYS[0], "am"]) is None and (await pg.evaluate(rng, [*AT, DAYS[1], "am"])) == {"lo": 69.5, "hi": 72}); await close(ctx, "ranges", errs)
            # a spot whose own reading is too old, or missing, has no prediction on the map either; its last reading is still there to name
            ctx, pg, errs = await page(data=None); id_, la, lo = await pg.evaluate("sfcT.ahead.place()"); at = [la, lo, DAYS[0]]
            for n, sp, want in (("two_days_old_still_counts", {"am": {"day": "2026-12-09", "f": 61}, "pm": {"day": "2026-12-09", "f": 63}}, [True, True]), ("three_days_old_is_blank", {"am": {"day": "2026-12-08", "f": 61}, "pm": {"day": "2026-12-09", "f": 63}}, [False, True]), ("none_at_all_is_blank", {"am": {"day": "2026-12-11", "f": 61}}, [True, False])):
                pg.data = book([one(d, n_, q, None) for n_, d in enumerate(DAYS) for q in (False, True)], spots={id_: sp}, made="2026-12-11T20:05:00Z"); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()")
                v = [await pg.evaluate(rng, [*at, q]) is not None for q in ("am", "pm")]; near = await pg.evaluate(rng, [la - .2, lo - .2, DAYS[0], "am"]); check(n, v == want and near is not None, [v, near]); d = await pg.evaluate("i => sfcT.ahead.spot(i, 'am')", id_); check(f"{n}_and_its_day_can_be_named", d == sp["am"], d)
            pg.data = book([one(d, n_, False, None) for n_, d in enumerate(DAYS)], made="2026-12-11T08:30:00Z", start={"am": "2026-12-10", "pm": None}, spots={id_: {"am": {"day": "2026-12-08", "f": 61}}, "x9": {"am": {"day": "2026-13-45", "f": 61}}}); await pg.evaluate("sfcT.ahead.reset()"); await pg.evaluate("sfcT.ahead.load()"); check("made_after_midnight_counts_as_the_evening_before", await pg.evaluate(rng, [*at, "am"]) is not None); await close(ctx, "stale", errs)

        async def passing():
            today = [one("2026-12-11", 0, q, None) for q in (False, True)] + FULL[:2]
            ctx, pg, errs = await page(data=book(today, made="2026-12-11T00:45:00Z", start={"am": "2026-12-10", "pm": "2026-12-10"})); s = await pick(pg, "2026-12-11"); check("this_mornings_is_gone_by_noon", [x["t"] for x in s["parts"]] == ["Noon to 4 PM"] and s["tDay"].startswith("Fri noon–4"), [s["parts"], s["tDay"]])
            await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 11, 23, 59, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg); check("kept_to_the_end_of_its_hours", s["tDay"].startswith("Fri noon–4"), s["tDay"])
            await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 0, 0, 5, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg); check("then_the_latest_map_and_it_says_so", s["tDay"].startswith("Best guess Dec 9") and not s["note"] and [x["t"] for x in s["ahead"]] == ["Sat Dec 12"] and "passed" in s["toast"], [s["tDay"], s["days"], s["toast"]]); await close(ctx, "passing", errs)
            ctx, pg, errs = await page(state={"cur": "now"}, data=book(today, made="2026-12-11T00:45:00Z", start={"am": "2026-12-10", "pm": "2026-12-10"})); s = await pick(pg, "2026-12-11", "pm"); check("noon_to_4_at_noon_keeps_the_currents_at_now", s["cDay"].startswith("Now") and not s["dif"], [s["cDay"], s["dif"]]); await close(ctx, "now", errs)

        async def offline():
            ctx, pg, errs = await page(); await pg.wait_for_timeout(300); pg.data = None; await start(pg); s = await open_shelf(pg); check("the_last_good_file_is_kept", len(s["ahead"]) == 3, s["shelfText"])
            pg.data = "<html>"; await start(pg); s = await open_shelf(pg); check("and_a_damaged_one_never_replaces_it", len(s["ahead"]) == 3, s["shelfText"])
            await pg.route("**/data/ahead.json", lambda r: r.abort()); await start(pg); s = await pick(pg, DAYS[1], "am"); check("with_no_signal_too", s["note"].startswith("Predicted, Sun before 8 AM") and s["stamp"].startswith("Predicted from Fri Dec 11"), [s["note"], s["stamp"]])
            await pg.evaluate("sfcT.ahead.on({ url: 'data/moved.json' })"); await start(pg, False); await pg.evaluate("sfcT.ahead.on({ url: 'data/moved.json', map: true })"); s = await open_shelf(pg); check("and_from_a_new_address", len(s["ahead"]) == 3, s["shelfText"]); await close(ctx, "offline", errs)
            # the iPhone app has no such cache: it keeps a file of its own
            ctx, pg, errs = await page(data=None, on=False); await pg.add_init_script("window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios', nativePromise: async (p, m, o) => { if (p !== 'Filesystem') return {}; const k = 'fs:' + o.path; if (m === 'writeFile') { localStorage.setItem(k, o.data); return {}; } if (m === 'readFile') { const v = localStorage.getItem(k); if (v == null) throw new Error('none'); return { data: v }; } return { files: [] }; } }; Object.defineProperty(window, 'caches', { get() { throw new Error('no caches here'); } });")
            url = "https://scb-api.socalbight.workers.dev/ahead"; up = {"on": True}
            async def far(route): await (route.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(book())) if up["on"] else route.abort())
            await pg.route(url, far); await start(pg, False); await pg.evaluate("u => sfcT.ahead.on({ url: u, map: true })", url); s = await open_shelf(pg); check("the_iphone_app_loads_it", len(s["ahead"]) == 3, s["shelfText"])
            up["on"] = False; await start(pg, False); await pg.evaluate("u => sfcT.ahead.on({ url: u, map: true })", url); s = await open_shelf(pg); check("and_keeps_it_without_a_signal", len(s["ahead"]) == 3, s["shelfText"]); await close(ctx, "native", errs)

        async def renewed():
            ctx, pg, errs = await page(); await pick(pg, DAYS[1], "am"); a = await pg.evaluate("sfcT.temp(32.95, -117.75)")
            pg.data = book([one(d, n, q, v=lambda *z: value(*z) + 2) for n, d in enumerate(DAYS) for q in (False, True)], made="2026-12-11T20:05:00Z"); await pg.evaluate("sfcT.ahead.load()"); s = await st(pg); c = await pg.evaluate("sfcT.temp(32.95, -117.75)")
            check("a_newer_file_updates_the_map_in_place", s["tDay"].startswith("Sun before 8") and abs(c - a - 2) < .1, [s["tDay"], a, c])
            pg.data = book(FULL[:2], made="2026-12-11T20:10:00Z"); await pg.evaluate("sfcT.ahead.load()"); s = await st(pg); check("and_leaves_a_day_that_is_no_longer_in_it", s["tDay"].startswith("Best guess") and not s["note"], [s["tDay"], s["note"]]); await close(ctx, "renewed", errs)
            # an open panel, under More, follows the map: a newer file, then its hours passing
            ctx, pg, errs = await page(); await pick(pg, DAYS[0], "am"); await pg.evaluate("sfcT.short.tap(32.95, -117.75)"); await pg.wait_for_timeout(300); await pg.click("#rdMore"); await pg.wait_for_timeout(300); a = await pg.inner_text("#rdWater")
            pg.data = book([one(d, n, q, v=lambda *z: value(*z) + 3) for n, d in enumerate(DAYS) for q in (False, True)], made="2026-12-11T20:05:00Z"); await pg.evaluate("sfcT.ahead.load()"); await pg.wait_for_timeout(300); c = await pg.inner_text("#rdWater"); say = await pg.evaluate(rng, [*AT, DAYS[0], "am"]); check("more_follows_a_newer_file", c != a and f"{say['lo']:g} to {say['hi']:g}°F" in c and await pg.evaluate("!document.querySelector('#readout').classList.contains('brief')"), [a, c, say])
            await pg.focus("#rdMore"); pg.data = book([one(d, n, q) for n, d in enumerate(DAYS) for q in (False, True)], made="2026-12-11T20:10:00Z"); await pg.evaluate("sfcT.ahead.load()"); await pg.wait_for_timeout(300); check("and_the_keyboard_keeps_its_place", await pg.evaluate("document.activeElement.id") == "rdMore", await pg.evaluate("document.activeElement.id || document.activeElement.tagName"))
            await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 16, 0, 5, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); await pg.wait_for_timeout(300); c = await pg.inner_text("#rdWater"); check("and_the_hours_passing", "estimate" not in c and "to" not in c.split("°F")[0] and "Sat" not in c, c); await close(ctx, "more", errs)
            ctx, pg, errs = await page(); await pick(pg, DAYS[1], "pm"); await pg.click("#aheadNote button"); await pg.wait_for_timeout(200); pg.data = book(FULL, made="2026-12-11T20:05:00Z"); await pg.evaluate("sfcT.ahead.load()"); s = await st(pg); check("how_sure_stays_open_with_the_new_time", "12:05 PM" in s["sure"] and await pg.evaluate("document.querySelector('#sureCard').contains(document.activeElement)"), s["sure"]); await close(ctx, "sure_new", errs)
            ctx, pg, errs = await page(state={"cur": "now"}); await pick(pg, DAYS[0], "am"); await pg.evaluate("sfcT.ahead.cur('2026-12-13', 14)"); await pg.clock.set_fixed_time(datetime.datetime(2026, 12, 12, 16, 0, 5, tzinfo=UTC)); await pg.evaluate("sfcT.layers.tick()"); s = await st(pg); check("hours_passing_leaves_another_days_currents", s["tDay"].startswith("Best guess") and s["cDay"].startswith("Sun 2 PM"), [s["tDay"], s["cDay"]]); await close(ctx, "cur_other", errs)
            # a new chart build leaves the predicted map where it was
            ctx, pg, errs = await page(state={"cur": "now"}); await pick(pg, DAYS[1], "pm"); a = await pg.evaluate("sfcT.temp(32.95, -117.75)")
            async def newer(route): r = await route.fetch(); j = await r.json(); j["built"] = "2026-12-11T20:14:00Z"; await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
            await pg.route("**/data/app.json", newer); f = await pg.evaluate("sfcT.ahead.refresh()"); s = await st(pg, 600); check("a_new_chart_keeps_the_predicted_day", f["fresh"] and s["tDay"].startswith("Sun noon–4") and s["note"].startswith("Predicted surface, Sun") and not s["dif"] and abs(await pg.evaluate("sfcT.temp(32.95, -117.75)") - a) < .01, [f, s["tDay"], s["dif"]])
            await open_shelf(pg); await pg.click("#wbShelf .dayRow [data-day='']"); s = await st(pg); check("and_latest_is_the_new_chart", s["tDay"].startswith("Best guess") and not s["note"], s["tDay"]); await close(ctx, "chart", errs)
            # one that can't be drawn: today's chart stays under the predicted map, which stays on
            ctx, pg, errs = await page(state={"cur": "now"}); await pick(pg, DAYS[1], "pm"); a = await pg.evaluate("[sfcT.temp(32.95, -117.75), sfcT.D.built]")
            async def torn(route): r = await route.fetch(); j = await r.json(); j["built"] = "2026-12-11T20:14:00Z"; j["contFm"] = [{"label": 50, "lines": None}]; await route.fulfill(status=200, content_type='application/json', body=json.dumps(j))
            await pg.route("**/data/app.json", torn); f = await pg.evaluate("sfcT.ahead.refresh()"); s = await st(pg, 600); b = await pg.evaluate("[sfcT.temp(32.95, -117.75), sfcT.D.built]")
            check("a_chart_that_cannot_be_drawn_leaves_the_predicted_day", not (f or {}).get("fresh") and s["tDay"].startswith("Sun noon–4") and s["note"].startswith("Predicted surface, Sun") and b[1] == a[1] and abs(b[0] - a[0]) < .01, [f, s["tDay"], a, b]); await ctx.close()

        async def going():
            ctx, pg, errs = await page(state={"cur": "now"}); await pick(pg, DAYS[1], "am"); await pg.evaluate("sfcT.ahead.nav(32.95, -117.75)"); s = await st(pg, 600); check("go_to_shows_todays_map", "redict" not in s["stamp"] and not s["note"] and await pg.evaluate("sfcT.ahead.on_screen()") is None, [s["stamp"], s["note"]])
            await pg.click("#navFull"); s = await pick(pg, DAYS[1], "am"); check("the_full_map_can_still_show_a_predicted_day", s["note"].startswith("Predicted, Sun"), s["note"]); await pg.click("#tempsDay"); await pg.click("#navBack"); s = await st(pg, 500); check("and_the_panel_brings_todays_back", "redict" not in s["stamp"] and await pg.evaluate("sfcT.ahead.on_screen()") is None and s["cDay"].startswith("Now") or not s["cDay"], [s["stamp"], s["cDay"]])
            await pg.evaluate("sfcT.ahead.nav(32.95, -117.75)"); await pg.wait_for_timeout(300); got = await pg.evaluate("sfcT.ahead.set('2026-12-13', 'am')"); check("none_can_be_picked_under_the_panel", got is False and await pg.evaluate("sfcT.ahead.on_screen()") is None, got)
            if not await pg.evaluate("document.querySelector('#navDash').hidden"): await pg.click("#navDashBtn"); await pg.evaluate("sfcT.layers.apply()"); await pg.wait_for_timeout(300)
            if await pg.evaluate("document.querySelector('#tempsDay').getClientRects().length > 0"): s = await open_shelf(pg); check("and_the_row_says_where_they_are", not s["ahead"] and "Full map" in s["shelfText"], s["shelfText"])
            else: check("the_temps_button_shows_with_the_dash_folded", False, await pg.evaluate("document.querySelector('#lowLeft').className"))
            await pg.click("#navEnd"); await pg.wait_for_timeout(700); await pg.click("#navAskDo"); s = await st(pg); check("an_open_row_has_its_days_once_go_to_ends", s["shelf"] and len(s["ahead"]) == 3 and "Full map" not in s["shelfText"], s["shelfText"])
            await close(ctx, "going", errs)

        async def together():
            ctx, pg, errs = await page(state={"cur": "now"}); s = await pick(pg, DAYS[1], "pm"); check("the_currents_move_to_the_same_day", s["cDay"].startswith("Sun 2 PM") and not s["dif"], [s["cDay"], s["dif"]]); check("both_are_named", "Predicted surface, Sun noon–4 PM" in s["notes"] and "Current forecast, Sun 2 PM" in s["notes"] and s["notes"].index("Predicted") < s["notes"].index("Current"), s["notes"])
            await pick(pg, DAYS[0], "am"); s = await st(pg); check("a_morning_brings_a_morning_hour", s["cDay"].startswith("Sat 5 AM"), s["cDay"])
            await pg.click("#curDay"); await until(pg, "!/Loading/.test(document.querySelector('#wbShelf').innerText)"); await pg.click("#wbShelf .fu button:has-text('Mon')"); s = await st(pg, 600); check("and_the_other_way", s["tDay"].startswith("Mon") and not s["dif"] and s["cDay"].startswith("Mon"), [s["tDay"], s["cDay"], s["dif"]])
            await pg.click("#wbShelf .days button:has-text('Now')"); s = await st(pg, 600); check("now_brings_back_the_latest", s["tDay"].startswith("Best guess") and s["cDay"].startswith("Now"), [s["tDay"], s["cDay"]]); await close(ctx, "together", errs)
            ctx, pg, errs = await page(); await pick(pg, DAYS[1], "pm"); await pg.click("#btnCur"); s = await st(pg, 700); check("currents_turned_on_join_the_day", s["cDay"].startswith("Sun 2 PM") and not s["dif"], [s["cDay"], s["dif"]]); await close(ctx, "join", errs)
            ctx, pg, errs = await page(state={"mode": "gray", "cur": "now"}); await pg.click("#curDay"); await until(pg, "!/Loading/.test(document.querySelector('#wbShelf').innerText)"); await pg.click("#wbShelf .fu button:has-text('Sun')"); await pg.wait_for_timeout(300); await pg.click("#btnTemps"); s = await st(pg, 700); check("temps_turned_on_join_the_day", s["tDay"].startswith("Sun noon–4") and not s["dif"], [s["tDay"], s["cDay"], s["dif"]]); await close(ctx, "join2", errs)

        async def hours():   # the slider over a day's hours moves both maps (spec: "Current forecast, hour by hour"): the morning map before 10 AM, the afternoon one from 10 AM, each named by its own hours
            async def cur_shelf(pg):
                if await pg.evaluate("document.querySelector('#wbShelf').hidden || document.querySelector('#wbShelf').dataset.of !== 'cur'"): await pg.click("#curDay")
                await until(pg, "!/Loading/.test(document.querySelector('#wbShelf').innerText)")
            async def ready(day=None, **k):
                ctx, pg, errs = await page(**{"state": {"cur": "now"}, **k}); await pg.evaluate("sfcT.hourBars.on(true)"); await cur_shelf(pg)
                if day: await pg.click(f"#wbShelf .fu button:has-text('{day}')"); await pg.wait_for_timeout(400)
                return ctx, pg, errs
            slide = "h => { const e = document.querySelector('#hrSlide'); e.value = h; e.dispatchEvent(new Event('input', { bubbles: true })); }"
            both = "() => [sfcT.ahead.on_screen(), document.querySelector('#tempsDay').innerText.replace(/\\s+/g, ' ').trim(), document.querySelector('#curDay').innerText.replace(/\\s+/g, ' ').trim()]"
            ctx, pg, errs = await ready("Sun"); got = []
            for h in range(24): await pg.evaluate(slide, h); got.append(await pg.evaluate(both))
            name = lambda h: f"{h % 12 or 12} {'AM' if h < 12 else 'PM'}"
            check("hours_each_brings_its_map", all(g[0] == ["2026-12-13", "am" if h < 10 else "pm"] and g[1].startswith("Sun before 8" if h < 10 else "Sun noon–4") and g[2].startswith(f"Sun {name(h)}") for h, g in enumerate(got)), got)
            await pg.evaluate(slide, 9); await pg.click("#wbShelf [data-hr='1']"); a = await st(pg); await pg.click("#wbShelf [data-hr='-1']"); b = await st(pg)
            check("hours_the_steps_cross_over_and_back", a["tDay"].startswith("Sun noon–4") and "Sun 10 AM" in a["cDay"] and b["tDay"].startswith("Sun before 8") and "Sun 9 AM" in b["cDay"], [a["tDay"], a["cDay"], b["tDay"], b["cDay"]])
            await pg.focus("#hrSlide"); await pg.keyboard.press("ArrowRight"); s = await st(pg); check("hours_from_the_keyboard_and_it_keeps_its_place", s["tDay"].startswith("Sun noon–4") and await pg.evaluate("document.activeElement.id") == "hrSlide", s["tDay"])
            await pg.evaluate(slide, 21); s = await st(pg); check("hours_the_map_says_its_own_never_the_sliders", s["note"].startswith("Predicted surface, Sun noon–4 PM") and "9 PM" not in s["note"].split("Current")[0] and "Current forecast, Sun 9 PM" in s["notes"] and s["stamp"] == "Predicted from Thu Dec 10" and not s["dif"], [s["notes"], s["stamp"], s["dif"]])
            await pg.wait_for_timeout(700); n = await pg.evaluate("([f, hs]) => { const g = SFCWater.paint; let n = 0; SFCWater.paint = o => (n++, g(o)); for (const h of hs) (eval(f))(h); const same = n; (eval(f))(5); SFCWater.paint = g; return [same, n - same]; }", [slide, list(range(11, 21))]); check("hours_the_same_map_isnt_painted_again", n[0] == 0 and n[1] > 0, n)
            await pg.evaluate(slide, 16); await pg.click("#tempsDay"); await until(pg, "!/Loading/.test(document.querySelector('#wbShelf').innerText)"); await pg.click("#wbShelf [data-ahead='2026-12-12']"); s = await st(pg); check("hours_another_day_from_temps_keeps_the_hour", s["tDay"].startswith("Sat noon–4") and "Sat 4 PM" in s["cDay"], [s["tDay"], s["cDay"]])
            await pg.click("#wbShelf [data-part=am]"); s = await st(pg); check("hours_the_other_time_of_day_moves_it", s["tDay"].startswith("Sat before 8") and "Sat 5 AM" in s["cDay"], [s["tDay"], s["cDay"]]); await close(ctx, "hours", errs)
            ctx, pg, errs = await ready("Sun", data=book([m for m in FULL if not (m["day"] == DAYS[1] and m["part"] == "pm")])); await pg.evaluate(slide, 5); await pg.evaluate(slide, 15); s = await st(pg)
            check("hours_a_missing_afternoon_leaves_the_morning_map_under_its_own_name", s["tDay"].startswith("Sun before 8") and "Predicted, Sun before 8 AM" in s["notes"] and "Sun 3 PM" in s["cDay"], [s["tDay"], s["notes"], s["cDay"]]); await close(ctx, "hours_part", errs)
            ctx, pg, errs = await ready("Sun", data=book([m for m in FULL if m["day"] != DAYS[1]])); await pg.evaluate(slide, 5); await pg.evaluate(slide, 15); s = await st(pg); check("hours_a_day_with_no_maps_never_borrows_anothers", await pg.evaluate("sfcT.ahead.on_screen()") is None and s["tDay"].startswith("Best guess") and s["dif"], [s["tDay"], s["dif"]]); await close(ctx, "hours_none", errs)
            ctx, pg, errs = await ready(data=book([one("2026-12-11", 0, True)] + FULL[:4])); before = await st(pg); await pg.evaluate(slide, 15); a = await st(pg); await pg.evaluate(slide, 12); b = await st(pg, 600)
            check("hours_later_today_and_back_to_now", a["tDay"].startswith("Fri noon–4") and "3 PM" in a["cDay"] and b["tDay"] == before["tDay"] and b["stamp"] == before["stamp"] and b["cDay"].startswith("Now") and not b["note"], [a["tDay"], a["cDay"], b["tDay"], b["stamp"], b["note"]]); await close(ctx, "hours_today", errs)
            ctx, pg, errs = await ready("Sun", state={"mode": "gray", "cur": "now"}); await pg.evaluate(slide, 5); s = await st(pg); check("hours_temperatures_that_are_off_stay_off", await pg.evaluate("sfcT.ahead.on_screen()") is None and not s["note"] and not s["tDay"], [s["note"], s["tDay"]]); await close(ctx, "hours_off", errs)
            ctx, pg, errs = await ready("Sun", state={"mode": "temps", "ov": "chl", "cur": "now"}); await pg.evaluate(slide, 5); s = await st(pg); check("hours_water_color_isnt_moved", await pg.evaluate("sfcT.ahead.on_screen()") is None and not s["note"], s["note"]); await close(ctx, "hours_color", errs)
            ctx, pg, errs = await ready("Sun"); await pg.evaluate(slide, 5); await pg.evaluate("sfcT.ahead.nav(32.95, -117.75)"); await pg.wait_for_timeout(500); await pg.evaluate("sfcT.ahead.cur('2026-12-13', 5)"); await pg.evaluate("([f]) => { if (document.querySelector('#hrSlide')) (eval(f))(15); }", [slide]); check("hours_none_under_go_tos_panel", await pg.evaluate("sfcT.ahead.on_screen()") is None); await close(ctx, "hours_nav", errs)
            ctx, pg, errs = await ready("Sun", on=False); await pg.evaluate(slide, 5); await pg.evaluate(slide, 15); s = await st(pg); check("hours_nothing_moves_while_predictions_are_off", s["tDay"].startswith("Best guess") and "redict" not in s["notes"] and "Sun 3 PM" in s["cDay"], [s["tDay"], s["notes"]]); await close(ctx, "hours_shipped", errs)

        async def folded():   # the Forecast button that folds the day buttons away (map bars, 0.36.81) names a predicted map's time, and its Now brings today's back
            fc = "[document.querySelector('#btnFc').innerText.replace(/\\s+/g, ' ').trim(), document.querySelector('#btnFc').getAttribute('aria-label'), !document.querySelector('#fcNow').hidden]"
            for k in ("320", "390"):
                ctx, pg, errs = await page(vp=SIZES[k]); await pick(pg, DAYS[1], "pm"); await pg.click("#btnFc"); s = await st(pg); b = await pg.evaluate(fc)
                check(f"folded_{k}_the_button_says_the_predicted_time", "Sun" in b[0] and "noon–4" in b[0] and "Now" not in b[0] and b[2] and "Sun" in b[1] and "forecast" in b[1] and "shows now" not in b[1], b)
                w = await pg.evaluate("[...document.querySelectorAll('#btnFc b, #btnFc span')].every(e => e.scrollWidth <= e.clientWidth + 1 || getComputedStyle(e).display === 'inline') && document.querySelector('#btnFc').scrollWidth <= document.querySelector('#btnFc').clientWidth + 1"); check(f"folded_{k}_and_it_fits", w and not s["over"] and not clashes(s), [w, clashes(s)])
                await pg.click("#fcNow"); s = await st(pg, 600); b = await pg.evaluate(fc); check(f"folded_{k}_now_brings_todays_map", await pg.evaluate("sfcT.ahead.on_screen()") is None and "redict" not in s["stamp"] and not s["note"] and "Sun" not in b[0], [s["stamp"], b]); await close(ctx, f"folded_{k}", errs)
            ctx, pg, errs = await page(state={"cur": "now"}); await pick(pg, DAYS[1], "am"); await pg.click("#btnFc"); b = await pg.evaluate(fc); check("folded_with_currents_it_gives_their_hour", "Sun" in b[0] and "5 AM" in b[0], b)
            await pg.click("#fcNow"); s = await st(pg, 600); check("folded_now_brings_both_back", await pg.evaluate("sfcT.ahead.on_screen()") is None and s["note"] == "" and "forecast" not in s["notes"], s["notes"]); await close(ctx, "folded_cur", errs)
            ctx, pg, errs = await page(state={"cur": "now"}, fix=datetime.datetime(2026, 12, 12, 21, 0, tzinfo=UTC)); await pick(pg, DAYS[0], "pm"); await pg.click("#btnFc"); b = await pg.evaluate(fc); check("folded_a_prediction_for_these_hours_is_still_named", "Sat" in b[0] and "noon–4" in b[0] and b[2], b); await close(ctx, "folded_now", errs)
            ctx, pg, errs = await page(); await pick(pg, DAYS[1], "am"); await pg.click("#btnFc"); await pg.click("#aheadNote button"); await pg.wait_for_timeout(200); await pg.focus("#btnFc"); await pg.keyboard.press("Enter"); s = await st(pg); check("folded_opening_forecast_closes_how_sure", not s["sure"], s["sure"]); await close(ctx, "folded_sure", errs)

        async def sure():
            ctx, pg, errs = await page(data=book(held=[2, 9])); await pick(pg, DAYS[1], "pm"); s = await press(pg, "#aheadNote button")
            check("how_sure_opens", "How sure?" in s["sure"] and not s["shelf"] and await pg.evaluate("document.querySelector('#aheadNote button').getAttribute('aria-expanded')") == "true", s["sure"])
            for w in ("estimate", "Fri, Dec 11, 11:45 AM", "Thu Dec 10", "at least 2 times in 9", "breaks", "gauge", "±1.5 to 2°F", "No prediction"): check(f"how_sure_says_{w}", w in s["sure"], s["sure"])
            check("how_sure_never_gives_a_verdict", not [w for w in (" go ", "no-go", "safe") if w in f' {s["sure"].lower()} '], s["sure"]); await pg.keyboard.press("Escape"); s = await st(pg); check("escape_closes_it", not s["sure"] and await pg.evaluate("document.activeElement === document.querySelector('#aheadNote button')"))
            await pick(pg, DAYS[1], "am"); s = await press(pg, "#aheadNote button"); check("a_morning_says_nothing_of_the_afternoon_surface", "gauge" not in s["sure"] and "Fri Dec 11" in s["sure"], s["sure"]); await pg.click("#sureCard .opx"); s = await st(pg); check("its_button_closes_it", not s["sure"])
            await press(pg, "#aheadNote button"); await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); s = await st(pg); check("a_tap_on_the_map_only_closes_it", not s["sure"] and not s["read"], s["sure"]); await open_shelf(pg); await pg.click("#wbShelf .dayRow [data-day='']"); s = await st(pg); check("nothing_left_behind", not s["sure"] and not s["note"]); await close(ctx, "sure", errs)
            ctx, pg, errs = await page(); await pick(pg, DAYS[1], "am"); s = await press(pg, "#aheadNote button"); check("no_count_unless_the_file_has_one", "times in" not in s["sure"] and "sually" not in s["sure"] and "How sure?" in s["sure"], s["sure"]); await close(ctx, "sure2", errs)

        async def sizes(k):
            vp = SIZES[k]; ctx, pg, errs = await page(vp, state={"cur": "now", "cross": True}, data=book(held=[2, 9])); await look(pg, AT)
            await open_shelf(pg)
            check(f"{k}_more_days_are_signaled", await pg.evaluate(SWIPE))
            s = await pick(pg, DAYS[1], "pm"); await pg.screenshot(path=f"{OUT}/{k}-shelf.png")
            order = await pg.evaluate("""() => {
                const days = document.querySelector('#wbShelf .days.fu'), heading = days.previousElementSibling;
                return [heading.textContent, heading.getBoundingClientRect().bottom, days.getBoundingClientRect().top];
            }""")
            check(f"{k}_days_below_their_heading", order[0] == "Predicted" and order[1] <= order[2], order)
            check(f"{k}_shelf_fits", not clashes(s) and not s["cut"] and not s["over"] and len(s["ahead"]) == 3 and len(s["parts"]) == 2, [clashes(s), s["cut"], s["over"]])
            on = await pg.evaluate(ONTOP); check(f"{k}_no_button_under_another", not on, on)
            if k == "320":
                # A late crosshair reading can add two lines after the shelf opens.
                await pg.evaluate("() => { const h = document.querySelector('#hud'); h.style.minHeight = (h.offsetHeight + 30) + 'px'; }")
                await pg.wait_for_timeout(350)
                on = await pg.evaluate(ONTOP)
                check("320_late_reading_keeps_play_clear", await pg.locator("#wbShelf .dayPlay").is_visible() and not on, on)
                await pg.evaluate("document.querySelector('#hud').style.removeProperty('min-height')")
                await pg.wait_for_timeout(350)
            check(f"{k}_every_button_48", all(x["b"][3] - x["b"][1] >= 48 and x["b"][2] - x["b"][0] >= 48 for x in s["days"] + s["parts"]), s["parts"])
            await pg.keyboard.press("Escape"); s = await st(pg, 400); await pg.screenshot(path=f"{OUT}/{k}-map.png"); check(f"{k}_map_fits", not clashes(s) and not s["cut"] and not s["shelf"] and "±1.5 to 2°F" in s["note"], [clashes(s), s["cut"], s["note"]])
            tap = await pg.evaluate("(() => { const r = document.querySelector('#aheadNote u').getBoundingClientRect(), a = [];  for (let y = r.top - 30; y < r.bottom + 40; y++) { const e = document.elementFromPoint((r.left + r.right) / 2, y); if (e && e.closest('#aheadNote button')) a.push(y); } return a.length; })()"); check(f"{k}_the_miss_is_easy_to_tap", tap >= 43, tap)
            await pg.click("#aheadNote button"); s = await st(pg); await pg.screenshot(path=f"{OUT}/{k}-sure.png"); check(f"{k}_how_sure_fits", s["sureBox"] and not clashes(s) and not s["cut"], [clashes(s), s["cut"], s["sureBox"]]); await pg.keyboard.press("Escape")
            await look(pg, GAP); s = await st(pg); await pg.screenshot(path=f"{OUT}/{k}-gap.png"); check(f"{k}_gap_fits", not clashes(s) and not s["cut"], [clashes(s), s["cut"]])
            await pg.evaluate("sfcT.short.tap(32.95, -117.75)"); s = await st(pg); await pg.screenshot(path=f"{OUT}/{k}-tap.png"); check(f"{k}_tap_fits", not s["cut"] and not s["over"] and "°F" in s["nums"], [s["cut"], s["nums"]]); await close(ctx, k, errs)

        async def hour_sizes(k):   # the slider's shelf with both predictions named above it
            ctx, pg, errs = await page(SIZES[k], state={"cur": "now", "cross": True}, data=book(held=[2, 9])); await look(pg, AT); await pg.evaluate("sfcT.hourBars.on(true)"); await pick(pg, DAYS[1], "pm"); await pg.keyboard.press("Escape"); await pg.click("#curDay"); await until(pg, "!/Loading/.test(document.querySelector('#wbShelf').innerText)"); s = await st(pg, 500); await pg.screenshot(path=f"{OUT}/{k}-hours.png")
            check(f"{k}_hours_fit", s["shelf"] and not clashes(s) and not s["cut"] and not s["over"] and "Predicted surface" in s["note"], [clashes(s), s["cut"], s["over"], s["note"]])
            on = await pg.evaluate(ONTOP); check(f"{k}_hours_no_button_under_another", not on, on)
            low = await pg.evaluate(CONTRAST); check(f"{k}_hours_readable", not low, low); await close(ctx, f"hours_{k}", errs)

        async def looks(k):
            ctx, pg, errs = await page(state={**LOOKS[k], "cur": "now", "cross": True}, data=book(held=[2, 9])); await look(pg, GAP); await pick(pg, DAYS[1], "pm"); await pg.screenshot(path=f"{OUT}/look-{k}.png"); low = await pg.evaluate(CONTRAST); check(f"{k}_readable", not low, low)
            await pg.click("#aheadNote button"); await pg.wait_for_timeout(300); await pg.screenshot(path=f"{OUT}/look-{k}-sure.png"); low = await pg.evaluate(CONTRAST); check(f"{k}_how_sure_readable", not low, low); await pg.keyboard.press("Escape"); await pg.evaluate("sfcT.short.tap(32.95, -117.75)"); await pg.wait_for_timeout(300); low = await pg.evaluate(CONTRAST); check(f"{k}_tap_readable", not low, low); await close(ctx, f"look_{k}", errs)

        jobs = {"latefine": latefine, "selection": selection, "hidden": hidden, "shelf": shelf, "shown": shown, "gaps": gaps, "names": names, "scale": scale, "missing": missing, "damaged": damaged, "ranges": ranges, "passing": passing, "offline": offline, "renewed": renewed, "going": going, "together": together, "hours": hours, "folded": folded, "sure": sure,
                **{f"size_{k}": (lambda k=k: sizes(k)) for k in SIZES}, **{f"hour_{k}": (lambda k=k: hour_sizes(k)) for k in SIZES}, **{f"look_{k}": (lambda k=k: looks(k)) for k in LOOKS}}
        gate = asyncio.Semaphore(3)
        async def run(n, f):
            async with gate:
                try: await f()
                except Exception as e: check(f"{n}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs.items() if not only or any(n == o or n.startswith(o) for o in only.split(','))])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); print("ALL PASS" if not fails else "FAILED"); sys.exit(bool(fails))
asyncio.run(main())
