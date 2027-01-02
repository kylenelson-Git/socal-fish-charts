"""Pacific civil dates at both clock changes. Invented port, tide events and cases only."""
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from test_late_history import chart

WEB = Path(__file__).resolve().parents[1] / 'web'
BASE = 'http://127.0.0.1:7067/'

HOOK = """
;window.calendarCheck = async (prior) => {
  const now = Date.now(), day = laDay(new Date()), id = 'mock';
  const key = 'tg.' + id + '.' + prior.replace(/-/g, '');
  tideMem[key] = [[now-36e5, -1, 0], [now+36e5, 3, 1]];
  const has = await tideHere(id, now);
  const events = await tideEvents(id, now).catch(()=>null);
  const tide = events && tideFrom({name:'Test',id}, events, now);
  const results = {day, prior:landDayName(prior), current:landDayName(day),
    earlier:landDayName(dayFrom(prior,-1)), has, ft:tide?.ft, tideKey:tideFor,
    refresh:tideDue()};
  delete tideMem[key];
  return results;
};
window.clockCheck = () => {
  const time = t => fmtClock.format(new Date(t)).replace(/\\s/g,' ');
  const season = (name,t) => seasonIssue(name,new Date(t))?.k || null;
  const rise = ['13','14','15'].map(d=>sunTimes(dayNoon('2027-03-'+d),32.67,-117.45).rise);
  const transition = ['2027-03-14T09:59Z','2027-03-14T10:00Z'];
  const [a,b] = transition.map(Date.parse);
  const td = tideFrom({name:'Test',id:'mock'},[[a,-1,0],[b,3,1]],a+30000);
  return {
    clock: transition.map(time), midpoint:td.ft, remaining:td.next.t-a,
    rise:rise.map(t=>[laDay(t), +laParts(t).hour, +t]),
    closed:['2027-01-01T07:59:59Z','2027-01-01T08:00Z','2027-03-01T07:59:59Z',
      '2027-03-01T08:00Z'].map(t=>season('Sheephead',t)),
    change:['2027-04-03T06:59:59Z','2027-04-03T07:00Z'].map(t=>season('Chinook salmon',t)),
    overnight:tripSeason('Sheephead',dayNoon('2026-12-31'),dayNoon('2027-01-01'))?.late
  };
};
"""


def serve(route):
    u = urlsplit(route.request.url)
    if u.netloc != urlsplit(BASE).netloc:
        return route.abort()
    name = u.path.lstrip('/') or 'index.html'
    if name == 'data/spots.json':
        return route.fulfill(json=dict(spots=[], ports=[dict(n='Test', lat=32.67, lon=-117.45,
                                   tide=['mock','Test'])], boundary=[]))
    if name == 'data/app.json':
        return route.fulfill(json=chart())
    if name == 'app.js':
        js, tail = (WEB / name).read_text(encoding='utf-8').rsplit('})();', 1)
        return route.fulfill(body=js+HOOK+'})();'+tail, content_type='application/javascript')
    f = WEB / name
    if not name.startswith('data/') and f.is_file() and f.resolve().is_relative_to(WEB.resolve()):
        return route.fulfill(path=f)
    return route.fulfill(status=404, body='')


def check(browser, zone):
    page = browser.new_page(timezone_id=zone, service_workers='block')
    page.route('**/*', serve)
    page.add_init_script("""for (const [k,v] of Object.entries({test:1,portSet:1,tipsSeen:1,ver:'9.9.9',
        state:{port:0,screen:'day'}})) localStorage.setItem('sfc.'+k,JSON.stringify(v));""")
    failures = []
    for stamp, day, prior in [
            ('2027-03-15T06:59:59Z','2027-03-14','2027-03-13'),
            ('2027-03-15T07:00:00Z','2027-03-15','2027-03-14'),
            ('2027-11-08T07:30:00Z','2027-11-07','2027-11-06'),
            ('2027-11-08T08:00:00Z','2027-11-08','2027-11-07')]:
        page.clock.set_fixed_time(datetime.fromisoformat(stamp.replace('Z','+00:00')))
        page.goto(BASE, wait_until='domcontentloaded')
        page.wait_for_function("()=>window.calendarCheck && document.body.dataset.ready==='1'", timeout=10000)
        got = page.evaluate('d=>window.calendarCheck(d)', prior)
        if not (got['day'] == day and got['current'] == 'Today' and got['prior'] == 'Yesterday'
                and got['earlier'] != 'Yesterday' and got['has'] and got.get('ft') == 1
                and got['tideKey'] == 'tide.mock.'+prior.replace('-','') and not got['refresh']):
            failures.append((stamp,got))
    c = page.evaluate('clockCheck()')
    assert c['clock'] == ['1:59 AM','3:00 AM'] and c['midpoint'] == 1 and c['remaining'] == 60000, c
    assert c['closed'] == [None,'closed','closed',None] and c['overnight'], c
    assert c['change'] == ['closed','unconfirmed'], c
    rise = c['rise']
    assert [r[0] for r in rise] == ['2027-03-13','2027-03-14','2027-03-15'], rise
    assert rise[1][1] == rise[0][1] + 1 and all(23.9 < (y[2]-x[2])/3600000 < 24.1
                                               for x,y in zip(rise,rise[1:])), rise
    page.close()
    return failures


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for zone in ('America/Los_Angeles', 'Asia/Tokyo'):
            failures = check(browser, zone)
            assert not failures, failures
            print('PASS Pacific dates, local midnight rules, tides and sunrise on',zone)
        browser.close()
