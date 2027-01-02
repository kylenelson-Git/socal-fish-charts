"""Invented Main and Baja passes, including unavailable and delayed files."""
import base64
import hashlib
import json
import os
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from map_waits import until

import test_late_history as fixture


def check(browser, width, enabled, indexed=None):
    page = browser.new_page(viewport=dict(width=width, height=844 if width == 390 else 568),
                            service_workers="block", timezone_id="America/Los_Angeles",
                            is_mobile=True, has_touch=True, reduced_motion="reduce")
    page.clock.install(time=fixture.DAY)  # Let the map tiles finish fading in.
    page.set_default_timeout(30000)
    page.route("**/*", fixture.serve)
    page.add_init_script("""
        Object.defineProperty(navigator, 'onLine', {get: () => !window.lost});
        for (const [k,v] of Object.entries({test:1,portSet:1,tipsSeen:1,ver:'9.9.9',
          state:{mode:'temps',ov:'temp',under:'gray',cur:'off',mpa:false,legMini:true,port:0,screen:'day'}}))
          localStorage.setItem('sfc.'+k,JSON.stringify(v));
    """)
    errors, held, calls = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    files, indexes = {}, {}
    south_grid = dict(lat0=29.95, lon0=-119, res=.5, nx=5, ny=5)
    south = dict(**south_grid, temp=fixture.packed("t15", 120), day="2026-12-24", brk=[], range=[60,78], src="MUR")

    def chart_code(route):
        js, _ = (fixture.WEB / "app.js").read_text().rsplit('})();', 1)
        js += ';CFG.playPasses=' + json.dumps(enabled) + ';'
        js += """
        window.crossings = {
          checkBaja: CFG.bajaPassCheck,
          offered: async t => passSequence(await historyIndex('baja')).some(p=>p.t===Date.parse(t)),
          refresh: loadPass,
          admits: (j, on) => { CFG.bajaPassCheck=on; return !!passFrom(j,'baja'); },
          move: south => { if (south) setBaja(south); map.setView([south ? 31 : 33,-118],9,{animate:false}); },
          painted: () => {
            // Test the tile itself as well as the temperature at a tap.
            const lat = southPass ? 31 : 33;
            const pixel = lon => {
              const p = map.project([lat,lon],9).floor();
              const c = {x:p.x >> 8, y:p.y >> 8, z:9}, i = (p.y & 255)*256 + (p.x & 255);
              const tile = waterLook({}, c, true);
              return [Number.isNaN(tile.v[i]) ? null : tile.v[i], !!tile.cloud?.[i]];
            };
            return [pixel(-118),pixel(-118.5)];
          },
          sample: () => {
            const y = southPass ? 31 : 33;
            return [dayOn()?.region,dayOn()?.day,temp(y,-118),temp(y,-118.5),dayIdx===PASS_K,cloudAt({lat:y,lng:-118.5})];
          }
        };
        })();"""
        route.fulfill(body=js, content_type="application/javascript")

    page.route("**/app.js", chart_code)

    def put(region, day, obj, **fields):
        raw = json.dumps(obj).encode()
        name = day + "." + hashlib.sha256(raw).hexdigest()[:16] + ".json"
        files[region, name] = raw
        return dict(file=name, bytes=len(raw), day=day, **fields)

    for region in ("main", "baja"):
        baja = region == 'baja'
        grid = south_grid if baja else fixture.chart()["grid"]
        days, passes = [], []
        for n in (21, 22, 23, 24):
            day = f"2026-12-{n}"
            days.append(put(region, day, dict(v=1, region=region, day=day, grid=grid, brk=[],
                clear=80, range=[60,78], source="Example", temp=fixture.packed("t15" if baja else "t16",120))))
        for n, hour, value, seen in [(24,19,125,65), (23,21,100,53), (22,19,75,33), (23,17,75,41)]:
            day = f"2026-12-{n}"
            grid = dict(lat0=21.89, lon0=-118.81, nx=497, ny=504, res=.02) if baja else grid
            pixels = bytearray([value + (25 if baja else 0)]) * (grid['nx'] * grid['ny'])
            if baja:
                for y in range(453,459):
                    pixels[497*y+13:497*y+19] = bytes([255])*6
            else:
                pixels[11] = 255
            one = dict(t=f"{day}T{hour}:00Z", day=day, sat="NOAA-20", credit="Example",
                       seen=seen, grid=grid, buoys=dict(n=3,mid=.5),
                       t16="t16:"+base64.b64encode(pixels).decode())
            passes.append(put(region, day, {"v":1, "region":region, "pass":one}, t=one["t"], seen=seen))
        indexes[region] = dict(v=1, region=region, days=days, passes=passes, missing=[])

    def answer(route):
        region, name = urlsplit(route.request.url).path.split("/")[-2:]
        if name == "index.json":
            return route.fulfill(json=indexes[region])
        calls.append((region, name))
        if name.startswith('2026-12-22'):
            return route.fulfill(status=404)
        if hold and name == indexes["main"]["passes"][-1]["file"]:
            held.append(route)
            return
        route.fulfill(body=files[region, name], content_type='application/json')

    # Today's file can arrive before its entry in the archive.
    live = dict(t='2026-12-25T18:00Z', day='2026-12-25', sat='NOAA-20', credit='Example',
                seen=80, grid=fixture.chart()['grid'], t16=fixture.packed("t16", 150))
    page.route("**/data/daypass.json", lambda route: route.fulfill(
        json={"v":1, "region":"main","built":"2026-12-25T19:00Z", "pass":live}))
    if indexed:
        indexes["main"]["passes"].append(put("main", live["day"], {"v":1,"region":"main","pass":live},
                                                t=live["t"], seen=indexed))
    hold = False
    page.route("**/data/temp-loop/**", answer)
    page.goto(fixture.BASE + "index.html#map", wait_until="domcontentloaded")
    page.locator('body[data-ready="1"]').wait_for()
    page.evaluate("document.querySelector('#mapTile').click(); crossings.move(null)")
    page.locator('#tempsDay').evaluate("b=>b.click()")
    shelf = page.locator("#wbShelf")
    play = shelf.locator(".dayPlay")
    latest = shelf.locator(".backToday[data-day]")
    def choose():
        shelf.locator('.dayRow [data-day="2026-12-23"]').tap()
        shelf.locator("[data-pass]").first.tap()
        shelf.locator("[data-pass].on").wait_for()

    def picture(label):
        if os.getenv('PASS_SHOTS'):
            page.wait_for_timeout(450)
            page.screenshot(path=os.path.join(os.environ['PASS_SHOTS'], f"{label}-{width}.png"))

    choose()
    if not enabled:
        assert "Play passes" not in shelf.inner_text() and "Back to today" in latest.inner_text()
        # Exercise the ordinary day picker without overriding the shipped Baja check.
        assert page.evaluate("crossings.checkBaja"), "main-only passes listed with Baja check disabled"
        passes = indexes["baja"]["passes"]
        for i, row in enumerate(passes):
            obj = json.loads(files["baja", row["file"]])
            obj["pass"]["buoys"] = dict(n=0, mid=None, check="main-only")
            passes[i] = put("baja", row["day"], obj, t=row["t"], seen=row["seen"])
        page.evaluate("b=>crossings.move(b)", dict(v=1, t=south))
        until(page, "()=>document.querySelector('#wbShelf .dayRow') && !crossings.sample()[4]")
        choose()
        assert page.evaluate("crossings.sample()") == ["baja","2026-12-23",65,None,True,True]
        page.evaluate("window.lost=true; dispatchEvent(new Event('offline'))")
        until(page, "()=>document.querySelector('#wbShelf .dayPlay')?.innerText.includes('Play saved')")
        note = "No buoys here to check it."
        assert note in shelf.inner_text()
        layout = shelf.evaluate("""(panel, note) => {
          const [back, play] = panel.querySelectorAll('.dayHeading button');
          const text = panel.querySelector('p').firstChild, start = text.data.indexOf(note);
          const range = document.createRange();
          range.setStart(text, start);
          range.setEnd(text, start + note.length);
          const box = panel.getBoundingClientRect(), line = range.getBoundingClientRect();
          return {back:back.offsetTop, play:play.offsetTop, scroll:panel.scrollTop,
                  fits:back.offsetLeft + back.offsetWidth <= play.offsetLeft &&
                       play.getBoundingClientRect().right <= box.right &&
                       back.scrollWidth <= back.clientWidth && play.scrollWidth <= play.clientWidth,
                  visible:line.top >= box.top && line.bottom <= Math.min(box.bottom, innerHeight)
                          && line.left >= box.left && line.right <= box.right && line.height > 0};
        }""", note)
        assert layout["back"] == layout["play"] and layout["fits"], layout
        assert layout["scroll"] == 0 and layout["visible"], layout
        print("PASS Baja main-only note with Play saved", width, layout, flush=True)
        assert not errors, errors
        page.close()
        print("PASS original daily controls with switch off", flush=True)
        return
    assert "Play passes" in play.inner_text(), shelf.inner_text()
    assert "Latest" in latest.inner_text()
    if indexed is not None:
        # The newest pass is in memory only. Adding it to the index must not hide it.
        name = indexes["main"]["passes"][1]["file"]
        page.evaluate("""async ([name, data])=>{
          const c = await caches.open('example');
          await c.put('data/temp-loop/main/'+name,new Response(Uint8Array.from(atob(data), c=>c.charCodeAt(0))));
        }""", [name, base64.b64encode(files["main",name]).decode()])
        before = len(calls)
        page.evaluate("window.lost=true; dispatchEvent(new Event('offline'))")
        play.tap()
        if indexed in (0,80):
            until(page, "()=>document.querySelector('#wbShelf').innerText.includes('1 of 2')", timeout=4500)
            assert page.evaluate("crossings.sample()") == ["main","2026-12-23",61,None,True,True]
            until(page, "()=>document.querySelector('#wbShelf').innerText.includes('2 of 2')", timeout=4500)
            assert page.evaluate("crossings.sample()") == ["main","2026-12-25",69,69,True,False]
            assert "80% seen" in shelf.locator("[data-pass].on").inner_text()
            play.tap()
        else:
            until(page, "()=>document.querySelector('#wbShelf').innerText.includes('Save two passes')",timeout=4500)
        assert len(calls)==before and not errors, (calls, errors)
        print("PASS offline live crossing with archive coverage",indexed,flush=True)
        page.close()
        return
    picture('choose')
    assert shelf.evaluate("""s=>{
      const rect = q=>s.querySelector(q).getBoundingClientRect(), b=s.getBoundingClientRect();
      return Math.abs(rect('.dayPlay').top-rect('.backToday').top)<2 &&
        ['.dayPlay','.backToday','.dayChoices [data-day]','[data-pass].on'].every(q=>{
          const r=rect(q);
          return r.left>=b.left && r.right<=b.right && r.height>=44;
        });
    }"""), ("controls do not fit",width)

    # Each date with passes opens its latest observation in one tap.
    def tap_date(day):
        shelf.locator(f'.dayRow [data-pass-date="2026-12-{day}"]').tap()
        page.wait_for_function("day => crossings.sample()[1] === day && crossings.sample()[4]",
                               arg=f"2026-12-{day}")

    best = shelf.locator('.dayChoices [data-day]')
    tap_date(24)
    assert "11:00 AM" in shelf.locator("[data-pass].on").inner_text()
    tap_date(23)
    assert "1:00 PM" in shelf.locator("[data-pass].on").inner_text()
    best.tap()
    page.wait_for_function("()=>crossings.sample()[1]==='2026-12-23' && !crossings.sample()[4]")
    choose()
    tap_date(25)
    best.tap()
    page.wait_for_function("()=>!crossings.sample()[1] && !crossings.sample()[4]")
    choose()
    # A day without passes must still be reachable directly from a single pass.
    daily = shelf.locator('.dayRow [data-day="2026-12-21"]')
    assert daily.count() == 1, shelf.inner_text()
    daily.tap()
    until(page, "()=>crossings.sample()[1]==='2026-12-21'")
    assert "Play passes" not in play.inner_text()
    choose()

    def verify(region, day, clock, temp, seen):
        until(page, """([date, time]) => {
          const stamp=document.querySelector('#stamp').textContent;
          return stamp.includes(date) && stamp.includes(time);
        }""", arg=[f"Dec {day}",clock], timeout=9000)
        values = page.evaluate("crossings.sample()")
        assert values == [region, f"2026-12-{day}", temp, None, True, True], values
        painted = page.evaluate("crossings.painted()")
        assert painted == [[temp,False],[None,True]], painted
        active = shelf.locator("[data-pass].on").inner_text()
        assert clock in active and f"{seen}% seen" in active, active
        assert 'Stop' in play.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    play.tap()
    verify("main", 23, "9:00 AM", 57, 41)
    skipped = shelf.locator('p').inner_text()
    assert 'Skipped unavailable passes' in skipped and 'Dec 22 11:00 AM' in skipped, skipped
    verify("main", 23, "1:00 PM", 61, 53)
    verify("main", 24, "11:00 AM", 65, 65)
    until(page, "()=>document.querySelector('#stamp').textContent.includes('10:00 AM')", timeout=9000)
    assert page.evaluate("crossings.sample()") == ["main","2026-12-25",69,69,True,False]
    assert "Dec 25" in shelf.locator(".dayRow .on").inner_text()
    assert "80% seen" in shelf.locator("[data-pass].on").inner_text()
    play.tap()
    page.wait_for_timeout(1650)
    assert page.evaluate("crossings.sample()") == ["main","2026-12-25",69,69,True,False]
    assert "Play passes" in play.inner_text()
    latest.tap()
    assert not page.evaluate("crossings.sample()[4]")
    assert "Play passes" not in play.inner_text()
    print("PASS two passes in one day, labels, clouds, missing file, Stop and Latest", flush=True)
    # A Stop during the first read must also leave the pass selected.
    choose()
    hold = True
    first = indexes["main"]["passes"][-1]["file"]
    with page.expect_request(lambda r: r.url.endswith(first)):
        play.tap()
    play.tap()
    assert len(held) == 1
    held.pop().fulfill(body=files["main",first], content_type="application/json")
    page.wait_for_timeout(1550)
    assert page.evaluate("crossings.sample()") == ["main","2026-12-23",61,None,True,True]
    assert "Play passes" in play.inner_text()
    print("PASS live pass after archive and Stop during a pending read", flush=True)

    # A day on the southern chart can carry its explicit lack of local buoys.
    def marked(row, **checks):
        entry = json.loads(files['baja',row['file']])
        entry["pass"]["buoys"] = dict(n=0, mid=None, check="main-only") | checks
        return entry
    southern = indexes["baja"]["passes"]
    probe = marked(southern[0])
    assert not page.evaluate("j=>crossings.admits(j,false)",probe)
    # Even a successful response from the previous area must not replace the pass in view.
    with page.expect_request(lambda r: r.url.endswith(first)):
        play.tap()
    for i,row in enumerate(southern):
        southern[i] = put("baja", row["day"], marked(row), t=row["t"], seen=row["seen"])
    page.evaluate("b=>crossings.move(b)", dict(v=1, t=south))
    assert not page.evaluate("j=>crossings.admits(j,false)",probe)
    for bad in [dict(check="waiting"),dict(n=2),dict(mid=0),dict(check=None)]:
        assert not page.evaluate("j=>crossings.admits(j,true)",marked(southern[0],**bad))
    assert page.evaluate("j=>crossings.admits(j,true)",probe), "main-only Baja pass rejected"
    until(page, "()=>document.querySelector('#wbShelf .dayRow [data-day]') && !document.querySelector('#wbShelf .passHeading')")
    choose()
    assert len(held) == 1
    held.pop().fulfill(body=files["main",first], content_type="application/json")
    page.wait_for_timeout(1600)
    assert page.evaluate("crossings.sample()") == ["baja","2026-12-23",65,None,True,True]
    assert "Play passes" in play.inner_text()
    play.tap()
    verify("baja", 23, "9:00 AM", 61, 41)
    shelf.locator("[data-pass]").first.tap()
    page.wait_for_timeout(1700)
    assert page.evaluate("crossings.sample()") == ["baja","2026-12-23",65,None,True,True]
    assert "Play passes" in play.inner_text()
    def note():
        assert "No buoys here to check it." in shelf.inner_text()
        assert "buoys" not in page.locator("#stamp").inner_text().lower()
        assert shelf.locator('p').last.evaluate("e=>e.getBoundingClientRect().bottom<=e.closest('#wbShelf').getBoundingClientRect().bottom")
    note()
    print("PASS late Main response, Baja cloud mask, manual time stops playback", flush=True)

    # Save just two Baja files. Main also has an identically timed, different crossing.
    async_save = """async ([path,raw])=>{
        const c = await caches.open('example');
        await c.put(path,new Response(Uint8Array.from(atob(raw), c=>c.charCodeAt(0))));
    }"""
    for region, i in [("baja",0), ("baja",3), ("main",1)]:
        name = indexes[region]["passes"][i]["file"]
        page.evaluate(async_save,[f"data/temp-loop/{region}/{name}",base64.b64encode(files[region,name]).decode()])
    before = len(calls)
    page.evaluate("window.lost=true; dispatchEvent(new Event('offline'))")
    play.tap()
    verify("baja", 23, "9:00 AM", 61, 41)
    assert "Playing saved passes" in shelf.inner_text() and "1 of 2" in shelf.inner_text()
    verify("baja", 24, "11:00 AM", 69, 65)
    assert "2 of 2" in shelf.inner_text() and "need signal" in shelf.inner_text()
    note()
    picture('offline')
    play.tap()
    assert len(calls) == before
    page.evaluate("window.lost=false; dispatchEvent(new Event('online'))")
    shelf.locator(".dayChoices [data-day]").tap()
    until(page, "()=>!crossings.sample()[4]")
    assert 'Play passes' not in play.inner_text()
    print("PASS offline saved-only order, progress, no network, Best guess exits passes", flush=True)
    # A live pass and a saved pass must both disappear on a fresh veto.
    newest = dict(probe["pass"], day=live["day"], t=live["t"])
    feed = {"v":1, "region":"baja", "built":"2026-12-25T19:00Z", "pass":newest}
    page.route("**/data/daypass-baja.json",lambda r:r.fulfill(json=feed))
    page.evaluate("crossings.refresh()")
    shelf.locator('.dayRow [data-day=""]').tap()
    shelf.locator("[data-pass]").first.tap()
    until(page, "()=>crossings.sample()[1]==='2026-12-25'")
    note()
    assert "No buoys here to check it." in page.locator("#tbNote").text_content()
    feed.update({"pass":None, "held":[newest["t"]]})
    page.evaluate("crossings.refresh()")
    assert not page.evaluate("crossings.sample()[4]")
    choose()
    feed["held"].append(southern[1]["t"])
    page.evaluate("crossings.refresh()")
    assert not page.evaluate("crossings.sample()[4]")
    shelf.locator('.dayRow [data-day="2026-12-23"]').tap()
    assert "1:00 PM" not in shelf.locator(".dayChoices").inner_text()
    print("PASS Baja live and saved passes withdrawn after a veto",flush=True)
    # Keep the revoked row in the cached index. A new page must not need
    # the live veto again, even if both cached responses predate it.
    row = southern[1]
    row["sourceBuilt"] = "2026-12-24T06:00:00+00:00"
    feed.update({"held":[], "built":"2026-12-25T18:30Z", "pass":newest})
    page.reload(wait_until="domcontentloaded")
    page.locator('body[data-ready="1"]').wait_for()
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("b=>crossings.move(b)", dict(v=1,t=south))
    page.evaluate("window.lost=true")
    page.evaluate("crossings.refresh()")
    def offered(when):
        return page.evaluate("t=>crossings.offered(t)",when)
    old = [offered(row["t"]), offered(newest["t"])]
    page.evaluate("window.lost=false")
    feed.update(built="2026-12-25T19:01Z")
    page.evaluate("crossings.refresh()")
    approved = offered(newest["t"])
    feed.update({"built":"2026-12-25T19:00Z","held":[newest["t"]],"pass":None})
    page.evaluate("crossings.refresh()")
    after = offered(newest["t"])
    row["sourceBuilt"] = "2026-12-25T19:02:00+00:00"
    released = offered(row["t"])
    indexes["baja"]["passHeld"] = {row["t"]:"2026-12-25T19:02:00+00:00"}
    tied = offered(row["t"])
    assert (old,approved,after,released,tied) == ([False,False],True,True,True,False), (old,approved,after,released,tied)
    print("PASS Baja reopening, stale files, newer approval and veto tie",flush=True)

    assert not errors, errors
    page.close()


if __name__ == "__main__":
    fixture.BASE = sys.argv[1]
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for coverage in (0, 80, 79):
            check(browser, 390, True, coverage)
        check(browser, 390, True)
        check(browser, 320, True)
        check(browser, 390, False)
        check(browser, 320, False)
        browser.close()
