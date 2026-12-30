"""Local synthetic product subsets only."""
import base64
from datetime import date, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

import numpy as np
import xarray as xr
import baja_color as color


DAY = date(2026, 12, 11)
ENV = dict(COPERNICUSMARINE_SERVICE_USERNAME="test", COPERNICUSMARINE_SERVICE_PASSWORD="test")


def sample(day=DAY):
    lat = (np.arange(4320) + .5) / 24 - 90
    lon = (np.arange(8640) + .5) / 24 - 180
    lat = lat[(lat >= 21.9) & (lat <= 31.95)]
    lon = lon[(lon >= -118.8) & (lon <= -108.9)]
    cells = np.full((1, len(lat), len(lon)), .25, dtype='float32')
    cells[0, 0, :4] = np.nan, .01, 1, 100
    return xr.Dataset({'CHL': (('time', 'latitude', 'longitude'), cells,
                               {'units': 'milligram m-3', 'standard_name': 'mass_concentration_of_chlorophyll_a_in_sea_water'})},
                      coords={'time': [np.datetime64(day, 'ns')], 'latitude': lat.astype('float32'),
                              'longitude': lon.astype('float32')})


class Reader(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / 'state'
        self.out = self.root / 'web' / 'baja-color.json'

    def publish(self, get, day=DAY, enabled=True, env=ENV):
        color.update(self.out, self.state, day, enabled, env, get)

    def test_off_missing_login(self):
        get = Mock()
        self.publish(get, enabled=False)
        self.publish(get, env={})
        self.publish(get, env={**ENV, 'COPERNICUSMARINE_SERVICE_USERNAME': ' '})
        get.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_netcdf_packed_without_flipping_or_filling(self):
        path = self.root / 'sample.nc'
        sample().to_netcdf(path, engine='scipy', encoding={'CHL': {'_FillValue': -999.}})
        get = Mock(return_value=xr.open_dataset(path, engine='scipy'))
        self.publish(get)
        data = json.loads(self.out.read_bytes())
        self.assertEqual(data['day'], str(DAY))
        self.assertEqual(data['region'], 'baja')
        self.assertIn('10.48670/moi-00279', data['credit'])
        self.assertEqual(data['chl'][:3], 'c8:')
        raw = base64.b64decode(data['chl'][3:])
        self.assertEqual(list(raw[:4]), [255, 0, 120, 240])
        self.assertEqual(len(raw), data['nx'] * data['ny'])
        self.assertLess(self.out.stat().st_size, 80000)
        self.assertEqual(get.call_args.kwargs['variables'], ['CHL'])
        self.assertEqual(get.call_args.kwargs['dataset_id'], 'cmems_obs-oc_glo_bgc-plankton_nrt_l4-gapfree-multi-4km_P1D')

    def test_only_newest_slice(self):
        ds = xr.concat([sample(DAY-timedelta(days=1)), sample()], dim='time')
        self.assertEqual(color.read(ds, DAY)['day'], str(DAY))
        with self.assertRaises(ValueError):
            color.read(ds.isel(time=slice(None, None, -1)), DAY)

    def test_wrong_date_area_units_and_cells(self):
        wrong = [sample(DAY+timedelta(days=1)), sample(DAY-timedelta(days=8)),
                 sample().isel(latitude=slice(None, None, -1)), sample().rename({'CHL':'KD'}),
                 sample().assign_coords(longitude=lambda d: d.longitude + .01),
                 sample().assign_coords(time=[np.datetime64('2026-12-11T12', 'ns')])]
        ds = sample()
        ds.CHL.attrs['units'] = 'kg'
        wrong.append(ds)
        for x in (np.inf, -.01, 0, 200, np.nan):
            ds = sample()
            ds.CHL.values[:] = x
            wrong.append(ds)
        for i, ds in enumerate(wrong):
            with self.subTest(i=i), self.assertRaises(ValueError):
                color.read(ds, DAY)

    def test_once_per_day_and_last_good_on_fresh_publish(self):
        fetch = Mock(side_effect=[sample(), OSError("unavailable"), sample().isel(latitude=slice(2, None))])
        self.publish(fetch)
        original = self.out.read_bytes()
        for days in (0, 1, 2):
            self.out = self.root / str(days) / 'baja-color.json'
            for _ in range(2):
                self.publish(fetch, DAY+timedelta(days=days))
            self.assertEqual(self.out.read_bytes(), original)
            self.assertEqual(fetch.call_count, days+1)

    def test_corruption_recovered_from_other_copy(self):
        self.publish(Mock(return_value=sample()))
        good = self.out.read_bytes()
        state = self.state / 'last.json'
        state.write_bytes(b'{}')
        self.publish(Mock())
        self.assertEqual(state.read_bytes(), good)
        self.out.write_bytes(b'bad')
        self.publish(Mock())
        self.assertEqual(self.out.read_bytes(), good)

    def test_older_result_cannot_overwrite_newer(self):
        def late(**kwargs):
            tomorrow = DAY + timedelta(days=1)
            self.publish(Mock(return_value=sample(tomorrow)), tomorrow)
            return sample()
        self.publish(late)
        for path in (self.state / 'last.json', self.out):
            self.assertEqual(json.loads(path.read_bytes())['day'], str(DAY+timedelta(days=1)))

    def test_two_copies_republish_and_remember_failed_day(self):
        prev = self.root / 'seed'
        prev.write_text(json.dumps(dict(v=1, day=None, attempt=None, region='baja')))
        fetch = Mock(side_effect=[sample(), OSError("unavailable")])
        color.from_previous(self.out, [prev], DAY, True, ENV, fetch)
        kept = self.root / 'kept'
        tomorrow = DAY + timedelta(days=1)
        color.from_previous(kept, [self.root / 'unreachable', self.out], tomorrow, True, ENV, fetch)
        site = self.root / 'retry'
        color.from_previous(site, [self.out, kept], tomorrow, True, ENV, fetch)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(site.read_bytes(), kept.read_bytes())
        self.assertEqual(json.loads(site.read_bytes())['attempt'], str(tomorrow))
        self.assertEqual(json.loads(site.read_bytes())['day'], str(DAY))
        self.assertEqual(site.stat().st_mode & 0o777, 0o644)

    def test_fresh_runner_missing_or_damaged_previous_skips_provider(self):
        missing = self.root / 'missing'
        broken = self.root / 'broken'
        broken.write_bytes(b'broken')
        fetch = Mock()
        color.from_previous(self.out, [missing, broken], DAY, True, ENV, fetch)
        fetch.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_attempt_survives_invalid_pixels(self):
        bad, good = self.root / 'bad', self.root / 'good'
        older = DAY-timedelta(days=1)
        color.save(good,dict(color.read(sample(older),DAY),attempt=str(older)))
        color.save(bad,dict(color.read(sample(),DAY),chl="c8:bad",attempt=str(DAY)))
        call = Mock()
        for copies in ([bad,good],[good,bad]):
            color.from_previous(self.out,copies,DAY,True,ENV,call)
            call.assert_not_called()
            self.assertEqual(json.loads(self.out.read_bytes())["day"],str(older))
