"""v0.29.0, Home (spec: Home screen, approved by Kyle Dec 12; "In the live app (v0.29.0)").
Every fresh start opens Home: the name and the home-port button, the big Map tile (today's temperatures around the port, any
marine warning, the one line: wind, waves, water, current), then Groups, Plan, Log book and Settings. A new phone is asked its
harbor once; a phone from before v0.29 keeps its own. Each section opens in the panel with only its own tabs; the map has no
tab bar and a Layers button; the SD mark and the back gesture go Home. Share links still open the map. CFG.home = false is the
app as in v0.28 (CFG.homeScreen = false), and each section's tile has its own switch (Bennett's rule).
The deploy runs this on the minified build (daily.yml minifies before its gate), so nothing here may depend on app.js's exact text.
    python3 tools/run_gate.py --only test_home.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_home.py)"""
import asyncio, base64, datetime, json, os, re, sys, time
from playwright.async_api import async_playwright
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
def b64u(n): return base64.urlsafe_b64encode(os.urandom(n)).decode().rstrip("=")
def group(gid, name): return {"i": gid, "k": b64u(32), "j": b64u(16), "n": name, "at": MS - 5 * 86400000, "own": True}
G1, G2 = "A" * 22, "B" * 22
CHAT1 = [{"id": "m1", "ts": MS - 26 * 3600000, "by": "Max", "x": "Leaving the dock at 5"}, {"id": "m2", "ts": MS - 3 * 3600000, "by": "Bennett", "x": "Yellowtail under the birds off La Jolla"}]
CHAT2 = [{"id": "n1", "ts": MS - 40 * 60000, "by": "Brendan", "x": "Bait barge has sardines"}]
# the switches in app.js as served, plain or minified: (pattern, what it becomes)
ON = r"(?:true|!0)"
HOME_OFF = (r"homeScreen:\s*" + ON, "homeScreen:false")
PLAN_TILE_OFF = (r"(homeTiles:\s*\{\s*groups:\s*" + ON + r",\s*plan:\s*)" + ON, r"\1false")
SMART_OFF = (r"homeSmart:\s*\{[^}]*\}", "homeSmart:{planOrder:false,chatFirst:false,tileNews:false}")
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:600] if info is not None else ''}")

STATE = """(() => ({ sec: document.body.dataset.sec, home: !document.querySelector('#home').hidden, picker: !document.querySelector('#ports').hidden,
  hash: location.hash, sheet: document.querySelector('#sheet').dataset.state, card: !document.querySelector('#setCard').hidden,
  tabs: [...document.querySelectorAll('.tabs button')].filter(b => b.offsetParent !== null).map(b => b.dataset.tab),
  panel: [...document.querySelectorAll('.panel')].filter(p => !p.hidden).map(p => p.id),
  sheetShown: (() => { const r = document.querySelector('#sheet').getBoundingClientRect(); return getComputedStyle(document.querySelector('#sheet')).visibility !== 'hidden' && r.top < innerHeight - 1; })() }))()"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, ver=None, alerts=NONE, path="index.html", vp=(390, 844), patch=None, extra=None, tides=None):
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
            if patch:   # the switches: app.js as served, with one value changed. The deploy's gate runs on the minified build
                # (true is !0 there, with no spaces), so each switch is found by a pattern that reads both, never by exact text.
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat, to in patch:
                        body, n = re.subn(pat, to, body, count=1)
                        if n != 1: errs.append(f"switch not found in app.js as served: {pat}")   # fails the block's no_page_errors check
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.goto(BASE + path, wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
            return ctx, pg, errs
        st = lambda pg: pg.evaluate(STATE)
        TILE = """(id => { const t = document.querySelector(`#tiles [data-go="${id}"]`); return { sub: t.querySelector('.htsub').textContent, dot: (t.querySelector('.hdot') || {}).textContent || '' }; })"""
        CARD = """(() => { const c = document.querySelector('#crewCard'); return { open: !c.hidden, kind: c.dataset.kind || '', title: (c.querySelector('.lf-head strong') || {}).textContent || '',
          msgs: [...c.querySelectorAll('#chList li[data-c] p')].map(p => p.textContent) }; })()"""
        one = seed(crews=[group(G1, "The boat")], crewChat={G1: CHAT1}, crewMe="Kyle")

        # ---- 1. a new phone: Home, and the one-time port question first
        ctx, pg, errs = await page(alerts=GALE)
        s0 = await st(pg)
        ports = await pg.evaluate("[...document.querySelectorAll('#portList button')].map(b => b.innerText.replace(/\\s+/g, ' ').trim())")
        close = await pg.evaluate("!document.querySelector('#portsClose').hidden")
        check("new_phone_opens_home_with_the_port_question_first", s0["home"] and s0["picker"] and s0["sec"] == "home" and s0["hash"] == "" and not close and len(ports) == 13
              and ports[0] == "SANTA BARBARA" and ports[-1] == "ENSENADA MEXICO", {"s": s0, "ports": ports, "close": close})
        await pg.screenshot(path=f"{OUT}/ports-new-phone.png")
        await pg.click('#portList button:has-text("Mission Bay")'); await pg.wait_for_timeout(700)
        h = await pg.evaluate("""(() => ({ port: document.querySelector('#portBtn .hpn').textContent, picker: !document.querySelector('#ports').hidden,
          tiles: [...document.querySelectorAll('#tiles .htile')].map(t => t.querySelector('.hnum').textContent + ' ' + t.querySelector('.htname').textContent),
          labs: [...document.querySelectorAll('#line .hlab')].map(x => x.textContent), vals: [...document.querySelectorAll('#line .hval')].map(x => x.textContent),
          line: document.querySelector('#line').getAttribute('aria-label'), chip: document.querySelector('#warnChip').hidden ? null : document.querySelector('#warnChip').innerText.trim(),
          chipBg: getComputedStyle(document.querySelector('#warnChip')).backgroundColor, age: document.querySelector('#ageChip').hidden ? null : document.querySelector('#ageChip').innerText.trim(),
          theme: document.querySelector('meta[name=theme-color]').content, text: document.querySelector('#home').innerText,
          pic: (() => { const c = document.querySelector('#homePic'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] !== 30 || d[i + 1] !== 33) n++; return n / (d.length / 4); })(),
          portIdx: sfcT.S.port }))()""")
        check("then_home_the_port_the_map_tile_and_four_sections_in_kyles_order", h["port"] == "Mission Bay" and not h["picker"] and h["portIdx"] == 2
              and h["tiles"] == ["2 Groups", "3 Plan", "4 Log book", "5 Settings"] and h["labs"] == ["Wind", "Waves", "Water", "Current"], h)
        check("the_one_line_reads_the_buoys_and_current_outside_the_harbor_and_never_says_go_or_safe", bool(re.match(r"^At Mission Bay: .*", h["line"] or ""))
              and all(v and v != "—" for v in h["vals"]) and not re.search(r"\b(go|safe)\b", (h["line"] or "") + " " + h["text"], re.I), {"line": h["line"], "vals": h["vals"]})
        check("a_gale_warning_offshore_shows_as_a_red_chip", h["chip"] == "GALE WARNING OFFSHORE" and h["chipBg"] == "rgb(255, 77, 77)", {"chip": h["chip"], "bg": h["chipBg"]})
        check("the_picture_shows_temperatures_and_says_how_old_they_are", h["pic"] > 0.3 and bool(re.match(r"^TEMPS (\w{3} )?\d{1,2}:\d{2} [AP]M$", h["age"] or "")), {"pic": h["pic"], "age": h["age"]})
        check("home_is_near_black_up_to_the_status_bar", h["theme"] == "#0A0B0C", h["theme"])
        INERT = "Object.fromEntries(['top', 'map', 'modes', 'tools', 'sheet', 'home'].map(i => [i, !!document.getElementById(i).inert]))"
        under = await pg.evaluate(INERT)
        check("what_is_under_home_is_out_of_reach_of_keyboard_and_screen_readers", under == {"top": True, "map": True, "modes": True, "tools": True, "sheet": True, "home": False}, under)
        over = await pg.evaluate("(() => { const c = document.querySelector('#newsCard'); c.hidden = false; const r = c.getBoundingClientRect(), ok = document.elementFromPoint(r.left + r.width / 2, r.top + 20).closest('#newsCard') !== null && !c.inert; c.hidden = true; return ok; })()")
        check("the_whats_new_card_shows_over_home", over)
        await pg.screenshot(path=f"{OUT}/home-iphone15.png")
        # the same readings as Plan's Today (one source of truth)
        today = await pg.evaluate("[...document.querySelectorAll('#nowFacts dd strong')].map(x => x.textContent)")
        wind = [v for v in h["vals"] if v.endswith(" KN") or v == "CALM"]
        kn = re.search(r"(\d+) KN", wind[0]).group(1) if wind and wind[0] != "CALM" else None
        check("home_agrees_with_plans_today", kn is None or any(t.startswith(f"{kn} kn") for t in today), {"home": h["vals"], "today": today})
        # Home's tap targets and text sizes
        sz = await pg.evaluate("""[...document.querySelectorAll('#home button, #home a')].map(e => { const r = e.getBoundingClientRect(); return [e.id || e.className, Math.round(r.width), Math.round(r.height)]; })""")
        check("home_tap_targets_are_44_px_or_more", all(w >= 44 and hh >= 44 for _, w, hh in sz), sz)
        wide = await pg.evaluate("document.documentElement.scrollWidth <= innerWidth && document.querySelector('#home').scrollWidth <= document.querySelector('#home').clientWidth")
        check("no_sideways_scrolling", wide)

        # ---- 2. a fresh start opens Home again; the port is kept and not asked again
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
        s1 = await st(pg)
        check("a_fresh_start_opens_home_and_doesnt_ask_again", s1["home"] and not s1["picker"] and s1["sec"] == "home" and await pg.text_content('#portBtn .hpn') == "Mission Bay", s1)

        # ---- 3. the Map tile: the map, no tab bar, a Layers button; the SD mark and the back gesture go Home
        await pg.click('#mapTile'); await pg.wait_for_timeout(500)
        s2 = await st(pg)
        lay = await pg.evaluate("(() => { const b = document.querySelector('#btnLayers'), r = b.getBoundingClientRect(); return { shown: b.offsetParent !== null, w: r.width, label: b.getAttribute('aria-label') }; })()")
        brand = await pg.evaluate("(() => { const b = document.querySelector('#brandHome'); return { tag: b.tagName, disabled: b.disabled, label: b.getAttribute('aria-label') }; })()")
        under = await pg.evaluate(INERT)
        check("and_back_in_reach_on_the_map", not any(under.values()), under)
        check("the_map_tile_opens_the_map_with_no_tab_bar", not s2["home"] and s2["sec"] == "map" and s2["hash"] == "#map" and s2["sheet"] == "closed" and not s2["sheetShown"] and s2["tabs"] == [], s2)
        check("the_map_has_a_layers_button", lay["shown"] and lay["w"] >= 44 and lay["label"] == "Layers", lay)
        check("the_sd_mark_is_the_home_button", brand == {"tag": "BUTTON", "disabled": False, "label": "Saltwater Dashboard Home"}, brand)
        await pg.screenshot(path=f"{OUT}/map-iphone15.png")
        await pg.click('#btnLayers'); await pg.wait_for_timeout(500)
        s3 = await st(pg)
        check("layers_opens_the_layers_panel_on_the_map_with_no_tabs", s3["sec"] == "map" and s3["hash"] == "#map" and s3["sheet"] == "half" and s3["panel"] == ["p-layers"] and s3["tabs"] == [] and s3["sheetShown"], s3)
        await pg.click('#btnLayers'); await pg.wait_for_timeout(400)
        check("layers_again_closes_it", (await st(pg))["sheet"] == "closed")
        await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        s4 = await st(pg)
        await pg.go_back(); await pg.wait_for_timeout(400); s5 = await st(pg)
        await pg.go_back(); await pg.wait_for_timeout(400); s6 = await st(pg)
        check("sd_mark_goes_home_and_the_back_gesture_retraces", s4["home"] and s4["hash"] == "" and s5["sec"] == "map" and not s5["home"] and s6["home"] and s6["sec"] == "home", [s4, s5, s6])

        # ---- 4. the sections: each in the panel with only its own tabs; back goes Home
        async def tile(name):
            await pg.click(f'#tiles [data-go="{name}"]'); await pg.wait_for_timeout(600); return await st(pg)
        s = await tile("plan")
        check("plan_opens_today_with_spots_as_its_second_tab", s["sec"] == "plan" and s["hash"] == "#plan" and s["sheet"] == "full" and s["tabs"] == ["today", "spots"] and s["panel"] == ["p-today"], s)
        await pg.screenshot(path=f"{OUT}/plan-iphone15.png")
        await pg.click('.tabs [data-tab="spots"]'); await pg.wait_for_timeout(400); s = await st(pg)
        check("spots_inside_plan", s["sec"] == "plan" and s["panel"] == ["p-spots"] and s["hash"] == "#plan", s)
        await pg.go_back(); await pg.wait_for_timeout(400); s = await st(pg)
        check("back_from_plan_goes_home", s["home"] and s["sec"] == "home" and s["sheet"] == "closed", s)
        s = await tile("log")
        check("log_book_opens_mine_with_the_catch_log_as_its_second_tab", s["sec"] == "log" and s["hash"] == "#log" and s["tabs"] == ["marks", "log"] and s["panel"] == ["p-marks"], s)
        await pg.click('.tabs [data-tab="log"]'); await pg.wait_for_timeout(400); s = await st(pg)
        check("the_catch_log_inside_log_book", s["panel"] == ["p-log"] and s["sec"] == "log", s)
        await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        s = await tile("log")
        check("log_book_remembers_its_last_tab", s["panel"] == ["p-log"], s)
        await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        s = await tile("groups")
        check("groups_opens_group_chats_with_no_tabs", s["sec"] == "groups" and s["hash"] == "#groups" and s["tabs"] == [] and s["panel"] == ["p-groups"] and s["sheet"] == "full", s)
        await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        s = await tile("settings")
        check("settings_opens_the_settings_card_with_the_home_port", s["sec"] == "settings" and s["hash"] == "#settings" and s["card"] and await pg.evaluate("document.querySelector('#port').selectedOptions[0].textContent") == "Mission Bay", s)
        await pg.click('#setClose'); await pg.wait_for_timeout(400); s = await st(pg)
        check("settings_close_goes_back_home", s["home"] and not s["card"], s)

        # ---- 5. doors from the map: the stamp opens Plan; closing a section's panel, or showing a place, leaves the map
        await pg.click('#mapTile'); await pg.wait_for_timeout(400)
        await pg.click('#stamp'); await pg.wait_for_timeout(500); s = await st(pg)
        check("the_stamp_opens_plans_today", s["sec"] == "plan" and s["panel"] == ["p-today"] and s["hash"] == "#plan", s)
        await pg.click('#sheetClose'); await pg.wait_for_timeout(500); s = await st(pg)
        await pg.click('#stamp'); await pg.wait_for_timeout(400); await pg.click('#btnLayers'); await pg.wait_for_timeout(500); s2 = await st(pg)
        check("layers_from_a_section_is_the_maps_layers_panel", s2["sec"] == "map" and s2["panel"] == ["p-layers"] and s2["sheet"] == "half" and s2["tabs"] == [], s2)
        await pg.click('#btnLayers'); await pg.wait_for_timeout(400); await pg.go_back(); await pg.wait_for_timeout(400); s2 = await st(pg)
        check("and_one_step_back_is_home", s2["home"], s2)
        await pg.click('#mapTile'); await pg.wait_for_timeout(400); await pg.click('#stamp'); await pg.wait_for_timeout(500); await pg.click('#sheetClose'); await pg.wait_for_timeout(500); s = await st(pg)
        check("closing_a_sections_panel_leaves_the_map", s["sec"] == "map" and s["hash"] == "#map" and s["sheet"] == "closed" and not s["home"], s)
        await pg.go_back(); await pg.wait_for_timeout(400); s = await st(pg)
        check("and_home_is_under_it", s["home"], s)
        await pg.click('#tiles [data-go="plan"]'); await pg.wait_for_timeout(500); await pg.click('.tabs [data-tab="spots"]'); await pg.wait_for_timeout(400)
        first = await pg.query_selector('#spotList button[data-spot]')
        if first: await first.click(); await pg.wait_for_timeout(700)
        s = await st(pg)
        check("a_spot_from_the_list_shows_on_the_map", first is not None and s["sec"] == "map" and s["hash"] == "#map" and not s["sheetShown"], s)
        check("no_page_errors_new_phone", not errs, errs)
        await ctx.close()

        # ---- 6. a phone from before v0.29 keeps its harbor: Home, no question
        ctx, pg, errs = await page(state={"port": 3}, ver="0.28.0")
        s = await st(pg)
        check("a_phone_from_before_home_keeps_its_harbor_and_isnt_asked", s["home"] and not s["picker"] and await pg.text_content('#portBtn .hpn') == "Point Loma", s)
        # the port button changes it, and the change reaches the rest of the app
        await pg.click('#portBtn'); await pg.wait_for_timeout(300)
        close = await pg.evaluate("!document.querySelector('#portsClose').hidden")
        await pg.click('#portList button:has-text("Oceanside Harbor")'); await pg.wait_for_timeout(700)
        ch = await pg.evaluate("({ btn: document.querySelector('#portBtn .hpn').textContent, port: sfcT.S.port, sel: document.querySelector('#port2').selectedOptions[0].textContent, line: document.querySelector('#line').getAttribute('aria-label') })")
        check("the_port_button_changes_the_harbor_everywhere", close and ch["btn"] == "Oceanside Harbor" and ch["port"] == 1 and ch["sel"] == "Oceanside Harbor" and ch["line"].startswith("At Oceanside Harbor:"), ch)
        check("no_page_errors_existing_phone", not errs, errs)
        await ctx.close()

        # ---- 7. a section's address opens it, with Home under it; share links still open the map
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", path="index.html#plan")
        s = await st(pg); await pg.go_back(); await pg.wait_for_timeout(400); sb = await st(pg)
        check("an_address_opens_its_section_with_home_under_it", s["sec"] == "plan" and s["panel"] == ["p-today"] and not s["home"] and sb["home"], [s, sb])
        await ctx.close()
        link = "index.html#spots=" + __import__('base64').urlsafe_b64encode(json.dumps({"s": [["Test reef", 32.70123, -117.30123, "pin", ""]]}).encode()).decode().rstrip("=")
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", path=link)
        s = await st(pg); card = await pg.evaluate("!document.querySelector('#shareIn').hidden")
        check("a_share_link_opens_the_map_and_its_card_not_home", not s["home"] and s["sec"] == "map" and card, {"s": s, "card": card})
        await pg.click('#siNo'); await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        await pg.evaluate(f"location.hash = {json.dumps(link.split('index.html')[1])}"); await pg.wait_for_timeout(700)
        s = await st(pg); card = await pg.evaluate("!document.querySelector('#shareIn').hidden")
        await pg.go_back(); await pg.wait_for_timeout(400); sb = await st(pg)
        check("a_link_opened_while_home_is_up_shows_the_map_and_back_is_home", not s["home"] and s["sec"] == "map" and card and sb["home"], {"s": s, "card": card, "sb": sb})
        await pg.click('#mapTile'); await pg.wait_for_timeout(400)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600)
        s = await st(pg); await pg.go_back(); await pg.wait_for_timeout(400); sb = await st(pg)
        check("a_reload_on_the_maps_address_keeps_the_map_one_step_from_home", s["sec"] == "map" and not s["home"] and sb["home"], {"s": s, "sb": sb})
        check("no_page_errors_links", not errs, errs)
        await ctx.close()

        # ---- 8. the switches (Bennett's rule): a section's tile off; Home off is the app as in v0.28
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", patch=[PLAN_TILE_OFF])
        t = await pg.evaluate("[...document.querySelectorAll('#tiles .htile')].map(t => t.querySelector('.hnum').textContent + ' ' + t.querySelector('.htname').textContent)")
        await pg.evaluate("location.hash = '#plan'"); await pg.wait_for_timeout(400); s = await st(pg)
        check("a_tile_switched_off_is_gone_and_its_address_opens_home", t == ["2 Groups", "3 Log book", "4 Settings"] and s["home"], {"tiles": t, "s": s})
        check("no_page_errors_tile_off", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one, tides=TIDES, patch=[SMART_OFF])
        t = [await pg.evaluate(TILE + "('groups')"), await pg.evaluate(TILE + "('plan')")]
        await pg.click('#tiles [data-go="groups"]'); await pg.wait_for_timeout(600)
        c = await pg.evaluate(CARD); kept = await pg.evaluate("({ first: document.querySelector('#p-today .todayhead').nextElementSibling.id, jump: !!document.querySelector('#planJump') })")
        check("the_smart_pieces_switch_off_one_by_one", t[0]["sub"] == "Group chats, hot bites, live spots" and t[0]["dot"] == "2" and t[1]["sub"] == "Today’s details for your port, and spots"
              and not c["open"] and kept == {"first": "boatBox", "jump": False}, {"t": t, "c": c, "kept": kept})
        check("no_page_errors_smart_off", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", patch=[HOME_OFF])
        s = await st(pg)
        off = await pg.evaluate("(() => { const b = document.querySelector('#brandHome'); return { disabled: b.disabled, label: b.getAttribute('aria-label'), layers: document.querySelector('#btnLayers').offsetParent !== null, homeon: document.body.classList.contains('homeon') }; })()")
        kept = await pg.evaluate("({ first: document.querySelector('#p-today .todayhead').nextElementSibling.id, jump: !!document.querySelector('#planJump') })")
        check("home_switched_off_keeps_todays_own_order", kept == {"first": "boatBox", "jump": False}, kept)
        check("home_switched_off_is_the_app_as_before", not s["home"] and not s["picker"] and s["tabs"] == ["layers", "today", "spots", "marks", "log", "groups"] and s["sheetShown"] and off == {"disabled": True, "label": "Saltwater Dashboard", "layers": False, "homeon": False}, {"s": s, "off": off})
        check("no_page_errors_switches", not errs, errs)
        await ctx.close()

        # ---- 10. Groups, made smart (Kyle, Dec 12): the tile says what's waiting, and the chat is one tap away
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one)
        t = await pg.evaluate(TILE + "('groups')")
        check("the_groups_tile_says_how_many_are_new_and_the_newest_one", t["dot"] == "2" and "Bennett" in t["sub"] and "3 h ago" in t["sub"] and "Yellowtail under the birds" in t["sub"], t)
        await pg.click('#tiles [data-go="groups"]'); await pg.wait_for_timeout(900)
        s, c = await st(pg), await pg.evaluate(CARD)
        check("in_one_group_the_tile_opens_its_chat_at_once", s["sec"] == "groups" and c["open"] and c["kind"] == "chat" and "The boat" in c["title"] and c["msgs"] == ["Leaving the dock at 5", "Yellowtail under the birds off La Jolla"], {"s": s, "c": c})
        await pg.screenshot(path=f"{OUT}/groups-chat.png")
        await pg.click('#crewCard [data-cx]'); await pg.wait_for_timeout(400)
        s, c = await st(pg), await pg.evaluate(CARD)
        row = await pg.evaluate("(() => { const li = document.querySelector('#crewList li'); return { text: li.innerText.replace(/\\s+/g, ' ').trim(), chat: !!li.querySelector('[data-chat]') }; })()")
        check("closing_the_chat_leaves_the_groups_list_with_each_groups_newest_message_and_a_chat_button", s["sec"] == "groups" and s["panel"] == ["p-groups"] and s["sheetShown"] and not c["open"]
              and "Bennett: Yellowtail under the birds" in row["text"] and row["chat"], {"s": s, "c": c, "row": row})
        await pg.screenshot(path=f"{OUT}/groups-list.png")
        await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        t = await pg.evaluate(TILE + "('groups')")
        check("once_read_the_tile_stops_counting_them", t["dot"] == "" and "Bennett" in t["sub"], t)
        await pg.click('#tiles [data-go="groups"]'); await pg.wait_for_timeout(700)
        await pg.go_back(); await pg.wait_for_timeout(500)
        s, c = await st(pg), await pg.evaluate(CARD)
        check("leaving_groups_closes_the_chat", s["home"] and not c["open"], {"s": s, "c": c})
        check("no_page_errors_one_group", not errs, errs)
        await ctx.close()
        # the words follow the notifications' privacy choice
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=one + seed(pushWords=False))
        t = await pg.evaluate(TILE + "('groups')")
        check("with_words_off_the_tile_says_who_and_when_only", "Bennett" in t["sub"] and "3 h ago" in t["sub"] and "Yellowtail" not in t["sub"], t)
        await ctx.close()
        # several groups: the list, each with a Chat button
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", extra=seed(crews=[group(G1, "The boat"), group(G2, "Club")], crewChat={G1: CHAT1, G2: CHAT2}, crewMe="Kyle"))
        t = await pg.evaluate(TILE + "('groups')")
        await pg.click('#tiles [data-go="groups"]'); await pg.wait_for_timeout(700)
        s, c = await st(pg), await pg.evaluate(CARD)
        rows = await pg.evaluate("[...document.querySelectorAll('#crewList li')].map(li => ({ text: li.innerText.replace(/\\s+/g, ' ').trim(), chat: !!li.querySelector('[data-chat]') }))")
        check("in_several_groups_the_tile_shows_the_newest_of_all_and_opens_the_list", t["dot"] == "3" and "Brendan" in t["sub"] and "Bait barge has sardines" in t["sub"] and s["sec"] == "groups" and not c["open"]
              and len(rows) == 2 and all(r["chat"] for r in rows) and "Brendan: Bait barge has sardines" in rows[1]["text"], {"t": t, "s": s, "c": c, "rows": rows})
        await pg.click(f'#crewList [data-chat="{G2}"]'); await pg.wait_for_timeout(800)
        c = await pg.evaluate(CARD)
        check("a_groups_chat_button_opens_that_chat", c["open"] and c["kind"] == "chat" and "Club" in c["title"] and c["msgs"] == ["Bait barge has sardines"], c)
        check("no_page_errors_two_groups", not errs, errs)
        await ctx.close()
        # no group yet
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        t = await pg.evaluate(TILE + "('groups')")
        await pg.click('#tiles [data-go="groups"]'); await pg.wait_for_timeout(600)
        s, c = await st(pg), await pg.evaluate(CARD)
        check("in_no_group_the_tile_says_how_to_start_and_opens_the_groups_page", t["dot"] == "" and "Start a group" in t["sub"] and s["sec"] == "groups" and s["panel"] == ["p-groups"] and not c["open"], {"t": t, "s": s})
        await ctx.close()

        # ---- 11. Plan, made smart: the tile says what to plan around; Plan reads in trip order, with jump buttons
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", tides=TIDES)
        t = await pg.evaluate(TILE + "('plan')")
        check("the_plan_tile_gives_the_next_tide", "High 3.1 ft 2:05 PM" in t["sub"], t)
        key = await pg.evaluate("sfcT.home.fcKey()")   # the NWS forecast the app saved for just outside this harbor: tomorrow morning, west 8 knots, 3 feet
        am = int(datetime.datetime(2026, 12, 12, 12, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)
        fc = {"at": MS, "wind": [[am, 8 * 3600000, 14.8]], "dir": [[am, 8 * 3600000, 270]], "wave": [[am, 8 * 3600000, 0.9]]}
        await pg.evaluate(f"localStorage.setItem('sfc.' + {json.dumps(key)}, {json.dumps(json.dumps(fc))})")
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
        t = await pg.evaluate(TILE + "('plan')")
        check("and_the_next_mornings_wind_and_seas", "High 3.1 ft 2:05 PM" in t["sub"] and "Sat AM: W 8 kn, 3 ft" in t["sub"], t)
        await pg.screenshot(path=f"{OUT}/home-smart-tiles.png")
        await pg.click('#tiles [data-go="plan"]'); await pg.wait_for_timeout(800)
        order = await pg.evaluate("[...document.querySelector('#p-today').children].map(e => e.id || e.className.split(' ').pop()).filter(Boolean)")
        want = ["todayhead", "planJump", "headsBox", "alertBox", "nowBox", "fcBox", "upBox", "tidebox", "curBox", "planBox", "baitBox", "landBox", "boatBox", "anchorBox"]
        check("plan_reads_in_trip_order", order[:len(want)] == want, order)
        jump = await pg.evaluate("""[...document.querySelectorAll('#planJump button')].map(b => ({ label: b.textContent, shown: !b.hidden, part: !document.querySelector(b.dataset.to).hidden && document.querySelector(b.dataset.to).offsetParent !== null }))""")
        check("jump_buttons_show_only_for_parts_that_have_something", [j["label"] for j in jump] == ["Now", "Wind", "Tides", "Current", "Best bet", "Bait", "Counts", "Offline"] and all(j["shown"] == j["part"] for j in jump)
              and {"Now", "Tides", "Best bet", "Offline"} <= {j["label"] for j in jump if j["shown"]}, jump)
        await pg.click('#planJump button:has-text("Tides")'); await pg.wait_for_timeout(900)
        pos = await pg.evaluate("""(() => { const p = document.querySelector('#p-today'), j = document.querySelector('#planJump').getBoundingClientRect(), t = document.querySelector('#p-today .tidebox').getBoundingClientRect();
          return { scroll: Math.round(p.scrollTop), gap: Math.round(t.top - j.bottom), jumpTop: Math.round(j.top - p.getBoundingClientRect().top), on: document.querySelector('#planJump button.on') ? document.querySelector('#planJump button.on').textContent : '' }; })()""")
        check("a_jump_button_scrolls_to_its_part_and_the_buttons_stay_on_top", pos["scroll"] > 100 and -4 <= pos["gap"] <= 40 and -2 <= pos["jumpTop"] <= 60, pos)
        await pg.screenshot(path=f"{OUT}/plan-smart.png")
        sz = await pg.evaluate("[...document.querySelectorAll('#planJump button')].filter(b => !b.hidden).map(b => { const r = b.getBoundingClientRect(); return [b.textContent, Math.round(r.width), Math.round(r.height)]; })")
        check("jump_buttons_are_44_px_tall", all(h >= 44 and w >= 44 for _, w, h in sz), sz)
        # a plan made: the tile leads with the pick
        await pg.click('#planJump button:has-text("Best bet")'); await pg.wait_for_timeout(600)
        await pg.click('#planGo'); await pg.wait_for_selector('.plantitle', timeout=40000); await pg.wait_for_timeout(400)
        pick = await pg.evaluate("({ fish: document.querySelector('.plantitle b').textContent, best: /best bet/.test(document.querySelector('.plantitle').textContent) })")
        await pg.click('#brandHome'); await pg.wait_for_timeout(500)
        t = await pg.evaluate(TILE + "('plan')")
        check("after_a_plan_is_made_the_tile_leads_with_the_pick", bool(pick["fish"]) and t["sub"].startswith("Best bet " if pick["best"] else "Plan ") and pick["fish"] in t["sub"], {"pick": pick, "t": t})
        words = await pg.evaluate("document.querySelector('#tiles').innerText")
        check("the_tiles_never_say_go_or_safe", not re.search(r"\b(go|safe)\b", words, re.I), words)
        check("no_page_errors_plan", not errs, errs)
        await ctx.close()

        # ---- 12. a Settings button that does something: back where Settings was opened, or the map when that was Home (its card must show)
        ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0")
        await pg.click('#tiles [data-go="log"]'); await pg.wait_for_timeout(500)
        await pg.click('#btnSet'); await pg.wait_for_timeout(400); await pg.click('#setNews'); await pg.wait_for_timeout(700)
        s = await st(pg); news = await pg.evaluate("!document.querySelector('#newsCard').hidden")
        check("from_log_book_a_settings_button_returns_to_log_book", s["sec"] == "log" and s["panel"] == ["p-marks"] and s["sheetShown"] and news and not s["card"], {"s": s, "news": news})
        await pg.click('#newsOk'); await pg.click('#brandHome'); await pg.wait_for_timeout(400)
        await pg.click('#tiles [data-go="settings"]'); await pg.wait_for_timeout(400); await pg.click('#setNews'); await pg.wait_for_timeout(700)
        s = await st(pg); news = await pg.evaluate("(() => { const c = document.querySelector('#newsCard'), r = c.getBoundingClientRect(); return !c.hidden && document.elementFromPoint(r.left + r.width / 2, r.top + 30).closest('#newsCard') !== null; })()")
        check("from_home_a_settings_buttons_card_shows_over_the_map", s["sec"] == "map" and not s["home"] and news, {"s": s, "news": news})
        check("no_page_errors_settings", not errs, errs)
        await ctx.close()

        # ---- 13. Home is the first thing painted (it's in the page itself), and it never traps the app behind it
        import urllib.request
        html = urllib.request.urlopen(BASE + "index.html").read().decode()
        first = re.search(r'<section id="home"[^>]*>', html).group(0)
        check("home_is_in_the_page_itself_so_it_paints_before_the_maps_code_loads", "hidden" not in first and html.index('src="home.js"') < html.index('src="vendor/leaflet.js"'), first)
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.route("**/home.js", lambda r: r.abort())
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
        s = await st(pg)
        check("if_homes_own_file_doesnt_load_the_app_is_as_before", not s["home"] and s["sheetShown"] and "layers" in s["tabs"], s)
        await ctx.close()
        ctx = await b.new_context(viewport={'width': 390, 'height': 844}); pg = await ctx.new_page()
        await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        await pg.route("**/app.js", lambda r: r.fulfill(status=200, content_type='application/javascript', body="throw new Error('the map code broke');"))
        await pg.goto(BASE + "index.html", wait_until="load"); await pg.wait_for_timeout(500)
        gone = await pg.evaluate("document.querySelector('#home').hidden")
        check("if_the_maps_code_fails_home_gets_out_of_the_way", gone)
        await ctx.close()

        # ---- 9. small and large phones: Home's first row shows without scrolling, nothing runs off the side
        for name, vp in (("iPhone SE", (375, 667)), ("iPhone 15 Pro Max", (430, 932))):
            ctx, pg, errs = await page(state={"port": 2}, ver="0.28.0", vp=vp)
            m = await pg.evaluate("({ line: document.querySelector('#line').getBoundingClientRect().bottom, row: document.querySelector('#tiles .htile').getBoundingClientRect().bottom, h: innerHeight, sw: document.querySelector('#home').scrollWidth, cw: document.querySelector('#home').clientWidth })")
            check(f"{name}: the one line shows without scrolling, and nothing runs off the side", m["line"] <= m["h"] and m["sw"] <= m["cw"], m)
            await pg.screenshot(path=f"{OUT}/home-{name.replace(' ', '').lower()}.png")
            check(f"{name}: no page errors", not errs, errs)
            await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
