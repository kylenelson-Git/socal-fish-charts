"""Home and the harbor list on an iPad (spec: "iPad layout: the requirement", parts 3 and 4; Kyle approved the pictures Dec 25, 2026).
On its side the water picture is the left half of the screen, with Next days and the four tiles at the right; upright the picture grows into the empty space.
Everything fits without scrolling while there is no warning. Phones, and an iPad's window beside another app, keep their own page.
    python3 tools/run_gate.py --only test_ipad_home.py   (one part: python3 tools/test_ipad_home.py URL s_fit)"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/"); ONLY = [a for a in sys.argv[1:] if not a.startswith("http")]
OUT = os.environ.get("IPAD_SHOTS", ""); FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc); H = datetime.timedelta(hours=1)
UP = {"mini": (744, 1133), "11": (820, 1180), "13": (1024, 1366)}; SIDE = {k + "_side": (v[1], v[0]) for k, v in UP.items()}
SAFARI = {"mini_safari": (744, 1035), "11_safari": (820, 1082), "13_safari": (1024, 1268), "mini_side_safari": (1133, 640), "11_side_safari": (1180, 716), "13_side_safari": (1366, 920)}   # Safari's own bars take the top of the screen
ALL = {**UP, **SIDE, **SAFARI}; ZOOM = {"mini": 1.1, "11": 1.2, "13": 1.4}   # how much larger the words are, upright
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
CORS = {"Access-Control-Allow-Origin": "*"}
def warning(id, event, zone): return {"properties": {"id": id, "event": event, "headline": "test", "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": [zone]}, "sender": "w-nws.webmaster@noaa.gov", "sent": (FIX - H).isoformat(), "messageType": "Alert",
    "status": "Actual", "severity": "Moderate", "certainty": "Likely", "urgency": "Expected", "onset": (FIX - H).isoformat(), "expires": (FIX + 6 * H).isoformat(), "ends": (FIX + 30 * H).isoformat(), "references": []}}
WARN = [warning("a", "Gale Warning", "PZZ750"), warning("b", "Small Craft Advisory", "PZZ750"), warning("c", "Small Craft Advisory", "PZZ655"), warning("d", "Gale Warning", "PZZ740"), warning("e", "Small Craft Advisory", "PZZ745")]
def grid():   # an invented Weather Service forecast, 144 hours of it
    t0 = datetime.datetime(2026, 12, 11, 18, tzinfo=datetime.timezone.utc); s = lambda v: {"values": [{"validTime": (t0 + h * H).strftime("%Y-%m-%dT%H:%M:%S+00:00") + "/PT1H", "value": v(h)} for h in range(144)]}
    return {"properties": {"updateTime": "2026-12-11T18:00:00+00:00", "windSpeed": s(lambda h: 14 + h % 9), "windDirection": s(lambda h: 45), "windGust": s(lambda h: 48), "waveHeight": s(lambda h: 1.2)}}
SEE = """(() => { const vis = e => !!e && !e.hidden && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', r = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(v => Math.round(v * 10) / 10); }, box = s => { const e = document.querySelector(s); return vis(e) ? r(e) : null; };
  const home = document.querySelector('#home'), o = { W: innerWidth, H: innerHeight, over: document.documentElement.scrollWidth > innerWidth || home.scrollWidth > home.clientWidth, scroll: home.scrollHeight - home.clientHeight };
  for (const [k, s] of Object.entries({ head: '#home .hhead', name: '.hname', style: '#styleBtn', port: '#portBtn', chart: '#mapTile', pic: '#homePic', below: '#home .hbelow', age: '#ageChip', scale: '#picScale', warn: '#warnChip', days: '#nextDays', tiles: '#tiles', note: '#homeNote', menu: '#styleMenu', miss: '#picMiss' })) o[k] = box(s);
  o.each = [...document.querySelectorAll('#tiles .htile')].filter(vis).map(r); o.small = [...document.querySelectorAll('#home button, #home a')].filter(vis).map(e => [e.id || e.innerText.trim().slice(0, 20), ...r(e)]).filter(b => b[3] - b[1] < 43.9 || b[4] - b[2] < 43.9);
  // every word: whole in its own box, and inside its card (its letters measured, not its box)
  const words = []; for (const e of document.querySelectorAll('#home :is(b, small, th, td, h2, .hsub, .hlab, .htsub, .hdmade, .hpn, .ht, .hslo, .hshi, .hwait, .hpicmiss, .hnote)')) { if (!vis(e) || !e.innerText.trim() || e.closest('.hsmenu')) continue; const g = document.createRange(); g.selectNodeContents(e); const f = e.closest('.hinner, .hin, .hchip, .hscale, .hsub'), c = f ? f.getBoundingClientRect() : { left: 0, right: innerWidth, top: -1e5, bottom: 1e5 }, b = g.getBoundingClientRect();
    if (b.right > c.right + 1 || b.left < c.left - 1 || b.bottom > c.bottom + 2 || b.top < c.top - 2 || (getComputedStyle(e).overflow !== 'visible' && e.scrollWidth > e.clientWidth + 1)) words.push(e.innerText.trim().slice(0, 40)); }
  o.cut = words; const cells = [...document.querySelectorAll('#nextDays td')].map(e => { const g = document.createRange(); g.selectNodeContents(e); return g.getBoundingClientRect(); }); o.mixed = cells.filter((a, i) => cells.some((b, j) => j > i && a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1)).length;
  const p = document.querySelector('#homePic'); o.canvas = [p.width, p.height, p.clientWidth, p.clientHeight]; if (o.pic && p.dataset.dot) { const [x, y] = p.dataset.dot.split(',').map(Number), z = (o.pic[2] - o.pic[0]) / p.clientWidth; o.dot = [o.pic[0] + x * z, o.pic[1] + y * z]; }
  o.word = (e => e ? parseFloat(getComputedStyle(e).fontSize) * (e.getBoundingClientRect().height / e.offsetHeight || 1) : 0)(document.querySelector('#tiles .htname')); o.text = home.innerText.replace(/\\s+/g, ' '); return o; })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def hit(a, b): return bool(a and b and a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1)
def wide(b): return b[2] - b[0]
def tall(b): return b[3] - b[1]
def clash(s):
    parts = {k: s[k] for k in ("head", "warn", "chart", "days", "note") if s[k] and not (k == "warn" and hit(s["warn"], s["pic"]) and tall(s["warn"]) < 60)}; parts.update({f"tile{i}": b for i, b in enumerate(s["each"])}); n = list(parts)
    bad = [(a, b) for i, a in enumerate(n) for b in n[i + 1:] if hit(parts[a], parts[b])] + [k for k, b in parts.items() if b[0] < 0 or b[2] > s["W"]] + (["scrolls sideways"] if s["over"] else [])
    chips = [s[k] for k in ("age", "scale") if s[k]]
    return bad + (["chips touch"] if len(chips) == 2 and hit(*chips) else []) + (["harbor covered"] if s.get("dot") and any(hit([s["dot"][0] - 6, s["dot"][1] - 6, s["dot"][0] + 6, s["dot"][1] + 6], c) for c in chips) else []) + (["words mixed"] if s["mixed"] else [])
def shape(name, s, side):   # the approved picture
    l, r, w = s["head"][0], s["head"][2], s["W"]
    check(f"3_{name}_uses_the_width", r - l >= min(w - 60, 1270) and abs(l - (w - r)) <= 2 and s["chart"][0] == l, [l, r, w, s["chart"]]); low = max(b[3] for b in s["each"])
    if side:
        c, d = s["chart"], s["days"] or s["each"][0]
        check(f"3_{name}_picture_in_the_left_half", .47 <= (c[2] - l) / (r - l) <= .56 and wide(s["pic"]) >= wide(c) - 6, [c, l, r, s["pic"]]); check(f"3_{name}_days_and_tiles_at_the_right", d[0] > c[2] and all(b[0] > c[2] for b in s["each"]) and abs(d[1] - c[1]) <= 2 and max(b[2] for b in s["each"]) >= r - 2, [c, d, s["each"]])
        check(f"3_{name}_both_sides_end_together", abs(low - c[3]) <= 2 and low >= s["H"] - 48, [low, c[3], s["H"]]); check(f"3_{name}_tiles_the_same_size", len({(round(wide(b)), round(tall(b))) for b in s["each"]}) == 1 and len(s["each"]) == 4, s["each"])
    else: check(f"3_{name}_no_big_empty_space", s["H"] - low <= 60, [low, s["H"]])
    check(f"3_{name}_the_picture_is_drawn_at_its_size", s["canvas"][:2] == s["canvas"][2:] and s["canvas"][3] >= 118 and not s["miss"], s["canvas"])

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        async def page(vp, warn=(), data="", letters=False, nws=True, port=True, hash="", **state):
            ctx = await br.new_context(viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=1, is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); " + ("localStorage.setItem('sfc.portSet', '1'); " if port else "") + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'speed': 20, 'screen': 'day', **state}))});")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            async def ask(r):
                u = r.request.url
                if u.startswith(BASE): return await (r.abort() if data == "none" and "/data/" in u else r.continue_())
                if nws and "/alerts/active" in u and warn is not None: return await r.fulfill(json={"type": "FeatureCollection", "title": "Current watches, warnings, and advisories", "updated": FIX.isoformat(), "features": list(warn)}, headers=CORS)
                if nws and "/points/" in u: return await r.fulfill(json={"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/T/1,1"}}, headers=CORS)
                if nws and "/gridpoints/" in u: return await r.fulfill(json=grid(), headers=CORS)
                if nws and "tidesandcurrents" in u: return await r.fulfill(json={"predictions": [{"t": f"2026-12-{d} {h}", "v": "4.4", "type": k} for d in range(11, 15) for h, k in (("06:36", "L"), ("13:36", "H"))]}, headers=CORS)
                await r.abort()
            await pg.route("**/*", ask); await pg.goto(BASE + "index.html" + hash)
            if data != "none": await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.evaluate("document.fonts.ready.then(() => 1)")
            if letters: await pg.evaluate("(() => { const s = new CSSStyleSheet(); s.replaceSync('* { font-family: \"DejaVu Sans\", sans-serif !important; }'); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; })()")   # GitHub's machine has wider letters
            await pg.wait_for_timeout(1500 if data == "none" else 900); return ctx, pg
        async def see(pg, name="", wait=300):
            await pg.wait_for_timeout(wait); s = await pg.evaluate(SEE)
            if OUT and name: await pg.screenshot(path=f"{OUT}/{name}.png")
            return s
        def sound(name, s): check(f"3_{name}_nothing_covers_anything", not clash(s), clash(s)); check(f"3_{name}_every_control_big_enough", not s["small"], s["small"]); check(f"3_{name}_every_word_whole", not s["cut"], s["cut"])
        async def end(pg):   # scrolled down: the last tile comes into sight, whole
            s = await pg.evaluate("(() => { const h = document.querySelector('#home'); h.scrollTop = 1e5; const r = [...document.querySelectorAll('#tiles .htile, #mapTile')].map(e => e.getBoundingClientRect().bottom); return [Math.max(...r), innerHeight]; })()"); return s[0] <= s[1]

        async def turn(pg, vp):   # the same opened app at another size (s_fit opens it afresh at each): opening it is half of what these tests cost
            await pg.evaluate("document.querySelector('#home').scrollTop = 0"); await pg.set_viewport_size({"width": vp[0], "height": vp[1]}); await pg.wait_for_timeout(300); await patient.until(pg, "(p => p.width === p.clientWidth && p.height === p.clientHeight)(document.querySelector('#homePic'))", 1600)
        async def s_fit():   # no warning: the whole of Home on one screen
            for k, vp in ALL.items():
                ctx, pg = await page(vp); s = await see(pg, f"home_{k}"); check(f"3_{k}_fits_without_scrolling", s["scroll"] <= 0 and max(b[3] for b in s["each"]) <= s["H"] and bool(s["days"]), [s["scroll"], s["each"]]); sound(k, s); shape(k, s, vp[0] > vp[1])
                if k in UP: check(f"3_{k}_the_picture_has_grown", tall(s["pic"]) >= 200, s["pic"]); check(f"3_{k}_the_words_are_larger", abs(s["word"] / 21 - ZOOM[k]) < .02, s["word"] / 21)
                check(f"3_{k}_no_errors", not pg.errs, pg.errs); await ctx.close()

        async def s_warn():   # warnings: it may scroll, and hides nothing
            for n, w in (("warned", WARN), ("unchecked", None)):
                ctx, pg = await page(ALL["mini"], warn=w)
                for k in ("mini", "11", "13", "mini_side", "11_side", "13_side", "mini_side_safari"):
                    await turn(pg, ALL[k]); s = await see(pg, f"{n}_{k}"); check(f"3_{k}_{n}_says_it", bool(s["warn"]) and ("Gale Warning" in s["text"] if w else "check warnings" in s["text"].lower()), [s["warn"], s["text"][:200]]); sound(f"{k}_{n}", s)
                    check(f"3_{k}_{n}_the_picture_and_the_rest_are_there", tall(s["pic"]) >= 118 and bool(s["days"]) and len(s["each"]) == 4 and s["warn"][3] <= s["chart"][1] + 1 and tall(s["below"]) >= 90, [s["pic"], s["warn"], s["chart"], s["below"]]); check(f"3_{k}_{n}_the_end_can_be_reached", await end(pg))
                await ctx.close()

        async def s_states():
            some = ("mini", "11_side", "13", "mini_side_safari"); nodata, noweather, plain = await page(ALL["mini"], data="none"), await page(ALL["mini"], nws=False), await page(ALL["mini"])
            for k in some:
                side = ALL[k][0] > ALL[k][1]; pg = nodata[1]; await turn(pg, ALL[k]); s = await see(pg, f"nodata_{k}"); check(f"3_{k}_no_data_says_so", "load" in s["text"].lower(), s["text"][:300]); sound(f"{k}_no_data", s); check(f"3_{k}_no_data_end_can_be_reached", await end(pg)); pg = noweather[1]; await turn(pg, ALL[k]); s = await see(pg, f"noweather_{k}"); sound(f"{k}_no_weather", s); check(f"3_{k}_no_weather_end_can_be_reached", await end(pg)); pg = plain[1]; await turn(pg, ALL[k]); await pg.evaluate("document.querySelector('#nextDays').hidden = true"); await patient.until(pg, "(p => p.width === p.clientWidth && p.height === p.clientHeight)(document.querySelector('#homePic'))", 4000); s = await see(pg, f"nodays_{k}"); check(f"3_{k}_without_the_next_days_still_whole", s["scroll"] <= 0, s["scroll"]); sound(f"{k}_no_days", s); shape(f"{k}_no_days", s, side)
                await pg.evaluate("(() => { const n = document.querySelector('#homeNote'); n.textContent = 'A line of news about the data, long enough to need the room of a line of its own on this screen.'; n.hidden = false; document.querySelector('#nextDays').hidden = false; })()"); s = await see(pg, f"note_{k}"); check(f"3_{k}_the_note_stands_under_it_all", bool(s["note"]) and s["note"][1] >= max(b[3] for b in s["each"]) and wide(s["note"]) >= wide(s["head"]) - 2, [s["note"], s["each"]]); sound(f"{k}_note", s); await pg.evaluate("document.querySelector('#homeNote').hidden = true")
            for ctx, _ in (nodata, noweather, plain): await ctx.close()

        async def s_looks():   # four screen styles, the style menu, GitHub's wider letters, larger text, the iPad's own clock and home bar
            for look, st in LOOKS.items():
                ctx, pg = await page(ALL["11"], **st)
                for k in ("11", "11_side"): await turn(pg, ALL[k]); s = await see(pg, f"look_{look}_{k}"); check(f"3_{look}_{k}_fits", s["scroll"] <= 0, s["scroll"]); sound(f"{look}_{k}", s); shape(f"{look}_{k}", s, k == "11_side")
                await ctx.close()
            ctx, pg = await page(ALL["mini"], letters=True)
            for k in (*UP, *SIDE, "mini_side_safari"):
                await turn(pg, ALL[k]); s = await see(pg, f"letters_{k}"); sound(f"{k}_wide_letters", s); check(f"3_{k}_wide_letters_end_can_be_reached", await end(pg))
            await ctx.close(); (ctx, pg), (ctx2, pg2) = await page(ALL["mini"]), await page(ALL["mini"]); await pg2.evaluate("document.documentElement.style.cssText += '; -webkit-text-size-adjust: 130%; text-size-adjust: 130%'")
            for k in ("mini", "11", "13", "mini_side", "11_side", "13_side"):
                await turn(pg, ALL[k]); await pg.evaluate("document.querySelector('#styleBtn').click()"); s = await see(pg, f"menu_{k}"); check(f"3_{k}_the_style_menu_hangs_under_its_button", bool(s["menu"]) and s["menu"][1] >= s["style"][3] - 1 and s["menu"][3] <= s["H"] and abs(s["menu"][2] - s["head"][2]) <= 6, [s["menu"], s["head"], s["style"]]); await pg.evaluate("document.querySelector('#styleBtn').click()")
                await pg.evaluate("([t, b]) => { const s = document.documentElement.style; s.setProperty('--safe-t', t + 'px'); s.setProperty('--safe-b', b + 'px'); }", [24, 20]); s = await see(pg, f"safe_{k}"); check(f"3_{k}_clear_of_the_clock_and_the_home_bar", s["head"][1] >= 24 and max(b[3] for b in s["each"]) <= s["H"] - 20 and s["chart"][3] <= s["H"] - 20 and s["scroll"] <= 0, [s["head"], s["each"], s["scroll"]]); await pg.evaluate("for (const p of ['--safe-t', '--safe-b']) document.documentElement.style.removeProperty(p)")
                await turn(pg2, ALL[k]); s = await see(pg2, f"big_{k}"); sound(f"{k}_larger_text", s); check(f"3_{k}_larger_text_end_can_be_reached", await end(pg2))
            await ctx.close(); await ctx2.close()

        async def s_taps():   # a tap lands on what it was aimed at, at the larger size too
            for k in ("11", "11_side", "13"):
                ctx, pg = await page(ALL[k], warn=WARN)
                for sel, to in (("#homePic", "map"), ("#tiles [data-go=plan]", "plan"), ("#tiles [data-go=groups]", "groups"), ("#tiles [data-go=log]", "log"), ("#tiles [data-go=settings]", "settings"), ("#nextDays td:last-child", "plan"), ("#warnChip", "plan")):
                    await pg.evaluate("sfcT.home.cur === 'home' || (location.hash = '#home')"); await pg.wait_for_timeout(700); check(f"3_{k}_home_before_{sel}", await pg.evaluate("sfcT.home.cur") == "home"); await pg.evaluate("s => document.querySelector(s).scrollIntoView({ block: 'nearest' })", sel); b = await pg.evaluate("s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.right - 12, b.bottom - 12]; }", sel); await pg.touchscreen.tap(*b); await pg.wait_for_timeout(500)
                    at = await pg.evaluate("sfcT.home.cur"); check(f"3_{k}_a_tap_on_{sel}_opens_{to}", at == to, at)
                await ctx.close()

        async def s_turn():
            for a, b in (("11", "11_side"), ("13_side", "13")):
                ctx, pg = await page(ALL[a])
                for k in (b, a): await pg.set_viewport_size({"width": ALL[k][0], "height": ALL[k][1]}); await pg.wait_for_timeout(400); await patient.until(pg, "(p => p.width === p.clientWidth && p.height === p.clientHeight)(document.querySelector('#homePic'))", 1600); s = await see(pg, f"turned_{a}_{k}"); check(f"3_turned_{a}_to_{k}_fits", s["scroll"] <= 0, s["scroll"]); sound(f"turned_{a}_to_{k}", s); shape(f"turned_{a}_to_{k}", s, ALL[k][0] > ALL[k][1])
                was = s["canvas"]; await pg.wait_for_timeout(1500); s = await see(pg); check(f"3_{a}_the_picture_keeps_its_size", s["canvas"] == was, [was, s["canvas"]]); await ctx.close()

        LIST = """(() => { const r = e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom].map(Math.round); }, p = document.querySelector('#ports'); return { W: innerWidth, H: innerHeight, open: !p.hidden, over: p.scrollWidth > p.clientWidth, scroll: p.scrollHeight - p.clientHeight, head: r(p.querySelector('.hphead')), intro: r(document.querySelector('#portsIntro')), shut: r(document.querySelector('#portsClose')),
          list: [...document.querySelectorAll('#portList button')].map(e => [e.innerText.trim(), ...r(e)]), px: parseFloat(getComputedStyle(document.querySelector('#portList button')).fontSize) * (r(document.querySelector('#portList button'))[3] - r(document.querySelector('#portList button'))[1]) / document.querySelector('#portList button').offsetHeight, cut: [...document.querySelectorAll('#portList button')].filter(e => e.scrollWidth > e.clientWidth + 1).map(e => e.innerText) }; })()"""
        async def s_ports():
            plain, wider = await page(ALL["mini"]), await page(ALL["mini"], letters=True)
            for k, vp in ALL.items():
                pg = (wider if k in ("mini", "mini_side") else plain)[1]; to = "DANA POINT" if "OCEANSIDE" in (await pg.evaluate("document.querySelector('#portBtn').innerText")).upper() else "OCEANSIDE"   # another harbor than the one it has, so each tap changes something
                await turn(pg, vp); await pg.evaluate("document.querySelector('#portBtn').click()"); await pg.wait_for_timeout(300); s = await pg.evaluate(LIST); side = vp[0] > vp[1]
                if OUT: await pg.screenshot(path=f"{OUT}/ports_{k}.png")
                L = s["list"]; cols = sorted({b[1] for b in L}); check(f"4_{k}_harbors_in_{'two columns' if side else 'one wide column'}", len(L) >= 12 and len(cols) == (2 if side else 1) and s["head"][2] - s["head"][0] >= min(vp[0] - 60, 990) and max(b[3] for b in L) >= s["head"][2] - 3, [s["head"], L[:3]])
                check(f"4_{k}_north_to_south_row_by_row", all((a[2], a[1]) < (b[2], b[1]) for a, b in zip(L, L[1:])), L); check(f"4_{k}_harbors_whole_and_big", not s["cut"] and not s["over"] and all(b[4] - b[2] >= 52 for b in L) and s["px"] >= (17 if vp[1] <= 700 else 18.5) and s["shut"][3] - s["shut"][1] >= 44, [s["cut"], s["px"], s["shut"]]); check(f"4_{k}_all_harbors_on_one_screen", s["scroll"] <= 0 and s["shut"][2] <= vp[0], s["scroll"])
                b = next(x for x in L if x[0].upper().startswith(to)); await pg.touchscreen.tap(b[3] - 20, b[4] - 10); await patient.until(pg, f"document.querySelector('#portBtn').innerText.toUpperCase().includes('{to}')", 4000); check(f"4_{k}_a_tap_picks_it", to in (await pg.evaluate("document.querySelector('#portBtn').innerText")).upper())
            for ctx, _ in (plain, wider): await ctx.close()
            ctx, pg = await page(SIDE["11_side"], port=False); s = await pg.evaluate(LIST); check("4_the_first_question_too", s["open"] and len({b[1] for b in s["list"]}) == 2, s["list"][:3]); await ctx.close()

        async def s_phones():   # phones, and an iPad's window beside another app: the page they have always had
            for vp, pic, h in (((320, 568), 150, 294), ((390, 844), 118, 262), ((430, 932), 118, 262), ((844, 390), 118, 262), ((932, 430), 118, 262), ((956, 440), 118, 262), ((507, 1180), 118, 262), ((678, 1180), 118, 262)):
                ctx, pg = await page(vp); s = await see(pg, f"phone_{vp[0]}x{vp[1]}"); w = min(640, vp[0] - 32); z = await pg.evaluate("[...document.querySelectorAll('#home, #home > *, #hbar, #ports > *')].map(e => getComputedStyle(e).zoom).filter(z => +z !== 1)"); n = f"5_{vp[0]}x{vp[1]}"
                check(f"{n}_one_column_as_it_was", all(abs(wide(s[k]) - w) <= 1 for k in ("head", "chart", "days", "tiles")) and s["days"][1] > s["chart"][3] and s["each"][0][1] > s["days"][3], [s["head"], s["chart"], s["days"], s["tiles"]]); check(f"{n}_the_picture_as_it_was", tall(s["pic"]) == pic and tall(s["chart"]) == h, [s["pic"], s["chart"]]); check(f"{n}_no_larger_words", not z and abs(s["word"] - 21) < .1, [z, s["word"]])
                await pg.evaluate("document.querySelector('#portBtn').click()"); await pg.wait_for_timeout(200); l = await pg.evaluate(LIST); check(f"{n}_one_column_of_harbors", len({b[1] for b in l["list"]}) == 1 and abs(l["list"][0][3] - l["list"][0][1] - w) <= 1, l["list"][:2]); await ctx.close()

        parts = [s_fit, s_warn, s_states, s_looks, s_taps, s_turn, s_ports, s_phones]
        async def one(f):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        lanes = iter([f for f in parts if not ONLY or f.__name__ in ONLY])
        async def lane():   # two parts at a time, each on pages of its own: the whole file stays well under the gate's five minutes
            for f in lanes: await one(f)
        await asyncio.gather(lane(), lane())
        await br.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)

asyncio.run(main())
