"""v0.9.4: Coronado Islands marks, every public spot checked against NOAA's depth survey, a slimmer bottom panel
- new marks: Pukey Point, Middle Grounds, Ribbon Kelp, South Kelp Ridge, the Rockpile (public numbers, flagged approximate) and
  the 371; all south of the treaty line, so the readout and the plan say Mexican waters
- review: numbered spots sit on the surveyed top (the depth text is what NOAA measured), Emery Knoll and Mackerel Bank are one
  mark, Sixtymile Bank is on its 48 fm top and no longer called Mexican waters (it is north of the line)
- closed, the bottom panel is 60 px (it was 76): a slim handle and the whole tab row, tabs still 40 px tall; the bars that sit
  above it follow it down
- the "use the strip at the bottom" test switch only shows on a home-screen iPhone that leaves a strip (not testable in Chrome:
  desktop Chrome has no safe-area insets)

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v094.py http://127.0.0.1:8796/
"""
import asyncio, json, math, re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "gray", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 3, "places": False}
VIEW = "window.dispatchEvent(new CustomEvent('sfc-test-view', {detail: {lat: %s, lon: %s, z: %s}}))"
NEW = {"f371": "The 371"}
# v0.18.3: the five Coronado Islands marks taken from fishing reports (FishDope, BD Outdoors, 976-TUNA) are gone from the public list
GONE = ("pukey", "middlegrounds", "ribbonkelp", "skr", "rockpile")
def nm(a, b): return math.hypot((a[0] - b[0]) * 60, (a[1] - b[1]) * 60 * math.cos(math.radians(a[0])))

async def settle(pg, want, tries=150):
    for _ in range(tries):
        t = await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")
        if want in t: return t
        await pg.wait_for_timeout(200)
    return await pg.evaluate("(document.querySelectorAll('#planOut details').forEach(d => { d.open = true; }), document.querySelector('#planOut').innerText)")

async def run():
    SP = json.load(open(ROOT / "web/data/spots.json")); spots = SP["spots"]; S = {s["id"]: s for s in spots}; b_ = SP["boundary"]
    def in_mx(lat, lon):   # the app's own test (inMexico)
        if lon >= b_[0][1]: return lat < b_[0][0]
        for k in range(len(b_) - 1):
            (la1, lo1), (la2, lo2) = b_[k], b_[k + 1]
            if lo2 <= lon <= lo1: return lat < la1 + (lon - lo1) / (lo2 - lo1) * (la2 - la1)
        return lat < b_[-1][0]
    check("ids_unique", len(S) == len(spots))
    check("new_marks_present", all(k in S and S[k]["s"] == v for k, v in NEW.items()), [k for k in NEW if k not in S])
    check("new_marks_flagged_approximate_with_a_source", all(S[k]["approx"] and len(S[k]["src"]) > 15 for k in NEW if k in S))
    check("new_marks_in_mexican_waters", all(in_mx(S[k]["lat"], S[k]["lon"]) for k in NEW if k in S))
    check("report_marks_removed", all(k not in S for k in GONE), [k for k in GONE if k in S])
    check("no_mark_cites_a_fishing_list_or_report", not [s["id"] for s in spots if any(w in s["src"] for w in ("fathom-spot", "FishDope", "BD Outdoors", "976", "Wikipedia", "fishing reports"))])
    check("emery_merged_into_mackerel", "emery" not in S and "Emery Knoll" in S["mackerel"]["n"] + S["mackerel"]["note"])
    check("sixtymile_is_us_waters", not in_mx(S["sixtymile"]["lat"], S["sixtymile"]["lon"]) and "Mexican waters:" not in S["sixtymile"]["note"] and "48 fm" in S["sixtymile"]["dep"], S["sixtymile"])
    check("mexican_notes_match_the_line", all(in_mx(s["lat"], s["lon"]) for s in spots if "Mexican waters" in (s["note"] or "") and s["id"] != "coronadocyn"), [s["id"] for s in spots if "Mexican waters" in (s["note"] or "") and not in_mx(s["lat"], s["lon"])])
    # numbered spots: the depth on the label is within 6% of the name (the 267 off Dana Point used to say 279)
    bad = []
    for s in spots:
        m = re.search(r"\b(\d{2,3})\b", s["n"]); d = re.search(r"≈(\d+) fm top", s["dep"] or "")
        if s["id"].startswith(("r2", "f")) and m and d and "depth grid reads" not in (s["note"] or "") and abs(int(d.group(1)) - int(m.group(1))) / int(m.group(1)) > .06: bad.append((s["n"], s["dep"]))
    check("depth_text_matches_the_name", not bad, bad)
    check("the_267_reads_267", S["r267"]["dep"] == "≈267 fm top" and "279" not in S["r267"]["note"], S["r267"])

    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.tipsSeen', '1'); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(1500)
        check("version", await pg.evaluate("[...document.querySelectorAll('*')].some(e => e.children.length === 0 && /0\\.9\\.([4-9]|\\d\\d)|0\\.(1\\d|[1-9]\\d)\\./.test(e.textContent))"))   # this release or a later one

        # ----- the slimmer closed panel -----
        G = """() => { const r = k => { const e = document.querySelector(k); return e ? e.getBoundingClientRect() : null; }, s = r('#sheet'), t = r('#sheet .tabs');
          return { state: document.querySelector('#sheet').dataset.state, sheetTop: s.top, tabsTop: t.top, tabsBottom: t.bottom, vh: innerHeight, grab: r('#grab').height,
            btn: Math.min(...[...document.querySelectorAll('#sheet .tabs button')].map(b => b.getBoundingClientRect().height)), peek: getComputedStyle(document.documentElement).getPropertyValue('--peek').trim(),
            fullBot: !document.querySelector('#fullBot'), iosgap: document.documentElement.classList.contains('iosgap') }; }"""
        g = await pg.evaluate(G); out["closed"] = g
        check("closed_panel_is_60px", g["state"] == "closed" and abs(g["vh"] - g["sheetTop"] - 60) <= 1 and g["peek"] == "60px", g)
        check("whole_tab_row_shows", g["tabsTop"] >= g["sheetTop"] and g["tabsBottom"] <= g["vh"] + .5, g)
        check("tabs_still_easy_to_tap", g["btn"] >= 40, g)
        check("test_switch_hidden_off_iphone", g["fullBot"] and not g["iosgap"], g)
        # the bars above the panel follow it down, and none sits under it
        await pg.evaluate(VIEW % (32.40, -117.25, 12)); await pg.wait_for_timeout(1200)
        bars = await pg.evaluate("""() => { const st = document.querySelector('#sheet').getBoundingClientRect().top, o = {};
          for (const k of ['#dayBar', '#botBar', '#wxBar', '#readout', '#routebar']) { const e = document.querySelector(k); if (e && !e.hidden && e.offsetHeight) o[k] = Math.round(st - e.getBoundingClientRect().bottom); } return o; }""")
        out["bars_gap_above_panel"] = bars
        check("bars_sit_just_above_the_panel", bars and all(0 <= v <= 12 for v in bars.values()), bars)
        # opening and closing still work
        await pg.evaluate("document.querySelector('.tabs [data-tab=layers]').click()"); await pg.wait_for_timeout(700); g2 = await pg.evaluate(G)
        check("tab_opens_the_panel", g2["state"] != "closed" and g2["sheetTop"] < g["sheetTop"] - 200, g2)
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'closed'"); await pg.wait_for_timeout(600); g3 = await pg.evaluate(G)
        check("closes_back_to_60", abs(g3["vh"] - g3["sheetTop"] - 60) <= 1, g3)

        # ----- the Coronado marks on the map -----
        await pg.evaluate(VIEW % (32.37, -117.24, 11)); await pg.wait_for_timeout(1500)
        lbl = await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip.lbl')].filter(e => { const r = e.getBoundingClientRect(); return r.left > 0 && r.right < innerWidth && r.top > 60 && r.bottom < innerHeight - 60; }).map(e => e.innerText)"); out["labels_on_screen"] = lbl
        check("labels_on_the_map", any(x.startswith("Coronado") for x in lbl) and not any(x.startswith(("Pukey", "Middle Grounds", "Ribbon Kelp", "S. Kelp", "Rockpile")) for x in lbl), lbl)
        # tap the 371 (approximate, Mexican waters): name, the Mexican-waters row, and the "gets you to the area" line
        await pg.evaluate(VIEW % (32.2833, -117.5545, 12)); await pg.wait_for_timeout(1500)
        pt = await pg.evaluate("""() => { const t = [...document.querySelectorAll('.leaflet-tooltip.lbl')].find(e => e.innerText.startsWith('The 371')); if (!t) return null; const r = t.getBoundingClientRect(); return [r.left - 8, r.top + r.height / 2]; }""")
        if pt:
            await pg.touchscreen.tap(pt[0], pt[1]); await pg.wait_for_timeout(1200)
            if await pg.evaluate("document.querySelector('#readout').hidden"): await pg.touchscreen.tap(pt[0], pt[1]); await pg.wait_for_timeout(1200)
        await pg.evaluate("document.querySelector('#rdMore') && document.querySelector('#rdMore').click()"); await pg.wait_for_timeout(300)   # v0.10: the notes sit under More
        ro = await pg.evaluate("document.querySelector('#readout').hidden ? '' : document.querySelector('#readout').innerText"); out["the_371_readout"] = ro[:300]
        check("approximate_mark_readout", "The 371" in ro and "Mexican waters" in ro and "gets you to the area" in ro and "sounder" in ro, ro[:400])
        rb = await pg.evaluate("(() => { const s = document.querySelector('#sheet').getBoundingClientRect().top, r = document.querySelector('#readout').getBoundingClientRect(); return [Math.round(s - r.bottom), Math.round(r.top)]; })()")
        check("readout_clear_of_panel_and_header", 0 <= rb[0] <= 12 and rb[1] > 60, rb)
        if await pg.evaluate("!!document.querySelector('#readout .pos .x')"): await pg.click("#readout .pos .x")

        # ----- the plan says so when a spot is across the line -----
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(1500)
        await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'"); await pg.wait_for_timeout(500)
        await pg.click("#planTrip [data-trip=long]"); await pg.wait_for_timeout(600)
        fish = await pg.evaluate("[...document.querySelectorAll('#planFish option')].map(o => o.value)")
        pick = next((f for f in fish if "ellowtail" in f), None)
        if pick: await pg.select_option("#planFish", pick); await pg.wait_for_timeout(500)
        plan = await settle(pg, "WHERE"); out["plan_head"] = plan[:160]
        mx_names = [s["n"] for s in spots if in_mx(s["lat"], s["lon"])]; us_names = [s["n"] for s in spots if not in_mx(s["lat"], s["lon"])]
        rows = [r for r in re.split(r"\n(?=\d\.? )|\n\n", plan) if r.strip()]
        named_mx = [n for n in mx_names if n in plan]; out["plan_mexican_spots"] = named_mx
        flags = plan.count("Mexican waters: fishing permit for each person; check boat and entry papers")
        check("plan_flags_mexican_spots", flags >= len(named_mx) and (flags == 0) == (len(named_mx) == 0 and "Mexican waters: fishing permit" not in plan), {"flags": flags, "named": named_mx, "plan": plan[plan.find("WHERE"):][:600]})
        check("no_errors", not errs, errs[:5])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails)
    return 1 if fails else 0

if __name__ == "__main__": sys.exit(asyncio.run(run()))
