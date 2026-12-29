"""A Route speed change must preserve an overnight Plan and block stale Share.
Run python -B tools/test_plan_overnight_speed.py with local Chromium and Playwright >=1.48.
All requests are intercepted. No server is needed.
"""
import asyncio
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.async_api import async_playwright

WEB = Path(__file__).absolute().parents[1] / "web"
BASE = "http://127.0.0.1:8796/"
PT = timezone(timedelta(hours=-8))  # December only
SAT = "2026-12-12"
PORT = dict(n="Fixture Harbor", lat=33.0, lon=-118.08, z=["PZZ740", "PZZ745"], out=0, tide=None)
STOP = "Outer Trial"
GROUNDS = {"grounds": [], "known": [
    {"n": STOP, "lat": 33.20, "lon": PORT["lon"], "r": .5, "conf": "confirmed",
     "for": {PORT["n"]: ["Yellowtail"]}}]}
PINS = {
    "app":"31130422081B2D0844582CD637861A4F40AF4AE935C446CC3F35485386394B14",
    "wind":"4C17D9A4AEA1C116C68F101DE690E69E6DCAE68D9CB5D631D221E5CB174DD2E3",
    "zones":"6B4122247D9FC5EF20F2F783E5A7E9023BBF8A9ADD76679ED4E4E9172D652B1F",
    "rock":"7400319D8DC141D6EFCF09EDB26D67D5CB71A32DA05D7DBF237DD958003C3876",
    "mpa":"F6C286C177B28D6F18648DC453559EBB8B9B67436FB74498474BE1E4EB28CE7E",
    "chart":"D4185159CE9D77735AC735A17C4EBBAB97B9BE3C15FC788B9E03ED0FC2B55404",
}
FILES = ("index.html boot.js app.js home.js pages.js logpage.js friends.js native.js "
         "fish.js depth.js relief.js drift.js vendor/leaflet.js vendor/leaflet.css "
         "app.css home.css logpage.css friends.css fish.css woodcut.css").split()
TYPES = {"html":"text/html", "css":"text/css", "js":"text/javascript", "json":"application/json"}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
       "worker-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'")

def fixtures():
    files = {k: (WEB / k).read_bytes() for k in FILES}
    for name, pin in PINS.items():
        key = f"data/{name}.json"
        files[key] = (WEB / key).read_bytes()
        if hashlib.sha256(files[key]).hexdigest().upper() != pin:
            raise RuntimeError("Unexpected fixture: " + key)
    chart = json.loads(files["data/app.json"])
    chart["brk"] = []
    files["data/app.json"] = json.dumps(chart).encode()
    return files

def pt(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=PT)

def ms(t):
    return int(t.timestamp()*1000)

def clock(t):
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"

def forecast(now):
    at = ms(now)
    def series(v):
        return [[at - at % 86400000 + i*3600000, 3600000, v] for i in range(96)]
    return dict(at=at-3600000, updated=(now-timedelta(hours=2)).isoformat(), wind=series(11.112),
                gust=series(14.816), dir=series(270), wave=series(.6), per=series(12),
                swell=series(.5), swellDir=series(280))


# Non-gale advisories use the actual trip window including its one-hour margin.
# The last advisory must stay outside the margin.
PROBES = [(-30, "Trial inbound"), (45, "Trial margin"), (75, "Trial outside")]

def storage(now, back):
    items = []
    for offset, label in PROBES:
        start = back + timedelta(minutes=offset)
        items.append(dict(id="urn:test:overnight:"+str(offset), event="Small Craft Advisory",
                          what=label, zones=["PZZ740"], rank=2, severity="Moderate",
                          certainty="Likely", issued=ms(now)-600000, onset=ms(start),
                          ends=ms(start)+600000))
    state = dict(port=0, screen="day", mode="temps", under="chart", speed=40, planTrip=None,
                 planRange=15, planFish="Yellowtail", planBay=False, planSmall=False)
    seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9", state=state, lastBackup=ms(now),
                alerts=dict(schema=2, at=ms(now)-60000, list=items))
    return {"cookies": [], "origins": [{"origin": BASE[:-1], "localStorage": [
        {"name": "sfc."+k, "value": json.dumps(v)} for k, v in seed.items()]}]}


INIT = """(() => {
  const stub=(k,value)=>Object.defineProperty(navigator,k,{value});
  window.shares=[]; window.copies=[]; window.received=false; window.secondEdit=false;
  stub('share',async d=>{shares.push(d.text)});
  stub('clipboard',{writeText:async t=>{copies.push(t)}});
  stub('geolocation',{watchPosition:()=>1,clearWatch(){},getCurrentPosition(){}});
  stub('sendBeacon',()=>false); window.open=()=>null;
  for(const k of ['RTCPeerConnection','webkitRTCPeerConnection','WebTransport'])
    Object.defineProperty(window,k,{value:undefined});
  addEventListener('storage',e=>{
    if(e.isTrusted && e.key==='sfc.state' && JSON.parse(e.oldValue||'{}').speed===10 &&
       JSON.parse(e.newValue||'{}').speed===3) window.secondEdit=true;
    if(e.isTrusted && e.key==='sfc.state' && JSON.parse(e.oldValue||'{}').speed===40 &&
       JSON.parse(e.newValue||'{}').speed===10)
      // Observe after the app's queued storage redraw, even when no new plan is made.
      setTimeout(()=>setTimeout(()=>{window.received=true},0),0);
  });
})()"""

# Compare the committed trip and actual alert membership. Freshness labels can age.
SNAP = r"""labels=>{
  const $=s=>document.querySelector(s), p=sfcT.plan.last(), b=$('#planShare'), on=$('#planDays .on');
  const shown=e=>e && e.getClientRects().length && e.checkVisibility({visibilityProperty:true,opacityProperty:true});
  const rows=s=>[...$('#planOut').querySelectorAll(s)].filter(shown).map(e=>e.innerText.replace(/\s+/g,' ').trim());
  const notes=rows('.planverdict');
  return {now:Date.now(),rev:sfcT.plan.stamp(),speed:sfcT.S.speed,field:$('#planSpeed').value,
    saved:JSON.parse(localStorage.getItem('sfc.state')).speed,received,shares:shares.length,copies:copies.length,
    hint:rows('#planShareHint').join(' '), share:!shown(b)?'missing':b.disabled?'disabled':'enabled',
    card:{day:on?.dataset.day||on?.querySelector('input')?.value||'',entry:$('#backTime').value,
      manual:!sfcT.S.planTrip && !$('#planTrip [aria-pressed=true]'),range:$('#planRange').value,
      title:rows('.planfrom'),pace:rows('.planset'),times:rows('.tripTimes b'),labels:rows('.tripTimes span'),
      stops:rows('[data-plan-spot]'),runs:rows('.planplace .fine'),
      model:p && [p.departure,p.pick,p.spots.map(s=>[s.n,s.nm,s.known])],
      alerts:p?.advs.map(a=>[a.event,a.covers,a.when,a.where])||[],
      notices:labels.map(l=>notes.filter(t=>t.includes(l)).length)}};
}"""

def check_control(s, now, back, underway):
    c = s["card"]
    assert s["now"] == ms(now) and s["speed"] == s["saved"] == 40 and s["field"] == "40", s
    assert not s["received"] and s["share"] == "enabled" and not s["copies"], s
    assert c["manual"] and c["range"] == "20" and c["entry"] == back.strftime("%H:%M"), c
    assert c["day"] == SAT and c["title"] == ["Sat Dec 12 from "+PORT["n"]], c
    assert c["pace"] == ["up to 20 nm · 40 kn"] and c["stops"] == [STOP] and c["runs"], c
    assert c["model"] and c["model"][:2] == [PORT["n"], "Yellowtail"], c
    assert len(c["model"][2]) == 1 and len(c["times"]) == 4, c
    name, distance, known = c["model"][2][0]
    assert name == STOP and known and 11.9 < distance < 12.1, c
    start, dawn, _, end = c["times"]
    assert c["labels"][-1] == "Return" and end == "Sun "+clock(back), c
    if underway:
        assert start == "10:00 PM", c
    else:
        # 05:30 must fall between the calculated departures at 40 and 10 kn.
        def minutes(t):
            h, m = map(int, t.removesuffix(" AM").split(":"))
            return h*60+m
        assert minutes(dawn)-72 < 330 <= minutes(start), c
    assert len(c["alerts"]) == 2 and all(a[1] for a in c["alerts"]) and c["notices"] == [1,1,0], c
    for offset, _ in PROBES[:2]:
        assert any(clock(back+timedelta(minutes=offset)) in a[2] for a in c["alerts"]), c

async def scenario(ctx, files, now, back, underway, race=False):
    held, release = asyncio.Event(), asyncio.Event()
    armed = False
    served, errors = set(), []
    fresh = now.isoformat()
    data = {"data/spots.json": dict(ports=[PORT], spots=[], boundary=[[32,-117],[32,-120]]),
            "data/grounds.json": GROUNDS, "data/now.json": dict(stations=[], built=fresh, asof=fresh),
            "data/storms.json": dict(storms=[], built=fresh, asof=fresh),
            "data/kelp.json": dict(v=1, z=14, tiles=[]), "data/structure.json": {"items":[]},
            "data/pipes.json": {"pipes":[]}}

    if race:
        stop = dict(GROUNDS["known"][0], lat=33.40)  # 24 nm from port
        data["data/grounds.json"] = {"grounds": [], "known": [stop]}

    async def respond(route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(BASE):
            return await route.abort()
        key = req.url[len(BASE):].split("?", 1)[0]
        if race and key == "data/rock.json" and req.frame == pg.main_frame:
            # This optional layer is missing. Hold its retry during the automatic refresh.
            if armed:
                held.set()
                await asyncio.wait_for(release.wait(), 25)
            return await route.fulfill(status=404, body="")
        if key in data or key in files:
            served.add(key)
        if key in data:
            return await route.fulfill(json=data[key])
        if key not in files:
            return await route.fulfill(status=404, body="")
        headers = {"Content-Security-Policy": CSP} if key == "index.html" else {}
        await route.fulfill(body=files[key], content_type=TYPES[key.rsplit(".", 1)[1]]+"; charset=utf-8",
                            headers=headers)

    await ctx.route("**/*", respond)
    await ctx.route_web_socket("**/*", lambda ws: ws.close())
    await ctx.add_init_script(INIT)
    ctx.set_default_timeout(12000)
    pg = await ctx.new_page()
    await pg.clock.set_fixed_time(now)
    writer = await ctx.new_page()

    async def open_app(page):
        page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
        await page.goto(BASE+"index.html", wait_until="domcontentloaded")
        await page.wait_for_function("""()=>document.body.dataset.ready==='1' && window.sfcT?.D?.built &&
          sfcT.plan.fcKey() && sfcT.S.speed===40 && document.querySelector('#planFish').value==='Yellowtail'""")
        await page.evaluate("""f=>{
          localStorage.setItem('sfc.'+sfcT.plan.fcKey(),JSON.stringify(f));
          sfcT.plan.fix({t:66,chl:.5,cur:{u:.1,v:.1},wx:{'*':{lo:4,hi:8,seas:2,per:12}}});
        }""", forecast(now))

    await open_app(writer)
    await writer.tap("#mapTile")
    await writer.locator("#home").wait_for(state="hidden")
    await writer.locator("#btnRuler").evaluate("e=>e.click()")
    field = writer.locator("#rbSpeed")
    await field.wait_for(state="visible")
    assert await field.input_value() == "40", "Route did not start at 40 kn"
    await pg.bring_to_front()
    await open_app(pg)
    await pg.locator("#tiles [data-go=plan]").evaluate("e=>e.click()")
    await pg.tap("#hpage [data-pt=trip]")
    await pg.select_option("#planRange", "25" if race else "20")
    if not await pg.is_visible("#backTime"):
        await pg.tap("#planBoat > summary")
    if not race:
        await pg.fill("#backTime", back.strftime("%H:%M"))
        await pg.locator("#backTime").blur()

    async def build(selector, fold=False):
        rev = await pg.evaluate("sfcT.plan.stamp()")
        await pg.tap(selector)
        await pg.wait_for_function("r=>sfcT.plan.stamp()>r && !!sfcT.plan.last()", arg=rev, timeout=25000)
        if fold:
            await pg.locator("#planForm").wait_for(state="hidden")

    if underway:
        await build(f'#planDays [data-day="{SAT}"]')  # Today's button builds a preview.
    await build("#planGo", fold=True)
    assert {"data/app.json", "data/spots.json", "data/grounds.json"} <= served, served
    assert not errors, errors
    assert await pg.evaluate("!navigator.onLine && !navigator.serviceWorker?.controller")

    async def snapshot():
        return await pg.evaluate(SNAP, [label for _, label in PROBES])

    original = await snapshot()
    if race:
        card = original["card"]
        assert card["day"] == SAT and card["stops"] == [STOP] and card["entry"] == "", card
        assert card["pace"] == ["up to 25 nm · 40 kn"] and original["share"] == "enabled"
        assert card["notices"][:2] == [1, 1] and card["notices"][2] == 0, card
        assert card["runs"][0].startswith("24.0 nm") and card["labels"][-1] == "Est. return", card
        assert card["times"][-1] == "5:24 PM", card
        armed = True
        try:
            await field.fill("10")
            await field.blur()
            await asyncio.wait_for(held.wait(), 8)
            await pg.wait_for_function("()=>received && sfcT.S.speed===10 && !sfcT.plan.last()")
            await field.fill("3")
            await field.blur()
            await pg.wait_for_function("()=>secondEdit && sfcT.S.speed===3 && !sfcT.plan.last()")
        finally:
            release.set()
        await pg.wait_for_function("rev=>sfcT.plan.stamp()>rev && !!sfcT.plan.last()", arg=original["rev"])
        for click in (False, True):
            if click:
                await pg.locator("#planShare").evaluate("b=>b.click()")
            after = await snapshot()
            assert not errors and after["saved"] == after["speed"] == 3 and after["field"] == "3", (errors, after)
            assert after["card"] == card and after["share"] == "disabled", after
            assert "trip date and return time" in after["hint"] and not after["shares"] and not after["copies"], after
        return
    check_control(original, now, back, underway)
    assert original["shares"] == 0
    button = pg.locator("#planShare")
    await button.evaluate("b=>b.click()")
    review = await snapshot()
    if not review["shares"] and review["rev"] > original["rev"]:
        # A warning redraw can ask for review before sharing.
        check_control(review, now, back, underway)
        assert review["card"] == original["card"]
        await button.evaluate("b=>b.click()")
    await pg.wait_for_function("()=>shares.length===1")
    shared = " ".join((await pg.evaluate("shares[0]")).split())
    assert "Cruising speed 40 kn" in shared and STOP in shared
    assert re.search(r"Return Sun,? Dec 13(?:,| at)? "+re.escape(clock(back))+r" PT", shared)
    assert all((label in shared) == (i < 60) for i, label in PROBES)
    if underway:
        now = pt(13, 0, 30)
        await pg.clock.set_fixed_time(now)
    prior = await snapshot()
    check_control(prior, now, back, underway)
    assert prior["shares"] == 1 and prior["card"] == original["card"], prior
    print("PASS control", back.isoformat(), "before Route edit", flush=True)

    await field.fill("10")
    await field.blur()
    await writer.wait_for_function("()=>sfcT.S.speed===10 && JSON.parse(localStorage.getItem('sfc.state')).speed===10")
    await pg.bring_to_front()
    await pg.wait_for_function("""()=>received && sfcT.S.speed===10 &&
        !document.querySelector('#planOut').innerText.includes('Working it out') &&
        (sfcT.plan.last() || !document.querySelector('#planShare'))""", timeout=25000)
    after = await snapshot()
    if await button.count():
        await button.evaluate("b=>b.click()")  # Native disabled behavior, no forced event.
    final = await snapshot()
    assert not errors and len(ctx.pages) == 2 and all(p.url.startswith(BASE) for p in ctx.pages), errors
    for s in (after, final):
        assert s["now"] == ms(now) and s["received"] and s["speed"] == s["saved"] == 10, s
        diff = {k: (v, s["card"][k]) for k,v in prior["card"].items() if s["card"][k] != v}
        assert not diff and s["share"] == "disabled" and s["shares"] == 1 and not s["copies"], (
            diff, s["share"], final["shares"], final["copies"])

async def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    files = fixtures()
    failures = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update", "--disable-sync",
            "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND", "--proxy-server=http://127.0.0.1:1",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
        try:
            for underway, now, back in [(False, pt(11,12,15), pt(13,5,30)), (True, pt(12,22), pt(13,4)),
                                        (False, pt(11,12,15), pt(12,17,25))]:
                case = "underway_after_midnight" if underway else "next_day_return"
                race = back.day == 12
                if race:
                    case = "second_edit_during_refresh"
                ctx = await browser.new_context(storage_state=storage(now, back), offline=True,
                    service_workers="block", accept_downloads=False, has_touch=True, is_mobile=True,
                    viewport=dict(width=390,height=844), timezone_id="America/Los_Angeles", reduced_motion="reduce")
                try:
                    await asyncio.wait_for(scenario(ctx, files, now, back, underway, race), 95)
                    print("PASS", case)
                except AssertionError as exc:
                    failures.append(case)
                    print("FAIL", case, exc, flush=True)
                finally:
                    await asyncio.wait_for(ctx.close(), 6)
        finally:
            await asyncio.wait_for(browser.close(), 6)
    if failures:
        raise SystemExit("Failed: " + ", ".join(failures))


if __name__ == "__main__":
    asyncio.run(main())
