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
"""
import json, datetime
K = ['Calico bass', 'Sheephead', 'Yellowtail', 'White seabass']; H = ['Halibut', 'Sand bass']; B = ['Spotted bay bass', 'Halibut']
G = [  # kelp: box = [lat0, lon0, lat1, lon1]
    dict(n='La Jolla kelp', k='kelp', box=[32.79, -117.33, 32.87, -117.26], fish=K),
    dict(n='Point Loma kelp', k='kelp', box=[32.65, -117.30, 32.74, -117.24], fish=K),
    dict(n='Imperial Beach kelp', k='kelp', box=[32.53, -117.20, 32.60, -117.12], fish=K),
    dict(n='North County kelp (Encinitas to Carlsbad)', k='kelp', box=[33.02, -117.38, 33.16, -117.29], fish=K),
    dict(n='Off Mission Beach', k='sand', lat=32.775, lon=-117.274, fish=H, note='sand in about 70 ft'),
    dict(n='South of Point Loma', k='sand', lat=32.645, lon=-117.238, fish=['Halibut'], note='sand in about 50 ft'),
    dict(n='Silver Strand', k='sand', lat=32.630, lon=-117.175, fish=H, note='sand in about 60 ft'),
    dict(n='Imperial Beach flats', k='sand', lat=32.590, lon=-117.165, fish=H, note='sand in about 55 ft'),
    dict(n='Zuñiga Shoal', k='sand', lat=32.6770, lon=-117.2253, fish=H, note='the shoal just outside the San Diego Bay entrance'),
    dict(n='Mission Bay Channel', k='bay', lat=32.7684, lon=-117.2395, fish=['Halibut', 'Calico bass', 'Sand bass'], note='the entrance channel and its jetty rock'),
    dict(n='Quivira Basin', k='bay', lat=32.7623, lon=-117.2387, fish=B),
    dict(n='Mariners Basin', k='bay', lat=32.7645, lon=-117.2484, fish=B),
    dict(n='Hidden Anchorage', k='bay', lat=32.7712, lon=-117.2209, fish=['Spotted bay bass']),
    dict(n='De Anza Cove', k='bay', lat=32.7953, lon=-117.2125, fish=B),
    dict(n='Americas Cup Harbor and Shelter Island', k='bay', lat=32.7214, lon=-117.2250, fish=B),
    dict(n='North San Diego Bay, off Harbor Island', k='bay', lat=32.7184, lon=-117.1945, fish=['Halibut', 'Sand bass', 'Bonito']),
    dict(n='Glorietta Bay', k='bay', lat=32.6778, lon=-117.1725, fish=B),
    dict(n='Crown Cove', k='bay', lat=32.6367, lon=-117.1414, fish=B + ['Bonefish'], note='bay side of the Silver Strand'),
    dict(n='Dana Cove', k='bay', lat=33.4623, lon=-117.7048, fish=B),
]
json.dump({'v': 1, 'built': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), 'source': 'Names and bay positions: USGS Geographic Names. Fish lists and the list itself: approved by the owner, Dec 9, 2026. Kelp is placed by the app from its satellite kelp map.', 'grounds': G},
          open('web/data/grounds.json', 'w'), ensure_ascii=False, separators=(',', ':'))
print(len(G), 'grounds')
