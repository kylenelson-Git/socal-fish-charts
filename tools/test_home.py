"""v0.29.0, Home (spec: Home screen, approved by Kyle Dec 12; "In the live app (v0.29.0)").
Every fresh start opens Home: the name and the home-port button, the big Map tile (today's temperatures around the port, any
marine warning, the one line: wind, waves, water, tide), then Groups, Plan, Log book and Settings. A new phone is asked its
harbor once; a phone from before v0.29 keeps its own. Each section opens in the panel with only its own tabs; the map has no
tab bar and a Layers button; the SD mark and the back gesture go Home. Share links still open the map. CFG.home = false is the
app as in v0.28 (CFG.homeScreen = false), and each section's tile has its own switch (the own-piece rule).
The deploy runs this on the minified build (daily.yml minifies before its gate), so nothing here may depend on app.js's exact text.
    python3 tools/run_gate.py --only test_home.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_home.py)"""
import asyncio, base64, datetime, json, os, re, sys, time, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('HOME_SHOTS', '/tmp/home-shots'); os.makedirs(OUT, exist_ok=True)
def iso(t): return time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(t))
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment (12:15 PM in San Diego), where the gate starts the clock
T0 = FIX.timestamp(); MS = int(T0 * 1000)
GALE = {"features": [{"properties": {"event": "Gale Warning", "onset": iso(T0 - 3600), "ends": iso(T0 + 86400), "headline": "test",
    "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": ["PZZ745"]}}}]}
NONE = {"features": []}
# NOAA's tide predictions, a stand-in: the next one after 12:15 PM is the 2:05 PM high
TIDES = {"predictions": [{"t": "2026-12-10 20:10", "v": "0.2", "type": "L"}, {"t": "2026-12-11 02:30", "v": "3.9", "type": "H"}, {"t": "2026-12-11 07:44", "v": "2.1", "type": "L"},
    {"t": "2026-12-11 14:05", "v": "3.1", "type": "H"}, {"t": "2026-12-11 20:40", "v": "0.4", "type": "L"}, {"t": "2026-12-12 03:02", "v": "4.2", "type": "H"}, {"t": "2026-12-12 08:31", "v": "2.0", "type": "L"}]}
TIDES_TOMORROW = {"predictions": [q for q in TIDES["predictions"] if q["t"] >= "2026-12-12"]}   # the next tide is on another day, so its day leads
def b64u(n): return base64.urlsafe_b64encode(os.urandom(n)).decode().rstrip("=")
def group(gid, name): return {"i": gid, "k": b64u(32), "j": b64u(16), "n": name, "at": MS - 5 * 86400000, "own": True}
G1, G2 = "A" * 22, "B" * 22
CHAT1 = [{"id": "m1", "ts": MS - 26 * 3600000, "by": "Max", "x": "Leaving the dock at 5"}, {"id": "m2", "ts": MS - 3 * 3600000, "by": "Testpal", "x": "Yellowtail under the birds off La Jolla"}]
CHAT2 = [{"id": "n1", "ts": MS - 40 * 60000, "by": "Brendan", "x": "Bait barge has sardines"}]
# the switches in app.js as served, plain or minified: (pattern, what it becomes)
ON = r"(?:true|!0)"
HOME_OFF = (r"homeScreen:\s*" + ON, "homeScreen:false")
PLAN_TILE_OFF = (r"(homeTiles:\s*\{\s*groups:\s*" + ON + r",\s*plan:\s*)" + ON, r"\1false")
SMART_OFF = (r"homeSmart:\s*\{[^}]*\}", "homeSmart:{planOrder:false,chatFirst:false,tileNews:false}")
# v0.31.0: this file tests Home and its sections as v0.29.1 built them, so every page here has the section pages switched off
# (CFG.pages, pages.js): which is also the proof that off means v0.29.1. The pages themselves: tools/test_pages.py.
# v0.32: SFC_FRIENDS_OFF=1 runs every check with Friends switched off (CFG.friends = false), to show Home is then exactly as before Friends
FRIENDS_OFF = [(r"friends:\s*(?:true|!0)", "friends:false")] if os.environ.get("SFC_FRIENDS_OFF") == "1" else []
PAGES_OFF = (r"pages:\s*\{[^}]*\}", "pages:{frame:false,plan:false,trip:false}")
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
# v0.34.0 (color styles, tools/test_styles.py): Home's colors come from variables (home.css --h*, from the style in force). These checks read
# the variable's value in the browser AND pin it to the style the pinned clock gives (Auto at 12:15 PM: Day), so neither can drift.
TOKC = "(n => { const p = document.createElement('i'); p.style.color = getComputedStyle(document.documentElement).getPropertyValue(n).trim(); document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; })"
DAY = {"--hred": "rgb(190, 84, 49)", "--hwarn": "rgb(190, 84, 49)", "--horange-ink": "rgb(154, 63, 32)", "--hpill-ink": "rgb(17, 29, 34)", "--hbg": "rgb(250, 246, 238)"}   # the printmaker Day (test_printmaker.py)
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_home.log'), 'w')   # every line, also where the gate's short summary doesn't reach (beside the screenshots)
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:600] if info is not None else ''}")

STATE = """(() => ({ sec: document.body.dataset.sec, home: !document.querySelector('#home').hidden, picker: !document.querySelector('#ports').hidden,
  hash: location.hash, sheet: document.querySelector('#sheet').dataset.state, card: !document.querySelector('#setCard').hidden,
  tabs: [...document.querySelectorAll('.tabs button')].filter(b => b.offsetParent !== null).map(b => b.dataset.tab),
  panel: [...document.querySelectorAll('.panel')].filter(p => !p.hidden).map(p => p.id),
  sheetShown: (() => { const r = document.querySelector('#sheet').getBoundingClientRect(); return getComputedStyle(document.querySelector('#sheet')).visibility !== 'hidden' && r.top < innerHeight - 1; })() }))()"""


# Wait for the screen a check reads. patient.until uses the page's own clock,
# so the checks still run and report their original diagnostics on a timeout.
async def shown(pg, selector):
    await patient.until(pg, f"document.querySelector({json.dumps(selector)})?.checkVisibility({{visibilityProperty: true}})")


async def painted(pg):
    # Read geometry and theme colors only after the browser has painted.
    await pg.evaluate("() => document.fonts.ready.then(() => true)")
    await pg.evaluate(patient.ANSWER)
    await patient.until(pg, "!document.getAnimations().some(a => a instanceof CSSTransition && a.playState === 'running')")
    await pg.evaluate(patient.ANSWER)


async def section(pg, name, panel=None):
    want = 'document.body.dataset.sec === ' + json.dumps(name)
    if panel:
        want += ' && !document.querySelector(' + json.dumps('#p-' + panel) + ').hidden'
    await patient.until(pg, want)
    await painted(pg)


async def panel_ready(pg, name):
    await shown(pg, '#p-' + name)
    await painted(pg)


async def home_ready(pg):
    # Some cases intentionally remove Home or its picture. Let the existing
    # checks decide whether that state was expected.
    await patient.until(pg, """!window.sfcHomeUp || document.body.dataset.sec !== 'home' || !document.querySelector('#ports').hidden ||
      (document.querySelectorAll('#line .hcell').length === 4 &&
       (document.querySelector('#homePic').dataset.dot || !document.querySelector('#picMiss').hidden))""")
    await painted(pg)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, ver=None, alerts=NONE, path="index.html", vp=(390, 844), patch=None, extra=None, tides=None, aborts=(), ready=True, data=None, until=None, edits=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
            init = "try { localStorage.setItem('sfc.test', '1');" + (f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(state))});" if state else "") \
                + (f"localStorage.setItem('sfc.ver', {json.dumps(json.dumps(ver))});" if ver else "") + (extra or "") + " } catch (e) {}"
            await ctx.add_init_script(init)
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)   # time runs on from the pinned data's moment
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            if tides: await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(tides)))
            for g in aborts: await pg.route(g, lambda r: r.abort())   # a file that doesn't load
            if data:   # data/app.json as served, with a change (a fresher or older day)
                async def changed(route):
                    resp = await route.fetch(); body = json.loads(await resp.text()); data(body)
                    await route.fulfill(response=resp, body=json.dumps(body))
                await pg.route("**/data/app.json", changed)
            for glob, fn in (edits or {}).items():   # (fixes-data) another data file as served, with a change: { "**/data/currents.json": fn(body) }
                def edit_with(fn):   # (fn bound here: Playwright passes a handler's second argument the request)
                    async def edited(route):
                        resp = await route.fetch(); body = json.loads(await resp.text()); fn(body)
                        await route.fulfill(response=resp, body=json.dumps(body))
                    return edited
                await pg.route(glob, edit_with(fn))
            patch = [PAGES_OFF] + FRIENDS_OFF + list(patch or [])   # (v0.31.0: see PAGES_OFF; v0.32: FRIENDS_OFF)
            if patch:   # the switches: app.js as served, with one value changed. The deploy's gate runs on the minified build
                # (true is !0 there, with no spaces), so each switch is found by a pattern that reads both, never by exact text.
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat, to in patch:
                        body, n = re.subn(pat, to, body, count=1)
                        if n != 1: errs.append(f"switch not found in app.js as served: {pat}")   # fails the block's no_page_errors check
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.goto(BASE + path, wait_until="domcontentloaded")
            if ready: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            if ready: await home_ready(pg)
            if tides and ready and await pg.evaluate("window.sfcHomeUp && document.querySelector('#ports').hidden && document.body.dataset.sec === 'home'"):
                await patient.until(pg, "document.querySelector('#line').getAttribute('aria-label')?.includes('next tide ') && !document.querySelector('#line').getAttribute('aria-label').includes('unavailable.')")
            if until:
                await patient.until(pg, until)
                await painted(pg)
            return ctx, pg, errs
        st = lambda pg: pg.evaluate(STATE)
        TILE = """(id => { const t = document.querySelector(`#tiles [data-go="${id}"]`); return { sub: t.querySelector('.htsub').textContent, dot: (t.querySelector('.hdot') || {}).textContent || '' }; })"""
        CARD = """(() => { const c = document.querySelector('#crewCard'); return { open: !c.hidden, kind: c.dataset.kind || '', title: (c.querySelector('.lf-head strong') || {}).textContent || '',
          msgs: [...c.querySelectorAll('#chList li[data-c] p')].map(p => p.textContent) }; })()"""
        one = seed(crews=[group(G1, "The boat")], crewChat={G1: CHAT1}, crewMe="Kyle")

        # ---- 1. a new phone: Home, and the one-time port question first
        ctx, pg, errs = await page(alerts=GALE, tides=TIDES)
        s0 = await st(pg)
        ports = await pg.evaluate("[...document.querySelectorAll('#portList button')].map(b => b.innerText.replace(/\\s+/g, ' ').trim())")
        close = await pg.evaluate("!document.querySelector('#portsClose').hidden")
        check("new_phone_opens_home_with_the_port_question_first", s0["home"] and s0["picker"] and s0["sec"] == "home" and s0["hash"] == "" and not close and len(ports) == 13
              and ports[0] == "SANTA BARBARA" and ports[-1] == "ENSENADA MEXICO", {"s": s0, "ports": ports, "close": close})
        await pg.screenshot(path=f"{OUT}/ports-new-phone.png")
        await pg.click('#portList button:has-text("Mission Bay")'); await patient.until(pg, "sfcT.NOW && document.querySelector('#ports').hidden && document.querySelector('#warnChip .warning') && document.querySelector('#line .hcell:last-child')?.textContent.includes('2:05')"); await home_ready(pg)
        h = await pg.evaluate("""(() => ({ port: document.querySelector('#portBtn .hpn').textContent, picker: !document.querySelector('#ports').hidden,
          tiles: [...document.querySelectorAll('#tiles .htile')].map(t => t.querySelector('.hnum').textContent + ' ' + t.querySelector('.htname').textContent),
          labs: [...document.querySelectorAll('#line .hlab')].map(x => x.textContent), vals: [...document.querySelectorAll('#line .hval')].map(x => x.textContent),
          line: document.querySelector('#line').getAttribute('aria-label'), chip: document.querySelector('#warnChip').hidden ? null : document.querySelector('#warnChip').innerText.trim(),
          chipBg: getComputedStyle(document.querySelector('#warnChip .ht > .warning')).backgroundColor, age: document.querySelector('#ageChip').hidden ? null : document.querySelector('#ageChip').innerText.trim(),
          theme: document.querySelector('meta[name=theme-color]').content, text: document.querySelector('#home').innerText,
          pic: (() => { const c = document.querySelector('#homePic'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, p = document.createElement('i'); p.style.color = getComputedStyle(document.documentElement).getPropertyValue('--hpic-land').trim(); document.body.appendChild(p); const [lr, lg] = getComputedStyle(p).color.match(/\d+/g).map(Number); p.remove(); let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] !== lr || d[i + 1] !== lg) n++; return n / (d.length / 4); })(),   // (not land: the style's land color, v0.34.0)
          portIdx: sfcT.S.port }))()""")
        check("then_home_the_port_the_map_tile_and_four_sections_in_kyles_order", h["port"] == "Mission Bay" and not h["picker"] and h["portIdx"] == 2
              and h["tiles"] == ["2 Groups", "3 Plan", "4 Log book", "5 Settings"] and h["labs"] == ["Wind", "Waves", "Water", "Tide"], h)
        check("the_one_line_reads_the_buoys_and_next_harbor_tide_and_never_says_go_or_safe", bool(re.match(r"^At Mission Bay: .*", h["line"] or ""))
              and all(v and v != "—" for v in h["vals"]) and not re.search(r"\b(go|safe)\b", (h["line"] or "") + " " + h["text"], re.I), {"line": h["line"], "vals": h["vals"]})
        # (Tester fixes 1: a banner above the picture for each of the harbor's waters; it was a chip on the picture)
        check("a_gale_warning_offshore_shows_as_a_red_banner_with_its_end", h["chip"] == "Offshore: Gale Warning\nUntil Sat 12:15 PM" and h["chipBg"] == "rgb(149, 59, 35)", {"chip": h["chip"], "bg": h["chipBg"]})
        # v0.29.1 (review): the chip says what the top bar's stamp says of the temperatures (the sharp satellite day, Dec 9 in the pinned
        # data, two days before its clock), and it's orange because that day is before yesterday
        agec = await pg.evaluate("(() => { const c = document.querySelector('#ageChip'); return { old: c.classList.contains('old'), bg: getComputedStyle(c).backgroundColor }; })()")
        check("the_picture_shows_temperatures_and_its_chip_says_the_temps_day", h["pic"] > 0.3 and h["age"] == "TEMPS DEC 9 · 2 DAYS OLD", {"pic": h["pic"], "age": h["age"]})
        hwarn = await pg.evaluate(TOKC, "--hwarn")
        check("temps_from_before_yesterday_make_the_chip_orange", agec == {"old": True, "bg": hwarn} and hwarn == DAY["--hwarn"], [agec, hwarn])
        check("home_takes_its_styles_page_color_up_to_the_status_bar", h["theme"] == "#FAF6EE", h["theme"])   # (Day's page; v0.31.0's #0A0B0C with the styles off: test_styles.py)
        INERT = "Object.fromEntries(['top', 'map', 'modes', 'tools', 'sheet', 'home'].map(i => [i, !!document.getElementById(i).closest('[inert]')]))"
        under = await pg.evaluate(INERT)
        check("what_is_under_home_is_out_of_reach_of_keyboard_and_screen_readers", under == {"top": True, "map": True, "modes": True, "tools": True, "sheet": True, "home": False}, under)
        over = await pg.evaluate("(() => { const c = document.querySelector('#newsCard'); c.hidden = false; const r = c.getBoundingClientRect(), ok = document.elementFromPoint(r.left + r.width / 2, r.top + 20).closest('#newsCard') !== null && !c.inert; c.hidden = true; return ok; })()")
        check("the_whats_new_card_shows_over_home", over)
        await pg.screenshot(path=f"{OUT}/home-iphone15.png")
        # the same readings as Plan's Today (one source of truth)
        today = await pg.evaluate("[...document.querySelectorAll('#nowFacts dd strong')].map(x => x.textContent)")
        wind = [v for v in h["vals"] if v.endswith(" KN") or v == "CALM"]
        kn = re.search(r"(\d+) KN", wind[0]).group(1) if wind and wind[0] != "CALM" else None
        # (the pinned data has wind at Mission Bay: a missing wind reading can't pass this)
        check("home_agrees_with_plans_today", kn is not None and any(t.startswith(f"{kn} kn") for t in today), {"home": h["vals"], "today": today})
        # Home's tap targets and text sizes
        sz = await pg.evaluate("""[...document.querySelectorAll('#home button, #home a')].filter(e => e.getClientRects().length).map(e => { const r = e.getBoundingClientRect(); return [e.id || e.className, Math.round(r.width), Math.round(r.height)]; })""")
        check("home_tap_targets_are_44_px_or_more", all(w >= 44 and hh >= 44 for _, w, hh in sz), sz)
        wide = await pg.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('#home').scrollWidth <= document.querySelector('#home').clientWidth")
        check("no_sideways_scrolling", wide)

        # ---- 2. a fresh start opens Home again; the port is kept and not asked again
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await home_ready(pg)
        s1 = await st(pg)
        check("a_fresh_start_opens_home_and_doesnt_ask_again", s1["home"] and not s1["picker"] and s1["sec"] == "home" and await pg.text_content('#portBtn .hpn') == "Mission Bay", s1)

        # ---- 3. the Map tile: the map, no tab bar, a Layers button; the SD mark and the back gesture go Home
        await pg.click('#mapTile'); await section(pg, 'map')
        s2 = await st(pg)
        lay = await pg.evaluate("(() => { const b = document.querySelector('#btnLayers'), r = b.getBoundingClientRect(); return { shown: b.offsetParent !== null, w: r.width, label: b.getAttribute('aria-label') }; })()")
        brand = await pg.evaluate("(() => { const b = document.querySelector('#brandHome'); return { tag: b.tagName, disabled: b.disabled, label: b.getAttribute('aria-label') }; })()")
        under = await pg.evaluate(INERT)
        check("and_back_in_reach_on_the_map", not any(under.values()), under)
        check("the_map_tile_opens_the_map_with_no_tab_bar", not s2["home"] and s2["sec"] == "map" and s2["hash"] == "#map" and s2["sheet"] == "closed" and not s2["sheetShown"] and s2["tabs"] == [], s2)
        check("the_map_has_a_layers_button", lay["shown"] and lay["w"] >= 44 and lay["label"] == "Layers", lay)
        check("the_sd_mark_is_the_home_button", brand == {"tag": "BUTTON", "disabled": False, "label": "Saltwater Dashboard Home"}, brand)
        await pg.screenshot(path=f"{OUT}/map-iphone15.png")
        await pg.click('#btnLayers'); await shown(pg, '#btnAll'); await pg.click('#btnAll'); await section(pg, 'map', 'layers')
        s3 = await st(pg)
        check("layers_opens_the_layers_panel_on_the_map_with_no_tabs", s3["sec"] == "map" and s3["hash"] == "#map" and s3["sheet"] == "half" and s3["panel"] == ["p-layers"] and s3["tabs"] == [] and s3["sheetShown"], s3)
        await pg.click('#sheetClose'); await patient.until(pg, "document.querySelector('#sheet').dataset.state === 'closed'"); await section(pg, 'map')
        check("the_lists_own_button_closes_it", (await st(pg))["sheet"] == "closed")
        await pg.click('#brandHome'); await section(pg, 'home')
        s4 = await st(pg)
        await pg.go_back(); await section(pg, 'map'); s5 = await st(pg)
        await pg.go_back(); await section(pg, 'home'); s6 = await st(pg)
        check("sd_mark_goes_home_and_the_back_gesture_retraces", s4["home"] and s4["hash"] == "" and s5["sec"] == "map" and not s5["home"] and s6["home"] and s6["sec"] == "home", [s4, s5, s6])

        # ---- 4. the sections: each in the panel with only its own tabs; back goes Home
        async def tile(name):
            await pg.click(f'#tiles [data-go="{name}"]'); await section(pg, name); return await st(pg)
        s = await tile("plan")
        check("plan_opens_today_with_trip_plan_and_spots_as_its_tabs", s["sec"] == "plan" and s["hash"] == "#plan" and s["sheet"] == "full" and s["tabs"] == ["today", "trip", "spots"] and s["panel"] == ["p-today"], s)
        await pg.screenshot(path=f"{OUT}/plan-iphone15.png")
        await pg.click('.tabs [data-tab="spots"]'); await panel_ready(pg, 'spots'); s = await st(pg)
        check("spots_inside_plan", s["sec"] == "plan" and s["panel"] == ["p-spots"] and s["hash"] == "#plan", s)
        await pg.go_back(); await section(pg, 'home'); s = await st(pg)
        check("back_from_plan_goes_home", s["home"] and s["sec"] == "home" and s["sheet"] == "closed", s)
        s = await tile("log")
        check("log_book_opens_mine_with_the_catch_log_as_its_second_tab", s["sec"] == "log" and s["hash"] == "#log" and s["tabs"] == ["marks", "log"] and s["panel"] == ["p-marks"], s)
        await pg.click('.tabs [data-tab="log"]'); await panel_ready(pg, 'log'); s = await st(pg)
        check("the_catch_log_inside_log_book", s["panel"] == ["p-log"] and s["sec"] == "log", s)
        await pg.click('#brandHome'); await section(pg, 'home')
        s = await tile("log")
        check("log_book_remembers_its_last_tab", s["panel"] == ["p-log"], s)
        await pg.click('#brandHome'); await section(pg, 'home')
        s = await tile("groups")
        check("groups_opens_group_chats_with_no_tabs", s["sec"] == "groups" and s["hash"] == "#groups" and s["tabs"] == [] and s["panel"] == ["p-groups"] and s["sheet"] == "full", s)
        await pg.click('#brandHome'); await section(pg, 'home')
        s = await tile("settings")
        check("settings_opens_the_settings_card_with_the_home_port", s["sec"] == "settings" and s["hash"] == "#settings" and s["card"] and await pg.evaluate("document.querySelector('#port').selectedOptions[0].textContent") == "Mission Bay", s)
        await pg.click('#setClose'); await section(pg, 'home'); s = await st(pg)
        check("settings_close_goes_back_home", s["home"] and not s["card"], s)

        # ---- 5. doors from the map: the stamp opens Plan; closing a section's panel, or showing a place, leaves the map
        await pg.click('#mapTile'); await section(pg, 'map')
        await pg.click('#stamp'); await section(pg, 'plan', 'today'); s = await st(pg)
        check("the_stamp_opens_plans_today", s["sec"] == "plan" and s["panel"] == ["p-today"] and s["hash"] == "#plan", s)
        await pg.click('#sheetClose'); await patient.until(pg, "document.querySelector('#sheet').dataset.state === 'closed'"); await section(pg, 'map'); s = await st(pg)
        await pg.click('#stamp'); await section(pg, 'plan', 'today'); await pg.evaluate("document.querySelector('#btnLayers').click()"); await shown(pg, '#btnAll'); await pg.click('#btnAll'); await section(pg, 'map', 'layers'); s2 = await st(pg)
        check("layers_from_a_section_is_the_maps_layers_panel", s2["sec"] == "map" and s2["panel"] == ["p-layers"] and s2["sheet"] == "half" and s2["tabs"] == [], s2)
        await pg.click('#sheetClose'); await patient.until(pg, "document.querySelector('#sheet').dataset.state === 'closed'"); await section(pg, 'map'); await pg.go_back(); await section(pg, 'home'); s2 = await st(pg)
        check("and_one_step_back_is_home", s2["home"], s2)
        await pg.click('#mapTile'); await section(pg, 'map'); await pg.click('#stamp'); await section(pg, 'plan', 'today'); await pg.click('#sheetClose'); await patient.until(pg, "document.querySelector('#sheet').dataset.state === 'closed'"); await section(pg, 'map'); s = await st(pg)
        check("closing_a_sections_panel_leaves_the_map", s["sec"] == "map" and s["hash"] == "#map" and s["sheet"] == "closed" and not s["home"], s)
        await pg.go_back(); await section(pg, 'home'); s = await st(pg)
        check("and_home_is_under_it", s["home"], s)
        await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan'); await pg.click('.tabs [data-tab="spots"]'); await panel_ready(pg, 'spots')
        # The list can redraw as readings arrive. Resolve the visible row at tap time.
        await patient.until(pg, "!!document.querySelector('#spotList button[data-spot]')")
        first = pg.locator('#spotList button[data-spot]').first
        if not await first.count(): first = None
        if first: await first.click(); await section(pg, 'map')
        s = await st(pg)
        check("a_spot_from_the_list_shows_on_the_map", first is not None and s["sec"] == "map" and s["hash"] == "#map" and not s["sheetShown"], s)
        check("no_page_errors_new_phone", not errs, errs)
        await ctx.close()

        # ---- 6. a phone from before v0.29 keeps its harbor: Home, no question
        ctx, pg, errs = await page(state={"port": 3}, ver="0.28.0")
        s = await st(pg)
        check("a_phone_from_before_home_keeps_its_harbor_and_isnt_asked", s["home"] and not s["picker"] and await pg.text_content('#portBtn .hpn') == "Point Loma", s)
        # the port button changes it, and the change reaches the rest of the app
        await pg.click('#portBtn'); await shown(pg, '#ports')
        close = await pg.evaluate("!document.querySelector('#portsClose').hidden")
        await pg.click('#portList button:has-text("Oceanside Harbor")'); await patient.until(pg, "document.querySelector('#ports').hidden && document.querySelector('#line').getAttribute('aria-label')?.startsWith('At Oceanside Harbor:')")
        ch = await pg.evaluate("({ btn: document.querySelector('#portBtn .hpn').textContent, port: sfcT.S.port, sel: document.querySelector('#port2').selectedOptions[0].textContent, line: document.querySelector('#line').getAttribute('aria-label') })")
        check("the_port_button_changes_the_harbor_everywhere", close and ch["btn"] == "Oceanside Harbor" and ch["port"] == 1 and ch["sel"] == "Oceanside Harbor" and ch["line"].startswith("At Oceanside Harbor:"), ch)
        check("no_page_errors_existing_phone", not errs, errs)
        await ctx.close()

        # ---- 7. a section's address opens it, with Home under it; share links still open the map
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", path="index.html#plan")
        s = await st(pg); await pg.go_back(); await section(pg, 'home'); sb = await st(pg)
        check("an_address_opens_its_section_with_home_under_it", s["sec"] == "plan" and s["panel"] == ["p-today"] and not s["home"] and sb["home"], [s, sb])
        await ctx.close()
        link = "index.html#spots=" + __import__('base64').urlsafe_b64encode(json.dumps({"s": [["Test reef", 32.70123, -117.30123, "pin", ""]]}).encode()).decode().rstrip("=")
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", path=link)
        s = await st(pg); card = await pg.evaluate("(() => { const c = document.querySelector('#shareIn'), r = c.getBoundingClientRect(); return !c.hidden && !c.inert && document.elementFromPoint(r.left + r.width / 2, r.top + 20).closest('#shareIn') !== null; })()")
        check("a_share_link_opens_the_map_and_its_card_not_home", not s["home"] and s["sec"] == "map" and card, {"s": s, "card": card})
        await pg.go_back(); await section(pg, 'home'); sb = await st(pg); url = pg.url
        check("a_share_link_opened_cold_has_home_one_step_back", sb["home"] and sb["sec"] == "home" and url.startswith(BASE), {"sb": sb, "url": url})
        await pg.go_forward(); await section(pg, 'map')
        if not await pg.evaluate("document.querySelector('#shareIn').hidden"): await pg.click('#siNo')
        await pg.click('#brandHome'); await section(pg, 'home')
        await pg.evaluate(f"location.hash = {json.dumps(link.split('index.html')[1])}"); await shown(pg, '#shareIn')
        s = await st(pg); card = await pg.evaluate("!document.querySelector('#shareIn').hidden")
        await pg.go_back(); await section(pg, 'home'); sb = await st(pg)
        check("a_link_opened_while_home_is_up_shows_the_map_and_back_is_home", not s["home"] and s["sec"] == "map" and card and sb["home"], {"s": s, "card": card, "sb": sb})
        await pg.click('#mapTile'); await section(pg, 'map')
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await section(pg, 'map')
        s = await st(pg); await pg.go_back(); await section(pg, 'home'); sb = await st(pg)
        check("a_reload_on_the_maps_address_keeps_the_map_one_step_from_home", s["sec"] == "map" and not s["home"] and sb["home"], {"s": s, "sb": sb})
        check("no_page_errors_links", not errs, errs)
        await ctx.close()

        # ---- 8. the switches (the own-piece rule): a section's tile off; Home off is the app as in v0.28
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", patch=[PLAN_TILE_OFF])
        t = await pg.evaluate("[...document.querySelectorAll('#tiles .htile')].map(t => t.querySelector('.hnum').textContent + ' ' + t.querySelector('.htname').textContent)")
        # A disabled address must not open Plan, even after the hash listener runs.
        await pg.evaluate("location.hash = '#plan'"); await pg.wait_for_timeout(400); s = await st(pg)
        check("a_tile_switched_off_is_gone_and_its_address_opens_home", t == ["2 Groups", "3 Log book", "4 Settings"] and s["home"], {"tiles": t, "s": s})
        check("no_page_errors_tile_off", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one, tides=TIDES, patch=[SMART_OFF])
        t = [await pg.evaluate(TILE + "('groups')"), await pg.evaluate(TILE + "('plan')")]
        await pg.click('#tiles [data-go="groups"]'); await section(pg, 'groups')
        c = await pg.evaluate(CARD); kept = await pg.evaluate("({ first: document.querySelector('#p-today .todayhead').nextElementSibling.id, jump: !!document.querySelector('#planJump') })")
        check("the_smart_pieces_switch_off_one_by_one", t[0]["sub"] == "Group chats, hot bites, live spots" and t[0]["dot"] == "2" and t[1]["sub"] == "Today’s details for your port, and spots"
              and not c["open"] and kept == {"first": "boatBox", "jump": False}, {"t": t, "c": c, "kept": kept})
        await pg.click('#brandHome'); await section(pg, 'home'); await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan')
        s = await st(pg); pb = await pg.evaluate("({ in: document.querySelector('#planBox').parentElement.id, trip: !!document.querySelector('#p-trip, [data-tab=trip]') })")
        check("with_plan_order_off_the_planner_stays_in_today_and_plan_has_two_tabs", s["tabs"] == ["today", "spots"] and pb == {"in": "p-today", "trip": False}, {"s": s, "pb": pb})
        check("no_page_errors_smart_off", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", patch=[HOME_OFF])
        s = await st(pg)
        off = await pg.evaluate("(() => { const b = document.querySelector('#brandHome'); return { disabled: b.disabled, label: b.getAttribute('aria-label'), layers: document.querySelector('#btnLayers').offsetParent !== null, homeon: document.body.classList.contains('homeon') }; })()")
        kept = await pg.evaluate("({ first: document.querySelector('#p-today .todayhead').nextElementSibling.id, jump: !!document.querySelector('#planJump') })")
        pb = await pg.evaluate("({ in: document.querySelector('#planBox').parentElement.id, trip: !!document.querySelector('#p-trip, [data-tab=trip]') })")
        check("home_switched_off_keeps_todays_own_order", kept == {"first": "boatBox", "jump": False} and pb == {"in": "p-today", "trip": False}, {"kept": kept, "pb": pb})
        root = await pg.evaluate("getComputedStyle(document.documentElement).backgroundColor")
        check("home_switched_off_the_root_is_the_panels_color_as_before", root == "rgb(250, 246, 238)", root)   # (the printmaker Day panel, Dec 13; was white)
        check("home_switched_off_is_the_app_as_before", not s["home"] and not s["picker"] and s["tabs"] == ["layers", "today", "spots", "marks", "log", "groups"] and s["sheetShown"] and off == {"disabled": True, "label": "Saltwater Dashboard", "layers": True, "homeon": False}, {"s": s, "off": off})   # (Dec 22: the map's Layers button opens the options panel, with Home or without)
        check("no_page_errors_switches", not errs, errs)
        await ctx.close()

        # ---- 10. Groups, made smart (Kyle, Dec 12): the tile says what's waiting, and the chat is one tap away
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one)
        t = await pg.evaluate(TILE + "('groups')")
        check("the_groups_tile_says_how_many_are_new_and_the_newest_one", t["dot"] == "2" and "Testpal" in t["sub"] and "3 h ago" in t["sub"] and "Yellowtail under the birds" in t["sub"], t)
        await pg.click('#tiles [data-go="groups"]'); await shown(pg, '#crewCard #chList li[data-c]')
        s, c = await st(pg), await pg.evaluate(CARD)
        check("in_one_group_the_tile_opens_its_chat_at_once", s["sec"] == "groups" and c["open"] and c["kind"] == "chat" and "The boat" in c["title"] and c["msgs"] == ["Leaving the dock at 5", "Yellowtail under the birds off La Jolla"], {"s": s, "c": c})
        await pg.screenshot(path=f"{OUT}/groups-chat.png")
        await pg.click('#crewCard [data-cx]'); await patient.until(pg, "document.querySelector('#crewCard').hidden")
        s, c = await st(pg), await pg.evaluate(CARD)
        row = await pg.evaluate("(() => { const li = document.querySelector('#crewList li'); return { text: li.innerText.replace(/\\s+/g, ' ').trim(), chat: !!li.querySelector('[data-chat]') }; })()")
        check("closing_the_chat_leaves_the_groups_list_with_each_groups_newest_message_and_a_chat_button", s["sec"] == "groups" and s["panel"] == ["p-groups"] and s["sheetShown"] and not c["open"]
              and "Testpal: Yellowtail under the birds" in row["text"] and row["chat"], {"s": s, "c": c, "row": row})
        await pg.screenshot(path=f"{OUT}/groups-list.png")
        await pg.click('#brandHome'); await section(pg, 'home')
        t = await pg.evaluate(TILE + "('groups')")
        check("once_read_the_tile_stops_counting_them", t["dot"] == "" and "Testpal" in t["sub"], t)
        await pg.click('#tiles [data-go="groups"]'); await shown(pg, '#crewCard #chList li[data-c]')
        await pg.go_back(); await section(pg, 'home')
        s, c = await st(pg), await pg.evaluate(CARD)
        check("leaving_groups_closes_the_chat", s["home"] and not c["open"], {"s": s, "c": c})
        check("no_page_errors_one_group", not errs, errs)
        await ctx.close()
        # the words follow the notifications' privacy choice
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one + seed(pushWords=False))
        t = await pg.evaluate(TILE + "('groups')")
        check("with_words_off_the_tile_says_who_and_when_only", "Testpal" in t["sub"] and "3 h ago" in t["sub"] and "Yellowtail" not in t["sub"], t)
        await ctx.close()
        # several groups: the list, each with a Chat button
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=seed(crews=[group(G1, "The boat"), group(G2, "Club")], crewChat={G1: CHAT1, G2: CHAT2}, crewMe="Kyle"))
        t = await pg.evaluate(TILE + "('groups')")
        await pg.click('#tiles [data-go="groups"]'); await section(pg, 'groups')
        s, c = await st(pg), await pg.evaluate(CARD)
        rows = await pg.evaluate("[...document.querySelectorAll('#crewList li')].map(li => ({ text: li.innerText.replace(/\\s+/g, ' ').trim(), chat: !!li.querySelector('[data-chat]') }))")
        check("in_several_groups_the_tile_shows_the_newest_of_all_and_opens_the_list", t["dot"] == "3" and "Brendan" in t["sub"] and "Bait barge has sardines" in t["sub"] and s["sec"] == "groups" and not c["open"]
              and len(rows) == 2 and all(r["chat"] for r in rows) and "Brendan: Bait barge has sardines" in rows[1]["text"], {"t": t, "s": s, "c": c, "rows": rows})
        await pg.click(f'#crewList [data-chat="{G2}"]'); await shown(pg, '#crewCard #chList li[data-c]')
        c = await pg.evaluate(CARD)
        check("a_groups_chat_button_opens_that_chat", c["open"] and c["kind"] == "chat" and "Club" in c["title"] and c["msgs"] == ["Bait barge has sardines"], c)
        check("no_page_errors_two_groups", not errs, errs)
        await ctx.close()
        # no group yet
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        t = await pg.evaluate(TILE + "('groups')")
        await pg.click('#tiles [data-go="groups"]'); await section(pg, 'groups')
        s, c = await st(pg), await pg.evaluate(CARD)
        check("in_no_group_the_tile_says_what_its_for_and_opens_the_groups_page", t["dot"] == "" and t["sub"] == "Your fishing buddies" and s["sec"] == "groups" and s["panel"] == ["p-groups"] and not c["open"], {"t": t, "s": s})
        await ctx.close()

        # ---- 11. Plan, made smart: the tile says what to plan around; Plan reads in trip order, with jump buttons
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", tides=TIDES)
        t = await pg.evaluate(TILE + "('plan')")
        check("the_plan_tile_gives_the_next_tide", "High 3.1 ft 2:05 PM" in t["sub"], t)
        key = await pg.evaluate("sfcT.home.fcKey()")   # the NWS forecast the app saved for just outside this harbor: tomorrow morning, west 8 knots, 3 feet
        am = int(datetime.datetime(2026, 12, 12, 12, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)
        fc = {"at": MS, "updated": iso(T0), "wind": [[am, 8 * 3600000, 14.8]], "dir": [[am, 8 * 3600000, 270]], "wave": [[am, 8 * 3600000, 0.9]]}
        await pg.evaluate(f"localStorage.setItem('sfc.' + {json.dumps(key)}, {json.dumps(json.dumps(fc))})")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await patient.until(pg, "!document.querySelector('#nextDays').hidden && document.querySelector('#tiles [data-go=plan] .htsub')?.textContent.includes('High')"); await painted(pg)
        t = await pg.evaluate(TILE + "('plan')")
        # Kyle, Dec 23 (Home, the next days): the forecast line moved from the Plan tile to the box above it (tools/test_home_days.py); the same numbers there
        nd = await pg.evaluate("(() => { const e = document.querySelector('#nextDays'), w = x => x.innerText.replace(/\\s+/g, ' ').trim(); return { shown: e.checkVisibility(), col: w(e.querySelector('thead th')), near: w(e.querySelector('tr[data-row=near] td')) }; })()")
        check("and_the_next_mornings_wind_and_seas", "High 3.1 ft 2:05 PM" in t["sub"] and " kn" not in t["sub"] and nd == {"shown": True, "col": "Sat 6 AM–noon", "near": "W 8 kn · 3 ft"}, {"t": t, "nd": nd})
        # Dec 14 review (Kyle's job 2, Dec 14 evening): on a 320 px phone the Plan tile's next tide, led by its day, shows whole (never cut with "…"), in Day and in Bright sun's bigger type
        for look in ({"screen": "day"}, {"screen": "sun"}):
            c2, p2, e2 = await page(state={"port": 2, **look}, ver="0.28.0", tides=TIDES_TOMORROW, vp=(320, 568))
            await p2.evaluate(f"localStorage.setItem('sfc.' + {json.dumps(key)}, {json.dumps(json.dumps(fc))})")
            await p2.reload(wait_until="domcontentloaded"); await p2.wait_for_selector("body[data-ready='1']", timeout=60000); await patient.until(p2, "!document.querySelector('#nextDays').hidden && document.querySelector('#tiles [data-go=plan] .htsub')?.textContent.includes('High')"); await painted(p2)
            ln = await p2.evaluate("""[...document.querySelectorAll('#tiles [data-go="plan"] .htsub .hl')].map(e => { const r = e.getBoundingClientRect(), t = e.closest('[data-go="plan"]').getBoundingClientRect(), sb = e.closest('.htsub'), sr = sb.getBoundingClientRect(), clip = getComputedStyle(sb).overflowY !== 'visible' ? sr.bottom : Infinity;
              return { text: e.textContent, cut: e.scrollWidth > e.clientWidth + 1 || r.bottom > Math.min(t.bottom, clip) + 1, w: e.clientWidth, bottom: Math.round(r.bottom), tile: Math.round(t.bottom), box: clip === Infinity ? null : Math.round(clip) }; })""")
            check(f"at_320_px_{look['screen']}_the_plan_tiles_tide_and_wind_show_whole", any("Sat 3:02 AM High 4.2 ft" == l["text"] for l in ln) and ln and not any(l["cut"] for l in ln), ln)
            # Dec 14 (seen in this shot): the Map card's wind, waves, water and tide fit the card at 320 px, never cut
            mc = await p2.evaluate("""(() => { const card = document.querySelector('.hcells').closest('[data-go], .hcard, section, article') || document.querySelector('.hcells').parentElement, cr = card.getBoundingClientRect();
              return [...document.querySelectorAll('.hcells .hcell')].map(c => { const v = c.querySelector('.hval'), r = (v || c).getBoundingClientRect();
                return { text: v ? v.textContent : '', cut: !!v && (v.scrollWidth > v.clientWidth + 1 || r.right > cr.right + 1 || r.left < cr.left - 1), right: Math.round(r.right), card: Math.round(cr.right) }; }); })()""")
            check(f"at_320_px_{look['screen']}_the_map_cards_values_fit_the_card", mc and not any(c["cut"] for c in mc), mc)
            await p2.screenshot(path=f"{OUT}/plan-tile-320-{look['screen']}.png"); await c2.close()
        await pg.screenshot(path=f"{OUT}/home-smart-tiles.png")
        await pg.click('#tiles [data-go="plan"]'); await shown(pg, '#planJump button[data-to$=".tidebox"]')
        order = await pg.evaluate("[...document.querySelector('#p-today').children].map(e => e.id || e.className.split(' ').pop()).filter(Boolean)")
        want = ["todayhead", "planJump", "headsBox", "alertBox", "nowBox", "fcBox", "upBox", "tidebox", "curBox", "baitBox", "landBox", "boatBox", "anchorBox"]
        check("plan_reads_in_trip_order", order[:len(want)] == want, order)
        jump = await pg.evaluate("""[...document.querySelectorAll('#planJump button')].map(b => ({ label: b.textContent, shown: !b.hidden, part: !document.querySelector(b.dataset.to).hidden && document.querySelector(b.dataset.to).offsetParent !== null }))""")
        check("jump_buttons_show_only_for_parts_that_have_something", [j["label"] for j in jump] == ["Now", "Wind", "Tides", "Current", "Bait", "Counts", "Offline"] and all(j["shown"] == j["part"] for j in jump)
              and {"Now", "Tides", "Offline"} <= {j["label"] for j in jump if j["shown"]}, jump)
        # Observe the scroll before tapping so an instant jump counts too.
        await pg.evaluate("""() => {
            const box = document.querySelector('#p-today');
            box.addEventListener('scrollend', () => { window.__tidesReached = true; }, {once: true});
        }""")
        await pg.click('#planJump button:has-text("Tides")')
        await patient.until(pg, "window.__tidesReached && document.querySelector('#p-today').scrollTop > 100")
        pos = await pg.evaluate("""(() => { const p = document.querySelector('#p-today'), j = document.querySelector('#planJump').getBoundingClientRect(), t = document.querySelector('#p-today .tidebox').getBoundingClientRect();
          return { scroll: Math.round(p.scrollTop), gap: Math.round(t.top - j.bottom), jumpTop: Math.round(j.top - p.getBoundingClientRect().top), on: document.querySelector('#planJump button.on') ? document.querySelector('#planJump button.on').textContent : '' }; })()""")
        check("a_jump_button_scrolls_to_its_part_and_the_buttons_stay_on_top", pos["scroll"] > 100 and -4 <= pos["gap"] <= 40 and -2 <= pos["jumpTop"] <= 60, pos)
        await pg.screenshot(path=f"{OUT}/plan-smart.png")
        sz = await pg.evaluate("[...document.querySelectorAll('#planJump button')].filter(b => !b.hidden).map(b => { const r = b.getBoundingClientRect(); return [b.textContent, Math.round(r.width), Math.round(r.height)]; })")
        check("jump_buttons_are_44_px_tall", all(h >= 44 and w >= 44 for _, w, h in sz), sz)
        # the planner has its own tab, Trip plan (Kyle, v0.29.1): not in Today; Make my plan works there
        await pg.click('.tabs [data-tab="trip"]'); await panel_ready(pg, 'trip')
        s = await st(pg)
        tp = await pg.evaluate("""({ in: document.querySelector('#planBox').parentElement.id, today: !!document.querySelector('#p-today #planBox'), days: document.querySelectorAll('#planDays button').length,
          note: document.querySelector('#planTripNote').textContent, fish: document.querySelector('#planFish').options.length, go: document.querySelector('#planGo').offsetParent !== null })""")
        check("the_planner_is_in_trip_plan_not_today_and_draws_there", s["sec"] == "plan" and s["panel"] == ["p-trip"] and s["tabs"] == ["today", "trip", "spots"] and tp["in"] == "p-trip" and not tp["today"]
              and tp["days"] >= 2 and "nm from the harbor" in tp["note"] and tp["fish"] > 10 and tp["go"], {"s": s, "tp": tp})
        await pg.screenshot(path=f"{OUT}/plan-trip-before.png")
        await pg.click('#planGo'); await pg.wait_for_selector('.plantitle', timeout=40000); await painted(pg)
        pick = await pg.evaluate("({ fish: document.querySelector('.plantitle b').textContent, best: /best bet/.test(document.querySelector('.plantitle').textContent), shown: document.querySelector('.plantitle').offsetParent !== null })")
        check("make_my_plan_works_in_trip_plan_and_the_plan_shows", bool(pick["fish"]) and pick["shown"] and (await st(pg))["panel"] == ["p-trip"], pick)
        await pg.screenshot(path=f"{OUT}/plan-trip-after.png")
        await pg.click('#brandHome'); await section(pg, 'home'); await patient.until(pg, "/^(Best bet |Plan )/.test(document.querySelector('#tiles [data-go=plan] .htsub').textContent)")
        t = await pg.evaluate(TILE + "('plan')")
        check("after_a_plan_is_made_the_tile_leads_with_the_pick", bool(pick["fish"]) and t["sub"].startswith("Best bet " if pick["best"] else "Plan ") and pick["fish"] in t["sub"], {"pick": pick, "t": t})
        await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan', 'trip'); s = await st(pg)
        check("after_a_plan_is_made_the_plan_tile_opens_trip_plan", s["sec"] == "plan" and s["panel"] == ["p-trip"] and await pg.evaluate("!!document.querySelector('#p-trip .plantitle')"), s)
        # a spot in the plan: the panel closes and it shows on the map, with Home under the map
        await pg.click('#p-trip [data-plan-spot]'); await section(pg, 'map')
        s, vis = await st(pg), await pg.evaluate("!document.querySelector('#readout').hidden && !document.querySelector('#readout').inert")
        await pg.go_back(); await section(pg, 'home'); sb = await st(pg)
        check("a_spot_in_the_plan_shows_on_the_map_with_home_under_it", s["sec"] == "map" and s["sheet"] == "closed" and not s["home"] and vis and sb["home"], {"s": s, "vis": vis, "sb": sb})
        # the stamp still opens Today
        await pg.click('#mapTile'); await section(pg, 'map'); await pg.click('#stamp'); await section(pg, 'plan', 'today'); s = await st(pg)
        check("the_stamp_still_opens_today", s["sec"] == "plan" and s["panel"] == ["p-today"], s)
        await pg.click('#brandHome'); await section(pg, 'home')
        words = await pg.evaluate("document.querySelector('#tiles').innerText")
        check("the_tiles_never_say_go_or_safe", not re.search(r"\b(go|safe)\b", words, re.I), words)
        check("no_page_errors_plan", not errs, errs)
        await ctx.close()

        # ---- 12. a Settings button that does something: back where Settings was opened, or the map when that was Home (its card must show)
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        await pg.click('#tiles [data-go="log"]'); await section(pg, 'log')
        await pg.evaluate("document.querySelector('#btnSet').click()"); await shown(pg, '#setNews'); await pg.click('#setNews'); await shown(pg, '#newsCard'); await section(pg, 'log')
        s = await st(pg); news = await pg.evaluate("!document.querySelector('#newsCard').hidden")
        check("from_log_book_a_settings_button_returns_to_log_book", s["sec"] == "log" and s["panel"] == ["p-marks"] and s["sheetShown"] and news and not s["card"], {"s": s, "news": news})
        await pg.click('#newsOk'); await pg.click('#brandHome'); await section(pg, 'home')
        await pg.click('#tiles [data-go="settings"]'); await section(pg, 'settings'); await pg.click('#setNews'); await shown(pg, '#newsCard'); await section(pg, 'map')
        s = await st(pg); news = await pg.evaluate("(() => { const c = document.querySelector('#newsCard'), r = c.getBoundingClientRect(); return !c.hidden && document.elementFromPoint(r.left + r.width / 2, r.top + 30).closest('#newsCard') !== null; })()")
        check("from_home_a_settings_buttons_card_shows_over_the_map", s["sec"] == "map" and not s["home"] and news, {"s": s, "news": news})
        check("no_page_errors_settings", not errs, errs)
        await ctx.close()

        # ---- 14. v0.29.1, after the red-team review
        VIS = """(sel => { const c = document.querySelector(sel); if (!c || c.hidden) return false; const r = c.getBoundingClientRect(); let inert = false;
          for (let e = c; e; e = e.parentElement) if (e.inert) inert = true;
          const hit = document.elementFromPoint(r.left + Math.min(r.width / 2, 60), r.top + Math.min(r.height / 2, 30)); return !inert && !!hit && !!hit.closest(sel); })"""
        NOINERT = "[...document.querySelectorAll('body *')].filter(e => e.inert).map(e => e.id || e.className)"
        # when the chat's unread mark is cleared (sfc.chatSeen is written), was the chat already on screen, Home out of the way?
        SPY = """(() => { const set = Storage.prototype.setItem; window.__seen = [];
          Storage.prototype.setItem = function (k, v) { if (k === 'sfc.chatSeen' && document.body) window.__seen.push({ home: !document.getElementById('home').hidden, sec: document.body.dataset.sec || '' }); return set.call(this, k, v); }; })();"""
        SW_OPEN = "(h => navigator.serviceWorker.dispatchEvent(new MessageEvent('message', { data: { sfc: 'open', url: location.origin + location.pathname + h } })))"
        BITE = {"id": "p1", "ts": MS - 50 * 60000, "by": "Max", "t": "bite", "sp": "Yellowtail", "c": 4, "la": 32.70123, "lo": -117.30123}
        # a notification tapped while Home is up (sw.js posts { sfc: 'open', url }): the chat opens where it can be seen, and only then counts as read
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one + SPY)
        t0 = await pg.evaluate(TILE + "('groups')")
        await pg.evaluate(SW_OPEN + f"('#chat={G1}')"); await shown(pg, '#crewCard #chList li[data-c]')
        s, c, seen = await st(pg), await pg.evaluate(CARD), await pg.evaluate("window.__seen")
        vis = await pg.evaluate(VIS + "('#crewCard')")
        check("a_notification_tapped_on_home_opens_the_chat_in_groups_where_it_shows", t0["dot"] == "2" and s["sec"] == "groups" and not s["home"] and c["open"] and c["kind"] == "chat" and vis, {"t0": t0, "s": s, "c": c, "vis": vis})
        check("and_its_messages_count_as_read_only_once_it_shows", len(seen) > 0 and all(not x["home"] and x["sec"] == "groups" for x in seen), seen)
        await pg.go_back(); await section(pg, 'home'); s, c = await st(pg), await pg.evaluate(CARD)
        t1 = await pg.evaluate(TILE + "('groups')")
        check("back_from_it_is_home_with_the_count_cleared", s["home"] and not c["open"] and t1["dot"] == "", {"s": s, "c": c, "t1": t1})
        check("no_page_errors_notification", not errs, errs)
        await ctx.close()
        # a hot bite's notification tapped while Home is up: the map, with the bite's card
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one + seed(crewPosts={G1: [BITE]}))
        await pg.evaluate(SW_OPEN + f"('#bite={G1}:p1')"); await shown(pg, '#readout'); await section(pg, 'map')
        s, vis = await st(pg), await pg.evaluate(VIS + "('#readout')")
        txt = await pg.evaluate("document.querySelector('#readout').innerText")
        check("a_hot_bite_tapped_on_home_shows_on_the_map_where_it_can_be_seen", s["sec"] == "map" and not s["home"] and vis and "Yellowtail" in txt, {"s": s, "vis": vis, "txt": txt[:200]})
        await pg.go_back(); await section(pg, 'home')
        check("and_back_is_home", (await st(pg))["home"])
        # the safety net: anything else that opens a card while Home is up brings it into view (the first-visit tips wait for the map)
        # A tip alone must not navigate away from Home.
        await pg.evaluate("document.querySelector('#tipStrip').hidden = false"); await pg.wait_for_timeout(300); s1 = await st(pg)
        await pg.evaluate("document.querySelector('#tipStrip').hidden = true; document.querySelector('#landCard').hidden = false"); await section(pg, 'map')
        s2, vis = await st(pg), await pg.evaluate(VIS + "('#landCard')")
        check("a_card_opened_any_other_way_while_home_is_up_brings_the_map_with_it", s1["home"] and s1["sec"] == "home" and s2["sec"] == "map" and not s2["home"] and vis, {"s1": s1, "s2": s2, "vis": vis})
        await pg.evaluate("document.querySelector('#landCard').hidden = true"); await pg.click('#brandHome'); await section(pg, 'home')
        await pg.evaluate("document.querySelector('#crewCard').hidden = false"); await section(pg, 'groups')
        s3 = await st(pg)
        check("and_a_group_card_brings_groups", s3["sec"] == "groups" and not s3["home"] and await pg.evaluate(VIS + "('#crewCard')"), s3)
        check("no_page_errors_safety_net", not errs, errs)
        await ctx.close()
        # the first-visit tips: about the map, so they wait, unseen, until the map is first opened
        ctx, pg, errs = await page(state={"port": 2}, extra="Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false });" + seed(portSet=1), until="!document.querySelector('#tipStrip').hidden")
        s, tips = await st(pg), await pg.evaluate("(() => { const c = document.querySelector('#tipStrip'), r = c.getBoundingClientRect(); return { open: !c.hidden, seen: !c.hidden && document.elementFromPoint(r.left + r.width / 2, r.top + 20).closest('#tipStrip') !== null }; })()")
        await pg.click('#mapTile'); await section(pg, 'map')
        tv = await pg.evaluate(VIS + "('#tipStrip')")
        check("the_first_visit_tips_wait_under_home_until_the_map_opens", s["home"] and tips == {"open": True, "seen": False} and tv, {"s": s, "tips": tips, "then": tv})
        tipstxt = await pg.evaluate("(() => { let t = '', n = 0; const e = document.querySelector('#tipStrip'); while (!e.hidden && n++ < 9) { t += e.innerText + ' '; document.querySelector('#tipNext').click(); } return t; })()")   # one at a time, to the last
        check("the_tips_say_where_things_are_now", "bottom tabs" not in tipstxt and "Plan" in tipstxt and "Layers" in tipstxt, tipstxt)
        await ctx.close()
        # Dec 14 review, item 3: the map tips show only on the Map, never over Plan, and name the Home button (the SD mark is a Home button now)
        check("dec14_3_the_tips_name_the_home_button_not_the_sd_mark", "SD mark" not in tipstxt and "Home button" in tipstxt, tipstxt)

        # cold notification link (#chat=): Home is put under it, the chat opens where it can be seen, and back reaches Home
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one, path=f"index.html#chat={G1}", until="!!document.querySelector('#crewCard #chList li[data-c]')")
        s, c, vis = await st(pg), await pg.evaluate(CARD), await pg.evaluate(VIS + "('#crewCard')")
        check("a_notification_opened_cold_opens_its_chat_where_it_shows", not s["home"] and s["sec"] in ("groups", "map") and c["open"] and c["kind"] == "chat" and vis, {"s": s, "c": c, "vis": vis})
        steps = []
        for _ in range(3):
            await pg.go_back(); await painted(pg); x = await st(pg); steps.append(x)
            if x["home"]: break
        check("and_back_reaches_home_in_the_app", steps[-1]["home"] and pg.url.startswith(BASE), {"steps": steps, "url": pg.url})
        check("no_page_errors_cold_chat", not errs, errs)
        await ctx.close()

        # the own-piece rule: a broken picture is an empty picture, nothing more
        BADPIC = "(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (...a) { if (this.id === 'homePic') throw new Error('test: no canvas'); return g.apply(this, a); }; })();"
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=BADPIC)
        h = await pg.evaluate("({ tiles: document.querySelectorAll('#tiles .htile').length, cells: document.querySelectorAll('#line .hcell').length, port: document.querySelector('#portBtn .hpn').textContent, scale: !document.querySelector('#picScale').hidden })")
        await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan'); s1 = await st(pg); in1 = await pg.evaluate(NOINERT)
        await pg.go_back(); await section(pg, 'home'); s2 = await st(pg)
        check("a_picture_that_cant_be_drawn_leaves_home_working", h == {"tiles": 4, "cells": 4, "port": "Mission Bay", "scale": False} and s1["sec"] == "plan" and in1 == [] and s2["home"] and not errs, {"h": h, "s1": s1, "inert": in1, "s2": s2, "errs": errs})
        await ctx.close()

        # ---- v0.31.1 (review) 1. the toast for a new message or spot shows over Home: with "Newest message on Home" off or the
        # notifications' words off it says only what came and the group, never the words, who wrote them, or a spot's name
        SHOTS = os.environ.get('V0311_SHOTS', '/tmp/v0292'); os.makedirs(SHOTS, exist_ok=True)
        TOASTED = """(([kind, hw, pw]) => { localStorage.setItem('sfc.homeWords', JSON.stringify(hw)); localStorage.setItem('sfc.pushWords', JSON.stringify(pw));
          const c = { i: 'A'.repeat(22), n: 'The boat' };
          if (kind === 'chat') sfcT.crew.toast([], [[c, { id: 'z1', ts: Date.now(), by: 'Testpal', x: 'Yellowtail under the birds off La Jolla' }]]);
          else sfcT.crew.toast([[c, kind === 'bite' ? { t: 'bite', by: 'Max', sp: 'Yellowtail', c: 3 } : { t: 'spot', by: 'Max', n: 'Secret reef', note: 'the kelp edge' }]], []);
          const t = document.querySelector('#toast'), r = t.getBoundingClientRect(), cs = getComputedStyle(t);   // (the toast lets taps through, so it's never what elementFromPoint finds)
          return { text: t.textContent.trim(), ic: [...t.querySelectorAll('.ic')].map(i => [...i.classList].find(c => c.startsWith('ic-'))), shows: !t.hidden && !t.inert && !t.closest('[inert]') && cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 0 && r.top >= 0 && r.bottom <= innerHeight }; })"""
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one)
        for where in ("home", "map"):
            if where == "map": await pg.click('#mapTile'); await section(pg, 'map')
            s = await st(pg)
            for hw, pw in ((True, True), (False, True), (True, False), (False, False)):
                both = hw and pw
                # (Dec 13 evening: the toast's emoji is the app's icon: its words and its icon are checked apart, chat 💬, hot bite 🔥, spot 📍)
                for kind, full, bare, icn in (("chat", "Testpal · The boat: Yellowtail under the birds off La Jolla", "New message in The boat", "ic-chat"),
                                         ("bite", "Max · The boat: Yellowtail ×3", "New hot bite in The boat", "ic-hotbite"), ("spot", "Max · The boat: Secret reef", "New spot in The boat", "ic-mark")):
                    r = await pg.evaluate(TOASTED, [kind, hw, pw])
                    leak = [w for w in ("Yellowtail", "Testpal", "Max", "Secret reef", "kelp") if w in r["text"]]
                    check(f"toast_{kind}_on_{where}_home_words_{'on' if hw else 'off'}_push_words_{'on' if pw else 'off'}",
                          s["home"] == (where == "home") and r["shows"] and r["ic"] == [icn] and (r["text"] == full if both else (r["text"] == bare and not leak)), {"r": r, "leak": leak, "s": s})
                    if where == "home" and kind == "chat" and not hw and pw: await pg.screenshot(path=f"{SHOTS}/toast-home-words-off.png")
        check("no_page_errors_toasts", not errs, errs)
        await ctx.close()
        # the lock screen's words follow the notifications' switch (sw.js shows only "New message" and the group when it's off)
        sw = urllib.request.urlopen(BASE + "sw.js").read().decode()
        check("the_notification_text_keeps_the_words_out_when_their_switch_is_off", re.search(r"body:\s*\w+\s*\?\s*'New hot bite'\s*:\s*'New message'", sw) is not None
              and re.search(r"\w+\.w\s*===\s*(?:false|!1)", sw) is not None, sw[:200])

        # ---- v0.31.1 (review) 2. warnings that couldn't be drawn or read never look like "no warnings": the chip says so, a caution, and opens Plan
        CHIP = """(() => { const c = document.querySelector('#warnChip'), cs = getComputedStyle(c); return { shown: !c.hidden && cs.display !== 'none', text: c.innerText.replace(/\\s+/g, ' ').trim(),
          cls: c.className, bg: cs.backgroundColor, ring: cs.boxShadow }; })()"""
        ALERTBREAK = "(() => { const q = Element.prototype.querySelector; Element.prototype.querySelector = function (s) { if (this.id === 'warnChip') throw new Error('test: the chip broke'); return q.call(this, s); }; })();"
        for name, kw in (("drawing_the_chip_throws", dict(alerts=GALE, extra=ALERTBREAK)), ("the_warnings_data_is_missing", dict(aborts=("https://api.weather.gov/alerts/active*",)))):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", until="!document.querySelector('#warnChip').hidden", **kw)
            c = await pg.evaluate(CHIP); c["accent"] = await pg.evaluate(TOKC, "--horange-ink"); c["red"] = await pg.evaluate(TOKC, "--hred")
            check(f"{name}: the_chip_stays_and_says_warnings_couldnt_be_checked", c["shown"] and re.fullmatch(r"COULDN['’]T CHECK WARNINGS\. OPEN PLAN\.", c["text"], re.I) is not None
                  and "unchecked" in c["cls"] and c["accent"] in c["ring"] and c["accent"] == DAY["--horange-ink"] and c["bg"] != c["red"], c)
            if name == "drawing_the_chip_throws": await pg.screenshot(path=f"{SHOTS}/warn-chip-couldnt-check.png")
            box = await pg.evaluate("(() => { const r = document.querySelector('#warnChip').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
            await pg.mouse.click(*box); await section(pg, 'plan', 'today'); s = await st(pg)
            check(f"{name}: tapping_it_opens_plan_today", s["sec"] == "plan" and not s["home"] and "today" in s["tabs"] and "p-today" in s["panel"], s)
            await ctx.close()

        # ---- v0.31.1 (review) 3. a picture that fails after a good one is cleared and says so; the rest of Home keeps working
        PICBREAK = "(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (...a) { if (this.id === 'homePic' && window.__picBreak) throw new Error('test: no canvas'); return g.apply(this, a); }; })();"
        PIX = "(() => { const c = document.querySelector('#homePic'); window.__picBreak = false; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++; return n / (d.length / 4); })()"
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=PICBREAK)
        p0 = await pg.evaluate(PIX)
        await pg.evaluate("window.__picBreak = true; document.querySelector('#homePic').style.width = '357px'; window.sfcHome('draw')"); await shown(pg, '#picMiss')
        m = await pg.evaluate("(() => { const m = document.querySelector('#picMiss'); return { miss: !m.hidden && getComputedStyle(m).display !== 'none' ? m.textContent : null, age: !document.querySelector('#ageChip').hidden, scale: !document.querySelector('#picScale').hidden, tiles: document.querySelectorAll('#tiles .htile').length, cells: document.querySelectorAll('#line .hcell').length }; })()")
        p1 = await pg.evaluate(PIX)
        check("a_picture_that_fails_after_a_good_draw_is_cleared_and_says_so", p0 > 0.3 and p1 == 0 and re.fullmatch(r"Temperature picture didn['’]t load", m["miss"] or "") is not None and not m["age"] and not m["scale"], {"before": p0, "after": p1, "m": m})
        await pg.evaluate("document.querySelector('#homePic').style.width = ''; window.__picBreak = true; window.sfcHome('draw')"); await painted(pg)
        await pg.screenshot(path=f"{SHOTS}/picture-didnt-load.png")
        await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan'); s1 = await st(pg)
        check("and_the_rest_of_home_keeps_working", m["tiles"] == 4 and m["cells"] == 4 and s1["sec"] == "plan", {"m": m, "s1": s1})
        await pg.go_back(); await section(pg, 'home')
        await pg.evaluate("window.__picBreak = false; document.querySelector('#homePic').style.width = '356px'; window.sfcHome('draw')"); await shown(pg, '#ageChip'); await patient.until(pg, "document.querySelector('#picMiss').hidden")
        back = await pg.evaluate("[document.querySelector('#picMiss').hidden, !document.querySelector('#ageChip').hidden]")
        check("a_good_draw_after_puts_the_picture_back_without_the_placeholder", back == [True, True], back)
        check("no_page_errors_picture_fails_later", not errs, errs)
        await ctx.close()

        # the own-piece rule: if Home's router fails, the app is the v0.28 app, every control in reach
        FAILS = """(() => { for (const k of ['pushState', 'replaceState']) { const f = History.prototype[k];
          History.prototype[k] = function (...a) { if (window.__fail === k || (localStorage.getItem('sfc.test.fail') === k)) throw new DOMException('test: refused', 'SecurityError'); return f.apply(this, a); }; } })();"""
        async def v028(pg, name):
            r = await pg.evaluate("""(() => { const b = document.querySelector('#brandHome'), body = document.body;
              const ctl = [...document.querySelectorAll('#top button, #tools button, #modes button, .tabs button')].filter(e => e.offsetParent !== null && !e.hidden)
                .filter(e => { const r = e.getBoundingClientRect(); const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !(h && (h === e || e.contains(h))); }).map(e => e.id || e.dataset.tab || e.className);
              return { home: !document.querySelector('#home').hidden, ports: !document.querySelector('#ports').hidden, homeon: body.classList.contains('homeon'), sec: body.dataset.sec || null,
                inert: [...document.querySelectorAll('body, body *')].filter(e => e.inert).map(e => e.id || e.className), root: getComputedStyle(document.documentElement).backgroundColor, planIn: document.querySelector('#planBox').parentElement.id, trip: !!document.querySelector('#p-trip, [data-tab=trip]'), brand: [b.disabled, b.getAttribute('aria-label')], hook: window.sfcHome || null, covered: ctl }; })()""")
            s = await st(pg)
            await pg.evaluate("document.querySelector('#btnSet').click()"); await shown(pg, '#setCard'); a = await pg.evaluate("!document.querySelector('#setCard').hidden")
            await pg.click('#setClose'); await patient.until(pg, "document.querySelector('#setCard').hidden"); b2 = await pg.evaluate("document.querySelector('#setCard').hidden")
            await pg.click('.tabs [data-tab="today"]'); await panel_ready(pg, 'today'); s2 = await st(pg)
            # No delayed Home listener may respond after fallback.
            await pg.evaluate("dispatchEvent(new PopStateEvent('popstate', { state: { sfc: 'home', d: 0 } })); dispatchEvent(new HashChangeEvent('hashchange', { newURL: location.href }))"); await pg.wait_for_timeout(300); s3 = await st(pg)   # Home's listeners are gone
            check(name, not r["home"] and not r["ports"] and not r["homeon"] and r["sec"] is None and r["inert"] == [] and r["brand"] == [True, "Saltwater Dashboard"] and r["hook"] is None and r["covered"] == [] and r["root"] == "rgb(250, 246, 238)" and r["planIn"] == "p-today" and not r["trip"]
                  and "layers" in s["tabs"] and "today" in s["tabs"] and a and b2 and s2["panel"] == ["p-today"] and s2["sheet"] != "closed" and not s3["home"], {"r": r, "s": s, "settings": [a, b2], "s2": s2, "s3": s3})
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=FAILS)
        await pg.evaluate("window.__fail = 'pushState'"); await pg.click('#tiles [data-go="plan"]'); await patient.until(pg, "!document.body.dataset.sec && !document.body.classList.contains('homeon')"); await painted(pg)
        await pg.evaluate("window.__fail = null")
        await v028(pg, "if_homes_router_fails_the_app_falls_back_to_the_map_and_its_tab_bar")
        check("no_page_errors_router_fails", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=FAILS + "localStorage.setItem('sfc.test.fail', 'replaceState');")
        await v028(pg, "if_home_fails_as_it_starts_the_app_is_the_v028_app")
        await ctx.close()

        # today's data doesn't load: Home says so, keeps the harbor's name, and Try again does
        for f, extra, want in (("app.json", seed(homePortName="Mission Bay"), "Mission Bay"), ("spots.json", "", "Home port")):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=extra, aborts=[f"**/data/{f}"], ready=False)
            await pg.wait_for_selector('#line .hfail', timeout=60000); await painted(pg)
            h = await pg.evaluate("({ line: document.querySelector('#line .hfail').textContent, again: (b => !!b && !b.hidden && b.offsetHeight >= 44)(document.querySelector('#homeRetry')), port: document.querySelector('#portBtn .hpn').textContent })")
            # With no data, a tap must not open a picker later.
            await pg.click('#portBtn'); await pg.wait_for_timeout(300); picker = await pg.evaluate("!document.querySelector('#ports').hidden")
            check(f"if_{f.replace('.', '_')}_doesnt_load_home_says_so_plainly", h["line"] == "Couldn’t load today’s data. The map still works." and h["again"] and h["port"] == want and not picker, {"h": h, "picker": picker})
            await pg.unroute(f"**/data/{f}"); await pg.click('#homeRetry')
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await home_ready(pg)
            h2 = await pg.evaluate("({ cells: document.querySelectorAll('#line .hcell').length, port: document.querySelector('#portBtn .hpn').textContent, kept: JSON.parse(localStorage.getItem('sfc.homePortName')) })")
            check(f"and_try_again_brings_it_in_{f.replace('.', '_')}", h2 == {"cells": 4, "port": "Mission Bay", "kept": "Mission Bay"}, h2)
            await ctx.close()

        # the picture: sharp on a phone, a scale on it, colors fit the way the Temps map fits them, and nothing on the harbor's dot
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        pic = await pg.evaluate("""(() => { const c = document.querySelector('#homePic'), sc = document.querySelector('#picScale'), cs = getComputedStyle(sc);
          return { w: c.width, cw: c.clientWidth, h: c.height, ch: c.clientHeight, calls: sfcT.home.picCalls, range: sfcT.home.picRange, scale: !sc.hidden && sc.offsetWidth > 60,
            lo: sc.querySelector('.hslo').textContent, hi: sc.querySelector('.hshi').textContent, label: c.getAttribute('aria-label'), ink: getComputedStyle(sc.querySelector('.hslo')).color, bg: cs.backgroundColor }; })()""")
        lo, hi = pic["range"] or [0, 0]; pic["tok"] = await pg.evaluate(TOKC, "--hpill-ink")
        stamp = await pg.evaluate("[document.querySelector('#stamp').textContent, document.querySelector('#ageChip').innerText.trim()]")   # (no warning here, so the stamp shows its temps part)
        check("the_chip_says_what_the_stamp_says_of_the_temps", stamp[0].lower() == stamp[1].lower() and stamp[1] == "TEMPS DEC 9 · 2 DAYS OLD", stamp)
        check("the_picture_is_drawn_at_the_phones_pixels_with_few_temperature_reads", pic["w"] == pic["cw"] * 2 and pic["h"] == pic["ch"] * 2 and 0 < pic["calls"] < 12000, pic)
        check("its_colors_are_fit_like_the_temps_maps_and_a_scale_says_the_ends", pic["scale"] and hi - lo >= 2
              and pic["lo"] == f"{lo:.1f}°F" and pic["hi"] == f"{hi:.1f}°F" and pic["label"] == f"Water temperatures around Mission Bay, {lo:.1f} to {hi:.1f}°F" and pic["ink"] == pic["tok"] == DAY["--hpill-ink"], pic)
        await ctx.close()
        DOT = """(() => { const c = document.querySelector('#homePic'), r = c.getBoundingClientRect(), [x, y] = (c.dataset.dot || '').split(',').map(Number), R = 6 + 1.25 + 2, out = [];
          const w = document.querySelector('#warnChip'), banner = !w.hidden && w.classList.contains('multiple'); if (banner && w.getBoundingClientRect().bottom > r.top) out.push('the banners cover the picture');   // (Tester fixes 1: above it)
          const items = [...(banner ? [] : ['#warnChip']), '#ageChip', '#picScale'].map(s => document.querySelector(s)).filter(e => !e.hidden).map(e => [e.id, e.getBoundingClientRect()]);
          for (const [id, b] of items) { const nx = Math.max(b.left, Math.min(r.left + x, b.right)), ny = Math.max(b.top, Math.min(r.top + y, b.bottom));
            if (Math.hypot(nx - r.left - x, ny - r.top - y) < R) out.push(id + ' covers the dot');
            if (b.left < r.left || b.right > r.right || b.top < r.top || b.bottom > r.bottom) out.push(id + ' runs off the picture'); }
          for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) { const a = items[i][1], b = items[j][1];
            if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) out.push(items[i][0] + ' on ' + items[j][0]); }
          return { port: document.querySelector('#portBtn .hpn').textContent, dot: Number.isFinite(x) && Number.isFinite(y), warn: !document.querySelector('#warnChip').hidden, out }; })()"""
        ALL = {"features": [{"properties": {**GALE["features"][0]["properties"], "geocode": {"UGC": [f"PZZ{n}" for n in range(600, 800)]}}}]}
        bad = []; warned = 0
        for vp, alerts in (((375, 667), ALL), ((375, 667), NONE), ((390, 844), ALL)):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", vp=vp, alerts=alerts)
            if alerts is ALL:
                await patient.until(pg, "!!document.querySelector('#warnChip .warning')")
                await painted(pg)
            for i in range(13):
                await pg.evaluate(f"(() => {{ const s = document.querySelector('#port'); s.value = '{i}'; s.dispatchEvent(new Event('change', {{ bubbles: true }})); }})()")
                # The picker is sorted geographically. Its value is the index in the data.
                await patient.until(pg, f"""document.querySelector('#port').value === '{i}' &&
                  document.querySelector('#portBtn .hpn').textContent === document.querySelector('#port').selectedOptions[0].textContent""")
                await painted(pg)
                d = await pg.evaluate(DOT); warned += d["warn"]
                if not d["dot"] or d["out"]: bad.append([vp, alerts is ALL, d])
                if vp == (375, 667) and alerts is ALL and d["port"] == "Dana Point Harbor": await pg.screenshot(path=f"{OUT}/home-dana-point-warning-se.png")
            await ctx.close()
        check("nothing_on_the_picture_covers_the_harbors_dot_at_any_of_the_13_harbors", not bad and warned >= 20, {"bad": bad, "warned": warned})

        # Dec 14 sweep (every page at 320 px and large text): Home's harbor button cut "Mission Bay" with large text at 375 px; every harbor's
        # name shows whole (two lines if it must) at 320 px, and at 320 and 375 px with large text
        BIGTXT = "document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = 'html{font-size:125%} body{font-size:125%}'; document.head.appendChild(s); });"
        for vp, big in (((320, 568), False), ((320, 568), True), ((375, 667), True)):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", vp=vp, extra=BIGTXT if big else None)
            cutn = await pg.evaluate("""(async () => { const sel = document.querySelector('#port'), out = [];
              for (const o of [...sel.options]) { sel.value = o.value; sel.dispatchEvent(new Event('change', { bubbles: true })); await new Promise(r => setTimeout(r, 250));
                const n = document.querySelector('#portBtn .hpn'), r = n.getBoundingClientRect();
                const bt = document.querySelector('#portBtn').getBoundingClientRect(); if (n.scrollWidth > n.clientWidth + 1 || r.top < bt.top + 2 || r.bottom > bt.bottom - 2 || r.right > bt.right - 2 || r.right > innerWidth + 1) out.push([o.textContent, Math.round(r.top - bt.top), Math.round(bt.bottom - r.bottom), Math.round(bt.right - r.right)]); }
              return out; })()""")
            check(f"every_harbors_name_shows_whole_on_homes_button_at_{vp[0]}{'_with_large_text' if big else ''}", not cutn, cutn)
            await ctx.close()
        # temperatures from yesterday aren't old; the satellite stand-in for the water says its day too
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", data=lambda d: (d["stats"].update(fromSharp="2026-12-10"), d.update(heads=[])))
        a = await pg.evaluate("(() => { const c = document.querySelector('#ageChip'); return [c.innerText.trim(), c.classList.contains('old'), document.querySelector('#stamp').textContent]; })()")
        check("yesterdays_temps_are_not_old", a[0] == "TEMPS DEC 10" and not a[1] and a[2].startswith("Temps Dec 10 ·"), a)
        await ctx.close()
        # Kyle's rule, Dec 23, 2026 (replaces the Dec 12 one, where a build note marked Home too): "Old" goes by age only, on Home and the map alike.
        # Yesterday's temps from the last good copy aren't old; Plan still lists the build's note
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", data=lambda d: d["stats"].update(fromSharp="2026-12-10"))
        a = await pg.evaluate("(() => { const c = document.querySelector('#ageChip'); return { old: c.classList.contains('old') }; })()")
        a["heads"] = await pg.evaluate("(() => { const b = document.querySelector('#headsBox'); return b && !b.hidden ? b.textContent : ''; })()")
        check("yesterdays_temps_arent_old_when_a_temperature_feed_fell_back_and_plan_says_so", not a["old"] and "sharp satellite temperature map" in a["heads"] and "didn’t download" in a["heads"], a)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", aborts=["**/data/now.json"])
        w = await pg.evaluate("(() => { const c = [...document.querySelectorAll('#line .hcell')].find(x => x.querySelector('.hlab').textContent === 'Water'); const s = c.querySelector('.hsub'); return [s.textContent, s.classList.contains('old')]; })()")
        check("the_satellite_water_reading_names_its_day_and_is_old_when_the_temps_are", w == ["Satellite, Dec 9", True], w)
        await ctx.close()

        # the newest message's words on Home: their own switch in Settings › Code groups, there with notifications off
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one)
        t1 = await pg.evaluate(TILE + "('groups')")
        await pg.click('#tiles [data-go="settings"]'); await shown(pg, '#setHomeWords')
        row = await pg.evaluate("(() => { const b = document.querySelector('#setHomeWords'); return b && b.offsetParent !== null ? [b.closest('.setrow').innerText.replace(/\\s+/g, ' ').trim(), document.querySelector('#setPushWordsRow').hidden] : null; })()")
        await pg.click('#setHomeWords'); await patient.until(pg, "document.querySelector('#setHomeWords').textContent === 'Off'")
        hb = await pg.evaluate("document.querySelector('#setHomeWords').textContent")
        await pg.click('#setClose'); await section(pg, 'home')
        t2 = await pg.evaluate(TILE + "('groups')")
        await pg.click('#tiles [data-go="groups"]'); await shown(pg, '#crewCard #chList li[data-c]'); await pg.click('#crewCard [data-cx]'); await patient.until(pg, "document.querySelector('#crewCard').hidden")
        lst = await pg.evaluate("document.querySelector('#crewList li').innerText")
        check("newest_message_on_home_is_its_own_setting_shown_without_notifications", row == ["Newest message on Home On", True] and hb == "Off", {"row": row, "b": hb})
        check("on_the_tile_shows_the_words_off_shows_who_and_when_only", "Yellowtail under the birds" in t1["sub"] and "Testpal" in t2["sub"] and "3 h ago" in t2["sub"] and "Yellowtail" not in t2["sub"]
              and "Yellowtail under the birds" in lst, {"on": t1, "off": t2, "list": lst})
        await ctx.close()
        priv = urllib.request.urlopen(BASE + "privacy.html").read().decode()
        check("the_privacy_page_says_the_newest_message_can_show_on_home", bool(re.search(r"newest[^.<]*message[^.<]*Home[^.<]*phone only[^.]*Settings", priv)), None)

        # words that pointed to the old tabs
        html = urllib.request.urlopen(BASE + "index.html").read().decode()
        appjs = urllib.request.urlopen(BASE + "app.js").read().decode()
        stale = [w for w in ("bottom tabs", "Today › Ready for the boat", "then go to Mine › Add spots", "have their own tab now") if w in html] + \
                [w for w in ("in the Groups tab", "more in Today)", "Mine › Back up everything", "Mine › Restore a backup", ". Today has the advisory") if w in appjs]
        check("no_words_point_to_tabs_that_moved", not stale, stale)

        # the panel's drag floor is Home's (no tab bar: 0 px), read when the drag happens
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan')
        fl = await pg.evaluate("""(() => { const g = document.querySelector('#grab'), r = g.getBoundingClientRect(), sh = document.querySelector('#sheet'), y = r.top + r.height / 2, x = r.left + r.width / 2;
          const ev = (t, yy) => g.dispatchEvent(new PointerEvent(t, { bubbles: true, clientX: x, clientY: yy, pointerId: 7, pointerType: 'touch' }));
          ev('pointerdown', y); ev('pointermove', y + 40); ev('pointermove', y + 3000); const tr = sh.style.transform, H = sh.offsetHeight; ev('pointercancel', y + 3000); return { tr, H }; })()""")
        check("the_panels_drag_floor_is_homes", fl["tr"] == f"translateY({fl['H']}px)", fl)
        await ctx.close()
        # the one line says "1 knot", not "1 knots"
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        kn = await pg.evaluate("[sfcT.home.knots(1), sfcT.home.knots(12)]")
        check("one_knot_is_a_knot", kn == ["1 knot", "12 knots"], kn)
        await ctx.close()

        # the root's color follows the screen (the strip an iPhone Home Screen app leaves under the page, and its status bar's tint)
        ROOT = "[getComputedStyle(document.documentElement).backgroundColor, getComputedStyle(document.querySelector('#brandHome')).backgroundColor, getComputedStyle(document.body).backgroundColor]"
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        r0 = await pg.evaluate(ROOT) + [await pg.evaluate(TOKC, "--hbg")]
        await pg.click('#mapTile'); await section(pg, 'map'); r1 = await pg.evaluate(ROOT)
        await pg.click('#btnLayers'); await shown(pg, '#btnAll'); await pg.click('#btnAll'); await section(pg, 'map', 'layers'); r1b = await pg.evaluate(ROOT); await pg.click('#sheetClose'); await patient.until(pg, "document.querySelector('#sheet').dataset.state === 'closed'"); await section(pg, 'map')
        await pg.click('#brandHome'); await section(pg, 'home'); await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan'); r2 = await pg.evaluate(ROOT)
        await pg.go_back(); await section(pg, 'home')
        await pg.evaluate("sfcT.S.screen = 'night'; sfcT.screenApply()"); await pg.click('#mapTile'); await section(pg, 'map'); r3 = await pg.evaluate(ROOT)
        # v0.34.0 (Kyle, Dec 13: a navy band under the map): with a style on, the strip under the map is the style's page color, no longer
        # the top bar's color (Day here, Night after the switch; the printmaker look's top bar is its dark ink, Dec 13); the panel's color with a panel up, as before (tools/test_styles.py has every style)
        check("the_root_is_homes_color_on_home_the_styles_page_color_on_the_map_never_navy_and_the_panels_color_with_a_panel_up",
              r0[0] == r0[3] == DAY["--hbg"] and r1[0] == DAY["--hbg"] and r1[1] == "rgb(17, 29, 34)" and r1b[0] == r1b[2] and r2[0] == r2[2] == "rgb(250, 246, 238)"
              and r3[0] == "rgb(14, 21, 25)" and r3[1] == "rgb(14, 21, 25)", {"home": r0, "map": r1, "layers": r1b, "plan": r2, "night map": r3})
        # Dec 14 (plans/status/ios-root-band.md): the iPhone paints that strip from the root's own color, not the :has() rules, so home.js
        # also sets it inline on <html>: Home's (the bar's) color on Home, the map's on the map, in Day and in Night, following each switch
        INL = "[document.documentElement.style.backgroundColor, getComputedStyle(document.documentElement).backgroundColor]"
        await pg.click('#brandHome'); await section(pg, 'home'); i0 = await pg.evaluate(INL)
        await pg.click('#mapTile'); await section(pg, 'map'); i1 = await pg.evaluate(INL)
        await pg.evaluate("sfcT.S.screen = 'day'; sfcT.screenApply()"); await painted(pg); i2 = await pg.evaluate(INL)
        await pg.click('#btnLayers'); await shown(pg, '#btnAll'); await pg.click('#btnAll'); await section(pg, 'map', 'layers'); i3 = await pg.evaluate(INL); await pg.click('#sheetClose'); await patient.until(pg, "document.querySelector('#sheet').dataset.state === 'closed'"); await section(pg, 'map')
        await pg.click('#brandHome'); await section(pg, 'home'); i4 = await pg.evaluate(INL)
        bar = await pg.evaluate("(b => b && !b.hidden ? getComputedStyle(b).backgroundColor : null)(document.querySelector('#hbar'))")
        check("the_root_color_is_set_inline_too_homes_on_home_the_maps_on_the_map_in_night_and_day_and_it_follows_each_switch",
              all(i[0] and i[0] == i[1] for i in (i0, i1, i2, i3, i4)) and i1[0] == "rgb(14, 21, 25)" and i2[0] == "rgb(250, 246, 238)"
              and (i3[0] != i2[0] or i3[1] == i2[1]) and i4[0] == i2[0] and (bar is None or bar in ("rgba(0, 0, 0, 0)", i4[0])),
              {"night home": i0, "night map": i1, "day map": i2, "day layers": i3, "day home": i4, "bar": bar})
        await ctx.close()
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route('**/*', lambda r: r.abort() if r.request.url.endswith('.js') or not r.request.url.startswith(BASE) else r.continue_())
        await pg.goto(BASE + "index.html", wait_until="load"); await painted(pg)
        r = await pg.evaluate("[!document.querySelector('#home').hidden, getComputedStyle(document.documentElement).backgroundColor]")
        check("homes_black_root_needs_no_script_its_there_from_the_first_paint", r == [True, "rgb(10, 11, 12)"], r)
        await ctx.close()

        # ---- fixes-data (Dec 14; plans/status/fixes-data.md): Home says how old each reading is, and words match the numbers shown
        CELL = """(lab => { const c = [...document.querySelectorAll('#line .hcell')].find(x => x.querySelector('.hlab').textContent === lab); if (!c) return null; const s = c.querySelector('.hsub');
          return [c.querySelector('.hval').textContent, s.textContent, s.classList.contains('old')]; })"""
        def cur_end(hours, grids=None):   # every surface grid's newest radar hour (or only the named grids') set so many hours before the pinned clock
            t = (FIX - datetime.timedelta(hours=hours)).strftime('%Y-%m-%dT%H:00Z')
            def fn(body):
                for g in body['grids']:
                    if grids is None or g.get('name') in grids: g['nowEnd'] = t
            return fn
        # The current is still available on Today. Old observations cannot supply a direction.
        READ_CUR = "() => window.sfcT.home.lineCells().cells.find(c=>c.label==='Current')"
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", edits={"**/data/currents.json": cur_end(9)}, until="!!sfcT.C")
        c9 = await pg.evaluate(READ_CUR)
        check("a_nine_hour_old_reading_has_no_direction_on_today_and_shows_its_age", c9 and c9["value"] == "—" and c9["sub"] == "9 h old" and c9["old"], c9)
        tide = await pg.evaluate(CELL, "Tide")
        check("missing_tide_cannot_be_confused_with_zero_height", tide and tide[0] == "—" and tide[1] == "No data" and not await pg.evaluate(CELL,"Current"), tide)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", edits={"**/data/currents.json": cur_end(3)}, until="!!sfcT.C")
        c3 = await pg.evaluate(READ_CUR)
        check("a_three_hour_old_current_is_available_on_today", c3 and c3["value"] != "—" and not c3["old"] and "old" not in c3["sub"], c3)
        await ctx.close()
        # Marina del Rey is past the 2 km grid. Never present the fresher nearshore hour for an old offshore point.
        ctx, pg, errs = await page(state={"port": 7}, ver="0.28.0", edits={"**/data/currents.json": cur_end(8, ("6 km",))}, until="document.querySelector('#curNow').textContent.includes('No radar reading')")
        cn = await pg.locator('#curNow').text_content()
        cm = await pg.evaluate(READ_CUR)
        check("an_old_offshore_reading_at_marina_del_rey_cannot_use_the_nearshore_hour", "No radar reading near this harbor" in cn and "9:00" not in cn.split("First forecast")[0] and "origin Dec 11, 9:00 AM" in cn and cm["value"]=="—" and cm["sub"]=="8 h old", [cn,cm])
        await ctx.close()
        # 3. Refresh claims only what it reached: the warnings and the Weather Service forecast don't load here; a build from another day names the day
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", aborts=["https://api.weather.gov/**"], data=lambda body: body.update(built="2026-12-10T19:37Z"))
        await pg.evaluate("document.querySelector('[data-refresh]').click()")
        await patient.until(pg, "document.querySelector('#toast').textContent.includes('update')", 40000)
        tt = await pg.evaluate("document.querySelector('#toast').textContent")
        check("fixes_data_3_refresh_never_says_it_checked_warnings_or_forecasts_that_failed", "update" in tt and not re.search(r"(?i)warnings[^.]*checked just now", tt) and not re.search(r"(?i)forecasts?[^.]*checked just now", tt)
              and re.search(r"(?i)couldn’t check[^.]*warnings", tt), tt)
        check("fixes_data_3_refresh_names_the_day_of_a_build_from_another_day", "Thu 11:37" in tt, tt)
        await ctx.close()
        # 6. Ensenada's forecast is the wind map's copy: its age is the wind map's, so with a map built 20 hours ago the next days' box says 20 h old
        # (Kyle, Dec 23: the line left the Plan tile for that box, which keeps a forecast's numbers for 48 hours and says how old it is after 12)
        NEAR = "document.querySelector('#nextDays tr[data-row=near]').innerText.replace(/\\s+/g, ' ')"
        ctx, pg, errs = await page(state={"port": 12}, ver="0.28.0", until="document.querySelector('#nextDays tr[data-row=near]')?.querySelector('td')?.textContent.includes('kn')")
        mx_fresh = await pg.evaluate(NEAR)
        check("fixes_data_6_control_a_fresh_wind_map_gives_ensenada_its_next_morning_line", bool(re.match(r"Near port [A-Z]+ [\d–]+ kn", mx_fresh)) and "old" not in mx_fresh, mx_fresh)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 12}, ver="0.28.0", until="document.querySelector('#nextDays tr[data-row=near]')?.textContent.includes('20 h old')", edits={"**/data/wind.json": lambda body: body.update(built=(FIX - datetime.timedelta(hours=20)).strftime('%Y-%m-%dT%H:%M:%S+00:00'))})
        mx_old = await pg.evaluate(NEAR); plan = await pg.evaluate(TILE + "('plan')")
        saved = await pg.evaluate("(() => { const k = sfcT.home.fcKey(), f = k ? JSON.parse(localStorage.getItem('sfc.' + k) || 'null') : null; return f ? [f.at, f.made] : null; })()")
        check("fixes_data_6_a_wind_map_20_hours_old_is_not_a_fresh_forecast_for_ensenada", "20 h old" in mx_old and "AM:" not in plan["sub"] and saved and saved[0] <= MS - 19 * 3600000, {"box": mx_old, "tile": plan, "saved": saved})
        await ctx.close()
        # 11. the wind word goes with the number shown: 14.6 kn shows as 15 KN, and 15 is Fresh, not Moderate
        def wind146(body):
            for s in body['stations']:
                if s.get('windKn') is not None: s['windKn'] = 14.6
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", edits={"**/data/now.json": wind146},
            until="sfcT.NOW && document.querySelector('#line').getAttribute('aria-label') === sfcT.home.lineCells(true).sentence")
        w146 = await pg.evaluate(CELL, "Wind"); l146 = await pg.evaluate("document.querySelector('#line').getAttribute('aria-label')")
        check("fixes_data_11_wind_of_14_6_kn_shows_15_kn_and_is_called_fresh", w146 is not None and w146[0].endswith("15 KN") and w146[1] == "Fresh" and "fresh" in (l146 or "").lower() and "moderate" not in (l146 or "").lower(), {"cell": w146, "line": l146})
        await ctx.close()

        # ---- 13. Home is the first thing painted (it's in the page itself), and it never traps the app behind it
        html = urllib.request.urlopen(BASE + "index.html").read().decode()
        first = re.search(r'<section id="home"[^>]*>', html).group(0)
        check("home_is_in_the_page_itself_so_it_paints_before_the_maps_code_loads", "hidden" not in first and html.index('src="home.js"') < html.index('src="vendor/leaflet.js"'), first)
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.route("**/home.js", lambda r: r.abort())
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await panel_ready(pg, 'layers')
        s = await st(pg)
        check("if_homes_own_file_doesnt_load_the_app_is_as_before", not s["home"] and s["sheetShown"] and "layers" in s["tabs"], s)
        await ctx.close()
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.route("**/app.js", lambda r: r.fulfill(status=200, content_type='application/javascript', body="throw new Error('the map code broke');"))
        await pg.goto(BASE + "index.html", wait_until="load")
        # Boot retries a missing script once. A locator follows the reload to the final retry prompt.
        await pg.locator("#partLost[data-tap='1']").wait_for(state="visible", timeout=60000)
        await pg.locator("#home[hidden]").wait_for(state="attached", timeout=60000)
        gone = await pg.evaluate("document.querySelector('#home').hidden")
        check("if_the_maps_code_fails_home_gets_out_of_the_way", gone)
        await ctx.close()

        # ---- 8b. the tides, the wind and group news arrive in the first seconds and change a tile's words: a tap that has begun still counts
        # (a mouse press, on the words of the four small tiles and on the Map tile's tide; a touch in Chromium never lost it)
        for go, sec, on in (("groups", "groups", ""), ("plan", "plan", ""), ("log", "log", ""), ("settings", "settings", ""), ("map", "map", "#line .hcell:last-child .hval")):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", tides=TIDES)
            WORDS = "document.querySelector('#tiles [data-go=plan] .htsub').textContent"; was = await pg.evaluate(WORDS)
            r = await pg.evaluate("q => { const b = document.querySelector(q).getBoundingClientRect(); return [b.x + 12, b.y + b.height / 2]; }", on or f"#tiles [data-go={go}] .htname")
            await pg.mouse.move(*r); await pg.mouse.down(); await pg.clock.set_system_time(FIX + datetime.timedelta(hours=7)); await pg.evaluate("document.querySelector('#homePic').style.width = '50%'")
            await patient.until(pg, f"({WORDS}) !== {json.dumps(was)}", 4000)
            now = await pg.evaluate(WORDS); await pg.mouse.up(); await section(pg, sec); got = await pg.evaluate("document.body.dataset.sec")
            check(f"a_tap_on_{go}_counts_when_a_tiles_words_change_during_it", was != now and got == sec and not errs, [was, now, got, errs]); await ctx.close()

        # ---- 9. small and large phones: Home's first row shows without scrolling, nothing runs off the side
        for name, vp in (("iPhone SE", (375, 667)), ("iPhone 15 Pro Max", (430, 932))):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", vp=vp)
            m = await pg.evaluate("({ line: document.querySelector('#line').getBoundingClientRect().bottom, row: document.querySelector('#tiles .htile').getBoundingClientRect().bottom, h: innerHeight, sw: document.querySelector('#home').scrollWidth, cw: document.querySelector('#home').clientWidth })")
            check(f"{name}: the one line shows without scrolling, and nothing runs off the side", m["line"] <= m["h"] and m["sw"] <= m["cw"], m)
            await pg.screenshot(path=f"{OUT}/home-{name.replace(' ', '').lower()}.png")
            if vp[0] == 375:   # Plan's three tabs fit a small phone: 44 px to tap, no label cut short
                await pg.click('#tiles [data-go="plan"]'); await section(pg, 'plan'); await pg.click('.tabs [data-tab="trip"]'); await panel_ready(pg, 'trip')
                tb = await pg.evaluate("[...document.querySelectorAll('.tabs button')].filter(b => b.offsetParent !== null).map(b => { const r = b.getBoundingClientRect(); return [b.textContent, Math.round(r.width), Math.round(r.height), b.scrollWidth <= b.clientWidth, r.right <= innerWidth]; })")
                check(f"{name}: plans_three_tabs_fit_with_44_px_targets", [x[0] for x in tb] == ["Today", "Trip plan", "Spots"] and all(w >= 44 and hh >= 44 and fit and inside for _, w, hh, fit, inside in tb), tb)
                await pg.screenshot(path=f"{OUT}/plan-trip-se.png")
            check(f"{name}: no page errors", not errs, errs)
            await ctx.close()
        await b.close()
    say(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
