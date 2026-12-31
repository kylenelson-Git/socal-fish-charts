"""The connection points (Dec 23, 2026: criteria 9 to 13 and 28): the few fixed places where another site made from this app's code plugs in.
All names and positions here are made up. The stand-in for the other site's script is written in this file; nothing outside is asked.
- nothing plugged in: the app is as it was; #account and #subscribe open Settings, with no card
- one line in index.html holds what differs per site: shared links, the Friends server, the feedback form, the backup words, privacy and terms
- the plugged-in script hears 'ready' (late too), draws its card at the top of Settings, and gets pages with a title and Back
- a script that is missing, crashes, or never answers takes only itself out: the map, spots and Settings work, and the card says so
- a backup made on that site says so, and fishing groups in any other file are left out there

    python3 tools/run_gate.py --only test_connection_points.py
"""
import asyncio, json, re, sys, time, pathlib
ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails, errs = {}, [], []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:700]}"
    if not ok: fails.append(name)
META, SPOT = "<meta name=\"sfc-site\" content='{}'>", "<!-- site scripts -->"
MARK = {"id": "m0000000a", "name": "Alpha", "lat": 32.61, "lon": -117.35, "type": "pin", "t": "2026-12-01T00:00:00.000Z"}
G = {"i": "A" * 22, "k": "B" * 43, "j": "C" * 43, "n": "Test boat", "at": 1764950000000, "own": True}
SITE = {"edition": "other", "share": "https://app.example.com/chart/", "friends": "https://friends.example.com", "feedbackKey": "11111111-2222-3333-4444-555555555555",
        "backupNote": "Words of the other site <b>here</b>.", "privacy": "privacy", "terms": "terms"}
# the stand-in: what the other site's script does, each notice kept in __heard
PLUG = """(() => { const d = window.sfcDoor, n = window.__heard = []; window.__n = 0;
  d.on('ready', () => n.push('ready'));
  d.on('settings', e => { n.push('settings'); window.__top = e.top; e.top.innerHTML = '<div class="hsetcard"><div><h2>Account</h2><p>Signed out ' + (++window.__n) + '</p><button class="btn" id="tAcc">Open</button></div></div>'; e.top.querySelector('#tAcc').onclick = () => d.open('account'); });
  d.on('page', e => { n.push('page ' + e.name); d.title({ account: 'Account', subscribe: 'Subscribe' }[e.name] || 'Other'); e.root.innerHTML = '<div class="hsetcard"><div><h2>' + e.name + ' card</h2><p style="height:1200px">Long</p><button class="btn" id="tNext">Next</button></div></div>'; e.root.querySelector('#tNext').onclick = () => d.open('subscribe'); });
  d.on('left', e => n.push('left ' + e.name)); %s; d.pages({ account: 'settings', subscribe: 'settings', sync: 'account' }); })();"""
async def phone(b, site=None, script=None, seed=None, tag='<script src="other/app.js"></script>'):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    st = {"sfc.state": {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}, "sfc.ver": "9.9.9", "sfc.tipsSeen": 1, "sfc.portSet": 1, "sfc.marks": [MARK], **(seed or {})}
    await ctx.add_init_script("if (!localStorage.getItem('seeded')) { localStorage.setItem('seeded', '1'); localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); for (const [k, v] of Object.entries(%s)) localStorage.setItem(k, JSON.stringify(v)); }" % json.dumps(st)
        + "window.__shared = []; navigator.share = async o => { __shared.push(o); }; navigator.canShare = () => true;")
    await fresh_data(ctx)
    if site is not None or script is not None:
        async def page(route):
            r = await route.fetch(); t = await r.text()
            if site is not None: t = t.replace(META, "<meta name=\"sfc-site\" content='%s'>" % json.dumps(site).replace("&", "&amp;").replace("'", "&#39;"))
            if script is not None: t = t.replace(SPOT, tag)
            await route.fulfill(response=r, body=t)
        await ctx.route(re.compile(r"/(index\.html)?(\?[^#]*)?(#.*)?$"), page)
        async def js(route):
            if script == "missing": await route.fulfill(status=404, body="no")
            elif script == "hangs": pass   # never answered
            else: await route.fulfill(content_type="text/javascript", body=script or "")
        await ctx.route("**/other/app.js", js)
    return ctx
async def tab(ctx, at="index.html#map", ready=True):
    pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.asks = []; pg.on("request", lambda r: pg.asks.append(r.url)); pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + at, wait_until="commit", timeout=60000)
    if ready: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
    await pg.wait_for_timeout(700); return pg
VIS = "s => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; }"
async def see(pg, s): return await pg.evaluate(VIS, s)
async def heard(pg): return await pg.evaluate("(window.__heard || []).splice(0)")
async def at(pg): return await pg.evaluate("""() => { const v = s => { const e = document.querySelector(s); return !!e && e.getClientRects().length > 0; }, h = document.querySelector('#hset');
  return { hash: location.hash, search: location.search, sec: document.body.dataset.sec, title: h && !h.hidden ? h.querySelector('h1').textContent.trim() : null, screen: v('#hset #screenPick, #hset [data-screen]'), root: [...document.querySelectorAll('#hset #hsetCards h2')].filter(x => x.getClientRects().length).map(x => x.textContent)[0] || null, top: h ? Math.round(h.scrollTop) : 0 }; }""")
async def go(pg, js, ms=350): await pg.evaluate(js + "; 0"); await pg.wait_for_timeout(ms)
async def back(pg): await go(pg, "history.back()")
async def told(pg, k): return await pg.evaluate("k => sfcDoor.can(k)", k)

def the_lines():
    h = (ROOT.parent / "web" / "index.html").read_text()
    check("marked_lines_once_each", [h.count(META), h.count(SPOT), h.count('http-equiv="Content-Security-Policy"')] == [1, 1, 1] and h.index("app.js\"></script>") < h.index(SPOT) < h.index("</body>"), [h.count(META), h.count(SPOT)])

async def nothing_plugged_in(b):
    ctx = await phone(b); pg = await tab(ctx)
    check("free_door_is_there_and_empty", await pg.evaluate("[JSON.stringify(sfcDoor.site), sfcDoor.gate, sfcDoor.can('currents')]") == ["{}", None, True])
    for h in ("account", "subscribe"):
        await go(pg, f"location.hash = '#{h}'", 500); a = await at(pg); check(f"free_{h}_opens_settings", a["sec"] == "settings" and a["title"] == "Settings" and a["screen"] and a["root"] != "Account", a)
        await back(pg); check(f"free_{h}_back_goes_back", (await at(pg))["sec"] == "map", await at(pg))
    await go(pg, "sfcDoor.open('settings')"); check("no_card_and_no_place_for_one", await pg.evaluate("!document.querySelector('#setTop') && !/Account/.test(document.querySelector('#hset').innerText)"))
    check("nothing_new_is_asked", not [u for u in pg.asks if "other/" in u or "site.json" in u])
    await go(pg, "sfcDoor.open('nope')"); check("an_unknown_page_does_nothing", (await at(pg))["title"] == "Settings", await at(pg))
    two = await tab(ctx, "index.html#account"); a = await at(two); check("free_account_from_a_link", a["sec"] == "settings" and a["screen"], a); await back(two); check("and_home_is_one_step_back", (await at(two))["sec"] == "home", await at(two))
    await two.close(); two = await tab(ctx, "index.html#sync"); check("other_names_open_the_map_as_before", (await at(two))["sec"] == "map", await at(two)); await ctx.close()

async def links(pg):
    await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
    await go(pg, "document.querySelector('#mineShare').click()"); await go(pg, "document.querySelector('#mineShare').click()")
    await pg.evaluate("document.querySelector('.tabs [data-tab=groups]').click()"); await pg.wait_for_timeout(400)
    return await pg.evaluate("__shared.map(o => o.url)") + await pg.evaluate("[sfcT.links.crew(), sfcT.links.friend()]")
async def differs(b):
    ctx = await phone(b, seed={"sfc.crews": [G]}); pg = await tab(ctx); u = await links(pg); here = BASE + "index.html"
    check("free_links_are_this_address", len(u) == 3 and all(x.startswith(here + "#") for x in u), u); await ctx.close()
    ctx = await phone(b, SITE, seed={"sfc.crews": [G]}); posts = []
    async def mail(route): posts.append(route.request.post_data); await route.fulfill(json={"success": True})
    await ctx.route("https://api.web3forms.com/**", mail); await ctx.route("https://friends.example.com/**", lambda r: r.abort())
    pg = await tab(ctx); u = await links(pg); check("links_use_the_sites_address", len(u) == 3 and [x.split("#")[0] for x in u] == [SITE["share"]] * 3 and [x.split("#")[1].split("=")[0] for x in u] == ["spots", "crew", "friend"], u)
    check("the_friends_server_is_the_sites", await pg.evaluate("sfcT.links.server()") == SITE["friends"], await pg.evaluate("sfcT.links.server()"))
    check("the_backup_words_are_the_sites_as_text", await pg.evaluate("document.querySelector('#backupNote').textContent") == SITE["backupNote"], "")
    a = await pg.evaluate("[...document.querySelectorAll('a')].map(x => x.getAttribute('href')).filter(h => /privacy|terms/.test(h || ''))"); check("privacy_links_are_the_sites", a and set(a) <= {"privacy", "terms"} and a.count("privacy") >= 2, a)
    await go(pg, "document.querySelector('[data-fb]').click()"); await go(pg, "document.querySelector('#fbText').value = 'Test words'; document.querySelector('#fbText').oninput(); document.querySelector('#fbSend').click()", 700)
    check("feedback_goes_to_the_sites_form", len(posts) == 1 and SITE["feedbackKey"] in posts[0], posts); check("the_settings_cant_be_changed", await pg.evaluate("(() => { try { sfcDoor.site.edition = 'x'; } catch (e) { /* strict */ } return sfcDoor.site.edition; })()") == "other"); await ctx.close()
    bad = {"edition": "<b>", "share": "javascript:alert(1)//", "friends": "http://plain.example.com", "privacy": "javascript:1", "terms": 7, "backupNote": ["x"], "feedbackKey": "a b", "odd": 1}
    ctx = await phone(b, bad, seed={"sfc.crews": [G]}); pg = await tab(ctx); u = await links(pg); check("odd_settings_are_ignored", await pg.evaluate("JSON.stringify(sfcDoor.site)") == "{}" and all(x.startswith(here + "#") for x in u) and await pg.evaluate("sfcT.links.server()") != bad["friends"], [u, await pg.evaluate("sfcDoor.site")]); await ctx.close()

HERE = re.compile(r"[^.\n]*(only on this phone|stays? on (this|your) phone|this phone only|not even the developer)[^.\n]*")
ALL = "[...document.body.children].filter(e => !['SCRIPT', 'STYLE'].includes(e.tagName)).map(e => e.textContent).join('\\n')"
async def where_things_are_kept(b):   # this app keeps them on the phone only; another site may keep a copy it can't read, so it doesn't say that
    for name, site, marks in (("free", None, [MARK]), ("other", SITE, [MARK]), ("other_empty", SITE, [])):
        ctx = await phone(b, site, seed={"sfc.marks": marks}); pg = await tab(ctx); t = await pg.evaluate(ALL)
        await go(pg, "location.hash = '#log'", 600); t += await pg.evaluate(ALL); await go(pg, "document.querySelector('[data-lt=spots]').click()", 500); t += await pg.evaluate(ALL)
        said = sorted({m.group(0).strip()[:110] for m in HERE.finditer(t) if "chat" not in m.group(0)})
        if name == "free": check("this_app_says_only_on_this_phone", len(said) >= 8 and "Saved only on this phone. Nobody else can see your spots, not even the developer, unless you share them." in t, said)
        else: check(f"{name}_site_doesnt_say_only_on_this_phone", not said, said); check(f"{name}_site_says_nobody_else_can_see_them", "Nobody else can see your spots, not even us, unless you share them." in t and "Nobody else can see your catches, not even us." in t, "")
        await ctx.close()
async def plugged_in(b):
    ctx = await phone(b, SITE, PLUG % ""); pg = await tab(ctx); check("hears_ready", (await heard(pg)) == ["ready"]); check("a_late_listener_is_called_at_once", await pg.evaluate("(() => { let n = 0; const off = sfcDoor.on('ready', () => { n++; }); off(); return n; })()") == 1)
    await go(pg, "sfcDoor.open('settings')", 500); a = await at(pg); check("its_card_is_the_first_in_settings", await heard(pg) == ["settings"] and a["root"] == "Account" and a["screen"] and await pg.evaluate("(() => { const c = document.querySelector('#hsetCards'); return c.firstElementChild === __top && __top.nextElementSibling.classList.contains('hsetcard'); })()"), a)
    g = await pg.evaluate("[...document.querySelectorAll('#hsetCards .hsetcard')].filter(c => c.getClientRects().length).slice(0, 3).map(c => { const r = c.getBoundingClientRect(); return [Math.round(r.left), Math.round(r.right), Math.round(r.top), Math.round(r.bottom)]; })"); check("in_line_with_the_other_cards", g[0][:2] == g[1][:2] and g[1][2] - g[0][3] == g[2][2] - g[1][3], g)
    await go(pg, "document.querySelector('#hset').scrollTop = 140"); await go(pg, "document.querySelector('#tAcc').click()"); a = await at(pg)
    check("a_page_opens_with_its_title", a["title"] == "Account" and a["hash"] == "#account" and a["root"] == "account card" and not a["screen"] and a["top"] == 0 and await heard(pg) == ["page account"], a)
    check("the_reader_starts_at_the_title_and_back_is_there", await pg.evaluate("document.activeElement.id") == "hsetTitle" and await see(pg, "#hset #setClose"), await pg.evaluate("document.activeElement.id"))
    await go(pg, "document.querySelector('#tNext').click()"); a = await at(pg); check("from_page_to_page", a["title"] == "Subscribe" and a["hash"] == "#subscribe" and await heard(pg) == ["left account", "page subscribe"], a)
    await go(pg, "document.querySelector('#setClose').click()"); a = await at(pg); check("back_to_the_page_before", a["title"] == "Account" and a["hash"] == "#account" and await heard(pg) == ["left subscribe", "page account"], a)
    await back(pg); a = await at(pg); check("then_settings_where_it_was", a["title"] == "Settings" and a["screen"] and a["hash"] == "#settings" and a["top"] == 140, a); check("and_its_card_is_drawn_again", await heard(pg) == ["left account", "settings"] and await see(pg, "#tAcc"))
    await go(pg, "history.forward()"); check("forward_opens_it_again", (await at(pg))["title"] == "Account" and await heard(pg) == ["page account"], await at(pg)); await back(pg); await heard(pg)
    await go(pg, "sfcDoor.open('sync')"); check("a_page_with_its_own_place_for_back", (await at(pg))["hash"] == "#sync" and await heard(pg) == ["page sync"], await at(pg)); await back(pg); check("goes_back_there", (await at(pg))["title"] == "Account", await at(pg)); await back(pg); check("and_on_to_settings", (await at(pg))["title"] == "Settings", await at(pg)); await heard(pg)
    await go(pg, "sfcDoor.open('account')"); await go(pg, "sfcDoor.open('account')"); await back(pg); check("opening_it_twice_is_one_step", (await at(pg))["title"] == "Settings", await at(pg)); await heard(pg)
    # a card opened over the page (Send feedback, Back up) and closed again leaves the page as it was
    await go(pg, "sfcDoor.open('account')"); await heard(pg); await go(pg, "sfcDoor.backup()", 900); up = await see(pg, "#bkCard"); await go(pg, "document.querySelector('#bkClose').click()", 500); a = await at(pg); check("back_up_opens_over_the_page", up and a["title"] == "Account" and a["hash"] == "#account" and await heard(pg) == [], [up, a, await heard(pg)])
    await go(pg, "sfcDoor.open('map')", 500); a = await at(pg); check("open_the_map", a["sec"] == "map" and a["title"] is None and await heard(pg) == ["left account"], a)
    await go(pg, "sfcDoor.open('subscribe')", 500); a = await at(pg); check("a_page_from_the_map", a["title"] == "Subscribe" and a["sec"] == "settings", a); await back(pg); check("whose_back_is_settings", (await at(pg))["title"] == "Settings", await at(pg)); await back(pg); check("then_the_map", (await at(pg))["sec"] == "map", await at(pg))
    await go(pg, "document.querySelector('#hbar [data-bar=home]') && document.querySelector('#brandHome').click()"); await go(pg, "sfcDoor.open('account')", 500); await go(pg, "document.querySelector('#hbar [data-bar=home]').click()", 500); a = await at(pg); check("the_bar_leaves_it", a["sec"] == "home" and a["hash"] == "", a)
    await go(pg, "sfcDoor.toast('Hello <b>there</b>')"); check("the_apps_own_note", await pg.evaluate("document.querySelector('#toast').textContent") == "Hello <b>there</b>" and not await pg.evaluate("!!document.querySelector('#toast b')")); i = await pg.evaluate("[sfcDoor.icon('lock'), sfcDoor.icon('\"><img>')]"); check("the_apps_own_icons", 'ic-lock' in i[0] and i[1] == "", i)
    await ctx.close()

async def straight_in(b):
    ctx = await phone(b, SITE, PLUG % ""); pg = await tab(ctx, "index.html?pay=done#account"); a = await at(pg); h = await heard(pg)
    check("a_link_opens_the_page", a["title"] == "Account" and a["hash"] == "#account" and a["search"] == "?pay=done" and h.count("page account") == 1, [a, h])
    await back(pg); check("back_is_settings", (await at(pg))["title"] == "Settings", await at(pg)); await back(pg); check("then_home", (await at(pg))["sec"] == "home", await at(pg)); await pg.close()
    pg = await tab(ctx, "index.html#sync"); check("the_deepest_page_too", (await at(pg))["hash"] == "#sync" and [x for x in await heard(pg) if x.startswith("page")] == ["page sync"], await at(pg)); await back(pg); check("with_its_own_back", (await at(pg))["title"] == "Account", await at(pg))
    await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(600); a = await at(pg); check("a_reload_stays_on_the_page", a["title"] == "Account" and a["root"] == "account card", a); await back(pg); check("and_back_still_works", (await at(pg))["title"] == "Settings", await at(pg))
    await go(pg, "location.hash = '#subscribe'", 500); a = await at(pg); check("a_tapped_address", a["title"] == "Subscribe" and a["hash"] == "#subscribe", a); await pg.close()
    pg = await tab(ctx, "index.html#settings"); check("settings_first", (await heard(pg)).count("settings") == 1 and await see(pg, "#tAcc")); await ctx.close()

SAID = "Account isn’t working right now."
async def works(pg):   # what must go on: the map, saved spots, Settings and saving
    await go(pg, "sfcDoor.open('map')", 400); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
    n = await pg.evaluate("[document.querySelectorAll('#markList li').length, document.querySelectorAll('.leaflet-container').length, document.body.dataset.ready]"); await pg.evaluate("sfcDoor.open('settings')"); await pg.wait_for_timeout(500)
    a = await at(pg); return n == [1, 1, "1"] and a["title"] == "Settings" and a["screen"], (n, a)
async def broken(b):
    for name, script in (("missing", "missing"), ("crashes_at_once", "throw new Error('broken on purpose');"), ("crashes_when_told", "sfcDoor.on('ready', () => { throw new Error('broken on purpose'); }); sfcDoor.on('settings', () => { throw new Error('broken on purpose'); }); sfcDoor.pages(['account']); sfcDoor.on('page', async () => { throw new Error('broken on purpose'); }); sfcDoor.gate = () => { throw new Error('broken on purpose'); };")):
        ctx = await phone(b, SITE, script); pg = await tab(ctx); ok, d = await works(pg); check(f"{name}_the_app_goes_on", ok, d)
        t = await pg.evaluate("(document.querySelector('#hsetCards').firstElementChild || {}).innerText || ''"); check(f"{name}_the_card_says_so", SAID in t and "ACCOUNT" in t.upper(), t); check(f"{name}_everything_is_included", await told(pg, "currents") is True)
        await go(pg, "location.hash = '#account'", 500); t = await pg.evaluate("document.querySelector('#hset').innerText"); check(f"{name}_the_address_says_so_too", SAID in t, t[:200]); await ctx.close()
    ctx = await phone(b, SITE, "hangs"); pg = await tab(ctx); ok, d = await works(pg); check("never_answers_the_app_goes_on", ok, d)
    try: await pg.wait_for_function("t => (document.querySelector('#hsetCards').firstElementChild.innerText || '').includes(t)", arg=SAID, timeout=14000); ok = True
    except Exception: ok = False
    check("never_answers_the_card_says_so", ok); await ctx.close()
    for x in errs[:]:
        if "broken on purpose" in x: errs.remove(x)

async def the_question(b):
    ctx = await phone(b, SITE, PLUG % "d.gate = f => window.__say === undefined ? true : window.__say"); pg = await tab(ctx); r = []
    for v in ("true", "'signin'", "'plan'", "'signal'", "false", "'odd'", "null", "Promise.resolve('plan')"): await pg.evaluate(f"window.__say = {v}; 0"); r.append(await told(pg, "currents"))
    check("only_known_answers_count", r == [True, "signin", "plan", "signal", True, True, True, True], r); check("warnings_and_own_things_never_ask", [await pg.evaluate("window.__say = 'plan'; 0")] and [await told(pg, k) for k in ("alerts", "storms", "mpa", "backup", "marks")] == [True] * 5); await ctx.close()

FILE = json.dumps({"app": "socal-fish-charts", "v": 1, "exported": "2026-12-05T20:00:00Z", "marks": [dict(MARK, id="m0000000b", name="Bravo", lat=32.7)], "routes": [], "tracks": [], "log": [], "photos": {}, "groups": [G]})
async def groups_in_files(b):
    IN = "t => sfcT.imp.restore(t).then(() => [JSON.parse(localStorage.getItem('sfc.crews') || '[]').length, JSON.parse(localStorage.getItem('sfc.marks')).length, document.querySelector('#toast').textContent])"
    ctx = await phone(b); pg = await tab(ctx); r = await pg.evaluate(IN, FILE); check("free_app_brings_groups_back", r[:2] == [1, 2] and "came back too" in r[2], r); t = await pg.evaluate("sfcT.links.backup()"); check("its_backup_is_as_before", "from" not in json.loads(t), t[:200]); await ctx.close()
    ctx = await phone(b, SITE); pg = await tab(ctx); r = await pg.evaluate(IN, FILE); check("other_site_leaves_a_free_files_groups_out", r[:2] == [0, 2] and "left out" in r[2] and "invite link" in r[2], r); t = json.loads(await pg.evaluate("sfcT.links.backup()")); check("its_own_backup_says_where_from", t.get("from") == "other", t.keys())
    r = await pg.evaluate(IN, json.dumps(dict(json.loads(FILE), **{"from": "other"}))); check("and_brings_its_groups_back", r[0] == 1 and "came back too" in r[2], r); await ctx.close()

DEL = "[...document.querySelectorAll('#markList li')].find(x => x.textContent.includes('Alpha')).querySelector('[data-del]').click()"
async def gone(pg, ms=300):   # it asks first: Delete in the dialog
    await go(pg, DEL); await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click(); await pg.wait_for_timeout(ms)
LISTEN = "window.__told = []; sfcDoor.on('saved', x => __told.push([x.kind, x.id, x.act, x.by])); 0"
async def told_later(b):   # the other site's script didn't come: what was saved and deleted meanwhile is told once it listens, also after a restart
    ctx = await phone(b, SITE, "missing"); pg = await tab(ctx); await go(pg, "document.querySelector('.tabs [data-tab=marks]').click()"); await gone(pg); await go(pg, "sfcDoor.put('mark', [{ id: 'm0000000b', name: 'Bravo', lat: 33.3, lon: -117.6, type: 'pin', t: '' }])")
    await pg.close(); pg = await tab(ctx); await go(pg, LISTEN); t = await pg.evaluate("__told"); check("a_delete_nobody_heard_is_told_later", t == [["mark", MARK["id"], "delete", "person"]], t)
    await go(pg, "window.__told2 = []; sfcDoor.on('saved', x => __told2.push(x))"); await pg.close(); pg = await tab(ctx); await go(pg, LISTEN); check("and_only_once", await pg.evaluate("__told") == [], await pg.evaluate("__told")); await ctx.close()
    ctx = await phone(b, SITE, "missing"); pg = await tab(ctx); await go(pg, "document.querySelector('.tabs [data-tab=marks]').click()"); await gone(pg); await go(pg, "sfcDoor.clear()", 700); await go(pg, LISTEN); check("nothing_of_a_phone_that_was_emptied", await pg.evaluate("__told") == [], await pg.evaluate("__told")); await ctx.close()
    # a listener that fails on one: that one and what came after it wait for the next; and what a tab without the script saves, a listening one beside it hears
    ctx = await phone(b, SITE, "missing"); await ctx.add_init_script("if (!localStorage.getItem('u')) { localStorage.setItem('u', '1'); localStorage.setItem('sfc.unheard', JSON.stringify([['mark', 'm1111111', 'delete', 'person'], ['mark', 'm2222222', 'delete', 'person'], ['setting', 'speed', 'change', 'person']])); }"); pg = await tab(ctx)
    await go(pg, "window.__n = 0; window.__off = sfcDoor.on('saved', x => { if (++window.__n === 2) throw new Error('made up') })"); left = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.unheard'))"); check("one_that_failed_isnt_lost", [x[1] for x in left or []] == ["m2222222", "speed"], left)
    await go(pg, "__off()"); await go(pg, LISTEN); check("and_comes_again_in_order", [x[1] for x in await pg.evaluate("__told")] == ["m2222222", "speed"], await pg.evaluate("__told"))
    two = await tab(ctx); await go(pg, "__told = []"); await go(two, "document.querySelector('.tabs [data-tab=marks]').click()"); await gone(two, 700); check("a_tab_beside_it_hears_what_nobody_heard_here", await pg.evaluate("__told") == [["mark", MARK["id"], "delete", "person"]] and await pg.evaluate("localStorage.getItem('sfc.unheard')") is None, await pg.evaluate("__told")); await ctx.close()
    ctx = await phone(b); pg = await tab(ctx); await go(pg, "document.querySelector('.tabs [data-tab=marks]').click()"); await gone(pg); check("this_app_keeps_no_such_list", not await pg.evaluate("Object.keys(localStorage).some(k => /unheard/.test(k))")); await ctx.close()

NAV = {"lat": 32.61, "lon": -117.35, "name": "Alpha", "from": [32.6, -117.3]}
ITEM = {"k": "s", "l": [["Alpha", 32.61, -117.35, "pin"]]}
LEFT = "() => [localStorage, sessionStorage].flatMap(s => Object.keys(s).filter(k => /Alpha|alpha@|32\\.61/.test(s.getItem(k))))"
async def nothing_left(b):   # Remove from this phone: no place and no name of the person's own stays in the phone's storage, also not in what was under way. The fishing groups stay
    seed = {"sfc.navTo": NAV, "sfc.anchor": {"lat": 32.61, "lon": -117.35, "r": 60, "t": 1}, "sfc.fbWho": "alpha@example.com", "sfc.fbDraft": {"text": "At Alpha, 32.61"}, "sfc.crews": [G],
            "sfc.shareOut": {"w": "1 spot", "at": 1, "post": 1, "id": G["i"], "t": 1},
            "sfc.shareTries": [{"id": G["i"], "j": json.dumps(ITEM), "keys": ["m0000000a"], "had": [], "at": int(time.time() * 1000)}]}
    ctx = await phone(b, SITE, "", seed); posts = []
    async def mail(r): posts.append(r.request.post_data or ""); await r.fulfill(status=500 if len(posts) > 1 else 200, content_type="application/json", body='{"success": true}')
    await ctx.route(re.compile("web3forms"), mail)
    pg = await tab(ctx); two = await tab(ctx); on = [await see(x, "#navbar") for x in (pg, two)]; check("a_go_to_is_running_in_both_tabs", on == [True, True] and "Alpha" in await pg.inner_text("#navbar"), on)
    await pg.evaluate("q => localStorage.setItem('sfc.fbQueue', JSON.stringify(q))", [{"id": "q1", "kind": "Feedback", "message": "Alpha is 32.61", "from": "alpha@example.com"}])   # (only now: the app sends what waits by itself, 8 seconds after opening)
    check("everything_is_there_before", {"sfc.fbDraft", "sfc.shareTries", "sfc.fbQueue", "sfc.navTo", "sfc.marks", "sfc.fbWho"} <= set(await pg.evaluate(LEFT)), await pg.evaluate(LEFT))
    await pg.evaluate("sfcT.plan.fix({ t: 66, chl: .5, wx: { '*': { lo: 5, hi: 8, seas: 2, per: 12 } } }); document.querySelector('#planGo').click()"); await pg.wait_for_function("() => sfcT.plan.last()", timeout=30000)
    plan = "() => { const p = sfcT.plan.last(); return [!!p, document.querySelector('#planOut').textContent.includes('Alpha')]; }"; was = await pg.evaluate(plan)
    await pg.evaluate("sessionStorage.setItem('sfc.view', JSON.stringify([32.61, -117.35, 14]))"); ok = await pg.evaluate("sfcDoor.clear()"); await pg.wait_for_timeout(500)
    left = await pg.evaluate(LEFT); check("no_place_or_name_stays_in_storage", ok is True and left == [], [ok, left]); now = await pg.evaluate(plan); check("a_plan_made_with_their_spots_goes_too", was[0] and now == [False, False], [was, now]); check("the_go_to_ends_there_and_in_the_other_tab", [await see(x, "#navbar") for x in (pg, two)] == [False, False])
    check("feedback_already_sent_off_is_tried_once_more_first", len(posts) == 1 and "Alpha is 32.61" in posts[0], posts)
    await two.bring_to_front(); await two.wait_for_timeout(300); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']"); await pg.wait_for_timeout(700)
    t = await pg.evaluate("document.body.textContent.includes('Alpha')"); left = await pg.evaluate(LEFT); n = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]').length")
    check("nor_after_a_reload", not t and left == [] and not await see(pg, "#navbar"), [t, left]); check("the_groups_stay", n == 1, n)
    await go(two, "document.querySelector('.tabs [data-tab=marks]').click()"); await go(two, "sfcDoor.put('mark', [{ id: 'm0000000b', name: 'Bravo', lat: 33.3, lon: -117.6, type: 'pin', t: '' }])"); await go(two, "document.querySelector('#markList [data-go]').click()"); await go(two, "dispatchEvent(new Event('pageshow')); document.dispatchEvent(new Event('visibilitychange'))")
    check("a_go_to_started_later_goes_on", await see(two, "#navbar") and "Bravo" in (await two.evaluate("localStorage.getItem('sfc.navTo')") or "")); await ctx.close()

async def main():
    the_lines()
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"]); gate = asyncio.Semaphore(3)
        async def part(f):
            async with gate:
                try: await f(b)
                except Exception as e: check(f.__name__, False, repr(e))
        await asyncio.gather(*(part(f) for f in (nothing_plugged_in, differs, where_things_are_kept, plugged_in, straight_in, broken, the_question, groups_in_files, told_later, nothing_left))); await b.close()
    check("no_errors", not errs, errs[:4])
    for k, v in sorted(out.items(), key=lambda x: x[1] != "PASS"): print(k, v)
    print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
