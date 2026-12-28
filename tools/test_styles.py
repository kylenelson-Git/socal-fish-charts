"""v0.34.0, color styles (spec: "Color styles: the requirement", Kyle Dec 12). Home, the Plan and Trip plan pages, the bottom bar, the
harbor picker and the quick-switch menu follow the app's one Screen setting: Day -> Day, Sun -> Bright sun, Night -> Night, Night with
Red at night -> Night vision, Auto -> Night (or Night vision) after dark by the map's own rule, else Day (CFG.stylesAutoDay). A 44 px
button on Home opens a five-row menu that changes that same setting (so the map changes too). The map's own look does not change.
CFG.styles = false (and ON = false in boot.js) is the app as in v0.31.0. The deploy runs this on the minified build (true is !0 there).
    python3 tools/run_gate.py --only test_styles.py"""
import asyncio, datetime, json, os, re, sys, urllib.request
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('STYLES_SHOTS', '/tmp/styles-shots'); os.makedirs(OUT, exist_ok=True)
UTC = datetime.timezone.utc
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)           # 12:15 PM in San Diego, the pinned data's moment
BEFORE = datetime.datetime(2026, 12, 12, 0, 30, tzinfo=UTC)         # 4:30 PM: before sunset (about 4:45) and civil dusk (about 5:12)
AFTER = datetime.datetime(2026, 12, 12, 1, 45, tzinfo=UTC)          # 5:45 PM: after civil dusk, the map's Auto is dark
GALE = {"features": [{"properties": {"event": "Gale Warning", "onset": "2026-12-11T19:00:00+00:00", "ends": "2026-12-12T20:00:00+00:00", "headline": "test",
    "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": ["PZZ745"]}}}]}
NONE = {"features": []}
ON = r"(?:true|!0)"
STYLES_OFF = (r"(\bstyles:\s*)" + ON, r"\1false")
AUTO_PHONE = (r"(stylesAutoDay:\s*)(['\"])day\2", r"\1'phone'")
BOOT_OFF = (r"var ON = true", "var ON = false")
TOK = {   # the printmaker look (plans/gemini-theme/requirement.md, Dec 13): page, panel, ink, warning and advisory fills, the theme color, the strip
          # behind the iPhone clock (band), the map's top bar (top: the theme color on the map) and the map's own panels (mpanel). Night vision: v0.34.0's, unchanged.
    "day": {"panel": "rgb(250, 246, 238)", "bar": "rgb(250, 246, 238)", "page": "rgb(250, 246, 238)", "ink": "rgb(17, 29, 34)", "danger": "rgb(190, 84, 49)", "warn": "rgb(190, 84, 49)", "theme": "#FAF6EE",
            "band": "rgb(17, 29, 34)", "top": "rgb(17, 29, 34)", "maptheme": "#111D22", "mpanel": "rgb(250, 246, 238)"},
    "night": {"panel": "rgb(22, 34, 42)", "bar": "rgb(14, 21, 25)", "page": "rgb(14, 21, 25)", "ink": "rgb(232, 225, 211)", "danger": "rgb(168, 71, 38)", "warn": "rgb(168, 71, 38)", "theme": "#0E1519",
              "band": "rgb(14, 21, 25)", "top": "rgb(14, 21, 25)", "maptheme": "#0E1519", "mpanel": "rgb(22, 34, 42)"},
    "sun": {"panel": "rgb(255, 255, 255)", "bar": "rgb(255, 255, 255)", "page": "rgb(255, 255, 255)", "ink": "rgb(10, 15, 18)", "danger": "rgb(179, 18, 31)", "warn": "rgb(138, 52, 22)", "theme": "#FFFFFF",
            "band": "rgb(10, 15, 18)", "top": "rgb(10, 15, 18)", "maptheme": "#0A0F12", "mpanel": "rgb(255, 255, 255)"},
    "nv": {"panel": "rgb(10, 2, 0)", "bar": "rgb(0, 0, 0)", "page": "rgb(0, 0, 0)", "ink": "rgb(255, 42, 0)", "danger": "rgb(255, 42, 0)", "warn": "rgb(224, 90, 0)", "theme": "#000000",
           "band": "rgb(0, 0, 0)", "maptheme": "#000000", "top": "rgb(0, 0, 0)"},   # (top: v0.35.0, the strips black in Night vision)
}
PICKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
# the warning banner's color in each style (Tester fixes 1; Kyle picked it from the mockup, Dec 22): brick, Bright sun's red, and dark behind red words in Night vision
BANNER = {"day": "rgb(149, 59, 35)", "night": "rgb(149, 59, 35)", "sun": "rgb(179, 18, 31)", "nv": "rgb(18, 4, 0)"}
BANNED = [r"no[- ]?go\b", r"\bgo\b", r"\bsafe\b"]
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_styles.log'), 'w')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}")
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())

# every text element with its own words, against the first opaque background behind it: the ratio, and whether it's large type
CONTRAST = """(sel => { const ch = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const [r, g, b] = ch(c).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = ch(c); return m.length > 3 ? m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return getComputedStyle(document.documentElement).backgroundColor; };
  const out = []; for (const root of document.querySelectorAll(sel)) for (const el of [root, ...root.querySelectorAll('*')]) {
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[hidden]') || !el.getClientRects().length) continue;
    if (el.closest('.hcbody, #p-trip > :not(#hpgYour)')) continue;   // the old boxes: app.css's own colors (checked by the pixels in Night vision)
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const a = lum(cs.color), b = lum(bg(el)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), px = parseFloat(cs.fontSize), w = +cs.fontWeight;
    out.push({ el: (el.id ? '#' + el.id : '') + '.' + String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className).split(' ')[0], text: el.textContent.trim().slice(0, 24), r: +r.toFixed(2),
      large: px >= 24 || (px >= 18.66 && w >= 700), num: !!el.closest('.hval, .hnum, .hccv'), fg: cs.color, bg: bg(el) }); } return out; })"""
# icons: an svg's stroke (or fill) against the background behind it
ICONS = """(sel => { const ch = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const [r, g, b] = ch(c).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = ch(c); return m.length > 3 ? m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return getComputedStyle(document.documentElement).backgroundColor; };
  const out = []; for (const root of document.querySelectorAll(sel)) for (const s of root.querySelectorAll('svg')) {
    if (!s.getClientRects().length || s.closest('[hidden], .hcbody, #p-trip > :not(#hpgYour)')) continue; const cs = getComputedStyle(s);
    const sh = s.querySelector('path, circle, rect') || s, ss = getComputedStyle(sh), c = ss.stroke && ss.stroke !== 'none' ? ss.stroke : ss.fill; if (!/rgb/.test(c)) continue;
    const a = lum(c), b = lum(bg(s)); out.push({ el: s.parentElement.id || s.parentElement.className.baseVal || s.parentElement.className, r: +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2) }); } return out; })"""
# Night vision: every visible color of every element (text, fills, edges, icons) with blue 0, green at most 0.42 x red, luminance at most 0.25
NVCOLORS = """(sel => { const ch = c => (c.match(/[\\d.]+/g) || []).map(Number);
  const L = (r, g, b) => [r, g, b].map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  const bad = []; const test = (el, prop, c) => { if (!c || c === 'none' || !/rgb/.test(c)) return; for (const m of c.matchAll(/rgba?\\([^)]*\\)/g)) { const [r, g, b, a] = ch(m[0]); if (a === 0) continue;
      if (b > 0 || g > .42 * r + .5 || L(r, g, b) > .25) bad.push([el.id || String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className).slice(0, 20) || el.tagName, prop, m[0]]); } };
  for (const root of document.querySelectorAll(sel)) for (const el of [root, ...root.querySelectorAll('*')]) {
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[hidden]') || !el.getClientRects().length) continue;
    if (el.closest('.hcbody, #p-trip > :not(#hpgYour)')) continue;   // the old boxes: drawn through the Night vision filter (the pixels are checked)
    const text = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (text) test(el, 'color', cs.color);
    test(el, 'background', cs.backgroundColor + ' ' + cs.backgroundImage); if (parseFloat(cs.borderTopWidth) > 0) test(el, 'border', cs.borderTopColor);
    if (el instanceof SVGElement) { test(el, 'stroke', cs.stroke); test(el, 'fill', cs.fill); }
    if (cs.boxShadow !== 'none') test(el, 'shadow', cs.boxShadow); if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) test(el, 'outline', cs.outlineColor); }
  return bad.slice(0, 20); })"""
NVPIX = """(async b64 => { const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode(); const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
  const x = c.getContext('2d'); x.drawImage(img, 0, 0); const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0, worst = null, maxR = 0;
  for (let i = 0; i < d.length; i += 4) { const r = d[i], g = d[i + 1], bl = d[i + 2]; if (r > maxR) maxR = r; if (bl > 3 || g > .42 * r + 4) { n++; if (!worst) worst = [r, g, bl, (i / 4) % c.width, Math.floor(i / 4 / c.width)]; } }
  return { bad: n, worst, maxR, total: d.length / 4 }; })"""
# v0.35.0 (Kyle, 5:38 PM Dec 13, "Go with B"): in Night vision the map keeps its real colors (dimmed as in Night) and so does its color
# scale; the rule (blue 0, green at most 0.42 x red) covers every pixel outside them. ZONES: where the map shows on the screen (its box,
# when no Home or page covers it), the frame over it (each box inset by its rounded corner, so the map round a corner stays the map's),
# and the scale's colors inside the legend. NVPIXMAP: NVPIX with the map's pixels and the scale's left out, and nothing else.
# (Given the zones read just before and just after a screenshot taken while a panel moves, a pixel is the map's if either reading says so.)
ZONES = """(() => { const vis = e => e && !e.closest('[hidden]') && getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e).display !== 'none' && e.getClientRects().length;
  const box = e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e), k = Math.max(parseFloat(c.borderTopLeftRadius) || 0, parseFloat(c.borderBottomRightRadius) || 0) * .3 + 2; return [r.left + k, r.top + k, r.right - k, r.bottom - k]; };
  const covered = [...document.querySelectorAll('#home, #hpage, #hlog, #ports')].some(vis); const m = document.querySelector('#map');
  const map = covered || !vis(m) ? null : (r => [r.left, r.top, r.right, r.bottom])(m.getBoundingClientRect());
  const frames = [...document.querySelectorAll('#brandHome, #stamp, #recPill, #tipStrip, #views, #tools button, .wb, #wbShelf, #difDays, #sheet, #readout, #optPanel, #low, #toast, #navbar, body > .card, #logForm, #fbForm, .leaflet-control-container .leaflet-control')].filter(vis).map(box);
  const scale = [...document.querySelectorAll('#legend .bar, #legend .keystrip i, #legend .keystrip .kc b, #legend .lg i, #legend .lg.cur b[class*=w]')].filter(vis).map(e => (r => [r.left - 1, r.top - 1, r.right + 1, r.bottom + 1])(e.getBoundingClientRect()));
  return { map, frames, scale, w: innerWidth }; })()"""
NVPIXMAP = """(async ([b64, zs]) => { const Z = Array.isArray(zs) ? zs : [zs], z = Z[0]; const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode(); const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
  const x = c.getContext('2d'); x.drawImage(img, 0, 0); const d = x.getImageData(0, 0, c.width, c.height).data, k = img.width / z.w; let n = 0, worst = null, maxR = 0, skipped = 0, framed = 0;
  const inn = (R, px, py) => px >= R[0] && px < R[2] && py >= R[1] && py < R[3];
  for (let i = 0; i < d.length; i += 4) { const p = i / 4, px = (p % c.width) / k, py = Math.floor(p / c.width) / k;
    if (Z.some(z => z.scale.some(R => inn(R, px, py)) || (z.map && inn(z.map, px, py) && !z.frames.some(R => inn(R, px, py))))) { skipped++; continue; }
    if (Z.some(z => z.map && inn(z.map, px, py))) framed++;
    const r = d[i], g = d[i + 1], bl = d[i + 2]; if (r > maxR) maxR = r; if (bl > 3 || g > .42 * r + 4) { n++; if (!worst) worst = [r, g, bl, Math.round(px), Math.round(py)]; } }
  return { bad: n, worst, maxR, total: d.length / 4, skipped, framed }; })"""
CANVAS = """(() => { const c = document.querySelector('#homePic'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let bad = 0, blue = 0, n = 0;
  const L = (r, g, b) => [r, g, b].map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  for (let i = 0; i < d.length; i += 16) { n++; const r = d[i], g = d[i + 1], b = d[i + 2]; if (b > 0 || g > .42 * r + .5 || L(r, g, b) > .25) bad++; if (b > r + 30) blue++; }
  return { bad, blue, n, bar: document.querySelector('#picScale .hsbar').style.background, lo: document.querySelector('#picScale .hslo').textContent, hi: document.querySelector('#picScale .hshi').textContent }; })()"""
SD = "document.documentElement.dataset.sd || null"
# the search box's hint text against the box behind it (placeholders have no text node of their own)
PLACEHOLDER = """(() => { const ch = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => { const [r, g, b] = ch(c).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const i = document.querySelector('#hlogQ'), a = lum(getComputedStyle(i, '::placeholder').color), b = lum(getComputedStyle(i.closest('.hlogq')).backgroundColor);
  return { el: '#hlogQ::placeholder', text: i.placeholder, r: +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2), large: false, num: false, fg: getComputedStyle(i, '::placeholder').color, bg: getComputedStyle(i.closest('.hlogq')).backgroundColor }; })()"""
# every color an element on the page shows (text, fill, edges, outline, shadow, icon stroke and fill) must be one of the style's own
# (the --pg-* and --h* tokens as they resolve in force): nothing hard-coded dark or light that would stay put when the style changes
OWNCOLORS = """(sel => { const de = document.documentElement, rs = getComputedStyle(de), own = new Set(['rgba(0, 0, 0, 0)']);
  const probe = document.createElement('i'); document.body.appendChild(probe);
  for (const s of document.styleSheets) { let rules; try { rules = s.cssRules; } catch (e) { continue; } const walk = l => { for (const r of l) { if (r.cssRules) walk(r.cssRules); if (r.style) for (const p of r.style) if (/^--(pg|h)[-a-z0-9]*$/.test(p)) { probe.style.color = ''; probe.style.color = rs.getPropertyValue(p).trim(); if (probe.style.color) own.add(getComputedStyle(probe).color); } } }; walk(rules); }
  probe.remove();
  const bad = [], cols = c => (c.match(/rgba?\\([^)]*\\)/g) || []).filter(x => { const v = x.match(/[\\d.]+/g); return !(v.length > 3 && +v[3] === 0); }); let n = 0;   // (fully see-through: nothing shows)
  const test = (el, prop, c) => { for (const x of cols(c)) { n++; if (!own.has(x)) bad.push([el.id || String(el.className && el.className.baseVal != null ? el.className.baseVal : el.className).slice(0, 24) || el.tagName, prop, x]); } };
  for (const root of document.querySelectorAll(sel)) for (const el of [root, ...root.querySelectorAll('*')]) {
    const cs = getComputedStyle(el); if (el.tagName === 'IMG' || cs.visibility === 'hidden' || cs.display === 'none' || el.closest('[hidden]') || !el.getClientRects().length) continue;
    test(el, 'color', cs.color); test(el, 'background', cs.backgroundColor + ' ' + cs.backgroundImage);
    for (const sd of ['Top', 'Right', 'Bottom', 'Left']) if (parseFloat(cs['border' + sd + 'Width']) > 0) test(el, 'border' + sd, cs['border' + sd + 'Color']);
    if (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) test(el, 'outline', cs.outlineColor); if (cs.boxShadow !== 'none') test(el, 'shadow', cs.boxShadow);
    if (el instanceof SVGElement) { test(el, 'stroke', cs.stroke); test(el, 'fill', cs.fill); }
    for (const pe of ['::before', '::after']) { const p = getComputedStyle(el, pe); if (p.content && p.content !== 'none' && p.content !== 'normal') { test(el, pe + ' color', p.color); test(el, pe + ' background', p.backgroundColor); } } }
  return { n, bad: bad.slice(0, 20), own: [...own].length }; })"""
# the Log book page's states, by more than color: the active tab, a picked chip, an active filter, an open row; and no box whose
# state is only its color (a native checkbox or radio on the page would be one)
LOGSTATES = """(() => { const q = s => document.querySelector(s), cs = (e, p) => getComputedStyle(e, p);
  const on = q('#hlog .hlogtabs button.on'), off = q('#hlog .hlogtabs button:not(.on)');
  const mark = e => { const c = cs(e), a = cs(e, '::after'), b = cs(e, '::before'); return /underline/.test(c.textDecorationLine) || [a, b].some(x => x.content && x.content !== 'none' && x.content !== 'normal' && parseFloat(x.width) > 0); };
  const tab = { pressed: on.getAttribute('aria-pressed') === 'true', mark: mark(on) && !mark(off), shape: cs(on).clipPath !== cs(off).clipPath, deco: cs(on).textDecorationLine };
  const c = q('#hlogPanel .hlogchip[aria-pressed=true]'), u = q('#hlogPanel .hlogchip[aria-pressed=false]');
  const chip = c && u ? { pressed: true, tick: !!c.querySelector('svg') && !u.querySelector('svg'), edge: parseFloat(cs(c).borderTopWidth), edgeOff: parseFloat(cs(u).borderTopWidth), weight: +cs(c).fontWeight, weightOff: +cs(u).fontWeight } : null;
  const a = q('#hlogActive .hlogchip'); const active = a ? { x: !!a.querySelector('svg'), label: a.getAttribute('aria-label') } : null;
  const r = q('#hlogList .hlrow[aria-expanded=true]'); const row = r ? { expanded: r.getAttribute('aria-expanded'), turn: cs(r.querySelector(':scope > svg')).transform } : null;
  return { tab, chip, active, row, filt: q('#hlogFilt').innerText, boxes: document.querySelectorAll('#hlog input[type=checkbox], #hlog input[type=radio]').length }; })()"""
# The printmaker readability rules (requirement: Readability), for Day, Night and Bright sun: body text 7 to 1; rust text (the warm
# inks: terracotta and its darker and lighter rusts) 4.5 to 1, or 3 to 1 when it is large (24 px, or bold 18.66 px); plain terracotta
# (#BE5431) never for small text; any text on a rust or red fill (a banner, a badge, a picked tab) 4.5 to 1. Night vision keeps v0.34.0's rule.
def _rgb(c): return [float(v) for v in re.findall(r"[\d.]+", c or "")[:3]] or [0, 0, 0]
def warm(c): r, g, b = _rgb(c); return r > g + 40 and r > b + 40
def need(x):
    if warm(x.get("bg")): return 4.5
    if warm(x.get("fg")): return 3 if x["large"] else 4.5
    return 7
def unreadable(rows, sd):
    if sd == "nv": return [x for x in rows if x["r"] < (3 if x["large"] else 4.5)]
    return [dict(x, need=need(x)) for x in rows if x["r"] < need(x) or (x.get("fg") == "rgb(190, 84, 49)" and not x["large"] and not warm(x.get("bg")))]
def b64(png): import base64; return base64.b64encode(png).decode()
# invented catches at invented spots (made-up names and positions), one with a photo; the seed is the Log book's own store
LOGSEED = """async ([es]) => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1);
  r.onupgradeneeded = () => { const d = r.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const c = document.createElement('canvas'); c.width = 120; c.height = 90; const g = c.getContext('2d'); g.fillStyle = '#2b5d78'; g.fillRect(0, 0, 120, 90); g.fillStyle = '#c8e8ff'; g.fillRect(20, 40, 70, 14);
  const blob = await new Promise(r => c.toBlob(r, 'image/png'));
  await new Promise((res, rej) => { const tx = db.transaction(['log', 'photos'], 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.objectStore('photos').put(blob, 'p000'); tx.oncomplete = res; tx.onerror = () => rej(tx.error); });
  db.close(); return true; }"""
def catch(i, sp, day, hour, spot, photo=False, sst=64.5, bait="Sardine"):
    t = datetime.datetime(2026, 12, day, hour + 8, 10, tzinfo=UTC)   # (Pacific standard time + 8)
    return {"id": f"s{i:03d}", "v": 1, "t": t.isoformat().replace("+00:00", "Z"), "lat": spot[1] + i * 0.0001, "lon": spot[2], "src": "gps", "species": sp, "count": 1, "kept": "kept",
            "size": None, "bait": bait, "method": "Drift", "notes": "", "photo": "p000" if photo else None,
            "cond": {"live": True, "spot": {"n": spot[0], "nm": 0.3}, "depthFt": 40, "sst": {"f": sst}, "tide": {"rising": True, "since": "low", "sinceMin": 70, "ft": 1.8, "swing": 4.1, "station": "La Jolla"},
                     "sun": {"phase": "day", "txt": "2 h after sunrise"}, "moon": {"name": "Waxing gibbous", "lit": 70}}}
LSPOTS = [("Pelican Shelf", 32.861, -117.402), ("Kelp Line North", 32.792, -117.318), ("Rock Pile \U0001F41F", 32.705, -117.331)]   # (a name typed with an emoji)
CATCHES = [catch(0, "Yellowtail", 9, 7, LSPOTS[0], photo=True), catch(1, "Calico bass", 9, 9, LSPOTS[0], bait="Plastic"), catch(2, "Bonito", 3, 8, LSPOTS[1], sst=66.1, bait="Feather"),
           catch(3, "Calico bass", 3, 10, LSPOTS[1], sst=65.2), catch(4, "Sculpin", 1, 8, LSPOTS[1], sst=63.4),
           catch(5, "Bonito", 8, 8, LSPOTS[2], sst=64.9, bait="Live squid \U0001F991\U0001F7E2")]   # emoji in what the user typed: drawn in color on a phone

async def still(pg, path):   # where the map and its frame are, and the picture they belong to: a legend still being drawn moves the edge between the two
    for _ in range(20):
        z = await pg.evaluate(ZONES); shot = await pg.screenshot(path=path)
        if await pg.evaluate(ZONES) == z: break
        await pg.wait_for_timeout(250)
    return z, shot

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, alerts=NONE, vp=(390, 844), patch=None, boot=None, extra=None, at=FIX, scheme='light', wait=900, block_js=False, ready=True):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', color_scheme=scheme)
            init = "try { localStorage.setItem('sfc.test', '1');" + seed(state=state or {"port": 2}) + seed(ver="0.31.0", portSet=1) + (extra or "") + " } catch (e) {}"
            await ctx.add_init_script(init)
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(at)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) and not (block_js and r.request.url.endswith('.js') and not r.request.url.endswith('/boot.js')) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(alerts)))
            for name, pats in (("app.js", patch), ("boot.js", boot)):
                if not pats: continue
                def make(pats, name):   # (a handler of one argument: Playwright passes the request too to one that takes two)
                    async def served(route):
                        resp = await route.fetch(); body = await resp.text()
                        for pat, to in pats:
                            body, n = re.subn(pat, to, body, count=1)
                            if n != 1: errs.append(f"switch not found in {name} as served: {pat}")
                        await route.fulfill(response=resp, body=body)
                    return served
                await pg.route("**/" + name, make(pats, name))
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
            if ready and not block_js: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        async def tap(pg, sel, ms=500): await pg.click(sel); await pg.wait_for_timeout(ms)
        async def pick(pg, v): await tap(pg, '#styleBtn', 300); await tap(pg, f'#styleMenu [data-sd-pick="{v}"]', 500)
        async def contrast(pg, sel):
            rows = await pg.evaluate(CONTRAST, sel); icons = await pg.evaluate(ICONS, sel)
            return rows, icons
        async def logbook(st, due=False):   # the app with the invented catches in its store (and a backup that's due, or a recent one)
            back = "localStorage.setItem('sfc.lastBackup', String(Date.now() - " + ("40 * 86400000" if due else "3600000") + "));"
            # (v0.36.0: the Log book's slices 2 to 5 have their own switches; this checks the slice 1 states it was written for with them
            # off, and tools/test_logbook2.py checks the new views in every style, Night vision included)
            ctx, pg, errs = await page(state={"port": 2, **st}, extra=back, patch=[(r"(pages:\s*\{[^}]*?" + k + r":\s*)(?:true|!0)", r"\1false") for k in ("logDetail", "logIO", "logPatterns", "logSpots")])
            await pg.evaluate(LOGSEED, [CATCHES]); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(900)
            return ctx, pg, errs

        # ---- 1. the setting -> the style: one rule for the whole app (the map's Screen setting)
        ctx, pg, errs = await page()
        seen = {}
        for scr, red in (("day", False), ("sun", False), ("night", False), ("night", True), ("day", True), ("sun", True)):
            seen[f"{scr}{'+red' if red else ''}"] = await pg.evaluate(f"(() => {{ sfcT.S.screen = '{scr}'; sfcT.S.nightRed = {str(red).lower()}; sfcT.screenApply(); return document.documentElement.dataset.sd; }})()")
        check("day_is_day_sun_is_bright_sun_night_is_night_night_with_red_is_night_vision_red_only_matters_at_night",
              seen == {"day": "day", "sun": "sun", "night": "night", "night+red": "nv", "day+red": "day", "sun+red": "sun"}, seen)
        for bad in ("purple", None, 7):
            r = await pg.evaluate(f"(() => {{ sfcT.S.screen = {json.dumps(bad)}; sfcT.S.nightRed = false; sfcT.screenApply(); return [document.documentElement.dataset.sd, sfcT.screenNow()]; }})()")
            check(f"a_stored_screen_value_that_no_longer_exists_{bad}_is_auto", r == ["day", "auto"], r)
        check("no_page_errors_mapping", not errs, errs); await ctx.close()

        # ---- 2. Auto: the map's own rule (after civil dusk at the map's center), pinned before and after sunset; boot.js agrees
        for at, name, red, want in ((FIX, "noon", False, "day"), (BEFORE, "before_sunset", False, "day"), (AFTER, "after_dusk", False, "night"), (AFTER, "after_dusk_red_at_night", True, "nv")):
            ctx, pg, errs = await page(state={"port": 2, "screen": "auto", "nightRed": red}, at=at)
            r = await pg.evaluate(f"[{SD}, sfcT.screenNow(), document.documentElement.classList.contains('night'), document.documentElement.classList.contains('red')]")
            check(f"auto_{name}_is_{want}_and_the_map_agrees", r[0] == want and r[1] == ("autonight" if want in ("night", "nv") else "auto") and r[2] == (want != "day") and r[3] == (want == "nv"), r)
            rec = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.sd'))")
            check(f"auto_{name}_stores_the_style_now_and_when_it_flips_next", bool(rec) and rec["s"][0] == want and len(rec["t"]) >= 2 and rec["t"][0] > at.timestamp() * 1000
                  and rec["s"][1] == ("day" if want != "day" else ("nv" if red else "night")), rec)
            check(f"no_page_errors_auto_{name}", not errs, errs); await ctx.close()
        # Auto by day ignores the phone's dark mode (CFG.stylesAutoDay 'day'); 'phone' would follow it: one constant, both values tested
        # Kyle, Dec 12: "Light by day, always". Auto by day is Day on Home, a page and the map's panels, even on a phone in dark mode;
        # after dark Night on all three; Day, Bright sun and Night chosen by hand are as before. CFG.stylesAutoDay is the one constant.
        LOOK = """(() => { const p = document.createElement('i'); p.style.background = 'var(--panel)'; document.body.appendChild(p); const panel = getComputedStyle(p).backgroundColor; p.remove();
          const r = document.documentElement; return { sd: r.dataset.sd || null, cls: ['day', 'sun', 'night'].filter(c => r.classList.contains(c)), panel,
            page: document.querySelector('#hpage') && !document.querySelector('#hpage').hidden ? getComputedStyle(document.querySelector('#hpage')).backgroundColor : null }; })()"""
        for at, name, st, want in ((FIX, "auto_by_day", {"screen": "auto"}, ("day", ["day"], TOK["day"]["mpanel"])), (AFTER, "auto_after_dark", {"screen": "auto"}, ("night", ["night"], TOK["night"]["mpanel"])),
                                   (FIX, "night_picked_by_hand", {"screen": "night"}, ("night", ["night"], TOK["night"]["mpanel"])), (FIX, "day_picked_by_hand", {"screen": "day"}, ("day", ["day"], TOK["day"]["mpanel"])),
                                   (FIX, "bright_sun_picked_by_hand", {"screen": "sun"}, ("sun", ["sun"], TOK["sun"]["mpanel"]))):
            ctx, pg, errs = await page(state={"port": 2, **st}, scheme='dark', at=at)
            h = await pg.evaluate(LOOK); await tap(pg, '#tiles [data-go=plan]', 700); pl = await pg.evaluate(LOOK)
            await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(500); mp = await pg.evaluate(LOOK)
            check(f"phone_in_dark_mode_{name}: home_the_page_and_the_maps_panels_agree", (h["sd"], h["cls"], h["panel"]) == want and pl["sd"] == want[0] and pl["page"] == TOK[want[0]]["page"]
                  and (mp["sd"], mp["cls"], mp["panel"]) == want and not errs, {"home": h, "page": pl, "map": mp, "errs": errs})
            await ctx.close()
        ctx, pg, errs = await page(state={"port": 2, "screen": "auto"}, scheme='dark', patch=[AUTO_PHONE])
        r = await pg.evaluate(LOOK)
        check("with_stylesAutoDay_phone_auto_by_day_follows_the_phones_dark_mode_on_home_and_the_map", r["sd"] == "night" and r["cls"] == [] and r["panel"] == TOK["night"]["mpanel"] and not errs, [r, errs]); await ctx.close()
        ctx, pg, errs = await page(state={"port": 2, "screen": "auto", "nightRed": True})
        await pg.evaluate("document.querySelector('#screenMode [data-screen=auto]').click()"); await pg.wait_for_timeout(300)
        t = await pg.evaluate("document.querySelector('#toast').textContent")
        check("the_settings_toast_says_what_auto_does_day_until_dark_then_night_vision", "Day until dark, then Night vision" in t and "phone" not in t, t); await ctx.close()

        # ---- 3. first paint: only boot.js runs (every other script blocked); it reads what the app stored, with Night when there's nothing
        rec = {"s": ["day", "night", "day", "night"], "t": [int(BEFORE.timestamp() * 1000) + 40 * 60000, int(BEFORE.timestamp() * 1000) + 15 * 3600000, int(BEFORE.timestamp() * 1000) + 25 * 3600000]}
        for at, name, store, want in ((BEFORE, "before_the_flip", seed(sd=rec), "day"), (AFTER, "after_the_flip", seed(sd=rec), "night"),
                                      (FIX, "values_missing", "", "night"), (FIX, "values_unreadable", "localStorage.setItem('sfc.sd', '{oops');", "night"),
                                      (FIX, "a_style_that_no_longer_exists", seed(sd={"s": ["purple"], "t": []}), "night"),
                                      (FIX, "storage_blocked", "Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked'); } });", "night"),
                                      (FIX, "bright_sun_stored", seed(sd={"s": ["sun"], "t": []}), "sun"), (FIX, "night_vision_stored", seed(sd={"s": ["nv"], "t": []}), "nv")):
            ctx, pg, errs = await page(extra=store, at=at, block_js=True, wait=400)
            r = await pg.evaluate(f"[{SD}, getComputedStyle(document.documentElement).backgroundColor, !document.querySelector('#home').hidden, document.querySelector('meta[name=theme-color]').content]")
            check(f"first_paint_{name}_is_{want}_before_any_other_script", r == [want, TOK[want]["page"], True, TOK[want]["theme"]], r)
            await ctx.close()
        # blocked storage with the whole app: the setting falls back to Auto (Day at noon)
        ctx, pg, errs = await page(extra="Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked'); } });")
        r = await pg.evaluate(f"[{SD}, document.querySelector('#styleBtn').getAttribute('aria-label')]")
        check("blocked_storage_the_app_falls_back_to_auto", r[0] == "day" and r[1].startswith("Screen style: Auto") and not errs, [r, errs]); await ctx.close()

        # ---- 4. the quick switch on Home: a 44 px button between the name and the harbor button; five rows; one more tap picks; never cycles
        ctx, pg, errs = await page(alerts=GALE)
        q = await pg.evaluate("""(() => { const b = document.querySelector('#styleBtn'), n = document.querySelector('.hname'), p = document.querySelector('#portBtn'), r = b.getBoundingClientRect();
          return { tag: b.tagName, type: b.type, name: b.getAttribute('aria-label'), w: Math.round(r.width), h: Math.round(r.height), between: n.getBoundingClientRect().right <= r.left && r.right <= p.getBoundingClientRect().left,
            order: [...document.querySelector('.hhead').children].map(e => e.id || e.className), exp: b.getAttribute('aria-expanded') }; })()""")
        check("the_quick_switch_is_a_44_px_button_with_a_name_between_the_name_and_the_harbor_button", q["tag"] == "BUTTON" and q["w"] >= 44 and q["h"] >= 44 and q["between"]
              and q["order"] == ["hname", "styleBtn", "portBtn"] and re.match(r"^Screen style: Auto, Day now\b", q["name"] or "") and q["exp"] == "false", q)
        await tap(pg, '#styleBtn', 400)
        m = await pg.evaluate("""(() => { const m = document.querySelector('#styleMenu'); return { shown: !m.hidden, exp: document.querySelector('#styleBtn').getAttribute('aria-expanded'),
          rows: [...m.querySelectorAll('button[data-sd-pick]')].map(b => [b.dataset.sdPick, b.querySelector('b').textContent, b.getAttribute('aria-pressed'), b.tagName, Math.round(b.getBoundingClientRect().height),
            getComputedStyle(b.querySelector('.hsmok')).visibility === 'visible']), text: m.innerText, sd: document.documentElement.dataset.sd }; })()""")
        check("one_tap_opens_a_menu_of_five_buttons_auto_day_bright_sun_night_night_vision_and_changes_nothing",
              m["shown"] and m["exp"] == "true" and [r[1] for r in m["rows"]] == ["Auto", "Day", "Bright sun", "Night", "Night vision"] and all(r[3] == "BUTTON" and r[4] >= 44 for r in m["rows"]) and m["sd"] == "day", m)
        check("the_row_in_force_is_marked_with_a_check_and_aria_pressed_not_by_color_alone", [r[2] for r in m["rows"]] == ["true", "false", "false", "false", "false"] and [r[5] for r in m["rows"]] == [True, False, False, False, False], m["rows"])
        check("the_auto_row_says_what_auto_means_now", "Day now, Night after dark" in m["text"], m["text"])
        check("the_menu_never_says_go_no_go_or_safe", not any(re.search(w, m["text"], re.I) for w in BANNED), m["text"])
        await pg.screenshot(path=f"{OUT}/menu-day.png")
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200)
        r = await pg.evaluate("[document.querySelector('#styleMenu').hidden, document.activeElement && document.activeElement.id, document.documentElement.dataset.sd]")
        check("escape_closes_the_menu_and_focus_goes_back_to_the_button_nothing_changed", r == [True, "styleBtn", "day"], r)
        await tap(pg, '#styleBtn', 200); await tap(pg, '#styleBtn', 200)
        check("tapping_the_button_again_closes_it_it_never_cycles_styles", await pg.evaluate(f"[document.querySelector('#styleMenu').hidden, {SD}]") == [True, "day"])
        # picking Night vision from Home: the one setting changes, so the map changes too, and it is remembered
        await tap(pg, '#mapTile', 600); await pg.screenshot(path=f"{OUT}/map-before-nv.png")
        mapBefore = await pg.evaluate("[document.documentElement.className, getComputedStyle(document.querySelector('#brandHome')).backgroundColor]")
        await tap(pg, '#brandHome', 500)
        await pick(pg, 'nv')
        r = await pg.evaluate(f"[{SD}, sfcT.S.screen, sfcT.S.nightRed, JSON.parse(localStorage.getItem('sfc.state')).screen, JSON.parse(localStorage.getItem('sfc.state')).nightRed, document.querySelector('#styleMenu').hidden, document.activeElement.id, document.querySelector('#styleBtn').getAttribute('aria-label')]")
        check("night_vision_from_home_sets_the_one_setting_night_with_red_at_night_and_its_remembered", r[:7] == ["nv", "night", True, "night", True, True, "styleBtn"] and r[7].startswith("Screen style: Night vision"), r)
        await pg.screenshot(path=f"{OUT}/home-nv-picked.png")
        await tap(pg, '#mapTile', 600)
        mapAfter = await pg.evaluate("[document.documentElement.className, getComputedStyle(document.querySelector('#nightRed')).display, !!document.querySelector('#screenMode [data-screen=night].on'), document.querySelector('#lRed').checked]")
        check("the_map_changed_too_night_and_red_at_night_with_settings_showing_it_its_frame_red_not_a_red_sheet", "night" in mapAfter[0].split() and "red" in mapAfter[0].split() and mapAfter[1] == "none" and mapAfter[2] and mapAfter[3], {"before": mapBefore, "after": mapAfter})   # (v0.35.0: Kyle 5:38 PM Dec 13, "Go with B")
        await pg.screenshot(path=f"{OUT}/map-after-nv.png")
        # and the other way: Settings > Screen changes Home
        await pg.evaluate("document.querySelector('#screenMode [data-screen=sun]').click()"); await pg.wait_for_timeout(300)
        await tap(pg, '#brandHome', 500)
        r = await pg.evaluate(f"[{SD}, getComputedStyle(document.querySelector('#home')).backgroundColor, document.querySelector('#styleBtn').getAttribute('aria-label')]")
        check("a_change_in_settings_screen_changes_home_without_a_reload", r[0] == "sun" and r[1] == TOK["sun"]["page"] and r[2].startswith("Screen style: Bright sun"), r)
        await pg.evaluate("document.querySelector('#screenMode [data-screen=night]').click()"); await pg.wait_for_timeout(200)
        await pg.evaluate("(() => { const c = document.querySelector('#lRed'); c.checked = true; c.dispatchEvent(new Event('change')); })()"); await pg.wait_for_timeout(300)
        await tap(pg, '#styleBtn', 300)
        r = await pg.evaluate("[document.documentElement.dataset.sd, [...document.querySelectorAll('#styleMenu [aria-pressed=true]')].map(b => b.dataset.sdPick)]")
        check("red_at_night_ticked_in_settings_shows_night_vision_in_force_in_the_menu", r == ["nv", ["nv"]], r)
        await tap(pg, '#styleMenu [data-sd-pick="auto"]', 400)
        r = await pg.evaluate("[sfcT.S.screen, sfcT.S.nightRed, document.documentElement.dataset.sd, !!document.querySelector('#screenMode [data-screen=auto].on')]")
        check("auto_from_the_menu_leaves_red_at_night_alone_and_settings_shows_auto", r == ["auto", True, "day", True], r)
        await tap(pg, '#styleBtn', 300)
        txt = await pg.evaluate("document.querySelector('#styleMenu [data-sd-pick=auto]').innerText")
        check("with_red_at_night_on_the_auto_row_says_night_vision_after_dark", "Night vision after dark" in txt, txt)
        await pg.keyboard.press("Escape")
        check("no_page_errors_switch", not errs, errs); await ctx.close()

        # ---- 5. each style: Home, the Plan page, the Trip plan page, the bar, the harbor picker and the menu; contrast measured in the browser
        lowest = {}
        for sd, st in PICKS.items():
            ctx, pg, errs = await page(state={"port": 2, **st}, alerts=GALE)
            look = await pg.evaluate("""(() => { const g = e => getComputedStyle(document.querySelector(e)); return { sd: document.documentElement.dataset.sd, home: g('#home').backgroundColor, root: g('html').backgroundColor,
              ink: g('.hname .hfull b').color, chip: g('#warnChip .ht > .warning').backgroundColor, bar: g('#hbar').backgroundColor, theme: document.querySelector('meta[name=theme-color]').content,
              band: getComputedStyle(document.querySelector('#home'), '::before').backgroundColor }; })()""")
            check(f"{sd}: home_and_the_bottom_inset_take_the_page_color", look["sd"] == sd and look["home"] == TOK[sd]["page"] and look["root"] == TOK[sd]["page"] and look["bar"] == TOK[sd]["bar"] and look["ink"] == TOK[sd]["ink"]
                  and look["chip"] == BANNER[sd] and look["theme"] == TOK[sd]["theme"], look)
            check(f"{sd}: the_strip_behind_the_iphone_clock_stays_dark", look["band"] == TOK[sd]["band"] and sum(_rgb(look["band"])) <= 90, look["band"])
            rows, icons = await contrast(pg, '#home, #hbar')
            await pg.screenshot(path=f"{OUT}/home-{sd}.png")
            await tap(pg, '#styleBtn', 300); r2, i2 = await contrast(pg, '#styleMenu'); rows += r2; icons += i2
            await pg.screenshot(path=f"{OUT}/menu-{sd}.png"); await pg.keyboard.press("Escape")
            await tap(pg, '#portBtn', 500); r3, i3 = await contrast(pg, '#ports'); rows += r3; icons += i3
            pk = await pg.evaluate("getComputedStyle(document.querySelector('#ports')).backgroundColor"); await pg.screenshot(path=f"{OUT}/ports-{sd}.png"); await tap(pg, '#portsClose', 300)
            await tap(pg, '#tiles [data-go=plan]', 900); r4, i4 = await contrast(pg, '#hpage, #hbar'); rows += r4; icons += i4
            pl = await pg.evaluate("[getComputedStyle(document.querySelector('#hpage')).backgroundColor, getComputedStyle(document.documentElement).backgroundColor, document.querySelector('meta[name=theme-color]').content]")
            await pg.screenshot(path=f"{OUT}/plan-{sd}.png")
            # Kyle saw navy strips on the Plan page: the hourly re-apply, or coming back to the app, must keep the page's color there
            await pg.evaluate("sfcT.screenApply(); document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(200)
            again = await pg.evaluate("[getComputedStyle(document.documentElement).backgroundColor, document.querySelector('meta[name=theme-color]').content]")
            check(f"{sd}: on_the_plan_page_a_re_apply_keeps_the_theme_color_and_strips_the_pages_never_navy", again == [TOK[sd]["bar"], TOK[sd]["theme"]], again)
            await tap(pg, '#hpage [data-pt=trip]', 700); r5, i5 = await contrast(pg, '#hpage, #hbar'); rows += r5; icons += i5
            await pg.screenshot(path=f"{OUT}/trip-{sd}.png")
            await plan_form(pg)   # Stay in the bay is in the Boat and return row
            # the old form controls: unticked an empty outline, ticked filled with a tick; a picked chip has a tick: never color or fill alone
            boxes = await pg.evaluate("""(() => { const bs = [...document.querySelectorAll('#p-trip input[type=checkbox]')].filter(b => b.getClientRects().length).slice(0, 2); if (bs.length < 2) return null;
              bs[0].checked = false; bs[1].checked = true;
              const look = b => { const c = getComputedStyle(b), a = getComputedStyle(b, '::after'); return { bg: c.backgroundColor, edge: c.borderTopColor, tick: a.content !== 'none' && a.content !== 'normal', tickW: a.borderRightWidth }; };
              const chip = document.querySelector('#p-trip .plandays button.on'); return { off: look(bs[0]), on: look(bs[1]), chip: chip ? getComputedStyle(chip, '::before').content : null, ids: bs.map(b => b.id) }; })()""")
            check(f"{sd}: a_ticked_box_is_filled_and_has_a_tick_an_unticked_one_is_an_empty_outline_and_a_picked_day_has_a_tick", bool(boxes) and not boxes["off"]["tick"] and boxes["on"]["tick"]
                  and boxes["on"]["tickW"] == "3px" and boxes["off"]["bg"] != boxes["on"]["bg"] and boxes["off"]["bg"] == TOK[sd]["panel"] and "✓" in (boxes["chip"] or ""), boxes)
            if sd in ("nv", "night", "sun"):   # and what it looks like on the screen: the middle of the empty box is the panel's dark (or white), the ticked one is not
                mids = []
                for i in boxes["ids"]:
                    # The larger cruising controls move these checkboxes below the fold.
                    await pg.locator(f"#{i}").evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                    await pg.wait_for_timeout(90)
                    png = await pg.locator(f"#{i}").screenshot(); import base64
                    mids.append(await pg.evaluate("""(async b64 => { const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode(); const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
                      const x = c.getContext('2d'); x.drawImage(img, 0, 0); return [...x.getImageData(Math.floor(img.width * .3), Math.floor(img.height * .3), 1, 1).data].slice(0, 3); })""", base64.b64encode(png).decode()))
                await pg.locator(f"#{boxes['ids'][0]}").screenshot(path=f"{OUT}/box-off-{sd}.png"); await pg.locator(f"#{boxes['ids'][1]}").screenshot(path=f"{OUT}/box-on-{sd}.png")
                empty_ok = sum(mids[0]) < 120 if sd != "sun" else min(mids[0]) > 230
                check(f"{sd}: on_screen_the_empty_box_is_empty_and_the_ticked_one_is_not", empty_ok and abs(sum(mids[0]) - sum(mids[1])) > 120, mids)
            await tap(pg, '#hbar [data-bar=map]', 700)
            mp = await pg.evaluate("[getComputedStyle(document.documentElement).backgroundColor, document.querySelector('meta[name=theme-color]').content, getComputedStyle(document.querySelector('#brandHome')).backgroundColor]")
            # the theme color (the status bar) is the map's top bar's: indigo ink in the printmaker looks, black in Night vision as before; the strip under the map is no
            # longer the top bar's navy (Kyle, Dec 13: a navy band under the map): it is the style's page color (section 12 has every place)
            check(f"{sd}: on_the_map_the_theme_color_is_the_maps_own_as_before_and_the_strip_under_it_the_styles_page_color", mp[0] == TOK[sd]["page"] and mp[1] == TOK[sd]["maptheme"] and mp[2] == TOK[sd]["top"], mp)
            check(f"{sd}: the_picker_and_the_plan_and_trip_pages_take_the_style", pk == TOK[sd]["page"] and pl == [TOK[sd]["page"], TOK[sd]["bar"], TOK[sd]["theme"]], [pk, pl])
            low = unreadable(rows, sd)
            check(f"{sd}: every_text_is_4_5_to_1_large_type_3_to_1" if sd == "nv" else f"{sd}: body_text_is_7_to_1_rust_text_4_5_to_1_or_3_to_1_large_text_on_a_banner_4_5_to_1", rows and not low, low[:8])
            check(f"{sd}: icons_are_3_to_1", icons and not [x for x in icons if x["r"] < 3], [x for x in icons if x["r"] < 3][:8])
            if sd == "sun":
                nums = [x for x in rows if x["num"]]
                check("sun: the_main_numbers_are_7_to_1", nums and all(x["r"] >= 7 for x in nums), [x for x in nums if x["r"] < 7][:8])
            mn = min(rows, key=lambda x: x["r"]); lowest[sd] = mn; say(f"LOWEST {sd}: {mn}")
            check(f"no_page_errors_{sd}", not errs, errs); await ctx.close()

        # ---- 6. Night vision: no white, no blue, no green light anywhere on Home, the pages, the bar, the picker and the menu
        ctx, pg, errs = await page(state={"port": 2, **PICKS["nv"]}, alerts=GALE)
        async def pixels(name):
            png = await pg.screenshot(path=f"{OUT}/nvpix-{name}.png"); import base64
            return await pg.evaluate(NVPIX, base64.b64encode(png).decode())
        bad = await pg.evaluate(NVCOLORS, '#home, #hbar'); px = await pixels("home")
        cv = await pg.evaluate(CANVAS)
        check("nv: every_computed_color_on_home_and_the_bar_is_red_or_amber_under_the_cap", not bad, bad)
        check("nv: no_pixel_on_home_has_blue_or_green_light", px["bad"] == 0, px)
        check("nv: the_red_overlay_is_not_over_home", await pg.evaluate("getComputedStyle(document.querySelector('#nightRed')).display") == "none")
        check("nv: the_temperature_picture_has_no_blue_or_green_light_and_its_scale_shows_the_red_to_amber_ramp", cv["bad"] == 0 and cv["n"] > 1000
              and "rgb(42, 0, 0)" in cv["bar"] and "rgb(180, 50, 0)" in cv["bar"] and cv["lo"].endswith("°F") and cv["hi"].endswith("°F"), cv)
        await tap(pg, '#styleBtn', 300); bad = await pg.evaluate(NVCOLORS, '#styleMenu'); px = await pixels("menu"); await pg.keyboard.press("Escape")
        check("nv: the_menu_is_red_and_amber_only", not bad and px["bad"] == 0, [bad, px])
        await tap(pg, '#portBtn', 500); bad = await pg.evaluate(NVCOLORS, '#ports'); px = await pixels("ports"); await tap(pg, '#portsClose', 300)
        check("nv: the_harbor_picker_is_red_and_amber_only", not bad and px["bad"] == 0, [bad, px])
        await tap(pg, '#tiles [data-go=plan]', 900)
        bad = await pg.evaluate(NVCOLORS, '#hpage, #hbar'); px = await pixels("plan")
        check("nv: the_plan_page_is_red_and_amber_only_and_no_overlay", not bad and px["bad"] == 0 and await pg.evaluate("getComputedStyle(document.querySelector('#nightRed')).display") == "none", [bad, px])
        for k in ("now", "wind", "tides", "chart"):   # the old boxes inside the cards: drawn through the Night vision filter
            await pg.evaluate(f"sfcT.pages.toggle('{k}', true)")
        await pg.wait_for_timeout(400)
        filt = await pg.evaluate("getComputedStyle(document.querySelector('#hpage .hcbody')).filter")
        px = await pixels("plan-open")
        check("nv: the_old_boxes_in_open_cards_go_through_the_red_filter_and_show_no_blue_or_green", "url" in filt and px["bad"] == 0, [filt, px])
        await tap(pg, '#hpage [data-pt=trip]', 700); px = await pixels("trip")
        check("nv: the_trip_plan_page_shows_no_blue_or_green", px["bad"] == 0, px)
        # a group's or a friend's chat (#crewCard, v0.32 Friends) opened from a page or Home: it shows over the map's sheet, so the map's
        # red overlay and theme color are the ones in force there, never Home's (the card is drawn in app.css's colors)
        for frm in ("plan", "home"):
            if frm == "home": await tap(pg, '#hbar [data-bar=home]', 600)
            await pg.evaluate("(() => { const c = document.querySelector('#crewCard'); c.innerHTML = '<p>test</p>'; c.hidden = false; })()"); await pg.wait_for_timeout(600)
            r = await pg.evaluate("[document.body.dataset.sec, getComputedStyle(document.querySelector('#nightRed')).display, document.querySelector('meta[name=theme-color]').content, document.querySelector('#home').hidden, !document.querySelector('#hpage') || document.querySelector('#hpage').hidden, getComputedStyle(document.querySelector('#crewCard')).filter]")
            if frm == "home":   # Home steps aside to Groups on the map: the map's overlay and theme color
                check("nv: a_chat_card_opened_from_home_shows_on_the_map_through_the_red_filter_with_the_maps_theme_color", r[:5] == ["groups", "none", "#000000", True, True] and "url" in r[5], r)   # (v0.35.0, B: no red sheet; the card is red by the filter)
            else:   # cards show over a page by design: the page stays, no overlay, and the card goes through the red filter
                px = await pixels("card-over-plan")
                check("nv: a_chat_card_opened_over_a_page_goes_through_the_red_filter_no_overlay_no_blue_or_green", r[0] == "plan" and r[1] == "none" and r[2] == "#000000" and "url" in r[5] and px["bad"] == 0, [r, px])
            await pg.evaluate("document.querySelector('#crewCard').hidden = true"); await pg.wait_for_timeout(300)
        await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(700)
        # v0.35.0 (Kyle, 5:38 PM Dec 13: "Go with B"): on the map no red sheet; the map dimmed exactly as in Night; the frame red by the filter;
        # the strips black; every pixel outside the map and its color scale red and amber only
        await pg.evaluate("sfcT.S.mode = 'temps'; sfcT.S.ov = 'temp'; sfcT.S.breaks = true; sfcT.S.cur = 'now'; sfcT.home.go('map')"); await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1500)
        mp = await pg.evaluate("""[getComputedStyle(document.querySelector('#nightRed')).display, +getComputedStyle(document.querySelector('#nightDim')).opacity, getComputedStyle(document.querySelector('#brandHome')).backgroundColor,
          getComputedStyle(document.documentElement).backgroundColor, ['#top', '#modes', '#tools', '#legend', '#sheet'].map(s => getComputedStyle(document.querySelector(s)).filter)]""")
        # (B, 5:38 PM Dec 13: the map's real colors with the dimming; Kyle's 10:04 PM "1. Yes" took the dimming from Night only, so Night vision keeps .45)
        check("nv: on_the_map_no_red_sheet_the_map_dimmed_the_top_bar_and_the_strip_black", mp[0] == "none" and abs(mp[1] - .45) < .01 and mp[2] == "rgb(0, 0, 0)" and mp[3] == "rgb(0, 0, 0)"
              and all("url" in f for f in mp[4][:3] + mp[4][4:]), mp)
        cp = await pg.evaluate("(e => [!e.hidden && e.getClientRects().length > 0, getComputedStyle(e).filter])(document.querySelector('#lowLeft'))")
        check("nv: the_temps_and_currents_buttons_floating_on_the_map_are_red_by_the_filter", cp[0] and "url" in cp[1], cp)   # (a floating button: frame, not map)
        z, shot = await still(pg, f"{OUT}/nvpix-map-temps.png"); px = await pg.evaluate(NVPIXMAP, [b64(shot), z])
        check("nv: on_the_map_every_pixel_outside_the_map_and_its_scale_is_red_or_amber_only", z["map"] and len(z["frames"]) >= 5 and px["bad"] == 0 and px["framed"] > 20000, [px, len(z["frames"])])
        for vw, js in (("water_color", "sfcT.S.mode = 'temps'; sfcT.S.ov = 'chl'"), ("bottom", "sfcT.S.mode = 'gray'")):   # and the other two views, their legends too
            await pg.evaluate(js + "; sfcT.home.go('map')"); md = await pg.evaluate("sfcT.S.mode")
            await pg.evaluate(f"document.querySelector('{'#btnTemps[aria-pressed=false]' if md == 'temps' else f'#modes [data-mode={md}]'}')?.click()"); await pg.wait_for_timeout(1500)
            z, shot = await still(pg, f"{OUT}/nvpix-map-{vw}.png"); px = await pg.evaluate(NVPIXMAP, [b64(shot), z])
            check(f"nv: {vw}: on_the_map_every_pixel_outside_the_map_and_its_scale_is_red_or_amber_only", z["map"] and len(z["frames"]) >= 5 and px["bad"] == 0 and px["framed"] > 20000, [px, len(z["frames"])])
        check("no_page_errors_nv", not errs, errs); await ctx.close()

        # ---- 7. the picture stays truthful: the data colors and the °F scale in Day, Bright sun and Night
        for sd in ("day", "sun", "night"):
            ctx, pg, errs = await page(state={"port": 2, **PICKS[sd]})
            cv = await pg.evaluate(CANVAS); sst = await pg.evaluate("(() => { const l = sfcT.home ? null : null; return null; })()")
            check(f"{sd}: the_picture_keeps_the_data_colors_and_its_scale_in_degrees_f", cv["blue"] > 0 and "rgb(42, 0, 0)" not in cv["bar"] and cv["bar"].count("rgb(") == 9 and cv["lo"].endswith("°F"), cv)
            await ctx.close()

        # ---- 8. warnings and flags never by color alone: the warning banner's words, a square for old temps (a dot when fresh)
        for sd in PICKS:
            ctx, pg, errs = await page(state={"port": 2, **PICKS[sd]}, alerts=GALE)
            w = await pg.evaluate("""(() => { const c = document.querySelector('#warnChip'), a = document.querySelector('#ageChip'), i = a.querySelector('i');
              return { words: c.innerText.trim(), old: a.classList.contains('old'), mark: getComputedStyle(i).borderRadius, markShown: i.getBoundingClientRect().width > 0 }; })()""")
            check(f"{sd}: the_warning_banner_has_words_and_old_temps_a_square_mark", w["words"].startswith("Offshore: Gale Warning\n") and w["old"] and w["mark"] == "0px" and w["markShown"], w)
            fresh = await pg.evaluate("(() => { const a = document.querySelector('#ageChip'); a.classList.remove('old'); const r = getComputedStyle(a.querySelector('i')).borderRadius; a.classList.add('old'); return r; })()")
            check(f"{sd}: fresh_temps_have_a_round_dot_so_old_and_fresh_differ_by_shape", fresh == "50%", fresh)
            await ctx.close()

        # ---- 9. small screens and large text; focus rings that the cut corners don't hide
        ctx, pg, errs = await page(state={"port": 2, **PICKS["sun"]}, vp=(320, 640))
        m = await pg.evaluate("""(() => { const r = s => document.querySelector(s).getBoundingClientRect(); const h = document.querySelector('#home');
          return { sw: h.scrollWidth, cw: h.clientWidth, style: [Math.round(r('#styleBtn').width), Math.round(r('#styleBtn').height)], port: Math.round(r('#portBtn').width), right: Math.round(r('#portBtn').right), vw: innerWidth }; })()""")
        check("320px_bright_sun: nothing_runs_off_the_side_and_both_buttons_keep_44_px", m["sw"] <= m["cw"] and m["style"][0] >= 44 and m["style"][1] >= 44 and m["port"] >= 44 and m["right"] <= m["vw"], m)
        await pg.screenshot(path=f"{OUT}/home-sun-320.png")
        await tap(pg, '#styleBtn', 300)
        mm = await pg.evaluate("(() => { const r = document.querySelector('#styleMenu').getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), innerWidth, [...document.querySelectorAll('#styleMenu button')].every(b => b.scrollWidth <= b.clientWidth + 1)]; })()")
        check("320px: the_menu_fits_the_screen_and_no_row_is_cut", mm[0] >= 0 and mm[1] <= mm[2] and mm[3], mm)
        await pg.screenshot(path=f"{OUT}/menu-sun-320.png")
        await ctx.close()
        ctx, pg, errs = await page(state={"port": 2, **PICKS["day"]}, vp=(312, 675))   # large text: Safari's 125% text size lays the page out 312 px wide
        m = await pg.evaluate("(() => { const h = document.querySelector('#home'), r = s => document.querySelector(s).getBoundingClientRect(); return { sw: h.scrollWidth, cw: h.clientWidth, style: Math.round(r('#styleBtn').right), vw: innerWidth }; })()")
        await tap(pg, '#styleBtn', 300)
        mm = await pg.evaluate("(() => { const r = document.querySelector('#styleMenu').getBoundingClientRect(); return [Math.round(r.right), innerWidth, [...document.querySelectorAll('#styleMenu button')].every(b => b.scrollWidth <= b.clientWidth + 1)]; })()")
        check("large_text: home_and_the_menu_still_fit_with_nothing_cut", m["sw"] <= m["cw"] and mm[2], [m, mm])
        await pg.screenshot(path=f"{OUT}/menu-large-text.png"); await ctx.close()
        for sd in PICKS:
            ctx, pg, errs = await page(state={"port": 2, **PICKS[sd]})
            await pg.focus('#portBtn'); await pg.keyboard.press('Shift+Tab'); await pg.wait_for_timeout(100)   # the keyboard's way in: :focus-visible
            fs = await pg.evaluate("""(() => { const b = document.activeElement, cs = getComputedStyle(b), f = getComputedStyle(document.documentElement).getPropertyValue('--hfocus').trim();
              const probe = document.createElement('i'); probe.style.color = f; document.body.appendChild(probe); const fc = getComputedStyle(probe).color; probe.remove();
              return [b.id, cs.backgroundColor === fc ? 'edge' : cs.outlineStyle, cs.backgroundColor === fc ? cs.paddingTop : cs.outlineWidth, fc]; })()""")
            await pg.focus('#tiles [data-go=plan]'); await pg.keyboard.press('Tab'); await pg.keyboard.press('Shift+Tab'); await pg.wait_for_timeout(100)
            ft = await pg.evaluate("""(() => { const b = document.activeElement, cs = getComputedStyle(b), f = getComputedStyle(document.documentElement).getPropertyValue('--hfocus').trim();
              const probe = document.createElement('i'); probe.style.color = f; document.body.appendChild(probe); const fc = getComputedStyle(probe).color; probe.remove();
              return [b.dataset.go, cs.backgroundColor, parseFloat(cs.paddingTop), fc]; })()""")
            check(f"{sd}: the_quick_switch_has_a_visible_focus_ring", fs[0] == "styleBtn" and fs[1] != "none" and float(fs[2].rstrip("px")) >= 2, fs)
            check(f"{sd}: a_tiles_focus_ring_follows_its_cut_corners_the_whole_edge_in_the_focus_color", ft[0] == "plan" and ft[1] == ft[3] and ft[2] >= 3, ft)
            if sd == "day": await pg.screenshot(path=f"{OUT}/home-day-focus.png")
            await ctx.close()

        # ---- 10. the feature's own switch: off is v0.31.0 (no style on the root, no quick switch, Home's own dark colors)
        ctx, pg, errs = await page(state={"port": 2, "screen": "day"}, alerts=GALE, patch=[STYLES_OFF], boot=[BOOT_OFF])
        r = await pg.evaluate("""[document.documentElement.dataset.sd || null, getComputedStyle(document.querySelector('#styleBtn')).display, getComputedStyle(document.querySelector('#home')).backgroundColor,
          getComputedStyle(document.querySelector('#warnChip .ht > .warning')).backgroundColor, getComputedStyle(document.documentElement).backgroundColor, document.querySelector('meta[name=theme-color]').content,
          getComputedStyle(document.querySelector('#ageChip')).backgroundColor, getComputedStyle(document.querySelector('.hname .hfull b')).color, getComputedStyle(document.querySelector('#hbar')).backgroundColor]""")
        check("switched_off_home_is_exactly_v0_31_0", r == [None, "none", "rgb(10, 11, 12)", "rgb(149, 59, 35)", "rgb(10, 11, 12)", "#0A0B0C", "rgb(255, 106, 26)", "rgb(244, 244, 241)", "rgb(17, 19, 21)"], r)
        await tap(pg, '#tiles [data-go=plan]', 800)
        r = await pg.evaluate("[getComputedStyle(document.querySelector('#hpage')).backgroundColor, getComputedStyle(document.querySelector('.hpgtabs button.on')).backgroundColor]")
        check("switched_off_the_plan_page_is_exactly_v0_31_0", r == ["rgb(10, 11, 12)", "rgb(255, 90, 31)"], r)
        rec = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.sd'))")
        check("switched_off_the_app_tells_boot_js_to_set_nothing", rec == {"off": 1}, rec)
        check("no_page_errors_off", not errs, errs); await ctx.close()
        ctx, pg, errs = await page(state={"port": 2, "screen": "day"}, patch=[STYLES_OFF])
        r = await pg.evaluate(f"[{SD}, getComputedStyle(document.querySelector('#home')).backgroundColor]")
        check("cfg_styles_off_alone_takes_the_style_off_once_the_app_starts", r == [None, "rgb(10, 11, 12)"], r); await ctx.close()

        # ---- 12. the Log book page (logpage.js, PR #23) in each style: its header and Backup button, the due-backup reminder, the tabs,
        # Log a catch, search, Filters and its chips, the trip list, thumbnails, icons and an open row. Contrast against what is behind;
        # states by more than color; every color one of the style's own; the theme color, the strip behind the clock and the root
        # (the strip under the bar) the style's; in Night vision red only, and the old panels it opens red too, with no flash.
        log_low = {}
        for sd, st in PICKS.items():
            ctx, pg, errs = await logbook(st, due=True)
            await tap(pg, '#tiles [data-go=log]', 900)
            await pg.evaluate("document.querySelector('#hlog').scrollTop = 0"); await pg.wait_for_timeout(300)
            await pg.screenshot(path=f"{OUT}/logbook-due-{sd}.png")
            due = await pg.evaluate("(n => n && !n.hidden ? [n.innerText, getComputedStyle(n).borderTopWidth] : null)(document.querySelector('#hlogDue'))")
            check(f"{sd}: log_book_the_due_backup_reminder_shows_in_words", bool(due) and "Time for a backup" in due[0], due)
            rows, icons = await contrast(pg, '#hlog, #hbar')
            # a filter picked (Filters open, a chip pressed), a row open, a word in the search box
            await tap(pg, '#hlogFilt', 400); await tap(pg, '#hlogPanel [data-fk=spot] [data-fv="Pelican Shelf"]', 500)
            await tap(pg, '#hlogList .hlrow', 500)
            r2, i2 = await contrast(pg, '#hlog, #hbar'); rows += r2; icons += i2
            ph = await pg.evaluate(PLACEHOLDER); rows.append(ph)
            low = unreadable(rows, sd)
            check(f"{sd}: log_book_every_text_is_4_5_to_1_large_type_3_to_1_the_search_hint_too" if sd == "nv" else f"{sd}: log_book_body_text_7_to_1_rust_4_5_to_1_or_3_to_1_large_the_search_hint_too", len(rows) > 40 and not low, low[:8])
            check(f"{sd}: log_book_icons_are_3_to_1", len(icons) > 8 and not [x for x in icons if x["r"] < 3], [x for x in icons if x["r"] < 3][:8])
            mn = min(rows, key=lambda x: x["r"]); log_low[sd] = mn; say(f"LOWEST LOG BOOK {sd}: {mn}")
            raw = await pg.evaluate(OWNCOLORS, '#hlog')
            check(f"{sd}: log_book_every_color_on_the_page_is_one_of_the_styles_own_none_hard_coded", raw["n"] > 100 and not raw["bad"], raw)
            stt = await pg.evaluate(LOGSTATES)
            check(f"{sd}: log_book_the_active_tab_is_marked_by_more_than_color", stt["tab"]["pressed"] and stt["tab"]["mark"], stt["tab"])
            check(f"{sd}: log_book_a_picked_chip_has_a_tick_and_a_heavier_edge_and_weight", stt["chip"] and stt["chip"]["pressed"] and stt["chip"]["tick"] and stt["chip"]["edge"] > stt["chip"]["edgeOff"] and stt["chip"]["weight"] > stt["chip"]["weightOff"], stt["chip"])
            check(f"{sd}: log_book_an_active_filter_says_so_in_words_with_a_remove_mark_and_the_filters_button_counts", stt["active"] and stt["active"]["x"] and "remove filter" in stt["active"]["label"] and "· 1" in stt["filt"], [stt["active"], stt["filt"]])
            check(f"{sd}: log_book_an_open_row_turns_its_chevron", stt["row"] and stt["row"]["expanded"] == "true" and stt["row"]["turn"] not in ("none", ""), stt["row"])
            check(f"{sd}: log_book_no_box_on_the_page_shows_its_state_by_color_alone", stt["boxes"] == 0, stt["boxes"])
            look = await pg.evaluate("""(() => ({ page: getComputedStyle(document.querySelector('#hlog')).backgroundColor, root: getComputedStyle(document.documentElement).backgroundColor,
              theme: document.querySelector('meta[name=theme-color]').content, band: getComputedStyle(document.querySelector('#hlog'), '::before').backgroundColor,
              bar: getComputedStyle(document.querySelector('#hbar')).backgroundColor, red: getComputedStyle(document.querySelector('#nightRed')).display }))()""")
            check(f"{sd}: log_book_page_theme_color_and_the_strip_under_the_bar_are_the_styles_and_the_clocks_strip_stays_dark",
                  look["page"] == TOK[sd]["page"] and look["root"] == look["bar"] == TOK[sd]["bar"] and look["theme"] == TOK[sd]["theme"]
                  and look["band"] == TOK[sd]["band"] and look["red"] == "none", look)
            await pg.evaluate("document.querySelector('#hlogDue').hidden = true; document.querySelector('#hlog').scrollTop = 0"); await pg.wait_for_timeout(200)
            await pg.screenshot(path=f"{OUT}/logbook-filters-{sd}.png")
            await tap(pg, '#hlogFilt', 400)   # Filters closed: the list with the picked filter and the open row
            await pg.screenshot(path=f"{OUT}/logbook-{sd}.png")
            if sd == "nv":
                bad = await pg.evaluate(NVCOLORS, '#hlog, #hbar')
                await pg.evaluate("document.querySelector('#hlog').scrollTop = 0"); await pg.wait_for_timeout(300)
                px = await pg.evaluate(NVPIX, b64(await pg.screenshot(path=f"{OUT}/nvpix-logbook.png")))
                im = await pg.evaluate("[...document.querySelectorAll('#hlog .hlogph img')].map(i => [i.complete && i.naturalWidth > 0, getComputedStyle(i).filter])")
                check("nv: log_book_every_computed_color_is_red_or_amber_under_the_cap_and_no_pixel_has_blue_or_green_light", not bad and px["bad"] == 0, [bad, px])
                check("nv: log_book_a_catchs_photo_shows_through_the_red_filter", im and all(x[0] and "url" in x[1] for x in im), im)
                await pg.evaluate("document.querySelector('#hlog').scrollTop = 0"); await pg.wait_for_timeout(200)
                await tap(pg, '#hlogFilt', 400)
                px = await pg.evaluate(NVPIX, b64(await pg.screenshot(path=f"{OUT}/nvpix-logbook-filters.png")))
                check("nv: log_book_the_filters_and_chips_show_no_blue_or_green", px["bad"] == 0, px)
                await tap(pg, '#hlogFilt', 300)
                # the old panels it opens (Patterns' catch log, My spots): red from the first frame on, no white flash, nothing unfiltered
                for lt in ("patterns", "spots"):   # (back to the page the user's way: Home, then Log book on the bar)
                    await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(500); await tap(pg, '#tiles [data-go=log]', 900)
                    shots = []
                    await pg.click(f'.hlogtabs [data-lt={lt}]')
                    for ms in (0, 40, 120, 300, 700):
                        await pg.wait_for_timeout(ms - (shots[-1][0] if shots else 0) if shots else 0)
                        z0 = await pg.evaluate(ZONES); shot = await pg.screenshot(path=f"{OUT}/nvpix-{lt}-{ms}.png"); zz = [z0, await pg.evaluate(ZONES)]   # (the panel may move during the shot)
                        shots.append((ms, await pg.evaluate(NVPIXMAP, [b64(shot), zz]),
                                      await pg.evaluate("[getComputedStyle(document.querySelector('#nightRed')).display, document.querySelector('#hlog').hidden, document.querySelector('#sheet').dataset.state, getComputedStyle(document.documentElement).backgroundColor, getComputedStyle(document.querySelector('#sheet')).filter]")))
                    # (v0.35.0, Kyle 5:38 PM Dec 13, "Go with B": the panel is red by the filter, not under a red sheet; the strip of map above it keeps its colors)
                    check(f"nv: log_book_{lt}_opens_the_old_panel_red_by_the_filter_every_frame_no_flash_and_the_strip_black",
                          all(s[1]["bad"] == 0 for s in shots) and shots[-1][2][:3] == ["none", True, "full"] and "url" in shots[-1][2][4] and shots[-1][2][3] == TOK["nv"]["page"], [(s[0], s[1]["bad"], s[1]["worst"], s[2]) for s in shots])
                # back to the page: the overlay goes, the page is red by its own colors
                await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(500); await tap(pg, '#tiles [data-go=log]', 900)
                px = await pg.evaluate(NVPIX, b64(await pg.screenshot()))
                check("nv: back_on_the_log_book_page_no_overlay_and_no_blue_or_green", px["bad"] == 0 and await pg.evaluate("getComputedStyle(document.querySelector('#nightRed')).display") == "none", px)
                # what the user typed can hold emoji, which a phone draws in full color: a spot name and a bait on the page, a message on
                # Home's Groups tile, a word in the search box. None of their light may be green or blue.
                await tap(pg, '#hlogClear', 500)
                await pg.evaluate("(() => { const h = [...document.querySelectorAll('#hlogList .hlthead')].find(x => /Rock Pile/.test(x.textContent)); h.scrollIntoView({ block: 'center' }); })()"); await pg.wait_for_timeout(400)
                emo = await pg.evaluate("(() => { const h = [...document.querySelectorAll('#hlogList .hlthead')].find(x => /Rock Pile/.test(x.textContent)); return [h.textContent, h.closest('.hltrip').querySelector('.hlt small').textContent]; })()")
                px = await pg.evaluate(NVPIX, b64(await pg.screenshot(path=f"{OUT}/nvpix-logbook-emoji.png")))
                check("nv: log_book_emoji_in_a_spot_name_and_a_bait_show_no_blue_or_green", "\U0001F41F" in emo[0] and "\U0001F991" in emo[1] and px["bad"] == 0, [emo, px])
                await pg.fill('#hlogQ', 'squid \U0001F991'); await pg.evaluate("document.querySelector('#hlog').scrollTop = 0"); await pg.wait_for_timeout(500)
                px = await pg.evaluate(NVPIX, b64(await pg.screenshot(path=f"{OUT}/nvpix-logbook-search-emoji.png")))
                check("nv: log_book_an_emoji_typed_in_the_search_box_shows_no_blue_or_green", px["bad"] == 0, px)
                await pg.fill('#hlogQ', ''); await pg.wait_for_timeout(300)
                await tap(pg, '#hbar [data-bar=home]', 600)
                await pg.evaluate("document.querySelector('#tiles [data-go=groups] .htsub').textContent = 'Birds working \U0001F41F\U0001F7E2 3 h ago'"); await pg.wait_for_timeout(200)
                px = await pg.evaluate(NVPIX, b64(await pg.screenshot(path=f"{OUT}/nvpix-home-emoji.png")))
                check("nv: home_an_emoji_in_a_groups_message_on_its_tile_shows_no_blue_or_green", px["bad"] == 0, px)
                await tap(pg, '#tiles [data-go=log]', 900)
                # Log a catch and Edit open the old form over the page: through the red filter
                for sel, name in (("#hlogNew", "new"), ("#hlogList .hldet [data-act=edit]", "edit")):
                    if name == "edit":
                        await pg.evaluate("(() => { const r = document.querySelector('#hlogList .hlrow'); if (r.getAttribute('aria-expanded') !== 'true') r.click(); })()"); await pg.wait_for_timeout(300)
                    await tap(pg, sel, 1200)
                    f = await pg.evaluate("(f => [!f.hidden, getComputedStyle(f).filter])(document.querySelector('#logForm'))")
                    px = await pg.evaluate(NVPIX, b64(await pg.screenshot(path=f"{OUT}/nvpix-logform-{name}.png")))
                    check(f"nv: log_book_{name}_catch_form_goes_through_the_red_filter_no_blue_or_green", f[0] and "url" in f[1] and px["bad"] == 0, [f, px])
                    await pg.evaluate("document.querySelector('#logForm').hidden = true"); await pg.wait_for_timeout(300)
            check(f"no_page_errors_log_book_{sd}", not errs, errs); await ctx.close()
        # the root's color (the strip an iPhone Home Screen app leaves under the page) in each style, wherever you are: the bar's under
        # the bar, the page's under the map (Kyle saw a navy band under the black bar and under the map), the panel's under the old panel
        for sd, st in PICKS.items():
            ctx, pg, errs = await logbook(st)
            ROOT = "[getComputedStyle(document.documentElement).backgroundColor, document.querySelector('#sheet').dataset.state, document.body.dataset.sec, document.documentElement.style.backgroundColor]"
            seen = {"home": await pg.evaluate(ROOT)}
            await tap(pg, '#tiles [data-go=log]', 900); seen["log"] = await pg.evaluate(ROOT)
            await pg.evaluate("document.querySelector('#hlogList .hlrow').click()"); await pg.wait_for_timeout(300)
            await tap(pg, '#hlogList .hldet [data-act=chart]', 900); seen["chart"] = await pg.evaluate(ROOT)
            await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(500); await tap(pg, '#tiles [data-go=log]', 900)
            await tap(pg, '.hlogtabs [data-lt=patterns]', 900); seen["patterns"] = await pg.evaluate(ROOT)
            panel = await pg.evaluate("getComputedStyle(document.querySelector('#sheet')).backgroundColor")
            await pg.evaluate("document.querySelector('#sheet').dataset.state = 'closed'"); await pg.wait_for_timeout(300); seen["log_panel_down"] = await pg.evaluate(ROOT)
            await pg.evaluate("sfcT.home.go('map')"); await pg.wait_for_timeout(700); seen["map"] = await pg.evaluate(ROOT)
            await pg.evaluate("sfcT.home.go('plan')"); await pg.wait_for_timeout(900); seen["plan"] = await pg.evaluate(ROOT)
            want_panel = TOK[sd]["page"] if sd == "nv" else panel
            ok = (seen["home"][0] == TOK[sd]["page"] and seen["log"][0] == seen["plan"][0] == TOK[sd]["bar"] and seen["chart"][0] == seen["map"][0] == seen["log_panel_down"][0] == TOK[sd]["page"]
                  and seen["patterns"][1] != "closed" and seen["patterns"][0] == want_panel)
            check(f"{sd}: the_root_color_under_the_page_is_always_what_sits_above_it_the_bars_the_pages_under_the_map_never_navy",
                  ok and not any(v[0] in ("rgb(15, 29, 46)", "rgb(11, 34, 57)") for k, v in seen.items() if not (k == "patterns" and sd == "night")), {"seen": seen, "panel": panel})
            # Dec 14 (plans/status/ios-root-band.md): an iPhone Home Screen app paints that strip from the root's own color and never sees the
            # :has() rules above, so home.js also sets it inline on <html>: the same color, at every stop, and it follows a switch of screen
            moved = seen["log"][0] == seen["patterns"][0] or seen["log"][3] != seen["patterns"][3]   # (the bar's color, then the panel's; where a look paints both the same, nothing has to move)
            check(f"{sd}: the_root_color_is_also_set_inline_on_html_the_same_at_every_screen_and_it_follows_the_screen",
                  all(v[3] and v[3] == v[0] for v in seen.values()) and moved, seen)
            check(f"no_page_errors_root_{sd}", not errs, errs); await ctx.close()
        for sd, mn in log_low.items(): say(f"LOWEST LOG BOOK {sd}: {mn['r']} ({mn['el']} '{mn['text']}')")

        # ---- 11. the release: boot.js first in <head>, offline, checked and listed like home.js; the Night vision colors in one block
        html = urllib.request.urlopen(BASE + "index.html").read().decode()
        head = html[:html.index("</head>")]
        check("boot_js_is_the_first_script_and_comes_before_the_style_sheets", 'src="boot.js"' in head and head.index('src="boot.js"') < head.index('href="app.css"') and html.count("<script>") == 0)
        sw = urllib.request.urlopen(BASE + "sw.js").read().decode()
        check("boot_js_works_offline_and_the_shell_is_new", "'boot.js'" in sw and "sfc-shell-v195" in sw)
        css = urllib.request.urlopen(BASE + "home.css").read().decode()
        nv = re.findall(r'html\[data-sd="nv"\]\s*\{([^}]*)\}', css)
        cols = re.findall(r"#([0-9A-Fa-f]{6})\b", nv[0]) if len(nv) == 1 else []
        def okc(h): r, g, bb = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16); lin = lambda v: v / 255 / 12.92 if v / 255 <= .03928 else ((v / 255 + .055) / 1.055) ** 2.4; return bb == 0 and g <= .42 * r + .5 and .2126 * lin(r) + .7152 * lin(g) + .0722 * lin(bb) <= .25
        check("the_night_vision_colors_are_one_block_and_every_one_is_under_the_cap", len(nv) == 1 and len(cols) >= 20 and all(okc(c) for c in cols), [len(nv), [c for c in cols if not okc(c)]])
        boot = urllib.request.urlopen(BASE + "boot.js").read().decode()
        bars = dict(re.findall(r"(\w+): '(#[0-9A-F]{6})'", boot[boot.index("var BAR"):boot.index("};", boot.index("var BAR"))]))
        pages = {k: re.search(r'html\[data-sd="' + k + r'"\]\s*\{[^}]*--sd-page:\s*(#[0-9A-Fa-f]{6})', css) for k in ("day", "night", "sun", "nv")}
        check("one_theme_color_per_style_boot_js_table_matches_the_css_page_colors", bars and all(pages[k] and pages[k].group(1).upper() == bars[k] for k in bars), [bars, {k: v and v.group(1) for k, v in pages.items()}])
        # Dec 12 small bug ("credits behind the status pill"): the map's credits (the chart's "not for navigation", Esri's "Powered by Esri" when
        # it's on) sat under the bottom bar. On the map, at 390 and 320 px and in landscape, no bar covers any of them and all of it is on screen
        COVER = """(() => { const a = document.querySelector('#credits'); if (!a) return 'none'; const r = a.getBoundingClientRect(), out = [];
          if (r.left < -1 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1 || r.top < 0) out.push('off screen ' + [r.left, r.top, r.right, r.bottom].map(Math.round));
          for (let x = r.left + 2; x < r.right - 1; x += 5) for (let y = r.top + 2; y < r.bottom - 1; y += 4) { const e = document.elementFromPoint(x, y); if (e && !a.contains(e) && !e.closest('.leaflet-pane, .leaflet-control-container')) { out.push((e.closest('[id]') || e).id || e.tagName); break; } }
          return [...new Set(out)].slice(0, 4); })()"""
        for vp in ((390, 844), (320, 568), (844, 390)):
            ctx, pg, errs = await page(state={"port": 2, "screen": "day"}, vp=vp)
            await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(1200)
            cov = await pg.evaluate(COVER); bar = await pg.evaluate("(b => !!b && /not for navigation/.test(b.innerText) && b.getBoundingClientRect().height > 0)(document.querySelector('#credits'))")
            check(f"the_maps_credits_are_never_under_the_bottom_bar_at_{vp[0]}x{vp[1]}", bar and cov == [], {"covered": cov, "bar": bar})
            await pg.click("#btnLayers"); await pg.wait_for_timeout(700)
            cov2 = await pg.evaluate(COVER)
            check(f"and_not_with_the_layers_panel_open_either_at_{vp[0]}x{vp[1]}", cov2 == [], cov2)
            await ctx.close()
        # Dec 15 sweep: a control's real tap area (what a finger can hit, its invisible ::after and its label included) is at least 44 px each
        # way: the beta badge, the status stamp, Plan's day chips and its small-boat and bay boxes, the spot list's buttons and the panel's close
        HIT = r"""(sel => { const out = {}; for (const q of sel) { const e = document.querySelector(q);
          if(e && e.closest('#p-trip')) (e.closest('label')||e).scrollIntoView({block:'center',behavior:'instant'});
          if (!e || !e.getBoundingClientRect().width) { out[q] = 'not shown'; continue; } const r = e.getBoundingClientRect();
          const lab = e.closest('label') || (e.id && document.querySelector(`label[for="${e.id}"]`)), lr = lab ? lab.getBoundingClientRect() : r, cx = lr.left + lr.width / 2, cy = lr.top + lr.height / 2;   // (a box in a label: from the label's middle)
          const own = t => t && (e.contains(t) || (lab && lab.contains(t)));
          const reach = (dx, dy) => { let n = 0; for (let d = 1; d <= 30; d++) { const t = document.elementFromPoint(cx + dx * d, cy + dy * d); if (!own(t)) break; n = d; } return n; };
          const w = reach(-1, 0) + reach(1, 0) + 1, h = reach(0, -1) + reach(0, 1) + 1; if (w < 44 || h < 44) out[q] = [w, h]; } return out; })"""
        ctx, pg, errs = await page(state={"port": 2, "screen": "day"})
        await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(1200)
        await pg.click("#btnFc"); await pg.wait_for_timeout(200)   # the day pickers are folded behind the Forecast button
        small = {"map": await pg.evaluate(HIT, ["#stamp", "#btnTemps", "#tempsDay", "#btnCur", "#btnFc"])}; await pg.click("#btnFc"); await pg.wait_for_timeout(200)
        line = await pg.evaluate("(() => { const r = document.querySelector('#credits').getBoundingClientRect(), a = document.querySelector('#crAll').getBoundingClientRect(); return [a.width, r.height, [...Array(9)].every((_, i) => { const e = document.elementFromPoint(r.left + 8 + i * (r.width - 16) / 8, r.top + r.height / 2); return e && e.closest('#credits'); }), !!document.elementFromPoint(a.left + a.width / 2, r.top - 8).closest('#crAll')]; })()")
        check("the_whole_credits_line_opens_the_full_list", line[0] >= 44 and line[2] and line[3], line)   # a thin line on purpose (Dec 22): its words, all of it, and the strip above "All credits" answer a tap
        await pg.click("#btnLayers"); await pg.wait_for_timeout(400); small["layers panel"] = await pg.evaluate(HIT, ["button.beta", "#optClose", "#ovPick button", "#tempOpts button", "#opTools button", "#btnSet"]); await pg.click("#optClose"); await pg.wait_for_timeout(300)
        await pg.evaluate("location.hash = '#plan'"); await pg.wait_for_timeout(1200)
        for tb, sels in (("trip", ["#planDays button", "#planBay", "#planSmall", "#cruiseRange", "#planSpeed", "#backTime"]), ("spots", ["#spotList button"])):
            t = await pg.query_selector(f"#hpage [data-pt={tb}]")
            if t: await t.click(); await pg.wait_for_timeout(800)
            if tb == "trip": await plan_form(pg)
            small[tb] = await pg.evaluate(HIT, sels)
        check("every_small_control_has_a_44_px_tap_area_each_way", not any(v for v in small.values()), small)
        await ctx.close()
        # Dec 12 small bug ("place names covered"): a town's name never sits under or over a buoy's temperature chip; the name moves above
        # or below it (as it does for another name), or is left out when there's no room
        OVER = """(() => { const tags = [...document.querySelectorAll('.buoytag')].map(e => e.getBoundingClientRect()).filter(r => r.width), out = [];
          for (const e of document.querySelectorAll('.plc span')) { const r = e.getBoundingClientRect(); if (!r.width || r.right < 0 || r.left > innerWidth || r.bottom < 0 || r.top > innerHeight) continue;
            if (tags.some(t => r.left < t.right && r.right > t.left && r.top < t.bottom && r.bottom > t.top)) out.push(e.textContent); } return { n: tags.length, over: out }; })()"""
        ctx, pg, errs = await page(state={"port": 2, "screen": "day"})
        await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(1200)
        res = {}
        for name, c, z in (("san_diego", [32.75, -117.3], 10), ("santa_barbara", [34.3, -119.6], 10), ("bight", [33.5, -118.3], 9)):
            await pg.evaluate(f"(sfcT.map.setView({c}, {z}, {{animate: false}}), 1)"); await pg.wait_for_timeout(1500)
            res[name] = await pg.evaluate(OVER)
        check("no_town_name_is_under_a_buoys_temperature_chip", all(not v["over"] for v in res.values()) and sum(v["n"] for v in res.values()) > 0, res)
        await ctx.close()
        # Dec 28 (a reader's list, W31): the words over the map in Wind view keep 4.5 to 1 in Daylight, Bright sun and Night, with the color-blind
        # palette too: the crosshair's small "from W" was near black on its dark box in Bright sun, and Night's markers kept the day's inks
        faint = {}
        for sd in ("day", "sun", "night"):
            for cvd in (False, True):
                ctx, pg, errs = await page(state={"port": 2, "mode": "wind", "cross": True, "cvd": cvd, **PICKS[sd]})
                await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(1200)
                await pg.evaluate("(sfcT.map.setView([33.3, -118.1], 10, { animate: false }), 1)"); await pg.wait_for_selector("#hud .d small", timeout=20000); await pg.wait_for_timeout(600)
                await pg.evaluate("""document.querySelector('.leaflet-marker-pane').insertAdjacentHTML('beforeend', [0, 1, 2, 3].map(i => `<div class="wxm"><b class="w${i}">${i * 8}</b><i>3 ft</i></div>`).join(''))""")   # one of each strength, whatever the day's wind
                rows, _ = await contrast(pg, '#hud, .wxm')
                faint[f"{sd}{' color-blind' if cvd else ''}"] = [(x["r"], x["el"], x["text"], x["fg"], x["bg"]) for x in rows if x["r"] < 4.5] + ([] if sum(x["bg"] is not None for x in rows) > 8 else ["nothing read"])
                await ctx.close()
        check("the_wind_views_words_read_against_their_backgrounds_in_every_look", not any(faint.values()), {k: v[:6] for k, v in faint.items() if v})
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say(f"FAILED: {fails}"); sys.exit(1)
asyncio.run(main())
