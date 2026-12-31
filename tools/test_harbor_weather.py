"""Offline evidence for the harbor weather budget. All clocks, runs and readings are invented."""
import datetime as dt
from pathlib import Path
from email.utils import formatdate
import json
import sys
import xml.etree.ElementTree as ET
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
import harbor_weather as h


START = int(dt.datetime(2026, 12, 11, 6, tzinfo=dt.timezone.utc).timestamp())


def stamp(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def history(*offsets):
    return [dict(id=i+200, run_number=i+100, workflow_id=15, path='.github/workflows/daily.yml',
                 run_attempt=1, head_branch='main', event='workflow_dispatch', display_title=h.CANDIDATE,
                 created_at=stamp(START+t), status='in_progress' if i == len(offsets) else 'completed')
            for i, t in enumerate((-60, *offsets))][::-1]


def deadline(rows, at):
    return h.deadline(rows, rows[0]['id'], rows[0]['run_number'], START + at)


class Budget(unittest.TestCase):
    def test_short_rebuild_and_failed_attempt_still_count(self):
        first = history(0)
        self.assertEqual(deadline(first, 340), START + h.WINDOW)
        for outcome in ['failure', 'cancelled', 'success', 'timed_out']:
            rows = history(0, 2700)
            rows[1]['conclusion'] = outcome
            self.assertIsNone(deadline(rows, 2800), outcome)
        self.assertIsNone(deadline(history(0, 3601), 3700))
        self.assertIsNotNone(deadline(history(0, 2700, 5400), 5500))

    def test_quick_does_not_displace_the_first_hourly_run(self):
        rows = history(60, 1400, 2400)
        for r in rows[1:3]:
            r['display_title'] = h.OTHER
        self.assertIsNotNone(deadline(rows, 2450))
        rows[0]['display_title'] = h.OTHER
        self.assertIsNone(deadline(rows, 2450))

    def test_delays_clock_and_block_boundary(self):
        self.assertIsNone(deadline(history(10), 9))
        self.assertIsNone(deadline(history(0), h.WINDOW))
        self.assertIsNone(deadline(history(5*3600), 5*3600+1))
        self.assertIsNotNone(deadline(history(0), 0))
        self.assertIsNone(deadline(history(0, 20), 40))

    def test_incomplete_or_ambiguous_history(self):
        rows = history(30, 6000)
        for bad in [[], rows[:-1], rows[::2], rows + [rows[1]], [rows[0], None, rows[-1]]]:
            self.assertIsNone(h.deadline(bad, 202, 102, START+6005))
        for k, v in [('created_at', 'bad'), ('run_number', 77), ('id', 202), ('workflow_id', 99),
                     ('path', 'other'), ('display_title', ''), ('created_at', stamp(START+6100))]:
            bad = history(30, 6000)
            bad[1][k] = v
            self.assertIsNone(deadline(bad, 6005), (k, v))
        for k, v in [('run_attempt', 2), ('head_branch', 'other'), ('event', 'push'), ('status', 'completed')]:
            bad = history(30)
            bad[0][k] = v
            self.assertIsNone(deadline(bad, 100), (k, v))

    def test_all_reservations_have_a_full_hour_between_windows(self):
        for gap in [420, 1200, 2400, 2700, 3600, 4800, 5500]:
            last_end = 0
            offsets = []
            for t in range(0, 6*3600, gap):
                offsets.append(t)
                until = deadline(history(*offsets), t)
                if until:
                    self.assertGreaterEqual(START+t-last_end, 3600)
                    last_end = until
            self.assertLessEqual(last_end + 3600, START + 6*3600)

    def test_claim_is_once_even_after_an_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / 'used'
            self.assertTrue(h.claim(marker))
            self.assertFalse(h.claim(marker))
            self.assertFalse(h.claim(Path(tmp) / 'absent' / 'used'))


class FakeClock:
    now = START + 100

    def time(self):
        return self.now

    def monotonic(self):
        return self.now - START

    def sleep(self, seconds):
        self.now += seconds


class Batch(unittest.TestCase):
    def run_batch(self, *, robots=b'User-agent: *\nDisallow:\n', stop_at=None, rows=None,
                  offset=0, overrides=None, pause=0):
        clock = FakeClock()
        calls = []

        def get(host, path, limit, accept):
            calls.append((host, path, clock.time()))
            if stop_at == len(calls):
                raise ValueError('refused')
            if host == 'api.github.com':
                data = {'workflow_runs': history(0) if rows is None else rows}
                return formatdate(clock.time()+offset, usegmt=True), 'application/json', json.dumps(data)
            if path == '/robots.txt':
                clock.sleep(pause)
                return '', 'text/plain', robots
            data = {'stationId': path.split('/')[2], 'timestamp': stamp(START+60),
                    'temperature': {'value': 0, 'unitCode': 'wmoUnit:degC'}}
            return '', 'application/geo+json', json.dumps({'properties': data})

        with tempfile.TemporaryDirectory() as tmp:
            env = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY=h.REPO, GITHUB_REF='refs/heads/main',
                       GITHUB_WORKFLOW_REF=f'{h.REPO}/{h.FLOW}@refs/heads/main', GITHUB_RUN_ATTEMPT='1',
                       GITHUB_EVENT_NAME='workflow_dispatch', SFC_LANE='hourly', GITHUB_RUN_ID='201',
                       GITHUB_RUN_NUMBER='101', RUNNER_TEMP=tmp)
            env.update(overrides or {})
            reports = h.stations(env, get, clock)
            before = calls.copy()
            self.assertEqual(h.stations(env, get, clock), {})
            self.assertEqual(calls, before)
        return reports, calls

    def test_single_pass_order_and_pacing(self):
        reports, calls = self.run_batch()
        self.assertEqual(set(reports), {'KOKB', 'KNZY', 'KSBA', 'KOXR'})
        self.assertEqual(len(calls), 6)
        self.assertEqual(calls[0][0], 'api.github.com')
        self.assertEqual([path for host, path, _ in calls if host == h.HOST], ['/robots.txt', *h.PATHS])
        self.assertTrue(all(b[2]-a[2] >= 5 for a, b in zip(calls[1:], calls[2:])))

    def test_fail_closed(self):
        for overrides in [dict(SFC_LANE='quick'), dict(GITHUB_RUN_ATTEMPT='2'), dict(GITHUB_EVENT_NAME='push'),
                          dict(GITHUB_REF='refs/heads/topic'), dict(GITHUB_WORKFLOW_REF='wrong')]:
            self.assertEqual(self.run_batch(overrides=overrides), ({}, []))
        for options in [dict(rows=[]), dict(rows=history(0)[:1]), dict(offset=30), dict(stop_at=1)]:
            reports, calls = self.run_batch(**options)
            self.assertEqual((reports, len(calls)), ({}, 1))
        for robots in [b'', b'error', b'User-agent: *\nDisallow: /', b'User-agent: *\nDisallow: /stations/KOXR',
                       b'User-agent: *\nDisallow: /*latest$', b'User-agent: other\nAllow: /']:
            reports, calls = self.run_batch(robots=robots)
            self.assertEqual((reports, len(calls)), ({}, 2))

    def test_robots_rules_read_alike_on_every_python(self):
        us = h.polite.UA.split('/')[0]
        for text in ['User-agent: *\n# note\nDisallow: /', 'User-agent: *\n\nDisallow: /', 'User-agent: *\nAllow: /\nDisallow: /stations/',
                     f'User-agent: {us}\n\n\nDisallow: /\nUser-agent: *\nAllow: /', 'User-agent: *\nAllow: /x\n\nUser-agent: *\nDisallow: /',
                     f'User-agent: {us}/1.0\nDisallow: /\nUser-agent: *\nAllow: /', f'User-agent: {us}*\nDisallow: /\nUser-agent: *\nAllow: /',
                     f'User-agent: other\nUser-agent: {us.upper()}\nDisallow: /\nUser-agent: *\nDisallow:', 'Disallow: /x\nUser-agent: *\nAllow: /',
                     'User-agent: *\nAllow: /\n# a\x85User-agent: zz\nDisallow: /', f'User-agent: {us} 1.0\nDisallow: /\nUser-agent: *\nAllow: /',
                     'User-agent: *', 'User-agent:\nAllow: /', 'User-agent: *\nDisallow: /%73tations', 'User-agent: *\nDisallow: stations',
                     'User-agent: *\nCrawl-delay: 9\nAllow: /', 'User-agent: *\nSitemap: https://example.com/s.xml\nDisallow: /']:
            self.assertFalse(h.permitted(text.encode()), text)
        for text in ['User-agent: *\nDisallow:', '\ufeffUser-agent: * # all\n\nDisallow: /private\nAllow: /', 'User-agent: other\nDisallow: /\n\nUser-agent: *\nDisallow:',
                     f'User-agent: {us}\nAllow: /']:
            self.assertTrue(h.permitted(text.encode()), text)

    def test_refused_or_late_never_retried(self):
        for stop in range(2, 7):
            reports, calls = self.run_batch(stop_at=stop)
            self.assertEqual(len(calls), stop)
            self.assertEqual(len(reports), max(0, stop-3))
        self.assertEqual(len(self.run_batch(pause=h.WINDOW)[1]), 2)


class Harbor(unittest.TestCase):
    def test_station_identity_age_and_real_zero(self):
        p = {'stationId': 'KNZY', 'timestamp': stamp(START),
             'visibility': {'unitCode': 'wmoUnit:m', 'value': 0},
             'temperature': {'unitCode': 'wmoUnit:degC', 'value': None}}
        read = lambda age: h.reading({'properties': p}, 'KNZY', START+age)
        self.assertEqual(read(14400), {'at': START, 'metres': 0})
        self.assertIsNone(read(14401))
        self.assertIsNone(read(-1))
        p['station'] = 'https://api.weather.gov/stations/KSBA'
        self.assertIsNone(read(30))

    def test_raw_forecast_fields(self):
        times = [dt.datetime.fromtimestamp(START+i*3600, dt.timezone.utc) for i in range(4)]
        params = ET.fromstring("""<parameters><probability-of-precipitation time-layout="r">
          <value>1</value><value>0</value><value/></probability-of-precipitation>
          <weather time-layout="r"><weather-conditions/><weather-conditions><value weather-type="fog"/>
          <value weather-type="thunderstorms"/></weather-conditions><weather-conditions/></weather></parameters>""")
        raw = h.forecast_fields(params, {'r': (times[:-1], times[1:])}, stamp(START))
        self.assertEqual(raw['rain'], [[START, START+3600, 1], [START+3600, START+7200, 0]])
        self.assertEqual(raw['weather'], [[START+3600, START+7200, True, True]])
        self.assertIsNone(h.forecast_fields(params, {'r': (times[:-1], [])}, stamp(START)))

    def test_shared_airports_and_forecast_squares(self):
        self.assertEqual(set(h.AIRPORT.values()), set(h.STATIONS))
        self.assertEqual(len(h.AIRPORT), 6)
        grid = dict(res=.125, nx=45, ny=39, lat0=29.875, lon0=-120.75, built=stamp(START))
        ports = json.loads((Path(__file__).resolve().parents[1]/'web/data/spots.json').read_bytes())['ports']
        expected = [(24,28), (26,26), (28,23), (28,22), (8,36), (11,35), (12,34), (18,33), (18,32),
                    (20,30), (21,31), (23,29), (33,16)]
        self.assertEqual([h.grid_point(port, grid) for port in ports], expected)
        shared = [ports[0], dict(ports[0], n='Synthetic')]
        table = h.forecast(shared, grid, [{'harbor': {'generated': START}}]*1755)
        self.assertEqual(len(table['cells']), 1)
        self.assertIsNone(table['ports']['Synthetic']['airport'])

    def test_age_is_checked_again_at_publication(self):
        clock = FakeClock()
        clock.now = START + 14410
        received = {}
        for station, offset in zip(h.STATIONS, (0, 5, 10, 11)):
            props = {'stationId': station, 'timestamp': stamp(START+offset),
                     'visibility': {'unitCode': 'wmoUnit:m', 'value': 1500}}
            received[station] = h.reading({'properties': props}, station, START+14400)
            self.assertEqual(received[station]['at'], START+offset)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'wind.json'
            wind = {'built': stamp(START+14300)}
            path.write_text(json.dumps(wind))
            h.publish(path, {**wind, 'data': {}}, received, clock=clock)
            saved = json.loads(path.read_text())['harbor']['stations']
            self.assertEqual(saved, {key: received[key] for key in ('KSBA', 'KOXR')})
            self.assertEqual(saved['KSBA']['at'], START+10)
            self.assertEqual(len(received), 4)

    def test_changed_wind_and_stored_timestamps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'wind.json'
            old = {'built': stamp(START), 's': ['!']}
            path.write_text(json.dumps(old))
            with self.assertRaises(ValueError):
                h.publish(path, {'built': stamp(START-1), 'data': {}}, {})
            self.assertEqual(json.loads(path.read_text()), old)
            obs = {'KNZY': {'at': START-120, 'metres': 2000}}
            h.publish(path, {'built': stamp(START), 'data': {}}, obs, clock=FakeClock())
            self.assertEqual(json.loads(path.read_text()), {**old, 'harbor': {'stations': obs}})


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
