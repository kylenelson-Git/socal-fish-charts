"""Run with python3 tools/test_live_terrafin.py. No network or real readings."""
import base64
from datetime import datetime, timezone
import hashlib
import json
import unittest
from urllib.error import HTTPError

import live_terrafin as live

NOW = datetime(2026, 12, 12, 5, tzinfo=timezone.utc)  # 9 PM on Dec 11 in California
DAY = "2026-12-11"
GRID = dict(nx=2, ny=2, res=.02, lat0=30, lon0=-119)
MAIN = 'data/temp-loop/main/index.json'
COLOR = 'data/temp-loop/color/index.json'
SEA = 'data/sea-height.json'


def raw(obj):
    return json.dumps(obj).encode()


def file_row(obj, day=DAY):
    body = raw(obj)
    name = f"{day}.{hashlib.sha256(body).hexdigest()[:16]}.json"
    return dict(day=day, file=name, bytes=len(body), sourceBuilt="2026-12-12T04:00Z"), body


def pack(kind):
    return kind + ':' + base64.b64encode(bytes([0, 0, 0, 255])).decode()


class Release(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.files = {'app.js': b"const CFG={twentyDays:!0, colorDays:true, seaHeight: true, targetSpecies:false};"}
        for area in ('main', 'baja', 'color'):
            frame = dict(v=1, region=area, day=DAY, grid=GRID)
            if area == 'color':
                frame['chl'] = dict(now=pack('c8'), age=pack('i8'), days=['Dec 11'], range=[-1, 1])
            else:
                frame.update(temp=pack('t8' if area == 'main' else 't15'), clear=50, brk=[], note='test',
                             source='test', range=[54, 77])
            row, data = file_row(frame)
            folder = f'data/temp-loop/{area}/'
            self.files[folder+row['file']] = data
            self.files[folder+'index.json'] = raw(dict(v=1, region=area, days=[row], missing=[]))
        crossing = dict(t="2026-12-12T01:00Z", day=DAY, seen=61, grid=GRID, sat='NOAA-20',
                        credit='Invented', t16=pack('t16'))
        row, data = file_row({'v':1,'pass':crossing})
        row.update(t=crossing['t'], seen=61)
        self.files['data/temp-loop/main/'+row['file']] = data
        self.patch(MAIN, passDays=[DAY], passes=[row])
        self.files[SEA] = raw(dict(v=1, day=DAY, attempt='2026-12-12', region='both',
                                   nx=94,ny=101,lat0=21.9375,lon0=-120.5625,res=.125,
                                   mm=[5]*(94*101),credit='Generated using E.U. Copernicus Marine Service Information'))

    def patch(self, path, **values):
        self.files[path] = raw(dict(json.loads(self.files[path]), **values))

    def fetch(self, path):
        self.calls.append(path)
        if path not in self.files:
            raise HTTPError(path, 404, 'absent', {}, None)
        return self.files[path]

    def result(self, fail=False):
        lines, bad = live.check(self.fetch, NOW)
        self.assertEqual(bad, fail, lines)
        return '\n'.join(lines)

    def test_good(self):
        text = self.result()
        self.assertIn("61%", text)
        self.assertIn("1 of 20", text)
        self.assertEqual(len(self.calls), 9)

    def test_off(self):
        self.files['app.js'] = b'const CFG = {twentyDays: false, colorDays: !1, seaHeight:false, targetSpecies:false};'
        self.assertIn('switched off', self.result())
        self.assertEqual(self.calls,['app.js'])

    def test_earlier_version(self):
        self.files['app.js'] = b'const CFG={targetSpecies:!1};'
        self.assertIn("not included", self.result())

    def test_broken_switch(self):
        self.files['app.js'] = b'const CFG={twentyDays:undefined,targetSpecies:false};'
        self.result(True)

    def test_unknown_shell(self):
        self.files['app.js'] = b'<html>unexpected</html>'
        self.assertNotIn('switched off',self.result(True))

    def test_missing_enabled(self):
        self.files.pop(COLOR)
        self.assertIn('404', self.result(True))
        self.assertIn(SEA,self.calls)

    def test_hash_and_length(self):
        name = 'data/temp-loop/main/'+json.loads(self.files[MAIN])['days'][0]['file']
        self.files[name] = b'!' + self.files[name][1:]
        self.assertIn('checksum', self.result(True))
        self.files[name] = b'{}'
        self.assertIn('length', self.result(True))

    def test_untrusted_path_not_requested(self):
        rows = json.loads(self.files[MAIN])['days']
        rows[0]['file']='https://invalid.example/x'
        self.patch(MAIN,days=rows)
        self.result(True)
        self.assertFalse(any('example' in name for name in self.calls))

    def test_empty_pass_day_allowed(self):
        self.patch(MAIN,passes=[])
        self.assertIn('no clear pass', self.result())

    def test_absent_pass_row_and_bad_time(self):
        original = json.loads(self.files[MAIN])
        self.files[MAIN]=raw({k:v for k,v in original.items() if k not in ('passes','passDays')})
        self.assertIn('not recorded', self.result())
        original['passes'][0]['t']='2026-12-11T01:00Z'
        self.files[MAIN]=raw(original)
        self.result(True)

    def test_future_or_stale(self):
        for day in ('2026-12-12','2026-12-07'):
            self.patch(MAIN,days=[file_row({},day)[0]])
            self.result(True)

    def test_height_wrong_or_too_old(self):
        for values in (dict(day='2026-12-01'),dict(day='2026-12-13'),dict(day=DAY,mm=[1]),dict(day=DAY,mm=[1501]*(94*101))):
            self.patch(SEA,**values)
            self.result(True)

    def test_pacific_midnight(self):
        prior=json.loads(self.files[SEA])
        self.patch(SEA,day='2026-12-12',prior=prior)
        self.assertIn('Sea height', self.result())
        self.patch(SEA,prior=None)
        self.result(True)

    def test_seed(self):
        self.files[SEA]=raw(dict(v=1,region='both',day=None,attempt='2026-12-12'))
        self.assertIn('unavailable', self.result(True))

    def test_redirect_blocked(self):
        with self.assertRaises(HTTPError):
            live.NoRedirect().redirect_request(None,None,302,'redirect',{},'https://example.invalid/x')


if __name__ == '__main__':
    unittest.main()
