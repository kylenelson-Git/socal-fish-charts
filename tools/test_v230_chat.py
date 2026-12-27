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
- an iPhone in Safari (no push there) is told to add Saltwater Dashboard to the Home Screen; a tapped notification's link opens the chat or the bite

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v230_chat.py http://127.0.0.1:8796/
"""
import asyncio, base64, json, sys, pathlib
from urllib.parse import urlsplit
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
# Dec 13 evening (Kyle's icons): the app draws its emoji as icons (<i class="ic ic-<name>">). Every read of the page first reads each icon
# back as the emoji it stands for, so these checks still see the same symbol in the same place.
ICON_AS_TEXT = """(() => { const M = { chat: '💬', hotbite: '🔥', mark: '📍', keep: '📌', hourglass: '⏳', alerts: '🔔', mute: '🔕', groups: '👥', live: '📡', mail: '📨', user: '👤', crown: '👑', friends: '🤝', alert: '⚠️' };
  for (const i of document.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })()"""
from playwright.async_api import Page as _Page
_evaluate = _Page.evaluate
async def _evaluate_icons(self, expression, arg=None):
    try: await _evaluate(self, ICON_AS_TEXT)
    except Exception: pass
    return await _evaluate(self, expression, arg)
_Page.evaluate = _evaluate_icons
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
NO_PUSH = "try { delete window.PushManager; } catch (e) {}"   # an iPhone in Safari: no Web Push until Saltwater Dashboard is on the Home Screen
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"

async def phone(b, name, extra="", ua=None, sw=False):
    ctx = await b.new_context(service_workers="allow" if sw else "block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                              timezone_id="America/Los_Angeles", **({"user_agent": ua} if ua else {}))
    await fresh_data(ctx); await DEV.route(ctx)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); }}" + extra)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs
async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
close = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
CHAT = """(() => { const c = document.querySelector('#crewCard'); return { kind: c.dataset.kind, hidden: c.hidden,
  msgs: [...c.querySelectorAll('#chList li[data-c]')].map(li => ({ who: li.querySelector('.chm b').textContent, when: li.querySelector('.chm small').textContent, x: li.querySelector('p').textContent,
    me: li.classList.contains('me'), going: (li.querySelector('.chgo') || {}).textContent || '', keep: !!li.querySelector('[data-keep]'), kept: !!li.querySelector('.chkd'), del: !!li.querySelector('[data-cdel]') })),
  top: c.querySelector('#chGoing').hidden ? '' : c.querySelector('#chGoing').textContent, kept: c.querySelector('#chKept').hidden ? [] : [...c.querySelectorAll('#chKeptList li')].map(li => li.querySelector('p').textContent),
  push: c.querySelector('#chPush').textContent.trim(), note: (c.querySelector('.chnote') || {}).textContent || '' }; })()"""
TOAST = "[...document.querySelectorAll('.toast, #toast')].map(x => x.textContent).join(' | ')"
NOTES = "navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.map(n => ({ title: n.title, body: n.body, tag: n.tag, url: n.data && n.data.url })))"
PUSH_BOOK = "caches.open('sfc-push').then(c => c.match('push.json')).then(r => r && r.json())"
SETTINGS = "#hset:not([hidden]), body:not(.hseton) > #setCard:not([hidden])"


async def wait_messages(pg, predicate, ms=9000):
    await patient.until(pg, f"document.querySelector('#chList') && ({CHAT}).msgs.{predicate}", ms)


async def open_chat(pg):
    await pg.evaluate("sfcT.chat.open()")
    # The open starts a read in the background. Wait for the interactive chat before returning it.
    await pg.wait_for_selector("#crewCard:not([hidden]) #chText")
    return await pg.evaluate(CHAT)


async def say(pg, text):
    await pg.fill("#chText", text); await pg.click("#chGo")
    await wait_messages(pg, f"some(m => m.me && m.x === {json.dumps(text)})")


async def join(pg):
    await pg.click("#cwJoin")
    await patient.until(pg, "!!document.querySelector('#cwLeave') && !!sfcT.chat.crews[0]?.mid")
    await pg.evaluate(close)


async def open_settings(pg):
    await pg.evaluate("document.querySelector('#btnSet').click()")
    await pg.wait_for_selector(SETTINGS)


async def close_settings(pg):
    await pg.evaluate("document.querySelector('#setClose').click()")
    await pg.wait_for_selector(SETTINGS, state="hidden")


async def wait_notifications(pg, predicate, ms=9000):
    notices = await patient.until(pg, f"({NOTES}).then(ns => ({predicate}) ? ns : null)", ms)
    return notices if notices is not None else await pg.evaluate(NOTES)


async def wait_server(ready, tries=40):
    for _ in range(tries):
        if ready(): return
        await asyncio.sleep(.25)


async def wait_pushes(n=1, tries=40):
    got = []
    for _ in range(tries):
        got += DEV.pushes()
        if len(got) >= n: break
        # Negative checks use the entire polling window to allow a push to arrive.
        await asyncio.sleep(.25)
    return got

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        kctx, kp, kerr = await phone(b, "Kyle", FAKE_PUSH, sw=True); bctx, bp, berr = await phone(b, "Testpal")
        await ready(kp)
        await kp.evaluate("document.querySelector('#crewNew').click()"); await kp.fill("#cwName", "Dana Point boys"); await kp.click("#cwMake"); await patient.until(kp, "!!document.querySelector('#cwLink')?.value")
        link = await kp.evaluate("document.querySelector('#cwLink').value")
        gcard = await kp.evaluate("({ chat: (document.querySelector('#cwChat') || {}).textContent || '', priv: document.querySelector('#crewCard').textContent })")
        check("group_card_has_chat_first", gcard["chat"].startswith("💬 Chat") and "messages after 14" in gcard["priv"], gcard)
        await kp.evaluate(close)
        await ready(bp, link); await join(bp)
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
        # Testpal: a toast, the Groups tab counts it, the chat shows who and when
        await ready(bp); await bp.evaluate("sfcT.chat.sync()")
        await patient.until(bp, f"({TOAST}).includes('Heading out at 5') && !document.querySelector('#grpDot').hidden")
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
        await kp.evaluate("sfcT.chat.tick()")
        await wait_messages(kp, "some(m => m.x.startsWith(\"I'll bring the 40s\"))")
        ch = await kp.evaluate(CHAT)
        check("reply_comes_in_while_the_chat_is_open", [m["x"] for m in ch["msgs"]] == ["Heading out at 5, sardines at the barge", "I'll bring the 40s. Meet at the fuel dock"] and ch["msgs"][1]["who"] == "Testpal", ch["msgs"])
        check("leader_can_delete_anyones", ch["msgs"][1]["del"], ch["msgs"])
        # Testpal deletes his own (two taps); gone for Kyle
        await bp.evaluate("[...document.querySelectorAll('#chList li.me [data-cdel]')].pop().click()")
        await bp.wait_for_selector("#chList li.me [data-cdel][data-armed='1']")
        armed = await bp.evaluate("[...document.querySelectorAll('#chList li.me [data-cdel]')].pop().textContent")
        await bp.evaluate("[...document.querySelectorAll('#chList li.me [data-cdel]')].pop().click()")
        await wait_messages(bp, "every(m => !m.me)")
        ch_b = await bp.evaluate(CHAT); await kp.evaluate("sfcT.chat.tick()")
        await wait_messages(kp, "every(m => !m.x.startsWith(\"I'll bring the 40s\"))")
        ch = await kp.evaluate(CHAT)
        stored = await kp.evaluate("sfcT.chat.list().map(m => m.x)")
        check("sender_deletes_for_everyone", "Tap again" in armed and len(ch_b["msgs"]) == 1 and [m["x"] for m in ch["msgs"]] == ["Heading out at 5, sardines at the barge"], {"armed": armed, "b": ch_b["msgs"], "k": ch["msgs"]})
        check("deleted_drops_from_an_open_chat_and_storage_without_reopening", stored == ["Heading out at 5, sardines at the barge"], stored)
        # a name typed into a message can't pass for someone else: the member list's name shows
        await bp.evaluate("localStorage.setItem('sfc.crewMe', JSON.stringify('Kyle'))"); await say(bp, "Meet at the fuel dock at 4")
        await bp.evaluate("localStorage.setItem('sfc.crewMe', JSON.stringify('Testpal'))")
        await kp.evaluate("sfcT.chat.tick()")
        await wait_messages(kp, "some(m => m.x.startsWith('Meet at the fuel dock'))")
        ch = await kp.evaluate(CHAT)
        fake = [m for m in ch["msgs"] if m["x"].startswith("Meet at the fuel dock")]
        check("sender_name_comes_from_the_member_list", fake and fake[0]["who"] == "Testpal", fake)

        # 14 days: a message 13 days old shows ⏳; Keep saves a copy that outlives the server's delete
        DEV.days_later(-13); await open_chat(bp); await say(bp, "Kelp edge off the Point, 25 fathoms"); DEV.days_later(13)
        # (a message written 13 days ago arrived on Kyle's phone back then: he starts from the chat as the server has it)
        await kp.evaluate("localStorage.removeItem('sfc.crewChat')"); await open_chat(kp)
        await wait_messages(kp, "some(m => m.x.startsWith('Kelp edge'))")
        ch = await kp.evaluate(CHAT)
        old = [m for m in ch["msgs"] if m["x"].startswith("Kelp edge")]
        check("message_with_2_days_left_shows_when_it_goes", old and old[0]["going"].startswith("⏳ goes ") and "1 message" in ch["top"] and "next 2 days" in ch["top"] and old[0]["keep"], {"old": old, "top": ch["top"]})
        await kp.evaluate("[...document.querySelectorAll('#chList li')].find(li => li.textContent.includes('Kelp edge')).querySelector('[data-keep]').click()")
        await patient.until(kp, "!document.querySelector('#chKept').hidden")
        ch = await kp.evaluate(CHAT)
        check("keep_saves_a_copy", ch["kept"] == ["Kelp edge off the Point, 25 fathoms"] and any(m["kept"] for m in ch["msgs"]), ch)
        bk = await kp.evaluate("sfcT.chat.out()")
        check("kept_messages_and_delete_tokens_go_in_backups", any(k.get("x", "").startswith("Kelp edge") for k in bk.get("kept", {}).get(gid, [])) and len(bk.get("dels", {})) >= 1, {"kept": bk.get("kept"), "dels": len(bk.get("dels", {}))})
        await kp.evaluate("(() => { const s = localStorage.setItem.bind(localStorage); window.__full = true; localStorage.setItem = (k, v) => { if (window.__full && k === 'sfc.crewKept') throw new DOMException('full', 'QuotaExceededError'); return s(k, v); }; })()")
        await kp.evaluate("[...document.querySelectorAll('#chList li')].find(li => li.textContent.includes('Heading out')).querySelector('[data-keep]').click()")
        await patient.until(kp, f"({TOAST}).includes('Not saved')")
        t = await kp.evaluate("[...document.querySelectorAll('.toast, #toast')].map(x => x.textContent).join(' | ')")
        await kp.evaluate("window.__full = false")
        check("keep_on_a_full_phone_says_it_failed", "Not saved" in t and "Kept on this phone" not in t, t)
        kelp_id = await kp.evaluate("sfcT.chat.list().find(m => m.x.startsWith('Kelp edge')).id"); before = [k for k in DEV.dump()[gid] if k.startswith("c:")]
        DEV.days_later(2)   # the server's daily sweep: 15 days on, it's gone
        await wait_server(lambda: not any(k.endswith(":" + kelp_id) for k in DEV.dump()[gid] if k.startswith("c:")))
        dump = DEV.dump()[gid]; left = [k for k in dump if k.startswith("c:")]
        await open_chat(kp)
        await wait_messages(kp, "every(m => !m.x.startsWith('Kelp edge'))")
        ch = await kp.evaluate(CHAT)
        check("server_deletes_after_14_days", len(left) == len(before) - 1 and not any(k.endswith(":" + kelp_id) for k in left), {"before": len(before), "left": left})
        check("kept_copy_stays_on_the_phone", not any(m["x"].startswith("Kelp edge") for m in ch["msgs"]) and ch["kept"] == ["Kelp edge off the Point, 25 fathoms"], ch)
        DEV.days_later(-2)

        # notifications on: the server gets Kyle's push address; the page leaves the group's key for the service worker
        await kp.evaluate(close); await kctx.grant_permissions(["notifications"], origin=ORIGIN)
        await kp.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready)")
        ch = await open_chat(kp)
        await kp.evaluate("document.querySelector('[data-push=on]').click()")
        await kp.wait_for_selector("#chPush [data-push=mute]:enabled")
        await patient.until(kp, f"({PUSH_BOOK}).then(b => b?.g[{json.dumps(gid)}]?.ms)")
        ch = await kp.evaluate(CHAT); w = {k: v for k, v in DEV.dump()[gid].items() if k.startswith("w:")}
        book = await kp.evaluate(PUSH_BOOK)
        check("turn_on_registers_the_phone_with_the_group", len(w) == 1 and list(w.values())[0]["e"] == EP and "Notifications on" in ch["push"], {"w": w, "push": ch["push"]})
        check("service_worker_gets_the_group_key", book and book["g"].get(gid, {}).get("n") == "Dana Point boys" and book.get("w") is True and "Testpal" in json.dumps(book["g"][gid].get("ms", {})), book)
        served = await kp.evaluate("fetch('push.json', { cache: 'no-store' }).then(r => r.status)")
        check("group_keys_never_served_as_a_web_address", served == 404, served)
        DEV.pushes()
        # Testpal writes: one push, encrypted for Kyle's phone only, carrying the scrambled message
        await open_chat(bp); await say(bp, "Fish on! Yellows on the surface iron")
        got = await wait_pushes()
        pl = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
        hd = got[0]["headers"] if got else {}
        check("push_goes_to_kyles_phone", len(got) == 1 and got[0]["path"] == "/__push/kyle" and hd.get("content-encoding") == "aes128gcm" and hd.get("authorization", "").startswith("vapid t="), got and got[0]["headers"])
        check("push_opens_to_the_scrambled_message", pl.get("g") == gid and pl.get("k") == "chat" and pl.get("ct") and "Fish on" not in json.dumps(pl), pl)
        # delivered to the service worker: the notification says who said what
        cdp = await kctx.new_cdp_session(kp); regs = []; registered = asyncio.Event()
        def record_registrations(event):
            regs.extend(event.get("registrations", []))
            if any(r.get("scopeURL", "").startswith(ORIGIN) for r in regs):
                registered.set()
        cdp.on("ServiceWorker.workerRegistrationUpdated", record_registrations)
        await cdp.send("ServiceWorker.enable")
        try: await asyncio.wait_for(registered.wait(), 9)
        except asyncio.TimeoutError: pass
        rid = next((r["registrationId"] for r in regs if r.get("scopeURL", "").startswith(ORIGIN)), None)
        if rid:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(pl)})
            await wait_notifications(kp, "ns.some(n => n.body.includes('Fish on!'))")
        ns = await kp.evaluate(NOTES)
        check("notification_says_who_said_what", any(n["title"] == "💬 Dana Point boys" and n["body"] == "Testpal: Fish on! Yellows on the surface iron" and n["url"].endswith(f"#chat={gid}") for n in ns), {"rid": rid, "ns": ns})
        if rid:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(pl)})
            await wait_notifications(kp, "ns.some(n => n.title.endsWith(' · 2 new'))")
        ns = await kp.evaluate(NOTES); chats = [n for n in ns if n["tag"] == f"chat:{gid}"]
        check("a_groups_chat_is_one_notification_that_counts", len(chats) == 1 and chats[0]["title"] == "💬 Dana Point boys · 2 new", chats)
        # Dec 25: spots shared in the chat (friends.js, sfcChatShareStart): how many, never their names or places, nor the line for older versions
        await bp.evaluate("sfcT.as.mark({ name: 'Test ledge', lat: 33.3, lon: -117.9, type: 'pin', t: new Date().toISOString() })"); await bp.click("#chPlus"); await bp.click("[data-sh=s]"); await bp.click("#shList [data-i]"); await bp.click("#shNext")
        # Send ignores taps during the first second after the recipient list has settled.
        await patient.until(bp, """(() => {
          const send = document.querySelector('#shSend');
          if (!send || send.disabled) { window.shareReadyButton = null; return false; }
          if (send !== window.shareReadyButton) {
            window.shareReadyButton = send; window.shareReadyAt = performance.now();
          }
          return performance.now() - window.shareReadyAt >= 1000;
        })()""")
        await bp.click("#shSend")
        await wait_messages(bp, "some(m => m.x.includes('Shared 1 spot'))", 20000)
        got = await wait_pushes(); sp = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
        if rid and sp:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(sp)})
            await wait_notifications(kp, "ns.some(n => n.body.includes('Shared 1 spot'))")
        ns = await kp.evaluate(NOTES); check("shared_spots_notification_says_how_many", any(n["body"] == "Testpal: Shared 1 spot" for n in ns) and "ledge" not in json.dumps(ns), ns)
        await bp.click("#chList li:last-child [data-cdel]"); await bp.click("#chList li:last-child [data-cdel]")
        await wait_messages(bp, "every(m => !m.x.includes('Shared 1 spot'))")
        # a hot bite buzzes; a spot doesn't; your own never
        DEV.pushes()
        await bp.evaluate(close)
        has_tell = await bp.evaluate("typeof sfcT.tellAt === 'function'")
        if has_tell:
            await bp.evaluate("sfcT.tellAt(33.43, -117.71)")
            await bp.select_option("#cwSp", "Yellowtail"); await bp.fill("#cwN", "3"); await bp.fill("#cwNote", "surface iron, blue and white"); await bp.click("#cwSend"); await bp.wait_for_selector("#cwLeave")
            got = await wait_pushes(); bpl = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
            check("hot_bite_buzzes", len(got) == 1 and bpl.get("k") == "bite" and bpl.get("ct"), bpl)
            first_bite_tag = json.dumps(f"bite:{gid}:{bpl.get('id', 'x')}")
            if rid and bpl:
                await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(bpl)})
                ns = await wait_notifications(kp, f"ns.some(n => n.tag === {first_bite_tag})", 20000)
            else:
                ns = await kp.evaluate(NOTES)
            check("bite_notification_reads_right", any(n["title"] == "🔥 Dana Point boys" and n["body"] == "Testpal: Yellowtail ×3 · surface iron, blue and white" and f"#bite={gid}:" in n["url"] for n in ns), ns)
            if rid and bpl:
                await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps({**bpl, "id": "another-bite-01"})})
                ns = await wait_notifications(kp, f"ns.some(n => n.tag === {first_bite_tag}) && ns.some(n => n.tag.endsWith('another-bite-01'))", 20000)
            else:
                ns = await kp.evaluate(NOTES)
            check("each_hot_bite_keeps_its_own_notification", len([n for n in ns if n["tag"].startswith(f"bite:{gid}:")]) == 2, [n["tag"] for n in ns])
            await bp.evaluate(close); await bp.evaluate("sfcT.tellAt(33.44, -117.72)"); await bp.wait_for_selector("#cwKind")
            await bp.evaluate("document.querySelector('#cwKind [data-k=spot]').click()"); await bp.fill("#cwSpot", "Kelp corner"); await bp.click("#cwSend"); await bp.wait_for_selector("#cwLeave")
            got = await wait_pushes(tries=8); check("a_spot_doesnt_buzz", not got, got)
        else: check("hot_bite_buzzes", False, "sfcT.tellAt missing")
        await open_chat(kp); DEV.pushes(); await say(kp, "On my way"); got = await wait_pushes(tries=8)
        check("never_your_own", not got, got)
        # mute with no signal says the group finds out later; with signal the address goes and Testpal's next message doesn't buzz
        await DEV.offline(kctx); await kp.evaluate("document.querySelector('[data-push=mute]').click()")
        await kp.wait_for_selector("#chPush [data-push=unmute]:enabled")
        await patient.until(kp, f"({TOAST}).includes('finds out when you have signal')")
        t = await kp.evaluate("[...document.querySelectorAll('.toast, #toast')].map(x => x.textContent).join(' | ')")
        check("mute_with_no_signal_says_so", "finds out when you have signal" in t, t)
        await DEV.offline(kctx, False); await kp.evaluate("document.querySelector('[data-push=unmute]').click()"); await kp.wait_for_selector("#chPush [data-push=mute]:enabled")
        await patient.until(kp, f"({TOAST}).includes('are on')")
        # mute the group: the address goes; Testpal's next message doesn't buzz
        await kp.evaluate("document.querySelector('[data-push=mute]').click()"); await kp.wait_for_selector("#chPush [data-push=unmute]:enabled")
        await wait_server(lambda: not any(k.startswith("w:") for k in DEV.dump()[gid]))
        w = [k for k in DEV.dump()[gid] if k.startswith("w:")]; ch = await kp.evaluate(CHAT)
        check("mute_takes_the_address_back", not w and "Muted" in ch["push"], {"w": w, "push": ch["push"]})
        if await bp.evaluate("document.querySelector('#crewCard').dataset.kind !== 'chat'"):
            await open_chat(bp)
        await say(bp, "Anyone at the 14?")
        got = await wait_pushes(tries=8); check("muted_means_no_buzz", not got, got)
        await kp.evaluate("document.querySelector('[data-push=unmute]').click()"); await kp.wait_for_selector("#chPush [data-push=mute]:enabled")
        await wait_server(lambda: any(k.startswith("w:") for k in DEV.dump()[gid]))
        check("unmute_registers_again", len([k for k in DEV.dump()[gid] if k.startswith("w:")]) == 1, "")
        # words off: the notification says only that something came in
        await kp.evaluate(close); await open_settings(kp)
        await kp.click("#setPushWords")
        await patient.until(kp, f"({PUSH_BOOK}).then(b => b?.w === false)")
        await close_settings(kp)
        await kp.evaluate("navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.forEach(n => n.close()))")
        if rid:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(pl)})
            await wait_notifications(kp, "ns.some(n => n.body === 'New message')")
        ns = await kp.evaluate(NOTES)
        check("words_off_keeps_the_words_in_the_app", any(n["title"] == "💬 Dana Point boys" and n["body"] == "New message" for n in ns), ns)
        await open_settings(kp); await kp.click("#setPushWords")
        await patient.until(kp, f"({PUSH_BOOK}).then(b => b?.w === true)")
        await close_settings(kp)
        # the phone drops the subscription on its own: said once, and the switch says to turn them back on
        await kp.evaluate("window.__sub = null; sfcT.chat.pushCheck()")
        t = await kp.evaluate("[...document.querySelectorAll('.toast, #toast')].map(x => x.textContent).join(' | ')")
        await open_settings(kp); lostb = await kp.evaluate("document.querySelector('#setPush').textContent")
        check("notifications_stopping_on_their_own_is_said", "Notifications stopped" in t and "Turn back on" in lostb, {"toast": t, "button": lostb})
        await kp.click("#setPush"); await kp.wait_for_selector("#setPush:enabled"); await close_settings(kp)
        # Settings: Turn off takes every address back and the service worker's copy of the keys
        await kp.evaluate(close); await open_settings(kp)
        st = await kp.evaluate("({ b: document.querySelector('#setPush').textContent, n: document.querySelector('#setPushNote').textContent })")
        check("settings_shows_notifications_on", "Turn off" in st["b"] and "On:" in st["n"], st)
        await kp.click("#setPush"); await kp.wait_for_selector("#setPush:enabled")
        w = [k for k in DEV.dump()[gid] if k.startswith("w:")]; book = await kp.evaluate("caches.open('sfc-push').then(c => c.match('push.json')).then(r => r ? 'there' : 'gone')")
        check("turn_off_takes_it_all_back", not w and book == "gone" and "Turn on" in await kp.evaluate("document.querySelector('#setPush').textContent"), {"w": w, "book": book})
        await close_settings(kp)
        # a tapped notification's link opens the chat
        await kp.evaluate(f"location.hash = '#chat={gid}'")
        await kp.wait_for_selector("#crewCard:not([hidden]) #chText")
        await wait_messages(kp, "some(m => m.x.includes('Fish on'))")
        ch = await kp.evaluate(CHAT); check("notification_link_opens_the_chat", ch["kind"] == "chat" and not ch["hidden"] and any("Fish on" in m["x"] for m in ch["msgs"]), ch["kind"])
        # leaving with kept messages says they go too
        await kp.evaluate(close); await kp.evaluate("document.querySelector('#chBack') ? 0 : sfcT.chat.open()"); await kp.wait_for_selector("#chBack", state="attached")
        await kp.evaluate("document.querySelector('#chBack').click()"); await kp.wait_for_selector("#cwLeave", state="attached")
        await kp.evaluate("document.querySelector('#cwLeave').click()"); await kp.wait_for_selector("#cwLeave[data-armed='1']", state="attached")
        lv = await kp.evaluate("(document.querySelector('#cwLeave') || {}).textContent || ''")
        check("leave_warns_kept_messages_go_too", "1 kept message go too" in lv or "kept message" in lv, lv)
        # leaving with no signal: the server hears on the next check with signal
        jctx, jp, jerr = await phone(b, "Joe"); await ready(jp, link); await join(jp)
        jmid = await jp.evaluate("sfcT.chat.crews[0].mid"); await DEV.offline(jctx)
        await jp.evaluate(f"document.querySelector('[data-crew=\"{gid}\"]').click()"); await jp.wait_for_selector("#cwLeave", state="attached")
        await jp.evaluate("document.querySelector('#cwLeave').click()")
        await jp.wait_for_selector("#cwLeave[data-armed='1']", state="attached")
        await jp.evaluate("document.querySelector('#cwLeave').click()")
        await patient.until(jp, "JSON.parse(localStorage['sfc.crewLeaving'] || '[]').length > 0")
        still = f"m:{jmid}" in DEV.dump()[gid]; await DEV.offline(jctx, False); await jp.evaluate("sfcT.chat.sync()")
        await wait_server(lambda: f"m:{jmid}" not in DEV.dump()[gid])
        check("leaving_with_no_signal_reaches_the_server_later", still and f"m:{jmid}" not in DEV.dump()[gid] and not jerr, {"still": still, "after": f"m:{jmid}" in DEV.dump()[gid], "err": jerr})
        await jctx.close()
        # phone-size look at a chat
        await kp.evaluate(close); await ready(kp); await open_chat(kp); await wait_messages(kp, "some(m => m.x.includes('Fish on'))")
        await kp.screenshot(path="/tmp/v230_chat.png")
        check("no_page_errors", not kerr and not berr, kerr + berr)

        # an iPhone in Safari (no Web Push): told to add Saltwater Dashboard to the Home Screen
        ictx, ip, ierr = await phone(b, "Brendan", NO_PUSH, ua=IPHONE)
        await ready(ip, link); await join(ip)
        ch = await open_chat(ip)
        await ip.evaluate(close); await open_settings(ip)
        sn = await ip.evaluate("({ hidden: document.querySelector('#setPush').hidden, n: document.querySelector('#setPushNote').textContent })")
        check("iphone_safari_told_to_add_to_home_screen", "Add to Home Screen" in ch["push"] and "Back up everything" in ch["push"] and "Restore a backup" in ch["push"] and sn["hidden"] and "Add to Home Screen" in sn["n"], {"chat": ch["push"], "set": sn})
        hctx, hp, herr = await phone(b, "Brendan", "Object.defineProperty(navigator, 'standalone', { get: () => true });" + FAKE_PUSH, ua=IPHONE)
        await ready(hp); await open_settings(hp)
        hs = await hp.evaluate("({ sec: !document.querySelector('#setGroup').hidden, b: !document.querySelector('#setPush').hidden, n: document.querySelector('#setPushNote').textContent })")
        check("home_screen_app_with_no_groups_has_the_switch_and_the_way_in", hs["sec"] and hs["b"] and "Back up everything" in hs["n"] and "Restore a backup" in hs["n"] and not herr, hs)
        await hctx.close()
        check("iphone_no_page_errors", not ierr, ierr)
        await b.close()

try: asyncio.run(run())
finally: DEV.close()
for k, v in out.items(): print(("PASS " if v == "PASS" else "") + k + ("" if v == "PASS" else ": " + v))
print(f"FAILED: {len(fails)}" if fails else "ALL PASS")
