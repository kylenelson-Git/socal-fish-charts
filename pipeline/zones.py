"""The shapes of the Weather Service's marine forecast zones the app names in an advisory (web/data/zones.json).

Run by hand when the Service redraws a zone (it rarely does):  python3 pipeline/zones.py
Source: https://api.weather.gov/zones/forecast/<zone> (public domain). Each outline is thinned to about a quarter of a
nautical mile, which is finer than anyone can place a boat against a forecast zone, and written as [lat, lon] rings,
the same way as the reserves in mpa.json, so the app's own point-in-shape test reads them.
"""
import json, sys, datetime, urllib.request
import polite; polite.install()   # NOAA, NWS and NASA requests: our user agent with the contact, and counted (polite.py)
ZONES = ['PZZ740', 'PZZ745', 'PZZ655', 'PZZ676', 'PZZ650', 'PZZ673']   # the keys of MZ in web/app.js
TOL = 0.004   # degrees: about 0.24 nm
def thin(ring, tol):   # Douglas-Peucker, kept simple: the rings are a few thousand points
    keep = [False] * len(ring); keep[0] = keep[-1] = True; stack = [(0, len(ring) - 1)]
    while stack:
        a, b = stack.pop(); (x1, y1), (x2, y2) = ring[a], ring[b]; dx, dy = x2 - x1, y2 - y1; d2 = dx * dx + dy * dy; worst, at = 0, None
        for i in range(a + 1, b):
            x, y = ring[i]; t = 0 if not d2 else max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / d2)); e = ((x - x1 - t * dx) ** 2 + (y - y1 - t * dy) ** 2) ** .5
            if e > worst: worst, at = e, i
        if at is not None and worst > tol: keep[at] = True; stack += [(a, at), (at, b)]
    return [p for p, k in zip(ring, keep) if k]
def fetch(z):
    req = urllib.request.Request(f'https://api.weather.gov/zones/forecast/{z}', headers={'Accept': 'application/geo+json', 'User-Agent': 'SCB SoCal Bight (github.com/kylenelson-Git/socal-fish-charts)'})
    return json.load(urllib.request.urlopen(req, timeout=60))
def main(src=None):
    out = {}
    for z in ZONES:
        d = json.load(open(f'{src}/{z}.json')) if src else fetch(z); g = d['geometry']; polys = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
        rings = [[[round(y, 4), round(x, 4)] for x, y in thin(r, TOL)] for poly in polys for r in poly]
        rings = [r for r in rings if len(r) >= 4]; assert rings, z
        out[z] = {'name': d['properties']['name'], 'rings': rings}
    json.dump({'v': 1, 'built': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'source': 'National Weather Service, api.weather.gov/zones/forecast', 'zones': out},
              open('web/data/zones.json', 'w'), separators=(',', ':'))
    print({z: sum(len(r) for r in v['rings']) for z, v in out.items()})
if __name__ == '__main__': main(sys.argv[1] if len(sys.argv) > 1 else None)
