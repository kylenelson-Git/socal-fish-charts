"""Groups, end to end: the relay never sees what the privacy words say it can't (the owner's reviewer, Dec 15, before launch).
Two phones run the real app against the real group server code (tools/crew_dev_server.mjs, through crew_dev.py). One makes a group,
the other joins with the invite link; they post a hot bite with a made-up spot name and note, chat, change their names in Settings
and share a live position. Every request either phone makes is kept: to the relay (method, address, headers, body) and to anywhere
else (address). None may carry a post's words, the spot's name, anyone's name, the group's name, the live position's or the post's
digits, the group's key or invite secret, or the invite link's # part; and the server's own store (GET /__dump) holds none of them.
    python3 tools/run_gate.py --only test_groups_e2e_privacy.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_groups_e2e_privacy.py)"""
import asyncio, json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer, API
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
DEV = DevServer()
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
# made-up words and numbers, each one easy to find if it ever leaked
GROUP, A_NAME, B_NAME, A_NEW, B_NEW = "Zorblatt Fleet", "Captain Quillon", "Deckhand Wexley", "Skipper Thorvaldine", "Mate Brindlecombe"
SPOT, NOTE, CHAT_A, CHAT_B = "Kelp corner Pellucidar", "surface iron Gloxinia blue", "Purple narwhal at the fuel dock", "Meet by the Quokkamoor buoy"
BITE = (33.43217, -117.71589); SPOTAT = (33.44731, -117.70263); LIVE = (33.45123, -117.72345)
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}", flush=True)
SENT = []   # every request a phone made: { who, url, method, headers, body }

async def phone(b, who, name, geo):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                              geolocation={"latitude": geo[0], "longitude": geo[1], "accuracy": 8}, permissions=["geolocation"])
    await fresh_data(ctx)
    async def relay(route):   # the relay: kept, then answered by the real server code
        rq = route.request; SENT.append({"who": who, "url": rq.url, "method": rq.method, "headers": await rq.all_headers(), "body": rq.post_data or ""})
        await route.fulfill(response=await route.fetch(url=DEV.base + rq.url[len(API):]))
    async def other(route):   # anywhere else: kept too (its address), then the page's own files are served and the rest refused (the gate's network is off)
        rq = route.request
        if not rq.url.startswith(API): SENT.append({"who": who, "url": rq.url, "method": rq.method, "headers": await rq.all_headers(), "body": rq.post_data or ""})
        if rq.url.startswith(API): await route.fallback()
        elif rq.url.startswith(BASE): await route.continue_()
        else: await route.abort()
    await ctx.route("**/*", other); await ctx.route(API + "/**", relay)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.crewMe', {json.dumps(json.dumps(name))}); }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
    return ctx, pg, errs
async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
close = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
async def sync(pg, ms=1800): await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(ms)

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        actx, ap, aerr = await phone(b, "A", A_NAME, LIVE); bctx, bp, berr = await phone(b, "B", B_NAME, LIVE)
        # 1. A makes the group; B joins with the invite link
        await ready(ap)
        await ap.evaluate("document.querySelector('#crewNew').click()"); await ap.fill("#cwName", GROUP); await ap.click("#cwMake"); await ap.wait_for_timeout(2000)
        link = await ap.evaluate("document.querySelector('#cwLink').value"); await ap.evaluate(close)
        crew = await ap.evaluate("sfcT.chat.crews[0] && { i: sfcT.chat.crews[0].i, k: sfcT.chat.crews[0].k, j: sfcT.chat.crews[0].j || '' }")
        check("the_group_is_made_with_an_invite_link", bool(crew) and "#crew=" in (link or ""), {"crew": crew, "link": link})
        await ready(bp, link); await bp.click("#cwJoin"); await bp.wait_for_timeout(1500); await bp.evaluate(close)
        joined = await bp.evaluate("sfcT.chat.crews.map(c => ({ i: c.i, mid: !!c.mid }))")
        check("the_second_phone_joins", joined == [{"i": crew["i"], "mid": True}], joined)
        # 2. A posts a hot bite with a note, and a spot with a name
        await ap.evaluate(f"sfcT.tellAt({BITE[0]}, {BITE[1]})"); await ap.wait_for_timeout(500)
        await ap.select_option("#cwSp", "Yellowtail"); await ap.fill("#cwN", "3"); await ap.fill("#cwNote", NOTE); await ap.click("#cwSend"); await ap.wait_for_timeout(1500); await ap.evaluate(close)
        await ap.evaluate(f"sfcT.tellAt({SPOTAT[0]}, {SPOTAT[1]})"); await ap.wait_for_timeout(500)
        await ap.evaluate("document.querySelector('#cwKind [data-k=spot]').click()"); await ap.fill("#cwSpot", SPOT); await ap.click("#cwSend"); await ap.wait_for_timeout(1500); await ap.evaluate(close)
        # 3. chat both ways
        await ap.evaluate("sfcT.chat.open()"); await ap.wait_for_timeout(1300); await ap.fill("#chText", CHAT_A); await ap.click("#chGo"); await ap.wait_for_timeout(900); await ap.evaluate(close)
        await bp.evaluate("sfcT.chat.open()"); await bp.wait_for_timeout(1300); await bp.fill("#chText", CHAT_B); await bp.click("#chGo"); await bp.wait_for_timeout(900); await bp.evaluate(close)
        # 4. both change the name their group sees (Settings › your name)
        for pg, nm in ((ap, A_NEW), (bp, B_NEW)):
            await pg.evaluate("(v => { const e = document.querySelector('#setMe'); e.value = v; e.dispatchEvent(new Event('change')); })", nm); await pg.wait_for_timeout(1500)
        # 5. A shares a live position with the group
        await ap.evaluate("document.querySelector('#liveOpen').click()"); await ap.wait_for_timeout(600)
        await ap.evaluate("document.querySelectorAll('#lvWhich button').forEach(x => { if (!x.classList.contains('on')) x.click(); })")
        await ap.click("#lvGo"); await ap.wait_for_timeout(2500); await ap.evaluate("sfcT.liveSend && sfcT.liveSend(true)"); await ap.wait_for_timeout(1500)
        # B reads it all: it must have gone through the relay, scrambled, and come back whole
        await sync(bp, 2500); await bp.evaluate("sfcT.livePoll && sfcT.livePoll(true)"); await bp.wait_for_timeout(1500)
        await bp.evaluate("sfcT.chat.open()"); await bp.wait_for_timeout(1500)
        got = await bp.evaluate("""(() => ({ posts: JSON.parse(localStorage.getItem('sfc.crewPosts') || '{}'), chat: [...document.querySelectorAll('#chList li[data-c] p')].map(p => p.textContent),
          names: [...document.querySelectorAll('#chList li[data-c] .chm b')].map(b => b.textContent), live: sfcT.LIVEPOS ? [...sfcT.LIVEPOS.values()].flat().map(x => ({ n: x.n, la: x.la ?? x.lat, lo: x.lo ?? x.lon })) : null }))()""")
        await bp.evaluate(close)
        ps = json.dumps(got["posts"])
        check("the_other_phone_reads_the_hot_bite_and_the_spot", NOTE in ps and SPOT in ps and str(BITE[0]) in ps, ps[:400])
        check("the_other_phone_reads_the_chat", CHAT_A in got["chat"] and CHAT_B in got["chat"], got["chat"])
        check("the_other_phone_sees_the_new_name", A_NEW in got["names"], got["names"])
        check("the_other_phone_sees_the_live_position", bool(got["live"]) and any(abs((x["la"] or 0) - LIVE[0]) < 1e-3 for x in got["live"]), got["live"])

        # ---- what left the phones
        relay = [s for s in SENT if s["url"].startswith(API)]
        kinds = {(s["method"], s["url"][len(API):].split("?")[0].split("/")[-1]) for s in relay}
        need = {("POST", "crews"), ("POST", "join"), ("POST", "posts"), ("POST", "chat"), ("POST", "name"), ("POST", "live")}
        check("every_kind_of_request_was_made_and_seen", need <= kinds, sorted(kinds))
        secrets = [GROUP, A_NAME, B_NAME, A_NEW, B_NEW, SPOT, NOTE, CHAT_A, CHAT_B, "Gloxinia", "Pellucidar", "Quokkamoor", "narwhal", "Quillon", "Wexley", "Thorvaldine", "Brindlecombe", "Zorblatt",
                   crew["k"], *( [crew["j"]] if crew["j"] else []), link.split("#", 1)[1]]
        digits = [f"{v:.5f}".lstrip("-") for v in (*BITE, *SPOTAT, *LIVE)] + [f"{v:.3f}".lstrip("-") for v in (*BITE, *SPOTAT, *LIVE)] + [f"{v:.5f}".lstrip("-").replace(".", "") for v in (*BITE, *SPOTAT, *LIVE)]
        def leaks(s):   # words, names and keys: in no request to anywhere; positions: in no request to the relay (the app's own forecasts may ask by place)
            low = " ".join([s["url"], s["body"], json.dumps(s["headers"])]).lower()
            return [w for w in secrets + (digits if s["url"].startswith(API) else []) if w and w.lower() in low]
        bad = [(s["who"], s["method"], s["url"][:120], leaks(s)) for s in SENT if leaks(s)]
        check("no_request_carries_words_names_spots_positions_or_keys", not bad and len(relay) >= 8, {"leaks": bad[:8], "relay_requests": len(relay)})
        check("the_invite_links_hash_part_never_leaves_the_page", not any("#" in s["url"] for s in SENT) and not any(link.split("#", 1)[1] in (s["url"] + s["body"]) for s in SENT), [s["url"][:120] for s in SENT if "#" in s["url"]][:5])
        store = json.dumps(DEV.dump())
        held = [w for w in secrets + digits if w and w.lower() in store.lower()]
        check("the_server_holds_none_of_them", not held, held)
        check("no_page_errors", not aerr and not berr, aerr + berr)
        await b.close()
    print(f"{passes} passed, {len(fails)} failed")
    if fails: print("FAILED: " + json.dumps(fails))
    DEV.close(); sys.exit(1 if fails else 0)

asyncio.run(run())
