"""Spots and catches in a chat (spec: "Share spots and catches in a chat: the requirement", Kyle Dec 24, 2026; friends.js, sfcChatShareStart).
Phones against the group server's own code run here (tools/crew_dev_server.mjs). Invented names, spots and catches only. What a phone sends is
read as it was just before it's scrambled (SPY), and "nothing was sent" is counted at the server.
 A. three spots to a group: nothing ticked to begin with; the check screen names the group, its people and every spot with its note; a double tap
    doesn't send; Stop; 10 seconds before anything leaves; the spot's own notes never go; the other phone's card, map and Save; Keep, backup
 B. every spot, and more than 10: the number has to be typed; more than one message holds: said, and the rest after
 C. catches: no place, notes or hour unless switched on
 D. while it counts: no signal, the app in the background or closed, the chat left, someone new in the group, a spot deleted, removed from the group;
    the server failing (no second try by itself), and one that went after all
 E. a friend: not before Keep; none once it's over
 F. an older version shows the words, and the card after its update; a damaged or hostile message; the notification
 H. a share and typed words in one chat don't disturb each other
 I. a lost answer with the app closed in between; the last look before it goes: left and back, a retry minutes later
 J. what the last look compares: a friend no longer confirmed, a catch changed meanwhile, a place that arrives late; more than 10 with noted places
 K. a retry whose first try was refused, with a check in between; two groups; a full phone; a group left on the way; words about an old try
 L. an old copy of the same share in a long chat isn't the new one; the log form over Stop; sent, with no room to show it
 M. Hide my stuff; Delete on one found late; characters that can't be seen; a computer that slept
 N. a chat over the map, as an invite link opens it: Home or Back to it stops the share; elsewhere Stop stays in sight
 G. the looks: 390 and 320 px, Day, Night, Bright sun and Night vision

    python3 tools/run_gate.py --only test_chat_share.py            (one part: CHAT_SHARE=A,C)
"""
import asyncio, json, os, pathlib, re, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer
from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
PARTS = [p for p in os.environ.get("CHAT_SHARE", "").split(",") if p] or list("ABCDEFGHIJKLMNO")
SHOTS = os.environ.get("CHAT_SHARE_SHOTS", "")
DEV = DevServer(); fails, n_ok = [], 0
def check(name, ok, detail=""):
    global n_ok
    if ok: n_ok += 1
    else: fails.append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else ": " + json.dumps(detail, default=str, ensure_ascii=False)[:900]), flush=True)
OFF = (r"chatShare:\s*(?:true|!0)", "chatShare:false")   # CFG.chatShare in app.js as served (the deploy minifies it to !0)
TAIL = " (Not showing? Update the app.)"

# ---------- made-up spots and catches ----------
def spot(i, **k): return {"name": f"Test spot {i}", "lat": round(33.1 + i * .003, 6), "lon": round(-117.9 - i * .002, 6), "type": "pin", "t": "2026-12-01T12:00:00.000Z", **k}
RESERVE = {"name": "Reserve test", "lat": 33.5392, "lon": -117.7935, "type": "reef", "t": "2026-12-01T12:00:00.000Z"}   # inside a no-fishing area on the app's own map (checked in part A)
MEXICO = {"name": "South test", "lat": 32.35, "lon": -117.4, "type": "fish", "t": "2026-12-01T12:00:00.000Z"}
def fish(i, **k): return {"id": f"tst{i}", "v": 1, "t": f"2026-12-{9 - i % 8:02d}T19:{i % 60:02d}:00.000Z", "lat": 33.2 + i * .001, "lon": -117.9, "src": "gps", "species": "Yellowtail", "count": 1 + i % 3, "kept": 1, "bait": "Sardine",
                          "size": {"v": 20 + i, "u": "lb"}, "notes": f"Secret words {i}", "method": "Fly-line", "cond": {"sst": {"f": 63.3, "nm": 0}}, **k}

INIT = """(() => { if (!window.SubtleCrypto) return; const enc = SubtleCrypto.prototype.encrypt; window.__sealed = [];   // SPY: what's scrambled, as it was; __forge: what a changed app would send instead
  SubtleCrypto.prototype.encrypt = function (al, k, data) { let t = ''; try { t = new TextDecoder().decode(data); } catch (e) { /* not text */ }
    if (t.startsWith('{') && t.includes('"x"')) { if (window.__forge) { t = JSON.stringify(window.__forge); window.__forge = null; data = new TextEncoder().encode(t); } window.__sealed.push(t); } return enc.call(this, al, k, data); };
  const now = performance.now.bind(performance); let ahead = 0; performance.now = () => now() + ahead; window.__ff = ms => { ahead += ms; };
  window.__said = []; new MutationObserver(() => { const t = document.getElementById('toast'); if (t && !t.hidden && t.textContent && window.__said.slice(-1)[0] !== t.textContent) window.__said.push(t.textContent); }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['hidden'] }); })();"""   # __said: every message since the page opened, for one that comes while it's still loading
SAID = "window.__said.join(' | ')"
async def phone(b, name=None, marks=(), patch=None, w=390, h=844, store=None, look=None, sw=False):
    ctx = await b.new_context(service_workers="allow" if sw else "block", viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", storage_state=store)
    await fresh_data(ctx); await DEV.route(ctx)
    kv = {"state": {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}, "ver": "9.9.9", "tipsSeen": 1, "marks": list(marks), **({"crewMe": name} if name else {}), **(look or {})}
    seed = "" if store else "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items()) + "localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.test', '1');"
    await ctx.add_init_script(INIT + f"if (location.protocol !== 'about:' && !sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); {seed} }}")
    pg = await ctx.new_page(); patient.limit(pg, 12000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300])); pg.on("dialog", lambda d: asyncio.ensure_future(d.dismiss())); pg.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and pg.errs.append(m.text[:300]))
    if patch:
        async def served(route):
            r = await route.fetch(); t, n = re.subn(patch[0], patch[1], await r.text(), count=1)
            if n != 1: pg.errs.append(f"switch not found in app.js as served: {route.request.url} {r.status} {len(t)}")
            await route.fulfill(response=r, body=t)
        await pg.route("**/app.js", served)
    return pg
async def bye(pg):   # closed; a request still being answered just then is no fault of the app
    for x in (pg, pg.context): await x.unroute_all(behavior="ignoreErrors")
    await pg.context.close()
async def ready(pg, url=None):   # opened, or closed and opened again
    if pg.url.startswith(BASE): await pg.goto("about:blank")
    await pg.goto(url or BASE + "index.html#groups", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
async def put_log(pg, items):
    await pg.evaluate("""l => new Promise((ok, no) => { const q = indexedDB.open('sfc', 1); q.onerror = no; q.onsuccess = () => { const t = q.result.transaction('log', 'readwrite'); for (const e of l) t.objectStore('log').put(e); t.oncomplete = () => { q.result.close(); ok(); }; }; })""", items)
SHUT = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
async def make(pg, name):   # a group -> its link
    await pg.evaluate("document.querySelector('#crewNew').click()"); await pg.fill("#cwName", name); await pg.click("#cwMake"); await pg.wait_for_selector("#cwLink", state="attached")
    link = await pg.evaluate("document.querySelector('#cwLink').value"); await pg.evaluate(SHUT); return link
async def join(pg, link, opened=False):
    if not opened: await ready(pg, link)
    await pg.click("#cwJoin"); await patient.until(pg, "sfcT.chat.crews.length > 0"); await pg.wait_for_timeout(800); await pg.evaluate(SHUT)
async def chat(pg, i=0):
    await pg.evaluate("i => sfcT.chat.open(sfcT.chat.crews[i].i)", i); await pg.wait_for_selector("#chList"); await pg.wait_for_timeout(500)
gid = lambda pg, i=0: pg.evaluate("i => sfcT.chat.crews[i].i", i)
posts = lambda g: sum(1 for m, u in DEV.calls if m == "POST" and u == f"/v1/crews/{g}/chat")
state = lambda pg: pg.evaluate("sfcT.share.state()")
TXT = "s => { const e = document.querySelector(s); return e && e.getClientRects().length ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }"
text = lambda pg, s="#crewCard": pg.evaluate(TXT, s)
async def picker(pg, k="s"):
    await pg.click("#chPlus"); await pg.click(f"[data-sh={k}]"); await pg.wait_for_selector("#shList")
async def tick(pg, *names):
    for n in names: await pg.click(f".shpick:has(b:text-is('{n}'))")
async def to_check(pg):   # Next, then until the people are known and Send listens
    await pg.click("#shNext"); await pg.wait_for_selector("#shSend"); await patient.until(pg, "!/Checking/.test(document.querySelector('#shPeople').textContent)"); await pg.wait_for_timeout(1200)
async def ff(pg, ms=10500):   # its 10 seconds, in steps short enough not to look like a phone that was asleep
    while ms > 0: await pg.evaluate("window.__ff(2500)"); ms -= 2500; await pg.wait_for_timeout(260)
async def gone_out(pg):   # sent, and the answer in
    await ff(pg); await patient.until(pg, "sfcT.share.state() === '' || sfcT.share.state() === 'fail'"); await pg.wait_for_timeout(300)
sealed = lambda pg: pg.evaluate("window.__sealed.map(t => JSON.parse(t))")
async def got(pg):
    await pg.evaluate("sfcT.chat.sync()"); await pg.wait_for_timeout(1300)
CARDS = """[...document.querySelectorAll('#chList li[data-c]')].map(li => ({ who: li.querySelector('.chm b').textContent, p: li.querySelector('p').textContent, rows: [...li.querySelectorAll('.shgot .shrow')].map(r => r.textContent.replace(/\\s+/g, ' ').trim()),
  fine: [...li.querySelectorAll('.shgot > .fine')].map(x => x.textContent).join(' '), btns: [...li.querySelectorAll('.shgot .btn')].map(x => x.textContent) }))"""

# ---------- A: three spots to a group ----------
async def part_a(b):
    mine = [spot(1, note="Private words about it", bot=["sand", "kelp"]), spot(2), spot(3), spot(4), RESERVE, MEXICO]
    a, c = await phone(b, "Skipper", mine), await phone(b, "Deckhand", [spot(2)])
    await ready(a); link = await make(a, "Test boat"); await join(c, link); g = await gid(a); await chat(a)
    bx = await a.evaluate("['#chPlus', '#chText', '#chGo'].map(s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.right, r.width, r.height]; })")
    check("a_plus_is_on_the_other_side_of_the_box_from_send", bx[0][1] <= bx[1][0] and bx[1][1] <= bx[2][0] and bx[0][2] >= 44 and bx[0][3] >= 44, bx)
    await a.click("#chPlus"); m = await text(a, "#chShare")
    check("a_menu_has_spots_catches_and_live_location", all(w in m for w in ("Spots", "Catches", "My location, live")), m)
    await a.click("[data-sh=s]"); await a.wait_for_selector("#shList")
    s = await a.evaluate("({ on: document.querySelectorAll('.shpick[aria-checked=true]').length, n: document.querySelectorAll('.shpick').length, next: document.querySelector('#shNext').disabled, t: document.querySelector('#crewCard').innerText })")
    check("a_nothing_is_ticked_to_begin_with", s["on"] == 0 and s["n"] == 6 and s["next"] and "None picked" in s["t"] and "Test boat" in s["t"] and "Nothing is sent from this screen" in s["t"], s)
    await a.fill("#shFind", "south"); f = await a.evaluate("[...document.querySelectorAll('.shpick b')].map(x => x.textContent)"); await tick(a, "South test"); await a.fill("#shFind", ""); await tick(a, "Reserve test", "Test spot 1", "Test spot 2"); await tick(a, "Test spot 2")
    check("a_find_and_tick_and_untick", f == ["South test"] and "3 of 6 picked" in await text(a, "#shN"), [f, await text(a, "#shN")])
    await a.evaluate("(document.querySelector('#shNext').click(), document.querySelector('#shSend') && document.querySelector('#shSend').click())"); await a.wait_for_timeout(900)
    check("a_double_tap_on_next_sends_nothing", await state(a) == "" and await a.evaluate("!!document.querySelector('#shSend')"), await state(a))
    await patient.until(a, "!/Checking/.test(document.querySelector('#shPeople').textContent)"); await patient.until(a, "/no-fishing|inside/.test(document.querySelector('#crewCard').innerText)"); await a.wait_for_timeout(600); t = await text(a)
    check("a_check_names_the_group_and_its_people", "To Test boat" in t and "1 person: Deckhand" in t, t)
    check("a_check_lists_every_spot_with_its_place", all(w in t for w in ("Reserve test", "South test", "Test spot 1", "33° 06.180", "Bottom: Sand, Kelp")) and "Test spot 2" not in t and "Private words" not in t, t)
    check("a_reserve_and_mexico_carry_their_notes", "inside Laguna Beach" in t and "Mexican waters" in t, t)
    check("a_check_says_it_cant_be_taken_back", "exact position" in t and "can’t take it back" in t and "Send 3 spots to Test boat" in t, t)
    if SHOTS: await a.screenshot(path=f"{SHOTS}/a-check.png")
    # one taken out draws the screen again: a tap in that moment was meant for what was there before
    await a.evaluate("(() => { [...document.querySelectorAll('#shBody .shrow')].find(r => r.textContent.includes('Test spot 1')).querySelector('[data-out]').click(); document.querySelector('#shSend').click(); })()"); await a.wait_for_timeout(300)
    check("a_send_ignores_taps_for_its_first_second", await state(a) == "" and "Send 2 spots" in await text(a, "#shSend"), [await state(a), await text(a, "#shSend")])
    fo = await a.evaluate("[document.activeElement.getAttribute('aria-label'), document.querySelectorAll('[data-out]').length]"); check("a_each_x_says_what_it_takes_out", fo == ["Take out Reserve test", 2], fo)
    await a.click("#shBack"); await tick(a, "Test spot 1"); await to_check(a)
    await patient.hear(a); await a.click("#shNo"); h = await patient.heard(a, "Nothing was sent"); check("a_dont_send_goes_back_with_nothing_sent", "Nothing was sent" in h and posts(g) == 0, h)
    await picker(a); check("a_picking_again_starts_empty", "None picked" in await text(a, "#shN"), await text(a, "#shN")); await tick(a, "Reserve test", "South test", "Test spot 1"); await to_check(a)
    await a.click("#shSend"); await a.wait_for_timeout(600); t = await text(a, "#chShare")
    check("a_it_counts_down_and_says_nothing_has_left", "Sending 3 spots to Test boat in" in t and "Nothing has left your phone yet" in t and "Stop, don’t send" in t and posts(g) == 0, [t, posts(g)])
    fo = await a.evaluate("(() => { const e = document.activeElement; return [e.id, (e.getAttribute('aria-describedby') || '').split(' ').map(i => (document.getElementById(i) || {}).textContent || '').join(' ')]; })()")
    check("a_a_screen_reader_lands_on_stop_and_hears_what_is_sending", fo[0] == "shStop" and "Sending 3 spots to Test boat in" in fo[1] and "Nothing has left" in fo[1], fo)
    await a.click("#chPlus"); await a.wait_for_timeout(200); check("a_no_second_one_meanwhile", not await a.evaluate("!!document.querySelector('#chShare [data-sh]')") and await state(a) == "count", await text(a, "#chShare"))
    if SHOTS: await a.screenshot(path=f"{SHOTS}/a-count.png")
    await patient.hear(a); await a.click("#shStop"); h = await patient.heard(a, "Stopped"); await ff(a, 15000)
    check("a_stop_sends_nothing", "Stopped. Nothing was sent." in h and posts(g) == 0 and not await sealed(a) and await state(a) == "", [h, posts(g)])
    await picker(a); await tick(a, "Reserve test", "South test", "Test spot 1"); await to_check(a); await a.click("#shSend")
    n = await a.evaluate("""() => new Promise(r => { const t0 = performance.now(), h = setInterval(() => { if (window.__sealed.length || performance.now() - t0 > 25000) { clearInterval(h); r((performance.now() - t0) / 1000); } }, 50); })""")
    await a.wait_for_timeout(1200); check("a_ten_real_seconds_before_anything_leaves", 9.5 <= n <= 20 and posts(g) == 1, [n, posts(g)])
    x = (await sealed(a))[0]
    check("a_only_the_spots_themselves_leave", x["a"] == {"k": "s", "l": [["South test", 32.35, -117.4, "fish"], ["Reserve test", 33.5392, -117.7935, "reef"], ["Test spot 1", 33.103, -117.902, "pin", "sand,kelp"]]} and x["x"] == "Shared 3 spots" + TAIL and set(x) == {"v", "x", "by", "a"}, x)
    me = (await a.evaluate(CARDS))[-1]; check("a_the_senders_own_card", me["who"] == "You" and me["p"] == "Shared 3 spots" and me["btns"] == ["Show on map"], me)
    # the other phone
    await chat(c); await got(c); await patient.until(c, "/inside Laguna/.test(document.querySelector('#chList').textContent)"); r = (await c.evaluate(CARDS))[-1]
    check("a_the_other_phones_card", r["who"] == "Skipper" and r["p"] == "Shared 3 spots" and len(r["rows"]) == 3 and "Mexican waters" in r["rows"][0] and "inside Laguna Beach" in r["rows"][1] and r["btns"] == ["Show on map", "Save to my spots"], r)
    if SHOTS: await c.screenshot(path=f"{SHOTS}/a-got.png")
    await c.click("[data-shmap]"); await c.wait_for_timeout(1200); mp = await c.evaluate("({ pins: [...document.querySelectorAll('.shpin')].map(x => x.textContent), t: document.querySelector('#shareIn').innerText, up: !document.querySelector('#shareIn').hidden && document.querySelector('#crewCard').hidden, marks: JSON.parse(localStorage.getItem('sfc.marks')).length })")
    check("a_show_on_map_shows_pins_and_saves_nothing", mp["up"] and len(mp["pins"]) == 3 and "3 places from Skipper" in mp["t"] and "inside Laguna Beach" in mp["t"] and "Mexican waters" in mp["t"] and mp["marks"] == 1, mp)
    if SHOTS: await c.screenshot(path=f"{SHOTS}/a-map.png")
    await c.click("#siNo"); await c.wait_for_timeout(200); check("a_closing_it_takes_the_pins_down", not await c.evaluate("document.querySelectorAll('.shpin').length"))
    await chat(c); await c.click("[data-shsave]"); await c.wait_for_timeout(500); mk = await c.evaluate("JSON.parse(localStorage.getItem('sfc.marks')).map(m => [m.name, m.lat, m.lon, m.type, m.note || ''])")
    check("a_save_adds_them_to_my_spots", len(mk) == 4 and ["Test spot 1", 33.103, -117.902, "pin", ""] in mk, mk)
    await chat(c); await c.click("[data-shsave]"); await c.wait_for_timeout(500); check("a_saving_twice_adds_none_twice", await c.evaluate("JSON.parse(localStorage.getItem('sfc.marks')).length") == 4)
    # kept, and in a backup
    await chat(c); await c.click("#chList [data-keep]"); await c.wait_for_timeout(400); await c.evaluate("document.querySelector('#chKept').open = true")
    kp = await c.evaluate("({ rows: document.querySelectorAll('#chKeptList .shgot .shrow').length, save: !!document.querySelector('#chKeptList [data-shsave]') })")
    bk = await c.evaluate("(() => { const d = JSON.parse(JSON.stringify(sfcT.chat.out())); localStorage.setItem('sfc.crewKept', '{}'); return d; })()")
    await c.evaluate("d => sfcT.chat.into(d)", bk); back = await c.evaluate("Object.values(JSON.parse(localStorage.getItem('sfc.crewKept'))).flat().map(k => [k.x, k.a && k.a.l.length])")
    check("a_kept_card_stays_whole_and_comes_back_from_a_backup", kp == {"rows": 3, "save": True} and back == [["Shared 3 spots", 3]], [kp, back])
    # what's left
    await picker(a); u = await a.evaluate("({ sent: document.querySelectorAll('.shsent').length, all: document.querySelector('#shAll').textContent })")
    check("a_sent_ones_are_marked_and_the_others_offered", u == {"sent": 3, "all": "Pick the other 3"}, u)
    await a.click("#shBack"); await a.click("#chPlus"); await a.click("[data-sh=live]"); await a.wait_for_timeout(500); lv = await text(a)
    check("a_live_location_opens_its_own_card_and_shares_nothing_yet", "location" in lv.lower() and not await a.evaluate("!!sfcT.liveShare"), lv[:300])
    check("a_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- B: many, and all ----------
async def part_b(b):
    a, c = await phone(b, "Skipper", [spot(i) for i in range(1, 13)]), await phone(b, "Deckhand")
    await ready(a); await join(c, await make(a, "Test boat")); g = await gid(a); await chat(a); await picker(a)
    check("b_all_says_how_many", await text(a, "#shAll") == "Pick all 12 spots", await text(a, "#shAll"))
    await a.click("#shAll"); await tick(a, "Test spot 1", "Test spot 2"); await to_check(a); check("b_ten_go_without_typing", not await a.evaluate("!!document.querySelector('#shType')") and not await a.evaluate("document.querySelector('#shSend').disabled"))
    await a.click("#shBack"); await tick(a, "Test spot 1"); await to_check(a); t = await text(a)
    check("b_eleven_ask_for_the_number", "This is 11 spots." in t and "To send, type 11 here" in t and await a.evaluate("document.querySelector('#shSend').disabled"), t)
    await a.click("#shBack"); await tick(a, "Test spot 2"); await to_check(a); t = await text(a)
    check("b_everything_says_so", "This is every spot you have: all 12." in t and "Send all 12 spots to Test boat" in t and "See the list of 12" in t, t)
    if SHOTS: await a.screenshot(path=f"{SHOTS}/b-all.png")
    await a.fill("#shType", "12"); await a.evaluate("document.querySelector('details.shlist').open = true"); await a.evaluate("sfcT.share.redraw()"); k = await a.evaluate("[document.querySelector('#shType').value, document.activeElement.id, document.querySelector('details.shlist').open, document.querySelector('#shSend').disabled]")
    check("b_what_was_typed_stays_when_the_reserve_map_comes_in", k == ["12", "shType", True, False], k); await a.wait_for_timeout(1200)
    r = []
    for v in ("", "1", "11", "112", "12"):
        await a.fill("#shType", v); r.append(await a.evaluate("(document.querySelector('#shSend').click(), document.querySelector('#shSend') ? document.querySelector('#shSend').disabled : null)")); await a.wait_for_timeout(150)
    check("b_only_the_right_number_sends", r[:4] == [True] * 4 and await state(a) == "count" and posts(g) == 0, [r, await state(a)])
    await a.click("#shStop"); await a.evaluate("l => { localStorage.setItem('sfc.marks', JSON.stringify(l)); }", [spot(i) for i in range(1, 5)]); await ready(a); await chat(a); await picker(a); await a.click("#shAll"); await tick(a, "Test spot 4"); await to_check(a)
    three = await a.evaluate("!!document.querySelector('#shType')"); await a.click("#shBack"); await tick(a, "Test spot 4"); await to_check(a); four = await a.evaluate("!!document.querySelector('#shType')")
    check("b_all_four_ask_too_and_three_of_them_dont", not three and four, [three, four])
    # more than a message holds
    await a.evaluate("l => { localStorage.setItem('sfc.marks', JSON.stringify(l)); }", [spot(i, name=f"Long ledge number {i}", bot=["rock", "kelp"]) for i in range(1, 61)]); await ready(a); await chat(a); await picker(a); await a.click("#shAll"); t = await text(a, "#shN")
    m = re.match(r"60 picked, (\d+) fit in one message\. Keep the first (\d+)", t); f = int(m.group(1)) if m else 0
    check("b_too_many_for_one_message_is_said_and_goes_no_further", 20 <= f < 60 and await a.evaluate("document.querySelector('#shNext').disabled"), t)
    if SHOTS: await a.screenshot(path=f"{SHOTS}/b-over.png")
    left, sent = 60, []
    while left and len(sent) < 5:
        if await a.evaluate("!!document.querySelector('#shKeep')"): await a.click("#shKeep")
        n = await a.evaluate("document.querySelectorAll('.shpick[aria-checked=true]').length"); await to_check(a)
        if await a.evaluate("!!document.querySelector('#shType')"): await a.fill("#shType", str(n))
        await a.click("#shSend"); await gone_out(a); sent.append(n); left -= n
        if left: await picker(a); check(f"b_the_other_{left}_are_offered", await text(a, "#shAll") == f"Pick the other {left}", await text(a, "#shAll")); await a.click("#shAll")
    await chat(c); await got(c); l = await c.evaluate("sfcT.chat.list().map(m => m.a ? m.a.l.map(x => x[0]) : m.x)")
    check("b_all_sixty_arrive_in_a_few_messages", sent[0] == f and sum(sent) == 60 and len({n for k in l for n in k}) == 60 and posts(g) == len(sent), [sent, posts(g), l])
    big = await a.evaluate("""(() => { const T = sfcT.share, name = 'é"魚'.repeat(20), l = Array.from({ length: 60 }, (x, i) => [name, 33.12345 + i / 1000, -117.12345, 'pin', 'sand,mud,gravel']); const n = T.fits({ k: 's', l }); return [n, T.size({ k: 's', l: l.slice(0, n) }), T.size({ k: 's', l: l.slice(0, n + 1) })]; })()""")
    check("b_the_size_counts_accents_and_quotes", big[0] >= 1 and big[1] <= 3000 < big[2], big)
    real = await a.evaluate("[...window.__sealed].map(t => { const o = JSON.parse(t); return [sfcT.share.size(o.a), Math.ceil((new TextEncoder().encode(t).length + 16) * 4 / 3)]; })")
    check("b_the_size_is_what_really_goes", real and all(x == y <= 3000 for x, y in real), real)
    check("b_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- C: catches ----------
async def part_c(b):
    a, c = await phone(b, "Skipper"), await phone(b, "Deckhand")
    log = [fish(i) for i in range(1, 5)] + [fish(5, lat=RESERVE["lat"], lon=RESERVE["lon"], species="Halibut", bait="Squid", count=1), fish(6, species="White seabass", lat=None, lon=None, count=1), fish(7, obs=1, species="Conditions only", count=0)]
    await ready(a); await put_log(a, log); await join(c, await make(a, "Test boat")); g = await gid(a); await chat(a); await picker(a, "c")
    check("c_catches_are_listed_without_conditions_only", await a.evaluate("document.querySelectorAll('.shpick').length") == 6 and "Conditions" not in await text(a), await text(a))
    await tick(a, "Halibut", "White seabass"); await to_check(a); t = await text(a); sw = await a.evaluate("[...document.querySelectorAll('#crewCard [role=switch]')].map(x => x.getAttribute('aria-checked'))")
    check("c_place_and_notes_start_off", sw == ["false", "false"] and "Secret" not in t and "33°" not in t and "They see just what’s listed here" in t, [sw, t])
    if SHOTS: await a.screenshot(path=f"{SHOTS}/c-check.png")
    await a.click("#shSend"); await gone_out(a); x = (await sealed(a))[-1]
    check("c_no_place_notes_hour_or_water_leaves", x["a"] == {"k": "c", "l": [{"s": "Halibut", "n": 1, "z": [25, "lb"], "d": "2026-12-04", "b": "Squid"}, {"s": "White seabass", "n": 1, "z": [26, "lb"], "d": "2026-12-03", "b": "Sardine"}]} and x["x"] == "Shared 2 catches" + TAIL and set(x) == {"v", "x", "by", "a"}, x)
    await chat(c); await got(c); r = (await c.evaluate(CARDS))[-1]
    check("c_the_other_phone_reads_them_and_that_the_place_isnt_shared", r["p"] == "Shared 2 catches" and "Halibut · 25 lb" in r["rows"][0] and "Dec 4" in r["rows"][0] and "Squid" in r["rows"][0] and "isn’t shared" in r["fine"] and r["btns"] == [], r)
    await picker(a, "c"); await tick(a, "Halibut", "White seabass"); await to_check(a); await a.click("[data-sw=place]"); await a.click("[data-sw=notes]"); await patient.until(a, "/inside Laguna/.test(document.querySelector('#crewCard').innerText)"); t = await text(a)
    check("c_switched_on_the_check_shows_them", "Secret words 5" in t and "inside Laguna Beach" in t and "exact position" in t, t)
    await a.wait_for_timeout(1100); await a.click("#shSend"); await gone_out(a); x = (await sealed(a))[-1]["a"]["l"]
    check("c_switched_on_they_go", x[0].get("p") == [33.5392, -117.7935] and x[0].get("o") == "Secret words 5" and "p" not in x[1], x)
    await got(c); await patient.until(c, "/inside Laguna/.test(document.querySelector('#chList').textContent)"); r = (await c.evaluate(CARDS))[-1]
    check("c_the_place_carries_its_note_on_the_other_phone", "inside Laguna Beach" in r["rows"][0] and "Secret words 5" in r["rows"][0] and "some were caught" in r["fine"] and r["btns"] == ["Show on map"], r)
    await picker(a, "c"); await tick(a, "Halibut"); await to_check(a); sw = await a.evaluate("[...document.querySelectorAll('#crewCard [role=switch]')].map(x => x.getAttribute('aria-checked'))"); check("c_next_time_both_are_off_again", sw == ["false", "false"], sw)
    # a number typed is for exactly what was on the screen: switching the place on asks for it again
    await a.click("#shBack"); await a.click("#shAll"); await tick(a, "White seabass"); await to_check(a); await a.fill("#shType", "6"); live = await a.evaluate("document.querySelector('#shSend').disabled"); await a.click("[data-sw=place]"); await a.wait_for_timeout(1200)
    k = await a.evaluate("[document.querySelector('#shType').value, document.querySelector('#shSend').disabled, document.activeElement.dataset.sw]"); check("c_switching_the_place_on_asks_for_the_number_again", not live and k == ["", True, "place"], [live, k]); await a.click("[data-sw=place]")
    # sent without the place and no answer, then with it: the first turns up, so nothing goes now, and it says which went
    await a.click("#shBack"); await a.click("#shNone"); await tick(a, "Halibut"); await to_check(a); pat = f"**/v1/crews/{g}/chat"
    async def lost(route):
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.abort("connectionreset")
    await a.route(pat + "*", lost); await a.click("#shSend"); await gone_out(a); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await a.click("[data-sw=place]"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); n0 = posts(g); await a.click("#shSend"); await a.wait_for_timeout(300)
    await a.unroute(pat + "*", lost); await patient.hear(a); await a.evaluate("sfcT.chat.sync()"); h = await patient.heard(a, "did go through"); check("c_the_first_without_the_place_went_and_it_says_so", "The first one did go through, as it was then. Nothing was sent now." in h and posts(g) == n0 and await state(a) == "", [h, posts(g) - n0])
    await picker(a, "c"); await a.click("#shAll"); await to_check(a)
    # notes can make it too big for one message
    await a.click("#shBack"); await a.click("#shBack"); await put_log(a, [fish(i, notes="long words " * 25) for i in range(20, 34)]); await picker(a, "c"); await a.fill("#shFind", "yellowtail"); await a.click("#shAll"); n = await a.evaluate("document.querySelectorAll('.shpick[aria-checked=true]').length"); await to_check(a); await a.click("[data-sw=notes]"); t = await text(a); await a.fill("#shType", str(n))
    check("c_notes_that_dont_fit_are_said_and_block_send", "One message holds" in t and "switch something off" in t and await a.evaluate("document.querySelector('#shSend').disabled"), t)
    check("c_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- D: while it counts, and when it fails ----------
async def part_d(b):
    marks = [spot(i) for i in range(1, 7)]; a, c = await phone(b, "Skipper", marks), await phone(b, "Deckhand")
    await ready(a); link = await make(a, "Test boat"); await join(c, link); g = await gid(a); await chat(a)
    async def begin(*n):
        await picker(a); await tick(a, *(n or ("Test spot 1", "Test spot 2"))); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(500); return await state(a)
    async def nothing(name, words, st="fail"):
        await ff(a, 13000); await a.wait_for_timeout(600); t = await text(a, "#chShare"); check(name, words in t and await state(a) == st and posts(g) == 0, [t, await state(a), posts(g)])
    s0 = await begin(); await DEV.offline(a.context); await a.wait_for_timeout(500); await nothing("d_no_signal_sends_nothing_and_says_so", "No signal, so your 2 spots didn’t go."); await DEV.offline(a.context, False); await ff(a, 15000)
    check("d_back_in_signal_it_doesnt_send_by_itself", s0 == "count" and posts(g) == 0 and await state(a) == "fail", [s0, posts(g)])
    await a.click("#shAgain"); await a.wait_for_selector("#shSend"); t = await text(a); check("d_send_again_goes_through_the_check_screen", "Check first" in t and "Test spot 1" in t and "Test spot 2" in t and posts(g) == 0, t); await a.click("#shNo")
    await begin(); await a.evaluate("(Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }), document.dispatchEvent(new Event('visibilitychange')), delete document.visibilityState)"); await nothing("d_in_the_background_sends_nothing", "in the background before the 10 seconds were up"); await a.click("#shForget"); check("d_forget_it_clears_the_box", await text(a, "#chShare") == "")
    await begin(); await a.evaluate("window.__ff(60000)"); await nothing("d_a_phone_that_was_asleep_sends_nothing", "in the background before the 10 seconds were up"); await a.click("#shForget")
    await begin(); await patient.hear(a); await a.click("#chBack"); h = await patient.heard(a, "Not sent"); await ff(a, 13000); check("d_leaving_the_chat_sends_nothing", "you left the chat before your 2 spots went" in h and posts(g) == 0, [h, posts(g)]); await chat(a)
    # closed while it counts: said at the next opening
    await begin(); left = await a.evaluate("localStorage.getItem('sfc.shareOut')"); await a.evaluate("t => window.addEventListener('pagehide', () => localStorage.setItem('sfc.shareOut', JSON.stringify({ w: '2 spots', at: Date.now() - 60000 })))", 0)   # (a phone that ends the app gives it no pagehide)
    await a.goto("about:blank"); await a.goto(BASE + "index.html#groups"); await a.wait_for_selector("body[data-ready='1']", timeout=60000); h = await patient.until(a, f"/didn’t go/.test({SAID}) && {SAID}", 6000); check("d_closed_while_it_counted_is_said_at_the_next_opening", left and "2 spots" in left and "Your 2 spots didn’t go: the app closed" in str(h) and posts(g) == 0, [left, h, posts(g)]); await chat(a)
    # someone new, while it counts. Their page is open before the count begins: opening it can take longer than the 10 seconds, and then the
    # share has rightly gone before anyone joined (seen on GitHub, Dec 29, 2026, and forced here)
    d = await phone(b, "Newcomer"); await ready(d, link); await begin(); await join(d, link, opened=True); await nothing("d_someone_new_stops_it", "Someone new joined since you checked"); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "/Newcomer/.test(document.querySelector('#shPeople').textContent)")
    check("d_and_the_check_screen_names_them", "2 people: Deckhand, Newcomer" in await text(a), await text(a)); await a.click("#shNo"); await bye(d)
    # a spot deleted, or moved, meanwhile (sfcT.share.marks: the app's own list)
    await begin("Test spot 6", "Test spot 5"); await a.evaluate("sfcT.share.marks.splice(sfcT.share.marks.findIndex(m => m.name === 'Test spot 6'), 1)"); await nothing("d_a_spot_deleted_meanwhile_stops_it", "Something you picked was changed or deleted"); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); t = await text(a)
    check("d_and_only_the_other_is_still_picked", "Test spot 5" in t and "Test spot 6" not in t and "Send 1 spot" in t, t); await a.click("#shNo")
    await begin(); await a.evaluate("sfcT.share.marks.find(m => m.name === 'Test spot 2').lat += .01"); await nothing("d_a_spot_moved_meanwhile_stops_it", "Something you picked was changed or deleted"); await a.click("#shForget")
    # the server fails: said, no second try by itself; then it turns out it went
    seen = []
    async def bad(route):
        if route.request.method == "POST": seen.append(1); await route.fulfill(status=503, body="{}"); return
        await route.fallback()
    pat = f"**/v1/crews/{g}/chat"; await a.route(pat, bad); await begin(); await gone_out(a); await ff(a, 20000); t = await text(a, "#chShare")
    check("d_a_failing_server_is_said_and_not_tried_again", "No answer, so your 2 spots may or may not have gone. Look in the chat" in t and len(seen) == 1, [t, len(seen)]); await a.unroute(pat, bad); await a.click("#shForget")
    async def busy(route):
        if route.request.method == "POST": await route.fulfill(status=429, body="{}"); return
        await route.fallback()
    await a.route(pat, busy); await begin(); await gone_out(a); t = await text(a, "#chShare"); check("d_a_busy_group_is_said", "The group is busy, so your 2 spots didn’t go" in t, t); await a.unroute(pat, busy); await a.click("#shForget")
    async def lost(route):   # it arrives, the answer doesn't
        if route.request.method == "POST": seen.append(2); await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.fallback()
    await a.route(pat, lost); await begin("Test spot 3", "Test spot 4", "Test spot 5"); await gone_out(a); await a.unroute(pat, lost); await patient.hear(a); await a.evaluate("sfcT.chat.sync()"); await a.wait_for_timeout(1500); n = await a.evaluate("sfcT.chat.list().filter(m => m.a && m.a.l.length === 3).length")
    check("d_one_that_went_after_all_isnt_offered_again", n == 1 and await state(a) == "" and not await a.evaluate("!!document.querySelector('#shAgain')"), [n, await state(a), await patient.flashed(a)])
    await picker(a); u = await a.evaluate("({ sent: document.querySelectorAll('.shsent').length, all: document.querySelector('#shAll').textContent })"); check("d_and_is_marked_as_sent", u["sent"] == 3 and u["all"].startswith("Pick the other"), u); await a.click("#shBack")
    # no answer, then "Check and send again" at once: the chat finds the first one while the check screen is up, or while the second counts down
    twos = "sfcT.chat.list().filter(m => m.a && m.a.l.length === 2).length"
    async def quiet(route): await route.abort("connectionreset")   # (the chat's own checks don't get through yet)
    for where in ("check", "count"):
        n0 = posts(g); await a.route(pat, lost); await begin(*(("Test spot 1", "Test spot 3") if where == "check" else ("Test spot 1", "Test spot 4"))); await gone_out(a); await a.unroute(pat, lost)
        await a.route(pat + "?*", quiet); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200)
        if where == "count": await a.click("#shSend"); await a.wait_for_timeout(500)
        st = await state(a); await a.unroute(pat + "?*", quiet); await patient.hear(a); await a.evaluate("sfcT.chat.sync()"); h = await patient.heard(a, "did go through"); await ff(a, 13000); await a.wait_for_timeout(500)
        check(f"d_no_second_one_when_the_first_turns_up_at_the_{where}", "did go through" in h and st == ("count" if where == "count" else "") and posts(g) == n0 and await state(a) == "" and await a.evaluate("document.querySelector('#crewCard').dataset.kind") == "chat", [h, st, posts(g) - n0, await a.evaluate(twos)])
    # the retry itself cut short; an hour and more with no signal; a part of it picked again; closed while it's on the way
    async def lose(*n):
        await a.route(pat, lost); await begin(*n); await gone_out(a); await a.unroute(pat, lost); await a.route(pat + "?*", quiet)
    async def found(): await a.unroute(pat + "?*", quiet); await patient.hear(a); await a.evaluate("sfcT.chat.sync()"); return await patient.heard(a, "did go through")
    async def again():
        await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); await a.click("#shSend"); await a.wait_for_timeout(400)
    await lose("Test spot 2", "Test spot 3"); await again(); n0 = posts(g); await a.evaluate("window.__ff(60000)"); await a.wait_for_timeout(500); t = await text(a, "#chShare"); h = await found(); check("d_a_retry_cut_short_says_the_first_may_have_gone_and_is_let_go_when_it_did", "The first try may have gone" in t and "did go through" in h and await state(a) == "" and posts(g) == n0, [t, h, await state(a)])
    await lose("Test spot 2", "Test spot 4"); n0 = posts(g); await a.evaluate("(() => { const d = Date.now.bind(Date); Date.now = () => d() + 61 * 60e3; })()"); h = await found(); check("d_found_after_more_than_an_hour_too", "did go through" in h and await state(a) == "" and posts(g) == n0, [h, await state(a)])
    # a message sent after it would hide it from the usual look
    await lose("Test spot 1", "Test spot 2"); n0 = posts(g); await a.fill("#chText", "Anyone there?"); await a.click("#chGo"); await a.wait_for_timeout(700); n1 = posts(g); h = await found(); check("d_a_message_sent_after_it_doesnt_hide_it", n1 == n0 + 1 and "did go through" in h and await state(a) == "" and posts(g) == n1, [h, await state(a), n0, n1])
    # one of the two tried again, and that has no signal: the box goes when the first turns up; two of which one went: what's left
    for nm, more in (("whole", ()), ("part", ("Test spot 5",))):
        await lose("Test spot 1", "Test spot 2"); await a.click("#shForget"); await picker(a); await tick(a, "Test spot 1", *more); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(300); await a.evaluate("window.__ff(60000)"); await a.wait_for_timeout(500); st, t0 = await state(a), await text(a, "#chShare"); await found(); t = await text(a, "#chShare")
        check(f"d_a_box_with_the_{nm}_of_it_doesnt_offer_it_again", st == "fail" and "The first try may have gone" in t0 and (t == "" if nm == "whole" else "Some of these did go the first time" in t), [st, t0, t])
    await a.click("#shAgain"); await a.wait_for_selector("#shSend"); t = await text(a); check("d_only_the_other_is_picked", "Test spot 5" in t and "Test spot 1" not in t, t); await a.click("#shNo")
    await lose("Test spot 3", "Test spot 4"); await a.click("#shForget"); await picker(a); await tick(a, "Test spot 3", "Test spot 1"); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(400); n0 = posts(g); await found(); await a.wait_for_timeout(300); t = await text(a, "#chShare"); check("d_one_of_them_picked_again_stops_when_the_first_turns_up", "Some of these did go the first time" in t and posts(g) == n0, t)
    await a.click("#shAgain"); await a.wait_for_selector("#shSend"); t = await text(a); check("d_and_only_whats_left_is_picked", "Test spot 1" in t and "Test spot 3" not in t, t); await a.click("#shNo")
    async def hang(route):
        if route.request.method == "POST": seen.append(3); return   # never answered
        await route.fallback()
    await a.route(pat, hang); k0 = seen.count(3); await begin(); await ff(a, 11000); await patient.until(a, "sfcT.share.state() === 'post'"); await a.wait_for_timeout(400); at = await a.evaluate("localStorage.getItem('sfc.shareOut')"); await a.evaluate("window.addEventListener('pagehide', () => { const s = JSON.parse(localStorage.getItem('sfc.shareOut')); s.at -= 60000; localStorage.setItem('sfc.shareOut', JSON.stringify(s)); })")
    await ready(a); await a.unroute(pat, hang); h = await patient.until(a, f"/on the way/.test({SAID}) && {SAID}", 6000); check("d_closed_while_it_was_on_the_way_is_said", "2 spots were on the way, and may or may not have gone" in str(h) and '"post":1' in str(at), [h, at]); await chat(a)
    # closed the usual way while it counts (the app is told): said at the next opening, once
    await begin(); await ready(a); h = await patient.until(a, f"/didn’t go/.test({SAID}) && {SAID}", 6000); await ready(a); await a.wait_for_timeout(2000); h2 = await a.evaluate(SAID)
    check("d_closed_the_usual_way_is_said_once", "Your 2 spots didn’t go: the app closed" in str(h) and "didn’t go" not in h2, [h, h2]); await chat(a)
    # removed from the group while it counts
    n0 = posts(g); await begin()
    async def out(route): await route.fulfill(status=401, body='{"error":"no"}')
    await a.route(f"**/v1/crews/{g}/**", out); await ff(a, 13000); await a.wait_for_timeout(900); n1 = posts(g); t = await text(a, "#chShare"); check("d_removed_from_the_group_sends_nothing_and_says_so", n1 == n0 and await state(a) == "fail" and "Not sent: your 2 spots" in t and not await a.evaluate("!!document.querySelector('#shAgain')"), [n0, n1, t])
    await chat(a); await a.click("#chPlus"); await a.wait_for_timeout(300); t = await text(a, "#chShare"); check("d_and_then_nothing_can_be_picked_there", "nothing can be shared here" in t and not await a.evaluate("!!document.querySelector('[data-sh]')"), t); await a.unroute(f"**/v1/crews/{g}/**", out)
    check("d_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)
    # a group whose people can't be read: nothing can be sent
    a = await phone(b, "Skipper", marks); await ready(a); await make(a, "Alone"); g = await gid(a); await chat(a)
    async def nope(route): await route.abort("connectionreset")
    await a.route(f"**/v1/crews/{g}/members", nope); await picker(a); await tick(a, "Test spot 1"); await a.click("#shNext"); await patient.until(a, "/Couldn’t check/.test(document.querySelector('#crewCard').textContent)"); await a.wait_for_timeout(1200); dis = await a.evaluate("document.querySelector('#shSend').disabled")
    await a.unroute(f"**/v1/crews/{g}/members", nope); await a.click("#shWho"); await patient.until(a, "/Nobody else/.test(document.querySelector('#shPeople').textContent)"); check("d_unknown_people_block_send_until_theyre_known", dis and not await a.evaluate("document.querySelector('#shSend').disabled"), [dis, await text(a, "#shPeople")]); await bye(a)

# ---------- E: a friend ----------
async def part_e(b):
    a, c = await phone(b, "Skipper", [spot(1), spot(2)]), await phone(b, "Deckhand", [spot(1)]); await a.add_init_script("navigator.share = async o => { (window.__shared = window.__shared || []).push(o); }; navigator.canShare = () => true;"); await ready(a)
    await a.click("#hgrpAddFriend"); await a.click("#frMake"); await a.wait_for_timeout(1500); link = await a.evaluate("((window.__shared || []).slice(-1)[0] || {}).url || ((window.__shared || []).slice(-1)[0] || {}).text || ''"); link = re.search(r"https?://\S*#friend=[\w-]+", link).group(0)
    await ready(c, link); await c.click("#frAccept, #crewCard .btn:text-is('Accept')"); await c.wait_for_timeout(1500); await c.evaluate(SHUT); await a.evaluate("sfcT.crew.poll()"); await a.wait_for_timeout(1500); g = await gid(a)
    await chat(a); await a.click("#chPlus"); await a.wait_for_timeout(300); t = await text(a, "#chShare")
    check("e_an_unconfirmed_friend_gets_nothing", "Tap Keep on Deckhand" in t and not await a.evaluate("!!document.querySelector('[data-sh]')"), t)
    await a.evaluate(SHUT); await a.click("#friendList button:text-is('Keep')"); await a.wait_for_timeout(500); await chat(a); await picker(a); await tick(a, "Test spot 1"); await to_check(a); t = await text(a)
    check("e_a_friends_check_screen", "To Deckhand" in t and "Just the two of you" in t and "Send 1 spot to Deckhand" in t and "joins this group" not in t, t); await a.click("#shSend"); await gone_out(a)
    await chat(c); await got(c); r = (await c.evaluate(CARDS))[-1]; check("e_the_friend_gets_it", posts(g) == 1 and r["p"] == "Shared 1 spot" and len(r["rows"]) == 1, r)
    # the friendship ends while one counts down
    # The 10 seconds run on the real clock too: everything slow comes before them, and the server has the end before they're over.
    over = lambda: any(m == "DELETE" and u == f"/v1/crews/{g}/members/me" for m, u in DEV.calls)
    await picker(a); await tick(a, "Test spot 2"); await to_check(a); await c.click("#chBack"); await c.click("#frRemove"); await c.wait_for_timeout(200)
    await a.click("#shSend"); await a.wait_for_timeout(300); await c.click("#frRemove")
    for _ in range(80):
        if over(): break
        await c.wait_for_timeout(100)
    check("e_the_server_has_the_end", over()); await c.wait_for_timeout(300); await ff(a, 13000); await a.wait_for_timeout(1200); await chat(a)
    t = await text(a, "#chShare"); check("e_and_its_said", "Not sent: your 1 spot." in t, t)
    check("e_once_its_over_nothing_goes_and_there_is_no_plus", posts(g) == 1 and not await a.evaluate("!!document.querySelector('#chPlus')"), [posts(g), await text(a)])
    check("e_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- F: older versions, and what a changed app could send ----------
async def part_f(b):
    a, c = await phone(b, "Skipper", [spot(1), spot(2)]), await phone(b, "Deckhand", patch=OFF)
    await ready(a); link = await make(a, "Test boat"); await join(c, link); await chat(a); await picker(a); await tick(a, "Test spot 1", "Test spot 2"); await to_check(a); await a.click("#shSend"); await gone_out(a)
    await chat(c); await got(c); r = (await c.evaluate(CARDS))[-1]; pl = await c.evaluate("!!document.querySelector('#chPlus')")
    check("f_without_it_the_words_say_to_update_and_the_chat_works", r["p"] == "Shared 2 spots" + TAIL and not r["rows"] and not pl, [r, pl])
    await c.fill("#chText", "Which one first?"); await c.click("#chGo"); await c.wait_for_timeout(900); await got(a); check("f_and_they_can_still_write_back", (await a.evaluate(CARDS))[-1]["p"] == "Which one first?")
    n = await phone(b, store=await c.context.storage_state()); await ready(n); await chat(n); await got(n); r = await n.evaluate(CARDS); check("f_after_the_update_the_card_is_there", any(len(x["rows"]) == 2 for x in r) and len(r) == 2, r); await bye(n)
    kc = await phone(b, "Kept", patch=OFF); await join(kc, link); await chat(kc); await got(kc); await kc.click("#chList li:first-child [data-keep]"); await kc.wait_for_timeout(300); n = await phone(b, store=await kc.context.storage_state()); await ready(n); await chat(n); await got(n); kk = await n.evaluate("Object.values(JSON.parse(localStorage.getItem('sfc.crewKept'))).flat().map(k => [k.x, k.a ? k.a.l.length : 0])")
    check("f_a_copy_kept_on_the_older_version_becomes_a_card_too", kk == [["Shared 2 spots", 2]], kk); await bye(kc); await bye(n)
    H = "<img src=x onerror=window.__hit=1>"; S = lambda *x: {"k": "s", "l": list(x)}
    forged = {
        "html": ({"x": H, "a": S([H, 33.1, -117.9, "pin", H])}, "Shared 1 spot"), "another_story": ({"x": "Shared 1 spot", "a": S(*[[f"s{i}", 33.1, -117.9, "pin"] for i in range(9)])}, "Shared 9 spots"),
        "odd_keys": ({"x": "words", "a": S(["n", 33.1, -117.9, "__proto__", "constructor,toString"], ["m", 33.1, -117.9, "constructor"])}, "Shared 2 spots"),
        "far_and_broken": ({"x": "words only", "a": S(["n", 91, 0, "pin"], ["n", "33", -117, "pin"], ["n", None, None], 7, None, ["n", 0, 0, "pin"])}, "words only"),
        "wrong_shape": ({"x": "words 2", "a": {"k": "s", "l": "abc"}}, "words 2"), "wrong_kind": ({"x": "words 3", "a": {"k": "constructor", "l": [[1]]}}, "words 3"), "text": ({"x": "words 4", "a": "s"}, "words 4"), "no_words": ({"a": S(["n", 33.1, -117.9, "pin"])}, "words 4"),
        "turned_text": ({"x": "w", "a": S(["a\u202eb\nc\u2066", 33.1, -117.9, "pin"])}, "Shared 1 spot"),
        "catch": ({"x": "w", "a": {"k": "c", "l": [{"s": H, "n": "9", "z": [1e9, "lb"], "d": "2026-99-99", "b": {"x": 1}, "o": 5, "p": [33.1, "x"]}, {"n": 2}, {"s": "Bonito", "n": 1e9, "z": [5, "<b>"], "d": "tomorrow"}]}}, "Shared 2 catches"),
        "with_invite": ({"x": "w5", "g": {"i": "bad"}, "a": S(["n", 33.1, -117.9, "pin"])}, "Shared 1 spot")}
    n = await phone(b, store=await c.context.storage_state()); await ready(n); await chat(n)
    for k, (m, want) in forged.items():
        await a.evaluate("m => { window.__forge = m; }", {"v": 1, "by": "Skipper", "x": "", **m} if k != "no_words" else {"v": 1, "by": "Skipper", **m}); await a.fill("#chText", f"send {k}"); await a.click("#chGo"); await a.wait_for_timeout(500); await got(n); r = (await n.evaluate(CARDS))[-1]
        ok = r["p"] == want and await n.evaluate("sfcT.chat.list().slice(-1)[0].x") == want and "\u202e" not in "".join(r["rows"]) and "°" not in "".join(r["rows"] if k == "catch" else []); check(f"f_forged_{k}", ok, [want, r])
        if k in ("another_story", "odd_keys"): await n.click("#chList li:last-child [data-shmap]"); await n.wait_for_timeout(500); await n.evaluate("document.querySelector('#siNo').click()"); await chat(n)
    check("f_nothing_in_a_message_runs", not await n.evaluate("window.__hit || document.querySelectorAll('#crewCard img[src=x]').length"))
    cl = await n.evaluate("(() => { const c = sfcT.share.clean, big = c({ k: 's', l: Array.from({ length: 5000 }, () => ['n'.repeat(500), 33.1, -117.9, 'pin']) }); return [c(null), c({}), c({ k: 's', l: [] }), big.l.length, big.l[0][0].length]; })()"); check("f_a_huge_one_is_cut", cl == [None, None, None, 300, 60], cl)
    tw = await n.evaluate("""(() => { const c = sfcT.share.clean, bits = [' ', 'a', '\\n', '\\u200b', '\\u202e', 'é', '🐟', '\\u200d', '\\ufeff', '  ', '\\ud83d']; let x = 7; const rnd = n => (x = (x * 48271) % 2147483647) % n, str = n => Array.from({ length: rnd(n) }, () => bits[rnd(bits.length)]).join('');
      const bad = []; for (let i = 0; i < 3000; i++) { const a = i % 2 ? { k: 's', l: [[str(90), 33.1, -117.9, 'pin', 'sand']] } : { k: 'c', l: [{ s: 'x' + str(60), b: str(90), o: str(700), n: 2.4, d: '2026-02-31' }] }; const one = c(a), two = c(JSON.parse(JSON.stringify(one))); if (JSON.stringify(one) !== JSON.stringify(two) || (one && one.l[0].d)) bad.push([a, one, two]); }
      return [bad.length, bad[0] || 0, c({ k: 's', l: [['\\u200b\\u200d\\u200e', 33.1, -117.9, 'pin']] }).l[0][0]]; })()"""); check("f_checked_twice_is_the_same_so_what_was_sent_is_known_again", tw[0] == 0 and tw[2] == "Spot", tw)
    # someone who calls themself "you", many spots with a noted one past the eighth, and no reserve map
    you = await phone(b, "you", [spot(i) for i in range(1, 10)] + [MEXICO, RESERVE][::-1]); await join(you, link); await chat(you); await you.evaluate("m => { window.__forge = m; }", {"v": 1, "by": "you", "x": "w", "a": S(*[[f"s{i}", 33.1 + i / 100, -117.9, "pin"] for i in range(9)], ["South", 32.35, -117.4, "pin"], ["Shore", 33.5392, -117.7935, "pin"])}); await you.fill("#chText", "hi"); await you.click("#chGo"); await you.wait_for_timeout(700)
    z = await phone(b, "Other"); hold = {"on": True}
    async def nomap(route):
        if hold["on"]: await route.abort("connectionreset")
        else: await route.fallback()
    await z.route("**/mpa.json*", nomap); await join(z, link); await chat(z); await got(z); r = (await z.evaluate(CARDS))[-1]; mo = await z.evaluate("document.querySelector('#chList li:last-child [data-shmore]').textContent")
    check("f_no_reserve_map_is_said_and_the_rest_wait_for_a_tap", "aren’t checked against the no-fishing areas" in r["fine"] and len(r["rows"]) == 6 and mo == "Show 5 more", [r, mo])
    await z.click("#chList li:last-child [data-shmore]"); await z.wait_for_timeout(200); await got(z); r = (await z.evaluate(CARDS))[-1]; check("f_opened_it_stays_open", len(r["rows"]) == 11 and "Mexican waters" in r["rows"][9], r)
    await z.click("#chList li:last-child [data-shmap]"); await z.wait_for_timeout(600); m1 = await z.evaluate("[document.querySelector('#siTitle').textContent, document.querySelector('#siAdd').hidden, document.querySelector('#siList').textContent]"); hold["on"] = False
    check("f_someone_called_you_isnt_you", m1[0] == "11 places from you" and not m1[1], m1); check("f_the_map_card_says_it_isnt_checked", "these spots aren’t checked against the reserves" in m1[2] and "…and 3 more (1 in a protected area or Mexican waters)" in m1[2], m1)
    await z.evaluate("document.querySelector('#siNo').click()"); await chat(z); await z.click("#chList li:last-child [data-shmap]"); await patient.until(z, "/inside Laguna/.test(document.querySelector('#siList').textContent)"); m2 = await z.evaluate("document.querySelector('#siList').textContent"); check("f_and_is_drawn_again_once_it_is", "aren’t checked" not in m2 and "…and 3 more (2 in a protected area or Mexican waters)" in m2, m2)
    check("f_no_errors_there", not you.errs and not z.errs, [you.errs, z.errs]); await bye(you); await bye(z)
    # two groups with one name; and the module broken: the chat as before
    t2 = await phone(b, "Skipper", [spot(1)]); await ready(t2); await make(t2, "Twin"); await make(t2, "Twin"); await chat(t2); await picker(t2); w1 = await text(t2, ".shlead"); await tick(t2, "Test spot 1"); await to_check(t2); w2 = await text(t2, "#shSend"); check("f_two_groups_with_one_name_say_which", "made Dec" in w1 and "made Dec" in w2, [w1, w2]); await bye(t2)
    br = await phone(b, "Skipper", [spot(1)]); 
    async def boom(route): r = await route.fetch(); await route.fulfill(response=r, body=await r.text() + "\n;window.sfcChatShareStart = () => { throw new Error('made to fail'); };")
    await br.route("**/friends.js", boom); await ready(br); await make(br, "Test boat"); await chat(br); await br.fill("#chText", "still works"); await br.click("#chGo"); await br.wait_for_timeout(700); check("f_a_mistake_in_it_leaves_the_chat_working", (await br.evaluate(CARDS))[-1]["p"] == "still works" and not await br.evaluate("!!document.querySelector('#chPlus')"), await text(br)); await bye(br)
    check("f_no_errors", not a.errs and not c.errs and not n.errs, [a.errs, c.errs, n.errs])
    src = await (await a.context.request.get(BASE + "sw.js")).text(); check("f_a_notification_leaves_out_the_line_for_older_versions", re.search(r"\.a\s*&&.{0,80}Not showing", src) is not None, src[-300:])
    pv = await (await a.context.request.get(BASE + "privacy.html")).text(); check("f_the_privacy_page_says_what_goes", "spots or catches" in pv and "your notes on it are not sent" in pv and "only if you switch them on for that message" in pv)
    for p in (a, c, n): await bye(p)

# ---------- G: the looks ----------
FIT = """(() => { const p = document.querySelector('#crewCard'), out = [], vis = e => e.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true });
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(['sideways', document.documentElement.scrollWidth]);
  const cr = p.getBoundingClientRect(), ctl = [...p.querySelectorAll('button, input, summary, [role=checkbox], [role=switch]')].filter(vis);
  for (const e of [...p.querySelectorAll('[class^=sh], [class*=" sh"], [id^=sh], [id^=sh] *, .shgot *, #chPlus')].filter(vis)) { const r = e.getBoundingClientRect(); if (r.width && (r.right > cr.right + 1 || r.left < cr.left - 1)) out.push(['past the card', e.id || e.className || e.tagName, Math.round(r.left), Math.round(r.right)]); if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflowX === 'hidden') out.push(['cut off', e.id || e.className, e.scrollWidth, e.clientWidth]); }
  for (const e of ctl.filter(e => e.closest('#chShare, #shBody, #shList, .shfoot, .shgot') || /^(sh|chPlus)/.test(e.id))) { const r = e.getBoundingClientRect(); if (r.width < 44 || r.height < 44) out.push(['small', e.id || e.className || e.tagName, Math.round(r.width), Math.round(r.height)]);
    if (!((e.getAttribute('aria-label') || e.innerText || e.placeholder || (e.labels && e.labels[0] && e.labels[0].innerText) || '').trim())) out.push(['no name', e.id || e.className]); }
  for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) { if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i]) || !ctl[i].closest('.lf-head') !== !ctl[j].closest('.lf-head')) continue; const a = ctl[i].getBoundingClientRect(), b = ctl[j].getBoundingClientRect(); if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1 && !ctl[i].closest('.chsend') !== !!ctl[j].closest('.chsend')) out.push(['overlap', ctl[i].id || ctl[i].className, ctl[j].id || ctl[j].className]); }
  const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; }, al = c => { const m = c.match(/[\\d.]+/g); return m.length > 3 ? +m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (al(c) > .5) return c; } return 'rgb(255, 255, 255)'; };
  for (const e of [...p.querySelectorAll('.shgot *, #chShare *, #shBody *, #shList *, .shfoot *, .shlead, #chPlus, [id^=sh]')].filter(e => vis(e) && !e.disabled && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()))) { const a = lum(getComputedStyle(e).color), b = lum(bg(e)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05); if (r < 4.5) out.push(['faint', e.id || e.className || e.tagName, e.textContent.trim().slice(0, 24), r.toFixed(2)]); }
  return out; })()"""
RED = "document.querySelector('#crewCard').closest('#hgrp') && /sdnv/.test(getComputedStyle(document.querySelector('#crewCard')).filter + getComputedStyle(document.querySelector('#hgrp')).filter) ? [] : [['not under the red filter']]"   # Night vision: the whole card is drawn through it
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
async def part_g(b):
    marks = [spot(i, name="Second ledge past the long kelp line " + str(i), bot=["rock", "kelp"]) for i in range(1, 11)] + [RESERVE, MEXICO]
    async def one(look, w):
        tag = f"{look}_{w}"; a = await phone(b, "Skipper", marks, w=w, h=844 if w == 390 else 568, look=LOOKS[look]); await ready(a); await a.evaluate("l => document.querySelector(`[data-sd-pick=${l}]`).click()", look); await a.wait_for_timeout(300); check(f"g_{tag}_is_the_look", await a.evaluate("document.documentElement.dataset.sd") == look, await a.evaluate("document.documentElement.dataset.sd")); await put_log(a, [fish(i) for i in range(1, 4)]); await make(a, "Saturday crew with a long name"); await chat(a); bad = {}
        async def see(name, sel=None):
            await a.wait_for_timeout(250)
            await still_boxes(a, "#crewCard", sel or (".shgot" if name == "card" else "#shBody"))
            r = await a.evaluate(FIT); r += (await a.evaluate(RED) if look == "nv" else [])
            if sel: v = await a.evaluate("s => { const e = document.querySelector(s), r = e.getBoundingClientRect(), x = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return e.contains(x) || (x && x.closest(s)) ? 1 : [r.top, r.bottom, innerHeight, x && (x.id || x.className)]; }", sel); r += [] if v == 1 else [["not in reach", sel, v]]
            if name == "pick": r += await a.evaluate("(() => { const f = document.querySelector('.shfoot').getBoundingClientRect(), y = Math.round(f.bottom) + 3, b = document.querySelector('#hbar').getBoundingClientRect().top; const x = y < b ? document.elementFromPoint(40, y) : null; return x && x.closest('.shlist') ? [['the list shows under Next', y, b]] : []; })()")
            if r: bad[name] = r[:6]
            if SHOTS: await a.screenshot(path=f"{SHOTS}/g-{tag}-{name}.png")
        await a.click("#chPlus"); await see("menu", "[data-sh=live]"); await a.click("[data-sh=s]"); await a.wait_for_selector("#shList"); await a.click("#shAll"); await see("pick", "#shNext"); await a.click("#shList [data-i]"); await tick(a, "South test"); await tick(a, "South test"); await to_check(a); await patient.until(a, "sfcT.share.pack()"); await see("many")
        await a.click("#shBack"); await a.click("#shNone"); await tick(a, "South test", "Reserve test"); await to_check(a); await patient.until(a, "/inside/.test(document.querySelector('#crewCard').innerText)"); await see("check"); await a.wait_for_timeout(1100); await a.click("#shSend"); await see("count", "#shStop"); await gone_out(a); await a.wait_for_timeout(300); await see("card")
        await picker(a, "c"); await a.click("#shAll"); await to_check(a); await see("catches"); await a.click("#shNo"); await picker(a); await tick(a, "South test"); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(300); await DEV.offline(a.context); await a.wait_for_timeout(600); await see("failed", "#shAgain"); check(f"g_{tag}", not bad and not a.errs, [bad, a.errs]); await bye(a)
    jobs = [(l, w) for l in LOOKS for w in (390, 320)]
    for i in range(0, len(jobs), 2): await asyncio.gather(*[one(*j) for j in jobs[i:i + 2]])

# ---------- H: a share and typed words in one chat don't disturb each other ----------
async def part_h(b):
    a, c = await phone(b, "Skipper", [spot(1), spot(2), spot(3)]), await phone(b, "Deckhand")
    await ready(a); link = await make(a, "Test boat"); await join(c, link); g = await gid(a); await chat(a); pat = f"**/v1/crews/{g}/chat"; box = "document.querySelector('#chText').value"
    async def begin(*n): await picker(a); await tick(a, *n); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(500)
    await a.fill("#chText", "meet at the"); await begin("Test spot 1"); v = await a.evaluate(box); await gone_out(a); w = await a.evaluate(box)
    check("h_words_half_typed_stay_through_a_share", v == w == "meet at the" and posts(g) == 1 and await state(a) == "", [v, w, posts(g)])
    # it arrives and no answer ever comes: after 20 seconds (here 1.5) the app lets go and says so, and the next look finds it
    sent = []
    async def hang(route):
        if route.request.method == "POST": sent.append(1); await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); return   # (posts doesn't count one passed on from here)
        await route.fallback()
    await a.evaluate("() => { const t = window.setTimeout; window.__st = t; window.setTimeout = (f, ms, ...r) => t(f, ms === 20000 ? 1500 : ms, ...r); }")
    await a.route(pat, hang); await begin("Test spot 2"); await gone_out(a); st, t = await state(a), await text(a, "#chShare"); await a.evaluate("() => { window.setTimeout = window.__st; }"); await a.unroute(pat, hang)
    check("h_no_answer_in_20_seconds_lets_go_and_says_so", st == "fail" and "may or may not have gone" in t and len(sent) == 1, [st, t, len(sent)])
    await a.evaluate("sfcT.chat.sync()"); await patient.until(a, "sfcT.share.state() === ''"); said = await a.evaluate(SAID); n = await a.evaluate("sfcT.chat.list().filter(m => m.a).length"); w = await a.evaluate(box)
    check("h_then_its_found_once_and_the_words_are_untouched", "did go through" in said and "That message did go through" not in said and n == 2 and posts(g) == 1 and len(sent) == 1 and w == "meet at the", [said, n, posts(g), w])
    # words on their way when a share goes out: each gets there once, and only the words leave the box
    let = asyncio.Event()
    async def slow(route):
        if route.request.method == "POST" and not let.is_set(): await let.wait()
        await route.fallback()
    await a.fill("#chText", "meet at the bank"); await a.route(pat, slow); await a.click("#chGo"); await a.wait_for_timeout(300); u = await a.evaluate("document.querySelector('#chGo').textContent"); await begin("Test spot 3"); await a.wait_for_timeout(300); mid = [await a.evaluate(box), await a.evaluate("document.querySelector('#chGo').textContent"), await state(a)]
    let.set(); await patient.until(a, "document.querySelector('#chText').value === ''"); await gone_out(a); await a.unroute(pat, slow); await got(c); await chat(c); await got(c); l = await c.evaluate("sfcT.chat.list().map(m => m.x)")
    check("h_words_and_a_share_at_once_both_go_once", u == "Sending…" and mid == ["meet at the bank", "Sending…", "count"] and posts(g) == 3 and l.count("meet at the bank") == 1 and sum(x.startswith("Shared") for x in l) == 3 and await a.evaluate(box) == "", [u, mid, posts(g), l])
    check("h_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- I: a lost answer, and the last look ----------
async def pair(b, marks):
    a, c = await phone(b, "Skipper", marks), await phone(b, "Deckhand"); await ready(a); link = await make(a, "Test boat"); await join(c, link); g = await gid(a); await chat(a); return a, c, g, f"**/v1/crews/{g}/chat"
async def held(c):   # what the group really holds, read by the other phone
    await chat(c); await got(c); return await c.evaluate("sfcT.chat.list().filter(m => m.a).map(m => m.a.l.map(x => x[0] === 'Yellowtail' ? 1 : x[0] || x.s))")
HIDE = "(Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }), document.dispatchEvent(new Event('visibilitychange')))"
async def part_i(b):
    a, c, g, pat = await pair(b, [spot(i) for i in range(1, 7)]); mem = f"**/v1/crews/{g}/members"
    async def lost(route):   # it arrives, the answer doesn't
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.fallback()
    async def dead(route):   # it doesn't even arrive
        if route.request.method == "POST": await route.abort("connectionreset"); return
        await route.fallback()
    async def quiet(route): await route.abort("connectionreset")
    async def begin(*n): await picker(a); await tick(a, *n); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(400)
    async def lose(*n): await a.route(pat, lost); await begin(*n); await gone_out(a); await a.unroute(pat, lost)
    # closed after a lost answer: found and said at the next opening, and marked
    await lose("Test spot 1", "Test spot 2"); await ready(a); h = await patient.until(a, f"/did go through/.test({SAID}) && {SAID}", 8000); await chat(a); await picker(a); n = await a.evaluate("document.querySelectorAll('.shsent').length"); await a.click("#shBack")
    check("i_closed_after_a_lost_answer_its_found_said_and_marked", "Your 2 spots did go through" in str(h) and n == 2 and await a.evaluate("localStorage.getItem('sfc.shareTries')") in (None, "null"), [h, n])
    # closed, and the chat can't be read until the last look: the same again doesn't go twice, by the app's own look (nothing here asks for one)
    await lose("Test spot 3", "Test spot 4"); await a.route(pat + "?*", quiet); await ready(a); await chat(a); await begin("Test spot 3", "Test spot 4"); n0 = posts(g); await a.unroute(pat + "?*", quiet); await gone_out(a); await a.wait_for_timeout(600); l = await held(c)
    check("i_the_same_again_after_closing_doesnt_go_twice", l == [["Test spot 2", "Test spot 1"], ["Test spot 4", "Test spot 3"]] and posts(g) == n0 and "did go through" in await a.evaluate(SAID), [l, posts(g) - n0, await a.evaluate(SAID)])
    # and without closing: the retry reads the chat by itself first
    await lose("Test spot 5"); await a.route(pat + "?*", quiet); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); await a.click("#shSend"); await a.wait_for_timeout(300); n0, st = posts(g), await state(a); await a.unroute(pat + "?*", quiet); await gone_out(a); await a.wait_for_timeout(500); l = await held(c)
    check("i_a_retry_reads_the_chat_first", st in ("count", "") and len(l) == 3 and posts(g) == n0, [st, l, posts(g) - n0])
    # closed while it's on its way, and it got there; more than an hour on, one of the two again
    async def hang(route):
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); return
        await route.fallback()
    await a.route(pat, hang); await begin("Test spot 6", "Test spot 1"); await ff(a); await patient.until(a, "sfcT.share.state() === 'post'"); await a.wait_for_timeout(700); await a.route(pat + "?*", quiet); await a.context.add_init_script("(() => { const d = Date.now.bind(Date); Date.now = () => d() + 61 * 60e3; })()"); await ready(a); await a.unroute(pat, hang); await chat(a)
    await begin("Test spot 6"); n0 = posts(g); await a.unroute(pat + "?*", quiet); await gone_out(a); await a.wait_for_timeout(500); l = await held(c); check("i_closed_on_its_way_and_a_part_again_an_hour_later_doesnt_go_twice", len(l) == 4 and posts(g) == n0 and "did go through" in await a.evaluate(SAID), [l, posts(g) - n0, await a.evaluate(SAID)])
    # the same ones on purpose a second time, and that one never arrives: the first isn't taken for it
    await a.route(pat, dead); await begin("Test spot 5"); await gone_out(a); await a.unroute(pat, dead); await a.evaluate("sfcT.chat.sync()"); await a.wait_for_timeout(900); st, t = await state(a), await text(a, "#chShare")
    check("i_an_earlier_one_isnt_taken_for_the_lost_one", st == "fail" and "may or may not have gone" in t, [st, t])
    # tried again 6 minutes later: left, or the app hidden, while the chat is read once more: nothing goes
    async def slow(route): await asyncio.sleep(3); await route.fallback()
    for how in ("left", "hidden"):
        await a.evaluate("(() => { const d = Date.now.bind(Date); Date.now = () => d() + 6 * 60e3; })()"); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); await a.click("#shSend"); await a.wait_for_timeout(300)
        n0 = posts(g); await a.route(pat + "?*", slow); await ff(a); await a.wait_for_timeout(300); yet = await text(a, "#chShare")
        if how == "left": await a.click("#chBack")
        else: await a.evaluate(HIDE)
        await a.wait_for_timeout(5000); await a.unroute(pat + "?*", slow); await a.evaluate("delete document.visibilityState"); await chat(a); sd = await a.evaluate(SAID) + await text(a, "#chShare")
        check(f"i_{how}_during_the_last_look_of_a_retry_sends_nothing", "Nothing has left your phone yet" in yet and posts(g) == n0 and ("you left the chat" if how == "left" else "didn’t go: the app was closed or in the background") in sd, [yet, posts(g) - n0, sd])
        if how == "left": await a.route(pat, dead); await begin("Test spot 5"); await gone_out(a); await a.unroute(pat, dead)
    await a.click("#shForget")
    # a retry that goes reads the chat once, before its last check, and not again on the way out
    await a.route(pat, dead); await begin("Test spot 4"); await gone_out(a); await a.unroute(pat, dead); await a.evaluate("(() => { const d = Date.now.bind(Date); Date.now = () => d() + 6 * 60e3; })()"); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); await a.click("#shSend"); await a.wait_for_timeout(300); order = []
    async def noted(route): order.append(route.request.url.split("/")[-1].split("?")[0] if route.request.method == "GET" else "sent"); await route.fallback()
    await a.route(f"**/v1/crews/{g}/**", noted); await gone_out(a); await a.unroute(f"**/v1/crews/{g}/**", noted); k = order[:order.index("sent")] if "sent" in order else []
    check("i_a_retry_that_goes_has_its_last_check_last", "chat" in k and "members" in k and "chat" not in k[k.index("members"):], order)
    # left during the last look and back before it's in
    n0 = posts(g); await begin("Test spot 2"); await a.route(mem, slow); await ff(a); await patient.until(a, "sfcT.share.state() === 'look'"); await a.click("#chBack"); await a.wait_for_timeout(500); await chat(a); await a.wait_for_timeout(4500); await a.unroute(mem, slow)
    check("i_left_and_back_during_the_last_look_sends_nothing", posts(g) == n0 and await state(a) == "" and "you left the chat" in await a.evaluate(SAID), [posts(g) - n0, await state(a)])
    # hidden in the very last moment, once its own check is over and before it leaves
    await begin("Test spot 2"); await a.evaluate("h => { const e = SubtleCrypto.prototype.encrypt; SubtleCrypto.prototype.encrypt = function (...x) { SubtleCrypto.prototype.encrypt = e; Object.defineProperty(document, 'visibilityState', { value: 'hidden', configurable: true }); return e.apply(this, x); }; }", 0); await gone_out(a); await a.evaluate("delete document.visibilityState"); t = await text(a, "#chShare")
    check("i_hidden_in_the_last_moment_sends_nothing", posts(g) == n0 and await state(a) == "fail" and "didn’t go: the app was closed or in the background" in t, [posts(g) - n0, await state(a), t])
    # a group that's left takes what was kept for it along
    await a.click("#shForget"); await a.route(pat, dead); await begin("Test spot 2"); await gone_out(a); await a.unroute(pat, dead); k = await a.evaluate("localStorage.getItem('sfc.shareTries')"); await a.evaluate("sfcT.share.forget(sfcT.chat.crews[0].i)")
    check("i_whats_kept_goes_with_the_group", "Test spot 2" in str(k) and await a.evaluate("localStorage.getItem('sfc.shareTries')") in (None, "null"), k)
    check("i_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- J: what the last look compares ----------
async def part_j(b):
    a, c, g, pat = await pair(b, [spot(i) for i in range(1, 11)] + [RESERVE, MEXICO]); L = [fish(1), {**fish(2), "species": "Bonito", "lat": None, "lon": None, "src": "none", "notes": ""}, {**fish(3), "species": "Halibut"}]; await put_log(a, L)
    async def begin(*n, sw=()):
        await picker(a, "c"); await tick(a, *n); await to_check(a)
        for k in sw: await a.click(f"[data-sw={k}]"); await a.wait_for_timeout(1200)
        await a.click("#shSend"); await a.wait_for_timeout(400)
    # saved by one tap, its place comes in while it counts: with the place off it goes, without the place
    await begin("Bonito"); await put_log(a, [{**L[1], "lat": 33.3, "lon": -117.95, "src": "gps", "notes": "Secret words too"}]); await gone_out(a); s = (await sealed(a))[-1]
    check("j_a_place_that_arrives_late_doesnt_stop_it_or_go_along", posts(g) == 1 and await state(a) == "" and "33.3" not in json.dumps(s["a"]) and "Secret" not in json.dumps(s), [posts(g), s])
    # with the place or notes on, another place or other words stop it
    await begin("Yellowtail", sw=("place",)); await put_log(a, [{**L[0], "lat": 33.41}]); await gone_out(a); t1 = await text(a, "#chShare"); await a.click("#shForget")
    await begin("Halibut", sw=("notes",)); await put_log(a, [{**L[2], "notes": "Other words"}]); await gone_out(a); t2 = await text(a, "#chShare"); await a.click("#shForget")
    check("j_another_place_or_other_notes_stop_it_when_theyd_go", posts(g) == 1 and "was changed or deleted" in t1 and "was changed or deleted" in t2, [posts(g), t1, t2])
    # one of two changed: it isn't left out without a word
    await begin("Yellowtail", "Halibut"); await put_log(a, [{**L[2], "count": 9}]); await gone_out(a); await a.click("#shAgain"); await a.wait_for_selector("#shSend"); t, sd = await text(a), await a.evaluate(SAID)
    check("j_a_pick_that_was_changed_is_left_out_and_said", posts(g) == 1 and "Halibut" not in t and "1 of the 2 you picked was changed or deleted, so it’s left out" in sd, [t, sd]); await a.click("#shNo")
    # more than 10, the list closed: how many are in a protected area or Mexican waters is said
    await picker(a); await a.click("#shAll"); await to_check(a); await patient.until(a, "!!document.querySelector('.shnoted') && /2 of these are/.test(document.querySelector('.shnoted').textContent)"); t = await text(a, ".shnoted")
    check("j_a_closed_list_says_how_many_have_a_note", t == "2 of these are in a protected area or Mexican waters. The list says which.", t); await a.click("#shNo"); check("j_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)
    # a friend who isn't confirmed any more at the last look
    a, c = await phone(b, "Skipper", [spot(1)]), await phone(b, "Deckhand"); await a.add_init_script("navigator.share = async o => { (window.__shared = window.__shared || []).push(o); }; navigator.canShare = () => true;"); await ready(a)
    await a.click("#hgrpAddFriend"); await a.click("#frMake"); await a.wait_for_timeout(1500); link = await a.evaluate("((window.__shared || []).slice(-1)[0] || {}).url || ((window.__shared || []).slice(-1)[0] || {}).text || ''"); link = re.search(r"https?://\S*#friend=[\w-]+", link).group(0)
    await ready(c, link); await c.click("#frAccept, #crewCard .btn:text-is('Accept')"); await c.wait_for_timeout(1500); await c.evaluate(SHUT); await a.evaluate("sfcT.crew.poll()"); await a.wait_for_timeout(1500); g = await gid(a); await a.evaluate(SHUT); await a.click("#friendList button:text-is('Keep')"); await a.wait_for_timeout(500)
    await chat(a); await picker(a); await tick(a, "Test spot 1"); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(300); await a.evaluate("delete sfcT.chat.crews[0].kp"); await ff(a, 13000); await a.wait_for_timeout(900); t = await text(a, "#chShare")
    check("j_a_friend_not_confirmed_at_the_last_look_gets_nothing", posts(g) == 0 and "Not sent: your 1 spot" in t, [posts(g), t]); await bye(a); await bye(c)

# ---------- K: what's kept about a try ----------
async def part_k(b):
    a, c, g, pat = await pair(b, [spot(i) for i in range(1, 7)]); TR = "localStorage.getItem('sfc.shareTries')"
    async def begin(*n): await picker(a); await tick(a, *n); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(400)
    async def later(ms): await a.evaluate("ms => { const d = Date.now.bind(Date); Date.now = () => d() + ms; }", ms)
    async def again(): await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); await a.click("#shSend"); await a.wait_for_timeout(300)
    async def busy(route):
        if route.request.method == "POST": await route.fulfill(status=429, body="{}"); return
        await route.fallback()
    async def dead(route):
        if route.request.method == "POST": await route.abort("connectionreset"); return
        await route.fallback()
    async def never(route):
        if route.request.method == "POST": return
        await route.fallback()
    # refused as busy; six minutes on it's sent again and arrives; a check sees it before the answer, which then is lost: one, and no offer of a second
    accepted, release = asyncio.Event(), asyncio.Event()
    async def late(route):
        if route.request.method != "POST":
            await route.fallback()
            return
        response = await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1])
        if response.ok:
            accepted.set()
            await release.wait()
        await route.abort("connectionreset")
    await a.route(pat, busy); await begin("Test spot 1", "Test spot 2"); await gone_out(a); await a.unroute(pat, busy)
    await later(6 * 60000); await a.route(pat, late)
    try:
        await again(); await ff(a)
        # Posting starts before the server has the share. A check can also
        # return early while another is running. Observe this first share on
        # the sender before losing the reply, without sending a second time.
        await asyncio.wait_for(accepted.wait(), timeout=10)
        # Correct the sender's clock while the reply is in flight. The next
        # sync will measure a different offset. This exact share still arrived.
        await later(-6 * 60000)
        seen = await patient.until(a, """async () => {
            await sfcT.chat.sync();
            return sfcT.chat.list().some(m => m.a);
        }""", own=6000)
        mid = await a.evaluate(SAID)
        check("k_sender_saw_share_while_reply_pending", seen and await state(a) == "post", mid)
    finally:
        release.set()
    await patient.until(a, "sfcT.share.state() !== 'post' && (sfcT.share.state() === 'fail' || window.__said.some(t => t.includes('Sent 2 spots')))")
    st, sd, l = await state(a), await a.evaluate(SAID), await held(c); await a.unroute(pat, late)
    check("k_a_retry_seen_before_its_answer_is_lost_is_one_and_said_right", l == [["Test spot 2", "Test spot 1"]] and st == "" and "did go through" not in mid and "Sent 2 spots" in sd and not await a.locator("#shAgain").is_visible() and await a.evaluate(TR) in (None, "null"), [l, st, mid, sd])
    await later(6 * 60000)
    # tried again and stopped long after it was sent with others: no talk of a first try
    await a.route(pat, dead); await begin("Test spot 3"); await gone_out(a); await a.unroute(pat, dead); await a.click("#shForget"); await begin("Test spot 3", "Test spot 4"); await gone_out(a); lk = await a.evaluate("JSON.parse(localStorage.getItem('sfc.shareTries')).map(t => t.looks)"); await begin("Test spot 3", "Test spot 5"); await a.click("#shStop"); await a.wait_for_timeout(300); t = await a.evaluate("document.querySelector('#toast').textContent")
    check("k_once_theyve_gone_no_more_talk_of_a_first_try", t == "Stopped. Nothing was sent." and lk == [3], [t, lk])
    # a phone with no room left: without a note of the try nothing goes
    n0 = posts(g); await a.evaluate("() => { window.__si = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (/shareTries/.test(k)) throw new DOMException('full', 'QuotaExceededError'); return window.__si.call(this, k, v); }; }"); await begin("Test spot 5"); await gone_out(a); t = await text(a, "#chShare"); await a.evaluate("() => { Storage.prototype.setItem = window.__si; }")
    check("k_a_full_phone_sends_nothing_and_says_so", posts(g) == n0 and await state(a) == "fail" and "storage for the app is full, so your 1 spot didn’t go" in t, [posts(g) - n0, t]); await a.click("#shForget")
    # one lost in this group, and three closed on the way in another, which never arrive: both are said at the next opening
    await a.evaluate(SHUT); await make(a, "Other boat"); g2 = await gid(a, 1); pat2 = f"**/v1/crews/{g2}/chat"; await chat(a, 0); quiet = lambda r: r.abort("connectionreset")
    async def lost(route):
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.fallback()
    await a.route(pat, lost); await begin("Test spot 5", "Test spot 6"); await gone_out(a); await a.unroute(pat, lost); await a.route(pat + "?*", quiet); await chat(a, 1); await a.route(pat2, never); await begin("Test spot 1", "Test spot 2", "Test spot 3"); await ff(a); await patient.until(a, "sfcT.share.state() === 'post'"); await a.wait_for_timeout(500)
    await a.unroute(pat + "?*", quiet); await ready(a); await a.unroute(pat2, never); h = await patient.until(a, f"/did go through/.test({SAID}) && /on the way/.test({SAID}) && {SAID}", 9000); h = h or await a.evaluate(SAID)
    check("k_one_found_doesnt_hide_the_other_that_was_cut_off", "Your 2 spots did go through" in h and "The app closed while your 3 spots were on the way" in h and posts(g2) <= 1, [h, posts(g2)])
    # no room for what's read from the chat: the lost one is still found, and the same again doesn't go twice
    await ready(a); await chat(a, 0); await a.route(pat, lost); await begin("Test spot 1", "Test spot 4"); await gone_out(a); await a.unroute(pat, lost); await a.route(pat + "?*", quiet); NOROOM = "() => { if (window.__si) return; window.__si = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (/crewChat|sendTok|crewDel/.test(k)) throw new DOMException('full', 'QuotaExceededError'); return window.__si.call(this, k, v); }; }"
    await later(61 * 60000); await a.evaluate(NOROOM); await a.click("#shForget"); await begin("Test spot 1", "Test spot 4"); n0 = posts(g); await a.unroute(pat + "?*", quiet); await gone_out(a); await a.wait_for_timeout(500); sd = await a.evaluate(SAID); await a.evaluate("() => { Storage.prototype.setItem = window.__si; delete window.__si; }"); l = await held(c)
    check("k_with_no_room_for_the_chat_the_lost_one_is_still_found", posts(g) == n0 and "Your 2 spots did go through" in sd and l.count(["Test spot 4", "Test spot 1"]) == 1, [posts(g) - n0, sd, l])
    # room for the one note and not for the other: nothing goes
    await a.evaluate("() => { window.__si = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (/shareOut/.test(k) && /post/.test(v)) throw new DOMException('full', 'QuotaExceededError'); return window.__si.call(this, k, v); }; }"); n0 = posts(g); await begin("Test spot 5"); await gone_out(a); t = await text(a, "#chShare"); k = await a.evaluate(TR); so = await a.evaluate("localStorage.getItem('sfc.shareOut')"); await a.evaluate("() => { Storage.prototype.setItem = window.__si; delete window.__si; }")
    check("k_room_for_only_one_note_sends_nothing", posts(g) == n0 and "storage for the app is full" in t and "Test spot 5" not in str(k) and so in (None, "null"), [posts(g) - n0, t, k, so]); await a.click("#shForget")
    # found while the note about another one, cut off, still waits to be said: that note stays
    await chat(a, 0); await a.route(pat, lost); await begin("Test spot 2", "Test spot 6"); await gone_out(a); await a.unroute(pat, lost); await a.evaluate("g => localStorage.setItem('sfc.shareOut', JSON.stringify({ w: '3 spots', at: Date.now(), post: 1, id: g, t: 5 }))", g2); await a.evaluate("sfcT.chat.sync()"); await patient.until(a, "sfcT.share.state() === ''"); k = await a.evaluate("localStorage.getItem('sfc.shareOut')")
    check("k_the_note_about_another_one_stays_until_its_said", await state(a) == "" and "3 spots" in str(k), k)
    # the group left while a retry is on its way: nothing of it stays. And one over 14 days old goes at the next opening
    await chat(a, 1); await a.route(pat2, dead); await begin("Test spot 4"); await gone_out(a); await a.unroute(pat2, dead); let2 = asyncio.Event()
    async def gone(route):
        if route.request.method == "POST": await let2.wait(); await route.fulfill(status=401, body='{"error":"no"}'); return
        await route.fallback()
    await a.route(pat2, gone); await again(); await ff(a); await patient.until(a, "sfcT.share.state() === 'post'"); k = await a.evaluate(TR); await a.evaluate("id => { const l = sfcT.chat.crews, i = l.findIndex(c => c.i === id); sfcT.share.forget(id); l.splice(i, 1); }", g2); let2.set(); await patient.until(a, "sfcT.share.state() !== 'post'"); await a.wait_for_timeout(400); k2 = await a.evaluate(TR); await a.unroute(pat2, gone)
    check("k_a_group_left_on_the_way_keeps_nothing", "Test spot 4" in str(k) and "Test spot 4" not in str(k2), [k, k2])
    await a.evaluate("g => localStorage.setItem('sfc.shareTries', JSON.stringify([{ id: g, j: JSON.stringify({ k: 's', l: [['Old one', 33.1, -117.9, 'pin']] }), keys: ['x'], had: [], looks: 0, at: Date.now() - 15 * 864e5 }]))", g); k = await a.evaluate(TR); await ready(a); k2 = await a.evaluate(TR); check("k_older_than_14_days_goes_at_the_next_opening", "Old one" in str(k) and k2 in (None, "null"), [k, k2])
    check("k_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- L: the last look at the joined release ----------
async def part_l(b):
    # more messages since than a phone keeps: the same spot shared again and lost isn't taken for the old one
    a, c = await phone(b, "Skipper", [spot(1), spot(2), spot(3)], patch=(r"CHAT_KEEP\s*=\s*200", "CHAT_KEEP=3")), await phone(b, "Deckhand"); await ready(a); link = await make(a, "Test boat"); await join(c, link); g = await gid(a); await chat(a); pat = f"**/v1/crews/{g}/chat"
    async def begin(*n): await picker(a); await tick(a, *n); await to_check(a); await a.click("#shSend"); await a.wait_for_timeout(400)
    async def dead(route):
        if route.request.method == "POST": await route.abort("connectionreset"); return
        await route.fallback()
    async def lost(route):
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.fallback()
    await begin("Test spot 1"); await gone_out(a); DEV.days_later(.01)
    for i in range(4): await a.fill("#chText", f"word {i}"); await a.click("#chGo"); await a.wait_for_timeout(700)
    await ready(a); await chat(a); await a.evaluate("sfcT.chat.sync()"); await a.wait_for_timeout(700); kept = await a.evaluate("sfcT.chat.list().map(m => m.x)")
    await a.route(pat, dead); await begin("Test spot 1"); n0 = posts(g); await gone_out(a); await a.unroute(pat, dead); await a.evaluate("sfcT.chat.sync()"); await a.wait_for_timeout(1200); sd, k = await a.evaluate(SAID), await a.evaluate("localStorage.getItem('sfc.shareTries')")
    check("l_an_old_copy_isnt_taken_for_the_one_that_was_lost", len(kept) == 3 and not any("Shared" in x for x in kept) and posts(g) == n0 and "did go through" not in sd and await state(a) == "fail" and "Test spot 1" in str(k), [kept, posts(g) - n0, sd, await state(a), k]); await a.evaluate("document.querySelector('#shForget')?.click()")
    # and one that did arrive is still found there
    await a.route(pat, lost); await begin("Test spot 2"); await gone_out(a); await a.unroute(pat, lost); await a.evaluate("sfcT.chat.sync()"); await patient.until(a, "sfcT.share.state() === ''"); sd = await a.evaluate(SAID)
    check("l_one_that_did_arrive_is_still_found", "Your 1 spot did go through" in sd, sd)
    # sent, and no room to keep it here: said, since the chat can't show it
    await a.evaluate("() => { window.__si = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (/crewChat/.test(k)) throw new DOMException('full', 'QuotaExceededError'); return window.__si.call(this, k, v); }; }"); n0 = posts(g); await begin("Test spot 3"); await gone_out(a); await a.wait_for_timeout(400); t = await a.evaluate("document.querySelector('#toast').textContent"); await a.evaluate("() => { Storage.prototype.setItem = window.__si; delete window.__si; }")
    check("l_sent_with_no_room_to_show_it_is_said", posts(g) == n0 + 1 and t == "Sent 1 spot to Test boat. This phone’s storage for the app is full, so the chat here can’t show it.", [posts(g) - n0, t]); await bye(a); await bye(c)
    # the clock put right between a lost answer and the check that finds it, then the same again: the server knows it, and there is room
    a, c, g, pat = await pair(b, [spot(1), spot(2)]); await a.evaluate("() => { const r = Date.now.bind(Date); window.__off = 4 * 60e3; Date.now = () => r() + window.__off; }"); await a.evaluate("sfcT.chat.sync()"); await a.wait_for_timeout(500); await a.route(pat, lost); await begin("Test spot 1"); await gone_out(a); await a.unroute(pat, lost)
    await a.evaluate("window.__off = 0"); await a.evaluate("sfcT.chat.sync()"); await patient.until(a, "sfcT.share.state() === ''"); await begin("Test spot 1"); await gone_out(a); await a.wait_for_timeout(400); t = await a.evaluate("document.querySelector('#toast').textContent"); check("l_room_enough_is_never_called_full", t == "Sent 1 spot to Test boat.", t); await bye(a); await bye(c)
    # a fish logged by one tap, then straight to the chat: its card is out of Stop's way, and the log form over the chat ends the countdown
    a, c, g, pat = await pair(b, [spot(1), spot(2)]); await a.evaluate(SHUT); await a.evaluate("document.querySelector('#btnCatch').click()"); await a.wait_for_timeout(900); await a.evaluate("[...document.querySelectorAll('#lfSpecies button')].find(x => /Yellowtail/.test(x.textContent) && x.getClientRects().length).click()"); await a.wait_for_timeout(700); up = await a.evaluate("!document.querySelector('#savedCard').hidden")
    await chat(a); await begin("Test spot 1"); cov = await a.evaluate("(() => { const r = document.querySelector('#shStop').getBoundingClientRect(); return [.05, .5, .95].flatMap(x => [.1, .5, .9].map(y => { const e = document.elementFromPoint(r.left + r.width * x, r.top + r.height * y); return e && (e.id || e.className); })); })()"); card = await a.evaluate("document.querySelector('#savedCard').hidden")
    check("l_the_saved_fish_card_goes_when_the_countdown_starts", up and card and await state(a) == "count" and all(x == "shStop" for x in cov), [up, card, cov]); n0 = posts(g)
    await a.evaluate("document.querySelector('#btnCatch').click()"); await a.wait_for_timeout(600); op = await a.evaluate("!document.querySelector('#logForm').hidden"); st = await state(a); await ff(a, 13000); await a.wait_for_timeout(500); sd = await a.evaluate(SAID)
    check("l_the_log_form_over_the_chat_ends_the_countdown", op and st == "" and posts(g) == n0 and "Not sent: you left the chat before your 1 spot went." in sd, [op, st, posts(g) - n0, sd])
    # on a wide screen the form stands beside the chat: a share goes
    await a.evaluate("document.querySelector('#lfCancel')?.click()"); await a.evaluate(SHUT); await a.set_viewport_size({"width": 1180, "height": 820}); await a.wait_for_timeout(400); await a.evaluate("document.querySelector('#btnCatch').click()"); await a.wait_for_timeout(700); await a.evaluate("g => { location.hash = '#chat=' + g; }", g); await a.wait_for_selector("#chPlus"); await a.wait_for_timeout(600); n0 = posts(g)
    await begin("Test spot 2"); op = await a.evaluate("!document.querySelector('#logForm').hidden"); st = await state(a); await gone_out(a); check("l_beside_the_log_form_on_a_wide_screen_it_goes", op and st == "count" and posts(g) == n0 + 1, [op, st, posts(g) - n0]); check("l_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- M: from the privacy review ----------
async def part_m(b):
    odd = {**spot(3), "name": "Rock\u00ad\u034f\U000e0041\u3164 pile \U0001f41f"}
    a, c = await phone(b, "Skipper", [spot(1), spot(2), odd]), await phone(b, "Deck\u202ehand", [spot(9)]); await ready(a); link = await make(a, "Test boat\u202e"); await join(c, link); g = await gid(a); await put_log(a, [fish(1)]); await ready(a); pat = f"**/v1/crews/{g}/chat"
    async def begin(pg, *n): await chat(pg); await picker(pg); await tick(pg, *n); await to_check(pg); await pg.click("#shSend"); await pg.wait_for_timeout(400)
    async def dead(route):
        if route.request.method == "POST": await route.abort("connectionreset"); return
        await route.fallback()
    async def lost(route):
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.fallback()
    HIDE_ON = "document.querySelector('#hideBtn').click()"
    # Hide my stuff hides here too, also in "Check and send again"
    await a.route(pat, dead); await begin(a, "Test spot 1"); await gone_out(a); await a.unroute(pat, dead); await a.evaluate(HIDE_ON); await a.click("#shAgain"); await a.wait_for_timeout(500); r1 = await a.evaluate("[!!document.querySelector('#shBody'), document.querySelector('#toast').textContent]")
    await chat(a); await a.click("#chPlus"); await a.wait_for_timeout(300); r2 = await text(a, "#chShare"); n = await a.evaluate("document.querySelectorAll('[data-sh=s], [data-sh=c]').length"); await a.evaluate(HIDE_ON); await a.click("#chPlus"); await a.click("#chPlus"); await a.wait_for_timeout(200); n2 = await a.evaluate("document.querySelectorAll('[data-sh=s], [data-sh=c]').length")
    check("m_hide_my_stuff_hides_here_too", r1[0] is False and "Hide my stuff is on" in r1[1] and "Hide my stuff is on" in r2 and n == 0 and n2 == 2, [r1, r2, n, n2])
    # what can't be seen isn't sent, and a name doesn't turn the words around
    await chat(a); await picker(a); await a.evaluate("[...document.querySelectorAll('.shpick')].find(x => /pile/.test(x.textContent)).click()"); lead = await text(a, ".shlead"); await to_check(a); to = await text(a, ".shto"); s = await a.evaluate("sfcT.share.pack().l[0][0]"); await a.click("#shNo")
    check("m_what_cant_be_seen_isnt_sent", s == "Rock pile \U0001f41f", ascii(s)); check("m_a_name_doesnt_turn_the_words_around", "\u202e" not in lead + to and "Test boat" in lead and "1 person: Deck hand" in to, [ascii(lead), ascii(to)])
    # the computer slept, and the page's own clock stood still
    await begin(a, "Test spot 2"); n0 = posts(g); await a.evaluate("() => { const r = Date.now.bind(Date); Date.now = () => r() + 3 * 3600e3; }"); await a.wait_for_timeout(700); check("m_a_computer_that_slept_sends_nothing", await state(a) == "fail" and posts(g) == n0 and "in the background" in await text(a, "#chShare"), [await state(a), posts(g) - n0])
    # found more than an hour later: its sender can still delete it
    await ready(c); await c.route(pat, lost); await begin(c, "Test spot 9"); await gone_out(c); await c.unroute(pat, lost)
    await c.evaluate("(() => { const l = JSON.parse(localStorage.getItem('sfc.sendTok') || '{}'); for (const k in l) for (const x of l[k]) x.at -= 61 * 60000; localStorage.setItem('sfc.sendTok', JSON.stringify(l)); })()"); await ready(c); await chat(c); await got(c); await c.wait_for_timeout(500); sd = await c.evaluate(SAID); d = await c.evaluate("!!document.querySelector('#chList li:last-child .shgot') && !!document.querySelector('#chList li:last-child [data-cdel]')"); left = None
    if d: await c.click("#chList li:last-child [data-cdel]"); await c.click("#chList li:last-child [data-cdel]"); await c.wait_for_timeout(900); left = await held(a)
    check("m_found_over_an_hour_later_it_can_still_be_deleted", "did go through" in sd and d and left == [], [sd, d, left]); check("m_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- N: the chat over the map, not in the Groups page ----------
async def part_n(b):
    a, c = await phone(b, "Skipper"), await phone(b, "Deckhand", [spot(i) for i in range(1, 6)]); await ready(a); link = await make(a, "Test boat"); g = await gid(a)
    await ready(c, link); await c.click("#cwJoin"); await patient.until(c, "sfcT.chat.crews.length > 0"); await c.wait_for_timeout(800); await c.evaluate(SHUT)
    async def begin(n): await chat(c); sec = await c.evaluate("document.body.dataset.sec"); await picker(c); await tick(c, n); await to_check(c); await c.click("#shSend"); await c.wait_for_timeout(700); return sec, await state(c)
    async def bar(k): await c.evaluate("k => document.querySelector(`#hbar [data-bar=\"${k}\"]`).click()", k)
    async def back(): await c.evaluate("history.back()")
    async def gone(name, n, go):
        await c.evaluate("window.__said.length = 0"); st = await begin(n); await go(); await c.wait_for_timeout(700); sec = await c.evaluate("document.body.dataset.sec"); await ff(c, 12000); sd = await c.evaluate(SAID)
        check(name, st == ("map", "count") and sec != "map" and posts(g) == 0 and "Not sent: you left the chat before your 1 spot went." in sd and await state(c) == "", [st, sec, posts(g), sd])
    await gone("n_home_over_a_chat_on_the_map_stops_it", "Test spot 1", lambda: bar("home"))
    await bar("map"); await c.wait_for_timeout(700); await gone("n_back_to_home_stops_it", "Test spot 2", back)
    # on the other pages the chat stays on top: Stop is in sight there, and works
    for k in ("log", "plan", "settings"):
        await bar("map"); await c.wait_for_timeout(700); await begin("Test spot 3"); await c.evaluate("k => { location.hash = '#' + k; }", k); await c.wait_for_timeout(700); sec, st = await c.evaluate("document.body.dataset.sec"), await state(c); await c.click("#shStop"); await ff(c, 12000)
        check(f"n_on_{k}_stop_stays_in_sight_and_works", sec == k and st == "count" and posts(g) == 0 and await state(c) == "", [sec, st, posts(g)])
    # another card over it (What's new, from Settings on a wide screen; any card, on a phone): stopped
    await bar("map"); await c.wait_for_timeout(700); n0 = posts(g); await begin("Test spot 4"); st = await state(c); await c.evaluate("(() => { const l = document.querySelector('#landCard'), r = document.querySelector('#crewCard').getBoundingClientRect(); l.innerHTML = '<p>Made-up landing</p>'; l.style.minHeight = r.height + 'px'; l.hidden = false; })()"); await c.wait_for_timeout(700); st2 = await state(c); await ff(c, 12000); sd = await c.evaluate(SAID); await c.evaluate("(() => { const l = document.querySelector('#landCard'); l.hidden = true; l.innerHTML = ''; l.style.minHeight = ''; })()")
    check("n_another_card_over_stop_stops_it", st == "count" and st2 == "" and posts(g) == n0 and "Not sent: you left the chat" in sd, [st, st2, posts(g) - n0, sd])
    # Go To's question ("End navigation?", or Undo after a new Go to) stands over the cards: over Stop, it stops a share too
    await bar("map"); await c.wait_for_timeout(700); n0 = posts(g); await begin("Test spot 5"); st = await state(c); await c.evaluate("(() => { const q = document.querySelector('#navAsk'), r = document.querySelector('#crewCard').getBoundingClientRect(); q.style.cssText = `top: ${r.top}px; height: ${r.height}px; max-width: none`; q.hidden = false; })()"); await c.wait_for_timeout(700); st2 = await state(c); await ff(c, 12000); sd = await c.evaluate(SAID); await c.evaluate("(() => { const q = document.querySelector('#navAsk'); q.hidden = true; q.style.cssText = ''; })()")
    check("n_go_tos_question_over_stop_stops_it", st == "count" and st2 == "" and posts(g) == n0 and "Not sent: you left the chat" in sd, [st, st2, posts(g) - n0, sd])
    # what's left under Home isn't read by anyone: a message that comes in counts as new
    await bar("map"); await c.wait_for_timeout(700); await chat(c); await bar("home"); await c.wait_for_timeout(500); shut = await c.evaluate("document.querySelector('#crewCard').hidden"); check("n_the_chat_isnt_left_open_under_home", shut, shut)
    # an invite not yet answered stays
    link2 = await make(a, "Other boat"); await ready(c, link2); await c.wait_for_selector("#cwJoin"); await bar("home"); await c.wait_for_timeout(500); await bar("map"); await c.wait_for_timeout(500); up = await c.evaluate("!!document.querySelector('#cwJoin') && !document.querySelector('#crewCard').hidden"); check("n_an_unanswered_invite_stays", up, up)
    check("n_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

# ---------- O: two fish that look alike ----------
async def part_o(b):   # same day, kind, size and bait: once the place and notes are off, only the Log book knows them apart
    a, c, g, pat = await pair(b, [spot(1)]); twin = lambda i, h: {**fish(1), "id": f"tst{i}", "t": f"2026-12-08T{h}:01:00.000Z", "lat": 33.2 + i * .01, "notes": f"Fish {i}"}; await put_log(a, [twin(i, 10 + i) for i in range(1, 8)])
    async def lost(route):   # it arrives, the answer doesn't
        if route.request.method == "POST": await route.fetch(url=DEV.base + route.request.url.split(".dev", 1)[1]); await route.abort("connectionreset"); return
        await route.fallback()
    async def quiet(route): await route.abort("connectionreset")
    async def begin(i, send=True):
        await picker(a, "c"); await a.locator('.shpick').nth(7 - i).click()   # (newest first)
        await to_check(a)
        if send: await a.click("#shSend"); await a.wait_for_timeout(400)
    async def lose(i): await a.route(pat, lost); await begin(i); await gone_out(a); await a.unroute(pat, lost); await a.route(pat + "?*", quiet)
    async def found(): await a.unroute(pat + "?*", quiet); await patient.hear(a); await a.evaluate("sfcT.chat.sync()"); return await patient.heard(a, "did go through")
    # the first turns up while the other counts: the other goes too, once
    await lose(1); await begin(2); n0, st = posts(g), await state(a); h = await found(); st2 = await state(a); await a.evaluate("sfcT.chat.sync()"); await gone_out(a); await a.wait_for_timeout(500); l = await held(c)
    check("o_a_fish_that_looks_like_the_one_that_went_still_goes", st == st2 == "count" and "did go through" in h and posts(g) == n0 + 1 and len(l) == 2, [st, st2, h, posts(g) - n0, l])
    # while the other waits in the box: it's still offered, and then goes
    await lose(3); await begin(4); await a.evaluate("window.__ff(60000)"); await a.wait_for_timeout(500); st = await state(a); n0 = posts(g); await found(); st2 = await state(a); again = await a.evaluate("!!document.querySelector('#shAgain')")
    if again: await a.click("#shAgain"); await a.wait_for_selector("#shSend"); await patient.until(a, "!document.querySelector('#shSend').disabled"); await a.wait_for_timeout(1200); await a.click("#shSend"); await a.wait_for_timeout(300); await gone_out(a); await a.wait_for_timeout(500)
    l = await held(c); check("o_and_one_waiting_in_the_box_is_still_offered", st == st2 == "fail" and again and posts(g) == n0 + 1 and len(l) == 4, [st, st2, again, posts(g) - n0, len(l)])
    # while the other is on the check screen: it stays there
    await lose(5); await a.click("#shForget"); await begin(6, False); await found(); await a.wait_for_timeout(400); up = await a.evaluate("!!document.querySelector('#shSend')"); check("o_and_one_on_the_check_screen_stays", up, up)
    if up: await a.click("#shNo")
    # the very same fish again: still not twice
    await lose(7); await begin(7); n0 = posts(g); await found(); await ff(a, 13000); await a.wait_for_timeout(500); l = await held(c); check("o_the_very_same_one_doesnt_go_twice", posts(g) == n0 and len(l) == 6 and await state(a) == "", [posts(g) - n0, len(l), await state(a)])
    check("o_no_errors", not a.errs and not c.errs, [a.errs, c.errs]); await bye(a); await bye(c)

async def run():
    global DEV
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def part(k):
            try: await globals()["part_" + k.lower()](b)
            except Exception as e: check(f"{k.lower()}_ran_to_its_end", False, f"{type(e).__name__}: {str(e)[:700]} line {e.__traceback__.tb_next.tb_lineno if e.__traceback__.tb_next else ''}")   # noqa: BLE001
        for i in range(0, len(PARTS), 2):
            if i: DEV.close(); DEV = DevServer()   # its own server for each pair: one takes only so many new groups a day
            await asyncio.gather(*[part(k) for k in PARTS[i:i + 2]])
        await b.close()
    print(f"\n{n_ok} passed, {len(fails)} failed"); print("FAILED:", fails) if fails else None
try: asyncio.run(run())
finally: DEV.close()
sys.exit(1 if fails else 0)
