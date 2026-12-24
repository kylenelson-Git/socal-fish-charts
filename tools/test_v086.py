"""v0.8.6: bring your spots from Navionics
- Mine has a "Bring your spots from Navionics" box (open while you have few spots) with the steps and a Choose the files button
- several GPX files can be picked at once; Navionics' files (tools/samples) come in with names, notes (desc or cmt), dates and
  icons; routes and tracks too; the toast says how many came from Navionics
- importing the same files again adds nothing and says so
- notes show under the spot's name in Mine and when the spot is tapped on the map, and go out again in Send to plotter
- on an iPhone the file picker isn't limited to file types (Safari can grey out .gpx files)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v086.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
SAMPLES = pathlib.Path(__file__).resolve().parent / "samples"
FILES = [str(SAMPLES / "navionics-markers.gpx"), str(SAMPLES / "navionics-tracks.gpx")]
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        async def page(ua=None):
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", accept_downloads=True, **({"user_agent": ua} if ua else {}))
            await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
            pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
            pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1200)
            await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'"); await pg.wait_for_timeout(500)
            return pg, errs
        pg, errs = await page()
        box = await pg.evaluate("({ open: document.querySelector('#navBox').open, text: document.querySelector('#navBox').innerText })")
        check("navionics_box_open_with_steps", box["open"] and "Menu › Markers" in box["text"] and "Share" in box["text"] and "Choose the files" in box["text"], box["text"][:200])
        async with pg.expect_file_chooser() as fc: await pg.click("#navImport")
        chooser = await fc.value
        check("picks_several", chooser.is_multiple())
        await chooser.set_files(FILES); await pg.wait_for_timeout(1500)
        st = await pg.evaluate("(async () => ({ marks: JSON.parse(localStorage.getItem('sfc.marks') || '[]'), routes: JSON.parse(localStorage.getItem('sfc.routes') || '[]'), tracks: await new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onerror = () => r([]); q.onsuccess = () => { const g = q.result.transaction('tracks').objectStore('tracks').getAll(); g.onsuccess = () => { q.result.close(); r(g.result); }; }; }) }))()")
        m = {x["name"]: x for x in st["marks"]}; out["marks"] = st["marks"]
        check("spots_routes_tracks_in", len(st["marks"]) == 3 and len(st["routes"]) == 1 and len(st["tracks"]) == 1, {k: len(v) for k, v in st.items()})
        check("names_notes_dates_icons", m["Yellowtail pile"]["note"] == "Yellows on the yoyo, 45 ft, 6/12" and m["Kelp edge"]["note"] == "Calicos on the outside edge" and "note" not in m["Wreck 9"]
              and m["Yellowtail pile"]["t"].startswith("2026-06-12T13:05") and m["Yellowtail pile"]["type"] == "fish" and m["Wreck 9"]["type"] == "wreck", m)
        # again: nothing new
        async with pg.expect_file_chooser() as fc: await pg.click("#navImport")
        await (await fc.value).set_files(FILES[:1]); await pg.wait_for_timeout(1200)
        toast = await pg.text_content("#toast"); n2 = await pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks')).length")
        check("reimport_adds_nothing", n2 == 3 and "already here" in toast, (n2, toast))
        # notes in the list and on the map
        li = await pg.inner_text("#markList")
        check("note_in_list", "Yellows on the yoyo" in li, li[:200])
        await pg.evaluate("document.querySelector('#sheetClose').click()"); await pg.wait_for_timeout(400)
        await pg.evaluate("window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: 32.866667, lon: -117.283333, z: 14}}))"); await pg.wait_for_timeout(1500)
        await pg.click(".mk.fish"); await pg.wait_for_timeout(800)
        ro = await pg.inner_text("#readout")
        check("note_on_tap", "Yellowtail pile" in ro and "Yellows on the yoyo" in ro, ro[:200])
        # Send to plotter carries the notes
        await pg.evaluate("document.querySelector('#readout .x, #readout [data-close], #roClose') && document.querySelector('#readout .x, #readout [data-close], #roClose').click()")
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(400); await pg.click("#gpxBtn"); await pg.wait_for_timeout(300)
        async with pg.expect_download() as dl: await pg.click("#plotGpx")
        gpx = open(await (await dl.value).path(), encoding="utf-8").read()
        check("notes_go_out_again", "<desc>Yellows on the yoyo, 45 ft, 6/12</desc>" in gpx and "<desc>Calicos on the outside edge</desc>" in gpx)
        check("no_errors", not errs, errs[:3]); await pg.context.close()

        # iPhone: any file can be picked
        pg, errs = await page("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1")
        async with pg.expect_file_chooser() as fc: await pg.click("#navImport")
        acc = await (await fc.value).element.get_attribute("accept")
        check("iphone_any_file", not acc, acc)
        await b.close()
    print(json.dumps({k: v for k, v in out.items() if k != "marks"}, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
