"""v0.8.5: the view bars fold
- the Bottom, Temps and Wind bars each have a ▾ in the corner; tapping it folds the bar to one line that says what's picked
  (Temps: "🌡️ Temperature · Best guess"; Wind: "💨 Wind · <time>"; Bottom: "🗺️ Blue map · ..."), and tapping that line opens it
- each view remembers its own choice, across views and a reload; a folded Temps bar still flags a heads-up with ⚠️
- the ▾ never sits on top of a button in the bar's first row

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v085.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "temps", "ov": "temp", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}
BAR = """id => { const b = document.querySelector('#' + id); return { folded: b.classList.contains('folded'), h: b.offsetHeight, sum: b.querySelector('.barsum').textContent,
  btn: b.querySelector('.barfold').textContent, exp: b.querySelector('.barfold').getAttribute('aria-expanded') }; }"""
CLEAR = """id => { const b = document.querySelector('#' + id), f = b.querySelector('.barfold').getBoundingClientRect(); const row = b.querySelector(':scope > div');
  return [...row.querySelectorAll('button')].filter(x => x.offsetParent).every(x => { const r = x.getBoundingClientRect(), c = (x.closest('.optrow') || row).getBoundingClientRect();
    const left = Math.max(r.left, c.left), right = Math.min(r.right, c.right);   // the part you can see (a strip that scrolls clips the rest)
    return right <= left || right <= f.left + 1 || r.bottom <= f.top || r.top >= f.bottom; }); }"""

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)

        t0 = await pg.evaluate(BAR, "dayBar")
        check("temps_open_with_fold_button", not t0["folded"] and t0["btn"] == "▾" and t0["exp"] == "true" and t0["h"] > 100, t0)
        check("temps_button_clear", await pg.evaluate(CLEAR, "dayBar"))
        await pg.click("#dayBar .barfold"); await pg.wait_for_timeout(300)
        t1 = await pg.evaluate(BAR, "dayBar"); out["temps_folded"] = t1
        check("temps_folds_to_one_line", t1["folded"] and t1["h"] <= 46 and t1["sum"] == "🌡️ Temperature · Best guess" and t1["btn"] == "▴" and t1["exp"] == "false", t1)
        await pg.click("#ovPick [data-ov=chl]") if False else None
        # Wind: its own setting (open), then fold it
        await pg.click("#modes [data-mode=wind]"); await pg.wait_for_timeout(2500)
        w0 = await pg.evaluate(BAR, "wxBar")
        check("wind_keeps_its_own", not w0["folded"] and w0["h"] > 80, w0)
        check("wind_button_clear", await pg.evaluate(CLEAR, "wxBar"))
        await pg.click("#wxBar .barfold"); await pg.wait_for_timeout(300)
        w1 = await pg.evaluate(BAR, "wxBar"); lab = await pg.text_content("#wxLabel")
        check("wind_folds", w1["folded"] and w1["sum"] == f"💨 Wind · {lab}", (w1, lab))
        # Bottom
        await pg.click("#modes [data-mode=gray]"); await pg.wait_for_timeout(1500)
        check("bottom_button_clear", await pg.evaluate(CLEAR, "botBar"))
        await pg.click("#botBar .barfold"); await pg.wait_for_timeout(300)
        g1 = await pg.evaluate(BAR, "botBar")
        check("bottom_folds", g1["folded"] and g1["sum"].startswith("🗺️ Blue map"), g1)
        # back to Temps: still folded; tap the line to open
        await pg.evaluate("(b => b.getAttribute('aria-pressed') === 'true' || b.click())(document.querySelector('#btnTemps'))"); await pg.wait_for_timeout(1200)
        check("temps_still_folded", (await pg.evaluate(BAR, "dayBar"))["folded"])
        await pg.click("#dayBar .barsum"); await pg.wait_for_timeout(300)
        check("tap_line_opens", not (await pg.evaluate(BAR, "dayBar"))["folded"])
        await pg.click("#dayBar .barfold"); await pg.wait_for_timeout(200)
        # survives a reload
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)
        check("reload_keeps_fold", (await pg.evaluate(BAR, "dayBar"))["folded"] and json.loads(await pg.evaluate("localStorage.getItem('sfc.state')"))["fold"] == {"temps": True, "wind": True, "bottom": True})
        check("no_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
