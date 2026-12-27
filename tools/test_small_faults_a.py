"""Regression checks for the free app's waypoints, navigation and rule wording."""
import json
import pathlib
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET


WEB = pathlib.Path(__file__).resolve().parents[1] / 'web'


def source_block(source, start, end):
    first = source.index(start)
    return source[first:source.index(end, first)]


def js_value(script):
    return json.loads(subprocess.check_output(['node'], input=script, text=True))


class TripPlanNotes(unittest.TestCase):
    def test_overlap_uses_the_same_applicable_rules_as_the_spots_list(self):
        source = (WEB / 'app.js').read_text(encoding='utf-8')
        rules = source_block(source, 'const areaRules =', '\n')
        notes = source_block(source, 'const reserveNote =', 'const KG_BRK_NM =')
        rendered = js_value(f"""
            let MPAS = true;
            const MX_NOTE = ' (Mexican waters)', MPA_KNOWN = {{'Known area': 'limited fishing'}},
                areasAt = place => MPAS ? place.areas : [], inMexico = place => !!place.mexico,
                mpaAt = place => areasAt(place).find(area => area.noTake) || areasAt(place)[0];
            const limited = {{name: 'Fixture conservation area', rule: 'limited fishing'}},
                second = {{name: 'Fixture refuge', rule: 'no collecting'}},
                reserve = {{name: 'Fixture reserve', rule: 'no fishing', noTake: true}},
                closure = {{name: 'Fixture closure', rule: 'no entry', type: 'special closure'}};
            {rules}
            {notes}
            const mixed = {{areas:[limited, second], mexico:true}},
                protectedPlace = {{areas:[limited, reserve, closure]}};
            const answers = [reserveNote({{ll: mixed}}), reserveNote({{ll: protectedPlace}}), placeNote(mixed)];
            MPAS = false;
            answers.push(reserveNote({{ll: {{areas: []}}, kg: {{mpa:'Known area'}}}}));
            console.log(JSON.stringify(answers));
        """)
        self.assertEqual(rendered, [
            ' (Mexican waters) (inside Fixture conservation area: limited fishing) (inside Fixture refuge: no collecting)',
            ' (inside Fixture reserve: no fishing) (inside Fixture closure: no entry)',
            ' (Mexican waters) (inside Fixture conservation area: limited fishing)',
            ' (inside Known area: limited fishing)',
        ])


class RuleWording(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (WEB / 'app.js').read_text(encoding='utf-8')

    def test_giant_sea_bass_release(self):
        self.assertEqual(self.source.count('One caught by accident must be put back right away, where it was caught.'), 2)

    def test_groundfish_boat_gear(self):
        self.assertIn('While it’s closed to boats, a boat used to dive for them or carry them may have no fishing gear aboard except spearfishing gear, and must have a descending device ready to use.', self.source)

    def test_sheephead_closed_boat_gear(self):
        self.assertIn('While it’s closed to boats, a boat used to dive for them or carry them may have no fishing gear aboard except spearfishing gear.', self.source)

    def test_sheephead_open_and_winter_boat_gear(self):
        self.assertIn('Shore anglers and divers: year-round, but in Jan and Feb a boat used to dive for them or carry them may have no fishing gear aboard except spearfishing gear.', self.source)

    def test_fish_layers_highlight_the_fifty_fathom_contour(self):
        build = source_block(self.source, 'function buildLines()', '// ---------- temperature breaks')
        colors = js_value(f"""
            const D = {{contFm: [50, 100].map(label => ({{ label, lines: [[[0, 0], [0, 1]]] }}))}},
                L = {{polyline: (_, style) => style}}, S = {{}}, BT = null, canvasR = {{}},
                iso = {{clearLayers: () => {{}}}}, breaks = iso, drawBreaks = () => {{}}, lineRules = () => {{}};
            let inks;
            const fm = {{ clearLayers() {{ inks = []; }}, addLayer(style) {{ inks.push(style.color); }} }};
            {build}
            console.log(JSON.stringify(['rockfish', 'vermilion', 'bocaccio', 'lingcod', 'yellowtail'].map(preset => {{
                S.preset = preset; buildLines(); return inks;
            }})));
        """)
        self.assertEqual(colors, [['#ffb020', '#13283f']] * 4 + [['#13283f', '#13283f']])

    def test_crosshair_shows_the_areas_at_the_map_center(self):
        hud = source_block(self.source, 'function hud() {', "map.on('move zoomend', hud)")
        rendered = js_value(f"""
            let at, hudRaf, hudHtml = '';
            const S = {{cross: true, mode: 'gray'}}, hudEl = {{classList: {{toggle() {{}}}}}},
                map = {{getCenter: () => at}}, cancelAnimationFrame = () => {{}}, requestAnimationFrame = f => f(),
                depthAt = () => 70, temp = null, dayIdx = null, HIST = null, bayAt = () => false,
                C = null, BC = null, curSel = null, curShown = () => 'off', depthDoubt = () => false,
                esc = String, gpsC = () => 'Fixture coordinates', farOf = () => '', wxHud = () => ({{big: 'Light wind'}}),
                areaRules = point => point.areas || [], inGroundfishArea = point => point.groundfish, inMexico = point => point.mexico;
            {hud}
            const answers = [];
            for (at of [{{areas: [{{name: 'Fixture reserve', noTake: true}}, {{name: 'Fixture access closure', type: 'special closure', rule: 'no entry'}}]}}, {{groundfish: true}}, {{}}]) {{
                hud(); answers.push(hudEl.innerHTML);
            }}
            at = {{mexico: true}}; S.mode = 'wind'; hud(); answers.push(hudEl.innerHTML);
            console.log(JSON.stringify(answers));
        """)
        self.assertIn('Fixture reserve: no fishing', rendered[0])
        self.assertIn('Fixture access closure: no entry', rendered[0])
        self.assertIn('Groundfish Exclusion Area', rendered[1])
        self.assertNotIn('Groundfish Exclusion Area', rendered[2])
        self.assertIn('Mexican waters', rendered[3])

    def test_groundfish_layer_shows_exclusions_and_closes_the_pin(self):
        issue = source_block(self.source, 'function areaIssue(ll, fish)', 'function areaRow(')
        shapes = source_block(self.source, 'const geaL =', '\n') if 'const geaL =' in self.source else 'const geaL = null;'
        result = js_value(f"""
            const point = {{inside: true}}, GEA_RINGS = [[[0, 0], [0, 1], [1, 1]]],
                PRESET_SP = {{vermilion: 'Vermilion rockfish', halibut: 'Halibut'}},
                GEA_TARGETS = new Set(['Vermilion rockfish']), S = {{ preset: 'vermilion', mpa: true, mode: 'gray' }},
                $ = () => ({{value:'Halibut'}}), nmBetween = () => 20, MPAS = null, FARNSWORTH = [], canvasR = null,
                inGroundfishArea = ll => ll.inside, L = {{latLng: () => null, polygon: points => points, layerGroup: items => items}};
            {issue}
            {shapes}
            const selectedFish = typeof mapAreaFish === 'function' ? mapAreaFish(point) : areaFish();
            const closed = areaIssue(point, selectedFish)?.word || null;
            const visible = () => typeof geaLayerVisible === 'function' && geaLayerVisible();
            const reef = visible(); S.mode = 'wind'; const weather = visible();
            S.mode = 'gray'; S.preset = 'halibut'; const halibut = visible();
            console.log(JSON.stringify({{ closed, reef, weather, halibut, rings: geaL }}));
        """)
        self.assertEqual(result, {'closed': 'Closed', 'reef': True, 'weather': False, 'halibut': False, 'rings': [[[0, 0], [0, 1], [1, 1]]]})


class SpotFormats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (WEB / 'app.js').read_text(encoding='utf-8')
        cls.bounds = source_block(cls.source, 'const inBox =', '\n')
        cls.spot_line = cls.bounds + '\n' + source_block(cls.source, 'const LATR =', '// Lists copied from another app')
        cls.gpx = source_block(cls.source, 'function download(', 'const fileSafe =')
        cls.types = source_block(cls.source, 'const TYPES =', '\n')
        cls.table = '\n'.join((cls.gpx, cls.bounds, cls.types, source_block(cls.source, 'const plainDeg =', 'async function unzipKml')))
        cls.plotter = source_block(cls.source, 'function plotterFile(', 'function plotterUI(')

    def plotter_fixture(self, marks):
        return f"""
            const marks = {json.dumps(marks)}, routes = [], tracks = [], gpsC = () => '',
                L = {{ latLng: () => null }}, SYM = {{pin: 'Waypoint'}}, markDesc = mark => mark.note || '';
            {source_block(self.source, 'const esc =', chr(10))}
            {self.plotter}
        """

    def test_copied_names_that_are_numbers(self):
        names = js_value(self.spot_line + """
            console.log(JSON.stringify(['43: 33.04560, -118.98760', '182: 33.05670, -118.98830',
              '3: Example spot 33.06780, -118.98950'].map(line => parseLine(line).name)));
        """)
        self.assertEqual(names, ['43', '182', 'Example spot'])

    def test_paste_preview_keeps_labelled_numbers_only(self):
        parser = self.bounds + '\n' + source_block(self.source, 'const LATR =', 'const plainDeg =')
        names = js_value(parser + """
            const lines = ['43: 33.04560, -118.98760', '182: 33.05670, -118.98830',
                           '182 33.05670, -118.98830', '3: Example spot 33.06780, -118.98950'];
            console.log(JSON.stringify(lines.map(line => parseSpots(line).spots[0].name)));
        """)
        self.assertEqual(names, ['43', '182', '', 'Example spot'])

    def test_copy_instructions_name_the_log_book_tab(self):
        html = (WEB / 'index.html').read_text(encoding='utf-8')
        guidance = source_block(html, '<p class="fine" id="siIos"', '</p>')
        self.assertIn('Log book › My spots › Add spots', guidance)

    def test_spreadsheets_read_dashed_minutes_and_waypoint_names(self):
        table = 'Waypoint Name,Latitude,Longitude\nSample edge,33-01.800N,118-20.400W\nReversed,118.34,33.03\nEast pointing,33.08,118.38E'
        result = js_value(self.table + f"""
            const spots = parseTable({json.dumps(table)});
            console.log(JSON.stringify({{spots, left: spots.left}}));
        """)
        self.assertEqual(result, {'spots': [{'name': 'Sample edge', 'lat': 33.03, 'lon': -118.34}], 'left': 2})

    def test_save_spot_retries_and_names_a_stale_gps_fix(self):
        save = source_block(self.source, 'async function saveSpotHere(', 'const spotCard =')
        rough = source_block(self.source, 'const roughBy =', '\n')
        result = js_value(f"""
            let spotLook = false, spotFrom, how;
            const S = {{ cross: false }}, L = {{ latLng: (lat, lng) => ({{ lat, lng }}) }},
                toast = () => {{}}, $ = () => ({{ hidden: true }}), placing = false, form = false, navTo = false,
                calls = [], stale = {{coords: {{latitude: 2, longitude: 3, accuracy: 5000}}, timestamp: Date.now() - 30000}},
                gpsFix = async () => {{ calls.push('get'); return stale; }}, gpsAgain = async () => {{ calls.push('retry'); return null; }},
                fixTime = p => p.timestamp, GPS_LATE = 60000, lastFix = {{ t: stale.timestamp }},
                soon = value => value, meAgo = () => '30 seconds ago', openSpotForm = (_, label) => {{ how = label; }};
            {rough}
            {save}
            saveSpotHere().then(() => console.log(JSON.stringify({{calls, how}})));
        """)
        self.assertEqual(result, {'calls': ['get', 'retry'], 'how': 'your position 30 seconds ago, within about 2.7 nm'})

    def test_spreadsheet_import_removes_invalid_control_characters(self):
        table = 'Name,Latitude,Longitude,Note\nSample\x0bmark,33.0678,-118.9895,All\x0bok'
        result = js_value(self.table + f'console.log(JSON.stringify(parseTable({json.dumps(table)})));')
        self.assertEqual(result[0]['name'], 'Samplemark')
        self.assertEqual(result[0]['note'], 'Allok')

    def test_control_in_a_spreadsheet_coordinate_leaves_the_row_out(self):
        table = 'Name,Latitude,Longitude\nUnreadable,33\x0b18.0,-118.9895\nReadable,33-18.0,-118.9895'
        result = js_value(self.table + f"""
            const spots = parseTable({json.dumps(table)});
            console.log(JSON.stringify({{ names: spots.map(spot => spot.name), left: spots.left }}));
        """)
        self.assertEqual(result, {'names': ['Readable'], 'left': 1})

    def test_malformed_xml_cannot_turn_into_a_different_position(self):
        kml = source_block(self.source, 'function parseKml(', '// what adding a list')
        gpx = source_block(self.source, 'async function importGpx(', 'const IMPORT_TYPES =')
        result = js_value(self.gpx + kml + gpx + r"""
            const payload = ['<kml><coordinates>-118.9895,33.0\u000b678</coordinates></kml>',
                             '<gpx><wpt lat="33.0\u000b678" lon="-118.9895"/></gpx>'];
            const read = [], notices = [], note = text => notices.push(text);
            class DOMParser {
                parseFromString(text) {
                    read.push(text);
                    return {querySelector: () => text.includes('\u000b') ? {} : null, getElementsByTagName: () => []};
                }
            }
            const rejected = parseKml(payload[0]) === null;
            importGpx({ size: payload[1].length, text: async () => payload[1] }).then(() =>
                console.log(JSON.stringify({ rejected, exact: read.map((text, i) => text === payload[i]), notices })));
        """)
        self.assertEqual(result, {'rejected': True, 'exact': [True, True], 'notices': ['That doesn’t look like a GPX file.']})

    def test_gpx_output_keeps_xml_readable(self):
        marks = [{'name': 'Sample\x0bmark 🌊', 'lat': 33.0678, 'lon': -118.9895, 'type': 'pin', 'note': 'A & B\nC'}]
        xml = js_value(self.gpx + self.types + self.plotter_fixture(marks) + "console.log(JSON.stringify(plotterFile('gpx')));")
        root = ET.fromstring(xml)
        self.assertEqual(root.findtext('.//{*}name'), 'Samplemark 🌊')
        self.assertEqual(root.findtext('.//{*}desc'), 'A & B\nC')
        self.assertEqual(root.find('.//{*}wpt').attrib, {'lat': '33.0678', 'lon': '-118.9895'})

    def test_many_spot_dots_sit_below_public_map_markers(self):
        panes = source_block(self.source, "for (const [n, z] of [['relief'", '\n')
        renderer = source_block(self.source, 'const marksCanvas =', '\n')
        order = js_value(f"""
            const panes = {{}}, map = {{ createPane(name) {{ return panes[name] = {{ style: {{}} }}; }} }},
                L = {{ canvas: options => options }};
            {panes}
            {renderer}
            const z = key => panes[key].style.zIndex;
            console.log(JSON.stringify([z(marksCanvas.pane), z('tags'), z('places'), z('marks')]));
        """)
        self.assertLess(order[0], min(order[1:]))

    def test_own_spreadsheets_keep_hazard_icons_and_names(self):
        marks = [{'name': '-150 edge', 'lat': 33.0678, 'lon': -118.9895, 'type': 'hazard'},
                 {'name': "'-150 edge", 'lat': 33.0679, 'lon': -118.9896, 'type': 'reef'}]
        result = js_value(self.table + self.plotter_fixture(marks) + """
            console.log(JSON.stringify(parseTable(plotterFile('csv'))));
        """)
        self.assertEqual(result, marks)

    def test_kml_carries_the_waypoint_icon(self):
        marks = [{'name': 'Sample hazard', 'lat': 33.0678, 'lon': -118.9895, 'type': 'hazard'}]
        xml = js_value(self.gpx + self.types + self.plotter_fixture(marks) + "console.log(JSON.stringify(plotterFile('kml')));")
        root = ET.fromstring(xml)
        self.assertEqual(root.findtext('.//{*}Data[@name="spotType"]/{*}value'), 'hazard')

    def test_export_picker_identifies_gpx_for_round_trips(self):
        html = (WEB / 'index.html').read_text(encoding='utf-8')
        picker = source_block(html, 'id="plotBox"', 'id="plotGpx"')
        self.assertIn('Use GPX to bring back routes and tracks.', picker)


class Navigation(unittest.TestCase):
    def dashboard(self, *, speed=0, course=None, distance=12, accuracy=5):
        source = (WEB / 'app.js').read_text(encoding='utf-8')
        code = '\n'.join((source_block(source, 'const brg3 =', '\n'),
                          source_block(source, 'const hmTile =', '\n'),
                          source_block(source, 'const navVmg =', 'function navHud('),
                          source_block(source, 'function navDash(msg)', "$('#navDashBtn').onclick =")))
        fixture = json.dumps({'sog': speed, 'cog': course, 'acc': accuracy, 'nm': distance})
        return js_value(f"""
            const inputs = {fixture};
            const idle = () => {{}}, empty = () => null;
            const element = () => ({{ textContent: '', hidden: true, style: {{}},
                                      setAttribute: idle, classList: {{ toggle: idle }} }});
            const E = {{ msg: element(), steer: element(), big: element(), sub: element(), arrow: element(), more: element(),
                        rot: 0, tiles: Array.from({{ length: 9 }}, () => ({{ d: element(), b: element(), i: element() }})) }};
            const box = {{ _el: E }}, $ = selector => selector === '#navDash' ? box : element();
            const document = {{ body: element() }}, S = {{ speed: 20 }}, navTo = {{}}, navFix = inputs, navDenied = false;
            const L = {{ latLng: empty }}, navDoubt = empty, navHid = () => false, wxUI = idle, navDashMore = idle;
            const nmBetween = () => inputs.nm, bearing = () => 208, navDepthFt = empty, todayTemp = empty, C = null;
            const fmtClock = {{ format: () => '12:00 PM' }};
            {code}
            navDash();
            console.log(JSON.stringify({{ steer: E.big.textContent, tiles: E.tiles.map(el => el.b.textContent) }}));
        """)

    def test_absolute_course_and_bearing_say_true(self):
        standing = self.dashboard()
        moving = self.dashboard(speed=12, course=180)
        self.assertEqual(standing['steer'], 'Steer 208°T')
        self.assertEqual(moving['tiles'][:2], ['180°T', '208°T'])
        self.assertEqual(moving['steer'], '28° right')

    def test_running_away_has_no_arrival_estimate(self):
        self.assertEqual(self.dashboard(speed=20, course=28)['tiles'][4:6], ['—', '—'])

    def test_rough_gps_does_not_report_arrival(self):
        self.assertEqual(self.dashboard(distance=0, accuracy=1800)['steer'], 'Rough GPS')

    def test_reload_restores_the_route_draft_until_it_is_closed(self):
        source = (WEB / 'app.js').read_text(encoding='utf-8')
        route = source_block(source, 'const routeDraftKey =' if 'const routeDraftKey =' in source else 'function routeLinesDraw()', '// ---------- saved tracks:')
        result = js_value(f"""
            let measuring = false, naming = false, rpts = [], routes = [];
            let framed = null; const fitTo = points => {{framed = points;}};
            const idle = () => {{}}, layer = {{clearLayers: idle, addLayer: idle}}, routePts = layer, routeLines = layer,
                L = {{latLng: (lat, lng) => ({{lat, lng}}), polyline: idle, marker: () => ({{on: idle}}), divIcon: idle}},
                legLabel = idle, nmBetween = () => 1, S = {{speed:20}}, fmtHM = () => '', toast = idle, esc = String;
            const fields = {{ '#rbTotal': {{ set innerHTML(html) {{
                fields['#rbName'] = {{value: /value="([^"]*)"/.exec(html)[1], focus: idle, select: idle}};
            }} }} }}, $ = key => key === '#rbName' ? fields[key] || null : fields[key] ||= {{classList: {{add: idle, remove: idle}}}};
            const kept = new Map(), sessionStorage = {{getItem: key => kept.get(key), setItem: (key, value) => kept.set(key, value),
                removeItem: key => kept.delete(key)}}, handlers = {{}}, window = {{addEventListener: (event, handler) => {{handlers[event] = handler;}}}},
                location = {{hash:'#map'}}, performance = {{getEntriesByType: () => [{{type:'reload'}}]}}, homeHook = idle, navTo = null;
            {route}
            startMeasure(); addRoutePt({{lat: 1, lng: 2}}); addRoutePt({{lat: 3, lng: 4}});
            $('#rbSave').onclick(); $('#rbName').value = 'Fixture route'; $('#rbName').oninput?.();
            measuring = naming = false; rpts = []; delete fields['#rbName'];
            handlers.load?.();
            const restored = {{points: rpts, name: $('#rbName')?.value || null, open: measuring}};
            stopMeasure();
            console.log(JSON.stringify({{ restored, framed, remaining: kept.size }}));
        """)
        self.assertEqual(result, {'restored': {'points': [{'lat': 1, 'lng': 2}, {'lat': 3, 'lng': 4}], 'name': 'Fixture route', 'open': True}, 'framed': [[1, 2], [3, 4]], 'remaining': 0})


class LogBookDates(unittest.TestCase):
    def test_saved_and_last_catch_dates_name_their_year(self):
        source = (WEB / 'logpage.js').read_text(encoding='utf-8')
        year = source_block(source, 'const fYear =', '\n  const ')
        month = source_block(source, 'const fMonth =', '\n')
        rows = source_block(source, 'const rows = shown.map(x => { const nm', 'const keep = document.activeElement')
        rendered = js_value(f"""
            const TZ = 'America/Los_Angeles', ActualDate = globalThis.Date;
            class Date extends ActualDate {{ constructor(...args) {{ super(...(args.length ? args : ['2027-01-05T20:00:00Z'])); }} }}
            const esc = String, svg = () => '', IC = {{}}, shown = [
                {{ m: {{ name: 'A' }}, i: 0, n: 1, last: '2026-01-05T20:00:00Z' }},
                {{ m: {{ name: 'B', t: '2026-01-05T20:00:00Z' }}, i: 1, n: 0 }},
                {{ m: {{ name: 'C', t: '2027-01-05T20:00:00Z' }}, i: 2, n: 0 }},
            ];
            {year}
            {month}
            {rows}
            console.log(JSON.stringify([...rows.matchAll(new RegExp('<small>([^<]+)</small>', 'g'))].map(match => match[1])));
        """)
        self.assertEqual(rendered, ['1 fish · last Jan 5, 2026', 'No catches yet · saved Jan 5, 2026', 'No catches yet · saved Jan 5'])

if __name__ == '__main__':
    unittest.main(argv=[arg for arg in sys.argv if not arg.startswith(('http://', 'https://'))])
