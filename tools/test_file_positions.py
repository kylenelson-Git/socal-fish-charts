"""Positions read from files and lists land where they were written, and what's left out is counted (requirements D2, D4, D6; Dec 23, 2026).
Every place is made up, and where each belongs is worked out here from whole degrees and minutes, never by the app.
    python3 tools/run_gate.py --only test_file_positions.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_file_positions.py)"""
import asyncio, base64, csv, io, json, sys, time, zipfile
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}", flush=True)

# One place in each way of writing it. d: whole degrees, m: whole minutes, t: thousandths of a minute (always a multiple of 50, so the seconds are whole)
dd = lambda d, m, t: d + (m * 1000 + t) / 60000
DM = {   # the latitude and the longitude of a row, as a person or a plotter's list may write them
    "dash_letters": lambda a, o: (f"{a[0]}-{a[1]:02d}.{a[2]:03d}N", f"{o[0]}-{o[1]:02d}.{o[2]:03d}W"),
    "dash_plain": lambda a, o: (f"{a[0]}-{a[1]:02d}.{a[2]:03d}", f"{o[0]}-{o[1]:02d}.{o[2]:03d}"),
    "dash_minus_west": lambda a, o: (f"{a[0]}-{a[1]:02d}.{a[2]:03d}", f"-{o[0]}-{o[1]:02d}.{o[2]:03d}"),
    "dash_seconds": lambda a, o: (f"{a[0]}-{a[1]:02d}-{a[2] * 60 // 1000:02d}", f"{o[0]}-{o[1]:02d}-{o[2] * 60 // 1000:02d}"),
    "dash_seconds_letters_first": lambda a, o: (f"N{a[0]}-{a[1]:02d}-{a[2] * 60 // 1000:02d}", f"W{o[0]}-{o[1]:02d}-{o[2] * 60 // 1000:02d}"),
    "dash_long": lambda a, o: (f"{a[0]}\u2013{a[1]:02d}.{a[2]:03d} N", f"{o[0]}\u2013{o[1]:02d}.{o[2]:03d} W"),
    "dash_spaced": lambda a, o: (f"{a[0]} - {a[1]:02d}.{a[2]:03d} N", f"{o[0]} - {o[1]:02d}.{o[2]:03d} W"),
    "space": lambda a, o: (f"{a[0]} {a[1]:02d}.{a[2]:03d}N", f"{o[0]} {o[1]:02d}.{o[2]:03d}W"),
    "space_minus_west": lambda a, o: (f"{a[0]} {a[1]:02d}.{a[2]:03d}", f"-{o[0]} {o[1]:02d}.{o[2]:03d}"),
    "letters_first": lambda a, o: (f"N{a[0]} {a[1]:02d}.{a[2]:03d}", f"W{o[0]} {o[1]:02d}.{o[2]:03d}"),
    "letters_first_spaced": lambda a, o: (f"N {a[0]}\u00b0 {a[1]:02d}.{a[2]:03d}'", f"W {o[0]}\u00b0 {o[1]:02d}.{o[2]:03d}'"),
    "degree_mark": lambda a, o: (f"{a[0]}\u00b0 {a[1]:02d}.{a[2]:03d}' N", f"{o[0]}\u00b0 {o[1]:02d}.{o[2]:03d}' W"),
    "degree_prime": lambda a, o: (f"{a[0]}\u00b0{a[1]:02d}.{a[2]:03d}\u2032N", f"{o[0]}\u00b0{o[1]:02d}.{o[2]:03d}\u2032W"),
    "degree_dash": lambda a, o: (f"{a[0]}\u00b0-{a[1]:02d}.{a[2]:03d}'", f"{o[0]}\u00b0-{o[1]:02d}.{o[2]:03d}'"),
    "dms_marks": lambda a, o: (f"{a[0]}\u00b0{a[1]:02d}'{a[2] * 60 // 1000:02d}\"N", f"{o[0]}\u00b0{o[1]:02d}'{o[2] * 60 // 1000:02d}\"W"),
    "dms_marks_decimal": lambda a, o: (f"{a[0]}\u00b0 {a[1]:02d}\u2032 {a[2] * 60 / 1000:04.1f}\u2033 N", f"{o[0]}\u00b0 {o[1]:02d}\u2032 {o[2] * 60 / 1000:04.1f}\u2033 W"),
    "dms_colons": lambda a, o: (f"{a[0]}:{a[1]:02d}:{a[2] * 60 // 1000:02d}", f"-{o[0]}:{o[1]:02d}:{o[2] * 60 // 1000:02d}"),
    "dms_spaces": lambda a, o: (f"{a[0]} {a[1]:02d} {a[2] * 60 // 1000:02d} N", f"{o[0]} {o[1]:02d} {o[2] * 60 // 1000:02d} W"),
    "words": lambda a, o: (f"{a[0]} deg {a[1]:02d}.{a[2]:03d} min North", f"{o[0]} deg {o[1]:02d}.{o[2]:03d} min West"),
    "comma_minutes": lambda a, o: (f"{a[0]}\u00b0 {a[1]:02d},{a[2]:03d}' N", f"{o[0]}\u00b0 {o[1]:02d},{o[2]:03d}' W"),
    "decimal": lambda a, o: (f"{dd(*a):.6f}", f"-{dd(*o):.6f}"),
    "decimal_plus": lambda a, o: (f"+{dd(*a):.6f}", f"-{dd(*o):.6f}"),
    "decimal_long_minus": lambda a, o: (f"{dd(*a):.6f}", f"\u2212{dd(*o):.6f}"),
    "decimal_letters": lambda a, o: (f"{dd(*a):.6f} N", f"{dd(*o):.6f} W"),
    "decimal_letters_first": lambda a, o: (f"N{dd(*a):.6f}", f"W{dd(*o):.6f}"),
    "decimal_minus_and_letter": lambda a, o: (f"{dd(*a):.6f}N", f"-{dd(*o):.6f}W"),
    "decimal_degree_mark": lambda a, o: (f"{dd(*a):.6f}\u00b0", f"-{dd(*o):.6f}\u00b0"),
    "decimal_comma": lambda a, o: (f"{dd(*a):.6f}".replace('.', ','), f"-{dd(*o):.6f}".replace('.', ',')),
}
BARE = {"dash_plain", "dash_seconds", "degree_dash"}   # no letter and no minus
# Not certain, or another part of the world: never saved. (A place 40 miles off is worse than one left out.)
BAD = {
    "south_letter": ("33-17.400S", "118-16.200W"), "east_letter": ("33-17.400N", "118-16.200E"), "south_first": ("S33 17.400", "W118 16.200"), "east_first": ("N33 17.400", "E118 16.200"),
    "east_word": ("33.29", "118.27 East"), "south_decimal": ("-33.29", "-118.27"), "south_dash": ("-33-17.400", "118-16.200"), "minus_and_north": ("-33-17.400N", "118-16.200W"), "minus_and_east": ("33.29", "-118.27E"),
    "plus_is_east": ("33.29", "+118.27"), "minutes_over_60": ("33-77.400N", "118-16.200W"), "seconds_over_60": ("33-17-74", "118-16-12"), "half_degree_and_minutes": ("33.5 17.400", "118 16.200"), "half_minute_and_seconds": ("33 17.5 24", "118 16 12"),
    "dots": ("33.17.24", "118.16.12"), "dots_decimal": ("33.17.400", "118.16.200"), "run_together": ("3317.400N", "11816.200W"), "swapped": ("-118.27", "33.29"), "swapped_letters": ("118-16.200W", "33-17.400N"), "wrong_letters": ("33-17.400W", "118-16.200N"),
    "whole_degrees": ("33", "-118"), "both_in_one": ("33 17.400N 118 16.200W", "118 16.200W"), "four_numbers": ("33 17 24 5", "118 16 12 5"), "words": ("33 or 17.4", "118 or 16.2"), "blank": ("", ""), "one_blank": ("33.29", ""), "zero": ("0", "0"), "two_commas": ("33,17,24", "118,16,12"),
    "far_north": ("36.80", "-121.90"), "a_range": ("33.29-33.35", "-118.27"),
}
PLACES = {k: ((33, 10 + i, 400), (118, 5 + i, 200)) for i, k in enumerate(DM)}
RIGHT = {k: (dd(*a), -dd(*o)) for k, (a, o) in PLACES.items()}
TEXT = {k: DM[k](*PLACES[k]) for k in DM}
def table(rows, head=("Name", "Latitude", "Longitude"), sep=','):
    f = io.StringIO(); w = csv.writer(f, delimiter=sep); w.writerow(head); w.writerows(rows); return f.getvalue().encode()
GPX = lambda body: f'<?xml version="1.0"?><gpx version="1.1" creator="made up" xmlns="http://www.topografix.com/GPX/1/1">{body}</gpx>'.encode()
KML = lambda pts: ('<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>' + ''.join(f'<Placemark><name>{n}</name><Point><coordinates>{c}</coordinates></Point></Placemark>' for n, c in pts) + '</Document></kml>').encode()
GEO = lambda feats: json.dumps({"type": "FeatureCollection", "features": feats}).encode()
near = lambda m, p: abs(m[1] - p[0]) < 2e-6 and abs(m[2] - p[1]) < 2e-6


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(marks=(), look=390):
            ctx = await b.new_context(viewport={'width': look, 'height': 844}, device_scale_factor=1, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            # (bkNudge: the weekly backup reminder, 9 s after opening, has been up already: on a slow machine it covered what the app says about a file)
            ls = {'sfc.test': '1', 'sfc.state': json.dumps({"screen": "day", "port": 0}), 'sfc.ver': '"0.36.46"', 'sfc.portSet': '1', 'sfc.tipsSeen': '1', 'sfc.bkNudge': str(int(time.time() * 1000)), 'sfc.marks': json.dumps(list(marks))}
            await ctx.add_init_script(f"try {{ if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(ls)})) localStorage.setItem(k, v); }} catch (e) {{}}")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route(lambda u: not u.startswith(BASE), lambda r: r.abort())
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500)
            return ctx, pg
        async def marks(pg): return await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').map(m => [m.name, m.lat, m.lon])")
        SAY = "document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').innerText.replace(/\\s+/g, ' ').trim()"
        async def bring(pg, name, data):   # one file through Add spots → From a file; what it added, and what the app said
            n = len(await marks(pg)); await pg.evaluate("document.querySelector('#toast').hidden = true; document.querySelector('#toast').textContent = ''; document.querySelector('#mineAdd').click()")
            async with pg.expect_file_chooser() as fc: await pg.evaluate("document.querySelector('#asFile').click()")
            await (await fc.value).set_files([{"name": name, "mimeType": "text/plain", "buffer": data}]); said = ''
            for _ in range(80):
                await pg.wait_for_timeout(100); said = await pg.evaluate(SAY)
                if said: break
            await pg.evaluate("document.querySelector('#asClose').click()"); return (await marks(pg))[n:], said

        # ---------- D2 ----------
        ctx, pg = await page()
        for sep, ext in ((',', 'comma'), (';', 'semicolon'), ('\t', 'tab')):
            keys = [k for k in DM] if sep == ',' else ["dash_letters", "dash_seconds", "degree_mark", "decimal_comma"]; got = []
            for part in ([k for k in keys if k in BARE], [k for k in keys if k not in BARE]):   # (a list is written one way: with a minus or a W, or with neither)
                more, said = await bring(pg, 'list.csv', table([(f"{ext} {k}", *TEXT[k]) for k in part], sep=sep)); got += more
            by = {g[0]: g for g in got}
            wrong = {k: [TEXT[k], by.get(f"{ext} {k}"), RIGHT[k]] for k in keys if f"{ext} {k}" not in by or not near(by[f"{ext} {k}"], RIGHT[k])}
            if sep == ',':
                for k in keys: check(f"D2_csv_{k}_lands_where_it_was_written", k not in wrong, wrong.get(k))
            else: check(f"D2_csv_{ext}_separated_lands_right", not wrong, [wrong, said])
            await ctx.close(); ctx, pg = await page()
        got, said = await bring(pg, 'bad.csv', table([(k, *v) for k, v in BAD.items()] + [("good", "33.29", "-118.27")]))
        by = {g[0]: g for g in got}
        for k in BAD: check(f"D2_csv_{k}_is_never_guessed", k not in by, [BAD[k], by.get(k)])
        check("D2_the_good_row_beside_them_is_added", near(by.get("good", ("", 0, 0)), (33.29, -118.27)), got)
        check("D6_csv_counts_what_it_left_out", f"{len(BAD)} places were left out" in said, said); await ctx.close()

        ctx, pg = await page()   # longitudes with no sign: west here, also when others in the same column do have their minus
        got, said = await bring(pg, 'west.csv', table([("a", "33.29", "118.27"), ("b", "33.30", "118.28")])); check("D2_a_column_with_no_minus_signs_is_west", [g[2] for g in got] == [-118.27, -118.28], got)
        got, said = await bring(pg, 'mixed.csv', table([("c", "33.31", "-118.29"), ("d", "33.32", "118.30")])); check("D2_one_without_its_minus_among_others_with_it_is_west_too", [(g[0], g[2]) for g in got] == [("c", -118.29), ("d", -118.30)] and "left out" not in said, [got, said])
        got, said = await bring(pg, 'mixed2.csv', table([("m1", "33.41", "118.41"), ("m2", "33.42", "-118.42"), ("m3", "33.43", "118.43"), ("m4", "32.44", "114.6"), ("m5", "33.45", "122.9"), ("m6", "33-46.0", "118-16.2"), ("m7", "33.47", "118.47 E"), ("m8", "33.48", "118.48 East"), ("m9", "33.49", "118.49W")]))
        check("D2_only_an_east_that_is_written_is_left_out", [(g[0], g[2]) for g in got] == [("m1", -118.41), ("m2", -118.42), ("m3", -118.43), ("m4", -114.6), ("m5", -122.9), ("m6", -118.27), ("m9", -118.49)] and "2 places were left out" in said, [got, said])
        got, said = await bring(pg, 'cols.csv', table([("e", "33-17.4", "S", "118-16.2", "W"), ("f", "33-18.4", "N", "118-16.2", "E"), ("g", "33-19.4", "N", "118-16.2", "W")], head=("Name", "Latitude", "N/S", "Longitude", "E/W")))
        check("D2_south_and_east_in_a_column_of_their_own", [g[0] for g in got] == ["g"], [got, said])
        got, said = await bring(pg, 'east.csv', table([("h", "33.33", "118.31")], head=("Name", "Latitude (degrees_north)", "Longitude (degrees_east)"))); check("D2_a_column_called_east_is_east", not got, [got, said])
        got, said = await bring(pg, 'split.csv', table([("Split", "33", "17.4", "118", "16.2")], head=("Name", "Lat", "Lat Min", "Lon", "Lon Min"))); check("D2_minutes_in_a_column_of_their_own_are_not_dropped", all(near(g, (33.29, -118.27)) for g in got), [got, said])
        check("D2_no_errors", not pg.errs, pg.errs); await ctx.close()

        ctx, pg = await page()   # GPX: numbers only, by the format's own rules
        gp = {"plain": ("33.29", "-118.27"), "comma": ("33,30", "-118,28"), "spaces": (" 33.31 ", " -118.29 ")}
        gb = {"dash": ("33-17.400", "-118-16.200"), "dms": ("33 17 24", "-118 16 12"), "letters": ("33.29N", "118.27W"), "words": ("33.4x", "-118.4"), "blank": ("", "-118.4"), "over_90": ("133.29", "-118.27")}
        wpt = lambda d: ''.join(f'<wpt lat="{a}" lon="{o}"><name>{n}</name></wpt>' for n, (a, o) in d.items())
        got, said = await bring(pg, 'w.gpx', GPX(wpt({**gp, **gb}))); by = {g[0]: g for g in got}
        check("D2_gpx_positions_land_right", near(by.get("plain", (0, 0, 0)), (33.29, -118.27)) and near(by.get("comma", (0, 0, 0)), (33.30, -118.28)) and near(by.get("spaces", (0, 0, 0)), (33.31, -118.29)), got)
        check("D2_gpx_a_position_that_is_not_a_number_is_never_cut_short", set(by) == set(gp), by); check("D6_gpx_counts_what_it_left_out", "6 places were left out" in said, said)
        got, said = await bring(pg, 'r.gpx', GPX('<rte><name>bent</name><rtept lat="33.1" lon="-118.1"/><rtept lat="33-17.4" lon="-118-16.2"/><rtept lat="33.3" lon="-118.3"/></rte><rte><name>whole</name><rtept lat="33.1" lon="-118.1"/><rtept lat="33.3" lon="-118.3"/></rte>'))
        rt = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.routes') || '[]').map(r => r.name)"); check("D2_gpx_a_route_with_an_unreadable_point_is_left_out_whole", rt == ["whole"] and "1 route was left out" in said, [rt, said])
        await ctx.close(); ctx, pg = await page()   # KML and KMZ: longitude, latitude, height
        kg = {"plain": "-118.27,33.29,0", "no height": "-118.28,33.30", "spaced": " -118.29, 33.31, 0 ", "lines": "\n   -118.30,33.32,0\n  "}
        kb = {"decimal commas": "-118,27,33,29,0", "decimal commas 2": "-118,27,33,29", "swapped": "33.29,-118.27,0", "dash": "-118-16.2,33-17.4,0", "letters": "118.27W,33.29N,0", "east": "118.27,33.29,0", "far": "-121.9,36.8,0", "blank": "", "whole": "-118,27,33"}
        want = {"plain": (33.29, -118.27), "no height": (33.30, -118.28), "spaced": (33.31, -118.29), "lines": (33.32, -118.30)}
        z = io.BytesIO(); zf = zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED); zf.writestr('doc.kml', KML([*kg.items(), *kb.items()])); zf.close()
        for name, data in (('k.kml', KML([*kg.items(), *kb.items()])), ('k.kmz', z.getvalue())):
            got, said = await bring(pg, name, data); by = {g[0]: g for g in got}; ext = name[2:]
            check(f"D2_{ext}_positions_land_right_and_no_other_is_added", set(by) == set(kg) and all(near(by[k], want[k]) for k in kg), got); check(f"D6_{ext}_counts_what_it_left_out", f"{len(kb)} places were left out" in said, said)
            await ctx.close(); ctx, pg = await page()
        pt = lambda n, c, **k: {"type": "Feature", "geometry": {"type": "Point", "coordinates": c}, "properties": {"name": n, **k}}
        got, said = await bring(pg, 'saved.json', GEO([pt("plain", [-118.27, 33.29]), pt("words", ["-118-16.2", "33-17.4"]), pt("swapped", [33.29, -118.27]), pt("far", [-121.9, 36.8]), pt("nothing", None),
            {"type": "Feature", "geometry": None, "properties": {"Title": "takeout", "Location": {"Geo Coordinates": {"Latitude": "33.3000000", "Longitude": "-118.2800000"}}}},
            {"type": "Feature", "geometry": None, "properties": {"Title": "takeout dash", "Location": {"Geo Coordinates": {"Latitude": "33-17.4", "Longitude": "-118-16.2"}}}}])); by = {g[0]: g for g in got}
        check("D2_google_places_land_right_and_no_other_is_added", set(by) == {"plain", "takeout"} and near(by["plain"], (33.29, -118.27)) and near(by["takeout"], (33.30, -118.28)), got); check("D6_google_places_counts_what_it_left_out", "5 places were left out" in said, said)

        # pasted, typed and in a text file: right, or marked to check, or not read at all
        def pasted(r, right):   # one line's reading
            return "" if not r["spots"] else "marked" if any(x["two"] for x in r["spots"]) else "right" if right and len(r["spots"]) == 1 and near((0, r["spots"][0]["lat"], r["spots"][0]["lon"]), right) else [(x["lat"], x["lon"]) for x in r["spots"]]
        for how, line in (("", "Reef {a}, {o}"), ("_no_comma", "{a} {o} Reef"), ("_tab", "Reef\t{a}\t{o}")):
            res = {k: pasted(await pg.evaluate("t => sfcT.parseSpots(t)", line.format(a=a, o=o)), RIGHT[k]) for k, (a, o) in TEXT.items()}
            check(f"D2_pasted{how}_never_lands_wrong_unmarked", not [k for k, v in res.items() if v not in ("right", "marked", "")], res); check(f"D2_pasted{how}_nearly_every_way_is_read", sum(v == "right" for v in res.values()) >= len(res) - 3, res)
        flip = {k: pasted(await pg.evaluate("t => sfcT.parseSpots(t)", f"Reef {BAD[k][0]}, {BAD[k][1]}"), None) for k in ("south_letter", "east_letter", "south_first", "east_first", "east_word", "minus_and_east", "minutes_over_60", "seconds_over_60", "dots", "dots_decimal", "run_together", "far_north", "zero")}
        check("D2_pasted_south_east_and_nonsense_are_marked_or_not_read", all(v in ("", "marked") for v in flip.values()), flip)

        # a friend's link: numbers only
        s64 = lambda s: base64.urlsafe_b64encode(json.dumps({"v": 1, "s": s}).encode()).decode().rstrip('=')
        await pg.evaluate("h => { location.hash = h; }", "#spots=" + s64([["ok", 33.29, -118.27, "pin"], ["dash", "33-17.4", "-118-16.2", "pin"], ["none", None, None, "pin"], ["swapped", -118.27, 33.29, "pin"], ["east", 33.29, 118.27, "pin"]])); await pg.wait_for_timeout(500)
        t = await pg.evaluate("document.querySelector('#shareIn').innerText"); check("D2_a_link_takes_only_real_positions", '1 spot shared' in t and 'dash' not in t, t); check("D2_other_files_no_errors", not pg.errs, pg.errs); await ctx.close()

        # ---------- D6 ----------
        ctx, pg = await page()
        got, said = await bring(pg, 'list.txt', "Spot one 33 17.4N 118 16.2W\nSpot two 33 18.4N\nSpot three 33 19.4N 118 16.2W\nFar one 36 48.0N 121 54.0W\nSpot five 33.20.4 118.16.2\n".encode())
        check("D6_a_text_list_counts_what_it_left_out", len(got) == 2 and "Added 2 spots" in said and "3 lines were left out" in said, [got, said])
        got, said = await bring(pg, 'again.csv', table([("x", "33-17.4", "118-16.2"), ("y", "oops", "118-16.2")])); check("D6_with_what_was_already_saved_too", not got and "already have" in said and "1 place was left out" in said, [got, said])
        got, said = await bring(pg, 'none.csv', table([("x", "36.8", "-121.9"), ("y", "36.9", "-121.9")])); check("D6_with_nothing_to_add_it_says_why", not got and "2 places were left out" in said and "No spots found" not in said, [got, said])
        got, said = await bring(pg, 'fine.csv', table([("z", "33.50", "-118.50")])); check("D6_nothing_left_out_says_nothing", len(got) == 1 and "left out" not in said, said)
        # one that can't be read for sure is counted, and is never the name of the spot after it
        ODD = ["3308.870N 12010.184W Lobster", "Lobster 3308.870N 12010.184W", "3308.870 N, 12010.184 W", "N3308.870 W12010.184", "3308.870 -12010.184 Lobster", "330852N 1201011W Lobster", "3308N 12010W Lobster", "12010.184W 3308.870N Lobster", "Reef lat 34.02.542 lon 118.33.912", "Lat: 34.02.542, Long: 118.33.912 Reef",
               "Latitude 34.02.5 Longitude 118.33.9", "Reef 34.02.542N 118.33.912W", "N34.02.542 W118.33.912 Reef", "lon 118.33.912 lat 34.02.542 Reef", "Reef lat 3402.542 lon 11833.912", "34.02.542 / 118.33.912 Reef", "Reef 34.02.542 North 118.33.912 West", "3308.870N;12010.184W;Lobster", "Kelp 33.5, 32,4033 / -118,5680", "Big O Lat: 32\u00b024'60.0\"N Long: 117\u00b01'32.5\"W"]
        after = {}
        for i, t in enumerate(ODD): after[t] = await pg.evaluate("t => { const r = sfcT.parseSpots(t); return [r.spots.map(x => [x.name, x.lat, x.lon]), r.bad.length]; }", f"Cave 33 17.4N 118 16.2W\n{t}\n33 20.0N 118 20.0W")
        wrong = {t: r for t, r in after.items() if r != [[["Cave", 33.29, -118.27], ["", 33.333333, -118.333333]], 1]}; check("D6_a_position_that_isnt_sure_is_counted_and_names_nothing", not wrong, wrong)
        two = await pg.evaluate("t => { const r = sfcT.parseSpots(t); return [r.spots.map(x => [x.name, x.lat, x.lon]), r.bad.length]; }", "Cave 33 17.4N 118 16.2W\nReef\nLat 34.02.542\nLon 118.33.912\n33 20.0N 118 20.0W"); check("D6_on_two_lines_too", [x[0] for x in two[0]] == ["Cave", ""] and two[1] == 2, two)
        got, said = await bring(pg, 'odd.txt', "Cave 32 17.4N 117 16.2W\n3308.870N 12010.184W Lobster\nReef lat 34.02.542 lon 118.33.912\n32 20.0N 117 20.0W\n".encode()); check("D6_the_message_counts_them", len(got) == 2 and "2 lines were left out" in said and not any('Lobster' in g[0] or 'Reef' in g[0] for g in got), [got, said])
        # and names with numbers in them stay names
        NAMES = ["Dec 11 2026 lobster", "Spot 3308", "Reef 12010", "43.50 fathoms", "Hole at 3308.8 ft", "Lat 33 line", "Trip 12.11.2026", "Buoy 46222 west", "Rock no. 2433", "Ledge 27.55 nm out", "Hoop net 34.5 lb bug", "N edge 120", "Kelp 2300-2345", "Reef 25.12.2026 north side", "Sand 33, 34 and 120", "Depth 27,30 fathoms"]
        kept = {t: await pg.evaluate("t => { const r = sfcT.parseSpots(t); return [r.spots.map(x => x.name), r.bad.length]; }", f"{t}\n33 20.0N 118 20.0W") for t in NAMES}; was = {t: r for t, r in kept.items() if r[1] or len(r[0]) != 1 or not r[0][0]}
        check("D6_a_name_with_numbers_is_still_a_name", not was, was)
        for head in ("Waypoint Name", "WPT_NAME", "Spot name", "name (short)"):
            n = len(await marks(pg)); got, said = await bring(pg, 'h.csv', table([(f"by {head}", f"{33.6 + n / 100:.2f}", "-118.50")], head=(head, "Latitude", "Longitude"))); check(f"D6_names_come_from_a_column_called_{head.replace(' ', '_')}", [g[0] for g in got] == [f"by {head}"], got)
        got, said = await bring(pg, 'h2.csv', table([("harbor x", "Right one", "33.80", "-118.60")], head=("Harbor name", "Name", "Latitude", "Longitude"))); check("D6_a_column_called_just_name_comes_first", [g[0] for g in got] == ["Right one"], got)
        await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.fill('#asText', "Cave 33 51.0N 118 16.2W\nFar one 36 48.0N 121 54.0W\nSpot five 33.20.4 118.16.2"); await pg.wait_for_timeout(300); await pg.evaluate("document.querySelector('#asAdd').click()"); await pg.wait_for_timeout(400)
        said = await pg.evaluate(SAY); check("D6_a_pasted_list_counts_what_it_left_out", "Added 1 spot" in said and "2 lines were left out" in said, said); check("D6_no_errors", not pg.errs, pg.errs); await ctx.close()

        for kind in ('gpx', 'csv', 'kml', 'json'):   # more than the app takes at once: said, with both numbers
            ctx, pg = await page(); n = 6000; at = [(f"n{i}", 33 + (i // 100) * .01, -118 - (i % 100) * .01) for i in range(n)]
            data = GPX(''.join(f'<wpt lat="{a:.4f}" lon="{o:.4f}"><name>{k}</name></wpt>' for k, a, o in at)) if kind == 'gpx' else table([(k, f"{a:.4f}", f"{o:.4f}") for k, a, o in at]) if kind == 'csv' \
                else KML([(k, f"{o:.4f},{a:.4f},0") for k, a, o in at]) if kind == 'kml' else GEO([pt(k, [round(o, 4), round(a, 4)]) for k, a, o in at])
            got, said = await bring(pg, f'big.{kind}', data); want = len(got); check(f"D6_{kind}_says_how_many_of_how_many", want == n or (want == 5000 and "5,000 of 6,000" in said), [want, said]); await ctx.close()

        # two files at once: what each one left out is said
        ctx, pg = await page(); await pg.evaluate("document.querySelector('#mineAdd').click()")
        async with pg.expect_file_chooser() as fc: await pg.evaluate("document.querySelector('#asFile').click()")
        await (await fc.value).set_files([{"name": n, "mimeType": "text/plain", "buffer": table([(n, a, "-118.27"), ("no", "oops", "-118.27")])} for n, a in (("one.csv", "33.29"), ("two.csv", "33.39"))]); await pg.wait_for_timeout(1200)
        said = await pg.evaluate(SAY); check("D6_two_files_at_once_both_say_what_they_left_out", len(await marks(pg)) == 2 and said.count("1 place was left out") == 2 and "one.csv" in said and "two.csv" in said, said); await ctx.close()

        # a spreadsheet's empty rows and a note with a line break aren't places
        ctx, pg = await page(); got, said = await bring(pg, 'n.csv', b'Name,Latitude,Longitude,Notes\nNL,33.29,-118.27,"line one\nline two"\nMarks,33\xc2\xb017\'24"N,118\xc2\xb018\'12"W,plain\n,,,\n,,,\n')
        check("D6_empty_rows_and_a_note_on_two_lines_arent_counted", [(g[0], round(g[1], 6), round(g[2], 6)) for g in got] == [("NL", 33.29, -118.27), ("Marks", 33.29, -118.303333)] and "left out" not in said, [got, said]); await ctx.close()

        # ---------- D4 ----------
        spot = lambda n, t, lat=33.29, **k: {"name": n, "lat": lat, "lon": -118.27, "type": "pin", "t": f"2026-12-0{t}T00:00:00.000Z", **k}
        file = json.dumps({"app": "socal-fish-charts", "v": 1, "marks": [spot("Halibut drift start", 1), spot("Wreck, snags", 2, type="wreck", note="stay off"), spot("Alone", 3, 33.31), spot("", 4)], "routes": [], "tracks": [], "log": []})
        async def back(pg): await pg.evaluate("async t => { await sfcT.imp.restore(t); }", file); await pg.wait_for_timeout(300); return [m[0] for m in await marks(pg)], await pg.evaluate(SAY)
        ctx, pg = await page(); got, said = await back(pg); check("D4_two_spots_at_one_position_both_come_back", got[:3] == ["Halibut drift start", "Wreck, snags", "Alone"] and "Restored 3 marks" in said, [got, said])
        got, said = await back(pg); check("D4_the_same_file_again_adds_nothing", len(got) == 3 and "Restored 0 marks" in said, [got, said]); await ctx.close()
        ctx, pg = await page(marks=[spot("My new name", 1)]); got, said = await back(pg); check("D4_a_spot_renamed_since_the_backup_isnt_doubled", got == ["My new name", "Wreck, snags", "Alone"], got); await ctx.close()

        # Share all: the link holds 300
        mk = [{"name": f"s{i}", "lat": round(33 + (i // 20) * .01, 4), "lon": round(-118 - (i % 20) * .01, 4), "type": "pin", "t": "2026-12-01T00:00:00.000Z"} for i in range(400)]
        for k, n in ((400, 300), (300, 300)):
            ctx, pg = await page(marks=mk[:k]); await pg.evaluate("window.__s = null; Object.defineProperty(navigator, 'share', { configurable: true, value: d => { window.__s = d; return Promise.resolve(); } })")
            await pg.evaluate("document.querySelector('#mineShare').click()"); await pg.wait_for_timeout(200); lab, one = await pg.evaluate("document.querySelector('#mineShare').textContent"), await pg.evaluate(SAY)
            await pg.evaluate("document.querySelector('#mineShare').click()"); await pg.wait_for_timeout(300); d = await pg.evaluate("window.__s") or {}
            raw = (d.get("url") or "#spots=").split("#spots=")[1]; sent = len(json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))["s"]) if raw else 0
            if k > n:
                check("D6_share_all_says_it_cant_send_every_spot", "300" in lab and "400" in one and "300" in one and "GPX" in one, [lab, one]); check("D6_the_message_says_how_many_it_carries", sent == 300 and "300 fishing spots" in d.get("text", '') and "400" not in d.get("text", ''), [sent, d.get("text")])
            else: check("D6_share_all_that_fits_says_all", "all 300 spots" in lab and "GPX" not in one and sent == 300, [lab, one, sent])
            await ctx.close()
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (': ' + ', '.join(fails) if fails else '')); sys.exit(1 if fails else 0)
asyncio.run(main())
