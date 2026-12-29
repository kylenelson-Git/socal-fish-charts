"""Regression checks for waypoint, navigation and fishing-rule displays."""
import json
import pathlib
import re
import subprocess
import sys
import unittest


WEB = pathlib.Path(__file__).resolve().parents[1] / 'web'


def source_block(source, start, *ends):
    # Some delimiters are rewritten by esbuild. Only search after this block.
    first = source.index(start)
    stops = [source.find(end, first) for end in ends]
    if not any(stop >= 0 for stop in stops):
        raise ValueError(f"Missing end of {start!r}: expected one of {ends}")
    return source[first:min(stop for stop in stops if stop >= 0)]


def declarations(source, name, following):
    # esbuild joins adjacent const declarations with commas. Keep the actual
    # initializers from the build being tested, with a standalone terminator.
    if f'const {name} =' in source:
        return source_block(source, f'const {name} =', f'const {following} =')
    return 'const ' + source_block(source, f'{name}=', f',{following}=') + ';'


def js_value(script):
    return json.loads(subprocess.check_output(['node'], input=script, text=True))


class TripPlanNotes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = (WEB / 'app.js').read_text(encoding='utf-8')

        def block(start, *ends):
            return source_block(source, start, *ends)

        # The share handler's local hidden variable may be renamed by esbuild.
        hidden = re.search(r'const hidden\d*\s*=\s*P\.hasMark\b', source).group()
        cls.outputs = js_value(f"""
            {declarations(source, 'esc', 'icon')}
            {declarations(source, 'MX_PERMIT', 'LINE50')}
            {block('const inRing', 'function bottomAt(')}
            {declarations(source, 'areaRules', 'spotNote')}
            {declarations(source, 'reserveNote', 'KG_BRK_NM')}
            {block('function areaIssue(', 'const areaFish')}
            {block('function skippedPlaces(', 'function planSpots(')}
            {block('function stopGapLines(', 'function planVerdict(')}
            {block('function planNotice(', 'function shareEditMessage(')}
            const box = east => [[[0,0],[0,east],[3,east],[3,0],[0,0]]];
            const MPAS = {{areas: [
                {{name:'Reef', rule:'line only', rings:box(4)}},
                {{name:'Gate', type:'Special Closure', rule:'no entry', rings:box(4)}},
                {{name:'Bank', noTake:true, rule:'no fishing', rings:box(2)}}
            ]}};
            const L = {{latLng: (lat, lng) => ({{lat, lng}})}}, inMexico = ll => ll.lat === 1,
                GEA_TARGETS = new Set(), nmBetween = () => 1, FARNSWORTH = [0,0], ownMarks = () => [],
                visibleSpots = () => [{{n:'Amber', lat:1, lon:1}}], MPA_KNOWN = {{}};
            function skipped() {{
                const h = [], P = {{skipped:skippedPlaces({{range:2, name:'Test'}})}};
                {block('const leftIn', '{ const lines = [P.spots.length', '{const lines=[P.spots.length')}
                return h.join('');
            }}
            const alertsTried = false, alertsAt = 0, alertsFailed = false, partialAlerts = false,
                alertDamage = false, waterN = 0, radarSignature = () => undefined, bb = null, look = null,
                HOW = {{}}, fmtStamp = {{format: () => 'noon'}};
            const first = {{n:'Quartz', ll:L.latLng(4,5)}}, later = {{n:'Opal', ll:L.latLng(1,3)}},
                rough = {{...later, wx:{{rough:true, hi:22, seas:6, per:9}}}};
            function share(...stops) {{
                const leadLines = [], advsOut = [];
                const P = {{spots:[first,...stops], hasMark:stops.some(s => s.mine), pick:'Test', port:{{n:'Azure'}}, from:Date.now(),
                    speed:15, tides:{{}}, travel:{{ranges:[], issues:[]}}, coverage:[], harborWx:{{}}, waterAt:{{n:waterN}}}};
                {hidden};
                {block('const placeNotes', 'if (NATIVE) SFCN.share', 'NATIVE?SFCN.share')}
                return text;
            }}
            console.log(JSON.stringify({{
                skipped: skipped(),
                caution: laterSpotCautions({{spots:[first,rough]}}, false),
                rough: share(rough), gap: share({{...later,fcGap:true}}),
                both: share({{...rough,fcGap:true}}),
                separate: share(rough, {{...later,n:'Pearl'}}),
                hidden: share({{...rough, mine:true, fcGap:true}}),
                mixed: share({{...later, fcGap:true}}, {{...rough, n:'Private', mine:true}})
            }}));
        """)

    def test_skipped_summary_and_detail(self):
        for section in self.outputs['skipped'].split('</summary>'):
            with self.subTest(section=section):
                for text in ('Amber', 'Closed', 'Bank', 'Bank: no fishing', 'Gate', 'Gate: no entry',
                             'Mexican waters: fishing permit for each person'):
                    self.assertEqual(section.count(text), 1, text)
                self.assertNotIn('Reef', section)

    def test_skipped_visible_rules_after_toggle_and_redraw(self):
        source = (WEB / 'app.js').read_text(encoding='utf-8')
        restore = source_block(source, 'const openRows', 'if (held) {', 'if(held){')
        states = js_value(f"""
            const h = [{json.dumps(self.outputs['skipped'])}], emo = html => html;
            let row, hint, detail;
            const out = {{
                contains: () => false,
                set innerHTML(html) {{
                    const [summary, body] = html.split('</summary>');
                    hint = {{hidden:false, html:summary}};
                    detail = body;
                    row = {{open:false, dataset:{{row:'skipped'}},
                        querySelector: selector => selector === 'summary > span' ? hint : null}};
                }}
            }};
            const document = {{}}, $ = () => out, $$ = selector => selector.endsWith('[open]') && !row.open ? [] : [row];
            function render(sameplan) {{
                {restore}
            }}
            const visible = () => (hint.hidden ? '' : hint.html) + (row.open ? detail : '');
            const toggle = () => {{ row.open = !row.open; row.ontoggle?.(); }};
            render(false);
            const closed = visible();
            toggle();
            const opened = visible();
            render(true);
            const restored = visible();
            toggle();
            console.log(JSON.stringify({{closed, opened, restored, folded:visible()}}));
        """)
        for state, html in states.items():
            with self.subTest(state=state):
                self.assertEqual('data-plan-skip' in html, state in ('opened', 'restored'))
                for text in ('Bank: no fishing', 'Gate: no entry', 'Mexican waters', 'Amber'):
                    self.assertEqual(html.count(text), 1, text)

    def test_rough_stop_caution(self):
        line, = self.outputs['caution']
        for text in ('Opal', 'Mexican waters', 'Reef: line only', 'Gate: no entry',
                     'wind to 22 kn, seas to 6 ft at 9 s'):
            self.assertEqual(line.count(text), 1, line)

    def test_shared_warnings(self):
        for case in ('rough', 'gap', 'both', 'separate', 'mixed'):
            with self.subTest(case=case):
                text = self.outputs[case]
                for rule in ('Reef: line only', 'Gate: no entry', 'Mexican waters: fishing permit'):
                    self.assertEqual(text.count(rule), 2 if case == 'separate' else 1, text)
                if case in ('rough', 'both', 'separate'):
                    self.assertIn('Rough conditions at Opal', text)
                    self.assertIn('wind to 22 kn, seas to 6 ft at 9 s', text)
                if case in ('gap', 'both'):
                    self.assertIn('No wind or seas forecast at Opal', text)
                self.assertNotIn('Private', text)

    def test_shared_saved_stop(self):
        text = self.outputs['hidden']
        self.assertIn('Rough conditions at Spot 2 (name hidden)', text)
        self.assertNotRegex(text, 'Opal|Gate|Reef|Mexican waters|22 kn|No wind or seas forecast')

    def test_overlap_uses_the_same_applicable_rules_as_the_spots_list(self):
        source = (WEB / 'app.js').read_text(encoding='utf-8')
        rules = declarations(source, 'areaRules', 'spotNote')
        notes = declarations(source, 'reserveNote', 'KG_BRK_NM')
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


class WindWords(unittest.TestCase):
    """A gust beside "calm" has no kn to borrow from the wind, and the crosshair's seas under a foot said their height twice."""
    def test_calm_gusts_and_small_seas(self):
        source = (WEB / 'app.js').read_text(encoding='utf-8')
        said = js_value(f"""
            {source_block(source, 'function seasTxt(', 'const wxNowIdx', 'const wxNowIdx=')}
            {source_block(source, 'function wxRow(', 'function wxHud(')}
            {source_block(source, 'function wxHud(', 'function wxStrip(')}
            const wxF = null, W = {{T:[Date.now()], built:Date.now()}}, S = {{}}, FC_SAY_H = 24, wxFrame = () => 0, wxNowIdx = () => 0, wxWhen = () => 'noon',
                fromDir = () => 'W', wcls = () => '', windArrow = () => '', icon = n => n, esc = t => t, fmtWkd = {{format: () => 'Mon'}};
            let point; const wxPoint = () => point, out = {{}};
            for (const [n, p] of Object.entries({{calm: {{kt:0.4, gust:12, seas:.5, per:9, pdir:270}}, windy: {{kt:10, gust:16, seas:4, per:9, pdir:270}}}})) for (const v of ['seas', 'rain', 'wind', 'gust']) {{
                point = {{dir:270, rain:10, fog:0, ...p}}; S.wxv = v; out[n + '_' + v] = JSON.stringify(wxHud({{}})).replace(/<[^>]*>/g, ''); out[n + '_row'] = wxRow({{}}).replace(/<[^>]*>/g, '');
            }}
            console.log(JSON.stringify(out));
        """)
        for k in ('calm_seas', 'calm_rain', 'calm_row'):
            with self.subTest(k=k):
                self.assertIn('gusts 12 kn', said[k])
        for k in ('windy_seas', 'windy_rain', 'windy_row'):   # after "10 kn from W" the unit is said already
            with self.subTest(k=k):
                self.assertRegex(said[k], r'10 kn from W, gusts 16(?! kn)')
        self.assertEqual(said['calm_seas'].count('under 1'), 1, said['calm_seas'])
        self.assertIn('under 1 ft seas at 9 s from W', said['calm_seas'])
        self.assertIn('4 ft seas at 9 s from W', said['windy_seas'])


if __name__ == '__main__':
    unittest.main(argv=[arg for arg in sys.argv if not arg.startswith(('http://', 'https://'))])
