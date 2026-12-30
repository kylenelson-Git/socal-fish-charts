"""The Settings page (spec: "Groups and Settings pages: the requirement", items 5 to 12; Kyle Dec 14, 9:52 AM, mockup approved 11:46 AM:
"Yes, build it"). The ship's wheel (the map's and the Plan page's) and Home's Settings tile open Settings as a full page in the Log book
page's look: a big title with the accent mark, a Back button at the header's right, the bottom bar with no section marked, and one card
per section (Screen, Your boat, Navigation, Groups when Groups is on, Your data, About). The controls are the old card's own, moved, so
each works and saves at once as before. Back, the back gesture and a button that sends the angler somewhere return to where Settings
was opened. Its own switch (CFG.pages.settings): off is the old card, exactly as now; a mistake in the page puts the old card back and
leaves the rest working (the own-piece rule). Invented names only; pinned data and clock (the gate).
    python3 tools/run_gate.py --only test_settings_page.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_settings_page.py)"""
import asyncio, base64, datetime, json, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('SETTINGS_SHOTS', '/tmp/settings-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment, where the gate starts the clock
MS = int(FIX.timestamp() * 1000)
def b64u(n): return base64.urlsafe_b64encode(os.urandom(n)).decode().rstrip("=")
G1 = "A" * 22
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
GROUP = seed(crews=[{"i": G1, "k": b64u(32), "j": b64u(16), "n": "Test boat", "at": MS - 5 * 86400000, "own": True}], crewMe="A friend")
ON = r"(?:true|!0)"   # the switches as served, plain or minified
SET_OFF = (r"(pages:\s*\{[^}]*?settings:\s*)" + ON, r"\1false")
NO_GROUPS = (r"(crewApi:\s*)[\"'][^\"']*[\"']", r"\1''")
BANNED = [r"no[- ]?go\b", r"go for it", r"\bsafe\b", r"\bAI\b"]
def banned(text): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in BANNED if re.search(w, t, re.I)]
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_settings_page.log'), 'w')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")

ST = """(() => { const p = document.querySelector('#hset'), bar = document.querySelector('#hbar'), c = document.querySelector('#setCard'), vis = e => !!e && !e.hidden && getComputedStyle(e).display !== 'none' && e.getClientRects().length > 0;
  return { sec: document.body.dataset.sec, hash: location.hash, home: vis(document.querySelector('#home')), page: vis(p), plan: vis(document.querySelector('#hpage')), log: vis(document.querySelector('#hlog')),
    title: p ? (p.querySelector('h1') || {}).textContent || '' : '', card: vis(c), bar: vis(bar), mark: bar ? [...bar.querySelectorAll('[aria-current=page], button.on')].map(b => b.dataset.bar) : [],
    sheet: document.querySelector('#sheet').dataset.state, loc: vis(document.querySelector('#locCard')), news: vis(document.querySelector('#newsCard')), focus: document.activeElement ? document.activeElement.id : '' }; })()"""
CARDS = """[...document.querySelectorAll('#hset .hsetcard')].filter(c => !c.hidden && getComputedStyle(c).display !== 'none').map(c => (c.querySelector('h2') || {}).textContent || '')"""
# the controls the page took from the old card
CTL = "#hset :is(button, a, select, input, .chips button)"
CONTRAST = """(sel => { const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = c.match(/[\\d.]+/g); return m.length > 3 ? +m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return 'rgb(255, 255, 255)'; };
  const out = []; for (const el of document.querySelectorAll(sel)) { if (!el.offsetParent && getComputedStyle(el).position !== 'fixed') continue;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || ((el.tagName === 'INPUT' && el.type !== 'checkbox') || el.tagName === 'SELECT');
    if (!own) continue;
    const a = lum(getComputedStyle(el).color), b = lum(bg(el)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (r < 4.5) out.push([el.id || el.className || el.tagName, (el.value || el.textContent).trim().slice(0, 30), r.toFixed(2)]); } return out; })"""
# every target: a button, link, select or box at least 44 px both ways; a checkbox's target is its whole label
TARGETS = """(sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null).map(e => e.type === 'checkbox' ? (e.closest('label') || e) : e)
  .map(e => { const r = e.getBoundingClientRect(); return [e.id || e.dataset.screen || e.className || e.tagName, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w > 0 && (w < 44 || h < 44)))"""
NAMED = """[...document.querySelectorAll('#hset :is(button, a, select, input)')].filter(e => e.offsetParent !== null).filter(e => {
  const n = (e.getAttribute('aria-label') || '').trim() || (e.innerText || '').trim() || (e.labels && [...e.labels].map(l => l.innerText).join('').trim()) || ''; return !n; }).map(e => e.id || e.outerHTML.slice(0, 60))"""
# nothing runs off the page's right edge or past its card, and no two controls in a card overlap
FIT = """(() => { const p = document.querySelector('#hset'); if (!p) return ['no page']; const W = p.clientWidth, out = [];
  if (p.scrollWidth > p.clientWidth + 1) out.push(['page scrolls sideways', p.scrollWidth, p.clientWidth]);
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(['document scrolls sideways', document.documentElement.scrollWidth, innerWidth]);
  for (const c of p.querySelectorAll('.hsetcard')) { if (!c.offsetParent) continue; const cr = c.getBoundingClientRect();
    const els = [...c.querySelectorAll('button, a, select, input, label, p, h2, span')].filter(e => e.offsetParent && e.getClientRects().length);
    for (const e of els) { const r = e.getBoundingClientRect(); if (r.width && (r.right > cr.right + 1 || r.left < cr.left - 1)) out.push(['past its card', e.id || e.className || e.tagName, Math.round(r.left), Math.round(r.right), Math.round(cr.right)]);
      if (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible') out.push(['cut', e.id || e.className || e.tagName]); }
    const ctl = [...c.querySelectorAll('button, a, select, input:not([type=checkbox]), label.check')].filter(e => e.offsetParent);
    for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) { if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue;
      const a = ctl[i].getBoundingClientRect(), b = ctl[j].getBoundingClientRect();
      if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push(['overlap', ctl[i].id || ctl[i].className, ctl[j].id || ctl[j].className]); } }
  const h = p.querySelector('.hsethead'), t = h && h.querySelector('h1'), bk = h && h.querySelector('#setClose');
  if (t && bk) { const a = t.getBoundingClientRect(), b = bk.getBoundingClientRect(); if (a.right > b.left + 1 && a.bottom > b.top + 1 && b.bottom > a.top + 1) out.push(['title under Back']); if (b.right > W + p.getBoundingClientRect().left + 1) out.push(['Back cut']); }
  return out; })()"""
# the moved controls in the page's look: each background, text and edge color is one of the page tokens (never the browser's white box)
LOOK = """(() => { const p = document.querySelector('#hset'); if (!p) return { bad: ['no page'], page: null, want: 'a page' }; const cs = getComputedStyle(p), tok = n => { const d = document.createElement('i'); d.style.color = `var(${n})`; p.appendChild(d); const c = getComputedStyle(d).color; d.remove(); return c; };
  const T = ['--pg-page', '--pg-panel', '--pg-chip', '--pg-accent', '--pg-bar'].map(tok), INK = ['--pg-ink', '--pg-ink-2', '--pg-ink-3', '--pg-on-accent', '--pg-link', '--pg-accent-ink'].map(tok), EDGE = ['--pg-line', '--pg-ink', '--pg-ink-2', '--pg-accent', '--pg-focus'].map(tok);
  const clear = c => /rgba\\(.*,\\s*0\\)$/.test(c) || c === 'transparent';
  const bad = [];
  for (const e of p.querySelectorAll('.chips button, select, input, .btn, button.hsetlink, #setClose')) { if (!e.offsetParent) continue; const s = getComputedStyle(e);
    const bgc = s.backgroundColor, inkc = s.color, edge = s.borderTopColor;
    if (!clear(bgc) && !T.includes(bgc)) bad.push([e.id || e.dataset.screen || e.className, 'background', bgc]);
    if (e.type !== 'checkbox' && !INK.includes(inkc)) bad.push([e.id || e.dataset.screen || e.className, 'text', inkc]);
    if (parseFloat(s.borderTopWidth) > 0 && !clear(edge) && !EDGE.includes(edge)) bad.push([e.id || e.dataset.screen || e.className, 'edge', edge]);
    if (e.type === 'checkbox' && s.appearance !== 'none') bad.push([e.id, 'the browser draws this box', s.appearance]); }
  return { bad, page: cs.backgroundColor, want: tok('--pg-page') }; })()"""
# Night vision: no color in the page carries blue, or green above 0.42 of its red (the style's cap), and nothing is white
NV = """(() => { const out = []; const rgb = c => (c.match(/[\\d.]+/g) || []).map(Number);
  for (const e of document.querySelectorAll('#hset, #hset *')) { if (!e.getClientRects().length) continue; const s = getComputedStyle(e);
    for (const k of ['color', 'backgroundColor', 'borderTopColor']) { const [r, g, b, a] = rgb(s[k]); if (a === 0 || (k === 'borderTopColor' && !(parseFloat(s.borderTopWidth) > 0))) continue;
      if (k === 'color' && !([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || e.tagName === 'INPUT' || e.tagName === 'SELECT')) continue;
      if (b > 0 || g > .42 * r + 1) out.push([e.id || e.className || e.tagName, k, s[k]]); } }
  return out; })()"""
EMOJI = r"""(() => [...document.querySelectorAll('#hset *')].filter(e => e.offsetParent).flatMap(e => [...e.childNodes].filter(n => n.nodeType === 3 && /[\p{Extended_Pictographic}]/u.test(n.textContent)).map(n => n.textContent.trim().slice(0, 30))))()"""
UP = "!!document.querySelector('#hset:not([hidden])') && !document.querySelector('#hset').hidden"
ORDER = "[...document.querySelectorAll('#setCard *[id], #hset *[id]')].map(e => e.id).filter(i => !/^hset/.test(i))"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, vp=(390, 844), patch=(), extra="", hash="", wait=900):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            init = "try { localStorage.setItem('sfc.test', '1');" + seed(state=state or {"port": 2}, portSet=1, ver="0.36.4") + extra + " } catch (e) {}"
            await ctx.add_init_script(init)
            pg = await ctx.new_page(); errs = []; patient.limit(pg, 15000)
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if patch:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat, to in patch:
                        body, n = re.subn(pat, to, body, count=1)
                        if n != 1: errs.append(f"switch not found in app.js as served: {pat}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.goto(BASE + "index.html" + hash, wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        st = lambda pg: pg.evaluate(ST)
        async def tap(pg, sel, ms=500): await pg.click(sel); await pg.wait_for_timeout(ms)
        async def back(pg, ms=600): await pg.evaluate("history.back()"); await pg.wait_for_timeout(ms)
        st_ok = lambda s: s["page"] and s["sec"] == "settings" and s["hash"] == "#settings" and s["title"].strip() == "Settings" and not s["card"] and not s["home"] and not s["plan"] and not s["log"]

        # ---- the switch off first: the old card, exactly as now (its parts in their order, nothing of the page)
        ctx, pg, errs = await page(patch=[SET_OFF], extra=GROUP)
        before = await pg.evaluate(ORDER)
        await tap(pg, '#mapTile', 600); await tap(pg, '#btnLayers', 300); await tap(pg, '#btnSet', 500); s = await st(pg)
        old = await pg.evaluate("(() => { const c = document.querySelector('#setCard'); return { kids: [...c.children].map(e => e.tagName + '#' + e.id + '.' + e.className), html: c.innerHTML.length, page: !!document.querySelector('#hset') }; })()")
        check("switch_off_the_wheel_opens_todays_settings_card_over_the_map", s["card"] and not old["page"] and s["sec"] == "settings" and not s["page"], {"s": s, "old": old})
        check("switch_off_the_card_keeps_every_part_in_its_order", before == await pg.evaluate(ORDER) and old["kids"][0].startswith("DIV#.lf-head"), old["kids"])
        await tap(pg, '#setClose', 500); s = await st(pg)
        check("switch_off_close_works_as_before", not s["card"] and s["sec"] == "map", s)
        check("switch_off_no_page_errors", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(extra=GROUP)
        now_order = await pg.evaluate(ORDER)
        check("switch_on_the_page_holds_the_same_controls_as_the_card", [i for i in before if i not in ('setClose',)] == [i for i in now_order if i != 'setClose'], {"off": before, "on": now_order})

        # ---- 5. every way in opens the full page, with the bar and no section marked
        await tap(pg, '#tiles [data-go="settings"]', 700); s = await st(pg)
        check("homes_settings_tile_opens_the_settings_page", st_ok(s), s)
        check("the_bottom_bar_shows_with_no_section_marked", s["bar"] and s["mark"] == [], s)
        check("a_screen_reader_starts_at_the_pages_title", s["focus"] == "hsetTitle", s["focus"])
        await pg.screenshot(path=f"{OUT}/settings-day.png")
        await tap(pg, '#setClose', 700); s = await st(pg)
        check("back_from_home_returns_home", s["home"] and not s["page"], s)
        await tap(pg, '#mapTile', 600); await tap(pg, '#btnLayers', 300); await tap(pg, '#btnSet', 700); s = await st(pg)
        check("the_maps_wheel_opens_the_settings_page", st_ok(s) and s["sheet"] == "closed", s)
        await tap(pg, '#setClose', 700); s = await st(pg)
        check("back_from_the_map_returns_to_the_map", s["sec"] == "map" and not s["page"], s)
        await tap(pg, '#btnLayers', 300); await tap(pg, '#btnSet', 700); await back(pg); s = await st(pg)
        check("the_back_gesture_from_the_map_returns_to_the_map", s["sec"] == "map" and not s["page"], s)
        await tap(pg, '#brandHome', 500); await tap(pg, '#tiles [data-go=plan]', 900); await tap(pg, '#hpgSet', 700); s = await st(pg)
        check("the_plan_pages_wheel_opens_the_settings_page", st_ok(s), s)
        await back(pg); s = await st(pg)
        check("the_back_gesture_returns_to_the_plan_page", s["sec"] == "plan" and s["plan"] and not s["page"], s)
        # Tester fixes 2, point 3 (Dec 22; Kyle, Dec 15: backup stays in Settings): a Settings button's card opens over Settings. Its own close button, or
        # Back, returns to Settings where it was; the next Back leaves Settings the way it was opened, with nothing left behind in the history.
        OVER = """(id => { const c = document.getElementById(id), p = document.querySelector('#hset'), r = c.getBoundingClientRect(), hit = c.hidden ? null : document.elementFromPoint(r.left + r.width / 2, r.top + 24);
          return { card: !c.hidden, onTop: !!hit && c.contains(hit), page: !p.hidden, sec: document.body.dataset.sec, top: Math.round(p.scrollTop), focus: (document.activeElement || {}).id || '' }; })"""
        WAYS = (("setLoc", "locCard", "#locCard [data-lx]"), ("setNews", "newsCard", "#newsOk"), ("setAcc", "accCard", "#accClose"), ("fb", "fbForm", "#fbClose"), ("setBackup", "bkCard", "#bkCard .x"))
        await pg.evaluate("navigator.canShare = () => true")   # a phone's share menu: the backup waits on its card
        for start, open_it in (("plan", "#hpgSet"), ("home", '#tiles [data-go="settings"]')):
            if start == "home": await tap(pg, '#hbar [data-bar=home]', 600)
            await tap(pg, open_it, 700); bad = []
            for btn, card, x in WAYS:
                q = '#hset [data-fb]' if btn == "fb" else f'#{btn}'
                for how in ("its_close_button", "back"):
                    await pg.evaluate("q => { const b = document.querySelector(q); b.scrollIntoView({ block: 'center' }); }", q); top = await pg.evaluate("Math.round(document.querySelector('#hset').scrollTop)")
                    await pg.evaluate("q => { const b = document.querySelector(q); b.focus({ preventScroll: true }); b.click(); }", q)
                    await pg.wait_for_function("id => !document.getElementById(id).hidden", arg=card, timeout=15000); await pg.wait_for_timeout(350)
                    a = await pg.evaluate(f"({OVER})('{card}')")
                    if how == "back": await back(pg)
                    else: await pg.click(x); await pg.wait_for_timeout(500)
                    z = await pg.evaluate(f"({OVER})('{card}')")
                    if not (a["card"] and a["onTop"] and a["page"] and a["sec"] == "settings" and not z["card"] and z["page"] and z["sec"] == "settings" and abs(z["top"] - top) <= 2 and (btn == "fb" or z["focus"] == btn)): bad.append((btn, how, top, a, z))
            check(f"from_{start}: every_settings_card_opens_over_settings_and_closing_it_or_back_returns_there", not bad, bad)
            await back(pg); s = await st(pg)
            check(f"from_{start}: the_next_back_leaves_settings_the_way_it_was_opened", s["sec"] == start and not s["page"] and not s["loc"] and not s["news"], s)
        # leaving for another section with a card open: the card closes, and Back doesn't bring up a card that's gone
        await tap(pg, '#tiles [data-go="settings"]', 700); await tap(pg, '#setNews', 700); await pg.evaluate("document.querySelector('#hbar [data-bar=plan]').click()"); await pg.wait_for_timeout(800); s = await st(pg)   # (the card is over the bar; a notification can still do this)
        check("another_section_from_an_open_card_shows_that_section", s["sec"] == "plan" and s["plan"] and not s["news"] and not s["page"], s)
        await back(pg); await pg.wait_for_timeout(400); s = await st(pg)
        check("back_from_there_is_settings_with_no_card", s["sec"] == "settings" and s["page"] and not s["news"], s)
        # Restore: the file picker, and the person stays in Settings
        async with pg.expect_file_chooser(timeout=15000) as fc: await tap(pg, '#setRestore', 300)
        await (await fc.value).set_files({"name": "b.json", "mimeType": "application/json", "buffer": b"not a backup"}); await pg.wait_for_timeout(900); s = await st(pg)
        check("restore_stays_in_settings", s["sec"] == "settings" and s["page"], s)
        await tap(pg, '#hbar [data-bar=home]', 600)
        # 8. the address, and the buttons marked data-set
        await pg.evaluate("location.hash = '#settings'"); await pg.wait_for_timeout(800); s = await st(pg)
        check("the_settings_address_opens_the_page", st_ok(s), s)
        await tap(pg, '#setClose', 600)
        n = await pg.evaluate("document.querySelectorAll('[data-set]').length"); ways = []
        for i in range(n):
            await pg.evaluate("sfcT.home ? sfcT.home.go('map') : (location.hash = '#map')"); await pg.wait_for_timeout(500)
            await pg.evaluate(f"document.querySelectorAll('[data-set]')[{i}].click()"); await pg.wait_for_timeout(700)
            ways.append(st_ok(await st(pg)))
        check("every_button_marked_data_set_opens_the_page", n >= 2 and all(ways), {"n": n, "ways": ways})
        check("no_page_errors_ways_in", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(extra=GROUP, hash="#settings")
        s = await st(pg)
        check("a_fresh_start_on_the_settings_address_opens_the_page", st_ok(s), s)
        await back(pg); s = await st(pg)
        check("and_back_from_there_goes_home", s["home"] and not s["page"], s)
        await ctx.close()

        # ---- 6. one card per section, in order; every control works and saves at once, no Save button, no search box
        ctx, pg, errs = await page(extra=GROUP)
        await tap(pg, '#tiles [data-go="settings"]', 700)
        cards = [c.strip() for c in await pg.evaluate(CARDS)]
        check("the_cards_are_screen_your_boat_navigation_groups_your_data_about", cards == ["Screen", "Your boat", "Navigation", "Groups", "Your data", "About"], cards)
        heads = await pg.evaluate("[...document.querySelectorAll('#hset h1, #hset h2')].filter(e => e.offsetParent).map(e => e.textContent)")
        check("no_heading_says_code_groups", bool(heads) and not any(re.search(r"(?i)code groups", h) for h in heads), heads)
        check("there_is_no_search_box", await pg.evaluate("document.querySelectorAll('#hset input[type=search], #hset [role=search]').length") == 0)
        check("there_is_no_save_button", await pg.evaluate("[...document.querySelectorAll('#hset button')].filter(b => /^\\s*save\\s*$/i.test(b.innerText)).length") == 0)
        state = lambda: pg.evaluate("JSON.parse(localStorage.getItem('sfc.state') || '{}')")
        await pg.fill('#setKn', '27'); await pg.press('#setKn', 'Tab'); await pg.wait_for_timeout(200)
        sp = (await state()).get("speed")
        dash0 = await pg.is_checked('#setDash'); await pg.click('#setDash'); await pg.wait_for_timeout(200); nd = (await state()).get("navDash")
        cvd0 = await pg.is_checked('#lCvd'); await pg.click('#lCvd'); await pg.wait_for_timeout(300); cv = (await state()).get("cvd")
        pv = await pg.evaluate("(s => [...s.options].find(o => !o.selected).value)(document.querySelector('#port'))")
        await pg.select_option('#port', pv); await pg.wait_for_timeout(300); po = (await state()).get("port")
        await pg.fill('#setMe', 'Test boat skipper'); await pg.press('#setMe', 'Tab'); await pg.wait_for_timeout(300)
        me = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crewMe') || 'null')")
        check("cruising_speed_saves_at_once", sp == 27, sp)
        check("the_dashboard_box_saves_at_once", nd == (not dash0), {"was": dash0, "now": nd})
        check("color_blind_colors_save_at_once", cv == (not cvd0), {"was": cvd0, "now": cv})
        check("the_home_port_saves_at_once", str(po) == pv, {"picked": pv, "saved": po})
        check("your_name_in_groups_saves_at_once", me == "Test boat skipper", me)
        hw0 = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.homeWords') || 'true')")
        await pg.click('#setHomeWords'); await pg.wait_for_timeout(200)
        hw = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.homeWords') || 'true')")
        check("newest_message_on_home_saves_at_once", hw == (not hw0), {"was": hw0, "now": hw})
        # 7. Screen: the page redraws at once in the new look
        looks = []
        for k in ("night", "day", "sun", "auto"):
            await pg.click(f'#screenMode [data-screen={k}]'); await pg.wait_for_timeout(80)
            looks.append(await pg.evaluate("[document.documentElement.dataset.sd, (e => e ? getComputedStyle(e).backgroundColor : null)(document.querySelector('#hset')), JSON.parse(localStorage.getItem('sfc.state')).screen, !!document.querySelector('#hset:not([hidden])'), document.querySelector('#screenMode .on').dataset.screen]"))
        check("changing_screen_redraws_the_page_at_once_in_the_new_look", [l[0] for l in looks[:3]] == ["night", "day", "sun"] and looks[0][1] == "rgb(14, 21, 25)" and looks[1][1] == "rgb(250, 246, 238)"
              and looks[2][1] == "rgb(255, 255, 255)" and [l[2] for l in looks] == ["night", "day", "sun", "auto"] and all(l[3] for l in looks) and [l[4] for l in looks] == ["night", "day", "sun", "auto"], looks)
        await pg.click('#lRed'); await pg.click('#screenMode [data-screen=night]'); await pg.wait_for_timeout(100)
        nv = await pg.evaluate("[document.documentElement.dataset.sd, (e => e ? getComputedStyle(e).backgroundColor : null)(document.querySelector('#hset'))]")
        check("red_at_night_with_night_turns_the_page_to_night_vision_at_once", nv == ["nv", "rgb(0, 0, 0)"], nv)
        await pg.click('#lRed'); await pg.click('#screenMode [data-screen=day]'); await pg.wait_for_timeout(100)
        # Your data: the link to Log book's Backup; About: the licenses and data credits
        io = await pg.evaluate("(() => { const b = document.querySelector('#hsetIO'); return b ? [b.closest('.hsetcard').querySelector('h2').textContent, b.innerText] : null; })()")
        check("your_data_has_one_link_to_log_books_backup", io is not None and io[0] == "Your data" and re.search(r"(?i)log book", io[1]) and re.search(r"(?i)import", io[1]) and re.search(r"(?i)export", io[1]) and re.search(r"(?i)share", io[1]), io)
        lic = await pg.evaluate("(() => { const a = [...document.querySelectorAll('#hset a')].find(a => /licenses\\.html$/.test(a.getAttribute('href') || '')); return a ? [a.closest('.hsetcard').querySelector('h2').textContent, a.innerText.trim()] : null; })()")
        tm = await pg.evaluate("[...document.querySelectorAll('#hset a')].filter(a => /(privacy|terms|licenses)\\.html$/.test(a.getAttribute('href') || '')).map(a => [a.closest('.hsetcard').querySelector('h2').textContent, a.innerText.trim(), a.getAttribute('href'), a.target, Math.round(a.getBoundingClientRect().height)])")
        check("about_has_terms_of_use_between_privacy_and_licenses", [t[:4] for t in tm] == [["About", "Privacy", "privacy.html", "_blank"], ["About", "Terms of use", "terms.html", "_blank"], ["About", "Licenses and data credits", "licenses.html", "_blank"]] and all(t[4] >= 44 for t in tm), tm)
        check("about_has_licenses_and_data_credits", lic is not None and lic[0] == "About" and lic[1] == "Licenses and data credits", lic)
        if await pg.query_selector('#hsetIO'): await tap(pg, '#hsetIO', 1000)
        s = await st(pg)
        bk = await pg.evaluate("(e => !!e && !e.hidden)(document.querySelector('#hlogIO'))")
        check("the_backup_link_opens_log_books_bring_in_save_out", s["sec"] == "log" and s["log"] and bk, {"s": s, "io": bk})
        if s["log"]: await back(pg, 700); await back(pg, 700)
        s = await st(pg)
        check("and_back_steps_return_to_settings", st_ok(s), s)
        check("no_page_errors_controls", not errs, errs)
        await ctx.close()
        # Groups only when Groups is on
        ctx, pg, errs = await page(patch=[NO_GROUPS])
        await tap(pg, '#tiles [data-go="settings"]', 700)
        cards = [c.strip() for c in await pg.evaluate(CARDS)]
        check("with_groups_off_there_is_no_groups_card", cards == ["Screen", "Your boat", "Navigation", "Your data", "About"], cards)
        check("no_page_errors_groups_off", not errs, errs)
        await ctx.close()

        # ---- 9, 10, 12. the four looks: page colors only, the moved controls in the page's look, contrast, targets, names, icons, words
        for sd, look in LOOKS.items():
            ctx, pg, errs = await page(state={"port": 2, **look}, extra=GROUP)
            await tap(pg, '#tiles [data-go="settings"]', 800)
            got = await pg.evaluate("document.documentElement.dataset.sd"); up = await pg.evaluate(UP)
            lk = await pg.evaluate(LOOK)
            check(f"{sd}: the_page_is_in_the_{sd}_look", got == sd and lk["page"] == lk["want"], {"sd": got, "page": lk["page"], "want": lk["want"]})
            check(f"{sd}: the_moved_controls_take_the_pages_colors", lk["bad"] == [], lk["bad"])
            c = await pg.evaluate(CONTRAST + "('#hset, #hset *')")
            check(f"{sd}: text_contrast_is_at_least_4_5_to_1", up and c == [], c)
            t = await pg.evaluate(TARGETS + f"('{CTL}')")
            check(f"{sd}: every_target_is_at_least_44_px", up and t == [], t)
            if sd == "nv":
                v = await pg.evaluate(NV)
                check("nv: no_blue_green_or_white_in_the_page", up and v == [], v)
                dim = await pg.evaluate("(e => e ? getComputedStyle(e).opacity : null)(document.querySelector('#nightDim'))")
                await tap(pg, '#setClose', 600); await tap(pg, '#mapTile', 700)
                await pg.wait_for_timeout(700); dim2 = await pg.evaluate("(e => e ? getComputedStyle(e).opacity : null)(document.querySelector('#nightDim'))")
                check("nv: the_map_keeps_its_dimming", dim2 is not None and float(dim2) >= 0.3, {"on page": dim, "map": dim2})
                await tap(pg, '#brandHome', 500); await tap(pg, '#tiles [data-go="settings"]', 800)
            await pg.screenshot(path=f"{OUT}/settings-{sd}.png")
            await pg.evaluate("(document.querySelector('#hset') || {}).scrollTop = 900"); await pg.wait_for_timeout(150)
            await pg.screenshot(path=f"{OUT}/settings-{sd}-low.png")
            if sd == "day":
                check("every_control_has_a_name", up and await pg.evaluate(NAMED) == [], await pg.evaluate(NAMED))
                check("no_emoji_in_the_page", up and await pg.evaluate(EMOJI) == [], await pg.evaluate(EMOJI))
                ic = await pg.evaluate("[document.querySelectorAll('#hset .hsetmark').length, document.querySelectorAll('#hset .ic').length, [...document.querySelectorAll('#hset svg')].length]")
                check("the_title_has_the_accent_mark_and_icons_are_printmaker_icons", ic[0] == 1 and ic[1] >= 5, ic)
                txt = await pg.evaluate("(document.querySelector('#hset') || document.body).innerText + ' ' + [...document.querySelectorAll('#hset [aria-label]')].map(e => e.getAttribute('aria-label')).join(' ')")
                check("no_word_says_go_no_go_safe_or_ai", up and not banned(txt), banned(txt))
                bkb = await pg.evaluate("(() => { const h = document.querySelector('#hset .hsethead'), b = h && h.querySelector('#setClose'), t = h && h.querySelector('h1'); if (!b || !t) return null; const r = b.getBoundingClientRect(), q = t.getBoundingClientRect(); return [b.innerText.trim(), b.getAttribute('aria-label'), r.left > q.right - 1, Math.round(r.right)]; })()")
                check("the_back_button_sits_at_the_headers_right", bkb is not None and re.fullmatch(r"(?i)back", bkb[0]) and bkb[2], bkb)
            check(f"{sd}: no_page_errors", not errs, errs)
            await ctx.close()

        # ---- 10. 320 px wide with large text: nothing cut off or overlapping; targets still 44 px
        for sd in ("day", "nv"):
            big = "document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = '125%'; const s = document.createElement('style'); s.textContent = '#hset { font-size: 125% !important; } #hset * { font-size: 1.15em; }'; document.head.appendChild(s); });"
            ctx, pg, errs = await page(state={"port": 2, **LOOKS[sd]}, vp=(320, 568), extra=GROUP + big)
            await tap(pg, '#tiles [data-go="settings"]', 800)
            f = await pg.evaluate(FIT); up = await pg.evaluate(UP)
            check(f"{sd}: at_320_px_with_large_text_nothing_is_cut_or_overlaps", f == [], f)
            t = await pg.evaluate(TARGETS + f"('{CTL}')")
            check(f"{sd}: at_320_px_targets_are_still_44_px", up and t == [], t)
            c = await pg.evaluate(CONTRAST + "('#hset, #hset *')")
            check(f"{sd}: at_320_px_contrast_holds", up and c == [], c)
            await pg.screenshot(path=f"{OUT}/settings-320-{sd}.png")
            await pg.evaluate("(document.querySelector('#hset') || {}).scrollTop = 700"); await pg.wait_for_timeout(150); await pg.screenshot(path=f"{OUT}/settings-320-{sd}-mid.png")
            await pg.evaluate("(document.querySelector('#hset') || {}).scrollTop = 99999"); await pg.wait_for_timeout(150); await pg.screenshot(path=f"{OUT}/settings-320-{sd}-end.png")
            check(f"{sd}: no_page_errors_320", not errs, errs)
            await ctx.close()

        # ---- review, Dec 22: one card straight after another, a double tap, a late send, and a card that was open before Settings
        ctx, pg, errs = await page(extra=GROUP); OPEN = "[...document.querySelectorAll('#locCard, #bkCard, #newsCard, #accCard, #fbForm')].filter(c => !c.hidden).map(c => c.id).join()"
        await tap(pg, '#tiles [data-go="settings"]', 700); deep = await pg.evaluate("history.state.d")
        await tap(pg, '#setAcc', 600); await pg.evaluate("(() => { const b = history.back.bind(history); history.back = () => setTimeout(b, 40); document.querySelector('#accClose').click(); setTimeout(() => document.querySelector('#setNews').click(), 10); })()"); await pg.wait_for_timeout(700)
        o = await pg.evaluate(OPEN); s = await st(pg); check("a_card_opened_while_another_closes_stays_open", o == "newsCard" and s["page"], (o, s))
        await pg.evaluate("history.go(-1)"); await pg.wait_for_timeout(500); o = await pg.evaluate(OPEN); s = await st(pg); d = await pg.evaluate("history.state.d")
        check("and_back_returns_to_settings_with_no_step_left_over", o == "" and s["page"] and d == deep, (o, s, d, deep))
        await pg.evaluate("delete history.back")
        bad = []
        for q, x in (("#setNews", "#newsOk"), ("#setAcc", "#accClose")):
            await tap(pg, q, 600); await pg.locator(x).scroll_into_view_if_needed(); bx = await pg.locator(x).bounding_box(); X, Y = bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2
            await pg.mouse.click(X, Y); await pg.mouse.click(X, Y); await pg.wait_for_timeout(700); o = await pg.evaluate(OPEN); s = await st(pg)
            if o or not s["page"]: bad.append((q, o, s)); await pg.evaluate("sfcT.home.go('settings')"); await pg.wait_for_timeout(600)
        check("a_double_tap_on_a_close_button_only_closes_the_card", not bad, bad)
        far = await pg.evaluate("(() => { const r = document.querySelector('#hbar [data-bar=plan]').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")   # (the bar hides while a card shows)
        await tap(pg, '#setAcc', 600); bx = await pg.locator('#accClose').bounding_box()
        one = asyncio.ensure_future(pg.mouse.click(bx["x"] + bx["width"] / 2, bx["y"] + bx["height"] / 2)); await asyncio.sleep(.12); await pg.mouse.click(*far); await one; await pg.wait_for_timeout(800); s = await st(pg)
        check("a_quick_tap_somewhere_else_still_works", s["sec"] == "plan", s); await pg.evaluate("sfcT.home.go('settings')"); await pg.wait_for_timeout(700)
        await tap(pg, '#hset [data-fb]', 500); await tap(pg, '#fbClose', 600); await pg.evaluate("document.querySelector('#setKn').focus(); document.querySelector('#fbForm').hidden = true"); await pg.wait_for_timeout(200)
        f = await pg.evaluate("document.activeElement.id"); check("a_send_that_finishes_late_leaves_the_field_alone", f == "setKn", f)
        await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#newsCard').hidden = false; sfcT.home.go('settings')"); await pg.wait_for_timeout(600)
        await pg.evaluate("history.back()"); await pg.wait_for_timeout(600); o = await pg.evaluate(OPEN); s = await st(pg); check("a_card_open_before_settings_closes_first", o == "" and s["page"], (o, s))
        check("no_page_errors_cards", not errs, errs); await ctx.close()

        # ---- 11. the own-piece rule: a mistake in the page puts the old card back, and the rest keeps working
        ctx, pg, errs = await page(extra=GROUP)
        await tap(pg, '#tiles [data-go="settings"]', 700)
        await pg.evaluate("(e => { if (e) e.focus = () => { throw new Error('test: a mistake in the Settings page'); }; })(document.querySelector('#hsetTitle'))")
        await tap(pg, '#setClose', 600); await tap(pg, '#mapTile', 600); await tap(pg, '#btnLayers', 300); await tap(pg, '#btnSet', 800); s = await st(pg)
        kids = await pg.evaluate("[...document.querySelector('#setCard').children].length")
        check("a_mistake_in_the_page_opens_the_old_settings_card_instead", s["card"] and not s["page"] and s["sec"] == "settings" and kids >= 10 and not await pg.evaluate("!!document.querySelector('#hset')"), {"s": s, "kids": kids})
        check("and_the_old_card_has_its_parts_in_order", before == await pg.evaluate(ORDER), await pg.evaluate(ORDER))
        await tap(pg, '#setClose', 600); await tap(pg, '#brandHome', 500); await tap(pg, '#tiles [data-go=plan]', 900); s = await st(pg)
        lg = await pg.evaluate("(() => { document.querySelector('#hbar [data-bar=log]').click(); return 1; })()"); await pg.wait_for_timeout(800); s2 = await st(pg)
        check("and_the_plan_and_log_book_pages_still_work", s["plan"] and s["sec"] == "plan" and s2["log"] and s2["sec"] == "log", {"plan": s, "log": s2})
        await ctx.close()
        ctx, pg, errs = await page(extra=GROUP)
        await pg.evaluate("sfcT.setpage && sfcT.setpage.uninstall()"); await pg.wait_for_timeout(300)
        await tap(pg, '#tiles [data-go="settings"]', 700); s = await st(pg)
        check("taking_the_page_out_puts_the_old_card_back", s["card"] and not s["page"] and before == await pg.evaluate(ORDER), {"s": s})
        await tap(pg, '#setClose', 600); await tap(pg, '#tiles [data-go=plan]', 900); s = await st(pg)
        check("and_plan_is_still_a_page", s["plan"] and s["sec"] == "plan", s)
        check("no_page_errors_testpal", not errs, errs)
        await ctx.close()
        # review, Dec 14: a mistake while the page shows brings Settings back the old way, and the map is not left out of reach
        ctx, pg, errs = await page(extra=GROUP)
        await tap(pg, '#tiles [data-go="settings"]', 700)
        await pg.evaluate("sfcT.setpage && sfcT.setpage.uninstall()"); await pg.wait_for_timeout(600); s = await st(pg)
        reach = await pg.evaluate("!document.getElementById('map').inert && !document.getElementById('map').hasAttribute('aria-hidden')")
        check("a_mistake_while_showing_brings_settings_back_the_old_way", s["card"] and not s["page"] and s["sec"] == "settings", s)
        check("a_mistake_while_showing_leaves_the_map_in_reach", reach, reach)
        await ctx.close()
        # the pages About links to (spec: "Trust and privacy"; Kyle, Dec 23, 8:05 PM, terms "under my own name"): the terms say who runs the app and
        # what it isn't, with no blanks left; Privacy, Terms and Licenses link one another, wear today's name and fit a small phone
        web = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web'); src = {}
        for n in ("privacy", "terms", "licenses"):
            f = os.path.join(web, n + ".html"); src[n] = open(f, encoding="utf-8").read() if os.path.exists(f) else ""
        tm = src["terms"]; txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", tm[tm.find("<main>"):]))
        check("the_terms_say_who_runs_it_and_when_they_changed", "Saltwater Dashboard is run by Kyle Nelson." in txt and re.search(r"last updated [A-Z][a-z]+ \d{1,2}, 20\d\d", txt) is not None, txt[:200])
        parts = ("doesn't tell you whether to go", "The skipper decides", "Not for navigation", "National Weather Service marine forecast", "Department of Fish and Wildlife", "Mexican waters",
                 "13 or older", "at least 30 days before", "California law applies", "support@saltwaterdashboard.com")
        check("the_terms_have_every_part", all(w in txt for w in parts), [w for w in parts if w not in txt])
        # The five additions of Dec 27, 2026, word for word (the testers' line reworded that evening: some already use the app)
        five = ("Warnings in the app can be late, wrong or missing. No warning on the screen doesn't mean there isn't one.", "The line to a spot is straight. It can cross land, rocks or shallow water.",
                "A lost phone, cleared browser data or a deleted icon can wipe them, and a phone can clear them by itself. Use Back up everything in Settings, and keep that file private.",
                "Spots, catches and messages you send to a friend or group pass through our server scrambled, so we can't read them, and are deleted there within 30 days.",
                "Testers we invite from January 4, 2027, must be 18 or older.", "are deleted there within 30 days. The people you send them to can keep them.", "This free version will end some time after a paid one opens. The app will say so at least 30 days before.")
        check("the_terms_have_the_additions_for_the_testers", all(w in txt for w in five), [w for w in five if w not in txt])
        check("the_terms_have_no_blanks_and_no_arbitration", tm != "" and "<mark" not in tm and "to be chosen" not in txt and "arbitrat" not in txt.lower())
        lock = [(re.findall(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)">', src[n]), '<meta name="referrer" content="no-referrer">' in src[n]) for n in ("privacy", "terms")]
        check("the_terms_page_is_locked_down_like_the_privacy_page", lock[0] == lock[1] and len(lock[0][0]) == 1 and lock[0][1], lock)
        check("the_privacy_page_wears_todays_name", "<title>Privacy · Saltwater Dashboard</title>" in src["privacy"] and "SCB" not in src["privacy"] and "SoCal Fish Charts" not in src["privacy"])
        W = lambda p: open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", p), encoding="utf-8").read(); idx = W("web/index.html"); fine = idx[idx.find('<p class="fine">Charts, wrecks, rocks'):]; fine = fine[:fine.find("</p>")]
        # Dec 28: each source credited as its own page asks (spec: "Credits and the bait link: the requirement")
        AWARDS = ("NA21NOS0120091", "NA26NOSX012C0015"); lic = W("web/licenses.html"); app = W("web/app.js")
        check("the_wave_forecast_is_the_university_of_hawaiis_not_noaas", "University of Hawaii" in fine and "University of Hawaii" in lic and not re.search(r"NOAA(’s|'s)? WaveWatch", fine + lic + app + W("pipeline/wind.py")), re.findall(r".{30}NOAA(?:’s|'s)? WaveWatch.{20}", fine + lic + app + W("pipeline/wind.py")))
        check("pacioos_sentence_has_both_awards", all(a in lic for a in AWARDS))
        check("both_temperature_datasets_by_reference_number", all(f'href="https://doi.org/{d}"' in lic for d in ("10.5067/GHLDY-3S281", "10.5067/GHGMR-4FJ04")) and "NOAA/STAR" in lic and "NOAA/STAR" in fine)
        check("baja_currents_name_who_paid", all(w in lic for w in ("National Ocean Partnership Program", "Office of Naval Research", "funded by the U.S. Navy", "DoD High Performance Computing Modernization Program")))
        check("place_names_are_credited", "Geographic Names" in lic and "Geographic Names" in fine)
        check("eelgrass_names_all_four_groups", all(w in lic for w in ("Pacific Marine and Estuarine Fish Habitat Partnership", "Pacific States Marine Fisheries Commission", "The Nature Conservancy", "NOAA Office of Habitat Conservation")))
        check("the_trip_plans_areas_are_said_apart_from_the_built_in_spots", "general fishing areas" in lic and "public sources and local knowledge" in lic)
        g = W("web/data/grounds.json"); check("the_public_grounds_file_has_no_working_notes", not re.search(r"owner|Kyle|confirmed by|captain|landing.s|plans?/|pipeline/", g, re.I) and not any("src" in k for k in json.loads(g)["known"]), re.findall(r".{20}(?:owner|Kyle|captain).{20}", g)[:4])
        check("nor_does_the_places_file", not re.search(r"owner|Kyle", W("web/data/places.json")), re.findall(r".{40}owner.{10}", W("web/data/places.json")))
        ctx = await b.new_context(viewport={"width": 320, "height": 640}); pg = await ctx.new_page(); got = {}
        for n in ("privacy", "terms", "licenses"):
            r = await pg.goto(BASE + n + ".html"); got[n] = [r.status, *await pg.evaluate("[document.documentElement.scrollWidth, [...document.querySelectorAll('a')].map(a => a.getAttribute('href')).filter(h => /^(\\w+\\.html|\\.\\/)$/.test(h))]")]
        check("privacy_terms_and_licenses_link_one_another_and_the_chart", all(v[0] == 200 and set(v[2]) >= ({"privacy.html", "terms.html", "licenses.html", "./"} - {n + ".html"}) for n, v in got.items()), got)
        check("the_terms_page_fits_a_small_phone", got["terms"][0] == 200 and got["terms"][1] <= 320, got["terms"])
        await ctx.close()
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
