"""Fifth map release (spec: "Less covering the map", "The woodcut look"; Kyle picked it on Dec 22, 2026).
Only borders, corners, colors and line styles change: ink edges and square corners on the map's panels and buttons, an ochre bar under the view
that's on, temperature breaks as a cream line in a navy channel, and red hatching on the no-fishing areas. Every size and place stays, so
each screen here is measured twice, with web/woodcut.css and with it switched off.
    python3 tools/run_gate.py --only test_woodcut.py"""
import asyncio, datetime, io, json, os, re, sys
from PIL import Image
from playwright.async_api import async_playwright
from target_species import enable_targets
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('WOOD_SHOTS', '/tmp/wood-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
SHUT, OPEN = (33.535, -117.79), (32.95, -117.75)   # Laguna Beach's no-take reserve; open water
PANELS = ("goto", "cards", "edit", "boat", "anchor", "tip")   # these run from test_woodcut_panels.py, so neither file takes too long; ONLY=name and ALL=1 run from here
GATE = [("320", "day"), ("320", "sun"), ("390", "night"), ("390", "nv"), ("side", "day"), ("wide", "nv")]   # the gate's share of the 24 (its limit is 5 minutes a file); ALL=1 runs every size in every look
CREAM, NAVY = (250, 246, 238), (17, 29, 34)
fails, passes = [], 0
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""   # (as in test_catch_new.py)
SAVED = {"id": "old", "v": 1, "t": "2026-12-11T19:15:00.000Z", "lat": 33.29, "lon": -118.27, "src": "gps", "species": "Yellowtail", "count": 2, "kept": "kept", "size": {"v": 18, "u": "lb"}, "bait": "Sardine", "method": "", "notes": "", "photo": None, "cond": {}}   # (made up)
def up(ok, n):
    check(f"{n}_card_opens", ok); return ok
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:1200] if info is not None else ''}", flush=True)
def lum(c): return sum(w * (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4) for w, v in zip((.2126, .7152, .0722), [x / 255 for x in c[:3]]))
def ratio(a, b): a, b = sorted((lum(a), lum(b)), reverse=True); return (a + .05) / (b + .05)
def near(a, b, by=26): return all(abs(x - y) <= by for x, y in zip(a[:3], b[:3]))
# the edges: on the map 2 points, on a control inside a panel 1.5 (as in the pictures Kyle approved); a panel along the bottom has a double rule on top
FREE = ['#brandHome', '#stamp', '#views', '#tools button', '#waterBtns .wb', '#btnFc', '#fcNow', '#wbShelf', '#difDays', '#recPill', '#tipStrip', '#navBack', '#routebar', '#anchorBar', '#credCard', '#toast', 'body > .card', '#logForm', '#fbForm']
FLUSH = ['#readout', '#optPanel']
INNER = ['#fcRow button', '#optPanel .optrow button', '#optPanel .seg', '#optPanel #wxView', '#opTools button', '#readout .btn', '#wbShelf button', '#routebar .btn', '#anchorBar .btn', '.card .btn', '#logForm .btn', '#fbForm .btn']
READ = """([free, flush, inner]) => { const vis = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden' && +getComputedStyle(e).opacity > 0, box = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v * 10) / 10); };
  const rgb = s => { const m = (s || '').match(/[\\d.]+/g); return m ? m.map(Number) : [0, 0, 0, 0]; }, red = e => { for (; e; e = e.parentElement) if (/sdnv/.test(getComputedStyle(e).filter)) return true; return false; };
  const seen = (e, c) => { if (!red(e)) return c.slice(0, 3); const [r, g, b] = c.map(v => v / 255); return [r + .7152 * g + .0722 * b, .12 * r + .0858 * g + .0087 * b, 0].map(v => Math.round(255 * Math.min(1, v))); };   // Night vision's filter, as in index.html
  const back = e => { let out = null; for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor), a = c.length > 3 ? c[3] : 1; if (!a) continue; if (out) return out.map((v, i) => i < 3 ? v * out[3] + c[i] * (1 - out[3]) : 1); if (a > .97) return c; out = [...c.slice(0, 3), a]; } return out || [255, 255, 255]; };
  const edge = (e, k) => { const s = getComputedStyle(e), a = getComputedStyle(e, '::after'), of = t => t.match(/(rgba?\\([^)]*\\)) 0px 0px 0px ([\\d.]+)px inset/), ring = of(s.boxShadow) || (a.content !== 'none' && a.position === 'absolute' && of(a.boxShadow));
    const w = ring ? +ring[2] + (of(s.boxShadow) ? 0 : parseFloat(s.borderTopWidth)) : parseFloat(s.borderTopWidth), c = ring ? ring[1] : s.borderTopColor;
    return { k, two: !!of(s.boxShadow) && parseFloat(s.borderTopWidth) > 0, id: e.id || (e.innerText || '').trim().slice(0, 18), w, line: seen(e, rgb(c)), paper: seen(e, back(e)), under: seen(e.parentElement, back(e.parentElement)), r: Math.max(...['TopLeft', 'TopRight', 'BottomLeft', 'BottomRight'].map(q => parseFloat(s[`border${q}Radius`]))), rt: parseFloat(s.borderTopLeftRadius), shadow: s.boxShadow, b: box(e), style: s.borderTopStyle }; };
  const pick = l => l.flatMap(k => [...document.querySelectorAll(k)].filter(vis).map(e => edge(e, k)));
  const words = [], roots = [...document.querySelectorAll([...free, ...flush, '#navbar', '#low', '.buoytag', '.landicon .lml'].join(','))].filter(vis);
  for (const root of roots) { const w = document.createTreeWalker(root, 4); let n; while (n = w.nextNode()) { const e = n.parentElement; if (!n.data.trim() || !vis(e) || e.closest(':disabled, svg') || e.closest('#scaleNm')) continue; const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); if (b.width < 2 || b.height < 2) continue; words.push({ t: n.data.trim().slice(0, 30), in: root.id || root.className, ink: seen(e, rgb(getComputedStyle(e).color)), on: seen(e, back(e)), size: parseFloat(getComputedStyle(e).fontSize) }); } }
  const parts = {}; for (const s of [...free, ...flush, ...inner, '#modes button', '#legend', '.keystrip', '#credits', '#low', '#navbar', '#navbar button', '#readout .x', '#rdNums .nm > span', '.wbday', '.wbon', '#optPanel .scrolls button', '#logForm button', '#fbForm button', 'body > .card button']) [...document.querySelectorAll(s)].filter(vis).forEach((e, i) => parts[`${s}|${i}`] = box(e));
  const cut = [...document.querySelectorAll('#top button, #modes button, .keystrip, #tools button, .wb, .wbon, .wbday, #wbShelf button, #optPanel button, #rdNums .nm > span, #rdName, #rdSub, #readout .row, #readout .btn, #credits, #routebar, #navbar, #recPill, #tipStrip, #anchorBar')].filter(vis).filter(e => e.scrollWidth > e.clientWidth + 1 || (e.scrollHeight > e.clientHeight + 3 && !/auto|scroll/.test(getComputedStyle(e).overflowY))).map(e => `${e.id || e.className}: ${(e.innerText || '').trim().slice(0, 24)}`);
  const kin = (e, on) => [...e.parentElement.children].find(x => x !== e && x.tagName === 'BUTTON' && vis(x) && x.classList.contains('on') !== on);
  const picked = [...document.querySelectorAll('#modes .on, #optPanel button.on, .card .chips .on, .card .typechips .on, #logForm .chips .on, #logForm .lfways .on, #fbForm .chips .on, #wbShelf .days .on')].filter(e => vis(e) && kin(e, true)).map(e => { const m = getComputedStyle(e).boxShadow.match(/(rgba?\\([^)]*\\)) 0px -(\\d+)px 0px 0px inset/); return { t: (e.innerText || e.id).trim().slice(0, 16), fill: seen(e, back(e)), other: seen(kin(e, true), back(kin(e, true))), bar: m && +m[2] >= 3 ? seen(e, rgb(m[1])) : null }; });
  const sides = free.flatMap(k => [...document.querySelectorAll(k)].filter(vis).map(e => { const s = getComputedStyle(e), full = /^(logForm|fbForm)$/.test(e.id) && innerWidth < 900; return [k, full || ['Right', 'Bottom', 'Left'].every(q => parseFloat(s[`border${q}Width`]) >= 2) || (k === '#waterBtns .wb' && edge(e, k).w >= 2)]; })).filter(x => !x[1]);
  const sh = document.querySelector('#wbShelf'), hr = document.createElement('div'); let off = 0;   // an hour arrow with nowhere to go, as renderShelf writes it
  if (sh && vis(sh)) { hr.className = 'hr'; hr.innerHTML = '<button type="button" disabled>\\u2039</button>'; sh.append(hr); off = +getComputedStyle(hr.firstChild).opacity > .6 ? 1 : 0; hr.remove(); }
  const rows = {}; for (const s of ['#rdNums .nm > span', '#opTools button', '#tempOpts button', '#modes button', '#readout .row .btn']) rows[s] = new Set([...document.querySelectorAll(s)].filter(vis).map(e => Math.round(e.getBoundingClientRect().top))).size;
  return { free: pick(free), flush: pick(flush), inner: pick(inner), picked, sides, off, words, parts, cut, rows, wide: document.documentElement.scrollWidth > innerWidth }; }"""
OFF = "on => { for (const s of document.styleSheets) if (/woodcut\\.css/.test(s.href || '')) { s.disabled = !on; return true; } return false; }"

async def until(pg, js, timeout=9000):
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, place=False, targets=False):
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', **({"geolocation": {"latitude": 32.80, "longitude": -117.45, "accuracy": 12}, "permissions": ["geolocation"]} if place else {}))
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body='{"features": []}'))
            if targets: await enable_targets(pg)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await until(pg, "sfcT.layers.ready() && document.querySelector('.landicon') && document.querySelector('.buoytag, .buoydot')", timeout=20000); await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(600)
            return ctx, pg, errs
        async def at(pg, ll, z): await pg.evaluate("([a, o, z]) => { sfcT.map.setView([a, o], z, { animate: false }); }", [*ll, z]); await pg.wait_for_timeout(400)
        async def shot(pg, n): d = await pg.screenshot(path=f"{OUT}/{n}.png"); return Image.open(io.BytesIO(d)).convert('RGB')
        async def both(pg):   # the same screen with the woodcut sheet and without it
            for _ in range(8):   # a message that came or went between the two looks (they do so by themselves): look again
                new = await pg.evaluate(READ, [FREE, FLUSH, INNER]); had = await pg.evaluate(OFF, False); await pg.wait_for_timeout(150); old = await pg.evaluate(READ, [FREE, FLUSH, INNER]); await pg.evaluate(OFF, True); await pg.wait_for_timeout(150)
                if [k for k in old["parts"] if k.startswith("#toast")] == [k for k in new["parts"] if k.startswith("#toast")]: break
                await pg.wait_for_timeout(1000)
            return new, old, had
        async def screen(pg, n, look, taller=4):
            await shot(pg, n); new, old, had = await both(pg); paper = {"day": (250, 246, 238), "sun": (255, 255, 255), "night": (22, 34, 42), "nv": (14, 2, 0)}[look]
            check(f"{n}_free_controls_have_a_2_point_edge", new["free"] and all(e["w"] >= 2 and e["style"] == "solid" for e in new["free"]), [(e["k"], e["id"], e["w"]) for e in new["free"] if e["w"] < 2])
            check(f"{n}_edges_go_all_the_way_round", not new["sides"], new["sides"])
            dim = [x for x in new["picked"] if ratio(x["fill"], x["other"]) < 3 and not (x["bar"] and ratio(x["bar"], x["fill"]) >= 3)]; check(f"{n}_what_is_picked_stands_out", not dim, dim); check(f"{n}_what_cant_be_pressed_is_faint", not new["off"], new["off"])
            check(f"{n}_corners_are_small_and_square", all(e["r"] <= 9 for e in new["free"] + new["inner"]) and all(e["rt"] <= 9 for e in new["flush"]), [(e["k"], e["id"], e["r"]) for e in new["free"] + new["inner"] + new["flush"] if e["r"] > 9])
            check(f"{n}_controls_in_a_panel_have_an_edge", all(e["w"] >= 1.5 for e in new["inner"]), [(e["k"], e["id"], e["w"]) for e in new["inner"] if e["w"] < 1.5])
            check(f"{n}_edges_stand_out_3_to_1", all(ratio(e["line"], paper) >= 3 for e in new["free"] + new["inner"]), [(e["k"], e["id"], e["line"], round(ratio(e["line"], paper), 2)) for e in new["free"] + new["inner"] if ratio(e["line"], paper) < 3])
            two = [(e["k"], e["id"]) for e in new["inner"] if e["two"]]; check(f"{n}_one_edge_each", not two, two)
            thin = [(e["k"], e["id"], e["line"], e["paper"], round(ratio(e["line"], e["paper"]), 2)) for e in new["free"] + new["inner"] if ratio(e["line"], e["paper"]) < 3 and not (ratio(e["paper"], paper if e in new["free"] else e["under"]) >= 2 and ratio(e["line"], paper if e in new["free"] else e["under"]) >= 3)]
            check(f"{n}_edges_stand_out_from_their_own_button", not thin, thin)   # (or it is a filled button, and the edge stands out from what is behind it)
            low = [(w["in"], w["t"], w["ink"], [round(v) for v in w["on"]], round(ratio(w["ink"], w["on"]), 2)) for w in new["words"] if ratio(w["ink"], w["on"]) < 4.5]
            check(f"{n}_words_read_4_5_to_1", new["words"] and not low, low)
            moved = []
            for k, a in old["parts"].items():
                z = new["parts"].get(k); flush = k.split('|')[0] in FLUSH or k.startswith(('#optPanel', '#readout', '#opTools', '#rdNums'))
                if not z: moved.append((k, "gone")); continue
                # a panel along the bottom: taller by 14 at most, shorter only where a line of words stops wrapping
                if k.split('|')[0] in FLUSH: ok = abs(z[3] - a[3]) <= 1 and (-1 <= (a[1] - z[1]) <= 14 or (-26 <= a[1] - z[1] < 0 and len(new['words']) == len(old['words']))) and abs(z[0] - a[0]) <= 1 and abs(z[2] - a[2]) <= 1
                elif k.startswith(('body > .card', '#logForm', '#fbForm')): ok = all(abs(x - y) <= 4 for x, y in zip(z, a))   # (Night vision's cards had no edge at all)
                elif k.startswith('#optPanel .scrolls'): ok = all(abs(x - y) <= 1 for x, y in zip((z[0], z[2]), (a[0], a[2])))
                elif flush: ok = abs((z[2] - z[0]) - (a[2] - a[0])) <= taller and -1 <= (z[3] - z[1]) - (a[3] - a[1]) <= 4 and abs(z[0] - a[0]) <= 5
                else: ok = all(abs(x - y) <= 2 for x, y in zip(z, a))
                if not ok: moved.append((k, a, z))
            check(f"{n}_same_sizes_and_places", had and old["parts"].keys() == new["parts"].keys() and not moved, ["no woodcut.css"] if not had else moved[:12])
            check(f"{n}_no_word_newly_cut_or_wrapped", set(new["cut"]) <= set(old["cut"]) and new["rows"] == old["rows"] and not new["wide"], [sorted(set(new["cut"]) - set(old["cut"])), new["rows"], old["rows"]])
            return new
        async def rule(pg, sel, n, look):   # a panel along the bottom: a thick and a thin ink line with paper between, on top
            im = await shot(pg, n); bx = await pg.evaluate("s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left, b.top, b.right]; }", sel); x = int((bx[0] + 26) * 2); col = [im.getpixel((x, y)) for y in range(int((bx[1] - 6) * 2), int((bx[1] + 4) * 2))]
            ink, paper = {"day": (NAVY, CREAM), "sun": ((10, 15, 18), (255, 255, 255)), "night": ((111, 135, 152), (22, 34, 42)), "nv": (None, None)}[look]
            runs = []
            for c in col:
                k = ("ink" if c[0] > 120 else "paper" if c[0] < 60 else "?") if look == "nv" else "ink" if near(c, ink) else "paper" if near(c, paper) else "map"
                if runs and runs[-1][0] == k: runs[-1][1] += 1
                else: runs.append([k, 1])
            s = [r for r in runs if r[1] > 1]; ok = any(a[0] == "ink" and a[1] == 4 and p_[0] == "paper" and c_[0] == "ink" and c_[1] == 2 for a, p_, c_ in zip(s, s[1:], s[2:]))
            check(f"{n}_double_rule_on_top", ok, runs)
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()

        async def chrome(k, look):   # every panel and button over the map, at one size in one look
            ctx, pg, errs = await page(SIZES[k], LOOKS[look], place=True); n = f"{k}_{look}"; await at(pg, OPEN, 9)
            for view in ("wind", "sat", "chart", "gray"):   # the temperature colors are on over each
                await pg.evaluate("m => document.querySelector(`#modes [data-mode='${m}']`).click()", view); await pg.wait_for_timeout(500); await screen(pg, f"{n}_{view}", look)
                bar = await pg.evaluate("(() => { const s = getComputedStyle(document.querySelector('#modes button.on')); return s.boxShadow; })()"); m = re.search(r"rgba?\((\d+), (\d+), (\d+)\) 0px -(\d+)px 0px 0px inset", bar)
                check(f"{n}_{view}_ochre_bar_under_the_view", bool(m) and int(m[4]) >= 3 and int(m[1]) > 190 and 60 < int(m[2]) < 170 and int(m[3]) < 80, bar)
                await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(450)
                if await pg.evaluate("!document.querySelector('#optPanel').hidden"):
                    await screen(pg, f"{n}_{view}_layers", look, taller=8)
                    if view == "gray":
                        if k not in ("wide",): await rule(pg, '#optPanel', f"{n}_layers_panel", look)
                        on = await pg.evaluate("[...document.querySelectorAll('#tempOpts button.on, #dayBar .seg button.on')].filter(e => e.getClientRects().length).map(e => [e.innerText, getComputedStyle(e).boxShadow])"); check(f"{n}_ochre_bar_under_what_is_on", len(on) >= 3 and all("inset" in s and " -" in s for _, s in on), on)
                    await pg.evaluate("document.querySelector('#optClose').click()"); await pg.wait_for_timeout(300)
            await pg.evaluate("(b => b.getAttribute('aria-pressed') !== 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(450)
            up(await pg.evaluate("[...document.querySelectorAll('#optPanel .scrolls button')].filter(e => e.getClientRects().length).length > 5"), f"{n}_bottom_switches"); await screen(pg, f"{n}_bottom_layers", look, taller=8); await pg.evaluate("document.querySelector('#optClose').click()")   # the bottom's rows of switches, which scroll sideways
            await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(300)
            await pg.evaluate("(b => b.getClientRects().length && b.getAttribute('aria-expanded') !== 'true' && b.click())(document.querySelector('#btnFc'))"); await pg.wait_for_timeout(300)   # the days are folded behind the Forecast button
            if up(await pg.evaluate("[...document.querySelectorAll('.wbday')].some(e => e.getClientRects().length > 0)"), f"{n}_days"):
                await screen(pg, f"{n}_forecast", look)
                await pg.evaluate("[...document.querySelectorAll('.wbday')].find(e => e.getClientRects().length).click()"); await pg.wait_for_timeout(400); await screen(pg, f"{n}_days", look); await pg.evaluate("[...document.querySelectorAll('.wbday')].find(e => e.getClientRects().length).click(); document.querySelector('#btnFc').click()"); await pg.wait_for_timeout(200)
            await pg.evaluate("document.querySelector('#crAll').click()"); await pg.wait_for_timeout(300); await screen(pg, f"{n}_credits", look); await pg.evaluate("document.querySelector('#crAll').click()")
            for name, ll in (("spot", OPEN), ("shut", SHUT)):
                await at(pg, ll, 10); await pg.evaluate("([a, o]) => { sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }", list(ll)); await pg.wait_for_timeout(800); await screen(pg, f"{n}_{name}", look, taller=8)
                if name == "spot" and k not in ("side", "wide"): await rule(pg, '#readout', f"{n}_spot_panel", look)
            await pg.evaluate("document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(500); await screen(pg, f"{n}_all", look, taller=8); await pg.evaluate("document.querySelector('#readout .x').click()")
            await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(500); await screen(pg, f"{n}_track", look); await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.wait_for_timeout(500); await screen(pg, f"{n}_route", look); await pg.evaluate("document.querySelector('#rbClose').click()")
            await pg.evaluate("sfcT.say('A note to read')"); await pg.wait_for_timeout(200); await screen(pg, f"{n}_note", look)
            await close(ctx, n, errs)

        async def goto(k, look):   # under way: the Go To panel, Layers with the views in it, and Go To hidden
            ctx, pg, errs = await page(SIZES[k], LOOKS[look], place=True); n = f"{k}_{look}_goto"; await at(pg, OPEN, 10); await pg.evaluate("([a, o]) => { sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }", list(OPEN)); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#readout .btn.go').click()"); await pg.wait_for_timeout(900); s = await screen(pg, n, look)
            check(f"{n}_the_go_to_panel_has_the_edge", await pg.evaluate("(e => e && e.getClientRects().length > 0 && parseFloat(getComputedStyle(e).borderBottomWidth) >= 2)(document.querySelector('#navbar'))"), await pg.evaluate("(e => e && [e.hidden, getComputedStyle(e).borderBottom])(document.querySelector('#navbar'))"));
            await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(600)   # the views and their key are inside Layers under way
            check(f"{n}_the_views_are_in_layers", await pg.evaluate("(e => !!e && e.getClientRects().length > 0)(document.querySelector('#optPanel #views'))")); await screen(pg, f"{n}_layers", look, taller=10)
            e = await pg.evaluate("(e => { const s = getComputedStyle(e), q = s.filter.includes('sdnv'); return [q, s.borderTopColor.match(/\\d+/g).slice(0, 3).map(Number), s.boxShadow, s.backgroundImage.slice(0, 80), s.backgroundSize, s.backgroundRepeat, s.backgroundPosition]; })(document.querySelector('#optPanel'))")
            check(f"{n}_layers_side_lines_stay_at_the_sides", all(v == "2px 100%" for v in e[4].split(", ")) and set(e[5].split(", ")) == {"no-repeat"} and e[6].startswith("3px 0"), e[3:])
            if look == "nv": red = [tuple(map(int, c)) for c in re.findall(r"rgb\((\d+), (\d+), (\d+)\)", " ".join(e[2:4]))]; check(f"{n}_layers_edges_are_the_red_of_the_other_panels", e[0] or all(c in ((0, 0, 0), (212, 25, 0)) for c in [tuple(e[1]), *red]), e)
            await pg.evaluate("document.querySelector('#optClose').click(); document.querySelector('#navFull').click()"); await pg.wait_for_timeout(500); up(await pg.evaluate("document.querySelector('#navBack').getClientRects().length > 0"), f"{n}_hidden"); await screen(pg, f"{n}_hidden", look)
            same = await pg.evaluate("[getComputedStyle(document.querySelector('#navBack')).borderTopColor, getComputedStyle(document.querySelector('#navFull span')).borderTopColor, getComputedStyle(document.querySelector('#navFull span')).borderBottomColor]"); check(f"{n}_the_way_back_has_the_course_lines_color", same[0] == same[2], same)
            await close(ctx, n, errs)

        async def anchor(k, look):   # the anchor watch
            ctx, pg, errs = await page(SIZES[k], LOOKS[look], place=True); n = f"{k}_{look}_anchor"; await at(pg, OPEN, 10); await pg.evaluate("(b => { b.hidden = false; document.body.classList.add('anchored'); document.querySelector('#anStatus').textContent = 'Holding: 112 ft from the anchor, 150 ft circle'; })(document.querySelector('#anchorBar'))"); await pg.wait_for_timeout(300)
            up(await pg.evaluate("document.querySelector('#anchorBar').getClientRects().length > 0"), n); await screen(pg, n, look); await close(ctx, n, errs)

        async def tip(k, look):   # a first-visit tip under the label, with its Next and close and then as the last one
            ctx, pg, errs = await page(SIZES[k], LOOKS[look]); n = f"{k}_{look}_tip"
            for last in (False, True):
                await pg.evaluate("last => { const e = document.querySelector('#tipStrip'); e.hidden = false; document.querySelector('.tiptext').textContent = 'Tap the map to see the water there.'; for (const q of ['#tipNext', '#tipClose']) document.querySelector(q).hidden = last; }", last); await pg.wait_for_timeout(200)
                up(await pg.evaluate("document.querySelector('#tipStrip').getClientRects().length > 0"), f"{n}{'_last' if last else ''}"); await screen(pg, f"{n}{'_last' if last else ''}", look)
            await close(ctx, n, errs)

        async def cards(k, look):   # the cards that open over the map: a landing's counts, its bait boat, a new spot, a catch and where it was
            ctx, pg, errs = await page(SIZES[k], LOOKS[look], place=True); n = f"{k}_{look}_card"; await at(pg, (32.72, -117.42), 10); tap = lambda s: pg.evaluate("s => { const e = [...document.querySelectorAll(s)].find(e => e.getClientRects().length); if (e) e.click(); return !!e; }", s)
            for name, press, up in (("landing", ".landicon .lm", "#landCard"), ("bait", "#landCard [data-lbait]", "#baitCard"), ("spot", "#btnSpot", "#spotForm"), ("catch", "#btnCatch", "#logForm"), ("idea", "[data-fb]", "#fbForm")):
                if name == "idea": await tap("#btnLayers"); await pg.wait_for_timeout(400)
                did = await tap(press) if name != "landing" else await pg.evaluate("(e => { if (!e) return false; const b = e.getBoundingClientRect(); for (const t of ['click']) e.dispatchEvent(new MouseEvent(t, { bubbles: true, clientX: b.x + b.width / 2, clientY: b.y + b.height / 2 })); return true; })(document.querySelector('.landicon .lmc'))"); await pg.wait_for_timeout(700)
                if name == "landing":   # one that has a bait boat beside it
                    for i in range(await pg.evaluate("document.querySelectorAll('.landicon .lmc').length")):
                        if await pg.evaluate("!!document.querySelector('#landCard [data-lbait]')"): break
                        await pg.evaluate("i => { const e = document.querySelectorAll('.landicon .lmc')[i]; if (!e) return; const b = e.getBoundingClientRect(); e.dispatchEvent(new MouseEvent('click', { bubbles: true, clientX: b.x + b.width / 2, clientY: b.y + b.height / 2 })); }", i); await pg.wait_for_timeout(500)
                shown = await pg.evaluate("s => !!document.querySelector(s) && document.querySelector(s).getClientRects().length > 0", up); check(f"{n}_{name}_opens", did and shown, [did, shown])
                if name == "catch": await tap("#lfMove"); await pg.wait_for_timeout(250); await tap("#lfWays [data-way='spots']"); await pg.wait_for_timeout(250); await tap("#logForm .chips button:not(.on)"); await pg.wait_for_timeout(200)
                if name == "idea": await tap("#fbKind button:nth-child(2)"); await pg.wait_for_timeout(200)
                if shown: await screen(pg, f"{n}_{name}", look, taller=4); await pg.wait_for_timeout(100)
                if name != "landing": await pg.evaluate("s => { const x = document.querySelector(s).querySelector('.x, [aria-label=\"Close\"]'); if (x) x.click(); }", up); await pg.wait_for_timeout(300)
            await close(ctx, n, errs)

        async def breaks():   # one cream line in a navy channel, on every color the temperature map can take, in both color sets
            for cvd in (False, True):
                ctx, pg, errs = await page((390, 844), {"cvd": cvd, "breaks": True}); n = "breaks_colorblind" if cvd else "breaks"; await at(pg, OPEN, 9)
                l = await pg.evaluate("sfcT.wood.breaks()"); out, inn = [x for x in l if x["color"].lower() == "#111d22"], [x for x in l if x["color"].lower() != "#111d22"]
                check(f"{n}_a_cream_line_in_a_navy_channel", out and len(out) == len(inn) and all(abs(a["weight"] - b_["weight"] - 3) < .01 for a, b_ in zip(out, inn)) and {x["color"].lower() for x in inn} == {"#faf6ee"} and {x["color"].lower() for x in out} == {"#111d22"} and all(x["opacity"] in (0, 1) for x in l) and any(x["opacity"] == 1 for x in l), l[:4])
                check(f"{n}_every_channel_is_drawn_before_any_line", l == out + inn, len(l))
                key = await pg.evaluate("getComputedStyle(document.querySelector('.keystrip i')).backgroundImage"); stops = [[int(v) for v in m] for m in re.findall(r"rgb\((\d+), (\d+), (\d+)\)", key)]
                every = [[a + (b_ - a) * t / 20 for a, b_ in zip(x, y)] for x, y in zip(stops, stops[1:]) for t in range(21)]; worst = min((max(ratio(CREAM, c), ratio(NAVY, c)), c) for c in every) if every else (0, None)
                old = min(ratio((255, 61, 154), c) for c in every) if every else 0
                check(f"{n}_stand_out_3_9_to_1_on_every_color", len(stops) > 4 and worst[0] >= 3.9 and {x["color"].lower() for x in l} == {"#faf6ee", "#111d22"}, [worst, "the pink line it replaces", round(old, 2)])
                im = await shot(pg, n); px = im.load(); got = sum(near(px[x, y], CREAM, 14) for x in range(0, im.width, 2) for y in range(400, 1200, 2)); check(f"{n}_drawn_on_the_map", got > 60, got); await close(ctx, n, errs)

        async def forced():   # a computer's high-contrast mode drops shadows: controls keep an outline there
            ctx, pg, errs = await page(SIZES["wide"]); await pg.emulate_media(forced_colors="active"); await pg.evaluate("document.querySelector('#btnLayers').click()"); await pg.wait_for_timeout(400)
            bare = await pg.evaluate("[...document.querySelectorAll('#opTools button, #optPanel .optrow button')].filter(e => e.getClientRects().length && parseFloat(getComputedStyle(e).borderTopWidth) < 1 && (s => s.outlineStyle === 'none' || parseFloat(s.outlineWidth) < 1)(getComputedStyle(e))).map(e => e.innerText)"); check("forced_controls_keep_an_outline", not bare, bare)
            await pg.keyboard.press("Tab"); ring = await pg.evaluate("""() => { const b = [...document.querySelectorAll('#optPanel .optrow button')].filter(e => e.getClientRects().length), w = e => { const s = getComputedStyle(e); return [s.outlineStyle, parseFloat(s.outlineWidth), parseFloat(s.outlineOffset)]; }; b[1].focus(); return [b[1].matches(':focus-visible'), w(b[1]), w(b[0])]; }""")
            check("forced_the_focused_button_has_its_own_ring", ring[0] and (ring[1][0] == "auto" or ring[1][1] >= 2) and ring[1] != ring[2], ring); await close(ctx, "forced", errs)

        async def boat(k, look):   # the boat's own position: Copy stands out from What's here, as Go to does on a spot
            ctx, pg, errs = await page(SIZES[k], LOOKS[look]); await at(pg, OPEN, 10); n = f"{k}_{look}_boat"
            for name, ago in (("copied", 0), ("old", 45 * 60000)):
                await pg.evaluate("([a, o]) => { sfcT.short.boat(a, o); }", list(OPEN)); await pg.wait_for_timeout(300)
                if ago: await pg.clock.fast_forward(ago); await pg.wait_for_timeout(300)
                await pg.evaluate("document.querySelector('.boat').dispatchEvent(new MouseEvent('click', { bubbles: true }))"); await pg.wait_for_timeout(500)
                if not up(await pg.evaluate("!!document.querySelector('#meGo') && document.querySelector('#meGo').getClientRects().length > 0"), f"{n}_{name}"): break
                await screen(pg, f"{n}_{name}", look, taller=8)
                a, b_ = await pg.evaluate("['#meGo', '#meHere'].map(q => getComputedStyle(document.querySelector(q)).backgroundColor.match(/\\d+/g).slice(0, 3).map(Number))"); check(f"{n}_{name}_the_first_button_stands_out", ratio(a, b_) >= 2, [a, b_])
                await pg.evaluate("document.querySelector('#meX').click()"); await pg.wait_for_timeout(200)
            await close(ctx, n, errs)

        async def edit(k, look):   # changing a saved catch: which one it is, the way to a new one, and the question before a different fish replaces it
            ctx, pg, errs = await page(SIZES[k], LOOKS[look]); n = f"{k}_{look}_edit"; await pg.evaluate(PUT, [SAVED]); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(700)
            await pg.evaluate("sfcT.v036.edit('old')"); await pg.wait_for_timeout(700); up(await pg.evaluate("document.querySelector('#lfOld').getClientRects().length > 0"), f"{n}_which_one"); await screen(pg, f"{n}_open", look)
            d = await pg.evaluate("(s => [s.borderTopColor, s.color, s.backgroundColor])(getComputedStyle(document.querySelector('#lfDelete')))"); check(f"{n}_delete_is_an_outline_in_its_words_color", d[0] == d[1] and d[2] == "rgba(0, 0, 0, 0)", d)
            await pg.evaluate("document.querySelector(\"#lfSpecies [data-s='White seabass']\").click()"); await pg.wait_for_timeout(200); await pg.evaluate("document.querySelector('#lfSave').click()"); await pg.wait_for_timeout(900)
            up(await pg.evaluate("document.querySelector('#lfAsk').getClientRects().length > 0"), f"{n}_question"); await screen(pg, f"{n}_question", look)
            a, b_ = await pg.evaluate("['#lfAskNew', '#lfAskOld'].map(q => getComputedStyle(document.querySelector(q)).backgroundColor.match(/\\d+/g).slice(0, 3).map(Number))"); check(f"{n}_the_first_button_stands_out", ratio(a, b_) >= 2 or look == "nv", [a, b_])
            await close(ctx, n, errs)

        async def winds():   # how strong the wind is, in words on the spot panel, in every look and in the color-blind colors too
            for look in LOOKS:
                for cvd in (False, True):
                    ctx, pg, errs = await page((390, 844), {**LOOKS[look], "cvd": cvd}); n = f"winds_{look}{'_colorblind' if cvd else ''}"; await at(pg, OPEN, 10); await pg.evaluate("([a, o]) => { sfcT.map.fire('click', { latlng: L.latLng(a, o) }); }", list(OPEN)); await pg.wait_for_timeout(700)
                    await pg.evaluate("document.querySelector('#readout .pos').insertAdjacentHTML('afterend', '<p>' + [0, 1, 2, 3].map(i => `<b class=\"w${i}\">w${i} kn</b>`).join(' ') + '</p>')"); s = await pg.evaluate(READ, [FREE, FLUSH, INNER]); w = {x["t"]: round(ratio(x["ink"], x["on"]), 2) for x in s["words"] if re.fullmatch(r"w\d kn", x["t"])}
                    check(f"{n}_read_4_5_to_1", len(w) == 4 and min(w.values()) >= 4.5, w); await close(ctx, n, errs)

        async def bigger():   # text at 130%: the look takes no room from the buttons that were already full
            ctx, pg, errs = await page(SIZES["320"]); await at(pg, OPEN, 9); await pg.evaluate("for (const e of document.querySelectorAll('#waterBtns *, #modes *')) { const s = parseFloat(getComputedStyle(e).fontSize); e.dataset.f = s * 1.3; } for (const e of document.querySelectorAll('[data-f]')) e.style.fontSize = e.dataset.f + 'px'")
            js = "[...document.querySelectorAll('.wbon')].map(e => { const b = e.getBoundingClientRect(), r = [...e.children].map(c => c.getBoundingClientRect()); return Math.round(10 * Math.max(0, b.top - Math.min(...r.map(x => x.top)), Math.max(...r.map(x => x.bottom)) - b.bottom)) / 10; })"
            new = await pg.evaluate(js); await pg.evaluate(OFF, False); old = await pg.evaluate(js); check("bigger_text_cut_no_more_than_before", all(a <= b_ for a, b_ in zip(new, old)), [new, old]); await close(ctx, "bigger", errs)

        async def closed():   # hatched red where no fishing is allowed; the limited areas keep their dashed purple line
            for look in LOOKS:
                ctx, pg, errs = await page((390, 844), {**LOOKS[look], "mpa": True}); a = await pg.evaluate("sfcT.wood.areas()"); no, some = [x for x in a if x["noTake"]], [x for x in a if not x["noTake"]]
                check(f"closed_{look}_red_outline_kept_and_hatched", no and all(x["color"] == "#d61f45" and x["weight"] == 2.2 and not x["dash"] and x["hatched"] for x in no), no[:2])
                check(f"closed_{look}_limited_areas_as_before", some and all(x["color"] == "#7b2ff7" and x["weight"] == 1.8 and x["dash"] == "6 5" and not x["hatched"] and x["fill"] == .07 for x in some), some[:2])
                await at(pg, SHUT, 13); im = await shot(pg, f"closed_{look}"); w, h = im.size; box = im.crop((w // 2 - 60, h // 2 - 60, w // 2 + 60, h // 2 + 60)); red = [r - (g + b_) / 2 for r, g, b_ in box.getdata()]; hi, lo = sorted(red)[-len(red) // 12], sorted(red)[len(red) // 4]
                check(f"closed_{look}_the_hatching_shows", hi - lo > (45 if look != "nv" else 25), [round(hi), round(lo)])
                await pg.mouse.move(195, 420); await pg.mouse.down(); await pg.mouse.move(255, 380, steps=6); await pg.mouse.up(); await pg.wait_for_timeout(700); im = await shot(pg, f"closed_{look}_moved"); box = im.crop((w // 2 + 60, h // 2 - 140, w // 2 + 180, h // 2 - 20)); red = sorted(r - (g + b_) / 2 for r, g, b_ in box.getdata()); check(f"closed_{look}_still_drawn_after_a_drag", red[-len(red) // 12] - red[len(red) // 4] > (45 if look != "nv" else 25), [round(red[-len(red) // 12]), round(red[len(red) // 4])])
                rings = await pg.evaluate("[true, false].map(old => { const e = document.querySelector('.landicon .lm').cloneNode(true); e.classList.toggle('old', old); document.querySelector('.landicon').append(e); const c = getComputedStyle(e.querySelector('.lmc')).borderTopColor; e.remove(); return c; }).map(c => c.match(/\\d+/g).map(Number))"); check(f"closed_{look}_an_old_counts_ring_is_gray", ratio(rings[0], rings[1]) >= 3, rings); await close(ctx, f"closed_{look}", errs)

        async def words():   # the tips and the key speak of what is drawn
            ctx, pg, errs = await page(targets=True); tips = await pg.evaluate("sfcT.wood.tips()"); allt = " ".join(tips.values()); check("words_no_tip_speaks_of_pink", not re.search("pink", allt, re.I), [t for t in tips.values() if re.search("pink", t, re.I)])
            check("words_tips_name_the_break_lines_as_drawn", sum("white lines with dark edges" in t.lower() for t in tips.values()) >= 3, [k for k, t in tips.items() if "white lines" in t.lower()])
            await pg.evaluate("document.querySelector('[data-preset=offshore]').click()"); await pg.wait_for_timeout(500); said = [await pg.evaluate("document.querySelector('#tip').textContent")]; await pg.evaluate("document.querySelector('[data-opt=lBreaks]').click()"); await pg.wait_for_timeout(500); said.append(await pg.evaluate("document.querySelector('#tip').textContent"))
            check("words_the_tip_says_when_breaks_are_off", said[0].startswith("White lines") and "Breaks are off" in said[1] and "Breaks are off" not in said[0], said)
            await pg.evaluate("document.querySelector('[data-preset=bluefin]').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('[data-opt=lBreaks].on').click()"); await pg.wait_for_timeout(500); blue = await pg.evaluate("document.querySelector('#tip').textContent")
            check("words_a_fish_tip_keeps_the_rest", "Bright water is" in blue and "CDFW" in blue and "Breaks are off" in blue and "white lines" not in blue, blue)
            await at(pg, SHUT, 11); await pg.evaluate("document.querySelector('#legend').click()"); await pg.wait_for_timeout(400); sw = await pg.evaluate("(e => e && [e.innerText, getComputedStyle(e.querySelector('i')).backgroundImage])([...document.querySelectorAll('#legend .lg')].find(e => /no fishing/.test(e.innerText)))"); check("words_the_key_shows_the_hatching", sw and "repeating-linear-gradient" in sw[1], sw)
            listed = await pg.evaluate("fetch('sw.js').then(r => r.ok ? r.text() : '').catch(() => '')"); src = listed or open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web', 'sw.js')).read(); check("words_works_with_no_signal", re.search(r"""['"]woodcut\.css['"]""", src), "woodcut.css isn't in sw.js"); await close(ctx, "words", errs)

        jobs = [("breaks", breaks), ("closed", closed), ("words", words), ("winds", winds), ("bigger", bigger), ("forced", forced)] + [(f"chrome_{k}_{l}", (lambda k=k, l=l: chrome(k, l))) for k in SIZES for l in LOOKS if only or os.environ.get('ALL') or (k, l) in GATE] + [(f"goto_{k}_{l}", (lambda k=k, l=l: goto(k, l))) for k, l in (("320", "day"), ("390", "night"), ("390", "nv"), ("side", "sun"))]
        jobs += [(f"cards_{k}_{l}", (lambda k=k, l=l: cards(k, l))) for k, l in (("320", "day"), ("390", "night"), ("390", "nv"), ("side", "sun"), ("wide", "night")) if only or os.environ.get('ALL') or l in ("day", "nv")]
        jobs += [(f"edit_{k}_{l}", (lambda k=k, l=l: edit(k, l))) for k, l in (("320", "day"), ("390", "night"), ("390", "nv"), ("side", "sun")) if only or os.environ.get("ALL") or l in ("day", "nv")]
        jobs += [(f"anchor_{k}_{l}", (lambda k=k, l=l: anchor(k, l))) for k, l in (("320", "day"), ("390", "night"), ("390", "nv"), ("side", "sun")) if only or os.environ.get("ALL") or l in ("day", "nv")]
        jobs += [(f"tip_{k}_{l}", (lambda k=k, l=l: tip(k, l))) for k, l in (("320", "day"), ("390", "night"), ("390", "nv"), ("side", "sun")) if only or os.environ.get("ALL") or l in ("day", "nv")]
        jobs += [(f"boat_{k}_{l}", (lambda k=k, l=l: boat(k, l))) for k, l in (("320", "day"), ("390", "night"), ("390", "nv"), ("side", "sun")) if only or os.environ.get("ALL") or l in ("day", "nv")]
        for name, job in jobs:
            if only and name not in only.split(','): continue
            if not only and not os.environ.get('ALL') and (name.split('_')[0] in PANELS) != (os.environ.get('WOODCUT_PART') == 'panels'): continue
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, str(e)[:500])
        await b.close()
    print(f"{passes} passed, {len(fails)} failed"); sys.exit(1 if fails else 0)
asyncio.run(main())
