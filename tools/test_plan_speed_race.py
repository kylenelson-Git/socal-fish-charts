"""Half day must use the latest Route speed in both the rendered and shared plan."""
import asyncio, hashlib, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import async_playwright

WEB = Path(__file__).absolute().parents[1] / "web"
FIX = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
PORT = dict(n="Fixture Harbor", lat=33.0, lon=-118.08, z=[], out=0, tide=None)
INNER, OUTER = "Inner Trial", "Outer Trial"  # 3 and 12 nm north, respectively
GROUNDS = {"grounds": [], "known": [
    {"n": n, "lat": lat, "lon": PORT["lon"], "r": .5, "conf": "confirmed",
     "for": {PORT["n"]: ["Yellowtail"]}} for n, lat in [(INNER, 33.05), (OUTER, 33.20)]]}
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

def fixtures():
    files = {name: (WEB / name).read_bytes() for name in FILES}
    for key, digest in PINS.items():
        name = f"data/{key}.json"
        files[name] = (WEB / name).read_bytes()
        if hashlib.sha256(files[name]).hexdigest().upper() != digest:
            raise RuntimeError(f"Unrecognized pinned fixture: {name}")
    chart = json.loads(files["data/app.json"])
    chart["brk"] = []  # No extra temperature-break candidates.
    data = {"app": chart, "spots": dict(ports=[PORT], spots=[], boundary=[[32, -117], [32, -120]]),
            "now": dict(stations=[], built=FIX.isoformat(), asof=FIX.isoformat()),
            "storms": dict(storms=[], built=FIX.isoformat(), asof=FIX.isoformat()),
            "kelp": dict(v=1, z=14, tiles=[]), "structure": {"items": []}, "pipes": {"pipes": []}}
    files.update({f"data/{k}.json": json.dumps(v).encode() for k, v in data.items()})
    return files

def forecast():
    now = int(FIX.timestamp() * 1000)
    def series(v): return [[now - now % 86400000 + i*3600000, 3600000, v] for i in range(90)]
    return dict(at=now-3600000, updated="2026-12-11T18:00:00+00:00", wind=series(11.112),
                gust=series(14.816), dir=series(270), wave=series(.6), per=series(12), swell=series(.5), swellDir=series(280))

INIT = """(() => {
  window.shares = []; window.speedReceived = false;
  const stub = (k,value) => Object.defineProperty(navigator,k,{value});
  stub('share', async d => shares.push(d.text));
  stub('clipboard', {writeText:async()=>{throw Error('Unexpected clipboard fallback')}});
  stub('geolocation', {watchPosition(){return 1}, clearWatch(){}, getCurrentPosition(){}});
  addEventListener('storage', e => {
    if(e.isTrusted && e.key==='sfc.state' && JSON.parse(e.oldValue||'{}').speed===40 &&
       JSON.parse(e.newValue||'{}').speed===10) window.speedReceived=true;
  });
})()"""

async def scenario(ctx, base, files, initial, race):
    held, release = asyncio.Event(), asyncio.Event()
    errors, armed = [], False
    reader = await ctx.new_page()

    async def serve(route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(base): return await route.abort()
        name = req.url[len(base):].split("?", 1)[0]
        if name == "data/grounds.json":
            if not armed or req.frame != reader.main_frame:
                errors.append("Unexpected grounds request")
                return await route.abort()
            held.set()
            await asyncio.wait_for(release.wait(), 25)
            return await route.fulfill(json=GROUNDS)
        if name in files:
            return await route.fulfill(body=files[name], content_type=TYPES[name.rsplit(".", 1)[1]])
        await route.fulfill(status=404, body="")

    async def open_app(page):
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        await page.goto(base + "index.html", wait_until="domcontentloaded")
        await page.wait_for_function("""n=>document.body.dataset.ready==='1' && window.sfcT?.D?.built &&
            sfcT.S.speed===n && sfcT.plan.fcKey() && document.querySelector('#planFish').value==='Yellowtail'""", arg=initial)
        await page.evaluate("""f=>{
            localStorage.setItem('sfc.'+sfcT.plan.fcKey(),JSON.stringify(f));
            sfcT.plan.fix({t:66,chl:.5,cur:{u:.1,v:.1},wx:{'*':{lo:4,hi:8,seas:2,per:12}}});
        }""", forecast())

    await ctx.route("**/*", serve)
    await ctx.route_web_socket("**/*", lambda ws: ws.close())
    await ctx.add_init_script(INIT)
    ctx.set_default_timeout(12000)
    await reader.clock.set_fixed_time(FIX)
    if race == 'during':
        writer = await ctx.new_page()
        await open_app(writer)
        await writer.tap("#mapTile")
        await writer.locator("#home").wait_for(state="hidden")
        await writer.locator("#btnRuler").evaluate("e=>e.click()")
        field = writer.locator("#rbSpeed")
        await field.wait_for(state="visible")
        assert await field.input_value() == "40"
    await reader.bring_to_front()
    await open_app(reader)
    await reader.locator("#tiles [data-go=plan]").evaluate("e=>e.click()")
    await reader.tap("#hpage [data-pt=trip]")
    stamp = await reader.evaluate("sfcT.plan.stamp()")
    armed = True  # Half day starts calculation without a second tap on Make.
    try:
        if race == 'before':
            pre = await reader.evaluate("""() => {
                const frame=document.createElement('iframe')
                document.body.appendChild(frame)
                const peer=frame.contentWindow.localStorage, state=JSON.parse(peer.getItem('sfc.state'))
                if (state.speed!==40 || sfcT.S.speed!==40) throw Error('bad seed')
                peer.setItem('sfc.state',JSON.stringify({...state,speed:10}))
                const before = [sfcT.S.speed,window.speedReceived]
                document.querySelector('#planTrip [data-trip=half]').click()
                return before
            }""")
            assert pre == [40, False], pre
        else:
            await reader.tap("#planTrip [data-trip=half]")
        await asyncio.wait_for(held.wait(), 12)
        assert "Working it out" in await reader.inner_text("#planOut")
        assert await reader.input_value("#planRange") == str(5 if race == "before" else initial // 2)
        if race == "before":
            await reader.wait_for_function("()=>speedReceived && sfcT.S.speed===10")
        if race == "during":
            await field.fill("10")
            await field.blur()
            await reader.wait_for_function("""()=>speedReceived && sfcT.S.speed===10 &&
                JSON.parse(localStorage.getItem('sfc.state')).speed===10 && document.querySelector('#planSpeed').value==='10'""")
        assert await reader.evaluate("sfcT.plan.stamp()") == stamp and not errors, errors
    finally:
        release.set()

    await reader.wait_for_function("n=>sfcT.plan.stamp()>n && !!sfcT.plan.last()", arg=stamp, timeout=25000)
    speed, limit = (10, 5) if race or initial == 10 else (40, 20)
    expected = [INNER] if limit == 5 else [INNER, OUTER]
    title = await reader.locator("#planOut .planset").inner_text()
    places = await reader.locator("#planOut [data-plan-spot]").all_text_contents()
    stops = await reader.evaluate("sfcT.plan.last().spots.map(s=>[s.n,s.nm,s.known])")
    assert await reader.evaluate("shares.length===0") and await reader.is_enabled("#planShare")
    await reader.tap("#planShare")
    [text] = await reader.evaluate("shares")
    sent = re.findall(r"^Spots: (.+)\.$", text, re.M)
    print(f"{initial} -> {speed} kn: {title}, displayed {places}, modeled {stops}, shared {sent}", flush=True)
    assert not errors and await reader.is_visible("#planOut .planset"), errors
    assert await reader.input_value("#planRange") == str(limit) and await reader.input_value("#planSpeed") == str(speed)
    assert await reader.get_attribute("#planTrip [data-trip=half]", "aria-pressed") == "true"
    assert title == f"up to {limit} nm · {speed} kn" and places == expected
    assert [n for n, _, _ in stops] == expected and all(known and 0 < d <= limit for _, d, known in stops)
    assert sent == [", ".join(expected)] and f"Cruising speed {speed} kn" in text
    assert limit == 20 or OUTER not in text

async def main(base):
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost|\[::1\])(?::\d{1,5})?/", base):
        raise ValueError("Expected a loopback HTTP origin")
    files = fixtures()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=["--disable-background-networking", "--disable-quic",
            "--disable-component-update", "--disable-sync", "--host-resolver-rules=MAP * ~NOTFOUND",
            "--proxy-server=http://127.0.0.1:1", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
        try:
            for kn, race in [(40, False), (10, False), (40, "during"), (40, "before")]:
                state = dict(port=0, screen="day", mode="temps", under="chart", speed=kn,
                             planTrip="half", planRange=kn//2, planFish="Yellowtail", planBay=False, planSmall=False)
                seed = dict(test=1, ver="9.9.9", tipsSeen=1, portSet=1, state=state)
                storage = [{"name":"sfc."+k, "value":json.dumps(v)} for k,v in seed.items()]
                ctx = await browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                    storage_state={"cookies":[], "origins":[{"origin":base[:-1], "localStorage":storage}]},
                    viewport={"width":390,"height":844}, has_touch=True, is_mobile=True,
                    timezone_id="America/Los_Angeles", reduced_motion="reduce")
                try: await asyncio.wait_for(scenario(ctx, base, files, kn, race), 75)
                finally: await asyncio.wait_for(ctx.close(), 6)
        finally: await asyncio.wait_for(browser.close(), 6)
    print("PASS Half day follows the Route speed while loading grounds")

if __name__ == "__main__":
    asyncio.run(main((sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796").rstrip("/") + "/"))
