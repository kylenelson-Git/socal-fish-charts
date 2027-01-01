"""Invented files only. No station requests or satellite downloads."""
import base64
import contextlib
import datetime as dt
import io
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import day_pass as dp
import temp_loop as loop


NOW = dt.datetime(2026, 12, 23, 21, tzinfo=dt.timezone.utc)
NAMES = ['2026122320' + m + '00-STAR-L3U_GHRSST-SSTsubskin-VIIRS_N20-ACSPO_V2.80-v02.0-fv01.0' for m in ('30','40')]
CROSSING = {n: "2026-12-23T20:59:00Z" for n in NAMES}
CSV = ('station,longitude,latitude,time,WTMP\n,degrees_east,degrees_north,UTC,degree_C\n' +
       ''.join(f'{100+i},-119.4,33.1,2026-12-23T20:45:00Z,20.0\n' for i in range(3)))


class Crossing(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.data = self.root/'data'
        self.data.mkdir()
        self.folder = self.root/'in'
        self.folder.mkdir()
        self.enterContext(patch.object(dp, 'HERE', str(self.root)))
        self.enterContext(patch.object(dp, 'DATA', str(self.data)))
        self.enterContext(patch.object(dp, 'BAJA_PASS_CHECK', True, create=True))
        self.enterContext(patch.object(loop, 'BAJA_PASS_CHECK', True, create=True))
        self.enterContext(patch.object(loop, 'KEEP_BAJA_PASSES', True))
        self.enterContext(patch.object(dp,'collect',return_value=CROSSING))
        self.inventory = self.enterContext(patch.object(dp,'station_inventory',create=True,return_value={
            'box':[-121,-108,21,35], 'list':{'at':NOW.timestamp(), 'st':[['100','Test',33.1,-119.4]]}}))
        self.log = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        for name in ('now_buoy.csv','m_buoy.csv'):
            (self.folder/name).write_text(CSV)
        self.map = dict(day='2026-12-22',lat0=22,lon0=-119,res=.5,nx=22,ny=21,
                        temp='t15:'+base64.b64encode(bytes([100])*462).decode())
        (self.data/'baja.json').write_text(json.dumps({'t': self.map}))
        self.south = dp.baja_area()
        self.enterContext(patch.object(dp, 'baja_area',return_value=self.south))
        self.grids('daypass',dp.MAIN)
        self.grids('daypass-baja',self.south)

    def grids(self, base, area, values=(68,68), revision=None):
        folder = self.folder/base
        folder.mkdir(exist_ok=True)
        for name,v in zip(NAMES,values):
            np.savez_compressed(folder/(name+'.npz'),f=np.where(area.water,v,np.nan))
        (folder/'status.json').write_text(json.dumps({
            n:dict(kept=True,updated=revision or CROSSING[n],
                   revisionHash=hashlib.sha256((folder/(n+'.npz')).read_bytes()).hexdigest()) for n in NAMES}))

    def build(self, region='baja'):
        dp.run(NOW,{'SFC_BAJA_PASS':'1','SFC_DAY_PASS':'1','SFC_PASS_ROW':'1'},region=region)
        return json.loads((self.data/('daypass-baja.json' if region=='baja' else 'daypass.json')).read_text())

    def test_approved(self):
        self.assertEqual(self.build('main')['pass']['buoys'],dict(n=3,mid=0))
        south = self.build()['pass']
        self.assertIsNotNone(south)
        self.assertEqual(south['buoys'],dict(n=0,mid=None,check='main-only'))
        self.assertIn('median +3.00 F',self.log.getvalue())
        self.assertIn('IQR 0.00 F',self.log.getvalue())
        self.assertEqual(len(self.saved()),1)
        with patch.object(dp,'BAJA_PASS_CHECK',False):
            self.assertIsNone(self.build()['pass'])

    def test_publish_main_only(self):
        import check
        main = self.build('main')
        south = self.build()
        def problems(data, baja=True):
            return check.check_daypass(data, now=NOW, baja=baja)
        self.assertEqual(problems(south), [])
        for count, mid in ((0,None),(1,0),(2,0),(3,2.01),(3,-2.01),(3,float('nan'))):
            bad = dict(south['pass'], buoys=dict(n=count,mid=mid))
            self.assertTrue(problems({**south,'pass':bad}))
        for data,baja in [(main,False),(south,True)]:
            bad = dict(data['pass'],buoys=dict(n=3,mid=0,check='main-only'))
            self.assertTrue(problems({**data,'pass':bad},baja))
        self.assertTrue(problems({**south,'pass':dict(south['pass'],seen=95)}))
        with patch.object(dp,'BAJA_PASS_CHECK',False):
            self.assertTrue(problems(south))
        proof = self.folder/'daypass'/'checked.json'
        original = json.loads(proof.read_text())
        original['approved'][0][NAMES[0]] = 'superseded'
        proof.write_text(json.dumps(original))
        self.assertTrue(problems(south))
        proof.unlink()
        self.assertTrue(problems(south))

    def saved(self):
        i={'region':'baja'}
        carry=self.root/'saved'
        carry.mkdir(exist_ok=True)
        shards={}
        loop.pass_files(self.data,carry,None,NOW.date(),i,shards,True)
        for k,v in shards.items():
            (carry/k).write_bytes(v)
        (carry/'index.json').write_text(json.dumps(i))
        return i.get('passes',[])

    def test_no_proof(self):
        self.assertIsNone(self.build()['pass'])
        self.build('main')
        self.grids('daypass-baja',self.south,revision='changed')
        self.assertIsNone(self.build()['pass'])

    def test_station_evidence(self):
        self.build('main')
        for name in ('now_buoy.csv','m_buoy.csv'):
            f=self.folder/name
            for body in (None, 'not a csv', CSV.replace('2026-12-23','2026-12-19'), CSV+'500,-114,27,2026-12-23T20:45:00Z,19.0\n'):
                if body is None: f.unlink()
                else: f.write_text(body)
                self.assertIsNone(self.build()['pass'])
            f.write_text(CSV)
        self.inventory.return_value['box']=[-120.7,-115.7,30.2,34.6]
        self.assertIsNone(self.build()['pass'])

    def test_changed_decision(self):
        self.build('main')
        self.build()
        self.assertEqual(len(self.saved()),1)
        # One half fails. The other can still show on Main but not in Baja.
        self.grids('daypass',dp.MAIN,(72,68))
        self.assertIsNotNone(self.build('main')['pass'])
        self.assertIsNone(self.build()['pass'])
        self.assertEqual(self.saved(),[])

    def test_replaced_grid_without_new_status(self):
        self.build('main')
        file = self.folder/'daypass-baja'/(NAMES[0]+'.npz')
        np.savez_compressed(file, f=np.where(self.south.water,65,np.nan))
        self.assertIsNone(self.build()['pass'])

    def test_main_waits_even_with_old_success(self):
        self.build('main')
        self.grids('daypass',dp.MAIN)
        for name in ('now_buoy.csv','m_buoy.csv'):
            (self.folder/name).write_text(''.join(CSV.splitlines(True)[:4]))
        self.assertIsNone(self.build('main')['pass'])
        self.assertIsNone(self.build()['pass'])

    def test_main_does_not_need_the_local_handoff(self):
        (self.folder/'daypass'/'checked.json').mkdir()
        self.assertIsNotNone(self.build('main')['pass'])

    def test_guard_is_observational_only(self):
        self.build('main')
        (self.data/'baja.json').write_text(json.dumps({'t':dict(self.map,temp='broken')}))
        self.assertIsNotNone(self.build()['pass'])

    def test_stale_station_list_or_main_identity(self):
        self.build('main')
        inventory=self.inventory.return_value
        inventory['list']['at']-=31*86400
        self.assertIsNone(self.build()['pass'])
        inventory['list']['at']=NOW.timestamp()
        proof=self.folder/'daypass'/'checked.json'
        original=json.loads(proof.read_text())
        for bad in (dict(sat='other'),dict(built=(NOW-dt.timedelta(days=1)).isoformat()),
                    dict(approved=[{NAMES[0]:CROSSING[NAMES[0]]}])):
            proof.write_text(json.dumps(dict(original,**bad)))
            self.assertIsNone(self.build()['pass'])

    def test_inventory_keeps_the_original_box(self):
        import ndbc_all as n
        import ndbc
        import time
        s = n.empty()
        s["from"] = 42
        clock = NOW.timestamp()
        north = ["100","North",33.1,-119.4]
        south = ["200","South",27,-114]
        s["list"] = {"st":[north],"at":clock-2*86400}
        def listed(w,e,b,t,*args):
            return [row for row in [north,south] if w<=row[3]<=e and b<=row[2]<=t]
        with patch.object(ndbc,"stations",side_effect=listed) as load, patch.object(n,"save"):
            self.assertEqual(n.stations(s,clock,time.monotonic()+5),[north])
            self.assertEqual(load.call_count,1)
        self.assertEqual(s["from"],42)
        self.assertEqual(s["box"],[-120.7,-115.7,30.2,34.6])
        self.assertEqual(s["list"]["st"],[north])
        self.assertEqual(s["rows"],{})
        inventory = s["passList"]
        self.assertEqual(inventory["list"]["st"],[north,south])
        self.inventory.return_value = inventory
        def absent():
            return dp.no_local_buoys(str(self.folder),NOW,self.south)
        self.assertFalse(absent())   # no observation record yet
        hdr = "#STN LAT LON YYYY MM DD hh mm WDIR WSPD GST WVHT DPD MWD ATMP WTMP\n#units\n"
        row = "{} 27 -114 2026 12 23 20 45 90 3 MM MM MM MM 19 {}\n"
        def update(temp,hour="20"):
            text=hdr+row.format("100",18)+row.format("200",temp)
            n.observe_water(s,n.parse(text.replace(" 20 45 ",f" {hour} 45 "),{"100","200"},latest=True),clock)
            self.assertEqual(s['rows'],{})
        update('MM')
        self.assertFalse(absent())  # one missing value is inconclusive
        update('MM','19')
        self.assertFalse(absent())  # two missing readings are still inconclusive
        # Other observations across the complete hourly file window.
        last = int(clock // n.H)-1
        wind = {h*60:[None,"3"]+[None]*6 for h in range(last-n.REACH_H+1,last+1)}
        n.observe_water(s,{"200":wind},clock)
        self.assertTrue(absent())
        update(18)
        self.assertFalse(absent())
        update('MM')
        self.assertFalse(absent())  # known thermometer silent
        # History expires and even the station list may temporarily lose it.
        with patch.object(n,"save"), patch.object(ndbc,"stations",return_value=[north]):
            n.stations(s,clock+11*86400,time.monotonic()+5)
        self.assertIs(s["passList"]["water"]["200"],True)
        self.inventory.return_value = s["passList"]
        self.inventory.return_value["list"]["at"] = clock
        self.assertFalse(absent(), "a missing thermometer is still inside Baja")
        with patch.object(n,"save"), patch.object(ndbc,"stations",side_effect=listed):
            n.stations(s,clock+13*86400,time.monotonic()+5)
        self.assertIs(s["passList"]["water"]["200"],True)

    def test_inventory_age_and_empty(self):
        inv = self.inventory.return_value
        inv['list']['at'] -= 29*86400
        self.assertTrue(dp.no_local_buoys(str(self.folder),NOW,self.south))
        inv['list']['st'] = []
        self.assertFalse(dp.no_local_buoys(str(self.folder),NOW,self.south))

    def test_main_limits(self):
        for v, count, ok in [(70,3,True),(70.1,3,False),(68,2,False)]:
            self.grids('daypass',dp.MAIN,(v,v))
            for name in ('now_buoy.csv','m_buoy.csv'):
                (self.folder/name).write_text(''.join(CSV.splitlines(True)[:count+2]))
            self.assertEqual(self.build('main')['pass'] is not None,ok)
            if not ok: self.assertIsNone(self.build()['pass'])


if __name__ == '__main__':
    unittest.main()
