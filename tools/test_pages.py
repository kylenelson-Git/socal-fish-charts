"""v0.31.0, the section pages, slice 1 (spec: "Section dashboards: the requirement", Kyle Dec 12; Round 8 board D, board A's bar).
Plan and Trip plan open as full pages in the Home look, made of cards that show today's numbers (with their age when old, plain words
when there are none) and open the details the app already has. A bottom bar (Home, Map, Plan, Log book, Groups) on the section pages,
never on the map; on the map a clear Home button and a chat bubble with the unread count. The back gesture: a page to Home, the map to
where it came from; links still land where they show. Each piece has its own switch (CFG.pages: frame, plan, trip): off is v0.29.1.
The deploy runs this on the minified build (true is !0 there), so nothing here depends on app.js's exact text.
    python3 tools/run_gate.py --only test_pages.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_pages.py)"""
import asyncio, base64, datetime, json, os, re, sys, time, urllib.request
from plan_steps import plan_form, plan_ready
from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('PAGES_SHOTS', '/tmp/pages-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)   # the pinned data's moment (12:15 PM in San Diego), where the gate starts the clock
T0 = FIX.timestamp(); MS = int(T0 * 1000)
def iso(t): return time.strftime('%Y-%m-%dT%H:%M:%S+00:00', time.gmtime(t))
GALE = {"features": [{"properties": {"event": "Gale Warning", "onset": iso(T0 - 3600), "ends": iso(T0 + 86400), "headline": "test",
    "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": ["PZZ745"]}}}]}
STAMPED = {"type": "FeatureCollection", "updated": FIX.isoformat()}   # the Weather Service dates every list, an empty one too
NONE = {**STAMPED, "features": []}
TIDES = {"predictions": [{"t": "2026-12-11 07:44", "v": "2.1", "type": "L"}, {"t": "2026-12-11 14:05", "v": "3.1", "type": "H"}, {"t": "2026-12-11 20:40", "v": "0.4", "type": "L"},
    {"t": "2026-12-12 03:02", "v": "4.2", "type": "H"}, {"t": "2026-12-12 08:31", "v": "2.0", "type": "L"}, {"t": "2026-12-12 14:50", "v": "3.4", "type": "H"}]}
def b64u(n): return base64.urlsafe_b64encode(os.urandom(n)).decode().rstrip("=")
def group(gid, name): return {"i": gid, "k": b64u(32), "j": b64u(16), "n": name, "at": MS - 5 * 86400000, "own": True}
G1 = "A" * 22
CHAT1 = [{"id": "m1", "ts": MS - 26 * 3600000, "by": "Max", "x": "Leaving the dock at 5"}, {"id": "m2", "ts": MS - 3 * 3600000, "by": "Testpal", "x": "Yellowtail under the birds off La Jolla"}]
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
ONE = seed(crews=[group(G1, "The boat")], crewChat={G1: CHAT1}, crewMe="Kyle")
ON = r"(?:true|!0)"   # the switches as served, plain or minified
ALL_OFF = (r"pages:\s*\{[^}]*\}", "pages:{frame:false,plan:false,trip:false}")
# v0.32: SFC_FRIENDS_OFF=1 runs every check with Friends switched off (CFG.friends = false), to show the pages are then exactly as before Friends
FRIENDS_OFF = [(r"friends:\s*" + ON, "friends:false")] if os.environ.get("SFC_FRIENDS_OFF") == "1" else []
FRAME_OFF = (r"(pages:\s*\{\s*frame:\s*)" + ON, r"\1false")
PLAN_OFF = (r"(pages:\s*\{\s*frame:\s*" + ON + r",\s*plan:\s*)" + ON, r"\1false")
TRIP_OFF = (r"(pages:\s*\{[^}]*?trip:\s*)" + ON, r"\1false")
BANNED = [r"no[- ]?go\b", r"go for it", r"good day on the water", r"\bsafe\b", r"\bAI\b", r"Code groups"]
def banned(text): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in BANNED if re.search(w, t, re.I)]
def forecast(at_ms, t0, kn=6, wave=0.6, hours=80):   # km/h and m, the Weather Service's units
    ser = lambda f: [[t0 + h * 3600000, 3600000, f(h)] for h in range(hours)]
    return {'at': at_ms, 'updated': '2026-12-11T18:00:00+00:00', 'wind': ser(lambda h: kn * 1.852), 'gust': ser(lambda h: (kn + 2) * 1.852), 'dir': ser(lambda h: 270),
            'wave': ser(lambda h: wave), 'per': ser(lambda h: 12), 'swell': ser(lambda h: 0.5), 'swellDir': ser(lambda h: 280)}
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_pages.log'), 'w')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}")

STATE = """(() => { const pgEl = document.querySelector('#hpage'), bar = document.querySelector('#hbar'), sh = document.querySelector('#sheet');
  return { sec: document.body.dataset.sec, hash: location.hash, home: !document.querySelector('#home').hidden, page: !!pgEl && !pgEl.hidden,
    bar: !!bar && !bar.hidden && getComputedStyle(bar).display !== 'none', mark: bar ? [...bar.querySelectorAll('[aria-current=page]')].map(b => b.dataset.bar) : [],
    sheet: sh.dataset.state, panel: [...document.querySelectorAll('.panel')].filter(p => !p.hidden).map(p => p.id),
    sheetShown: getComputedStyle(sh).visibility !== 'hidden' && sh.getBoundingClientRect().top < innerHeight - 1,
    tabs: pgEl ? [...pgEl.querySelectorAll('.hpgtabs [aria-pressed=true]')].map(b => b.dataset.pt) : [], focus: document.activeElement ? document.activeElement.id : '' }; })()"""
CARDS = """[...document.querySelectorAll('#hpage .hcard[data-card]')].filter(c => !c.hidden).map(c => ({ k: c.dataset.card, lab: c.querySelector('.hclab').textContent,
  sum: c.querySelector('.hcsum').innerText.replace(/\\s+/g, ' ').trim(), open: c.classList.contains('open'), red: c.classList.contains('red') }))"""
# text contrast: each element with its own text, against the first opaque background behind it (the page is opaque near-black)
CONTRAST = """(sel => { const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = c.match(/[\\d.]+/g); return m.length > 3 ? +m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return 'rgb(10, 11, 12)'; };
  const out = []; for (const el of document.querySelectorAll(sel)) { if (!el.offsetParent && getComputedStyle(el).position !== 'fixed') continue;
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const a = lum(getComputedStyle(el).color), b = lum(bg(el)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (r < 4.5) out.push([el.className || el.tagName, el.textContent.trim().slice(0, 30), r.toFixed(2)]); } return out; })"""
TARGETS = """(sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null || getComputedStyle(e).position === 'fixed').filter(e => !e.disabled)
  .map(e => { const r = e.getBoundingClientRect(); return [e.id || e.dataset.bar || e.dataset.pt || e.className, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w > 0 && (w < 44 || h < 44)))"""
MAPLOOK = """(() => { const r = s => { const e = document.querySelector(s); if (!e || e.offsetParent === null && getComputedStyle(e).position !== 'fixed') return null; const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
  const top = getComputedStyle(document.querySelector('#stamp'));
  return { map: r('#map'), modes: r('#modes'), tools: r('#tools'), legend: r('#legend'), topH: Math.round(document.querySelector('#top').getBoundingClientRect().height), topBg: top.backgroundColor,
    stamp: [getComputedStyle(document.querySelector('#stamp')).backgroundColor, getComputedStyle(document.querySelector('#stamp')).color], set: r('#btnSet') && r('#btnSet').slice(1),
    mapBg: getComputedStyle(document.querySelector('#map')).backgroundColor, sheet: document.querySelector('#sheet').dataset.state,
    bar: !!document.querySelector('#hbar') && !document.querySelector('#hbar').hidden }; })()"""

async def check_card_tops(pg, stage):
    # Stretch the row from each side in turn, leaving the original summaries in place.
    rows = await pg.evaluate("""() => {
      const cases = [];
      for (const pair of [['cur', 'bait'], ['counts', 'offline']]) {
        const cards = pair.map(k => document.querySelector('#hpage [data-card="' + k + '"]'));
        for (const taller of cards) {
          const extra = document.createElement('span');
          extra.style.height = '180px';
          taller.querySelector('.hcsum').append(extra);
          try {
            const [a, b] = cards.map(c => c.getBoundingClientRect());
            const [x, y] = cards.map(c => c.querySelector('.hctop').getBoundingClientRect().top);
            cases.push({taller: taller.dataset.card, paired: a.width > 0 && b.left >= a.right && a.top === b.top,
                        gap: Math.abs(x - y)});
          } finally { extra.remove(); }
        }
      }
      return cases;
    }""")
    for row in rows:
        check(f"level_headings_{stage}_{row['taller']}_taller", row["paired"] and row["gap"] <= 1, row)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, ver="0.28.0", alerts=NONE, path="index.html", vp=(390, 844), patch=None, extra=None, tides=TIDES, aborts=(), ready=True, wait=900, at=FIX, delay=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            init = "try { localStorage.setItem('sfc.test', '1');" + seed(state=state or {"port": 2}) + (f"localStorage.setItem('sfc.ver', {json.dumps(json.dumps(ver))});" if ver else "") + (extra or "") + " } catch (e) {}"
            await ctx.add_init_script(init)
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(at)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            if tides: await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(tides)))
            for g in aborts: await pg.route(g, lambda r: r.abort())
            if delay:   # a slow network: this file arrives late
                async def slow(route): await asyncio.sleep(delay[1]); await route.continue_()
                await pg.route(delay[0], slow)
            patch = FRIENDS_OFF + list(patch or [])   # (v0.32: see FRIENDS_OFF)
            if patch:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat, to in patch:
                        body, n = re.subn(pat, to, body, count=1)
                        if n != 1: errs.append(f"switch not found in app.js as served: {pat}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.goto(BASE + path, wait_until="domcontentloaded")
            if ready: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        st = lambda pg: pg.evaluate(STATE)
        async def tap(pg, sel, ms=500): await pg.click(sel); await pg.wait_for_timeout(ms)

        # ---- 1. Home uses its tiles. The bottom bar first appears on the Plan page.
        ctx, pg, errs = await page(alerts=GALE, extra=ONE)
        s = await st(pg)
        check("home_has_no_bottom_navigation_or_focusable_bar", s["home"] and not s["bar"] and not s["mark"]
              and not await pg.get_by_role("navigation", name="Sections").count(), s)
        clear = await pg.evaluate("""(() => { const t = [...document.querySelectorAll('#tiles .htile')].pop(); const h = document.querySelector('#home'); h.scrollTop = h.scrollHeight;
          const r = t.getBoundingClientRect();
          return { tile: r.bottom <= innerHeight && t.contains(document.elementFromPoint(r.left + r.width / 2, r.bottom - 3)),
            pad: getComputedStyle(h).paddingBottom, raised: document.body.classList.contains('hbarup') }; })()""")
        check("home_last_tile_is_reachable_without_reserving_a_bar", clear == {"tile": True, "pad": "24px", "raised": False}, clear)
        await pg.screenshot(path=f"{OUT}/home-tiles.png")
        dot = await pg.evaluate("(document.querySelector('#tiles [data-go=groups] .hdot') || {}).textContent || ''")
        await tap(pg, '#tiles [data-go=plan]', 900)
        s = await st(pg)
        items = await pg.evaluate("[...document.querySelectorAll('#hbar [data-bar]')].filter(b => !b.hidden).map(b => b.querySelector('.hbt').textContent)")
        badge = await pg.evaluate("(() => { const d = document.querySelector('#hbar [data-bar=groups] .hbadge'); return d.hidden ? '' : d.textContent; })()")
        check("plan_shows_all_five_bottom_buttons", s["bar"] and items == ["Home", "Map", "Plan", "Log book", "Groups"], {"s": s, "items": items})
        check("the_bars_groups_badge_is_the_home_tiles_unread_count", dot == "2" and badge == dot, {"tile": dot, "bar": badge})
        check("the_bar_targets_are_44_px_and_named", await pg.evaluate(TARGETS + "('#hbar button')") == [] and await pg.evaluate("[...document.querySelectorAll('#hbar button')].every(b => b.innerText.trim() || b.getAttribute('aria-label'))"))
        check("the_bars_text_has_4_5_to_1_contrast", await pg.evaluate(CONTRAST + "('#hbar .hbt, #hbar .hbadge')") == [], await pg.evaluate(CONTRAST + "('#hbar .hbt, #hbar .hbadge')"))
        check("homes_plan_tile_opens_plan_as_a_full_page_not_the_old_panel", s["page"] and s["sec"] == "plan" and s["hash"] == "#plan" and s["sheet"] == "closed" and not s["sheetShown"] and s["tabs"] == ["today"]
              and s["panel"] == ["p-today"] and s["bar"] and s["mark"] == ["plan"] and not s["home"], s)
        check("a_screen_reader_starts_at_the_pages_title", s["focus"] == "hpgTitle", s["focus"])
        tabs = await pg.evaluate("[...document.querySelectorAll('#hpage .hpgtabs button')].map(b => b.textContent)")
        check("plans_tabs_are_today_trip_plan_spots", tabs == ["Today", "Trip plan", "Spots"], tabs)
        cards = await pg.evaluate(CARDS); ks = [c["k"] for c in cards]
        check("the_cards_are_warning_now_wind_tides_current_bait_counts_offline_chart", ks == ["warn", "now", "wind", "tides", "cur", "bait", "counts", "offline", "chart"], ks)
        C = {c["k"]: c for c in cards}
        check("the_gale_warning_card_is_red_and_says_so", C["warn"]["red"] and "gale warning" in C["warn"]["lab"].lower(), C["warn"])
        today = await pg.evaluate("[...document.querySelectorAll('#nowFacts dd strong')].map(x => x.textContent)")
        kn = re.search(r"(\d+) KN", C["now"]["sum"].upper())
        check("the_now_card_shows_wind_waves_water_and_agrees_with_todays_details", kn is not None and any(t.startswith(f"{kn.group(1)} kn") for t in today) and "WAVES" in C["now"]["sum"].upper() and "WATER" in C["now"]["sum"].upper()
              and "—" not in C["now"]["sum"], {"now": C["now"], "today": today})
        check("the_tides_card_gives_the_next_tide", "High 3.1 ft 2:05 PM" in C["tides"]["sum"], C["tides"])
        bait = json.loads(urllib.request.urlopen(BASE + "data/bait.json").read())
        mb = next(x for x in bait["barges"] if x["port"] == "Mission Bay")
        check("the_bait_card_says_this_harbors_bait_and_when", mb["name"] in C["bait"]["sum"] and "as of" in C["bait"]["sum"], C["bait"])
        check("the_counts_offline_current_and_chart_cards_say_something_real", all(C[k]["sum"] and "didn’t load" not in C[k]["sum"] for k in ("counts", "offline", "cur", "chart"))
              and "Map not saved" in C["offline"]["sum"] and re.search(r"Temps \w+ \d+", C["chart"]["sum"]), {k: C[k]["sum"] for k in ("counts", "offline", "cur", "chart")})
        check("the_wind_card_says_plainly_when_no_forecast_is_saved_yet", "Forecast not loaded" in C["wind"]["sum"] or re.search(r"\d+ kn", C["wind"]["sum"]), C["wind"])
        txt = await pg.evaluate("document.querySelector('#hpage').innerText + ' ' + document.querySelector('#hbar').innerText")
        check("no_page_word_says_go_no_go_safe_ai_or_code_groups", not banned(txt), banned(txt))
        check("page_targets_are_44_px", await pg.evaluate(TARGETS + "('#hpage button, #hpage select, #hbar button')") == [], await pg.evaluate(TARGETS + "('#hpage button, #hpage select, #hbar button')"))
        bad = await pg.evaluate(CONTRAST + "('#hpage .hpghead *, #hpage .hpgtabs button, #hpage .hcin *, #hpage .hcin')")
        check("page_text_has_4_5_to_1_contrast", bad == [], bad)
        under = await pg.evaluate("['top', 'map', 'sheet', 'modes', 'tools'].map(i => !!document.getElementById(i).inert)")
        check("the_map_under_a_page_is_out_of_keyboard_reach", all(under), under)
        # v0.34.0 (color styles, tools/test_styles.py): the page's color in the style in force (Auto at 12:15 PM: Day), up to the status bar,
        # and the strip under the bottom bar the bar's; read from the variables and pinned to Day's values
        theme = await pg.evaluate("""[document.querySelector('meta[name=theme-color]').content, getComputedStyle(document.documentElement).backgroundColor,
          (n => { const p = document.createElement('i'); p.style.color = getComputedStyle(document.documentElement).getPropertyValue(n).trim(); document.body.appendChild(p); const c = getComputedStyle(p).color; p.remove(); return c; })('--pg-bar'),
          getComputedStyle(document.querySelector('#hpage')).backgroundColor]""")
        check("the_page_takes_its_styles_color_to_the_status_bar_and_the_bars_under_it", theme == ["#FAF6EE", "rgb(250, 246, 238)", "rgb(250, 246, 238)", "rgb(250, 246, 238)"], theme)
        last = await pg.evaluate("""(() => { const p = document.querySelector('#hpage'); p.scrollTop = p.scrollHeight; const c = [...p.querySelectorAll('.hcard:not([hidden])')].pop();
          return { card: Math.round(c.getBoundingClientRect().bottom), bar: Math.round(document.querySelector('#hbar').getBoundingClientRect().top) }; })()"""); await pg.evaluate("document.querySelector('#hpage').scrollTop = 0")
        check("the_bar_never_covers_the_last_card", last["card"] <= last["bar"], last)
        await check_card_tops(pg, 'closed')
        await pg.screenshot(path=f"{OUT}/plan-page.png")
        # a card opens the details the app already has, in place
        await tap(pg, '[data-card=now] .hcbtn', 400); await tap(pg, '[data-card=wind] .hcbtn', 600)
        o = await pg.evaluate("""(() => ({ now: document.querySelector('[data-card=now] .hcbtn').getAttribute('aria-expanded'), nowBox: document.querySelector('#nowBox').offsetParent !== null && !!document.querySelector('#nowBox').closest('#hpage'),
          wind: document.querySelector('#fcBox').closest('[data-card=wind]') !== null, facts: document.querySelector('#nowFacts').innerText.length }))()""")
        check("a_card_opens_todays_details_in_place", o["now"] == "true" and o["nowBox"] and o["wind"] and o["facts"] > 10, o)
        await check_card_tops(pg, 'open')
        await pg.screenshot(path=f"{OUT}/plan-page-open.png", full_page=False)
        await tap(pg, '[data-card=now] .hcbtn', 300)
        check("and_closes_again", await pg.evaluate("document.querySelector('#nowBox').offsetParent === null"))
        # the back gesture: the page to Home; the bar's Map, then back, to the page
        await pg.go_back(); await pg.wait_for_timeout(500); s = await st(pg)
        check("back_from_the_page_goes_home", s["home"] and s["sec"] == "home" and not s["page"] and not s["bar"] and not s["mark"], s)
        await tap(pg, '#tiles [data-go=plan]', 700); s = await st(pg)
        check("homes_plan_tile_opens_the_page_too", s["page"] and s["tabs"] == ["today"], s)
        await tap(pg, '#hbar [data-bar=map]', 600); s = await st(pg)
        mapb = await pg.evaluate("""(() => { const b = document.querySelector('#brandHome'), c = document.querySelector('#hchat'); return { label: b.getAttribute('aria-label'), text: b.innerText.trim(), w: Math.round(b.getBoundingClientRect().width),
          chat: !c.hidden && c.offsetParent !== null, badge: c.querySelector('.hbadge').hidden ? '' : c.querySelector('.hbadge').textContent, chatLabel: c.getAttribute('aria-label'), cw: Math.round(c.getBoundingClientRect().width) }; })()""")
        check("the_map_has_no_bottom_bar", s["sec"] == "map" and not s["bar"] and not s["page"], s)
        check("on_the_map_the_sd_mark_is_a_clear_home_button", mapb["label"] == "Home" and mapb["text"].strip() == "" and mapb["w"] >= 44, mapb)
        check("the_map_has_a_chat_bubble_with_the_unread_badge", mapb["chat"] and mapb["badge"] == "2" and mapb["chatLabel"] == "Group chats, 2 new" and mapb["cw"] >= 44, mapb)
        check("the_map_top_bar_text_has_contrast", await pg.evaluate(CONTRAST + "('#brandHome b, #hchat .hbadge')") == [], await pg.evaluate(CONTRAST + "('#brandHome b, #hchat .hbadge')"))
        await pg.screenshot(path=f"{OUT}/map-home-chat.png")
        await pg.go_back(); await pg.wait_for_timeout(500); s = await st(pg)
        check("back_from_the_map_goes_where_it_came_from_the_page", s["page"] and s["sec"] == "plan", s)
        await tap(pg, '#hbar [data-bar=map]', 500); await tap(pg, '#brandHome', 500); s = await st(pg)
        check("the_maps_home_button_goes_home", s["home"] and not s["bar"], s)
        await tap(pg, '#mapTile', 500); await tap(pg, '#hchat', 700); s = await st(pg)
        grp = lambda: pg.evaluate("(p => !!p && !p.hidden)(document.querySelector('#hgrp'))")   # Dec 14: Groups is its own page (tools/test_groups_page.py tests it)
        check("the_chat_bubble_opens_the_groups_page", s["sec"] == "groups" and s["hash"] == "#groups" and await grp() and s["sheet"] == "closed" and s["bar"] and s["mark"] == ["groups"], s)
        await tap(pg, '#hbar [data-bar=log]', 600); s = await st(pg)
        lg = await pg.evaluate("(p => !!p && !p.hidden)(document.querySelector('#hlog'))")
        check("log_book_in_the_bar_opens_its_own_page_v034", s["sec"] == "log" and s["sheet"] == "closed" and not s["page"] and lg and s["bar"] and s["mark"] == ["log"], {"s": s, "hlog": lg})   # (tools/test_logbook.py tests the page)
        await tap(pg, '#hbar [data-bar=groups]', 600); s = await st(pg)
        check("groups_in_the_bar_opens_the_groups_page", s["sec"] == "groups" and await grp() and s["sheet"] == "closed" and s["bar"] and s["mark"] == ["groups"], s)
        # the stamp opens Plan's page on Today; Spots is a page too (Kyle, Dec 23; tools/test_spots_page.py has the list itself, and the panel with its switch off)
        await tap(pg, '#hbar [data-bar=home]', 400); await tap(pg, '#mapTile', 400); await tap(pg, '#stamp', 700); s = await st(pg)
        check("the_stamp_opens_plans_page_on_today", s["page"] and s["tabs"] == ["today"] and s["hash"] == "#plan", s)
        await tap(pg, '#hpage [data-pt=spots]', 600); s = await st(pg)
        check("spots_is_a_page_with_the_bar", s["page"] and s["panel"] == ["p-spots"] and s["tabs"] == ["spots"] and s["sheet"] == "closed" and not s["sheetShown"] and s["sec"] == "plan" and s["bar"] and s["mark"] == ["plan"], s)
        await tap(pg, '#hpage [data-pt=today]', 600); s = await st(pg)
        check("the_today_tab_shows_today_again", s["page"] and s["sheet"] == "closed" and s["tabs"] == ["today"], s)
        await tap(pg, '#hpage [data-pt=spots]', 500); await tap(pg, '#hbar [data-bar=map]', 600); s = await st(pg)
        check("the_bar_leaves_spots_for_the_map", s["sec"] == "map" and not s["page"] and s["sheet"] == "closed", s)
        # a share link while a page is up lands on the map, where its card shows
        await tap(pg, '#stamp', 600)
        link = "#spots=" + base64.urlsafe_b64encode(json.dumps({"s": [["Test reef", 32.70123, -117.30123, "pin", ""]]}).encode()).decode().rstrip("=")
        await pg.evaluate(f"location.hash = {json.dumps(link)}"); await pg.wait_for_timeout(800)
        await still_boxes(pg, "#shareIn")
        s = await st(pg)
        card = await pg.evaluate("(() => { const c = document.querySelector('#shareIn'), r = c.getBoundingClientRect(); return !c.hidden && document.elementFromPoint(r.left + r.width / 2, r.top + 20).closest('#shareIn') !== null; })()")
        check("a_link_opened_while_a_page_is_up_lands_on_the_map_where_it_shows", not s["page"] and s["sec"] == "map" and card, {"s": s, "card": card})
        if card: await pg.click('#siNo')
        # a notification for a group while a page is up: Groups (the 'show' rule)
        await tap(pg, '#stamp', 600); await pg.evaluate("window.sfcHome('show', 'groups')"); await pg.wait_for_timeout(500); s = await st(pg)
        check("a_notification_while_a_page_is_up_opens_groups_where_it_shows", s["sec"] == "groups" and not s["page"], s)
        check("no_page_errors_plan_page", not errs, errs)
        await ctx.close()

        # ---- 2. Trip plan: the planner's own controls and result on the page; the form folds behind Change; flags, never verdicts
        ctx, pg, errs = await page(extra=ONE)
        await tap(pg, '#tiles [data-go=plan]', 700); await tap(pg, '#hpage [data-pt=trip]', 700)
        s = await st(pg)
        tp = await pg.evaluate("""(() => ({ box: document.querySelector('#planBox').parentElement.id, inPage: !!document.querySelector('#p-trip').closest('#hpage'), go: document.querySelector('#planGo').offsetParent !== null,
          cards: document.querySelectorAll('#p-trip .hcard').length, change: !!document.querySelector('#planChange'), days: document.querySelectorAll('#planDays button').length, fish: document.querySelector('#planFish').options.length }))()""")
        check("trip_plan_is_a_page_with_the_planners_own_controls", s["page"] and s["tabs"] == ["trip"] and s["panel"] == ["p-trip"] and tp["box"] == "p-trip" and tp["inPage"] and tp["go"] and tp["days"] >= 3 and tp["fish"] > 5, {"s": s, "tp": tp})
        check("before_a_plan_the_form_is_open_with_no_empty_plan_card", tp["go"] and not tp["cards"] and not tp["change"], tp)
        await pg.screenshot(path=f"{OUT}/trip-before.png")
        key = 'sfc.' + await pg.evaluate("sfcT.plan.fcKey()")
        async def make(kn, wave, small):
            now = await pg.evaluate("Date.now()")
            await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", [key, json.dumps(forecast(now - 3600000, now - now % 86400000, kn=kn, wave=wave))])
            if await pg.evaluate("document.querySelector('#planSmall').checked") != small: await plan_form(pg); await pg.click('#planSmall')
            await pg.evaluate("o => sfcT.plan.fix(o)", {'t': 66, 'chl': 0.5, 'cur': {'u': 0.1, 'v': 0.1}, 'wx': {}})
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15"); await pg.click('#planGo')
            await plan_ready(pg, n0); await pg.wait_for_timeout(500)
            return await pg.evaluate("""(() => { const y = document.querySelector('#planOut'), text = y.innerText.replace(/\\s+/g, ' ').trim(), top = y.firstElementChild.getBoundingClientRect().top;   // as it shows without a tap
              document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }); return { text, top, high: innerHeight, made: !document.querySelector('#planGo').checkVisibility() && document.querySelector('#planChange').checkVisibility(), flag: !!y.querySelector('.planverdict.rough'),
              out: document.querySelector('#planOut').innerText, verdict: (document.querySelector('#planOut .planverdict') || {}).textContent || '' }; })()""")
        y = await make(6, 0.6, False)
        await pg.evaluate("document.querySelector('#hpage').scrollTop = 0"); await pg.wait_for_timeout(200)
        check("after_a_plan_its_page_shows_the_day_the_pick_the_first_spot_and_the_conditions", y["made"] and "Calico bass".upper() in y["text"].upper() and "from Mission Bay" in y["text"] and re.search(r"Where.{0,60} [\d.]+ nm", y["text"], re.I)
              and y["verdict"].strip()[:40] in y["text"] and not y["flag"], y)
        check("the_calm_plan_has_no_banned_words", not banned(y["text"] + " " + y["out"]), banned(y["text"] + " " + y["out"]))
        await pg.screenshot(path=f"{OUT}/trip-calm.png")
        y2 = await make(18, 1.2, True)
        await pg.evaluate("document.querySelector('#hpage').scrollTop = 0"); await pg.wait_for_timeout(200)
        check("a_flagged_day_states_the_flag_in_plain_words", y2["made"] and y2["flag"] and re.search(r"(?i)limit|kn", y2["text"]) and not banned(y2["text"] + " " + y2["out"]), y2)
        await pg.screenshot(path=f"{OUT}/trip-flagged.png")
        check("make_my_plan_jumps_to_the_full_plan", all(0 <= q["top"] < q["high"] / 2 for q in (y, y2)), (y["top"], y2["top"]))
        await pg.go_back(); await pg.wait_for_timeout(500); s = await st(pg)
        check("back_from_trip_plan_goes_home", s["home"], s)
        await tap(pg, '#tiles [data-go=plan]', 700); s = await st(pg)
        check("with_a_plan_made_the_plan_tile_opens_trip_plan", s["page"] and s["tabs"] == ["trip"], s)
        await pg.click('#p-trip [data-plan-spot]'); await pg.wait_for_timeout(900); s = await st(pg)
        check("a_plans_spot_shows_on_the_map", s["sec"] == "map" and not s["page"], s)
        check("no_page_errors_trip", not errs, errs)
        await ctx.close()

        # ---- 3. All bait reports (the bait boat's card on the map): Plan's page with the bait card open and in view
        ctx, pg, errs = await page()
        await tap(pg, '#mapTile', 500)
        dp = next(x for x in bait["barges"] if x["port"] == "Dana Point Harbor")
        await pg.evaluate(f"sfcT.map.setView([{dp['lat']}, {dp['lon']}], 14, {{ animate: false }}); 0"); await pg.wait_for_timeout(600)
        await pg.locator(f'.baiticon[title="{dp["name"]}"]').tap(); await pg.wait_for_timeout(500)
        await pg.click('#baitCard [data-ball]'); await pg.wait_for_timeout(1000)
        v = await pg.evaluate("""(() => { const x = document.querySelector('#baitBox'), r = x.getBoundingClientRect(); return { page: !document.querySelector('#hpage').hidden, open: document.querySelector('[data-card=bait]').classList.contains('open'),
          hidden: x.hidden, top: Math.round(r.top), vh: innerHeight, n: x.querySelectorAll('.bait').length }; })()""")
        check("all_bait_reports_opens_plans_page_with_the_bait_card_open_and_in_view", v["page"] and v["open"] and not v["hidden"] and v["n"] >= 3 and 0 <= v["top"] < v["vh"] - 100, v)
        check("no_page_errors_bait", not errs, errs)
        await ctx.close()

        # ---- 4. the map looks as it does today: with the frame on and off, everything but the Home button and chat bubble is the same
        looks = []
        for patch in (None, [FRAME_OFF]):
            ctx, pg, errs = await page(patch=patch, extra=ONE)
            await tap(pg, '#mapTile', 700); looks.append(await pg.evaluate(MAPLOOK)); await ctx.close()
        check("the_maps_look_is_unchanged_but_for_the_home_button_and_chat", looks[0] == looks[1] and not looks[0]["bar"], looks)

        # ---- 5. a small screen (iPhone SE, 320 px) and large text
        ctx, pg, errs = await page(vp=(320, 568), alerts=GALE, extra=ONE)
        await tap(pg, '#tiles [data-go=plan]', 900)
        w = await pg.evaluate("""(() => { const p = document.querySelector('#hpage'); return { page: p.scrollWidth <= p.clientWidth, doc: document.documentElement.scrollWidth <= innerWidth,
          cut: [...p.querySelectorAll('.hcin, .hpgtabs, .hpghead')].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 1).map(e => e.className),
          bar: document.querySelector('#hbar').scrollWidth <= innerWidth, tabsFit: [...p.querySelectorAll('.hpgtabs button')].every(b => b.scrollWidth <= b.clientWidth + 1) }; })()""")
        check("at_320_px_nothing_scrolls_sideways_or_is_cut", w["page"] and w["doc"] and w["cut"] == [] and w["bar"] and w["tabsFit"], w)
        check("at_320_px_targets_are_still_44_px", await pg.evaluate(TARGETS + "('#hpage button, #hbar button')") == [], await pg.evaluate(TARGETS + "('#hpage button, #hbar button')"))
        await pg.screenshot(path=f"{OUT}/plan-320.png")
        await tap(pg, '#hbar [data-bar=map]', 600)
        tb = await pg.evaluate("(() => { const t = document.querySelector('#top'); return { fits: t.scrollWidth <= innerWidth, home: document.querySelector('#brandHome').getBoundingClientRect().width >= 44, stamp: document.querySelector('#stamp').getBoundingClientRect().width }; })()")
        check("at_320_px_the_maps_top_bar_fits_the_home_button_chat_and_stamp", tb["fits"] and tb["home"] and tb["stamp"] > 40, tb)
        await pg.screenshot(path=f"{OUT}/map-320.png")
        await ctx.close()
        ctx, pg, errs = await page(extra=ONE)
        await tap(pg, '#tiles [data-go=plan]', 700)
        await pg.evaluate("document.documentElement.style.zoom = '1.35'"); await pg.wait_for_timeout(400)
        await still_boxes(pg, "#hpage", "#hpage [data-pt=trip]")   # large text: everything a third bigger (about 290 px wide)
        z = await pg.evaluate("(() => { const p = document.querySelector('#hpage'); return { page: p.scrollWidth <= p.clientWidth + 1, cut: [...p.querySelectorAll('.hcin, .hpgtabs')].filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 1).map(e => e.className) }; })()")
        check("with_large_text_nothing_scrolls_sideways_or_is_cut", z["page"] and z["cut"] == [], z)
        await pg.screenshot(path=f"{OUT}/plan-large-text.png")
        check("no_page_errors_small", not errs, errs)
        await ctx.close()

        # ---- 6. missing, old and slow data: the cards say so plainly; no number without its age
        ctx, pg, errs = await page(aborts=("**/data/now.json*", "**/data/bait.json*", "**/data/landings.json*"), tides=None, extra="")
        await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.abort())
        await tap(pg, '#tiles [data-go=plan]', 1200)
        C = {c["k"]: c for c in await pg.evaluate(CARDS)}
        check("with_no_buoy_data_wind_and_waves_say_they_didnt_load_and_water_names_its_source_and_day", C["now"]["sum"].count("Didn’t load") == 2 and not re.search(r"\d+(\.\d)? ?(KN|FT)", C["now"]["sum"].upper())
              and re.search(r"WATER [\d.]+° Satellite, \w+ \d+", C["now"]["sum"]), C["now"])
        check("missing_bait_counts_and_forecast_say_so_plainly", "Bait report didn’t load" in C["bait"]["sum"] and "Counts didn’t load" in C["counts"]["sum"] and "Forecast not loaded" in C["wind"]["sum"], {k: C[k]["sum"] for k in ("bait", "counts", "wind")})
        check("missing_tides_say_so", "didn’t load" in C["tides"]["sum"] or "Loading" in C["tides"]["sum"], C["tides"])
        await pg.screenshot(path=f"{OUT}/plan-missing.png")
        await ctx.close()
        ctx, pg, errs = await page(aborts=("**/data/app.json*",), ready=False, wait=6000)
        await pg.evaluate("location.hash = '#plan'"); await pg.wait_for_timeout(800)
        C = {c["k"]: c for c in await pg.evaluate(CARDS)}
        check("when_todays_data_fails_the_page_says_so_and_still_opens", await pg.evaluate("!document.querySelector('#hpage').hidden") and "Couldn’t load today’s data" in C["chart"]["sum"] and "Map not saved" in C["offline"]["sum"], {k: C[k]["sum"] for k in C})
        # only the day's water is missing: what comes from elsewhere is there, and nothing says "didn't load" that wasn't asked for
        check("and_what_doesnt_need_it_is_there", re.search(r"WIND .*\d KN.*WATER [\d.]+°", C["now"]["sum"]) and re.search(r"\d", C["tides"]["sum"]) and all("didn’t load" not in C[k]["sum"] for k in ("tides", "bait", "counts")), {k: C[k]["sum"] for k in C})
        await ctx.close()
        ctx, pg, errs = await page(at=FIX + datetime.timedelta(hours=5), extra="")   # the same data, 5 hours later: the buoys' readings are old
        old = int((T0 + 5 * 3600 - 13 * 3600) * 1000)
        await pg.evaluate("([k, v]) => localStorage.setItem(k, v)", ['sfc.' + await pg.evaluate("sfcT.plan.fcKey()"), json.dumps(forecast(old, old))])
        await tap(pg, '#tiles [data-go=plan]', 900)
        C = {c["k"]: c for c in await pg.evaluate(CARDS)}
        ages = await pg.evaluate("[...document.querySelectorAll('[data-card=now] .hccs')].map(e => [e.textContent, e.classList.contains('old')])")
        check("old_buoy_readings_show_their_age_in_orange", any(re.search(r"\d+ h old", a) and o for a, o in ages) and all(o for a, o in ages if re.search(r"\d+ h old", a)), ages)
        check("a_forecast_saved_over_12_hours_ago_is_not_shown", "over 12 hours old" in C["wind"]["sum"] and not re.search(r"\d+ kn", C["wind"]["sum"]), C["wind"])
        await ctx.close()
        slips = []
        for tries in range(3):   # the seconds are for a computer that isn't doing something else just then: one good try of three
            ctx, pg, errs = await page(ready=False, wait=0, delay=("**/data/app.json*", 15), path="index.html#plan")
            await asyncio.sleep(0.3); await pg.wait_for_selector('#hpage:not([hidden])', timeout=30000)
            C = {c["k"]: c for c in await pg.evaluate(CARDS)}; took = await pg.evaluate("performance.now()") / 1000   # (since it was asked for; up, and still answering a moment later: an app that opens and then freezes isn't open)
            if took < 4 or tries == 2: break
            print(f"NOTE try {tries + 1} of 3 was slow: the page opened after {took:.1f} s", flush=True); slips += errs; await ctx.close()
        check("on_a_slow_network_the_page_opens_at_once_and_says_loading", took < 4 and "Loading" in C["now"]["sum"], {"took": took, "now": C.get("now")})
        await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
        C = {c["k"]: c for c in await pg.evaluate(CARDS)}
        check("and_fills_in_when_the_data_arrives", re.search(r"\d", C["now"]["sum"]) and "Loading" not in C["now"]["sum"], C["now"])
        check("no_page_errors_slow", not errs and not slips, slips + errs)
        await ctx.close()

        # ---- 7. the badge: none with no unread, and no bubble with no groups
        ctx, pg, errs = await page(extra=ONE + seed(crewSeen={G1: MS}, chatSeen={G1: MS}))
        r = await pg.evaluate("(() => { const d = document.querySelector('#hbar [data-bar=groups] .hbadge'); return d.hidden; })()")
        await tap(pg, '#mapTile', 500)
        c = await pg.evaluate("(() => { const c = document.querySelector('#hchat'); return { shown: !c.hidden, badge: !c.querySelector('.hbadge').hidden, label: c.getAttribute('aria-label') }; })()")
        check("with_nothing_unread_there_is_no_badge_only_the_bubble", r and c == {"shown": True, "badge": False, "label": "Group chats"}, {"bar": r, "chat": c})
        await ctx.close()
        ctx, pg, errs = await page()
        await tap(pg, '#mapTile', 500)
        check("with_no_groups_there_is_no_chat_bubble", await pg.evaluate("document.querySelector('#hchat').hidden"))
        await ctx.close()

        # ---- 8. the switches (the own-piece rule): each piece off is v0.29.1
        ctx, pg, errs = await page(patch=[(r"(pages:\s*\{[^}]*?\bspots:\s*)" + ON, r"\1false")])
        await tap(pg, '#tiles [data-go=plan]', 700)
        await tap(pg, '#hpage [data-pt=spots]', 600); s = await st(pg)
        check("spots_is_todays_panel_over_the_map", not s["page"] and s["panel"] == ["p-spots"] and s["sheet"] == "full" and s["sheetShown"] and s["sec"] == "plan" and not s["bar"], s)
        await tap(pg, '.tabs [data-tab=today]', 600); s = await st(pg)
        check("the_old_tabs_today_shows_the_page_again", s["page"] and s["sheet"] == "closed" and s["tabs"] == ["today"], s)
        await tap(pg, '#hpage [data-pt=spots]', 500); await tap(pg, '#sheetClose', 600); s = await st(pg)
        check("closing_spots_leaves_the_map_as_before", s["sec"] == "map" and not s["page"] and s["sheet"] == "closed", s)
        check("no_page_errors_spots_off", not errs, errs)
        await ctx.close()

        ctx, pg, errs = await page(patch=[FRAME_OFF])
        s = await st(pg); br = await pg.evaluate("[document.querySelector('#brandHome').getAttribute('aria-label'), !!document.querySelector('#hchat'), !!document.querySelector('#hbar')]")
        await tap(pg, '#tiles [data-go=plan]', 700); s2 = await st(pg)
        check("frame_off_no_bar_no_chat_and_the_sd_mark_as_before_but_plan_is_still_a_page", not s["bar"] and br == ["Saltwater Dashboard Home", False, False] and s2["page"]
              and await pg.evaluate("!!document.querySelector('#hpgHome')"), {"s": s, "br": br, "s2": s2})
        await tap(pg, '#hpgHome', 500); s = await st(pg)
        check("and_the_pages_own_home_button_goes_home", s["home"], s)
        check("no_page_errors_frame_off", not errs, errs); await ctx.close()
        ctx, pg, errs = await page(patch=[PLAN_OFF])
        s = await st(pg); await tap(pg, '#tiles [data-go=plan]', 700); s2 = await st(pg)
        check("plan_off_plan_opens_the_v0291_panel_and_home_still_has_no_bar", not s["bar"] and not s2["page"] and s2["sheet"] == "full" and s2["panel"] == ["p-today"] and not s2["bar"]
              and await pg.evaluate("!document.querySelector('#hpage') && document.querySelector('#p-today').parentElement.id === 'sheet'"), {"s": s, "s2": s2})
        check("no_page_errors_plan_off", not errs, errs); await ctx.close()
        ctx, pg, errs = await page(patch=[TRIP_OFF])
        await tap(pg, '#tiles [data-go=plan]', 700); await tap(pg, '#hpage [data-pt=trip]', 600); s = await st(pg)
        check("trip_off_trip_plan_is_the_v0291_panel", not s["page"] and s["panel"] == ["p-trip"] and s["sheet"] == "full" and await pg.evaluate("document.querySelector('#p-trip').closest('#sheet') !== null"), s)
        check("no_page_errors_trip_off", not errs, errs); await ctx.close()
        ctx, pg, errs = await page(patch=[ALL_OFF])
        s = await st(pg); await tap(pg, '#tiles [data-go=plan]', 700); s2 = await st(pg)
        none = await pg.evaluate("[!!document.querySelector('#hpage'), !!document.querySelector('#hbar'), !!document.querySelector('#hchat'), document.querySelector('#brandHome').getAttribute('aria-label'), document.body.classList.contains('pgon')]")
        check("all_off_is_v0291_no_page_no_bar_no_chat_plan_in_the_panel", none == [False, False, False, "Saltwater Dashboard Home", False] and not s["bar"] and s2["sheet"] == "full" and s2["panel"] == ["p-today"], {"none": none, "s2": s2})
        check("no_page_errors_all_off", not errs, errs); await ctx.close()
        # a mistake inside the pages takes them out and the app is as in v0.29.1, in the same place
        ctx, pg, errs = await page()
        await tap(pg, '#tiles [data-go=plan]', 700); await pg.evaluate("sfcT.pages.uninstall()"); await pg.wait_for_timeout(500); s = await st(pg)
        gone = await pg.evaluate("[!!document.querySelector('#hpage'), !!document.querySelector('#hbar'), document.querySelector('#p-today').parentElement.id, document.querySelector('#planBox').parentElement.id, !!document.querySelector('#nowBox').closest('.hcard')]")
        check("a_mistake_in_the_pages_puts_plan_back_in_the_panel", gone == [False, False, "sheet", "p-trip", False] and s["sec"] == "plan" and s["sheet"] == "full" and s["panel"] == ["p-today"], {"gone": gone, "s": s})
        await tap(pg, '#brandHome', 400); s = await st(pg)
        check("and_home_still_works", s["home"], s)
        check("no_page_errors_mistake", not errs, errs); await ctx.close()

        # ---- 9. ready for themes (owner, Dec 12): every color of the pages, the bar, the Home button and the chat badge comes from the
        # --pg-* tokens in one block of home.css, so a light or night theme only redefines them; no rule after that block has a raw color
        css = urllib.request.urlopen(BASE + "home.css").read().decode()
        sec = css[css.index("the section pages (pages.js"):] if "the section pages (pages.js" in css else ""
        tok = re.search(r":root\s*\{([^}]*)\}", sec); rest = sec[sec.index("end of the pages’ tokens") if "end of the pages’ tokens" in sec else sec.index("end of the pages' tokens"):] if tok else ""
        raw = [m.group(0)[:80] for m in re.finditer(r":[^;{}]*(?:#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\()[^;{}]*", re.sub(r"/\*.*?\*/", "", rest, flags=re.S))]
        names = set(re.findall(r"--pg-[\w-]+", tok.group(1))) if tok else set()
        check("the_new_css_takes_every_color_from_the_pg_tokens_no_raw_hex_after_them", tok and rest and not raw and {"--pg-page", "--pg-panel", "--pg-line", "--pg-ink", "--pg-ink-2", "--pg-ink-3", "--pg-accent", "--pg-accent-ink", "--pg-warn"} <= names, {"raw": raw, "tokens": sorted(names)})
        # ---- 9. the words: the currents refresh every hour now
        appjs = urllib.request.urlopen(BASE + "app.js").read().decode()
        check("the_currents_note_says_every_hour", "The app refreshes it every hour." in appjs and "refreshes it every 2 hours" not in appjs)

        # ---- 10. v0.31.1 (review): the three Home fixes hold with the bottom bar and over the Plan and Trip plan pages
        SHOTS = os.environ.get('V0311_SHOTS', '/tmp/v0292'); os.makedirs(SHOTS, exist_ok=True)
        TOASTED = """(([hw, pw]) => { localStorage.setItem('sfc.homeWords', JSON.stringify(hw)); localStorage.setItem('sfc.pushWords', JSON.stringify(pw));
          sfcT.crew.toast([], [[{ i: 'A'.repeat(22), n: 'The boat' }, { id: 'z1', ts: Date.now(), by: 'Testpal', x: 'Yellowtail under the birds off La Jolla' }]]);
          const t = document.querySelector('#toast'), r = t.getBoundingClientRect(), cs = getComputedStyle(t);
          return { text: t.textContent.trim(), ic: [...t.querySelectorAll('.ic')].map(i => [...i.classList].find(c => c.startsWith('ic-'))), shows: !t.hidden && !t.closest('[inert]') && cs.display !== 'none' && cs.visibility !== 'hidden' && r.width > 0 && r.top >= 0 && r.bottom <= innerHeight }; })"""   # (Dec 13 evening: the toast's emoji is the app's icon, so its words and its icon are read apart)
        ctx, pg, errs = await page(extra=ONE)
        for where in ("home", "plan", "trip"):
            if where == "plan": await tap(pg, '#tiles [data-go=plan]', 900)
            if where == "trip": await tap(pg, '#hpage .hpgtabs [data-pt=trip]', 700)
            s = await st(pg)
            for hw, pw in ((True, True), (False, True), (True, False), (False, False)):
                r = await pg.evaluate(TOASTED, [hw, pw])
                ok = r["text"] == ("Testpal · The boat: Yellowtail under the birds off La Jolla" if hw and pw else "New message in The boat") and r["ic"] == ["ic-chat"]
                where_ok = (s["home"] and not s["bar"]) if where == "home" else (s["bar"] and s["page"] and s["tabs"] == ["today" if where == "plan" else "trip"])
                check(f"v0311_toast_over_{where}_home_words_{'on' if hw else 'off'}_push_words_{'on' if pw else 'off'}", ok and r["shows"] and where_ok, {"r": r, "s": s})
        check("v0311_no_page_errors_toasts", not errs, errs)
        await ctx.close()
        ALERTBREAK = "(() => { const q = Element.prototype.querySelector; Element.prototype.querySelector = function (s) { if (this.id === 'warnChip') throw new Error('test: the chip broke'); return q.call(this, s); }; })();"
        for name, kw in (("drawing_the_chip_throws", dict(alerts=GALE, extra=ALERTBREAK)), ("the_warnings_data_is_missing", dict(aborts=("https://api.weather.gov/alerts/active*",)))):
            ctx, pg, errs = await page(**kw)
            c = await pg.evaluate("(() => { const c = document.querySelector('#warnChip'); return { shown: !c.hidden && getComputedStyle(c).display !== 'none', text: c.innerText.replace(/\\s+/g, ' ').trim() }; })()")
            s0 = await st(pg)
            check(f"v0311_{name}: the_home_chip_says_warnings_couldnt_be_checked", s0["home"] and not s0["bar"] and c["shown"] and re.fullmatch(r"COULDN['’]T CHECK WARNINGS\. OPEN PLAN\.", c["text"], re.I) is not None, {"c": c, "s": s0})
            box = await pg.evaluate("(() => { const r = document.querySelector('#warnChip').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
            await pg.mouse.click(*box); await pg.wait_for_timeout(900); s = await st(pg)
            check(f"v0311_{name}: tapping_it_opens_the_plan_page_on_today", s["page"] and s["sec"] == "plan" and s["tabs"] == ["today"] and not s["home"], s)
            await ctx.close()
        PICBREAK = "(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (...a) { if (this.id === 'homePic' && window.__picBreak) throw new Error('test: no canvas'); return g.apply(this, a); }; })();"
        ctx, pg, errs = await page(extra=PICBREAK)
        await pg.evaluate("window.__picBreak = true; document.querySelector('#homePic').style.width = '357px'; window.sfcHome('draw')"); await pg.wait_for_timeout(800)
        m = await pg.evaluate("(() => { const m = document.querySelector('#picMiss'), c = document.querySelector('#homePic'); window.__picBreak = false; const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i]) n++;"
                             " return { miss: !m.hidden ? m.textContent : null, age: !document.querySelector('#ageChip').hidden, ink: n }; })()")
        s = await st(pg)
        await tap(pg, '#tiles [data-go=plan]', 900); s1 = await st(pg)
        check("v0311_a_home_picture_that_fails_later_is_cleared_and_says_so_and_plan_still_opens", s["home"] and not s["bar"] and m["ink"] == 0 and not m["age"] and re.fullmatch(r"Temperature picture didn['’]t load", m["miss"] or "") is not None
              and s1["page"] and s1["bar"] and s1["sec"] == "plan", {"m": m, "s": s, "s1": s1})
        await ctx.close()
        # ---- Dec 14 review, item 1: Notices show only the home port's own waters; the folded card names the warning, or says plainly there are none
        def sca(zones, ev="Small Craft Advisory"): return {"properties": {"event": ev, "onset": iso(T0 - 3600), "ends": iso(T0 + 86400), "headline": "test",
            "description": "* WHAT...Northwest winds 15 to 25 kt.", "geocode": {"UGC": zones}}}
        OTHER = {"features": [sca(["PZZ655"]), sca(["PZZ650"])]}             # Point Mugu to San Mateo Point, and the East Santa Barbara Channel
        MIXED = {"features": [sca(["PZZ655", "PZZ745"])]}                    # one advisory that reaches Point Loma's offshore zone and LA's waters
        WARN = """(() => { const c = document.querySelector('#hpage [data-card=warn]'), ab = document.querySelector('#alertBox');
          return { shown: !!c && !c.hidden, lab: c ? c.querySelector('.hclab').textContent : '', sum: c ? c.querySelector('.hcsum').innerText.replace(/\\s+/g, ' ').trim() : '',
            red: !!c && c.classList.contains('red'), box: ab.hidden ? '' : ab.innerText.replace(/\\s+/g, ' '), stamp: document.querySelector('#stamp').textContent }; })()"""
        # No intervening poll. A recent check predates the scheduled end by five minutes.
        imminent = sca(["PZZ740"], "Gale Warning")
        imminent["properties"].update(ends=iso(T0 + 300), severity="Severe")
        ctx, pg, errs = await page(state={"port": 3}, alerts={"features": [imminent]})
        await pg.clock.set_system_time(FIX + datetime.timedelta(minutes=6))
        await tap(pg, '#tiles [data-go=plan]', 900)
        w = await pg.evaluate(WARN)
        check("a_recent_check_cannot_confirm_a_later_scheduled_end", w["shown"] and "Last known" in w["lab"]
              and "gale warning" in w["lab"].lower() and "unconfirmed" in w["sum"].lower()
              and "No marine warnings" not in w["sum"] and not errs, w)
        await ctx.close()
        for name, al in (("other_waters_only", OTHER), ("none", NONE)):
            ctx, pg, errs = await page(state={"port": 3}, alerts=al)
            await tap(pg, '#tiles [data-go=plan]', 900); w = await pg.evaluate(WARN)
            check(f"dec14_1_{name}: point_loma_lists_no_warning_for_other_waters", "Small Craft" not in w["box"] and "Point Mugu" not in w["box"] and "Santa Barbara" not in w["box"]
                  and "small craft" not in w["stamp"].lower() and "small craft" not in w["lab"].lower(), w)
            check(f"dec14_1_{name}: the_folded_card_says_plainly_there_are_none_for_the_harbor", w["shown"] and not w["red"] and re.search(r"No marine warnings for Point Loma", w["sum"]) is not None
                  and "Weather Service’s words" not in w["sum"], w)
            check(f"dec14_1_{name}: no_page_errors", not errs, errs); await ctx.close()
        ctx, pg, errs = await page(state={"port": 3}, alerts=MIXED)
        await tap(pg, '#tiles [data-go=plan]', 900); w = await pg.evaluate(WARN)
        check("dec14_1_mixed: the_folded_card_names_the_warning_and_when_it_ends", w["shown"] and w["lab"].lower().startswith("small craft advisory") and re.search(r"Scheduled to end .*\d+:\d+", w["sum"]) is not None, w)
        check("dec14_1_mixed: the_details_name_only_point_lomas_waters", "10 to 60 nm off San Diego County" in w["box"] and "Point Mugu" not in w["box"], w)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 3}, aborts=("https://api.weather.gov/alerts/active*",))
        await tap(pg, '#tiles [data-go=plan]', 900); w = await pg.evaluate(WARN)
        check("dec14_1_unread: never_no_warnings_when_they_couldnt_be_checked", w["shown"] and "No marine warnings" not in w["sum"] and re.search(r"couldn['’]t be checked|not checked", w["sum"]) is not None, w)
        await ctx.close()
        # ---- Dec 14 review, item 3: on a first visit the map tips never cover Plan or its bar (they wait for the Map)
        ctx, pg, errs = await page(ver=None, extra="Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false });" + seed(portSet=1), wait=2000)
        await tap(pg, '#tiles [data-go=plan]', 900); s = await st(pg)
        t3 = await pg.evaluate("""(() => { const c = document.querySelector('#tipStrip'), b = document.querySelector('#hbar'), r = b.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          const cr = c.getBoundingClientRect(), h = !c.hidden && cr.width ? document.elementFromPoint(cr.left + cr.width / 2, cr.top + 20) : null; return { pending: !c.hidden, tipsSeen: !!h && !!h.closest('#tipStrip'), bar: !!e && !!e.closest('#hbar') }; })()""")
        check("dec14_3_first_visit_plan_shows_no_map_tips_and_its_bar_is_reachable", s["sec"] == "plan" and s["page"] and t3["pending"] and not t3["tipsSeen"] and t3["bar"], {"s": s, "t3": t3})
        await ctx.close()
        # ---- Dec 14 review, item 5: a screen reader can't reach the map's temperature tags, count marks or bait marks behind Home or a page
        ctx, pg, errs = await page(state={"port": 3})
        leak = lambda snap: [l.strip() for l in snap.split("\n") if re.search(r"button \"\d+(\.\d)?°\"", l)][:6]
        mapsnap = lambda: pg.evaluate("[...document.querySelectorAll('#map .leaflet-marker-icon, #map .leaflet-interactive')].filter(e => { for (let x = e; x; x = x.parentElement) if (x.inert || x.getAttribute('aria-hidden') === 'true') return false; return true; }).length")
        h5 = leak(await pg.locator('body').aria_snapshot()) + ([f"{n} map marks readable"] if (n := await mapsnap()) else [])
        await tap(pg, '#tiles [data-go=plan]', 900); p5 = leak(await pg.locator('body').aria_snapshot()) + ([f"{n} map marks readable"] if (n := await mapsnap()) else [])
        await tap(pg, '#hbar [data-bar=home]', 900); hb5 = leak(await pg.locator('body').aria_snapshot()) + ([f"{n} map marks readable"] if (n := await mapsnap()) else [])
        check("dec14_5_home_again_after_plan_still_hides_the_map", not hb5, hb5)
        await tap(pg, '#mapTile', 900); m5 = await pg.locator('body').aria_snapshot()
        check("dec14_5_home_and_plan_hide_the_map_from_screen_readers", not h5 and not p5, {"home": h5, "plan": p5})
        check("dec14_5_the_map_reads_again_once_it_is_shown", re.search(r"button \"\d+(\.\d)?°\"", m5) is not None, m5[:300])
        check("dec14_5_no_page_errors", not errs, errs); await ctx.close()
        # ---- Dec 14 review, item 8: on the map, town names stay readable: no temperature tag or landing mark covers one
        ctx, pg, errs = await page(state={"port": 3, "mode": "gray"}, path="index.html#map", wait=1500)
        cover = []
        for (la, lo, z) in ((33.0, -117.35, 10), (33.3, -117.55, 10), (32.75, -117.3, 11)):
            await pg.evaluate("([la, lo, z]) => { sfcT.mapNow.setView([la, lo], z, { animate: false }); }", [la, lo, z]); await pg.wait_for_timeout(900)
            cover += await pg.evaluate("""(() => { const out = [], st = document.createElement('style'); st.textContent = '.plc, .plc span { pointer-events: auto !important; }'; document.head.append(st); for (const sp of document.querySelectorAll('.plc.town span')) { const r = sp.getBoundingClientRect(); if (!r.width || r.top < 60 || r.bottom > innerHeight - 60) continue;
              for (const [fx, fy] of [[.2, .5], [.5, .5], [.8, .5]]) { const e = document.elementFromPoint(r.left + r.width * fx, r.top + r.height * fy); if (e && !e.closest('.plc') && e.closest('.leaflet-marker-icon')) { out.push([sp.textContent, String(e.className.baseVal ?? e.className)]); break; } } } st.remove(); return out; })()""")
        check("dec14_8_no_tag_or_landing_mark_covers_a_town_name", not cover, cover[:8])
        check("dec14_8_no_page_errors", not errs, errs); await ctx.close()
        # ---- Dec 14 review, verify item (tide time with no day): a next tide after midnight says so
        LATE = datetime.datetime(2026, 12, 12, 5, 30, tzinfo=UTC)   # 9:30 PM Dec 11 in San Diego: the next tide is 3:02 AM on the 12th
        ctx, pg, errs = await page(at=LATE)
        tile = await pg.evaluate("(document.querySelector('#tiles [data-go=plan]') || {}).innerText || ''")
        check("dec14_v_a_next_tide_after_midnight_names_its_day", re.search(r"Sat 3:02 AM High 4\.2 ft", tile) is not None, tile)
        await ctx.close()
        # ---- Dec 14 review, item 4: feedback goes straight to Kyle's inbox (Web3Forms, his pick), never "whoever sent you the app"
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'app.js')).read()
        key = re.search(r"""feedbackKey:\s*(?:'([^']*)'|"([^"]*)")""", src)   # either quote: the deploy's gate reads the minified app.js, which writes "..."
        check("dec14_4_the_shipped_app_has_a_feedback_inbox_key", key is not None and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", key.group(1) or key.group(2) or "") is not None, key and (key.group(1) or key.group(2)))
        check("dec14_whats_new_never_says_no_go", re.search(r"no[- ]go\b", src, re.I) is None, re.findall(r".{40}no[- ]go.{20}", src, re.I))
        priv = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'privacy.html')).read()
        check("dec14_4_the_privacy_page_names_web3forms_and_what_it_carries", re.search(r"Ideas and bugs", priv) is not None and "Web3Forms" in priv, "")
        fb = re.search(r"The 💬 feedback form sends([^.]*)\.", priv); said = re.search(r"Sent with it: ([^`]*)`", src)   # what fbContext and fbSend put in a message, in both places
        check("dec26_what_goes_with_feedback_is_all_named", fb and said and all(w in fb.group(1) for w in ("kind of message", "app version", "phone type", "screen size", "browser", "which screen", "how old its data is", "offline", "the time")) and all(w in said.group(1) for w in ("app version", "your phone", "screen size", "which screen", "how old its data is", "offline", "the time")), [fb and fb.group(0), said and said.group(0)])
        check("dec26_the_privacy_page_on_tides_keys_and_backups", "the tide station and the dates" in priv and "asks for every station at once" in priv and "kept on each member's phone and in their backups" in priv and "tap Settings, then Back up everything" in priv and "Mine tab" not in priv, "")
        # (review of the fix) a refresh that fails right after a good read; an advisory starting past 12 hours; Mexican waters
        ctx, pg, errs = await page(state={"port": 3}, extra=seed(alerts={"at": MS - 5 * 60000, "list": []}), aborts=("https://api.weather.gov/alerts/active*",))
        await tap(pg, '#tiles [data-go=plan]', 900); w = await pg.evaluate(WARN)
        check("dec14_1_failed_refresh: a_failed_refresh_never_says_none", w["shown"] and "No marine warnings" not in w["sum"] and re.search(r"Warnings not checked", w["sum"]) is not None, w)
        await ctx.close()
        LATER = {**STAMPED, "features": [dict(sca(["PZZ740"]), properties=dict(sca(["PZZ740"])["properties"], onset=iso(T0 + 20 * 3600), ends=iso(T0 + 40 * 3600)))]}
        ctx, pg, errs = await page(state={"port": 3}, alerts=LATER)
        await tap(pg, '#tiles [data-go=plan]', 900); w = await pg.evaluate(WARN)
        check("dec14_1_later: an_advisory_starting_tomorrow_is_named_never_none", w["shown"] and "No marine warnings" not in w["sum"] and w["lab"].startswith("Small Craft Advisory from") and "Scheduled to end" in w["sum"] and "PT" in w["sum"], w)
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 12}, alerts=MIXED)
        await tap(pg, '#tiles [data-go=plan]', 900); w = await pg.evaluate(WARN)
        check("dec14_1_mexico: ensenada_never_says_no_warnings_and_lists_none_from_us_waters", w["shown"] and "No marine warnings" not in w["sum"] and "Mexican waters" in w["sum"] and "Small Craft" not in w["box"], w)
        check("dec14_1_mexico: no_page_errors", not errs, errs); await ctx.close()
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
