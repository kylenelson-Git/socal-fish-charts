"""Third map release (spec: "Less covering the map": top label, map views, first-visit tips; approved by Kyle Dec 22, 2026).
Only a Home button and one label stay at the top; the views and their color key are one small panel under them; tips are one small strip at a time.
    python3 tools/run_gate.py --only test_top_label.py"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('TOP_SHOTS', '/tmp/top-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
H = datetime.timedelta(hours=1)
SIZES = {"320": (320, 568), "375": (375, 667), "390": (390, 844), "430": (430, 932), "side": (844, 390), "side_small": (568, 320), "wide": (1280, 800)}
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
FIRST = "Object.defineProperty(Navigator.prototype, 'webdriver', { get: () => false });"   # the app shows its first-visit tips only to a person
INNER, OUTER = ["PZZ740", "PZZ745"], ["PZZ745"]
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def alert(event, a=-1, b=16, zones=INNER, **more): return {"properties": {"id": f"urn:test:{event}{a}", "event": event, "headline": "test", "description": "* WHAT...West winds 35 to 40 kt.", "geocode": {"UGC": zones}, "onset": (FIX + a * H).isoformat(), "ends": (FIX + b * H).isoformat() if b is not None else None, **more}}
GALE = alert("Gale Warning", b=15.75)   # to Sat 4 AM
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', q = s => [...document.querySelectorAll(s)].filter(vis), box = e => { const b = e.getBoundingClientRect(); return [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)]; };
  const txt = s => q(s).map(e => e.innerText.replace(/\\s+/g, ' ').trim()).join(' | '), W = innerWidth, Hh = innerHeight, one = s => q(s).map(box)[0], wide = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); }; let map = 0, all = 0;
  for (let y = 4; y < Hh; y += 8) for (let x = 4; x < W; x += 8) { all++; const e = document.elementFromPoint(x, y), k = e && e.closest('#legend'); if (e && (e.closest('#map') && !e.closest('.leaflet-control, #hud') || e.id === 'tools' || k && y > k.getBoundingClientRect().bottom + 2)) map++; }   // (map in sight: the gaps between the round buttons and the key's invisible tap area show it)
  const cut = q('#stamp, #stamp *, #modes button, #modes span, .keystrip, .keystrip span, .dnote, #tipStrip, #tipStrip *, #recPill').filter(e => { const a = wide(e), b = e.getBoundingClientRect(); return a.width > b.width + 1 || a.height > b.height + 4; }).map(e => (e.id || e.className || e.tagName) + ':' + e.innerText);
  const st = document.querySelector('#stamp'), over = (x, y) => { const e = document.elementFromPoint(x, y); return e ? (e.closest('[id]') || {}).id : ''; };
  return { W, H: Hh, share: Math.round(100 * map / all), cut, over: document.documentElement.scrollWidth > W, corner: over(3, 3), gap: over(W - 3, 60), home: one('#brandHome'), homeText: txt('#brandHome'), homeName: document.querySelector('#brandHome').getAttribute('aria-label'),
    stamp: one('#stamp'), stampText: txt('#stamp'), stampName: st.getAttribute('aria-label'), warn: st.classList.contains('warn'), adv: st.classList.contains('adv'), lines: q('#stamp b, #stamp small').map(e => [e.tagName, e.innerText.trim(), box(e)]), stampBg: getComputedStyle(st).backgroundColor,
    views: one('#views'), modes: one('#modes'), tabs: q('#modes button').map(e => ({ t: e.innerText.trim(), b: box(e), on: e.classList.contains('on'), tap: (() => { const b = e.getBoundingClientRect(), x = b.left + b.width / 2; let n = 0; for (let y = b.top - 20; y < b.bottom + 20; y++) { const h = document.elementFromPoint(x, y); if (h && e.contains(h)) n++; } return n; })() })), legend: one('#legend'), strip: one('.keystrip'), stripText: txt('.keystrip').replace(/ ?▸$/, ''), key: txt('#legend'), stripHit: q('#legend').map(e => { const b = e.getBoundingClientRect(), x = b.left + b.width / 2; let n = 0; for (let y = b.top - 30; y < b.bottom + 40; y++) { const h = document.elementFromPoint(x, y); if (h && h.closest('#legend')) n++; } return n; })[0],
    notes: txt('.dnote'), noteBox: one('.dnote'), tip: one('#tipStrip'), tipText: txt('#tipStrip'), tipBtn: q('#tipStrip button').map(e => ({ t: e.innerText.trim() || e.getAttribute('aria-label'), b: box(e) })), card: q('#tipsCard').length, rec: one('#recPill'), recText: txt('#recPill'), toast: txt('#toast'), toastBox: one('#toast'),
    tools: q('#tools button').map(box), water: one('#waterBtns'), fcs: one('#fcRow'), dif: one('#difDays'), shelf: one('#wbShelf'), low: one('#low'), opt: one('#optPanel'), read: one('#readout'), route: one('#routebar'), anchor: one('#anchorBar'), nav: one('#navbar'), navParts: q('#navbar .nd, #navbar .nd-steer, #navbar .nd-msg, #navbar .nd-more, #navbar button, #navName').map(e => { const b = box(e), d = document.querySelector('#navDash').getBoundingClientRect(); if (e.closest('#navDash')) { b[1] = Math.max(b[1], d.top); b[3] = Math.min(b[3], d.bottom); } return b; }), wx: one('#wxBar') }; })()"""
CONTRAST = """(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const bgOf = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > .9) return c; } return [255, 255, 255]; };
  return [...document.querySelectorAll('#stamp *, #modes span, #legend *, #tipStrip *, #recPill')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && !/^[■▲△]$/.test(e.textContent.trim())).map(e => { const nv = document.documentElement.dataset.sd === 'nv' && e.closest('#top, #modes, #recPill, #tipStrip'), red = c => { if (!nv) return c; const [r, g, b] = c; return [r + .7152 * g + .0722 * b, .12 * r + .0858 * g + .0087 * b, 0].map(v => Math.min(255, v)); };   /* as Night vision's red filter shows it */ const a = lum(red(rgb(getComputedStyle(e).color))), b = lum(red(bgOf(e))); return [e.id || e.className || e.tagName, e.textContent.trim().slice(0, 30), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(2)]; }).filter(r => r[2] < 4.5); })()"""
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def tall(b, n=44): return bool(b) and b[3] - b[1] >= n and b[2] - b[0] >= n
def clashes(s, skip=()):
    parts = {k: s[k] for k in ("home", "stamp", "views", "tip", "rec", "water", "fcs", "dif", "shelf", "low", "opt", "read", "route", "anchor", "nav", "wx") if s[k] and k not in skip}
    inside = s["rec"] and s["nav"] and "nav" in parts and all(s["nav"][i] <= s["rec"][i] for i in (0, 1)) and all(s["rec"][i] <= s["nav"][i] for i in (2, 3))
    if inside and not any(hit(s["rec"], b) for b in s.get("navParts", [])): parts["nav"] = [parts["nav"][0], parts["nav"][1], parts["nav"][2], s["rec"][1]]   # (on a low screen a recording stands in the big panel's own foot, clear of everything in it)
    parts.update({f"tool{i}": b for i, b in enumerate(s["tools"])}); n = list(parts)
    return [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b]) and {a, b} != {"wx", "low"}] + [k for k, b in parts.items() if b[0] < 0 or b[2] > s["W"] or b[1] < 0 or b[3] > s["H"]]
def neat(s, skip=()): return not clashes(s, skip) and not s["cut"] and not s["over"]
def why(s, skip=()): return [clashes(s, skip), s["cut"], s["over"]]

async def until(pg, js, timeout=9000):   # the app's own security policy refuses Playwright's text-built waits, so ask again and again instead
    for _ in range(timeout // 100):
        if await pg.evaluate(f"() => !!({js})"): return
        await pg.wait_for_timeout(100)
    raise TimeoutError(js[:120])

# The Stop button asks for its second tap within 3 seconds. On a slow computer that can be over before the test's second tap, and then the app rightly asks
# again. So: tap until one tap came while it asked (4 more at most). What stop() returns must be empty: a tap that didn't reach the button, or one that came
# within the 3 seconds and found it no longer asking (by the page's own clock)
TAPS = "() => { window.__taps = []; document.addEventListener('click', e => { const b = document.querySelector('#recPill'); if (b.contains(e.target)) window.__taps.push([performance.now(), b.classList.contains('confirm')]); }, true); }"
async def stop(pg, tap, done):
    for _ in range(5 - done):
        await tap(); done += 1; got = await pg.evaluate("window.__taps")
        if got and got[-1][1]: break
    return ([] if len(got) == done else [f"{done} taps, {len(got)} reached it"]) + [f"no longer asking after {round(b[0] - a[0])} ms" for a, b in zip(got, got[1:]) if not a[1] and not b[1] and b[0] - a[0] < 2900]

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, files=None, fix=FIX, init="", alerts=(), go=True):
            """files: {name: function(json) -> json, or None for a missing file}"""
            touch = vp[0] < 1000
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=touch, has_touch=touch, reduced_motion='reduce', timezone_id='America/Los_Angeles', geolocation={'latitude': 32.95, 'longitude': -117.75}, permissions=['geolocation'])
            seed = "if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', " + json.dumps(json.dumps({"port": 2, "mode": "temps", **(state or {})})) + ");"
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); " + ("" if FIRST in init else "localStorage.setItem('sfc.ver', '\"9.9.9\"'); ") + seed + init)
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=fix)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for name, f in (files or {}).items():
                async def serve(route, _req=None, f=f):
                    if f is None: await route.fulfill(status=404, body=''); return
                    await route.fulfill(status=200, content_type='application/json', body=json.dumps(f(json.loads(await (await route.fetch()).text()))))
                await pg.route(f"**/data/{name}.json", serve)
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps({"type": "FeatureCollection", "updated": fix.isoformat(), "features": list(alerts)})))
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await until(pg, "sfcT.wind ? !!sfcT.wind() : true", timeout=20000); await until(pg, "sfcT.layers.ready()", timeout=20000); await pg.wait_for_timeout(600)
            if go: await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(500)
            return ctx, pg, errs
        async def st(pg, ms=350): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def press(pg, sel, ms=350): await pg.click(sel); return await st(pg, ms)
        async def open_key(pg, ms=350):   # a tap on the water's scale opens its colors, and the whole key is one tap further (approved Dec 2026)
            await pg.click("#legend")
            if await pg.evaluate("!document.querySelector('#tempColors').hidden"): await pg.click("#tempColors [data-key]")
            return await st(pg, ms)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()

        async def sizes(k):
            vp = SIZES[k]; small, side, wide = vp[0] < 360, vp[1] < 500, vp[0] > 1000; mid = 360 <= vp[0] and vp[1] < 700   # (a 375 by 667 phone is between the two the requirement names)
            ctx, pg, errs = await page(vp); s = await st(pg); await shot(pg, f"{k}-start")
            check(f"{k}_home_is_a_44_icon_button", tall(s["home"]) and s["home"][2] - s["home"][0] <= 48 and s["homeText"] == "" and "Home" in s["homeName"], [s["home"], s["homeText"], s["homeName"]])
            long = await pg.evaluate("(() => { const e = document.querySelector('#stamp').cloneNode(true); e.id = ''; e.style.cssText = 'position:fixed;visibility:hidden;width:max-content;max-width:none;font-size:14px;font-weight:600'; (e.querySelector('.sl b') || e.querySelector('.sl')).textContent = 'Temps Dec 9 · 2 days old · buoys Fri 10:56 AM'; document.querySelector('#top').append(e); const w = e.getBoundingClientRect().width; e.remove(); return w; })()")   # wider system letters leave no room for the buoys' time on a 430 phone
            check(f"{k}_one_label_with_the_data_age", tall(s["stamp"]) and s["stamp"][3] - s["stamp"][1] <= 46 and "Temps Dec 9 · 2 days old" in s["stampText"] and ("buoys Fri" in s["stampText"]) == (vp[0] >= 430 and long <= vp[0] - 62) and not s["warn"], [s["stamp"], s["stampText"], long])
            check(f"{k}_map_shows_to_the_top_edge", s["corner"] == "map" and (wide or s["gap"] == "map"), [s["corner"], s["gap"]])
            check(f"{k}_views_and_key_are_one_panel", s["views"] and s["strip"] and s["views"][0] <= s["strip"][0] and s["strip"][2] <= s["views"][2] and s["strip"][3] <= s["views"][3] and s["views"][2] - s["views"][0] <= (400 if side else min(560, vp[0] - 16)) and s["views"][3] - s["views"][1] <= (76 if side else 56) and [t["t"] for t in s["tabs"]] == ["Chart", "Bottom", "Satellite", "Wind"] and all(t["tap"] >= 44 and t["b"][2] - t["b"][0] >= 44 for t in s["tabs"]), [s["views"], s["strip"], s["tabs"]])
            check(f"{k}_key_strip_names_the_water", s["stripText"].startswith("Water temp") and s["stripText"].endswith("°F") and s["strip"][3] - s["strip"][1] <= (40 if side else 24), [s["stripText"], s["strip"]])
            check(f"{k}_key_strip_takes_a_44_tap", s["stripHit"] >= 44, s["stripHit"])
            check(f"{k}_start_neat", neat(s), why(s))
            if not side: check(f"{k}_share_with_one_view", s["share"] >= (70 if small else 75 if mid else 80), s["share"])
            for m in ("chart", "gray", "sat", "wind"):
                await pg.evaluate("m => { document.querySelector(`#modes [data-mode=${m}]`).click(); }", m); s = await st(pg, 500); check(f"{k}_{m}_neat", neat(s), why(s))
                if not side: check(f"{k}_{m}_share", s["share"] >= (70 if small else 75 if mid else 80) - (8 if m == "wind" else 0), s["share"])   # (Wind adds its hours along the bottom)
                if m == "wind": await shot(pg, f"{k}-wind")
            await pg.evaluate("document.querySelector('#modes [data-mode=gray]').click()")
            s = await open_key(pg); await shot(pg, f"{k}-key-open"); check(f"{k}_open_key_neat", s["legend"][3] - s["legend"][1] > 30 and not [c for c in clashes(s) if not (isinstance(c, tuple) and "water" in c)] and s["legend"][3] <= (s["water"] or s["low"])[1], [s["legend"], s["water"], why(s)]); await press(pg, "#legend")
            s = await press(pg, "#btnLayers", 500); await shot(pg, f"{k}-layers"); check(f"{k}_layers_neat", neat(s), why(s))
            if not side:
                least = 35 if small else 48 if mid else 60; row = await pg.evaluate("!!document.querySelector('#mqOpen')") and 100 * 52 / vp[1]   # "Water that matches" has one row of its own there (spec: Better maps than the rivals), and may cost no more than that
                sea = await pg.evaluate("""() => {
                  const el = document.querySelector('#seaOpt:not([hidden])');
                  if (!el) return null;
                  const panel = document.querySelector('#optPanel'), box = panel.getBoundingClientRect();
                  const fits = e => {
                    const r = e.getBoundingClientRect(), text = document.createRange();
                    text.selectNodeContents(e);
                    const t = text.getBoundingClientRect();
                    return e.innerText.trim() && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility === 'visible' &&
                      r.left >= box.left && r.right <= box.right && r.top >= box.top && r.bottom <= box.bottom &&
                      t.left >= r.left - 1 && t.right <= r.right + 1 && t.top >= r.top - 1 && t.bottom <= r.bottom + 1;
                  };
                  return {height: panel.offsetHeight, button: fits(el.querySelector('button')), note: fits(el.querySelector('div'))};
                }""")
                if sea:
                    # Minimum map percentages with Sea height, with and without Water that matches.
                    # The panel may grow by 58 px. STATE samples every 8 px, then rounds to a percent.
                    floors = {320: (14, 23), 375: (30, 38), 390: (46, 52), 430: (47, 53), 1280: (45, 52)}
                    both = s["share"]
                    await pg.evaluate("document.querySelector('#mqOpen')?.style.setProperty('display', 'none')")
                    alone = (await st(pg))["share"]
                    await pg.evaluate("document.querySelector('#mqOpen')?.style.removeProperty('display')")
                    cost = sea["height"] - await pg.evaluate("""() => {
                      document.querySelector('#seaOpt').style.setProperty('display', 'none', 'important');
                      return document.querySelector('#optPanel').offsetHeight;
                    }""")
                    check(f"{k}_sea_height_fits", sea["button"] and sea["note"] and 0 < cost <= 58, [sea, cost])
                    s = await st(pg)
                check(f"{k}_share_with_layers_and_the_match_row", s["share"] >= least - row - .5, [s["share"], least, row]); await pg.evaluate("document.querySelector('#mqOpen')?.style.setProperty('display', 'none')"); plain = await st(pg)
                await pg.evaluate("document.querySelector('#mqOpen')?.style.removeProperty('display')"); check(f"{k}_share_with_layers", plain["share"] >= least, plain["share"])
                if sea:
                    await pg.evaluate("document.querySelector('#seaOpt').style.removeProperty('display')")
                    match_min, alone_min = floors[vp[0]]
                    loss = (100 * (cost + 8) + vp[1] - 1) // vp[1]  # one sampling step, rounded up
                    check(f"{k}_share_with_sea_height_and_match", both >= max(match_min, s["share"] - loss), [both, s["share"], loss])
                    check(f"{k}_share_with_sea_height", alone >= max(alone_min, plain["share"] - loss), [alone, plain["share"], loss])
            await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); await st(pg)
            await pg.evaluate("void sfcT.map.fire('click', { latlng: { lat: 32.95, lng: -117.75 } })"); s = await st(pg, 700); await shot(pg, f"{k}-spot"); check(f"{k}_spot_neat", s["read"] and neat(s), why(s))
            if not side: check(f"{k}_share_with_a_spot", s["share"] >= (55 if small else 55 if mid else 65), s["share"])
            await close(ctx, k, errs)

        async def gale(k):
            vp = SIZES[k]; ctx, pg, errs = await page(vp, alerts=[GALE]); s = await st(pg, 600); await shot(pg, f"{k}-gale"); L = s["lines"]
            check(f"{k}_warning_first_age_second", s["warn"] and len(L) == 2 and L[0][0] == "B" and L[0][1] == "Gale warning to Sat 4 AM" and L[1][0] == "SMALL" and "Temps Dec 9" in L[1][1] and "2 days old" in L[1][1] and L[1][2][1] >= L[0][2][3] - 1, L)
            check(f"{k}_label_stays_44_and_neat", s["stamp"][3] - s["stamp"][1] <= 46 and neat(s), [s["stamp"], why(s)])
            await pg.evaluate("sfcT.say('Night screen: it is dark out, so the app went dark. The map keeps its colors.', 4000)"); t = await st(pg, 200); await shot(pg, f"{k}-gale-note"); check(f"{k}_a_note_leaves_the_warning_in_sight", t["toastBox"] and not hit(t["toastBox"], t["stamp"]) and not hit(t["toastBox"], t["views"]), [t["toastBox"], t["stamp"], t["views"]])
            check(f"{k}_label_says_it_all_aloud", "Gale warning" in s["stampName"] and "Temps Dec 9" in s["stampName"], s["stampName"])
            await pg.click("#stamp"); await pg.wait_for_timeout(700); t = await pg.evaluate("(() => { const e = document.querySelector('#hpage:not([hidden])') || document.querySelector('#sheet'); return e.innerText; })()"); await shot(pg, f"{k}-gale-open")
            check(f"{k}_a_tap_opens_both_in_full", "gale warning" in t.lower() and "Sat, Dec 12, 4:00 AM" in t and "Temps Dec 9" in t and "2 days old" in t, t[:900])
            await close(ctx, f"{k}_gale", errs)

        async def words():   # what the label says, at the smallest width: never cut, never more certain than the warning is
            async def one(name, alerts, want, no=(), files=None, state=None, lines=2, hrs=0):
                for k in ("320", "390"):
                    ctx, pg, errs = await page(SIZES[k], alerts=alerts, files=files, state=state); s = await st(pg, 600); await shot(pg, f"{k}-words-{name}"); t = " | ".join(x[1] for x in s["lines"]) or s["stampText"]
                    check(f"{k}_{name}_says", all(w in t for w in want) and not any(w in t for w in no), t); check(f"{k}_{name}_neat", neat(s) and s["stamp"][3] - s["stamp"][1] <= 62, [s["stamp"], why(s)]); await close(ctx, f"{k}_{name}", errs)
            await one("later", [alert("Gale Warning", 5.75, 20)], ["Gale warning from 6 PM", "Temps Dec 9"], [" to "])
            await one("longest", [alert("Hurricane Force Wind Warning", 5.75, 40, OUTER)], ["Hurricane force wind warning", "offshore", "from 6 PM", "Temps Dec 9"])
            await one("maybe", [alert("Hazardous Seas Warning", -1, 20, certainty="Possible")], ["May apply", "Hazardous seas warning", "Temps Dec 9"], [" to "])
            await one("no_end", [alert("Gale Warning", -1, None)], ["Gale warning", "Temps Dec 9"], [" to "])
            await one("two_in_a_row", [alert("Gale Warning", -1, 5.75), alert("Gale Warning", 5.75, 15.75)], ["Gale warning to Sat 4 AM"])
            await one("goes_on_offshore_only", [alert("Gale Warning", -1, 5.75), alert("Gale Warning", 5.75, 15.75, OUTER)], ["Gale warning", "Temps Dec 9"], [" to ", "Sat"])
            # an end time is given only when nothing else for the harbor's waters is still to come or lasts longer: the label never sounds clearer than the bulletins
            for n, first, then in (("a_storm_follows", ("Gale Warning", -1, 5.75), ("Storm Warning", 5.75, 20)), ("a_storm_starts_inside_it", ("Gale Warning", -1, 15.75), ("Storm Warning", 2, 10, OUTER)), ("rough_seas_last_longer", ("Gale Warning", -1, 5.75), ("Hazardous Seas Warning", -1, 20)),
                                   ("it_gets_worse_at_the_end", ("Small Craft Advisory", -1, 13), ("Gale Warning", 13, 20)), ("another_two_hours_later", ("Gale Warning", -1, 5.75), ("Gale Warning", 7.75, 20)), ("no_known_end_beside_it", ("Gale Warning", -1, 5.75), ("Hazardous Seas Warning", -1, None))):
                await one(n, [alert(*first), alert(*then)], ["Gale warning" if "Gale" in first[0] else "Small craft advisory", "Temps Dec 9"], [" to "])
            await one("maybe_more_follows", [alert("Gale Warning", -1, 5.75), alert("Gale Warning", 5.75, 20, certainty="Possible")], ["Gale warning", "Temps Dec 9"], [" to "])
            await one("a_smaller_one_ends_first", [alert("Gale Warning", -1, 15.75), alert("Small Craft Advisory", -1, 5.75)], ["Gale warning to Sat 4 AM"])
            await one("elsewhere_doesnt_count", [alert("Gale Warning", -1, 15.75), alert("Storm Warning", -1, 20, ["PZZ650"])], ["Gale warning to Sat 4 AM"])
            await one("small_craft", [alert("Small Craft Advisory", -1, 15.75)], ["Small craft advisory", "Temps Dec 9"])
            def late(d): d["stats"]["fromSharp"] = "2026-12-05"; return d
            await one("old_map_and_gale", [GALE], ["Gale warning to Sat 4 AM", "Temps Dec 5", "6 days old"], files={"app": late})
            await one("old_map", [], ["Temps Dec 5", "6 days old"], files={"app": late})
            ctx, pg, errs = await page(SIZES["320"], alerts=[GALE]); await pg.evaluate("sfcT.layers.day(0)"); s = await st(pg, 900); await shot(pg, "320-words-day-back")
            check("a_day_back_is_named_under_a_warning", len(s["lines"]) == 2 and "Gale warning" in s["lines"][0][1] and "Satellite map" in s["lines"][1][1] and "Dec" in s["lines"][1][1], s["lines"]); check("day_back_neat", neat(s), why(s))
            await pg.evaluate("sfcT.layers.day(null)"); await close(ctx, "day_back", errs)
            for k in ("320", "390"):
                ctx, pg, errs = await page(SIZES[k], alerts=[GALE], init="document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.webkitTextSizeAdjust = '135%'; });"); s = await st(pg, 900); await shot(pg, f"{k}-larger-text"); check(f"{k}_larger_text_neat", neat(s, ('low',)), why(s)); await close(ctx, f"{k}_larger", errs)
            # a phone turned while it's open: the label fits its new width
            ctx, pg, errs = await page(SIZES["430"], alerts=[alert("Hurricane Force Wind Warning", 5.75, 40, OUTER)]); await st(pg); await pg.set_viewport_size({"width": 320, "height": 568}); s = await st(pg, 700); check("narrower_later_neat", neat(s), why(s)); await close(ctx, "narrower", errs)

        async def second():   # what the second fresh review found
            # text made larger while the app is open
            for k in ("320", "side"):
                ctx, pg, errs = await page(SIZES[k], alerts=[GALE]); await st(pg); await pg.evaluate("document.documentElement.style.webkitTextSizeAdjust = '150%'"); s = await st(pg, 700); await shot(pg, f"{k}-larger-later"); check(f"{k}_larger_text_while_open_is_not_cut", not s["cut"], why(s))
                widths = await pg.evaluate("""() => {
                  const row = document.querySelector('#modes');
                  return [row.clientWidth, row.scrollWidth];
                }""")
                check(f"{k}_larger_view_buttons_fit_row", widths[0] > 0 and widths[1] <= widths[0] + 1, widths)
                await close(ctx, f"{k}_larger_later", errs)
            # the folded key's name says what the strip shows
            ctx, pg, errs = await page(alerts=[], state={"cur": "now"}); await pg.click("#btnTemps"); await pg.click("#modes [data-mode=chart]"); await st(pg, 700); n = await pg.evaluate("document.querySelector('#legend').getAttribute('aria-label')"); check("the_key_says_the_arrow_colors_aloud", "blue under half a knot" in n and "Tap to open" in n, n)
            # (the note is set and read in one step: a map picture that lands in between sets its own, as on a slow machine)
            await pg.evaluate("sfcT.layers.pick('cur', 5)" if await pg.evaluate("!!sfcT.layers.pick") else "void 0"); await pg.evaluate("sfcT.layers.S.mode = 'gray'; sfcT.layers.apply(); 0"); await st(pg, 400); n = await pg.evaluate("sfcT.layers.detail('Backup map'), [document.querySelector('#legend').getAttribute('aria-label'), document.querySelector('.keystrip em') && document.querySelector('.keystrip em').innerText, document.querySelector('.dnote') && document.querySelector('.dnote').innerText]")
            check("the_key_says_its_notes_aloud", all(x in n[0] for x in n[1:] if x) and any(n[1:]), n); await close(ctx, "key_aloud", errs)
            ctx, pg, errs = await page(state={"cur": "off"}); await pg.click("#btnTemps"); await pg.click("#modes [data-mode=chart]"); s = await st(pg, 700); n = await pg.evaluate("document.querySelector('#legend').getAttribute('aria-label')"); check("the_folded_key_names_the_no_fishing_red", "no fishing" in s["stripText"] and "no fishing" in n and neat(s), [s["stripText"], n, why(s)])
            n = await pg.evaluate("[document.querySelector('#stamp').getAttribute('aria-label'), [...document.querySelectorAll('#modes button')].map(b => [b.getAttribute('role'), b.getAttribute('aria-selected')])]"); check("the_label_says_the_age_aloud_with_no_warning", "Temps Dec 9" in n[0], n[0]); check("the_views_say_which_is_on", [x[0] for x in n[1]] == ["tab"] * 4 and [x[1] for x in n[1]] == ["true", "false", "false", "false"], n[1]); await close(ctx, "aloud", errs)
            # a long recording on its side: Stop stays off the numbers
            for k in ("320", "side", "side_small"):
                ctx, pg, errs = await page(SIZES[k], alerts=[GALE]); await pg.evaluate("document.querySelector('#btnTrack').click()"); await st(pg, 700); await pg.evaluate("sfcT.track.set({ start: Date.now() - 11 * 3600e3 - 3e3, dist: 136.34, lastKn: 22 })"); await pg.evaluate("document.querySelector('#toast').hidden = true"); s = await st(pg, 100); await shot(pg, f"{k}-long-recording")
                g = await pg.evaluate("(() => { const p = document.querySelector('#recPill'), r = document.createRange(); r.selectNodeContents(p.firstChild); return p.querySelector('b').getBoundingClientRect().left - r.getBoundingClientRect().right; })()"); check(f"{k}_a_long_recording_keeps_its_numbers", g >= 2 and "11:00" in s["recText"] and "136" in s["recText"] and "22.0 kn" in s["recText"] and neat(s), [g, s["recText"], why(s)]); await close(ctx, f"{k}_long_recording", errs)
            # the longest warning beside a recording on the smallest phone sideways: a tapped spot's panel stays below the label
            ctx, pg, errs = await page(SIZES["side_small"], alerts=[alert("Hurricane Force Wind Warning", 11.5, 40, OUTER, certainty="Possible")]); await pg.evaluate("document.querySelector('#btnTrack').click(); void sfcT.map.fire('click', { latlng: { lat: 32.95, lng: -117.75 } })"); await st(pg, 700); await pg.evaluate("document.querySelector('#toast').hidden = true; document.querySelector('#rdMore').click()"); s = await st(pg, 700); await shot(pg, "side_small-longest-spot"); check("a_tall_label_leaves_the_spot_panel", s["read"] and not hit(s["read"], s["stamp"]), [s["read"], s["stamp"]]); await close(ctx, "longest_spot", errs)
            # the last tip hands the keyboard back to the map
            ctx, pg, errs = await page(init=FIRST); await st(pg, 1500)
            for _ in range(5): await pg.focus("#tipNext"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(150)
            n = await pg.evaluate("document.activeElement.id"); check("the_last_tip_hands_the_keyboard_to_the_map", n == "map", n); await close(ctx, "tip_focus", errs)
            # warnings that couldn't be checked never look like none
            ctx, pg, errs = await page(go=False); await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.abort()); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.evaluate("document.querySelector('#mapTile').click()"); s = await st(pg, 2500); await shot(pg, "warnings-not-checked"); check("unchecked_warnings_are_said", "Warnings not checked" in s["stampText"] and "Temps Dec 9" in s["stampText"] and s["adv"] and "couldn’t be checked" in s["stampName"] and neat(s), [s["stampText"], s["stampName"], why(s)]); await close(ctx, "not_checked", errs)

        async def safe():   # an iPhone's cut-outs: nothing at the top or the sides stands in them
            for k, t, r, bt, l in (("390", 47, 0, 34, 0), ("320", 47, 0, 34, 0), ("side", 0, 47, 21, 47), ("side_small", 0, 44, 21, 44)):
                inset = f"document.addEventListener('DOMContentLoaded', () => {{ const s = document.documentElement.style; s.setProperty('--safe-t', '{t}px'); s.setProperty('--safe-r', '{r}px'); s.setProperty('--safe-b', '{bt}px'); s.setProperty('--safe-l', '{l}px'); }});"
                ctx, pg, errs = await page(SIZES[k], alerts=[GALE], init=inset); await pg.evaluate("document.querySelector('#btnTrack').click()"); await st(pg, 900); await pg.evaluate("document.querySelector('#toast').hidden = true"); s = await st(pg); await shot(pg, f"{k}-safe")
                out = [n for n in ("home", "stamp", "views", "rec", "water") if s[n] and (s[n][0] < l or s[n][1] < t or s[n][2] > s["W"] - r)] + [b for b in s["tools"] if b[2] > s["W"] - r]; check(f"{k}_nothing_in_the_cut_outs", not out and all(s[n] for n in ("home", "stamp", "views", "rec", "water")) and neat(s), [out, why(s)]); await close(ctx, f"{k}_safe", errs)

        async def fonts():   # another machine's system font is wider: words may take another line, and none is cut or covered
            wide = "document.addEventListener('DOMContentLoaded', () => { document.body.style.fontFamily = 'DejaVu Sans'; });"
            for k in ("320", "390", "side_small"):
                for n, al in (("plain", []), ("gale", [GALE])):
                    ctx, pg, errs = await page(SIZES[k], alerts=al, init=wide, state={"cur": "now"}); s = await st(pg, 700); await shot(pg, f"{k}-wide-font-{n}"); check(f"{k}_{n}_wide_font_neat", neat(s) and "Temps Dec 9 · 2 days old" in s["stampText"], [s["stampText"], why(s)])
                    await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); s = await st(pg, 600); check(f"{k}_{n}_wide_font_wind_neat", neat(s), why(s)); await close(ctx, f"{k}_{n}_wide", errs)

        async def key():
            ctx, pg, errs = await page(); s = await st(pg)
            await press(pg, "#legend"); check("a_tap_on_the_waters_scale_opens_its_colors", await pg.evaluate("!document.querySelector('#tempColors').hidden && sfcT.layers.S.legMini")); await press(pg, "#tempColors [data-close]")
            s = await open_key(pg); o = await pg.evaluate("sfcT.layers.S.legMini"); check("a_tap_opens_the_key", not s["strip"] and "Water temp, °F" in s["key"] and o is False, [s["key"], o])
            s = await press(pg, "#legend"); check("a_tap_folds_it", s["strip"] and "Water temp, °F" not in s["key"], s["key"])
            s = await press(pg, "#btnTemps", 700); await shot(pg, "key-chart"); check("temps_off_the_key_belongs_to_the_view", "Water temp" not in s["stripText"], s["stripText"])
            s = await press(pg, "#modes [data-mode=gray]", 900); await shot(pg, "key-depth"); check("bottom_key_is_depth", s["stripText"].startswith("Depth 30 ") and " ft" in s["stripText"], s["stripText"])
            s = await press(pg, "#modes [data-mode=wind]", 900); check("wind_key_is_the_wind", s["stripText"].startswith("Wind") and s["stripText"].endswith("kn"), s["stripText"])
            await pg.click("#modes [data-mode=gray]"); s = await press(pg, "#btnCur", 900); s = await press(pg, "#btnTemps", 900); await shot(pg, "key-both")
            check("temps_on_over_the_bottom_is_water_temp", s["stripText"].startswith("Water temp"), s["stripText"])
            await pg.click("#btnTemps"); await pg.click("#modes [data-mode=chart]"); s = await st(pg, 700); await shot(pg, "key-currents"); check("currents_alone_give_the_arrow_colors", s["stripText"].startswith("Current") and "kn" in s["stripText"], s["stripText"]); check("currents_key_neat", neat(s), why(s))
            await pg.evaluate("sfcT.layers.S.ov = 'chl'; sfcT.layers.S.temps = true; sfcT.layers.apply()"); await close(ctx, "key", errs)
            for word, say in (("Backup · approx. depths", "Backup"), ("Detail unavailable · try Chart", "No detail"), ("", "")):
                ctx, pg, errs = await page(SIZES["320"], state={"mode": "gray", "temps": False}); await st(pg, 700); s = await pg.evaluate("w => { sfcT.layers.detail(w); return " + STATE + "; }", word); await shot(pg, f"key-{say or 'plain'}")
                check(f"depth_strip_says_{say or 'nothing_more'}", (say in s["stripText"]) if say else ("Backup" not in s["stripText"] and "No detail" not in s["stripText"]), s["stripText"]); check(f"depth_strip_{say or 'plain'}_neat", neat(s), why(s)); await ctx.close()

        async def tips():
            for k in ("320", "390", "side", "side_small"):
                ctx, pg, errs = await page(SIZES[k], init=FIRST); s = await st(pg, 1500); await shot(pg, f"{k}-tip1")
                check(f"{k}_first_visit_shows_one_small_strip", s["tip"] and not s["card"] and s["tip"][3] - s["tip"][1] <= 62 and s["share"] >= (55 if k == "320" else 65 if k == "390" else 0), [s["tip"], s["card"], s["share"], s["tipText"]])
                check(f"{k}_tip_neat_with_44_buttons", neat(s) and len(s["tipBtn"]) == 2 and all(tall(x["b"]) for x in s["tipBtn"]), [why(s), s["tipBtn"]])
                await pg.click("#modes [data-mode=chart]"); s = await st(pg, 400); check(f"{k}_a_view_tip_waits_its_turn", s["tipText"].count("1 of") == 1 and "Chart: " not in s["toast"] + s["tipText"], [s["tipText"], s["toast"]])
                seen = [s["tipText"]]
                for i in range(8):
                    if not s["tip"]: break
                    s = await press(pg, "#tipNext", 250); await shot(pg, f"{k}-tip{i + 2}")
                    if s["tip"]: seen.append(s["tipText"]); check(f"{k}_tip_{i + 2}_neat", neat(s) and s["tip"][3] - s["tip"][1] <= 62, [why(s), s["tip"]])
                check(f"{k}_a_few_tips_then_none", 3 <= len(seen) <= 6 and len(set(seen)) == len(seen) and not s["tip"], seen); check(f"{k}_seen_is_saved", await pg.evaluate("localStorage.getItem('sfc.tipsSeen')") == "1")
                await pg.click("#modes [data-mode=sat]"); s = await st(pg, 400); await shot(pg, f"{k}-view-tip"); check(f"{k}_then_a_view_tip", s["tip"] and "Satellite" in s["tipText"] and not s["tipBtn"] and neat(s), [s["tipText"], why(s)])
                s = await st(pg, 5500); check(f"{k}_and_it_goes_by_itself", not s["tip"], s["tipText"])
                await close(ctx, f"{k}_tips", errs)
            ctx, pg, errs = await page(init=FIRST); await st(pg, 1500); s = await press(pg, "#btnLayers", 500); check("no_tip_while_layers_is_open", s["opt"] and not s["tip"], s["tipText"])
            await pg.evaluate("void sfcT.map.fire('click', { latlng: sfcT.map.getCenter() })"); await st(pg); await pg.evaluate("void sfcT.map.fire('click', { latlng: { lat: 32.95, lng: -117.75 } })"); s = await st(pg, 600); check("no_tip_over_a_spot", s["read"] and not s["tip"], s["tipText"])
            await pg.evaluate("document.querySelector('#readout .x').click()"); s = await st(pg); check("the_tip_comes_back", bool(s["tip"]), s["tipText"])
            await pg.click("#tipClose"); s = await st(pg); check("x_ends_the_tips", not s["tip"] and await pg.evaluate("localStorage.getItem('sfc.tipsSeen')") == "1", s["tipText"])
            await pg.evaluate("document.querySelector('#tipsOpen').click()"); s = await st(pg, 700); check("settings_shows_them_again", s["tip"] and "1 of" in s["tipText"], s["tipText"]); await close(ctx, "tips_more", errs)

        async def running():   # recording keeps its Stop button, and the warning stays with it
            for k in ("320", "390", "side", "side_small"):
                ctx, pg, errs = await page(SIZES[k], alerts=[GALE]); await pg.evaluate("document.querySelector('#btnTrack').click()"); s = await st(pg, 1500); await pg.evaluate("document.querySelector('#toast').hidden = true"); await shot(pg, f"{k}-recording")
                check(f"{k}_recording_and_the_warning_both_show", tall(s["rec"]) and "nm" in s["recText"] and "Stop" in s["recText"] and s["stamp"] and "Gale warning" in s["stampText"], [s["rec"], s["recText"], s["stampText"]]); check(f"{k}_recording_neat", neat(s), why(s))
                await pg.evaluate("void sfcT.map.fire('click', { latlng: { lat: 32.95, lng: -117.75 } })"); s = await st(pg, 700); check(f"{k}_recording_stays_with_a_spot_open", s["rec"] and s["read"] and neat(s), why(s))
                await pg.evaluate("[...document.querySelectorAll('#readout button')].find(b => /Go to/.test(b.innerText)).click()"); s = await st(pg, 1200); s["toastBox"] and check(f"{k}_a_note_covers_neither_the_label_nor_the_stop_button", not hit(s["toastBox"], s["stamp"]), s["toastBox"])
                await shot(pg, f"{k}-recording-steering"); check(f"{k}_steering_keeps_recording_and_the_warning_in_sight", s["nav"] and s["rec"] and s["rec"][3] <= s["low"][1] and "Gale warning" in s["stampText"] and not [c for c in clashes(s) if "rec" in c or "stamp" in c or "home" in c] and not s["cut"], [s["nav"], s["rec"], s["stamp"], why(s)])
                await pg.evaluate(TAPS); await pg.click("#recPill"); s = await st(pg, 100); check(f"{k}_first_tap_asks", "again" in s["recText"] and not s["cut"] and not hit(s["rec"], s["stamp"]), [s["recText"], why(s)]); n = await stop(pg, lambda: pg.click("#recPill"), 1); s = await st(pg, 300); check(f"{k}_second_tap_stops", not s["rec"] and s["stamp"] and not n, [s["recText"], n]); await close(ctx, f"{k}_running", errs)

        async def look(k):
            ctx, pg, errs = await page(state={**LOOKS[k], "cur": "now"}, alerts=[GALE], init=FIRST); s = await st(pg, 1500); await shot(pg, f"look-{k}"); low = await pg.evaluate(CONTRAST); check(f"{k}_words_4_5_to_1", not low, low); check(f"{k}_neat", neat(s), why(s))
            await pg.evaluate("sfcT.layers.S.legMini = false; sfcT.layers.S.mode = 'gray'; sfcT.layers.S.temps = false; sfcT.layers.apply(); document.querySelector('#btnTrack').click()"); await st(pg, 900); await shot(pg, f"look-{k}-open"); low = await pg.evaluate(CONTRAST); check(f"{k}_open_key_words_4_5_to_1", not low, low); await close(ctx, f"look_{k}", errs)

        async def off():   # Home switched off after a fault: the name stays, in its own box, and nothing overlaps
            ctx, pg, errs = await page(SIZES["320"], alerts=[GALE]); await pg.evaluate("sfcHomeOff()"); s = await st(pg, 700); await shot(pg, "home-off"); check("without_home_neat", s["home"] and s["stamp"] and not [c for c in clashes(s) if "home" in c or "stamp" in c or "views" in c], why(s))
            await pg.evaluate("sfcT.say('A note about the map that takes up two lines on a small phone, as some do.', 4000)"); s = await st(pg, 200); check("without_home_a_note_leaves_the_label", s["toastBox"] and not hit(s["toastBox"], s["stamp"]) and not hit(s["toastBox"], s["views"]), [s["toastBox"], s["stamp"]]); await ctx.close()

        REACH = "s => { const e = document.querySelector(s), b = e.getBoundingClientRect(); let n = 0; for (let i = 0; i < 100; i++) { const h = document.elementFromPoint(b.left + b.width * (i % 10 + .5) / 10, b.top + b.height * (Math.floor(i / 10) + .5) / 10); if (h && e.contains(h)) n++; } return n; }"   # how much of a button a finger can reach, in percent
        async def review():   # what the first fresh review found
            fold = "sfcT.layers.S.legMini = false; sfcT.layers.apply()"
            for k in ("320", "390", "side", "side_small", "wide"):
                ctx, pg, errs = await page(SIZES[k], alerts=[GALE], state={"cur": "now"}); s = await st(pg); s = await open_key(pg, 600); await shot(pg, f"{k}-rev-key"); check(f"{k}_open_key_leaves_the_buttons", neat(s), why(s))
                await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.evaluate("document.querySelector('#toast').hidden = true"); s = await st(pg, 700); check(f"{k}_open_key_leaves_the_stop_button", neat(s) and await pg.evaluate(REACH, "#recPill") >= 90, why(s))
                await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.evaluate("document.querySelector('#toast').hidden = true"); s = await st(pg, 700); await shot(pg, f"{k}-rev-key-route"); check(f"{k}_and_with_a_route", s["route"] and neat(s) and await pg.evaluate(REACH, "#recPill") >= 90, why(s)); await pg.evaluate("document.querySelector('#rbClose').click()"); await st(pg)
                await pg.evaluate("void sfcT.map.fire('click', { latlng: { lat: 32.95, lng: -117.75 } })"); await st(pg, 600); await pg.evaluate("document.querySelector('#rdMore').click()"); s = await st(pg, 600); await shot(pg, f"{k}-rev-full-spot"); check(f"{k}_a_full_spot_leaves_the_stop_button", s["read"] and await pg.evaluate(REACH, "#recPill") >= 90 and await pg.evaluate(REACH, "#stamp") >= 90, [s["read"], s["rec"], s["views"]]); await close(ctx, f"{k}_review", errs)
            # a press that lasts over the once-a-second redraw still stops the recording
            ctx, pg, errs = await page(); await pg.evaluate("document.querySelector('#btnTrack').click()"); await st(pg, 600)
            async def long():
                await pg.hover("#recPill b" if await pg.evaluate("!!document.querySelector('#recPill b')") else "#recPill"); await pg.mouse.down(); await pg.wait_for_timeout(1300); await pg.mouse.up(); await pg.wait_for_timeout(100)
            await pg.evaluate(TAPS); n = await stop(pg, long, 0)
            s = await st(pg, 200); check("a_long_press_on_stop_counts", not s["rec"] and not n, [s["recText"], n]); await close(ctx, "long_press", errs)
            # steering: a note covers neither the label nor the Stop button, and larger text keeps Stop on the screen
            for k, al, big in (("320", GALE, 0), ("390", GALE, 0), ("side_small", alert("Hurricane Force Wind Warning", 5.75, 40, OUTER), 0), ("320", GALE, 1)):
                ctx, pg, errs = await page(SIZES[k], alerts=[al], init="document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.webkitTextSizeAdjust = '150%'; });" if big else ""); await pg.evaluate("document.querySelector('#btnTrack').click(); void sfcT.map.fire('click', { latlng: { lat: 32.8, lng: -117.7 } })"); await st(pg, 700)
                await pg.evaluate("[...document.querySelectorAll('#readout button')].find(b => /Go to/.test(b.innerText)).click()"); await st(pg, 900); await pg.evaluate("sfcT.say('You’re at 32°57.000′N 117°45.000′W.', 4000)"); s = await st(pg, 200); n = f"{k}{'_larger_text' if big else ''}"; await shot(pg, f"{n}-rev-steer")
                if not big: check(f"{n}_steering_note_clear_of_label_and_stop", s["toastBox"] and not hit(s["toastBox"], s["stamp"]) and not hit(s["toastBox"], s["rec"]) and s["toastBox"][3] <= s["H"], [s["toastBox"], s["stamp"], s["rec"]])
                check(f"{n}_steering_stop_on_the_screen", s["rec"][3] <= s["H"] - 10 and await pg.evaluate(REACH, "#recPill") >= 90, [s["rec"], s["nav"]]); await close(ctx, f"{n}_steer", errs)
            # a tip gives way to an open key and an open day shelf
            ctx, pg, errs = await page(SIZES["320"], init=FIRST, state={"cur": "now"}); await st(pg, 1500); s = await open_key(pg, 400); check("no_tip_under_an_open_key", not s["tip"] and neat(s), [s["tip"], why(s)]); s = await press(pg, "#legend", 400); check("the_tip_is_back_once_folded", bool(s["tip"]) and neat(s), why(s))
            await press(pg, "#btnFc"); s = await press(pg, "#curDay", 700); check("no_tip_with_the_day_shelf", s["shelf"] and not s["tip"] and neat(s), [s["tip"], why(s)]); await close(ctx, "tip_gives_way", errs)
            # a warning that starts while the app is open stops saying "from"
            ctx, pg, errs = await page(alerts=[alert("Gale Warning", .02, 15.75)]); s = await st(pg); a = s["stampText"]; await pg.clock.run_for(110000); s = await st(pg, 500); check("a_warning_that_has_started_doesnt_say_from", "from 12:16 PM" in a and "Gale warning to Sat 4 AM" in s["stampText"], [a, s["stampText"]])
            # the key opens from a keyboard, and says what it is
            await pg.focus("#legend"); await pg.keyboard.press("Enter"); await st(pg); inside = await pg.evaluate("!!document.activeElement.closest('#tempColors')")
            for _ in range(6):   # (on to its Map key button)
                if await pg.evaluate("document.activeElement.hasAttribute('data-key')"): break
                await pg.keyboard.press("Tab")
            await pg.keyboard.press("Enter"); s = await st(pg); o = await pg.evaluate("[document.activeElement.id, document.querySelector('#legend').getAttribute('aria-expanded')]"); await pg.keyboard.press("Enter"); f = await pg.evaluate("[document.querySelector('#legend').getAttribute('aria-expanded'), document.querySelector('#legend').getAttribute('aria-label')]")
            check("the_key_works_from_a_keyboard", inside and not s["strip"] and o == ["legend", "true"] and f[0] == "false" and "Water temp" in f[1], [o, f]); await close(ctx, "small_ones", errs)

        async def storm(k):   # a tropical storm beside the harbor's warning: the warning, the storm and the data's age each keep a line, and nothing is cut or covered
            def near(d, n=1):
                d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', 'storms_test.json'))); d["built"] = (FIX - H).strftime("%Y-%m-%dT%H:%MZ"); d["storms"][0]["track"].append({"lat": 29.0, "lon": -116.0, "t": "2026-12-14 12:00 PM Mon", "kt": 45, "cls": "Tropical Storm"})
                d["storms"] += [{**d["storms"][0], "id": f"ep9{i}2026", "name": "Weaky", "kind": "Tropical Storm", "kt": 40} for i in range(1, n)]; return d
            vp = SIZES[k]; ctx, pg, errs = await page(vp, alerts=[GALE], files={"storms": near}); s = await st(pg, 600); await shot(pg, f"{k}-storm"); L = s["lines"]
            check(f"{k}_warning_then_storm_then_age", s["warn"] and [x[0] for x in L] == ["B", "B", "SMALL"] and L[0][1].startswith("Gale warning") and L[1][1] == "Hurricane Testy" and "Temps Dec 9" in L[2][1] and all(b[2][1] >= a[2][3] - 1 for a, b in zip(L, L[1:])), L)
            check(f"{k}_storm_label_neat", s["stamp"][3] - s["stamp"][1] <= 62 and neat(s), [s["stamp"], why(s)]); check(f"{k}_storm_said_aloud", 0 <= s["stampName"].find("Gale warning") < s["stampName"].find("Hurricane Testy") < s["stampName"].find("Temps Dec 9"), s["stampName"])
            await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.evaluate("document.querySelector('#toast').hidden = true"); s = await st(pg, 700); await shot(pg, f"{k}-storm-rec"); check(f"{k}_storm_while_recording_neat", len(s["lines"]) == 3 and neat(s), why(s))
            await pg.evaluate("void sfcT.map.fire('click', { latlng: { lat: 32.95, lng: -117.75 } })"); s = await st(pg, 700); await shot(pg, f"{k}-storm-spot"); check(f"{k}_storm_with_a_spot_neat", s["read"] and neat(s), why(s))
            await pg.evaluate("[...document.querySelectorAll('#readout button')].find(b => /Go to/.test(b.innerText)).click()"); s = await st(pg, 900); await shot(pg, f"{k}-storm-goto"); check(f"{k}_storm_with_go_to_neat", s["nav"] and not hit(s["stamp"], s["nav"]) and not s["cut"] and (k in ("side", "side_small") or neat(s)), [s["stamp"], s["nav"], why(s)])   # (the big panel is taller than a sideways phone with or without a storm)
            await close(ctx, f"{k}_storm", errs)
            if k in ("320", "390"):
                ctx, pg, errs = await page(vp, alerts=[alert("Hurricane Force Wind Warning", 5.75, 40, OUTER, certainty="Possible")], files={"storms": lambda d: near(d, 2)}); s = await st(pg, 600); await shot(pg, f"{k}-storm-longest"); t = " | ".join(x[1] for x in s["lines"])
                check(f"{k}_longest_names_in_full", all(w in t for w in ("Hurricane force wind warning", "offshore", "from 6 PM", "may apply", "2 storms: Hurricane Testy", "Temps Dec 9")) and neat(s), [t, why(s)]); await close(ctx, f"{k}_storm_longest", errs)
                for name, look in LOOKS.items():
                    ctx, pg, errs = await page(vp, alerts=[GALE], files={"storms": near}, state=look); await st(pg, 600); await shot(pg, f"{k}-storm-{name}"); low = await pg.evaluate(CONTRAST); check(f"{k}_{name}_storm_words_readable", not low, low); await close(ctx, f"{k}_{name}_storm", errs)

        jobs = [(f"size_{k}", lambda k=k: sizes(k)) for k in SIZES] + [(f"gale_{k}", lambda k=k: gale(k)) for k in SIZES] + [(f"storm_{k}", lambda k=k: storm(k)) for k in SIZES] + [("words", words), ("fonts", fonts), ("key", key), ("tips", tips), ("running", running), ("off", off), ("review", review), ("second", second), ("safe", safe)] + [(f"look_{k}", lambda k=k: look(k)) for k in LOOKS]
        sem = asyncio.Semaphore(5)
        async def run(name, f):
            if only and name not in only.split(','): return
            async with sem:
                try: await f()
                except Exception as e: check(f"{name}_ran", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print('\n'.join(fails)); sys.exit(1 if fails else 0)
asyncio.run(main())
