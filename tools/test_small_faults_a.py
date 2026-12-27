"""Regression checks for waypoint, navigation and fishing-rule displays."""
import json
import pathlib
import subprocess
import sys
import unittest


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


if __name__ == '__main__':
    unittest.main(argv=[arg for arg in sys.argv if not arg.startswith(('http://', 'https://'))])
