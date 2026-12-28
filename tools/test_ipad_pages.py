"""Plan, Settings, Groups and the Log book on an iPad (spec: "iPad layout: the requirement", parts 4 and 5; Kyle approved the pictures Dec 25, 2026).
On its side, Today's cards and the cards in Settings stand in two columns, and Trip plan, Groups and the Log book are one larger column. Upright, a page is as wide as
the screen with larger words: 10% on the mini, 20% on the 11-inch, 40% on the 13-inch. The Log book's backup reminder lines up with its page. Phones keep what they had.
Invented names and catches only. One file may take five minutes, so test_ipad_pages2, 3 and 4 run this one's other parts.
    python3 tools/run_gate.py --only test_ipad_pages.py   (one part: python3 tools/test_ipad_pages.py URL s_today)"""
import asyncio, base64, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/"); ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get("IPAD_SHOTS", ""); FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc); MS = int(FIX.timestamp() * 1000); DAY = 86400000
UP = {"mini": (744, 1133), "11": (820, 1180), "13": (1024, 1366)}; SIDE = {k + "_side": (v[1], v[0]) for k, v in UP.items()}
SAFARI = {"mini_side_safari": (1133, 640), "11_side_safari": (1180, 716)}   # Safari's own bars take the top of the screen
ALL = {**UP, **SIDE, **SAFARI}; WIDE = {**SIDE, **SAFARI}
ZOOM = {"mini": 1.1, "11": 1.2, "13": 1.4, "mini_side": 1.1, "11_side": 1.1, "13_side": 1.25, "mini_side_safari": 1.1, "11_side_safari": 1.1}   # how much larger the words are
PHONES = [(320, 568), (390, 844), (430, 932), (844, 390), (932, 430), (956, 440), (507, 1180), (678, 1180)]   # the last two: an iPad beside another app
GONE = {x + ".json" for x in ("accuracy", "bait", "curfc", "currents", "history", "landings", "now", "pastcur", "status", "storms", "usgs", "wind")}
LOOKS = {"sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
b64u = lambda n: base64.urlsafe_b64encode(os.urandom(n)).decode().rstrip("="); G1, F1 = "A" * 22, "C" * 22
FISH = ["Yellowtail", "Calico bass", "White seabass", "Bonito"]
def catch(i): return {"id": f"c{i:04d}", "v": 1, "t": f"2026-{12 - i // 9:02d}-{9 - i % 9 or 1:02d}T15:10:00Z", "lat": 32.8 + i * .001, "lon": -117.35, "src": "gps", "species": FISH[i % 4], "count": 1 + i % 3, "kept": "kept", "size": {"v": 20 + i, "u": "lb"}, "bait": "Live squid",
    "method": "Drift", "notes": "Birds working over the kelp" if i == 1 else "", "photo": None, "cond": {"live": True, "spot": {"n": "Tin Can Reef", "nm": .3}, "depthFt": 40 + i, "sst": {"f": 64 + i % 5}, "tide": {"rising": True, "since": "low", "sinceMin": 70, "ft": 1.8, "swing": 4.1, "station": "La Jolla"}, "sun": {"phase": "day", "txt": "2 h after sunrise"}, "moon": {"name": "Full moon", "lit": 98}}}
KEEP = {"portSet": 1, "ver": "9.9.9", "tipsSeen": 1, "marks": [{"id": f"m{i}", "name": f"Reef {i}", "type": "pin", "lat": 32.7 + i * .01, "lon": -117.4, "t": "2026-12-01T15:00:00Z"} for i in range(6)],
    "crews": [{"i": G1, "k": b64u(32), "j": b64u(16), "n": "Test boat", "at": MS - 5 * DAY, "own": True}, {"i": F1, "k": b64u(32), "j": b64u(16), "n": "A friend", "at": MS - 3 * DAY, "own": True, "pr": 1, "fm": "D" * 22, "kp": 1}], "crewMe": "Me",
    "crewPosts": {G1: [{"id": "p1", "ts": MS - 7200000, "t": "bite", "sp": "Yellowtail", "la": 32.85, "lo": -117.35, "by": "A friend"}]}, "crewChat": {G1: [{"id": f"m{i}", "ts": MS - (40 - i) * 60000, "by": "A friend", "x": f"Chat line {i}"} for i in range(30)]}}
LETTERS = "(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()"   # GitHub's machine has wider letters
SEED = """async es => { const db = await new Promise((res, rej) => { const r = indexedDB.open('sfc', 1); r.onupgradeneeded = () => { for (const t of ['log', 'photos']) if (!r.result.objectStoreNames.contains(t)) r.result.createObjectStore(t, t === 'log' ? { keyPath: 'id' } : undefined); }; r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  await new Promise((res, rej) => { const t = db.transaction('log', 'readwrite'); for (const e of es) t.objectStore('log').put(e); t.oncomplete = res; t.onerror = () => rej(t.error); }); db.close(); }"""
PAGE = {"today": "#hpage", "trip": "#hpage", "settings": "#hset", "groups": "#hgrp", "log": "#hlog"}
# (a link inside a line of words is as tall as its line)
# what's on the page: how much larger it is, its parts' places, and everything that runs off, is cut, is too small to tap, or lies over something else. Real points on the screen throughout
SEE = """(q => { const p = document.querySelector(q), W = innerWidth, H = innerHeight, R = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(x => Math.round(x * 10) / 10); }, vis = e => !!e && e.checkVisibility() && e.getClientRects().length > 0, grow = e => ['::before', '::after'].reduce((g, x) => { const c = getComputedStyle(e, x); return c.content !== 'none' && c.position === 'absolute' ? g.map((v, i) => Math.max(v, -parseFloat([c.left, c.top, c.right, c.bottom][i]) || 0)) : g; }, [0, 0, 0, 0]), name = e => e.id || e.getAttribute('aria-label') || (e.innerText || '').trim().slice(0, 24) || String(e.className);
  if (!vis(p)) return { up: false }; const kids = [...p.children].filter(vis), k0 = kids[0], bar = document.querySelector('#hbar'), swipes = e => { for (let x = e.parentElement; x && x !== p; x = x.parentElement) if (/auto|scroll/.test(getComputedStyle(x).overflowX)) return true; return false; };
  const all = [...p.querySelectorAll('*')].filter(vis).filter(e => !e.closest('svg') || e.tagName === 'svg'), ctl = all.filter(e => e.matches('button, select, a.btn, textarea, input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=range])')), cards = q => [...p.querySelectorAll(q)].filter(vis).map(e => ({ n: (e.querySelector('h2, .hclab') || {}).innerText || '', open: e.classList.contains('open'), at: R(e) }));
  const over = []; for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) { if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i]) || ctl[i].closest('.chsend, .chhead') || ctl[j].closest('.chsend, .chhead')) continue; const a = R(ctl[i]), b = R(ctl[j]); if (a[0] < b[2] - 2 && b[0] < a[2] - 2 && a[1] < b[3] - 2 && b[1] < a[3] - 2) over.push([name(ctl[i]), name(ctl[j])]); }
  return { up: true, W, H, zoom: Math.round(k0.getBoundingClientRect().width / k0.offsetWidth * 100) / 100, kids: kids.map(e => [name(e).slice(0, 20), ...R(e)]), wide: document.documentElement.scrollWidth > W || p.scrollWidth > p.clientWidth + 1, today: cards('.hcard'), sets: cards('.hsetcard'), top: p.scrollTop, bar: vis(bar) ? R(bar) : null,
    off: all.filter(e => { const b = R(e); return b[2] > b[0] && (b[0] < -.5 || b[2] > W + .5) && !swipes(e); }).map(e => [name(e), R(e)]).slice(0, 6), small: ctl.filter(e => { const b = R(e), g = grow(e), z = e.offsetWidth ? (b[2] - b[0]) / e.offsetWidth : 1; return !(e.matches('.linkbtn') && [...e.parentElement.childNodes].some(n => n.nodeType === 3 && n.data.trim())) && (b[2] - b[0] + (g[0] + g[2]) * z < 43.5 || b[3] - b[1] + (g[1] + g[3]) * z < 43.5); }).map(e => [name(e), R(e)]),
    cut: all.filter(e => e.scrollWidth > e.clientWidth + 1 && /hidden|clip/.test(getComputedStyle(e).overflowX) && e.clientWidth > 2 && (e.innerText || '').trim()).map(e => [name(e), e.scrollWidth, e.clientWidth]), over: over.slice(0, 6) }; })"""
END = "(q => { const p = document.querySelector(q); p.scrollTop = 1e6; const b = document.querySelector('#hbar'), t = b.checkVisibility() ? b.getBoundingClientRect().top : innerHeight, k = [...p.children].filter(e => e.checkVisibility() && e.getClientRects().length).at(-1).getBoundingClientRect(); p.scrollTop = 0; return [Math.round(k.bottom), Math.round(t)]; })"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
near = lambda a, b, by=1.5: abs(a - b) <= by
def edges(s): return min(k[1] for k in s["kids"]), max(k[3] for k in s["kids"])

CORS = {"Access-Control-Allow-Origin": "*"}; T0 = datetime.datetime(2026, 12, 11, 18)
GALE = {"features": [{"id": f"a{i}", "properties": {"id": f"a{i}", "event": n, "severity": "Moderate", "status": "Actual", "messageType": "Alert", "onset": f"2026-12-1{2 + i}T21:00:00+00:00", "effective": "2026-12-11T18:00:00+00:00", "sent": "2026-12-11T18:00:00+00:00",
    "ends": f"2026-12-1{3 + i}T09:00:00+00:00", "expires": "2026-12-13T09:00:00+00:00", "headline": n, "description": "* WHAT...West winds 25 to 35 kt and seas 10 to 14 ft.", "geocode": {"UGC": z}}} for i, (n, z) in enumerate((("Gale Warning", ["PZZ750", "PZZ775", "PZZ776"]), ("Small Craft Advisory", ["PZZ740", "PZZ750"])))]}
async def weather(pg):   # the Weather Service and the tides answer, invented: a gale warning, wind over 15 kn later, four tides a day
    ser = lambda f: {"values": [{"validTime": (T0 + datetime.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S+00:00") + "/PT1H", "value": f(h)} for h in range(120)]}; kn = lambda h: (7 + (h % 24) * .7) * 1.852
    grid = {"properties": {"updateTime": "2026-12-11T18:00:00+00:00", "windSpeed": ser(kn), "windGust": ser(lambda h: kn(h) * 1.3), "windDirection": ser(lambda h: 285), "waveHeight": ser(lambda h: 1.4), "wavePeriod": ser(lambda h: 12), "primarySwellHeight": ser(lambda h: .9), "primarySwellDirection": ser(lambda h: 280)}}
    tides = {"predictions": [{"t": (datetime.datetime(2026, 12, 11) + datetime.timedelta(days=d, hours=h)).strftime("%Y-%m-%d %H:%M"), "v": str(v), "type": t} for d in range(4) for h, v, t in ((2.2, 3.9, "H"), (8.1, 1.6, "L"), (13.6, 4.4, "H"), (20.6, -.1, "L"))]}
    for q, body in (("https://api.weather.gov/alerts/active*", GALE), ("https://api.weather.gov/points/**", {"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/SGX/1,1"}}), ("https://api.weather.gov/gridpoints/**", grid), ("https://api.tidesandcurrents.noaa.gov/**", tides)):
        await pg.route(q, (lambda b: lambda r: r.fulfill(status=200, content_type="application/json", headers=CORS, body=json.dumps(b)))(body))

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        async def page(vp, late=0, nodata=False, fish=False, sky=False, **state):
            ctx = await br.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
            keep = {**KEEP, "lastBackup": MS - 40 * DAY, "bkNudge": MS, "state": {"port": 2, "speed": 20, "screen": "day", **state}}
            await ctx.add_init_script("if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); " + "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in keep.items()) + " }")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX + datetime.timedelta(days=late))
            await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) and not (nodata and r.request.url.split("?")[0].split("/data/")[-1] in GONE) else r.abort())
            if sky: await weather(pg)
            if fish: await pg.goto(BASE + "licenses.html"); await pg.evaluate(SEED, [catch(i) for i in range(18)])   # the fish are there before the app opens, so it opens once
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(700); return ctx, pg
        async def press(pg, q, ms=350): await pg.evaluate("q => { const e = document.querySelector(q); if (!e) throw new Error('nothing at ' + q); e.click(); }", q); await pg.wait_for_timeout(ms)
        async def turn(pg, vp): await pg.set_viewport_size({"width": vp[0], "height": vp[1]}); await pg.wait_for_timeout(300)   # the same opened app at another size: opening it is half of what these tests cost, and s_today to s_log open it afresh at each
        async def go(pg, where):
            await pg.evaluate("w => { location.hash = '#' + w; }", {"today": "plan", "trip": "plan"}.get(where, where)); await pg.wait_for_timeout(600)
            if where in ("today", "trip"): await press(pg, f"#hpage [data-pt={where}]", 500)
            await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def see(pg, where, name=""):
            s = await pg.evaluate(f"{SEE}({json.dumps(PAGE[where])})")
            if OUT and name: await pg.screenshot(path=f"{OUT}/{name}.png")
            return s
        def sound(n, s, cut=True):
            check(f"{n}_nothing_off_the_side", s["up"] and not s["wide"] and not s["off"], [s.get("wide"), s.get("off")]); check(f"{n}_every_control_big_enough", s["up"] and not s["small"], s.get("small")); check(f"{n}_nothing_over_anything", s["up"] and not s["over"], s.get("over"))
            if cut: check(f"{n}_no_words_cut", s["up"] and not s["cut"], s.get("cut"))
        def larger(n, k, s, z=None): z = z or ZOOM[k]; check(f"{n}_words_{z}_times_as_large", near(s["zoom"], z, .02), s["zoom"])
        def full(n, s): l, r = edges(s); check(f"{n}_as_wide_as_the_screen", near(l, 16, 8) and near(r, s["W"] - 16, 8), [l, r, s["W"]])
        def centered(n, s, lo=660, hi=900): l, r = edges(s); check(f"{n}_one_larger_column_in_the_middle", lo <= r - l <= hi and near(l, s["W"] - r, 2), [l, r, s["W"]])
        def lined(n, s): c = [k for k in s["kids"]]; w = max(k[3] - k[1] for k in c); full_ones = [k for k in c if k[0] not in ("hlogBack",)]; check(f"{n}_every_part_lined_up", all(near(k[1], edges(s)[0], 2) for k in full_ones), c)

        async def s_today():
            for k, vp in ALL.items():
                ctx, pg = await page(vp); await go(pg, "today"); s = await see(pg, "today", f"today_{k}"); n = f"4_{k}_today"; larger(n, k, s); sound(n, s); c = s["today"]; row = lambda i: [x for x in c if near(x["at"][1], c[i]["at"][1], 2)]
                if k in WIDE:
                    l, r = edges(s); check(f"{n}_uses_the_screen", r - l >= min(1090, vp[0] - 48) and near(l, vp[0] - r, 2), [l, r]); check(f"{n}_two_full_cards_side_by_side", len(row(0)) == 2 and len(row(2)) == 2 and near(c[0]["at"][2] - c[0]["at"][0], c[1]["at"][2] - c[1]["at"][0], 2), [x["at"] for x in c])
                    check(f"{n}_the_small_ones_four_in_a_row", len(row(4)) == 4, [[x["n"], x["at"]] for x in c])
                else: full(n, s); check(f"{n}_cards_as_on_a_phone", len(row(0)) == 1 and len(row(4)) == 2, [x["at"] for x in c])
                tops = await pg.evaluate("[...document.querySelectorAll('#hpage .hcard')].filter(e => e.checkVisibility()).map(e => Math.round(e.querySelector('.hctop').getBoundingClientRect().top - e.getBoundingClientRect().top))"); check(f"{n}_words_start_at_the_top_of_each_card", max(tops) - min(tops) <= 2 and max(tops) < 24, tops)
                e = await pg.evaluate(f"{END}('#hpage')"); check(f"{n}_the_end_clears_the_bar", e[0] <= e[1], e)
                for i in range(len(c)):   # each card opened by itself
                    await pg.evaluate("i => [...document.querySelectorAll('#hpage .hcard')].filter(e => e.checkVisibility())[i].querySelector('.hcbtn').click()", i); await pg.wait_for_timeout(200); s = await see(pg, "today", f"today_{k}_open{i}"); x = s["today"][i]; w = x["at"][2] - x["at"][0]
                    check(f"{n}_open_{i}_wide_enough_and_whole", (not x["open"]) or (w >= 340 and not s["off"] and not s["cut"] and not s["wide"] and not s["over"] and not s["small"]), [x, s["off"], s["cut"], s["over"], s["small"]])
                    if i == 3: check(f"{n}_one_open_does_open", x["open"], x)
                    if k in WIDE and x["open"]: b = await pg.evaluate("document.querySelector('#hbar').getBoundingClientRect().top"); check(f"{n}_open_{i}_in_sight_under_its_place", x["at"][1] >= 0 and x["at"][1] + 60 <= b and x["at"][0] <= c[i]["at"][0] + 2 and x["at"][2] >= c[i]["at"][2] - 2, [x["at"], c[i]["at"], b])
                    if k in WIDE and i < 4 and x["open"]: check(f"{n}_open_{i}_stays_where_it_was", near(x["at"][0], c[i]["at"][0], 2) and near(x["at"][1], c[i]["at"][1], 2), [x["at"], c[i]["at"]])
                    if x["open"]: await pg.evaluate("i => [...document.querySelectorAll('#hpage .hcard')].filter(e => e.checkVisibility())[i].querySelector('.hcbtn').click()", i); await pg.evaluate("document.querySelector('#hpage').scrollTop = 0"); await pg.wait_for_timeout(120)
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_full():   # a gale warning, the wind's bars and the tides on the cards, each of them opened too
            ctx, pg = await page(ALL["mini"], sky=True); await go(pg, "today"); await pg.wait_for_timeout(1500); OPEN = "on => document.querySelectorAll('#hpage .hcard .hcbtn').forEach(b => b.checkVisibility() && !b.disabled && (b.getAttribute('aria-expanded') === 'true') !== on && b.click())"
            for k in ("mini", "11", "13", *WIDE):
                await pg.evaluate("document.querySelector('#hpage').scrollTop = 0"); await turn(pg, ALL[k]); s = await see(pg, "today", f"full_{k}"); n = f"4_{k}_full"; sound(n, s); t = await pg.evaluate("document.querySelector('#hpage').innerText.toUpperCase()"); check(f"{n}_the_warning_and_the_bars_are_up", "GALE WARNING" in t and "HIGH" in t and await pg.evaluate("document.querySelectorAll('#hpage .hcbars i').length") > 9, t[:400])
                c = s["today"]; check(f"{n}_no_card_over_another", not [1 for i, a in enumerate(c) for b in c[i + 1:] if a["at"][0] < b["at"][2] - 1 and b["at"][0] < a["at"][2] - 1 and a["at"][1] < b["at"][3] - 1 and b["at"][1] < a["at"][3] - 1], c)
                await pg.evaluate(OPEN, True); await pg.wait_for_timeout(500); s = await see(pg, "today", f"full_{k}_open"); sound(f"{n}_all_open", s); e = await pg.evaluate(f"{END}('#hpage')"); check(f"{n}_the_end_clears_the_bar", e[0] <= e[1], e); await pg.evaluate(OPEN, False); check(f"{n}_no_errors", not pg.errs, pg.errs)
            await ctx.close()

        async def above(pg): return await pg.evaluate("[document.querySelector('#planGo').getBoundingClientRect().bottom, document.querySelector('#hbar').getBoundingClientRect().top, document.querySelector('#hpage').scrollTop]")
        async def s_trip():
            ctx, pg = await page((1024, 601)); await go(pg, "trip")
            for vp in ((1024, 601), (1200, 620), (1280, 650), (1440, 700), (1366, 768), (1440, 789), (1024, 768), (1080, 810)):   # laptops' windows and older iPads
                await turn(pg, vp); s = await see(pg, "trip", f"trip_{vp[0]}"); b = await above(pg); check(f"4_{vp[0]}x{vp[1]}_trip_make_my_plan_above_the_bar", b[0] <= b[1] and b[2] == 0 and not s["over"] and not s["small"], [b, s["over"], s["small"]])
            await ctx.close(); ctx, pg = await page(ALL["mini_side_safari"]); await pg.evaluate("(document.documentElement.style.setProperty('--safe-b', '20px'), dispatchEvent(new Event('resize')))"); await go(pg, "trip"); await see(pg, "trip"); b = await above(pg); check("4_mini_side_safari_trip_make_my_plan_above_the_home_bar_too", b[0] <= b[1], b); await ctx.close()
            for k, vp in ALL.items():
                ctx, pg = await page(vp); await go(pg, "trip"); s = await see(pg, "trip", f"trip_{k}"); n = f"4_{k}_trip"; larger(n, k, s, 1 if k == "mini_side_safari" else None);   # (that low, Make my plan above the bar comes before larger words)
                sound(n, s)
                if k in WIDE: centered(n, s)
                else: full(n, s)
                b = await above(pg); check(f"{n}_make_my_plan_above_the_bar", b[0] <= b[1] and b[2] == 0, b)
                await press(pg, "#planGo", 2500); s = await see(pg, "trip", f"trip_{k}_made"); sound(f"{n}_made", s); e = await pg.evaluate(f"{END}('#hpage')"); check(f"{n}_the_end_clears_the_bar", e[0] <= e[1], e)
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_settings():
            for k, vp in ALL.items():
                ctx, pg = await page(vp); await go(pg, "settings"); s = await see(pg, "settings", f"set_{k}"); n = f"4_{k}_settings"; larger(n, k, s); sound(n, s); c = {x["n"].upper(): x["at"] for x in s["sets"]}; L = [c[x] for x in ("SCREEN", "YOUR BOAT", "NAVIGATION")]; Rr = [v for x, v in c.items() if x not in ("SCREEN", "YOUR BOAT", "NAVIGATION")]
                if k in WIDE:
                    l, r = edges(s); check(f"{n}_uses_the_screen", r - l >= min(1090, vp[0] - 48) and near(l, vp[0] - r, 2), [l, r]); check(f"{n}_two_columns", len(Rr) == 3 and all(near(x[0], L[0][0], 2) for x in L) and all(near(x[0], Rr[0][0], 2) for x in Rr) and Rr[0][0] > L[0][2] and near(Rr[0][1], L[0][1], 2) and near(Rr[0][2], r, 2), c)
                    check(f"{n}_columns_about_even", abs(max(x[3] for x in L) - max(x[3] for x in Rr)) < 330, c)
                else: full(n, s); check(f"{n}_one_column", all(near(x[0], L[0][0], 2) for x in L + Rr), c)
                e = await pg.evaluate(f"{END}('#hset')"); check(f"{n}_the_end_clears_the_bar", e[0] <= e[1], e)
                await pg.tap('#hset [data-screen="sun"]'); await pg.wait_for_timeout(250); check(f"{n}_a_tap_lands", await pg.evaluate("document.documentElement.dataset.sd") == "sun"); await pg.fill("#hset #setSpeed, #hset .setnum input", "24"); await pg.keyboard.press("Tab"); check(f"{n}_a_number_is_taken", '"speed":24' in await pg.evaluate("localStorage.getItem('sfc.state')"))
                await pg.evaluate("document.querySelector('#hset').scrollTop = 40"); await press(pg, "#hset #setNews", 500); b = await pg.evaluate("(e => { if (!e.checkVisibility()) return null; const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom]; })(document.querySelector('#newsCard'))"); check(f"{n}_a_card_over_it_is_on_the_screen", bool(b) and b[0] >= 0 and b[1] >= 0 and b[2] <= vp[0] and b[3] <= vp[1], b)
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()
            ctx, pg = await page(SIDE["11_side"]); await go(pg, "settings"); await pg.evaluate("document.querySelector('#setGroup').hidden = true"); await pg.wait_for_timeout(150); s = await see(pg, "settings"); x = sorted({round(c["at"][0]) for c in s["sets"]}); check("4_settings_without_groups_still_two_columns", len(s["sets"]) == 5 and len(x) == 2, [[c["n"], c["at"]] for c in s["sets"]]); await ctx.close()

        async def s_groups():
            for k, vp in ALL.items():
                ctx, pg = await page(vp); await go(pg, "groups"); s = await see(pg, "groups", f"grp_{k}"); n = f"4_{k}_groups"; larger(n, k, s); sound(n, s)
                if k in WIDE: centered(n, s)
                else: full(n, s)
                e = await pg.evaluate(f"{END}('#hgrp')"); check(f"{n}_the_end_clears_the_bar", e[0] <= e[1], e)
                await press(pg, "#hgrp .cwrow", 700); s = await see(pg, "groups", f"grp_{k}_one"); sound(f"{n}_one_group", s); await press(pg, "#cwChat", 900); s = await see(pg, "groups", f"chat_{k}"); sound(f"{n}_chat", s); w = await pg.evaluate("(b => b.right - b.left)(document.querySelector('#crewCard').getBoundingClientRect())"); check(f"{n}_a_chat_as_wide_as_its_page", w >= (740 if k in WIDE else vp[0] - 40), w); c = await pg.evaluate("(() => { const b = q => { const e = document.querySelector(q); if (!e || !e.checkVisibility()) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }; return [b('#hgrp .chsend'), b('#hgrp .chsend input, #hgrp .chsend textarea'), b('#hbar')]; })()")
                check(f"{n}_the_words_to_send_are_in_reach", bool(c[0] and c[1]) and c[0][0] >= 0 and c[0][2] <= vp[0] and c[1][3] <= (c[2][1] if c[2] else vp[1]) + 1, c); 
                if vp[0] >= 900:   # Log a catch beside the chat: the chat makes room, and has its place back after
                    B = "(q => { const b = document.querySelector(q).getBoundingClientRect(); return [b.left, b.right].map(Math.round); })"; was = await pg.evaluate(f"{B}('#crewCard')"); await press(pg, "#btnCatch", 900); f, c = await pg.evaluate(f"[{B}('#logForm'), {B}('#crewCard')]"); await see(pg, "groups", f"chat_{k}_log")
                    check(f"{n}_a_chat_stands_beside_the_log_form", f[1] - f[0] > 300 and c[1] <= f[0] and c[0] >= 0 and c[1] - c[0] >= 420, [f, c]); await press(pg, "#logForm .lf-head .x", 500); check(f"{n}_and_after_it_as_before", await pg.evaluate(f"{B}('#crewCard')") == was, was)
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_log():
            for k, vp in ALL.items():
                ctx, pg = await page(vp, fish=True); await go(pg, "log"); s = await see(pg, "log", f"log_{k}"); n = f"5_{k}_log"; larger(n, k, s); sound(n, s); d = next((x for x in s["kids"] if x[0].startswith("hlogDue")), None); t = next(x for x in s["kids"] if x[0] == "hlogTabs")
                check(f"{n}_the_reminder_lines_up_with_the_page", bool(d) and near(d[1], t[1]) and near(d[3], t[3]), s["kids"])
                if k in WIDE: centered(n, s)
                else: full(n, s)
                e = await pg.evaluate(f"{END}('#hlog')"); check(f"{n}_the_end_clears_the_bar", e[0] <= e[1], e)
                await pg.evaluate("document.querySelector('#hlog').scrollTop = 260"); await press(pg, "#hlog .hlrow[data-id=c0003]", 600); s = await see(pg, "log", f"log_{k}_one"); sound(f"{n}_one_catch", s)
                await pg.evaluate("history.back()"); await pg.wait_for_timeout(500)
                for tab in ("spots", "patterns"):
                    if not await pg.evaluate("t => !!document.querySelector(`#hlog [data-lt=${t}]`)", tab): continue
                    await press(pg, f"#hlog [data-lt={tab}]", 600); s = await see(pg, "log", f"log_{k}_{tab}"); sound(f"{n}_{tab}", s)
                check(f"{n}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_back():   # back from a catch: the list stands where it was
            for k in ("11", "11_side"):
                ctx, pg = await page(ALL[k], fish=True); await go(pg, "log"); await pg.evaluate("document.querySelector('#hlog').scrollTop = 300"); await pg.wait_for_timeout(150); at = await pg.evaluate("document.querySelector('#hlog .hlrow[data-id=c0004]').getBoundingClientRect().top"); await press(pg, "#hlog .hlrow[data-id=c0004]", 600); await pg.evaluate("history.back()"); await pg.wait_for_timeout(600)
                now = await pg.evaluate("document.querySelector('#hlog .hlrow[data-id=c0004]').getBoundingClientRect().top"); check(f"5_{k}_back_to_the_same_place_in_the_list", near(at, now, 4), [at, now]); await ctx.close()

        async def s_looks():   # the other three looks, wider letters, larger text, the iPad's own clock and home bar
            for look, st in LOOKS.items():
                ctx, pg = await page(ALL["mini"], fish=True, **st)
                for k in ("mini", "11_side", "mini_side"):
                    await turn(pg, ALL[k])
                    for w in PAGE: await go(pg, w); s = await see(pg, w, f"{look}_{w}_{k}"); sound(f"6_{k}_{look}_{w}", s)
                await ctx.close()
            for how in ("letters", "larger"):
                ctx, pg = await page(ALL["mini"], fish=True); await pg.evaluate(LETTERS if how == "letters" else "document.documentElement.style.cssText += '; -webkit-text-size-adjust: 130%; text-size-adjust: 130%'")
                for k in ("mini", "11_side", "mini_side"):
                    await turn(pg, ALL[k])
                    for w in PAGE: await go(pg, w); await pg.wait_for_timeout(200); s = await see(pg, w, f"{how}_{w}_{k}"); sound(f"6_{k}_{how}_{w}", s)
                await ctx.close()
            for k in ("11", "13_side"):
                ctx, pg = await page(ALL[k]); await pg.evaluate("(() => { const s = document.documentElement.style; s.setProperty('--safe-t', '24px'); s.setProperty('--safe-b', '20px'); dispatchEvent(new Event('resize')); })()")
                for w in PAGE: await go(pg, w); s = await see(pg, w, f"safe_{w}_{k}"); e = await pg.evaluate(f"{END}({json.dumps(PAGE[w])})"); check(f"6_{k}_{w}_clear_of_the_clock_and_the_home_bar", min(x[2] for x in s["kids"]) >= 24 and e[0] <= e[1] and s["bar"][3] - s["bar"][1] >= 80, [s["kids"], e, s["bar"]])
                await ctx.close()

        async def s_data():   # no data, and data nine days old
            for how, a in (("none", {"nodata": True}), ("old", {"late": 9})):
                ctx, pg = await page(ALL["11"], fish=True, **a)
                for k in ("11", "mini_side"):
                    await turn(pg, ALL[k])
                    for w in PAGE:
                        await go(pg, w); s = await see(pg, w, f"{how}_{w}_{k}"); sound(f"7_{k}_{how}_{w}", s); larger(f"7_{k}_{how}_{w}", k, s)
                    check(f"7_{k}_{how}_no_errors", not pg.errs, pg.errs)
                await ctx.close()

        async def s_turn():   # turned over: an open card stays open, and typed words stay
            ctx, pg = await page(UP["11"], fish=True); await go(pg, "today"); await pg.evaluate("[...document.querySelectorAll('#hpage .hcard')].filter(e => e.checkVisibility())[3].querySelector('.hcbtn').click()")
            for k in ("11_side", "11"): await pg.set_viewport_size({"width": ALL[k][0], "height": ALL[k][1]}); await pg.wait_for_timeout(400); s = await see(pg, "today", f"turn_today_{k}"); check(f"8_turned_to_{k}_the_card_stays_open", s["today"][3]["open"], s["today"][3]); sound(f"8_turned_to_{k}_today", s)
            for w, q in (("groups", "#hgrp .cwpaste .txt"), ("log", "#hlog .hlogq input")):
                await go(pg, w); await pg.fill(q, "Yellowtail")
                for k in ("11_side", "11"): await pg.set_viewport_size({"width": ALL[k][0], "height": ALL[k][1]}); await pg.wait_for_timeout(400); s = await see(pg, w); v = await pg.input_value(q); check(f"8_turned_to_{k}_{w}_the_words_stay", v == "Yellowtail" and near(s["zoom"], ZOOM[k], .02), [v, s["zoom"]])
            check("8_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_phones():   # phones, and an iPad's window beside another app: what they had
            for vp in PHONES:
                ctx, pg = await page(vp, fish=True); n = f"9_{vp[0]}x{vp[1]}"
                for w in PAGE:
                    await go(pg, w); s = await see(pg, w); l, r = edges(s); want = min(640, vp[0] - 32); check(f"{n}_{w}_as_it_was", s["zoom"] == 1 and any(near(k[3] - k[1], want, 1) for k in s["kids"]) and near(r, (vp[0] + want) / 2, 1), [s["zoom"], s["kids"]])
                    if w == "today": c = s["today"]; check(f"{n}_cards_as_they_were", near(c[0]["at"][2] - c[0]["at"][0], want, 1) and near(c[4]["at"][1], c[5]["at"][1], 1) and near(c[4]["at"][2] - c[4]["at"][0], (want - 12) / 2, 1), [x["at"] for x in c])
                    if w == "settings": check(f"{n}_settings_in_one_column", len({x["at"][0] for x in s["sets"]}) == 1, s["sets"])
                await ctx.close()

        shares = {"1": [s_today, s_full, s_back, s_turn], "2": [s_trip, s_settings, s_groups], "3": [s_log, s_phones], "4": [s_looks, s_data]}
        parts = sum(shares.values(), []) if ONLY else shares[os.environ.get("IPAD_PART", "1")]
        async def one(f):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        for f in parts:
            if not ONLY or f.__name__ in ONLY: await one(f)
        await br.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
