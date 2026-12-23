"""Name each spot in the Add spots preview before anything is saved (Dec 22, 2026)
All names and positions here are made up. No text reader is needed: the lists are typed. (The strip from a photo is in test_v150.py.)
- a name box per spot, up to 80 characters: "182", "B2" and "7" are saved exactly, a name in the text is already in the box
- an empty box says the exact name it will get, and that name is never one already saved or another in the list
- typing a name never changes the position, the text or the map; fixing a digit, or lines added and removed, never loses or moves a name
- a spot already saved (or twice in the list) says so, has no box, and is left alone; with Hide my stuff on, its name isn't shown
- the box and Add show without scrolling on a phone, and stay above the keyboard; Done closes the keyboard and saves nothing
- pins clear of the card and the depth key; nothing saved before Add; names in no request; names gone when the card closes

    python3 -m http.server 8796 -d web &   then   python3 tools/test_spot_names.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:600]}"
    if not ok: fails.append(name)
STATE = {"mode": "gray", "cur": "off", "legMini": True, "port": 0, "places": False, "spots": False, "counts": False, "bait": False}
def mark(name, lat, lon): return {"name": name, "lat": lat, "lon": lon, "type": "pin", "t": "2026-12-01T00:00:00Z"}
A, B, C = "N 32°45.123 W 117°22.456", "N 32°51.900 W 117°24.250", "N 32°39.780 W 117°28.110"
PA, PB, PC = (32.75205, -117.374267), (32.865, -117.404167), (32.663, -117.4685)
# a stand-in for the phone's keyboard: the visible part of the page gets shorter, the page itself doesn't (how iPhones do it)
KB = """(() => { const h = {}, v = { height: 0, offsetTop: 0, offsetLeft: 0, scale: 1, get width() { return innerWidth; }, addEventListener: (k, f) => (h[k] = h[k] || []).push(f), removeEventListener() {} };
  let up = 0; Object.defineProperty(v, 'height', { get: () => innerHeight - up }); Object.defineProperty(window, 'visualViewport', { configurable: true, get: () => v }); window.__kb = n => { up = n; for (const f of h.resize || []) f(); }; })()"""
errs, sent = [], []
async def page(b, marks=(), size=(390, 844), hide=False):
    ctx = await b.new_context(service_workers="block", viewport={"width": size[0], "height": size[1]}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    st = dict(STATE, hide=hide); seed = {"sfc.state": json.dumps(st), "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.test": "1", "sfc.marks": json.dumps(list(marks))}
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
    await ctx.add_init_script(KB); await fresh_data(ctx)
    pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("request", lambda r: sent.append((r.method, r.url, r.post_data or "")))
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(800)
    return ctx, pg
async def lay(pg, *lines):
    await pg.evaluate("document.querySelector('#toast').hidden = true; document.querySelector('#mineAdd').click()"); await pg.fill("#asText", "\n".join(lines)); await pg.wait_for_timeout(150)
box = lambda i: f"#asList li[data-i='{i}'] input"
async def rows(pg): return await pg.evaluate("[...document.querySelectorAll('#asList li[data-i]')].map(li => { const i = li.querySelector('input'); return { box: i ? i.value : null, hint: i ? i.placeholder : '', text: li.textContent }; })")
async def saved(pg): return await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")
async def view(pg): return await pg.evaluate("[sfcT.map.getCenter().lat, sfcT.map.getCenter().lng, sfcT.map.getZoom()]")
at = lambda m, p: abs(m["lat"] - p[0]) < 1.5e-6 and abs(m["lon"] - p[1]) < 1.5e-6

async def names(b):
    ctx, pg = await page(b); await lay(pg, A, B, "Kelp edge " + C); r = await rows(pg)
    check("each_spot_has_a_name_box", len(r) == 3 and all(x["box"] is not None for x in r), r)
    check("a_name_in_the_text_is_in_the_box", r[2]["box"] == "Kelp edge" and r[0]["box"] == "" == r[1]["box"], r)
    check("an_empty_box_says_the_name_it_will_get", r[0]["hint"] == "Name it (or keep Spot 1)" and r[1]["hint"] == "Name it (or keep Spot 2)", r)
    check("eighty_characters", await pg.get_attribute(box(0), "maxlength") == "80")
    was, txt = await view(pg), await pg.input_value("#asText"); await pg.tap(box(0)); await pg.keyboard.type("182"); await pg.fill(box(1), "  B2 "); await pg.wait_for_timeout(200)
    check("naming_leaves_the_map_and_the_text_alone", await view(pg) == was and await pg.input_value("#asText") == txt, (was, await view(pg)))
    check("nothing_saved_before_add", await saved(pg) == [])
    await pg.tap("#asList li[data-i='2'] .aspos"); await pg.wait_for_timeout(200); check("tapping_the_position_moves_the_map", await view(pg) != was)
    await pg.fill(box(2), "7"); await pg.tap("#asAdd"); await pg.wait_for_timeout(300); m = await saved(pg)
    check("names_saved_exactly", [x["name"] for x in m] == ["182", "B2", "7"], m)
    check("positions_to_the_last_digit", len(m) == 3 and at(m[0], PA) and at(m[1], PB) and at(m[2], PC), m)
    check("saved_in_the_same_format", all(sorted(x) == ["lat", "lon", "name", "t", "type"] for x in m), m[:1])
    # quotes and tags in a name are only text; clearing a name that was read gives the plain one
    await pg.evaluate("localStorage.setItem('sfc.marks', '[]')"); await pg.reload(); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(600)
    odd = '"><b id=oops>x</b> \'q\' & é'; await lay(pg, A, "Kelp edge " + B); await pg.fill(box(0), odd); await pg.fill(box(1), "   "); r = await rows(pg)
    check("clearing_a_read_name_means_spot_n", "(or keep Spot 2)" in r[1]["hint"], r)
    await pg.fill("#asText", await pg.input_value("#asText") + "\n" + C); check("odd_characters_are_only_text", await pg.input_value(box(0)) == odd and not await pg.query_selector("#oops"))
    await pg.tap("#asAdd"); await pg.wait_for_timeout(300); check("odd_and_cleared_names_saved", [x["name"] for x in await saved(pg)] == [odd, "Spot 2", "Spot 3"], await saved(pg)); await ctx.close()

async def edits(b):
    ctx, pg = await page(b); await lay(pg, A, B, C)
    for i, n in enumerate(["one", "two", "three"]): await pg.fill(box(i), n)
    # a digit taken out and put back, key by key, in the second line; its position can't be read halfway through
    await pg.evaluate("n => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(n, n); }", len(A) + 1 + len("N 32°51"))
    for _ in range(4): await pg.keyboard.press("Backspace")
    mid = await rows(pg); await pg.keyboard.type("2°50"); r = await rows(pg)
    check("fixing_a_digit_keeps_the_name", [x["box"] for x in r] == ["one", "two", "three"] and "50.900" in r[1]["text"], (mid, r))
    t = (await pg.input_value("#asText")).split("\n"); await pg.fill("#asText", "\n".join([t[0], t[2]])); check("a_line_removed_takes_only_its_own_name", [x["box"] for x in await rows(pg)] == ["one", "three"], await rows(pg))
    await pg.fill("#asText", "\n".join(["Reef N 32°55.000 W 117°30.000", t[0], "", t[2]])); check("a_line_put_in_front_moves_no_name", [x["box"] for x in await rows(pg)] == ["Reef", "one", "three"], await rows(pg))
    await pg.fill("#asText", "\n".join(["N 32°30.000 W 117°31.000", t[0], "", t[2]])); check("other_numbers_pasted_over_a_line_start_unnamed", [x["box"] for x in await rows(pg)] == ["", "one", "three"], await rows(pg))
    await lay(pg, "N 32°45.123\nW 117°22.456", B); await pg.fill(box(0), "split"); await pg.fill("#asText", "N 32°45.124\nW 117°22.456\n" + B); check("a_position_on_two_lines_keeps_its_name", [x["box"] for x in await rows(pg)] == ["split", ""], await rows(pg))
    # a line added while a name is being typed (a second picture finishing) doesn't take the box away
    await lay(pg, A); await pg.tap(box(0)); await pg.keyboard.type("Ree"); await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value += '\\n' + t; x.dispatchEvent(new Event('input')); }", B); await pg.keyboard.type("f")
    check("typing_goes_on_when_a_spot_is_added", [x["box"] for x in await rows(pg)] == ["Reef", ""], await rows(pg))
    await pg.keyboard.press("Enter"); check("done_closes_the_keyboard_and_saves_nothing", await pg.evaluate("document.activeElement.tagName") != "INPUT" and await saved(pg) == [] and await pg.is_visible("#addSpots"))
    await pg.tap("#asClose"); left = await pg.evaluate("[document.querySelector('#asList').innerHTML, document.querySelector('#asText').value]"); check("names_are_gone_when_the_card_closes", left == ["", ""], left)
    await lay(pg, A); check("and_dont_come_back", (await rows(pg))[0]["box"] == "", await rows(pg)); await ctx.close()

async def numbers(b):
    had = [mark("Spot 1", 33.3, -118), mark("Spot 4", 33.31, -118), mark("spot 5", 33.32, -118)]   # Spot 2 and 3 were deleted
    ctx, pg = await page(b, had); await lay(pg, A, B, C); r = await rows(pg)
    check("a_number_is_never_one_already_saved", [x["hint"] for x in r] == [f"Name it (or keep Spot {n})" for n in (6, 7, 8)], r)
    await pg.fill(box(2), "Spot 6"); r = await rows(pg); check("nor_one_typed_in_the_list", "Spot 7)" in r[0]["hint"] and "Spot 8)" in r[1]["hint"], r)
    say = [x["hint"][len("Name it (or keep "):-1] or x["box"] for x in r[:2]] + ["Spot 6"]
    await pg.tap("#asAdd"); await pg.wait_for_timeout(300); check("the_name_shown_is_the_name_saved", [x["name"] for x in await saved(pg)][3:] == say == ["Spot 7", "Spot 8", "Spot 6"], (say, await saved(pg))); await ctx.close()
    ctx, pg = await page(b, [mark("Old rock", *PB)]); await lay(pg, A, B, A, C); r = await rows(pg)
    check("already_saved_says_so_and_has_no_box", r[1]["box"] is None and "Already saved as “Old rock”. It won’t be added again." in r[1]["text"], r)
    check("twice_in_the_list_says_so", r[2]["box"] is None and "Same place as spot 1" in r[2]["text"], r)
    check("numbers_skip_what_isnt_added", "Spot 2)" in r[0]["hint"] and "Spot 3)" in r[3]["hint"], r)
    await pg.fill(box(3), "New"); await pg.tap("#asAdd"); await pg.wait_for_timeout(300); m = await saved(pg); check("a_saved_spot_is_left_alone", [x["name"] for x in m] == ["Old rock", "Spot 2", "New"] and m[0] == mark("Old rock", *PB), m); await ctx.close()
    ctx, pg = await page(b, [mark("Old rock", *PB)], hide=True); await lay(pg, B); r = await rows(pg)
    check("hidden_stuff_stays_hidden", r[0]["box"] is None and "Already saved." in r[0]["text"] and "Old rock" not in r[0]["text"], r); await ctx.close()

LOOK = """i => { const q = s => document.querySelector(s), b = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); }, hits = (p, q) => p[0] < q[2] && p[2] > q[0] && p[1] < q[3] && p[3] > q[1];
  const card = b(q('#addSpots')), name = b(q(`#asList li[data-i='${i}'] input`)), add = b(q('#asAdd')), over = ['#addSpots', '#legend', '#modes', '#tools', '#top'].map(q).filter(e => e && !e.hidden && e.getClientRects().length).flatMap(e => e.id === 'tools' ? [...e.querySelectorAll('button')].filter(x => x.getClientRects().length) : [e]).map(e => [e.id, b(e)]);
  return { card, name, add, scroll: Math.round(q('#addSpots').scrollTop), blocked: [...document.querySelectorAll('.aspin')].map(b).flatMap(p => over.filter(o => hits(p, o[1])).map(o => o[0])), pins: document.querySelectorAll('.aspin').length, top: document.elementFromPoint((name[0] + name[2]) / 2, (name[1] + name[3]) / 2).className, wide: document.documentElement.scrollWidth <= innerWidth && q('#addSpots').scrollWidth <= q('#addSpots').clientWidth }; }"""
async def layout(b):
    ctx, pg = await page(b); await lay(pg, A); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0)
    inside = lambda r, bottom: r["name"][1] >= r["card"][1] and r["name"][3] <= r["add"][1] and r["add"][3] <= min(r["card"][3], bottom)
    check("box_and_add_show_without_scrolling", inside(r, 844) and r["scroll"] == 0 and r["top"] == "asname" and r["name"][3] - r["name"][1] >= 44, r); check("one_pin_in_the_clear", r["pins"] == 1 and not r["blocked"], r)
    await lay(pg, A, B, C); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0); check("three_pins_in_the_clear", r["pins"] == 3 and not r["blocked"], r)
    was = r["card"]
    for i in (0, 2):
        await pg.tap(box(i)); await pg.evaluate("__kb(336)"); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, i)
        check(f"above_the_keyboard_{i + 1}", inside(r, 844 - 336) and r["top"] == "asname" and r["card"][1] >= 0, r)
    await pg.evaluate("document.activeElement.blur(); __kb(0)"); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0); check("back_in_place_after_the_keyboard", r["card"] == was, (was, r["card"])); await ctx.close()
    ctx, pg = await page(b, size=(320, 568)); await lay(pg, A); await pg.tap(box(0)); await pg.evaluate("__kb(253)"); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0)
    check("small_phone_above_the_keyboard", inside(r, 568 - 253) and r["wide"], r); await ctx.close()

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        res = await asyncio.gather(*(f(b) for f in (names, edits, numbers, layout)), return_exceptions=True)
        for f, r in zip(("names", "edits", "numbers", "layout"), res): check(f"{f}_ran", r is None, repr(r))
        gone = [x for x in sent if x[0] != "GET" or any(w in x[1] for w in ("182", "Old%20rock", "Kelp%20edge", "117.374", "22.456"))]
        check("names_and_positions_in_no_request", not [x for x in gone if "/tiles/" not in x[1]], gone[:3]); check("no_errors", not errs, errs[:3]); await b.close()
asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
