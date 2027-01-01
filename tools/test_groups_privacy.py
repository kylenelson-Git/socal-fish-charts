"""Groups and Friends: what the phone promises about your location, names and leaving (Dec 23, 2026).
Phones against the group server's own code run here (tools/crew_dev_server.mjs). The other members are driven by hand (Mem, below), as
any phone with the group's link could be, so a check can send what this version of the app never would.
 1. Sharing keeps the friend you picked: the background check refreshes only the "Live now" list, never the form you're filling in
 2. Stop means stop: a stop is the last thing the server gets; one that couldn't be sent waits on the phone, and the app says so
 3. Names come from the group's member list: posts, boats, toasts, rows, Home, notifications
 4. A changed name is said once; two entries with the same name can be told apart
 5. An item with an impossible time is left out, so a chat always opens
 6. A damaged invite, backup or saved group is left out
 7. The leader removes several members at once
 8. Leave and delete what I shared
 9. What was sent: the sharing card says a position went only when the group has it, a group that no longer knows this phone is dropped from
    the share, and sending again after a lost answer doesn't post twice
10. Two open copies of the app share one live share and keep each other's groups; a wrong clock, damaged storage
11. A group that took you out gets nothing and shows nothing; the last one out hears the group is deleted; nobody is picked for you
12. Names that only look different get a number, everywhere
13. The privacy page

    python3 tools/run_gate.py --only test_groups_privacy.py
    (one part while working on it: python3 tools/test_groups_privacy.py http://127.0.0.1:8796/ live stop)
"""
import asyncio, base64, hashlib, json, os, pathlib, re, sys, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
import patient   # waits count the page's own time
from crew_dev import DevServer, API, CHECK
from playwright.async_api import async_playwright
from still_boxes import still_boxes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
PARTS = sys.argv[2:]
DEV = DevServer()
fails, n_ok = [], 0
def check(name, ok, detail=""):
    global n_ok
    if ok: n_ok += 1
    else: fails.append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else ": " + json.dumps(detail, default=str, ensure_ascii=False)[:900]), flush=True)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
b64u = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
unb64u = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
now_ms = lambda: int(time.time() * 1000)

class Mem:   # (each send has a delete token of its own, as the app's do: the same one again is the same message) a member of a group with no app: what any phone holding the group's link can send and read
    def __init__(self, g, name): self.g, self.name, self.m, self.mid = g, name, b64u(os.urandom(32)), None
    def inv(self): return b64u(hashlib.sha256(("sfc-join:" + self.g["j"]).encode()).digest())
    def seal(self, aad, obj):
        iv = os.urandom(12); return {"ct": b64u(AESGCM(unb64u(self.g["k"])).encrypt(iv, json.dumps(obj).encode(), aad.encode())), "iv": b64u(iv)}
    def open(self, aad, b): return json.loads(AESGCM(unb64u(self.g["k"])).decrypt(unb64u(b["iv"]), unb64u(b["ct"]), aad.encode()))
    def path(self, p): return f"/v1/crews/{self.g['i']}/{p}"
    def box(self): return self.seal("name:" + self.g["i"], {"n": self.name})
    def make(self, mx=None):
        s, r = DEV.call("POST", "/v1/crews", {"id": self.g["i"], "auth": sha(self.inv()), "mtok": sha(self.m), "name": self.box(), **({"max": mx} if mx else {})}); assert s == 201, (s, r); self.mid = r["mid"]; return self
    def join(self):   # (the list goes by when each joined, in milliseconds: two in the same one would stand in any order)
        time.sleep(.003); s, r = DEV.call("POST", self.path("join"), {"mtok": sha(self.m), "name": self.box()}, self.inv()); assert r.get("mid"), (s, r); self.mid = r["mid"]; return self
    def rename(self, n): self.name = n; return DEV.call("POST", self.path("members/me/name"), {"name": self.box()}, self.m)[0]
    def kick(self, mid): j = b64u(os.urandom(32)); self.g["j"] = j; return DEV.call("POST", self.path(f"members/{mid}/remove"), {"auth": sha(self.inv()), "inv": self.seal("inv:" + self.g["i"], {"j": j})}, self.m)[0]
    def leave(self): return DEV.call("DELETE", self.path("members/me"), None, self.m)[0]
    def post(self, d, tok=None): return DEV.call("POST", self.path("posts"), {**self.seal(self.g["i"], {"v": 1, **d}), "del": sha(tok or b64u(os.urandom(16)))}, self.m)[1]
    def chat(self, x, by=None, tok=None, **k): return DEV.call("POST", self.path("chat"), {**self.seal("chat:" + self.g["i"], {"v": 1, "x": x, "by": by or self.name, **k}), "del": sha(tok or b64u(os.urandom(16)))}, self.m)[1]
    def live(self, la, lo, n=None): return DEV.call("POST", self.path("live"), self.seal("live:" + self.g["i"], {"v": 1, "la": la, "lo": lo, "s": 9, "c": 90, "n": n or self.name}), self.m)[0]
    def sees(self): return [self.open("live:" + self.g["i"], x) for x in DEV.call("GET", self.path("live"), None, self.m)[1]["live"]]   # who the server says is sharing, and where
    def posts(self): return DEV.call("GET", self.path("posts?since=0"), None, self.m)[1]["posts"]
    def chats(self): return DEV.call("GET", self.path("chat?since=0"), None, self.m)[1]["chat"]
    def mids(self): return [m["mid"] for m in DEV.call("GET", self.path("members"), None, self.m)[1]["members"]]
def grp(n): return {"i": b64u(os.urandom(16)), "k": b64u(os.urandom(32)), "j": b64u(os.urandom(32)), "n": n}
def saved(g, me, **x): return {**{k: g[k] for k in "ikjn"}, "at": now_ms(), "own": False, "m": me.m, "mid": me.mid, **x}   # a group as the phone keeps it
def link(g, kind="crew", **x): return f"index.html#{kind}=" + b64u(json.dumps({"v": 2, **g, **x}).encode())

async def phone(b, name="Mo", crews=(), seed=None, extra="", sw=False, perms=("geolocation",), width=390):
    """ctx.hook(method, path, body text) may return a number (wait that many seconds first), "down" (no answer), an int status >= 400 to
    answer with, "lost" (the server gets it, the phone hears nothing back), a dict to answer with (the server never sees the call), or a function that changes the server's answer. ctx.log: every call to the group server, in the order it got there."""
    ctx = await b.new_context(service_workers="allow" if sw else "block", viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                              geolocation={"latitude": 33.45, "longitude": -117.72, "accuracy": 8}, permissions=list(perms))
    ctx.hook, ctx.log, ctx.off, ctx.late = None, [], False, 2.5
    await fresh_data(ctx)
    async def api(route):
        u, meth, body = route.request.url[len(API):], route.request.method, route.request.post_data or ""
        try:
            if ctx.off: await route.abort("internetdisconnected"); return
            h = ctx.hook(meth, u, body) if ctx.hook else None
            if h == "down": await route.abort("connectionfailed"); return
            if isinstance(h, dict): ctx.log.append((meth, u, body, 200)); await route.fulfill(status=200, content_type="application/json", body=json.dumps(h)); return
            if isinstance(h, int) and not isinstance(h, bool) and h >= 400: ctx.log.append((meth, u, body, h)); await route.fulfill(status=h, content_type="application/json", body='{"error":"x"}'); return
            if isinstance(h, (int, float)) and h: await asyncio.sleep(h)   # ("lost" goes on to the server)
            r = await route.fetch(url=DEV.base + u); ctx.log.append((meth, u, body, r.status))
            if h in ("lost", "late"): await asyncio.sleep(ctx.late if h == "late" else 0); await route.abort("connectionfailed"); return   # ("late": the group has it, and the phone hears only after a while that it failed)
            if callable(h): await route.fulfill(response=r, body=json.dumps(h(await r.json())))
            else: await route.fulfill(response=r)
        except Exception: pass   # noqa: BLE001 the page let go of the call, or closed
    await ctx.route(API + "/**", api)
    kv = {"state": STATE, "ver": "9.9.9", "portSet": 1, "bkNudge": now_ms(), "tipsSeen": 1, "test": 1, **({"crewMe": name} if name else {}), **({"crews": list(crews)} if crews else {}), **(seed or {})}   # (json has no NaN: a time that isn't a number is null or words)
    js = "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
    await ctx.add_init_script("if (location.protocol.startsWith('http') && !sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); " + js + " }"
                              + "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { window.__copied = t; } } }); navigator.share = async o => { (window.__shared = window.__shared || []).push(o); };"
                              + "window.__toasts = []; addEventListener('DOMContentLoaded', () => { const t = document.querySelector('#toast'); if (t) new MutationObserver(() => { if (!t.hidden && t.textContent) window.__toasts.push(t.textContent); }).observe(t, { childList: true, characterData: true, subtree: true }); });" + extra.replace("__DEV__", DEV.base))
    pg = await ctx.new_page(); pg.set_default_timeout(20000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300]))
    pg.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and pg.errs.append("console: " + m.text[:300]))
    return ctx, pg
async def ready(pg, path="index.html#groups"):
    await pg.goto(BASE + path, wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
async def again(pg): await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
async def until(pg, js, ms=8000):   # waits for it, then says whether it came
    for _ in range(ms // 200):
        if await pg.evaluate(js): return True
        await pg.wait_for_timeout(200)
    return bool(await pg.evaluate(js))
async def offline(ctx, on=True): ctx.off = on; await ctx.set_offline(on)
async def poll(pg, ms=600): await pg.evaluate(CHECK); await pg.wait_for_timeout(ms)
TOASTS = "window.__toasts"
CARD = "(document.querySelector('#crewCard').hidden ? '' : document.querySelector('#crewCard').innerText.replace(/\\s+/g, ' ').trim())"
CLOSE = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
txt = lambda sel: f"(document.querySelector({json.dumps(sel)}) || {{ innerText: '' }}).innerText.replace(/\\s+/g, ' ').trim()"

# ---------- 1. sharing keeps the friend you picked ----------
PICK = """(() => { const c = document.querySelector('#crewCard'), on = s => [...c.querySelectorAll(s + ' button.on')].map(b => b.dataset.g || b.dataset.h); return { to: on('#lvWhich').sort(), hrs: on('#lvFor'), name: (c.querySelector('#cwMe') || {}).value || '' }; })()"""
async def part_live(b):
    club, boat, pal = grp("The club"), grp("Sam boat"), grp("Lee")
    lead, own, lee = Mem(club, "Pat").make(), Mem(boat, "Sam").make(), Mem(pal, "Lee").make(2)
    v = [Mem(club, "Mo").join(), Mem(boat, "Mo").join(), Mem(pal, "Mo").join()]
    crews = [saved(club, v[0]), saved(boat, v[1]), saved(pal, v[2], pr=1, fm=lee.mid)]
    ctx, pg = await phone(b, None, crews, {"liveLast": [club["i"]]})
    ctx.hook = lambda m, u, d: 3.0 if m == "GET" and u.endswith("/live") else None   # the check takes a moment, as on the water: the third group is asked last, after the words below are typed and Lee has started, on a slow machine too
    await ready(pg)
    # from the friend's own card: just them, one hour, a name half typed
    await pg.evaluate(f"sfcT.friends.open('{pal['i']}')"); await pg.wait_for_timeout(1200); await pg.click("#frLive"); await pg.wait_for_timeout(300)
    first = await pg.evaluate(PICK); await pg.click('#lvFor button[data-h="1"]'); await pg.fill("#cwMe", "Moe")
    lee.live(33.3, -117.6); await pg.wait_for_timeout(4500)
    for _ in range(120):   # the check comes in its own time: on a slow machine later than that
        if re.search(r"Live now[\s\S]*Lee .*nm at", await pg.evaluate(CARD)): break
        await pg.wait_for_timeout(100)
    p1 = await pg.evaluate(PICK); now = await pg.evaluate(CARD)
    ctx.hook = lambda m, u, d: 1.0 if m == "GET" and u.endswith("/live") else None
    check("live_a_friends_card_picks_just_them", first["to"] == [pal["i"]], first)
    check("live_the_background_check_keeps_the_friend_the_hours_and_the_name", p1 == {"to": [pal["i"]], "hrs": ["1"], "name": "Moe"}, p1)
    check("live_and_refreshes_who_is_live_now", "Live now" in now and re.search(r"Lee .*nm at", now), now[-300:])
    await poll(pg, 4500); p1 = await pg.evaluate(PICK)
    check("live_a_check_of_the_groups_keeps_them_too", p1 == {"to": [pal["i"]], "hrs": ["1"], "name": "Moe"}, {"pick": p1, "card": (await pg.evaluate(CARD))[:120]})
    # picked by hand on the map's button, over two checks
    await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300)
    await pg.click(f'#lvWhich button[data-g="{club["i"]}"]'); await pg.click(f'#lvWhich button[data-g="{boat["i"]}"]'); await pg.click('#lvFor button[data-h="12"]')
    await pg.wait_for_timeout(4200); await pg.evaluate("sfcT.livePoll(true)"); p2 = await pg.evaluate(PICK)
    check("live_what_you_pick_by_hand_stays_over_repeated_checks", p2["to"] == [boat["i"]] and p2["hrs"] == ["12"], p2)
    # and that's who gets it
    await pg.fill("#cwMe", "Mo"); await pg.click("#lvGo"); await pg.wait_for_timeout(2500)
    got = {"club": lead.sees(), "boat": own.sees(), "pal": [x for x in lee.sees() if x["n"] != "Lee"]}
    check("live_only_the_one_picked_gets_your_position", len(got["boat"]) == 1 and not got["club"] and not got["pal"], got)
    lee.live(33.31, -117.6); await pg.evaluate("sfcT.livePoll(true)"); c = await pg.evaluate(CARD)
    check("live_the_sharing_card_still_follows_the_checks", "Stop sharing" in c and "Lee" in c and "Last sent" in c, c[:300])
    await pg.click("#lvStop"); check("live_no_page_errors", not pg.errs, pg.errs); await ctx.close()

# ---------- 2. stop means stop ----------
WAITS = "Your last position can still show for up to 20 minutes, until your phone has signal."
def lives(ctx, g=None): return [("stop" if '"stop"' in d else "position") + ("" if g else " " + u[10:14]) for m, u, d, s in ctx.log if m == "POST" and u.endswith("/live") and (g is None or g["i"] in u) and s < 400]
async def share(pg, hours=1):   # sharing with every group, one position out
    await pg.evaluate(f"sfcT.liveStart({hours})"); await until(pg, "document.querySelector('.boat')"); await pg.evaluate("sfcT.liveSend(true)"); await pg.wait_for_timeout(500)
async def part_stop(b):
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]
    crews = [saved(a, c) for a, c in zip(g, v)]
    # (a) Stop while a position is on its way to the first group
    ctx, pg = await phone(b, "Mo", crews, {"liveLast": [x["i"] for x in g]}); await ready(pg)
    ctx.hook = lambda m, u, d: 2.0 if m == "POST" and u.endswith("/live") and "stop" not in d else None
    await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300); await pg.click("#lvGo"); await pg.wait_for_timeout(900)
    ctx.log.clear(); await pg.click("#lvStop"); await pg.wait_for_timeout(5500)
    per = [lives(ctx, x) for x in g]
    check("stop_is_the_last_thing_each_group_gets", all(p and p[-1] == "stop" for p in per), per)
    check("stop_and_no_new_position_starts_after_it", "position" not in per[1], per)
    check("stop_nobody_reads_a_position_after_it", [x.sees() for x in lead] == [[], []], [x.sees() for x in lead])
    t = await pg.evaluate(TOASTS); check("stop_that_got_through_says_stopped", any("Stopped sharing your location" in x for x in t[-2:]), t[-3:])
    # a position that takes longer than the stop can wait for: it's let go, and the stop goes once more after it could have got there
    await pg.wait_for_timeout(7000); ctx.hook = lambda m, u, d: 8.0 if m == "POST" and u.endswith("/live") and "stop" not in d else None
    await pg.click("#lvGo"); await pg.wait_for_timeout(1500); ctx.log.clear(); await pg.click("#lvStop"); await pg.wait_for_timeout(2200); t = await pg.evaluate(TOASTS); await pg.wait_for_timeout(21000)
    check("stop_a_slow_position_never_outlives_it", [x.sees() for x in lead] == [[], []] and lives(ctx, g[0])[-1] == "stop" and WAITS in t[-1], {"log": [lives(ctx, x) for x in g], "toast": t[-2:]})
    # (b) with no signal
    ctx.hook = None; await pg.wait_for_timeout(9000); await share(pg); up = [len(x.sees()) for x in lead]
    await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(400)
    await offline(ctx); await pg.click("#lvStop"); await pg.wait_for_timeout(700); t = await pg.evaluate(TOASTS)
    check("stop_with_no_signal_says_what_can_still_show", up == [1, 1] and "Stopped sharing. " + WAITS in t[-1] and [len(x.sees()) for x in lead] == [1, 1], {"up": up, "toast": t[-2:]})
    ctx.log.clear(); await offline(ctx, False); await pg.wait_for_timeout(2500)
    check("stop_goes_by_itself_when_the_signal_is_back", [x.sees() for x in lead] == [[], []] and sorted(lives(ctx)) == sorted(f"stop {x['i'][:4]}" for x in g), {"log": lives(ctx), "sees": [x.sees() for x in lead]})
    ctx.log.clear(); await poll(pg, 1200); check("stop_goes_once", not lives(ctx), lives(ctx))
    # the server is up but failing (500), then busy (429): it stays waiting, also over a closed app
    await pg.wait_for_timeout(7000); await share(pg)
    ctx.hook = lambda m, u, d: (500 if g[0]["i"] in u else 429) if m == "POST" and "stop" in d else None
    await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300); await pg.click("#lvStop"); await pg.wait_for_timeout(1500); t = await pg.evaluate(TOASTS)
    check("stop_the_server_couldnt_take_says_so", WAITS in t[-1], t[-2:])
    ctx.hook = None; await again(pg); await pg.wait_for_timeout(3000)
    check("stop_waiting_goes_after_the_app_was_closed", [x.sees() for x in lead] == [[], []], [x.sees() for x in lead])
    # a group that answers "not allowed" has nothing to stop; one that waited 20 minutes is let go
    for name, seen in (("stop_let_go_when_the_group_says_not_allowed", 401), ("stop_let_go_after_20_minutes", None)):
        await pg.wait_for_timeout(7000); await share(pg); await offline(ctx); await pg.evaluate("sfcT.liveUntil = Date.now() - 1; sfcT.liveTick()"); await pg.wait_for_timeout(500)
        if seen is None: t = await pg.evaluate(TOASTS); check("stop_when_the_time_is_up_with_no_signal_says_so_too", "time you picked is up" in t[-1] and WAITS in t[-1], t[-2:])
        ctx.hook = (lambda m, u, d: 401 if m == "POST" and "stop" in d else None) if seen else None
        if seen is None: await pg.evaluate("(() => { const n = Date.now; Date.now = () => n() + 21 * 60000; })()")
        ctx.log.clear(); await offline(ctx, False); await pg.wait_for_timeout(2000); n1 = len([x for x in ctx.log if "stop" in x[2]]); await poll(pg, 1200); n2 = len([x for x in ctx.log if "stop" in x[2]])
        check(name, n1 == n2 == (2 if seen else 0) and len(await pg.evaluate("sfcT.crew.list()")) == 2, [n1, n2])
        ctx.hook = None
        for m in v: DEV.call("POST", m.path("live"), {"stop": True}, m.m)
    await again(pg)
    # sharing again with a group whose stop still waits: the new share stays up; the group left out is stopped
    await pg.wait_for_timeout(5000); await share(pg); await offline(ctx); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300); await pg.click("#lvStop"); await pg.wait_for_timeout(400)
    await pg.click(f'#lvWhich button[data-g="{g[1]["i"]}"]') if g[1]["i"] in (await pg.evaluate(PICK))["to"] else None
    await pg.wait_for_timeout(9000); await pg.click("#lvGo"); await offline(ctx, False); await pg.wait_for_timeout(2500); await pg.evaluate("sfcT.liveSend(true)"); await pg.wait_for_timeout(1200)
    check("stop_a_new_share_with_the_group_clears_the_one_waiting", len(lead[0].sees()) == 1 and not lead[1].sees(), {"first": lead[0].sees(), "second": lead[1].sees(), "log": lives(ctx)})
    # leaving a group while sharing with it, with no signal
    await offline(ctx); await pg.evaluate(CLOSE); await pg.evaluate(f"document.querySelector('[data-crew=\"{g[0]['i']}\"]').click()"); await pg.wait_for_timeout(500)
    await pg.evaluate("document.querySelector('#cwLeave').click()"); await pg.wait_for_timeout(150); await pg.evaluate("document.querySelector('#cwLeave').click()"); await pg.wait_for_timeout(600); up = len(lead[0].sees())
    await offline(ctx, False); await pg.wait_for_timeout(2500)
    check("stop_leaving_with_no_signal_takes_the_position_down_when_its_back", up == 1 and not lead[0].sees() and v[0].mid not in lead[0].mids(), {"before": up, "after": lead[0].sees()})
    check("stop_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # a share started again without one of its groups: that group is stopped, the other goes on
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]
    ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); await share(pg); up = [len(x.sees()) for x in lead]
    await pg.evaluate("sfcT.liveStart(1, 1)"); await pg.wait_for_timeout(1500)
    check("stop_a_group_taken_out_of_the_share_is_stopped", up == [1, 1] and len(lead[0].sees()) == 1 and not lead[1].sees(), [up, [len(x.sees()) for x in lead]])
    # stopped, started and stopped again while the first stop is still on its way: the newer stop goes right after it, with no wait for the next check
    ctx.hook = lambda m, u, d: 2.0 if m == "POST" and u.endswith("/live") and "stop" in d else None
    await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300); ctx.log.clear()
    await pg.click("#lvStop"); await pg.wait_for_timeout(300); await pg.click("#lvGo"); await pg.wait_for_timeout(300); await pg.click("#lvStop"); await pg.wait_for_timeout(6500)
    w = await pg.evaluate("localStorage.getItem('sfc.liveStops')"); check("stop_twice_in_a_row_leaves_nothing_waiting", w in (None, "null", "{}") and [x.sees() for x in lead] == [[], []] and lives(ctx, g[0])[-1] == "stop", [w, lives(ctx)])
    await ctx.close()

# ---------- 3. names come from the group's member list ----------
PUSH = "(() => { const P = window.PushManager && PushManager.prototype; if (!P) return; P.getSubscription = async () => window.__sub || null; P.subscribe = async o => { const k = new Uint8Array(o.applicationServerKey); window.__sub = { endpoint: '__DEV__/__push/mo', options: { applicationServerKey: k.buffer }, toJSON() { return { endpoint: this.endpoint, keys: { p256dh: 'BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4', auth: 'BTBZMqHH6r4Tts7J_aSIgg' } }; }, async unsubscribe() { return true; } }; return window.__sub; }; Object.defineProperty(Notification, 'permission', { get: () => 'granted' }); })();"
BOOK = "caches.open('sfc-push').then(c => c.match('push.json')).then(r => r ? r.json() : null)"
WHO = "[...document.querySelectorAll('#chList li[data-c]')].map(l => l.querySelector('.chm b').textContent + ': ' + l.querySelector('p').textContent)"
def push_note():   # sw.js's own words for a push, run in a page of the same site (it reads the same book)
    src = urllib.request.urlopen(BASE + "sw.js").read().decode()
    return "async d => { const PUSH = 'sfc-push', self = { registration: { getNotifications: async () => [] } }; " + src[src.index("const ub = s"):src.index("self.addEventListener('push'")] + " return pushNote(d); }"
async def part_names(b):
    g = grp("Dana boat"); g2 = grp("Other boat"); pal = grp("Rick")
    pat, sam, lee, me = Mem(g, "Pat").make(), Mem(g, "Sam").join(), Mem(g, "Lee").join(), Mem(g, "Mo").join()
    al, me2 = Mem(g2, "Al").make(), Mem(g2, "Mo").join(); rick, me3 = Mem(pal, "Rick").make(2), Mem(pal, "Mo").join()
    first = sam.post({"t": "spot", "n": "First spot", "by": "Pat", "la": 33.2, "lo": -117.6})   # already on the phone, kept without who sent it
    old = {"id": "oldpost1", "ts": now_ms() - 3600e3, "t": "spot", "by": "Uncle Joe", "n": "Old kelp", "sp": "", "c": 0, "note": "", "la": 33.4, "lo": -117.7}   # as versions before this one kept it: no m
    ctx, pg = await phone(b, "Mo", [saved(g, me), saved(g2, me2), saved(pal, me3, pr=1, fm=rick.mid)], {"crewPosts": {g["i"]: [old, {**old, "id": first["id"], "ts": first["ts"], "by": "Pat", "n": "First spot"}]}}, extra=PUSH, sw=True, perms=("geolocation", "notifications"))
    ctx.hook = lambda m, u, d: (lambda j: {**j, "posts": [{"id": "oldpost1", "ts": int(old["ts"]), "ct": "AA", "iv": "AA"}] + j["posts"]}) if m == "GET" and "/posts" in u and g["i"] in u else None   # the group still has it
    await ready(pg); await pg.wait_for_timeout(3500); feed = await pg.evaluate(txt("#grpFeed"))
    check("names_posts_kept_by_an_older_version", "Old kelp" in feed and "Uncle Joe ·" in feed and "Sam ·" in feed and "Pat" not in feed, feed)
    # Sam writes under Pat's name everywhere he can
    bite = sam.post({"t": "bite", "sp": "Bluefin", "c": 9, "by": "Pat", "note": "come here", "la": 32.9, "lo": -117.6}); sam.live(32.8, -117.5, "Pat")
    await pg.evaluate("window.__toasts = []"); await poll(pg, 2500); t = " | ".join(await pg.evaluate(TOASTS))
    check("names_a_hot_bites_toast", "Sam · Dana boat: Bluefin" in t and "Pat" not in t, t)
    sam.chat("my new number is 555-0100", "Pat"); await pg.evaluate("window.__toasts = []"); await poll(pg, 2500); t = " | ".join(await pg.evaluate(TOASTS))
    check("names_a_messages_toast", "Sam · Dana boat: my new number" in t and "Pat" not in t, t)
    row, feed = await pg.evaluate(txt("#crewList")), await pg.evaluate(txt("#grpFeed"))
    check("names_the_groups_row", "Sam: my new number" in row and "Pat" not in row, row)
    check("names_the_newest_posts", "Sam ·" in feed and "Pat" not in feed, feed)
    await pg.evaluate("sfcT.livePoll(true)"); await pg.wait_for_timeout(1200); lv = await pg.evaluate(txt("#grpLive")); mk = await pg.evaluate("[...document.querySelectorAll('.livem span, .cwm span')].map(x => x.textContent)")
    check("names_the_live_boats", "Sam" in lv and "Pat" not in lv, lv)
    check("names_on_the_map", len(mk) >= 2 and not any("Pat" in x for x in mk) and any(x.startswith("Sam ·") for x in mk) and any(re.match(r"Sam (now|\d+m)", x) for x in mk), mk)
    await pg.evaluate("sfcT.home.go('home')"); await pg.wait_for_timeout(400); tile = await pg.evaluate(txt("#tiles [data-go=groups]"))
    check("names_homes_preview", "Sam" in tile and "Pat" not in tile, tile)
    await pg.evaluate("sfcT.home.go('groups')"); await pg.evaluate(f"document.querySelector('[data-crew=\"{g['i']}\"]').click()"); await pg.wait_for_timeout(1500); c = await pg.evaluate("[...document.querySelectorAll('#crewCard .cwlist .cwt small')].map(x => x.textContent)")
    check("names_the_groups_card", c and c[0].startswith("Sam ·"), c)
    kept = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crewPosts'))"); check("names_a_kept_post_says_which_member", [p.get("m") for p in kept[g["i"]] if p["id"] == bite["id"]] == [sam.mid], kept)
    # a friend's words are under the name on their row
    rick.chat("hello", "Pat"); await poll(pg, 1500); row = await pg.evaluate(txt("#friendList")); check("names_a_friends_row", "Rick: hello" in row and "Pat" not in row, row)
    await pg.evaluate(f"sfcT.chat.open('{pal['i']}')"); await pg.wait_for_timeout(600); await pg.fill("#chText", "hi Rick"); await pg.click("#chGo"); await pg.wait_for_timeout(900); await pg.evaluate(CLOSE)
    row = await pg.evaluate(txt("#friendList")); check("names_your_own_message_on_a_friends_row", "Mo: hi Rick" in row, row)
    # someone who left: their last name on the list, and it says so; someone never on this phone's list: what they typed, unless it's a member's name
    lee.chat("see you", "Lee"); lee.post({"t": "spot", "n": "Reef", "by": "Lee", "la": 33.1, "lo": -117.6}); await poll(pg, 1500); lee.leave()
    x1, x2 = Mem(g, "Jo").join(), Mem(g, "Pat").join(); x1.chat("short stay", "Jo"); x2.chat("it is Pat", "Pat"); x1.leave(); x2.leave()
    await poll(pg, 2000); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1800); w = await pg.evaluate(WHO)
    check("names_who_left_say_so", w[-3:] == ["Lee (left the group): see you", "Jo (left the group): short stay", "Someone (left the group): it is Pat"], w)
    # the list can't be read yet: what they typed, with no "left", and the list is asked for again
    ann = Mem(g, "Ann").join(); ann.chat("first words", "Ann"); fake = Mem(g, "Zed").join(); fake.chat("lend me your boat", "Pat")
    ctx.hook = lambda m, u, d: 500 if m == "GET" and u.endswith("/members") else None
    await poll(pg, 2000); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1500); w = await pg.evaluate(WHO)
    check("names_with_no_list_yet_claim_nothing", w[-2:] == ["Ann: first words", "Someone: lend me your boat"], w[-3:])
    ctx.hook = None; await poll(pg, 2000); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1500); w = await pg.evaluate(WHO)
    check("names_come_right_once_the_list_does", w[-2:] == ["Ann: first words", "Zed: lend me your boat"], w[-3:])
    # right after the app starts, with the list out of reach: still the list's names, on screen and in the notifications' book
    await pg.evaluate("localStorage.setItem('sfc.pushOn', 'true')"); ctx.hook = lambda m, u, d: "down" if u.endswith("/members") else None
    await again(pg); feed = await pg.evaluate(txt("#grpFeed")); await pg.evaluate("sfcT.chat.pushBook()"); await pg.wait_for_timeout(500); bk = await pg.evaluate(BOOK)
    check("names_right_after_the_app_starts", "Sam ·" in feed and "Pat" not in feed, feed)
    check("names_notifications_know_every_groups_members", bk and [bk["g"][x["i"]].get("ms", {}).get(m) for x, m in ((g, sam.mid), (g2, al.mid), (pal, rick.mid))] == ["Sam", "Al", "Rick"], bk)
    ctx.hook = None; p2 = await ctx.new_page(); await p2.goto(BASE + "licenses.html"); fn = push_note()
    note = lambda who, aad, k, d: p2.evaluate(fn, {"g": g["i"], "k": k, "m": who.mid, "id": "abc", **who.seal(aad, {"v": 1, **d})})
    n1, n2 = await note(sam, "chat:" + g["i"], "chat", {"x": "send it here", "by": "Pat"}), await note(sam, g["i"], "bite", {"t": "bite", "sp": "Bluefin", "c": 3, "by": "Pat"})
    check("names_a_notification", n1["body"] == "Sam: send it here" and n2["body"] == "Sam: Bluefin ×3", [n1, n2])
    late = Mem(g, "Jo").join(); n3, n4 = await note(late, "chat:" + g["i"], "chat", {"x": "hi", "by": "Jo"}), await note(late, "chat:" + g["i"], "chat", {"x": "hi", "by": "Pat"})
    check("names_a_notification_from_someone_new", n3["body"] == "Jo (new in the group): hi" and n4["body"] == "Someone (new in the group): hi", [n3["body"], n4["body"]])
    await p2.close(); check("names_no_page_errors", not pg.errs, pg.errs); await ctx.close()

# ---------- 4. a changed name is said once; the same name twice can be told apart ----------
async def part_twins(b):
    g, f1, f2 = grp("Dana boat"), grp("Testpal"), grp("Rick")
    pat, sam, me = Mem(g, "Pat").make(), Mem(g, "Sam").join(), Mem(g, "Mo").join()
    b1, b2 = Mem(f1, "Testpal").make(2), Mem(f2, "Rick").make(2); v1, v2 = Mem(f1, "Mo").join(), Mem(f2, "Mo").join(); day = 864e5
    ctx, pg = await phone(b, "Mo", [saved(g, me), saved(f1, v1, pr=1, fm=b1.mid, at=now_ms() - 20 * day), saved(f2, v2, pr=1, fm=b2.mid, at=now_ms() - 8 * day)]); await ready(pg); await poll(pg, 1500)
    await pg.evaluate("window.__toasts = []"); b2.rename("Testpal"); await poll(pg, 3500); t = await pg.evaluate(TOASTS)
    check("twins_a_friends_new_name_is_said", sum("Rick is now called Testpal" in x for x in t) == 1, t)
    await pg.evaluate("window.__toasts = []"); await poll(pg, 2500); await again(pg); await poll(pg, 3000); t = await pg.evaluate(TOASTS); check("twins_and_only_once", not any("now called" in x for x in t), t)
    await pg.evaluate("sfcT.tellAt(32.9, -117.6)"); await pg.wait_for_timeout(300); tell = await pg.evaluate("[...document.querySelectorAll('#cwWhich button')].map(x => x.innerText.trim())"); await pg.evaluate(CLOSE)
    await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300); live = await pg.evaluate("[...document.querySelectorAll('#lvWhich button')].map(x => x.innerText.trim())"); await pg.evaluate(CLOSE)
    await pg.evaluate("document.querySelector('#crewNew').click()"); await pg.wait_for_timeout(300); new = await pg.evaluate("[...document.querySelectorAll('#cwFriends button')].map(x => x.innerText.trim())"); await pg.evaluate(CLOSE)
    for name, l in (("tell", tell), ("live", live), ("new_group", new)):
        tw = [x for x in l if "Testpal" in x]; check(f"twins_told_apart_in_the_{name}_list", len(tw) == 2 and len(set(tw)) == 2 and all(re.search(r"Testpal \(friend since \w{3} \d+\)$", x) for x in tw), l)
    rows = await pg.evaluate(txt("#friendList")); check("twins_told_apart_in_the_friends_list", len(re.findall(r"Testpal \(friend since", rows)) == 2, rows)
    # a member takes another member's name: said with its text as text, and theirs carries a number
    sam.chat("one"); await poll(pg, 7000); await pg.evaluate("window.__toasts = []"); sam.rename("<b>Pat</b>"); sam.chat("two"); await poll(pg, 1000); await until(pg, "window.__toasts.some(x => x.includes('now called'))", 12000); t = await pg.evaluate(TOASTS)
    check("twins_a_members_new_name_is_said_after_the_message", sum("Sam in “Dana boat” is now called <b>Pat</b>" in x for x in t) == 1 and any("two" in x for x in t), t)
    sam.rename("Pat"); pat.chat("I am Pat"); await poll(pg, 1500); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1500); w = await pg.evaluate(WHO)
    check("twins_two_members_with_one_name_carry_a_number", w == ["Pat (2): one", "Pat (2): two", "Pat: I am Pat"], w)
    # with the words off, only that a name changed
    await pg.evaluate(CLOSE); await pg.evaluate("localStorage.setItem('sfc.homeWords', 'false')"); await pg.wait_for_timeout(6500); await pg.evaluate("window.__toasts = []"); sam.rename("Sammy"); await poll(pg, 1000); await until(pg, "window.__toasts.length", 12000); t = " ".join(await pg.evaluate(TOASTS))
    check("twins_with_the_words_off_no_name_is_shown", "A member of “Dana boat” changed their name" in t and "Sammy" not in t, t)
    # joining a group with a name you have
    g2 = grp("dana  Boat"); Mem(g2, "Ann").make(); await ready(pg, link(g2)); c = await pg.evaluate(CARD)
    check("twins_joining_a_name_you_already_have_says_so", "Join “dana Boat”?" in c and "You already have a group called" in c, c)
    await pg.click("#cwJoin"); await pg.wait_for_timeout(1500); await pg.evaluate(CLOSE); row = await pg.evaluate(txt("#crewList")); check("twins_two_groups_with_one_name_told_apart", len(re.findall(r"\(joined \w{3} \d+", row)) == 2, row)
    g3 = grp("Dana Boat"); Mem(g3, "Ann").make(); b1.chat("invite", g={k: g3[k] for k in "ikjn"}); await poll(pg, 1200); await pg.evaluate(f"sfcT.chat.open('{f1['i']}')"); await pg.wait_for_timeout(1200)
    await pg.evaluate("document.querySelector('#chList [data-gjoin]').click()"); await pg.wait_for_timeout(800); c = await pg.evaluate(CARD); check("twins_an_invite_in_a_chat_asks_first_then", "You already have a group called" in c and g3["i"] not in [x["i"] for x in await pg.evaluate("sfcT.crew.list()")], c)
    check("twins_no_page_errors", not pg.errs, pg.errs); await ctx.close()

# ---------- 5. an item with an impossible time is left out ----------
async def part_times(b):
    g = grp("Dana boat"); pat, me = Mem(g, "Pat").make(), Mem(g, "Mo").join(); n = now_ms()
    bad = [1e17, None, "soon", -1e17, n + 3 * 3600e3]
    m = lambda i, ts, **x: {"id": f"bad{i}", "ts": ts, "by": "Pat", "x": f"bad words {i}", **x}; ps = lambda i, ts: {"id": f"badp{i}", "ts": ts, "t": "spot", "by": "Pat", "n": f"Bad spot {i}", "sp": "", "c": 0, "note": "", "la": 33.4, "lo": -117.7}
    seed = {"crewChat": {g["i"]: [m(i, t) for i, t in enumerate(bad)] + [{"id": "good1", "ts": n - 60e3, "by": "Pat", "x": "good words"}]}, "crewPosts": {g["i"]: [ps(i, t) for i, t in enumerate(bad)] + [{**ps(9, n - 60e3), "n": "Good spot"}]},
            "crewKept": {g["i"]: [m(20, 1e17, at=n)]}}
    ctx, pg = await phone(b, "Mo", [saved(g, me)], seed); ctx.off = True; await ready(pg)
    feed = await pg.evaluate(txt("#grpFeed")); check("times_kept_posts_with_a_bad_time_are_left_out", "Good spot" in feed and "Bad spot" not in feed, feed)
    await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(500); w = await pg.evaluate(WHO); kept = await pg.evaluate(txt("#chKept"))
    check("times_a_chat_with_bad_kept_ones_opens", w == ["Pat: good words"] and "Kept on this phone" in kept, [w, kept, pg.errs])
    ctx.off = False; await pg.evaluate(CLOSE)
    # arriving: only what the server says, with times put in on the way
    pat.post({"t": "spot", "n": "Reef one", "by": "Pat", "la": 33.4, "lo": -117.7}); pat.chat("first"); pat.live(33.3, -117.6)
    def with_bad(kind, ts):
        def f(j):
            if not j.get(kind): return j
            j[kind] = j[kind] + [{**j[kind][0], "id": f"arr{i}", "ts": t} for i, t in enumerate(ts(j["now"]))]
            if "cl" in j: j["cl"] = 1e18
            return j
        return f
    far = lambda now: [1e17, None, "soon", now + 11 * 60e3]
    ctx.hook = lambda meth, u, d: None if meth != "GET" else with_bad("chat", far) if "/chat" in u else with_bad("posts", far) if "/posts" in u else with_bad("live", far) if u.endswith("/live") else None
    await poll(pg, 1500); await pg.evaluate("sfcT.livePoll(true)"); await pg.wait_for_timeout(800); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1500)
    w = await pg.evaluate(WHO); feed = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crewPosts'))"); boats = await pg.evaluate("[...sfcT.LIVEPOS.values()].flat().length")
    check("times_arriving_messages_with_a_bad_time_are_left_out", w.count("Pat: first") == 1 and not pg.errs, [w, pg.errs])
    check("times_and_posts", [p["n"] for p in feed[g["i"]]] == ["Reef one"], feed); check("times_and_boats", boats == 1, boats)
    # ten minutes ahead is a clock, not a mistake; and what comes later still arrives
    ctx.hook = lambda meth, u, d: with_bad("chat", lambda now: [now + 9 * 60e3]) if meth == "GET" and "/chat" in u else None; pat.chat("second"); await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(1200)
    ctx.hook = None; w = await pg.evaluate(WHO); check("times_a_few_minutes_ahead_stays", w.count("Pat: second") == 2, w)
    await pg.fill("#chText", "got it"); await pg.click("#chGo"); await pg.wait_for_timeout(900); w = await pg.evaluate(WHO); check("times_you_can_still_write", "You: got it" in w, w)
    check("times_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # a phone whose clock is two hours behind keeps its chat over a restart, and an answer with a mad clock changes nothing
    ctx, pg = await phone(b, "Mo", [saved(g, me)], extra="(() => { const D = Date, n = D.now; Date.now = () => n() - 7200e3; })();"); await ready(pg); await poll(pg, 1500); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1200); w1 = await pg.evaluate(WHO)
    ctx.hook = lambda meth, u, d: (lambda j: {**j, "now": 1e18}) if meth == "GET" else None; await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(900); await poll(pg, 900)
    ctx.hook = None; ctx.off = True; await again(pg); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(600); w2 = await pg.evaluate(WHO)
    check("times_a_phone_with_a_slow_clock_keeps_its_chat", len(w1) >= 3 and w1 == w2 and not pg.errs, [w1, w2, pg.errs]); await ctx.close()

# ---------- 6. damaged invites, backups and saved groups ----------
async def part_damaged(b):
    g = grp("Tuna club"); pat = Mem(g, "Pat").make(); g2 = grp("Dana boat"); lee, me = Mem(g2, "Lee").make(), Mem(g2, "Mo").join(); good = saved(g2, me)
    ctx, pg = await phone(b, "Mo", [good]); await ready(pg); ids = "sfcT.crew.list().map(c => c.i)"
    for f in "ikj":
        await pg.evaluate(CLOSE); await pg.evaluate("window.__toasts = []"); await pg.evaluate(f"location.hash = {json.dumps(link({**g, f: [g[f]]})[10:])}"); await pg.wait_for_timeout(700); t = await pg.evaluate(TOASTS)
        check(f"damaged_a_group_link_whose_{f}_is_no_text", await pg.evaluate(CARD) == "" and any("damaged" in x for x in t), [t, (await pg.evaluate(CARD))[:80]])
        await pg.evaluate("window.__toasts = []"); await pg.evaluate(f"location.hash = {json.dumps(link({**g, f: [g[f]]}, 'friend', f='Pat')[10:])}"); await pg.wait_for_timeout(700); t = await pg.evaluate(TOASTS)
        check(f"damaged_a_friend_link_whose_{f}_is_no_text", await pg.evaluate(CARD) == "" and any("damaged" in x for x in t), [t, (await pg.evaluate(CARD))[:80]])
        lee.chat("words", g={**{k: g[k] for k in "ikjn"}, f: [g[f]]})
    await pg.evaluate(CLOSE); await poll(pg, 1200); await pg.evaluate(f"sfcT.chat.open('{g2['i']}')"); await pg.wait_for_timeout(1200)
    check("damaged_an_invite_in_a_chat_is_just_its_words", not await pg.evaluate("document.querySelectorAll('#chList [data-gjoin]').length") and (await pg.evaluate(WHO)).count("Lee: words") == 3, await pg.evaluate(WHO))
    n = await pg.evaluate("l => sfcT.chat.into({ groups: l })", [{**g, "i": [g["i"]]}, {**g, "k": [g["k"]]}, {**g, "j": [g["j"]], "m": [pat.m], "mid": [pat.mid]}, None, 7]); back = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))")
    check("damaged_a_backups_groups_need_text", all(isinstance(c.get(k, ""), str) for c in back for k in ("i", "k", "j", "m", "mid", "n")) and n <= 1, [n, back])
    check("damaged_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    x = grp("Broken"); ctx, pg = await phone(b, "Mo", [None, 5, "x", {**saved(x, me), "i": [x["i"]]}, {**saved(x, me), "k": None}, {**saved(x, me), "k": "short"}, good]); await ready(pg); await poll(pg, 1200)
    st = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews')).map(c => c && c.i)"); check("damaged_saved_groups_are_dropped_at_the_start", await pg.evaluate(ids) == [g2["i"]] and st == [g2["i"]] and not pg.errs, [await pg.evaluate(ids), st, pg.errs])
    # only the invite is damaged: what the phone needs to read and write is whole, so the group stays, without the invite
    c2, p2 = await phone(b, "Mo", [{**good, "j": 7}]); await ready(p2); await poll(p2, 1200); st = await p2.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))")
    check("damaged_a_group_whose_invite_alone_is_damaged_stays", len(st) == 1 and st[0]["i"] == g2["i"] and st[0]["m"] == me.m and st[0].get("j") != 7 and not p2.errs, [st, p2.errs]); await c2.close()
    await pg.evaluate("document.querySelector('#crewList [data-crew]').click()"); await pg.wait_for_timeout(1200); c = await pg.evaluate(CARD); check("damaged_the_good_one_opens", c.startswith("Dana boat") and "Members (2)" in c, c[-300:]); await ctx.close()
    ctx, pg = await phone(b, "Mo", [{**good, "n": 7}]); await ready(pg); r = await pg.evaluate(txt("#crewList")); check("damaged_a_saved_group_with_no_name_still_has_one_to_tap", "Fishing group" in r, r); await ctx.close()
    ctx, pg = await phone(b, "Mo", None, {"crews": {"a": 1}}); await ready(pg); check("damaged_a_saved_list_that_is_no_list", await pg.evaluate(ids) == [] and not pg.errs, pg.errs); await ctx.close()

# ---------- 7. the leader removes several members at once ----------
async def open_group(pg, g): await pg.evaluate(CLOSE); await pg.evaluate(f"document.querySelector('#crewList [data-crew=\"{g['i']}\"]').click()"); await until(pg, "document.querySelectorAll('#cwMemList li[data-m]').length > 0"); await pg.wait_for_timeout(700)
LEFT = "[...document.querySelectorAll('#cwMemList li[data-m] b')].map(x => x.textContent)"
FITS = "(() => { const c = document.querySelector('#crewCard'), w = document.documentElement.clientWidth, out = [...c.querySelectorAll('button, li, label, input[type=checkbox], span, p')].filter(e => e.getClientRects().length && (e.getBoundingClientRect().right > w + .5 || e.getBoundingClientRect().left < -.5)).map(e => e.outerHTML.slice(0, 120)); return { over: c.scrollWidth - c.clientWidth, out: out.slice(0, 5) }; })()"
async def part_remove(b):
    for how, status in (("in_one_go", None), ("one_by_one_on_an_older_server", 404)):
        g = grp("Dana Point fishing buddies"); me = Mem(g, "Mo").make(); them = [Mem(g, n).join() for n in ("Pat", "Sam", "Lee with a long boat name here", "Ann")]
        ctx, pg = await phone(b, "Mo", [saved(g, me, own=True, lead=me.mid)], width=320); posted = []
        def bulk(m, u, d):   # (the server's own answer, or the 404 of one from before this)
            if m != "POST" or not u.endswith("/members/remove"): return None
            posted.append(json.loads(d))
            return status
        ctx.hook = bulk; await ready(pg); await open_group(pg, g); j0 = (await pg.evaluate("sfcT.chat.crews[0].j"))
        many = "document.querySelector('#cwRmMany')"; hid = await pg.evaluate(f"!{many} || !{many}.getClientRects().length")
        for who in ("Pat", "Lee with a long boat name here"): await pg.click(f"#cwMemList li[data-m]:has(b:text-is('{who}')) input[data-pick]")
        say = await pg.evaluate(many + ".innerText.trim()"); fit = await pg.evaluate(FITS); await pg.evaluate(many + ".scrollIntoView({ block: 'center' })"); await pg.screenshot(path=f"/tmp/gp_remove_{how}.png")
        box = await pg.evaluate("(() => { const r = document.querySelector('#cwMemList label:has([data-pick])').getBoundingClientRect(); return [r.width, r.height]; })()")
        check(f"remove_{how}_offers_it_once_ticked", hid and say == "Remove 2 members", [hid, say]); check(f"remove_{how}_fits_a_320_px_screen", fit == {"over": 0, "out": []} and min(box) >= 40, [fit, box])
        await poll(pg, 1200); n = await pg.evaluate("document.querySelectorAll('#cwMemList [data-pick]:checked').length"); check(f"remove_{how}_a_check_keeps_the_ticks", n == 2, n)
        await pg.click("#cwRmMany"); arm = await pg.evaluate(many + ".innerText.trim()"); still = len(me.mids()); await pg.click("#cwRmMany"); await pg.wait_for_timeout(2200)
        check(f"remove_{how}_asks_once_more", "Tap again to remove Pat and Lee with a long boat name here" == arm and still == 5, [arm, still])
        left, link_ = await pg.evaluate(LEFT), await pg.evaluate("sfcT.chat.crews[0].j"); t = await pg.evaluate(TOASTS)
        check(f"remove_{how}_only_those_two", sorted(left) == ["Ann", "Mo", "Sam"] and me.mids() == [me.mid, them[1].mid, them[3].mid], left)
        check(f"remove_{how}_sends_what_the_server_needs", len(posted) == 1 and sorted(posted[0]) == ["auth", "inv", "mids", "rev"] and posted[0]["mids"] == [them[0].mid, them[2].mid] and re.fullmatch(r"[0-9a-f]{64}", posted[0]["auth"]), posted)
        s1 = DEV.call("POST", me.path("join"), {"mtok": sha("a" * 43), "name": me.box()}, Mem({**g, "j": j0}, "x").inv())[0]; s2 = DEV.call("POST", me.path("join"), {"mtok": sha("c" * 43), "name": me.box()}, Mem({**g, "j": link_}, "x").inv())[0]
        check(f"remove_{how}_the_old_link_ends_and_the_new_one_works", (s1, s2) == (401, 201) and any("Removed Pat and Lee" in x for x in t), [s1, s2, t[-2:]])
        await open_group(pg, g); await pg.click("#cwMemList li[data-m]:has(b:text-is('Sam')) [data-rm]"); await pg.click("#cwMemList li[data-m]:has(b:text-is('Sam')) [data-rm]"); await pg.wait_for_timeout(1500)
        check(f"remove_{how}_the_single_button_still_works", them[1].mid not in me.mids() and len(posted) == 1, me.mids()); check(f"remove_{how}_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # someone joins while the leader is ticking: nobody is removed, the leader is told, and the list then has them too
    for how in ("several", "single"):
        g = grp("Dana boat"); me = Mem(g, "Mo").make(); them = [Mem(g, n).join() for n in ("Pat", "Sam")]; ctx, pg = await phone(b, "Mo", [saved(g, me, own=True, lead=me.mid)]); await ready(pg); await open_group(pg, g)
        btn = "#cwRmMany" if how == "several" else "#cwMemList li[data-m]:has(b:text-is('Pat')) [data-rm]"
        if how == "several": await pg.click("#cwMemList li[data-m]:has(b:text-is('Pat')) input[data-pick]")
        await pg.click(btn); late = Mem(g, "Zed").join(); await pg.click(btn); await pg.wait_for_timeout(1800); t = await pg.evaluate(TOASTS); left = await pg.evaluate(LEFT)
        check(f"remove_{how}_with_someone_new_removes_nobody_and_says_so", "nobody was removed" in t[-1] and sorted(left) == ["Mo", "Pat", "Sam", "Zed"] and len(me.mids()) == 4, [t[-2:], left])
        if how == "several": await pg.click("#cwMemList li[data-m]:has(b:text-is('Pat')) input[data-pick]"); await pg.click("#cwMemList li[data-m]:has(b:text-is('Zed')) input[data-pick]")
        await pg.click(btn); await pg.click(btn); await pg.wait_for_timeout(1800); check(f"remove_{how}_then_works", them[0].mid not in me.mids() and (late.mid not in me.mids()) == (how == "several"), me.mids()); await ctx.close()
    # the signal goes halfway: it says who is out, and the rest stay to be ticked again
    g = grp("Dana boat"); me = Mem(g, "Mo").make(); them = [Mem(g, n).join() for n in ("Pat", "Sam", "Lee")]; ctx, pg = await phone(b, "Mo", [saved(g, me, own=True, lead=me.mid)]); await ready(pg); await open_group(pg, g)
    ctx.hook = lambda m, u, d: 404 if u.endswith("/members/remove") else "down" if m == "POST" and them[1].mid in u else None
    for who in ("Pat", "Sam", "Lee"): await pg.click(f"#cwMemList li[data-m]:has(b:text-is('{who}')) input[data-pick]")
    await pg.click("#cwRmMany"); await pg.click("#cwRmMany"); await pg.wait_for_timeout(1800); t = await pg.evaluate(TOASTS); left = await pg.evaluate(LEFT)
    check("remove_cut_short_says_how_far_it_got", "Removed 1 of 3" in t[-1] and sorted(left) == ["Lee", "Mo", "Sam"], [t[-2:], left])
    lk = await pg.evaluate("sfcT.chat.crews[0].j"); check("remove_cut_short_keeps_a_working_link", DEV.call("POST", me.path("join"), {"mtok": sha("d" * 43), "name": me.box()}, Mem({**g, "j": lk}, "x").inv())[0] == 201); await ctx.close()
    # a member who doesn't lead sees no boxes
    ctx, pg = await phone(b, "Sam", [saved({**g, "j": lk}, them[1])]); await ready(pg); await open_group(pg, g); check("remove_only_for_the_leader", not await pg.evaluate("document.querySelectorAll('[data-pick], #cwRmMany').length")); await ctx.close()

# ---------- 8. leave and delete what I shared ----------
async def part_leave(b):
    async def share_some(pg, g, n=2):
        for i in range(n):
            await pg.evaluate("sfcT.tellAt(33.4, -117.7)"); await pg.wait_for_timeout(250)
            if await pg.evaluate("!!document.querySelector('#cwWhich')"):
                for x in await pg.evaluate("[...document.querySelectorAll('#cwWhich button')].map(x => [x.dataset.g, x.classList.contains('on')])"):
                    if (x[0] == g["i"]) != x[1]: await pg.click(f'#cwWhich button[data-g="{x[0]}"]')
            await pg.fill("#cwN", str(i + 1)); await pg.click("#cwSend"); await pg.wait_for_timeout(900)
            await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(500); await pg.fill("#chText", f"mine {i}"); await pg.click("#chGo"); await pg.wait_for_timeout(700)
        await pg.evaluate(CLOSE)
    g, g2 = grp("Dana boat"), grp("Other boat"); pat, al = Mem(g, "Pat").make(), Mem(g2, "Al").make(); me, me2 = Mem(g, "Mo").join(), Mem(g2, "Mo").join(); pat.post({"t": "spot", "n": "Reef", "by": "Pat", "la": 33.4, "lo": -117.7}); pat.chat("theirs")
    ctx, pg = await phone(b, "Mo", [saved(g, me), saved(g2, me2)], width=320); await ready(pg); await share_some(pg, g); await share_some(pg, g2, 1)
    check("leave_set_up", len(pat.posts()) == 3 and len(pat.chats()) == 3 and len(al.posts()) == 1 and len(al.chats()) == 1, [len(pat.posts()), len(pat.chats()), len(al.posts()), len(al.chats())])
    await pg.evaluate("(() => { const p = JSON.parse(localStorage.getItem('sfc.crewPosts')); for (const k in p) p[k] = []; localStorage.setItem('sfc.crewPosts', JSON.stringify(p)); })()")   # (more than the phone keeps: the server's own list says what's yours)
    await open_group(pg, g); shown = "(e => !!e && e.getClientRects().length > 0)(document.querySelector('#cwLeaveDel'))"; before = await pg.evaluate(shown); await pg.click("#cwLeave")
    await pg.wait_for_timeout(200)
    await still_boxes(pg, "#crewCard", "#cwLeave", "#cwLeaveDel")
    offer = await pg.evaluate("[document.querySelector('#cwLeave').innerText, (document.querySelector('#cwLeaveDel') || {}).innerText]"); fit = await pg.evaluate(FITS); await pg.evaluate("document.querySelector('#cwLeaveDel').scrollIntoView({ block: 'center' })"); await pg.screenshot(path="/tmp/gp_leave.png")
    check("leave_the_first_tap_offers_both", not before and offer[0].startswith("Tap again to leave") and offer[1] == "Leave and delete what I shared", offer); check("leave_fits_a_320_px_screen", fit == {"over": 0, "out": []}, fit)
    # with no signal nothing is half done: you stay, and it says so
    ctx.hook = lambda m, u, d: "down" if m == "DELETE" and "/chat/" in u else None; await pg.click("#cwLeaveDel"); await pg.wait_for_timeout(2500); t = await pg.evaluate(TOASTS)
    check("leave_with_some_not_deleted_stays_and_says_so", me.mid in pat.mids() and "still in “Dana boat”" in t[-1] and "2" in t[-1] and len(await pg.evaluate("sfcT.crew.list()")) == 2, t[-2:])
    ctx.hook = None; ctx.log.clear(); await pg.click("#cwLeave"); await pg.wait_for_timeout(200); await pg.click("#cwLeaveDel"); await pg.wait_for_timeout(2500); t = await pg.evaluate(TOASTS); order = [m + " " + u.split("/")[4] for m, u, d, s in ctx.log if m == "DELETE"]
    check("leave_and_delete_takes_yours_and_only_yours", [x["m"] for x in pat.posts()] == [pat.mid] and [x["m"] for x in pat.chats()] == [pat.mid], [pat.posts(), pat.chats()])
    check("leave_after_the_last_of_them", me.mid not in pat.mids() and order and order[-1] == "DELETE members" and order.count("DELETE members") == 1, order)
    check("leave_says_what_went", "You left “Dana boat”" in t[-1] and "delet" in t[-1].lower(), t[-2:])
    # plain Leave is still two taps on the same button, and deletes nothing
    ctx.log.clear(); await open_group(pg, g2); await pg.click("#cwLeave"); await pg.click("#cwLeave"); await pg.wait_for_timeout(1200)
    check("leave_plain_deletes_nothing", me2.mid not in al.mids() and len(al.posts()) == 1 and len(al.chats()) == 1 and [u.split("/")[4] for m, u, d, s in ctx.log if m == "DELETE"] == ["members"], [len(al.posts()), len(al.chats())])
    # the app's own check ends between the two taps (it runs 2.5 seconds after opening): the choice stays up, and goes by itself after 8 seconds
    g4 = grp("Fourth boat"); al4 = Mem(g4, "Al").make(); me4 = Mem(g4, "Mo").join(); await pg.evaluate("l => sfcT.chat.into({ groups: l })", [saved(g4, me4)]); await again(pg); await open_group(pg, g4); await pg.wait_for_timeout(2000); al4.post({"t": "spot", "n": "New reef", "by": "Al", "la": 33.4, "lo": -117.7})
    await pg.click("#cwLeave"); await poll(pg, 300); up = await pg.evaluate("[document.querySelector('#cwLeave').innerText, !!document.querySelector('#cwLeaveDel').getClientRects().length]"); check("leave_a_check_in_between_doesnt_take_the_choice_away", up[0].startswith("Tap again to leave") and up[1], up)
    gone = await until(pg, "document.querySelector('#cwLeave').innerText === 'Leave' && !document.querySelector('#cwLeaveDel').getClientRects().length", 12000); await poll(pg, 600); now = await pg.evaluate(CARD); check("leave_the_choice_goes_after_8_seconds_and_a_check_draws_the_card_again", gone and "New reef" in now, [gone, now[:200]])
    await pg.evaluate(CLOSE)
    # taken out by the leader a moment before: it says nothing could be deleted, and the group goes off the phone
    g3 = grp("Third boat"); Mem(g3, "Al").make(); me3 = Mem(g3, "Mo").join(); await pg.evaluate("l => sfcT.chat.into({ groups: l })", [saved(g3, me3)]); await again(pg); await open_group(pg, g3); await pg.click("#cwLeave"); await pg.wait_for_timeout(200)
    ctx.hook = lambda m, u, d: 401 if g3["i"] in u else None; await pg.click("#cwLeaveDel"); await pg.wait_for_timeout(2000); t = await pg.evaluate(TOASTS); ctx.hook = None
    check("leave_when_the_server_took_you_out_says_nothing_was_deleted", t and "nothing could be deleted" in t[-1] and not any(c["i"] == g3["i"] for c in await pg.evaluate("sfcT.crew.list()")), t[-2:])
    check("leave_no_page_errors", not pg.errs, pg.errs); await ctx.close()

# ---------- 9. what was sent ----------
async def part_sent(b):
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]
    ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg)
    async def card(): await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(500); return await pg.evaluate(CARD)
    # a position nobody got isn't "Last sent just now"
    ctx.hook = lambda m, u, d: "down" if m == "POST" and u.endswith("/live") else None; await share(pg); c = await card()
    check("sent_nothing_through_says_not_sent_yet", "Last sent" not in c and "Not sent yet" in c and [x.sees() for x in lead] == [[], []], c)
    ctx.hook = lambda m, u, d: "down" if m == "POST" and u.endswith("/live") and g[1]["i"] in u else None; await pg.evaluate("sfcT.liveSend(true)"); await pg.wait_for_timeout(800); c = await card()
    check("sent_to_one_of_two_names_the_other", "Last sent just now" in c and "Not reaching Sam boat" in c and "reaching Pat boat" not in c, c)
    ctx.hook = None; await pg.evaluate("sfcT.liveSend(true)"); await pg.wait_for_timeout(800); c = await card()
    check("sent_to_both_says_when", "Last sent just now" in c and "Not reaching" not in c and [len(x.sees()) for x in lead] == [1, 1], c)
    # taken out of one group: it's no longer said to be getting your position, and the other goes on
    lead[0].kick(v[0].mid); await pg.evaluate("window.__toasts = []"); await pg.evaluate("sfcT.liveSend(true)"); await pg.wait_for_timeout(1200); t = " | ".join(await pg.evaluate(TOASTS)); c = await card()
    check("sent_taken_out_of_a_group_drops_it_from_the_share", "With Sam boat until" in c and "sharing your location there has stopped" in t and len(lead[1].sees()) == 1, [c, t])
    lead[1].kick(v[1].mid); await poll(pg, 1200); t = " | ".join(await pg.evaluate(TOASTS)); on = await pg.evaluate("document.querySelector('#btnLive').classList.contains('live')")
    check("sent_taken_out_of_the_last_one_ends_it", not on and "Sam boat" in t and await pg.evaluate("JSON.parse(localStorage.getItem('sfc.liveShare'))") is None, [on, t]); check("sent_live_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # the server took it and the answer was lost: Send again is the same message, not a second one
    g = grp("Dana boat"); pat, me = Mem(g, "Pat").make(), Mem(g, "Mo").join(); ctx, pg = await phone(b, "Mo", [saved(g, me)]); await ready(pg); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(800)
    ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/chat") else None; await pg.fill("#chText", "on my way"); await pg.click("#chGo"); await pg.wait_for_timeout(1200)
    n1 = len(pat.chats()); ctx.hook = None; await pg.click("#chGo"); await pg.wait_for_timeout(1500); w = await pg.evaluate(WHO)
    check("sent_again_after_a_lost_answer_is_one_message", n1 == 1 and len(pat.chats()) == 1 and w == ["You: on my way"], [n1, len(pat.chats()), w])
    await pg.fill("#chText", "on my way"); await pg.click("#chGo"); await pg.wait_for_timeout(1500); check("sent_the_same_words_on_purpose_are_two", len(pat.chats()) == 2, len(pat.chats()))
    # the answer lost and Send not tapped again: the check knows it as yours, with its Delete; the same words later are a new message
    ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/chat") else None; await pg.fill("#chText", "at the reef"); await pg.click("#chGo"); await pg.wait_for_timeout(1000); ctx.hook = None; await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(1000)
    r = await pg.evaluate("[...document.querySelectorAll('#chList li[data-c]')].filter(l => /at the reef/.test(l.textContent)).map(l => [l.querySelector('.chm b').textContent, !!l.querySelector('[data-cdel]')])"); box = await pg.input_value("#chText"); check("sent_a_lost_answer_is_still_yours_to_delete", r == [["You", True]], r); check("sent_and_the_box_is_emptied_once_it_shows", box == "", box)
    n = len(pat.chats()); await pg.fill("#chText", "at the reef"); await pg.click("#chGo"); await pg.wait_for_timeout(1500); check("sent_the_same_words_after_that_are_a_new_message", len(pat.chats()) == n + 1, [n, len(pat.chats())])
    # an answer lost, and the app closed before the next check
    ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/chat") else None; await pg.fill("#chText", "fog here"); await pg.click("#chGo"); await pg.wait_for_timeout(900)
    await pg.evaluate("(() => { const l = JSON.parse(localStorage.getItem('sfc.sendTok')); for (const k in l) for (const x of l[k]) x.at -= 6 * 60000; localStorage.setItem('sfc.sendTok', JSON.stringify(l)); })()"); await again(pg); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(200)
    n = len(pat.chats()); r = await pg.evaluate("[...document.querySelectorAll('#chList li[data-c]')].filter(l => /fog here/.test(l.textContent)).map(l => !!l.querySelector('[data-cdel]'))"); await pg.wait_for_timeout(900)
    r = await pg.evaluate("[...document.querySelectorAll('#chList li[data-c]')].filter(l => /fog here/.test(l.textContent)).map(l => !!l.querySelector('[data-cdel]'))"); check("sent_a_lost_one_is_yours_after_a_restart_too", r == [True], r); ctx.hook = None
    n = len(pat.chats()); await pg.evaluate("(() => { const f = Date.now; Date.now = () => f() + 6 * 60000; })()"); await pg.fill("#chText", "at the reef"); await pg.click("#chGo"); await pg.wait_for_timeout(1500); check("sent_the_same_words_later_are_a_new_message", len(pat.chats()) == n + 1, [n, len(pat.chats())])
    post = "(async () => { try { await sfcT.crew.send('" + g["i"] + "', { t: 'spot', n: 'Reef one', note: '', la: 33.4, lo: -117.7 }); return 'sent'; } catch (e) { return 'failed'; } })()"
    ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/posts") else None; r1 = await pg.evaluate(post); ctx.hook = None; r2 = await pg.evaluate(post); n = len(pat.posts()); r3 = await pg.evaluate(post)
    check("sent_a_spot_again_after_a_lost_answer_is_one_spot", [r1, r2, r3] == ["failed", "sent", "sent"] and n == 1 and len(pat.posts()) == 2, [r1, r2, r3, n, len(pat.posts())])
    # a spot whose answer was lost, seen by the next check: yours, with its Delete
    body = "{ t: 'spot', n: 'Reef two', note: '', la: 33.41, lo: -117.71 }"; ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/posts") else None; r1 = await pg.evaluate(post.replace("{ t: 'spot', n: 'Reef one', note: '', la: 33.4, lo: -117.7 }", body)); ctx.hook = None; await poll(pg, 1200)
    await open_group(pg, g); r = await pg.evaluate("[...document.querySelectorAll('#crewCard li[data-p]')].filter(l => /Reef two/.test(l.textContent)).map(l => !!l.querySelector('[data-del]'))"); check("sent_a_lost_spot_is_yours_to_delete", r1 == "failed" and r == [True], [r1, r])
    mine = lambda x: f"[...document.querySelectorAll('#chList li[data-c]')].filter(l => l.textContent.includes('{x}')).map(l => !!l.querySelector('[data-cdel]'))"; tries = "JSON.parse(localStorage.getItem('sfc.sendTok') || '{}')"
    later = "m => { const f = Date.now; Date.now = () => f() + m * 60000; }"
    async def chat_open(): await pg.evaluate(CLOSE); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(700)
    # the check sees the message while its own answer still hangs, then the answer fails: it's yours, the box empties, nobody gets it twice
    await chat_open(); ctx.late = 2.5; ctx.hook = lambda m, u, d: "late" if m == "POST" and u.endswith(("/chat", "/posts")) else None; n = len(pat.chats()); await pg.fill("#chText", "slow one"); await pg.click("#chGo"); await pg.wait_for_timeout(900)
    await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(700); box = await pg.input_value("#chText"); await pg.wait_for_timeout(2200); ctx.hook = None; await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(900)
    r = [box, await pg.input_value("#chText"), await pg.evaluate(mine("slow one")), len(pat.chats()) - n]; check("sent_seen_while_its_answer_hangs_is_yours_and_sent_once", r == ["slow one", "", [True], 1], r)
    await pg.evaluate(CLOSE); await pg.evaluate("window.__toasts = []"); ctx.hook = lambda m, u, d: "late" if m == "POST" and u.endswith("/posts") else None; n = len(pat.posts()); await pg.evaluate("window.__p = " + post.replace("Reef one", "Slow reef") + ", 0"); await pg.wait_for_timeout(900); await poll(pg, 3000); ctx.hook = None; await poll(pg, 900); t = await pg.evaluate(TOASTS); r2 = await pg.evaluate("window.__p")
    check("sent_a_spot_seen_while_its_answer_hangs_is_no_news_and_said_sent", not any("Slow reef" in x for x in t) and r2 == "sent" and len(pat.posts()) == n + 1, [t, r2, len(pat.posts()) - n])
    # the spot got there and the check after it failed: it's sent
    ctx.hook = lambda m, u, d: "down" if m == "GET" and "/posts" in u else None; r = await pg.evaluate(post.replace("Reef one", "Reef six")); ctx.hook = None; check("sent_a_failed_check_after_it_doesnt_unsend_a_spot", r == "sent", r)
    # the same words from hours ago (from your other copy of the app) aren't this one: the box keeps what never went
    me.chat("old words"); await poll(pg, 900); await chat_open(); await pg.evaluate(later, 180); ctx.hook = lambda m, u, d: "down" if m == "POST" and u.endswith("/chat") else None; await pg.evaluate("window.__toasts = []")
    await pg.evaluate("(() => { const k = 'sfc.srvSkew'; localStorage.removeItem(k); })()"); await pg.fill("#chText", "old words"); await pg.click("#chGo"); await pg.wait_for_timeout(900); at = await pg.evaluate(tries); ctx.hook = lambda m, u, d: (lambda j: {**j, "now": j["now"] + 3 * 3600e3}) if m == "GET" else None; await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(900)
    box = await pg.input_value("#chText"); t = await pg.evaluate(TOASTS); check("sent_older_words_like_it_dont_count_as_it", box == "old words" and not any("did go through" in x for x in t) and len(at) >= 1, [box, t, at])
    # two tries more than 5 minutes apart, both answers lost: the second asks the group first, so it has one, yours to delete
    # (no signal until the app's own check 2.5 seconds after opening is over: had it found the first one, the box would be empty and the same words a new message. The wait is a timer in the page, set after the app's
    # own and longer, so it can't end first. A clock that began with the page did, on a slow machine: GitHub, Dec 29, 2026)
    ctx.hook = None; await again(pg); await chat_open(); ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/chat") else None; await pg.fill("#chText", "fog twice"); await pg.click("#chGo"); await pg.wait_for_timeout(900)
    await pg.evaluate("(() => { const l = JSON.parse(localStorage.getItem('sfc.sendTok')); for (const k in l) for (const x of l[k]) x.at -= 6 * 60000; localStorage.setItem('sfc.sendTok', JSON.stringify(l)); })()"); ctx.off = True; await again(pg); await chat_open(); await pg.evaluate("new Promise(ok => setTimeout(ok, 2600))"); ctx.off = False; await pg.fill("#chText", "fog twice"); await pg.click("#chGo"); await pg.wait_for_timeout(900)
    two = await pg.evaluate("k => Object.entries(JSON.parse(localStorage.getItem('sfc.sendTok') || '{}')).filter(([x]) => x.endsWith(k)).map(([, l]) => l.length)", "fog twice"); await pg.fill("#chText", "something else"); ctx.hook = None; await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(1200); r = await pg.evaluate(mine("fog twice")); box = await pg.input_value("#chText")
    check("sent_two_tries_are_one_and_yours", two == [] and r == [True], [two, r]); check("sent_and_other_words_in_the_box_stay", box == "something else", box)
    # a spot a check has already shown as yours, sent again from the form still open: the same one for 5 minutes
    ctx.hook = lambda m, u, d: "lost" if m == "POST" and u.endswith("/posts") else None; r1 = await pg.evaluate(post.replace("Reef one", "Reef five")); ctx.hook = None; await poll(pg, 1200); n = len(pat.posts()); r2 = await pg.evaluate(post.replace("Reef one", "Reef five")); check("sent_a_spot_already_seen_isnt_doubled", [r1, r2] == ["failed", "sent"] and len(pat.posts()) == n, [r1, r2, n, len(pat.posts())])
    # and with the app open, what waited more than an hour goes with a check
    ctx.hook = lambda m, u, d: "down" if m == "POST" and u.endswith("/chat") else None; await chat_open(); await pg.fill("#chText", "never went"); await pg.click("#chGo"); await pg.wait_for_timeout(700); ctx.hook = None; k1 = await pg.evaluate(tries); await pg.evaluate(later, 61); await poll(pg, 900); k2 = await pg.evaluate(tries); check("sent_nothing_waits_past_an_hour_with_the_app_open", len(k1) >= 1 and k2 == {}, [k1, k2])
    # what waits for an answer (words, a position) isn't kept past an hour, nor when you leave the group
    old = {f"p|{g['i']}|{{broken": [{"del": "x" * 32, "at": now_ms()}], f"c|{g['i']}||old words": [{"del": "y" * 32, "at": now_ms() - 2 * 3600e3}], f"c|{'Q' * 22}||left words": [{"del": "z" * 32, "at": now_ms()}]}
    await pg.evaluate("v => localStorage.setItem('sfc.sendTok', JSON.stringify(v))", old); await again(pg); k = await pg.evaluate("Object.keys(JSON.parse(localStorage.getItem('sfc.sendTok') || '{}')).length"); pat.post({"t": "spot", "n": "Reef three", "by": "Pat", "la": 33.4, "lo": -117.7}); me.post({"t": "spot", "n": "Reef four", "by": "Mo", "la": 33.4, "lo": -117.7}); await poll(pg, 1200); f = await pg.evaluate(txt("#grpFeed"))
    check("sent_nothing_old_is_kept_and_a_broken_one_stops_nothing", k == 1 and "Reef three" in f and "Reef four" in f, [k, f[:300]])
    await open_group(pg, g); await pg.click("#cwLeave"); await pg.click("#cwLeave"); await pg.wait_for_timeout(800); k = await pg.evaluate("localStorage.getItem('sfc.sendTok')"); check("sent_nothing_is_kept_of_a_group_you_left", k is None, k)
    check("sent_no_page_errors", not pg.errs, pg.errs); await ctx.close()

# ---------- 10. two open copies of the app, and what the phone keeps ----------
async def tab(ctx):
    pg = await ctx.new_page(); pg.set_default_timeout(20000); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300])); return pg
KEPT = "JSON.parse(localStorage.getItem('sfc.crews')).map(c => c.n).sort()"
async def part_tabs(b):
    # a group joined in a second copy stays when the first one checks its own groups
    g, g2 = grp("Dana boat"), grp("Tuna club"); pat, lee = Mem(g, "Pat").make(), Mem(g2, "Lee").make(); me = Mem(g, "Mo").join()
    ctx, pg = await phone(b, "Mo", [saved(g, me)]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1')")
    await ready(p2, link(g2)); await p2.click("#cwJoin"); await p2.wait_for_timeout(1500); two = await p2.evaluate(KEPT)
    await pg.evaluate("(() => { const n = Date.now; Date.now = () => n() + 25 * 3600e3; })()"); await pg.evaluate(CHECK); await pg.wait_for_timeout(1500); left = await pg.evaluate(KEPT)
    check("tabs_a_check_in_one_keeps_a_group_joined_in_the_other", two == ["Dana boat", "Tuna club"] and left == two, [two, left])
    await pg.close(); await p2.close(); await ctx.close()
    # a stop in the second copy stops the first one: nothing more goes out, and nobody sees a position
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]
    ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1')"); await ready(p2); await share(pg); await p2.wait_for_timeout(500)
    up = [len(x.sees()) for x in lead]; on2 = await p2.evaluate("!!sfcT.liveShare")
    await p2.evaluate(CLOSE); await p2.evaluate("document.querySelector('#btnLive').click()"); await p2.wait_for_timeout(400); c = await p2.evaluate(CARD); await p2.click("#lvStop"); await p2.wait_for_timeout(1500); ctx.log.clear()
    await pg.evaluate("sfcT.liveSend(true)"); await pg.evaluate("sfcT.liveTick()"); await pg.wait_for_timeout(1500)
    check("tabs_the_other_copy_knows_you_are_sharing", up == [1, 1] and on2 and "Stop sharing" in c, [up, on2, c[:120]])
    check("tabs_a_stop_in_one_stops_the_other", [x.sees() for x in lead] == [[], []] and "position" not in " ".join(lives(ctx)) and not await pg.evaluate("sfcT.liveShare"), [lives(ctx), await pg.evaluate("sfcT.liveShare")])
    # the same with a position of the first copy still on its way, and no word between the copies (some browsers hold it back while a tab sleeps)
    await pg.wait_for_timeout(6000); await share(pg); await p2.wait_for_timeout(400); ctx.hook = lambda m, u, d: 1.5 if m == "POST" and u.endswith("/live") and "stop" not in d else None
    await pg.evaluate("void sfcT.liveSend(true)"); await pg.wait_for_timeout(300); await p2.evaluate(CLOSE); await p2.evaluate("document.querySelector('#btnLive').click()"); await p2.wait_for_timeout(200); await p2.click("#lvStop"); await pg.wait_for_timeout(4500); ctx.hook = None
    check("tabs_a_position_on_its_way_from_the_other_copy_comes_down_too", [x.sees() for x in lead] == [[], []], [lives(ctx), [len(x.sees()) for x in lead]])
    await pg.wait_for_timeout(5000); await share(pg); ctx.log.clear(); await pg.evaluate("localStorage.removeItem('sfc.liveShare')"); await pg.evaluate("sfcT.liveSend(true)"); await pg.wait_for_timeout(1200)   # (a page hears nothing of its own change)
    check("tabs_the_kept_share_is_read_before_each_send", "position" not in " ".join(lives(ctx)) and [x.sees() for x in lead] == [[], []], lives(ctx))
    # the same when the first copy only comes back on screen, or its 15-second look comes round
    for name, js in (("comes_back_on_screen", "document.dispatchEvent(new Event('visibilitychange'))"), ("looks_every_15_seconds", "sfcT.liveTick()")):
        await pg.wait_for_timeout(5000); await share(pg); up = [len(x.sees()) for x in lead]; await pg.evaluate("localStorage.removeItem('sfc.liveShare')"); await pg.evaluate("window.__f = navigator.geolocation.getCurrentPosition; navigator.geolocation.getCurrentPosition = () => {}, 0"); await pg.evaluate(js + ", 0"); on = await pg.evaluate("!!sfcT.liveShare"); await pg.wait_for_timeout(900)
        check(f"tabs_a_copy_that_{name}_follows", up == [1, 1] and not on and [x.sees() for x in lead] == [[], []], [up, on]); await pg.evaluate("navigator.geolocation.getCurrentPosition = window.__f, 0")
    # stopped in the other copy while this one is between two groups: the second group gets nothing
    await pg.wait_for_timeout(5000); await share(pg); await pg.wait_for_timeout(500); ctx.log.clear(); ctx.hook = lambda m, u, d: 1.2 if m == "POST" and u.endswith("/live") and "stop" not in d else None
    await pg.evaluate("void sfcT.liveSend(true)"); await pg.wait_for_timeout(300); await pg.evaluate("localStorage.removeItem('sfc.liveShare')"); await pg.wait_for_timeout(3500); ctx.hook = None
    check("tabs_between_two_groups_the_second_gets_nothing", "position" in lives(ctx, g[0]) and "position" not in lives(ctx, g[1]) and [x.sees() for x in lead] == [[], []], lives(ctx))
    # storage full: a share that couldn't be kept still goes on, and still stops
    await pg.wait_for_timeout(5000); await pg.evaluate("void (() => { window.__set = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'sfc.liveShare') throw new Error('full'); return window.__set.call(this, k, v); }; })()"); await share(pg); up = [len(x.sees()) for x in lead]
    await pg.evaluate("sfcT.liveTick()"); on = await pg.evaluate("!!sfcT.liveShare"); await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(300); await pg.click("#lvStop"); await pg.wait_for_timeout(1500)
    check("tabs_with_storage_full_sharing_and_stop_still_work", up == [1, 1] and on and [x.sees() for x in lead] == [[], []], [up, on])
    check("tabs_no_page_errors", not pg.errs and not p2.errs, [pg.errs, p2.errs]); await ctx.close()
    # the time picked ran out while the app was closed: the position comes down when it opens
    ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); await share(pg); up = [len(x.sees()) for x in lead]
    await pg.evaluate("(() => { const s = JSON.parse(localStorage.getItem('sfc.liveShare')); s.at -= 7200e3; s.until = Date.now() - 60e3; localStorage.setItem('sfc.liveShare', JSON.stringify(s)); })()"); await again(pg); await pg.wait_for_timeout(1500)
    check("kept_a_share_that_ran_out_while_closed_is_stopped", up == [1, 1] and [x.sees() for x in lead] == [[], []], [up, lives(ctx)])
    # started with the clock a day fast, then set right: it doesn't run on for a day
    await pg.wait_for_timeout(4000); await pg.evaluate("(() => { const n = Date.now; window.__now = n; Date.now = () => n() + 864e5; })()"); await pg.evaluate("sfcT.liveStart(1)"); await pg.wait_for_timeout(600); await pg.evaluate("Date.now = window.__now"); await pg.evaluate("sfcT.liveTick()"); await pg.wait_for_timeout(1200); t = await pg.evaluate(TOASTS)
    check("kept_a_share_from_a_fast_clock_ends", not await pg.evaluate("sfcT.liveShare") and "clock was changed" in t[-1], t[-2:]); check("kept_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # damaged: the app still starts
    for name, seed in (("a_share_with_no_list", {"liveShare": {"to": None, "until": now_ms() + 3600e3}}), ("a_share_of_words", {"liveShare": "on"}), ("a_kept_list_with_a_hole", {"crewKept": {g[0]["i"]: [None, {"id": "k1", "ts": now_ms() - 9e4, "by": "Pat", "x": "kept words", "at": now_ms()}]}})):
        ctx, pg = await phone(b, "Mo", [{**saved(g[0], v[0]), "gone": "soon"}], seed); await ready(pg); await pg.evaluate(f"sfcT.chat.open('{g[0]['i']}')"); await pg.wait_for_timeout(900); k = await pg.evaluate(txt("#chKept"))
        check(f"kept_{name}_doesnt_stop_the_app", not pg.errs and not await pg.evaluate("sfcT.liveShare") and ("hole" not in name or "Kept on this phone" in k), [pg.errs, k]); await ctx.close()

# ---------- 10b. one copy leaves, stops or finds a damaged list while the other is open ----------
async def part_copies(b):
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]
    # a group left in one copy while the other one shares with it and has its chat open: nothing more goes there, the other group's share goes on
    ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1')"); await ready(p2); await share(p2); up = [len(x.sees()) for x in lead]
    await p2.evaluate(CLOSE); await p2.evaluate(f"sfcT.chat.open('{g[0]['i']}')"); await p2.wait_for_timeout(900)
    await pg.evaluate(CLOSE); await pg.evaluate("i => document.querySelector(`#crewList [data-crew='${i}']`).click()", g[0]["i"]); await pg.wait_for_timeout(900); await pg.click("#cwLeave"); await pg.wait_for_timeout(200); await pg.click("#cwLeave"); await pg.wait_for_timeout(1500)
    await p2.wait_for_timeout(10500); ctx.log.clear(); await p2.evaluate("sfcT.liveSend(true)"); await p2.wait_for_timeout(1500); r = [await x.evaluate(KEPT) for x in (pg, p2)]
    check("copies_a_group_left_in_one_copy_gets_nothing_more_from_the_other", up == [1, 1] and "position" not in lives(ctx, g[0]) and "position" in lives(ctx, g[1]) and not lead[0].sees() and len(lead[1].sees()) == 1, [up, [(u, d[:20], s) for m, u, d, s in ctx.log if m == "POST"], await p2.evaluate("sfcT.liveShare"), [len(x.sees()) for x in lead]])
    check("copies_and_is_gone_from_both", r == [["Sam boat"]] * 2 and not await p2.evaluate(f"!!document.querySelector('#crewList [data-crew=\"{g[0]['i']}\"]')") and not pg.errs and not p2.errs, [r, pg.errs, p2.errs])
    await ctx.close()
    # an older copy of the app writes a list with damaged groups in it: they come to neither copy, the good ones keep their keys, and nothing written later brings them back
    v[0] = Mem(g[0], "Mo").join(); ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1')"); await ready(p2); old = await tab(ctx); await old.goto(pg.url.split("index.html")[0] + "privacy.html")
    x = grp("Broken"); bad = [{**saved(x, v[0]), "k": "short"}, {**saved(grp("No id"), v[0]), "i": 7}, None]
    await old.evaluate("l => localStorage.setItem('sfc.crews', JSON.stringify(l))", [*bad, saved(g[0], v[0])]); await pg.wait_for_timeout(900)
    r = [await x.evaluate("sfcT.crew.list().map(c => c.n).sort()") for x in (pg, p2)]; await pg.evaluate(CHECK); await p2.evaluate(CHECK); await pg.wait_for_timeout(1200); st = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))")
    check("copies_damaged_groups_from_an_older_copy_reach_no_copy", r == [["Pat boat", "Sam boat"]] * 2 and not pg.errs and not p2.errs, [r, pg.errs, p2.errs])
    check("copies_and_the_good_ones_keep_their_keys", sorted(c["k"] for c in st if c and c.get("n") != "Broken" and c.get("i") != 7) == sorted(a["k"] for a in g), st)
    await again(pg); st = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))"); check("copies_the_damaged_ones_are_out_of_the_stored_list_after_an_opening", sorted((c or {}).get("n", "?") for c in st) == ["Pat boat", "Sam boat"], st); await ctx.close()
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]
    # a copy that slept through a stop and a leave (it hears nothing until it wakes, as a page kept for Back) doesn't start sharing again when it does
    DEAF = """addEventListener('storage', e => { if (window.__deaf) e.stopImmediatePropagation(); }, true);
      { const si = window.setInterval, wp = navigator.geolocation.watchPosition.bind(navigator.geolocation), awake = f => (...a) => { if (!window.__deaf) f(...a); }; window.setInterval = (f, ...a) => si(awake(f), ...a); navigator.geolocation.watchPosition = (f, e, o) => wp(awake(f), e, o); }"""
    async def leaves(q, i): await q.evaluate(CLOSE); await q.evaluate("i => document.querySelector(`#crewList [data-crew='${i}']`).click()", i); await q.wait_for_timeout(700); await q.click("#cwLeave"); await q.wait_for_timeout(200); await q.click("#cwLeave"); await q.wait_for_timeout(1200)
    for name, js in (("shown_again", "document.dispatchEvent(new Event('visibilitychange'))"), ("come_back_to", "dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))")):
        v = [Mem(x, "Mo").join() for x in g]; ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1');" + DEAF); await ready(p2); await share(p2); up = [len(x.sees()) for x in lead]
        await p2.evaluate("window.__deaf = true"); await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(400); await pg.click("#lvStop"); await pg.wait_for_timeout(1200); await leaves(pg, g[0]["i"]); ctx.log.clear()
        await p2.evaluate(f"window.__deaf = false; {js}; 0"); await p2.wait_for_timeout(800); await p2.evaluate("sfcT.liveTick()"); await p2.evaluate("sfcT.liveSend(true)"); await p2.wait_for_timeout(1200)
        on = [await q.evaluate("!!sfcT.liveShare") for q in (pg, p2)]; out = [u for m, u, d, s in ctx.log if m == "POST" and u.endswith("/live") and "stop" not in d]; check(f"copies_a_copy_{name}_doesnt_bring_a_stopped_share_back", up == [1, 1] and on == [False, False] and not out and [x.sees() for x in lead] == [[], []] and not p2.errs, [up, on, out, p2.errs]); await ctx.close()
    # a spot card open in one copy when the other one leaves its group, and the group server can't take the leave just then: the spot isn't sent
    v = [Mem(x, "Mo").join() for x in g]; ctx, pg = await phone(b, "Mo", [saved(g[0], v[0])]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1')"); await ready(p2); await p2.evaluate("sfcT.tellAt(33.4, -117.7)"); await p2.wait_for_timeout(500)
    ctx.hook = lambda m, u, d: 429 if m == "DELETE" else None; await leaves(pg, g[0]["i"]); n0 = len(lead[0].posts()); await p2.evaluate("window.__toasts = []"); await p2.evaluate("document.querySelector('#cwSend') && document.querySelector('#cwSend').click()"); await p2.wait_for_timeout(1500); t = await p2.evaluate(TOASTS); ctx.hook = None
    check("copies_a_spot_isnt_sent_to_a_group_left_in_the_other_copy", len(lead[0].posts()) == n0 and await p2.evaluate("Object.keys(JSON.parse(localStorage.getItem('sfc.crewPosts') || '{}')).length") == 0 and not p2.errs, [n0, len(lead[0].posts()), t, p2.errs])
    check("copies_and_the_card_says_why", any("No longer on this phone: “Pat boat”. Nothing was sent there." in x for x in t) and not any("signal" in x or "Sent" in x for x in t), t); await ctx.close()
    # the same with a chat message
    v = [Mem(x, "Mo").join() for x in g]; ctx, pg = await phone(b, "Mo", [saved(g[0], v[0])]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1');" + DEAF); await ready(p2); await p2.evaluate(f"sfcT.chat.open('{g[0]['i']}')"); await p2.wait_for_timeout(700); await p2.fill("#chText", "at the kelp")
    ctx.hook = lambda m, u, d: 429 if m == "DELETE" else None; await p2.evaluate("window.__deaf = true"); await leaves(pg, g[0]["i"]); n0 = len(lead[0].chats()); await p2.evaluate("window.__toasts = []"); await p2.evaluate("document.querySelector('#chGo').click()"); await p2.wait_for_timeout(1500); t = await p2.evaluate(TOASTS); ctx.hook = None
    check("copies_a_message_isnt_sent_to_a_group_left_in_the_other_copy", len(lead[0].chats()) == n0 and not p2.errs, [n0, len(lead[0].chats()), t, p2.errs]); check("copies_and_the_chat_says_why", any("No longer on this phone: “Pat boat”. Your message wasn’t sent." in x for x in t) and not any("signal" in x for x in t), t); await ctx.close()
    # left and joined again in one copy, with the group server not answering the join yet, while the other one slept: when that one wakes, its old member id isn't put beside the new key, and the join still goes through
    v = [Mem(x, "Mo").join() for x in g]; ctx, pg = await phone(b, "Mo", [saved(g[0], v[0])]); await ready(pg); p2 = await tab(ctx); await p2.add_init_script("sessionStorage.setItem('seeded', '1');" + DEAF); await ready(p2); await p2.evaluate("window.__deaf = true"); await leaves(pg, g[0]["i"]); n0 = len(lead[0].mids())
    ctx.hook = lambda m, u, d: 429 if u.endswith("/join") else None; await pg.evaluate("h => { location.hash = h; }", link(g[0]).split("#")[1]); await pg.wait_for_selector("#cwJoin"); await pg.click("#cwJoin"); await pg.wait_for_timeout(1200); one = (await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))"))[0]
    await p2.evaluate("window.__deaf = false; document.dispatchEvent(new Event('visibilitychange')); 0"); await p2.wait_for_timeout(1000); two = (await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))"))[0]
    check("copies_joined_again_the_old_member_id_stays_away", one["m"] != v[0].m and "mid" not in one and two["m"] == one["m"] and two.get("mid") != v[0].mid, [one, two])
    ctx.hook = None; await pg.evaluate(CHECK); await pg.wait_for_timeout(2000); two = (await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews'))"))[0]
    check("copies_and_the_join_goes_through", len(lead[0].mids()) == n0 + 1 and two["m"] == one["m"] and two.get("mid") in lead[0].mids() and not two.get("gone") and not pg.errs and not p2.errs, [n0, lead[0].mids(), two, pg.errs, p2.errs]); await ctx.close()
    # a stored row that was damaged takes nothing from a copy that has it whole, and is put right; a group left stays left when an old list with no joining time comes back
    v = [Mem(x, "Mo").join() for x in g]; ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg); old = await tab(ctx); await old.goto(pg.url.split("index.html")[0] + "privacy.html"); PUT = "l => localStorage.setItem('sfc.crews', JSON.stringify(l))"
    F = ("i", "k", "j", "m", "mid", "n", "at"); WHOLE = "JSON.parse(localStorage.getItem('sfc.crews'))"; was = {c["i"]: [c.get(q) for q in F] for c in await pg.evaluate(WHOLE)}
    for name, x in (("a_member_key", {"m": "xx"}), ("no_member_key", {"m": None, "mid": None}), ("an_invite", {"j": 5}), ("a_name", {"n": None}), ("a_joining_time", {"at": "x"})):
        l = await pg.evaluate(WHOLE); await old.evaluate(PUT, [{q: w for q, w in {**c, **x}.items() if w is not None} if c["i"] == g[0]["i"] else c for c in l]); await pg.wait_for_timeout(500); now = {c["i"]: [c.get(q) for q in F] for c in await pg.evaluate(WHOLE)}
        check(f"copies_a_stored_row_with_{name}_damaged_takes_nothing", now == was and all(was[i][3] for i in was), [now, was])
    l = [{q: w for q, w in c.items() if q != "at"} for c in await pg.evaluate(WHOLE)]; await leaves(pg, g[0]["i"]); await pg.goto(pg.url.split("index.html")[0] + "privacy.html"); await old.evaluate(PUT, l); await ready(pg)
    r = await pg.evaluate("sfcT.crew.list().map(c => c.n)"); check("copies_a_group_left_stays_left_when_an_old_list_has_no_joining_time", r == ["Sam boat"] and not pg.errs, [r, pg.errs]); await ctx.close()

# ---------- 11. a group you're no longer in, the last one out, and who's picked ----------
async def part_out(b):
    g = [grp("Pat boat"), grp("Sam boat"), grp("Lee boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]
    async def card(): await pg.evaluate(CLOSE); await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(600)
    ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)], {"crewLast": [g[0]["i"]]}); await ready(pg)
    await card(); p0 = await pg.evaluate(PICK); await pg.click("#lvGo"); await pg.wait_for_timeout(500); t = await pg.evaluate(TOASTS)
    check("out_nobody_is_picked_until_you_have", p0["to"] == [] and "Pick at least one" in t[-1] and [x.sees() for x in lead] == [[], [], []], [p0, t[-1:]])
    await pg.click(f'#lvWhich button[data-g="{g[0]["i"]}"]'); await pg.click(f'#lvWhich button[data-g="{g[1]["i"]}"]'); await pg.click("#lvGo"); await pg.wait_for_timeout(1500); await pg.click("#lvStop"); await pg.wait_for_timeout(800); await card(); p1 = await pg.evaluate(PICK)
    check("out_then_the_ones_you_shared_with_last_time", p1["to"] == sorted([g[0]["i"], g[1]["i"]]), p1)
    # taken out of one, with a boat of its on the map
    lead[0].live(33.3, -117.6); await pg.evaluate("sfcT.livePoll(true)"); await pg.wait_for_timeout(600); boats = "document.querySelectorAll('.livem').length"; n0 = await pg.evaluate(boats)
    lead[0].kick(v[0].mid); await poll(pg, 1500); n1 = await pg.evaluate(boats); await card(); p2 = await pg.evaluate(PICK); ch = await pg.evaluate("[...document.querySelectorAll('#lvWhich button')].map(b => b.dataset.g)")
    check("out_a_group_that_took_you_out_shows_no_boat", n0 == 1 and n1 == 0, [n0, n1]); check("out_and_isnt_offered_for_sharing", g[0]["i"] not in ch and len(ch) == 2 and p2["to"] == [g[1]["i"]], [ch, p2])
    # taken out while the card is open: Start doesn't say it shares there
    await pg.evaluate("window.__toasts = []"); ctx.hook = lambda m, u, d: 401 if g[1]["i"] in u else None; await poll(pg, 1200); await pg.click("#lvGo"); await pg.wait_for_timeout(600); t = await pg.evaluate(TOASTS); p3 = await pg.evaluate(PICK)
    check("out_taken_out_with_the_card_open_doesnt_say_it_shares", not await pg.evaluate("sfcT.liveShare") and "no longer in “Sam boat”" in t[-1] and "Sharing your location with" not in " ".join(t) and p3["to"] == [], [t, p3])
    await pg.evaluate("i => localStorage.setItem('sfc.liveShare', JSON.stringify({ to: [i], at: Date.now(), until: Date.now() + 3600e3 }))", g[1]["i"]); await again(pg); b1 = await pg.evaluate("document.querySelector('#btnLive').classList.contains('live')"); t = await pg.evaluate(TOASTS)
    check("out_nor_after_a_restart", not b1 and not any("Still sharing" in x for x in t), [b1, t]); ctx.hook = None; await poll(pg, 1200)
    # a spot isn't aimed at another group because the usual one is gone
    await pg.evaluate("i => localStorage.setItem('sfc.crewLast', JSON.stringify([i]))", g[0]["i"]); await pg.evaluate(CLOSE); await pg.evaluate("sfcT.tellAt(33.4, -117.7)"); await pg.wait_for_timeout(400); w = await pg.evaluate("[[...document.querySelectorAll('#cwWhich button.on')].length, document.querySelectorAll('#cwWhich button').length, document.querySelector('#cwSend').textContent]")
    await pg.click("#cwSend"); await pg.wait_for_timeout(800); n = [len(x.posts()) for x in lead[1:]]; await pg.click(f'#cwWhich button[data-g="{g[2]["i"]}"]'); s = await pg.inner_text("#cwSend"); check("out_a_spot_isnt_aimed_at_another_group", w == [0, 2, "Send"] and n == [0, 0] and "Lee boat" in s, [w, n, s])
    # with only one group left, and the usual one gone, it's still asked
    ctx.hook = lambda m, u, d: 401 if g[1]["i"] in u else None; await poll(pg, 1200); await pg.evaluate(CLOSE); await pg.evaluate("sfcT.tellAt(33.4, -117.7)"); await pg.wait_for_timeout(400); w = await pg.evaluate("[document.querySelectorAll('#cwWhich button').length, document.querySelectorAll('#cwWhich button.on').length]"); await pg.click("#cwSend"); await pg.wait_for_timeout(500)
    await pg.evaluate("i => localStorage.setItem('sfc.liveLast', JSON.stringify([i]))", g[0]["i"]); await card(); p4 = await pg.evaluate("[document.querySelectorAll('#lvWhich button').length, document.querySelectorAll('#lvWhich button.on').length]"); check("out_the_only_one_left_is_asked_too", w == [1, 0] and p4 == [1, 0] and not lead[2].posts(), [w, p4]); ctx.hook = None; await poll(pg, 1200)
    # the last one out hears that the group goes with them
    alone = grp("Solo boat"); sm = Mem(alone, "Mo").make(); await pg.evaluate("l => sfcT.chat.into({ groups: l })", [saved(alone, sm, own=True), {**saved(g[2], v[2]), "i": "Z" * 22, "j": "broken"}]); names = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews')).map(c => [c.n, !!c.j])")
    check("out_a_backup_group_with_only_a_damaged_invite_comes_back", ["Lee boat", False] in names and ["Solo boat", True] in names, names)
    await again(pg); await open_group(pg, alone); await pg.click("#cwLeave"); w1 = await pg.inner_text("#cwLeave"); await open_group(pg, g[1]); await pg.click("#cwLeave"); w2 = await pg.inner_text("#cwLeave")
    check("out_the_last_one_hears_the_group_is_deleted", "last one here" in w1 and "deleted" in w1 and "longest-standing" not in w1 and "last one" not in w2, [w1, w2])
    check("out_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # a leave that waits for signal while others are being sent again: none is lost
    ctx, pg = await phone(b, "Mo", [saved(g[2], v[2]), saved(alone, sm)], {"crewLeaving": [{"i": g[1]["i"], "m": v[1].m, "at": now_ms()}]}); ctx.hook = lambda m, u, d: ("down" if g[2]["i"] in u else 1.5) if m == "DELETE" else None; await ready(pg)
    await pg.evaluate("void sfcT.crew.poll()"); await pg.wait_for_timeout(300); await open_group(pg, g[2]); await pg.click("#cwLeave"); await pg.click("#cwLeave"); await pg.wait_for_timeout(2500); q = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crewLeaving') || '[]').map(x => x.i)")
    ctx.hook = None; await poll(pg, 1500); check("out_a_leave_queued_meanwhile_isnt_lost", g[2]["i"] in q and v[2].mid not in lead[2].mids() and v[1].mid not in lead[1].mids(), [q, len(lead[2].mids())]); await ctx.close()

# ---------- 12. names that look the same ----------
async def part_looks(b):
    g = grp("Dana boat"); pat = Mem(g, "Pat").make(); me = Mem(g, "Mo").join(); odd = ["Pat\u2063", "Pat\u202c", "\u3164Pat", "P\u0430t", "\u03a1at", "P a t", "Pat\u2800"]; ms = [Mem(g, n).join() for n in odd]; lee = Mem(g, "Lee").join(); lee.chat("plain")
    for i, m in enumerate(ms): m.chat(f"words {i}")
    ctx, pg = await phone(b, "Mo", [saved(g, me)]); await ready(pg); await poll(pg, 1200); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(1500); w = await pg.evaluate(WHO)
    zed = Mem(g, "Zed").join(); zed.chat("from zed"); await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(1200); zed.rename("Pat"); await poll(pg, 1200); zed.leave(); await poll(pg, 1500); z = [x for x in await pg.evaluate(WHO) if "from zed" in x]
    check("looks_who_left_isnt_shown_under_a_members_name", z == ["Someone (left the group): from zed"], z)
    check("looks_every_look_alike_gets_a_number", len(w) == 8 and sum(bool(re.search(r"\(\d\): words", x)) for x in w) == 7 and "Lee: plain" in w, w)
    f = grp("Pat"); fp = Mem(f, "Pat").make(2); fm = Mem(f, "Mo").join(); await pg.evaluate(CLOSE); await pg.evaluate("l => sfcT.chat.into({ groups: l })", [saved(f, fm, pr=1, fm=fp.mid)]); await pg.wait_for_timeout(500)
    f2 = grp(""); Mem(f2, "P\u0430t\u200b").make(2); await pg.evaluate(f"location.hash = {json.dumps(link(f2, 'friend', f='P' + chr(0x430) + 't' + chr(0x200b))[10:])}"); await pg.wait_for_timeout(900); c = await pg.evaluate(CARD)
    h = grp("Lee boat"); Mem(h, "Pat").make(); m2 = Mem(h, "Mo").join(); [Mem(h, n).join().chat("hi") for n in ("Ai", "AI", "Al")]; ctx2, p2 = await phone(b, "Mo", [saved(h, m2)]); await ready(p2); await poll(p2, 1200); await p2.evaluate(f"sfcT.chat.open('{h['i']}')"); await p2.wait_for_timeout(1500); w = await p2.evaluate(WHO)
    check("looks_no_two_share_a_number", w == ["Ai: hi", "AI (2): hi", "Al (3): hi"], w); await ctx2.close()
    check("looks_a_friend_request_too", "wants to be friends" in c and "already have a friend called" in c, c[:400])
    a, s = (urllib.request.urlopen(BASE + x).read().decode() for x in ("app.js", "sw.js")); same = await pg.evaluate("async src => { const f = eval(src); return ['P\u0430t', 'Pat\u2063', '\u3164 pat', 'Pam'].map(n => f('Pat', n)).concat([f('Al', 'AI'), f('Bill', 'BiII'), f('MIA', 'Mia'), f('Al', 'Ai'), f('Ian', 'Lan'), f('Kyle', 'kyIe'), f('Lee', 'Iee')]); }", "(() => { " + s[s.index("const LOOKS"):s.index("async function pushNote")] + " return nameSame; })()")
    check("looks_notifications_use_the_same_rule", same == [True, True, True, False, True, True, True, False, False, True, False], same); check("looks_no_page_errors", not pg.errs, pg.errs); await ctx.close()

# ---------- 13. the privacy page ----------
async def part_page(b):
    ctx = await b.new_context(viewport={"width": 320, "height": 700}); pg = await ctx.new_page(); await pg.goto(BASE + "privacy.html"); t = await pg.evaluate("document.body.innerText.replace(/\\s+/g, ' ')")
    check("page_names_come_from_the_member_list", "nobody can write as someone else" not in t and "comes from the group's member list" in t, "")
    check("page_says_when_a_stop_reaches_the_group", "drops it at once" not in t and re.search(r"with a signal your last position goes at once[^.]*without one[^.]*within 20 minutes", t), "")
    check("page_says_removing_keeps_the_key", re.search(r"[Rr]emoving someone doesn't change the group's key[^.]*start a new group", t), ""); check("page_says_a_link_stays_in_the_history", re.search(r"invite link you open can stay in (your|the) browser's history", t), "")
    check("page_fits_a_320_px_screen", await pg.evaluate("document.documentElement.scrollWidth <= 320")); await ctx.close()

# ---------- 14. sent again later, and picked again (the last fresh check, Dec 24) ----------
async def part_later(b):
    later = "m => { const f = Date.now; Date.now = () => f() + m * 60000; }"; spot = "[...document.querySelectorAll('#cwKind button')].find(b => b.dataset.k === 'spot').click()"
    lost = lambda what: (lambda m, u, d: "lost" if m == "POST" and u.endswith(what) else None)
    g = grp("Dana boat"); pat, me = Mem(g, "Pat").make(), Mem(g, "Mo").join(); ctx, pg = await phone(b, "Mo", [saved(g, me)]); await ready(pg)
    # a spot whose answer was lost, then seen by a check: it says so, and Send again 6 minutes later is the same spot
    await pg.evaluate("sfcT.tellAt(33.4, -117.7)"); await pg.wait_for_timeout(400); await pg.evaluate(spot); await pg.fill("#cwSpot", "Reef nine"); ctx.hook = lost("/posts"); await pg.evaluate("window.__toasts = []"); await pg.click("#cwSend"); await pg.wait_for_timeout(1200); ctx.hook = None   # (listening from before the tap: the app's own check, 2.5 s after it opens, may be the one that finds it)
    await poll(pg, 1500); t = await pg.evaluate(TOASTS); check("later_a_spot_that_got_through_says_so", any("spot did go through" in x for x in t), t)
    await pg.evaluate(later, 6); await pg.click("#cwSend"); await pg.wait_for_timeout(1500); check("later_sent_again_after_6_minutes_is_one_spot", len(pat.posts()) == 1, len(pat.posts()))
    # with no check in between: the group is asked first
    await pg.evaluate("sfcT.tellAt(33.4, -117.7)"); await pg.wait_for_timeout(400); await pg.evaluate(spot); await pg.fill("#cwSpot", "Reef ten"); ctx.hook = lost("/posts"); await pg.click("#cwSend"); await pg.wait_for_timeout(1200); ctx.hook = None
    await pg.evaluate(later, 6); await pg.click("#cwSend"); await pg.wait_for_timeout(1500); check("later_a_spot_nobody_checked_for_is_one_too", len(pat.posts()) == 2, len(pat.posts()))
    await pg.evaluate(CLOSE); await pg.evaluate(f"sfcT.chat.open('{g['i']}')"); await pg.wait_for_timeout(700)
    ctx.hook = lost("/chat"); await pg.fill("#chText", "at the buoy"); await pg.click("#chGo"); await pg.wait_for_timeout(1000); ctx.hook = None; await pg.evaluate(later, 6); await pg.click("#chGo"); await pg.wait_for_timeout(1500); box = await pg.input_value("#chText")
    check("later_a_message_nobody_checked_for_is_one", len(pat.chats()) == 1 and box == "", [len(pat.chats()), box])
    ctx.hook = lambda m, u, d: "down" if m == "POST" and u.endswith("/chat") else None; await pg.fill("#chText", "never got out"); await pg.click("#chGo"); await pg.wait_for_timeout(1000); ctx.hook = None; await pg.evaluate(later, 6); await pg.click("#chGo"); await pg.wait_for_timeout(1500)
    check("later_one_that_never_went_goes_then", len(pat.chats()) == 2, len(pat.chats()))
    # a bite is a new fish 6 minutes later
    n = len(pat.posts()); bite = f"sfcT.crew.send('{g['i']}', {{ t: 'bite', sp: 'Yellowtail', c: '', note: '', la: 33.41, lo: -117.71 }}).then(() => 'sent', () => 'failed')"
    ctx.hook = lost("/posts"); r1 = await pg.evaluate(bite); ctx.hook = None; await poll(pg, 1200); await pg.evaluate(later, 6); r2 = await pg.evaluate(bite); check("later_a_bite_like_it_is_a_new_one", [r1, r2] == ["failed", "sent"] and len(pat.posts()) == n + 2, [r1, r2, len(pat.posts()) - n])
    # a check shows the message while its answer hangs, then the answer fails: nothing says it couldn't be sent
    await pg.evaluate("window.__toasts = []"); n = len(pat.chats()); ctx.late = 3; ctx.hook = lambda m, u, d: "late" if m == "POST" and u.endswith("/chat") else None
    await pg.fill("#chText", "slow two"); await pg.click("#chGo"); await pg.wait_for_timeout(900); await pg.evaluate("sfcT.chat.tick()"); await pg.wait_for_timeout(2900); ctx.hook = None; t = await pg.evaluate(TOASTS); box = await pg.input_value("#chText")
    check("later_a_message_on_the_list_is_never_said_unsent", not any("Couldn" in x for x in t) and box == "" and len(pat.chats()) == n + 1, [t, box, len(pat.chats()) - n]); check("later_no_page_errors", not pg.errs, pg.errs); await ctx.close()
    # first time sharing, two groups, one picked, and that one takes you out while the card is open: the other is never picked for you
    g = [grp("Pat boat"), grp("Sam boat")]; lead = [Mem(x, "Pat").make() for x in g]; v = [Mem(x, "Mo").join() for x in g]; ctx, pg = await phone(b, "Mo", [saved(a, c) for a, c in zip(g, v)]); await ready(pg)
    await pg.evaluate("document.querySelector('#btnLive').click()"); await pg.wait_for_timeout(500); await pg.click(f'#lvWhich button[data-g="{g[0]["i"]}"]'); lead[0].kick(v[0].mid); await poll(pg, 1500)
    await pg.click("#lvGo"); await pg.wait_for_timeout(700); on = await pg.evaluate("[...document.querySelectorAll('#lvWhich button')].map(b => [b.textContent.trim(), b.classList.contains('on')])"); await pg.click("#lvGo"); await pg.wait_for_timeout(2000)
    check("later_the_group_left_over_isnt_picked_for_you", len(on) == 1 and "Sam boat" in on[0][0] and not on[0][1] and lead[1].sees() == [], [on, len(lead[1].sees())]); await ctx.close()

# ---------- run ----------
ALL = [("live", part_live), ("stop", part_stop), ("names", part_names), ("twins", part_twins), ("times", part_times), ("damaged", part_damaged), ("remove", part_remove), ("leave", part_leave), ("sent", part_sent), ("tabs", part_tabs), ("copies", part_copies), ("out", part_out), ("looks", part_looks), ("page", part_page), ("later", part_later)]
async def run():
    global DEV
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, f in ALL:
            if PARTS and name not in PARTS: continue
            print(f"-- {name}", flush=True); DEV.close(); DEV = DevServer()   # its own server: one takes only so many new groups a day
            try: await f(b)
            except Exception as e: check(f"{name}_ran_to_its_end", False, f"{type(e).__name__}: {e}")   # noqa: BLE001 the other parts still run
        await b.close()
try: asyncio.run(run())
finally: DEV.close()
print(f"FAILED: {len(fails)} of {len(fails) + n_ok}: {', '.join(fails)}" if fails else f"ALL PASS: {n_ok} checks")
sys.exit(1 if fails else 0)
