"""A chartplotter's position box, read from a photo of the screen (Dec 22, 2026)
Every photo here is drawn by this file, with made-up positions: a chart, a box with two coordinate lines, then a "camera" that
tilts, blurs, adds grain and saves a JPEG. The rule under test: every digit is right, or no pin is placed and the card says so.
- wide shot, close-up and tight crop; blue-gray, black and light boxes; with and without a border, a wide gap after N and W, a tilt,
  a third line for distance and bearing; N and W before or after the numbers
- too blurry, two readings that disagree, one wrong digit that every reading agrees on (a 1 read as a 7): no pin
- two positions in one photo: no pin, and it asks for a crop
- a photo cut off at an edge, a digit covered or partly covered, coordinates in another format: no pin
- a screenshot with one or two positions reads as it always did; closing the card or picking another photo stops the one before
- the messages sit in the Add spots card, clear of the top bar and the map buttons, and go away when typing starts
- the photo never leaves the page, and nothing is saved before Add

    python3 -m http.server 8796 -d web &   then   python3 tools/test_plotter_photo.py http://127.0.0.1:8796/
"""
import asyncio, base64, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
LIVE = "https://kylenelson-git.github.io/socal-fish-charts/"
LOCAL = "127.0.0.1" in BASE or "localhost" in BASE
HERE = pathlib.Path(__file__).resolve().parent.parent / "web" / "vendor" / "ocr"   # there after python3 pipeline/vendor_ocr.py; otherwise borrowed from the live site
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
SEED = f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1'); }}"

# o: view 'close' | 'wide' | 'crop'; h = digit height in the photo, about; boxes = [[lat, lon, x, y], …] on a 1280 x 800 screen;
# line = both on one line; hide = a patch of the box painted over [left, top, right, bottom]; cut = pixels missing at the [right, bottom] of the photo
PHOTO = r"""async o => {
  let s = (o.seed || 1) * 2654435761 >>> 0; const rnd = () => { s = (s + 0x6D2B79F5) >>> 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const mk = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }, S = 2, scr = mk(1280 * S, 800 * S), x = scr.getContext('2d'); x.scale(S, S);
  x.fillStyle = '#9fc6e6'; x.fillRect(0, 0, 1280, 800);
  for (let i = 0; i < 9; i++) { x.fillStyle = ['#b9d8ee', '#8db9dd', '#dfeaf2', '#e8d9a0'][i % 4]; x.beginPath(); x.ellipse(rnd() * 1280, rnd() * 800, 90 + rnd() * 200, 40 + rnd() * 130, rnd() * 3, 0, 7); x.fill(); }
  x.strokeStyle = '#4b6f92'; for (let i = 0; i < 14; i++) { x.beginPath(); x.ellipse(rnd() * 1280, rnd() * 800, 90 + rnd() * 260, 40 + rnd() * 190, rnd() * 3, 0, 7); x.stroke(); }
  x.fillStyle = '#23384d'; x.font = '15px sans-serif'; for (let i = 0; i < 60; i++) x.fillText(String(30 + Math.floor(rnd() * 900)), rnd() * 1260, 20 + rnd() * 770);
  x.fillStyle = '#1d2630'; x.fillRect(0, 0, 1280, 46); x.fillStyle = '#e9eef2'; x.font = 'bold 22px sans-serif'; x.fillText('Chart', 24, 31); x.fillText('62.4 ft', 560, 31); x.fillText('4:41 PM', 1160, 31);
  const fs = 26, bw = o.line ? 420 : 270, bh = o.line ? 48 : o.third === false ? 82 : 116, pad = 14, boxes = o.boxes || [[o.lat, o.lon, 420, 330]];
  for (const [lat, lon, bx, by] of boxes) {
    x.fillStyle = o.box || '#5d7388'; x.fillRect(bx, by, bw, bh); if (o.border !== false) { x.strokeStyle = '#e6edf2'; x.lineWidth = 2.5; x.strokeRect(bx, by, bw, bh); }
    x.fillStyle = o.ink || '#fff'; x.font = `${o.bold === false ? '' : 'bold '}${fs}px ${o.font || 'Arial, "Liberation Sans"'}`;
    const put = (t, y) => { const L = t[0], n = t.slice(1).trim(); x.textAlign = 'left'; if (o.suffix) return x.fillText(n + ' ' + L, bx + pad, y); x.fillText(L, bx + pad, y);
      if (o.gap === false) x.fillText(n, bx + pad + x.measureText(L + ' ').width, y); else { x.textAlign = 'right'; x.fillText(n, bx + bw - pad, y); } };
    if (o.line) x.fillText(`${lat}  ${lon}`, bx + pad, by + 34); else { put(lat, by + 34); put(lon, by + 68); } if (o.hide) { x.fillStyle = o.box || '#5d7388'; x.fillRect(bx + o.hide[0], by + o.hide[1], o.hide[2] - o.hide[0], o.hide[3] - o.hide[1]); x.fillStyle = o.ink || '#fff'; }
    if (o.third !== false && !o.line) { x.textAlign = 'left'; x.fillText('4.71nm', bx + pad, by + 102); x.textAlign = 'right'; x.fillText('218°M', bx + bw - pad, by + 102); } x.textAlign = 'left'; }
  const [, , bx, by] = boxes[0], v = o.view || 'close', k = (o.h || { wide: 20, crop: 34, close: 60 }[v]) / (fs * .72), W = v === 'wide' ? 2016 : v === 'close' ? 1512 : Math.round((bw + 24) * k), H = v === 'wide' ? 1512 : v === 'close' ? 1134 : Math.round((bh + 20) * k);
  const c = mk(W, H), y = c.getContext('2d'); y.fillStyle = '#17191c'; y.fillRect(0, 0, W, H);
  y.filter = `blur(${o.blur ?? 1}px)`; y.imageSmoothingQuality = 'high'; y.translate(W / 2, H / 2); y.rotate((o.tilt ?? 1.5) * Math.PI / 180); y.scale(k / S, k / S); y.translate(-(bx + bw / 2) * S, -(by + bh / 2) * S); y.drawImage(scr, 0, 0); y.setTransform(1, 0, 0, 1, 0, 0); y.filter = 'none';
  const g = y.createLinearGradient(0, 0, W, H); g.addColorStop(0, 'rgba(255,255,255,.12)'); g.addColorStop(1, 'rgba(0,0,0,.12)'); y.fillStyle = g; y.fillRect(0, 0, W, H);
  const im = y.getImageData(0, 0, W, H), d = im.data, N = o.noise ?? 6; for (let i = 0, p = 0; i < d.length; i += 4, p++) { const n = (rnd() + rnd() - 1) * N * 1.6 + 4 * Math.sin((p % W) * 1.9) * Math.sin(Math.floor(p / W) * 1.7); d[i] += n; d[i + 1] += n; d[i + 2] += n; } y.putImageData(im, 0, 0);
  const [cr, cb] = o.cut || [0, 0], e = mk(W - cr, H - cb); e.getContext('2d').drawImage(c, 0, 0); return e.toDataURL('image/jpeg', o.q || .85).split(',')[1]; }"""
def pos(lat, lon): n = lambda t: [float(v) for v in t[1:].strip().rstrip("'").split("°")]; a, b = n(lat), n(lon); return (round(a[0] + a[1] / 60, 6), -round(b[0] + b[1] / 60, 6))
A, B = ("N 32°45.123'", "W 117°22.451'"), ("N 33°08.967'", "W 118°30.284'")
READS = {   # name: (position, how the photo is made)
    "close_up_blue_gray_border_gap": (A, dict(view="close")),
    "wide_shot_blue_gray_border_gap": (A, dict(view="wide", h=19, tilt=-2)),
    "tight_crop_blue_gray_border_gap": (A, dict(view="crop")),
    "close_up_no_gap_no_border_two_lines": (B, dict(view="close", gap=False, border=False, third=False, tilt=3.5)),
    "wide_shot_black_box": (B, dict(view="wide", h=18, box="#111217", tilt=3)),
    "tight_crop_light_box_dark_type": (B, dict(view="crop", box="#e8ecef", ink="#111418", bold=False)),
    "close_up_letters_after": (B, dict(view="close", suffix=True, tilt=-3)),
    "one_line_bar": (A, dict(view="close", line=True, h=44)),
    "wide_bold_type": (B, dict(view="crop", h=44, gap=False, tilt=2.5, font='Verdana, "DejaVu Sans"')),
    "wide_shot_light_border_grainy": (B, dict(view="wide", h=22, noise=11, q=.65, box="#6d8296")),
}

async def page(b, twist=""):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    await fresh_data(ctx); await ctx.add_init_script(SEED); sent = []
    if twist:   # what the text reader answers is changed on its way back: window.Tesseract is watched for and its worker wrapped
        await ctx.add_init_script("""(() => { let T; Object.defineProperty(window, 'Tesseract', { configurable: true, get: () => T, set: v => { T = { ...v, createWorker: async (...a) => { const w = await v.createWorker(...a), rec = w.recognize; let n = 0;
          const f = %s; w.recognize = async (...b) => { const r = await rec.apply(w, b); r.data = { ...r.data, blocks: null, text: f(r.data.text || '', ++n, !!(b[1] && b[1].tessedit_char_whitelist)) }; return r; }; return w; } }; } }); })()""" % twist)
    async def ocr(route):
        name = route.request.url.split("/vendor/ocr/")[1].split("?")[0]
        if (HERE / name).exists(): await route.fulfill(path=HERE / name, content_type="application/json" if name.endswith("json") else "text/javascript" if name.endswith("js") else "application/octet-stream")
        else: await route.fulfill(response=await route.fetch(url=LIVE + "vendor/ocr/" + name))
    if LOCAL: await ctx.route("**/vendor/ocr/**", ocr)
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("request", lambda r: sent.append((r.method, r.url[:120])) if r.method != "GET" or r.url.startswith("data:image") else None)
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1000)
    return ctx, pg, errs, sent
async def photo(pg, name, o): return {"name": name + ".jpg", "mimeType": "image/jpeg", "buffer": base64.b64decode(await pg.evaluate(PHOTO, o))}
async def read(pg, files):
    await pg.evaluate("document.querySelector('#toast').hidden = true; document.querySelector('#mineAdd').click()"); await pg.wait_for_timeout(200)
    async with pg.expect_file_chooser() as fc: await pg.click("#asShot")
    await (await fc.value).set_files(files); await pg.wait_for_timeout(150)
    await pg.wait_for_function("() => document.querySelector('#asBusy').hidden", timeout=90000); await pg.wait_for_timeout(300)
    return await look(pg)
async def look(pg):
    return await pg.evaluate("""() => { const q = s => document.querySelector(s), shown = e => !!e && !e.hidden && e.getClientRects().length > 0, box = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }, miss = q('#asMiss'), pic = q('#asPhoto'), card = box(q('#addSpots'));
      return { spots: sfcT.parseSpots(q('#asText').value).spots.map(x => [x.lat, x.lon]), pins: document.querySelectorAll('.aspin').length, doubt: document.querySelectorAll('#asList .doubt').length, check: !q('#asCheck').hidden,
        miss: shown(miss) ? miss.textContent : '', inCard: shown(miss) && box(miss)[1] >= card[1] && box(miss)[3] <= card[3], pic: shown(pic) ? box(pic) : null, text: box(q('#asText')), toast: q('#toast').hidden ? '' : q('#toast').textContent,
        saved: JSON.parse(localStorage.getItem('sfc.marks') || '[]').length }; }""")
near = lambda got, want: len(got) == 1 and abs(got[0][0] - want[0]) < 2e-6 and abs(got[0][1] - want[1]) < 2e-6
nopin = lambda r: not r["spots"] and not r["pins"] and not r["toast"] and r["inCard"]

async def reads(b, names):
    ctx, pg, errs, sent = await page(b)
    for n in names:
        (lat, lon), o = READS[n]; r = await read(pg, [await photo(pg, n, {"lat": lat, "lon": lon, **o})])
        check(n, near(r["spots"], pos(lat, lon)) and r["pins"] == 1 and r["doubt"] == 1 and r["check"] and not r["miss"] and r["saved"] == 0, r)
    check("photos_never_leave_the_page_" + names[0][:5], not sent, sent[:3]); check("no_errors_" + names[0][:5], not errs, errs[:3]); await ctx.close()

async def refusals(b):
    ctx, pg, errs, sent = await page(b)
    r = await read(pg, [await photo(pg, "blurry", {"lat": A[0], "lon": A[1], "view": "crop", "h": 22, "blur": 3.4})])
    check("too_blurry_no_pin_and_says_so", nopin(r), r)
    r = await read(pg, [await photo(pg, "two", {"boxes": [[*A, 420, 330], [*B, 420, 500]], "view": "wide", "h": 24})])
    check("two_positions_asks_for_a_crop", nopin(r) and "more than one position" in r["miss"], r)
    r = await read(pg, [await photo(pg, "two2", {"boxes": [[*A, 420, 330], [*B, 420, 460]], "view": "close", "h": 40, "tilt": 0})])
    check("two_clear_positions_ask_for_a_crop_too", nopin(r) and "more than one position" in r["miss"], r)
    crop = {"lat": A[0], "lon": A[1], "view": "crop", "h": 44, "tilt": .5}
    for n, o in {"cut_off_through_the_last_digit": {**crop, "cut": [92, 0]}, "cut_off_after_two_decimals": {**crop, "cut": [111, 0]}, "cut_off_through_the_second_line": {**crop, "cut": [0, 60], "third": False, "h": 40},
                 "one_digit_covered": {**crop, "hide": [226, 46, 236, 71]}, "four_decimals_one_covered_in_both_lines": {**crop, "lat": "N 32°37.1674'", "lon": "W 118°01.0365'", "hide": [192, 8, 206, 76]}, "a_4_covered_down_to_its_stem": {**crop, "lat": "N 33°48.925'", "font": 'Verdana, "DejaVu Sans"', "hide": [138, 14, 153, 36]},
                 "cut_off_right_after_the_last_digit": {**crop, "lat": A[0][:-1], "lon": A[1][:-1], "cut": [62, 0]}, "dark_squeezed_photo_last_digit_covered": {**crop, "box": "#07080a", "border": False, "third": False, "noise": 0, "q": .4, "hide": [235, 44, 256, 76]},
                 "part_of_an_8_covered": {**crop, "lat": "N 33°08.284'", "hide": [219, 23, 226, 35]},
                 "two_decimals": {**crop, "lat": "N 32°45.12'", "lon": "W 117°22.45'"}, "degrees_minutes_seconds": {**crop, "lat": "N 32°45'12.3\"", "lon": "W 117°22'45.1\""}, "decimal_degrees": {**crop, "lat": "N 32.75205°", "lon": "W 117.37418°"}}.items():
        r = await read(pg, [await photo(pg, n, o)]); check(n + "_is_refused", nopin(r) and bool(r["miss"]), r)
    # a list photographed: only the ones that hold up digit by digit, and it says that some are missing
    L4 = [[*A, 420, 330], [*B, 420, 400], ["N 32°51.900'", "W 117°16.250'", 420, 470], ["N 33°02.76'", "W 117°58.31'", 420, 540]]
    r = await read(pg, [await photo(pg, "four", {"boxes": L4, "view": "wide", "h": 36, "tilt": .5, "line": True, "border": False, "box": "#f2f4f6", "ink": "#111"})]); want = [pos(*q[:2]) for q in L4[:3]]
    check("a_photo_of_a_list_keeps_only_what_is_sure", len(r["spots"]) == 3 and all(any(near([s], w) for w in want) for s in r["spots"]) and r["doubt"] == 3 and "some were left out" in r["miss"], r)
    check("each_of_them_shows_its_own_piece_of_the_photo", await pg.evaluate("(() => { const c = [...document.querySelectorAll('#asList li[data-i]')].map(li => li.querySelector('.asstrip canvas')); return c.length === 3 && c.every(Boolean) && new Set(c.map(x => x.toDataURL())).size === 3; })()"))
    f4 = await photo(pg, "four2", {"boxes": L4, "view": "wide", "h": 36, "tilt": .5, "line": True, "border": False, "box": "#f2f4f6", "ink": "#111"}); r = await read(pg, [f4, await photo(pg, "chart3", {"boxes": [["Bait", "Kelp", 420, 330]], "third": False})])
    check("a_list_and_a_failed_photo_say_both", len(r["spots"]) == 3 and "1 of 2" in r["miss"] and "some were left out" in r["miss"], r)
    # a very smooth photo saved as a PNG is still a photo
    j = await photo(pg, "smooth", {**crop, "lat": "N 32°37.1674'", "lon": "W 118°01.0365'", "hide": [192, 8, 206, 76], "noise": 0})
    png = await pg.evaluate("async b => { const i = new Image(); i.src = 'data:image/jpeg;base64,' + b; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height; c.getContext('2d').drawImage(i, 0, 0); return c.toDataURL('image/png').split(',')[1]; }", base64.b64encode(j["buffer"]).decode())
    r = await read(pg, [{"name": "smooth.png", "mimeType": "image/png", "buffer": base64.b64decode(png)}]); check("a_smooth_photo_saved_as_png_is_refused", nopin(r) and "not every digit" in r["miss"], r)
    r = await read(pg, [await photo(pg, "chart", {"boxes": [["Bait", "Kelp", 420, 330]], "third": False})])
    check("no_position_says_how_to_get_one", nopin(r) and "No position found" in r["miss"] and "32 45.123 N 117 22.456 W" in r["miss"] and not r["pic"], r)
    await pg.fill("#asText", "N 32 45.123 W 117 22.451"); t = await look(pg)
    check("typing_clears_the_message", t["miss"] == "" and near(t["spots"], pos(*A)), t)
    # one good photo and one with nothing in it: the good one is read, and the other isn't passed over in silence
    r = await read(pg, [await photo(pg, "good", {"lat": A[0], "lon": A[1]}), await photo(pg, "chart2", {"boxes": [["Bait", "Kelp", 420, 330]], "third": False})])
    check("one_of_two_read_says_so", near(r["spots"], pos(*A)) and "1 of 2" in r["miss"], r)
    check("refusals_no_errors", not errs and not sent, (errs[:3], sent[:3])); await ctx.close()

async def misreads(b):
    # every reading agrees on one wrong digit (the last 1 of the longitude comes back as a 7): only the shape of the digit can tell
    ctx, pg, errs, _ = await page(b, "t => t.replace(/22\\.?451/g, m => m.replace('1', '7'))")
    r = await read(pg, [await photo(pg, "agreed", {"lat": A[0], "lon": A[1]})])
    check("a_1_read_as_a_7_every_time_is_refused", nopin(r) and "not every digit" in r["miss"], r)
    check("the_enlarged_box_shows_above_the_typing_box", bool(r["pic"]) and r["pic"][3] <= r["text"][1] + 1 and r["pic"][2] - r["pic"][0] > 200, (r["pic"], r["text"]))
    await pg.screenshot(path="/tmp/plotter_refused.png")
    await pg.fill("#asText", "N 32 45.123 W 117 22.451"); await pg.wait_for_timeout(300); t = await look(pg)
    check("the_enlarged_box_stays_while_typing", bool(t["pic"]) and t["pic"][3] <= t["text"][1] + 1 and not t["miss"] and near(t["spots"], pos(*A)), t)
    await pg.screenshot(path="/tmp/plotter_typed.png")
    await pg.evaluate("document.querySelector('#asClose').click()"); left = await pg.evaluate("[document.querySelector('#asPhoto').childElementCount, document.querySelector('#asMiss').textContent]")
    check("closing_the_card_drops_the_photo", left == [0, ""], left)
    check("misread_no_errors", not errs, errs[:3]); await ctx.close()
    # one reading out of several disagrees
    ctx, pg, errs, _ = await page(b, "(t, n, small) => small && n === 5 ? t.replace(/45\\.123/, '45.128') : t")
    r = await read(pg, [await photo(pg, "split", {"lat": A[0], "lon": A[1]})])
    check("two_readings_that_disagree_are_refused", nopin(r) and "not every digit" in r["miss"], r); await ctx.close()
    # the whole-picture reading finds a position by itself, one digit off: the closer look wins or nothing does
    ctx, pg, errs, _ = await page(b, f"(t, n, small) => small ? t : \"{A[0]} {A[1].replace('451', '457')}\"")
    r = await read(pg, [await photo(pg, "first", {"lat": A[0], "lon": A[1]})])
    check("the_first_reading_is_never_trusted_alone", nopin(r), r); await ctx.close()

async def lists(b):   # screenshots: one exact color behind the type
    ctx, pg, errs, _ = await page(b)
    LIST = """([rows, bg]) => { const c = document.createElement('canvas'); c.width = 1179; c.height = 1400; const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, 1179, 1400);
      if (bg === 'shade') { const g = x.createLinearGradient(0, 0, 0, 1400); g.addColorStop(0, '#cfe3f3'); g.addColorStop(1, '#ffffff'); x.fillStyle = g; x.fillRect(0, 0, 1179, 1400); }
      if (/satellite/.test(bg)) { const m = x.createImageData(1179, 500); let s = 9; for (let i = 0; i < m.data.length; i++) { s = (s * 1103515245 + 12345) & 0x7fffffff; m.data[i] = i % 4 === 3 ? 255 : 60 + s / 0x7fffffff * 60; } x.putImageData(m, 0, 900); }
      x.fillStyle = '#111'; x.font = '600 52px sans-serif'; x.fillText('Markers', 60, 150);
      rows.forEach((r, i) => { x.fillStyle = '#111'; x.font = '600 46px sans-serif'; x.fillText(r[0], 150, 290 + i * 240); x.fillStyle = '#555'; x.font = '40px sans-serif'; r.slice(1).forEach((t, j) => x.fillText(t, 150, 352 + i * 240 + j * 56)); }); return c.toDataURL(bg === 'satellite jpeg' ? 'image/jpeg' : 'image/png', .8).split(',')[1]; }"""
    one, two = ["Box Canyon", "32°45.123'N 117°22.456'W"], ["Kelp edge", "32°51.900'N 117°16.250'W"]; PA, PK = (32.75205, -117.374267), (32.865, -117.270833)
    for n, rows, want, *bg in [("two_spots_under_a_satellite_map", [one, two], [PA, PK], "satellite"), ("one_spot_in_degrees_under_a_satellite_map", [["Box Canyon", "32.75205, -117.374267"]], [PA], "satellite"), ("a_squeezed_screenshot_under_a_satellite_map", [["Box Canyon", "32.75205, -117.374267"], ["Kelp edge", "32.86500, -117.270833"]], [PA, PK], "satellite jpeg"), ("one_spot_with_a_title_the_reader_misses", [["S1", "32°45.123'N 117°22.456'W"]], [PA]), ("two_spots_on_a_shaded_background", [one, two], [PA, PK], "shade"),
                          ("one_spot_screenshot", [["Box Canyon", "32°45.123'N 117°22.456'W"]], [(32.75205, -117.374267)]), ("one_spot_screenshot_seconds", [["Box Canyon", "32°45'07.4\"N 117°22'27.4\"W"]], [(32.752056, -117.374278)]),
                          ("one_spot_screenshot_two_lines", [["Box Canyon", "32°45.123'N", "117°22.456'W"]], [(32.75205, -117.374267)]), ("two_spot_screenshot", [["Box Canyon", "32°45.123'N 117°22.456'W"], ["Kelp edge", "32°51.900'N 117°16.250'W"]], [(32.75205, -117.374267), (32.865, -117.270833)])]:
        r = await read(pg, [{"name": n + (".jpg" if "jpeg" in str(bg) else ".png"), "mimeType": "image/jpeg" if "jpeg" in str(bg) else "image/png", "buffer": base64.b64decode(await pg.evaluate(LIST, [rows, (bg or [''])[0]]))}])
        check(n, len(r["spots"]) == len(want) and all(abs(g[0] - w[0]) < 2e-6 and abs(g[1] - w[1]) < 2e-6 for g, w in zip(r["spots"], want)) and not r["miss"], r)
    check("lists_no_errors", not errs, errs[:3]); await ctx.close()

async def midway(b):   # the card closed, or another photo picked, while one is being read
    ctx, pg, errs, _ = await page(b); good, bad = await photo(pg, "good", {"lat": A[0], "lon": A[1]}), await photo(pg, "bad", {"lat": B[0], "lon": B[1], "view": "crop", "h": 40, "hide": [226, 46, 236, 71]})
    await read(pg, [good])   # the reader is loaded now
    async def start(f, wait=250):
        async with pg.expect_file_chooser() as fc: await pg.click("#asShot")
        await (await fc.value).set_files([f]); await pg.wait_for_timeout(wait)
    await pg.evaluate("document.querySelector('#mineAdd').click()"); await start(bad); await pg.evaluate("document.querySelector('#asClose').click()"); await pg.wait_for_timeout(6000)
    left = await pg.evaluate("[document.querySelector('#asPhoto').childElementCount, document.querySelector('#asMiss').textContent, document.querySelector('#asText').value, document.querySelectorAll('.aspin').length]"); check("closed_midway_leaves_nothing", left == [0, "", "", 0], left)
    await pg.evaluate("document.querySelector('#mineAdd').click()"); await start(good); await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.wait_for_timeout(6000); r = await look(pg)
    check("reopened_midway_starts_clean", not r["spots"] and not r["pins"] and not r["miss"] and not r["pic"], r)
    await start(bad); await start(good); await pg.wait_for_function("() => document.querySelector('#asBusy').hidden", timeout=60000); await pg.wait_for_timeout(5000); r = await look(pg)
    check("a_second_photo_replaces_the_first", near(r["spots"], pos(*A)) and not r["miss"] and not r["pic"], r); 
    async def files(fs, wait):
        await pg.evaluate("document.querySelector('#mineAdd').click()")
        async with pg.expect_file_chooser() as fc: await pg.click("#asFile")
        await (await fc.value).set_files(fs); await pg.wait_for_timeout(wait)
    await files([bad, good], 400); await pg.wait_for_function("() => document.querySelector('#asBusy').hidden", timeout=60000); await pg.wait_for_timeout(1500); r = await look(pg)
    check("two_pictures_by_the_file_button_say_one_failed", near(r["spots"], pos(*A)) and "1 of 2" in r["miss"], r)
    await pg.evaluate("document.querySelector('#asClose').click()"); await files([good, good], 400); await pg.evaluate("document.querySelector('#asClose').click()"); await pg.wait_for_timeout(7000)
    left = await pg.evaluate("[document.querySelector('#addSpots').hidden, document.querySelector('#asText').value]"); check("closed_during_two_pictures_stays_closed", left == [True, ""], left)
    check("midway_no_errors", not errs, errs[:3]); await ctx.close()

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); names = list(READS)
        await asyncio.gather(reads(b, names[:5]), reads(b, names[5:]), lists(b)); await asyncio.gather(refusals(b), misreads(b), midway(b)); await b.close()

asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
