"""Go To descriptions with an offline coastline and simulated GPS. No map services."""
import json
import os
import re
from pathlib import Path
from playwright.sync_api import sync_playwright
import test_goto_note as phone

DANA = (33.459, -117.699)
BAY = (32.7125, -117.23)
CAT = (33.32, -118.52)
BANK = (33.40089, -118.00555)
CLEMENTE = (32.90, -118.70)
CASES = [
    (DANA, CAT, 'Catalina Island'),
    (DANA, BANK, ''),
    (DANA, CLEMENTE, 'San Clemente Island'),
    (BAY, CLEMENTE, 'the mainland and San Clemente Island'),
    (BAY, (32.87, -117.30), 'the mainland'),
    ((33.607, -117.90), BANK, ''),
    ((33.2085, -117.394), BANK, ''),
    ((32.41, -117.20), (32.405, -117.32), 'land'),
    ((31.80, -116.74), (31.805, -116.87), 'land'),
]


def expected(label):
    if not label:
        return phone.NOTE
    return f'This straight line crosses {label}. It can also cross rocks or shallow water.'


def select(p, dest, name='Blue Rock'):
    requests = []
    capture = lambda r: requests.append(r.url)
    p.evaluate("([lat,lon,s])=>sfcT.short.open({lat,lon,n:s,s})", [*dest, name])
    p.wait_for_selector('#goIt', state='attached')
    p.wait_for_timeout(400)  # let the existing map finish requesting its tiles
    p.on('request', capture)
    p.evaluate("document.querySelector('#goIt').click()")
    p.wait_for_selector('#navbar')
    p.wait_for_timeout(300)
    p.remove_listener('request', capture)
    # Existing chart imagery is requested when the map moves. All such requests
    # are aborted by the offline fixture. The note must need no extra resource.
    imagery = ('https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/',
               'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/')
    # Opening Go To also reveals the existing toolbar icons from home.css.
    icons = {phone.origin + 'icons/ui/' + key + '-96.webp' for key in (
        'layers', 'locate', 'mark', 'catch', 'temps', 'chart', 'wind',
        'satellite', 'groups', 'spot', 'tripplan', 'fishing', 'settings')}
    extra = [url for url in requests if not url.startswith(imagery) and url not in icons]
    assert not extra, extra
    assert p.inner_text('#navName') == name


def scene(b, dest, scale=100):
    old = phone.start
    phone.start = lambda p, *_: select(p, dest)
    try:
        return phone.setup(b, scale=scale)
    finally:
        phone.start = old


def longest(b):
    # A layout fixture only. Keep the real markup and use the longest approved
    # label without inventing a route across that island.
    c, p, errors = scene(b, CLEMENTE, scale=200)
    try:
        phone.fix(p, *BAY)
        assert p.inner_text('#straight').strip() == expected('the mainland and San Clemente Island')
        for theme in ('sun', 'night'):
            p.evaluate("s => document.querySelector('#screenMode [data-screen='+s+']').click()", theme)
            for w, h in ((320, 568), (568, 320)):
                p.set_viewport_size(dict(width=w, height=h))
                p.wait_for_timeout(300)
                p.evaluate("""() => {
                  document.querySelector('#straight strong').textContent =
                    'This straight line crosses the mainland and Santa Barbara Island.';
                  document.querySelector('#straight').style.letterSpacing = '.025em';
                }""")
                p.wait_for_timeout(160)
                assert p.inner_text('#straight').strip() == expected('the mainland and Santa Barbara Island')
                hidden = p.evaluate(phone.CHECK, True)
                assert not hidden, (theme, w, hidden)
                assert 'Gale' in p.inner_text('#stamp') and not errors, errors
                print('PASS longest name reachable at 200%', theme, w)
    finally:
        c.close()


def main():
    coast = json.loads((phone.web/'data/chart.json').read_text(encoding='utf8'))
    # The list order can change whenever the chart is rebuilt.
    centers = [(33.389, -118.454), (32.919, -118.479), (34.019, -119.725),
               (33.966, -120.109), (34.045, -120.379), (33.250, -119.506),
               (33.476, -119.037), (34.010, -119.426), (34.006, -119.393),
               (34.015, -119.369)]
    matches = {center: [] for center in centers}
    for i, ring in enumerate(coast['rings']):
        xs, ys = zip(*ring)
        for lat, lon in centers:
            if abs((max(xs)+min(xs))/2-lon) <= .01 and abs((max(ys)+min(ys))/2-lat) <= .01:
                matches[lat, lon].append(i)
    assert all(len(ids) == 1 for ids in matches.values()), matches
    assert len({ids[0] for ids in matches.values()}) == len(centers), matches
    print("PASS all ten island centers match the offline chart")
    phone.chart.update(land=coast['land'], rings=coast['rings'])
    phone.chart['grid'].update(lat0=31.5, lon0=-119.5, res=.01)
    phone.data['chart'] = coast
    failures = []
    out = os.getenv('LINE_SHOTS')
    with sync_playwright() as pw:
        b = phone.launch(pw)
        longest(b)
        for i, (a, dest, label) in enumerate(CASES, 1):
            c, p, errors = scene(b, dest)
            try:
                assert p.inner_text('#straight').strip() == phone.NOTE
                phone.fix(p, *a)
                p.wait_for_timeout(360)
                actual = p.inner_text('#straight').strip()
                print(i, actual)
                if out and i in (1, 2):
                    p.screenshot(path=Path(out)/('catalina.png' if i == 1 else 'general.png'), scale='device')
                if not label:
                    assert not re.search(r'\b(clear|safe|checked|no land)\b', p.inner_text('#navbar'), re.I)
                if actual != expected(label) or errors:
                    failures.append((i, actual, expected(label), errors))
                assert p.is_visible('#navEnd') and 'Gale' in p.inner_text('#stamp')
                assert p.evaluate('said') == [phone.NOTE]
                if i == 1:
                    phone.fix(p, *a, acc=180)
                    p.wait_for_timeout(120)
                    assert p.inner_text('#straight').strip() == phone.NOTE
            finally:
                c.close()
        c, p, errors = scene(b, CLEMENTE)
        try:
            phone.fix(p, *BAY)
            assert p.inner_text('#straight').strip() == expected('the mainland and San Clemente Island')
            p.clock.set_fixed_time(phone.time + phone.dt.timedelta(minutes=30))
            phone.fix(p, 32.68, -117.31)
            assert p.is_visible('#straightMark')
            phone.tap(p, '#straightMark')
            assert p.inner_text('#straight').strip() == expected('San Clemente Island')
            phone.fix(p, *BAY, age=12000)
            if p.inner_text('#straight').strip() != expected('San Clemente Island'):
                failures.append(('older GPS after rounding Point Loma', p.inner_text('#straight')))
            phone.fix(p, *BAY, age=75000)
            assert 'minute old' in p.inner_text('#navbar') and p.inner_text('#straight').strip() == phone.NOTE
            phone.fix(p, 32.68, -117.31)
            if p.is_hidden('#straight'):
                phone.tap(p, '#straightMark')
            assert p.inner_text('#straight').strip() == expected('San Clemente Island')
            p.reload(wait_until='domcontentloaded')
            p.wait_for_selector('#navbar')
            phone.fix(p, 32.68, -117.31)
            phone.tap(p, '#straightMark')
            assert p.inner_text('#straight').strip() == expected('San Clemente Island')
            select(p, BANK, 'Seaward')
            assert p.inner_text('#straight').strip() == phone.NOTE
            p.wait_for_timeout(1300)
            phone.tap(p, '#navAskDo')
            assert p.inner_text('#navName') == 'Blue Rock'
            if p.is_visible('#straightMark') and p.is_hidden('#straight'):
                phone.tap(p, '#straightMark')
            assert p.inner_text('#straight').strip() == expected('San Clemente Island')
            assert not errors, errors
            print('PASS movement, disclosure reopen, reload, replacement and Undo')
        finally:
            c.close()
        # Exactly following a straight shoreline gives no evidence of crossing it.
        edge = [[-117.8, 33.25], [-117.6, 33.25], [-117.6, 33.3], [-117.8, 33.3], [-117.8, 33.25]]
        phone.chart.update(land=edge, rings=[])
        phone.data['chart'] = phone.chart
        for u, v in [(-117.9, -117.5), (-117.5, -117.9)]:
            c, p, errors = scene(b, (33.25, v))
            try:
                phone.fix(p, 33.25, u)
                if p.inner_text('#straight').strip() != phone.NOTE or errors:
                    failures.append(('shoreline only', u, v, p.inner_text('#straight'), errors))
            finally:
                c.close()
        phone.chart.update(land=[], rings=[])
        phone.data.pop('chart')
        c, p, errors = scene(b, CAT)
        try:
            phone.fix(p, *DANA)
            assert p.inner_text('#straight').strip() == phone.NOTE and not errors, errors
            print('PASS no coastline')
        finally:
            c.close()
        b.close()
    assert not failures, failures


if __name__ == '__main__':
    main()
