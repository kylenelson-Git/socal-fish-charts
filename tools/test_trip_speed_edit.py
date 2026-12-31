"""One phone, Pacific overnight. Keep the original trip and warning window on a speed edit.
Run with the local December 11 fixtures and Playwright. No external requests.
The synthetic harbor and advisory probes match the independent Route test on 4662e1fe.
"""
import asyncio
import hashlib
import json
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
         "fish.js depth.js relief.js vendor/leaflet.js vendor/leaflet.css "
         "app.css home.css logpage.css friends.css fish.css woodcut.css").split()
TYPES = {"html":"text/html", "css":"text/css", "js":"text/javascript", "json":"application/json"}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
       "worker-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'")

def fixtures():
    files = {k: (WEB / k).read_bytes() for k in FILES}
    if (WEB / "drift.js").exists():
        files["drift.js"] = (WEB / "drift.js").read_bytes()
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
EARLY = [(30, "Trial midnight"), (240, "Trial morning"), (600, "Trial noon"), (900, "Trial afternoon")]

def storage(now, back, probes=PROBES):
    items = []
    for offset, label in probes:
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
  window.shares=[]; window.copies=[];
  stub('share',async d=>{shares.push(d.text)});
  stub('clipboard',{writeText:async t=>{copies.push(t)}});
  stub('geolocation',{watchPosition:()=>1,clearWatch(){},getCurrentPosition(){}});
  stub('sendBeacon',()=>false); window.open=()=>null;
  for(const k of ['RTCPeerConnection','webkitRTCPeerConnection','WebTransport'])
    Object.defineProperty(window,k,{value:undefined});
})()"""

# Compare the committed trip and actual alert membership. Freshness labels can age.
SNAP = r"""labels=>{
  const $=s=>document.querySelector(s), p=sfcT.plan.last(), b=$('#planShare'), on=$('#planDays .on');
  const shown=e=>e && e.getClientRects().length && e.checkVisibility({visibilityProperty:true,opacityProperty:true});
  const rows=s=>[...$('#planOut').querySelectorAll(s)].filter(shown).map(e=>e.innerText.replace(/\s+/g,' ').trim());
  const notes=rows('.planverdict');
  return {now:Date.now(),rev:sfcT.plan.stamp(),speed:sfcT.S.speed,field:$('#planSpeed').value,
    saved:JSON.parse(localStorage.getItem('sfc.state')).speed,shares:shares.length,copies:copies.length,
    hint:rows('#planShareHint').join(' '), share:!shown(b)?'missing':b.disabled?'disabled':'enabled',
    card:{day:on?.dataset.day||on?.querySelector('input')?.value||'',entry:$('#backTime').value,
      manual:!sfcT.S.planTrip && !$('#planTrip [aria-pressed=true]'),range:$('#planRange').value,
      title:rows('.planfrom'),pace:rows('.planset'),times:rows('.tripTimes b'),labels:rows('.tripTimes span'),
      stops:rows('[data-plan-spot]'),runs:rows('.planplace .fine'),
      model:p && [p.departure,p.pick,p.spots.map(s=>[s.n,s.nm,s.known])],
      alerts:p?.advs.map(a=>[a.event,a.covers,a.when,a.where])||[],
      notices:labels.map(l=>notes.filter(t=>t.includes(l)).length)}};
}"""

async def scenario(ctx, files, case, now):
    future = case in ("tomorrow", "before")
    race = future or case in ("cross", "expired", "normal", "overlap", "small")
    held, release, answered = asyncio.Event(), asyncio.Event(), asyncio.Event()
    armed = False
    served, errors = set(), []
    fresh = now.isoformat()
    data = {"data/spots.json": dict(ports=[PORT], spots=[], boundary=[[32,-117],[32,-120]]),
            "data/grounds.json": GROUNDS, "data/now.json": dict(stations=[], built=fresh, asof=fresh),
            "data/storms.json": dict(storms=[], built=fresh, asof=fresh),
            "data/kelp.json": dict(v=1, z=14, tiles=[]), "data/structure.json": {"items":[]},
            "data/pipes.json": {"pipes":[]}}
    if case in ("overnight", "overlap", "small"):
        data["data/grounds.json"] = dict(GROUNDS, known=[dict(GROUNDS["known"][0], lat=33.30)])
    if future:
        # A 24 nm stop makes a pre-dawn suggested start distinguishable from midnight.
        data["data/grounds.json"] = dict(GROUNDS, known=[dict(GROUNDS["known"][0], lat=33.40)])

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
            await route.fulfill(status=404, body="")
            if armed and held.is_set():
                answered.set()
            return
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
    async def open_app(page):
        page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
        await page.goto(BASE+"index.html", wait_until="domcontentloaded")
        await page.wait_for_function("""()=>document.body.dataset.ready==='1' && window.sfcT?.D?.built &&
          sfcT.plan.fcKey() && sfcT.S.speed===40 && document.querySelector('#planFish').value==='Yellowtail'""")
        await page.evaluate("""f=>{
          localStorage.setItem('sfc.'+sfcT.plan.fcKey(),JSON.stringify(f));
          sfcT.plan.fix({t:66,chl:.5,cur:{u:.1,v:.1},wx:{'*':{lo:4,hi:8,seas:2,per:12}}});
        }""", forecast(now))

    await open_app(pg)
    await pg.locator("#tiles [data-go=plan]").evaluate("e=>e.click()")
    await pg.tap("#hpage [data-pt=trip]")
    await pg.select_option("#planRange", "25" if future else "20")
    if not await pg.is_visible("#backTime"):
        await pg.tap("#planBoat > summary")
    if not future:
        await pg.fill("#backTime", "23:00" if case == "sunset" else "04:00")
        await pg.locator("#backTime").blur()
    await pg.tap(f'#planDays [data-day="{SAT}"]')
    await pg.wait_for_function("()=>!!sfcT.plan.last()")
    assert {"data/app.json", "data/spots.json", "data/grounds.json"} <= served
    assert await pg.evaluate("!navigator.onLine && !navigator.serviceWorker?.controller")

    async def snapshot():
        return await pg.evaluate(SNAP, [label for _, label in (EARLY if future else PROBES)])

    original = await snapshot()
    card = original["card"]
    assert original["share"] == "enabled" and card["day"] == SAT and card["stops"] == [STOP], original
    if case in ("overnight", "overlap", "small", "sunset"):
        async def edit(selector, value):
            stamp = await pg.evaluate("sfcT.plan.stamp()")
            await pg.fill(selector, value)
            await pg.locator(selector).blur()
            await pg.wait_for_function("r=>sfcT.plan.stamp()>r && !!sfcT.plan.last()", arg=stamp)
            return (await snapshot())["card"]

        if case == "sunset":
            for time, shown, expected in (("23:00", "11:00 PM", True), ("21:00", "Sun 9:00 PM", True),
                                          ("12:00", "Sun 12:00 PM", False)):
                if time != "23:00":
                    card = await edit("#backTime", time)
                note = await pg.locator("#planOut .plandark:visible").all_inner_texts()
                assert card["times"][-1] == shown and ("after sunset" in " ".join(note)) == expected, (card, note)
        else:
            # Moving departure earlier than 4 AM must not remove Sunday from the alert window.
            assert card["times"][-1] == "Sun 4:00 AM" and card["notices"] == [1,1,0], card
            if case in ("overlap", "small"):
                # A regular rebuild is waiting for a missing layer when the speed changes.
                armed = True
                try:
                    await pg.tap("#planSmall" if case == "small" else "#planGo")
                    await asyncio.wait_for(held.wait(), 8)
                    stamp = await pg.evaluate("sfcT.plan.stamp()")
                    await pg.fill("#planSpeed", "6")
                    await pg.locator("#planSpeed").blur()
                    await pg.wait_for_function("()=>sfcT.S.speed===6")
                finally:
                    release.set()
                await pg.wait_for_function("r=>sfcT.plan.stamp()>r && !!sfcT.plan.last()", arg=stamp)
                changed = (await snapshot())["card"]
            else:
                changed = await edit("#planSpeed", "6")
            assert changed["times"][0].startswith("3:") and changed["times"][-1] == "Sun 4:00 AM", changed
            assert changed["notices"] == [1,1,0] and all(a[1] for a in changed["alerts"]), changed
            stamp = await pg.evaluate("sfcT.plan.stamp()")
            await pg.locator("#planGo").evaluate("b=>b.click()")
            await pg.wait_for_function("r=>sfcT.plan.stamp()>r && !!sfcT.plan.last()", arg=stamp)
            rebuilt = (await snapshot())["card"]
            assert rebuilt["times"][-1] == "Sun 4:00 AM" and rebuilt["notices"] == [1,1,0], rebuilt
            await pg.locator("#planShare").evaluate("b=>b.click()")
            await pg.wait_for_function("()=>shares.length===1")
            body = await pg.evaluate("shares[0]")
            assert [int(label in body) for _, label in PROBES] == [1,1,0], body
            await pg.locator("#planChange").evaluate("b=>b.click()")
            revised = await edit("#backTime", "04:30")
            assert revised["times"][-1] == "4:30 AM", revised
        assert not errors, errors
        return
    if future:
        assert not card["entry"] and "Calc. start" in card["labels"], card
        await pg.clock.set_fixed_time(pt(11, 23, 59).replace(second=50))
    else:
        assert card["times"][0] == "10:00 PM" and card["times"][-1] == "Sun 4:00 AM", card
        assert card["notices"] == [1,1,0] and len(card["alerts"]) == 2 and all(a[1] for a in card["alerts"]), card
        await pg.clock.set_fixed_time(pt(12,23,59) if race else pt(13,0,30))
    speed = 10 if future else {"slower":39, "faster":41}.get(case,22)
    armed = True
    try:
        if case in ("slower","faster"):
            await pg.tap("#"+case)
        elif case == "slider":
            await pg.fill("#cruiseRange","22")
        else:
            if case == "settings":
                await pg.evaluate("sfcT.home.go('settings')")
            field = pg.locator("#setKn" if case=="settings" else "#planSpeed")
            await field.fill(str(speed))
            await field.blur()
            if case == "settings":
                await pg.tap("#setClose")
                await pg.wait_for_selector("#setCard",state="hidden")
                if not await pg.is_visible("#planOut"):
                    await pg.evaluate("sfcT.home.go('plan')")
                    await pg.tap("#hpage [data-pt=trip]")
        if race:
            await asyncio.wait_for(held.wait(), 8)
            if future:
                finish = pt(12, 0).replace(second=10) if case == "tomorrow" else pt(11, 23, 59).replace(second=55)
                await pg.clock.set_fixed_time(finish)
            elif case != "normal":
                await pg.clock.set_fixed_time(pt(13,4) if case == "expired" else pt(13,0,30))
    finally:
        release.set()
    await pg.wait_for_function("v=>sfcT.S.speed===v && !document.querySelector('#planOut').innerText.includes('Working it out')",arg=speed)
    if race:
        await asyncio.wait_for(answered.wait(), 8)
    if future or case == "normal":
        await pg.wait_for_function("r=>sfcT.plan.stamp()>r && !document.querySelector('#planShare')?.disabled", arg=original["rev"])
    else:
        await pg.wait_for_function("()=>document.querySelector('#planDays [data-day]')?.dataset.day==='2026-12-13'")
    after = await snapshot()
    assert len(ctx.pages)==1 and not errors, errors
    assert after["speed"] == after["saved"] == speed and after["field"] == str(speed), after
    c = after["card"]
    if future:
        await pg.locator("#planShare").evaluate("b=>b.click()")
        await pg.wait_for_function("()=>shares.length===1")
        body = await pg.evaluate("shares[0]")
        shared = [int(label in body) for _, label in EARLY]
        expected = [int(case == "tomorrow"), 1, 1, 1]
        assert c["day"] == SAT and c["pace"] == ["up to 25 nm · 10 kn"], c
        assert c["notices"] == shared == expected, (c["labels"], c["times"], c["notices"], shared)
        assert ("Plan start" if case == "tomorrow" else "Calc. start") in c["labels"], c
        if case == "tomorrow":
            assert c["times"][0] == "12:00 AM", c["times"]
        return
    if case == "expired":
        assert c["day"] != SAT and not c["times"] and after["share"] != "enabled", after
        return
    if case == "normal":
        assert c["pace"] == ["up to 20 nm · 22 kn"] and after["share"] == "enabled", after
        assert c["day"] == SAT and c["times"][-1] == "Sun 4:00 AM" and c["notices"] == [1,1,0], c
        return
    for field in ("day","entry","title","pace","times","stops","notices","alerts"):
        assert c[field] == card[field], (field,card[field],c[field],after["hint"])
    assert after["share"] == "disabled" and after["hint"], after
    if case == "number":
        # Let the first advisory start, forcing the old card to repaint at its own pace.
        await pg.clock.set_fixed_time(pt(13,3,31))
        await pg.evaluate("window.dispatchEvent(new Event('offline'))")
        await pg.wait_for_function("r=>sfcT.plan.stamp()>r", arg=after["rev"])
        redraw = await snapshot()
        assert redraw["share"] == "disabled" and redraw["card"]["pace"] == card["pace"], redraw
        assert "18 min" in card["runs"][0] and redraw["card"]["runs"] == card["runs"], (card["runs"], redraw["card"]["runs"])
    await pg.locator("#planShare").evaluate("b=>b.click()")
    assert not await pg.evaluate("shares.length || copies.length")
    assert not errors, errors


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
            for case in ("tomorrow", "before", "number", "cross", "normal", "expired", "slider", "slower", "faster", "settings",
                         "overnight", "overlap", "small", "sunset"):
                future = case in ("tomorrow", "before")
                now = pt(11,22) if future or case in ("overnight", "overlap", "small") else pt(12,22)
                seed = storage(now, pt(12,0), EARLY) if future else storage(now, pt(13,4))
                ctx = await browser.new_context(storage_state=seed, offline=True,
                    service_workers="block", accept_downloads=False, has_touch=True, is_mobile=True,
                    viewport=dict(width=390,height=844), timezone_id="America/Los_Angeles", reduced_motion="reduce")
                try:
                    await asyncio.wait_for(scenario(ctx, files, case, now), 95)
                    print("PASS", case)
                except (AssertionError, asyncio.TimeoutError) as exc:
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
