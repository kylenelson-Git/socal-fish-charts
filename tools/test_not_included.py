"""Ocean data the other site's server won't give, or its script says isn't included (Dec 23, 2026: criteria 13 to 15). All names and positions here are made up.
- the screen says why in the same few words everywhere: sign in, not included, or connect to check the pass. Never missing, never old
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
SAY = {"signin": "Sign in to see ocean data", "plan": "Ocean data isn’t included", "signal": "Connect to check your pass"}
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
    await go(pg, "document.querySelector('[data-mode=wind]').click()"); await go(pg, "document.querySelector('#btnFc').click()"); t = await pg.evaluate("[document.querySelector('#fcNone').checkVisibility(), document.querySelector('#fcRow').innerText, sfcT.S.mode]"); check(n("the_forecast_button_says_why"), t[0] and say in t[1] and not wrong(t[1]), t); await go(pg, "document.querySelector('#btnFc').click()")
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
    t = await pg.evaluate("[document.querySelector('#stamp').textContent, document.querySelector('#home').innerText, document.querySelector('#homeRetry').textContent]"); check("a_server_fault_is_said_as_before", t[0] == "Couldn’t load today’s data" and "Today’s readings didn’t load. The chart is available." in t[1] and t[2] == "Try again", t); await ctx.close()

# the chart's own shapes and names (Dec 26): the coastline, the depth lines, the rough depths and every name on the map come with the app, in data/chart.json,
# so they stay when the day's ocean data is refused. That file never holds a temperature or anything else that changes from day to day
FIXED = ("grid", "depth", "contFm", "land", "rings")
NAMES = """() => { const e = s => [...document.querySelectorAll(s)].filter(x => x.checkVisibility()).map(x => x.innerText.replace(/\\s+/g, ' ').trim()).filter(Boolean).sort();
  return { places: e('.leaflet-pane .plc'), border: e('.borderlbl'), doubt: e('.dbt') }; }"""
VIEWS = [("the_whole_coast", 33.2, -118.0, 8), ("canyons_and_towns", 32.85, -117.3, 11), ("the_border", 32.5, -117.2, 10), ("an_island", 33.4, -118.4, 11)]
CLEAN = "(() => { const S = sfcT.S; S.places = true; S.mpa = true; S.fm = true; S.bait = false; S.counts = false; S.buoys = false; S.spots = false; sfcT.layers.apply(); })()"
async def names(pg):
    await pg.evaluate("sfcDoor.open('map')"); await pg.evaluate(CLEAN); out = {}
    for n, la, lo, z in VIEWS:
        await pg.evaluate("([a, b, z]) => { sfcT.map.setView([a, b], z, { animate: false }); }", [la, lo, z]); await pg.wait_for_timeout(700); await pg.evaluate("sfcT.labels.fit()"); out[n] = await pg.evaluate(NAMES)
    return out
LINES = "() => { const p = []; sfcT.layers.fixed().eachLayer(l => p.push(l.getLatLngs().length)); return [p.length, p.reduce((a, b) => a + b, 0), sfcT.labels.lines()]; }"
AWAY = "() => [33.2, 32.9, 33.4].map((a, i) => { const d = sfcT.plan.landDist(a, [-117.6, -117.5, -118.6][i]); return d && [+d.main.toFixed(3), +d.any.toFixed(3)]; })"
async def tap(pg, la, lo):
    await pg.evaluate("([a, b]) => sfcT.short.open({ lat: a, lon: b })", [la, lo]); await pg.wait_for_timeout(500); t = await pg.evaluate("document.querySelector('#readout').innerText"); await pg.evaluate("document.querySelector('#rdClose') && document.querySelector('#rdClose').click()"); return t
def asked(ctx):
    n = []; ctx.on("request", lambda r: n.append(r.url) if "data/chart.json" in r.url else None); return n

async def the_shipped_file(b):
    repo = (ROOT.parent / "pipeline").resolve().parent; read = lambda f: json.loads((repo / f).read_text()); c = read("web/data/chart.json")
    check("the_chart_file_holds_the_chart_only", tuple(c) == FIXED and c["grid"]["nx"] * c["grid"]["ny"] > 200000, list(c))
    for f in ("web/data/app.json", "tools/fixtures/data-2026-12-11/app.json", "tools/fixtures/data-2026-12-11/chart.json"): a = read(f); check(f"the_same_chart_as_in_{f}", all(a[k] == c[k] for k in FIXED), [k for k in FIXED if a[k] != c[k]])
    a = read("pipeline/b_base.json"); check("the_same_shapes_as_the_pipelines", all(a[k] == c[k] for k in ("contFm", "land", "rings")), "run tools/chart_file.py")
async def the_chart_stays(b):
    full = await phone(b, site=False); n0 = asked(full); a = await tab(full); want = await names(a); lines = await a.evaluate(LINES); away = await a.evaluate(AWAY)
    check("the_views_have_names_to_compare", all(want[v]["places"] for v, *_ in VIEWS) and any(want[v]["border"] for v, *_ in VIEWS) and lines[0] > 50 and all(away), [{v: {k: len(x) for k, x in want[v].items()} for v in want}, lines, away])
    await go(a, "document.querySelector('[data-refresh]').click()", 1500); check("with_ocean_data_the_file_isnt_asked_for", not n0, n0)
    for why, k in (("plan", {"status": 402}), ("signin", {"status": 401}), ("signal", {"gate": "d.gate = () => 'signal'"})):
        ctx = await phone(b, **k); n = asked(ctx); pg = await tab(ctx); got = await names(pg)
        for v, *_ in VIEWS: check(f"{why}_names_at_{v}", got[v] == want[v], {k: [sorted(set(want[v][k]) - set(got[v][k])), sorted(set(got[v][k]) - set(want[v][k]))] for k in want[v]})
        g = await pg.evaluate(LINES); check(f"{why}_depth_lines", g[:2] == lines[:2] and g[2]["all"] == 0 and g[2]["depth"] == .55, [g, lines]); g = await pg.evaluate(AWAY); check(f"{why}_the_coastline", g == away, [g, away])
        check(f"{why}_asked_for_once", len(n) == 1, n); await pg.evaluate("void sfcT.map.setView([33.0, -117.6], 9, { animate: false })"); await pg.wait_for_timeout(500); await shot(pg, f"{why}-7-chart")
        if why == "plan":
            t = await tap(pg, 32.9, -117.38);   # (outside the app's own depth tiles, which give a sounded depth without any signal)
            check("the_rough_depth_at_a_tap", re.search(r"≈\s?[\d,]+ (ft|fm)", t) and SAY[why] in t and not wrong(t) and "°F" not in t, t)
            # nothing of the day comes with it: no temperature, no colors, no buoys, no breaks, with the temperatures switched on too
            await go(pg, "sfcT.layers.S.ov = 'temp'; sfcT.layers.S.mode = 'temps'; sfcT.layers.apply()", 700)
            t = await pg.evaluate("() => { let n = 0; const w = sfcT.map.getPane('water'); if (w) for (const c of w.querySelectorAll('canvas')) { const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4) n += d[i] ? 1 : 0; } return [n, sfcT.temp(33.2, -117.6), !!sfcT.D, document.querySelectorAll('.buoytag').length, document.querySelector('#legend') ? document.querySelector('#legend').innerText : '']; }")
            check("no_temperature_comes_with_it", t[:4] == [0, None, False, 0] and "Water temp" not in t[4], t); check("and_the_screen_still_says_why", SAY[why] in await pg.evaluate("document.querySelector('#stamp').innerText"), "")
        if why == "signin":   # signed in now: the day's own chart takes over, once
            ctx.status = None; await go(pg, "sfcT.refresh()", 1500); await breaks(pg); g = await pg.evaluate(LINES); t = await pg.evaluate("[!!sfcT.D, sfcT.temp(33.2, -117.6)]"); check("the_days_chart_takes_over", all(t) and g[:2] == lines[:2] and g[2]["all"] > 0 and len(n) == 1, [t, g, n])
        await ctx.close()
    await full.close()
async def breaks(pg):   # the break lines are worked out in the background: 10 seconds at most on a busy machine
    for _ in range(40):
        if await pg.evaluate("sfcT.labels.lines().all"): return
        await pg.wait_for_timeout(250)
async def the_chart_comes_late_or_never(b):
    ctx = await phone(b, status=401); let = asyncio.Event()
    async def slow(route): await let.wait(); await route.fallback()
    await ctx.route("**/data/chart.json", slow); pg = await tab(ctx); check("the_app_doesnt_wait_for_it", True); ctx.status = None; await go(pg, "sfcT.refresh()", 1500); await breaks(pg); a = await pg.evaluate(LINES); let.set(); await pg.wait_for_timeout(900); g = await pg.evaluate(LINES)
    check("a_late_one_never_replaces_the_days", a == g and g[2]["all"] > 0 and await pg.evaluate("!!sfcT.temp(33.2, -117.6)"), [a, g]); await ctx.close()
    ctx = await phone(b, status=402); await ctx.route("**/data/chart.json", lambda r: r.fulfill(status=404, body="no")); pg = await tab(ctx); await pg.evaluate("sfcDoor.open('map')"); t = await pg.evaluate("document.querySelector('#stamp').innerText"); check("without_it_the_app_goes_on", SAY["plan"] in t and not wrong(t), t)
    await ctx.unroute("**/data/chart.json"); await go(pg, "sfcT.refresh()", 1500); g = await pg.evaluate(LINES); check("and_refresh_tries_again", g[0] > 50, g); await ctx.close()
    # a fault isn't a refusal, but the chart's own names and lines come up for it too (test_ocean_refused.py has the retries)
    ctx = await phone(b, status=503, site=False); n = asked(ctx); pg = await ctx.new_page(); await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_timeout(2000); check("a_fault_asks_for_it_once", len(n) == 1, n); await ctx.close()
async def the_refresh_button(b):   # another site draws on these two names: every refresh button has data-refresh, and "spin" while a refresh runs
    ctx = await phone(b); pg = await tab(ctx); let = asyncio.Event()
    async def slow(route): await let.wait(); await route.fallback()
    await ctx.route("**/data/app.json*", slow); q = "[...document.querySelectorAll('[data-refresh]')].map(b => b.classList.contains('spin'))"; a = await pg.evaluate(q); await go(pg, "document.querySelector('[data-refresh]').click()", 400); m = await pg.evaluate(q); let.set()
    for _ in range(80):
        z = await pg.evaluate(q)
        if not any(z): break
        await pg.wait_for_timeout(250)
    check("the_refresh_button_spins_while_it_runs", len(a) >= 1 and not any(a) and all(m) and not any(z), [a, m, z]); await ctx.close()

async def the_answer_comes_late(b):   # with no signal the day's file fails at once, before another site's script has said who may see it: its answer still counts
    for why in ("signin", "plan", "signal"):
        ctx = await phone(b, gate="d.gate = () => '%s'" % why)
        for f in ("app", "wind", "currents", "history"): await ctx.route(f"**/data/{f}.json*", lambda r: r.abort())
        async def late(route): await asyncio.sleep(.8); await route.fulfill(content_type="text/javascript", body=PLUG % ("d.gate = () => '%s'" % why))
        await ctx.route("**/other/app.js", late); pg = await tab(ctx); await pg.wait_for_timeout(600)
        t = await pg.evaluate("[document.querySelector('#home').innerText, document.querySelector('#stamp').innerText]"); check(f"late_{why}_says_why", SAY[why] in t[0] and SAY[why] in t[1] and not wrong(t[0]), t); await pg.evaluate("sfcDoor.open('map')"); g = await pg.evaluate(LINES); check(f"late_{why}_the_chart_stays", g[0] > 50, g); await ctx.close()
    ctx = await phone(b); await ctx.route("**/data/app.json*", lambda r: r.abort()); pg = await ctx.new_page(); await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_timeout(2500)
    t = await pg.evaluate("[document.querySelector('#stamp').textContent, document.querySelector('#homeRetry').textContent]"); check("included_and_failed_is_still_a_fault", t == ["Couldn’t load today’s data", "Try again"], t); await ctx.close()

KEEP = "async () => { const r = await fetch('data/app.json'), j = await r.json(); j.built = new Date(Date.now() - 36e5).toISOString(); await (await caches.open('sfc-data')).put(new URL('data/app.json', document.baseURI).href, new Response(JSON.stringify(j), { headers: { 'Content-Type': 'application/json' } })); return !!sfcT.D; }"
async def a_kept_chart_waits(b):   # the free app shows the chart kept on the phone before the site has answered. Another site may say no, so there its answer comes first, and after a no the kept one stays away
    for site in (False, True):
        ctx = await phone(b, site=site); pg = await tab(ctx); ok = await pg.evaluate(KEEP); await pg.close(); let = asyncio.Event()
        async def slow(route): await let.wait(); await route.fallback()
        await ctx.route("**/data/app.json*", slow); pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000)
        up = []
        for _ in range(16): await pg.wait_for_timeout(250); up.append(await pg.evaluate("!!(window.sfcT && sfcT.D)"))
        if not site: check("the_free_app_shows_a_kept_chart_first", ok and up[-1], up)
        else:
            check("another_site_answers_first", ok and not any(up), up); ctx.status = 401; let.set(); await pg.wait_for_selector("body[data-ready='1']", timeout=20000); await pg.wait_for_timeout(700)
            t = await pg.evaluate("[!!sfcT.D, document.querySelector('#home').innerText]"); check("and_a_kept_chart_stays_away_after_a_no", not t[0] and SAY["signin"] in t[1] and not wrong(t[1]), t)
        let.set(); await ctx.close()

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"]); gate = asyncio.Semaphore(2)
        async def part(f):
            async with gate:
                try: await f(b)
                except Exception as e: check(f.__name__, False, repr(e))
        await asyncio.gather(*(part(f) for f in (signin, plan, signal, storms_go_on, a_fault, the_shipped_file, the_chart_stays, the_chart_comes_late_or_never, the_refresh_button, the_answer_comes_late, a_kept_chart_waits))); await b.close()
    check("no_errors", not errs, errs[:4])
    for k, v in sorted(out.items(), key=lambda x: x[1] != "PASS"): print(k, v)
    print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
