"""Run python -B -X utf8 tools/test_drift_parts.py with Playwright >=1.48 and Chromium.
Single synthetic renderer, no application bootstrap, external fixtures or server.
0 pass, 1 assertion failures, 2 incomplete setup or unobserved required stages.
"""
import base64
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

NOW = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
KN, FT, DEG = .514444, 3.28084, 111195
POINTS = "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()
HERE = Path(__file__).absolute().parent


def shell(web):
    css = "\n".join((web / f).read_text(encoding="utf-8-sig") for f in
                    ("vendor/leaflet.css", "app.css", "home.css", "woodcut.css"))
    for weight in (500, 600):
        name = f"fonts/barlow-latin-{weight}-normal.woff2"
        css = css.replace(name, "data:font/woff2;base64," +
                          base64.b64encode((web / name).read_bytes()).decode())
    return """<!doctype html><html class="day" data-sd="day"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; connect-src 'none';
 script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; worker-src 'none'">
<style>""" + css + """</style></head><body class="spot-open" data-sec="map" data-ready="1">
<div id="map"></div><article id="readout" hidden></article>
<button id="driftBack" hidden><i></i><b></b></button></body></html>"""


HOST = r"""async compass => {
  await Promise.all([500,600].map(w=>document.fonts.load(w+' 14px Barlow')));
  const map=L.map('map',{zoomControl:false,attributionControl:false,zoomAnimation:false,
    fadeAnimation:false,markerZoomAnimation:false}).setView([0,0],15);
  const watches=new Map(), no=()=>false, none=()=>null;
  let serial=0, saved=null, owner=null, input={};
  const gps={watchPosition(ok){watches.set(++serial,ok);return serial},
    clearWatch(k){watches.delete(k)},getCurrentPosition(ok,bad){bad?.({code:3})}};
  Object.defineProperty(navigator,'geolocation',{value:gps});
  Object.defineProperty(navigator,'wakeLock',{value:{request:async()=>({release:none})}});
  const east=p=>111195*(p.lng??p.lon);
  const reserve={name:'Trial patch',rule:'No take.',noTake:true,
    rings:[[[-.001,-.001],[-.001,.001],[.001,.001],[.001,-.001],[-.001,-.001]]]};
  const api=SFCDrift.attach({map,COMPASS:compass,esc:String,owner:()=>owner,kept:()=>saved,
    keepOwner:v=>{owner=v;return true},keep:v=>{saved=structuredClone(v);return true},
    keepMin:none,clear:none,aside:none,toastUndo:msg=>{window.endMessage=msg},held:no,busy:no,covered:no,boat:none,boatDone:none,
    seen:none,boatFix:none,boatTrouble:none,fixTime:p=>p.timestamp,wakeOn:none,wakeOff:none,
    season:none,harbor:no,border:none,groundfish:no,geas:[],gea:no,depthDoubt:no,
    areas:()=>input.reserve?[reserve]:[],land:p=>input.cut && east(p)>76,
    depth:p=>({ft:input.cut && east(p)>76 ? 0 : 95+east(p)*.01}),rock:()=>false,
    wind:()=>input.wind,current:()=>input.flow});
  window.trial={map,api,count:()=>watches.size,
    supply:x=>{input=x},invalidate:(source,field)=>{input[source][field]=null},start:()=>api.plan(L.latLng(0,0),30),
    fix:([lat,lon])=>{for(const ok of watches.values())ok({timestamp:Date.now(),
      coords:{latitude:lat,longitude:lon,accuracy:6,speed:.6*.514444,heading:112}})}};
}"""

READ = r"""() => {
  const $=q=>document.querySelector(q), card=$('#readout.dp'), d=trial.api.state();
  const visible=e=>!!e && e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})
                        && e.getClientRects().length>0;
  const text=e=>visible(e)?e.innerText.replace(/\s+/g,' ').trim():'';
  // Look before scrolling. Detect text behind the sticky actions as well as clipping.
  const clear=e=>{
    if(!visible(e))return false;
    const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT), c=card.getBoundingClientRect();
    let count=0;
    for(let n; (n=w.nextNode());){
      if(!visible(n.parentElement))continue;
      for(const word of n.data.matchAll(/\S+/g)){
        const r=document.createRange();r.setStart(n,word.index);r.setEnd(n,word.index+word[0].length);
        const b=r.getBoundingClientRect();
        if(!b.width||!b.height||b.top<Math.max(c.top,0)-1||b.bottom>Math.min(c.bottom,innerHeight)+1||
            b.left<Math.max(c.left,0)-1||b.right>Math.min(c.right,innerWidth)+1||
            !n.parentElement.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)))return false;
        count++;
      }
    }
    return count>0;
  };
  if(!visible(card)||!d)throw Error('Drift card unavailable');
  const parts=[...card.querySelectorAll('.dpParts .dpPart')].filter(visible);
  const paths=[];
  trial.map.eachLayer(l=>{
    const e=l.getElement?.();
    if(!e?.closest('.leaflet-drift-pane') || e.tagName!=='path' ||
       e.getAttribute('stroke-dasharray')!=='10 7' || !visible(e))return;
    const pts=l.getLatLngs(), n=e.getTotalLength(), a=e.getPointAtLength(0), b=e.getPointAtLength(n);
    paths.push({start:pts[0],end:pts.at(-1),px:n,dx:b.x-a.x,dy:b.y-a.y});
  });
  return {mode:d.mode, min:d.min, air:d.air, origin:d.plan?.from, count:trial.count(),
    selected:$('#dpSeg [aria-pressed=true]')?.dataset.dp, nums:text($('#dpN')),
    warn:text($('#dpW')), stop:text($('#dpR')), say:text($('#dpS')), all:text(card),
    unobscured:['#dpW','#dpR','#dpS'].map(q=>clear($(q))),
    parts:parts.map(text), partsClear:parts.every(clear), paths,
    tags:[...document.querySelectorAll('.dtag')].filter(visible).map(text),
    actions:[...card.querySelectorAll('button[data-dp]')].filter(b=>visible(b)&&!b.disabled)
      .map(b=>b.dataset.dp)};
}"""


def rounded_ft(x):
    step = 50 if x < 950 else 100
    return max(50, step*math.floor(x/step+.5))


def polar(e, n):
    return POINTS[math.floor((math.degrees(math.atan2(e, n)) % 360)/22.5+.5) % 16]


def check_page(page, errors):
    failures = []
    case = "setup"

    def check(ok, message):
        if not ok:
            failures.append((case,message))
            print("FAIL", case, message, flush=True)

    def read(label):
        nonlocal case
        case = label
        s = page.evaluate(READ)
        if errors:
            raise RuntimeError(str(errors))
        print(label, json.dumps(s, ensure_ascii=True), flush=True)
        return s

    def press(k):
        b = page.locator(f'#readout [data-dp="{k}"]')
        if not b.is_visible() or not b.is_enabled():
            raise RuntimeError("Cannot exercise "+k)
        b.evaluate("e=>e.scrollIntoView({block:'nearest'})")
        r = b.bounding_box()
        xy = [r["x"]+r["width"]/2,r["y"]+r["height"]/2]
        if not b.evaluate("(e,p)=>e.contains(document.elementFromPoint(...p))", xy):
            raise RuntimeError("Control covered: "+k)
        page.touchscreen.tap(*xy)
        page.clock.run_for(300)

    def supply(wind=10, east=.25, direction=0, cut=False, reserve=False):
        x = dict(wind=None if wind is None else dict(kt=wind,dir=direction,made=""),
                 flow=None if east is None else {"u":east,"v":0,"from":"radar, test"},
                 cut=cut,reserve=reserve)
        page.evaluate("x=>trial.supply(x)",x)

    def path(s, east, north, minutes, origin=None):
        check(len(s["paths"]) == 1,"expected one active dashed line")
        if len(s["paths"]) != 1:
            return
        p = s["paths"][0]
        a,b = p["start"],p["end"]
        dx = (b["lng"]-a["lng"])*DEG*math.cos(math.radians(a["lat"]))
        dy = (b["lat"]-a["lat"])*DEG
        check(math.hypot(dx-east*minutes*60,dy-north*minutes*60)<.5,
              f"geographic line {dx:.2f},{dy:.2f} m differs from vector sum")
        angle = math.degrees(math.atan2(p["dx"],-p["dy"])-math.atan2(east,north))
        check(p["px"]>10 and abs((angle+180)%360-180)<3,"plotted orientation")
        if origin:
            check(math.hypot(a["lat"]-origin[0],a["lng"]-origin[1])*DEG<.5,
                  "GPS projection doesn't start at latest fix")

    def rows(s, wind, east, south, minutes):
        # Within each source row distinguish input FROM vs contribution TO.
        # Accept either speeds or distances, and check both when both are shown.
        check(len(s["parts"])==2 and s["partsClear"],"need two readable .dpParts .dpPart rows")
        for label, speed, way in (("wind",wind*.05*KN,"S" if south else "E"),
                                  ("current",east,"E")):
            matches=[r for r in s["parts"] if re.search(rf"\b{label}\b",r,re.I)]
            check(len(matches)==1,"one "+label+" row")
            if len(matches)!=1:
                continue
            row=matches[0].replace(",","")
            other="current" if label=="wind" else "wind"
            check(not re.search(rf"\b{other}\b",row,re.I),"ambiguous source row")
            vals=re.findall(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kn|ft)\s*(?:(?:to|toward)\s+|→\s*)?([NSEW]{1,3})\b",row,re.I)
            if not speed:
                check(not vals and bool(re.search(r"calm|under 0\.1|no push|\b0(?:\.0)?\s*(?:ft|kn)",row,re.I)),
                      label+" zero should have no direction")
                continue
            if label=="wind":
                check(bool(re.search(rf"\b{wind} kn from {'N' if south else 'W'}\b",s["all"])),
                      "forecast speed or from-direction")
            else:
                check("radar, test" in s["all"],"current attribution")
            check(bool(vals),label+" lacks a directed contribution")
            for amount,unit,direction in vals:
                expected = rounded_ft(speed*minutes*60*FT) if unit.lower()=="ft" else float(f"{speed/KN:.1f}")
                check(float(amount)==expected and direction.upper()==way,
                      f"{label} expected {expected} {unit} to {way}, got {row}")
            for duration in re.findall(r"\b(\d+)\s*min(?:ute)?s?\b",row,re.I):
                check(int(duration)==minutes,label+" attributed to another duration")

    def estimate(s, selected, actual, wind=10, east=.25, south=True):
        push=wind*.05*KN
        u,v = (east,-push) if south else (east+push,0)
        speed=math.hypot(u,v)
        check(s["mode"]=="plan" and s["min"]==selected and s.get("selected")==f"m{selected}"
              and not s["count"],"selection or premature watch")
        check(f"{speed/KN:.1f} kn to {polar(u,v)} Likely drift" in s["nums"] and
              f"{rounded_ft(speed*actual*60*FT):,} ft in {actual} min" in s["nums"],
              "combined speed, direction or distance")
        check(f"{actual} min" in s["tags"],"duration tag")
        path(s,u,v,actual)
        warning=f"First guess: in {actual} min it can be {rounded_ft(30+33*actual):,} ft or more off."
        check(warning in s["warn"] and "neutral for 3 minutes" in s["warn"]
              and s["unobscured"][0],"uncertainty or correction warning hidden/wrong")
        rows(s,wind,east,south,actual)
        if selected!=actual:
            check("reaches land" in s["stop"] and f"{actual} min" in s["stop"]
                  and s["unobscured"][1],"shortened-line caution")

    supply()
    page.evaluate("trial.start()")
    page.clock.run_for(3100)
    for m in (15,30,60):
        press("m"+str(m))
        page.clock.run_for(3100)
        estimate(read(f"{m} min"),m,m)
    press("m30")
    page.set_viewport_size({"width":375,"height":667})
    page.clock.run_for(300)
    short = read("375 warning before scrolling")
    check(len(short["parts"]) == 2 and short["partsClear"] and
          "First guess:" in short["warn"] and short["unobscured"][0],
          "short phone needs both pushes and a visible First guess warning")
    page.set_viewport_size({"width":390,"height":844})
    page.clock.run_for(300)
    # Unequal pushes distinguish swapped rows even when the total is correct.
    supply(wind=8,east=.38)
    page.clock.run_for(3100)
    estimate(read("unequal"),30,30,8,.38)
    supply(reserve=True)
    page.clock.run_for(3100)
    s=read("projected line with reserve")
    estimate(s,30,30)
    check("Trial patch" in s["stop"] and "No take" in s["stop"] and
          s["unobscured"][1],"reserve warning obscured by contributions")
    # Start 150 m west. Sample 60 is 75 m east, sample 61 is beyond land.
    supply(cut=True)
    page.clock.run_for(3100)
    estimate(read("land truncation"),30,15)
    page.set_viewport_size({"width":320,"height":568})
    page.clock.run_for(300)
    short = read("320 warning before scrolling")
    check(len(short["parts"]) == 2 and short["partsClear"] and
          "First guess:" in short["warn"] and short["unobscured"][0],
          "short phone needs both pushes and a visible First guess warning")
    page.set_viewport_size({"width":390,"height":844})
    page.clock.run_for(300)

    for wind,east,why in ((None,.25,"wind forecast"),(10,None,"current reading"),
                          (None,None,"wind or current"),(0,0,"too slow to call")):
        supply(wind,east,reserve=True)
        page.clock.run_for(3100)
        s=read(why)
        check(why in s["warn"] and s["unobscured"][0],"missing or slow warning")
        check("Trial patch" in s["stop"] and "No take" in s["stop"] and
              s["unobscured"][1],"independent area warning hidden")
        check(not s["parts"] and not s["paths"] and "Likely drift" not in s["nums"] and
              "go-start" not in s["actions"] and "go-live" in s["actions"] and not s["count"],
              "invented result or lost GPS option")
        if wind is None:
            check(not re.search(r"\bWind (?:calm|\d+ kn)|estimated wind push",s["all"],re.I),
                  "missing wind treated as known")
        if east is None:
            check(not re.search(r"radar, test|current (?:under|\d)|current contribution",s["all"],re.I),
                  "missing current treated as known")
        if east:
            check("0.5 kn to E" in s["all"] and "radar, test" in s["all"],"lost known current")
        if wind:
            check("10 kn from N" in s["all"],"lost known wind")
        if wind==east==0:
            check("Wind calm" in s["all"] and "Current under 0.1 kn" in s["all"],
                  "both measured zeros must remain distinct from missing inputs")

    for source, field, why in (("wind","dir","wind forecast"),("flow","u","current reading")):
        supply()
        page.evaluate("([source,field])=>trial.invalidate(source,field)",[source,field])
        page.clock.run_for(3100)
        s=read("null "+field)
        check(why in s["warn"] and not s["parts"] and not s["paths"],"invalid measurement presented as a number")

    for wind,east in ((0,.25),(10,0)):
        supply(wind,east)
        page.clock.run_for(3100)
        estimate(read("zero wind" if not wind else "zero current"),30,30,wind,east)

    supply(direction=270)
    page.clock.run_for(3100)
    s=read("east forecast before GPS")
    estimate(s,30,30,south=False)
    lat,lon=s["origin"]["lat"],s["origin"]["lon"]
    press("go-live")

    def live(label):
        s=read(label)
        check(s["mode"]=="live" and s["count"]==1,"expected one simulated watch")
        check(not s["parts"] and not re.search(
              r"Likely drift|Estimated wind push|Current contribution|10 kn from W|radar, test",s["all"],re.I),
              "estimate still attributed to live line")
        return s

    s=live("waiting")
    check("Waiting for GPS" in s["warn"] and s["unobscured"][0],"waiting warning")
    rad=math.radians(112)
    u,v=.6*KN*math.sin(rad),.6*KN*math.cos(rad)
    for i in range(61):
        if i:
            page.clock.run_for(1900 if i==13 else 5000)
            lat+=v*5/DEG
            lon+=u*5/(DEG*math.cos(math.radians(lat)))
        page.evaluate("p=>trial.fix(p)",[lat,lon])
        if i==12:
            page.clock.run_for(3100)
            s=live("watching")
            check("Watching the boat" in s["warn"] and s["unobscured"][0] and
                  not s["paths"] and "Your real drift" not in s["nums"],"premature correction")
    page.clock.run_for(3100)
    s=live("five minutes")
    check("0.6 kn to ESE Your real drift" in s["nums"] and "15 min" in s["tags"]
          and "your boat’s last 5 minutes" in s["say"] and "In 15 min" in s["say"]
          and s["unobscured"][2],"GPS correction and attribution")
    check("GPS measures total drift" in s["all"] and "differs from the first guess" in s["all"],
          "missing explanation for changed GPS total")
    path(s,u,v,15,(lat,lon))
    page.clock.run_for(66000)
    s=live("GPS lost")
    check("no GPS for over a minute" in s["warn"] and "Your last drift" in s["nums"]
          and "Corrected" not in s["say"] and s["unobscured"][0],"loss warning or stale attribution")
    print("Failed checks:",len(failures))
    return int(bool(failures))


def main():
    web=HERE.parent/"web"
    with sync_playwright() as pw:
        browser=pw.chromium.launch(args=["--disable-background-networking","--disable-component-update",
            "--disable-quic","--host-resolver-rules=MAP * ~NOTFOUND","--no-first-run"])
        try:
            ctx=browser.new_context(offline=True,service_workers="block",permissions=[],
                viewport={"width":390,"height":844},device_scale_factor=2,is_mobile=True,
                has_touch=True,timezone_id="America/Los_Angeles",locale="en-US",
                color_scheme="light",reduced_motion="reduce")
            ctx.route("**/*",lambda r:r.abort())
            ctx.route_web_socket("**/*",lambda ws:ws.close())
            page=ctx.new_page()
            page.set_default_timeout(6000)
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.clock.install(time=NOW-timedelta(seconds=10))
            page.clock.pause_at(NOW)
            page.set_content(shell(web),wait_until="domcontentloaded")
            for path in ("vendor/leaflet.js","drift.js"):
                page.add_script_tag(content=(web/path).read_text(encoding="utf-8-sig"))
            page.evaluate(HOST,POINTS)
            return check_page(page,errors)
        finally:
            browser.close()


if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("INCOMPLETE",type(exc).__name__,str(exc)[:400],flush=True)
        sys.exit(2)
