"""Write opt-in temperature history files from the build's already published inputs.

After the publish gate, --data contains the matched app.json/history.json and
baja.json. Pass --previous twice (published archive first, cached copy
second). For every date the newest source build wins. Without --previous,
--carry supplies local history. The command does not use the network.
With no --enable, it writes nothing. Main builds also retain the chart’s
water color composite as published, with the source dates for individual taps.
One composite is one day. Its older source dates do not create extra maps.
"""
import argparse
import base64
import binascii
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
from zlib import error as CompressionError
from zoneinfo import ZoneInfo


VERSION = 1
KEEP_DAYS = 20
BAJA_PASS_CHECK = False  # Accept the explicit main-only decision for Baja.
KEEP_BAJA_PASSES = False  # Uses the same --passes run and the local daypass-baja.json only.
BAJA_PASS_GRID = dict(lat0=21.89, lon0=-118.81, nx=497, ny=504, res=.02)
BAJA_COLOR_DAYS = False  # takes a local baja-color.json when enabled
PACIFIC = ZoneInfo("America/Los_Angeles")
GRID_FIELDS = ("lat0", "lon0", "res", "nx", "ny")
ENCODINGS = {"main": ("t8", "t16"), "baja": ("t15",)}
SHARD = re.compile(r"\d{4}-\d{2}-\d{2}\.[0-9a-f]{16}\.json")


def pacific_day(now):
    return now.astimezone(PACIFIC).date()


def calendar_day(value):
    if isinstance(value, str):
        try:
            day = date.fromisoformat(value)
        except ValueError:
            return None
        if day.isoformat() == value:
            return day
    return None


def timestamp(value):
    if isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value)
            if stamp.tzinfo is not None:
                return stamp.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            return None
    return None


def number_in(value, low, high):
    return type(value) in (int, float) and low <= value <= high


def valid_grid(grid):
    if not isinstance(grid, dict) or not all(type(grid.get(k)) is int and grid[k] > 0 for k in ("nx", "ny")):
        return False
    nx, ny = grid["nx"], grid["ny"]
    lat, lon, res = (grid.get(k) for k in ("lat0", "lon0", "res"))
    return (nx * ny <= 1_000_000 and number_in(lat, -90, 90) and number_in(lon, -180, 180)
            and number_in(res, 0.00001, 1) and lat + (ny - 1) * res <= 90 and lon + (nx - 1) * res <= 180)


def valid_breaks(lines):
    return isinstance(lines, list) and all(
        isinstance(line, list) and len(line) >= 2 and all(
            isinstance(point, list) and len(point) == 2
            and number_in(point[0], -180, 180) and number_in(point[1], -90, 90)
            for point in line)
        for line in lines)


def valid_seen(value, cells):
    """One bit per map cell, south row first, high bit first, zero padding."""
    size = (len(cells) + 7) // 8
    if not isinstance(value, str) or len(value) != 4 * ((size + 2) // 3):
        return False
    try:
        mask = base64.b64decode(value, validate=True)
    except ValueError:
        return False
    return (len(mask) == size and not mask[-1] & ((1 << (-len(cells) % 8)) - 1)
            and all(c != 255 or not mask[i // 8] & (128 >> (i % 8)) for i, c in enumerate(cells)))


def valid_frame(frame, region, built=None):
    if frame.get("v") != VERSION or frame.get("region") != region or not valid_grid(frame.get("grid")):
        return False
    if region == "color-baja":
        import baja_color
        day = calendar_day(frame.get("day"))
        grid = {k: baja_color.GRID[k] for k in GRID_FIELDS}
        if (not day or not built or day > pacific_day(built) or frame["grid"] != grid
                or frame.get("estimate") is not True or frame.get("credit") != baja_color.CREDIT
                or not isinstance(frame.get("chl"), str) or not frame["chl"].startswith("c8:")):
            return False
        try:
            cells = base64.b64decode(frame["chl"][3:], validate=True)
        except ValueError:
            return False
        return (len(cells) == grid["nx"] * grid["ny"] and min(cells) < 255
                and all(c <= 240 or c == 255 for c in cells))
    if region == "color":
        return valid_color(frame, built)
    grid, temp, clear = (frame.get(k) for k in ("grid", "temp", "clear"))
    if not isinstance(temp, str) or "clear" not in frame or (clear is not None and not number_in(clear, 0, 100)):
        return False
    tag, _, encoded = temp.partition(":")
    count = grid["nx"] * grid["ny"]
    if tag not in ENCODINGS[region] or len(encoded) != 4 * ((count + 2) // 3):
        return False
    try:
        cells = base64.b64decode(encoded, validate=True)
    except binascii.Error:
        return False
    if len(cells) != count or cells.count(255) == count or not valid_breaks(frame.get("brk")):
        return False
    if region == "main":
        if "seen" in frame and not valid_seen(frame["seen"], cells):
            return False
        return bool(frame.get("note")) and isinstance(frame["note"], str)
    limits = frame.get("range")
    return (bool(frame.get("source")) and isinstance(frame["source"], str)
            and isinstance(limits, list) and len(limits) == 2
            and all(number_in(x, -2, 110) for x in limits) and limits[0] <= limits[1])


def read_object(raw):
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    return obj if isinstance(obj, dict) else {}


def read_bytes(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return b""


def json_bytes(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()


def write_atomic(path, raw):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
        try:
            temp.write(raw)
            temp.close()
            pending.chmod(0o644)
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


@dataclass(frozen=True)
class MapFile:
    raw: bytes
    source_built: datetime

    def name(self, day):
        digest = hashlib.sha256(self.raw).hexdigest()[:16]
        return f"{day}.{digest}.json"

    def row(self, day):
        return {"day": str(day), "file": self.name(day), "bytes": len(self.raw),
                "sourceBuilt": self.source_built.isoformat()}


def read_main(data):
    app = read_object(read_bytes(data / "app.json"))
    history = read_object(read_bytes(data / "history.json"))
    days = history.get("days")
    if (app.get("v") != 1 or history.get("v") != 1 or app.get("built") != history.get("built")
            or not isinstance(days, list)):
        return
    grid = app.get("grid")
    if not valid_grid(grid):
        return
    grid = {key: grid[key] for key in GRID_FIELDS}
    for day in days:
        if isinstance(day, dict):
            frame = {
                "day": day.get("day"), "grid": grid, "temp": day.get("t16") or day.get("t"),
                "clear": day.get("clear"), "brk": day.get("brk"), "note": history.get("note"),
            }
            if "seen" in day:
                frame["seen"] = day["seen"]
            yield history.get("built"), frame


def read_baja(data):
    baja = read_object(read_bytes(data / "baja.json"))
    temp = baja.get("t")
    if baja.get("v") == 1 and isinstance(temp, dict):
        yield baja.get("built"), {
            "day": temp.get("day"), "grid": {key: temp.get(key) for key in GRID_FIELDS},
            "temp": temp.get("temp"), "brk": temp.get("brk"), "clear": None,
            "source": temp.get("src"), "range": temp.get("range"),
        }


MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def source_dates(labels, today):
    """Expand the product's 'Dec 31' dates, including charts spanning January."""
    if not isinstance(labels, list) or not 1 <= len(labels) <= 7:
        return []
    dates = []
    for label in labels:
        if not isinstance(label,str) or not re.fullmatch(r"[A-Z][a-z]{2} [1-9]\d?",label):
            return []
        month, day = label.split()
        if month not in MONTHS:
            return []
        m, d = MONTHS.index(month)+1, int(day)
        year = today.year - int((m,d) > (today.month,today.day))
        try:
            value = date(year,m,d)
        except ValueError:
            return []
        if (today-value).days > 60 or (dates and dates[-1] >= value):
            return []
        dates.append(value)
    return dates


def valid_color(frame, built):
    """Retain the exact composite, including the date index of every cell."""
    color = frame.get("chl")
    day = calendar_day(frame.get("day"))
    if not day or not isinstance(color, dict):
        return False
    labels = source_dates(color.get("days"),day)
    if not labels or labels[-1] != day or (built and day > pacific_day(built)):
        return False
    count = frame["grid"]["nx"] * frame["grid"]["ny"]
    def decode(name, prefix):
        packed = color.get(name)
        if not isinstance(packed,str) or not packed.startswith(prefix) or len(packed)!=3+4*((count+2)//3):
            return b""
        try:
            return base64.b64decode(packed[3:], validate=True)
        except binascii.Error:
            return b""
    cells, age = decode("now","c8:"), decode("age","i8:")
    if len(cells)!=count or len(age)!=count or len(labels)-1 not in age:
        return False
    if any((a==255)!=(v==255) or (a!=255 and a>=len(labels)) for a,v in zip(age,cells)):
        return False
    est = color.get("est")
    if est is not None and (not isinstance(est,list) or len(est)!=len(labels)
                            or not all(x is None or isinstance(x,str) for x in est)):
        return False
    crossing = color.get("pass")
    if crossing is not None:
        if not isinstance(crossing,dict):
            return False
        when = timestamp(crossing.get("t"))
        if (not when or pacific_day(when) != day or (built and when > built)
                or not number_in(crossing.get("pct"), 1, 100)):
            return False
    limits = color.get("range")
    return (isinstance(limits,list) and len(limits)==2 and all(number_in(x,-2,2.25) for x in limits)
            and limits[0]<limits[1] and valid_breaks(color.get("cbrk",[]))
            and all(type(color.get(k,False)) is bool for k in ("s3","pm"))
            and (color.get("pmBy") is None or isinstance(color["pmBy"],str)))


def read_baja_color(data):
    import baja_color
    built = read_object(read_bytes(data / "app.json")).get("built")
    stamp = timestamp(built)
    if stamp:
        color = baja_color.cached(data / "baja-color.json", pacific_day(stamp))
        if color:
            yield built, dict(day=color["day"], grid={k: color[k] for k in GRID_FIELDS},
                              chl=color["chl"], credit=color["credit"], estimate=True)


def read_color(data):
    app = read_object(read_bytes(data/"app.json"))
    grid, color = app.get("grid"), app.get("chl")
    built = timestamp(app.get("built"))
    if app.get("v")!=1 or not built or not valid_grid(grid) or not isinstance(color,dict):
        return
    dates = source_dates(color.get("days"),pacific_day(built))
    crossing = color.get("pass")
    if crossing is not None:
        when = timestamp(crossing.get("t")) if isinstance(crossing,dict) else None
        if not when or when>built:
            return
    if dates:
        yield app["built"], dict(day=str(dates[-1]), grid={k:grid[k] for k in GRID_FIELDS}, chl=color)


READERS = {"main": read_main, "baja": read_baja}



def carry_maps(read, region, window, published):
    index = read_object(read("index.json"))
    kept, known, newest = {}, set(), {}
    if (index.get("v") != VERSION or index.get("region") != region
            or not isinstance(index.get("days"), list)):
        if published:
            print(f"Temperature history ({region}): reseeding a damaged index", file=sys.stderr)
        return kept, known, newest
    if isinstance(index.get("missing"), list):
        known.update(calendar_day(day) for day in index["missing"])
        known.intersection_update(window)
    # A missing file still has an identity. Keep it across publishes so an
    # older build cannot replace it and the exact same build can repair it.
    repair = index.get("repair")
    for row in index["days"] + (repair if isinstance(repair, list) else []):
        if not isinstance(row, dict):
            continue
        day = calendar_day(row.get("day"))
        if day not in window:
            continue
        known.add(day)
        name, built = row.get("file"), timestamp(row.get("sourceBuilt"))
        if not isinstance(name, str) or not SHARD.fullmatch(name) or built is None:
            continue
        if not name.startswith(str(day) + ".") or not isinstance(row.get("bytes"), int):
            continue
        # A damaged index may list the same day in both days and repair.
        # Keep the newest identity even if its file must come from the other copy.
        if day in newest and newest[day][0] >= built:
            continue
        kept.pop(day, None)
        newest[day] = built, row
        raw = read(name)
        candidate = MapFile(raw, built)
        if candidate.row(day) != row:
            continue
        frame = read_object(raw)
        if calendar_day(frame.get("day")) == day and valid_frame(frame, region, built):
            kept[day] = candidate
    return kept, known, newest


def archive_read(archive, region, name):
    try:
        return archive.read(f"{region}/{name}")
    except (KeyError, BadZipFile, OSError, EOFError, RuntimeError, CompressionError):
        return b""


def export(folder, shards, index):
    folder.mkdir(parents=True, exist_ok=True)
    folder.parent.chmod(0o755)
    folder.chmod(0o755)
    for name, raw in shards.items():
        path = folder / name
        if read_bytes(path) != raw:
            write_atomic(path, raw)
        elif path.stat().st_mode & 0o777 != 0o644:
            path.chmod(0o644)
    # An interrupted write leaves the old index and its files in place.
    write_atomic(folder / "index.json", index)
    for path in folder.iterdir():
        if SHARD.fullmatch(path.name) and path.name not in shards and path.is_file():
            path.unlink(missing_ok=True)


def pass_files(data, carry, previous, today, index, shards, passes):
    """Keep the checked crossings separately so opening the shelf reads only metadata."""
    window = {str(today - timedelta(days=n)) for n in range(20)}
    region = index['region']
    south = region == 'baja'
    recorded, latest, identities = set(), {}, {}
    held = {}

    def revoke(when, built):
        t = timestamp(when)
        if (south and BAJA_PASS_CHECK and t and built and t <= built
                and str(pacific_day(t)) in window and (t not in held or built > held[t])):
            held[t] = built

    def accept(t, built, row):
        # Remember the newest identity even when its file is damaged. Never
        # undo a correction just because an older archive still has a file.
        if t not in identities or built > identities[t][0]:
            identities[t] = built, row
            latest.pop(t, None)
        return identities[t] == (built, row)

    def keep(one, built, expected=None):
        if not isinstance(one, dict) or not built or one.get('sat') != 'NOAA-20':
            return
        if south:
            checks = one.get('buoys')
            if (one.get('grid') != BAJA_PASS_GRID or not isinstance(checks, dict)
                    or type(checks.get('n')) is not int):
                return
            if 'check' in checks:
                if not BAJA_PASS_CHECK or checks != dict(n=0, mid=None, check='main-only'):
                    return
            elif checks['n'] < 3 or not number_in(checks.get('mid'), -2, 2):
                return
        elif isinstance(one.get('buoys'), dict) and 'check' in one['buoys']:
            return
        day, t = one.get('day'), timestamp(one.get('t'))
        if (not t or not isinstance(day, str) or day not in window or str(pacific_day(t)) != day
                or t > built or not number_in(one.get('seen'), 20, 100)
                or not isinstance(one.get("credit"), str) or not one['credit']
                or not valid_frame(dict(v=1, region="main", grid=one.get('grid'), clear=None, brk=[],
                                        note='pass', temp=one.get('t16')), "main")
                or not one['t16'].startswith('t16:')):
            return
        try:
            shard = {'v': 1, 'pass': one}
            if south:
                shard['region'] = region
            raw = json_bytes(shard)
        except (ValueError, TypeError):
            return
        obj = MapFile(raw, built)
        row = dict(obj.row(day), t=one['t'], seen=one['seen'])
        if expected is not None and row != expected:
            return
        if accept(t, built, row):
            latest[t] = built, row, raw
        recorded.add(day)

    for archive in previous if previous is not None else [None]:
        def read(name):
            return read_bytes(carry / name) if archive is None else archive_read(archive, region, name)
        old = read_object(read('index.json'))
        if old.get('v') != 1 or old.get('region') != region:
            continue
        if isinstance(old.get('passHeld'), dict):
            for when, built in old['passHeld'].items():
                revoke(when, timestamp(built))
        if isinstance(old.get('passDays'), list):
            recorded.update(d for d in old['passDays'] if isinstance(d, str) and d in window)
        for key in ('passes', 'passRepair'):
            if not isinstance(old.get(key), list):
                continue
            for row in old[key]:
                if not isinstance(row, dict):
                    continue
                t, built = timestamp(row.get('t')), timestamp(row.get('sourceBuilt'))
                name, day = row.get('file'), row.get('day')
                if (not t or not built or t > built or not isinstance(day, str) or day not in window
                        or str(pacific_day(t)) != day or not number_in(row.get('seen'), 20, 100)
                        or not isinstance(name, str) or not SHARD.fullmatch(name)
                        or not name.startswith(day+'.') or type(row.get('bytes')) is not int):
                    continue
                if accept(t, built, row):
                    shard = read_object(read(name))
                    if shard.get('v') == 1 and shard.get('region', 'main') == region:
                        keep(shard.get('pass'), built, row)

    if not passes and not identities and not recorded and not held:
        return
    path = data / 'daypass-baja.json' if south else (data / 'daypass.json' if passes is True else passes)
    feed = read_object(read_bytes(path)) if passes else {}
    built = timestamp(feed.get('built'))
    if (feed.get('v') == 1 and feed.get('region', 'main') == region
            and built and str(pacific_day(built)) in window):
        if isinstance(feed.get('held'), list):
            for when in feed['held']:
                revoke(when, built)
        keep(feed.get('pass'), built)
        if isinstance(feed.get('passes'), list):
            recorded.add(str(pacific_day(built)))
            for one in feed['passes']:
                keep(one, built)
    # Keep rejections across restores from a second, older archive.
    for t, built in list(held.items()):
        if t in latest and latest[t][0] > built:
            del held[t]
        else:
            latest.pop(t, None)
            identities.pop(t, None)
    if held:
        index['passHeld'] = {t.strftime('%Y-%m-%dT%H:%MZ'): held[t].isoformat() for t in sorted(held)}
    repair = [identities[t][1] for t in sorted(identities, reverse=True) if t not in latest]
    if repair:
        index["passRepair"] = repair
    index.update(passDays=sorted(recorded), passes=[])
    for t in sorted(latest, reverse=True):
        _, row, raw = latest[t]
        index['passes'].append(row)
        shards[row['file']] = raw


def write_region(data, carry, today, region, previous, passes=False):
    # Include the current day if a chart exists. A region one day behind can
    # still fill all 20 slots. No chart can be more than 20 calendar days old.
    window = {today - timedelta(days=age) for age in range(KEEP_DAYS + 1)}
    if previous is None:
        held, known, newest = carry_maps(lambda name: read_bytes(carry / name), region, window, False)
    else:
        held, known, newest = {}, set(), {}
        for archive in previous:
            def read(name):
                return read_bytes(carry / name) if archive is None else archive_read(archive, region, name)
            candidates, dates, versions = carry_maps(read, region, window, archive is not None)
            known.update(dates)
            for day, version in versions.items():
                # Published identity wins ties. A damaged day can be repaired
                # only by the matching file, never by an older correction.
                if day not in newest or version[0] > newest[day][0]:
                    newest[day] = version
                    held.pop(day, None)
                if version == newest[day] and day in candidates:
                    held[day] = candidates[day]
        if not newest:
            print(f"Temperature history ({region}): no prior dates, seeding from current maps", file=sys.stderr)
    reader = {**READERS, "color": read_color, "color-baja": read_baja_color}[region]
    for raw_stamp, frame in reader(data):
        day, built = calendar_day(frame.get("day")), timestamp(raw_stamp)
        if day not in window or built is None:
            continue
        known.add(day)
        frame.update(v=VERSION, region=region)
        if not valid_frame(frame, region, built):
            # Keep the normal day if only its optional evidence is bad.
            if "seen" not in frame:
                continue
            del frame["seen"]
            if not valid_frame(frame, region, built):
                continue
        candidate = MapFile(json_bytes(frame), built)
        if day in newest:
            stamp, row = newest[day]
            if built < stamp or (built == stamp and candidate.row(day) != row):
                continue
        held[day] = candidate
        newest[day] = built, candidate.row(day)

    days = sorted(held)[-KEEP_DAYS:]
    missing = []
    if known:
        first = days[0] if len(days) == KEEP_DAYS else min(known)
        last = max(known)
        missing = [str(day) for day in sorted(window) if first <= day <= last and day not in held]
    index = {"v": VERSION, "region": region, "days": [held[day].row(day) for day in days], "missing": missing}
    repair = [row for day, (_, row) in sorted(newest.items()) if str(day) in missing]
    if repair:
        index["repair"] = repair
    shards = {held[day].name(day): held[day].raw for day in days}
    # A rollback must keep verified passes locally, even when the previous
    # public zip has no passes. Never copy disabled passes to web or carry.zip.
    sources = previous
    if region == "baja" and previous is not None and None not in previous:
        sources = [*previous, None]
    if region == "baja" and not KEEP_BAJA_PASSES:
        local_index, local_shards = index.copy(), shards.copy()
        pass_files(data, carry, sources, today, local_index, local_shards, False)
        export(carry, local_shards, json_bytes(local_index))
    else:
        pass_files(data, carry, sources, today, index, shards, passes)
        export(carry, shards, json_bytes(index))
    index = json_bytes(index)
    export(data / "temp-loop" / region, shards, index)
    return {**shards, "index.json": index}


def write(data, carry, today, regions=tuple(READERS), previous=None, passes=False, color=False):
    if color and "main" in regions:
        regions = (*regions, "color")
    if color and BAJA_COLOR_DAYS and "baja" in regions:
        regions = (*regions, "color-baja")
    failed, buffer = [], BytesIO()
    with ExitStack() as stack:
        archives = None
        if previous is not None:
            archives = []
            paths = previous if isinstance(previous, (list, tuple)) else [previous]
            for path in paths:
                try:
                    archives.append(stack.enter_context(ZipFile(path)))
                except (OSError, BadZipFile, EOFError, CompressionError) as error:
                    print(f"Temperature history: unavailable archive ({error})", file=sys.stderr)
            # In redundant mode a local retry may have additional verified
            # dates. Read it last so the published copy wins on a tie.
            if len(paths) > 1:
                archives.append(None)
        with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
            for region in regions:
                try:
                    files = write_region(data, carry / region, today, region, archives, passes)
                except (OSError, ValueError) as error:
                    print(f"Temperature history ({region}): {error}", file=sys.stderr)
                    failed.append(region)
                    continue
                for name, raw in files.items():
                    archive.writestr(f"{region}/{name}", raw)
    if len(failed) < len(regions):
        write_atomic(data / "temp-loop" / "carry.zip", buffer.getvalue())
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--carry", type=Path, required=True)
    parser.add_argument("--previous", type=Path, action="append", help="repeat for published carry.zip then cached carry.zip")
    parser.add_argument("--passes", type=Path, help="local checked crossing feed, pipeline/in/daypass/row.json")
    parser.add_argument("--region", action="append", choices=READERS)
    parser.add_argument("--enable", action="store_true")
    parser.add_argument("--color", action="store_true", help=argparse.SUPPRESS)  # earlier opt-in, still needs --enable
    args = parser.parse_args()
    if not args.enable:
        return 0
    return int(bool(write(args.data, args.carry, pacific_day(datetime.now(timezone.utc)),
                          args.region or READERS, previous=args.previous, passes=args.passes, color=True)))


if __name__ == "__main__":
    sys.exit(main())
