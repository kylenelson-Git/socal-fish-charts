"""Run with python3 tools/test_moon.py (requires Node, no server or network)."""

import json
import math
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path


# U.S. Naval Observatory, Fraction of Moon Illuminated, 2027 at midnight UT (retrieved Dec 26, 2026).
# https://aa.usno.navy.mil/calculated/moon/fraction?year=2027&task=00&tz=0&tz_sign=-1&submit=Get+Data
# Rows are days 1–31 and columns are January–December. Values are percentages.
ILLUMINATION = """
38 26 43 32 30 18 14 03 00 01 07 08
28 18 33 23 21 11 07 00 02 05 13 14
20 12 25 16 14 05 02 01 07 11 20 22
13 06 17 09 07 01 00 04 14 18 29 30
07 03 11 04 03 00 01 10 23 27 38 39
03 00 05 01 00 02 05 18 32 36 47 48
01 00 02 00 01 07 12 27 42 45 56 58
00 02 00 01 03 14 21 38 52 55 66 67
01 05 00 05 09 23 31 48 62 64 74 76
04 10 03 11 16 34 42 58 71 73 82 84
09 17 07 19 26 45 53 68 79 81 89 91
15 26 14 28 37 56 63 77 86 88 95 96
22 36 22 39 48 67 73 84 92 93 98 99
31 46 32 51 59 76 81 90 96 97 100 100
41 58 42 62 70 84 88 95 99 99 99 98
52 69 54 73 79 91 94 98 100 100 96 93
62 79 65 82 87 96 97 100 99 98 90 85
73 88 76 90 93 99 100 100 96 93 82 76
83 94 85 95 98 100 100 97 91 87 73 66
91 99 92 99 100 99 98 93 84 79 62 54
96 100 97 100 100 96 95 88 75 69 51 43
100 98 100 99 98 92 90 80 66 58 39 33
100 94 99 95 94 86 84 72 55 47 29 23
97 88 97 90 88 79 76 62 44 36 19 15
91 80 92 84 82 71 67 51 33 25 11 08
84 71 86 76 74 62 57 40 22 16 05 03
75 62 78 67 65 52 47 29 13 08 02 01
65 52 69 58 56 42 36 19 06 03 00 00
55 - 60 49 46 32 26 11 02 01 01 01
45 - 50 39 36 22 17 04 00 00 04 04
35 - 41 - 27 - 09 01 - 03 - 09
"""

# U.S. Naval Observatory, Phases of the Moon, 2027 (UT, retrieved Dec 26, 2026).
# https://aa.usno.navy.mil/api/moon/phases/year?year=2027
PHASES = [
    ('2027-01-07T20:24Z', 'New'),
    ('2027-01-22T12:17Z', 'Full'),
    ('2027-02-06T15:56Z', 'New'),
    ('2027-02-20T23:23Z', 'Full'),
    ('2027-03-08T09:29Z', 'New'),
    ('2027-03-22T10:44Z', 'Full'),
    ('2027-04-06T23:51Z', 'New'),
    ('2027-04-20T22:27Z', 'Full'),
    ('2027-05-06T10:58Z', 'New'),
    ('2027-05-20T10:59Z', 'Full'),
    ('2027-06-04T19:40Z', 'New'),
    ('2027-06-19T00:44Z', 'Full'),
    ('2027-07-04T03:02Z', 'New'),
    ('2027-07-18T15:45Z', 'Full'),
    ('2027-08-02T10:05Z', 'New'),
    ('2027-08-17T07:29Z', 'Full'),
    ('2027-08-31T17:41Z', 'New'),
    ('2027-09-15T23:03Z', 'Full'),
    ('2027-09-30T02:36Z', 'New'),
    ('2027-10-15T13:47Z', 'Full'),
    ('2027-10-29T13:36Z', 'New'),
    ('2027-11-14T03:26Z', 'Full'),
    ('2027-11-28T03:24Z', 'New'),
    ('2027-12-13T16:09Z', 'Full'),
    ('2027-12-27T20:12Z', 'New'),
]

# UTC instants one second apart across Pacific midnight, including winter and summer.
# Each row supplies the Plan date, its moon label, and the advice for halibut.
MIDNIGHTS = [
    ('2027-03-08T07:59:59Z', '2027-03-07', 'New moon', 'new'),
    ('2027-03-08T08:00:00Z', '2027-03-08', 'New moon', 'new'),
    ('2027-03-11T07:59:59Z', '2027-03-10', 'Waxing crescent', 'new'),
    ('2027-03-11T08:00:00Z', '2027-03-11', 'Waxing crescent', ''),
    ('2027-08-17T06:59:59Z', '2027-08-16', 'Full moon', 'full'),
    ('2027-08-17T07:00:00Z', '2027-08-17', 'Full moon', 'full'),
    ('2027-08-20T06:59:59Z', '2027-08-19', 'Waning gibbous', 'full'),
    ('2027-08-20T07:00:00Z', '2027-08-20', 'Waning gibbous', ''),
]


def moon_results(days, phases, midnights, phone_zone):
    source = (Path(__file__).resolve().parents[1] / 'web/app.js').read_text(encoding='utf-8')
    # Run the production calculation and the Plan's moon rendering in isolation.
    # The rest of the app's weather, tide and map inputs are unnecessary here.
    def between(left, right):
        start = source.index(left)
        return source[start:source.index(right, start)]

    # The web build can join consecutive declarations and rename shadowed locals.
    moon = between('function moon(date)', 'let tideData')
    if 'const dayNoon =' in source:
        helpers = '\n'.join(re.findall(r'^const (?:esc|TZ|partsFmt|laParts|laDay|dayNoon) = .*$', source, re.M))
    else:
        helpers = 'const ' + ','.join(between(start, end) for start, end in (
            ('esc=', ',icon='), ('TZ=', ',fmtClock='), ('partsFmt=', ',laMin='),
            ('dayNoon=', ',dayWk='),
        )) + ';'
    # The requested day is now captured before awaiting the forecast. The
    # comparison with today is made separately, after the data arrives.
    plan_day = 'const ' + re.search(r'\brequestedDay\s*=\s*planDay', source).group() + ';'
    plan_day += 'const ' + re.search(r'\bday\s*=\s*dayNoon\(requestedDay\)', source).group() + ';'
    plan_day += 'const ' + re.search(r'\bahead\d*\s*=\s*Math\.round\(\(day\s*-\s*dayNoon\(today\)\).*?isToday\s*=\s*ahead\d*\s*===\s*0', source).group() + ';'
    plan_moon = re.search(r'dayStr:\s*planDay,.*?\bmo:\s*(.*?),\s*pick,', source).group(1)
    output_start = next(mark for mark in ('const tideMoon', 'when.push(`<span id="planMoon"', 'when.push(`Moon:') if mark in source)
    plan_output = between(output_start, 'const bb')
    tide_row = between('function renderTides()', 'setInterval(')
    script = f"""
{helpers}
{moon}
const {{ days, phases, midnights }} = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const hour = 36e5;
const at = ms => moon(new Date(ms));
function estimate(iso, kind) {{
  const event = Date.parse(iso), probe = event - 48 * hour, key = 'to' + kind;
  return {{
    minutes: (probe + at(probe)[key] * 864e5 - event) / 60000,
    before: at(event - hour)[key] * 24,
    after: at(event + hour + 1)[key] * 24,
    name: at(event).name
  }};
}}
// Exercise the real Tides rendering path, including its refresh of an open plan.
let clock;
const Date = class extends globalThis.Date {{
  constructor(...args) {{ super(...(args.length ? args : [clock])); }}
  static now() {{ return clock; }}
}};
const S = {{port:0}}, SP = {{ports:[{{n:'Sample'}}]}}, tideStation = () => null;
const sunTimes = () => ({{}}), fmtClock = {{format: () => ''}}, laMin = () => 0;
const facts = {{}}, row = {{dataset:{{}}}}, cell = {{}};
const $ = id => id === '#sunFacts' ? facts : id === '#tideMoon' ? (cell.present ? cell : null) : id === '#planMoon' ? (row.dataset.day ? row : null) : {{}};
{tide_row}
function draw(P) {{
  const when = [];
  {plan_output}
  const html = when[0], tag = html.match(/data-day="([^"]+)"/);
  row.dataset.day = tag?.[1];
  when[0] = row.textContent = html.replace(/<[^>]+>/g, '');
  return when;
}}
function plan(iso, pick, selected) {{
  clock = Date.parse(iso);
  const now = clock, today = laDay(new Date(now)), planDay = selected || today;
{plan_day}
  const P = {{ mo: {plan_moon}, pick, day, dayStr: planDay, isToday }};
  return {{ day: planDay, when: draw(P), P }};
}}
function refresh(iso) {{
  clock = Date.parse(iso);
  renderTides();
  const tag = facts.innerHTML.match(/<dt>Moon<[/]dt><dd([^>]*)>([^<]+)/);
  cell.present = tag[1].includes('id="tideMoon"');
  cell.textContent = tag[2];
  return 'Moon: ' + cell.textContent.split(' · ')[0] + '.';
}}
const checks = [];
for (const iso of [...midnights, '2041-01-08T08:00:00Z', '2027-03-14T09:59:59Z',
                   '2027-03-14T10:00:00Z', '2027-11-07T08:30:00Z', '2027-11-07T09:30:00Z']) {{
  const now = new Date(iso), today = laDay(now), tide = refresh(iso);
  for (const date of [today, '2027-01-01', '2041-07-04']) {{
    const expected = moon(date === today ? now : new Date(date + 'T20:00:00Z'));
    const actual = plan(iso, 'Halibut', date).when[0];
    const label = m => `Moon: ${{m.name}}, ${{Math.round(m.lit * 100)}}% lit.`;
    const ok = actual === label(expected) && (date !== today || actual === tide);
    checks.push(ok ? null : `${{iso}} for ${{date}} expected ${{label(expected)}} got ${{actual}}`);
  }}
}}
const retained = [];
for (const [start, end, date] of [
  ['2027-01-06T07:59:59Z', '2027-01-06T08:00:00Z', '2027-01-06'],
  ['2027-01-06T18:00:00Z', '2027-01-06T18:01:00Z', '2027-01-06'],
  ['2027-01-06T18:00:00Z', '2027-01-06T18:01:00Z', '2027-01-07'],
]) {{
  const p = plan(start, 'Halibut', date), tide = refresh(end);
  const expected = date === laDay(new Date(clock)) ? tide : p.when[0];
  const refreshed = row.textContent, redrawn = draw(p.P)[0];
  retained.push(refreshed === expected && redrawn === expected ? null
    : `${{end}} retained ${{date}} expected ${{expected}} got ${{refreshed}} / ${{redrawn}}`);
}}
// A warning can redraw a plan before the next five-minute Tides update.
refresh('2027-01-06T18:00:00Z');
const changed = plan('2027-01-06T18:01:00Z', 'Halibut').when[0];
retained.push(changed === 'Moon: New moon, 1% lit.' && cell.textContent.split(' · ')[0] === 'New moon, 1% lit'
  ? null : `Plan first: ${{changed}}, Tides: ${{cell.textContent}}`);
console.log(JSON.stringify({{
  checks, retained,
  lit: days.map(iso => moon(new Date(iso)).lit * 100),
  phases: phases.map(([iso, kind]) => estimate(iso, kind)),
  plans: midnights.map(iso => [plan(iso, 'Halibut'), plan(iso, 'Bluefin tuna')])
}}));
"""
    result = subprocess.run(
        ['node', '-e', script], input=json.dumps(dict(days=days, phases=phases, midnights=midnights)),
        text=True, capture_output=True, env={**os.environ, 'TZ': phone_zone},
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def main():
    daily = {
        f'2027-{month:02d}-{day:02d}T00:00:00Z': int(value)
        for day, row in enumerate(ILLUMINATION.strip().splitlines(), 1)
        for month, value in enumerate(row.split(), 1) if value != '-'
    }
    start = datetime.fromisoformat('2027-01-01T00:00:00+00:00')
    assert set(daily) == {
        (start + timedelta(days=i)).strftime('%Y-%m-%dT00:00:00Z') for i in range(365)
    }
    assert len(PHASES) == 25
    zones = ('America/Los_Angeles', 'Asia/Tokyo')
    args = (list(daily), PHASES, [row[0] for row in MIDNIGHTS])
    pacific, tokyo = (moon_results(*args, zone) for zone in zones)
    failures = []

    def report(label, errors, tolerance):
        failed = {case: error for case, error in errors.items() if error > tolerance}
        print(f'{label} — {len(errors) - len(failed)}/{len(errors)} passed, largest error {max(errors.values()):.2f}')
        failures.extend(f'{case} (error {error:.2f})' for case, error in failed.items())

    lit_errors = dict(zip(daily, (abs(got - want) if got is not None else math.inf
                                  for got, want in zip(pacific['lit'], daily.values(), strict=True)), strict=True))
    report('Daily illumination (percentage points)', lit_errors, 2)

    phase_errors = {
        f'{iso} {kind.lower()} moon': abs(got['minutes']) if got['minutes'] is not None else math.inf
        for (iso, kind), got in zip(PHASES, pacific['phases'], strict=True)
    }
    report('New and full moon timing (minutes)', phase_errors, 60)
    lunar_labels = []
    for (iso, kind), got in zip(PHASES, pacific['phases'], strict=True):
        if not (got['name'] == f'{kind} moon' and got['before'] is not None and got['after'] is not None
                and 0 <= got['before'] <= 2 and got['after'] > 24):
            lunar_labels.append(f'{iso} {kind.lower()} moon label or countdown rollover {got}')
    print(f'Phase labels and countdown rollover — {len(PHASES) - len(lunar_labels)}/{len(PHASES)} passed')
    failures.extend(lunar_labels)

    plan_errors = []
    for (iso, day, name, near), plan_rows in zip(MIDNIGHTS, pacific['plans'], strict=True):
        for pick, got in zip(('Halibut', 'Bluefin tuna'), plan_rows, strict=True):
            advice = near if pick == 'Halibut' or near == 'full' else ''
            expected_advice = [f'🌙 Near the {advice} moon'] if advice else []
            actual_advice = [line.split(' moon', 1)[0] + ' moon' for line in got['when'][1:]]
            if (got['day'] != day or not got['when'][0].startswith(f'Moon: {name}, ')
                    or actual_advice != expected_advice):
                plan_errors.append(f'{iso} {pick} Plan {got}')
    print(f'Plan across Pacific midnight — {2 * len(MIDNIGHTS) - len(plan_errors)}/{2 * len(MIDNIGHTS)} passed')
    failures.extend(plan_errors)
    checks = pacific['checks']
    assert len(checks) == 3 * (len(MIDNIGHTS) + 5)
    print(f"Moon on today's and selected dates — {checks.count(None)}/{len(checks)} passed")
    failures.extend(error for error in checks if error)
    retained = pacific['retained']
    assert len(retained) == 4
    print(f"Plan kept open across a date or phase change — {retained.count(None)}/4 passed")
    failures.extend(error for error in retained if error)
    if pacific != tokyo:
        failures.append('The readings differ between Pacific and Tokyo device clocks')

    for failure in failures:
        print(f'FAIL {failure}')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
