"""v0.30: Friends (Kyle's requirement, approved Dec 12, 2026): add a fishing buddy once, then talk and share with that one person.
A friendship is a pair on the server (a group that only ever holds two: server/src/index.js); on the phone it's an entry in the
groups list marked pr: 1, shown only under Friends (web/friends.js). Phones against the group server's own code run here
(tools/crew_dev_server.mjs), which also stands in for the push service and can move its clock:
 1. Add a friend: Friends sits above Code groups; it asks for your name, makes a pair and opens the share menu with a #friend= link;
    the row waits with Send the link again and Cancel; with no signal it says so
 2. Accept: the card asks first (nothing joins before Accept; No thanks sends nothing); names on both phones, and name changes follow
 3. One link, one friend: used (409), expired (410: the server's clock moved 15 days), your own link, a friendship you're in,
    a second friend with the same name
 4. Chat both ways, counted on the Friends list and Home's tile; none in the iPhone app
 5. Tell friends or groups: friends first, then groups; one tap sends to several
 6. Live location to a friend
 7. A group started from two friends: the invite goes inside each pair; one joins, one (in the iPhone app) doesn't; what an old phone sees
 8. Remove from each side: "No longer friends", the saved chat stays, Clear
 9. Home: one conversation (a waiting link doesn't count) opens its chat in one tap
    and v0.29.1's Home: a friend's notification or link opened while Home is up shows in Groups (read only once it shows),
    a link opened cold has Home one step back, and Newest message on Home off keeps a friend's words and invites off Home
10. Notifications read "Testpal: ..." and open the chat; backup and restore carry a friend
11. 100 friends at most; no signal; never under Code groups; the switch off (CFG.friends = false, found in app.js as served, plain or minified)

    python3 tools/run_gate.py --only test_friends.py
"""
import asyncio, base64, json, re, sys, pathlib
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
ICON_AS_TEXT = """(root => { const M = { chat: '💬', hotbite: '🔥', mark: '📍', keep: '📌', hourglass: '⏳', alerts: '🔔', mute: '🔕', groups: '👥', live: '📡', mail: '📨', user: '👤', crown: '👑', friends: '🤝', alert: '⚠️' };
  for (const i of root.querySelectorAll('.ic')) { const k = [...i.classList].find(c => c.startsWith('ic-')); if (k && M[k.slice(3)] && !i.textContent) i.textContent = M[k.slice(3)]; } })"""
from playwright.async_api import Page as _Page
_evaluate = _Page.evaluate
async def _evaluate_icons(self, expression, arg=None):
    try: await _evaluate(self, ICON_AS_TEXT + "(document)")
    except Exception: pass
    return await _evaluate(self, expression, arg)
_Page.evaluate = _evaluate_icons
ORIGIN = "{0.scheme}://{0.netloc}".format(urlsplit(BASE))
DEV = DevServer()
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {json.dumps(detail, default=str)[:700]}"
    if not ok: fails.append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else ": " + out[name][5:]), flush=True)
    with open("/tmp/test_friends.log", "a") as f: f.write(("PASS " if ok else "FAIL ") + name + ("" if ok else ": " + out[name][5:]) + "\n")   # the gate prints only a failing test's last lines
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
b64u = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
unb64u = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
ON = r"(?:true|!0)"
FRIENDS_OFF = (r"friends:\s*" + ON, "friends:false")   # CFG.friends in app.js as served (the deploy minifies it to friends:!0)

KPRIV = ec.generate_private_key(ec.SECP256R1()); KPUB = KPRIV.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
KAUTH = bytes(range(7, 23))
def hkdf(salt, ikm, info, n): return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)
def open_push(body):   # RFC 8291, the receiving side (as in test_v230_chat.py)
    salt, idlen = body[:16], body[20]; as_pub = body[21:21 + idlen]; ct = body[21 + idlen:]
    shared = KPRIV.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub))
    ikm = hkdf(KAUTH, shared, b"WebPush: info\x00" + KPUB + as_pub, 32)
    pt = AESGCM(hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12), ct, None).rstrip(b"\x00")
    return pt[:-1]
EP = DEV.base + "/__push/kyle"
FAKE_PUSH = """(() => { const P = window.PushManager && PushManager.prototype; if (!P) return;
  P.getSubscription = async function () { return window.__sub || null; };
  P.subscribe = async function (o) { const k = new Uint8Array(o.applicationServerKey);
    window.__sub = { endpoint: %(ep)s, options: { applicationServerKey: k.buffer }, toJSON() { return { endpoint: %(ep)s, keys: { p256dh: %(p)s, auth: %(a)s } }; }, async unsubscribe() { window.__sub = null; return true; } };
    return window.__sub; }; })();""" % {"ep": json.dumps(EP), "p": json.dumps(b64u(KPUB)), "a": json.dumps(b64u(KAUTH))}
SHARE = "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { window.__copied = t; } } });" + "navigator.share = async o => { (window.__shared = window.__shared || []).push(o); }; navigator.canShare = () => true;"   # the phone's share menu: what was handed to it
# the iPhone app wrapper (native.js's SFCN.on): no chat there. Anything else it would do goes to a no-op.
NO_PUSH = "try { delete window.PushManager; } catch (e) {}"   # an iPhone in Safari (no Web Push until it's on the Home Screen): iosTab() in app.js
SAFARI = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
IPHONE_APP = """(() => { const N = { on: true, site: %s, share: async o => { (window.__shared = window.__shared || []).push(o); } };
  const P = new Proxy(N, { get: (t, k) => (k in t ? t[k] : async () => null), set: () => true });
  Object.defineProperty(window, 'SFCN', { get: () => P, set: () => {}, configurable: false }); })();""" % json.dumps(BASE)

async def phone(b, name=None, extra="", sw=False, patch=None, seed="", ua=None):
    ctx = await b.new_context(service_workers="allow" if sw else "block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, **({"user_agent": ua} if ua else {}),
                              timezone_id="America/Los_Angeles", geolocation={"latitude": 33.45, "longitude": -117.72, "accuracy": 8}, permissions=["geolocation"])
    await fresh_data(ctx); await DEV.route(ctx)
    me = f"localStorage.setItem('sfc.crewMe', JSON.stringify({json.dumps(name)}));" if name else ""
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); {me}{seed} }}" + SHARE + extra)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
    pg.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and open("/tmp/test_friends.log", "a").write(f"CONSOLE {name}: {m.text[:300]}\n"))
    if patch:
        async def served(route):
            resp = await route.fetch(); body = await resp.text()
            for pat, to in patch:
                body, n = re.subn(pat, to, body, count=1)
                if n != 1: errs.append(f"switch not found in app.js as served: {pat}")
            await route.fulfill(response=resp, body=body)
        await pg.route("**/app.js", served)
    return ctx, pg, errs
async def shown(pg, selector):
    await pg.wait_for_selector(selector, state="attached", timeout=12000)


async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html#groups", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
    if url and urlsplit(url).fragment.startswith(("friend=", "crew=")):
        await patient.until(pg, "!/^#(?:friend|crew)=/.test(location.hash)")


async def friend_ready(pg, gid):
    await pg.wait_for_function(
        """id => sfcT.friends.list().some(c => c.i === id)
          && !!document.querySelector('#crewCard[data-kind=friend]:not([hidden])')""",
        arg=gid,
        timeout=12000,
    )


async def open_friend_to_remove(pg, gid):
    await pg.evaluate("""id => {
        sfcT.friends.open(id);
        window.friendBeforeRefresh = document.querySelector('#frPosts');
    }""", gid)
    await patient.until(pg, "!window.friendBeforeRefresh?.isConnected && !!document.querySelector('#frRemove')")


async def gone_from_server(pg, gid):
    for _ in range(120):
        if members(gid) is None:
            return
        await pg.wait_for_timeout(100)


async def registration_ready(pg, registrations):
    for _ in range(120):
        if any(r.get("scopeURL", "").startswith(ORIGIN) for r in registrations):
            return
        await pg.wait_for_timeout(100)
async def groups(pg):   # the Groups section on screen
    await pg.evaluate("sfcT.home ? sfcT.home.go('groups') : document.querySelector('.tabs [data-tab=groups]').click()")
    await shown(pg, "#p-groups:not([hidden]), #hgrp:not([hidden])")
async def add_friend(pg):   # the Groups page (v0.36.8): with no groups yet, its empty card carries the Add a friend button
    await pg.evaluate("window.__shared = []")
    await pg.click("#friendAdd" if await pg.evaluate("(() => { const b = document.querySelector('#friendAdd'); return !!b && b.getClientRects().length > 0; })()") else "#hgrpAddFriend")
    await shown(pg, "#frMake")
async def sync(pg):
    await pg.evaluate("sfcT.crew.poll()")
close = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
TOAST = "document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent"
# A toast shown early in a fresh navigation can disappear before the chart finishes loading.
STARTUP_TOASTS = f"""(() => {{
  const shown = window.__startupToasts = [];
  const observeToast = () => {{
    const toast = document.querySelector('#toast');
    if (!toast) return false;
    const record = () => {{
      if (toast.hidden) return;
      const copy = toast.cloneNode(true);
      {ICON_AS_TEXT}(copy);
      if (shown.at(-1) !== copy.textContent) shown.push(copy.textContent);
    }};
    new MutationObserver(record).observe(toast, {{ childList: true, attributes: true, characterData: true, subtree: true }});
    record();
    return true;
  }};
  if (!observeToast()) {{
    const observer = new MutationObserver(() => {{ if (observeToast()) observer.disconnect(); }});
    observer.observe(document, {{ childList: true, subtree: true }});
  }}
}})()"""
SHARED = "(window.__shared || []).slice(-1)[0] || null"
ROWS = """[...document.querySelectorAll('#friendList li[data-f]')].map(li => ({ id: li.dataset.f, name: (li.querySelector('.frname') || {}).textContent || '', text: li.textContent.replace(/\\s+/g, ' ').trim(),
  wait: li.classList.contains('wait'), gone: li.classList.contains('gone'), btns: [...li.querySelectorAll('button')].map(x => x.textContent.trim()), last: (li.querySelector('.cwlast') || {}).textContent || '' }))"""
# Read the current card's icons and text together because a refresh can replace the card.
CARD = """(() => { const c = document.querySelector('#crewCard'); """ + ICON_AS_TEXT + """(c);
  return { hidden: c.hidden, kind: c.dataset.kind || '', title: (c.querySelector('.lf-head strong') || {}).textContent || '', text: c.textContent.replace(/\\s+/g, ' ').trim(),
  btns: [...c.querySelectorAll('button')].filter(x => !x.hidden).map(x => x.textContent.trim()), ids: [...c.querySelectorAll('[id]')].map(x => x.id) }; })()"""
CHAT = """(() => { const c = document.querySelector('#crewCard'); return { kind: c.dataset.kind, hidden: c.hidden, title: (c.querySelector('.lf-head strong') || {}).textContent || '',
  msgs: [...c.querySelectorAll('#chList li[data-c]')].map(li => ({ who: li.querySelector('.chm b').textContent, x: li.querySelector('p').textContent, join: !!li.querySelector('[data-gjoin]') })),
  send: !!c.querySelector('#chText'), text: c.textContent.replace(/\\s+/g, ' ').trim() }; })()"""
# v0.29.1's Home: where is the person, and can they see (and tap) a card? (as in test_home.py)
ST = "({ home: !document.querySelector('#home').hidden, sec: document.body.dataset.sec || '' })"
# v0.36.8: a long chat opens scrolled to its newest line, so VIS looks at the part on screen
VIS = """(sel => { const c = document.querySelector(sel); if (!c || c.hidden) return false; const r = c.getBoundingClientRect(); let inert = false;
  for (let e = c; e; e = e.parentElement) if (e.inert) inert = true;
  const top = Math.max(r.top, 0), hit = document.elementFromPoint(r.left + Math.min(r.width / 2, 60), top + Math.min((r.bottom - top) / 2, 30)); return !inert && !!hit && !!hit.closest(sel); })"""
# when the chat's unread mark is cleared (sfc.chatSeen is written), was the chat already on screen, Home out of the way?
SPY = """(() => { const set = Storage.prototype.setItem; window.__seen = [];
  Storage.prototype.setItem = function (k, v) { if (k === 'sfc.chatSeen' && document.body) window.__seen.push({ home: !document.getElementById('home').hidden, sec: document.body.dataset.sec || '' }); return set.call(this, k, v); }; })()"""
SW_OPEN = "(h => navigator.serviceWorker.dispatchEvent(new MessageEvent('message', { data: { sfc: 'open', url: location.origin + location.pathname + h } })))"
pathlib.Path("/tmp/v032").mkdir(exist_ok=True)   # v0.32's screenshots, for the owner (not checks)
# v0.32: the frame of v0.31's pages: the bottom bar's Groups badge, the map's chat bubble and its badge (0 when hidden)
BADGE = "(sel => { const d = document.querySelector(sel + ' .hbadge'); return d && !d.hidden ? d.textContent : ''; })"
# a friend screen at 390x844 with an iPhone's home strip (a stand-in: --safe-b set to the 34 px an iPhone asks for; headless Chrome has no
# safe area): everything scrolled to its end, the lowest button or box must end above the bar (when it shows) and above the strip
GEOM = """(sel => { document.documentElement.style.setProperty('--safe-b', '34px');
  const root = document.querySelector(sel); if (!root || root.hidden) return null;
  for (const e of [root, ...root.querySelectorAll('*')]) if (e.scrollHeight > e.clientHeight + 1) e.scrollTop = e.scrollHeight;
  for (let e = root.parentElement; e; e = e.parentElement) if (e.scrollHeight > e.clientHeight + 1) e.scrollTop = e.scrollHeight;
  const vis = [...root.querySelectorAll('button, input, textarea')].filter(x => { const r = x.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(x).visibility !== 'hidden'; });
  const last = vis.reduce((a, x) => (!a || x.getBoundingClientRect().bottom > a.getBoundingClientRect().bottom ? x : a), null);
  const bar = document.querySelector('#hbar'), barUp = !!bar && !bar.hidden, barTop = barUp ? bar.getBoundingClientRect().top : innerHeight;
  return { bottom: last ? Math.round(last.getBoundingClientRect().bottom) : null, what: last ? (last.id || last.textContent.trim().slice(0, 30)) : '', limit: Math.min(barTop, innerHeight - 34), bar: barUp, h: innerHeight }; })"""
GEOM_OFF = "document.documentElement.style.removeProperty('--safe-b')"
def clear_of_bar(g): return bool(g) and g["bottom"] is not None and g["bottom"] <= g["limit"]
CREWLIST = "[...document.querySelectorAll('#crewList [data-crew]')].map(b => b.dataset.crew)"
def link_data(url):
    m = re.search(r"#friend=([\w-]+)", url or ""); return json.loads(unb64u(m.group(1))) if m else {}
def members(gid):   # how many phones the server has in a group (None: no such group, or a pair that ended: only its tombstone is left)
    d = DEV.dump().get(gid); return None if not d or (d.get("meta") or {}).get("ended") else len([k for k in d if k.startswith("m:")])
def ended(gid):   # the server's tombstone for an ended pair: only when it ended and its phones' token hashes, nothing else
    d = DEV.dump().get(gid) or {}; m = d.get("meta") or {}
    return list(d) == ["meta"] and sorted(m) == ["ended", "hs"]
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
        kctx, kp, kerr = await phone(b, None, FAKE_PUSH, sw=True); bctx, bp, berr = await phone(b, None); pctx, pp, perr = await phone(b, "Pat")
        mctx, mp, merr = await phone(b, "Max", IPHONE_APP)
        await ready(kp); await groups(kp)

        # ---- 1. add a friend ----
        sec = await kp.evaluate("""(() => { const f = document.querySelector('#friendSec'), g = document.querySelector('#crewSec .grphead');
          return { shown: !!f && !f.hidden && f.offsetParent !== null, above: !!f && !!g && !!(f.compareDocumentPosition(g) & Node.DOCUMENT_POSITION_FOLLOWING), head: f ? f.querySelector('h2').textContent : '', add: (document.querySelector('#friendAdd') || {}).textContent || '', empty: !!document.querySelector('#hgrpAddFriend') && document.querySelector('#hgrpAddFriend').getClientRects().length > 0 }; })()""")
        check("friends_above_code_groups", (sec["shown"] and sec["above"] or sec.get("empty")) and "Friends" in sec["head"] and "Add a friend" in sec["add"], sec)   # v0.36.8: no groups yet, the Groups page shows its empty card, which carries Add a friend
        await DEV.offline(kctx); await add_friend(kp)
        c = await kp.evaluate(CARD)
        check("add_asks_for_your_name", "cwMe" in c["ids"] and not c["hidden"], c)
        await kp.fill("#cwMe", "Kyle"); await patient.hear(kp); await kp.click("#frMake")
        t = await patient.heard(kp, 'signal'); n = await kp.evaluate("sfcT.friends.list().length")
        check("adding_with_no_signal_says_so", "signal" in t and n == 0, {"toast": t, "n": n})
        await DEV.offline(kctx, False)
        await patient.until(kp, "navigator.onLine")
        await kp.click("#frMake"); await patient.until(kp, SHARED)
        sh = await kp.evaluate(SHARED); L1 = (sh or {}).get("url", ""); d1 = link_data(L1)
        await kp.screenshot(path="/tmp/v032/add_friend_link.png")
        g = await kp.evaluate(GEOM + "('#crewCard')"); await kp.evaluate(GEOM_OFF)
        check("v032_link_screen_clear_of_the_bar_and_home_strip", clear_of_bar(g), g)
        check("share_menu_gets_the_friend_link", sh and "Add me on Saltwater Dashboard" in sh.get("text", "") and "update the app" in sh.get("text", "") and "#friend=" in L1 and d1.get("f") == "Kyle" and d1.get("i") and d1.get("k") and d1.get("j"), sh)
        pid = d1.get("i")
        check("server_has_a_pair_of_one", members(pid) == 1 and '"max": 2' in json.dumps(DEV.dump()[pid]["meta"]), DEV.dump().get(pid, {}).get("meta"))
        await kp.evaluate(close); rows = await kp.evaluate(ROWS)
        check("row_waits_with_send_again_and_cancel", len(rows) == 1 and rows[0]["wait"] and "Waiting" in rows[0]["text"] and "Send the link again" in rows[0]["btns"] and "Cancel" in rows[0]["btns"], rows)
        await kp.evaluate("window.__shared = []; [...document.querySelectorAll('#friendList button')].find(x => x.textContent.includes('Send the link again')).click()"); await patient.until(kp, SHARED)
        again = await kp.evaluate(SHARED)
        check("send_again_shares_the_same_link", again and again.get("url") == L1, again)
        check("never_under_code_groups", pid not in await kp.evaluate(CREWLIST) and "Kyle" not in await kp.evaluate("document.querySelector('#crewList').textContent"), await kp.evaluate(CREWLIST))

        # ---- 2. accept, decline ----
        await ready(pp, L1); c = await pp.evaluate(CARD)
        check("accept_card_asks_first", c["kind"] == "friendAsk" and "Kyle wants to be friends on Saltwater Dashboard" in c["text"] and "Accept" in c["btns"] and "No thanks" in c["btns"], c)
        check("nothing_joined_before_accept", members(pid) == 1 and not await pp.evaluate("sfcT.friends.list().length"), members(pid))
        await pp.click("#frNo"); await shown(pp, '#crewCard[hidden]')
        check("no_thanks_sends_nothing", members(pid) == 1 and not await pp.evaluate("sfcT.friends.list().length") and await pp.evaluate("document.querySelector('#crewCard').hidden"), members(pid))
        await ready(bp, L1); c = await bp.evaluate(CARD)
        check("accept_asks_for_your_name", "cwMe" in c["ids"], c["ids"])
        await bp.screenshot(path="/tmp/fr_accept.png")   # phone-size looks, for the owner (not checks)
        await bp.fill("#cwMe", "Testpal"); await bp.click("#frAccept"); await friend_ready(bp, pid)
        check("accepted_pair_holds_two", members(pid) == 2, members(pid))
        await groups(bp); rb = await bp.evaluate(ROWS)
        check("friend_lists_the_maker_by_name", len(rb) == 1 and rb[0]["name"] == "Kyle" and not rb[0]["wait"], rb)
        await sync(kp); rows = await kp.evaluate(ROWS)
        check("maker_learns_the_friends_name_on_sync", len(rows) == 1 and rows[0]["name"] == "Testpal" and not rows[0]["wait"], rows)
        check("maker_is_asked_is_this_who_you_sent_it_to", "Is this who you sent it to?" in rows[0]["text"] and "whatever they typed" in rows[0]["text"] and "Keep" in rows[0]["btns"] and "Remove" in rows[0]["btns"] and "💬 Chat" in rows[0]["btns"], rows)
        check("keep_card_on_the_website_says_chat_is_open_to_ask_who_it_is", "chat is open so you can ask who it is" in rows[0]["text"] and "text or a call" not in rows[0]["text"], rows[0]["text"])
        await kp.evaluate(f"document.querySelector('#friendList li[data-f=\"{pid}\"] [data-fkeep]').click()"); await shown(kp, '#friendList [data-fchat]')
        rows = await kp.evaluate(ROWS)
        check("keep_makes_them_a_friend", rows and "Is this who" not in rows[0]["text"] and "💬 Chat" in rows[0]["btns"], rows)
        async with bp.expect_response(lambda r: r.url.endswith('/members/me/name') and r.ok):
            await bp.evaluate("(() => { const f = document.querySelector('#setMe'); f.value = 'Ben'; f.dispatchEvent(new Event('change')); })()")
        await sync(kp); n1 = (await kp.evaluate(ROWS))[0]["name"]
        async with bp.expect_response(lambda r: r.url.endswith('/members/me/name') and r.ok):
            await bp.evaluate("(() => { const f = document.querySelector('#setMe'); f.value = 'Testpal'; f.dispatchEvent(new Event('change')); })()")
        await sync(kp); n2 = (await kp.evaluate(ROWS))[0]["name"]
        check("names_follow_name_changes", n1 == "Ben" and n2 == "Testpal", [n1, n2])

        # ---- 3. one link, one friend ----
        await ready(pp, L1); await patient.hear(pp); await pp.click("#frAccept")
        t = await patient.heard(pp, 'already used')
        check("used_link_says_so", "This friend link was already used. Ask for a new one." in t and not await pp.evaluate("sfcT.friends.list().length") and members(pid) == 2, t)
        await ready(bp, L1); c = await bp.evaluate(CARD)
        check("link_of_a_friendship_youre_in_opens_that_friend", c["kind"] == "friend" and "Kyle" in c["title"], c)
        await groups(kp); await add_friend(kp)
        if await kp.evaluate("!!document.querySelector('#frMake')"): await kp.click("#frMake")
        await patient.until(kp, SHARED); L2 = ((await kp.evaluate(SHARED)) or {}).get("url", ""); pid2 = link_data(L2).get("i")
        await ready(kp, L2); t = await kp.evaluate(TOAST)
        check("own_link_says_its_yours_to_send", "yours" in t.lower() and "send" in t.lower(), t)
        # expired: the server answers 410 only until its daily sweep deletes the pair (then 401, as for a cancelled link). The dev
        # server's alarms run at once when its clock moves, so the 410 is a routed stand-in answer, and the real server's 401 is checked after
        async def gone410(route): await route.fulfill(status=410, content_type="application/json", body='{"error":"expired"}')
        await pp.route("**/v1/crews/*/join", gone410)
        await ready(pp, L2); await patient.hear(pp); await pp.click("#frAccept"); t = await patient.heard(pp, 'friend link expired')
        await pp.unroute("**/v1/crews/*/join")
        check("expired_link_says_so", "This friend link expired. Ask for a new one." in t and not await pp.evaluate("sfcT.friends.list().length"), t)
        DEV.days_later(15)
        await ready(pp, L2); await patient.hear(pp); await pp.click("#frAccept"); t = await patient.heard(pp, 'expired or was cancelled')
        DEV.days_later(-15)
        check("swept_link_says_expired_or_cancelled", "This friend link expired or was cancelled. Ask for a new one." in t and not await pp.evaluate("sfcT.friends.list().length") and members(pid2) is None, t)
        await groups(kp); await sync(kp); rows = await kp.evaluate(ROWS); r2 = [r for r in rows if r["id"] == pid2]
        if r2 and any("Clear" in x or "Cancel" in x for x in r2[0]["btns"]):
            await kp.evaluate(f"[...document.querySelectorAll('#friendList li[data-f=\"{pid2}\"] button')].find(x => /Clear|Cancel/.test(x.textContent)).click()"); await gone_from_server(kp, pid2)
        check("an_expired_link_can_be_cleared", not [r for r in await kp.evaluate(ROWS) if r["id"] == pid2], await kp.evaluate(ROWS))
        # a second "Kyle" (Pat's phone, named Kyle for a moment): Testpal is asked before adding a double
        await pp.evaluate("localStorage.setItem('sfc.crewMe', JSON.stringify('Kyle'))"); await ready(pp); await groups(pp); await add_friend(pp)
        await pp.click("#frMake"); await patient.until(pp, SHARED); L3 = ((await pp.evaluate(SHARED)) or {}).get("url", ""); pid3 = link_data(L3).get("i")
        await ready(bp, L3); c = await bp.evaluate(CARD)
        check("same_name_asks_before_a_double", c["kind"] == "friendAsk" and "already have a friend called Kyle" in c["text"], c)
        await bp.click("#frNo"); await pp.evaluate("localStorage.setItem('sfc.crewMe', JSON.stringify('Pat'))")
        await ready(pp); await groups(pp); await pp.evaluate("[...document.querySelectorAll('#friendList button')].find(x => x.textContent.trim() === 'Cancel').click()"); await gone_from_server(pp, pid3)
        check("cancel_ends_the_waiting_link", members(pid3) is None and not await pp.evaluate("sfcT.friends.list().length"), members(pid3))

        # ---- 4. chat both ways ----
        await groups(kp); await kp.evaluate(f"document.querySelector('#friendList li[data-f=\"{pid}\"] [data-fchat]').click()"); await shown(kp, '#chText')
        ch = await kp.evaluate(CHAT)
        check("friend_chat_is_the_group_chat_card", ch["kind"] == "chat" and "Testpal" in ch["title"] and "deleted after 14 days" in ch["text"] and ch["send"], ch)
        await kp.fill("#chText", "Heading out at 5, want to come?"); await kp.click("#chGo"); await shown(kp, '#chGo:enabled')
        dump = json.dumps(DEV.dump()[pid])
        check("server_holds_no_words_or_names", "Heading out" not in dump and "Kyle" not in dump and "Testpal" not in dump, dump[:200])
        await bp.add_init_script(STARTUP_TOASTS)
        await ready(bp, BASE + "index.html"); await sync(bp)
        first_toast = "(window.__startupToasts || []).find(text => text.includes('Heading out at 5')) || ''"
        await patient.until(bp, first_toast); t = await bp.evaluate(first_toast)
        await bp.screenshot(path="/tmp/v032/home_unread_friend_words_on.png")
        check("v032_friend_message_toast_with_words_on_says_who_and_the_words", t.startswith("💬 Kyle: Heading out at 5") and "·" not in t, t)
        await bp.evaluate("sfcT.home.go('plan')"); await patient.until(bp, "document.body.dataset.sec === 'plan' && !document.querySelector('#hbar').hidden")
        bar = await bp.evaluate(BADGE + "('#hbar [data-bar=groups]')")
        check("v032_bottom_bars_groups_badge_counts_a_friends_message", bar == "1" and not await bp.evaluate("document.querySelector('#hbar').hidden"), bar)
        await bp.evaluate("sfcT.home.go('map')"); await shown(bp, '#hchat')
        bub = await bp.evaluate("(() => { const c = document.querySelector('#hchat'); return { shown: !!c && !c.hidden && c.offsetParent !== null, n: c ? (c.querySelector('.hbadge').hidden ? '' : c.querySelector('.hbadge').textContent) : '' }; })()")
        await bp.evaluate("document.querySelector('#toast').hidden = true"); await bp.screenshot(path="/tmp/v032/map_chat_badge.png")   # (the toast sits over the bubble)
        check("v032_maps_chat_bubble_shows_for_a_friend_only_phone_and_counts_the_message", bub["shown"] and bub["n"] == "1", bub)
        await bp.click("#hchat"); await shown(bp, '#friendSec')
        st = await bp.evaluate(ST); fsec = await bp.evaluate("(() => { const f = document.querySelector('#friendSec'); return !!f && !f.hidden && f.offsetParent !== null; })()")
        check("v032_chat_bubble_reaches_friends", st["sec"] == "groups" and not st["home"] and fsec, {"st": st, "friends": fsec})
        await bp.evaluate("sfcT.home.go('plan')"); await shown(bp, '#friendSec'); await bp.click('#hbar [data-bar="groups"]'); await patient.until(bp, "document.body.dataset.sec === 'plan' && !document.querySelector('#hbar').hidden")
        st = await bp.evaluate(ST); fsec = await bp.evaluate("(() => { const f = document.querySelector('#friendSec'); return !!f && !f.hidden && f.offsetParent !== null; })()")
        check("v032_bottom_bars_groups_button_reaches_friends", st["sec"] == "groups" and fsec, {"st": st, "friends": fsec})
        await bp.evaluate("sfcT.home.go('home')"); await patient.until(bp, "document.body.dataset.sec === 'home'")
        tile = await bp.evaluate("(() => { const t = document.querySelector('#tiles [data-go=groups]'); return { sub: t.querySelector('.htsub').textContent, dot: (t.querySelector('.hdot') || {}).textContent || '' }; })()")
        check("home_tile_counts_and_shows_a_friends_message", tile["dot"] == "1" and "Kyle" in tile["sub"] and "Heading out" in tile["sub"], tile)
        await groups(bp); rb = await bp.evaluate(ROWS)
        check("friends_list_counts_new_and_shows_the_newest", rb and "💬 1" in rb[0]["text"] and re.match(r"💬 (just now|\d+ min ago) · Kyle: Heading out", rb[0]["last"]) and "💬 Chat" in rb[0]["btns"], rb)
        await bp.evaluate("document.querySelector('#friendList [data-fchat]').click()"); await patient.until(bp, "document.querySelector('#chList li[data-c] p')?.textContent.includes('Heading out')")
        ch = await bp.evaluate(CHAT)
        check("friend_reads_it", [m["x"] for m in ch["msgs"]] == ["Heading out at 5, want to come?"] and ch["msgs"][0]["who"] == "Kyle", ch["msgs"])
        await bp.fill("#chText", "Yes! Meet at the fuel dock"); await bp.click("#chGo"); await shown(bp, '#chGo:enabled')
        await kp.evaluate("sfcT.chat.tick()"); ch = await kp.evaluate(CHAT)
        check("reply_comes_back", [m["x"] for m in ch["msgs"]] == ["Heading out at 5, want to come?", "Yes! Meet at the fuel dock"] and ch["msgs"][1]["who"] == "Testpal", ch["msgs"])
        await kp.screenshot(path="/tmp/fr_chat.png"); await kp.screenshot(path="/tmp/v032/friend_chat.png")
        g = await kp.evaluate(GEOM + "('#crewCard')"); await kp.evaluate(GEOM_OFF)
        check("v032_friend_chat_send_box_clear_of_the_bar_and_home_strip", clear_of_bar(g) and g["what"] in ("chGo", "chText", "chPlus"), g)   # (the + of Dec 25 is in the same row)
        # "Newest message on Home" off: a friend's message over Home says only that a message came, and from which friend (v0.31.1's rule, crewToastText)
        await bp.evaluate("localStorage.setItem('sfc.homeWords', 'false')"); await ready(bp, BASE + "index.html")   # (a fresh page: its chat was open just now)
        await bp.evaluate("sfcT.home.go('home')"); await patient.until(bp, "document.body.dataset.sec === 'home'")
        await kp.fill("#chText", "Bring the squid from the bait barge"); await kp.click("#chGo"); await shown(kp, '#chGo:enabled')
        await sync(bp); await patient.until(bp, f"({TOAST}).includes(\'New message from Kyle\')"); t = await bp.evaluate(TOAST); await bp.screenshot(path="/tmp/v032/home_unread_friend_words_off.png")
        tile = await bp.evaluate("document.querySelector('#tiles [data-go=groups] .htsub').textContent")
        check("v032_words_off_a_friends_message_toast_over_home_has_no_words", t == "💬 New message from Kyle" and "squid" not in tile.lower(), {"toast": t, "tile": tile})
        await bp.evaluate("localStorage.setItem('sfc.homeWords', 'true')")
        await bp.evaluate(close); await kp.evaluate(close)

        # ---- 9 (part). Home: exactly one conversation opens its chat (Testpal: one friend) ----
        await ready(bp, BASE + "index.html"); await bp.click('#tiles [data-go="groups"]'); await shown(bp, "#chList"); ch = await bp.evaluate(CHAT)
        check("one_friend_home_tile_opens_the_chat", ch["kind"] == "chat" and not ch["hidden"] and "Kyle" in ch["title"], ch)
        await bp.evaluate(close)

        # ---- a code group, and Max (the iPhone app) as Kyle's second friend ----
        await kp.evaluate("document.querySelector('#crewNew').click()"); await shown(kp, '#cwName')
        nf = await kp.evaluate(CARD)
        check("new_group_offers_add_friends", "Add friends" in nf["text"] and "Testpal" in nf["btns"], nf)
        await kp.fill("#cwName", "Dana Point boys"); await kp.click("#cwMake"); await shown(kp, '#cwLink')
        glink = await kp.evaluate("document.querySelector('#cwLink').value"); gid = await kp.evaluate("sfcT.chat.crews.find(c => !c.pr).i"); await kp.evaluate(close)
        await ready(pp, glink); await pp.click("#cwJoin"); await shown(pp, '#cwLeave'); await pp.evaluate(close)
        await groups(kp); await add_friend(kp); await kp.click("#frMake"); await patient.until(kp, SHARED)
        LM = ((await kp.evaluate(SHARED)) or {}).get("url", ""); pidm = link_data(LM).get("i"); await kp.evaluate(close)
        # (Pat now has one group and no friend; a waiting link of his own doesn't count as a conversation)
        await groups(pp); await add_friend(pp); await pp.click("#frMake"); await patient.until(pp, SHARED); await pp.evaluate(close)
        await ready(pp, BASE + "index.html"); await pp.click('#tiles [data-go="groups"]'); await shown(pp, "#chList"); ch = await pp.evaluate(CHAT)
        check("waiting_link_doesnt_count_as_a_conversation", ch["kind"] == "chat" and "Dana Point boys" in ch["title"], ch)
        await pp.evaluate(close)
        await ready(mp, LM); await mp.click("#frAccept"); await friend_ready(mp, pidm); await groups(mp)
        rm = await mp.evaluate(ROWS)
        check("iphone_app_has_friends_but_no_chat", rm and rm[0]["name"] == "Kyle" and not any("Chat" in x for x in rm[0]["btns"]), rm)
        await sync(kp); await groups(kp)
        await kp.evaluate("sfcT.tellAt(33.43, -117.71)"); await shown(kp, '#cwWhich')
        before_keep = await kp.evaluate("[...document.querySelectorAll('#cwWhich button')].map(x => x.textContent)"); await kp.evaluate(close)
        await kp.evaluate("document.querySelector('#crewNew').click()"); await shown(kp, '#cwName'); ng = await kp.evaluate(CARD); await kp.evaluate(close)
        check("until_keep_they_get_no_spots_location_or_group_invites", before_keep == ["👤 Testpal", "Dana Point boys"] and "Max" not in ng["btns"] and "Testpal" in ng["btns"], {"tell": before_keep, "new": ng["btns"]})
        await kp.evaluate("document.querySelector('#liveOpen').click()"); await shown(kp, '#lvFor')
        lk = await kp.evaluate("({ chips: [...document.querySelectorAll('#lvWhich button')].map(x => x.textContent), text: document.querySelector('#crewCard').textContent })"); await kp.evaluate(close)
        check("until_keep_the_live_location_picker_doesnt_list_them", lk["chips"] == ["👤 Testpal", "Dana Point boys"] and "Max" not in lk["text"], lk)
        await groups(kp); await kp.screenshot(path="/tmp/fr_check.png")
        await kp.evaluate(f"document.querySelector('#friendList li[data-f=\"{pidm}\"] [data-fkeep]').click()"); await shown(kp, '#friendList [data-fchat]')
        await groups(kp); await kp.screenshot(path="/tmp/fr_groups.png")

        # ---- 5. tell friends or groups ----
        await kp.evaluate(close); await groups(kp); await kp.screenshot(path="/tmp/v032/groups_friend_and_group.png")
        g = await kp.evaluate(GEOM + "(document.querySelector('#hgrp') ? '#hgrp' : '#sheet')"); await kp.evaluate(GEOM_OFF)   # (Dec 14: Groups is its own page when CFG.pages.groups is on)
        check("v032_groups_with_friends_clear_of_the_bar_and_home_strip", clear_of_bar(g), g)
        await kp.evaluate("sfcT.tellAt(33.43, -117.71)"); await shown(kp, '#cwWhich')
        tc = await kp.evaluate("({ title: document.querySelector('#crewCard .lf-head strong').textContent, chips: [...document.querySelectorAll('#cwWhich button')].map(x => x.textContent) })")
        check("tell_friends_or_groups_lists_friends_first", "Tell friends or groups" in tc["title"] and tc["chips"][:2] == ["👤 Testpal", "👤 Max"] and tc["chips"][2:] == ["Dana Point boys"], tc)
        await kp.screenshot(path="/tmp/fr_tell.png")
        await kp.evaluate("document.querySelectorAll('#cwWhich button').forEach(x => { if (x.classList.contains('on') !== x.textContent.includes('Testpal')) x.click(); })")
        await kp.evaluate("document.querySelector('#cwKind [data-k=spot]').click()"); await kp.fill("#cwSpot", "Kelp corner"); await patient.hear(kp); await kp.click("#cwSend")
        t = await patient.heard(kp, 'Sent to')
        await bp.evaluate(close); await bp.evaluate("localStorage.setItem('sfc.homeWords', 'false'); sfcT.home.go('home')"); await patient.until(bp, "document.body.dataset.sec === 'home'")
        await sync(bp); await patient.until(bp, f"({TOAST}).includes(\'New spot from Kyle\')"); ts = await bp.evaluate(TOAST); await bp.evaluate("localStorage.setItem('sfc.homeWords', 'true')")
        check("v032_words_off_a_friends_spot_toast_over_home_has_no_spot_name", ts == "📍 New spot from Kyle", ts)
        await bp.evaluate(f"sfcT.friends.open('{(await bp.evaluate('sfcT.friends.list()[0].i'))}')"); await shown(bp, '#frPosts li[data-p]'); fc = await bp.evaluate(CARD)
        check("spot_to_a_friend", "Sent to Testpal" in t and "Kelp corner" in fc["text"] and "Show" in fc["btns"] and "Save to my spots" in fc["btns"], {"toast": t, "card": fc})
        await bp.screenshot(path="/tmp/fr_friend.png")
        g = await bp.evaluate(GEOM + "('#crewCard')"); await bp.evaluate(GEOM_OFF)
        check("v032_friend_card_clear_of_the_bar_and_home_strip", clear_of_bar(g), g)
        check("friends_card_has_what_it_needs", fc["kind"] == "friend" and "💬 Chat" in " ".join(fc["btns"]) and "📡 Share my location" in fc["btns"] and "Remove friend" in fc["btns"] and "cwInv" not in fc["ids"] and "cwLeave" not in fc["ids"] and "cwMem" not in fc["ids"] and "cwLink" not in fc["ids"], fc)
        await bp.evaluate(close); await kp.evaluate(close)
        await kp.evaluate("sfcT.tellAt(33.44, -117.70)"); await shown(kp, '#cwWhich')
        await kp.evaluate("document.querySelectorAll('#cwWhich button').forEach(x => { if (x.classList.contains('on') !== (x.textContent.includes('Testpal') || x.textContent.includes('Dana'))) x.click(); })")
        lbl = await kp.evaluate("document.querySelector('#cwSend').textContent")
        await kp.select_option("#cwSp", "Yellowtail"); await kp.fill("#cwN", "3"); await patient.hear(kp); await kp.click("#cwSend"); t = await patient.heard(kp, 'Sent to')
        await sync(bp); await sync(pp)
        fb = await bp.evaluate("sfcT.friends.posts(sfcT.friends.list()[0].i).map(p => p.sp || p.n)"); gp = await pp.evaluate(f"sfcT.chat.crews.length && JSON.parse(localStorage.getItem('sfc.crewPosts'))['{gid}'].map(p => p.sp || p.n)")
        check("hot_bite_to_a_friend_and_a_group_in_one_go", "1 friend and 1 group" in lbl and "Yellowtail" in fb and gp and "Yellowtail" in gp and "Sent to" in t, {"label": lbl, "toast": t, "friend": fb, "group": gp})

        # ---- 6. live location to a friend ----
        await kp.evaluate(close); await kp.evaluate("document.querySelector('#liveOpen').click()"); await shown(kp, '#lvFor')
        lc = await kp.evaluate("[...document.querySelectorAll('#lvWhich button')].map(x => x.textContent)")
        check("live_picker_lists_friends_first", lc[:2] == ["👤 Testpal", "👤 Max"] and "Dana Point boys" in lc, lc)
        await kp.evaluate("document.querySelectorAll('#lvWhich button').forEach(x => { if (x.classList.contains('on') !== x.textContent.includes('Testpal')) x.click(); })")
        await kp.click("#lvGo"); await shown(kp, '.boat'); await kp.evaluate("sfcT.liveSend(true)")
        await bp.evaluate("sfcT.livePoll(true)")
        lv = await bp.evaluate("[...sfcT.LIVEPOS.values()].flat().map(x => x.n)")
        check("live_location_reaches_the_friend", lv == ["Kyle"], lv)
        await kp.evaluate(close); await kp.evaluate("document.querySelector('#liveOpen').click()"); await shown(kp, '#lvStop'); await kp.evaluate("document.querySelector('#lvStop') && document.querySelector('#lvStop').click()"); await kp.evaluate(close)

        # ---- 7. a group started from two friends ----
        await groups(kp); await kp.evaluate("document.querySelector('#crewNew').click()"); await shown(kp, '#cwName')
        await kp.fill("#cwName", "Squid crew"); await kp.evaluate("document.querySelectorAll('#cwFriends button').forEach(x => x.click())"); await kp.screenshot(path="/tmp/fr_newgroup.png"); await patient.hear(kp); await kp.click("#cwMake")
        t = await patient.heard(kp, 'Testpal'); sid = await kp.evaluate("sfcT.chat.crews.find(c => c.n === 'Squid crew').i"); await kp.evaluate(close)
        check("invites_go_to_the_picked_friends", "Testpal" in t and "Max" in t, t)
        await sync(bp); await sync(mp)
        await bp.evaluate("sfcT.friends.open(sfcT.friends.list()[0].i)"); await shown(bp, '[data-fjoin]'); fc = await bp.evaluate(CARD)
        check("friend_sees_the_invite_with_join", "Squid crew" in fc["text"] and "Join" in fc["btns"], fc)
        await mp.evaluate("sfcT.friends.open(sfcT.friends.list()[0].i)"); await shown(mp, '[data-fjoin]'); mc = await mp.evaluate(CARD)
        check("invite_reaches_the_iphone_app", "Squid crew" in mc["text"] and "Join" in mc["btns"], mc)
        await bp.evaluate("[...document.querySelectorAll('#crewCard button')].find(x => x.textContent.trim() === 'Join').click()"); await shown(bp, '#cwLeave')
        check("one_friend_joins_one_doesnt", members(sid) == 2 and await bp.evaluate(f"sfcT.chat.crews.some(c => c.i === '{sid}' && !c.pr)") and not await mp.evaluate(f"sfcT.chat.crews.some(c => c.i === '{sid}')"), members(sid))
        raw = await mp.evaluate(f"sfcT.chat.list('{pidm}').filter(m => m.g).map(m => ({{ by: m.by, x: m.x }}))")
        check("an_old_phone_sees_a_readable_invite", raw and raw[0]["x"].startswith("Join my code group “Squid crew” on Saltwater Dashboard:") and "#crew=" in raw[0]["x"], raw)
        await bp.evaluate(close); await bp.evaluate("sfcT.chat.open(sfcT.friends.list()[0].i)")
        await patient.until(bp, "document.querySelector('#chList')?.textContent.includes('Squid crew')")
        ch = await bp.evaluate(CHAT)
        check("chat_shows_the_invite_as_an_invite", any("Squid crew" in m["x"] for m in ch["msgs"]) and not any("#crew=" in m["x"] for m in ch["msgs"]), ch["msgs"])
        await bp.evaluate(close)

        # ---- 10. notifications and backups ----
        await ready(kp); await kctx.grant_permissions(["notifications"], origin=ORIGIN)
        await kp.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready)")
        await kp.evaluate(f"sfcT.chat.open('{pid}')"); await shown(kp, '[data-push=on]')
        await kp.evaluate("document.querySelector('[data-push=on]').click()")
        await shown(kp, "[data-push=mute]")
        book = await kp.evaluate("caches.open('sfc-push').then(c => c.match('push.json')).then(r => r && r.json())")
        check("push_book_marks_a_friend", book and book["g"].get(pid, {}).get("f") == 1 and book["g"][pid].get("n") == "Testpal", book and book["g"].get(pid))
        await kp.evaluate(close); DEV.pushes()
        await bp.evaluate(f"sfcT.chat.open('{pid}')"); await shown(bp, '#chText'); await bp.fill("#chText", "Fish on! Yellows on the iron"); await bp.click("#chGo")
        got = await wait_pushes(); pl = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
        cdp = await kctx.new_cdp_session(kp); regs = []
        cdp.on("ServiceWorker.workerRegistrationUpdated", lambda e: regs.extend(e.get("registrations", [])))
        await cdp.send("ServiceWorker.enable")
        await registration_ready(kp, regs)
        rid = next((r["registrationId"] for r in regs if r.get("scopeURL", "").startswith(ORIGIN)), None)
        if rid and pl:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(pl)})
            await patient.until(kp, "navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.length)")
        ns = await kp.evaluate("navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.map(n => ({ title: n.title, body: n.body, url: n.data && n.data.url })))")
        note = [n for n in ns if n["url"] and n["url"].endswith(f"#chat={pid}")]
        check("friend_notification_reads_name_colon_words", note and note[0]["body"] == "Testpal: Fish on! Yellows on the iron" and "Dana" not in note[0]["title"], {"pl": bool(pl), "rid": rid, "ns": ns})
        await kp.evaluate(f"location.hash = '#chat={pid}'"); await patient.until(kp, "[...document.querySelectorAll('#chList li[data-c] p')].some(p => p.textContent.includes('Fish on'))"); ch = await kp.evaluate(CHAT)
        check("tapping_it_opens_the_chat", ch["kind"] == "chat" and "Testpal" in ch["title"] and any("Fish on" in m["x"] for m in ch["msgs"]), ch)
        await kp.evaluate(close); await bp.evaluate(close)
        # a group invite from a friend reads as one in a notification and on Home, never as its link (which holds the group's key)
        await groups(bp); await bp.evaluate("document.querySelector('#crewNew').click()"); await shown(bp, '#cwName')
        await bp.fill("#cwName", "Bait run"); await bp.evaluate("document.querySelectorAll('#cwFriends button').forEach(x => { if (x.textContent === 'Kyle') x.click(); })")
        DEV.pushes(); await bp.click("#cwMake"); await shown(bp, '#cwLink'); await bp.evaluate(close)
        got = await wait_pushes(); ipl = json.loads(open_push(base64.b64decode(got[0]["body"]))) if got else {}
        NOTES = "navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.map(n => ({ title: n.title, body: n.body })))"
        await kp.evaluate("navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.forEach(n => n.close()))")
        if rid and ipl:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(ipl)})
            await patient.until(kp, "navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.length)")
        ns = await kp.evaluate(NOTES)
        check("invite_notification_reads_as_an_invite_not_a_link", any(n["body"] == "Testpal: 📨 Invite to “Bait run”" for n in ns) and not any("#crew=" in (n["body"] or "") for n in ns), {"pl": bool(ipl), "ns": ns})
        await kp.evaluate("localStorage.setItem('sfc.pushWords', 'false'); sfcT.chat.pushBook()")
        await kp.evaluate("navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.forEach(n => n.close()))")
        if rid and ipl:
            await cdp.send("ServiceWorker.deliverPushMessage", {"origin": ORIGIN, "registrationId": rid, "data": json.dumps(ipl)})
            await patient.until(kp, "navigator.serviceWorker.ready.then(r => r.getNotifications()).then(ns => ns.length)")
        ns = await kp.evaluate(NOTES)
        check("words_off_a_friends_notification_says_only_who", any(n["title"] == "💬 Friend" and n["body"] == "New message from Testpal" for n in ns), ns)
        await ready(kp, BASE + "index.html"); await sync(kp)
        tile = await kp.evaluate("document.querySelector('#tiles [data-go=groups] .htsub').textContent")
        await kp.evaluate("localStorage.setItem('sfc.pushWords', 'true')"); await ready(kp, BASE + "index.html")
        tile2 = await kp.evaluate("document.querySelector('#tiles [data-go=groups] .htsub').textContent"); await kp.screenshot(path="/tmp/fr_home_invite.png")
        check("invite_on_home_reads_as_an_invite_not_a_link", "#crew=" not in tile and "📨 Invite to “Bait run”" in tile2 and "#crew=" not in tile2, [tile, tile2])
        # Settings › Newest message on Home off (v0.29.1): who and when only, no friend's words and no invite on Home
        await kp.evaluate("localStorage.setItem('sfc.homeWords', 'false')"); await ready(kp, BASE + "index.html")
        tile3 = await kp.evaluate("document.querySelector('#tiles [data-go=groups] .htsub').textContent")
        home3 = await kp.evaluate("document.querySelector('#home').innerText")
        check("newest_message_on_home_off_no_friends_words_or_invite_on_home", "Testpal" in tile3 and "Invite" not in home3 and "Bait run" not in home3 and "Fish on" not in home3 and "📨" not in home3 and "#crew=" not in home3, [tile3, home3[:300]])
        await kp.evaluate("localStorage.setItem('sfc.homeWords', 'true')")
        # v0.29.1's Home: a friend's notification tapped while Home is up opens the chat in Groups, where it shows, and counts as read only then
        await ready(kp, BASE + "index.html")
        await patient.until(kp, "history.state?.sfc === 'home' && !document.querySelector('#home').hidden && !window.sfcGrpUp?.()")
        h0 = await kp.evaluate(ST); await kp.evaluate(SPY)
        await kp.evaluate(SW_OPEN + f"('#chat={pid}')")
        await patient.until(kp, "history.state?.sfc === 'groups' && document.body.dataset.sec === 'groups' && !!document.querySelector('#crewCard[data-kind=chat]:not([hidden])') && window.__seen.length")
        s1, ch, vis, seen = await kp.evaluate(ST), await kp.evaluate(CHAT), await kp.evaluate(VIS + "('#crewCard')"), await kp.evaluate("window.__seen")
        check("friend_notification_on_home_opens_the_chat_in_groups_where_it_shows", h0["home"] and s1["sec"] == "groups" and not s1["home"] and ch["kind"] == "chat" and "Testpal" in ch["title"] and vis, {"h0": h0, "s1": s1, "ch": ch["title"], "vis": vis})
        check("and_it_counts_as_read_only_once_it_shows", len(seen) > 0 and all(not x["home"] and x["sec"] == "groups" for x in seen), seen)
        await kp.go_back(); await patient.until(kp, "history.state?.sfc === 'home' && !document.querySelector('#home').hidden")
        check("and_back_from_it_is_home", (await kp.evaluate(ST))["home"], await kp.evaluate(ST))
        bk = await kp.evaluate("sfcT.chat.out()")
        fr = [g for g in bk.get("groups", []) if g["i"] == pid]
        check("backup_carries_the_friend", fr and fr[0].get("pr") == 1 and fr[0].get("n") == "Testpal" and fr[0].get("m"), fr)
        rctx, rp, rerr = await phone(b, None); await ready(rp)
        await rp.evaluate(f"sfcT.imp.restore({json.dumps(json.dumps({'app': 'socal-fish-charts', 'v': 1, 'marks': [], 'routes': [], 'tracks': [], 'log': [], **bk}))})"); await patient.until(rp, 'sfcT.friends.list().length')
        await groups(rp); rr = await rp.evaluate(ROWS)
        check("restore_brings_the_friend_back", any(r["id"] == pid and r["name"] == "Testpal" for r in rr) and pid not in await rp.evaluate(CREWLIST) and gid in await rp.evaluate(CREWLIST), rr)
        await rctx.close()

        # ---- 11. no signal; 100 friends; the switch off ----
        await DEV.offline(bctx); await ready(bp); await groups(bp); rb = await bp.evaluate(ROWS)
        await bp.evaluate(f"sfcT.chat.open('{pid}')"); await shown(bp, '#chList'); ch = await bp.evaluate(CHAT)
        await bp.fill("#chText", "Anyone out?"); await patient.hear(bp); await bp.click("#chGo"); t = await patient.heard(bp, 'signal')
        check("no_signal_list_and_saved_chat_open_sending_says_signal", rb and rb[0]["name"] == "Kyle" and len(ch["msgs"]) >= 2 and "signal" in t, {"rows": rb, "msgs": len(ch["msgs"]), "toast": t})
        await bp.evaluate(close); await DEV.offline(bctx, False)
        many = [{"i": b64u(bytes([7, i]) + bytes(14)), "k": b64u(bytes([i]) * 32), "j": b64u(bytes([i + 1]) * 32), "n": f"Buddy {i}", "at": 1, "own": True, "pr": 1, "fm": "f" * 16, "m": b64u(bytes([i + 2]) * 32), "mid": "a" * 16} for i in range(100)]
        cctx, cp, cerr = await phone(b, "Cal", seed=f"localStorage.setItem('sfc.crews', {json.dumps(json.dumps(many))});")
        await cp.route("https://scb-api.socalbight.workers.dev/**", lambda r: r.abort())   # these made-up friends never reach a server
        await ready(cp); await groups(cp)
        add = await cp.evaluate("(() => { const b = document.querySelector('#friendAdd'); return { t: b.textContent, d: b.disabled }; })()")
        check("at_most_100_friends_and_says_why", "100" in add["t"] and add["d"], add)
        await cctx.close()
        g1 = {"i": "G" * 22, "k": b64u(bytes(32)), "j": b64u(bytes([1]) * 32), "n": "The boat", "at": 1, "own": True}
        p1 = {"i": "P" * 22, "k": b64u(bytes([2]) * 32), "j": b64u(bytes([3]) * 32), "n": "Testpal", "at": 1, "own": True, "pr": 1, "fm": "f" * 16}
        seeded = json.dumps([g1, p1])
        octx, op, oerr = await phone(b, "Kyle", seed=f"localStorage.setItem('sfc.crews', {json.dumps(seeded)});", patch=[FRIENDS_OFF])
        await op.route("https://scb-api.socalbight.workers.dev/**", lambda r: r.abort())
        await op.add_init_script(STARTUP_TOASTS)
        await op.goto(L1, wait_until="domcontentloaded")
        off_toast = "(window.__startupToasts || []).find(text => text.includes('Friends')) || ''"
        await patient.until(op, off_toast); t = await op.evaluate(off_toast)
        await op.wait_for_selector("body[data-ready='1']", timeout=60000)
        await groups(op)
        off = await op.evaluate("({ sec: !!document.querySelector('#friendSec') && !document.querySelector('#friendSec').hidden, list: [...document.querySelectorAll('#crewList [data-crew]')].map(b => b.dataset.crew), stored: localStorage.getItem('sfc.crews'), card: document.querySelector('#crewCard').hidden })")
        await op.evaluate("sfcT.tellAt(33.43, -117.71)"); await shown(op, '#cwSend')
        tell = await op.evaluate("document.querySelector('#crewCard').textContent")
        check("switch_off_no_friends_ui_and_a_plain_note", not off["sec"] and off["list"] == ["G" * 22] and "Friends" in t and off["card"] and "Testpal" not in tell, {"toast": t, **off, "tell": tell[:200]})
        check("switch_off_leaves_pairs_stored_untouched", [c for c in json.loads(off["stored"]) if c.get("pr")] == [p1], off["stored"])   # (the group itself may get this phone's member token as usual)
        check("switch_off_no_page_errors", not oerr, oerr)
        await octx.close()

        # ---- the app and the server update separately: a stand-in OLD server (health v5; then one that makes an ordinary group) ----
        async def old_health(route): await route.fulfill(status=200, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{"ok":true,"v":5}')
        await ready(pp); await groups(pp); pn = await pp.evaluate("sfcT.friends.list().length"); await pp.route("**/v1/health", old_health)
        await add_friend(pp); await patient.hear(pp); await pp.click("#frMake"); t = await patient.heard(pp, 'Friends isn’t ready yet')
        check("stand_in_old_server_no_friend_link_is_made", "Friends isn’t ready yet. Try again in a few minutes." in t and await pp.evaluate("sfcT.friends.list().length") == pn, t)
        await pp.unroute("**/v1/health"); await pp.evaluate(close)
        async def no_max(route):   # the real server's answer with max taken out, as a server from before pairs would give
            resp = await route.fetch(url=DEV.base + route.request.url.split(".workers.dev", 1)[1]); j = await resp.json(); j.pop("max", None); await route.fulfill(response=resp, body=json.dumps(j))
        await pp.route("**/v1/crews/*/posts?*", no_max)
        await add_friend(pp); await patient.hear(pp); await pp.click("#frMake"); t = await patient.heard(pp, 'Friends isn’t ready yet')
        check("stand_in_old_server_a_pair_without_max_is_taken_back", "Friends isn’t ready yet" in t and await pp.evaluate("sfcT.friends.list().length") == pn, t)
        await pp.unroute("**/v1/crews/*/posts?*"); await pp.evaluate(close)
        # a weak signal: the health check never answers (a stand-in: a routed request held for 12 s), so the phone gives up at about 8 s
        async def stall(route):
            await asyncio.sleep(12)
            try: await route.abort()
            except Exception: pass
        await pp.reload(wait_until="domcontentloaded"); await pp.wait_for_selector("body[data-ready='1']", timeout=60000); await groups(pp); await pp.route("**/v1/health", stall)   # (a fresh page: it hasn't checked the server yet)
        await add_friend(pp); await patient.hear(pp); await pp.click("#frMake"); await patient.until(pp, "document.querySelector('#frMake')?.disabled"); mid_t = await pp.evaluate("(document.querySelector('#frMake') || {}).textContent || ''"); mid_c = await pp.evaluate(CARD)
        t = await patient.heard(pp, "Couldn’t reach the server", own=15000); bt = await pp.evaluate("document.querySelector('#frMake') && document.querySelector('#frMake').textContent")
        check("a_stalled_health_check_gives_up_and_says_it_couldnt_reach_the_server", mid_t == "Making it…" and "Couldn’t reach the server" in t and "Try again" in t and bt == "Make my friend link" and await pp.evaluate("sfcT.friends.list().length") == pn, {"during": mid_t, "card": mid_c, "toast": t, "button": bt})
        await pp.unroute("**/v1/health"); await pp.evaluate(close)
        # a network blip just after the link is made (the first check fails; a stand-in: routed requests aborted): the link is kept, waiting
        await ready(pp); await groups(pp); await pp.evaluate("window.__shared = []")
        await pp.route("**/v1/crews/*/posts?*", lambda r: r.abort())
        await add_friend(pp); await patient.hear(pp); await pp.click("#frMake"); await patient.until(pp, SHARED); t = await patient.heard(pp); no = await patient.flashed(pp)
        await pp.unroute("**/v1/crews/*/posts?*")
        pidA = link_data(((await pp.evaluate(SHARED)) or {}).get("url", "")).get("i"); await pp.evaluate(close); ra = [r for r in await pp.evaluate(ROWS) if r["id"] == pidA]
        check("a_failed_check_after_making_a_link_keeps_it_waiting", pidA and "isn’t ready" not in no and ra and ra[0]["wait"] and members(pidA) == 1 and await pp.evaluate("sfcT.friends.list().length") == pn + 1, {"toast": t, "pid": pidA, "row": ra, "m": members(pidA)})
        await sync(pp); ra = [r for r in await pp.evaluate(ROWS) if r["id"] == pidA]
        check("and_the_next_good_check_with_max_2_keeps_it", ra and ra[0]["wait"] and members(pidA) == 1, ra)
        await pp.evaluate(f"document.querySelector('#friendList li[data-f=\"{pidA}\"] [data-fcancel]').click()"); await gone_from_server(pp, pidA)
        await pp.evaluate("window.__shared = []"); await pp.route("**/v1/crews/*/posts?*", lambda r: r.abort())
        await add_friend(pp); await pp.click("#frMake"); await patient.until(pp, SHARED)
        await pp.unroute("**/v1/crews/*/posts?*")
        pidB = link_data(((await pp.evaluate(SHARED)) or {}).get("url", "")).get("i"); await pp.evaluate(close)
        kept = any(r["id"] == pidB for r in await pp.evaluate(ROWS))
        await pp.route(f"**/v1/crews/{pidB}/posts?*", no_max); await sync(pp); await patient.until(pp, "document.querySelector('#toast')?.textContent.includes('Friends isn’t ready yet')"); t = await pp.evaluate(TOAST); await pp.unroute(f"**/v1/crews/{pidB}/posts?*")
        check("and_the_next_good_check_without_max_takes_it_back", pidB and kept and "Friends isn’t ready yet" in t and not any(r["id"] == pidB for r in await pp.evaluate(ROWS)) and members(pidB) is None and await pp.evaluate("sfcT.friends.list().length") == pn, {"toast": t, "kept": kept, "m": members(pidB)})

        # ---- 8. remove from each side; ended (the server's 410) versus a phone it can't reach (a bare 401: 3 days' grace) ----
        async def no_auth(route): await route.fulfill(status=401, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body='{"error":"not allowed"}')
        await groups(mp); await mp.evaluate("document.querySelector('#liveOpen').click()"); await shown(mp, '#lvFor'); await mp.click("#lvGo"); await shown(mp, '.boat'); await mp.evaluate(close)   # Max shares his location with Kyle
        hits = []
        async def no_auth_seen(route): hits.append(route.request.method + " " + route.request.url); await no_auth(route)
        await mp.route(f"**/v1/crews/{pidm}/**", no_auth_seen); await sync(mp); await groups(mp); rm = await mp.evaluate(ROWS)   # (a stand-in 401: a server fault)
        check("unreachable_is_not_ended_yet", rm and not rm[0]["gone"] and "Can’t reach Kyle right now" in rm[0]["text"] and "No longer friends" not in rm[0]["text"], rm)
        hits.clear(); await mp.evaluate("sfcT.liveSend(true)"); await mp.wait_for_timeout(800); line = await mp.evaluate("document.querySelector('#liveOpen').textContent")   # No send should start while the friend is paused.
        check("live_sharing_pauses_to_a_friend_it_cant_reach_and_says_so", await mp.evaluate("!!sfcT.liveShare") and not [h for h in hits if "/live" in h and h.startswith("POST")] and "Paused for Kyle" in line and "can’t reach" in line, {"hits": hits, "line": line})
        await mp.unroute(f"**/v1/crews/{pidm}/**"); await sync(mp); rm = await mp.evaluate(ROWS)
        check("reachable_again_clears_it", rm and "Can’t reach" not in rm[0]["text"], rm)
        line = await mp.evaluate("document.querySelector('#liveOpen').textContent")
        check("reachable_again_live_sharing_goes_on", "Sharing until" in line and "Paused" not in line, line)
        await mp.evaluate("document.querySelector('#liveOpen').click()"); await shown(mp, '#lvStop'); await mp.evaluate("document.querySelector('#lvStop') && document.querySelector('#lvStop').click()"); await mp.evaluate(close)
        await groups(kp); await open_friend_to_remove(kp, pidm)
        armed = await kp.evaluate("""() => {
            const b = document.querySelector('#frRemove');
            b.click();
            return b.textContent;
        }""")
        check("remove_says_what_it_does_and_promises_no_block", "Tap again" in armed and "ends your friendship and your chat" in armed and "keep what you already sent" in armed and "groups you share" in armed and "block" not in armed.lower() and "reach you" not in armed, armed)
        await DEV.offline(kctx); await patient.hear(kp); await kp.click("#frRemove[data-armed='1']"); t = await patient.heard(kp, 'Removed here.')
        check("remove_with_no_signal_says_so", "Removed here. It ends on their phone when you next have a signal." in t and members(pidm) == 2 and not any(r["id"] == pidm for r in await kp.evaluate(ROWS)), {"toast": t, "m": members(pidm)})
        await DEV.offline(kctx, False); await sync(kp); await gone_from_server(kp, pidm)
        check("remove_ends_it_on_the_server_when_back_in_signal", members(pidm) is None and ended(pidm), DEV.dump().get(pidm))
        await sync(mp); await groups(mp); await patient.until(mp, "!!document.querySelector('#friendList li.gone')"); rm = await mp.evaluate(ROWS)
        check("other_phone_shows_no_longer_friends", rm and rm[0]["gone"] and "No longer friends" in rm[0]["text"] and "Clear" in rm[0]["btns"], rm)
        await kp.evaluate(close); await kp.evaluate("document.querySelector('#liveOpen').click()"); await shown(kp, '#lvFor')   # Kyle shares his location with Testpal
        await kp.evaluate("document.querySelectorAll('#lvWhich button').forEach(x => { if (x.classList.contains('on') !== x.textContent.includes('Testpal')) x.click(); })"); await kp.click("#lvGo"); await shown(kp, '#lvStop'); await kp.evaluate(close)
        sharing = await kp.evaluate("!!sfcT.liveShare")
        await kp.evaluate(f"sfcT.chat.open('{pid}')"); await shown(kp, '#chText')   # Kyle has the chat open when Testpal removes him
        await open_friend_to_remove(bp, pid)
        await bp.click("#frRemove"); await bp.click("#frRemove[data-armed='1']"); await gone_from_server(bp, pid)
        await kp.fill("#chText", "Still on for tomorrow?"); await patient.hear(kp); await kp.click("#chGo"); t = await patient.heard(kp, 'no longer friends'); no = await patient.flashed(kp); ch = await kp.evaluate(CHAT)
        check("a_message_to_an_ended_friend_says_no_longer_friends_and_the_chat_shows_ended", "no longer friends" in t and "Couldn’t send" not in no and ch["kind"] == "chat" and not ch["hidden"] and not ch["send"] and "No longer friends" in ch["text"], {"toast": t, "chat": ch})
        await kp.evaluate(close)
        await sync(kp); await groups(kp); rk = [r for r in await kp.evaluate(ROWS) if r["id"] == pid]
        await kp.evaluate(f"sfcT.chat.open('{pid}')"); await shown(kp, '#chList'); ch = await kp.evaluate(CHAT)
        lv = await kp.evaluate("({ share: !!sfcT.liveShare, label: document.querySelector('#liveOpen').textContent })")
        check("live_sharing_stops_when_the_friend_removes_you", sharing and not lv["share"] and lv["label"] == "📡 Share my location", {"before": sharing, **lv})
        check("removed_by_the_friend_keeps_the_saved_chat", rk and rk[0]["gone"] and "No longer friends" in rk[0]["text"] and len(ch["msgs"]) >= 2 and not ch["send"], {"row": rk, "chat": ch})
        await kp.evaluate(close); await kp.evaluate("sfcT.home.go('home')"); await patient.until(kp, "document.body.dataset.sec === 'home'"); n0 = await kp.evaluate(BADGE + "('#hbar [data-bar=groups]')")
        theirs = await kp.evaluate(f"sfcT.chat.list('{pid}').filter(m => m.by === 'Testpal').length")
        await kp.evaluate(f"(() => {{ const s = JSON.parse(localStorage.getItem('sfc.chatSeen') || '{{}}'); s['{pid}'] = 0; localStorage.setItem('sfc.chatSeen', JSON.stringify(s)); }})()")
        await kp.evaluate("sfcT.home.go('map')"); await patient.until(kp, "document.body.dataset.sec === 'map'"); await kp.evaluate("sfcT.home.go('home')"); await patient.until(kp, "document.body.dataset.sec === 'home'"); n1 = await kp.evaluate(BADGE + "('#hbar [data-bar=groups]')")
        check("v032_an_ended_friends_unread_messages_never_count_on_the_badge", theirs >= 2 and n1 == n0, {"before": n0, "after_unread": n1, "their_msgs": theirs})
        await kp.evaluate(f"document.querySelector('#friendList li[data-f=\"{pid}\"] [data-fclear]').click()"); await patient.until(kp, "!document.querySelector('#friendList [data-fclear]')")
        check("clear_takes_it_off_the_phone", not any(r["id"] == pid for r in await kp.evaluate(ROWS)) and not await kp.evaluate(f"sfcT.chat.list('{pid}').length"), "")
        rejoin = DEV.call("POST", f"/v1/crews/{pid}/join", {"mtok": "0" * 64, "name": {"ct": "AA", "iv": "AA"}}, token="x")
        check("a_removed_friendship_is_gone_for_good", rejoin[0] == 401, rejoin)

        # ---- 1 (iPhone). a link opened in Safari: copy it for the app, or accept here; the paste box takes a friend link ----
        await groups(kp); await add_friend(kp); await kp.click("#frMake"); await patient.until(kp, SHARED)
        L5 = ((await kp.evaluate(SHARED)) or {}).get("url", ""); pid5 = link_data(L5).get("i"); await kp.evaluate(close)
        await groups(pp); await pp.fill("#crewPaste", "Add me on Saltwater Dashboard! " + L5); await pp.click("#crewPasteGo"); await shown(pp, '#frAccept'); c = await pp.evaluate(CARD)
        check("paste_box_takes_a_friend_link", c["kind"] == "friendAsk" and "Kyle wants to be friends" in c["text"] and "Paste a group or friend link" == await pp.evaluate("document.querySelector('#crewPaste').placeholder"), c)
        await pp.click("#frNo")
        # a friend link opened while Home is up (tapped in a message): Groups comes up with the Accept card where it can be seen
        await ready(pp, BASE + "index.html"); h0 = await pp.evaluate(ST)
        await pp.evaluate(f"location.hash = {json.dumps('#' + L5.split('#', 1)[1])}"); await patient.until(pp, "document.body.dataset.sec === 'groups' && !!document.querySelector('#frAccept')")
        s1, c, vis = await pp.evaluate(ST), await pp.evaluate(CARD), await pp.evaluate(VIS + "('#crewCard')")
        check("friend_link_on_home_shows_the_accept_card_in_groups", h0["home"] and s1["sec"] == "groups" and not s1["home"] and c["kind"] == "friendAsk" and vis, {"h0": h0, "s1": s1, "c": c["kind"], "vis": vis})
        await pp.click("#frNo"); await shown(pp, '#crewCard[hidden]')
        # the paste box with Home's router: Groups opened from Home's tile takes a friend link too
        await pp.evaluate("sfcT.home.go('home')"); await patient.until(pp, "document.body.dataset.sec === 'home'"); await pp.click('#tiles [data-go="groups"]'); await patient.until(pp, "document.body.dataset.sec === 'groups'"); await pp.evaluate(close)
        await pp.fill("#crewPaste", L5); await pp.click("#crewPasteGo"); await shown(pp, '#frAccept')
        s2, c, vis = await pp.evaluate(ST), await pp.evaluate(CARD), await pp.evaluate(VIS + "('#crewCard')")
        check("paste_box_from_homes_groups_tile_shows_the_accept_card", s2["sec"] == "groups" and c["kind"] == "friendAsk" and vis, {"s2": s2, "c": c["kind"], "vis": vis})
        await pp.click("#frNo")
        sctx, sp, serr = await phone(b, "Sam", NO_PUSH, ua=SAFARI); await ready(sp, L5); c = await sp.evaluate(CARD)
        # opened cold (v0.29.1's rule): the card shows where it can be seen, with Home one step back
        s0, vis0, hs = await sp.evaluate(ST), await sp.evaluate(VIS + "('#crewCard')"), await sp.evaluate("history.state")
        check("cold_friend_link_card_shows_with_home_one_step_back", not s0["home"] and s0["sec"] in ("groups", "map") and vis0 and hs and hs.get("d", 0) >= 1 and "#friend=" not in await sp.evaluate("location.href"), {"s0": s0, "vis": vis0, "hs": hs})
        await sp.screenshot(path="/tmp/fr_safari.png")
        check("safari_tab_card_offers_the_app_first", c["kind"] == "friendAsk" and c["btns"][1:3] == ["Copy link for the app", "Accept here in this browser"] and "works once" in c["text"] and "Join a group" in c["text"], c)
        check("browser_tab_card_says_this_browser_and_names_both_apps", "opened in this browser" in c["text"] and "Home Screen" in c["text"] and "App Store app" in c["text"] and "Safari" not in c["text"], c["text"])
        await sp.click("#frCopy"); await patient.until(sp, 'window.__copied'); cp_ = await sp.evaluate("window.__copied || ''")
        check("copy_link_for_the_app_copies_it", link_data(cp_).get("i") == pid5, cp_)
        await sp.click("#frAccept"); await friend_ready(sp, pid5)
        check("accept_here_in_safari_works", members(pid5) == 2 and await sp.evaluate("sfcT.friends.list().length") == 1, members(pid5))
        await sp.evaluate(close); await sp.go_back(); await patient.until(sp, "document.body.dataset.sec === 'home'")
        check("cold_friend_link_back_is_home", (await sp.evaluate(ST))["home"], await sp.evaluate(ST))
        await sync(kp); await groups(kp); r5 = [r for r in await kp.evaluate(ROWS) if r["id"] == pid5]
        await kp.evaluate(f"document.querySelector('#friendList li[data-f=\"{pid5}\"] [data-fdrop]').click()"); await gone_from_server(kp, pid5)
        check("not_who_you_sent_it_to_remove_ends_it", r5 and "Is this who you sent it to?" in r5[0]["text"] and ended(pid5) and not any(r["id"] == pid5 for r in await kp.evaluate(ROWS)), r5)
        await sync(sp); await groups(sp); rs = await sp.evaluate(ROWS)
        check("ended_shows_at_once_on_the_other_phone", rs and rs[0]["gone"] and "No longer friends" in rs[0]["text"], rs)
        check("safari_no_page_errors", not serr, serr); await sctx.close()

        # the iPhone App Store app has no chat: its Keep / Remove card says to ask them another way
        await groups(mp); await mp.evaluate("window.__shared = []"); await add_friend(mp); await mp.click("#frMake"); await patient.until(mp, SHARED)
        LX = ((await mp.evaluate(SHARED)) or {}).get("url", ""); pidx = link_data(LX).get("i"); await mp.evaluate(close)
        await ready(pp, LX); await pp.click("#frAccept"); await friend_ready(pp, pidx)
        await sync(mp); await groups(mp); rx = [r for r in await mp.evaluate(ROWS) if r["id"] == pidx]
        check("keep_card_in_the_iphone_app_says_ask_them_another_way", rx and "Is this who you sent it to?" in rx[0]["text"] and "text or a call" in rx[0]["text"] and "chat is open" not in rx[0]["text"] and not any("Chat" in x for x in rx[0]["btns"]), rx)
        # Remove when the request fails though the phone says it's online (a stand-in: the routed request aborted)
        await pp.route(f"**/v1/crews/{pidx}/members/me", lambda r: r.abort())
        await groups(pp); await open_friend_to_remove(pp, pidx)
        await patient.hear(pp); await pp.click("#frRemove"); await pp.click("#frRemove[data-armed='1']"); t = await patient.heard(pp, 'Removed here.')
        check("remove_when_the_request_fails_says_it_ends_when_you_next_have_a_signal", await pp.evaluate("navigator.onLine") and "Removed here. It ends on their phone when you next have a signal." in t and members(pidx) == 2 and not any(r["id"] == pidx for r in await pp.evaluate(ROWS)), {"toast": t, "m": members(pidx)})
        await pp.unroute(f"**/v1/crews/{pidx}/members/me"); await sync(pp); await gone_from_server(pp, pidx)
        check("and_it_ends_on_the_server_at_the_next_check", members(pidx) is None and ended(pidx), DEV.dump().get(pidx))
        await kp.screenshot(path="/tmp/friends_groups.png")
        check("no_page_errors", not kerr and not berr and not perr and not merr, kerr + berr + perr + merr)
        await b.close()

open("/tmp/test_friends.log", "w").close()
try: asyncio.run(run())
finally: DEV.close()
print(f"FAILED: {len(fails)} {fails}" if fails else "ALL PASS")
