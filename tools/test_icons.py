"""Icons and real map colors (plans/gemini-theme/requirement.md, "Icons and real map colors", Kyle Dec 13, 2026 evening).
The Gemini printmaker icons replace the emoji (map view buttons, round map buttons, the app's icons); every other emoji in the app's own
frame and panels is a Lucide line icon; each icon is one ink, a mask over the text color, so it follows every look; and the map keeps
its real colors in Day, Night and Bright sun (10:04 PM, "1. Yes": no Bright sun filter, no Night dimming). What this file pins:
  1. the files: every icon the CSS asks for exists (square WebP with transparency, 48 and 96 px), every file is asked for, and
     tools/make_ui_icons.py and web/home.css name the same icons;
  2. the listed buttons, in Day, Night, Bright sun and Night vision: no emoji, the right icon, a text label or aria-label, 44 px or more;
  3. one ink: each icon's color is its button's text color, which is the look's ink (a selected button: filled, with a light icon);
     in Night vision the frame's icons show no blue and green at most 0.42 x red;
  4. the map's pixels the same in Day, Night and Bright sun within 2 levels (Temps, Bottom, Water color); no dimming sheet, no filter;
  5. no emoji left in the visible frame and panels (Home, the map's bar, buttons, Temps bar and Layers, Settings, Groups, Log a catch);
  6. the rod drawing on Log a catch and the empty Log book; the style menu and Settings say plainly what Night and Night vision do;
  7. the fish drawings blend in (Kyle, 12:41 AM Dec 14: "where I don't see white around it"): in every look no plate or light box behind
     a drawing (the fish counts card, the labels on the map, Log a catch, the Trip plan picker), and on Night's dark panels a thin light
     edge round each drawing's own outline instead (red in Night vision).
    python3 tools/run_gate.py --only test_icons.py"""
import asyncio, base64, datetime, json, os, re, sys, urllib.request
from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time
from PIL import Image
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WEB = os.path.join(ROOT, 'web')
OUT = os.environ.get('IC_SHOTS', '/tmp/icons-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # 12:15 PM in San Diego, the pinned data's moment
LOOKS = {"day": {"screen": "day"}, "night": {"screen": "night", "nightRed": False}, "sun": {"screen": "sun"}, "nv": {"screen": "night", "nightRed": True}}
INK = {"day": "rgb(17, 29, 34)", "night": "rgb(232, 225, 211)", "sun": "rgb(10, 15, 18)"}   # each look's --sd-ink (Night vision: red, by its tokens and the frame's filter)
# the listed buttons (Kyle's picks): selector -> icon name
MAP_BUTTONS = {"#modes [data-mode=chart]": "chart", "#modes [data-mode=gray]": "bottom", "#modes [data-mode=sat]": "satellite", 
               "#modes [data-mode=wind]": "wind", "#btnTemps": "temps",
               "#btnLayers": "layers", "#btnLocate": "locate", "#btnSpot": "mark", "#btnCatch": "catch"}
PANEL_BUTTONS = {"#ovPick [data-ov=temp]": "temps", "#ovPick [data-ov=chl]": "water", "#btnAll": "layers", "#btnSet": "settings"}   # in the Layers panel (Dec 22: less covering the map)
HOME_BUTTONS = {"#tiles [data-go=groups]": "groups", "#tiles [data-go=plan]": "tripplan", "#tiles [data-go=log]": "fishing", "#tiles [data-go=settings]": "settings"}
BAR_BUTTONS = {"#hbar [data-bar=map]": "chart", "#hbar [data-bar=plan]": "tripplan", "#hbar [data-bar=log]": "fishing", "#hbar [data-bar=groups]": "groups"}
# simple symbols that may stay as text (the requirement: the warning symbol, check marks and arrows stay simple)
EMOJI = r"[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}\u{1F7E0}-\u{1F7EB}\u{2B1B}\u{2B1C}]"
ALLOW = "✓✕×›‹→←▾▴▲▼▸◂↗↻·°…—–©®™"
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_icons.log'), 'w')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
def b64(x): return base64.b64encode(x).decode()
def rgb(c): return [float(v) for v in re.findall(r"[\d.]+", c or "")[:3]] or [0, 0, 0]
def lum(c):
    def ch(v): v /= 255; return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in rgb(c)); return .2126 * r + .7152 * g + .0722 * b
def ratio(a, b): x, y = lum(a), lum(b); return (max(x, y) + .05) / (min(x, y) + .05)

# ---- 1. the files
css = open(os.path.join(WEB, 'home.css'), encoding='utf8').read()
asked = dict(re.findall(r"\.ic-([a-z0-9-]+)\s*\{[^}]*?url\(['\"]?icons/ui/([a-z0-9-]+)-\d+\.webp", css))
files = sorted(f for f in os.listdir(os.path.join(WEB, 'icons/ui')) if f.endswith('.webp')) if os.path.isdir(os.path.join(WEB, 'icons/ui')) else []
used = set(re.findall(r"icons/ui/([a-z0-9-]+\.webp)", css))
check("every_icon_file_the_css_asks_for_exists", used and all(os.path.isfile(os.path.join(WEB, 'icons/ui', f)) for f in used), sorted(f for f in used if not os.path.isfile(os.path.join(WEB, 'icons/ui', f))))
check("every_file_in_icons_ui_is_used", files and set(files) <= used, sorted(set(files) - used))
swtxt = open(os.path.join(WEB, 'sw.js'), encoding='utf-8').read()
check("every_icon_in_icons_ui_is_kept_offline_by_the_service_worker", files and all(f"'icons/ui/{f}'" in swtxt for f in files), sorted(f for f in files if f"'icons/ui/{f}'" not in swtxt))
tool = open(os.path.join(ROOT, 'tools/make_ui_icons.py'), encoding='utf8').read()
tnames = set(re.findall(r"'([a-z]+)':\s*'(?:fish:)?[a-z0-9-]+\.png'", tool[tool.index('ICONS = {'):tool.index('}', tool.index('ICONS = {'))]))
check("the_tool_and_the_css_name_the_same_icons", tnames and tnames <= set(asked.values()) and {v for v in asked.values() if v != 'rod'} <= tnames, [sorted(tnames ^ set(asked.values()))])
need = {"chart", "bottom", "satellite", "temps", "wind", "water", "layers", "locate", "more", "mark", "catch", "settings", "groups", "chat", "alerts", "tripplan", "spot",
        "fishing", "hotbite", "boat", "tide", "sun", "camera"}
check("all_23_of_kyles_icons_are_there_at_48_and_96_px", all(f"{n}-{s}.webp" in files for n in need for s in (48, 96)), sorted(f"{n}-{s}" for n in need for s in (48, 96) if f"{n}-{s}.webp" not in files))
bad = []
for f in files:
    im = Image.open(os.path.join(WEB, 'icons/ui', f))
    a = im.getchannel('A') if im.mode == 'RGBA' else None
    if im.size[0] != im.size[1] or not a or a.getextrema()[0] != 0 or a.getextrema()[1] < 200: bad.append([f, im.size, im.mode])
check("each_file_is_square_with_a_transparent_background", not bad, bad)
size = sum(os.path.getsize(os.path.join(WEB, 'icons/ui', f)) for f in files)
check("the_icon_files_add_up_to_under_160_kb", 0 < size < 160 * 1024, size); say(f"ICON FILES: {len(files)}, {size / 1024:.1f} KB")
yt = Image.open(os.path.join(WEB, 'icons/ui/catch-96.webp')) if 'catch-96.webp' in files else None
check("log_a_catch_is_a_fish_silhouette_wider_than_tall", yt is not None and (lambda bb: bb[2] - bb[0] > 1.6 * (bb[3] - bb[1]))(yt.getchannel('A').getbbox()), yt and yt.getchannel('A').getbbox())

# the visible texts that still hold an emoji (with the simple symbols allowed), under the given roots
EMOJI_LEFT = """(([sel, re, allow]) => { const R = new RegExp(re, 'u'), out = [];
  for (const root of document.querySelectorAll(sel)) { const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) { const e = n.parentElement; if (!e || e.closest('[hidden], .leaflet-pane, script, style, option, select')) continue;
      const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden' || !e.getClientRects().length) continue;
      const t = [...n.textContent].filter(c => !allow.includes(c) && c !== '\\uFE0E' && c !== '\\uFE0F').join(''); if (R.test(t)) out.push([(e.id || e.className || e.tagName).toString().slice(0, 30), n.textContent.trim().slice(0, 50)]); } }
  return out; })"""
# a button's icon: the element, its mask, its color against the button's own text color and fill, and the button's size and name
BTN = """(([sel, re]) => { const b = document.querySelector(sel); if (!b) return null; const R = new RegExp(re, 'u'); const ic = b.querySelector('.ic');
  const af = getComputedStyle(b, '::after'), grow = af.content !== 'none' && af.position === 'absolute' ? Math.max(0, -parseFloat(af.top) || 0) : 0;   // a button's full-size tap area (::after, inset below 0)
  const be = getComputedStyle(b, '::before'), tall = be.content !== 'none' && be.position === 'absolute' ? Math.max(0, -parseFloat(be.top) || 0) + Math.max(0, -parseFloat(be.bottom) || 0) : 0;   // the thin bar of views: its buttons' tap reaches past them, up and down (measured for real in test_map_bars.py)
  const holder = (ic || b.querySelector('svg') || b).parentElement || b;   // the icon's ink comes from what holds it (a tab's icon holder, a tile's top line, the button)
  const cs = getComputedStyle(holder), r = b.getBoundingClientRect(), ics = ic && getComputedStyle(ic);
  let fill = null; for (let e = ic || b.querySelector('svg'); e && e !== b.parentElement; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (e !== ic && !/rgba\\(.*, 0\\)$/.test(c) && c !== 'transparent') { fill = c; break; } }
  const text = [...b.querySelectorAll('*'), b].filter(e => !e.closest('[aria-hidden=true]') || e === b).map(e => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('')).join('').trim();
  return { cls: ic ? ic.className : null, mask: ics ? (ics.webkitMaskImage || ics.maskImage) : null, icColor: ics ? ics.backgroundColor : null, color: cs.color, fill, w: r.width + 2 * grow, h: r.height + Math.max(2 * grow, tall),
    label: b.getAttribute('aria-label') || text, emoji: R.test(b.textContent), on: b.classList.contains('on'), iw: ic ? ic.getBoundingClientRect().width : 0, hidden: ic ? ic.getAttribute('aria-hidden') : null }; })"""
NVPIX = """(async b64 => { const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode(); const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
  const x = c.getContext('2d'); x.drawImage(img, 0, 0); const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0, worst = null, maxR = 0;
  for (let i = 0; i < d.length; i += 4) { const r = d[i], g = d[i + 1], bl = d[i + 2]; if (r > maxR) maxR = r; if (bl > 3 || g > .42 * r + 4) { n++; if (!worst) worst = [r, g, bl]; } }
  return { bad: n, worst, maxR, total: d.length / 4 }; })"""
DIFF = """(async ([a, b]) => { const load = async s => { const i = new Image(); i.src = 'data:image/png;base64,' + s; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const x = c.getContext('2d'); x.drawImage(i, 0, 0); return x.getImageData(0, 0, c.width, c.height).data; };
  const A = await load(a), B = await load(b); let off = 0, maxd = 0; const cols = new Set(); for (let i = 0; i < A.length; i += 4) { const d = Math.max(Math.abs(A[i] - B[i]), Math.abs(A[i + 1] - B[i + 1]), Math.abs(A[i + 2] - B[i + 2])); if (d > 2) off++; if (d > maxd) maxd = d; if (i % 64 === 0) cols.add((A[i] << 16) | (A[i + 1] << 8) | A[i + 2]); }
  return { off, n: A.length / 4, maxd, colors: cols.size }; })"""
HIDE_UI = ("#top, #topLeft, #modes, #tools, #legend, #sheet, #readout, #lowLeft, #low, #optPanel, #toast, #hbar, #navbar, #home, #hpage, #hlog, #ports, .card, #logForm, #fbForm, "
           ".leaflet-control-container, .landicon .lml, .buoytag, .stk, .cwm span, .wxm, .leg, #hchat, .baiticon")   # (.baiticon: the bait barge marks take the look's colors by design, Kyle Dec 14; test_bait_card.py checks them)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state, wait=900):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1');" + seed(state={"port": 2, **state}) + seed(ver="0.31.0", portSet=1) + " } catch (e) {}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        def judge(sd, sel, name, x, where):
            bad = []
            if x is None: return ["missing"]
            if x["emoji"]: bad.append("emoji left")
            if not x["cls"] or f"ic-{name}" not in x["cls"].split(): bad.append(f"icon {x['cls']}")
            if not x["mask"] or f"icons/ui/{name}-" not in x["mask"]: bad.append(f"mask {str(x['mask'])[:80]}")
            if x["hidden"] != "true": bad.append("icon not aria-hidden")
            if not x["label"]: bad.append("no label")
            if x["w"] < 44 or x["h"] < 44: bad.append(f"target {x['w']:.0f}x{x['h']:.0f}")
            if x["iw"] < 16: bad.append(f"icon {x['iw']:.0f} px")
            if x["icColor"] != x["color"]: bad.append(f"ink {x['icColor']} vs text {x['color']}")
            if sd != "nv":
                if x["on"] or (where == "hbar" and x["fill"]):   # a selected button: filled, with a light icon on it
                    if not x["fill"] or ratio(x["icColor"], x["fill"]) < 3: bad.append(f"selected: fill {x['fill']} icon {x['icColor']}")
                elif where in ("modes", "home") and x["icColor"] != INK[sd]: bad.append(f"ink {x['icColor']} not the look's {INK[sd]}")   # (the bar's idle tabs: its own quieter ink, checked above as the tab's color)
            return bad

        for sd, st in LOOKS.items():
            # ---- 2 and 3. Home tiles and the bottom bar on Plan
            ctx, pg, errs = await page(st)
            async def button_icons(where, buttons):
                res = {sel: judge(sd, sel, name, await pg.evaluate(BTN, [sel, EMOJI]), where) for sel, name in buttons.items()}
                check(f"{sd}: {where}_icons_one_ink_labelled_44_px", all(not v for v in res.values()), {k: v for k, v in res.items() if v})
            await button_icons("home", HOME_BUTTONS)
            left = await pg.evaluate(EMOJI_LEFT, ["#home", EMOJI, ALLOW])
            check(f"{sd}: no_emoji_left_on_home", not left, left[:12])
            await pg.screenshot(path=f"{OUT}/home-{sd}.png")
            if sd in ("night", "nv"):
                await pg.click('#styleBtn'); await pg.wait_for_timeout(400)
                sub = await pg.evaluate("Object.fromEntries([...document.querySelectorAll('#styleMenu [data-sd-pick]')].map(b => [b.dataset.sdPick, b.textContent.replace(/\\s+/g, ' ').trim()]))")
                check(f"{sd}: the_style_menu_describes_night_plainly_and_neither_night_nor_night_vision_dims_the_map",
                      "today" not in sub.get("night", "x").lower() and "dim" not in (sub.get("night", "") + sub.get("nv", "")).lower() and "map" in sub.get("nv", "").lower(), sub)
                await pg.screenshot(path=f"{OUT}/stylemenu-{sd}.png"); await pg.keyboard.press("Escape")
            await pg.click('#tiles [data-go=plan]'); await pg.wait_for_timeout(700)
            await button_icons("hbar", BAR_BUTTONS)
            hb = await pg.evaluate(BTN, ["#hbar [data-bar=plan]", EMOJI])
            check(f"{sd}: the_active_tab_is_filled_with_a_light_icon", hb and hb["on"] and hb["fill"] and ratio(hb["color"], hb["fill"]) >= 3, hb)
            left = await pg.evaluate(EMOJI_LEFT, ["#hbar", EMOJI, ALLOW])
            check(f"{sd}: no_emoji_left_on_the_bar", not left, left[:12])
            # ---- the map with Temps: the view buttons, the Temps bar, the round buttons, the top bar's Settings
            await pg.evaluate("sfcT.S.mode = 'temps'; sfcT.S.ov = 'temp'; sfcT.home.go('map')"); await pg.wait_for_timeout(500)
            await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1500)
            res = {}
            for sel, name in MAP_BUTTONS.items():
                x = await pg.evaluate(BTN, [sel, EMOJI]); res[sel] = judge(sd, sel, name, x, "modes" if sel.startswith("#modes") else "map")
            await pg.click('#btnLayers'); await pg.wait_for_timeout(400)
            for sel, name in PANEL_BUTTONS.items():
                x = await pg.evaluate(BTN, [sel, EMOJI]); res[sel] = judge(sd, sel, name, x, "map")
            left = await pg.evaluate(EMOJI_LEFT, ["#optPanel", EMOJI, ALLOW]); check(f"{sd}: no_emoji_left_in_the_layers_panel", not left, left[:12])
            await pg.click('#optClose'); await pg.wait_for_timeout(300)
            check(f"{sd}: map_view_buttons_temps_bar_round_buttons_and_settings_show_kyles_icons_one_ink_labelled_44_px", all(not v for v in res.values()), {k: v for k, v in res.items() if v})
            on = await pg.evaluate(BTN, ["#modes [data-mode=gray]", EMOJI])
            check(f"{sd}: the_selected_view_button_is_filled_with_an_icon_that_stands_out", on and on["on"] and on["fill"] and ratio(on["icColor"], on["fill"]) >= 4.5 and (lum(on["icColor"]) > lum(on["fill"])) == (sd != "night"), on)   # (at night the view that's on is pale with a dark icon: the woodcut look, Kyle's pick, Dec 22)
            if sd != "nv":
                off = await pg.evaluate(BTN, ["#modes [data-mode=chart]", EMOJI])
                check(f"{sd}: an_unselected_view_icon_is_the_looks_ink", off and off["icColor"] == INK[sd] and not off["on"], off)
            left = await pg.evaluate(EMOJI_LEFT, ["#top, #topLeft, #tools, #lowLeft, #low, #legend", EMOJI, ALLOW])
            check(f"{sd}: no_emoji_left_in_the_maps_bar_buttons_and_temps_bar", not left, left[:12])
            shot = await pg.screenshot(path=f"{OUT}/map-temps-{sd}.png")
            if sd == "nv":   # the frame's icons: no blue, green at most 0.42 x red (the middle of each button, so no map shows round its corners)
                worst = []
                for sel in list(MAP_BUTTONS) + ["#modes"]:
                    bx = await pg.evaluate(f"(r => r && r.width ? {{ x: r.left + r.width * .2, y: r.top + r.height * .2, width: r.width * .6, height: r.height * .6 }} : null)(document.querySelector('{sel}') && document.querySelector('{sel}').getBoundingClientRect())")
                    if not bx: continue
                    px = await pg.evaluate(NVPIX, b64(await pg.screenshot(clip=bx)))
                    if px["bad"]: worst.append([sel, px])
                check("nv: the_map_buttons_and_their_icons_show_no_blue_and_green_at_most_0_42_red", not worst, worst)
            # Layers
            await pg.click('#btnLayers'); await pg.wait_for_timeout(300); await pg.click('#btnAll'); await pg.wait_for_timeout(900)
            left = await pg.evaluate(EMOJI_LEFT, ["#sheet", EMOJI, ALLOW])
            check(f"{sd}: no_emoji_left_in_layers", not left, left[:12])
            await pg.evaluate("sfcT.home.go('settings')"); await pg.wait_for_timeout(900)
            left = await pg.evaluate(EMOJI_LEFT, ["#setCard, #hset", EMOJI, ALLOW])   # (Dec 14: the card's parts are on the Settings page)
            check(f"{sd}: no_emoji_left_in_settings", not left, left[:12])
            red = await pg.evaluate("document.querySelector('label:has(#lRed)').textContent")
            check(f"{sd}: settings_says_red_at_night_keeps_the_maps_colors_without_dimming", "map" in red and "dim" not in red.lower(), red)
            hd = await pg.evaluate("(h => h && h.querySelector('.ic.ic-settings') && !/[\\p{Extended_Pictographic}]/u.test(h.textContent))(document.querySelector('#setCard .lf-head strong'))")
            check(f"{sd}: the_settings_title_has_the_ships_wheel", hd, hd)
            await pg.screenshot(path=f"{OUT}/settings-{sd}.png")
            check(f"no_page_errors_{sd}", not errs, errs); await ctx.close()

            # ---- Groups, the Log book (empty) and Log a catch
            ctx, pg, errs = await page(st)
            await pg.evaluate("sfcT.home.go('groups')"); await pg.wait_for_timeout(1200)
            left = await pg.evaluate(EMOJI_LEFT, ["#sheet, #hpage, #hgrp", EMOJI, ALLOW])
            check(f"{sd}: no_emoji_left_on_groups", not left, left[:12])
            ics = await pg.evaluate("[...new Set([...document.querySelectorAll('#sheet .ic, #hpage .ic, #hgrp .ic')].filter(e => e.getClientRects().length).map(e => [...e.classList].find(c => c.startsWith('ic-'))))]")
            check(f"{sd}: groups_shows_the_app_icons", {"ic-groups", "ic-hotbite"} <= set(ics), ics)
            await pg.screenshot(path=f"{OUT}/groups-{sd}.png")
            await pg.evaluate("sfcT.home.go('log')"); await pg.wait_for_timeout(1200)
            await still_boxes(pg, "#hlogEmpty .ic-rod")
            em = await pg.evaluate("(e => e && !e.hidden && [...e.querySelectorAll('.ic-rod')].map(i => [i.getBoundingClientRect().width, getComputedStyle(i).webkitMaskImage || getComputedStyle(i).maskImage]))(document.querySelector('#hlogEmpty'))")
            check(f"{sd}: the_empty_log_book_shows_kyles_rod_drawing", em and em[0][0] >= 64 and "icons/ui/rod-" in em[0][1], em)
            await pg.screenshot(path=f"{OUT}/logbook-{sd}.png")
            await pg.click('#hlog .hlogcta:visible'); await pg.wait_for_timeout(1200); await pg.click('#lfMore'); await pg.wait_for_timeout(1200)
            await still_boxes(pg, "#logForm .ic-rod")   # (the drawing heads the whole form; the fast one starts with the fish)
            lf = await pg.evaluate("(f => !f.hidden && [...f.querySelectorAll('.ic-rod')].filter(i => i.getClientRects().length).map(i => [i.getBoundingClientRect().width, getComputedStyle(i).webkitMaskImage || getComputedStyle(i).maskImage]))(document.querySelector('#logForm'))")
            check(f"{sd}: log_a_catch_shows_kyles_rod_drawing", lf and lf[0][0] >= 48 and "icons/ui/rod-" in lf[0][1], lf)
            left = await pg.evaluate(EMOJI_LEFT, ["#logForm", EMOJI, ALLOW])
            check(f"{sd}: no_emoji_left_in_log_a_catch", not left, left[:12])
            await pg.screenshot(path=f"{OUT}/logform-{sd}.png")
            check(f"no_page_errors_groups_log_{sd}", not errs, errs); await ctx.close()

        # ---- 7. the fish drawings: no plate, no light box; on dark panels a thin light edge round the drawing (red in Night vision)
        FISHART = """(() => { const ch = c => (c.match(/[\\d.]+/g) || []).map(Number); const op = c => { const m = ch(c); return m.length < 4 || m[3] > .5; };
          const lum = c => { const [r, g, b] = ch(c); return (.2126 * r + .7152 * g + .0722 * b) / 255; };
          const under = el => { for (let e = el.parentElement; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (op(c) && c !== 'rgba(0, 0, 0, 0)') return c; } return 'rgb(255, 255, 255)'; };
          return [...document.querySelectorAll('img.fishart')].filter(i => i.getClientRects().length && !i.closest('[hidden]')).map(i => { const cs = getComputedStyle(i), sh = (cs.filter.match(/drop-shadow\\((rgba?\\([^)]*\\))/) || [])[1] || '';
            return { where: (i.closest('[id]') || {}).id, cls: i.className, bg: cs.backgroundColor, pad: cs.paddingLeft, under: under(i), dark: lum(under(i)) < .35, edge: sh, edgeLum: sh ? lum(sh) : null, edgeRgb: sh ? ch(sh).slice(0, 3) : null }; }); })()"""
        for sd, st in LOOKS.items():
            ctx, pg, errs = await page(st)
            rows = []
            await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(1500)
            rows += await pg.evaluate(FISHART)   # the counts' labels on the map
            await pg.evaluate("document.querySelector('.landicon .lm').dispatchEvent(new MouseEvent('click', { bubbles: true }))"); await pg.wait_for_timeout(1500)
            rows += await pg.evaluate(FISHART)   # the landing's fish counts card
            await pg.screenshot(path=f"{OUT}/counts-{sd}.png")
            await pg.evaluate("document.querySelector('#landCard').hidden = true; sfcT.home.go('log')"); await pg.wait_for_timeout(900)
            await pg.click('#hlog .hlogcta:visible'); await pg.wait_for_timeout(1200)
            rows += await pg.evaluate(FISHART)   # Log a catch's species
            bad = [r for r in rows if r["bg"] != "rgba(0, 0, 0, 0)" or r["pad"] not in ("0px", "")]
            check(f"{sd}: fish_drawings_have_no_plate_or_box_behind_them", len(rows) >= 20 and not bad, bad[:6] or len(rows))
            if sd == "night":
                dark = [r for r in rows if r["dark"]]
                check("night: on_dark_panels_each_fish_drawing_has_a_thin_light_edge", len(dark) >= 10 and all(r["edge"] and r["edgeLum"] > .75 for r in dark), [r for r in dark if not (r["edge"] and r["edgeLum"] > .75)][:6] or len(dark))
            if sd == "nv":
                check("nv: each_fish_drawings_edge_is_red_only", rows and all(r["edgeRgb"] and r["edgeRgb"][2] == 0 and r["edgeRgb"][1] <= .42 * r["edgeRgb"][0] + .5 for r in rows), [r for r in rows if not r["edgeRgb"]][:6])
            if sd in ("day", "sun"):
                light = [r for r in rows if not r["dark"] and r["edge"]]
                check(f"{sd}: on_paper_the_drawings_have_no_edge", not light, light[:6])
            check(f"no_page_errors_fish_{sd}", not errs, errs); await ctx.close()

        # ---- 4. the map's real colors: Day, Night and Bright sun the same pixels within 2 levels (the frame and the look's badges hidden)
        VIEWS = {"temps": {"mode": "temps", "ov": "temp", "cur": "now"}, "bottom": {"mode": "gray"}, "water_color": {"mode": "temps", "ov": "chl"}}
        for vw, view in VIEWS.items():
            shots, how = {}, {}
            for sd in ("day", "night", "sun"):
                ctx, pg, errs = await page({**LOOKS[sd], **view}, wait=600)
                await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(2500)
                how[sd] = await pg.evaluate("""[document.documentElement.dataset.sd, (d => d ? +getComputedStyle(d).opacity : 0)(document.querySelector('#nightDim')),
                  [...document.querySelectorAll('#map .leaflet-pane')].map(p => getComputedStyle(p).filter).filter(f => f !== 'none')]""")
                await pg.add_style_tag(content=HIDE_UI + " { visibility: hidden !important; }"); await pg.wait_for_timeout(600)
                box = await pg.evaluate("(r => ({ x: r.left, y: r.top, width: r.width, height: r.height }))(document.querySelector('#map').getBoundingClientRect())")
                shots[sd] = await pg.screenshot(clip=box); open(f"{OUT}/mappix-{vw}-{sd}.png", "wb").write(shots[sd])
                check(f"no_page_errors_map_{vw}_{sd}", not errs, errs)
                if sd != "sun": await ctx.close()
                else: last = (ctx, pg)
            ctx, pg = last
            for other in ("night", "sun"):
                px = await pg.evaluate(DIFF, [b64(shots["day"]), b64(shots[other])])
                check(f"{vw}: {other}_shows_the_same_map_pixels_as_day_within_2_levels", px["off"] <= px["n"] * .002 and px["colors"] > 50, px)
            check(f"{vw}: no_dimming_sheet_and_no_filter_on_the_map_in_day_night_and_bright_sun", all(h[1] == 0 and not h[2] for h in how.values()) and [h[0] for h in how.values()] == ["day", "night", "sun"], how)
            await ctx.close()
        # Night vision: the map keeps B's dimming (Kyle, 5:38 PM Dec 13); the 10:04 PM decision was Night and Bright sun only
        ctx, pg, errs = await page(LOOKS["nv"]); await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(1200)
        nv = await pg.evaluate("[document.documentElement.dataset.sd, (d => d ? +getComputedStyle(d).opacity : 0)(document.querySelector('#nightDim'))]")
        check("nv: the_map_keeps_its_dimming_045_as_b_chose", nv[0] == "nv" and abs(nv[1] - .45) < .01, nv)   # (B, 5:38 PM; only Night and Bright sun lost theirs at 10:04 PM)
        await ctx.close()
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
