"""v0.17: live location in code groups
Two phones against the group server's own code run here (tools/crew_dev_server.mjs), each with its own GPS:
- 📡 shows once you're in a group; its card picks the groups and how long, and Start shares
- Kyle shares: his 📡 goes green, his own boat shows, and the server holds only a scrambled position (in memory, not storage)
- Bennett's map shows Kyle's boat with his name and age, pointing the way he's heading; a tap gives the readout with Go to;
  the Groups tab lists him with distance and bearing; 📡 counts him
- Kyle moves: Bennett sees him move; Kyle stops: he's gone from Bennett's map after the next check
- the time picked runs out: sharing stops by itself and says so; reopening the app inside the time carries on and says so
- Bennett switches off group posts in Layers: the live boats go too

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v170.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
DEV = DevServer()
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
KYLE, KYLE2, BEN = (33.40, -117.72), (33.36, -117.68), (33.46, -117.70)

async def phone(b, name, at):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                              geolocation={"latitude": at[0], "longitude": at[1], "accuracy": 8}, permissions=["geolocation"])
    await fresh_data(ctx); await DEV.route(ctx)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs
async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
close = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
MARKS = "[...document.querySelectorAll('.livem')].map(m => ({ t: m.querySelector('span').textContent, arrow: !!m.querySelector('path'), rot: (m.querySelector('path') || { getAttribute: () => '' }).getAttribute('transform') || '', old: m.classList.contains('old') }))"
LIVEBTN = "(() => { const b = document.querySelector('#btnLive'); return { hidden: b.hidden, live: b.classList.contains('live'), buddies: b.classList.contains('buddies'), n: b.querySelector('em').textContent, shown: getComputedStyle(b).display !== 'none' }; })()"

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        kctx, kp, kerr = await phone(b, "Kyle", KYLE); bctx, bp, berr = await phone(b, "Bennett", BEN)
        await ready(kp)
        check("no_button_without_a_group", await kp.evaluate(LIVEBTN + ".hidden"))
        await kp.evaluate("document.querySelector('#crewNew').click()"); await kp.fill("#cwName", "Dana Point boys"); await kp.click("#cwMake"); await kp.wait_for_timeout(2000)
        link = await kp.evaluate("document.querySelector('#cwLink').value"); await kp.evaluate(close)
        await ready(bp, link); await bp.click("#cwJoin"); await bp.wait_for_timeout(1500); await bp.evaluate(close)
        await ready(kp)
        btn = await kp.evaluate(LIVEBTN)
        check("button_once_in_a_group", not btn["hidden"] and not btn["live"], btn)
        # Kyle: 📡 › 4 hours (the default) › Start
        await kp.evaluate("document.querySelector('#btnLive').click()"); await kp.wait_for_timeout(400)
        card = await kp.evaluate("({ h: document.querySelector('#crewCard h3, #crewCard .lf-head strong').textContent, fors: [...document.querySelectorAll('#lvFor button')].map(x => x.textContent + (x.classList.contains('on') ? '*' : '')), go: !!document.querySelector('#lvGo') })")
        check("card_asks_how_long", card["fors"] == ["1 hour", "4 hours*", "All day (12 h)"] and card["go"], card)
        await kp.click("#lvGo"); await kp.wait_for_timeout(2500)
        st = await kp.evaluate("({ share: sfcT.liveShare, card: document.querySelector('#crewCard').textContent, boat: !!document.querySelector('.boat') })")
        hrs = (st["share"]["until"] - st["share"]["at"]) / 3600e3 if st["share"] else 0
        check("sharing_for_4_hours", st["share"] and abs(hrs - 4) < .01 and "Sharing your location" in st["card"] and "Stop sharing" in st["card"], st)
        check("own_boat_shows", st["boat"], st)
        await kp.evaluate(close); await kp.wait_for_timeout(300)
        btn = await kp.evaluate(LIVEBTN)
        check("button_green_and_stays_out", btn["live"] and btn["shown"], btn)
        dump = json.dumps(DEV.dump())
        check("server_stores_no_position", "33.4" not in dump and "-117.7" not in dump and "Kyle" not in dump and '"live' not in dump, dump[:300])
        # Bennett sees him
        await ready(bp); await bp.wait_for_timeout(4500)
        m = await bp.evaluate(MARKS)
        check("buddy_on_the_map", len(m) == 1 and m[0]["t"].startswith("Kyle") and not m[0]["old"], m)
        btn = await bp.evaluate(LIVEBTN)
        check("button_counts_buddies", btn["buddies"] and btn["n"] == "1" and btn["shown"], btn)
        await bp.evaluate("document.querySelector('.livem').closest('.leaflet-marker-icon').dispatchEvent(new MouseEvent('click', { bubbles: true }))"); await bp.wait_for_timeout(800)
        ro = await bp.evaluate("document.querySelector('#readout').textContent")
        check("tap_gives_readout_and_go_to", "📡 Kyle" in ro and "Dana Point boys" in ro and "Go to" in ro, ro[:300])
        await bp.click("#readout .x")
        await bp.evaluate("document.querySelector('.tabs [data-tab=groups]').click()"); await bp.wait_for_timeout(900)
        gl = await bp.evaluate("document.querySelector('#grpLiveBox').hidden ? '' : document.querySelector('#grpLive').textContent")
        check("groups_tab_lists_him_with_bearing", "Kyle" in gl and " nm at " in gl and "°T" in gl, gl)
        await bp.evaluate("document.querySelector('#sheetClose') && document.querySelector('#sheetClose').click()")
        # Kyle moves and heads somewhere
        await kctx.set_geolocation({"latitude": KYLE2[0], "longitude": KYLE2[1], "accuracy": 8}); await kp.wait_for_timeout(1500)
        await kp.evaluate("sfcT.liveSend(true)"); await kp.wait_for_timeout(800)
        await bp.evaluate("sfcT.livePoll()"); await bp.wait_for_timeout(900)
        pos = await bp.evaluate("sfcT.LIVEPOS.size ? [...sfcT.LIVEPOS.values()][0].map(x => [x.la, x.lo]) : []")
        check("he_moves_on_your_map", pos and abs(pos[0][0] - KYLE2[0]) < 1e-4 and abs(pos[0][1] - KYLE2[1]) < 1e-4, pos)
        # Kyle stops: gone from Bennett's map at the next check
        await kp.evaluate("document.querySelector('#btnLive').click()"); await kp.wait_for_timeout(400); await kp.click("#lvStop"); await kp.wait_for_timeout(900)
        check("stop_stops", await kp.evaluate("sfcT.liveShare === null && !document.querySelector('#btnLive').classList.contains('live')"))
        await bp.evaluate("sfcT.livePoll()"); await bp.wait_for_timeout(900)
        check("gone_after_stop", await bp.evaluate(MARKS) == [], await bp.evaluate(MARKS))
        # the time runs out by itself
        await kp.evaluate(close); await kp.evaluate("sfcT.liveStart(1)"); await kp.wait_for_timeout(1500)
        check("one_hour_share", await kp.evaluate("Math.abs((sfcT.liveShare.until - sfcT.liveShare.at) / 36e5 - 1) < .01"))
        # reopening inside the time carries on, and says so
        await ready(kp); await kp.wait_for_timeout(3500)
        t = await kp.evaluate("document.querySelector('#toast').textContent")
        check("reopen_carries_on_and_says_so", "Still sharing your location" in t and await kp.evaluate("!!sfcT.liveShare"), t)
        await kp.evaluate("sfcT.liveUntil = Date.now() - 1000; sfcT.liveTick()"); await kp.wait_for_timeout(500)
        t = await kp.evaluate("document.querySelector('#toast').textContent")
        check("time_up_stops_by_itself", "time you picked is up" in t and await kp.evaluate("sfcT.liveShare === null"), t)
        # group posts off in Layers: the live boats go too
        await kp.evaluate("sfcT.liveStart(1)"); await kp.wait_for_timeout(1500); await kp.evaluate("sfcT.liveSend(true)"); await kp.wait_for_timeout(600)
        await bp.evaluate("document.querySelector('#btnLive').click()"); await bp.wait_for_timeout(1500); n_on = len(await bp.evaluate(MARKS))   # (looking at 📡 checks every group at once)
        lc = await bp.evaluate("document.querySelector('#crewCard').hidden ? '' : document.querySelector('#crewCard').textContent"); await bp.evaluate(close)
        check("card_lists_who_is_live", "Kyle" in lc and "Live now" in lc and "from Dana Point" in lc, lc[:400])
        await bp.evaluate("document.querySelector('#lCrew').click()"); await bp.wait_for_timeout(500)
        check("layers_switch_hides_them", n_on == 1 and await bp.evaluate(MARKS) == [], n_on)
        await kp.screenshot(path="/tmp/v170_kyle.png"); await bp.evaluate("document.querySelector('#lCrew').click()"); await bp.wait_for_timeout(400); await bp.screenshot(path="/tmp/v170_bennett.png")
        check("no_errors", not kerr and not berr, (kerr[:2], berr[:2]))
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails or "none")
    sys.exit(1 if fails else 0)

try: asyncio.run(run())
finally: DEV.close()
