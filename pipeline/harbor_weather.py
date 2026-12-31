"""Optional harbor observations. A run's original creation record reserves its whole window.

A restored build cache, the last published file and the timer's requested time cannot
prove whether a failed build already asked. Use the public, sequential daily workflow
run records instead. Only the first attempt can spend a reservation. A missing record
costs coverage, never another request. No token, external state writer or phone fetch.
"""
import datetime as dt
from email.utils import parsedate_to_datetime
import http.client
import json
import math
import os
from pathlib import Path
import re
import time
import tempfile

import polite


CANDIDATE = 'Daily data and deploy · harbor'
OTHER = 'Daily data and deploy · standard'
REPO = 'kylenelson-Git/socal-fish-charts'
FLOW = '.github/workflows/daily.yml'
BLOCK = 6 * 3600
WINDOW = 20 * 60
GAP = 3600 + 10  # allow for whole seconds and the clock check
STATIONS = ('KOKB', 'KNZY', 'KSBA', 'KOXR')
HOST = 'api.weather.gov'
PATHS = tuple('/stations/' + s + '/observations/latest' for s in STATIONS)


def utc(value):
    when = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if when.utcoffset() is None:
        raise ValueError('timestamp needs an offset')
    return when.timestamp()


def deadline(rows, run_id, number, now):
    """Replay in run-number order, never delivery order. Return an exclusive deadline.

    Each six-hour UTC block starts afresh. Every potential batch in the previous
    block must end at least GAP before this one. Within a block even a crashed,
    delayed or never-started build costs the full WINDOW followed by GAP. Thus
    two batches cannot put requests into the same rolling hour. Only one page
    is needed. If it doesn't cover this block and its left boundary, skip it.
    """
    if not isinstance(rows, list) or not math.isfinite(now):
        return None
    try:
        index = {}
        ids = set()
        for r in rows:
            key = r['run_number']
            if any(type(n) is not int or n <= 0 for n in (key, r['id'], r['workflow_id'])):
                return None
            if key in index or r['id'] in ids:
                return None
            index[key] = r
            ids.add(r['id'])
        current = index[number]
        if (current['id'] != run_id or type(current['run_attempt']) is not int or
                current['run_attempt'] != 1 or current['status'] != 'in_progress' or
                current['event'] != 'workflow_dispatch' or current['head_branch'] != 'main' or
                current['display_title'] != CANDIDATE):
            return None
        anchor = now // BLOCK * BLOCK
        candidates = []
        newer = now
        for n in range(number, number-len(index), -1):
            r = index[n]
            if r['workflow_id'] != current['workflow_id'] or r['path'] != FLOW:
                return None
            created = utc(r['created_at'])
            if created > newer:
                return None
            newer = created
            if created < anchor:
                break
            if r['display_title'] not in (CANDIDATE, OTHER):
                return None
            if r['display_title'] == CANDIDATE:
                candidates.append((n, created))
        else:
            return None
        ready = anchor
        for n, created in reversed(candidates):
            if created < ready:
                continue
            end = min(created + WINDOW, anchor + BLOCK - GAP)
            if created >= end:
                break
            ready = end + GAP
            if n == number and now < end:
                return end
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError, OSError):
        pass
    return None


def claim(marker):
    """One invocation in this runner. Cross-run exclusion comes from deadline()."""
    try:
        with marker.open('x') as out:
            out.write('reserved\n')
        return True
    except OSError:
        return False


def request(host, path, limit, accept):
    """One GET with no redirect following, authentication, retry or cookies."""
    conn = http.client.HTTPSConnection(host, timeout=10)
    try:
        conn.request('GET', path, headers={'User-Agent': polite.UA, 'Accept': accept})
        response = conn.getresponse()
        body = response.read(limit + 1)
        if response.status != 200 or len(body) > limit or not body:
            raise ValueError('unavailable or incomplete response')
        if response.getheader('Content-Length') is not None and int(response.getheader('Content-Length')) != len(body):
            raise ValueError('short body')
        if host == HOST:
            polite.note(host, True)
        return response.getheader('Date'), response.getheader('Content-Type', '').split(';')[0], body
    except Exception as exc:
        if host == HOST:
            polite.note(host, False, type(exc).__name__)
        raise
    finally:
        conn.close()


def reserve(env, get, clock):
    if (env.get('GITHUB_ACTIONS') != 'true' or env.get('GITHUB_REPOSITORY') != REPO or
            env.get('GITHUB_WORKFLOW_REF') != f'{REPO}/{FLOW}@refs/heads/main' or
            env.get('GITHUB_REF') != 'refs/heads/main' or env.get('GITHUB_RUN_ATTEMPT') != '1' or
            env.get('GITHUB_EVENT_NAME') != 'workflow_dispatch' or env.get('SFC_LANE') not in ('full', 'hourly')):
        return None
    run, number = int(env['GITHUB_RUN_ID']), int(env['GITHUB_RUN_NUMBER'])
    root = Path(env['RUNNER_TEMP'])
    if not root.is_absolute() or not claim(root / f'harbor-{run}.reserved'):
        return None
    date, kind, data = get('api.github.com', f'/repos/{REPO}/actions/workflows/daily.yml/runs?per_page=100',
                           4_000_000, 'application/vnd.github+json')
    now = clock.time()
    server = parsedate_to_datetime(date)
    if (kind != 'application/json' or server.utcoffset() is None or
            not math.isfinite(now) or abs(server.timestamp() - now) > 3):
        return None
    return deadline(json.loads(data)['workflow_runs'], run, number, now)


def permitted(content):
    """Only a policy that clearly allows us. Anything ambiguous refuses.

    Read here, not by urllib.robotparser: Python 3.12 and 3.13.18 answer differently for the same file.
    Stricter than the standard: the rules for everyone and the rules that name us both count,
    and an Allow never undoes a Disallow.
    """
    agents, open_group, answered = [], False, False
    for line in re.split(r'\r\n|\r|\n', content.decode('utf-8-sig')):
        line = line.split('#', 1)[0].strip()
        if not line:
            continue   # a blank line or a comment doesn't end a group
        key, sep, value = line.partition(':')
        key, value = key.lower().strip(), value.strip()
        if key == 'sitemap' and sep:
            continue
        if key == 'user-agent' and value:
            agents = [*agents, value.lower()] if open_group else [value.lower()]
            open_group = True
            continue
        # a rule before any agent, an unknown word, or a pattern that needs interpreting
        if not sep or not agents or key not in ('allow', 'disallow') or any(c in value for c in '*$%') or value[:1] not in ('', '/'):
            return False
        open_group = False
        if any(a == '*' or re.match('[a-z_-]*', a)[0] in polite.UA.lower() for a in agents):
            answered = True
            if key == 'disallow' and value and any(path.startswith(value) for path in PATHS):
                return False
    return answered


def usable(at, now):
    return type(at) in (int, float) and 0 <= now - at <= 4 * 3600


def reading(report, station, now):
    prop = report['properties']
    url = 'https://' + HOST + '/stations/' + station
    if 'stationId' not in prop and 'station' not in prop:
        return None
    if prop.get('stationId', station) != station or prop.get('station', url) != url:
        return None
    when = utc(prop['timestamp'])
    if not usable(when, now):
        return None
    obs = {'at': when}
    for field, unit, low, high, key in [('visibility', 'wmoUnit:m', 0, 160000, 'metres'),
                                        ('temperature', 'wmoUnit:degC', -60, 60, 'celsius')]:
        item = prop.get(field) or {}
        x = item.get('value')
        if (item.get('unitCode') == unit and type(x) in (float, int) and low <= x <= high and
                item.get('qualityControl') not in ('X', 'Q', 'B')):
            obs[key] = x
    # Only an explicit present-weather code supports a fog statement. Missing is unknown.
    if any(isinstance(e, dict) and e.get('weather') == 'fog' and not e.get('inVicinity')
           for e in prop.get('presentWeather') or []):
        obs['fog'] = True
    sky = {'CLR': 'Clear', 'SKC': 'Clear', 'FEW': 'Few clouds', 'SCT': 'Scattered clouds',
           'BKN': 'Broken clouds', 'OVC': 'Overcast', 'VV': 'Sky obscured'}
    layers = [e.get('amount') for e in prop.get('cloudLayers') or [] if isinstance(e, dict)]
    if layers and all(e in sky for e in layers):
        obs['sky'] = next(sky[e] for e in reversed(sky) if e in layers)
    return obs if len(obs) > 1 else None


def stations(env, get=request, clock=time):
    out = {}
    try:
        start, tick = clock.time(), clock.monotonic()
        until = reserve(env, get, clock)
        if not until:
            return out
        # A failed request ends this batch. A separate list per port would double-count shared airports.
        for i, path in enumerate(('/robots.txt', *PATHS)):
            if i:
                clock.sleep(5)
                if clock.monotonic() - done < 5:
                    break
            now = clock.time()
            elapsed = clock.monotonic() - tick
            if not (0 <= elapsed < 120 and abs((now - start) - elapsed) <= 2 and now + 12 < until):
                break
            _, mime, raw = get(HOST, path, 262144, 'application/geo+json' if i else 'text/plain')
            done = clock.monotonic()
            if not i:
                if mime != 'text/plain' or not permitted(raw):
                    break
            elif mime in ('application/geo+json', 'application/json'):
                station = STATIONS[i-1]
                obs = reading(json.loads(raw), station, clock.time())
                if obs:
                    out[station] = obs
            else:
                break
    except Exception as exc:
        print(f'Harbor observations stopped ({type(exc).__name__}).')
    return out


# Named airport observations apply only at the station. The remaining ports have forecasts only.
AIRPORT = {'Oceanside Harbor': 'KOKB', 'Mission Bay': 'KNZY', 'Point Loma': 'KNZY',
           'Santa Barbara': 'KSBA', 'Ventura': 'KOXR', 'Channel Islands Harbor': 'KOXR'}


def grid_point(port, grid):
    """Same three-mile offset and rounding as harborPoint(3, port)."""
    a = math.radians(port.get('out', 240))
    lat = round(port['lat'] + .05 * math.cos(a), 4)
    lon = round(port['lon'] + .05 * math.sin(a) / math.cos(math.radians(port['lat'])), 4)
    x = math.floor((lon-grid['lon0'])/grid['res'] + .5)
    y = math.floor((lat-grid['lat0'])/grid['res'] + .5)
    if 0 <= x < grid['nx'] and 0 <= y < grid['ny']:
        return x, y
    return None


def forecast_fields(params, layouts, generated):
    """Keep actual [start, end) pairs only. Never interpolate or round rain chances."""
    result = {'generated': utc(generated)}
    for tag, key in (('probability-of-precipitation', 'rain'), ('weather', 'weather')):
        fields = params.findall(tag)
        if len(fields) != 1:
            continue
        el = fields[0]
        starts, ends = layouts.get(el.get('time-layout'), ([], []))
        values = el.findall('value' if key == 'rain' else 'weather-conditions')
        if not len(starts) == len(ends) == len(values):
            continue
        periods = []
        for start, end, value in zip(starts, ends, values):
            if start.utcoffset() is None or end.utcoffset() is None or start >= end:
                continue
            if value.get('{http://www.w3.org/2001/XMLSchema-instance}nil') in ('true', '1'):
                continue
            if key == 'rain':
                try:
                    chance = float(value.text)
                except (ValueError, TypeError):
                    continue
                if 0 <= chance <= 100:
                    periods.append([start.timestamp(), end.timestamp(), chance])
            else:
                kinds = [(v.get('weather-type') or '').strip().lower() for v in value.findall('value')]
                if kinds and all(kinds):
                    periods.append([start.timestamp(), end.timestamp(), any('fog' in k for k in kinds),
                                    any('thunder' in k for k in kinds)])
        if periods and all(a[1] <= b[0] for a, b in zip(periods, periods[1:])):
            result[key] = periods
    return result if len(result) > 1 else None


def points(grid):
    ports = json.loads(Path('../web/data/spots.json').read_bytes())['ports']
    cells = set()
    for port in ports:
        point = grid_point(port, grid)
        if point:
            x, y = point
            cells.add((grid['lat0']+grid['res']*y, grid['lon0']+grid['res']*x))
    return cells


def forecast(ports, grid, recs):
    cells, mapping = {}, {}
    for port in ports:
        name = port['n']
        entry = mapping[name] = {'airport': AIRPORT.get(name)}
        point = grid_point(port, grid)
        if point:
            x, y = point
            record = recs[y * grid['nx'] + x] or {}
            field = record.get('harbor')
            if field and field['generated'] <= utc(grid['built']) + 420:
                cell = f'{x},{y}'
                cells[cell] = field
                entry['cell'] = cell
    return {'ports': mapping, 'cells': cells}


def stage_path(env):
    root = Path(env['RUNNER_TEMP'])
    if not root.is_absolute():
        raise ValueError('runner directory unavailable')
    return root / f"harbor-{int(env['GITHUB_RUN_ID'])}-{int(env['GITHUB_RUN_ATTEMPT'])}.json"


def stage(grid, records):
    """Private to this build attempt. No additional weather grid traffic."""
    ports = json.loads(Path('../web/data/spots.json').read_bytes())['ports']
    data = forecast(ports, grid, records)
    with stage_path(os.environ).open('x') as out:
        json.dump({'built': grid['built'], 'data': data}, out, allow_nan=False)


def publish(path, pending, reports, clock=time):
    # Do not attach a delayed response to a different wind map or advance any original timestamps.
    wind = json.loads(path.read_bytes())
    if wind.get('built') != pending['built'] or not wind.get('built'):
        raise ValueError('different wind build')
    # Reports can expire while later stations are being read. Check them together just before writing.
    now = clock.time()
    current = {code: row for code, row in reports.items() if usable(row.get('at'), now)}
    wind['harbor'] = {**pending['data'], 'stations': current}
    payload = json.dumps(wind, separators=(',', ':'), allow_nan=False)
    out = tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False)
    temp = Path(out.name)
    try:
        with out:
            out.write(payload)
        temp.chmod(path.stat().st_mode & 0o777)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return len(current)


def main():
    import sys
    if sys.argv[1:] != ['--enable'] or os.environ.get('SFC_HARBOR_WEATHER') != '1':
        print('Harbor weather off')
        return
    pending = json.loads(stage_path(os.environ).read_bytes())
    path = Path('../web/data/wind.json')
    if pending['built'] != json.loads(path.read_bytes()).get('built'):
        raise ValueError('wind build changed')
    reports = stations(os.environ)
    count = publish(path, pending, reports)
    print(f"Harbor weather: {count} airport reports, {len(pending['data']['cells'])} forecast cells")


if __name__ == '__main__':
    main()
