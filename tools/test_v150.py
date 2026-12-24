"""v0.15: spots in and out
Reading text that isn't one tidy line per spot (the parser alone, no pictures):
- the name on the line above the numbers; latitude and longitude on separate lines; degrees-minutes-seconds; decimal degrees
- what a text reader gets wrong inside numbers: a letter O for a zero, a comma for the decimal point, odd degree marks
- an icon read as the same stray letters in front of every name is dropped; menu words ("Markers", "Edit") never become names
Screenshots, read on the phone (the text reader's files come from the live site, where the build puts them):
- a light marker list, a dark one, and a plotter-style waypoint table: every spot comes back with the right name and position
  to the last digit, the pictures never leave the page (no request carries them), the found spots are listed and pinned on the
  map before anything is saved, and Add saves them
- a picture with no positions says so; with the reader missing, the card explains the copy-and-paste way instead
Files other apps make:
- KMZ (zipped KML, packed and stored), Google Maps saved places (Takeout's JSON), a spreadsheet CSV with named columns
Out:
- CSV for a spreadsheet next to GPX and KML, and the steps for Navionics and plotters

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v150.py http://127.0.0.1:8796/
"""
import asyncio, base64, io, json, sys, pathlib, zipfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
LIVE = "https://kylenelson-git.github.io/socal-fish-charts/"
LOCAL = "127.0.0.1" in BASE or "localhost" in BASE
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
SEED = f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }}"
SPOTS = [("Box Canyon", 32, 45.123, 117, 22.456), ("Kelp edge S", 32, 51.900, 117, 16.250), ("9 Mile Bank", 32, 35.000, 117, 25.500), ("The 182", 32, 39.780, 117, 58.110), ("Yellowtail rock", 33, 26.417, 117, 44.093), ("Barn kelp", 33, 17.650, 117, 30.240), ("Lobster hole", 32, 40.008, 117, 15.901)]
dd = lambda d, m: round(d + m / 60, 6)
WANT = [(n, dd(a, b), -dd(c, d)) for n, a, b, c, d in SPOTS]
def same(got, want, names=True):   # every wanted spot found within about 2 m, in order, with its name
    if len(got) != len(want): return False
    return all(abs(g["lat"] - w[1]) < 2e-5 and abs(g["lon"] - w[2]) < 2e-5 and (not names or g["name"] == w[0]) for g, w in zip(got, want))

# a picture of a list, drawn in the page: style 'light' and 'dark' = an app's marker list (icon, name, position under it);
# 'plotter' = a chartplotter's waypoint table (name, then latitude and longitude in columns, degrees minutes seconds)
DRAW = """([style, rows]) => { const dark = style !== 'light', c = document.createElement('canvas'); c.width = 1179; c.height = 330 + rows.length * (style === 'plotter' ? 120 : 200); const x = c.getContext('2d');
  x.fillStyle = style === 'light' ? '#ffffff' : style === 'dark' ? '#0b1420' : '#101010'; x.fillRect(0, 0, c.width, c.height);
  const ink = dark ? '#ffffff' : '#111111', soft = style === 'light' ? '#555555' : style === 'dark' ? '#9fb3c8' : '#e8e8e8';
  x.fillStyle = soft; x.font = '36px sans-serif'; x.fillText('9:41', 60, 60); x.fillText('87%', 1040, 60);
  x.fillStyle = ink; x.font = '600 52px sans-serif'; x.fillText(style === 'plotter' ? 'Waypoints' : 'Markers', 60, 150); x.fillStyle = '#3b82f6'; x.font = '40px sans-serif'; x.fillText('Edit', 1040, 150);
  if (style === 'plotter') { x.fillStyle = soft; x.font = '34px sans-serif'; x.fillText('Name', 60, 240); x.fillText('Position', 480, 240);
    rows.forEach((r, i) => { const y = 330 + i * 120; x.fillStyle = ink; x.font = '40px monospace'; x.fillText(r[0], 60, y); x.fillText(r[1], 480, y); x.strokeStyle = '#333'; x.beginPath(); x.moveTo(40, y + 36); x.lineTo(1140, y + 36); x.stroke(); }); }
  else rows.forEach((r, i) => { const y = 270 + i * 200; x.fillStyle = ink; x.font = '600 46px sans-serif'; x.fillText(r[0], 150, y); x.fillStyle = soft; x.font = '40px sans-serif'; x.fillText(r[1], 150, y + 62);
    x.fillStyle = '#ff3d9a'; x.beginPath(); x.arc(85, y + 20, 26, 0, 7); x.fill(); x.strokeStyle = dark ? '#22364d' : '#dddddd'; x.beginPath(); x.moveTo(60, y + 110); x.lineTo(1120, y + 110); x.stroke(); });
  return c.toDataURL('image/png').split(',')[1]; }"""
dm = lambda a, b, h: f"{a}°{b:06.3f}′{h}"
def dms(a, b, h): s = round((b - int(b)) * 60, 1); return f"{a}°{int(b):02d}'{s:04.1f}" + '"' + h
ROWS_DM = [[n, f"{dm(a, b, 'N')} {dm(c, d, 'W')}"] for n, a, b, c, d in SPOTS]
ROWS_DMS = [[n, f"{dms(a, b, 'N')}  {dms(c, d, 'W')}"] for n, a, b, c, d in SPOTS]
WANT_DMS = [(n, round(a + int(b) / 60 + round((b - int(b)) * 60, 1) / 3600, 6), -round(c + int(d) / 60 + round((d - int(d)) * 60, 1) / 3600, 6)) for n, a, b, c, d in SPOTS]

KML = '<?xml version="1.0"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder><Placemark><name>Pt Loma kelp</name><description>calicos</description><Point><coordinates>-117.2601,32.6712,0</coordinates></Point></Placemark><Placemark><name>La Jolla canyon</name><Point><coordinates>-117.2805,32.8651,0</coordinates></Point></Placemark></Folder></Document></kml>'
def kmz(method):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", method) as z: z.writestr("files/icon.txt", "x" * 50); z.writestr("doc.kml", KML)
    return b.getvalue()
TAKEOUT = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-117.2343, 32.7341]}, "properties": {"Title": "Shelter Island ramp", "Google Maps URL": "http://maps.google.com/?cid=1", "Location": {"Address": "2210 Shelter Island Dr", "Business Name": "Shelter Island Launch Ramp", "Geo Coordinates": {"Latitude": "32.7341", "Longitude": "-117.2343"}}}},
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": {"Title": "Dana Point bait barge", "Location": {"Geo Coordinates": {"Latitude": "33.4592", "Longitude": "-117.6921"}}}},
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [2.2945, 48.8584]}, "properties": {"Title": "Eiffel Tower"}}]}
CSV = 'Name,Latitude,Longitude,Notes\r\n"Rockpile, the",32.4163,-117.2702,"yellows in spring"\r\nMiddle Grounds,32 25.900,117 15.700,\r\nParis,48.85,2.29,far away\r\n'

async def page(b, engine=True):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", accept_downloads=True)
    await fresh_data(ctx); await ctx.add_init_script(SEED); sent = []
    if LOCAL:   # the reader's files aren't in the repository: the build puts them on the live site, so they're borrowed from there
        async def ocr(route):
            if not engine: await route.fulfill(status=404, body="no"); return
            r = await route.fetch(url=LIVE + "vendor/ocr/" + route.request.url.split("/vendor/ocr/")[1]); await route.fulfill(response=r)
        await ctx.route("**/vendor/ocr/**", ocr)
    elif not engine: await ctx.route("**/vendor/ocr/**", lambda r: r.fulfill(status=404, body="no"))
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("request", lambda r: sent.append((r.method, r.url, len(r.post_data or ""))) if r.method != "GET" or "data:image" in r.url else None)
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
    return ctx, pg, errs, sent
async def shot_file(pg, style, rows, name):
    return {"name": name, "mimeType": "image/png", "buffer": base64.b64decode(await pg.evaluate(DRAW, [style, rows]))}
async def read(pg, files, wait=60000):
    await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.wait_for_timeout(300)
    async with pg.expect_file_chooser() as fc: await pg.click("#asShot")
    await (await fc.value).set_files(files)
    await pg.wait_for_function("() => document.querySelector('#asBusy').hidden && (!!document.querySelector('#asText').value.trim() || !document.querySelector('#asNoOcr').hidden || !document.querySelector('#asMiss').hidden || !document.querySelector('#toast').hidden)", timeout=wait); await pg.wait_for_timeout(500)
    return await pg.evaluate("({ spots: sfcT.parseSpots(document.querySelector('#asText').value).spots.map(x => ({ name: x.name, lat: x.lat, lon: x.lon })), list: [...document.querySelectorAll('#asList li[data-i]')].map(li => li.textContent), pins: document.querySelectorAll('.aspin').length, check: !document.querySelector('#asCheck').hidden, found: document.querySelector('#asFound').textContent, toast: document.querySelector('#toast').textContent, noOcr: !document.querySelector('#asNoOcr').hidden, miss: document.querySelector('#asMiss').hidden ? '' : document.querySelector('#asMiss').textContent, saved: sfcT.marks ? sfcT.marks.length : -1 })")

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx, pg, errs, sent = await page(b)
        P = lambda text: pg.evaluate("t => sfcT.parseSpots(t).spots.map(x => ({ name: x.name, lat: x.lat, lon: x.lon }))", text)
        # ----- the parser -----
        got = await P("\n".join(f"{n}\n{dm(a, b_, 'N')} {dm(c, d, 'W')}" for n, a, b_, c, d in SPOTS)); check("name_on_the_line_above", same(got, WANT), got[:2])
        got = await P("\n".join(f"{n}\n{dm(a, b_, 'N')}\n{dm(c, d, 'W')}" for n, a, b_, c, d in SPOTS)); check("lat_and_lon_on_separate_lines", same(got, WANT), got[:2])
        got = await P("\n".join(f"{n} {a}°{int(b_):02d}'{round((b_ - int(b_)) * 60, 1):04.1f}\"N {c}°{int(d):02d}'{round((d - int(d)) * 60, 1):04.1f}\"W" for n, a, b_, c, d in SPOTS)); check("degrees_minutes_seconds", same(got, WANT_DMS), got[:2])
        got = await P("Markers\nEdit\n" + "\n".join(f"PY {n}\n{a}º{b_:06.3f}’N {c}*{d:06.3f}`W".replace("0.", "O.", 1) for n, a, b_, c, d in SPOTS)); check("reader_slips_fixed_and_icon_letters_dropped", same(got, WANT), got[:3])
        got = await P("Box Canyon\n32°45,123'N 117°22,456'W\nKelp edge S\n32° 51. 900'N 117° 16. 250'W"); check("comma_for_the_decimal_point", same(got, WANT[:2]), got)
        got = await P("Box Canyon 32 45.123 N 117 22.456 W\nKelp edge S, 32.865000, -117.270833\n-117.425, 32.583333 9 Mile Bank"); check("old_one_line_formats_still_work", len(got) == 3 and got[0]["name"] == "Box Canyon" and abs(got[1]["lat"] - 32.865) < 1e-5 and abs(got[2]["lon"] + 117.425) < 1e-5 and got[2]["name"] == "9 Mile Bank", got)
        got = await P("Waypoints\nSearch\n32°45.123'N 117°22.456'W"); check("menu_words_arent_names", len(got) == 1 and got[0]["name"] == "", got)
        # ----- files other apps make -----
        g = await pg.evaluate("t => sfcT.parseGeo(t)", json.dumps(TAKEOUT)); check("google_saved_places", g and len(g) == 2 and g[0]["name"] == "Shelter Island ramp" and abs(g[0]["lat"] - 32.7341) < 1e-6 and g[1]["name"] == "Dana Point bait barge" and abs(g[1]["lon"] + 117.6921) < 1e-6, g)
        t = await pg.evaluate("t => sfcT.parseTable(t)", CSV); check("spreadsheet_csv_with_columns", t and len(t) == 2 and t[0]["name"] == "Rockpile, the" and t[0].get("note") == "yellows in spring" and abs(t[1]["lat"] - (32 + 25.9 / 60)) < 1e-5 and abs(t[1]["lon"] + (117 + 15.7 / 60)) < 1e-5, t)
        check("plain_list_isnt_a_table", await pg.evaluate("sfcT.parseTable('Box Canyon 32 45.123 N 117 22.456 W\\nKelp 32.75, -117.37')") is None, "")
        for label, method in (("packed", zipfile.ZIP_DEFLATED), ("stored", zipfile.ZIP_STORED)):
            k = await pg.evaluate("async b64 => { const s = atob(b64), u = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i); return sfcT.unzipKml(u.buffer); }", base64.b64encode(kmz(method)).decode())
            check(f"kmz_{label}", k == KML, (k or "")[:80])
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
        await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.wait_for_timeout(300)
        async with pg.expect_file_chooser() as fc: await pg.click("#asFile")
        await (await fc.value).set_files([{"name": "my places.kmz", "mimeType": "application/vnd.google-earth.kmz", "buffer": kmz(zipfile.ZIP_DEFLATED)}, {"name": "Saved Places.json", "mimeType": "application/json", "buffer": json.dumps(TAKEOUT).encode()}, {"name": "spots.csv", "mimeType": "text/csv", "buffer": CSV.encode()}])
        await pg.wait_for_timeout(2500)
        names = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').map(m => m.name)")
        check("files_import", sorted(names) == sorted(["Pt Loma kelp", "La Jolla canyon", "Shelter Island ramp", "Dana Point bait barge", "Rockpile, the", "Middle Grounds"]), names)
        # ----- out: CSV, and the steps -----
        await pg.evaluate("document.querySelector('#gpxBtn').click()"); await pg.wait_for_timeout(300)
        how = await pg.evaluate("({ btn: document.querySelector('#gpxBtn').textContent, csv: !document.querySelector('#plotCsv').disabled, steps: document.querySelector('#plotBox .plothow').textContent })")
        check("send_menu", "Send my spots to" in how["btn"] and how["csv"] and all(w in how["steps"] for w in ("Navionics", "ActiveCaptain", "Merge from Card", "Google Earth", "spreadsheet")), how)
        async with pg.expect_download() as dl: await pg.evaluate("document.querySelector('#plotCsv').click()")
        d = await dl.value; csv = open(await d.path(), encoding="utf-8-sig").read().splitlines()
        check("csv_out", d.suggested_filename == "my-fishing-spots.csv" and csv[0] == "Name,Latitude,Longitude,Position,Type,Note,Saved" and len(csv) == 7 and any(l.startswith('"Rockpile, the",32.416300,-117.270200,') for l in csv) and any("yellows in spring" in l for l in csv), csv[:3])
        back = await pg.evaluate("t => sfcT.parseTable(t).length", "\n".join(csv)); check("its_csv_reads_back", back == 6, back)
        await pg.evaluate("localStorage.setItem('sfc.marks', '[]')"); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
        # ----- screenshots -----
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
        r = await read(pg, [await shot_file(pg, "light", ROWS_DM, "IMG_0001.PNG")])
        check("light_list_read", same(r["spots"], WANT) and not r["noOcr"], (r["spots"][:2], r["toast"], r["noOcr"]))
        check("no_strip_for_a_list_screenshot", await pg.evaluate("document.querySelectorAll('.asstrip').length") == 0)
        check("listed_and_pinned_before_saving", len(r["list"]) == 7 and r["pins"] == 7 and r["check"] and "Found 7 spots" in r["found"] and "Box Canyon" in r["list"][0] and r["saved"] in (0, -1) and await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').length") == 0, (r["list"][:2], r["pins"], r["check"], r["found"]))
        await pg.screenshot(path="/tmp/v150_shot_review.png")
        await pg.click("#asAdd"); await pg.wait_for_timeout(800)
        sv = await pg.evaluate("({ n: JSON.parse(localStorage.getItem('sfc.marks') || '[]').length, card: document.querySelector('#addSpots').hidden, pins: document.querySelectorAll('.aspin').length, toast: document.querySelector('#toast').textContent })")
        check("add_saves_them", sv["n"] == 7 and sv["card"] and sv["pins"] == 0 and "from your screenshot" in sv["toast"], sv)
        await pg.evaluate("localStorage.setItem('sfc.marks', '[]')"); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1000); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()")
        r = await read(pg, [await shot_file(pg, "dark", ROWS_DM[:4], "dark1.png"), await shot_file(pg, "dark", ROWS_DM[4:], "dark2.png")])
        check("two_dark_screenshots_read", same(r["spots"], WANT), (r["spots"], r["toast"]))
        await pg.evaluate("document.querySelector('#asClose').click()")
        r = await read(pg, [await shot_file(pg, "plotter", ROWS_DMS, "plotter.jpg")])
        check("plotter_table_read", same(r["spots"], WANT_DMS), (r["spots"][:3], r["toast"]))
        await pg.evaluate("document.querySelector('#asClose').click()")
        r = await read(pg, [await shot_file(pg, "light", [["Gone fishing", "see you Monday"], ["Bring", "sandwiches and ice"]], "note.png")])
        check("picture_without_positions_says_so", not r["spots"] and "No position found" in r["miss"], (r["miss"], r["toast"]))
        # Synthetic chart photo with small, stacked coordinates and unrelated chart labels.
        # Reuse a public waypoint from the test list. No photos or private positions in fixtures.
        await pg.evaluate("document.querySelector('#asClose').click()")
        jpeg = await pg.evaluate("""() => {
            const c = document.createElement('canvas'); c.width = 590; c.height = 1280;
            const x = c.getContext('2d');
            x.fillStyle = '#000'; x.fillRect(0, 0, 590, 1280);
            x.fillStyle = '#292a2a'; x.fillRect(0, 246, 590, 788);
            x.fillStyle = '#13e2ef'; x.fillRect(115, 246, 450, 583);
            x.font = 'bold 14px sans-serif'; x.fillStyle = '#fff'; x.lineWidth = 2;
            for (let n = 0; n < 5; n++) {
              x.beginPath(); x.ellipse(340+n*12, 580+n*13, 156, 36, .5, 0, Math.PI*2); x.stroke();
              x.fillText('025'+n, 160+n*56, 480+n*45);
            }
            x.translate(115, 754); x.rotate(-.012); x.fillStyle = '#111217'; x.fillRect(0, 0, 140, 76);
            x.fillStyle = '#fff'; x.font = 'bold 18px sans-serif'; x.textAlign = 'right';
            x.fillText("N 32°45.123'", 133, 22, 123); x.fillText("W117°22.456'", 133, 44, 127);
            x.font = 'bold 15px sans-serif'; x.fillText('2.5 nm     105 M', 130, 66, 120);
            return c.toDataURL('image/jpeg', .84).split(',')[1];
        }""")
        photo = {"name": "chart.jpg", "mimeType": "image/jpeg", "buffer": base64.b64decode(jpeg)}
        before = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').length")
        r = await read(pg, [photo])
        check("chart_photo_preview", same(r["spots"], WANT[:1], names=False) and r["pins"] == 1 and r["check"], r)
        check("chart_photo_does_not_save_automatically", await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]').length") == before)
        # the piece of the photo that was read shows right above its digits, on the phone only, and is gone when the card closes
        STRIP = """() => { const li = document.querySelector('#asList li[data-i="0"]'), s = li && li.querySelector('.asstrip'), c = s && s.querySelector('canvas'); if (!c) return null; const b = s.getBoundingClientRect(), t = li.querySelector('.aspos').getBoundingClientRect(), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let ink = 0; for (let k = 0; k < d.length; k += 4) if (d[k] < 90) ink++; return { h: b.height, above: b.bottom <= t.top + 1, near: t.top - b.bottom < 12, ink: ink / (c.width * c.height), box: !!li.querySelector('input'), stored: JSON.stringify(localStorage).includes('data:image') }; }"""
        st = await pg.evaluate(STRIP)
        check("photo_strip_above_the_digits", bool(st) and st["h"] >= 40 and st["above"] and st["near"] and .03 < st["ink"] < .5 and st["box"] and not st["stored"], st)
        if st:
            was = await pg.input_value("#asText"); await pg.fill("#asText", was[:-1] + "9"); st = await pg.evaluate(STRIP)
            check("photo_strip_stays_while_a_digit_is_fixed", bool(st) and await pg.is_visible("#asList .doubt") and await pg.is_visible("#asCheck"), st)
            await pg.fill("#asList .asname", "Made up"); st = await pg.evaluate(STRIP); check("naming_it_clears_neither_the_strip_nor_the_warning", bool(st) and await pg.is_visible("#asList .doubt small") and await pg.is_visible("#asCheck"), st); await pg.fill("#asList .asname", ""); await pg.fill("#asText", was)
            await pg.click("#asClose"); check("photo_strip_gone_with_the_card", await pg.evaluate("document.querySelectorAll('.asstrip').length") == 0)
            await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.fill("#asText", was); check("photo_strip_does_not_come_back", await pg.evaluate("document.querySelectorAll('.asstrip').length") == 0 and not await pg.is_visible("#asCheck"))
            await pg.fill("#asText", ""); r = await read(pg, [photo])
        if r["spots"]:
            await pg.click("#asAdd")
            saved = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")
            check("chart_photo_save", len(saved) == before + 1 and same(saved[-1:], WANT[:1], names=False), saved[-1:])
            await read(pg, [photo])
            await pg.click("#asAdd")
            check("chart_photo_duplicate", await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')") == saved)
        check("pictures_never_leave_the_phone", not [x for x in sent if x[0] != "GET"], sent[:3])
        check("no_errors", not errs, errs[:3]); await ctx.close()
        # the reader missing: the card says how to do it by copy and paste
        ctx, pg, errs, sent = await page(b, engine=False); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(300)
        r = await read(pg, [await shot_file(pg, "light", ROWS_DM[:2], "a.png")], wait=30000)
        check("no_reader_explains_another_way", r["noOcr"] and not r["spots"] and not errs, (r, errs[:2])); await ctx.close()
        await b.close()

asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
