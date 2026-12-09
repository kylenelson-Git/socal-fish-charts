"""v0.18.3: licenses and sources cleanup for a paid version
- built-in spots: none cites a fishing list or report; the five Coronado marks from reports are gone; the re-set marks sit
  where tools/spot_tops.py found them in NOAA's survey (and the 9 Mile Bank's south end stays south of the line)
- credits: CC BY 4.0 linked for the CDFW layers, CDIP and PacIOOS linked, the kelp notice carries the year, a Licenses link
- licenses.html: loads with no errors, names every data source, links three license files that exist and say what they should
- privacy.html: names every server the page may talk to, and links Licenses
- Esri: its tiles are never kept (sw.js, native.js); "Powered by Esri" when its imagery is on
- iPhone: no "Fish Charts" left in the build script; no Open-Meteo anywhere in the code

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v183.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, json, pathlib, re, subprocess, sys, urllib.request
from playwright.async_api import async_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)
W = lambda p: (ROOT / p).read_text(encoding="utf-8")

def static():
    SP = json.loads(W("web/data/spots.json")); S = {s["id"]: s for s in SP["spots"]}; b_ = SP["boundary"]
    def in_mx(lat, lon):
        if lon >= b_[0][1]: return lat < b_[0][0]
        for k in range(len(b_) - 1):
            (la1, lo1), (la2, lo2) = b_[k], b_[k + 1]
            if lo2 <= lon <= lo1: return lat < la1 + (lon - lo1) / (lo2 - lo1) * (la2 - la1)
        return lat < b_[-1][0]
    words = ("fathom-spot", "FishDope", "BD Outdoors", "976", "Wikipedia", "fishing reports")
    check("no_spot_cites_a_list_or_report", not [k for k, s in S.items() if any(w in (s.get("src") or "") + (s.get("note") or "") for w in words)])
    check("report_marks_gone", not any(k in S for k in ("pukey", "middlegrounds", "ribbonkelp", "skr", "rockpile")))
    check("every_spot_names_its_source", all(len(s.get("src") or "") > 10 for s in S.values()), [k for k, s in S.items() if len(s.get("src") or "") <= 10])
    want = {"f125": (33.48573, -118.7112), "tanner": (32.69703, -119.13031), "cortes": (32.4804, -119.2154), "nine_s": (32.54207, -117.34306)}
    check("re_set_marks_in_place", all(abs(S[k]["lat"] - a) < 1e-4 and abs(S[k]["lon"] - o) < 1e-4 for k, (a, o) in want.items()))
    check("nine_mile_south_end_still_in_mexico", in_mx(S["nine_s"]["lat"], S["nine_s"]["lon"]) and "Mexican waters" in S["nine_s"]["note"])
    check("coronados_note_has_no_removed_marks", "Pukey" not in S["coronados"]["note"] and "Rockpile" not in S["coronados"]["note"])
    idx = W("web/index.html"); fine = idx[idx.find('<p class="fine">Charts, wrecks, rocks'):]; fine = fine[:fine.find("</p>")]
    check("cc_by_linked_for_cdfw", fine.count('href="https://creativecommons.org/licenses/by/4.0/"') >= 2 and "ds582" in fine and "ds3204" in fine and "ds3091" in fine)
    check("cdip_and_pacioos_linked", 'href="https://cdip.ucsd.edu/"' in fine and "Scripps Institution of Oceanography" in fine and "pacioos.hawaii.edu" in fine)
    check("kelp_notice_has_year", 'Kelp now: contains modified Copernicus Sentinel data <span id="cyear2">' in fine)
    check("licenses_link_in_credits", 'href="licenses.html"' in fine)
    pv = W("web/privacy.html")
    check("privacy_names_every_server", all(w in pv for w in ("its own website", "USGS", "Esri", "group server", "feedback service")) and 'href="licenses.html"' in pv)
    sw, nat, app = W("web/sw.js"), W("web/native.js"), W("web/app.js")
    th = lambda t: re.search(r"TILE_HOSTS = \[([^\]]*)\]", t).group(1)
    check("esri_tiles_never_kept", "ibasemaps" not in th(sw) and "ibasemaps" not in th(nat), (th(sw), th(nat)))
    check("powered_by_esri_when_on", app.count("CFG.esriKey ? 'Powered by Esri") == 2)
    check("no_fish_charts_in_ios_build", "Fish Charts" not in W("mobile/scripts/ios-setup.sh"))
    hits = subprocess.run(["git", "grep", "-il", "open-meteo", "--", "web", "pipeline", "server", "mobile", ".github"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    hits = [h for h in hits if not h.endswith(".md")]   # the research notes explain why the script went
    check("no_open_meteo_in_code", not hits, hits)
    lic = W("web/licenses.html")
    for name in ("NOAA", "NASA", "USGS", "Copernicus", "CC BY 4.0", "CDIP", "PacIOOS", "HYCOM", "Leaflet", "Tesseract", "Capacitor", "Everingham", "Fish Reports Network"):
        if name not in lic: check(f"licenses_page_names_{name.replace(' ', '_')}", False, name)
    check("licenses_page_names_every_source", all(n in lic for n in ("NOAA", "NASA", "USGS", "Copernicus", "CC BY 4.0", "CDIP", "PacIOOS", "HYCOM", "Leaflet", "Tesseract", "Capacitor")))
    ap = W("web/vendor/APACHE-LICENSE-2.0.txt"); cap = W("web/vendor/CAPACITOR-LICENSES.txt"); lf = W("web/vendor/LEAFLET-LICENSE.txt")
    check("apache_text_whole", ap.lstrip().startswith("Apache License") and "END OF TERMS AND CONDITIONS" in ap and len(ap) > 10000)
    check("capacitor_texts", cap.count("MIT License") >= 7 and "Drifty Co." in cap and "Ionic" in cap)
    check("leaflet_text", lf.startswith("BSD 2-Clause License"))

async def browser():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" and "Content Security Policy" in m.text else None)
        await pg.goto(BASE + "index.html", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(800)
        yrs = await pg.evaluate("[document.querySelector('#cyear').textContent, document.querySelector('#cyear2').textContent]")
        check("both_copernicus_years_set", yrs == [str(dt.date.today().year)] * 2, yrs)
        check("version_0_18_3", await pg.evaluate("/0\\.(18\\.[3-9]|18\\.\\d\\d|19|[2-9]\\d)/.test(document.querySelector('#ver').textContent)"),   # 0.18.3 or later await pg.evaluate("document.querySelector('#ver').textContent"))
        await pg.goto(BASE + "licenses.html", wait_until="load"); await pg.wait_for_timeout(300)
        hrefs = await pg.evaluate("[...document.querySelectorAll('a')].map(a => a.getAttribute('href'))")
        local = [h for h in hrefs if h and h.startswith("vendor/")]
        check("licenses_page_links_three_files", sorted(local) == ["vendor/APACHE-LICENSE-2.0.txt", "vendor/CAPACITOR-LICENSES.txt", "vendor/LEAFLET-LICENSE.txt"], local)
        codes = []
        for h in local:
            r = await pg.request.get(BASE + h); codes.append(r.status)
        check("license_files_served", codes and all(c == 200 for c in codes), codes)
        check("licenses_page_back_links", "privacy.html" in hrefs and "./" in hrefs, hrefs)
        await pg.goto(BASE + "privacy.html", wait_until="load"); await pg.wait_for_timeout(200)
        check("privacy_links_licenses", await pg.evaluate("!!document.querySelector('a[href=\"licenses.html\"]')"))
        check("no_errors", not errs, errs[:5])
        await b.close()

static()
asyncio.run(browser())
print(json.dumps(out, indent=1, ensure_ascii=False)); print("FAILS:", fails)
sys.exit(1 if fails else 0)
