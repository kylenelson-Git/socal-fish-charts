"""v0.11: the landings' fish counts, Spot match, code groups
- a sportboat pin at each landing harbor, labeled with the day's headline catch (an older day is grayed and says which);
  tap it: every boat's count by landing, the day chips, the top boat, another harbor; the Today tab shows the home port's
  counts and what's biting around the Bight; a target fish (Layers) goes first on the labels; the Layers box hides it all
- Spot match (Log tab): a spot whose catches came on today's current ranks "Matches your log" above one whose catches came on the
  other current and whose no-bite stops came on today's ("Differs from your log"), each with its reasons; "No bite here now" opens the
  form as a conditions-only entry at the spot
- crews are called code groups everywhere you look (Mine, Layers, the tap readout)
Counts are served from a made-up file in the real layout (pipeline/landings.py), dated from today, so the test runs the same
against the live site.

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v110.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, json, sys, pathlib
from zoneinfo import ZoneInfo
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from fresh import fresh_data
from playwright.async_api import async_playwright
from target_species import enable_targets
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:400]}"
    if not ok: fails.append(name)
ST = {"cur": "off", "places": False, "spots": False, "catches": True, "buoys": False, "bait": False, "mpa": False, "fm": False, "port": 3, "legMini": False}
today = dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
D = lambda n: (today - dt.timedelta(days=n)).isoformat()
SD, SC = "https://www.sandiegofishreports.com", "https://www.socalfishreports.com"
SAMPLE = {"v": 1, "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "source": "Fish Reports Network",
  "srcs": [{"id": "sd", "name": "SanDiegoFishReports.com", "url": SD + "/dock_totals/boats.php"}, {"id": "sc", "name": "SoCalFishReports.com", "url": SC + "/dock_totals/boats.php"}],
  "ports": [{"id": "pl", "n": "Point Loma", "lat": 32.7228, "lon": -117.2278}, {"id": "mb", "n": "Mission Bay", "lat": 32.7643, "lon": -117.2343},
            {"id": "dp", "n": "Dana Point", "lat": 33.4611, "lon": -117.6862}, {"id": "lb", "n": "Long Beach", "lat": 33.7618, "lon": -118.195},
            {"id": "ox", "n": "Oxnard", "lat": 34.1612, "lon": -119.2243}],
  "landings": [{"id": "hm", "n": "H&M Landing", "port": "pl", "city": "San Diego", "url": SD + "/landings/h&m_landing.php", "src": "sd"},
               {"id": "pls", "n": "Point Loma Sportfishing", "port": "pl", "city": "San Diego", "url": SD + "/landings/point_loma_sportfishing.php", "src": "sd"},
               {"id": "sf", "n": "Seaforth Sportfishing", "port": "mb", "city": "San Diego", "url": SD + "/landings/seaforth_sportfishing.php", "src": "sd"},
               {"id": "dw", "n": "Dana Wharf Sportfishing", "port": "dp", "city": "Dana Point", "url": SC + "/landings/dana_wharf_sportfishing.php", "src": "sc"},
               {"id": "pp", "n": "Pierpoint Landing", "port": "lb", "city": "Long Beach", "url": SC + "/landings/pierpoint_landing.php", "src": "sc"},
               {"id": "ci", "n": "Channel Islands Sportfishing", "port": "ox", "city": "Oxnard", "url": SC + "/landings/channel_islands_sportfishing.php", "src": "sc"}],
  "trips": [{"d": D(1), "l": "hm", "b": "Producer", "t": "Overnight", "a": 17, "f": [["Yellowfin tuna", 50, 0, ""], ["Skipjack", 50, 0, ""]]},
            {"d": D(1), "l": "hm", "b": "Premier", "t": "1/2 Day AM", "a": 25, "f": []},
            {"d": D(1), "l": "pls", "b": "Mission Belle", "t": "Full Day Coronado Islands", "a": 15, "f": [["Rockfish", 120, 0, ""], ["Yellowtail", 12, 0, ""], ["Bonito", 7, 0, ""]]},
            {"d": D(2), "l": "hm", "b": "Malihini", "t": "3/4 Day", "a": 21, "f": [["Skipjack", 38, 0, ""], ["Yellowfin tuna", 6, 0, ""]]},
            {"d": D(1), "l": "sf", "b": "New Seaforth", "t": "1/2 Day AM", "a": 38, "f": [["Rockfish", 6, 0, ""], ["Yellowtail", 1, 0, ""], ["Calico bass", 1, 4, ""]]},
            {"d": D(1), "l": "dw", "b": "Sum Fun", "t": "3/4 Day", "a": 43, "f": [["Sculpin", 120, 0, ""], ["Whitefish", 98, 0, ""], ["Yellowtail", 1, 0, ""]]},
            {"d": D(1), "l": "pp", "b": "Toronado", "t": "Overnight", "a": 17, "f": [["Rockfish", 106, 0, ""], ["Yellowtail", 61, 0, "25 lb"], ["Dorado", 1, 0, ""]]},
            {"d": D(4), "l": "ci", "b": "Mirage", "t": "Overnight", "a": 12, "f": [["Rockfish", 120, 0, ""], ["Yellowtail", 26, 0, ""]]}],
  "have": {"sd": [D(1), D(2)], "sc": [D(1), D(4)]}}
A, B = (32.85, -117.30), (32.70, -117.30)   # off La Jolla, off Point Loma: both in the radar's reach

async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 760}, device_scale_factor=2, is_mobile=True, has_touch=True)
        await fresh_data(ctx)
        await ctx.route("**/data/landings.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(SAMPLE)))
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(ST))}); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.bkNudge', String(Date.now())); localStorage.setItem('sfc.test', '1'); }}")
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await enable_targets(pg)
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.wait_for_function("() => (document.querySelectorAll('.landicon').length > 0)", timeout=20000)

        # ---- the landings ----
        labs = await pg.evaluate("[...document.querySelectorAll('.landicon')].map(e => [e.querySelector('.lml').textContent, e.querySelector('.lm').classList.contains('old')])")
        out["labels"] = labs; flat = {l: o for l, o in labs}
        check("one_pin_per_harbor", len(labs) == 5, labs)
        check("headline_is_the_big_game", "50 yellowfin tuna" in flat and "61 yellowtail" in flat and "1 yellowtail" in flat, labs)
        old = [l for l, o in labs if o]
        check("older_day_grayed_and_named", len(old) == 1 and old[0].startswith("26 yellowtail · "), labs)
        await pg.evaluate("[...document.querySelectorAll('.landicon')].find(e => e.textContent.includes('yellowfin')).dispatchEvent(new MouseEvent('click', { bubbles: true }))")
        await pg.wait_for_selector("#landCard:not([hidden])", timeout=5000); card = await pg.inner_text("#landCard")
        check("card_by_landing_and_boat", all(w in card for w in ("Point Loma landings", "H&M Landing", "Producer", "50 yellowfin tuna", "Mission Belle", "No count posted yet")), card[:500])
        check("card_top_boat", "Top boat for yellowfin tuna" in card and "17 anglers" in card, card[:500])
        check("card_links_to_source", await pg.evaluate("[...document.querySelectorAll('#landCard a')].some(a => a.href.startsWith('https://www.sandiegofishreports.com/'))"))
        chips = await pg.evaluate("[...document.querySelectorAll('#ldDays button')].map(b => b.textContent)"); out["day_chips"] = chips
        check("day_chips", len(chips) == 2 and chips[0] == "Yesterday", chips)
        await pg.click("#ldDays button:nth-child(2)"); card2 = await pg.inner_text("#landCard")
        check("older_day", "Malihini" in card2 and "Producer" not in card2, card2[:300])
        await pg.select_option("#ldPort", "dp"); card3 = await pg.inner_text("#landCard")
        check("another_harbor", "Dana Point landings" in card3 and "Sum Fun" in card3, card3[:300])
        await pg.click("#landCard [data-lx]"); check("card_closes", await pg.evaluate("document.querySelector('#landCard').hidden"))
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(800)
        box = await pg.inner_text("#landBox") if await pg.is_visible("#landBox") else ""
        check("today_box_home_port", "Point Loma" in box and "Yesterday" in box and "Every boat" in box, box[:400])
        check("today_box_around_the_bight", "Around the Bight" in box and "yellowtail" in box and "Long Beach" in box, box[:400])
        await pg.evaluate("document.querySelector('#presets button[data-preset=\"yellowtail\"]').click()"); await pg.wait_for_timeout(500)
        labs2 = await pg.evaluate("[...document.querySelectorAll('.landicon .lml')].map(e => e.textContent)"); out["labels_yellowtail"] = labs2
        check("target_fish_first", "12 yellowtail" in labs2 and "50 yellowfin tuna" not in labs2, labs2)
        await pg.evaluate("document.querySelector('#lCounts').click()"); await pg.wait_for_timeout(300)
        off = await pg.evaluate("({ pins: document.querySelectorAll('.landicon').length, box: document.querySelector('#landBox').hidden })")
        await pg.evaluate("document.querySelector('#lCounts').click()"); await pg.wait_for_timeout(300)
        on = await pg.evaluate("document.querySelectorAll('.landicon').length")
        check("layers_box_hides_it", off == {"pins": 0, "box": True} and on == 5, [off, on])

        # ---- Spot match ----
        na = await pg.evaluate(f"sfcT.spotNow({A[0]}, {A[1]})"); nb = await pg.evaluate(f"sfcT.spotNow({B[0]}, {B[1]})")
        out["now_A"] = {k: v for k, v in na.items() if k != "cd"}; out["now_B"] = {k: v for k, v in nb.items() if k != "cd"}
        seen = lambda d: "cross" if d == "slack or cross" else d
        other = lambda d: "uphill" if d != "uphill" else "downhill"
        es = [dict(id=f"a{i}", t=f"2026-11-0{i + 1}T15:00:00.000Z", lat=A[0] + i * .001, lon=A[1], species="Yellowtail", count=3, kept="kept", seen={"cur": seen(na["dir"])}, cond={"live": True}) for i in range(3)]
        es += [dict(id=f"b{i}", t=f"2026-11-1{i + 1}T15:00:00.000Z", lat=B[0] + i * .001, lon=B[1], species="Yellowtail", count=2, kept="kept", seen={"cur": other(nb["dir"])}, cond={"live": True}) for i in range(3)]
        es += [dict(id=f"c{i}", t=f"2026-11-2{i + 1}T15:00:00.000Z", lat=B[0], lon=B[1] + i * .001, obs=True, species="", count=0, seen={"cur": seen(nb["dir"])}, cond={"live": True}) for i in range(2)]
        await pg.evaluate("async es => { for (const e of es) await sfcT.DB.put(e); await sfcT.loadCatches(); }", es)
        await pg.evaluate("document.querySelector('.tabs [data-tab=log]').click()"); await pg.wait_for_function("() => (document.querySelectorAll('#logSpots .sm').length === 2)", timeout=10000)
        sm = await pg.evaluate("[...document.querySelectorAll('#logSpots .sm')].map(li => [li.className, li.innerText])"); out["spot_match"] = [c for c, _ in sm]
        check("spot_on_todays_current_first", "sm-go" in sm[0][0] and "32°51" in sm[0][1], sm)
        check("spot_that_hates_it_last", "sm-no" in sm[1][0] and "no-bite stops here were too" in sm[1][1], sm[1][1][:300] if len(sm) > 1 else sm)
        check("spot_history_shown", "Current" in sm[1][1] and "no-bite" in sm[1][1], sm[1][1][:300] if len(sm) > 1 else sm)
        await pg.evaluate("document.querySelector('#logSpots [data-smnone=\"0\"]').click()"); await pg.wait_for_timeout(500)
        f = await pg.evaluate("({ open: !document.querySelector('#logForm').hidden, title: document.querySelector('#lfTitle').textContent, pos: document.querySelector('#lfPos').textContent })")
        check("no_bite_opens_conditions_form", f["open"] and f["title"] == "Log conditions" and "Spot match" in f["pos"], f)
        await pg.click("#lfClose")

        # ---- code groups ----
        await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(400)
        mine = await pg.evaluate("(document.querySelector('#crewSec h2') || {}).textContent || ''")
        lay = await pg.evaluate("document.querySelector('#lCrew').closest('label').textContent")
        check("code_groups_named", "Code groups" in mine and "Code group posts" in lay, [mine, lay])
        for _ in range(2):   # the first tap may only close the open panel
            if await pg.is_visible("#readout"): break
            await pg.evaluate("sfcT.map.fire('click', { latlng: L.latLng(32.75, -117.40) }); 0"); await pg.wait_for_timeout(2000)
        if await pg.is_visible("#rdMore"): await pg.click("#rdMore")
        tell = await pg.evaluate("(document.querySelector('#crewIt') || {}).textContent || ''")
        check("tell_my_group", "Tell friends or groups" in tell, tell)   # (named "Tell my group" until v0.30, when friends came)
        check("no_page_errors", not errs, errs[:3])
        await b.close()

asyncio.run(run())
print(json.dumps(out, indent=1)); print("FAILS:", ", ".join(fails) or "none")
sys.exit(1 if fails else 0)
