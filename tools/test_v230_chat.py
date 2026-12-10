"""v0.23: group chat and notifications in code groups (Kyle's requirement, Dec 10, 2026)
Two phones against the group server's own code run here (tools/crew_dev_server.mjs), which also stands in for the push service:
- every group has 💬 Chat; a message is scrambled before it leaves the phone (the server holds no words), shows for the others
  with who and when, counts as new on the Groups tab and gets a toast; replies come in while the chat is open
- the sender deletes their own message for everyone; the leader can delete anyone's
- 14 days: a message with 2 days left shows ⏳ and the day it goes, and the top of the chat counts them; 📌 Keep saves a copy on
  the phone that stays after the server deletes the message; leaving the group says kept messages go too
- notifications: Turn on gives each group this phone's push address; a message from someone else, or their hot bite (not a
  spot, not your own), reaches the push service encrypted for this phone only (opened here with Python's own cryptography,
  written from RFC 8291); delivered to the service worker it shows who said what; mute and Turn off take the address back
- an iPhone in Safari (no push there) is told to add SCB to the Home Screen; a tapped notification's link opens the chat or the bite

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v230_chat.py http://127.0.0.1:8796/
"""
import asyncio, base64, json, sys, pathlib
from urllib.parse import urlsplit
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer
from playwright.async_api import async_playwright
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ORIGIN = "{0.scheme}://{0.netloc}".format(urlsplit(BASE))
DEV = DevServer()
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
b64u = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
unb64u = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

# Kyle's phone for the notification checks: its own push keys, made here, so this test can open what the server sends it
KPRIV = ec.generate_private_key(ec.SECP256R1()); KPUB = KPRIV.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
KAUTH = bytes(range(7, 23))
def hkdf(salt, ikm, info, n): return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)
def open_push(body):   # RFC 8291, the receiving side, with Python's cryptography (a separate implementation from the server's)
    salt, idlen = body[:16], body[20]; as_pub = body[21:21 + idlen]; ct = body[21 + idlen:]
    shared = KPRIV.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = hkdf(KAUTH, shared, b"WebPush: info\x00" + KPUB + as_pub, 32)
    pt = AESGCM(hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12), ct, None).rstrip(b"\x00")
    assert pt[-1] == 2, "padding"; return pt[:-1]
EP = DEV.base + "/__push/kyle"
FAKE_PUSH = """(() => { const P = window.PushManager && PushManager.prototype; if (!P) return;   // the phone's push service, faked: subscribe hands back Kyle's keys
  P.getSubscription = async function () { return window.__sub || null; };
  P.subscribe = async function (o) { const k = new Uint8Array(o.applicationServerKey);
    window.__sub = { endpoint: %(ep)s, options: { applicationServerKey: k.buffer }, toJSON() { return { endpoint: %(ep)s, keys: { p256dh: %(p)s, auth: %(a)s } }; }, async unsubscribe() { window.__sub = null; return true; } };
    return window.__sub; }; })();""" % {"ep": json.dumps(EP), "p": json.dumps(b64u(KPUB)), "a": json.dumps(b64u(KAUTH))}
NO_PUSH = "try { delete window.PushManager; } catch (e) {}"   # an iPhone in Safari: no Web Push until SCB is on the Home Screen
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"

async def phone(b, name, extra="", ua=None, sw=False):
    ctx = await b.new_context(service_workers="allow" if sw else "block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              timezone_id="America/Los_Angeles", **({"user_agent": ua} if ua else {}))
    await fresh_data(ctx); await DEV.route(ctx)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); }}" + extra)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs
async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
close = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
CHAT = """(() => { const c = document.querySelector('#crewCard'); return { kind: c.dataset.kind, hidden: c.hidden,
  msgs: [...c.querySelectorAll('#chList li[data-c]')].map(li => ({ who: li.querySelector('.chm b').textContent, when: li.querySelector('.chm small').textContent, x: li.querySelector('p').textContent,
    me: li.classList.contains('me'), going: (li.querySelector('.chgo') || {}).textContent || '', keep: !!li.querySelector('[data-keep]'), kept: !!li.querySelector('.chkd'), del: !!li.querySelector('[data-cdel]') })),
  top: c.querySelector('#chGoing').hidden ? '' : c.querySelector('#chGoing').textContent, kept: c.querySelector('#chKept').hidden ? [] : [...c.querySelectorAll('#chKeptList li')].map(li => li.querySelector('p').textContent),
  push: c.querySelector('#chPush').textContent.trim(), note: (c.querySelector('.chnote') || {}).textContent || '' }; })()"""
async def open_chat(pg):
    await pg.evaluate("sfcT.chat.open()"); await pg.wait_for_timeout(1300); return await pg.evaluate(CHAT)
async def say(pg, text):
    await pg.fill("#chText", text); await pg.click("#chGo"); await pg.wait_for_timeout(900)
async def wait_pushes(n=1, tries=40):
    got = []
    for _ in range(tries):
        got += DEV.pushes()
        if len(got) >= n: break
        await asyncio.sleep(.25)
    return got

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        kctx, kp, kerr = await phone(b, "Kyle", FAKE_PUSH, sw=True); bctx, bp, berr = await phone(b, "Bennett")
        await ready(kp)
        await kp.evaluate("document.querySelector('#crewNew').click()"); await kp.fill("#cwName", "Dana Point boys"); await kp.click("#cwMake"); await kp.wait_for_timeout(2000)
        link = await kp.evaluate("document.querySelector('#cwLink').value")
        gcard = await kp.evaluate("({ chat: (document.querySelector('#cwChat') || {}).textContent || '', priv: document.querySelector('#crewCard').textContent })")
        check("group_card_has_chat_first", gcard["chat"].startswith("💬 Chat") and "messages after 14" in gcard["priv"], gcard)
        await kp.evaluate(close)
        await ready(bp, link); await bp.click("#cwJoin"); await bp.wait_for_timeout(1500); await bp.evaluate(close)
        gid = await kp.evaluate("sfcT.chat.crews[0].i")

        # Kyle writes; the server holds only scrambled text
        ch = await open_chat(kp)
        check("chat_opens_empty_with_the_14_day_note", ch["kind"] == "chat" and not ch["msgs"] and "deleted after 14 days" in ch["note"] and "Keep" in ch["note"], ch)
        check("chat_offers_notifications", "Turn on notifications" in ch["push"], ch["push"])
        await say(kp, "Heading out at 5, sardines at the barge")
        ch = await kp.evaluate(CHAT)
        check("own_message_shows_as_you", len(ch["msgs"]) == 1 and ch["msgs"][0]["who"] == "You" and ch["msgs"][0]["me"] and ch["msgs"][0]["x"] == "Heading out at 5, sardines at the barge" and ch["msgs"][0]["del"], ch["msgs"])
        dump = json.dumps(DEV.dump())
        check("server_holds_no_words", "Heading out" not in dump and "sardines" not in dump and "Kyle" not in dump and '"c:' in dump, dump[:200])
        # Bennett: a toast, the Groups tab counts it, the chat shows who and when
        await ready(bp); await bp.evaluate("sfcT.chat.sync()"); await bp.wait_for_timeout(1500)
        t = await bp.evaluate("[...document.querySelectorAll('.toast, #toast')].map(x => x.textContent).join(' | ')")
        dot = await bp.evaluate("({ dot: document.querySelector('#grpDot').hidden ? '' : document.querySelector('#grpDot').textContent, row: document.querySelector('#crewList').textContent })")
        check("buddy_gets_a_toast", "💬 Kyle · Dana Point boys: Heading out at 5" in t, t)
        check("groups_tab_counts_the_message", dot["dot"] == "1" and "💬 1" in dot["row"], dot)
        ch = await open_chat(bp)
        m0 = ch["msgs"][0] if ch["msgs"] else {}
        check("buddy_sees_who_and_when", m0.get("who") == "Kyle" and not m0.get("me") and m0.get("x", "").startswith("Heading out") and ":" in m0.get("when", "") and not m0.get("del"), ch["msgs"])
        dot = await bp.evaluate("document.querySelector('#grpDot').hidden")
        check("reading_it_clears_the_count", dot, dot)
        await say(bp, "I'll bring the 40s. Meet at the fuel dock")
        await kp.evaluate("sfcT.chat.tick()"); await kp.wait_for_timeout(1500)
        ch = await kp.evaluate(CHAT)
        check("reply_comes_in_while_the_chat_is_open", [m["x"] for m in ch["msgs"]] == ["Heading out at 5, sardines at the barge", "I'll bring the 40s. Meet at the fuel dock"] and ch["msgs"][1]["who"] == "Bennett", ch["msgs"])
        check("leader_can_delete_anyones", ch["msgs"][1]["del"], ch["msgs"])
        # Bennett deletes his own (two taps); gone for Kyle
        await bp.evaluate("[...document.querySelectorAll('#chList li.me [data-cdel]')].pop().click()"); await bp.wait_for_timeout(200)
        armed = await bp.evaluate("[...document.querySelectorAll('#chList li.me [data-cdel]')].pop().textContent")
        await bp.evaluate("[...document.querySelectorAll('#chList li.me [data-cdel]')].pop().click()"); await bp.wait_for_timeout(1200)
        ch_b = await bp.evaluate(CHAT); ch = await open_chat(kp)
        check("sender_deletes_for_everyone", "Tap again" in armed and len(ch_b["msgs"]) == 1 and [m["x"] for m in ch["msgs"]] == ["Heading out at 5, sardines at the barge"], {"armed": armed, "b": ch_b["msgs"], "k": ch["msgs"]})

        # 14 days: a message 13 days old shows ⏳; Keep saves a copy that outlives the server's delete
        DEV.days_later(-13); await bp.evaluate("sfcT.chat.open()"); await bp.wait_for_timeout(800); await say(bp, "Kelp edge off the Point, 25 fathoms"); DEV.days_later(13)
        ch = await open_chat(kp)
        old = [m for m in ch["msgs"] if m["x"].startswith("Kelp edge")]
        check("message_with_2_days_left_shows_when_it_goes", old and old[0]["going"].startswith("⏳ goes ") and "1 message" in ch["top"] and "next 2 days" in ch["top"] and old[0]["keep"], {"old": old, "top": ch["top"]})
        await kp.evaluate("[...document.querySelectorAll('#chList li')].find(li => li.textContent.includes('Kelp edge')).querySelector('[data-keep]').click()"); await kp.wait_for_timeout(500)
        ch = await kp.evaluate(CHAT)
        check("keep_saves_a_copy", ch["kept"] == ["Kelp edge off the Point, 25 fathoms"] and any(m["kept"] for m in ch["msgs"]), ch)
        DEV.days_later(2); await asyncio.sleep(1.2)   # the server's daily sweep: 15 days on, it's gone
        dump = DEV.dump()[gid]; left = [k for k in dump if k.startswith("c:")]
        ch = await open_chat(kp)
        check("server_deletes_after_14_days", len(left) == 1, left)
        check("kept_copy_stays_on_the_phone", not any(m["x"].startswith("Kelp edge") for m in ch["msgs"]) and ch["kept"] == ["Kelp edge off the Point, 25 fathoms"], ch)
        DEV.days_later(-2)

        # notifications on: the server gets Kyle's push address; the page leaves the group's key for the service worker
        await kp.evaluate(close); await kctx.grant_permissions(["notifications"], origin=ORIGIN)
        await kp.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready)"); await kp.wait_for_timeout(1500)
        ch = await open_chat(kp)
        await kp.evaluate("document.querySelector('[data-push=on]').click()"); await kp.wait_for_timeout(2500)
        ch = await kp.evaluate(CHAT); w = {k: v for k, v in DEV.dump()[gid].items() if k.startswith("w:")}
        book = await kp.evaluate("caches.open('sfc-push').then(c => c.match('push.json')).then(r => r && r.json())")
        check("turn_on_registers_the_phone_with_the_group", len(w) == 1 and list(w.values())[0]["e"] == EP and "Notifications on" in ch["push"], {"w": w, "push": ch["push"]})
        check("service_worker_gets_the_group_key", book and book["g"].get(gid, {}).get("n") == "Dana Point boys", book)
        DEV.pushes()
        # Bennett writes: one push, encrypted for Kyle's phone only, carrying the scrambled message
        await bp.evaluate("sfcT.chat.open()"); await bp.wait_for_timeout(800); await say(bp, "Fish on! Yellows on the surface iron")
        got = await wait_pushes()
        pl = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
        hd = got[0]["headers"] if got else {}
        check("push_goes_to_kyles_phone", len(got) == 1 and got[0]["path"] == "/__push/kyle" and hd.get("content-encoding") == "aes128gcm" and hd.get("authorization", "").startswith("vapid t="), got and got[0]["headers"])
        check("push_opens_to_the_scrambled_message", pl.get("g") == gid and pl.get("k") == "chat" and pl.get("ct") and "Fish on" not in json.dumps(pl), pl)
        # delivered to the service worker: the notification says who said what
        cdp = await kctx.new_cdp_session(kp); regs = []
        cdp.on("ServiceWorker.workerRegistrationUpdated", lambda e: regs.extend(e.get("registrations", [])))
        await cdp.send("ServiceWorker.enable"); await kp.wait_for_timeout(500)
        rid = next((r["registrationId"] for r in regs if r.get("scopeURL", "").startswith(ORIGIN)), None)
        notes = "navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.map(n => ({ title: n.title, body: n.body, tag: n.tag, url: n.data && n.data.url })))"
        if rid: await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(pl)}); await kp.wait_for_timeout(1500)
        ns = await kp.evaluate(notes)
        check("notification_says_who_said_what", any(n["title"] == "💬 Dana Point boys" and n["body"] == "Bennett: Fish on! Yellows on the surface iron" and n["url"].endswith(f"#chat={gid}") for n in ns), {"rid": rid, "ns": ns})
        # a hot bite buzzes; a spot doesn't; your own never
        DEV.pushes()
        await bp.evaluate(close)
        has_tell = await bp.evaluate("typeof sfcT.tellAt === 'function'")
        if has_tell:
            await bp.evaluate("sfcT.tellAt(33.43, -117.71)"); await bp.wait_for_timeout(500)
            await bp.select_option("#cwSp", "Yellowtail"); await bp.fill("#cwN", "3"); await bp.fill("#cwNote", "surface iron, blue and white"); await bp.click("#cwSend"); await bp.wait_for_timeout(1200)
            got = await wait_pushes(); bpl = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
            check("hot_bite_buzzes", len(got) == 1 and bpl.get("k") == "bite" and bpl.get("ct"), bpl)
            if rid and bpl: await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(bpl)}); await kp.wait_for_timeout(1500)
            ns = await kp.evaluate(notes)
            check("bite_notification_reads_right", any(n["title"] == "🔥 Dana Point boys" and n["body"] == "Bennett: Yellowtail ×3 · surface iron, blue and white" and f"#bite={gid}:" in n["url"] for n in ns), ns)
            await bp.evaluate(close); await bp.evaluate("sfcT.tellAt(33.44, -117.72)"); await bp.wait_for_timeout(500)
            await bp.evaluate("document.querySelector('#cwKind [data-k=spot]').click()"); await bp.fill("#cwSpot", "Kelp corner"); await bp.click("#cwSend"); await bp.wait_for_timeout(1500)
            got = await wait_pushes(tries=8); check("a_spot_doesnt_buzz", not got, got)
        else: check("hot_bite_buzzes", False, "sfcT.tellAt missing")
        await kp.evaluate("sfcT.chat.open()"); await kp.wait_for_timeout(700); DEV.pushes(); await say(kp, "On my way"); got = await wait_pushes(tries=8)
        check("never_your_own", not got, got)
        # mute the group: the address goes; Bennett's next message doesn't buzz
        await kp.evaluate("document.querySelector('[data-push=mute]').click()"); await kp.wait_for_timeout(1500)
        w = [k for k in DEV.dump()[gid] if k.startswith("w:")]; ch = await kp.evaluate(CHAT)
        check("mute_takes_the_address_back", not w and "Muted" in ch["push"], {"w": w, "push": ch["push"]})
        await say(bp, "Anyone at the 14?") if await bp.evaluate("document.querySelector('#crewCard').dataset.kind === 'chat'") else (await bp.evaluate("sfcT.chat.open()"), await bp.wait_for_timeout(700), await say(bp, "Anyone at the 14?"))
        got = await wait_pushes(tries=8); check("muted_means_no_buzz", not got, got)
        await kp.evaluate("document.querySelector('[data-push=unmute]').click()"); await kp.wait_for_timeout(1500)
        check("unmute_registers_again", len([k for k in DEV.dump()[gid] if k.startswith("w:")]) == 1, "")
        # Settings: Turn off takes every address back and the service worker's copy of the keys
        await kp.evaluate(close); await kp.evaluate("document.querySelector('#btnSet').click()"); await kp.wait_for_timeout(400)
        st = await kp.evaluate("({ b: document.querySelector('#setPush').textContent, n: document.querySelector('#setPushNote').textContent })")
        check("settings_shows_notifications_on", "Turn off" in st["b"] and "On:" in st["n"], st)
        await kp.click("#setPush"); await kp.wait_for_timeout(2000)
        w = [k for k in DEV.dump()[gid] if k.startswith("w:")]; book = await kp.evaluate("caches.open('sfc-push').then(c => c.match('push.json')).then(r => r ? 'there' : 'gone')")
        check("turn_off_takes_it_all_back", not w and book == "gone" and "Turn on" in await kp.evaluate("document.querySelector('#setPush').textContent"), {"w": w, "book": book})
        await kp.evaluate("document.querySelector('#setClose').click()")
        # a tapped notification's link opens the chat
        await kp.evaluate(f"location.hash = '#chat={gid}'"); await kp.wait_for_timeout(1200)
        ch = await kp.evaluate(CHAT); check("notification_link_opens_the_chat", ch["kind"] == "chat" and not ch["hidden"] and any("Fish on" in m["x"] for m in ch["msgs"]), ch["kind"])
        # leaving with kept messages says they go too
        await kp.evaluate(close); await kp.evaluate("document.querySelector('#chBack') ? 0 : sfcT.chat.open()"); await kp.wait_for_timeout(600)
        await kp.evaluate("document.querySelector('#chBack').click()"); await kp.wait_for_timeout(500)
        await kp.evaluate("document.querySelector('#cwLeave').click()"); await kp.wait_for_timeout(200)
        lv = await kp.evaluate("(document.querySelector('#cwLeave') || {}).textContent || ''")
        check("leave_warns_kept_messages_go_too", "1 kept message go too" in lv or "kept message" in lv, lv)
        # phone-size look at a chat
        await kp.evaluate(close); await ready(kp); await kp.evaluate("sfcT.chat.open()"); await kp.wait_for_timeout(1200)
        await kp.screenshot(path="/tmp/v230_chat.png")
        check("no_page_errors", not kerr and not berr, kerr + berr)

        # an iPhone in Safari (no Web Push): told to add SCB to the Home Screen
        ictx, ip, ierr = await phone(b, "Brendan", NO_PUSH, ua=IPHONE)
        await ready(ip, link); await ip.click("#cwJoin"); await ip.wait_for_timeout(1500); await ip.evaluate(close)
        ch = await open_chat(ip)
        await ip.evaluate(close); await ip.evaluate("document.querySelector('#btnSet').click()"); await ip.wait_for_timeout(300)
        sn = await ip.evaluate("({ hidden: document.querySelector('#setPush').hidden, n: document.querySelector('#setPushNote').textContent })")
        check("iphone_safari_told_to_add_to_home_screen", "Add to Home Screen" in ch["push"] and sn["hidden"] and "Add to Home Screen" in sn["n"], {"chat": ch["push"], "set": sn})
        check("iphone_no_page_errors", not ierr, ierr)
        await b.close()

try: asyncio.run(run())
finally: DEV.close()
for k, v in out.items(): print(("PASS " if v == "PASS" else "") + k + ("" if v == "PASS" else ": " + v))
print(f"FAILED: {len(fails)}" if fails else "ALL PASS")
