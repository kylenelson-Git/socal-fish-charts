"""Read-only release check. Run python3 tools/live_terrafin.py.

Check the published switches, all index rows, the newest file per enabled
archive and the sea-height grid. At most nine GETs, all on the app's site.
Older files are not fetched. Exit 1 for a broken, unavailable or stale map.
"""
import base64
from datetime import date, datetime, timezone
import hashlib
import json
import re
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo


BASE = "https://kylenelson-git.github.io/socal-fish-charts/"
PT = ZoneInfo("America/Los_Angeles")
LIMIT = 4 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(BASE, code, "unexpected redirect", headers, fp)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def get(path):
    request = Request(BASE + path, headers={"Cache-Control":"no-cache", "User-Agent":"SaltwaterDashboard-ReleaseCheck"})
    with build_opener(NoRedirect).open(request, timeout=15) as reply:
        require(reply.status == 200, "unexpected response")
        body = reply.read(LIMIT + 1)
        require(0 < len(body) <= LIMIT, "empty or oversized file")
        return body


def obj(raw):
    data = json.loads(raw)
    require(isinstance(data, dict) and data.get('v') == 1, "wrong file type")
    return data


def day(text):
    value = date.fromisoformat(text)
    require(str(value) == text, "invalid date")
    return value


def instant(text):
    t = datetime.fromisoformat(text.replace('Z', '+00:00'))
    require(t.tzinfo is not None, "missing time zone")
    return t


def grid_size(grid):
    nx, ny = grid["nx"], grid["ny"]
    require(type(nx) is int and type(ny) is int and nx > 1 and ny > 1 and nx*ny <= 1_000_000, "wrong grid size")
    require(-90 <= grid["lat0"] <= 90 and -180 <= grid["lon0"] <= 180 and 0 < grid["res"] <= 1, "wrong coordinates")
    return nx*ny


def cells(text, tags, count):
    tag, _, encoded = text.partition(':')
    require(tag in tags, "wrong map encoding")
    values = base64.b64decode(encoded, validate=True)
    require(len(values) == count and values.count(255) < count, "empty or incomplete map")
    return values


def read_index(fetch, region, now):
    index = obj(fetch(f'data/temp-loop/{region}/index.json'))
    rows = index['days']
    require(index['region'] == region and isinstance(rows, list) and 1 <= len(rows) <= 20, "missing or invalid day list")
    dates = [check_row(row, now) for row in rows]
    require(dates == sorted(set(dates)), "duplicate or out-of-order dates")
    missing = [day(d) for d in index['missing']]
    require(not set(missing).intersection(dates) and all(0 <= (now.astimezone(PT).date()-d).days <= 20
            for d in missing), "wrong missing-day list")
    return index


def check_row(row, now):
    d = day(row['day'])
    require(0 <= (now.astimezone(PT).date()-d).days <= 20, "date outside the 20-day window")
    require(type(row['bytes']) is int and 0 < row['bytes'] <= LIMIT, "invalid file length")
    require(re.fullmatch(str(d)+r'\.[a-f0-9]{16}\.json', row['file']), "unexpected file name")
    built = instant(row['sourceBuilt'])
    require(d <= built.astimezone(PT).date() and built <= now, "wrong build date")
    return d


def download(fetch, region, row):
    body = fetch(f"data/temp-loop/{region}/"+row['file'])
    require(len(body) == row['bytes'], "file length mismatch")
    require(hashlib.sha256(body).hexdigest()[:16] == row['file'].split('.')[1], "checksum mismatch")
    return obj(body)


def daily(fetch, area, index, today):
    rows = index['days']
    row = rows[-1]
    d = day(row['day'])
    require((today-d).days < 3, f"newest map is stale ({d})")
    frame = download(fetch, area, row)
    require(frame['region'] == area and frame['day'] == str(d), "wrong map area or date")
    size = grid_size(frame['grid'])
    if area == 'color':
        color = frame['chl']
        labels = color['days']
        require(1 <= len(labels) <= 7 and labels[-1] == f"{d:%b} {d.day}", "wrong color date")
        values = cells(color['now'], ('c8',), size)
        age = cells(color['age'], ('i8',), size)
        require(len(labels)-1 in age and all((a==255 and v==255) or (a<len(labels) and v!=255)
                for a,v in zip(age,values)), "readings and dates disagree")
        lo, hi = color['range']
        require(-2 <= lo < hi <= 2.25, "invalid color range")
    else:
        cells(frame['temp'], ('t8','t16') if area == 'main' else ('t15',), size)
        require(isinstance(frame['brk'], list) and (frame['clear'] is None or 0 <= frame['clear'] <= 100),
                "incomplete daily details")
    return f"{len(rows)} of 20 days, newest {d} checked, {len(index['missing'])} gaps listed"


def crossings(fetch, index, now):
    if 'passDays' not in index and 'passes' not in index:
        return "not recorded in this build"
    dates = [day(s) for s in index['passDays']]
    today = now.astimezone(PT).date()
    require(dates == sorted(set(dates)) and all(0 <= (today-d).days <= 20 for d in dates), "invalid pass dates")
    rows = index['passes']
    require(isinstance(rows,list) and not index.get('passRepair'), "missing or damaged pass files")
    require(dates and (today-dates[-1]).days <= 1, "no recent pass collection date")
    if not rows:
        return f"recorded through {dates[-1]}, no clear pass"
    last = None
    for row in rows:
        d = check_row(row, now)
        t = instant(row['t'])
        require(t.astimezone(PT).date() == d and t <= instant(row['sourceBuilt']) and
                (last is None or t < last) and 20 <= row['seen'] <= 100, "invalid pass time or coverage")
        last = t
    newest = rows[0]
    one = download(fetch,'main',newest)['pass']
    require(one['sat'] == 'NOAA-20' and all(one[k] == newest[k] for k in ('day','t','seen')), "wrong pass")
    cells(one['t16'], ('t16',), grid_size(one['grid']))
    return f"recorded through {dates[-1]}, newest crossing {one['t']}, {one['seen']}% seen"


def height(fetch, now):
    data = obj(fetch('data/sea-height.json'))
    today = now.astimezone(PT).date()
    require(data['day'] is not None, "map unavailable, no readings yet")
    attempt = day(data['attempt'])
    require(day(data['day']) <= attempt <= now.date(), "wrong attempt date")
    if day(data['day']) > today:
        data = data.get('prior')
        require(data, "no map yet for the Pacific date")
    d = day(data['day'])
    require(0 <= (today-d).days <= 7, f"unusable date {d}")
    require(data.get('v') == 1 and data['region'] == 'both' and
            (data['nx'],data['ny'],data['lat0'],data['lon0'],data['res']) == (94,101,21.9375,-120.5625,.125),
            "wrong height grid")
    mm = data['mm']
    require(isinstance(mm, list) and len(mm) == 94*101 and any(x is not None for x in mm) and
            all(x is None or (type(x) is int and abs(x)<=1500) for x in mm), "incomplete or invalid heights")
    require("Copernicus Marine Service" in data['credit'], "missing source credit")
    return str(d) + (" (old)" if (today-d).days > 4 else "")


def switches(raw):
    source = raw.decode()
    config = re.search(r'\bCFG\s*=\s*\{([^}]*?)\btargetSpecies\s*:\s*(?:true|false|![10])\s*[,}]', source)
    require(config and not source.lstrip().startswith('<'), "unrecognized app code")
    source = config[1]
    enabled = {}
    for key in ('twentyDays','colorDays','seaHeight'):
        values = re.findall(r'\b'+key+r'\s*:\s*([^,}\s]+)', source)
        require(len(values) <= 1 and (not values or values[0] in ('true','false','!0','!1')), "unreadable switches")
        enabled[key] = values[0] in ('true','!0') if values else None
    return enabled


def check(fetch=get, now=None):
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(PT).date()
    lines, bad = [], False

    def report(name, action):
        nonlocal bad
        try:
            lines.append(f"{name} — {action()}")
            return True
        except HTTPError as error:
            why = f"HTTP {error.code}"
        except (OSError, TimeoutError, HTTPException):
            why = "site did not answer"
        except (KeyError, TypeError, IndexError, AttributeError, ValueError, RecursionError) as error:
            why = str(error)[:100] if type(error) is ValueError else "unreadable or incomplete file"
        bad = True
        lines.append(f"{name} — check failed, {why}")
        return False

    flags = {}
    if not report('App', lambda: flags.update(switches(fetch('app.js'))) or 'switches checked'):
        return lines, bad
    for area, label in [('main','Temperature'),('baja','Baja temperature'),('color','Water color')]:
        switch = flags['colorDays' if area == 'color' else 'twentyDays']
        if not switch:
            status = ' — not included in this version' if switch is None else ' — switched off'
            lines.append(label + status)
            if area == 'main':
                lines.append('Pass row' + status)
            continue
        index = {}
        def inspect():
            index.update(read_index(fetch, area, now))
            return daily(fetch, area, index, today)
        report(label, inspect)
        if area == 'main':
            if index:
                report('Pass row', lambda: crossings(fetch,index,now))
            else:
                lines.append("Pass row — cannot check without the temperature index")
    if flags['seaHeight']:
        report('Sea height',lambda: height(fetch,now))
    else:
        lines.append('Sea height — not included in this version' if flags['seaHeight'] is None else 'Sea height — switched off')
    return lines, bad


if __name__ == '__main__':
    results, failed = check()
    print(*results,sep='\n')
    raise SystemExit(int(failed))
