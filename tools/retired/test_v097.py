"""v0.9.7: Relief bottom, bottom type, bottom notes, Fit colors, shallow hash, fewer buttons, new name
- a new user gets Relief with the chart hidden (no chart tiles load) and the orange rock off; the key and the Bottom bar start folded
- an existing user (stored version 0.9.6) moves once to Relief with rock off, the key and the Bottom bar folded
- Bottom type from zoom 13: NOAA sample words, kelp, the state's rock as dotted outlines, a key that says where they come from;
  a tap's Bottom line names NOAA's sample or the state's map; the structure layer no longer draws bottom letters
- bottom notes: a spot saved with Mussels becomes a bottom note, shows on its label and in a nearby tap, goes into GPX as
  "Bottom: Mussels." and reads back from it
- Fit colors: the key shows the fitted range close in, and the full scale with it off; shallow water: the key names the hash
- the right side: 4 buttons on a phone (no zoom), ⋯ opens the rest, a tool that's on stays out; zoom stays with a mouse
- the name: Saltwater Dashboard in the title, the header (SD) and the manifest; no page errors (renamed from SCB · SoCal Bight in v0.27.0)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v097.py http://127.0.0.1:8796/
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
QUIET = {"cur": "off", "places": False, "spots": False, "catches": False, "buoys": False, "bait": False, "mpa": False, "fm": False, "cross": False}

async def page(p, state=None, ver="9.9.9", w=390, h=844):
    b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    ctx = await b.new_context(service_workers="block", viewport={"width": w, "height": h}, device_scale_factor=2, is_mobile=w < 600, has_touch=w < 600, timezone_id="America/Los_Angeles")
    await fresh_data(ctx)
    seed = (f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(state))});" if state is not None else "") + \
        (f" localStorage.setItem('sfc.ver', JSON.stringify('{ver}'));" if ver else "") + \
        " localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.test', '1');"
    await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); {seed} }}")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500)
    return b, pg, errs

SHOWN = "() => [...document.querySelectorAll('#tools button')].filter(b => getComputedStyle(b).display !== 'none').map(b => b.id)"

async def run():
    async with async_playwright() as p:
        # ---- a new user (nothing stored)
        b, pg, errs = await page(p, state=None, ver=None)
        st = await pg.evaluate("({ tone: sfcT.S.tone, hard: sfcT.S.hard, legMini: sfcT.S.legMini, fold: sfcT.S.fold, btype: sfcT.S.btype, rfit: sfcT.S.rfit })")
        out["new_user"] = st
        check("new_user_relief_rock_off_folded", st["tone"] == "relief" and st["hard"] is False and st["legMini"] is True and (st["fold"] or {}).get("bottom") is True and st["btype"] and st["rfit"], st)
        await pg.evaluate(VIEW % (32.69, -117.262, 14)); await pg.wait_for_timeout(9000)
        ch = await pg.evaluate("({ onMap: sfcT.map.hasLayer(sfcT.chart), imgs: document.querySelectorAll('.leaflet-chart-pane img').length, rock: sfcT.map.hasLayer(sfcT.rockL) })")
        check("relief_hides_chart_and_downloads_none", not ch["onMap"] and ch["imgs"] == 0 and not ch["rock"], ch)
        tools = await pg.evaluate(SHOWN); out["tools_new"] = tools
        zoom = await pg.evaluate("getComputedStyle(document.querySelector('.leaflet-control-zoom')).display")
        check("phone_four_buttons_no_zoom", tools == ["btnLocate", "btnMore", "btnSpot", "btnCatch"] and zoom == "none", [tools, zoom])
        await pg.click("#btnMore"); await pg.wait_for_timeout(500)
        t2 = await pg.evaluate(SHOWN); check("more_opens_the_rest", t2 == ["btnLocate", "btnMore", "btnCross", "btnCur", "btnRuler", "btnTrack", "btnSpot", "btnCatch"], t2)
        await pg.click("#btnMore"); await pg.wait_for_timeout(300)
        await pg.evaluate("sfcT.S.cross = true; document.querySelector('#btnCross').click()"); await pg.wait_for_timeout(500)
        t3 = await pg.evaluate("({ shown: (" + SHOWN + ")(), cross: sfcT.S.cross })")
        check("a_tool_thats_on_stays_out", "btnCross" in t3["shown"] or not t3["cross"], t3)
        if t3["cross"]: await pg.evaluate("document.querySelector('#btnCross').click()")
        # bottom type close in
        words = await pg.evaluate("({ w: [...document.querySelectorAll('.btw')].map(e => e.textContent), kelp: document.querySelectorAll('.kg').length, area: [...document.querySelectorAll('.bta')].map(e => e.textContent), hatch: sfcT.map.hasLayer(sfcT.btHatchL), letters: document.querySelectorAll('.bs').length })")
        out["words"] = {k: (v[:12] if isinstance(v, list) else v) for k, v in words.items()}
        check("bottom_words_kelp_and_rock_dots", len(words["w"]) >= 4 and any("Rock" in x for x in words["w"]) and words["kelp"] > 0 and words["hatch"], words)
        await pg.click("#legend"); await pg.wait_for_timeout(600)
        key = await pg.evaluate("document.querySelector('#legend').innerText")
        out["key"] = key
        check("key_names_sources_and_fit", "USGS bottom samples" in key and "state map" in key and "fit to view" in key, key)
        await pg.click("#legend"); await pg.wait_for_timeout(300)
        rd = await pg.evaluate("sfcT.bottomAt(32.6905, -117.2585)")
        out["tap_bottom"] = rd
        check("tap_says_whats_on_the_bottom", ("NOAA chart sample" in rd or "USGS seafloor sample" in rd or "seafloor map" in rd) and "checking" not in rd, rd)
        # Fit colors off: the full scale
        await pg.evaluate("document.querySelector('#lFit').click()"); await pg.wait_for_timeout(1500)
        k2 = await pg.evaluate("({ t: document.querySelector('#legend .lt').textContent, fit: sfcT.RFIT })")
        check("fit_off_full_scale", "fit to view" not in k2["t"] and k2["fit"] is None, k2)
        await pg.evaluate("document.querySelector('#lFit').click()"); await pg.wait_for_timeout(1200)
        # shallow-water hash
        await pg.evaluate("document.querySelector('#dShallow').click()"); await pg.wait_for_timeout(1200)
        k3 = await pg.evaluate("document.querySelector('#legend').innerText")
        check("shallow_hash_in_key", "red hash: under 10 ft" in k3, k3)
        await pg.evaluate("document.querySelector('#dShallow').click()")
        # a bottom note
        await pg.evaluate("document.querySelector('#btnSpot').click()"); await pg.wait_for_timeout(1500)
        await pg.fill("#sfName", "Seal Rock"); await pg.click("#sfBot [data-b=mussels]"); await pg.wait_for_timeout(200)
        ty = await pg.evaluate("document.querySelector('#sfType button.on') && document.querySelector('#sfType button.on').dataset.t")
        await pg.click("#sfSave"); await pg.wait_for_timeout(800)
        mk = await pg.evaluate("JSON.parse(JSON.stringify(sfcT.marks[sfcT.marks.length - 1]))")
        out["mark"] = mk
        check("mussels_makes_a_bottom_note", ty == "bottom" and mk.get("type") == "bottom" and mk.get("bot") == ["mussels"], [ty, mk])
        lbl = await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip')].map(e => e.textContent).filter(t => t.includes('Seal Rock'))")
        check("note_on_the_label", any("Mussels" in t for t in lbl), lbl)
        near = await pg.evaluate(f"sfcT.bottomAt({mk['lat'] + 0.0002}, {mk['lon']})")
        check("tap_near_note", "your note: mussels" in near, near)
        gpx = await pg.evaluate("sfcT.plotterFile('gpx')")
        back = await pg.evaluate("sfcT.splitBot('Bottom: Mussels. Big ones at low tide')")
        check("gpx_carries_and_reads_back", "<desc>Bottom: Mussels.</desc>" in gpx and back == {"bot": ["mussels"], "note": "Big ones at low tide"}, [gpx[-400:], back])
        # the name
        # v0.28.0, the Pelagic look (Kyle, Dec 12): on a phone the orange bar and SD in Oswald Bold; the full name from tablet width
        await pg.evaluate("document.fonts.ready")
        nm = await pg.evaluate("""(() => { const q = s => document.querySelector(s), cs = s => getComputedStyle(q(s)), r = q('.pbar').getBoundingClientRect();
          return { title: document.title, label: q('.brand .pname').getAttribute('aria-label'), role: q('.brand .pname').tagName,
            mark: q('.psd').innerText, full: cs('.pfull').display, bar: [Math.round(r.width), Math.round(r.height), cs('.pbar').backgroundColor],
            font: cs('.psd').fontFamily, weight: cs('.psd').fontWeight, color: cs('.psd').color, w: innerWidth,
            oswald: [...document.fonts].some(f => /Oswald/.test(f.family) && f.weight === '700' && f.status === 'loaded'),
            fonts: performance.getEntriesByType('resource').map(e => e.name).filter(u => /woff2|fonts\\.(googleapis|gstatic)/.test(u)) }; })()""")
        nm["mf"] = await pg.evaluate("fetch('manifest.webmanifest').then(r => r.json()).then(m => m.name)")
        check("renamed", nm["title"] == "Saltwater Dashboard" and nm["label"] == "Saltwater Dashboard Home" and nm["role"] == "BUTTON" and nm["mf"] == "Saltwater Dashboard", nm)   # v0.29: the name is the Home button
        check("pelagic_mark_on_a_phone", nm["w"] <= 480 and nm["mark"] == "SD" and nm["full"] == "none" and nm["bar"] == [4, 26, "rgb(190, 84, 49)"]
              and nm["font"].strip('"').startswith("Oswald") and nm["weight"] == "700" and nm["color"] == "rgb(250, 246, 238)", nm)   # (v0.35: the printmaker Day: bone on the indigo bar, a terracotta bar)
        check("pelagic_font_is_the_apps_own", nm["oswald"] and all("/fonts/oswald-latin-" in u and "googleapis" not in u and "gstatic" not in u for u in nm["fonts"]), nm["fonts"])
        await pg.set_viewport_size({"width": 820, "height": 1100})
        wide = await pg.evaluate("""(() => { const cs = s => getComputedStyle(document.querySelector(s)), r = document.querySelector('.pbar').getBoundingClientRect();
          return { full: cs('.pfull').display, sd: cs('.psd').display, text: document.querySelector('.pfull').innerText.replace(/\\s+/g, ' ').trim(), bar: [Math.round(r.width), Math.round(r.height)],
            top: cs('.pfull b').color, sub: cs('.pfull small').color }; })()""")
        check("pelagic_full_name_from_tablet_width", wide["full"] == "flex" and wide["sd"] == "none" and wide["text"] == "SALTWATER DASHBOARD" and wide["bar"] == [5, 40]
              and wide["top"] == "rgb(250, 246, 238)" and wide["sub"] == "rgb(229, 138, 102)", wide)
        await pg.set_viewport_size({"width": nm["w"], "height": 844})
        check("no_page_errors_new_user", not errs, errs)
        await b.close()

        # ---- an existing 0.9.6 user moves once
        b, pg, errs = await page(p, state={**QUIET, "mode": "gray", "tone": "color", "hard": True, "legMini": False, "fold": {}}, ver="0.9.6")
        mg = await pg.evaluate("({ tone: sfcT.S.tone, hard: sfcT.S.hard, legMini: sfcT.S.legMini, fold: sfcT.S.fold, ver: JSON.parse(localStorage.getItem('sfc.ver')) })")
        out["migrated"] = mg
        check("existing_user_moves_once", mg["tone"] == "relief" and mg["hard"] is False and mg["legMini"] is True and mg["fold"].get("bottom") is True and mg["ver"] not in ("0.9.6", None), mg)   # the stored version moves on to the current one
        await pg.evaluate("document.querySelector('#botStyle [data-tone=color]').click()"); await pg.wait_for_timeout(300)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1200)
        again = await pg.evaluate("sfcT.S.tone")
        check("migration_only_once", again == "color", again)
        check("no_page_errors_migrated", not errs, errs)
        await b.close()

        # ---- a computer keeps the zoom buttons; a closed side panel is just its tabs
        b, pg, errs = await page(p, state={**QUIET, "mode": "gray"}, w=1280, h=800)
        d = await pg.evaluate("({ zoom: getComputedStyle(document.querySelector('.leaflet-control-zoom')).display, sheet: document.querySelector('#sheet').getBoundingClientRect().height, state: document.querySelector('#sheet').dataset.state })")
        out["desktop"] = d
        check("desktop_zoom_and_slim_closed_panel", d["zoom"] != "none" and (d["state"] != "closed" or d["sheet"] < 140), d)
        check("no_page_errors_desktop", not errs, errs)
        await b.close()
    for k, v in out.items(): print(k, v if isinstance(v, str) else json.dumps(v)[:300])
    print("FAILS:", fails if fails else "none"); sys.exit(1 if fails else 0)

asyncio.run(run())
