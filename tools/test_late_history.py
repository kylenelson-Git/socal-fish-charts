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
    index.update(passDays=["2026-12-22","2026-12-23"], passes=[])
    for hour, seen in [(17,20),(18,19),(19,42),(21,63)]:
        when = f"2026-12-23T{hour}:00Z"
        one = dict(t=when,day="2026-12-23",sat="NOAA-20",seen=seen,credit="Invented",grid=chart()["grid"],
                   t16=packed("t16",125))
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
    options.first.click()
    page.wait_for_function("() => historyTrial.readingDay().includes('1:00 PM')", timeout=5000)
    assert "1:00 PM" in page.locator("#tempsDay").inner_text()
    assert "Dec 23" in page.evaluate("historyTrial.readingDay()")
    assert "Dec 23" in page.locator("#stamp").inner_text()
    assert "1:00 PM" in page.locator("#stamp").inner_text()
    assert page.evaluate("historyTrial.sample().temperature") == 65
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
    page.locator('#wbShelf .backToday').click()
    page.locator('#wbShelf .dayRow [aria-pressed=true][data-day=""]').wait_for(timeout=4000)
    assert page.evaluate("historyTrial.sample().temperature") == 65
    assert len(requests) == 10, requests
    assert page.evaluate("historyTrial.unpacked()") == 0
    # A slow response must never undo Back to today or leave an extra map in memory.
    with page.expect_request("**/temp-loop/main/2026-12-17.*"):
        page.evaluate("() => { window.latePick = historyTrial.pickDay('temps', '2026-12-17'); }")
    page.evaluate("historyTrial.pickDay('temps', null)")
    held[0].fulfill(body=files[next(d['file'] for d in days if d['day'] == '2026-12-17')])
    page.evaluate("window.latePick")
    assert page.evaluate("historyTrial.sample().day") is None
    assert page.evaluate("historyTrial.unpacked()") == 0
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
    assert "about" in play.inner_text() and "Play" in play.inner_text()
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
    assert "Play saved" in play.inner_text() and "need signal" in page.locator("#wbShelf").inner_text()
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


def main():
    failures = []
    fresh_hour = (int(DAY.timestamp() // 3600) - 24) * 3600000
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--disable-background-networking'])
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
