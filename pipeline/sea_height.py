"""Optional daily Copernicus sea height subset. Use --previous on fresh runners.

The main chart and Baja share one subset request. Keep its dated grid unchanged
on a bad update. The display must mask coasts and hide grids over seven days old.
"""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import numpy as np


# SEALEVEL_GLO_PHY_L4_NRT_008_046, standard all-satellite daily product
DATASET = "cmems_obs-sl_glo_phy-ssh_nrt_allsat-l4-duacs-0.125deg_P1D"
CREDIT = "Generated using E.U. Copernicus Marine Service Information"
STEP = .125
# South, north, west, east, matching big_cfg.py and baja.py.
BOX = {"main": (30.30, 34.50, -120.60, -115.80), "baja": (21.90, 31.95, -118.80, -108.90)}
BOX["both"] = tuple(fn(a, b) for fn, a, b in zip((min, max, min, max), BOX["main"], BOX["baja"]))


def axes(region):
    south, north, west, east = BOX[region]
    lat = np.arange(-90 + STEP / 2, 90, STEP)
    lon = np.arange(-180 + STEP / 2, 180, STEP)
    return lat[(lat >= south) & (lat <= north)], lon[(lon >= west) & (lon <= east)]


def read(dataset, today, region):
    """Validate the decoded ADT coordinate grid and newest daily slice before packing."""
    lat, lon = axes(region)
    data = dataset.get("adt")
    if (data is None or data.dims != ("time", "latitude", "longitude")
            or data.attrs.get("units") != "m"
            or data.attrs.get("standard_name") != "sea_surface_height_above_geoid"
            or not np.array_equal(data.latitude.values, lat)
            or not np.array_equal(data.longitude.values, lon)):
        raise ValueError("not the requested height grid")
    times = data.time.values
    if (not len(times) or times.dtype.kind != 'M' or np.isnat(times).any()
            or (times != times.astype('datetime64[D]')).any() or (times[1:] <= times[:-1]).any()):
        raise ValueError("invalid daily times")
    day = times[-1].astype('datetime64[D]').item()
    if not today - timedelta(days=7) <= day <= today:
        raise ValueError("height date outside available week")
    field = data.isel(time=-1).values
    if (field.dtype.kind not in 'fi' or np.isinf(field).any() or np.isnan(field).all()
            or np.nanmax(np.abs(field.astype(float))) > 1.5):
        raise ValueError("invalid height in metres")
    # Missing cells remain holes. The two regions share a single set of readings.
    mm = [None if np.isnan(v) else int(v) for v in np.rint(field.astype(float).ravel() * 1000)]
    return dict(v=1, day=day.isoformat(), region=region, lat0=float(lat[0]), lon0=float(lon[0]),
                ny=len(lat), nx=len(lon), res=STEP, mm=mm, credit=CREDIT)


def cached(path, region, today):
    try:
        return valid_grid(json.loads(path.read_bytes()), region, today)
    except (OSError, ValueError):
        return None


def valid_grid(item, region, today):
    try:
        lat, lon = axes(region)
        if (item["v"] == 1 and item["region"] == region and item["credit"] == CREDIT
                and date.fromisoformat(item["day"]).isoformat() == item["day"] <= today.isoformat()
                and (item["lat0"], item["lon0"], item["ny"], item["nx"], item["res"])
                == (lat[0], lon[0], len(lat), len(lon), STEP)
                and isinstance(item["mm"], list) and len(item["mm"]) == len(lat) * len(lon)
                and any(v is not None for v in item["mm"])
                and all(v is None or (type(v) is int and abs(v) <= 1500) for v in item["mm"])):
            return item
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


def publish(out, state, today, region, candidate):
    last = state / f"{region}.json"
    with publish_lock(state):
        # A slow attempt may finish after another UTC day has already run.
        latest = today
        for marker in state.glob("????-??-??.attempt"):
            try:
                latest = max(latest, date.fromisoformat(marker.stem))
            except ValueError:
                continue
        stored = cached(last, region, latest)
        local = cached(out, region, latest)
        heights = max((grid for grid in (stored, local, candidate) if grid),
                      key=lambda grid: grid["day"], default=None)
        if not heights:
            return
        if heights != stored:
            try:
                save(last, heights)
            except OSError:
                print("Sea height state unavailable. Publishing the verified output only.")
        if heights != local:
            save(out, heights)


def update(out, state, today, region, enabled, env, fetch=provider):
    if not enabled:
        return
    user = env.get("COPERNICUSMARINE_SERVICE_USERNAME", "").strip()
    password = env.get("COPERNICUSMARINE_SERVICE_PASSWORD", "").strip()
    if not (user and password):
        return
    state.mkdir(parents=True, exist_ok=True)
    candidate = None
    # Claim before opening the dataset, including failed attempts. All regions
    # use the same daily marker. A second hourly build only republishes.
    marker = state / (today.isoformat() + ".attempt")
    try:
        marker.touch(exist_ok=False)
    except FileExistsError:
        pass
    else:
        south, north, west, east = BOX[region]
        try:
            with fetch(dataset_id=DATASET, variables=["adt"], username=user, password=password,
                       minimum_latitude=south, maximum_latitude=north,
                       minimum_longitude=west, maximum_longitude=east,
                       coordinates_selection_method="inside",
                       start_datetime=f"{today - timedelta(days=7)}T00:00:00",
                       end_datetime=f"{today}T00:00:00") as source:
                # Read both days together. A UTC product day can still be
                # tomorrow in California. The phone picks one at PT midnight.
                pair = source[["adt"]].isel(time=slice(-2, None)).load()
                candidate = read(pair, today, region)
                if pair.sizes["time"] == 2 and candidate["day"] == str(today):
                    try:
                        candidate["prior"] = read(pair.isel(time=slice(0, 1)), today, region)
                    except ValueError:
                        pass
        except Exception:  # remote errors can include the request, so never print them
            print("Sea height unavailable or invalid. No further attempt today.")
    publish(out, state, today, region, candidate)


def previous_state(path, region, today):
    try:
        old = json.loads(path.read_bytes())
        if old['v'] != 1 or old['region'] != region:
            return None
        attempt = old['attempt']
        if attempt is not None and not (date.fromisoformat(attempt).isoformat() == attempt <= str(today)):
            return None
        if attempt is None:
            return old if old.get("day", False) is None else None
        # A damaged grid never clears a valid attempt. Independently recover
        # the earlier slice for phones still on yesterday's Pacific date.
        grids = []
        for part in [old, old.get("prior")]:
            if valid_grid(part, region, date.fromisoformat(attempt)):
                grids.append({k:v for k,v in part.items() if k not in ("prior","attempt")})
        if not grids:
            return dict(v=1, region=region, day=None, attempt=attempt)
        return dict(grids[0], attempt=attempt, prior=grids[1] if len(grids)>1 else None)
    except (OSError, ValueError, TypeError, KeyError):
        return None


def from_previous(out, previous, today, region, enabled, env, fetch=provider, *, site_404=False):
    """Use --previous twice for the site and a redundant kept copy.

    Only a confirmed site 404 with no kept file can seed both copies.
    Missing or invalid published state is never permission to make a request.
    """
    if not enabled:
        return
    paths = previous if isinstance(previous, (list, tuple)) else [previous]
    copies = [item for path in paths if (item := previous_state(path, region, today))]
    if not copies:
        if site_404 and len(paths) == 2 and not paths[1].exists() and not out.exists():
            seed = dict(v=1, region=region, day=None, attempt=str(today))
            save(paths[1], seed)
            save(out, seed)
            return
        print("Published sea height state unreadable. No Copernicus request.")
        return
    old = max(copies, key=lambda item: item["day"] or "").copy()
    attempt = max((item["attempt"] or "" for item in copies)) or None
    old["attempt"] = attempt
    old.pop("prior", None)
    if old["day"]:
        prior = max((item for copy in copies for item in (copy, copy.get("prior"))
                     if item and item["day"] and item["day"] < old["day"]),
                    key=lambda item: item["day"], default=None)
        if prior:
            old["prior"] = {k:v for k,v in prior.items() if k not in ("prior","attempt")}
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
        update(result, root / 'state', today, region, True, env, fetch)
        data = cached(result, region, today) or dict(v=1, region=region, day=None)
        if (data["day"] == str(today) and old["day"] and
                data.get("prior", {}).get("day", "") < old["day"] < data["day"]):
            data["prior"] = {k: v for k, v in old.items() if k not in ("prior", "attempt")}
        save(out, {**data, 'attempt': str(today)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--enable', action='store_true')
    parser.add_argument('--site-404', action='store_true',
                        help='site returned HTTP 404, not a timeout or unreadable response')
    parser.add_argument('--out', type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--state', type=Path)
    source.add_argument('--previous', type=Path, action='append')
    parser.add_argument('--region', choices=BOX, default='both')
    args = parser.parse_args()
    today = datetime.now(timezone.utc).date()
    if args.previous:
        from_previous(args.out, args.previous, today, args.region, args.enable, os.environ, site_404=args.site_404)
    else:
        update(args.out, args.state, today, args.region, args.enable, os.environ)


if __name__ == "__main__":
    main()
