"""Offline browser check. Finish old chart reads after selecting a day on the new chart."""
import base64
from datetime import datetime, timezone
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
          loadHist, loadPast, refreshData, pickDay, curPickDay, setDay, dayUI, shelf,
          sample: () => ({
            day: dayIdx == null ? null : HIST.days[dayIdx]?.day, label: document.querySelector('#tbDays').hidden ? '' : document.querySelector('#dayLabel').textContent,   // (away on the newest water)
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


def main():
    failures = []
    fresh_hour = (int(DAY.timestamp() // 3600) - 24) * 3600000
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--disable-background-networking'])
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
