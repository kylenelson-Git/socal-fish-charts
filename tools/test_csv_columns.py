"""Run python3 tools/test_csv_columns.py with Playwright and Chromium, offline."""

import re
import shutil
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1] / 'web'


def production():
    src = (WEB / 'app.js').read_text(encoding='utf-8')

    def block(first, after):
        start = src.index('\n' + first)
        return src[start:src.index('\n' + after, start + 1)]

    return '\n'.join([
        *re.findall(r'^const (?:inBox|nOf|esc) = .*$', src, re.M),
        block('const dmStr =', 'function download('),
        block('const xmlFileText =', 'const gpxWrap ='),
        block('const LATR =', 'async function unzipKml('),
        block('const BTAGS =', 'const markDesc ='),
        block('function spotPlan(', 'function asRoom('),
        block('async function importGpx(', "$('#navImport').onclick"),
        block('function asForget(', '// ---------- spots from a screenshot'),
        block('let asRun =', 'async function readShots('),
        block('async function importAny(', 'if (marks.length < 5)'),
    ])


# Keep the file chooser, import, card, warning, Add and deduplication paths.
# Stand in for storage, map movement and unrelated controls.
HTML = """
<div id="addSpots" hidden><div class="lf-head"></div><button class="aspick" id="asFile">Pick</button>
<textarea id="asText"></textarea><ol id="asList"></ol><button id="asAdd">Add</button></div>
""" + ''.join(f'<div id="{i}"></div>' for i in
              'legend asCheck asFound asMiss mineAdd asClose asBusy asNoOcr'.split())
HARNESS = """
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const messages = [], toast = t => messages.push(t), marks = [], TYPES = {}, S = {};
const routes = [], tracksReady = Promise.resolve(), unsaved = new Set();
const noop = () => {}, keep = () => true, keptCheck = noop, drawMarks = noop, drawSaved = noop;
const renderMine = noop, fitTo = noop, sheet = noop, optShow = noop, asMiss = noop, asKeys = noop;
const map = {hasLayer: () => true, removeLayer: noop}, asShow = noop;
function reset() {
    marks.length = messages.length = asLater.length = 0;
    $('#mineAdd').click();
}
function result() {
    return {saved: marks.slice(), messages: messages.slice(),
            review: [...$('#asList').children].map(el => el.innerText),
            found: $('#asFound').textContent};
}
async function read([kind, text]) {
    reset();
    if (kind === 'paste') {
        $('#asText').value = text;
        $('#asText').dispatchEvent(new Event('input'));
    } else await importMany([new File([text], 'sample.' + kind)]);
    const r = result();
    if (kind === 'paste' && !r.review.some(s => s.includes('Hard to read'))) {
        $('#asAdd').click();
        r.saved = marks.slice();
    }
    return r;
}
Object.assign(window, {read, reset, result});
"""


def tables():
    for i, (d, m, s, e, n, t) in enumerate([
        (34, 12, 18, 120, 40, 36), (33, 15, 21, 118, 36, 33),
        (32, 18, 24, 117, 32, 30), (29, 21, 27, 115, 28, 27), (24, 24, 30, 112, 24, 24),
    ]):
        name = 'Sample' + chr(65+i)
        a, b = f'{d}°{m}′', f'{e}°{n}′'
        coord = d + m/60 + s/3600, -(e + n/60 + t/3600)
        dm = d + m/60, -(e + n/60)
        header = 'name,lat,NS,secondsN,lon,EW,secondsW'
        row = f'{name},{a},N,{s},{b},W,{t}'

        def case(h, r, want=coord, sep=',', label=name):
            return (h + '\r\n' + r).replace(',', sep), label, want

        yield case(header, row)
        yield case('\ufeff' + header.upper(), row, sep=';')
        yield case(header, row.replace('°', ' ').replace('′', ''), sep='\t')
        yield case('nombre,latitud,NS,segundosN,longitud,EO,segundosO', row.replace(',W,', ',O,'), sep=';')
        yield case('NOMBRE,LATITUD,N/S,SEG N,LONGITUD,E/O,SEG O', row.replace(',W,', ',Oeste,'))
        yield case('name,Latitude (° ′),N/S,SEC_N (″),Longitude (° ′),E/W,SEC_W (″)', row)
        yield case('name,lat,NS,lat sec,lon,EW,lon sec', row + '″')
        yield case('name,lat,NS,seconds (N),lon,EW,seconds (W)', row, sep=';')
        yield case('name,lat,N/S,seconds,lon,E/W,seconds', row)
        yield case('name,lat,sec,lon,sec', f'{name},{a}N,{s},{b}W,{t}')
        yield case('name,lat,lon,secondsW,secondsN', f'{name},{a},-{b},{t},{s}')
        yield case('title,long,lat,seconds latitude,seconds longitude', f'{name},-{b},{a},{s},{t}')
        yield case('name,lat,min,sec,lon,min,sec', f'{name},{d},{m},{s},{e},{n},{t}')
        yield case('name,lat deg,lat min,lat sec,lon deg,lon min,lon sec', f'{name},{d},{m},{s},-{e},{n},{t}')
        yield case('nombre,latitud (grados),minutos N,segundos N,longitud (grados),minutos O,segundos O',
                   f'{name},{d},{m},{s},{e},{n},{t}', sep=';')
        yield case('name,latitude,minutesN,longitude,minutesW', f'{name},{d},{m}.5,{e},{n}.25',
                   (d + (m+.5)/60, -(e + (n+.25)/60)))
        yield case(header, f'{name},{a},N,0,{b},W,59.99', (dm[0], dm[1]-59.99/3600))
        yield case(header, f'{name},{a},N,"{s},5",{b},W,"{t},25"', (coord[0]+.5/3600, coord[1]-.25/3600))
        yield case(header + ',note', f'"{name}, East",{a},N,{s},{b},W,{t},"blue, green"', label=name+', East')
        yield case('name,lat,Minimum depth,lon,Sector', f'{name},{a},{s},{b},{t}', dm)
        yield case('name,lat,SECTOR,lon,MINIMUM DEPTH (ft)', f'{name},{a},{s},{b},{t}', dm, ';')
        yield case('name,lat,Section,lon,Minutes underway', f'{name},{a},{s},{b},{t}', dm)
        yield case('name,lat,lon,Sector,Minimum depth', f'{name},{a},{b},{s},{t}', dm)
        yield case(header + ',Sector,Minimum depth', row + ',22,39')
        yield case('name,lat,NS,secondsN,lon,EW,Sector', row, (coord[0], dm[1]))
        yield case('name,lat,NS,Sector,lon,EW,secondsW', row, (dm[0], coord[1]))
        yield case(header, row.replace(a, f'{d}°{m}.5′'), 'check')
        yield case(header, row.replace(b, f'{e}°{n}.0′'), 'check')
        yield case(header, row.replace(a, f'{d}.1234'), 'check')
        yield case(header + ',secN', row + ',1', 'check')
        yield case(header, row.replace(f',N,{s},', ',N,60,'), 'omit')
        yield case(header, row.replace(f',W,{t}', ',W,60.1'), 'omit')
        yield case(header, row.replace(f',W,{t}', ',W,123'), 'omit')
        yield case(header, row.replace(f',N,{s},', ',N,-1,'), 'omit')
        yield case(header, row.replace(f',W,{t}', ',W,5 ft'), 'omit')
        yield case(header, row.replace(',W,', ',E,'), 'omit')
        yield case(header, row.replace(',N,', ',S,'), 'omit')
        yield case(header, row.replace(a, f'{d}°60′'), 'omit')
        yield case(header, row.replace(f',N,{s},', ',N,,'), 'omit')
        yield case(header, row + ',17', 'omit')


def more_tables():
    row = 'Test,29°21′,N,27,115°28′,W,18'
    pos = 29 + 21/60 + 27/3600, -(115 + 28/60 + 18/3600)
    for north, west in [
        ('secondsN (s)', 'secondsW (s)'), ('sec lat [sec]', 'sec lon [sec]'),
        ('Latitude seconds (arcsec)', 'Longitude seconds (arcsec)'),
        ('Segundos de latitud (″)', 'Segundos de longitud (″)'),
        ('lat ″', 'lon ″'), ('N arcseconds', 'W arcseconds'),
        ('Lat Sec (N)', 'Lon Sec (W)'), ('N seconds', 'W seconds'),
        ('Seconds N ″', 'Seconds W ″'), ('sec of lat', 'sec of lon'),
        ('sec lat (N)', 'sec lon (W)'), ('Seconds (N) ″', 'Seconds (W) ″'),
    ]:
        yield f'name,lat,NS,{north},lon,EW,{west}\n{row}', 'Test', pos
    header = 'name,lat,NS,secondsN,lon,EW,secondsW\n'
    yield header + row.replace('29°', '29″°'), 'Test', 'omit'
    yield header + row.replace(',27,', ',27.0.1,'), 'Test', 'omit'
    yield header + row.replace('29°', '29 grados ').replace('115°', '115 grados '), 'Test', pos
    yield header + row.replace(',27,', ',27 segundos,').replace(',18', ',18 sec.'), 'Test', pos
    yield header + row.replace('W,18', 'O,18'), 'Test', pos
    yield header + row.replace('N,27', 'S,27'), 'Test', 'omit'
    yield header + row.replace('N,27', 'N,27.0'), 'Test', pos
    yield header + row.replace('N,27', 'N,+27'), 'Test', 'omit'
    yield header + row.replace('29°21′', '29°21′12″'), 'Test', 'check'
    yield header.replace('secondsN', 'secondsS') + row, 'Test', 'check'
    yield header.replace('secondsN', 'secondsN1') + row, 'Test', 'check'
    yield header.replace('secondsN', 'LatS') + row, 'Test', 'check'
    yield header.replace('secondsN', 'sec N°') + row, 'Test', 'check'
    yield header.replace('secondsW', 'secondsE') + row, 'Test', 'check'
    yield header.replace('secondsW', 'secondsW (unknown)') + row, 'Test', 'check'
    yield header.replace('lon', 'lon (East)') + row, 'Test', 'omit'
    yield header.replace('lat', 'lat (South)') + row, 'Test', 'omit'
    yield header.replace('secondsN', 'sec N [arcsec]') + row.replace('N,27', 'N,60'), 'Test', 'omit'

    # Separate degrees, minutes and fractional seconds. A direction may sit on
    # either side of an axis, with or without punctuation.
    pos = 29 + 11/60 + 30.5/3600, -(115 + 22/60 + 36.5/3600)
    for north, west in [
        ('Lat_N_Sec', 'Lon_W_Sec'), ('lat (N) sec', 'lon (W) sec'),
        ('Lat (N) Seconds', 'Lon (W) Seconds'), ('Lat N Sec', 'Lon W Sec'),
        ('N Latitude Seconds', 'W Longitude Seconds'),
        ('Latitude (N) seconds', 'Longitude (W) seconds'),
        ('Latitude (N) Seconds (″)', 'Longitude (W) Seconds (″)'),
        ('Segundos de latitud norte', 'Segundos de longitud oeste'),
        ('lat decimal seconds', 'lon decimal seconds'), ('lat dec sec', 'lon dec sec'),
        ('lat sec decimal', 'lon sec decimal'), ('LatSecN.', 'LonSecW.'),
    ]:
        yield f'Name,lat,lat min,{north},lon,lon min,{west}\nTest,29,11,30.5,115,22,36.5', 'Test', pos
    for north, west in [
        ('Lat seconds N/S', 'Lon seconds E/W'), ('lat sec N/S', 'lon sec E/W'),
        ('LatSec_N/S', 'LonSec_E/W'), ('lat.sec.d', 'lon.sec.d'),
        ('lat (South) seconds', 'lon (East) seconds'), ('lat_W_sec', 'lon_N_sec'),
        ('LatSec (DD)', 'LonSec (DD)'),
    ]:
        yield f'Name,lat,lat min,{north},lon,lon min,{west}\nTest,29,11,30.5,115,22,36.5', 'Test', 'check'
    for heading in ['lat [South],lon', 'lat,lon [East]', 'lat [S],lon', 'lat,lon [E]',
                    'latitud [sur],longitud', 'latitud,longitud [este]']:
        yield f'Name,{heading}\nTest,29.111,115.222', 'Test', 'omit'
    yield 'Name,lat [N],lon [W],Sector,Minimum depth\nTest,29.111,115.222,4,9', 'Test', (29.111, -115.222)
    yield 'Name,lat,lat min,Lat_N_Sec,lon,lon min,Lon_W_Sec\nTest,29,11,60,115,22,36.5', 'Test', 'omit'


def correct(r, name, want):
    if want == 'omit':
        return not r['saved'] and not r['review'] and ('left out' in str(r['messages']) or bool(r['found']))
    if want == 'check':
        return not r['saved'] and len(r['review']) == 1 and 'Hard to read' in r['review'][0]
    return (len(r['saved']) == 1 and r['saved'][0]['name'] == name and
            all(abs(r['saved'][0][k] - v) <= 0.00000051 for k, v in zip(('lat', 'lon'), want)))


def setup(page):
    page.route('**/*', lambda r: r.abort())
    page.set_content(HTML)
    page.add_script_tag(path=WEB / 'vendor/leaflet.js')
    page.evaluate('() => {' + HARNESS + production() + '}')


def main():
    cases = list(tables())
    assert len(set(t[0] for t in cases)) == 200
    failures = Counter()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=None if Path(p.chromium.executable_path).exists()
                                    else shutil.which('chromium'))
        page = browser.new_page(offline=True, service_workers='block')
        setup(page)
        all_cases = cases + list(more_tables())
        for kind in ['csv', 'paste']:
            results = page.evaluate('async xs => {const out=[]; for (const x of xs) out.push(await read(x)); return out}',
                                    [(kind, text) for text, _, _ in all_cases])
            for i, ((text, name, want), r) in enumerate(zip(all_cases, results, strict=True)):
                if not correct(r, name, want):
                    if failures[kind] < 2:
                        print(kind, i+1, repr(text), 'expected', want, 'got', r)
                    failures[kind] += 1
            print(f'{kind}: {len(all_cases)-failures[kind]}/{len(all_cases)}')
        for text, name, want in cases[::40]:
            page.evaluate('reset()')
            with page.expect_file_chooser() as fc:
                page.click('#asFile')
            fc.value.set_files({'name': 'sample.csv', 'mimeType': 'text/csv', 'buffer': text.encode()})
            page.wait_for_function('result().messages.length')
            if not correct(page.evaluate('result()'), name, want):
                failures['chooser'] += 1
        print(f"chooser: {5-failures['chooser']}/5")
        # Review an ambiguous row, edit its minutes, then add only the valid positions.
        text = ('name,lat,NS,secondsN,lon,EW,secondsW,notes\n'
                'Alpha,29°21′,N,27,115°28′,W,18,"blue, green"\n'
                'Bravo,32°18.5′,N,24,117°32′,W,30,red\n'
                'Charlie,33°15′,N,60,118°36′,W,33,yellow')
        r = page.evaluate("text => read(['csv', text])", text)
        assert not r['saved'] and len(r['review']) == 2 and 'Hard to read' in r['review'][1], r
        page.fill('#asText', text.replace('18.5′', '18′'))
        page.click('#asAdd')
        r = page.evaluate('result()')
        assert [(x['name'], x['lat'], x['lon'], x['note']) for x in r['saved']] == [
            ('Alpha', 29.3575, -115.471667, 'blue, green'), ('Bravo', 32.306667, -117.541667, 'red')], r
        assert '1 line was left out' in r['messages'][-1], r
        print('review and edit: 1/1')
        browser.close()
    if sum(failures.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
