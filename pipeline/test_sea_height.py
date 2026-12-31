"""Daily height subset, entirely from invented local NetCDF data."""
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout
from io import StringIO
import subprocess

import numpy as np
import xarray as xr

import sea_height as sea


TODAY = date(2026, 12, 11)
LOGIN = dict(COPERNICUSMARINE_SERVICE_USERNAME="test", COPERNICUSMARINE_SERVICE_PASSWORD="test")


def invented(day=TODAY, region="both"):
    # The product uses cell centers, not whole multiples of 1/8 degree.
    south, north, west, east = {"main": (30.3, 34.5, -120.6, -115.8),
                                "baja": (21.9, 31.95, -118.8, -108.9),
                                "both": (21.9, 34.5, -120.6, -108.9)}[region]
    lat = np.arange(-89.9375, 90, .125)
    lon = np.arange(-179.9375, 180, .125)
    lat = lat[(lat >= south) & (lat <= north)]
    lon = lon[(lon >= west) & (lon <= east)]
    data = np.full((1, len(lat), len(lon)), .25)
    data[0, 0, :3] = np.nan, -1.50, 1.50
    return xr.Dataset({"adt": (("time", "latitude", "longitude"), data,
                               {"units": "m", "standard_name": "sea_surface_height_above_geoid"})},
                      coords={"time": [np.datetime64(str(day), "ns")], "latitude": lat, "longitude": lon})


class HeightTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / 'site' / 'sea-height.json'
        self.state = self.root / 'state'

    def run_day(self, provider, day=TODAY, enabled=True, env=LOGIN, region='both'):
        return sea.update(self.out, self.state, day, region, enabled, env, provider)

    def test_no_complete_cell(self):
        d = invented()
        before = sea.read(d, TODAY, 'both')
        # Alternating empty rows leave thousands of isolated measurements.
        d.adt.values[:, ::2, :] = np.nan
        with self.assertRaises(ValueError):
            sea.read(d, TODAY, 'both')
        before['mm'] = [None if i//before['nx']%2 == 0 else x for i,x in enumerate(before['mm'])]
        self.assertIsNone(sea.valid_grid(before, 'both', TODAY))
        # A grid with gaps and a whole cell is still usable.
        d.adt.values[0, 2, :2] = .25
        self.assertIsNotNone(sea.valid_grid(sea.read(d, TODAY, 'both'), 'both', TODAY))

    def test_published_attempt_precedes_a_killed_read(self):
        kept = self.root / "kept"
        yesterday = TODAY - timedelta(days=1)
        sea.save(kept, dict(sea.read(invented(yesterday), TODAY, "both"), attempt=str(yesterday)))
        call = Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            sea.from_previous(self.out, kept, TODAY, 'both', True, LOGIN, call)
        saved = json.loads(self.out.read_bytes())
        self.assertEqual((saved["attempt"], saved["day"]), (str(TODAY), str(yesterday)))
        sea.from_previous(self.root/"next", self.out, TODAY, 'both', True, LOGIN, call)
        call.assert_called_once()

    def test_failed_install_keeps_budget_and_chart(self):
        yesterday = TODAY - timedelta(days=1)
        kept = self.root / "kept"
        sea.save(kept, dict(sea.read(invented(yesterday), TODAY, "both"), attempt=str(yesterday)))
        with patch('subprocess.run', side_effect=OSError("sensitive request")) as run:
            log = StringIO()
            with redirect_stdout(log):
                sea.from_previous(self.out, kept, TODAY, 'both', True, LOGIN)
            self.assertEqual(self.out.read_bytes(), kept.read_bytes())
            self.assertEqual(len(log.getvalue().splitlines()), 1)
            self.assertNotIn("sensitive", log.getvalue())
            self.assertTrue(run.called)
            sea.update(self.out, self.state, TODAY, "both", True, LOGIN)
            self.assertFalse(list(self.state.glob("*.attempt")))

    def test_toolbox_only_on_due_read(self):
        kept = self.root / 'kept'
        with patch('subprocess.run', side_effect=OSError("unexpected")) as run:
            sea.from_previous(self.out, [self.root/'missing', kept], TODAY, 'both', True, LOGIN, site_404=True)
            sea.from_previous(self.out, kept, TODAY, 'both', True, LOGIN)
            sea.from_previous(self.out, kept, TODAY+timedelta(days=1), 'both', True, {})
            sea.from_previous(self.out, kept, TODAY+timedelta(days=1), 'both', False, LOGIN)
            self.state.mkdir()
            (self.state / (str(TODAY)+'.attempt')).touch()
            sea.update(self.out, self.state, TODAY, 'both', True, LOGIN)
            run.assert_not_called()

    def test_isolated_process_publishes_without_echoing_output(self):
        # Use a temporary copy of the reader with a local stand-in for the toolbox.
        import sys
        script = self.root / "sea_height.py"
        script.write_bytes(Path(sea.__file__).read_bytes())
        (self.root / "copernicusmarine.py").write_text(
            "import sys\n"
            f"sys.path.insert(0, {str(Path(xr.__file__).parent.parent)!r})\n"
            f"sys.path.insert(0, {str(Path(__file__).parent.resolve())!r})\n"
            "from test_sea_height import invented\n"
            "def open_dataset(**kw):\n"
            "    assert kw['username'] == kw['password'] == 'test'\n"
            "    print('sensitive request', file=sys.stderr)\n"
            "    print('sensitive request')\n"
            "    return invented()\n")
        prev = self.root / 'previous'
        sea.save(prev, dict(v=1, region='both', day=None, attempt=None))
        with patch.object(sea, '__file__', str(script)), patch.object(sea, 'toolbox', return_value=sys.executable) as setup:
            log = StringIO()
            with redirect_stdout(log):
                sea.from_previous(self.out, prev, TODAY, 'both', True, dict(os.environ, **LOGIN))
                sea.from_previous(self.root/'later', self.out, TODAY, 'both', True, dict(os.environ, **LOGIN))
            setup.assert_called_once()
        self.assertEqual(log.getvalue(), '')
        self.assertEqual(json.loads(self.out.read_bytes())['day'], str(TODAY))

    def test_toolbox_timeout_leaves_attempt_and_old_grid(self):
        old = self.root / 'previous'
        yesterday = TODAY - timedelta(days=1)
        sea.save(old, dict(sea.read(invented(yesterday), TODAY, "both"), attempt=str(yesterday)))
        published = []

        def timeout(command, **kw):
            published.append(json.loads(self.out.read_bytes())["attempt"])
            raise subprocess.TimeoutExpired("sensitive request", 300)

        log = StringIO()
        with patch.object(sea, 'toolbox', return_value='venv/python'), \
             patch('subprocess.run', side_effect=timeout) as child, redirect_stdout(log):
            sea.from_previous(self.out, old, TODAY, 'both', True, LOGIN)
            sea.from_previous(self.root/"retry", self.out, TODAY, 'both', True, LOGIN)
        child.assert_called_once()
        self.assertEqual(published, [str(TODAY)])
        self.assertNotIn('test', child.call_args.args[0])
        kw = child.call_args.kwargs
        self.assertEqual((kw["stdout"], kw["stderr"]), (subprocess.DEVNULL, subprocess.DEVNULL))
        self.assertEqual(len(log.getvalue().splitlines()), 1)
        self.assertNotIn("sensitive", log.getvalue())
        self.assertEqual(json.loads(self.out.read_bytes())['day'], str(yesterday))

    def test_toolbox_pin_reuse_and_repair(self):
        with patch.object(sea, "CM_ENV", self.root / "cmenv"), patch("subprocess.run") as run:
            py = sea.toolbox()
            commands = [c.args[0] for c in run.call_args_list]
            self.assertEqual(commands[0][1:3], ["-m", "venv"])
            self.assertIn("copernicusmarine==2.5.0", commands[1])
            self.assertEqual(str(py), str(self.root / "cmenv/bin/python"))
            self.assertTrue(all(str(c[0]) == str(py) for c in commands[1:]))
            self.assertTrue(all(c.kwargs.get("check") for c in run.call_args_list))
            py.parent.mkdir(parents=True)
            py.touch()
            run.reset_mock()
            self.assertEqual(sea.toolbox(), py)
            run.assert_called_once()
            run.reset_mock()
            run.side_effect = [subprocess.CalledProcessError(1, "probe"), None, None]
            self.assertEqual(sea.toolbox(), py)
            self.assertIn("copernicusmarine==2.5.0", run.call_args_list[1].args[0])

    def test_cli_write_failure_is_one_safe_warning(self):
        log = StringIO()
        with patch("sys.argv", ["sea_height.py","--enable","--out",str(self.out),"--previous","old"]), \
             patch.object(sea,"from_previous",side_effect=OSError("sensitive request")), redirect_stdout(log):
            sea.main()
        self.assertEqual(len(log.getvalue().splitlines()), 1)
        self.assertIn("warning", log.getvalue().lower())
        self.assertNotIn("sensitive", log.getvalue())

    def test_off_and_missing_login(self):
        call = Mock()
        self.run_day(call, enabled=False)
        self.run_day(call, env={})
        self.run_day(call, env={**LOGIN, 'COPERNICUSMARINE_SERVICE_PASSWORD': ' '})
        call.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_invented_file_both_areas_and_next_publish(self):
        path = self.root / 'sample.nc'
        invented().to_netcdf(path, engine='scipy', encoding={'adt': dict(dtype='int32', scale_factor=.0001,
                                                                       _FillValue=-2147483647)})
        call = Mock(return_value=xr.open_dataset(path, engine='scipy'))
        self.run_day(call)
        data = json.loads(self.out.read_bytes())
        self.assertEqual(data['day'], '2026-12-11')
        self.assertEqual(data['region'], 'both')
        self.assertEqual(data['mm'][:4], [None, -1500, 1500, 250])
        self.assertLess(self.out.stat().st_size, 65000)
        self.out = self.root / 'second' / 'sea-height.json'
        self.run_day(call)
        self.assertEqual(json.loads(self.out.read_bytes()), data)
        call.assert_called_once()
        self.assertEqual(call.call_args.kwargs['variables'], ['adt'])
        self.assertEqual(call.call_args.kwargs['dataset_id'], 'cmems_obs-sl_glo_phy-ssh_nrt_allsat-l4-duacs-0.125deg_P1D')

    def test_regions_and_grid(self):
        for region in ('main', 'baja', 'both'):
            grid = sea.read(invented(region=region), TODAY, region)
            self.assertEqual(len(grid['mm']), grid['nx'] * grid['ny'])
            self.assertEqual(grid['res'], .125)
        with self.assertRaises(ValueError):
            sea.read(invented(region='main'), TODAY, 'both')

    def test_unavailable_and_invalid_never_retry_that_day(self):
        for i, bad in enumerate((OSError("unavailable"), ValueError("bad data"), invented(TODAY+timedelta(days=4)))):
            call = Mock(side_effect=[bad])
            self.run_day(call, TODAY+timedelta(days=i))
            self.run_day(call, TODAY+timedelta(days=i))
            call.assert_called_once()
            self.assertFalse(self.out.exists())

    def test_reject_wrong_values_units_dates_and_area(self):
        wrong = [invented(TODAY-timedelta(days=8)), invented(TODAY+timedelta(days=1)),
                 invented().rename({'adt':'sla'}), invented().isel(latitude=slice(None,None,-1)),
                 invented().assign_coords(time=[np.datetime64('2026-12-11T06:00:00','ns')]),
                 invented().assign_coords(longitude=lambda d: d.longitude + .125)]
        for value in (-1.501, 1.501, np.inf, -2147483647):
            ds = invented()
            ds.adt.values[0, 1, 1] = value
            wrong.append(ds)
        empty = invented()
        empty.adt.values[:] = np.nan
        wrong.append(empty)
        units = invented()
        units.adt.attrs['units'] = 'cm'
        wrong.append(units)
        for i, ds in enumerate(wrong):
            with self.subTest(i=i), self.assertRaises(ValueError):
                sea.read(ds, TODAY, 'both')

    def test_newest_slice_and_age_limits(self):
        source = xr.concat([invented(TODAY-timedelta(days=5)), invented(TODAY-timedelta(days=4))],dim="time")
        self.assertEqual(sea.read(source, TODAY, 'both')['day'], '2026-12-07')
        self.assertEqual(sea.read(invented(TODAY-timedelta(days=7)), TODAY, 'both')['day'], '2026-12-04')

    def test_newer_local_copy_survives_an_older_cache(self):
        self.run_day(Mock(return_value=invented(TODAY - timedelta(days=1))))
        actual = sea.read(invented(), TODAY, "both")
        self.out.write_text(json.dumps(actual))
        self.run_day(Mock(side_effect=OSError("down")), TODAY + timedelta(days=1))
        self.assertEqual(json.loads(self.out.read_bytes())["day"], actual["day"])
        self.out = self.root / "fresh" / "sea-height.json"
        self.run_day(Mock(), TODAY + timedelta(days=1))
        self.assertEqual(json.loads(self.out.read_bytes()), actual)

    def test_damaged_state_and_bad_subset_cannot_replace_a_good_site(self):
        self.run_day(Mock(return_value=invented()))
        good = self.out.read_bytes()
        (self.state / "both.json").write_bytes(b"not a chart")
        self.run_day(Mock(return_value=invented(region='main')), TODAY+timedelta(days=1))
        self.assertEqual(self.out.read_bytes(), good)
        self.assertEqual((self.state / "both.json").read_bytes(), good)

    def test_shared_daily_budget_across_region_settings(self):
        request = Mock(return_value=invented(region="main"))
        self.run_day(request, region="main")
        self.run_day(request, region="baja")
        self.assertEqual(request.call_count, 1)
        self.assertEqual(request.call_args.kwargs["minimum_latitude"], 30.3)
        self.assertEqual(request.call_args.kwargs["maximum_longitude"], -115.8)

    def test_late_response_cannot_roll_back_tomorrow(self):
        tomorrow = TODAY + timedelta(days=1)
        newer = invented(tomorrow)
        newer.adt.values[0, 1, 1] = .72

        def late(**request):
            # A second runner completes the next day's publish before this response.
            self.run_day(Mock(return_value=newer), tomorrow)
            return invented()

        self.run_day(late)
        expected = sea.read(newer, tomorrow, 'both')
        for path in (self.out, self.state / 'both.json'):
            self.assertEqual(json.loads(path.read_bytes()), expected)
        self.out = self.root / 'third' / 'sea-height.json'
        retry = Mock()
        self.run_day(retry, tomorrow)
        retry.assert_not_called()
        self.assertEqual(json.loads(self.out.read_bytes()), expected)

    def test_broken_local_state_still_publishes_valid_output(self):
        (self.state / 'both.json').mkdir(parents=True)
        self.run_day(Mock(return_value=invented()))
        self.assertEqual(json.loads(self.out.read_bytes())['day'], str(TODAY))

    def test_keep_last_good_with_its_own_date(self):
        self.run_day(Mock(return_value=invented()))
        good = self.out.read_bytes()
        for n, value in [(1, invented(TODAY-timedelta(days=1))), (2, invented(region="baja")),
                         (3, OSError("server down")), (8, invented())]:
            self.out = self.root / str(n) / 'sea-height.json'
            self.run_day(Mock(side_effect=[value]), TODAY+timedelta(days=n))
            self.assertEqual(self.out.read_bytes(), good)


    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
    def test_modes(self):
        mask = os.umask(0o077)
        try:
            self.run_day(Mock(return_value=invented()))
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o644)
            self.assertEqual(self.out.parent.stat().st_mode & 0o777, 0o755)
        finally:
            os.umask(mask)

    def test_republish_without_login_on_fresh_machine(self):
        old = self.root / 'old'
        sea.save(old, dict(sea.read(invented(), TODAY, 'both'), attempt=str(TODAY)))
        call = Mock()
        sea.from_previous(self.out, old, TODAY+timedelta(days=1), 'both', True, {}, call)
        self.assertEqual(self.out.read_bytes(), old.read_bytes())
        call.assert_not_called()

    def test_site_missing_and_failed_read_keeps_grid_and_attempt(self):
        old = self.root / 'kept'
        sea.save(old, dict(sea.read(invented(), TODAY, 'both'), attempt=str(TODAY)))
        tomorrow = TODAY+timedelta(days=1)
        call = Mock(side_effect=OSError("provider unavailable"))
        sea.from_previous(self.out, [self.root/'missing',old], tomorrow, 'both', True, LOGIN, call)
        self.assertEqual(json.loads(self.out.read_bytes())['day'], str(TODAY))
        retry = self.root / 'retry'
        sea.from_previous(retry, [old,self.out], tomorrow, 'both', True, LOGIN, call)
        self.assertEqual(retry.read_bytes(), self.out.read_bytes())
        call.assert_called_once()

    def test_two_daily_slices_for_pacific_midnight(self):
        yesterday = TODAY-timedelta(days=1)
        pair = xr.concat([invented(yesterday), invented()], dim='time')
        self.run_day(Mock(return_value=pair))
        grid = json.loads(self.out.read_bytes())
        self.assertEqual(grid['day'], str(TODAY))
        self.assertEqual(grid['prior'], sea.read(invented(yesterday), TODAY, 'both'))

    def test_repair_prior_independently_from_both_copies(self):
        prior = sea.read(invented(TODAY-timedelta(days=1)), TODAY, 'both')
        grid = dict(sea.read(invented(), TODAY, 'both'), attempt=str(TODAY), prior=prior)
        bad, good = self.root / "short", self.root / "valid"
        sea.save(good, grid)
        sea.save(bad, dict(grid, prior=dict(prior,mm=prior['mm'][:-1])))
        call = Mock()
        for order in ([bad,good],[good,bad],[bad]):
            sea.from_previous(self.out,order,TODAY,'both',True,LOGIN,call)
            item = json.loads(self.out.read_bytes())
            self.assertEqual(item.get("prior"), prior if len(order)>1 else None)
        call.assert_not_called()

    def test_attempt_survives_invalid_pixels(self):
        bad, good = self.root / 'bad', self.root / 'good'
        older = TODAY-timedelta(days=1)
        sea.save(good,dict(sea.read(invented(older),TODAY,"both"),attempt=str(older)))
        sea.save(bad,dict(sea.read(invented(),TODAY,"both"),mm=[],attempt=str(TODAY)))
        call = Mock()
        for copies in ([bad,good],[good,bad]):
            sea.from_previous(self.out,copies,TODAY,'both',True,LOGIN,call)
            call.assert_not_called()
            self.assertEqual(json.loads(self.out.read_bytes())["day"],str(older))

    def test_published_attempt_is_the_budget_on_a_fresh_machine(self):
        prev = self.root / "previous.json"
        prev.write_text(json.dumps(dict(v=1, region="both", day=None, attempt=None)))
        call = Mock(side_effect=[invented(), OSError("unavailable")])
        for n, day in enumerate((TODAY, TODAY, TODAY+timedelta(days=1), TODAY+timedelta(days=1))):
            out = self.root / str(n) / "sea-height.json"
            sea.from_previous(out, prev, day, 'both', True, LOGIN, call)
            result = json.loads(out.read_bytes())
            self.assertEqual(result['attempt'], str(day))
            self.assertEqual(result['day'], str(TODAY))
            self.assertEqual(call.call_count, n//2+1)
            prev = out

    def test_first_site_404_seeds_both_copies_without_a_request(self):
        prev, kept = self.root / "missing", self.root / "kept/height.json"
        call = Mock(return_value=invented())
        for enabled, missing in ((False, True), (True, False)):
            sea.from_previous(self.out, [prev, kept], TODAY, 'both', enabled, LOGIN, call, site_404=missing)
            self.assertFalse(kept.exists() or self.out.exists())
        sea.from_previous(self.out, [prev, kept], TODAY, 'both', True, LOGIN, call, site_404=True)
        for p in (kept, self.out):
            self.assertEqual(json.loads(p.read_bytes()), dict(v=1, region="both", day=None, attempt=str(TODAY)))
            self.assertEqual(p.stat().st_mode & 0o777, 0o644)
        self.out.unlink()
        sea.from_previous(self.out, [prev, kept], TODAY, 'both', True, LOGIN, call, site_404=True)
        call.assert_not_called()
        sea.from_previous(self.out, [prev, kept], TODAY+timedelta(days=1), 'both', True, LOGIN, call, site_404=True)
        call.assert_called_once()

    def test_site_404_never_overwrites_a_kept_chart_or_unreadable_file(self):
        prev, kept = self.root / "missing", self.root / "kept"
        kept.write_bytes(b"damaged")
        call = Mock(return_value=invented())
        sea.from_previous(self.out, [prev, kept], TODAY, 'both', True, LOGIN, call, site_404=True)
        self.assertEqual(kept.read_bytes(), b"damaged")
        self.assertFalse(self.out.exists())
        good = dict(sea.read(invented(), TODAY, 'both'), attempt=str(TODAY))
        sea.save(kept, good)
        sea.from_previous(self.out, [prev, kept], TODAY, 'both', True, LOGIN, call, site_404=True)
        self.assertEqual(json.loads(self.out.read_bytes())["day"], good["day"])
        call.assert_not_called()

    def test_unreadable_previous_cannot_trigger_a_call(self):
        call = Mock(return_value=invented())
        prev = self.root / "missing"
        for bad in (None, b'broken', b'{}', b'{"v":1,"region":"both","day":null,"attempt":"2099-01-01"}'):
            if bad: prev.write_bytes(bad)
            sea.from_previous(self.out, prev, TODAY, 'both', True, LOGIN, call)
        call.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_empty_day_also_remembers_failure_and_no_login_does_nothing(self):
        prev = self.root / 'seed'
        prev.write_text(json.dumps(dict(v=1, region="both", day=None, attempt=None)))
        call = Mock(side_effect=OSError("down"))
        for enabled, env in ((False, LOGIN), (True, {})):
            sea.from_previous(self.out, prev, TODAY, 'both', enabled, env, call)
        self.assertFalse(self.out.exists())
        sea.from_previous(self.out, prev, TODAY, 'both', True, LOGIN, call)
        other = self.root / 'fresh' / 'grid.json'
        sea.from_previous(other, self.out, TODAY, 'both', True, LOGIN, call)
        self.assertIsNone(json.loads(other.read_bytes())['day'])
        self.assertEqual(json.loads(other.read_bytes())['attempt'], str(TODAY))
        call.assert_called_once()


if __name__ == '__main__':
    unittest.main()
