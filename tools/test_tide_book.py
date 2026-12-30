"""The tide file on the phone (data/tides.json, made by pipeline/tides.py; the requirement: "The tide file", Dec 25, 2026). The highs and lows are NOAA's own
for December 24 to April 24 (tools/fixtures/noaa-tides/book-2026-12-24.json.gz), and the times on the clock-change days are checked against NOAA's own Pacific list.
- with the file, nothing about tides is asked of NOAA: opening, Refresh, a catch, a plan for a later day, Save for offline
- with no signal, tides work for every day the file covers
- the file missing, damaged, slow or ending within 7 days: NOAA is asked, as before

    python3 tools/run_gate.py --only test_tide_book.py
"""
import asyncio, contextlib, datetime as dt, gzip, io, json, os, re, sys, tempfile, zoneinfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path[:0] = [os.path.join(ROOT, "pipeline"), os.path.join(ROOT, "tools")]
import tides
from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"; SHOTS = os.environ.get("TIDE_SHOTS")
BOOK = json.load(gzip.open(os.path.join(ROOT, "tools/fixtures/noaa-tides/book-2026-12-24.json.gz"))); LA = zoneinfo.ZoneInfo("America/Los_Angeles"); UTC = dt.timezone.utc
fails, errs = [], []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f": {str(detail)[:700]}"), flush=True)
    if not ok: fails.append(name)
at = lambda *a: dt.datetime(*a, tzinfo=UTC)
NOW = at(2026, 12, 26, 18)   # 10 AM Pacific, a Saturday
def built(now=at(2026, 12, 26, 7), move=0):   # the real builder's file; move: the same tides that many days later
    f = os.path.join(tempfile.mkdtemp(), "tides.json")
    def ask(u):
        st = re.search(r"station=(\w+)", u)[1]
        return json.dumps({"predictions": [{"t": (dt.datetime.strptime(t, "%Y-%m-%d %H:%M") + dt.timedelta(days=move)).strftime("%Y-%m-%d %H:%M"), "v": v, "type": k} for t, v, k in BOOK["gmt"][st]]}).encode()
    with contextlib.redirect_stdout(io.StringIO()): tides.main(now=now + dt.timedelta(days=move), ask=ask, live=lambda: None, sleep=lambda s: None, out=f, kept=f + ".kept")
    return open(f).read()
FILE = built()
def pacific(st, day0, days=4, move=0):   # [[day and time in Pacific, feet, high]] from the raw tables, by Python's own clock rules
    o = []
    for t, v, k in BOOK["gmt"][st]:
        d = (dt.datetime.strptime(t, "%Y-%m-%d %H:%M") + dt.timedelta(days=move)).replace(tzinfo=UTC).astimezone(LA)
        if day0 <= d.date() < day0 + dt.timedelta(days=days): o.append([d.strftime("%Y-%m-%d %H:%M"), float(v), k == "H"])
    return o
async def phone(b, file=FILE, noaa=True, port=0, keep=None, extra="", harbor_first=False):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2 if SHOTS else 1, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    ctx.file, ctx.noaa, ctx.asked, ctx.files, ctx.says = file, noaa, [], [], {}
    st = {"sfc.state": {"mode": "gray", "cur": "off", "port": port}, "sfc.ver": "9.9.9", "sfc.tipsSeen": 1, "sfc.portSet": 1}
    await ctx.add_init_script("if (!localStorage.getItem('seeded')) { localStorage.setItem('seeded', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); for (const [k, v] of Object.entries(%s)) localStorage.setItem(k, JSON.stringify(v)); }" % json.dumps(st) + extra)
    await fresh_data(ctx)
    async def own(route):
        ctx.files.append(route.request.url); f = ctx.file
        if f == "never": return   # it never answers
        if f is None: await route.abort()
        elif isinstance(f, int): await route.fulfill(status=f, body="no")
        else: await route.fulfill(content_type="application/json", body=f, headers=ctx.says)
    async def noaa_(route):
        q = dict(x.split("=", 1) for x in route.request.url.split("?")[1].split("&")); ctx.asked.append(q["station"])
        if not ctx.noaa: await route.abort(); return
        d0 = dt.datetime.strptime(q["begin_date"], "%Y%m%d")   # not the file's heights, so which one is on the screen shows
        await route.fulfill(headers={"Access-Control-Allow-Origin": "*"}, json={"predictions": [{"t": (d0 + dt.timedelta(days=d, hours=h)).strftime("%Y-%m-%d %H:%M"), "v": str(v), "type": k} for d in range(4) for h, v, k in ((2.2, 9.9, "H"), (8.1, 8.8, "L"), (13.6, 9.9, "H"), (20.6, 8.8, "L"))]})
    async def patient_app(route):   # the app waits 5 seconds for the file before it asks NOAA, and a slow machine can need more than that just to open the page: a minute here, but for the check of the 5 seconds themselves
        t, n = re.subn(r"\bbookFrom ?\+ ?(BOOK_WAIT|5e3)\b", "bookFrom+6e4", await (await route.fetch()).text()); assert n == 1, n
        if harbor_first:   # the tables that can wait start 12 seconds after the app opens. Here those 12 seconds begin when the harbor's own request is out: on a slow machine it came after them (seen on GitHub, Dec 29, 2026)
            t, n = re.subn(r"setTimeout\(tidePrefetch, ?(12000|12e3)\)", "(function w(){setTimeout(asks.length?tidePrefetch:w,asks.length?12e3:200)})()", t); assert n == 1, n
        await route.fulfill(body=t, content_type="text/javascript")
    if file != "never": await ctx.route(re.compile(r"/app\.js(\?|$)"), patient_app)
    await ctx.route("**/data/tides.json*", own); await ctx.route("https://api.tidesandcurrents.noaa.gov/**", noaa_); await ctx.route("https://api.weather.gov/**", lambda r: r.abort())
    return ctx
async def tab(ctx, now=NOW, wait=1200, wait_for="(sfcT.tides.data || []).length > 0"):
    pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e)[:300])); await pg.clock.set_system_time(now)
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(wait)
    if not wait_for: return pg
    for _ in range(150):   # a busy machine takes longer
        if await pg.evaluate(wait_for): break
        await pg.wait_for_timeout(200)
    return pg
LIST = "(sfcT.tides.data || []).map(q => [q.t, q.v, q.h])"
def same(got, want): return len(got) >= len(want) > 5 and [x for x in got if want[0][0] <= x[0] <= want[-1][0]] == want
NOAA_S = "(sfcT.tides.data || []).some(q => q.v > 8)"

async def the_file(b):
    ctx = await phone(b); pg = await tab(ctx); got = await pg.evaluate(LIST); want = pacific("TWC0419", dt.date(2026, 12, 25))
    check("the_files_highs_and_lows_in_pacific_time", got == want, [got[:3], want[:3]])
    await pg.evaluate("document.querySelector('#p-today').hidden = false; sfcDoor.open('today')"); note = await pg.evaluate("document.querySelector('#tideNote').textContent")
    check("the_words_stay_noaas", "NOAA tide predictions for San Clemente (station TWC0419), feet above mean lower low water" in note, note)
    ev = await pg.evaluate("(async () => { const a = await sfcT.tides.events('9410230', Date.now()), b = await sfcT.tides.events('TWC0403', Date.now() + 60 * 864e5); return [a, b]; })()")
    raw = lambda st, d0: [[int(dt.datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp() * 1000), float(v), int(k == "H")] for t, v, k in BOOK["gmt"][st] if d0 <= dt.datetime.strptime(t, "%Y-%m-%d %H:%M") <= d0 + dt.timedelta(hours=96)]
    check("a_catch_and_a_plan_60_days_on", ev[0] == raw("9410230", dt.datetime(2026, 12, 25)) and ev[1] == raw("TWC0403", dt.datetime(2027, 2, 23)), [ev[0][:2], ev[1][:2]])
    td = await pg.evaluate("sfcT.num.tideAt(33.2, -117.6, Date.now())"); check("the_tide_at_a_catch", td and td["id"] == "TWC0419" and td["next"]["ft"] in [x[1] for x in want], td)
    await pg.evaluate("sfcT.refresh()"); await pg.wait_for_timeout(1500)
    await pg.evaluate("Promise.all(['9410580', 'TWC0397', '9410988'].flatMap(s => [0, 2].map(d => sfcT.tides.events(s, Date.now() + d * 864e5))))")   # as Save for offline asks
    await pg.wait_for_timeout(12500); check("nothing_asked_of_noaa", not ctx.asked, ctx.asked[:5]); check("one_request_to_our_site_and_it_names_nothing", ctx.files == [BASE + "data/tides.json"], ctx.files)
    boat = await pg.evaluate("(sfcT.tides.boat(), document.querySelector('#boatList').innerText)"); check("ready_for_the_boat_says_how_far", "Tides at San Clemente, through Fri, Apr 23" in boat, [x for x in boat.split("\n") if "ide" in x])
    if SHOTS: await pg.evaluate("document.querySelector('#boatList').scrollIntoView({ block: 'center' })"); await pg.wait_for_timeout(500); await pg.screenshot(path=f"{SHOTS}/boat.png")
    await pg.close(); pg = await tab(ctx, NOW + dt.timedelta(hours=5)); check("the_same_day_isnt_asked_for_again", len(ctx.files) == 1 and not ctx.asked, ctx.files); await pg.close()
    pg = await tab(ctx, NOW + dt.timedelta(days=1, hours=2)); check("the_next_day_is", len(ctx.files) == 2 and not ctx.asked, ctx.files); await pg.close()
    # weeks later, no signal
    ctx.file, ctx.noaa = None, False
    for d in (30, 80, 117):
        t = NOW + dt.timedelta(days=d); pg = await tab(ctx, t); got = await pg.evaluate(LIST); want = pacific("TWC0419", (t.astimezone(LA) - dt.timedelta(days=1)).date())
        check(f"no_signal_{d}_days_on", same(got, want), [got[:2], want[:2]])
        if d == 80: td = await pg.evaluate("sfcT.num.tideAt(34.02, -119.7, Date.now())"); check("a_catch_there_too", td and td["id"] == "9410971", td)
        await pg.close()
    pg = await tab(ctx, NOW + dt.timedelta(days=130)); t = await pg.evaluate("[document.querySelector('#tideNote').textContent, sfcT.tides.data]"); check("past_its_end_nothing_is_made_up", not t[1] and "San Clemente (station" not in t[0], t); await ctx.close()

async def clocks(b):   # both clock-change days. In March the list is NOAA's own Pacific one; in November the same tides 238 days on, by Python's clock rules
    ctx = await phone(b, noaa=False); own = [[t, float(v), k == "H"] for t, v, k in BOOK["lst_ldt_96h_from_20270313"]]
    for h in (6, 13, 23): pg = await tab(ctx, at(2027, 3, 14, h)); got = await pg.evaluate(LIST); check(f"the_march_change_at_{h}z", same(got, own) if h != 6 else [x for x in got if x[0] >= own[0][0]][:6] == own[:6], [got, own]); await pg.close()
    await ctx.close(); ctx = await phone(b, file=built(move=238), noaa=False)
    for h in (6, 9, 20): pg = await tab(ctx, at(2027, 11, 7, h)); got = await pg.evaluate(LIST); want = pacific("TWC0419", (at(2027, 11, 7, h).astimezone(LA) - dt.timedelta(days=1)).date(), move=238); check(f"the_november_change_at_{h}z", same(got, want), [got, want]); await pg.close()
    await ctx.close()

async def instead(b):   # the file can't be used: NOAA is asked, as before
    j = json.loads(FILE); cut, high, text = (json.loads(FILE) for _ in range(3)); cut["st"]["TWC0419"][3] = cut["st"]["TWC0419"][3][:-9]; high["st"]["TWC0419"][3][1] = 99000; text["st"]["TWC0419"][3][4] = "x"
    j["st"].pop("TWC0419"); end = json.loads(FILE); x = end["st"]["TWC0419"]; t, n = x[0], 0
    while t + x[3][n] <= x[0] + 8 * 1440: t += x[3][n]; n += 2
    end["st"]["TWC0419"] = [x[0], x[0] + 8 * 1440, x[2], x[3][:n]]; tides.events(end["st"]["TWC0419"])   # whole, and it ends on January 1, 6 days on
    cases = {"missing": 404, "a_web_page": "<html>sign in</html>", "cut_short": FILE[:4000], "another_format": json.dumps(dict(json.loads(FILE), v=2)), "a_table_cut_short": json.dumps(cut), "a_height_that_cant_be": json.dumps(high), "words_for_numbers": json.dumps(text), "without_our_station": json.dumps(j), "ending_within_7_days": json.dumps(end), "slow": "never"}
    async def one(why, f):
        async with gate:
            ctx = await phone(b, file=f); pg = await tab(ctx, wait=2000)
            for _ in range(20):
                if await pg.evaluate(NOAA_S): break
                await pg.wait_for_timeout(400)
            check(f"{why}_asks_noaa", await pg.evaluate(NOAA_S) and "TWC0419" in ctx.asked, [ctx.asked[:3], await pg.evaluate(LIST)]); await ctx.close()
    gate = asyncio.Semaphore(3); await asyncio.gather(*(one(*c) for c in cases.items()))
    ctx = await phone(b, file=json.dumps(end), noaa=False); pg = await tab(ctx, wait=2000); got = await pg.evaluate(LIST); want = pacific("TWC0419", dt.date(2026, 12, 25)); check("ending_within_7_days_and_noaa_down_still_shows", same(got, want), got[:3]); await ctx.close()
    # a damaged newer one never takes a good one's place, also when the offline code (sw.js) or the iPhone app (native.js) kept it: they only look whether it can be read
    ctx = await phone(b, noaa=False); pg = await tab(ctx); await pg.close(); ctx.file = json.dumps(cut); pg = await tab(ctx, NOW + dt.timedelta(days=2))
    await pg.evaluate("t => caches.open('sfc-data').then(c => c.put(new URL('data/tides.json', location).href, new Response(t, { headers: { 'Content-Type': 'application/json' } })))", ctx.file); await pg.close(); ctx.file = None
    pg = await tab(ctx, NOW + dt.timedelta(days=40)); got = await pg.evaluate(LIST); check("a_damaged_newer_file_never_replaces_a_good_one", same(got, pacific("TWC0419", dt.date(2027, 2, 3))), got[:3]); await ctx.close()

READY = r"(sfcT.tides.boat(), (document.querySelector('#boatList').textContent.match(/Tides(: not saved yet| at San Clemente, (through \w+, \w+ \d+|today and tomorrow|today and the next 2 days|today))/) || [''])[0])"
OFF = "Object.defineProperty(navigator, 'onLine', { get: () => !localStorage.getItem('off') });"
QUIET = "localStorage.setItem('sfc.tgDay', JSON.stringify('2026-12-26'));"   # the day's tables count as saved ahead, so only what a catch asks for is asked
async def storage(b):   # where the copy is kept, and what's said about it
    # the iPhone app: its pages have an address the browser's cache refuses
    ctx = await phone(b, noaa=False, extra=OFF + "Cache.prototype.put = () => Promise.reject(new TypeError('scheme'));"); pg = await tab(ctx, wait_for=READY + ".includes('through')"); said = await pg.evaluate(READY); await pg.evaluate("localStorage.setItem('off', '1')"); await pg.close(); ctx.file = None
    pg = await tab(ctx, NOW + dt.timedelta(days=40)); got = await pg.evaluate(LIST); check("the_iphone_app_has_it_with_no_signal", "through Fri, Apr 23" in said and same(got, pacific("TWC0419", dt.date(2027, 2, 3))), [said, got[:2]]); await pg.close()
    # its last days, no signal
    pg = await tab(ctx, NOW + dt.timedelta(days=116)); said = await pg.evaluate(READY); check("the_last_days_are_said_too", "through Fri, Apr 23" in said, said); await pg.close()
    pg = await tab(ctx, NOW + dt.timedelta(days=118)); said = await pg.evaluate(READY); check("the_last_day_is_today", said.rstrip().endswith("today"), said); await ctx.close()
    # no room on the phone: tides show now, and nothing is promised for later
    ctx = await phone(b, noaa=False, extra="const no = () => { throw new DOMException('full', 'QuotaExceededError'); }, put = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) { return this.name === 'book' ? no() : put.apply(this, a); }; Cache.prototype.put = async () => no();")
    pg = await tab(ctx); said = await pg.evaluate(READY); check("no_room_promises_nothing", same(await pg.evaluate(LIST), pacific("TWC0419", dt.date(2026, 12, 25))) and "through" not in said, said); await ctx.close()
    # storage that never answers
    ctx = await phone(b, noaa=False, extra="const op = IDBFactory.prototype.open; IDBFactory.prototype.open = function (n, v) { return n === 'sfc-tides' ? {} : op.call(this, n, v); }; const co = CacheStorage.prototype.open; CacheStorage.prototype.open = function (n) { return n === 'sfc-data' ? new Promise(() => {}) : co.call(this, n); };")
    pg = await tab(ctx, wait=4000); check("storage_that_never_answers_holds_nothing_up", same(await pg.evaluate(LIST), pacific("TWC0419", dt.date(2026, 12, 25))), [await pg.evaluate("sfcT.tides.data"), ctx.files, ctx.asked]); await ctx.close()

# each request to NOAA: the harbor's own or not, and whether the phone had been told to wait by then. (On a slow machine that answer can come after the next stations' turn)
ASKS = "{ const f = window.fetch; window.asks = []; window.fetch = (u, o) => { u = String(u.url || u); if (u.includes('tidesandcurrents')) asks.push([/time_zone=lst_ldt/.test(u), !!localStorage.getItem('sfc.tgPause')]); return f(u, o); }; }"
async def asking(b):   # who is asked, and how often
    cut = json.loads(FILE); cut["st"] = {k: v for k, v in cut["st"].items() if k not in ("9410230", "TWC0403")}; cut = json.dumps(cut)
    ends = json.loads(FILE)   # every table ending on January 1
    for x in ends["st"].values():
        t, n = x[0], 0
        while t + x[3][n] <= x[0] + 8 * 1440: t += x[3][n]; n += 2
        x[1], x[3] = x[0] + 8 * 1440, x[3][:n]
    PAUSED = "if (!localStorage.getItem('sfc.tgPause')) localStorage.setItem('sfc.tgPause', String(%d));" % ((NOW + dt.timedelta(hours=20)).timestamp() * 1000)
    async def paused(why, f, most):
        ctx = await phone(b, file=f, extra=PAUSED); pg = await tab(ctx, wait=21000); check(f"told_to_wait_{why}", len(ctx.asked) <= most, ctx.asked); return ctx, pg
    ctx, pg = await paused("and_the_file_lacks_two", cut, 0); n = await pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.tg.')).length"); check("the_others_are_saved_from_the_file", n == 23, n); await ctx.close()
    ctx, pg = await paused("and_the_file_is_nearly_used_up", json.dumps(ends), 1); await ctx.close()   # (the harbor's own table, which the screen needs now)
    # told to wait in the middle of saving ahead: the rest isn't asked
    ctx = await phone(b, file=None, extra=ASKS); await ctx.route(re.compile(r"tidesandcurrents.*time_zone=gmt"), lambda r: (ctx.asked.append("429"), asyncio.ensure_future(r.fulfill(status=429, headers={"Access-Control-Allow-Origin": "*"}, body="")))[1])
    pg = await tab(ctx, wait=23000); a = await pg.evaluate("asks"); n = ctx.asked.count("429"); check("told_to_wait_half_way_stops_the_rest", 0 < n < 12 and not any(told for own, told in a if not own), [n, a]); await ctx.close()
    # a catch with no file: every station, so no request says where
    every = sorted(tides.STATIONS); CATCH = "sfcT.num.tideAt(34.02, -119.7, Date.now()).then(t => t && t.id, e => 'none')"
    ctx = await phone(b, file=None, extra=QUIET); pg = await tab(ctx); ctx.asked.clear(); got = await pg.evaluate(CATCH); check("a_catch_with_no_file_asks_for_every_station", got == "9410971" and sorted(ctx.asked) == every, sorted(ctx.asked)); await ctx.close()
    ctx = await phone(b, file=None, noaa=False, extra=QUIET); pg = await tab(ctx); ctx.asked.clear(); got = await pg.evaluate(CATCH); await pg.wait_for_timeout(500); check("and_none_twice_when_noaa_is_down", got == "none" and sorted(ctx.asked) == every, sorted(ctx.asked)); await ctx.close()
    ctx = await phone(b, extra=QUIET); pg = await tab(ctx); one = await pg.evaluate("sfcT.num.tideAt(33.2, -117.6, Date.now()).then(t => t.id)"); await pg.close(); ctx.file = cut.replace("9410971", "9410999"); ctx.asked.clear()
    pg = await tab(ctx, NOW + dt.timedelta(hours=9)); await pg.evaluate("indexedDB.deleteDatabase('sfc-tides'); caches.delete('sfc-data')"); await pg.close(); ctx.file = None
    pg = await tab(ctx, NOW + dt.timedelta(hours=9)); ctx.asked.clear(); got = await pg.evaluate(CATCH); check("an_earlier_catch_leaves_no_gap_in_the_list", one == "TWC0419" and got == "9410971" and sorted(ctx.asked) == every, sorted(set(every) - set(ctx.asked))); await ctx.close()
    lacks = json.loads(FILE); del lacks["st"]["9410971"]
    ctx = await phone(b, file=json.dumps(lacks), extra=QUIET); pg = await tab(ctx); ctx.asked.clear(); got = await pg.evaluate(CATCH); check("a_file_without_the_catchs_station_asks_for_every_one", got == "9410971" and sorted(ctx.asked) == every, sorted(ctx.asked)); await ctx.close()
    # our own site: a copy marked as an old one, or a clock that was wrong, doesn't count as asked today
    ctx = await phone(b, noaa=False); ctx.says = {"X-SFC-Saved": "1"}; pg = await tab(ctx); await pg.close(); ctx.says = {}; pg = await tab(ctx, NOW + dt.timedelta(hours=1)); await pg.close(); pg = await tab(ctx, NOW + dt.timedelta(hours=2)); check("an_old_copy_doesnt_count_as_asked", len(ctx.files) == 2, len(ctx.files)); await ctx.close()
    ctx = await phone(b, noaa=False); pg = await tab(ctx); await pg.evaluate("localStorage.setItem('sfc.bookAt', String(Date.now() + 40 * 864e5))"); await pg.close(); pg = await tab(ctx, NOW + dt.timedelta(hours=1)); check("a_clock_that_was_wrong_doesnt_stop_it", len(ctx.files) == 2, len(ctx.files)); await ctx.close()

CORS = {"Access-Control-Allow-Origin": "*"}
async def refused(b):   # NOAA says no, or answers with nothing in it
    # the harbor's own request is the first one out: told to wait there, the tables that can wait aren't asked for, nor when the app is opened again
    for no in (403, 429):
        ctx = await phone(b, file=None, extra=ASKS, harbor_first=True); own = []; await ctx.route(re.compile(r"tidesandcurrents.*time_zone=lst_ldt"), lambda r: (own.append(1), asyncio.ensure_future(r.fulfill(status=no, headers=CORS, body="")))[1])
        pg = await tab(ctx, wait=21000); a = await pg.evaluate("asks"); check(f"a_{no}_for_the_harbor_stops_the_rest", own and a and a[0][0] and not any(told for _, told in a) and len(ctx.asked) < 12, [len(own), a, ctx.asked]); await pg.close(); ctx.asked.clear()
        pg = await tab(ctx, NOW + dt.timedelta(hours=1), wait=21000); check(f"a_{no}_for_the_harbor_an_hour_later_too", not ctx.asked, ctx.asked); await ctx.close()
    # an answer with no tides in it is no answer: what the phone has is used
    end = cut_at(6.5)
    for why, body in (("an_error_in_words", {"error": {"message": "No Predictions data was found."}}), ("an_empty_list", {"predictions": []}), ("a_list_of_something_else", {"predictions": [{"x": 1}, {"x": 2}]}),
                      ("a_blank_height", {"predictions": [{"t": f"2026-12-{d} {h}", "v": v, "type": k} for d in (25, 26, 27, 28) for h, v, k in (("02:12", "9.9", "H"), ("08:06", "", "L"), ("13:36", "9.9", "H"), ("20:36", None, "L"))]})):
        ctx = await phone(b, file=end, extra=QUIET); await ctx.route("https://api.tidesandcurrents.noaa.gov/**", lambda r: r.fulfill(headers=CORS, json=body)); pg = await tab(ctx, wait=2000)
        got = await pg.evaluate("sfcT.num.tideAt(33.2, -117.6, Date.now()).then(t => t && t.next.ft, e => String(e))"); check(f"{why}_leaves_what_is_saved", got in [x[1] for x in pacific("TWC0419", dt.date(2026, 12, 26))], got)
        check(f"{why}_isnt_kept", not await pg.evaluate("Object.keys(localStorage).some(k => k.startsWith('sfc.tg.') && JSON.parse(localStorage[k]).length < 2 || k.startsWith('sfc.tg.') && JSON.parse(localStorage[k]).some(e => !e[1]))")); await ctx.close()

def cut_at(days):   # the file with every table ending that many days after NOW
    j = json.loads(FILE)
    for x in j["st"].values():
        x[1] = tides.minutes(NOW + dt.timedelta(days=days)); t, n = x[0], 0
        while n < len(x[3]) and t + x[3][n] <= x[1]: t += x[3][n]; n += 2
        x[3] = x[3][:n]; tides.events(x)
    return json.dumps(j)
async def limits(b):   # how long the file is waited for, and how much has to be left in it
    for _ in range(3):   # (the best of three: a slow machine can be late with everything. Too early is never right)
        ctx = await phone(b, file="never", extra="{ const f = window.fetch; window.asks = []; window.fetch = (u, o) => { asks.push([String(u.url || u), performance.now()]); return f(u, o); }; }"); pg = await tab(ctx, wait=9000)
        t = await pg.evaluate("[asks.find(a => a[0].includes('data/tides.json')), asks.find(a => a[0].includes('tidesandcurrents'))].map(a => a && a[1])"); await ctx.close()
        if None in t or t[1] - t[0] <= 6500: break
    check("noaa_is_asked_after_five_seconds", None not in t and 4900 <= t[1] - t[0] <= 6500, t)
    for days, asks in ((6.5, True), (7.5, False)):
        ctx = await phone(b, file=cut_at(days), extra=QUIET); pg = await tab(ctx, wait=3000); check(f"with_{days}_days_left_noaa_is{'' if asks else '_not'}_asked", bool(ctx.asked) == asks and await pg.evaluate(NOAA_S) == asks, ctx.asked); await ctx.close()

async def first_day(b):   # a catch on the file's first day in Pacific time: the day before isn't in the file, the tides on both sides of the catch are
    ctx = await phone(b, noaa=False, extra=QUIET); pg = await tab(ctx)
    for h in (8, 18, 30):
        when = at(2026, 12, 24) + dt.timedelta(hours=h); got = await pg.evaluate("t => sfcT.num.tideAt(33.2, -117.6, t).then(x => x && [x.since, x.next.ft], e => String(e))", when.timestamp() * 1000)
        r = [(dt.datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=UTC), float(v), k) for t, v, k in BOOK["gmt"]["TWC0419"]]; i = next(i for i, x in enumerate(r) if x[0] > when); check(f"a_catch_{h}_hours_into_the_file", i and got == [{"H": "high", "L": "low"}[r[i - 1][2]], r[i][1]] and not ctx.asked, [got, r[i - 1:i + 1], len(ctx.asked)]); ctx.asked.clear()
    before = await pg.evaluate("sfcT.num.tideAt(33.2, -117.6, %d).then(x => x, e => 'none')" % (at(2026, 12, 24, 0).timestamp() * 1000 - 36e5)); check("a_catch_before_the_file_isnt_made_up", before == "none", before); await ctx.close()
    # the same with a file that is nearly used up, so NOAA is asked first, and doesn't answer
    ctx = await phone(b, file=cut_at(6.5), noaa=False, extra=QUIET); pg = await tab(ctx); when = at(2026, 12, 24) + dt.timedelta(hours=18); ctx.asked.clear()
    got = await pg.evaluate("t => sfcT.num.tideAt(33.2, -117.6, t).then(x => x && [x.since, x.next.ft], e => String(e))", when.timestamp() * 1000); i = next(i for i, x in enumerate(r) if x[0] > when)
    check("a_catch_on_the_first_day_with_noaa_down", ctx.asked and got == [{"H": "high", "L": "low"}[r[i - 1][2]], r[i][1]], [got, len(ctx.asked)]); await ctx.close()

async def signed_out(b):   # another site's gate says no to the ocean data: tides go on
    ctx = await phone(b)
    async def page(route):
        r = await route.fetch(); t = (await r.text()).replace("<meta name=\"sfc-site\" content='{}'>", "<meta name=\"sfc-site\" content='{\"edition\":\"other\"}'>").replace("<!-- site scripts -->", '<script src="other/app.js"></script>'); await route.fulfill(response=r, body=t)
    await ctx.route(re.compile(r"/index\.html$"), page); await ctx.route("**/other/app.js", lambda r: r.fulfill(content_type="text/javascript", body="sfcDoor.gate = () => 'signin';"))
    for i in range(3):   # (on a busy machine the other site's script can take over 3 seconds, and the app doesn't wait longer for it: opened again)
        pg = await tab(ctx, wait_for="(sfcT.tides.data || []).length > 0 && document.querySelector('#stamp').innerText.includes('Sign in')")
        if i == 2 or "Sign in" in await pg.evaluate("document.querySelector('#stamp').innerText"): break
        await pg.close()
    got, says = await pg.evaluate(LIST), await pg.evaluate("document.querySelector('#stamp').innerText")
    check("tides_without_a_subscription", same(got, pacific("TWC0419", dt.date(2026, 12, 25))) and not ctx.asked and "Sign in" in says, [got[:2], says, ctx.asked[:3]]); await ctx.close()

async def main():
    sw = open(os.path.join(ROOT, "web/sw.js"), encoding="utf-8").read(); check("kept_by_the_offline_code_with_the_days_data", re.search(r"\\/data\\/\([a-z|-]*\btides\b[a-z|-]*\)\\\.json", sw) is not None)
    check("not_among_the_files_an_update_waits_for", "data/tides.json" not in re.search(r"const FILES = \[(.*?)\];", sw, re.S)[1])
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        async def part(f):
            try: await f(b)
            except Exception as e: check(f.__name__, False, repr(e))
        await asyncio.gather(*(part(f) for f in (the_file, clocks, instead, storage, asking, refused, limits, first_day, signed_out))); await b.close()
    check("no_errors", not errs, errs[:4]); print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
