"""Offline browser check. Finish old chart reads after selecting a day on the new chart."""
import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
DAY = datetime(2026, 12, 25, 20, tzinfo=timezone.utc)
BASE = 'http://127.0.0.1:8796/'


def packed(kind, value):
    return kind + ':' + base64.b64encode(bytes([value]) * 25).decode()


def chart():
    return {
        'v': 1, 'built': DAY.isoformat(), 'asof': DAY.isoformat(),
        'grid': dict(lat0=32, lon0=-119, res=.5, nx=5, ny=5),
        'temp': packed('t8', 100), 'depth': packed('q8', 80), 'range': [58, 72],
        'days': ['2026-12-25'], 'sdays': [], 'brk': [], 'iso': [], 'contFm': [],
        'land': [[-117.5, 31.9], [-117.1, 31.9], [-117.1, 34.3], [-117.5, 34.3]],
        'rings': [], 'buoys': [], 'heads': [], 'stats': dict(src='blend', blendDay='2026-12-25'),
        'headline': dict(h1='Test chart', lede='', buoyEnd='Fri Dec 25, noon PST'),
    }


def serve(route):
    url = urlsplit(route.request.url)
    if url.netloc != urlsplit(BASE).netloc:
        return route.abort()
    path = url.path.lstrip('/')
    if path == 'data/spots.json':
        return route.fulfill(json=dict(spots=[], ports=[dict(n='Test Harbor', lat=32.67, lon=-117.45)], boundary=[]))
    if path == 'data/app.json':
        return route.fulfill(json=chart())
    # The gate uses symlinks for the web files on both builds.
    file = WEB / path
    if '..' in Path(path).parts or path.startswith('data/') or not file.is_file():
        return route.fulfill(status=404, body='')
    if path == 'app.js':
        # Expose the existing chart operations in this local page only.
        js, _ = file.read_text().rsplit('})();', 1)
        js += """
        ;window.historyTrial = {
          compare: () => { CFG.dayChange = true; shelfUI(); },
          difference: lng => changeReading({lat:33,lng}).label,
          details: lng => rdNums({lat:33,lng}, null),
          checkPaint: () => {
            const c = {x:44,y:103,z:8}, tile = changeLook({},c);
            return tile.v.some(v => v > .09 && v < .11) && tile.cloud.some(Boolean);
          },
          enableRow: () => { CFG.twentyDays = true; },
          unpacked: () => HIST.days.filter(d => d.f).length,
          currents: on => { setCurrents({grids:[]}); S.cur = on ? 'now' : 'off'; },
          panel: visible => {
            navTo = visible ? {name: 'Test', lat: 33, lon: -118} : null;
            navShow();
          },
          scale: () => [...range],
          arrive: j => chartNew({j, saved: false}),
          holding: () => dayOpen(),
          readingDay: () => tapDay({lat:33, lng:-118}),
          loadBaja,
          south: b => { setBaja(b); map.setView([27,-114],9,{animate:false}); },
          north: () => { map.setView([33,-118],9,{animate:false}); },
          baja: () => [temp(27,-114),tapDay({lat:27,lng:-114}),D.brk.length],
          reopen: () => { shelf(null); daysDrop(); return shelf('temps'); },
          loadHist, loadPast, refreshData, pickDay, curPickDay, setDay, dayUI, shelf,
          sample: () => ({
            day: dayOn()?.day || null, label: document.querySelector('#tbDays').hidden ? '' : document.querySelector('#dayLabel').textContent,   // (away on the newest water)
            temperature: temp(33, -118),
            hour: curSel?.t, currentDay: curDayNow(),
            east: curSel && pastGrids(curSel.t)['2 km']?.NU[12],
            cell: curSel && pastAt(33, -118, curSel.t)?.u,
            currentMissing: pastBad, note: shelfSays
          }),
          holders: () => [histP, pastP],
        };
      window.colorsTrial = {
        enable: () => { CFG.tempColors = true; legend(); },
        read: () => ({display: mapTempsRange(), auto: range, temp: temp(33,-118), breaks: D.brk}),
        valid: v=>validColors(v), outside: (n,t)=>outsideColors(n,t),
        set: value => { S.tempColors = value; computeRange(); legend(); },
        move: () => { map.setView([33.1,-118.1],9,{animate:false}); },
        narrow: () => { range = fitRange(Array(36).fill(65.2)); legend(); },
        dropPreset: () => {
          S.preset = 'bluefin'; apply();
          const redraw = water.redraw;
          let draws = 0;
          water.redraw = function() { draws++; return redraw.call(this); };
          try { S.preset = null; S.dBand = !S.dBand; apply(); return draws; }
          finally { water.redraw = redraw; }
        },
        fish: preset => { S.preset = preset; computeRange(); legend(); },
        older: () => { HIST={days:[{day:'2026-12-24',f:()=>62,brk:[]}]}; return setDay(0); },
        latest: () => setDay(null),
      };
        })();
        """
        return route.fulfill(content_type='application/javascript', body=js)
    return route.fulfill(path=file)


TRIAL = """async ({old, fresh, broken, fail, withPicker}) => {
    const h = historyTrial, real = window.fetch;
    const data = j => new Response(JSON.stringify(j), {status:200});
    let release, stale = true;
    const stopped = new Promise(ok => release = ok);
    window.fetch = async (input, opts) => {
        const name = String(input).split('/').pop();
        if (name === 'history.json' || name === 'pastcur.json') {
            if (!stale) return data(fresh[name]);
            await stopped;
            if (fail) throw new Error('Older chart offline');
            return data(broken ? {} : old[name]);
        }
        if (name === 'app.json') return data(fresh[name]);
        return real(input, opts);
    };
    try {
        const oldReads = [h.shelf("temps"), withPicker ? h.setDay(0) : h.loadHist(), h.loadPast()];
        stale = false;
        const change = await h.refreshData(true);
        if (!change.fresh) throw new Error('The second chart did not load');
        await Promise.all([h.loadHist(), h.loadPast()]);
        await h.pickDay('temps', '2026-12-24');
        if (!h.curPickDay('2026-12-24')) throw new Error('Missing new hour');
        const before = h.sample(), latest = h.holders();
        release();
        await Promise.all(oldReads);
        const settled = h.sample();
        h.dayUI();
        return {before, settled, after:h.sample(), same:h.holders().every((p,i)=>p === latest[i])};
    } finally { window.fetch=real; }
}"""


def payload(fresh):
    day = '2026-12-24' if fresh else '2026-12-23'
    grid = dict(name='2 km', lat0=32, lon0=-119, dlat=.5, dlon=.5, nx=5, ny=5,
                h=[int(DAY.timestamp() // 3600) - 24], u=[packed('i8', 40 if fresh else 10)],
                v=[packed('i8', 20)])
    # the newer file has an older day first: a late answer that picks by place in the list lands on the wrong day
    days = ([dict(day='2026-12-22', t=packed('t8', 30))] if fresh else []) + [dict(day=day, t=packed('t8', 120 if fresh else 50))]
    return {'history.json': dict(days=days),
            'pastcur.json': dict(v=1, step=3, grids=[grid]),
            'app.json': dict(chart(), built='2026-12-25T20:01:00Z')}


def two_asks(browser):   # the page with two asks for the first chart out, and every file of past days held
    page = browser.new_page(service_workers='block', timezone_id='America/Los_Angeles')
    held, days = [], []
    def slow(route):
        name = urlsplit(route.request.url).path.split('/')[-1]
        if name == 'app.json': held.append(route)
        elif name in ('history.json', 'pastcur.json') and None in held: route.fulfill(json=payload(True)[name])
        elif name in ('history.json', 'pastcur.json'): days.append((route, name))
        else: serve(route)
    page.route('**/*', slow)
    page.clock.set_fixed_time(DAY)
    page.add_init_script("""
        localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.portSet','1');
        localStorage.setItem('sfc.ver','"9.9.9"');
        localStorage.setItem('sfc.state',JSON.stringify({mode:'temps', ov:'temp', cur:'off', port:0}));
    """)
    page.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
    page.wait_for_function('window.historyTrial')
    page.evaluate('() => { historyTrial.refreshData(true); }')
    page.wait_for_timeout(500)
    assert len(held) == 2, len(held)
    return page, held, days


def compare_maps(browser, width, height, night):
    page = browser.new_page(viewport={"width": width, "height": height}, service_workers="block",
                            timezone_id="America/Los_Angeles", has_touch=True, is_mobile=True)
    page.set_default_timeout(6500)
    errors, files, days, held = [], {}, [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.clock.set_fixed_time(DAY)
    page.route("**/*", serve)
    for d, code in [(18, 128), (19, 126), (20, 122), (21, 117), (22, 123), (23, 123), (24, 124)]:
        day = f"2026-12-{d:02}"
        frame = dict(v=1, region="main", day=day, grid=chart()["grid"], temp=packed("t16", code),
                     brk=[], clear=74, note="Invented temperatures")
        if d != 19:
            frame["seen"] = base64.b64encode(bytes([255, 255 if d != 23 else 251, 255, 128])).decode()
        if d == 20:
            frame["seen"] = "AA=="
        raw = json.dumps(frame).encode()
        name = f"{day}.{hashlib.sha256(raw).hexdigest()[:16]}.json"
        days.append(dict(day=day, file=name, bytes=len(raw)))
        files[name] = raw

    delayed = {"2026-12-23", "2026-12-18"}

    def intercepted():
        for _ in range(100):
            if held:
                return held.pop(0)
            page.wait_for_timeout(40)
        raise AssertionError("Daily file was not requested")

    def answer(route):
        name = urlsplit(route.request.url).path.split("/")[-1]
        if name == "index.json":
            return route.fulfill(json=dict(v=1, region="main", days=days, missing=[]))
        if name[:10] in delayed:
            delayed.remove(name[:10])
            held.append(route)
            return
        route.fulfill(body=files[name], content_type="application/json")

    page.route("**/data/temp-loop/**", answer)
    page.add_init_script("""
        Object.defineProperty(navigator, "onLine", {get: () => !window.noSignal});
        for (const [k,v] of Object.entries({test:1,portSet:1,tipsSeen:1,ver:"9.9.9",
          state:{mode:'temps',ov:'temp',cur:'off',port:0,screen:'SCREEN'}})) localStorage.setItem('sfc.'+k, JSON.stringify(v));
    """.replace("SCREEN", "night" if night else "day"))
    page.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
    page.locator('body[data-ready="1"]').wait_for()
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("historyTrial.enableRow(); historyTrial.shelf('temps')")
    start = page.locator('[data-compare=start]')
    assert start.count() == 0
    page.evaluate("historyTrial.compare()")
    start.tap()
    initial = intercepted()
    page.locator('[data-side="0"]').tap()
    initial.fulfill(body=files[days[-2]["file"]])
    page.wait_for_selector(".changeKey")
    assert 'Dec 23 → Dec 24' in page.locator('.changeKey').inner_text()
    assert page.evaluate("historyTrial.difference(-118)") == "0.1°F warmer"  # 64.68 to 64.84
    assert page.evaluate("historyTrial.difference(-117.5)") == "No comparison here"
    assert "Not seen" in page.evaluate("historyTrial.details(-117.5)")
    assert "64.8°F" in page.evaluate("historyTrial.details(-117.5)")
    assert page.evaluate("historyTrial.checkPaint()")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator('[data-side="0"]').tap()

    def select(day):
        page.locator(f'[data-day="2026-12-{day}"]').tap()

    page.evaluate("window.noSignal=true")
    select(22)
    page.locator("#wbShelf [role=status]").filter(has_text="saved").wait_for()
    page.evaluate("window.noSignal=false")
    for d in (19, 20):
        select(d)
        page.locator("#wbShelf [role=status]").filter(has_text="no observation record").wait_for()
        assert page.evaluate("historyTrial.difference(-118)") == "0.1°F warmer"
    select(24)
    assert 'earlier' in page.evaluate("historyTrial.sample().note")
    select(21)
    page.locator(".changeKey").filter(has_text="Dec 21 → Dec 24").wait_for()
    assert page.evaluate("historyTrial.difference(-118)") == "1.1°F warmer"
    page.locator('[data-side="1"]').tap()
    select(22)
    page.locator(".changeKey").filter(has_text="Dec 21 → Dec 22").wait_for()
    assert page.evaluate("historyTrial.difference(-118)") == "1.0°F warmer"
    page.locator('[data-compare=exit]').tap()
    assert page.locator('.changeKey').count() == 0
    assert page.evaluate("historyTrial.sample().day") is None
    start.tap()
    page.wait_for_selector(".changeKey")
    page.locator('[data-side="0"]').tap()
    select(18)
    page.locator("#wbShelf [role=status]").filter(has_text="Reading").wait_for()
    pending = intercepted()
    page.evaluate("historyTrial.panel(true)")
    pending.fulfill(body=files[days[0]['file']])
    page.wait_for_timeout(200)
    assert page.evaluate("historyTrial.sample().day") is None and page.locator('.changeKey').count() == 0
    assert not errors, errors
    print('Observed temperature comparison passed', width, height, flush=True)
    page.close()


def day_row(browser, width, height, night):
    """Open the optional row with an invented directory, then pick a map and come back."""
    page = browser.new_page(viewport={"width": width, "height": height}, service_workers="block",
                            timezone_id="America/Los_Angeles", has_touch=True, is_mobile=True)
    page.emulate_media(reduced_motion="reduce")
    page.clock.set_fixed_time(DAY)
    page.route("**/*", serve)
    files = {}
    days = []
    for number in range(5, 25):
        if number == 21 and not night:
            continue
        day = f"2026-12-{number:02}"
        frame = dict(v=1, region="main", day=day, grid=chart()["grid"], temp=packed("t8", number),
                     brk=[], clear=74, note="Invented daily map")
        raw = json.dumps(frame).encode()
        name = f"{day}.{hashlib.sha256(raw).hexdigest()[:16]}.json"
        days.append(dict(day=day, file=name, bytes=len(raw)))
        files[name] = raw
    index = dict(v=1, region="main", days=days, missing=[] if night else ["2026-12-21"])
    index.update(passDays=["2026-12-19","2026-12-22","2026-12-23"], passes=[],
                 passRepair=[dict(day="2026-12-19", t="2026-12-19T20:00Z", seen=43,
                                  file="2026-12-19.0123456789abcdef.json", bytes=321)])
    for hour, seen in [(17,20),(18,19),(19,42),(21,63)]:
        when = f"2026-12-23T{hour}:00Z"
        one = dict(t=when,day="2026-12-23",sat="NOAA-20",seen=seen,credit="Invented",grid=chart()["grid"],
                   t16=packed("t16",125 if hour == 21 else 75))
        raw = json.dumps({"v":1,"pass":one}).encode()
        name = "2026-12-23." + hashlib.sha256(raw).hexdigest()[:16] + ".json"
        index["passes"].append(dict(t=when,day=one["day"],seen=seen,file=name,bytes=len(raw)))
        files[name] = raw
    requests = []
    held = []

    def answer(route):
        name = urlsplit(route.request.url).path.split("/")[-1]
        requests.append(name)
        if name == "index.json":
            return route.fulfill(json=index)
        if name.startswith("2026-12-17"):
            held.append(route)
            return
        if name.startswith("2026-12-20"):
            return route.fulfill(body=b"damaged")
        return route.fulfill(body=files[name], content_type="application/json")

    page.route("**/data/temp-loop/**", answer)
    page.add_init_script("""
        localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.portSet','1');
        localStorage.setItem('sfc.tipsSeen','1');
        localStorage.setItem('sfc.ver','"9.9.9"');
        localStorage.setItem('sfc.state',JSON.stringify({mode:'temps',ov:'temp',cur:'off',port:0,
            screen:NIGHT?'night':'day',nightRed:NIGHT}));
    """.replace("NIGHT", json.dumps(night)))
    page.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
    page.locator('body[data-ready="1"]').wait_for()
    page.evaluate("document.querySelector('#mapTile').click()")
    page.evaluate("historyTrial.enableRow()")
    assert not requests
    page.evaluate("historyTrial.shelf('temps')")
    assert requests == ["index.json"], requests
    row = page.locator("#wbShelf .dayRow")
    # The hot chart has its own Today control even if all 20 archived days are older.
    assert row.locator("button").count() == len(days) + 1
    assert row.locator('button').first.get_attribute('data-day') == "2026-12-05"
    if not night:
        assert not row.locator('[data-day="2026-12-21"]').count()
        assert "Dec 21" in page.locator("#wbShelf").inner_text()
    assert row.evaluate("""r => r.scrollWidth > r.clientWidth && r.lastElementChild.getBoundingClientRect().right <= r.getBoundingClientRect().right + 1""")
    if night:
        page.add_style_tag(content='#wbShelf :is(button,small,h6,p){font-size: 22px; line-height: 1.15}')
    assert page.locator("#wbShelf").evaluate("""s => s.scrollWidth <= s.clientWidth + 1 &&
        s.getBoundingClientRect().top > document.querySelector('#views').getBoundingClientRect().bottom + 20""")
    page.locator('#wbShelf [data-day="2026-12-23"]').click()
    page.locator("#wbShelf").get_by_text("74% clear", exact=False).wait_for(timeout=6000)
    found = page.evaluate("historyTrial.sample()")
    assert found["temperature"] == 57.3 and found["day"] == "2026-12-23", found
    assert len(requests) == 2 and requests[-1].startswith("2026-12-23")
    assert "Dec 23" in page.locator("#stamp").get_attribute("aria-label")
    assert "Dec 23" in page.locator("#tempsDay").inner_text()
    assert page.evaluate("historyTrial.readingDay()") == "Dec 23"
    assert page.locator("#wbShelf").evaluate("""s => s.scrollWidth <= s.clientWidth + 1 &&
        s.getBoundingClientRect().top > document.querySelector('#views').getBoundingClientRect().bottom + 70""")
    options = page.locator('#wbShelf [data-pass]')
    assert options.count() == 3, options.all_text_contents()
    assert "1:00 PM" in options.first.inner_text() and "63%" in options.first.inner_text()
    assert "20%" in options.last.inner_text()
    # With an unchanged viewport, only the first crossing falls in the chosen range.
    page.evaluate("colorsTrial.move(); colorsTrial.enable(); colorsTrial.set([64,66])")
    options.first.click()
    page.wait_for_function("() => historyTrial.readingDay().includes('1:00 PM')", timeout=5000)
    assert "1:00 PM" in page.locator("#tempsDay").inner_text()
    assert "Dec 23" in page.evaluate("historyTrial.readingDay()")
    assert "Dec 23" in page.locator("#stamp").inner_text()
    assert "1:00 PM" in page.locator("#stamp").inner_text()
    assert page.evaluate("historyTrial.sample().temperature") == 65
    warning = page.locator("#tempWarning")
    assert warning.evaluate("e => e.hidden")
    options.last.click()
    page.wait_for_function("() => historyTrial.sample().temperature === 57",timeout=4500)
    assert not warning.evaluate("e => e.hidden"), "cooler crossing needs outside-range warning"
    options.first.click()
    page.wait_for_function("() => historyTrial.sample().temperature === 65",timeout=4500)
    assert warning.evaluate("e => e.hidden"), "warmer crossing should clear warning"
    page.evaluate("colorsTrial.set(null)")
    page.locator(".dayChoices [data-day]").first.click()
    page.wait_for_function("() => historyTrial.sample().temperature === 57.3",timeout=4000)
    page.evaluate("historyTrial.pickDay('temps','2026-12-22')")
    assert "No clear pass" in page.locator("#wbShelf").inner_text()
    page.evaluate("historyTrial.pickDay('temps','2026-12-23')")
    page.locator('#wbShelf [data-day="2026-12-20"]').click()
    page.locator('#wbShelf [role="status"]').filter(has_text="Dec 20").wait_for(timeout=4000)
    assert page.evaluate("historyTrial.sample().day") == "2026-12-23"
    for day in (22, 19, 18):
        page.evaluate("d => historyTrial.pickDay('temps', d)", f"2026-12-{day}")
        assert page.evaluate("historyTrial.unpacked()") == 1
        assert page.evaluate("historyTrial.sample().day") == f"2026-12-{day}"
        if day == 19:
            shelf = page.locator("#wbShelf").inner_text()
            assert "Pass data unavailable" in shelf and "No clear pass" not in shelf, shelf
    page.locator('#wbShelf .backToday').click()
    page.locator('#wbShelf .dayRow [aria-pressed=true][data-day=""]').wait_for(timeout=4000)
    assert page.evaluate("historyTrial.sample().temperature") == 65
    assert len(requests) == 12, requests  # includes two extra crossing changes
    assert requests[2:5] == [next(p["file"] for p in index["passes"] if p["t"] == f"2026-12-23T{h}:00Z")
                             for h in (21, 17, 21)]
    assert page.evaluate("historyTrial.unpacked()") == 0
    # A slow response must never undo Back to today or leave an extra map in memory.
    with page.expect_request("**/temp-loop/main/2026-12-17.*"):
        page.evaluate("() => { window.latePick = historyTrial.pickDay('temps', '2026-12-17'); }")
    page.evaluate("historyTrial.pickDay('temps', null)")
    held[0].fulfill(body=files[next(d['file'] for d in days if d['day'] == '2026-12-17')])
    page.evaluate("window.latePick")
    assert page.evaluate("historyTrial.sample().day") is None
    assert page.evaluate("historyTrial.unpacked()") == 0
    # A late Dec 23 pass must not replace Dec 22 or leave an error on its shelf.
    pass_file = next(p["file"] for p in index["passes"] if p["t"] == "2026-12-23T21:00Z")
    pass_url = BASE + "data/temp-loop/main/" + pass_file

    def check_dec22(stage):
        state = page.evaluate("historyTrial.sample()")
        assert (state["day"], state["temperature"], state["note"]) == ("2026-12-22", 57.2, ""), (stage, state)
        assert page.evaluate("historyTrial.readingDay()") == "Dec 22", stage
        assert row.locator('[aria-pressed=true]').get_attribute("data-day") == "2026-12-22", stage
        assert page.locator('#wbShelf .dayChoices [data-day="2026-12-22"][aria-pressed=true]').is_visible(), stage
        assert "No clear pass" in page.locator("#wbShelf").inner_text(), stage
        assert not page.locator('#wbShelf [role="status"], #wbShelf [data-pass]').count(), stage
        for selector in ("#tempsDay", "#stamp"):
            label = page.locator(selector)
            for text in (label.inner_text(), label.get_attribute("aria-label") or ""):
                assert "Dec 22" in text and "Dec 23" not in text and "1:00 PM" not in text, (stage, selector, text)

    for late_result in ("success", "failure"):
        row.locator('[data-day="2026-12-23"]').click(timeout=5000)
        options.first.wait_for(timeout=5000)
        assert "1:00 PM" in options.first.inner_text()
        assert page.evaluate("historyTrial.sample().temperature") == 57.3
        pending_pass = []
        page.route(pass_url, lambda route: pending_pass.append(route), times=1)
        # Observe the actual pass click's promise. Restore the handler before the next click.
        page.locator("#wbShelf").evaluate("""el => {
            const click = el.onclick;
            window.passOutcome = 'pending';
            el.onclick = function (event) {
                el.onclick = click;
                const work = click.call(this, event);
                work.then(() => window.passOutcome = 'done', () => window.passOutcome = 'rejected');
                return work;
            };
        }""")
        with page.expect_request(pass_url, timeout=5000):
            options.first.click(timeout=5000)
        row.locator('[data-day="2026-12-22"]').click(timeout=5000)
        page.wait_for_function("() => historyTrial.sample().day === '2026-12-22'", timeout=5000)
        assert len(pending_pass) == 1 and page.evaluate("window.passOutcome") == "pending", late_result
        check_dec22("before " + late_result)
        if late_result == "success":
            pending_pass[0].fulfill(body=files[pass_file], content_type="application/json")
        else:
            pending_pass[0].abort("failed")
        page.wait_for_function("() => window.passOutcome !== 'pending'", timeout=5000)
        assert page.evaluate("window.passOutcome") == "done", late_result
        check_dec22("after " + late_result)
        page.locator("#wbShelf .backToday").click(timeout=5000)
        row.locator('[aria-pressed=true][data-day=""]').wait_for(timeout=5000)
        assert page.evaluate("historyTrial.sample().day === null && historyTrial.unpacked() === 0")
    page.evaluate("() => { delete window.passOutcome; }")
    # The map day must be selected even while the matching currents are pending.
    page.evaluate("historyTrial.currents(true)")
    delayed = []
    page.route("**/data/pastcur.json", lambda route: delayed.append(route))
    with page.expect_request("**/data/pastcur.json", timeout=6000):
        page.evaluate("() => { window.choice = historyTrial.pickDay('temps', '2026-12-23'); }")
    picked = row.locator(".on").get_attribute("data-day")
    delayed[0].fulfill(json=payload(True)["pastcur.json"])
    page.evaluate("window.choice")
    page.evaluate("historyTrial.currents(false)")
    page.evaluate("historyTrial.pickDay('temps', '2026-12-05')")
    page.evaluate("historyTrial.shelf(null)")
    page.clock.set_fixed_time(DAY + timedelta(days=2))
    page.evaluate("historyTrial.shelf('temps')")
    expired = page.evaluate("historyTrial.sample()")
    assert picked == "2026-12-23" and expired["day"] is None, (picked, expired)
    assert row.locator(".on").get_attribute("data-day") == ""
    assert "Dec 5" in expired["note"] and "latest" in expired["note"]
    page.clock.set_fixed_time(DAY)
    for count in (0, 1, 7):
        index.update(days=days[len(days)-count:], missing=[])
        page.evaluate("historyTrial.reopen()")
        assert row.locator("button").count() == count + 1
        assert f"{count} of 20 days kept" in page.locator("#wbShelf").inner_text()
    page.evaluate("historyTrial.pickDay('temps', '2026-12-23')")
    assert page.evaluate("historyTrial.sample().day") == "2026-12-23"
    page.evaluate("historyTrial.panel(true)")
    assert page.evaluate("historyTrial.sample().temperature") == 65
    assert page.locator("#wbShelf").is_hidden()
    before = len(requests)
    page.evaluate("historyTrial.pickDay('temps', '2026-12-22')")
    assert page.evaluate("historyTrial.sample().day") is None
    assert len(requests) == before
    page.evaluate("historyTrial.panel(false)")
    # Three playable dates around a damaged day, with a gap in the index.
    index.update(days=[d for d in days if d["day"][-2:] in ("19", "20", "22", "23")],
                 missing=["2026-12-21"])
    page.evaluate("historyTrial.reopen()")
    play = page.locator("#wbShelf .dayPlay")
    assert play.count() == 1
    def check_play_label(expected):
        assert play.inner_text().strip() == expected
        assert play.get_attribute("aria-label") in (None, expected)
        panel = page.locator("#wbShelf")
        for text in (panel.inner_text(), panel.aria_snapshot()):
            assert "MB" not in text and "KB" not in text, text
    check_play_label("▶︎ Play")
    assert page.evaluate("historyTrial.sample().day") is None
    scale = page.evaluate("historyTrial.scale()")
    play.click()
    for number in (19, 22, 23, 19):
        page.wait_for_function("day => historyTrial.sample().day === day", arg=f"2026-12-{number}", timeout=6500)
        assert "Stop" in play.inner_text()
        assert f"Dec {number}" in page.locator("#stamp").get_attribute("aria-label")
        assert page.evaluate("historyTrial.scale()") == scale
        assert page.evaluate("historyTrial.unpacked()") == 1
    assert "Dec 20" in page.locator("#wbShelf").inner_text()
    play.click()
    assert "Play" in play.inner_text()
    page.locator('#wbShelf .backToday').click()
    # Only two immutable files are on this phone. Offline playback must not ask for the others.
    saved = {d['file']: files[d['file']].decode() for d in days if d['day'][-2:] in ("22", "23")}
    page.evaluate("""async files => {
        const c = await caches.open('trial');
        for (const [file, body] of Object.entries(files)) await c.put('data/temp-loop/main/' + file, new Response(body));
        Object.defineProperty(navigator, 'onLine', {value: false, configurable: true});
    }""", saved)
    page.evaluate("historyTrial.reopen()")
    before = len(requests)
    check_play_label("▶︎ Play saved")
    assert "need signal" in page.locator("#wbShelf").inner_text()
    play.click()
    for number in (22, 23, 22):
        page.wait_for_function("day => historyTrial.sample().day === day", arg=f"2026-12-{number}", timeout=6000)
    assert len(requests) == before
    page.evaluate("historyTrial.panel(true)")
    assert page.evaluate("historyTrial.sample().day") is None
    page.evaluate("historyTrial.panel(false)")
    page.evaluate("delete navigator.onLine")
    page.evaluate("historyTrial.reopen()")
    play.click()
    page.wait_for_function("() => historyTrial.sample().day === '2026-12-19'", timeout=5000)
    assert page.evaluate("historyTrial.holding()")
    replacement = dict(chart(), built=(DAY + timedelta(hours=1)).isoformat(), temp=packed("t8", 110))
    assert page.evaluate("j => historyTrial.arrive(j).fresh", replacement)
    play.filter(has_text="Play").wait_for(timeout=4000)
    assert page.evaluate("historyTrial.sample().temperature") == 66
    play.click()
    page.wait_for_function("() => historyTrial.sample().day === '2026-12-19'", timeout=5000)
    page.clock.set_fixed_time(DAY + timedelta(hours=12))  # midnight Pacific
    play.filter(has_text="Play").wait_for(timeout=4500)
    assert "Dec 26" in row.inner_text()
    page.locator('#wbShelf .backToday').click()
    for age in (2, 8):
        page.clock.set_fixed_time(DAY + timedelta(days=age))
        page.evaluate("historyTrial.reopen()")
        page.evaluate("historyTrial.pickDay('temps', '2026-12-23')")
        page.locator('#wbShelf .backToday').click()
        stamp = page.locator("#stamp").inner_text()
        assert f"{age} days old" in stamp and "Dec 25" in stamp, stamp
    index.update(region="baja")
    page.evaluate("historyTrial.reopen()")
    assert "0 of 20" not in page.locator("#wbShelf").inner_text()
    assert "aren’t available" in page.locator("#wbShelf").inner_text()
    if not night:
        page.clock.set_fixed_time(DAY)
        # The southern grid is different. Neither switching regions nor a fresh
        # visit should ask for the other region's files in the background.
        page.evaluate("historyTrial.shelf(null)")
        index.update(region="main", days=days, missing=["2026-12-21"])
        grid = dict(lat0=26, lon0=-115, res=.5, nx=5, ny=5)
        today = dict(**grid, temp=packed('t15', 120), day='2026-12-24', brk=[], range=[60,78], src='MUR')
        southern = []
        for n in (22, 23, 24):
            day = f"2026-12-{n}"
            raw = json.dumps(dict(v=1, region='baja', grid=grid, day=day, temp=packed('t15', n*5),
                                  clear=None, brk=[[[-114.2,27],[-114,27.1]]],
                                  range=[61,77], source="MUR")).encode()
            name = f"{day}.{hashlib.sha256(raw).hexdigest()[:16]}.json"
            southern.append(dict(day=day, file=name, bytes=len(raw)))
            files[name] = raw
        asked = []

        def baja(route):
            name = urlsplit(route.request.url).path.split('/')[-1]
            asked.append(name)
            if name == 'index.json':
                return route.fulfill(json=dict(v=1, region='baja', days=southern, missing=[]))
            return route.fulfill(body=files[name], content_type='application/json')

        page.route("**/temp-loop/baja/**", baja)
        page.evaluate("b => historyTrial.south(b)", dict(v=1, t=today))
        assert not asked
        page.evaluate("historyTrial.shelf('temps')")
        assert asked == ['index.json'], asked
        assert 'a day behind' in page.locator('#wbShelf').inner_text()
        assert 'Dec 24' in page.locator('#tempsDay').inner_text()
        page.evaluate("historyTrial.pickDay('temps', '2026-12-23')")
        assert page.evaluate('historyTrial.baja()') == [67.25, 'Dec 23', 1]
        assert 'Baja' in page.locator('#stamp').inner_text()
        assert 'buoys' in page.locator('#wbShelf').inner_text()
        assert page.evaluate('historyTrial.scale()') == [61,77]
        page.locator('.backToday').click()
        play.click()
        for day in ('2026-12-22','2026-12-23'):
            page.wait_for_function("d=>historyTrial.sample().day === d",arg=day,timeout=5000)
            assert 'Baja' in page.locator('#stamp').inner_text()
        before = len(asked)
        page.evaluate("historyTrial.north()")
        page.locator('.dayRow [data-day="2026-12-05"]').wait_for(timeout=4000)
        assert page.evaluate("historyTrial.sample().day") is None
        assert page.evaluate("historyTrial.sample().temperature") == 66
        assert len(asked) == before
        assert "Play" in play.inner_text()
        # Main chart is unchanged. A newer southern chart must replace every
        # latest-day label, and a late older answer must not undo that change.
        older = dict(v=1, built="2026-12-23T18:00:00Z",
                     t=dict(today, day='2026-12-23', temp=packed('t15', 115)))
        newer = dict(v=1, built="2026-12-24T18:00:00Z", t=today)
        page.evaluate("b => historyTrial.south(b)", older)
        row.locator('[data-day="2026-12-23"]').wait_for()
        assert 'Dec 23' in page.locator('#tempsDay').inner_text()
        pending = []
        def maps(route):
            if not pending:
                pending.append(route)
            else:
                route.fulfill(json=newer)
        page.route("**/data/baja.json*", maps)
        with page.expect_request("**/data/baja.json*"):
            page.evaluate("window.heldBaja = historyTrial.loadBaja(true); void 0")
        page.evaluate("historyTrial.north()")
        page.evaluate("async () => {await historyTrial.loadBaja(true)}")
        page.evaluate("sfcT.map.setView([27,-114],9,{animate:false}); void 0")
        pending[0].fulfill(json=older)
        page.evaluate("async () => {await window.heldBaja}")
        after_late = page.evaluate("historyTrial.baja()")[:2]
        page.evaluate("b => historyTrial.south(b)", older)
        page.evaluate("historyTrial.reopen()")
        page.evaluate("async () => {await historyTrial.loadBaja(true)}")
        page.wait_for_timeout(300)
        label = page.locator('#tempsDay').inner_text()
        picker = page.locator('#wbShelf').inner_text()
        assert (after_late[0] == 68 and 'Dec 24' in after_late[1] and 'Dec 24' in label
                and 'latest map from Dec 24' in picker and 'a day behind' in picker), (after_late, label, picker)
    print("Day row passed", width, height, "night" if night else "day")
    page.close()


def baja_replace(browser):
    """Same Pacific day, newer Baja builds. No camera or color edits during replacement."""
    def frame(hour, degrees):
        return dict(v=1, built=f"2026-12-24T{hour:02}:00:00Z",
                    t=dict(day="2026-12-24", src="MUR", lat0=26, lon0=-115, res=.5,
                           nx=5, ny=5, temp=packed("t15", {68: 120, 59: 60}[degrees]),
                           brk=[], range=[58, 72]))

    failures = []
    # Also start cold. A warning that never appeared cannot prove the clear path.
    for sequence in ((68, 59, 68), (59, 68)):
        page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True,
                                has_touch=True, service_workers="block", timezone_id="America/Los_Angeles")
        try:
            page.set_default_timeout(6000)
            page.clock.set_fixed_time(DAY)
            page.route("**/*", serve)
            page.route_web_socket("**/*", lambda ws: ws.close())
            page.add_init_script("""
                localStorage.setItem('sfc.test','1');
                localStorage.setItem('sfc.portSet','1');
                localStorage.setItem('sfc.tipsSeen','1');
                localStorage.setItem('sfc.ver','"9.9.9"');
                localStorage.setItem('sfc.state',JSON.stringify({mode:'temps',ov:'temp',cur:'off',
                    port:0,screen:'day',legMini:true,tempColors:[65.5,70]}));
            """)
            page.goto(BASE + "index.html#map", wait_until="domcontentloaded")
            page.locator('body[data-ready="1"]').wait_for()
            page.evaluate("document.querySelector('#mapTile').click()")
            page.evaluate("historyTrial.enableRow()")
            page.evaluate("b => historyTrial.south(b)", frame(18, sequence[0]))
            page.wait_for_timeout(400)  # finish the initial moveend debounce before setting Custom
            page.evaluate("colorsTrial.enable()")
            legend = page.locator("#legend")
            legend.locator(".keystrip > i").click()
            panel = page.locator("#tempColors")
            panel.locator('[data-step="0,1"]').click()  # real setColors([66, 70])
            assert panel.locator("output").all_text_contents() == ["66.0°F", "70.0°F"]
            panel.get_by_role("button", name="Close").click()
            view = "() => { const m=sfcT.map, c=m.getCenter(); return [c.lat,c.lng,m.getZoom(),m.getBounds().toBBoxString()]; }"
            fixed = page.evaluate(view)
            assert abs(fixed[0]-27) < .002 and abs(fixed[1]+114) < .002 and fixed[2] == 9, fixed
            warning = page.locator("#tempWarning")
            observed = []
            for i, degrees in enumerate(sequence):
                if i:
                    reply = frame(18+i, degrees)
                    page.route(BASE + "data/baja.json*", lambda r: r.fulfill(json=reply), times=1)
                    with page.expect_request(BASE + "data/baja.json*"):
                        accepted = page.evaluate("async () => (await historyTrial.loadBaja(true))?.built")
                    assert accepted == reply["built"], (accepted, reply["built"])
                value, date_label, _ = page.evaluate("historyTrial.baja()")
                assert value == degrees and "Dec 24" in date_label, (value, date_label)
                assert page.evaluate("historyTrial.sample().day === null")
                assert page.evaluate(view) == fixed, "stationary view changed"
                assert page.evaluate("colorsTrial.read().display") == [66, 70]
                assert "Custom" in legend.inner_text() and "Dec 24" in page.locator("#tempsDay").inner_text()
                visible = warning.is_visible()
                if visible:
                    assert "Mostly outside your color range" in warning.inner_text()
                observed.append(visible)
            expected = [v == 59 for v in sequence]
            print("Baja Dec 24 Custom 66–70", sequence, "warning", observed, "expected", expected, flush=True)
            if observed != expected:
                failures.append((sequence, observed, expected))
        finally:
            page.close()
    assert not failures, failures


def temperature_colors(browser, width, height):
    """Check the scale returns to Auto across day changes, presets and offline reloads."""
    page = browser.new_page(viewport=dict(width=width, height=height), is_mobile=True, has_touch=True,
                            service_workers='block', timezone_id='America/Los_Angeles')
    page.clock.set_fixed_time(DAY)
    page.route('**/*', serve)
    state = dict(mode='temps', ov='temp', cur='off', port=0, nightRed=width==320,
                 screen='night' if width==320 else 'day', cvd=width==320)
    page.add_init_script("""
        if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state',JSON.stringify(STATE));
        localStorage.setItem('sfc.portSet','1'); localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.tipsSeen','1'); localStorage.setItem('sfc.ver','"9.9.9"');
    """.replace('STATE',json.dumps(state)))
    page.set_default_timeout(5000)

    def open_map():
        page.goto(BASE + "index.html#map", wait_until='domcontentloaded')
        page.locator('body[data-ready="1"]').wait_for()
        page.evaluate("document.querySelector('#mapTile').click()")
        page.evaluate("colorsTrial.move()")
        page.wait_for_timeout(500)
        page.evaluate("colorsTrial.enable()")

    open_map()
    legend = page.locator('#legend')
    legend.locator('.keystrip > i').click()
    panel = page.locator('#tempColors')
    assert panel.is_visible()
    assert panel.get_by_role('button', name='Auto').get_attribute('aria-pressed') == 'true'
    page.evaluate("colorsTrial.set([60, 70])")
    if width == 320:
        page.add_style_tag(content="#tempColors :is(button, output){font-size:22px!important}")
    assert panel.evaluate("""el=> el.scrollWidth <= el.clientWidth + 1 && [...el.querySelectorAll('button')].every(b=>{
        const box=b.getBoundingClientRect();
        return box.width>=44 && box.height>=44 && box.right<=innerWidth && b.contains(document.elementFromPoint(box.x+box.width/2,box.y+box.height/2));
    })""")
    panel.get_by_role('button', name='Auto').click()
    page.evaluate("colorsTrial.narrow()")
    original = page.evaluate("colorsTrial.read().display")
    panel.get_by_role('button', name='Custom').click()
    kept = page.evaluate("colorsTrial.read().display")
    assert panel.locator("output").all_text_contents() == ["64.25°F", "66.25°F"]
    panel.locator('[data-step="1,1"]').click()
    assert page.evaluate("colorsTrial.read().display") == [64,66.5]
    page.evaluate("colorsTrial.set([62,64.5])")
    draws = page.evaluate("colorsTrial.dropPreset()")
    assert original == kept == [64.25,66.25] and draws > 0, (original, kept, draws)
    page.evaluate("colorsTrial.set(colorsTrial.read().auto.slice())")
    assert page.evaluate("colorsTrial.dropPreset()") > 0, 'preset exit with equal Auto limits must repaint'
    panel.get_by_role('button', name='Auto').click()
    reference = page.evaluate("colorsTrial.read()")
    assert reference["auto"] == reference["display"]
    panel.get_by_role('button', name='Custom').click()
    assert page.evaluate("colorsTrial.read().display") == reference["auto"]
    assert "Custom" in legend.inner_text()
    assert "and cooler" in legend.inner_text() and "and warmer" in legend.inner_text()
    for value in (None, [], [70,60], [62,63.5], [61.2,71], ['60',70], [-100,1000]):
        assert not page.evaluate("v=>colorsTrial.valid(v)", value)
    assert page.evaluate("colorsTrial.outside(99,1000) && !colorsTrial.outside(100,1000) && !colorsTrial.outside(0,0)")
    page.evaluate("colorsTrial.set([62,64])")
    assert panel.locator('[data-step="0,1"]').is_disabled()
    panel.locator('[data-step="1,1"]').click()
    assert page.evaluate("colorsTrial.read().display") == [62,64.5]
    panel.get_by_role("button", name="Close").click()
    assert not panel.is_visible()
    assert "Mostly outside" in page.locator("#tempWarning").inner_text()
    page.evaluate("colorsTrial.fish('bluefin')")
    assert page.evaluate("colorsTrial.read().display.join() === colorsTrial.read().auto.join()")
    page.evaluate("colorsTrial.fish(null)")
    page.evaluate("colorsTrial.older()")
    assert page.evaluate("colorsTrial.read().display") == [62,64.5]
    assert page.evaluate("colorsTrial.read().temp") == 62
    page.evaluate("colorsTrial.latest()")
    assert page.evaluate("colorsTrial.read().temp") == reference["temp"]
    page.evaluate("sfcT.map.panBy([20,15],{animate:false}); void 0")
    page.wait_for_timeout(400)
    assert page.evaluate("colorsTrial.read().display") == [62,64.5]
    page.context.set_offline(True)
    open_map()
    assert page.evaluate("colorsTrial.read().display") == [62,64.5]
    assert page.locator("#tempWarning button").evaluate("""b => {
        const box=b.getBoundingClientRect();
        return b.contains(document.elementFromPoint(box.left+box.width/2,box.top+3));
    }""")
    page.locator("#tempWarning button").click()
    assert page.locator("#tempWarning").is_hidden()
    assert page.evaluate("colorsTrial.read().display.join() === colorsTrial.read().auto.join()")
    print("Temperature colors passed", width, height)
    page.close()


def main():
    failures = []
    fresh_hour = (int(DAY.timestamp() // 3600) - 24) * 3600000
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--disable-background-networking'])
        baja_replace(browser)
        temperature_colors(browser, 390, 844)
        temperature_colors(browser, 320, 568)
        compare_maps(browser, 390, 844, False)
        compare_maps(browser, 320, 568, True)
        day_row(browser, 390, 844, False)
        day_row(browser, 320, 568, True)
        for kind in ('loaded', 'failed', 'malformed', 'waiting for selection'):
            page = browser.new_page(service_workers='block', timezone_id='America/Los_Angeles')
            page.route('**/*', serve)
            page.clock.set_fixed_time(DAY)
            page.add_init_script("""
                localStorage.setItem('sfc.test','1');
                localStorage.setItem('sfc.portSet','1');
                localStorage.setItem('sfc.ver','"9.9.9"');
                localStorage.setItem('sfc.state',JSON.stringify({mode:'temps', ov:'temp', cur:'off', port:0}));
            """)
            page.goto(BASE + 'index.html#map', wait_until='domcontentloaded')
            page.locator('body[data-ready="1"]').wait_for()
            result = page.evaluate(TRIAL, dict(old=payload(False), fresh=payload(True),
                                              broken=kind == 'malformed', fail=kind == 'failed',
                                              withPicker=kind == 'waiting for selection'))
            before = result['before']
            print(kind, result['after'], flush=True)
            assert before['day'] == before['currentDay'] == '2026-12-24'
            assert before['label'] == 'Dec 24' and before['hour'] == fresh_hour
            assert before['temperature'] == 67 and before['east'] == 40 and before['cell'] == .4
            page.close()
            if result['settled'] != before or before != result['after'] or not result['same']:
                failures.append(kind)
        # The same two asks, and a day picked in between. A newer build: back to the newest water, its label with it. The same build again, or an older one
        # from a server that is behind: the chart that's up stays, and so does the day, with its own label and water
        for built, newer in (('2026-12-25T20:01:00Z', True), (chart()['built'], False), ('2026-12-25T19:59:00Z', False)):
            page, held, days = two_asks(browser)
            held[0].fulfill(json=chart())
            page.locator('body[data-ready="1"]').wait_for()
            page.evaluate('() => { historyTrial.setDay(0); }')
            page.wait_for_timeout(300)
            for route, name in days: route.fulfill(json=payload(False)[name])
            page.wait_for_timeout(300)
            picked = page.evaluate('() => historyTrial.sample()')
            assert picked['day'] == '2026-12-23' and picked['temperature'] == 60, picked
            held[1].fulfill(json=dict(chart(), built=built, temp=packed('t8', 100 if built == chart()['built'] else 140)))
            page.wait_for_timeout(700)
            now = page.evaluate('() => historyTrial.sample()')
            page.evaluate('() => historyTrial.setDay(null)')
            latest = page.evaluate('() => historyTrial.sample()')
            print('a day picked between two first charts', now, latest, flush=True)
            if newer and (now['day'] is not None or now['label'] or now['temperature'] != latest['temperature'] or latest['temperature'] <= 67): failures.append('a day between two first charts ' + built)
            if not newer and (now != picked or latest['day'] is not None or latest['temperature'] != 65): failures.append('a day between two first charts ' + built)
            page.close()
        # Weak signal: Refresh is tapped before the first chart is in, so two asks for it are out. The days are asked for once the first answers.
        page, held, days = two_asks(browser)
        held[0].fulfill(json=chart())
        page.locator('body[data-ready="1"]').wait_for()
        page.evaluate('() => { historyTrial.shelf("temps"); historyTrial.loadPast(); }')
        page.wait_for_timeout(300)
        held[1].fulfill(json=chart())
        page.wait_for_timeout(700)
        for route, name in days: route.fulfill(json=payload(True)[name])
        held.append(None)   # from here on the files answer at once
        page.wait_for_timeout(500)
        got = page.evaluate('async () => [historyTrial.sample().note, !!await historyTrial.loadHist(), !!await historyTrial.loadPast()]')
        print('two first charts', got, flush=True)
        if got != ['', True, True]: failures.append('two first charts')
        browser.close()
    assert not failures, failures


if __name__ == '__main__':
    main()
