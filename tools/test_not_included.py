"""Ocean data the other site's server won't give, or its script says isn't included (Dec 23, 2026: criteria 13 to 15). All names and positions here are made up.
- the screen says why in the same few words everywhere: sign in, not included, or connect to check the subscription. Never missing, never old
- the person's own spots, catches and backup, the weather warnings, the no-fishing areas, tides and the charts go on as before
- a kept copy isn't shown when the answer is no, and the next yes brings the day's data in without a restart
- a server fault is still said as one, in the words the free app always used

    python3 tools/run_gate.py --only test_not_included.py
"""
import asyncio, datetime as dt, json, os, re, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = os.environ.get("NOT_INCLUDED_SHOTS")
out, fails, errs = {}, [], []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:900]}"
    if not ok: fails.append(name)
META, SPOT = "<meta name=\"sfc-site\" content='{}'>", "<!-- site scripts -->"
MARK = {"id": "m0000000a", "name": "Alpha", "lat": 33.21, "lon": -117.55, "type": "pin", "t": "2026-12-01T00:00:00.000Z"}
CATCH = {"id": "c1", "v": 1, "t": "2026-11-30T15:20:00.000Z", "lat": 33.20111, "lon": -117.50222, "src": "gps", "species": "Calico bass", "count": 1, "kept": "released", "size": None, "bait": "", "method": "", "notes": "", "photo": None, "cond": {}}
OCEAN = re.compile(r"/data/(app|currents|curfc|pastcur|now|history|wind|bait|landings|kelp|baja)\.json|/data/past/")
ANY = {"Access-Control-Allow-Origin": "*"}
SAY = {"signin": "Sign in to see ocean data", "plan": "Ocean data isn’t included", "signal": "Connect to check your subscription"}
PLUG = """(() => { const d = window.sfcDoor; window.__open = []; d.on('settings', e => { e.top.innerHTML = '<div class="hsetcard"><div><h2>Account</h2><p>Stand-in</p></div></div>'; });
  d.on('page', e => { __open.push(e.name); e.root.innerHTML = '<div class="hsetcard"><div><h2>Stand-in</h2></div></div>'; }); %s; d.pages(['account', 'subscribe']); })();"""
async def phone(b, status=None, gate="", site=True):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2 if SHOTS else 1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    ctx.status = status; ctx.asked = []
    st = {"sfc.state": {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False}, "sfc.ver": "9.9.9", "sfc.tipsSeen": 1, "sfc.portSet": 1, "sfc.marks": [MARK]}
    await ctx.add_init_script("if (!localStorage.getItem('seeded')) { localStorage.setItem('seeded', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); for (const [k, v] of Object.entries(%s)) localStorage.setItem(k, JSON.stringify(v)); }" % json.dumps(st))
    await fresh_data(ctx)
    async def sea(route):
        ctx.asked.append(route.request.url.split("/data/")[1].split("?")[0])
        if ctx.status: await route.fulfill(status=ctx.status, json={"error": "no"})
        else: await route.fallback()
    await ctx.route(OCEAN, sea)
    # NOAA's tides and the weather warnings answer, so what's missing on the screen is the ocean data only
    async def tides(route):
        q = dict(x.split("=", 1) for x in route.request.url.split("?")[1].split("&")); d0 = dt.datetime.strptime(q.get("begin_date", "20261211")[:8], "%Y%m%d")
        await route.fulfill(headers=ANY, json={"predictions": [{"t": (d0 + dt.timedelta(days=d, hours=h)).strftime("%Y-%m-%d %H:%M"), "v": str(v), "type": k} for d in range(4) for h, v, k in ((2.2, 3.9, "H"), (8.1, 1.6, "L"), (13.6, 4.4, "H"), (20.6, -0.1, "L"))]})
    await ctx.route("https://api.tidesandcurrents.noaa.gov/**", tides)
    await ctx.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(headers=ANY, json={"type": "FeatureCollection", "updated": "2026-12-11T20:10:00Z", "features": []}))
    if site:
        async def page(route):
            r = await route.fetch(); t = (await r.text()).replace(META, "<meta name=\"sfc-site\" content='{\"edition\":\"other\"}'>").replace(SPOT, '<script src="other/app.js"></script>'); await route.fulfill(response=r, body=t)
        await ctx.route(re.compile(r"/(index\.html)?(\?[^#]*)?(#.*)?$"), page)
        await ctx.route("**/other/app.js", lambda r: r.fulfill(content_type="text/javascript", body=PLUG % gate))
    return ctx
async def tab(ctx, at="index.html"):
    pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + at, wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900); return pg
async def go(pg, js, ms=350): await pg.evaluate(js + "; 0"); await pg.wait_for_timeout(ms)
async def shot(pg, name):
    if SHOTS: await pg.screenshot(path=f"{SHOTS}/{name}.png")
TEXT = "() => [...document.body.children].filter(e => !['SCRIPT', 'STYLE'].includes(e.tagName) && e.checkVisibility()).map(e => e.innerText || '').join('\\n')"
WRONG = re.compile(r"couldn’t load|didn’t load|not loaded|isn’t available|aren’t available|days? old|Checking…|Loading|undefined|NaN|\bnull\b|HTTP \d", re.I)
NWS = re.compile(r"NWS|^(Wind and seas · 48 h)?Forecast not loaded yet\. Tap to load it\.$")   # the weather service's own forecast, off in the tests: not ocean data
def wrong(t): return [l.strip()[:120] for l in t.split("\n") if WRONG.search(l) and not NWS.search(l.strip())]
FISH = "Alpha"

async def refused(b, why, **k):
    say = SAY[why]; ctx = await phone(b, **k); pg = await tab(ctx); await pg.evaluate("e => sfcT.DB.put(e).then(() => sfcT.catchPlace.reload())", CATCH); await pg.wait_for_timeout(400)
    n = lambda x: f"{why}_{x}"
    await shot(pg, f"{why}-1-home"); t = await pg.evaluate("document.querySelector('#home').innerText"); check(n("home_says_why"), say in t and not wrong(t), [wrong(t), t])
    t = await pg.evaluate("[...document.querySelectorAll('#nextDays [data-row=out] .hdno')].map(x => x.textContent)"); check(n("the_wind_map_row_says_why_too"), t == [{"signin": "Sign in", "plan": "Not included", "signal": "Connect"}[why]], t)
    await go(pg, "document.querySelector('#homeRetry').click()", 700); check(n("home_leads_to_the_right_page"), await pg.evaluate("__open") == ["subscribe" if why == "plan" else "account"], await pg.evaluate("[__open, document.querySelector('#homeRetry').textContent]"))
    await go(pg, "sfcDoor.open('map')", 700); await shot(pg, f"{why}-2-map"); t = await pg.evaluate("document.querySelector('#stamp').innerText"); check(n("the_map_says_why"), say in t, t)
    await go(pg, "sfcT.short.open({ lat: 33.2, lon: -117.6 })", 700); t = await pg.evaluate("document.querySelector('#readout').innerText"); await shot(pg, f"{why}-3-tap"); check(n("a_tap_on_the_water"), say in t and not wrong(t), [wrong(t), t])
    await go(pg, "document.querySelector('#rdClose') && document.querySelector('#rdClose').click()")
    for name, js in (("wind", "document.querySelector('[data-mode=wind]').click()"), ("currents", "document.querySelector('#btnCur').click()"), ("temps", "document.querySelector('#btnTemps').click()")):
        await go(pg, "document.querySelector('#toast').hidden = true"); await go(pg, js, 700); t = await pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').innerText"); check(n(f"{name}_says_why"), say in t and not wrong(t), t)
    await shot(pg, f"{why}-4-wind"); await go(pg, "document.querySelector('[data-mode=gray]') && document.querySelector('[data-mode=gray]').click()")
    # every screen, read as a person would
    for h in ("plan", "log", "groups", "settings"):
        await go(pg, f"location.hash = '#{h}'", 700)
        if h == "plan": await pg.evaluate("document.querySelectorAll('#hpage .hcbtn').forEach(b => { if (b.offsetParent && b.getAttribute('aria-expanded') === 'false') b.click(); })"); await pg.wait_for_timeout(500)
        await shot(pg, f"{why}-5-{h}"); t = await pg.evaluate(TEXT); check(n(f"{h}_never_says_missing_or_old"), not wrong(t), wrong(t))
        if h == "plan": check(n("plan_says_why"), say in t, t[:600]); check(n("tides_are_there"), await pg.evaluate("!/isn|Sign|Connect/.test(document.querySelector('[data-card=tides]').innerText)"), await pg.evaluate("document.querySelector('[data-card=tides]').innerText"))
        if h == "log": check(n("catches_are_there"), "Calico bass" in t, t[:400])
    for sub in ("trip", "spots"):
        await go(pg, "location.hash = '#plan'", 400); await go(pg, f"document.querySelector('#hpage [data-pt={sub}]').click()", 1200); await shot(pg, f"{why}-6-{sub}"); t = await pg.evaluate(TEXT); check(n(f"{sub}_says_why"), say in t and not wrong(t), [wrong(t), t[:500]])
        if sub == "trip":
            await go(pg, "document.querySelector('#planGo').click()", 600); t = await pg.evaluate("document.querySelector('#planBox').innerText"); check(n("make_my_plan_says_why_once"), t.count(say) == 1 and not wrong(t), t[-500:])
    # own things, warnings and rules
    await go(pg, "sfcDoor.open('map')", 500); r = await pg.evaluate("sfcDoor.count()"); m = await pg.evaluate("[...document.querySelectorAll('#markList li')].length"); check(n("own_things_are_there"), r["mark"] == 1 and r["catch"] == 1 and m == 1, [r, m])
    await pg.evaluate("sfcDoor.put('mark', [{ id: 'm0000000b', name: 'Bravo', lat: 33.3, lon: -117.6, type: 'pin', t: '' }])"); b2 = json.loads(await pg.evaluate("sfcT.links.backup()")); check(n("saving_and_backup_work"), [x["name"] for x in b2["marks"]] == ["Alpha", "Bravo"] and len(b2["log"]) == 1, b2["marks"])
    a = await pg.evaluate("({ mpa: !!sfcT.mpaAtT, ports: document.querySelectorAll('#port option').length, alerts: performance.getEntriesByType('resource').some(x => x.name.includes('api.weather.gov/alerts')), mpaFile: performance.getEntriesByType('resource').some(x => x.name.includes('data/mpa.json')), storms: performance.getEntriesByType('resource').some(x => x.name.includes('data/storms.json')) })")
    check(n("warnings_and_no_fishing_areas_are_read"), a["ports"] > 3 and a["alerts"] and a["mpaFile"] and a["storms"], a)
    return ctx, pg

async def signin(b):
    ctx, pg = await refused(b, "signin", status=401)
    # signed in now: the day's data comes in without a restart
    ctx.status = None; await pg.evaluate("sfcT.refresh()"); await pg.wait_for_timeout(1500); t = await pg.evaluate("[document.querySelector('#stamp').innerText, sfcT.temp(33.2, -117.6), !!sfcT.W, !!sfcT.C]"); check("signed_in_again_the_data_comes_in", SAY["signin"] not in t[0] and t[1] and t[2] and t[3], t)
    await go(pg, "document.querySelector('#brandHome').click()", 500); t = await pg.evaluate("document.querySelector('#home').innerText"); check("and_home_shows_it", SAY["signin"] not in t and "°" in t and await pg.evaluate("document.querySelector('#homeRetry').hidden"), t)
    # and no longer, while it's open: what's on screen stays, and Refresh says why there's nothing newer
    ctx.status = 401; await go(pg, "sfcDoor.open('map')"); await go(pg, "document.querySelector('[data-refresh]').click()", 1500); t = await pg.evaluate("[document.querySelector('#toast').innerText, sfcT.temp(33.2, -117.6)]"); check("refresh_says_why", SAY["signin"] in t[0] and "No newer ocean data" in t[0] and "Couldn’t reach" not in t[0] and t[1], t); await ctx.close()
async def plan(b): ctx, pg = await refused(b, "plan", status=402); await ctx.close()
async def signal(b):
    ctx, pg = await refused(b, "signal", gate="d.gate = () => 'signal'"); check("a_kept_copy_isnt_shown", await pg.evaluate("[sfcT.temp(33.2, -117.6), sfcT.W, sfcT.C, sfcT.NOW]") == [None] * 4, ""); check("and_is_hardly_asked_for", len(ctx.asked) <= 1, ctx.asked); await ctx.close()
async def storms_go_on(b):   # tropical storms are warnings: read again while the app is open, whatever the day's data says
    ctx = await phone(b, status=402); pg = await ctx.new_page(); pg.set_default_timeout(8000); n = []; pg.on("request", lambda r: n.append(1) if "data/storms.json" in r.url else None); await pg.clock.install(); await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.clock.run_for(3000)
    first = len(n); await pg.clock.fast_forward(31 * 60000); await pg.clock.run_for(2000); check("storms_are_read_again", first >= 1 and len(n) > first, (first, len(n))); await ctx.close()
async def a_fault(b):
    ctx = await phone(b, status=503, site=False); pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_timeout(2500)
    t = await pg.evaluate("[document.querySelector('#stamp').textContent, document.querySelector('#home').innerText, document.querySelector('#homeRetry').textContent]"); check("a_server_fault_is_said_as_before", t[0] == "Couldn’t load today’s data" and "Couldn’t load today’s data. The map still works." in t[1] and t[2] == "Try again", t); await ctx.close()

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"]); gate = asyncio.Semaphore(2)
        async def part(f):
            async with gate:
                try: await f(b)
                except Exception as e: check(f.__name__, False, repr(e))
        await asyncio.gather(*(part(f) for f in (signin, plan, signal, storms_go_on, a_fault))); await b.close()
    check("no_errors", not errs, errs[:4])
    for k, v in sorted(out.items(), key=lambda x: x[1] != "PASS"): print(k, v)
    print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
