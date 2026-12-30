"""v0.6.1 phone test: labels when zoomed in (spots with depth, wrecks/reefs say what they are, bottom samples spelled out, rock labels), Other… fish in the catch log, rockfish rule text."""
import asyncio, json, sys
from playwright.async_api import async_playwright
from target_species import enable_targets
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8791/index.html"
OUT = "/tmp/v03test"
async def view(pg, lat, lon, z):
    await pg.evaluate("([lat,lon,z]) => window.dispatchEvent(new CustomEvent('sfc-test-view', {detail:{lat,lon,z}}))", [lat, lon, z])
async def run():
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                  geolocation={"latitude": 32.835, "longitude": -117.29, "accuracy": 6}, permissions=["geolocation"], timezone_id="America/Los_Angeles")
        pg = await ctx.new_page(); pg.set_default_timeout(15000); errs = []
        pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
        pg.on("console", lambda m: errs.append(m.type + ": " + m.text) if m.type == "error" else None)
        await enable_targets(pg)
        await pg.goto(URL, wait_until="domcontentloaded", timeout=45000); await pg.wait_for_timeout(5000)
        try:
            # spots: name only at 11, name + depth at 13
            await view(pg, 33.325, -117.52833, 11); await pg.wait_for_timeout(1500)
            out["spot_z11"] = await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip.lbl')].map(t=>t.textContent).filter(t=>/Pendleton/.test(t))")
            await view(pg, 33.325, -117.52833, 13); await pg.wait_for_timeout(1500)
            out["spot_z13"] = await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip.lbl')].map(t=>t.textContent).filter(t=>/Pendleton/.test(t))")
            # rocks & structure view
            await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(300)
            await pg.click("#presets [data-preset=rocks]"); await pg.wait_for_timeout(300)
            await pg.click("#sheetClose"); await pg.wait_for_timeout(300)
            # wreck/reef labels at 13 off Huntington (named reef wrecks + unnamed ones)
            await view(pg, 33.35, -117.99, 13); await pg.wait_for_timeout(2500)
            out["stk_labels_z13"] = await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip.lbl')].map(t=>t.textContent).filter(t=>/Wreck|reef|Golden|Jennifer|Renegade|Unity|Reuben/.test(t)).slice(0,8)")
            # bottom samples: letters at 13, words at 14 (La Jolla / Dana Point)
            await view(pg, 33.452, -117.712, 13); await pg.wait_for_timeout(2500)
            out["bs_letters_z13"] = await pg.evaluate("[...document.querySelectorAll('.bs:not(.wide)')].map(e=>e.textContent).slice(0,8)")
            await view(pg, 33.452, -117.712, 14); await pg.wait_for_timeout(2500)
            out["bs_words_z14"] = await pg.evaluate("[...document.querySelectorAll('.bs.wide')].map(e=>e.textContent).slice(0,8)")
            await pg.screenshot(path=f"{OUT}/u_words_z14.png")
            # rock labels at 15 near Point Loma kelp / La Jolla
            for (la, lo) in ((32.693, -117.257), (32.6707, -117.2817), (33.72, -118.27), (32.85, -117.28), (33.46, -117.715)):
                await view(pg, la, lo, 15); await pg.wait_for_timeout(2500)
                lab = await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip.lbl.sm')].map(t=>t.textContent).slice(0,6)")
                if lab: out["rock_labels_z15"] = lab; out["rock_where"] = [la, lo]; break
            await pg.screenshot(path=f"{OUT}/v_rocks_z15.png")
            # rockfish tip
            await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(300)
            await pg.click("#presets [data-preset=rockfish]"); await pg.wait_for_timeout(300)
            out["tip_rockfish"] = (await pg.text_content("#tip"))[-330:]
            await pg.click("#sheetClose"); await pg.wait_for_timeout(300)
            # catch log: Other… chip
            await view(pg, 32.835, -117.29, 13); await pg.wait_for_timeout(1500)
            await pg.evaluate("const r = document.querySelector('#readout'); if (!r.hidden) r.querySelector('.x').click()")
            await pg.click("#btnCatch"); await pg.wait_for_selector("#logForm:not([hidden])")
            out["chips"] = await pg.evaluate("[...document.querySelectorAll('#lfSpecies button')].map(b=>b.textContent)")
            out["other_hidden_start"] = await pg.evaluate("document.querySelector('#lfOther').hidden")
            await pg.click("#lfSpecies [data-other]"); await pg.wait_for_timeout(200)
            out["other_visible_after_tap"] = await pg.evaluate("!document.querySelector('#lfOther').hidden && document.activeElement.id")
            # empty Other → save blocked with a hint
            await pg.click("#lfSave"); await pg.wait_for_timeout(500)
            out["empty_other_toast"] = await pg.text_content("#toast")
            out["form_still_open"] = await pg.evaluate("!document.querySelector('#logForm').hidden")
            await pg.fill("#lfOther", "opaleye"); await pg.wait_for_timeout(200)
            out["other_on"] = await pg.evaluate("document.querySelector('#lfSpecies [data-other]').classList.contains('on')")
            await pg.screenshot(path=f"{OUT}/w_other_fish.png")
            for _ in range(30):
                if "Tide" in (await pg.inner_text("#lfCond")): break
                await pg.wait_for_timeout(400)
            await pg.click("#lfSave"); await pg.wait_for_timeout(1500)
            out["save_toast"] = await pg.text_content("#toast")
            # next time Opaleye is its own button; typing "BONITO" maps to Bonito
            await pg.click("#btnCatch"); await pg.wait_for_selector("#logForm:not([hidden])")
            out["chips_next"] = await pg.evaluate("[...document.querySelectorAll('#lfSpecies button')].map(b=>b.textContent).slice(-4)")
            out["preselected"] = await pg.evaluate("(document.querySelector('#lfSpecies button.on')||{}).textContent")
            await pg.click("#lfSpecies [data-other]"); await pg.fill("#lfOther", "BONITO"); await pg.wait_for_timeout(200)
            out["bonito_maps"] = await pg.evaluate("[(document.querySelector('#lfSpecies button.on')||{}).textContent, document.querySelector('#lfSpecies [data-other]').classList.contains('on')]")
            await pg.click("#lfSpecies [data-s='Halibut']"); await pg.wait_for_timeout(200)
            out["halibut_hides_other"] = await pg.evaluate("document.querySelector('#lfOther').hidden")
            await pg.click("#lfClose")
        except Exception as e:
            out["FAILED"] = str(e).split("\n")[0]; await pg.screenshot(path=f"{OUT}/zz_fail8.png")
        out["errors"] = errs
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
asyncio.run(run())
