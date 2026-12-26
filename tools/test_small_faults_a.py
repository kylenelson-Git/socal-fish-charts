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


class SpotFormats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (WEB / 'app.js').read_text(encoding='utf-8')
        cls.bounds = source_block(cls.source, 'const inBox =', '\n')
        cls.spot_line = cls.bounds + '\n' + source_block(cls.source, 'const LATR =', '// Lists copied from another app')
        cls.gpx = source_block(cls.source, 'function download(', 'const fileSafe =')
        cls.table = cls.gpx + '\n' + cls.bounds + '\n' + source_block(cls.source, 'const plainDeg =', 'async function unzipKml')

    def test_copied_names_that_are_numbers(self):
        names = js_value(self.spot_line + """
            console.log(JSON.stringify(['43: 33.04560, -118.98760', '182: 33.05670, -118.98830',
              '3: Example spot 33.06780, -118.98950'].map(line => parseLine(line).name)));
        """)
        self.assertEqual(names, ['43', '182', 'Example spot'])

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

    def test_spreadsheet_import_removes_invalid_control_characters(self):
        table = 'Name,Latitude,Longitude,Note\nSample\x0bmark,33.0678,-118.9895,All\x0bok'
        result = js_value(self.table + f'console.log(JSON.stringify(parseTable({json.dumps(table)})));')
        self.assertEqual(result[0]['name'], 'Samplemark')
        self.assertEqual(result[0]['note'], 'Allok')

    def test_gpx_output_keeps_xml_readable(self):
        waypoint = '<wpt lat="33.0678" lon="-118.9895"><name>Sample\x0bmark 🌊</name><desc>A\nB</desc></wpt>'
        xml = js_value(self.gpx + f'console.log(JSON.stringify(gpxWrap({json.dumps(waypoint)})));')
        root = ET.fromstring(xml)
        self.assertEqual(root.findtext('.//{*}name'), 'Samplemark 🌊')
        self.assertEqual(root.findtext('.//{*}desc'), 'A\nB')

if __name__ == '__main__':
    unittest.main(argv=[arg for arg in sys.argv if not arg.startswith(('http://', 'https://'))])
