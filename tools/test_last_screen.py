"""The free app's last day (requirement: "The free app's last screen", Kyle, Dec 28, 2026). All names, positions and dates here are made up.
- from 30 days before, a card on Home: How it works, Not now (7 days; every day in the last 7). The whole last day works as usual
- from the next morning (4 AM Pacific), one screen each time the app opens: save a backup, open the new app, bring the file in
- step 1 is ticked only when the file is saved, says what is in it, and not any more once something changed since
- never over a running Go To or track, never by a wrong phone clock alone, also with no signal
- groups and chat go on for 30 more days, then stop. Nothing on the phone is deleted, and Back up and Restore keep working
With no date in index.html (as now) nothing of it exists.

    python3 tools/run_gate.py --only test_last_screen.py
"""
import asyncio, datetime as dt, email.utils, json, os, re, sys, pathlib, zoneinfo
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); from fresh import fresh_data
from playwright.async_api import async_playwright
import patient  # noqa: F401
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SHOTS = os.environ.get("LAST_SCREEN_SHOTS"); LA = zoneinfo.ZoneInfo("America/Los_Angeles"); H = 3600
out, fails, errs = {}, [], []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:900]}"
    if not ok: fails.append(name)
SITE, END = "<meta name=\"sfc-site\" content='{}'>", "<meta name=\"sfc-end\" content='{}'>"
LAST = dt.date(2027, 4, 1)   # an example, as in the pictures
def at(days, hour=12, minute=0): return dt.datetime.combine(LAST + dt.timedelta(days=days), dt.time(hour, minute), LA).timestamp()   # that hour, so many days after the last day
MARK = {"id": "m0000000a", "name": "Alpha", "lat": 33.21, "lon": -117.55, "type": "pin", "t": "2026-12-01T00:00:00.000Z"}
ROUTE = {"id": "r1", "name": "Out and back", "pts": [[33.2, -117.5], [33.3, -117.6]], "t": "2026-12-01T00:00:00.000Z"}
TRACK = {"id": "t1", "name": "Track one", "start": 1796900000000, "pts": [[33.2, -117.5, 0, 5], [33.21, -117.51, 60, 5], [33.22, -117.52, 120, 5]], "dist": 1.2, "dur": 120}
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
def fish(i, photo=None): return {"id": f"c{i}", "v": 1, "t": f"2026-11-2{i}T15:20:00.000Z", "lat": 33.20111, "lon": -117.50222, "src": "gps", "species": "Calico bass", "count": 1, "kept": "released", "size": None, "bait": "", "method": "", "notes": "", "photo": photo, "cond": {}}
FILE = {"app": "socal-fish-charts", "v": 1, "exported": "2026-12-01T00:00:00.000Z", "marks": [MARK, {**MARK, "id": "m0000000b", "name": "Bravo", "lat": 33.31}], "routes": [ROUTE], "tracks": [TRACK], "log": [fish(1, "p1"), fish(2)], "photos": {"p1": PNG}}
OCEAN = re.compile(r"/data/(app|currents|curfc|pastcur|now|history|wind|bait|landings|kelp|baja)\.json|/data/past/")
CREW = {"i": "A" * 22, "k": "B" * 43, "j": "C" * 43, "n": "The boat", "at": 1796900000000, "m": "D" * 43, "mid": "E" * 16, "lead": "E" * 16}

async def phone(b, now, last=LAST, over=False, end=None, site=None, seed=None, own=True, size=(390, 844), clock=None, online=True, init="", dead=False):
    """now: the time our site's answer carries (None: no answer). clock: what the phone's own clock is ahead of the pinned one, in seconds. dead: the ocean data files are gone from the site"""
    ctx = await b.new_context(service_workers="block", viewport={"width": size[0], "height": size[1]}, device_scale_factor=2 if SHOTS else 1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", geolocation={"latitude": 33.3, "longitude": -117.6, "accuracy": 8}, permissions=["geolocation"])
    ctx.now = now; ctx.heads = []; ctx.ocean = []; ctx.crew = []
    st = {"sfc.state": {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False}, "sfc.ver": "9.9.9", "sfc.tipsSeen": 1, "sfc.portSet": 1, **({"sfc.marks": [MARK]} if own else {}), **(seed or {})}
    if clock: await ctx.add_init_script("{ const D = Date, by = %d, now = D.now.bind(D); window.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(now() + by); } static now() { return now() + by; } }; }" % int(clock * 1000))
    await ctx.add_init_script("if (!localStorage.getItem('seeded')) { localStorage.setItem('seeded', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); for (const [k, v] of Object.entries(%s)) localStorage.setItem(k, typeof v === 'string' ? v : JSON.stringify(v)); }" % json.dumps(st) + init)
    await fresh_data(ctx)
    async def ocean(r):
        ctx.ocean.append(r.request.url.split("/data/")[1].split("?")[0])
        if dead: await r.fulfill(status=404, body="gone")
        else: await r.fallback()
    await ctx.route(OCEAN, ocean)
    async def stamps(r):
        ctx.heads.append(r.request.method)
        if ctx.now is None: await r.abort()
        else: await r.fulfill(status=200, headers={"Date": email.utils.formatdate(ctx.now, usegmt=True)}, body="{}")
    await ctx.route("**/data/stamps.json*", stamps)
    async def crew(r): ctx.crew.append((r.request.method, r.request.url.split(".dev")[1])); await r.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "*"}, json={"posts": [], "now": int(dt.datetime.now().timestamp() * 1000), "members": []})
    await ctx.route("https://scb-api.socalbight.workers.dev/**", crew)
    j = end if end is not None else {"last": last.isoformat(), **({"over": True} if over else {})}
    async def page(route):
        r = await route.fetch(); t = await r.text(); ctx.meta = END in t; t = t.replace(END, "<meta name=\"sfc-end\" content='%s'>" % json.dumps(j))
        if site: t = t.replace(SITE, "<meta name=\"sfc-site\" content='%s'>" % json.dumps(site))
        await route.fulfill(response=r, body=t)
    await ctx.route(re.compile(r"/(index\.html)?(\?[^#]*)?(#.*)?$"), page)
    return ctx
async def tab(ctx, ready=True, at="index.html", ms=900):
    pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + at, wait_until="domcontentloaded", timeout=60000)
    if ready: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
    await pg.wait_for_timeout(ms); return pg
LOOK = """() => { const vis = e => !!e && e.checkVisibility(), c = document.querySelector('#endCard'), s = document.querySelector('#endS');
  return { card: vis(c) ? c.innerText.replace(/\\s+/g, ' ') : '', screen: vis(s) ? s.innerText.replace(/\\s+/g, ' ') : '', main: vis(s) ? (s.querySelector('.endgo:not(.g)') || {}).textContent : '', toast: document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').innerText }; }"""
async def look(pg): return await pg.evaluate(LOOK)
async def tap(pg, sel, ms=400): await pg.locator(sel).first.click(); await pg.wait_for_timeout(ms)
async def shot(pg, name):
    if SHOTS: await pg.screenshot(path=f"{SHOTS}/{name}.png")
async def fill(pg, d=FILE): await pg.evaluate("d => sfcDoor.restore(new File([JSON.stringify(d)], 'b.json', { type: 'application/json' }))", d); await pg.wait_for_timeout(500)
UP = "#endS:not([hidden])"

async def off(b):   # no date: as if none of it was there
    ctx = await phone(b, at(5), end={}); pg = await tab(ctx); s = await look(pg)
    check("the_page_has_the_place_for_the_date", ctx.meta, ""); check("no_date_nothing_shows", not s["card"] and not s["screen"], s); check("no_date_nothing_is_asked", ctx.heads == [], ctx.heads); await ctx.close()
    ctx = await phone(b, at(5), site={"edition": "other"}); pg = await tab(ctx); s = await look(pg); check("never_on_another_edition", not s["card"] and not s["screen"] and not ctx.heads, s); await ctx.close()
    for bad in ({"last": "soon"}, {"last": "2027-13-45"}, {"last": 5}):
        ctx = await phone(b, at(5), end=bad); pg = await tab(ctx); s = await look(pg); check(f"a_broken_date_counts_as_none_{bad['last']}", not s["card"] and not s["screen"], s); await ctx.close()

async def days(b):   # every line of the calendar
    for nm, now, card, screen in (("31_days_before", at(-31), "", False), ("30_days_before", at(-30, 9), "The free app ends April 1", False), ("7_days_before", at(-7), "The free app ends April 1", False), ("last_day_morning", at(0, 5), "The free app ends today", False),
                                  ("last_day_late", at(0, 23, 50), "The free app ends today", False), ("the_night_after", at(1, 3, 50), "The free app ends today", False), ("the_morning_after", at(1, 4, 5), "", True), ("a_year_after", at(365), "", True)):
        ctx = await phone(b, now); pg = await tab(ctx); s = await look(pg)
        check(f"{nm}_card", (card.lower() in s["card"].lower()) if card else not s["card"], s); check(f"{nm}_screen", ("free app has ended" in s["screen"].lower()) == screen, s)
        if nm == "30_days_before": await shot(pg, "1-card"); check("the_card_says_why", "on this phone only" in s["card"] and "backup" in s["card"], s)
        if nm == "the_morning_after": await shot(pg, "2-last")
        check(f"{nm}_ocean_data", (await pg.evaluate("!!sfcT.D")) == (not screen), await pg.evaluate("document.querySelector('#stamp').innerText")); await ctx.close()

async def card(b):
    ctx = await phone(b, at(-20)); pg = await tab(ctx); IN = "[...document.body.children].filter(e => e.inert).map(e => e.id || e.tagName).join()"; before = await pg.evaluate(IN); await tap(pg, "#endCard [data-end=how]"); s = await look(pg); t = s["screen"]; await shot(pg, "3-how")
    check("how_it_works_opens_the_steps", "The free app ends April 1".lower() in t.lower() and all(x in t for x in ("Save a backup here", "saltwaterdashboard.com", "Bring in my free app data")), t)
    check("it_says_30_days_ahead_what_doesnt_move", "Groups, settings and saved maps don’t move" in t and "May 1" in t and "invite link" in t, t)
    await tap(pg, "#endS [data-end=close]"); s = await look(pg); check("and_closes", not s["screen"] and s["card"], s)
    now = await pg.evaluate(IN); check("whats_out_of_reach_is_as_before", now == before, [before, now])
    await tap(pg, "#endCard [data-end=not]"); s = await look(pg); check("not_now_hides_it", not s["card"], s)
    for nm, days, want in (("6_days_later", -14, False), ("7_days_later", -13, True)):
        ctx.now = at(days); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(700); s = await look(pg); check(f"{nm}_the_card_is_{'back' if want else 'still_away'}", bool(s["card"]) == want, s)
    ctx.now = at(-9); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(700); await tap(pg, "#endCard [data-end=not]")
    for nm, days, want in (("8_days_before", -8, False), ("a_week_before", -7, True)):
        ctx.now = at(days); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(700); s = await look(pg); check(f"put_away_before_the_last_week_{nm}", bool(s["card"]) == want, s)
    await tap(pg, "#endCard [data-end=not]"); ctx.now = at(-7, 20); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(700); s = await look(pg); check("in_the_last_week_away_for_the_day", not s["card"], s)
    ctx.now = at(-6); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(700); s = await look(pg); check("and_back_the_next_day", bool(s["card"]), s); await ctx.close()

async def clocks(b):
    real = dt.datetime.now().timestamp()
    ctx = await phone(b, at(-20), clock=at(200) - real); pg = await tab(ctx); s = await look(pg); check("a_phone_clock_far_ahead_doesnt_end_it", not s["screen"] and s["card"], s); await ctx.close()
    ctx = await phone(b, at(2), clock=at(-200) - real); pg = await tab(ctx); s = await look(pg); check("a_phone_clock_far_behind_doesnt_keep_it", bool(s["screen"]), s); await ctx.close()
    known = lambda s, p: {"sfc.endClock": {"s": int(s * 1000), "p": int(p * 1000)}}
    for nm, seed, clk, want in (("the_morning_after", known(at(-4), at(-4)), at(1, 6), True), ("the_last_day", known(at(-4), at(-4)), at(0), False), ("a_clock_an_hour_ahead_the_last_evening", known(at(-4), at(-4) + H), at(1, 4, 30), False),
                                ("a_clock_that_jumped_ahead", known(at(-40), at(-40)), at(300), False), ("never_reached_our_site", None, at(5), False), ("our_site_said_so_before", known(at(3), at(3)), at(-100), True)):
        ctx = await phone(b, None, seed=seed, clock=clk - real); pg = await tab(ctx); s = await look(pg); check(f"no_signal_{nm}", bool(s["screen"]) == want, s); await ctx.close()
    ctx = await phone(b, None, over=True); pg = await tab(ctx); s = await look(pg); check("the_version_itself_can_say_it_ended", bool(s["screen"]), s); await ctx.close()
    # shown by the phone's word, and then our site says otherwise: it goes away and the day's data comes
    ctx = await phone(b, at(-3), seed=known(at(-4), at(-4)), clock=at(2) - real); pg = await tab(ctx); await pg.wait_for_timeout(1500); s = await look(pg); check("our_site_has_the_last_word", not s["screen"] and s["card"] and await pg.evaluate("!!sfcT.D"), [s, await pg.evaluate("document.querySelector('#stamp').innerText")]); await ctx.close()

SHARE = "navigator.canShare = () => true; window.__files = []; window.__mode = 'ok'; navigator.share = async o => { if (__mode === 'no') throw new DOMException('closed', 'AbortError'); __files.push(await o.files[0].text()); };"
async def backup(b):
    ctx = await phone(b, at(2), own=False, init=SHARE); pg = await tab(ctx); await fill(pg); s = await look(pg); t = s["screen"]
    check("three_steps", "Your spots, catches, routes and tracks are still on this phone" in t and "One file with your exact spots" in t and s["main"] == "Back up everything", s)
    check("what_doesnt_move_is_said", "Groups, settings and saved maps don’t move" in t and "We don’t delete anything on this phone" in t and not re.search(r"\bsafe\b", t), t)
    await tap(pg, "#endS [data-end=backup]", 700); check("the_share_card_is_on_top", await pg.evaluate("(() => { const r = document.querySelector('#bkShare').getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && !!e.closest('#bkShare') && !e.closest('[inert]'); })()"), ""); await shot(pg, "4-share"); t = await pg.evaluate("document.querySelector('#bkInfo').textContent"); check("the_share_card_names_the_new_app", "Bring in my free app data" in t and "Restore a backup" not in t, t)
    await pg.evaluate("__mode = 'no'; 0"); await tap(pg, "#bkShare"); s = await look(pg); check("a_share_menu_closed_doesnt_count", s["main"] == "Back up everything" and "✓" not in s["screen"], s)
    await pg.evaluate("__mode = 'ok'; 0"); await tap(pg, "#bkShare", 600); s = await look(pg); await shot(pg, "5-saved")
    check("saved_is_ticked_with_what_is_in_it", re.search(r"✓ Saved today, \d+:\d\d [AP]M: 2 spots, 2 catches, 1 route, 1 track\.", s["screen"]), s); check("and_the_new_app_leads", s["main"] == "Open the new app" and "back up again" in s["screen"].lower(), s)
    a = await pg.evaluate("(() => { const a = document.querySelector('#endS [data-end=app]'); return [a.tagName, a.href, a.target, a.rel]; })()"); check("the_button_opens_the_new_app", a == ["A", "https://saltwaterdashboard.com/", "_blank", "noopener"], a)
    f = json.loads((await pg.evaluate("__files"))[0]); check("the_file_has_everything", [len(f["marks"]), len(f["log"]), len(f["routes"]), len(f["tracks"]), len(f["photos"])] == [2, 2, 1, 1, 1], "")
    await pg.reload(); await pg.wait_for_selector(UP); await pg.wait_for_timeout(700); s = await look(pg); check("it_comes_back_at_the_next_opening_still_ticked", "✓ Saved today" in s["screen"], s)
    await tap(pg, "#endS [data-end=close]", 600); s = await look(pg); check("see_my_spots_opens_the_app", not s["screen"], s)
    await pg.evaluate("sfcT.as.mark({ id: 'm0000000z', name: 'Zulu', lat: 33.4, lon: -117.7, type: 'pin', t: '' })"); await pg.reload(); await pg.wait_for_selector(UP); await pg.wait_for_timeout(700); s = await look(pg)
    check("something_new_since_unticks_it", "✓" not in s["screen"] and "changed" in s["screen"] and s["main"] == "Back up everything", s); await ctx.close()
    # the file into the other edition: the same count of everything on both sides
    ctx = await phone(b, at(2), own=False, site={"edition": "other"}, end={}); pg = await tab(ctx); r = await pg.evaluate("d => sfcDoor.restore(new File([JSON.stringify(d)], 'b.json', { type: 'application/json' }))", f); n = await pg.evaluate("sfcDoor.count()")
    check("the_new_app_gets_every_one", n == {"mark": 2, "route": 1, "track": 1, "catch": 2, "photo": 1} and not any(r["failed"].values()), [n, r]); await ctx.close()
    # on a computer: a download
    ctx = await phone(b, at(2), init="navigator.canShare = undefined;"); pg = await tab(ctx)
    async with pg.expect_download() as d: await pg.locator("#endS [data-end=backup]").click()
    await d.value; await pg.wait_for_timeout(500); s = await look(pg); check("a_download_counts", "✓ Saved today" in s["screen"] and "1 spot." in s["screen"], s); await ctx.close()
    # one made in Settings before the last day counts too, with its day
    ctx = await phone(b, at(2), seed={"sfc.bkWhat": {"t": int((dt.datetime.now().timestamp() - 5 * 86400) * 1000), "n": {"mark": 1, "route": 0, "track": 0, "catch": 0}}}); pg = await tab(ctx); s = await look(pg); check("an_earlier_one_shows_its_day", re.search(r"✓ Saved [A-Z][a-z]{2} \d+, \d+:\d\d [AP]M: 1 spot\.", s["screen"]), s); await ctx.close()

async def trouble(b):
    ctx = await phone(b, at(2), own=False, init=SHARE); pg = await tab(ctx); await fill(pg)
    await pg.evaluate("window.__all = sfcT.DB.all; sfcT.DB.all = () => Promise.reject(new Error('asleep')); 0"); await tap(pg, "#endS [data-end=backup]", 900); s = await look(pg)
    check("an_unreadable_log_makes_no_backup", "no backup was made" in s["screen"] and "open it again" in s["screen"] and "✓" not in s["screen"] and await pg.evaluate("document.querySelector('#bkCard').hidden"), s)
    await pg.evaluate("sfcT.DB.all = __all; window.__ph = sfcT.DB.photo; sfcT.DB.photo = () => Promise.reject(new Error('asleep')); 0"); await tap(pg, "#endS [data-end=backup]", 900); await tap(pg, "#bkShare", 700); s = await look(pg)
    check("a_photo_that_cant_be_read_is_said", "1 photo" in s["screen"] and "✓" not in s["screen"] and s["main"] == "Back up everything", s)
    await pg.evaluate("sfcT.DB.photo = __ph; 0"); await tap(pg, "#endS [data-end=backup]", 900); await tap(pg, "#bkShare", 700); s = await look(pg); check("and_the_next_try_ticks", "✓ Saved today" in s["screen"] and "photo" not in s["screen"], s); await ctx.close()
    # a full phone: nothing more can be stored
    ctx = await phone(b, at(2), init=SHARE); pg = await tab(ctx); await pg.evaluate("Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }; 0"); await tap(pg, "#endS [data-end=backup]", 900); await tap(pg, "#bkShare", 700); s = await look(pg); check("a_full_phone_can_back_up", "✓ Saved today" in s["screen"] and len(await pg.evaluate("__files")) == 1, s); await ctx.close()
    ctx = await phone(b, None, seed={"sfc.endClock": {"s": int(at(-4) * 1000), "p": int(at(-4) * 1000)}}, clock=at(1, 9) - dt.datetime.now().timestamp(), init=SHARE); pg = await tab(ctx); await ctx.set_offline(True); await tap(pg, "#endS [data-end=backup]", 900); await tap(pg, "#bkShare", 700); s = await look(pg); check("no_signal_can_back_up", "✓ Saved today" in s["screen"], s); await ctx.close()

async def nothing(b):
    ctx = await phone(b, at(2), own=False, dead=True); pg = await tab(ctx); s = await look(pg); await shot(pg, "6-nothing"); check("nothing_saved_says_so", "nothing to move" in s["screen"] and s["main"] == "Open the new app" and "Save a backup" not in s["screen"], s)
    async with pg.expect_file_chooser() as fc: await pg.locator("#endS [data-end=file]").click()
    await (await fc.value).set_files({"name": "b.json", "mimeType": "application/json", "buffer": json.dumps(FILE).encode()}); await pg.wait_for_timeout(1200); s = await look(pg); n = await pg.evaluate("sfcDoor.count()")
    check("a_file_brings_everything_back_here", n["mark"] == 2 and n["catch"] == 2 and n["track"] == 1 and "Save a backup here" in s["screen"], [n, s]); await ctx.close()
    ctx = await phone(b, at(2), own=False); pg = await tab(ctx); await tap(pg, "#endS [data-end=close]"); s = await look(pg); check("and_the_old_app_still_opens", not s["screen"], s); await ctx.close()
    ctx = await phone(b, at(2), own=False, init="{ const o = indexedDB.open.bind(indexedDB); IDBFactory.prototype.open = () => { throw new Error('asleep'); }; }"); pg = await tab(ctx); s = await look(pg); check("a_log_that_cant_be_read_is_never_nothing", "nothing to move" not in s["screen"] and "Save a backup here" in s["screen"], s); await ctx.close()

BACK = "Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' }); document.dispatchEvent(new Event('visibilitychange')); Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' }); document.dispatchEvent(new Event('visibilitychange')); 0"
async def busy(b):   # never over a running Go To or a track
    ctx = await phone(b, at(2), seed={"sfc.navTo": {"lat": 33.2, "lon": -117.6, "name": "Alpha"}}); pg = await tab(ctx, ms=5000); s = await look(pg); on = await pg.evaluate("!document.querySelector('#navbar').hidden"); check("a_go_to_isnt_covered", on and not s["screen"], [on, s])
    await tap(pg, "#navEnd", 600); s = await look(pg); check("nor_the_question_to_end_it", not s["screen"], s); await tap(pg, "#navAskDo", 5000); s = await look(pg); check("the_screen_comes_when_it_ends", bool(s["screen"]), s); await ctx.close()
    ctx = await phone(b, at(0)); pg = await tab(ctx); await pg.evaluate("sfcDoor.open('map')"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(800); ctx.now = at(1, 5); await pg.evaluate("sfcT.end.ask()"); await pg.evaluate(BACK); await pg.wait_for_timeout(4500); s = await look(pg); rec = await pg.evaluate("document.body.classList.contains('tracking')"); check("a_track_isnt_covered", rec and not s["screen"], [rec, s]); await pg.evaluate("document.querySelector('#btnTrack').click()"); await pg.wait_for_timeout(6000); s = await look(pg); rec = await pg.evaluate("document.body.classList.contains('tracking')"); check("and_the_screen_comes_after_it", not rec and bool(s["screen"]), [rec, s]); await ctx.close()
    # someone in the middle of something when the hour comes: not then, but when they come back to the app
    ctx = await phone(b, at(1, 3, 59)); pg = await tab(ctx); ctx.now = at(1, 5); await pg.evaluate("sfcT.end.ask()"); await pg.wait_for_timeout(3500); s = await look(pg); check("not_in_the_middle_of_using_it", not s["screen"], s)
    await pg.evaluate(BACK); await pg.wait_for_timeout(1500); s = await look(pg); check("but_on_coming_back", bool(s["screen"]), s); await ctx.close()

async def after(b):   # the old app behind the screen
    say = "Ocean data isn’t included"; ctx = await phone(b, at(2), dead=True); pg = await tab(ctx); check("the_ocean_files_arent_asked_for", len(ctx.ocean) <= 1, ctx.ocean); await tap(pg, "#endS [data-end=close]", 600); await shot(pg, "7-home-after"); t = await pg.evaluate("document.querySelector('#home').innerText")
    check("home_says_not_included", say in t and not re.search(r"couldn’t load|didn’t load|days? old|undefined|See plans", t, re.I), t); await tap(pg, "#homeRetry"); s = await look(pg); check("its_button_leads_to_the_steps", "Save a backup here" in s["screen"], s); await tap(pg, "#endS [data-end=close]", 500)
    await pg.evaluate("sfcDoor.open('map')"); await pg.wait_for_timeout(600); t = await pg.evaluate("document.querySelector('#stamp').innerText"); check("the_map_says_not_included", say in t, t); await pg.evaluate("location.hash = '#log'"); await pg.wait_for_timeout(700); t = await pg.evaluate("sfcDoor.count()"); check("own_things_are_there", t["mark"] == 1, t)
    await pg.evaluate("location.hash = '#settings'"); await pg.wait_for_timeout(700); check("back_up_and_restore_stay_in_settings", await pg.evaluate("document.querySelector('#setBackup').checkVisibility() && [...document.querySelectorAll('#setCard button, #hset button')].some(x => /Restore/.test(x.textContent) && x.checkVisibility())"), ""); await ctx.close()

async def groups(b):   # 30 more days, then they stop
    seed = {"sfc.crews": [CREW]}; GRP = "() => { const e = document.querySelector('#endGrp'); return e && e.checkVisibility() ? e.innerText : ''; }"
    for nm, now, words, asks in (("before", at(-10), "stop on May 1", True), ("after_the_last_day", at(10), "work until May 1", True), ("the_30th_day", at(30), "work until", True), ("after_30_days", at(31, 5), "stopped on May 1", False)):
        ctx = await phone(b, now, seed=seed); pg = await tab(ctx); s = await look(pg)
        if s["screen"]: check(f"groups_{nm}_on_the_screen", ("until May 1" if asks else "stopped on May 1") in s["screen"], s["screen"]); await tap(pg, "#endS [data-end=close]")
        ctx.crew.clear(); await pg.evaluate("location.hash = '#groups'"); await pg.wait_for_timeout(1200); t = await pg.evaluate(GRP); check(f"groups_{nm}_say_when", words in t, t); check(f"groups_{nm}_{'work' if asks else 'ask_nothing'}", bool([x for x in ctx.crew if x[0] == "GET"]) == asks, ctx.crew)
        if not asks:
            await shot(pg, "8-groups-stopped"); check("the_group_is_still_listed", "The boat" in await pg.evaluate("document.querySelector('#crewList').innerText"), "")
            await pg.evaluate("sfcT.crew.send('%s', { t: 'spot', n: 'x', la: 33.2, lo: -117.5 }).catch(() => {})" % CREW["i"]); await pg.wait_for_timeout(500); s = await look(pg); check("sending_says_they_stopped", "stopped on May 1" in s["toast"] and not [x for x in ctx.crew if x[0] == "POST"], [s, ctx.crew])
        await ctx.close()

FIT = """() => { const s = document.querySelector('#endS'), bad = []; for (const e of s.querySelectorAll('*')) { const r = e.getBoundingClientRect(); if (r.width && (r.right > innerWidth + .5 || r.left < -.5)) bad.push(e.tagName + e.className); }
  const lum = c => { const v = c.match(/[\\d.]+/g).slice(0, 3).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
  const bg = e => { for (let x = e; x; x = x.parentElement) { const c = getComputedStyle(x).backgroundColor; if (!/^rgba.*, 0\\)$/.test(c) && c !== 'transparent') return c; } return 'rgb(255,255,255)'; };
  const low = [...s.querySelectorAll('h1, p, strong, span, button, a, b, small')].filter(e => e.textContent.trim() && e.checkVisibility()).map(e => { const a = lum(getComputedStyle(e).color), b = lum(bg(e)); return [e.textContent.slice(0, 20), getComputedStyle(e).color, bg(e), +((Math.max(a, b) + .05) / (Math.min(a, b) + .05)).toFixed(1)]; }).filter(x => x[3] < 4.5);
  const small = [...s.querySelectorAll('button, a')].filter(e => e.checkVisibility() && e.getBoundingClientRect().height < 44).map(e => e.textContent); s.scrollTop = 1e6; const last = [...s.querySelectorAll('button, a')].filter(e => e.checkVisibility()).pop().getBoundingClientRect();
  return { bad, low, small, end: last.bottom <= innerHeight + .5, wide: s.scrollWidth > s.clientWidth }; }"""
async def looks(b):
    for size in ((320, 568), (390, 844), (844, 390), (820, 1180)):
        for sd in ("day", "sun", "night", "nv"):
            ctx = await phone(b, at(2), size=size, seed={"sfc.state": {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "screen": {"nv": "night"}.get(sd, sd), "nightRed": sd == "nv"}}); pg = await tab(ctx); nm = f"{size[0]}_{sd}"
            check(f"style_{nm}", await pg.evaluate("document.documentElement.dataset.sd") == sd, await pg.evaluate("document.documentElement.dataset.sd"))
            for big in (False, True):
                if big: await pg.add_style_tag(content="#endS { zoom: 1.35; }")
                await pg.wait_for_timeout(150); r = await pg.evaluate(FIT); check(f"fits_{nm}{'_large_text' if big else ''}", r == {"bad": [], "low": [], "small": [], "end": True, "wide": False}, r)
                if not big and size[0] < 400: await pg.evaluate("document.querySelector('#endS').scrollTop = 0"); await shot(pg, f"9-{nm}")
            await ctx.close()
    for w in (320, 390):
        ctx = await phone(b, at(-5), size=(w, 700)); pg = await tab(ctx); r = await pg.evaluate("[...document.querySelectorAll('#endCard button')].map(b => { const r = b.getBoundingClientRect(); return [r.height >= 44, r.right <= innerWidth, b.scrollWidth <= b.clientWidth + 1]; }).flat().every(Boolean)"); check(f"the_card_fits_{w}", r, ""); await ctx.close()
    ctx = await phone(b, at(2)); pg = await tab(ctx); r = await pg.evaluate("(() => { const s = document.querySelector('#endS'); return [s.getAttribute('role'), s.getAttribute('aria-modal'), document.getElementById(s.getAttribute('aria-labelledby')).textContent, s.contains(document.activeElement), document.querySelector('#home').inert]; })()")
    check("a_screen_reader_gets_it", r == ["dialog", "true", "The free app has ended", True, True], r); await ctx.close()

PARTS = {"off": off, "days": days, "card": card, "clocks": clocks, "backup": backup, "trouble": trouble, "nothing": nothing, "busy": busy, "after": after, "groups": groups, "looks": looks}
async def main():
    want = [x for x in os.environ.get("PARTS", "").split(",") if x] or list(PARTS)
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        for k in want:
            try: await PARTS[k](b)
            except Exception as e: check(f"{k}_ran_to_the_end", False, repr(e))
            for c in b.contexts: await c.close()
        await b.close()
    check("no_errors", not errs, errs[:4])
    for k, v in out.items(): print(k, v)
    print(f"{len(out) - len(fails)} of {len(out)} passed"); sys.exit(1 if fails else 0)
asyncio.run(main())
