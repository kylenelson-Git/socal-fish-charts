"""v0.8.8: town and pier names along the coast
- data/places.json (pipeline/places.py: NOAA's charts, plus Mexico's coastal towns and the piers placed on the charted piers)
- big towns from zoom 8, the rest and the piers from 11 (Less covering the map, label rules); labels never overlap each other; Layers can turn them off and on
- canyon names (Kyle, Dec 22, 2026; spec: Canyon names on the map): 14 names on the water from zoom 9, all of them readable by zoom 10; names
  only, never a pin or a Trip plan ground; one inside a reserve or in Mexican waters carries its note; a canyon with a pin is never named twice

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v088.py http://127.0.0.1:8796/
"""
import asyncio, json, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
LAB = """() => { const els = [...document.querySelectorAll('.plc span, .landicon .lmt b')], r = els.map(e => e.getBoundingClientRect()); let over = 0;
  for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) if (r[i].left < r[j].right && r[i].right > r[j].left && r[i].top < r[j].bottom && r[i].bottom > r[j].top) over++;
  return { names: els.map(e => e.innerText), piers: document.querySelectorAll('.plc.pier').length, over }; }"""

CANYONS = {"Hueneme Canyon", "Mugu Canyon", "Dume Canyon", "Santa Monica Canyon", "Redondo Canyon", "San Pedro Sea Valley", "San Gabriel Canyon", "Newport Canyon", "Box Canyon", "Carlsbad Canyon",
           "La Jolla Canyon", "Coronado Canyon", "Catalina Canyon", "San Clemente Canyon"}
PINNED = {"Carlsbad Canyon", "La Jolla Canyon", "Coronado Canyon", "Catalina Canyon", "San Clemente Canyon"}   # these have a pin in data/spots.json
CLAB = """() => [...document.querySelectorAll('.plc.canyon span')].map(e => ({ n: e.firstChild.textContent, note: (e.querySelector('small') || {}).textContent || '' }))"""
PINS = """() => [...document.querySelectorAll('.leaflet-tooltip.lbl, .sname .lbl')].map(e => e.innerText.split(' · ')[0])"""
CROSS = """() => { const all = [...document.querySelectorAll('.plc span')].map(e => [!!e.closest('.canyon'), e.getBoundingClientRect()]);   // a canyon's name over any other name
  return all.filter(([c, a]) => c && all.some(([, b]) => b !== a && a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top)).length; }"""
UNDER = """() => { const pins = [...document.querySelectorAll('.leaflet-marks-pane path')].map(e => e.getBoundingClientRect()).filter(r => r.width);
  return [...document.querySelectorAll('.plc.canyon span')].filter(e => { const b = e.getBoundingClientRect(); return pins.some(r => { const x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2; return x > b.left && x < b.right && y > b.top - 4 && y < b.bottom + 4; }); }).map(e => e.innerText); }"""
WEBDATA = pathlib.Path(__file__).resolve().parent.parent / "web" / "data"
# The areas NOAA's charts name (ENC Direct, read Dec 28, 2026), at most 80 points each: chart US3CA70M, Carlsbad Canyon from US4CA73M, Sixtymile Bank from US2WC05M.
# A pin whose source line says "NOAA chart named area" belongs in its own. NOAA's charts don't agree on Coronado Canyon: US4CA74M writes the name 5 nautical miles further west,
# over open bottom about 3,500 ft down, where our pin stood until Dec 28, 2026. US2PACTZ and US2WC05M write it over a smaller side valley
# about 2 nautical miles north-east. The main canyon in NOAA's depths, with walls over 1,000 ft high, is in US3CA70M's area.
NAMED = {
    "catcyn": [(33.364, -118.609), (33.366, -118.611), (33.367, -118.614), (33.367, -118.615), (33.369, -118.619), (33.371, -118.620), (33.372, -118.620), (33.374, -118.621), (33.374, -118.626), (33.374, -118.629), (33.375, -118.630), (33.378, -118.631), (33.382, -118.622), (33.392, -118.601), (33.402, -118.581), (33.407, -118.570), (33.413, -118.558), (33.414, -118.550), (33.413, -118.540), (33.411, -118.536), (33.408, -118.534), (33.402, -118.529), (33.398, -118.524), (33.395, -118.521), (33.395, -118.518), (33.394, -118.515), (33.393, -118.514), (33.391, -118.514), (33.388, -118.515), (33.386, -118.513), (33.387, -118.510), (33.386, -118.504), (33.386, -118.504), (33.384, -118.505), (33.381, -118.509), (33.378, -118.512), (33.376, -118.515), (33.377, -118.519), (33.376, -118.522), (33.374, -118.523), (33.372, -118.527), (33.369, -118.532), (33.367, -118.536), (33.367, -118.553), (33.366, -118.562), (33.365, -118.583), (33.364, -118.594)],
    "sanclemcyn": [(32.719, -118.181), (32.718, -118.179), (32.714, -118.176), (32.711, -118.172), (32.708, -118.169), (32.707, -118.168), (32.706, -118.168), (32.704, -118.168), (32.703, -118.168), (32.702, -118.168), (32.700, -118.169), (32.699, -118.170), (32.696, -118.173), (32.696, -118.175), (32.695, -118.180), (32.696, -118.187), (32.698, -118.193), (32.701, -118.198), (32.711, -118.211), (32.716, -118.219), (32.720, -118.224), (32.722, -118.227), (32.731, -118.237), (32.737, -118.244), (32.743, -118.252), (32.749, -118.260), (32.751, -118.262), (32.756, -118.268), (32.765, -118.278), (32.769, -118.283), (32.772, -118.286), (32.778, -118.293), (32.780, -118.295), (32.782, -118.297), (32.788, -118.300), (32.788, -118.300), (32.792, -118.301), (32.793, -118.302), (32.795, -118.301), (32.796, -118.301), (32.797, -118.300), (32.798, -118.300), (32.798, -118.299), (32.798, -118.297), (32.798, -118.294), (32.798, -118.294), (32.798, -118.293), (32.796, -118.287), (32.790, -118.279), (32.783, -118.270), (32.775, -118.258), (32.759, -118.237), (32.759, -118.237), (32.747, -118.220), (32.735, -118.203), (32.721, -118.183)],
    "coronadocyn": [(32.531, -117.345), (32.534, -117.321), (32.534, -117.320), (32.532, -117.308), (32.532, -117.307), (32.529, -117.292), (32.525, -117.286), (32.520, -117.284), (32.517, -117.285), (32.514, -117.286), (32.509, -117.290), (32.508, -117.295), (32.507, -117.300), (32.505, -117.321), (32.501, -117.342), (32.500, -117.345), (32.498, -117.353), (32.498, -117.355), (32.498, -117.357), (32.497, -117.361), (32.496, -117.366), (32.496, -117.369), (32.495, -117.376), (32.495, -117.377), (32.501, -117.381), (32.505, -117.382), (32.508, -117.384), (32.523, -117.391), (32.525, -117.389), (32.526, -117.389), (32.526, -117.386), (32.527, -117.382), (32.528, -117.378), (32.528, -117.374), (32.528, -117.373)],
    "lajollacyn": [(32.943, -117.425), (32.940, -117.409), (32.934, -117.391), (32.931, -117.382), (32.919, -117.350), (32.915, -117.342), (32.915, -117.342), (32.909, -117.338), (32.908, -117.338), (32.902, -117.336), (32.898, -117.338), (32.896, -117.339), (32.892, -117.344), (32.891, -117.345), (32.889, -117.349), (32.888, -117.354), (32.888, -117.354), (32.889, -117.364), (32.893, -117.374), (32.900, -117.395), (32.902, -117.400), (32.913, -117.444), (32.913, -117.448), (32.916, -117.470), (32.919, -117.475), (32.923, -117.480), (32.923, -117.481), (32.934, -117.482), (32.942, -117.477), (32.946, -117.455), (32.945, -117.436)],
    "catesc": [(33.298, -118.553), (33.299, -118.555), (33.307, -118.555), (33.313, -118.561), (33.319, -118.561), (33.321, -118.555), (33.322, -118.550), (33.323, -118.546), (33.326, -118.539), (33.331, -118.514), (33.326, -118.504), (33.319, -118.489), (33.313, -118.480), (33.309, -118.465), (33.303, -118.437), (33.297, -118.413), (33.294, -118.393), (33.291, -118.368), (33.290, -118.361), (33.289, -118.352), (33.288, -118.347), (33.286, -118.328), (33.280, -118.324), (33.269, -118.328), (33.264, -118.329), (33.260, -118.331), (33.253, -118.333), (33.245, -118.335), (33.227, -118.341), (33.231, -118.356), (33.242, -118.393), (33.246, -118.402), (33.247, -118.418), (33.251, -118.437), (33.256, -118.449), (33.260, -118.461), (33.265, -118.476), (33.270, -118.493), (33.278, -118.513), (33.283, -118.522), (33.288, -118.531), (33.294, -118.538), (33.299, -118.547), (33.298, -118.551)],
    "coronadoesc": [(32.682, -117.482), (32.697, -117.489), (32.699, -117.490), (32.703, -117.492), (32.706, -117.493), (32.710, -117.494), (32.710, -117.495), (32.712, -117.495), (32.723, -117.499), (32.732, -117.498), (32.734, -117.496), (32.736, -117.493), (32.737, -117.488), (32.738, -117.485), (32.738, -117.481), (32.737, -117.471), (32.726, -117.462), (32.713, -117.452), (32.703, -117.446), (32.686, -117.435), (32.672, -117.427), (32.655, -117.416), (32.642, -117.408), (32.635, -117.404), (32.589, -117.375), (32.578, -117.368), (32.573, -117.368), (32.569, -117.368), (32.560, -117.371), (32.556, -117.383), (32.556, -117.388), (32.556, -117.390), (32.557, -117.394), (32.558, -117.398), (32.564, -117.402), (32.581, -117.415), (32.586, -117.419), (32.592, -117.424), (32.609, -117.435), (32.615, -117.439), (32.622, -117.445), (32.626, -117.448), (32.628, -117.449), (32.629, -117.450), (32.636, -117.455), (32.637, -117.456), (32.639, -117.456), (32.640, -117.457), (32.645, -117.461), (32.646, -117.462), (32.658, -117.470), (32.661, -117.472)],
    "carlsbadcyn": [(33.074, -117.479), (33.074, -117.479), (33.074, -117.487), (33.077, -117.490), (33.080, -117.493), (33.082, -117.493), (33.086, -117.491), (33.089, -117.486), (33.090, -117.485), (33.095, -117.473), (33.101, -117.455), (33.102, -117.452), (33.106, -117.439), (33.108, -117.430), (33.110, -117.419), (33.110, -117.418), (33.109, -117.417), (33.109, -117.416), (33.109, -117.415), (33.110, -117.411), (33.110, -117.409), (33.111, -117.405), (33.111, -117.404), (33.111, -117.403), (33.111, -117.402), (33.111, -117.402), (33.111, -117.401), (33.111, -117.400), (33.111, -117.399), (33.111, -117.399), (33.112, -117.398), (33.112, -117.396), (33.112, -117.395), (33.111, -117.395), (33.110, -117.396), (33.109, -117.397), (33.109, -117.397), (33.108, -117.397), (33.108, -117.396), (33.108, -117.396), (33.108, -117.396), (33.107, -117.396), (33.107, -117.396), (33.107, -117.396), (33.106, -117.396), (33.106, -117.396), (33.105, -117.396), (33.105, -117.397), (33.105, -117.397), (33.104, -117.399), (33.104, -117.399), (33.104, -117.400), (33.103, -117.403), (33.102, -117.405), (33.102, -117.407), (33.102, -117.408), (33.102, -117.408), (33.101, -117.408), (33.101, -117.409), (33.100, -117.409), (33.100, -117.410), (33.100, -117.410), (33.098, -117.416), (33.094, -117.424), (33.093, -117.427), (33.091, -117.435), (33.086, -117.450)],
    "sixtymile": [(31.983, -118.180), (31.983, -118.189), (31.985, -118.198), (31.987, -118.205), (31.993, -118.224), (31.997, -118.235), (32.000, -118.245), (32.005, -118.255), (32.009, -118.262), (32.017, -118.280), (32.020, -118.284), (32.024, -118.287), (32.028, -118.287), (32.034, -118.287), (32.040, -118.287), (32.048, -118.286), (32.056, -118.286), (32.062, -118.287), (32.069, -118.289), (32.074, -118.292), (32.081, -118.293), (32.086, -118.293), (32.092, -118.293), (32.099, -118.291), (32.106, -118.287), (32.110, -118.282), (32.114, -118.274), (32.119, -118.260), (32.121, -118.255), (32.125, -118.248), (32.127, -118.240), (32.128, -118.230), (32.128, -118.218), (32.127, -118.210), (32.127, -118.202), (32.127, -118.196), (32.126, -118.194), (32.124, -118.190), (32.116, -118.183), (32.114, -118.180), (32.105, -118.175), (32.100, -118.173), (32.094, -118.168), (32.092, -118.164), (32.092, -118.164), (32.090, -118.155), (32.086, -118.147), (32.082, -118.143), (32.077, -118.142), (32.069, -118.142), (32.062, -118.146), (32.058, -118.152), (32.053, -118.161), (32.047, -118.164), (32.040, -118.164), (32.020, -118.159), (32.017, -118.159), (31.999, -118.157), (31.998, -118.158), (31.989, -118.161), (31.987, -118.163), (31.986, -118.164), (31.985, -118.165), (31.985, -118.167), (31.984, -118.171)],
}
# NOAA's depth mosaic (gis.ngdc.noaa.gov, read Dec 28, 2026) from wall to wall across Coronado Canyon at 117.337 W: latitude, feet
ACROSS = [(32.5163, 888), (32.5180, 1037), (32.5188, 1195), (32.5197, 1420), (32.5205, 1642), (32.5213, 1736), (32.5222, 1743), (32.5230, 1730), (32.5238, 1698), (32.5247, 1551), (32.5255, 1327), (32.5263, 1115)]
def data(n): return json.load(open(WEBDATA / n, encoding="utf-8"))

def inside(la, lo, ring):   # ring: [lat, lon] points
    hit = False
    for (y1, x1), (y2, x2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > la) != (y2 > la) and lo < (x2 - x1) * (la - y1) / (y2 - y1) + x1: hit = not hit
    return hit

def mexican(la, lo, line):   # south of the treaty line, as inMexico in app.js
    if lo >= line[0][1]: return la < line[0][0]
    for (a1, o1), (a2, o2) in zip(line, line[1:]):
        if o2 <= lo <= o1: return la < a1 + (lo - o1) / (o2 - o1) * (a2 - a1)
    return la < line[-1][0]

def canyon_data(check):
    rows, spots = data("places.json").get("canyons") or [], data("spots.json")
    check("canyons_the_14_names", {c["n"] for c in rows} == CANYONS and len(rows) == 14, [c["n"] for c in rows])
    by, pins = {c["n"]: c for c in rows}, {s["id"]: s for s in spots["spots"]}
    box, known = by.get("Box Canyon", {}), next(k for k in data("grounds.json")["known"] if k["n"] == "Box Canyon")
    check("canyons_box_canyon_is_the_trip_plan_center_and_not_a_pin", (box.get("lat"), box.get("lon")) == (known["lat"], known["lon"]) and "spot" not in box and not any(s["n"] == "Box Canyon" for s in spots["spots"]), (box, known))
    check("canyons_with_a_pin_sit_on_it", {c["n"] for c in rows if c.get("spot")} == PINNED and all((c["lat"], c["lon"], c["n"]) == (pins[c["spot"]]["lat"], pins[c["spot"]]["lon"], pins[c["spot"]]["s"]) for c in rows if c.get("spot")), rows)
    named = {i for i, p in pins.items() if (p.get("src") or "").startswith("NOAA chart named area")}
    check("pins_named_for_a_charted_area_lie_in_it", named == set(NAMED) and all(inside(pins[i]["lat"], pins[i]["lon"], NAMED[i]) for i in named), [i for i in named | set(NAMED) if i not in NAMED or i not in named or not inside(pins[i]["lat"], pins[i]["lon"], NAMED[i])])
    cor = pins["coronadocyn"]
    check("coronado_canyons_pin_is_on_its_floor", abs(cor["lon"] + 117.337) < .0005 and min(ACROSS, key=lambda a: abs(a[0] - cor["lat"]))[1] >= .98 * max(d for _, d in ACROSS), (cor["lat"], cor["lon"]))
    bad = []
    for c in rows:
        areas = [a for a in data("mpa.json")["areas"] if any(inside(c["lat"], c["lon"], r) for r in a["rings"])]
        want = "Mexican waters" if mexican(c["lat"], c["lon"], spots["boundary"]) else "no-take reserve" if any(a["noTake"] for a in areas) else "protected area" if areas else ""
        if c.get("note", "") != want: bad.append((c["n"], c.get("note"), want))
    check("canyons_in_a_reserve_or_mexican_waters_carry_the_note_and_no_other_does", rows and not bad, bad)

async def canyon_map(pg, check, tag=''):
    ok = check; check = lambda n, *a: ok(n + tag, *a)
    by = {c["n"]: c for c in data("places.json").get("canyons") or []}
    async def at(la, lo, z, ms=350): await pg.evaluate(VIEW % (la, lo, z)); await pg.wait_for_timeout(ms); return {x["n"]: x["note"] for x in await pg.evaluate(CLAB)}
    async def layer(k, on): await pg.evaluate("([k, on]) => { const c = document.querySelector(k); c.checked = on; c.dispatchEvent(new Event('change', { bubbles: true })); }", [k, on]); await pg.wait_for_timeout(400)
    z8 = await at(33.3, -117.8, 8, 800); z9 = await at(33.3, -117.6, 9, 800)
    check("canyons_none_at_zoom_8_box_canyon_from_zoom_9", not z8 and "Box Canyon" in z9, (z8, z9))
    miss, notes, over = [], {}, []
    for n, c in by.items():
        got = await at(c["lat"], c["lon"], 10)
        if n not in got: miss.append(n)
        else: notes[n] = got[n]
        if (await pg.evaluate(CROSS)) or not tag and (await pg.evaluate(LAB))["over"]: over.append(n)
    check("canyons_every_name_shows_at_zoom_10", by and not miss, miss)
    check("canyons_never_overlap_another_name", by and not over, over)
    check("canyons_notes_are_on_the_map", {n: v for n, v in notes.items() if v} == {"Dume Canyon": "no-take reserve", "Coronado Canyon": "Mexican waters"}, notes)
    twice, lost = [], []
    for n in sorted(PINNED & set(by)):
        got, pins = await at(by[n]["lat"], by[n]["lon"], 11), await pg.evaluate(PINS)
        if n in got: twice.append(n)
        if n not in pins: lost.append(n)
    check("canyons_a_pinned_one_is_named_once_at_zoom_11", by and not twice and not lost, (twice, lost))
    if not by: return
    lj = by["La Jolla Canyon"]; await at(lj["lat"], lj["lon"], 11)
    await layer("#lSpots", False); off = {x["n"] for x in await pg.evaluate(CLAB)}
    await layer("#lSpots", True); on = {x["n"] for x in await pg.evaluate(CLAB)}
    check("canyons_with_the_pins_off_the_name_comes_back_and_leaves_again", "La Jolla Canyon" in off and "La Jolla Canyon" not in on, (off, on))
    # the pins switched off, the map zoomed across 11, the pins switched back on: named once, neither twice nor not at all (review, Dec 22)
    async def once(): c, t = [x["n"] for x in await pg.evaluate(CLAB)], await pg.evaluate(PINS); return {n: c.count(n) + t.count(n) for n in ("La Jolla Canyon",)}
    seen = {}
    for a, z in ((9, 11), (11, 10)):
        await at(lj["lat"], lj["lon"], a); await layer("#lSpots", False); await at(lj["lat"], lj["lon"], z); await layer("#lSpots", True); seen[f"{a} to {z}"] = await once()
    check("canyons_named_once_after_the_pins_go_off_and_on_across_zoom_11", all(v == 1 for d in seen.values() for v in d.values()), seen)
    hid = []   # no spot's pin sits on a canyon's name (its rim may touch the first or last letter: off the Coronados, pins stand on every side)
    for n in ("Catalina Canyon", "Coronado Canyon", "San Clemente Canyon", "La Jolla Canyon", "Box Canyon"):
        for z in (9, 10):
            await at(by[n]["lat"], by[n]["lon"], z); hid += [[n, z, h] for h in await pg.evaluate(UNDER)]
    check("canyons_no_pin_covers_a_name", not hid, hid)
    await at(lj["lat"], lj["lon"], 11)
    await pg.evaluate("document.querySelector('#modes [data-mode=wind]').click()"); await pg.wait_for_timeout(900); w = {x["n"] for x in await pg.evaluate(CLAB)}
    await pg.evaluate("document.querySelector('#modes [data-mode=gray]').click()"); await pg.wait_for_timeout(600)
    check("canyons_named_in_the_wind_view_too", "La Jolla Canyon" in w, w)

async def canyon_broken(b, check):   # an older saved places.json has no canyons; a damaged one must not take the towns with it
    for tag, val in (("none", None), ("damaged", [None, 7, {"n": "No place"}, {"n": 7, "lat": 33.0, "lon": -117.9}, {"n": {}, "lat": 32.9, "lon": -117.9}, {"n": "Half Canyon", "lat": "x", "lon": -117.6}, {"n": "Good Canyon", "lat": 33.0, "lon": -117.6}])):
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles"); await fresh_data(ctx)
        await ctx.add_init_script(f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));")
        d = data("places.json"); d.pop("canyons", None)
        if val is not None: d["canyons"] = val
        await ctx.route("**/data/places.json*", (lambda body: lambda route: route.fulfill(body=body, content_type="application/json"))(json.dumps(d)))
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.evaluate(VIEW % (33.1, -117.5, 9)); await pg.wait_for_timeout(1500)
        names, can = (await pg.evaluate(LAB))["names"], [x["n"] for x in await pg.evaluate(CLAB)]
        check(f"canyons_{tag}_the_towns_still_show", {"Carlsbad", "San Clemente"} <= set(names) and can == ([] if val is None else ["Good Canyon"]) and not errs, (names, can, errs[:2]))
        await ctx.close()

async def canyon_wide_font(b, check):   # phones and test machines draw these names in different lettering: the same checks in a wide one (review, Dec 22)
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles"); await fresh_data(ctx)
    await ctx.add_init_script(f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9'));")
    async def wide(route):
        r = await route.fetch(); t, k = re.subn(r"system-ui, ?-apple-system", 'DejaVu Sans,system-ui,-apple-system', await r.text()); swaps.append(k)
        await route.fulfill(response=r, body=t)
    swaps = []; await ctx.route(re.compile(r"/app\.(js|css)(\?|$)"), wide)
    pg = await ctx.new_page(); await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1000)
    check("canyons_wide_lettering_is_on", len(swaps) == 2 and all(swaps), swaps)
    await canyon_map(pg, check, "_in_wide_lettering"); await ctx.close()

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    d = json.load(open(pathlib.Path(__file__).resolve().parent.parent / "web" / "data" / "places.json", encoding="utf-8"))
    check("data_file", len(d["towns"]) >= 45 and len(d["piers"]) >= 18 and all(p[3] == 1 for p in d["piers"]) and any(t[0] == "Ensenada" for t in d["towns"]), (len(d["towns"]), len(d["piers"])))
    canyon_data(check)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
        await pg.evaluate(VIEW % (33.2, -117.6, 8)); await pg.wait_for_timeout(1500)
        z8 = await pg.evaluate(LAB); out["z8"] = z8["names"]
        check("z8_big_towns_only", z8["names"] and "Oceanside" in z8["names"] and "Leucadia" not in z8["names"] and z8["piers"] == 0 and z8["over"] == 0, z8)
        await pg.evaluate(VIEW % (32.80, -117.25, 11)); await pg.wait_for_timeout(1500)
        z11 = await pg.evaluate(LAB); out["z11"] = z11["names"]
        check("z11_towns_and_piers", {"Pacific Beach", "Crystal Pier"} <= set(z11["names"]) and z11["piers"] >= 1 and z11["over"] == 0, z11)
        await pg.evaluate(VIEW % (31.86, -116.65, 10)); await pg.wait_for_timeout(1500)
        mx = await pg.evaluate(LAB)
        check("mexico_towns", "Ensenada" in mx["names"], mx["names"])
        await canyon_map(pg, check)
        await pg.evaluate(VIEW % (32.80, -117.25, 11)); await pg.wait_for_timeout(800)
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate("(() => { const c = document.querySelector('#lPlaces'); c.checked = false; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(400)
        check("turns_off", await pg.evaluate("document.querySelectorAll('.plc').length") == 0 and json.loads(await pg.evaluate("localStorage.getItem('sfc.state')"))["places"] is False)
        await pg.evaluate("(() => { const c = document.querySelector('#lPlaces'); c.checked = true; c.dispatchEvent(new Event('change', { bubbles: true })); })()"); await pg.wait_for_timeout(400)
        check("turns_on", await pg.evaluate("document.querySelectorAll('.plc').length") > 3)
        check("no_errors", not errs, errs[:3])
        await canyon_broken(b, check)
        await canyon_wide_font(b, check)
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
