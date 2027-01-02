"""Offline phone regression for a catch at the same position as a saved spot.

Run with python -B tools/test_spot_and_catch.py, or pass --web PATH to
point at a separate static web directory. Only the UI shell is read.
"""
import argparse
import base64
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


ORIGIN = "https://spot-catch.invalid/"
NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
HERE, EAST = [33, -118], [33, -117.86]
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
DATA = {
    "data/spots.json": dict(ports=[dict(n="Cove Pier", lat=33.22, lon=-117.79, out=0, z=[])], spots=[]),
    "data/app.json": dict(built=NOW.isoformat(), days=["2026-12-28"], sdays=[],
                          grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
                          temp="t8:" + "Wlpa" * 3, depth="q8:" + "GBgY" * 3,
                          land=[], rings=[], brk=[], contFm=[], range=[60, 68], buoys=[],
                          stats=dict(fromSharp="2026-12-28"),
                          headline=dict(h1="Test", lede="", buoyEnd="Dec 28")),
    "data/pipes.json": dict(pipes=[]),
    "data/mpa.json": {"areas": [{
        "name": "Invented Outer Reserve", "type": "Reserve", "noTake": True, "rule": "No fishing.",
        "rings": [[[31.49, -118.76], [31.49, -118.74], [31.51, -118.74], [31.49, -118.76]]],
    }]},
    "data/storms.json": dict(v=1, built=NOW.isoformat(), storms=[]),
}
FISH = ["Calico bass", "Yellowtail", "Sand bass"]
WEST = [33, -118.0031]  # 18 screen pixels west at zoom 13
START = [33.014, -118]
CASES = ("single", "share", "multiple-first", "multiple-second", "hazard", "circles",
         "away", "route", "boat", "hide", "move", "delete", "plain",
         "badge", "layers", "open-delete", "open-log", "mixed", "stacked-hazard",
         "adjacent-pin", "adjacent-canvas", "adjacent-pin-route", "adjacent-canvas-route")


def until(pg, condition, arg=None):
    """Wait for a condition in the page. wait_for_function asks again with a
    script of its own, which the page's security policy refuses, so on a slow
    machine it fails on the second look. evaluate is allowed every time."""
    for _ in range(100):
        if pg.evaluate(condition, arg):
            return
        pg.wait_for_timeout(50)
    raise AssertionError("still not true after 5 seconds: " + condition)


def serve(route, web, traffic):
    url = urlsplit(route.request.url)
    if url.scheme != "https" or url.netloc != "spot-catch.invalid" or route.request.method != "GET":
        traffic["blocked"] += 1
        return route.abort()
    k = url.path[1:]
    if k in DATA:
        return route.fulfill(json=DATA[k])
    if k == "peer":
        return route.fulfill(content_type="text/html", body="<title>Local peer</title>")
    path = Path(os.path.normpath(web / k))   # not resolve(): the gate's copy of web/ is made of links
    asset = k.startswith(("icons/", "fonts/", "fish/")) and path.suffix in (".woff2", ".webp", ".png", ".svg")
    if (k in SHELL or asset) and web in path.parents and path.is_file():
        return route.fulfill(path=path, content_type="text/javascript" if k.endswith(".js") else None)
    return route.fulfill(status=404, body="")


def entry(i, where):
    return dict(id=f"fish{i}", v=1, t=f"2026-12-28T1{6-i}:12:00.000Z",
                lat=where[0], lon=where[1], src="tap", species=FISH[i], count=1,
                kept="released", size=None, bait="", method="", notes=f"Record {i}",
                cond=dict(live=True, depthFt=92, sst=dict(f=64)))


def marker(pg, label, out):
    # Compare rendered pixels, including the canvas path. No reference image required.
    paint(pg)
    x, y, _ = point(pg, HERE)
    png = pg.screenshot(clip=dict(x=x-26, y=y-26, width=52, height=52), scale="css")
    if out:
        (out / (label+".png")).write_bytes(png)
    return base64.b64encode(png).decode()


def differences(pg, before, after):
    return pg.evaluate("""async pair => {
      const pictures = await Promise.all(pair.map(async s=>{
        const b=Uint8Array.from(atob(s),v=>v.charCodeAt(0));
        const im=await createImageBitmap(new Blob([b],{type:'image/png'}));
        const ctx=new OffscreenCanvas(52,52).getContext('2d');
        ctx.drawImage(im,0,0); im.close();
        return ctx.getImageData(0,0,52,52).data;
      }));
      let changed=0, center=0;
      const [a,b]=pictures;
      for(let i=0;i<52*52;i++) {
        if(Math.max(...[0,1,2].map(c=>Math.abs(a[4*i+c]-b[4*i+c])))<48) continue;
        changed++;
        if(Math.hypot(i%52-25.5,Math.floor(i/52)-25.5)<8) center++;
      }
      return {changed,center};
    }""",[before,after])


def ready(pg, case, out):
    marks = [dict(id="mreef001", name="Kelp Ridge", type="hazard" if case == "hazard" else "pin",
                  lat=HERE[0], lon=HERE[1], note="Submerged rock", t="2026-12-27T12:00:00Z")]
    if case == "stacked-hazard":
        marks[0]["type"] = "hazard"
        marks.append(dict(marks[0], id="mnormal01", type="pin", name="Other pin", note=""))
    adjacent = case.startswith("adjacent-")
    dense = case == "circles" or "canvas" in case
    if adjacent:
        marks.extend([dict(marks[0], id="mwest0001", type="hazard", name="West Hazard",
                           lat=WEST[0], lon=WEST[1], note="West shoal"),
                      dict(marks[0], id="mstart001", name="Start", lat=START[0], lon=START[1])])
    if dense:
        marks.extend(dict(name=f"Other {i}", type="pin", lat=33.7, lon=-118.7+i/1000)
                     for i in range(251 - len(marks)))
    pg.set_default_timeout(4500)
    pg.clock.install(time=NOW)
    pg.add_init_script("""
      Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.clip=t}}});
      Object.defineProperty(navigator,'share',{value:async p=>{window.shared=p}});
      Object.defineProperty(navigator,'geolocation',{value:{watchPosition:()=>1,clearWatch:()=>{},
          getCurrentPosition:()=>{}}});
      for(const [k,v] of Object.entries({test:1, portSet:1, tipsSeen:1, ver:"9.9.9",
        state:{port:0,mode:"temps",marks:true,catches:true,spots:false,ov:"temp"}}))
        localStorage.setItem("sfc."+k,JSON.stringify(v));
      sessionStorage.setItem("sfc.view","[32.915,-117.95,10]");
      localStorage.setItem("sfc.marks",JSON.stringify(%s));
    """ % json.dumps(marks))
    pg.goto(ORIGIN+"index.html#map", wait_until="domcontentloaded")
    pg.wait_for_selector("body[data-ready='1'] #map")
    until(pg, "n=>window.sfcT?.marks.length===n && sfcT.map.getZoom()===10", arg=len(marks))
    pg.evaluate("document.fonts.ready")
    if adjacent:
        pg.evaluate("ll=>{sfcT.map.setView(ll,13,{animate:false})}",HERE)
        paint(pg)
        x,y,_ = point(pg,HERE)
        u,v,_ = point(pg,WEST)
        assert (x-u,y-v)==(18,0), (x,y,u,v)
        print("  shared",x,y,"hazard",u,v,"marks",len(marks))
    if dense:
        pg.wait_for_selector(".leaflet-marks-pane canvas")
    else:
        pg.wait_for_selector(".leaflet-marks-pane .mk")
    compare = case in ("single", "hazard", "circles")
    if compare:
        before = marker(pg,case+"-plain",out)
    rows = [entry(0, HERE)]
    if case.startswith("multiple"):
        rows.extend([entry(1, HERE), entry(2, EAST)])
    elif case == "away":
        rows.append(entry(2, EAST))
    elif case == "plain":
        rows.clear()
    elif case == "mixed":
        rows.append(dict(entry(1, HERE), obs=True, species="Conditions", count=0))
    pg.evaluate("""async rows=>{
      for(const row of rows) await sfcT.DB.put(row);
      await sfcT.loadCatches();
    }""", rows)
    assert pg.evaluate("sfcT.catches.map(x=>[x.id,x.lat,x.lon])") == [
        [e["id"], e["lat"], e["lon"]] for e in rows]
    assert pg.evaluate("sfcT.marks[0].name==='Kelp Ridge' && !sfcT.S.hide && sfcT.S.catches && sfcT.S.marks")
    paint(pg)
    if compare:
        return differences(pg,before,marker(pg,case+"-shared",out))


def paint(pg):
    until(pg, "() => !sfcT.map._animatingZoom && !sfcT.map._panAnim?._inProgress")
    pg.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))")


def point(pg, ll):
    x, y, hit = pg.evaluate("""ll=>{
      const m=sfcT.map, p=m.latLngToContainerPoint(ll), b=m.getContainer().getBoundingClientRect();
      const x=Math.round(p.x+b.left), y=Math.round(p.y+b.top), el=document.elementFromPoint(x,y);
      return [x,y,el?.closest('#map') ? el.tagName+'.'+(el.getAttribute('class')||'') : null];
    }""", ll)
    if not hit:
        raise RuntimeError(f"Map target obscured at {x},{y}")
    return x, y, hit


def tap(pg, ll=HERE):
    x, y, hit = point(pg, ll)
    print(f"  touch {x},{y} on {hit[:65]}")
    pg.touchscreen.tap(x,y)
    pg.wait_for_selector("#readout:visible, #hlogDetail .hldtitle:visible")
    if pg.locator("#hlogDetail .hldtitle").is_visible():
        print("  opened catch", pg.locator("#hlogDetail .hldtitle").inner_text())
    else:
        print("  opened", pg.locator("#readout").inner_text().splitlines()[:3])


def detail(pg, i):
    title = pg.locator("#hlogDetail .hldtitle")
    expect(title).to_be_visible()
    expect(title).to_have_text(FISH[i])
    expect(pg.locator("#hlogDetail .hldmore")).to_contain_text(f"Record {i}")


def spot(pg, count):
    card = pg.locator("#readout")
    assert card.is_visible(), "Expected saved spot first"
    expect(card.locator("#rdName")).to_contain_text("Kelp Ridge")
    expect(card.locator("#goIt")).to_be_visible()
    if not count:
        expect(card).not_to_contain_text(re.compile(r"\d+ catch(?:es)? here", re.I))
        return
    link = card.get_by_text("1 catch here" if count == 1 else "2 catches here", exact=True)
    expect(link).to_be_visible()
    return link


def exercise(pg, case, pixels, out):
    card = pg.locator("#readout")
    if pixels:
        print("  marker pixels", pixels)
    badge = pg.locator(".leaflet-marks-pane .catchBadge .ic-catch")
    if case.startswith("adjacent-"):
        expect(badge).to_be_visible()
        assert badge.evaluate("""el=>{
          const b=el.getBoundingClientRect(), hit=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
          return getComputedStyle(el).pointerEvents==='none' && hit && !hit.closest('.catchBadge')
        }"""), "Fish badge can intercept the map"
        if out:
            x,y,_ = point(pg,HERE)
            pg.screenshot(path=out/(case+".png"),clip=dict(x=x-50,y=y-35,width=110,height=70))
        if case == "adjacent-pin":
            # Ensure that the nearby hazard doesn't cover the fish as the map zooms.
            for z in (13,16,13):
                pg.evaluate("z=>{sfcT.map.setZoom(z,{animate:false})}",z)
                paint(pg)
                x,y,_ = point(pg,WEST)
                b = badge.bounding_box()
                distance = ((b["x"]+b["width"]/2-x)**2+(b["y"]+b["height"]/2-y)**2)**.5
                print("  zoom",z,"badge to hazard px",round(distance,1))
                assert distance > 22, "Hazard covers the fish"
        if case.endswith("-route"):
            pg.locator("#btnLayers").tap()
            pg.locator("#btnRuler").tap()
            expect(pg.locator("#routebar")).to_be_visible()
            for i,ll in enumerate([START,WEST],1):
                x,y,hit = point(pg,ll)
                print("  route touch",x,y,hit)
                pg.touchscreen.tap(x,y)
                until(pg, "i=>sfcT.labels.route().length>=i",arg=i)
            pts = pg.evaluate("sfcT.labels.route()")
            print("  route",pts,"expected",[START,WEST])
            assert pts == [START,WEST], "Route missed neighboring hazard"
            expect(card).to_be_hidden()
        else:
            x,y,_ = point(pg,WEST)
            assert not pg.evaluate("p=>!!document.elementFromPoint(...p).closest('.catchBadge')", [x,y])
            tap(pg,WEST)
            expect(card.locator("#rdName")).to_contain_text("West Hazard")
            expect(card.locator(".haz")).to_contain_text("West shoal")
            expect(card.locator("#rdHere")).to_have_count(0)
            card.locator(".x").tap()
            paint(pg)
            tap(pg)
            spot(pg,1)
        return
    if case in ("badge", "stacked-hazard"):
        expect(badge).to_have_count(1)
        expect(badge).to_be_visible()
        if case == "stacked-hazard":
            tap(pg)
            expect(card.locator(".haz")).to_contain_text("Hazard")
            card.locator(".x").tap()
            paint(pg)
        # The fish is decorative. Tap its actual center through to the pin beneath.
        b = badge.bounding_box()
        x,y = round(b["x"] + b["width"]/2), round(b["y"] + b["height"]/2)
        hit = pg.evaluate("""p=>document.elementFromPoint(...p)
            .closest('.leaflet-marker-icon')?.querySelector('.mk')?.className""", [x,y])
        print("  badge center lands on",hit)
        assert hit and ("hazard" in hit if case == "stacked-hazard" else "pin" in hit)
        pg.touchscreen.tap(x,y)
        expect(card).to_be_visible()
        spot(pg,1)
        if case == "stacked-hazard":
            expect(card.locator(".haz")).to_contain_text("Hazard")
        return
    if case == "layers":
        def switch(selector):
            pg.locator(selector).evaluate("e=>e.click()")
            paint(pg)
        switch("#lCatches")
        expect(badge).to_have_count(0)
        tap(pg)
        spot(pg,0)
        switch("#lCatches")
        spot(pg,1)
        expect(badge).to_be_visible()
        switch("#lMarks")
        expect(card).to_be_hidden()
        expect(badge).to_have_count(0)
        tap(pg)
        detail(pg,0)
        return
    if case in ("open-delete", "open-log", "mixed"):
        tap(pg)
        if case == "mixed":
            card.get_by_text("1 catch · 1 report here", exact=True).tap()
            expect(card.get_by_text("Conditions", exact=True)).to_be_visible()
            card.get_by_text(FISH[0], exact=True).tap()
            detail(pg,0)
            return
        spot(pg,1)
        if case == "open-delete":
            pg.locator("#markList [data-del]").evaluate("b=>b.click()")
            pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click()
            expect(card).to_be_hidden()
            paint(pg)
            tap(pg)
            detail(pg,0)
        else:
            pg.evaluate("""async e=>{await sfcT.DB.put(e); await sfcT.loadCatches()}""",entry(1,HERE))
            spot(pg,2).tap()
            expect(card.get_by_text(FISH[1],exact=True)).to_be_visible()
            pg.evaluate("""async ()=>{await sfcT.DB.del("fish0");await sfcT.loadCatches()}""")
            spot(pg,1).tap()
            detail(pg,1)
        return
    if case == "route":
        pg.locator("#btnLayers").tap()
        pg.locator("#btnRuler").tap()
        expect(pg.locator("#routebar")).to_be_visible()
        for i, ll in enumerate([EAST, HERE], 1):
            pg.touchscreen.tap(*point(pg,ll)[:2])
            until(pg, "i=>sfcT.labels.route().length>=i", arg=i)
        pts = pg.evaluate("sfcT.labels.route()")
        print("  route", pts)
        assert len(pts)==2 and pts[1]==HERE and max(abs(a-b) for a,b in zip(pts[0],EAST))<.001
        expect(pg.locator("#rbTotal")).to_contain_text("1 leg")
        expect(card).to_be_hidden()
        expect(pg.locator("#hlogDetail")).to_be_hidden()
        return
    if case == "boat":
        pg.evaluate("ll=>sfcT.short.boat(...ll)", HERE)
        pg.wait_for_selector('[aria-label^="Your boat. Copy its position"]')
        paint(pg)
        tap(pg)
        expect(pg.locator("#readout.me")).to_be_visible()
        expect(card).not_to_contain_text("Kelp Ridge")
        return
    if case == "hide":
        pg.evaluate("document.querySelector('#hideBtn').click()")
        until(pg, "sfcT.S.hide")
        paint(pg)
        expect(pg.locator("#map")).not_to_contain_text("Kelp Ridge")
        expect(pg.locator("#map .mk:visible, #map .ck:visible")).to_have_count(0)
        tap(pg)
        expect(card).to_be_visible()
        expect(card).not_to_contain_text(re.compile("Kelp Ridge|catch(?:es)? here|Calico bass",re.I))
        assert pg.evaluate("sfcT.marks.length===1 && sfcT.catches.length===1")
        return
    if case == "move":
        # The editor has no position fields. Simulate a coordinate update by another tab.
        peer = pg.context.new_page()
        try:
            peer.goto(ORIGIN+"peer",timeout=4000)
            peer.evaluate("""ll=>{const a=JSON.parse(localStorage.getItem('sfc.marks'));
              [a[0].lat,a[0].lon]=ll; localStorage.setItem('sfc.marks',JSON.stringify(a))}""", EAST)
        finally:
            peer.close()
        until(pg, "x=>sfcT.marks[0].lon===x",arg=EAST[1])
        paint(pg)
        tap(pg,EAST)
        spot(pg,0)
        card.locator(".x").tap()
    if case == "delete":
        pg.evaluate("document.querySelector('#markList [data-del]').click()")
        pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click()
        until(pg, "sfcT.marks.length===0")
        paint(pg)
        expect(pg.locator("#map")).not_to_contain_text("Kelp Ridge")
    tap(pg, EAST if case == "away" else HERE)
    if case in ("move","delete","away"):
        detail(pg,2 if case=="away" else 0)
        return
    if case == "plain":
        spot(pg,0)
        return
    if pixels and case != "hazard":
        # A silent removal of the fish leaves the same pin. The indicator's
        # meaning still needs a visual check. A hazard keeps its central glyph.
        assert pixels["changed"] >= 10, "No visible change to the saved pin after logging"
    if case == "hazard":
        assert card.is_visible(), "Catch opened instead of hazard"
        assert pixels["center"] < 70, "Hazard symbol obscured"
        expect(card.locator(".haz")).to_contain_text("Hazard")
        expect(card.locator(".haz")).to_contain_text("Submerged rock")
    multi = case.startswith("multiple")
    link = spot(pg,2 if multi else 1)
    share = card.get_by_role("button",name=re.compile(r"^Share\b",re.I))
    expect(share).to_be_visible()
    expect(share).to_be_enabled()
    if out and case in ("single", "hazard", "circles"):
        paint(pg)
        pg.screenshot(path=out/(case+"-card.png"), animations="disabled")
    if case == "share":
        share.tap()
        until(pg, "Boolean(window.shared?.url)")
        payload = pg.evaluate("window.shared.url").split("#spots=")[1]
        assert json.loads(base64.urlsafe_b64decode(payload+"==="))["s"] == [["Kelp Ridge",*HERE,"pin"]]
        return
    if case == "circles":
        card.locator("#goIt").tap()
        until(pg, "!!localStorage.getItem('sfc.navTo')")
        n = pg.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")
        assert [n["lat"],n["lon"],n["name"]]==[*HERE,"Kelp Ridge"]
        return
    link.tap()
    choice = int(case == "multiple-second")
    if multi:
        # The short list may be inline or in a separate sheet.
        rows = [pg.get_by_text(re.compile(re.escape(f),re.I)).filter(visible=True) for f in FISH]
        for row in rows[:2]:
            expect(row).to_have_count(1)
        expect(rows[2]).to_have_count(0)
        if out and choice == 0:
            paint(pg)
            pg.screenshot(path=out/"multiple-card.png", animations="disabled")
        rows[choice].tap()
    detail(pg,choice)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web",type=Path,default=Path(__file__).resolve().parents[1]/"web")
    parser.add_argument("--case",action="append",choices=CASES)
    parser.add_argument("--evidence",type=Path,help="Optional directory for marker crops")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Run with Python assertions enabled")
    if args.evidence:
        args.evidence.mkdir(parents=True,exist_ok=True)
    web=args.web.resolve()
    missing=sorted(k for k in SHELL if not (web/k).is_file())
    if missing:
        parser.error(f"Missing UI files: {missing}")
    totals,traffic=Counter(),Counter()
    expect.set_options(timeout=3000)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(timeout=12000,args=["--disable-background-networking",
            "--disable-component-update","--disable-quic","--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            for case in args.case or CASES:
                print(case)
                ctx=browser.new_context(viewport={"width":390,"height":844}, device_scale_factor=2,
                    is_mobile=True,has_touch=True,offline=True,service_workers="block",
                    reduced_motion="reduce",timezone_id="America/Los_Angeles")
                status,why,errors="SETUP","",[]
                try:
                    ctx.route("**/*",lambda r:serve(r,web,traffic))
                    ctx.route_web_socket("**/*",lambda ws:ws.close())
                    pg=ctx.new_page()
                    pg.on("pageerror",lambda e:errors.append(str(e)))
                    pixels=ready(pg,case,args.evidence)
                    if errors:
                        raise RuntimeError(errors)
                    status="FAIL"
                    exercise(pg,case,pixels,args.evidence)
                    if errors:
                        raise AssertionError(errors)
                    status="PASS"
                except Exception as exc:
                    why=str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
                    if isinstance(exc,RuntimeError):
                        status="SETUP"
                finally:
                    ctx.close()
                print(status,case,why,errors or "")
                totals[status]+=1
        finally:
            browser.close()
    print(" ".join(f"{s}={totals[s]}" for s in ("PASS","FAIL","SETUP")),dict(traffic))
    return 2 if totals["SETUP"] else int(bool(totals["FAIL"]))


if __name__=="__main__":
    raise SystemExit(main())
