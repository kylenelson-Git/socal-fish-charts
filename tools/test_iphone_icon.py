"""The app opened from an iPhone's Home Screen icon (Duet's report and Kyle's two screenshots, Dec 22, 2026): a gray band over the clock, and the
page ending one status bar short of the bottom. Chromium can't draw either, so this checks what the fix rests on:
  - iOS 26 tints the clock area with the page's background color, and <body>'s wins over <html>'s (measured: the band and the strip under the page were both
    <body>'s color), so an icon's <body> is the dark color of the strip behind the clock, in every look;
  - iOS makes the page the whole screen once <html> is as tall as the screen (WebKit bug 301108's workaround), and nothing scrolls because of it;
  - the bottom buttons skip the home bar's space only while the page really ends short under a see-through clock area, and not when the clock has its own bar.
Whether the band and the gap are gone can only be seen on a real iPhone.
    python3 tools/run_gate.py --only test_iphone_icon.py"""
import asyncio, json, os, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('ICON_SHOTS', '/tmp/icon-shots'); os.makedirs(OUT, exist_ok=True)
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148"
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700]}", flush=True)
READ = """(() => { const de = document.documentElement, cs = getComputedStyle(de), bg = e => getComputedStyle(e).backgroundColor, h = document.querySelector('#hbar'), s = document.querySelector('#sheet');
  const probe = document.createElement('i'); probe.style.cssText = 'position:fixed;visibility:hidden;padding-top:var(--safe-t);padding-bottom:var(--safe-b);background:var(--hband)'; document.body.append(probe);
  const p = getComputedStyle(probe), o = { body: bg(document.body), band: p.backgroundColor, root: bg(de), top: parseFloat(p.paddingTop), bottom: parseFloat(p.paddingBottom), html: de.getBoundingClientRect().height, min: cs.minHeight,
    vh: innerHeight, scrolls: de.scrollHeight > innerHeight + 1 && (scrollTo(0, 60), scrollY > 0), map: Math.round(document.querySelector('#map').getBoundingClientRect().bottom), home: Math.round(document.querySelector('#home').getBoundingClientRect().bottom), gap: de.classList.contains('iosgap') };
  probe.remove(); scrollTo(0, 0); return o; })()"""
def lum(c):
    v = [float(x) / 255 for x in c[c.index("(") + 1:-1].split(",")[:3]]; v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(h, top, icon=True, look="day", path="index.html", w=390, screen=(390, 844)):
            """An iPhone page `h` points tall on an 844-point screen, with `top` points of clock area over it."""
            ctx = await b.new_context(viewport={'width': w, 'height': h}, screen={'width': screen[0], 'height': screen[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', user_agent=UA)
            await ctx.add_init_script(("Object.defineProperty(navigator, 'standalone', { get: () => true });" if icon else "")
                + "localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', "
                + json.dumps(json.dumps({"port": 2, **LOOKS[look]})) + ");")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
            cdp = await ctx.new_cdp_session(pg); await cdp.send("Emulation.setSafeAreaInsetsOverride", {"insets": {"top": top, "bottom": 34, "left": 0, "right": 0}})
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.goto(BASE + path); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(3300)   # (the gap is measured again up to 3 s in)
            return ctx, pg, errs
        async def look_at(look):
            ctx, pg, errs = await phone(797, 47, look=look)
            for where, go in (("home", None), ("map", "document.querySelector('#mapTile').click()"), ("log", "document.querySelector('#brandHome').click(); document.querySelector('#tiles [data-go=log]').click()")):
                if go: await pg.evaluate(go); await pg.wait_for_timeout(700)
                r = await pg.evaluate(READ)
                check(f"{look}_{where}: behind_the_clock_the_page_color_is_the_dark_strips_own", r["body"] == r["band"] and lum(r["body"]) < .02, r)
                if look in ("day", "nv"): await pg.screenshot(path=f"{OUT}/{look}-{where}.png")
            check(f"{look}: no_page_errors", not errs, errs); await ctx.close()
        await asyncio.gather(look_at("day"), look_at("nv")); await asyncio.gather(look_at("sun"), look_at("night"))

        # the page iOS cut short: <html> asks for the whole screen, and the page neither scrolls nor moves
        ctx, pg, errs = await phone(797, 47); r = await pg.evaluate(READ)
        check("a_short_page_asks_for_the_whole_screen", "100% + 47px" in r["min"], r)   # (and never more than the screen: the first part of min())
        check("asking_doesnt_make_it_scroll", not r["scrolls"], r)
        check("while_its_short_the_bottom_isnt_padded_twice", r["gap"] and r["bottom"] == 0, r)
        # iOS gives it the whole screen: the bottom clears the home bar, and everything reaches the edge
        await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(600); r = await pg.evaluate(READ)
        check("full_height_the_buttons_clear_the_home_bar", not r["gap"] and r["bottom"] == 22, r)
        check("full_height_the_map_and_home_reach_the_bottom_edge", r["map"] == 844 and r["home"] == 844 and round(r["html"]) == 844 and not r["scrolls"], r)
        check("no_page_errors", not errs, errs); await ctx.close()
        # an icon whose clock has a bar of its own: the page starts below it and reaches the bottom, so the home bar's space stays
        ctx, pg, errs = await phone(797, 0); r = await pg.evaluate(READ)
        check("with_a_bar_behind_the_clock_the_home_bars_space_stays", not r["gap"] and r["bottom"] == 22 and round(r["html"]) == 797 and not r["scrolls"], r); await ctx.close()
        # on its side there's no clock area
        ctx, pg, errs = await phone(390, 0, w=844); r = await pg.evaluate(READ)
        check("on_its_side_nothing_changes", round(r["html"]) == 390 and not r["scrolls"] and not r["gap"], r); await ctx.close()
        # Safari and every other browser: as before
        ctx, pg, errs = await phone(797, 47, icon=False); r = await pg.evaluate(READ)
        check("in_a_browser_nothing_changes", r["body"] != r["band"] and round(r["html"]) == 797 and r["min"] in ("auto", "0px") and r["bottom"] == 22, r); await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); return 1 if fails else 0
sys.exit(asyncio.run(main()))
