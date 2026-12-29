"""Drift start, Go To and Track on a tablet. Python Playwright >=1.48 with Chromium.
    python -B tools/run_gate.py --only test_ipad_drift_reopen.py
    python -B tools/test_ipad_drift_reopen.py  # standalone in a disposable physical copy
The gate supplies one loopback URL. Only allowlisted shell files are read from it.
All browser requests are intercepted offline. All data and GPS events are synthetic.
Exit 0 pass, 1 display failure, 2 incomplete setup or isolation.
"""
import asyncio, base64, gzip, json, re, stat, sys
from contextlib import closing
from http.client import HTTPConnection
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:48406/"
FIX = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
AT = [33.6914, -118.2738]
BOAT = [AT[0] - .02, AT[1] - .02]
SIZE = (1180, 820)
SHELL = """index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js drift.js app.js app.css home.css logpage.css
friends.css fish.css woodcut.css vendor/leaflet.css""".split()
FONTS = ["fonts/" + name + "-latin-" + str(weight) + "-normal.woff2"
         for name, weights in (("barlow", [500, 600]), ("oswald", [600, 700])) for weight in weights]
MIME = {"html": "text/html; charset=utf-8", "js": "text/javascript; charset=utf-8",
        "css": "text/css; charset=utf-8", "woff2": "font/woff2"}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "connect-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; "
       "worker-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'")

def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)

def gate_shell(url):
    # run_gate serves web/ on this numeric IPv4 address. No proxy, DNS host or redirect.
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/", url)
    need(match and int(match[1]) <= 65535, "expected http://127.0.0.1:<port>/")
    assets = {}
    for key in SHELL + FONTS:
        with closing(HTTPConnection("127.0.0.1", int(match[1]), timeout=5)) as conn:
            conn.request("GET", "/" + key, headers={"Accept-Encoding": "identity"})
            with conn.getresponse() as response:
                if response.status == 404 and key in FONTS:
                    continue
                need(response.status == 200, f"gate shell {key}: HTTP {response.status}")
                data = response.read()
                need(data, "empty gate asset " + key)
                assets[key] = gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data
    return assets

def shell():
    need(len(sys.argv) <= 2, "expected at most one gate URL")
    if len(sys.argv) == 2:
        return gate_shell(sys.argv[1])
    root = Path(__file__).absolute().parents[1]
    need(not root.as_posix().startswith("//") and ".." not in root.parts, "local app copy required")
    def local(path):
        info = path.lstat()
        need(not stat.S_ISLNK(info.st_mode) and not (getattr(info, "st_file_attributes", 0)
             & stat.FILE_ATTRIBUTE_REPARSE_POINT), "linked asset")
        return info
    for folder in [*reversed(root.parents), root, root/"web", root/"web"/"vendor"]:
        local(folder)
        need(not (folder/".git").exists(), "checkout refused")
    assets = {}
    for key in SHELL + FONTS:
        path = root / "web" / key
        if key in FONTS:
            try:
                local(path.parent)
                local(path)
            except FileNotFoundError:
                continue
        need(stat.S_ISREG(local(path).st_mode), "unexpected asset type")
        data = path.read_bytes()
        assets[key] = gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data
    return assets

def fixtures():
    def packed(tag, v):
        return tag + ":" + base64.b64encode(bytes([v])*195).decode("ascii")
    now, day = FIX.isoformat(), "2026-12-09"
    chart = dict(v=1, built=now, asof=now, days=[day], sdays=[day],
                 grid=dict(lat0=30, lon0=-121, res=.5, nx=15, ny=13),
                 temp=packed("t8", 120), depth=packed("q8", 50), range=[60, 75],
                 stats=dict(fromSharp=day, buoyEnd=now),
                 headline=dict(h1="Test", lede="Test", buoyEnd="Test"),
                 brk=[], iso=[], contFm=[], land=[], rings=[], buoys=[], heads=[])
    # A nonempty, unrelated synthetic polygon makes the area loader deterministic.
    area = dict(name="Test Reserve", rule="Test only.", type="Reserve", noTake=True,
                rings=[[[33.1, -118.8], [33.1, -118.79], [33.11, -118.79], [33.11, -118.8]]])
    # Dash replaces Forecast with the time of the displayed layer.
    grids = [dict(name=name, nx=15, ny=13, lat0=30, lon0=-121, dlat=.5, dlon=.5,
                  nu=packed("i8", 10), nv=packed("i8", 0), du=packed("i8", 10), dv=packed("i8", 0),
                  nowEnd="2026-12-11T20:00Z", nowHours=3, cellsNow=195, cellsDay=195,
                  dayStart="2026-12-10T20:00Z", dayEnd="2026-12-11T20:00Z", dayHours=25)
             for name in ("2 km", "6 km")]
    return {"data/currents.json": dict(v=1, built=now, grids=grids, source="test", uphill=330),
            "data/app.json": chart, "data/mpa.json": {"areas": [area]},
            "data/spots.json": dict(ports=[dict(n="Test Harbor", lat=33.5, lon=-118.5, z=[])],
                                    spots=[], boundary=[[32, -117], [32, -120]]),
            "data/now.json": dict(stations=[], built=now, asof=now),
            "data/storms.json": dict(storms=[], built=now, asof=now)}

INIT = r"""(() => {
  const watches=new Map(), p=window.fixtureTrace={seq:0,fixes:[],requests:0,drags:0,moves:0};
  Object.defineProperty(Navigator.prototype,'geolocation',{get:()=>({
    watchPosition(fn){watches.set(++p.seq,fn);return p.seq},
    clearWatch(id){watches.delete(id)},
    getCurrentPosition(ok,bad){p.requests++; if(bad)bad({code:3})}
  })});
  p.watches=()=>[...watches.keys()];
  p.fix=(id,[latitude,longitude])=>{
    if(p.fixes.length!==id-1 || watches.size!==id || !watches.has(id))throw Error('unexpected GPS session');
    const timestamp=Date.now();
    if(id===2 && timestamp<=p.fixes[0].timestamp)throw Error('Track fix must be newer');
    p.fixes.push({id,timestamp});
    watches.get(id)({timestamp,coords:{latitude,longitude,accuracy:6,speed:5,heading:170}});
    return [latitude, longitude];
  };
  for(const key of ['RTCPeerConnection','webkitRTCPeerConnection','WebTransport','open'])
    Object.defineProperty(window,key,{value:undefined});
  Object.defineProperty(navigator,'sendBeacon',{value:()=>false});
  Object.defineProperty(navigator,'vibrate',{value:()=>false});
  Object.defineProperty(navigator,'wakeLock',{value:{request:async()=>({release:async()=>{}})}});
})();"""

# The app owns subsequent camera moves. No pan, fit, hidden overlays or artificial resize events.
START = """at=>{
  const m=sfcT.map, ll=L.latLng(...at);
  sfcT.drift.set({cur:{u:.25,v:0,from:'radar, test'},wind:{kt:0,dir:270,made:''}});
  m.setView(ll,15,{animate:false});
  m.fire('click',{latlng:ll});
  fixtureTrace.resizes=0;
  const resized=()=>fixtureTrace.resizes++;
  m.on('resize',resized);
  window.addEventListener('resize',resized);
  m.on('dragstart',()=>fixtureTrace.drags++);
  m.on('moveend zoomend resize',()=>fixtureTrace.moves++);
}"""

SNAP = """opened=>{
  const m=sfcT.map, d=sfcT.drift.D, f=fixtureTrace, q=s=>document.querySelector(s);
  const visible=e=>!!e && e.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
    e.getBoundingClientRect().width>0 && e.getBoundingClientRect().height>0;
  const rect=s=>visible(q(s)) && q(s).getBoundingClientRect();
  const map=rect('#map'), stop=rect('#recPill'), course=JSON.parse(localStorage.getItem('sfc.navTo'));
  const near=(a,b)=>Math.abs(a-b)<.000002, out={}, counts={boat:0,target:0};
  const covers='#recPill,#navbar,#navFull,#ndAct,#readout,#driftBack,#navBack,#views,#low,#tools button,#brandHome,#stamp,#mapAt,#btnFc,#fcNow,#fcRow,#lowLeft .wb,#sheet,#wxBar,#toast';
  const controls=[...document.querySelectorAll(covers)].filter(visible);
  m.eachLayer(l=>{
    const el=l.getElement?.(), boat=el?.classList?.contains('boat');
    if(!boat && !(l.options?.color==='#ff00c8' && l.options.radius===12 && l.getLatLng))return;
    const key=boat?'boat':'target', ll=l.getLatLng(), p=m.latLngToContainerPoint(ll);
    const x=map.left+p.x,y=map.top+p.y, hit=document.elementFromPoint(x,y), why=[];
    const ink=boat ? el?.querySelector(el.classList.contains('moving')?'.arrow':'.dot') : el;
    counts[key]++;
    if(!(x>=Math.max(0,map.left) && x<Math.min(innerWidth,map.right) &&
         y>=Math.max(0,map.top) && y<Math.min(innerHeight,map.bottom)))why.push('off map');
    else if(!hit || !m.getContainer().contains(hit))why.push('covered by '+(hit?.closest('[id]')?.id||'overlay'));
    if(!visible(ink))why.push('not drawn');
    else {
      const b=ink.getBoundingClientRect(), a=el.getBoundingClientRect();
      if(Math.abs((a.left+a.right)/2-x)>2 || Math.abs((a.top+a.bottom)/2-y)>2)why.push('marker misplaced');
      if(b.left<Math.max(0,map.left)-1 || b.right>Math.min(innerWidth,map.right)+1 ||
         b.top<Math.max(0,map.top)-1 || b.bottom>Math.min(innerHeight,map.bottom)+1)why.push('clipped');
      for(const e of controls){
        const r=e.getBoundingClientRect();
        if(Math.min(b.right,r.right)-Math.max(b.left,r.left)>1 && Math.min(b.bottom,r.bottom)-Math.max(b.top,r.top)>1)
          why.push(e.id==='recPill'?'overlaps Stop':'overlaps '+(e.id||'control'));
      }
    }
    out[key]={x,y,ll:[ll.lat,ll.lng],why};
  });
  const t=d?.plan?.from, word=rect('#recPill b'), size=m.getSize();
  const inside=r=>!!r && r.left>=-1 && r.top>=-1 && r.right<=innerWidth+1 && r.bottom<=innerHeight+1;
  const onTop=(id,r=rect(id))=>inside(r) && q(id).contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
  const forecast=opened ? visible(q('#dpN')) && q('#dpN').innerText.toLowerCase().includes('likely drift') &&
      q('#dpF')?.textContent.includes('Wind calm (forecast)') :
      inside(rect('#mapAt')) && q('#mapAt b')?.innerText.trim().toLowerCase()==='currents 24 h average' &&
      onTop('#mapAt',rect('#mapAt b'));
  return {out,course,counts,viewport:[innerWidth,innerHeight],size:[size.x,size.y],moves:f.moves,resizes:f.resizes,
    busy:!!(m._animatingZoom||m._panAnim?._inProgress||document.fonts.status!=='loaded'),
    gps:[f.fixes,f.watches(),f.requests,f.drags],looking:!!(t && d.mode==='plan' && d.going &&
      course?.name==='Drift start' && near(t.lat,course.lat) && near(t.lon,course.lon)),
    stopBox:stop && [stop.left,stop.top,stop.right,stop.bottom],
    ui:{forecast:!!forecast, tracking:!!(inside(stop) && word && /stop/i.test(q('#recPill b').innerText) &&
      onTop('#recPill',word) && document.body.classList.contains('tracking') && q('#btnTrack').classList.contains('rec')),
      guidance:!!(!course?.hid && inside(rect('#navDash')) && inside(rect('#navbar')) &&
         q('#navName')?.textContent.trim()==='Drift start' && onTop('#navEnd')),
      drift:!!(opened ? rect('#readout.dp') && !rect('#driftBack') : !rect('#readout') && onTop('#driftBack'))}};
}"""

# Aim at the actual Stop text before delivering the fix. Keep the original
# projection as a witness, since the app may reframe synchronously in onFix.
UNDER_STOP = """()=>{
  const m=sfcT.map, b=m.getContainer().getBoundingClientRect();
  const stop=document.querySelector('#recPill'), word=stop.querySelector('b').getBoundingClientRect();
  const p=m.containerPointToLatLng([word.x+word.width/2-b.left,word.y+word.height/2-b.top]);
  const pt=m.latLngToContainerPoint(p), x=b.left+pt.x, y=b.top+pt.y;
  if(!(pt.x>12 && pt.x<m.getSize().x-12 && pt.y>12 && pt.y<m.getSize().y-12 &&
       stop.contains(document.elementFromPoint(x,y)))) throw Error('no clear Stop witness');
  const resizes=fixtureTrace.resizes, moves=fixtureTrace.moves;
  const ll=fixtureTrace.fix(2,[p.lat,p.lng]);
  return {x,y,ll,resizes,moves};
}"""

async def exercise(ctx, assets, dest, reopen, newer):
    data, errors, served = fixtures(), [], set()
    label = f"{dest[0]}x{dest[1]}-" + ("reopen" if reopen else "direct") + ("-track" if newer else "")
    async def route(r):
        if not r.request.url.startswith(BASE) or r.request.method != "GET":
            errors.append("unexpected request")
            return await r.abort()
        key = urlsplit(r.request.url).path[1:]
        if key in data:
            served.add(key)
            return await r.fulfill(json=data[key])
        if key not in assets:
            return await r.fulfill(status=404, body="")
        headers = {"Content-Security-Policy": CSP} if key == "index.html" else {}
        await r.fulfill(body=assets[key], content_type=MIME[key.rsplit(".",1)[1]], headers=headers)

    async def socket(ws):
        errors.append("websocket")
        await ws.close()

    await ctx.route("**/*", route)
    await ctx.route_web_socket("**/*", socket)
    await ctx.add_init_script(script=INIT)
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(type(e).__name__))
    pg.set_default_timeout(6500)
    await pg.clock.install(time=FIX)
    await pg.goto(BASE+"index.html#map", wait_until="domcontentloaded", timeout=18000)
    await pg.wait_for_function("""built=>document.body.dataset.ready==='1' &&
       document.body.dataset.sec==='map' && window.sfcT?.D?.built===built &&
       sfcT.drift?.api() && sfcT.mpaAtT(33.105,-118.795)?.name==='Test Reserve'""",
       arg=FIX.isoformat(), timeout=20000)
    need(await pg.evaluate("!navigator.onLine && !navigator.serviceWorker?.controller"),
         "offline isolation not established")
    await pg.wait_for_function("()=>!document.querySelector('#curBox').hidden", timeout=10000)
    await pg.evaluate("document.fonts.ready.then(()=>true)")
    await pg.wait_for_timeout(900)
    await pg.evaluate(START, AT)

    async def tap(selector):
        await pg.locator(selector).tap()
        await pg.wait_for_timeout(350)

    await pg.wait_for_timeout(400)
    await tap("#driftIt")
    await pg.locator('#readout.dp [data-dp="go-start"]').wait_for()
    await pg.wait_for_timeout(3100)
    await tap('#readout.dp [data-dp="go-start"]')
    await pg.wait_for_function("()=>fixtureTrace.watches().length===1 && !!sfcT.drift.D?.going")
    await pg.evaluate("a=>fixtureTrace.fix(1,a)", BOAT)
    await pg.locator("#map .boat").wait_for()
    await pg.wait_for_timeout(800)
    await tap("#btnLayers")
    await pg.locator("#optPanel").wait_for()
    await tap("#btnTrack")
    await pg.locator("#recPill b").wait_for()
    await pg.wait_for_function("()=>document.querySelector('#toast').hidden",timeout=10000)
    need({"data/app.json","data/spots.json","data/mpa.json","data/currents.json"} <= served, "missing synthetic fixtures")
    failed, boat = [], BOAT
    original = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.navTo'))")

    async def check(stage, size=SIZE):
        await pg.wait_for_timeout(850)
        a = await pg.evaluate(SNAP, stage=="open")
        for _ in range(8):
            await pg.wait_for_timeout(250)
            s = await pg.evaluate(SNAP, stage=="open")
            if a == s and not s["busy"] and s["viewport"] == s["size"] == list(size):
                break
            a = s
        else:
            raise RuntimeError("unstable viewport or map")
        need(not errors and len(ctx.pages)==1 and pg.url.startswith(BASE), 'page or isolation error')
        fixes, watches, requests, drags = s["gps"]
        need([v["id"] for v in fixes] == ([1] if boat == BOAT else [1,2]) and
             watches == [1,2] and requests == drags == 0, "unexpected GPS delivery or drag")
        need(s["looking"], "wrong Drift start")
        if all(s["ui"].values()):
            print("PASS", label, stage, "forecast_stop_guidance_drift", flush=True)
        for key, ok in s["ui"].items():
            if not ok:
                failed.append((stage,key))
                print("FAIL", label, stage, key, flush=True)
        need(s["counts"] == {"boat":1,"target":1}, "cannot identify both markers")
        t = s["course"]
        need(t == original, "course changed")
        for name, expected in (("boat",boat),("target",[t["lat"],t["lon"]])):
            mark = s["out"][name]
            need(max(abs(x-y) for x,y in zip(mark["ll"],expected))<2e-6, "wrong "+name)
            if mark["why"]: failed.append((stage,name))
            print("FAIL" if mark["why"] else "PASS",label,stage,name,mark["x"],mark["y"],*mark["why"],flush=True)

        return s

    initial = await check("initial")
    if reopen:
        await tap("#driftBack")
        await check("open")
        await tap('#readout.dp [data-dp="x"]')
        await pg.locator("#readout").wait_for(state="hidden")
    await check("closed" if reopen else "before")
    if dest == SIZE:
        # Direct Track update. No card, viewport, map or navigation changes by the test.
        witness = await pg.evaluate(UNDER_STOP)
        boat = witness["ll"]
        need(boat != BOAT, "positions must differ")
        after = await check("under-stop")
        need(after["resizes"] == witness["resizes"], "unexpected resize during Track fix")
        x, y = witness["x"], witness["y"]
        print(label, "Stop", after["stopBox"], "initial projection", [x,y], flush=True)
        if after["stopBox"]:
            l, top, r, bottom = after["stopBox"]
            need(l < x < r and top < y < bottom, "Stop moved away from the test point")
        moved = after["moves"] > witness["moves"]
        print("PASS" if moved else "FAIL", label, "track_only_reframe_without_resize", flush=True)
        return bool(failed) or not moved
    if newer:
        # Update only Track. Resizing alone would shift y=82 to y=30 inside Stop.
        boat = await pg.evaluate("""()=>{
            const p=sfcT.map.containerPointToLatLng([1024,82]);
            return fixtureTrace.fix(2,[p.lat,p.lng]);
        }""")
        need(boat != BOAT, "positions must differ")
        before = await check("track")
        b = before["out"]["boat"]
        need(abs(b["x"]-1024)<=1 and abs(b["y"]-82)<=1, "Track pre-resize geometry changed")
    await pg.set_viewport_size(dict(width=dest[0],height=dest[1]))
    after = await check("resized",dest)
    need(after["gps"] == (before if newer else initial)["gps"], "unexpected GPS or gesture during resize")
    if newer and after["stopBox"]:
        l, top, r, bottom = after["stopBox"]
        print(label, "Stop", after["stopBox"], "unadjusted boat", [1024,30], flush=True)
        need(l<1024<r and top<30<bottom, "Stop no longer covers the unadjusted point")
    return bool(failed)

async def main(assets):
    seed = dict(test=1, portSet=1, ver="9.9.9", tipsSeen=1, lastBackup=int(FIX.timestamp()*1000),
                state=dict(port=0, mode="temps", speed=20, navDash=True, screen="day", cur="day"))
    storage = {"cookies": [], "origins": [{"origin": BASE.rstrip("/"), "localStorage": [
        dict(name="sfc."+k, value=json.dumps(v)) for k, v in seed.items()]}]}
    status = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(timeout=15000, args=[
            "--disable-background-networking", "--disable-component-update", "--disable-sync",
            "--disable-quic", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
        try:
            for size, newer in (((820, 1180), False), ((1180, 716), False), ((1180, 716), True), (SIZE, True)):
                for reopened in ((False,) if size == SIZE else (False, True)):
                    ctx = await browser.new_context(storage_state=storage, offline=True, service_workers="block",
                        viewport=dict(width=SIZE[0], height=SIZE[1]), device_scale_factor=1,
                        accept_downloads=False, is_mobile=True, has_touch=True,
                        reduced_motion="reduce", timezone_id="America/Los_Angeles")
                    try:
                        failed = await asyncio.wait_for(exercise(ctx, assets, size, reopened, newer), 60)
                        status = max(status, int(failed))
                    except Exception as error:
                        print("INCOMPLETE", size, reopened, newer, type(error).__name__,
                              str(error)[:160] if isinstance(error, RuntimeError) else "check UI prerequisites")
                        status = 2
                    finally:
                        await ctx.close()
        finally:
            await browser.close()
    return status

if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main(shell())))
    except Exception as error:
        print("INCOMPLETE", type(error).__name__,
              str(error)[:160] if isinstance(error, RuntimeError) else "check shell and Chromium")
        raise SystemExit(2)
