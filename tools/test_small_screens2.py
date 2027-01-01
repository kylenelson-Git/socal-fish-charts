"""Buttons in sight on small, sideways and wide screens (second bug hunt, Dec 25, 2026: F1, F2, F4, F5, and Make my plan under the bottom bar)
Every catch, group and reading here is invented.
    python3 tools/run_gate.py --only test_small_screens2.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_small_screens2.py)
    SHOTS=folder saves pictures."""
import asyncio, datetime, json, os, re, sys
from playwright.async_api import async_playwright
from still_boxes import still_boxes
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/")
ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
SHOTS = os.environ.get("SHOTS")
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment: 12:15 PM Pacific
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}", flush=True)
GEO = """(() => { const w = []; window.__geo = { go: (a, b) => { for (const [ok] of w.splice(0)) ok({ coords: { latitude: a, longitude: b, accuracy: 10, speed: null, heading: null }, timestamp: Date.now() }); }, no: () => { for (const [, no] of w.splice(0)) no && no({ code: 2, message: 'no fix' }); } };
  const g = { getCurrentPosition: (ok, no) => { w.push([ok, no]); }, watchPosition: () => 1, clearWatch: () => {} }; Object.defineProperty(navigator, 'geolocation', { configurable: true, get: () => g }); })();"""
TIDES = {"predictions": [{"t": f"2026-12-{d} {h}", "v": v, "type": k} for d in range(10, 16) for h, k, v in (("00:12", "L", "1.1"), ("06:36", "H", "5.9"), ("13:36", "L", "-0.8"), ("20:06", "H", "3.7"))]}
PUT = """es => new Promise(r => { const o = indexedDB.open('sfc', 1); o.onupgradeneeded = () => { const d = o.result; if (!d.objectStoreNames.contains('log')) d.createObjectStore('log', { keyPath: 'id' }); if (!d.objectStoreNames.contains('photos')) d.createObjectStore('photos'); };
  o.onsuccess = () => { const tx = o.result.transaction('log', 'readwrite'); for (const e of es) tx.objectStore('log').put(e); tx.oncomplete = () => { o.result.close(); r(1); }; }; })"""
# HIT(element): the whole button is on the screen and a finger anywhere on it lands on it
HIT = """const HIT = e => { if (!e || !e.checkVisibility()) return false; const r = e.getBoundingClientRect(); if (r.top < 0 || r.left < 0 || r.bottom > innerHeight || r.right > innerWidth) return false;
  return [.06, .5, .94].every(x => [.1, .5, .9].every(y => { const t = document.elementFromPoint(r.left + r.width * x, r.top + r.height * y); return !!t && (t === e || e.contains(t)); })); };"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(vp=(390, 844), look='day', path='index.html', store=None, log=None, zoom=100, spots_off=False):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', locale='en-US')
            s = {"test": "1", "ver": '"0.36.46"', "portSet": "1", "tipsSeen": "1", "lastBackup": str(int(FIX.timestamp() * 1000)), "state": json.dumps({"screen": "night" if look == "nv" else look, "nightRed": look == "nv", "port": 0}), **{k: json.dumps(v) for k, v in (store or {}).items()}}
            await ctx.add_init_script(GEO + f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(s)})) localStorage.setItem('sfc.' + k, v); }} catch (e) {{}}")
            if zoom != 100: await ctx.add_init_script("document.addEventListener('DOMContentLoaded', () => { const s = new CSSStyleSheet(); s.replaceSync('html { -webkit-text-size-adjust: %d%%; text-size-adjust: %d%% }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; });" % (zoom, zoom))   # a phone set to larger letters
            pg = await ctx.new_page(); pg.set_default_timeout(15000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            await pg.clock.set_system_time(FIX); await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(json=TIDES, headers={"Access-Control-Allow-Origin": "*"}))
            if spots_off:
                async def sheet(route):
                    original = await route.fetch()
                    script, n = re.subn(r"(pages:\s*\{[^}]*?\bspots:\s*)(?:true|!0)", r"\1false", await original.text())
                    if n != 1: pg.errs.append("Spots switch not found exactly once")
                    await route.fulfill(response=original, body=script)
                await pg.route(BASE + "app.js", sheet)
            if log: await pg.goto(BASE + "licenses.html", timeout=60000); await pg.evaluate(PUT, log)
            await pg.goto(BASE + path, wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await still(pg); return ctx, pg
        still = lambda pg: pg.evaluate("() => document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 700))))")
        async def until(pg, js, ms=15000):
            for _ in range(ms // 100):
                if await pg.evaluate(js): return True
                await pg.wait_for_timeout(100)
            return False
        async def shot(pg, name):
            if SHOTS: await pg.screenshot(path=f"{SHOTS}/3-{name}.png")
        cat = lambda i, sp: {"id": f"c{i}", "v": 1, "t": f"2026-12-0{i}T18:00:00.000Z", "lat": 33.29, "lon": -118.27, "src": "gps", "species": sp, "count": 1, "kept": "released", "size": None, "bait": "", "method": "", "notes": "", "photo": None, "cond": {"live": True, "sst": {"f": 60.5, "day": "2026-12-01"}}}
        fishes = lambda pg: pg.evaluate("() => { " + HIT + " return [...document.querySelectorAll('#lfSpecies .lfgrp button')].filter(HIT).map(b => b.innerText.trim()); }")

        async def s_plan():   # Make my plan, as the form opens for a new user
            for vp in ((375, 647), (375, 667), (360, 640), (390, 844)):
                ctx, pg = await page(vp=vp); await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await pg.evaluate("document.querySelector('#hpage [data-pt=trip]').click()"); await until(pg, "document.querySelector('#planGo').checkVisibility() && document.querySelectorAll('#planDays button').length > 3"); await still(pg)
                r = await pg.evaluate("() => { " + HIT + """ const y = s => { const r = document.querySelector(s).getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom)]; };
                  const all = [...document.querySelectorAll('#planForm :is(button, select, summary, label.trip-water)')].filter(e => e.checkVisibility() && !e.closest('#planDays') && !e.closest('details:not([open]) > :not(summary)'));
                  const texts = [...document.querySelectorAll('#planForm :is(h2, p, label, summary, button)')].filter(e => e.checkVisibility() && e.innerText.trim() && !e.closest('#planDays')).map(e => { const r = e.getBoundingClientRect(); return { t: e.innerText.trim().slice(0, 20), e, r }; });
                  const over = []; for (const a of texts) for (const c of texts) if (a !== c && !a.e.contains(c.e) && !c.e.contains(a.e) && a.e.compareDocumentPosition(c.e) & 4 && Math.min(a.r.right, c.r.right) - Math.max(a.r.left, c.r.left) > 1 && Math.min(a.r.bottom, c.r.bottom) - Math.max(a.r.top, c.r.top) > 1) over.push(a.t + ' / ' + c.t);
                  return { go: HIT(document.querySelector('#planGo')), y: y('#planGo'), bar: y('#hbar'), scrolled: document.querySelector('#hpage').scrollTop, not: all.filter(e => !HIT(e)).map(e => e.id || e.innerText.slice(0, 20)),
                    small: all.filter(e => e.getBoundingClientRect().height < 43.5 || e.getBoundingClientRect().width < 43.5).map(e => e.id || e.innerText.slice(0, 20)), over, note: document.querySelector('#planTripNote').checkVisibility() && document.querySelector('#planTripNote').innerText.trim().length > 20 }; }""")
                check(f"11_make_my_plan_is_in_sight_{vp[0]}x{vp[1]}", r["go"] and r["y"][1] <= r["bar"][0] and r["scrolled"] == 0, r); check(f"11_so_is_everything_else_{vp[0]}x{vp[1]}", not r["not"] and not r["small"] and not r["over"] and r["note"], r); await shot(pg, f"plan-{vp[0]}x{vp[1]}")
                if vp == (375, 647):
                    await pg.evaluate("document.querySelector('#planTrip [data-trip=long]').click()"); o = await pg.evaluate("document.querySelector('#planOffshore').disabled")
                    if not o: await pg.tap('#planOffshore')
                    await pg.wait_for_timeout(300)
                    await still_boxes(pg, ".trip-water", "#planBoat")
                    await shot(pg, "plan-375x647-offshore"); t = await pg.evaluate("""() => { const v = s => { const e = document.querySelector(s); return e.checkVisibility() ? e.getBoundingClientRect() : null; }, a = v('.trip-water'), n = v('#waterNote'), t = v('#planTripNote'), d = v('#planBoat'), hit = (x, y) => !!x && !!y && Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 1;
                      return { hits: [hit(a, n), hit(a, t), hit(n, t), hit(t, d), hit(n, d), hit(a, d)], on: document.querySelector('#planOffshore').checked, note: !!n }; }"""); check("11_with_offshore_on_the_words_stay_apart", not any(t["hits"]), t)
                check(f"11_no_errors_{vp[0]}x{vp[1]}", not pg.errs, pg.errs); await ctx.close()

        async def s_sideways():   # Log a catch held sideways: the fish are there as it opens
            for vp in ((568, 320), (640, 360), (640, 300), (667, 331), (667, 375), (844, 340), (844, 390), (915, 412), (932, 430)):
                for name, log, gps in (("new", None, False), ("new_gps", None, True), ("one_fish_so_far", [cat(1, "Calico bass")], True), ("a_full_log", [cat(i + 1, s) for i, s in enumerate(("Vermilion rockfish", "Spotted bay bass", "Yellowtail", "Halibut", "Bonito"))], True)):
                    ctx, pg = await page(vp=vp, path='index.html#map', log=log, store={"logLast": {"species": log[0]["species"], "kept": "released", "bait": "", "method": "", "unit": "lb"}} if log else None)
                    await pg.evaluate("document.querySelector('#btnCatch').click()"); await until(pg, "!document.querySelector('#logForm').hidden"); await pg.evaluate("__geo.go(33.29, -118.27)" if gps else "__geo.no()"); await still(pg)
                    f = await fishes(pg); r = await pg.evaluate("() => { " + HIT + """ const q = s => document.querySelector(s), t = s => { const r = q(s).getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); }, cut = [...document.querySelectorAll('#logForm :is(#lfTitle, #lfHint, #lfPos, #lfQuick, #lfMove, #lfMore)')].filter(e => e.checkVisibility() && (e.scrollWidth > e.clientWidth + 1 && e.clientWidth || e.scrollHeight > e.clientHeight + 2 && e.clientHeight)).map(e => e.id);
                      const parts = ['#lfTitle', '#lfHint', '#lfPos', '#lfMove', '#lfClose', '#lfMore', '#lfQuick'].map(s => q(s)).filter(e => e.checkVisibility()), over = []; for (const a of parts) for (const c of parts) if (a.id < c.id) { const x = a.getBoundingClientRect(), y = c.getBoundingClientRect(); if (Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 1) over.push(a.id + ' ' + c.id); }
                      return { hint: HIT(q('#lfHint')) && /Tap the fish/.test(q('#lfHint').innerText), hit: ['#lfMove', '#lfMore', '#lfClose', ...(q('#lfQuick').checkVisibility() ? ['#lfQuick'] : [])].filter(s => !HIT(q(s)) || q(s).getBoundingClientRect().height < (s === '#lfClose' ? 38 : 43.5)), cut, over, pos: t('#lfPos'), posT: q('#lfPos').innerText, quick: q('#lfQuick').innerText, form: t('#logForm'), wh: t('.lfwhere') }; }""")
                    check(f"12a_two_fish_in_sight_{vp[0]}x{vp[1]}_{name}", len(f) >= 2, [f, r]); check(f"12a_and_the_rest_{vp[0]}x{vp[1]}_{name}", r["hint"] and not r["hit"] and not r["cut"] and not r["over"], r); await shot(pg, f"catch-{vp[0]}x{vp[1]}-{name}") if vp in ((568, 320), (667, 331), (932, 430)) else None
                    if name == "a_full_log" and len(f) >= 2: await pg.evaluate("s => { window.__f = [...document.querySelectorAll('#lfSpecies .lfgrp button')].find(b => b.innerText.trim() === s).getBoundingClientRect(); }", f[1]); c = await pg.evaluate("[__f.x + __f.width / 2, __f.y + __f.height / 2]"); await pg.touchscreen.tap(*c); ok = await until(pg, "document.querySelector('#logForm').hidden", 6000); check(f"12a_one_tap_saves_it_{vp[0]}x{vp[1]}", ok and f[1] in await pg.evaluate("document.querySelector('#svT').textContent"), f)
                    await ctx.close()
            ctx, pg = await page(vp=(667, 331), path='index.html#map'); await pg.evaluate("document.querySelector('#btnCatch').click()"); await until(pg, "!document.querySelector('#logForm').hidden"); await pg.evaluate("__geo.go(33.29, -118.27)"); await still(pg); await pg.tap('#lfMove'); await pg.wait_for_timeout(300)
            await still_boxes(pg, "#lfWays button", "#lfWays button:last-child")
            w = await pg.evaluate("[...document.querySelectorAll('#lfWays button')].map(b => { b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2))]; })"); check("12a_the_four_ways_to_set_the_place_still_open", len(w) == 4 and all(x[0] >= 120 and x[1] >= 44 and x[2] for x in w), w); await shot(pg, "catch-667x331-ways"); await ctx.close()

        async def s_chat():   # the group chat button on the map has the Home button's plate
            G = {"i": "A" * 22, "k": "B" * 43, "n": "The boat"}
            for look in ('day', 'sun', 'night', 'nv'):
                ctx, pg = await page(look=look, path='index.html#map', store={"crews": [G], "crewMe": "Ann"}); ok = await until(pg, "document.querySelector('#hchat') && document.querySelector('#hchat').checkVisibility()", 6000)
                s = await pg.evaluate("""() => ['#brandHome', '#hchat'].map(q => { const e = document.querySelector(q), s = getComputedStyle(e), r = e.getBoundingClientRect(), g = e.querySelector('.ic, .phome') || e; return { bg: s.backgroundColor, img: s.backgroundImage, border: s.borderTopWidth + ' ' + s.borderTopStyle + ' ' + s.borderTopColor, radius: s.borderTopLeftRadius, ink: getComputedStyle(g).color, w: Math.round(r.width), h: Math.round(r.height), top: Math.round(r.top) }; })""")
                see = lambda c: c not in ('rgba(0, 0, 0, 0)', 'transparent')
                check(f"12b_the_chat_button_has_the_home_buttons_plate_{look}", ok and s[0] == s[1] and see(s[1]["bg"]) and s[1]["w"] >= 44 and s[1]["h"] >= 44, s); await shot(pg, f"chat-{look}"); await ctx.close()

        async def s_side():   # All layers at the side of a wide screen can be closed, and Plan's Spots left
            for vp in ((1024, 768), (932, 430), (915, 412), (900, 700)):
                ctx, pg = await page(vp=vp, path='index.html#map'); await pg.tap('#btnLayers'); await pg.wait_for_timeout(300); await pg.tap('#btnAll'); await until(pg, "document.querySelector('#sheet').dataset.state !== 'closed'"); await still(pg)
                look = "() => { " + HIT + " const c = document.querySelector('#sheetClose'), r = c.getBoundingClientRect(), hits = [...document.querySelectorAll('#sheet .tabs button, #sheet .panel:not([hidden]) :is(button, h2, h3, select, input)')].filter(e => e.checkVisibility()).filter(e => { const g = document.createRange(); g.selectNodeContents(e); const q = (/^H/.test(e.tagName) ? g : e).getBoundingClientRect(); return Math.min(q.right, r.right) - Math.max(q.left, r.left) > 1 && Math.min(q.bottom, r.bottom) - Math.max(q.top, r.top) > 1; }).map(e => e.id || e.innerText.slice(0, 20)); return { hit: HIT(c), at: [r.left, r.top, r.right, r.bottom].map(Math.round), hits, state: document.querySelector('#sheet').dataset.state }; }"
                r = await pg.evaluate(look); await shot(pg, f"side-{vp[0]}x{vp[1]}"); check(f"12c_all_layers_has_its_close_button_{vp[0]}x{vp[1]}", r["hit"] and not r["hits"] and r["at"][2] - r["at"][0] >= 44, r)
                over = await pg.evaluate("async () => { const p = document.querySelector('#sheet .panel:not([hidden])'), out = new Set(); for (let y = 0; y < p.scrollHeight; y += 60) { p.scrollTop = y; await new Promise(r => requestAnimationFrame(r)); const x = document.querySelector('#sheetClose').getBoundingClientRect(), b = p.getBoundingClientRect(); if (b.top < x.bottom - 2) out.add('the list runs under it: ' + [b.top, x.bottom]); } p.scrollTop = 0; return [...out]; }"); check(f"12c_nothing_scrolls_under_it_{vp[0]}x{vp[1]}", not over, over)
                if r["hit"]: await pg.tap('#sheetClose'); await pg.wait_for_timeout(500); check(f"12c_and_it_closes_{vp[0]}x{vp[1]}", await pg.evaluate("document.querySelector('#sheet').dataset.state === 'closed' && !document.querySelector('#sheet .panel:not([hidden])')?.checkVisibility() && !document.querySelector('#sheetClose').checkVisibility()"))
                await ctx.close()
                ctx, pg = await page(vp=vp); await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await until(pg, "!!document.querySelector('#hpage [data-pt=spots]')"); await pg.evaluate("document.querySelector('#hpage [data-pt=spots]').click()"); await until(pg, "document.querySelector('#hpage #p-spots')?.checkVisibility()"); await still(pg)   # the Spots list is a page since Dec 23 (tools/test_spots_page.py): the bar is its way out
                r = await pg.evaluate("() => { " + HIT + " return { sheet: document.querySelector('#sheet').dataset.state, bar: [...document.querySelectorAll('#hbar button')].filter(b => b.checkVisibility()).map(b => HIT(b)), rows: document.querySelectorAll('#spotList li').length }; }"); await shot(pg, f"side-spots-{vp[0]}x{vp[1]}"); check(f"12c_the_spots_page_has_its_bar_{vp[0]}x{vp[1]}", r["sheet"] == "closed" and len(r["bar"]) == 5 and all(r["bar"]) and r["rows"] > 40, r)
                await pg.tap('#hbar [data-bar=map]'); await pg.wait_for_timeout(500); check(f"12c_and_leaves_for_the_map_{vp[0]}x{vp[1]}", await pg.evaluate("document.body.dataset.sec === 'map' && document.querySelector('#hpage').hidden"))
                await ctx.close()
                ctx, pg = await page(vp=vp, spots_off=True); await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await until(pg, "!!document.querySelector('#hpage [data-pt=spots]')"); await pg.evaluate("document.querySelector('#hpage [data-pt=spots]').click()"); await until(pg, "document.querySelector('#sheet').dataset.state !== 'closed' && document.querySelector('#p-spots').checkVisibility()"); await still(pg)
                r = await pg.evaluate(look); await shot(pg, f"side-spots-off-{vp[0]}x{vp[1]}"); check(f"12c_so_has_the_spots_list_{vp[0]}x{vp[1]}", r["hit"] and not r["hits"], r)
                if r["hit"]: await pg.tap('#sheetClose'); await pg.wait_for_timeout(500); check(f"12c_and_that_closes_{vp[0]}x{vp[1]}", await pg.evaluate("document.querySelector('#sheet').dataset.state === 'closed'"))
                check(f"12c_sheet_no_errors_{vp[0]}x{vp[1]}", not pg.errs, pg.errs)
                await ctx.close()

        CELLS = """() => { const inn = document.querySelector('#mapTile .hinner').getBoundingClientRect(), L = [], out = [], w = document.createTreeWalker(document.querySelector('#mapTile .hbelow'), NodeFilter.SHOW_TEXT); let t;
          while ((t = w.nextNode())) { if (!t.data.trim() || !t.parentElement.checkVisibility()) continue; const g = document.createRange(); g.selectNodeContents(t); for (const r of g.getClientRects()) { L.push([t.data.trim(), r, t]); if (r.bottom > inn.bottom - 2 || r.right > inn.right - 2 || r.left < inn.left + 2) out.push('CUT ' + t.data.trim()); } }
          for (let i = 0; i < L.length; i++) for (let j = i + 1; j < L.length; j++) { const a = L[i][1], c = L[j][1]; if (L[i][2] !== L[j][2] && Math.min(a.right, c.right) - Math.max(a.left, c.left) > 1 && Math.min(a.bottom - a.height * .2, c.bottom - c.height * .2) - Math.max(a.top + a.height * .2, c.top + c.height * .2) > 1) out.push('OVER ' + L[i][0] + ' / ' + L[j][0]); }
          const cells = [...document.querySelectorAll('#line .hcell')].map(c => { const r = c.getBoundingClientRect(); return [c.innerText.replace(/\\s+/g, ' '), Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]; });
          for (const e of document.querySelectorAll('#line .hcell > *')) if (/\\S/.test(e.textContent)) { const g = document.createRange(), n = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); let x; while ((x = n.nextNode())) for (const m of x.data.matchAll(/[A-Za-z0-9.°+-]+/g)) { g.setStart(x, m.index); g.setEnd(x, m.index + m[0].length); if (g.getClientRects().length > 1) out.push('SPLIT ' + m[0]); } }
          return { out, cells, tile: Math.round(document.querySelector('#mapTile').getBoundingClientRect().height), size: getComputedStyle(document.querySelector('#line .hsub')).fontSize, next: Math.round(Math.min(...[...document.querySelectorAll('#nextDays, #tiles .htile')].filter(e => e.checkVisibility() && e.id !== 'mapTile').map(e => e.getBoundingClientRect().top)) - document.querySelector('#mapTile').getBoundingClientRect().bottom) }; }"""
        LONG = """() => { const s = [...document.querySelectorAll('#line .hcell')], put = (i, v, ...subs) => { s[i].querySelector('.hval').textContent = v; [...s[i].querySelectorAll('.hsub')].forEach(e => e.remove()); subs.forEach((t, k) => { const e = document.createElement('span'); e.className = 'hsub' + (k ? ' hsub2' : ''); e.textContent = t; s[i].append(e); }); };
          put(0, '—', 'None nearby'); put(1, '12.4 FT', '14 h old'); put(2, '61.5°', 'Satellite, Dec 10'); put(3, 'HIGH', '-0.8 ft', 'Sat 12:36 PM'); }"""

        async def s_tile():   # Home's Map tile with larger letters
            for w, h in ((320, 568), (340, 700), (360, 640), (375, 667), (390, 844), (412, 915), (430, 932)):
                for zoom in (100, 115, 130):
                    ctx, pg = await page(vp=(w, h), zoom=zoom); await until(pg, "document.querySelectorAll('#line .hcell').length === 4 && /ft/.test(document.querySelector('#line').innerText)", 8000); await still(pg); r = await pg.evaluate(CELLS); await shot(pg, f"tile-{w}-{zoom}") if w in (320, 390) else None
                    check(f"12d_the_four_readings_stand_apart_{w}_at_{zoom}", len(r["cells"]) == 4 and not r["out"] and r["next"] >= 0, r); await pg.evaluate(LONG); await still(pg); r = await pg.evaluate(CELLS); await shot(pg, f"tile-{w}-{zoom}-long") if w in (320, 390) else None
                    check(f"12d_with_the_longest_words_too_{w}_at_{zoom}", not r["out"] and r["next"] >= 0, r); await ctx.close()

        for f in (s_plan, s_sideways, s_chat, s_side, s_tile):
            if ONLY and f.__name__ not in ONLY: continue
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:400])
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
