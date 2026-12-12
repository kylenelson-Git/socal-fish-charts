"""v0.9.2: crews (private groups that share hot bites and spots)
Two phones against the crew server's own code run here (tools/crew_dev_server.mjs; the real server is never called):
- Kyle makes a crew in Mine › Crews; the invite link carries the crew's key after the #
- Bennett opens the link, joins with his name, taps the water and sends a hot bite with 👥 Tell my crew
- what the server stores is scrambled: no fish, name, note or position in it, and it's bound to the crew (moving it to another
  crew fails)
- Kyle sees the bite in the crew's list and on the map; he made the group, so as its leader he can delete it too (v0.12); Bennett's delete reaches Kyle
- a link with the right crew id but the wrong key gets nothing and is dropped; leaving a crew clears it

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v092.py http://127.0.0.1:8796/
"""
import asyncio, base64, hashlib, json, re, sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
API = "https://scb-api.socalbight.workers.dev"
SPOT = (33.3285, -117.7560)   # off Dana Point
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)

# ---------- the group server: the real code (server/src/index.js), run here ----------
from crew_dev import DevServer
DEV = DevServer()
def b64u_bytes(s): return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
def posts_of(cid): return [v for k, v in DEV.dump().get(cid, {}).items() if k.startswith("p:")]

STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0, "places": False}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
async def phone(b):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    await fresh_data(ctx); await DEV.route(ctx)
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    return ctx, pg, errs
async def ready(pg, url):
    await pg.goto(url, wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
async def tap(pg, pt):
    await pg.evaluate("!document.querySelector('#readout').hidden && document.querySelector('#readout .pos .x') && document.querySelector('#readout .pos .x').click()")
    await pg.evaluate(VIEW % (pt[0], pt[1], 13)); await pg.wait_for_timeout(1200)
    bb = await (await pg.query_selector("#map")).bounding_box()
    for _ in range(3):
        await pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] * .4); await pg.wait_for_timeout(1200)
        if await pg.evaluate("!document.querySelector('#readout').hidden && !!document.querySelector('#crewIt')"): return True
    return False
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ka, kp, kerr = await phone(b); ba, bp, berr = await phone(b)
        # Kyle makes a crew
        await ready(kp, BASE + "index.html")
        await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(600)
        sec = await kp.evaluate("!document.querySelector('#crewSec').hidden")
        check("crews_section_in_mine", sec, sec)
        await kp.evaluate("document.querySelector('#crewNew').click()"); await kp.wait_for_timeout(500)
        await kp.fill("#cwName", "Dana Point crew"); await kp.fill("#cwMe", "Kyle"); await kp.click("#cwMake"); await kp.wait_for_timeout(2000)
        link = await kp.evaluate("(document.querySelector('#cwLink') || {}).value || ''")
        crew_id = next(iter(DEV.dump()), None)
        check("crew_made_on_server", crew_id is not None and ("POST", "/v1/crews") in DEV.calls, DEV.calls[:4])
        check("invite_link_has_key_after_hash", "#crew=" in link and link.startswith(BASE), link[:120])
        d = json.loads(base64.urlsafe_b64decode(link.split("#crew=")[1] + "==="))
        check("link_holds_id_key_name", d["i"] == crew_id and len(d["k"]) == 43 and len(d.get("j", "")) == 43 and d["n"] == "Dana Point crew", d)
        check("server_never_saw_the_key", d["k"] not in json.dumps(DEV.dump()) and d["j"] not in json.dumps(DEV.dump()))
        # Bennett joins from the link
        await ready(bp, link)
        jt = await bp.evaluate("(document.querySelector('#crewCard strong') || {}).textContent || ''")
        check("join_card", "Join “Dana Point crew”" in jt and not await bp.evaluate("document.querySelector('#crewCard').hidden"), jt)
        check("link_cleared_from_address_bar", "#crew=" not in bp.url, bp.url)
        await bp.fill("#cwMe", "Bennett"); await bp.click("#cwJoin"); await bp.wait_for_timeout(1500)
        crews_b = await bp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]')")
        check("joined", len(crews_b) == 1 and crews_b[0]["i"] == crew_id and crews_b[0]["own"] is False, crews_b)
        await bp.evaluate("document.querySelector('#crewCard [data-cx]').click()")
        # Bennett sends a hot bite from the map
        ok = await tap(bp, SPOT); check("tell_my_crew_on_tap", ok)
        await bp.click("#rdMore"); await bp.click("#crewIt"); await bp.wait_for_timeout(500)
        await bp.select_option("#cwSp", "Yellowtail"); await bp.fill("#cwN", "3"); await bp.fill("#cwNote", "on the yoyo, 120 ft")
        await bp.click("#cwSend"); await bp.wait_for_timeout(1500)
        posts = posts_of(crew_id)
        check("posted", len(posts) == 1, len(posts))
        raw = b64u_bytes(posts[0]["ct"]) if posts else b""
        check("scrambled_on_the_server", posts and not any(w.encode() in raw for w in ("Yellowtail", "Bennett", "yoyo", "33.3", "117.7")) and len(raw) > 40, raw[:40])
        # moving the post to another crew doesn't work (it's bound to its crew)
        other = await bp.evaluate("""async ([p, k]) => { try { const key = await crypto.subtle.importKey('raw', Uint8Array.from(atob(k.replace(/-/g,'+').replace(/_/g,'/')), c => c.charCodeAt(0)), 'AES-GCM', false, ['decrypt']);
            const b = s => Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')), c => c.charCodeAt(0));
            await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b(p.iv), additionalData: new TextEncoder().encode('A'.repeat(22)) }, key, b(p.ct)); return 'opened'; } catch (e) { return 'refused'; } }""", [posts[0], d["k"]])
        check("bound_to_its_crew", other == "refused", other)
        # Kyle sees it
        await kp.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
        await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(300)
        await kp.evaluate("document.querySelector('#crewList [data-crew]').click()"); await kp.wait_for_timeout(1800)
        feed = await kp.evaluate("document.querySelector('.cwlist').innerText")
        check("kyle_reads_it", "Yellowtail ×3" in feed and "Bennett" in feed and "on the yoyo, 120 ft" in feed, feed[:200])
        kdel = await kp.evaluate("document.querySelectorAll('.cwlist [data-del]').length")
        check("the_leader_can_delete_any_post", kdel == 1, kdel)   # Kyle made the group, so he leads it (v0.12)
        await kp.evaluate("document.querySelector('#crewCard [data-cx]').click()"); await kp.evaluate(VIEW % (SPOT[0], SPOT[1], 12)); await kp.wait_for_timeout(1200)
        mk = await kp.evaluate("[...document.querySelectorAll('.cwm')].map(e => e.textContent)")
        check("on_kyles_map", any("Bennett" in m and "🔥" in m for m in mk), mk)
        # Bennett deletes it; Kyle's list follows
        await bp.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
        await bp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await bp.wait_for_timeout(300)
        await bp.evaluate("document.querySelector('#crewList [data-crew]').click()"); await bp.wait_for_timeout(1500)
        await bp.click(".cwlist [data-del]"); await bp.click(".cwlist [data-del]"); await bp.wait_for_timeout(1200)
        check("deleted_on_server", len(posts_of(crew_id)) == 0, len(posts_of(crew_id)))
        await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(300)
        await kp.evaluate("document.querySelector('#crewList [data-crew]').click()"); await kp.wait_for_timeout(1800)
        feed2 = await kp.evaluate("document.querySelector('.cwlist').innerText")
        check("delete_reaches_kyle", "Yellowtail" not in feed2 and "No posts yet" in feed2, feed2[:160])
        # a forged link: right crew id, wrong key
        bad = BASE + "index.html#crew=" + base64.urlsafe_b64encode(json.dumps({"v": 2, "i": crew_id, "k": "A" * 43, "j": "B" * 43, "n": "Dana Point crew"}).encode()).decode().rstrip("=")
        ca, cp, cerr = await phone(b); await ready(cp, bad); await cp.fill("#cwMe", "Stranger"); await cp.click("#cwJoin"); await cp.wait_for_timeout(1500)
        left = await cp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]').length"); t = await cp.evaluate("document.querySelector('#toast').textContent")
        check("wrong_key_gets_nothing", left == 0 and "isn’t on the server" in t, (left, t))
        # Kyle leaves
        await kp.evaluate("document.querySelector('#cwLeave').click()"); await kp.evaluate("document.querySelector('#cwLeave') && document.querySelector('#cwLeave').click()"); await kp.wait_for_timeout(500)
        kc = await kp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]').length")
        check("leave_clears_it", kc == 0, kc)
        check("no_page_errors", not kerr and not berr and not cerr, kerr + berr + cerr)
        await b.close()
try: asyncio.run(run())
finally: DEV.close()
print(json.dumps(out, indent=1, ensure_ascii=False))
print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
sys.exit(1 if fails else 0)
