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
 9. The privacy page

    python3 tools/run_gate.py --only test_groups_privacy.py
    (one part while working on it: python3 tools/test_groups_privacy.py http://127.0.0.1:8796/ live stop)
"""
import asyncio, base64, hashlib, json, os, pathlib, re, sys, time, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer, API
from playwright.async_api import async_playwright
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

class Mem:   # a member of a group with no app: what any phone holding the group's link can send and read
    def __init__(self, g, name): self.g, self.name, self.m, self.mid = g, name, b64u(os.urandom(32)), None
    def inv(self): return b64u(hashlib.sha256(("sfc-join:" + self.g["j"]).encode()).digest())
    def seal(self, aad, obj):
        iv = os.urandom(12); return {"ct": b64u(AESGCM(unb64u(self.g["k"])).encrypt(iv, json.dumps(obj).encode(), aad.encode())), "iv": b64u(iv)}
    def open(self, aad, b): return json.loads(AESGCM(unb64u(self.g["k"])).decrypt(unb64u(b["iv"]), unb64u(b["ct"]), aad.encode()))
    def path(self, p): return f"/v1/crews/{self.g['i']}/{p}"
    def box(self): return self.seal("name:" + self.g["i"], {"n": self.name})
    def make(self, mx=None):
        s, r = DEV.call("POST", "/v1/crews", {"id": self.g["i"], "auth": sha(self.inv()), "mtok": sha(self.m), "name": self.box(), **({"max": mx} if mx else {})}); assert s == 201, (s, r); self.mid = r["mid"]; return self
    def join(self):
        s, r = DEV.call("POST", self.path("join"), {"mtok": sha(self.m), "name": self.box()}, self.inv()); assert r.get("mid"), (s, r); self.mid = r["mid"]; return self
    def rename(self, n): self.name = n; return DEV.call("POST", self.path("members/me/name"), {"name": self.box()}, self.m)[0]
    def leave(self): return DEV.call("DELETE", self.path("members/me"), None, self.m)[0]
    def post(self, d, tok="x"): return DEV.call("POST", self.path("posts"), {**self.seal(self.g["i"], {"v": 1, **d}), "del": sha(tok)}, self.m)[1]
    def chat(self, x, by=None, tok="x", **k): return DEV.call("POST", self.path("chat"), {**self.seal("chat:" + self.g["i"], {"v": 1, "x": x, "by": by or self.name, **k}), "del": sha(tok)}, self.m)[1]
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
    answer with, or a function that changes the server's answer. ctx.log: every call to the group server, in the order it got there."""
    ctx = await b.new_context(service_workers="allow" if sw else "block", viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                              geolocation={"latitude": 33.45, "longitude": -117.72, "accuracy": 8}, permissions=list(perms))
    ctx.hook, ctx.log, ctx.off = None, [], False
    await fresh_data(ctx)
    async def api(route):
        u, meth, body = route.request.url[len(API):], route.request.method, route.request.post_data or ""
        try:
            if ctx.off: await route.abort("internetdisconnected"); return
            h = ctx.hook(meth, u, body) if ctx.hook else None
            if h == "down": await route.abort("connectionfailed"); return
            if isinstance(h, int) and not isinstance(h, bool) and h >= 400: ctx.log.append((meth, u, body, h)); await route.fulfill(status=h, content_type="application/json", body='{"error":"x"}'); return
            if isinstance(h, (int, float)) and h: await asyncio.sleep(h)
            r = await route.fetch(url=DEV.base + u); ctx.log.append((meth, u, body, r.status))
            if callable(h): await route.fulfill(response=r, body=json.dumps(h(await r.json())))
            else: await route.fulfill(response=r)
        except Exception: pass   # noqa: BLE001 the page let go of the call, or closed
    await ctx.route(API + "/**", api)
    kv = {"state": STATE, "ver": "9.9.9", "portSet": 1, "bkNudge": now_ms(), "tipsSeen": 1, "test": 1, **({"crewMe": name} if name else {}), **({"crews": list(crews)} if crews else {}), **(seed or {})}
    js = "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
    await ctx.add_init_script("if (location.protocol.startsWith('http') && !sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); " + js + " }"
                              + "Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { window.__copied = t; } } }); navigator.share = async o => { (window.__shared = window.__shared || []).push(o); };"
                              + "window.__toasts = []; addEventListener('DOMContentLoaded', () => { const t = document.querySelector('#toast'); if (t) new MutationObserver(() => { if (!t.hidden && t.textContent) window.__toasts.push(t.textContent); }).observe(t, { childList: true, characterData: true, subtree: true }); });" + extra)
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
async def poll(pg, ms=600): await pg.evaluate("sfcT.crew.poll()"); await pg.wait_for_timeout(ms)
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
    ctx, pg = await phone(b, None, crews, {"crewLast": [club["i"]]})
    ctx.hook = lambda m, u, d: 1.0 if m == "GET" and u.endswith("/live") else None   # the check takes a moment, as on the water
    await ready(pg)
    # from the friend's own card: just them, one hour, a name half typed
    await pg.evaluate(f"sfcT.friends.open('{pal['i']}')"); await pg.wait_for_timeout(1200); await pg.click("#frLive"); await pg.wait_for_timeout(300)
    first = await pg.evaluate(PICK); await pg.click('#lvFor button[data-h="1"]'); await pg.fill("#cwMe", "Moe")
    lee.live(33.3, -117.6); await pg.wait_for_timeout(4500); p1 = await pg.evaluate(PICK); now = await pg.evaluate(CARD)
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
    ctx, pg = await phone(b, "Mo", crews, {"crewLast": [x["i"] for x in g]}); await ready(pg)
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
    await ctx.close()

# ---------- run ----------
ALL = [("live", part_live), ("stop", part_stop)]
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for name, f in ALL:
            if PARTS and name not in PARTS: continue
            print(f"-- {name}", flush=True)
            try: await f(b)
            except Exception as e: check(f"{name}_ran_to_its_end", False, f"{type(e).__name__}: {e}")   # noqa: BLE001 the other parts still run
        await b.close()
try: asyncio.run(run())
finally: DEV.close()
print(f"FAILED: {len(fails)} of {len(fails) + n_ok}: {', '.join(fails)}" if fails else f"ALL PASS: {n_ok} checks")
sys.exit(1 if fails else 0)
