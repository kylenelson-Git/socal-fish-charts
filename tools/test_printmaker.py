"""The printmaker look (plans/gemini-theme/requirement.md, Dec 13): paper, ink borders, four inks (indigo #111D22, bone #FAF6EE,
terracotta #BE5431, sage #4C6E5E; Night's surface #0E1519). Day, Night and Bright sun take it on every screen: Home, the Map's panels,
buttons, badges and legend frame, Plan, the Log book, Log a catch, Groups, Settings, What's new and the notes. Night vision and Auto are
unchanged (tools/test_styles.py keeps their checks). What this file pins, in each of the three looks:
  1. the look's tokens, and Night vision's tokens exactly as v0.34.0 shipped them;
  2. cards and buttons: an ink edge (1 px; 1.5 to 2 px in Bright sun), 8 to 10 px corners, no box shadow, no gradient;
  3. headings in Oswald 600 capitals (Bright sun: heavier), and the bar beside the name in terracotta;
  4. Bright sun: white paper, near-black ink, a red warning banner, heavier type, the active tab's icon filled;
  5. the map's own panels (Settings, Groups, What's new, Log a catch, a note, the legend's frame, the buttons) in the look's inks, read by
     the requirement's rules (body text 7 to 1; rust text 4.5 to 1, or 3 to 1 large; text on a rust or red fill 4.5 to 1), with none of
     the old navy, blue, pink or orange left;
  6. the map's own colors (temperatures, water color, currents) pixel for pixel the same with the look on as with it off.
    python3 tools/run_gate.py --only test_printmaker.py"""
import asyncio, base64, datetime, hashlib, json, os, re, sys, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('PM_SHOTS', '/tmp/printmaker-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)           # 12:15 PM in San Diego, the pinned data's moment
GALE = {"features": [{"properties": {"event": "Gale Warning", "onset": "2026-12-11T19:00:00+00:00", "ends": "2026-12-12T20:00:00+00:00", "headline": "test",
    "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": ["PZZ745"]}}}]}
PICKS = {"day": {"screen": "day"}, "night": {"screen": "night", "nightRed": False}, "sun": {"screen": "sun"}}
INK = {"indigo": "rgb(17, 29, 34)", "bone": "rgb(250, 246, 238)", "terracotta": "rgb(190, 84, 49)", "sage": "rgb(76, 110, 94)", "night": "rgb(14, 21, 25)"}
# 1. each look's tokens (home.css), as the browser resolves them
TOKENS = {
    "day": {"--sd-page": "#FAF6EE", "--sd-panel": "#FAF6EE", "--sd-line": "#111D22", "--sd-rule": "#4C6E5E", "--sd-ink": "#111D22", "--sd-ink2": "#2A3A40", "--sd-ink3": "#33503F",
            "--sd-accent": "#BE5431", "--sd-accent-ink": "#FFFFFF", "--sd-text-accent": "#9A3F20", "--sd-num": "#BE5431", "--sd-mark": "#BE5431", "--sd-good": "#4C6E5E",
            "--sd-danger": "#BE5431", "--sd-danger-ink": "#FFFFFF", "--sd-badge": "#BE5431", "--sd-chart": "#4C6E5E", "--sd-sel": "#111D22", "--sd-sel-ink": "#FAF6EE",
            "--sd-top": "#111D22", "--sd-edge": "1px", "--sd-radius": "10px", "--sd-shadow": "none"},
    "night": {"--sd-page": "#0E1519", "--sd-panel": "#16222A", "--sd-line": "#BE5431", "--sd-rule": "#6A7E88", "--sd-ink": "#E8E1D3", "--sd-ink2": "#CFC7B8", "--sd-ink3": "#BDB6A8",
              "--sd-accent": "#A84726", "--sd-accent-ink": "#FAF6EE", "--sd-text-accent": "#E58A66", "--sd-num": "#BE5431", "--sd-mark": "#BE5431", "--sd-good": "#7FA691",
              "--sd-danger": "#A84726", "--sd-danger-ink": "#FAF6EE", "--sd-badge": "#A84726", "--sd-chart": "#7FA691", "--sd-sel": "#A84726", "--sd-sel-ink": "#FAF6EE",
              "--sd-top": "#0E1519", "--sd-edge": "1px", "--sd-radius": "10px", "--sd-shadow": "none"},
    "sun": {"--sd-page": "#FFFFFF", "--sd-panel": "#FFFFFF", "--sd-line": "#0A0F12", "--sd-rule": "#3A464C", "--sd-ink": "#0A0F12", "--sd-ink2": "#1A2328", "--sd-ink3": "#26323A",
            "--sd-accent": "#8A3416", "--sd-accent-ink": "#FFFFFF", "--sd-text-accent": "#8A3416", "--sd-num": "#8A3416", "--sd-mark": "#BE5431", "--sd-good": "#1F5C3F",
            "--sd-danger": "#B3121F", "--sd-danger-ink": "#FFFFFF", "--sd-badge": "#8A3416", "--sd-chart": "#26323A", "--sd-sel": "#0A0F12", "--sd-sel-ink": "#FFFFFF",
            "--sd-top": "#0A0F12", "--sd-edge": "2px", "--sd-radius": "8px", "--sd-shadow": "none"},
}
# Night vision's block, word for word as v0.34.0 shipped it: the printmaker look must not touch it
NV_V034 = """--sd-page: #000000; --sd-panel: #0A0200; --sd-raised: #120400; --sd-line: #4A1400; --sd-rule: #2E0C00; --sd-bar: #000000; --sd-band: #000000;
  --sd-ink: #FF2A00; --sd-ink2: #FA2400; --sd-ink3: #F52000; --sd-accent: #E05A00; --sd-accent-ink: #000000; --sd-text-accent: #E05A00; --sd-num: #E05A00;
  --sd-good: #E05A00; --sd-warn: #E05A00; --sd-warn-ink: #000000; --sd-danger: #FF2A00; --sd-danger-ink: #000000; --sd-danger-text: #FF2A00; --sd-focus: #E05A00;
  --sd-badge: #E05A00; --sd-badge-ink: #000000; --sd-pill: #120400; --sd-pill-ink: #FF2A00; --sd-pill-edge: inset 0 0 0 1.5px #4A1400; --sd-unchecked: #120400; --sd-scale-ring: #4A1400;
  --sd-accent-soft: #E05A00; --sd-accent-pale: #E05A00; --sd-warn-bg: #140400; --sd-link: #E05A00; --sd-chart: #7A2200;
  --sd-pic-land: #000000; --sd-pic-coast: #4A1400; --sd-pic-nodata: #140400; --sd-pic-dot: #E05A00; --sd-pic-ring: #FF2A00; --sd-pic-cold: #2A0000; --sd-pic-warm: #B43200;
  --sd-edge: 1px; --sd-shadow: none;"""
# what must not be left anywhere in the three looks' chrome: v0.34.0's navy, blue, pink and orange
OLD = {"rgb(11, 34, 57)": "navy", "rgb(18, 49, 79)": "navy2", "rgb(54, 89, 125)": "navy edge", "rgb(15, 29, 46)": "night navy", "rgb(29, 111, 224)": "blue", "rgb(23, 63, 120)": "night blue",
       "rgb(255, 61, 154)": "pink", "rgb(125, 15, 92)": "night pink", "rgb(255, 122, 26)": "orange", "rgb(138, 66, 16)": "night orange", "rgb(255, 90, 31)": "orange", "rgb(255, 106, 26)": "orange",
       "rgb(242, 82, 24)": "orange", "rgb(178, 58, 8)": "orange ink", "rgb(244, 244, 241)": "old white", "rgb(10, 11, 12)": "old black", "rgb(21, 23, 26)": "old panel"}
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_printmaker.log'), 'w')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
def hexrgb(h): h = h.lstrip('#'); return f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"
def _rgb(c): return [float(v) for v in re.findall(r"[\d.]+", c or "")[:3]] or [0, 0, 0]
def warm(c): r, g, b = _rgb(c); return r > g + 40 and r > b + 40
def need(x):
    if warm(x.get("bg")): return 4.5
    if warm(x.get("fg")): return 3 if x["large"] else 4.5
    return 7
def unreadable(rows): return [dict(x, need=need(x)) for x in rows if x["r"] < need(x) or (x["fg"] == INK["terracotta"] and not x["large"] and not warm(x["bg"]))]

TOKS = """(names => { const rs = getComputedStyle(document.documentElement), o = {}; for (const n of names) o[n] = rs.getPropertyValue(n).trim(); return o; })"""
# every text with its own words, against the first opaque background behind it
CONTRAST = """(sel => { const ch = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const [r, g, b] = ch(c).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = ch(c); return m.length > 3 ? m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return getComputedStyle(document.documentElement).backgroundColor; };
  const out = []; for (const root of document.querySelectorAll(sel)) for (const el of [root, ...root.querySelectorAll('*')]) {
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[hidden]') || !el.getClientRects().length || +cs.opacity === 0) continue;
    if (el.closest('#legend .bar, #legend .lg i, #legend .lg.cur b[class*=w], .leaflet-pane')) continue;   // the map's own colors (the legend's scale, swatches and current-strength words): not the look's
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const a = lum(cs.color), b = lum(bg(el)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), px = parseFloat(cs.fontSize), w = +cs.fontWeight;
    out.push({ el: (el.id ? '#' + el.id : '') + '.' + String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className).split(' ')[0] + ' ' + el.tagName, text: el.textContent.trim().slice(0, 24),
      r: +r.toFixed(2), large: px >= 24 || (px >= 18.66 && w >= 700), fg: cs.color, bg: bg(el) }); } return out; })"""
# a card's frame: a real border, or the panel inside a 1 px line-colored edge (Home's tiles and the pages' cards, so the focus ring can be the edge)
FRAME = """(sel => [...document.querySelectorAll(sel)].filter(e => e.getClientRects().length && !e.closest('[hidden]')).map(e => {
  const c = getComputedStyle(e), kid = e.firstElementChild, k = kid && getComputedStyle(kid);
  const padEdge = parseFloat(c.borderTopWidth) === 0 && k && parseFloat(c.paddingTop) > 0 && parseFloat(c.paddingTop) <= 2 && k.backgroundColor !== 'rgba(0, 0, 0, 0)' && c.backgroundColor !== k.backgroundColor;
  return { el: (e.id ? '#' + e.id : '') + '.' + String(e.className).split(' ')[0], edge: padEdge ? parseFloat(c.paddingTop) : parseFloat(c.borderTopWidth), color: padEdge ? c.backgroundColor : c.borderTopColor,
    style: padEdge ? 'solid' : c.borderTopStyle, radius: parseFloat(c.borderTopLeftRadius), radiusBR: parseFloat(c.borderBottomRightRadius), clip: c.clipPath,
    shadow: [c.boxShadow, k ? k.boxShadow : 'none'].filter(s => s !== 'none'), grad: [c.backgroundImage, k ? k.backgroundImage : 'none'].filter(s => s !== 'none') }; }))"""
# every color the chrome shows (text, fill, edges, outline, shadow, icon stroke and fill), for the leftovers check
COLORS = """(sel => { const out = []; const add = (el, p, c) => { for (const m of (c || '').matchAll(/rgba?\\([^)]*\\)/g)) { const v = m[0].match(/[\\d.]+/g); if (v.length > 3 && +v[3] === 0) continue; out.push([(el.id || String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className).slice(0, 24) || el.tagName), p, m[0].replace(/rgba\\((\\d+), (\\d+), (\\d+), [\\d.]+\\)/, 'rgb($1, $2, $3)')]); } };
  for (const root of document.querySelectorAll(sel)) for (const el of [root, ...root.querySelectorAll('*')]) {
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[hidden]') || !el.getClientRects().length) continue;
    if (el.closest('#legend .bar, #legend .lg, #legend .ticks, .leaflet-pane, img, canvas')) continue;   // the map's own colors
    if ([...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) add(el, 'color', cs.color);
    add(el, 'background', cs.backgroundColor + ' ' + cs.backgroundImage); if (parseFloat(cs.borderTopWidth) > 0) add(el, 'border', cs.borderTopColor);
    if (cs.boxShadow !== 'none') add(el, 'shadow', cs.boxShadow); if (el instanceof SVGElement) { add(el, 'stroke', cs.stroke); add(el, 'fill', cs.fill); } }
  return out; })"""
# the chrome over the map, and the badges on it that take the look (a catch count, a buoy, a distance, a group's mark): hidden, so what is
# compared is the map's own colors and nothing else
HIDE_UI = ("#top, #topLeft, #modes, #tools, #legend, #sheet, #readout, #lowLeft, #low, #optPanel, #toast, #hbar, #navbar, #home, #hpage, #hlog, #ports, .card, #logForm, #fbForm, "
           ".leaflet-control-container, .landicon .lml, .baiticon, .buoytag, .stk, .cwm span, .wxm, .leg, #map .borderlbl")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state, alerts=GALE, vp=(390, 844), extra=None, wait=900):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1');" + seed(state={"port": 2, **state}) + seed(ver="0.31.0", portSet=1) + (extra or "") + " } catch (e) {}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        async def tap(pg, sel, ms=500): await pg.click(sel); await pg.wait_for_timeout(ms)
        def frames_ok(sd, fr, want_color, lo=8, hi=10, sun_lo=1.5, sun_hi=2):
            bad = []
            for f in fr:
                e_lo, e_hi = (sun_lo, sun_hi) if sd == "sun" else (1, 1)
                if not (e_lo <= f["edge"] <= e_hi) or f["color"] != want_color or f["style"] != "solid" or not (lo <= f["radius"] <= hi) or f["clip"] != "none" or f["shadow"] or f["grad"]: bad.append(f)
            return bad

        # ---- 1. tokens: each look's, and Night vision's word for word
        css = urllib.request.urlopen(BASE + "home.css").read().decode()
        nv = re.findall(r'html\[data-sd="nv"\]\s*\{([^}]*)\}', css)
        norm = lambda t: re.sub(r"\s+", " ", t).strip()
        check("night_vision_tokens_are_exactly_v0_34_0s", len(nv) == 1 and norm(nv[0]) == norm(NV_V034), [norm(x) for x in nv])
        # every selector that reaches Night vision (leaving out the ones that exclude it, :not([data-sd="nv"])): v0.34.0 had 11, all its own
        # (v0.35.0, Kyle 5:38 PM Dec 13, "Go with B": Night vision's map rules are one block of their own at the end, after NVMAP; before it, v0.34.0's 11)
        NVMAP = "Night vision on the map (v0.35.0"
        nvrules = []
        for m in re.finditer(r"([^{}]+)\{", re.sub(r"/\*.*?\*/", "", css[:css.index(NVMAP)] if NVMAP in css else "", flags=re.S)):
            for sel in m.group(1).split(','):
                if '[data-sd="nv"]' in re.sub(r":not\([^()]*(\([^()]*\))?[^()]*\)", "", sel): nvrules.append(sel.strip())
        check("no_new_rule_reaches_night_vision_its_11_selectors_are_v0_34_0s", len(nvrules) == 11 and all(r.startswith('html[data-sd="nv"]') for r in nvrules), [len(nvrules), nvrules])
        for sd, st in PICKS.items():
            ctx, pg, errs = await page(st)
            got = await pg.evaluate(TOKS, list(TOKENS[sd]))
            want = {k: (v if not v.startswith('#') else v.upper()) for k, v in TOKENS[sd].items()}
            check(f"{sd}: the_looks_tokens_are_the_printmaker_inks", {k: v.upper() if v.startswith('#') else v for k, v in got.items()} == want, {k: [got[k], want[k]] for k in want if (got[k].upper() if got[k].startswith('#') else got[k]) != want[k]})

            # ---- 2. Home: cards and buttons framed in ink, rounded 8 to 10 px, no shadow, no gradient; headings; the name's bar
            line = hexrgb(TOKENS[sd]["--sd-line"])
            fr = await pg.evaluate(FRAME, '#mapTile, #tiles .htile, #portBtn, #styleBtn')
            check(f"{sd}: home_cards_and_buttons_have_an_ink_edge_8_to_10_px_corners_no_shadow_no_gradient", len(fr) >= 7 and not frames_ok(sd, fr, line), frames_ok(sd, fr, line) or len(fr))
            hd = await pg.evaluate("""[...document.querySelectorAll('.hname .hfull b, #tiles .htname, #mapTile .htname')].map(e => { const c = getComputedStyle(e); return [e.textContent, c.fontFamily.split(',')[0].replace(/["']/g, ''), +c.fontWeight, c.textTransform, e.textContent === e.textContent.toUpperCase()]; })""")
            hw = (lambda w: w >= 600) if sd == "sun" else (lambda w: w == 600)
            check(f"{sd}: headings_are_oswald_600_capitals" + ("_or_heavier" if sd == "sun" else ""), len(hd) >= 6 and all(h[1] == "Oswald" and hw(h[2]) and (h[3] == "uppercase" or h[4]) for h in hd), hd)
            bars = await pg.evaluate("[getComputedStyle(document.querySelector('.hname .hbar')).backgroundColor]")
            sh = await pg.evaluate("[...document.querySelectorAll('#home *')].filter(e => e.getClientRects().length && getComputedStyle(e).boxShadow !== 'none' && !e.matches('.hchip, .hscale, .hscale *')).map(e => [e.id || e.className, getComputedStyle(e).boxShadow])")
            check(f"{sd}: nothing_on_home_casts_a_shadow", not sh, sh)
            if sd == "sun":
                w = await pg.evaluate("[getComputedStyle(document.querySelector('#warnChip .ht > .warning')).backgroundColor, +getComputedStyle(document.querySelector('#home')).fontWeight]")
                r, g, bl = _rgb(w[0])
                check("sun: the_warning_banner_is_red_and_the_type_is_heavier", r >= 150 and g <= 40 and bl <= 50 and w[1] >= 600, w)
            else:
                w = await pg.evaluate("getComputedStyle(document.querySelector('#warnChip .ht > .warning')).backgroundColor")
                check(f"{sd}: the_warning_banner_is_brick", w == "rgb(149, 59, 35)" and warm(w), w)   # (Tester fixes 1: the mockup Kyle picked, Dec 22; it was the terracotta chip)
            await tap(pg, '#styleBtn', 300)
            m = await pg.evaluate("(c => [c.boxShadow, parseFloat(c.borderTopWidth), c.borderTopColor, parseFloat(c.borderTopLeftRadius)])(getComputedStyle(document.querySelector('#styleMenu')))")
            check(f"{sd}: the_style_menu_is_a_card_ink_edge_no_shadow", m[0] == "none" and m[1] >= 1 and m[2] == line and 8 <= m[3] <= 10, m)
            await pg.keyboard.press("Escape")

            # ---- the Plan page and the Log book: the same cards, the same headings, the app icon on Plan and the bar on Log book
            await tap(pg, '#tiles [data-go=plan]', 900)
            if sd == "sun":
                pill = await pg.evaluate("getComputedStyle(document.querySelector('#hbar button.on .hbi')).backgroundColor")
                check("sun: the_active_plan_tab_has_a_filled_icon_background", pill not in ("transparent", "rgba(0, 0, 0, 0)"), pill)
            fr = await pg.evaluate(FRAME, '#hpage .hcard:not(.red):not(.flagged):not(.made), #hpage .hpgbtn, #hpage .hpgtabs')   # (a warning's or a flagged card's edge is its rust or red)
            check(f"{sd}: plan_cards_have_an_ink_edge_8_to_10_px_corners_no_shadow_no_gradient", len(fr) >= 6 and not frames_ok(sd, fr, line), frames_ok(sd, fr, line) or len(fr))
            t = await pg.evaluate("(c => [c.fontFamily.split(',')[0].replace(/[\"']/g, ''), +c.fontWeight, c.textTransform, ((i) => i && i.getAttribute('src') === 'icons/apple-touch-icon.png' && i.complete && i.naturalWidth > 0 && i.width === 36 && i.height === 36 && i.alt === '')(document.querySelector('#hpgTitle img.planIcon'))])(getComputedStyle(document.querySelector('#hpgTitle')))")
            check(f"{sd}: plan_heading_shows_the_loaded_iphone_icon", t[3], t)
            check(f"{sd}: the_plan_title_is_oswald_600_capitals", t[0] == "Oswald" and hw(t[1]) and t[2] == "uppercase", t)
            await pg.screenshot(path=f"{OUT}/plan-{sd}.png")
            await tap(pg, '#hbar [data-bar=log]', 900)
            fr = await pg.evaluate(FRAME, '#hlog .hlogbtn:not(.on), #hlog .hlogtabs, #hlog .hlogq, #hlog .hlogcard')
            check(f"{sd}: log_book_buttons_and_boxes_have_an_ink_edge_8_to_10_px_corners_no_shadow", len(fr) >= 3 and not frames_ok(sd, fr, line), frames_ok(sd, fr, line) or len(fr))
            t = await pg.evaluate("(c => [c.fontFamily.split(',')[0].replace(/[\"']/g, ''), +c.fontWeight, c.textTransform, getComputedStyle(document.querySelector('#hlog .hlogmark')).backgroundColor])(getComputedStyle(document.querySelector('#hlog h1')))")
            bars.append(t[3])
            check(f"{sd}: the_log_book_title_is_oswald_600_capitals", t[0] == "Oswald" and hw(t[1]) and t[2] == "uppercase", t)
            if sd == "sun":
                # (Kyle's printmaker icons, Dec 13 evening: the bar's Map, Plan, Log book and Groups are one-ink masks that can't be filled in; the open
                # section's icon sits filled instead, light on a filled pill, in every look; Home's house is still a drawn icon, filled as before)
                ic = await pg.evaluate("""(b => { const s = b.querySelector('svg path, svg rect'), i = b.querySelector('.ic'), h = b.querySelector('.hbi');
                  return s ? ['svg', getComputedStyle(s).fill] : i ? ['ic', getComputedStyle(h).backgroundColor, getComputedStyle(i).backgroundColor] : ['none']; })(document.querySelector('#hbar button.on'))""")
                check("sun: on_the_log_book_too_the_active_tabs_icon_is_filled", (ic[0] == "svg" and ic[1] not in ("none", "rgba(0, 0, 0, 0)"))
                      or (ic[0] == "ic" and ic[1] not in ("none", "rgba(0, 0, 0, 0)") and ic[2] not in ("none", "rgba(0, 0, 0, 0)") and ic[1] != ic[2]), ic)
            await pg.screenshot(path=f"{OUT}/logbook-{sd}.png")

            # ---- 5. the map: its top bar, buttons, badges and legend frame; then its panels
            await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(900)
            top = await pg.evaluate("[getComputedStyle(document.querySelector('#brandHome')).backgroundColor]")
            check(f"{sd}: the_maps_home_button_is_the_looks_dark_ink", top == [hexrgb(TOKENS[sd]["--sd-top"])], top)
            check(f"{sd}: the_bar_beside_the_apps_name_is_terracotta_on_home_and_log", bars == [INK["terracotta"]] * 2, bars)
            fr = await pg.evaluate(FRAME, '#tools button, #views')
            mapline = "rgb(111, 135, 152)" if sd == "night" else line   # the woodcut look (Kyle's pick, Dec 22): at night the map's own edges are gray-blue, 2 points in every look
            badf = [f for f in fr if f["shadow"] or f["grad"] or f["edge"] < 2 or f["color"] != mapline]
            check(f"{sd}: the_maps_buttons_and_legend_frame_have_an_ink_edge_and_no_shadow", len(fr) >= 3 and not badf, badf or len(fr))
            lg = await pg.evaluate("(c => parseFloat(c.borderTopLeftRadius))(getComputedStyle(document.querySelector('#views')))")
            check(f"{sd}: the_legend_frame_has_8_to_10_px_corners", 8 <= lg <= 10, lg)
            await pg.screenshot(path=f"{OUT}/map-{sd}.png")
            rows = await pg.evaluate(CONTRAST, '#top, #views, #tools, #waterBtns, #difDays, #wbShelf, #low'); left = await pg.evaluate(COLORS, '#top, #tools, #modes')
            left += [x for x in await pg.evaluate(COLORS, '#legend') if x[1] != 'color' or x[0] == 'legend']
            panels = {}
            for name, how, sel in (("settings", "sfcT.home.go('settings')", "#setCard"), ("whats_new", "document.querySelector('#setNews').click()", "#newsCard"),
                                   ("groups", "sfcT.home.go('groups')", "#sheet"), ("toast", "sfcT.toast ? sfcT.toast('A note', 4000) : null", "#toast")):
                if name == "groups": await pg.evaluate("document.querySelector('#newsCard').hidden = true; document.querySelector('#setCard').hidden = true")
                await pg.evaluate(how); await pg.wait_for_timeout(900)
                if name == "settings" and await pg.evaluate("!!document.querySelector('#hset:not([hidden])')"): sel = "#hset .hsetcard"   # (Dec 14: Settings is a page of cards; CFG.pages.settings off: the card)
                shown = await pg.evaluate(f"(e => !!e && !e.hidden && getComputedStyle(e).display !== 'none' && e.getClientRects().length > 0)(document.querySelector('{sel}'))")
                if name == "toast" and not shown:   # (no hook: a note the app shows by itself, Settings' Screen buttons say what they do)
                    await pg.evaluate("sfcT.home.go('settings')"); await pg.wait_for_timeout(500)
                    await pg.evaluate(f"document.querySelector('#screenMode [data-screen={st['screen']}]').click()"); await pg.wait_for_timeout(400)
                    shown = await pg.evaluate("(e => !e.hidden && getComputedStyle(e).display !== 'none' && e.textContent.trim().length > 0)(document.querySelector('#toast'))")
                panels[name] = shown
                if not shown: continue
                await pg.screenshot(path=f"{OUT}/{name}-{sd}.png")
                rows += await pg.evaluate(CONTRAST, sel); left += await pg.evaluate(COLORS, sel)
                fr = await pg.evaluate(FRAME, sel)
                bad = [f for f in fr if f["shadow"] or f["grad"] or (name != "groups" and (f["edge"] < (1.5 if sd == "sun" else 1) or f["color"] != line or not (8 <= f["radius"] <= 12)))]
                check(f"{sd}: {name}_is_a_card_with_an_ink_edge_and_no_shadow", fr and not bad, bad or fr)
            check(f"{sd}: settings_whats_new_groups_and_a_note_all_open", all(panels.values()) and len(panels) == 4, panels)
            # Log a catch: the form over the map
            await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(500); await tap(pg, '#tiles [data-go=log]', 900); await tap(pg, '#hlog .hlogcta:visible', 1200)
            lf = await pg.evaluate("(f => !f.hidden)(document.querySelector('#logForm'))")
            check(f"{sd}: log_a_catch_opens", lf, lf)
            if lf:
                await pg.screenshot(path=f"{OUT}/logform-{sd}.png")
                rows += await pg.evaluate(CONTRAST, '#logForm'); left += await pg.evaluate(COLORS, '#logForm')
                fr = await pg.evaluate("(c => [c.boxShadow, c.backgroundImage, parseFloat(c.borderTopWidth), c.borderTopColor])(getComputedStyle(document.querySelector('#logForm')))")
                check(f"{sd}: log_a_catch_has_an_ink_edge_and_no_shadow", fr[0] == "none" and fr[1] == "none" and fr[2] >= (1.5 if sd == "sun" else 1) and fr[3] == line, fr)
            low = unreadable(rows)
            check(f"{sd}: the_maps_panels_body_text_7_to_1_rust_4_5_to_1_or_3_to_1_large_text_on_a_fill_4_5_to_1", len(rows) > 80 and not low, low[:10])
            mn = min(rows, key=lambda x: x["r"] / need(x)); say(f"CLOSEST {sd}: {mn}")
            old = sorted({(x[0], x[1], OLD[x[2]]) for x in left if x[2] in OLD})
            check(f"{sd}: no_old_navy_blue_pink_or_orange_left_in_the_maps_chrome_and_panels", len(left) > 100 and not old, old[:20])
            check(f"no_page_errors_{sd}", not errs, errs); await ctx.close()

        # ---- 6. the map's own colors: the same pixels with the look on as with it off (only the frame, buttons, badges and panels change)
        VIEWS = {"bottom": {"mode": "gray"}, "temps_and_currents": {"mode": "temps", "ov": "temp", "cur": "now"}, "water_color": {"mode": "temps", "ov": "chl"}}
        for (sd, st), (vw, view) in [(a, v) for a in PICKS.items() for v in VIEWS.items()]:
            ctx, pg, errs = await page({**st, **view}, wait=600)
            await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(2500)
            await pg.add_style_tag(content=HIDE_UI + " { visibility: hidden !important; }"); await pg.wait_for_timeout(600)
            box = await pg.evaluate("(r => ({ x: r.left, y: r.top, width: r.width, height: r.height }))(document.querySelector('#map').getBoundingClientRect())")
            on = await pg.screenshot(clip=box); await pg.wait_for_timeout(300)
            on2 = await pg.screenshot(clip=box)
            sdv = await pg.evaluate("(() => { const v = document.documentElement.dataset.sd; delete document.documentElement.dataset.sd; return v; })()"); await pg.wait_for_timeout(600)
            off = await pg.screenshot(clip=box)
            await pg.evaluate(f"document.documentElement.dataset.sd = '{sdv}'"); await pg.wait_for_timeout(600)
            back = await pg.screenshot(clip=box)
            open(f"{OUT}/mappix-{sd}-{vw}-on.png", "wb").write(on); open(f"{OUT}/mappix-{sd}-{vw}-off.png", "wb").write(off)
            px = await pg.evaluate("""(async ([a, b]) => { const load = async s => { const i = new Image(); i.src = 'data:image/png;base64,' + s; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const x = c.getContext('2d'); x.drawImage(i, 0, 0); return x.getImageData(0, 0, c.width, c.height).data; };
              const A = await load(a), B = await load(b); let diff = 0; const cols = new Set(); for (let i = 0; i < A.length; i += 4) { if (A[i] !== B[i] || A[i + 1] !== B[i + 1] || A[i + 2] !== B[i + 2]) diff++; if (i % 64 === 0) cols.add((A[i] << 16) | (A[i + 1] << 8) | A[i + 2]); }
              return { diff, n: A.length / 4, colors: cols.size }; })""", [base64.b64encode(on).decode(), base64.b64encode(off).decode()])
            steady = hashlib.sha256(on).hexdigest() == hashlib.sha256(on2).hexdigest() == hashlib.sha256(back).hexdigest()
            mode = await pg.evaluate("[sfcT.S.mode, sfcT.S.ov, sfcT.S.cur]")
            check(f"{sd}: {vw}: the_maps_own_colors_are_the_same_pixels_with_the_look_on_and_off", sdv == sd and steady and px["diff"] == 0 and px["colors"] > 50
                  and mode[0] == view["mode"], {"sd": sdv, "steady": steady, "mode": mode, **px})
            say(f"MAP PIXELS {sd} {vw}: sha256 {hashlib.sha256(on).hexdigest()[:16]} ({px['colors']} colors sampled)")
            check(f"no_page_errors_map_{sd}_{vw}", not errs, errs); await ctx.close()
        # ---- 7. Night vision (Kyle, 5:38 PM Dec 13: "Go with B"): the map keeps its real colors with Night's own dimming, so its pixels
        # are Night's: Temps, Bottom and Water color, with the chrome and the look's badges hidden in both
        for vw, view in VIEWS.items():
            shots, dims = {}, {}
            for sd, st in (("night", PICKS["night"]), ("nv", {"screen": "night", "nightRed": True})):
                ctx, pg, errs = await page({**st, **view}, wait=600)
                await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(2500)
                dims[sd] = await pg.evaluate("+getComputedStyle(document.querySelector('#nightDim')).opacity")
                # (Kyle 10:04 PM Dec 13: Night lost its dimming, Night vision keeps B's; the colors under the dimming are compared, the dimming checked apart)
                await pg.add_style_tag(content=HIDE_UI + ", #nightDim { visibility: hidden !important; }"); await pg.wait_for_timeout(600)
                box = await pg.evaluate("(r => ({ x: r.left, y: r.top, width: r.width, height: r.height }))(document.querySelector('#map').getBoundingClientRect())")
                shots[sd] = (await pg.screenshot(clip=box), await pg.evaluate("document.documentElement.dataset.sd"))
                open(f"{OUT}/mappix-nvb-{vw}-{sd}.png", "wb").write(shots[sd][0])
                check(f"no_page_errors_nvb_{vw}_{sd}", not errs, errs); await ctx.close()
            ctx, pg, errs = await page(PICKS["night"], wait=300)
            px = await pg.evaluate("""(async ([a, b]) => { const load = async s => { const i = new Image(); i.src = 'data:image/png;base64,' + s; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; const x = c.getContext('2d'); x.drawImage(i, 0, 0); return x.getImageData(0, 0, c.width, c.height).data; };
              const A = await load(a), B = await load(b); let off = 0, maxd = 0, blue = 0; for (let i = 0; i < A.length; i += 4) { const d = Math.max(Math.abs(A[i] - B[i]), Math.abs(A[i + 1] - B[i + 1]), Math.abs(A[i + 2] - B[i + 2])); if (d > 2) off++; if (d > maxd) maxd = d; if (B[i + 2] > B[i] + 30) blue++; }
              return { off, n: A.length / 4, maxd, blue }; })""", [base64.b64encode(shots["night"][0]).decode(), base64.b64encode(shots["nv"][0]).decode()])
            check(f"nv: {vw}: the_map_keeps_its_real_colors_the_same_pixels_as_night_within_2_levels", shots["nv"][1] == "nv" and shots["night"][1] == "night" and px["off"] <= px["n"] * .002
                  and (vw == "bottom" or px["blue"] > 1000), px)
            check(f"nv: {vw}: night_vision_keeps_bs_dimming_045_and_night_has_none", abs(dims.get("nv", 0) - .45) < .01 and dims.get("night") == 0, dims)
            await ctx.close()
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
