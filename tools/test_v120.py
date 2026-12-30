"""v0.12: code group leaders
Four phones against the group server's own code run here (tools/crew_dev_server.mjs):
- Kyle makes "Dana Point boys" and leads it; Testpal and Pat join from his link; everyone sees the members, Kyle as leader,
  and only Kyle gets Remove and Make leader
- Kyle removes Pat: Pat's phone drops the group the next time it looks, his old link no longer joins, Testpal's phone picks up
  the new link by itself, and Sam joins with it
- Kyle hands the lead to Testpal: now only Testpal can remove people; as leader he deletes Sam's post
- Kyle's backup file carries the group: a fresh phone restored from it is still in the group and still leads it
- a group made before leaders (the old kind): its maker's phone joins and takes the lead by itself; another phone joins as a member;
  when that leader's phone hasn't checked in for two weeks, the member is offered the lead and takes it
- the server holds no names, keys, tokens or invite secrets it could read

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v120.py http://127.0.0.1:8796/
"""
import asyncio, base64, hashlib, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from crew_dev import DevServer
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
DEV = DevServer()
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False}
b64u = lambda b: base64.urlsafe_b64encode(b).decode().rstrip("=")
link_of = lambda u: json.loads(base64.urlsafe_b64decode(u.split("#crew=")[1] + "==="))

async def phone(b, name, crews=None):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", accept_downloads=True)
    await fresh_data(ctx); await DEV.route(ctx)
    extra = f"localStorage.setItem('sfc.crews', {json.dumps(json.dumps(crews))});" if crews else ""
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); {extra} }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    return pg, errs
async def ready(pg, url):
    await pg.goto(url, wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1200)
async def join(pg, url):
    await ready(pg, url); await pg.click("#cwJoin"); await pg.wait_for_timeout(1500)
    await pg.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
async def open_group(pg):   # Mine › Code groups › the first group; waits for its members
    await pg.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
    await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
    await pg.evaluate("document.querySelector('#crewList [data-crew]') && document.querySelector('#crewList [data-crew]').click()")
    await pg.wait_for_timeout(1800)
MEMBERS = "[...document.querySelectorAll('#cwMemList li[data-m]')].map(li => ({ t: li.querySelector('.cwmn').textContent.replace(/\s+/g, ' ').trim(), rm: !!li.querySelector('[data-rm]'), lead: !!li.querySelector('[data-handoff]') }))"
async def press(pg, who, what):   # tap twice (the buttons ask to be sure)
    sel = f"#cwMemList li[data-m]:has(b:text-is('{who}')) [data-{what}]"
    await pg.click(sel); await pg.click(sel); await pg.wait_for_timeout(1800)

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        kp, kerr = await phone(b, "Kyle"); bp, berr = await phone(b, "Testpal"); pp, perr = await phone(b, "Pat"); sp, serr = await phone(b, "Sam")
        # Kyle makes the group and leads it
        await ready(kp, BASE + "index.html"); await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(300)
        await kp.evaluate("document.querySelector('#crewNew').click()"); await kp.fill("#cwName", "Dana Point boys"); await kp.click("#cwMake"); await kp.wait_for_timeout(2000)
        link1 = await kp.evaluate("document.querySelector('#cwLink').value"); d1 = link_of(link1)
        lead_txt = await kp.evaluate("document.querySelector('.cwlead') && !document.querySelector('.cwlead').hidden ? document.querySelector('.cwlead').textContent : ''")
        check("maker_leads", "You lead this group" in lead_txt and d1.get("v") == 2 and len(d1.get("j", "")) == 43, (lead_txt, d1))
        await join(bp, link1); await join(pp, link1)
        await open_group(kp); km = await kp.evaluate(MEMBERS); out["kyle_sees"] = km
        names = [m["t"] for m in km]
        check("members_listed_leader_first", len(km) == 3 and "Kyle (you)" in names[0] and "leader" in names[0] and any("Testpal" in n for n in names) and any("Pat" in n for n in names), km)
        check("leader_gets_remove_and_handoff", [m["rm"] for m in km] == [False, True, True] and [m["lead"] for m in km] == [False, True, True], km)
        await open_group(bp); bm = await bp.evaluate(MEMBERS)
        check("members_see_the_list_but_no_controls", len(bm) == 3 and not any(m["rm"] or m["lead"] for m in bm) and any("Kyle" in m["t"] and "leader" in m["t"] for m in bm), bm)
        # Kyle removes Pat
        await press(kp, "Pat", "rm")
        km2 = await kp.evaluate(MEMBERS); link2 = await kp.evaluate("document.querySelector('#cwLink').value"); d2 = link_of(link2)
        check("removed_from_the_list", len(km2) == 2 and not any("Pat" in m["t"] for m in km2), km2)
        check("removal_replaces_the_invite", d2["j"] != d1["j"] and d2["k"] == d1["k"] and d2["i"] == d1["i"], (d1.get("j"), d2.get("j")))
        await open_group(pp); await pp.wait_for_timeout(800)
        pc = await pp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]').length"); pt = await pp.evaluate("document.querySelector('#toast').textContent")
        check("removed_phone_drops_the_group", pc == 0 and "no longer in" in pt, (pc, pt))
        await ready(pp, link1); await pp.click("#cwJoin"); await pp.wait_for_timeout(1500)
        pc2 = await pp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]').length"); pt2 = await pp.evaluate("document.querySelector('#toast').textContent")
        check("old_link_no_longer_joins", pc2 == 0 and "doesn’t work" in pt2, (pc2, pt2))
        await open_group(bp); blink = await bp.evaluate("document.querySelector('#cwLink').value")
        check("members_get_the_new_link", link_of(blink)["j"] == d2["j"], (link_of(blink).get("j"), d2["j"]))
        await join(sp, blink); sc = await sp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]')")
        check("new_link_joins", len(sc) == 1 and sc[0].get("mid"), sc)
        # Kyle's backup carries the group: a fresh phone restored from it is still in the group, still its leader, and not a second member
        await kp.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
        await kp.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await kp.wait_for_timeout(300)
        await kp.evaluate("document.querySelector('#btnSet').click()"); await kp.wait_for_timeout(300)
        async with kp.expect_download() as dl: await kp.click("#setBackup")
        import tempfile; f = pathlib.Path(tempfile.mkdtemp()) / "backup.json"; await (await dl.value).save_as(str(f)); bk = json.loads(f.read_text())
        g = (bk.get("groups") or [{}])[0]
        check("backup_holds_the_group", len(bk.get("groups") or []) == 1 and g.get("i") == d1["i"] and g.get("j") == d2["j"] and len(g.get("m", "")) == 43 and g.get("mid") and bk.get("me") == "Kyle", {k: (v if k in ("n", "own") else "…") for k, v in g.items()})
        k2, k2err = await phone(b, ""); await ready(k2, BASE + "index.html"); await k2.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await k2.wait_for_timeout(300)
        await k2.evaluate("document.querySelector('#btnSet').click()"); await k2.wait_for_timeout(300)
        async with k2.expect_file_chooser() as fc: await k2.click("#setRestore")
        await (await fc.value).set_files(str(f)); await k2.wait_for_timeout(2500)
        t2 = await k2.text_content("#toast") or ""
        await open_group(k2); k2m = await k2.evaluate(MEMBERS); k2lead = await k2.evaluate("!document.querySelector('.cwlead').hidden")
        check("restored_phone_still_leads", "1 code group came back" in t2 and k2lead and len(k2m) == 3 and sum("Kyle" in m["t"] for m in k2m) == 1, (t2, k2lead, k2m))
        # Sam posts; Kyle hands the lead to Testpal, who deletes Sam's post
        st, _ = DEV.call("GET", "/v1/health"); check("server_up", st == 200, st)
        await open_group(kp); await press(kp, "Testpal", "handoff")
        km3 = await kp.evaluate(MEMBERS)
        check("handoff_moves_the_controls", not any(m["rm"] for m in km3) and any("Testpal" in m["t"] and "leader" in m["t"] for m in km3), km3)
        await open_group(bp); bm2 = await bp.evaluate(MEMBERS); blead = await bp.evaluate("!document.querySelector('.cwlead').hidden")
        check("new_leader_has_the_controls", blead and any(m["rm"] for m in bm2), bm2)
        # Sam sends a hot bite through the app's own code, then Testpal (leader) deletes it
        await sp.evaluate("document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()")
        await sp.evaluate("window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: 33.33, lon: -117.76, z: 13}}))"); await sp.wait_for_timeout(1200)
        bb = await (await sp.query_selector("#map")).bounding_box()
        for _ in range(3):
            await sp.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] * .4); await sp.wait_for_timeout(1200)
            if await sp.evaluate("!document.querySelector('#readout').hidden && !!document.querySelector('#crewIt')"): break
        await sp.click("#rdMore"); await sp.click("#crewIt"); await sp.wait_for_timeout(400); await sp.click("#cwSend"); await sp.wait_for_timeout(1500)
        cid = d1["i"]; posts = [k for k in DEV.dump()[cid] if k.startswith("p:")]
        check("sam_posted", len(posts) == 1, posts)
        await open_group(bp); await bp.click(".cwlist [data-del]"); await bp.click(".cwlist [data-del]"); await bp.wait_for_timeout(1200)
        check("leader_deletes_any_post", len([k for k in DEV.dump()[cid] if k.startswith("p:")]) == 0, DEV.dump()[cid].keys())
        # a group from before leaders: its maker's phone joins and takes the lead by itself
        k3 = b64u(bytes(range(32))); i3 = b64u(bytes(range(40, 56))); inv3 = b64u(hashlib.sha256(("sfc-crew-token:" + k3).encode()).digest())
        st, r = DEV.call("POST", "/v1/crews", {"id": i3, "auth": hashlib.sha256(inv3.encode()).hexdigest()}); check("old_group_made", st == 201, (st, r))
        old = [{"i": i3, "k": k3, "n": "Old crew", "at": 1, "own": True}]
        op, oerr = await phone(b, "Kyle", old); await ready(op, BASE + "index.html"); await open_group(op)
        oc = await op.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]')")
        check("old_group_maker_takes_the_lead", len(oc) == 1 and oc[0].get("mid") and oc[0].get("lead") == oc[0]["mid"], oc)
        mp, merr = await phone(b, "Testpal", [{**old[0], "own": False}]); await ready(mp, BASE + "index.html"); await open_group(mp)
        mc = await mp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]')")
        check("old_group_member_joins", len(mc) == 1 and mc[0].get("mid") and mc[0].get("lead") == oc[0]["mid"], mc)
        st, _ = DEV.call("GET", f"/v1/crews/{i3}/posts?since=0", token=inv3); check("old_group_now_needs_membership", st == 401, st)
        # the old group's leader goes quiet for two weeks: a member can take over
        DEV.days_later(15)
        await ready(mp, BASE + "index.html")   # a fresh start: the members list is remembered for a few minutes while the app stays open
        await open_group(mp); note = await mp.evaluate("(document.querySelector('#cwMemList .cwnone') || {}).textContent || ''")
        check("leader_gone_two_weeks_offer", "hasn’t opened the group in two weeks" in note and await mp.evaluate("!!document.querySelector('#cwMemList [data-claim]')"), note)
        await mp.click("#cwMemList [data-claim]"); await mp.wait_for_timeout(1800)
        mc2 = await mp.evaluate("JSON.parse(localStorage.getItem('sfc.crews') || '[]')")
        check("member_takes_over", mc2 and mc2[0].get("lead") == mc2[0].get("mid") and await mp.evaluate("!document.querySelector('.cwlead').hidden"), mc2)
        dump = json.dumps(DEV.dump())
        check("server_holds_nothing_readable", not any(w in dump for w in ("Kyle", "Testpal", "Pat", "Sam", "Dana Point", d1["k"], d1["j"], d2["j"])), "")
        check("no_page_errors", not (kerr or berr or perr or serr or oerr or merr or k2err), (kerr + berr + perr + serr + oerr + merr + k2err)[:3])
        await b.close()

try: asyncio.run(run())
finally: DEV.close()
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
