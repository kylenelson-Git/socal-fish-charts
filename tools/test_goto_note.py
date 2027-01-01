"""Synthetic, offline Chromium check for the straight-line disclosure. Optional --shots DIR."""
import argparse
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
import datetime as dt
import json
import base64
import math
from urllib.parse import urlsplit

web = Path(os.path.abspath(__file__)).parents[1] / 'web'
origin = 'http://127.0.0.1:8129/'
time = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)
LOST = "GPS lost. Wait for a current position before using these numbers."
NOTE = "Straight line: can cross land, rocks or shallows"
GPS = """
const watches = new Map();
let id = 0;
Object.defineProperty(Navigator.prototype, 'geolocation', {get:()=>({
  watchPosition(ok,bad){ watches.set(++id,[ok,bad]); return id },
  clearWatch(k){ watches.delete(k) },
  getCurrentPosition(ok,bad){ bad?.({code:2}) }
})});
window.fix = ([lat, lon, accuracy, age]) => {
  if (!watches.size) throw Error("No GPS watch");
  for (const [ok] of [...watches.values()]) ok({timestamp:Date.now()-age,
    coords:{latitude:lat,longitude:lon,accuracy,speed:5,heading:170}});
};
window.lost = code => { for (const [,bad] of [...watches.values()]) bad({code}) };
window.said = [];
document.addEventListener('DOMContentLoaded', () => {
  const live = document.querySelector('#straightSaid');
  if (live) new MutationObserver(() => { if(live.textContent) said.push(live.textContent) })
    .observe(live,{childList:true,subtree:true,characterData:true});
});
"""


def pack(f):
    return base64.b64encode(bytes(round(f(x-120, y-120))
                                  for y in range(241) for x in range(241))).decode()


land = [[-117.64, 33.51], [-117.65, 33.47], [-117.666, 33.46], [-117.657, 33.447],
        [-117.666, 33.442], [-117.665, 33.428], [-117.644, 33.413], [-117.64, 33.39],
        [-117, 33.2], [-117, 34], [-117.64, 33.51]]
chart = dict(built='2026-12-11T20:00:00Z', days=['Dec 11'], sdays=[],
             grid=dict(lat0=33.19, lon0=-117.94, res=.002, nx=241, ny=241),
             temp='t8:'+pack(lambda x, y: 51 + 3*math.sin(.07*x+.085*y)
                             + 2*math.cos(x/7-y/12) + 1.8*math.sin(y/8)),
             depth='q8:'+pack(lambda x, y: 76+7*math.sin(x/4-y/6)),
             land=land, rings=[], brk=[], contFm=[], range=[58, 68], buoys=[], stats={},
             headline=dict(h1='Example chart', lede='', buoyEnd='Dec 11'))
port = dict(n='Cove Harbor', lat=33.45, lon=-117.68, out=0, tide=None, z=['PZZ655'])
data = dict(pipes={'pipes': []}, app=chart, chart=chart, spots={'ports': [port], 'spots': []},
            mpa={'areas': []}, storms=dict(v=1, built=chart['built'], storms=[]))


def serve(r):
    if not r.request.url.startswith(origin):
        return r.abort()
    k = urlsplit(r.request.url).path.lstrip('/')
    if k.startswith('data/'):
        return r.fulfill(json=data[Path(k).stem]) if Path(k).stem in data else r.abort()
    # The local test runner links shell files from a separate build directory.
    # Check the requested path within the fixture before opening a linked asset.
    if '..' in Path(k).parts or Path(k).anchor:
        return r.abort()
    a = web / k
    shell = ('.js', '.html', '.css', '.woff2', '.webp', '.svg', '.png', '.webmanifest')
    if a.is_relative_to(web) and a.suffix in shell and a.is_file() and k != 'sw.js':
        return r.fulfill(path=a, content_type='text/javascript' if k.endswith('.js') else None)
    return r.abort()


def launch(pw):
    return pw.chromium.launch(args=['--disable-background-networking',
                                    '--host-resolver-rules=MAP * ~NOTFOUND',
                                    '--proxy-server=http://127.0.0.1:1'])


def setup(b, scale=100):
    c = b.new_context(offline=True, service_workers='block', viewport=dict(width=390, height=844),
                      is_mobile=True, has_touch=True, device_scale_factor=2, reduced_motion='reduce',
                      timezone_id='America/Los_Angeles')
    c.route('**/*', serve)
    c.route_web_socket('**/*', lambda ws: ws.close())
    state = dict(port=0, mode='temps', ov='temp', screen='day', speed=20, navDash=True)
    keep = {'sfc.test': '1', 'sfc.portSet': '1', 'sfc.ver': '"9.9.9"', 'sfc.tipsSeen': '1',
            'sfc.lastBackup': str(int(time.timestamp()*1000)), 'sfc.state': json.dumps(state)}
    at = int(time.timestamp()*1000)
    gale = dict(event="Gale Warning", zones=["PZZ655"], rank=3, area="Demo waters",
                onset=at-60000, ends=at+3600000, sent=at-120000)
    keep["sfc.alerts"] = json.dumps(dict(schema=2, at=at-5000, list=[gale]))
    c.add_init_script(GPS + 'if (!localStorage.getItem("sfc.test")) for (const [k,v] of Object.entries('
                      + json.dumps(keep) + ')) localStorage.setItem(k,v);')
    p = c.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(7000)
    p.clock.set_system_time(time)
    p.goto(origin+'index.html#map', wait_until='domcontentloaded')
    p.wait_for_selector("body[data-ready='1']", state='attached')
    p.evaluate("s=>document.documentElement.style.webkitTextSizeAdjust=s+'%'", scale)
    p.evaluate('document.fonts.ready')
    p.wait_for_timeout(320)
    start(p, 'Blue Rock', 33.4115)
    assert "Gale" in p.inner_text("#stamp"), ("fixture warning missing", p.inner_text("#stamp"))
    return c, p, errors


def start(p, name, lat):
    p.evaluate("([s,lat])=>sfcT.short.open({lat,lon:-117.692,n:s,s})", [name, lat])
    p.wait_for_selector("#goIt", state="attached")
    p.evaluate("document.querySelector('#goIt').click()")
    p.wait_for_selector("#navbar")
    p.wait_for_timeout(400)
    assert p.inner_text("#navName") == name


def expect(p, full, mark, gps=None):
    assert p.is_visible("#straight") == full, ("note", full, p.inner_text("#navbar"))
    if full:
        assert p.inner_text("#straight").strip() == NOTE
    assert p.is_visible("#straightMark") == mark
    if mark:
        r = p.locator("#straightMark").bounding_box()
        assert min(r["height"], r["width"]) >= 44, r
        assert p.get_attribute("#straightMark", "aria-expanded") == str(full).lower()
    if gps:
        assert gps in p.inner_text("#navbar"), p.inner_text("#navbar")


def fix(p, lat=33.4445, lon=-117.699, acc=6, age=0):
    p.evaluate("a=>fix(a)", [lat, lon, acc, age])
    p.wait_for_timeout(120)


def tap(p, selector):
    p.tap(selector)
    p.wait_for_timeout(170)



def large_disclosure(b):
    # Hit test the words before any scroll. A layout can pass a scroll-to-read probe while initially hiding the note.
    for w, h, wide, track in ((320, 568, False, False), (568, 320, False, False),
                              (320, 568, True, False), (320, 568, True, True)):
        c, p, errors = setup(b, scale=200)
        try:
            p.set_viewport_size(dict(width=w, height=h))
            if wide:
                # A four-line caution on wider system fonts must fit too.
                p.evaluate("""() => {
                  const css = new CSSStyleSheet();
                  css.replaceSync('#straight {font-family: Verdana, sans-serif !important; letter-spacing: .025em}');
                  document.adoptedStyleSheets = [...document.adoptedStyleSheets, css];
                }""")
            if track:
                p.evaluate("document.querySelector('#btnTrack').click()")
                p.wait_for_selector("body.tracking #recPill")
            for gps in ("waiting", "good", "rough"):
                if gps != "waiting":
                    fix(p, acc=6 if gps == "good" else 180)
                p.wait_for_timeout(280)
                expect(p, True, False)
                clipped = p.evaluate("""() => {
                  const n = document.querySelector('#straight'), it = document.createTreeWalker(n, NodeFilter.SHOW_TEXT);
                  const range = new Range(), missing = [];
                  while (it.nextNode()) {
                    const t = it.currentNode;
                    for (let i = 0; i < t.length; i++) {
                      if (!t.data[i].trim()) continue;
                      range.setStart(t, i); range.setEnd(t, i + 1);
                      const r = range.getBoundingClientRect();
                      if (!r.width || !n.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2)))
                        missing.push(t.data[i]);
                    }
                  }
                  return missing.join('');
                }""")
                assert not clipped, (w, gps, wide, track, clipped)
                if track and gps == "rough":
                    box = lambda selector: p.locator(selector).bounding_box()
                    rec, note, layers, actions = map(box, ("#recPill", "#straight", "#btnLayers", "#ndAct"))
                    assert rec["y"] >= note["y"] + note["height"], (rec, note)
                    assert rec["x"] + rec["width"] <= layers["x"], (rec, layers)
                    assert rec["y"] + rec["height"] <= actions["y"], (rec, actions)
                    assert p.eval_on_selector("#recPill", "n => n.scrollWidth <= n.clientWidth")
                assert "Gale" in p.inner_text("#stamp")
            assert not errors, errors
        finally:
            c.close()
    print("PASS 200% initial disclosure on 320 portrait and landscape, waiting, good and rough GPS")


def reload_jump(b):
    c, p, errors = setup(b)
    def step(seconds, meters):
        p.clock.set_fixed_time(time + dt.timedelta(seconds=seconds))
        fix(p, 33.4445 - math.degrees(meters / 6371000))
    try:
        for moment in (0, 20, 40):
            step(moment, 0)
        # Simulate a back-forward cache entry and return. The page keeps its own fix.
        p.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide', {persisted:true}))")
        assert p.evaluate("sessionStorage.getItem('sfc.navStep')") is None
        p.evaluate("sessionStorage.setItem('sfc.navStep','{')")
        p.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted:true}))")
        assert p.evaluate("sessionStorage.getItem('sfc.navStep')") is None
        p.clock.set_fixed_time(time + dt.timedelta(seconds=42))
        p.reload(wait_until="domcontentloaded")
        p.wait_for_selector("#navbar")
        assert p.evaluate("sessionStorage.getItem('sfc.navStep')") is None
        step(44, 187)  # implausible since the last fix, plausible only as a trip average
        expect(p, True, False)
        step(45, 0)
        expect(p, True, False)
        step(65, 100)
        step(82, 185)
        expect(p, True, False)
        step(83, 190)
        expect(p, False, True)
        assert not errors, errors
    finally:
        c.close()
    print("PASS reload rejects a delayed GPS jump, then folds on real movement")


def announcement(b):
    # A course gets one disclosure. Reopening it or undoing a replacement isn't another selection.
    for hidden in (False, True):
        c, p, errors = setup(b)
        try:
            assert p.evaluate("said") == [NOTE]
            if hidden:
                tap(p, "#navFull")
            p.reload(wait_until="domcontentloaded")
            p.wait_for_selector("#navBack" if hidden else "#navbar")
            p.wait_for_timeout(250)
            assert p.evaluate("said") == [], ("reopen", hidden, p.evaluate("said"))
            if hidden:
                tap(p, "#navBack")
            expect(p, True, False)
            start(p, "New Reef", 33.4075)
            p.wait_for_timeout(750)
            assert p.evaluate("said") == [NOTE]
            tap(p, "#navAskDo")
            assert p.inner_text("#navName") == "Blue Rock"
            expect(p, True, False)
            assert p.evaluate("said") == [NOTE], ("Undo", p.evaluate("said"))
            assert not errors, errors
        finally:
            c.close()
    print("PASS new course announced once, no repeats on Undo or open/hidden reload")

def behavior(b, shots):
    c, p, errors = setup(b)
    def snap(name):
        if shots:
            p.wait_for_timeout(400)
            p.screenshot(path=shots/(name+".png"), scale="device", animations="disabled")
    p.evaluate("sfcT.map.panBy([0,-157],{animate:false})")
    assert "Waiting for GPS" in p.inner_text("#navbar")
    print("fixture", p.inner_text("#stamp"), p.inner_text(".nd-big"))
    expect(p, True, False, "Waiting for GPS")
    snap("waiting")
    tap(p, "#navDashBtn")
    expect(p, True, False, "Waiting for GPS")
    tap(p, "#navDashBtn")
    fix(p)
    expect(p, True, False)
    snap("dashboard")
    tap(p, "#navDashBtn")
    expect(p, True, False)
    snap("less")
    # Check a stale delivery before the outage. After recovery an older
    # callback must not replace a more recent position or its warning.
    fix(p, 33.436, age=75000)
    expect(p, True, False, "minute old")
    fix(p, 33.431)  # implausible jump, even with nominal accuracy
    expect(p, True, False, LOST)
    fix(p, 33.433, acc=160)
    expect(p, True, False, "rough")
    fix(p, 33.436, age=75000)
    expect(p, True, False, "rough")
    # None of these four real steps reaches the net folding distance.
    for sec, lat in zip((10, 16, 22, 28), (33.4432, 33.4444, 33.4431, 33.4445)):
        p.clock.set_system_time(time+dt.timedelta(seconds=sec))
        fix(p, lat)
        expect(p, True, False)
    p.clock.set_system_time(time+dt.timedelta(seconds=38))
    fix(p, 33.44289, -117.69865)  # ~182 m
    expect(p, True, False)
    p.clock.set_system_time(time+dt.timedelta(seconds=40))
    fix(p, 33.44284, -117.69865)  # ~187 m
    expect(p, False, True)
    snap("folded")
    tap(p, "#straightMark")
    fix(p, 33.44281, -117.69864)
    expect(p, True, True)
    tap(p, "#navDashBtn")
    expect(p, True, True)
    tap(p, "#straightMark")
    expect(p, False, True)
    snap("folded-dashboard")
    fix(p, 33.441, acc=150)
    expect(p, True, False, "rough")
    fix(p, 33.4428)
    expect(p, False, True)
    p.evaluate("lost(3)")
    expect(p, True, False, LOST)
    fix(p, 33.4427)
    p.clock.set_system_time(time+dt.timedelta(seconds=107))
    p.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(p, True, False, "minute old")
    fix(p, 33.4426)
    expect(p, False, True)
    assert p.evaluate("said") == [NOTE], p.evaluate("said")
    assert p.get_attribute("#straightSaid", "role") == "status"
    assert p.get_attribute("#straight", "aria-live") == "off"
    tap(p, "#navFull")
    assert p.is_visible("#navBack") and not p.is_visible("#navbar")
    tap(p, "#navBack")
    expect(p, False, True)
    print("PASS wait, Less, Full map, rough/old fixes, net movement, toggle, timeout, aging, single live update")
    p.reload(wait_until="domcontentloaded")
    p.wait_for_selector("#navbar")
    expect(p, True, False, "Waiting for GPS")
    fix(p, 33.4426)
    expect(p, False, True)
    start(p, "New Reef", 33.4075)
    expect(p, True, False)
    p.wait_for_timeout(750)
    tap(p, "#navAskDo")
    assert p.inner_text("#navName") == "Blue Rock"
    expect(p, False, True)
    tap(p, "#navEnd")
    p.wait_for_timeout(500)
    tap(p, "#navAskDo")
    assert not p.is_visible("#navbar")
    start(p, "Blue Rock", 33.4115)
    fix(p, 33.438, acc=180)
    expect(p, True, False, "rough")
    p.clock.set_system_time(time+dt.timedelta(seconds=146))
    fix(p)
    expect(p, True, False)
    p.evaluate("lost(1)")
    expect(p, True, False, "Location is off")
    assert not errors, errors
    print("PASS same-course reload, new destination, Undo, End, new session and denied")
    c.close()

# Check the center of each text fragment after ordinary vertical scrolling.
CHECK = """dash => {
 const q=s=>document.querySelector(s), rect=e=>e.getBoundingClientRect(), bad=[];
 const bar=q('#navbar'), scroll=q('#navScroll'), save=scroll?.scrollTop;
 const items=['#stamp','#navEnd','#navDashBtn','#navFull'];
 if(dash)items.push('.nd-big','#ndCatch','#ndSpot');
 else items.push('#navSub');
 if(!q('#straight').hidden)items.push('#straight');
 if(!q('#straightMark').hidden)items.push('#straightMark');
 if(dash&&!q('.nd-msg').hidden)items.push('.nd-msg');
 if(dash&&q('.nd-more').textContent&&getComputedStyle(q('.nd-more')).display!=='none')items.push('.nd-more');
 if(dash&&!q('.nd-msg').hidden&&getComputedStyle(q('.nd-msg')).display==='none')bad.push('missing GPS');
 const vals=[...document.querySelectorAll(dash?'.nd b':'#navNums b')];
 if(vals.length !== (dash?9:3))bad.push("count");
 const els=items.map(q).concat(vals,[...document.querySelectorAll(dash?'.nd small,.nd i':'#navNums small')]);
 for(const e of els){
   const name=e.id||e.className||e.innerText;
   if(!e.checkVisibility()||!rect(e).height){bad.push("missing "+name);continue}
   if(scroll?.contains(e)) scroll.scrollTop+=rect(e).top-rect(scroll).top-(scroll.clientHeight-rect(e).height)/2;
   if(e.closest('#navDash')&&q('#navDash').clientHeight)
     q('#navDash').scrollTop+=rect(e).top-rect(q('#navDash')).top-(q('#navDash').clientHeight-rect(e).height)/2;
   const check=r=>{
     if(r.width<1||r.height<1)return;
     const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
     if(!e.contains(hit)||r.left< -1||r.right>innerWidth+1||r.top< -1||r.bottom>innerHeight+1)
       bad.push(name+" hit "+(hit?.id||hit?.className)+" at "+[r.x,r.y,r.width,r.height].map(Math.round));
   };
   const t=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let text=false;
   while(t.nextNode()){
     if(!t.currentNode.textContent.trim())continue;
     text=true;
     const range=new Range(); range.selectNodeContents(t.currentNode);
     for(const r of range.getClientRects()){
       if(scroll?.contains(e)) {
         const old=scroll.scrollTop;
         scroll.scrollTop+=r.top-rect(scroll).top-(scroll.clientHeight-r.height)/2;
         check(new DOMRect(r.x,r.y+old-scroll.scrollTop,r.width,r.height));
         scroll.scrollTop=old;
       } else check(r);
     }
   }
   if(!text)check(rect(e));
   if(e.clientWidth&&e.scrollWidth>e.clientWidth+2)bad.push(name+" width");
 }
 if(scroll)scroll.scrollTop=save;
 q('#navDash').scrollTop=0;
 if(rect(q('#stamp')).bottom>rect(bar).top+1)bad.push("warning overlap");
 return [...new Set(bad)]
}"""


def touch_scroll(c, p):
    # Use touchscreen input as well as the geometry probes, starting in the readings.
    session = c.new_cdp_session(p)
    box = p.locator("#navScroll").bounding_box()
    for i in range(11):
        point = dict(x=box["x"] + box["width"]*.55, y=box["y"] + box["height"]*(.85-i*.07))
        session.send("Input.dispatchTouchEvent",
                     dict(type="touchMove" if i else "touchStart", touchPoints=[point]))
        p.wait_for_timeout(25)
    p.wait_for_timeout(250)  # release at rest so the next tap is not a fling cancellation
    session.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    session.detach()
    p.wait_for_timeout(500)
    assert p.eval_on_selector("#navScroll", "e=>e.scrollTop") > 20, box
    fix(p, acc=180)
    expect(p, True, False, "rough")
    assert p.eval_on_selector("#navScroll", "e=>e.scrollTop") == 0
    fix(p)
    print("PASS enlarged touch scroll, rough GPS returns to status", p.viewport_size)


def dash_geometry(b, shots):
    """Visible readouts must not share their space with the Full map hit area."""
    c, p, errors = setup(b, 125)
    p.set_viewport_size(dict(width=320, height=568))
    failures = []
    for name, accuracy in (("good", 6), ("rough", 180)):
        fix(p, 33.451, -117.69, accuracy)
        if accuracy > 100:
            expect(p, True, False, "rough")
        for edge in ("top", "bottom"):
            p.eval_on_selector("#navDash", "(e,end)=>e.scrollTop=end?e.scrollHeight:0", edge == "bottom")
            p.wait_for_timeout(220)
            result = p.evaluate("""end => {
              const q = s=>document.querySelector(s), d=q('#navDash'), tab=q('#navFull');
              const clip=d.getBoundingClientRect(), t=tab.getBoundingClientRect(), bad=[];
              const tiles=[...d.querySelectorAll('.nd')], more=q('.nd-more');
              // Rough accuracy moves into the warning above the steering tiles.
              const gps = q('.nd-msg').hidden ? more : q('.nd-msg');
              if(tiles.length!==9 || !gps.innerText.includes('GPS') || !t.width ||
                 !tab.contains(document.elementFromPoint(t.x+t.width/2,t.y+t.height/2))) bad.push('missing control or readings');
              if(t.top<clip.bottom && t.bottom>clip.top && t.left<clip.right && t.right>clip.left)
                bad.push('Full map overlaps the readings viewport');
              for(const e of [...tiles,more]){
                const r=e.getBoundingClientRect();
                if(Math.max(clip.top,r.top)<t.bottom && Math.min(clip.bottom,r.bottom)>t.top &&
                   r.right>t.left && r.left<t.right && e!==more)
                  bad.push('tile under Full map: '+e.querySelector('small').innerText);
                const walk=document.createTreeWalker(e,NodeFilter.SHOW_TEXT), a=new Range();
                while(walk.nextNode()){
                  const n=walk.currentNode;
                  for(let i=0;i<n.length;i++){
                    if(!n.data[i].trim())continue;
                    a.setStart(n,i); a.setEnd(n,i+1);
                    const b=a.getBoundingClientRect(), x=b.x+b.width/2, y=b.y+b.height/2;
                    if(y<clip.top||y>clip.bottom){
                      if(end && e===more)bad.push('footer outside scroll area');
                    }else if(!e.contains(document.elementFromPoint(x,y)))bad.push('obscured '+n.data);
                  }
                }
              }
              const saved=d.scrollTop;
              for(const e of tiles){
                d.scrollTop+=e.getBoundingClientRect().top-clip.top-(clip.height-e.offsetHeight)/2;
                const r=e.getBoundingClientRect(), label=e.querySelector('small').innerText;
                if(r.top<clip.top-1 || r.bottom>clip.bottom+1)bad.push('unreachable '+label);
                for(const part of e.querySelectorAll('small,b,i')){
                  if(part.scrollWidth>part.clientWidth+1)bad.push('truncated '+label);
                  const range=new Range(); range.selectNodeContents(part);
                  for(const b of range.getClientRects())
                    if(b.width && !e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)))
                      bad.push('covered '+label);
                }
              }
              d.scrollTop=saved;
              return [...new Set(bad)];
            }""", edge == "bottom")
            print("125% dash", name, edge, result or "PASS")
            if result:
                failures.append((name, edge, result))
            if shots:
                p.screenshot(path=shots/f"dash125-{name}-{edge}.png", scale="css")
    c.close()
    assert not errors, errors
    assert not failures, failures


def scrolled_gps(b, shots):
    # Before the warning, scroll the actual readings to the bottom. Never scroll
    # the warning into view to inspect it. At 200% the outer panel owns scrolling.
    failures = []
    for scale in (125, 120, 100, 200):
        c, p, errors = setup(b, scale)
        for w, h in ((320, 568), (390, 844), (568, 320), (844, 390)):
            p.set_viewport_size(dict(width=w, height=h))
            p.wait_for_timeout(250)
            for event, expected in (("lost", LOST), ("rough", "The GPS is rough: ±180 m")):
                fix(p, 33.452)
                p.wait_for_timeout(200)
                assert p.is_visible(".nd-grid") and not p.is_visible(".nd-msg")
                assert p.inner_text(".nd:first-child b") == "170°T"
                assert "Gale" in p.inner_text("#stamp")
                before = p.evaluate("""() => {
                    const end = document.querySelector('#navEnd');
                    const offsets = ['#navDash','#navScroll'].map(s => {
                        const e = document.querySelector(s);
                        e.scrollTop = e.scrollHeight;
                        return e.scrollTop;
                    });
                    return [parseFloat(getComputedStyle(end).fontSize), ...offsets];
                }""")
                assert abs(before[0] - 15*scale/100) < .1, (scale, before)
                if w == 320 and scale in (120, 125, 200):
                    assert before[2 if scale == 200 else 1] > 0, ("setup: no scroll", scale, before)
                p.wait_for_timeout(130)
                if event == "lost":
                    p.evaluate("lost(2)")
                else:
                    fix(p, 33.452, acc=180)
                p.wait_for_timeout(270)
                result = p.evaluate("""() => {
                    const q = s => document.querySelector(s), msg = q('.nd-msg');
                    const r = msg.getBoundingClientRect(), clips = [q('#navDash'), q('#navScroll')]
                        .filter(e => e.clientHeight).map(e => e.getBoundingClientRect());
                    const top = Math.max(0, ...clips.map(b => b.top));
                    const bottom = Math.min(innerHeight, ...clips.map(b => b.bottom));
                    const range = new Range();
                    range.selectNodeContents(msg);
                    const lines = [...range.getClientRects()].filter(b => b.width);
                    const visible = r.height > 0 && r.top >= top-1 && r.bottom <= bottom+1 &&
                        lines.length > 0 && lines.every(b => b.left >= 0 && b.right <= innerWidth &&
                            msg.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)));
                    return {text: msg.innerText, top, y:[r.top,r.bottom], visible};
                }""")
                key = f"{w}x{h} {scale}% {event}"
                ok = result["visible"] and result["text"] == expected
                print("PASS" if ok else "FAIL", key, "initial scroll (dash, outer)", before[1:], result)
                if not ok:
                    failures.append(key)
                if shots and ((w == 320 and scale == 125) or (w == 390 and scale in (100, 125))):
                    p.screenshot(path=shots/f"gps-{w}-{scale}-{event}.png", scale="device")
        c.close()
        assert not errors, errors
    assert not failures, failures


def layouts(b, scale):
    c, p, errors = setup(b, scale=scale)
    failures = []
    for state in ("waiting", "moving", "folded", "expanded", "rough"):
        if state == "moving":
            fix(p)
        elif state == "folded":
            p.clock.set_system_time(time+dt.timedelta(seconds=44))
            fix(p, 33.4425)
        elif state == "expanded":
            tap(p, "#straightMark")
        elif state == "rough":
            fix(p, acc=165)
        for dash in (True, False):
            for w,h in ((390,844),(320,568),(844,390),(568,320)):
                p.set_viewport_size(dict(width=w, height=h))
                p.wait_for_timeout(190)
                assert p.is_visible("#navDash") == dash, (
                    scale, state, dash, w, p.inner_text("#navDashBtn"), errors)
                expect(p, state != "folded", state in ("folded","expanded"))
                assert "Gale" in p.inner_text("#stamp")
                size = p.evaluate("parseFloat(getComputedStyle(document.querySelector('#navEnd')).fontSize)")
                assert size >= 15*scale/100, size
                if scale == 200 and state == "moving" and dash and w in (320,568):
                    touch_scroll(c, p)
                issues = p.evaluate(CHECK, dash)
                if issues:
                    failures.append((scale,state,dash,w,issues))
                    print("FAIL", failures[-1])
            p.wait_for_timeout(250)  # settle after orientation changes and scroll probes
            tap(p, "#navDashBtn")
            assert p.get_attribute("#navDashBtn", "aria-expanded") == str(not dash).lower(), (
                scale, state, dash, p.inner_text("#navDashBtn"), errors)
    if scale == 200:
        p.set_viewport_size(dict(width=320, height=568))
        tap(p, "#navEnd")
        assert p.evaluate("""() => document.querySelector('#navAsk').getBoundingClientRect().top >=
                            document.querySelector('#navbar').getBoundingClientRect().bottom""")
        p.keyboard.press("Escape")
    c.close()
    assert not errors, errors
    print(scale, "percent, 40 layouts,", len(failures), "with problems")
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = launch(pw)
        print("Offline Chromium", browser.version, "synthetic only, service workers blocked")
        dash_geometry(browser, args.shots)
        scrolled_gps(browser, args.shots)
        large_disclosure(browser)
        reload_jump(browser)
        announcement(browser)
        behavior(browser, args.shots)
        problems = layouts(browser, 100) + layouts(browser, 200)
        browser.close()
        assert not problems, len(problems)
