"""v0.14: the Groups tab, and being in several code groups
Three phones against the group server's own code run here (tools/crew_dev_server.mjs):
- Groups is its own tab at the bottom; Mine points to it
- Kyle makes two groups; Bennett joins both, Pat only the first: each phone lists exactly its groups
- Kyle taps the water and Tell my group: with two groups he picks which ones get it (the last one used starts picked);
  picking both sends one hot bite to both
- Bennett's Groups tab shows a count of what's new, one list with the newest posts from all his groups (each tagged with its
  group), and the count clears once he has looked; Pat, in one group, sees one post
- the phone remembers which groups got the last post
- leaving one group keeps the other, with its posts

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v140.py http://127.0.0.1:8796/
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
SPOT = (33.43, -117.69)

async def phone(b, name):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    await fresh_data(ctx); await DEV.route(ctx)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    return pg, errs
async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
close = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
async def make(pg, name):
    await pg.evaluate(close); await pg.evaluate("document.querySelector('#crewNew').click()"); await pg.fill("#cwName", name); await pg.click("#cwMake"); await pg.wait_for_timeout(2000)
    link = await pg.evaluate("document.querySelector('#cwLink').value"); await pg.evaluate(close); return link
async def join(pg, link):
    await ready(pg, link); await pg.click("#cwJoin"); await pg.wait_for_timeout(1500); await pg.evaluate(close)
async def tell(pg):   # tap the water, then 👥 Tell my group
    await pg.evaluate("document.querySelector('#sheet').dataset.state !== 'closed' && document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(300)
    await pg.evaluate(f"sfcT.map.setView([{SPOT[0]}, {SPOT[1]}], 12); sfcT.map.fire('click', {{ latlng: L.latLng({SPOT[0]}, {SPOT[1]}) }}); 0"); await pg.wait_for_timeout(1500)
    await pg.evaluate("document.querySelector('#crewIt').click()"); await pg.wait_for_timeout(500)
GROUPS = "[...document.querySelectorAll('#crewList [data-crew] b')].map(b => b.textContent)"
FEED = "[...document.querySelectorAll('#grpFeed li')].map(li => ({ t: li.querySelector('b').textContent, by: li.querySelector('small').textContent.replace(/\\s+/g, ' ').trim(), nw: !!li.querySelector('.cwnew') }))"
DOT = "(() => { const d = document.querySelector('#grpDot'); return d.hidden ? '' : d.textContent; })()"

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        kp, kerr = await phone(b, "Kyle"); bp, berr = await phone(b, "Bennett"); pp, perr = await phone(b, "Pat")
        await ready(kp)
        tabs = await kp.evaluate("({ tabs: [...document.querySelectorAll('.tabs button')].filter(x => !x.hidden).map(x => x.dataset.tab), fits: [...document.querySelectorAll('.tabs button')].every(x => x.hidden || x.scrollWidth <= x.clientWidth + 1), moved: !document.querySelector('#grpMoved').hidden, inMine: !!document.querySelector('#p-marks #crewSec'), inTab: !!document.querySelector('#p-groups #crewSec') })")
        check("groups_is_its_own_tab", tabs == {"tabs": ["layers", "today", "spots", "marks", "log", "groups"], "fits": True, "moved": True, "inMine": False, "inTab": True}, tabs)
        await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(300); await kp.evaluate("document.querySelector('#grpMoved [data-grp]').scrollIntoView()"); await kp.click("#grpMoved [data-grp]"); await kp.wait_for_timeout(400)
        check("mine_points_to_groups", await kp.evaluate("!document.querySelector('#p-groups').hidden && document.querySelector('.tabs button.on').dataset.tab === 'groups'"), "")
        await kp.screenshot(path="/tmp/v140_empty.png")
        l1 = await make(kp, "Dana Point boys"); l2 = await make(kp, "Work crew")
        await join(bp, l1); await join(bp, l2); await join(pp, l1)
        gk, gb, gp = await kp.evaluate(GROUPS), await bp.evaluate(GROUPS), await pp.evaluate(GROUPS)
        check("each_phone_lists_its_groups", gk == ["Dana Point boys", "Work crew"] and gb == ["Dana Point boys", "Work crew"] and gp == ["Dana Point boys"], (gk, gb, gp))
        # Kyle sends one hot bite to both groups
        await tell(kp)
        pick = await kp.evaluate("({ chips: [...document.querySelectorAll('#cwWhich button')].map(x => x.textContent + (x.classList.contains('on') ? '*' : '')), send: document.querySelector('#cwSend').textContent })")
        check("pick_which_groups", pick == {"chips": ["Dana Point boys*", "Work crew"], "send": "Send to the group"}, pick)
        await kp.click("#cwWhich button:nth-child(2)"); await kp.wait_for_timeout(200)
        check("send_button_counts_groups", await kp.evaluate("document.querySelector('#cwSend').textContent") == "Send to 2 groups", "")
        await kp.select_option("#cwSp", "Yellowtail"); await kp.fill("#cwN", "4"); await kp.fill("#cwNote", "on the iron, 90 ft"); await kp.click("#cwSend"); await kp.wait_for_timeout(2500)
        sent = await kp.evaluate("({ toast: document.querySelector('#toast').textContent, last: JSON.parse(localStorage.getItem('sfc.crewLast') || '[]').length, card: document.querySelector('#crewCard').hidden })")
        check("sent_to_both", "Sent to 2 groups" in sent["toast"] and sent["last"] == 2 and sent["card"], sent)
        # nobody picked: it says so instead of sending nothing
        await tell(kp)
        both = await kp.evaluate("[...document.querySelectorAll('#cwWhich button.on')].length")
        await kp.click("#cwWhich button:nth-child(1)"); await kp.click("#cwWhich button:nth-child(2)"); await kp.click("#cwSend"); await kp.wait_for_timeout(500)
        check("remembers_last_groups_and_needs_one", both == 2 and "at least one group" in await kp.evaluate("document.querySelector('#toast').textContent") and not await kp.evaluate("document.querySelector('#crewCard').hidden"), both)
        await kp.evaluate(close)
        # Bennett: a count on the tab, one list across both groups, and the count clears once he has looked
        await ready(bp); await bp.wait_for_timeout(2500)
        dot = await bp.evaluate(DOT)
        check("tab_counts_whats_new", dot == "2", dot)
        await bp.evaluate("document.querySelector('.tabs [data-tab=groups]').click()"); await bp.wait_for_timeout(1200)
        feed = await bp.evaluate(FEED); lst = await bp.evaluate("[...document.querySelectorAll('#crewList .cwrow')].map(x => x.textContent.replace(/\\s+/g, ' ').trim())")
        check("one_list_for_all_groups", len(feed) == 2 and all(f["t"] == "Yellowtail ×4" and "Kyle" in f["by"] and f["nw"] for f in feed) and sorted("Work crew" in f["by"] for f in feed) == [False, True] and any("Dana Point boys" in f["by"] for f in feed), feed)
        check("groups_show_their_new", len(lst) == 2 and all("1 new" in x for x in lst), lst)
        check("count_clears_when_seen", await bp.evaluate(DOT) == "", "")
        await bp.screenshot(path="/tmp/v140_groups.png")
        await bp.click("#grpFeed li [data-show]"); await bp.wait_for_timeout(1200)
        check("show_goes_to_the_map", "Yellowtail" in await bp.evaluate("document.querySelector('#readout').textContent") and await bp.evaluate("document.querySelector('#sheet').dataset.state") == "closed", "")
        await ready(bp); check("seen_stays_seen", await bp.evaluate(DOT) == "", await bp.evaluate(DOT))
        # Pat is only in the first group
        await ready(pp); await pp.wait_for_timeout(2000); await pp.evaluate("document.querySelector('.tabs [data-tab=groups]').click()"); await pp.wait_for_timeout(1000); pf = await pp.evaluate(FEED)
        check("one_group_one_post", len(pf) == 1 and "Dana Point boys" in pf[0]["by"], pf)
        # Bennett leaves Work crew: the other group and its post stay
        await bp.evaluate("document.querySelector('.tabs [data-tab=groups]').click()"); await bp.wait_for_timeout(500); await bp.evaluate("[...document.querySelectorAll('#crewList [data-crew]')][1].click()"); await bp.wait_for_timeout(1500)
        await bp.click("#cwLeave"); await bp.click("#cwLeave"); await bp.wait_for_timeout(1500)
        left = await bp.evaluate(f"({{ groups: {GROUPS}, feed: {FEED}.length }})")
        check("leaving_one_keeps_the_other", left == {"groups": ["Dana Point boys"], "feed": 1}, left)
        check("no_errors", not kerr and not berr and not perr, (kerr[:2], berr[:2], perr[:2]))
        await b.close()

try: asyncio.run(run())
finally: DEV.close()
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
