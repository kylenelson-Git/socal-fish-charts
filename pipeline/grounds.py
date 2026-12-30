"""Named fishing grounds the Plan can send people to (web/data/grounds.json). Run by hand:  python3 pipeline/grounds.py

The list was approved by the owner on Dec 9, 2026 (the "For you to approve" list of 21; Fiesta Bay and the South Bay flats
were already in spots.json). Nothing here is anyone's private mark:
- Bay places: names and positions from the USGS Geographic Names Information System (public domain), read from
  carto.nationalmap.gov/arcgis/rest/services/geonames/MapServer on Dec 9, 2026.
- Open-coast halibut sand: a point on each named beach's sand in the owner's halibut zone (40 to 120 ft), set from the app's
  own depth grid, outside every reserve.
- Kelp: a box around each named bed. The app offers the bed only where its own satellite kelp map (data/kelp.json) has seen
  kelp this season, and places it on that kelp: old charts and books are not trusted for where kelp is (owner's rule).
- The fish beside each place were proposed in that list and approved with it. They are the owner's judgment, not a survey.
Left out on purpose: the wildlife preserve at the north end of Mission Bay and the water beside the Navy bases.
Review of Dec 10, 2026: five grounds were misplaced. The owner's calls the same day: South of Point Loma (on rock, inside the Navy
no-anchoring area), North San Diego Bay off Harbor Island (in the ship channel) and Glorietta Bay (0-2 ft, mostly marina) dropped; Zuñiga Shoal
kept at the shoal (about 28 ft, shallower than his usual 40-120 ft zone); Crown Cove moved 0.6 nm east into the cove (about 6 ft).
A ground with hold=reason is left out of every plan.
Added Dec 10, 2026 (owner's answer): open-coast halibut sand for Dana Point, Oceanside, Newport and Long Beach, each a point on sand in 40-120 ft
from the app's depth grid and seafloor samples (USGS usSEABED / NOAA chart samples, and the state's seafloor map), outside every reserve.
Added Dec 12, 2026 (owner's decisions; spec: "Trip plan: known grounds, and no month rules"): known grounds, the general areas local boats fish
for one kind of fish from one harbor. The list to review is pipeline/known_grounds.json (how each was placed, how sure, whether the owner has seen
it). Only areas he has seen, with a position that public sources support, are written, under their own key "known": app versions before this one
read only "grounds", so they are never handed places they have no rules for. An area that touches a no-take reserve stops this script.
Added Dec 13, 2026 (owner's decisions; plans/requirements/trip-plan-rules.md): "how" per fish (bonus: a lift, the fish's own rules still apply; rare: a
low-scored exception), Yellowfin tuna at Box Canyon (rare) and three weather buoys (46277, 46225, 46086) as known yellowfin grounds (bonus).
Changed Dec 25, 2026 (owner: "Don't recommend halibut fishing inside Dana point harbor."): Dana Cove is for spotted bay bass only. The app also keeps every
other place inside those breakwaters out of its halibut plans (noHalibut in web/app.js).
"""
import json, datetime, math, os
K = ['Calico bass', 'Sheephead', 'Yellowtail', 'White seabass']; H = ['Halibut', 'Sand bass']; B = ['Spotted bay bass', 'Halibut']
G = [  # kelp: box = [lat0, lon0, lat1, lon1]
    dict(n='La Jolla kelp', k='kelp', box=[32.79, -117.33, 32.87, -117.26], fish=K),
    dict(n='Point Loma kelp', k='kelp', box=[32.65, -117.30, 32.74, -117.24], fish=K),
    dict(n='Imperial Beach kelp', k='kelp', box=[32.53, -117.20, 32.60, -117.12], fish=K),
    dict(n='North County kelp (Encinitas to Carlsbad)', k='kelp', box=[33.02, -117.38, 33.16, -117.29], fish=K),
    dict(n='Off Mission Beach', k='sand', lat=32.775, lon=-117.274, fish=H, note='sand in about 70 ft'),
    dict(n='Silver Strand', k='sand', lat=32.630, lon=-117.175, fish=H, note='sand in about 60 ft'),
    dict(n='Imperial Beach flats', k='sand', lat=32.590, lon=-117.165, fish=H, note='sand in about 55 ft'),
    dict(n='Zuñiga Shoal', k='sand', lat=32.6770, lon=-117.2253, fish=H, note='the shoal just outside the San Diego Bay entrance, about 28 ft (kept at the shoal by the owner, Dec 10)'),
    dict(n='Doheny and Capistrano Beach flats', k='sand', lat=33.4365, lon=-117.6805, fish=H, note='sand in about 60 ft off Doheny State Beach'),
    dict(n='Oceanside and Carlsbad flats', k='sand', lat=33.1710, lon=-117.3870, fish=H, note='sand in about 57 ft between Oceanside and Carlsbad'),
    dict(n='Huntington Flats', k='sand', lat=33.6300, lon=-118.0160, fish=H, note='sand in about 60 ft off Huntington Beach'),
    dict(n='Seal Beach and Belmont Shore flats', k='sand', lat=33.7278, lon=-118.1350, fish=H, note='sand and mud in about 42 ft off Belmont Shore'),
    dict(n='Mission Bay Channel', k='bay', lat=32.7684, lon=-117.2395, fish=['Halibut', 'Calico bass', 'Sand bass'], note='the entrance channel and its jetty rock'),
    dict(n='Quivira Basin', k='bay', lat=32.7623, lon=-117.2387, fish=B),
    dict(n='Mariners Basin', k='bay', lat=32.7645, lon=-117.2484, fish=B),
    dict(n='Hidden Anchorage', k='bay', lat=32.7712, lon=-117.2209, fish=['Spotted bay bass']),
    dict(n='De Anza Cove', k='bay', lat=32.7953, lon=-117.2125, fish=B),
    dict(n='Americas Cup Harbor and Shelter Island', k='bay', lat=32.7214, lon=-117.2250, fish=B),
    dict(n='Crown Cove', k='bay', lat=32.6370, lon=-117.1310, fish=B + ['Bonefish'], note='bay side of the Silver Strand, about 6 ft (moved east off the Strand, Dec 10)'),
    dict(n='Dana Cove', k='bay', lat=33.4623, lon=-117.7048, fish=['Spotted bay bass']),
]
def _off(lat, lon, brg, nm): return lat + nm * math.cos(math.radians(brg)) / 60, lon + nm * math.sin(math.radians(brg)) / (60 * math.cos(math.radians(lat)))
def _nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians((a[0] + b[0]) / 2)))
def _inring(r, la, lo):
    c = False
    for i in range(len(r)):
        (ya, xa), (yb, xb) = r[i], r[i - 1]
        if (ya > la) != (yb > la) and lo < (xb - xa) * (la - ya) / (yb - ya) + xa: c = not c
    return c
MPA = json.load(open('web/data/mpa.json'))['areas']
def _mpa(la, lo):   # the protected area at a point, the no-take one where two overlap (as the app reads them)
    hit = None
    for a in MPA:
        if sum(_inring(r, la, lo) for r in a['rings']) % 2:
            if a['noTake']: return a
            hit = hit or a
    return hit
PORTS = {p['n'] for p in json.load(open('web/data/spots.json'))['ports']}
KNOWN = []
for g in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'known_grounds.json')))['grounds']:
    assert g['conf'] in ('confirmed', 'sure', 'likely', 'needs Kyle') and 0.2 <= g['r'] <= 1.5, f"{g['n']}: conf or radius"
    assert g['for'] and all(h in PORTS and f for h, f in g['for'].items()), f"{g['n']}: 'for' needs harbors by their names in spots.json, each with its fish"
    if 'ref' in g: assert _nm((g['lat'], g['lon']), _off(*g['ref'], *g['off'])) < 0.03, f"{g['n']}: the centre is not where ref and off put it"
    if not (g.get('ok') is True and g['conf'] in ('confirmed', 'sure', 'likely')): continue   # waits in known_grounds.json until the owner has seen it and its position is supported
    pts = [(g['lat'], g['lon'])] + [_off(g['lat'], g['lon'], b, g['r'] * f) for b in range(0, 360, 10) for f in (.34, .67, 1)]
    assert not any(m and m['noTake'] for m in (_mpa(*q) for q in pts)), f"{g['n']}: the area touches a no-take reserve"
    at = _mpa(g['lat'], g['lon'])
    assert (at['name'] if at else None) == g.get('mpa'), f"{g['n']}: mpa must name the limited-take area its centre is in, and only that"
    assert all(f in v for f, how in g.get('how', {}).items() if how in ('bonus', 'rare') for v in [sum(g['for'].values(), [])]) and set(g.get('how', {}).values()) <= {'bonus', 'rare'}, f"{g['n']}: how names a fish of its own, bonus or rare"
    KNOWN.append({k: g[k] for k in ('n', 'lat', 'lon', 'r', 'for', 'conf', 'mpa', 'how', 'src') if k in g})
json.dump({'v': 1, 'built': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'source': 'Names and bay positions: USGS Geographic Names. Fish lists and the list itself: approved by the owner, Dec 9, 2026. Kelp is placed by the app from its satellite kelp map.', 'grounds': G, 'known': KNOWN},
          open('web/data/grounds.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(G), 'grounds;', len(KNOWN), 'known grounds:', ', '.join(g['n'] for g in KNOWN))
