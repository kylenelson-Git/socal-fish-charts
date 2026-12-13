"""v0.13: settings (the ⚙️ in the top bar) and the location help
Location blocked by the phone (the browser here refuses it, like an iPhone with location off for the app):
- ➤ Go to: the dashboard says "Location is off" in a few words with a Show me how button (not a paragraph), and so does the
  thin bar; Show me how opens the steps; Try again says it's still blocked
- once location is allowed, Try again closes the card and navigation gets its fix by itself
- the My position button, the track recorder and the anchor watch open the same help (and the recorder doesn't also say
  "track too short")
- the steps fit the phone: iPhone Home Screen app (Safari Websites, In-App Web Browsing, close and reopen, don't delete the icon,
  back up first), iPhone in Safari, Android, and a computer
Settings:
- ⚙️ opens them; Screen, color-blind colors, home port and cruising speed live there now and still work; Layers has a button to it
- the dashboard switch, Back up, What's new, and the version line
- changing your name in Settings reaches your code groups: the other phone's member list shows the new name (the group
  server's own code runs here: tools/crew_dev_server.mjs)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v130.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
LIVE = "127.0.0.1" not in BASE and "localhost" not in BASE
DEV = None if LIVE else DevServer()
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False, "speed": 20}
A, T = (33.40, -117.72), (33.43, -117.69)

def news_versions(path=pathlib.Path(__file__).resolve().parent.parent / "web" / "app.js"):
    """VERSION and the version of every NEWS entry, in order, read from app.js's source (each entry is ['x.y.z', [lines]])."""
    import re
    s = path.read_text(encoding="utf-8")
    k = s.index("const NEWS = [") + len("const NEWS = "); depth, prev, vs = 0, "", []
    while True:
        c = s[k]
        if c in "'\"`":   # a string: skip it; the first item of an entry (one level in, right after its "[") is the version
            j = k + 1
            while s[j] != c: j += 2 if s[j] == "\\" else 1
            if depth == 2 and prev == "[": vs.append(s[k + 1:j])
            k, prev = j + 1, c; continue
        if c == "[": depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0: break
        if not c.isspace(): prev = c
        k += 1
    return {"version": re.search(r"const VERSION = '([\d.]+)'", s).group(1), "news": vs}
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Mobile/15E148 Safari/604.1"
ANDROID = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
DESKTOP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
seed = lambda name="", extra="": (f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); "
    f"localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); "
    + (f"localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); " if name else "") + extra + " }")
CARD = "(() => { const c = document.querySelector('#locCard'); return c.hidden ? null : { why: c.querySelector('.why').textContent, steps: [...c.querySelectorAll('.steps li')].map(li => li.textContent), warn: (c.querySelector('.locwarn') || {}).textContent || '', still: c.querySelector('#locStill').hidden ? '' : c.querySelector('#locStill').textContent, more: (c.querySelector('details') || {}).textContent || '', bk: !!c.querySelector('#locBk') }; })()"

async def phone(b, ua=None, grant=False, name="", extra="", home=False, dev=False, vp=(390, 844)):
    kw = dict(service_workers="block", viewport={"width": vp[0], "height": vp[1]}, device_scale_factor=2, is_mobile=vp[0] < 700, has_touch=vp[0] < 700, timezone_id="America/Los_Angeles", accept_downloads=True)
    if ua: kw["user_agent"] = ua
    if grant: kw.update(geolocation={"latitude": A[0], "longitude": A[1], "accuracy": 8}, permissions=["geolocation"])
    ctx = await b.new_context(**kw); await fresh_data(ctx)
    if dev and DEV: await DEV.route(ctx)
    if home: await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'standalone', { get: () => true, configurable: true });")
    await ctx.add_init_script(seed(name, extra))
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs
async def ready(pg, url=None):
    await pg.goto(url or BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1300)
async def go_to(pg):   # tap the water at the spot, then ➤ Go to
    await pg.evaluate(f"sfcT.map.setView([{T[0]}, {T[1]}], 12); sfcT.map.fire('click', {{ latlng: L.latLng({T[0]}, {T[1]}) }}); 0"); await pg.wait_for_timeout(1800)
    await pg.click("#goIt"); await pg.wait_for_timeout(1800)

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

        # ---------- location blocked, on an iPhone's Home Screen app ----------
        ctx, pg, errs = await phone(b, ua=IPHONE, home=True); await ready(pg); await go_to(pg)
        st = await pg.evaluate("({ big: document.querySelector('#navDash .nd-big').textContent, sub: document.querySelector('#navDash .nd-t small').textContent, btn: (document.querySelector('#navDash .nd-steer .lochelp') || {}).textContent, shown: getComputedStyle(document.querySelector('#navDash .nd-steer .lochelp')).display !== 'none', tiles: [...document.querySelectorAll('#navDash .nd b')].map(x => x.textContent).join('') })")
        check("dash_short_message_and_button", "Location is off" in st["big"] and len(st["big"]) < 24 and st["btn"] == "Show me how" and st["shown"] and set(st["tiles"]) == {"—"}, st)
        await pg.screenshot(path="/tmp/v130_dash_off.png")
        await pg.click("#navDash .lochelp"); await pg.wait_for_timeout(400); c = await pg.evaluate(CARD)
        check("home_screen_steps", c and len(c["steps"]) == 5 and "Safari Websites" in c["steps"][1] and "While Using the App" in c["steps"][1] and "Precise Location" in c["steps"][1]
              and "In-App Web Browsing" in c["steps"][2] and "Ask" in c["steps"][3] and "open it again" in c["steps"][4], c)
        check("home_screen_why_and_warning", c and "navigate to your spot" in c["why"] and "Home Screen apps use Safari" in c["why"] and "Don’t delete the Saltwater Dashboard icon" in c["warn"] and "Safari" in c["more"] and c["bk"], c)
        await pg.screenshot(path="/tmp/v130_loc_home.png")
        await pg.click("#locTry"); await pg.wait_for_timeout(1500); c2 = await pg.evaluate(CARD)
        check("try_again_still_blocked", c2 and "Still blocked" in c2["still"] and "closed all the way" in c2["still"] and await pg.evaluate("document.querySelector('#locTry').textContent") == "Try again", c2)
        # the thin bar says it the same way
        await pg.evaluate("document.querySelector('#locCard [data-lx]').click()"); await pg.click("#navDashBtn"); await pg.wait_for_timeout(300)
        sub = await pg.evaluate("({ t: document.querySelector('#navSub').textContent, btn: !!document.querySelector('#navSub .lochelp'), shown: !document.querySelector('#navSub').hidden })")
        check("thin_bar_short_message", sub["shown"] and "Location is off" in sub["t"] and sub["btn"] and len(sub["t"]) < 40, sub)
        await pg.click("#navDashBtn"); await pg.wait_for_timeout(200)
        # location gets turned on: Try again closes the help and navigation picks up the boat by itself
        await ctx.grant_permissions(["geolocation"]); await ctx.set_geolocation({"latitude": A[0], "longitude": A[1], "accuracy": 8})
        await pg.click("#navDash .lochelp"); await pg.wait_for_timeout(300); await pg.click("#locTry"); await pg.wait_for_timeout(3500)
        st2 = await pg.evaluate("({ card: document.querySelector('#locCard').hidden, big: document.querySelector('#navDash .nd-big').textContent, cls: document.querySelector('#navDash .nd-steer').className, dist: document.querySelectorAll('#navDash .nd b')[3].textContent, toast: document.querySelector('#toast').textContent })")
        check("allowed_then_try_again_navigates", st2["card"] and "Location is off" not in st2["big"] and "denied" not in st2["cls"] and st2["dist"] not in ("—", ""), st2)
        check("no_errors_home", not errs, errs[:3]); await ctx.close()

        # ---------- the other buttons that need GPS open the same help ----------
        ctx, pg, errs = await phone(b, ua=ANDROID); await ready(pg)
        await pg.click("#btnLocate"); await pg.wait_for_timeout(1200); c = await pg.evaluate(CARD)
        check("locate_blocked_opens_help", c and "show where you are" in c["why"] and "phone is blocking" in c["why"] and not await pg.evaluate("document.querySelector('#btnLocate').classList.contains('on')"), c)
        check("android_steps", c and len(c["steps"]) == 3 and "Site settings" in c["steps"][1] and "Not allowed" in c["steps"][1] and "Permissions" in c["more"], c)
        await pg.evaluate("document.querySelector('#locCard [data-lx]').click()")
        await pg.click("#btnMore"); await pg.wait_for_timeout(300); await pg.click("#btnTrack"); await pg.wait_for_timeout(1200); c = await pg.evaluate(CARD)
        tr = await pg.evaluate("({ pill: document.querySelector('#recPill').hidden, toast: document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent })")
        check("track_blocked_opens_help", c and "record a track" in c["why"] and tr["pill"] and "too short" not in tr["toast"], (c, tr))
        await pg.evaluate("document.querySelector('#locCard [data-lx]').click()")
        await pg.evaluate("document.querySelector('#anGo').click()"); await pg.wait_for_timeout(1500); c = await pg.evaluate(CARD)
        check("anchor_blocked_opens_help", c and "watch your anchor" in c["why"], c)
        check("no_errors_android", not errs, errs[:3]); await ctx.close()

        # ---------- the steps fit the phone ----------
        ctx, pg, errs = await phone(b, ua=IPHONE); await ready(pg)
        await pg.click("#btnSet"); await pg.wait_for_timeout(300); await pg.click("#setLoc"); await pg.wait_for_timeout(300); c = await pg.evaluate(CARD)
        check("iphone_safari_steps", c and len(c["steps"]) == 4 and "Safari Websites" in c["steps"][1] and "Try again" in c["steps"][3] and not c["warn"] and "Website Settings" in c["more"] and not c["bk"]
              and "Saltwater Dashboard needs your location" in c["why"] and await pg.evaluate("document.querySelector('#setCard').hidden"), c)
        await ctx.close()
        ctx, pg, errs = await phone(b, ua=DESKTOP, vp=(1280, 800)); await ready(pg)
        await pg.click("#btnSet"); await pg.wait_for_timeout(300); await pg.click("#setLoc"); await pg.wait_for_timeout(300); c = await pg.evaluate(CARD)
        check("computer_steps", c and len(c["steps"]) == 2 and "address bar" in c["steps"][0] and "Reload" in c["steps"][1], c)
        await pg.screenshot(path="/tmp/v130_desktop.png"); await ctx.close()

        # ---------- settings ----------
        ctx, pg, errs = await phone(b, ua=IPHONE, grant=True); await ready(pg)
        await pg.screenshot(path="/tmp/v130_top.png", clip={"x": 0, "y": 0, "width": 390, "height": 120})
        where = await pg.evaluate("({ gear: !!document.querySelector('#top #btnSet'), layers: ['#screenMode', '#lRed', '#lCvd', '#port'].filter(q => document.querySelector('#p-layers ' + q)), inSet: ['#screenMode', '#lRed', '#lCvd', '#port', '#setKn', '#setDash', '#setBackup', '#setRestore', '#setNews', '#setLoc'].filter(q => !document.querySelector('#setCard ' + q)), link: !!document.querySelector('#p-layers [data-set]') })")
        check("settings_hold_the_non_map_items", where == {"gear": True, "layers": [], "inSet": [], "link": True}, where)
        box = await pg.evaluate("(() => { const r = document.querySelector('#btnSet').getBoundingClientRect(), s = document.querySelector('#stamp').getBoundingClientRect(); return { w: r.width, h: r.height, right: innerWidth - r.right, stampW: Math.round(s.width), over: s.right > r.left + 1 }; })()")
        check("gear_fits_the_top_bar", box["w"] >= 36 and box["h"] >= 36 and 4 <= box["right"] <= 20 and not box["over"] and box["stampW"] >= 110, box)
        await pg.click("#btnSet"); await pg.wait_for_timeout(300)
        op = await pg.evaluate("({ open: !document.querySelector('#setCard').hidden, exp: document.querySelector('#btnSet').getAttribute('aria-expanded'), kn: document.querySelector('#setKn').value, dash: document.querySelector('#setDash').checked, grp: document.querySelector('#setGroup').hidden, ver: document.querySelector('#setVer').textContent, ports: document.querySelector('#port').options.length })")
        check("settings_open", op["open"] and op["exp"] == "true" and op["kn"] == "20" and op["dash"] and op["grp"] and op["ver"].startswith("Saltwater Dashboard 0.") and op["ports"] >= 4, op)
        await pg.screenshot(path="/tmp/v130_settings.png")
        await pg.click("#screenMode button[data-screen=night]"); await pg.wait_for_timeout(500)
        await pg.evaluate("document.querySelector('#lCvd').click()"); await pg.wait_for_timeout(1500)
        await pg.fill("#setKn", "12"); await pg.evaluate("document.querySelector('#setKn').dispatchEvent(new Event('change'))")
        await pg.select_option("#port", value="2"); await pg.wait_for_timeout(600)   # Mission Bay (by value: the list runs north to south since v0.18.2)
        await pg.evaluate("document.querySelector('#setDash').click()"); await pg.wait_for_timeout(200)
        s2 = await pg.evaluate("({ night: document.documentElement.classList.contains('night'), screen: sfcT.S.screen, cvd: sfcT.S.cvd && document.documentElement.classList.contains('cvd'), speed: sfcT.S.speed, plan: document.querySelector('#planSpeed').value, port: sfcT.S.port, port2: document.querySelector('#port2').value, dash: sfcT.S.navDash })")
        check("settings_change_things", s2 == {"night": True, "screen": "night", "cvd": True, "speed": 12, "plan": "12", "port": 2, "port2": "2", "dash": False}, s2)
        await pg.screenshot(path="/tmp/v130_settings_night.png")
        await pg.fill("#setKn", "200"); await pg.evaluate("document.querySelector('#setKn').dispatchEvent(new Event('change'))"); await pg.wait_for_timeout(200)
        check("silly_speed_refused", await pg.evaluate("sfcT.S.speed === 12 && document.querySelector('#setKn').value === '12'"), "")
        await pg.click("#setClose"); await pg.wait_for_timeout(200)
        # the dashboard switch decides how Go to opens
        await go_to(pg); nav = await pg.evaluate("({ dash: !document.querySelector('#navDash').hidden, nums: !document.querySelector('#navNums').hidden })")
        check("dashboard_switch_respected", nav == {"dash": False, "nums": True}, nav)
        await pg.click("#navEnd"); await pg.wait_for_timeout(300)
        # they survive a reload, and the other doors work
        await ready(pg); await pg.click("#btnSet"); await pg.wait_for_timeout(300)
        s3 = await pg.evaluate("({ night: document.documentElement.classList.contains('night'), chip: document.querySelector('#screenMode button.on').dataset.screen, cvd: document.querySelector('#lCvd').checked, kn: document.querySelector('#setKn').value, port: document.querySelector('#port').value, dash: document.querySelector('#setDash').checked })")
        check("settings_remembered", s3 == {"night": True, "chip": "night", "cvd": True, "kn": "12", "port": "2", "dash": False}, s3)
        await pg.click("#setNews"); await pg.wait_for_timeout(300)
        nw = await pg.evaluate("({ set: document.querySelector('#setCard').hidden, news: !document.querySelector('#newsCard').hidden, n: document.querySelectorAll('#newsList li').length })")
        check("whats_new_on_request", nw["set"] and nw["news"] and nw["n"] >= 2, nw)
        nv = news_versions(); vn = lambda v: tuple(int(x) for x in v.split("."))   # What's new lists each version once, newest first, the newest the app's own
        check("whats_new_versions_once_newest_first_and_the_first_is_the_apps_version", nv["news"] and nv["news"][0] == nv["version"] and all(vn(a) > vn(b) for a, b in zip(nv["news"], nv["news"][1:])),
              {"version": nv["version"], "first": nv["news"][:8], "out_of_order": [(a, b) for a, b in zip(nv["news"], nv["news"][1:]) if vn(a) <= vn(b)]})
        await pg.evaluate("navigator.canShare = () => true")   # a phone with a share menu: the backup card offers Save to Drive or Files
        await pg.click("#newsOk"); await pg.click("#btnSet"); await pg.wait_for_timeout(200); await pg.click("#setBackup"); await pg.wait_for_timeout(1500)
        check("backup_from_settings", await pg.evaluate("!document.querySelector('#bkCard').hidden && document.querySelector('#setCard').hidden"), "")
        await pg.evaluate("document.querySelector('#bkClose').click()")
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(400); await pg.evaluate("document.querySelector('#p-layers [data-set]').scrollIntoView()"); await pg.click("#p-layers [data-set]"); await pg.wait_for_timeout(400)
        check("layers_button_opens_settings", await pg.evaluate("!document.querySelector('#setCard').hidden"), "")
        await pg.click("#btnSet"); await pg.wait_for_timeout(200)
        check("gear_closes_too", await pg.evaluate("document.querySelector('#setCard').hidden && document.querySelector('#btnSet').getAttribute('aria-expanded') === 'false'"), "")
        check("no_errors_settings", not errs, errs[:3]); await ctx.close()

        # ---------- a new name in Settings reaches the group ----------
        if DEV:
            kctx, kp, kerr = await phone(b, ua=IPHONE, name="Kyle", dev=True); bctx, bp, berr = await phone(b, ua=ANDROID, name="Bennett", dev=True)
            await ready(kp); await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(300)
            await kp.evaluate("document.querySelector('#crewNew').click()"); await kp.fill("#cwName", "Dana Point boys"); await kp.click("#cwMake"); await kp.wait_for_timeout(2000)
            link = await kp.evaluate("document.querySelector('#cwLink').value")
            await ready(bp, link); await bp.click("#cwJoin"); await bp.wait_for_timeout(1500)
            before = json.dumps(DEV.dump())
            await kp.evaluate("document.querySelector('#crewCard [data-cx]').click()"); await kp.click("#btnSet"); await kp.wait_for_timeout(300)
            g = await kp.evaluate("({ shown: !document.querySelector('#setGroup').hidden, me: document.querySelector('#setMe').value })")
            check("name_field_shows_with_a_group", g == {"shown": True, "me": "Kyle"}, g)
            await kp.fill("#setMe", "Capt. Kyle"); await kp.evaluate("document.querySelector('#setMe').dispatchEvent(new Event('change'))"); await kp.wait_for_timeout(2000)
            after = json.dumps(DEV.dump())
            check("server_never_sees_the_name", "Kyle" not in after and "Capt" not in after and after != before, "")
            await bp.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
            await bp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await bp.wait_for_timeout(300); await bp.evaluate("document.querySelector('#crewList [data-crew]').click()"); await bp.wait_for_timeout(2200)
            names = await bp.evaluate("[...document.querySelectorAll('#cwMemList li[data-m] .cwmn')].map(x => x.textContent.replace(/\\s+/g, ' ').trim())")
            check("the_group_sees_the_new_name", any("Capt. Kyle" in n for n in names) and not any(n.startswith("Kyle") for n in names), names)
            await kp.fill("#setMe", "   "); await kp.evaluate("document.querySelector('#setMe').dispatchEvent(new Event('change'))"); await kp.wait_for_timeout(400)
            check("empty_name_refused", await kp.evaluate("document.querySelector('#setMe').value") == "Capt. Kyle", "")
            check("no_errors_groups", not kerr and not berr, (kerr[:2], berr[:2])); await kctx.close(); await bctx.close()
        await b.close()

try: asyncio.run(run())
finally:
    if DEV: DEV.close()
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
