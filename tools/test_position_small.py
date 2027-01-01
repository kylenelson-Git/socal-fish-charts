"""Small faults found beside test_position_words.py's (Dec 24, 2026): a fish that's closed today says so as it's picked (RULES-1), a route's name and its keyboard (NAV-4), an unsaved route
closed by mistake (NAV-5), a screen the phone won't keep on (NAV-7), renaming a spot (SP3) and a rough or old GPS position in Save a spot (SP5). Every position here is made up.
    python3 tools/run_gate.py --only test_position_small.py      (ONLY=route,... runs some of its parts)"""
import asyncio, datetime, json, math, os, sys
from playwright.async_api import async_playwright
from target_species import enable_targets
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('WORDS_SHOTS', '/tmp/words-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Fri Dec 11, 12:15 PM Pacific
JAN = datetime.datetime(2027, 1, 5, 18, 0, tzinfo=datetime.timezone.utc)
SIZES = {"320": (320, 568), "390": (390, 844), "side_small": (568, 320)}
A, T = (33.4000, -117.8000), (33.3000, -117.8000)   # open water, and a spot 6 nm due south of it
def by(p, brg, nm): r = math.radians(brg); return (p[0] + nm / 60 * math.cos(r), p[1] + nm / 60 * math.sin(r) / math.cos(math.radians(p[0])))
KN = 1 / 1.94384
# a GPS the test drives, which feeds every part of the app that is listening, as a phone does; and a phone that may refuse to stay lit
MOCK = """(() => { const on = new Map(), w = []; let n = 0;
  const g = { watchPosition(a, b) { const k = ++n; on.set(k, [a, b]); return k; }, clearWatch(k) { on.delete(k); }, getCurrentPosition(a, b, o) { window.__asked = (window.__asked || 0) + 1; window.__opts = o; w.push([a, b]); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  const pos = (lat, lon, accuracy = 6, speed = null, heading = null, old = 0) => ({ coords: { latitude: lat, longitude: lon, accuracy, speed, heading }, timestamp: Date.now() - old });
  window.__fix = (...a) => { const p = pos(...a); for (const [f] of [...on.values()]) f(p); }; window.__one = (...a) => { const p = pos(...a); for (const [f] of w.splice(0)) f(p); return p; }; window.__none = () => { for (const [, f] of w.splice(0)) f({ code: 3 }); };
  window.__err = code => { const was = [...on]; if (code === 1) for (const [k] of was) on.delete(k); for (const [, [, f]] of was) f({ code }); };
  window.__buzz = 0; Object.defineProperty(Navigator.prototype, 'vibrate', { value: () => { window.__buzz++; return true; } });
  Object.defineProperty(Navigator.prototype, 'wakeLock', { get: () => window.__dim === 'none' ? undefined : { request: () => window.__dim ? Promise.reject(new DOMException('battery low', 'NotAllowedError')) : Promise.resolve({ release() {} }) } }); })();"""
STATE = """(() => { const $ = s => document.querySelector(s), vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', txt = s => vis($(s)) ? $(s).innerText.replace(/\\s+/g, ' ').trim() : '';
  const pill = $('#recPill'), room = () => { const r = document.createRange(); r.selectNodeContents(pill.firstChild); const a = r.getBoundingClientRect(), b = pill.querySelector('b').getBoundingClientRect(), p = pill.getBoundingClientRect(); return a.left >= p.left && b.left - a.right >= 2 && p.right <= innerWidth && p.left >= 0; };
  return { toast: txt('#toast'), pill: txt('#recPill'), pillFits: !vis(pill) || !pill.querySelector('b') || room(), loc: vis($('#locCard')), big: txt('#navDash .nd-big'), sub: txt('#navDash .nd-t small'), msg: txt('#navDash .nd-msg'), arrow: ($('#navDash .nd-steer') || {}).className || '',
    tiles: Object.fromEntries([...document.querySelectorAll('#navDash .nd')].map(d => [d.querySelector('small').textContent, [d.querySelector('b').textContent, d.querySelector('i').textContent.trim()]])), nums: [...document.querySelectorAll('#navNums .nb')].map(e => e.innerText.replace(/\\s+/g, ' ').trim()), thinSub: txt('#navSub'), back: txt('#navBack'),
    buzz: window.__buzz, key: $('#legend') && !$('#legend').hidden ? txt('#legend') : '', keyName: $('#legend').getAttribute('aria-label') || '', over: document.documentElement.scrollWidth > innerWidth, sec: document.body.dataset.sec || '' }; })()"""
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:700] if info is not None else ''}", flush=True)

async def main():
    only = [x for x in os.environ.get('ONLY', '').split(',') if x]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(vp=(390, 844), state=None, when=FIX, seed='', mpa=None, go=True, targets=False):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block')
            await ctx.add_init_script(MOCK + seed + "if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); "
                + f"localStorage.setItem('sfc.state', {json.dumps(json.dumps({'port': 2, 'mode': 'temps', 'speed': 20, 'navDash': True, **(state or {})}))}); }}")
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.install(time=when)
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            if mpa: await pg.route('**/data/mpa.json*', mpa)
            if targets: await enable_targets(pg)
            await pg.goto(BASE); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600)
            if go: await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.wait_for_timeout(400)
            return ctx, pg, errs
        async def st(pg, ms=150): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def js(pg, code, ms=250): await pg.evaluate(f"void ({code})"); return await st(pg, ms)
        async def quiet(pg): await pg.evaluate("document.querySelector('#toast').hidden = true")
        async def fix(pg, at, acc=6, kn=None, brg=None, ms=120): await pg.evaluate("a => window.__fix(...a)", [*at, acc, None if kn is None else kn * KN, brg]); return await st(pg, ms)
        async def shot(pg, name): await pg.screenshot(path=f"{OUT}/{name}.png")
        async def close(ctx, name, errs): check(f"{name}_no_page_errors", not errs, errs); await ctx.close()
        async def record(pg): return await js(pg, "document.querySelector('#btnTrack').click()", 200)
        async def stop(pg): await js(pg, "document.querySelector('#recPill').click()", 100); return await js(pg, "document.querySelector('#recPill').click()", 300)

        async def closed():   # RULES-1: what's closed on the day is called closed as it's picked
            pick = lambda pg, k: js(pg, f"document.querySelector('#presets [data-preset={k}]').click()", 250)
            ctx, pg, errs = await page(targets=True, when=JAN)
            for k, name, word in (("rockfish", "Rockfish", "closed Jan 1 through Mar 31"), ("sheephead", "Sheephead", "closed Jan 1 through the last day of February"), ("lingcod", "Lingcod", "closed Jan 1 through Mar 31")):
                s = await pick(pg, k); check(f"january_{k}", s["toast"].replace("⚠️", "").strip().startswith(f"{name}: closed today.") and word in s["toast"] and not s["over"], s["toast"])
                if k == "rockfish": await pg.evaluate("document.querySelector('#sheet').dataset.state !== 'closed' && document.querySelector('#sheetClose, #sheet .x')?.click()"); await shot(pg, "390-january-rockfish")
            s = await pick(pg, "blackseabass"); check("a_fish_thats_never_kept", "sea bass isn’t allowed in California" in s["toast"] and "closed today" not in s["toast"], s["toast"]); await quiet(pg); s = await pick(pg, "halibut"); check("an_open_one_has_no_such_word", "closed" not in s["toast"], s["toast"]); await close(ctx, "january", errs)
            ctx, pg, errs = await page(targets=True); [await pick(pg, k) for k in ("sheephead",)]; s = await st(pg); check("in_december_its_open", "closed" not in s["toast"], s["toast"]); await close(ctx, "december", errs)
            ctx, pg, errs = await page(targets=True, when=datetime.datetime(2027, 1, 1, 7, 30, tzinfo=datetime.timezone.utc)); s = await pick(pg, "sheephead"); a = s["toast"]; await quiet(pg); await pg.clock.fast_forward(3600000); s = await pick(pg, "sheephead"); check("the_day_turns_at_midnight_here", "closed" not in a and "closed today" in s["toast"], [a, s["toast"]]); await close(ctx, "midnight", errs)
            ctx, pg, errs = await page(targets=True, when=datetime.datetime(2027, 8, 5, 18, 0, tzinfo=datetime.timezone.utc)); s = await pick(pg, "rockfish"); check("unsettled_rules_arent_called_closed_or_open", "2027 rules unconfirmed" in s["toast"] and "closed today" not in s["toast"], s["toast"]); await close(ctx, "august", errs)

        PTS = "document.querySelectorAll('#map .rpt').length"
        async def draw(pg):   # three points, by finger
            await js(pg, f"sfcT.map.stop().setView([{A[0]}, {A[1]}], 11, {{ animate: false }})"); await js(pg, "document.querySelector('#btnRuler').click()")
            for x, y in ((120, 420), (200, 520), (260, 400)): await pg.touchscreen.tap(x, y); await pg.wait_for_timeout(450)
        async def route():   # NAV-4 and NAV-5
            ctx, pg, errs = await page(); await draw(pg); n = await pg.evaluate(PTS); await pg.click('#rbSave'); await pg.wait_for_timeout(200); await pg.fill('#rbName', 'Morning run'); await pg.touchscreen.tap(90, 380); await pg.wait_for_timeout(400)
            a = await pg.evaluate(f"[{PTS}, document.activeElement.id, (document.querySelector('#rbName') || {{}}).value]"); check("a_tap_that_puts_the_keyboard_away_adds_no_point", n == 3 and a == [3, "", "Morning run"] or a[0] == 3 and a[1] != "rbName" and a[2] == "Morning run", [n, a])
            await pg.wait_for_timeout(800); await pg.touchscreen.tap(90, 380); await pg.wait_for_timeout(400); check("the_next_tap_does", await pg.evaluate(PTS) == 4, await pg.evaluate(PTS)); await pg.click('#rbSave'); await pg.wait_for_timeout(300); r = await pg.evaluate("JSON.parse(localStorage['sfc.routes']).map(r => [r.name, r.pts.length])"); check("saved_as_drawn", r == [["Morning run", 4]], r); s = await st(pg); check("a_saved_route_has_nothing_to_undo", "Saved Morning run" in s["toast"], s["toast"]); await close(ctx, "naming", errs)
            ctx, pg, errs = await page(); await draw(pg); t = await pg.inner_text('#rbTotal'); await pg.click('#rbClose'); s = await st(pg); await shot(pg, "390-route-closed"); check("closing_an_unsaved_route_offers_undo", "Undo" in s["toast"] and await pg.evaluate(PTS) == 0, s["toast"]); await pg.click('#toast .undo'); await pg.wait_for_timeout(300); check("undo_brings_it_back_whole", await pg.evaluate(PTS) == 3 and await pg.inner_text('#rbTotal') == t, [await pg.evaluate(PTS), t])
            await pg.evaluate("document.querySelector('#btnRuler').click()"); s = await st(pg); check("so_does_the_ruler_button", "Undo" in s["toast"], s["toast"]); await pg.evaluate("document.querySelector('#btnRuler').click()"); await pg.touchscreen.tap(150, 420); await pg.wait_for_timeout(400); await pg.touchscreen.tap(220, 470); await pg.wait_for_timeout(400); await pg.click('#toast .undo'); s = await st(pg); check("over_a_new_route_that_one_can_come_back_too", await pg.evaluate(PTS) == 3 and "Undo" in s["toast"], [await pg.evaluate(PTS), s["toast"]])
            await pg.click('#toast .undo'); await pg.wait_for_timeout(300); check("and_does", await pg.evaluate(PTS) == 2, await pg.evaluate(PTS)); await quiet(pg); await pg.click('#rbUndo'); await pg.click('#rbClose'); s = await st(pg); check("one_point_isnt_a_route", not s["toast"], s["toast"]); await close(ctx, "route", errs)
        async def lit():   # NAV-7
            for name, seed, stays in (("granted", "", True), ("refused", "window.__dim = 1;", False), ("not_there", "window.__dim = 'none';", False)):
                ctx, pg, errs = await page(seed=seed); s = await record(pg); await shot(pg, f"390-record-{name}"); check(f"screen_{name}", ("the screen stays on" in s["toast"]) == stays and "tap it to copy your position" in s["toast"] and "Keep the app open" in s["toast"] and (stays or "the screen on" in s["toast"]), s["toast"]); await close(ctx, f"lit_{name}", errs)
        async def rename():   # SP3
            mk = lambda n, la: {"name": n, "lat": la, "lon": -117.8, "type": "pin", "t": "2026-12-01T00:00:00Z"}; seed = f"localStorage.setItem('sfc.marks', {json.dumps(json.dumps([mk('Long name of a reef', 33.4), mk('Second', 33.41), mk('Third', 33.42)]))});"; seed = f"if (!localStorage.getItem('sfc.test')) {{ {seed} }}"
            for k in ("320", "390"):
                ctx, pg, errs = await page(SIZES[k], seed=seed); await pg.evaluate("location.hash = 'log'"); await pg.wait_for_timeout(700); await pg.click('button[data-lt=spots]'); await pg.wait_for_timeout(300); await pg.click('[data-sa=more]'); await pg.wait_for_timeout(500)
                await pg.evaluate("[...document.querySelectorAll('#markList [data-ed]')].slice(0, 2).forEach(e => e.click())"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#markList input').scrollIntoView({ block: 'center' })"); await shot(pg, f"{k}-rename")
                w = await pg.evaluate("[...document.querySelectorAll('#markList li:has(input)')].map(li => { const b = q => { const r = li.querySelector(q).getBoundingClientRect(); return [r.left, r.right, r.width].map(Math.round); }; return [b('input'), b('select'), b('[data-ok]'), innerWidth]; })"); check(f"{k}_the_name_can_be_read", len(w) == 2 and all(x[0][2] >= 200 and max(y[1] for y in x[:3]) <= x[3] for x in w), w)
                await pg.evaluate("(() => { const i = document.querySelectorAll('#markList input'); i[0].value = 'Reef one'; i[1].value = 'Half typ'; i[0].closest('li').querySelector('[data-ok]').click(); })()"); await pg.wait_for_timeout(300); r = await pg.evaluate("[JSON.parse(localStorage['sfc.marks']).map(m => m.name), [...document.querySelectorAll('#markList input')].map(i => i.value), document.querySelectorAll('#markList li').length]"); check(f"{k}_saving_one_row_keeps_the_name_typed_in_another", r == [["Reef one", "Second", "Third"], ["Half typ"], 3], r)
                await pg.evaluate("[...document.querySelectorAll('#markList [data-del]')].pop().click()"); await pg.locator('#deleteAsk[open]').get_by_role('button', name='Delete', exact=True).click(); await pg.wait_for_timeout(300); r = await pg.evaluate("[JSON.parse(localStorage['sfc.marks']).map(m => m.name), [...document.querySelectorAll('#markList input')].map(i => i.value)]"); check(f"{k}_so_does_deleting_one", r == [["Reef one", "Second"], ["Half typ"]], r); await close(ctx, f"rename_{k}", errs)
        async def spot():   # SP5
            ctx, pg, errs = await page(); go = lambda: js(pg, "document.querySelector('#btnSpot').click()", 300); pos = lambda: pg.evaluate("document.querySelector('#spotForm').hidden ? '' : document.querySelector('#sfPos').textContent"); shut = lambda: js(pg, "document.querySelector('#sfClose').click()")
            await go(); await pg.evaluate("a => void window.__one(...a)", [*A, 5000]); await pg.wait_for_timeout(300); t = await pos(); await shot(pg, "390-spot-rough"); check("a_rough_position_says_how_rough", "your GPS position, within about 2.7 nm" in t, t); await shut(); await go(); check("and_isnt_used_again", await pos() == "", await pos())
            await pg.evaluate("a => void window.__one(...a)", [*A, 8]); await pg.wait_for_timeout(300); t = await pos(); check("a_good_one_reads_as_before", t.endswith("· your GPS position"), t); await shut(); await go(); check("three_seconds_later_its_still_good", (await pos()).endswith("· your GPS position"), await pos()); await shut()
            await pg.clock.fast_forward(20000); n = await pg.evaluate("window.__asked"); await go(); t = await pos(); check("twenty_seconds_later_the_phone_is_asked_again", t == "" and await pg.evaluate("window.__asked") == n + 1 and await pg.evaluate("window.__opts.maximumAge") <= 5000, [t, await pg.evaluate("window.__opts")])
            await pg.evaluate("window.__none()"); await pg.wait_for_timeout(300); t = await pos(); check("with_no_answer_the_last_one_with_its_age", "33° 24.000" in t and "your GPS position 2" in t and "seconds ago" in t, t); await close(ctx, "spot", errs)

        for f in PARTS(locals()):
            if not only or f.__name__ in only: await f()
        await b.close()
def PARTS(here): return [here[n] for n in ("closed", "route", "lit", "rename", "spot") if n in here]
asyncio.run(main())
print(f"{passes} passed, {len(fails)} failed" + (": " + ", ".join(fails) if fails else "")); sys.exit(1 if fails else 0)
