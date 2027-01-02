"""What the app says it saved, and when an update may reload it (requirements O3 and O5): "Save for offline", the whole map and "Map saved" count what is really on the
phone, and an update that arrives never reloads the app over a form, a card or a trip plan with something typed or chosen in it. The update is played (the browser's
"a new worker took over" event); the map tiles are tiny pictures made here.
    python3 tools/run_gate.py --only test_offline_words.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_offline_words.py)"""
import asyncio, base64, json, re, sys, time, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
TILES = ("gis.charttools.noaa.gov", "gis.ngdc.noaa.gov")
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:600] if info is not None else ''}", flush=True)
# a worker already in charge when the page opens, as after a second visit; __update() says a new one took over
WORKER = """(() => { const w = new EventTarget(), reg = { update: async () => {}, installing: null, waiting: null, active: {} }; w.controller = {}; w.ready = Promise.resolve(reg); w.register = async () => reg; w.getRegistration = async () => reg;
  Object.defineProperty(navigator, 'serviceWorker', { configurable: true, get: () => w }); window.__update = () => w.dispatchEvent(new Event('controllerchange')); window.__same = 1; })();"""
SET = """try { if (!localStorage.getItem('sfc.test')) { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: 0, screen: 'day' })); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1');
  localStorage.setItem('sfc.lastBackup', String(Date.now())); } } catch (e) {}"""


async def main():
    js = await asyncio.to_thread(lambda: urllib.request.urlopen(BASE + "app.js", timeout=30).read().decode()); js, n = re.subn(r"""location\.protocol ?=== ?["']https:["']""", 'true', js); assert n   # (updates are taken only over https)
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def page(init='', state=None):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script(WORKER + SET + init); pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.bad = lambda u: False; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            async def net(r):
                u = r.request.url
                if u.startswith(BASE): return await (r.fulfill(status=200, content_type='text/javascript', body=js) if u.split('?')[0].endswith('/app.js') else r.continue_())
                if any(h in u for h in TILES) and 'identify' not in u: return await (r.fulfill(status=503, body='') if pg.bad(u) else r.fulfill(status=200, body=PNG, headers={"Content-Type": "image/png", "Access-Control-Allow-Origin": "*"}))
                await r.abort()
            await pg.route('**/*', net); await pg.goto(BASE + 'index.html', wait_until='domcontentloaded', timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600); return ctx, pg
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        async def until(pg, js_, s=10):
            end = time.time() + s
            while time.time() < end:
                try:
                    if await pg.evaluate(js_): return True
                except Exception: pass
                await asyncio.sleep(.1)
            return False

        # ---- O5: an update arrives
        async def update(pg):   # True: the page was left alone
            await pg.evaluate("__update()"); await pg.wait_for_timeout(700)
            return bool(await until(pg, "document.readyState === 'complete'", 15) and await pg.evaluate("window.__was === 1"))
        ctx, pg = await page()
        async def again(): await pg.goto(BASE + 'licenses.html'); await pg.goto(BASE + 'index.html', wait_until='domcontentloaded')
        async def fresh():
            await until(pg, "document.body.dataset.ready === '1' && document.querySelector('#tiles [data-go=plan]')", 20); await pg.evaluate("window.__was = 1"); await pg.wait_for_timeout(300)
        async def tap(sel): await pg.evaluate("s => document.querySelector(s).click()", sel); await pg.wait_for_timeout(300)
        async def plan(): await tap("#tiles [data-go=plan]"); await pg.wait_for_selector('#hpage [data-pt=trip]'); await tap("#hpage [data-pt=trip]"); await pg.wait_for_selector('#planDays button', state='visible'); await pg.wait_for_timeout(700)
        await fresh(); check("o5_an_update_with_nothing_in_hand_loads_at_once", not await update(pg))
        await fresh(); await plan(); await pg.click('#planDays button >> nth=2'); await pg.select_option('#planFish', index=3); left = await update(pg)
        check("o5_trip_plan_choices_stay", left and await pg.evaluate("document.querySelectorAll('#planDays button')[2].getAttribute('aria-pressed') === 'true'"), left); check("o5_and_the_app_says_when_the_new_version_loads", "loads next time you open it" in await T(pg, '#toast'), await T(pg, '#toast'))
        await again(); await fresh(); await plan(); check("o5_a_trip_plan_only_looked_at_doesnt_hold_an_update_back", not await update(pg))
        async def typed(name, open_, sel, text, keep=None):
            await fresh(); await open_(); await pg.wait_for_selector(sel, state='visible'); await pg.wait_for_timeout(700); await pg.fill(sel, text); await pg.evaluate("document.activeElement.blur()"); left = await update(pg); v = await pg.evaluate("s => (document.querySelector(s) || {}).value", sel)
            check(name, left and v == text, [left, v]); await again()
        await typed("o5_a_group_name_stays", lambda: tap('#crewNew'), '#cwName', 'Test boat crew')
        await typed("o5_a_spot_name_stays", lambda: pg.evaluate("(() => { const f = document.querySelector('#spotForm'); document.body.dataset.sec = 'map'; f.hidden = false; })()"), '#sfName', 'Kelp edge')
        await typed("o5_feedback_stays", lambda: pg.evaluate("document.querySelector('#fbForm').hidden = false"), '#fbText', 'The tide card')
        CARD = "(h => { const c = document.querySelector('#crewCard'); c.innerHTML = h; c.hidden = false; })"
        chat = '<div class="chsend"><input class="txt" id="chText"></div>'
        await typed("o5_a_chat_message_stays", lambda: pg.evaluate(CARD + f"({json.dumps(chat)})"), '#chText', 'At the 9 mile')
        await fresh(); await pg.evaluate(CARD + """('<p>Tell a group</p><div class="chips" role="group"><button type="button" id="k1">A spot</button></div><select id="k2"><option>a<option>b</select>')"""); await tap('#k1'); check("o5_choices_on_an_open_card_stay", await update(pg))
        await pg.evaluate("document.querySelector('#crewCard').hidden = true"); check("o5_and_a_closed_card_no_longer_holds_it_back", not await update(pg)); await fresh()
        check("no_page_errors_o5", not pg.errs, pg.errs[:3]); await ctx.close()

        # ---- O3: what was really stored. FULL: the phone takes n tiles and refuses the rest
        FULL = "window.__room = 1e9; { const put = Cache.prototype.put; Cache.prototype.put = function (q, r) { if (window.__room-- <= 0) return Promise.reject(new DOMException('full', 'QuotaExceededError')); return put.call(this, q, r); }; }"
        ctx, pg = await page(FULL)
        KEPT = "k => caches.open(k).then(c => c.keys()).then(k => k.length)"; CARDTXT = "[...document.querySelectorAll('.hcard, [data-card], button')].map(e => e.innerText.replace(/\\s+/g, ' ')).find(t => /Map (partly|not)|nm around .+ saved/.test(t)) || ''"
        async def boat(room, bad=lambda u: False):
            pg.bad = bad; await pg.evaluate("n => { __room = n; for (const k of ['sfc.boat']) localStorage.removeItem(k); return caches.delete('sfc-keep'); }", room); await pg.evaluate("document.querySelector('#toast').textContent = ''; document.querySelector('#boatGo').click()"); await pg.wait_for_timeout(400)
            assert await until(pg, "!document.querySelector('#boatGo').disabled", 60); await pg.wait_for_timeout(300)
            return {"toast": await pg.evaluate("document.querySelector('#toast').textContent"), "line": await pg.evaluate("document.querySelector('#boatList li').innerText"), "mark": await pg.evaluate("document.querySelector('#boatList li').className"), "btn": await pg.evaluate("document.querySelector('#boatGo').textContent"), "rec": await pg.evaluate("JSON.parse(localStorage.getItem('sfc.boat'))"), "kept": await pg.evaluate(KEPT, 'sfc-keep'), "card": await pg.evaluate(CARDTXT)}
        await until(pg, "document.querySelector('#tiles [data-go=plan]')"); await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await pg.wait_for_timeout(700)
        g = await boat(1e9); n = g["rec"]["n"]; check("o3_everything_stored_names_saved_area", n > 50 and g["kept"] == n and g["rec"]["failed"] == 0 and g["toast"].startswith("Offline: " + str(g["rec"]["nm"]) + " nm around " + g["rec"]["port"] + " saved") and "missing" not in g["toast"] and g["mark"] == "ok" and f"{g['rec']['nm']} nm around {g['rec']['port']} saved" in g["card"], g)
        g = await boat(12); check("o3_a_full_phone_says_so_and_how_much_is_saved", g["kept"] == 12 and "This phone is full: only 12 of" in g["toast"] and g["rec"]["failed"] == n - 12, g)
        check("o3_a_full_phone_gets_no_tick_and_no_map_saved", g["mark"] == "old" and "only 12 of" in g["line"] and g["btn"] == f"Retry {n - 12:,} tiles" and "Map partly saved" in g["card"], g)
        k = [0]
        def one_in_five(u): k[0] += 1; return k[0] % 5 != 0
        seen = {}
        def lost(u): return seen.setdefault(u, one_in_five(u))
        g = await boat(1e9, lost); n5 = g["kept"]; check("o3_map_servers_that_dont_answer_get_no_tick_either", 0 < n5 < n * .5 and g["rec"]["failed"] == n - n5 and f"Only {n5} of" in g["toast"].replace(',', '') and "better signal" in g["toast"] and g["mark"] == "old" and "Map partly saved" in g["card"], g)
        # the whole map: the same, by its own cache (a short list stands in for the 3,700 tiles)
        async def whole(room, bad=lambda u: False):
            pg.bad = bad; await pg.evaluate("n => { __room = n; localStorage.removeItem('sfc.wholeMap'); return Promise.all(['sfc-keep-all', 'sfc-keep'].map(k => caches.delete(k))); }", room)
            await pg.evaluate("document.querySelector('#wholeGo').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#wholeGo').click()"); await pg.wait_for_timeout(300)
            assert await until(pg, "localStorage.getItem('sfc.wholeMap')", 90); await pg.wait_for_timeout(500)
            return {"toast": await pg.evaluate("document.querySelector('#toast').textContent"), "line": await pg.evaluate("document.querySelectorAll('#boatList li')[1].innerText"), "mark": await pg.evaluate("document.querySelectorAll('#boatList li')[1].className"), "rec": await pg.evaluate("JSON.parse(localStorage.getItem('sfc.wholeMap'))"), "kept": await pg.evaluate(KEPT, 'sfc-keep-all')}
        g = await whole(40); check("o3_the_whole_map_on_a_full_phone_says_what_is_saved", g["kept"] == 40 and g["rec"]["n"] == 40 and g["rec"]["stopped"] and "This phone is full: only 40 of" in g["toast"] and g["mark"] == "old" and "Whole map saved" not in g["line"], g)
        check("no_page_errors_o3", not pg.errs, pg.errs[:3]); await ctx.close(); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
