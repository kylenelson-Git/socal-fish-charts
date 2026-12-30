"""The saved days as the build publishes them (pipeline/temp_loop.py), for tests that bring their own: an index and one file per day, each named by its own sum."""
import hashlib, json


def saved_days(days, grid, region='main', **index):
    """days: dicts with day, temp ('t8:' or 't16:' cells), and clear and brk if they matter. Gives {path: bytes}, the index among them."""
    root, out, rows = f'data/temp-loop/{region}/', {}, []
    grid = {k: grid[k] for k in ('lat0', 'lon0', 'res', 'nx', 'ny')}
    for d in days:
        raw = json.dumps({'v': 1, 'region': region, 'grid': grid, 'clear': 74, 'brk': [], 'note': 'Invented daily map', **d}).encode()
        name = f"{d['day']}.{hashlib.sha256(raw).hexdigest()[:16]}.json"
        out[root + name] = raw; rows.append({'day': d['day'], 'file': name, 'bytes': len(raw)})
    out[root + 'index.json'] = json.dumps({'v': 1, 'region': region, 'days': rows, 'missing': [], **index}).encode()
    return out
