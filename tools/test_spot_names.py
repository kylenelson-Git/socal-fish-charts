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
import patient   # waits count the page's own time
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
  let up = 0; Object.defineProperty(v, 'height', { get: () => (innerHeight - up) / v.scale }); Object.defineProperty(window, 'visualViewport', { configurable: true, get: () => v });
  window.__kb = (n, off = 0, scale = 1) => { up = n; v.offsetTop = off; v.scale = scale; for (const f of [...h.resize || [], ...h.scroll || []]) f(); }; })()"""   # off: how far the phone has slid the page up; scale: zoomed in
errs, sent = [], []
async def page(b, marks=(), size=(390, 844), hide=False, **more):
    ctx = await b.new_context(service_workers="block", viewport={"width": size[0], "height": size[1]}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    st = dict(STATE, hide=hide, **more); seed = {"sfc.state": json.dumps(st), "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.test": "1", "sfc.marks": json.dumps(list(marks))}
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); for (const [k, v] of Object.entries({json.dumps(seed)})) localStorage.setItem(k, v); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
    await ctx.add_init_script(KB); await fresh_data(ctx)
    pg = await ctx.new_page(); patient.limit(pg, 8000); pg.set_default_navigation_timeout(30000); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("request", lambda r: sent.append((r.method, r.url, r.post_data or "")))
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
    was = await view(pg); await pg.tap("#asList li[data-i='0']", position={"x": 12, "y": 20}); await pg.wait_for_timeout(200); check("tapping_the_number_moves_the_map", await view(pg) != was)
    await pg.fill(box(2), "7"); await pg.tap("#asAdd"); await pg.wait_for_timeout(300); m = await saved(pg)
    check("names_saved_exactly", [x["name"] for x in m] == ["182", "B2", "7"], m)
    check("positions_to_the_last_digit", len(m) == 3 and at(m[0], PA) and at(m[1], PB) and at(m[2], PC), m)
    check("saved_in_the_same_format", all(sorted(x) == ["id", "lat", "lon", "name", "t", "type"] for x in m), m[:1])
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

async def follow(b):   # a name belongs to one spot: it goes where those numbers go, and never onto other numbers
    ctx, pg = await page(b); names = lambda r: [x["box"] for x in r]
    async def put(*lines): await pg.fill("#asText", "\n".join(lines))   # all at once, as a paste does
    async def start(*pairs):
        await lay(pg, *[p[0] for p in pairs])
        for i, p in enumerate(pairs): await pg.fill(box(i), p[1])
    async def caret(a, z=None): await pg.evaluate("([a, z]) => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(a, z ?? a); }", [a, z])
    async def keys(t):
        for ch in t: await pg.keyboard.press("Enter") if ch == "\n" else await pg.keyboard.type(ch)
    two, far = "N 32°45.123\nW 117°22.456", "N 32°41.900\nW 117°58.110"
    await start((two, "Secret")); await put(far); check("two_lines_pasted_over_start_unnamed", names(await rows(pg)) == [""], await rows(pg))
    await pg.tap("#asAdd"); await pg.wait_for_timeout(200); m = await saved(pg); check("and_are_saved_unnamed", [x["name"] for x in m] == ["Spot 1"], m)
    await start((B, "one"), (C, "two")); await put(C, B); check("names_follow_their_numbers_when_the_order_changes", names(await rows(pg)) == ["two", "one"], await rows(pg))
    await start((B.replace(" W", "\nW"), "one"), (C.replace(" W", "\nW"), "two")); await put(C.replace(" W", "\nW"), B.replace(" W", "\nW")); check("and_on_two_lines", names(await rows(pg)) == ["two", "one"], await rows(pg))
    await start(("N 32°46.123 W 117°22.456", "Secret")); await put("N 32°46.187 W 117°23.456"); check("a_neighbor_pasted_over_starts_unnamed", names(await rows(pg)) == [""], await rows(pg))
    P, Q = "32.7621 -117.3743", "32.7628 -117.3799"
    await start((P, "one"), (Q, "two")); await put("32.7628 -117.3743", "32.7621 -117.3799"); check("two_changed_at_once_start_unnamed", names(await rows(pg)) == ["", ""], await rows(pg))
    await start((P, "one"), (Q, "two")); await put(Q); check("a_removed_spot_takes_its_name_along", names(await rows(pg)) == ["two"], await rows(pg))
    await put(P, Q); check("and_brings_it_back_when_the_line_returns", names(await rows(pg)) == ["one", "two"], await rows(pg))
    # fixing digits, however it is done
    await start((P, "Mine")); await caret(len("32.7621 "), len(P)); await pg.keyboard.press("Backspace"); await keys("-117.3749"); check("half_retyped_keeps_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine")); await caret(0, len(P)); await keys("32.7621 -117.3742"); check("retyped_with_a_digit_fixed_keeps_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine")); await caret(0, len(P)); await keys("32.7702 -117.4418"); check("retyped_as_another_spot_starts_unnamed", names(await rows(pg)) == [""], await rows(pg))
    # half a position typed again can look like the old one for a moment: it's still another spot
    for i, (was, now) in enumerate((("32.7621 -117.3743", "32.7621 -117.7431"), ("32 46.123 117 22.456", "32 46.123 117 24.561"), ("32.76 -117.37", "32.76 -117.3912"))):
        await start((was, "Secret")); await caret(0, len(was)); await keys(now); check(f"another_spot_typed_over_it_starts_unnamed_{i + 1}", names(await rows(pg)) == [""], await rows(pg))
        await put(was); check(f"and_the_name_comes_back_with_its_numbers_{i + 1}", names(await rows(pg)) == ["Secret"], await rows(pg))
    await start((B, "one"), ("32 46.123 117 22.456", "Secret")); await put(B); await caret(len(B)); await keys("\n32 46.123 117 24.561"); check("another_spot_typed_after_a_removed_one_starts_unnamed", names(await rows(pg)) == ["one", ""], await rows(pg))
    await start((P, "Mine")); await caret(0, len(P)); await keys("32.7621 -117.3742"); await caret(5, 6); await keys("4"); check("a_second_digit_fixed_after_retyping_keeps_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start(("32.7621 -117.5880", "Mine")); await caret(0, 17); await keys("32.7621 -117.5890"); check("retyped_with_a_digit_fixed_and_a_0_at_the_end_keeps_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine")); await put(P, P); await put("32.7621 -117.3749", P); check("a_copied_line_changed_leaves_the_name_with_its_numbers", names(await rows(pg)) == ["", "Mine"], await rows(pg))
    await start((P, "one")); await put(P, "32.7628 -117.3743"); await caret(6, 7); await keys("8"); await caret(6, 7); await keys("3"); check("passing_over_an_unnamed_spot_leaves_the_name_behind_nowhere", names(await rows(pg)) == ["one", ""], await rows(pg))
    await start((P, "Mine")); await caret(len(P))
    for _ in range(3): await pg.keyboard.press("Backspace")
    await keys("843"); check("going_back_to_a_digit_and_typing_the_rest_again_keeps_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    for _ in range(3): await pg.keyboard.press("Backspace")
    await keys("912"); check("several_new_digits_at_once_start_unnamed", names(await rows(pg)) == [""], await rows(pg))
    # a removed spot's name never jumps to another one already in the list, whatever is changed there
    near = "32.7628 -117.3743"
    for i, (a, b, c) in enumerate(((P, near + "0", near), (P + "0", near, near + "0"), (P, near, "32.76280 -117.3743"), ("N 32°46.123 W 117°22.456", "N 32°46.183 W 117°22.456 60", "N 32°46.183 W 117°22.456"))):
        await start((a, "Mine")); await put(a, b); await put(b); await put(c); check(f"a_removed_name_stays_away_from_the_others_{i + 1}", names(await rows(pg)) == [""], await rows(pg))
    await start((P, "Mine")); await put(P, B); await put(B); await put(B, near); check("the_spot_left_behind_stays_unnamed", names(await rows(pg))[0] == "", await rows(pg))
    await start((P, "Mine")); await put(P, B, C); await put(B, C); await put(B, C, near); check("a_new_spot_elsewhere_in_the_list_starts_unnamed", names(await rows(pg)) == ["", "", ""], await rows(pg))
    # every way of writing a position, to its last digit: one digit fixed keeps the name, two start unnamed
    for i, (was, now, keep) in enumerate((("32.762195, -117.374312", "32.763195, -117.374312", 1), ("N 32 45.1235 W 117 22.4560", "N 32 45.2235 W 117 22.4560", 1), ("N 32 45.1923 W 117 22.456", "N 32 45.123 W 117 22.456", 1),
            ("32 45 30.35 117 22 10.50", "32 45 31.35 117 22 10.50", 1), ("N 32°47'00\" W 117°22'30\"", "N 32°47'50\" W 117°22'30\"", 1), ("N 32°47'00\" W 117°22'30\"", "N 32°46'10\" W 117°22'30\"", 0), ("32.807314 -117.603775", "32.407313 -117.603775", 0), ("N 32 59.999 W 117 22.456", "N 32 58.999 W 117 22.456", 1))):
        await start((was, "Mine")); await put(now); check(f"counted_to_the_last_digit_{i + 1}", names(await rows(pg)) == ["Mine" if keep else ""], (was, now, await rows(pg)))
    for i, (was, back, more) in enumerate((("32.704031 -117.308656", 3, "856"), ("32 42.1424 117 20.7393", 3, "493"))):
        await start((was, "Mine")); await caret(len(was))
        for _ in range(back): await pg.keyboard.press("Backspace")
        await keys(more); check(f"a_very_exact_position_retyped_from_a_digit_keeps_the_name_{i + 1}", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine"), (B, "b"), (C, "c")); await put("", B, C); await caret(len("\n".join(["", B, C]))); await keys("\n\n\n32.7621 -117.37439"); check("a_name_put_aside_goes_no_further_on_another_line", names(await rows(pg)) == ["b", "c", ""], await rows(pg))
    await start((P, "Mine"), (B, "b")); await pg.evaluate("Object.defineProperty(document.querySelector('#asText'), 'selectionEnd', { configurable: true, get() { return this.value.length; } })");   # a keyboard that says the caret is at the end
    for t in (P[:-1], P[:-2], P[:-3], P[:-3] + "9", P[:-3] + "91", P[:-3] + "912"): await put(t, B)
    check("a_caret_reported_wrong_changes_nothing", names(await rows(pg)) == ["", "b"], await rows(pg)); await pg.evaluate("delete document.querySelector('#asText').selectionEnd")
    # two digits selected and typed over, where the first new one is the same as the second old one
    for i, (was, a, z, now) in enumerate(((P, 15, 17, "39"), ("32 46.123 117 22.456", 18, 20, "67"), (P, 4, 6, "26"), (P, 15, 17, "59"), ("32.707109 -117.306265", 7, 9, "91"))):
        await start((was, "Mine"), (B, "b")); await caret(a, z); await keys(now); check(f"two_digits_typed_over_start_unnamed_{i + 1}", names(await rows(pg)) == ["", "b"], await rows(pg))
    await start(("32.705320 -117.306341", "Mine"), (B, "b")); await caret(18, 20); await keys("41"); await put(B, "32.705320 -117.306411"); check("and_stay_unnamed_when_the_list_is_pasted_again", names(await rows(pg)) == ["b", ""], await rows(pg))
    await start((P, "Mine"), (B, "b"), (C, "c")); await put("", B, C); await caret(len("\n".join(["", B, C]))); await keys("\n\n\n" + P + "1")
    for _ in range(2): await pg.keyboard.press("Backspace")
    await keys("9"); check("a_slip_while_typing_it_elsewhere_changes_nothing", names(await rows(pg)) == ["b", "c", ""], await rows(pg))
    await start((P, "Mine"), (B, "b"), (C, "c")); await put(B, C); await put(B, C, P); await caret(len("\n".join([B, C, P]))); await pg.keyboard.press("Backspace"); await keys("9"); check("cut_pasted_elsewhere_and_fixed_at_once_keeps_the_name", names(await rows(pg)) == ["b", "c", "Mine"], await rows(pg))
    await start((P, "Mine"), (B, "b")); await caret(5, 6); await keys("9"); await caret(0, len(P) + 1); await pg.keyboard.press("Backspace"); await put(B, C); await put(B, C, P[:5] + "9" + P[6:]); check("fixed_then_cut_and_put_back_keeps_the_name", names(await rows(pg)) == ["b", "", "Mine"], await rows(pg))
    # one of two near spots removed, the other fixed past where it was: the name of the one that's left stays
    for i, (t2, ks) in enumerate((("32.76 -117.378", ("Backspace", "8", "Backspace", "5")), ("32.76 -117.370", ("Backspace", "5")))):
        for whole in (1, 0):
            await start(("32.76 -117.373", "one"), (t2, "two"))
            if whole: await put("32.76 -117.373"); await caret(14)
            else:
                await caret(29)
                for _ in range(15): await pg.keyboard.press("Backspace")
            for key in ks: await pg.keyboard.press(key)
            check(f"a_removed_near_spot_gives_nothing_away_{i + 1}_{whole}", names(await rows(pg)) == ["one"], await rows(pg))
    await start(("32.76 -117.373", "one"), ("32.76 -117.378", "two")); await caret(28, 29); await keys("3"); await put("32.76 -117.373"); await caret(13, 14); await keys("9"); await caret(13, 14); await keys("3"); check("a_name_that_came_onto_a_double_stays_away", names(await rows(pg)) == ["one"], await rows(pg))
    await start((P, "Mine")); await caret(16, 17); await keys("9"); await keys("\n32.8 -117.5"); check("a_digit_fixed_then_a_new_line_keeps_the_name", names(await rows(pg)) == ["Mine", ""], await rows(pg))
    await start((A, "one"), (B, "two")); await put("32.75205 -117.37427", "32.86500 -117.40417"); check("the_same_list_pasted_in_another_format_keeps_its_names", names(await rows(pg)) == ["one", "two"], await rows(pg))
    # zeros and notes come and go; then a digit is fixed
    for i, more in enumerate(("000", " 120ft", "0")):
        await start((P, "Mine")); await caret(len(P)); await keys(more)
        for _ in more: await pg.keyboard.press("Backspace")
        await caret(len(P) - 1, len(P)); await keys("9"); check(f"a_digit_fixed_after_typing_and_undoing_keeps_the_name_{i + 1}", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine")); await put("32.762100 -117.374300"); await put(P); await put("32.7621 -117.3749"); check("and_after_pasting_it_with_more_zeros", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine")); await caret(0, len(P)); await keys("32.7621 -117.3742"); await caret(5, 6); await keys("4"); await caret(6, 7); await keys("5"); await caret(len(P)); await keys("5"); check("a_digit_added_after_several_fixes_keeps_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "Mine"), (B, "two")); await put(P, B, P); await put(B, P); check("a_copy_keeps_the_name_when_the_first_is_removed", names(await rows(pg)) == ["two", "Mine"], await rows(pg))
    await start((P, "Mine")); await put(P, P); await put(B, C, P); check("a_copy_keeps_the_name_when_the_first_is_replaced", names(await rows(pg)) == ["", "", "Mine"], await rows(pg))
    for i, (was, now) in enumerate((("32.76 -117.37", "32.76 -117.3799"), ("32.76 -117.37", "32.76 -117.37995"), ("32 46.1 117 22.4", "32 46.1 117 22.4987"))):
        await start((was, "Mine")); await caret(0, len(was)); await keys(now); check(f"another_spot_that_starts_the_same_is_unnamed_{i + 1}", names(await rows(pg)) == [""], await rows(pg))
    await start((P, "Mine"))
    for d in ("3", "4", "5", "6", "7"):   # one digit at a time, any number of times
        t = await pg.input_value("#asText"); i = len(t) - 1 - (int(d) - 3) % 4; await caret(i, i + 1); await keys(d)
    check("digits_fixed_one_at_a_time_keep_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P, "one"), ("32.7628 -117.3743", "two")); await caret(6, 7); await keys("8"); mid = await rows(pg); await caret(6, 7); await keys("3")
    check("passing_over_the_next_spots_numbers_swaps_nothing", names(await rows(pg)) == ["one", "two"] and mid[1]["box"] is None, (mid, await rows(pg)))
    await start(("N 32°47.123 W 117°22.456", "Mine")); await put("N 32°47.123\nW 117°22.456"); check("the_same_numbers_on_two_lines_keep_the_name", names(await rows(pg)) == ["Mine"], await rows(pg))
    await put("A long name from my notes N 32°47.123 W 117°22.456"); check("a_name_typed_wins_over_one_pasted_in_front", names(await rows(pg)) == ["Mine"], await rows(pg))
    await start((P + "; " + Q, "one")); await pg.fill(box(1), "two"); await put(Q + "; " + P); check("a_list_on_one_line_too", names(await rows(pg)) == ["two", "one"], await rows(pg)); await ctx.close()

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
    await pg.fill(box(3), "New"); await pg.tap("#asAdd"); await pg.wait_for_timeout(300); m = await saved(pg); check("a_saved_spot_is_left_alone", [x["name"] for x in m] == ["Old rock", "Spot 2", "New"] and m[0] == {**mark("Old rock", *PB), "id": m[0]["id"]}, m); await ctx.close()
    ctx, pg = await page(b, [mark("<img src=x id=bad>", *PB), mark("", *PA)]); await lay(pg, A, B); r = await rows(pg)
    check("a_saved_name_is_only_text", "“<img src=x id=bad>”" in r[1]["text"] and not await pg.query_selector("#bad"), r); check("a_saved_spot_without_a_name", "Already saved. It" in r[0]["text"], r); await ctx.close()
    ctx, pg = await page(b, [mark("Old rock", *PB)], hide=True); await lay(pg, B); r = await rows(pg)
    check("hidden_stuff_stays_hidden", r[0]["box"] is None and "Already saved." in r[0]["text"] and "Old rock" not in r[0]["text"], r); await ctx.close()
    ctx, pg = await page(b, [mark("Old rock", *PB)]); await lay(pg, B, A); await pg.fill(box(1), "Mine"); await pg.evaluate("document.querySelector('#hideBtn').click()"); await pg.wait_for_timeout(200); r = await rows(pg)
    check("hiding_my_stuff_hides_it_on_the_open_card_too", "Old rock" not in r[0]["text"] and r[1]["box"] == "Mine", r); await ctx.close()
    # a spot saved some other way while the card is open: the name shown is still the name it gets
    ctx, pg = await page(b); await lay(pg, A); await pg.evaluate("sfcT.as.mark({ name: 'Spot 2', lat: 33.4, lon: -118, type: 'pin', t: '2026-12-01T00:00:00Z' })"); r = await rows(pg); await pg.tap("#asAdd"); await pg.wait_for_timeout(200); m = await saved(pg)
    check("the_name_shown_keeps_up_with_what_is_saved", r[0]["hint"] == f"Name it (or keep {m[-1]['name']})", (r, m)); await ctx.close()
    # two rows from one photo spot each have the picture, and a name being typed isn't interrupted when a photo of the same spot finishes
    PIC = "([k, c]) => { const p = document.createElement('canvas'); p.width = 90; p.height = 20; p.getContext('2d').fillRect(0, 0, 40, 20); sfcT.as.read(k, c, p); }"
    INK = "[...document.querySelectorAll('#asList li[data-i]')].map(li => { const c = li.querySelector('.asstrip canvas'); return !!c && c.getContext('2d').getImageData(5, 5, 1, 1).data[3] === 255; })"
    ctx, pg = await page(b); await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.evaluate(PIC, ["32.75205,-117.37427", 0]); await pg.fill("#asText", A); await pg.fill("#asText", A.replace("456", "556")); await pg.fill("#asText", A.replace("456", "556") + "\n" + A); k = await pg.evaluate(INK)
    check("each_row_has_its_own_picture", k == [True, True], k); await pg.fill("#asText", "N 32°30.000 W 117°31.000\n" + A); k = await pg.evaluate(INK); check("no_picture_on_other_numbers", k == [False, True], k)
    n2 = "N 32°45.183 W 117°22.456"; await pg.fill("#asText", A + "\n" + n2 + " 60"); await pg.fill("#asText", n2 + " 60"); await pg.fill("#asText", n2); k = await pg.evaluate(INK); check("a_removed_picture_stays_away_from_the_others", k == [False] and "Hard to read" not in (await rows(pg))[0]["text"], k)
    # passing over a position read earlier: its picture and warning show only while the numbers are there
    k3, k8 = "32.76210,-117.37430", "32.76210,-117.37480"; await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(PIC, [k3, 0]); await pg.evaluate(PIC.replace("fillRect(0, 0, 40, 20)", "fillRect(40, 0, 40, 20)"), [k8, 95])
    await pg.fill("#asText", "32.7621 -117.3743"); await pg.evaluate("sfcT.as.done()"); await pg.evaluate("(() => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(17, 17); })()"); seen = []
    for key in ("Backspace", "8", "Backspace", "9"): await pg.keyboard.press(key); seen.append((await pg.evaluate(INK), "Hard to read" in (await rows(pg))[0]["text"]))
    check("passing_over_another_reading_brings_its_own_picture_back", seen[1] == ([False], False) and seen[3] == ([True], True), seen)
    # readings one digit apart: fixing one past the other, with and without a slip
    RED, GREEN = PIC, PIC.replace("fillRect(0, 0, 40, 20)", "fillRect(40, 0, 40, 20)"); GINK = INK.replace("(5, 5, 1, 1)", "(60, 5, 1, 1)")
    for i, (k2, t2, ks, end) in enumerate((("32.76000,-117.37800", "32.76 -117.378", ("Backspace", "8", "Backspace", "7"), "-117.377"), ("32.76000,-117.37000", "32.76 -117.370", ("Backspace", "7"), "-117.377"))):
        await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(RED, ["32.76000,-117.37300", 20]); await pg.evaluate(GREEN, [k2, 95]); await pg.fill("#asText", "32.76 -117.373\n" + t2); await pg.evaluate("sfcT.as.done()"); await pg.fill(box(0), "one"); await pg.fill(box(1), "two")
        await pg.evaluate("(() => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(14, 14); })()")
        for key in ks: await pg.keyboard.press(key)
        r, k = await rows(pg), (await pg.evaluate(INK), await pg.evaluate(GINK)); check(f"fixed_past_another_reading_keeps_its_own_{i + 1}", [x["box"] for x in r] == ["one", "two"] and "Hard to read" in r[0]["text"] and "Hard to read" not in r[1]["text"] and k == ([True, False], [False, True]), (r, k))
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(RED, ["32.76000,-117.37000", 20]); await pg.fill("#asText", "32.76 -117.370"); await pg.evaluate("sfcT.as.done()"); await pg.evaluate("(() => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(14, 14); })()"); await pg.keyboard.press("Enter"); await pg.keyboard.type("32.76 -117.375")
    r, k = await rows(pg), await pg.evaluate(INK); check("typing_past_a_reading_takes_nothing_from_it", k == [True, False] and "Hard to read" not in r[1]["text"], (r, k))
    # a doubtful reading fixed, changed again to another reading's numbers, taken out, and put back as first fixed: still doubtful
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(RED, ["32.76000,-117.37300", 20]); await pg.evaluate(GREEN, ["32.76000,-117.37800", 95]); await pg.fill("#asText", "32.76 -117.373"); await pg.evaluate("sfcT.as.done()"); await pg.fill(box(0), "one")
    for t in ("32.76 -117.375", "32.76 -117.378", "32.9 -117.5", "32.9 -117.5\n32.76 -117.375"): await pg.fill("#asText", t)
    r, k = await rows(pg), await pg.evaluate(INK); check("a_warning_comes_back_with_the_spot_it_was_on", [x["box"] for x in r] == ["", "one"] and "Hard to read" in r[1]["text"] and k == [False, True], (r, k))
    # the same, one digit after the other and then undone
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(RED, ["32.76000,-117.37300", 20]); await pg.evaluate(GREEN, ["32.76000,-117.37800", 95]); await pg.fill("#asText", "32.76 -117.373\n32.76 -117.378"); await pg.evaluate("sfcT.as.done()"); await pg.fill(box(0), "one"); await pg.fill(box(1), "two")
    for d in "585": await pg.fill("#asText", f"32.76 -117.37{d}\n32.76 -117.378")
    r, k = await rows(pg), await pg.evaluate(INK); check("a_warning_comes_back_when_a_change_is_undone", [x["box"] for x in r] == ["one", "two"] and "Hard to read" in r[0]["text"] and k == [True, False], (r, k))
    # a doubtful reading fixed, and another spot typed after it on the same line
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(RED, ["32.76000,-117.37300", 20]); await pg.fill("#asText", "32.76 -117.373"); await pg.evaluate("sfcT.as.done()"); await pg.fill(box(0), "one"); await pg.evaluate("(() => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(14, 14); })()"); await pg.keyboard.press("Backspace"); await pg.keyboard.type("7; 32.9 -117.5")
    r = await rows(pg); check("a_semicolon_after_a_fix_loses_nothing", [x["box"] for x in r] == ["one", ""] and "Hard to read" in r[0]["text"], r)
    # a doubtful reading half fixed, another spot named, then the fix finished
    for i, (was, cut, now) in enumerate((("32.76 -117.371", 2, "01"), ("32.76 -117.307", 2, "17"), ("32.76 -117.390", 2, "91"))):
        await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(RED, ["32.76000," + was[6:] + "00", 20]); await pg.fill("#asText", was + "\n32.8 -117.482"); await pg.evaluate("sfcT.as.done()"); await pg.fill(box(0), "one")
        at = "n => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(n, n); }"; await pg.evaluate(at, 14)
        for _ in range(cut): await pg.keyboard.press("Backspace")
        await pg.fill(box(1), "two"); await pg.evaluate(at, 14 - cut); await pg.keyboard.type(now); r, k = await rows(pg), await pg.evaluate(INK); check(f"a_fix_interrupted_halfway_loses_nothing_{i + 1}", [x["box"] for x in r] == ["one", "two"] and "Hard to read" in r[0]["text"] and k == [True, False], (r, k))
    # a photo's spots added while a number is half typed: they take nobody's name
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.fill("#asText", "32.76 -117.371"); await pg.fill(box(0), "one"); await pg.evaluate(at, 14); await pg.keyboard.press("Backspace"); await pg.keyboard.press("Backspace"); await pg.evaluate("sfcT.as.put ? sfcT.as.put(['32.76 -117.378']) : (() => { const t = document.querySelector('#asText'); t.value += '\\n32.76 -117.378'; t.dispatchEvent(new Event('input')); })()")
    r = await rows(pg); check("a_photo_added_meanwhile_takes_no_name", [x["box"] for x in r] == ["", ""], r)
    await pg.evaluate(at, 12); await pg.keyboard.type("71"); r = await rows(pg); check("and_the_name_comes_back_to_its_own", [x["box"] for x in r] == ["one", ""], r)
    # a photo taken again, then its last digit fixed right away: the new picture stays
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(PIC, [k3, 0]); await pg.fill("#asText", "32.7621 -117.3743"); await pg.fill("#asText", ""); await pg.evaluate(PIC.replace("fillRect(0, 0, 40, 20)", "fillRect(40, 0, 40, 20)"), [k8, 95])
    await pg.fill("#asText", "32.7621 -117.3748"); await pg.evaluate("sfcT.as.done()"); await pg.evaluate("(() => { const t = document.querySelector('#asText'); t.focus(); t.setSelectionRange(17, 17); })()"); await pg.keyboard.press("Backspace"); await pg.keyboard.press("9"); k = await pg.evaluate(INK.replace("(5, 5, 1, 1)", "(60, 5, 1, 1)")); check("a_digit_fixed_after_a_second_photo_keeps_the_second_picture", k == [True] and "Hard to read" not in (await rows(pg))[0]["text"], k)
    await pg.evaluate("k => sfcT.as.read(k, 95, null)", k8); await pg.fill("#asText", ""); await pg.fill("#asText", "32.7621 -117.3748"); k = await pg.evaluate("document.querySelectorAll('.asstrip').length"); check("read_again_without_a_picture_shows_none", k == 0, k)
    # the same screen photographed again: the new reading comes with its own picture and its own warning, the typed name stays
    PIC2 = PIC.replace("fillRect(0, 0, 40, 20)", "fillRect(40, 0, 40, 20)"); INK2 = INK.replace("(5, 5, 1, 1)", "(60, 5, 1, 1)")
    for i, (c1, c2, t2) in enumerate(((95, 40, "128"), (40, 95, "128"), (40, 95, "456"))):
        k2 = "32.75213,-117.37427" if t2 == "128" else "32.75205,-117.37427"; again = A.replace("123", "128") if t2 == "128" else A
        await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.evaluate(PIC, ["32.75205,-117.37427", c1]); await pg.fill("#asText", A); await pg.fill(box(0), "Reef"); await pg.fill("#asText", ""); await pg.evaluate(PIC2, [k2, c2]); await pg.fill("#asText", again)
        k, r = await pg.evaluate(INK2), await rows(pg); check(f"a_photo_taken_again_shows_the_new_one_{i + 1}", k == [True] and ("Hard to read" in r[0]["text"]) == (c2 < 60) and r[0]["box"] == "Reef", (k, r))
    await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()")
    await lay(pg, A); await pg.tap(box(0)); await pg.keyboard.type("Ree"); await pg.evaluate(PIC, ["32.75205,-117.37427", 0]); await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value += '\\n' + t; x.dispatchEvent(new Event('input')); }", A); await pg.keyboard.type("f"); r = await rows(pg)
    check("a_photo_finishing_leaves_the_box_being_typed_in", r[0]["box"] == "Reef" and "Hard to read" in r[0]["text"], r); await ctx.close()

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
        for off, scale in ((100, 1), (217, 1), (250, 1), (300, 1), (336, 1), (0, 1.2), (150, 1.2), (330, 1.6)):   # the phone may slide or zoom the page as the keyboard comes up
            await pg.evaluate("([o, s]) => __kb(336, o, s)", [off, scale]); await pg.wait_for_timeout(60); r = await pg.evaluate(LOOK, i)
            check(f"above_the_keyboard_{i + 1}_page_moved_{off}_{scale}", inside(r, off + 508 / scale) and r["card"][1] >= off, r)
    await pg.evaluate("document.activeElement.blur(); __kb(0)"); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0); check("back_in_place_after_the_keyboard", r["card"] == was, (was, r["card"])); await ctx.close()
    ctx, pg = await page(b, size=(320, 568)); await lay(pg, A); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0); check("small_phone_pin_in_the_clear", r["pins"] == 1 and not r["blocked"], r)
    await pg.tap("#asList .aspos"); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0); check("small_phone_pin_in_the_clear_after_a_tap", not r["blocked"], r)
    more = "n => { const l = document.querySelector('#legend'), h = l.offsetHeight; for (const k of ['height', 'min-height', 'max-height']) l.style.setProperty(k, h + n + 'px', 'important'); return l.offsetHeight - h; }"   # the depth key gains a line after the pin is placed
    await pg.wait_for_timeout(600); g = await pg.evaluate("document.querySelector('.aspin').getBoundingClientRect().top - document.querySelector('#legend').getBoundingClientRect().bottom")
    grew = await pg.evaluate(more, g + 5); await pg.wait_for_timeout(300); r = await pg.evaluate(LOOK, 0); check("the_pin_moves_when_the_depth_key_grows", abs(grew - g - 5) < 2 and not r["blocked"], (g, grew, r))
    await pg.evaluate("sfcT.map.panBy([40, 0], { animate: false }), 0"); was = await view(pg); await pg.evaluate(more, -20); await pg.wait_for_timeout(300); check("but_not_once_the_person_has_moved_the_map", await view(pg) == was); await pg.tap(box(0)); await pg.evaluate("__kb(253)"); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0)
    check("small_phone_above_the_keyboard", inside(r, 568 - 253) and r["wide"], r); await ctx.close()
    ctx, pg = await page(b); await lay(pg, A, B, C); await pg.wait_for_timeout(200); await pg.set_viewport_size({"width": 844, "height": 390}); await pg.wait_for_timeout(700); r = await pg.evaluate(LOOK, 0)
    check("turned_on_its_side_pins_in_the_clear", r["pins"] == 3 and not r["blocked"], r); await lay(pg, A, B, C); await pg.wait_for_timeout(200); r = await pg.evaluate(LOOK, 0); check("on_its_side_pins_in_the_clear", r["pins"] == 3 and not r["blocked"], r)
    # moved away before naming: a spot added meanwhile is still shown afterwards; moved while naming: left alone
    await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(500); D2 = "N 33°05.000 W 117°50.000"
    for during in (False, True):
        await lay(pg, A, B); pan = "sfcT.map.panBy([300, 300], { animate: false }), 0"
        if not during: await pg.evaluate(pan)
        await pg.tap(box(0))
        if during: await pg.evaluate(pan)
        was = await view(pg); await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value += '\\n' + t; x.dispatchEvent(new Event('input')); }", D2); await pg.evaluate("document.activeElement.blur()"); await pg.wait_for_timeout(300); r = await pg.evaluate(LOOK, 0)
        check("a_spot_added_while_naming_is_shown_afterwards" if not during else "unless_the_map_was_moved_while_naming", (await view(pg) == was) if during else (await view(pg) != was and not r["blocked"]), r)
    await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(700); r = await pg.evaluate(LOOK, 0); await lay(pg, A, B, C); await pg.set_viewport_size({"width": 844, "height": 390}); await pg.wait_for_timeout(500); await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(700); r = await pg.evaluate(LOOK, 0); check("turned_back_pins_in_the_clear", r["pins"] == 3 and not r["blocked"], r); await ctx.close()

async def keyboard(b):   # positions typed or pasted with the keyboard up: when it goes down, the pins are in the open
    for size, kb in (((390, 664), 300), ((390, 664), 336), ((430, 932), 346), ((390, 844), 336)):
        ctx, pg = await page(b, size=size); name = f"{size[1]}_{kb}"
        for lines in ((A,), (A, B), (A, B, C)):
            await pg.evaluate("document.querySelector('#mineAdd').click()"); await pg.tap("#asText"); await pg.evaluate("n => __kb(n)", kb); await pg.fill("#asText", A); await pg.fill("#asText", "\n".join(lines)); await pg.wait_for_timeout(150)
            await pg.evaluate("document.activeElement.blur(); __kb(0)"); await pg.wait_for_timeout(350); r = await pg.evaluate(LOOK, 0); check(f"pins_in_the_open_after_the_keyboard_{name}_{len(lines)}", r["pins"] == len(lines) and not r["blocked"], r)
        if size[1] == 664:   # and the map stays still while a name is typed, even if the depth key grows; it catches up afterwards
            await pg.tap(box(0)); await pg.evaluate("n => __kb(n)", kb); await pg.keyboard.type("Re"); was = await view(pg); await pg.evaluate("document.querySelector('#legend').style.setProperty('min-height', '110px', 'important')"); await pg.wait_for_timeout(300); check(f"the_map_stays_still_while_typing_{name}", await view(pg) == was, (was, await view(pg)))
            await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value += '\\n' + t; x.dispatchEvent(new Event('input')); }", "N 33°05.000 W 117°50.000"); await pg.wait_for_timeout(200); check(f"nor_moves_when_a_photo_finishes_{name}", await view(pg) == was and await pg.evaluate("document.activeElement.className") == "asname", await view(pg))
            await pg.evaluate("document.activeElement.blur(); __kb(0)"); await pg.wait_for_timeout(350); r = await pg.evaluate(LOOK, 0); check(f"and_catches_up_afterwards_{name}", not r["blocked"], r)
            r = await pg.evaluate("() => { const k = document.querySelector('#legend'), was = k.getClientRects().length; document.querySelector('#asClose').click(); return [was, k.getClientRects().length]; }"); check(f"the_depth_key_makes_room_and_comes_back_{name}", r == [0, 1], r)
        await ctx.close()
    ctx, pg = await page(b); await lay(pg, A, B); await pg.tap(box(0)); await pg.set_viewport_size({"width": 390, "height": 601}); await pg.wait_for_timeout(400)   # phones where the keyboard makes the page itself shorter
    await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value += '\\n' + t; x.dispatchEvent(new Event('input')); }", "N 33°05.000 W 117°50.000"); await pg.evaluate("document.activeElement.blur()"); await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(500); r = await pg.evaluate(LOOK, 0); check("pins_in_the_open_when_the_keyboard_shortens_the_page", r["pins"] == 3 and not r["blocked"] and await pg.evaluate("[...document.querySelectorAll('.aspin')].every(e => { const b = e.getBoundingClientRect(); return b.left > 0 && b.right < innerWidth && b.top > 0 && b.bottom < innerHeight; })"), r); 
    # the map can hear of the taller page late, after it has already moved the pins (with a depth key that stays the same size, or that would set it right)
    await ctx.close(); ctx, pg = await page(b); await lay(pg, A, B); await pg.evaluate("(() => { const s = document.querySelector('#legend').style; s.height = '40px'; s.overflow = 'hidden'; })()"); await pg.tap(box(0)); await pg.set_viewport_size({"width": 390, "height": 601}); await pg.wait_for_timeout(400); await pg.evaluate("(() => { const m = sfcT.map; m.invalidateSize0 = m.invalidateSize; m.invalidateSize = () => m; })()")
    await pg.set_viewport_size({"width": 390, "height": 844}); await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value += '\\n' + t; x.dispatchEvent(new Event('input')); document.activeElement.blur(); }", "N 33°05.000 W 117°50.000"); await pg.wait_for_timeout(300)
    await pg.evaluate("(() => { const m = sfcT.map; delete m.invalidateSize; m.invalidateSize({ debounceMoveend: true }); })()"); await pg.wait_for_timeout(400); r = await pg.evaluate(LOOK, 0); check("and_when_the_map_hears_of_it_late", r["pins"] == 3 and not r["blocked"], r); await ctx.close()

async def red(b):   # Night vision turns white and orange into one red: a doubtful spot's number is black there
    ctx, pg = await page(b, screen="night", nightRed=True); await lay(pg, A)
    c = await pg.evaluate("(() => { const li = document.querySelector('#asList li'); li.classList.add('doubt'); return [document.documentElement.dataset.sd, getComputedStyle(li, '::before').color]; })()"); check("a_doubtful_number_can_be_read_in_night_vision", c == ["nv", "rgb(0, 0, 0)"], c); await ctx.close()

async def written(b):   # every way a list can be written: each spot lands where it says, and a list that can be read two ways says so. (text, the positions or None, hard to read: 1, 0 or None for either)
    ctx, pg = await page(b)
    for i, (text, want, hard) in enumerate((
        ("google.com/maps/place/Reef/@32.7721,-117.3843,17z/data=!3m1!8m2!3d32.7621000!4d-117.3743000", [[32.7621, -117.3743]], 0),
        ("maps.google.com/maps/place/Reef/@32.7721,-117.3843,17z/data=!3m1!8m2!3d32.7621000!4d-117.3743000", [[32.7621, -117.3743]], 0),
        ("https://www.google.com/maps/place/Kelp Edge/@32.7721,-117.3843,17z/data=!3d32.7621!4d-117.3743", [[32.7621, -117.3743]], 0),
        ("Reef https://www.google.com/maps/place/Reef/@32.7721,-117.3843,17z/data=!3m1!8m2!3d32.7621000!4d-117.3743000 good", [[32.7621, -117.3743]], 0),
        ("32 45.123\u00b0 N, 117 22.456\u00b0 W", [[32.75205, -117.374267]], 0),
        ("32 45.123\u00b0N 117 22.456\u00b0W\n32 45.123* 117 22.456*", [[32.75205, -117.374267], [32.75205, -117.374267]], 0),
        ("32 25\u00b0 N 117 22\u00b0 W", [[32.416667, -117.366667]], None),
        ("25 32\u00b045'N 117\u00b022'W 28 ft", [[32.75, -117.366667]], 0),
        ("Reef 28.5 ft: 117.3743\u00b0W 32.7621\u00b0N", [[32.7621, -117.3743]], 0),
        ("Reef 28.5: 117.3743\u00b0W 32.7621\u00b0N", None, 1),
        ("Reef 28.5: -117.3743, 32.7621 m", None, 1),
        ("Reef A\nhttps://www.google.com/maps/search/?api=1&query=32.7621%2C-117.3743\n32.8000, -117.4000", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("A 117 22.456 W, 32 45.123 N\nB 117 30.000 W, 33 10.000 N", [[32.75205, -117.374267], [33.166667, -117.5]], 0),
        ("117 22 27 W 32 45 07 N", [[32.751944, -117.374167]], 0),
        ("117 22.456, 32 45.123, 90 ft", [[32.75205, -117.374267]], 0),
        ("Marker 117 22 32 45.123 N 117 22.456 W", [[32.75205, -117.374267]], 0),
        ("-117.3743;32.7621;28.5\n-117.4000;32.8000;30.5", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("Lon: -117.3743\nLat: 32.7621\nDepth: 28.5\nLon: -117.4000\nLat: 32.8000\nDepth: 30.5", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("Reef B 28.5 ft\nLon: -117.3743\nLat: 32.7621", [[32.7621, -117.3743]], 0),
        ("28.5\n-117.3743\n32.7621", None, 1),
        ("Reef\n118.5 ft\n32.7621\n-117.3743", [[32.7621, -117.3743]], 0),
        ("Reef\n118.5\n32.7621\n-117.3743", None, 1),
        ("Reef;118.5 ft;32.7621;-117.3743", [[32.7621, -117.3743]], 0),
        ("Latitude 32.7621 North\nLongitude 117.3743 West, 28.5 ft", [[32.7621, -117.3743]], 0),
        ("32.7621 deg\n-117.3743, 28.5", [[32.7621, -117.3743]], 0),
        ("32.76\n-117.37, 28.125", None, 1),
        ("32 45 07 117 22 27, 90 ft", [[32.751944, -117.374167]], 0),
        ("32 45 07, 117 22 27", [[32.751944, -117.374167]], 0),
        ("Reef 32 45, 117 22", [[32.75, -117.366667]], 0),
        ("S32 45.123 E117 22.456", None, 1),
        ("S 32.7621 E 117.3743", None, 1),
        ("32.7621, 117.3743 East", None, 1),
        ("32.7621, 117.3743 E.", None, 1),
        ("32.7621, 117.3743 E - reef", None, 1),
        ("117.3743 E, 32.7621 S", None, 1),
        ("Kelp edge S 32 45.123 117 22.456", [[32.75205, -117.374267]], 0),
        ("Kelp edge E 32.7621, -117.3743", [[32.7621, -117.3743]], 0),
        ("-117.3743, 32.7621, 118.5 ft", [[32.7621, -117.3743]], 0),
        ("32.7621, -117.3743 Ft Rosecrans", [[32.7621, -117.3743]], 0),
        ("32.76, -117.37 Ft Rosecrans", [[32.76, -117.37]], 0),
        ("32 45. 123 117 22. 456", [[32.75205, -117.374267]], 0),
        ("32 45, 123 117 22, 456", [[32.75205, -117.374267]], 0),
        ("Reef A; 32.7621; -117.3743; Reef B; 32.8; -117.4", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("Reef;32.7621;-117.3743;nice", [[32.7621, -117.3743]], 0),
        ("Reef;32,7621;-117,3743", [[32.7621, -117.3743]], None),
        ("A 32.7621,-117.3743; B 32.8,-117.4", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("32.7621\n-117.3743\n32.8000\n-117.4000\n32.8500\n-117.4500", [[32.7621, -117.3743], [32.8, -117.4], [32.85, -117.45]], 0),
        ("32.7621\n-117.3743\n28.5\n32.8000\n-117.4000\n30.5", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("32.7621\n-117.3743\n118.5\n32.8000\n-117.4000\n30.5", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("-117.3743\n32.7621\n-117.4000\n32.8000", [[32.7621, -117.3743], [32.8, -117.4]], 0),
        ("32.7621, -117.3743, 90 ft", [[32.7621, -117.3743]], 0),
        ("Reef,32.7621,-117.3743,28.956", [[32.7621, -117.3743]], 0),
        ("https://www.google.com/maps/place/32%C2%B045'43.6%22N+117%C2%B022'27.5%22W/", [[32.762111, -117.374306]], 0),
        ("https://www.google.com/maps/place/32%C2%B045'43.6%22N+117%C2%B022'27.5%22W/@32.7721,-117.3843,17z/data=!3d32.7621!4d-117.3743", [[32.762111, -117.374306]], 0),
        ("-117.3743\n32.7621, 118.5\n-117.4000\n32.8000, 28.5", [[32.7621, -117.3743], [32.8, -117.4]], None),
        ("32.7621;-117.3743;28.5", [[32.7621, -117.3743]], 0),
        ("Reef\n30 58 03\n114 30 28\t28.5", [[30.9675, -114.507778]], 0),
        ("31\u00b035\u203251\u2033N; 119\u00b001\u203231\u2033W 28.5", [[31.5975, -119.025278]], 0),
        ("Spot 117 24 22 50 N, 120 10 51 W", [[24.380556, -120.180833]], 0),
        ("Reef A\n21.67\n-118.79\n33.34\nReef B", None, 1),
        ("Reef 119.5\n34.4972\n-118.1783\nWreck", None, 1),
        ("Ledge 118.5\n32.7621, -117.3743", [[32.7621, -117.3743]], 0),
        ("33.5011, -118.2011\n118, 5/23/23, 6:32", [[33.5011, -118.2011]], 0),
        ("Reef\n33.5011, -118.2011\n118\n5/23/23 6:32", [[33.5011, -118.2011]], 0),
        ("Spot 115 5/23/23\n32 45.123 N 117 22.456 W", [[32.75205, -117.374267]], 0),
        ("Bait 118 lb, 5/28 5:30 AM\n33.5011, -118.2011", [[33.5011, -118.2011]], 0),
        ("A 32.7621, -117.3743\nReef 3Z\u00b045'07\"N 117\u00b022'27\"W 28 ft", [[32.7621, -117.3743]], 0),
        ("A 32.7621, -117.3743\nReef\nLat: 3Z\u00b045'07\"N\nLon: 117\u00b022'27\"W\nDepth: 28 ft", [[32.7621, -117.3743]], 0),
        ("A 32.7621, -117.3743\n\nLon 117 22 27\nDepth 28.5", [[32.7621, -117.3743]], 0),
        ("The 118\n33 21 07 N\n118 22 27 W", [[33.351944, -118.374167]], None),
        ("The 118\n33 21 07 N\n118 22 27 W\n28 ft", [[33.351944, -118.374167]], None),
        ("WPT 118\n33\u00b030'07\"N\n118\u00b012'27\"W\n28 ft", [[33.501944, -118.2075]], 0),
        ("Reef\n118 32 25 07 N\n117 22 27 W", [[32.418611, -117.374167]], None),
        ("Waypoint\t118\t14-MAY-23 10:32:05AM\tUser Waypoint\tN33 30.123 W118 12.345\t-90 ft", [[33.50205, -118.20575]], None),
        ("WPT 118 10/21/20 34-40.158N 117-25.929W", [[34.6693, -117.43215]], None),
        ("118\t14-MAY-21 7:20 PM\t33.690\t-117.245", [[33.69, -117.245]], None),
        ("32 25\u00b0 07 N 117 22\u00b0 27 W", [[32.418611, -117.374167]], None),
        ("33 30\u00b058\"N 118 11'15\"W", [[33.516111, -118.1875]], None),
        ("5/23/23: 117\u00b022'27\"W 32\u00b045'07\"N", [[32.751944, -117.374167]], None),
        ("Mark 22 45 ft 117 22.456 W 32 45.123 N", [[32.75205, -117.374267]], 0),
        ("WP032,46,-116 37.036,34 48.940", None, 1),
        ("Reef\n31\u00b050'22\"N\n116\u00b002'29\"W\n55 ft", [[31.839444, -116.041389]], 0),
        ("Reef\n33.5011\n-118.2011\nKelp 33.6011, -118.3011", [[33.5011, -118.2011], [33.6011, -118.3011]], 0),
        ("Spot 115, 45 ft, 32 45.123 N, 117 22.456 W", [[32.75205, -117.374267]], 0),
        ("32.76, -117.37 m", [[32.76, -117.37]], 0),
        ("32.7 -117.3 fm: 15", [[32.7, -117.3]], 0),
        ("32,7621;-117,3743;28,5", [[32.7621, -117.3743]], 0),
        ("Reef A 117 22.4, 32 45.1\nReef B 117 30.2, 33 10.5\nReef C 118 05.7, 33 20.3", [[32.751667, -117.373333], [33.175, -117.503333], [33.338333, -118.095]], 0),
        ("117\u00b022.4', 32\u00b045.1' Reef A\n117\u00b030.2', 33\u00b010.5' Reef B", [[32.751667, -117.373333], [33.175, -117.503333]], 0),
        ("-117 22.4, 32 45.1\n-117 30.2, 33 10.5", [[32.751667, -117.373333], [33.175, -117.503333]], 0),
        ("117 22.4 W, 32 45.1\n117 30.2 W, 33 10.5", [[32.751667, -117.373333], [33.175, -117.503333]], 0),
        ("117 22.4\n32 45.1\n117 30.2\n33 10.5", [[32.751667, -117.373333], [33.175, -117.503333]], 0),
        ("117 22.4, 32 45.1; 117 30.2, 33 10.5", [[32.751667, -117.373333], [33.175, -117.503333]], 0),
        ("Reef A 117\u00b022'27\", 32\u00b045'07\"\nReef B 117\u00b030'15\", 33\u00b010'20\"", [[32.751944, -117.374167], [33.172222, -117.504167]], 0),
        ("117 22 27, 32 45 07\n117 30 15, 33 10 20", [[32.751944, -117.374167], [33.172222, -117.504167]], 1),
        ("117 22 27\n32 45 07\n117 30 15\n33 10 20", [[32.751944, -117.374167], [33.172222, -117.504167]], 0),
        ("117 22.45\n32 45.1\n117 30.25\n33 10.52", [[32.751667, -117.374167], [33.175333, -117.504167]], 0),
        ("117 22\n32 45\n117 30\n33 10", [[32.75, -117.366667], [33.166667, -117.5]], 0),
        ("117 22.45, 32 45\n117 30, 33 10.52", [[32.75, -117.374167], [33.175333, -117.5]], 1),
        ("A 32.7621, -117.3743\nB 117 22, 32 45\nC 117 30, 33 10", [[32.7621, -117.3743]], 0),
        ("117 deg 22.4 min W, 32 deg 45.1 min N", [[32.751667, -117.373333]], 0),
        ("Reef A: 117 deg 22 min 27 sec W, 32 deg 45 min 07 sec N", [[32.751944, -117.374167]], 0),
        ("Lon - 117 22.4 Lat - 32 45.1", [[32.751667, -117.373333]], 0),
        ("Lon (W) 117 22, Lat (N) 32 45", [[32.75, -117.366667]], 0),
        ("Longitud: 110 22 Latitud: 23 10", [[23.166667, -110.366667]], 0),
        ("117\u00b022.4', 32\u00b045.1'", [[32.751667, -117.373333]], 0),
        ("Reef\n32.76, -117.37 FT ROSECRANS\n33.10, -117.50", [[32.76, -117.37], [33.1, -117.5]], 0),
        ("W117 22.4 N32 45.1 FT ROSECRANS", [[32.751667, -117.373333]], 0),
        ("A 32.7621, -117.3743\nFished 118, 12 W, 28 fish, 5 N", [[32.7621, -117.3743]], 0),
        ("A 32.7621, -117.3743\n118' 10 W, 25 kelp bass, 15 N", [[32.7621, -117.3743]], 0),
        ("A 32.7621, -117.3743\nLong 120 2 min drift, lat 31 4 min", [[32.7621, -117.3743]], 0),
        ("24.47 m\n-110.22\n30.69\n11.93 m\n-109.59\n26.01", [[30.69, -110.22], [26.01, -109.59]], 0),
        ("29.45\n-118.93, 21.02 m", [[29.45, -118.93]], 0),
        ("33 35,52 N, 117 48,918 W; Bait 33\u00b015,721'N, 118\u00b023,849'W", [[33.592, -117.8153], [33.262017, -118.397483]], 0),
        ("A 32.7621, -117.3743\n35.6123, -121.2345, 28.5", [[32.7621, -117.3743]], 0),
        ("A 32.7621, -117.3743\n117 22, 32 45; 117 30, 33 10", [[32.7621, -117.3743]], 0),
        ("A 32.7621, -117.3743\nTide 118 5.2 26 3.1", None, None),
        ("Bank 110 ft 33 25 14.5\n117 22 27.5", [[33.420694, -117.374306]], 0),
        ("Hump 118, 24\u00b045'26.0\"N; 110\u00b044'31.3\"W", [[24.757222, -110.742028]], 0),
        ("Hump 118 33 25.45\n117 22.25, 45 ft", [[33.424167, -117.370833]], 0),
        ("1 Spot 115 25 30.41N\n117 04.88W 5/23/23", [[25.506833, -117.081333]], 0),
        ("121 32\u00b033'58\" N\n117\u00b057'23\" W, 45 ft", [[32.566111, -117.956389]], 0),
        ("WPT 117 33 25 14.5 N\n117 22 41.5 W\nWPT 118 33 25 14.5 N\n117 22 41.5 W", [[33.420694, -117.378194], [33.420694, -117.378194]], 0),
        ("WPT 118 33 25 14.5 N; 117 22 41.5 W", [[33.420694, -117.378194]], 0),
        ("Hump 118 32 24 22,118 40 27 W Depth 167", [[32.406111, -118.674167]], 0),
        ("Hump 118 31-30 20; 118-11 36", [[31.505556, -118.193333]], 0),
        ("Kelp,N34 29 09,W117 23 59,55 Ft", [[34.485833, -117.399875]], 0),
        ("Sounder 117 42.9\n25 37", None, 1),
        ("-117.37, 32.76 m", [[32.76, -117.37]], None),
        ("117 22 27 - 32 45 53, 119 ft 5/23", [[32.764722, -117.374167]], None),
        ("33-50 53\n-119-31 07, 115 m 5/23/23", [[33.848056, -119.518611]], None),
        ("Fish 25, Lat 32 16, Lon 117 21, 58 ft", [[32.266667, -117.35]], None),
        ("3 Hump 118 31 23 58\n-118 32 24\t31 m", [[31.399444, -118.54]], 0),
        ("1 Hump 118 32 34 42\n116 15 28 5/23/23", [[32.578333, -116.257778]], 0),
        )):
        r = (await pg.evaluate("t => sfcT.parseSpots(t)", text))["spots"]; check(f"written_{i + 1}", r and (want is None or [[x["lat"], x["lon"]] for x in r] == want) and (hard is None or all(bool(x["two"]) == bool(hard) for x in r)), (text, r))
    for i, name in enumerate(("Marker 2023-05-14 06:30", "Ledge 24 30", "The 182", "Kelp 28.5")):   # a name over the numbers in a picture: the line it becomes reads the same
        r = await pg.evaluate("t => { const a = sfcT.parseSpots(t), b = sfcT.parseSpots(a.spots.map(x => x.raw).join('\\n')); return [a, b].map(r => r.spots.map(x => [x.lat, x.lon, !!x.two])); }", name + "\n32 45.123 N 117 22.456 W"); check(f"a_picture_line_reads_the_same_{i + 1}", r[0] == r[1] == [[32.75205, -117.374267, False]], (name, r))
    r = await pg.evaluate("t => { const s = performance.now(); sfcT.parseSpots(t); return performance.now() - s; }", "32.76" + " " * 4000 + "x\n32.7621, -117.3743"); check("a_long_gap_is_quick", r < 1000, r)
    await ctx.close()

async def pasted(b):   # lists copied from a page or a note: the names leave out list numbers, web addresses and stray brackets, and the positions stay as they were
    ctx, pg = await page(b); P, W = "32.7621, -117.3743", "https://example.com/a/12"
    for i, (text, want) in enumerate((
        (f"1. ({P}) dive survey ({W}?x=1)", ["dive survey"]), (f"2) Kelp edge {P} https://www.example.org/spots", ["Kelp edge"]), (f"[Pipe end]({W}) {P}", ["Pipe end"]),
        (f"3. Reef (outer, 90 ft) {P}", ["Reef (outer 90 ft)"]), (f"4. Rock pile {P} (example.com/rocks)", ["Rock pile"]), (f"(5) Barge ({P}", ["Barge"]), (f"• Ledge {P} [{W}]", ["Ledge"]),
        (f"1. Kelp edge\n{W}\n{P}\n**2. Pipe end**\nSource: {W}\n32.8650 -117.4042", ["Kelp edge", "Pipe end"]), ("7. Wall https://maps.example.com/?q=32.7621,-117.3743&z=12", ["Wall"]),
        ("Wall https://maps.example.com/place/@32.7621,-117.3743,12z/data", ["Wall"]), (f"{W},32.7621,-117.3743,Kelp edge", ["Kelp edge"]), (f"({W})Wall {P}", ["Wall"]), (f"8. {P} dive survey (https ...", ["dive survey"]),
        (f"Wall maps.app.goo.gl/AbC12 {P}", ["Wall"]), (f"{W},32.7621, -117.3743, 28.5", [""]), ("22.5 https://maps.example.com/?q=32.7621,-117.3743 110.5", [""]),
        (f"182 {P}", [""]), (f"The 182 {P}", ["The 182"]), (f"302. Spot {P}", ["302. Spot"]), (f"9 Mile Bank {P}", ["9 Mile Bank"]), (f"14 Mile #2 {P}", ["14 Mile #2"]), (f"8.5 hump {P}", ["8.5 hump"]), (f"Wall {P} 90: rocks", ["Wall 90 rocks"]),
        (f"WPT 0012, {P}", ["WPT 0012"]), (f"12/22/2026, {P}", [""]), ("https://maps.example.com/place/x/@32.7714,-117.3502,12z/data=!3d32.7621!4d-117.3743 Wall", ["Wall"]),
        # a depth after the numbers is not the end of them
        (f"Wall {P}, 90 ft", ["Wall 90 ft"]), (f"{P}, 90", [""]), ("Wall 32.7621, 117.3743", ["Wall"]), ("Wall 32.76210, -117.37430, 120 ft", ["Wall 120 ft"]),
        ("Wall\n32.7621\n-117.3743, 28.5", ["Wall"]), ("Ledge 28.5\n-117.3743, 32.7621", ["Ledge 28.5"]))):
        r = await pg.evaluate("t => sfcT.parseSpots(t)", text); check(f"pasted_name_{i + 1}", [x["name"] for x in r["spots"]] == want and [r["spots"][0]["lat"], r["spots"][0]["lon"]] == [32.7621, -117.3743] and not r["bad"], (text, r))
    r = await pg.evaluate("t => sfcT.parseSpots(t)", "25 32\u00b045'N 117\u00b022'W 28 ft"); check("a_number_before_the_degrees_is_not_the_latitude", [[x["lat"], x["lon"]] for x in r["spots"]] == [[32.75, -117.366667]], r)
    r = await pg.evaluate("t => { const a = sfcT.parseSpots(t), b = sfcT.parseSpots(a.spots.map(x => x.raw).join('\\n')); return [a, b].map(r => r.spots.map(x => [x.name, x.lat, x.lon])); }", "Kelp 28.5\n-117.3743, 32.7621\nKelp 2026\n32.8650, -117.4042"); check("a_picture_read_again_stays_the_same", r[0] == r[1] == [["Kelp 28.5", 32.7621, -117.3743], ["Kelp 2026", 32.865, -117.4042]], r)
    r = await pg.evaluate("t => sfcT.parseSpots(t)", "32 45. 123 117 22. 456"); check("a_gap_a_picture_leaves_in_a_number_is_still_closed", [[x["lat"], x["lon"]] for x in r["spots"]] == [[32.75205, -117.374267]], r)
    # a line that can be read two ways says so; an ordinary one doesn't
    for i, (text, hard) in enumerate((
        ("28.5, -117.3743, 32.7621", 1), ("32.76, -117.37, 28.5", 0), ("32.7621, -117.3743, 28.5123", 1), ("32.76\n-117.37, 28.5", 1), ("32.7621\n-117.3743, 28.512", 1), (f"{P} to 32.8650, -117.4042", 1), ("32,45 -117,20", 1), ("32.7621 S, 117.3743 E", 1), ("-32.7621, 117.3743", 1),
        ("32.517 N 117.425 W (32\u00b031'1\" N 117\u00b025'30\" W)", 0), ("32.5614, -117.3743 (32\u00b033'41.0\"N 117\u00b022'27.5\"W)", 0), (f"Kelp,32.7621,-117.3743,28.125", 0), ("Kelp 32.7621 -117.3743 30.4801 m", 0), ("Rockpile-32 45.726 117 22.458", 0), ("25\t32 45\t117 22\t28", 1),
        (P, 0), ("32.7621, 117.3743", 0), ("Kelp edge S 32.7621, -117.3743", 0), (f"Wall {P}, 28.5 ft", 0), ("Wall\n32.7621\n-117.3743, 28.5", 0), ("Ledge 28.5\n-117.3743, 32.7621", 0), ("32 45.123 117 22.456, 90 ft", 0), ("N 32°45.123 W 117°22.456", 0),
        ("25. 32 45 117 22 10", 1), ("32 45,2 117 22,4", 1), ("32° 33' 41.9\" N, 117° 24' 12.0\" W", 0), ("32,7621 -117,3743", 0), ("32 45 12 117 22 14", 0), (f"Wall {P} https://maps.example.com/?q=32.7621,-117.3743", 0), ("32-45.123 117-22.456", 0), ("32.7621 -117.3743 E reef", 0))):
        await pg.evaluate("document.querySelector('#asClose').click(); document.querySelector('#mineAdd').click()"); await pg.fill("#asText", text); r = await rows(pg); check(f"read_two_ways_{i + 1}", len(r) == 1 and ("Hard to read" in r[0]["text"]) == bool(hard), (text, hard, r))
    await pg.evaluate("document.querySelector('#asClose').click(); localStorage.removeItem('sfc.marks')"); n = len(await saved(pg))
    async def file(text):
        await pg.evaluate("document.querySelector('#mineAdd').click()")
        async with pg.expect_file_chooser(timeout=8000) as fc: await pg.tap("#asFile")
        await (await fc.value).set_files({"name": "spots.txt", "mimeType": "text/plain", "buffer": text.encode()}); await pg.wait_for_timeout(500)
    odd = f"Wall {P}\nLedge 28.5, -117.3743, 32.7621"
    await file(odd); r = await rows(pg); check("a_text_file_with_such_a_line_is_shown_first", len(await saved(pg)) == n and [("Hard to read" in x["text"]) for x in r] == [False, True], (r, await saved(pg)))
    await pg.evaluate("document.querySelector('#asClose').click()")
    async with pg.expect_file_chooser(timeout=8000) as fc: await pg.evaluate("document.querySelector('#navImport').click()")   # the same from the menu, with a second file after it
    await (await fc.value).set_files([{"name": n2, "mimeType": "text/plain", "buffer": t2.encode()} for n2, t2 in (("one.txt", odd), ("two.txt", "Reef 32.8001, -117.4001"))]); await pg.wait_for_timeout(600)
    r, m = await rows(pg), await saved(pg); check("and_from_the_menu_with_another_file", await pg.is_visible("#asAdd") and len(r) == 2 and [x["name"] for x in m] == ["Reef"], (r, m)); await pg.tap("#asAdd"); await pg.wait_for_timeout(300); check("and_none_is_lost", sorted(x["name"] for x in await saved(pg)) == ["Ledge", "Reef", "Wall"] or len(await saved(pg)) == 3, await saved(pg)); await pg.evaluate("document.querySelector('#asClose').click(); localStorage.removeItem('sfc.marks')")
    await lay(pg, f"1. (32.9001, -117.4501) dive survey ({W})"); await pg.tap("#asAdd"); await pg.wait_for_timeout(200); m = await saved(pg); check("and_is_saved_that_way", m[-1]["name"] == "dive survey", m); await ctx.close()

async def many(b):   # a long pasted list: typing a name stays quick
    ctx, pg = await page(b); await lay(pg, A); await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value = t; x.dispatchEvent(new Event('input', { bubbles: true })); }", "\n".join(f"{32.5 + (i % 100) * .01:.4f} {-117.3 - (i // 100) * .01:.4f}" for i in range(5000)))
    NAME = "() => { const i = document.querySelector('#asList input'), t = []; for (let k = 0; k < 7; k++) { i.value += 'a'; const s = performance.now(); i.dispatchEvent(new Event('input', { bubbles: true })); t.push(performance.now() - s); } return t.sort((a, b) => a - b)[3]; }"
    ms = min([await pg.evaluate(NAME) for _ in range(3)])   # the best of three rounds: the limit is for a computer that isn't doing something else just then
    check("naming_in_a_list_of_5000_is_quick", ms < 40, ms)
    await pg.evaluate("t => { const x = document.querySelector('#asText'); x.value = t; x.dispatchEvent(new Event('input', { bubbles: true })); }", "\n".join([f"{32 + i / 1000:.4f}, -117.3743" for i in range(230)] + ["Ledge 28.5, -117.3743, 32.7621", "33.1000, -117.4000"]))
    r = await pg.evaluate("[document.querySelectorAll('#asList li.doubt').length, document.querySelectorAll('.aspin.doubt').length, document.querySelector('#asList .more').textContent]"); check("one_that_is_hard_to_read_is_always_listed", r == [1, 1, "and 1 more"], r)
    await ctx.close()

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        res = await asyncio.gather(*(f(b) for f in (names, edits, follow, numbers, layout, keyboard, red, pasted, written)), return_exceptions=True)
        res += await asyncio.gather(many(b), return_exceptions=True)   # (on its own: it measures time)
        for f, r in zip(("names", "edits", "follow", "numbers", "layout", "keyboard", "red", "pasted", "written", "many"), res): check(f"{f}_ran", r is None, repr(r))
        gone = [x for x in sent if x[0] != "GET" or any(w in x[1] for w in ("182", "Old%20rock", "Kelp%20edge", "117.374", "22.456"))]
        check("names_and_positions_in_no_request", not [x for x in gone if "/tiles/" not in x[1]], gone[:3]); check("no_errors", not errs, errs[:3]); await b.close()
asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
