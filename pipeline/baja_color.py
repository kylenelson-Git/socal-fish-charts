"""Opt-in Copernicus daily Baja water color, OCEANCOLOUR_GLO_BGC_L4_NRT_009_102.

This gap-filled level 4 product includes estimates under clouds. Values are
milligrams chlorophyll a per cubic metre. The app's c8 stores 60 steps per
decade, with 255 left empty. The accepted 0.01–100 range is our own guard.
Use --previous twice for the published copy and retained build copy.
"""
import argparse
import base64
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import numpy as np



DATASET = "cmems_obs-oc_glo_bgc-plankton_nrt_l4-gapfree-multi-4km_P1D"
CREDIT = ("Generated using E.U. Copernicus Marine Service Information. "
          "Generated using CMEMS Products, production centre ACRI-ST. "
          "https://doi.org/10.48670/moi-00279")
SOUTH, NORTH, WEST, EAST = 21.90, 31.95, -118.80, -108.90


def centers(origin, low, high):
    axis = (np.arange(48 * -origin) + .5) / 24 + origin
    return axis[(axis >= low) & (axis <= high)]


LAT = centers(-90, SOUTH, NORTH)
LON = centers(-180, WEST, EAST)
GRID = dict(v=1, region="baja", lat0=float(LAT[0]), lon0=float(LON[0]),
            nx=len(LON), ny=len(LAT), res=1/24, credit=CREDIT)


def read(dataset, today):
    data = dataset.get("CHL")
    if (data is None or data.dims != ("time", "latitude", "longitude")
            or data.attrs.get("units") != "milligram m-3"
            or data.attrs.get("standard_name") != "mass_concentration_of_chlorophyll_a_in_sea_water"
            or data.shape[1:] != (len(LAT), len(LON))
            or not np.allclose(data.latitude.values, LAT, rtol=0, atol=1.5e-5)
            or not np.allclose(data.longitude.values, LON, rtol=0, atol=1.5e-5)):
        raise ValueError("not the requested chlorophyll grid")
    times = data.time.values
    if (not len(times) or times.dtype.kind != 'M' or np.isnat(times).any()
            or (times != times.astype('datetime64[D]')).any() or (times[1:] <= times[:-1]).any()):
        raise ValueError("invalid daily times")
    day = times[-1].astype('datetime64[D]').item()
    if not today - timedelta(days=7) <= day <= today:
        raise ValueError("color date outside available week")
    values = data.isel(time=-1).values
    if (values.dtype.kind not in "fi" or np.isnan(values).all() or
            np.nanmin(values) < float(np.float32(.01)) or np.nanmax(values) > 100):
        raise ValueError("invalid chlorophyll in mg/m³")
    cells = np.full(values.shape, 255, dtype=np.uint8)
    valid = np.isfinite(values)
    cells[valid] = np.rint((np.log10(values[valid].astype(float)) + 2) * 60)
    return dict(GRID, day=str(day), chl="c8:" + base64.b64encode(cells.tobytes()).decode())


def cached(path, today):
    try:
        data = json.loads(path.read_bytes())
        if (all(data[key] == val for key, val in GRID.items())
                and date.fromisoformat(data["day"]).isoformat() == data["day"] <= str(today)
                and isinstance(data["chl"], str) and data["chl"].startswith("c8:")):
            cells = base64.b64decode(data["chl"][3:], validate=True)
            if len(cells) == len(LAT)*len(LON) and min(cells) != 255 and all(x <= 240 or x == 255 for x in cells):
                return data
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return None


def save(path, grid):
    raw = json.dumps(grid, separators=(',', ':'), allow_nan=False).encode()
    if not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.parent.chmod(0o755)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(raw)
            tmp.close()
            pending.chmod(0o644)
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def provider(**request):
    import copernicusmarine
    return copernicusmarine.open_dataset(**request)


@contextmanager
def publish_lock(state):
    # Only the final read/compare/replace is serialized, never the remote read.
    with (state / "publish.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield  # closing the descriptor releases the lock on either platform


def publish(out, state, today, candidate):
    last = state / "last.json"
    with publish_lock(state):
        # A slow attempt may finish after another UTC day has already run.
        latest = today
        for marker in state.glob("????-??-??.attempt"):
            try:
                latest = max(latest, date.fromisoformat(marker.stem))
            except ValueError:
                continue
        stored = cached(last, latest)
        local = cached(out, latest)
        color = max((grid for grid in (stored, local, candidate) if grid),
                      key=lambda grid: grid["day"], default=None)
        if not color:
            return
        if color != stored:
            try:
                save(last, color)
            except OSError:
                print("Baja color state unavailable. Publishing the verified output only.")
        if color != local:
            save(out, color)


def update(out, state, today, enabled, env, fetch=provider):
    if not enabled:
        return
    user = env.get("COPERNICUSMARINE_SERVICE_USERNAME", "").strip()
    password = env.get("COPERNICUSMARINE_SERVICE_PASSWORD", "").strip()
    if not (user and password):
        return
    state.mkdir(parents=True, exist_ok=True)
    candidate = None
    # Claim before opening the dataset, including failed attempts. A second
    # hourly build only republishes.
    marker = state / (today.isoformat() + ".attempt")
    try:
        marker.touch(exist_ok=False)
    except FileExistsError:
        pass
    else:
        try:
            with fetch(dataset_id=DATASET, variables=["CHL"], username=user, password=password,
                       minimum_latitude=SOUTH, maximum_latitude=NORTH,
                       minimum_longitude=WEST, maximum_longitude=EAST,
                       coordinates_selection_method="inside",
                       start_datetime=f"{today - timedelta(days=7)}T00:00:00",
                       end_datetime=f"{today}T00:00:00") as source:
                candidate = read(source, today)
        except Exception:  # remote errors can include the request, so never print them
            print("Baja color unavailable or invalid. No further attempt today.")
    publish(out, state, today, candidate)


def previous_state(path, today):
    try:
        old = json.loads(path.read_bytes())
        if old['v'] != 1 or old['region'] != 'baja':
            return None
        attempt = old['attempt']
        if attempt is not None and not (date.fromisoformat(attempt).isoformat() == attempt <= str(today)):
            return None
        if attempt is None:
            return old if old.get("day", False) is None else None
        if not cached(path, today) or old["day"] > attempt:
            # Preserve the request budget even if the pixels are damaged.
            return dict(v=1, region="baja", day=None, attempt=attempt)
        return old
    except (OSError, ValueError, TypeError, KeyError):
        return None


def from_previous(out, previous, today, enabled, env, fetch=provider):
    """Use --previous twice for the site and a redundant kept copy.

    Seed once with {"v":1,"region":"baja","day":null,"attempt":null}.
    Missing or invalid published state is never permission to make a request.
    """
    if not enabled:
        return
    paths = previous if isinstance(previous, (list, tuple)) else [previous]
    copies = [item for path in paths if (item := previous_state(path, today))]
    if not copies:
        print("Published Baja color state unreadable. No Copernicus request.")
        return
    old = max(copies, key=lambda item: item["day"] or "").copy()
    attempt = max((item["attempt"] or "" for item in copies)) or None
    old["attempt"] = attempt
    if attempt == str(today) or not all(env.get("COPERNICUSMARINE_SERVICE_" + key, "").strip()
                                        for key in ("USERNAME", "PASSWORD")):
        if attempt:
            save(out, old)
        return
    # Work in a new directory even when an old build left a file in the site.
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        result = root / 'grid.json'
        if old['day'] is not None:
            save(result, old)
        update(result, root / 'state', today, True, env, fetch)
        data = cached(result, today) or dict(v=1, region='baja', day=None)
        save(out, {**data, 'attempt': str(today)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--enable', action='store_true')
    parser.add_argument('--out', type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--state', type=Path)
    source.add_argument('--previous', type=Path, action='append')
    args = parser.parse_args()
    runner = from_previous if args.previous else update
    runner(args.out, args.previous or args.state, datetime.now(timezone.utc).date(), args.enable, os.environ)


if __name__ == "__main__":
    main()
