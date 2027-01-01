"""A backup brings back every spot in it, once (Dec 28, 2026).
A reef and a hazard saved at one position under one name were taken for the same spot: only the first came back, and the message said "duplicates
skipped". Every spot here is invented.
    python3 tools/run_gate.py --only test_restore_spots.py"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
passes, fails = 0, []
def check(name, ok, info=""):
    global passes
    if ok: passes += 1; print("PASS", name, flush=True)
    else: fails.append(name); print("FAIL", name + ":", json.dumps(info, default=str)[:700], flush=True)
def spot(name, type, sec, lat=32.81, **k): return {"name": name, "lat": lat, "lon": -117.35, "type": type, "t": f"2026-11-02T15:00:{sec:02d}.000Z", **k}
REEF, HAZARD = spot("Gull Rock", "reef", 1), spot("Gull Rock", "hazard", 9, note="Awash at low tide")
no = lambda m, *ks: {k: v for k, v in m.items() if k not in ks}
key = lambda l: sorted((m["name"], m["type"], m["t"]) for m in l)
PHONE = dict(REEF, id="m0123456789a")
DANGER = dict(HAZARD, t=PHONE["t"], id="m0123456789ax2")
CASES = [
    ("partial_nearby", [PHONE], [dict(DANGER, lat=32.810001)], [PHONE, dict(DANGER, lat=32.810001)]),
    ("partial_reef", [PHONE], [DANGER], [PHONE, DANGER]),
    ("partial_hazard", [DANGER], [PHONE], [DANGER, PHONE]),
    ("partial_renamed", [dict(PHONE, name="Cove")], [DANGER], [dict(PHONE, name="Cove"), DANGER]),
    ("edited_same_id", [dict(PHONE, type="wreck")], [PHONE], [dict(PHONE, type="wreck")]),   # what's on the phone, what's in the file, what's there after it
    ("an_empty_phone_gets_both", [], [REEF, HAZARD], [REEF, HAZARD]),
    ("in_either_order", [], [HAZARD, REEF], [REEF, HAZARD]),
    ("the_one_that_is_missing_comes_back", [REEF], [REEF, HAZARD], [REEF, HAZARD]),
    ("undated_hazard_beside_dated_reef", [REEF], [no(HAZARD, "t")], [REEF, {**HAZARD, "t": ""}]),
    ("undated_reef_matches_dated_reef", [REEF], [no(REEF, "t")], [REEF]),
    ("also_when_the_file_holds_only_that_one", [REEF], [HAZARD], [REEF, HAZARD]),
    ("both_there_already", [REEF, HAZARD], [HAZARD, REEF], [REEF, HAZARD]),
    ("renamed_since", [{**REEF, "name": "Cormorant"}], [REEF], [{**REEF, "name": "Cormorant"}]),
    ("another_icon_since", [{**REEF, "type": "wreck"}], [REEF], [{**REEF, "type": "wreck"}]),
    ("both_changed_since", [{**REEF, "name": "Cormorant", "type": "wreck"}, HAZARD], [HAZARD, REEF], [{**REEF, "name": "Cormorant", "type": "wreck"}, HAZARD]),
    ("the_reef_renamed_as_the_hazard_was_added", [{**REEF, "name": "Cormorant"}], [REEF, HAZARD], [{**REEF, "name": "Cormorant"}, HAZARD]),
    ("the_same_one_saved_again_from_a_share", [spot("Gull Rock", "reef", 40)], [REEF], [spot("Gull Rock", "reef", 40)]),
    ("both_saved_in_one_moment_and_the_reef_again_on_the_phone", [spot("Gull Rock", "reef", 40)], [spot("Gull Rock", "reef", 5), spot("Gull Rock", "hazard", 5)], [spot("Gull Rock", "reef", 40), spot("Gull Rock", "hazard", 5)]),
    ("the_same_with_the_hazard_first", [spot("Gull Rock", "reef", 40)], [spot("Gull Rock", "hazard", 5), spot("Gull Rock", "reef", 5)], [spot("Gull Rock", "reef", 40), spot("Gull Rock", "hazard", 5)]),
    ("three_icons_saved_in_one_moment", [spot("Gull Rock", "wreck", 5)], [spot("Gull Rock", "reef", 5), spot("Gull Rock", "hazard", 5), spot("Gull Rock", "wreck", 5)], [spot("Gull Rock", t, 5) for t in ("reef", "hazard", "wreck")]),
    ("an_old_file_with_no_time_or_icon", [REEF], [no(REEF, "t", "type")], [REEF]),
    ("one_with_no_name", [REEF], [no(REEF, "name", "t")], [REEF]),
    ("no_name_beside_a_named_one_in_the_file", [], [no(HAZARD, "name", "note"), REEF], [REEF]),
    ("one_written_twice_in_the_file", [], [REEF, REEF], [REEF]),
    # a spot's permanent id: worked out from its place and moment, so of two saved in one moment either can have the plain one, depending on the phone
    ("moved_since", [spot("Gull Rock", "reef", 1, lat=32.9, id="m0123456789a")], [{**REEF, "id": "m0123456789a"}, HAZARD], [spot("Gull Rock", "reef", 1, lat=32.9), HAZARD]),
    ("one_id_for_another_spot_on_the_other_phone", [spot("Gull Rock", "reef", 5, id="m0123456789a")], [spot("Gull Rock", "hazard", 5, id="m0123456789a"), spot("Gull Rock", "reef", 5, id="m0123456789ax2")], [spot("Gull Rock", "reef", 5), spot("Gull Rock", "hazard", 5)]),
    ("two_names_at_one_position_saved_in_one_moment", [], [REEF, spot("Tin Can", "reef", 1)], [REEF, spot("Tin Can", "reef", 1)]),
]

BAY, BAY_HAZARD = spot("Bay", "pin", 1), spot("Bay", "hazard", 20)
UNDO = [   # what's on the phone (its first row is deleted), what the other window restores, what's there after Undo
    ("beside_a_hazard_of_the_same_name", [BAY], [BAY_HAZARD], [BAY, BAY_HAZARD]),
    ("when_it_is_back_itself", [BAY], [BAY], [BAY]),
    ("when_it_is_back_with_a_hazard", [BAY], [BAY, BAY_HAZARD], [BAY, BAY_HAZARD]),
    ("when_it_is_back_under_its_old_name", [{**BAY, "name": "Cove"}], [BAY], [BAY]),
    ("of_one_of_two_alike", [BAY, BAY], [], [BAY, BAY]),
]


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles", service_workers="block"); errs = []
        seed = {"sfc.test": "1", "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.ver": '"9.9.9"', "sfc.state": json.dumps({"port": 0, "screen": "day"})}
        await ctx.add_init_script(f"try {{ for (const [k, v] of Object.entries({json.dumps(seed)})) if (!localStorage.getItem(k)) localStorage.setItem(k, v); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.lastBackup', String(Date.now())); }} catch (e) {{}}")
        await ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        async def opened(): await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
        async def restore(marks): await pg.evaluate("async t => { await sfcT.imp.restore(t); }", json.dumps({"app": "socal-fish-charts", "v": 1, "marks": marks})); await pg.wait_for_timeout(200); return await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')")
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await opened()
        # One waypoint can mark both fishing ground and a hazard. GPX has no permanent app IDs.
        def waypoint(name, symbol, lat="32.810000"):
            return f'<wpt lat="{lat}" lon="-117.35"><name>{name}</name><sym>{symbol}</sym></wpt>'
        reef = waypoint("Shelf", "Reef")
        gpx = ('<gpx version="1.1" creator="test">' + reef + waypoint("Shelf", "Danger Area")
               + waypoint("Edge", "Reef", "32.8100002") + reef + waypoint("", "Kelp") + '</gpx>')

        async def read_gpx(data=gpx):
            await pg.evaluate("text => sfcT.imp.gpx(text)", data)
            return await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')"), await pg.text_content("#toast")

        first, said = await read_gpx()
        check("gpx_keeps_both_icons_and_both_names_at_one_position",
              [(m["name"], m["type"]) for m in first] == [("Shelf", "reef"), ("Shelf", "hazard"), ("Edge", "reef"), ("Imported 4", "kelp")]
              and all(m["lat"] == 32.81 and m["lon"] == -117.35 for m in first), first)
        check("gpx_counts_only_the_exact_repeat", "Added 4 spots" in said and "1 already here" in said, said)
        check("gpx_ids_are_distinct", len({m.get("id") for m in first if m.get("id")}) == 4, first)
        await pg.reload(wait_until="domcontentloaded"); await opened()
        again, said = await read_gpx()
        check("gpx_repeat_after_reopen_preserves_every_id_and_unnamed_mark",
              again == first and "already here (5)" in said, [again, said])
        # A real name can be the same as a label made up for an unnamed point.
        async def set_marks(items):
            await pg.evaluate("x => localStorage.setItem('sfc.marks', JSON.stringify(x))", items)
            await pg.reload(wait_until="domcontentloaded"); await opened()

        async def import_pair(label, names):
            await set_marks([])
            def file(*values):
                pts = ''.join(waypoint(n, "Reef").replace("<name>", "<time>2026-12-11T19:00:00Z</time><name>") for n in values)
                return f'<gpx version="1.1" creator="test">{pts}</gpx>'
            for n in names:
                await read_gpx(file(n))
                await pg.reload(wait_until="domcontentloaded"); await opened()
            saved = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks'))")
            check(label + "_both_saved", [m["name"] for m in saved] == [n or f"Imported {i+1}" for i, n in enumerate(names)]
                  and len({m.get("id") for m in saved}) == 2, saved)
            again, said = await read_gpx(file(*reversed(names)))
            check(label + "_both_repeats", again == saved and "already here (2)" in said, [again, said])
            exported = await pg.evaluate("sfcT.plotterFile('gpx')")
            again, said = await read_gpx(exported)
            check(label + "_own_gpx_repeats", again == saved and "already here (2)" in said, [again, said])
            for part, initial in (("empty", []), ("first", saved[:1]), ("last", saved[1:])):
                await set_marks(initial)
                restored = await restore(saved)
                again, said = await read_gpx(file(*names))
                check(label + "_restore_" + part,
                      len(restored) == 2 and {m["id"] for m in restored} == {m["id"] for m in saved}
                      and again == restored and "already here (2)" in said, [restored, again, said])

        await import_pair("literal_first", ["Imported 42", ""])
        await import_pair("unnamed_first", ["", "Imported 1"])
        for name, have, file, want in CASES:
            await pg.evaluate("m => { for (const k of Object.keys(localStorage)) if (k.startsWith('sfc.gone.')) localStorage.removeItem(k); localStorage.setItem('sfc.marks', JSON.stringify(m)); }", have); await pg.reload(wait_until="domcontentloaded"); await opened()
            got = await restore(file); said = await pg.evaluate("document.querySelector('#toast').textContent"); check(name, key(got) == key(want), key(got))
            n = len(want) - len(have); check(f"{name}_and_the_message_counts_them", f"Restored {n} mark" in said or (n == 0 and "0 marks" in said), said)
            if any(m.get("note") for m in want): check(f"{name}_with_its_note", any(m.get("note") == HAZARD["note"] for m in got), got)
            again = await restore(file); check(f"{name}_and_nothing_is_doubled_the_second_time", key(again) == key(got), key(again))
            if name.startswith("partial_"):
                check(f"{name}_second_restore_counts_zero", "0 marks" in await pg.locator("#toast").inner_text())
                need = {m["id"]: (m["type"], m.get("note"), m["lat"], m["lon"]) for m in want}
                for stage, rows in (("first", got), ("again", again)):
                    check(f"{name}_{stage}_ids_and_note", len(rows) == len(need) and
                          {m.get("id"): (m["type"], m.get("note"), m["lat"], m["lon"]) for m in rows} == need, rows)
        # Undo in one window, a backup restored in another meanwhile: Undo asks whether the deleted spot itself is back, not one like it
        for name, have, file, want in UNDO:
            await pg.evaluate("m => { for (const k of Object.keys(localStorage)) if (k.startsWith('sfc.gone.')) localStorage.removeItem(k); localStorage.setItem('sfc.marks', JSON.stringify(m)); }", have)
            await pg.reload(wait_until="domcontentloaded"); await opened(); other = await ctx.new_page(); other.on("pageerror", lambda e: errs.append(str(e)[:300])); await other.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await other.wait_for_selector("body[data-ready='1']", timeout=60000); await other.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#markList [data-del]').click()")
            await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click()
            await pg.wait_for_selector("#toast:not([hidden]) .undo")
            mid = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')"); check(f"undo_{name}_one_is_deleted", len(mid) == len(have) - 1, key(mid))
            await other.evaluate("async t => { await sfcT.imp.restore(t); }", json.dumps({"app": "socal-fish-charts", "v": 1, "marks": file})); await other.wait_for_timeout(200)
            await pg.evaluate("document.querySelector('#toast .undo').click()"); await pg.wait_for_timeout(300); got = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')"); check(f"undo_{name}", key(got) == key(want), key(got)); await other.close()
        check("no_page_errors", not errs, errs); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
